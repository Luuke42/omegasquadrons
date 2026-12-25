# ==============================================================================
# Omega Squadrons v0.25.7 - XHigh Film-Reference Death Star Surface Mega-Kit
# Episode IV: A New Hope / ILM Studio Miniature Death Star Surface Modules
#
# Exports 4 beveled, multi-tiered AAA surface modules packed in ONE GLB:
#   1. DS_Mod_CitadelTower   - Stepped 4-tier Imperial sensor/command tower
#   2. DS_Mod_ArmorPlateau   - Wide terraced armor block w/ recessed cooling pit
#   3. DS_Mod_BunkerComplex  - Multi-bay power/hangar bunker w/ blast shields
#   4. DS_Mod_BastionBlock   - Chamfered heavy gun-deck bastion w/ buttresses
#
# Normalized unit footprint (~1.0 x H x 1.0, base at Y=0 in Godot / Z=0 in Blender)
# so MultiMeshInstance3D can scatter 2,400+ instances seamlessly across a 36km
# curved Death Star hemisphere in just 4 GPU draw calls! Strictly 7-bit ASCII.
# ==============================================================================

import os
import math
import bpy
import bmesh
from mathutils import Vector, Matrix

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "ds_surface_modules_aaa.glb")
OUT_PREVIEW = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0257_ds_modules_studio.png"
)


def _clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _make_mat():
    mat = bpy.data.materials.new("DS_ILM_ArmorSteel")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.56, 0.59, 0.63, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.30
        bsdf.inputs["Roughness"].default_value = 0.54
    return mat


def _add_chamfer_box(bm, cx, cy, z0, sx, sy, sz, bevel=0.014, taper_top=1.0):
    """Add a beveled box/frustum centered at (cx, cy) spanning Z in [z0, z0+sz]."""
    hx, hy = sx * 0.5, sy * 0.5
    hx_t, hy_t = hx * taper_top, hy * taper_top
    z1 = z0 + sz
    coords = [
        (cx - hx,   cy - hy,   z0),
        (cx + hx,   cy - hy,   z0),
        (cx + hx,   cy + hy,   z0),
        (cx - hx,   cy + hy,   z0),
        (cx - hx_t, cy - hy_t, z1),
        (cx + hx_t, cy - hy_t, z1),
        (cx + hx_t, cy + hy_t, z1),
        (cx - hx_t, cy + hy_t, z1),
    ]
    vs = [bm.verts.new(c) for c in coords]
    face_idx = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    new_faces = []
    for fi in face_idx:
        new_faces.append(bm.faces.new([vs[k] for k in fi]))
    if bevel > 0.0005:
        edges = list({e for f in new_faces for e in f.edges})
        b_clamped = min(bevel, min(sx, sy, sz) * 0.22)
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=b_clamped,
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )


def _add_oct_prism(bm, cx, cy, z0, rx, ry, sz, bevel=0.012, taper_top=1.0):
    """Add a chamfered octagonal armor block (iconic ILM Death Star slab)."""
    cut = 0.28
    pts_2d = [
        (-rx, -ry * (1.0 - cut)),
        (-rx * (1.0 - cut), -ry),
        ( rx * (1.0 - cut), -ry),
        ( rx, -ry * (1.0 - cut)),
        ( rx,  ry * (1.0 - cut)),
        ( rx * (1.0 - cut),  ry),
        (-rx * (1.0 - cut),  ry),
        (-rx,  ry * (1.0 - cut)),
    ]
    z1 = z0 + sz
    bot = [bm.verts.new((cx + px, cy + py, z0)) for (px, py) in pts_2d]
    top = [bm.verts.new((cx + px * taper_top, cy + py * taper_top, z1)) for (px, py) in pts_2d]
    n = len(pts_2d)
    faces = [bm.faces.new(list(reversed(bot))), bm.faces.new(top)]
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new([bot[i], bot[j], top[j], top[i]]))
    if bevel > 0.0005:
        edges = list({e for f in faces for e in f.edges})
        bmesh.ops.bevel(
            bm, geom=edges, offset=min(bevel, sz * 0.20),
            segments=1, profile=0.5, affect="EDGES", clamp_overlap=True
        )


