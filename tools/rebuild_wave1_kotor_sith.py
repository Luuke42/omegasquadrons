#!/usr/bin/env python3
"""
Wave 1 Film-Reference AAA Old Republic & Sith Empire Starships Builder
for Omega Squadrons (Blender 5.3+). Strictly 7-bit ASCII.

Builds and exports 5 Tier-D KOTOR / SWTOR starships with >=16k-32k tris,
beveled multi-layered armor plating, visible cockpit interiors under
EXT_CanopyGlass, articulated 2-phase LandingGear, working wing-fold
pivots, and packed 2K PBR Albedo + Normal + ORM textures:
  1. aurek            - KOTOR Republic Aurek-Class Tactical Strikefighter (~11.2m)
  2. sith_fighter     - KOTOR Sith Empire Mk I Starfighter ("Supremacy") (~8.4m)
  3. sith_interceptor - SWTOR Mark VI Supremacy-Class Sith Interceptor (~9.0m)
  4. sith_bomber      - SWTOR B-28 Extinction-Class Sith Bomber (~11.2m)
  5. sith_fury        - SWTOR Fury-Class Sith Lord Imperial Interceptor (~22.0m)

Coordinate Convention (Blender world space):
  -Y = Nose (Forward), +Y = Stern (Aft), +Z = Up, -Z = Down,
  +X = Port (Pilot Left), -X = Starboard (Pilot Right).
"""

import argparse
import math
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bmesh
from mathutils import Matrix, Vector

from starfighter_aaa_lib import (
    add_cockpit_interior_and_canopy,
    add_laser_cannon,
    add_loft,
    add_turbine_nozzle,
    append_beveled_box,
    append_cylinder,
    append_prism_extrude,
    append_sphere,
    build_articulated_landing_gear,
    clear_scene,
    ellipse_ring,
    export_starfighter_glb,
    make_canopy_glass_material,
    make_emissive_material,
    make_empty,
    make_mesh_object,
    make_pbr_hull_material,
)


# ===========================================================================
# Shared Precision Geometry Helpers (Self-Contained, Strict Manifold Safety)
# ===========================================================================

def copy_bm_into(src, dst, mat_idx=0):
    """Copy all vertices and faces from temp bmesh src into dst."""
    vmap = {}
    for v in src.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
        except ValueError:
            pass


