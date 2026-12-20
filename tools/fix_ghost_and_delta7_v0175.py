import math
import os
import subprocess
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# Omega Squadrons v0.17.5:
# 1) Level baked tilt (~21.9 deg roll / ~3.0 deg pitch) in assets/fotg/ghost_vcx100.glb
# 2) Rebuild AstromechDome split on assets/fotg/delta7.glb from git ea5d665
#    without collapsing material indices (strip_unused_materials fix).
# Strictly 7-bit ASCII.

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
GHOST_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "ghost_vcx100.glb")
DELTA7_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "delta7.glb")
TMP_ORIG_DELTA7 = os.path.join(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch",
    "orig_delta7_bin.glb",
)


def bl_to_gltf(v):
    return Vector((v.x, v.z, -v.y))


def gltf_to_bl(gx, gy, gz):
    return Vector((gx, -gz, gy))


def strip_unused_materials_safe(obj):
    mesh = obj.data
    if not mesh.materials:
        return
    used = set(p.material_index for p in mesh.polygons)
    if len(used) == len(mesh.materials):
        return
    old_mats = list(mesh.materials)
    remap = {}
    new_mats = []
    for old_i in sorted(used):
        if 0 <= old_i < len(old_mats) and old_mats[old_i] is not None:
            remap[old_i] = len(new_mats)
            new_mats.append(old_mats[old_i])
    remapped = [remap.get(p.material_index, 0) for p in mesh.polygons]
    mesh.materials.clear()
    for m in new_mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", remapped)
    mesh.update()


def mat_poly_counts(obj):
    me = obj.data
    counts = {}
    for p in me.polygons:
        mi = p.material_index
        mn = me.materials[mi].name if 0 <= mi < len(me.materials) and me.materials[mi] else f"idx_{mi}"
        counts[mn] = counts.get(mn, 0) + 1
    return counts


def export_glb(out_path):
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
    )


