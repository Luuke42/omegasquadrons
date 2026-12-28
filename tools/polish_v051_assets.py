import os
import sys
import math
import bpy
import bmesh

# Godot Squadrons v0.5.1 - Blender 5.3.1 Targeted Asset Polish.
# 1. assets/og/naboo_cruiser.glb: smooth Catmull-Clark subsurf + weighted normals (eliminate foil crinkling)
# 2. assets/fotg/eta2_anakin.glb: smooth bevel + weighted normals + fix untextured cyan wing-root material
# Strictly 7-bit ASCII.

ASSETS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets"))


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load_glb(rel_path):
    clear_scene()
    full_path = os.path.join(ASSETS, rel_path)
    if not os.path.isfile(full_path):
        raise FileNotFoundError(full_path)
    bpy.ops.import_scene.gltf(filepath=full_path)
    print(f"LOADED: {rel_path}")
    return full_path


def export_glb(full_path):
    bpy.ops.export_scene.gltf(
        filepath=full_path,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_yup=True,
    )
    print(f"EXPORTED: {full_path} ({os.path.getsize(full_path) / 1024.0:.1f} KB)")


def has_image_in_tree(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            return True
    return False


def get_bsdf(mat):
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    return None


def polish_naboo_cruiser():
    path = load_glb(r"og\naboo_cruiser.glb")
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    total_before = 0
    total_after = 0
    for o in objs:
        total_before += len(o.data.polygons)
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o

        # Merge duplicate seam verts, tris -> quads, recalc outward normals
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
        bmesh.ops.join_triangles(
            bm,
            faces=bm.faces,
            angle_face_threshold=0.7,
            angle_shape_threshold=0.7,
        )
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

        # Catmull-Clark Subsurf (level 2) for liquid mirror chrome reflections
        sub = o.modifiers.new(name="SubsurfV051", type="SUBSURF")
        sub.subdivision_type = "CATMULL_CLARK"
        sub.levels = 2
        sub.render_levels = 2
        try:
            bpy.ops.object.modifier_apply(modifier=sub.name)
        except Exception as exc:
            print(f"WARN subsurf {o.name}: {exc}")

        for p in o.data.polygons:
            p.use_smooth = True
        o.data.update()

        # Weighted normals (keep_sharp=False) for razor-smooth hull gradients
        wn = o.modifiers.new(name="WeightedNormalV051", type="WEIGHTED_NORMAL")
        wn.keep_sharp = False
        try:
            bpy.ops.object.modifier_apply(modifier=wn.name)
        except Exception as exc:
            print(f"WARN weighted_normal {o.name}: {exc}")

        for p in o.data.polygons:
            p.use_smooth = True
        o.data.update()
        total_after += len(o.data.polygons)
        print(f"  NABOO MESH {o.name}: polys={total_after}")

    print(f"NABOO_CRUISER polys total: {total_before} -> {total_after}")
    export_glb(path)


def polish_eta2_anakin():
    path = load_glb(r"fotg\eta2_anakin.glb")
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o

        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

        # Smooth shade by angle 44 deg before bevel/weighted normal
        for p in o.data.polygons:
            p.use_smooth = True

        low_n = o.name.lower()
        is_glass = ("glass" in low_n) or ("canopy" in low_n) or ("window" in low_n)
        if not is_glass:
            bev = o.modifiers.new(name="BevelV051", type="BEVEL")
            bev.width = 0.006
            bev.segments = 2
            bev.limit_method = "ANGLE"
            bev.angle_limit = math.radians(38.0)
            bev.harden_normals = False
            bev.use_clamp_overlap = True
            try:
                bpy.ops.object.modifier_apply(modifier=bev.name)
            except Exception as exc:
                print(f"WARN bevel {o.name}: {exc}")

            wn = o.modifiers.new(name="WeightedNormalV051", type="WEIGHTED_NORMAL")
            wn.keep_sharp = False
            try:
                bpy.ops.object.modifier_apply(modifier=wn.name)
            except Exception as exc:
                print(f"WARN wn {o.name}: {exc}")

        for p in o.data.polygons:
            p.use_smooth = True
        o.data.update()

    # Fix stray untextured cyan/sky-blue wing-root / r2 / socket material
    for m in bpy.data.materials:
        ml = m.name.lower()
        bsdf = get_bsdf(m)
        if bsdf is None:
            continue
        has_tex = has_image_in_tree(m)
        bc_inp = bsdf.inputs.get("Base Color")
        bc = tuple(bc_inp.default_value) if bc_inp is not None else (0.5, 0.5, 0.5, 1.0)
        is_cyan_untex = (not has_tex) and (bc[2] > 0.55 and bc[1] > 0.40 and bc[0] < 0.35)
        is_r2_or_sock = ("r2" in ml) or ("socket" in ml)
        if is_cyan_untex or (is_r2_or_sock and not has_tex):
            print(f"  ETA2 MAT FIX -> dark gunmetal: {m.name} (was BC={bc}, has_tex={has_tex})")
            if bc_inp is not None:
                bc_inp.default_value = (0.14, 0.16, 0.20, 1.0)
            met_inp = bsdf.inputs.get("Metallic")
            if met_inp is not None:
                met_inp.default_value = 0.72
            rgh_inp = bsdf.inputs.get("Roughness")
            if rgh_inp is not None:
                rgh_inp.default_value = 0.45
        else:
            print(f"  ETA2 MAT KEEP: {m.name} (BC=({bc[0]:.2f},{bc[1]:.2f},{bc[2]:.2f}), has_tex={has_tex})")

    export_glb(path)


def main():
    print("=== GODOT SQUADRONS v0.5.1 BLENDER POLISH (ETA-2) START ===")
    polish_eta2_anakin()
    print("=== GODOT SQUADRONS v0.5.1 BLENDER POLISH (ETA-2) DONE ===")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
    os._exit(0)
