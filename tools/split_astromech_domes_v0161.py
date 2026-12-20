# Split and/or install rotating AstromechDome child nodes across starfighter GLBs.
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/split_astromech_domes_v0161.py

import os
import json
import math
import struct
import shutil
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\370528bb-de3f-4046-a246-c64a3e357fab\scratch"
BACKUP_DIR = os.path.join(SCRATCH_DIR, "glb_backups_v0161")
TEX_TMP_DIR = os.path.join(SCRATCH_DIR, "astro_tex_tmp")


def bl_to_gltf(v):
    # Blender Z-up (bx, by, bz) -> glTF Y-up (gx, gy, gz) = (bx, bz, -by)
    return Vector((v.x, v.z, -v.y))


def gltf_to_bl(gx, gy, gz):
    # glTF Y-up (gx, gy, gz) -> Blender Z-up (bx, by, bz) = (gx, -gz, gy)
    return Vector((gx, -gz, gy))


def ensure_backup(rel_path):
    src = os.path.join(REPO_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print("BACKUP_CREATED:", dst)
    return dst, src


def inspect_glb_image_mimes(glb_path):
    with open(glb_path, "rb") as f:
        data = f.read()
    jlen, _ = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20:20 + jlen].decode("utf-8"))
    mimes = [im.get("mimeType", "") for im in gltf.get("images", [])]
    return mimes


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export_glb(out_path, prefer_jpeg=False):
    kwargs = {
        "filepath": out_path,
        "export_format": "GLB",
        "export_materials": "EXPORT",
        "export_image_format": "JPEG" if prefer_jpeg else "AUTO",
        "export_yup": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_tangents": False,
        "export_apply": False,
    }
    if prefer_jpeg:
        kwargs["export_image_quality"] = 86
    bpy.ops.export_scene.gltf(**kwargs)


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


def separate_dome_polygons(src_obj, poly_pred, pivot_gltf, parent_to_src=True):
    mesh = src_obj.data
    mw = src_obj.matrix_world.copy()
    mats = [m.name if m else "" for m in mesh.materials]
    gverts = [bl_to_gltf(mw @ v.co) for v in mesh.vertices]

    dome_poly_indices = set()
    for pi, p in enumerate(mesh.polygons):
        mn = mats[p.material_index] if p.material_index < len(mats) else ""
        pts = [gverts[vi] for vi in p.vertices]
        ctr = sum(pts, Vector((0.0, 0.0, 0.0))) / float(len(pts))
        if poly_pred(mn, ctr, pts, p):
            dome_poly_indices.add(pi)

    if not dome_poly_indices:
        print("  ERROR: matched 0 dome polygons in", src_obj.name)
        return None

    # Create AstromechDome mesh by duplicating src_obj.data and keeping ONLY dome_poly_indices
    dome_mesh = mesh.copy()
    dome_mesh.name = "AstromechDome_Mesh"
    # Bake world transform into dome_mesh so AstromechDome has identity rotation/scale
    # (critical so Godot rotation.y spins cleanly around vertical world Y!)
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
    strip_unused_materials(dome_obj)

    # Remove dome polygons from src_obj in-place (preserving src_obj transform & siblings!)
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

    # Parent cleanly without changing world location or inheriting unwanted rotation
    if parent_to_src:
        dome_obj.parent = src_obj
        # Compute local coordinates relative to src_obj (all inspected hulls have rot=0, scl=1)
        inv_mw = mw.inverted()
        dome_obj.location = inv_mw @ origin_bl
        dome_obj.rotation_euler = (0.0, 0.0, 0.0)
        dome_obj.scale = (1.0, 1.0, 1.0)
    elif src_obj.parent is not None:
        dome_obj.parent = src_obj.parent
        dome_obj.location = src_obj.parent.matrix_world.inverted() @ origin_bl
    else:
        dome_obj.location = origin_bl

    return dome_obj


