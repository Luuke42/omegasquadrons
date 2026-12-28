#!/usr/bin/env python3
"""
Omega Squadrons 87-Ship Photorealistic AAA Overhaul - Wave 1 Imperial Heavy/Specials & Chiss.
Blender 5.3+ headless builder script. Strictly 7-bit ASCII.

Builds and exports 5 film-reference AAA craft with 2K packed PBR textures (Albedo, Normal, ORM),
multi-layered beveled armor plating, mechanical greebles, visible cockpit interiors beneath
EXT_CanopyGlass, articulated 2-phase LandingGear, clean wing-fold pivots, and exact Godot metadata:
  1. assault_gunboat  - Cygnus Alpha-Class Xg-1 Star Wing Imperial Assault Gunboat (~14m)
  2. missile_boat     - Cygnus Missile Boat (~14m)
  3. skipray          - Sienar GAT-12 Skipray Blastboat (~18m)
  4. clawcraft        - Chiss Ascendancy Nssis-Class Clawcraft (~9m)
  5. vt49             - Imperial VT-49 Decimator Heavy Assault Gunship (~24m)

Coordinate Convention (Blender world space):
  -Y = Nose (Forward), +Y = Stern (Aft), +Z = Up, -Z = Down, +X = Port, -X = Starboard.
"""

import argparse
import math
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

from starfighter_aaa_lib import (
    clear_scene,
    make_mesh_object,
    make_empty,
    add_loft,
    ellipse_ring,
    append_beveled_box,
    append_cylinder,
    append_sphere,
    append_prism_extrude,
    add_turbine_nozzle,
    add_laser_cannon,
    build_articulated_landing_gear,
    make_pbr_hull_material,
    make_canopy_glass_material,
    make_emissive_material,
    export_starfighter_glb,
)


# ===========================================================================
# Shared High-Detail AAA Mechanical & Architectural Helpers
# ===========================================================================

def _ortho_basis(dir_vec):
    d = Vector(dir_vec).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = d.cross(ref).normalized()
    v = d.cross(u).normalized()
    return u, v, d


def append_toroidal_loft(bm, rings, mat_idx=0):
    """Loft a closed loop of cross-section rings (last connects back to first) for hollow bells/rims."""
    vrings = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]
    nr = len(vrings)
    ns = len(vrings[0])
    for i in range(nr):
        r0 = vrings[i]
        r1 = vrings[(i + 1) % nr]
        for j in range(ns):
            jn = (j + 1) % ns
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
            except ValueError:
                pass


def append_blade_vane(bm, p_in, p_out, axis_d, thick, width, mat_idx=0):
    """Create a sleek knife-edge turbine stator blade between p_in and p_out."""
    v0 = Vector(p_in)
    v1 = Vector(p_out)
    rad = v1 - v0
    if rad.length < 1e-5:
        return
    r_hat = rad.normalized()
    d_hat = Vector(axis_d).normalized()
    t_hat = d_hat.cross(r_hat)
    if t_hat.length < 1e-5:
        return
    t_hat.normalize()
    ht = thick * 0.5
    hw = width * 0.5
    c0 = [
        v0 - d_hat * hw - t_hat * ht,
        v0 + d_hat * hw - t_hat * ht * 0.65,
        v0 + d_hat * hw + t_hat * ht * 0.65,
        v0 - d_hat * hw + t_hat * ht,
    ]
    c1 = [
        v1 - d_hat * hw * 0.85 - t_hat * ht * 0.75,
        v1 + d_hat * hw * 0.85 - t_hat * ht * 0.50,
        v1 + d_hat * hw * 0.85 + t_hat * ht * 0.50,
        v1 - d_hat * hw * 0.85 + t_hat * ht * 0.75,
    ]
    add_loft(bm, [c0, c1], cap_start=True, cap_end=True, mat_idx=mat_idx)


def add_hollow_turbine_exhaust(
    bm_mech,
    bm_glow,
    center,
    radius,
    length=1.0,
    dir_vec=(0.0, 1.0, 0.0),
    vane_count=8,
    outer_ribs=8,
    slam_petals=0,
    mat_mech=0,
    mat_glow=0,
):
    """
    Build a recessed, glowing Star Wars ion turbine nozzle:
      1. Calls shared add_turbine_nozzle for the armored forward shroud and core assembly.
      2. Extends a true hollow 32-seg beveled annular exhaust bell aft of the collar so the
         recessed plasma core, radial stator blades, and turbine cone are vividly visible
         from all stern angles (never blocked by a solid end-cap!).
      3. Adds external cooling strake ribs and optional SLAM vectoring shroud petals.
    Returns the exact world-space exhaust aperture exit point for engine_pts.
    """
    c = Vector(center)
    u, v, d = _ortho_basis(dir_vec)

    # 1. Shared library turbine collar & core housing
    add_turbine_nozzle(
        bm_mech,
        bm_glow,
        center=c,
        radius=radius,
        length=length,
        dir_vec=d,
        vane_count=vane_count,
        mat_mech=mat_mech,
        mat_glow=mat_glow,
    )

    # 2. True hollow 32-seg beveled annular exhaust bell extending from 0.44*L to 0.78*L
    segs = 32
    profile = [
        (0.44, 1.06),
        (0.60, 1.01),
        (0.75, 0.94),
        (0.78, 0.90),
        (0.76, 0.83),
        (0.63, 0.80),
        (0.505, 0.78),
        (0.44, 0.90),
    ]
    rings = []
    for t_frac, r_frac in profile:
        ring = []
        ax_pt = c + d * (length * t_frac)
        rad = radius * r_frac
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            pt = ax_pt + (u * math.cos(ang) + v * math.sin(ang)) * rad
            ring.append(pt)
        rings.append(ring)
    append_toroidal_loft(bm_mech, rings, mat_idx=mat_mech)

    # 3. Exposed deeply recessed glowing plasma emitter disc + incandescent inner core
    if bm_glow is not None:
        append_cylinder(
            bm_glow,
            c + d * (length * 0.508),
            c + d * (length * 0.555),
            radius * 0.78,
            radius * 0.75,
            segs=28,
            mat_idx=mat_glow,
        )
        append_cylinder(
            bm_glow,
            c + d * (length * 0.550),
            c + d * (length * 0.585),
            radius * 0.50,
            radius * 0.42,
            segs=24,
            mat_idx=mat_glow,
        )

    # 4. Exposed radial turbine stator blades & central exhaust cone inside the hollow bell
    append_cylinder(
        bm_mech,
        c + d * (length * 0.52),
        c + d * (length * 0.67),
        radius * 0.25,
        radius * 0.06,
        segs=24,
        mat_idx=mat_mech,
    )
    for k in range(vane_count):
        ang = (2.0 * math.pi * k) / vane_count
        r_dir = u * math.cos(ang) + v * math.sin(ang)
        p_in = c + d * (length * 0.585) + r_dir * (radius * 0.21)
        p_out = c + d * (length * 0.595) + r_dir * (radius * 0.80)
        append_blade_vane(
            bm_mech,
            p_in,
            p_out,
            d,
            thick=radius * 0.048,
            width=length * 0.075,
            mat_idx=mat_mech,
        )

    # 5. External cooling strake ribs around the outer shroud
    for k in range(outer_ribs):
        ang = (2.0 * math.pi * k) / outer_ribs + (math.pi / max(1, outer_ribs))
        r_dir = u * math.cos(ang) + v * math.sin(ang)
        p_a = c - d * (length * 0.30) + r_dir * (radius * 1.13)
        p_b = c + d * (length * 0.68) + r_dir * (radius * 1.00)
        append_blade_vane(
            bm_mech,
            p_a,
            p_b,
            r_dir,
            thick=radius * 0.085,
            width=radius * 0.14,
            mat_idx=mat_mech,
        )

    # 6. Optional heavy SLAM overboost thrust-vectoring shroud petals
    if slam_petals > 0:
        for k in range(slam_petals):
            ang = (2.0 * math.pi * k) / slam_petals
            r_dir = u * math.cos(ang) + v * math.sin(ang)
            t_dir = d.cross(r_dir).normalized()
            # Outer beveled armored vectoring petal
            p_f = c + d * (length * 0.20) + r_dir * (radius * 1.24)
            p_r = c + d * (length * 0.84) + r_dir * (radius * 1.06)
            w_p = radius * 0.42
            th_p = radius * 0.09
            r0 = [
                p_f - t_dir * w_p - r_dir * th_p,
                p_f + t_dir * w_p - r_dir * th_p,
                p_f + t_dir * (w_p * 0.85) + r_dir * th_p,
                p_f - t_dir * (w_p * 0.85) + r_dir * th_p,
            ]
            r1 = [
                p_r - t_dir * (w_p * 0.72) - r_dir * (th_p * 0.75),
                p_r + t_dir * (w_p * 0.72) - r_dir * (th_p * 0.75),
                p_r + t_dir * (w_p * 0.58) + r_dir * (th_p * 0.75),
                p_r - t_dir * (w_p * 0.58) + r_dir * (th_p * 0.75),
            ]
            add_loft(bm_mech, [r0, r1], cap_start=True, cap_end=True, mat_idx=mat_mech)
            # Hydraulic actuator rod
            append_cylinder(
                bm_mech,
                c - d * (length * 0.18) + r_dir * (radius * 1.26),
                c + d * (length * 0.52) + r_dir * (radius * 1.20),
                radius * 0.055,
                radius * 0.045,
                segs=24,
                mat_idx=mat_mech,
            )

    return tuple(c + d * (length * 0.76))


def add_recessed_missile_tube(bm_mech, bm_trim, front_center, radius, depth=0.55, dir_vec=(0.0, -1.0, 0.0)):
    """Build a genuine hollow recessed circular missile/torpedo tube with beveled rim and warhead tip."""
    c = Vector(front_center)
    u, v, d = _ortho_basis(dir_vec)
    segs = 24
    # Hollow beveled muzzle collar ring (extends slightly proud and recesses cleanly inward)
    profile = [
        (0.08, 1.04),
        (0.07, 0.80),
        (-depth * 0.65, 0.78),
        (-0.04, 1.08),
    ]
    rings = []
    for ax_off, r_fac in profile:
        ax_pt = c + d * ax_off
        rad = radius * r_fac
        rings.append([
            ax_pt + (u * math.cos(2.0 * math.pi * k / segs) + v * math.sin(2.0 * math.pi * k / segs)) * rad
            for k in range(segs)
        ])
    append_toroidal_loft(bm_mech, rings)
    # Recessed warhead nose cone peeking inside the hollow bore
    append_cylinder(
        bm_trim,
        c - d * (depth * 0.56),
        c - d * (depth * 0.06),
        radius * 0.62,
        radius * 0.14,
        segs=24,
    )


def add_thick_quad_pane(bm, p0, p1, p2, p3, thickness=0.032, mat_idx=0):
    """Create a watertight thin beveled glass pane from 4 corner points so normals never flip."""
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    n = (v1 - v0).cross(v3 - v0)
    if n.length < 1e-6:
        return
    n.normalize()
    off = n * (thickness * 0.5)
    r_front = [v0 + off, v1 + off, v2 + off, v3 + off]
    r_back = [v0 - off, v1 - off, v2 - off, v3 - off]
    add_loft(bm, [r_back, r_front], cap_start=True, cap_end=True, mat_idx=mat_idx)


