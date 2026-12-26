# Build AAA Jakku Crashed Star Destroyer Inflictor & SSD Ravager directly from
# the real film-accurate 38.5k-tri assets/fotg/isd.glb and 41.2k-tri assets/fotg/executor.glb!
# Strictly 7-bit ASCII.

import bpy
import bmesh
import math
import os
import numpy as np
from mathutils import Vector, Euler, Matrix

REPO = r"C:\Users\roese\Documents\godot-squadrons"
FOTG_ISD = os.path.join(REPO, "assets", "fotg", "isd.glb")
FOTG_EXEC = os.path.join(REPO, "assets", "fotg", "executor.glb")
OUT_INFLICTOR = os.path.join(REPO, "assets", "env", "jakku_crashed_isd.glb")
OUT_RAVAGER = os.path.join(REPO, "assets", "env", "jakku_ravager_ssd_real.glb")
PREVIEW_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\jakku_v2"
os.makedirs(PREVIEW_DIR, exist_ok=True)


def _hash2d(gx, gy, seed=0.0):
    n = np.sin(gx * 127.1 + gy * 311.7 + seed * 74.7) * 43758.5453
    return n - np.floor(n)


def _value_noise(h, w, scale, seed=0.0):
    ys = np.linspace(0.0, scale, h, endpoint=False)
    xs = np.linspace(0.0, scale, w, endpoint=False)
    xg, yg = np.meshgrid(xs, ys)
    ix = np.floor(xg)
    iy = np.floor(yg)
    fx = xg - ix
    fy = yg - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2d(ix, iy, seed)
    b = _hash2d(ix + 1.0, iy, seed)
    c = _hash2d(ix, iy + 1.0, seed)
    d = _hash2d(ix + 1.0, iy + 1.0, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def _fbm(h, w, base_scale=12.0, seed=1.0):
    out = np.zeros((h, w), dtype=np.float32)
    amp = 0.52
    sc = base_scale
    for i in range(4):
        out += amp * _value_noise(h, w, sc, seed + i * 19.3).astype(np.float32)
        sc *= 2.05
        amp *= 0.48
    return np.clip(out, 0.0, 1.0)


def _resize_nn_or_bilinear(arr, target_h, target_w):
    sh, sw = arr.shape[:2]
    if sh == target_h and sw == target_w:
        return arr
    yi = np.linspace(0.0, sh - 1.0, target_h)
    xi = np.linspace(0.0, sw - 1.0, target_w)
    y0 = np.floor(yi).astype(np.int32)
    x0 = np.floor(xi).astype(np.int32)
    y1 = np.minimum(y0 + 1, sh - 1)
    x1 = np.minimum(x0 + 1, sw - 1)
    fy = (yi - y0)[:, None]
    fx = (xi - x0)[None, :]
    if arr.ndim == 3:
        fy = fy[:, :, None]
        fx = fx[:, :, None]
    c00 = arr[y0[:, None], x0[None, :]]
    c10 = arr[y0[:, None], x1[None, :]]
    c01 = arr[y1[:, None], x0[None, :]]
    c11 = arr[y1[:, None], x1[None, :]]
    return (c00 * (1.0 - fx) + c10 * fx) * (1.0 - fy) + (c01 * (1.0 - fx) + c11 * fx) * fy


def _render_check(cam_pos, cam_tgt, out_png, sun_rot=(50, 15, -36), bg_col=(0.82, 0.65, 0.42, 1.0)):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    if scene.world is None:
        scene.world = bpy.data.worlds.new("QAWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = bg_col
        bg.inputs[1].default_value = 0.85

    sun = bpy.data.objects.get("QASun")
    if sun is None:
        sd = bpy.data.lights.new("QASun", 'SUN')
        sd.energy = 3.8
        sd.color = (1.0, 0.90, 0.72)
        sun = bpy.data.objects.new("QASun", sd)
        bpy.context.collection.objects.link(sun)
    sun.rotation_euler = tuple(math.radians(a) for a in sun_rot)

    cam = bpy.data.objects.get("QACam")
    if cam is None:
        cd = bpy.data.cameras.new("QACam")
        cd.clip_start = 1.0
        cd.clip_end = 100000.0
        cd.lens = 42.0
        cam = bpy.data.objects.new("QACam", cd)
        bpy.context.collection.objects.link(cam)
    scene.camera = cam
    cam.location = Vector(cam_pos)
    d = (Vector(cam_tgt) - cam.location).normalized()
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def build_crashed_inflictor():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=FOTG_ISD)

    # 1. Weather & dead-engine bake the real ISD 1024x1024 PBR textures!
    isd_mat = bpy.data.materials.get('isd')
    assert isd_mat is not None, "Expected 'isd' material on fotg/isd.glb"
    nt = isd_mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')

    alb_node = bsdf.inputs['Base Color'].links[0].from_node
    alb_img = alb_node.image
    em_img = None
    if bsdf.inputs['Emission Color'].is_linked:
        em_node = bsdf.inputs['Emission Color'].links[0].from_node
        em_img = em_node.image
        # Disconnect live engine & window glow completely!
        for lk in list(bsdf.inputs['Emission Color'].links):
            nt.links.remove(lk)
    bsdf.inputs['Emission Color'].default_value = (0.0, 0.0, 0.0, 1.0)
    bsdf.inputs['Emission Strength'].default_value = 0.0

    # Find ORM texture (plugged into Separate Color -> Roughness)
    orm_img = None
    orm_nodes = []
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image and n.image != alb_img and n.image != em_img:
            # Distinguish normal vs ORM by socket target
            for out_lk in n.outputs['Color'].links:
                if out_lk.to_node.type == 'SEPARATE_COLOR':
                    orm_img = n.image
                    orm_nodes.append(n)

    w, h = alb_img.size
    alb_px = np.array(alb_img.pixels[:], dtype=np.float32).reshape((h, w, 4))
    em_mask = np.zeros((h, w), dtype=np.float32)
    if em_img is not None:
        ew, eh = em_img.size
        em_px = np.array(em_img.pixels[:], dtype=np.float32).reshape((eh, ew, 4))
        em_lum = np.max(em_px[:, :, :3], axis=2)
        em_mask = _resize_nn_or_bilinear(em_lum, h, w)

    # Also catch bright blue/cyan engine glow baked directly into albedo (b > r*1.12 and lum > 0.35)
    blue_excess = np.clip((alb_px[:, :, 2] - np.maximum(alb_px[:, :, 0], alb_px[:, :, 1]) * 0.92) * 4.0, 0.0, 1.0)
    dead_engine_mask = np.clip(np.maximum(em_mask * 1.45, blue_excess * 1.25), 0.0, 1.0)

    # Compute 30-year desert grime, sun-baked sand dust & scorch streaks
    grime = _fbm(h, w, base_scale=9.0, seed=42.0)
    fine_dust = _fbm(h, w, base_scale=36.0, seed=107.0)
    scorch = np.clip((_fbm(h, w, base_scale=6.5, seed=211.0) - 0.56) * 3.1, 0.0, 1.0)

    ao_map = np.ones((h, w), dtype=np.float32)
    if orm_img is not None:
        ow, oh = orm_img.size
        orm_px = np.array(orm_img.pixels[:], dtype=np.float32).reshape((oh, ow, 4))
        ao_map = _resize_nn_or_bilinear(orm_px[:, :, 0], h, w)
        # Bake desert matte roughness + dulled weathered steel metallic into ORM
        orm_grime = _resize_nn_or_bilinear(grime, oh, ow)
        orm_dead = _resize_nn_or_bilinear(dead_engine_mask, oh, ow)
        # G = roughness -> 0.72..0.95 desert sun-blasted steel; dead engine bells = 0.94 soot
        orm_px[:, :, 1] = np.clip(orm_px[:, :, 1] * 0.45 + 0.52 + orm_grime * 0.14 + orm_dead * 0.16, 0.68, 0.96)
        # B = metallic -> moderate dulled titanium 0.12..0.34, lower where sand/soot coats it
        orm_px[:, :, 2] = np.clip(orm_px[:, :, 2] * 0.52 * (1.0 - orm_dead * 0.75) * (1.0 - orm_grime * 0.35), 0.06, 0.38)
        new_orm = bpy.data.images.new('inflictor_weathered_orm', width=ow, height=oh, alpha=False)
        new_orm.colorspace_settings.name = 'Non-Color'
        new_orm.pixels = orm_px.ravel().tolist()
        new_orm.pack()
        for on in orm_nodes:
            on.image = new_orm

    # Weather Albedo: Imperial steel -> sun-bleached dusty titanium + ochre sand in crevices + carbon scorch + dead charcoal engine bells
    rgb = alb_px[:, :, :3].copy()
    # Slight desaturation & warm desert tone shift (keeps crisp ISD panel contrast!)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    rgb = rgb * 0.78 + lum[:, :, None] * 0.22
    rgb[:, :, 0] *= 0.86
    rgb[:, :, 1] *= 0.82
    rgb[:, :, 2] *= 0.75

    # Wind-blown desert ochre sand settling in AO crevices & random hull pockets
    crevice = np.clip((1.0 - ao_map) * 1.45, 0.0, 1.0)
    sand_amt = np.clip(crevice * 0.38 + (grime * 0.55 + fine_dust * 0.45) * 0.26 - 0.06, 0.0, 0.52)
    sand_rgb = np.array([0.66, 0.51, 0.33], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - sand_amt[:, :, None]) + sand_rgb * sand_amt[:, :, None]

    # Atmospheric re-entry & battle scorch streaks
    scorch_rgb = np.array([0.09, 0.085, 0.08], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - scorch[:, :, None] * 0.58) + scorch_rgb * (scorch[:, :, None] * 0.58)

    # Dead engine nozzle interiors & blown windows -> deep carbon-soot charcoal (ZERO cyan glow!)
    soot_rgb = np.array([0.075, 0.070, 0.066], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - dead_engine_mask[:, :, None] * 0.90) + soot_rgb * (dead_engine_mask[:, :, None] * 0.90)

    # Micro surface grain so close-up hull & engine shrouds feel tactile
    grain = (fine_dust - 0.5) * 0.07
    rgb = np.clip(rgb + grain[:, :, None], 0.02, 0.92)
    alb_px[:, :, :3] = rgb

    new_alb = bpy.data.images.new('inflictor_weathered_alb', width=w, height=h, alpha=False)
    new_alb.pixels = alb_px.ravel().tolist()
    new_alb.pack()
    alb_node.image = new_alb
    isd_mat.name = 'JakkuInflictorRealHull'

    # 2. Battle-damage starboard deflector dome (Sub_ShieldGen_R) around its OWN centroid!
    sg_r = bpy.data.objects.get('Sub_ShieldGen_R')
    if sg_r is not None and sg_r.type == 'MESH':
        # Compute dome's exact local bounding-box centroid so it slumps inside its own socket (never orbits origin!)
        d_verts = [v.co for v in sg_r.data.vertices]
        if d_verts:
            d_ctr = sum(d_verts, Vector()) / float(len(d_verts))
            rot_m = Euler((math.radians(16.0), math.radians(-22.0), math.radians(8.0)), 'XYZ').to_matrix().to_4x4()
            shift = Vector((0.8, -0.6, -1.8))
            for v in sg_r.data.vertices:
                v.co = d_ctr + (rot_m @ (v.co - d_ctr)) + shift
            sg_r.data.update()

    # 3. Parent all real ISD objects to a pose root and apply iconic TFA Jakku crashed attitude!
    # In fotg/isd.glb: length along Y (-180=bow tip, +180=stern engines), width X (+/-103), height Z (-49..+49)
    # In Godot (glTF Y-up): Blender X -> Godot X, Blender Y -> Godot -Z, Blender Z -> Godot Y
    # We want bow buried forward-NW, stern 3 main engines rising majestically SE-SW toward player!
    isd_objs = [o for o in bpy.data.objects if o.parent is None]
    pose_root = bpy.data.objects.new("InflictorPoseRoot", None)
    bpy.context.collection.objects.link(pose_root)
    for o in isd_objs:
        o.parent = pose_root

    # Pitch +12.5 deg around X buries the sharp prow (-Y) deeply while grounding the stern (+Y) weightily!
    # Yaw +112 deg around Blender Z puts stern engines at Godot (-0.93, +0.37) (West-Southwest, facing player!)
    # and plunges the sharp dagger bow deep into the eastern dunes (+0.93, -0.37) - exact TFA silhouette!
    pose_root.rotation_mode = 'XYZ'
    pose_root.rotation_euler = Euler((math.radians(12.5), math.radians(-8.5), math.radians(112.0)), 'XYZ')
    bpy.context.view_layer.update()

    # Measure posed world bounds (Blender Z is vertical UP!)
    pts = []
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for v in o.bound_box:
                pts.append(o.matrix_world @ Vector(v))
    mn_x = min(p.x for p in pts); mx_x = max(p.x for p in pts)
    mn_y = min(p.y for p in pts); mx_y = max(p.y for p in pts)
    mn_z = min(p.z for p in pts); mx_z = max(p.z for p in pts)

    # Seat vertical ground plane at Z = 0.0 so the front ~46% of the prow is deeply buried below Z=0
    # and the massive stern lower keel & reactor bulb rest weightily in the golden sand!
    ground_z = mn_z + (mx_z - mn_z) * 0.36
    cx = (mn_x + mx_x) * 0.5
    cy = (mn_y + mx_y) * 0.5
    pose_root.location = Vector((-cx, -cy, -ground_z))
    bpy.context.view_layer.update()

    # Bake pose transforms cleanly onto each mesh so glTF export has exact geometry & clean bounds!
    bpy.ops.object.select_all(action='DESELECT')
    for o in list(bpy.data.objects):
        if o.type == 'MESH':
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    bpy.data.objects.remove(pose_root, do_unlink=True)

    # 4. No artificial floating apron mesh: the real 38.5k-tri Star Destroyer hull plunges directly
    #    into the real 20 km RealWorldTerrain golden dunes for 100% crisp, zero-seam desert grounding!
    #    Report final triangle count & export!
    total_tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            total_tris += len(o.data.loop_triangles)
    print(f"REAL_INFLICTOR_READY: total_tris={total_tris}")

    bpy.ops.export_scene.gltf(
        filepath=OUT_INFLICTOR,
        export_format='GLB',
        export_texcoords=True,
        export_normals=True,
        export_attributes=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
    )
    print(f"EXPORTED_INFLICTOR: {OUT_INFLICTOR} ({os.path.getsize(OUT_INFLICTOR)/1048576:.2f} MB)")

    # Render QA previews (3/4 hero + engines closeup!)
    _render_check((-240, 260, 125), (0, 20, 42), os.path.join(PREVIEW_DIR, "real_inflictor_34.png"))
    _render_check((-130, 315, 72), (-50, 130, 52), os.path.join(PREVIEW_DIR, "real_inflictor_engines_closeup.png"))


def build_crashed_ravager():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=FOTG_EXEC)

    # Kill all live engine glows & bright cabin lights on the crashed derelict Ravager SSD!
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            continue
        for lk in list(bsdf.inputs['Emission Color'].links):
            m.node_tree.links.remove(lk)
        bsdf.inputs['Emission Color'].default_value = (0.0, 0.0, 0.0, 1.0)
        bsdf.inputs['Emission Strength'].default_value = 0.0
        nlow = m.name.lower()
        if any(k in nlow for k in ('redengine', 'bluelight', 'warmlight', 'glass')):
            bsdf.inputs['Base Color'].default_value = (0.09, 0.085, 0.08, 1.0)
            bsdf.inputs['Roughness'].default_value = 0.92
            bsdf.inputs['Metallic'].default_value = 0.12
        else:
            c = bsdf.inputs['Base Color'].default_value
            # Weathered sun-baked dark gunmetal-ochre Executor hull
            bsdf.inputs['Base Color'].default_value = (c[0] * 0.56 + 0.08, c[1] * 0.52 + 0.06, c[2] * 0.46 + 0.04, 1.0)
            bsdf.inputs['Roughness'].default_value = max(0.84, bsdf.inputs['Roughness'].default_value)
            bsdf.inputs['Metallic'].default_value = min(0.28, bsdf.inputs['Metallic'].default_value)

    exec_objs = [o for o in bpy.data.objects if o.parent is None]
    root = bpy.data.objects.new("RavagerPoseRoot", None)
    bpy.context.collection.objects.link(root)
    for o in exec_objs:
        o.parent = root

    # Low dramatic TFA Ravager crash silhouette: bow plunged deep into northern sand dunes (13 deg pitch, 11 deg roll)
    root.rotation_mode = 'XYZ'
    root.rotation_euler = Euler((math.radians(13.0), math.radians(11.0), math.radians(-18.0)), 'XYZ')
    bpy.context.view_layer.update()

    for o in list(bpy.data.objects):
        if o.type == 'MESH':
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    bpy.data.objects.remove(root, do_unlink=True)

    total_tris = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            total_tris += len(o.data.loop_triangles)
    print(f"REAL_RAVAGER_READY: total_tris={total_tris}")

    bpy.ops.export_scene.gltf(
        filepath=OUT_RAVAGER,
        export_format='GLB',
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
    )
    print(f"EXPORTED_RAVAGER: {OUT_RAVAGER} ({os.path.getsize(OUT_RAVAGER)/1048576:.2f} MB)")

    _render_check((-420, 480, 220), (0, 0, 20), os.path.join(PREVIEW_DIR, "real_ravager_34.png"))


if __name__ == "__main__":
    build_crashed_inflictor()
    build_crashed_ravager()
