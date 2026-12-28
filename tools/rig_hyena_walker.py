# Rig the Hyena Droid Bomber (assets/fotg/hyena.glb) for canonical 4-legged walker stance & walking gait.
# Preserves 100% of original silhouette, UVs, normals, and packed PBR textures on hyena_hull,
# splits into articulated nodes (HyenaFuselage, HyenaNeck, HyenaHead, HyenaLegFL/FR/RL/RR)
# matching VultureAnimator's exact coordinate convention (+Z nose, -Z rear, +Y up in Godot),
# and adds machined metallic rotary shoulder drums, leg-root yokes, head gimbal base, and
# telescoping hydraulic neck hardware so zero air gaps appear in walker mode.
# Strictly 7-bit ASCII.

import argparse
import math
import os
import sys
from collections import deque

import bpy
import bmesh
from mathutils import Matrix, Vector


DEFAULT_GLB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "fotg", "hyena.glb"))

# Exact Blender-space pivot origins (Blender X, Y, Z -> Godot X, Z, -Y):
# - Nose / claws face Blender -Y (Godot +Z).
# - Rear pods / engines face Blender +Y (Godot -Z).
# - Dorsal up is Blender +Z (Godot +Y).
PIVOT_FUSELAGE = Vector((0.0, 0.0, 0.0))
PIVOT_HEAD = Vector((-0.817, 1.70, 0.16))
PIVOT_NECK = Vector((-0.817, 1.75, 0.12))
PIVOT_LEG_FL = Vector((-2.96, 0.35, 0.0))
PIVOT_LEG_FR = Vector((2.96, 0.35, 0.0))
PIVOT_LEG_RL = Vector((-2.96, 0.35, 0.0))
PIVOT_LEG_RR = Vector((2.96, 0.35, 0.0))


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Rig Hyena Droid Bomber for 4-legged walker animation.")
    parser.add_argument("--src", default=DEFAULT_GLB, help="Source hyena.glb path")
    parser.add_argument("--dst", default=DEFAULT_GLB, help="Destination hyena.glb path")
    return parser.parse_args(argv)


def build_joint_metal_material():
    existing = bpy.data.materials.get("hyena_joint_metal")
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name="hyena_joint_metal")
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.145, 0.165, 0.195, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.84
    bsdf.inputs["Roughness"].default_value = 0.36
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_box_uvs(bm):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * 0.5 + 0.5, co.y * 0.5 + 0.5)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (co.y * 0.5 + 0.5, co.z * 0.5 + 0.5)
            else:
                loop[uv_layer].uv = (co.x * 0.5 + 0.5, co.z * 0.5 + 0.5)


def set_smooth_by_angle(bm, angle_deg=35.0):
    thresh = math.radians(angle_deg)
    bm.normal_update()
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2:
            if e.calc_face_angle(0.0) > thresh:
                e.smooth = False
            else:
                e.smooth = True
        else:
            e.smooth = False


def add_beveled_cylinder(bm, center, radius, depth, axis="Z", segments=32, bevel_w=0.015):
    if axis == "X":
        rot = Matrix.Rotation(math.radians(90.0), 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.radians(90.0), 4, "X")
    else:
        rot = Matrix.Identity(4)
    xf = Matrix.Translation(center) @ rot
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=xf,
    )
    verts = ret["verts"]
    vert_set = set(verts)
    cap_edges = []
    for v in verts:
        for e in v.link_edges:
            if e.other_vert(v) in vert_set and len(e.link_faces) == 2:
                ang = e.calc_face_angle(0.0)
                if ang > math.radians(55.0):
                    cap_edges.append(e)
    cap_edges = list(set(cap_edges))
    if bevel_w > 0.0 and cap_edges:
        bmesh.ops.bevel(
            bm,
            geom=cap_edges,
            offset=bevel_w,
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )


def add_beveled_box(bm, center, size_xyz, bevel_w=0.014, rot_euler=(0.0, 0.0, 0.0)):
    sx, sy, sz = size_xyz
    rot = Matrix.Identity(4)
    if any(abs(a) > 1e-6 for a in rot_euler):
        rot = (
            Matrix.Rotation(rot_euler[2], 4, "Z")
            @ Matrix.Rotation(rot_euler[1], 4, "Y")
            @ Matrix.Rotation(rot_euler[0], 4, "X")
        )
    scale = Matrix.Diagonal((sx, sy, sz, 1.0))
    xf = Matrix.Translation(center) @ rot @ scale
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    verts = ret["verts"]
    vset = set(verts)
    edges = list({e for v in verts for e in v.link_edges if e.other_vert(v) in vset})
    if bevel_w > 0.0 and edges:
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )


def append_joint_mesh(target_obj, bm_joint, joint_mat):
    add_box_uvs(bm_joint)
    set_smooth_by_angle(bm_joint, 38.0)

    # Ensure joint_mat is assigned to a material slot on target_obj
    mesh = target_obj.data
    mat_idx = -1
    for i, m in enumerate(mesh.materials):
        if m == joint_mat:
            mat_idx = i
            break
    if mat_idx < 0:
        mesh.materials.append(joint_mat)
        mat_idx = len(mesh.materials) - 1

    for f in bm_joint.faces:
        f.material_index = mat_idx

    # Create temporary mesh, convert via bmesh merge without disturbing target_obj custom normals
    tmp_mesh = bpy.data.meshes.new(target_obj.name + "_joint_tmp")
    bm_joint.to_mesh(tmp_mesh)
    bm_joint.free()
    tmp_obj = bpy.data.objects.new(target_obj.name + "_joint_tmp", tmp_mesh)
    tmp_obj.matrix_world = target_obj.matrix_world.copy()
    for m in mesh.materials:
        tmp_mesh.materials.append(m)
    bpy.context.scene.collection.objects.link(tmp_obj)

    bpy.ops.object.select_all(action="DESELECT")
    target_obj.select_set(True)
    tmp_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    bpy.ops.object.join()


