#!/usr/bin/env python3
"""
Wave 1 Specialist Builder #5: Tier-D Scum / Bounty-Hunter & Legends Hero Freighters.
Builds and exports 4 film-reference AAA starships (18k-35k tris each, 2K packed PBR,
EXT_CanopyGlass with visible cockpit interiors, sculpted 3D turrets, recessed glowing
cyan turbine bells, and 2-phase articulated LandingGear):
  1. punishing_one -> assets/og/punishing_one.glb
  2. mist_hunter   -> assets/og/mist_hunter.glb
  3. ravenclaw     -> assets/fotg/ravenclaw.glb
  4. ebon_hawk     -> assets/og/ebon_hawk.glb

Blender 5.3+ required. Strictly 7-bit ASCII.
Coordinate convention (matches Godot ShipCatalog with rot_y = 180.0):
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

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

import starfighter_aaa_lib as lib


# ===========================================================================
# Shared Film-Reference Mechanical & Sculptural Helpers
# ===========================================================================

def _ortho_basis(direction):
    """Return right-handed orthonormal basis (u, v, d) for unit direction d."""
    d = Vector(direction).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = d.cross(ref).normalized()
    v = d.cross(u).normalized()
    return u, v, d


def add_hollow_ring(bm, center, axis_vec, r_out0, r_in0, r_out1, r_in1, length, segs=32, mat_idx=0):
    """Build a watertight thick-walled hollow beveled cylinder/collar along axis_vec."""
    segs = max(24, segs)
    c = Vector(center)
    u, v, d = _ortho_basis(axis_vec)
    hl = length * 0.5
    p_back = c - d * hl
    p_front = c + d * hl
    # Subtle lip chamfer on the aft/outer rim
    lip = min(length * 0.14, abs(r_out1 - r_in1) * 0.32)
    r_mid_out = r_out1 - lip * 0.35
    r_mid_in = r_in1 + lip * 0.35

    # Closed profile loop around wall cross-section (6 stations around wall thickness)
    profile = [
        (p_back, r_out0),
        (p_front - d * lip, r_out1),
        (p_front, r_mid_out),
        (p_front, r_mid_in),
        (p_front - d * lip, r_in1),
        (p_back, r_in0),
    ]
    vrings = []
    for pos, rad in profile:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            pt = pos + (u * math.cos(ang) + v * math.sin(ang)) * rad
            ring.append(bm.verts.new(pt))
        vrings.append(ring)

    n_prof = len(vrings)
    for i in range(n_prof):
        r0 = vrings[i]
        r1 = vrings[(i + 1) % n_prof]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
            except ValueError:
                pass


def add_aaa_thruster_bell(
    bm_mech,
    bm_glow,
    center,
    radius,
    length=0.95,
    dir_vec=(0.0, 1.0, 0.0),
    vane_count=10,
    aft_vanes=6,
    mat_mech=0,
    mat_glow=0,
):
    """
    Wrap lib.add_turbine_nozzle and extend with a true double-walled hollow beveled
    exhaust bell, unoccluded recessed glowing cyan plasma core, exposed aft stator
    vanes, and central spinner cone so every nozzle glows vividly from all rear angles.
    Returns exact world-space glow center for engine_pts.
    """
    c = Vector(center)
    u, v, d = _ortho_basis(dir_vec)

    # 1. Standard library collar, shroud, internal turbine structure
    lib.add_turbine_nozzle(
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

    # 2. True hollow beveled outer exhaust lip extending aft past the +0.50*L cap
    lip_len = length * 0.26
    lip_center = c + d * (length * 0.56)
    add_hollow_ring(
        bm_mech,
        center=lip_center,
        axis_vec=d,
        r_out0=radius * 0.99,
        r_in0=radius * 0.80,
        r_out1=radius * 0.91,
        r_in1=radius * 0.81,
        length=lip_len,
        segs=32,
        mat_idx=mat_mech,
    )

    # 3. Unoccluded glowing cyan plasma core recessed cleanly inside the hollow lip
    if bm_glow is not None:
        lib.append_cylinder(
            bm_glow,
            c + d * (length * 0.505),
            c + d * (length * 0.565),
            radius * 0.79,
            radius * 0.75,
            segs=28,
            mat_idx=mat_glow,
        )

    # 4. Exposed silhouette radial stator vanes + central turbine spinner cone
    for k in range(aft_vanes):
        ang = (2.0 * math.pi * k) / aft_vanes
        rad_dir = u * math.cos(ang) + v * math.sin(ang)
        p_in = c + d * (length * 0.565) + rad_dir * (radius * 0.22)
        p_out = c + d * (length * 0.615) + rad_dir * (radius * 0.81)
        lib.append_cylinder(bm_mech, p_in, p_out, radius * 0.036, radius * 0.026, segs=24, mat_idx=mat_mech)

    lib.append_cylinder(
        bm_mech,
        c + d * (length * 0.54),
        c + d * (length * 0.64),
        radius * 0.25,
        radius * 0.06,
        segs=24,
        mat_idx=mat_mech,
    )

    return tuple(c + d * (length * 0.57))


def add_pipe_tube(bm, points, radius=0.055, segs=24, add_flanges=True, mat_idx=0):
    """Loft a smooth continuous metallic conduit/pipe along 3D points with beveled clamp flanges."""
    if len(points) < 2:
        return
    segs = max(24, segs)
    pts = [Vector(p) for p in points]

    # Subdivide sharp corners slightly with smooth bevel fillets
    smooth_pts = [pts[0]]
    for i in range(1, len(pts) - 1):
        v_in = pts[i] - pts[i - 1]
        v_out = pts[i + 1] - pts[i]
        l_in = v_in.length
        l_out = v_out.length
        if l_in < 1e-4 or l_out < 1e-4:
            continue
        fillet = min(radius * 2.4, l_in * 0.35, l_out * 0.35)
        p_a = pts[i] - v_in.normalized() * fillet
        p_b = pts[i] + v_out.normalized() * fillet
        p_m = (p_a + p_b) * 0.5 * 0.65 + pts[i] * 0.35
        smooth_pts.extend([p_a, p_m, p_b])
    smooth_pts.append(pts[-1])

    rings = []
    prev_u = None
    for i, p in enumerate(smooth_pts):
        if i == 0:
            t = (smooth_pts[1] - smooth_pts[0]).normalized()
        elif i == len(smooth_pts) - 1:
            t = (smooth_pts[-1] - smooth_pts[-2]).normalized()
        else:
            t1 = (smooth_pts[i] - smooth_pts[i - 1]).normalized()
            t2 = (smooth_pts[i + 1] - smooth_pts[i]).normalized()
            tsum = t1 + t2
            t = tsum.normalized() if tsum.length > 1e-5 else t1
        if prev_u is None:
            u, v, _ = _ortho_basis(t)
        else:
            # Parallel transport to prevent twist
            u = prev_u - t * prev_u.dot(t)
            if u.length < 1e-4:
                u, v, _ = _ortho_basis(t)
            else:
                u.normalize()
                v = t.cross(u).normalized()
        prev_u = u
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / segs
            ring.append(tuple(p + (u * math.cos(ang) + v * math.sin(ang)) * radius))
        rings.append(ring)

    lib.add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)

    if add_flanges:
        for i in range(len(pts) - 1):
            seg_v = pts[i + 1] - pts[i]
            if seg_v.length > radius * 6.0:
                mid = (pts[i] + pts[i + 1]) * 0.5
                d = seg_v.normalized()
                lib.append_cylinder(
                    bm,
                    mid - d * (radius * 0.55),
                    mid + d * (radius * 0.55),
                    radius * 1.42,
                    radius * 1.42,
                    segs=24,
                    bevel=radius * 0.14,
                    mat_idx=mat_idx,
                )


def add_louver_vent_bank(bm_mech, bm_frame, center, size_xyz, slat_count=5, slat_axis="Y", rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    """Build a beveled recessed mechanical vent cavity with angled heat-exchanger louver slats."""
    sx, sy, sz = size_xyz
    c = Vector(center)
    rot_m = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    xform = Matrix.Translation(c) @ rot_m

    def _xf(local_p):
        return tuple(xform @ Vector(local_p))

    # Recessed dark backing plate
    lib.append_beveled_box(bm_mech, _xf((0.0, 0.0, -sz * 0.22)), (sx * 0.94, sy * 0.94, sz * 0.42), bevel=min(sx, sy, sz) * 0.12, segs=1, rot_euler=rot_euler, mat_idx=mat_idx)

    # Outer beveled perimeter frame rails
    fw = min(sx, sy) * 0.10
    lib.append_beveled_box(bm_frame, _xf((0.0, -sy * 0.46, 0.0)), (sx, fw, sz), bevel=fw * 0.25, segs=1, rot_euler=rot_euler, mat_idx=mat_idx)
    lib.append_beveled_box(bm_frame, _xf((0.0, sy * 0.46, 0.0)), (sx, fw, sz), bevel=fw * 0.25, segs=1, rot_euler=rot_euler, mat_idx=mat_idx)
    lib.append_beveled_box(bm_frame, _xf((-sx * 0.46, 0.0, 0.0)), (fw, sy, sz), bevel=fw * 0.25, segs=1, rot_euler=rot_euler, mat_idx=mat_idx)
    lib.append_beveled_box(bm_frame, _xf((sx * 0.46, 0.0, 0.0)), (fw, sy, sz), bevel=fw * 0.25, segs=1, rot_euler=rot_euler, mat_idx=mat_idx)

    # Angled radiator louver slats
    for k in range(slat_count):
        frac = -0.36 + (0.72 * k) / max(1, slat_count - 1)
        if slat_axis == "Y":
            pos_l = (0.0, frac * sy, sz * 0.08)
            slat_sz = (sx * 0.84, (sy * 0.65) / slat_count, sz * 0.22)
            slat_rot = (rot_euler[0] + 0.38, rot_euler[1], rot_euler[2])
        else:
            pos_l = (frac * sx, 0.0, sz * 0.08)
            slat_sz = ((sx * 0.65) / slat_count, sy * 0.84, sz * 0.22)
            slat_rot = (rot_euler[0], rot_euler[1] + 0.38, rot_euler[2])
        lib.append_beveled_box(bm_mech, _xf(pos_l), slat_sz, bevel=min(slat_sz) * 0.22, segs=1, rot_euler=slat_rot, mat_idx=mat_idx)


def add_outward_quad(bm, p0, p1, p2, p3, interior_center, mat_idx=0):
    """Create a glass quad with winding guaranteed to face outward from interior_center."""
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    fc = (v0 + v1 + v2 + v3) * 0.25
    n = (v1 - v0).cross(v2 - v0)
    out = fc - Vector(interior_center)
    if n.dot(out) < 0.0:
        pts = (v0, v3, v2, v1)
    else:
        pts = (v0, v1, v2, v3)
    bvs = [bm.verts.new(p) for p in pts]
    try:
        f = bm.faces.new(bvs)
        f.material_index = mat_idx
        return f
    except ValueError:
        return None


def add_sculpted_turret(
    bm_hull,
    bm_mech,
    bm_em,
    center,
    scale=1.0,
    barrels=2,
    facing=(0.0, -1.0, 0.0),
    elevation_deg=6.0,
    mat_idx=0,
):
    """
    Build a real 3D film-reference Star Wars armored gun turret:
      - Beveled circular armored deck collar ring
      - Rotating chamfered armored cupola with recessed optic visor & glowing scanner
      - Armored elevation trunnions + 2 or 4 multi-stage ribbed laser barrels
    Returns exact world-space barrel-tip midpoint for dorsal_turret_pt / rear_turret_pt.
    """
    c = Vector(center)
    fwd = Vector(facing)
    fwd.z = 0.0
    if fwd.length < 1e-5:
        fwd = Vector((0.0, -1.0, 0.0))
    fwd.normalize()
    up = Vector((0.0, 0.0, 1.0))
    right = fwd.cross(up).normalized()
    elev = math.radians(elevation_deg)
    aim = (fwd * math.cos(elev) + up * math.sin(elev)).normalized()

    # yaw angle around Z so local -Y aligns with fwd
    yaw = math.atan2(-fwd.x, -fwd.y)

    # 1. Fixed beveled circular armored mounting well + collar ring
    lib.append_cylinder(bm_mech, c - up * (0.16 * scale), c + up * (0.10 * scale), 0.72 * scale, 0.66 * scale, segs=28, bevel=0.04 * scale, mat_idx=mat_idx)
    add_hollow_ring(bm_hull, c + up * (0.12 * scale), up, 0.68 * scale, 0.46 * scale, 0.62 * scale, 0.46 * scale, 0.14 * scale, segs=28, mat_idx=mat_idx)

    # 2. Rotating armored cupola dome + beveled cheek fairings
    cup_c = c + up * (0.34 * scale)
    lib.append_cylinder(bm_hull, c + up * (0.14 * scale), c + up * (0.48 * scale), 0.54 * scale, 0.44 * scale, segs=24, bevel=0.06 * scale, mat_idx=mat_idx)
    lib.append_beveled_box(
        bm_hull,
        tuple(cup_c - fwd * (0.08 * scale) + up * (0.05 * scale)),
        (0.76 * scale, 0.74 * scale, 0.34 * scale),
        bevel=0.07 * scale,
        segs=2,
        rot_euler=(0.0, 0.0, yaw),
        mat_idx=mat_idx,
    )
    # Recessed dark optic slit + glowing targeting sensor lens on cupola brow
    lib.append_beveled_box(
        bm_mech,
        tuple(cup_c + fwd * (0.32 * scale) + up * (0.10 * scale)),
        (0.36 * scale, 0.16 * scale, 0.14 * scale),
        bevel=0.02 * scale,
        segs=1,
        rot_euler=(0.0, 0.0, yaw),
        mat_idx=mat_idx,
    )
    if bm_em is not None:
        lib.append_beveled_box(
            bm_em,
            tuple(cup_c + fwd * (0.39 * scale) + up * (0.10 * scale)),
            (0.24 * scale, 0.05 * scale, 0.07 * scale),
            bevel=0.01 * scale,
            segs=1,
            rot_euler=(0.0, 0.0, yaw),
            mat_idx=mat_idx,
        )

    # 3. Barrel trunnion mounts & multi-stage ribbed barrels (2 or 4)
    barrel_len = 1.38 * scale
    if barrels == 4:
        offsets = [
            (-0.24 * scale, 0.12 * scale),
            (0.24 * scale, 0.12 * scale),
            (-0.28 * scale, -0.08 * scale),
            (0.28 * scale, -0.08 * scale),
        ]
        b_rad = 0.048 * scale
    else:
        offsets = [
            (-0.22 * scale, 0.04 * scale),
            (0.22 * scale, 0.04 * scale),
        ]
        b_rad = 0.062 * scale

    tips = []
    for ox, oz in offsets:
        base = cup_c + right * ox + up * oz + fwd * (0.18 * scale)
        # Breech jacket
        lib.append_cylinder(bm_mech, base, base + aim * (barrel_len * 0.34), b_rad * 1.65, b_rad * 1.35, segs=24, bevel=b_rad * 0.15, mat_idx=mat_idx)
        # Cooling collar
        lib.append_cylinder(bm_mech, base + aim * (barrel_len * 0.36), base + aim * (barrel_len * 0.44), b_rad * 1.48, b_rad * 1.48, segs=24, mat_idx=mat_idx)
        # Tapered barrel + muzzle flash hider
        lib.append_cylinder(bm_mech, base + aim * (barrel_len * 0.32), base + aim * (barrel_len * 0.88), b_rad * 0.90, b_rad * 0.72, segs=24, mat_idx=mat_idx)
        lib.append_cylinder(bm_mech, base + aim * (barrel_len * 0.86), base + aim * barrel_len, b_rad * 1.05, b_rad * 1.15, segs=24, bevel=b_rad * 0.10, mat_idx=mat_idx)
        tips.append(base + aim * barrel_len)

    avg_tip = sum(tips, Vector((0.0, 0.0, 0.0))) / float(len(tips))
    return tuple(avg_tip)


def add_cockpit_crew_station(bm_mech, bm_em, seat_pos, scale=1.0, with_pilot=True, mat_idx=0):
    """Add a detailed bucket seat, headrest, pilot torso/helmet silhouette, yoke, and MFD."""
    sx, sy, sz = seat_pos
    # Seat base cushion
    lib.append_beveled_box(bm_mech, (sx, sy, sz + 0.08 * scale), (0.50 * scale, 0.48 * scale, 0.14 * scale), bevel=0.04 * scale, segs=1, mat_idx=mat_idx)
    # Angled backrest + headrest bolster
    lib.append_beveled_box(bm_mech, (sx, sy + 0.22 * scale, sz + 0.42 * scale), (0.48 * scale, 0.15 * scale, 0.64 * scale), bevel=0.04 * scale, segs=1, rot_euler=(-0.22, 0.0, 0.0), mat_idx=mat_idx)
    lib.append_beveled_box(bm_mech, (sx, sy + 0.27 * scale, sz + 0.78 * scale), (0.32 * scale, 0.14 * scale, 0.20 * scale), bevel=0.03 * scale, segs=1, mat_idx=mat_idx)
    # Control yoke stem + handlebars in front of pilot
    lib.append_cylinder(bm_mech, (sx, sy - 0.38 * scale, sz), (sx, sy - 0.30 * scale, sz + 0.38 * scale), 0.035 * scale, 0.030 * scale, segs=24, mat_idx=mat_idx)
    lib.append_beveled_box(bm_mech, (sx, sy - 0.30 * scale, sz + 0.38 * scale), (0.28 * scale, 0.06 * scale, 0.08 * scale), bevel=0.015 * scale, segs=1, mat_idx=mat_idx)

    if with_pilot:
        # Pilot armored shoulders & chest
        lib.append_beveled_box(bm_mech, (sx, sy + 0.06 * scale, sz + 0.38 * scale), (0.38 * scale, 0.24 * scale, 0.36 * scale), bevel=0.06 * scale, segs=2, rot_euler=(-0.15, 0.0, 0.0), mat_idx=mat_idx)
        # Pilot flight helmet
        lib.append_sphere(bm_mech, (sx, sy + 0.02 * scale, sz + 0.68 * scale), 0.15 * scale, 0.17 * scale, 0.17 * scale, segs=24, rings=14, mat_idx=mat_idx)

    # Glowing individual instrument panel forward of pilot
    if bm_em is not None:
        lib.append_beveled_box(bm_em, (sx, sy - 0.56 * scale, sz + 0.36 * scale), (0.38 * scale, 0.05 * scale, 0.14 * scale), bevel=0.01 * scale, segs=1, rot_euler=(0.45, 0.0, 0.0), mat_idx=mat_idx)


def add_sculpted_airfoil_wing(bm, station_specs, segs=24, cap_start=True, cap_end=True, mat_idx=0):
    """
    Loft a thick, chamfered, beveled multi-station 3D wing volume along arbitrary 3D span stations.
    Each station is a dict:
      center: (x, y, z)
      chord_vec: (dx, dy, dz) unit vector pointing from leading edge (-0.5*chord) to trailing edge (+0.5*chord)
      up_vec: (dx, dy, dz) unit vector pointing wing-up
      chord: total chord length
      thick: total max thickness
      le_bevel: fraction of chord for leading-edge chamfer (default 0.14)
      te_bevel: fraction of chord for trailing-edge chamfer (default 0.16)
    ZERO paper-thin planes: every wing has real thickness and beveled edges.
    """
    rings = []
    # 12-point beveled airfoil polygon in normalized (u in [-0.5..+0.5], w in [-0.5..+0.5])
    # Interpolated smoothly to segs=24 around perimeter for clean normals
    base_u_w = [
        (-0.50, 0.00),
        (-0.46, 0.24),
        (-0.34, 0.44),
        (-0.14, 0.50),
        (0.12, 0.46),
        (0.36, 0.30),
        (0.48, 0.14),
        (0.50, 0.00),
        (0.48, -0.14),
        (0.36, -0.30),
        (0.12, -0.46),
        (-0.14, -0.50),
        (-0.34, -0.44),
        (-0.46, -0.24),
    ]
    for st in station_specs:
        c = Vector(st["center"])
        cv = Vector(st["chord_vec"]).normalized()
        uv = Vector(st["up_vec"]).normalized()
        ch = st["chord"]
        th = st["thick"]
        ring = []
        for u, w in base_u_w:
            pt = c + cv * (u * ch) + uv * (w * th)
            ring.append(tuple(pt))
        rings.append(ring)
    lib.add_loft(bm, rings, cap_start=cap_start, cap_end=cap_end, mat_idx=mat_idx)


def add_circular_docking_port(bm_hull, bm_mech, bm_em, center, outward_vec, radius=0.95, depth=0.42):
    """Build a detailed Corellian/Old-Republic circular airlock docking ring with clamp lugs."""
    c = Vector(center)
    u, v, d = _ortho_basis(outward_vec)
    # Outer beveled armored ring collar
    add_hollow_ring(bm_hull, c + d * (depth * 0.35), d, radius * 1.08, radius * 0.74, radius * 0.96, radius * 0.74, depth * 0.72, segs=32)
    # Recessed mechanical airlock hatch door + center hub
    lib.append_cylinder(bm_mech, c - d * (depth * 0.10), c + d * (depth * 0.36), radius * 0.76, radius * 0.72, segs=28, bevel=radius * 0.04)
    lib.append_cylinder(bm_mech, c + d * (depth * 0.32), c + d * (depth * 0.52), radius * 0.28, radius * 0.22, segs=24, bevel=radius * 0.03)
    # 6 radial docking clamp lugs around rim
    for k in range(6):
        ang = (2.0 * math.pi * k) / 6.0
        rdir = u * math.cos(ang) + v * math.sin(ang)
        lug_p = c + d * (depth * 0.56) + rdir * (radius * 0.86)
        lib.append_cylinder(bm_mech, lug_p - d * (depth * 0.22), lug_p + d * (depth * 0.14), radius * 0.09, radius * 0.075, segs=24)
    if bm_em is not None:
        lib.append_cylinder(bm_em, c + d * (depth * 0.48), c + d * (depth * 0.55), radius * 0.14, radius * 0.14, segs=24)


def add_dorsal_vent_port(bm_hull, bm_mech, center, radius=0.72, height=0.22):
    """Build an iconic Star Wars circular recessed dorsal radiator exhaust port with inner louvers."""
    c = Vector(center)
    up = Vector((0.0, 0.0, 1.0))
    add_hollow_ring(bm_hull, c + up * (height * 0.45), up, radius * 1.08, radius * 0.78, radius * 0.98, radius * 0.78, height, segs=28)
    lib.append_cylinder(bm_mech, c - up * (height * 0.10), c + up * (height * 0.26), radius * 0.80, radius * 0.80, segs=24)
    # Crossed cooling grate slats inside circular port
    for k in range(-2, 3):
        off = k * radius * 0.26
        span = math.sqrt(max(0.04, (radius * 0.74) ** 2 - off * off)) * 1.9
        lib.append_beveled_box(bm_mech, (c.x, c.y + off, c.z + height * 0.46), (span, radius * 0.09, height * 0.26), bevel=0.012, segs=1, rot_euler=(0.35, 0.0, 0.0))


# ===========================================================================
# SHIP 1: punishing_one -- Dengar's Corellian JumpMaster 5000 "Punishing One"
# ===========================================================================

def build_punishing_one(out_glb, meta_json):
    """
    Build Dengar's JumpMaster 5000 "Punishing One" (~18m extent):
      - Starboard (-X in Blender / +X in Godot): armored main fuselage pod, curved
        multi-pane EXT_CanopyGlass cockpit + interior, nose sensor cone, aft engine
        bay with 2 glowing recessed cyan main sublight thruster nozzles on stern.
      - Port (+X in Blender / -X in Godot): sweeping semi-circular beveled crescent
        wing boom arcing outward and aft with recessed structural ribs, heat-exchanger
        grilles, and weathered bronze/rust/sand-cream 2K PBR.
      - Dorsal swivel quad-laser turret, rear ion turret, 2 forward chin/boom laser
        cannons, articulated 2-phase LandingGear.
    """
    lib.clear_scene()
    root = lib.make_empty("PunishingOne_Root")

    # 2K Packed PBR Materials
    mat_hull = lib.make_pbr_hull_material(
        "PO_SandCreamHull",
        base_rgb=(0.73, 0.65, 0.51),
        accent_rgb=(0.48, 0.27, 0.15),
        metallic=0.22,
        roughness=0.52,
        weather=0.62,
        panel_scale=8,
        style="military",
        size=2048,
        seed=101,
    )
    mat_bronze = lib.make_pbr_hull_material(
        "PO_RustBronzeArmor",
        base_rgb=(0.46, 0.25, 0.14),
        accent_rgb=(0.66, 0.43, 0.22),
        metallic=0.40,
        roughness=0.46,
        weather=0.64,
        panel_scale=7,
        style="military",
        size=2048,
        seed=107,
    )
    mat_mech = lib.make_pbr_hull_material(
        "PO_DarkGunmetalMech",
        base_rgb=(0.24, 0.25, 0.27),
        metallic=0.74,
        roughness=0.40,
        weather=0.50,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=113,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.05, 0.08, 0.12), alpha=0.40)
    mat_glow = lib.make_emissive_material("PO_EngineCyan", rgb=(0.22, 0.88, 1.0), strength=5.2)
    mat_dash = lib.make_emissive_material("PO_CockpitAmber", rgb=(0.95, 0.62, 0.18), strength=3.6)

    bm_hull = bmesh.new()
    bm_bronze = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_dash = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Starboard (-X) Armored Main Fuselage Pod (centered at X = -3.55)
    # -----------------------------------------------------------------------
    cx_main = -3.55

    # Forward nose section (Y = -8.75 to -5.45, tapering cleanly into windscreen sill)
    nose_stations = [
        (-8.75, cx_main, -0.10, 0.36, 0.28, 0.85),
        (-8.10, cx_main, -0.06, 0.82, 0.54, 0.82),
        (-7.10, cx_main, -0.04, 1.38, 0.76, 0.78),
        (-6.10, cx_main, -0.10, 1.84, 0.82, 0.74),
        (-5.45, cx_main, -0.22, 2.02, 0.74, 0.72),
    ]
    nose_rings = [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.58) for y, cx, cz, rx, rz, se in nose_stations]
    lib.add_loft(bm_hull, nose_rings, cap_start=True, cap_end=True)

    # Lower cockpit-well hull deck (Y = -5.40 to -1.80) - intentionally dropped down in Z
    # so the cockpit interior sits inside a real recessed bay beneath EXT_CanopyGlass!
    well_stations = [
        (-5.40, cx_main, -0.45, 2.02, 0.70, 0.72),
        (-4.00, cx_main, -0.48, 2.26, 0.74, 0.70),
        (-2.50, cx_main, -0.46, 2.34, 0.76, 0.70),
        (-1.75, cx_main, -0.40, 2.38, 0.82, 0.70),
    ]
    well_rings = [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.65) for y, cx, cz, rx, rz, se in well_stations]
    lib.add_loft(bm_hull, well_rings, cap_start=True, cap_end=True)

    # Main mid & aft armored hull fuselage (Y = -2.05 to +7.85)
    aft_stations = [
        (-2.05, cx_main, 0.14, 2.36, 1.24, 0.72),
        (-0.80, cx_main, 0.24, 2.48, 1.36, 0.70),
        (1.20, cx_main, 0.26, 2.52, 1.38, 0.70),
        (3.40, cx_main, 0.22, 2.42, 1.32, 0.72),
        (5.40, cx_main, 0.16, 2.18, 1.18, 0.74),
        (6.95, cx_main, 0.10, 1.92, 1.02, 0.76),
        (7.78, cx_main, 0.06, 1.72, 0.88, 0.78),
    ]
    aft_rings = [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.62) for y, cx, cz, rx, rz, se in aft_stations]
    lib.add_loft(bm_hull, aft_rings, cap_start=True, cap_end=True)

    # Nose sensor array cone: bronze shroud collar + radar dish + dual prongs + recessed scanner
    # (nose_stations ends smoothly at Y=-5.45 below windscreen sill)
    lib.append_cylinder(bm_bronze, (cx_main, -8.35, -0.08), (cx_main, -9.05, -0.12), 0.56, 0.34, segs=28, bevel=0.05)
    lib.append_cylinder(bm_mech, (cx_main, -8.98, -0.12), (cx_main, -9.28, -0.12), 0.28, 0.14, segs=24, bevel=0.02)
    for sx in (-0.34, 0.34):
        lib.append_cylinder(bm_mech, (cx_main + sx, -8.40, -0.18), (cx_main + sx * 0.78, -9.42, -0.22), 0.065, 0.032, segs=24)
    lib.append_beveled_box(bm_dash, (cx_main, -9.16, -0.02), (0.34, 0.08, 0.08), bevel=0.015, segs=1)

    # Layered bronze/rust & sand-cream beveled armor plating along main starboard fuselage
    lib.append_beveled_box(bm_bronze, (cx_main, -6.55, 0.68), (2.20, 2.15, 0.24), bevel=0.06, segs=2, rot_euler=(0.14, 0.0, 0.0))
    lib.append_beveled_box(bm_bronze, (cx_main - 1.48, 0.50, 0.92), (1.35, 4.60, 0.32), bevel=0.06, segs=2, rot_euler=(0.0, -0.34, 0.0))
    lib.append_beveled_box(bm_bronze, (cx_main + 1.42, 1.00, 0.94), (1.28, 4.20, 0.30), bevel=0.06, segs=2, rot_euler=(0.0, 0.30, 0.0))
    lib.append_beveled_box(bm_hull, (cx_main, 1.25, 1.46), (2.55, 3.80, 0.26), bevel=0.06, segs=2)
    lib.append_beveled_box(bm_bronze, (cx_main, 4.70, 1.26), (2.15, 2.25, 0.26), bevel=0.06, segs=2, rot_euler=(-0.10, 0.0, 0.0))
    lib.append_beveled_box(bm_hull, (cx_main, 6.20, 1.06), (1.80, 1.55, 0.28), bevel=0.05, segs=2)
    # Ventral keel armor skids
    lib.append_beveled_box(bm_bronze, (cx_main, 0.40, -1.16), (2.60, 7.20, 0.24), bevel=0.06, segs=2)
    lib.append_beveled_box(bm_mech, (cx_main, 5.20, -0.96), (2.05, 3.40, 0.24), bevel=0.05, segs=2)

    # Starboard lateral Corellian circular airlock docking ring (-X flank)
    add_circular_docking_port(bm_hull, bm_mech, bm_dash, (cx_main - 2.38, 0.85, 0.12), (-1.0, 0.0, 0.0), radius=0.92, depth=0.44)

    # Recessed aft mechanical engine bay trenches + louvers + exposed pipes on main hull stern
    add_louver_vent_bank(bm_mech, bm_bronze, (cx_main - 1.15, 5.15, 1.12), (1.05, 1.75, 0.22), slat_count=5, slat_axis="Y", rot_euler=(-0.10, -0.22, 0.0))
    add_louver_vent_bank(bm_mech, bm_bronze, (cx_main + 1.15, 5.15, 1.12), (1.05, 1.75, 0.22), slat_count=5, slat_axis="Y", rot_euler=(-0.10, 0.22, 0.0))
    add_pipe_tube(bm_mech, [(cx_main - 1.55, 3.30, 0.86), (cx_main - 1.62, 5.40, 0.72), (cx_main - 1.35, 7.20, 0.56)], radius=0.095)
    add_pipe_tube(bm_mech, [(cx_main + 1.52, 3.20, 0.86), (cx_main + 1.58, 5.35, 0.72), (cx_main + 1.32, 7.20, 0.56)], radius=0.095)
    add_pipe_tube(bm_mech, [(cx_main - 0.55, 4.10, 1.36), (cx_main - 0.65, 6.20, 1.18), (cx_main - 0.82, 7.45, 0.78)], radius=0.075)
    add_pipe_tube(bm_mech, [(cx_main + 0.55, 4.10, 1.36), (cx_main + 0.65, 6.20, 1.18), (cx_main + 0.82, 7.45, 0.78)], radius=0.075)

    # 2 Glowing Recessed Cyan Main Sublight Thruster Nozzles ON THE MAIN HULL STERN (NEVER on wingtip!)
    engine_pts = []
    # Heavy beveled stern thruster frame housing surrounding both main nozzles
    lib.append_beveled_box(bm_mech, (cx_main, 7.55, 0.06), (3.45, 0.86, 1.78), bevel=0.08, segs=2)
    for ex_off in (-0.88, 0.88):
        ep = add_aaa_thruster_bell(
            bm_mech,
            bm_glow,
            center=(cx_main + ex_off, 7.98, 0.06),
            radius=0.68,
            length=1.28,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=10,
            aft_vanes=6,
        )
        engine_pts.append(ep)

    # -----------------------------------------------------------------------
    # B. Curved Multi-Pane Forward EXT_CanopyGlass Cockpit + Pilot Interior
    # -----------------------------------------------------------------------
    cock_y = -3.72
    cock_z = 0.24
    # Recessed dark cockpit floor, sidewalls, rear armored bulkhead & slanted main console
    lib.append_beveled_box(bm_mech, (cx_main, cock_y, cock_z - 0.14), (2.72, 3.10, 0.24), bevel=0.04, segs=1)
    lib.append_beveled_box(bm_mech, (cx_main, cock_y + 1.48, cock_z + 0.54), (2.75, 0.28, 1.18), bevel=0.05, segs=1)
    lib.append_beveled_box(bm_mech, (cx_main, cock_y - 1.16, cock_z + 0.24), (2.15, 0.62, 0.54), bevel=0.04, segs=1, rot_euler=(0.35, 0.0, 0.0))
    lib.append_beveled_box(bm_dash, (cx_main, cock_y - 0.94, cock_z + 0.44), (1.52, 0.08, 0.20), bevel=0.015, segs=1, rot_euler=(0.45, 0.0, 0.0))
    # Dual side-by-side Corellian pilot & tactical gunner seats + pilots inside canopy
    add_cockpit_crew_station(bm_mech, bm_dash, (cx_main - 0.56, cock_y + 0.28, cock_z + 0.02), scale=0.96, with_pilot=True)
    add_cockpit_crew_station(bm_mech, bm_dash, (cx_main + 0.56, cock_y + 0.36, cock_z + 0.02), scale=0.92, with_pilot=True)
    # Armored canopy sill coaming (left & right beveled cockpit cheeks)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_bronze, (cx_main + sx * 1.56, cock_y, cock_z + 0.14), (0.58, 3.40, 0.56), bevel=0.06, segs=2, rot_euler=(0.0, sx * 0.22, 0.0))

    # Curved multi-pane glazed canopy dome (outward-guaranteed quads -> EXT_CanopyGlass)
    cock_int = Vector((cx_main, cock_y + 0.10, cock_z + 0.10))
    c_stations = [
        (-1.62, 0.92, 0.30, 0.26),
        (-1.12, 1.32, 0.78, 0.28),
        (-0.35, 1.54, 1.12, 0.26),
        (0.55, 1.54, 1.20, 0.24),
        (1.42, 1.44, 1.14, 0.22),
    ]
    c_segs = 18
    c_rings = []
    for dy, rx_c, rz_c, z_base in c_stations:
        ring = []
        for k in range(c_segs):
            ang = math.radians(-4.0 + (188.0 * k) / (c_segs - 1))
            px = cx_main + math.cos(ang) * rx_c
            pz = cock_z + z_base + math.sin(ang) * rz_c
            ring.append((px, cock_y + dy, pz))
        c_rings.append(ring)
    for i in range(len(c_rings) - 1):
        for j in range(c_segs - 1):
            add_outward_quad(bm_glass, c_rings[i][j], c_rings[i][j + 1], c_rings[i + 1][j + 1], c_rings[i + 1][j], cock_int)
    # Front curved windscreen nose glass panes closing into nose coaming
    for j in range(c_segs - 1):
        p_bot0 = (c_rings[0][j][0] * 0.85 + cx_main * 0.15, cock_y - 1.84, cock_z + 0.10)
        p_bot1 = (c_rings[0][j + 1][0] * 0.85 + cx_main * 0.15, cock_y - 1.84, cock_z + 0.10)
        add_outward_quad(bm_glass, p_bot0, p_bot1, c_rings[0][j + 1], c_rings[0][j], cock_int)

    # Metallic structural canopy frame arches (smooth swept tubes) & longitudinal mullions
    for st_idx in (0, 2, 4):
        ring = c_rings[st_idx]
        add_pipe_tube(bm_bronze, ring[::2] + [ring[-1]], radius=0.065, segs=24, add_flanges=False)
    for k_idx in (0, 5, 12, 17):
        add_pipe_tube(bm_bronze, [c_rings[i][k_idx] for i in range(len(c_rings))], radius=0.058, segs=24, add_flanges=False)

    # -----------------------------------------------------------------------
    # C. Port (+X) Sweeping Semi-Circular Beveled Crescent Wing Boom
    # -----------------------------------------------------------------------
    # Bridge root deck connecting starboard main hull (-X) cleanly to Port (+X) crescent arc
    bridge_stations = [
        (-1.85, -1.65, -0.06, 2.85, 0.64),
        (0.20, -1.30, -0.06, 2.55, 0.56),
        (2.40, -0.85, -0.06, 2.15, 0.48),
        (4.55, -0.45, -0.06, 1.85, 0.42),
    ]
    br_rings = []
    for bx, by_c, bz_c, half_y, half_z in bridge_stations:
        # Chamfered octagonal cross-section ordered cleanly CCW around YZ loop
        prof_ccw = [
            (bx, by_c - half_y, bz_c + half_z * 0.25),
            (bx, by_c - half_y * 0.82, bz_c + half_z),
            (bx, by_c + half_y * 0.82, bz_c + half_z),
            (bx, by_c + half_y, bz_c + half_z * 0.25),
            (bx, by_c + half_y, bz_c - half_z * 0.25),
            (bx, by_c + half_y * 0.82, bz_c - half_z),
            (bx, by_c - half_y * 0.82, bz_c - half_z),
            (bx, by_c - half_y, bz_c - half_z * 0.25),
        ]
        br_rings.append(prof_ccw)
    lib.add_loft(bm_hull, br_rings, cap_start=True, cap_end=True)

    # Sweeping Semi-Circular Beveled Crescent Wing Arc (curving from forward port -> outer +X -> aft port tip!)
    # Arc center sits near (0.25, 0.95); angle sweeps from -108 deg (forward port root) through 0 deg (+X apex) to +88 deg (aft crescent horn)
    arc_cx = 0.35
    arc_cy = 1.05
    arc_rx = 7.45
    arc_ry = 7.15
    n_arc = 28
    crescent_rings = []
    arc_centers = []
    arc_radials = []
    arc_tangents = []

    for i in range(n_arc):
        t = float(i) / (n_arc - 1)
        ang = math.radians(-108.0 + 196.0 * t)
        ca = math.cos(ang)
        sa = math.sin(ang)
        px = arc_cx + arc_rx * ca
        py = arc_cy + arc_ry * sa
        pz = -0.05 + 0.14 * math.sin(t * math.pi)
        # Outward radial unit vector & tangent along arc
        tx = -arc_rx * sa
        ty = arc_ry * ca
        t_vec = Vector((tx, ty, 0.0)).normalized()
        r_vec = Vector((t_vec.y, -t_vec.x, 0.0)).normalized()  # points radially outward from arc center
        # Verify r_vec points away from arc center
        if r_vec.dot(Vector((px - arc_cx, py - arc_cy, 0.0))) < 0.0:
            r_vec = -r_vec
        up_v = Vector((0.0, 0.0, 1.0))

        # Sculpted radial width & vertical thickness taper cleanly toward both horns
        # Thickest along mid-crescent sweep, sleek beveled blade toward aft tip
        envelope = math.sin(max(0.08, min(0.96, t)) * math.pi) ** 0.55
        w_in = 1.65 * envelope + 0.45 * (1.0 - t)
        w_out = 1.38 * envelope + 0.34
        th_mid = 0.56 * envelope + 0.16

        # Clean unique closed 12-point beveled cross-section along radial r_vec and up_v
        prof_12 = [
            (-w_in, 0.06),
            (-w_in * 0.80, th_mid * 0.62),
            (-w_in * 0.28, th_mid),
            (w_out * 0.25, th_mid * 0.96),
            (w_out * 0.78, th_mid * 0.54),
            (w_out, 0.07),
            (w_out, -0.07),
            (w_out * 0.78, -th_mid * 0.54),
            (w_out * 0.25, -th_mid * 0.96),
            (-w_in * 0.28, -th_mid),
            (-w_in * 0.80, -th_mid * 0.62),
            (-w_in, -0.06),
        ]
        c_pos = Vector((px, py, pz))
        ring = [tuple(c_pos + r_vec * rv + up_v * zv) for rv, zv in prof_12]
        crescent_rings.append(ring)
        arc_centers.append(c_pos)
        arc_radials.append(r_vec)
        arc_tangents.append(t_vec)

    lib.add_loft(bm_hull, crescent_rings, cap_start=True, cap_end=True)

    # Layered weathered bronze armor plates, recessed structural ribs & heat-exchanger grilles along crescent wing!
    for i in range(2, n_arc - 2, 2):
        c_pos = arc_centers[i]
        r_vec = arc_radials[i]
        t_vec = arc_tangents[i]
        yaw_rib = math.atan2(r_vec.y, r_vec.x)
        t_frac = float(i) / (n_arc - 1)
        env = math.sin(max(0.10, min(0.94, t_frac)) * math.pi) ** 0.55
        th_top = 0.56 * env + 0.18
        rib_len = 2.45 * env + 0.55
        # Upper & lower beveled transverse structural ribs
        lib.append_beveled_box(bm_bronze, tuple(c_pos + Vector((0.0, 0.0, th_top))), (rib_len, 0.24, 0.18), bevel=0.04, segs=1, rot_euler=(0.0, 0.0, yaw_rib))
        lib.append_beveled_box(bm_bronze, tuple(c_pos + Vector((0.0, 0.0, -th_top))), (rib_len * 0.92, 0.22, 0.16), bevel=0.04, segs=1, rot_euler=(0.0, 0.0, yaw_rib))
        # Bronze outer leading-edge crescent bumper armor blocks on alternating bays
        if i % 4 == 2:
            out_p = c_pos + r_vec * (0.95 * env + 0.22)
            lib.append_beveled_box(bm_bronze, tuple(out_p + Vector((0.0, 0.0, th_top * 0.58))), (0.88, 1.25, 0.22), bevel=0.045, segs=2, rot_euler=(0.0, 0.0, yaw_rib))
            # Recessed mechanical radiator vent slats inside crescent upper surface
            add_louver_vent_bank(bm_mech, bm_hull, tuple(c_pos - r_vec * (0.35 * env) + Vector((0.0, 0.0, th_top + 0.02))), (1.05, 0.92, 0.16), slat_count=4, slat_axis="X", rot_euler=(0.0, 0.0, yaw_rib))

    # Crescent aft wingtip beveled stabilizer cap + heat-exchanger vent pod (NO thrusters on wingtip!)
    tip_c = arc_centers[-1]
    tip_r = arc_radials[-1]
    tip_yaw = math.atan2(tip_r.y, tip_r.x)
    lib.append_beveled_box(bm_bronze, tuple(tip_c + Vector((0.0, 0.0, 0.02))), (1.45, 0.82, 0.42), bevel=0.06, segs=2, rot_euler=(0.0, 0.0, tip_yaw))
    add_louver_vent_bank(bm_mech, bm_bronze, tuple(tip_c + Vector((0.0, 0.0, 0.24))), (0.92, 0.56, 0.12), slat_count=4, slat_axis="X", rot_euler=(0.0, 0.0, tip_yaw))

    # Exposed recessed mechanical bridge bay between main starboard hull and port crescent arc
    add_louver_vent_bank(bm_mech, bm_bronze, (0.95, -1.30, 0.58), (2.40, 2.25, 0.22), slat_count=6, slat_axis="Y")
    add_louver_vent_bank(bm_mech, bm_bronze, (0.95, -1.30, -0.58), (2.20, 1.95, 0.20), slat_count=5, slat_axis="Y")
    add_pipe_tube(bm_mech, [(-1.35, 1.20, 0.26), (1.10, 1.05, 0.20), (3.80, 0.55, 0.16), (6.00, 0.65, 0.12)], radius=0.11)
    add_pipe_tube(bm_mech, [(-1.35, 1.95, -0.05), (0.85, 1.90, -0.08), (3.45, 2.40, -0.08), (5.55, 3.10, -0.06)], radius=0.10)
    # Structural diagonal aft brace strut connecting aft main hull to inner crescent spar
    lib.append_cylinder(bm_mech, (-1.65, 3.60, -0.06), (5.25, 4.10, -0.06), 0.24, 0.18, segs=24, bevel=0.03)
    lib.append_beveled_box(bm_bronze, (1.80, 3.85, -0.06), (2.80, 0.52, 0.36), bevel=0.05, segs=2, rot_euler=(0.0, 0.0, 0.08))

    # -----------------------------------------------------------------------
    # D. Weapons: 2 Forward Chin/Boom Laser Cannons + Dorsal Quad Turret + Rear Ion Turret
    # -----------------------------------------------------------------------
    cannon_pts = []
    # Cannon 1: Starboard chin below nose sensor cone
    lib.append_beveled_box(bm_mech, (cx_main - 0.92, -6.20, -0.66), (0.48, 1.18, 0.42), bevel=0.05, segs=2)
    c_tip_1 = lib.add_laser_cannon(bm_mech, (cx_main - 0.92, -6.60, -0.74), length=2.85, radius=0.11, dir_vec=(0.0, -1.0, 0.0))
    cannon_pts.append(tuple(c_tip_1))

    # Cannon 2: Port forward crescent leading-edge boom mount
    lib.append_beveled_box(bm_bronze, (1.55, -5.05, -0.18), (0.68, 1.45, 0.52), bevel=0.06, segs=2)
    c_tip_2 = lib.add_laser_cannon(bm_mech, (1.55, -5.60, -0.22), length=2.95, radius=0.11, dir_vec=(0.0, -1.0, 0.0))
    cannon_pts.append(tuple(c_tip_2))

    # Real 3D Dorsal Swivel Quad-Laser Turret on Main Hull Deck
    dorsal_turret_pt = add_sculpted_turret(
        bm_bronze,
        bm_mech,
        bm_dash,
        center=(cx_main, 1.25, 1.62),
        scale=1.12,
        barrels=4,
        facing=(0.0, -1.0, 0.0),
        elevation_deg=8.0,
    )

    # Real 3D Rear Ion Turret overlooking aft hull stern
    rear_turret_pt = add_sculpted_turret(
        bm_bronze,
        bm_mech,
        bm_dash,
        center=(cx_main, 6.20, 1.24),
        scale=0.84,
        barrels=2,
        facing=(0.0, 1.0, 0.0),
        elevation_deg=6.0,
    )

    # Finalize Mesh Objects
    lib.make_mesh_object("PO_HullPrimary", bm_hull, mat=mat_hull, parent=root, uv_scale=0.14, smooth_deg=34.0)
    lib.make_mesh_object("PO_ArmorBronze", bm_bronze, mat=mat_bronze, parent=root, uv_scale=0.16, smooth_deg=32.0)
    lib.make_mesh_object("PO_MechDetails", bm_mech, mat=mat_mech, parent=root, uv_scale=0.22, smooth_deg=36.0)
    lib.make_mesh_object("PO_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=42.0)
    lib.make_mesh_object("PO_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.25, smooth_deg=40.0)
    lib.make_mesh_object("PO_CockpitEmissive", bm_dash, mat=mat_dash, parent=root, uv_scale=0.25, smooth_deg=36.0)

    # Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        parent_root=root,
        mat_hull=mat_bronze,
        mat_mech=mat_mech,
        nose_pt=(cx_main, -4.60, -1.05),
        left_pt=(4.20, 1.15, -0.68),
        right_pt=(cx_main - 0.85, 4.40, -1.15),
        ground_z=-2.75,
        pad_scale=1.40,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 2: mist_hunter -- Zuckuss & 4-LOM's Byblos G-1A Starfighter "Mist Hunter"
# ===========================================================================

def build_mist_hunter(out_glb, meta_json):
    """
    Build Zuckuss & 4-LOM's Byblos G-1A Starfighter "Mist Hunter" (~18m extent):
      - Rugged industrial swept twin-boom bounty-hunter starfighter in weathered
        olive-sage, dark gunmetal & tarnished ochre 2K PBR.
      - Wide beveled armored central hull with heavy forward mandible prow, stepped
        recessed dual-pilot cockpit with beveled mullions + EXT_CanopyGlass, dorsal
        radar/sensor dome, dorsal turret cupola + rear turret.
      - Flanking swept armored wing sponsons carrying 4 glowing cyan rear sublight
        thruster bells (upper & lower pairs on port & starboard nacelles, ALL 4 lit!).
      - 2 heavy chin-mounted multi-stage laser cannons, articulated 2-phase LandingGear.
    """
    lib.clear_scene()
    root = lib.make_empty("MistHunter_Root")

    # 2K Packed PBR Materials
    mat_olive = lib.make_pbr_hull_material(
        "MH_OliveSageHull",
        base_rgb=(0.36, 0.42, 0.31),
        accent_rgb=(0.56, 0.44, 0.21),
        metallic=0.26,
        roughness=0.52,
        weather=0.58,
        panel_scale=8,
        style="military",
        size=2048,
        seed=211,
    )
    mat_ochre = lib.make_pbr_hull_material(
        "MH_TarnishedOchre",
        base_rgb=(0.58, 0.44, 0.20),
        accent_rgb=(0.32, 0.24, 0.14),
        metallic=0.35,
        roughness=0.48,
        weather=0.60,
        panel_scale=7,
        style="military",
        size=2048,
        seed=223,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MH_DarkGunmetal",
        base_rgb=(0.20, 0.22, 0.24),
        metallic=0.76,
        roughness=0.38,
        weather=0.48,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=229,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.09, 0.08), alpha=0.38)
    mat_glow = lib.make_emissive_material("MH_EngineCyan", rgb=(0.22, 0.90, 1.0), strength=5.2)
    mat_hud = lib.make_emissive_material("MH_CockpitGreenAmber", rgb=(0.38, 0.95, 0.56), strength=3.6)

    bm_olive = bmesh.new()
    bm_ochre = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_hud = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Wide Beveled Armored Central Hull + Heavy Forward Mandible Prow
    # -----------------------------------------------------------------------
    # Lower hull core running beneath the recessed cockpit bay
    core_bot_stations = [
        (-5.60, 0.0, -0.32, 2.25, 0.56, 0.65),
        (-3.60, 0.0, -0.36, 2.75, 0.66, 0.65),
        (-1.20, 0.0, -0.34, 2.95, 0.72, 0.66),
        (0.40, 0.0, -0.26, 3.00, 0.80, 0.66),
    ]
    lib.add_loft(
        bm_olive,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=0.68) for y, cx, cz, rx, rz, se in core_bot_stations],
        cap_start=True,
        cap_end=True,
    )

    # Full-height armored mid & aft central hull (Y = -0.10 to +7.25)
    core_aft_stations = [
        (-0.10, 0.0, 0.24, 3.00, 1.38, 0.66),
        (1.60, 0.0, 0.30, 2.98, 1.44, 0.66),
        (3.80, 0.0, 0.24, 2.86, 1.38, 0.68),
        (5.80, 0.0, 0.14, 2.55, 1.18, 0.70),
        (7.15, 0.0, 0.06, 2.18, 0.94, 0.72),
    ]
    lib.add_loft(
        bm_olive,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.64) for y, cx, cz, rx, rz, se in core_aft_stations],
        cap_start=True,
        cap_end=True,
    )

    # Twin Heavy Forward Armored Mandible Prow Prongs (flanking central tractor/sensor recess)
    for sx in (-1.0, 1.0):
        mand_stations = [
            (-8.35, sx * 1.48, -0.18, 0.52, 0.36, 0.62),
            (-7.35, sx * 1.56, -0.14, 0.78, 0.50, 0.62),
            (-5.85, sx * 1.66, -0.06, 1.06, 0.64, 0.64),
            (-4.20, sx * 1.72, 0.00, 1.24, 0.74, 0.66),
        ]
        lib.add_loft(
            bm_olive,
            [lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=se, flat_bottom=0.65) for y, cx, cz, rx, rz, se in mand_stations],
            cap_start=True,
            cap_end=True,
        )
        # Tarnished ochre mandible top glacis armor plates + beveled bumper tips
        lib.append_beveled_box(bm_ochre, (sx * 1.56, -6.45, 0.38), (1.18, 3.05, 0.24), bevel=0.05, segs=2, rot_euler=(0.14, sx * 0.08, sx * -0.06))
        lib.append_beveled_box(bm_mech, (sx * 1.48, -8.38, -0.18), (0.76, 0.32, 0.44), bevel=0.04, segs=2)
        lib.append_beveled_box(bm_hud, (sx * 1.48, -8.54, -0.16), (0.36, 0.05, 0.14), bevel=0.01, segs=1)
        # Side cheek armor plates flanking cockpit
        lib.append_beveled_box(bm_ochre, (sx * 2.48, -2.05, 0.32), (0.72, 4.10, 0.72), bevel=0.06, segs=2, rot_euler=(0.0, sx * 0.22, 0.0))

    # Central recessed tractor-beam emitter & forward sensor manifold between the twin mandibles
    lib.append_beveled_box(bm_mech, (0.0, -5.80, -0.18), (1.35, 2.20, 0.72), bevel=0.05, segs=2)
    lib.append_cylinder(bm_mech, (0.0, -6.50, -0.16), (0.0, -7.28, -0.16), 0.38, 0.26, segs=28, bevel=0.03)
    add_hollow_ring(bm_ochre, (0.0, -7.26, -0.16), (0.0, -1.0, 0.0), 0.38, 0.24, 0.34, 0.24, 0.26, segs=28)
    lib.append_cylinder(bm_hud, (0.0, -7.12, -0.16), (0.0, -7.24, -0.16), 0.22, 0.20, segs=24)

    # Dorsal armored spine & layered ochre/olive plates
    lib.append_beveled_box(bm_ochre, (0.0, 1.45, 1.56), (3.40, 3.10, 0.26), bevel=0.06, segs=2)
    lib.append_beveled_box(bm_olive, (0.0, 3.65, 1.52), (2.95, 2.45, 0.28), bevel=0.06, segs=2)
    lib.append_beveled_box(bm_ochre, (0.0, 6.20, 1.12), (2.25, 1.75, 0.26), bevel=0.05, segs=2)
    # Ventral belly armor plate
    lib.append_beveled_box(bm_mech, (0.0, 1.40, -1.06), (3.55, 7.60, 0.24), bevel=0.06, segs=2)

    # Dorsal Radar / Sensor Dish Dome (offset port-dorsal on spine)
    lib.append_cylinder(bm_mech, (1.15, 1.62, 1.50), (1.15, 1.62, 1.96), 0.52, 0.40, segs=28, bevel=0.04)
    lib.append_sphere(bm_ochre, (1.15, 1.62, 2.02), 0.54, 0.54, 0.28, segs=28, rings=14)
    lib.append_cylinder(bm_mech, (1.15, 1.62, 2.24), (1.15, 1.25, 2.52), 0.08, 0.03, segs=24)

    # Central aft mechanical stern bay with radiator louver banks & conduits
    add_louver_vent_bank(bm_mech, bm_ochre, (0.0, 7.12, 0.04), (3.10, 1.22, 0.34), slat_count=5, slat_axis="Y", rot_euler=(-math.pi * 0.5, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        add_louver_vent_bank(bm_mech, bm_olive, (sx * 1.48, 4.95, 1.28), (1.10, 1.65, 0.20), slat_count=5, slat_axis="Y", rot_euler=(-0.14, sx * 0.24, 0.0))
        add_pipe_tube(bm_mech, [(sx * 2.20, 1.80, 0.96), (sx * 2.55, 3.60, 0.86), (sx * 2.35, 6.20, 0.62)], radius=0.095, add_flanges=False)

    # -----------------------------------------------------------------------
    # B. Stepped Recessed Dual-Pilot Cockpit + Beveled Mullions + EXT_CanopyGlass
    # -----------------------------------------------------------------------
    cy_c = -2.25
    cz_c = 0.40
    # Dark interior cockpit tub, bulkheads, dual consoles
    lib.append_beveled_box(bm_mech, (0.0, cy_c + 0.10, cz_c - 0.10), (3.15, 3.30, 0.24), bevel=0.04, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_c + 1.85, cz_c + 0.66), (3.20, 0.32, 1.38), bevel=0.05, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_c - 1.18, cz_c + 0.26), (2.45, 0.68, 0.56), bevel=0.04, segs=1, rot_euler=(0.35, 0.0, 0.0))
    lib.append_beveled_box(bm_hud, (0.0, cy_c - 0.96, cz_c + 0.46), (1.85, 0.07, 0.22), bevel=0.015, segs=1, rot_euler=(0.45, 0.0, 0.0))
    # Zuckuss & 4-LOM side-by-side pilot/navigator seats inside canopy
    add_cockpit_crew_station(bm_mech, bm_hud, (-0.68, cy_c + 0.34, cz_c + 0.04), scale=1.0, with_pilot=True)
    add_cockpit_crew_station(bm_mech, bm_hud, (0.68, cy_c + 0.34, cz_c + 0.04), scale=1.0, with_pilot=True)

    # Faceted angular stepped armored cockpit canopy (trapezoidal wrap-around panes + roof armor)
    cock_int = Vector((0.0, cy_c + 0.25, cz_c + 0.28))
    # Bottom sill arc (7 points from Starboard aft -> nose -> Port aft)
    bot_pts = [
        (-1.82, cy_c + 1.75, cz_c + 0.28),
        (-1.68, cy_c - 0.15, cz_c + 0.26),
        (-1.26, cy_c - 1.48, cz_c + 0.20),
        (0.00, cy_c - 1.82, cz_c + 0.16),
        (1.26, cy_c - 1.48, cz_c + 0.20),
        (1.68, cy_c - 0.15, cz_c + 0.26),
        (1.82, cy_c + 1.75, cz_c + 0.28),
    ]
    # Upper brow arc
    top_pts = [
        (-1.38, cy_c + 1.75, cz_c + 1.32),
        (-1.24, cy_c + 0.20, cz_c + 1.30),
        (-0.88, cy_c - 0.72, cz_c + 1.18),
        (0.00, cy_c - 0.94, cz_c + 1.12),
        (0.88, cy_c - 0.72, cz_c + 1.18),
        (1.24, cy_c + 0.20, cz_c + 1.30),
        (1.38, cy_c + 1.75, cz_c + 1.32),
    ]
    for i in range(len(bot_pts) - 1):
        add_outward_quad(bm_glass, bot_pts[i], bot_pts[i + 1], top_pts[i + 1], top_pts[i], cock_int)
    # Upper glazed skylight panes between side roofs
    add_outward_quad(bm_glass, top_pts[2], top_pts[3], (0.0, cy_c + 0.65, cz_c + 1.36), (-0.75, cy_c + 0.65, cz_c + 1.34), cock_int)
    add_outward_quad(bm_glass, top_pts[3], top_pts[4], (0.75, cy_c + 0.65, cz_c + 1.34), (0.0, cy_c + 0.65, cz_c + 1.36), cock_int)

    # Heavy beveled metallic canopy mullions & armored roof hood
    for i in range(len(bot_pts)):
        lib.append_cylinder(bm_mech, bot_pts[i], top_pts[i], 0.082, 0.075, segs=24, bevel=0.015)
    for i in range(len(bot_pts) - 1):
        lib.append_cylinder(bm_mech, bot_pts[i], bot_pts[i + 1], 0.088, 0.088, segs=24)
        lib.append_cylinder(bm_ochre, top_pts[i], top_pts[i + 1], 0.095, 0.095, segs=24)
    # Armored cockpit roof brow plate behind skylight
    lib.append_beveled_box(bm_olive, (0.0, cy_c + 1.25, cz_c + 1.40), (2.68, 1.32, 0.24), bevel=0.05, segs=2)

    # -----------------------------------------------------------------------
    # C. Flanking Swept Armored Wing Sponsons & Twin-Boom Quad Engine Nacelles
    # -----------------------------------------------------------------------
    engine_pts = []
    for sx in (-1.0, 1.0):
        # 1. Thick sculpted swept armored wing spanning from central hull out to X = +-9.0
        wing_specs = [
            {"center": (sx * 2.45, 1.65, 0.05), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (0.0, 0.0, 1.0), "chord": 7.60, "thick": 1.32},
            {"center": (sx * 4.45, 2.35, 0.02), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (0.0, 0.0, 1.0), "chord": 6.80, "thick": 1.18},
            {"center": (sx * 6.85, 3.65, -0.10), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (0.0, 0.0, 1.0), "chord": 4.95, "thick": 0.72},
            {"center": (sx * 8.85, 4.95, -0.26), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (0.0, 0.0, 1.0), "chord": 3.45, "thick": 0.44},
        ]
        add_sculpted_airfoil_wing(bm_olive, wing_specs)

        # Layered tarnished-ochre armored overlay plates & heat-sink louvers on upper wing
        lib.append_beveled_box(bm_ochre, (sx * 6.55, 3.55, 0.30), (2.45, 2.85, 0.18), bevel=0.045, segs=2, rot_euler=(0.0, sx * 0.06, sx * -0.46))
        add_louver_vent_bank(bm_mech, bm_olive, (sx * 6.45, 3.65, 0.42), (1.35, 1.45, 0.16), slat_count=5, slat_axis="Y", rot_euler=(0.0, sx * 0.06, sx * -0.46))

        # Canted armored wingtip boom / stabilizer fin (thick beveled 3D volume!)
        lib.append_beveled_box(bm_ochre, (sx * 8.95, 4.95, -0.24), (0.48, 4.10, 1.05), bevel=0.07, segs=2, rot_euler=(0.0, sx * 0.18, 0.0))
        lib.append_beveled_box(bm_olive, (sx * 9.02, 5.20, -0.96), (0.34, 3.35, 1.15), bevel=0.06, segs=2, rot_euler=(0.0, sx * -0.24, 0.0))
        lib.append_cylinder(bm_mech, (sx * 8.95, 3.20, -0.24), (sx * 8.95, 1.85, -0.24), 0.14, 0.06, segs=24)

        # 2. Heavy Twin-Boom Mid-Wing Armored Engine Nacelle Sponson (at X = +-4.45)
        nx = sx * 4.45
        nac_stations = [
            (-1.95, nx, 0.0, 0.72, 0.76, 0.64),
            (-0.75, nx, 0.0, 1.08, 1.18, 0.62),
            (1.60, nx, 0.0, 1.18, 1.32, 0.62),
            (4.80, nx, 0.0, 1.16, 1.30, 0.62),
            (6.15, nx, 0.0, 1.06, 1.24, 0.64),
        ]
        lib.add_loft(
            bm_olive,
            [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se) for y, cx, cz, rx, rz, se in nac_stations],
            cap_start=True,
            cap_end=True,
        )
        # Forward armored radiator intake scoop & splitter vanes on nacelle front
        add_hollow_ring(bm_ochre, (nx, -1.85, 0.0), (0.0, -1.0, 0.0), 0.88, 0.60, 0.78, 0.56, 0.56, segs=28)
        lib.append_beveled_box(bm_mech, (nx, -1.70, 0.0), (1.12, 0.42, 0.14), bevel=0.02, segs=1)
        lib.append_beveled_box(bm_mech, (nx, -1.70, 0.0), (0.14, 0.42, 1.12), bevel=0.02, segs=1)
        # Beveled ochre armored top/bottom cowling stripes on nacelle
        lib.append_beveled_box(bm_ochre, (nx, 2.40, 1.30), (1.42, 5.40, 0.24), bevel=0.06, segs=2)
        lib.append_beveled_box(bm_ochre, (nx, 2.40, -1.30), (1.42, 5.40, 0.24), bevel=0.06, segs=2)
        # Side mechanical cooling pipes along outer nacelle flank
        add_pipe_tube(bm_mech, [(nx + sx * 1.12, -0.35, 0.36), (nx + sx * 1.22, 2.40, 0.36), (nx + sx * 1.10, 5.45, 0.36)], radius=0.085, add_flanges=False)
        add_pipe_tube(bm_mech, [(nx + sx * 1.12, -0.35, -0.36), (nx + sx * 1.22, 2.40, -0.36), (nx + sx * 1.10, 5.45, -0.36)], radius=0.085, add_flanges=False)

        # 3. Upper & Lower Pair of Glowing Cyan Sublight Thruster Bells on BOTH Nacelles (ALL 4 LIT!)
        lib.append_beveled_box(bm_mech, (nx, 6.08, 0.0), (1.92, 0.62, 2.42), bevel=0.07, segs=2)
        for ez in (0.60, -0.60):
            ep = add_aaa_thruster_bell(
                bm_mech,
                bm_glow,
                center=(nx, 6.38, ez),
                radius=0.56,
                length=1.12,
                dir_vec=(0.0, 1.0, 0.0),
                vane_count=6,
                aft_vanes=4,
            )
            engine_pts.append(ep)

    # -----------------------------------------------------------------------
    # D. Weapons: 2 Heavy Chin-Mounted Laser Cannons + Dorsal Cupola + Rear Turret
    # -----------------------------------------------------------------------
    cannon_pts = []
    for sx in (-1.0, 1.0):
        # Heavy beveled chin recoil mount under each forward mandible
        lib.append_beveled_box(bm_mech, (sx * 1.62, -5.20, -0.78), (0.62, 1.85, 0.54), bevel=0.06, segs=2)
        lib.append_beveled_box(bm_ochre, (sx * 1.62, -4.95, -0.58), (0.72, 1.15, 0.32), bevel=0.04, segs=1)
        tip = lib.add_laser_cannon(bm_mech, (sx * 1.62, -5.70, -0.82), length=3.45, radius=0.135, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip))

    # Real 3D Dorsal Turret Cupola
    dorsal_turret_pt = add_sculpted_turret(
        bm_ochre,
        bm_mech,
        bm_hud,
        center=(0.0, 3.55, 1.66),
        scale=1.08,
        barrels=2,
        facing=(0.0, -1.0, 0.0),
        elevation_deg=8.0,
    )

    # Real 3D Rear Turret on aft dorsal overhang
    rear_turret_pt = add_sculpted_turret(
        bm_ochre,
        bm_mech,
        bm_hud,
        center=(0.0, 6.30, 1.24),
        scale=0.82,
        barrels=2,
        facing=(0.0, 1.0, 0.0),
        elevation_deg=6.0,
    )

    # Finalize Mesh Objects
    lib.make_mesh_object("MH_HullOlive", bm_olive, mat=mat_olive, parent=root, uv_scale=0.14, smooth_deg=34.0)
    lib.make_mesh_object("MH_ArmorOchre", bm_ochre, mat=mat_ochre, parent=root, uv_scale=0.16, smooth_deg=32.0)
    lib.make_mesh_object("MH_MechGunmetal", bm_mech, mat=mat_mech, parent=root, uv_scale=0.22, smooth_deg=36.0)
    lib.make_mesh_object("MH_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=42.0)
    lib.make_mesh_object("MH_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.25, smooth_deg=40.0)
    lib.make_mesh_object("MH_CockpitEmissive", bm_hud, mat=mat_hud, parent=root, uv_scale=0.25, smooth_deg=36.0)

    # Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        parent_root=root,
        mat_hull=mat_ochre,
        mat_mech=mat_mech,
        nose_pt=(0.0, -4.45, -1.00),
        left_pt=(4.45, 2.40, -1.25),
        right_pt=(-4.45, 2.40, -1.25),
        ground_z=-2.80,
        pad_scale=1.42,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 3: ravenclaw -- Kyle Katarn's "Raven's Claw" (Jedi Outcast / Academy)
# ===========================================================================

def build_ravenclaw(out_glb, meta_json):
    """
    Build Kyle Katarn's "Raven's Claw" (~17.5m extent):
      - Sleek, predatory, dark-anodized gunmetal/slate-titanium & subtle amber-gold trim.
      - Tapered sculptural needle-wedge fuselage with beveled armor cowls, sleek curved
        forward-swept multi-pane EXT_CanopyGlass cockpit + dual-seat interior, recessed
        air scoops & dorsal spine fin.
      - Thick, beveled, sculpted swept-back gull/arrow wings with layered wingtip
        stabilizer plates (ZERO paper-thin 2D planes!).
      - 2 heavy integrated wing-root multi-stage laser cannons, real dorsal/rear
        micro-turret mounts, 2 large glowing cyan aft turbine bells inside beveled
        stern shrouds, articulated 2-phase LandingGear.
    """
    lib.clear_scene()
    root = lib.make_empty("RavensClaw_Root")

    # 2K Packed PBR Materials
    mat_slate = lib.make_pbr_hull_material(
        "RC_DarkSlateTitanium",
        base_rgb=(0.24, 0.27, 0.33),
        accent_rgb=(0.16, 0.18, 0.23),
        metallic=0.62,
        roughness=0.36,
        weather=0.32,
        panel_scale=9,
        style="military",
        size=2048,
        seed=307,
    )
    mat_mech = lib.make_pbr_hull_material(
        "RC_GraphiteGunmetal",
        base_rgb=(0.15, 0.17, 0.20),
        metallic=0.78,
        roughness=0.34,
        weather=0.34,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=313,
    )
    mat_gold = lib.make_pbr_hull_material(
        "RC_AmberGoldTrim",
        base_rgb=(0.76, 0.54, 0.18),
        accent_rgb=(0.54, 0.36, 0.11),
        metallic=0.76,
        roughness=0.28,
        weather=0.20,
        panel_scale=8,
        style="military",
        size=2048,
        seed=317,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.11), alpha=0.38)
    mat_glow = lib.make_emissive_material("RC_EngineCyan", rgb=(0.20, 0.88, 1.0), strength=5.4)
    mat_hud = lib.make_emissive_material("RC_AmberAvionics", rgb=(1.0, 0.68, 0.20), strength=3.8)

    bm_slate = bmesh.new()
    bm_mech = bmesh.new()
    bm_gold = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_hud = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Tapered Sculptural Needle-Wedge Main Fuselage & Beveled Armor Cowls
    # -----------------------------------------------------------------------
    # Forward tapered avian beak nose cone (Y = -8.70 to -3.55, flowing into windscreen sill)
    beak_stations = [
        (-8.70, 0.0, -0.26, 0.18, 0.14, 0.72),
        (-7.75, 0.0, -0.22, 0.46, 0.28, 0.70),
        (-6.40, 0.0, -0.16, 0.88, 0.44, 0.68),
        (-4.85, 0.0, -0.14, 1.34, 0.56, 0.66),
        (-3.55, 0.0, -0.18, 1.68, 0.56, 0.66),
    ]
    lib.add_loft(
        bm_slate,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.60) for y, cx, cz, rx, rz, se in beak_stations],
        cap_start=True,
        cap_end=True,
    )

    # Lower cockpit-well hull cradle (Y = -3.45 to +1.05) dropped in Z so cockpit interior is recessed
    cradle_stations = [
        (-3.45, 0.0, -0.36, 1.70, 0.56, 0.66),
        (-1.60, 0.0, -0.42, 2.02, 0.62, 0.66),
        (0.15, 0.0, -0.40, 2.18, 0.66, 0.66),
        (1.05, 0.0, -0.34, 2.24, 0.70, 0.66),
    ]
    lib.add_loft(
        bm_slate,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.66) for y, cx, cz, rx, rz, se in cradle_stations],
        cap_start=True,
        cap_end=True,
    )

    # Mid & aft sculpted fuselage spine body (Y = +0.85 to +7.85)
    body_stations = [
        (0.85, 0.0, 0.16, 2.24, 1.18, 0.66),
        (2.40, 0.0, 0.22, 2.32, 1.24, 0.66),
        (4.40, 0.0, 0.16, 2.22, 1.14, 0.68),
        (6.40, 0.0, 0.08, 2.04, 0.98, 0.70),
        (7.72, 0.0, 0.02, 1.88, 0.86, 0.72),
    ]
    lib.add_loft(
        bm_slate,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=0.62) for y, cx, cz, rx, rz, se in body_stations],
        cap_start=True,
        cap_end=True,
    )

    # Predatory nose beak trim strakes, recessed sensor slit & beveled dorsal/ventral cowls
    lib.append_beveled_box(bm_gold, (0.0, -6.15, 0.34), (0.34, 4.10, 0.14), bevel=0.03, segs=2, rot_euler=(0.13, 0.0, 0.0))
    lib.append_beveled_box(bm_mech, (0.0, -8.52, -0.26), (0.44, 0.56, 0.22), bevel=0.03, segs=1)
    lib.append_beveled_box(bm_hud, (0.0, -8.78, -0.24), (0.24, 0.06, 0.08), bevel=0.01, segs=1)
    for sx in (-1.0, 1.0):
        # Sleek beveled cheek armor cowls + amber-gold trim bars tapering along nose
        lib.append_beveled_box(bm_slate, (sx * 1.12, -5.25, -0.02), (0.42, 3.65, 0.44), bevel=0.05, segs=2, rot_euler=(0.06, sx * 0.24, sx * 0.22))
        lib.append_beveled_box(bm_gold, (sx * 1.26, -4.95, 0.12), (0.14, 3.15, 0.12), bevel=0.025, segs=1, rot_euler=(0.06, sx * 0.24, sx * 0.22))
        # Flanking recessed air scoops / cooling intakes (with beveled cowl & internal splitter vanes)
        lib.append_beveled_box(bm_slate, (sx * 2.15, 0.85, 0.26), (0.86, 3.45, 0.82), bevel=0.08, segs=2, rot_euler=(0.0, sx * 0.14, sx * -0.06))
        lib.append_beveled_box(bm_gold, (sx * 2.48, 0.55, 0.52), (0.18, 2.65, 0.16), bevel=0.03, segs=1, rot_euler=(0.0, sx * 0.14, sx * -0.06))
        # Dark recessed intake mouth + horizontal splitter vanes
        lib.append_beveled_box(bm_mech, (sx * 2.18, -0.82, 0.24), (0.64, 0.42, 0.58), bevel=0.03, segs=1)
        for vz in (-0.14, 0.02, 0.18):
            lib.append_beveled_box(bm_mech, (sx * 2.18, -0.96, 0.24 + vz), (0.58, 0.24, 0.05), bevel=0.01, segs=1)
        # Dorsal cooling louver strips aft of intakes
        add_louver_vent_bank(bm_mech, bm_slate, (sx * 1.15, 4.75, 1.10), (0.88, 2.35, 0.18), slat_count=6, slat_axis="Y", rot_euler=(-0.08, sx * 0.18, 0.0))

    # Sculpted Beveled Dorsal Spine Fin (rising sleekly behind the dorsal micro-turret)
    spine_specs = [
        {"center": (0.0, 4.95, 1.18), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 4.95, "thick": 0.58},
        {"center": (0.0, 5.65, 1.72), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 3.85, "thick": 0.36},
        {"center": (0.0, 6.45, 2.24), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 2.35, "thick": 0.20},
    ]
    add_sculpted_airfoil_wing(bm_slate, spine_specs)
    lib.append_beveled_box(bm_gold, (0.0, 6.38, 2.26), (0.24, 2.15, 0.14), bevel=0.03, segs=1, rot_euler=(-0.12, 0.0, 0.0))
    # Ventral armored keel fin & equipment belly
    lib.append_beveled_box(bm_mech, (0.0, 2.15, -0.96), (2.35, 6.80, 0.24), bevel=0.06, segs=2)

    # -----------------------------------------------------------------------
    # B. Sleek Forward-Swept Multi-Pane EXT_CanopyGlass Cockpit + Dual-Seat Interior
    # -----------------------------------------------------------------------
    cy_c = -1.20
    cz_c = 0.24
    # Recessed dark cockpit interior tub, aft bulkhead, angled twin wrap-around dash
    lib.append_beveled_box(bm_mech, (0.0, cy_c + 0.05, cz_c - 0.12), (2.45, 3.80, 0.22), bevel=0.04, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_c + 2.02, cz_c + 0.56), (2.48, 0.28, 1.18), bevel=0.05, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_c - 1.38, cz_c + 0.22), (1.92, 0.72, 0.48), bevel=0.04, segs=1, rot_euler=(0.34, 0.0, 0.0))
    lib.append_beveled_box(bm_hud, (0.0, cy_c - 1.16, cz_c + 0.40), (1.42, 0.06, 0.18), bevel=0.012, segs=1, rot_euler=(0.45, 0.0, 0.0))
    # Dual-seat interior (Kyle Katarn & Jan Ors slightly staggered predatory courier seats!)
    add_cockpit_crew_station(bm_mech, bm_hud, (-0.52, cy_c + 0.18, cz_c + 0.02), scale=0.92, with_pilot=True)
    add_cockpit_crew_station(bm_mech, bm_hud, (0.52, cy_c + 0.48, cz_c + 0.04), scale=0.90, with_pilot=True)

    # Sleek forward-swept teardrop multi-pane glass canopy
    cock_int = Vector((0.0, cy_c + 0.15, cz_c + 0.12))
    rc_stations = [
        (-2.22, 0.48, 0.16, 0.20),
        (-1.45, 1.06, 0.66, 0.24),
        (-0.45, 1.36, 1.04, 0.24),
        (0.75, 1.38, 1.12, 0.24),
        (1.98, 1.24, 1.04, 0.22),
    ]
    c_segs = 18
    c_rings = []
    for dy, rx_c, rz_c, z_base in rc_stations:
        ring = []
        for k in range(c_segs):
            ang = math.radians(-4.0 + (188.0 * k) / (c_segs - 1))
            px = math.cos(ang) * rx_c
            pz = cz_c + z_base + math.sin(ang) * rz_c
            ring.append((px, cy_c + dy, pz))
        c_rings.append(ring)
    for i in range(len(c_rings) - 1):
        for j in range(c_segs - 1):
            add_outward_quad(bm_glass, c_rings[i][j], c_rings[i][j + 1], c_rings[i + 1][j + 1], c_rings[i + 1][j], cock_int)
    for j in range(c_segs - 1):
        p_b0 = (c_rings[0][j][0] * 0.70, cy_c - 2.48, cz_c + 0.12)
        p_b1 = (c_rings[0][j + 1][0] * 0.70, cy_c - 2.48, cz_c + 0.12)
        add_outward_quad(bm_glass, p_b0, p_b1, c_rings[0][j + 1], c_rings[0][j], cock_int)

    # Predatory forward-swept metallic mullions (smooth swept arches) & gold accent bow
    for st_idx in (0, 2, 4):
        ring = c_rings[st_idx]
        mat_bm = bm_gold if st_idx == 2 else bm_slate
        add_pipe_tube(mat_bm, ring[::2] + [ring[-1]], radius=0.056, segs=24, add_flanges=False)
    for k_idx in (0, 5, 12, 17):
        add_pipe_tube(bm_slate, [c_rings[i][k_idx] for i in range(len(c_rings))], radius=0.054, segs=24, add_flanges=False)

    # -----------------------------------------------------------------------
    # C. Thick Beveled Sculpted Swept-Back Gull/Arrow Wings + Wingtip Stabilizer Plates
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # Multi-station thick beveled gull-wing volume (anhedral elbow droop + sharp aft arrow sweep!)
        gull_specs = [
            {"center": (sx * 1.95, 2.20, 0.06), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (0.0, 0.0, 1.0), "chord": 6.45, "thick": 0.92},
            {"center": (sx * 3.85, 3.20, 0.42), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (sx * -0.18, 0.0, 0.98), "chord": 4.95, "thick": 0.66},
            {"center": (sx * 5.75, 4.65, 0.16), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (sx * 0.16, 0.0, 0.98), "chord": 3.55, "thick": 0.44},
            {"center": (sx * 7.55, 6.20, -0.34), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (sx * 0.24, 0.0, 0.97), "chord": 2.35, "thick": 0.28},
        ]
        add_sculpted_airfoil_wing(bm_slate, gull_specs)

        # Layered beveled upper/lower armor cowl plates + amber-gold gull-elbow trim stripes
        lib.append_beveled_box(bm_slate, (sx * 3.75, 3.15, 0.72), (1.95, 3.65, 0.18), bevel=0.05, segs=2, rot_euler=(0.0, sx * -0.18, sx * -0.52))
        lib.append_beveled_box(bm_gold, (sx * 3.88, 2.95, 0.80), (0.36, 3.55, 0.12), bevel=0.03, segs=1, rot_euler=(0.0, sx * -0.18, sx * -0.52))
        lib.append_beveled_box(bm_gold, (sx * 5.85, 4.70, 0.38), (0.28, 2.55, 0.10), bevel=0.025, segs=1, rot_euler=(0.0, sx * 0.20, sx * -0.68))
        # Recessed wing cooling louver bay
        add_louver_vent_bank(bm_mech, bm_slate, (sx * 3.10, 2.75, 0.56), (1.05, 1.55, 0.16), slat_count=5, slat_axis="Y", rot_euler=(0.0, sx * -0.16, sx * -0.45))

        # Thick Layered Wingtip Stabilizer Plates (upper swept raptor blade + lower talon blade + outer cap!)
        tip_x = sx * 7.62
        tip_y = 6.30
        tip_z = -0.36
        # Core wingtip stabilizer pod
        lib.append_beveled_box(bm_mech, (tip_x, tip_y, tip_z), (0.44, 2.75, 0.44), bevel=0.06, segs=2)
        # Upper swept beveled stabilizer plate
        upper_fin = [
            {"center": (tip_x, tip_y + 0.10, tip_z + 0.14), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 2.45, "thick": 0.24},
            {"center": (tip_x + sx * 0.24, tip_y + 0.85, tip_z + 1.05), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 1.65, "thick": 0.16},
            {"center": (tip_x + sx * 0.36, tip_y + 1.40, tip_z + 1.55), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 0.95, "thick": 0.12},
        ]
        add_sculpted_airfoil_wing(bm_slate, upper_fin)
        # Lower canted beveled talon stabilizer plate
        lower_fin = [
            {"center": (tip_x, tip_y + 0.10, tip_z - 0.14), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 2.35, "thick": 0.22},
            {"center": (tip_x + sx * 0.18, tip_y + 0.72, tip_z - 0.92), "chord_vec": (0.0, 1.0, 0.0), "up_vec": (1.0, 0.0, 0.0), "chord": 1.40, "thick": 0.14},
        ]
        add_sculpted_airfoil_wing(bm_slate, lower_fin)
        # Outer layered amber-gold stabilizer accent plate + forward sensor needle
        lib.append_beveled_box(bm_gold, (tip_x + sx * 0.22, tip_y + 0.18, tip_z), (0.14, 2.25, 0.24), bevel=0.03, segs=1)
        lib.append_cylinder(bm_mech, (tip_x, tip_y - 1.25, tip_z), (tip_x, tip_y - 2.35, tip_z), 0.085, 0.032, segs=24)

    # -----------------------------------------------------------------------
    # D. 2 Large Glowing Cyan Aft Turbine Bells inside Beveled Stern Shrouds
    # -----------------------------------------------------------------------
    engine_pts = []
    # Heavy sculpted stern thruster cowling box framing twin large exhaust bells
    lib.append_beveled_box(bm_slate, (0.0, 7.25, 0.02), (3.85, 1.65, 1.82), bevel=0.12, segs=2)
    lib.append_beveled_box(bm_gold, (0.0, 7.15, 0.94), (3.35, 1.15, 0.14), bevel=0.03, segs=1)
    for sx in (-1.0, 1.0):
        ex = sx * 1.12
        # Outer beveled octagonal thruster shroud cowling framing full glowing bell
        add_hollow_ring(bm_slate, (ex, 8.42, 0.02), (0.0, 1.0, 0.0), 0.96, 0.78, 0.90, 0.78, 1.16, segs=32)
        # Lateral thrust-vectoring armored flaps
        lib.append_beveled_box(bm_mech, (ex + sx * 0.90, 8.45, 0.02), (0.18, 0.92, 0.88), bevel=0.03, segs=1, rot_euler=(0.0, 0.0, sx * -0.10))
        ep = add_aaa_thruster_bell(
            bm_mech,
            bm_glow,
            center=(ex, 7.98, 0.02),
            radius=0.74,
            length=1.42,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=10,
            aft_vanes=6,
        )
        engine_pts.append(ep)
        # Exposed hydraulic thrust-vector conduits into engine shrouds
        add_pipe_tube(bm_mech, [(sx * 1.75, 5.20, 0.62), (sx * 1.88, 6.60, 0.56), (sx * 1.62, 7.70, 0.44)], radius=0.08, add_flanges=False)

    # -----------------------------------------------------------------------
    # E. Weapons: 2 Integrated Wing-Root Laser Cannons + Dorsal/Rear Micro-Turrets
    # -----------------------------------------------------------------------
    cannon_pts = []
    for sx in (-1.0, 1.0):
        # Armored wing-root weapon fairing pod
        lib.append_beveled_box(bm_slate, (sx * 2.38, -1.60, -0.22), (0.68, 2.25, 0.56), bevel=0.07, segs=2)
        lib.append_beveled_box(bm_gold, (sx * 2.38, -1.55, 0.06), (0.28, 1.75, 0.12), bevel=0.025, segs=1)
        tip = lib.add_laser_cannon(bm_mech, (sx * 2.38, -2.40, -0.22), length=3.45, radius=0.12, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip))

    # Sleek 3D Dorsal Micro-Turret integrated at forward root of dorsal spine
    dorsal_turret_pt = add_sculpted_turret(
        bm_slate,
        bm_mech,
        bm_hud,
        center=(0.0, 2.10, 1.38),
        scale=0.82,
        barrels=2,
        facing=(0.0, -1.0, 0.0),
        elevation_deg=7.0,
    )

    # Sleek 3D Rear Defensive Micro-Turret under aft dorsal spine tailcone
    rear_turret_pt = add_sculpted_turret(
        bm_slate,
        bm_mech,
        bm_hud,
        center=(0.0, 7.62, 1.08),
        scale=0.68,
        barrels=2,
        facing=(0.0, 1.0, 0.0),
        elevation_deg=5.0,
    )

    # Finalize Mesh Objects
    lib.make_mesh_object("RC_HullSlate", bm_slate, mat=mat_slate, parent=root, uv_scale=0.15, smooth_deg=34.0)
    lib.make_mesh_object("RC_MechGraphite", bm_mech, mat=mat_mech, parent=root, uv_scale=0.22, smooth_deg=36.0)
    lib.make_mesh_object("RC_TrimAmberGold", bm_gold, mat=mat_gold, parent=root, uv_scale=0.20, smooth_deg=32.0)
    lib.make_mesh_object("RC_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=42.0)
    lib.make_mesh_object("RC_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.25, smooth_deg=40.0)
    lib.make_mesh_object("RC_CockpitEmissive", bm_hud, mat=mat_hud, parent=root, uv_scale=0.25, smooth_deg=36.0)

    # Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        parent_root=root,
        mat_hull=mat_slate,
        mat_mech=mat_mech,
        nose_pt=(0.0, -4.55, -0.74),
        left_pt=(2.85, 2.55, -0.82),
        right_pt=(-2.85, 2.55, -0.82),
        ground_z=-2.35,
        pad_scale=1.22,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 4: ebon_hawk -- KOTOR Dynamic-Class Freighter "Ebon Hawk"
# ===========================================================================

def _oct_saucer_ring(cx, cy, z, rx, ry, segs=32, flat_aft=0.92, flat_fwd=0.84):
    """Build a beveled octagonal-saucer horizontal contour ring in XY at height z."""
    pts = []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Octagonal superellipse shaping (distinct KOTOR Ebon Hawk faceted saucer outline!)
        sx = math.copysign(abs(ca) ** 0.72, ca)
        sy = math.copysign(abs(sa) ** 0.74, sa)
        if sy > 0.0:
            sy *= flat_aft
        else:
            sy *= flat_fwd
        pts.append((cx + sx * rx, cy + sy * ry, z))
    return pts


def build_ebon_hawk(out_glb, meta_json):
    """
    Build the KOTOR Dynamic-Class Freighter "Ebon Hawk" (~24m extent):
      - Wide beveled octagonal-saucer rear hull in weathered Old-Republic cream-grey,
        crimson-red & charcoal gunmetal 2K PBR with layered maintenance hatches,
        recessed piping bays, circular vent grilles, lateral docking airlocks &
        boarding ramp recess.
      - Distinct twin forward armored mandibles framing a central stepped bridge
        cockpit module with wrap-around beveled EXT_CanopyGlass + pilot/co-pilot interior.
      - 2 heavy sculpted side-mounted cheek/mandible laser cannons mounted cleanly
        OUTBOARD on the twin cheeks (NEVER shooting out of the cockpit windshield!).
      - Real 3D central dorsal turret cupola with twin barrels + rear stern turret.
      - Twin wide recessed glowing cyan-blue rear sublight engine bays (4 paired
        turbine bells across the stern), articulated 2-phase LandingGear.
    """
    lib.clear_scene()
    root = lib.make_empty("EbonHawk_Root")

    # 2K Packed PBR Materials
    mat_cream = lib.make_pbr_hull_material(
        "EH_CreamGreyHull",
        base_rgb=(0.74, 0.72, 0.67),
        accent_rgb=(0.56, 0.53, 0.49),
        metallic=0.20,
        roughness=0.50,
        weather=0.52,
        panel_scale=9,
        style="military",
        size=2048,
        seed=401,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "EH_CrimsonRedArmor",
        base_rgb=(0.55, 0.14, 0.13),
        accent_rgb=(0.35, 0.09, 0.09),
        metallic=0.24,
        roughness=0.46,
        weather=0.54,
        panel_scale=8,
        style="military",
        size=2048,
        seed=409,
    )
    mat_mech = lib.make_pbr_hull_material(
        "EH_CharcoalGunmetal",
        base_rgb=(0.20, 0.21, 0.24),
        metallic=0.76,
        roughness=0.40,
        weather=0.48,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=419,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.14), alpha=0.40)
    mat_glow = lib.make_emissive_material("EH_EngineCyanBlue", rgb=(0.24, 0.84, 1.0), strength=5.4)
    mat_hud = lib.make_emissive_material("EH_BridgeHolo", rgb=(0.32, 0.88, 1.0), strength=3.6)

    bm_cream = bmesh.new()
    bm_crimson = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_hud = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Wide Beveled Octagonal-Saucer Main / Rear Hull (X = +-11.2, Y = -5.0..+11.2)
    # -----------------------------------------------------------------------
    cy_saucer = 2.65
    saucer_layers = [
        (-1.48, 6.20, 5.20),
        (-1.24, 9.20, 7.60),
        (-0.74, 10.95, 8.85),
        (-0.34, 11.22, 9.05),
        (0.36, 11.22, 9.05),
        (0.76, 10.95, 8.85),
        (1.36, 8.80, 7.25),
        (1.78, 5.60, 4.85),
        (1.94, 3.65, 3.25),
    ]
    saucer_rings = [_oct_saucer_ring(0.0, cy_saucer, z, rx, ry, segs=32) for z, rx, ry in saucer_layers]
    lib.add_loft(bm_cream, saucer_rings, cap_start=True, cap_end=True)

    # Dark gunmetal horizontal equatorial trench band around saucer rim
    rim_rings = [
        _oct_saucer_ring(0.0, cy_saucer, -0.30, 11.28, 9.10, segs=32),
        _oct_saucer_ring(0.0, cy_saucer, 0.30, 11.28, 9.10, segs=32),
    ]
    lib.add_loft(bm_mech, rim_rings, cap_start=False, cap_end=False)

    # Crimson-Red iconic KOTOR beveled dorsal & flank armor stripes + maintenance hatches
    for sx in (-1.0, 1.0):
        # Sweeping crimson flank wedges on upper saucer
        lib.append_beveled_box(bm_crimson, (sx * 5.95, 2.25, 1.38), (3.45, 5.80, 0.28), bevel=0.07, segs=2, rot_euler=(0.0, sx * 0.14, sx * -0.14))
        lib.append_beveled_box(bm_crimson, (sx * 8.45, 2.65, 0.96), (2.25, 4.40, 0.28), bevel=0.06, segs=2, rot_euler=(0.0, sx * 0.24, 0.0))
        lib.append_beveled_box(bm_crimson, (sx * 4.80, 7.65, 1.18), (3.65, 2.45, 0.28), bevel=0.06, segs=2, rot_euler=(-0.14, sx * 0.08, sx * 0.18))
        # Layered cream-grey maintenance access hatches on dorsal saucer
        lib.append_beveled_box(bm_cream, (sx * 4.25, -1.65, 1.56), (2.35, 2.15, 0.24), bevel=0.05, segs=2, rot_euler=(0.08, sx * 0.10, 0.0))
        lib.append_beveled_box(bm_cream, (sx * 7.55, -0.85, 1.12), (2.05, 2.20, 0.22), bevel=0.05, segs=2, rot_euler=(0.06, sx * 0.20, sx * 0.22))
        # Ventral crimson belly armor panels
        lib.append_beveled_box(bm_crimson, (sx * 5.60, 2.80, -1.32), (3.40, 5.40, 0.24), bevel=0.06, segs=2, rot_euler=(0.0, sx * -0.12, 0.0))

        # Flanking Circular Corellian/Old-Republic Lateral Docking Airlocks (Port & Starboard X = +-11.25)
        add_circular_docking_port(bm_cream, bm_mech, bm_hud, (sx * 11.15, 2.65, 0.02), (sx, 0.0, 0.0), radius=1.24, depth=0.58)
        lib.append_beveled_box(bm_crimson, (sx * 10.55, 2.65, 0.96), (1.35, 2.65, 0.26), bevel=0.05, segs=2)

    # Iconic 6 Circular Dorsal Radiator Vent Ports across rear saucer deck (classic Ebon Hawk!)
    for sx in (-1.0, 1.0):
        add_dorsal_vent_port(bm_cream, bm_mech, (sx * 2.45, 6.20, 1.54), radius=0.76, height=0.22)
        add_dorsal_vent_port(bm_cream, bm_mech, (sx * 4.55, 6.00, 1.38), radius=0.74, height=0.22)
        add_dorsal_vent_port(bm_cream, bm_mech, (sx * 6.55, 5.45, 1.16), radius=0.68, height=0.22)

    # Recessed Dorsal Piping Bays & Heat-Exchanger Vent Grilles
    for sx in (-1.0, 1.0):
        add_louver_vent_bank(bm_mech, bm_crimson, (sx * 3.15, 3.05, 1.74), (1.75, 2.45, 0.22), slat_count=5, slat_axis="Y", rot_euler=(0.0, sx * 0.12, 0.0))
        add_pipe_tube(bm_mech, [(sx * 1.95, 4.40, 1.72), (sx * 2.55, 7.60, 1.38), (sx * 3.65, 9.65, 0.96)], radius=0.12, add_flanges=False)
        add_pipe_tube(bm_mech, [(sx * 6.80, 0.60, 1.24), (sx * 7.65, 3.20, 1.14), (sx * 6.75, 7.55, 0.92)], radius=0.11, add_flanges=False)

    # Ventral Starboard-Forward Boarding Ramp Recess (classic KOTOR disembark ramp bay!)
    lib.append_beveled_box(bm_mech, (-3.65, -2.55, -1.40), (2.45, 3.65, 0.36), bevel=0.05, segs=2, rot_euler=(0.0, 0.0, 0.22))
    lib.append_beveled_box(bm_cream, (-3.65, -2.55, -1.52), (2.05, 3.15, 0.14), bevel=0.03, segs=1, rot_euler=(0.0, 0.0, 0.22))
    for k in range(5):
        lib.append_beveled_box(bm_mech, (-3.65 + (k - 2) * 0.12, -3.55 + k * 0.52, -1.58), (1.82, 0.14, 0.08), bevel=0.015, segs=1, rot_euler=(0.0, 0.0, 0.22))

    # -----------------------------------------------------------------------
    # B. Distinct Twin Forward Armored Mandibles (flanking central bridge)
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # Thick sculpted beveled mandible fork projecting out to Y = -11.95
        mand_stations = [
            (-11.95, sx * 3.55, -0.06, 0.92, 0.52, 0.62),
            (-10.40, sx * 3.85, -0.04, 1.24, 0.66, 0.62),
            (-8.00, sx * 4.35, 0.00, 1.65, 0.82, 0.62),
            (-5.40, sx * 4.95, 0.04, 2.08, 0.96, 0.64),
            (-2.80, sx * 5.65, 0.08, 2.48, 1.08, 0.66),
        ]
        lib.add_loft(
            bm_cream,
            [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=0.64) for y, cx, cz, rx, rz, se in mand_stations],
            cap_start=True,
            cap_end=True,
        )
        # Signature crimson-red armored top stripe panels running down each mandible
        lib.append_beveled_box(bm_crimson, (sx * 4.25, -7.85, 0.72), (1.65, 6.35, 0.26), bevel=0.06, segs=2, rot_euler=(0.06, sx * 0.06, sx * 0.19))
        lib.append_beveled_box(bm_cream, (sx * 4.95, -4.60, 0.92), (2.20, 3.10, 0.26), bevel=0.06, segs=2, rot_euler=(0.06, sx * 0.10, sx * 0.18))
        # Blunt chamfered mandible prow tips with forward floodlight/sensor recess
        lib.append_beveled_box(bm_mech, (sx * 3.55, -11.98, -0.06), (1.38, 0.36, 0.68), bevel=0.05, segs=2)
        lib.append_beveled_box(bm_hud, (sx * 3.55, -12.16, -0.06), (0.64, 0.06, 0.18), bevel=0.015, segs=1)
        # Inner mandible cleft recessed piping runs & vents (facing the central bridge gap!)
        add_pipe_tube(bm_mech, [(sx * 2.75, -10.80, -0.02), (sx * 2.95, -7.60, 0.02), (sx * 3.25, -4.20, 0.08)], radius=0.11, add_flanges=False)
        add_louver_vent_bank(bm_mech, bm_cream, (sx * 4.10, -8.80, -0.68), (1.25, 2.25, 0.18), slat_count=5, slat_axis="Y", rot_euler=(0.0, 0.0, sx * 0.19))

    # -----------------------------------------------------------------------
    # C. Central Stepped Bridge Cockpit Module + Wrap-Around EXT_CanopyGlass + Crew Interior
    # -----------------------------------------------------------------------
    cy_b = -6.10
    cz_b = 0.28
    # Lower armored stepped bridge prow hull underneath glass floor (does NOT protrude into glass!)
    bridge_base_stations = [
        (-9.15, 0.0, -0.22, 1.38, 0.44, 0.65),
        (-7.90, 0.0, -0.24, 1.98, 0.56, 0.65),
        (-5.80, 0.0, -0.22, 2.38, 0.68, 0.66),
        (-3.60, 0.0, -0.14, 2.68, 0.80, 0.66),
    ]
    lib.add_loft(
        bm_cream,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=0.66) for y, cx, cz, rx, rz, se in bridge_base_stations],
        cap_start=True,
        cap_end=True,
    )
    lib.append_beveled_box(bm_crimson, (0.0, -8.25, 0.24), (2.45, 1.65, 0.20), bevel=0.05, segs=2, rot_euler=(0.14, 0.0, 0.0))

    # Recessed dark bridge interior deck, rear doorway bulkhead, twin seats & wrap-around consoles
    lib.append_beveled_box(bm_mech, (0.0, cy_b + 0.15, cz_b - 0.04), (3.45, 3.60, 0.24), bevel=0.04, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_b + 2.05, cz_b + 0.78), (3.65, 0.36, 1.56), bevel=0.05, segs=1)
    lib.append_beveled_box(bm_mech, (0.0, cy_b - 1.35, cz_b + 0.28), (2.85, 0.82, 0.56), bevel=0.04, segs=1, rot_euler=(0.30, 0.0, 0.0))
    lib.append_beveled_box(bm_hud, (0.0, cy_b - 1.08, cz_b + 0.48), (2.25, 0.08, 0.22), bevel=0.015, segs=1, rot_euler=(0.42, 0.0, 0.0))
    # Pilot & Co-Pilot bridge chairs + central navigation pedestal inside EXT_CanopyGlass
    add_cockpit_crew_station(bm_mech, bm_hud, (-0.78, cy_b + 0.22, cz_b + 0.08), scale=1.05, with_pilot=True)
    add_cockpit_crew_station(bm_mech, bm_hud, (0.78, cy_b + 0.22, cz_b + 0.08), scale=1.05, with_pilot=True)
    lib.append_beveled_box(bm_mech, (0.0, cy_b + 0.48, cz_b + 0.32), (0.48, 0.96, 0.52), bevel=0.04, segs=1)
    lib.append_beveled_box(bm_hud, (0.0, cy_b + 0.48, cz_b + 0.60), (0.34, 0.56, 0.06), bevel=0.01, segs=1)

    # Wrap-Around 5-Pane Beveled EXT_CanopyGlass Bridge Windows
    bridge_int = Vector((0.0, cy_b + 0.20, cz_b + 0.40))
    b_bot = [
        (-2.12, cy_b + 1.45, cz_b + 0.32),
        (-2.02, cy_b - 0.55, cz_b + 0.28),
        (-1.45, cy_b - 1.88, cz_b + 0.22),
        (0.00, cy_b - 2.26, cz_b + 0.18),
        (1.45, cy_b - 1.88, cz_b + 0.22),
        (2.02, cy_b - 0.55, cz_b + 0.28),
        (2.12, cy_b + 1.45, cz_b + 0.32),
    ]
    b_top = [
        (-1.72, cy_b + 1.55, cz_b + 1.42),
        (-1.58, cy_b - 0.20, cz_b + 1.38),
        (-1.08, cy_b - 1.24, cz_b + 1.28),
        (0.00, cy_b - 1.52, cz_b + 1.24),
        (1.08, cy_b - 1.24, cz_b + 1.28),
        (1.58, cy_b - 0.20, cz_b + 1.38),
        (1.72, cy_b + 1.55, cz_b + 1.42),
    ]
    for i in range(len(b_bot) - 1):
        add_outward_quad(bm_glass, b_bot[i], b_bot[i + 1], b_top[i + 1], b_top[i], bridge_int)

    # Heavy beveled metallic bridge window mullions, sill & stepped armored bridge roof hood
    for i in range(len(b_bot)):
        lib.append_cylinder(bm_mech, b_bot[i], b_top[i], 0.095, 0.088, segs=24, bevel=0.018)
    for i in range(len(b_bot) - 1):
        lib.append_cylinder(bm_mech, b_bot[i], b_bot[i + 1], 0.105, 0.105, segs=24)
        lib.append_cylinder(bm_cream, b_top[i], b_top[i + 1], 0.115, 0.115, segs=24)

    # Stepped armored bridge roof hood blending cleanly back into central saucer
    roof_stations = [
        (cy_b - 1.42, 0.0, cz_b + 1.38, 1.18, 0.18, 0.65),
        (cy_b - 0.10, 0.0, cz_b + 1.50, 1.72, 0.24, 0.65),
        (cy_b + 1.65, 0.0, cz_b + 1.56, 2.08, 0.28, 0.66),
        (cy_b + 3.60, 0.0, cz_b + 1.58, 2.55, 0.30, 0.68),
    ]
    lib.add_loft(
        bm_cream,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=se, flat_bottom=0.75) for y, cx, cz, rx, rz, se in roof_stations],
        cap_start=True,
        cap_end=True,
    )
    lib.append_beveled_box(bm_crimson, (0.0, cy_b + 0.65, cz_b + 1.76), (2.25, 2.65, 0.18), bevel=0.045, segs=2)

    # -----------------------------------------------------------------------
    # D. Twin Wide Recessed Glowing Cyan-Blue Rear Sublight Engine Bays (4 Paired Bells)
    # -----------------------------------------------------------------------
    engine_pts = []
    # Central aft spine divider between Port and Starboard wide sublight engine bays
    lib.append_beveled_box(bm_cream, (0.0, 10.65, 0.06), (2.25, 2.25, 1.88), bevel=0.10, segs=2)
    lib.append_beveled_box(bm_crimson, (0.0, 10.55, 1.04), (1.85, 1.85, 0.22), bevel=0.05, segs=2)

    for sx in (-1.0, 1.0):
        # Upper and lower beveled overhanging engine-bay shroud cowls
        lib.append_beveled_box(bm_cream, (sx * 4.25, 10.85, 0.98), (5.65, 2.15, 0.34), bevel=0.08, segs=2, rot_euler=(-0.05, 0.0, sx * -0.12))
        lib.append_beveled_box(bm_cream, (sx * 4.25, 10.85, -0.98), (5.65, 2.15, 0.34), bevel=0.08, segs=2, rot_euler=(0.05, 0.0, sx * -0.12))
        lib.append_beveled_box(bm_mech, (sx * 6.95, 10.45, 0.0), (0.48, 2.05, 1.98), bevel=0.06, segs=2, rot_euler=(0.0, 0.0, sx * -0.12))
        # Dark recessed engine bay backwall
        lib.append_beveled_box(bm_mech, (sx * 4.10, 10.45, 0.0), (5.10, 0.62, 1.66), bevel=0.06, segs=1, rot_euler=(0.0, 0.0, sx * -0.12))
        # Continuous glowing KOTOR sublight plasma bridge strip cleanly proud of backwall linking twin bells
        lib.append_beveled_box(bm_glow, (sx * 3.95, 11.10, 0.0), (2.75, 0.16, 0.74), bevel=0.04, segs=1, rot_euler=(0.0, 0.0, sx * -0.12))

        # 2 Paired Large Glowing Cyan-Blue Turbine Bells per bay (4 total across stern!)
        for bx, by in ((2.65, 10.68), (5.25, 10.34)):
            ep = add_aaa_thruster_bell(
                bm_mech,
                bm_glow,
                center=(sx * bx, by, 0.0),
                radius=0.76,
                length=1.32,
                dir_vec=(0.0, 1.0, 0.0),
                vane_count=6,
                aft_vanes=4,
            )
            engine_pts.append(ep)

    # -----------------------------------------------------------------------
    # E. Weapons: 2 Heavy Outboard Cheek/Mandible Laser Cannons + Dorsal Cupola + Rear Turret
    # -----------------------------------------------------------------------
    cannon_pts = []
    for sx in (-1.0, 1.0):
        # Cleanly mounted OUTBOARD on the twin mandible cheeks (|X| = 5.95, nowhere near cockpit!)
        cx_gun = sx * 5.95
        lib.append_beveled_box(bm_cream, (cx_gun - sx * 0.24, -5.60, 0.06), (0.96, 2.25, 0.84), bevel=0.08, segs=2)
        lib.append_beveled_box(bm_crimson, (cx_gun - sx * 0.15, -5.55, 0.48), (0.82, 1.65, 0.22), bevel=0.04, segs=1)
        lib.append_cylinder(bm_mech, (cx_gun, -5.85, 0.06), (cx_gun, -6.55, 0.06), 0.34, 0.28, segs=24, bevel=0.03)
        tip = lib.add_laser_cannon(bm_mech, (cx_gun, -6.30, 0.06), length=4.15, radius=0.145, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tuple(tip))

    # Real 3D Iconic Central Dorsal Turret Cupola with Twin Barrels
    # Elevated circular beveled gunwell turret deck ring
    add_hollow_ring(bm_crimson, (0.0, 1.85, 2.02), (0.0, 0.0, 1.0), 2.15, 1.48, 1.98, 1.48, 0.26, segs=32)
    dorsal_turret_pt = add_sculpted_turret(
        bm_cream,
        bm_mech,
        bm_hud,
        center=(0.0, 1.85, 2.08),
        scale=1.35,
        barrels=2,
        facing=(0.0, -1.0, 0.0),
        elevation_deg=8.0,
    )

    # Real 3D Rear Stern Defensive Turret overlooking sublight engine bays
    rear_turret_pt = add_sculpted_turret(
        bm_cream,
        bm_mech,
        bm_hud,
        center=(0.0, 9.65, 1.24),
        scale=0.92,
        barrels=2,
        facing=(0.0, 1.0, 0.0),
        elevation_deg=6.0,
    )

    # Finalize Mesh Objects
    lib.make_mesh_object("EH_HullCreamGrey", bm_cream, mat=mat_cream, parent=root, uv_scale=0.12, smooth_deg=34.0)
    lib.make_mesh_object("EH_ArmorCrimson", bm_crimson, mat=mat_crimson, parent=root, uv_scale=0.14, smooth_deg=32.0)
    lib.make_mesh_object("EH_MechCharcoal", bm_mech, mat=mat_mech, parent=root, uv_scale=0.20, smooth_deg=36.0)
    lib.make_mesh_object("EH_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.25, smooth_deg=42.0)
    lib.make_mesh_object("EH_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.25, smooth_deg=40.0)
    lib.make_mesh_object("EH_BridgeEmissive", bm_hud, mat=mat_hud, parent=root, uv_scale=0.25, smooth_deg=36.0)

    # Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        parent_root=root,
        mat_hull=mat_cream,
        mat_mech=mat_mech,
        nose_pt=(0.0, -5.85, -1.20),
        left_pt=(5.85, 4.85, -1.35),
        right_pt=(-5.85, 4.85, -1.35),
        ground_z=-3.35,
        pad_scale=1.72,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

SHIP_BUILDERS = [
    ("punishing_one", "assets/og/punishing_one.glb", "punishing_one.json", build_punishing_one),
    ("mist_hunter", "assets/og/mist_hunter.glb", "mist_hunter.json", build_mist_hunter),
    ("ravenclaw", "assets/fotg/ravenclaw.glb", "ravenclaw.json", build_ravenclaw),
    ("ebon_hawk", "assets/og/ebon_hawk.glb", "ebon_hawk.json", build_ebon_hawk),
]


def parse_args(argv):
    if "--" in argv:
        user_args = argv[argv.index("--") + 1:]
    else:
        user_args = []
    parser = argparse.ArgumentParser(description="Rebuild Wave 1 Scum & Legends Hero Freighters (AAA 2K PBR).")
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default="tools/_rebuild_meta",
        help="Output directory for ShipCatalog normalized metadata JSON files.",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Optional comma-separated ship IDs to build (default: all 4).",
    )
    return parser.parse_args(user_args)


def main():
    args = parse_args(sys.argv)
    repo_root = os.path.abspath(args.repo_root)
    if os.path.isabs(args.meta_dir):
        meta_dir = args.meta_dir
    else:
        meta_dir = os.path.join(repo_root, args.meta_dir)
    os.makedirs(meta_dir, exist_ok=True)

    only_set = {s.strip().lower() for s in args.only.split(",") if s.strip()} if args.only else None

    results = {}
    for ship_id, rel_glb, meta_name, builder_fn in SHIP_BUILDERS:
        if only_set and ship_id not in only_set:
            continue
        out_glb = os.path.join(repo_root, rel_glb.replace("/", os.sep))
        meta_json = os.path.join(meta_dir, meta_name)
        print(f"=== Building AAA Ship: {ship_id} -> {out_glb} ===")
        meta = builder_fn(out_glb, meta_json)
        results[ship_id] = meta

    print("=== Wave 1 Scum & Legends Build Summary ===")
    for sid, m in results.items():
        print(
            f"  {sid}: tris={m['triangles']} raw_max_d={m['raw_max_d']}m "
            f"engines={len(m['engines3d'])} cannons={len(m['cannons'])} "
            f"size={m['glb_bytes'] // 1024}KB"
        )


if __name__ == "__main__":
    main()
