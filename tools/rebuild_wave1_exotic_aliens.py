#!/usr/bin/env python3
"""
Wave 1 Exotic Alien & Organic Bio-Starships AAA Builder for Omega Squadrons.
Requires Blender 5.3+ and starfighter_aaa_lib.py in the same directory.
Strictly 7-bit ASCII only.

Builds and exports 4 film-reference AAA Tier-D Exotic Alien & Organic Bio-Starships
with 20,000-32,000 tris each, >=24 seg rounded geometry, visible alien cockpit
interiors under EXT_CanopyGlass, and packed 2K PBR textures (size=2048):
  1. nantex            -> assets/fotg/nantex.glb            (nantex.json)
  2. umbaran_fighter   -> assets/og/umbaran_fighter.glb     (umbaran_fighter.json)
  3. vong_coralskipper -> assets/og/vong_coralskipper.glb   (vong_coralskipper.json)
  4. vong_gunship      -> assets/og/vong_gunship.glb        (vong_gunship.json)

Coordinate Convention (Blender world space):
  -Y = Nose (Forward), +Y = Stern (Aft), +Z = Up, -Z = Down,
  +X = Port (Pilot Left), -X = Starboard (Pilot Right).
"""

import argparse
import math
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import bmesh
from mathutils import Euler, Matrix, Vector

import starfighter_aaa_lib as lib


# ===========================================================================
# 1. Shared Exotic Alien & Organic Bio-Sculpting Helpers
# ===========================================================================

def _org_noise3(x, y, z, seed=0):
    """Deterministic smooth 3-octave organic crag/coral displacement in [-1, 1]."""
    s = float(seed) * 1.37
    v1 = (
        math.sin(x * 2.13 + y * 1.47 + z * 1.91 + s)
        * math.cos(y * 2.31 - z * 1.63 + s * 0.71)
    )
    v2 = (
        math.sin(x * 4.71 - z * 3.89 + y * 2.97 + s * 1.93)
        * math.cos(x * 3.17 + y * 4.43 - s * 1.13)
    )
    v3 = math.sin(x * 9.31 + y * 8.17 - z * 7.63 + s * 2.71)
    return v1 * 0.52 + v2 * 0.32 + v3 * 0.16


def _bezier3(p0, p1, p2, p3, t):
    """Evaluate a cubic Bezier curve at parameter t in [0, 1]."""
    u = 1.0 - t
    return (
        p0 * (u * u * u)
        + p1 * (3.0 * u * u * t)
        + p2 * (3.0 * u * t * t)
        + p3 * (t * t * t)
    )


def _finalize_optional_mesh(name, bm, mat, parent, uv_scale=0.18, smooth_deg=38.0):
    """Safely finalize a bmesh into a scene object if non-empty."""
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
    )


def append_torus_ring(
    bm,
    center,
    major_r,
    minor_r,
    major_segs=36,
    minor_segs=14,
    axis="Z",
    rot_euler=(0.0, 0.0, 0.0),
    start_deg=0.0,
    end_deg=360.0,
    mat_idx=0,
):
    """Append a high-segment closed torus ring or capped circular arc."""
    span = end_deg - start_deg
    is_closed = abs(span) >= 359.9
    m_segs = max(24, major_segs)
    n_segs = max(10, minor_segs)
    steps = m_segs if is_closed else (m_segs + 1)

    if axis == "X":
        axis_m = Euler((0.0, math.pi * 0.5, 0.0), "XYZ").to_matrix().to_4x4()
    elif axis == "Y":
        axis_m = Euler((math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    else:
        axis_m = Matrix.Identity(4)

    xform = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ axis_m
    )

    vrings = []
    for i in range(steps):
        u = math.radians(start_deg + span * (float(i) / float(m_segs)))
        cu = math.cos(u)
        su = math.sin(u)
        ring = []
        for j in range(n_segs):
            v = (2.0 * math.pi * j) / float(n_segs)
            cv = math.cos(v)
            sv = math.sin(v)
            rr = major_r + minor_r * cv
            pt = xform @ Vector((rr * cu, rr * su, minor_r * sv))
            ring.append(bm.verts.new(pt))
        vrings.append(ring)

    ring_pairs = m_segs if is_closed else (steps - 1)
    for i in range(ring_pairs):
        r0 = vrings[i]
        r1 = vrings[(i + 1) % steps]
        for j in range(n_segs):
            jn = (j + 1) % n_segs
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
            except ValueError:
                pass

    if not is_closed and len(vrings) >= 2:
        try:
            f0 = bm.faces.new(tuple(reversed(vrings[0])))
            f0.material_index = mat_idx
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(tuple(vrings[-1]))
            f1.material_index = mat_idx
        except ValueError:
            pass


def append_swept_tube(
    bm,
    points,
    radii_xz,
    segs=28,
    profile_fn=None,
    side_sign=1.0,
    cap_start=True,
    cap_end=True,
    closed=False,
    mat_idx=0,
):
    """
    Sweep a smooth or custom-profiled cross-section along a 3D spine curve.
    Uses a horizon-stabilized frame so curved pods and horns never twist.
    When side_sign == -1.0, mirrors local horizontal axis cleanly across X=0.
    When closed == True, connects the last station seamlessly back to the first.
    """
    n_pts = len(points)
    if n_pts < 2:
        return
    segs = max(24, segs)
    pvecs = [Vector(p) for p in points]

    rings = []
    prev_up = Vector((0.0, 0.0, 1.0))
    for i in range(n_pts):
        t_param = float(i) / float(max(1, n_pts - 1))
        if closed:
            tang = pvecs[(i + 1) % n_pts] - pvecs[(i - 1) % n_pts]
        elif i == 0:
            tang = pvecs[1] - pvecs[0]
        elif i == n_pts - 1:
            tang = pvecs[-1] - pvecs[-2]
        else:
            tang = pvecs[i + 1] - pvecs[i - 1]
        if tang.length < 1e-6:
            tang = Vector((0.0, -1.0, 0.0))
        else:
            tang.normalize()

        up_hint = Vector((0.0, 0.0, 1.0))
        if abs(tang.dot(up_hint)) > 0.94:
            up_hint = prev_up
            if abs(tang.dot(up_hint)) > 0.94:
                up_hint = Vector((0.0, 1.0, 0.0))

        right_port = up_hint.cross(tang)
        if right_port.length < 1e-6:
            right_port = Vector((1.0, 0.0, 0.0))
        else:
            right_port.normalize()
        up_vec = tang.cross(right_port).normalized()
        prev_up = up_vec

        r_out = right_port * float(side_sign)
        rx, rz = radii_xz[i]
        rx = max(0.008, float(rx))
        rz = max(0.008, float(rz))

        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            if profile_fn is not None:
                lx, lz = profile_fn(ang, t_param, pvecs[i])
            else:
                lx, lz = math.cos(ang), math.sin(ang)
            pt = pvecs[i] + r_out * (lx * rx) + up_vec * (lz * rz)
            ring.append((pt.x, pt.y, pt.z))
        if side_sign < 0.0:
            ring.reverse()
        rings.append(ring)

    if closed:
        vrings = [[bm.verts.new(Vector(p)) for p in r] for r in rings]
        for i in range(n_pts):
            r0 = vrings[i]
            r1 = vrings[(i + 1) % n_pts]
            for j in range(segs):
                jn = (j + 1) % segs
                try:
                    f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                    f.material_index = mat_idx
                except ValueError:
                    pass
    else:
        lib.add_loft(bm, rings, cap_start=cap_start, cap_end=cap_end, mat_idx=mat_idx)


def append_closed_canopy_dome(
    bm_glass,
    center,
    rx,
    ry,
    rz,
    stations=20,
    segs=32,
    shape="teardrop",
    z_floor_frac=-0.16,
    mat_idx=0,
):
    """
    Build a watertight closed curved glass dome whose bottom tucks into the hull coaming.
    Watertight manifold topology guarantees 100% outward normals after recalc_face_normals.
    """
    cx, cy, cz = center
    segs = max(24, segs)
    rings = []

    for i in range(stations):
        u = -0.97 + (1.94 * i) / float(stations - 1)
        t = 0.5 * (u + 1.0)
        if shape == "teardrop":
            # Fuller forward-mid, gracefully tapering toward stern
            env = math.sqrt(max(0.0004, 1.0 - u * u))
            taper = 1.06 - 0.34 * t
            srx = max(0.025, env * taper)
            srz = max(0.025, env * (1.08 - 0.30 * t))
            z_lift = 0.08 * math.sin(t * math.pi) - 0.06 * t
        elif shape == "ovoid_sphere":
            # Iconic Umbaran smooth spherical-ovoid holo-bubble
            env = math.sqrt(max(0.0004, 1.0 - u * u))
            srx = max(0.025, env * (1.02 - 0.10 * t))
            srz = max(0.025, env * (1.04 - 0.08 * t))
            z_lift = 0.04 * math.sin(t * math.pi)
        else:
            # Organic Yuuzhan Vong cogni-hood dome with subtle vaulted brow ridge
            env = math.sqrt(max(0.0004, 1.0 - u * u))
            srx = max(0.025, env * (1.05 - 0.22 * t))
            srz = max(0.025, env * (1.02 - 0.16 * t))
            z_lift = 0.07 * math.sin(t * math.pi) - 0.04 * (t * t)

        py = cy + u * ry
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            lx = ca * rx * srx
            if sa >= 0.0:
                if shape == "cogni_hood":
                    arch = (sa ** 0.88) * (1.0 + 0.05 * math.cos(ang * 3.0))
                else:
                    arch = sa
                lz = cz + z_lift * rz + arch * rz * srz
            else:
                # Smoothly tuck bottom below hull coaming for watertight manifold cap
                lz = cz + z_floor_frac * rz + sa * (0.14 * rz * srz)
            ring.append((cx + lx, py, lz))
        rings.append(ring)

    lib.add_loft(bm_glass, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)


def append_airfoil_vane(
    bm,
    root_le,
    root_te,
    tip_le,
    tip_te,
    root_thick,
    tip_thick,
    span_segs=14,
    chord_segs=24,
    normal_axis=(0.0, 0.0, 1.0),
    curve_fn=None,
    scallop_te_fn=None,
    mat_idx=0,
):
    """
    Build a smooth curved beveled aerodynamic airfoil fin/vane/winglet via multi-station loft.
    normal_axis defines the thickness direction (e.g. (0,0,1) for horizontal wing, (1,0,0) for vertical fin).
    """
    r_le = Vector(root_le)
    r_te = Vector(root_te)
    t_le = Vector(tip_le)
    t_te = Vector(tip_te)
    n_ax = Vector(normal_axis).normalized()
    chord_segs = max(24, chord_segs)

    rings = []
    for i in range(span_segs + 1):
        s = float(i) / float(span_segs)
        le = r_le.lerp(t_le, s)
        te = r_te.lerp(t_te, s)
        if curve_fn is not None:
            off_le, off_te = curve_fn(s)
            le = le + Vector(off_le)
            te = te + Vector(off_te)
        if scallop_te_fn is not None:
            chord_vec = te - le
            te = le + chord_vec * max(0.18, float(scallop_te_fn(s)))

        thick = root_thick * (1.0 - s) + tip_thick * s
        # Slightly round off extreme tip thickness cleanly
        if i == span_segs:
            thick = max(0.014, thick * 0.48)
        chord_vec = te - le
        ring = []
        for k in range(chord_segs):
            ang = (2.0 * math.pi * k) / float(chord_segs)
            # u_c goes 0 at LE -> 1 at TE -> 0 at LE
            u_c = 0.5 * (1.0 - math.cos(ang))
            # NACA-like rounded LE and smoothly chamfered TE
            half_t = math.sin(ang) * thick * (0.52 + 0.48 * math.sqrt(max(0.01, 1.0 - 0.72 * u_c)))
            # Keep TE thickness nonzero for crisp beveled edge
            if u_c > 0.85:
                sign_s = 1.0 if math.sin(ang) >= 0.0 else -1.0
                min_edge = thick * 0.14 * (1.0 - 0.4 * (u_c - 0.85) / 0.15)
                if abs(half_t) < min_edge:
                    half_t = sign_s * min_edge
            pt = le + chord_vec * u_c + n_ax * half_t
            ring.append((pt.x, pt.y, pt.z))
        rings.append(ring)

    lib.add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)


def append_organic_coral_fin(
    bm_coral,
    bm_bone,
    root_le,
    root_te,
    tip_le,
    tip_te,
    root_thick,
    tip_thick,
    span_segs=18,
    chord_segs=24,
    rib_count=5,
    side_sign=1.0,
    droop_z=0.0,
    sweep_curve=0.0,
    disp_amp=0.045,
    seed=1,
):
    """
    Build a 100% organic Yuuzhan Vong ribbed coral fin with scalloped trailing notches,
    pitted coral webbing, craggy displacement, and calcified bony coral spars.
    """
    r_le = Vector(root_le)
    r_te = Vector(root_te)
    t_le = Vector(tip_le)
    t_te = Vector(tip_te)
    chord_segs = max(24, chord_segs)

    rings = []
    rib_stations = [0.16 + (0.76 * r) / max(1, rib_count - 1) for r in range(rib_count)]

    for i in range(span_segs + 1):
        s = float(i) / float(span_segs)
        le = r_le.lerp(t_le, s)
        te = r_te.lerp(t_te, s)

        # Organic curved arch & swept claw tip
        dz = droop_z * (s * s) + 0.18 * abs(droop_z + 0.35) * math.sin(s * math.pi)
        dy_sw = sweep_curve * math.sin(s * math.pi)
        le = le + Vector((0.0, dy_sw, dz))
        te = te + Vector((0.0, dy_sw * 1.15, dz * 0.92))

        # Jagged leading-edge organic coral serrations
        le_jag = 0.08 * math.sin(s * math.pi * (rib_count * 2.0 + 1.0) + seed) * math.sin(s * math.pi)
        le = le + Vector((0.0, le_jag, 0.0))

        # Deeply scalloped trailing edge between bony coral ribs
        scallop = 1.0 - 0.24 * (math.sin(s * math.pi * rib_count) ** 2) * (0.35 + 0.65 * s)
        chord_vec = (te - le) * scallop

        base_thick = root_thick * (1.0 - 0.72 * s) + tip_thick * (0.72 * s)
        if i == span_segs:
            base_thick = max(0.018, tip_thick * 0.45)

        # Thicken along bony coral ribs
        rib_bump = 0.0
        for rs in rib_stations:
            d = abs(s - rs)
            if d < 0.09:
                rib_bump = max(rib_bump, math.cos((d / 0.09) * math.pi * 0.5))

        ring = []
        for k in range(chord_segs):
            ang = (2.0 * math.pi * k) / float(chord_segs)
            u_c = 0.5 * (1.0 - math.cos(ang))
            # Organic ridged coral thickness profile
            rib_env = 1.0 + 0.42 * rib_bump * math.sin(u_c * math.pi)
            thick_here = base_thick * rib_env * (0.55 + 0.45 * math.sqrt(max(0.02, 1.0 - 0.68 * u_c)))
            hz = math.sin(ang) * thick_here
            pt = le + chord_vec * u_c + Vector((0.0, 0.0, hz))
            # Multi-octave craggy volcanic coral surface relief
            n_val = _org_noise3(pt.x * 1.35, pt.y * 1.35, pt.z * 1.85, seed=seed + 19)
            pt.z += n_val * disp_amp * (0.45 + 0.55 * (1.0 - s))
            pt.y += n_val * disp_amp * 0.45
            ring.append((pt.x, pt.y, pt.z))

        if side_sign < 0.0:
            ring.reverse()
        rings.append(ring)

    lib.add_loft(bm_coral, rings, cap_start=True, cap_end=True)

    # Raised calcified bony coral spars radiating outward along the fin
    if bm_bone is not None:
        for idx, rs in enumerate(rib_stations):
            spar_pts = []
            spar_rads = []
            for j in range(5):
                u = float(j) / 4.0
                s_loc = min(0.98, rs * (0.35 + 0.65 * u) + 0.06 * u)
                le_s = r_le.lerp(t_le, s_loc)
                te_s = r_te.lerp(t_te, s_loc)
                dz = droop_z * (s_loc * s_loc) + 0.18 * abs(droop_z + 0.35) * math.sin(s_loc * math.pi)
                dy_sw = sweep_curve * math.sin(s_loc * math.pi)
                p_base = le_s.lerp(te_s, 0.12 + 0.72 * u) + Vector((0.0, dy_sw, dz))
                # Arch slightly above dorsal fin skin for sculpted bony relief
                p_base.z += (root_thick * (1.0 - 0.65 * s_loc)) * 0.52 * math.sin(u * math.pi * 0.85 + 0.15)
                p_base.y += _org_noise3(p_base.x, p_base.y, p_base.z, seed + idx * 7) * disp_amp * 0.6
                spar_pts.append(p_base)
                rr = max(0.018, root_thick * (0.46 - 0.30 * u) * (1.0 - 0.35 * rs))
                spar_rads.append((rr * 0.95, rr * 0.75))
            append_swept_tube(
                bm_bone,
                spar_pts,
                spar_rads,
                segs=24,
                side_sign=side_sign,
                cap_start=True,
                cap_end=True,
            )


