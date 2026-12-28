# Split the 4 ventral landing gear assemblies out of assets/og/acclamator.glb
# into a dedicated sibling mesh node named "LandingGear", while preserving 100%
# of original materials, UVs, textures, normals, and hull geometry, and adding
# sleek flush ventral gear-bay hatch frames on the clean flying hull.
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/split_acclamator_landing_gear.py

import os
import math
import json
import shutil
import bpy
import bmesh
from mathutils import Vector, Matrix

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
TARGET_GLB = os.path.join(REPO_ROOT, "assets", "og", "acclamator.glb")
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\gear_v273"
BACKUP_GLB = os.path.join(SCRATCH_DIR, "backups", "acclamator.glb")

# Exact XY bounding zones of the 4 ventral landing gear assemblies (Blender space):
# Front pair centered around X = +-7.4, Y = -13.5
# Rear pair centered around X = +-11.2, Y = +22.5
LEG_ZONES = [
    {"name": "FL", "x": (-10.4, -4.4), "y": (-19.2, -7.8), "z_max_top": -5.0, "bay_x": (-9.7, -5.1), "bay_y": (-18.1, -8.9)},
    {"name": "FR", "x": (4.4, 10.4), "y": (-19.2, -7.8), "z_max_top": -5.0, "bay_x": (5.1, 9.7), "bay_y": (-18.1, -8.9)},
    {"name": "RL", "x": (-14.8, -7.6), "y": (15.8, 29.2), "z_max_top": -6.0, "bay_x": (-14.0, -8.4), "bay_y": (17.0, 28.0)},
    {"name": "RR", "x": (7.6, 14.8), "y": (15.8, 29.2), "z_max_top": -6.0, "bay_x": (8.4, 14.0), "bay_y": (17.0, 28.0)},
]


def ensure_backup():
    os.makedirs(os.path.dirname(BACKUP_GLB), exist_ok=True)
    if not os.path.exists(BACKUP_GLB):
        shutil.copy2(TARGET_GLB, BACKUP_GLB)
        print("BACKUP_CREATED:", BACKUP_GLB)
    return BACKUP_GLB


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def strip_unused_materials(obj):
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
        if old_i < len(old_mats):
            remap[old_i] = len(new_mats)
            new_mats.append(old_mats[old_i])
    remapped = [remap.get(p.material_index, 0) for p in mesh.polygons]
    mesh.materials.clear()
    for m in new_mats:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index", remapped)
    mesh.update()


def classify_welded_gear_polygons(obj):
    mesh = obj.data
    mw = obj.matrix_world.copy()
    n_verts = len(mesh.vertices)
    parent = list(range(n_verts))

    def uf_find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def uf_union(a, b):
        ra, rb = uf_find(a), uf_find(b)
        if ra != rb:
            parent[ra] = rb

    wverts = [mw @ v.co for v in mesh.vertices]
    grid = {}
    for i, wv in enumerate(wverts):
        key = (round(wv.x * 60.0), round(wv.y * 60.0), round(wv.z * 60.0))
        prev = grid.get(key)
        if prev is not None:
            uf_union(i, prev)
        else:
            grid[key] = i

    for poly in mesh.polygons:
        vs = poly.vertices
        for vi in vs[1:]:
            uf_union(vs[0], vi)

    comps = {}
    for p_idx, poly in enumerate(mesh.polygons):
        r = uf_find(poly.vertices[0])
        c = comps.get(r)
        if c is None:
            c = {
                "polys": [],
                "min": [1e9, 1e9, 1e9],
                "max": [-1e9, -1e9, -1e9],
            }
            comps[r] = c
        c["polys"].append(p_idx)
        for vi in poly.vertices:
            v = wverts[vi]
            if v.x < c["min"][0]: c["min"][0] = v.x
            if v.x > c["max"][0]: c["max"][0] = v.x
            if v.y < c["min"][1]: c["min"][1] = v.y
            if v.y > c["max"][1]: c["max"][1] = v.y
            if v.z < c["min"][2]: c["min"][2] = v.z
            if v.z > c["max"][2]: c["max"][2] = v.z

    gear_poly_indices = set()
    matched_comps = []
    for r, c in comps.items():
        x0, y0, z0 = c["min"]
        x1, y1, z1 = c["max"]
        # Must be strictly contained in one of the 4 leg footprints and below z_max_top
        for lz in LEG_ZONES:
            if (x0 >= lz["x"][0] and x1 <= lz["x"][1]
                    and y0 >= lz["y"][0] and y1 <= lz["y"][1]
                    and z1 <= lz["z_max_top"] and z0 < -8.0):
                gear_poly_indices.update(c["polys"])
                matched_comps.append({
                    "zone": lz["name"],
                    "polys": len(c["polys"]),
                    "min": [round(x0, 3), round(y0, 3), round(z0, 3)],
                    "max": [round(x1, 3), round(y1, 3), round(z1, 3)],
                })
                break

    return gear_poly_indices, matched_comps


