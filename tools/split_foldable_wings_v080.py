# Split single-mesh foldable-wing starfighter GLBs into articulated named wing nodes
# pivoted at their exact hinge drums (ported from order42 fotgModels.ts).
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/split_foldable_wings_v080.py

import os
import shutil
import bpy
import bmesh
from mathutils import Vector

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
BACKUP_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\glb_backups_v080"


def ensure_backup(rel_path):
    src = os.path.join(REPO_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print("BACKUP_CREATED:", dst)
    return dst, src


def bl_to_gltf(v):
    # Blender Z-up (bx, by, bz) -> glTF Y-up (gx, gy, gz) = (bx, bz, -by)
    return Vector((v.x, v.z, -v.y))


def gltf_to_bl(gx, gy, gz):
    # glTF Y-up (gx, gy, gz) -> Blender Z-up (bx, by, bz) = (gx, -gz, gy)
    return Vector((gx, -gz, gy))


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def find_target_mesh(preferred_names=None):
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 0]
    if not meshes:
        return None
    if preferred_names:
        for nm in preferred_names:
            for o in meshes:
                if o.name.lower() == nm.lower():
                    return o
    # Pick largest polygon count mesh
    meshes.sort(key=lambda o: len(o.data.polygons), reverse=True)
    return meshes[0]