def append_volcano_snout(
    bm_coral,
    bm_lava,
    base_pos,
    tip_pos,
    base_r,
    tip_r,
    segs=28,
    stations=10,
    seed=11,
):
    """
    Build a sculpted organic Yuuzhan Vong lava-spitting volcano-cannon snout
    with gnarled fluted coral exterior, jagged flared volcanic crater rim,
    deep recessed crater throat, and glowing molten magma heart.
    Returns Vector(tip_pos) as exact canonical cannon muzzle point.
    """
    p0 = Vector(base_pos)
    p1 = Vector(tip_pos)
    dv = p1 - p0
    length = dv.length
    d = dv.normalized()
    up_hint = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u_ax = up_hint.cross(d).normalized()
    v_ax = d.cross(u_ax).normalized()
    segs = max(24, segs)

    rings = []
    # Outer gnarled fluted volcano cone from base_pos to flared jagged crater lip
    for i in range(stations):
        t = float(i) / float(stations - 1)
        # Organic tapering with slight volcanic bulb flare right at crater rim
        flare = 1.0 + 0.16 * math.exp(-((t - 0.92) / 0.12) ** 2)
        rr = (base_r * (1.0 - t) + tip_r * t) * flare
        center = p0 + d * (length * t)
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            flute = 1.0 + 0.14 * math.sin(ang * 6.0 + t * 2.2 + seed)
            rad_dir = u_ax * math.cos(ang) + v_ax * math.sin(ang)
            pt = center + rad_dir * (rr * flute)
            crag = _org_noise3(pt.x * 2.4, pt.y * 2.4, pt.z * 2.4, seed=seed)
            # Jagged uneven crater rim depth at tip
            axial_jag = (0.09 * length * crag) * (t * t)
            pt = pt + rad_dir * (crag * rr * 0.14) + d * axial_jag
            ring.append((pt.x, pt.y, pt.z))
        rings.append(ring)

    # Turn inward to build a true hollow recessed volcanic crater mouth
    inner_steps = [
        (0.99, tip_r * 0.72),
        (0.86, tip_r * 0.56),
        (0.72, tip_r * 0.34),
    ]
    for t_in, r_in in inner_steps:
        center = p0 + d * (length * t_in)
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            flute = 1.0 + 0.09 * math.sin(ang * 6.0 + seed)
            rad_dir = u_ax * math.cos(ang) + v_ax * math.sin(ang)
            pt = center + rad_dir * (r_in * flute)
            ring.append((pt.x, pt.y, pt.z))
        rings.append(ring)

    lib.add_loft(bm_coral, rings, cap_start=True, cap_end=True)

    # Recessed glowing molten magma throat inside crater
    if bm_lava is not None:
        lava_center = p0 + d * (length * 0.84)
        lib.append_sphere(
            bm_lava,
            lava_center,
            tip_r * 0.56,
            tip_r * 0.56,
            tip_r * 0.56,
            segs=24,
            rings=14,
        )

    return p1


def append_dovin_basal_vent(
    bm_coral,
    bm_bone,
    bm_glow,
    center,
    dir_vec,
    radius,
    depth=0.68,
    petal_count=8,
    seed=21,
):
    """
    Build a recessed glowing molten-orange/amber Yuuzhan Vong dovin basal stern vent:
    gnarled organic coral crater collar, radial curved bony gill-folds (zero metal
    turbine blades), and a deep recessed glowing organic plasma heart.
    Returns the exact stern exit Vector for engine_pts.
    """
    c = Vector(center)
    d = Vector(dir_vec).normalized()
    up_hint = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u_ax = up_hint.cross(d).normalized()
    v_ax = d.cross(u_ax).normalized()
    segs = 28

    # Outer gnarled coral crater sleeve turning inward into deep recessed throat
    stations = [
        (-0.55, 1.28),
        (-0.25, 1.24),
        (0.05, 1.15),
        (0.28, 1.04),
        (0.42, 0.94),
        (0.44, 0.74),
        (0.24, 0.62),
        (0.02, 0.42),
    ]
    rings = []
    for f_d, f_r in stations:
        sc = c + d * (depth * f_d)
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            flute = 1.0 + 0.11 * math.sin(ang * float(petal_count) + seed)
            rad_dir = u_ax * math.cos(ang) + v_ax * math.sin(ang)
            pt = sc + rad_dir * (radius * f_r * flute)
            crag = _org_noise3(pt.x * 2.1, pt.y * 2.1, pt.z * 2.1, seed=seed)
            pt = pt + rad_dir * (crag * radius * 0.08) + d * (crag * depth * 0.05)
            ring.append((pt.x, pt.y, pt.z))
        rings.append(ring)
    lib.add_loft(bm_coral, rings, cap_start=True, cap_end=True)

    # Radial curved bony/coral gill-folds arching around the crater rim
    if bm_bone is not None:
        for p_idx in range(petal_count):
            ang = (2.0 * math.pi * p_idx) / float(petal_count) + 0.15 * math.sin(seed + p_idx)
            rad_dir = u_ax * math.cos(ang) + v_ax * math.sin(ang)
            p_a = c - d * (depth * 0.28) + rad_dir * (radius * 1.18)
            p_b = c + d * (depth * 0.42) + rad_dir * (radius * 0.94)
            p_c = c + d * (depth * 0.34) + rad_dir * (radius * 0.56)
            pr = radius * 0.12
            append_swept_tube(
                bm_bone,
                [p_a, p_b, p_c],
                [(pr * 1.2, pr * 0.9), (pr * 0.95, pr * 0.78), (pr * 0.46, pr * 0.40)],
                segs=24,
                cap_start=True,
                cap_end=True,
            )

    # Recessed glowing molten plasma heart
    if bm_glow is not None:
        glow_c = c + d * (depth * 0.18)
        lib.append_sphere(
            bm_glow,
            glow_c,
            radius * 0.68,
            radius * 0.68,
            radius * 0.68,
            segs=24,
            rings=14,
        )

    return c + d * (depth * 0.44)


def append_organic_crest_spine(
    bm,
    base_pos,
    tip_pos,
    base_rx,
    base_ry,
    curve_aft=0.35,
    curve_x=0.0,
    segs=24,
    steps=5,
    seed=3,
):
    """Build a curving organic calcified bone/coral horn or dorsal crest spine."""
    p0 = Vector(base_pos)
    p3 = Vector(tip_pos)
    mid_1 = p0.lerp(p3, 0.33) + Vector((curve_x * 0.4, curve_aft * 0.25, 0.12 * (p3 - p0).length))
    mid_2 = p0.lerp(p3, 0.68) + Vector((curve_x * 0.9, curve_aft * 0.85, 0.08 * (p3 - p0).length))
    pts = []
    rads = []
    steps = max(4, steps)
    for i in range(steps):
        t = float(i) / float(steps - 1)
        pt = _bezier3(p0, mid_1, mid_2, p3, t)
        n = _org_noise3(pt.x * 2.2, pt.y * 2.2, pt.z * 2.2, seed=seed)
        pt.x += n * base_rx * 0.14
        pts.append(pt)
        scale = max(0.08, (1.0 - t) ** 0.82)
        rads.append((base_rx * scale, base_ry * scale))
    append_swept_tube(bm, pts, rads, segs=max(24, segs), cap_start=True, cap_end=True)


def append_organic_coral_outcrop(bm, center, rx, ry, rz, seed=7):
    """Build a craggy displaced organic reef-coral nodule/polyp cluster (>=24 segs)."""
    cx, cy, cz = center
    segs = 24
    rings_n = 12
    tmp = bmesh.new()
    bmesh.ops.create_uvsphere(tmp, u_segments=segs, v_segments=rings_n, radius=1.0)
    for v in tmp.verts:
        p = v.co
        n = _org_noise3(p.x * 2.6 + cx, p.y * 2.6 + cy, p.z * 2.6 + cz, seed=seed)
        flute = 1.0 + 0.16 * math.sin(math.atan2(p.y, p.x) * 5.0 + seed)
        disp = (1.0 + 0.24 * n) * flute
        v.co = Vector((cx + p.x * rx * disp, cy + p.y * ry * disp, cz + p.z * rz * disp))
    lib._copy_bmesh_into(tmp, bm, 0)
    tmp.free()


# ===========================================================================
# 2. Ship 1: Geonosian Nantex-Class Territorial Defense Starfighter (~9.8m)
# ===========================================================================