def add_faceted_imperial_cockpit(
    bm_hull,
    bm_trim,
    bm_mech,
    bm_glass,
    bm_em,
    center,
    width=1.75,
    length=3.10,
    height=1.05,
    crew=1,
    brow_overhang=0.22,
):
    """
    Build an open-interior armored angular Imperial cockpit/bridge module:
      - Recessed dark cockpit tub floor & aft bulkhead (zero clipping behind glass!)
      - Pilot (or dual-crew) bucket seats, headrests, helmet silhouettes, control sticks
      - Angled instrument console with glowing tactical MFD screens
      - Multi-pane watertight EXT_CanopyGlass windscreen + angled cheek panes + side windows
      - Heavy beveled Imperial armored roof, overhanging brow visor, side sills, and mullions
    Center is the floor-center of the cockpit tub.
    """
    cx, cy, cz = center
    hw = width * 0.5
    hl = length * 0.5

    # 1. Dark recessed cockpit floor, low side coamings, and aft armored bulkhead
    append_beveled_box(bm_mech, (cx, cy + hl * 0.08, cz - 0.08), (width * 0.96, length * 0.96, 0.16), bevel=0.025, segs=1)
    append_beveled_box(bm_trim, (cx, cy + hl * 0.88, cz + height * 0.48), (width * 1.02, length * 0.28, height * 0.96), bevel=0.05, segs=2)

    # 2. Crew bucket seats, pilot helmets, and glowing forward instrument dash
    seat_xs = [cx] if crew == 1 else [cx - width * 0.22, cx + width * 0.22]
    for sx in seat_xs:
        # Seat pan + angled backrest + headrest
        append_beveled_box(bm_mech, (sx, cy + hl * 0.22, cz + height * 0.14), (0.50, 0.52, 0.14), bevel=0.03, segs=1)
        append_beveled_box(
            bm_mech,
            (sx, cy + hl * 0.44, cz + height * 0.46),
            (0.48, 0.15, height * 0.62),
            bevel=0.03,
            segs=1,
            rot_euler=(-0.20, 0.0, 0.0),
        )
        # Pilot shoulders & Imperial flight helmet silhouette
        append_beveled_box(bm_mech, (sx, cy + hl * 0.28, cz + height * 0.38), (0.44, 0.26, 0.30), bevel=0.05, segs=1)
        append_sphere(bm_mech, (sx, cy + hl * 0.24, cz + height * 0.64), 0.16, 0.17, 0.17, segs=24, rings=14)
        # Control yoke column
        append_cylinder(
            bm_mech,
            (sx, cy - hl * 0.26, cz + 0.04),
            (sx, cy - hl * 0.18, cz + height * 0.36),
            0.032,
            0.028,
            segs=24,
        )

    # Slanted forward instrument console + glowing MFD panels
    append_beveled_box(
        bm_mech,
        (cx, cy - hl * 0.56, cz + height * 0.24),
        (width * 0.78, length * 0.34, height * 0.44),
        bevel=0.04,
        segs=1,
        rot_euler=(0.30, 0.0, 0.0),
    )
    if bm_em is not None:
        mfd_count = 2 if crew == 1 else 3
        for idx in range(mfd_count):
            fx = 0.0 if mfd_count == 1 else (-0.24 + 0.48 * idx / (mfd_count - 1))
            append_beveled_box(
                bm_em,
                (cx + fx * width, cy - hl * 0.42, cz + height * 0.38),
                (width * (0.24 if crew == 1 else 0.18), 0.05, height * 0.18),
                bevel=0.01,
                segs=1,
                rot_euler=(0.38, 0.0, 0.0),
            )

    # 3. Faceted canopy corner coordinates (5 glazed panes: center front, 2 angled front-corners, 2 side)
    # Lower sill points (slightly wider) and upper roof-rim points (sloped inward & aft)
    y_bot_f = cy - hl * 0.96
    y_bot_c = cy - hl * 0.55
    y_bot_r = cy + hl * 0.68
    z_bot = cz + height * 0.12

    y_top_f = cy - hl * 0.44
    y_top_c = cy - hl * 0.16
    y_top_r = cy + hl * 0.72
    z_top = cz + height * 0.94

    w_bf = hw * 0.56
    w_bc = hw * 0.98
    w_br = hw * 1.02

    w_tf = hw * 0.44
    w_tc = hw * 0.76
    w_tr = hw * 0.80

    # Key 3D vertices
    bl_f = (cx + w_bf, y_bot_f, z_bot)
    br_f = (cx - w_bf, y_bot_f, z_bot)
    bl_c = (cx + w_bc, y_bot_c, z_bot + 0.04)
    br_c = (cx - w_bc, y_bot_c, z_bot + 0.04)
    bl_r = (cx + w_br, y_bot_r, z_bot + 0.06)
    br_r = (cx - w_br, y_bot_r, z_bot + 0.06)

    tl_f = (cx + w_tf, y_top_f, z_top)
    tr_f = (cx - w_tf, y_top_f, z_top)
    tl_c = (cx + w_tc, y_top_c, z_top)
    tr_c = (cx - w_tc, y_top_c, z_top)
    tl_r = (cx + w_tr, y_top_r, z_top + 0.04)
    tr_r = (cx - w_tr, y_top_r, z_top + 0.04)

    # Watertight EXT_CanopyGlass panes
    add_thick_quad_pane(bm_glass, br_f, bl_f, tl_f, tr_f, thickness=0.032)
    add_thick_quad_pane(bm_glass, bl_f, bl_c, tl_c, tl_f, thickness=0.032)
    add_thick_quad_pane(bm_glass, br_c, br_f, tr_f, tr_c, thickness=0.032)
    add_thick_quad_pane(bm_glass, bl_c, bl_r, tl_r, tl_c, thickness=0.032)
    add_thick_quad_pane(bm_glass, br_r, br_c, tr_c, tr_r, thickness=0.032)

    # 4. Armored beveled roof cap + overhanging forward brow visor
    roof_poly = [
        (cx - w_tf * 1.08, y_top_f - brow_overhang),
        (cx + w_tf * 1.08, y_top_f - brow_overhang),
        (cx + w_tc * 1.08, y_top_c - brow_overhang * 0.45),
        (cx + w_tr * 1.08, y_top_r + 0.20),
        (cx - w_tr * 1.08, y_top_r + 0.20),
        (cx - w_tc * 1.08, y_top_c - brow_overhang * 0.45),
    ]
    append_prism_extrude(bm_hull, roof_poly, z_top - 0.02, z_top + 0.16, bevel=0.045, segs=2, axis="Z")
    # Stepped top roof armor plate
    roof_top_poly = [(px * 0.80 + cx * 0.20, py * 0.92 + cy * 0.08) for (px, py) in roof_poly]
    append_prism_extrude(bm_trim, roof_top_poly, z_top + 0.14, z_top + 0.24, bevel=0.03, segs=1, axis="Z")

    # 5. Crisp beveled structural mullions framing every glass pane
    mr = max(0.038, width * 0.028)
    mullion_pairs = [
        (bl_f, tl_f),
        (br_f, tr_f),
        (bl_c, tl_c),
        (br_c, tr_c),
        (bl_r, tl_r),
        (br_r, tr_r),
        (bl_f, br_f),
        (bl_f, bl_c),
        (br_f, br_c),
        (bl_c, bl_r),
        (br_c, br_r),
        (tl_f, tr_f),
        (tl_f, tl_c),
        (tr_f, tr_c),
        (tl_c, tl_r),
        (tr_c, tr_r),
    ]
    for pa, pb in mullion_pairs:
        append_cylinder(bm_trim, pa, pb, mr, mr, segs=24, bevel=0.0)


def _add_turret_barrel(bm, base_pos, length=3.0, radius=0.085, dir_vec=(0.0, -1.0, 0.0)):
    """Compact multi-stage turret cannon barrel (breech sleeve, cooling jacket, barrel, flash hider)."""
    p0 = Vector(base_pos)
    d = Vector(dir_vec).normalized()
    append_cylinder(bm, p0, p0 + d * (length * 0.28), radius * 1.65, radius * 1.38, segs=24, bevel=radius * 0.10)
    append_cylinder(bm, p0 + d * (length * 0.26), p0 + d * (length * 0.56), radius * 1.25, radius * 1.12, segs=24)
    append_cylinder(bm, p0 + d * (length * 0.54), p0 + d * (length * 0.90), radius * 0.82, radius * 0.68, segs=24)
    append_cylinder(bm, p0 + d * (length * 0.88), p0 + d * length, radius * 0.92, radius * 1.06, segs=24)


def add_turret_cupola(
    bm_hull,
    bm_trim,
    bm_mech,
    bm_em,
    center,
    radius=1.05,
    height=0.80,
    dir_vec=(0.0, -1.0, 0.0),
    barrel_len=3.0,
    barrel_rad=0.095,
    twin_stacked=False,
    flip_z=False,
):
    """
    Build a sculpted 3D Imperial rotating armored turret cupola with circular barbette ring,
    beveled armored dome, sighting optic hood, trunnion drums, rear capacitor bustle, and
    twin (or quad twin-stacked) heavy laser/ion cannon barrels.
    """
    c = Vector(center)
    z_sign = -1.0 if flip_z else 1.0
    d = Vector(dir_vec).normalized()
    up = Vector((0.0, 0.0, z_sign))
    right = d.cross(up)
    if right.length < 1e-5:
        right = Vector((1.0, 0.0, 0.0))
    else:
        right.normalize()

    # 1. Armored circular turret barbette base ring
    append_cylinder(
        bm_trim,
        c - up * (height * 0.16),
        c + up * (height * 0.22),
        radius * 1.18,
        radius * 1.08,
        segs=32,
        bevel=radius * 0.05,
    )
    # Recessed turret traverse gear ring
    append_cylinder(
        bm_mech,
        c + up * (height * 0.18),
        c + up * (height * 0.34),
        radius * 1.00,
        radius * 0.98,
        segs=32,
    )

    # 2. Main sculpted beveled armored cupola housing (multi-ring 32-seg dome/frustum)
    append_cylinder(
        bm_hull,
        c + up * (height * 0.30),
        c + up * (height * 0.88),
        radius * 0.96,
        radius * 0.72,
        segs=32,
        bevel=radius * 0.10,
    )
    # Top armored hatch lid + beveled periscope/targeting optic hood
    append_cylinder(
        bm_trim,
        c + up * (height * 0.84),
        c + up * (height * 1.02),
        radius * 0.56,
        radius * 0.44,
        segs=24,
        bevel=radius * 0.04,
    )
    optic_pos = c + up * (height * 0.82) + d * (radius * 0.48)
    append_beveled_box(bm_trim, optic_pos, (radius * 0.48, radius * 0.52, height * 0.32), bevel=0.04, segs=1)
    if bm_em is not None:
        append_beveled_box(
            bm_em,
            optic_pos + d * (radius * 0.26),
            (radius * 0.34, radius * 0.06, height * 0.12),
            bevel=0.01,
            segs=1,
        )

    # Rear armored capacitor / cooling bustle
    bustle_pos = c + up * (height * 0.56) - d * (radius * 0.78)
    append_beveled_box(bm_trim, bustle_pos, (radius * 1.06, radius * 0.62, height * 0.52), bevel=0.05, segs=2)

    # 3. Side elevation trunnion drums & heavy cannon cradles
    lat_sep = radius * 0.58 if not twin_stacked else radius * 0.74
    for sgn in (-1.0, 1.0):
        trun_in = c + up * (height * 0.56) + right * (sgn * radius * 0.65)
        trun_out = c + up * (height * 0.56) + right * (sgn * (lat_sep + radius * 0.24))
        append_cylinder(bm_mech, trun_in, trun_out, radius * 0.24, radius * 0.21, segs=24, bevel=0.025)
        if twin_stacked:
            # Quad-laser turret: twin over-under cannon barrels on each side (4 barrels total)
            for z_off in (-barrel_rad * 1.65, barrel_rad * 1.65):
                b_base = c + up * (height * 0.56 + z_off) + right * (sgn * lat_sep) + d * (radius * 0.25)
                _add_turret_barrel(bm_mech, b_base, length=barrel_len, radius=barrel_rad * 0.82, dir_vec=d)
        else:
            # Twin-barrel turret
            b_base = c + up * (height * 0.56) + right * (sgn * lat_sep) + d * (radius * 0.25)
            add_laser_cannon(bm_mech, b_base, length=barrel_len, radius=barrel_rad, dir_vec=d)

    return tuple(c + up * (height * 0.70))


def add_wedge_fuselage_loft(bm, stations, segs_per_edge=None):
    """
    Loft an angular 8-point beveled octagonal Imperial wedge fuselage across stations:
      station = (y, w_mid, w_top, w_bot, z_top, z_mid_hi, z_mid_lo, z_bot)
    Creates crisp beveled chine facets cleanly from nose to stern.
    """
    rings = []
    for (y, wm, wt, wb, zt, zmh, zml, zb) in stations:
        ring = [
            (wt, y, zt),
            (wm, y, zmh),
            (wm, y, zml),
            (wb, y, zb),
            (-wb, y, zb),
            (-wm, y, zml),
            (-wm, y, zmh),
            (-wt, y, zt),
        ]
        rings.append(ring)
    add_loft(bm, rings, cap_start=True, cap_end=True)


def add_swept_airfoil_wing(bm, span_stations, mirror_x=False):
    """
    Loft a chamfered 8-point swept beveled airfoil wing across spanwise stations:
      station = (x, y_le, y_te, z_center, half_thick)
    If mirror_x is True, negates x and reverses ring winding for clean outward normals.
    """
    rings = []
    for (x, yle, yte, zc, ht) in span_stations:
        sx = -x if mirror_x else x
        ch = max(0.15, yte - yle)
        y_f1 = yle + ch * 0.14
        y_f2 = yle + ch * 0.78
        ht_edge = ht * 0.30
        ring = [
            (sx, yle, zc + ht_edge),
            (sx, y_f1, zc + ht),
            (sx, y_f2, zc + ht * 0.88),
            (sx, yte, zc + ht_edge),
            (sx, yte, zc - ht_edge),
            (sx, y_f2, zc - ht * 0.88),
            (sx, y_f1, zc - ht),
            (sx, yle, zc - ht_edge),
        ]
        if mirror_x:
            ring = list(reversed(ring))
        rings.append(ring)
    add_loft(bm, rings, cap_start=True, cap_end=True)


# ===========================================================================
# SHIP 1: Cygnus Alpha-Class Xg-1 Star Wing Imperial Assault Gunboat (~14m)
# ===========================================================================

