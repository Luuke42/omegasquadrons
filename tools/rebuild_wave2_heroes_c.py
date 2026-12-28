#!/usr/bin/env python3
"""
Omega Squadrons Photorealistic AAA Overhaul - Wave 2 Tier-C Heroes & Shuttles.
Blender 5.3+ headless builder using starfighter_aaa_lib. Strictly 7-bit ASCII.

Builds and exports 5 iconic Tier-C starships to ILM film-reference AAA quality:
  1. moldycrow        -> assets/og/moldycrow.glb         (moldycrow.json)
  2. yt2400           -> assets/og/yt2400.glb            (yt2400.json)
  3. ewing            -> assets/fotg/e-wing.glb          (ewing.json)
  4. sentinel_shuttle -> assets/fotg/sentinel_shuttle.glb (sentinel_shuttle.json)
  5. scimitar         -> assets/fotg/scimitar.glb        (scimitar.json)

Coordinate convention (Blender world space):
  -Y = Nose (Forward), +Y = Stern (Aft), +Z = Up, -Z = Down,
  +X = Port (Pilot Left), -X = Starboard (Pilot Right).
"""

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

import starfighter_aaa_lib as lib


# ===========================================================================
# Shared Film-Reference AAA Geometry Helpers
# ===========================================================================

def finalize_part(name, bm, mat, parent=None, uv_scale=0.18, smooth_deg=36.0, location=(0.0, 0.0, 0.0)):
    """Create a mesh object if bmesh is non-empty; otherwise free cleanly."""
    if len(bm.verts) == 0 or len(bm.faces) == 0:
        bm.free()
        return None
    return lib.make_mesh_object(
        name,
        bm,
        mat=mat,
        parent=parent,
        uv_scale=uv_scale,
        smooth_deg=smooth_deg,
        location=location,
    )


def _basis_from_uv(u_vec, v_vec, w_vec=None):
    """Build an orthonormal basis (u, v, w) from u_vec, v_vec, and optional preferred w_vec."""
    u = Vector(u_vec).normalized()
    v = Vector(v_vec)
    v = (v - u * v.dot(u)).normalized()
    w = u.cross(v).normalized()
    if w_vec is not None and w.dot(Vector(w_vec)) < 0.0:
        w = -w
    return u, v, w


def append_oriented_prism(bm, poly_uv, w0, w1, origin, u_vec, v_vec, w_vec=None, bevel=0.025, segs=2):
    """
    Extrude a 2D polygon in the local (u, v) plane across thickness w0..w1 along w,
    bevel all edges, and transform cleanly into world/local target bmesh with outward normals.
    """
    n = len(poly_uv)
    if n < 3 or abs(w1 - w0) < 1e-5:
        return
    u, v, w = _basis_from_uv(u_vec, v_vec, w_vec)
    ox, oy, oz = origin
    tmp = bmesh.new()
    bot = [tmp.verts.new((float(p[0]), float(p[1]), float(w0))) for p in poly_uv]
    top = [tmp.verts.new((float(p[0]), float(p[1]), float(w1))) for p in poly_uv]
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
        b_w = min(float(bevel), abs(w1 - w0) * 0.34)
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=b_w, segments=segs, affect="EDGES", clamp_overlap=True)
    m = Matrix((
        (u.x, v.x, w.x, ox),
        (u.y, v.y, w.y, oy),
        (u.z, v.z, w.z, oz),
        (0.0, 0.0, 0.0, 1.0),
    ))
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    lib._copy_bmesh_into(tmp, bm, 0)
    tmp.free()


def append_oriented_box(bm, center, size_uvw, u_vec, v_vec, w_vec=None, bevel=0.03, segs=2):
    """Create a chamfered box aligned to arbitrary orthogonal directions (u, v, w)."""
    u, v, w = _basis_from_uv(u_vec, v_vec, w_vec)
    su, sv, sw = size_uvw
    cx, cy, cz = center
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    for vert in tmp.verts:
        vert.co.x *= su
        vert.co.y *= sv
        vert.co.z *= sw
    b_w = min(float(bevel), min(su, sv, sw) * 0.34)
    if b_w > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=b_w, segments=segs, affect="EDGES", clamp_overlap=True)
    m = Matrix((
        (u.x, v.x, w.x, cx),
        (u.y, v.y, w.y, cy),
        (u.z, v.z, w.z, cz),
        (0.0, 0.0, 0.0, 1.0),
    ))
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    lib._copy_bmesh_into(tmp, bm, 0)
    tmp.free()


def append_beveled_pane(bm, p0, p1, p2, p3, thickness=0.045, bevel=0.008):
    """Build a watertight closed 3D beveled glass window pane or armor facet from 4 corners."""
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    n = (v1 - v0).cross(v2 - v0)
    if n.length < 1e-6:
        n = (v2 - v1).cross(v3 - v1)
    if n.length < 1e-6:
        return
    n.normalize()
    off = n * (thickness * 0.5)
    tmp = bmesh.new()
    front = [tmp.verts.new(v + off) for v in (v0, v1, v2, v3)]
    back = [tmp.verts.new(v - off) for v in (v0, v1, v2, v3)]
    try:
        tmp.faces.new(tuple(front))
        tmp.faces.new(tuple(reversed(back)))
        for i in range(4):
            j = (i + 1) % 4
            tmp.faces.new((front[i], back[i], back[j], front[j]))
    except ValueError:
        tmp.free()
        return
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    b_w = min(float(bevel), thickness * 0.28)
    if b_w > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=b_w, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    lib._copy_bmesh_into(tmp, bm, 0)
    tmp.free()


def append_revolved_ring(bm, center, axis_vec, profile_pts, segs=32):
    """
    Revolve a closed 2D profile [(axial_offset, radius), ...] around axis_vec to build
    watertight hollow bells, circular saucers, heat-exchanger bezels, and turret rings.
    """
    m = len(profile_pts)
    if m < 3:
        return
    c = Vector(center)
    d = Vector(axis_vec).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(d).normalized()
    v = d.cross(u).normalized()
    tmp = bmesh.new()
    rings = []
    segs_eff = max(24, int(segs))
    for i in range(segs_eff):
        ang = (2.0 * math.pi * i) / segs_eff
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        ring = []
        for ax, rr in profile_pts:
            r_clamped = max(1e-3, float(rr))
            ring.append(tmp.verts.new(c + d * float(ax) + rad_dir * r_clamped))
        rings.append(ring)
    for i in range(segs_eff):
        inext = (i + 1) % segs_eff
        r0 = rings[i]
        r1 = rings[inext]
        for k in range(m):
            kn = (k + 1) % m
            try:
                tmp.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    lib._copy_bmesh_into(tmp, bm, 0)
    tmp.free()


def add_ilm_hollow_nozzle(
    bm_mech,
    bm_glow,
    center,
    radius,
    length=0.95,
    dir_vec=(0.0, 1.0, 0.0),
    vane_count=8,
    petal_count=8,
    inner_cone=True,
):
    """
    Film-reference recessed Star Wars turbine thruster assembly:
    Calls starfighter_aaa_lib.add_turbine_nozzle for the armored base shroud & backing,
    then extends a true watertight HOLLOW annular nozzle bell with beveled lip, visible
    recessed plasma core, radial airfoil stator vanes, central turbine cone, and outer
    cooling petals so the glowing engine throat is deeply recessed and 100% visible!
    Returns the exact world-space exhaust glow center for engines3d.
    """
    c = Vector(center)
    d = Vector(dir_vec).normalized()
    r = float(radius)
    L = float(length)
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(d).normalized()
    v = d.cross(u).normalized()

    # 1. Base armored collar & backing bulkhead via shared library helper
    lib.add_turbine_nozzle(
        bm_mech,
        None,
        c - d * (0.04 * L),
        r * 0.98,
        length=L * 0.56,
        dir_vec=d,
        vane_count=max(4, vane_count // 2),
    )

    # 2. True hollow watertight annular nozzle bell extending cleanly past the base bulkhead
    bell_profile = [
        (0.18 * L, 1.13 * r),
        (0.46 * L, 1.06 * r),
        (0.78 * L, 0.96 * r),
        (0.84 * L, 0.92 * r),
        (0.83 * L, 0.85 * r),
        (0.60 * L, 0.80 * r),
        (0.28 * L, 0.82 * r),
        (0.24 * L, 1.04 * r),
    ]
    append_revolved_ring(bm_mech, c, d, bell_profile, segs=32)

    # 3. Recessed glowing plasma core disc + hot center bulb (100% unobstructed inside hollow bell!)
    if bm_glow is not None:
        lib.append_cylinder(
            bm_glow,
            c + d * (0.29 * L),
            c + d * (0.39 * L),
            r * 0.81,
            r * 0.78,
            segs=32,
        )
        lib.append_cylinder(
            bm_glow,
            c + d * (0.38 * L),
            c + d * (0.46 * L),
            r * 0.54,
            r * 0.36,
            segs=28,
        )

    # 4. Radial airfoil stator vanes silhouetted dramatically in front of the plasma core
    for k in range(vane_count):
        ang = (2.0 * math.pi * k) / vane_count
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        tan_dir = -u * math.sin(ang) + v * math.cos(ang)
        vane_mid = c + d * (0.49 * L) + rad_dir * (0.51 * r)
        append_oriented_box(
            bm_mech,
            vane_mid,
            (0.56 * r, 0.042 * r, 0.14 * L),
            rad_dir,
            tan_dir,
            d,
            bevel=0.008 * r,
            segs=1,
        )

    # 5. Central machined vectoring turbine cone
    if inner_cone:
        lib.append_cylinder(
            bm_mech,
            c + d * (0.35 * L),
            c + d * (0.68 * L),
            r * 0.24,
            r * 0.06,
            segs=24,
            bevel=r * 0.02,
        )

    # 6. External beveled exhaust vectoring petals around the nozzle exterior
    for k in range(petal_count):
        ang = (2.0 * math.pi * k) / petal_count + (math.pi / max(1, petal_count))
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        tan_dir = -u * math.sin(ang) + v * math.cos(ang)
        petal_dir = (d - rad_dir * 0.14).normalized()
        petal_mid = c + d * (0.58 * L) + rad_dir * (1.03 * r)
        petal_w = (2.0 * math.pi * r / max(4, petal_count)) * 0.62
        append_oriented_box(
            bm_mech,
            petal_mid,
            (0.08 * r, petal_w, 0.44 * L),
            rad_dir,
            tan_dir,
            petal_dir,
            bevel=0.015 * r,
            segs=1,
        )

    return c + d * (0.76 * L)


def add_turret_cupola(
    bm_hull,
    bm_mech,
    bm_accent,
    base_center,
    up_dir=(0.0, 0.0, 1.0),
    aim_dir=(0.0, -1.0, 0.0),
    scale=1.0,
    twin=True,
    barrel_len=2.4,
):
    """
    Build a real 3D sculpted Star Wars laser turret cupola:
    stepped bolted turret ring, domed armored housing, optics blister, recoil jackets,
    and twin (or single) heavy add_laser_cannon barrels.
    Returns (pivot_pt, [muzzle_pts]).
    """
    c = Vector(base_center)
    up = Vector(up_dir).normalized()
    fwd = Vector(aim_dir)
    fwd = (fwd - up * fwd.dot(up)).normalized()
    right = fwd.cross(up).normalized()
    s = float(scale)

    # Stepped circular turret base ring
    ring_prof = [
        (0.00 * s, 1.08 * s),
        (0.14 * s, 1.04 * s),
        (0.22 * s, 0.90 * s),
        (0.32 * s, 0.84 * s),
        (0.32 * s, 0.62 * s),
        (0.00 * s, 0.62 * s),
    ]
    append_revolved_ring(bm_mech, c, up, ring_prof, segs=32)

    # Armored beveled turret cupola body
    dome_c = c + up * (0.34 * s)
    lib.append_cylinder(bm_hull, c + up * (0.16 * s), c + up * (0.52 * s), 0.82 * s, 0.64 * s, segs=32, bevel=0.06 * s)
    lib.append_sphere(bm_hull, dome_c + up * (0.12 * s), 0.68 * s, 0.72 * s, 0.38 * s, segs=28, rings=14)

    # Recessed armor cheek plates & rear counterweight bustle
    append_oriented_box(bm_accent, dome_c - fwd * (0.38 * s) + up * (0.04 * s), (0.94 * s, 0.52 * s, 0.34 * s), right, fwd, up, bevel=0.05 * s)
    append_oriented_box(bm_mech, dome_c + up * (0.36 * s) - fwd * (0.08 * s), (0.34 * s, 0.56 * s, 0.16 * s), right, fwd, up, bevel=0.03 * s)

    # Forward sighting optics pod + mantlet cradle
    append_oriented_box(bm_mech, dome_c + fwd * (0.48 * s) + up * (0.05 * s), (0.84 * s, 0.42 * s, 0.28 * s), right, fwd, up, bevel=0.04 * s)
    lib.append_cylinder(
        bm_mech,
        dome_c + fwd * (0.58 * s) + up * (0.24 * s),
        dome_c + fwd * (0.86 * s) + up * (0.24 * s),
        0.10 * s,
        0.08 * s,
        segs=24,
        bevel=0.015 * s,
    )

    # Gun barrels
    muzzles = []
    offsets = (-0.28 * s, 0.28 * s) if twin else (0.0,)
    for ox in offsets:
        base_b = dome_c + fwd * (0.44 * s) + up * (0.04 * s) + right * ox
        # Recoil shroud cylinder
        lib.append_cylinder(bm_hull, base_b - fwd * (0.18 * s), base_b + fwd * (0.45 * s), 0.14 * s, 0.12 * s, segs=24, bevel=0.02 * s)
        tip = lib.add_laser_cannon(bm_mech, base_b, length=barrel_len * s, radius=0.068 * s, dir_vec=fwd)
        muzzles.append(tip)

    pivot_pt = dome_c + up * (0.12 * s)
    return pivot_pt, muzzles


def add_multi_seat_bridge_interior(bm_mech, bm_dash, center, width, depth, height, dual=True, glow_front=True):
    """
    Build a detailed recessed cockpit/bridge interior visible through EXT_CanopyGlass:
    dark deck floor, rear bulkhead, pilot (+ co-pilot) bucket seats & helmet silhouettes,
    sloped forward flight consoles, glowing MFD instrument screens, and control yokes.
    """
    cx, cy, cz = center
    # Deck floor & rear bulkhead
    lib.append_beveled_box(bm_mech, (cx, cy + depth * 0.04, cz - height * 0.44), (width * 0.96, depth * 0.92, height * 0.14), bevel=0.03)
    lib.append_beveled_box(bm_mech, (cx, cy + depth * 0.44, cz), (width * 0.94, depth * 0.12, height * 0.86), bevel=0.03)

    # Pilot seats
    seat_xs = (-width * 0.24, width * 0.24) if dual else (0.0,)
    for sx in seat_xs:
        # Seat cushion & high backrest
        lib.append_beveled_box(bm_mech, (cx + sx, cy + depth * 0.08, cz - height * 0.24), (width * 0.28, depth * 0.28, height * 0.14), bevel=0.03)
        lib.append_beveled_box(
            bm_mech,
            (cx + sx, cy + depth * 0.20, cz + height * 0.06),
            (width * 0.26, depth * 0.12, height * 0.56),
            bevel=0.04,
            rot_euler=(-0.18, 0.0, 0.0),
        )
        # Pilot torso + helmet silhouette
        lib.append_sphere(
            bm_mech,
            (cx + sx, cy + depth * 0.08, cz + height * 0.16),
            width * 0.11,
            width * 0.12,
            height * 0.18,
            segs=24,
            rings=12,
        )
        # Control yoke column
        lib.append_cylinder(
            bm_mech,
            (cx + sx, cy - depth * 0.22, cz - height * 0.36),
            (cx + sx, cy - depth * 0.12, cz - height * 0.06),
            width * 0.025,
            width * 0.022,
            segs=24,
        )

    # Center console + forward slanted MFD dashboard
    if dual:
        lib.append_beveled_box(bm_mech, (cx, cy - depth * 0.02, cz - height * 0.22), (width * 0.16, depth * 0.62, height * 0.28), bevel=0.025)
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - depth * 0.34, cz - height * 0.12),
        (width * 0.86, depth * 0.26, height * 0.34),
        bevel=0.03,
        rot_euler=(0.30, 0.0, 0.0),
    )

    if bm_dash is not None and glow_front:
        for sx in seat_xs:
            lib.append_beveled_box(
                bm_dash,
                (cx + sx, cy - depth * 0.28, cz - height * 0.02),
                (width * 0.26, depth * 0.05, height * 0.15),
                bevel=0.008,
                rot_euler=(0.34, 0.0, 0.0),
            )
        if dual:
            lib.append_beveled_box(
                bm_dash,
                (cx, cy - depth * 0.08, cz - height * 0.07),
                (width * 0.10, depth * 0.24, height * 0.04),
                bevel=0.006,
            )