def build_nantex(out_glb, meta_json):
    """Build Episode II Geonosian Nantex-Class Starfighter (assets/fotg/nantex.glb)."""
    lib.clear_scene()
    root = lib.make_empty("Nantex_Root")

    # 2K PBR Materials (size=2048)
    mat_bronze = lib.make_pbr_hull_material(
        "Nantex_BronzeHull",
        base_rgb=(0.56, 0.36, 0.20),
        accent_rgb=(0.38, 0.31, 0.17),
        metallic=0.68,
        roughness=0.38,
        weather=0.48,
        panel_scale=10,
        style="military",
        size=2048,
        seed=101,
    )
    mat_chitin = lib.make_pbr_hull_material(
        "Nantex_OchreChitin",
        base_rgb=(0.38, 0.34, 0.20),
        accent_rgb=(0.52, 0.34, 0.18),
        metallic=0.36,
        roughness=0.52,
        weather=0.54,
        panel_scale=12,
        style="military",
        size=2048,
        seed=137,
    )
    mat_brass = lib.make_pbr_hull_material(
        "Nantex_WeatheredBrass",
        base_rgb=(0.26, 0.20, 0.14),
        metallic=0.80,
        roughness=0.34,
        weather=0.44,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=173,
    )
    mat_glass = lib.make_canopy_glass_material(
        "EXT_CanopyGlass",
        tint=(0.34, 0.19, 0.04),
        alpha=0.38,
    )
    mat_emerald = lib.make_emissive_material(
        "Nantex_EmeraldDrive",
        rgb=(0.14, 0.96, 0.42),
        strength=4.8,
    )
    mat_amber = lib.make_emissive_material(
        "Nantex_AmberGlow",
        rgb=(1.0, 0.68, 0.16),
        strength=3.6,
    )

    bm_bronze = bmesh.new()
    bm_chitin = bmesh.new()
    bm_brass = bmesh.new()
    bm_glass = bmesh.new()
    bm_emerald = bmesh.new()
    bm_amber = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Main Sculpted Insectoid Needle-to-Thorax-to-Tail Hull Loft
    #    Y from -4.82 (forward needle base) to +3.82 (aft thruster shroud)
    # -----------------------------------------------------------------------
    hull_stations = [
        # (y, cz, rx, rz, ridge_top, ridge_bot, flat_bot)
        (-4.82, -0.02, 0.065, 0.058, 0.08, 0.06, 0.00),
        (-4.50, -0.02, 0.095, 0.085, 0.10, 0.08, 0.00),
        (-4.10, -0.02, 0.130, 0.115, 0.12, 0.09, 0.00),
        (-3.60, -0.02, 0.175, 0.148, 0.14, 0.10, 0.00),
        (-3.05, -0.02, 0.228, 0.185, 0.16, 0.11, 0.00),
        (-2.50, -0.01, 0.295, 0.232, 0.18, 0.12, 0.05),
        (-2.00,  0.00, 0.390, 0.295, 0.16, 0.12, 0.10),
        (-1.55,  0.02, 0.530, 0.385, 0.14, 0.12, 0.16),
        (-1.12,  0.04, 0.695, 0.485, 0.10, 0.12, 0.20),
        (-0.68,  0.05, 0.845, 0.560, 0.06, 0.12, 0.24),
        (-0.20,  0.06, 0.945, 0.610, 0.05, 0.12, 0.26),
        ( 0.30,  0.07, 0.965, 0.635, 0.08, 0.12, 0.26),
        ( 0.80,  0.08, 0.925, 0.640, 0.12, 0.12, 0.24),
        ( 1.28,  0.08, 0.855, 0.615, 0.14, 0.12, 0.20),
        ( 1.75,  0.07, 0.770, 0.575, 0.14, 0.11, 0.16),
        ( 2.22,  0.05, 0.685, 0.525, 0.12, 0.10, 0.12),
        ( 2.68,  0.04, 0.605, 0.478, 0.10, 0.10, 0.08),
        ( 3.12,  0.03, 0.535, 0.440, 0.08, 0.08, 0.04),
        ( 3.52,  0.02, 0.485, 0.425, 0.06, 0.06, 0.00),
        ( 3.82,  0.02, 0.455, 0.420, 0.04, 0.04, 0.00),
    ]
    # Subdivide stations smoothly via linear/cosine interpolation to 39 stations for crisp AAA curves
    dense_stations = []
    for idx in range(len(hull_stations) - 1):
        a = hull_stations[idx]
        b = hull_stations[idx + 1]
        dense_stations.append(a)
        mid = tuple(0.5 * (a[k] + b[k]) for k in range(len(a)))
        dense_stations.append(mid)
    dense_stations.append(hull_stations[-1])

    hull_rings = []
    segs = 44
    for y_p, cz, rx, rz, r_top, r_bot, f_bot in dense_stations:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            # Insectoid teardrop cross-section: sculpted dorsal keel ridge + sleek cheek flutes
            top_crest = r_top * (max(0.0, sa) ** 5.0)
            bot_crest = r_bot * (max(0.0, -sa) ** 4.0)
            cheek_flute = 1.0 + 0.055 * math.cos(ang * 4.0)
            sx = ca * cheek_flute
            sz = sa * (1.0 + top_crest + bot_crest)
            if f_bot > 0.0 and sz < -0.78:
                sz = -0.78 + (sz + 0.78) * (1.0 - f_bot)
            # Slight concave recess under canopy footprint so interior sits deeply inside
            if -0.95 < y_p < 0.75 and sa > 0.35 and abs(ca) < 0.72:
                canopy_env = math.sin(((y_p + 0.95) / 1.70) * math.pi)
                sz -= 0.34 * canopy_env * (sa - 0.35)
            ring.append((sx * rx, y_p, cz + sz * rz))
        hull_rings.append(ring)
    lib.add_loft(bm_bronze, hull_rings, cap_start=True, cap_end=True)

    # -----------------------------------------------------------------------
    # B. Overlapping Geonosian Carapace Armor Plates & Lateral Sensory Ridges
    # -----------------------------------------------------------------------
    # Layered insectoid thorax chitin armor saddles (4 port/starboard curved pairs)
    plate_specs = [
        (-1.25, -0.35, 0.76, 0.98, 0.06, 0.14),
        (-0.32,  0.65, 0.96, 1.04, 0.08, 0.16),
        ( 0.68,  1.65, 0.94, 0.84, 0.08, 0.15),
        ( 1.65,  2.75, 0.78, 0.64, 0.06, 0.12),
    ]
    for side in (-1.0, 1.0):
        for y0, y1, r0, r1, z_off, thick in plate_specs:
            p_rings = []
            for st in range(9):
                t = float(st) / 8.0
                yp = y0 + (y1 - y0) * t
                rr = r0 * (1.0 - t) + r1 * t
                bulge = 1.0 + 0.08 * math.sin(t * math.pi)
                # Build thick curved armor carapace arc along the flank
                ring = []
                arc_pts = 12
                for a_i in range(arc_pts):
                    af = float(a_i) / float(arc_pts - 1)
                    ang = math.radians(-38.0 + 96.0 * af)
                    px = side * math.cos(ang) * (rr * bulge + thick * 0.52)
                    pz = z_off + math.sin(ang) * (rr * 0.58 * bulge + thick * 0.45)
                    ring.append((px, yp, pz))
                for a_i in range(arc_pts - 1, -1, -1):
                    af = float(a_i) / float(arc_pts - 1)
                    ang = math.radians(-38.0 + 96.0 * af)
                    px = side * math.cos(ang) * (rr * bulge - thick * 0.16)
                    pz = z_off + math.sin(ang) * (rr * 0.58 * bulge - thick * 0.14)
                    ring.append((px, yp, pz))
                if side < 0.0:
                    ring.reverse()
                p_rings.append(ring)
            lib.add_loft(bm_chitin, p_rings, cap_start=True, cap_end=True)

    # Sculpted razor-slender forward beak lateral sensory ridges & brass collar bands
    for side in (-1.0, 1.0):
        append_airfoil_vane(
            bm_chitin,
            root_le=(side * 0.12, -4.45, -0.02),
            root_te=(side * 0.44, -1.42,  0.02),
            tip_le=(side * 0.24, -4.18, -0.03),
            tip_te=(side * 0.78, -1.65,  0.01),
            root_thick=0.075,
            tip_thick=0.022,
            span_segs=10,
            chord_segs=24,
            normal_axis=(0.0, 0.0, 1.0),
            scallop_te_fn=lambda s: 1.0 - 0.14 * math.sin(s * math.pi),
        )
        # Raised brass sensory strake spine along forward needle flanks
        strake_pts = [
            Vector((side * 0.08, -4.68, -0.02)),
            Vector((side * 0.18, -3.55, -0.02)),
            Vector((side * 0.34, -2.35,  0.00)),
            Vector((side * 0.64, -1.25,  0.04)),
        ]
        append_swept_tube(
            bm_brass,
            strake_pts,
            [(0.024, 0.022), (0.038, 0.032), (0.048, 0.040), (0.056, 0.046)],
            segs=24,
            side_sign=side,
        )

    # Concentric weathered brass structural collar bands along the slender forward beak
    for y_band, r_band in [(-4.40, 0.105), (-3.80, 0.155), (-3.15, 0.220), (-2.45, 0.300), (-1.75, 0.440)]:
        append_torus_ring(
            bm_brass,
            center=(0.0, y_band, -0.02 if y_band < -2.5 else 0.0),
            major_r=r_band,
            minor_r=0.024,
            major_segs=32,
            minor_segs=10,
            axis="Y",
        )

    # Dorsal & ventral keel flutes along needle beak
    lib.append_cylinder(bm_brass, (0.0, -4.75, 0.055), (0.0, -1.45, 0.36), 0.026, 0.068, segs=24, bevel=0.008)
    lib.append_cylinder(bm_brass, (0.0, -4.70, -0.085), (0.0, -1.40, -0.34), 0.028, 0.072, segs=24, bevel=0.008)

    # -----------------------------------------------------------------------
    # C. Forward Nose-Mounted Laser Emitter (Cannon #1)
    # -----------------------------------------------------------------------
    nose_tip = lib.add_laser_cannon(
        bm_brass,
        base_pos=(0.0, -4.52, -0.02),
        length=0.88,
        radius=0.048,
        dir_vec=(0.0, -1.0, 0.0),
    )
    # Twin delicate Geonosian prong emitters flanking nose muzzle + glowing emitter core
    for sx in (-1.0, 1.0):
        lib.append_cylinder(
            bm_bronze,
            (sx * 0.072, -4.86, -0.02),
            (sx * 0.056, -5.36, -0.02),
            0.018,
            0.010,
            segs=24,
        )
    lib.append_cylinder(bm_amber, (0.0, -5.24, -0.02), (0.0, -5.39, -0.02), 0.028, 0.022, segs=24)

    # -----------------------------------------------------------------------
    # D. Swept Scalloped Rear Dorsal & Ventral Stabilizer Vanes + Lateral Winglets
    # -----------------------------------------------------------------------
    # Swept scalloped dorsal stabilizer fin (reaching y = +4.40, z = +1.50)
    append_airfoil_vane(
        bm_bronze,
        root_le=(0.0, 1.55, 0.56),
        root_te=(0.0, 3.72, 0.42),
        tip_le=(0.0, 3.25, 1.52),
        tip_te=(0.0, 4.40, 1.38),
        root_thick=0.145,
        tip_thick=0.036,
        span_segs=14,
        chord_segs=24,
        normal_axis=(1.0, 0.0, 0.0),
        curve_fn=lambda s: ((0.0, 0.24 * math.sin(s * math.pi), 0.0), (0.0, -0.10 * math.sin(s * math.pi), 0.0)),
        scallop_te_fn=lambda s: 1.0 - 0.26 * (math.sin(s * math.pi) ** 1.6),
    )
    # Leading-edge beveled brass spine on dorsal fin
    append_swept_tube(
        bm_brass,
        [Vector((0.0, 1.52, 0.56)), Vector((0.0, 2.55, 1.05)), Vector((0.0, 3.30, 1.50))],
        [(0.068, 0.058), (0.052, 0.044), (0.026, 0.022)],
        segs=24,
    )

    # Swept scalloped ventral stabilizer fin (z down to -1.14 so LandingGear clears cleanly)
    append_airfoil_vane(
        bm_bronze,
        root_le=(0.0, 1.48, -0.46),
        root_te=(0.0, 3.68, -0.38),
        tip_le=(0.0, 3.18, -1.14),
        tip_te=(0.0, 4.35, -1.04),
        root_thick=0.135,
        tip_thick=0.032,
        span_segs=14,
        chord_segs=24,
        normal_axis=(1.0, 0.0, 0.0),
        curve_fn=lambda s: ((0.0, 0.22 * math.sin(s * math.pi), 0.0), (0.0, -0.08 * math.sin(s * math.pi), 0.0)),
        scallop_te_fn=lambda s: 1.0 - 0.28 * (math.sin(s * math.pi) ** 1.6),
    )
    append_swept_tube(
        bm_brass,
        [Vector((0.0, 1.45, -0.46)), Vector((0.0, 2.45, -0.82)), Vector((0.0, 3.22, -1.12))],
        [(0.062, 0.054), (0.046, 0.040), (0.024, 0.020)],
        segs=24,
    )

    # Swept curved port & starboard lateral winglet/stabilizer blades (span +/-1.95m)
    for side in (-1.0, 1.0):
        append_airfoil_vane(
            bm_bronze,
            root_le=(side * 0.72, 0.25, 0.02),
            root_te=(side * 0.56, 3.10, 0.02),
            tip_le=(side * 1.94, 2.08, -0.26),
            tip_te=(side * 1.82, 3.76, -0.22),
            root_thick=0.18,
            tip_thick=0.038,
            span_segs=16,
            chord_segs=24,
            normal_axis=(0.0, 0.0, 1.0),
            curve_fn=lambda s, sd=side: (
                (0.0, 0.26 * math.sin(s * math.pi), 0.08 * math.sin(s * math.pi)),
                (0.0, -0.18 * math.sin(s * math.pi), 0.05 * math.sin(s * math.pi)),
            ),
            scallop_te_fn=lambda s: 1.0 - 0.28 * (math.sin(s * math.pi) ** 1.5),
        )
        # Sculpted bronze root fairing cuff & leading-edge brass spine rib
        append_swept_tube(
            bm_brass,
            [
                Vector((side * 0.70, 0.22, 0.03)),
                Vector((side * 1.32, 1.38, -0.04)),
                Vector((side * 1.94, 2.12, -0.26)),
            ],
            [(0.085, 0.072), (0.060, 0.050), (0.028, 0.024)],
            segs=24,
            side_sign=side,
        )
        # Ochre chitin dorsal accent plate inlaid on each winglet
        append_airfoil_vane(
            bm_chitin,
            root_le=(side * 0.80, 0.65, 0.08),
            root_te=(side * 0.72, 2.45, 0.08),
            tip_le=(side * 1.62, 1.95, -0.14),
            tip_te=(side * 1.55, 3.05, -0.12),
            root_thick=0.055,
            tip_thick=0.020,
            span_segs=10,
            chord_segs=24,
            normal_axis=(0.0, 0.0, 1.0),
            scallop_te_fn=lambda s: 1.0 - 0.22 * math.sin(s * math.pi),
        )

    # -----------------------------------------------------------------------
    # E. Teardrop Translucent Amber Canopy (EXT_CanopyGlass) & Geonosian Cockpit
    # -----------------------------------------------------------------------
    canopy_c = (0.0, -0.16, 0.44)
    append_closed_canopy_dome(
        bm_glass,
        center=canopy_c,
        rx=0.56,
        ry=1.12,
        rz=0.54,
        stations=20,
        segs=32,
        shape="teardrop",
        z_floor_frac=-0.18,
    )
    # Sculpted curved bronze canopy base coaming ring & Geonosian arched ribs
    coam_pts = []
    coam_rads = []
    for k in range(28):
        ang = (2.0 * math.pi * k) / 28.0
        ca = math.cos(ang)
        sa = math.sin(ang)
        px = ca * 0.58 * (1.02 - 0.14 * max(0.0, sa))
        py = canopy_c[1] + sa * 1.14
        pz = canopy_c[2] + 0.02 - 0.04 * abs(sa)
        coam_pts.append(Vector((px, py, pz)))
        coam_rads.append((0.052, 0.046))
    append_swept_tube(bm_brass, coam_pts, coam_rads, segs=24, closed=True)

    # Curved transverse bronze canopy arches (bow & aft hoops) + central spine mullion
    for fy_h, srx_h, srz_h, zl in [(-0.48, 0.88, 0.86, 0.04), (0.36, 0.86, 0.84, 0.02)]:
        arch_pts = []
        arch_rads = []
        for k in range(13):
            ang = math.radians(-6.0 + (192.0 * k) / 12.0)
            pt = Vector((
                math.cos(ang) * 0.57 * srx_h,
                canopy_c[1] + fy_h * 1.10,
                canopy_c[2] + zl + math.sin(ang) * 0.55 * srz_h,
            ))
            arch_pts.append(pt)
            arch_rads.append((0.032, 0.030))
        append_swept_tube(bm_bronze, arch_pts, arch_rads, segs=24)

    for sx in (-0.34, 0.34):
        m_pts = [
            Vector((sx * 0.48, canopy_c[1] - 1.02, canopy_c[2] + 0.12)),
            Vector((sx * 0.54, canopy_c[1] - 0.25, canopy_c[2] + 0.52)),
            Vector((sx * 0.46, canopy_c[1] + 0.55, canopy_c[2] + 0.44)),
            Vector((sx * 0.28, canopy_c[1] + 1.02, canopy_c[2] + 0.14)),
        ]
        append_swept_tube(bm_bronze, m_pts, [(0.024, 0.024)] * 4, segs=24)

    # Visible recessed Geonosian cockpit cradle interior
    lib.append_beveled_box(bm_brass, (0.0, -0.10, 0.26), (0.76, 1.56, 0.14), bevel=0.03)
    # Sculpted curved insectoid pilot cradle seat + ribbed headrest
    lib.append_beveled_box(bm_chitin, (0.0, 0.22, 0.54), (0.38, 0.14, 0.48), bevel=0.04, rot_euler=(-0.28, 0.0, 0.0))
    for rz_rib in (0.40, 0.52, 0.64):
        lib.append_cylinder(bm_brass, (-0.20, 0.16, rz_rib), (0.20, 0.16, rz_rib), 0.024, 0.024, segs=24)
    # Geonosian pilot silhouette (slender torso + elongated insectoid head crest + amber flight visor)
    lib.append_sphere(bm_chitin, (0.0, 0.06, 0.46), 0.14, 0.13, 0.18, segs=24, rings=14)
    lib.append_sphere(bm_brass, (0.0, 0.00, 0.68), 0.11, 0.15, 0.12, segs=24, rings=14, rot_euler=(0.24, 0.0, 0.0))
    lib.append_sphere(bm_amber, (0.0, -0.08, 0.67), 0.085, 0.055, 0.045, segs=24, rings=12)
    # Curved Geonosian instrument console & glowing amber holographic flight orb
    lib.append_beveled_box(bm_brass, (0.0, -0.66, 0.42), (0.56, 0.28, 0.20), bevel=0.03, rot_euler=(0.35, 0.0, 0.0))
    lib.append_sphere(bm_amber, (0.0, -0.44, 0.54), 0.075, 0.075, 0.075, segs=24, rings=14)
    append_torus_ring(bm_amber, (0.0, -0.44, 0.54), major_r=0.14, minor_r=0.012, major_segs=28, minor_segs=10, axis="Y", rot_euler=(0.28, 0.0, 0.0))

    # -----------------------------------------------------------------------
    # F. Iconic Dorsal Gimbaled Turret Ring & Forward-Aiming Laser Cannon (#2)
    # -----------------------------------------------------------------------
    turret_c = Vector((0.0, 1.18, 0.92))
    # Pedestal fairing smoothly rising from dorsal thorax behind canopy
    lib.append_cylinder(bm_bronze, (0.0, 1.18, 0.54), (0.0, 1.18, 0.86), 0.54, 0.46, segs=32, bevel=0.04)
    lib.append_cylinder(bm_chitin, (0.0, 1.18, 0.82), (0.0, 1.18, 0.94), 0.52, 0.49, segs=32, bevel=0.03)
    # Concentric outer & inner beveled gimbaled azimuth rings
    append_torus_ring(bm_bronze, turret_c, major_r=0.56, minor_r=0.072, major_segs=36, minor_segs=14, axis="Z")
    append_torus_ring(bm_brass, (0.0, 1.18, 0.98), major_r=0.45, minor_r=0.048, major_segs=36, minor_segs=12, axis="Z")
    # 12 radial azimuth lock lugs around gimbal ring
    for k in range(12):
        ang = (2.0 * math.pi * k) / 12.0
        lx = math.cos(ang) * 0.58
        ly = 1.18 + math.sin(ang) * 0.58
        lib.append_beveled_box(bm_brass, (lx, ly, 0.94), (0.07, 0.07, 0.11), bevel=0.015, rot_euler=(0.0, 0.0, ang))
    # Twin curved gimbal yoke arms rising to support the rotating elevation barrel drum
    for sx in (-1.0, 1.0):
        yoke_pts = [
            Vector((sx * 0.42, 1.18, 0.95)),
            Vector((sx * 0.36, 1.18, 1.18)),
            Vector((sx * 0.24, 1.18, 1.32)),
        ]
        append_swept_tube(bm_bronze, yoke_pts, [(0.068, 0.062), (0.058, 0.052), (0.056, 0.052)], segs=24, side_sign=sx)
    # Central elevation drum & rear amber targeting/tractor-beam emitter pod
    lib.append_cylinder(bm_brass, (-0.28, 1.18, 1.32), (0.28, 1.18, 1.32), 0.155, 0.155, segs=28, bevel=0.025)
    lib.append_sphere(bm_bronze, (0.0, 1.36, 1.32), 0.18, 0.28, 0.17, segs=28, rings=16)
    lib.append_cylinder(bm_amber, (0.0, 1.56, 1.32), (0.0, 1.66, 1.32), 0.085, 0.055, segs=24)

    # Iconic long sleek forward-aiming dorsal Geonosian laser cannon barrel
    dorsal_cannon_tip = lib.add_laser_cannon(
        bm_brass,
        base_pos=(0.0, 1.12, 1.32),
        length=2.58,
        radius=0.068,
        dir_vec=(0.0, -1.0, 0.0),
    )
    # Sculpted bronze shroud sleeve & twin muzzle prongs on dorsal cannon
    lib.append_cylinder(bm_bronze, (0.0, 1.08, 1.32), (0.0, 0.12, 1.32), 0.125, 0.095, segs=28, bevel=0.018)
    for sx in (-1.0, 1.0):
        lib.append_cylinder(bm_bronze, (sx * 0.082, -0.78, 1.32), (sx * 0.068, -1.42, 1.32), 0.020, 0.012, segs=24)
    lib.append_cylinder(bm_amber, (0.0, -1.32, 1.32), (0.0, -1.45, 1.32), 0.036, 0.028, segs=24)

    # -----------------------------------------------------------------------
    # G. Recessed Emerald-Green Rear Repulsor / Ion Drive Nozzle
    # -----------------------------------------------------------------------
    nozzle_center = Vector((0.0, 3.68, 0.02))
    lib.add_turbine_nozzle(
        bm_brass,
        bm_emerald,
        center=nozzle_center,
        radius=0.40,
        length=0.84,
        dir_vec=(0.0, 1.0, 0.0),
        vane_count=14,
    )
    # Outer armored bronze cowling bezel around rear thruster bell
    append_torus_ring(bm_bronze, (0.0, 3.96, 0.02), major_r=0.44, minor_r=0.058, major_segs=32, minor_segs=12, axis="Y")
    # Flanking emerald-green auxiliary repulsor vent slits along aft flanks
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_brass, (sx * 0.56, 3.05, 0.04), (0.10, 0.72, 0.18), bevel=0.025)
        lib.append_beveled_box(bm_emerald, (sx * 0.60, 3.08, 0.04), (0.04, 0.56, 0.09), bevel=0.01)

    engine_pts = [(0.0, 4.08, 0.02)]
    cannon_pts = [
        (nose_tip.x, nose_tip.y, nose_tip.z),
        (dorsal_cannon_tip.x, dorsal_cannon_tip.y, dorsal_cannon_tip.z),
    ]

    # -----------------------------------------------------------------------
    # H. Finalize Meshes & Retractable Ventral Landing Skids (LandingGear)
    # -----------------------------------------------------------------------
    _finalize_optional_mesh("Nantex_BronzeHull", bm_bronze, mat_bronze, root, uv_scale=0.18, smooth_deg=40.0)
    _finalize_optional_mesh("Nantex_OchreChitin", bm_chitin, mat_chitin, root, uv_scale=0.20, smooth_deg=40.0)
    _finalize_optional_mesh("Nantex_WeatheredBrass", bm_brass, mat_brass, root, uv_scale=0.22, smooth_deg=36.0)
    _finalize_optional_mesh("Nantex_CanopyGlass", bm_glass, mat_glass, root, uv_scale=0.25, smooth_deg=75.0)
    _finalize_optional_mesh("Nantex_EmeraldGlow", bm_emerald, mat_emerald, root, uv_scale=0.25, smooth_deg=60.0)
    _finalize_optional_mesh("Nantex_AmberGlow", bm_amber, mat_amber, root, uv_scale=0.25, smooth_deg=60.0)

    lib.build_articulated_landing_gear(
        root,
        mat_bronze,
        mat_brass,
        nose_pt=(0.0, -2.05, -0.34),
        left_pt=(0.76, 1.32, -0.44),
        right_pt=(-0.76, 1.32, -0.44),
        ground_z=-1.42,
        pad_scale=0.80,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# 3. Ship 2: Clone Wars Umbaran Zenuas-33 Shadow Starfighter (~10.2m)
# ===========================================================================

def build_umbaran_fighter(out_glb, meta_json):
    """Build Clone Wars Umbaran Zenuas-33 Shadow Starfighter (assets/og/umbaran_fighter.glb)."""
    lib.clear_scene()
    root = lib.make_empty("UmbaranFighter_Root")

    # 2K PBR Materials (size=2048)
    mat_obsidian = lib.make_pbr_hull_material(
        "Umbaran_ObsidianArmor",
        base_rgb=(0.11, 0.13, 0.17),
        metallic=0.52,
        roughness=0.34,
        weather=0.25,
        panel_scale=10,
        style="umbaran",
        size=2048,
        seed=201,
        emissive_rgb=(0.18, 0.92, 1.0),
        emissive_strength=3.2,
    )
    mat_dark_tech = lib.make_pbr_hull_material(
        "Umbaran_DarkTech",
        base_rgb=(0.13, 0.15, 0.20),
        metallic=0.72,
        roughness=0.32,
        weather=0.20,
        panel_scale=12,
        style="gunmetal",
        size=2048,
        seed=239,
    )
    mat_glass = lib.make_canopy_glass_material(
        "EXT_CanopyGlass",
        tint=(0.04, 0.14, 0.20),
        alpha=0.32,
    )
    mat_cyan = lib.make_emissive_material(
        "Umbaran_CyanPlasma",
        rgb=(0.18, 0.94, 1.0),
        strength=5.0,
    )
    mat_holo = lib.make_emissive_material(
        "Umbaran_HoloCyan",
        rgb=(0.30, 0.97, 1.0),
        strength=4.2,
    )

    bm_obs = bmesh.new()
    bm_tech = bmesh.new()
    bm_glass = bmesh.new()
    bm_cyan = bmesh.new()
    bm_holo = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Central Sculpted Obsidian Cockpit Cradle Chassis & Aft Wedge Spine
    #    Y from -2.65 (forward lower nose cradle) to +4.95 (aft wedge drive)
    # -----------------------------------------------------------------------
    spine_stations = [
        # (y, cz, rx, rz, top_drop, flat_bot)
        (-2.62, -0.26, 0.26, 0.18, 0.00, 0.10),
        (-2.22, -0.24, 0.62, 0.34, 0.10, 0.18),
        (-1.72, -0.22, 0.96, 0.46, 0.22, 0.24),
        (-1.12, -0.20, 1.18, 0.56, 0.36, 0.28),
        (-0.48, -0.18, 1.24, 0.60, 0.40, 0.30),
        ( 0.20, -0.14, 1.22, 0.62, 0.36, 0.28),
        ( 0.88, -0.08, 1.14, 0.64, 0.22, 0.24),
        ( 1.52, -0.02, 1.04, 0.68, 0.04, 0.20),
        ( 2.15,  0.04, 0.96, 0.66, 0.00, 0.18),
        ( 2.82,  0.07, 0.92, 0.62, 0.00, 0.16),
        ( 3.48,  0.09, 0.96, 0.58, 0.00, 0.14),
        ( 4.12,  0.10, 1.04, 0.56, 0.00, 0.10),
        ( 4.68,  0.10, 1.10, 0.55, 0.00, 0.05),
        ( 4.96,  0.10, 1.08, 0.54, 0.00, 0.00),
    ]
    dense_spine = []
    for idx in range(len(spine_stations) - 1):
        a = spine_stations[idx]
        b = spine_stations[idx + 1]
        dense_spine.append(a)
        dense_spine.append(tuple(0.5 * (a[k] + b[k]) for k in range(len(a))))
    dense_spine.append(spine_stations[-1])

    spine_rings = []
    segs = 40
    for yp, cz, rx, rz, t_drop, f_bot in dense_spine:
        ring = []
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            # Sleek alien triangular-wedge morph toward stern (y > 2.2)
            if yp > 2.2:
                w_t = min(1.0, (yp - 2.2) / 2.5)
                # Inverted triangular wedge: broad flat top, tapered V-chin bottom
                sx = ca * (1.0 + 0.16 * w_t * max(0.0, sa) - 0.34 * w_t * max(0.0, -sa))
                sz = sa * (1.0 - 0.18 * w_t * (ca * ca))
            else:
                sx = ca
                sz = sa
            if f_bot > 0.0 and sz < -0.75:
                sz = -0.75 + (sz + 0.75) * (1.0 - f_bot)
            # Concave cockpit basin cutout beneath the spherical-ovoid glass dome
            if t_drop > 0.0 and sa > 0.15 and abs(ca) < 0.85:
                sz -= t_drop * (sa - 0.15)
            ring.append((sx * rx, yp, cz + sz * rz))
        spine_rings.append(ring)
    lib.add_loft(bm_obs, spine_rings, cap_start=True, cap_end=True)

    # Dorsal obsidian armor spine ridge sweeping seamlessly from behind canopy to aft wedge
    append_swept_tube(
        bm_obs,
        [
            Vector((0.0, 1.15, 0.92)),
            Vector((0.0, 2.35, 0.84)),
            Vector((0.0, 3.65, 0.74)),
            Vector((0.0, 4.92, 0.68)),
        ],
        [(0.46, 0.24), (0.42, 0.22), (0.36, 0.18), (0.28, 0.14)],
        segs=28,
    )
    # Glowing cyan spine circuit channel inlaid along dorsal spine
    lib.append_beveled_box(bm_cyan, (0.0, 3.05, 0.88), (0.09, 2.95, 0.05), bevel=0.015)

    # -----------------------------------------------------------------------
    # B. Iconic Large Curved Spherical-Ovoid Glass Holo-Bubble Canopy
    #    & Visible Umbaran Pilot Cradle + Glowing Cyan Holographic Control Rings
    # -----------------------------------------------------------------------
    bubble_c = (0.0, -0.42, 0.22)
    append_closed_canopy_dome(
        bm_glass,
        center=bubble_c,
        rx=1.18,
        ry=1.94,
        rz=1.22,
        stations=24,
        segs=40,
        shape="ovoid_sphere",
        z_floor_frac=-0.16,
    )

    # Sculpted curved obsidian collar bezel cradling the base of the spherical glass dome
    bezel_pts = []
    bezel_rads = []
    for k in range(28):
        ang = (2.0 * math.pi * k) / 28.0
        px = math.cos(ang) * 1.22
        py = bubble_c[1] + math.sin(ang) * 1.98
        pz = bubble_c[2] + 0.04 + 0.08 * math.sin(ang)
        bezel_pts.append(Vector((px, py, pz)))
        bezel_rads.append((0.085, 0.078))
    append_swept_tube(bm_obs, bezel_pts, bezel_rads, segs=24, closed=True)

    # Glowing neon-cyan perimeter halo strip tucked cleanly along the dome bezel
    halo_pts = []
    halo_rads = []
    for k in range(28):
        ang = (2.0 * math.pi * k) / 28.0
        px = math.cos(ang) * 1.24
        py = bubble_c[1] + math.sin(ang) * 2.00
        pz = bubble_c[2] + 0.12 + 0.08 * math.sin(ang)
        halo_pts.append(Vector((px, py, pz)))
        halo_rads.append((0.026, 0.024))
    append_swept_tube(bm_cyan, halo_pts, halo_rads, segs=24, closed=True)

    # Sleek minimalist alien obsidian meridian frame arches hugging the holo-bubble
    for sx in (-0.52, 0.52):
        rib_pts = []
        for k in range(11):
            t = float(k) / 10.0
            u = -0.94 + 1.88 * t
            env = math.sqrt(max(0.02, 1.0 - u * u))
            px = sx * 1.18 * env
            py = bubble_c[1] + u * 1.94
            pz = bubble_c[2] + 0.05 + math.sqrt(max(0.05, 1.0 - sx * sx)) * 1.23 * env
            rib_pts.append(Vector((px, py, pz)))
        append_swept_tube(bm_obs, rib_pts, [(0.042, 0.036)] * len(rib_pts), segs=24, side_sign=1.0 if sx > 0 else -1.0)

    # Rear curved dome arch hoop framing aft transition
    rear_arch = []
    for k in range(15):
        ang = math.radians(-8.0 + (196.0 * k) / 14.0)
        rear_arch.append(Vector((
            math.cos(ang) * 1.06,
            bubble_c[1] + 0.96,
            bubble_c[2] + 0.08 + math.sin(ang) * 1.06,
        )))
    append_swept_tube(bm_obs, rear_arch, [(0.058, 0.050)] * len(rear_arch), segs=24)

    # Visible Umbaran Cockpit Interior: Pilot Cradle + Pilot + Concentric Holo-Rings
    lib.append_beveled_box(bm_tech, (0.0, -0.35, 0.14), (1.42, 2.35, 0.16), bevel=0.04)
    # Sculpted curved floating Umbaran pilot cradle seat
    lib.append_beveled_box(bm_tech, (0.0, 0.14, 0.56), (0.64, 0.22, 0.72), bevel=0.06, rot_euler=(-0.26, 0.0, 0.0))
    lib.append_beveled_box(bm_obs, (0.0, 0.24, 0.96), (0.44, 0.16, 0.28), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
    # Umbaran pilot silhouette: armored torso + smooth pale-obsidian respirator helmet + cyan visor
    lib.append_sphere(bm_tech, (0.0, -0.02, 0.48), 0.24, 0.20, 0.28, segs=24, rings=14)
    lib.append_sphere(bm_obs, (0.0, -0.08, 0.84), 0.18, 0.20, 0.21, segs=24, rings=14)
    append_torus_ring(bm_holo, (0.0, -0.08, 0.85), major_r=0.195, minor_r=0.020, major_segs=28, minor_segs=10, axis="Z", start_deg=210.0, end_deg=330.0)

    # Iconic Concentric Glowing Cyan Holographic Control Rings in front of pilot!
    holo_c = Vector((0.0, -0.82, 0.68))
    holo_rot = (0.44, 0.0, 0.0)
    holo_mat = Euler(holo_rot, "XYZ").to_matrix()
    append_torus_ring(bm_holo, holo_c, major_r=0.58, minor_r=0.022, major_segs=36, minor_segs=10, axis="Y", rot_euler=holo_rot)
    append_torus_ring(bm_holo, holo_c + holo_mat @ Vector((0.0, -0.05, 0.0)), major_r=0.38, minor_r=0.018, major_segs=32, minor_segs=10, axis="Y", rot_euler=holo_rot)
    append_torus_ring(bm_cyan, holo_c + holo_mat @ Vector((0.0, -0.10, 0.0)), major_r=0.18, minor_r=0.014, major_segs=28, minor_segs=10, axis="Y", rot_euler=holo_rot)
    # Radial holo-reticle projector ticks cleanly coplanar with the tilted holo-ring
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        local_dir = Vector((math.cos(ang), 0.0, math.sin(ang)))
        p_in = holo_c + holo_mat @ (local_dir * 0.40)
        p_out = holo_c + holo_mat @ (local_dir * 0.56)
        lib.append_cylinder(bm_holo, p_in, p_out, 0.012, 0.010, segs=24)

    # Twin Umbaran glowing plasma hand-interface spheres on curved alien stalks
    for sx in (-1.0, 1.0):
        stalk_pts = [
            Vector((sx * 0.52, -0.10, 0.22)),
            Vector((sx * 0.46, -0.42, 0.40)),
            Vector((sx * 0.36, -0.58, 0.52)),
        ]
        append_swept_tube(bm_tech, stalk_pts, [(0.045, 0.045), (0.036, 0.036), (0.032, 0.032)], segs=24, side_sign=sx)
        lib.append_sphere(bm_cyan, (sx * 0.36, -0.58, 0.56), 0.088, 0.088, 0.088, segs=24, rings=14)

    # Forward holographic projector emitter base under holo-ring
    lib.append_beveled_box(bm_tech, (0.0, -1.24, 0.32), (0.86, 0.44, 0.20), bevel=0.04, rot_euler=(0.24, 0.0, 0.0))
    lib.append_beveled_box(bm_cyan, (0.0, -1.16, 0.44), (0.58, 0.14, 0.04), bevel=0.01, rot_euler=(0.24, 0.0, 0.0))

    # -----------------------------------------------------------------------
    # C. Sleek Curved Crescent-Arm Twin Lateral Hover-Pods & Plasma-Conduit Pylons
    # -----------------------------------------------------------------------
    cannon_pts = []

    def _pod_profile(ang, t_param, _pt):
        # Sleek alien chamfered diamond-teardrop armor section with recessed side plasma groove
        ca = math.cos(ang)
        sa = math.sin(ang)
        # Flatten bottom slightly, sharpen outer aero ridge
        sx = math.copysign(abs(ca) ** 0.84, ca) * (1.0 + 0.14 * max(0.0, ca))
        sz = math.copysign(abs(sa) ** 0.88, sa) * (0.94 if sa < 0.0 else 1.06)
        # Subtle recessed conduit channel along outer edge
        if ca > 0.72 and abs(sa) < 0.32:
            sx -= 0.10 * (1.0 - abs(sa) / 0.32)
        return sx, sz

    for side in (1.0, -1.0):
        # 36-station cubic Bezier sweeping from aft wedge flank -> wide crescent -> forward prow
        p_aft = Vector((side * 0.92, 3.82, -0.02))
        p_c1 = Vector((side * 3.88, 2.38, -0.14))
        p_c2 = Vector((side * 3.92, -2.05, -0.14))
        p_prow = Vector((side * 1.44, -4.48, -0.06))

        pod_pts = []
        pod_rads = []
        glow_outer_pts = []
        glow_inner_pts = []
        n_st = 36
        for i in range(n_st):
            t = float(i) / float(n_st - 1)
            pt = _bezier3(p_aft, p_c1, p_c2, p_prow, t)
            # Graceful undulating arch in Z
            pt.z += 0.12 * math.sin(t * math.pi)
            pod_pts.append(pt)

            # Broadest hover-pod nacelle mid-arc, sleek tapered prow & aft integration
            env = math.sin(t * math.pi)
            rx = 0.24 + 0.42 * (env ** 0.75)
            rz = 0.20 + 0.26 * (env ** 0.80)
            pod_rads.append((rx, rz))

            # Glowing neon-cyan plasma circuit rails embedded along outer & inner pod arcs
            if 0.08 <= t <= 0.90 and (i % 2 == 0):
                glow_outer_pts.append(pt + Vector((side * (rx * 0.94), 0.0, 0.02)))
                glow_inner_pts.append(pt + Vector((-side * (rx * 0.86), 0.0, 0.05)))

        append_swept_tube(
            bm_obs,
            pod_pts,
            pod_rads,
            segs=32,
            profile_fn=_pod_profile,
            side_sign=side,
            cap_start=True,
            cap_end=True,
        )
        # Continuous glowing cyan outer & inner plasma-conduit veins on crescent hover-pods
        append_swept_tube(bm_cyan, glow_outer_pts, [(0.044, 0.036)] * len(glow_outer_pts), segs=24, side_sign=side)
        append_swept_tube(bm_cyan, glow_inner_pts, [(0.036, 0.030)] * len(glow_inner_pts), segs=24, side_sign=side)

        # Layered dark-tech dorsal armor fairing ridge atop each hover-pod
        cowl_pts = [pod_pts[i] + Vector((0.0, 0.0, pod_rads[i][1] * 0.76)) for i in range(6, 30, 3)]
        cowl_rads = [(pod_rads[i][0] * 0.56, pod_rads[i][1] * 0.34) for i in range(6, 30, 3)]
        append_swept_tube(bm_tech, cowl_pts, cowl_rads, segs=24, side_sign=side)

        # Underside circular hover-repulsor emitter ring at widest pod belly
        mid_pt = pod_pts[17]
        rep_c = Vector((mid_pt.x, mid_pt.y, mid_pt.z - 0.34))
        append_torus_ring(bm_tech, rep_c, major_r=0.44, minor_r=0.075, major_segs=32, minor_segs=12, axis="Z")
        append_torus_ring(bm_cyan, (rep_c.x, rep_c.y, rep_c.z - 0.03), major_r=0.32, minor_r=0.045, major_segs=32, minor_segs=10, axis="Z")
        lib.append_cylinder(bm_holo, (rep_c.x, rep_c.y, rep_c.z + 0.04), (rep_c.x, rep_c.y, rep_c.z - 0.04), 0.22, 0.18, segs=24)

        # 2 Sleek Glowing Cyan Plasma-Conduit Connecting Pylons (forward-mid & aft-mid)
        pylon_pairs = [
            (Vector((side * 1.05, -0.78, -0.06)), pod_pts[22]),
            (Vector((side * 0.96,  1.42, -0.02)), pod_pts[11]),
        ]
        for p_in, p_out in pylon_pairs:
            p_mid = p_in.lerp(p_out, 0.5) + Vector((0.0, 0.16, 0.04))
            append_swept_tube(
                bm_obs,
                [p_in, p_mid, p_out],
                [(0.18, 0.12), (0.15, 0.095), (0.19, 0.12)],
                segs=24,
                side_sign=side,
            )
            # Glowing cyan plasma conduit beam + 3 energy transfer collar rings along pylon
            lib.append_cylinder(bm_cyan, p_in + Vector((0.0, 0.0, 0.07)), p_out + Vector((0.0, 0.0, 0.07)), 0.036, 0.036, segs=24)
            for cf in (0.28, 0.50, 0.72):
                cc = p_in.lerp(p_out, cf) + Vector((0.0, 0.08 * math.sin(cf * math.pi), 0.02))
                lib.append_cylinder(bm_tech, cc - Vector((side * 0.06, 0.0, 0.0)), cc + Vector((side * 0.06, 0.0, 0.0)), 0.145, 0.145, segs=24, bevel=0.015)

        # -------------------------------------------------------------------
        # D. Sculpted Forward Plasma Cannon Emitter Mounted on Crescent Prow
        # -------------------------------------------------------------------
        prow_base = Vector((side * 1.44, -4.38, -0.06))
        # Forked upper & lower beveled obsidian plasma shroud mandibles
        for vz in (0.13, -0.13):
            lib.append_beveled_box(
                bm_obs,
                (prow_base.x, prow_base.y - 0.34, prow_base.z + vz),
                (0.24, 0.68, 0.075),
                bevel=0.022,
                rot_euler=(0.06 if vz > 0 else -0.06, 0.0, side * 0.06),
            )
        # Sculpted multi-ringed plasma accelerator barrel + glowing cyan muzzle core
        lib.append_cylinder(bm_tech, prow_base, prow_base + Vector((0.0, -0.56, 0.0)), 0.14, 0.095, segs=28, bevel=0.018)
        for rk in (0.16, 0.30, 0.44):
            lib.append_cylinder(
                bm_cyan,
                prow_base + Vector((0.0, -rk, 0.0)),
                prow_base + Vector((0.0, -rk - 0.045, 0.0)),
                0.126 - rk * 0.05,
                0.126 - rk * 0.05,
                segs=24,
            )
        muzzle_tip = prow_base + Vector((0.0, -0.68, 0.0))
        lib.append_cylinder(bm_tech, prow_base + Vector((0.0, -0.52, 0.0)), muzzle_tip, 0.088, 0.076, segs=24, bevel=0.010)
        lib.append_sphere(bm_cyan, muzzle_tip + Vector((0.0, 0.04, 0.0)), 0.062, 0.072, 0.062, segs=24, rings=12)
        cannon_pts.append((muzzle_tip.x, muzzle_tip.y, muzzle_tip.z))

    # -----------------------------------------------------------------------
    # E. Sculpted Glowing Cyan Rear Triangular Wedge-Drive Thruster
    # -----------------------------------------------------------------------
    # Iconic 3-sided armored triangular thruster shroud framing recessed glowing wedge core
    # Top broad armored cowl plate + twin angled converging V-cheek baffles
    lib.append_beveled_box(bm_obs, (0.0, 4.76, 0.66), (2.22, 0.88, 0.16), bevel=0.045)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(
            bm_obs,
            (sx * 0.56, 4.74, 0.04),
            (0.18, 0.90, 1.44),
            bevel=0.045,
            rot_euler=(0.0, sx * 0.64, 0.0),
        )
        # Glowing cyan edge trim strip along angled thruster wedge cheeks
        lib.append_beveled_box(
            bm_cyan,
            (sx * 0.60, 4.98, 0.06),
            (0.05, 0.22, 1.24),
            bevel=0.012,
            rot_euler=(0.0, sx * 0.64, 0.0),
        )

    # Recessed glowing triangular plasma wedge drive core (multi-station loft triangle)
    tri_rings = []
    for yp, sc in [(4.52, 0.72), (4.86, 0.84), (5.08, 0.78)]:
        # Smoothly rounded 24-seg triangular perimeter (broad top, pointed bottom)
        ring = []
        tri_verts = [
            Vector((0.0, yp, -0.44 * sc)),
            Vector((0.92 * sc, yp, 0.52 * sc)),
            Vector((-0.92 * sc, yp, 0.52 * sc)),
        ]
        for seg_i in range(3):
            va = tri_verts[seg_i]
            vb = tri_verts[(seg_i + 1) % 3]
            for j in range(8):
                ft = float(j) / 8.0
                p = va.lerp(vb, ft)
                ring.append((p.x, p.y, p.z + 0.08))
        tri_rings.append(ring)
    lib.add_loft(bm_cyan, tri_rings, cap_start=True, cap_end=True)

    # 4 recessed dark-tech horizontal plasma deflector louvers spanning the triangular aperture
    for lz, lw in [(0.42, 1.48), (0.22, 1.16), (0.02, 0.84), (-0.18, 0.52)]:
        lib.append_beveled_box(bm_tech, (0.0, 5.04, lz), (lw, 0.14, 0.048), bevel=0.014)

    # Sleek dorsal & ventral obsidian trailing stabilizer fin blades on aft wedge
    append_airfoil_vane(
        bm_obs,
        root_le=(0.0, 2.35, 0.68),
        root_te=(0.0, 4.86, 0.68),
        tip_le=(0.0, 3.95, 1.38),
        tip_te=(0.0, 5.15, 1.24),
        root_thick=0.14,
        tip_thick=0.032,
        span_segs=10,
        chord_segs=24,
        normal_axis=(1.0, 0.0, 0.0),
    )
    append_airfoil_vane(
        bm_obs,
        root_le=(0.0, 2.55, -0.42),
        root_te=(0.0, 4.78, -0.42),
        tip_le=(0.0, 4.05, -0.96),
        tip_te=(0.0, 5.08, -0.88),
        root_thick=0.12,
        tip_thick=0.028,
        span_segs=10,
        chord_segs=24,
        normal_axis=(1.0, 0.0, 0.0),
    )

    engine_pts = [(0.0, 5.10, 0.12)]

    # -----------------------------------------------------------------------
    # F. Finalize Meshes & Retractable Alien Hover-Skid LandingGear
    # -----------------------------------------------------------------------
    _finalize_optional_mesh("Umbaran_ObsidianArmor", bm_obs, mat_obsidian, root, uv_scale=0.18, smooth_deg=38.0)
    _finalize_optional_mesh("Umbaran_DarkTech", bm_tech, mat_dark_tech, root, uv_scale=0.22, smooth_deg=36.0)
    _finalize_optional_mesh("Umbaran_CanopyGlass", bm_glass, mat_glass, root, uv_scale=0.22, smooth_deg=75.0)
    _finalize_optional_mesh("Umbaran_CyanPlasma", bm_cyan, mat_cyan, root, uv_scale=0.24, smooth_deg=60.0)
    _finalize_optional_mesh("Umbaran_HoloCyan", bm_holo, mat_holo, root, uv_scale=0.24, smooth_deg=60.0)

    lib.build_articulated_landing_gear(
        root,
        mat_obsidian,
        mat_dark_tech,
        nose_pt=(0.0, -1.75, -0.58),
        left_pt=(1.95, 1.35, -0.48),
        right_pt=(-1.95, 1.35, -0.48),
        ground_z=-1.46,
        pad_scale=0.84,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# 4. Ship 3: Legends Yuuzhan Vong Yorik-Et Coralskipper (~10.6m)
# ===========================================================================

def build_vong_coralskipper(out_glb, meta_json):
    """Build Legends Yuuzhan Vong Yorik-Et Coralskipper (assets/og/vong_coralskipper.glb)."""
    lib.clear_scene()
    root = lib.make_empty("VongCoralskipper_Root")

    # 100% ORGANIC living porous Yorik Coral 2K PBR materials (ZERO glossy plastic!)
    mat_coral = lib.make_pbr_hull_material(
        "VongSkipper_YorikCoral",
        base_rgb=(0.46, 0.36, 0.27),
        accent_rgb=(0.76, 0.32, 0.14),
        style="organic",
        size=2048,
        seed=301,
        emissive_rgb=(1.0, 0.44, 0.12),
        emissive_strength=2.4,
    )
    mat_dark_coral = lib.make_pbr_hull_material(
        "VongSkipper_DarkCoral",
        base_rgb=(0.30, 0.22, 0.17),
        accent_rgb=(0.64, 0.24, 0.10),
        style="organic",
        size=2048,
        seed=337,
        emissive_rgb=(0.95, 0.34, 0.08),
        emissive_strength=1.4,
    )
    mat_bone = lib.make_pbr_hull_material(
        "VongSkipper_BoneCrest",
        base_rgb=(0.56, 0.47, 0.36),
        accent_rgb=(0.42, 0.31, 0.22),
        style="organic",
        size=2048,
        seed=373,
    )
    mat_glass = lib.make_canopy_glass_material(
        "EXT_CanopyGlass",
        tint=(0.36, 0.16, 0.03),
        alpha=0.38,
    )
    mat_lava = lib.make_emissive_material(
        "VongSkipper_MoltenLava",
        rgb=(1.0, 0.42, 0.09),
        strength=5.0,
    )

    bm_coral = bmesh.new()
    bm_dark = bmesh.new()
    bm_bone = bmesh.new()
    bm_glass = bmesh.new()
    bm_lava = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Jagged Organic Crustacean / Arrowhead Yorik-Coral Main Hull Loft
    #    Y from -4.95 (serrated prow) to +5.22 (jagged aft coral tail ridge)
    # -----------------------------------------------------------------------
    skipper_stations = [
        # (y, cx_asym, cz, rx, rz, flute_amp)
        (-4.95,  0.02, -0.10, 0.24, 0.18, 0.10),
        (-4.45,  0.03, -0.09, 0.56, 0.34, 0.12),
        (-3.80,  0.02, -0.06, 0.94, 0.48, 0.14),
        (-3.05,  0.00, -0.02, 1.28, 0.62, 0.15),
        (-2.25, -0.02,  0.04, 1.56, 0.78, 0.15),
        (-1.42, -0.02,  0.10, 1.76, 0.92, 0.14),
        (-0.55,  0.00,  0.14, 1.88, 1.02, 0.14),
        ( 0.35,  0.02,  0.16, 1.94, 1.06, 0.14),
        ( 1.25,  0.03,  0.14, 1.92, 1.02, 0.15),
        ( 2.15,  0.02,  0.10, 1.84, 0.94, 0.16),
        ( 3.00,  0.00,  0.06, 1.72, 0.84, 0.16),
        ( 3.78, -0.02,  0.04, 1.52, 0.74, 0.15),
        ( 4.42, -0.01,  0.04, 1.18, 0.60, 0.14),
        ( 4.90,  0.00,  0.05, 0.74, 0.42, 0.12),
        ( 5.22,  0.01,  0.06, 0.28, 0.22, 0.10),
    ]
    # Subdivide smoothly to 43 stations for rich porous reef topography
    dense_skipper = []
    for idx in range(len(skipper_stations) - 1):
        a = skipper_stations[idx]
        b = skipper_stations[idx + 1]
        for sub in range(3):
            ft = float(sub) / 3.0
            dense_skipper.append(tuple(a[k] * (1.0 - ft) + b[k] * ft for k in range(len(a))))
    dense_skipper.append(skipper_stations[-1])

    hull_rings = []
    segs = 44
    for st_i, (yp, cxa, cz, rx, rz, f_amp) in enumerate(dense_skipper):
        ring = []
        # Subtle undulating organic crustacean body segmentation along Y
        seg_rib = 1.0 + 0.055 * math.sin(yp * 2.45)
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            # Jagged angular crustacean carapace silhouette: flared upper-lateral ridges + dorsal spine + ventral keel
            ridge_dorsal = 0.20 * (max(0.0, sa) ** 5.0)
            ridge_ventral = 0.22 * (max(0.0, -sa) ** 4.0)
            flute = 1.0 + f_amp * math.sin(ang * 5.0 + yp * 0.45) + 0.06 * math.cos(ang * 9.0 - yp * 0.8)
            sx = ca * flute * seg_rib
            sz = sa * (1.0 + ridge_dorsal + ridge_ventral) * (0.94 + 0.06 * flute)

            # Recessed cogni-hood cockpit cavity in dorsal mid-forward hull
            if -1.65 < yp < 0.85 and sa > 0.25 and abs(ca) < 0.68:
                c_env = math.sin(((yp + 1.65) / 2.50) * math.pi)
                sz -= 0.42 * c_env * (sa - 0.25)

            px = cxa + sx * rx
            pz = cz + sz * rz
            # Bake real 3D craggy volcanic coral relief directly into geometry
            crag = _org_noise3(px * 1.15, yp * 0.95, pz * 1.35, seed=307)
            px += ca * crag * 0.11 * min(1.0, rx * 0.7)
            pz += sa * crag * 0.10 * min(1.0, rz * 0.9)
            ring.append((px, yp, pz))
        hull_rings.append(ring)
    lib.add_loft(bm_coral, hull_rings, cap_start=True, cap_end=True)

    # -----------------------------------------------------------------------
    # B. Overlapping Crustacean Carapace Coral Plates & Asymmetric Dorsal Bony Crests
    # -----------------------------------------------------------------------
    # 5 stepped overlapping curved crustacean armor carapace shells (clear of cogni-hood dome)
    shell_specs = [
        (-2.85, -1.78, 1.32, 0.64, 0.24, 0.14),
        ( 0.96,  1.94, 1.88, 0.96, 0.28, 0.16),
        ( 1.78,  2.84, 1.80, 0.90, 0.24, 0.16),
        ( 2.68,  3.78, 1.66, 0.80, 0.18, 0.15),
        ( 3.60,  4.58, 1.36, 0.66, 0.12, 0.14),
    ]
    for s_idx, (y0, y1, r_w, r_h, z_c, thick) in enumerate(shell_specs):
        s_rings = []
        for st in range(8):
            t = float(st) / 7.0
            yp = y0 + (y1 - y0) * t
            # Flared overhanging rear crustacean lip
            flare = 1.0 + 0.14 * (t * t)
            ring = []
            arc_n = 14
            for ai in range(arc_n):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(16.0 + 148.0 * af)
                crag = _org_noise3(math.cos(ang) * 2.0, yp, s_idx * 1.3, seed=313 + s_idx)
                px = math.cos(ang) * (r_w * flare + thick * 0.4 + crag * 0.08)
                pz = z_c + math.sin(ang) * (r_h * flare + thick * 0.55 + crag * 0.08)
                ring.append((px, yp, pz))
            for ai in range(arc_n - 1, -1, -1):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(16.0 + 148.0 * af)
                px = math.cos(ang) * (r_w * flare - thick * 0.22)
                pz = z_c + math.sin(ang) * (r_h * flare - thick * 0.18)
                ring.append((px, yp, pz))
            s_rings.append(ring)
        lib.add_loft(bm_dark, s_rings, cap_start=True, cap_end=True)

    # 7 asymmetric jagged curving dorsal bony coral crest spines sweeping aft along spine
    crest_specs = [
        (( 0.04, 0.95, 0.96), ( 0.09, 1.98, 1.86), 0.18, 0.24, 0.36,  0.08),
        ((-0.05, 1.62, 0.96), (-0.11, 2.72, 1.78), 0.16, 0.22, 0.42, -0.10),
        (( 0.06, 2.35, 0.90), ( 0.12, 3.42, 1.66), 0.15, 0.20, 0.38,  0.09),
        ((-0.04, 3.05, 0.80), (-0.08, 4.10, 1.48), 0.13, 0.18, 0.35, -0.06),
        (( 0.02, 3.72, 0.68), ( 0.05, 4.78, 1.24), 0.11, 0.15, 0.32,  0.04),
        (( 0.48, 1.85, 0.82), ( 0.88, 2.95, 1.42), 0.12, 0.16, 0.30,  0.18),
        ((-0.52, 2.10, 0.80), (-0.96, 3.22, 1.38), 0.12, 0.16, 0.32, -0.20),
    ]
    for c_i, (bp, tp, brx, bry, caft, cx_c) in enumerate(crest_specs):
        append_organic_crest_spine(
            bm_bone,
            bp,
            tp,
            base_rx=brx,
            base_ry=bry,
            curve_aft=caft,
            curve_x=cx_c,
            segs=24,
            seed=341 + c_i * 7,
        )

    # Ventral serrated coral keel ridge & ventral gripping coral spurs
    for v_i, (vy, vz_tip, v_rx) in enumerate([(-1.8, -1.05, 0.16), (0.4, -1.24, 0.20), (2.5, -1.16, 0.18)]):
        append_organic_crest_spine(
            bm_bone,
            (0.0, vy, -0.58),
            (0.0, vy + 0.95, vz_tip),
            base_rx=v_rx,
            base_ry=v_rx * 1.3,
            curve_aft=0.25,
            segs=24,
            seed=361 + v_i,
        )

    # -----------------------------------------------------------------------
    # C. Ribbed Lateral Coral Wing-Fins & Lower-Aft Coral Stabilizer Fins
    # -----------------------------------------------------------------------
    for side in (1.0, -1.0):
        # Main sweeping jagged ribbed lateral coral fins (span to +/-3.54m)
        append_organic_coral_fin(
            bm_coral,
            bm_bone,
            root_le=(side * 1.52, -1.55, 0.08),
            root_te=(side * 1.56,  3.15, 0.04),
            tip_le=(side * 3.54,  1.25, -0.22),
            tip_te=(side * 3.22,  4.05, -0.18),
            root_thick=0.34,
            tip_thick=0.075,
            span_segs=18,
            chord_segs=24,
            rib_count=5,
            side_sign=side,
            droop_z=-0.26,
            sweep_curve=0.34,
            disp_amp=0.055,
            seed=371 if side > 0 else 389,
        )
        # Secondary lower-aft ribbed coral stabilizer fins
        append_organic_coral_fin(
            bm_dark,
            bm_bone,
            root_le=(side * 1.05, 1.65, -0.46),
            root_te=(side * 0.88, 4.18, -0.36),
            tip_le=(side * 2.25, 3.10, -1.12),
            tip_te=(side * 2.02, 4.65, -0.96),
            root_thick=0.22,
            tip_thick=0.055,
            span_segs=12,
            chord_segs=24,
            rib_count=3,
            side_sign=side,
            droop_z=-0.18,
            sweep_curve=0.18,
            disp_amp=0.040,
            seed=397 if side > 0 else 409,
        )

    # -----------------------------------------------------------------------
    # D. Organic Amber Translucent Cogni-Hood Canopy (EXT_CanopyGlass) & Bio-Cockpit
    # -----------------------------------------------------------------------
    hood_c = (0.0, -0.42, 0.68)
    append_closed_canopy_dome(
        bm_glass,
        center=hood_c,
        rx=0.76,
        ry=1.34,
        rz=0.74,
        stations=18,
        segs=32,
        shape="cogni_hood",
        z_floor_frac=-0.18,
    )
    # Curved organic bony coral brow-ribs hugging the amber cogni-hood (ZERO metal struts!)
    for side in (-1.0, 1.0):
        brow_pts = [
            Vector((side * 0.42, -1.86, 0.56)),
            Vector((side * 0.78, -1.15, 0.92)),
            Vector((side * 0.80, -0.25, 1.10)),
            Vector((side * 0.68,  0.65, 1.02)),
            Vector((side * 0.36,  1.08, 0.78)),
        ]
        append_swept_tube(
            bm_bone,
            brow_pts,
            [(0.11, 0.09), (0.12, 0.10), (0.11, 0.09), (0.10, 0.08), (0.08, 0.07)],
            segs=24,
            side_sign=side,
        )
    # Transverse asymmetric organic coral brow-arch crossing upper canopy
    arch_pts = []
    for k in range(13):
        ang = math.radians(-5.0 + (190.0 * k) / 12.0)
        arch_pts.append(Vector((
            math.cos(ang) * 0.79,
            hood_c[1] + 0.16 + 0.05 * math.sin(ang * 2.0),
            hood_c[2] + 0.06 + math.sin(ang) * 0.76,
        )))
    append_swept_tube(bm_bone, arch_pts, [(0.068, 0.058)] * len(arch_pts), segs=24)

    # Visible organic living-coral pilot cavity inside cogni-hood
    append_organic_coral_outcrop(bm_dark, (0.0, -0.35, 0.48), 0.72, 1.18, 0.16, seed=351)
    # Sculpted curved bio-cradle seat & Yuuzhan Vong pilot with living cogni-hood
    append_organic_coral_outcrop(bm_dark, (0.0, 0.14, 0.84), 0.34, 0.18, 0.38, seed=353)
    lib.append_sphere(bm_dark, (0.0, -0.02, 0.76), 0.19, 0.17, 0.24, segs=24, rings=14)
    lib.append_sphere(bm_bone, (0.0, -0.08, 1.06), 0.16, 0.19, 0.18, segs=24, rings=14)
    # Bioluminescent molten-amber neural control sacs & living tendrils in front of pilot
    lib.append_sphere(bm_lava, (0.0, -0.82, 0.88), 0.16, 0.12, 0.12, segs=24, rings=14)
    for sx in (-1.0, 1.0):
        lib.append_sphere(bm_lava, (sx * 0.34, -0.66, 0.82), 0.095, 0.095, 0.095, segs=24, rings=12)
        append_swept_tube(
            bm_coral,
            [Vector((sx * 0.44, -0.58, 0.56)), Vector((sx * 0.38, -0.66, 0.74))],
            [(0.065, 0.065), (0.048, 0.048)],
            segs=24,
            side_sign=sx,
        )

    # -----------------------------------------------------------------------
    # E. 2 Sculpted Organic Lava-Spitting Volcano-Cannon Snout Vents
    # -----------------------------------------------------------------------
    cannon_pts = []
    for side in (1.0, -1.0):
        c_tip = append_volcano_snout(
            bm_coral,
            bm_lava,
            base_pos=(side * 0.96, -2.55, -0.08),
            tip_pos=(side * 0.86, -5.38, -0.06),
            base_r=0.42,
            tip_r=0.22,
            segs=28,
            stations=12,
            seed=321 if side > 0 else 329,
        )
        # Bony coral fang-collar hugging each volcano snout
        append_organic_crest_spine(
            bm_bone,
            (side * 1.18, -2.95, 0.16),
            (side * 1.04, -4.85, 0.14),
            base_rx=0.12,
            base_ry=0.14,
            curve_aft=-0.12,
            curve_x=side * 0.06,
            segs=24,
            seed=331 if side > 0 else 333,
        )
        cannon_pts.append((c_tip.x, c_tip.y, c_tip.z))

    # -----------------------------------------------------------------------
    # F. 3 Recessed Glowing Molten-Orange Dovin Basal Plasma Exhaust Vents
    # -----------------------------------------------------------------------
    vent_specs = [
        (( 0.00, 4.62,  0.22), ( 0.00, 1.00,  0.04), 0.52, 0.72, 9, 381),
        (( 1.24, 4.18, -0.08), ( 0.08, 1.00, -0.02), 0.42, 0.66, 8, 383),
        ((-1.24, 4.18, -0.08), (-0.08, 1.00, -0.02), 0.42, 0.66, 8, 387),
    ]
    engine_pts = []
    for vc, vd, vr, vdepth, vp_cnt, vseed in vent_specs:
        exit_pt = append_dovin_basal_vent(
            bm_dark,
            bm_bone,
            bm_lava,
            center=vc,
            dir_vec=vd,
            radius=vr,
            depth=vdepth,
            petal_count=vp_cnt,
            seed=vseed,
        )
        engine_pts.append((exit_pt.x, exit_pt.y, exit_pt.z))

    # -----------------------------------------------------------------------
    # G. Craggy Reef-Coral Polyp Outcrops Along Carapace Seams (Organic Detail)
    # -----------------------------------------------------------------------
    outcrops = [
        (( 1.48, -0.85,  0.54), 0.36, 0.52, 0.28, 391),
        ((-1.54, -0.45,  0.50), 0.34, 0.56, 0.26, 392),
        (( 1.62,  1.52,  0.46), 0.38, 0.62, 0.30, 393),
        ((-1.58,  1.88,  0.42), 0.40, 0.58, 0.30, 394),
        (( 0.82, -3.15,  0.28), 0.28, 0.46, 0.22, 395),
        ((-0.88, -2.95,  0.26), 0.30, 0.44, 0.22, 396),
        (( 1.12,  3.32,  0.44), 0.34, 0.50, 0.28, 398),
        ((-1.08,  3.48,  0.42), 0.32, 0.48, 0.28, 399),
    ]
    for oc, orx, ory, orz, oseed in outcrops:
        append_organic_coral_outcrop(bm_coral, oc, orx, ory, orz, seed=oseed)

    # -----------------------------------------------------------------------
    # H. Finalize Meshes & Export (100% Organic - ZERO mechanical parts)
    # -----------------------------------------------------------------------
    _finalize_optional_mesh("VongSkipper_YorikCoral", bm_coral, mat_coral, root, uv_scale=0.16, smooth_deg=62.0)
    _finalize_optional_mesh("VongSkipper_DarkCoral", bm_dark, mat_dark_coral, root, uv_scale=0.18, smooth_deg=60.0)
    _finalize_optional_mesh("VongSkipper_BoneCrest", bm_bone, mat_bone, root, uv_scale=0.20, smooth_deg=52.0)
    _finalize_optional_mesh("VongSkipper_CanopyGlass", bm_glass, mat_glass, root, uv_scale=0.22, smooth_deg=75.0)
    _finalize_optional_mesh("VongSkipper_MoltenLava", bm_lava, mat_lava, root, uv_scale=0.24, smooth_deg=65.0)

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# 5. Ship 4: Legends Yuuzhan Vong Yorik-Vec Assault Gunship (~18.0m)
# ===========================================================================

def build_vong_gunship(out_glb, meta_json):
    """Build Legends Yuuzhan Vong Yorik-Vec Assault Gunship (assets/og/vong_gunship.glb)."""
    lib.clear_scene()
    root = lib.make_empty("VongGunship_Root")

    # 2K PBR Organic Volcanic Yorik Coral & Charred Bone-Terracotta Materials
    mat_coral = lib.make_pbr_hull_material(
        "VongGunship_YorikCoral",
        base_rgb=(0.42, 0.32, 0.25),
        accent_rgb=(0.78, 0.28, 0.12),
        style="organic",
        size=2048,
        seed=401,
        emissive_rgb=(1.0, 0.42, 0.10),
        emissive_strength=2.6,
    )
    mat_charred = lib.make_pbr_hull_material(
        "VongGunship_CharredCoral",
        base_rgb=(0.24, 0.18, 0.15),
        accent_rgb=(0.68, 0.22, 0.08),
        style="organic",
        size=2048,
        seed=449,
        emissive_rgb=(0.98, 0.34, 0.08),
        emissive_strength=1.8,
    )
    mat_bone = lib.make_pbr_hull_material(
        "VongGunship_BoneTerracotta",
        base_rgb=(0.54, 0.39, 0.30),
        accent_rgb=(0.72, 0.30, 0.14),
        style="organic",
        size=2048,
        seed=487,
    )
    mat_glass = lib.make_canopy_glass_material(
        "EXT_CanopyGlass",
        tint=(0.36, 0.14, 0.03),
        alpha=0.38,
    )
    mat_amber = lib.make_emissive_material(
        "VongGunship_MoltenAmber",
        rgb=(1.0, 0.44, 0.08),
        strength=5.2,
    )

    bm_coral = bmesh.new()
    bm_charred = bmesh.new()
    bm_bone = bmesh.new()
    bm_glass = bmesh.new()
    bm_amber = bmesh.new()

    # -----------------------------------------------------------------------
    # A. Menacing Multi-Crested Fluted Bony Carapace Bio-Corvette Hull (~18.0m)
    #    Y from -6.65 (prow jaw recess between mandibles) to +8.55 (stern ridge)
    #    (Horn mandibles extend prow to -9.15, aft defense vent reaches +8.85 -> 18.00m)
    # -----------------------------------------------------------------------
    gunship_stations = [
        # (y, cz, rx, rz, shoulder_flare, crest_h)
        (-6.65, -0.22, 0.92, 0.56, 0.16, 0.18),
        (-5.60, -0.16, 1.72, 0.88, 0.22, 0.24),
        (-4.35, -0.06, 2.38, 1.18, 0.26, 0.28),
        (-3.00,  0.04, 2.86, 1.44, 0.28, 0.30),
        (-1.60,  0.12, 3.22, 1.66, 0.30, 0.30),
        (-0.15,  0.18, 3.44, 1.78, 0.30, 0.32),
        ( 1.35,  0.20, 3.52, 1.82, 0.28, 0.34),
        ( 2.85,  0.18, 3.48, 1.76, 0.28, 0.34),
        ( 4.35,  0.14, 3.36, 1.64, 0.26, 0.32),
        ( 5.75,  0.10, 3.12, 1.48, 0.24, 0.28),
        ( 7.05,  0.06, 2.74, 1.28, 0.20, 0.24),
        ( 8.05,  0.04, 2.12, 0.98, 0.16, 0.20),
        ( 8.55,  0.04, 1.32, 0.64, 0.12, 0.14),
    ]
    dense_gun = []
    for idx in range(len(gunship_stations) - 1):
        a = gunship_stations[idx]
        b = gunship_stations[idx + 1]
        for sub in range(4):
            ft = float(sub) / 4.0
            dense_gun.append(tuple(a[k] * (1.0 - ft) + b[k] * ft for k in range(len(a))))
    dense_gun.append(gunship_stations[-1])

    hull_rings = []
    segs = 48
    for yp, cz, rx, rz, sh_flare, crest_h in dense_gun:
        ring = []
        # Strong predatory segmented rib-wave along bio-corvette flanks
        body_seg = 1.0 + 0.065 * math.sin(yp * 1.45)
        for k in range(segs):
            ang = (2.0 * math.pi * k) / float(segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            # Triple-crested predatory silhouette: tall central dorsal spine + flared armored lateral shoulders + bladed ventral keel
            dorsal_spine = crest_h * (max(0.0, sa) ** 6.0)
            ventral_keel = 0.28 * (max(0.0, -sa) ** 4.0)
            # Flared upper-lateral shoulder crests at +/-38 deg (breaks up any round "turtle" look!)
            sh_crest = sh_flare * (math.exp(-((abs(ang - math.pi * 0.22)) / 0.24) ** 2) + math.exp(-((abs(ang - math.pi * 0.78)) / 0.24) ** 2))
            flute = 1.0 + 0.11 * math.sin(ang * 7.0 + yp * 0.28) + 0.06 * math.cos(ang * 11.0 - yp * 0.45)

            sx = ca * (1.0 + sh_crest * 0.85) * flute * body_seg
            sz = sa * (1.0 + dorsal_spine + ventral_keel + sh_crest * 0.65) * (0.93 + 0.07 * flute)

            # Deeply recessed bridge cradle cavity under the dorsal cogni-bridge canopy
            if -2.95 < yp < 0.95 and sa > 0.30 and abs(ca) < 0.56:
                b_env = math.sin(((yp + 2.95) / 3.90) * math.pi)
                sz -= 0.32 * b_env * (sa - 0.30)

            px = sx * rx
            pz = cz + sz * rz
            crag = _org_noise3(px * 0.68, yp * 0.58, pz * 0.85, seed=407)
            px += ca * crag * 0.16 * min(1.0, rx * 0.45)
            pz += sa * crag * 0.14 * min(1.0, rz * 0.65)
            ring.append((px, yp, pz))
        hull_rings.append(ring)
    lib.add_loft(bm_coral, hull_rings, cap_start=True, cap_end=True)

    # -----------------------------------------------------------------------
    # B. Heavy Overlapping Crustacean Dorsal Carapace Plates & Shoulder Shields
    # -----------------------------------------------------------------------
    # Dorsal full-span plates fore and aft of the dorsal cogni-bridge (y in [-3.10, +1.00])
    carapace_plates = [
        (-5.25, -3.25, 2.54, 1.30, 0.22, 0.24),
        ( 1.08,  2.95, 3.56, 1.82, 0.32, 0.30),
        ( 2.68,  4.78, 3.44, 1.72, 0.28, 0.28),
        ( 4.52,  6.55, 3.16, 1.54, 0.22, 0.26),
        ( 6.25,  7.95, 2.56, 1.24, 0.16, 0.22),
    ]
    for p_idx, (y0, y1, rw, rh, zc, thick) in enumerate(carapace_plates):
        p_rings = []
        for st in range(7):
            t = float(st) / 6.0
            yp = y0 + (y1 - y0) * t
            flare = 1.0 + 0.15 * (t * t)
            ring = []
            arc_n = 12
            for ai in range(arc_n):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(12.0 + 156.0 * af)
                z_boost = 1.0 + 0.14 * math.cos((af - 0.5) * math.pi * 4.0)
                crag = _org_noise3(math.cos(ang) * 1.8, yp * 0.7, p_idx * 1.4, seed=419 + p_idx)
                px = math.cos(ang) * (rw * flare + thick * 0.5 + crag * 0.12)
                pz = zc + math.sin(ang) * (rh * flare * z_boost + thick * 0.6 + crag * 0.12)
                ring.append((px, yp, pz))
            for ai in range(arc_n - 1, -1, -1):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(12.0 + 156.0 * af)
                px = math.cos(ang) * (rw * flare - thick * 0.28)
                pz = zc + math.sin(ang) * (rh * flare - thick * 0.22)
                ring.append((px, yp, pz))
            p_rings.append(ring)
        lib.add_loft(bm_charred, p_rings, cap_start=True, cap_end=True)

    # Twin flared armored carapace shoulder shields flanking the dorsal cogni-bridge
    for side in (1.0, -1.0):
        sh_rings = []
        for st in range(7):
            t = float(st) / 6.0
            yp = -3.15 + 4.20 * t
            flare = 1.0 + 0.12 * math.sin(t * math.pi)
            ring = []
            arc_n = 8
            for ai in range(arc_n):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(8.0 + 44.0 * af)
                crag = _org_noise3(side * 2.0, yp * 0.7, af * 2.0, seed=427)
                px = side * math.cos(ang) * (3.32 * flare + 0.16 + crag * 0.10)
                pz = 0.26 + math.sin(ang) * (1.76 * flare + 0.18 + crag * 0.10)
                ring.append((px, yp, pz))
            for ai in range(arc_n - 1, -1, -1):
                af = float(ai) / float(arc_n - 1)
                ang = math.radians(8.0 + 44.0 * af)
                px = side * math.cos(ang) * (3.32 * flare - 0.14)
                pz = 0.26 + math.sin(ang) * (1.76 * flare - 0.12)
                ring.append((px, yp, pz))
            if side < 0.0:
                ring.reverse()
            sh_rings.append(ring)
        lib.add_loft(bm_charred, sh_rings, cap_start=True, cap_end=True)

    # Jagged predatory dorsal & lateral calcified bone-terracotta crest horns
    gun_crests = [
        (( 0.00,  4.10, 1.98), ( 0.00,  5.85, 3.12), 0.28, 0.36, 0.65,  0.00),
        (( 0.00,  5.55, 1.78), ( 0.00,  7.25, 2.74), 0.24, 0.32, 0.60,  0.00),
        (( 0.00,  6.85, 1.48), ( 0.00,  8.45, 2.18), 0.20, 0.26, 0.52,  0.00),
        (( 1.68, -2.20, 1.54), ( 2.58, -0.35, 2.52), 0.24, 0.30, 0.52,  0.32),
        ((-1.68, -2.20, 1.54), (-2.58, -0.35, 2.52), 0.24, 0.30, 0.52, -0.32),
        (( 1.85,  1.25, 1.72), ( 2.88,  3.15, 2.68), 0.26, 0.32, 0.58,  0.36),
        ((-1.85,  1.25, 1.72), (-2.88,  3.15, 2.68), 0.26, 0.32, 0.58, -0.36),
    ]
    for g_i, (bp, tp, brx, bry, caft, cxc) in enumerate(gun_crests):
        append_organic_crest_spine(
            bm_bone,
            bp,
            tp,
            base_rx=brx,
            base_ry=bry,
            curve_aft=caft,
            curve_x=cxc,
            segs=24,
            seed=431 + g_i * 5,
        )

    # Serrated ventral bone keel spines (gives aggressive predatory underside silhouette)
    for k_i, (ky, kz_t, kr) in enumerate([(-3.6, -1.85, 0.26), (-0.4, -2.18, 0.32), (3.0, -2.04, 0.28), (6.0, -1.72, 0.22)]):
        append_organic_crest_spine(
            bm_bone,
            (0.0, ky, -1.10),
            (0.0, ky + 1.45, kz_t),
            base_rx=kr,
            base_ry=kr * 1.35,
            curve_aft=0.45,
            segs=24,
            seed=451 + k_i,
        )

    # -----------------------------------------------------------------------
    # C. Forward Twin Organic Horn Mandibles & 2 Volcano-Plasma Cannon Mouths
    # -----------------------------------------------------------------------
    cannon_pts = []
    for side in (1.0, -1.0):
        # Sweeping menacing stag-beetle / bio-corvette forward horn mandible (to y = -9.15!)
        m_p0 = Vector((side * 2.18, -3.95, -0.04))
        m_p1 = Vector((side * 2.52, -5.85,  0.06))
        m_p2 = Vector((side * 2.15, -7.85,  0.04))
        m_p3 = Vector((side * 1.42, -9.15, -0.02))
        mand_pts = []
        mand_rads = []
        for st in range(18):
            t = float(st) / 17.0
            pt = _bezier3(m_p0, m_p1, m_p2, m_p3, t)
            cr = _org_noise3(pt.x * 1.1, pt.y * 0.9, pt.z * 1.2, seed=461 if side > 0 else 467)
            pt.z += cr * 0.08
            mand_pts.append(pt)
            env = max(0.08, (1.0 - t) ** 0.72)
            mand_rads.append((0.68 * env, 0.56 * env))

        def _mandible_profile(ang, t_p, pt_v, sd=side):
            ca = math.cos(ang)
            sa = math.sin(ang)
            flute = 1.0 + 0.14 * math.sin(ang * 5.0 + t_p * 3.0)
            # Sharpened predatory outer bony ridge & concave inner jaw facing cannon mouth
            sx = ca * flute * (1.12 if ca > 0.0 else 0.84)
            sz = sa * flute
            return sx, sz

        append_swept_tube(
            bm_bone,
            mand_pts,
            mand_rads,
            segs=24,
            profile_fn=_mandible_profile,
            side_sign=side,
            cap_start=True,
            cap_end=True,
        )
        # 3 jagged serrated bone jaw-teeth jutting inward along each mandible
        for t_idx, tf in enumerate((0.40, 0.62, 0.80)):
            tp_base = _bezier3(m_p0, m_p1, m_p2, m_p3, tf)
            tp_tip = tp_base + Vector((-side * (0.48 - 0.10 * t_idx), -0.35, 0.06))
            append_organic_crest_spine(
                bm_bone,
                tp_base,
                tp_tip,
                base_rx=0.14,
                base_ry=0.16,
                curve_aft=-0.10,
                segs=24,
                seed=471 + t_idx,
            )

        # Recessed Glowing Volcano-Plasma Cannon Mouth housed cleanly inside the twin horn mandible
        c_tip = append_volcano_snout(
            bm_coral,
            bm_amber,
            base_pos=(side * 1.48, -5.25, -0.14),
            tip_pos=(side * 1.32, -8.38, -0.10),
            base_r=0.68,
            tip_r=0.38,
            segs=28,
            stations=12,
            seed=477 if side > 0 else 479,
        )
        cannon_pts.append((c_tip.x, c_tip.y, c_tip.z))

    # -----------------------------------------------------------------------
    # D. Organic Sweeping Ribbed Side Battle-Fins & Ventral Stabilizer Fins
    # -----------------------------------------------------------------------
    for side in (1.0, -1.0):
        # Massive predatory sweeping ribbed main side battle-fins (span to +/-6.05m)
        append_organic_coral_fin(
            bm_coral,
            bm_bone,
            root_le=(side * 2.95, -2.10,  0.18),
            root_te=(side * 2.85,  5.60,  0.08),
            tip_le=(side * 6.05,  2.85, -0.38),
            tip_te=(side * 5.42,  7.05, -0.28),
            root_thick=0.58,
            tip_thick=0.12,
            span_segs=18,
            chord_segs=24,
            rib_count=5,
            side_sign=side,
            droop_z=-0.42,
            sweep_curve=0.65,
            disp_amp=0.09,
            seed=491 if side > 0 else 499,
        )
        # Aggressive lower-aft ribbed coral stabilizer fins
        append_organic_coral_fin(
            bm_charred,
            bm_bone,
            root_le=(side * 1.85, 2.40, -0.88),
            root_te=(side * 1.65, 7.10, -0.68),
            tip_le=(side * 3.65, 5.25, -1.92),
            tip_te=(side * 3.25, 7.95, -1.68),
            root_thick=0.38,
            tip_thick=0.09,
            span_segs=12,
            chord_segs=24,
            rib_count=3,
            side_sign=side,
            droop_z=-0.28,
            sweep_curve=0.32,
            disp_amp=0.065,
            seed=503 if side > 0 else 509,
        )

    # -----------------------------------------------------------------------
    # E. Living Translucent Amber-Tinted Dorsal Cogni-Bridge Canopy (EXT_CanopyGlass)
    # -----------------------------------------------------------------------
    bridge_c = (0.0, -1.05, 1.56)
    append_closed_canopy_dome(
        bm_glass,
        center=bridge_c,
        rx=1.22,
        ry=2.05,
        rz=1.08,
        stations=18,
        segs=32,
        shape="cogni_hood",
        z_floor_frac=-0.16,
    )
    # Sweeping predatory coral bridge-horns arcing protectively over the amber cogni-bridge
    for side in (-1.0, 1.0):
        b_horn = [
            Vector((side * 0.72, -3.28, 1.24)),
            Vector((side * 1.28, -2.05, 1.88)),
            Vector((side * 1.32, -0.65, 2.24)),
            Vector((side * 1.12,  0.65, 2.08)),
            Vector((side * 0.65,  1.25, 1.66)),
        ]
        append_swept_tube(
            bm_bone,
            b_horn,
            [(0.18, 0.16), (0.20, 0.17), (0.19, 0.16), (0.16, 0.14), (0.13, 0.11)],
            segs=24,
            side_sign=side,
        )
    # Twin transverse calcified bridge arch ribs across amber dome
    for fy_b in (-0.55, 0.35):
        b_arch = []
        for k in range(13):
            ang = math.radians(-6.0 + (192.0 * k) / 12.0)
            b_arch.append(Vector((
                math.cos(ang) * 1.24 * (0.94 if fy_b < 0 else 0.96),
                bridge_c[1] + fy_b * 1.65,
                bridge_c[2] + 0.08 + math.sin(ang) * 1.08,
            )))
        append_swept_tube(bm_bone, b_arch, [(0.10, 0.085)] * len(b_arch), segs=24)

    # Visible Multi-Crew Organic Bio-Bridge Interior inside Cogni-Bridge
    append_organic_coral_outcrop(bm_charred, (0.0, -1.05, 1.32), 1.18, 1.82, 0.22, seed=521)
    # Commander raised throne cradle + forward gunner cradle + 2 cogni-hooded Vong crew
    for cy_crew, cz_crew in [(-1.45, 1.56), (-0.35, 1.68)]:
        append_organic_coral_outcrop(bm_charred, (0.0, cy_crew + 0.22, cz_crew + 0.24), 0.38, 0.20, 0.40, seed=523)
        lib.append_sphere(bm_charred, (0.0, cy_crew + 0.04, cz_crew + 0.18), 0.22, 0.20, 0.28, segs=24, rings=12)
        lib.append_sphere(bm_bone, (0.0, cy_crew - 0.02, cz_crew + 0.52), 0.18, 0.21, 0.20, segs=24, rings=12)
    # Glowing molten-amber bioluminescent neural holo-sacs & command nerve stalks
    lib.append_sphere(bm_amber, (0.0, -2.18, 1.88), 0.24, 0.18, 0.18, segs=24, rings=14)
    for sx in (-1.0, 1.0):
        lib.append_sphere(bm_amber, (sx * 0.56, -1.62, 1.82), 0.14, 0.14, 0.14, segs=24, rings=12)
        lib.append_sphere(bm_amber, (sx * 0.58, -0.78, 1.90), 0.13, 0.13, 0.13, segs=24, rings=12)

    # -----------------------------------------------------------------------
    # F. Sculpted Organic Dorsal Plasma-Spitter Dome (dorsal_turret_pt)
    #    & Aft Defense Vent (rear_turret_pt)
    # -----------------------------------------------------------------------
    # Raised volcanic-coral dorsal plasma-spitter blister dome behind cogni-bridge
    append_organic_coral_outcrop(bm_charred, (0.0, 2.55, 2.15), 0.92, 1.08, 0.62, seed=541)
    # Ring of 6 calcified bony armor petals crowning the dorsal spitter blister
    for pk in range(6):
        ang = (2.0 * math.pi * pk) / 6.0
        px0 = math.cos(ang) * 0.72
        py0 = 2.55 + math.sin(ang) * 0.82
        append_organic_crest_spine(
            bm_bone,
            (px0, py0, 2.25),
            (px0 * 1.15, py0 + 0.22, 2.86),
            base_rx=0.14,
            base_ry=0.16,
            curve_aft=0.15,
            segs=24,
            seed=547 + pk,
        )
    # Protruding sculpted volcano plasma-spitter turret snout
    dorsal_turret_pt = append_volcano_snout(
        bm_coral,
        bm_amber,
        base_pos=(0.0, 2.62, 2.48),
        tip_pos=(0.0, 1.88, 3.16),
        base_r=0.42,
        tip_r=0.22,
        segs=28,
        stations=10,
        seed=557,
    )

    # Sculpted Organic Aft Defense Vent on upper stern tail ridge (rear_turret_pt)
    append_organic_coral_outcrop(bm_charred, (0.0, 7.65, 0.96), 0.72, 0.82, 0.48, seed=563)
    rear_turret_pt = append_volcano_snout(
        bm_coral,
        bm_amber,
        base_pos=(0.0, 7.72, 0.96),
        tip_pos=(0.0, 8.84, 0.96),
        base_r=0.38,
        tip_r=0.21,
        segs=28,
        stations=10,
        seed=569,
    )

    # -----------------------------------------------------------------------
    # G. 4 Glowing Molten-Amber Dovin Basal Stern Vents (engine_pts)
    # -----------------------------------------------------------------------
    quad_vents = [
        (( 1.24, 7.98,  0.26), ( 0.04, 1.00,  0.02), 0.72, 0.96, 6, 571),
        ((-1.24, 7.98,  0.26), (-0.04, 1.00,  0.02), 0.72, 0.96, 6, 577),
        (( 2.66, 7.16, -0.34), ( 0.10, 1.00, -0.04), 0.62, 0.88, 6, 587),
        ((-2.66, 7.16, -0.34), (-0.10, 1.00, -0.04), 0.62, 0.88, 6, 593),
    ]
    engine_pts = []
    for vc, vd, vr, vdepth, vp_cnt, vseed in quad_vents:
        exit_pt = append_dovin_basal_vent(
            bm_charred,
            bm_bone,
            bm_amber,
            center=vc,
            dir_vec=vd,
            radius=vr,
            depth=vdepth,
            petal_count=vp_cnt,
            seed=vseed,
        )
        engine_pts.append((exit_pt.x, exit_pt.y, exit_pt.z))

    # -----------------------------------------------------------------------
    # H. Craggy Volcanic Coral Nodules Along Carapace Shoulders
    # -----------------------------------------------------------------------
    gun_nodules = [
        (( 2.65, -3.45,  0.88), 0.56, 0.86, 0.44, 601),
        ((-2.65, -3.45,  0.88), 0.56, 0.86, 0.44, 607),
        (( 2.95,  0.45,  0.96), 0.64, 0.98, 0.48, 613),
        ((-2.95,  0.45,  0.96), 0.64, 0.98, 0.48, 617),
        (( 2.55,  4.85,  0.82), 0.58, 0.92, 0.44, 619),
        ((-2.55,  4.85,  0.82), 0.58, 0.92, 0.44, 631),
    ]
    for nc, nrx, nry, nrz, nseed in gun_nodules:
        append_organic_coral_outcrop(bm_coral, nc, nrx, nry, nrz, seed=nseed)

    # -----------------------------------------------------------------------
    # I. Finalize Meshes & Export (100% Organic Bio-Corvette)
    # -----------------------------------------------------------------------
    _finalize_optional_mesh("VongGunship_YorikCoral", bm_coral, mat_coral, root, uv_scale=0.11, smooth_deg=62.0)
    _finalize_optional_mesh("VongGunship_CharredCoral", bm_charred, mat_charred, root, uv_scale=0.12, smooth_deg=60.0)
    _finalize_optional_mesh("VongGunship_BoneTerracotta", bm_bone, mat_bone, root, uv_scale=0.14, smooth_deg=52.0)
    _finalize_optional_mesh("VongGunship_CanopyGlass", bm_glass, mat_glass, root, uv_scale=0.16, smooth_deg=75.0)
    _finalize_optional_mesh("VongGunship_MoltenAmber", bm_amber, mat_amber, root, uv_scale=0.18, smooth_deg=65.0)

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=engine_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=(rear_turret_pt.x, rear_turret_pt.y, rear_turret_pt.z),
        dorsal_turret_pt=(dorsal_turret_pt.x, dorsal_turret_pt.y, dorsal_turret_pt.z),
        meta_out_json=meta_json,
    )


# ===========================================================================
# 6. CLI Entrypoint
# ===========================================================================

SHIP_BUILDERS = {
    "nantex": ("assets/fotg/nantex.glb", "nantex.json", build_nantex),
    "umbaran_fighter": ("assets/og/umbaran_fighter.glb", "umbaran_fighter.json", build_umbaran_fighter),
    "vong_coralskipper": ("assets/og/vong_coralskipper.glb", "vong_coralskipper.json", build_vong_coralskipper),
    "vong_gunship": ("assets/og/vong_gunship.glb", "vong_gunship.json", build_vong_gunship),
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser(
        description="Build and export Wave 1 Exotic Alien & Organic Bio-Starships (AAA 2K PBR)."
    )
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default=None,
        help="Directory for output metadata JSON files (default: <repo-root>/tools/_rebuild_meta).",
    )
    parser.add_argument(
        "--only",
        nargs="*",
        default=None,
        help="Optional subset of ship IDs to build.",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    if args.meta_dir:
        meta_dir = os.path.abspath(args.meta_dir)
    else:
        meta_dir = os.path.join(repo_root, "tools", "_rebuild_meta")

    targets = args.only if args.only else list(SHIP_BUILDERS.keys())
    results = {}
    for ship_id in targets:
        if ship_id not in SHIP_BUILDERS:
            print(f"WARNING: Unknown ship_id '{ship_id}', skipping.")
            continue
        rel_glb, meta_name, fn = SHIP_BUILDERS[ship_id]
        out_glb = os.path.join(repo_root, *rel_glb.split("/"))
        meta_json = os.path.join(meta_dir, meta_name)
        print(f"BUILDING_WAVE1_EXOTIC_SHIP: {ship_id} -> {out_glb}")
        results[ship_id] = fn(out_glb, meta_json)

    print(f"WAVE1_EXOTIC_ALIENS_COMPLETE: built {len(results)} ship(s).")


if __name__ == "__main__":
    main()
