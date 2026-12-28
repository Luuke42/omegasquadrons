import bpy
import bmesh
import math
import os
import sys
import shutil
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - Multi-Agent Film-Reference Rogue One AT-ACT AAA Orchestrator (v6)
# Assembles the 4 specialist modules:
#   - mod_pbr_textures.py  (Agent 4: 2K ILM weathered dark slate durasteel + rust-ochre cargo & faded Imperial stencil)
#   - mod_hull_cargo.py    (Agent 1: Trapezoidal superstructure, massive cylindrical underbelly turbine core & cargo bay)
#   - mod_head_guns.py     (Agent 2: Sculpted cockpit head, chin sensors, 5 ladder rungs, accordion neck & MS-2 cannons)
#   - mod_legs_feet.py     (Agent 3: Giraffe I-beam legs, waveguides, hip/knee keys, diagonal rear hydraulic struts & bell feet)
# Strictly 7-bit ASCII.

V6_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atact_v6")
if V6_DIR not in sys.path:
    sys.path.insert(0, V6_DIR)

import atact_v6_common as C
import mod_pbr_textures
import mod_hull_cargo
import mod_head_guns
import mod_legs_feet


def _apply_uvs(bm, uv_layer, uv_mode, uv_params):
    if uv_mode == "planar_yz":
        y0 = uv_params.get("y0", -3.0)
        y1 = uv_params.get("y1", 10.0)
        z0 = uv_params.get("z0", 30.4)
        z1 = uv_params.get("z1", 36.75)
        dy = max(1e-4, y1 - y0)
        dz = max(1e-4, z1 - z0)
        for f in bm.faces:
            for l in f.loops:
                co = l.vert.co
                u = (co.y - y0) / dy
                v = (co.z - z0) / dz
                l[uv_layer].uv = (u, v)
        return

    if uv_mode.startswith("cyl_"):
        axis = uv_mode[-1]
        ctr = uv_params.get("center", Vector((0.0, 0.0, 0.0)))
        scale = uv_params.get("scale", 0.16)
        for f in bm.faces:
            n = f.normal
            is_cap = (axis == "x" and abs(n.x) > 0.72) or \
                     (axis == "y" and abs(n.y) > 0.72) or \
                     (axis == "z" and abs(n.z) > 0.72)
            for l in f.loops:
                p = l.vert.co - ctr
                if is_cap:
                    if axis == "x":
                        l[uv_layer].uv = (p.y * scale + 0.5, p.z * scale + 0.5)
                    elif axis == "y":
                        l[uv_layer].uv = (p.x * scale + 0.5, p.z * scale + 0.5)
                    else:
                        l[uv_layer].uv = (p.x * scale + 0.5, p.y * scale + 0.5)
                else:
                    if axis == "x":
                        ang = math.atan2(p.z, p.y) / math.tau + 0.5
                        l[uv_layer].uv = (ang * 2.0, p.x * scale)
                    elif axis == "y":
                        ang = math.atan2(p.z, p.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang * 2.0, p.y * scale)
                    else:
                        ang = math.atan2(p.y, p.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang * 2.0, p.z * scale)
        return

    scale = uv_params.get("scale", 0.115)
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for l in f.loops:
            co = l.vert.co
            if ax >= ay and ax >= az:
                l[uv_layer].uv = (co.y * scale, co.z * scale)
            elif ay >= ax and ay >= az:
                l[uv_layer].uv = (co.x * scale, co.z * scale)
            else:
                l[uv_layer].uv = (co.x * scale, co.y * scale)


def _split_sharp_edges(bm, angle_deg=38.0):
    thresh = math.radians(angle_deg)
    sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)


