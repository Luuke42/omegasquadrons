# Split real destructible capital ship subsystems out of GLB hulls in Blender 5.3.1.
# Strictly 7-bit ASCII. Idempotent: always backs up originals first and reads from backup.

import math
import os
import shutil
import sys

import bmesh
import bpy
from mathutils import Vector

ASSETS_ROOT = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg"
BACKUP_ROOT = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\glb_backups_v080"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def blender_to_gltf_pt(p):
    # Blender Z-up after glTF import: glTF (x, y, z) -> Blender (x, -z, y)
    # Inverse: glTF = (bx, bz, -by)
    return Vector((p.x, p.z, -p.y))


def compute_scene_bounds_gltf():
    pts_min = None
    pts_max = None
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None:
            continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            gp = blender_to_gltf_pt(mw @ v.co)
            if pts_min is None:
                pts_min = gp.copy()
                pts_max = gp.copy()
            else:
                pts_min.x = min(pts_min.x, gp.x)
                pts_min.y = min(pts_min.y, gp.y)
                pts_min.z = min(pts_min.z, gp.z)
                pts_max.x = max(pts_max.x, gp.x)
                pts_max.y = max(pts_max.y, gp.y)
                pts_max.z = max(pts_max.z, gp.z)
    ctr = (pts_min + pts_max) * 0.5
    sz = pts_max - pts_min
    raw_max_d = max(0.0001, sz.x, sz.y, sz.z)
    return ctr, raw_max_d