def append_beam(bm, p0, p1, width, height, bevel=0.015, segs=1, mat_idx=0):
    """Chamfered rectangular armor beam/rail/mullion spanning 3D points p0 to p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    y_axis = dv.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(y_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = y_axis.cross(ref).normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    mid = (v0 + v1) * 0.5

    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    for v in tmp.verts:
        v.co.x *= width
        v.co.y *= length
        v.co.z *= height
    bw = min(bevel, min(width, length, height) * 0.34)
    if bw > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bw, segments=segs, affect="EDGES", clamp_overlap=True)

    rot_m = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, mid.x),
        (x_axis.y, y_axis.y, z_axis.y, mid.y),
        (x_axis.z, y_axis.z, z_axis.z, mid.z),
        (0.0,      0.0,      0.0,      1.0),
    ))
    bmesh.ops.transform(tmp, matrix=rot_m, verts=list(tmp.verts))
    copy_bm_into(tmp, bm, mat_idx)
    tmp.free()


def append_quad_plate(bm, p0, p1, p2, p3, thickness=0.045, bevel=0.012, segs=1, mat_idx=0):
    """
    Closed-manifold beveled 3D quad plate (used for angled EXT_CanopyGlass
    windshield panes, tilted solar collector panels, and sloped armor plates).
    Corners p0, p1, p2, p3 must be ordered around the quad perimeter.
    """
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    n = (v1 - v0).cross(v3 - v0)
    if n.length < 1e-6:
        n = (v2 - v1).cross(v0 - v1)
    if n.length < 1e-6:
        return
    n.normalize()
    ht = thickness * 0.5

    tmp = bmesh.new()
    f_pts = [v0 + n * ht, v1 + n * ht, v2 + n * ht, v3 + n * ht]
    b_pts = [v0 - n * ht, v1 - n * ht, v2 - n * ht, v3 - n * ht]
    fv = [tmp.verts.new(p) for p in f_pts]
    bv = [tmp.verts.new(p) for p in b_pts]
    try:
        tmp.faces.new(tuple(fv))
        tmp.faces.new(tuple(reversed(bv)))
        for i in range(4):
            jn = (i + 1) % 4
            tmp.faces.new((bv[i], bv[jn], fv[jn], fv[i]))
    except ValueError:
        tmp.free()
        return
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bw = min(bevel, thickness * 0.32)
    if bw > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bw, segments=segs, affect="EDGES", clamp_overlap=True)
    copy_bm_into(tmp, bm, mat_idx)
    tmp.free()


def wing_pt(side, s, y, z_off, dihedral_deg=0.0):
    """
    Compute 3D point along a wing span:
      side = +1 for Port (+X / Left), -1 for Starboard (-X / Right)
      s >= 0 along span, y fore-aft (-Y nose, +Y stern), z_off thickness normal
      dihedral_deg > 0 tilts wing UP, < 0 tilts wing DOWN.
    """
    rad = math.radians(dihedral_deg)
    cs = math.cos(rad)
    sn = math.sin(rad)
    span_dir = Vector((side * cs, 0.0, sn))
    norm_dir = Vector((-side * sn, 0.0, cs))
    return span_dir * s + Vector((0.0, y, 0.0)) + norm_dir * z_off


def airfoil_ring(side, s, y_le, y_te, half_t, dihedral_deg=0.0, z_shift=0.0):
    """
    10-point strictly convex chamfered diamond-airfoil cross-section ring
    at span station s, with leading edge y_le < trailing edge y_te.
    """
    chord = max(0.06, y_te - y_le)
    t_le = half_t * 0.16
    t_te = half_t * 0.14
    y_bf = y_le + chord * 0.05
    y_c1 = y_le + chord * 0.28
    y_c2 = y_le + chord * 0.66
    y_ba = y_te - chord * 0.05
    prof = [
        (y_le, z_shift + t_le),
        (y_bf, z_shift + half_t * 0.58),
        (y_c1, z_shift + half_t),
        (y_c2, z_shift + half_t * 0.86),
        (y_ba, z_shift + half_t * 0.42),
        (y_te, z_shift + t_te),
        (y_te, z_shift - t_te),
        (y_c2, z_shift - half_t * 0.80),
        (y_c1, z_shift - half_t * 0.94),
        (y_le, z_shift - t_le),
    ]
    pts = [wing_pt(side, s, py, pz, dihedral_deg) for (py, pz) in prof]
    if side < 0:
        pts.reverse()
    return pts


def add_lofted_wing_blade(bm, side, stations, dihedral_deg=0.0, z_shift=0.0):
    """
    Loft a thick chamfered airfoil wing blade from span stations:
    stations = [(s, y_le, y_te, half_t), ...]
    """
    rings = [
        airfoil_ring(side, s, y_le, y_te, ht, dihedral_deg=dihedral_deg, z_shift=z_shift)
        for (s, y_le, y_te, ht) in stations
    ]
    add_loft(bm, rings, cap_start=True, cap_end=True)


def add_louver_bank(bm, center, count, pitch_y, slat_size, tilt_x=0.45, bevel=0.008):
    """Stacked beveled radiator/exhaust cooling louver slats along Y."""
    cx, cy, cz = center
    start_y = cy - 0.5 * (count - 1) * pitch_y
    for i in range(count):
        append_beveled_box(
            bm,
            (cx, start_y + i * pitch_y, cz),
            slat_size,
            bevel=bevel,
            segs=1,
            rot_euler=(tilt_x, 0.0, 0.0),
        )


def add_fuselage_ring_faceted(y_pos, cx, cz, rx, rz, top_flat=0.88, bot_flat=0.82, segs=28, super_exp=0.78):
    """Smooth faceted Star Wars hull cross-section ring with flat-deck option."""
    pts = []
    for i in range(segs):
        ang = (2.0 * math.pi * i) / segs
        ca = math.cos(ang)
        sa = math.sin(ang)
        sx = math.copysign(abs(ca) ** super_exp, ca)
        sz = math.copysign(abs(sa) ** super_exp, sa)
        if sz > top_flat:
            sz = top_flat + (sz - top_flat) * 0.22
        if sz < -bot_flat:
            sz = -bot_flat + (sz + bot_flat) * 0.22
        pts.append((cx + sx * rx, y_pos, cz + sz * rz))
    return pts


# ===========================================================================
# SHIP 1: aurek - KOTOR Republic Aurek-Class Tactical Strikefighter (~11.2m)
# ===========================================================================

def build_aurek(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("AurekRoot")

    # 2K PBR Materials (Old Republic golden-ochre, weathered off-white, steel-grey)
    mat_ivory = make_pbr_hull_material(
        "Aurek_HullIvory",
        base_rgb=(0.74, 0.72, 0.67),
        accent_rgb=(0.78, 0.55, 0.16),
        metallic=0.18,
        roughness=0.46,
        weather=0.48,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=101,
    )
    mat_gold = make_pbr_hull_material(
        "Aurek_HullGold",
        base_rgb=(0.77, 0.52, 0.14),
        accent_rgb=(0.56, 0.16, 0.12),
        metallic=0.22,
        roughness=0.43,
        weather=0.44,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=107,
    )
    mat_steel = make_pbr_hull_material(
        "Aurek_SteelMech",
        base_rgb=(0.34, 0.37, 0.42),
        metallic=0.70,
        roughness=0.36,
        weather=0.42,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=113,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.05, 0.08, 0.13), alpha=0.40)
    mat_eng = make_emissive_material("Aurek_EngineBlue", rgb=(0.28, 0.78, 1.0), strength=5.4)
    mat_dash = make_emissive_material("Aurek_DashEm", rgb=(0.35, 0.94, 0.88), strength=3.8)

    bm_ivory = bmesh.new()
    bm_gold = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_eng = bmesh.new()
    bm_dash = bmesh.new()

    # 1. Main Sleek Arrowhead Fuselage Loft (32 segs; recessed top deck under cockpit!)
    # Cockpit spans y = -2.2 to +0.5 with floor around z = 0.30, canopy rim z = 0.44
    fuse_stations = [
        # (y,     cz,    rx,    rz,   sexp, top_f, bot_f)
        (-4.92, -0.08, 0.16, 0.10, 0.76, 0.90, 0.85),
        (-4.55, -0.08, 0.46, 0.22, 0.72, 0.88, 0.82),
        (-3.85, -0.07, 0.76, 0.32, 0.72, 0.88, 0.82),
        (-3.00, -0.06, 0.96, 0.39, 0.74, 0.86, 0.80),
        (-2.20, -0.08, 1.08, 0.42, 0.76, 0.84, 0.80),
        (-1.40, -0.10, 1.15, 0.43, 0.78, 0.82, 0.80),
        (-0.55, -0.10, 1.22, 0.44, 0.78, 0.82, 0.80),
        ( 0.35, -0.08, 1.28, 0.48, 0.76, 0.84, 0.80),
        ( 1.15, -0.02, 1.32, 0.56, 0.74, 0.86, 0.80),
        ( 2.05,  0.02, 1.24, 0.58, 0.74, 0.86, 0.80),
        ( 2.95,  0.04, 1.04, 0.52, 0.74, 0.86, 0.82),
        ( 3.55,  0.04, 0.74, 0.40, 0.76, 0.88, 0.84),
        ( 3.78,  0.04, 0.48, 0.26, 0.78, 0.90, 0.85),
    ]
    fuse_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=tf, bot_flat=bf, segs=32, super_exp=se)
        for (y, cz, rx, rz, se, tf, bf) in fuse_stations
    ]
    add_loft(bm_ivory, fuse_rings, cap_start=True, cap_end=True)

    # 2. Layered Golden-Ochre Nose Carapace, Chisel Bumper & Ventral Keel
    append_beveled_box(bm_gold, (0.0, -3.55, 0.20), (0.94, 2.05, 0.14), bevel=0.045, rot_euler=(-0.08, 0.0, 0.0))
    append_beveled_box(bm_gold, (0.0, -4.48, -0.06), (0.64, 0.76, 0.14), bevel=0.035, rot_euler=(-0.04, 0.0, 0.0))
    append_beveled_box(bm_ivory, (0.0, -3.20, -0.36), (0.78, 2.35, 0.16), bevel=0.04)
    append_beveled_box(bm_gold, (0.0, 1.85, 0.52), (0.98, 2.15, 0.16), bevel=0.045)
    append_beveled_box(bm_steel, (0.0, -4.84, -0.08), (0.28, 0.22, 0.12), bevel=0.02)
    # Forward nose sensor probe & twin nose strakes
    append_cylinder(bm_steel, (0.0, -4.85, -0.10), (0.0, -5.05, -0.10), 0.032, 0.016, segs=24)
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_gold, (sx * 0.64, -3.15, 0.16), (0.28, 1.75, 0.10), bevel=0.025, rot_euler=(-0.05, sx * 0.22, sx * 0.14))

    # 3. Recessed Forward Cheek Intake Cowls (Left & Right)
    for sx in (-1.0, 1.0):
        # Armored outer cowl fairing wrapping intake duct
        append_beveled_box(bm_ivory, (sx * 1.12, -2.05, 0.04), (0.52, 1.88, 0.44), bevel=0.05, rot_euler=(0.0, 0.0, sx * 0.12))
        append_beveled_box(bm_gold, (sx * 1.18, -1.95, 0.24), (0.42, 1.55, 0.10), bevel=0.025, rot_euler=(0.0, sx * 0.12, sx * 0.12))
        # Dark recessed intake cavity & splitter throat
        append_beveled_box(bm_steel, (sx * 1.10, -2.92, 0.04), (0.36, 0.28, 0.30), bevel=0.02, rot_euler=(0.0, 0.0, sx * 0.12))
        # Intake splitter vanes (3 crisp horizontal slats)
        for vz in (-0.08, 0.02, 0.12):
            append_beveled_box(bm_steel, (sx * 1.10, -2.98, vz), (0.34, 0.22, 0.026), bevel=0.006, segs=1, rot_euler=(0.0, 0.0, sx * 0.12))
        # Armored intake brow lip
        append_beveled_box(bm_ivory, (sx * 1.12, -2.98, 0.22), (0.46, 0.34, 0.08), bevel=0.02, rot_euler=(-0.18, 0.0, sx * 0.12))

    # 4. Stepped Beveled Bubble Cockpit + Visible Pilot Interior under EXT_CanopyGlass
    # Raised armored coaming rails along cockpit sill
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_ivory, (sx * 0.72, -0.82, 0.34), (0.20, 2.55, 0.18), bevel=0.035, rot_euler=(0.0, sx * -0.18, 0.0))
        append_beveled_box(bm_gold, (sx * 0.84, -0.82, 0.30), (0.14, 2.20, 0.10), bevel=0.02, rot_euler=(0.0, sx * -0.18, 0.0))
    # Rear headrest fairing turtledeck smoothly joining dorsal fin
    append_beveled_box(bm_ivory, (0.0, 0.88, 0.54), (0.86, 1.12, 0.44), bevel=0.08, rot_euler=(0.24, 0.0, 0.0))
    append_beveled_box(bm_steel, (0.0, -0.88, 0.32), (0.10, 0.32, 0.22), bevel=0.015)  # flight stick column
    add_cockpit_interior_and_canopy(
        bm_ivory, bm_steel, bm_glass, bm_dash,
        center=(0.0, -0.82, 0.42),
        rx=0.64, ry=1.34, rz=0.56,
        style="fighter",
    )

    # 5. Swept Dorsal Sensor Fin (tapered lofted vertical airfoil + golden crest)
    fin_stations = [
        # (z,    y_le,  y_te, half_w)
        (0.54,  0.75,  3.35, 0.18),
        (0.95,  1.22,  3.42, 0.14),
        (1.42,  1.78,  3.46, 0.10),
        (1.88,  2.35,  3.42, 0.06),
    ]
    fin_rings = []
    for (z_h, y_le, y_te, hw) in fin_stations:
        ch = y_te - y_le
        fin_rings.append([
            ( hw * 0.22, y_le,             z_h),
            ( hw,        y_le + ch * 0.30, z_h),
            ( hw * 0.82, y_le + ch * 0.76, z_h),
            ( hw * 0.20, y_te,             z_h),
            (-hw * 0.20, y_te,             z_h),
            (-hw * 0.82, y_le + ch * 0.76, z_h),
            (-hw,        y_le + ch * 0.30, z_h),
            (-hw * 0.22, y_le,             z_h),
        ])
    add_loft(bm_ivory, fin_rings, cap_start=True, cap_end=True)
    # Golden leading-edge dorsal fin armor strip + sensor cap + dual probes
    append_beam(bm_gold, (0.0, 0.82, 0.62), (0.0, 2.38, 1.90), 0.15, 0.14, bevel=0.025)
    append_beveled_box(bm_gold, (0.0, 2.88, 1.88), (0.14, 1.05, 0.12), bevel=0.025)
    append_cylinder(bm_steel, (0.0, 2.38, 1.90), (0.0, 1.72, 1.90), 0.032, 0.016, segs=24)
    append_cylinder(bm_steel, (0.0, 3.38, 1.65), (0.0, 3.72, 1.65), 0.028, 0.018, segs=24)
    add_louver_bank(bm_steel, (0.0, 3.42, 0.42), 4, 0.14, (0.64, 0.06, 0.14), tilt_x=0.40)

    # 6. Fixed Inner Wing Roots, Twin Aft Engine Nacelles & Fixed Cheek Laser Cannons
    hinge_x = 2.25
    hinge_y = 0.65
    hinge_z = 0.04
    engine_pts = []
    cannon_pts = []

    for side in (-1.0, 1.0):
        # Fixed inner wing root loft (x from 0.92 out to hinge_x = 2.15)
        inner_stations = [
            (0.92, -1.65, 2.65, 0.30),
            (1.52, -1.10, 2.52, 0.26),
            (hinge_x - 0.04, -0.52, 2.25, 0.21),
        ]
        add_lofted_wing_blade(bm_ivory, side, inner_stations, dihedral_deg=0.0, z_shift=0.04)

        # Layered golden-ochre upper root armor & mechanical vent tray
        append_beveled_box(bm_gold, (side * 1.56, 0.62, 0.29), (0.86, 1.95, 0.08), bevel=0.02)
        add_louver_bank(bm_steel, (side * 1.54, 1.65, 0.31), 4, 0.18, (0.54, 0.07, 0.08), tilt_x=0.35)

        # FIXED Main Hull Aft Engine Nacelle (firmly mounted on fixed hull at x = +-1.48!)
        nx = side * 1.48
        nz = 0.08
        nac_stations = [
            (0.25, 0.44, 0.38),
            (0.65, 0.58, 0.50),
            (1.55, 0.64, 0.56),
            (2.65, 0.62, 0.54),
            (3.48, 0.58, 0.52),
        ]
        nac_rings = [
            ellipse_ring(ny, nx, nz, rx, rz, segs=32, super_exp=0.92)
            for (ny, rx, rz) in nac_stations
        ]
        add_loft(bm_ivory, nac_rings, cap_start=True, cap_end=True)

        # Nacelle forward intake ring collar, armor strake, cooling conduit pipe
        append_cylinder(bm_steel, (nx, 0.14, nz), (nx, 0.45, nz), 0.38, 0.48, segs=28, bevel=0.025)
        append_beveled_box(bm_gold, (nx, 1.85, nz + 0.54), (0.36, 2.45, 0.14), bevel=0.03)
        append_beveled_box(bm_steel, (nx, 2.10, nz - 0.50), (0.34, 2.15, 0.12), bevel=0.025)
        append_cylinder(bm_steel, (nx + side * 0.48, 0.80, nz + 0.16), (nx + side * 0.48, 3.20, nz + 0.16), 0.055, 0.055, segs=24)

        # Glowing Blue Rear Turbine Nozzle (firmly on fixed nacelle!)
        noz_center = (nx, 3.82, nz)
        noz_len = 0.88
        add_turbine_nozzle(bm_steel, bm_eng, noz_center, radius=0.50, length=noz_len, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((nx, noz_center[1] + noz_len * 0.46, nz))

        # Sculpted Forward Cheek Laser Cannon on fixed inner hull root
        can_base = (side * 1.48, -1.55, -0.18)
        append_beveled_box(bm_steel, (side * 1.48, -1.25, -0.16), (0.34, 0.92, 0.28), bevel=0.04)
        append_beveled_box(bm_gold, (side * 1.48, -1.18, -0.02), (0.28, 0.72, 0.08), bevel=0.02)
        muzzle = add_laser_cannon(bm_steel, can_base, length=2.45, radius=0.072, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append((muzzle.x, muzzle.y, muzzle.z))

        # Fixed Mid-Wing Carrier Hinge Clevis & Pin along Y at x = +-hinge_x
        append_cylinder(bm_steel, (side * hinge_x, hinge_y - 0.95, hinge_z), (side * hinge_x, hinge_y + 1.05, hinge_z), 0.14, 0.14, segs=28, bevel=0.02)
        for hy_off in (-0.82, 0.92):
            append_beveled_box(bm_steel, (side * (hinge_x - 0.10), hinge_y + hy_off, hinge_z), (0.32, 0.24, 0.36), bevel=0.03)

    # Finalize fixed hull mesh objects
    make_mesh_object("Aurek_HullIvory", bm_ivory, mat=mat_ivory, parent=root, uv_scale=0.20)
    make_mesh_object("Aurek_HullGold", bm_gold, mat=mat_gold, parent=root, uv_scale=0.22)
    make_mesh_object("Aurek_MechSteel", bm_steel, mat=mat_steel, parent=root, uv_scale=0.26)
    make_mesh_object("Aurek_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    make_mesh_object("Aurek_EngineGlow", bm_eng, mat=mat_eng, parent=root, uv_scale=0.30)
    make_mesh_object("Aurek_DashEmissive", bm_dash, mat=mat_dash, parent=root, uv_scale=0.30)

    # 7. Cleanly Hinged Folding Outer Wingtips (WingLeft = +X, WingRight = -X)
    # Outer span = 3.45m from hinge_x = 2.15 -> tip at world x = +-5.60 (11.20m total span!)
    for tag, side in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv = make_empty(tag, parent=root, location=(side * hinge_x, hinge_y, hinge_z))
        bm_wi = bmesh.new()
        bm_wg = bmesh.new()
        bm_wm = bmesh.new()
        bm_we = bmesh.new()

        # Hinge sleeve collars wrapping the fixed pin cleanly at local x = 0
        for ly_c in (-0.42, 0.48):
            append_cylinder(bm_wm, (0.0, ly_c - 0.22, 0.0), (0.0, ly_c + 0.22, 0.0), 0.20, 0.20, segs=28, bevel=0.025)
        append_beveled_box(bm_wm, (side * 0.24, 0.04, 0.0), (0.48, 1.68, 0.28), bevel=0.035)

        # Lofted multi-station tapered airfoil outer wing panel (local coords relative to hinge!)
        # Leading edge sweeps gracefully from ly = -1.14 at hinge to ly = -1.62 forward sweep/tip notch
        # Trailing edge tapers cleanly from ly = +1.58 at hinge to ly = +0.46 at tip
        outer_stations = [
            (0.06, -1.14,  1.58, 0.20),
            (0.92, -1.28,  1.32, 0.17),
            (1.98, -1.48,  0.96, 0.13),
            (2.96, -1.62,  0.64, 0.095),
            (3.34, -1.46,  0.46, 0.075),
        ]
        add_lofted_wing_blade(bm_wi, side, outer_stations, dihedral_deg=1.5, z_shift=0.0)

        # Layered golden-ochre Old Republic tactical armor stripes (upper & lower faces)
        p_t0 = wing_pt(side, 0.42, -1.10, 0.185, 1.5)
        p_t1 = wing_pt(side, 2.68, -1.45, 0.115, 1.5)
        p_t2 = wing_pt(side, 2.68, -0.58, 0.125, 1.5)
        p_t3 = wing_pt(side, 0.42, -0.22, 0.195, 1.5)
        append_quad_plate(bm_wg, p_t0, p_t1, p_t2, p_t3, thickness=0.045, bevel=0.012)

        p_b0 = wing_pt(side, 0.42, -1.10, -0.175, 1.5)
        p_b1 = wing_pt(side, 2.68, -1.45, -0.105, 1.5)
        p_b2 = wing_pt(side, 2.68, -0.58, -0.115, 1.5)
        p_b3 = wing_pt(side, 0.42, -0.22, -0.185, 1.5)
        append_quad_plate(bm_wg, p_b0, p_b3, p_b2, p_b1, thickness=0.04, bevel=0.01)

        # Raised steel leading-edge armor reinforcement & 2 chordwise wing fence ribs
        append_beam(
            bm_wm,
            wing_pt(side, 0.12, -1.16, 0.0, 1.5),
            wing_pt(side, 2.98, -1.62, 0.0, 1.5),
            0.10, 0.13, bevel=0.02,
        )
        for s_rib, y_f, y_a, ht_r in ((1.12, -1.25, 1.15, 0.18), (2.22, -1.46, 0.80, 0.135)):
            append_beam(
                bm_wm,
                wing_pt(side, s_rib, y_f, ht_r, 1.5),
                wing_pt(side, s_rib, y_a, ht_r * 0.72, 1.5),
                0.08, 0.07, bevel=0.015,
            )
        # Flap actuator fairings along trailing edge
        for s_fl in (0.76, 1.66, 2.48):
            pt_fl = wing_pt(side, s_fl, 1.18 - s_fl * 0.28, -0.12, 1.5)
            append_beveled_box(bm_wm, pt_fl, (0.12, 0.56, 0.11), bevel=0.02)

        # Iconic Canted Outward Beveled Wingtip Stabilizer Blade + Nav Beacon
        tip_base = wing_pt(side, 3.30, -0.45, 0.02, 1.5)
        tip_poly = [
            (-1.12, -0.14),
            ( 0.86, -0.14),
            ( 0.68,  0.58),
            (-0.62,  0.64),
        ]
        append_prism_extrude(
            bm_wg, tip_poly, -0.045, 0.045, bevel=0.015, segs=2, axis="X",
            rot_euler=(0.0, side * 0.18, 0.0), offset=tip_base,
        )
        # Wingtip forward stabilizer probe & glowing nav light
        p_tip_f = wing_pt(side, 3.35, -1.55, 0.05, 1.5)
        append_cylinder(bm_wm, p_tip_f, p_tip_f + Vector((0.0, -0.42, 0.0)), 0.048, 0.024, segs=24, bevel=0.008)
        append_beveled_box(bm_we, p_tip_f + Vector((side * 0.03, 0.18, 0.08)), (0.04, 0.24, 0.05), bevel=0.008, segs=1)

        make_mesh_object(tag + "_Ivory", bm_wi, mat=mat_ivory, parent=piv, uv_scale=0.20)
        make_mesh_object(tag + "_Gold", bm_wg, mat=mat_gold, parent=piv, uv_scale=0.22)
        make_mesh_object(tag + "_Mech", bm_wm, mat=mat_steel, parent=piv, uv_scale=0.26)
        make_mesh_object(tag + "_Nav", bm_we, mat=mat_dash, parent=piv, uv_scale=0.30)

    # 8. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root, mat_ivory, mat_steel,
        nose_pt=(0.0, -3.05, -0.42),
        left_pt=(1.50, 1.32, -0.42),
        right_pt=(-1.50, 1.32, -0.42),
        ground_z=-1.40,
        pad_scale=0.92,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "aurek.glb")
    out_meta = os.path.join(meta_dir, "aurek.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 2: sith_fighter - KOTOR Sith Empire Mk I Starfighter (~8.4m)
# ===========================================================================

def _crescent_spine_pt(side, t):
    """Smooth parametric KOTOR Sith Fighter crescent-scythe curve in local pivot coords."""
    # t in [0.0 .. 1.0]: 0.0 = aft barb tip, 0.45 = widest pylon belly, 1.0 = forward razor tip
    # Cubic Bezier through 4 crafted control points for unmistakable KOTOR scimitar arc
    p0 = Vector((side * 0.44,  3.12, 0.0))   # aft barb
    p1 = Vector((side * 2.58,  1.65, 0.0))   # aft-outer sweep
    p2 = Vector((side * 2.52, -2.15, 0.0))   # forward-outer sweep
    p3 = Vector((side * 0.36, -5.02, 0.0))   # forward scythe tip (world y = -4.77)
    u = 1.0 - t
    pt = (
        p0 * (u * u * u)
        + p1 * (3.0 * u * u * t)
        + p2 * (3.0 * u * t * t)
        + p3 * (t * t * t)
    )
    # Analytic derivative tangent
    dt = (
        (p1 - p0) * (3.0 * u * u)
        + (p2 - p1) * (6.0 * u * t)
        + (p3 - p2) * (3.0 * t * t)
    )
    return pt, dt.normalized()


def _build_sith_crescent_wing(side, piv, mat_chrome, mat_obsidian, mat_mech, mat_dash):
    """Build thick sculpted 3D beveled crescent-scythe wing in local pivot space."""
    bm_ch = bmesh.new()
    bm_ob = bmesh.new()
    bm_mc = bmesh.new()
    bm_em = bmesh.new()

    # 1. Hinge Actuator Sleeve Collar + Armored Pylon Bridge (lx = 0.0 to crescent spine)
    append_cylinder(bm_mc, (-side * 0.06, -0.46, 0.0), (-side * 0.06, 0.46, 0.0), 0.30, 0.30, segs=32, bevel=0.03)
    append_cylinder(bm_ch, (side * 0.08, -0.34, 0.0), (side * 0.08, 0.34, 0.0), 0.34, 0.34, segs=32, bevel=0.03)
    # Main sculpted pylon bridge arm connecting hinge cleanly into mid-crescent spine
    pylon_stations = [
        (0.06, -0.44,  0.48, 0.24),
        (0.92, -0.60,  0.64, 0.22),
        (1.88, -0.80,  0.78, 0.19),
    ]
    add_lofted_wing_blade(bm_ch, side, pylon_stations, dihedral_deg=0.0, z_shift=0.0)
    # Recessed obsidian armor panels & twin hydraulic struts on pylon bridge
    append_beveled_box(bm_ob, (side * 0.82, 0.02, 0.21), (1.10, 0.72, 0.06), bevel=0.015)
    append_beveled_box(bm_ob, (side * 0.82, 0.02, -0.21), (1.10, 0.72, 0.06), bevel=0.015)
    for sy_b in (-0.32, 0.34):
        append_cylinder(bm_mc, (side * 0.14, sy_b, 0.24), (side * 1.56, sy_b * 1.35, 0.20), 0.045, 0.042, segs=24)
        append_cylinder(bm_mc, (side * 0.14, sy_b, -0.24), (side * 1.56, sy_b * 1.35, -0.20), 0.045, 0.042, segs=24)

    # 2. Multi-Station 3D Lofted Thick Beveled Crescent-Scythe Outer Chrome Blade
    n_st = 19
    blade_rings = []
    inner_rings = []
    for i in range(n_st):
        t = i / float(n_st - 1)
        pt, tang = _crescent_spine_pt(side, t)
        # Outward radial normal in XY plane pointing away from central pod
        rad_out = Vector((-tang.y * side, tang.x * side, 0.0)).normalized()
        # Smooth bell-shaped chord & thickness taper (thick & menacing mid-arc, razor tips)
        env = math.sin(math.pi * (0.04 + 0.92 * t))
        env_p = env ** 0.72
        w_out = 0.09 + 0.56 * env_p     # outer razor blade half-width
        w_in = 0.07 + 0.52 * env_p      # inner obsidian channel half-width
        ht = 0.042 + 0.185 * (env ** 0.85)  # real 3D thickness (~0.45m at root!)
        t_edge = ht * 0.16

        # 12-point chamfered scimitar cross-section (thick central spine + beveled razor outer edge)
        sec_pts = [
            pt + rad_out * ( w_out)        + Vector((0.0, 0.0,  t_edge)),
            pt + rad_out * ( w_out * 0.62) + Vector((0.0, 0.0,  ht * 0.64)),
            pt + rad_out * ( w_out * 0.12) + Vector((0.0, 0.0,  ht)),
            pt + rad_out * (-w_in * 0.35)  + Vector((0.0, 0.0,  ht * 0.84)),
            pt + rad_out * (-w_in * 0.82)  + Vector((0.0, 0.0,  ht * 0.42)),
            pt + rad_out * (-w_in)         + Vector((0.0, 0.0,  t_edge)),
            pt + rad_out * (-w_in)         + Vector((0.0, 0.0, -t_edge)),
            pt + rad_out * (-w_in * 0.82)  + Vector((0.0, 0.0, -ht * 0.42)),
            pt + rad_out * (-w_in * 0.35)  + Vector((0.0, 0.0, -ht * 0.80)),
            pt + rad_out * ( w_out * 0.12) + Vector((0.0, 0.0, -ht * 0.96)),
            pt + rad_out * ( w_out * 0.62) + Vector((0.0, 0.0, -ht * 0.62)),
            pt + rad_out * ( w_out)        + Vector((0.0, 0.0, -t_edge)),
        ]
        if side < 0:
            sec_pts.reverse()
        blade_rings.append(sec_pts)

        # Layered dark obsidian inner armor channel inlaid along the crescent spine (stations 2..16)
        if 2 <= i <= n_st - 3:
            ob_ht = ht * 1.08
            ob_pts = [
                pt + rad_out * ( w_out * 0.32) + Vector((0.0, 0.0,  ob_ht * 0.72)),
                pt + rad_out * (-w_in * 0.05)  + Vector((0.0, 0.0,  ob_ht)),
                pt + rad_out * (-w_in * 0.56)  + Vector((0.0, 0.0,  ob_ht * 0.86)),
                pt + rad_out * (-w_in * 0.72)  + Vector((0.0, 0.0,  ob_ht * 0.46)),
                pt + rad_out * (-w_in * 0.72)  + Vector((0.0, 0.0, -ob_ht * 0.46)),
                pt + rad_out * (-w_in * 0.56)  + Vector((0.0, 0.0, -ob_ht * 0.82)),
                pt + rad_out * (-w_in * 0.05)  + Vector((0.0, 0.0, -ob_ht * 0.96)),
                pt + rad_out * ( w_out * 0.32) + Vector((0.0, 0.0, -ob_ht * 0.68)),
            ]
            if side < 0:
                ob_pts.reverse()
            inner_rings.append(ob_pts)

    add_loft(bm_ch, blade_rings, cap_start=True, cap_end=True)
    add_loft(bm_ob, inner_rings, cap_start=True, cap_end=True)

    # 3. Transverse Beveled Structural Armor Ribs, Dorsal/Ventral Mid-Arc Stabilizers & Crimson Slits
    for t_rib in (0.18, 0.32, 0.46, 0.60, 0.74, 0.86):
        pt, tang = _crescent_spine_pt(side, t_rib)
        rad_out = Vector((-tang.y * side, tang.x * side, 0.0)).normalized()
        env = math.sin(math.pi * (0.04 + 0.92 * t_rib))
        ht = 0.042 + 0.185 * (env ** 0.85)
        p_in = pt - rad_out * (0.42 * env)
        p_out = pt + rad_out * (0.48 * env)
        append_beam(bm_mc, p_in + Vector((0.0, 0.0, ht * 0.94)), p_out + Vector((0.0, 0.0, ht * 0.58)), 0.075, 0.06, bevel=0.015)
        append_beam(bm_mc, p_in - Vector((0.0, 0.0, ht * 0.90)), p_out - Vector((0.0, 0.0, ht * 0.56)), 0.075, 0.06, bevel=0.015)

    # Mid-arc dorsal & ventral armored fin blisters + glowing crimson leading sensor accents
    pt_m, tang_m = _crescent_spine_pt(side, 0.48)
    rad_m = Vector((-tang_m.y * side, tang_m.x * side, 0.0)).normalized()
    for sz_f in (-1.0, 1.0):
        append_beveled_box(
            bm_ch,
            pt_m + rad_m * 0.14 + Vector((0.0, 0.0, sz_f * 0.34)),
            (0.14, 1.52, 0.28),
            bevel=0.03,
            rot_euler=(0.0, side * sz_f * 0.22, 0.0),
        )
    for t_em in (0.68, 0.82):
        pe, te = _crescent_spine_pt(side, t_em)
        re = Vector((-te.y * side, te.x * side, 0.0)).normalized()
        append_beam(bm_em, pe + re * 0.28 + Vector((0.0, 0.0, 0.14)), pe + re * 0.28 + te * 0.42 + Vector((0.0, 0.0, 0.11)), 0.035, 0.032, bevel=0.006)

    tag = piv.name
    make_mesh_object(tag + "_Chrome", bm_ch, mat=mat_chrome, parent=piv, uv_scale=0.22)
    make_mesh_object(tag + "_Obsidian", bm_ob, mat=mat_obsidian, parent=piv, uv_scale=0.24)
    make_mesh_object(tag + "_Mech", bm_mc, mat=mat_mech, parent=piv, uv_scale=0.26)
    make_mesh_object(tag + "_Emissive", bm_em, mat=mat_dash, parent=piv, uv_scale=0.30)


def build_sith_fighter(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("SithFighterRoot")

    # 2K PBR Materials (polished gunmetal-chrome & obsidian-slate)
    mat_chrome = make_pbr_hull_material(
        "SithFighter_Chrome",
        base_rgb=(0.56, 0.59, 0.65),
        metallic=0.86,
        roughness=0.22,
        weather=0.22,
        panel_scale=8,
        style="chrome",
        size=tex_size,
        seed=203,
    )
    mat_obsidian = make_pbr_hull_material(
        "SithFighter_Obsidian",
        base_rgb=(0.13, 0.14, 0.17),
        accent_rgb=(0.54, 0.08, 0.09),
        metallic=0.46,
        roughness=0.38,
        weather=0.32,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=211,
    )
    mat_mech = make_pbr_hull_material(
        "SithFighter_Mech",
        base_rgb=(0.24, 0.26, 0.30),
        metallic=0.76,
        roughness=0.34,
        weather=0.36,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=223,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.09, 0.03, 0.04), alpha=0.40)
    mat_eng = make_emissive_material("SithFighter_EngineRed", rgb=(1.0, 0.14, 0.10), strength=5.8)
    mat_dash = make_emissive_material("SithFighter_DashEm", rgb=(1.0, 0.24, 0.14), strength=4.2)

    bm_ch = bmesh.new()
    bm_ob = bmesh.new()
    bm_mc = bmesh.new()
    bm_gl = bmesh.new()
    bm_eng = bmesh.new()
    bm_em = bmesh.new()

    # 1. Spherical-Ovoid Central Command Pod (crafted with open recessed forward slit cockpit bay!)
    # Aft & mid ovoid pod body (y = -0.30 back to +2.15)
    aft_pod_stations = [
        (-0.32, 0.00, 1.24, 1.04),
        ( 0.25, 0.02, 1.26, 1.06),
        ( 0.88, 0.03, 1.18, 0.98),
        ( 1.48, 0.04, 0.98, 0.80),
        ( 1.98, 0.04, 0.72, 0.56),
        ( 2.25, 0.04, 0.44, 0.34),
    ]
    aft_rings = [ellipse_ring(y, 0.0, cz, rx, rz, segs=32, super_exp=0.96) for (y, cz, rx, rz) in aft_pod_stations]
    add_loft(bm_ch, aft_rings, cap_start=True, cap_end=True)

    # Lower forward chin hemisphere of pod (top flush at z = +0.12 right under visor bezel!)
    chin_stations = [
        (-2.12, -0.06, 0.42, 0.22),
        (-1.82, -0.16, 0.80, 0.36),
        (-1.36, -0.26, 1.06, 0.48),
        (-0.84, -0.32, 1.18, 0.54),
        (-0.28, -0.34, 1.24, 0.58),
    ]
    chin_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.74, bot_flat=0.92, segs=28, super_exp=0.94)
        for (y, cz, rx, rz) in chin_stations
    ]
    add_loft(bm_ch, chin_rings, cap_start=True, cap_end=True)

    # Upper overhanging menacing armored brow dome above visor slit (high headroom above pilot!)
    brow_stations = [
        (-1.74, 0.68, 0.72, 0.12),
        (-1.32, 0.78, 0.98, 0.18),
        (-0.80, 0.86, 1.12, 0.20),
        (-0.26, 0.88, 1.18, 0.20),
    ]
    brow_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.92, bot_flat=0.72, segs=28, super_exp=0.90)
        for (y, cz, rx, rz) in brow_stations
    ]
    add_loft(bm_ch, brow_rings, cap_start=True, cap_end=True)

    # Layered obsidian armor collars, dorsal hatch ring, meridian ribs & ventral keel
    append_cylinder(bm_ob, (0.0, 0.18, 0.98), (0.0, 0.18, 1.14), 0.62, 0.52, segs=32, bevel=0.03)
    append_cylinder(bm_mc, (0.0, 0.18, 1.12), (0.0, 0.18, 1.19), 0.44, 0.38, segs=28, bevel=0.015)
    append_beveled_box(bm_ob, (0.0, -0.95, -0.88), (0.82, 1.75, 0.22), bevel=0.05)
    append_beveled_box(bm_ob, (0.0, 0.95, 0.96), (0.68, 1.25, 0.24), bevel=0.05, rot_euler=(-0.22, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        # Armored cheek fairings framing lateral ends of visor slit
        append_beveled_box(bm_ob, (sx * 1.02, -0.72, 0.38), (0.34, 0.92, 0.58), bevel=0.05, rot_euler=(0.0, 0.0, sx * -0.35))
        # Armored meridian spine bands
        append_beveled_box(bm_mc, (sx * 0.64, 0.85, 0.78), (0.16, 1.65, 0.14), bevel=0.025, rot_euler=(-0.18, sx * -0.45, 0.0))

    # 2. Visible Recessed Cockpit Interior + Menacing Beveled Forward Slit EXT_CanopyGlass
    # Interior cockpit tub, Sith bucket seat, pilot helmet silhouette, glowing crimson console
    append_beveled_box(bm_mc, (0.0, -0.75, 0.12), (1.36, 1.12, 0.14), bevel=0.03)
    append_beveled_box(bm_mc, (0.0, -0.38, 0.38), (0.56, 0.20, 0.52), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
    append_sphere(bm_mc, (0.0, -0.54, 0.48), 0.20, 0.22, 0.20, segs=24, rings=14)  # Sith pilot helmet
    append_beveled_box(bm_mc, (0.0, -1.24, 0.22), (0.92, 0.34, 0.22), bevel=0.03, rot_euler=(0.28, 0.0, 0.0))
    append_beveled_box(bm_em, (0.0, -1.12, 0.32), (0.66, 0.05, 0.11), bevel=0.01, segs=1, rot_euler=(0.30, 0.0, 0.0))
    for sx in (-0.52, 0.52):
        append_beveled_box(bm_em, (sx, -0.94, 0.28), (0.18, 0.05, 0.09), bevel=0.01, segs=1, rot_euler=(0.24, 0.0, sx * -0.45))

    # Curved 5-pane beveled forward slit visor canopy (128 deg wrap-around arc, flush with chin & brow!)
    n_panes = 5
    arc_deg = 128.0
    for k in range(n_panes):
        a0 = math.radians(-arc_deg * 0.5 + (arc_deg * k) / n_panes)
        a1 = math.radians(-arc_deg * 0.5 + (arc_deg * (k + 1)) / n_panes)
        p_bl = Vector((math.sin(a0) * 1.08, -0.60 - math.cos(a0) * 1.24, 0.14))
        p_br = Vector((math.sin(a1) * 1.08, -0.60 - math.cos(a1) * 1.24, 0.14))
        p_tr = Vector((math.sin(a1) * 0.98, -0.58 - math.cos(a1) * 1.04, 0.65))
        p_tl = Vector((math.sin(a0) * 0.98, -0.58 - math.cos(a0) * 1.04, 0.65))
        append_quad_plate(bm_gl, p_bl, p_br, p_tr, p_tl, thickness=0.045, bevel=0.01, segs=1)
        # Crisp beveled upper & lower slit bezel frames
        append_beam(bm_ob, p_bl, p_br, 0.09, 0.08, bevel=0.015)
        append_beam(bm_ob, p_tl, p_tr, 0.10, 0.09, bevel=0.018)
        # Vertical armored slit mullions separating panes
        append_beam(bm_mc, p_bl, p_tl, 0.075, 0.08, bevel=0.015)
        if k == n_panes - 1:
            append_beam(bm_mc, p_br, p_tr, 0.075, 0.08, bevel=0.015)

    # 3. Aft Twin Crimson-Red Ion Thruster Housing
    aft_eng_stations = [
        (1.65, 0.04, 1.04, 0.64),
        (2.35, 0.04, 1.08, 0.60),
        (2.92, 0.04, 1.02, 0.56),
    ]
    add_loft(
        bm_ob,
        [add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.84, bot_flat=0.84, segs=28, super_exp=0.72) for (y, cz, rx, rz) in aft_eng_stations],
        cap_start=True, cap_end=True,
    )
    append_beveled_box(bm_ch, (0.0, 2.38, 0.56), (0.64, 1.12, 0.14), bevel=0.03)
    add_louver_bank(bm_mc, (0.0, 2.25, 0.65), 4, 0.18, (0.50, 0.06, 0.07), tilt_x=0.38)

    engine_pts = []
    cannon_pts = []
    hinge_x = 1.82
    hinge_y = 0.25
    hinge_z = 0.0

    for side in (-1.0, 1.0):
        # Recessed Crimson-Red Ion Nozzle
        noz_c = (side * 0.54, 3.22, 0.04)
        noz_l = 0.80
        add_turbine_nozzle(bm_mc, bm_eng, noz_c, radius=0.41, length=noz_l, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((side * 0.54, noz_c[1] + noz_l * 0.46, 0.04))

        # Twin-Stage Forward Laser Cannon mounted cleanly on central pod lower cheek
        can_pod_c = (side * 0.84, -0.92, -0.46)
        append_beveled_box(bm_ob, can_pod_c, (0.34, 0.96, 0.28), bevel=0.04)
        append_beveled_box(bm_ch, (side * 0.84, -0.88, -0.32), (0.28, 0.72, 0.08), bevel=0.02)
        muzzle = add_laser_cannon(bm_mc, (side * 0.84, -1.12, -0.46), length=2.05, radius=0.068, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append((muzzle.x, muzzle.y, muzzle.z))

        # Fixed Horizontal Wing Strut & Rotational Actuator Hub at x = +-hinge_x
        append_cylinder(bm_mc, (side * 1.05, hinge_y, hinge_z), (side * hinge_x, hinge_y, hinge_z), 0.26, 0.24, segs=32, bevel=0.025)
        append_cylinder(bm_ch, (side * 1.24, hinge_y, hinge_z), (side * 1.56, hinge_y, hinge_z), 0.31, 0.31, segs=32, bevel=0.025)
        # Diagonal brace trusses locking horizontal wing strut solidly to pod
        append_cylinder(bm_mc, (side * 0.96, hinge_y, 0.52), (side * 1.62, hinge_y, 0.16), 0.065, 0.055, segs=24)
        append_cylinder(bm_mc, (side * 0.96, hinge_y, -0.52), (side * 1.62, hinge_y, -0.16), 0.065, 0.055, segs=24)
        # Fixed hub drum at hinge center
        append_cylinder(bm_ob, (side * (hinge_x - 0.10), hinge_y - 0.34, hinge_z), (side * (hinge_x - 0.10), hinge_y + 0.34, hinge_z), 0.26, 0.26, segs=32, bevel=0.02)

    make_mesh_object("SithFighter_PodChrome", bm_ch, mat=mat_chrome, parent=root, uv_scale=0.22)
    make_mesh_object("SithFighter_PodObsidian", bm_ob, mat=mat_obsidian, parent=root, uv_scale=0.24)
    make_mesh_object("SithFighter_PodMech", bm_mc, mat=mat_mech, parent=root, uv_scale=0.26)
    make_mesh_object("SithFighter_CanopyGlass", bm_gl, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=50.0)
    make_mesh_object("SithFighter_EngineGlow", bm_eng, mat=mat_eng, parent=root, uv_scale=0.30)
    make_mesh_object("SithFighter_DashEm", bm_em, mat=mat_dash, parent=root, uv_scale=0.30)

    # 4. Sculpted Thick Beveled Crescent-Scythe Wings (WingLeft = +X, WingRight = -X)
    for tag, side in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv = make_empty(tag, parent=root, location=(side * hinge_x, hinge_y, hinge_z))
        _build_sith_crescent_wing(side, piv, mat_chrome, mat_obsidian, mat_mech, mat_dash)

    # 5. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root, mat_obsidian, mat_mech,
        nose_pt=(0.0, -1.28, -0.78),
        left_pt=(0.94, 1.08, -0.76),
        right_pt=(-0.94, 1.08, -0.76),
        ground_z=-1.68,
        pad_scale=0.82,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "sith_fighter.glb")
    out_meta = os.path.join(meta_dir, "sith_fighter.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 3: sith_interceptor - SWTOR Mark VI Supremacy-Class Interceptor (~9.0m)
# ===========================================================================

def build_sith_interceptor(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("SithInterceptorRoot")

    # 2K PBR Materials (obsidian-charcoal, blood-crimson, tie_solar, titanium)
    mat_obs = make_pbr_hull_material(
        "SithInt_Obsidian",
        base_rgb=(0.14, 0.15, 0.18),
        accent_rgb=(0.62, 0.08, 0.09),
        metallic=0.56,
        roughness=0.36,
        weather=0.36,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=307,
    )
    mat_crim = make_pbr_hull_material(
        "SithInt_Crimson",
        base_rgb=(0.56, 0.07, 0.08),
        accent_rgb=(0.15, 0.15, 0.18),
        metallic=0.30,
        roughness=0.40,
        weather=0.32,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=313,
    )
    mat_solar = make_pbr_hull_material(
        "SithInt_Solar",
        base_rgb=(0.08, 0.09, 0.12),
        metallic=0.44,
        roughness=0.34,
        weather=0.22,
        panel_scale=10,
        style="tie_solar",
        size=tex_size,
        seed=317,
    )
    mat_ti = make_pbr_hull_material(
        "SithInt_Titanium",
        base_rgb=(0.31, 0.34, 0.39),
        metallic=0.76,
        roughness=0.34,
        weather=0.36,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=331,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.06, 0.03, 0.05), alpha=0.40)
    mat_eng = make_emissive_material("SithInt_EngineRed", rgb=(1.0, 0.12, 0.10), strength=5.8)
    mat_dash = make_emissive_material("SithInt_DashEm", rgb=(1.0, 0.24, 0.14), strength=4.2)

    bm_obs = bmesh.new()
    bm_crim = bmesh.new()
    bm_sol = bmesh.new()
    bm_ti = bmesh.new()
    bm_gl = bmesh.new()
    bm_eng = bmesh.new()
    bm_em = bmesh.new()

    # 1. Elongated Tapered Angular Armored Cockpit Fuselage (y = -3.88 nose to +3.75 stern)
    # Recessed upper cockpit deck between y = -1.7 and +1.0 (top <= z = 0.34)
    fuse_stations = [
        (-3.88, -0.06, 0.14, 0.10, 0.66),
        (-3.35, -0.06, 0.44, 0.24, 0.64),
        (-2.55, -0.08, 0.78, 0.38, 0.66),
        (-1.65, -0.10, 0.98, 0.44, 0.68),
        (-0.55, -0.10, 1.12, 0.46, 0.70),
        ( 0.55, -0.08, 1.16, 0.50, 0.70),
        ( 1.55, -0.02, 1.14, 0.62, 0.68),
        ( 2.55,  0.04, 1.08, 0.64, 0.68),
        ( 3.42,  0.06, 0.96, 0.56, 0.70),
        ( 3.72,  0.06, 0.74, 0.42, 0.72),
    ]
    fuse_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.84, bot_flat=0.82, segs=28, super_exp=se)
        for (y, cz, rx, rz, se) in fuse_stations
    ]
    add_loft(bm_obs, fuse_rings, cap_start=True, cap_end=True)

    # Angular blood-crimson nose spear carapace, dorsal spine ridge & ventral keel
    append_beveled_box(bm_crim, (0.0, -2.72, 0.24), (0.64, 1.65, 0.12), bevel=0.03, rot_euler=(-0.10, 0.0, 0.0))
    append_beveled_box(bm_obs, (0.0, -3.56, -0.05), (0.34, 0.68, 0.14), bevel=0.025)
    append_beveled_box(bm_obs, (0.0, 2.25, 0.70), (0.64, 2.45, 0.32), bevel=0.05)
    append_beveled_box(bm_crim, (0.0, 2.18, 0.88), (0.38, 2.05, 0.10), bevel=0.025)
    append_beveled_box(bm_ti, (0.0, -1.85, -0.58), (0.58, 2.25, 0.16), bevel=0.035)
    add_louver_bank(bm_ti, (0.0, 2.95, 0.74), 4, 0.18, (0.48, 0.06, 0.10), tilt_x=0.40)

    # 2. Recessed Dark-Tinted EXT_CanopyGlass Canopy + Pilot Interior
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_obs, (sx * 0.72, -0.35, 0.36), (0.22, 2.45, 0.20), bevel=0.035, rot_euler=(0.0, sx * -0.20, 0.0))
        append_beveled_box(bm_ti, (sx * 0.84, -0.35, 0.28), (0.14, 2.10, 0.10), bevel=0.02, rot_euler=(0.0, sx * -0.20, 0.0))
    # Menacing angular titanium brow hood over forward canopy nose
    append_beveled_box(bm_obs, (0.0, -1.58, 0.56), (0.86, 0.52, 0.18), bevel=0.03, rot_euler=(-0.38, 0.0, 0.0))
    append_beveled_box(bm_obs, (0.0, 1.18, 0.64), (0.84, 0.92, 0.42), bevel=0.06, rot_euler=(0.24, 0.0, 0.0))
    add_cockpit_interior_and_canopy(
        bm_obs, bm_ti, bm_gl, bm_em,
        center=(0.0, -0.35, 0.42),
        rx=0.65, ry=1.30, rz=0.56,
        style="fighter",
    )

    # 3. 2 Recessed Glowing Crimson Aft Ion Nozzles
    engine_pts = []
    cannon_pts = []
    for side in (-1.0, 1.0):
        # Armored stern thruster shroud fairing
        append_beveled_box(bm_obs, (side * 0.62, 3.18, 0.06), (0.82, 1.12, 0.88), bevel=0.06)
        append_beveled_box(bm_crim, (side * 0.88, 3.12, 0.06), (0.18, 0.92, 0.44), bevel=0.03)
        noz_c = (side * 0.62, 3.68, 0.06)
        noz_l = 0.84
        add_turbine_nozzle(bm_ti, bm_eng, noz_c, radius=0.44, length=noz_l, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((side * 0.62, noz_c[1] + noz_l * 0.46, 0.06))

    # 4. Twin Aggressive Forward-Projecting Dagger Wing Prongs (Port +X, Starboard -X)
    for side in (-1.0, 1.0):
        # Heavy lateral armored wing-root pylon connecting fuselage to outer bent-dagger elbow
        pylon_st = [
            (0.92, -1.15, 2.35, 0.30),
            (1.62, -0.95, 2.15, 0.25),
            (2.26, -0.78, 1.98, 0.20),
        ]
        add_lofted_wing_blade(bm_obs, side, pylon_st, dihedral_deg=0.0, z_shift=0.0)
        append_beveled_box(bm_crim, (side * 1.56, 0.48, 0.27), (0.88, 1.85, 0.08), bevel=0.02)
        append_beveled_box(bm_ti, (side * 1.56, 0.48, -0.25), (0.84, 1.72, 0.08), bevel=0.02)

        # Forward-thrusting armored inner dagger weapon housing & central prong spar (reaches y = -4.90!)
        prong_stations = [
            ( 1.65, 2.28,  0.00, 0.22, 0.28),
            ( 0.25, 2.28,  0.00, 0.24, 0.26),
            (-1.45, 2.24, -0.02, 0.22, 0.22),
            (-3.25, 2.14, -0.04, 0.16, 0.16),
            (-4.45, 2.02, -0.04, 0.10, 0.10),
            (-4.90, 1.96, -0.04, 0.04, 0.05),
        ]
        prong_rings = [
            add_fuselage_ring_faceted(py, side * px, pz, rx, rz, top_flat=0.80, bot_flat=0.80, segs=24, super_exp=0.65)
            for (py, px, pz, rx, rz) in prong_stations
        ]
        add_loft(bm_obs, prong_rings, cap_start=True, cap_end=True)
        # Blood-crimson spine strip & glowing tip sensor on central prong spar
        append_beam(bm_crim, (side * 2.28, 1.35, 0.22), (side * 2.04, -4.25, 0.06), 0.14, 0.09, bevel=0.02)
        append_beveled_box(bm_em, (side * 2.04, -4.32, 0.02), (0.06, 0.36, 0.06), bevel=0.01, segs=1)

        # Inner Prong Forward Laser Cannon (cleanly seated along inner prong housing!)
        can_housing = (side * 1.72, -1.35, -0.04)
        append_beveled_box(bm_ti, can_housing, (0.34, 1.12, 0.28), bevel=0.04)
        append_beveled_box(bm_obs, (side * 1.72, -1.28, 0.11), (0.28, 0.88, 0.08), bevel=0.02)
        muzzle = add_laser_cannon(bm_ti, (side * 1.72, -1.65, -0.04), length=2.55, radius=0.070, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append((muzzle.x, muzzle.y, muzzle.z))

        # Canted Upper & Lower Aggressive Dagger Wing Panels with tie_solar Collector Matrix
        for vz_sign, dihed in ((1.0, 41.0), (-1.0, -40.0)):
            hinge_orig = Vector((side * 2.24, 0.0, vz_sign * 0.06))
            # Build canted outer dagger blade (s from 0.0 out to 2.15 -> world x = +-3.85, z = +-1.52!)
            dag_stations = [
                (0.00, -1.95, 2.05, 0.15),
                (0.75, -3.15, 2.55, 0.12),
                (1.55, -4.35, 2.88, 0.095),
                (2.14, -4.86, 2.52, 0.065),
            ]
            rings = []
            for (s, y_le, y_te, ht) in dag_stations:
                r = [p + hinge_orig for p in airfoil_ring(side, s, y_le, y_te, ht, dihedral_deg=dihed)]
                rings.append(r)
            add_loft(bm_obs, rings, cap_start=True, cap_end=True)

            # Dark Energy Collector Rib Panels (tie_solar!) recessed cleanly on both faces
            for f_sign in (-1.0, 1.0):
                c0 = hinge_orig + wing_pt(side, 0.22, -1.65, f_sign * 0.135, dihed)
                c1 = hinge_orig + wing_pt(side, 1.88, -4.15, f_sign * 0.082, dihed)
                c2 = hinge_orig + wing_pt(side, 1.88,  2.18, f_sign * 0.082, dihed)
                c3 = hinge_orig + wing_pt(side, 0.22,  1.62, f_sign * 0.135, dihed)
                if f_sign > 0:
                    append_quad_plate(bm_sol, c0, c1, c2, c3, thickness=0.04, bevel=0.01)
                else:
                    append_quad_plate(bm_sol, c0, c3, c2, c1, thickness=0.04, bevel=0.01)

            # Beveled Titanium Perimeter Armor Rails & Diagonal Reinforcement Struts
            le_0 = hinge_orig + wing_pt(side, 0.02, -1.96, 0.0, dihed)
            le_1 = hinge_orig + wing_pt(side, 2.14, -4.86, 0.0, dihed)
            te_0 = hinge_orig + wing_pt(side, 0.02,  2.05, 0.0, dihed)
            te_1 = hinge_orig + wing_pt(side, 2.14,  2.52, 0.0, dihed)
            append_beam(bm_ti, le_0, le_1, 0.13, 0.15, bevel=0.025)
            append_beam(bm_ti, te_0, te_1, 0.11, 0.13, bevel=0.022)
            append_beam(bm_obs, le_1, te_1, 0.12, 0.14, bevel=0.022)

            # Cross-struts reinforcing the solar collector field (both inner & outer faces)
            for s_st, yf_s, ya_s, ho_s in ((0.68, -2.75, 2.15, 0.13), (1.36, -3.78, 2.48, 0.105)):
                for fs in (-1.0, 1.0):
                    ps0 = hinge_orig + wing_pt(side, s_st, yf_s, fs * ho_s, dihed)
                    ps1 = hinge_orig + wing_pt(side, s_st, ya_s, fs * ho_s, dihed)
                    append_beam(bm_ti, ps0, ps1, 0.075, 0.055, bevel=0.012)
            # Blood-crimson Sith tactical stripe along outer face of dagger wing
            cr0 = hinge_orig + wing_pt(side, 0.35, -1.10, vz_sign * 0.15, dihed)
            cr1 = hinge_orig + wing_pt(side, 1.72, -2.85, vz_sign * 0.10, dihed)
            append_beam(bm_crim, cr0, cr1, 0.24, 0.055, bevel=0.012)

    make_mesh_object("SithInt_HullObsidian", bm_obs, mat=mat_obs, parent=root, uv_scale=0.20)
    make_mesh_object("SithInt_HullCrimson", bm_crim, mat=mat_crim, parent=root, uv_scale=0.22)
    make_mesh_object("SithInt_SolarPanels", bm_sol, mat=mat_solar, parent=root, uv_scale=0.34)
    make_mesh_object("SithInt_TitaniumMech", bm_ti, mat=mat_ti, parent=root, uv_scale=0.26)
    make_mesh_object("SithInt_CanopyGlass", bm_gl, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    make_mesh_object("SithInt_EngineGlow", bm_eng, mat=mat_eng, parent=root, uv_scale=0.30)
    make_mesh_object("SithInt_DashEm", bm_em, mat=mat_dash, parent=root, uv_scale=0.30)

    # 5. Articulated 2-Phase LandingGear (clears lower dagger wingtips at z = -1.52!)
    build_articulated_landing_gear(
        root, mat_obs, mat_ti,
        nose_pt=(0.0, -2.55, -0.56),
        left_pt=(1.36, 1.48, -0.54),
        right_pt=(-1.36, 1.48, -0.54),
        ground_z=-1.72,
        pad_scale=0.86,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "sith_interceptor.glb")
    out_meta = os.path.join(meta_dir, "sith_interceptor.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 4: sith_bomber - SWTOR B-28 Extinction-Class Sith Bomber (~11.2m)
# ===========================================================================

def build_sith_bomber(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("SithBomberRoot")

    # 2K PBR Materials (heavy dark anthracite, weathered Sith crimson, industrial gunmetal)
    mat_anth = make_pbr_hull_material(
        "SithBmb_Anthracite",
        base_rgb=(0.18, 0.19, 0.22),
        accent_rgb=(0.56, 0.10, 0.08),
        metallic=0.46,
        roughness=0.44,
        weather=0.52,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=401,
    )
    mat_crim = make_pbr_hull_material(
        "SithBmb_Crimson",
        base_rgb=(0.54, 0.09, 0.08),
        accent_rgb=(0.24, 0.24, 0.26),
        metallic=0.28,
        roughness=0.46,
        weather=0.48,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=409,
    )
    mat_mech = make_pbr_hull_material(
        "SithBmb_Gunmetal",
        base_rgb=(0.27, 0.29, 0.33),
        metallic=0.74,
        roughness=0.38,
        weather=0.50,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=419,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.08, 0.05, 0.04), alpha=0.42)
    mat_eng = make_emissive_material("SithBmb_EngineOrange", rgb=(1.0, 0.28, 0.08), strength=5.6)
    mat_em = make_emissive_material("SithBmb_DashEm", rgb=(1.0, 0.42, 0.12), strength=4.2)

    bm_an = bmesh.new()
    bm_cr = bmesh.new()
    bm_mc = bmesh.new()
    bm_gl = bmesh.new()
    bm_eng = bmesh.new()
    bm_em = bmesh.new()

    # 1. Heavy Broad-Shouldered Central Assault Hull (y = -5.05 prow to +4.65 stern)
    hull_stations = [
        (-5.05, -0.05, 0.68, 0.34, 0.58),
        (-4.55, -0.04, 1.24, 0.58, 0.58),
        (-3.65, -0.02, 1.58, 0.78, 0.60),
        (-2.25,  0.00, 1.76, 0.86, 0.62),
        (-0.45,  0.02, 1.88, 0.88, 0.62),
        ( 1.45,  0.04, 1.92, 0.90, 0.62),
        ( 3.15,  0.06, 1.84, 0.88, 0.62),
        ( 4.25,  0.06, 1.62, 0.80, 0.64),
        ( 4.65,  0.06, 1.32, 0.66, 0.66),
    ]
    hull_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.86, bot_flat=0.84, segs=28, super_exp=se)
        for (y, cz, rx, rz, se) in hull_stations
    ]
    add_loft(bm_an, hull_rings, cap_start=True, cap_end=True)

    # Heavy beveled prow bumper, reactive nose armor slabs & dorsal armor deck
    append_beveled_box(bm_an, (0.0, -4.65, 0.24), (1.72, 1.10, 0.34), bevel=0.06, rot_euler=(-0.22, 0.0, 0.0))
    append_beveled_box(bm_cr, (0.0, -4.25, 0.56), (1.36, 1.45, 0.16), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
    append_beveled_box(bm_an, (0.0, 2.25, 0.96), (2.45, 3.85, 0.36), bevel=0.07)
    append_beveled_box(bm_cr, (0.0, 2.45, 1.18), (1.42, 2.85, 0.14), bevel=0.04)
    # Dorsal sensor dome & twin rear radiator louver trenches
    append_cylinder(bm_mc, (0.0, 1.45, 1.18), (0.0, 1.45, 1.48), 0.52, 0.44, segs=28, bevel=0.03)
    append_sphere(bm_an, (0.0, 1.45, 1.48), 0.38, 0.38, 0.22, segs=24, rings=14)
    for sx in (-1.0, 1.0):
        add_louver_bank(bm_mc, (sx * 0.96, 3.05, 1.12), 5, 0.28, (0.56, 0.08, 0.14), tilt_x=0.38)

    # 2. Stepped Armored Central Bridge Cockpit + Visible Interior & Multi-Pane EXT_CanopyGlass
    # Bridge base coaming sits cleanly ABOVE hull roof (z = 0.88), leaving interior unobstructed!
    append_beveled_box(bm_an, (0.0, -0.58, 1.32), (2.06, 1.65, 0.84), bevel=0.08)   # aft armored bridge bulkhead
    append_beveled_box(bm_an, (0.0, -1.95, 1.74), (1.84, 1.72, 0.18), bevel=0.05)   # armored bridge roof overhang
    append_beveled_box(bm_cr, (0.0, -1.65, 1.84), (1.28, 1.36, 0.08), bevel=0.025)
    append_beveled_box(bm_an, (0.0, -2.25, 0.92), (1.96, 2.05, 0.16), bevel=0.04)   # bridge floor sill

    # Visible bomber interior: side-by-side pilot & bombardier seats, helmets, glowing bomb-sight dash!
    for sx in (-0.42, 0.42):
        append_beveled_box(bm_mc, (sx, -1.62, 1.24), (0.46, 0.22, 0.54), bevel=0.04, rot_euler=(-0.16, 0.0, 0.0))
        append_sphere(bm_mc, (sx, -1.72, 1.44), 0.17, 0.19, 0.18, segs=24, rings=14)  # pilot/bombardier helmet
    append_beveled_box(bm_mc, (0.0, -2.62, 1.06), (1.42, 0.42, 0.28), bevel=0.04, rot_euler=(0.24, 0.0, 0.0))
    append_beveled_box(bm_em, (0.0, -2.44, 1.18), (1.16, 0.06, 0.14), bevel=0.01, segs=1, rot_euler=(0.28, 0.0, 0.0))

    # 5-Pane Armored Wrap-Around Beveled EXT_CanopyGlass Windshield
    w_bot = [
        Vector((-0.98, -1.55, 1.00)),
        Vector((-0.94, -2.62, 1.00)),
        Vector((-0.44, -3.12, 1.00)),
        Vector(( 0.44, -3.12, 1.00)),
        Vector(( 0.94, -2.62, 1.00)),
        Vector(( 0.98, -1.55, 1.00)),
    ]
    w_top = [
        Vector((-0.88, -1.42, 1.66)),
        Vector((-0.82, -2.28, 1.66)),
        Vector((-0.38, -2.68, 1.66)),
        Vector(( 0.38, -2.68, 1.66)),
        Vector(( 0.82, -2.28, 1.66)),
        Vector(( 0.88, -1.42, 1.66)),
    ]
    for i in range(5):
        append_quad_plate(bm_gl, w_bot[i], w_bot[i + 1], w_top[i + 1], w_top[i], thickness=0.055, bevel=0.012)
        append_beam(bm_an, w_bot[i], w_bot[i + 1], 0.11, 0.10, bevel=0.02)
        append_beam(bm_an, w_top[i], w_top[i + 1], 0.12, 0.10, bevel=0.02)
        append_beam(bm_mc, w_bot[i], w_top[i], 0.095, 0.095, bevel=0.018)
    append_beam(bm_mc, w_bot[-1], w_top[-1], 0.095, 0.095, bevel=0.018)

    # 3. Distinct Ventral Rotary Proton Bomb Bay & Recessed Ordnance Launch Tubes
    # Split armored ventral bay walls + fore/aft bulkheads forming a REAL recessed rotary bomb trough!
    append_beveled_box(bm_an, (0.0, -2.18, -1.14), (2.24, 0.62, 0.78), bevel=0.08)   # forward bomb-bay bulkhead
    append_beveled_box(bm_an, (0.0,  1.88, -1.14), (2.24, 0.66, 0.78), bevel=0.08)   # aft bomb-bay bulkhead
    append_beveled_box(bm_mc, (0.0, -0.18, -0.82), (1.72, 3.65, 0.18), bevel=0.03)   # dark inner bay ceiling
    # Exposed ventral rotary proton bomb drum inside the recessed trough!
    append_cylinder(bm_mc, (0.0, -1.86, -1.24), (0.0, 1.50, -1.24), 0.44, 0.44, segs=32, bevel=0.03)
    # 3 Visible Lower Proton Bombs seated radially on rotary rack (clearly visible from below/oblique!)
    for ang_deg in (212.0, 270.0, 328.0):
        ang = math.radians(ang_deg)
        bx = math.cos(ang) * 0.48
        bz = -1.24 + math.sin(ang) * 0.42
        append_cylinder(bm_mc, (bx, -1.48, bz), (bx, 1.12, bz), 0.15, 0.15, segs=24, bevel=0.02)
        append_sphere(bm_cr, (bx, -1.48, bz), 0.15, 0.19, 0.15, segs=24, rings=12)
        append_beveled_box(bm_em, (bx, -1.65, bz), (0.06, 0.06, 0.06), bevel=0.01, segs=1)
    # Flanking armored ventral bomb-bay cheek sponsons & angled blast doors
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_an, (sx * 1.02, -0.18, -1.14), (0.44, 4.10, 0.76), bevel=0.06)
        append_beveled_box(bm_an, (sx * 0.96, -0.18, -1.52), (0.16, 3.72, 0.46), bevel=0.03, rot_euler=(0.0, sx * 0.28, 0.0))
        append_beveled_box(bm_cr, (sx * 1.24, -0.18, -1.16), (0.10, 3.45, 0.26), bevel=0.02)
        # 2 Recessed Forward Ordnance / Proton Torpedo Launch Tubes per side (4 total!)
        for tx_off, tz_off in ((0.56, -0.78), (0.94, -0.96)):
            tx = sx * tx_off
            append_cylinder(bm_mc, (tx, -2.55, tz_off), (tx, -4.18, tz_off), 0.19, 0.17, segs=24, bevel=0.02)
            append_cylinder(bm_em, (tx, -4.08, tz_off), (tx, -4.16, tz_off), 0.10, 0.09, segs=24)

    # 4. Flanking Heavy Beveled Box-Wings with Armored Radiator Vents (Total span 11.20m!)
    engine_pts = []
    cannon_pts = []
    for side in (-1.0, 1.0):
        # Broad heavily-armored wing bridge connecting central hull (x = 1.65) to outer box-wing (x = 3.55)
        bridge_st = [
            (1.62, -2.45, 3.25, 0.52),
            (2.55, -2.25, 3.05, 0.44),
            (3.48, -2.05, 2.85, 0.38),
        ]
        add_lofted_wing_blade(bm_an, side, bridge_st, dihedral_deg=0.0, z_shift=0.02)
        append_beveled_box(bm_cr, (side * 2.58, 0.25, 0.46), (1.35, 3.45, 0.12), bevel=0.03)
        append_beveled_box(bm_mc, (side * 2.58, 0.25, -0.44), (1.28, 3.25, 0.12), bevel=0.03)

        # Heavy Flanking Box-Wing Outer Pod / Armored Cowl Assembly (x = 3.35 out to 5.60 -> 11.20m span!)
        # Main vertical/angled armored outer wall slab
        append_beveled_box(bm_an, (side * 5.22, -0.15, 0.08), (0.76, 7.65, 2.15), bevel=0.10)
        append_beveled_box(bm_cr, (side * 5.56, -0.35, 0.08), (0.14, 5.45, 0.88), bevel=0.03)
        # Forward armored pincer nose cap on box-wing
        pinc_yaw = side * 0.22
        append_beveled_box(bm_an, (side * 4.88, -4.12, 0.08), (1.05, 1.35, 1.68), bevel=0.09, rot_euler=(0.0, 0.0, pinc_yaw))
        append_beveled_box(bm_mc, (side * 4.84, -4.65, 0.08), (0.68, 0.42, 1.12), bevel=0.04, rot_euler=(0.0, 0.0, pinc_yaw))
        # Upper & Lower Sloped Box-Wing Armor Flanges (creating the signature heavy armored B-28 box profile!)
        append_beveled_box(bm_an, (side * 4.35, -0.10, 1.24), (1.92, 6.85, 0.42), bevel=0.08, rot_euler=(0.0, side * -0.26, 0.0))
        append_beveled_box(bm_cr, (side * 4.30, -0.35, 1.46), (1.28, 4.95, 0.12), bevel=0.03, rot_euler=(0.0, side * -0.26, 0.0))
        append_beveled_box(bm_an, (side * 4.35, -0.10, -1.04), (1.92, 6.65, 0.40), bevel=0.08, rot_euler=(0.0, side * 0.26, 0.0))
        # Outer Dorsal & Ventral Stabilizer Bumper Fins
        append_beveled_box(bm_an, (side * 5.42, 0.65, 1.48), (0.28, 4.85, 0.68), bevel=0.05, rot_euler=(0.0, side * -0.18, 0.0))
        append_beveled_box(bm_an, (side * 5.42, 0.85, -1.24), (0.28, 4.45, 0.56), bevel=0.05, rot_euler=(0.0, side * 0.18, 0.0))

        # Armored Radiator Vent Louver Banks (recessed along inner & outer faces of box-wings!)
        append_beveled_box(bm_mc, (side * 4.72, 0.20, 0.08), (0.26, 4.95, 1.38), bevel=0.04)
        add_louver_bank(bm_mc, (side * 4.55, 0.15, 0.08), 8, 0.52, (0.34, 0.10, 1.18), tilt_x=0.36)
        add_louver_bank(bm_mc, (side * 5.56, 1.85, 0.08), 5, 0.44, (0.18, 0.08, 1.05), tilt_x=0.42)
        # Forward box-wing targeting light / emitter strip
        append_beveled_box(bm_em, (side * 4.96, -4.78, 0.08), (0.32, 0.08, 0.24), bevel=0.015, segs=1)

        # 5. Heavy Forward Chin Laser Cannon (2 total)
        append_beveled_box(bm_mc, (side * 1.12, -3.05, -0.56), (0.48, 1.24, 0.42), bevel=0.05)
        append_beveled_box(bm_an, (side * 1.12, -2.95, -0.34), (0.42, 0.96, 0.12), bevel=0.025)
        muzzle = add_laser_cannon(bm_mc, (side * 1.12, -3.22, -0.56), length=2.15, radius=0.095, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append((muzzle.x, muzzle.y, muzzle.z))

        # 6. Large Recessed Glowing Crimson-Orange Rear Ion Thruster (2 total)
        # Armored stern thruster nacelle housing
        append_beveled_box(bm_an, (side * 1.22, 3.85, 0.12), (1.72, 1.68, 1.62), bevel=0.10)
        append_beveled_box(bm_cr, (side * 1.22, 3.92, 0.96), (1.32, 1.34, 0.16), bevel=0.03)
        noz_c = (side * 1.22, 4.48, 0.12)
        noz_l = 1.16
        add_turbine_nozzle(bm_mc, bm_eng, noz_c, radius=0.76, length=noz_l, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((side * 1.22, noz_c[1] + noz_l * 0.46, 0.12))

    make_mesh_object("SithBmb_HullAnthracite", bm_an, mat=mat_anth, parent=root, uv_scale=0.18)
    make_mesh_object("SithBmb_HullCrimson", bm_cr, mat=mat_crim, parent=root, uv_scale=0.20)
    make_mesh_object("SithBmb_MechGunmetal", bm_mc, mat=mat_mech, parent=root, uv_scale=0.24)
    make_mesh_object("SithBmb_CanopyGlass", bm_gl, mat=mat_glass, parent=root, uv_scale=0.28, smooth_deg=50.0)
    make_mesh_object("SithBmb_EngineGlow", bm_eng, mat=mat_eng, parent=root, uv_scale=0.28)
    make_mesh_object("SithBmb_DashEm", bm_em, mat=mat_em, parent=root, uv_scale=0.28)

    # 7. Articulated 2-Phase LandingGear (clears ventral bomb bay at z = -1.66!)
    build_articulated_landing_gear(
        root, mat_anth, mat_mech,
        nose_pt=(0.0, -3.62, -1.06),
        left_pt=(2.68, 1.55, -0.96),
        right_pt=(-2.68, 1.55, -0.96),
        ground_z=-2.28,
        pad_scale=1.12,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "sith_bomber.glb")
    out_meta = os.path.join(meta_dir, "sith_bomber.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 5: sith_fury - SWTOR Fury-Class Sith Lord Imperial Interceptor (~22.0m)
# ===========================================================================

def _build_fury_attack_wing(side, vz_sign, piv, mat_obs, mat_ti, mat_crim, mat_solar):
    """
    Build one of the 4 dramatic thick beveled swept attack wings of the
    Fury-Class Sith Lord Imperial Interceptor in local hinge coordinates.
    side = +1 (Left/+X) or -1 (Right/-X); vz_sign = +1 (Top) or -1 (Bottom).
    """
    bm_ob = bmesh.new()
    bm_ti = bmesh.new()
    bm_cr = bmesh.new()
    bm_so = bmesh.new()

    dihed = 25.0 if vz_sign > 0 else -23.0
    # Wing hinge sits at world x = +-4.15; span s = 7.55 * cos(25 deg) = 6.84 -> world x = +-11.0m (22.0m!)

    # 1. Heavy Titanium Hinge Sleeve & Root Actuator Knuckle at local (0, 0, 0)
    append_cylinder(bm_ti, (0.0, -1.35, 0.0), (0.0, 1.45, 0.0), 0.44, 0.44, segs=28, bevel=0.04)
    append_beveled_box(bm_ob, (side * 0.42, 0.05, 0.0), (0.96, 3.45, 0.62), bevel=0.08)

    # 2. Thick Multi-Station Lofted Swept Predatory Dagger Airfoil Wing
    # Sweeps boldly forward from ly = -2.85 at root out to razor dagger prow at ly = -7.65!
    # Trailing edge sweeps from ly = +3.35 out to serrated aft wingtip at ly = +3.95 / +1.45
    stations = [
        (0.10, -2.85, 3.35, 0.30),
        (1.85, -4.35, 3.65, 0.25),
        (4.15, -6.15, 3.85, 0.19),
        (6.35, -7.45, 2.95, 0.14),
        (7.55, -7.75, 1.25, 0.095),
    ]
    add_lofted_wing_blade(bm_ob, side, stations, dihedral_deg=dihed, z_shift=0.0)

    # 3. Recessed High-Precision tie_solar Collector Panels on Both Dorsal & Ventral Wing Faces
    for f_sign in (-1.0, 1.0):
        # Forward solar bay
        p0 = wing_pt(side, 0.85, -3.15, f_sign * 0.255, dihed)
        p1 = wing_pt(side, 6.20, -6.82, f_sign * 0.135, dihed)
        p2 = wing_pt(side, 6.20, -1.65, f_sign * 0.145, dihed)
        p3 = wing_pt(side, 0.85, -0.35, f_sign * 0.265, dihed)
        if f_sign > 0:
            append_quad_plate(bm_so, p0, p1, p2, p3, thickness=0.055, bevel=0.012)
        else:
            append_quad_plate(bm_so, p0, p3, p2, p1, thickness=0.055, bevel=0.012)

        # Aft solar bay
        q0 = wing_pt(side, 0.85,  0.25, f_sign * 0.255, dihed)
        q1 = wing_pt(side, 5.65, -0.95, f_sign * 0.145, dihed)
        q2 = wing_pt(side, 5.65,  2.65, f_sign * 0.135, dihed)
        q3 = wing_pt(side, 0.85,  2.75, f_sign * 0.235, dihed)
        if f_sign > 0:
            append_quad_plate(bm_so, q0, q1, q2, q3, thickness=0.055, bevel=0.012)
        else:
            append_quad_plate(bm_so, q0, q3, q2, q1, thickness=0.055, bevel=0.012)

    # 4. Brushed Titanium Leading/Trailing Armor Rails, Spine Spar & Blood-Crimson Chevrons
    le_a = wing_pt(side, 0.12, -2.88, 0.0, dihed)
    le_b = wing_pt(side, 7.55, -7.75, 0.0, dihed)
    te_a = wing_pt(side, 0.12,  3.35, 0.0, dihed)
    te_b = wing_pt(side, 4.15,  3.85, 0.0, dihed)
    te_c = wing_pt(side, 7.55,  1.25, 0.0, dihed)
    append_beam(bm_ti, le_a, le_b, 0.24, 0.30, bevel=0.04)
    append_beam(bm_ti, te_a, te_b, 0.22, 0.26, bevel=0.035)
    append_beam(bm_ti, te_b, te_c, 0.20, 0.22, bevel=0.035)
    append_beam(bm_ob, le_b, te_c, 0.24, 0.22, bevel=0.035)  # armored outer wingtip edge

    # Heavy central spanwise titanium structural spar separating forward & aft solar bays
    for fs in (-1.0, 1.0):
        sp0 = wing_pt(side, 0.45, -0.05, fs * 0.28, dihed)
        sp1 = wing_pt(side, 6.95, -1.85, fs * 0.13, dihed)
        append_beam(bm_ti, sp0, sp1, 0.34, 0.12, bevel=0.022)
        # 2 chordwise reinforcement cross-ribs
        for s_r, yf_r, ya_r, ho_r in ((2.55, -4.72, 3.38, 0.24), (4.85, -6.32, 3.22, 0.18)):
            r0 = wing_pt(side, s_r, yf_r, fs * ho_r, dihed)
            r1 = wing_pt(side, s_r, ya_r, fs * ho_r, dihed)
            append_beam(bm_ti, r0, r1, 0.18, 0.10, bevel=0.018)

    # Blood-crimson Sith Lord imperial accent stripes along outer face of wing
    cr_a = wing_pt(side, 0.75, -2.55, vz_sign * 0.29, dihed)
    cr_b = wing_pt(side, 6.75, -6.72, vz_sign * 0.15, dihed)
    append_beam(bm_cr, cr_a, cr_b, 0.48, 0.09, bevel=0.02)

    tag = piv.name
    make_mesh_object(tag + "_Obsidian", bm_ob, mat=mat_obs, parent=piv, uv_scale=0.14)
    make_mesh_object(tag + "_Titanium", bm_ti, mat=mat_ti, parent=piv, uv_scale=0.18)
    make_mesh_object(tag + "_Crimson", bm_cr, mat=mat_crim, parent=piv, uv_scale=0.16)
    make_mesh_object(tag + "_Solar", bm_so, mat=mat_solar, parent=piv, uv_scale=0.28)


def build_sith_fury(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("SithFuryRoot")

    # 2K PBR Materials (matte Sith obsidian, brushed titanium, blood-crimson, tie_solar)
    mat_obs = make_pbr_hull_material(
        "SithFury_Obsidian",
        base_rgb=(0.13, 0.14, 0.16),
        accent_rgb=(0.54, 0.07, 0.08),
        metallic=0.38,
        roughness=0.50,
        weather=0.38,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=503,
    )
    mat_ti = make_pbr_hull_material(
        "SithFury_Titanium",
        base_rgb=(0.35, 0.38, 0.43),
        metallic=0.76,
        roughness=0.34,
        weather=0.36,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=509,
    )
    mat_crim = make_pbr_hull_material(
        "SithFury_Crimson",
        base_rgb=(0.56, 0.06, 0.07),
        accent_rgb=(0.16, 0.16, 0.18),
        metallic=0.30,
        roughness=0.38,
        weather=0.30,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=521,
    )
    mat_solar = make_pbr_hull_material(
        "SithFury_Solar",
        base_rgb=(0.07, 0.08, 0.11),
        metallic=0.45,
        roughness=0.32,
        weather=0.20,
        panel_scale=12,
        style="tie_solar",
        size=tex_size,
        seed=541,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.07, 0.03, 0.04), alpha=0.40)
    mat_eng = make_emissive_material("SithFury_EngineRed", rgb=(1.0, 0.11, 0.09), strength=6.0)
    mat_em = make_emissive_material("SithFury_BridgeEm", rgb=(1.0, 0.24, 0.14), strength=4.6)

    bm_ob = bmesh.new()
    bm_ti = bmesh.new()
    bm_cr = bmesh.new()
    bm_gl = bmesh.new()
    bm_eng = bmesh.new()
    bm_em = bmesh.new()

    # 1. Central Armored Command Hull (broad predatory Imperial wedge, y = -4.8 to +8.3)
    hull_stations = [
        (-4.85, 0.00, 2.35, 0.92, 0.56),
        (-3.40, 0.02, 2.95, 1.12, 0.58),
        (-1.20, 0.04, 3.65, 1.28, 0.60),
        ( 1.20, 0.06, 4.18, 1.38, 0.62),
        ( 3.60, 0.08, 4.32, 1.42, 0.62),
        ( 6.10, 0.10, 4.12, 1.38, 0.62),
        ( 7.80, 0.12, 3.68, 1.26, 0.64),
        ( 8.35, 0.12, 3.25, 1.10, 0.66),
    ]
    hull_rings = [
        add_fuselage_ring_faceted(y, 0.0, cz, rx, rz, top_flat=0.88, bot_flat=0.86, segs=28, super_exp=se)
        for (y, cz, rx, rz, se) in hull_stations
    ]
    add_loft(bm_ob, hull_rings, cap_start=True, cap_end=True)

    # Ventral armored reactor belly, boarding ramp bay & upper deck stepped plates
    append_beveled_box(bm_ob, (0.0, 1.65, -1.36), (4.65, 8.85, 0.42), bevel=0.10)
    append_beveled_box(bm_ti, (0.0, -1.85, -1.52), (2.25, 3.45, 0.20), bevel=0.04)  # ventral boarding ramp
    append_beveled_box(bm_ob, (0.0, 2.25, 1.34), (5.65, 8.20, 0.34), bevel=0.09)
    # Recessed forward central docking collar bay between the twin mandibles!
    append_cylinder(bm_ti, (0.0, -4.65, 0.02), (0.0, -5.65, 0.02), 1.04, 0.92, segs=32, bevel=0.05)
    append_cylinder(bm_ob, (0.0, -5.55, 0.02), (0.0, -5.85, 0.02), 0.72, 0.62, segs=28, bevel=0.03)
    append_beveled_box(bm_em, (0.0, -5.86, 0.02), (0.84, 0.06, 0.18), bevel=0.015, segs=1)

    # 2. Twin Recessed Forward Docking Mandibles (extending cleanly to y = -10.15!)
    cannon_pts = []
    for side in (-1.0, 1.0):
        mand_stations = [
            (-3.80, 2.28,  0.04, 1.05, 0.86),
            (-5.40, 2.22,  0.02, 0.96, 0.78),
            (-7.20, 2.08,  0.00, 0.82, 0.64),
            (-8.85, 1.94, -0.02, 0.62, 0.46),
            (-9.85, 1.84, -0.02, 0.38, 0.30),
            (-10.18, 1.80, -0.02, 0.22, 0.18),
        ]
        mand_rings = [
            add_fuselage_ring_faceted(py, side * px, pz, rx, rz, top_flat=0.84, bot_flat=0.84, segs=24, super_exp=0.60)
            for (py, px, pz, rx, rz) in mand_stations
        ]
        add_loft(bm_ob, mand_rings, cap_start=True, cap_end=True)

        # Blood-crimson war-stripes, brushed titanium prow trim & inner docking guide rails
        append_beveled_box(bm_cr, (side * 2.08, -6.85, 0.66), (0.96, 4.45, 0.14), bevel=0.035, rot_euler=(-0.09, 0.0, side * 0.06))
        append_beveled_box(bm_ti, (side * 1.24, -6.95, 0.02), (0.24, 4.35, 0.56), bevel=0.04, rot_euler=(0.0, 0.0, side * 0.05))
        append_beveled_box(bm_em, (side * 1.12, -7.15, 0.02), (0.06, 3.25, 0.12), bevel=0.015, segs=1, rot_euler=(0.0, 0.0, side * 0.05))
        append_beveled_box(bm_ti, (side * 2.92, -5.85, 0.02), (0.22, 3.85, 0.44), bevel=0.04, rot_euler=(0.0, 0.0, side * 0.07))
        # Forward mandible tip sensor bumper
        append_beveled_box(bm_ti, (side * 1.82, -10.05, -0.02), (0.48, 0.36, 0.36), bevel=0.04)

        # Heavy Forward Mandible Laser Cannon (2 total, recessed under inner mandible shoulder!)
        append_beveled_box(bm_ti, (side * 1.62, -5.45, -0.52), (0.68, 1.95, 0.56), bevel=0.07)
        muzzle = add_laser_cannon(bm_ti, (side * 1.62, -5.85, -0.52), length=4.55, radius=0.145, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append((muzzle.x, muzzle.y, muzzle.z))

    # 3. Elevated Stepped Sith Command Bridge + Illuminated Bridge Interior & Wrap-Around EXT_CanopyGlass
    # Tier-1 stepped armored pedestal (z = 1.34 to 1.88)
    append_beveled_box(bm_ob, (0.0, -0.45, 1.62), (4.45, 6.45, 0.60), bevel=0.10)
    append_beveled_box(bm_ti, (0.0, -0.55, 1.90), (3.85, 5.65, 0.18), bevel=0.04)
    # Aft armored bridge bulkhead wall enclosing rear of bridge cleanly (y = 0.25 to +2.45)
    append_beveled_box(bm_ob, (0.0, 1.45, 2.48), (3.65, 2.25, 1.24), bevel=0.10)
    # Stepped overhanging Imperial bridge armored roof cap (z = 2.96 to 3.36)
    append_beveled_box(bm_ob, (0.0, -0.65, 3.12), (3.42, 5.15, 0.32), bevel=0.08)
    append_beveled_box(bm_cr, (0.0, -0.35, 3.30), (2.24, 3.95, 0.12), bevel=0.03)
    append_beveled_box(bm_ti, (0.0, -3.10, 3.06), (2.25, 0.58, 0.16), bevel=0.03, rot_euler=(-0.18, 0.0, 0.0))

    # Illuminated Sith Lord Bridge Interior (unobstructed beneath wrap-around glass z = 1.98..2.94!)
    # Central raised Sith Lord command chair + twin forward helm officer seats + silhouettes
    append_beveled_box(bm_ti, (0.0, -0.15, 2.38), (0.78, 0.32, 0.86), bevel=0.05, rot_euler=(-0.14, 0.0, 0.0))
    append_sphere(bm_ti, (0.0, -0.28, 2.68), 0.22, 0.24, 0.24, segs=24, rings=12)  # Sith Lord silhouette
    for sx in (-0.98, 0.98):
        append_beveled_box(bm_ti, (sx, -1.45, 2.28), (0.56, 0.24, 0.62), bevel=0.04, rot_euler=(-0.16, 0.0, 0.0))
        append_sphere(bm_ti, (sx, -1.56, 2.52), 0.18, 0.20, 0.20, segs=24, rings=12)
    # Central Circular Crimson Holoterminal Pedestal + Glowing Sith Holoprojector Core!
    append_cylinder(bm_ti, (0.0, -1.25, 1.96), (0.0, -1.25, 2.34), 0.52, 0.42, segs=24, bevel=0.03)
    append_cylinder(bm_em, (0.0, -1.25, 2.34), (0.0, -1.25, 2.46), 0.34, 0.30, segs=24)
    append_sphere(bm_em, (0.0, -1.25, 2.66), 0.18, 0.18, 0.18, segs=24, rings=12)  # floating holo globe!
    # Forward curved helm instrument consoles + glowing crimson MFD screens
    append_beveled_box(bm_ti, (0.0, -2.55, 2.12), (2.25, 0.54, 0.36), bevel=0.04, rot_euler=(0.24, 0.0, 0.0))
    append_beveled_box(bm_em, (0.0, -2.35, 2.26), (1.88, 0.08, 0.16), bevel=0.015, segs=1, rot_euler=(0.28, 0.0, 0.0))

    # 7-Pane Wrap-Around Segmented Imperial EXT_CanopyGlass Bridge Viewport
    b_bot = [
        Vector((-1.82,  0.32, 1.98)),
        Vector((-1.82, -1.25, 1.98)),
        Vector((-1.52, -2.58, 1.98)),
        Vector((-0.68, -3.48, 1.98)),
        Vector(( 0.68, -3.48, 1.98)),
        Vector(( 1.52, -2.58, 1.98)),
        Vector(( 1.82, -1.25, 1.98)),
        Vector(( 1.82,  0.32, 1.98)),
    ]
    b_top = [
        Vector((-1.62,  0.32, 2.96)),
        Vector((-1.62, -1.12, 2.96)),
        Vector((-1.34, -2.26, 2.96)),
        Vector((-0.58, -3.02, 2.96)),
        Vector(( 0.58, -3.02, 2.96)),
        Vector(( 1.34, -2.26, 2.96)),
        Vector(( 1.62, -1.12, 2.96)),
        Vector(( 1.62,  0.32, 2.96)),
    ]
    for i in range(7):
        append_quad_plate(bm_gl, b_bot[i], b_bot[i + 1], b_top[i + 1], b_top[i], thickness=0.075, bevel=0.015)
        append_beam(bm_ob, b_bot[i], b_bot[i + 1], 0.16, 0.14, bevel=0.025)
        append_beam(bm_ob, b_top[i], b_top[i + 1], 0.18, 0.16, bevel=0.025)
        append_beam(bm_ti, b_bot[i], b_top[i], 0.14, 0.14, bevel=0.022)
    append_beam(bm_ti, b_bot[-1], b_top[-1], 0.14, 0.14, bevel=0.022)

    # 4. Sculpted Dorsal Armored Ridge Running Aft to Heavy 5-Thruster Stern Deck
    append_beveled_box(bm_ob, (0.0, 5.15, 2.02), (2.45, 5.85, 1.12), bevel=0.14)
    append_beveled_box(bm_cr, (0.0, 5.05, 2.62), (1.36, 4.95, 0.18), bevel=0.04)
    append_beveled_box(bm_ti, (0.0, 5.35, 2.74), (0.64, 4.25, 0.22), bevel=0.04)
    # Twin aft dorsal communication blades & stern radiator louver banks
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_ti, (sx * 1.15, 6.25, 2.68), (0.14, 1.65, 0.85), bevel=0.025, rot_euler=(-0.32, sx * -0.18, 0.0))
        add_louver_bank(bm_ti, (sx * 1.95, 5.45, 1.56), 5, 0.58, (0.95, 0.14, 0.24), tilt_x=0.38)

    # 5. 5 Glowing Crimson Rear Sublight Thrusters (1 Large Central Core + 4 Flanking Twin-Stacked!)
    engine_pts = []
    # Heavy armored stern thruster collar around central core turbine
    append_cylinder(bm_ob, (0.0, 7.15, 0.18), (0.0, 8.35, 0.18), 1.48, 1.38, segs=32, bevel=0.08)
    c_noz = (0.0, 8.55, 0.18)
    c_len = 1.62
    add_turbine_nozzle(bm_ti, bm_eng, c_noz, radius=1.10, length=c_len, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
    engine_pts.append((0.0, c_noz[1] + c_len * 0.46, 0.18))

    # 4 Flanking Twin-Stacked Stern Nozzles (Port upper/lower + Starboard upper/lower)
    for side in (-1.0, 1.0):
        # Armored vertical stern pod housing the twin stacked engines
        append_beveled_box(bm_ob, (side * 2.82, 7.45, 0.18), (1.72, 2.15, 2.75), bevel=0.14)
        append_beveled_box(bm_cr, (side * 3.64, 7.45, 0.18), (0.18, 1.65, 1.85), bevel=0.04)
        for z_eng in (0.92, -0.56):
            fn_c = (side * 2.82, 8.28, z_eng)
            fn_l = 1.22
            add_turbine_nozzle(bm_ti, bm_eng, fn_c, radius=0.58, length=fn_l, dir_vec=(0.0, 1.0, 0.0), vane_count=8)
            engine_pts.append((side * 2.82, fn_c[1] + fn_l * 0.46, z_eng))

    # Fixed Shoulder Wing-Hinge Housings & Drums for the 4 Folding Attack Wings
    hinge_x = 4.15
    hinge_y = 2.15
    hinge_z_top = 1.02
    hinge_z_bot = -0.84
    for side in (-1.0, 1.0):
        for hz in (hinge_z_top, hinge_z_bot):
            append_beveled_box(bm_ob, (side * (hinge_x - 0.35), hinge_y, hz), (0.95, 3.65, 0.78), bevel=0.08)
            append_cylinder(bm_ti, (side * hinge_x, hinge_y - 1.65, hz), (side * hinge_x, hinge_y + 1.75, hz), 0.36, 0.36, segs=28, bevel=0.03)

    make_mesh_object("SithFury_HullObsidian", bm_ob, mat=mat_obs, parent=root, uv_scale=0.12)
    make_mesh_object("SithFury_MechTitanium", bm_ti, mat=mat_ti, parent=root, uv_scale=0.16)
    make_mesh_object("SithFury_HullCrimson", bm_cr, mat=mat_crim, parent=root, uv_scale=0.14)
    make_mesh_object("SithFury_BridgeGlass", bm_gl, mat=mat_glass, parent=root, uv_scale=0.22, smooth_deg=50.0)
    make_mesh_object("SithFury_EngineGlow", bm_eng, mat=mat_eng, parent=root, uv_scale=0.22)
    make_mesh_object("SithFury_BridgeEm", bm_em, mat=mat_em, parent=root, uv_scale=0.24)

    # 6. 4 Sculpted Thick Beveled Swept Attack Wings (WingTopLeft, WingTopRight, WingBottomLeft, WingBottomRight)
    wing_specs = [
        ("WingTopLeft",     1.0,  1.0, hinge_z_top),
        ("WingTopRight",   -1.0,  1.0, hinge_z_top),
        ("WingBottomLeft",  1.0, -1.0, hinge_z_bot),
        ("WingBottomRight", -1.0, -1.0, hinge_z_bot),
    ]
    for tag, side, vz_sign, hz in wing_specs:
        piv = make_empty(tag, parent=root, location=(side * hinge_x, hinge_y, hz))
        _build_fury_attack_wing(side, vz_sign, piv, mat_obs, mat_ti, mat_crim, mat_solar)

    # 7. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root, mat_obs, mat_ti,
        nose_pt=(0.0, -5.20, -1.18),
        left_pt=(2.85, 3.85, -1.24),
        right_pt=(-2.85, 3.85, -1.24),
        ground_z=-3.10,
        pad_scale=1.85,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "sith_fury.glb")
    out_meta = os.path.join(meta_dir, "sith_fury.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

BUILDERS = {
    "aurek": build_aurek,
    "sith_fighter": build_sith_fighter,
    "sith_interceptor": build_sith_interceptor,
    "sith_bomber": build_sith_bomber,
    "sith_fury": build_sith_fury,
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(
        description="Build Wave 1 KOTOR & SWTOR Old Republic / Sith Empire AAA Starships."
    )
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Repository root directory containing assets/og/.",
    )
    parser.add_argument(
        "--meta-dir",
        default="",
        help="Directory for ship meta JSON files (default: <repo-root>/tools/_rebuild_meta).",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Optional comma-separated subset of ship IDs to build.",
    )
    parser.add_argument(
        "--tex-size",
        type=int,
        default=2048,
        help="PBR texture resolution in pixels (default: 2048).",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    if args.meta_dir:
        meta_dir = args.meta_dir if os.path.isabs(args.meta_dir) else os.path.join(repo_root, args.meta_dir)
    else:
        meta_dir = os.path.join(repo_root, "tools", "_rebuild_meta")
    os.makedirs(meta_dir, exist_ok=True)

    if args.only.strip():
        targets = [s.strip() for s in args.only.split(",") if s.strip()]
    else:
        targets = list(BUILDERS.keys())

    for ship_id in targets:
        if ship_id not in BUILDERS:
            raise ValueError(f"Unknown ship ID '{ship_id}'. Valid IDs: {list(BUILDERS.keys())}")
        print(f"=== Building AAA Starfighter: {ship_id} (tex={args.tex_size}) ===")
        meta = BUILDERS[ship_id](repo_root, meta_dir, tex_size=args.tex_size)
        print(
            f"DONE {ship_id}: tris={meta['triangles']} max_d={meta['raw_max_d']}m "
            f"engines={len(meta['engines3d'])} cannons={len(meta['cannons'])}"
        )


if __name__ == "__main__":
    main()
