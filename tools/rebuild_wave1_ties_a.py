#!/usr/bin/env python3
"""
Omega Squadrons 87-Ship Photorealistic AAA Overhaul - Wave 1 TIE Specialists (Group A).
Requires Blender 5.3+ and starfighter_aaa_lib.py. Strictly 7-bit ASCII.

Builds and exports 5 film-reference AAA Tier-D TIE variants with 2K PBR packed textures:
  1. tie_reaper          -> assets/og/tie_reaper.glb
  2. fo_tie_bomber       -> assets/og/fo_tie_bomber.glb
  3. tie_interceptor_181 -> assets/og/tie_interceptor_181.glb
  4. tie_defender        -> assets/fotg/tie-defender.glb
  5. tie_hunter          -> assets/og/tie_hunter.glb

Coordinate Convention (Blender World Space):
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
from mathutils import Euler, Matrix, Vector

import starfighter_aaa_lib as lib


# ===========================================================================
# Shared High-Detail Mechanical & Sienar TIE Architecture Helpers
# ===========================================================================

def copy_bm(src, dst, mat_idx=0):
    """Copy all vertices and faces from temp bmesh src into dst cleanly."""
    vmap = {}
    for v in src.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
        except ValueError:
            pass


def make_basis_matrix(center, fwd_dir, up_hint=(0.0, 0.0, 1.0)):
    """Build a right-handed 4x4 transform matrix with local +Y along fwd_dir and +Z near up_hint."""
    fwd = Vector(fwd_dir).normalized()
    uh = Vector(up_hint).normalized()
    if abs(fwd.dot(uh)) > 0.985:
        uh = Vector((1.0, 0.0, 0.0)) if abs(fwd.x) < 0.8 else Vector((0.0, 1.0, 0.0))
    side = fwd.cross(uh).normalized()
    up = side.cross(fwd).normalized()
    m = Matrix((
        (side.x, fwd.x, up.x, center[0]),
        (side.y, fwd.y, up.y, center[1]),
        (side.z, fwd.z, up.z, center[2]),
        (0.0,    0.0,   0.0,  1.0),
    ))
    if m.to_3x3().determinant() < 0.0:
        side = -side
        m = Matrix((
            (side.x, fwd.x, up.x, center[0]),
            (side.y, fwd.y, up.y, center[1]),
            (side.z, fwd.z, up.z, center[2]),
            (0.0,    0.0,   0.0,  1.0),
        ))
    return m


def append_beveled_quad_slab(bm, p0, p1, p2, p3, thickness, bevel=0.016, segs=2, mat_idx=0):
    """
    Create a 100% solid watertight beveled 3D panel slab from 4 convex coplanar corner points,
    extruded symmetrically by +/- thickness*0.5 along the quad normal.
    """
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    n = (v1 - v0).cross(v2 - v0) + (v2 - v0).cross(v3 - v0)
    if n.length < 1e-6:
        return
    n.normalize()
    ht = thickness * 0.5
    tmp = bmesh.new()
    bot = [tmp.verts.new(v - n * ht) for v in (v0, v1, v2, v3)]
    top = [tmp.verts.new(v + n * ht) for v in (v0, v1, v2, v3)]
    try:
        tmp.faces.new(tuple(reversed(bot)))
    except ValueError:
        pass
    try:
        tmp.faces.new(tuple(top))
    except ValueError:
        pass
    for i in range(4):
        inext = (i + 1) % 4
        try:
            tmp.faces.new((bot[i], bot[inext], top[inext], top[i]))
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel > 1e-4 and len(tmp.edges) > 0:
        min_e = min((e.verts[0].co - e.verts[1].co).length for e in tmp.edges)
        bw = min(bevel, min_e * 0.30, thickness * 0.34)
        if bw > 1e-4:
            bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bw, segments=segs, affect="EDGES", clamp_overlap=True)
    copy_bm(tmp, bm, mat_idx)
    tmp.free()


def append_beveled_rail(bm, p0, p1, width, height, up_hint=(0.0, 0.0, 1.0), bevel=0.015, segs=2, extend=0.0, mat_idx=0):
    """Build a crisp beveled rectangular armor frame rail or structural rib from p0 to p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    d = dv / length
    v0 = v0 - d * extend
    v1 = v1 + d * extend
    tot_len = length + 2.0 * extend
    mid = (v0 + v1) * 0.5
    m = make_basis_matrix(mid, d, up_hint=up_hint)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    for v in tmp.verts:
        v.co.x *= width
        v.co.y *= tot_len
        v.co.z *= height
    bw = min(bevel, min(width, tot_len, height) * 0.34)
    if bw > 1e-4:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bw, segments=segs, affect="EDGES", clamp_overlap=True)
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    copy_bm(tmp, bm, mat_idx)
    tmp.free()


def append_cooling_louver_bank(bm_frame, bm_slat, center, count, bank_len, slat_width, slat_depth, dir_vec=(0.0, 1.0, 0.0), out_normal=(1.0, 0.0, 0.0)):
    """Add a recessed armored cooling louver frame with angled beveled heat-sink slats."""
    c = Vector(center)
    d = Vector(dir_vec).normalized()
    n = Vector(out_normal).normalized()
    side = d.cross(n).normalized()
    n = side.cross(d).normalized()
    # Recessed surround bezel bars
    hl = bank_len * 0.5
    hw = slat_width * 0.5
    bezel_t = max(0.03, slat_width * 0.12)
    append_beveled_rail(bm_frame, c - d * hl - side * hw, c + d * hl - side * hw, bezel_t, slat_depth * 0.9, up_hint=n, bevel=0.008, extend=bezel_t * 0.4)
    append_beveled_rail(bm_frame, c - d * hl + side * hw, c + d * hl + side * hw, bezel_t, slat_depth * 0.9, up_hint=n, bevel=0.008, extend=bezel_t * 0.4)
    append_beveled_rail(bm_frame, c - d * hl - side * hw, c - d * hl + side * hw, bezel_t, slat_depth * 0.9, up_hint=n, bevel=0.008, extend=bezel_t * 0.4)
    append_beveled_rail(bm_frame, c + d * hl - side * hw, c + d * hl + side * hw, bezel_t, slat_depth * 0.9, up_hint=n, bevel=0.008, extend=bezel_t * 0.4)
    # Tilted cooling slats
    pitch = bank_len / max(count + 1, 2)
    tilt_up = (n * 0.82 + d * 0.57).normalized()
    for i in range(count):
        t = -hl + pitch * (i + 1)
        sc = c + d * t
        append_beveled_rail(
            bm_slat,
            sc - side * (hw - bezel_t * 0.3),
            sc + side * (hw - bezel_t * 0.3),
            pitch * 0.48,
            slat_depth * 0.52,
            up_hint=tilt_up,
            bevel=0.006,
            segs=1,
        )