def split_mesh_by_rules(src_obj, rules, ctr, raw_max_d):
    """
    rules: list of (part_name, predicate(nx, ny, nz) -> bool) evaluated in priority order.
    Preserves materials, UVs, and normals cleanly using bmesh.
    """
    mesh = src_obj.data
    mw = src_obj.matrix_world
    n_polys = len(mesh.polygons)
    if n_polys == 0:
        return {}

    part_face_indices = {name: [] for name, _ in rules}
    for poly in mesh.polygons:
        gp = blender_to_gltf_pt(mw @ poly.center)
        nx = (gp.x - ctr.x) / raw_max_d
        ny = (gp.y - ctr.y) / raw_max_d
        nz = (gp.z - ctr.z) / raw_max_d
        for name, pred in rules:
            if pred(nx, ny, nz):
                part_face_indices[name].append(poly.index)
                break

    results = {}
    all_moved = set()
    # First create each split part object by duplicating mesh data and keeping only its faces
    for name, _ in rules:
        idxs = part_face_indices[name]
        if len(idxs) < 40:
            print(f"  SKIP {name}: only {len(idxs)} faces (<40)")
            continue
        all_moved.update(idxs)
        idx_set = set(idxs)

        part_data = src_obj.data.copy()
        part_data.name = name + "_Mesh"
        part_obj = bpy.data.objects.new(name, part_data)
        part_obj.matrix_local = src_obj.matrix_local.copy()
        part_obj.parent = src_obj.parent
        part_obj.matrix_parent_inverse = src_obj.matrix_parent_inverse.copy()
        for col in src_obj.users_collection:
            col.objects.link(part_obj)

        bm = bmesh.new()
        bm.from_mesh(part_data)
        bm.faces.ensure_lookup_table()
        to_del = [f for f in bm.faces if f.index not in idx_set]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
        # Remove loose vertices
        loose_v = [v for v in bm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
        bm.to_mesh(part_data)
        bm.free()
        part_data.update()

        # Compute glTF normalized bbox of split part
        pmin = Vector((1e9, 1e9, 1e9))
        pmax = Vector((-1e9, -1e9, -1e9))
        for v in part_data.vertices:
            gp = blender_to_gltf_pt(mw @ v.co)
            pmin.x = min(pmin.x, (gp.x - ctr.x) / raw_max_d)
            pmin.y = min(pmin.y, (gp.y - ctr.y) / raw_max_d)
            pmin.z = min(pmin.z, (gp.z - ctr.z) / raw_max_d)
            pmax.x = max(pmax.x, (gp.x - ctr.x) / raw_max_d)
            pmax.y = max(pmax.y, (gp.y - ctr.y) / raw_max_d)
            pmax.z = max(pmax.z, (gp.z - ctr.z) / raw_max_d)
        pctr = (pmin + pmax) * 0.5
        results[name] = len(part_data.polygons)
        print(
            f"  SPLIT {name}: faces={len(part_data.polygons)} verts={len(part_data.vertices)} "
            f"ctr=[{pctr.x:.3f},{pctr.y:.3f},{pctr.z:.3f}] "
            f"min=[{pmin.x:.3f},{pmin.y:.3f},{pmin.z:.3f}] "
            f"max=[{pmax.x:.3f},{pmax.y:.3f},{pmax.z:.3f}]"
        )

    if all_moved:
        bm = bmesh.new()
        bm.from_mesh(src_obj.data)
        bm.faces.ensure_lookup_table()
        to_del = [f for f in bm.faces if f.index in all_moved]
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        loose_v = [v for v in bm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
        bm.to_mesh(src_obj.data)
        bm.free()
        src_obj.data.update()
        print(f"  REMAINING {src_obj.name}: faces={len(src_obj.data.polygons)} verts={len(src_obj.data.vertices)}")

    return results


def process_glb(filename, rules_fn):
    dst_path = os.path.join(ASSETS_ROOT, filename)
    bkp_path = os.path.join(BACKUP_ROOT, filename)
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    if not os.path.exists(bkp_path):
        shutil.copy2(dst_path, bkp_path)
        print(f"BACKED UP: {filename} -> {bkp_path}")

    print(f"=== Processing {filename} ===")
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=bkp_path)
    bpy.context.view_layer.update()

    ctr, raw_max_d = compute_scene_bounds_gltf()
    print(f"  bounds glTF: ctr=[{ctr.x:.2f},{ctr.y:.2f},{ctr.z:.2f}] raw_max_d={raw_max_d:.2f}")

    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 0]
    if not mesh_objs:
        raise RuntimeError(f"No mesh objects in {filename}")

    # Pick largest mesh as main hull source
    src_obj = max(mesh_objs, key=lambda o: len(o.data.polygons))
    print(f"  source mesh: {src_obj.name} (faces={len(src_obj.data.polygons)}, mats={len(src_obj.data.materials)})")

    rules = rules_fn()
    split_res = split_mesh_by_rules(src_obj, rules, ctr, raw_max_d)
    if not split_res:
        raise RuntimeError(f"No parts split from {filename}")

    bpy.ops.export_scene.gltf(
        filepath=dst_path,
        export_format="GLB",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    sz = os.path.getsize(dst_path)
    print(f"  EXPORTED {dst_path} ({sz} bytes)")
    if sz < 1024:
        raise RuntimeError(f"Exported file too small: {dst_path}")
    return split_res


def isd_rules():
    return [
        ("Sub_ShieldGen_L", lambda x, y, z: y > 0.104 and x < -0.018 and z < -0.30),
        ("Sub_ShieldGen_R", lambda x, y, z: y > 0.104 and x > 0.018 and z < -0.30),
        ("Sub_Bridge", lambda x, y, z: y > 0.086 and abs(x) < 0.095 and z < -0.30),
    ]


def venator_rules():
    return [
        ("Sub_Bridge_L", lambda x, y, z: y > 0.068 and x < 0.0 and z < -0.10),
        ("Sub_Bridge_R", lambda x, y, z: y > 0.068 and x >= 0.0 and z < -0.10),
    ]


def interdictor_rules():
    return [
        ("Sub_Bridge", lambda x, y, z: y > 0.082 and z < -0.30),
        ("Sub_GravWell_1", lambda x, y, z: y > 0.010 and x < 0.0 and -0.255 < z < -0.162),
        ("Sub_GravWell_2", lambda x, y, z: y > 0.010 and x >= 0.0 and -0.255 < z < -0.162),
        ("Sub_GravWell_3", lambda x, y, z: y > 0.010 and x < 0.0 and -0.162 <= z < -0.070),
        ("Sub_GravWell_4", lambda x, y, z: y > 0.010 and x >= 0.0 and -0.162 <= z < -0.070),
    ]


def main():
    r_isd = process_glb("isd.glb", isd_rules)
    r_ven = process_glb("venator.glb", venator_rules)
    r_int = process_glb("interdictor.glb", interdictor_rules)
    print("CAPITAL_SPLIT_SUMMARY:")
    print("  ISD:", r_isd)
    print("  VENATOR:", r_ven)
    print("  INTERDICTOR:", r_int)
    print("CAPITAL_SPLIT_DONE")


if __name__ == "__main__":
    main()