def add_frame_mullion(bm, p0, p1, radius=0.055):
    """Add a beveled circular mullion strut between two 3D bridge corners."""
    if (Vector(p1) - Vector(p0)).length < 1e-4:
        return
    lib.append_cylinder(bm, p0, p1, radius, radius, segs=24, bevel=radius * 0.18)


# ===========================================================================
# SHIP 1: MOLDY CROW (Corellian HWK-290 Light Freighter)
# ===========================================================================

def build_moldycrow(repo_root, meta_dir, tex_size=2048):
    lib.clear_scene()

    # 2K PBR Materials: heavily weathered russet-bronze, tarnished ochre-brown & dark gunmetal
    mat_hull = lib.make_pbr_hull_material(
        "MoldyCrow_RussetHull",
        base_rgb=(0.44, 0.31, 0.22),
        accent_rgb=(0.56, 0.40, 0.22),
        metallic=0.28,
        roughness=0.52,
        weather=0.68,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=101,
    )
    mat_ochre = lib.make_pbr_hull_material(
        "MoldyCrow_OchreArmor",
        base_rgb=(0.54, 0.41, 0.24),
        accent_rgb=(0.38, 0.26, 0.18),
        metallic=0.22,
        roughness=0.55,
        weather=0.64,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=109,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MoldyCrow_Gunmetal",
        base_rgb=(0.20, 0.21, 0.23),
        metallic=0.62,
        roughness=0.44,
        weather=0.55,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=117,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.05, 0.07, 0.10), alpha=0.42)
    mat_glow = lib.make_emissive_material("MoldyCrow_OrangeIon", rgb=(1.0, 0.46, 0.12), strength=5.4)
    mat_dash = lib.make_emissive_material("MoldyCrow_BridgeMFD", rgb=(0.25, 0.86, 0.78), strength=2.8)

    bm_hull = bmesh.new()
    bm_ochre = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. Iconic elongated bird-of-prey fuselage (~20.0m length: Y = -10.0 to +9.8)
    # -----------------------------------------------------------------------
    # Stations: (y, cz, rx, rz, super_exp, flat_bot)
    hull_stations = [
        (-10.00, -0.34, 0.16, 0.12, 0.90, 0.10),
        (-9.60,  -0.30, 0.42, 0.28, 0.88, 0.15),
        (-8.60,  -0.22, 0.74, 0.46, 0.86, 0.20),
        (-7.20,  -0.12, 1.02, 0.62, 0.86, 0.24),
        (-5.60,   0.00, 1.32, 0.78, 0.86, 0.26),
        (-4.20,   0.10, 1.62, 0.90, 0.84, 0.28),
        (-2.60,   0.20, 1.96, 1.06, 0.84, 0.30),
        (-0.80,   0.32, 2.28, 1.24, 0.84, 0.32),
        ( 1.20,   0.36, 2.42, 1.34, 0.85, 0.32),
        ( 3.20,   0.34, 2.38, 1.30, 0.86, 0.30),
        ( 5.00,   0.30, 2.24, 1.22, 0.88, 0.28),
        ( 6.80,   0.26, 2.02, 1.12, 0.90, 0.26),
        ( 8.20,   0.24, 1.72, 0.98, 0.90, 0.24),
        ( 9.20,   0.22, 1.26, 0.78, 0.92, 0.20),
        ( 9.65,   0.22, 0.74, 0.52, 0.92, 0.15),
    ]
    rings = [lib.ellipse_ring(y, 0.0, cz, rx, rz, segs=36, super_exp=se, flat_bottom=fb) for y, cz, rx, rz, se, fb in hull_stations]
    lib.add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # Dorsal bird-of-prey aerodynamic spine fairing behind the bridge (Y = -1.6 to +8.4)
    spine_stations = [
        (-1.60, 1.52, 1.12, 0.56, 0.82, 0.40),
        ( 0.00, 1.58, 1.24, 0.62, 0.82, 0.40),
        ( 2.20, 1.58, 1.18, 0.58, 0.84, 0.40),
        ( 4.60, 1.40, 1.00, 0.50, 0.86, 0.35),
        ( 6.80, 1.16, 0.78, 0.40, 0.88, 0.30),
        ( 8.40, 0.96, 0.48, 0.28, 0.90, 0.20),
    ]
    s_rings = [lib.ellipse_ring(y, 0.0, cz, rx, rz, segs=28, super_exp=se, flat_bottom=fb) for y, cz, rx, rz, se, fb in spine_stations]
    lib.add_loft(bm_ochre, s_rings, cap_start=True, cap_end=True)

    # Layered beveled hull armor plates along the long prow & flanks
    for idx, (y_p, w_p, l_p, z_p, pitch) in enumerate([
        (-8.2, 1.15, 1.45, 0.28,  0.10),
        (-6.5, 1.55, 1.55, 0.46,  0.09),
        (-4.8, 1.95, 1.45, 0.64,  0.08),
        ( 0.4, 2.10, 1.80, 1.96,  0.02),
        ( 3.6, 1.85, 1.95, 1.84, -0.05),
        ( 6.0, 1.40, 1.75, 1.56, -0.08),
    ]):
        target_bm = bm_ochre if (idx % 2 == 0) else bm_hull
        lib.append_beveled_box(target_bm, (0.0, y_p, z_p), (w_p, l_p, 0.16), bevel=0.04, rot_euler=(pitch, 0.0, 0.0))

    # Flanking fuselage chine bumper strips & recessed side vents
    for s in (-1.0, 1.0):
        # Nose cheek strake
        lib.append_beveled_box(bm_ochre, (s * 1.15, -6.2, -0.10), (0.36, 4.2, 0.38), bevel=0.06, rot_euler=(0.05, 0.0, s * 0.14))
        # Mid-hull heavy armor shoulder blister
        lib.append_beveled_box(bm_ochre, (s * 2.15, 0.6, 0.42), (0.58, 4.8, 0.74), bevel=0.09, rot_euler=(0.0, s * -0.14, 0.0))
        # Side docking airlock collar + mechanical greeble manifold
        lib.append_cylinder(bm_mech, (s * 2.05, -0.4, 0.22), (s * 2.58, -0.4, 0.22), 0.46, 0.40, segs=28, bevel=0.05)
        lib.append_cylinder(bm_hull, (s * 2.52, -0.4, 0.22), (s * 2.66, -0.4, 0.22), 0.34, 0.30, segs=24, bevel=0.03)
        # Longitudinal hull hydraulic conduit pipes along upper flanks
        lib.append_cylinder(bm_mech, (s * 1.38, -1.2, 1.48), (s * 1.18, 6.2, 1.18), 0.075, 0.075, segs=24)
        lib.append_cylinder(bm_mech, (s * 1.54, -0.6, 1.36), (s * 1.36, 6.4, 1.06), 0.055, 0.055, segs=24)

    # Chin sensor scoop & recessed forward scanner slit on the beak prow
    lib.append_beveled_box(bm_mech, (0.0, -8.4, -0.56), (0.86, 2.25, 0.32), bevel=0.06, rot_euler=(0.08, 0.0, 0.0))
    lib.append_cylinder(bm_mech, (0.0, -9.85, -0.34), (0.0, -10.12, -0.34), 0.16, 0.11, segs=24, bevel=0.02)
    lib.append_beveled_box(bm_dash, (0.0, -9.55, -0.52), (0.52, 0.10, 0.08), bevel=0.01)

    # -----------------------------------------------------------------------
    # 2. Sweeping Stepped Multi-Pane Forward Bridge (EXT_CanopyGlass + 2-seat interior)
    # -----------------------------------------------------------------------
    # Armored raised brow roof overhang above the recessed bridge bay
    roof_poly = [(-0.98, -3.15), (0.98, -3.15), (1.32, -1.55), (-1.32, -1.55)]
    lib.append_prism_extrude(bm_ochre, roof_poly, 2.02, 2.22, bevel=0.05, axis="Z")
    # Stepped lower coaming chin ledge beneath the windscreen (clears hull loft top cleanly!)
    chin_poly = [(-1.26, -4.35), (1.26, -4.35), (1.58, -1.70), (-1.58, -1.70)]
    lib.append_prism_extrude(bm_hull, chin_poly, 0.96, 1.28, bevel=0.05, axis="Z")
    # Recessed cockpit interior (Kyle Katarn & Jan Ors!)
    add_multi_seat_bridge_interior(bm_mech, bm_dash, (0.0, -2.65, 1.64), width=2.05, depth=1.95, height=0.78, dual=True)

    # 5 wrap-around stepped beveled glass panes (front center, 2 front-quarter, 2 side cheek)
    b_bot = [
        (-1.46, -1.90, 1.26),
        (-1.28, -3.55, 1.24),
        (-0.62, -4.25, 1.22),
        ( 0.62, -4.25, 1.22),
        ( 1.28, -3.55, 1.24),
        ( 1.46, -1.90, 1.26),
    ]
    b_top = [
        (-1.24, -1.65, 2.04),
        (-1.02, -2.90, 2.04),
        (-0.48, -3.28, 2.04),
        ( 0.48, -3.28, 2.04),
        ( 1.02, -2.90, 2.04),
        ( 1.24, -1.65, 2.04),
    ]
    for i in range(5):
        append_beveled_pane(bm_glass, b_bot[i], b_bot[i + 1], b_top[i + 1], b_top[i], thickness=0.05, bevel=0.01)
    # Chunky gunmetal mullions framing every pane
    for i in range(6):
        add_frame_mullion(bm_mech, b_bot[i], b_top[i], radius=0.062)
    for i in range(5):
        add_frame_mullion(bm_mech, b_bot[i], b_bot[i + 1], radius=0.055)
        add_frame_mullion(bm_mech, b_top[i], b_top[i + 1], radius=0.055)

    # -----------------------------------------------------------------------
    # 3. Sweeping Low Stub Wings (ZERO glowing neon slabs!) & Twin Tall Canted Tail Fins
    # -----------------------------------------------------------------------
    cannon_pts = []
    for side in (1.0, -1.0):
        # Sweeping low stub wing (slight 6 deg anhedral)
        u_wing = Vector((side * 0.994, 0.0, -0.105)).normalized()
        v_wing = Vector((0.0, 1.0, 0.0))
        w_wing = Vector((side * 0.105, 0.0, 0.994)).normalized()
        wing_origin = (side * 1.95, 0.0, -0.05)

        # Primary stub wing structural airfoil slab (extends out to X = +/- 6.65)
        wing_poly = [
            (0.00, 0.10),
            (4.75, 2.35),
            (4.75, 4.95),
            (3.15, 5.75),
            (0.00, 6.45),
        ]
        append_oriented_prism(bm_hull, wing_poly, -0.24, 0.24, wing_origin, u_wing, v_wing, w_wing, bevel=0.07)

        # Layered tarnished ochre-brown dorsal & ventral armor panels on stub wings (NO glow!)
        panel_a = [(0.55, 1.15), (3.65, 2.65), (3.65, 4.55), (0.55, 5.15)]
        append_oriented_prism(bm_ochre, panel_a, 0.22, 0.31, wing_origin, u_wing, v_wing, w_wing, bevel=0.025)
        append_oriented_prism(bm_ochre, panel_a, -0.31, -0.22, wing_origin, u_wing, v_wing, w_wing, bevel=0.025)

        # Leading-edge dark gunmetal armored cuff
        lead_poly = [(0.05, -0.02), (4.65, 2.20), (4.45, 2.65), (0.05, 0.65)]
        append_oriented_prism(bm_mech, lead_poly, -0.20, 0.20, wing_origin, u_wing, v_wing, w_wing, bevel=0.04)

        # Wing-root recessed intake scoop & louver slats
        scoop_c = Vector(wing_origin) + u_wing * 0.85 + v_wing * 1.45 + w_wing * 0.22
        append_oriented_box(bm_mech, scoop_c, (0.95, 1.65, 0.34), u_wing, v_wing, w_wing, bevel=0.04)
        for k in range(4):
            lv_c = Vector(wing_origin) + u_wing * (1.75 + k * 0.52) + v_wing * (3.65 + k * 0.18) + w_wing * 0.33
            append_oriented_box(bm_mech, lv_c, (0.32, 0.85, 0.08), u_wing, v_wing, w_wing, bevel=0.015)

        # Outer stub-wingtip beveled weapon pod fairing
        tip_pod_c = Vector(wing_origin) + u_wing * 4.55 + v_wing * 3.55 - w_wing * 0.02
        append_oriented_box(bm_ochre, tip_pod_c, (0.72, 2.75, 0.66), u_wing, v_wing, w_wing, bevel=0.09)
        append_oriented_box(bm_mech, tip_pod_c + u_wing * 0.34, (0.18, 2.25, 0.44), u_wing, v_wing, w_wing, bevel=0.03)

        # Heavy wing-mounted laser cannon (2 total, firing straight forward -Y!)
        gun_base = tip_pod_c - Vector((0.0, 1.15, 0.05))
        muzzle_tip = lib.add_laser_cannon(bm_mech, gun_base, length=3.15, radius=0.092, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(muzzle_tip)

        # -------------------------------------------------------------------
        # Twin Tall Canted Vertical Rear Tail Fins (iconic HWK-290 avian fins!)
        # -------------------------------------------------------------------
        u_fin = Vector((side * 0.24, 0.0, 0.971)).normalized()  # Canted ~14 deg outward!
        v_fin = Vector((0.0, 1.0, 0.0))
        w_fin = Vector((side * 0.971, 0.0, -0.24)).normalized()
        fin_origin = (side * 2.15, 3.60, 0.65)

        fin_poly = [
            (0.00, 0.00),
            (4.15, 3.35),
            (4.15, 5.15),
            (2.85, 5.65),
            (0.00, 5.25),
        ]
        append_oriented_prism(bm_hull, fin_poly, -0.16, 0.16, fin_origin, u_fin, v_fin, w_fin, bevel=0.045)

        # Ochre-brown fin stripe panels (outer & inner faces)
        fin_stripe = [(0.65, 1.15), (3.55, 3.50), (3.55, 4.70), (0.65, 4.45)]
        append_oriented_prism(bm_ochre, fin_stripe, 0.15, 0.21, fin_origin, u_fin, v_fin, w_fin, bevel=0.018)
        append_oriented_prism(bm_ochre, fin_stripe, -0.21, -0.15, fin_origin, u_fin, v_fin, w_fin, bevel=0.018)

        # Fin leading-edge armored spar & tip sensor spike
        fin_lead = [(0.00, -0.05), (4.15, 3.30), (3.95, 3.68), (0.00, 0.50)]
        append_oriented_prism(bm_mech, fin_lead, -0.13, 0.13, fin_origin, u_fin, v_fin, w_fin, bevel=0.03)
        fin_tip_p0 = Vector(fin_origin) + u_fin * 4.10 + v_fin * 3.70
        lib.append_cylinder(bm_mech, fin_tip_p0, fin_tip_p0 + Vector((0.0, -1.15, 0.0)), 0.065, 0.025, segs=24)

    # -----------------------------------------------------------------------
    # 4. Real 3D Sculpted Dorsal Twin-Barrel Turret Cupola & Aft Turret Mount
    # -----------------------------------------------------------------------
    dorsal_turret_pt, _ = add_turret_cupola(
        bm_hull,
        bm_mech,
        bm_ochre,
        base_center=(0.0, 2.10, 2.08),
        up_dir=(0.0, 0.0, 1.0),
        aim_dir=(0.0, -1.0, 0.0),
        scale=0.92,
        twin=True,
        barrel_len=2.15,
    )

    rear_turret_pt, _ = add_turret_cupola(
        bm_hull,
        bm_mech,
        bm_ochre,
        base_center=(0.0, 7.65, 1.16),
        up_dir=(0.0, 0.0, 1.0),
        aim_dir=(0.0, 1.0, 0.0),
        scale=0.68,
        twin=True,
        barrel_len=1.75,
    )

    # -----------------------------------------------------------------------
    # 5. Twin Glowing Warm-Orange Recessed Aft Turbine Nozzles
    # -----------------------------------------------------------------------
    engine_pts = []
    for side in (1.0, -1.0):
        # Armored engine nacelle housing integrated into aft flanks
        lib.append_cylinder(bm_hull, (side * 1.58, 4.4, 0.24), (side * 1.62, 8.6, 0.24), 1.04, 0.96, segs=32, bevel=0.08)
        lib.append_cylinder(bm_ochre, (side * 1.60, 6.2, 0.24), (side * 1.62, 8.2, 0.24), 1.08, 1.04, segs=32, bevel=0.05)
        ep = add_ilm_hollow_nozzle(
            bm_mech,
            bm_glow,
            center=(side * 1.62, 8.55, 0.24),
            radius=0.84,
            length=1.18,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=10,
            petal_count=10,
            inner_cone=True,
        )
        engine_pts.append(ep)

    # Ventral cargo bay detail plates & belly heat vents
    lib.append_beveled_box(bm_mech, (0.0, 1.8, -0.96), (2.25, 4.6, 0.26), bevel=0.05)
    for k in range(5):
        lib.append_beveled_box(bm_ochre, (0.0, -0.1 + k * 0.95, -1.08), (1.75, 0.55, 0.12), bevel=0.02)

    # Finalize mesh objects
    finalize_part("MoldyCrow_Hull", bm_hull, mat_hull, uv_scale=0.16, smooth_deg=38.0)
    finalize_part("MoldyCrow_OchreArmor", bm_ochre, mat_ochre, uv_scale=0.16, smooth_deg=35.0)
    finalize_part("MoldyCrow_Mech", bm_mech, mat_mech, uv_scale=0.22, smooth_deg=34.0)
    finalize_part("MoldyCrow_CanopyGlass", bm_glass, mat_glass, uv_scale=0.25, smooth_deg=24.0)
    finalize_part("MoldyCrow_EngineGlow", bm_glow, mat_glow, uv_scale=0.25, smooth_deg=40.0)
    finalize_part("MoldyCrow_BridgeMFD", bm_dash, mat_dash, uv_scale=0.25, smooth_deg=30.0)

    # Articulated 2-phase LandingGear
    lib.build_articulated_landing_gear(
        None,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -5.4, -0.68),
        left_pt=(2.65, 3.8, -0.72),
        right_pt=(-2.65, 3.8, -0.72),
        ground_z=-2.45,
        pad_scale=1.32,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "moldycrow.glb")
    out_meta = os.path.join(meta_dir, "moldycrow.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# SHIP 2: YT-2400 OUTRIDER (Corellian YT-2400 Light Freighter)
# ===========================================================================

def build_yt2400(repo_root, meta_dir, tex_size=2048):
    lib.clear_scene()

    # 2K PBR Materials: Corellian weathered light-grey, gunmetal & muted crimson-rust trim
    mat_hull = lib.make_pbr_hull_material(
        "YT2400_CorellianHull",
        base_rgb=(0.66, 0.67, 0.65),
        accent_rgb=(0.50, 0.22, 0.18),
        metallic=0.22,
        roughness=0.52,
        weather=0.58,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=201,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "YT2400_CrimsonTrim",
        base_rgb=(0.48, 0.20, 0.17),
        accent_rgb=(0.62, 0.60, 0.56),
        metallic=0.20,
        roughness=0.54,
        weather=0.55,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=213,
    )
    mat_mech = lib.make_pbr_hull_material(
        "YT2400_Gunmetal",
        base_rgb=(0.22, 0.23, 0.25),
        metallic=0.60,
        roughness=0.44,
        weather=0.52,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=227,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.12), alpha=0.40)
    mat_glow = lib.make_emissive_material("YT2400_CyanIon", rgb=(0.24, 0.85, 1.0), strength=5.4)
    mat_dash = lib.make_emissive_material("YT2400_BridgeMFD", rgb=(0.30, 0.90, 1.0), strength=2.8)

    bm_hull = bmesh.new()
    bm_crimson = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. Corellian Circular Beveled Saucer Hull (R = 8.15m, height ~3.1m)
    # -----------------------------------------------------------------------
    # Stepped beveled circular saucer profile revolved 48 segments around +Z
    saucer_profile = [
        (-1.42, 0.12),
        (-1.42, 2.85),
        (-1.26, 4.95),
        (-0.96, 6.95),
        (-0.62, 7.95),
        (-0.38, 8.15),
        (-0.28, 7.68),  # Equatorial perimeter maintenance trench bottom
        ( 0.28, 7.68),  # Equatorial perimeter maintenance trench top
        ( 0.38, 8.15),
        ( 0.68, 7.95),
        ( 1.06, 6.85),
        ( 1.38, 4.85),
        ( 1.54, 2.85),
        ( 1.54, 0.12),
    ]
    append_revolved_ring(bm_hull, (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), saucer_profile, segs=48)

    # Raised central core turret collar ring (top & bottom)
    lib.append_cylinder(bm_hull, (0.0, 0.0, 1.40), (0.0, 0.0, 1.72), 2.75, 2.38, segs=36, bevel=0.08)
    lib.append_cylinder(bm_hull, (0.0, 0.0, -1.60), (0.0, 0.0, -1.30), 2.38, 2.75, segs=36, bevel=0.08)

    # Equatorial maintenance trench gunmetal ribs & pipe runs around the saucer rim
    for k in range(24):
        ang = (2.0 * math.pi * k) / 24.0
        deg = math.degrees(ang)
        # Skip Port airlock (0), stern engine bay (90), Starboard corridor (180), front notch (270)
        if deg < 14.0 or deg > 346.0 or (58.0 < deg < 122.0) or (164.0 < deg < 200.0) or (246.0 < deg < 294.0):
            continue
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        append_oriented_box(bm_mech, rad * 7.82, (0.36, 0.24, 0.60), rad, tan, Vector((0, 0, 1)), bevel=0.03, segs=1)

    # Layered radial hull maintenance armor plates (top & bottom decks)
    for k in range(12):
        ang = (2.0 * math.pi * k) / 12.0 + math.radians(15.0)
        rad = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan = Vector((-math.sin(ang), math.cos(ang), 0.0))
        # Upper deck trapezoidal hull maintenance plate
        r_mid = 4.95
        z_top = 1.28
        tilt = Vector((rad.x * 0.992, rad.y * 0.992, -0.125)).normalized()
        up_p = tan.cross(tilt).normalized()
        if up_p.z < 0.0:
            up_p = -up_p
        target_bm = bm_crimson if (k in (1, 5, 8, 10)) else bm_hull
        append_oriented_box(target_bm, rad * r_mid + Vector((0, 0, z_top)), (2.55, 1.95, 0.14), tilt, tan, up_p, bevel=0.035, segs=1)
        # Lower deck matching maintenance panel
        tilt_b = Vector((rad.x * 0.992, rad.y * 0.992, 0.125)).normalized()
        up_b = Vector((-up_p.x, -up_p.y, -up_p.z))
        append_oriented_box(bm_hull, rad * r_mid + Vector((0, 0, -1.18)), (2.40, 1.80, 0.13), tilt_b, tan, up_b, bevel=0.035, segs=1)

    # Forward Corellian YT-2400 twin armored nose bumper mandibles (at -Y front rim!)
    for s in (-1.0, 1.0):
        lib.append_beveled_box(bm_hull, (s * 1.95, -7.85, 0.05), (2.15, 2.45, 1.15), bevel=0.14, rot_euler=(0.0, 0.0, s * -0.18))
        lib.append_beveled_box(bm_crimson, (s * 2.05, -8.35, 0.56), (1.35, 1.55, 0.20), bevel=0.04, rot_euler=(0.08, 0.0, s * -0.18))
        # Forward bumper docking floodlight housing
        lib.append_cylinder(bm_mech, (s * 1.55, -8.85, 0.02), (s * 1.55, -9.18, 0.02), 0.24, 0.20, segs=24, bevel=0.03)
        lib.append_cylinder(bm_dash, (s * 1.55, -9.15, 0.02), (s * 1.55, -9.21, 0.02), 0.15, 0.15, segs=24)
    # Recessed forward mandible trench centerpiece sensor bank
    lib.append_beveled_box(bm_mech, (0.0, -7.85, 0.02), (1.65, 1.15, 0.85), bevel=0.06)

    # 6 Recessed Circular Corellian Heat-Exchanger Vents (aft upper saucer deck)
    vent_positions = [
        ( 4.15, 3.65, 1.24), ( 2.55, 4.95, 1.24), ( 4.85, 1.85, 1.22),
        (-4.15, 3.65, 1.24), (-2.55, 4.95, 1.24), (-4.85, 1.85, 1.22),
    ]
    for vx, vy, vz in vent_positions:
        v_prof = [
            (0.00, 0.72),
            (0.16, 0.68),
            (0.18, 0.56),
            (0.03, 0.54),
            (0.00, 0.64),
        ]
        append_revolved_ring(bm_mech, (vx, vy, vz), (0.0, 0.0, 1.0), v_prof, segs=28)
        # Dark floor & radial louver slats inside circular vent
        lib.append_cylinder(bm_mech, (vx, vy, vz - 0.02), (vx, vy, vz + 0.06), 0.55, 0.55, segs=24)
        for j in range(5):
            lib.append_beveled_box(bm_hull, (vx, vy - 0.36 + j * 0.18, vz + 0.11), (0.94, 0.055, 0.06), bevel=0.01, segs=1)

    # Port (+X) Circular Airlock Docking Ring
    lib.append_cylinder(bm_hull, (7.45, 0.0, 0.02), (8.75, 0.0, 0.02), 1.38, 1.18, segs=32, bevel=0.10)
    lib.append_cylinder(bm_mech, (8.65, 0.0, 0.02), (9.08, 0.0, 0.02), 1.06, 0.98, segs=32, bevel=0.06)
    lib.append_cylinder(bm_crimson, (8.98, 0.0, 0.02), (9.16, 0.0, 0.02), 0.76, 0.72, segs=28, bevel=0.03)
    for k in range(6):
        ang = (2.0 * math.pi * k) / 6.0
        lib.append_beveled_box(
            bm_mech,
            (8.62, math.cos(ang) * 1.12, 0.02 + math.sin(ang) * 1.12),
            (0.45, 0.18, 0.18),
            bevel=0.02,
            segs=1,
        )

    # Corellian Parabolic Sensor Dish on Port-Forward Saucer Deck
    dish_base = Vector((4.15, -3.95, 1.32))
    lib.append_cylinder(bm_mech, dish_base, dish_base + Vector((0, 0, 0.65)), 0.42, 0.32, segs=24, bevel=0.04)
    lib.append_beveled_box(bm_mech, dish_base + Vector((0, 0, 0.85)), (0.28, 0.52, 0.48), bevel=0.04)
    dish_dir = Vector((0.18, -0.92, 0.34)).normalized()
    dish_c = dish_base + Vector((0, -0.18, 1.25))
    dish_prof = [
        (0.00, 0.18),
        (0.06, 0.55),
        (0.18, 0.96),
        (0.32, 1.18),
        (0.28, 1.22),
        (0.10, 0.96),
        (-0.04, 0.52),
        (-0.08, 0.18),
    ]
    append_revolved_ring(bm_hull, dish_c, dish_dir, dish_prof, segs=32)
    lib.append_cylinder(bm_mech, dish_c, dish_c + dish_dir * 0.72, 0.09, 0.045, segs=24, bevel=0.01)

    # -----------------------------------------------------------------------
    # 2. Starboard (-X in Blender / +X in Godot) Tubular Outrigger Corridor & Cockpit Bridge
    # -----------------------------------------------------------------------
    # Main ribbed tubular access corridor connecting saucer to starboard cockpit pod
    lib.append_cylinder(bm_hull, (-7.15, -0.65, 0.05), (-10.05, -0.65, 0.05), 1.08, 0.98, segs=32, bevel=0.08)
    for k in range(4):
        rx_ring = -7.55 - k * 0.68
        lib.append_cylinder(bm_mech, (rx_ring - 0.09, -0.65, 0.05), (rx_ring + 0.09, -0.65, 0.05), 1.16, 1.16, segs=32, bevel=0.025)

    # Twin iconic diagonal structural outrigger arms bracing the YT-2400 cockpit pod!
    lib.append_cylinder(bm_hull, (-6.25, -4.45, 0.04), (-9.85, -2.55, 0.04), 0.74, 0.62, segs=28, bevel=0.06)
    lib.append_cylinder(bm_hull, (-6.25,  3.15, 0.04), (-9.85,  1.45, 0.04), 0.72, 0.58, segs=28, bevel=0.06)
    lib.append_beveled_box(bm_crimson, (-8.15, -3.55, 0.44), (2.45, 0.62, 0.24), bevel=0.04, rot_euler=(0.0, 0.0, -0.48))
    lib.append_beveled_box(bm_crimson, (-8.15,  2.35, 0.44), (2.45, 0.62, 0.24), bevel=0.04, rot_euler=(0.0, 0.0,  0.44))

    # Starboard Cockpit Pod body (X = -10.35, spanning Y = +3.35 aft nacelle to Y = -5.65 nose)
    pod_x = -10.35
    pod_stations = [
        ( 3.35, 0.05, 0.56, 0.52, 0.92, 0.10),
        ( 2.45, 0.05, 1.18, 1.04, 0.90, 0.14),
        ( 0.85, 0.08, 1.48, 1.32, 0.88, 0.18),
        (-1.35, 0.10, 1.56, 1.38, 0.86, 0.18),
        (-2.35, 0.10, 1.52, 1.34, 0.86, 0.18),
    ]
    p_rings = [lib.ellipse_ring(y, pod_x, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for y, cz, rx, rz, se, fb in pod_stations]
    lib.add_loft(bm_hull, p_rings, cap_start=True, cap_end=True)

    # Pod crimson armor collars & aft cooling grille
    lib.append_cylinder(bm_crimson, (pod_x, -2.25, 0.10), (pod_x, -1.65, 0.10), 1.60, 1.60, segs=32, bevel=0.04)
    lib.append_cylinder(bm_mech, (pod_x, 3.20, 0.05), (pod_x, 3.55, 0.05), 0.54, 0.44, segs=28, bevel=0.03)

    # Recessed Wrap-Around Panoramic Bridge (Y = -2.35 to -5.55)
    # Lower chin deck & upper armored roof brow enclosing the recessed cockpit bay
    pod_floor_poly = [
        (pod_x - 1.32, -2.20), (pod_x + 1.32, -2.20),
        (pod_x + 1.02, -4.95), (pod_x + 0.52, -5.55),
        (pod_x - 0.52, -5.55), (pod_x - 1.02, -4.95),
    ]
    lib.append_prism_extrude(bm_hull, pod_floor_poly, -1.16, -0.42, bevel=0.09, axis="Z")
    pod_roof_poly = [
        (pod_x - 1.18, -2.20), (pod_x + 1.18, -2.20),
        (pod_x + 0.86, -4.15), (pod_x + 0.42, -4.55),
        (pod_x - 0.42, -4.55), (pod_x - 0.86, -4.15),
    ]
    lib.append_prism_extrude(bm_hull, pod_roof_poly, 0.94, 1.36, bevel=0.08, axis="Z")

    # Dash Rendar's 2-seat cockpit interior visible behind EXT_CanopyGlass!
    add_multi_seat_bridge_interior(bm_mech, bm_dash, (pod_x, -3.55, 0.24), width=1.82, depth=2.15, height=1.18, dual=True)

    # 5 wrap-around beveled panoramic glass panes + gunmetal Corellian mullions
    yt_bot = [
        (pod_x - 1.32, -2.45, -0.44),
        (pod_x - 1.16, -4.45, -0.44),
        (pod_x - 0.58, -5.45, -0.42),
        (pod_x + 0.58, -5.45, -0.42),
        (pod_x + 1.16, -4.45, -0.44),
        (pod_x + 1.32, -2.45, -0.44),
    ]
    yt_top = [
        (pod_x - 1.12, -2.35, 0.96),
        (pod_x - 0.92, -3.95, 0.96),
        (pod_x - 0.44, -4.55, 0.96),
        (pod_x + 0.44, -4.55, 0.96),
        (pod_x + 0.92, -3.95, 0.96),
        (pod_x + 1.12, -2.35, 0.96),
    ]
    for i in range(5):
        append_beveled_pane(bm_glass, yt_bot[i], yt_bot[i + 1], yt_top[i + 1], yt_top[i], thickness=0.055, bevel=0.01)
    for i in range(6):
        add_frame_mullion(bm_mech, yt_bot[i], yt_top[i], radius=0.068)
    for i in range(5):
        add_frame_mullion(bm_mech, yt_bot[i], yt_bot[i + 1], radius=0.062)
        add_frame_mullion(bm_mech, yt_top[i], yt_top[i + 1], radius=0.062)

    # -----------------------------------------------------------------------
    # 3. Real 3D Sculpted Dorsal AND Ventral Twin-Barrel Heavy Laser Turret Cupolas
    # -----------------------------------------------------------------------
    dorsal_turret_pt, dorsal_muzzles = add_turret_cupola(
        bm_hull,
        bm_mech,
        bm_crimson,
        base_center=(0.0, -0.25, 1.66),
        up_dir=(0.0, 0.0, 1.0),
        aim_dir=(0.0, -1.0, 0.0),
        scale=1.12,
        twin=True,
        barrel_len=2.85,
    )

    rear_turret_pt, ventral_muzzles = add_turret_cupola(
        bm_hull,
        bm_mech,
        bm_crimson,
        base_center=(0.0, -0.25, -1.56),
        up_dir=(0.0, 0.0, -1.0),
        aim_dir=(0.0, -1.0, 0.0),
        scale=1.12,
        twin=True,
        barrel_len=2.85,
    )

    # 2 forward cannon muzzles aligned cleanly to dorsal & ventral turret gun tips!
    cannon_pts = [dorsal_muzzles[0], ventral_muzzles[1]]

    # -----------------------------------------------------------------------
    # 4. Recessed Louvered Stern Sublight Engine Bank (4 Glowing Cyan Thruster Bells!)
    # -----------------------------------------------------------------------
    # Recessed armored backing bulkhead (stops at Y = 8.00 so all 4 thruster throats are 100% open!)
    lib.append_beveled_box(bm_mech, (0.0, 7.55, 0.05), (8.45, 0.90, 1.56), bevel=0.08)
    # Upper & lower overhanging armored stern cowling lips framing the recessed engine bank
    lib.append_beveled_box(bm_hull, (0.0, 8.35, 0.88), (8.65, 1.85, 0.34), bevel=0.07)
    lib.append_beveled_box(bm_hull, (0.0, 8.35, -0.78), (8.65, 1.85, 0.34), bevel=0.07)
    # 5 vertical armored divider bulkheads framing the 4 engine bays
    for bx in (-4.12, -2.06, 0.0, 2.06, 4.12):
        lib.append_beveled_box(bm_mech, (bx, 8.48, 0.05), (0.28, 1.55, 1.50), bevel=0.04)
    # Recessed horizontal exhaust deflector louver trim bars along the outer cowling lips
    for lz in (-0.58, 0.68):
        lib.append_beveled_box(bm_crimson, (0.0, 9.12, lz), (8.25, 0.16, 0.09), bevel=0.02)

    engine_pts = []
    for ex, ey in [(-3.09, 8.05), (-1.03, 8.22), (1.03, 8.22), (3.09, 8.05)]:
        ep = add_ilm_hollow_nozzle(
            bm_mech,
            bm_glow,
            center=(ex, ey, 0.05),
            radius=0.65,
            length=1.16,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            petal_count=8,
            inner_cone=True,
        )
        engine_pts.append(ep)

    # Finalize mesh objects
    finalize_part("YT2400_Hull", bm_hull, mat_hull, uv_scale=0.15, smooth_deg=38.0)
    finalize_part("YT2400_CrimsonTrim", bm_crimson, mat_crimson, uv_scale=0.16, smooth_deg=35.0)
    finalize_part("YT2400_Mech", bm_mech, mat_mech, uv_scale=0.20, smooth_deg=34.0)
    finalize_part("YT2400_CanopyGlass", bm_glass, mat_glass, uv_scale=0.25, smooth_deg=24.0)
    finalize_part("YT2400_EngineGlow", bm_glow, mat_glow, uv_scale=0.25, smooth_deg=40.0)
    finalize_part("YT2400_BridgeMFD", bm_dash, mat_dash, uv_scale=0.25, smooth_deg=30.0)

    # Articulated 2-phase LandingGear (wide tripod clear of the ventral turret!)
    lib.build_articulated_landing_gear(
        None,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -5.65, -1.16),
        left_pt=(5.15, 4.35, -1.16),
        right_pt=(-5.15, 4.35, -1.16),
        ground_z=-3.38,
        pad_scale=1.55,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "yt2400.glb")
    out_meta = os.path.join(meta_dir, "yt2400.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# SHIP 3: E-WING (New Republic FreiTek E-Wing Escort Starfighter)
# ===========================================================================

def build_ewing(repo_root, meta_dir, tex_size=2048):
    lib.clear_scene()

    # 2K PBR Materials: New Republic weathered off-white, slate-grey & crimson stripes
    mat_hull = lib.make_pbr_hull_material(
        "EWing_OffWhiteHull",
        base_rgb=(0.76, 0.75, 0.71),
        accent_rgb=(0.62, 0.15, 0.15),
        metallic=0.18,
        roughness=0.46,
        weather=0.44,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=301,
    )
    mat_slate = lib.make_pbr_hull_material(
        "EWing_SlateArmor",
        base_rgb=(0.36, 0.40, 0.45),
        metallic=0.28,
        roughness=0.48,
        weather=0.48,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=311,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "EWing_CrimsonStripe",
        base_rgb=(0.62, 0.14, 0.15),
        metallic=0.16,
        roughness=0.46,
        weather=0.42,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=323,
    )
    mat_mech = lib.make_pbr_hull_material(
        "EWing_Gunmetal",
        base_rgb=(0.22, 0.23, 0.26),
        metallic=0.64,
        roughness=0.40,
        weather=0.46,
        panel_scale=11,
        style="gunmetal",
        size=tex_size,
        seed=337,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.14), alpha=0.38)
    mat_glow = lib.make_emissive_material("EWing_PinkAmberIon", rgb=(1.0, 0.36, 0.42), strength=5.4)
    mat_dash = lib.make_emissive_material("EWing_CockpitR7Cyan", rgb=(0.20, 0.88, 1.0), strength=3.2)

    bm_hull = bmesh.new()
    bm_slate = bmesh.new()
    bm_crimson = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. Razor-Sleek Arrowhead Fuselage (~11.4m length: Y = -5.70 to +5.25)
    # -----------------------------------------------------------------------
    fuse_stations = [
        (-5.70, -0.06, 0.08, 0.06, 0.88, 0.15),
        (-5.25, -0.05, 0.22, 0.16, 0.84, 0.20),
        (-4.35, -0.02, 0.42, 0.28, 0.78, 0.24),
        (-3.15,  0.02, 0.62, 0.38, 0.76, 0.28),
        (-1.85,  0.06, 0.78, 0.48, 0.76, 0.30),
        (-0.55,  0.10, 0.88, 0.56, 0.78, 0.32),
        ( 0.85,  0.12, 0.94, 0.58, 0.78, 0.32),
        ( 2.25,  0.12, 0.92, 0.56, 0.80, 0.30),
        ( 3.65,  0.10, 0.84, 0.50, 0.82, 0.26),
        ( 4.65,  0.08, 0.68, 0.42, 0.86, 0.22),
        ( 5.05,  0.08, 0.44, 0.30, 0.90, 0.18),
    ]
    f_rings = [lib.ellipse_ring(y, 0.0, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for y, cz, rx, rz, se, fb in fuse_stations]
    lib.add_loft(bm_hull, f_rings, cap_start=True, cap_end=True)

    # Nose cone armored sensor cap & forward scanner array
    lib.append_cylinder(bm_slate, (0.0, -5.62, -0.06), (0.0, -5.82, -0.06), 0.10, 0.035, segs=24, bevel=0.01)

    # Sleek arrowhead nose flank chines, crimson squadron stripes & slate dorsal panels
    for s in (-1.0, 1.0):
        # Lateral arrowhead nose cheek chine
        lib.append_beveled_box(bm_slate, (s * 0.52, -3.35, 0.00), (0.24, 3.10, 0.26), bevel=0.04, rot_euler=(0.02, 0.0, s * 0.14))
        # Crimson squadron stripe along nose flanks
        lib.append_beveled_box(bm_crimson, (s * 0.66, -2.55, 0.16), (0.14, 2.85, 0.14), bevel=0.02, rot_euler=(0.02, 0.0, s * 0.12))
        # Aft fuselage shoulder armor plate
        lib.append_beveled_box(bm_slate, (s * 0.82, 2.35, 0.28), (0.34, 3.15, 0.36), bevel=0.05, rot_euler=(0.0, s * -0.18, 0.0))

    # Forward dorsal armor deck panels & chin cooling intake vent
    lib.append_beveled_box(bm_slate, (0.0, -3.10, 0.38), (0.64, 1.95, 0.12), bevel=0.03, rot_euler=(0.06, 0.0, 0.0))
    lib.append_beveled_box(bm_crimson, (0.0, -4.35, 0.24), (0.42, 0.95, 0.10), bevel=0.02, rot_euler=(0.08, 0.0, 0.0))
    lib.append_beveled_box(bm_mech, (0.0, -2.15, -0.44), (0.58, 1.45, 0.22), bevel=0.04)
    # Aft fuselage stern auxiliary thruster & heat radiator grille
    lib.append_beveled_box(bm_mech, (0.0, 4.92, 0.08), (0.78, 0.42, 0.48), bevel=0.04)
    for k in range(4):
        lib.append_beveled_box(bm_slate, (0.0, 5.12, -0.06 + k * 0.10), (0.64, 0.08, 0.04), bevel=0.008, segs=1)

    # -----------------------------------------------------------------------
    # 2. Curved Canopy Dome + Visible Pilot Interior (EXT_CanopyGlass)
    # -----------------------------------------------------------------------
    # Canopy sill coaming collar (clears upper fuselage loft cleanly!)
    lib.append_beveled_box(bm_slate, (0.0, -0.25, 0.64), (1.38, 2.95, 0.16), bevel=0.04)
    lib.add_cockpit_interior_and_canopy(
        bm_slate,
        bm_mech,
        bm_glass,
        bm_dash,
        center=(0.0, -0.25, 0.70),
        rx=0.60,
        ry=1.38,
        rz=0.54,
        style="fighter",
    )
    # Extra cockpit details: side consoles & pilot shoulder pads
    for s in (-1.0, 1.0):
        lib.append_beveled_box(bm_mech, (s * 0.38, -0.35, 0.72), (0.14, 1.15, 0.18), bevel=0.02, segs=1)
        lib.append_beveled_box(bm_dash, (s * 0.34, -0.45, 0.82), (0.07, 0.55, 0.04), bevel=0.005, segs=1)

    # -----------------------------------------------------------------------
    # 3. Recessed R7 Astromech Socket & Separate AstromechDome Hierarchy
    # -----------------------------------------------------------------------
    astro_pos = Vector((0.0, 2.05, 0.64))
    # Recessed circular gunmetal socket collar in dorsal spine
    sock_prof = [
        (0.00, 0.48),
        (0.14, 0.46),
        (0.16, 0.39),
        (-0.08, 0.38),
        (-0.10, 0.46),
    ]
    append_revolved_ring(bm_mech, astro_pos - Vector((0, 0, 0.06)), (0.0, 0.0, 1.0), sock_prof, segs=32)

    # Dedicated AstromechDome parent empty at socket center so Godot can rotate R7 head!
    astro_root = lib.make_empty("AstromechDome", parent=None, location=astro_pos)
    bm_r7_body = bmesh.new()
    bm_r7_trim = bmesh.new()
    bm_r7_eye = bmesh.new()
    # R7 beveled upper dome + cylindrical neck base
    lib.append_cylinder(bm_r7_body, (0.0, 0.0, -0.10), (0.0, 0.0, 0.06), 0.36, 0.36, segs=32)
    lib.append_sphere(bm_r7_body, (0.0, 0.0, 0.04), 0.36, 0.36, 0.34, segs=32, rings=16)
    # Signature FreiTek R7 triangular-faceted forehead visor & crimson trim panels
    lib.append_beveled_box(bm_r7_trim, (0.0, -0.26, 0.18), (0.28, 0.16, 0.18), bevel=0.025, rot_euler=(0.42, 0.0, 0.0))
    for k in range(6):
        ang = math.radians(60.0 + k * 48.0)
        lib.append_beveled_box(
            bm_r7_trim,
            (math.sin(ang) * 0.31, -math.cos(ang) * 0.31, 0.14),
            (0.14, 0.06, 0.12),
            bevel=0.012,
            rot_euler=(0.0, 0.0, -ang),
            segs=1,
        )
    # Glowing R7 photoreceptor eye lens
    lib.append_cylinder(bm_r7_eye, (0.0, -0.32, 0.20), (0.0, -0.38, 0.22), 0.072, 0.065, segs=24)
    finalize_part("AstromechDome_Shell", bm_r7_body, mat_hull, parent=astro_root, uv_scale=0.35, smooth_deg=42.0)
    finalize_part("AstromechDome_Trim", bm_r7_trim, mat_crimson, parent=astro_root, uv_scale=0.35, smooth_deg=32.0)
    finalize_part("AstromechDome_Eye", bm_r7_eye, mat_dash, parent=astro_root, uv_scale=0.35, smooth_deg=36.0)

    # -----------------------------------------------------------------------
    # 4. Angled Downward-Canting Outboard Wings + Mid-Wing Engine Nacelles + 3 Cannons!
    # -----------------------------------------------------------------------
    engine_pts = []
    cannon_pts = []
    for side in (1.0, -1.0):
        # Inner horizontal stub wing linking fuselage to engine nacelle (X = 0.85 to 2.10)
        u_in = Vector((side, 0.0, 0.0))
        v_in = Vector((0.0, 1.0, 0.0))
        w_in = Vector((0.0, 0.0, 1.0))
        in_origin = (side * 0.80, 0.0, 0.08)
        in_poly = [(0.00, 0.55), (1.35, 1.05), (1.35, 3.85), (0.00, 4.15)]
        append_oriented_prism(bm_hull, in_poly, -0.14, 0.14, in_origin, u_in, v_in, w_in, bevel=0.04)
        append_oriented_prism(bm_slate, [(0.25, 1.25), (1.10, 1.55), (1.10, 3.55), (0.25, 3.65)], 0.13, 0.18, in_origin, u_in, v_in, w_in, bevel=0.015)

        # Twin High-Detail Cylindrical Sublight Engine Nacelles at X = +/- 2.08 (MID-WING!)
        nac_x = side * 2.08
        nac_z = 0.08
        # Main ribbed cylindrical engine nacelle barrel (Y = +0.55 to +4.55)
        lib.append_cylinder(bm_hull, (nac_x, 0.65, nac_z), (nac_x, 4.45, nac_z), 0.55, 0.53, segs=32, bevel=0.04)
        # Beveled metallic clamping bands & crimson stripe band
        lib.append_cylinder(bm_crimson, (nac_x, 1.35, nac_z), (nac_x, 2.05, nac_z), 0.57, 0.57, segs=32, bevel=0.025)
        lib.append_cylinder(bm_slate, (nac_x, 3.35, nac_z), (nac_x, 3.95, nac_z), 0.57, 0.56, segs=32, bevel=0.025)
        for y_rib in (0.95, 2.45, 3.15, 4.25):
            lib.append_cylinder(bm_mech, (nac_x, y_rib - 0.06, nac_z), (nac_x, y_rib + 0.06, nac_z), 0.59, 0.59, segs=32, bevel=0.015)

        # Forward HOLLOW engine intake cowling ring + recessed turbine intake fan blades!
        intake_prof = [
            (0.00, 0.56),
            (-0.42, 0.58),
            (-0.62, 0.52),
            (-0.64, 0.45),
            (-0.40, 0.42),
            (-0.08, 0.44),
        ]
        append_revolved_ring(bm_slate, (nac_x, 0.68, nac_z), (0.0, 1.0, 0.0), intake_prof, segs=32)
        # Intake central spinner cone & compressor blades
        lib.append_cylinder(bm_mech, (nac_x, 0.55, nac_z), (nac_x, 0.18, nac_z), 0.16, 0.04, segs=24, bevel=0.01)
        for k in range(8):
            ang = (2.0 * math.pi * k) / 8.0
            rad_d = Vector((math.cos(ang), 0.0, math.sin(ang)))
            tan_d = Vector((-math.sin(ang), 0.0, math.cos(ang)))
            append_oriented_box(
                bm_mech,
                Vector((nac_x, 0.44, nac_z)) + rad_d * 0.28,
                (0.28, 0.03, 0.09),
                rad_d,
                tan_d,
                Vector((0, 1, 0)),
                bevel=0.005,
                segs=1,
            )

        # Rear recessed glowing pink-red/amber exhaust nozzle!
        ep = add_ilm_hollow_nozzle(
            bm_mech,
            bm_glow,
            center=(nac_x, 4.42, nac_z),
            radius=0.47,
            length=0.92,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            petal_count=8,
            inner_cone=True,
        )
        engine_pts.append(ep)

        # Angled DOWNWARD-CANTING Outboard Wing (anhedral ~22 deg, X = 2.08 out to 4.58!)
        u_out = Vector((side * 0.927, 0.0, -0.375)).normalized()
        v_out = Vector((0.0, 1.0, 0.0))
        w_out = Vector((side * 0.375, 0.0, 0.927)).normalized()
        out_origin = (side * 2.18, 0.0, 0.04)

        out_poly = [
            (0.00, 1.15),
            (2.62, 1.75),
            (2.62, 3.65),
            (1.95, 4.05),
            (0.00, 3.90),
        ]
        append_oriented_prism(bm_hull, out_poly, -0.11, 0.11, out_origin, u_out, v_out, w_out, bevel=0.032)

        # Outboard crimson squadron stripe & slate-grey panel plates
        stripe_poly = [(0.35, 1.55), (2.25, 1.98), (2.25, 2.55), (0.35, 2.25)]
        append_oriented_prism(bm_crimson, stripe_poly, 0.10, 0.145, out_origin, u_out, v_out, w_out, bevel=0.012)
        append_oriented_prism(bm_crimson, stripe_poly, -0.145, -0.10, out_origin, u_out, v_out, w_out, bevel=0.012)

        slate_poly = [(0.35, 2.68), (2.25, 2.75), (2.15, 3.55), (0.35, 3.55)]
        append_oriented_prism(bm_slate, slate_poly, 0.10, 0.145, out_origin, u_out, v_out, w_out, bevel=0.012)

        # Leading-edge metal reinforcement cuff
        cuff_poly = [(0.00, 1.06), (2.60, 1.66), (2.52, 1.92), (0.00, 1.38)]
        append_oriented_prism(bm_mech, cuff_poly, -0.09, 0.09, out_origin, u_out, v_out, w_out, bevel=0.02)

        # Outer Wingtip Weapon Pod Housing (located cleanly at OUTER WINGTIPS!)
        tip_center = Vector(out_origin) + u_out * 2.66 + v_out * 2.55
        append_oriented_box(bm_slate, tip_center, (0.36, 2.15, 0.34), u_out, v_out, w_out, bevel=0.05)
        append_oriented_box(bm_crimson, tip_center + w_out * 0.18, (0.24, 1.45, 0.08), u_out, v_out, w_out, bevel=0.015)

        # Wingtip Heavy Laser Cannon (2 of 3 cannons: OUTER WINGTIPS, NOT engine intakes!)
        gun_base = tip_center - Vector((0.0, 0.95, 0.0))
        muzzle_tip = lib.add_laser_cannon(bm_mech, gun_base, length=3.25, radius=0.068, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(muzzle_tip)

    # 3rd Iconic Heavy Laser Cannon: DORSAL ROOF CANNON mounted directly over the canopy spine!
    # Swept armored dorsal pylon rising behind the canopy
    pylon_poly = [(0.55, 0.66), (1.72, 0.66), (1.35, 1.54), (0.72, 1.54)]
    lib.append_prism_extrude(bm_slate, pylon_poly, -0.14, 0.14, bevel=0.03, axis="X")
    # Armored gun cradle shroud over the canopy spine (cleanly clears canopy top at Z~1.31!)
    lib.append_beveled_box(bm_hull, (0.0, 0.82, 1.52), (0.36, 1.35, 0.28), bevel=0.05)
    lib.append_beveled_box(bm_crimson, (0.0, 0.92, 1.66), (0.22, 0.88, 0.08), bevel=0.015)
    # Dorsal roof heavy laser cannon firing forward cleanly above the canopy dome!
    dorsal_gun_tip = lib.add_laser_cannon(
        bm_mech,
        base_pos=(0.0, 0.55, 1.52),
        length=3.15,
        radius=0.072,
        dir_vec=(0.0, -1.0, 0.0),
    )
    cannon_pts.append(dorsal_gun_tip)

    # Finalize mesh objects
    finalize_part("EWing_Hull", bm_hull, mat_hull, uv_scale=0.24, smooth_deg=38.0)
    finalize_part("EWing_SlateArmor", bm_slate, mat_slate, uv_scale=0.24, smooth_deg=35.0)
    finalize_part("EWing_CrimsonStripe", bm_crimson, mat_crimson, uv_scale=0.24, smooth_deg=34.0)
    finalize_part("EWing_Mech", bm_mech, mat_mech, uv_scale=0.28, smooth_deg=34.0)
    finalize_part("EWing_CanopyGlass", bm_glass, mat_glass, uv_scale=0.30, smooth_deg=44.0)
    finalize_part("EWing_EngineGlow", bm_glow, mat_glow, uv_scale=0.30, smooth_deg=40.0)
    finalize_part("EWing_CockpitMFD", bm_dash, mat_dash, uv_scale=0.30, smooth_deg=30.0)

    # Articulated 2-phase LandingGear (clears downward-canting wingtips cleanly!)
    lib.build_articulated_landing_gear(
        None,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -3.35, -0.34),
        left_pt=(2.08, 2.25, -0.38),
        right_pt=(-2.08, 2.25, -0.38),
        ground_z=-1.75,
        pad_scale=0.92,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "e-wing.glb")
    out_meta = os.path.join(meta_dir, "ewing.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        meta_out_json=out_meta,
    )


# ===========================================================================
# SHIP 4: SENTINEL-CLASS LANDING CRAFT (Imperial Troop Lander)
# ===========================================================================

def build_sentinel_shuttle(repo_root, meta_dir, tex_size=2048):
    lib.clear_scene()

    # 2K PBR Materials: Imperial light-grey, charcoal armor trim & dark gunmetal
    mat_hull = lib.make_pbr_hull_material(
        "Sentinel_ImperialGrey",
        base_rgb=(0.68, 0.70, 0.72),
        metallic=0.22,
        roughness=0.46,
        weather=0.38,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=401,
    )
    mat_charcoal = lib.make_pbr_hull_material(
        "Sentinel_CharcoalTrim",
        base_rgb=(0.25, 0.27, 0.30),
        metallic=0.38,
        roughness=0.48,
        weather=0.42,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=413,
    )
    mat_mech = lib.make_pbr_hull_material(
        "Sentinel_Gunmetal",
        base_rgb=(0.18, 0.19, 0.22),
        metallic=0.64,
        roughness=0.42,
        weather=0.45,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=429,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.10), alpha=0.40)
    mat_glow = lib.make_emissive_material("Sentinel_CyanIon", rgb=(0.25, 0.88, 1.0), strength=5.4)
    mat_dash = lib.make_emissive_material("Sentinel_ImperialMFD", rgb=(0.22, 0.92, 0.62), strength=2.8)

    bm_hull = bmesh.new()
    bm_char = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. Heavily Armored Wide Troop-Lander Hull (~20m long, wider & beefier than Lambda!)
    # -----------------------------------------------------------------------
    def _trapezoid_ring(y_pos, w_bot, w_top, z_bot, z_mid, z_top):
        """24-pt chamfered Imperial octagonal-trapezoid fuselage cross section."""
        corners = [
            ( w_bot * 0.86, z_bot),
            ( w_bot,        z_bot + 0.25),
            ( w_bot * 1.04, z_mid),
            ( w_top,        z_top - 0.24),
            ( w_top * 0.84, z_top),
            (-w_top * 0.84, z_top),
            (-w_top,        z_top - 0.24),
            (-w_bot * 1.04, z_mid),
            (-w_bot,        z_bot + 0.25),
            (-w_bot * 0.86, z_bot),
        ]
        # Subdivide each segment to 20 smooth-beveled perimeter points
        pts = []
        n = len(corners)
        for i in range(n):
            a = corners[i]
            b = corners[(i + 1) % n]
            pts.append((a[0], y_pos, a[1]))
            pts.append((0.5 * (a[0] + b[0]), y_pos, 0.5 * (a[1] + b[1])))
        return pts

    hull_specs = [
        (-7.20, 2.05, 1.65, -1.65, -0.45, 0.55),
        (-4.80, 2.95, 2.35, -1.78, -0.35, 1.45),
        (-2.20, 3.35, 2.65, -1.82, -0.25, 2.28),
        ( 1.20, 3.45, 2.72, -1.82, -0.20, 2.38),
        ( 4.80, 3.40, 2.68, -1.80, -0.20, 2.36),
        ( 7.60, 3.18, 2.52, -1.74, -0.20, 2.24),
        ( 9.25, 2.85, 2.28, -1.62, -0.20, 2.04),
    ]
    loft_rings = [_trapezoid_ring(*spec) for spec in hull_specs]
    lib.add_loft(bm_hull, loft_rings, cap_start=True, cap_end=True)

    # Sloped Forward Assault-Ramp Prow lofted seamlessly from nose chin to troop-lander belly!
    prow_specs = [
        (-9.45, 1.48, 1.52, -0.25,  0.10, 0.44),
        (-8.35, 1.78, 1.58, -1.02, -0.22, 0.49),
        (-7.10, 2.08, 1.66, -1.66, -0.45, 0.56),
    ]
    prow_loft = [_trapezoid_ring(*spec) for spec in prow_specs]
    lib.add_loft(bm_hull, prow_loft, cap_start=True, cap_end=True)

    # Heavy beveled assault-ramp hatch door, tread ribs & flanking hydraulic rams
    lib.append_beveled_box(bm_char, (0.0, -8.38, -0.96), (2.55, 2.35, 0.22), bevel=0.05, rot_euler=(-0.54, 0.0, 0.0))
    for k in range(5):
        t_k = (k - 2.0) * 0.36
        lib.append_beveled_box(
            bm_mech,
            (0.0, -8.40 + t_k * 0.86, -1.04 - t_k * 0.51),
            (2.10, 0.12, 0.10),
            bevel=0.02,
            rot_euler=(-0.54, 0.0, 0.0),
            segs=1,
        )
    for s in (-1.0, 1.0):
        lib.append_cylinder(bm_mech, (s * 1.52, -7.25, -1.42), (s * 1.38, -9.20, -0.32), 0.12, 0.09, segs=24, bevel=0.02)
        lib.append_beveled_box(bm_hull, (s * 1.92, -8.25, -0.35), (0.58, 2.35, 0.95), bevel=0.09, rot_euler=(-0.38, 0.0, s * -0.14))

    # Troop-bay heavy flank armor plates, recessed troop hatches & dorsal spine greebles
    for s in (-1.0, 1.0):
        for y_pl in (-1.6, 1.2, 4.0, 6.4):
            lib.append_beveled_box(bm_hull, (s * 3.38, y_pl, 0.25), (0.36, 2.25, 1.75), bevel=0.07, rot_euler=(0.0, s * -0.18, 0.0))
            lib.append_beveled_box(bm_char, (s * 3.52, y_pl, 0.85), (0.18, 1.65, 0.42), bevel=0.03, rot_euler=(0.0, s * -0.18, 0.0))
        # Lateral armored troop bay door frames & ventilation louvers
        lib.append_beveled_box(bm_mech, (s * 3.45, 2.6, -0.68), (0.28, 2.65, 0.92), bevel=0.04)

    # Dorsal troop-bay spine armor ridge & sensor blisters
    lib.append_beveled_box(bm_char, (0.0, 2.8, 2.46), (2.45, 9.8, 0.28), bevel=0.06)
    for y_g in (-0.8, 1.6, 4.2, 6.6):
        lib.append_beveled_box(bm_mech, (0.0, y_g, 2.66), (1.35, 1.35, 0.24), bevel=0.04)
    # Ventral belly reinforcement keels & repulsor domes
    lib.append_beveled_box(bm_char, (0.0, 1.5, -1.88), (3.45, 10.6, 0.24), bevel=0.06)
    for y_r in (-1.8, 2.4, 5.8):
        lib.append_cylinder(bm_mech, (0.0, y_r, -1.94), (0.0, y_r, -2.14), 0.72, 0.56, segs=28, bevel=0.04)

    # -----------------------------------------------------------------------
    # 2. Armored Stepped Forward Imperial Bridge (Beveled EXT_CanopyGlass Slit Viewports)
    # -----------------------------------------------------------------------
    # Stepped forward cockpit nose hood protruding above the assault ramp
    hood_poly = [(-1.55, -9.45), (1.55, -9.45), (2.35, -4.40), (-2.35, -4.40)]
    lib.append_prism_extrude(bm_hull, hood_poly, 0.35, 1.12, bevel=0.11, axis="Z")
    # Heavy overhanging armored Imperial eyebrow roof visor
    brow_poly = [(-1.38, -8.35), (1.38, -8.35), (2.25, -3.55), (-2.25, -3.55)]
    lib.append_prism_extrude(bm_hull, brow_poly, 1.92, 2.52, bevel=0.12, axis="Z")
    lib.append_beveled_box(bm_char, (0.0, -6.45, 2.56), (2.35, 3.45, 0.18), bevel=0.04)

    # Recessed Imperial dual-pilot bridge interior visible through the slit viewports
    add_multi_seat_bridge_interior(bm_mech, bm_dash, (0.0, -6.65, 1.52), width=2.85, depth=2.65, height=0.84, dual=True)

    # 5 menacing beveled Imperial slit viewport panes (center, 2 angled front-quarter, 2 side cheek)
    s_bot = [
        (-2.12, -4.65, 1.14),
        (-1.82, -7.25, 1.14),
        (-0.88, -8.45, 1.14),
        ( 0.88, -8.45, 1.14),
        ( 1.82, -7.25, 1.14),
        ( 2.12, -4.65, 1.14),
    ]
    s_top = [
        (-1.94, -4.45, 1.92),
        (-1.62, -6.75, 1.92),
        (-0.76, -7.85, 1.92),
        ( 0.76, -7.85, 1.92),
        ( 1.62, -6.75, 1.92),
        ( 1.94, -4.45, 1.92),
    ]
    for i in range(5):
        append_beveled_pane(bm_glass, s_bot[i], s_bot[i + 1], s_top[i + 1], s_top[i], thickness=0.06, bevel=0.01)
    for i in range(6):
        add_frame_mullion(bm_char, s_bot[i], s_top[i], radius=0.085)
    for i in range(5):
        add_frame_mullion(bm_char, s_bot[i], s_bot[i + 1], radius=0.075)
        add_frame_mullion(bm_char, s_top[i], s_top[i + 1], radius=0.075)

    # -----------------------------------------------------------------------
    # 3. Iconic TWIN Tall Beveled Dorsal Stabilizer Fins
    # -----------------------------------------------------------------------
    for side in (1.0, -1.0):
        # Twin dorsal fins rising from Port & Starboard upper shoulders (slight 3 deg outward cant)
        u_dfin = Vector((side * 0.055, 0.0, 0.9985)).normalized()
        v_dfin = Vector((0.0, 1.0, 0.0))
        w_dfin = Vector((side * 0.9985, 0.0, -0.055)).normalized()
        dfin_origin = (side * 2.10, 0.0, 2.22)

        # Heavy armored fin root plinth
        lib.append_beveled_box(bm_char, (side * 2.12, 3.85, 2.42), (0.86, 9.65, 0.56), bevel=0.08)

        # Main tall dorsal stabilizer blade (height ~9.1m -> top at Z ~ +11.3m!)
        dfin_poly = [
            (0.00, -1.15),
            (9.10,  4.45),
            (9.10,  7.65),
            (6.80,  8.85),
            (0.00,  8.95),
        ]
        append_oriented_prism(bm_hull, dfin_poly, -0.22, 0.22, dfin_origin, u_dfin, v_dfin, w_dfin, bevel=0.055)

        # Recessed multi-layered Imperial panel plates & charcoal rib spars on both fin faces
        p_in1 = [(0.95, 0.75), (4.65, 3.15), (4.65, 7.65), (0.95, 7.85)]
        p_in2 = [(5.15, 3.55), (8.35, 5.25), (8.35, 7.35), (5.15, 7.55)]
        for sp in (p_in1, p_in2):
            append_oriented_prism(bm_hull, sp, 0.20, 0.27, dfin_origin, u_dfin, v_dfin, w_dfin, bevel=0.02)
            append_oriented_prism(bm_hull, sp, -0.27, -0.20, dfin_origin, u_dfin, v_dfin, w_dfin, bevel=0.02)

        # Leading-edge armored spine & twin top comms blades
        df_lead = [(0.00, -1.25), (9.15, 4.38), (8.85, 4.88), (0.00, -0.45)]
        append_oriented_prism(bm_char, df_lead, -0.18, 0.18, dfin_origin, u_dfin, v_dfin, w_dfin, bevel=0.04)
        top_tip = Vector(dfin_origin) + u_dfin * 9.05 + v_dfin * 5.25
        lib.append_cylinder(bm_mech, top_tip, top_tip + Vector((0.0, -1.65, 0.0)), 0.085, 0.032, segs=24)

    # -----------------------------------------------------------------------
    # 4. 2 Cleanly Hinged Folding Lower Wings (Parented to WingLeft & WingRight!)
    # -----------------------------------------------------------------------
    for side, piv_name in ((1.0, "WingLeft"), (-1.0, "WingRight")):
        hinge_pos = (side * 3.35, 1.85, -0.52)
        # Fixed hull-side mechanical hinge drum cuff
        lib.append_cylinder(bm_mech, (side * 3.22, -1.85, -0.52), (side * 3.22, 5.65, -0.52), 0.64, 0.62, segs=28, bevel=0.05)

        wing_piv = lib.make_empty(piv_name, parent=None, location=hinge_pos)
        bm_wh = bmesh.new()
        bm_wc = bmesh.new()
        bm_wm = bmesh.new()

        # Local hinge axle barrel rotating with the wing
        lib.append_cylinder(bm_wm, (0.0, -3.55, 0.0), (0.0, 3.85, 0.0), 0.48, 0.46, segs=28, bevel=0.04)

        # Deployed flight stance: outward and downward at ~24 deg anhedral (total span ~24.8m!)
        u_fw = Vector((side * 0.914, 0.0, -0.406)).normalized()
        v_fw = Vector((0.0, 1.0, 0.0))
        w_fw = Vector((side * 0.406, 0.0, 0.914)).normalized()

        # Main beveled folding wing slab (local span = 9.95m -> world X = +/- 12.44m!)
        fw_poly = [
            (0.15, -3.75),
            (9.95, -0.95),
            (9.95,  2.85),
            (7.85,  3.75),
            (0.15,  4.35),
        ]
        append_oriented_prism(bm_wh, fw_poly, -0.22, 0.22, (0.0, 0.0, 0.0), u_fw, v_fw, w_fw, bevel=0.055)

        # Layered Imperial armor plates on upper & lower folding wing faces
        fw_p1 = [(1.15, -2.55), (5.25, -1.25), (5.25, 3.25), (1.15, 3.55)]
        fw_p2 = [(5.75, -1.10), (9.15, -0.35), (9.15, 2.55), (5.75, 3.05)]
        for fp in (fw_p1, fw_p2):
            append_oriented_prism(bm_wh, fp, 0.20, 0.28, (0.0, 0.0, 0.0), u_fw, v_fw, w_fw, bevel=0.022)
            append_oriented_prism(bm_wh, fp, -0.28, -0.20, (0.0, 0.0, 0.0), u_fw, v_fw, w_fw, bevel=0.022)

        # Charcoal leading-edge cuff, trailing flap bar & wingtip sensor pod
        fw_lead = [(0.15, -3.85), (9.95, -1.04), (9.75, -0.45), (0.15, -3.05)]
        append_oriented_prism(bm_wc, fw_lead, -0.18, 0.18, (0.0, 0.0, 0.0), u_fw, v_fw, w_fw, bevel=0.04)
        fw_flap = [(1.25, 3.65), (7.65, 3.15), (7.65, 3.85), (1.25, 4.42)]
        append_oriented_prism(bm_wm, fw_flap, -0.12, 0.12, (0.0, 0.0, 0.0), u_fw, v_fw, w_fw, bevel=0.025)

        # Wingtip sensor blister & twin micro-stabilizer fins
        wt_c = u_fw * 9.95 + v_fw * 0.95
        append_oriented_box(bm_wc, wt_c, (0.45, 3.45, 0.42), u_fw, v_fw, w_fw, bevel=0.06)

        finalize_part(piv_name + "_Hull", bm_wh, mat_hull, parent=wing_piv, uv_scale=0.15, smooth_deg=36.0)
        finalize_part(piv_name + "_Trim", bm_wc, mat_charcoal, parent=wing_piv, uv_scale=0.16, smooth_deg=34.0)
        finalize_part(piv_name + "_Mech", bm_wm, mat_mech, parent=wing_piv, uv_scale=0.20, smooth_deg=34.0)

    # -----------------------------------------------------------------------
    # 5. 2 Heavy Forward Wing-Root Twin Laser Cannons & Aft Defensive Tail Turret
    # -----------------------------------------------------------------------
    cannon_pts = []
    for side in (1.0, -1.0):
        # Armored gun sponson mounted cleanly on the fixed forward wing-root cheek
        spon_c = Vector((side * 3.42, -2.55, -0.35))
        lib.append_beveled_box(bm_char, spon_c, (0.95, 2.35, 0.88), bevel=0.11)
        lib.append_cylinder(bm_hull, spon_c + Vector((0, 0.95, 0)), spon_c + Vector((0, -1.25, 0)), 0.44, 0.36, segs=24, bevel=0.04)
        # Co-axial twin heavy laser cannons per side (2 wing-root twin mounts!)
        t_up = lib.add_laser_cannon(bm_mech, spon_c + Vector((0.0, -1.05,  0.16)), length=3.15, radius=0.088, dir_vec=(0.0, -1.0, 0.0))
        t_dn = lib.add_laser_cannon(bm_mech, spon_c + Vector((0.0, -1.05, -0.16)), length=3.15, radius=0.088, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(0.5 * (t_up + t_dn))

    # Aft Defensive Tail Turret mounted between the twin dorsal fins
    rear_turret_pt, _ = add_turret_cupola(
        bm_hull,
        bm_mech,
        bm_char,
        base_center=(0.0, 8.95, 1.45),
        up_dir=(0.0, 0.0, 1.0),
        aim_dir=(0.0, 1.0, 0.0),
        scale=0.88,
        twin=True,
        barrel_len=2.15,
    )

    # -----------------------------------------------------------------------
    # 6. Twin Recessed Glowing Cyan Rear Ion Thruster Banks
    # -----------------------------------------------------------------------
    # Recessed charcoal backing bulkhead (ends flush at Y = 9.25 so thruster glows are 100% open!)
    lib.append_beveled_box(bm_char, (0.0, 8.75, -0.25), (5.85, 1.00, 2.35), bevel=0.09)
    # Overhanging upper/lower armored cowling lips + center & outer vertical framing cheeks
    lib.append_beveled_box(bm_hull, (0.0, 9.60, 1.04), (6.15, 1.85, 0.34), bevel=0.07)
    lib.append_beveled_box(bm_hull, (0.0, 9.60, -1.54), (6.15, 1.85, 0.34), bevel=0.07)
    lib.append_beveled_box(bm_mech, (0.0, 9.65, -0.25), (0.48, 1.65, 2.26), bevel=0.05)
    for sx in (-2.94, 2.94):
        lib.append_beveled_box(bm_char, (sx, 9.65, -0.25), (0.36, 1.65, 2.42), bevel=0.05)

    engine_pts = []
    for side in (1.0, -1.0):
        ep = add_ilm_hollow_nozzle(
            bm_mech,
            bm_glow,
            center=(side * 1.56, 9.35, -0.25),
            radius=1.00,
            length=1.28,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=10,
            petal_count=10,
            inner_cone=True,
        )
        engine_pts.append(ep)

    # Finalize hull mesh objects
    finalize_part("Sentinel_Hull", bm_hull, mat_hull, uv_scale=0.14, smooth_deg=36.0)
    finalize_part("Sentinel_CharcoalTrim", bm_char, mat_charcoal, uv_scale=0.15, smooth_deg=34.0)
    finalize_part("Sentinel_Mech", bm_mech, mat_mech, uv_scale=0.20, smooth_deg=34.0)
    finalize_part("Sentinel_CanopyGlass", bm_glass, mat_glass, uv_scale=0.24, smooth_deg=24.0)
    finalize_part("Sentinel_EngineGlow", bm_glow, mat_glow, uv_scale=0.24, smooth_deg=40.0)
    finalize_part("Sentinel_BridgeMFD", bm_dash, mat_dash, uv_scale=0.24, smooth_deg=30.0)

    # Articulated 2-phase LandingGear (heavy armored troop-lander gear)
    lib.build_articulated_landing_gear(
        None,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -5.25, -1.68),
        left_pt=(2.48, 4.65, -1.68),
        right_pt=(-2.48, 4.65, -1.68),
        ground_z=-3.75,
        pad_scale=1.60,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "sentinel_shuttle.glb")
    out_meta = os.path.join(meta_dir, "sentinel_shuttle.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# SHIP 5: SCIMITAR (Episode I Darth Maul's Sith Infiltrator)
# ===========================================================================

def _build_scimitar_spherical_pod(bm_hull, bm_slate, bm_mech, bm_glass, bm_dash, center, radius=3.20):
    """
    Build the unmistakable 32-seg spherical aft command pod of the Sith Infiltrator
    with a TRUE recessed forward-upper curved viewport opening, closed curved smoked
    EXT_CanopyGlass wrap-around visor dome, curved gunmetal radial mullions, and
    Darth Maul's recessed Sith cockpit interior behind the glass!
    """
    c = Vector(center)
    R = float(radius)
    n_lon = 36   # 10 deg per azimuth step
    n_lat = 18   # 10 deg per elevation step (-90 to +90)

    def sphere_pt(r_val, lat_idx, lon_idx):
        phi = math.radians(-90.0 + 10.0 * lat_idx)
        theta = math.radians(-180.0 + 10.0 * lon_idx)
        # theta = 0 points straight Forward (-Y)!
        x = r_val * math.cos(phi) * math.sin(theta)
        y = -r_val * math.cos(phi) * math.cos(theta)
        z = r_val * math.sin(phi)
        return c + Vector((x, y, z))

    # Window cutout spans:
    #   lat_idx in [10, 14) -> elevation +10 deg to +50 deg (4 bands)
    #   lon_idx in [13, 23) -> azimuth -50 deg to +50 deg (10 bands centered on -Y Forward)
    def is_window_cell(li, lj):
        return (10 <= li < 14) and (13 <= lj < 23)

    # 1. Outer sculpted 36x18 spherical hull shell MINUS the recessed viewport opening
    tmp_sph = bmesh.new()
    v_bot = tmp_sph.verts.new(c + Vector((0.0, 0.0, -R)))
    v_top = tmp_sph.verts.new(c + Vector((0.0, 0.0,  R)))
    grid = {}
    for li in range(1, n_lat):
        for lj in range(n_lon):
            # Subtle recessed equatorial belt trench right at lat_idx == 9 (phi = 0)
            r_eff = R * 0.988 if (li == 9) else R
            grid[(li, lj)] = tmp_sph.verts.new(sphere_pt(r_eff, li, lj))

    # Bottom cap fan
    for lj in range(n_lon):
        ljn = (lj + 1) % n_lon
        try:
            tmp_sph.faces.new((v_bot, grid[(1, ljn)], grid[(1, lj)]))
        except ValueError:
            pass
    # Middle latitude quads (skipping the forward-upper viewport cutout!)
    for li in range(1, n_lat - 1):
        for lj in range(n_lon):
            if is_window_cell(li, lj):
                continue
            ljn = (lj + 1) % n_lon
            try:
                tmp_sph.faces.new((grid[(li, lj)], grid[(li, ljn)], grid[(li + 1, ljn)], grid[(li + 1, lj)]))
            except ValueError:
                pass
    # Top cap fan
    for lj in range(n_lon):
        ljn = (lj + 1) % n_lon
        try:
            tmp_sph.faces.new((grid[(n_lat - 1, lj)], grid[(n_lat - 1, ljn)], v_top))
        except ValueError:
            pass

    # Inward recessed viewport frame bezel stepping from R down to R - 0.34 around cutout perimeter
    r_in = R - 0.34
    perim_outer = []
    perim_inner = []
    # Bottom edge: li=10, lj=13..23
    for lj in range(13, 24):
        perim_outer.append(grid[(10, lj)])
        perim_inner.append(tmp_sph.verts.new(sphere_pt(r_in, 10, lj)))
    # Right (+X) edge: lj=23, li=11..14
    for li in range(11, 15):
        perim_outer.append(grid[(li, 23)])
        perim_inner.append(tmp_sph.verts.new(sphere_pt(r_in, li, 23)))
    # Top edge: li=14, lj=22..13
    for lj in range(22, 12, -1):
        perim_outer.append(grid[(14, lj)])
        perim_inner.append(tmp_sph.verts.new(sphere_pt(r_in, 14, lj)))
    # Left (-X) edge: lj=13, li=13..11
    for li in range(13, 10, -1):
        perim_outer.append(grid[(li, 13)])
        perim_inner.append(tmp_sph.verts.new(sphere_pt(r_in, li, 13)))

    np_len = len(perim_outer)
    for k in range(np_len):
        kn = (k + 1) % np_len
        try:
            tmp_sph.faces.new((perim_outer[k], perim_inner[k], perim_inner[kn], perim_outer[kn]))
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(tmp_sph, faces=tmp_sph.faces)
    lib._copy_bmesh_into(tmp_sph, bm_hull, 0)
    tmp_sph.free()

    # 2. Recessed Dark Sith Cockpit Interior Chamber strictly inside the R=3.20 sphere
    # Compact interior deck floor & curved-safe rear cockpit bulkhead (max dist <= 2.55 < R!)
    lib.append_beveled_box(bm_mech, (c.x, c.y - 0.82, c.z + 0.42), (3.05, 2.05, 0.22), bevel=0.04)
    lib.append_beveled_box(bm_mech, (c.x, c.y + 0.22, c.z + 1.24), (2.75, 0.24, 1.52), bevel=0.04)
    # Darth Maul's angular high-backed Sith command chair
    lib.append_beveled_box(bm_mech, (c.x, c.y - 0.68, c.z + 0.76), (0.90, 0.78, 0.26), bevel=0.05)
    lib.append_beveled_box(bm_mech, (c.x, c.y - 0.32, c.z + 1.42), (0.84, 0.22, 1.24), bevel=0.06, rot_euler=(-0.16, 0.0, 0.0))
    # Pilot hooded head & shoulders silhouette
    lib.append_sphere(bm_mech, (c.x, c.y - 0.58, c.z + 1.68), 0.32, 0.34, 0.38, segs=24, rings=14)
    # Curved Sith tactical flight console & crimson holoprojector displays
    for deg in (-30.0, -15.0, 0.0, 15.0, 30.0):
        ang = math.radians(deg)
        px = c.x + math.sin(ang) * 2.20
        py = c.y - math.cos(ang) * 2.20
        pz = c.z + 0.84
        lib.append_beveled_box(bm_mech, (px, py, pz), (0.58, 0.34, 0.38), bevel=0.03, rot_euler=(0.28, 0.0, -ang))
        lib.append_beveled_box(bm_dash, (px * 0.96, py + 0.08, pz + 0.13), (0.42, 0.05, 0.18), bevel=0.008, rot_euler=(0.35, 0.0, -ang))

    # 3. Closed Watertight Curved Smoked EXT_CanopyGlass Spherical Visor Dome
    tmp_gl = bmesh.new()
    r_g_out = R - 0.03
    r_g_in = R - 0.09
    g_out = {}
    g_in = {}
    for li in range(10, 15):
        for lj in range(13, 24):
            g_out[(li, lj)] = tmp_gl.verts.new(sphere_pt(r_g_out, li, lj))
            g_in[(li, lj)] = tmp_gl.verts.new(sphere_pt(r_g_in, li, lj))
    for li in range(10, 14):
        for lj in range(13, 23):
            try:
                tmp_gl.faces.new((g_out[(li, lj)], g_out[(li, lj + 1)], g_out[(li + 1, lj + 1)], g_out[(li + 1, lj)]))
                tmp_gl.faces.new((g_in[(li, lj)], g_in[(li + 1, lj)], g_in[(li + 1, lj + 1)], g_in[(li, lj + 1)]))
            except ValueError:
                pass
    # Stitch the 4 thin glass shell edges so it is a 100% closed watertight glass dome
    for lj in range(13, 23):
        tmp_gl.faces.new((g_out[(10, lj)], g_in[(10, lj)], g_in[(10, lj + 1)], g_out[(10, lj + 1)]))
        tmp_gl.faces.new((g_out[(14, lj + 1)], g_in[(14, lj + 1)], g_in[(14, lj)], g_out[(14, lj)]))
    for li in range(10, 14):
        tmp_gl.faces.new((g_out[(li + 1, 13)], g_in[(li + 1, 13)], g_in[(li, 13)], g_out[(li, 13)]))
        tmp_gl.faces.new((g_out[(li, 23)], g_in[(li, 23)], g_in[(li + 1, 23)], g_out[(li + 1, 23)]))
    bmesh.ops.recalc_face_normals(tmp_gl, faces=tmp_gl.faces)
    lib._copy_bmesh_into(tmp_gl, bm_glass, 0)
    tmp_gl.free()

    # 4. Iconic Curved Gunmetal Sith Viewport Mullions & Polar Armored Ring Trim
    r_mul = R + 0.02
    # Horizontal curved window frame arches at phi = +10, +38, +50 deg
    for li, rad_m in ((10, 0.085), (13, 0.055), (14, 0.090)):
        for lj in range(13, 23):
            add_frame_mullion(bm_mech, sphere_pt(r_mul, li, lj), sphere_pt(r_mul, li, lj + 1), radius=rad_m)
    # 4 vertical curved meridian mullions at theta = -50, -20, +20, +50 deg (unobstructed center visor!)
    for lj, rad_m in ((13, 0.085), (16, 0.068), (20, 0.068), (23, 0.085)):
        for li in range(10, 14):
            add_frame_mullion(bm_mech, sphere_pt(r_mul, li, lj), sphere_pt(r_mul, li + 1, lj), radius=rad_m)

    # Dorsal polar stealth sensor crown & equatorial armor collar rings on the sphere
    crown_prof = [
        (0.00, 1.55),
        (0.24, 1.42),
        (0.38, 1.05),
        (0.42, 0.65),
        (0.18, 0.58),
        (0.00, 1.15),
    ]
    append_revolved_ring(bm_slate, c + Vector((0.0, 0.0, R - 0.16)), (0.0, 0.0, 1.0), crown_prof, segs=32)
    # Equatorial armored reinforcement collar ribs around the rear hemisphere
    for deg in range(-150, 151, 30):
        if abs(deg) < 55:
            continue
        ang = math.radians(deg)
        rad_d = Vector((math.sin(ang), -math.cos(ang), 0.0))
        tan_d = Vector((math.cos(ang), math.sin(ang), 0.0))
        append_oriented_box(bm_slate, c + rad_d * (R + 0.02), (0.18, 0.72, 0.56), rad_d, tan_d, Vector((0, 0, 1)), bevel=0.03, segs=1)


def build_scimitar(repo_root, meta_dir, tex_size=2048):
    lib.clear_scene()

    # 2K PBR Materials: Sleek matte stealth dark-gunmetal & weathered charcoal-slate (ZERO chrome blowout!)
    mat_hull = lib.make_pbr_hull_material(
        "Scimitar_StealthArmor",
        base_rgb=(0.24, 0.26, 0.30),
        metallic=0.30,
        roughness=0.46,
        weather=0.42,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=501,
    )
    mat_slate = lib.make_pbr_hull_material(
        "Scimitar_CharcoalSlate",
        base_rgb=(0.17, 0.19, 0.22),
        metallic=0.34,
        roughness=0.50,
        weather=0.45,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=517,
    )
    mat_solar = lib.make_pbr_hull_material(
        "Scimitar_RadiatorSolar",
        base_rgb=(0.11, 0.12, 0.15),
        metallic=0.28,
        roughness=0.44,
        weather=0.25,
        panel_scale=6,
        style="tie_solar",
        size=tex_size,
        seed=529,
    )
    mat_mech = lib.make_pbr_hull_material(
        "Scimitar_DarkGunmetal",
        base_rgb=(0.15, 0.16, 0.19),
        metallic=0.56,
        roughness=0.44,
        weather=0.42,
        panel_scale=11,
        style="gunmetal",
        size=tex_size,
        seed=541,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.04, 0.07), alpha=0.44)
    mat_glow = lib.make_emissive_material("Scimitar_CrimsonIon", rgb=(1.0, 0.14, 0.12), strength=5.6)
    mat_dash = lib.make_emissive_material("Scimitar_SithHoloRed", rgb=(1.0, 0.26, 0.14), strength=3.2)

    bm_hull = bmesh.new()
    bm_slate = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # 1. Unmistakable Spherical 32-Seg+ Aft Command Pod (Y = +4.4, R = 3.20m)
    # -----------------------------------------------------------------------
    pod_center = Vector((0.0, 4.40, 0.35))
    _build_scimitar_spherical_pod(bm_hull, bm_slate, bm_mech, bm_glass, bm_dash, pod_center, radius=3.20)

    # -----------------------------------------------------------------------
    # 2. Sweeping Ultra-Long Slender Stealth Needle Prow (Y = +2.2 to -16.1 -> ~24.3m total!)
    #    Enters the lower-front equatorial zone cleanly BELOW the Z=0.905 cockpit visor sill!
    # -----------------------------------------------------------------------
    prow_stations = [
        (-16.10, -0.10, 0.10, 0.07, 0.88, 0.12),
        (-15.40, -0.10, 0.26, 0.16, 0.86, 0.16),
        (-14.00, -0.10, 0.44, 0.24, 0.84, 0.18),
        (-12.20, -0.10, 0.64, 0.33, 0.82, 0.20),
        (-10.20, -0.10, 0.84, 0.42, 0.82, 0.22),
        ( -8.00, -0.10, 1.06, 0.51, 0.82, 0.24),
        ( -5.80, -0.10, 1.28, 0.60, 0.82, 0.25),
        ( -3.60, -0.10, 1.50, 0.69, 0.84, 0.26),
        ( -1.40, -0.10, 1.72, 0.78, 0.86, 0.26),
        (  0.60, -0.10, 1.96, 0.86, 0.88, 0.24),
        (  1.80, -0.12, 2.22, 0.92, 0.90, 0.20),
        (  2.45, -0.16, 2.38, 0.88, 0.92, 0.16),
    ]
    prow_rings = [lib.ellipse_ring(y, 0.0, cz, rx, rz, segs=36, super_exp=se, flat_bottom=fb) for y, cz, rx, rz, se, fb in prow_stations]
    lib.add_loft(bm_hull, prow_rings, cap_start=True, cap_end=True)

    # Low-profile elliptical armored collar transition fairing right beneath the visor sill
    collar_rings = [
        lib.ellipse_ring(0.75, 0.0, -0.10, 2.04, 0.88, segs=36, super_exp=0.88, flat_bottom=0.22),
        lib.ellipse_ring(1.95, 0.0, -0.14, 2.34, 0.95, segs=36, super_exp=0.90, flat_bottom=0.18),
    ]
    lib.add_loft(bm_slate, collar_rings, cap_start=True, cap_end=True)

    # Sleek dorsal stealth ridge strip, recessed maintenance hatches & lateral stealth chines
    for y_p, w_p, l_p, z_p in [
        (-12.6, 0.42, 2.25, 0.20),
        ( -9.4, 0.64, 2.55, 0.34),
        ( -6.0, 0.88, 2.65, 0.50),
        ( -2.4, 1.16, 2.75, 0.66),
        (  0.5, 1.48, 2.15, 0.78),
    ]:
        lib.append_beveled_box(bm_slate, (0.0, y_p, z_p), (w_p, l_p, 0.10), bevel=0.025, rot_euler=(0.042, 0.0, 0.0))

    # Lateral razor stealth chine trim along the full needle prow
    for s in (-1.0, 1.0):
        lib.append_beveled_box(bm_slate, (s * 0.86, -7.8, -0.08), (0.22, 11.4, 0.18), bevel=0.04, rot_euler=(0.0, 0.0, s * 0.11))
        # Dorsal stealth intake louver vents near prow root
        lib.append_beveled_box(bm_mech, (s * 1.48, -0.45, 0.50), (0.42, 2.35, 0.22), bevel=0.04, rot_euler=(0.04, s * -0.35, s * 0.12))

    # Recessed Concealed Chin Gun-Bay Panels & 2 Clean Stealth Laser Cannons!
    cannon_pts = []
    # Central ventral stealth boarding/speeder bay doors
    lib.append_beveled_box(bm_slate, (0.0, -3.4, -0.78), (1.35, 4.65, 0.18), bevel=0.04, rot_euler=(-0.045, 0.0, 0.0))
    for side in (1.0, -1.0):
        # Recessed chin gun-bay pocket frame & sliding concealed door bezel
        lib.append_beveled_box(bm_mech, (side * 0.56, -8.55, -0.42), (0.38, 3.15, 0.30), bevel=0.04, rot_euler=(-0.03, 0.0, side * 0.08))
        lib.append_beveled_box(bm_slate, (side * 0.74, -8.65, -0.48), (0.12, 2.85, 0.24), bevel=0.02, rot_euler=(-0.03, 0.0, side * 0.08))
        # Clean laser cannon recessed in the prow chin gun bay (2 total!)
        gun_tip = lib.add_laser_cannon(
            bm_mech,
            base_pos=(side * 0.56, -8.65, -0.42),
            length=2.75,
            radius=0.064,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append(gun_tip)

    # -----------------------------------------------------------------------
    # 3. 2 Folding Bent Hexagonal Radiator Wings (Parented to WingLeft & WingRight!)
    # -----------------------------------------------------------------------
    for side, piv_name in ((1.0, "WingLeft"), (-1.0, "WingRight")):
        hinge_pos = (side * 2.95, 4.40, 0.25)
        # Fixed pod-side cylindrical torsion-hinge receiver cuff
        lib.append_cylinder(bm_mech, (side * 2.45, 4.40, 0.25), (side * 3.12, 4.40, 0.25), 0.78, 0.68, segs=32, bevel=0.06)

        wing_piv = lib.make_empty(piv_name, parent=None, location=hinge_pos)
        bm_wf = bmesh.new()   # Stealth charcoal wing frame
        bm_ws = bmesh.new()   # Dark ribbed radiator/solar matrix
        bm_wm = bmesh.new()   # Gunmetal torsion booms & ribs

        # Heavy cylindrical torsion wing arm extending outward from the spherical pod (local_x = 0 to +/- 3.45)
        lib.append_cylinder(bm_wm, (0.0, 0.0, 0.0), (side * 3.48, 0.0, 0.0), 0.54, 0.44, segs=32, bevel=0.05)
        lib.append_cylinder(bm_wf, (side * 0.85, 0.0, 0.0), (side * 2.55, 0.0, 0.0), 0.60, 0.54, segs=32, bevel=0.04)
        # Forward & aft aerodynamic brace fairings along the torsion boom
        lib.append_beveled_box(bm_wf, (side * 1.75, -0.58, 0.0), (2.75, 0.48, 0.46), bevel=0.06, rot_euler=(0.0, 0.0, side * 0.14))
        lib.append_beveled_box(bm_wf, (side * 1.75,  0.58, 0.0), (2.75, 0.48, 0.46), bevel=0.06, rot_euler=(0.0, 0.0, side * -0.14))

        # Wing-crease armored hexagonal hub node at the outer end of the torsion arm
        hub_x = side * 3.50
        lib.append_beveled_box(bm_wf, (hub_x, -0.85, 0.0), (0.58, 5.45, 0.62), bevel=0.08)
        lib.append_cylinder(bm_wm, (hub_x, -3.55, 0.0), (hub_x, -5.65, 0.0), 0.20, 0.08, segs=24, bevel=0.02)

        # Bent Hexagonal Radiator Wing Facets (Upper & Lower panels angled inward & swept forward!)
        # In flight pose: curved forward along the prow (local_y from -7.4 forward to +3.4 aft!)
        for z_sign in (1.0, -1.0):
            # Panel tilts INWARD toward fuselage (~34 deg from vertical!) as it rises/drops from crease
            u_rad = Vector((-side * 0.54, 0.0, z_sign * 0.84)).normalized()  # Outward along bent facet
            v_rad = Vector((0.0, 1.0, 0.0))                                  # Fore-to-aft chord
            w_rad = Vector((side * 0.84, 0.0, z_sign * 0.54)).normalized()   # Outward face normal
            facet_origin = (hub_x, 0.0, z_sign * 0.14)

            # Elongated bent hexagonal radiator silhouette (sweeping aggressively forward!)
            hex_outer = [
                (0.00, -6.95),  # Forward razor spear tip!
                (1.75, -5.25),  # Forward-outer hexagonal shoulder
                (3.75, -2.15),  # Upper/lower outer peak forward
                (3.75,  2.15),  # Upper/lower outer peak aft
                (1.55,  3.35),  # Aft outer corner
                (0.00,  3.15),  # Aft crease root
            ]
            # Recessed dark ribbed tie_solar radiator matrix core
            hex_solar = [
                (0.24, -6.15),
                (1.68, -4.85),
                (3.45, -1.95),
                (3.45,  1.95),
                (1.50,  2.98),
                (0.24,  2.82),
            ]
            append_oriented_prism(bm_ws, hex_solar, -0.07, 0.07, facet_origin, u_rad, v_rad, w_rad, bevel=0.015, segs=1)

            # Thick beveled stealth charcoal perimeter armor frame beams tracing the hexagon!
            nf = len(hex_outer)
            for k in range(nf):
                p0_uv = hex_outer[k]
                p1_uv = hex_outer[(k + 1) % nf]
                p0_3d = Vector(facet_origin) + u_rad * p0_uv[0] + v_rad * p0_uv[1]
                p1_3d = Vector(facet_origin) + u_rad * p1_uv[0] + v_rad * p1_uv[1]
                seg_v = p1_3d - p0_3d
                seg_l = seg_v.length
                if seg_l < 1e-4:
                    continue
                seg_dir = seg_v.normalized()
                in_dir = w_rad.cross(seg_dir).normalized()
                append_oriented_box(
                    bm_wf,
                    0.5 * (p0_3d + p1_3d),
                    (seg_l + 0.14, 0.28, 0.24),
                    seg_dir,
                    in_dir,
                    w_rad,
                    bevel=0.04,
                    segs=2,
                )

            # Radial structural armor rib struts radiating across the solar collector panel
            hub_3d = Vector(facet_origin) + u_rad * 0.12 + v_rad * (-0.85)
            for tgt_uv in [(1.75, -5.25), (3.65, -2.05), (3.65, 2.05), (1.55, 3.25)]:
                t_3d = Vector(facet_origin) + u_rad * tgt_uv[0] + v_rad * tgt_uv[1]
                rv = t_3d - hub_3d
                r_dir = rv.normalized()
                r_perp = w_rad.cross(r_dir).normalized()
                append_oriented_box(
                    bm_wm,
                    0.5 * (hub_3d + t_3d),
                    (rv.length, 0.16, 0.20),
                    r_dir,
                    r_perp,
                    w_rad,
                    bevel=0.025,
                    segs=1,
                )

        finalize_part(piv_name + "_Frame", bm_wf, mat_hull, parent=wing_piv, uv_scale=0.16, smooth_deg=35.0)
        finalize_part(piv_name + "_Solar", bm_ws, mat_solar, parent=wing_piv, uv_scale=0.22, smooth_deg=30.0)
        finalize_part(piv_name + "_Mech", bm_wm, mat_mech, parent=wing_piv, uv_scale=0.22, smooth_deg=34.0)

    # -----------------------------------------------------------------------
    # 4. Twin Glowing Crimson-Red Rear Sublight Thrusters & Aft Reactor Grille
    # -----------------------------------------------------------------------
    # Aft central stealth reactor radiator housing & boarding hatch on the rear sphere
    lib.append_beveled_box(bm_slate, (0.0, 7.38, 0.45), (1.65, 0.78, 1.55), bevel=0.08)
    for k in range(5):
        lib.append_beveled_box(bm_mech, (0.0, 7.75, -0.05 + k * 0.26), (1.28, 0.14, 0.09), bevel=0.015, segs=1)

    engine_pts = []
    for side in (1.0, -1.0):
        # Armored thruster nacelle collar fairing blended into lower-aft spherical pod flanks
        lib.append_cylinder(bm_hull, (side * 1.58, 5.45, -0.35), (side * 1.62, 7.32, -0.35), 0.98, 0.88, segs=32, bevel=0.07)
        lib.append_cylinder(bm_slate, (side * 1.60, 6.35, -0.35), (side * 1.62, 7.25, -0.35), 1.02, 0.96, segs=32, bevel=0.04)
        ep = add_ilm_hollow_nozzle(
            bm_mech,
            bm_glow,
            center=(side * 1.62, 7.28, -0.35),
            radius=0.76,
            length=1.08,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=10,
            petal_count=10,
            inner_cone=True,
        )
        engine_pts.append(ep)

    # Finalize hull mesh objects
    finalize_part("Scimitar_Hull", bm_hull, mat_hull, uv_scale=0.16, smooth_deg=40.0)
    finalize_part("Scimitar_SlateTrim", bm_slate, mat_slate, uv_scale=0.16, smooth_deg=36.0)
    finalize_part("Scimitar_Mech", bm_mech, mat_mech, uv_scale=0.22, smooth_deg=34.0)
    finalize_part("Scimitar_CanopyGlass", bm_glass, mat_glass, uv_scale=0.24, smooth_deg=44.0)
    finalize_part("Scimitar_EngineGlow", bm_glow, mat_glow, uv_scale=0.24, smooth_deg=40.0)
    finalize_part("Scimitar_HoloDash", bm_dash, mat_dash, uv_scale=0.24, smooth_deg=30.0)

    # Articulated 2-phase LandingGear (clears lower bent wingtips & aft sphere cleanly!)
    lib.build_articulated_landing_gear(
        None,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -7.25, -0.52),
        left_pt=(2.05, 5.05, -2.05),
        right_pt=(-2.05, 5.05, -2.05),
        ground_z=-3.85,
        pad_scale=1.35,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "scimitar.glb")
    out_meta = os.path.join(meta_dir, "scimitar.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        meta_out_json=out_meta,
    )


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