def check_ventral_watertight_and_add_bay_hatches(hull_obj):
    # Raycast the 4 leg footprints from below onto the cleaned hull to confirm
    # there are zero open holes in the ventral hull and to conform 4 sleek flush
    # recessed landing-gear bay door hatches directly onto the sloped belly plane.
    mw = hull_obj.matrix_world
    mwi = mw.inverted()
    mat_names = [m.name if m else "" for m in hull_obj.data.materials]
    idx_hull = mat_names.index("AcclamatorHullPBR") if "AcclamatorHullPBR" in mat_names else 0
    idx_recess = mat_names.index("AcclamatorDarkRecess") if "AcclamatorDarkRecess" in mat_names else 0
    idx_gun = mat_names.index("AcclamatorTrenchGunmetal") if "AcclamatorTrenchGunmetal" in mat_names else idx_hull

    def ray_belly(x, y):
        orig_l = mwi @ Vector((x, y, -20.0))
        dir_l = (mwi.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        hit, loc, norm, fidx = hull_obj.ray_cast(orig_l, dir_l)
        if not hit:
            return None, None
        wloc = mw @ loc
        wnorm = (mw.to_3x3().inverted().transposed() @ norm).normalized()
        if wnorm.z > 0.0:
            wnorm = -wnorm
        return wloc, wnorm

    # Verify watertightness across a 5x5 grid inside each of the 4 leg bays
    missing_hits = 0
    bay_planes = []
    for lz in LEG_ZONES:
        bx0, bx1 = lz["bay_x"]
        by0, by1 = lz["bay_y"]
        pts = []
        norms = []
        for ix in range(5):
            for iy in range(5):
                rx = bx0 + (bx1 - bx0) * ix / 4.0
                ry = by0 + (by1 - by0) * iy / 4.0
                p, n = ray_belly(rx, ry)
                if p is None:
                    missing_hits += 1
                else:
                    pts.append(p)
                    norms.append(n)
        # Fit plane Z = a*x + b*y + c via least squares or corner rays
        p_c00, _ = ray_belly(bx0, by0)
        p_c10, _ = ray_belly(bx1, by0)
        p_c11, _ = ray_belly(bx1, by1)
        p_c01, _ = ray_belly(bx0, by1)
        avg_n = sum(norms, Vector((0, 0, 0))).normalized() if norms else Vector((0, 0, -1))
        bay_planes.append((lz, [p_c00, p_c10, p_c11, p_c01], avg_n))

    print("HULL_VENTRAL_RAYCAST_MISSING_HITS:", missing_hits)

    # If splitting left any open holes in the ventral hull, cleanly cap each
    # bay recess flush with the sloped belly plane. If the hull is already 100%
    # watertight (missing_hits == 0), preserve the pristine continuous ventral
    # hull armor panels untouched so there is zero z-fighting or step clipping!
    if missing_hits == 0:
        return 0

    bm = bmesh.new()
    bm.from_mesh(hull_obj.data)
    uv_layer = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")

    def add_sloped_bevel_plate(corners_w, n_down, h_in, h_out, inset_u, inset_v, mat_idx, uv_box=(0.12, 0.12, 0.24, 0.24)):
        # corners_w: [p00, p10, p11, p01] CCW when looking from above (+Z) or below (-Z)
        # Ensure consistent winding so outward normal aligns with n_down
        c00, c10, c11, c01 = corners_w
        def bilerp(u, v):
            a = c00.lerp(c10, u)
            b = c01.lerp(c11, u)
            return a.lerp(b, v)

        # Base ring (inset_u, inset_v) at offset h_in, top beveled ring (inset slightly more) at h_out
        e_in = 0.0
        e_top = 0.035
        b_pts = [
            bilerp(inset_u + e_in, inset_v + e_in) + n_down * h_in,
            bilerp(1.0 - inset_u - e_in, inset_v + e_in) + n_down * h_in,
            bilerp(1.0 - inset_u - e_in, 1.0 - inset_v - e_in) + n_down * h_in,
            bilerp(inset_u + e_in, 1.0 - inset_v - e_in) + n_down * h_in,
        ]
        t_pts = [
            bilerp(inset_u + e_top, inset_v + e_top) + n_down * h_out,
            bilerp(1.0 - inset_u - e_top, inset_v + e_top) + n_down * h_out,
            bilerp(1.0 - inset_u - e_top, 1.0 - inset_v - e_top) + n_down * h_out,
            bilerp(inset_u + e_top, 1.0 - inset_v - e_top) + n_down * h_out,
        ]
        # Convert to hull local space
        bv = [bm.verts.new(mwi @ p) for p in b_pts]
        tv = [bm.verts.new(mwi @ p) for p in t_pts]

        # Check face normal orientation of top quad (tv[0], tv[3], tv[2], tv[1]) vs n_down
        v01 = t_pts[3] - t_pts[0]
        v02 = t_pts[1] - t_pts[0]
        if v01.cross(v02).dot(n_down) < 0.0:
            bv = list(reversed(bv))
            tv = list(reversed(tv))

        u0, v0, u1, v1 = uv_box
        quad_uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]

        def mk_face(verts):
            f = bm.faces.new(verts)
            f.material_index = mat_idx
            f.smooth = False
            for lp, uv in zip(f.loops, quad_uvs):
                lp[uv_layer].uv = uv
            return f

        # Exposed bottom face (facing down along n_down)
        mk_face([tv[0], tv[3], tv[2], tv[1]])
        # 4 beveled side walls
        for i in range(4):
            j = (i + 1) % 4
            mk_face([bv[i], bv[j], tv[j], tv[i]])

    for lz, corners, n_down in bay_planes:
        if any(c is None for c in corners):
            continue
        # Outer dark recessed seam bezel (flush with hull, just 0.04 units proud)
        add_sloped_bevel_plate(corners, n_down, -0.04, 0.045, 0.0, 0.0, idx_recess, (0.05, 0.05, 0.15, 0.15))
        # Twin beveled hull-armor bay doors separated by a crisp center dark seam
        c00, c10, c11, c01 = corners
        # Left door half (u in [0.04, 0.485]) and Right door half (u in [0.515, 0.96])
        for ua, ub in [(0.04, 0.482), (0.518, 0.96)]:
            p00 = c00.lerp(c10, ua)
            p10 = c00.lerp(c10, ub)
            p11 = c01.lerp(c11, ub)
            p01 = c01.lerp(c11, ua)
            add_sloped_bevel_plate([p00, p10, p11, p01], n_down, 0.03, 0.10, 0.0, 0.04, idx_hull, (0.14, 0.18, 0.34, 0.42))
            # Mechanical hinge latches at fore/aft edges of each door
            for va, vb in [(0.16, 0.24), (0.76, 0.84)]:
                q00 = p00.lerp(p01, va)
                q10 = p10.lerp(p11, va)
                q11 = p10.lerp(p11, vb)
                q01 = p00.lerp(p01, vb)
                add_sloped_bevel_plate([q00, q10, q11, q01], n_down, 0.08, 0.135, 0.08, 0.0, idx_gun, (0.08, 0.08, 0.16, 0.16))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[-160:])
    bm.to_mesh(hull_obj.data)
    bm.free()
    hull_obj.data.update()
    return missing_hits