def bake_astromech_dome_texture(out_path, scheme="r4_obiwan", size=512):
    # Cylindrical-spherical dome UV map:
    # u in [0..1] = azimuth around dome (0.25 = front optic face!)
    # v_top in [0..1] = 0 at pole (crown), 1 at base skirt
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    h = size
    w = size
    u = (np.arange(w, dtype=np.float32) / float(w))[None, :]
    v = (np.arange(h, dtype=np.float32) / float(h))[:, None]
    u = np.broadcast_to(u, (h, w))
    v = np.broadcast_to(v, (h, w))

    if scheme == "r4_obiwan":
        base_col = np.array([0.46, 0.075, 0.070], dtype=np.float32)    # R4-P17 deep crimson dome
        panel_col = np.array([0.86, 0.85, 0.82], dtype=np.float32)     # crisp off-white panels
        trim_col = np.array([0.62, 0.65, 0.69], dtype=np.float32)      # brushed silver collar
        accent_col = np.array([0.16, 0.52, 0.82], dtype=np.float32)    # status light blue
    elif scheme == "r2_anakin":
        base_col = np.array([0.74, 0.77, 0.81], dtype=np.float32)      # R2-D2 brushed silver dome
        panel_col = np.array([0.11, 0.25, 0.62], dtype=np.float32)     # cobalt blue panels
        trim_col = np.array([0.55, 0.58, 0.63], dtype=np.float32)      # metallic skirt ring
        accent_col = np.array([0.88, 0.14, 0.12], dtype=np.float32)    # red radar eye LED
    elif scheme == "r7_ahsoka":
        base_col = np.array([0.92, 0.92, 0.89], dtype=np.float32)      # R7-A7 crisp white dome
        panel_col = np.array([0.46, 0.74, 0.14], dtype=np.float32)     # bright lime-green curved panels
        trim_col = np.array([0.36, 0.39, 0.42], dtype=np.float32)      # gunmetal trim
        accent_col = np.array([0.14, 0.16, 0.18], dtype=np.float32)    # dark charcoal optic housing
    else:
        # Republic ARC-170 astromech: white dome with Republic crimson panels
        base_col = np.array([0.86, 0.85, 0.82], dtype=np.float32)
        panel_col = np.array([0.52, 0.09, 0.085], dtype=np.float32)
        trim_col = np.array([0.48, 0.51, 0.55], dtype=np.float32)
        accent_col = np.array([0.18, 0.58, 0.92], dtype=np.float32)

    img = np.zeros((h, w, 4), dtype=np.float32)
    img[:, :, :3] = base_col[None, None, :]
    img[:, :, 3] = 1.0
    rgb = img[:, :, :3]

    # Subtle brushed metal micro-variation
    grain = (np.sin(u * 190.0 + v * 37.0) * 0.012 + np.cos(v * 240.0) * 0.008)[:, :, None]
    rgb += grain

    # Crown ring & pie-slice panels near top (v in 0.00..0.24)
    crown_ring = (v >= 0.06) & (v <= 0.19)
    pie_gap = np.abs(((u * 8.0) % 1.0) - 0.5) < 0.36
    rgb[crown_ring & pie_gap] = panel_col
    # Top cap disc
    rgb[v < 0.048] = panel_col if scheme == "r7_ahsoka" else trim_col

    if scheme == "r7_ahsoka":
        # R7-A7 iconic LEGO/CW curved lime-green geometric panels:
        # Broad lime crown band + angled chevron panels + side trapezoid blocks
        crown_band = (v >= 0.05) & (v <= 0.24)
        wedge_cut = np.abs(((u * 6.0 + 0.25) % 1.0) - 0.5) < 0.38
        rgb[crown_band & wedge_cut] = panel_col

        # Lower equatorial lime chevron blocks (alternating clean white gaps)
        lower_band = (v >= 0.34) & (v <= 0.62)
        # Tapered trapezoidal panels around the dome
        phase = (u * 8.0) % 1.0
        half_w = 0.26 + 0.12 * np.clip((v - 0.34) / 0.28, 0.0, 1.0)
        trap_panel = lower_band & (np.abs(phase - 0.5) < half_w)
        rgb[trap_panel] = panel_col

        # Lower dark charcoal mechanical trim band
        rgb[(v >= 0.68) & (v <= 0.77)] = trim_col * 0.85
        # Lime accent stripe at bottom skirt
        rgb[(v >= 0.78) & (v <= 0.84)] = panel_col * 0.92
    else:
        # Classic R2/R4 upper trapezoidal panels (v in 0.24..0.44)
        upper_band = (v >= 0.24) & (v <= 0.44)
        up_blocks = upper_band & (np.abs(((u * 10.0) % 1.0) - 0.5) < 0.34)
        rgb[up_blocks] = panel_col

        # Classic lower skirt stripe band (v in 0.56..0.72)
        mid_band = (v >= 0.55) & (v <= 0.71)
        mid_blocks = mid_band & (np.abs(((u * 12.0 + 0.25) % 1.0) - 0.5) < 0.38)
        rgb[mid_blocks] = panel_col

        # Lower silver/metallic collar band (v in 0.74..0.85)
        rgb[(v >= 0.74) & (v <= 0.85)] = trim_col

    # Recessed bottom skirt / socket collar inside (v > 0.85) -> dark gunmetal
    rgb[v > 0.85] = np.array([0.14, 0.16, 0.19], dtype=np.float32)

    # Front Primary Photoreceptor Housing at u=0.75 (-Y in Blender = +Z forward in glTF!)
    du_front = np.abs(((u - 0.75 + 0.5) % 1.0) - 0.5)
    eye_box = (du_front < 0.075) & (v >= 0.36) & (v <= 0.57)
    rgb[eye_box] = panel_col * 0.82 if scheme != "r7_ahsoka" else np.array([0.22, 0.24, 0.26], dtype=np.float32)
    # Glossy black optic lens center
    lens_r = np.sqrt((du_front / 0.042) ** 2 + ((v - 0.46) / 0.068) ** 2)
    rgb[lens_r < 1.0] = np.array([0.04, 0.05, 0.07], dtype=np.float32)
    # Subtle glass glint highlight inside lens
    glint_r = np.sqrt(((du_front - 0.012) / 0.014) ** 2 + ((v - 0.435) / 0.020) ** 2)
    rgb[glint_r < 1.0] = np.array([0.42, 0.52, 0.62], dtype=np.float32)

    # Secondary radar eye / red or blue status LED at u=0.85
    du_led = np.abs(((u - 0.85 + 0.5) % 1.0) - 0.5)
    led_ring = np.sqrt((du_led / 0.024) ** 2 + ((v - 0.61) / 0.036) ** 2)
    rgb[led_ring < 1.0] = np.array([0.12, 0.13, 0.15], dtype=np.float32)
    rgb[led_ring < 0.62] = accent_col

    # Front logic function display bar at u=0.64, v=0.58..0.64
    du_log = np.abs(((u - 0.64 + 0.5) % 1.0) - 0.5)
    log_box = (du_log < 0.038) & (v >= 0.57) & (v <= 0.65)
    rgb[log_box] = np.array([0.10, 0.12, 0.15], dtype=np.float32)
    log_led = (du_log < 0.028) & (v >= 0.59) & (v <= 0.63) & (((u * 120.0).astype(np.int32) % 2) == 0)
    rgb[log_led] = np.array([0.30, 0.72, 1.0], dtype=np.float32)

    # Crisp dark panel seam grooves
    for sv in [0.052, 0.215, 0.515, 0.735, 0.855]:
        seam = np.abs(v - sv) < 0.0045
        rgb[seam] *= 0.32
    v_seam = (v > 0.22) & (v < 0.73) & (np.abs(((u * 8.0) % 1.0) - 0.5) > 0.488)
    rgb[v_seam] *= 0.42

    # Save top-down -> Blender bottom-up
    flipped = np.clip(img[::-1, :, :], 0.0, 1.0).astype(np.float32)
    bimg = bpy.data.images.new(os.path.basename(out_path), width=w, height=h, alpha=True)
    bimg.pixels.foreach_set(flipped.ravel())
    bimg.filepath_raw = out_path
    bimg.file_format = "PNG" if out_path.lower().endswith(".png") else "JPEG"
    if bimg.file_format == "JPEG":
        bpy.context.scene.render.image_settings.quality = 92
    bimg.save()
    bpy.data.images.remove(bimg)
    return out_path