def _add_cylinder_z(bm, cx, cy, z0, r0, r1, sz, segs=24):
    """Vertical cylindrical tank / sensor dome / comms mast."""
    z1 = z0 + sz
    bot = []
    top = []
    for i in range(segs):
        a = 2.0 * math.pi * i / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        bot.append(bm.verts.new((cx + ca * r0, cy + sa * r0, z0)))
        top.append(bm.verts.new((cx + ca * r1, cy + sa * r1, z1)))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new([bot[i], bot[j], top[j], top[i]])


def _add_pipe_x(bm, x0, x1, cy, cz, r, segs=16):
    r0_v = []
    r1_v = []
    for i in range(segs):
        a = 2.0 * math.pi * i / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        r0_v.append(bm.verts.new((x0, cy + ca * r, cz + sa * r)))
        r1_v.append(bm.verts.new((x1, cy + ca * r, cz + sa * r)))
    bm.faces.new(list(reversed(r0_v)))
    bm.faces.new(r1_v)
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new([r0_v[i], r1_v[i], r1_v[j], r0_v[j]])


def _finish_mesh(bm, name, mat, loc=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x, co.y)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y, co.z)
            else:
                loop[uv_layer].uv = (co.x, co.z)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    # Flat-faceted bevel shading for razor-crisp ILM Death Star panel shadows!
    for p in me.polygons:
        p.use_smooth = False
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(loc)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    me.calc_loop_triangles()
    return obj, len(me.loop_triangles)


def build_citadel_tower(mat):
    """Module 1: Stepped 4-tier Imperial Command/Sensor Citadel Tower (1.0 x 1.0 x 1.0)."""
    bm = bmesh.new()
    # Base wide sloped apron plinth (sunk slightly -0.08 to prevent floating on curved hull)
    _add_oct_prism(bm, 0.0, 0.0, -0.08, 0.50, 0.50, 0.26, bevel=0.015, taper_top=0.90)
    # 4 corner armor buttresses gripping the plinth
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_chamfer_box(bm, sx * 0.36, sy * 0.36, -0.04, 0.20, 0.20, 0.34, bevel=0.010, taper_top=0.82)
    # Tier 2 main armored tower shaft with recessed louver band
    _add_chamfer_box(bm, 0.0, 0.0, 0.16, 0.70, 0.66, 0.24, bevel=0.014, taper_top=0.94)
    _add_chamfer_box(bm, 0.0, 0.0, 0.39, 0.60, 0.56, 0.07, bevel=0.008, taper_top=1.0)
    # Tier 3 upper command citadel block (overhanging chamfered armor crown!)
    _add_chamfer_box(bm, 0.0, 0.0, 0.45, 0.68, 0.64, 0.22, bevel=0.014, taper_top=0.92)
    # Side cooling fin ribs along Tier 2 & Tier 3
    for side in (-1.0, 1.0):
        for k in (-0.18, 0.0, 0.18):
            _add_chamfer_box(bm, side * 0.34, k, 0.18, 0.08, 0.07, 0.46, bevel=0.006, taper_top=0.90)
    # Tier 4 bridge deck & twin armored roof bunkers
    _add_oct_prism(bm, 0.0, 0.0, 0.66, 0.28, 0.26, 0.14, bevel=0.010, taper_top=0.88)
    _add_chamfer_box(bm, -0.14, 0.04, 0.78, 0.18, 0.22, 0.09, bevel=0.008, taper_top=0.88)
    _add_chamfer_box(bm,  0.15, -0.04, 0.78, 0.16, 0.18, 0.07, bevel=0.007, taper_top=0.90)
    # Communications turret drum & tapered sensor mast
    _add_cylinder_z(bm, -0.14, 0.04, 0.86, 0.065, 0.055, 0.06, segs=24)
    _add_cylinder_z(bm, -0.14, 0.04, 0.91, 0.022, 0.010, 0.14, segs=16)
    _add_cylinder_z(bm,  0.15, -0.04, 0.84, 0.050, 0.042, 0.05, segs=24)
    return _finish_mesh(bm, "DS_Mod_CitadelTower", mat)