def classify_islands_and_split(src_obj, classify_fn, pivot_gltf_map, keep_name="hull", optional=False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mw = src_obj.matrix_world.copy()
    mesh = src_obj.data
    n_verts = len(mesh.vertices)
    n_polys = len(mesh.polygons)
    if n_verts == 0 or n_polys == 0:
        print("SKIP_EMPTY:", src_obj.name)
        return False

    # Build welded union-find across vertices within 2mm in glTF root space
    parent = list(range(n_verts))

    def uf_find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def uf_union(a, b):
        ra = uf_find(a)
        rb = uf_find(b)
        if ra != rb:
            parent[ra] = rb

    gverts = [bl_to_gltf(mw @ v.co) for v in mesh.vertices]
    welder = {}
    for i, gv in enumerate(gverts):
        key = (round(gv.x * 500.0), round(gv.y * 500.0), round(gv.z * 500.0))
        prev = welder.get(key)
        if prev is not None:
            uf_union(i, prev)
        else:
            welder[key] = i

    for poly in mesh.polygons:
        vs = poly.vertices
        if len(vs) < 2:
            continue
        v0 = vs[0]
        for vi in vs[1:]:
            uf_union(v0, vi)

    comp_bounds = {}
    for i, gv in enumerate(gverts):
        r = uf_find(i)
        b = comp_bounds.get(r)
        if b is None:
            comp_bounds[r] = [gv.x, gv.x, gv.y, gv.y, gv.z, gv.z]
        else:
            if gv.x < b[0]:
                b[0] = gv.x
            if gv.x > b[1]:
                b[1] = gv.x
            if gv.y < b[2]:
                b[2] = gv.y
            if gv.y > b[3]:
                b[3] = gv.y
            if gv.z < b[4]:
                b[4] = gv.z
            if gv.z > b[5]:
                b[5] = gv.z

    comp_role = {}
    for r, b in comp_bounds.items():
        comp_role[r] = classify_fn(b[0], b[1], b[2], b[3], b[4], b[5])

    role_polys = {}
    for p_idx, poly in enumerate(mesh.polygons):
        role = comp_role[uf_find(poly.vertices[0])]
        role_polys.setdefault(role, []).append(p_idx)

    counts = {k: len(v) for k, v in role_polys.items()}
    print("  ISLAND_POLY_COUNTS:", counts, "total=", n_polys, "islands=", len(comp_bounds))

    required_roles = list(pivot_gltf_map.keys())
    for rr in required_roles:
        if len(role_polys.get(rr, [])) == 0:
            print("  ABORT_MISSING_BUCKET:", rr)
            return False

    if optional:
        for rr in required_roles:
            frac = len(role_polys[rr]) / float(max(1, n_polys))
            if frac > 0.60 or len(role_polys[rr]) < 20:
                print(f"  OPTIONAL_SKIP: bucket {rr} frac={frac:.3f} count={len(role_polys[rr])}")
                return False

    # Keep original parent object (if any) and transform in world space
    orig_parent = src_obj.parent
    orig_name = src_obj.name

    # First ensure src_obj has baked world transform on a clean duplicate per role
    created_objs = []
    all_roles = [keep_name] + required_roles
    # Also include any non-hull non-required roles into keep_name
    for rk in list(role_polys.keys()):
        if rk not in all_roles:
            role_polys.setdefault(keep_name, []).extend(role_polys[rk])

    for role in all_roles:
        p_list = role_polys.get(role, [])
        if not p_list:
            continue
        keep_set = set(p_list)

        dup_mesh = mesh.copy()
        dup_obj = bpy.data.objects.new(role, dup_mesh)
        bpy.context.scene.collection.objects.link(dup_obj)
        dup_obj.matrix_world = mw.copy()

        # Bake world transform into mesh vertices so origin sits at world (0,0,0)
        dup_mesh.transform(mw)
        dup_obj.matrix_world.identity()

        # Remove polygons not belonging to this role using bmesh
        bm = bmesh.new()
        bm.from_mesh(dup_mesh)
        bm.faces.ensure_lookup_table()
        del_faces = [f for idx, f in enumerate(bm.faces) if idx not in keep_set]
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        # Remove loose verts
        loose_verts = [v for v in bm.verts if not v.link_faces]
        if loose_verts:
            bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
        bm.to_mesh(dup_mesh)
        bm.free()

        if role in pivot_gltf_map:
            pg = pivot_gltf_map[role]
            origin_bl = gltf_to_bl(pg[0], pg[1], pg[2])
            # Shift mesh data by -origin_bl, then place object at +origin_bl
            for v in dup_mesh.vertices:
                v.co -= origin_bl
            dup_mesh.update()
            dup_obj.location = origin_bl
        else:
            dup_obj.location = Vector((0.0, 0.0, 0.0))

        # Preserve exact mesh/node naming cleanly
        dup_obj.name = role
        dup_mesh.name = role + "_Mesh"
        created_objs.append(dup_obj)

    # Remove old source object
    bpy.data.objects.remove(src_obj, do_unlink=True)

    # Re-parent split objects under original parent (if any) without moving them in world space
    if orig_parent is not None:
        orig_parent.location = Vector((0.0, 0.0, 0.0))
        orig_parent.rotation_euler = (0.0, 0.0, 0.0)
        orig_parent.scale = (1.0, 1.0, 1.0)
        bpy.context.view_layer.update()
        for o in created_objs:
            o.parent = orig_parent
    print(f"  SPLIT_OK: replaced '{orig_name}' with {[o.name for o in created_objs]}")
    return True


def export_glb(out_path):
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_apply=False,
    )
    print("EXPORTED:", out_path, "bytes=", os.path.getsize(out_path))


def process_uwing():
    print("=== SPLIT: u-wing.glb ===")
    src_bak, dst = ensure_backup("assets/fotg/u-wing.glb")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    obj = find_target_mesh(["hull"])
    if obj is None:
        print("FAIL_NO_MESH: u-wing")
        return
    # Existing hull glTF translation = (0.0001717, -0.1255277, 0.9401549)
    # Order42 pivots relative to hull: (+/-1.55, 0.151, -0.34)
    # Root glTF hinges:
    piv_l = (1.5501717, 0.0254723, 0.6001549)
    piv_r = (-1.5498283, 0.0254723, 0.6001549)
    # Classify in hull local X (note hull tx ~ 0.00017, negligible vs 2.60)
    ok = classify_islands_and_split(
        obj,
        lambda mnX, mxX, mnY, mxY, mnZ, mxZ: "WingLeft" if mxX > 2.60 else ("WingRight" if mnX < -2.60 else "hull"),
        {"WingLeft": piv_l, "WingRight": piv_r},
        keep_name="hull",
        optional=False,
    )
    if ok:
        export_glb(dst)