def build_rigged_atact_v6():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[AT-ACT v6] Agent 4: Generating 2K ILM dark durasteel & rust-ochre Imperial stencil PBR maps...")
    mats = mod_pbr_textures.build_all_v6_materials()
    assert len(mats) == 8, f"Expected 8 materials, got {len(mats)}"

    pc = C.PartCollector()
    print("[AT-ACT v6] Agent 1: Sculpting superstructure, massive underbelly turbine core & cargo bay...")
    mod_hull_cargo.build_upper_hull_and_underbelly(pc)
    mod_hull_cargo.build_cargo_module_and_cradle(pc)
    print(f"  -> Hull+Cargo parts: {len(pc.parts)}")

    n_before_head = len(pc.parts)
    print("[AT-ACT v6] Agent 2: Sculpting cockpit head, chin sensors, ladder rungs, neck bellows & MS-2 cannons...")
    mod_head_guns.build_head_and_cheek_guns(pc)
    print(f"  -> Head+Guns parts: {len(pc.parts) - n_before_head}")

    n_before_legs = len(pc.parts)
    print("[AT-ACT v6] Agent 3: Sculpting I-beam giraffe legs, hip/knee keys, diagonal hydraulic struts & bell feet...")
    mod_legs_feet.build_four_legs(pc)
    print(f"  -> Legs+Feet parts: {len(pc.parts) - n_before_legs}")

    bone_names = [
        "atat_body",
        "atat_neckHead", "atat_side_gun_l", "atat_side_gun_r",
        "atat_fl_upper", "atat_fl_lower", "atat_fl_foot",
        "atat_fr_upper", "atat_fr_lower", "atat_fr_foot",
        "atat_rl_upper", "atat_rl_lower", "atat_rl_foot",
        "atat_rr_upper", "atat_rr_lower", "atat_rr_foot",
    ]
    bone_to_idx = {n: i for i, n in enumerate(bone_names)}

    final_bm = bmesh.new()
    uv_layer = final_bm.loops.layers.uv.new("UVMap")
    deform_layer = final_bm.verts.layers.deform.new()

    for bm_part, bone_name, mat_idx, uv_mode, uv_params, sm_ang in pc.parts:
        _split_sharp_edges(bm_part, sm_ang)
        p_uv = bm_part.loops.layers.uv.new("UVMap")
        _apply_uvs(bm_part, p_uv, uv_mode, uv_params)
        b_idx = bone_to_idx[bone_name]

        v_map = {}
        for v in bm_part.verts:
            nv = final_bm.verts.new(v.co - C.ARM_LOC)
            nv[deform_layer][b_idx] = 1.0
            v_map[v.index] = nv
        for f in bm_part.faces:
            try:
                nf = final_bm.faces.new([v_map[v.index] for v in f.verts])
            except ValueError:
                continue
            nf.material_index = mat_idx
            nf.smooth = True
            for src_l, dst_l in zip(f.loops, nf.loops):
                dst_l[uv_layer].uv = src_l[p_uv].uv
        bm_part.free()

    bmesh.ops.triangulate(final_bm, faces=final_bm.faces)

    scene = bpy.context.scene
    root_empty = bpy.data.objects.new("atact", None)
    root_empty.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(root_empty)

    arm_data = bpy.data.armatures.new("AtActHullHolder")
    arm_obj = bpy.data.objects.new("AtActHullHolder", arm_data)
    arm_obj.parent = root_empty
    arm_obj.location = C.ARM_LOC
    scene.collection.objects.link(arm_obj)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def _add_bone(name, head_w, length, parent_name=None):
        b = eb.new(name)
        hl = head_w - C.ARM_LOC
        b.head = hl
        b.tail = hl + Vector((0.0, 0.0, length))
        b.roll = 0.0
        if parent_name:
            b.parent = eb[parent_name]
            b.use_connect = False
        return b

    _add_bone("atat_body", C.BODY_HEAD_W, 12.854, None)
    _add_bone("atat_neckHead", C.NECK_PIVOT_W, 8.670, "atat_body")

    m_head_rest = (
        Matrix.Translation(C.NECK_PIVOT_W)
        @ Matrix.Rotation(-C.HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-C.NECK_PIVOT_W)
    )
    piv_gun_l = m_head_rest @ Vector((-C.CHEEK_GUN_X, C.CHEEK_GUN_Y, C.CHEEK_GUN_Z))
    piv_gun_r = m_head_rest @ Vector(( C.CHEEK_GUN_X, C.CHEEK_GUN_Y, C.CHEEK_GUN_Z))
    _add_bone("atat_side_gun_l", piv_gun_l, 8.670, "atat_neckHead")
    _add_bone("atat_side_gun_r", piv_gun_r, 8.670, "atat_neckHead")

    for spec in C.LEG_SPECS:
        k = spec["key"]
        hx, hy, kdz = spec["hx"], spec["hy"], spec["kdz"]
        thigh_len = math.hypot(C.THIGH_DZ, kdz)
        _add_bone(f"atat_{k}_upper", Vector((hx, hy, C.HIP_Z)), thigh_len, "atat_body")
        _add_bone(f"atat_{k}_lower", Vector((hx, hy - kdz, C.KNEE_Z)), C.SHIN_LEN, f"atat_{k}_upper")
        _add_bone(f"atat_{k}_foot",  Vector((hx, hy - kdz, C.ANKLE_Z)), C.SHIN_LEN, f"atat_{k}_lower")

    bpy.ops.object.mode_set(mode="OBJECT")

    mesh_data = bpy.data.meshes.new("atat_skinned_hull")
    for m in mats:
        mesh_data.materials.append(m)
    final_bm.to_mesh(mesh_data)
    final_bm.free()
    mesh_data.update()

    mesh_obj = bpy.data.objects.new("atat_skinned_hull", mesh_data)
    mesh_obj.parent = arm_obj
    mesh_obj.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(mesh_obj)

    for bn in bone_names:
        mesh_obj.vertex_groups.new(name=bn)

    arm_mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    arm_mod.object = arm_obj

    vg_counts = {bn: 0 for bn in bone_names}
    unweighted = 0
    z_min_w, z_max_w = 1e9, -1e9
    for v in mesh_data.vertices:
        zw = (C.ARM_LOC + v.co).z
        z_min_w = min(z_min_w, zw)
        z_max_w = max(z_max_w, zw)
        if not v.groups:
            unweighted += 1
        else:
            for g in v.groups:
                if g.weight > 0.5:
                    vg_counts[bone_names[g.group]] += 1

    godot_tip_y = C.BARREL_TIP_LEN * math.sin(C.HEAD_REST_PITCH)
    godot_tip_z = C.BARREL_TIP_LEN * math.cos(C.HEAD_REST_PITCH)
    print(f"[AT-ACT v6] Exact Godot cheek gun bone-local tip: (0.0, {godot_tip_y:.4f}, {godot_tip_z:.4f})")

    tri_count = len(mesh_data.polygons)
    print(f"[AT-ACT v6] Mesh Audit: verts={len(mesh_data.vertices)}, tris={tri_count}, unweighted={unweighted}")
    print(f"[AT-ACT v6] World Z bounds: min={z_min_w:.4f}, max={z_max_w:.4f} (Hip/H={C.HIP_Z/max(1.0, z_max_w):.3f})")
    print(f"[AT-ACT v6] Bone weights: {vg_counts}")
    assert unweighted == 0, f"Found {unweighted} unweighted vertices!"
    for bn, cnt in vg_counts.items():
        assert cnt > 0, f"Bone {bn} has ZERO weighted vertices!"

    os.makedirs(os.path.dirname(C.OUT_GLB), exist_ok=True)
    tmp_glb = C.OUT_GLB + ".tmp.glb"
    bpy.ops.export_scene.gltf(
        filepath=tmp_glb,
        export_format="GLB",
        export_image_format="JPEG",
        export_image_quality=92,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_skins=True,
        export_yup=True,
    )
    shutil.move(tmp_glb, C.OUT_GLB)
    kb = os.path.getsize(C.OUT_GLB) / 1024.0
    print(f"[AT-ACT v6] EXPORTED {C.OUT_GLB} ({kb:.1f} KB, {tri_count} tris)")
    return tri_count, kb, vg_counts


