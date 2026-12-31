import os
import math
import random
import tempfile
import bpy
import bmesh
import mathutils
import numpy as np

# Omega Squadrons v0.30.0 - Film-Reference AAA Maw Installation Landmark Builder
# Builds res://assets/env/maw_installation_aaa.glb with 2K procedural PBR maps
# (Albedo, Normal, ORM, Emissive) and renders close-up & hero verification shots.
# Strictly 7-bit ASCII.

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "maw_installation_aaa.glb")
TEX_DIR = os.path.join(tempfile.gettempdir(), "omega_maw_aaa_build")
os.makedirs(TEX_DIR, exist_ok=True)


def save_png_from_rgba(path, arr_rgba_u8):
    h, w, _ = arr_rgba_u8.shape
    img = bpy.data.images.new(os.path.basename(path), width=w, height=h, alpha=True)
    # Blender image pixels are bottom-to-top float32 RGBA
    f = (arr_rgba_u8[::-1, :, :].astype(np.float32) / 255.0).ravel()
    img.pixels.foreach_set(f)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    return img


def height_to_normal(height_f, strength=3.0):
    gx = np.roll(height_f, -1, axis=1) - np.roll(height_f, 1, axis=1)
    gy = np.roll(height_f, -1, axis=0) - np.roll(height_f, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(height_f)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    r = np.clip((nx * inv * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((ny * inv * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((nz * inv * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    a = np.full_like(r, 255)
    return np.stack([r, g, b, a], axis=-1)


def value_noise_2d(h, w, cells_y, cells_x, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((cells_y, cells_x), dtype=np.float32)
    y = np.linspace(0, cells_y, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0, cells_x, w, endpoint=False, dtype=np.float32)
    yi = np.floor(y).astype(np.int32)
    xi = np.floor(x).astype(np.int32)
    yf = (y - yi)[:, None]
    xf = (x - xi)[None, :]
    sy = yf * yf * (3.0 - 2.0 * yf)
    sx = xf * xf * (3.0 - 2.0 * xf)
    y0 = yi % cells_y
    y1 = (yi + 1) % cells_y
    x0 = xi % cells_x
    x1 = (xi + 1) % cells_x
    c00 = grid[np.ix_(y0, x0)]
    c10 = grid[np.ix_(y0, x1)]
    c01 = grid[np.ix_(y1, x0)]
    c11 = grid[np.ix_(y1, x1)]
    top = c00 * (1.0 - sx) + c10 * sx
    bot = c01 * (1.0 - sx) + c11 * sx
    return top * (1.0 - sy) + bot * sy


def generate_imperial_pbr_2k():
    n = 1024  # crisp 1K->tiled 2K detail across UV blocks, fast & clean GLB size (~5MB)
    rng = np.random.default_rng(4207)

    # Multi-scale weathered Imperial durasteel hull paneling
    f1 = value_noise_2d(n, n, 8, 8, 11)
    f2 = value_noise_2d(n, n, 24, 24, 23)
    f3 = value_noise_2d(n, n, 96, 96, 37)
    grime = f1 * 0.45 + f2 * 0.35 + f3 * 0.20

    # Rectangular staggered armor plates + recessed seams + louver bands
    albedo_h = np.full((n, n), 0.56, dtype=np.float32)
    height = np.full((n, n), 0.60, dtype=np.float32)
    rough = np.full((n, n), 0.46, dtype=np.float32)
    metal = np.full((n, n), 0.62, dtype=np.float32)
    ao = np.full((n, n), 0.94, dtype=np.float32)
    emissive = np.zeros((n, n, 3), dtype=np.float32)

    # Macro hull plates
    for _ in range(260):
        px = int(rng.integers(0, n))
        py = int(rng.integers(0, n))
        pw = int(rng.integers(32, 168))
        ph = int(rng.integers(20, 112))
        tone = float(rng.uniform(0.38, 0.72))
        dh = float(rng.uniform(-0.14, 0.16))
        dr = float(rng.uniform(0.30, 0.64))
        dm = float(rng.uniform(0.48, 0.84))
        xs = np.arange(px, px + pw) % n
        ys = np.arange(py, py + ph) % n
        albedo_h[np.ix_(ys, xs)] = tone
        height[np.ix_(ys, xs)] = 0.58 + dh
        rough[np.ix_(ys, xs)] = dr
        metal[np.ix_(ys, xs)] = dm
        # Dark beveled seam around plate perimeter
        for b in (0, 1, pw - 2, pw - 1):
            bx = (px + b) % n
            height[ys, bx] -= 0.22
            ao[ys, bx] *= 0.52
            albedo_h[ys, bx] *= 0.62
        for b in (0, 1, ph - 2, ph - 1):
            by = (py + b) % n
            height[by, xs] -= 0.22
            ao[by, xs] *= 0.52
            albedo_h[by, xs] *= 0.62

    # Crisp horizontal deck trench ribs & vertical bulkhead lines
    for row in range(0, n, 64):
        height[row : row + 3, :] -= 0.28
        ao[row : row + 5, :] *= 0.55
        albedo_h[row : row + 3, :] *= 0.55
    for col in range(0, n, 128):
        height[:, col : col + 2] -= 0.24
        ao[:, col : col + 4] *= 0.62

    # Micro vents & cooling louver clusters
    for _ in range(95):
        vx = int(rng.integers(8, n - 48))
        vy = int(rng.integers(8, n - 48))
        vw = int(rng.integers(18, 42))
        vh = int(rng.integers(12, 32))
        for k in range(0, vh, 4):
            height[vy + k : vy + k + 2, vx : vx + vw] -= 0.34
            ao[vy + k : vy + k + 2, vx : vx + vw] *= 0.42
            albedo_h[vy + k : vy + k + 2, vx : vx + vw] *= 0.48

    # Tiny Imperial viewport window bands (clustered along deck bands, crisp warm ivory & cool cyan)
    for band_y in range(28, n - 24, 64):
        for seg in range(14):
            wx0 = int(rng.integers(6, n - 72))
            count = int(rng.integers(4, 14))
            is_cyan = (rng.random() < 0.28)
            wcol = np.array([0.45, 0.88, 1.0], dtype=np.float32) if is_cyan else np.array([1.0, 0.88, 0.68], dtype=np.float32)
            for wi in range(count):
                if rng.random() < 0.25:
                    continue
                x_pos = (wx0 + wi * 5) % (n - 4)
                y_pos = band_y + int(rng.integers(-3, 4))
                emissive[y_pos : y_pos + 3, x_pos : x_pos + 3, :] = wcol * float(rng.uniform(0.70, 1.0))

    # Apply subtle soot/grime weathering & cool battleship steel tint
    base = np.clip(albedo_h * (0.82 + 0.32 * grime), 0.14, 0.82)
    alb_r = np.clip(base * 0.92 * 255.0, 0, 255).astype(np.uint8)
    alb_g = np.clip(base * 0.96 * 255.0, 0, 255).astype(np.uint8)
    alb_b = np.clip(base * 1.02 * 255.0, 0, 255).astype(np.uint8)
    alb_a = np.full((n, n), 255, dtype=np.uint8)
    alb_img = save_png_from_rgba(os.path.join(TEX_DIR, "maw_imp_albedo.png"), np.stack([alb_r, alb_g, alb_b, alb_a], axis=-1))

    norm_img = save_png_from_rgba(os.path.join(TEX_DIR, "maw_imp_normal.png"), height_to_normal(height + f3 * 0.08, 4.2))

    ao_u8 = np.clip(ao * (0.88 + 0.12 * grime) * 255.0, 0, 255).astype(np.uint8)
    r_u8 = np.clip((rough + (grime - 0.5) * 0.24) * 255.0, 42, 235).astype(np.uint8)
    m_u8 = np.clip(metal * 255.0, 60, 235).astype(np.uint8)
    orm_img = save_png_from_rgba(os.path.join(TEX_DIR, "maw_imp_orm.png"), np.stack([ao_u8, r_u8, m_u8, alb_a], axis=-1))

    em_u8 = np.clip(emissive * 255.0, 0, 255).astype(np.uint8)
    em_img = save_png_from_rgba(os.path.join(TEX_DIR, "maw_imp_emissive.png"), np.concatenate([em_u8, alb_a[:, :, None]], axis=-1))
    return alb_img, norm_img, orm_img, em_img


def generate_asteroid_pbr_2k():
    n = 1024
    f1 = value_noise_2d(n, n, 6, 6, 101)
    f2 = value_noise_2d(n, n, 18, 18, 202)
    f3 = value_noise_2d(n, n, 54, 54, 303)
    f4 = value_noise_2d(n, n, 160, 160, 404)
    ridged = 1.0 - np.abs(f2 * 2.0 - 1.0)
    strata = np.sin((np.linspace(0, 18.0 * math.pi, n)[:, None] + f1 * 6.0)) * 0.5 + 0.5
    h = np.clip(f1 * 0.34 + ridged * 0.32 + f3 * 0.20 + f4 * 0.14 + strata * 0.08, 0.0, 1.0)

    # Dark volcanic iron-basalt rock with subtle golden Akkadese dust veins in crevices
    crevice = np.clip(1.0 - ridged, 0.0, 1.0) ** 2.2
    base_v = 0.09 + 0.24 * h
    r = np.clip((base_v * 1.10 + crevice * 0.14) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((base_v * 0.96 + crevice * 0.09) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((base_v * 0.88 + crevice * 0.04) * 255.0, 0, 255).astype(np.uint8)
    a = np.full((n, n), 255, dtype=np.uint8)
    alb = save_png_from_rgba(os.path.join(TEX_DIR, "maw_rock_albedo.png"), np.stack([r, g, b, a], axis=-1))
    nrm = save_png_from_rgba(os.path.join(TEX_DIR, "maw_rock_normal.png"), height_to_normal(h, 6.2))
    ao_u8 = np.clip((0.55 + 0.45 * h) * 255.0, 0, 255).astype(np.uint8)
    r_u8 = np.clip((0.76 + 0.20 * (1.0 - h)) * 255.0, 150, 250).astype(np.uint8)
    m_u8 = np.clip((0.06 + 0.16 * ridged) * 255.0, 0, 80).astype(np.uint8)
    orm = save_png_from_rgba(os.path.join(TEX_DIR, "maw_rock_orm.png"), np.stack([ao_u8, r_u8, m_u8, a], axis=-1))
    return alb, nrm, orm


def make_pbr_mat(name, alb_img, norm_img, orm_img, em_img=None, em_strength=2.8, tint=(1.0, 1.0, 1.0), uv_scale=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = alb_img
    nt.links.new(mp.outputs["Vector"], t_alb.inputs["Vector"])
    if tint != (1.0, 1.0, 1.0):
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(t_alb.outputs["Color"], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = norm_img
    t_nrm.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mp.outputs["Vector"], t_nrm.inputs["Vector"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.15
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = orm_img
    t_orm.image.colorspace_settings.name = "Non-Color"
    nt.links.new(mp.outputs["Vector"], t_orm.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if em_img is not None:
        t_em = nt.nodes.new("ShaderNodeTexImage")
        t_em.image = em_img
        nt.links.new(mp.outputs["Vector"], t_em.inputs["Vector"])
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = em_strength
    return mat


def make_emissive_mat(name, col, strength=5.0, metallic=0.1, roughness=0.25):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (col[0], col[1], col[2], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Emission Color"].default_value = (col[0], col[1], col[2], 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def apply_box_uvs(bm, scale=0.045):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def add_beveled_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), bevel_w=0.28, mat_idx=0):
    prev_faces = set(bm.faces)
    mat_t = mathutils.Matrix.Translation(center) @ mathutils.Euler(rot_euler).to_matrix().to_4x4()
    mat_s = mathutils.Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t @ mat_s)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=2, affect="EDGES", clamp_overlap=True)
    for fc in bm.faces:
        if fc not in prev_faces:
            fc.material_index = mat_idx


def add_beveled_cyl(bm, center, r_bot, r_top, depth, segs=32, rot_euler=(0.0, 0.0, 0.0), bevel_w=0.22, mat_idx=0):
    prev_faces = set(bm.faces)
    mat_t = mathutils.Matrix.Translation(center) @ mathutils.Euler(rot_euler).to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=depth,
        matrix=mat_t,
    )
    verts = res["verts"]
    cap_edges = [e for v in verts for e in v.link_edges if abs((e.verts[0].co - e.verts[1].co).dot(mathutils.Vector((0, 0, 1)))) < depth * 0.25]
    cap_edges = list(set(cap_edges))
    if bevel_w > 0.0 and cap_edges:
        bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel_w, segments=2, affect="EDGES", clamp_overlap=True)
    for fc in bm.faces:
        if fc not in prev_faces:
            fc.material_index = mat_idx


def add_torus_ring(bm, center, major_r, minor_r, seg_maj=40, seg_min=16, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    xf = mathutils.Matrix.Translation(center) @ mathutils.Euler(rot_euler).to_matrix().to_4x4()
    rings = []
    for i in range(seg_maj):
        a = (i / seg_maj) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(seg_min):
            b = (j / seg_min) * math.tau
            cb, sb = math.cos(b), math.sin(b)
            r = major_r + minor_r * cb
            p = xf @ mathutils.Vector((r * ca, r * sa, minor_r * sb))
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(seg_maj):
        r0 = rings[i]
        r1 = rings[(i + 1) % seg_maj]
        for j in range(seg_min):
            jn = (j + 1) % seg_min
            f = bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
            f.material_index = mat_idx
            f.smooth = True


def add_beam_between(bm, p0, p1, width, height, mat_idx=1):
    v0 = mathutils.Vector(p0)
    v1 = mathutils.Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-4:
        return
    prev_faces = set(bm.faces)
    mid = (v0 + v1) * 0.5
    q = diff.normalized().to_track_quat("Z", "Y")
    xf = mathutils.Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ mathutils.Matrix.Diagonal((width, height, length, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    bmesh.ops.bevel(bm, geom=edges, offset=min(width, height) * 0.12, segments=1, affect="EDGES", clamp_overlap=True)
    for fc in bm.faces:
        if fc not in prev_faces:
            fc.material_index = mat_idx


def build_sculpted_asteroid(name, center, radii, seed, mat_rock):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    rng = random.Random(seed)
    # Deterministic crater sites
    craters = []
    for _ in range(9):
        d = mathutils.Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
        craters.append((d, rng.uniform(0.24, 0.58), rng.uniform(0.08, 0.22)))
    off = mathutils.Vector((seed * 3.17, seed * 7.41, seed * 5.29))
    for v in bm.verts:
        n = v.co.normalized()
        p = n * 2.1 + off
        # Layered ridged multi-octave procedural crags
        n1 = mathutils.noise.noise(p)
        n2 = 1.0 - abs(mathutils.noise.noise(p * 2.3 + mathutils.Vector((4.1, -2.7, 1.9))))
        n3 = mathutils.noise.noise(p * 5.1 + mathutils.Vector((-3.2, 6.4, -1.5)))
        disp = 1.0 + 0.24 * n1 + 0.18 * (n2 - 0.5) + 0.07 * n3
        # Stratified angular planes
        disp *= 0.94 + 0.10 * math.sin(n.z * 7.5 + n1 * 2.4)
        # Impact craters with raised rims
        for cd, cr, depth in craters:
            ang_d = (n - cd).length
            if ang_d < cr:
                u = ang_d / cr
                bowl = (u * u - 1.0) * depth
                rim = math.exp(-((u - 0.88) ** 2) / 0.018) * (depth * 0.35)
                disp += bowl + rim
        v.co = mathutils.Vector((
            n.x * radii[0] * disp + center[0],
            n.y * radii[1] * disp + center[1],
            n.z * radii[2] * disp + center[2],
        ))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    apply_box_uvs(bm, scale=0.025)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat_rock)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_station_structure(mats):
    # Materials index map:
    # 0 = Imperial primary durasteel hull (windows/emissive)
    # 1 = Imperial dark gunmetal frame/truss/greebles
    # 2 = Imperial light-armor bevel trim
    # 3 = Cyan hypermatter reactor & mag-con hangar shield glow
    # 4 = Warm amber command beacon & docking guide lights
    bm = bmesh.new()

    # 1. Central Armored Octagonal Core Hub (multi-tiered beveled rings & armored decks)
    add_beveled_cyl(bm, (0, 0, 0), 22.0, 20.5, 11.5, segs=32, bevel_w=0.65, mat_idx=0)
    add_beveled_cyl(bm, (0, 0, 8.2), 17.5, 15.2, 6.2, segs=32, bevel_w=0.50, mat_idx=0)
    add_beveled_cyl(bm, (0, 0, -8.5), 16.5, 19.2, 6.8, segs=32, bevel_w=0.50, mat_idx=1)

    # Recessed equatorial trench collar with 16 armored buttress ribs & glowing reactor slits
    add_torus_ring(bm, (0, 0, 0.0), 21.8, 0.72, seg_maj=48, seg_min=16, mat_idx=2)
    add_torus_ring(bm, (0, 0, 5.4), 19.8, 0.45, seg_maj=48, seg_min=12, mat_idx=1)
    add_torus_ring(bm, (0, 0, -5.4), 19.8, 0.45, seg_maj=48, seg_min=12, mat_idx=1)
    for i in range(16):
        a = (i / 16.0) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        add_beveled_box(bm, (ca * 21.4, sa * 21.4, 0.0), (2.8, 1.5, 10.6), (0, 0, a), 0.22, mat_idx=2)
        if i % 2 == 0:
            add_beveled_box(bm, (ca * 18.8, sa * 18.8, 8.4), (3.4, 1.6, 5.6), (0, 0, a), 0.18, mat_idx=1)

    # 2. Iconic Dorsal Imperial Command Citadel Tower & Sloped Bridge Wings (ISD / Rogue One lineage)
    add_beveled_cyl(bm, (0, 0, 14.2), 9.6, 7.2, 7.6, segs=8, rot_euler=(0, 0, math.pi / 8.0), bevel_w=0.45, mat_idx=0)
    # Armored sloped buttress fins flanking the tower neck
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, (sx * 8.2, 0, 14.0), (4.2, 5.4, 7.4), (0, sx * 0.22, 0), 0.30, mat_idx=2)
    # Stepped trapezoidal Imperial command bridge head
    add_beveled_box(bm, (0, 0, 20.6), (17.2, 7.4, 4.8), (0, 0, 0), 0.42, mat_idx=0)
    add_beveled_box(bm, (0, 0, 23.8), (13.6, 5.8, 2.2), (0, 0, 0), 0.30, mat_idx=2)
    # Recessed dark bridge viewport strip with 7 vertical Imperial armored mullions & warm interior glow
    for sy in (-1.0, 1.0):
        vy = sy * 3.68
        add_beveled_box(bm, (0, vy, 21.0), (11.8, 0.32, 1.05), (0, 0, 0), 0.04, mat_idx=4)
        add_beveled_box(bm, (0, vy + sy * 0.24, 21.65), (12.6, 0.72, 0.40), (0, 0, 0), 0.08, mat_idx=1)
        add_beveled_box(bm, (0, vy + sy * 0.24, 20.35), (12.6, 0.72, 0.40), (0, 0, 0), 0.08, mat_idx=1)
        for mi in range(-3, 4):
            add_beveled_box(bm, (mi * 1.78, vy + sy * 0.14, 21.0), (0.34, 0.56, 1.25), (0, 0, 0), 0.04, mat_idx=1)
    # Dorsal twin ISD-style geodesic deflector-shield domes on collared pedestals
    for sx in (-5.8, 5.8):
        add_beveled_cyl(bm, (sx, 0, 26.2), 1.5, 1.25, 2.6, segs=24, bevel_w=0.14, mat_idx=1)
        res = bmesh.ops.create_icosphere(
            bm,
            subdivisions=2,
            radius=2.15,
            matrix=mathutils.Matrix.Translation((sx, 0, 28.8)),
        )
        for v in res["verts"]:
            for f in v.link_faces:
                f.material_index = 2
        add_torus_ring(bm, (sx, 0, 28.8), 2.20, 0.16, seg_maj=24, seg_min=10, mat_idx=1)
    # Central dorsal communications & tractor-array spire mast
    add_beveled_cyl(bm, (0, 0, 30.8), 1.4, 0.38, 12.0, segs=24, bevel_w=0.10, mat_idx=1)
    add_beveled_box(bm, (0, 0, 33.8), (7.6, 0.65, 0.65), (0, 0, 0), 0.08, mat_idx=2)
    add_beveled_box(bm, (0, 0, 36.2), (0.65, 5.2, 0.65), (0, 0, 0), 0.08, mat_idx=2)

    # 3. Ventral Hypermatter Superweapon Reactor Core Spire (recessed glowing cyan containment slits!)
    add_beveled_cyl(bm, (0, 0, -17.8), 8.2, 12.6, 12.2, segs=32, bevel_w=0.45, mat_idx=1)
    add_beveled_cyl(bm, (0, 0, -28.0), 4.6, 7.6, 9.2, segs=32, bevel_w=0.35, mat_idx=0)
    add_beveled_cyl(bm, (0, 0, -35.8), 1.2, 4.2, 7.4, segs=24, bevel_w=0.20, mat_idx=1)
    for rz, rr in [(-14.5, 11.4), (-20.2, 9.4), (-25.8, 7.2), (-30.6, 5.2)]:
        add_torus_ring(bm, (0, 0, rz), rr, 0.22, seg_maj=36, seg_min=12, mat_idx=3)
        add_torus_ring(bm, (0, 0, rz + 0.42), rr + 0.35, 0.24, seg_maj=36, seg_min=10, mat_idx=1)
        add_torus_ring(bm, (0, 0, rz - 0.42), rr + 0.35, 0.24, seg_maj=36, seg_min=10, mat_idx=1)
    # 8 Ventral curved radiator fins shielding the reactor core
    for i in range(8):
        a = (i / 8.0) * math.tau + math.pi / 8.0
        ca, sa = math.cos(a), math.sin(a)
        add_beveled_box(bm, (ca * 10.6, sa * 10.6, -19.5), (4.8, 0.95, 16.5), (0, 0, a), 0.16, mat_idx=2)

    # 4. North & South Cantilevered OPEN Armored Starfighter Hangar Bays with Recessed Cyan Mag-Con Fields
    for sy in (-1.0, 1.0):
        yc = sy * 27.5
        # Solid armored back bulkhead connecting to central core
        add_beveled_box(bm, (0, yc - sy * 5.2, 0.0), (19.6, 5.8, 11.4), (0, 0, 0), 0.36, mat_idx=0)
        # Roof & floor cantilevered armored hangar decks
        add_beveled_box(bm, (0, yc + sy * 1.4, 4.7), (19.6, 13.8, 2.2), (0, 0, 0), 0.32, mat_idx=2)
        add_beveled_box(bm, (0, yc + sy * 1.4, -4.7), (19.6, 13.8, 2.2), (0, 0, 0), 0.32, mat_idx=2)
        # Left & right thick sloped cheek walls framing open interior cavern
        for sx in (-1.0, 1.0):
            add_beveled_box(bm, (sx * 8.6, yc + sy * 1.2, 0.0), (2.8, 13.4, 9.2), (0, 0, 0), 0.28, mat_idx=0)
            add_beveled_box(bm, (sx * 10.8, yc - sy * 0.4, 0.0), (2.4, 10.5, 6.2), (0, sx * 0.28, 0), 0.24, mat_idx=1)
            # Crisp thin amber landing-guide strips flanking bay mouth
            add_beveled_box(bm, (sx * 7.3, yc + sy * 7.9, 0.0), (0.28, 0.28, 5.4), (0, 0, 0), 0.03, mat_idx=4)
        # Interior illuminated dark floor strips & recessed glowing cyan mag-con atmospheric barrier!
        add_beveled_box(bm, (0, yc + sy * 5.2, 0.0), (14.4, 0.22, 6.9), (0, 0, 0), 0.02, mat_idx=3)
        # Structural gantry ribs spanning the hangar roof mouth
        for gx in (-4.5, 0.0, 4.5):
            add_beveled_box(bm, (gx, yc + sy * 6.8, 3.6), (0.65, 2.4, 0.65), (0, 0, 0), 0.06, mat_idx=1)

    # 5. Massive East & West Structural Girder Bridges anchoring into flanking Asteroids (+56 / -56)
    for sx in (-1.0, 1.0):
        x0 = sx * 20.5
        x1 = sx * 60.0
        # 4 heavy corner chords
        for cy in (-4.4, 4.4):
            for cz in (-3.6, 3.6):
                add_beam_between(bm, (x0, cy, cz), (x1, cy, cz), 1.25, 1.25, mat_idx=1)
        # Central armored pressurized transit corridor tube
        add_beveled_cyl(bm, ((x0 + x1) * 0.5, 0, 0), 2.5, 2.5, abs(x1 - x0), segs=24, rot_euler=(0, math.pi * 0.5, 0), bevel_w=0.14, mat_idx=0)
        # Diagonal K-truss bracing bays along bridge span
        bays = 6
        for bi in range(bays):
            xa = x0 + (x1 - x0) * (bi / bays)
            xb = x0 + (x1 - x0) * ((bi + 1) / bays)
            # Vertical & horizontal ring frame at xa
            for cy in (-4.4, 4.4):
                add_beam_between(bm, (xa, cy, -3.6), (xa, cy, 3.6), 0.72, 0.72, mat_idx=2)
                add_beam_between(bm, (xa, cy, -3.6), (xb, cy, 3.6), 0.58, 0.58, mat_idx=1)
                add_beam_between(bm, (xa, cy, 3.6), (xb, cy, -3.6), 0.58, 0.58, mat_idx=1)
            for cz in (-3.6, 3.6):
                add_beam_between(bm, (xa, -4.4, cz), (xa, 4.4, cz), 0.72, 0.72, mat_idx=2)
                add_beam_between(bm, (xa, -4.4, cz), (xb, 4.4, cz), 0.52, 0.52, mat_idx=1)
        # Asteroid Anchor Clamp Collar & Armored Drill-Piercing Pylons
        add_beveled_cyl(bm, (sx * 54.0, 0, 0), 7.8, 6.8, 5.2, segs=24, rot_euler=(0, math.pi * 0.5, 0), bevel_w=0.30, mat_idx=2)
        add_torus_ring(bm, (sx * 51.4, 0, 0), 7.1, 0.18, seg_maj=28, seg_min=10, rot_euler=(0, math.pi * 0.5, 0), mat_idx=4)
        for ci in range(4):
            ca = ci * math.pi * 0.5 + math.pi * 0.25
            add_beam_between(
                bm,
                (sx * 52.0, math.cos(ca) * 6.8, math.sin(ca) * 6.8),
                (sx * 64.0, math.cos(ca) * 11.5, math.sin(ca) * 11.5),
                1.45,
                1.45,
                mat_idx=1,
            )

    # 6. Satellite Parabolic Gravitational-Stabilizer Dish Arrays on Asteroid Outposts
    for sx, sy, sz, tilt_y in [(-58.0, 4.0, 17.0, -0.35), (59.0, -5.0, 15.5, 0.38)]:
        add_beveled_cyl(bm, (sx, sy, sz - 4.0), 4.6, 3.2, 7.5, segs=24, bevel_w=0.22, mat_idx=0)
        add_torus_ring(bm, (sx, sy, sz + 1.5), 6.2, 0.55, seg_maj=32, seg_min=12, rot_euler=(0.25, tilt_y, 0.0), mat_idx=2)
        add_beveled_cyl(bm, (sx, sy, sz + 1.0), 2.0, 6.1, 2.2, segs=32, rot_euler=(0.25, tilt_y, 0.0), bevel_w=0.14, mat_idx=1)
        add_beveled_cyl(bm, (sx, sy, sz + 4.4), 0.75, 0.25, 6.2, segs=16, rot_euler=(0.25, tilt_y, 0.0), bevel_w=0.05, mat_idx=3)

    # 7. Exterior Orbital Sensor Ring encircling Central Citadel (iconic black-site silhouette)
    add_torus_ring(bm, (0, 0, -2.5), 32.5, 1.35, seg_maj=56, seg_min=16, mat_idx=1)
    add_torus_ring(bm, (0, 0, -2.5), 33.85, 0.18, seg_maj=56, seg_min=10, mat_idx=3)
    for i in range(8):
        a = (i / 8.0) * math.tau + math.pi / 8.0
        ca, sa = math.cos(a), math.sin(a)
        add_beam_between(bm, (ca * 21.0, sa * 21.0, -2.5), (ca * 32.2, sa * 32.2, -2.5), 1.4, 1.2, mat_idx=2)
        add_beveled_box(bm, (ca * 32.5, sa * 32.5, -2.5), (3.6, 3.6, 4.4), (0, 0, a), 0.24, mat_idx=0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Keep viewport windows strictly on vertical/sloped hull walls (never on flat horizontal roofs!)
    for fc in bm.faces:
        if fc.material_index == 0 and abs(fc.normal.z) > 0.72:
            fc.material_index = 2
    apply_box_uvs(bm, scale=0.038)
    mesh = bpy.data.meshes.new("MawInstallation_Structure")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("MawInstallation_Citadel", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def render_verification_shots(out_dir):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = 1280
    sc.render.resolution_y = 720
    sc.world = bpy.data.worlds.new("MawPreviewWorld")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.015, 0.018, 0.030, 1.0)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.7

    # Key warm golden accretion rim light from Left Black Hole
    l1_d = bpy.data.lights.new("WarmAccretionKey", "SUN")
    l1_d.energy = 4.2
    l1_d.color = (1.0, 0.78, 0.52)
    l1 = bpy.data.objects.new("WarmAccretionKey", l1_d)
    l1.rotation_euler = (math.radians(52), 0, math.radians(-48))
    sc.collection.objects.link(l1)

    # Cool blue-cyan rim light from Right Black Hole
    l2_d = bpy.data.lights.new("CoolAccretionRim", "SUN")
    l2_d.energy = 2.6
    l2_d.color = (0.48, 0.78, 1.0)
    l2 = bpy.data.objects.new("CoolAccretionRim", l2_d)
    l2.rotation_euler = (math.radians(38), 0, math.radians(135))
    sc.collection.objects.link(l2)

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.lens = 38.0
    cam = bpy.data.objects.new("PreviewCam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam

    def shoot(pos, tgt, fname):
        cam.location = mathutils.Vector(pos)
        d = mathutils.Vector(tgt) - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out_dir, fname)
        bpy.ops.render.render(write_still=True)

    shoot((92.0, -135.0, 48.0), (0.0, 0.0, 2.0), "maw_aaa_hero.png")
    shoot((34.0, -56.0, 22.0), (4.0, 0.0, 8.0), "maw_aaa_closeup.png")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    imp_alb, imp_nrm, imp_orm, imp_em = generate_imperial_pbr_2k()
    rock_alb, rock_nrm, rock_orm = generate_asteroid_pbr_2k()

    mat_imp_hull = make_pbr_mat("Maw_ImperialHull", imp_alb, imp_nrm, imp_orm, imp_em, em_strength=3.6, tint=(0.94, 0.97, 1.02), uv_scale=1.0)
    mat_imp_dark = make_pbr_mat("Maw_ImperialDark", imp_alb, imp_nrm, imp_orm, None, tint=(0.48, 0.52, 0.58), uv_scale=1.4)
    mat_imp_trim = make_pbr_mat("Maw_ImperialTrim", imp_alb, imp_nrm, imp_orm, None, tint=(1.12, 1.14, 1.18), uv_scale=1.2)
    mat_cyan = make_emissive_mat("Maw_CyanCore", (0.14, 0.72, 1.0), strength=3.4)
    mat_amber = make_emissive_mat("Maw_AmberBeacon", (1.0, 0.62, 0.18), strength=2.6)
    mat_rock = make_pbr_mat("Maw_BasaltRock", rock_alb, rock_nrm, rock_orm, None, uv_scale=1.0)

    # Build Imperial Citadel + Flanking Anchored Basalt Asteroids + Ventral Tethered Rock
    build_station_structure([mat_imp_hull, mat_imp_dark, mat_imp_trim, mat_cyan, mat_amber])
    build_sculpted_asteroid("MawAsteroid_West", (-74.0, 3.0, -2.0), (24.0, 21.0, 19.0), 701, mat_rock)
    build_sculpted_asteroid("MawAsteroid_East", (76.0, -4.0, 1.0), (26.0, 20.0, 21.0), 809, mat_rock)
    build_sculpted_asteroid("MawAsteroid_Lower", (14.0, 12.0, -49.0), (19.0, 17.0, 13.0), 919, mat_rock)

    # Pack images cleanly into Blender before GLB export
    bpy.ops.file.pack_all()

    # Export clean GLB
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    print("EXPORTED_MAW_AAA:", OUT_GLB, "bytes=", os.path.getsize(OUT_GLB))

    # Render mandatory close-up & hero verification shots
    render_verification_shots(TEX_DIR)
    print("RENDERED_VERIFICATION_SHOTS:", TEX_DIR)


if __name__ == "__main__":
    main()