def build_armor_plateau(mat):
    """Module 2: Wide terraced ILM Death Star armor deck with recessed cooling trench & pipes."""
    bm = bmesh.new()
    # Broad stepped foundation skirt
    _add_oct_prism(bm, 0.0, 0.0, -0.08, 0.52, 0.52, 0.24, bevel=0.016, taper_top=0.95)
    # Split twin main upper armor decks forming a crisp service channel down the middle!
    _add_chamfer_box(bm, -0.24, 0.0, 0.15, 0.40, 0.88, 0.26, bevel=0.014, taper_top=0.92)
    _add_chamfer_box(bm,  0.24, 0.0, 0.15, 0.40, 0.88, 0.24, bevel=0.014, taper_top=0.92)
    # Recessed conduit pipes bridging the central mechanical channel
    for py in (-0.26, -0.06, 0.14, 0.30):
        _add_pipe_x(bm, -0.12, 0.12, py, 0.24, 0.026, segs=16)
    # Stepped asymmetric upper deck superstructures & heat-sink ribs (classic ILM silhouette)
    _add_chamfer_box(bm, -0.25, -0.20, 0.40, 0.28, 0.36, 0.18, bevel=0.012, taper_top=0.86)
    _add_chamfer_box(bm, -0.24,  0.22, 0.40, 0.26, 0.28, 0.13, bevel=0.010, taper_top=0.90)
    _add_chamfer_box(bm,  0.25,  0.14, 0.38, 0.30, 0.42, 0.22, bevel=0.012, taper_top=0.88)
    _add_chamfer_box(bm,  0.24, -0.24, 0.38, 0.24, 0.24, 0.14, bevel=0.010, taper_top=0.84)
    # Roof louver heat-exchanger ridges
    for rx in (-0.28, -0.22, -0.16):
        _add_chamfer_box(bm, rx, -0.20, 0.57, 0.032, 0.26, 0.06, bevel=0.004, taper_top=0.92)
    # Reactor capacitor drum + stepped collar on starboard upper block
    _add_cylinder_z(bm, 0.25, 0.14, 0.59, 0.105, 0.095, 0.08, segs=24)
    _add_cylinder_z(bm, 0.25, 0.14, 0.66, 0.072, 0.068, 0.06, segs=24)
    # Cross-channel armored catwalk gantry
    _add_chamfer_box(bm, 0.0, 0.04, 0.34, 0.22, 0.10, 0.05, bevel=0.005, taper_top=1.0)
    return _finish_mesh(bm, "DS_Mod_ArmorPlateau", mat)


def build_bunker_complex(mat):
    """Module 3: Multi-bay Imperial hangar / power junction bunker with sloped blast shields."""
    bm = bmesh.new()
    # Wide armored foundation
    _add_chamfer_box(bm, 0.0, 0.0, -0.08, 1.00, 0.96, 0.22, bevel=0.016, taper_top=0.95)
    # Sloped main vaulted hall along Y
    _add_chamfer_box(bm, 0.0, 0.0, 0.13, 0.74, 0.86, 0.30, bevel=0.016, taper_top=0.80)
    # 5 external transverse structural armor ribs straddling the sloped hall
    for ry in (-0.34, -0.17, 0.0, 0.17, 0.34):
        _add_chamfer_box(bm, 0.0, ry, 0.13, 0.84, 0.065, 0.34, bevel=0.008, taper_top=0.78)
    # Flanking low sloped blast-shield wings
    for sx in (-1.0, 1.0):
        _add_chamfer_box(bm, sx * 0.42, 0.0, 0.12, 0.16, 0.74, 0.18, bevel=0.010, taper_top=0.76)
    # Twin armored power-converter domes on roof deck
    _add_cylinder_z(bm, 0.0, -0.20, 0.44, 0.16, 0.12, 0.12, segs=24)
    _add_cylinder_z(bm, 0.0, -0.20, 0.55, 0.11, 0.06, 0.06, segs=24)
    _add_cylinder_z(bm, 0.0,  0.20, 0.44, 0.16, 0.12, 0.12, segs=24)
    _add_cylinder_z(bm, 0.0,  0.20, 0.55, 0.11, 0.06, 0.06, segs=24)
    # Connecting spine conduit + mid-deck sensor hood
    _add_chamfer_box(bm, 0.0, 0.0, 0.45, 0.18, 0.24, 0.12, bevel=0.009, taper_top=0.86)
    return _finish_mesh(bm, "DS_Mod_BunkerComplex", mat)