def build_assault_gunboat(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("AssaultGunboat")

    # 2K PBR Imperial Material Suite
    mat_hull = make_pbr_hull_material(
        "Xg1_ImperialGrey",
        base_rgb=(0.66, 0.69, 0.73),
        accent_rgb=(0.30, 0.34, 0.39),
        metallic=0.26,
        roughness=0.44,
        weather=0.42,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=101,
    )
    mat_trim = make_pbr_hull_material(
        "Xg1_DarkSlate",
        base_rgb=(0.31, 0.34, 0.39),
        accent_rgb=(0.20, 0.22, 0.26),
        metallic=0.38,
        roughness=0.46,
        weather=0.48,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=102,
    )
    mat_mech = make_pbr_hull_material(
        "Xg1_Gunmetal",
        base_rgb=(0.20, 0.22, 0.25),
        metallic=0.74,
        roughness=0.36,
        weather=0.40,
        panel_scale=12,
        style="gunmetal",
        size=tex_size,
        seed=103,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.13), alpha=0.40)
    mat_glow = make_emissive_material("Xg1_IonAmber", rgb=(1.0, 0.56, 0.14), strength=5.4)
    mat_em = make_emissive_material("Xg1_CockpitMFD", rgb=(0.26, 0.86, 1.0), strength=3.8)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    # 1. Faceted Angular Imperial Wedge Fuselage (Lambda-inspired industrial nose-to-stern loft)
    # Upper deck stays flat at z<=0.48 under the entire cockpit (y=-4.5..-1.6) so interior never clips!
    hull_stations = [
        (-6.20, 0.42, 0.26, 0.28, -0.05, -0.15, -0.45, -0.58),
        (-5.25, 0.96, 0.62, 0.68, 0.34, 0.12, -0.56, -0.76),
        (-4.40, 1.32, 0.88, 0.96, 0.45, 0.22, -0.64, -0.86),
        (-1.68, 1.78, 1.24, 1.34, 0.48, 0.30, -0.76, -1.02),
        (-0.85, 1.88, 1.32, 1.42, 1.22, 0.72, -0.80, -1.06),
        (1.10, 1.94, 1.38, 1.46, 1.34, 0.78, -0.82, -1.08),
        (3.10, 1.90, 1.32, 1.42, 1.28, 0.74, -0.76, -1.00),
        (4.55, 1.72, 1.16, 1.24, 1.06, 0.62, -0.64, -0.86),
        (5.05, 1.54, 1.02, 1.10, 0.88, 0.50, -0.52, -0.72),
    ]
    add_wedge_fuselage_loft(bm_hull, hull_stations)

    # Multi-layered stepped beveled armor plates & nose chisel crest
    append_beveled_box(bm_trim, (0.0, -5.55, 0.16), (0.64, 1.35, 0.24), bevel=0.05, segs=2, rot_euler=(0.30, 0.0, 0.0))
    append_beveled_box(bm_hull, (0.0, 1.25, 1.40), (1.80, 5.20, 0.32), bevel=0.07, segs=2)
    append_beveled_box(bm_trim, (0.0, 1.85, 1.62), (0.96, 4.95, 0.34), bevel=0.06, segs=2)
    # Ventral armored keel plate & sensor strip
    append_beveled_box(bm_trim, (0.0, -0.40, -1.06), (1.72, 6.80, 0.22), bevel=0.06, segs=2)
    append_beveled_box(bm_mech, (0.0, -4.60, -0.72), (0.52, 1.35, 0.20), bevel=0.03, segs=1)

    # Flank beveled armor cheek overlays + side radiator vent slats + sensor blisters
    for sgn in (-1.0, 1.0):
        # Upper flank armor panel
        append_beveled_box(
            bm_trim,
            (sgn * 1.78, 0.45, 0.42),
            (0.32, 4.10, 0.62),
            bevel=0.05,
            segs=2,
            rot_euler=(0.0, sgn * 0.22, 0.0),
        )
        # Forward cheek intake louver box
        append_beveled_box(bm_hull, (sgn * 1.52, -2.55, 0.08), (0.58, 2.25, 0.68), bevel=0.06, segs=2)
        for k in range(5):
            yk = -3.35 + k * 0.38
            append_beveled_box(bm_mech, (sgn * 1.80, yk, 0.10), (0.08, 0.18, 0.44), bevel=0.015, segs=1)
        # Aft flank heat-sink radiator fins & hydraulic conduits
        for k in range(6):
            yk = 2.05 + k * 0.38
            append_beveled_box(bm_mech, (sgn * 1.86, yk, 0.36), (0.12, 0.12, 0.56), bevel=0.015, segs=1)
        append_cylinder(bm_mech, (sgn * 1.55, -0.80, 0.92), (sgn * 1.48, 3.80, 0.88), 0.065, 0.065, segs=24)

    # 2. Sloped Armored Forward Cockpit + Visible Interior under EXT_CanopyGlass
    add_faceted_imperial_cockpit(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_glass,
        bm_em,
        center=(0.0, -3.05, 0.48),
        width=1.68,
        length=2.95,
        height=0.98,
        crew=1,
        brow_overhang=0.20,
    )
    # Smooth armored dorsal transition fairing cleanly aft of cockpit bulkhead into dorsal spine
    append_beveled_box(bm_hull, (0.0, -0.95, 1.22), (1.36, 1.38, 0.64), bevel=0.08, segs=2, rot_euler=(-0.08, 0.0, 0.0))

    # 3. Twin Recessed Twin-Tube Concussion Missile Launcher Bays flanking the nose
    for sgn in (-1.0, 1.0):
        # Armored cheek housing fairing
        append_beveled_box(bm_hull, (sgn * 1.06, -4.10, -0.26), (0.64, 2.20, 0.72), bevel=0.06, segs=2)
        append_beveled_box(bm_trim, (sgn * 1.08, -5.08, -0.02), (0.62, 0.48, 0.12), bevel=0.025, segs=1)
        # Twin stacked recessed circular concussion missile launch tubes per side (4 total)
        for z_t in (-0.12, -0.44):
            add_recessed_missile_tube(bm_mech, bm_trim, (sgn * 1.06, -5.20, z_t), radius=0.135, depth=0.52)

    # 4. Tall Fixed Beveled Dorsal Stabilizer Fin (Lambda / Xg-1 silhouette)
    fin_poly = [
        (-0.45, 1.30),
        (4.35, 1.15),
        (4.70, 6.75),
        (2.85, 6.85),
    ]
    append_prism_extrude(bm_hull, fin_poly, -0.18, 0.18, bevel=0.055, segs=2, axis="X")
    # Tapered upper fin extension + raised armored flank plates
    fin_upper = [
        (1.10, 3.30),
        (4.42, 3.25),
        (4.65, 6.70),
        (2.92, 6.78),
    ]
    append_prism_extrude(bm_trim, fin_upper, -0.20, 0.20, bevel=0.035, segs=1, axis="X")
    # Mid-fin stepped armor panels & leading-edge guard
    fin_panel = [
        (0.35, 1.75),
        (3.85, 1.70),
        (4.05, 4.95),
        (2.15, 5.05),
    ]
    append_prism_extrude(bm_hull, fin_panel, -0.23, 0.23, bevel=0.03, segs=1, axis="X")
    append_cylinder(bm_mech, (0.0, -0.40, 1.45), (0.0, 2.86, 6.80), 0.085, 0.055, segs=24)
    # Dorsal fin sensor blister & tip antenna
    append_beveled_box(bm_trim, (0.0, 3.80, 6.84), (0.34, 1.70, 0.26), bevel=0.04, segs=2)
    append_cylinder(bm_mech, (0.0, 2.95, 6.88), (0.0, 1.85, 6.88), 0.042, 0.018, segs=24)

    # 5. Four Fixed Cannons (2 Chin Laser Cannons + 2 Wing-Root Cheek Ion Cannons)
    cannon_pts = []
    for sgn in (1.0, -1.0):
        # Chin laser cannon on lower armored nose pylon
        append_beveled_box(bm_trim, (sgn * 0.62, -3.55, -0.82), (0.30, 1.15, 0.30), bevel=0.04, segs=1)
        tip_chin = add_laser_cannon(bm_mech, (sgn * 0.62, -3.55, -0.90), length=2.65, radius=0.072, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip_chin))
        # Wing-root ion cannon fixed solidly on hull cheek ahead of hinge (never detaches!)
        append_beveled_box(bm_trim, (sgn * 1.66, -1.55, 0.22), (0.44, 1.55, 0.38), bevel=0.05, segs=2)
        tip_ion = add_laser_cannon(bm_mech, (sgn * 1.72, -1.85, 0.22), length=2.85, radius=0.086, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip_ion))

    # 6. Two Recessed Warm-Amber Rear Ion Turbine Exhausts
    # Armored stern engine shroud housing surrounding both bells
    append_beveled_box(bm_trim, (0.0, 4.48, 0.08), (3.18, 1.15, 1.66), bevel=0.08, segs=2)
    append_beveled_box(bm_mech, (0.0, 4.92, 0.08), (0.32, 0.65, 1.28), bevel=0.03, segs=1)
    engine_pts = []
    for sgn in (1.0, -1.0):
        ep = add_hollow_turbine_exhaust(
            bm_mech,
            bm_glow,
            center=(sgn * 0.94, 4.55, 0.06),
            radius=0.66,
            length=1.08,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            outer_ribs=6,
        )
        engine_pts.append(ep)

    # 7. Fuselage Wing-Root Hinge Clevis Brackets at (+-1.68, +1.05, -0.35)
    hinge_x, hinge_y, hinge_z = 1.68, 1.05, -0.35
    for sgn in (1.0, -1.0):
        append_cylinder(
            bm_mech,
            (sgn * hinge_x, hinge_y - 1.45, hinge_z),
            (sgn * hinge_x, hinge_y + 2.05, hinge_z),
            0.38,
            0.36,
            segs=28,
            bevel=0.04,
        )
        # Forward and aft clevis knuckle collars on fuselage
        for dy_c in (-1.30, 1.85):
            append_beveled_box(bm_trim, (sgn * (hinge_x - 0.10), hinge_y + dy_c, hinge_z), (0.72, 0.42, 0.84), bevel=0.05, segs=2)

    # Finalize core fuselage meshes
    make_mesh_object("Xg1_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.18, smooth_deg=28.0)
    make_mesh_object("Xg1_ArmorTrim", bm_trim, mat=mat_trim, parent=root, uv_scale=0.22, smooth_deg=30.0)
    make_mesh_object("Xg1_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.26, smooth_deg=36.0)
    make_mesh_object("Xg1_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=25.0)
    make_mesh_object("Xg1_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=42.0)
    make_mesh_object("Xg1_CockpitGlow", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=30.0)

    # 8. Two Cleanly Hinged Lower Folding Wings (WingLeft / WingRight)
    for tag, sgn in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv = make_empty(tag, parent=root, location=(sgn * hinge_x, hinge_y, hinge_z))
        bm_wh = bmesh.new()
        bm_wt = bmesh.new()
        bm_wm = bmesh.new()
        mirror = sgn < 0.0

        # Interlocking cylindrical root hinge sleeve centered at local (0, 0, 0)
        append_cylinder(bm_wm, (0.0, -1.05, 0.0), (0.0, 1.60, 0.0), 0.31, 0.30, segs=28, bevel=0.03)

        # Swept beveled lower airfoil blade extending outward ~5.30m at ~24 deg downward anhedral
        wing_stations = [
            (-0.08, -1.55, 2.15, 0.00, 0.21),
            (0.65, -1.45, 2.18, -0.28, 0.19),
            (2.20, -0.68, 2.24, -0.96, 0.15),
            (3.95, 0.10, 2.26, -1.72, 0.11),
            (5.32, 0.72, 2.22, -2.32, 0.075),
        ]
        add_swept_airfoil_wing(bm_wh, wing_stations, mirror_x=mirror)

        # Stepped armored wing overlay plates (upper & lower faces) & transverse ribs
        anhedral_rot = (0.0, sgn * 0.412, 0.0)
        append_beveled_box(
            bm_wt,
            (sgn * 1.95, 0.52, -0.84),
            (2.55, 1.92, 0.34),
            bevel=0.04,
            segs=2,
            rot_euler=anhedral_rot,
        )
        append_beveled_box(
            bm_wh,
            (sgn * 3.72, 1.15, -1.62),
            (1.90, 1.38, 0.24),
            bevel=0.035,
            segs=2,
            rot_euler=anhedral_rot,
        )
        # Structural chordwise ribs & leading edge armor rail
        for rx_s, ry_s, rz_s, rlen in ((1.10, 0.40, -0.47, 2.95), (2.75, 0.85, -1.20, 2.35), (4.25, 1.30, -1.86, 1.65)):
            append_beveled_box(
                bm_wm,
                (sgn * rx_s, ry_s, rz_s),
                (0.14, rlen, 0.32),
                bevel=0.02,
                segs=1,
                rot_euler=anhedral_rot,
            )
        append_cylinder(
            bm_wm,
            (sgn * 0.15, -1.52, -0.06),
            (sgn * 5.25, 0.70, -2.28),
            0.068,
            0.045,
            segs=24,
        )
        # Wingtip armored sensor pod + pitot needle
        append_beveled_box(
            bm_wt,
            (sgn * 5.36, 1.42, -2.34),
            (0.24, 1.75, 0.28),
            bevel=0.04,
            segs=2,
            rot_euler=anhedral_rot,
        )
        append_cylinder(bm_wm, (sgn * 5.36, 0.55, -2.34), (sgn * 5.36, -0.48, -2.34), 0.038, 0.016, segs=24)

        make_mesh_object(tag + "_Hull", bm_wh, mat=mat_hull, parent=piv, uv_scale=0.18, smooth_deg=28.0)
        make_mesh_object(tag + "_Trim", bm_wt, mat=mat_trim, parent=piv, uv_scale=0.22, smooth_deg=30.0)
        make_mesh_object(tag + "_Mech", bm_wm, mat=mat_mech, parent=piv, uv_scale=0.26, smooth_deg=36.0)

    # 9. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mat_hull=mat_hull,
        mat_mech=mat_mech,
        nose_pt=(0.0, -3.55, -0.84),
        left_pt=(1.32, 2.10, -0.92),
        right_pt=(-1.32, 2.10, -0.92),
        ground_z=-2.85,
        pad_scale=1.05,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "assault_gunboat.glb")
    out_meta = os.path.join(meta_dir, "assault_gunboat.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 2: Cygnus Missile Boat (~14m)
# ===========================================================================

def build_missile_boat(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("MissileBoat")

    # 2K PBR Heavy Imperial Slate & Gunmetal Palette
    mat_hull = make_pbr_hull_material(
        "Mboat_SlateGrey",
        base_rgb=(0.51, 0.54, 0.58),
        accent_rgb=(0.24, 0.27, 0.31),
        metallic=0.32,
        roughness=0.45,
        weather=0.48,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=201,
    )
    mat_pods = make_pbr_hull_material(
        "Mboat_OrdnanceCharcoal",
        base_rgb=(0.28, 0.30, 0.34),
        accent_rgb=(0.54, 0.22, 0.16),
        metallic=0.44,
        roughness=0.44,
        weather=0.52,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=202,
    )
    mat_mech = make_pbr_hull_material(
        "Mboat_Gunmetal",
        base_rgb=(0.18, 0.20, 0.23),
        metallic=0.76,
        roughness=0.35,
        weather=0.42,
        panel_scale=12,
        style="gunmetal",
        size=tex_size,
        seed=203,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.13), alpha=0.40)
    mat_glow = make_emissive_material("Mboat_SlamAmber", rgb=(1.0, 0.48, 0.10), strength=6.0)
    mat_em = make_emissive_material("Mboat_CockpitMFD", rgb=(1.0, 0.64, 0.20), strength=4.0)

    bm_hull = bmesh.new()
    bm_pods = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    # 1. Heavily Reinforced Xg-1-Derived Wedge Hull Core (~14m length)
    # Upper deck stays flat at z<=0.52 under entire recessed cockpit (y=-4.6..-1.8) so interior never clips!
    hull_stations = [
        (-6.80, 0.54, 0.34, 0.38, -0.02, -0.14, -0.50, -0.66),
        (-5.55, 1.12, 0.72, 0.80, 0.38, 0.14, -0.62, -0.84),
        (-4.50, 1.48, 0.96, 1.08, 0.48, 0.24, -0.72, -0.96),
        (-1.78, 1.96, 1.38, 1.52, 0.52, 0.34, -0.88, -1.16),
        (-0.90, 2.08, 1.46, 1.60, 1.32, 0.84, -0.94, -1.22),
        (1.40, 2.18, 1.54, 1.66, 1.46, 0.92, -0.96, -1.24),
        (3.80, 2.14, 1.48, 1.58, 1.42, 0.88, -0.88, -1.14),
        (5.10, 1.98, 1.36, 1.46, 1.22, 0.74, -0.74, -0.98),
        (5.55, 1.80, 1.22, 1.32, 1.04, 0.62, -0.62, -0.84),
    ]
    add_wedge_fuselage_loft(bm_hull, hull_stations)

    # Heavy up-armored nose crest, dorsal spine hump, and ventral armored keel
    append_beveled_box(bm_pods, (0.0, -5.65, 0.18), (0.82, 1.55, 0.28), bevel=0.05, segs=2, rot_euler=(0.28, 0.0, 0.0))
    append_beveled_box(bm_hull, (0.0, 1.45, 1.52), (2.15, 5.40, 0.38), bevel=0.07, segs=2)
    append_beveled_box(bm_pods, (0.0, 1.95, 1.78), (1.18, 5.15, 0.38), bevel=0.06, segs=2)
    append_beveled_box(bm_pods, (0.0, -0.20, -1.22), (2.05, 7.20, 0.26), bevel=0.06, segs=2)
    # Forward nose sensor/targeting turret chin pod
    append_beveled_box(bm_mech, (0.0, -5.35, -0.68), (0.72, 1.25, 0.32), bevel=0.04, segs=1)
    append_sphere(bm_mech, (0.0, -5.92, -0.68), 0.16, 0.16, 0.14, segs=24, rings=14)

    # 2. Armored Recessed Cockpit Windshield (EXT_CanopyGlass + visible pilot interior)
    add_faceted_imperial_cockpit(
        bm_hull,
        bm_pods,
        bm_mech,
        bm_glass,
        bm_em,
        center=(0.0, -3.15, 0.52),
        width=1.70,
        length=2.85,
        height=0.96,
        crew=1,
        brow_overhang=0.28,
    )
    # Heavy extra armored cheek blinders & brow plate framing the Missile Boat cockpit
    for sgn in (-1.0, 1.0):
        append_beveled_box(
            bm_pods,
            (sgn * 1.12, -3.05, 0.86),
            (0.36, 2.40, 0.56),
            bevel=0.05,
            segs=2,
            rot_euler=(0.0, sgn * -0.18, 0.0),
        )
    append_beveled_box(bm_hull, (0.0, -0.95, 1.34), (1.56, 1.45, 0.68), bevel=0.08, segs=2, rot_euler=(-0.08, 0.0, 0.0))

    # 3. FOUR MASSIVE Forward-Facing Multi-Tube Missile & Torpedo Launcher Pods (24 tubes total!)
    # Crisp level boxy Cygnus ordnance pods (2 upper-shoulder + 2 lower-cheek) aligned to blast hoods & 3x2 tubes
    pod_specs = [
        # (x_sign, cx_abs, cy, cz, pw, pl, ph, roll_deg, tube_cols, tube_rows)
        (1.0, 2.28, -0.45, 1.02, 1.56, 4.55, 1.22, 0.0, 3, 2),
        (-1.0, 2.28, -0.45, 1.02, 1.56, 4.55, 1.22, 0.0, 3, 2),
        (1.0, 2.46, -0.15, -0.78, 1.66, 4.75, 1.28, 0.0, 3, 2),
        (-1.0, 2.46, -0.15, -0.78, 1.66, 4.75, 1.28, 0.0, 3, 2),
    ]
    for (sgn, px_abs, py, pz, pw, pl, ph, r_deg, cols, rows) in pod_specs:
        px = sgn * px_abs
        r_rad = math.radians(r_deg)

        # Massive armored structural pylon collar locking pod into fuselage
        append_beveled_box(bm_hull, (sgn * (px_abs - 0.82), py + 0.25, pz * 0.85), (1.15, pl * 0.72, ph * 0.66), bevel=0.06, segs=2)

        # Main boxy armored pod fuselage casing
        append_beveled_box(bm_pods, (px, py, pz), (pw, pl, ph), bevel=0.08, segs=2, rot_euler=(0.0, r_rad, 0.0))
        # Layered side armor plate & upper heat-vent cowling
        append_beveled_box(
            bm_hull,
            (px + sgn * (pw * 0.48), py + 0.15, pz),
            (0.18, pl * 0.78, ph * 0.72),
            bevel=0.04,
            segs=2,
            rot_euler=(0.0, r_rad, 0.0),
        )
        append_beveled_box(
            bm_hull,
            (px, py + 0.35, pz + (ph * 0.48 if pz > 0 else -ph * 0.48)),
            (pw * 0.76, pl * 0.74, 0.16),
            bevel=0.035,
            segs=1,
            rot_euler=(0.0, r_rad, 0.0),
        )

        # Forward overhanging beveled armored blast hood around the launch bay
        y_face = py - pl * 0.50
        # Top hood lip
        append_beveled_box(bm_hull, (px, y_face - 0.18, pz + ph * 0.46), (pw * 1.04, 0.56, 0.18), bevel=0.035, segs=2)
        # Bottom hood lip
        append_beveled_box(bm_hull, (px, y_face - 0.14, pz - ph * 0.46), (pw * 1.04, 0.48, 0.16), bevel=0.035, segs=2)
        # Outer & inner blast cheek shields
        for side_o in (-1.0, 1.0):
            append_beveled_box(
                bm_pods,
                (px + side_o * (pw * 0.48), y_face - 0.16, pz),
                (0.18, 0.52, ph * 0.96),
                bevel=0.035,
                segs=2,
            )
        # Recessed dark launch faceplate
        append_beveled_box(bm_mech, (px, y_face + 0.04, pz), (pw * 0.86, 0.12, ph * 0.82), bevel=0.02, segs=1)

        # 3x2 grid of 6 recessed circular missile & torpedo tubes per pod!
        tube_r = min(pw / (cols * 2.55), ph / (rows * 2.55))
        for ic in range(cols):
            fx = -0.31 + 0.62 * ic / max(1, cols - 1)
            for ir in range(rows):
                fz = -0.22 + 0.44 * ir / max(1, rows - 1)
                tx = px + fx * pw
                tz = pz + fz * ph
                add_recessed_missile_tube(bm_mech, bm_hull, (tx, y_face - 0.02, tz), radius=tube_r, depth=0.45)

        # Rear backblast exhaust louver doors & ammo feed conduits
        append_beveled_box(bm_mech, (px, py + pl * 0.50, pz), (pw * 0.78, 0.18, ph * 0.72), bevel=0.03, segs=1)
        for kv in range(3):
            zv = pz - ph * 0.24 + kv * (ph * 0.24)
            append_beveled_box(bm_pods, (px, py + pl * 0.55, zv), (pw * 0.70, 0.12, 0.09), bevel=0.015, segs=1)
        append_cylinder(
            bm_mech,
            (sgn * (px_abs - 0.72), py - 1.15, pz * 0.72),
            (sgn * (px_abs - 0.72), py + 1.55, pz * 0.72),
            0.095,
            0.095,
            segs=24,
        )

    # 4. Compact Heavy Stub Wings + Tall Beveled Dorsal Stabilizer Fin
    for sgn in (1.0, -1.0):
        mirror = sgn < 0.0
        stub_stations = [
            (2.10, 0.35, 3.65, 0.12, 0.28),
            (3.45, 0.75, 3.55, -0.02, 0.22),
            (5.15, 1.38, 3.35, -0.26, 0.13),
        ]
        add_swept_airfoil_wing(bm_hull, stub_stations, mirror_x=mirror)
        # Stub wing beveled armor ribs & wingtip sensor/maneuvering thruster pod
        append_beveled_box(bm_pods, (sgn * 3.85, 2.25, -0.08), (1.85, 1.45, 0.34), bevel=0.04, segs=2, rot_euler=(0.0, sgn * 0.12, 0.0))
        append_beveled_box(bm_pods, (sgn * 5.24, 2.38, -0.28), (0.34, 2.15, 0.38), bevel=0.05, segs=2)
        append_cylinder(bm_mech, (sgn * 5.24, 1.30, -0.28), (sgn * 5.24, 0.20, -0.28), 0.055, 0.022, segs=24)

    # Tall beveled dorsal stabilizer fin (slightly stockier & more heavily armored than Xg-1)
    fin_poly = [
        (-0.20, 1.45),
        (4.65, 1.30),
        (4.95, 6.20),
        (2.85, 6.32),
    ]
    append_prism_extrude(bm_hull, fin_poly, -0.22, 0.22, bevel=0.06, segs=2, axis="X")
    fin_armor = [
        (0.65, 1.95),
        (4.25, 1.90),
        (4.50, 5.15),
        (2.25, 5.25),
    ]
    append_prism_extrude(bm_pods, fin_armor, -0.26, 0.26, bevel=0.04, segs=2, axis="X")
    append_cylinder(bm_mech, (0.0, -0.10, 1.55), (0.0, 2.86, 6.28), 0.095, 0.060, segs=24)
    # Dorsal ECM/targeting mast cap
    append_beveled_box(bm_pods, (0.0, 3.85, 6.32), (0.42, 1.95, 0.32), bevel=0.05, segs=2)
    append_cylinder(bm_mech, (0.0, 2.85, 6.36), (0.0, 1.60, 6.36), 0.048, 0.020, segs=24)

    # 5. Four Forward Weapon Hardpoints (2 center chin laser cannons + 2 outer pod laser/beam emitters)
    cannon_pts = []
    for sgn in (1.0, -1.0):
        # Center chin laser cannon
        append_beveled_box(bm_pods, (sgn * 0.58, -4.15, -0.92), (0.30, 1.15, 0.28), bevel=0.04, segs=1)
        tip_c = add_laser_cannon(bm_mech, (sgn * 0.58, -4.15, -0.98), length=2.60, radius=0.072, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip_c))
        # Outer pod laser / tractor-beam emitter
        append_beveled_box(bm_pods, (sgn * 3.36, -1.65, -0.78), (0.34, 1.65, 0.38), bevel=0.04, segs=1)
        tip_o = add_laser_cannon(bm_mech, (sgn * 3.44, -2.20, -0.78), length=2.65, radius=0.088, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip_o))

    # 6. Two Oversized SLAM Overboost Rear Turbine Nozzles with Heavy Cooling Shrouds
    # Heavy stern SLAM nacelle cowling block
    append_beveled_box(bm_pods, (0.0, 5.00, 0.12), (4.25, 1.45, 2.15), bevel=0.10, segs=2)
    append_beveled_box(bm_hull, (0.0, 5.20, 1.24), (3.45, 1.20, 0.26), bevel=0.05, segs=1)
    append_beveled_box(bm_mech, (0.0, 5.60, 0.12), (0.42, 0.85, 1.68), bevel=0.04, segs=1)

    engine_pts = []
    for sgn in (1.0, -1.0):
        ep = add_hollow_turbine_exhaust(
            bm_mech,
            bm_glow,
            center=(sgn * 1.22, 5.20, 0.12),
            radius=0.94,
            length=1.42,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            outer_ribs=8,
            slam_petals=6,
        )
        engine_pts.append(ep)

    make_mesh_object("Mboat_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.18, smooth_deg=28.0)
    make_mesh_object("Mboat_OrdnancePods", bm_pods, mat=mat_pods, parent=root, uv_scale=0.22, smooth_deg=28.0)
    make_mesh_object("Mboat_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.25, smooth_deg=36.0)
    make_mesh_object("Mboat_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=25.0)
    make_mesh_object("Mboat_SlamGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=42.0)
    make_mesh_object("Mboat_CockpitGlow", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=30.0)

    # 7. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mat_hull=mat_hull,
        mat_mech=mat_mech,
        nose_pt=(0.0, -3.55, -0.96),
        left_pt=(1.50, 2.20, -1.08),
        right_pt=(-1.50, 2.20, -1.08),
        ground_z=-2.75,
        pad_scale=1.15,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "missile_boat.glb")
    out_meta = os.path.join(meta_dir, "missile_boat.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 3: Sienar GAT-12 Skipray Blastboat (~18m)
# ===========================================================================

def build_skipray(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("SkiprayBlastboat")

    # 2K PBR Weathered Grey-Green / Slate Imperial Palette
    mat_hull = make_pbr_hull_material(
        "Skipray_GreyGreen",
        base_rgb=(0.45, 0.49, 0.46),
        accent_rgb=(0.25, 0.29, 0.27),
        metallic=0.28,
        roughness=0.48,
        weather=0.54,
        panel_scale=9,
        style="military",
        size=tex_size,
        seed=301,
    )
    mat_trim = make_pbr_hull_material(
        "Skipray_DarkSlate",
        base_rgb=(0.28, 0.31, 0.32),
        accent_rgb=(0.18, 0.21, 0.22),
        metallic=0.40,
        roughness=0.46,
        weather=0.50,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=302,
    )
    mat_mech = make_pbr_hull_material(
        "Skipray_Gunmetal",
        base_rgb=(0.19, 0.21, 0.22),
        metallic=0.75,
        roughness=0.37,
        weather=0.45,
        panel_scale=12,
        style="gunmetal",
        size=tex_size,
        seed=303,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.12), alpha=0.40)
    mat_glow = make_emissive_material("Skipray_IonOrange", rgb=(1.0, 0.46, 0.10), strength=5.6)
    mat_em = make_emissive_material("Skipray_BridgeMFD", rgb=(0.30, 0.88, 0.92), strength=4.0)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    # 1. Compact Heavily-Armored Imperial Wedge-Bulge Hull (~18m long)
    # Upper deck stays flat at z<=0.72 under the entire dual-crew bridge (y=-6.5..-2.9) so interior never clips!
    hull_stations = [
        (-9.25, 0.85, 0.56, 0.62, 0.16, 0.02, -0.44, -0.62),
        (-7.60, 1.62, 1.12, 1.24, 0.58, 0.30, -0.68, -0.92),
        (-6.35, 2.02, 1.42, 1.56, 0.68, 0.42, -0.80, -1.06),
        (-2.90, 2.72, 1.94, 2.08, 0.72, 0.46, -0.96, -1.26),
        (-1.85, 2.90, 2.12, 2.26, 1.62, 1.04, -1.02, -1.32),
        (0.50, 3.04, 2.24, 2.38, 1.74, 1.12, -1.04, -1.34),
        (3.30, 2.98, 2.18, 2.30, 1.68, 1.06, -0.98, -1.28),
        (5.90, 2.72, 1.92, 2.04, 1.48, 0.92, -0.86, -1.12),
        (7.55, 2.46, 1.68, 1.82, 1.28, 0.78, -0.74, -0.98),
    ]
    add_wedge_fuselage_loft(bm_hull, hull_stations)

    # Stepped beveled dorsal armor terraces, nose prow guard, and cheek sponsons
    append_beveled_box(bm_trim, (0.0, -8.10, 0.40), (1.65, 2.25, 0.30), bevel=0.06, segs=2, rot_euler=(0.24, 0.0, 0.0))
    append_beveled_box(bm_hull, (0.0, 1.55, 1.76), (3.45, 7.60, 0.36), bevel=0.09, segs=2)
    append_beveled_box(bm_trim, (0.0, 5.15, 1.72), (2.55, 3.40, 0.44), bevel=0.08, segs=2)
    # Recessed lower nose torpedo/missile launch bay (2 armored tubes)
    append_beveled_box(bm_trim, (0.0, -8.65, -0.34), (2.20, 0.95, 0.62), bevel=0.06, segs=2)
    for sgn in (-1.0, 1.0):
        add_recessed_missile_tube(bm_mech, bm_hull, (sgn * 0.62, -9.12, -0.34), radius=0.19, depth=0.60)

    # Flank beveled armor sponsons, cooling grilles, and external piping
    for sgn in (-1.0, 1.0):
        append_beveled_box(
            bm_trim,
            (sgn * 2.86, -0.45, 0.44),
            (0.56, 5.20, 0.88),
            bevel=0.07,
            segs=2,
            rot_euler=(0.0, sgn * 0.20, 0.0),
        )
        # Side intake vents & heat-exchanger louvers
        for k in range(7):
            yk = -3.10 + k * 0.56
            append_beveled_box(bm_mech, (sgn * 3.12, yk, 0.46), (0.12, 0.24, 0.54), bevel=0.02, segs=1)
        # Aft flank conduit pipes
        append_cylinder(bm_mech, (sgn * 2.48, 3.40, 1.10), (sgn * 2.28, 7.10, 1.00), 0.088, 0.088, segs=24)
        append_cylinder(bm_mech, (sgn * 2.66, 3.40, 0.84), (sgn * 2.46, 7.10, 0.76), 0.068, 0.068, segs=24)
        # Ventral armored strake pads
        append_beveled_box(bm_trim, (sgn * 1.45, -1.20, -1.26), (1.15, 7.20, 0.24), bevel=0.06, segs=2)

    # 2. Stepped Beveled Front Bridge Canopy (EXT_CanopyGlass + Dual-Crew Cockpit Interior)
    add_faceted_imperial_cockpit(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_glass,
        bm_em,
        center=(0.0, -4.65, 0.72),
        width=2.55,
        length=3.65,
        height=1.22,
        crew=2,
        brow_overhang=0.26,
    )
    # Armored dorsal transition cowl cleanly aft of bridge bulkhead into turret terrace
    append_beveled_box(bm_hull, (0.0, -1.85, 1.62), (2.24, 1.95, 0.78), bevel=0.09, segs=2, rot_euler=(-0.08, 0.0, 0.0))

    # 3. Sculpted 3D Dorsal Turret Cupola with Twin Ion Cannon Barrels (dorsal_turret_pt)
    dorsal_turret_pt = add_turret_cupola(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_em,
        center=(0.0, 1.25, 1.88),
        radius=1.08,
        height=0.86,
        dir_vec=(0.0, -0.995, 0.095),
        barrel_len=3.20,
        barrel_rad=0.098,
        twin_stacked=False,
        flip_z=False,
    )

    # 4. Ventral Stability Keel (swept beveled armored keel beneath aft hull)
    keel_poly = [
        (0.45, -1.24),
        (7.35, -0.98),
        (7.70, -3.12),
        (4.10, -3.18),
    ]
    append_prism_extrude(bm_hull, keel_poly, -0.22, 0.22, bevel=0.06, segs=2, axis="X")
    keel_armor = [
        (1.65, -1.55),
        (7.05, -1.45),
        (7.28, -2.75),
        (4.25, -2.82),
    ]
    append_prism_extrude(bm_trim, keel_armor, -0.26, 0.26, bevel=0.04, segs=1, axis="X")
    append_beveled_box(bm_trim, (0.0, 5.85, -3.16), (0.38, 3.20, 0.26), bevel=0.04, segs=2)
    append_cylinder(bm_mech, (0.0, 4.15, -3.16), (0.0, 2.85, -3.16), 0.045, 0.020, segs=24)

    # 5. Two Heavy Forward Wing-Root Laser Cannons (fixed on hull cheek fairings, never detach!)
    cannon_pts = []
    for sgn in (1.0, -1.0):
        append_beveled_box(bm_trim, (sgn * 2.52, -2.10, -0.14), (0.68, 2.40, 0.56), bevel=0.06, segs=2)
        tip = add_laser_cannon(
            bm_mech,
            (sgn * 2.58, -2.65, -0.14),
            length=4.15,
            radius=0.132,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append(tuple(tip))

    # 6. Three Proper Recessed Glowing Warm-Orange Ion Turbine Bells (ZERO matte-white sphere plugs!)
    # Armored stern engine cowling framing the 3 bells
    append_beveled_box(bm_trim, (0.0, 7.35, 0.16), (4.85, 1.50, 2.28), bevel=0.12, segs=2)
    append_beveled_box(bm_hull, (0.0, 7.50, 1.38), (3.85, 1.25, 0.30), bevel=0.06, segs=1)
    engine_specs = [
        ((0.0, 7.68, 0.62), 0.88, 1.24),
        ((1.54, 7.58, -0.22), 0.78, 1.16),
        ((-1.54, 7.58, -0.22), 0.78, 1.16),
    ]
    engine_pts = []
    for (ec, er, el) in engine_specs:
        ep = add_hollow_turbine_exhaust(
            bm_mech,
            bm_glow,
            center=ec,
            radius=er,
            length=el,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            outer_ribs=6,
        )
        engine_pts.append(ep)

    # 7. Fuselage Wing-Root Hinge Knuckles at (+-2.75, +2.15, +0.20)
    hinge_x, hinge_y, hinge_z = 2.75, 2.15, 0.20
    for sgn in (1.0, -1.0):
        append_cylinder(
            bm_mech,
            (sgn * hinge_x, hinge_y - 1.85, hinge_z),
            (sgn * hinge_x, hinge_y + 2.25, hinge_z),
            0.46,
            0.44,
            segs=28,
            bevel=0.045,
        )
        for dy_c in (-1.70, 2.05):
            append_beveled_box(bm_trim, (sgn * (hinge_x - 0.14), hinge_y + dy_c, hinge_z), (0.92, 0.52, 1.04), bevel=0.06, segs=2)

    make_mesh_object("Skipray_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.14, smooth_deg=28.0)
    make_mesh_object("Skipray_ArmorTrim", bm_trim, mat=mat_trim, parent=root, uv_scale=0.18, smooth_deg=30.0)
    make_mesh_object("Skipray_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.22, smooth_deg=36.0)
    make_mesh_object("Skipray_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.22, smooth_deg=25.0)
    make_mesh_object("Skipray_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.28, smooth_deg=42.0)
    make_mesh_object("Skipray_BridgeGlow", bm_em, mat=mat_em, parent=root, uv_scale=0.28, smooth_deg=30.0)

    # 8. Two Folding Main Wings (WingLeft / WingRight) with Iconic Angled Winglets
    for tag, sgn in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv = make_empty(tag, parent=root, location=(sgn * hinge_x, hinge_y, hinge_z))
        bm_wh = bmesh.new()
        bm_wt = bmesh.new()
        bm_wm = bmesh.new()
        mirror = sgn < 0.0

        # Root cylindrical hinge sleeve interlocking inside fuselage knuckle
        append_cylinder(bm_wm, (0.0, -1.45, 0.0), (0.0, 1.75, 0.0), 0.37, 0.36, segs=28, bevel=0.035)

        # Swept main wing panel + downward-angled outer winglet (GAT-12 Skipray signature!)
        wing_stations = [
            (-0.15, -1.85, 2.15, 0.00, 0.25),
            (0.95, -1.45, 2.25, -0.06, 0.23),
            (2.55, -0.65, 2.38, -0.16, 0.18),
            (4.10, 0.12, 2.48, -0.26, 0.14),
            # Angled outer winglet drops ~36 deg downward-outward
            (4.85, 0.65, 2.52, -0.78, 0.11),
            (5.55, 1.18, 2.55, -1.32, 0.08),
        ]
        add_swept_airfoil_wing(bm_wh, wing_stations, mirror_x=mirror)

        # Stepped wing armor plates, structural spar ribs, & elbow hinge fairing
        append_beveled_box(bm_wt, (sgn * 1.95, 0.72, -0.12), (2.45, 2.25, 0.42), bevel=0.05, segs=2, rot_euler=(0.0, sgn * 0.06, 0.0))
        append_beveled_box(bm_wh, (sgn * 3.45, 1.15, -0.22), (1.35, 1.72, 0.30), bevel=0.04, segs=2, rot_euler=(0.0, sgn * 0.06, 0.0))
        # Elbow crease armor blister
        append_beveled_box(bm_wt, (sgn * 4.10, 1.32, -0.26), (0.42, 2.35, 0.36), bevel=0.05, segs=2)
        # Leading edge guard rail & chord ribs
        append_cylinder(bm_wm, (sgn * 0.15, -1.80, -0.02), (sgn * 4.08, 0.14, -0.26), 0.082, 0.062, segs=24)
        append_cylinder(bm_wm, (sgn * 4.08, 0.14, -0.26), (sgn * 5.52, 1.18, -1.30), 0.062, 0.044, segs=24)
        for rx_s, ry_s, rz_s, rlen in ((1.20, 0.45, -0.08, 3.35), (2.85, 0.95, -0.18, 2.65)):
            append_beveled_box(bm_wm, (sgn * rx_s, ry_s, rz_s), (0.16, rlen, 0.38), bevel=0.02, segs=1)
        # Wingtip sensor pod & antenna prong
        append_beveled_box(bm_wt, (sgn * 5.58, 1.85, -1.35), (0.28, 1.75, 0.30), bevel=0.04, segs=2, rot_euler=(0.0, sgn * 0.62, 0.0))
        append_cylinder(bm_wm, (sgn * 5.58, 0.98, -1.35), (sgn * 5.58, -0.15, -1.35), 0.042, 0.018, segs=24)

        make_mesh_object(tag + "_Hull", bm_wh, mat=mat_hull, parent=piv, uv_scale=0.14, smooth_deg=28.0)
        make_mesh_object(tag + "_Trim", bm_wt, mat=mat_trim, parent=piv, uv_scale=0.18, smooth_deg=30.0)
        make_mesh_object(tag + "_Mech", bm_wm, mat=mat_mech, parent=piv, uv_scale=0.22, smooth_deg=36.0)

    # 9. Articulated 2-Phase LandingGear (clears ventral stability keel at z=-3.18!)
    build_articulated_landing_gear(
        root,
        mat_hull=mat_hull,
        mat_mech=mat_mech,
        nose_pt=(0.0, -5.85, -0.96),
        left_pt=(2.25, 2.65, -1.08),
        right_pt=(-2.25, 2.65, -1.08),
        ground_z=-3.60,
        pad_scale=1.35,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "skipray.glb")
    out_meta = os.path.join(meta_dir, "skipray.json")
    return export_starfighter_glb(
        out_glb,
        engine_pts,
        cannon_pts,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# SHIP 4: Chiss Ascendancy Nssis-Class Clawcraft (~9m)
# ===========================================================================

def _build_hollow_chiss_pod(bm_hull, center, radius=1.30, aperture_deg=42.0, u_segs=32, v_steps=16):
    """
    Build a watertight, smooth 32-seg spherical Sienar-Chiss cockpit pod with a genuine
    open circular viewport cavity facing -Y (Nose) so the Chiss pilot interior is truly visible
    behind the curved EXT_CanopyGlass dome!
    """
    cx, cy, cz = center
    th_min = math.radians(aperture_deg)
    th_max = math.radians(176.0)
    r_in = radius * 0.89

    # Closed meridional profile: outer shell from front lip -> aft pole, then inner shell back to front lip
    profile = []
    # Outer surface (front aperture rim -> rear pole)
    for iv in range(v_steps + 1):
        t = iv / float(v_steps)
        th = th_min + (th_max - th_min) * t
        # Angle th is measured from -Y axis toward +Y axis
        y_off = -math.cos(th) * radius
        rad = math.sin(th) * radius
        profile.append((y_off, rad))
    # Monotonic rear pole transition to inner shell returning to front aperture rim
    profile.append((radius, 0.03))
    profile.append((r_in, 0.03))
    for iv in range(v_steps, -1, -1):
        t = iv / float(v_steps)
        th = th_min + (th_max - th_min) * t
        y_off = -math.cos(th) * r_in
        rad = math.sin(th) * r_in
        profile.append((y_off, rad))
    # Beveled front aperture lip step
    profile.append((-math.cos(th_min) * (radius * 0.96), math.sin(th_min) * (radius * 0.94)))

    rings = []
    for (y_off, rad) in profile:
        ring = []
        for k in range(u_segs):
            ang = (2.0 * math.pi * k) / u_segs
            ring.append((cx + math.cos(ang) * rad, cy + y_off, cz + math.sin(ang) * rad))
        rings.append(ring)
    append_toroidal_loft(bm_hull, rings)


def _build_claw_wing(bm_armor, bm_trim, bm_solar, bm_mech, phi_deg):
    """
    Build one of the 4 iconic Chiss Nssis-Class Clawcraft forward-sweeping curved
    mechanical-organic claw wings at roll angle phi_deg (+40, +140, -40, -140 deg).
    Includes:
      - Beveled wing-root pylon collar interlocking with pod & aft housing
      - 16-station curved chamfered airfoil claw blade sweeping outward then forward
      - Dual-sided curved 2K tie_solar inset photovoltaic collector strips
      - Transverse raised armor ribs & tip fairing
      - Embedded forward-firing laser cannon (add_laser_cannon) at the claw tip
    Returns exact world-space cannon tip coordinate.
    """
    phi = math.radians(phi_deg)
    u_rad = Vector((math.cos(phi), 0.0, math.sin(phi)))
    u_nor = Vector((-math.sin(phi), 0.0, math.cos(phi)))
    u_y = Vector((0.0, 1.0, 0.0))

    def to_world(r_val, y_val, n_val):
        return u_rad * r_val + u_y * y_val + u_nor * n_val

    # Smooth cubic Bezier centerline in the (r, y) wing plane:
    # Sweeps outward from pod shoulder, curves forward gracefully like a predatory Chiss talon!
    p0 = (1.35, 1.25)   # Root pylon attachment
    p1 = (4.35, 1.15)   # Swept outward elbow control
    p2 = (3.85, -2.45)  # Forward-curving talon arch
    p3 = (2.78, -3.75)  # Predatory forward claw tip aligned cleanly with tip cannon

    def bezier_pt(s):
        om = 1.0 - s
        r = om**3 * p0[0] + 3 * om**2 * s * p1[0] + 3 * om * s**2 * p2[0] + s**3 * p3[0]
        y = om**3 * p0[1] + 3 * om**2 * s * p1[1] + 3 * om * s**2 * p2[1] + s**3 * p3[1]
        return r, y

    def bezier_tan(s):
        om = 1.0 - s
        dr = 3 * om**2 * (p1[0] - p0[0]) + 6 * om * s * (p2[0] - p1[0]) + 3 * s**2 * (p3[0] - p2[0])
        dy = 3 * om**2 * (p1[1] - p0[1]) + 6 * om * s * (p2[1] - p1[1]) + 3 * s**2 * (p3[1] - p2[1])
        ln = math.hypot(dr, dy)
        return dr / max(ln, 1e-6), dy / max(ln, 1e-6)

    # 1. Wing-root armored pylon collar joining pod & aft fuselage cleanly
    pylon_rings = []
    for (r_p, y_c, hw_y, ht_n) in (
        (1.02, 1.05, 0.72, 0.24),
        (1.42, 1.22, 0.68, 0.20),
        (1.88, 1.26, 0.64, 0.16),
    ):
        ring = [
            to_world(r_p, y_c - hw_y, ht_n * 0.50),
            to_world(r_p, y_c - hw_y * 0.55, ht_n),
            to_world(r_p, y_c + hw_y * 0.55, ht_n),
            to_world(r_p, y_c + hw_y, ht_n * 0.50),
            to_world(r_p, y_c + hw_y, -ht_n * 0.50),
            to_world(r_p, y_c + hw_y * 0.55, -ht_n),
            to_world(r_p, y_c - hw_y * 0.55, -ht_n),
            to_world(r_p, y_c - hw_y, -ht_n * 0.50),
        ]
        pylon_rings.append(ring)
    add_loft(bm_trim, pylon_rings, cap_start=True, cap_end=True)

    # 2. 16-Station Curved Chamfered Airfoil Claw Blade
    n_stat = 16
    blade_rings = []
    for i in range(n_stat + 1):
        s = i / float(n_stat)
        r_c, y_c = bezier_pt(s)
        tr, ty = bezier_tan(s)
        # In-plane perpendicular vector (pointing toward outer/aft edge of claw)
        pr, py = ty, -tr

        # Chord half-width flares through the mid-arc and tapers into a lethal forward spearhead
        hw = 0.62 * (1.0 - 0.58 * s) + 0.34 * math.sin(s * math.pi)
        # Airfoil half-thickness
        ht = 0.135 * (1.0 - 0.54 * s) + 0.025
        ht_edge = ht * 0.24

        # 8-point chamfered hexagonal airfoil section
        sec = [
            (-hw, ht_edge),
            (-hw * 0.68, ht),
            (hw * 0.68, ht),
            (hw, ht_edge),
            (hw, -ht_edge),
            (hw * 0.68, -ht),
            (-hw * 0.68, -ht),
            (-hw, -ht_edge),
        ]
        ring = [to_world(r_c + pr * d_w, y_c + py * d_w, d_n) for (d_w, d_n) in sec]
        blade_rings.append(ring)
    add_loft(bm_armor, blade_rings, cap_start=True, cap_end=True)

    # 3. Dual-Sided Curved Inset 2K tie_solar Photovoltaic Collector Strips (upper & lower faces)
    for face_sgn in (1.0, -1.0):
        solar_rings = []
        s_steps = 12
        for i in range(s_steps + 1):
            s = 0.10 + 0.78 * (i / float(s_steps))
            r_c, y_c = bezier_pt(s)
            tr, ty = bezier_tan(s)
            pr, py = ty, -tr
            hw = (0.62 * (1.0 - 0.58 * s) + 0.34 * math.sin(s * math.pi)) * 0.56
            ht = 0.135 * (1.0 - 0.54 * s) + 0.025
            n0 = face_sgn * (ht - 0.015)
            n1 = face_sgn * (ht + 0.024)
            ring = [
                to_world(r_c - pr * hw, y_c - py * hw, n0),
                to_world(r_c - pr * (hw * 0.88), y_c - py * (hw * 0.88), n1),
                to_world(r_c + pr * (hw * 0.88), y_c + py * (hw * 0.88), n1),
                to_world(r_c + pr * hw, y_c + py * hw, n0),
            ]
            if face_sgn < 0.0:
                ring = list(reversed(ring))
            solar_rings.append(ring)
        add_loft(bm_solar, solar_rings, cap_start=True, cap_end=True)

    # 4. Raised Titanium Bevel Frame Ribs across the Claw Curve & Outer Edge Spine
    for s_rib in (0.24, 0.46, 0.68, 0.86):
        r_c, y_c = bezier_pt(s_rib)
        tr, ty = bezier_tan(s_rib)
        pr, py = ty, -tr
        hw = (0.62 * (1.0 - 0.58 * s_rib) + 0.34 * math.sin(s_rib * math.pi)) * 0.94
        ht = (0.135 * (1.0 - 0.54 * s_rib) + 0.025) + 0.036
        pa = to_world(r_c - pr * hw, y_c - py * hw, 0.0)
        pb = to_world(r_c + pr * hw, y_c + py * hw, 0.0)
        append_blade_vane(bm_trim, pa, pb, u_nor, thick=0.095, width=ht * 2.0)

    # 5. Claw-Tip Armored Cannon Fairing & Cleanly Embedded Forward Laser Cannon
    tip_r, tip_y = p3
    r_pre, y_pre = bezier_pt(0.88)
    fair_base = to_world(r_pre, y_pre, 0.0)
    fair_front = to_world(tip_r, tip_y - 0.14, 0.0)
    append_cylinder(bm_trim, fair_base, fair_front, 0.150, 0.115, segs=24, bevel=0.022)
    cannon_start = to_world(tip_r, tip_y - 0.08, 0.0)
    tip_pt = add_laser_cannon(bm_mech, cannon_start, length=1.55, radius=0.054, dir_vec=(0.0, -1.0, 0.0))
    return tuple(tip_pt)


def build_clawcraft(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("ChissClawcraft")

    # 2K PBR Chiss Ascendancy Material Suite
    mat_hull = make_pbr_hull_material(
        "Chiss_BlueCharcoal",
        base_rgb=(0.24, 0.28, 0.35),
        accent_rgb=(0.14, 0.18, 0.25),
        metallic=0.46,
        roughness=0.40,
        weather=0.28,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=401,
    )
    mat_trim = make_pbr_hull_material(
        "Chiss_BrushedSlate",
        base_rgb=(0.39, 0.44, 0.52),
        metallic=0.58,
        roughness=0.34,
        weather=0.22,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=402,
    )
    mat_solar = make_pbr_hull_material(
        "Chiss_ClawSolar",
        base_rgb=(0.08, 0.11, 0.16),
        metallic=0.36,
        roughness=0.30,
        weather=0.18,
        panel_scale=10,
        style="tie_solar",
        size=tex_size,
        seed=403,
    )
    mat_mech = make_pbr_hull_material(
        "Chiss_Gunmetal",
        base_rgb=(0.15, 0.17, 0.21),
        metallic=0.78,
        roughness=0.34,
        weather=0.24,
        panel_scale=12,
        style="gunmetal",
        size=tex_size,
        seed=404,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.12), alpha=0.38)
    mat_glow = make_emissive_material("Chiss_CrimsonIon", rgb=(1.0, 0.24, 0.08), strength=5.8)
    mat_em = make_emissive_material("Chiss_HoloBlue", rgb=(0.28, 0.78, 1.0), strength=4.2)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_solar = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    pod_c = Vector((0.0, 0.20, 0.0))
    pod_r = 1.32

    # 1. Refined 32-Seg Hollow-Front Spherical Sienar-Chiss Cockpit Pod
    _build_hollow_chiss_pod(bm_hull, pod_c, radius=pod_r, aperture_deg=42.0, u_segs=32, v_steps=16)

    # Equatorial & meridional beveled pod armor bands + top circular entry hatch + chin sensor pods
    # Horizontal equatorial collar ring
    eq_rings = []
    for dy_e, r_e in ((-0.16, pod_r + 0.02), (-0.12, pod_r + 0.06), (0.12, pod_r + 0.06), (0.16, pod_r + 0.02)):
        ring = []
        for k in range(32):
            ang = (2.0 * math.pi * k) / 32
            ring.append((pod_c.x + math.cos(ang) * r_e, pod_c.y + dy_e, pod_c.z + math.sin(ang) * r_e))
        eq_rings.append(ring)
    append_toroidal_loft(bm_trim, eq_rings)

    # Top circular TIE/Chiss cockpit hatch & recessed latch
    append_cylinder(bm_trim, (0.0, 0.22, 1.24), (0.0, 0.22, 1.38), 0.56, 0.48, segs=32, bevel=0.03)
    append_cylinder(bm_mech, (0.0, 0.22, 1.36), (0.0, 0.22, 1.41), 0.36, 0.32, segs=24)
    # Ventral targeting/sensor blister chin pods
    for sgn in (-1.0, 1.0):
        append_beveled_box(bm_trim, (sgn * 0.44, -0.58, -1.06), (0.28, 0.62, 0.24), bevel=0.04, segs=2)
        append_cylinder(bm_mech, (sgn * 0.44, -0.84, -1.06), (sgn * 0.44, -1.02, -1.06), 0.085, 0.068, segs=24)

    # 2. Visible Chiss Pilot Interior inside the Hollow Pod Cavity!
    # Interior cockpit floor & aft armored pressure bulkhead
    append_beveled_box(bm_mech, (0.0, 0.22, -0.68), (1.42, 1.28, 0.18), bevel=0.03, segs=1)
    append_beveled_box(bm_mech, (0.0, 0.72, -0.02), (1.48, 0.18, 1.25), bevel=0.04, segs=1)
    # Contoured pilot seat + backrest + Chiss pilot torso & helmet
    append_beveled_box(bm_mech, (0.0, 0.28, -0.42), (0.54, 0.56, 0.16), bevel=0.03, segs=1)
    append_beveled_box(bm_mech, (0.0, 0.52, 0.04), (0.52, 0.16, 0.78), bevel=0.04, segs=1, rot_euler=(-0.18, 0.0, 0.0))
    append_beveled_box(bm_trim, (0.0, 0.30, -0.08), (0.48, 0.28, 0.44), bevel=0.06, segs=1)
    append_sphere(bm_mech, (0.0, 0.24, 0.28), 0.18, 0.20, 0.20, segs=24, rings=14)
    # Subtle glowing pilot visor slit
    append_beveled_box(bm_em, (0.0, 0.05, 0.29), (0.20, 0.04, 0.06), bevel=0.01, segs=1)
    # Curved forward Chiss holographic instrument console + dual flight yokes
    append_beveled_box(bm_mech, (0.0, -0.44, -0.34), (1.06, 0.36, 0.38), bevel=0.04, segs=1, rot_euler=(0.35, 0.0, 0.0))
    append_beveled_box(bm_em, (0.0, -0.32, -0.18), (0.72, 0.06, 0.16), bevel=0.01, segs=1, rot_euler=(0.40, 0.0, 0.0))
    for sgn in (-1.0, 1.0):
        append_beveled_box(bm_em, (sgn * 0.46, -0.18, -0.26), (0.14, 0.38, 0.10), bevel=0.01, segs=1)

    # 3. Beveled Octagonal EXT_CanopyGlass Dome Viewport & 8-Spoked TIE/Chiss Mullions
    # Watertight curved spherical glass lens covering polar angle 0..43 deg around -Y
    g_segs = 32
    g_steps = 6
    r_g_out = pod_r * 0.995
    r_g_in = pod_r * 0.968
    g_prof = []
    for k in range(g_steps + 1):
        th = math.radians(2.0 + 41.5 * (k / float(g_steps)))
        g_prof.append((-math.cos(th) * r_g_out, math.sin(th) * r_g_out))
    for k in range(g_steps, -1, -1):
        th = math.radians(2.0 + 41.5 * (k / float(g_steps)))
        g_prof.append((-math.cos(th) * r_g_in, math.sin(th) * r_g_in))
    g_rings = []
    for (y_off, rad) in g_prof:
        g_rings.append([
            (pod_c.x + math.cos(2.0 * math.pi * j / g_segs) * rad, pod_c.y + y_off, pod_c.z + math.sin(2.0 * math.pi * j / g_segs) * rad)
            for j in range(g_segs)
        ])
    append_toroidal_loft(bm_glass, g_rings)

    # Crisp beveled octagonal outer titanium viewport bezel + inner circular hub ring + 8 radial mullions
    th_rim = math.radians(42.5)
    y_rim = pod_c.y - math.cos(th_rim) * pod_r
    r_rim = math.sin(th_rim) * pod_r
    oct_pts = []
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        oct_pts.append(Vector((pod_c.x + math.cos(ang) * r_rim * 1.03, y_rim, pod_c.z + math.sin(ang) * r_rim * 1.03)))
    for k in range(8):
        append_cylinder(bm_trim, oct_pts[k], oct_pts[(k + 1) % 8], 0.068, 0.068, segs=24, bevel=0.014)

    # Central circular hub ring at polar angle ~14 deg
    th_hub = math.radians(14.5)
    y_hub = pod_c.y - math.cos(th_hub) * (pod_r * 1.005)
    r_hub = math.sin(th_hub) * (pod_r * 1.005)
    hub_pts = []
    for k in range(8):
        ang = math.radians(22.5 + 45.0 * k)
        hub_pts.append(Vector((pod_c.x + math.cos(ang) * r_hub, y_hub, pod_c.z + math.sin(ang) * r_hub)))
    for k in range(8):
        append_cylinder(bm_trim, hub_pts[k], hub_pts[(k + 1) % 8], 0.036, 0.036, segs=24)
        # Curved 2-segment radial spoke from hub to octagonal bezel
        ang = math.radians(22.5 + 45.0 * k)
        th_m = math.radians(28.5)
        mid_pt = Vector((
            pod_c.x + math.cos(ang) * math.sin(th_m) * (pod_r * 1.005),
            pod_c.y - math.cos(th_m) * (pod_r * 1.005),
            pod_c.z + math.sin(ang) * math.sin(th_m) * (pod_r * 1.005),
        ))
        append_cylinder(bm_trim, hub_pts[k], mid_pt, 0.034, 0.036, segs=24)
        append_cylinder(bm_trim, mid_pt, oct_pts[k], 0.036, 0.040, segs=24)

    # 4. Extended Aft Chiss Sensor & Thruster Housing + Recessed Crimson-Orange Ion Nozzle
    aft_rings = [
        ellipse_ring(0.82, 0.0, 0.0, 1.14, 1.12, segs=32, super_exp=0.92),
        ellipse_ring(1.65, 0.0, 0.0, 1.04, 0.96, segs=32, super_exp=0.88),
        ellipse_ring(2.45, 0.0, 0.0, 0.90, 0.80, segs=32, super_exp=0.86),
        ellipse_ring(3.05, 0.0, 0.0, 0.78, 0.70, segs=32, super_exp=0.90),
    ]
    add_loft(bm_hull, aft_rings, cap_start=True, cap_end=True)

    # Sleek beveled dorsal & ventral aft radiator spines + flank hyperdrive pods
    append_beveled_box(bm_trim, (0.0, 1.95, 0.98), (0.34, 1.85, 0.36), bevel=0.05, segs=2, rot_euler=(-0.14, 0.0, 0.0))
    append_beveled_box(bm_trim, (0.0, 1.95, -0.92), (0.34, 1.80, 0.30), bevel=0.05, segs=2, rot_euler=(0.14, 0.0, 0.0))
    for sgn in (-1.0, 1.0):
        append_beveled_box(bm_trim, (sgn * 0.94, 2.05, 0.0), (0.32, 1.55, 0.44), bevel=0.05, segs=2)
        # Compact vernier maneuvering vents flanking main nozzle
        append_cylinder(bm_mech, (sgn * 0.72, 2.65, 0.0), (sgn * 0.70, 3.08, 0.0), 0.16, 0.13, segs=24, bevel=0.02)

    # Recessed glowing crimson-orange main ion nozzle
    main_ep = add_hollow_turbine_exhaust(
        bm_mech,
        bm_glow,
        center=(0.0, 3.05, 0.0),
        radius=0.60,
        length=0.92,
        dir_vec=(0.0, 1.0, 0.0),
        vane_count=8,
        outer_ribs=8,
    )
    engine_pts = [main_ep]

    # 5. Four Iconic Forward-Sweeping Curved CLAW WINGS (+40, +140, -40, -140 deg) + 4 Embedded Tip Cannons
    cannon_pts = []
    for phi_deg in (40.0, 140.0, -40.0, -140.0):
        tip = _build_claw_wing(bm_hull, bm_trim, bm_solar, bm_mech, phi_deg)
        cannon_pts.append(tip)

    make_mesh_object("Claw_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.22, smooth_deg=40.0)
    make_mesh_object("Claw_ArmorTrim", bm_trim, mat=mat_trim, parent=root, uv_scale=0.24, smooth_deg=34.0)
    make_mesh_object("Claw_SolarPanels", bm_solar, mat=mat_solar, parent=root, uv_scale=0.45, smooth_deg=32.0)
    make_mesh_object("Claw_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.28, smooth_deg=38.0)
    make_mesh_object("Claw_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.28, smooth_deg=42.0)
    make_mesh_object("Claw_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=42.0)
    make_mesh_object("Claw_CockpitGlow", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=30.0)

    # 6. Articulated 2-Phase LandingGear (reaches cleanly below lower curved claw arcs)
    build_articulated_landing_gear(
        root,
        mat_hull=mat_hull,
        mat_mech=mat_mech,
        nose_pt=(0.0, -0.50, -1.16),
        left_pt=(0.86, 1.75, -0.82),
        right_pt=(-0.86, 1.75, -0.82),
        ground_z=-2.98,
        pad_scale=0.80,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "clawcraft.glb")
    out_meta = os.path.join(meta_dir, "clawcraft.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 5: Imperial VT-49 Decimator Heavy Assault Gunship (~24m)
# ===========================================================================

def _build_vt49_wedge_deck(bm, z_bot, z_top, inset=0.0):
    """Build a beveled Star-Destroyer triangular wedge deck with forward split mandibles (all strictly convex!)."""
    # 1. Main convex triangular-dagger hull deck from y=-9.45 to y=+11.10
    main_poly = [
        (-2.55 + inset * 0.5, -9.45 + inset),
        (2.55 - inset * 0.5, -9.45 + inset),
        (8.30 - inset, 6.75 - inset * 0.4),
        (5.65 - inset * 0.6, 11.10 - inset),
        (-5.65 + inset * 0.6, 11.10 - inset),
        (-8.30 + inset, 6.75 - inset * 0.4),
    ]
    append_prism_extrude(bm, main_poly, z_bot, z_top, bevel=0.14, segs=2, axis="Z")
    # 2. Port & Starboard strictly convex forward armored mandible prongs flanking central sensor notch
    if inset < 0.60:
        for sgn in (1.0, -1.0):
            prong = [
                (sgn * (0.92 + inset * 0.25), -12.15 + inset),
                (sgn * (2.52 - inset * 0.35), -11.75 + inset),
                (sgn * (3.30 - inset * 0.45), -8.60 + inset * 0.3),
                (sgn * (0.68 + inset * 0.20), -8.60 + inset * 0.3),
            ]
            if sgn < 0.0:
                prong = list(reversed(prong))
            append_prism_extrude(bm, prong, z_bot, z_top, bevel=0.11, segs=2, axis="Z")


def _build_vt49_bridge(bm_hull, bm_trim, bm_mech, bm_glass, bm_em):
    """
    Build the elevated angular Star-Destroyer-style armored bridge deck with glowing
    panoramic slit EXT_CanopyGlass windows and illuminated multi-crew bridge interior!
    """
    # Base bridge neck pedestal rising cleanly from Tier-2 citadel (z = +2.55 to +3.18)
    neck_poly = [
        (-1.75, 1.75),
        (1.75, 1.75),
        (2.75, 3.85),
        (2.45, 7.80),
        (-2.45, 7.80),
        (-2.75, 3.85),
    ]
    append_prism_extrude(bm_trim, neck_poly, 2.50, 3.18, bevel=0.09, segs=2, axis="Z")

    # Illuminated interior bridge deck (open behind the panoramic slit windows!)
    append_beveled_box(bm_mech, (0.0, 4.95, 3.22), (4.10, 4.40, 0.16), bevel=0.03, segs=1)
    # Aft armored bridge bulkhead wall & illuminated tactical holo wall strip
    append_beveled_box(bm_hull, (0.0, 6.85, 3.85), (4.65, 1.75, 1.28), bevel=0.08, segs=2)
    append_beveled_box(bm_em, (0.0, 5.88, 3.74), (3.15, 0.10, 0.48), bevel=0.02, segs=1)

    # Raised center command walkway, dual recessed helm/tactical pits, glowing consoles & crew
    append_beveled_box(bm_trim, (0.0, 4.70, 3.34), (0.95, 3.10, 0.16), bevel=0.02, segs=1)
    for sgn in (-1.0, 1.0):
        # Forward slanted helm/weapons console + glowing amber tactical screens
        append_beveled_box(bm_mech, (sgn * 1.18, 3.25, 3.48), (1.30, 0.62, 0.48), bevel=0.03, segs=1, rot_euler=(0.25, 0.0, 0.0))
        append_beveled_box(bm_em, (sgn * 1.18, 3.38, 3.66), (1.02, 0.10, 0.22), bevel=0.01, segs=1, rot_euler=(0.35, 0.0, 0.0))
        # Crew officer seat & silhouette
        append_beveled_box(bm_mech, (sgn * 1.18, 4.10, 3.55), (0.48, 0.42, 0.56), bevel=0.03, segs=1)
        append_sphere(bm_mech, (sgn * 1.18, 4.02, 3.92), 0.16, 0.17, 0.17, segs=24, rings=14)
    # Center tactical holo-table glowing warmly
    append_cylinder(bm_mech, (0.0, 4.55, 3.38), (0.0, 4.55, 3.68), 0.38, 0.34, segs=24)
    append_cylinder(bm_em, (0.0, 4.55, 3.66), (0.0, 4.55, 3.76), 0.30, 0.28, segs=24)

    # Panoramic angled slit EXT_CanopyGlass panes (z = 3.28..3.94)
    z0, z1 = 3.28, 3.94
    p_fl = (1.58, 2.02, z0)
    p_fr = (-1.58, 2.02, z0)
    p_cl = (2.68, 3.45, z0)
    p_cr = (-2.68, 3.45, z0)
    p_rl = (2.56, 5.95, z0)
    p_rr = (-2.56, 5.95, z0)

    q_fl = (1.42, 2.28, z1)
    q_fr = (-1.42, 2.28, z1)
    q_cl = (2.46, 3.60, z1)
    q_cr = (-2.46, 3.60, z1)
    q_rl = (2.36, 5.98, z1)
    q_rr = (-2.36, 5.98, z1)

    add_thick_quad_pane(bm_glass, p_fr, p_fl, q_fl, q_fr, thickness=0.045)
    add_thick_quad_pane(bm_glass, p_fl, p_cl, q_cl, q_fl, thickness=0.045)
    add_thick_quad_pane(bm_glass, p_cr, p_fr, q_fr, q_cr, thickness=0.045)
    add_thick_quad_pane(bm_glass, p_cl, p_rl, q_rl, q_cl, thickness=0.045)
    add_thick_quad_pane(bm_glass, p_rr, p_cr, q_cr, q_rr, thickness=0.045)

    # Heavy vertical Imperial bridge window mullions (giving the iconic armored slit look!)
    mullions = [
        (p_fl, q_fl),
        (p_fr, q_fr),
        (p_cl, q_cl),
        (p_cr, q_cr),
        (p_rl, q_rl),
        (p_rr, q_rr),
        ((0.0, 2.02, z0), (0.0, 2.28, z1)),
        ((0.78, 2.02, z0), (0.71, 2.28, z1)),
        ((-0.78, 2.02, z0), (-0.71, 2.28, z1)),
        ((2.62, 4.70, z0), (2.41, 4.78, z1)),
        ((-2.62, 4.70, z0), (-2.41, 4.78, z1)),
    ]
    for (pa, pb) in mullions:
        append_cylinder(bm_trim, pa, pb, 0.085, 0.085, segs=24, bevel=0.0)

    # Heavy overhanging angular Star-Destroyer armored bridge roof & brow visor
    roof_poly = [
        (-1.72, 1.82),
        (1.72, 1.82),
        (2.84, 3.38),
        (2.74, 7.85),
        (-2.74, 7.85),
        (-2.84, 3.38),
    ]
    append_prism_extrude(bm_hull, roof_poly, 3.92, 4.52, bevel=0.11, segs=2, axis="Z")
    # Upper stepped roof armor terrace
    roof_cap = [
        (-1.25, 2.45),
        (1.25, 2.45),
        (2.05, 3.90),
        (1.95, 7.45),
        (-1.95, 7.45),
        (-2.05, 3.90),
    ]
    append_prism_extrude(bm_trim, roof_cap, 4.48, 4.82, bevel=0.08, segs=2, axis="Z")

    # Iconic Kuat Comms / Sensor Antennae Mast & Twin Compact Transceiver Domes on Bridge Roof
    append_beveled_box(bm_trim, (0.0, 6.25, 5.08), (1.35, 1.15, 0.56), bevel=0.06, segs=2)
    append_cylinder(bm_mech, (0.0, 6.45, 5.32), (0.0, 6.65, 6.75), 0.11, 0.055, segs=24, bevel=0.02)
    # Crossbar sensor array on mast
    append_cylinder(bm_mech, (-0.95, 6.60, 6.32), (0.95, 6.60, 6.32), 0.048, 0.048, segs=24)
    for sx in (-0.88, -0.45, 0.45, 0.88):
        append_cylinder(bm_mech, (sx, 6.60, 6.32), (sx, 6.60, 6.78), 0.032, 0.016, segs=24)
    # Twin compact Star-Destroyer-style armored sensor domes flanking the mast
    for sgn in (-1.0, 1.0):
        append_cylinder(bm_mech, (sgn * 1.48, 5.75, 4.62), (sgn * 1.48, 5.75, 5.15), 0.22, 0.18, segs=24)
        append_sphere(bm_trim, (sgn * 1.48, 5.75, 5.32), 0.34, 0.34, 0.30, segs=24, rings=14)


def build_vt49(repo_root, meta_dir, tex_size=2048):
    clear_scene()
    root = make_empty("VT49Decimator")

    # 2K PBR Kuat / Imperial Gunmetal-Grey & Charcoal Suite
    mat_hull = make_pbr_hull_material(
        "VT49_KuatGrey",
        base_rgb=(0.46, 0.49, 0.53),
        accent_rgb=(0.24, 0.26, 0.30),
        metallic=0.34,
        roughness=0.46,
        weather=0.48,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=501,
    )
    mat_trim = make_pbr_hull_material(
        "VT49_Charcoal",
        base_rgb=(0.23, 0.25, 0.29),
        accent_rgb=(0.15, 0.17, 0.20),
        metallic=0.44,
        roughness=0.44,
        weather=0.52,
        panel_scale=10,
        style="military",
        size=tex_size,
        seed=502,
    )
    mat_mech = make_pbr_hull_material(
        "VT49_Gunmetal",
        base_rgb=(0.17, 0.19, 0.22),
        metallic=0.76,
        roughness=0.36,
        weather=0.44,
        panel_scale=12,
        style="gunmetal",
        size=tex_size,
        seed=503,
    )
    mat_glass = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.07, 0.11), alpha=0.36)
    mat_glow = make_emissive_material("VT49_SublightAmber", rgb=(1.0, 0.52, 0.12), strength=5.8)
    mat_em = make_emissive_material("VT49_BridgeInteriorGlow", rgb=(0.98, 0.72, 0.28), strength=4.6)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    # 1. Triangular-Wedge Star-Destroyer Hull with Deep Recessed Side Trenches!
    # Upper wedge deck (z = +0.28..+1.52) and lower wedge deck (z = -1.52..-0.28)
    _build_vt49_wedge_deck(bm_hull, 0.28, 1.52, inset=0.0)
    _build_vt49_wedge_deck(bm_hull, -1.52, -0.28, inset=0.0)
    # Recessed inner core bulkhead forming the continuous 0.56m-tall side hull trench!
    _build_vt49_wedge_deck(bm_mech, -0.45, 0.45, inset=0.72)

    # Pack both deep port & starboard hull trenches with ILM piping, ribs & junction boxes
    for sgn in (-1.0, 1.0):
        # Continuous pressurized coolant/fuel conduits running inside the side trench
        p_a = (sgn * 2.15, -10.80, 0.08)
        p_b = (sgn * 7.62, 6.45, 0.08)
        append_cylinder(bm_mech, p_a, p_b, 0.11, 0.11, segs=24)
        append_cylinder(bm_mech, (p_a[0], p_a[1], -0.14), (p_b[0], p_b[1], -0.14), 0.085, 0.085, segs=24)
        # Periodic vertical trench bulkhead struts & junction blocks along the dagger flank
        for k in range(10):
            t = 0.06 + 0.88 * (k / 9.0)
            tx = sgn * (2.25 + (7.68 - 2.25) * t)
            ty = -10.90 + (6.45 + 10.90) * t
            append_beveled_box(bm_trim, (tx, ty, 0.0), (0.36, 0.42, 0.58), bevel=0.04, segs=1)
        # Docking collar ring recessed along the mid-flank trench
        append_cylinder(
            bm_trim,
            (sgn * 5.20, -0.80, 0.0),
            (sgn * 5.88, -0.80, 0.0),
            0.54,
            0.48,
            segs=28,
            bevel=0.04,
        )
        # Aft flank cooling trench pipes
        append_cylinder(bm_mech, (sgn * 7.45, 6.75, 0.0), (sgn * 5.45, 10.45, 0.0), 0.11, 0.11, segs=24)

    # Forward central nose docking notch mechanical clamps & floodlight sensor array
    append_beveled_box(bm_mech, (0.0, -9.65, 0.0), (1.35, 1.45, 1.65), bevel=0.06, segs=1)
    for sgn in (-1.0, 1.0):
        append_beveled_box(bm_trim, (sgn * 1.10, -10.65, 0.0), (0.36, 2.35, 1.28), bevel=0.05, segs=2)
        append_cylinder(bm_mech, (sgn * 0.58, -9.90, 0.36), (sgn * 0.58, -10.75, 0.36), 0.14, 0.12, segs=24)

    # 2. Stepped Star-Destroyer Dorsal & Ventral Armor Terraces
    # Dorsal Tier 1 armored cheek terraces
    tier1_poly = [
        (-1.65, -8.50),
        (1.65, -8.50),
        (6.45, 6.20),
        (4.65, 10.20),
        (-4.65, 10.20),
        (-6.45, 6.20),
    ]
    append_prism_extrude(bm_trim, tier1_poly, 1.46, 1.98, bevel=0.10, segs=2, axis="Z")
    # Dorsal Tier 2 armored command citadel terrace (supports dorsal turret & elevated bridge!)
    tier2_poly = [
        (-1.85, -4.60),
        (1.85, -4.60),
        (4.45, 4.80),
        (3.65, 9.55),
        (-3.65, 9.55),
        (-4.45, 4.80),
    ]
    append_prism_extrude(bm_hull, tier2_poly, 1.92, 2.58, bevel=0.11, segs=2, axis="Z")

    # Ventral stepped armored belly terrace
    ventral_poly = [
        (-1.75, -7.80),
        (1.75, -7.80),
        (5.40, 5.80),
        (4.20, 9.80),
        (-4.20, 9.80),
        (-5.40, 5.80),
    ]
    append_prism_extrude(bm_trim, ventral_poly, -1.94, -1.46, bevel=0.10, segs=2, axis="Z")

    # Dorsal flank armor plates, heat-sink louvers & forward sensor masts
    for sgn in (-1.0, 1.0):
        # Angled forward mandible armor ribs
        append_beveled_box(
            bm_trim,
            (sgn * 1.95, -9.45, 1.56),
            (0.95, 3.80, 0.24),
            bevel=0.05,
            segs=2,
            rot_euler=(0.0, 0.0, sgn * -0.26),
        )
        # Dorsal reactor radiator louver banks flanking the citadel
        for k in range(5):
            yk = 1.60 + k * 1.25
            append_beveled_box(bm_mech, (sgn * 4.95, yk, 2.02), (1.05, 0.56, 0.22), bevel=0.025, segs=1)
        # Forward shield-generator / ECM blister pod on deck
        append_beveled_box(bm_hull, (sgn * 3.45, -1.80, 2.06), (1.15, 2.65, 0.34), bevel=0.06, segs=2)

    # 3. Elevated Angular Armored Bridge Deck with Glowing Slit EXT_CanopyGlass + Bridge Interior
    _build_vt49_bridge(bm_hull, bm_trim, bm_mech, bm_glass, bm_em)

    # 4. Sculpted 3D Dorsal AND Ventral Twin-Barrel Quad-Laser Turret Cupolas
    dorsal_turret_pt = add_turret_cupola(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_em,
        center=(0.0, -2.10, 2.54),
        radius=1.22,
        height=0.92,
        dir_vec=(0.0, -0.996, 0.085),
        barrel_len=3.45,
        barrel_rad=0.105,
        twin_stacked=True,
        flip_z=False,
    )
    rear_turret_pt = add_turret_cupola(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_em,
        center=(0.0, 2.85, -1.92),
        radius=1.16,
        height=0.86,
        dir_vec=(0.0, 0.996, -0.085),
        barrel_len=3.35,
        barrel_rad=0.100,
        twin_stacked=True,
        flip_z=True,
    )

    # 5. Two Heavy Forward Mandible/Cheek Laser Cannons
    cannon_pts = []
    for sgn in (1.0, -1.0):
        # Armored cheek gun casemate integrated onto forward mandible edge
        append_beveled_box(bm_trim, (sgn * 2.18, -7.85, -0.04), (0.82, 2.95, 0.78), bevel=0.07, segs=2)
        tip = add_laser_cannon(
            bm_mech,
            (sgn * 2.22, -8.15, -0.06),
            length=4.45,
            radius=0.150,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append(tuple(tip))

    # 6. Four Recessed Glowing Warm-Amber Stern Sublight Thruster Bells Inside Armored Stern Trench (ALL LIT!)
    # Overhanging top & bottom stern engine trench armor hoods + outer flank cheeks + divider baffles
    append_beveled_box(bm_hull, (0.0, 10.65, 1.48), (11.10, 2.35, 0.42), bevel=0.10, segs=2)
    append_beveled_box(bm_hull, (0.0, 10.65, -1.48), (11.10, 2.35, 0.42), bevel=0.10, segs=2)
    for sgn in (-1.0, 1.0):
        append_beveled_box(bm_trim, (sgn * 5.28, 10.60, 0.0), (0.64, 2.45, 2.85), bevel=0.08, segs=2)
    # Vertical armored divider baffles between the 4 sublight bells (generous bay clearance!)
    for bx in (-2.50, 0.0, 2.50):
        append_beveled_box(bm_trim, (bx, 10.55, 0.0), (0.26, 2.05, 2.65), bevel=0.04, segs=2)
    # Recessed dark stern engine firewall behind the bells
    append_beveled_box(bm_mech, (0.0, 9.75, 0.0), (10.20, 0.55, 2.55), bevel=0.06, segs=1)

    engine_specs = [
        ((3.80, 10.42, 0.0), 0.84, 1.24),
        ((1.25, 10.42, 0.0), 0.90, 1.32),
        ((-1.25, 10.42, 0.0), 0.90, 1.32),
        ((-3.80, 10.42, 0.0), 0.84, 1.24),
    ]
    engine_pts = []
    for (ec, er, el) in engine_specs:
        ep = add_hollow_turbine_exhaust(
            bm_mech,
            bm_glow,
            center=ec,
            radius=er,
            length=el,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            outer_ribs=6,
        )
        engine_pts.append(ep)

    make_mesh_object("VT49_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.11, smooth_deg=26.0)
    make_mesh_object("VT49_ArmorTrim", bm_trim, mat=mat_trim, parent=root, uv_scale=0.14, smooth_deg=28.0)
    make_mesh_object("VT49_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.18, smooth_deg=36.0)
    make_mesh_object("VT49_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.20, smooth_deg=25.0)
    make_mesh_object("VT49_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.25, smooth_deg=42.0)
    make_mesh_object("VT49_BridgeGlow", bm_em, mat=mat_em, parent=root, uv_scale=0.25, smooth_deg=30.0)

    # 7. Articulated Heavy 2-Phase LandingGear (clears ventral turret at z=-2.78!)
    build_articulated_landing_gear(
        root,
        mat_hull=mat_hull,
        mat_mech=mat_mech,
        nose_pt=(0.0, -7.25, -1.52),
        left_pt=(4.35, 5.10, -1.52),
        right_pt=(-4.35, 5.10, -1.52),
        ground_z=-3.95,
        pad_scale=1.65,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "vt49.glb")
    out_meta = os.path.join(meta_dir, "vt49.json")
    return export_starfighter_glb(
        out_glb,
        engine_pts,
        cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

BUILDERS = {
    "assault_gunboat": build_assault_gunboat,
    "missile_boat": build_missile_boat,
    "skipray": build_skipray,
    "clawcraft": build_clawcraft,
    "vt49": build_vt49,
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    default_repo = r"C:\Users\roese\Documents\godot-squadrons"
    if not os.path.isdir(default_repo):
        default_repo = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))

    parser = argparse.ArgumentParser(
        description="Build Wave 1 Imperial Heavy/Specials & Chiss AAA GLB assets."
    )
    parser.add_argument(
        "--repo-root",
        default=default_repo,
        help="Path to godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default=None,
        help="Directory to write ship metadata JSON files (default: <repo-root>/tools/_rebuild_meta).",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Comma-separated list of ship IDs to build (default: all 5).",
    )
    parser.add_argument(
        "--tex-size",
        type=int,
        default=2048,
        help="Procedural PBR texture resolution (default: 2048).",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    if args.meta_dir:
        meta_dir = args.meta_dir if os.path.isabs(args.meta_dir) else os.path.join(repo_root, args.meta_dir)
    else:
        meta_dir = os.path.join(repo_root, "tools", "_rebuild_meta")
    meta_dir = os.path.abspath(meta_dir)

    if args.only.strip():
        targets = [s.strip() for s in args.only.split(",") if s.strip()]
    else:
        targets = list(BUILDERS.keys())

    results = {}
    for ship_id in targets:
        if ship_id not in BUILDERS:
            print(f"WARN: Unknown ship_id '{ship_id}', skipping.")
            continue
        print(f"=== Building AAA Wave-1 Imperial/Chiss Ship: {ship_id} (tex={args.tex_size}) ===")
        results[ship_id] = BUILDERS[ship_id](repo_root, meta_dir, tex_size=args.tex_size)

    print("=== Wave-1 Imperial Specials & Chiss Build Summary ===")
    for sid, meta in results.items():
        print(
            f"  {sid:16s} tris={meta['triangles']:6d} max_d={meta['raw_max_d']:6.2f}m "
            f"size={meta['glb_bytes']//1024:5d}KB engines={len(meta['engines3d'])} cannons={len(meta['cannons'])}"
        )


if __name__ == "__main__":
    main()
