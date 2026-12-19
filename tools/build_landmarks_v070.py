# Build sculpted PBR hero landmark GLBs for Godot Squadrons v0.7.0 in Blender 5.3.1
# Exports:
#   assets/env/tipoca_city.glb      (Kamino Tipoca City multi-pod cloning complex)
#   assets/env/umbara_spire.glb     (Umbara gnarled obsidian-basalt shadow spire)
#   assets/env/umbara_flora.glb     (Umbara bioluminescent alien tendril canopy)
#   assets/env/scarif_citadel.glb   (Rogue One Imperial Data Vault Citadel tower)
# Strictly 7-bit ASCII.

import os
import math
import random
import struct
import zlib
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
ENV_DIR = os.path.join(ROOT_DIR, "assets", "env")
TEX_DIR = os.path.join(ENV_DIR, "landmarks_tex")
os.makedirs(TEX_DIR, exist_ok=True)


def clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def write_png_rgba(path, width, height, pixels):
    def chunk(ctype, data):
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    raw = bytearray()
    row_bytes = width * 4
    for y in range(height):
        raw.append(0)
        s = y * row_bytes
        raw.extend(pixels[s:s + row_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", idat))
        f.write(chunk(b"IEND", b""))


def make_normal_from_height(hbuf, w, h, strength=3.4):
    nrm = bytearray(w * h * 4)
    for y in range(h):
        ym = (y - 1) % h
        yp = (y + 1) % h
        for x in range(w):
            xm = (x - 1) % w
            xp = (x + 1) % w
            dx = (hbuf[y * w + xp] - hbuf[y * w + xm]) * strength
            dy = (hbuf[yp * w + x] - hbuf[ym * w + x]) * strength
            nx = -dx
            ny = -dy
            nz = 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            p = (y * w + x) * 4
            nrm[p] = int(clamp01(nx * inv * 0.5 + 0.5) * 255)
            nrm[p + 1] = int(clamp01(ny * inv * 0.5 + 0.5) * 255)
            nrm[p + 2] = int(clamp01(nz * inv * 0.5 + 0.5) * 255)
            nrm[p + 3] = 255
    return nrm


def generate_textures():
    w = 1024
    h = 1024
    paths = {}

    # 1. Kamino Tipoca wet pearl-ceramic panel textures
    rng = random.Random(2002)
    alb = bytearray(w * h * 4)
    rgh = bytearray(w * h * 4)
    hbuf = [0.5] * (w * h)
    cells = 16
    ctint = {(x, y): (rng.uniform(-0.035, 0.035), rng.uniform(-0.04, 0.05)) for y in range(cells) for x in range(cells)}
    for y in range(h):
        v = y / float(h)
        cy = int(v * cells) % cells
        fy = (v * cells) % 1.0
        sy = 1.0 if (fy < 0.025 or fy > 0.975) else 0.0
        streak = (math.sin(v * 38.0) * 0.5 + 0.5) * 0.04
        for x in range(w):
            u = x / float(w)
            cx = int(u * cells) % cells
            fx = (u * cells) % 1.0
            sx = 1.0 if (fx < 0.022 or fx > 0.978) else 0.0
            seam = max(sx, sy)
            dt, dr = ctint[(cx, cy)]
            rain_run = max(0.0, math.sin(u * 112.0 + math.sin(v * 9.0) * 1.4)) * 0.06
            r = 0.86 + dt - rain_run * 0.35 - streak * 0.25
            g = 0.90 + dt - rain_run * 0.28 - streak * 0.20
            b = 0.95 + dt - rain_run * 0.16 - streak * 0.12
            rough = 0.20 + dr - rain_run * 0.09 + seam * 0.32
            ht = 0.62 + dt * 0.3
            if seam > 0.5:
                r *= 0.68
                g *= 0.72
                b *= 0.78
                ht = 0.22
            idx = y * w + x
            hbuf[idx] = clamp01(ht)
            p = idx * 4
            alb[p] = int(clamp01(r) * 255)
            alb[p + 1] = int(clamp01(g) * 255)
            alb[p + 2] = int(clamp01(b) * 255)
            alb[p + 3] = 255
            rv = int(clamp01(rough) * 255)
            rgh[p] = rv; rgh[p + 1] = rv; rgh[p + 2] = rv; rgh[p + 3] = 255
    nrm = make_normal_from_height(hbuf, w, h, 3.6)
    paths["kamino_alb"] = os.path.join(TEX_DIR, "kamino_ceramic_albedo.png")
    paths["kamino_rgh"] = os.path.join(TEX_DIR, "kamino_ceramic_rough.png")
    paths["kamino_nrm"] = os.path.join(TEX_DIR, "kamino_ceramic_normal.png")
    write_png_rgba(paths["kamino_alb"], w, h, alb)
    write_png_rgba(paths["kamino_rgh"], w, h, rgh)
    write_png_rgba(paths["kamino_nrm"], w, h, nrm)

    # 2. Kamino window strip (cool white-cyan lit mullions)
    ww, wh = 1024, 256
    walb = bytearray(ww * wh * 4)
    wemi = bytearray(ww * wh * 4)
    for y in range(wh):
        v = y / float(wh)
        band = 1.0 if (0.18 < v < 0.82) else 0.0
        for x in range(ww):
            u = x / float(ww)
            slot = (u * 72.0) % 1.0
            cid = int(u * 72.0)
            mullion = 1.0 if (slot < 0.16 or slot > 0.84) else 0.0
            p = (y * ww + x) * 4
            if band > 0.5 and mullion < 0.5:
                hh = ((cid * 97 + 31) * 2654435761) & 0xFFFF
                lit = hh / 65535.0
                if lit > 0.28:
                    walb[p] = 72; walb[p + 1] = 115; walb[p + 2] = 148; walb[p + 3] = 255
                    gain = 0.58 + lit * 0.42
                    wemi[p] = int(0.46 * gain * 255)
                    wemi[p + 1] = int(0.86 * gain * 255)
                    wemi[p + 2] = int(1.0 * gain * 255)
                    wemi[p + 3] = 255
                else:
                    walb[p] = 26; walb[p + 1] = 42; walb[p + 2] = 62; walb[p + 3] = 255
                    wemi[p] = 0; wemi[p + 1] = 0; wemi[p + 2] = 0; wemi[p + 3] = 255
            else:
                walb[p] = 165; walb[p + 1] = 180; walb[p + 2] = 198; walb[p + 3] = 255
                wemi[p] = 0; wemi[p + 1] = 0; wemi[p + 2] = 0; wemi[p + 3] = 255
    paths["kamino_win_alb"] = os.path.join(TEX_DIR, "kamino_win_albedo.png")
    paths["kamino_win_emi"] = os.path.join(TEX_DIR, "kamino_win_emit.png")
    write_png_rgba(paths["kamino_win_alb"], ww, wh, walb)
    write_png_rgba(paths["kamino_win_emi"], ww, wh, wemi)

    # 3. Umbara dark wet obsidian basalt + subtle bioluminescent mineral veins
    ualb = bytearray(w * h * 4)
    urgh = bytearray(w * h * 4)
    uemi = bytearray(w * h * 4)
    uhbuf = [0.5] * (w * h)
    for y in range(h):
        v = y / float(h)
        strata = math.sin(v * 26.0 * math.pi) * 0.5 + 0.5
        for x in range(w):
            u = x / float(w)
            flute = math.sin(u * 18.0 * math.pi + math.sin(v * 10.0) * 1.6) * 0.5 + 0.5
            micro = math.sin(u * 77.0 + v * 53.0) * 0.5 + 0.5
            rock_h = flute * 0.52 + strata * 0.28 + micro * 0.20
            vein_val = math.sin(u * 14.0 * math.pi + math.sin(v * 12.0 * math.pi) * 2.1)
            vein = 1.0 if (vein_val > 0.945 and strata > 0.35) else 0.0
            r = 0.09 + rock_h * 0.08
            g = 0.10 + rock_h * 0.09
            b = 0.18 + rock_h * 0.16
            rough = 0.28 + (1.0 - rock_h) * 0.34
            idx = y * w + x
            uhbuf[idx] = clamp01(rock_h)
            p = idx * 4
            ualb[p] = int(clamp01(r) * 255)
            ualb[p + 1] = int(clamp01(g) * 255)
            ualb[p + 2] = int(clamp01(b) * 255)
            ualb[p + 3] = 255
            rv = int(clamp01(rough) * 255)
            urgh[p] = rv; urgh[p + 1] = rv; urgh[p + 2] = rv; urgh[p + 3] = 255
            if vein > 0.5:
                uemi[p] = 28; uemi[p + 1] = 34; uemi[p + 2] = 88; uemi[p + 3] = 255
            else:
                uemi[p] = 0; uemi[p + 1] = 0; uemi[p + 2] = 0; uemi[p + 3] = 255
    unrm = make_normal_from_height(uhbuf, w, h, 4.8)
    paths["umb_alb"] = os.path.join(TEX_DIR, "umbara_basalt_albedo.png")
    paths["umb_rgh"] = os.path.join(TEX_DIR, "umbara_basalt_rough.png")
    paths["umb_nrm"] = os.path.join(TEX_DIR, "umbara_basalt_normal.png")
    paths["umb_emi"] = os.path.join(TEX_DIR, "umbara_basalt_emit.png")
    write_png_rgba(paths["umb_alb"], w, h, ualb)
    write_png_rgba(paths["umb_rgh"], w, h, urgh)
    write_png_rgba(paths["umb_nrm"], w, h, unrm)
    write_png_rgba(paths["umb_emi"], w, h, uemi)

    # 4. Scarif Imperial Citadel crisp durasteel panel texture
    rng_s = random.Random(2016)
    salb = bytearray(w * h * 4)
    srgh = bytearray(w * h * 4)
    shbuf = [0.5] * (w * h)
    scells = 20
    stint = {(x, y): (rng_s.uniform(-0.07, 0.07), rng_s.uniform(-0.08, 0.10)) for y in range(scells) for x in range(scells)}
    for y in range(h):
        v = y / float(h)
        cy = int(v * scells) % scells
        fy = (v * scells) % 1.0
        sy = 1.0 if (fy < 0.036 or fy > 0.964) else 0.0
        for x in range(w):
            u = x / float(w)
            cx = int(u * scells) % scells
            fx = (u * scells) % 1.0
            sx = 1.0 if (fx < 0.032 or fx > 0.968) else 0.0
            seam = max(sx, sy)
            dt, dr = stint[(cx, cy)]
            grit = math.sin(u * 165.0 + v * 48.0) * 0.015 + math.cos(v * 140.0 - u * 62.0) * 0.015
            # Sunlit weathered Imperial steel-grey with subtle coastal salt mist variation
            r = 0.72 + dt + grit
            g = 0.74 + dt + grit
            b = 0.77 + dt + grit
            rough = 0.48 + dr
            ht = 0.60 + dt * 0.55 + grit * 2.0
            if seam > 0.5:
                r *= 0.48; g *= 0.50; b *= 0.52
                rough = 0.72
                ht = 0.18
            idx = y * w + x
            shbuf[idx] = clamp01(ht)
            p = idx * 4
            salb[p] = int(clamp01(r) * 255)
            salb[p + 1] = int(clamp01(g) * 255)
            salb[p + 2] = int(clamp01(b) * 255)
            salb[p + 3] = 255
            rv = int(clamp01(rough) * 255)
            srgh[p] = rv; srgh[p + 1] = rv; srgh[p + 2] = rv; srgh[p + 3] = 255
    snrm = make_normal_from_height(shbuf, w, h, 4.4)
    paths["cit_alb"] = os.path.join(TEX_DIR, "scarif_citadel_albedo.png")
    paths["cit_rgh"] = os.path.join(TEX_DIR, "scarif_citadel_rough.png")
    paths["cit_nrm"] = os.path.join(TEX_DIR, "scarif_citadel_normal.png")
    write_png_rgba(paths["cit_alb"], w, h, salb)
    write_png_rgba(paths["cit_rgh"], w, h, srgh)
    write_png_rgba(paths["cit_nrm"], w, h, snrm)

    return paths


def make_pbr_mat(name, base_col, metallic=0.14, roughness=0.35, alb_img=None, rgh_img=None, nrm_img=None, emi_img=None, emi_col=None, emi_str=0.0):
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
        nm.inputs["Strength"].default_value = 0.90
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


def add_lathe(bm, profile_rz, segs, offset=(0.0, 0.0, 0.0), mat_idx=0, uv_layer=None, u_tile=4.0, v_tile=1.0, cap_top=False, cap_bot=False, smooth=True):
    ox, oy, oz = offset
    rings = []
    for r, z in profile_rz:
        ring = []
        rr = max(0.0005, r)
        for si in range(segs):
            a = (si / float(segs)) * math.tau
            ring.append(bm.verts.new((ox + math.cos(a) * rr, oy + math.sin(a) * rr, oz + z)))
        rings.append(ring)
    n_r = len(rings)
    for ri in range(n_r - 1):
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[ri][si], rings[ri][sn], rings[ri + 1][sn], rings[ri + 1][si]))
                f.material_index = mat_idx
                f.smooth = smooth
                if uv_layer is not None:
                    u0 = (si / float(segs)) * u_tile
                    u1 = ((si + 1) / float(segs)) * u_tile
                    v0 = (ri / float(max(1, n_r - 1))) * v_tile
                    v1 = ((ri + 1) / float(max(1, n_r - 1))) * v_tile
                    uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                    for lp, uv_c in zip(f.loops, uvs):
                        lp[uv_layer].uv = uv_c
            except ValueError:
                pass
    if cap_bot and n_r > 0:
        vc = bm.verts.new((ox, oy, oz + profile_rz[0][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[0][sn], rings[0][si], vc))
                f.material_index = mat_idx
                f.smooth = False
            except ValueError:
                pass
    if cap_top and n_r > 0:
        vc = bm.verts.new((ox, oy, oz + profile_rz[-1][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[-1][si], rings[-1][sn], vc))
                f.material_index = mat_idx
                f.smooth = False
            except ValueError:
                pass


def add_box(bm, center, size, rot_x=0.0, rot_y=0.0, rot_z=0.0, mat_idx=0, uv_layer=None, uv_scale=2.0):
    m_rot = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    m_scl = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    xf = Matrix.Translation(center) @ m_rot @ m_scl
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    verts = ret["verts"]
    vset = set(verts)
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            f.smooth = False
            if uv_layer is not None:
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = ((co.x + co.z) * uv_scale, (co.y + co.z) * uv_scale)


def add_cyl_between(bm, p0, p1, r0, r1, segs=12, mat_idx=0, uv_layer=None, smooth=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 0.0005:
        return
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()
    ring0 = []
    ring1 = []
    for si in range(segs):
        a = (si / float(segs)) * math.tau
        ca = math.cos(a)
        sa = math.sin(a)
        radial = side_a * ca + side_b * sa
        ring0.append(bm.verts.new(v0 + radial * r0))
        ring1.append(bm.verts.new(v1 + radial * r1))
    for si in range(segs):
        sn = (si + 1) % segs
        try:
            f = bm.faces.new((ring0[si], ring0[sn], ring1[sn], ring1[si]))
            f.material_index = mat_idx
            f.smooth = smooth
            if uv_layer is not None:
                u0 = si / float(segs)
                u1 = (si + 1) / float(segs)
                for lp, uv_c in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]):
                    lp[uv_layer].uv = uv_c
        except ValueError:
            pass


def add_dome(bm, center, radius, z_scale=0.65, segs=24, rings=10, mat_idx=0, uv_layer=None):
    ox, oy, oz = center
    prof = []
    for ri in range(rings + 1):
        el = (ri / float(rings)) * (math.pi * 0.5)
        r = max(0.0005, math.cos(el) * radius)
        z = oz + math.sin(el) * radius * z_scale
        prof.append((r, z))
    sub = []
    for ri, (r, z) in enumerate(prof):
        ring = []
        for si in range(segs):
            a = (si / float(segs)) * math.tau
            ring.append(bm.verts.new((ox + math.cos(a) * r, oy + math.sin(a) * r, z)))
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
                        lp[uv_layer].uv = (si / float(segs) * 3.0, ri / float(rings))
            except ValueError:
                pass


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


def build_tipoca_city(tex_paths):
    img_alb = bpy.data.images.load(tex_paths["kamino_alb"])
    img_rgh = bpy.data.images.load(tex_paths["kamino_rgh"])
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(tex_paths["kamino_nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"
    img_walb = bpy.data.images.load(tex_paths["kamino_win_alb"])
    img_wemi = bpy.data.images.load(tex_paths["kamino_win_emi"])

    m_cer = make_pbr_mat("TipocaCeramic", (0.96, 0.98, 1.0), 0.14, 0.22, img_alb, img_rgh, img_nrm)
    m_pylon = make_pbr_mat("TipocaPylon", (0.42, 0.48, 0.56), 0.36, 0.34, None, img_rgh, img_nrm)
    m_win = make_pbr_mat("TipocaWindows", (1.0, 1.0, 1.0), 0.22, 0.14, img_walb, None, None, img_wemi, None, 2.8)
    m_cyan = make_pbr_mat("TipocaCyanStrip", (0.36, 0.92, 1.0), 0.10, 0.18, None, None, None, None, (0.32, 0.90, 1.0), 4.6)
    m_deck = make_pbr_mat("TipocaDeck", (0.64, 0.70, 0.78), 0.26, 0.28, img_alb, img_rgh, img_nrm)
    mats = [m_cer, m_pylon, m_win, m_cyan, m_deck]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_pod(cx, cy, cz, r, is_main=False):
        # Smooth Art-Deco Kaminoan curved bell under-hull
        under_prof = [
            (r * 0.20, -r * 0.44),
            (r * 0.36, -r * 0.30),
            (r * 0.60, -r * 0.18),
            (r * 0.84, -r * 0.08),
            (r * 1.00, -r * 0.01),
            (r * 1.03, r * 0.03),
            (r * 0.98, r * 0.06),
            (r * 0.76, r * 0.08),
        ]
        add_lathe(bm, under_prof, 40, (cx, cy, cz), mat_idx=0, uv_layer=uv, u_tile=5.0, v_tile=1.5, cap_bot=True)
        # Sleek cyan perimeter landing apron runway beacon ring
        add_lathe(bm, [(r * 1.035, r * 0.008), (r * 1.035, r * 0.024)], 40, (cx, cy, cz), mat_idx=3, uv_layer=uv, u_tile=4.0, v_tile=1.0)
        # Wrap-around lit observation window gallery drum
        add_lathe(bm, [(r * 0.74, r * 0.08), (r * 0.74, r * 0.19)], 36, (cx, cy, cz), mat_idx=2, uv_layer=uv, u_tile=6.0, v_tile=1.0)
        # Curved white-silver storm-wet ceramic dome shell
        add_dome(bm, (cx, cy, cz + r * 0.18), r * 0.74, z_scale=0.58 if not is_main else 0.66, segs=36, rings=12, mat_idx=0, uv_layer=uv)
        # Subtle radial ceramic roof seam fins
        fin_n = 12 if is_main else 8
        for fi in range(fin_n):
            a = (fi / float(fin_n)) * math.tau
            p0 = (cx + math.cos(a) * r * 0.24, cy + math.sin(a) * r * 0.24, cz + r * 0.50)
            p1 = (cx + math.cos(a) * r * 0.76, cy + math.sin(a) * r * 0.76, cz + r * 0.17)
            add_cyl_between(bm, p0, p1, r * 0.018, r * 0.022, segs=6, mat_idx=4, uv_layer=uv)
        # Cantilevered flat circular ship landing pad sticking out from the saucer rim
        pad_a = 0.55 if is_main else math.atan2(cy, cx)
        px = cx + math.cos(pad_a) * r * 1.18
        py = cy + math.sin(pad_a) * r * 1.18
        add_box(bm, ((cx + px) * 0.5, (cy + py) * 0.5, cz + r * 0.02), (r * 0.45, r * 0.14, r * 0.04), rot_z=pad_a, mat_idx=4, uv_layer=uv)
        add_lathe(bm, [(r * 0.18, -r * 0.04), (r * 0.30, 0.0), (r * 0.32, r * 0.03), (r * 0.28, r * 0.04)], 24, (px, py, cz + r * 0.01), mat_idx=4, uv_layer=uv, cap_top=True, cap_bot=True)
        add_lathe(bm, [(r * 0.323, r * 0.012), (r * 0.323, r * 0.026)], 24, (px, py, cz + r * 0.01), mat_idx=3, uv_layer=uv)

        # Heavy tapered fluted hydro-pylon descending deep into the storm ocean with wave-break collars
        pylon_prof = [
            (r * 0.22, -r * 1.95),
            (r * 0.17, -r * 1.35),
            (r * 0.13, -r * 0.90),
            (r * 0.15, -r * 0.62),
            (r * 0.12, -r * 0.42),
            (r * 0.22, -r * 0.28),
        ]
        add_lathe(bm, pylon_prof, 18, (cx, cy, cz), mat_idx=1, uv_layer=uv, u_tile=3.0, v_tile=2.0, cap_bot=True)
        # Wave-break collar ring near sea level
        add_lathe(bm, [(r * 0.24, -r * 0.96), (r * 0.28, -r * 0.90), (r * 0.22, -r * 0.84)], 18, (cx, cy, cz), mat_idx=4, uv_layer=uv)

        # Twin sleek antenna spires crowning the central pod
        if is_main:
            add_lathe(bm, [(r * 0.14, r * 0.62), (r * 0.06, r * 0.95), (r * 0.022, r * 1.35), (r * 0.008, r * 1.56)], 16, (cx, cy, cz), mat_idx=0, uv_layer=uv, cap_top=True)
            add_lathe(bm, [(r * 0.075, r * 0.92), (r * 0.075, r * 0.96)], 16, (cx, cy, cz), mat_idx=3, uv_layer=uv)
            for sgn in (-1.0, 1.0):
                add_cyl_between(bm, (cx + sgn * r * 0.26, cy, cz + r * 0.56), (cx + sgn * r * 0.30, cy, cz + r * 1.08), r * 0.018, r * 0.005, segs=8, mat_idx=1, uv_layer=uv)
        else:
            add_cyl_between(bm, (cx, cy, cz + r * 0.54), (cx, cy, cz + r * 0.88), r * 0.024, r * 0.006, segs=8, mat_idx=1, uv_layer=uv)

    # Central hero pod + 3 flanking tiered satellite pods linked by elevated tubular skybridges
    add_pod(0.0, 0.0, 0.10, 0.26, is_main=True)
    flanks = [
        (0.46, 0.18, 0.04, 0.17),
        (-0.44, 0.24, 0.02, 0.16),
        (-0.08, -0.46, 0.00, 0.18),
    ]
    for fx, fy, fz, fr in flanks:
        add_pod(fx, fy, fz, fr, is_main=False)
        # Sleek tubular elevated glass-gallery skybridge connecting central hub to satellite pod
        p0 = (0.0, 0.0, 0.12)
        p1 = (fx, fy, fz + fr * 0.14)
        add_cyl_between(bm, p0, p1, 0.028, 0.024, segs=12, mat_idx=0, uv_layer=uv)
        add_cyl_between(bm, (0.0, 0.0, 0.132), (fx, fy, fz + fr * 0.14 + 0.012), 0.018, 0.015, segs=10, mat_idx=2, uv_layer=uv)
        # Arch support strut below bridge
        add_cyl_between(bm, (fx * 0.45, fy * 0.45, -0.18), (fx * 0.55, fy * 0.55, 0.08), 0.018, 0.014, segs=8, mat_idx=1, uv_layer=uv)

    mesh = bpy.data.meshes.new("TipocaCityMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("TipocaCity", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def build_umbara_spire(tex_paths):
    img_alb = bpy.data.images.load(tex_paths["umb_alb"])
    img_rgh = bpy.data.images.load(tex_paths["umb_rgh"])
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(tex_paths["umb_nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"
    img_emi = bpy.data.images.load(tex_paths["umb_emi"])

    m_rock = make_pbr_mat("UmbaraBasalt", (1.0, 1.0, 1.0), 0.12, 0.42, img_alb, img_rgh, img_nrm, img_emi, None, 0.25)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(201101)

    rings = []
    n_h = 22
    n_s = 20
    for hi in range(n_h + 1):
        t = hi / float(n_h)
        z = -0.5 + t * 1.0
        # Dramatic curved volcanic fang silhouette with wide eroded base and craggy overhang ledges
        base_r = 0.24 * math.pow(1.0 - t, 0.72) + 0.012
        ledge = 1.0 + 0.22 * math.sin(t * 19.0) * (1.0 - t * 0.5)
        cx = math.sin(t * 2.6) * 0.075
        cy = math.cos(t * 2.1 + 0.4) * 0.055 - 0.055
        twist = t * 1.85
        ring = []
        for si in range(n_s):
            a = (si / float(n_s)) * math.tau + twist
            flute = 1.0 + 0.28 * math.cos(a * 5.0 + t * 3.0) + 0.16 * math.sin(a * 8.0 - t * 5.0)
            jit = rng.uniform(0.92, 1.08)
            r = base_r * ledge * flute * jit
            ring.append(bm.verts.new((cx + math.cos(a) * r, cy + math.sin(a) * r, z)))
        rings.append(ring)

    for hi in range(n_h):
        for si in range(n_s):
            sn = (si + 1) % n_s
            try:
                f = bm.faces.new((rings[hi][si], rings[hi][sn], rings[hi + 1][sn], rings[hi + 1][si]))
                f.material_index = 0
                f.smooth = True
                for lp, uv_c in zip(f.loops, [(si / float(n_s) * 2.0, hi / float(n_h) * 2.0), ((si + 1) / float(n_s) * 2.0, hi / float(n_h) * 2.0), ((si + 1) / float(n_s) * 2.0, (hi + 1) / float(n_h) * 2.0), (si / float(n_s) * 2.0, (hi + 1) / float(n_h) * 2.0)]):
                    lp[uv].uv = uv_c
            except ValueError:
                pass
    # Secondary jagged side crag jutting from lower flank
    add_cyl_between(bm, (0.11, -0.05, -0.48), (0.20, -0.10, -0.06), 0.10, 0.014, segs=12, mat_idx=0, uv_layer=uv)
    add_cyl_between(bm, (-0.12, 0.04, -0.48), (-0.18, 0.08, -0.16), 0.09, 0.018, segs=12, mat_idx=0, uv_layer=uv)

    mesh = bpy.data.meshes.new("UmbaraSpireMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UmbaraSpire", mesh)
    obj.data.materials.append(m_rock)
    bpy.context.collection.objects.link(obj)
    return obj


def build_umbara_flora(tex_paths):
    img_alb = bpy.data.images.load(tex_paths["umb_alb"])
    img_rgh = bpy.data.images.load(tex_paths["umb_rgh"])
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(tex_paths["umb_nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"

    m_bark = make_pbr_mat("UmbaraBark", (0.72, 0.62, 0.90), 0.08, 0.48, img_alb, img_rgh, img_nrm)
    m_cyan = make_pbr_mat("UmbaraBioCyan", (0.16, 0.88, 1.0), 0.05, 0.18, None, None, None, None, (0.20, 0.92, 1.0), 3.8)
    m_mag = make_pbr_mat("UmbaraBioMagenta", (0.86, 0.24, 1.0), 0.05, 0.18, None, None, None, None, (0.84, 0.22, 1.0), 3.4)
    mats = [m_bark, m_cyan, m_mag]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_umbrella_cap(tip, cap_r, mat_idx):
        ox, oy, oz = tip
        prof = [
            (cap_r * 0.16, -cap_r * 0.18),
            (cap_r * 0.45, -cap_r * 0.06),
            (cap_r * 0.96, -cap_r * 0.16),
            (cap_r * 1.02, -cap_r * 0.08),
            (cap_r * 0.72, cap_r * 0.14),
            (cap_r * 0.28, cap_r * 0.28),
            (0.004, cap_r * 0.34),
        ]
        add_lathe(bm, prof, 18, (ox, oy, oz), mat_idx=mat_idx, uv_layer=uv, u_tile=2.0, v_tile=1.0, cap_top=True)
        # Delicate hanging luminous spore tendrils underneath the organic cap
        for ti in range(6):
            ta = (ti / 6.0) * math.tau + ox * 3.0
            tx0 = ox + math.cos(ta) * cap_r * 0.72
            ty0 = oy + math.sin(ta) * cap_r * 0.72
            add_cyl_between(bm, (tx0, ty0, oz - cap_r * 0.12), (tx0 * 1.02, ty0 * 1.02, oz - cap_r * 0.95), cap_r * 0.032, cap_r * 0.008, segs=6, mat_idx=mat_idx, uv_layer=uv)

    # Sweeping curved main trunk (8 segments)
    pts = []
    for i in range(9):
        t = i / 8.0
        pts.append((math.sin(t * 2.1) * 0.065, math.cos(t * 1.7) * 0.04 - 0.04, -0.46 + t * 0.72))
    for i in range(8):
        t = i / 8.0
        r0 = 0.075 * (1.0 - t * 0.58)
        r1 = 0.075 * (1.0 - (t + 0.125) * 0.58)
        add_cyl_between(bm, pts[i], pts[i + 1], r0, r1, segs=10, mat_idx=0, uv_layer=uv)
    # Flared gnarled root buttresses
    for ri in range(5):
        ra = (ri / 5.0) * math.tau
        add_cyl_between(bm, (0.0, 0.0, -0.32), (math.cos(ra) * 0.18, math.sin(ra) * 0.18, -0.50), 0.045, 0.015, segs=8, mat_idx=0, uv_layer=uv)

    # 5 arched organic branches terminating in glowing cyan & magenta ribbed bioluminescent canopies
    branch_defs = [
        (0.0, 0.24, 0.44, 0.16, 1),
        (1.25, 0.26, 0.36, 0.14, 2),
        (2.50, 0.23, 0.40, 0.15, 1),
        (3.85, 0.25, 0.34, 0.13, 2),
        (5.10, 0.21, 0.42, 0.14, 1),
    ]
    for ang, reach, z_end, cap_r, mat_i in branch_defs:
        root_p = pts[5] if mat_i == 1 else pts[4]
        mid_p = (root_p[0] + math.cos(ang) * reach * 0.56, root_p[1] + math.sin(ang) * reach * 0.56, z_end + 0.06)
        end_p = (root_p[0] + math.cos(ang) * reach, root_p[1] + math.sin(ang) * reach, z_end)
        add_cyl_between(bm, root_p, mid_p, 0.028, 0.018, segs=8, mat_idx=0, uv_layer=uv)
        add_cyl_between(bm, mid_p, end_p, 0.018, 0.010, segs=8, mat_idx=0, uv_layer=uv)
        add_umbrella_cap(end_p, cap_r, mat_i)

    # Hero crowning canopy cap
    add_umbrella_cap((pts[-1][0], pts[-1][1], pts[-1][2] + 0.10), 0.20, 1)
    add_cyl_between(bm, pts[-1], (pts[-1][0], pts[-1][1], pts[-1][2] + 0.10), 0.026, 0.014, segs=8, mat_idx=0, uv_layer=uv)

    mesh = bpy.data.meshes.new("UmbaraFloraMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UmbaraFlora", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def build_scarif_citadel(tex_paths):
    img_alb = bpy.data.images.load(tex_paths["cit_alb"])
    img_rgh = bpy.data.images.load(tex_paths["cit_rgh"])
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(tex_paths["cit_nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"

    m_light = make_pbr_mat("CitadelSteel", (0.94, 0.96, 0.98), 0.28, 0.42, img_alb, img_rgh, img_nrm)
    m_dark = make_pbr_mat("CitadelArmor", (0.50, 0.54, 0.60), 0.38, 0.48, img_alb, img_rgh, img_nrm)
    m_amber = make_pbr_mat("CitadelAmberSlits", (1.0, 0.78, 0.34), 0.10, 0.20, None, None, None, None, (1.0, 0.70, 0.24), 3.6)
    mats = [m_light, m_dark, m_amber]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Sleek armored octagonal stepped bunker base
    base_prof = [
        (0.28, -0.50),
        (0.25, -0.38),
        (0.19, -0.32),
        (0.15, -0.26),
        (0.125, -0.22),
    ]
    add_lathe(bm, base_prof, 8, mat_idx=1, uv_layer=uv, u_tile=4.0, v_tile=1.5, cap_top=True, cap_bot=True, smooth=False)

    # 4 flanking blast landing aprons + glowing amber hangar bay portals
    for i in range(4):
        a = i * (math.pi * 0.5)
        cx = math.cos(a) * 0.24
        cy = math.sin(a) * 0.24
        add_box(bm, (cx, cy, -0.41), (0.14, 0.12, 0.08), rot_z=a, mat_idx=1, uv_layer=uv)
        add_box(bm, (cx * 1.15, cy * 1.15, -0.43), (0.04, 0.075, 0.025), rot_z=a, mat_idx=2, uv_layer=uv)

    # Central tapered octagonal armored spire
    spire_prof = [
        (0.112, -0.24),
        (0.096, -0.04),
        (0.078, 0.14),
        (0.060, 0.28),
        (0.048, 0.36),
    ]
    add_lathe(bm, spire_prof, 8, mat_idx=0, uv_layer=uv, u_tile=4.0, v_tile=3.0, cap_top=True, smooth=False)

    # 4 dramatic angled armored buttress pylons clasping the central tower (Rogue One silhouette!)
    for bi in range(4):
        a = bi * (math.pi * 0.5) + math.pi * 0.25
        bx = math.cos(a) * 0.135
        by = math.sin(a) * 0.135
        add_box(bm, (bx, by, -0.14), (0.12, 0.040, 0.44), rot_z=a, rot_y=0.28, mat_idx=1, uv_layer=uv)
        add_box(bm, (math.cos(a) * 0.094, math.sin(a) * 0.094, 0.08), (0.07, 0.028, 0.24), rot_z=a, rot_y=0.14, mat_idx=0, uv_layer=uv)

    # Layered stepped durasteel collar armor tiers + narrow golden-amber command bridge slits (smooth rings)
    for tz, tr in [(-0.18, 0.118), (-0.06, 0.106), (0.06, 0.094), (0.18, 0.080), (0.28, 0.066)]:
        add_lathe(bm, [(tr * 1.06, tz - 0.015), (tr * 1.08, tz), (tr * 0.96, tz + 0.018)], 16, mat_idx=1, uv_layer=uv, smooth=True)
        add_lathe(bm, [(tr * 0.99, tz + 0.020), (tr * 0.99, tz + 0.030)], 16, mat_idx=2, uv_layer=uv, smooth=True)

    # Vertical structural armor fins along the 4 cardinal faces
    for fi in range(4):
        a = fi * (math.pi * 0.5)
        add_box(bm, (math.cos(a) * 0.078, math.sin(a) * 0.078, 0.05), (0.036, 0.016, 0.58), rot_z=a, mat_idx=1, uv_layer=uv)

    # Top cantilevered communications dish deck & lattice antenna mast
    dish_prof = [
        (0.048, 0.34),
        (0.112, 0.38),
        (0.130, 0.395),
        (0.106, 0.41),
        (0.036, 0.39),
    ]
    add_lathe(bm, dish_prof, 24, mat_idx=0, uv_layer=uv, u_tile=4.0, v_tile=1.0, cap_top=True, cap_bot=True, smooth=True)
    # Angled comms transmitter dish
    add_cyl_between(bm, (0.02, 0.0, 0.41), (0.08, 0.0, 0.46), 0.022, 0.055, segs=18, mat_idx=1, uv_layer=uv, smooth=True)
    # Central spire mast
    add_cyl_between(bm, (0.0, 0.0, 0.39), (0.0, 0.0, 0.56), 0.011, 0.004, segs=8, mat_idx=1, uv_layer=uv, smooth=True)

    mesh = bpy.data.meshes.new("ScarifCitadelMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("ScarifCitadel", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tex_paths = generate_textures()

    tipoca = build_tipoca_city(tex_paths)
    export_obj_glb(tipoca, os.path.join(ENV_DIR, "tipoca_city.glb"))
    bpy.data.objects.remove(tipoca, do_unlink=True)

    spire = build_umbara_spire(tex_paths)
    export_obj_glb(spire, os.path.join(ENV_DIR, "umbara_spire.glb"))
    bpy.data.objects.remove(spire, do_unlink=True)

    flora = build_umbara_flora(tex_paths)
    export_obj_glb(flora, os.path.join(ENV_DIR, "umbara_flora.glb"))
    bpy.data.objects.remove(flora, do_unlink=True)

    citadel = build_scarif_citadel(tex_paths)
    export_obj_glb(citadel, os.path.join(ENV_DIR, "scarif_citadel.glb"))
    bpy.data.objects.remove(citadel, do_unlink=True)


if __name__ == "__main__":
    main()