def build_bastion_block(mat):
    """Module 4: Heavy chamfered Imperial turret bastion / stepped reactor block."""
    bm = bmesh.new()
    # Heavy octagonal fortress base
    _add_oct_prism(bm, 0.0, 0.0, -0.08, 0.52, 0.52, 0.30, bevel=0.018, taper_top=0.88)
    # Four radial armored wing piers
    _add_chamfer_box(bm, 0.0, 0.0, 0.18, 0.94, 0.28, 0.22, bevel=0.012, taper_top=0.88)
    _add_chamfer_box(bm, 0.0, 0.0, 0.18, 0.28, 0.94, 0.22, bevel=0.012, taper_top=0.88)
    # Central octagonal bastion keep
    _add_oct_prism(bm, 0.0, 0.0, 0.22, 0.34, 0.34, 0.32, bevel=0.014, taper_top=0.84)
    # Upper stepped parapet ring + recessed armored gun-deck collar
    _add_oct_prism(bm, 0.0, 0.0, 0.53, 0.26, 0.26, 0.12, bevel=0.010, taper_top=0.92)
    _add_cylinder_z(bm, 0.0, 0.0, 0.64, 0.17, 0.15, 0.09, segs=24)
    # Armored cupola / dual rangefinder block on top
    _add_chamfer_box(bm, 0.0, 0.0, 0.72, 0.20, 0.22, 0.12, bevel=0.010, taper_top=0.82)
    for sx in (-0.12, 0.12):
        _add_chamfer_box(bm, sx, 0.0, 0.76, 0.06, 0.14, 0.06, bevel=0.005, taper_top=0.90)
    return _finish_mesh(bm, "DS_Mod_BastionBlock", mat)


def render_preview(objs):
    # Temporarily spread modules in a neat 1x4 lineup for studio inspection
    orig_locs = [o.location.copy() for o in objs]
    for i, o in enumerate(objs):
        o.location = Vector(((i - 1.5) * 1.42, 0.0, 0.0))

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 480
    scene.render.filepath = OUT_PREVIEW
    w = bpy.data.worlds.new("DSKitWorld")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.012, 0.015, 0.022, 1.0)
        bg.inputs["Strength"].default_value = 0.6

    # Dramatic raking Episode IV key sun + subtle cool space fill
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.98, 0.94)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(52), math.radians(-18), math.radians(-38))
    bpy.context.collection.objects.link(sun_o)

    fill_d = bpy.data.lights.new("FillSun", type="SUN")
    fill_d.energy = 0.65
    fill_d.color = (0.68, 0.78, 0.96)
    fill_o = bpy.data.objects.new("FillSun", fill_d)
    fill_o.rotation_euler = (math.radians(65), math.radians(15), math.radians(140))
    bpy.context.collection.objects.link(fill_o)

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.lens = 45.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    cam_o.location = Vector((0.0, -5.2, 2.35))
    direction = Vector((0.0, 0.0, 0.36)) - cam_o.location
    cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    bpy.ops.render.render(write_still=True)

    # Restore modules to origin (0,0,0) before GLB export!
    for o, loc in zip(objs, orig_locs):
        o.location = loc
    bpy.data.objects.remove(sun_o, do_unlink=True)
    bpy.data.objects.remove(fill_o, do_unlink=True)
    bpy.data.objects.remove(cam_o, do_unlink=True)


def main():
    _clear_scene()
    mat = _make_mat()
    o1, t1 = build_citadel_tower(mat)
    o2, t2 = build_armor_plateau(mat)
    o3, t3 = build_bunker_complex(mat)
    o4, t4 = build_bastion_block(mat)
    objs = [o1, o2, o3, o4]
    print(f"[DS_KIT] Modules built: Citadel={t1}, Plateau={t2}, Bunker={t3}, Bastion={t4} (total={t1+t2+t3+t4} tris)")

    render_preview(objs)

    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
    )
    print(f"[DS_KIT] Exported -> {OUT_GLB} ({os.path.getsize(OUT_GLB)} bytes)")


if __name__ == "__main__":
    main()
