#!/usr/bin/env python3
"""
Shared Film-Reference AAA Starfighter Builder & 2K PBR Baking Library for Omega Squadrons.
Requires Blender 5.3+ (bundled numpy, PIL/Pillow). Strictly 7-bit ASCII.

Coordinate Convention (matches Godot ShipCatalog with rot_y = 180.0):
  - Blender world space: -Y = Nose (Forward), +Y = Stern (Aft), +Z = Up, -Z = Down,
                         +X = Port (Pilot Left), -X = Starboard (Pilot Right).
  - After GLTF export (Y-up) + ShipCatalog rot_y=180.0 normalization:
        Godot X = -Blender_X / max_dim  (+X = Starboard, -X = Port)
        Godot Y =  Blender_Z / max_dim  (+Y = Up)
        Godot Z =  Blender_Y / max_dim  (-Z = Forward, +Z = Aft)
"""

import json
import math
import os
import tempfile

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


# ===========================================================================
# 1. Scene Setup & High-Precision Mesh Construction Primitives (Beveled, >=24 seg)
# ===========================================================================

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth_weighted(mesh, angle_deg=36.0):
    """Smooth-shade all faces and split edges sharper than angle_deg cleanly for GLTF."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    cos_thr = math.cos(math.radians(angle_deg))
    sharp_edges = []
    for e in bm.edges:
        if len(e.link_faces) == 2:
            d = e.link_faces[0].normal.dot(e.link_faces[1].normal)
            if d < cos_thr:
                sharp_edges.append(e)
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def apply_box_uv(bm, scale=0.22):
    """Clean triplanar-style box UV projection on a bmesh so 2K PBR textures never stretch."""
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u + 0.5, v + 0.5)


def make_mesh_object(name, bm, mat=None, parent=None, uv_scale=0.18, smooth_deg=35.0, location=(0.0, 0.0, 0.0)):
    """Finalize bmesh with outward normals, box UVs, smooth/sharp shading, and optional parent."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv(bm, uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    set_smooth_weighted(me, smooth_deg)
    if mat is not None:
        me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(location)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_empty(name, parent=None, location=(0.0, 0.0, 0.0)):
    obj = bpy.data.objects.new(name, None)
    obj.location = Vector(location)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=0):
    """Loft a list of closed 3D point rings [(x,y,z), ...] with identical ring length."""
    vrings = []
    for ring in rings:
        vrings.append([bm.verts.new(Vector(p)) for p in ring])
    n = len(vrings[0])
    faces = []
    for i in range(len(vrings) - 1):
        r0 = vrings[i]
        r1 = vrings[i + 1]
        for j in range(n):
            jn = (j + 1) % n
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
                faces.append(f)
            except ValueError:
                pass
    if cap_start and len(vrings[0]) >= 3:
        try:
            f = bm.faces.new(tuple(reversed(vrings[0])))
            f.material_index = mat_idx
            faces.append(f)
        except ValueError:
            pass
    if cap_end and len(vrings[-1]) >= 3:
        try:
            f = bm.faces.new(tuple(vrings[-1]))
            f.material_index = mat_idx
            faces.append(f)
        except ValueError:
            pass
    return faces


def ellipse_ring(y_pos, cx, cz, rx, rz, segs=28, super_exp=1.0, flat_bottom=0.0):
    """Build a smooth rounded/chamfered cross-section ring in the XZ plane at given Y."""
    pts = []
    for i in range(segs):
        ang = (2.0 * math.pi * i) / segs
        ca = math.cos(ang)
        sa = math.sin(ang)
        if abs(super_exp - 1.0) > 1e-4:
            sx = math.copysign(abs(ca) ** super_exp, ca)
            sz = math.copysign(abs(sa) ** super_exp, sa)
        else:
            sx, sz = ca, sa
        if flat_bottom > 0.0 and sz < -flat_bottom:
            sz = -flat_bottom + (sz + flat_bottom) * 0.25
        pts.append((cx + sx * rx, y_pos, cz + sz * rz))
    return pts