def process_acclamator():
    src_glb = ensure_backup()
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_glb)
    bpy.context.view_layer.update()

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not mesh_objs:
        raise RuntimeError("No mesh found in acclamator.glb")
    src_obj = mesh_objs[0]
    print("LOADED:", src_obj.name, "verts=", len(src_obj.data.vertices), "polys=", len(src_obj.data.polygons))

    gear_polys, matched_comps = classify_welded_gear_polygons(src_obj)
    print("MATCHED_GEAR_COMPONENTS:", len(matched_comps), "total_gear_polys=", len(gear_polys))
    for mc in matched_comps:
        print("  ", mc)

    if len(gear_polys) < 200:
        raise RuntimeError(f"Expected ~808 gear polys, got {len(gear_polys)}")

    # Duplicate mesh for LandingGear keeping ONLY gear_polys
    gear_mesh = src_obj.data.copy()
    gear_mesh.name = "LandingGear_Mesh"
    bm_g = bmesh.new()
    bm_g.from_mesh(gear_mesh)
    bm_g.faces.ensure_lookup_table()
    del_g = [f for i, f in enumerate(bm_g.faces) if i not in gear_polys]
    bmesh.ops.delete(bm_g, geom=del_g, context="FACES")
    loose_v = [v for v in bm_g.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm_g, geom=loose_v, context="VERTS")
    bm_g.to_mesh(gear_mesh)
    bm_g.free()
    gear_mesh.update()

    gear_obj = bpy.data.objects.new("LandingGear", gear_mesh)
    gear_obj.matrix_world = src_obj.matrix_world.copy()
    bpy.context.scene.collection.objects.link(gear_obj)
    strip_unused_materials(gear_obj)

    # Remove gear_polys from Acclamator_Assault_Ship
    bm_h = bmesh.new()
    bm_h.from_mesh(src_obj.data)
    bm_h.faces.ensure_lookup_table()
    del_h = [f for i, f in enumerate(bm_h.faces) if i in gear_polys]
    bmesh.ops.delete(bm_h, geom=del_h, context="FACES")
    loose_vh = [v for v in bm_h.verts if not v.link_faces]
    if loose_vh:
        bmesh.ops.delete(bm_h, geom=loose_vh, context="VERTS")
    bm_h.to_mesh(src_obj.data)
    bm_h.free()
    src_obj.data.update()

    # Verify ventral hull watertightness and add flush recessed gear-bay hatches
    missing = check_ventral_watertight_and_add_bay_hatches(src_obj)
    strip_unused_materials(src_obj)

    bpy.context.view_layer.update()

    def bbox_info(obj):
        mw = obj.matrix_world
        pts = [mw @ v.co for v in obj.data.vertices]
        return {
            "verts": len(pts),
            "polys": len(obj.data.polygons),
            "tris": sum(len(p.vertices) - 2 for p in obj.data.polygons),
            "min": [round(min(p[i] for p in pts), 4) for i in range(3)],
            "max": [round(max(p[i] for p in pts), 4) for i in range(3)],
            "mats": [m.name for m in obj.data.materials if m],
        }

    hull_info = bbox_info(src_obj)
    gear_info = bbox_info(gear_obj)
    print("CLEAN_HULL:", hull_info)
    print("LANDING_GEAR:", gear_info)

    # Export GLB preserving original image formats (AUTO keeps JPEG/PNG as imported)
    bpy.ops.export_scene.gltf(
        filepath=TARGET_GLB,
        export_format="GLB",
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_apply=False,
    )
    out_size = os.path.getsize(TARGET_GLB)
    print("EXPORTED_ACCLAMATOR:", TARGET_GLB, "bytes=", out_size)

    summary = {
        "target": TARGET_GLB,
        "bytes": out_size,
        "missing_ventral_hits": missing,
        "matched_components": len(matched_comps),
        "hull": hull_info,
        "landing_gear": gear_info,
    }
    with open(os.path.join(SCRATCH_DIR, "acclamator_split_report.json"), "w", encoding="ascii") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    process_acclamator()