BUILDERS = {
    "moldycrow": build_moldycrow,
    "yt2400": build_yt2400,
    "ewing": build_ewing,
    "sentinel_shuttle": build_sentinel_shuttle,
    "scimitar": build_scimitar,
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Rebuild Wave 2 Tier-C Heroes & Shuttles to AAA 2K PBR GLB.")
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default="tools/_rebuild_meta",
        help="Directory for exported metadata JSON files (relative to repo-root if not absolute).",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Optional comma-separated subset of ship ids to build.",
    )
    parser.add_argument(
        "--tex-size",
        type=int,
        default=2048,
        help="PBR texture resolution (default 2048).",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    meta_dir = args.meta_dir if os.path.isabs(args.meta_dir) else os.path.join(repo_root, args.meta_dir)
    os.makedirs(meta_dir, exist_ok=True)

    if args.only.strip():
        targets = [s.strip() for s in args.only.split(",") if s.strip()]
    else:
        targets = list(BUILDERS.keys())

    results = {}
    for ship_id in targets:
        if ship_id not in BUILDERS:
            raise ValueError(f"Unknown Wave 2 Tier-C ship id: {ship_id}")
        print(f"=== Building AAA Wave 2 Tier-C ship: {ship_id} (tex={args.tex_size}) ===")
        results[ship_id] = BUILDERS[ship_id](repo_root, meta_dir, tex_size=args.tex_size)

    print("=== Wave 2 Tier-C Build Complete ===")
    for ship_id, meta in results.items():
        print(
            f"  {ship_id:18s} tris={meta['triangles']:6d} "
            f"max_d={meta['raw_max_d']:6.2f}m "
            f"engines={len(meta['engines3d'])} "
            f"cannons={len(meta['cannons'])} "
            f"size={meta['glb_bytes'] // 1024}KB"
        )


if __name__ == "__main__":
    main()