def add_beveled_box(bm, center, size, bevel=0.04, segs=2, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    """Create a chamfered/beveled structural block (never a sharp primitive cube)."""
    sx, sy, sz = size
    m = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    edges = list({e for v in verts for e in v.link_edges})
    b_w = min(bevel, min(sx, sy, sz) * 0.34)
    if b_w > 1e-4:
        bmesh.ops.bevel(bm, geom=edges, offset=b_w, segments=segs, affect="EDGES", clamp_overlap=True)
    all_v = set()
    for e in edges:
        if e.is_valid:
            all_v.update(e.verts)
    # Transform newly created verts using bounding selection from a temp bmesh instead for safety
    # Wait: clean isolated temp bmesh avoids touching existing verts!
    return verts


def append_beveled_box(bm, center, size, bevel=0.04, segs=2, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    """Isolated beveled box appended cleanly into target bmesh without disturbing existing geom."""
    tmp = bmesh.new()
    sx, sy, sz = size
    bmesh.ops.create_cube(tmp, size=1.0)
    for v in tmp.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    b_w = min(bevel, min(sx, sy, sz) * 0.36)
    if b_w > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=b_w, segments=segs, affect="EDGES", clamp_overlap=True)
    m = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    _copy_bmesh_into(tmp, bm, mat_idx)
    tmp.free()


def append_cylinder(bm, p0, p1, r0, r1=None, segs=28, bevel=0.0, mat_idx=0, cap_ends=True):
    """Isolated high-segment cylinder/frustum between arbitrary 3D points p0 and p1."""
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    tmp = bmesh.new()
    bmesh.ops.create_cone(
        tmp,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=max(24, segs),
        radius1=r0,
        radius2=r1,
        depth=length,
    )
    if bevel > 1e-4 and cap_ends:
        cap_edges = [e for e in tmp.edges if len(e.link_faces) == 2 and abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.5]
        if cap_edges:
            bmesh.ops.bevel(tmp, geom=cap_edges, offset=min(bevel, min(r0, r1, length * 0.35) * 0.45), segments=2, affect="EDGES", clamp_overlap=True)
    mid = (v0 + v1) * 0.5
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
    m = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    _copy_bmesh_into(tmp, bm, mat_idx)
    tmp.free()


def append_sphere(bm, center, rx, ry=None, rz=None, segs=32, rings=18, rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    """Isolated smooth UV ellipsoid (>=28 segs)."""
    if ry is None:
        ry = rx
    if rz is None:
        rz = rx
    tmp = bmesh.new()
    bmesh.ops.create_uvsphere(tmp, u_segments=max(24, segs), v_segments=max(14, rings), radius=1.0)
    for v in tmp.verts:
        v.co.x *= rx
        v.co.y *= ry
        v.co.z *= rz
    m = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    _copy_bmesh_into(tmp, bm, mat_idx)
    tmp.free()


def append_prism_extrude(bm, poly_2d, z0, z1, bevel=0.025, segs=2, axis="Z", rot_euler=(0.0, 0.0, 0.0), offset=(0.0, 0.0, 0.0), mat_idx=0):
    """Extrude a 2D polygon cleanly along Z (or X/Y) with chamfered edges for armor wings/fins."""
    tmp = bmesh.new()
    n = len(poly_2d)
    if n < 3:
        tmp.free()
        return
    if axis == "Z":
        bot = [tmp.verts.new((p[0], p[1], z0)) for p in poly_2d]
        top = [tmp.verts.new((p[0], p[1], z1)) for p in poly_2d]
    elif axis == "X":
        bot = [tmp.verts.new((z0, p[0], p[1])) for p in poly_2d]
        top = [tmp.verts.new((z1, p[0], p[1])) for p in poly_2d]
    else:
        bot = [tmp.verts.new((p[0], z0, p[1])) for p in poly_2d]
        top = [tmp.verts.new((p[0], z1, p[1])) for p in poly_2d]
    try:
        tmp.faces.new(tuple(reversed(bot)))
    except ValueError:
        pass
    try:
        tmp.faces.new(tuple(top))
    except ValueError:
        pass
    for i in range(n):
        inext = (i + 1) % n
        try:
            tmp.faces.new((bot[i], bot[inext], top[inext], top[i]))
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel > 1e-4:
        b_w = min(bevel, abs(z1 - z0) * 0.34)
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=b_w, segments=segs, affect="EDGES", clamp_overlap=True)
    m = Matrix.Translation(Vector(offset)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    _copy_bmesh_into(tmp, bm, mat_idx)
    tmp.free()


def _copy_bmesh_into(src, dst, mat_idx=0):
    vmap = {}
    for v in src.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
        except ValueError:
            pass


# ===========================================================================
# 2. Reusable ILM Mechanical Assemblies (Engines, Cannons, Cockpit Tub, Gear)
# ===========================================================================

def add_turbine_nozzle(bm_mech, bm_glow, center, radius, length=0.75, dir_vec=(0.0, 1.0, 0.0), vane_count=12, mat_mech=0, mat_glow=0):
    """Multi-ringed Star Wars turbine thruster bell with beveled lip, cooling shroud, radial stator vanes, and recessed glow core."""
    c = Vector(center)
    d = Vector(dir_vec).normalized()
    # Outer armored shroud collar
    append_cylinder(bm_mech, c - d * (length * 0.45), c + d * (length * 0.15), radius * 1.18, radius * 1.10, segs=32, bevel=radius * 0.06, mat_idx=mat_mech)
    # Tapered outer exhaust nozzle bell (hollowed look via recessed inner wall)
    append_cylinder(bm_mech, c + d * (length * 0.10), c + d * (length * 0.50), radius * 1.08, radius * 0.96, segs=32, bevel=radius * 0.05, mat_idx=mat_mech)
    # Cooling fins around shroud
    up = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = d.cross(up).normalized()
    v = d.cross(u).normalized()
    for k in range(vane_count):
        ang = (2.0 * math.pi * k) / vane_count
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        p_in = c + d * (length * 0.20) + rad_dir * (radius * 0.34)
        p_out = c + d * (length * 0.38) + rad_dir * (radius * 0.94)
        append_cylinder(bm_mech, p_in, p_out, radius * 0.045, radius * 0.032, segs=12, mat_idx=mat_mech)
    # Central turbine cone hub
    append_cylinder(bm_mech, c + d * (length * 0.18), c + d * (length * 0.44), radius * 0.34, radius * 0.10, segs=24, mat_idx=mat_mech)
    # Recessed plasma emitter disc
    if bm_glow is not None:
        append_cylinder(bm_glow, c + d * (length * 0.34), c + d * (length * 0.43), radius * 0.80, radius * 0.76, segs=28, mat_idx=mat_glow)


def add_laser_cannon(bm, base_pos, length=2.4, radius=0.075, dir_vec=(0.0, -1.0, 0.0), mat_idx=0):
    """Film-accurate multi-stage Star Wars laser cannon: breach housing, ribbed cooling jacket, barrel, flash suppressor prong."""
    p0 = Vector(base_pos)
    d = Vector(dir_vec).normalized()
    # Armored breach mount
    append_cylinder(bm, p0, p0 + d * (length * 0.26), radius * 1.75, radius * 1.45, segs=24, bevel=radius * 0.12, mat_idx=mat_idx)
    # Perforated cooling jacket sleeve + 4 cooling rings
    append_cylinder(bm, p0 + d * (length * 0.24), p0 + d * (length * 0.58), radius * 1.28, radius * 1.18, segs=24, bevel=radius * 0.08, mat_idx=mat_idx)
    for k in range(4):
        tk = length * (0.29 + k * 0.08)
        append_cylinder(bm, p0 + d * tk, p0 + d * (tk + length * 0.025), radius * 1.46, radius * 1.46, segs=24, mat_idx=mat_idx)
    # Main tapered barrel
    append_cylinder(bm, p0 + d * (length * 0.56), p0 + d * (length * 0.90), radius * 0.82, radius * 0.66, segs=24, mat_idx=mat_idx)
    # Flared muzzle flash hider collar
    append_cylinder(bm, p0 + d * (length * 0.88), p0 + d * length, radius * 0.92, radius * 1.05, segs=24, bevel=radius * 0.06, mat_idx=mat_idx)
    return p0 + d * length


def add_cockpit_interior_and_canopy(bm_hull, bm_mech, bm_glass, bm_em, center, rx=0.68, ry=1.35, rz=0.58, style="fighter", mat_frame=0, mat_mech=0, mat_glass=0, mat_em=0):
    """
    Build a real recessed cockpit interior (pilot bucket seat, headrest, pilot helmet silhouette,
    glowing instrument dash) enclosed beneath a curved beveled EXT_CanopyGlass dome + metallic mullions.
    """
    cx, cy, cz = center
    # Dark interior cockpit tub floor & bulkhead
    append_beveled_box(bm_mech, (cx, cy + ry * 0.05, cz - rz * 0.22), (rx * 1.55, ry * 1.45, rz * 0.28), bevel=0.04, mat_idx=mat_mech)
    # Pilot bucket seat + angled backrest + headrest
    append_beveled_box(bm_mech, (cx, cy + ry * 0.24, cz + rz * 0.14), (rx * 0.68, ry * 0.20, rz * 0.68), bevel=0.05, rot_euler=(-0.22, 0.0, 0.0), mat_idx=mat_mech)
    # Pilot helmet & torso silhouette inside canopy
    append_sphere(bm_mech, (cx, cy + ry * 0.10, cz + rz * 0.34), rx * 0.26, rx * 0.28, rx * 0.28, segs=24, rings=14, mat_idx=mat_mech)
    # Forward slanted MFD instrument console + glowing screen strip
    append_beveled_box(bm_mech, (cx, cy - ry * 0.44, cz + rz * 0.02), (rx * 1.10, ry * 0.34, rz * 0.36), bevel=0.04, rot_euler=(0.32, 0.0, 0.0), mat_idx=mat_mech)
    if bm_em is not None:
        append_beveled_box(bm_em, (cx, cy - ry * 0.34, cz + rz * 0.14), (rx * 0.72, ry * 0.06, rz * 0.16), bevel=0.01, rot_euler=(0.35, 0.0, 0.0), mat_idx=mat_em)

    # Curved multi-station glazed canopy bubble (separate glass bmesh -> EXT_CanopyGlass material!)
    rings = []
    stations = [
        (-0.98, 0.22, 0.18, 0.02),
        (-0.70, 0.68, 0.62, 0.12),
        (-0.25, 0.96, 0.94, 0.18),
        (0.28, 0.94, 0.96, 0.18),
        (0.75, 0.72, 0.74, 0.12),
        (1.02, 0.30, 0.28, 0.02),
    ]
    segs = 24
    for fy, srx, srz, z_lift in stations:
        ring = []
        for k in range(segs):
            # Upper arch from -12 deg to +192 deg
            ang = math.radians(-12.0 + (204.0 * k) / (segs - 1))
            px = cx + math.cos(ang) * (rx * srx)
            pz = cz + z_lift * rz + math.sin(ang) * (rz * srz)
            ring.append((px, cy + fy * ry, pz))
        rings.append(ring)
    # Build open-bottom canopy shell quads
    vrings = [[bm_glass.verts.new(Vector(p)) for p in r] for r in rings]
    for i in range(len(vrings) - 1):
        for j in range(segs - 1):
            try:
                f = bm_glass.faces.new((vrings[i][j], vrings[i][j + 1], vrings[i + 1][j + 1], vrings[i + 1][j]))
                f.material_index = mat_glass
            except ValueError:
                pass
    # Structural canopy frame arches (bow hoop, center mullion, aft hoop)
    for fy_h, srx_h, srz_h, z_l in [(-0.62, 0.76, 0.72, 0.12), (0.04, 1.00, 0.99, 0.18), (0.64, 0.80, 0.82, 0.14)]:
        prev = None
        for k in range(13):
            ang = math.radians(-8.0 + (196.0 * k) / 12.0)
            pt = Vector((cx + math.cos(ang) * rx * srx_h, cy + fy_h * ry, cz + z_l * rz + math.sin(ang) * rz * srz_h))
            if prev is not None:
                append_cylinder(bm_hull, prev, pt, rx * 0.055, rx * 0.055, segs=16, mat_idx=mat_frame)
            prev = pt
    # Twin longitudinal windscreen mullions
    for sx in (-0.42, 0.42):
        p_a = Vector((cx + sx * rx * 0.65, cy - ry * 0.92, cz + rz * 0.20))
        p_b = Vector((cx + sx * rx * 0.86, cy - ry * 0.15, cz + rz * 0.86))
        p_c = Vector((cx + sx * rx * 0.76, cy + ry * 0.72, cz + rz * 0.72))
        append_cylinder(bm_hull, p_a, p_b, rx * 0.05, rx * 0.05, segs=16, mat_idx=mat_frame)
        append_cylinder(bm_hull, p_b, p_c, rx * 0.05, rx * 0.05, segs=16, mat_idx=mat_frame)


def build_articulated_landing_gear(parent_root, mat_hull, mat_mech, nose_pt, left_pt, right_pt, ground_z, pad_scale=1.0):
    """
    Create ShipCatalog-compatible 2-phase articulated LandingGear hierarchy:
      LandingGear -> GearStrutFront/Left/Right, GearDoorFront/Left/Right, GearWellFront/Left/Right
    So set_landing_gear_state(model_root, deploy_t) animates struts AND bay doors automatically!
    """
    lg_root = make_empty("LandingGear", parent=parent_root)
    specs = [
        ("Front", Vector(nose_pt)),
        ("Left", Vector(left_pt)),
        ("Right", Vector(right_pt)),
    ]
    for tag, top in specs:
        strut_len = max(0.45, top.z - ground_z)
        # 1. Recessed dark wheel well cavity
        bm_w = bmesh.new()
        append_beveled_box(bm_w, (top.x, top.y, top.z + 0.08 * pad_scale), (0.48 * pad_scale, 0.72 * pad_scale, 0.16 * pad_scale), bevel=0.02)
        make_mesh_object("GearWell" + tag, bm_w, mat=mat_mech, parent=lg_root)

        # 2. Hinged bay door (pivots along outer edge)
        door_x_off = 0.24 * pad_scale * (-1.0 if tag == "Right" else 1.0)
        door_piv = make_empty("GearDoor" + tag, parent=lg_root, location=(top.x + door_x_off, top.y, top.z))
        bm_d = bmesh.new()
        append_beveled_box(bm_d, (-door_x_off * 0.55, 0.0, -0.26 * pad_scale), (0.05 * pad_scale, 0.68 * pad_scale, 0.44 * pad_scale), bevel=0.015)
        make_mesh_object("GearDoorMesh" + tag, bm_d, mat=mat_hull, parent=door_piv)

        # 3. Telescoping hydraulic landing strut + scissor torque link + wide footpad
        strut_piv = make_empty("GearStrut" + tag, parent=lg_root, location=(top.x, top.y, top.z))
        bm_s = bmesh.new()
        # Upper hydraulic cylinder
        append_cylinder(bm_s, (0.0, 0.0, 0.0), (0.0, 0.0, -strut_len * 0.58), 0.10 * pad_scale, 0.088 * pad_scale, segs=24, bevel=0.015)
        # Chrome lower piston oleo
        append_cylinder(bm_s, (0.0, 0.0, -strut_len * 0.52), (0.0, 0.0, -strut_len + 0.10 * pad_scale), 0.068 * pad_scale, 0.062 * pad_scale, segs=24)
        # Angled diagonal drag brace
        append_cylinder(bm_s, (0.0, 0.28 * pad_scale, -0.06 * pad_scale), (0.0, 0.0, -strut_len * 0.58), 0.045 * pad_scale, 0.042 * pad_scale, segs=16)
        # Articulated wide trapezoid landing ski/footpad
        append_beveled_box(bm_s, (0.0, -0.05 * pad_scale, -strut_len + 0.06 * pad_scale), (0.46 * pad_scale, 0.78 * pad_scale, 0.12 * pad_scale), bevel=0.03)
        # Toe skid bars
        append_beveled_box(bm_s, (0.0, -0.34 * pad_scale, -strut_len + 0.09 * pad_scale), (0.36 * pad_scale, 0.22 * pad_scale, 0.08 * pad_scale), bevel=0.02, rot_euler=(0.24, 0.0, 0.0))
        make_mesh_object("GearStrutMesh" + tag, bm_s, mat=mat_mech, parent=strut_piv)
    return lg_root


# ===========================================================================
# 3. Vectorized 2K PBR ILM Texture Synthesizer (Albedo, Normal, ORM, Emissive)
# ===========================================================================

def _hash2(ix, iy, seed=0):
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + int(seed) * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n.astype(np.float32) / 4294967295.0


def tileable_noise(size, period, seed=0):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period
    iy = np.floor(gy).astype(np.int64) % period
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def fbm_tileable(size, base_period=6, octaves=5, seed=11, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * tileable_noise(size, p, seed + o * 37)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return out / max(tot, 1e-6)


def _height_to_normal(hmap, strength=2.6):
    # Clean central differences with wrap-around
    gx = (np.roll(hmap, -1, axis=1) - np.roll(hmap, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(hmap, -1, axis=0) - np.roll(hmap, 1, axis=0)) * 0.5 * strength
    nz = np.ones_like(gx)
    nx = -gx
    ny = -gy
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    r = np.clip((nx * inv_l * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((ny * inv_l * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((nz * inv_l * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    return np.stack([r, g, b], axis=-1)


def _save_and_pack_img(arr_rgb, name, colorspace="sRGB", fmt="JPEG", quality=92):
    tmp_dir = tempfile.gettempdir()
    ext = ".png" if fmt == "PNG" else ".jpg"
    fpath = os.path.join(tmp_dir, f"os_pbr_{name}{ext}")
    im = Image.fromarray(arr_rgb, mode="RGB")
    if fmt == "PNG":
        im.save(fpath, format="PNG", optimize=True)
    else:
        im.save(fpath, format="JPEG", quality=quality, subsampling=0)
    bimg = bpy.data.images.load(fpath, check_existing=False)
    bimg.name = name
    try:
        bimg.colorspace_settings.name = colorspace
    except Exception:
        pass
    bimg.pack()
    try:
        os.remove(fpath)
    except OSError:
        pass
    return bimg


def make_pbr_hull_material(
    name,
    base_rgb=(0.66, 0.68, 0.72),
    accent_rgb=None,
    metallic=0.22,
    roughness=0.48,
    weather=0.45,
    panel_scale=8,
    style="military",
    size=2048,
    seed=17,
    emissive_rgb=None,
    emissive_strength=0.0,
):
    """
    Synthesize packed 2K Albedo + Normal + ORM (AO/Roughness/Metallic) PBR material.
    Styles:
      - "military": ILM paneled hull armor with staggered seams, tone variation, chipped paint & oil streaks.
      - "tie_solar": High-precision TIE photovoltaic solar-collector hex/ribbed matrix + brushed titanium bezel.
      - "gunmetal": Dark machined titanium/steel greebles, engines, landing gear & cannons.
      - "chrome": Mirror-smooth Nubian royal silver chrome with whisper-fine panel seams.
      - "organic": Yuuzhan Vong porous Yorik Coral bone/chitin with recessed pores & bioluminescent plasma veins.
      - "umbaran": Dark obsidian-slate armor with glowing cyan energy circuit conduits.
    """
    fbm_lo = fbm_tileable(size, base_period=4, octaves=4, seed=seed)
    fbm_hi = fbm_tileable(size, base_period=16, octaves=4, seed=seed + 71)
    # Staggered military armor panel grid
    u = np.linspace(0.0, float(panel_scale), size, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, float(panel_scale), size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(v, u, indexing="ij")
    row = np.floor(vv).astype(np.int64)
    uu_s = uu + (row % 2) * 0.5
    col = np.floor(uu_s).astype(np.int64)
    fu = uu_s - np.floor(uu_s)
    fv = vv - np.floor(vv)
    cell_rnd = _hash2(col % panel_scale, row % panel_scale, seed + 13)

    # Crisp antialiased panel seam groove (2-3 px wide at 2K so it never sparkles!)
    seam_w = 0.016
    du = np.minimum(fu, 1.0 - fu)
    dv = np.minimum(fv, 1.0 - fv)
    d_edge = np.minimum(du, dv)
    seam = np.clip(1.0 - d_edge / seam_w, 0.0, 1.0)
    seam = seam * seam * (3.0 - 2.0 * seam)
    # Secondary sub-panel division on 45% of plates
    sub_mask = (cell_rnd > 0.55).astype(np.float32)
    d_sub = np.abs(fu - 0.5)
    sub_seam = np.clip(1.0 - d_sub / (seam_w * 0.8), 0.0, 1.0) * sub_mask
    grooves = np.maximum(seam, sub_seam * 0.85)

    # Directional airflow weathering streaks along V
    streaks = tileable_noise(size, 24, seed + 109) * 0.5 + tileable_noise(size, 48, seed + 151) * 0.5
    streaks = np.clip((streaks - 0.48) * 2.2, 0.0, 1.0) * weather

    em_arr = None
    if style == "tie_solar":
        # Classic Star Wars ribbed vertical photovoltaic strips + crisp cross-bars
        rib_u = np.abs(np.sin(uu * math.pi * 8.0))
        rib_v = np.abs(np.sin(vv * math.pi * 2.0))
        cell_grid = np.clip(1.0 - np.minimum(rib_u, rib_v * 1.6) * 4.2, 0.0, 1.0)
        hmap = 0.55 - cell_grid * 0.30 + (fbm_hi - 0.5) * 0.04
        bcol = np.array(base_rgb, dtype=np.float32)
        alb = np.ones((size, size, 3), dtype=np.float32) * bcol[None, None, :]
        alb *= (0.84 + 0.24 * (1.0 - cell_grid))[..., None]
        alb *= (0.94 + 0.12 * fbm_lo)[..., None]
        ao = np.clip(1.0 - cell_grid * 0.45, 0.35, 1.0)
        rgh = np.clip(roughness + cell_grid * 0.22 + (fbm_lo - 0.5) * 0.08, 0.22, 0.85)
        mtl = np.clip(metallic + cell_grid * 0.35, 0.05, 0.85)
        nrm_strength = 3.2
    elif style == "organic":
        # Porous Yuuzhan Vong Yorik Coral: multi-scale cellular pits + stony ridges + molten veins
        c1 = fbm_tileable(size, base_period=10, octaves=5, seed=seed + 201)
        c2 = tileable_noise(size, 32, seed + 257)
        pores = np.clip((0.38 - c2) * 3.8, 0.0, 1.0)
        veins = np.clip(1.0 - np.abs(c1 - 0.50) * 26.0, 0.0, 1.0)
        hmap = c1 * 0.70 - pores * 0.38 + veins * 0.14
        bcol = np.array(base_rgb, dtype=np.float32)
        dark_col = bcol * np.array([0.46, 0.40, 0.35], dtype=np.float32)
        alb = dark_col[None, None, :] + (bcol - dark_col)[None, None, :] * np.clip(c1 * 1.25 - pores * 0.45, 0.0, 1.0)[..., None]
        if accent_rgb is not None:
            acol = np.array(accent_rgb, dtype=np.float32)
            alb = alb * (1.0 - veins[..., None] * 0.65) + acol[None, None, :] * (veins[..., None] * 0.65)
        ao = np.clip(1.0 - pores * 0.60 - (1.0 - c1) * 0.25, 0.25, 1.0)
        rgh = np.clip(0.76 + pores * 0.16 - veins * 0.24, 0.42, 0.96)
        mtl = np.full((size, size), 0.04, dtype=np.float32)
        nrm_strength = 4.6
        if emissive_rgb is not None and emissive_strength > 0.0:
            ecol = np.array(emissive_rgb, dtype=np.float32)
            em_mask = np.clip((veins - 0.35) * 1.8, 0.0, 1.0)
            em_arr = np.clip(em_mask[..., None] * ecol[None, None, :] * 255.0, 0, 255).astype(np.uint8)
    elif style == "chrome":
        hmap = 0.5 - grooves * 0.16 + (fbm_lo - 0.5) * 0.015
        bcol = np.array(base_rgb, dtype=np.float32)
        alb = np.ones((size, size, 3), dtype=np.float32) * bcol[None, None, :]
        alb *= (0.94 + (cell_rnd - 0.5) * 0.05 - grooves * 0.28)[..., None]
        ao = np.clip(1.0 - grooves * 0.50, 0.45, 1.0)
        rgh = np.clip(roughness + grooves * 0.28 + (fbm_lo - 0.5) * 0.025, 0.05, 0.55)
        mtl = np.clip(metallic - grooves * 0.25, 0.45, 0.98)
        nrm_strength = 1.6
    elif style == "umbaran":
        # Sleek dark obsidian armor + crisp glowing cyan vein/circuit lines
        hmap = 0.55 - grooves * 0.34 + (fbm_hi - 0.5) * 0.04
        bcol = np.array(base_rgb, dtype=np.float32)
        alb = np.ones((size, size, 3), dtype=np.float32) * bcol[None, None, :]
        alb *= (0.86 + (cell_rnd - 0.5) * 0.14 - grooves * 0.35)[..., None]
        ao = np.clip(1.0 - grooves * 0.55, 0.35, 1.0)
        rgh = np.clip(roughness + grooves * 0.22 + (fbm_lo - 0.5) * 0.10, 0.20, 0.85)
        mtl = np.clip(metallic + (cell_rnd - 0.5) * 0.12 - grooves * 0.18, 0.15, 0.85)
        nrm_strength = 2.6
        if emissive_rgb is not None and emissive_strength > 0.0:
            ecol = np.array(emissive_rgb, dtype=np.float32)
            glow_line = np.clip((grooves - 0.45) * 2.2, 0.0, 1.0) * (cell_rnd > 0.62).astype(np.float32)
            em_arr = np.clip(glow_line[..., None] * ecol[None, None, :] * 255.0, 0, 255).astype(np.uint8)
    else:
        # "military" or "gunmetal"
        tone_var = (cell_rnd - 0.5) * (0.14 if style == "military" else 0.10)
        grime = np.clip(streaks * 0.55 + (fbm_lo - 0.42) * 0.45 * weather, 0.0, 0.55)
        hmap = 0.55 - grooves * 0.38 + (cell_rnd - 0.5) * 0.05 + (fbm_hi - 0.5) * 0.045
        bcol = np.array(base_rgb, dtype=np.float32)
        alb = np.ones((size, size, 3), dtype=np.float32) * bcol[None, None, :]
        alb *= (1.0 + tone_var - grooves * 0.42 - grime * 0.34)[..., None]
        # Optional weathered accent stripe / chipped edge paint
        if accent_rgb is not None:
            acol = np.array(accent_rgb, dtype=np.float32)
            stripe_mask = ((vv % panel_scale) > (panel_scale * 0.38)) & ((vv % panel_scale) < (panel_scale * 0.50))
            chip = (fbm_hi > (0.76 - weather * 0.18))
            am = (stripe_mask & (~chip)).astype(np.float32) * 0.85
            alb = alb * (1.0 - am[..., None]) + acol[None, None, :] * am[..., None] * (1.0 - grooves * 0.35 - grime * 0.25)[..., None]
        # Subtle bare-metal edge chipping along panel edges
        edge_wear = np.clip(1.0 - np.abs(d_edge - seam_w * 1.45) / (seam_w * 0.9), 0.0, 1.0) * (fbm_hi > 0.58).astype(np.float32) * weather
        alb = alb * (1.0 - edge_wear[..., None] * 0.28) + np.array([0.74, 0.76, 0.80], dtype=np.float32)[None, None, :] * (edge_wear[..., None] * 0.28)
        ao = np.clip(1.0 - grooves * 0.58 - grime * 0.24, 0.28, 1.0)
        rgh = np.clip(roughness + grooves * 0.22 + grime * 0.26 - edge_wear * 0.22 + (fbm_lo - 0.5) * 0.12, 0.22, 0.92)
        mtl = np.clip(metallic + edge_wear * 0.42 - grime * 0.14 - grooves * 0.12, 0.04, 0.92)
        nrm_strength = 2.6 if style == "military" else 3.0

    alb_u8 = np.clip(alb * 255.0, 0, 255).astype(np.uint8)
    nrm_u8 = _height_to_normal(hmap, strength=nrm_strength)
    orm_u8 = np.stack([
        np.clip(ao * 255.0, 0, 255).astype(np.uint8),
        np.clip(rgh * 255.0, 0, 255).astype(np.uint8),
        np.clip(mtl * 255.0, 0, 255).astype(np.uint8),
    ], axis=-1)

    img_alb = _save_and_pack_img(alb_u8, f"{name}_alb", "sRGB", "JPEG", 92)
    img_nrm = _save_and_pack_img(nrm_u8, f"{name}_nrm", "Non-Color", "PNG")
    img_orm = _save_and_pack_img(orm_u8, f"{name}_orm", "Non-Color", "JPEG", 90)

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO via glTF Settings, G=Roughness, B=Metallic)
    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # glTF AO socket node group
    gltf_ao = nt.nodes.new("ShaderNodeGroup")
    ao_ng = bpy.data.node_groups.get("glTF Material Output")
    if ao_ng is None:
        ao_ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        ao_ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gltf_ao.node_tree = ao_ng
    nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])

    # Normal Map
    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = img_nrm
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    # Optional Emissive
    if em_arr is not None:
        img_em = _save_and_pack_img(em_arr, f"{name}_em", "sRGB", "JPEG", 90)
        t_em = nt.nodes.new("ShaderNodeTexImage")
        t_em.image = img_em
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = float(emissive_strength)

    return mat


def make_canopy_glass_material(name="EXT_CanopyGlass", tint=(0.04, 0.08, 0.13), alpha=0.42):
    """Reflective smoked glass canopy material (auto-upgraded to EXT_CANOPY_GLASS_SHADER in Godot)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (tint[0], tint[1], tint[2], 1.0)
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["Alpha"].default_value = alpha
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.03
    mat.blend_method = "BLEND"
    return mat


def make_emissive_material(name, rgb=(0.35, 0.88, 1.0), strength=4.2):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Roughness"].default_value = 0.2
    bsdf.inputs["Emission Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Emission Strength"].default_value = float(strength)
    return mat


# ===========================================================================
# 4. Deterministic GLB Export & Exact Normalized Godot Metadata Calculator
# ===========================================================================

def compute_godot_norm_coords(engine_pts, cannon_pts, rear_turret_pt=None, dorsal_turret_pt=None, exclude_gear_from_bounds=True):
    """
    Compute exact normalized Godot ShipCatalog coordinates (matching rot_y=180.0)
    from Blender world-space mesh bounds (excluding articulated LandingGear just like ShipCatalog._calc_aabb).
    """
    bpy.context.view_layer.update()
    xs, ys, zs = [], [], []
    tri_total = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        tri_total += sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)
        if exclude_gear_from_bounds:
            # Skip articulated LandingGear children just like ShipCatalog._calc_aabb(exclude_articulated_gear=true)
            p = obj
            is_gear = False
            while p is not None:
                nl = p.name.lower()
                if nl in ("gear", "landinggear", "landing_gear"):
                    is_gear = True
                    break
                p = p.parent
            if is_gear:
                continue
        mw = obj.matrix_world
        for v in obj.data.vertices:
            w = mw @ v.co
            # Godot raw coords after GLTF Y-up + rot_y=180.0: gx = -w.x, gy = w.z, gz = w.y
            xs.append(-w.x)
            ys.append(w.z)
            zs.append(w.y)
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    md = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    def to_gn(pt):
        v = Vector(pt)
        gx, gy, gz = -v.x, v.z, v.y
        return [round((gx - cx) / md, 4), round((gy - cy) / md, 4), round((gz - cz) / md, 4)]

    meta = {
        "triangles": tri_total,
        "raw_max_d": round(md, 4),
        "engines3d": [to_gn(p) for p in engine_pts],
        "cannons": [to_gn(p) for p in cannon_pts],
    }
    if rear_turret_pt is not None:
        meta["rear_turret"] = to_gn(rear_turret_pt)
    if dorsal_turret_pt is not None:
        meta["dorsal_turret"] = to_gn(dorsal_turret_pt)
    return meta


def export_starfighter_glb(out_glb_path, engine_pts, cannon_pts, rear_turret_pt=None, dorsal_turret_pt=None, meta_out_json=None):
    """Pack all 2K PBR textures and export GLB with Y-up GLTF convention, returning exact Godot coordinates."""
    meta = compute_godot_norm_coords(engine_pts, cannon_pts, rear_turret_pt, dorsal_turret_pt)
    os.makedirs(os.path.dirname(os.path.abspath(out_glb_path)), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb_path,
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_draco_mesh_compression_enable=False,
    )
    meta["glb_bytes"] = os.path.getsize(out_glb_path)
    meta["glb_path"] = out_glb_path
    if meta_out_json:
        os.makedirs(os.path.dirname(os.path.abspath(meta_out_json)), exist_ok=True)
        with open(meta_out_json, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)
    print(f"EXPORTED_AAA_SHIP: {os.path.basename(out_glb_path)} tris={meta['triangles']} size={meta['glb_bytes']//1024}KB engines={len(meta['engines3d'])} cannons={len(meta['cannons'])}")
    return meta