def process_bwing():
    print("=== SPLIT: b-wing.glb ===")
    src_bak, dst = ensure_backup("assets/fotg/b-wing.glb")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    obj = find_target_mesh(["hull"])
    if obj is None:
        print("FAIL_NO_MESH: b-wing")
        return
    # Existing hull glTF translation = (-0.0013996, 3.5735659, -0.9891019)
    # Order42 pivots relative to hull: (+/-0.76, -1.228, 0.0)
    piv_l = (0.7586004, 2.3455659, -0.9891019)
    piv_r = (-0.7613996, 2.3455659, -0.9891019)
    ok = classify_islands_and_split(
        obj,
        lambda mnX, mxX, mnY, mxY, mnZ, mxZ: "WingLeft" if mxX > 2.50 else ("WingRight" if mnX < -2.50 else "hull"),
        {"WingLeft": piv_l, "WingRight": piv_r},
        keep_name="hull",
        optional=False,
    )
    if ok:
        export_glb(dst)


def process_vwing():
    print("=== SPLIT: v-wing.glb ===")
    src_bak, dst = ensure_backup("assets/fotg/v-wing.glb")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    obj = find_target_mesh(["hull"])
    if obj is None:
        print("FAIL_NO_MESH: v-wing")
        return
    def cls_vw(mnX, mxX, mnY, mxY, mnZ, mxZ):
        min_abs_x = 0.0 if (mnX <= 0.0 and mxX >= 0.0) else min(abs(mnX), abs(mxX))
        if min_abs_x >= 1.48 and mxZ <= -0.90:
            is_left = (mnX + mxX) * 0.5 > 0.0
            is_upper = mxY > 0.55
            if is_upper:
                return "WingUpperLeft" if is_left else "WingUpperRight"
            return "WingLowerLeft" if is_left else "WingLowerRight"
        return "hull"

    piv_l = (1.68, 0.15, -1.75)
    piv_r = (-1.68, 0.15, -1.75)
    ok = classify_islands_and_split(
        obj,
        cls_vw,
        {
            "WingUpperLeft": piv_l,
            "WingUpperRight": piv_r,
            "WingLowerLeft": piv_l,
            "WingLowerRight": piv_r,
        },
        keep_name="hull",
        optional=False,
    )
    if ok:
        export_glb(dst)


def process_optional_og(rel_path, left_thresh, right_thresh, piv_l, piv_r):
    print(f"=== OPTIONAL SPLIT: {rel_path} ===")
    src_bak, dst = ensure_backup(rel_path)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    obj = find_target_mesh(["hull", "HULL_LOD0", "Hull"])
    if obj is None:
        print("FAIL_NO_MESH:", rel_path)
        return
    ok = classify_islands_and_split(
        obj,
        lambda mnX, mxX, mnY, mxY, mnZ, mxZ: "WingLeft" if (mnX > 0.8 and mxX > left_thresh) else ("WingRight" if (mxX < -0.8 and mnX < right_thresh) else "hull"),
        {"WingLeft": piv_l, "WingRight": piv_r},
        keep_name="hull",
        optional=True,
    )
    if ok:
        export_glb(dst)


if __name__ == "__main__":
    process_uwing()
    process_bwing()
    process_vwing()
    process_optional_og("assets/og/nu_shuttle.glb", 3.5, -3.5, (2.8, 0.6, -1.2), (-2.8, 0.6, -1.2))
    process_optional_og("assets/og/assault_gunboat.glb", 2.8, -2.8, (1.8, -0.6, -0.5), (-1.8, -0.6, -0.5))
    print("ALL_SPLITS_COMPLETE")