def prepare_source_mesh():
    # Support both fresh single-mesh hyena.glb and idempotent re-run on already rigged hyena.glb.
    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not mesh_objs:
        raise RuntimeError("No mesh objects found in source hyena.glb")

    # Remove previously generated HyenaNeck or joint-only meshes
    keep_objs = []
    for o in mesh_objs:
        if "HyenaNeck" in o.name:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        keep_objs.append(o)

    # Unparent and apply transforms so all vertices sit in unified world coordinates
    for o in keep_objs:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw

    bpy.ops.object.select_all(action="DESELECT")
    for o in keep_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = keep_objs[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(keep_objs) > 1:
        bpy.ops.object.join()

    src = bpy.context.view_layer.objects.active
    src.name = "hyena_source_unified"

    # Strip any previous hyena_joint_metal polygons (for idempotent re-rigging)
    jmat = bpy.data.materials.get("hyena_joint_metal")
    if jmat is not None and jmat.name in [m.name for m in src.data.materials if m]:
        j_idx = [i for i, m in enumerate(src.data.materials) if m and m.name == "hyena_joint_metal"]
        if j_idx:
            bm = bmesh.new()
            bm.from_mesh(src.data)
            del_faces = [f for f in bm.faces if f.material_index in j_idx]
            if del_faces:
                bmesh.ops.delete(bm, geom=del_faces, context="FACES")
                bm.to_mesh(src.data)
            bm.free()
            for idx in reversed(j_idx):
                src.data.materials.pop(index=idx)

    # Remove any leftover empties
    for o in list(bpy.context.scene.objects):
        if o != src:
            bpy.data.objects.remove(o, do_unlink=True)

    return src


def classify_components(src_obj):
    bm = bmesh.new()
    bm.from_mesh(src_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited = set()
    vert_to_part = {}
    stats = {k: 0 for k in ("HyenaLegFL", "HyenaLegFR", "HyenaLegRL", "HyenaLegRR", "HyenaHead", "HyenaFuselage")}

    for v in bm.verts:
        if v.index in visited:
            continue
        q = deque([v])
        visited.add(v.index)
        comp = []
        while q:
            cur = q.popleft()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    q.append(ov)

        xs = [x.co.x for x in comp]
        ys = [x.co.y for x in comp]
        zs = [x.co.z for x in comp]
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        z0, z1 = min(zs), max(zs)

        if x1 < -2.55 and z0 >= 0.34:
            part = "HyenaLegFL"
        elif x0 > 2.55 and z0 >= 0.34:
            part = "HyenaLegFR"
        elif x1 < -2.55 and z1 <= -0.34:
            part = "HyenaLegRL"
        elif x0 > 2.55 and z1 <= -0.34:
            part = "HyenaLegRR"
        elif x0 >= -1.50 and x1 <= -0.15 and y0 >= -0.15 and z0 >= 0.038 and z1 >= 0.35:
            part = "HyenaHead"
        else:
            part = "HyenaFuselage"

        stats[part] += len(comp)
        for x in comp:
            vert_to_part[x.index] = part

    face_sets = {k: set() for k in stats}
    for f in bm.faces:
        part = vert_to_part[f.verts[0].index]
        face_sets[part].add(f.index)

    bm.free()
    print("Classified vertices:", stats, "Total:", sum(stats.values()))
    return face_sets


def extract_part(src_obj, part_name, keep_face_indices, pivot):
    dup_mesh = src_obj.data.copy()
    dup_mesh.name = part_name + "_Mesh"
    dup_obj = bpy.data.objects.new(part_name, dup_mesh)
    bpy.context.scene.collection.objects.link(dup_obj)

    bm = bmesh.new()
    bm.from_mesh(dup_mesh)
    bm.faces.ensure_lookup_table()
    del_faces = [f for f in bm.faces if f.index not in keep_face_indices]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")

    # Remove any orphaned vertices
    orphan_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if orphan_verts:
        bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")

    # Shift vertices so local origin sits exactly at pivot
    if pivot.length_squared > 1e-12:
        for v in bm.verts:
            v.co -= pivot

    bm.to_mesh(dup_mesh)
    bm.free()
    dup_obj.location = pivot.copy()
    return dup_obj


def add_fuselage_joints(fuselage_obj, joint_mat):
    bm = bmesh.new()
    # Twin machined rotary shoulder hinge drums inside wing hinge pylons (|Z| <= 0.34 -> hidden in flight mode!)
    for sx in (-1.0, 1.0):
        cx = sx * 2.96
        cy = 0.35
        # Main heavy rotary drum spanning hinge width
        add_beveled_cylinder(bm, Vector((cx, cy, 0.0)), radius=0.335, depth=0.62, axis="X", segments=32, bevel_w=0.018)
        # Stepped inner & outer bearing flanges
        add_beveled_cylinder(bm, Vector((cx - sx * 0.24, cy, 0.0)), radius=0.352, depth=0.10, axis="X", segments=32, bevel_w=0.012)
        add_beveled_cylinder(bm, Vector((cx + sx * 0.24, cy, 0.0)), radius=0.352, depth=0.10, axis="X", segments=32, bevel_w=0.012)
        # Central recessed axle hub cap
        add_beveled_cylinder(bm, Vector((cx, cy, 0.0)), radius=0.19, depth=0.68, axis="X", segments=24, bevel_w=0.014)
        # 8 radial structural locking ribs around the drum perimeter
        for ri in range(8):
            ang = ri * (math.tau / 8.0)
            ry = cy + math.cos(ang) * 0.32
            rz = math.sin(ang) * 0.32
            add_beveled_box(bm, Vector((cx, ry, rz)), (0.42, 0.055, 0.055), bevel_w=0.008, rot_euler=(ang, 0.0, 0.0))

    # Dorsal hydraulic neck socket collar under HyenaHead (hidden in flight, revealed in walker mode!)
    nx, ny, nz = PIVOT_NECK.x, PIVOT_NECK.y, 0.11
    add_beveled_cylinder(bm, Vector((nx, ny, nz)), radius=0.34, depth=0.12, axis="Z", segments=32, bevel_w=0.015)
    add_beveled_cylinder(bm, Vector((nx, ny, nz + 0.05)), radius=0.25, depth=0.08, axis="Z", segments=32, bevel_w=0.010)
    # 4 recessed bolt lugs around neck collar
    for bi in range(4):
        ang = math.radians(45.0 + bi * 90.0)
        bx = nx + math.cos(ang) * 0.31
        by = ny + math.sin(ang) * 0.31
        add_beveled_box(bm, Vector((bx, by, nz + 0.03)), (0.09, 0.09, 0.09), bevel_w=0.010, rot_euler=(0.0, 0.0, ang))

    append_joint_mesh(fuselage_obj, bm, joint_mat)


def add_head_underside_gimbal(head_obj, joint_mat):
    # Local coordinates relative to PIVOT_HEAD (-0.817, 1.70, 0.16)
    bm = bmesh.new()
    # Armored ventral baseplate sealing underside of HyenaHead when craned upward
    add_beveled_box(bm, Vector((0.0, 0.05, -0.02)), (0.86, 2.15, 0.11), bevel_w=0.028)
    # Forward jaw plate taper
    add_beveled_box(bm, Vector((0.0, -1.02, -0.02)), (0.58, 0.72, 0.09), bevel_w=0.022)
    # Rear counterweight housing
    add_beveled_box(bm, Vector((0.0, 1.05, -0.01)), (0.64, 0.68, 0.10), bevel_w=0.022)
    # Gimbal ball-socket mount where HyenaNeck plugs into the head base
    add_beveled_cylinder(bm, Vector((0.0, 0.05, -0.06)), radius=0.24, depth=0.14, axis="Z", segments=28, bevel_w=0.014)
    append_joint_mesh(head_obj, bm, joint_mat)


def add_leg_root_yokes(leg_obj, is_upper, joint_mat):
    # Local coordinates relative to PIVOT_LEG_* (+-2.96, 0.35, 0.0)
    # Bridges smoothly between rotary shoulder drum (radius 0.335) and blade inner wall (|Z|=0.352)
    # Tucked flush inside |Z| <= 0.44 and |Y| <= 0.38 so completely invisible in flight mode!
    sgn = 1.0 if is_upper else -1.0
    bm = bmesh.new()
    # Twin curved clamping yoke arms gripping the rotary drum
    add_beveled_box(bm, Vector((0.0, 0.0, sgn * 0.36)), (0.52, 0.74, 0.14), bevel_w=0.018)
    add_beveled_cylinder(bm, Vector((0.0, 0.0, sgn * 0.24)), radius=0.26, depth=0.56, axis="X", segments=28, bevel_w=0.014)
    # Fore & aft hydraulic actuator gussets tying yoke into blade spar
    add_beveled_box(bm, Vector((0.0, -0.44, sgn * 0.42)), (0.38, 0.32, 0.14), bevel_w=0.014, rot_euler=(sgn * math.radians(14.0), 0.0, 0.0))
    add_beveled_box(bm, Vector((0.0, 0.44, sgn * 0.42)), (0.38, 0.32, 0.14), bevel_w=0.014, rot_euler=(-sgn * math.radians(14.0), 0.0, 0.0))
    append_joint_mesh(leg_obj, bm, joint_mat)


def build_hyena_neck(joint_mat):
    # Multi-stage telescoping hydraulic droid neck (local Z_bl = 0..1.05 -> Godot Y = 0..1.05).
    # Rest scale in Blender is (0.85, 0.85, 0.01) -> Godot (0.85, 0.01, 0.85) so completely flat/hidden in flight!
    bm = bmesh.new()
    # Lower armored outer hydraulic sleeve
    add_beveled_cylinder(bm, Vector((0.0, 0.0, 0.22)), radius=0.165, depth=0.56, axis="Z", segments=32, bevel_w=0.014)
    # Mid-stage stepped piston collar rings
    for rz, rad in ((0.12, 0.195), (0.38, 0.190), (0.64, 0.165), (0.88, 0.155)):
        add_beveled_cylinder(bm, Vector((0.0, 0.0, rz)), radius=rad, depth=0.075, axis="Z", segments=32, bevel_w=0.010)
    # Upper inner telescoping piston core
    add_beveled_cylinder(bm, Vector((0.0, 0.0, 0.68)), radius=0.125, depth=0.68, axis="Z", segments=28, bevel_w=0.012)
    # Dual lateral hydraulic stabilizer rods (port & starboard of neck column)
    for sx in (-1.0, 1.0):
        add_beveled_cylinder(bm, Vector((sx * 0.185, 0.02, 0.48)), radius=0.038, depth=0.92, axis="Z", segments=24, bevel_w=0.006)
        add_beveled_cylinder(bm, Vector((sx * 0.185, 0.02, 0.26)), radius=0.056, depth=0.38, axis="Z", segments=24, bevel_w=0.008)
    # Rear dorsal armored cable spine
    add_beveled_box(bm, Vector((0.0, 0.145, 0.50)), (0.14, 0.09, 0.94), bevel_w=0.012)

    add_box_uvs(bm)
    set_smooth_by_angle(bm, 38.0)

    mesh = bpy.data.meshes.new("HyenaNeck_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(joint_mat)

    neck_obj = bpy.data.objects.new("HyenaNeck", mesh)
    neck_obj.location = PIVOT_NECK.copy()
    neck_obj.scale = (0.85, 0.85, 0.01)
    bpy.context.scene.collection.objects.link(neck_obj)
    return neck_obj


def main():
    args = parse_args()
    src_path = os.path.abspath(args.src)
    dst_path = os.path.abspath(args.dst)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_path)

    src_obj = prepare_source_mesh()
    face_sets = classify_components(src_obj)
    joint_mat = build_joint_metal_material()

    pivots = {
        "HyenaFuselage": PIVOT_FUSELAGE,
        "HyenaHead": PIVOT_HEAD,
        "HyenaLegFL": PIVOT_LEG_FL,
        "HyenaLegFR": PIVOT_LEG_FR,
        "HyenaLegRL": PIVOT_LEG_RL,
        "HyenaLegRR": PIVOT_LEG_RR,
    }

    parts = {}
    for pname, piv in pivots.items():
        parts[pname] = extract_part(src_obj, pname, face_sets[pname], piv)

    # Remove unified temporary source mesh
    src_mesh = src_obj.data
    bpy.data.objects.remove(src_obj, do_unlink=True)
    if src_mesh.users == 0:
        bpy.data.meshes.remove(src_mesh)

    # Add machined metallic joint hardware
    add_fuselage_joints(parts["HyenaFuselage"], joint_mat)
    add_head_underside_gimbal(parts["HyenaHead"], joint_mat)
    add_leg_root_yokes(parts["HyenaLegFL"], True, joint_mat)
    add_leg_root_yokes(parts["HyenaLegFR"], True, joint_mat)
    add_leg_root_yokes(parts["HyenaLegRL"], False, joint_mat)
    add_leg_root_yokes(parts["HyenaLegRR"], False, joint_mat)
    parts["HyenaNeck"] = build_hyena_neck(joint_mat)

    # Create clean root EMPTY matching vulture.glb hierarchy
    root = bpy.data.objects.new("hyena", None)
    root.location = (0.0, 0.0, 0.0)
    bpy.context.scene.collection.objects.link(root)

    ordered = [
        "HyenaFuselage",
        "HyenaNeck",
        "HyenaHead",
        "HyenaLegFL",
        "HyenaLegFR",
        "HyenaLegRL",
        "HyenaLegRR",
    ]
    for pname in ordered:
        obj = parts[pname]
        obj.parent = root

    # Print final rigged hierarchy & bounds summary
    print("=== RIGGED HYENA HIERARCHY ===")
    for pname in ordered:
        o = parts[pname]
        vs = [v.co for v in o.data.vertices]
        xs = [v.x for v in vs]
        ys = [v.y for v in vs]
        zs = [v.z for v in vs]
        print(
            f"  {pname:14s}: verts={len(vs):4d} polys={len(o.data.polygons):4d} "
            f"loc=({o.location.x:+.3f},{o.location.y:+.3f},{o.location.z:+.3f}) "
            f"scale=({o.scale.x:.2f},{o.scale.y:.2f},{o.scale.z:.2f}) "
            f"localBl X[{min(xs):+.2f},{max(xs):+.2f}] Y[{min(ys):+.2f},{max(ys):+.2f}] Z[{min(zs):+.2f},{max(zs):+.2f}]"
        )

    bpy.ops.export_scene.gltf(
        filepath=dst_path,
        export_format="GLB",
        export_image_format="AUTO",
        export_materials="EXPORT",
        export_normals=True,
        export_texcoords=True,
        export_apply=False,
        use_selection=False,
    )
    size_kb = os.path.getsize(dst_path) / 1024.0
    print(f"Exported rigged Hyena Droid Bomber -> {dst_path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