def render_v6_verification():
    os.makedirs(C.SCRATCH_V6_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=C.OUT_GLB)

    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    pb_head = arm.pose.bones["atat_neckHead"]
    pb_head.rotation_mode = "YXZ"
    pb_head.rotation_euler = Euler((C.HEAD_REST_PITCH, math.radians(-3.0), 0.0), "YXZ")

    # Mid-stride pose matching ILM 33813.webp (front-left stepping forward!)
    target_z_offs = {"fl": 4.8, "fr": -2.2, "rl": -1.4, "rr": 2.6}
    for spec in C.LEG_SPECS:
        k = spec["key"]
        kdz = spec["kdz"]
        l1 = math.hypot(C.THIGH_DZ, kdz)
        l2 = C.SHIN_LEN
        rest_ta = math.atan2(kdz, C.THIGH_DZ)
        dz = target_z_offs[k]
        dy_down = (C.HIP_Z - C.ANKLE_Z) - 0.65
        d = max(abs(l1 - l2) + 0.4, min(l1 + l2 - 0.08, math.hypot(dz, dy_down)))
        cos_u = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
        cos_k = max(-1.0, min(1.0, (l1 * l1 + l2 * l2 - d * d) / (2.0 * l1 * l2)))
        base_a = math.atan2(dz, dy_down)
        ua = base_a + math.acos(cos_u)
        ka = -(math.pi - math.acos(cos_k))
        d_ua = ua - rest_ta
        d_ka = ka + rest_ta
        d_fa = -(d_ua + d_ka)
        for bn, rx in ((f"atat_{k}_upper", -d_ua), (f"atat_{k}_lower", -d_ka), (f"atat_{k}_foot", -d_fa)):
            pb = arm.pose.bones[bn]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((rx, 0.0, 0.0), "XYZ")
    bpy.ops.object.mode_set(mode="OBJECT")

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 900
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    world = bpy.data.worlds.new("StudioV6")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.14, 0.15, 0.16, 1.0)
    bg.inputs["Strength"].default_value = 0.80

    def _add_sun(name, energy, rot_deg, col=(1.0, 0.98, 0.94)):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    _add_sun("KeySun", 4.0, (44.0, 14.0, 142.0), (1.0, 0.97, 0.92))
    _add_sun("FillSun", 1.35, (60.0, 0.0, -55.0), (0.76, 0.86, 1.0))
    _add_sun("RimSun", 1.85, (28.0, 0.0, -148.0), (0.95, 0.97, 1.0))

    cam_d = bpy.data.cameras.new("Cam")
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def _aim(pos, tgt, lens=55.0):
        cam_o.location = Vector(pos)
        cam_d.lens = lens
        d = Vector(tgt) - Vector(pos)
        cam_o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

    shots = [
        ("v6_01_ilm_side34.png",   (66.0, -34.0, 22.0),  (0.0,  1.2, 20.5), 42.0),
        ("v6_02_ilm_low_front.png",(36.0, -56.0,  6.5),  (0.0,  0.0, 20.5), 38.0),
        ("v6_03_head_cargo.png",   (26.0, -24.0, 32.5),  (0.0, -4.2, 33.0), 54.0),
        ("v6_04_belly_legs.png",   (18.0, -28.0, 16.0),  (0.0,  1.0, 21.5), 48.0),
        ("v6_05_foot_piston.png",  (13.5,  -7.0,  4.8),  (3.8, -3.5,  3.2), 58.0),
    ]
    for fn, pos, tgt, lens in shots:
        _aim(pos, tgt, lens)
        out_p = os.path.join(C.SCRATCH_V6_DIR, fn)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[AT-ACT v6] Rendered {out_p}")

    # Compose 2x2 side-by-side comparison sheets against official ILM 33813.webp & 33817.webp!
    try:
        from PIL import Image
        def _side_by_side(ref_path, ren_path, out_name):
            if not (os.path.exists(ref_path) and os.path.exists(ren_path)):
                return
            im_ref = Image.open(ref_path).convert("RGBA")
            bg_ref = Image.new("RGBA", im_ref.size, (38, 40, 44, 255))
            bg_ref.paste(im_ref, (0, 0), im_ref)
            im_ref_rgb = bg_ref.convert("RGB")
            im_ren = Image.open(ren_path).convert("RGB")
            th = 900
            im_ref_r = im_ref_rgb.resize((int(im_ref_rgb.width * th / im_ref_rgb.height), th), Image.Resampling.LANCZOS)
            im_ren_r = im_ren.resize((int(im_ren.width * th / im_ren.height), th), Image.Resampling.LANCZOS)
            comb = Image.new("RGB", (im_ref_r.width + im_ren_r.width, th), (38, 40, 44))
            comb.paste(im_ref_r, (0, 0))
            comb.paste(im_ren_r, (im_ref_r.width, 0))
            out_c = os.path.join(C.SCRATCH_V6_DIR, out_name)
            comb.save(out_c)
            print(f"[AT-ACT v6] Saved comparison -> {out_c}")

        _side_by_side(C.REF_ILM_SIDE, os.path.join(C.SCRATCH_V6_DIR, "v6_01_ilm_side34.png"), "v6_cmp_side34.png")
        _side_by_side(C.REF_ILM_LOW,  os.path.join(C.SCRATCH_V6_DIR, "v6_02_ilm_low_front.png"), "v6_cmp_low_front.png")
    except Exception as e:
        print(f"[AT-ACT v6] Comparison skipped: {e}")


def main():
    build_rigged_atact_v6()
    render_v6_verification()
    print("ATACT_FILM_REF_AAA_V6_DONE")


if __name__ == "__main__":
    main()