def append_ribbed_pylon(bm_hull, bm_mech, p0, p1, w0, h0, w1, h1, rib_count=4, up_hint=(0.0, 0.0, 1.0), add_pipes=True):
    """Build a heavy tapered beveled octagonal TIE wing pylon with raised structural ribs and fuel conduits."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    d = dv / length
    m0 = make_basis_matrix(v0, d, up_hint=up_hint)
    side = Vector((m0[0][0], m0[1][0], m0[2][0]))
    up = Vector((m0[0][2], m0[1][2], m0[2][2]))

    # Main tapered octagonal beveled core loft
    rings = []
    stations = [0.0, 0.06, 0.94, 1.0]
    for st in stations:
        rad_s = 0.94 if (st == 0.0 or st == 1.0) else 1.0
        w = (w0 + (w1 - w0) * st) * rad_s
        h = (h0 + (h1 - h0) * st) * rad_s
        pt = v0 + d * (length * st)
        ring = []
        for k in range(16):
            ang = (2.0 * math.pi * k) / 16.0
            ca, sa = math.cos(ang), math.sin(ang)
            sx = math.copysign(abs(ca) ** 0.68, ca)
            sz = math.copysign(abs(sa) ** 0.68, sa)
            ring.append(pt + side * (sx * w) + up * (sz * h))
        rings.append(ring)
    lib.add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # Bolted root & outer flange collars + intermediate structural ribs
    for idx in range(rib_count + 2):
        frac = idx / float(rib_count + 1)
        if idx == 0:
            frac = 0.05
            scale_r = 1.20
            rib_t = max(0.09, length * 0.075)
        elif idx == rib_count + 1:
            frac = 0.95
            scale_r = 1.18
            rib_t = max(0.09, length * 0.075)
        else:
            scale_r = 1.11
            rib_t = max(0.06, length * 0.045)
        w = (w0 + (w1 - w0) * frac) * scale_r
        h = (h0 + (h1 - h0) * frac) * scale_r
        c = v0 + d * (length * frac)
        append_beveled_rail(bm_hull, c - d * (rib_t * 0.5), c + d * (rib_t * 0.5), w * 2.0, h * 2.0, up_hint=up, bevel=0.022, segs=2)

    # External gunmetal power/fuel conduit pipes running along upper and lower flanks
    if add_pipes:
        for sz in (-1.0, 1.0):
            for sx in (-0.42, 0.42):
                pa = v0 + d * (length * 0.04) + side * (sx * w0) + up * (sz * (h0 * 1.06))
                pb = v0 + d * (length * 0.96) + side * (sx * w1) + up * (sz * (h1 * 1.06))
                lib.append_cylinder(bm_mech, pa, pb, min(w0, h0) * 0.13, min(w1, h1) * 0.12, segs=24)


def append_beveled_ring(bm, center, r_in, r_out, y0, y1, segs=32, mat_idx=0):
    """Build a 100% solid watertight chamfered circular ring around the Y axis (leaves center hole open)."""
    cx, cy, cz = center
    ya = min(y0, y1)
    yb = max(y0, y1)
    b = min((r_out - r_in) * 0.22, (yb - ya) * 0.22)
    sec = [
        (r_in, ya + b),
        (r_in + b, ya),
        (r_out - b, ya),
        (r_out, ya + b),
        (r_out, yb - b),
        (r_out - b, yb),
        (r_in + b, yb),
        (r_in, yb - b),
    ]
    tmp = bmesh.new()
    slices = []
    for i in range(segs):
        ang = (2.0 * math.pi * i) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        sl = [tmp.verts.new((cx + ca * r, cy + y, cz + sa * r)) for r, y in sec]
        slices.append(sl)
    ns = len(sec)
    for i in range(segs):
        inext = (i + 1) % segs
        s0 = slices[i]
        s1 = slices[inext]
        for j in range(ns):
            jn = (j + 1) % ns
            try:
                tmp.faces.new((s0[j], s1[j], s1[jn], s0[jn]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    copy_bm(tmp, bm, mat_idx)
    tmp.free()


def place_turbine(bm_mech, bm_glow, engine_pts, center, radius, length=0.75, dir_vec=(0.0, 1.0, 0.0), vane_count=10):
    """Build a multi-ringed turbine thruster nozzle and record its exact world-space rear exit face."""
    lib.add_turbine_nozzle(bm_mech, bm_glow, center, radius, length=length, dir_vec=dir_vec, vane_count=vane_count)
    d = Vector(dir_vec).normalized()
    engine_pts.append(Vector(center) + d * (length * 0.50))


def build_tie_cockpit_ball(
    bm_hull,
    bm_trim,
    bm_mech,
    bm_glass,
    bm_em,
    center=(0.0, 0.0, 0.0),
    radius=1.18,
    elongate_y=1.0,
    add_chin_blisters=True,
    add_dorsal_hatch=True,
    add_aft_block=False,
):
    """
    Build a film-reference Sienar TIE spherical cockpit pod with:
      - Watertight hollowed 36-seg outer+inner sphere shell (real open front viewport aperture!),
      - Visible cockpit interior (bucket seat, TIE pilot helmet + breathing hoses, control yoke, glowing HUD dash),
      - Curved EXT_CanopyGlass spherical dome,
      - Iconic beveled 8-spoke octagonal viewport bezel with perimeter fastener lugs,
      - Dorsal circular 8-slot pilot entry hatch + exterior armor bands, sensor dome, and conduits.
    """
    cx, cy, cz = center
    R = radius
    ey = elongate_y
    segs = 36

    # 1. Watertight hollowed outer+inner cockpit sphere revolved around Y axis
    profile = [
        # Inner dark cockpit cavity rear bulkhead -> side wall -> front viewport throat
        (0.54 * R * ey, 0.08 * R),
        (0.50 * R * ey, 0.42 * R),
        (0.34 * R * ey, 0.72 * R),
        (0.04 * R * ey, 0.84 * R),
        (-0.40 * R * ey, 0.80 * R),
        (-0.72 * R * ey, 0.62 * R),
        (-0.80 * R * ey, 0.53 * R),
        # Beveled front viewport rim transition
        (-0.838 * R * ey, 0.546 * R),
    ]
    for deg in (38, 44, 52, 62, 74, 86, 98, 112, 126, 140, 154, 166, 175):
        rad_a = math.radians(deg)
        profile.append((-math.cos(rad_a) * R * ey, math.sin(rad_a) * R))

    rings = []
    for y_off, rad_r in profile:
        ring = []
        for i in range(segs):
            ang = (2.0 * math.pi * i) / segs
            ring.append((cx + math.cos(ang) * rad_r, cy + y_off, cz + math.sin(ang) * rad_r))
        rings.append(ring)
    lib.add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # 2. Visible Recessed TIE Cockpit Interior (clearly seen through EXT_CanopyGlass!)
    # Dark interior cockpit liner floor & side consoles
    lib.append_beveled_box(bm_mech, (cx, cy - 0.08 * R * ey, cz - 0.54 * R), (R * 0.96, R * 0.94 * ey, R * 0.16), bevel=0.03)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_mech, (cx + sx * 0.52 * R, cy - 0.16 * R * ey, cz - 0.24 * R), (R * 0.22, R * 0.72 * ey, R * 0.36), bevel=0.025, rot_euler=(0.0, sx * 0.18, 0.0))
    # Pilot high-backed bucket seat + side bolsters + headrest
    lib.append_beveled_box(bm_mech, (cx, cy + 0.20 * R * ey, cz - 0.08 * R), (R * 0.52, R * 0.16 * ey, R * 0.72), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
    lib.append_beveled_box(bm_mech, (cx, cy + 0.26 * R * ey, cz + 0.32 * R), (R * 0.36, R * 0.14 * ey, R * 0.24), bevel=0.035)
    # TIE Pilot torso, chest life-support box, smooth helmet, faceplate & twin breathing hoses
    lib.append_beveled_box(bm_mech, (cx, cy + 0.06 * R * ey, cz - 0.22 * R), (R * 0.42, R * 0.24 * ey, R * 0.42), bevel=0.05)
    lib.append_beveled_box(bm_mech, (cx, cy - 0.07 * R * ey, cz - 0.16 * R), (R * 0.22, R * 0.10 * ey, R * 0.22), bevel=0.02)
    lib.append_beveled_box(bm_em, (cx, cy - 0.13 * R * ey, cz - 0.14 * R), (R * 0.12, R * 0.03 * ey, R * 0.05), bevel=0.006)
    # Pilot helmet dome + angled lower breathing mask
    lib.append_sphere(bm_mech, (cx, cy + 0.02 * R * ey, cz + 0.15 * R), R * 0.20, R * 0.22 * ey, R * 0.21, segs=24, rings=14)
    lib.append_beveled_box(bm_mech, (cx, cy - 0.14 * R * ey, cz + 0.08 * R), (R * 0.18, R * 0.14 * ey, R * 0.14), bevel=0.03, rot_euler=(0.35, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        # Twin breathing hoses from helmet mask down to chest box
        h0 = (cx + sx * 0.10 * R, cy - 0.14 * R * ey, cz + 0.05 * R)
        h1 = (cx + sx * 0.15 * R, cy - 0.14 * R * ey, cz - 0.06 * R)
        h2 = (cx + sx * 0.08 * R, cy - 0.10 * R * ey, cz - 0.15 * R)
        lib.append_cylinder(bm_mech, h0, h1, R * 0.028, R * 0.026, segs=24)
        lib.append_cylinder(bm_mech, h1, h2, R * 0.026, R * 0.028, segs=24)
    # Forward slanted targeting computer console + dual control yoke + glowing MFD screen
    lib.append_beveled_box(bm_mech, (cx, cy - 0.46 * R * ey, cz - 0.28 * R), (R * 0.66, R * 0.30 * ey, R * 0.28), bevel=0.03, rot_euler=(0.34, 0.0, 0.0))
    lib.append_beveled_box(bm_em, (cx, cy - 0.37 * R * ey, cz - 0.18 * R), (R * 0.46, R * 0.04 * ey, R * 0.14), bevel=0.008, rot_euler=(0.38, 0.0, 0.0))
    # Glowing targeting reticle hood right below center sightline
    lib.append_beveled_box(bm_em, (cx, cy - 0.48 * R * ey, cz - 0.04 * R), (R * 0.16, R * 0.03 * ey, R * 0.08), bevel=0.005, rot_euler=(0.15, 0.0, 0.0))
    # Twin flight control yoke grips
    lib.append_cylinder(bm_mech, (cx - 0.18 * R, cy - 0.32 * R * ey, cz - 0.20 * R), (cx + 0.18 * R, cy - 0.32 * R * ey, cz - 0.20 * R), R * 0.022, R * 0.022, segs=24)
    for sx in (-0.18, 0.18):
        lib.append_cylinder(bm_mech, (cx + sx * R, cy - 0.32 * R * ey, cz - 0.24 * R), (cx + sx * R, cy - 0.30 * R * ey, cz - 0.08 * R), R * 0.026, R * 0.022, segs=24)

    # 3. Curved Spherical EXT_CanopyGlass Dome Closing the Front Viewport
    glass_rings = []
    for deg in (34.0, 27.0, 20.0, 13.0, 6.5, 2.0):
        rad_a = math.radians(deg)
        yg = cy - math.cos(rad_a) * R * 0.975 * ey
        rg = math.sin(rad_a) * R * 0.975
        ring = []
        for i in range(32):
            ang = (2.0 * math.pi * i) / 32.0
            ring.append((cx + math.cos(ang) * rg, yg, cz + math.sin(ang) * rg))
        glass_rings.append(ring)
    lib.add_loft(bm_glass, glass_rings, cap_start=False, cap_end=True)

    # 4. Iconic Sienar Beveled 8-Spoke Octagonal Viewport Frame
    def sphere_pt(theta_deg, phi_deg, r_scale=1.015):
        th = math.radians(theta_deg)
        ph = math.radians(phi_deg)
        return Vector((
            cx + math.sin(th) * math.cos(ph) * R * r_scale,
            cy - math.cos(th) * R * r_scale * ey,
            cz + math.sin(th) * math.sin(ph) * R * r_scale,
        ))

    outer_pts = [sphere_pt(33.5, 22.5 + 45.0 * k, 1.018) for k in range(8)]
    mid_pts = [sphere_pt(23.5, 22.5 + 45.0 * k, 1.016) for k in range(8)]
    inner_pts = [sphere_pt(13.2, 22.5 + 45.0 * k, 1.014) for k in range(8)]

    # Outer stepped watertight circular collar ring seated cleanly on sphere (open center!)
    append_beveled_ring(
        bm_trim,
        (cx, cy, cz),
        R * 0.548,
        R * 0.655,
        -0.855 * R * ey,
        -0.770 * R * ey,
        segs=32,
    )
    # 8 outer octagonal beveled bezel rails + 8 inner octagonal hub rails + 8 curved radial spokes
    for k in range(8):
        kn = (k + 1) % 8
        out_mid_n = ((outer_pts[k] + outer_pts[kn]) * 0.5 - Vector(center)).normalized()
        in_mid_n = ((inner_pts[k] + inner_pts[kn]) * 0.5 - Vector(center)).normalized()
        sp_n1 = (mid_pts[k] - Vector(center)).normalized()
        # Outer octagon thick beveled rail
        append_beveled_rail(bm_trim, outer_pts[k], outer_pts[kn], R * 0.105, R * 0.085, up_hint=out_mid_n, bevel=R * 0.018, extend=R * 0.032)
        # Inner octagon crisp beveled hub rail
        append_beveled_rail(bm_trim, inner_pts[k], inner_pts[kn], R * 0.052, R * 0.048, up_hint=in_mid_n, bevel=R * 0.010, extend=R * 0.018)
        # Curved 2-segment radial spoke hugging the EXT_CanopyGlass dome
        append_beveled_rail(bm_trim, inner_pts[k], mid_pts[k], R * 0.044, R * 0.044, up_hint=sp_n1, bevel=R * 0.008, extend=R * 0.012)
        append_beveled_rail(bm_trim, mid_pts[k], outer_pts[k], R * 0.048, R * 0.046, up_hint=sp_n1, bevel=R * 0.008, extend=R * 0.014)
        # Fastener bolt boss at each outer octagon corner
        p_lug_in = sphere_pt(35.0, 22.5 + 45.0 * k, 0.99)
        p_lug_out = sphere_pt(35.0, 22.5 + 45.0 * k, 1.055)
        lib.append_cylinder(bm_mech, p_lug_in, p_lug_out, R * 0.036, R * 0.030, segs=24, bevel=R * 0.006)

    # 5. Dorsal Circular 8-Slot Pilot Entry Hatch (top +Z of cockpit ball)
    if add_dorsal_hatch:
        hz = cz + R * 0.94
        hy = cy + 0.05 * R * ey
        # Stepped outer hatch ring
        lib.append_cylinder(bm_trim, (cx, hy, hz - R * 0.04), (cx, hy, hz + R * 0.095), R * 0.44, R * 0.39, segs=32, bevel=R * 0.022)
        # Recessed dark hatch interior plate + smoked glass viewport disc underneath 8 spokes
        lib.append_cylinder(bm_mech, (cx, hy, hz + R * 0.06), (cx, hy, hz + R * 0.095), R * 0.32, R * 0.32, segs=32)
        lib.append_cylinder(bm_glass, (cx, hy, hz + R * 0.095), (cx, hy, hz + R * 0.112), R * 0.31, R * 0.31, segs=32)
        # Center hatch hub + 8 radial beveled hatch spokes (creates iconic 8 dorsal wedge slots)
        lib.append_cylinder(bm_trim, (cx, hy, hz + R * 0.09), (cx, hy, hz + R * 0.135), R * 0.11, R * 0.095, segs=24, bevel=R * 0.012)
        for k in range(8):
            ang = math.radians(22.5 + 45.0 * k)
            p_a = (cx + math.cos(ang) * R * 0.09, hy + math.sin(ang) * R * 0.09, hz + R * 0.116)
            p_b = (cx + math.cos(ang) * R * 0.38, hy + math.sin(ang) * R * 0.38, hz + R * 0.106)
            append_beveled_rail(bm_trim, p_a, p_b, R * 0.038, R * 0.032, up_hint=(0.0, 0.0, 1.0), bevel=R * 0.006)
        # Aft hatch hinge block & forward latch handle
        lib.append_beveled_box(bm_mech, (cx, hy + R * 0.40, hz + R * 0.04), (R * 0.22, R * 0.12, R * 0.10), bevel=0.015)
        lib.append_beveled_box(bm_mech, (cx, hy - R * 0.40, hz + R * 0.04), (R * 0.16, R * 0.09, R * 0.08), bevel=0.012)

    # 6. Exterior Equatorial Panel Bands, Cheek Armor Ribs & Ventral Sensor Suite
    # Twin meridional upper armor seam strips flanking the dorsal hatch
    for sx in (-1.0, 1.0):
        for deg0, deg1 in ((46, 72), (72, 102), (102, 132)):
            pa = sphere_pt(deg0, 90.0 - sx * 42.0, 1.012)
            pb = sphere_pt(deg1, 90.0 - sx * 42.0, 1.012)
            n_m = ((pa + pb) * 0.5 - Vector(center)).normalized()
            append_beveled_rail(bm_trim, pa, pb, R * 0.085, R * 0.042, up_hint=n_m, bevel=R * 0.009, extend=R * 0.01)
        # External curved sensor conduit on lower aft cheek
        c0 = sphere_pt(105, -35.0 if sx > 0 else 215.0, 1.02)
        c1 = sphere_pt(138, -28.0 if sx > 0 else 208.0, 1.02)
        lib.append_cylinder(bm_mech, c0, c1, R * 0.032, R * 0.030, segs=24)

    # Ventral docking ring & armored sensor dome
    lib.append_cylinder(bm_trim, (cx, cy + 0.04 * R * ey, cz - R * 0.92), (cx, cy + 0.04 * R * ey, cz - R * 1.05), R * 0.40, R * 0.34, segs=32, bevel=R * 0.02)
    lib.append_cylinder(bm_mech, (cx, cy + 0.04 * R * ey, cz - R * 1.04), (cx, cy + 0.04 * R * ey, cz - R * 1.10), R * 0.22, R * 0.18, segs=24, bevel=R * 0.01)

    # Optional chin sensor pod & twin Sienar L-s1 chin blaster housings
    if add_chin_blisters:
        lib.append_beveled_box(bm_trim, (cx, cy - 0.62 * R * ey, cz - 0.72 * R), (R * 0.54, R * 0.46 * ey, R * 0.24), bevel=0.035, rot_euler=(0.35, 0.0, 0.0))
        for sx in (-0.19, 0.19):
            p_b0 = (cx + sx * R, cy - 0.72 * R * ey, cz - 0.72 * R)
            p_b1 = (cx + sx * R, cy - 1.06 * R * ey, cz - 0.72 * R)
            lib.append_cylinder(bm_mech, p_b0, p_b1, R * 0.055, R * 0.042, segs=24, bevel=R * 0.008)

    # Optional armored aft Sienar hexagonal ion reactor backing block
    if add_aft_block:
        lib.append_beveled_box(bm_trim, (cx, cy + 0.88 * R * ey, cz), (R * 1.12, R * 0.42 * ey, R * 0.96), bevel=0.06)
        lib.append_beveled_box(bm_mech, (cx, cy + 1.06 * R * ey, cz), (R * 0.96, R * 0.24 * ey, R * 0.78), bevel=0.04)
        # Upper and lower heat-sink radiator fins on aft block
        for sz in (-1.0, 1.0):
            for fx in (-0.34, -0.12, 0.12, 0.34):
                lib.append_beveled_box(bm_mech, (cx + fx * R, cy + 0.96 * R * ey, cz + sz * 0.50 * R), (R * 0.06, R * 0.34 * ey, R * 0.16), bevel=0.012)


# ===========================================================================
# SHIP 1: TIE REAPER (Rogue One / Star Wars Squadrons TIE/rp Attack Lander)
# ===========================================================================

def build_tie_reaper(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Reaper_Root")

    # 2K PBR Materials
    mat_hull = lib.make_pbr_hull_material(
        "MAT_Reaper_Hull",
        base_rgb=(0.25, 0.27, 0.31),
        metallic=0.30,
        roughness=0.50,
        weather=0.45,
        panel_scale=8,
        style="military",
        size=2048,
        seed=101,
    )
    mat_dark = lib.make_pbr_hull_material(
        "MAT_Reaper_Dark",
        base_rgb=(0.14, 0.16, 0.19),
        metallic=0.38,
        roughness=0.44,
        weather=0.40,
        panel_scale=8,
        style="military",
        size=2048,
        seed=107,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MAT_Reaper_Mech",
        base_rgb=(0.18, 0.19, 0.22),
        metallic=0.74,
        roughness=0.34,
        weather=0.35,
        panel_scale=6,
        style="gunmetal",
        size=2048,
        seed=113,
    )
    mat_solar = lib.make_pbr_hull_material(
        "MAT_Reaper_Solar",
        base_rgb=(0.08, 0.10, 0.13),
        metallic=0.30,
        roughness=0.32,
        weather=0.25,
        panel_scale=6,
        style="tie_solar",
        size=2048,
        seed=119,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.10), alpha=0.40)
    mat_glow = lib.make_emissive_material("MAT_Reaper_Glow", rgb=(0.28, 0.84, 1.0), strength=4.8)
    mat_em = lib.make_emissive_material("MAT_Reaper_EmDash", rgb=(1.0, 0.34, 0.14), strength=3.4)

    bm_hull = bmesh.new()
    bm_dark = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_em = bmesh.new()

    engine_pts = []
    cannon_pts = []

    # 1. Wide Armored Beveled Trapezoid Troop-Transport Fuselage Loft (~17.2m hull length)
    # Cross-section stations from forward troop ramp nose (-8.2) to stern engine deck (+7.6)
    def trap_ring(y_pos, w_bot, w_top, z_bot, z_top, z_chine):
        """12-point beveled chamfered trapezoidal military transport cross-section."""
        cb = min(0.20, w_bot * 0.12)
        ct = min(0.18, w_top * 0.12)
        return [
            (w_bot - cb, y_pos, z_bot),
            (w_bot,      y_pos, z_bot + cb * 0.7),
            (w_bot * 1.03, y_pos, z_chine),
            (w_top + ct * 0.5, y_pos, z_top - ct * 0.65),
            (w_top - ct, y_pos, z_top),
            (-w_top + ct, y_pos, z_top),
            (-w_top - ct * 0.5, y_pos, z_top - ct * 0.65),
            (-w_bot * 1.03, y_pos, z_chine),
            (-w_bot,     y_pos, z_bot + cb * 0.7),
            (-w_bot + cb, y_pos, z_bot),
        ]

    hull_stations = [
        # Stepped armored troop ramp prow
        (-8.20, 1.25, 0.95, -0.62, -0.05, -0.35),
        (-7.45, 1.68, 1.32, -1.05,  0.18, -0.42),
        (-5.90, 1.98, 1.56, -1.28,  0.42, -0.40),
        # Keep forward bridge deck flat at Z=0.44 all the way behind the pilots so cockpit bay is 100% unobstructed!
        (-3.25, 2.16, 1.66, -1.32,  0.44, -0.32),
        (-2.95, 2.18, 1.68, -1.32,  1.30, -0.25),
        (-0.80, 2.26, 1.72, -1.32,  1.38, -0.18),
        (2.60,  2.22, 1.68, -1.28,  1.36, -0.15),
        (5.40,  2.00, 1.52, -1.16,  1.22, -0.12),
        (7.10,  1.78, 1.38, -0.96,  1.04, -0.05),
        (7.85,  1.52, 1.18, -0.78,  0.86,  0.00),
    ]
    lib.add_loft(bm_hull, [trap_ring(*s) for s in hull_stations], cap_start=True, cap_end=True)

    # Stepped Armored Front Troop Ramp Chin & Bumper Rams
    lib.append_beveled_box(bm_dark, (0.0, -7.70, -0.52), (2.45, 1.55, 0.42), bevel=0.06, rot_euler=(0.30, 0.0, 0.0))
    lib.append_beveled_box(bm_dark, (0.0, -6.55, -1.12), (2.95, 2.10, 0.32), bevel=0.05, rot_euler=(0.10, 0.0, 0.0))
    # Heavy vertical assault ramp ribs & hydraulic hinge latches
    for rx in (-0.95, -0.32, 0.32, 0.95):
        lib.append_beveled_box(bm_mech, (rx, -7.85, -0.45), (0.14, 1.35, 0.16), bevel=0.025, rot_euler=(0.30, 0.0, 0.0))
    # Nose glacis top armor plates & forward sensor array blister
    lib.append_beveled_box(bm_dark, (0.0, -6.45, 0.32), (2.55, 2.10, 0.22), bevel=0.05, rot_euler=(0.14, 0.0, 0.0))
    lib.append_beveled_box(bm_mech, (0.0, -7.30, 0.24), (1.10, 0.65, 0.20), bevel=0.03, rot_euler=(0.16, 0.0, 0.0))

    # Side Reactive Armor Plates, Cheek Sponsons & Wing-Root Fairings
    for sx in (-1.0, 1.0):
        # Forward cheek glacis armor block
        lib.append_beveled_box(bm_dark, (sx * 1.98, -4.60, -0.30), (0.48, 3.20, 1.18), bevel=0.06, rot_euler=(0.0, sx * 0.14, sx * -0.05))
        # Mid-hull heavy armored troop compartment skirt plates (3 staggered slabs)
        for idx, py in enumerate((-1.40, 1.15, 3.65)):
            lib.append_beveled_box(bm_dark if idx % 2 == 0 else bm_hull, (sx * 2.24, py, -0.22), (0.34, 2.30, 1.24), bevel=0.05, rot_euler=(0.0, sx * 0.08, 0.0))
        # Heavy cylindrical/octagonal wing-hinge sponson boss at exact WingLeft/WingRight root
        lib.append_beveled_box(bm_dark, (sx * 2.15, 0.45, 0.15), (0.65, 4.40, 0.88), bevel=0.08)
        lib.append_cylinder(bm_mech, (sx * 1.95, -1.65, 0.15), (sx * 1.95, 2.55, 0.15), 0.34, 0.34, segs=28, bevel=0.03)
        # Upper flank recessed cooling louver banks (fore and aft of wing root)
        append_cooling_louver_bank(bm_dark, bm_mech, (sx * 1.88, -1.55, 0.86), 6, 2.10, 0.56, 0.14, dir_vec=(0.0, 1.0, 0.0), out_normal=(sx * 0.86, 0.0, 0.51))
        append_cooling_louver_bank(bm_dark, bm_mech, (sx * 1.80, 3.65, 0.78), 7, 2.55, 0.56, 0.14, dir_vec=(0.0, 1.0, 0.0), out_normal=(sx * 0.86, 0.0, 0.51))
        # External high-pressure hydraulic/fuel conduit pipes along upper hull shoulder
        lib.append_cylinder(bm_mech, (sx * 1.56, -2.50, 1.22), (sx * 1.42, 6.20, 1.05), 0.065, 0.060, segs=24)
        lib.append_cylinder(bm_mech, (sx * 1.72, -2.20, 1.08), (sx * 1.58, 5.80, 0.92), 0.050, 0.048, segs=24)
        # Armored chin cannon mount pods
        lib.append_beveled_box(bm_dark, (sx * 1.48, -5.35, -0.82), (0.62, 1.55, 0.54), bevel=0.05)

    # Ventral Death-Trooper Assault Bay Doors & Keel Armor
    lib.append_beveled_box(bm_dark, (0.0, 0.65, -1.36), (2.85, 6.40, 0.24), bevel=0.05)
    for sx in (-0.75, 0.75):
        lib.append_beveled_box(bm_mech, (sx, 0.65, -1.46), (1.15, 5.40, 0.12), bevel=0.025)
    lib.append_beveled_box(bm_dark, (0.0, 5.40, -1.16), (2.20, 2.40, 0.28), bevel=0.05, rot_euler=(-0.14, 0.0, 0.0))

    # 2. Recessed Forward Cockpit Viewport Bay + Dual Crew Interior + Beveled Mullions + EXT_CanopyGlass
    # Armored cockpit brow roof & flanking cheek hoods forming a real recessed bridge cavity
    lib.append_beveled_box(bm_dark, (0.0, -3.70, 1.34), (2.68, 2.25, 0.24), bevel=0.05, rot_euler=(0.12, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_dark, (sx * 1.44, -4.15, 0.88), (0.36, 2.45, 0.96), bevel=0.05, rot_euler=(0.0, sx * 0.22, sx * -0.10))
    # Dark interior bridge tub floor, rear bulkhead, dual pilot+copilot seats, helmets, yokes & wide tactical dash
    lib.append_beveled_box(bm_mech, (0.0, -4.10, 0.42), (2.40, 2.05, 0.16), bevel=0.03)
    lib.append_beveled_box(bm_mech, (0.0, -3.10, 0.86), (2.35, 0.20, 0.84), bevel=0.03)
    for sx in (-0.56, 0.56):
        # Pilot & copilot seats
        lib.append_beveled_box(bm_mech, (sx, -3.55, 0.78), (0.58, 0.20, 0.66), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
        lib.append_beveled_box(bm_mech, (sx, -3.48, 1.12), (0.38, 0.15, 0.22), bevel=0.03)
        # Pilot torso & TIE pilot helmet silhouette
        lib.append_beveled_box(bm_mech, (sx, -3.72, 0.68), (0.44, 0.26, 0.36), bevel=0.04)
        lib.append_sphere(bm_mech, (sx, -3.76, 1.00), 0.19, 0.21, 0.20, segs=24, rings=14)
        # Flight control yoke
        lib.append_cylinder(bm_mech, (sx - 0.16, -4.22, 0.66), (sx + 0.16, -4.22, 0.66), 0.025, 0.025, segs=24)
    # Slanted bridge MFD instrument console + glowing orange-red tactical HUD strips
    lib.append_beveled_box(bm_mech, (0.0, -4.65, 0.60), (2.15, 0.56, 0.34), bevel=0.04, rot_euler=(0.35, 0.0, 0.0))
    lib.append_beveled_box(bm_em, (0.0, -4.52, 0.74), (1.76, 0.06, 0.14), bevel=0.01, rot_euler=(0.38, 0.0, 0.0))
    for sx in (-0.56, 0.56):
        lib.append_beveled_box(bm_em, (sx, -4.68, 0.86), (0.32, 0.03, 0.09), bevel=0.008, rot_euler=(0.20, 0.0, 0.0))

    # Multi-pane sloped EXT_CanopyGlass windscreen (center pane + port/starboard angled wrap panes)
    # Lower sill at Y=-5.25..4.85, Z=0.46; Upper brow at Y=-4.55..4.05, Z=1.28
    g_c_bl = (0.76, -5.24, 0.48)
    g_c_br = (-0.76, -5.24, 0.48)
    g_c_tl = (0.66, -4.54, 1.24)
    g_c_tr = (-0.66, -4.54, 1.24)
    g_l_bo = (1.36, -4.65, 0.50)
    g_l_to = (1.18, -3.95, 1.22)
    g_r_bo = (-1.36, -4.65, 0.50)
    g_r_to = (-1.18, -3.95, 1.22)

    # Connected convex 3-pane sloped EXT_CanopyGlass wrap windscreen (shared edge verts for outward normals)
    v_c_bl = bm_glass.verts.new(Vector(g_c_bl))
    v_c_br = bm_glass.verts.new(Vector(g_c_br))
    v_c_tl = bm_glass.verts.new(Vector(g_c_tl))
    v_c_tr = bm_glass.verts.new(Vector(g_c_tr))
    v_l_bo = bm_glass.verts.new(Vector(g_l_bo))
    v_l_to = bm_glass.verts.new(Vector(g_l_to))
    v_r_bo = bm_glass.verts.new(Vector(g_r_bo))
    v_r_to = bm_glass.verts.new(Vector(g_r_to))
    for vlist in (
        (v_c_br, v_c_bl, v_c_tl, v_c_tr),
        (v_c_bl, v_l_bo, v_l_to, v_c_tl),
        (v_r_bo, v_c_br, v_c_tr, v_r_to),
    ):
        try:
            bm_glass.faces.new(vlist)
        except ValueError:
            pass

    # Heavy beveled mullions framing every pane of the cockpit bay
    mullions = [
        (g_c_br, g_c_bl), (g_c_tr, g_c_tl),
        (g_c_bl, g_l_bo), (g_c_tl, g_l_to),
        (g_r_bo, g_c_br), (g_r_to, g_c_tr),
        (g_c_bl, g_c_tl), (g_c_br, g_c_tr),
        (g_l_bo, g_l_to), (g_r_bo, g_r_to),
        ((0.0, -5.24, 0.48), (0.0, -4.54, 1.24)),
    ]
    for pa, pb in mullions:
        append_beveled_rail(bm_dark, pa, pb, 0.11, 0.11, up_hint=(0.0, -0.5, 0.85), bevel=0.02, extend=0.04)

    # 3. Iconic Dorsal Sensor Spine & Swept Communications / EW Jamming Fin
    lib.append_beveled_box(bm_dark, (0.0, 1.30, 1.56), (1.28, 8.20, 0.42), bevel=0.07)
    lib.append_beveled_box(bm_hull, (0.0, 1.65, 1.82), (0.86, 6.40, 0.28), bevel=0.05)
    # Stepped swept dorsal comms fin (Rogue One signature silhouette!)
    fin_poly = [
        (-1.40, 1.82),
        (4.65,  1.82),
        (5.55,  2.95),
        (3.85,  3.18),
        (0.45,  2.65),
    ]
    lib.append_prism_extrude(bm_dark, fin_poly, -0.18, 0.18, bevel=0.04, segs=2, axis="X")
    # Reinforced armor side plates & sensor blades on dorsal fin
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_hull, (sx * 0.22, 2.75, 2.38), (0.10, 3.20, 0.48), bevel=0.025)
    lib.append_beveled_box(bm_mech, (0.0, 4.75, 3.06), (0.14, 1.45, 0.26), bevel=0.025)
    lib.append_beveled_box(bm_em, (0.0, 5.48, 2.98), (0.10, 0.12, 0.14), bevel=0.01)
    # Forward EW sensor blade antenna ahead of dorsal fin
    lib.append_cylinder(bm_mech, (0.0, -1.75, 1.72), (0.0, -2.55, 2.42), 0.055, 0.032, segs=24)

    # 4. Aft Engine Housing, 2 Recessed Turbine Exhausts & Rear Defensive Turret Mount
    for sx in (-1.05, 1.05):
        # Armored engine nacelle shroud framing each turbine
        lib.append_beveled_box(bm_dark, (sx, 7.15, 0.08), (1.32, 1.55, 1.38), bevel=0.08)
        place_turbine(bm_mech, bm_glow, engine_pts, (sx, 7.62, 0.08), radius=0.58, length=1.12, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
    # Central vertical stern divider spine between the two turbines
    lib.append_beveled_box(bm_hull, (0.0, 7.50, 0.08), (0.44, 1.45, 1.46), bevel=0.05)

    # Rear defensive turret mount (rotating cupola + gimbaled twin rear blaster barrels pointing +Y)
    lib.append_cylinder(bm_dark, (0.0, 6.70, 1.08), (0.0, 6.70, 1.42), 0.52, 0.42, segs=28, bevel=0.03)
    lib.append_sphere(bm_mech, (0.0, 6.88, 1.44), 0.34, 0.36, 0.28, segs=24, rings=14)
    for sx in (-0.14, 0.14):
        lib.append_cylinder(bm_mech, (sx, 7.05, 1.44), (sx, 8.20, 1.44), 0.048, 0.034, segs=24, bevel=0.008)
    rear_turret_pt = Vector((0.0, 8.24, 1.44))

    # 5. 2 Heavy Chin-Mounted Multi-Stage Laser Cannons
    for sx in (-1.48, 1.48):
        tip = lib.add_laser_cannon(bm_mech, (sx, -5.85, -0.82), length=2.68, radius=0.108, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tip)

    # Finalize core fuselage meshes
    lib.make_mesh_object("Reaper_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.16, smooth_deg=34.0)
    lib.make_mesh_object("Reaper_DarkArmor", bm_dark, mat=mat_dark, parent=root, uv_scale=0.18, smooth_deg=32.0)
    lib.make_mesh_object("Reaper_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.30, smooth_deg=36.0)
    lib.make_mesh_object("Reaper_CanopyGlass", bm_glass, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    lib.make_mesh_object("Reaper_EngineGlow", bm_glow, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=40.0)
    lib.make_mesh_object("Reaper_Emissive", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=35.0)

    # 6. Twin Sweeping Angled Horizontal Striker-Style Segmented Solar Wings (WingLeft / WingRight)
    # Centered at exact wing root hinges so folding works cleanly!
    for side_name, sx in (("WingLeft", 1.0), ("WingRight", -1.0)):
        hinge_loc = (sx * 2.15, 0.45, 0.15)
        w_piv = lib.make_empty(side_name, parent=root, location=hinge_loc)
        bm_wf = bmesh.new()
        bm_ws = bmesh.new()
        bm_wm = bmesh.new()

        # Wing root armored hinge drum + actuator collars right at (0, 0, 0) local
        lib.append_cylinder(bm_wm, (0.0, -1.75, 0.0), (0.0, 2.35, 0.0), 0.30, 0.30, segs=28, bevel=0.025)
        for ay in (-1.20, 0.30, 1.80):
            lib.append_beveled_box(bm_wf, (sx * 0.28, ay, 0.0), (0.64, 0.46, 0.46), bevel=0.04)

        # Inner wing panel corners (local coords, -6 deg gentle downward droop)
        p_in_fl = Vector((sx * 0.08, -2.25,  0.00))
        p_in_rl = Vector((sx * 0.08,  3.25,  0.00))
        p_md_f  = Vector((sx * 2.52, -5.85, -0.26))
        p_md_r  = Vector((sx * 2.52,  3.95, -0.26))
        # Outer segmented Striker dagger blade corners (angled downward -14 deg from mid-hinge!)
        p_out_f = Vector((sx * 4.86, -9.65, -0.84))
        p_out_r = Vector((sx * 4.86, -6.25, -0.84))

        # Normals for rail alignment
        n_in = Vector((sx * 0.10, 0.0, 0.995)).normalized()
        n_out = Vector((sx * 0.24, 0.0, 0.970)).normalized()

        # Inner wing split into 2 recessed 2K tie_solar panels + crisp beveled titanium frames
        p_in_mf = p_in_fl.lerp(p_in_rl, 0.48)
        p_md_m  = p_md_f.lerp(p_md_r, 0.48)
        append_beveled_quad_slab(bm_ws, p_in_fl, p_md_f, p_md_m, p_in_mf, thickness=0.14, bevel=0.015)
        append_beveled_quad_slab(bm_ws, p_in_mf, p_md_m, p_md_r, p_in_rl, thickness=0.14, bevel=0.015)

        # Outer dagger blade split into 2 recessed 2K tie_solar panels
        p_md_om = p_md_f.lerp(p_md_r, 0.36)
        p_out_m = p_out_f.lerp(p_out_r, 0.45)
        append_beveled_quad_slab(bm_ws, p_md_f, p_out_f, p_out_m, p_md_om, thickness=0.12, bevel=0.014)
        append_beveled_quad_slab(bm_ws, p_md_om, p_out_m, p_out_r, p_md_r, thickness=0.12, bevel=0.014)

        # Thick beveled titanium perimeter frame rails (wrapping ALL edges & hinge creases)
        # Inner perimeter
        append_beveled_rail(bm_wf, p_in_fl, p_md_f,  0.34, 0.24, up_hint=n_in, bevel=0.032, extend=0.08)
        append_beveled_rail(bm_wf, p_in_rl, p_md_r,  0.30, 0.22, up_hint=n_in, bevel=0.028, extend=0.08)
        append_beveled_rail(bm_wf, p_in_fl, p_in_rl, 0.32, 0.26, up_hint=n_in, bevel=0.030, extend=0.06)
        # Mid-wing segmented fold seam armored hinge spar + 3 mechanical hinge knuckles
        append_beveled_rail(bm_wf, p_md_f,  p_md_r,  0.36, 0.26, up_hint=n_in, bevel=0.032, extend=0.08)
        for frac in (0.18, 0.50, 0.82):
            hc = p_md_f.lerp(p_md_r, frac)
            lib.append_cylinder(bm_wm, hc - Vector((0, 0.42, 0)), hc + Vector((0, 0.42, 0)), 0.16, 0.16, segs=24, bevel=0.02)
        # Outer dagger perimeter frame rails
        append_beveled_rail(bm_wf, p_md_f,  p_out_f, 0.30, 0.21, up_hint=n_out, bevel=0.028, extend=0.08)
        append_beveled_rail(bm_wf, p_md_r,  p_out_r, 0.28, 0.20, up_hint=n_out, bevel=0.026, extend=0.08)
        append_beveled_rail(bm_wf, p_out_f, p_out_r, 0.28, 0.20, up_hint=n_out, bevel=0.026, extend=0.06)

        # Raised structural interior divider ribs (authentic Striker/Reaper cell layout)
        append_beveled_rail(bm_wf, p_in_mf, p_md_m,  0.16, 0.19, up_hint=n_in,  bevel=0.020)
        append_beveled_rail(bm_wf, p_in_fl.lerp(p_in_rl, 0.24), p_md_f.lerp(p_md_r, 0.24), 0.12, 0.17, up_hint=n_in, bevel=0.016)
        append_beveled_rail(bm_wf, p_in_fl.lerp(p_in_rl, 0.74), p_md_f.lerp(p_md_r, 0.74), 0.12, 0.17, up_hint=n_in, bevel=0.016)
        append_beveled_rail(bm_wf, p_md_om, p_out_m, 0.15, 0.17, up_hint=n_out, bevel=0.018)
        # Longitudinal mid-span stiffening spars
        append_beveled_rail(bm_wf, p_in_fl.lerp(p_md_f, 0.50), p_in_rl.lerp(p_md_r, 0.50), 0.14, 0.18, up_hint=n_in, bevel=0.018)
        append_beveled_rail(bm_wf, p_md_f.lerp(p_out_f, 0.48), p_md_r.lerp(p_out_r, 0.48), 0.13, 0.16, up_hint=n_out, bevel=0.016)
        # Forward dagger tip armored spear cap
        append_beveled_rail(bm_wm, p_out_f, p_out_f + Vector((sx * 0.24, -0.45, -0.05)), 0.18, 0.15, up_hint=n_out, bevel=0.022)

        lib.make_mesh_object(side_name + "_Frame", bm_wf, mat=mat_hull, parent=w_piv, uv_scale=0.18, smooth_deg=32.0)
        lib.make_mesh_object(side_name + "_Solar", bm_ws, mat=mat_solar, parent=w_piv, uv_scale=0.22, smooth_deg=30.0)
        lib.make_mesh_object(side_name + "_Mech", bm_wm, mat=mat_mech, parent=w_piv, uv_scale=0.32, smooth_deg=36.0)

    # 7. Articulated 2-Phase Landing Gear
    lib.build_articulated_landing_gear(
        root,
        mat_hull,
        mat_mech,
        nose_pt=(0.0, -5.65, -1.26),
        left_pt=(1.72, 2.85, -1.26),
        right_pt=(-1.72, 2.85, -1.26),
        ground_z=-3.10,
        pad_scale=1.35,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "tie_reaper.glb")
    out_meta = os.path.join(meta_dir, "tie_reaper.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, rear_turret_pt=rear_turret_pt, meta_out_json=out_meta)


# ===========================================================================
# SHIP 2: FIRST ORDER TIE/se BOMBER (Dual-Pod First Order Heavy Bomber)
# ===========================================================================

def build_fo_tie_bomber(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("FO_TIE_Bomber_Root")

    # 2K PBR Materials (First Order obsidian black, crisp off-white trim/frames, crimson SF accent)
    mat_obsidian = lib.make_pbr_hull_material(
        "MAT_FO_Obsidian",
        base_rgb=(0.09, 0.095, 0.11),
        metallic=0.34,
        roughness=0.36,
        weather=0.22,
        panel_scale=8,
        style="military",
        size=2048,
        seed=201,
    )
    mat_frame = lib.make_pbr_hull_material(
        "MAT_FO_Frame",
        base_rgb=(0.76, 0.78, 0.82),
        metallic=0.24,
        roughness=0.40,
        weather=0.22,
        panel_scale=8,
        style="military",
        size=2048,
        seed=209,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "MAT_FO_Crimson",
        base_rgb=(0.68, 0.09, 0.09),
        metallic=0.18,
        roughness=0.40,
        weather=0.20,
        panel_scale=8,
        style="military",
        size=2048,
        seed=217,
    )
    mat_solar = lib.make_pbr_hull_material(
        "MAT_FO_Solar",
        base_rgb=(0.06, 0.07, 0.09),
        metallic=0.34,
        roughness=0.28,
        weather=0.18,
        panel_scale=6,
        style="tie_solar",
        size=2048,
        seed=223,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MAT_FO_Mech",
        base_rgb=(0.16, 0.17, 0.20),
        metallic=0.76,
        roughness=0.34,
        weather=0.28,
        panel_scale=6,
        style="gunmetal",
        size=2048,
        seed=229,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.05, 0.09), alpha=0.40)
    mat_glow = lib.make_emissive_material("MAT_FO_Glow", rgb=(1.0, 0.28, 0.08), strength=5.2)
    mat_em = lib.make_emissive_material("MAT_FO_EmRed", rgb=(1.0, 0.16, 0.10), strength=3.8)

    bm_obs = bmesh.new()
    bm_frm = bmesh.new()
    bm_crm = bmesh.new()
    bm_sol = bmesh.new()
    bm_mch = bmesh.new()
    bm_gls = bmesh.new()
    bm_glw = bmesh.new()
    bm_em = bmesh.new()

    engine_pts = []
    cannon_pts = []

    # 1. Port (+X) First Order Spherical Cockpit Pod (36-seg hollowed ball + octagonal glass + pilot interior)
    port_x = 1.38
    build_tie_cockpit_ball(
        bm_obs,
        bm_frm,
        bm_mch,
        bm_gls,
        bm_em,
        center=(port_x, -0.05, 0.0),
        radius=1.22,
        elongate_y=1.06,
        add_chin_blisters=False,
        add_dorsal_hatch=True,
        add_aft_block=False,
    )
    # Crisp First Order crimson Special Forces accent band on port cockpit aft collar + thruster cowling
    append_beveled_ring(bm_crm, (port_x, -0.05, 0.0), 0.86, 1.13, 0.58, 0.84, segs=32)
    lib.append_cylinder(bm_obs, (port_x, 0.72, 0.0), (port_x, 1.56, 0.0), 1.04, 0.78, segs=32, bevel=0.04)
    # Port chin twin laser cannon mount blister & 2 multi-stage laser cannons
    lib.append_beveled_box(bm_obs, (port_x, -0.82, -0.92), (0.86, 0.88, 0.34), bevel=0.04)
    for dx in (-0.28, 0.28):
        tip = lib.add_laser_cannon(bm_mch, (port_x + dx, -1.16, -0.92), length=1.68, radius=0.068, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tip)
    # Port aft crimson-orange turbine exhaust
    place_turbine(bm_mch, bm_glw, engine_pts, (port_x, 1.48, 0.0), radius=0.52, length=0.88, dir_vec=(0.0, 1.0, 0.0), vane_count=10)

    # 2. Starboard (-X) Armored Ordnance Bomb-Bay Pod
    stbd_x = -1.38
    bomb_stations = [
        (-2.12, 0.64, 0.66, 0.82),
        (-1.82, 0.96, 0.98, 0.80),
        (-1.25, 1.18, 1.20, 0.78),
        (-0.20, 1.24, 1.25, 0.78),
        (0.95,  1.20, 1.22, 0.78),
        (1.65,  1.02, 1.04, 0.80),
        (2.05,  0.76, 0.78, 0.84),
    ]
    b_rings = [lib.ellipse_ring(y, stbd_x, 0.0, rx, rz, segs=36, super_exp=se) for y, rx, rz, se in bomb_stations]
    lib.add_loft(bm_obs, b_rings, cap_start=True, cap_end=True)

    # Crisp watertight off-white trim collars & crimson Special Forces stripe around starboard bomb pod
    append_beveled_ring(bm_frm, (stbd_x, 0.0, 0.0), 0.90, 1.17, -1.68, -1.42, segs=36)
    append_beveled_ring(bm_crm, (stbd_x, 0.0, 0.0), 1.10, 1.29, -0.68, -0.34, segs=36)
    append_beveled_ring(bm_frm, (stbd_x, 0.0, 0.0), 1.00, 1.22,  1.15,  1.38, segs=36)

    # Forward Proton Torpedo / Ordnance Targeting Sensor Eye (multi-lens recessed bezel)
    lib.append_cylinder(bm_frm, (stbd_x, -2.02, 0.08), (stbd_x, -2.26, 0.08), 0.56, 0.48, segs=32, bevel=0.03)
    lib.append_cylinder(bm_mch, (stbd_x, -2.18, 0.08), (stbd_x, -2.29, 0.08), 0.42, 0.36, segs=32, bevel=0.02)
    lib.append_sphere(bm_gls, (stbd_x, -2.24, 0.08), 0.32, 0.14, 0.32, segs=28, rings=14)
    lib.append_cylinder(bm_em, (stbd_x, -2.18, 0.08), (stbd_x, -2.23, 0.08), 0.18, 0.14, segs=24)
    # Twin forward concussive/proton torpedo launch tube ports below sensor eye
    for dx in (-0.28, 0.28):
        lib.append_cylinder(bm_mch, (stbd_x + dx, -1.78, -0.58), (stbd_x + dx, -2.18, -0.58), 0.15, 0.13, segs=24, bevel=0.015)

    # Recessed Ventral Bomb Chute & Ordnance Drop Bay Doors
    lib.append_beveled_box(bm_obs, (stbd_x, 0.05, -1.32), (1.16, 2.05, 0.48), bevel=0.05)
    lib.append_beveled_box(bm_mch, (stbd_x, 0.05, -1.52), (0.88, 1.65, 0.22), bevel=0.03)
    for sx in (-0.52, 0.52):
        lib.append_beveled_box(bm_frm, (stbd_x + sx, 0.05, -1.54), (0.14, 1.72, 0.28), bevel=0.02, rot_euler=(0.0, sx * 0.22, 0.0))
    # Dorsal bomb loading hatch + cooling louvers + ammo conduit pipes on ordnance pod
    lib.append_beveled_box(bm_obs, (stbd_x, -0.15, 1.24), (0.96, 1.38, 0.18), bevel=0.04)
    append_cooling_louver_bank(bm_obs, bm_mch, (stbd_x, 0.85, 1.18), 5, 0.92, 0.62, 0.12, dir_vec=(0.0, 1.0, 0.0), out_normal=(0.0, 0.0, 1.0))
    for sz in (-0.45, 0.45):
        lib.append_cylinder(bm_mch, (stbd_x - 1.22, -1.05, sz), (stbd_x - 1.12, 1.25, sz), 0.055, 0.052, segs=24)
    # Starboard aft crimson-orange turbine exhaust
    place_turbine(bm_mch, bm_glw, engine_pts, (stbd_x, 1.94, 0.0), radius=0.54, length=0.92, dir_vec=(0.0, 1.0, 0.0), vane_count=10)

    # 3. Heavy Ribbed Armored Central Pylon Bridge Joining Port & Starboard Pods
    append_ribbed_pylon(bm_obs, bm_mch, (stbd_x + 0.92, 0.05, 0.0), (port_x - 0.92, 0.05, 0.0), 0.62, 0.44, 0.62, 0.44, rib_count=3, up_hint=(0.0, 0.0, 1.0))
    # Upper and lower armored bridge plates + off-white trim + dorsal sensor blade
    lib.append_beveled_box(bm_frm, (0.0, 0.05, 0.50), (0.86, 1.18, 0.14), bevel=0.025)
    lib.append_beveled_box(bm_obs, (0.0, 0.05, -0.50), (0.86, 1.18, 0.16), bevel=0.025)
    append_cooling_louver_bank(bm_obs, bm_mch, (0.0, -0.55, 0.0), 4, 0.62, 0.66, 0.12, dir_vec=(1.0, 0.0, 0.0), out_normal=(0.0, -1.0, 0.0))
    lib.append_beveled_box(bm_obs, (0.0, 0.35, 0.88), (0.14, 0.95, 0.68), bevel=0.025, rot_euler=(-0.22, 0.0, 0.0))
    lib.append_beveled_box(bm_crm, (0.0, 0.12, 0.96), (0.17, 0.24, 0.52), bevel=0.015, rot_euler=(-0.22, 0.0, 0.0))

    # 4. Heavy Outboard Wing Pylons & Watertight Bent Angled First Order Solar Wings
    # Total wingspan ~9.6m (hubs at |X|=4.58)
    for sx in (-1.0, 1.0):
        pod_x = port_x if sx > 0.0 else stbd_x
        p_in = (pod_x + sx * 1.02, 0.05, 0.0)
        p_out = (sx * 4.54, 0.05, 0.0)
        append_ribbed_pylon(bm_obs, bm_mch, p_in, p_out, 0.50, 0.36, 0.44, 0.32, rib_count=4, up_hint=(0.0, 0.0, 1.0))
        # Outer heavy octagonal wing hub block
        lib.append_beveled_box(bm_obs, (sx * 4.62, 0.05, 0.0), (0.42, 1.56, 1.12), bevel=0.06)
        lib.append_beveled_box(bm_frm, (sx * 4.78, 0.05, 0.0), (0.16, 1.12, 0.78), bevel=0.03)

        # Bent hexagonal First Order solar wing (3 watertight convex facets: Center, Upper bent, Lower bent)
        # Coordinates at bend creases (Z = +/- 0.84, |X| = 4.62) and outer tips (Z = +/- 2.68, |X| = 3.56)
        c_uf = Vector((sx * 4.62, -3.72,  0.84))
        c_ur = Vector((sx * 4.62,  3.48,  0.84))
        c_lf = Vector((sx * 4.62, -3.72, -0.84))
        c_lr = Vector((sx * 4.62,  3.48, -0.84))
        t_uf = Vector((sx * 3.52, -2.35,  2.68))
        t_ur = Vector((sx * 3.52,  2.20,  2.68))
        t_lf = Vector((sx * 3.52, -2.35, -2.68))
        t_lr = Vector((sx * 3.52,  2.20, -2.68))

        n_mid = Vector((sx, 0.0, 0.0))
        n_up = Vector((sx * 0.86, 0.0, 0.51)).normalized()
        n_dn = Vector((sx * 0.86, 0.0, -0.51)).normalized()

        # Solid watertight 2K tie_solar core panels (split into fore/aft quads around hub for clean paneling)
        c_um = c_uf.lerp(c_ur, 0.50)
        c_lm = c_lf.lerp(c_lr, 0.50)
        t_um = t_uf.lerp(t_ur, 0.50)
        t_lm = t_lf.lerp(t_lr, 0.50)

        # Center vertical panel
        append_beveled_quad_slab(bm_sol, c_lf, c_lm, c_um, c_uf, thickness=0.14, bevel=0.015)
        append_beveled_quad_slab(bm_sol, c_lm, c_lr, c_ur, c_um, thickness=0.14, bevel=0.015)
        # Upper inward-bent panel
        append_beveled_quad_slab(bm_sol, c_uf, c_um, t_um, t_uf, thickness=0.13, bevel=0.014)
        append_beveled_quad_slab(bm_sol, c_um, c_ur, t_ur, t_um, thickness=0.13, bevel=0.014)
        # Lower inward-bent panel
        append_beveled_quad_slab(bm_sol, c_lf, t_lf, t_lm, c_lm, thickness=0.13, bevel=0.014)
        append_beveled_quad_slab(bm_sol, c_lm, t_lm, t_lr, c_lr, thickness=0.13, bevel=0.014)

        # Light-grey/off-white First Order beveled perimeter frames & watertight fold-crease spars
        # Perimeter loop
        append_beveled_rail(bm_frm, c_lf, c_uf, 0.24, 0.24, up_hint=n_mid, bevel=0.025, extend=0.06)
        append_beveled_rail(bm_frm, c_lr, c_ur, 0.24, 0.24, up_hint=n_mid, bevel=0.025, extend=0.06)
        append_beveled_rail(bm_frm, c_uf, t_uf, 0.24, 0.22, up_hint=n_up,  bevel=0.024, extend=0.06)
        append_beveled_rail(bm_frm, t_uf, t_ur, 0.24, 0.22, up_hint=n_up,  bevel=0.024, extend=0.06)
        append_beveled_rail(bm_frm, t_ur, c_ur, 0.24, 0.22, up_hint=n_up,  bevel=0.024, extend=0.06)
        append_beveled_rail(bm_frm, c_lf, t_lf, 0.24, 0.22, up_hint=n_dn,  bevel=0.024, extend=0.06)
        append_beveled_rail(bm_frm, t_lf, t_lr, 0.24, 0.22, up_hint=n_dn,  bevel=0.024, extend=0.06)
        append_beveled_rail(bm_frm, t_lr, c_lr, 0.24, 0.22, up_hint=n_dn,  bevel=0.024, extend=0.06)
        # Heavy fold-crease sealing rails (ensuring 100% solid watertight junctions along both bends!)
        append_beveled_rail(bm_frm, c_uf, c_ur, 0.26, 0.26, up_hint=n_mid, bevel=0.026, extend=0.05)
        append_beveled_rail(bm_frm, c_lf, c_lr, 0.26, 0.26, up_hint=n_mid, bevel=0.026, extend=0.05)

        # Raised radial & vertical interior stiffening cross-bars
        hub_c = Vector((sx * 4.62, 0.05, 0.0))
        append_beveled_rail(bm_frm, c_lm, c_um, 0.16, 0.21, up_hint=n_mid, bevel=0.018)
        append_beveled_rail(bm_frm, c_um, t_um, 0.16, 0.20, up_hint=n_up,  bevel=0.018)
        append_beveled_rail(bm_frm, c_lm, t_lm, 0.16, 0.20, up_hint=n_dn,  bevel=0.018)
        # Diagonal spokes radiating from hub across center panel to forward/aft corners
        append_beveled_rail(bm_frm, hub_c, c_uf, 0.13, 0.19, up_hint=n_mid, bevel=0.015)
        append_beveled_rail(bm_frm, hub_c, c_ur, 0.13, 0.19, up_hint=n_mid, bevel=0.015)
        append_beveled_rail(bm_frm, hub_c, c_lf, 0.13, 0.19, up_hint=n_mid, bevel=0.015)
        append_beveled_rail(bm_frm, hub_c, c_lr, 0.13, 0.19, up_hint=n_mid, bevel=0.015)
        # Forward First Order crimson Special Forces accent stripes on outer wing flanks
        s_u0 = c_uf.lerp(c_ur, 0.12)
        s_u1 = c_uf.lerp(c_ur, 0.26)
        s_u2 = t_uf.lerp(t_ur, 0.28)
        s_u3 = t_uf.lerp(t_ur, 0.12)
        append_beveled_quad_slab(bm_crm, s_u0 + n_up * 0.05, s_u1 + n_up * 0.05, s_u2 + n_up * 0.05, s_u3 + n_up * 0.05, thickness=0.06, bevel=0.008)
        s_l0 = c_lf.lerp(c_lr, 0.12)
        s_l1 = c_lf.lerp(c_lr, 0.26)
        s_l2 = t_lf.lerp(t_lr, 0.28)
        s_l3 = t_lf.lerp(t_lr, 0.12)
        append_beveled_quad_slab(bm_crm, s_l0 + n_dn * 0.05, s_l3 + n_dn * 0.05, s_l2 + n_dn * 0.05, s_l1 + n_dn * 0.05, thickness=0.06, bevel=0.008)

    # Finalize meshes
    lib.make_mesh_object("FO_Bomber_Obsidian", bm_obs, mat=mat_obsidian, parent=root, uv_scale=0.22, smooth_deg=42.0)
    lib.make_mesh_object("FO_Bomber_Frame", bm_frm, mat=mat_frame, parent=root, uv_scale=0.20, smooth_deg=34.0)
    lib.make_mesh_object("FO_Bomber_Crimson", bm_crm, mat=mat_crimson, parent=root, uv_scale=0.22, smooth_deg=34.0)
    lib.make_mesh_object("FO_Bomber_Solar", bm_sol, mat=mat_solar, parent=root, uv_scale=0.22, smooth_deg=30.0)
    lib.make_mesh_object("FO_Bomber_Mech", bm_mch, mat=mat_mech, parent=root, uv_scale=0.34, smooth_deg=36.0)
    lib.make_mesh_object("FO_Bomber_CanopyGlass", bm_gls, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    lib.make_mesh_object("FO_Bomber_EngineGlow", bm_glw, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=40.0)
    lib.make_mesh_object("FO_Bomber_Emissive", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=35.0)

    # 5. Articulated 2-Phase Landing Gear
    lib.build_articulated_landing_gear(
        root,
        mat_obsidian,
        mat_mech,
        nose_pt=(0.0, -1.25, -1.10),
        left_pt=(2.75, 0.65, -0.95),
        right_pt=(-2.75, 0.65, -0.95),
        ground_z=-2.85,
        pad_scale=0.88,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "fo_tie_bomber.glb")
    out_meta = os.path.join(meta_dir, "fo_tie_bomber.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 3: 181st IMPERIAL FIGHTER GROUP TIE/in INTERCEPTOR (Baron Soontir Fel)
# ===========================================================================

def build_tie_interceptor_181(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Interceptor_181_Root")

    # 2K PBR Materials (ROTJ Imperial blue-grey durasteel + iconic 181st crimson bloodstripes)
    mat_hull = lib.make_pbr_hull_material(
        "MAT_181_Hull",
        base_rgb=(0.45, 0.50, 0.57),
        metallic=0.28,
        roughness=0.46,
        weather=0.36,
        panel_scale=8,
        style="military",
        size=2048,
        seed=301,
    )
    mat_trim = lib.make_pbr_hull_material(
        "MAT_181_Frame",
        base_rgb=(0.34, 0.39, 0.45),
        metallic=0.36,
        roughness=0.42,
        weather=0.34,
        panel_scale=8,
        style="military",
        size=2048,
        seed=311,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "MAT_181_Bloodstripe",
        base_rgb=(0.66, 0.08, 0.09),
        metallic=0.16,
        roughness=0.42,
        weather=0.28,
        panel_scale=8,
        style="military",
        size=2048,
        seed=319,
    )
    mat_solar = lib.make_pbr_hull_material(
        "MAT_181_Solar",
        base_rgb=(0.07, 0.09, 0.12),
        metallic=0.30,
        roughness=0.30,
        weather=0.22,
        panel_scale=6,
        style="tie_solar",
        size=2048,
        seed=327,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MAT_181_Mech",
        base_rgb=(0.17, 0.18, 0.21),
        metallic=0.76,
        roughness=0.32,
        weather=0.32,
        panel_scale=6,
        style="gunmetal",
        size=2048,
        seed=333,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.11), alpha=0.40)
    mat_glow = lib.make_emissive_material("MAT_181_Glow", rgb=(0.30, 0.86, 1.0), strength=5.0)
    mat_em = lib.make_emissive_material("MAT_181_EmDash", rgb=(0.24, 0.96, 0.42), strength=3.4)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_crm = bmesh.new()
    bm_sol = bmesh.new()
    bm_mech = bmesh.new()
    bm_gls = bmesh.new()
    bm_glw = bmesh.new()
    bm_em = bmesh.new()

    engine_pts = []
    cannon_pts = []

    # 1. High-Detail 36-Seg Sienar Cockpit Ball + Visible Pilot Interior + Dorsal 8-Slot Hatch + Chin Sensor Pod
    cockpit_y = 0.35
    build_tie_cockpit_ball(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_gls,
        bm_em,
        center=(0.0, cockpit_y, 0.0),
        radius=1.18,
        elongate_y=1.0,
        add_chin_blisters=True,
        add_dorsal_hatch=True,
        add_aft_block=True,
    )
    # Aft Twin Ion Drive Vents (embedded cleanly in aft reactor housing)
    for sx in (-0.38, 0.38):
        place_turbine(bm_mech, bm_glw, engine_pts, (sx, cockpit_y + 1.44, 0.0), radius=0.27, length=0.58, dir_vec=(0.0, 1.0, 0.0), vane_count=10)

    # 2. Heavy Ribbed Horizontal Wing Pylons + 4 Razor-Sharp Bent Dagger Solar Wings + 181st Bloodstripes
    for sx in (-1.0, 1.0):
        # Horizontal ribbed pylon from cockpit sphere collar out to wing hub
        p_root = (sx * 1.04, cockpit_y, 0.0)
        p_hub = (sx * 3.16, cockpit_y, 0.0)
        append_ribbed_pylon(bm_hull, bm_mech, p_root, p_hub, 0.48, 0.38, 0.42, 0.32, rib_count=4, up_hint=(0.0, 0.0, 1.0))
        # Crisp 181st crimson squadron band around mid-pylon
        lib.append_beveled_box(bm_crm, (sx * 2.10, cockpit_y, 0.0), (0.28, 0.94, 0.74), bevel=0.025)
        # Recessed cooling louver strip on upper pylon flank
        append_cooling_louver_bank(bm_trim, bm_mech, (sx * 2.10, cockpit_y, 0.40), 5, 1.25, 0.46, 0.10, dir_vec=(1.0, 0.0, 0.0), out_normal=(0.0, 0.0, 1.0))
        # Heavy central wing hub housing block
        lib.append_beveled_box(bm_trim, (sx * 3.24, cockpit_y, 0.0), (0.38, 1.56, 0.94), bevel=0.05)
        lib.append_beveled_box(bm_hull, (sx * 3.38, cockpit_y, 0.0), (0.14, 1.10, 0.64), bevel=0.03)

        # Central vertical spine plate bridging upper & lower bent dagger blades
        c_uf = Vector((sx * 3.24, -1.52,  0.48))
        c_ur = Vector((sx * 3.24,  4.06,  0.48))
        c_lf = Vector((sx * 3.24, -1.52, -0.48))
        c_lr = Vector((sx * 3.24,  4.06, -0.48))
        n_mid = Vector((sx, 0.0, 0.0))
        append_beveled_quad_slab(bm_sol, c_lf, c_lr, c_ur, c_uf, thickness=0.13, bevel=0.015)
        append_beveled_rail(bm_hull, c_lf, c_uf, 0.22, 0.22, up_hint=n_mid, bevel=0.024, extend=0.06)
        append_beveled_rail(bm_hull, c_lr, c_ur, 0.22, 0.22, up_hint=n_mid, bevel=0.024, extend=0.06)
        append_beveled_rail(bm_hull, c_uf, c_ur, 0.24, 0.24, up_hint=n_mid, bevel=0.025, extend=0.05)
        append_beveled_rail(bm_hull, c_lf, c_lr, 0.24, 0.24, up_hint=n_mid, bevel=0.025, extend=0.05)

        # Upper (sz=+1) and Lower (sz=-1) Razor-Sharp Bent Dagger Solar Blades
        for sz in (-1.0, 1.0):
            # Inner hinge crease (u=0) -> outer angled dagger edge (u=1)
            # Bent inward ~31 deg toward fuselage centerline for authentic ROTJ TIE Interceptor silhouette!
            b_f = Vector((sx * 3.24, -1.52, sz * 0.48))
            b_r = Vector((sx * 3.24,  4.06, sz * 0.48))
            t_f = Vector((sx * 1.96, -4.34, sz * 2.54))
            t_r = Vector((sx * 1.96,  2.46, sz * 2.54))

            # Outward wing face normal
            n_wing = Vector((sx * 0.85, 0.0, sz * 0.526)).normalized()

            # Subdivide blade cleanly along central structural rib (fore dagger & aft solar panels)
            b_m = b_f.lerp(b_r, 0.38)
            t_m = t_f.lerp(t_r, 0.54)
            append_beveled_quad_slab(bm_sol, b_f, b_m, t_m, t_f, thickness=0.12, bevel=0.014)
            append_beveled_quad_slab(bm_sol, b_m, b_r, t_r, t_m, thickness=0.12, bevel=0.014)

            # Crisp beveled Imperial grey outer perimeter & V-notch edge frame rails
            append_beveled_rail(bm_hull, b_f, t_f, 0.24, 0.20, up_hint=n_wing, bevel=0.024, extend=0.06)
            append_beveled_rail(bm_hull, t_f, t_r, 0.24, 0.20, up_hint=n_wing, bevel=0.024, extend=0.06)
            append_beveled_rail(bm_hull, t_r, b_r, 0.24, 0.20, up_hint=n_wing, bevel=0.024, extend=0.06)
            # Structural interior divider ribs framing the 181st bloodstripe channel cleanly!
            append_beveled_rail(bm_trim, b_m, t_m, 0.15, 0.18, up_hint=n_wing, bevel=0.018)
            append_beveled_rail(bm_trim, b_f.lerp(t_f, 0.32), b_r.lerp(t_r, 0.32), 0.10, 0.16, up_hint=n_wing, bevel=0.014)
            append_beveled_rail(bm_trim, b_f.lerp(t_f, 0.60), b_r.lerp(t_r, 0.60), 0.10, 0.16, up_hint=n_wing, bevel=0.014)

            # ICONIC 181st IMPERIAL FIGHTER GROUP CRIMSON BLOODSTRIPES
            # Painted cleanly along BOTH outer (+n_wing) AND inner (-n_wing) wing flanks!
            u0, u1 = 0.34, 0.58
            bs_f0 = b_f.lerp(t_f, u0)
            bs_f1 = b_f.lerp(t_f, u1)
            bs_r0 = b_r.lerp(t_r, u0)
            bs_r1 = b_r.lerp(t_r, u1)
            # Slightly inset longitudinally inside the fore/aft frame margins for razor-crisp painted look
            p_s0 = bs_f0.lerp(bs_r0, 0.05)
            p_s1 = bs_f1.lerp(bs_r1, 0.05)
            p_s2 = bs_r1.lerp(bs_f1, 0.05)
            p_s3 = bs_r0.lerp(bs_f0, 0.05)
            # Outer flank bloodstripe
            append_beveled_quad_slab(
                bm_crm,
                p_s0 + n_wing * 0.058,
                p_s1 + n_wing * 0.058,
                p_s2 + n_wing * 0.058,
                p_s3 + n_wing * 0.058,
                thickness=0.036,
                bevel=0.006,
            )
            # Inner flank bloodstripe
            append_beveled_quad_slab(
                bm_crm,
                p_s0 - n_wing * 0.058,
                p_s3 - n_wing * 0.058,
                p_s2 - n_wing * 0.058,
                p_s1 - n_wing * 0.058,
                thickness=0.036,
                bevel=0.006,
            )

            # Armored wingtip cannon pod fairing + Detailed Wingtip Laser Cannon (4 cannons total!)
            lib.append_beveled_box(bm_trim, (t_f.x, t_f.y + 0.24, t_f.z), (0.28, 0.82, 0.26), bevel=0.035)
            tip = lib.add_laser_cannon(bm_mech, (t_f.x, t_f.y - 0.08, t_f.z), length=1.12, radius=0.056, dir_vec=(0.0, -1.0, 0.0))
            cannon_pts.append(tip)

    # Finalize meshes
    lib.make_mesh_object("TIE181_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.22, smooth_deg=42.0)
    lib.make_mesh_object("TIE181_Frame", bm_trim, mat=mat_trim, parent=root, uv_scale=0.22, smooth_deg=34.0)
    lib.make_mesh_object("TIE181_Bloodstripes", bm_crm, mat=mat_crimson, parent=root, uv_scale=0.22, smooth_deg=32.0)
    lib.make_mesh_object("TIE181_Solar", bm_sol, mat=mat_solar, parent=root, uv_scale=0.22, smooth_deg=30.0)
    lib.make_mesh_object("TIE181_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.34, smooth_deg=36.0)
    lib.make_mesh_object("TIE181_CanopyGlass", bm_gls, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    lib.make_mesh_object("TIE181_EngineGlow", bm_glw, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=40.0)
    lib.make_mesh_object("TIE181_Emissive", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=35.0)

    out_glb = os.path.join(repo_root, "assets", "og", "tie_interceptor_181.glb")
    out_meta = os.path.join(meta_dir, "tie_interceptor_181.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 4: TIE/d DEFENDER (Tri-Wing 120-Deg Imperial Super-Fighter, 6 Cannons)
# ===========================================================================

def build_tie_defender(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Defender_Root")

    # 2K PBR Materials (Sienar TIE/d Imperial slate-grey + dark titanium frames)
    mat_hull = lib.make_pbr_hull_material(
        "MAT_Defender_Hull",
        base_rgb=(0.40, 0.45, 0.52),
        metallic=0.32,
        roughness=0.44,
        weather=0.34,
        panel_scale=8,
        style="military",
        size=2048,
        seed=401,
    )
    mat_trim = lib.make_pbr_hull_material(
        "MAT_Defender_Frame",
        base_rgb=(0.28, 0.32, 0.38),
        metallic=0.44,
        roughness=0.40,
        weather=0.32,
        panel_scale=8,
        style="military",
        size=2048,
        seed=409,
    )
    mat_solar = lib.make_pbr_hull_material(
        "MAT_Defender_Solar",
        base_rgb=(0.07, 0.09, 0.12),
        metallic=0.32,
        roughness=0.30,
        weather=0.22,
        panel_scale=6,
        style="tie_solar",
        size=2048,
        seed=419,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MAT_Defender_Mech",
        base_rgb=(0.16, 0.18, 0.21),
        metallic=0.78,
        roughness=0.32,
        weather=0.30,
        panel_scale=6,
        style="gunmetal",
        size=2048,
        seed=427,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.11), alpha=0.40)
    mat_glow = lib.make_emissive_material("MAT_Defender_Glow", rgb=(0.35, 0.90, 1.0), strength=5.2)
    mat_em = lib.make_emissive_material("MAT_Defender_EmDash", rgb=(0.25, 0.92, 0.98), strength=3.5)

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_sol = bmesh.new()
    bm_mech = bmesh.new()
    bm_gls = bmesh.new()
    bm_glw = bmesh.new()
    bm_em = bmesh.new()

    engine_pts = []
    cannon_pts = []

    # 1. 36-Seg Sienar Cockpit Ball + Visible Interior + Beveled Octagonal EXT_CanopyGlass Viewport
    cockpit_y = -0.55
    build_tie_cockpit_ball(
        bm_hull,
        bm_trim,
        bm_mech,
        bm_gls,
        bm_em,
        center=(0.0, cockpit_y, 0.0),
        radius=1.18,
        elongate_y=1.0,
        add_chin_blisters=True,
        add_dorsal_hatch=True,
        add_aft_block=False,
    )

    # 2. Extended Armored Aft Hyperdrive & Shield-Generator Fuselage Tailcone
    tail_stations = [
        (0.25, 1.04, 1.04, 0.92),
        (0.80, 0.98, 0.98, 0.84),
        (1.65, 0.96, 0.96, 0.80),
        (2.65, 0.92, 0.92, 0.80),
        (3.55, 0.84, 0.82, 0.82),
        (4.25, 0.78, 0.74, 0.84),
        (4.65, 0.68, 0.64, 0.86),
    ]
    t_rings = [lib.ellipse_ring(y, 0.0, 0.0, rx, rz, segs=32, super_exp=se) for y, rx, rz, se in tail_stations]
    lib.add_loft(bm_hull, t_rings, cap_start=True, cap_end=True)

    # Armored structural bulkhead rings around the hyperdrive tailcone
    for ry, rr in ((0.95, 1.03), (2.25, 0.98), (3.45, 0.89), (4.20, 0.82)):
        lib.append_cylinder(bm_trim, (0.0, ry - 0.12, 0.0), (0.0, ry + 0.12, 0.0), rr, rr, segs=32, bevel=0.025)

    # 3 Inter-Pylon Shield-Generator Pods, Cooling Louver Banks & Conduit Manifolds (at 30, 150, 270 deg)
    for deg_s in (30.0, 150.0, 270.0):
        ang_s = math.radians(deg_s)
        u_s = Vector((math.cos(ang_s), 0.0, math.sin(ang_s)))
        # Shield projector cowling pod
        p_pod0 = u_s * 0.96 + Vector((0.0, 0.85, 0.0))
        p_pod1 = u_s * 0.86 + Vector((0.0, 3.35, 0.0))
        append_beveled_rail(bm_trim, p_pod0, p_pod1, 0.42, 0.24, up_hint=u_s, bevel=0.03)
        # Cooling louver bank on outer shield housing face
        l_mid = (p_pod0 + p_pod1) * 0.5 + u_s * 0.12
        append_cooling_louver_bank(bm_trim, bm_mech, l_mid, 5, 1.65, 0.30, 0.10, dir_vec=(0.0, 1.0, 0.0), out_normal=u_s)
        # Twin flanking power conduit pipes
        u_t = Vector((-math.sin(ang_s), 0.0, math.cos(ang_s)))
        for st in (-0.24, 0.24):
            lib.append_cylinder(bm_mech, u_s * 0.98 + u_t * st + Vector((0.0, 0.65, 0.0)), u_s * 0.82 + u_t * st + Vector((0.0, 4.10, 0.0)), 0.042, 0.038, segs=24)

    # Twin Recessed Rear Ion Thruster Nozzles embedded cleanly in the aft tailcone
    for sx in (-0.36, 0.36):
        place_turbine(bm_mech, bm_glw, engine_pts, (sx, 4.52, 0.0), radius=0.33, length=0.72, dir_vec=(0.0, 1.0, 0.0), vane_count=10)
    # Central vertical thruster divider fin
    lib.append_beveled_box(bm_trim, (0.0, 4.55, 0.0), (0.14, 0.62, 0.92), bevel=0.025)

    # 3. 3 Symmetrically Spaced 120-Deg Bent Dagger Solar Wing Pylons & Tri-Wings (6 Cannons Total!)
    # Angles: Top = 90 deg (+Z), Lower-Starboard = 210 deg (-X,-Z), Lower-Port = 330 deg (+X,-Z)
    wing_y = 1.95
    for deg_w in (90.0, 210.0, 330.0):
        ang = math.radians(deg_w)
        u_rad = Vector((math.cos(ang), 0.0, math.sin(ang)))
        u_tan = Vector((-math.sin(ang), 0.0, math.cos(ang)))

        # Heavy ribbed radial pylon from hyperdrive tailcone out to wing hub
        p_in = u_rad * 0.80 + Vector((0.0, wing_y, 0.0))
        p_out = u_rad * 2.86 + Vector((0.0, wing_y, 0.0))
        append_ribbed_pylon(bm_hull, bm_mech, p_in, p_out, 0.44, 0.34, 0.38, 0.28, rib_count=3, up_hint=u_tan)

        # Forward diagonal structural gusset brace reinforcing pylon back to forward tailcone
        p_br0 = u_rad * 0.92 + Vector((0.0, 0.45, 0.0))
        p_br1 = u_rad * 2.05 + Vector((0.0, wing_y - 0.15, 0.0))
        append_beveled_rail(bm_trim, p_br0, p_br1, 0.26, 0.20, up_hint=u_tan, bevel=0.024)

        # Heavy wing-tip hub housing block at outer pylon end
        hub_c = u_rad * 2.92 + Vector((0.0, wing_y, 0.0))
        append_beveled_rail(bm_trim, hub_c + Vector((0.0, -0.82, 0.0)), hub_c + Vector((0.0, 0.82, 0.0)), 0.78, 0.34, up_hint=u_rad, bevel=0.04)

        # Central wing bridge plate across hub (t = -0.36 to +0.36 along u_tan)
        c_pf = u_rad * 2.92 + u_tan * 0.36 + Vector((0.0, -0.45, 0.0))
        c_pr = u_rad * 2.92 + u_tan * 0.36 + Vector((0.0,  3.95, 0.0))
        c_mf = u_rad * 2.92 - u_tan * 0.36 + Vector((0.0, -0.45, 0.0))
        c_mr = u_rad * 2.92 - u_tan * 0.36 + Vector((0.0,  3.95, 0.0))
        append_beveled_quad_slab(bm_sol, c_mf, c_mr, c_pr, c_pf, thickness=0.12, bevel=0.014)
        append_beveled_rail(bm_hull, c_mf, c_pf, 0.20, 0.20, up_hint=u_rad, bevel=0.022, extend=0.05)
        append_beveled_rail(bm_hull, c_mr, c_pr, 0.20, 0.20, up_hint=u_rad, bevel=0.022, extend=0.05)
        append_beveled_rail(bm_hull, c_pf, c_pr, 0.22, 0.22, up_hint=u_rad, bevel=0.022, extend=0.05)
        append_beveled_rail(bm_hull, c_mf, c_mr, 0.22, 0.22, up_hint=u_rad, bevel=0.022, extend=0.05)

        # Two mirrored bent dagger solar blades fanning symmetrically to +/- u_tan
        for s_t in (-1.0, 1.0):
            # Inner fold crease (r=2.92, t=s_t*0.36) -> outer dagger tip edge (r=2.16, t=s_t*1.54)
            b_f = u_rad * 2.92 + u_tan * (s_t * 0.36) + Vector((0.0, -0.45, 0.0))
            b_r = u_rad * 2.92 + u_tan * (s_t * 0.36) + Vector((0.0,  3.95, 0.0))
            t_f = u_rad * 2.16 + u_tan * (s_t * 1.54) + Vector((0.0, -3.45, 0.0))
            t_r = u_rad * 2.16 + u_tan * (s_t * 1.54) + Vector((0.0,  2.65, 0.0))

            # Outward blade normal
            n_bl = (u_rad * 0.84 + u_tan * (s_t * 0.54)).normalized()

            # Split into fore/aft watertight 2K tie_solar panels
            b_m = b_f.lerp(b_r, 0.40)
            t_m = t_f.lerp(t_r, 0.52)
            append_beveled_quad_slab(bm_sol, b_f, b_m, t_m, t_f, thickness=0.11, bevel=0.013)
            append_beveled_quad_slab(bm_sol, b_m, b_r, t_r, t_m, thickness=0.11, bevel=0.013)

            # Crisp beveled titanium perimeter frame rails + interior ribs
            append_beveled_rail(bm_hull, b_f, t_f, 0.22, 0.19, up_hint=n_bl, bevel=0.022, extend=0.06)
            append_beveled_rail(bm_hull, t_f, t_r, 0.22, 0.19, up_hint=n_bl, bevel=0.022, extend=0.06)
            append_beveled_rail(bm_hull, t_r, b_r, 0.22, 0.19, up_hint=n_bl, bevel=0.022, extend=0.06)
            append_beveled_rail(bm_trim, b_m, t_m, 0.14, 0.17, up_hint=n_bl, bevel=0.016)
            append_beveled_rail(bm_trim, b_f.lerp(t_f, 0.50), b_r.lerp(t_r, 0.50), 0.11, 0.16, up_hint=n_bl, bevel=0.014)

            # Wingtip armored blaster pod + Multi-Stage Laser Cannon (2 per wing x 3 wings = 6 cannons!)
            append_beveled_rail(bm_trim, t_f + Vector((0.0, -0.10, 0.0)), t_f + Vector((0.0, 0.72, 0.0)), 0.24, 0.24, up_hint=n_bl, bevel=0.03)
            tip = lib.add_laser_cannon(bm_mech, t_f + Vector((0.0, -0.06, 0.0)), length=1.18, radius=0.055, dir_vec=(0.0, -1.0, 0.0))
            cannon_pts.append(tip)

    # Finalize meshes
    lib.make_mesh_object("Defender_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.22, smooth_deg=42.0)
    lib.make_mesh_object("Defender_Frame", bm_trim, mat=mat_trim, parent=root, uv_scale=0.22, smooth_deg=34.0)
    lib.make_mesh_object("Defender_Solar", bm_sol, mat=mat_solar, parent=root, uv_scale=0.22, smooth_deg=30.0)
    lib.make_mesh_object("Defender_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.34, smooth_deg=36.0)
    lib.make_mesh_object("Defender_CanopyGlass", bm_gls, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    lib.make_mesh_object("Defender_EngineGlow", bm_glw, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=40.0)
    lib.make_mesh_object("Defender_Emissive", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=35.0)

    out_glb = os.path.join(repo_root, "assets", "fotg", "tie-defender.glb")
    out_meta = os.path.join(meta_dir, "tie_defender.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 5: TIE HUNTER (Rogue Squadron Articulating X-Style S-Foil TIE Fighter)
# ===========================================================================

def build_tie_hunter(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Hunter_Root")

    # 2K PBR Materials (Sleek Imperial blue-slate hull + gunmetal S-foil frames + cyan ion drive)
    mat_hull = lib.make_pbr_hull_material(
        "MAT_Hunter_Hull",
        base_rgb=(0.35, 0.40, 0.47),
        metallic=0.34,
        roughness=0.44,
        weather=0.34,
        panel_scale=8,
        style="military",
        size=2048,
        seed=501,
    )
    mat_frame = lib.make_pbr_hull_material(
        "MAT_Hunter_Frame",
        base_rgb=(0.20, 0.23, 0.27),
        metallic=0.52,
        roughness=0.40,
        weather=0.30,
        panel_scale=8,
        style="military",
        size=2048,
        seed=509,
    )
    mat_solar = lib.make_pbr_hull_material(
        "MAT_Hunter_Solar",
        base_rgb=(0.07, 0.09, 0.12),
        metallic=0.30,
        roughness=0.32,
        weather=0.22,
        panel_scale=6,
        style="tie_solar",
        size=2048,
        seed=517,
    )
    mat_mech = lib.make_pbr_hull_material(
        "MAT_Hunter_Mech",
        base_rgb=(0.15, 0.16, 0.19),
        metallic=0.78,
        roughness=0.32,
        weather=0.30,
        panel_scale=6,
        style="gunmetal",
        size=2048,
        seed=523,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.11), alpha=0.40)
    mat_glow = lib.make_emissive_material("MAT_Hunter_Glow", rgb=(0.22, 0.88, 1.0), strength=5.0)
    mat_em = lib.make_emissive_material("MAT_Hunter_EmDash", rgb=(0.24, 0.96, 0.68), strength=3.5)

    bm_hull = bmesh.new()
    bm_frm = bmesh.new()
    bm_mech = bmesh.new()
    bm_gls = bmesh.new()
    bm_glw = bmesh.new()
    bm_em = bmesh.new()

    engine_pts = []
    cannon_pts = []

    # 1. Sleek Elongated Sienar Cockpit Pod + Visible Interior + Beveled Octagonal EXT_CanopyGlass Viewport
    cockpit_y = -1.15
    build_tie_cockpit_ball(
        bm_hull,
        bm_frm,
        bm_mech,
        bm_gls,
        bm_em,
        center=(0.0, cockpit_y, 0.0),
        radius=1.14,
        elongate_y=1.18,
        add_chin_blisters=True,
        add_dorsal_hatch=True,
        add_aft_block=False,
    )

    # 2. Elongated Armored Aft Hyperdrive Cylinder & S-Foil Actuator Fuselage
    aft_stations = [
        (-0.25, 1.04, 1.02, 0.90),
        (0.45,  1.02, 0.96, 0.80),
        (1.35,  1.04, 0.94, 0.72),
        (2.45,  0.98, 0.88, 0.74),
        (3.55,  0.90, 0.80, 0.78),
        (4.35,  0.82, 0.72, 0.82),
        (4.85,  0.72, 0.64, 0.86),
    ]
    a_rings = [lib.ellipse_ring(y, 0.0, 0.0, rx, rz, segs=32, super_exp=se) for y, rx, rz, se in aft_stations]
    lib.add_loft(bm_hull, a_rings, cap_start=True, cap_end=True)

    # Heavy central S-foil root bulkhead box & actuator housings at Y = +0.25..+2.35
    lib.append_beveled_box(bm_frm, (0.0, 1.25, 0.0), (2.18, 2.35, 1.18), bevel=0.08)
    for ry, rr in ((0.15, 1.05), (2.55, 1.01), (3.75, 0.92), (4.48, 0.84)):
        lib.append_cylinder(bm_frm, (0.0, ry - 0.12, 0.0), (0.0, ry + 0.12, 0.0), rr, rr, segs=32, bevel=0.025)

    # Dorsal & ventral hyperdrive spine armor, cooling louver banks, torpedo bay & conduits
    lib.append_beveled_box(bm_frm, (0.0, 2.25, 0.96), (0.88, 3.85, 0.24), bevel=0.05)
    lib.append_beveled_box(bm_frm, (0.0, 2.15, -0.92), (0.94, 3.65, 0.24), bevel=0.05)
    append_cooling_louver_bank(bm_frm, bm_mech, (0.0, 2.85, 1.08), 6, 1.95, 0.54, 0.11, dir_vec=(0.0, 1.0, 0.0), out_normal=(0.0, 0.0, 1.0))
    append_cooling_louver_bank(bm_frm, bm_mech, (0.0, 2.85, -1.04), 6, 1.95, 0.54, 0.11, dir_vec=(0.0, 1.0, 0.0), out_normal=(0.0, 0.0, -1.0))
    # Aft dorsal & ventral sleek stabilizer skeg fins
    lib.append_beveled_box(bm_frm, (0.0, 4.15, 0.92), (0.14, 1.42, 0.56), bevel=0.025, rot_euler=(-0.20, 0.0, 0.0))
    lib.append_beveled_box(bm_frm, (0.0, 4.15, -0.88), (0.14, 1.42, 0.48), bevel=0.025, rot_euler=(0.20, 0.0, 0.0))
    # Ventral proton torpedo bay pod under cockpit/aft junction
    lib.append_beveled_box(bm_frm, (0.0, -0.45, -1.08), (0.72, 1.35, 0.34), bevel=0.04)
    for dx in (-0.18, 0.18):
        lib.append_cylinder(bm_mech, (dx, -0.85, -1.12), (dx, -1.32, -1.12), 0.11, 0.095, segs=24, bevel=0.012)
    # External side hyperdrive conduit pipes flanking the aft cylinder
    for sx in (-1.0, 1.0):
        lib.append_cylinder(bm_mech, (sx * 0.99, 2.35, 0.36), (sx * 0.80, 4.65, 0.28), 0.048, 0.044, segs=24)
        lib.append_cylinder(bm_mech, (sx * 0.99, 2.35, -0.36), (sx * 0.80, 4.65, -0.28), 0.048, 0.044, segs=24)

    # Twin Rear Cyan Ion Thruster Nozzles embedded at rear of hyperdrive cylinder
    for sx in (-0.38, 0.38):
        place_turbine(bm_mech, bm_glw, engine_pts, (sx, 4.92, 0.0), radius=0.35, length=0.76, dir_vec=(0.0, 1.0, 0.0), vane_count=10)
    # Central vertical exhaust splitter vane
    lib.append_beveled_box(bm_frm, (0.0, 4.96, 0.0), (0.14, 0.65, 0.90), bevel=0.025)

    # Finalize central hull meshes
    lib.make_mesh_object("Hunter_Hull", bm_hull, mat=mat_hull, parent=root, uv_scale=0.22, smooth_deg=42.0)
    lib.make_mesh_object("Hunter_Frame", bm_frm, mat=mat_frame, parent=root, uv_scale=0.20, smooth_deg=34.0)
    lib.make_mesh_object("Hunter_Mech", bm_mech, mat=mat_mech, parent=root, uv_scale=0.34, smooth_deg=36.0)
    lib.make_mesh_object("Hunter_CanopyGlass", bm_gls, mat=mat_glass, parent=root, uv_scale=0.30, smooth_deg=55.0)
    lib.make_mesh_object("Hunter_EngineGlow", bm_glw, mat=mat_glow, parent=root, uv_scale=0.30, smooth_deg=40.0)
    lib.make_mesh_object("Hunter_Emissive", bm_em, mat=mat_em, parent=root, uv_scale=0.30, smooth_deg=35.0)

    # 3. 4 Articulating X-Wing-Style Angled S-Foil Solar Wings
    # Parented cleanly under pivot empties WingTopLeft, WingTopRight, WingBottomLeft, WingBottomRight
    # located at the exact wing root hubs so WING_FOLD_SPECS Z-axis S-foil fold rotates cleanly!
    sfoil_specs = [
        ("WingTopLeft",     1.0,  1.0),
        ("WingTopRight",   -1.0,  1.0),
        ("WingBottomLeft",  1.0, -1.0),
        ("WingBottomRight",-1.0, -1.0),
    ]
    dihedral_rad = math.radians(21.0)
    cd = math.cos(dihedral_rad)
    sd = math.sin(dihedral_rad)

    for w_name, sx, sz in sfoil_specs:
        pivot_loc = Vector((sx * 0.98, 1.25, sz * 0.34))
        w_piv = lib.make_empty(w_name, parent=root, location=tuple(pivot_loc))

        bm_wf = bmesh.new()
        bm_ws = bmesh.new()
        bm_wm = bmesh.new()

        # Local basis along angled S-foil span (rotation stays identity on pivot empty!)
        u_span = Vector((sx * cd, 0.0, sz * sd)).normalized()
        u_norm = Vector((-sx * sd, 0.0, sz * cd)).normalized()

        # Heavy cylindrical S-foil root hinge drum + hydraulic scissor actuator right at (0, 0, 0) local
        lib.append_cylinder(bm_wm, (0.0, -1.05, 0.0), (0.0, 1.25, 0.0), 0.21, 0.21, segs=28, bevel=0.02)
        lib.append_beveled_box(bm_wf, tuple(u_span * 0.24), (0.48, 1.95, 0.32), bevel=0.035, rot_euler=(0.0, -sx * sz * dihedral_rad, 0.0))
        lib.append_cylinder(bm_wm, (0.0, -0.45, -sz * 0.14), tuple(u_span * 0.78 + Vector((0.0, -0.85, 0.0))), 0.065, 0.055, segs=24)

        # Sleek Rogue Squadron TIE Hunter forward-swept S-foil solar wing corners (local coords)
        s0 = 0.12
        s_mid = 1.68
        s1 = 3.24
        p_r_f = u_span * s0    + Vector((0.0, -1.18, 0.0))
        p_r_r = u_span * s0    + Vector((0.0,  1.65, 0.0))
        p_m_f = u_span * s_mid + Vector((0.0, -2.35, 0.0))
        p_m_r = u_span * s_mid + Vector((0.0,  1.15, 0.0))
        p_t_f = u_span * s1    + Vector((0.0, -3.52, 0.0))
        p_t_r = u_span * s1    + Vector((0.0,  0.48, 0.0))

        # Inner and outer recessed 2K tie_solar inset panels (visible on both upper & lower foil faces)
        append_beveled_quad_slab(bm_ws, p_r_f, p_m_f, p_m_r, p_r_r, thickness=0.11, bevel=0.013)
        append_beveled_quad_slab(bm_ws, p_m_f, p_t_f, p_t_r, p_m_r, thickness=0.10, bevel=0.012)

        # Beveled gunmetal airfoil frame rails wrapping leading, trailing, root, tip & mid-span
        append_beveled_rail(bm_wf, p_r_f, p_t_f, 0.24, 0.19, up_hint=u_norm, bevel=0.024, extend=0.06)
        append_beveled_rail(bm_wf, p_r_r, p_t_r, 0.22, 0.17, up_hint=u_norm, bevel=0.022, extend=0.06)
        append_beveled_rail(bm_wf, p_r_f, p_r_r, 0.24, 0.21, up_hint=u_norm, bevel=0.024, extend=0.05)
        append_beveled_rail(bm_wf, p_t_f, p_t_r, 0.24, 0.19, up_hint=u_norm, bevel=0.024, extend=0.05)
        # 3 crisp chordwise stiffening ribs + longitudinal centerline spar
        append_beveled_rail(bm_wf, p_m_f, p_m_r, 0.14, 0.17, up_hint=u_norm, bevel=0.016)
        append_beveled_rail(bm_wf, p_r_f.lerp(p_m_f, 0.50), p_r_r.lerp(p_m_r, 0.50), 0.11, 0.15, up_hint=u_norm, bevel=0.014)
        append_beveled_rail(bm_wf, p_m_f.lerp(p_t_f, 0.50), p_m_r.lerp(p_t_r, 0.50), 0.11, 0.15, up_hint=u_norm, bevel=0.014)
        append_beveled_rail(bm_wf, p_r_f.lerp(p_r_r, 0.45), p_t_f.lerp(p_t_r, 0.45), 0.12, 0.16, up_hint=u_norm, bevel=0.014)

        # Armored wingtip weapon pod fairing + Multi-Stage Laser Cannon (4 cannons total!)
        tip_base = u_span * (s1 + 0.04) + Vector((0.0, -3.55, 0.0))
        append_beveled_rail(bm_wf, tip_base + Vector((0.0, -0.15, 0.0)), tip_base + Vector((0.0, 1.35, 0.0)), 0.28, 0.26, up_hint=u_norm, bevel=0.032)
        local_tip = lib.add_laser_cannon(bm_wm, tip_base + Vector((0.0, -0.05, 0.0)), length=2.45, radius=0.066, dir_vec=(0.0, -1.0, 0.0))
        # Transform exact local muzzle tip to world space (pivot rotation is identity)
        cannon_pts.append(pivot_loc + local_tip)

        lib.make_mesh_object(w_name + "_Frame", bm_wf, mat=mat_frame, parent=w_piv, uv_scale=0.20, smooth_deg=32.0)
        lib.make_mesh_object(w_name + "_Solar", bm_ws, mat=mat_solar, parent=w_piv, uv_scale=0.22, smooth_deg=30.0)
        lib.make_mesh_object(w_name + "_Mech", bm_wm, mat=mat_mech, parent=w_piv, uv_scale=0.34, smooth_deg=36.0)

    out_glb = os.path.join(repo_root, "assets", "og", "tie_hunter.glb")
    out_meta = os.path.join(meta_dir, "tie_hunter.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

BUILDERS = {
    "tie_reaper": build_tie_reaper,
    "fo_tie_bomber": build_fo_tie_bomber,
    "tie_interceptor_181": build_tie_interceptor_181,
    "tie_defender": build_tie_defender,
    "tie_hunter": build_tie_hunter,
}


def default_repo_root():
    parent = os.path.dirname(SCRIPT_DIR)
    if os.path.isdir(os.path.join(parent, "assets")):
        return parent
    return r"C:\Users\roese\Documents\godot-squadrons"


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser(description="Build Wave 1 AAA Tier-D TIE Variants (Group A)")
    p.add_argument("--repo-root", default=default_repo_root(), help="Path to godot-squadrons repository root")
    p.add_argument("--meta-dir", default=None, help="Directory for output metadata JSON files")
    p.add_argument("--only", default=None, help="Optional comma-separated subset of ship IDs to build")
    return p.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    meta_dir = os.path.abspath(args.meta_dir) if args.meta_dir else os.path.join(repo_root, "tools", "_rebuild_meta")
    os.makedirs(meta_dir, exist_ok=True)

    if args.only:
        targets = [s.strip() for s in args.only.split(",") if s.strip()]
    else:
        targets = list(BUILDERS.keys())

    results = {}
    for ship_id in targets:
        if ship_id not in BUILDERS:
            raise ValueError("Unknown ship_id: " + ship_id)
        print("=== Building AAA Ship: " + ship_id + " ===")
        results[ship_id] = BUILDERS[ship_id](repo_root, meta_dir)

    print("=== Wave 1 TIE Group A Summary ===")
    for ship_id, meta in results.items():
        print(
            "  %s: tris=%d raw_max_d=%.3f size=%dKB engines=%d cannons=%d"
            % (
                ship_id,
                meta["triangles"],
                meta["raw_max_d"],
                meta["glb_bytes"] // 1024,
                len(meta["engines3d"]),
                len(meta["cannons"]),
            )
        )


if __name__ == "__main__":
    main()
