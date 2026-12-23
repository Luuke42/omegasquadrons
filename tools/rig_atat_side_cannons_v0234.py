import bpy
import math
import os
import shutil
from mathutils import Vector

# Omega Squadrons v0.23.4 - Rig independent AT-AT / AT-ACT cheek side laser cannons
# (atat_side_gun_l & atat_side_gun_r, parented to atat_neckHead) so the armored head
# stays strictly clamped to +/-20 deg while the twin cheek cannons elevate freely upward!

TARGETS = [
    ("ATAT", r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atat_hoth_rigged.glb"),
    ("ATACT", r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atact.glb"),
]
SCRATCH = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"


def _rig_one(label, glb_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)

    arm_obj = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh_obj = [o for o in bpy.data.objects if o.type == "MESH" and "atat" in o.name.lower()][0]
    me = mesh_obj.data
    wm = mesh_obj.matrix_world
    arm_inv = arm_obj.matrix_world.inverted()

    # Check if already rigged cleanly; if so, re-merge side gun weights back into head first for idempotency
    vg_head = mesh_obj.vertex_groups["atat_neckHead"]
    head_idx = vg_head.index

    # Collect all vertices currently belonging to head (or existing side guns on re-runs)
    head_family = {head_idx}
    for bname in ("atat_side_gun_l", "atat_side_gun_r"):
        if bname in mesh_obj.vertex_groups:
            head_family.add(mesh_obj.vertex_groups[bname].index)

    # Identify cheek side-cannon vertices by exact cheek drum separation (|X| > 4.24 in world space)
    # Wait: let's measure exact cheek drum & barrel centers on each side from world-space vertices!
    left_vs = []
    right_vs = []
    left_drum = []
    right_drum = []
    for v in me.vertices:
        in_head = False
        for g in v.groups:
            if g.group in head_family and g.weight > 0.5:
                in_head = True
                break
        if not in_head:
            continue
        p = wm @ v.co
        # Cheek wall stops at |X| = 4.21; rotary cheek drum & side cannon barrel sit cleanly at |X| >= 4.24!
        if p.x >= 4.24 and p.z >= 35.0:
            right_vs.append(v.index)
            if p.x <= 4.95 and p.z <= 38.8:
                right_drum.append(p)
        elif p.x <= -4.24 and p.z >= 35.0:
            left_vs.append(v.index)
            if p.x >= -4.95 and p.z <= 38.8:
                left_drum.append(p)

    print(f"[{label}] side cannon verts: L={len(left_vs)}, R={len(right_vs)}")
    if len(left_vs) < 20 or len(right_vs) < 20:
        raise RuntimeError(f"[{label}] Too few side cannon vertices found! L={len(left_vs)}, R={len(right_vs)}")

    # Compute exact pivot center at the circular rotary cheek mount drum (symmetric in X, same Y/Z)
    def _drum_center(pts, sx):
        if not pts:
            return Vector((sx * 4.72, -15.48, 37.25))
        return Vector((
            sum(p.x for p in pts) / len(pts),
            sum(p.y for p in pts) / len(pts),
            sum(p.z for p in pts) / len(pts),
        ))

    piv_r_w = _drum_center(right_drum, 1.0)
    piv_l_w = _drum_center(left_drum, -1.0)
    # Enforce exact left/right symmetry so both barrels swing identically
    piv_y = 0.5 * (piv_r_w.y + piv_l_w.y)
    piv_z = 0.5 * (piv_r_w.z + piv_l_w.z)
    piv_x = 0.5 * (abs(piv_r_w.x) + abs(piv_l_w.x))
    piv_r_w = Vector((piv_x, piv_y, piv_z))
    piv_l_w = Vector((-piv_x, piv_y, piv_z))

    # Measure barrel tip (max Z in rest pose) relative to pivot so scarif_walker.gd gets exact muzzle!
    r_pts = [wm @ me.vertices[vi].co for vi in right_vs]
    l_pts = [wm @ me.vertices[vi].co for vi in left_vs]
    tip_r = max(r_pts, key=lambda p: (p - piv_r_w).length)
    tip_l = max(l_pts, key=lambda p: (p - piv_l_w).length)
    barrel_len = 0.5 * ((tip_r - piv_r_w).length + (tip_l - piv_l_w).length)
    print(f"[{label}] Drum pivots world: L=({piv_l_w.x:.3f},{piv_l_w.y:.3f},{piv_l_w.z:.3f}) R=({piv_r_w.x:.3f},{piv_r_w.y:.3f},{piv_r_w.z:.3f}) barrel_len={barrel_len:.3f}")
    print(f"[{label}] Tip R world: ({tip_r.x:.3f},{tip_r.y:.3f},{tip_r.z:.3f}) delta=({tip_r.x-piv_r_w.x:.3f},{tip_r.y-piv_r_w.y:.3f},{tip_r.z-piv_r_w.z:.3f})")

    # Add bones atat_side_gun_l and atat_side_gun_r to Armature, parented to atat_neckHead
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_obj.data.edit_bones
    parent_eb = eb["atat_neckHead"]
    # Keep exact same orientation as atat_neckHead (+Y along bone = barrel forward in rest pose!)
    head_dir = (parent_eb.tail - parent_eb.head).normalized()
    head_roll = parent_eb.roll

    for bname, piv_w in (("atat_side_gun_l", piv_l_w), ("atat_side_gun_r", piv_r_w)):
        if bname in eb:
            eb.remove(eb[bname])
        nb = eb.new(bname)
        piv_arm = arm_inv @ piv_w
        nb.head = piv_arm
        nb.tail = piv_arm + head_dir * 4.5
        nb.roll = head_roll
        nb.parent = parent_eb
        nb.use_connect = False

    bpy.ops.object.mode_set(mode="OBJECT")

    # Create/replace vertex groups & move cheek cannon vertices cleanly from atat_neckHead -> side gun bones
    for bname, vlist in (("atat_side_gun_l", left_vs), ("atat_side_gun_r", right_vs)):
        if bname in mesh_obj.vertex_groups:
            mesh_obj.vertex_groups.remove(mesh_obj.vertex_groups[bname])
        vg = mesh_obj.vertex_groups.new(name=bname)
        vg_head.remove(vlist)
        vg.add(vlist, 1.0, "REPLACE")

    # Also print pivot in head-bone local coordinates for reference
    hb_rest = arm_obj.data.bones["atat_neckHead"]
    print(f"[{label}] Head bone head_local={hb_rest.head_local}, side_gun_r head_local={arm_obj.data.bones['atat_side_gun_r'].head_local}")

    # Export updated rigged GLB in place (write to temp first then atomic replace)
    tmp_out = glb_path + ".tmp.glb"
    bpy.ops.export_scene.gltf(
        filepath=tmp_out,
        export_format="GLB",
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_skins=True,
        export_yup=True,
    )
    shutil.move(tmp_out, glb_path)
    print(f"[{label}] EXPORTED {glb_path}: {os.path.getsize(glb_path) / 1024.0:.1f} KB")

    # Render side-view proof of ATAT with head clamped to +20 deg and cheek side cannons elevated +55 deg more (+75 deg total!)
    if label == "ATAT":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=glb_path)
        arm2 = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
        bpy.context.view_layer.objects.active = arm2
        bpy.ops.object.mode_set(mode="POSE")
        pb_h = arm2.pose.bones["atat_neckHead"]
        pb_h.rotation_mode = "YXZ"
        # Level forward + 20 deg up: rest pitch 0.98 rad brings head level, -0.349 pitches up 20 deg!
        pb_h.rotation_euler = (0.98 - math.radians(20.0), 0.0, 0.0)
        for bn in ("atat_side_gun_l", "atat_side_gun_r"):
            pb_g = arm2.pose.bones[bn]
            pb_g.rotation_mode = "YXZ"
            # Extra +50 deg upward elevation on cheek side cannons (70 deg total!)
            pb_g.rotation_euler = (-math.radians(50.0), 0.0, 0.0)
        bpy.ops.object.mode_set(mode="OBJECT")

        scene = bpy.context.scene
        scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x = 960
        scene.render.resolution_y = 640
        w = bpy.data.worlds.new("W")
        scene.world = w
        w.use_nodes = True
        w.node_tree.nodes["Background"].inputs[0].default_value = (0.14, 0.17, 0.22, 1.0)
        w.node_tree.nodes["Background"].inputs[1].default_value = 1.2
        ld = bpy.data.lights.new("Sun", "SUN")
        ld.energy = 3.5
        lo = bpy.data.objects.new("Sun", ld)
        lo.rotation_euler = (math.radians(45), 0, math.radians(-35))
        scene.collection.objects.link(lo)
        cd = bpy.data.cameras.new("Cam")
        cd.lens = 50.0
        co = bpy.data.objects.new("Cam", cd)
        scene.collection.objects.link(co)
        scene.camera = co
        ctr = Vector((0.0, -21.0, 29.0))
        co.location = ctr + Vector((24.0, -10.0, 3.0))
        co.rotation_euler = (ctr - co.location).to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.join(SCRATCH, "v0234_atat_side_cannons_elevated_proof.png")
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print("PROOF_RENDER:", out_png)


def main():
    for label, glb_path in TARGETS:
        _rig_one(label, glb_path)
    print("ATAT_SIDE_CANNONS_RIG_OK")


if __name__ == "__main__":
    main()