def build_sculpted_astromech_dome(name, radius, skirt_depth, mat_name, tex_path):
    # Film-reference 28-segment beveled AstromechDome with:
    # - Recessed cylindrical base skirt (sits cleanly inside droid socket with zero gap)
    # - Stepped beveled metallic collar ring
    # - 28-segment smooth hemisphere dome with beveled top crown plate
    # - Beveled trapezoidal primary photoreceptor housing + recessed lens ring
    # - Beveled radar eye bezel + 2 angled holoprojector barrels
    bm = bmesh.new()
    segs = 28

    # Profile points (r, z_bl) from bottom of socket skirt up to crown pole
    profile = [
        (radius * 0.96, -skirt_depth),
        (radius * 0.99, -skirt_depth * 0.15),
        (radius * 1.02, 0.00),
        (radius * 1.02, radius * 0.09),
        (radius * 0.985, radius * 0.13),
        (radius * 0.995, radius * 0.16),
    ]
    # Hemisphere rings (12 latitude rings from 8 deg to 82 deg)
    for k in range(1, 13):
        ang = math.radians(8.0 + (74.0 * k / 12.0))
        rr = radius * 0.995 * math.cos(ang)
        zz = radius * 0.15 + radius * 0.96 * math.sin(ang)
        profile.append((rr, zz))
    # Beveled top crown plate rim
    crown_z = radius * 0.15 + radius * 0.96 * math.sin(math.radians(84.5))
    profile.append((radius * 0.18, crown_z + radius * 0.018))
    profile.append((radius * 0.15, crown_z + radius * 0.022))

    rings = []
    for (rr, zz) in profile:
        ring = []
        for i in range(segs):
            th = (2.0 * math.pi * i) / float(segs)
            v = bm.verts.new((rr * math.cos(th), rr * math.sin(th), zz))
            ring.append(v)
        rings.append(ring)

    # Connect rings with quads
    for r_i in range(len(rings) - 1):
        r0 = rings[r_i]
        r1 = rings[r_i + 1]
        for i in range(segs):
            i2 = (i + 1) % segs
            bm.faces.new((r0[i], r0[i2], r1[i2], r1[i]))

    # Cap crown pole & bottom skirt
    top_pole = bm.verts.new((0.0, 0.0, crown_z + radius * 0.025))
    top_r = rings[-1]
    for i in range(segs):
        i2 = (i + 1) % segs
        bm.faces.new((top_r[i], top_r[i2], top_pole))

    bot_pole = bm.verts.new((0.0, 0.0, -skirt_depth))
    bot_r = rings[0]
    for i in range(segs):
        i2 = (i + 1) % segs
        bm.faces.new((bot_r[i2], bot_r[i], bot_pole))

    # Add sculpted beveled primary photoreceptor bezel facing -Y in Blender (+Z forward in glTF, u=0.75!)
    eye_center = Vector((0.0, -radius * 0.84, radius * 0.56))
    eye_mat = Matrix.Translation(eye_center) @ Matrix.Rotation(math.radians(24.0), 4, "X")
    # Outer trapezoidal bezel box (beveled)
    bmesh.ops.create_cube(bm, size=1.0, matrix=eye_mat @ Matrix.Diagonal((radius * 0.34, radius * 0.14, radius * 0.28, 1.0)))
    # Recessed cylindrical lens housing protruding slightly from front of bezel
    lens_mat = Matrix.Translation(eye_center + Vector((0.0, -radius * 0.08, radius * 0.01))) @ Matrix.Rotation(math.radians(-66.0), 4, "X")
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=24,
        radius1=radius * 0.105,
        radius2=radius * 0.082,
        depth=radius * 0.08,
        matrix=lens_mat,
    )

    # Add secondary radar eye bezel at u~0.85 (36 deg right of forward -Y)
    rad_ang = math.radians(-54.0)
    rad_dir = Vector((math.cos(rad_ang), math.sin(rad_ang), 0.32)).normalized()
    rad_pos = Vector((rad_dir.x * radius * 0.94, rad_dir.y * radius * 0.94, radius * 0.15 + rad_dir.z * radius * 0.92))
    rad_q = rad_dir.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=24,
        radius1=radius * 0.075,
        radius2=radius * 0.062,
        depth=radius * 0.07,
        matrix=Matrix.Translation(rad_pos) @ rad_q,
    )

    # Add 2 crisp beveled holoprojector turrets (upper-front and upper-rear)
    for hp_ang_deg, hp_el in [(-112.0, 0.72), (72.0, 0.68)]:
        ha = math.radians(hp_ang_deg)
        hdir = Vector((math.cos(ha) * math.cos(hp_el), math.sin(ha) * math.cos(hp_el), math.sin(hp_el))).normalized()
        hpos = Vector((hdir.x * radius * 0.96, hdir.y * radius * 0.96, radius * 0.15 + hdir.z * radius * 0.94))
        hq = hdir.to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=24,
            radius1=radius * 0.072,
            radius2=radius * 0.056,
            depth=radius * 0.095,
            matrix=Matrix.Translation(hpos) @ hq,
        )

    # Assign spherical/cylindrical UVs with seam-wrap unwrap (zero vertical wrap streak!)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    max_z = crown_z + radius * 0.025
    for f in bm.faces:
        f.smooth = True
        loop_uvs = []
        for loop in f.loops:
            co = loop.vert.co
            az = math.atan2(co.y, co.x)
            u_val = (az / (2.0 * math.pi)) % 1.0
            if co.z >= radius * 0.15:
                el = max(0.0, min(1.0, (co.z - radius * 0.15) / max(1e-4, (max_z - radius * 0.15))))
                v_top = (1.0 - math.asin(el) / (0.5 * math.pi)) * 0.72
            else:
                t = max(0.0, min(1.0, (radius * 0.15 - co.z) / max(1e-4, (radius * 0.15 + skirt_depth))))
                v_top = 0.72 + t * 0.26
            loop_uvs.append([u_val, 1.0 - v_top])
        # Fix seam wrap across u=0 / u=1 boundary per face!
        us_f = [uv[0] for uv in loop_uvs]
        if us_f and (max(us_f) - min(us_f) > 0.5):
            for uv in loop_uvs:
                if uv[0] < 0.5:
                    uv[0] += 1.0
        for loop, uv in zip(f.loops, loop_uvs):
            loop[uv_layer].uv = (uv[0], uv[1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    # Build PBR material with packed texture
    mat = bpy.data.materials.new(mat_name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Metallic"].default_value = 0.38
        bsdf.inputs["Roughness"].default_value = 0.42
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(tex_path, check_existing=False)
        img.pack()
        tex_node.image = img
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    mesh.materials.append(mat)

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def process_split_existing(rel_path, hull_name, poly_pred, pivot_gltf, summary_rows):
    src_bak, dst = ensure_backup(rel_path)
    orig_size = os.path.getsize(src_bak)
    mimes = inspect_glb_image_mimes(src_bak)
    mostly_jpeg = (len(mimes) > 0) and (sum("jpeg" in m for m in mimes) >= sum("png" in m for m in mimes))

    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    hull = bpy.data.objects.get(hull_name)
    if hull is None:
        print("FAIL_NO_HULL:", rel_path, hull_name)
        return

    dome = separate_dome_polygons(hull, poly_pred, pivot_gltf, parent_to_src=True)
    if dome is None:
        return

    export_glb(dst, prefer_jpeg=mostly_jpeg)
    new_size = os.path.getsize(dst)
    summary_rows.append({
        "glb": rel_path,
        "mode": "split_existing",
        "verts": len(dome.data.vertices),
        "polys": len(dome.data.polygons),
        "pivot_gltf": tuple(round(c, 4) for c in pivot_gltf),
        "orig_bytes": orig_size,
        "new_bytes": new_size,
    })
    print(f"OK [{rel_path}] split_existing verts={len(dome.data.vertices)} polys={len(dome.data.polygons)} pivot={pivot_gltf} size {orig_size}->{new_size}")


def process_install_sculpted(rel_path, hull_name, pivot_gltf, radius, skirt_depth, scheme, mat_name, recess_hull_r=0.0, recess_y=0.0, add_collar=False, summary_rows=None):
    src_bak, dst = ensure_backup(rel_path)
    orig_size = os.path.getsize(src_bak)
    mimes = inspect_glb_image_mimes(src_bak)
    mostly_jpeg = (len(mimes) > 0) and (sum("jpeg" in m for m in mimes) >= sum("png" in m for m in mimes))

    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_bak)
    hull = bpy.data.objects.get(hull_name)
    if hull is None:
        print("FAIL_NO_HULL:", rel_path, hull_name)
        return

    # Optional: gently recess pre-existing blobby Tripo dome bump into a clean pocket before seating sculpted dome
    if recess_hull_r > 0.0:
        mw = hull.matrix_world
        inv_mw = mw.inverted()
        for v in hull.data.vertices:
            gv = bl_to_gltf(mw @ v.co)
            d = math.hypot(gv.x - pivot_gltf[0], gv.z - pivot_gltf[2])
            if d < recess_hull_r and gv.y > recess_y:
                t = max(0.0, min(1.0, (recess_hull_r - d) / (recess_hull_r * 0.35)))
                new_y = gv.y * (1.0 - t) + recess_y * t
                v.co = inv_mw @ gltf_to_bl(gv.x, new_y, gv.z)
        hull.data.update()

    tex_p = os.path.join(TEX_TMP_DIR, f"astro_{scheme}.jpg")
    bake_astromech_dome_texture(tex_p, scheme=scheme, size=512)
    dome = build_sculpted_astromech_dome("AstromechDome", radius=radius, skirt_depth=skirt_depth, mat_name=mat_name, tex_path=tex_p)

    origin_bl = gltf_to_bl(pivot_gltf[0], pivot_gltf[1], pivot_gltf[2])
    dome.parent = hull
    dome.location = hull.matrix_world.inverted() @ origin_bl
    dome.rotation_euler = (0.0, 0.0, 0.0)
    dome.scale = (1.0, 1.0, 1.0)

    # Optional fixed beveled dark mechanical socket collar bezel on hull
    if add_collar:
        bm_c = bmesh.new()
        segs_c = 28
        c_prof = [
            (radius * 1.20, -0.05),
            (radius * 1.18, 0.025),
            (radius * 1.12, 0.060),
            (radius * 1.04, 0.062),
            (radius * 1.02, 0.010),
        ]
        c_rings = []
        for rr, zz in c_prof:
            ring = []
            for i in range(segs_c):
                th = (2.0 * math.pi * i) / float(segs_c)
                ring.append(bm_c.verts.new((rr * math.cos(th), rr * math.sin(th), zz)))
            c_rings.append(ring)
        for ri in range(len(c_rings) - 1):
            r0, r1 = c_rings[ri], c_rings[ri + 1]
            for i in range(segs_c):
                i2 = (i + 1) % segs_c
                bm_c.faces.new((r0[i], r0[i2], r1[i2], r1[i]))
        for f in bm_c.faces:
            f.smooth = True
        bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
        c_mesh = bpy.data.meshes.new("AstromechSocket_Mesh")
        bm_c.to_mesh(c_mesh)
        bm_c.free()
        c_mat = bpy.data.materials.new("AstromechSocket_Dark")
        bsdf = c_mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.14, 0.15, 0.18, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.65
            bsdf.inputs["Roughness"].default_value = 0.45
        c_mesh.materials.append(c_mat)
        c_obj = bpy.data.objects.new("AstromechSocket", c_mesh)
        bpy.context.scene.collection.objects.link(c_obj)
        c_obj.parent = hull
        c_obj.location = hull.matrix_world.inverted() @ origin_bl

    export_glb(dst, prefer_jpeg=mostly_jpeg)
    new_size = os.path.getsize(dst)
    if summary_rows is not None:
        summary_rows.append({
            "glb": rel_path,
            "mode": f"sculpted_{scheme}",
            "verts": len(dome.data.vertices),
            "polys": len(dome.data.polygons),
            "pivot_gltf": tuple(round(c, 4) for c in pivot_gltf),
            "orig_bytes": orig_size,
            "new_bytes": new_size,
        })
    print(f"OK [{rel_path}] sculpted_{scheme} verts={len(dome.data.vertices)} polys={len(dome.data.polygons)} pivot={pivot_gltf} size {orig_size}->{new_size}")


def main():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(TEX_TMP_DIR, exist_ok=True)
    summary = []

    # 1. X-Wing (T-65B / T-70 Black One)
    process_split_existing(
        "assets/fotg/x-wing.glb",
        "hull",
        lambda mn, c, pts, p: mn == "r2red" and c.y >= 0.976 and math.hypot(c.x - 0.003, c.z - (-1.948)) <= 0.34,
        (0.003, 0.977, -1.948),
        summary,
    )

    # 2. XJ3 X-Wing
    process_split_existing(
        "assets/og/xj_wing.glb",
        "hull",
        lambda mn, c, pts, p: mn == "r2red" and c.y >= 0.976 and math.hypot(c.x - 0.003, c.z - (-1.948)) <= 0.34,
        (0.003, 0.977, -1.948),
        summary,
    )

    # 3. Y-Wing (BTL-A4)
    process_split_existing(
        "assets/fotg/y-wing.glb",
        "hull",
        lambda mn, c, pts, p: mn == "r2red" and c.y >= 0.359 and math.hypot(c.x - 0.003, c.z - 1.423) <= 0.28,
        (0.003, 0.360, 1.423),
        summary,
    )

    # 4. Naboo N-1 Starfighter
    process_split_existing(
        "assets/fotg/n-1.glb",
        "hull",
        lambda mn, c, pts, p: mn == "r2red" and c.y >= 0.444 and math.hypot(c.x - 0.000, c.z - 0.554) <= 0.26,
        (0.000, 0.444, 0.554),
        summary,
    )

    # 5. Alpha-3 V-Wing (keep WingUpper/Lower pivots 100% untouched!)
    process_split_existing(
        "assets/fotg/v-wing.glb",
        "hull.001",
        lambda mn, c, pts, p: mn == "r2red" and c.y >= 1.309 and math.hypot(c.x - 0.003, c.z - (-1.931)) <= 0.25,
        (0.003, 1.309, -1.931),
        summary,
    )

    # 6. Delta-7 Aethersprite (port-wing R4 dome + glowing indicators)
    delta7_mats = {
        "Astromech_VW", "R2D2_eye", "BlueGlow", "BlueGlow_trans",
        "R2_glow", "R2_glow_green", "RedGlow", "WhiteGlow",
    }
    process_split_existing(
        "assets/fotg/delta7.glb",
        "hull",
        lambda mn, c, pts, p: mn in delta7_mats,
        (0.759, 0.245, -0.596),
        summary,
    )

    # 7. BTL-B Republic Y-Wing (dome sphere only, keeping white socket collar fixed on hull)
    process_split_existing(
        "assets/og/btlb_ywing.glb",
        "Hull",
        lambda mn, c, pts, p: mn in ("BTLB_R2Crimson", "BTLB_R2White") and math.hypot(c.x - 0.0, c.z - 0.580) <= 0.345,
        (0.000, 0.250, 0.580),
        summary,
    )

    # 8. Eta-2 Obi-Wan (also used by Ahsoka, Mustafar, Utapau!)
    # Sculpted 28-segment beveled R4-P17 dome seated neatly in the empty port wing socket!
    # Material named 'R2_Dome' so ShipCatalog skips overwriting it with hull livery!
    process_install_sculpted(
        "assets/fotg/eta2_obiwan.glb",
        "hull",
        pivot_gltf=(1.0544, 0.172, -0.0646),
        radius=0.335,
        skirt_depth=0.25,
        scheme="r4_obiwan",
        mat_name="R2_Dome",
        summary_rows=summary,
    )

    # 9. Eta-2 Anakin (also used by Mace Windu!)
    # Sculpted 28-segment beveled R2-D2 dome seated in the identical port wing socket!
    process_install_sculpted(
        "assets/fotg/eta2_anakin.glb",
        "hull",
        pivot_gltf=(1.0544, 0.172, -0.0646),
        radius=0.335,
        skirt_depth=0.25,
        scheme="r2_anakin",
        mat_name="R2_Dome",
        summary_rows=summary,
    )

    # 10. Delta-7B Aethersprite (recess Tripo dome bump & seat crisp 28-segment R2-D2 dome + beveled socket collar)
    process_install_sculpted(
        "assets/fotg/delta7b.glb",
        "hull",
        pivot_gltf=(0.000, 0.195, -1.665),
        radius=0.248,
        skirt_depth=0.14,
        scheme="r2_anakin",
        mat_name="R2_Dome",
        recess_hull_r=0.32,
        recess_y=0.13,
        add_collar=True,
        summary_rows=summary,
    )

    # 11. ARC-170 Starfighter (seat crisp 28-segment Republic astromech dome on dorsal spine behind gunner canopy)
    process_install_sculpted(
        "assets/fotg/arc170.glb",
        "hull",
        pivot_gltf=(0.000, 1.390, -3.200),
        radius=0.310,
        skirt_depth=0.14,
        scheme="arc170_republic",
        mat_name="R2_Dome",
        add_collar=True,
        summary_rows=summary,
    )

    # Note: assets/fotg/e-wing.glb carries its R7 droid enclosed beneath its dorsal cannon fairing (no exposed dome).

    print("\n=== ASTROMECH DOME SPLIT SUMMARY ===")
    for row in summary:
        d_kb = (row["new_bytes"] - row["orig_bytes"]) / 1024.0
        print(
            f"  {row['glb']:28s} | {row['mode']:22s} | verts={row['verts']:5d} | "
            f"pivot={row['pivot_gltf']} | {row['orig_bytes']//1024:5d}KB -> {row['new_bytes']//1024:5d}KB ({d_kb:+.1f}KB)"
        )
    print("ASTROMECH_SPLIT_ALL_DONE")


if __name__ == "__main__":
    main()