def fix_ghost():
    print("=== FIX GHOST_VCX100 ===")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=GHOST_GLB)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert len(meshes) == 1, f"Expected 1 mesh in ghost_vcx100.glb, got {len(meshes)}"
    obj = meshes[0]
    me = obj.data

    mw = obj.matrix_world.copy()
    me.transform(mw)
    obj.matrix_world = Matrix.Identity(4)

    n = len(me.vertices)
    coords = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", coords)
    pts = coords.reshape((n, 3))

    mean = pts.mean(axis=0)
    cov = np.cov((pts - mean).T)
    evals, evecs = np.linalg.eigh(cov)

    # Smallest eigenvalue = vertical thickness axis (+Z in Blender)
    u_z = evecs[:, 0].astype(np.float64)
    if u_z[2] < 0.0:
        u_z = -u_z
    u_z /= np.linalg.norm(u_z)

    # Middle eigenvalue = wingspan axis (+X in Blender)
    u_x = evecs[:, 1].astype(np.float64)
    if u_x[0] < 0.0:
        u_x = -u_x
    # Right-handed longitudinal axis (+Y in Blender)
    u_y = np.cross(u_z, u_x)
    if u_y[1] < 0.0:
        u_y = -u_y
    u_y /= np.linalg.norm(u_y)
    u_x = np.cross(u_y, u_z)
    u_x /= np.linalg.norm(u_x)

    R = np.vstack([u_x, u_y, u_z])
    det = float(np.linalg.det(R))
    assert det > 0.999, f"Expected proper rotation det=+1, got {det}"
    print(f"GHOST_PCA_U_X={np.round(u_x, 5)} U_Y={np.round(u_y, 5)} U_Z={np.round(u_z, 5)} det={det:.5f}")

    m4 = Matrix((
        (float(R[0, 0]), float(R[0, 1]), float(R[0, 2]), 0.0),
        (float(R[1, 0]), float(R[1, 1]), float(R[1, 2]), 0.0),
        (float(R[2, 0]), float(R[2, 1]), float(R[2, 2]), 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    me.transform(m4)

    coords2 = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", coords2)
    pts2 = coords2.reshape((n, 3))
    bb_min = pts2.min(axis=0)
    bb_max = pts2.max(axis=0)
    center = 0.5 * (bb_min + bb_max)
    me.transform(Matrix.Translation((-float(center[0]), -float(center[1]), -float(center[2]))))
    me.update()

    coords3 = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", coords3)
    pts3 = coords3.reshape((n, 3))
    bmin = pts3.min(axis=0)
    bmax = pts3.max(axis=0)
    left_ext = pts3[pts3[:, 0] < -14.0]
    right_ext = pts3[pts3[:, 0] > 14.0]
    assert len(left_ext) > 0 and len(right_ext) > 0, "Missing Ghost airlock tips"
    lm = left_ext.mean(axis=0)
    rm = right_ext.mean(axis=0)
    dz = float(rm[2] - lm[2])
    dx = float(rm[0] - lm[0])
    roll_deg = math.degrees(math.atan2(dz, dx))
    print(f"GHOST_LEVELED_BBOX: X[{bmin[0]:.2f},{bmax[0]:.2f}] Y[{bmin[1]:.2f},{bmax[1]:.2f}] Z[{bmin[2]:.2f},{bmax[2]:.2f}]")
    print(f"GHOST_AIRLOCKS: L={np.round(lm, 3)} R={np.round(rm, 3)} dz={dz:.3f} roll_deg={roll_deg:.3f}")
    assert abs(dz) < 0.25, f"Ghost airlock height mismatch {dz}"
    assert abs(roll_deg) < 1.0, f"Ghost roll still nonzero {roll_deg}"

    export_glb(GHOST_GLB)
    print(f"GHOST_EXPORTED: {GHOST_GLB} ({os.path.getsize(GHOST_GLB) / 1024.0:.1f} KB)")


def fix_delta7():
    print("=== FIX DELTA7 ASTROMECH ===")
    os.makedirs(os.path.dirname(TMP_ORIG_DELTA7), exist_ok=True)
    raw = subprocess.check_output(["git", "-C", REPO_ROOT, "show", "ea5d665:assets/fotg/delta7.glb"])
    with open(TMP_ORIG_DELTA7, "wb") as f:
        f.write(raw)
    print(f"EXTRACTED_ORIG_DELTA7: {len(raw) / 1024.0:.1f} KB")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=TMP_ORIG_DELTA7)

    hull_obj = bpy.data.objects.get("hull")
    gear_obj = bpy.data.objects.get("gear")
    assert hull_obj is not None and gear_obj is not None, "Missing hull or gear in orig delta7.glb"

    delta7_mats = {
        "Astromech_VW",
        "R2D2_eye",
        "BlueGlow",
        "BlueGlow_trans",
        "R2_glow",
        "R2_glow_green",
        "RedGlow",
        "WhiteGlow",
    }
    pivot_gltf = (0.759, 0.245, -0.596)

    mesh = hull_obj.data
    mw = hull_obj.matrix_world.copy()
    mats = [m.name if m else "" for m in mesh.materials]
    dome_poly_indices = set()
    for pi, p in enumerate(mesh.polygons):
        mn = mats[p.material_index] if p.material_index < len(mats) else ""
        if mn in delta7_mats:
            dome_poly_indices.add(pi)
    assert len(dome_poly_indices) > 4000, f"Unexpected dome poly count: {len(dome_poly_indices)}"

    dome_mesh = mesh.copy()
    dome_mesh.name = "AstromechDome_Mesh"
    dome_mesh.transform(mw)

    bm_d = bmesh.new()
    bm_d.from_mesh(dome_mesh)
    bm_d.faces.ensure_lookup_table()
    del_d = [f for idx, f in enumerate(bm_d.faces) if idx not in dome_poly_indices]
    bmesh.ops.delete(bm_d, geom=del_d, context="FACES")
    loose_d = [v for v in bm_d.verts if not v.link_faces]
    if loose_d:
        bmesh.ops.delete(bm_d, geom=loose_d, context="VERTS")
    bm_d.to_mesh(dome_mesh)
    bm_d.free()

    origin_bl = gltf_to_bl(pivot_gltf[0], pivot_gltf[1], pivot_gltf[2])
    for v in dome_mesh.vertices:
        v.co -= origin_bl
    dome_mesh.update()

    dome_obj = bpy.data.objects.new("AstromechDome", dome_mesh)
    bpy.context.scene.collection.objects.link(dome_obj)
    strip_unused_materials_safe(dome_obj)

    bm_s = bmesh.new()
    bm_s.from_mesh(mesh)
    bm_s.faces.ensure_lookup_table()
    del_s = [f for idx, f in enumerate(bm_s.faces) if idx in dome_poly_indices]
    bmesh.ops.delete(bm_s, geom=del_s, context="FACES")
    loose_s = [v for v in bm_s.verts if not v.link_faces]
    if loose_s:
        bmesh.ops.delete(bm_s, geom=loose_s, context="VERTS")
    bm_s.to_mesh(mesh)
    bm_s.free()
    mesh.update()
    strip_unused_materials_safe(hull_obj)

    dome_obj.parent = hull_obj
    inv_mw = mw.inverted()
    dome_obj.location = inv_mw @ origin_bl
    dome_obj.rotation_euler = (0.0, 0.0, 0.0)
    dome_obj.scale = (1.0, 1.0, 1.0)

    dome_counts = mat_poly_counts(dome_obj)
    hull_counts = mat_poly_counts(hull_obj)
    gear_counts = mat_poly_counts(gear_obj)
    print(f"DELTA7_DOME_MATS: {dome_counts}")
    print(f"DELTA7_HULL_MATS: {hull_counts}")
    print(f"DELTA7_GEAR_MATS: {gear_counts}")

    assert dome_counts.get("Astromech_VW", 0) > 3000, f"Astromech_VW lost: {dome_counts}"
    assert dome_counts.get("R2D2_eye", 0) > 200, f"R2D2_eye lost: {dome_counts}"
    assert dome_counts.get("BlueGlow", 0) < 200, f"BlueGlow collapsed: {dome_counts}"
    assert "ARC_cockpitGlass" in hull_counts and "Delta7_hull" in hull_counts and "Delta7_other" in hull_counts
    assert "Delta7_other" in gear_counts

    export_glb(DELTA7_GLB)
    print(f"DELTA7_EXPORTED: {DELTA7_GLB} ({os.path.getsize(DELTA7_GLB) / 1024.0:.1f} KB)")

    # Re-import sanity check!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=DELTA7_GLB)
    re_dome = bpy.data.objects.get("AstromechDome")
    assert re_dome is not None, "Re-imported delta7 missing AstromechDome"
    re_counts = mat_poly_counts(re_dome)
    print(f"DELTA7_REIMPORT_DOME_MATS: {re_counts}")
    assert re_counts.get("Astromech_VW", 0) > 3000 and re_counts.get("R2D2_eye", 0) > 200


if __name__ == "__main__":
    fix_ghost()
    fix_delta7()
    print("ALL_V0175_GLB_FIXES_OK")
