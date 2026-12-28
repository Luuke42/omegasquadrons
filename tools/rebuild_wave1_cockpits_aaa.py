#!/usr/bin/env python3
"""
Omega Squadrons Photorealistic AAA Overhaul -- Wave 1 Cockpits Builder
Specialist Builder #8:
  JOB A -- In-place canopy framing & overhead arch upgrade for 5 existing AAA cockpits:
           razor_crest.glb, arc170.glb, firespray.glb, bwing.glb, v19.glb
  JOB B -- 5 brand-new film-reference dedicated cockpits (rot_y = 0.0, eye = (0,0,0)):
           cis_droid.glb, vong_organic.glb, tie_ln.glb, sith_empire.glb, umbaran.glb

Verified Cockpit Coordinate Convention (matches build_bwing_cockpit_v0255.py & Godot rot_y=0.0):
  - Blender world space: Pilot eye at (0.0, 0.0, 0.0)
  - +Y = Forward (straight out the front windshield)
  - +Z = Up
  - +X = Right (Starboard), -X = Left (Port)
  - On GLTF export (export_yup=True):
      Blender (x, y, z) -> Godot (x, z, -y)
      So Blender +Y -> Godot -Z (forward), Blender +Z -> Godot +Y (up), Blender +X -> Godot +X (right).

Requires Blender 5.3+ (bundled numpy, PIL/Pillow) + starfighter_aaa_lib.py.
Strictly 7-bit ASCII. Zero primitive placeholders.
"""

import math
import os
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TOOLS_DIR = r"C:\Users\roese\Documents\godot-squadrons\tools"
for _p in (SCRIPT_DIR, DEFAULT_TOOLS_DIR):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFilter

import starfighter_aaa_lib as lib


# ==============================================================================
# 0. PATHS & CLI ARGUMENT PARSING
# ==============================================================================

def _resolve_cockpits_dir(cli_dir=None):
    if cli_dir:
        return os.path.abspath(cli_dir)
    cand = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "assets", "fotg", "cockpits"))
    if os.path.isdir(cand):
        return cand
    return r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits"


def _parse_cli():
    argv = []
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1:]
    opts = {"cockpits_dir": None, "only": None, "skip_a": False, "skip_b": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--cockpits-dir" and i + 1 < len(argv):
            opts["cockpits_dir"] = argv[i + 1]
            i += 2
        elif a == "--only" and i + 1 < len(argv):
            opts["only"] = set(x.strip().lower() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        elif a == "--skip-a":
            opts["skip_a"] = True
            i += 1
        elif a == "--skip-b":
            opts["skip_b"] = True
            i += 1
        else:
            i += 1
    return opts


# ==============================================================================
# 1. HIGH-PRECISION COCKPIT GEOMETRY ENGINE (BEVELED, FLANGED, >=24 SEGMENTS)
# ==============================================================================

FORBIDDEN_OPAQUE_TOKENS = ("glass", "canopy", "window", "hud")


def eval_cubic_bezier(p0, p1, p2, p3, steps=28):
    """Evaluate a smooth 3D cubic Bezier curve with >= 24 segments."""
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    pts = []
    n = max(16, steps)
    for i in range(n + 1):
        t = i / float(n)
        u = 1.0 - t
        p = (
            v0 * (u * u * u)
            + v1 * (3.0 * u * u * t)
            + v2 * (3.0 * u * t * t)
            + v3 * (t * t * t)
        )
        pts.append(p)
    return pts


def flanged_strut_profile(w=0.046, h=0.038):
    """
    14-point stepped aerospace glazing-strut cross-section in (side, inward):
      +h/2 faces the pilot interior (chamfered crown),
      -h/2 faces exterior (wide weather flange + recessed gasket step).
    """
    hw = w * 0.5
    hh = h * 0.5
    return [
        (-hw * 0.66,  hh),
        ( hw * 0.66,  hh),
        ( hw * 0.88,  hh * 0.54),
        ( hw * 0.88,  hh * 0.04),
        ( hw * 0.74, -hh * 0.08),
        ( hw * 1.00, -hh * 0.30),
        ( hw * 1.00, -hh * 0.72),
        ( hw * 0.70, -hh),
        (-hw * 0.70, -hh),
        (-hw * 1.00, -hh * 0.72),
        (-hw * 1.00, -hh * 0.30),
        (-hw * 0.74, -hh * 0.08),
        (-hw * 0.88,  hh * 0.04),
        (-hw * 0.88,  hh * 0.54),
    ]


def beveled_rect_profile(w=0.040, h=0.034, chamfer=0.26):
    """8-point crisp chamfered structural bar profile."""
    hw = w * 0.5
    hh = h * 0.5
    cw = hw * chamfer
    ch = hh * chamfer
    return [
        (-hw + cw,  hh),
        ( hw - cw,  hh),
        ( hw,       hh - ch),
        ( hw,      -hh + ch),
        ( hw - cw, -hh),
        (-hw + cw, -hh),
        (-hw,      -hh + ch),
        (-hw,       hh - ch),
    ]


def faceted_blade_profile(w=0.052, h=0.044):
    """Sharp razor-faceted Sith/Clone Wars polygonal armor strut profile."""
    hw = w * 0.5
    hh = h * 0.5
    return [
        (-hw * 0.42,  hh),
        ( hw * 0.42,  hh),
        ( hw * 0.96,  hh * 0.20),
        ( hw * 0.82, -hh * 0.25),
        ( hw * 1.00, -hh * 0.68),
        ( hw * 0.56, -hh),
        (-hw * 0.56, -hh),
        (-hw * 1.00, -hh * 0.68),
        (-hw * 0.82, -hh * 0.25),
        (-hw * 0.96,  hh * 0.20),
    ]


def tubular_rail_profile(r=0.022, segs=24):
    """Smooth high-segment circular tube cross-section (>=24 segs)."""
    n = max(24, segs)
    return [
        (math.cos(2.0 * math.pi * k / n) * r, math.sin(2.0 * math.pi * k / n) * r)
        for k in range(n)
    ]


def organic_rib_profile(w=0.056, h=0.046, segs=24, lobe_amp=0.14, phase=0.0):
    """Lobed porous Yorik Coral organic bone cross-section."""
    n = max(24, segs)
    pts = []
    for k in range(n):
        a = (2.0 * math.pi * k) / n
        mod = 1.0 + lobe_amp * math.sin(3.0 * a + phase) + (lobe_amp * 0.5) * math.cos(5.0 * a - phase)
        pts.append((math.cos(a) * w * 0.5 * mod, math.sin(a) * h * 0.5 * mod))
    return pts


def append_swept_profile(
    bm,
    points,
    profile_2d,
    aim_center=(0.0, 0.08, -0.06),
    scales=None,
    closed_loop=False,
    cap_ends=True,
    mat_idx=0,
):
    """
    Sweep a 2D structural cross-section smoothly along a 3D point chain with
    continuous radial-inward orientation (so interior bevels always face pilot).
    """
    pts = [Vector(p) for p in points]
    m = len(pts)
    if m < 2 or len(profile_2d) < 3:
        return []
    aim = Vector(aim_center)
    vrings = []
    prev_n = None

    for i in range(m):
        if closed_loop:
            t = pts[(i + 1) % m] - pts[(i - 1) % m]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == m - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-6:
            t = Vector((0.0, 1.0, 0.0))
        else:
            t.normalize()

        r = aim - pts[i]
        n = r - t * r.dot(t)
        if n.length < 1e-4:
            ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            n = ref - t * ref.dot(t)
        n.normalize()
        if prev_n is not None and n.dot(prev_n) < 0.0:
            n = -n
        prev_n = n
        b = t.cross(n)
        if b.length < 1e-6:
            b = Vector((1.0, 0.0, 0.0))
        else:
            b.normalize()

        if scales is None:
            sx, sy = 1.0, 1.0
        else:
            sc = scales[i]
            if isinstance(sc, (tuple, list)):
                sx, sy = float(sc[0]), float(sc[1])
            else:
                sx = sy = float(sc)

        ring = []
        for px, py in profile_2d:
            co = pts[i] + b * (px * sx) + n * (py * sy)
            ring.append(bm.verts.new(co))
        vrings.append(ring)

    n_prof = len(profile_2d)
    faces = []
    seg_count = m if closed_loop else (m - 1)
    for i in range(seg_count):
        r0 = vrings[i]
        r1 = vrings[(i + 1) % m]
        for j in range(n_prof):
            jn = (j + 1) % n_prof
            try:
                f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
                f.material_index = mat_idx
                faces.append(f)
            except ValueError:
                pass

    if not closed_loop and cap_ends:
        try:
            f0 = bm.faces.new(tuple(reversed(vrings[0])))
            f0.material_index = mat_idx
            faces.append(f0)
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(tuple(vrings[-1]))
            f1.material_index = mat_idx
            faces.append(f1)
        except ValueError:
            pass
    return faces


def add_rivet_row(bm, points, aim_center=(0.0, 0.08, -0.06), count=12, radius=0.0042, offset_in=0.018, side_offset=0.0, mat_idx=0):
    """Place machined cylindrical dome fastener rivets cleanly along a structural curve."""
    pts = [Vector(p) for p in points]
    if len(pts) < 2 or count <= 0:
        return
    aim = Vector(aim_center)
    for k in range(count):
        u = (k + 0.5) / float(count)
        idx_f = u * (len(pts) - 1)
        i0 = min(len(pts) - 2, int(idx_f))
        frac = idx_f - i0
        p = pts[i0].lerp(pts[i0 + 1], frac)
        t = (pts[i0 + 1] - pts[i0]).normalized()
        r = aim - p
        n = (r - t * r.dot(t))
        if n.length < 1e-4:
            continue
        n.normalize()
        b = t.cross(n).normalized()
        base = p + n * offset_in + b * side_offset
        lib.append_cylinder(bm, base - n * (radius * 0.4), base + n * (radius * 0.75), radius, radius * 0.72, segs=24, mat_idx=mat_idx)


def add_overhead_dome_lamp(bm, center, normal_in, radius=0.028, mat_housing=0, mat_bezel=1, mat_em=2):
    """
    Film-accurate recessed circular overhead utility dome lamp:
    chamfered outer retaining collar, recessed dark reflector cup, cross-grille ribs,
    and glowing recessed dome diffuser lens.
    """
    c = Vector(center)
    n = Vector(normal_in).normalized()
    ref = Vector((1.0, 0.0, 0.0)) if abs(n.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()

    # Outer cylindrical housing collar
    lib.append_cylinder(bm, c - n * 0.016, c + n * 0.005, radius * 1.24, radius * 1.14, segs=28, bevel=radius * 0.08, mat_idx=mat_housing)
    # Brushed steel beveled trim bezel ring (built as swept closed ring)
    ring_pts = [c + n * 0.004 + (u * math.cos(a) + v * math.sin(a)) * (radius * 1.02)
                for a in [2.0 * math.pi * k / 28.0 for k in range(28)]]
    append_swept_profile(
        bm, ring_pts, beveled_rect_profile(radius * 0.20, radius * 0.16, 0.30),
        aim_center=c + n * 0.35, closed_loop=True, mat_idx=mat_bezel,
    )
    # Glowing recessed dome diffuser bulb aligned cleanly along lamp normal
    dome_rot = Vector((0.0, 0.0, 1.0)).rotation_difference(n).to_euler("XYZ")
    lib.append_sphere(bm, c - n * 0.003, radius * 0.82, radius * 0.82, radius * 0.46, segs=28, rings=14, rot_euler=dome_rot, mat_idx=mat_em)
    # Protective cross-wire grille bars across lens
    for ang_d in (0.0, 90.0):
        ar = math.radians(ang_d)
        d = u * math.cos(ar) + v * math.sin(ar)
        lib.append_cylinder(
            bm,
            c + n * 0.007 - d * (radius * 0.94),
            c + n * 0.007 + d * (radius * 0.94),
            radius * 0.042, radius * 0.042, segs=24, mat_idx=mat_bezel,
        )


def add_toggle_switch_bank(
    bm,
    center,
    right_v,
    up_v,
    normal_in,
    count=6,
    spacing=0.020,
    mat_plate=0,
    mat_metal=1,
    mat_em_list=None,
):
    """
    Star Wars cockpit overhead/console toggle switch bank:
    chamfered mounting plate, guard rails, knurled toggle bat switches at varied angles,
    and tiny recessed indicator jewel LEDs.
    """
    c = Vector(center)
    nv = Vector(normal_in).normalized()
    rv = Vector(right_v)
    rv = rv - nv * rv.dot(nv)
    if rv.length < 1e-5:
        ref = Vector((1.0, 0.0, 0.0)) if abs(nv.x) < 0.85 else Vector((0.0, 1.0, 0.0))
        rv = (ref - nv * ref.dot(nv))
    rv.normalize()
    uv = nv.cross(rv).normalized()
    if uv.dot(Vector(up_v)) < 0.0:
        rv = -rv
        uv = -uv
    rot_m = Matrix((rv, uv, nv)).transposed()
    rot_e = rot_m.to_euler("XYZ")

    w = count * spacing + 0.022
    h = 0.046
    # Chamfered backing bezel plate
    lib.append_beveled_box(bm, c - nv * 0.004, (w, h, 0.012), bevel=0.0028, segs=2, rot_euler=rot_e, mat_idx=mat_plate)
    # Side guard hoops
    for sx in (-1.0, 1.0):
        gx = sx * (w * 0.5 - 0.006)
        p_top = c + rv * gx + uv * (h * 0.34)
        p_bot = c + rv * gx - uv * (h * 0.34)
        lib.append_cylinder(bm, p_bot + nv * 0.003, p_bot + nv * 0.016, 0.0022, 0.0022, segs=24, mat_idx=mat_metal)
        lib.append_cylinder(bm, p_top + nv * 0.003, p_top + nv * 0.016, 0.0022, 0.0022, segs=24, mat_idx=mat_metal)
        lib.append_cylinder(bm, p_bot + nv * 0.016, p_top + nv * 0.016, 0.0022, 0.0022, segs=24, mat_idx=mat_metal)

    for k in range(count):
        ox = (k - (count - 1) * 0.5) * spacing
        base = c + rv * ox - uv * 0.005 + nv * 0.003
        # Hex collar nut
        lib.append_cylinder(bm, base, base + nv * 0.0045, 0.0048, 0.0044, segs=24, mat_idx=mat_metal)
        # Toggle bat lever tilted alternately up/down
        tilt = 0.38 if (k % 2 == 0) else -0.34
        tip_dir = (nv + uv * tilt).normalized()
        lib.append_cylinder(bm, base + nv * 0.003, base + tip_dir * 0.017, 0.0018, 0.0032, segs=24, mat_idx=mat_metal)
        # Small indicator jewel above switch
        if mat_em_list:
            m_em = mat_em_list[k % len(mat_em_list)]
            led_c = c + rv * ox + uv * 0.013 + nv * 0.0035
            lib.append_cylinder(bm, led_c - nv * 0.002, led_c + nv * 0.0025, 0.0042, 0.0038, segs=24, mat_idx=mat_plate)
            lib.append_cylinder(bm, led_c + nv * 0.0015, led_c + nv * 0.0038, 0.0028, 0.0024, segs=24, mat_idx=m_em)


def add_indicator_bar(bm, center, right_v, up_v, normal_in, width=0.24, height=0.026, tiles=8, mat_housing=0, mat_em_list=(1,)):
    """Recessed armored overhead annunciator bar with separated glowing backlit tiles."""
    c = Vector(center)
    nv = Vector(normal_in).normalized()
    rv = Vector(right_v)
    rv = rv - nv * rv.dot(nv)
    if rv.length < 1e-5:
        ref = Vector((1.0, 0.0, 0.0)) if abs(nv.x) < 0.85 else Vector((0.0, 1.0, 0.0))
        rv = (ref - nv * ref.dot(nv))
    rv.normalize()
    uv = nv.cross(rv).normalized()
    if uv.dot(Vector(up_v)) < 0.0:
        rv = -rv
        uv = -uv
    rot_e = Matrix((rv, uv, nv)).transposed().to_euler("XYZ")

    lib.append_beveled_box(bm, c - nv * 0.006, (width + 0.018, height + 0.014, 0.018), bevel=0.003, segs=2, rot_euler=rot_e, mat_idx=mat_housing)
    step = width / float(max(1, tiles))
    tile_w = step * 0.72
    tile_h = height * 0.64
    for k in range(tiles):
        ox = (k - (tiles - 1) * 0.5) * step
        tc = c + rv * ox + nv * 0.0032
        m_em = mat_em_list[k % len(mat_em_list)]
        lib.append_beveled_box(bm, tc, (tile_w, tile_h, 0.004), bevel=0.0008, segs=1, rot_euler=rot_e, mat_idx=m_em)


def add_curved_glass_shell(bm_glass, station_rings, mat_idx=0):
    """Build a smooth double-curvature open glazing shell from lists of 3D arch points."""
    if len(station_rings) < 2:
        return
    vrings = [[bm_glass.verts.new(Vector(p)) for p in ring] for ring in station_rings]
    n = len(vrings[0])
    for i in range(len(vrings) - 1):
        for j in range(n - 1):
            try:
                f = bm_glass.faces.new((vrings[i][j], vrings[i][j + 1], vrings[i + 1][j + 1], vrings[i + 1][j]))
                f.material_index = mat_idx
            except ValueError:
                pass


def add_solid_curved_shell(bm, station_rings, thickness=0.022, aim_center=(0.0, 0.15, -0.05), closed_u=False, cap_end=False, mat_idx=0):
    """
    Build a watertight double-walled solid curved armor/hull shell with real wall thickness
    so BOTH interior (pilot-facing) and exterior surfaces have valid outward manifold normals
    and NEVER suffer from backface culling inside Godot!
    """
    m = len(station_rings)
    if m < 2:
        return
    n = len(station_rings[0])
    if n < 2:
        return
    aim = Vector(aim_center)
    vin = []
    vout = []
    for ring in station_rings:
        ri = []
        ro = []
        for pt in ring:
            p = Vector(pt)
            d = p - aim
            if d.length < 1e-4:
                d = Vector((0.0, -1.0, 0.0))
            else:
                d.normalize()
            ri.append(bm.verts.new(p))
            ro.append(bm.verts.new(p + d * thickness))
        vin.append(ri)
        vout.append(ro)

    j_count = n if closed_u else (n - 1)
    for i in range(m - 1):
        for j in range(j_count):
            jn = (j + 1) % n
            # Inner skin + outer skin (opposite windings)
            try:
                fi = bm.faces.new((vin[i][j], vin[i + 1][j], vin[i + 1][jn], vin[i][jn]))
                fi.material_index = mat_idx
            except ValueError:
                pass
            try:
                fo = bm.faces.new((vout[i][j], vout[i][jn], vout[i + 1][jn], vout[i + 1][j]))
                fo.material_index = mat_idx
            except ValueError:
                pass

    # Front rim edge flange (station 0)
    for j in range(j_count):
        jn = (j + 1) % n
        try:
            f = bm.faces.new((vin[0][j], vin[0][jn], vout[0][jn], vout[0][j]))
            f.material_index = mat_idx
        except ValueError:
            pass

    # Aft closure (either closed end-caps on inner+outer or aft rim flange)
    if closed_u and cap_end:
        try:
            fi_end = bm.faces.new(tuple(vin[-1]))
            fi_end.material_index = mat_idx
        except ValueError:
            pass
        try:
            fo_end = bm.faces.new(tuple(reversed(vout[-1])))
            fo_end.material_index = mat_idx
        except ValueError:
            pass
    else:
        for j in range(j_count):
            jn = (j + 1) % n
            try:
                f = bm.faces.new((vin[-1][j], vout[-1][j], vout[-1][jn], vin[-1][jn]))
                f.material_index = mat_idx
            except ValueError:
                pass

    # Left & right open side rim edges if not closed_u
    if not closed_u:
        for i in range(m - 1):
            try:
                fl = bm.faces.new((vin[i][0], vout[i][0], vout[i + 1][0], vin[i + 1][0]))
                fl.material_index = mat_idx
            except ValueError:
                pass
            try:
                fr = bm.faces.new((vin[i][-1], vin[i + 1][-1], vout[i + 1][-1], vout[i][-1]))
                fr.material_index = mat_idx
            except ValueError:
                pass


def add_uv_quad(bm, uv_layer, center, right_v, up_v, normal_v, width, height, uv_rect=(0.0, 0.0, 1.0, 1.0), mat_idx=0):
    """Add an exact UV-mapped display face oriented strictly toward pilot normal_v."""
    c = Vector(center)
    rv = Vector(right_v).normalized()
    uv = Vector(up_v).normalized()
    nv = Vector(normal_v).normalized()
    hw, hh = width * 0.5, height * 0.5
    v_bl = bm.verts.new(c - rv * hw - uv * hh)
    v_br = bm.verts.new(c + rv * hw - uv * hh)
    v_tr = bm.verts.new(c + rv * hw + uv * hh)
    v_tl = bm.verts.new(c - rv * hw + uv * hh)
    f = bm.faces.new((v_bl, v_br, v_tr, v_tl))
    if f.normal.dot(nv) < 0.0:
        f.normal_flip()
    f.material_index = mat_idx
    u0, v0, u1, v1 = uv_rect
    umap = {v_bl: (u0, v0), v_br: (u1, v0), v_tr: (u1, v1), v_tl: (u0, v1)}
    for lp in f.loops:
        lp[uv_layer].uv = umap[lp.vert]
    return f


def add_curved_uv_strip(bm, uv_layer, center_pts, up_vec, height, uv_rect=(0.0, 0.0, 1.0, 1.0), mat_idx=0):
    """Build a smoothly curved holographic/console display ribbon facing pilot (0,0,0)."""
    pts = [Vector(p) for p in center_pts]
    uv = Vector(up_vec).normalized()
    hh = height * 0.5
    u0, v0, u1, v1 = uv_rect
    n = len(pts)
    bot_v = [bm.verts.new(p - uv * hh) for p in pts]
    top_v = [bm.verts.new(p + uv * hh) for p in pts]
    for i in range(n - 1):
        t0 = i / float(n - 1)
        t1 = (i + 1) / float(n - 1)
        ua = u0 + (u1 - u0) * t0
        ub = u0 + (u1 - u0) * t1
        f = bm.faces.new((bot_v[i], bot_v[i + 1], top_v[i + 1], top_v[i]))
        mid = (pts[i] + pts[i + 1]) * 0.5
        if f.normal.dot(-mid) < 0.0:
            f.normal_flip()
        f.material_index = mat_idx
        umap = {bot_v[i]: (ua, v0), bot_v[i + 1]: (ub, v0), top_v[i + 1]: (ub, v1), top_v[i]: (ua, v1)}
        for lp in f.loops:
            lp[uv_layer].uv = umap[lp.vert]


def make_multi_mat_object(name, bm, mats, parent=None, uv_scale=1.65, smooth_deg=34.0, location=(0.0, 0.0, 0.0)):
    """Finalize multi-material cockpit mesh with outward normals, cockpit-scale box UVs & weighted smooth edges."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    lib.apply_box_uv(bm, uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    lib.set_smooth_weighted(me, smooth_deg)
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(location)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_uv_mesh_object(name, bm, mats, parent=None, smooth_deg=45.0, recalc_normals=False):
    """Finalize custom-UV mesh (e.g. baked display screens or curved glass) without overwriting UVs."""
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    if smooth_deg > 0.0:
        for p in me.polygons:
            p.use_smooth = True
    else:
        for p in me.polygons:
            p.use_smooth = False
    me.update()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_cockpit_glass_material(name="CanopyGlass", tint=(0.05, 0.11, 0.16), alpha=0.10):
    """Crystal-clear interior cockpit glazing material (upgraded by Godot CURVED_COCKPIT_GLASS_SHADER)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (tint[0], tint[1], tint[2], 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Alpha"].default_value = alpha
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.02
    try:
        mat.blend_method = "BLEND"
    except AttributeError:
        pass
    try:
        mat.surface_render_method = "BLENDED"
    except AttributeError:
        pass
    mat.use_backface_culling = False
    return mat


def make_display_material(name, img_rgb_u8, emissive_strength=2.6, alpha_u8=None):
    """Pack a synthesized PIL/NumPy telemetry display image into a crisp emissive Blender 5.3 material."""
    bimg = lib._save_and_pack_img(img_rgb_u8, f"{name}_tex", "sRGB", "PNG")
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_col = nt.nodes.new("ShaderNodeTexImage")
    t_col.image = bimg
    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = float(emissive_strength)
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Metallic"].default_value = 0.04

    if alpha_u8 is not None:
        a_rgb = np.stack([alpha_u8, alpha_u8, alpha_u8], axis=-1)
        aimg = lib._save_and_pack_img(a_rgb, f"{name}_alpha", "Non-Color", "PNG")
        t_a = nt.nodes.new("ShaderNodeTexImage")
        t_a.image = aimg
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t_a.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Red"], bsdf.inputs["Alpha"])
        try:
            mat.blend_method = "BLEND"
        except AttributeError:
            pass
        try:
            mat.surface_render_method = "BLENDED"
        except AttributeError:
            pass
        mat.use_backface_culling = False
    return mat


# ==============================================================================
# 2. BESPOKE 1024x512 DIEGETIC DISPLAY TEXTURE SYNTHESIZERS (PIL + NUMPY)
# ==============================================================================

def _draw_scanlines(arr_u8, strength=0.14, step=3):
    out = arr_u8.astype(np.float32)
    out[::step, :, :] *= (1.0 - strength)
    return np.clip(out, 0, 255).astype(np.uint8)


def _draw_hex(dr, cx, cy, r, outline, width=2):
    pts = [(cx + math.cos(math.radians(60 * k + 30)) * r, cy + math.sin(math.radians(60 * k + 30)) * r) for k in range(6)]
    dr.polygon(pts, outline=outline)
    for k in range(6):
        dr.line([pts[k], pts[(k + 1) % 6]], fill=outline, width=width)


def _draw_oct(dr, cx, cy, r, outline, width=2):
    pts = [(cx + math.cos(math.radians(45 * k + 22.5)) * r, cy + math.sin(math.radians(45 * k + 22.5)) * r) for k in range(8)]
    for k in range(8):
        dr.line([pts[k], pts[(k + 1) % 8]], fill=outline, width=width)


def synth_cis_droid_telemetry():
    """1024x512 CIS Droid Optical Tactical Strip (burnt rust-amber & crimson hex lattices)."""
    W, H = 1024, 512
    im = Image.new("RGB", (W, H), (14, 7, 6))
    dr = ImageDraw.Draw(im)
    amber = (242, 138, 34)
    crim = (232, 42, 30)
    dim = (88, 28, 18)
    hi = (255, 204, 128)

    # Outer border & three bay dividers
    dr.rectangle([8, 8, W - 9, H - 9], outline=crim, width=3)
    dr.line([(338, 12), (338, H - 12)], fill=dim, width=3)
    dr.line([(686, 12), (686, H - 12)], fill=dim, width=3)

    # Left panel: Hexagonal droid optical lock scope
    cx, cy = 172, 256
    for rad in (150, 112, 74, 38):
        _draw_hex(dr, cx, cy, rad, dim if rad > 80 else amber, width=2)
    for ang_d in range(0, 360, 60):
        ar = math.radians(ang_d)
        dr.line([(cx + math.cos(ar) * 32, cy + math.sin(ar) * 32),
                 (cx + math.cos(ar) * 155, cy + math.sin(ar) * 155)], fill=dim, width=2)
    dr.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=crim, width=3)
    for bx, by, col in [(cx - 58, cy - 42, crim), (cx + 76, cy - 28, amber), (cx + 24, cy + 68, crim)]:
        dr.rectangle([bx - 6, by - 6, bx + 6, by + 6], fill=col)

    # Center panel: CIS Separatist tactical horizon & power waveforms
    for gy in range(60, 460, 40):
        dr.line([(360, gy), (664, gy)], fill=(42, 16, 12), width=1)
    for gx in range(360, 680, 38):
        dr.line([(gx, 48), (gx, 464)], fill=(42, 16, 12), width=1)
    # Central targeting diamond + chevrons
    mcx, mcy = 512, 210
    pts_d = [(mcx, mcy - 86), (mcx + 96, mcy), (mcx, mcy + 86), (mcx - 96, mcy)]
    for k in range(4):
        dr.line([pts_d[k], pts_d[(k + 1) % 4]], fill=amber, width=3)
    dr.line([(mcx - 128, mcy), (mcx - 52, mcy)], fill=crim, width=3)
    dr.line([(mcx + 52, mcy), (mcx + 128, mcy)], fill=crim, width=3)
    dr.ellipse([mcx - 24, mcy - 24, mcx + 24, mcy + 24], outline=hi, width=2)
    # Lower horizontal telemetry segmented bars
    for row in range(4):
        ry = 336 + row * 30
        segs = 14
        fill_n = (11, 9, 13, 7)[row]
        for s in range(segs):
            x0 = 368 + s * 20
            col = crim if (s >= 10 and row == 2) else (amber if s < fill_n else (46, 18, 14))
            dr.rectangle([x0, ry, x0 + 14, ry + 18], fill=col)

    # Right panel: Optical servo aperture diagnostics + vertical column meters
    for col_i in range(6):
        bx = 716 + col_i * 44
        lvl = (0.82, 0.64, 0.91, 0.52, 0.78, 0.88)[col_i]
        dr.rectangle([bx, 68, bx + 26, 360], outline=dim, width=2)
        top_y = int(356 - lvl * 280)
        for seg_y in range(350, top_y, -16):
            c = crim if seg_y < 120 else amber
            dr.rectangle([bx + 4, seg_y - 10, bx + 22, seg_y], fill=c)
    # Bottom status ticks
    for k in range(10):
        x0 = 716 + k * 27
        dr.rectangle([x0, 396, x0 + 18, 456], outline=amber, fill=crim if k in (1, 6, 8) else (36, 14, 12), width=2)

    return _draw_scanlines(np.asarray(im, dtype=np.uint8), strength=0.18, step=3)


def synth_tie_ln_telemetry():
    """1024x512 Sienar TIE/ln Imperial Console (stark obsidian, crimson-rust & emerald scopes)."""
    W, H = 1024, 512
    im = Image.new("RGB", (W, H), (10, 11, 13))
    dr = ImageDraw.Draw(im)
    crim = (232, 54, 34)
    emr = (58, 224, 118)
    steel = (176, 190, 204)
    dim = (54, 62, 70)

    dr.rectangle([6, 6, W - 7, H - 7], outline=dim, width=3)
    dr.line([(340, 10), (340, H - 10)], fill=dim, width=4)
    dr.line([(684, 10), (684, H - 10)], fill=dim, width=4)

    # Left panel: Imperial octagonal threat radar scope (crimson + steel)
    cx, cy = 172, 256
    for r in (152, 112, 72, 34):
        _draw_oct(dr, cx, cy, r, crim if r == 72 else dim, width=2)
    for k in range(8):
        ar = math.radians(k * 45 + 22.5)
        dr.line([(cx + math.cos(ar) * 28, cy + math.sin(ar) * 28),
                 (cx + math.cos(ar) * 154, cy + math.sin(ar) * 154)], fill=dim, width=2)
    dr.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=emr)
    for bx, by in [(cx - 56, cy - 68), (cx + 78, cy - 40), (cx - 24, cy + 88), (cx + 42, cy + 52)]:
        dr.polygon([(bx, by - 8), (bx + 8, by), (bx, by + 8), (bx - 8, by)], fill=crim)

    # Center panel: Twin Ion Engine & Laser Charge Telemetry + Sienar Pitch Ladder
    mcx, mcy = 512, 232
    dr.ellipse([mcx - 122, mcy - 122, mcx + 122, mcy + 122], outline=steel, width=3)
    dr.ellipse([mcx - 76, mcy - 76, mcx + 76, mcy + 76], outline=dim, width=2)
    # Pitch bars
    for dy in (-64, -32, 0, 32, 64):
        w = 88 if dy == 0 else 44
        dr.line([(mcx - w, mcy + dy), (mcx - 16, mcy + dy)], fill=emr if dy == 0 else steel, width=3)
        dr.line([(mcx + 16, mcy + dy), (mcx + w, mcy + dy)], fill=emr if dy == 0 else steel, width=3)
    # Bottom twin ion thrust gauges
    for side, bx0 in ((-1, 368), (1, 532)):
        for k in range(9):
            x = bx0 + k * 14
            col = crim if k >= 7 else emr
            dr.rectangle([x, 386, x + 10, 452], fill=col if k < 8 else dim)

    # Right panel: Emerald vector targeting monitor & weapon capacitors
    for gy in range(56, 336, 28):
        dr.line([(708, gy), (996, gy)], fill=(18, 42, 28), width=1)
    for gx in range(708, 1000, 32):
        dr.line([(gx, 56), (gx, 336)], fill=(18, 42, 28), width=1)
    # Perspective trench targeting cone
    dr.line([(718, 324), (852, 186)], fill=emr, width=3)
    dr.line([(986, 324), (852, 186)], fill=emr, width=3)
    dr.line([(718, 68), (852, 186)], fill=emr, width=2)
    dr.line([(986, 68), (852, 186)], fill=emr, width=2)
    dr.rectangle([824, 158, 880, 214], outline=crim, width=3)
    # Illuminated Imperial square button matrix at bottom right
    for row in range(2):
        for col in range(6):
            bx = 716 + col * 46
            by = 368 + row * 54
            c = crim if (row == 0 and col in (0, 4)) else (emr if (row == 1 and col in (1, 2, 5)) else steel)
            dr.rectangle([bx, by, bx + 34, by + 38], outline=dim, fill=c if (row + col) % 2 == 0 else (26, 28, 32), width=2)

    return _draw_scanlines(np.asarray(im, dtype=np.uint8), strength=0.15, step=4)


def synth_sith_empire_telemetry():
    """1024x512 Sith Empire Crimson-Obsidian Geometric Flight Console."""
    W, H = 1024, 512
    im = Image.new("RGB", (W, H), (12, 4, 6))
    dr = ImageDraw.Draw(im)
    crim = (240, 24, 32)
    bright = (255, 118, 96)
    dim = (88, 14, 18)
    steel = (165, 170, 182)

    dr.rectangle([8, 8, W - 9, H - 9], outline=crim, width=3)
    # Angular diagonal dividers
    dr.line([(330, 10), (360, H - 10)], fill=crim, width=3)
    dr.line([(694, 10), (664, H - 10)], fill=crim, width=3)

    # Left panel: Sith Empire geometric 6-point hex-star radar
    cx, cy = 172, 256
    for r in (148, 104, 60):
        _draw_hex(dr, cx, cy, r, crim if r == 104 else dim, width=3 if r == 104 else 2)
    # Inner inverted Sith triangle
    tri = [(cx, cy - 92), (cx + 80, cy + 54), (cx - 80, cy + 54)]
    for k in range(3):
        dr.line([tri[k], tri[(k + 1) % 3]], fill=bright, width=3)
    for bx, by in [(cx - 48, cy - 36), (cx + 62, cy + 16), (cx - 12, cy + 78)]:
        dr.polygon([(bx, by - 9), (bx + 8, by + 6), (bx - 8, by + 6)], fill=crim)

    # Center panel: Predatory angular chevron lock & shield/weapon triangles
    mcx, mcy = 512, 224
    for s in (130, 90, 50):
        pts = [(mcx, mcy - s), (mcx + s * 1.15, mcy), (mcx, mcy + s * 0.72), (mcx - s * 1.15, mcy)]
        for k in range(4):
            dr.line([pts[k], pts[(k + 1) % 4]], fill=crim if s == 90 else dim, width=3)
    dr.line([(mcx - 140, mcy), (mcx - 42, mcy)], fill=bright, width=3)
    dr.line([(mcx + 42, mcy), (mcx + 140, mcy)], fill=bright, width=3)
    # Bottom symmetrical chevron energy bars
    for k in range(10):
        w_bar = 18 + k * 8
        y0 = 352 + k * 13
        col = bright if k > 6 else crim
        dr.line([(mcx - w_bar, y0), (mcx - 14, y0)], fill=col, width=7)
        dr.line([(mcx + 14, y0), (mcx + w_bar, y0)], fill=col, width=7)

    # Right panel: Angular Sith weapon & engine matrices
    for k in range(7):
        y0 = 56 + k * 56
        fill_w = int((0.86, 0.72, 0.94, 0.60, 0.82, 0.90, 0.68)[k] * 240)
        poly_bg = [(716, y0), (968, y0), (954, y0 + 34), (702, y0 + 34)]
        dr.polygon(poly_bg, outline=dim)
        poly_fg = [(718, y0 + 5), (718 + fill_w, y0 + 5), (708 + fill_w, y0 + 29), (708, y0 + 29)]
        dr.polygon(poly_fg, fill=crim if k != 2 else bright)
        dr.line([(978, y0 + 17), (998, y0 + 17)], fill=steel, width=4)

    return _draw_scanlines(np.asarray(im, dtype=np.uint8), strength=0.16, step=3)


def synth_umbaran_holo_arcs():
    """1024x512 Translucent Neon-Cyan Umbaran Holographic Control Arcs (RGB + Alpha)."""
    W, H = 1024, 512
    im = Image.new("RGB", (W, H), (0, 0, 0))
    al = Image.new("L", (W, H), 26)
    dr = ImageDraw.Draw(im)
    da = ImageDraw.Draw(al)

    cyan = (48, 224, 255)
    hi = (178, 248, 255)
    deep = (18, 128, 188)

    # Horizontal translucent holo bands
    for y in (28, 48, H - 48, H - 28):
        dr.line([(16, y), (W - 16, y)], fill=deep, width=3)
        da.line([(16, y), (W - 16, y)], fill=185, width=3)

    # 3 concentric Umbaran holographic circular glyph rings across the arc
    for cx, r0 in ((180, 138), (512, 162), (844, 138)):
        cy = 256
        for r, w, col, a in ((r0, 4, cyan, 235), (r0 * 0.78, 2, deep, 175), (r0 * 0.56, 3, hi, 245), (r0 * 0.30, 2, cyan, 210)):
            box = [cx - r, cy - r, cx + r, cy + r]
            dr.arc(box, 15, 165, fill=col, width=w)
            dr.arc(box, 195, 345, fill=col, width=w)
            da.arc(box, 15, 165, fill=a, width=w)
            da.arc(box, 195, 345, fill=a, width=w)
        # Radial tick spokes
        for ang_d in range(0, 360, 15):
            ar = math.radians(ang_d)
            r_in = r0 * (0.66 if ang_d % 45 == 0 else 0.80)
            r_out = r0 * 0.96
            p0 = (cx + math.cos(ar) * r_in, cy + math.sin(ar) * r_in)
            p1 = (cx + math.cos(ar) * r_out, cy + math.sin(ar) * r_out)
            dr.line([p0, p1], fill=hi if ang_d % 45 == 0 else cyan, width=2)
            da.line([p0, p1], fill=225 if ang_d % 45 == 0 else 155, width=2)
        # Central Umbaran holo core
        dr.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=hi, width=3)
        da.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=255, width=3)

    # Floating holographic waveform ticks between rings
    for bx_start in (326, 666):
        for k in range(12):
            y = 92 + k * 28
            w = 22 + int(18 * abs(math.sin(k * 0.75)))
            dr.line([(bx_start, y), (bx_start + w, y)], fill=cyan, width=4)
            da.line([(bx_start, y), (bx_start + w, y)], fill=215, width=4)

    im_glow = im.filter(ImageFilter.GaussianBlur(radius=2.0))
    rgb_arr = np.clip(np.asarray(im, dtype=np.float32) + np.asarray(im_glow, dtype=np.float32) * 0.65, 0, 255).astype(np.uint8)
    a_arr = np.asarray(al.filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.uint8)
    return rgb_arr, a_arr


# ==============================================================================
# 3. AUDITS, PACKING & DETERMINISTIC GLB EXPORT
# ==============================================================================

def assert_clean_names(objs, allowed_glass_names):
    """Guarantee ZERO opaque meshes/materials contain forbidden Godot glass/hud tokens."""
    allowed = set(allowed_glass_names)
    for obj in objs:
        nlow = obj.name.lower()
        if obj.name not in allowed:
            for tok in FORBIDDEN_OPAQUE_TOKENS:
                assert tok not in nlow, f"Forbidden token '{tok}' in opaque object name: {obj.name}"
        if obj.type == "MESH" and obj.data:
            for mat in obj.data.materials:
                if mat is None:
                    continue
                mlow = mat.name.lower()
                if obj.name not in allowed:
                    for tok in FORBIDDEN_OPAQUE_TOKENS:
                        assert tok not in mlow, f"Forbidden token '{tok}' in opaque material '{mat.name}' on '{obj.name}'"


def audit_clear_combat_window(opaque_objs, h_lim=15.0, v_min=-8.0, v_max=22.0):
    """Verify 100% clear center aiming reticle (+-15 deg H, -8..+22 deg V) from eye (0,0,0)."""
    bpy.context.view_layer.update()
    violations = []
    for obj in opaque_objs:
        if obj.type != "MESH" or obj.data is None:
            continue
        mw = obj.matrix_world
        verts = obj.data.vertices
        for poly in obj.data.polygons:
            pts = [mw @ verts[vi].co for vi in poly.vertices]
            pts.append(mw @ poly.center)
            for p in pts:
                if p.y <= 0.12:
                    continue
                h_deg = math.degrees(math.atan2(p.x, p.y))
                v_deg = math.degrees(math.atan2(p.z, p.y))
                if abs(h_deg) < h_lim and (v_min < v_deg < v_max):
                    violations.append((obj.name, round(h_deg, 1), round(v_deg, 1), round(p.x, 3), round(p.y, 3), round(p.z, 3)))
                    break
            if len(violations) >= 12:
                return violations
    return violations


def pack_all_images():
    for img in bpy.data.images:
        if img.packed_file is None and img.filepath:
            absp = bpy.path.abspath(img.filepath)
            if os.path.exists(absp):
                try:
                    img.pack()
                except Exception:
                    pass


def count_scene_tris():
    tot = 0
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data is not None:
            tot += sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)
    return tot


def has_existing_glass(objs):
    for obj in objs:
        if obj.type != "MESH" or obj.data is None:
            continue
        if any(tok in obj.name.lower() for tok in ("glass", "canopy", "window")):
            return True
        for mat in obj.data.materials:
            if mat and any(tok in mat.name.lower() for tok in ("glass", "canopy", "window")):
                return True
    return False


def export_cockpit_glb(out_path, label):
    pack_all_images()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=False,
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_image_quality=90,
        export_draco_mesh_compression_enable=False,
    )
    tris = count_scene_tris()
    kb = os.path.getsize(out_path) // 1024
    print(f"[EXPORTED_COCKPIT] {label:16s} -> {os.path.basename(out_path)} | tris={tris:6d} | size={kb:5d} KB")


def _import_existing_cockpit(glb_path):
    lib.clear_scene()
    assert os.path.exists(glb_path), f"Missing existing cockpit GLB: {glb_path}"
    bpy.ops.import_scene.gltf(filepath=glb_path)
    pack_all_images()
    existing = list(bpy.data.objects)
    glass_present = has_existing_glass(existing)
    print(f"[IMPORT] {os.path.basename(glb_path)}: {len(existing)} objs, tris={count_scene_tris()}, has_glass={glass_present}")
    return existing, glass_present


def _build_standard_glass_dome(name, mat, parent, y_fwd=0.84, y_aft=-0.34, rx=0.55, z_sill=-0.22, z_crown=0.39, z_aft_crown=0.45):
    """Build a sleek curved cockpit glazing shell tucked slightly outboard of canopy frame arches."""
    bm = bmesh.new()
    stations = []
    n_y = 14
    n_arc = 28
    for iy in range(n_y + 1):
        ty = iy / float(n_y)
        y = y_fwd * (1.0 - ty) + y_aft * ty
        # Smooth forward taper
        taper = 0.84 + 0.16 * math.sin(min(1.0, ty * 1.45) * math.pi * 0.5)
        r_cur = rx * taper
        zc = z_crown * (1.0 - ty) + z_aft_crown * ty
        if ty < 0.18:
            zc -= (0.18 - ty) * 0.18
        ring = []
        for ia in range(n_arc + 1):
            ang = math.radians(-10.0 + (200.0 * ia) / float(n_arc))
            px = math.cos(ang) * r_cur
            sa = math.sin(ang)
            if sa >= 0.0:
                pz = z_sill + (zc - z_sill) * (sa ** 0.86)
            else:
                pz = z_sill + sa * 0.06
            ring.append((px, y, pz))
        stations.append(ring)
    add_curved_glass_shell(bm, stations, mat_idx=0)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_layer].uv = (co.x * 0.8 + 0.5, co.y * 0.8 + 0.5)
    return make_uv_mesh_object(name, bm, [mat], parent=parent, smooth_deg=60.0, recalc_normals=True)


# ==============================================================================
# 4. JOB A -- UPGRADE THE 5 EXISTING "OPEN-SKY / ROOFLESS" AAA COCKPITS IN-PLACE
# ==============================================================================

def upgrade_razor_crest(cockpits_dir):
    """
    JOB A1: Razor Crest (razor_crest.glb)
    Iconic Mandalorian curved horseshoe overhead arch, twin swept A-pillars with
    overhead toggle panels, 3 recessed circular overhead dome utility lights +
    illuminated indicator bar at top center crown, weathered gunmetal & brushed steel.
    """
    glb_path = os.path.join(cockpits_dir, "razor_crest.glb")
    _, glass_present = _import_existing_cockpit(glb_path)

    m_gun = lib.make_pbr_hull_material(
        "RC_FrameGunmetal", base_rgb=(0.24, 0.26, 0.29), metallic=0.72,
        roughness=0.36, weather=0.62, panel_scale=6, style="gunmetal", size=2048, seed=811,
    )
    m_steel = lib.make_pbr_hull_material(
        "RC_BrushedSteel", base_rgb=(0.56, 0.58, 0.61), accent_rgb=(0.40, 0.42, 0.45),
        metallic=0.86, roughness=0.26, weather=0.45, panel_scale=8, style="military", size=1024, seed=812,
    )
    m_dark = lib.make_pbr_hull_material(
        "RC_BulkheadDark", base_rgb=(0.13, 0.14, 0.16), metallic=0.52,
        roughness=0.50, weather=0.40, panel_scale=6, style="gunmetal", size=1024, seed=813,
    )
    m_dome = lib.make_emissive_material("RC_DomeLampEm", rgb=(1.0, 0.91, 0.74), strength=4.6)
    m_amb = lib.make_emissive_material("RC_IndAmberEm", rgb=(1.0, 0.56, 0.14), strength=3.8)
    m_red = lib.make_emissive_material("RC_IndRedEm", rgb=(0.95, 0.18, 0.10), strength=3.4)
    mats = [m_gun, m_steel, m_dark, m_dome, m_amb, m_red]

    root = lib.make_empty("RC_OverheadUpgradeRoot")
    bm = bmesh.new()

    # 1. Iconic Mandalorian curved horseshoe overhead arch (crown at y=0.62, z=0.38 -> +31.5 deg!)
    horse_pts = []
    for k in range(33):
        t = k / 32.0
        ang = math.radians(-12.0 + 204.0 * t)
        ca, sa = math.cos(ang), math.sin(ang)
        px = -ca * 0.56
        py = 0.60 + 0.06 * math.sin(t * math.pi)
        pz = -0.22 + 0.605 * (max(0.0, sa) ** 0.88) if sa >= 0.0 else (-0.22 + sa * 0.14)
        horse_pts.append(Vector((px, py, pz)))
    append_swept_profile(bm, horse_pts, flanged_strut_profile(0.056, 0.044), aim_center=(0.0, 0.18, -0.08), mat_idx=0)
    # Brushed steel inner highlight molding along horseshoe inner edge
    horse_in = [p + (Vector((0.0, 0.18, -0.08)) - p).normalized() * 0.019 for p in horse_pts]
    append_swept_profile(bm, horse_in, beveled_rect_profile(0.022, 0.012, 0.30), aim_center=(0.0, 0.18, -0.08), mat_idx=1)
    add_rivet_row(bm, horse_pts, aim_center=(0.0, 0.18, -0.08), count=22, radius=0.0044, offset_in=0.021, side_offset=0.014, mat_idx=1)
    add_rivet_row(bm, horse_pts, aim_center=(0.0, 0.18, -0.08), count=22, radius=0.0044, offset_in=0.021, side_offset=-0.014, mat_idx=1)

    # 2. Twin swept A-pillars + side quarter mullions + aft bulkhead hoop
    for sx in (-1.0, 1.0):
        # Forward swept gunship A-pillar (|h_deg| >= 27 deg everywhere!)
        p_curve = eval_cubic_bezier(
            (sx * 0.50, 0.80, -0.24),
            (sx * 0.46, 0.76,  0.04),
            (sx * 0.40, 0.70,  0.24),
            (sx * 0.33, 0.63,  0.345),
            steps=26,
        )
        append_swept_profile(bm, p_curve, flanged_strut_profile(0.044, 0.036), aim_center=(0.0, 0.25, -0.05), mat_idx=0)
        add_rivet_row(bm, p_curve, aim_center=(0.0, 0.25, -0.05), count=10, radius=0.0038, offset_in=0.017, mat_idx=1)

        # Swept overhead roof side rail from horseshoe shoulder back to aft bulkhead hoop
        rail_pts = eval_cubic_bezier(
            (sx * 0.34, 0.62, 0.345),
            (sx * 0.40, 0.34, 0.415),
            (sx * 0.44, 0.02, 0.435),
            (sx * 0.47, -0.28, 0.425),
            steps=24,
        )
        append_swept_profile(bm, rail_pts, flanged_strut_profile(0.048, 0.040), aim_center=(0.0, 0.0, -0.10), mat_idx=0)

        # Side vertical quarter mullion + curved lower sill rail
        mull = eval_cubic_bezier(
            (sx * 0.57, 0.20, -0.25),
            (sx * 0.56, 0.20,  0.02),
            (sx * 0.51, 0.20,  0.24),
            (sx * 0.42, 0.18,  0.425),
            steps=24,
        )
        append_swept_profile(bm, mull, flanged_strut_profile(0.040, 0.034), aim_center=(0.0, 0.20, -0.06), mat_idx=0)

        sill = eval_cubic_bezier(
            (sx * 0.50, 0.80, -0.24),
            (sx * 0.56, 0.52, -0.24),
            (sx * 0.58, 0.16, -0.24),
            (sx * 0.56, -0.28, -0.23),
            steps=24,
        )
        append_swept_profile(bm, sill, beveled_rect_profile(0.042, 0.036, 0.25), aim_center=(0.0, 0.20, 0.10), mat_idx=2)

    # Aft overhead hoop & sculpted overhead ceiling roof deck
    aft_pts = []
    for k in range(29):
        t = k / 28.0
        ang = math.radians(-8.0 + 196.0 * t)
        aft_pts.append(Vector((-math.cos(ang) * 0.56, -0.28, -0.22 + 0.69 * max(0.0, math.sin(ang)) ** 0.86)))
    append_swept_profile(bm, aft_pts, flanged_strut_profile(0.056, 0.044), aim_center=(0.0, -0.28, -0.10), mat_idx=0)

    # Overhead armored roof deck & longitudinal structural ribs spanning y=0.60 back to y=-0.28
    for sx in (-0.18, 0.0, 0.18):
        z_drop = 0.028 if abs(sx) > 0.01 else 0.0
        spine = eval_cubic_bezier(
            (sx, 0.60, 0.388 - z_drop),
            (sx * 1.15, 0.34, 0.445 - z_drop),
            (sx * 1.25, 0.02, 0.468 - z_drop),
            (sx * 1.30, -0.28, 0.465 - z_drop),
            steps=24,
        )
        append_swept_profile(bm, spine, beveled_rect_profile(0.038 if sx == 0 else 0.028, 0.026, 0.28), aim_center=(0.0, 0.10, -0.20), mat_idx=2 if sx == 0 else 0)
    # Ceiling roof shell panel between left & right roof rails
    roof_rings = []
    for iy in range(11):
        ty = iy / 10.0
        y = 0.58 * (1.0 - ty) - 0.28 * ty
        half_w = 0.33 * (1.0 - ty) + 0.46 * ty
        zc = 0.395 * (1.0 - ty) + 0.472 * ty
        ring = []
        for ix in range(13):
            tx = (ix / 12.0) * 2.0 - 1.0
            ring.append((tx * half_w, y, zc - 0.046 * (tx * tx)))
        roof_rings.append(ring)
    add_solid_curved_shell(bm, roof_rings, thickness=0.022, aim_center=(0.0, 0.15, -0.10), closed_u=False, cap_end=False, mat_idx=2)

    # 3. Overhead Crown Pod + 3 RECESSED CIRCULAR OVERHEAD DOME UTILITY LIGHTS + INDICATOR BAR!
    pod_rot = Euler((math.radians(-22.0), 0.0, 0.0), "XYZ")
    lib.append_beveled_box(bm, (0.0, 0.54, 0.382), (0.34, 0.14, 0.036), bevel=0.008, segs=2, rot_euler=pod_rot, mat_idx=2)
    lib.append_beveled_box(bm, (0.0, 0.54, 0.394), (0.30, 0.12, 0.022), bevel=0.006, segs=2, rot_euler=pod_rot, mat_idx=0)
    lamp_n = Vector((0.0, -0.44, -0.90)).normalized()
    for lx in (-0.095, 0.0, 0.095):
        add_overhead_dome_lamp(bm, (lx, 0.545, 0.364), lamp_n, radius=0.027, mat_housing=0, mat_bezel=1, mat_em=3)

    # Illuminated Indicator Bar right along the front crown lip (z=0.358, y=0.605 -> +30.6 deg)
    ind_n = Vector((0.0, -0.58, -0.81)).normalized()
    ind_u = Vector((0.0, 0.81, -0.58)).normalized()
    add_indicator_bar(
        bm, (0.0, 0.605, 0.358), (1.0, 0.0, 0.0), ind_u, ind_n,
        width=0.25, height=0.022, tiles=10, mat_housing=2, mat_em_list=(4, 4, 3, 4, 5, 4, 3, 4, 4, 5),
    )

    # 4. Twin Overhead Toggle Switch Panels flanking the horseshoe shoulders
    for sx in (-1.0, 1.0):
        tc = Vector((sx * 0.255, 0.535, 0.355))
        tn = Vector((-sx * 0.36, -0.48, -0.80)).normalized()
        tr = Vector((sx * 0.82, -0.30, -0.48)).normalized()
        tu = tn.cross(tr).normalized()
        tr = tu.cross(tn).normalized()
        add_toggle_switch_bank(bm, tc, tr, tu, tn, count=6, spacing=0.019, mat_plate=2, mat_metal=1, mat_em_list=(4, 4, 5, 3, 4, 4))

    frame_obj = make_multi_mat_object("RC_OverheadFrame", bm, mats, parent=root, uv_scale=1.7, smooth_deg=34.0)
    new_objs = [frame_obj]
    glass_names = []
    if not glass_present:
        m_glass = make_cockpit_glass_material("RazorCrest_CanopyGlass", tint=(0.06, 0.09, 0.11), alpha=0.10)
        g_obj = _build_standard_glass_dome("RazorCrest_CanopyGlass", m_glass, root, y_fwd=0.83, y_aft=-0.28, rx=0.58, z_sill=-0.23, z_crown=0.39, z_aft_crown=0.46)
        new_objs.append(g_obj)
        glass_names.append(g_obj.name)

    assert_clean_names(new_objs, glass_names)
    viols = audit_clear_combat_window([frame_obj])
    assert len(viols) == 0, f"Razor Crest sightline blocked: {viols[:4]}"
    export_cockpit_glb(glb_path, "razor_crest")


def upgrade_arc170(cockpits_dir):
    """
    JOB A2: Republic ARC-170 (arc170.glb)
    Curved side sills, angled twin A-pillars, curved upper bow hoop & iconic central
    dorsal spine rib in weathered Republic white/gunmetal.
    """
    glb_path = os.path.join(cockpits_dir, "arc170.glb")
    _, glass_present = _import_existing_cockpit(glb_path)

    m_white = lib.make_pbr_hull_material(
        "ARC_RepublicWhite", base_rgb=(0.78, 0.77, 0.73), accent_rgb=(0.56, 0.14, 0.12),
        metallic=0.18, roughness=0.42, weather=0.55, panel_scale=6, style="military", size=2048, seed=821,
    )
    m_gun = lib.make_pbr_hull_material(
        "ARC_FrameGunmetal", base_rgb=(0.22, 0.24, 0.27), metallic=0.76,
        roughness=0.34, weather=0.45, panel_scale=8, style="gunmetal", size=1024, seed=822,
    )
    m_red = lib.make_pbr_hull_material(
        "ARC_CrimsonTrim", base_rgb=(0.54, 0.12, 0.11), metallic=0.22,
        roughness=0.42, weather=0.50, panel_scale=8, style="military", size=1024, seed=823,
    )
    m_cyan = lib.make_emissive_material("ARC_IndCyanEm", rgb=(0.30, 0.82, 1.0), strength=3.6)
    m_amb = lib.make_emissive_material("ARC_IndAmberEm", rgb=(1.0, 0.62, 0.16), strength=3.4)
    mats = [m_white, m_gun, m_red, m_cyan, m_amb]

    root = lib.make_empty("ARC_OverheadUpgradeRoot")
    bm = bmesh.new()

    # 1. Curved side sills + angled twin A-pillars
    for sx in (-1.0, 1.0):
        sill = eval_cubic_bezier(
            (sx * 0.48, 0.84, -0.22),
            (sx * 0.54, 0.48, -0.23),
            (sx * 0.55, 0.08, -0.23),
            (sx * 0.53, -0.34, -0.22),
            steps=26,
        )
        append_swept_profile(bm, sill, flanged_strut_profile(0.052, 0.042), aim_center=(0.0, 0.20, 0.12), mat_idx=1)
        # Republic white outer sill fairing
        sill_out = [p + Vector((sx * 0.018, 0.0, -0.008)) for p in sill]
        append_swept_profile(bm, sill_out, beveled_rect_profile(0.032, 0.028, 0.25), aim_center=(0.0, 0.20, 0.12), mat_idx=0)

        # Angled twin A-pillars (|h_deg| >= 25.8 deg everywhere!)
        apil = eval_cubic_bezier(
            (sx * 0.47, 0.84, -0.21),
            (sx * 0.43, 0.78,  0.04),
            (sx * 0.37, 0.71,  0.22),
            (sx * 0.31, 0.65,  0.345),
            steps=26,
        )
        append_swept_profile(bm, apil, flanged_strut_profile(0.044, 0.036), aim_center=(0.0, 0.26, -0.06), mat_idx=1)
        apil_w = [p + Vector((sx * 0.012, 0.012, 0.006)) for p in apil]
        append_swept_profile(bm, apil_w, beveled_rect_profile(0.024, 0.020, 0.28), aim_center=(0.0, 0.26, -0.06), mat_idx=0)
        add_rivet_row(bm, apil, aim_center=(0.0, 0.26, -0.06), count=10, radius=0.0036, offset_in=0.017, mat_idx=1)

        # Side upper canopy rail sweeping back to tandem aft hoop
        top_rail = eval_cubic_bezier(
            (sx * 0.31, 0.65, 0.345),
            (sx * 0.38, 0.34, 0.395),
            (sx * 0.42, 0.00, 0.410),
            (sx * 0.42, -0.34, 0.400),
            steps=24,
        )
        append_swept_profile(bm, top_rail, flanged_strut_profile(0.040, 0.034), aim_center=(0.0, 0.10, -0.10), mat_idx=1)

    # 2. Curved upper bow hoop across front-top (+29.3 deg elevation!)
    bow_pts = eval_cubic_bezier(
        (-0.31, 0.65, 0.345),
        (-0.14, 0.67, 0.382),
        ( 0.14, 0.67, 0.382),
        ( 0.31, 0.65, 0.345),
        steps=28,
    )
    append_swept_profile(bm, bow_pts, flanged_strut_profile(0.050, 0.040), aim_center=(0.0, 0.20, -0.06), mat_idx=1)
    bow_outer = [p + Vector((0.0, 0.014, 0.012)) for p in bow_pts]
    append_swept_profile(bm, bow_outer, beveled_rect_profile(0.036, 0.024, 0.30), aim_center=(0.0, 0.20, -0.06), mat_idx=0)
    add_rivet_row(bm, bow_pts, aim_center=(0.0, 0.20, -0.06), count=14, radius=0.0038, offset_in=0.019, mat_idx=0)

    # 3. Iconic Central Dorsal Spine Rib running straight back overhead!
    spine_pts = eval_cubic_bezier(
        (0.0, 0.66, 0.376),
        (0.0, 0.38, 0.432),
        (0.0, 0.02, 0.452),
        (0.0, -0.35, 0.445),
        steps=28,
    )
    append_swept_profile(bm, spine_pts, flanged_strut_profile(0.058, 0.048), aim_center=(0.0, 0.15, -0.25), mat_idx=1)
    spine_cap = [p + Vector((0.0, 0.0, 0.022)) for p in spine_pts]
    append_swept_profile(bm, spine_cap, beveled_rect_profile(0.042, 0.022, 0.30), aim_center=(0.0, 0.15, -0.25), mat_idx=0)
    spine_red = [p + Vector((0.0, 0.0, 0.032)) for p in spine_pts[4:-4]]
    append_swept_profile(bm, spine_red, beveled_rect_profile(0.018, 0.010, 0.25), aim_center=(0.0, 0.15, -0.25), mat_idx=2)

    # 4. Twin lateral reinforcement hoops (mid & aft tandem bulkhead)
    for y_h, z_top, r_x in ((0.18, 0.445, 0.54), (-0.34, 0.438, 0.53)):
        h_pts = []
        for k in range(29):
            ang = math.radians(-8.0 + 196.0 * (k / 28.0))
            h_pts.append(Vector((-math.cos(ang) * r_x, y_h, -0.22 + (z_top + 0.22) * (max(0.0, math.sin(ang)) ** 0.88))))
        append_swept_profile(bm, h_pts, flanged_strut_profile(0.044, 0.036), aim_center=(0.0, y_h, -0.08), mat_idx=1)

    # 5. Overhead Republic annunciator bar + dorsal switch cluster
    ind_n = Vector((0.0, -0.56, -0.83)).normalized()
    ind_u = Vector((0.0, 0.83, -0.56)).normalized()
    add_indicator_bar(
        bm, (0.0, 0.625, 0.362), (1.0, 0.0, 0.0), ind_u, ind_n,
        width=0.22, height=0.020, tiles=8, mat_housing=1, mat_em_list=(3, 3, 4, 3, 3, 4, 3, 3),
    )
    add_toggle_switch_bank(
        bm, (0.0, 0.47, 0.398), (1.0, 0.0, 0.0), Vector((0.0, 0.90, -0.44)).normalized(),
        Vector((0.0, -0.44, -0.90)).normalized(), count=6, spacing=0.018,
        mat_plate=1, mat_metal=0, mat_em_list=(3, 3, 4, 3, 3, 4),
    )

    frame_obj = make_multi_mat_object("ARC_OverheadFrame", bm, mats, parent=root, uv_scale=1.7, smooth_deg=34.0)
    new_objs = [frame_obj]
    glass_names = []
    if not glass_present:
        m_glass = make_cockpit_glass_material("ARC170_CanopyGlass", tint=(0.05, 0.10, 0.15), alpha=0.10)
        g_obj = _build_standard_glass_dome("ARC170_CanopyGlass", m_glass, root, y_fwd=0.85, y_aft=-0.34, rx=0.56, z_sill=-0.22, z_crown=0.39, z_aft_crown=0.45)
        new_objs.append(g_obj)
        glass_names.append(g_obj.name)

    assert_clean_names(new_objs, glass_names)
    viols = audit_clear_combat_window([frame_obj])
    assert len(viols) == 0, f"ARC-170 sightline blocked: {viols[:4]}"
    export_cockpit_glb(glb_path, "arc170")


def upgrade_firespray(cockpits_dir):
    """
    JOB A3: Slave I / Firespray-31 (firespray.glb)
    Bowed semicircular front-top ribs, twin swept side struts, armored top bulkhead brow
    & warm amber cockpit flood lamps.
    """
    glb_path = os.path.join(cockpits_dir, "firespray.glb")
    _, glass_present = _import_existing_cockpit(glb_path)

    m_slate = lib.make_pbr_hull_material(
        "FS_ArmorSlate", base_rgb=(0.30, 0.34, 0.32), accent_rgb=(0.48, 0.21, 0.15),
        metallic=0.56, roughness=0.40, weather=0.66, panel_scale=6, style="military", size=2048, seed=831,
    )
    m_gun = lib.make_pbr_hull_material(
        "FS_FrameGunmetal", base_rgb=(0.17, 0.18, 0.20), metallic=0.78,
        roughness=0.35, weather=0.52, panel_scale=8, style="gunmetal", size=1024, seed=832,
    )
    m_brass = lib.make_pbr_hull_material(
        "FS_WeatheredBrass", base_rgb=(0.48, 0.42, 0.30), metallic=0.80,
        roughness=0.34, weather=0.50, panel_scale=8, style="gunmetal", size=1024, seed=833,
    )
    m_flood = lib.make_emissive_material("FS_AmberFloodEm", rgb=(1.0, 0.54, 0.12), strength=4.8)
    m_red = lib.make_emissive_material("FS_WarnRedEm", rgb=(0.95, 0.16, 0.10), strength=3.4)
    mats = [m_slate, m_gun, m_brass, m_flood, m_red]

    root = lib.make_empty("FS_OverheadUpgradeRoot")
    bm = bmesh.new()

    # 1. Bowed semicircular front-top rib (classic Slave I curved dome rib!)
    front_rib = []
    for k in range(33):
        t = k / 32.0
        ang = math.radians(-10.0 + 200.0 * t)
        ca, sa = math.cos(ang), math.sin(ang)
        px = -ca * 0.59
        py = 0.58 + 0.13 * math.sin(t * math.pi)
        pz = -0.22 + 0.595 * (max(0.0, sa) ** 0.85) if sa >= 0.0 else (-0.22 + sa * 0.12)
        front_rib.append(Vector((px, py, pz)))
    append_swept_profile(bm, front_rib, flanged_strut_profile(0.056, 0.044), aim_center=(0.0, 0.16, -0.06), mat_idx=0)
    add_rivet_row(bm, front_rib, aim_center=(0.0, 0.16, -0.06), count=22, radius=0.0044, offset_in=0.021, mat_idx=2)

    # Secondary bowed semicircular mid rib & aft bulkhead arch
    for y_r, z_top, r_x, w_r in ((0.14, 0.47, 0.60, 0.050), (-0.32, 0.46, 0.58, 0.058)):
        r_pts = []
        for k in range(31):
            t = k / 30.0
            ang = math.radians(-10.0 + 200.0 * t)
            r_pts.append(Vector((-math.cos(ang) * r_x, y_r + 0.04 * math.sin(t * math.pi), -0.22 + (z_top + 0.22) * (max(0.0, math.sin(ang)) ** 0.86))))
        append_swept_profile(bm, r_pts, flanged_strut_profile(w_r, w_r * 0.82), aim_center=(0.0, y_r, -0.08), mat_idx=1)

    # 2. Armored Top Bulkhead Brow (curved Kuat armored eyebrow hood!)
    brow_rings = []
    for iy in range(10):
        ty = iy / 9.0
        y = 0.70 * (1.0 - ty) + 0.14 * ty
        half_w = 0.36 * (1.0 - ty) + 0.50 * ty
        zc = 0.368 * (1.0 - ty) + 0.478 * ty
        ring = []
        for ix in range(15):
            tx = (ix / 14.0) * 2.0 - 1.0
            ring.append((tx * half_w, y, zc - 0.068 * (tx * tx)))
        brow_rings.append(ring)
    add_solid_curved_shell(bm, brow_rings, thickness=0.024, aim_center=(0.0, 0.35, -0.10), closed_u=False, cap_end=False, mat_idx=0)
    # Thick beveled front brow lip molding
    brow_lip = eval_cubic_bezier(
        (-0.36, 0.66, 0.335),
        (-0.16, 0.71, 0.376),
        ( 0.16, 0.71, 0.376),
        ( 0.36, 0.66, 0.335),
        steps=28,
    )
    append_swept_profile(bm, brow_lip, flanged_strut_profile(0.062, 0.046), aim_center=(0.0, 0.18, -0.08), mat_idx=1)
    add_rivet_row(bm, brow_lip, aim_center=(0.0, 0.18, -0.08), count=16, radius=0.0044, offset_in=0.022, mat_idx=2)

    # 3. Twin Swept Side Struts + curved side sills + diagonal quarter braces
    for sx in (-1.0, 1.0):
        strut = eval_cubic_bezier(
            (sx * 0.52, 0.77, -0.22),
            (sx * 0.50, 0.74,  0.06),
            (sx * 0.44, 0.70,  0.24),
            (sx * 0.35, 0.66,  0.340),
            steps=26,
        )
        append_swept_profile(bm, strut, flanged_strut_profile(0.048, 0.038), aim_center=(0.0, 0.24, -0.06), mat_idx=1)
        add_rivet_row(bm, strut, aim_center=(0.0, 0.24, -0.06), count=10, radius=0.0038, offset_in=0.018, mat_idx=2)

        brace = eval_cubic_bezier(
            (sx * 0.59, 0.14, -0.22),
            (sx * 0.56, 0.32,  0.04),
            (sx * 0.48, 0.48,  0.24),
            (sx * 0.38, 0.58,  0.355),
            steps=24,
        )
        append_swept_profile(bm, brace, beveled_rect_profile(0.034, 0.028, 0.28), aim_center=(0.0, 0.22, -0.06), mat_idx=0)

        sill = eval_cubic_bezier(
            (sx * 0.52, 0.77, -0.22),
            (sx * 0.59, 0.48, -0.22),
            (sx * 0.60, 0.14, -0.22),
            (sx * 0.58, -0.32, -0.22),
            steps=24,
        )
        append_swept_profile(bm, sill, beveled_rect_profile(0.046, 0.038, 0.25), aim_center=(0.0, 0.20, 0.10), mat_idx=1)

    # 4. Warm Amber Cockpit Flood Lamps & Bounty-Hunter Overhead Switch Banks
    lamp_n = Vector((0.0, -0.48, -0.88)).normalized()
    for lx in (-0.175, 0.175):
        add_overhead_dome_lamp(bm, (lx, 0.59, 0.355), lamp_n, radius=0.030, mat_housing=1, mat_bezel=2, mat_em=3)
    # Center louvered amber floodlight strip under armored brow
    ind_n = Vector((0.0, -0.54, -0.84)).normalized()
    ind_u = Vector((0.0, 0.84, -0.54)).normalized()
    add_indicator_bar(
        bm, (0.0, 0.62, 0.362), (1.0, 0.0, 0.0), ind_u, ind_n,
        width=0.22, height=0.024, tiles=6, mat_housing=1, mat_em_list=(3, 3, 4, 3, 3, 4),
    )
    for sx in (-1.0, 1.0):
        tc = Vector((sx * 0.26, 0.46, 0.395))
        tn = Vector((-sx * 0.38, -0.35, -0.86)).normalized()
        tr = Vector((sx * 0.84, -0.24, -0.48)).normalized()
        tu = tn.cross(tr).normalized()
        tr = tu.cross(tn).normalized()
        add_toggle_switch_bank(bm, tc, tr, tu, tn, count=5, spacing=0.020, mat_plate=1, mat_metal=2, mat_em_list=(3, 3, 4, 3, 3))

    frame_obj = make_multi_mat_object("FS_OverheadFrame", bm, mats, parent=root, uv_scale=1.65, smooth_deg=34.0)
    new_objs = [frame_obj]
    glass_names = []
    if not glass_present:
        m_glass = make_cockpit_glass_material("Firespray_CanopyGlass", tint=(0.09, 0.08, 0.06), alpha=0.10)
        g_obj = _build_standard_glass_dome("Firespray_CanopyGlass", m_glass, root, y_fwd=0.82, y_aft=-0.32, rx=0.61, z_sill=-0.22, z_crown=0.39, z_aft_crown=0.47)
        new_objs.append(g_obj)
        glass_names.append(g_obj.name)

    assert_clean_names(new_objs, glass_names)
    viols = audit_clear_combat_window([frame_obj])
    assert len(viols) == 0, f"Firespray sightline blocked: {viols[:4]}"
    export_cockpit_glb(glb_path, "firespray")


def _bwing_pod_zc(y):
    """Exact analytical gyro-pod Z axis matching build_bwing_cockpit_v0255.py."""
    if y <= 0.16:
        return -0.105
    t = max(0.0, min(1.0, (y - 0.16) / 0.78))
    return -0.105 - 0.155 * (t ** 1.35)


def _bwing_pod_r(y):
    """Exact analytical gyro-pod outer radius matching build_bwing_cockpit_v0255.py."""
    if y <= -0.30:
        return 0.562
    if y <= 0.16:
        t = (y + 0.30) / 0.46
        return 0.562 - 0.014 * (t * t)
    t = max(0.0, min(1.0, (y - 0.16) / 0.785))
    return 0.548 * math.sqrt(max(0.036, 1.0 - (0.962 * t) ** 2.10))


def upgrade_bwing(cockpits_dir):
    """
    JOB A4: A/SF-01 B-Wing (bwing.glb)
    Cylindrical gyro-pod curved tubular hoop arches (matched analytically to existing
    bwing.glb cylinder!), twin curved side rails & overhead Rebel warning annunciator bar.
    """
    glb_path = os.path.join(cockpits_dir, "bwing.glb")
    _, glass_present = _import_existing_cockpit(glb_path)

    m_gun = lib.make_pbr_hull_material(
        "BW_GyroArchGunmetal", base_rgb=(0.24, 0.26, 0.29), metallic=0.74,
        roughness=0.33, weather=0.50, panel_scale=6, style="gunmetal", size=2048, seed=841,
    )
    m_hull = lib.make_pbr_hull_material(
        "BW_RebelArchHull", base_rgb=(0.76, 0.74, 0.69), accent_rgb=(0.66, 0.18, 0.14),
        metallic=0.22, roughness=0.44, weather=0.56, panel_scale=8, style="military", size=1024, seed=842,
    )
    m_red = lib.make_pbr_hull_material(
        "BW_AnodizedRedTrim", base_rgb=(0.62, 0.14, 0.12), metallic=0.62,
        roughness=0.32, weather=0.35, panel_scale=8, style="military", size=1024, seed=843,
    )
    m_amb = lib.make_emissive_material("BW_WarnAmberEm", rgb=(1.0, 0.64, 0.14), strength=3.8)
    m_wr = lib.make_emissive_material("BW_WarnRedEm", rgb=(0.96, 0.18, 0.12), strength=3.8)
    m_wg = lib.make_emissive_material("BW_WarnGreenEm", rgb=(0.26, 0.92, 0.42), strength=3.4)
    mats = [m_gun, m_hull, m_red, m_amb, m_wr, m_wg]

    root = lib.make_empty("BW_OverheadUpgradeRoot")
    bm = bmesh.new()

    def _gyro_hoop_pts(y_pos, r_in_off=0.016, ang_start=-16.0, ang_end=196.0, steps=32):
        zc = _bwing_pod_zc(y_pos)
        r = _bwing_pod_r(y_pos) - r_in_off
        pts = []
        for k in range(steps + 1):
            a = math.radians(ang_start + (ang_end - ang_start) * (k / float(steps)))
            pts.append(Vector((-math.cos(a) * r, y_pos, zc + math.sin(a) * r)))
        return pts

    # 1. Forward Gyro-Pod Curved Tubular Hoop Arch (y=0.52 -> top z=+0.335 -> +32.8 deg!)
    fwd_hoop = _gyro_hoop_pts(0.52, r_in_off=0.014, ang_start=-12.0, ang_end=192.0, steps=34)
    append_swept_profile(bm, fwd_hoop, tubular_rail_profile(0.022, segs=24), aim_center=(0.0, 0.52, _bwing_pod_zc(0.52)), mat_idx=0)
    # Outer beveled collar flange wrapping the tubular hoop
    fwd_outer = _gyro_hoop_pts(0.52, r_in_off=0.002, ang_start=-10.0, ang_end=190.0, steps=34)
    append_swept_profile(bm, fwd_outer, beveled_rect_profile(0.036, 0.016, 0.28), aim_center=(0.0, 0.52, _bwing_pod_zc(0.52)), mat_idx=1)

    # 2. Primary Mid Gyro-Ring Hoop (y=0.14) & Aft Gyro-Ring Hoop (y=-0.30)
    for y_h, rad_t in ((0.14, 0.025), (-0.30, 0.028)):
        hp = _gyro_hoop_pts(y_h, r_in_off=0.014, ang_start=-14.0, ang_end=194.0, steps=34)
        append_swept_profile(bm, hp, tubular_rail_profile(rad_t, segs=24), aim_center=(0.0, y_h, _bwing_pod_zc(y_h)), mat_idx=0)
        hp_out = _gyro_hoop_pts(y_h, r_in_off=0.002, ang_start=-12.0, ang_end=192.0, steps=34)
        append_swept_profile(bm, hp_out, beveled_rect_profile(0.044, 0.018, 0.28), aim_center=(0.0, y_h, _bwing_pod_zc(y_h)), mat_idx=1)

    # 3. Twin Curved Side Canopy Rails + Forward Swept Side Struts following analytical ogive!
    for sx in (-1.0, 1.0):
        # Upper-side longitudinal tubular rails at elevation angle 38 deg above pod axis
        rail_pts = []
        for k in range(29):
            y = 0.68 * (1.0 - k / 28.0) - 0.30 * (k / 28.0)
            zc = _bwing_pod_zc(y)
            r = _bwing_pod_r(y) - 0.015
            ang = math.radians(36.0 if y <= 0.52 else (36.0 - ((y - 0.52) / 0.16) * 46.0))
            px = sx * math.cos(ang) * r
            pz = zc + math.sin(ang) * r
            rail_pts.append(Vector((px, y, pz)))
        append_swept_profile(bm, rail_pts, flanged_strut_profile(0.036, 0.030), aim_center=(0.0, 0.15, -0.105), mat_idx=0)

        # Lower-side curved rail hugging sill edge
        low_pts = []
        for k in range(25):
            y = 0.68 * (1.0 - k / 24.0) - 0.30 * (k / 24.0)
            zc = _bwing_pod_zc(y)
            r = _bwing_pod_r(y) - 0.014
            ang = math.radians(-10.0)
            low_pts.append(Vector((sx * math.cos(ang) * r, y, zc + math.sin(ang) * r)))
        append_swept_profile(bm, low_pts, beveled_rect_profile(0.034, 0.026, 0.28), aim_center=(0.0, 0.15, -0.105), mat_idx=0)

        # Red anodized gyro grab handle along upper side rail
        grab_a = Vector((sx * 0.36, 0.44, 0.24))
        grab_b = Vector((sx * 0.40, 0.22, 0.28))
        lib.append_cylinder(bm, grab_a, grab_b, 0.0085, 0.0085, segs=24, mat_idx=2)

    # Dorsal overhead spine conduit joining forward, mid, and aft gyro hoops
    dorsal = []
    for k in range(25):
        y = 0.52 * (1.0 - k / 24.0) - 0.30 * (k / 24.0)
        dorsal.append(Vector((0.0, y, _bwing_pod_zc(y) + _bwing_pod_r(y) - 0.016)))
    append_swept_profile(bm, dorsal, flanged_strut_profile(0.044, 0.032), aim_center=(0.0, 0.10, -0.105), mat_idx=0)

    # 4. Overhead Rebel Warning Annunciator Bar slung cleanly under forward gyro hoop!
    # At y=0.50, z=0.312 -> v_deg = atan2(0.312, 0.50) = +32.0 deg (100% clear of +23 deg!)
    ann_n = Vector((0.0, -0.58, -0.81)).normalized()
    ann_u = Vector((0.0, 0.81, -0.58)).normalized()
    add_indicator_bar(
        bm, (0.0, 0.505, 0.312), (1.0, 0.0, 0.0), ann_u, ann_n,
        width=0.22, height=0.024, tiles=8, mat_housing=0, mat_em_list=(4, 3, 3, 5, 5, 3, 3, 4),
    )
    # Mounting brackets suspending annunciator bar to forward gyro hoop
    for sx in (-0.095, 0.095):
        lib.append_cylinder(bm, (sx, 0.508, 0.320), (sx, 0.520, 0.342), 0.006, 0.006, segs=24, mat_idx=2)

    # Overhead Rebel toggle bank aft of annunciator
    add_toggle_switch_bank(
        bm, (0.0, 0.34, 0.382), (1.0, 0.0, 0.0), Vector((0.0, 0.90, -0.44)).normalized(),
        Vector((0.0, -0.44, -0.90)).normalized(), count=6, spacing=0.019,
        mat_plate=0, mat_metal=1, mat_em_list=(3, 4, 5, 3, 5, 4),
    )

    frame_obj = make_multi_mat_object("BW_GyroOverheadFrame", bm, mats, parent=root, uv_scale=1.7, smooth_deg=34.0)
    new_objs = [frame_obj]
    glass_names = []
    if not glass_present:
        m_glass = make_cockpit_glass_material("BWing_CanopyGlass", tint=(0.05, 0.10, 0.13), alpha=0.10)
        g_obj = _build_standard_glass_dome("BWing_CanopyGlass", m_glass, root, y_fwd=0.72, y_aft=-0.30, rx=0.55, z_sill=-0.24, z_crown=0.35, z_aft_crown=0.45)
        new_objs.append(g_obj)
        glass_names.append(g_obj.name)

    assert_clean_names(new_objs, glass_names)
    viols = audit_clear_combat_window([frame_obj])
    assert len(viols) == 0, f"B-Wing sightline blocked: {viols[:4]}"
    export_cockpit_glb(glb_path, "bwing")


def upgrade_v19(cockpits_dir):
    """
    JOB A5: Clone Wars V-19 Torrent (v19.glb)
    Angular faceted twin struts, upper cross-header beam & Republic charcoal/white
    interior plating.
    """
    glb_path = os.path.join(cockpits_dir, "v19.glb")
    _, glass_present = _import_existing_cockpit(glb_path)

    m_char = lib.make_pbr_hull_material(
        "V19_CharcoalArmor", base_rgb=(0.17, 0.18, 0.21), metallic=0.68,
        roughness=0.38, weather=0.48, panel_scale=6, style="gunmetal", size=2048, seed=851,
    )
    m_white = lib.make_pbr_hull_material(
        "V19_RepWhitePlate", base_rgb=(0.80, 0.79, 0.75), accent_rgb=(0.60, 0.14, 0.14),
        metallic=0.20, roughness=0.40, weather=0.52, panel_scale=8, style="military", size=1024, seed=852,
    )
    m_blue = lib.make_emissive_material("V19_HoloBlueEm", rgb=(0.28, 0.78, 1.0), strength=3.6)
    m_gold = lib.make_emissive_material("V19_WarnGoldEm", rgb=(1.0, 0.68, 0.18), strength=3.5)
    mats = [m_char, m_white, m_blue, m_gold]

    root = lib.make_empty("V19_OverheadUpgradeRoot")
    bm = bmesh.new()

    # 1. Angular Faceted Twin Canopy Struts (crisp 2-segment polygonal Clone Wars pillars!)
    for sx in (-1.0, 1.0):
        # Lower angled segment -> faceted knee -> upper swept corner
        p0 = Vector((sx * 0.48, 0.80, -0.22))
        p1 = Vector((sx * 0.42, 0.74,  0.12))
        p2 = Vector((sx * 0.30, 0.63,  0.348))
        # Densify along straight faceted lines for crisp beveled miter transitions
        seg1 = [p0.lerp(p1, k / 12.0) for k in range(13)]
        seg2 = [p1.lerp(p2, k / 12.0) for k in range(1, 13)]
        pillar = seg1 + seg2
        append_swept_profile(bm, pillar, faceted_blade_profile(0.048, 0.038), aim_center=(0.0, 0.22, -0.05), mat_idx=0)
        # Republic white outer facet trim plate
        pillar_w = [p + Vector((sx * 0.014, 0.012, 0.004)) for p in pillar]
        append_swept_profile(bm, pillar_w, beveled_rect_profile(0.022, 0.018, 0.25), aim_center=(0.0, 0.22, -0.05), mat_idx=1)
        # Machined knee gusset plate
        lib.append_beveled_box(bm, p1 + Vector((sx * 0.008, 0.0, 0.0)), (0.042, 0.052, 0.046), bevel=0.006, segs=2, mat_idx=1)

        # Faceted upper roof side rail sweeping straight back to aft faceted bulkhead
        p3 = Vector((sx * 0.38, 0.14, 0.425))
        p4 = Vector((sx * 0.42, -0.32, 0.415))
        roof_rail = [p2.lerp(p3, k / 12.0) for k in range(13)] + [p3.lerp(p4, k / 12.0) for k in range(1, 13)]
        append_swept_profile(bm, roof_rail, faceted_blade_profile(0.046, 0.038), aim_center=(0.0, 0.10, -0.10), mat_idx=0)

        # Side faceted quarter strut & Republic charcoal/white interior side plating
        q_top = p3
        q_bot = Vector((sx * 0.53, 0.14, -0.22))
        q_pts = [q_bot.lerp(q_top, k / 12.0) for k in range(13)]
        append_swept_profile(bm, q_pts, faceted_blade_profile(0.042, 0.034), aim_center=(0.0, 0.14, -0.05), mat_idx=0)

        sill_pts = [
            Vector((sx * 0.48, 0.80, -0.22)),
            Vector((sx * 0.54, 0.46, -0.22)),
            Vector((sx * 0.54, 0.10, -0.22)),
            Vector((sx * 0.52, -0.32, -0.22)),
        ]
        sill_dense = []
        for idx in range(len(sill_pts) - 1):
            for k in range(8):
                sill_dense.append(sill_pts[idx].lerp(sill_pts[idx + 1], k / 8.0))
        sill_dense.append(sill_pts[-1])
        append_swept_profile(bm, sill_dense, beveled_rect_profile(0.048, 0.036, 0.25), aim_center=(0.0, 0.20, 0.10), mat_idx=0)
        # Republic white angled interior eave trim plates along upper roof
        lib.append_beveled_box(
            bm, (sx * 0.35, 0.38, 0.392), (0.068, 0.44, 0.022), bevel=0.004, segs=2,
            rot_euler=(math.radians(-8.0), math.radians(-sx * 24.0), math.radians(sx * 9.0)), mat_idx=1,
        )

    # 2. Faceted Upper Cross-Header Beam (trapezoidal Clone Wars brow at y=0.64, z=0.365 -> +29.7 deg!)
    h_pts = [
        Vector((-0.30, 0.63, 0.348)),
        Vector((-0.15, 0.655, 0.372)),
        Vector(( 0.15, 0.655, 0.372)),
        Vector(( 0.30, 0.63, 0.348)),
    ]
    header_dense = []
    for idx in range(len(h_pts) - 1):
        for k in range(10):
            header_dense.append(h_pts[idx].lerp(h_pts[idx + 1], k / 10.0))
    header_dense.append(h_pts[-1])
    append_swept_profile(bm, header_dense, faceted_blade_profile(0.056, 0.044), aim_center=(0.0, 0.20, -0.06), mat_idx=0)
    header_w = [p + Vector((0.0, 0.015, 0.012)) for p in header_dense]
    append_swept_profile(bm, header_w, beveled_rect_profile(0.038, 0.020, 0.28), aim_center=(0.0, 0.20, -0.06), mat_idx=1)

    # Faceted mid & aft overhead cross-beams + dorsal spine
    for y_b, hw_b, z_b in ((0.14, 0.38, 0.442), (-0.32, 0.42, 0.432)):
        b_pts = [
            Vector((-hw_b, y_b, z_b - 0.018)),
            Vector((-hw_b * 0.45, y_b, z_b)),
            Vector(( hw_b * 0.45, y_b, z_b)),
            Vector(( hw_b, y_b, z_b - 0.018)),
        ]
        bd = []
        for idx in range(len(b_pts) - 1):
            for k in range(8):
                bd.append(b_pts[idx].lerp(b_pts[idx + 1], k / 8.0))
        bd.append(b_pts[-1])
        append_swept_profile(bm, bd, faceted_blade_profile(0.048, 0.038), aim_center=(0.0, y_b, -0.10), mat_idx=0)
    # Central dorsal faceted spine
    sp = [Vector((0.0, 0.65, 0.376)).lerp(Vector((0.0, 0.14, 0.444)), k / 12.0) for k in range(13)]
    sp += [Vector((0.0, 0.14, 0.444)).lerp(Vector((0.0, -0.32, 0.434)), k / 12.0) for k in range(1, 13)]
    append_swept_profile(bm, sp, beveled_rect_profile(0.042, 0.028, 0.25), aim_center=(0.0, 0.10, -0.20), mat_idx=1)

    # 3. Overhead Republic Status Indicator Bar & Switch Cluster
    ind_n = Vector((0.0, -0.56, -0.83)).normalized()
    ind_u = Vector((0.0, 0.83, -0.56)).normalized()
    add_indicator_bar(
        bm, (0.0, 0.625, 0.358), (1.0, 0.0, 0.0), ind_u, ind_n,
        width=0.22, height=0.020, tiles=8, mat_housing=0, mat_em_list=(2, 2, 3, 2, 2, 3, 2, 2),
    )
    add_toggle_switch_bank(
        bm, (0.0, 0.47, 0.398), (1.0, 0.0, 0.0), Vector((0.0, 0.90, -0.44)).normalized(),
        Vector((0.0, -0.44, -0.90)).normalized(), count=6, spacing=0.018,
        mat_plate=0, mat_metal=1, mat_em_list=(2, 3, 2, 2, 3, 2),
    )

    frame_obj = make_multi_mat_object("V19_OverheadFrame", bm, mats, parent=root, uv_scale=1.7, smooth_deg=28.0)
    new_objs = [frame_obj]
    glass_names = []
    if not glass_present:
        m_glass = make_cockpit_glass_material("V19_CanopyGlass", tint=(0.05, 0.10, 0.14), alpha=0.10)
        g_obj = _build_standard_glass_dome("V19_CanopyGlass", m_glass, root, y_fwd=0.82, y_aft=-0.32, rx=0.55, z_sill=-0.22, z_crown=0.39, z_aft_crown=0.45)
        new_objs.append(g_obj)
        glass_names.append(g_obj.name)

    assert_clean_names(new_objs, glass_names)
    viols = audit_clear_combat_window([frame_obj])
    assert len(viols) == 0, f"V-19 sightline blocked: {viols[:4]}"
    export_cockpit_glb(glb_path, "v19")


# ==============================================================================
# 5. JOB B -- 5 BRAND-NEW FILM-REFERENCE DEDICATED COCKPITS (rot_y=0, eye=(0,0,0))
# ==============================================================================

def build_cis_droid(cockpits_dir):
    """
    JOB B1: Separatist / Imperial Droid Optical Sensor Bay (cis_droid.glb)
    For vulture, vulture_tpm, tridroid, hyena, tie_droid.
    ZERO human seat! Mechanical photoreceptor cavity, glowing crimson optical lens rings,
    side mechanical aperture blades & curved CIS tactical telemetry strip along lower rim.
    """
    lib.clear_scene()
    out_path = os.path.join(cockpits_dir, "cis_droid.glb")

    m_ti = lib.make_pbr_hull_material(
        "CIS_SensorGunmetal", base_rgb=(0.18, 0.20, 0.23), metallic=0.80,
        roughness=0.30, weather=0.45, panel_scale=6, style="gunmetal", size=2048, seed=901,
    )
    m_brz = lib.make_pbr_hull_material(
        "CIS_DroidBronze", base_rgb=(0.44, 0.34, 0.24), accent_rgb=(0.24, 0.26, 0.30),
        metallic=0.72, roughness=0.36, weather=0.52, panel_scale=8, style="military", size=1024, seed=902,
    )
    m_dark = lib.make_pbr_hull_material(
        "CIS_OpticalBaffle", base_rgb=(0.09, 0.10, 0.12), metallic=0.55,
        roughness=0.48, weather=0.30, panel_scale=8, style="gunmetal", size=1024, seed=903,
    )
    m_crim = lib.make_emissive_material("CIS_OpticCrimsonEm", rgb=(1.0, 0.12, 0.08), strength=5.0)
    m_amb = lib.make_emissive_material("CIS_OpticAmberEm", rgb=(1.0, 0.52, 0.10), strength=4.2)
    m_scr = make_display_material("CIS_TacticalScreen", synth_cis_droid_telemetry(), emissive_strength=2.8)
    m_glass = make_cockpit_glass_material("CISDroid_CanopyGlass", tint=(0.14, 0.04, 0.04), alpha=0.09)
    mats = [m_ti, m_brz, m_dark, m_crim, m_amb]

    root = lib.make_empty("CIS_DroidSensorBayRoot")
    bm = bmesh.new()

    # 1. Outer elliptical photoreceptor bezel & concentric glowing crimson optical lens rings
    # Clear opening at y=0.72: rx=0.39, rz=0.30 -> +-28.4 deg H, +-22.6 deg V (100% clear center!)
    def _optic_ring(y_pos, rx, rz, steps=48):
        return [
            Vector((math.cos(2.0 * math.pi * k / steps) * rx, y_pos, math.sin(2.0 * math.pi * k / steps) * rz + 0.015))
            for k in range(steps)
        ]

    # Inner glowing crimson calibration lens ring (strictly clear of +-15H x [-8..+22V]!)
    r_glow = _optic_ring(0.72, 0.445, 0.352, 48)
    append_swept_profile(bm, r_glow, beveled_rect_profile(0.014, 0.012, 0.30), aim_center=(0.0, 0.72, 0.015), closed_loop=True, mat_idx=3)
    # Primary machined optical barrel shroud ring
    r_main = _optic_ring(0.69, 0.475, 0.380, 48)
    append_swept_profile(bm, r_main, flanged_strut_profile(0.068, 0.056), aim_center=(0.0, 0.69, 0.015), closed_loop=True, mat_idx=0)
    # Secondary outer bronze-armored photoreceptor housing ring
    r_mid = _optic_ring(0.58, 0.555, 0.435, 48)
    append_swept_profile(bm, r_mid, flanged_strut_profile(0.078, 0.060), aim_center=(0.0, 0.58, 0.0), closed_loop=True, mat_idx=1)

    # Micrometer calibration ticks around optical ring
    for k in range(24):
        a = (2.0 * math.pi * k) / 24.0
        p0 = Vector((math.cos(a) * 0.448, 0.70, math.sin(a) * 0.355 + 0.015))
        p1 = Vector((math.cos(a) * 0.495, 0.67, math.sin(a) * 0.395 + 0.015))
        lib.append_cylinder(bm, p0, p1, 0.005, 0.004, segs=24, mat_idx=1 if k % 3 == 0 else 2)

    # 2. Enclosed 360-degree double-walled dark photoreceptor drum & rear droid processor core (NO human seat!)
    drum_stations = [
        (0.64, 0.55, 0.43),
        (0.32, 0.62, 0.48),
        (-0.10, 0.60, 0.47),
        (-0.48, 0.48, 0.38),
        (-0.62, 0.18, 0.16),
    ]
    drum_rings = []
    for ys, rx, rz in drum_stations:
        ring = []
        for k in range(36):
            a = (2.0 * math.pi * k) / 36.0
            ring.append((math.cos(a) * rx, ys, math.sin(a) * rz))
        drum_rings.append(ring)
    add_solid_curved_shell(bm, drum_rings, thickness=0.032, aim_center=(0.0, 0.0, 0.0), closed_u=True, cap_end=True, mat_idx=2)

    # Rear droid brain CPU core & braided cooling conduits behind sensor eye (visible in VR look-back)
    lib.append_cylinder(bm, (0.0, -0.58, -0.02), (0.0, -0.42, -0.02), 0.14, 0.11, segs=28, bevel=0.012, mat_idx=0)
    lib.append_cylinder(bm, (0.0, -0.43, -0.02), (0.0, -0.39, -0.02), 0.075, 0.072, segs=28, mat_idx=3)
    for k in range(6):
        a = math.radians(k * 60.0 + 30.0)
        p_a = Vector((math.cos(a) * 0.12, -0.46, math.sin(a) * 0.12))
        p_b = Vector((math.cos(a) * 0.48, -0.20, math.sin(a) * 0.36))
        lib.append_cylinder(bm, p_a, p_b, 0.018, 0.016, segs=24, mat_idx=1)

    # 3. Side Mechanical Aperture Blades (6 overlapping beveled shutter blades per side!)
    for sx in (-1.0, 1.0):
        for bi in range(5):
            ang_c = math.radians(-48.0 + bi * 24.0)
            y_b = 0.68 - bi * 0.008
            r_in = 0.415
            r_out = 0.56
            ca, sa = math.cos(ang_c), math.sin(ang_c)
            bx = sx * (r_in * 0.60 + r_out * 0.40) * ca
            bz = (r_in * 0.46 + r_out * 0.34) * sa + 0.015
            rot_e = Euler((0.0, math.radians(sx * 16.0), math.radians(-sx * (22.0 + bi * 8.0))), "XYZ")
            lib.append_beveled_box(bm, (bx, y_b, bz), (0.11, 0.018, 0.095), bevel=0.004, segs=2, rot_euler=rot_e, mat_idx=0 if bi % 2 == 0 else 1)
            # Hydraulic servo actuator rod driving each aperture blade
            p_act0 = Vector((sx * 0.55, 0.50, bz * 1.1))
            p_act1 = Vector((bx + sx * 0.02, y_b - 0.015, bz))
            lib.append_cylinder(bm, p_act0, p_act1, 0.009, 0.007, segs=24, mat_idx=1)

        # Twin upper auxiliary infrared rangefinder optic pods
        pod_c = Vector((sx * 0.38, 0.65, 0.275))
        lib.append_cylinder(bm, pod_c - Vector((0.0, 0.08, 0.0)), pod_c + Vector((0.0, 0.04, 0.0)), 0.044, 0.036, segs=28, bevel=0.005, mat_idx=0)
        lib.append_cylinder(bm, pod_c + Vector((0.0, 0.03, 0.0)), pod_c + Vector((0.0, 0.046, 0.0)), 0.024, 0.022, segs=28, mat_idx=3)
        lib.append_cylinder(bm, pod_c - Vector((0.0, 0.085, 0.0)), pod_c - Vector((0.0, 0.072, 0.0)), 0.022, 0.020, segs=24, mat_idx=4)

    # 4. Lower Diegetic CIS Tactical Telemetry Console Housing (z = -0.22..-0.36 -> below -18 deg!)
    cradle_pts = eval_cubic_bezier(
        (-0.46, 0.54, -0.25),
        (-0.22, 0.66, -0.26),
        ( 0.22, 0.66, -0.26),
        ( 0.46, 0.54, -0.25),
        steps=28,
    )
    append_swept_profile(bm, cradle_pts, flanged_strut_profile(0.085, 0.095), aim_center=(0.0, 0.15, 0.10), mat_idx=0)
    # Glowing crimson servo status strips flanking lower console
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(
            bm, (sx * 0.38, 0.55, -0.21), (0.09, 0.016, 0.014), bevel=0.002, segs=1,
            rot_euler=(0.0, 0.0, math.radians(-sx * 32.0)), mat_idx=3,
        )
    # Upper overhead optical status annunciator bar
    add_indicator_bar(
        bm, (0.0, 0.63, 0.348), (1.0, 0.0, 0.0), Vector((0.0, 0.80, -0.60)).normalized(),
        Vector((0.0, -0.60, -0.80)).normalized(), width=0.24, height=0.020, tiles=8,
        mat_housing=2, mat_em_list=(3, 4, 4, 3, 3, 4, 4, 3),
    )

    body_obj = make_multi_mat_object("CIS_SensorBayBody", bm, mats, parent=root, uv_scale=1.8, smooth_deg=34.0)

    # Curved CIS Tactical Telemetry Display Strip (custom UV!)
    bm_scr = bmesh.new()
    uv_l = bm_scr.loops.layers.uv.verify()
    scr_pts = eval_cubic_bezier(
        (-0.32, 0.575, -0.245),
        (-0.12, 0.635, -0.252),
        ( 0.12, 0.635, -0.252),
        ( 0.32, 0.575, -0.245),
        steps=24,
    )
    add_curved_uv_strip(bm_scr, uv_l, scr_pts, Vector((0.0, 0.34, 0.94)).normalized(), height=0.095, uv_rect=(0.0, 0.0, 1.0, 1.0), mat_idx=0)
    scr_obj = make_uv_mesh_object("CIS_TelemetryStrip", bm_scr, [m_scr], parent=root, smooth_deg=40.0)

    # Curved Optical Dome Lens
    bm_g = bmesh.new()
    g_rings = []
    for ir in range(10):
        tr = ir / 9.0
        r_f = 0.02 + 0.98 * tr
        y_g = 0.85 - 0.14 * (tr * tr)
        ring = []
        for ia in range(33):
            a = (2.0 * math.pi * ia) / 32.0
            ring.append((math.cos(a) * 0.48 * r_f, y_g, math.sin(a) * 0.385 * r_f + 0.015))
        g_rings.append(ring)
    add_curved_glass_shell(bm_g, g_rings, mat_idx=0)
    uv_g = bm_g.loops.layers.uv.verify()
    for f in bm_g.faces:
        for lp in f.loops:
            lp[uv_g].uv = (lp.vert.co.x + 0.5, lp.vert.co.z + 0.5)
    g_obj = make_uv_mesh_object("CISDroid_CanopyGlass", bm_g, [m_glass], parent=root, smooth_deg=60.0, recalc_normals=True)

    assert_clean_names([body_obj, scr_obj, g_obj], [g_obj.name])
    viols = audit_clear_combat_window([body_obj, scr_obj])
    assert len(viols) == 0, f"CIS Droid sightline blocked: {viols[:4]}"
    export_cockpit_glb(out_path, "cis_droid")


def build_vong_organic(cockpits_dir):
    """
    JOB B2: Yuuzhan Vong Living Cogni-Hood Bio-Cockpit (vong_organic.glb)
    For vong_coralskipper, vong_gunship.
    ZERO metal screens or TIE struts! Porous Yorik Coral ribs arching over FOV,
    bioluminescent molten-amber sensory nodes & pulsing plasma-vein control tendrils.
    """
    lib.clear_scene()
    out_path = os.path.join(cockpits_dir, "vong_organic.glb")

    m_coral = lib.make_pbr_hull_material(
        "Vong_YorikCoral", base_rgb=(0.45, 0.35, 0.26), accent_rgb=(0.68, 0.28, 0.11),
        metallic=0.04, roughness=0.78, weather=0.65, panel_scale=6, style="organic",
        size=2048, seed=911, emissive_rgb=(0.92, 0.36, 0.06), emissive_strength=1.1,
    )
    m_chitin = lib.make_pbr_hull_material(
        "Vong_DarkChitin", base_rgb=(0.24, 0.16, 0.13), accent_rgb=(0.46, 0.18, 0.10),
        metallic=0.05, roughness=0.62, weather=0.55, panel_scale=8, style="organic",
        size=1024, seed=912, emissive_rgb=(0.82, 0.24, 0.05), emissive_strength=0.6,
    )
    m_amber = lib.make_emissive_material("Vong_SensoryAmberEm", rgb=(1.0, 0.48, 0.08), strength=4.8)
    m_plasma = lib.make_emissive_material("Vong_PlasmaVeinEm", rgb=(0.98, 0.26, 0.06), strength=4.2)
    m_glass = make_cockpit_glass_material("Vong_CanopyGlass", tint=(0.14, 0.08, 0.04), alpha=0.10)
    mats = [m_coral, m_chitin, m_amber, m_plasma]

    root = lib.make_empty("Vong_CogniHoodRoot")
    bm = bmesh.new()

    # 1. Sculpted Porous Organic Yorik Coral Ribs Arching Over FOV (vaulted organic crown!)
    # Primary forward organic bone arch (z=0.35..0.39 at y=0.62 -> +31 deg!)
    for idx_r, (y_base, z_top, rx_r, ph) in enumerate((
        (0.62, 0.38, 0.56, 0.0),
        (0.30, 0.45, 0.59, 1.3),
        (-0.08, 0.48, 0.58, 2.5),
        (-0.42, 0.44, 0.54, 3.8),
    )):
        pts = []
        scs = []
        for k in range(33):
            t = k / 32.0
            ang = math.radians(-14.0 + 208.0 * t)
            ca, sa = math.cos(ang), math.sin(ang)
            wob_y = 0.032 * math.sin(t * math.pi * 3.0 + ph)
            wob_r = 1.0 + 0.045 * math.sin(t * math.pi * 4.0 + ph)
            px = -ca * rx_r * wob_r
            py = y_base + wob_y + (0.05 * math.sin(t * math.pi) if idx_r == 0 else 0.0)
            pz = -0.22 + (z_top + 0.22) * (max(0.0, sa) ** 0.86) if sa >= 0.0 else (-0.22 + sa * 0.14)
            pts.append(Vector((px, py, pz)))
            # Organic bone thickness bulge near roots and crown
            bulge = 1.18 - 0.24 * math.sin(t * math.pi) + 0.14 * math.cos(t * math.pi * 6.0 + ph)
            scs.append((bulge, bulge * 0.92))
        append_swept_profile(
            bm, pts, organic_rib_profile(0.062, 0.050, segs=24, lobe_amp=0.16, phase=ph),
            aim_center=(0.0, y_base, -0.08), scales=scs, mat_idx=0,
        )

    # Interwoven diagonal organic coral tendon struts & dorsal bone crest
    for sx in (-1.0, 1.0):
        # Sweeping organic cheek rib framing the sides (|h_deg| >= 26 deg!)
        cheek = eval_cubic_bezier(
            (sx * 0.50, 0.78, -0.22),
            (sx * 0.48, 0.74,  0.05),
            (sx * 0.42, 0.68,  0.24),
            (sx * 0.30, 0.62,  0.355),
            steps=26,
        )
        scs_c = [1.22 - 0.32 * (k / 26.0) for k in range(27)]
        append_swept_profile(bm, cheek, organic_rib_profile(0.056, 0.044, segs=24, lobe_amp=0.18, phase=sx), aim_center=(0.0, 0.25, -0.06), scales=scs_c, mat_idx=0)

        # Diagonal interlaced bone bridge linking front arch to mid arch
        diag = eval_cubic_bezier(
            (sx * 0.24, 0.63, 0.368),
            (sx * 0.36, 0.48, 0.410),
            (sx * 0.44, 0.32, 0.415),
            (sx * 0.48, 0.10, 0.365),
            steps=24,
        )
        append_swept_profile(bm, diag, organic_rib_profile(0.040, 0.034, segs=24, lobe_amp=0.15, phase=sx * 2.1), aim_center=(0.0, 0.20, -0.10), mat_idx=1)

    # Dorsal overhead bone ridge spine
    d_spine = eval_cubic_bezier(
        (0.0, 0.65, 0.382),
        (0.0, 0.32, 0.456),
        (0.0, -0.06, 0.482),
        (0.0, -0.42, 0.448),
        steps=26,
    )
    append_swept_profile(bm, d_spine, organic_rib_profile(0.064, 0.046, segs=24, lobe_amp=0.20, phase=0.7), aim_center=(0.0, 0.10, -0.20), mat_idx=0)

    # 2. Lower Sculpted Yorik Coral Bio-Cradle & Rear Living Seat Shell (z <= -0.19 at front!)
    cradle_rings = []
    cradle_stations = [
        (0.84, 0.34, -0.24, -0.40),
        (0.62, 0.54, -0.21, -0.45),
        (0.28, 0.59, -0.22, -0.48),
        (-0.14, 0.58, -0.22, -0.46),
        (-0.48, 0.48, -0.14, -0.36),
    ]
    for ys, rx, z_edge, z_bot in cradle_stations:
        ring = []
        for k in range(25):
            a = math.radians(180.0 + 180.0 * (k / 24.0))
            px = math.cos(a) * rx
            pz = z_edge + (z_edge - z_bot) * math.sin(a)
            # Subtle organic ripple
            pz += 0.012 * math.sin(k * 0.9 + ys * 5.0)
            ring.append((px, ys, pz))
        cradle_rings.append(ring)
    add_solid_curved_shell(bm, cradle_rings, thickness=0.030, aim_center=(0.0, 0.15, 0.10), closed_u=False, cap_end=False, mat_idx=1)

    # Thick porous rolled organic rim around lower cradle lip
    lip_pts = eval_cubic_bezier(
        (-0.52, 0.62, -0.21),
        (-0.26, 0.78, -0.215),
        ( 0.26, 0.78, -0.215),
        ( 0.52, 0.62, -0.21),
        steps=28,
    )
    append_swept_profile(bm, lip_pts, organic_rib_profile(0.072, 0.058, segs=24, lobe_amp=0.16, phase=1.1), aim_center=(0.0, 0.20, 0.15), mat_idx=0)

    # Rear enclosing double-walled organic Yorik Coral cocoon wall behind pilot
    rear_rings = []
    for k_y in range(6):
        ty = k_y / 5.0
        y = -0.38 - 0.24 * ty
        rad = 0.52 * math.sqrt(max(0.04, 1.0 - ty * ty * 0.92))
        ring = [(math.cos(2.0 * math.pi * i / 28.0) * rad, y, 0.06 + math.sin(2.0 * math.pi * i / 28.0) * rad * 0.84) for i in range(28)]
        rear_rings.append(ring)
    add_solid_curved_shell(bm, rear_rings, thickness=0.032, aim_center=(0.0, -0.10, 0.06), closed_u=True, cap_end=True, mat_idx=1)

    # 3. Pulsing Plasma-Vein Control Tendrils rising from lower organic cradle!
    for sx in (-1.0, 1.0):
        tendril = eval_cubic_bezier(
            (sx * 0.34, 0.64, -0.34),
            (sx * 0.28, 0.54, -0.28),
            (sx * 0.22, 0.44, -0.22),
            (sx * 0.18, 0.35, -0.25),
            steps=26,
        )
        t_scales = [1.25 - 0.52 * (k / 26.0) for k in range(27)]
        append_swept_profile(bm, tendril, organic_rib_profile(0.036, 0.032, segs=24, lobe_amp=0.14, phase=sx), aim_center=(0.0, 0.45, 0.0), scales=t_scales, mat_idx=1)
        # Spiraling bioluminescent plasma vein hugging each control tendril
        vein_pts = []
        for k, p in enumerate(tendril):
            ang = k * 0.65 * sx
            vein_pts.append(p + Vector((math.cos(ang) * 0.014, math.sin(ang) * 0.010, math.sin(ang) * 0.014)))
        append_swept_profile(bm, vein_pts, tubular_rail_profile(0.0055, segs=24), aim_center=(0.0, 0.45, 0.0), mat_idx=3)

        # Pulsing sensory plasma veins lacing the lower cradle sides
        cradle_vein = eval_cubic_bezier(
            (sx * 0.46, 0.56, -0.24),
            (sx * 0.32, 0.66, -0.26),
            (sx * 0.16, 0.69, -0.25),
            (sx * 0.04, 0.68, -0.24),
            steps=24,
        )
        append_swept_profile(bm, cradle_vein, tubular_rail_profile(0.007, segs=24), aim_center=(0.0, 0.20, 0.10), mat_idx=3)

    # 4. Bioluminescent Molten-Amber Sensory Nodes in Scalloped Coral Sockets!
    node_specs = [
        # Lower organic cradle sensory cluster (serving as living bio-HUD vitals)
        (0.00, 0.67, -0.235, 0.034, 2),
        (-0.11, 0.66, -0.238, 0.024, 3),
        ( 0.11, 0.66, -0.238, 0.024, 3),
        (-0.22, 0.63, -0.232, 0.026, 2),
        ( 0.22, 0.63, -0.232, 0.026, 2),
        (-0.33, 0.58, -0.225, 0.020, 3),
        ( 0.33, 0.58, -0.225, 0.020, 3),
        # Upper coral arch overhead bioluminescent cogni-nodes (z >= 0.34 -> >= +29 deg!)
        (0.00, 0.61,  0.352, 0.026, 2),
        (-0.13, 0.60, 0.344, 0.019, 3),
        ( 0.13, 0.60, 0.344, 0.019, 3),
    ]
    for nx, ny, nz, nr, m_idx in node_specs:
        # Scalloped coral socket ring
        lib.append_sphere(bm, (nx, ny + 0.012, nz), nr * 1.38, nr * 0.92, nr * 1.28, segs=24, rings=14, mat_idx=0)
        # Glowing teardrop sensory bulb nestled inside socket
        lib.append_sphere(bm, (nx, ny - 0.004, nz), nr * 0.92, nr * 0.72, nr * 0.86, segs=24, rings=14, mat_idx=m_idx)

    body_obj = make_multi_mat_object("Vong_CogniHoodBody", bm, mats, parent=root, uv_scale=1.9, smooth_deg=48.0)
    g_obj = _build_standard_glass_dome("Vong_CanopyGlass", m_glass, root, y_fwd=0.80, y_aft=-0.38, rx=0.59, z_sill=-0.22, z_crown=0.40, z_aft_crown=0.47)

    assert_clean_names([body_obj, g_obj], [g_obj.name])
    viols = audit_clear_combat_window([body_obj])
    assert len(viols) == 0, f"Vong Organic sightline blocked: {viols[:4]}"
    export_cockpit_glb(out_path, "vong_organic")


def build_tie_ln(cockpits_dir):
    """
    JOB B3: Authentic Sienar TIE/ln & First Order Octagonal Cockpit (tie_ln.glb)
    For tie_fighter, fo_tie, fo_tie_sf, tie_defender, tie_interceptor_181.
    Crisp beveled 8-spoke circular/octagonal viewport, riveted dark gunmetal spherical
    bulkhead, twin flight yoke handles, glowing Imperial tactical radar & threat displays.
    ZERO Interceptor wingtips outside the side windows!
    """
    lib.clear_scene()
    out_path = os.path.join(cockpits_dir, "tie_ln.glb")

    m_gun = lib.make_pbr_hull_material(
        "TIELN_ImperialGunmetal", base_rgb=(0.18, 0.20, 0.22), metallic=0.78,
        roughness=0.34, weather=0.46, panel_scale=6, style="gunmetal", size=2048, seed=921,
    )
    m_dark = lib.make_pbr_hull_material(
        "TIELN_BulkheadDark", base_rgb=(0.11, 0.12, 0.14), metallic=0.58,
        roughness=0.48, weather=0.38, panel_scale=8, style="gunmetal", size=1024, seed=922,
    )
    m_steel = lib.make_pbr_hull_material(
        "TIELN_SienarSteel", base_rgb=(0.48, 0.51, 0.55), metallic=0.86,
        roughness=0.26, weather=0.35, panel_scale=8, style="military", size=1024, seed=923,
    )
    m_red = lib.make_emissive_material("TIELN_ImpCrimsonEm", rgb=(0.96, 0.16, 0.12), strength=4.2)
    m_grn = lib.make_emissive_material("TIELN_ImpEmeraldEm", rgb=(0.20, 0.94, 0.44), strength=3.8)
    m_scr = make_display_material("TIELN_ConsoleScreen", synth_tie_ln_telemetry(), emissive_strength=2.6)
    m_glass = make_cockpit_glass_material("TIELN_CanopyGlass", tint=(0.05, 0.08, 0.10), alpha=0.10)
    mats = [m_gun, m_dark, m_steel, m_red, m_grn]

    root = lib.make_empty("TIELN_PodCockpitRoot")
    bm = bmesh.new()

    # Spherical TIE ball center & radius
    sph_c = Vector((0.0, 0.05, 0.01))
    sph_r = 0.72

    def _on_tie_sphere(angle_rad, polar_deg):
        """Point on the TIE forward spherical viewport at azimuth angle_rad and polar angle from +Y."""
        pr = math.radians(polar_deg)
        x = math.cos(angle_rad) * math.sin(pr) * sph_r
        z = math.sin(angle_rad) * math.sin(pr) * sph_r
        y = math.cos(pr) * sph_r
        return sph_c + Vector((x, y, z))

    # 1. Iconic 8-Spoke Circular/Octagonal Imperial Viewport Frame!
    # Inner octagonal ring at polar=29.5 deg -> flat-to-flat clear half-angle ~24.6 deg (100% clear of +-15H x -8..+22V!)
    # Outer circular bulkhead pressure ring at polar=54.0 deg!
    inner_oct = []
    oct_verts = []
    for k in range(8):
        a = math.radians(22.5 + k * 45.0)
        oct_verts.append(_on_tie_sphere(a, 29.5))
    for k in range(8):
        p_a = oct_verts[k]
        p_b = oct_verts[(k + 1) % 8]
        for s in range(4):
            inner_oct.append(p_a.lerp(p_b, s / 4.0))
    append_swept_profile(bm, inner_oct, flanged_strut_profile(0.034, 0.028), aim_center=sph_c, closed_loop=True, mat_idx=0)

    # Outer heavy riveted circular pressure bulkhead ring (48 segments)
    outer_ring = [_on_tie_sphere(2.0 * math.pi * k / 48.0, 54.0) for k in range(48)]
    append_swept_profile(bm, outer_ring, flanged_strut_profile(0.068, 0.056), aim_center=sph_c, closed_loop=True, mat_idx=0)
    add_rivet_row(bm, outer_ring, aim_center=sph_c, count=32, radius=0.0046, offset_in=0.026, mat_idx=2)

    # 8 Beveled Radial Spokes connecting octagon vertices outward to the circular bulkhead ring!
    for k in range(8):
        a = math.radians(22.5 + k * 45.0)
        spoke_pts = [_on_tie_sphere(a, 29.5 + (54.5 - 29.5) * (s / 12.0)) for s in range(13)]
        append_swept_profile(bm, spoke_pts, flanged_strut_profile(0.036, 0.030), aim_center=sph_c, mat_idx=0)
        add_rivet_row(bm, spoke_pts, aim_center=sph_c, count=6, radius=0.0036, offset_in=0.015, mat_idx=2)
        # Corner gusset collar where spoke meets inner octagon
        lib.append_sphere(bm, oct_verts[k], 0.020, 0.016, 0.020, segs=24, rings=12, mat_idx=2)

    # 2. Enclosed Double-Walled Riveted Dark Gunmetal Spherical Interior Hull Bulkhead (polar 54..170 deg)
    hull_rings = []
    for ip in range(13):
        pol = 54.0 + (170.0 - 54.0) * (ip / 12.0)
        ring = [_on_tie_sphere(2.0 * math.pi * k / 40.0, pol) for k in range(40)]
        hull_rings.append(ring)
    add_solid_curved_shell(bm, hull_rings, thickness=0.034, aim_center=sph_c, closed_u=True, cap_end=True, mat_idx=1)

    # Structural circumferential interior bulkhead ribs inside TIE sphere
    for pol_rib in (78.0, 112.0, 144.0):
        rib = [_on_tie_sphere(2.0 * math.pi * k / 40.0, pol_rib) for k in range(40)]
        append_swept_profile(bm, rib, beveled_rect_profile(0.042, 0.034, 0.25), aim_center=sph_c, closed_loop=True, mat_idx=0)

    # Iconic circular top-entry dorsal hatch ring overhead (z ~ +0.62, y ~ -0.02)
    hatch_pts = [Vector((math.cos(2.0 * math.pi * k / 32.0) * 0.28, -0.02 + math.sin(2.0 * math.pi * k / 32.0) * 0.28, 0.58)) for k in range(32)]
    append_swept_profile(bm, hatch_pts, flanged_strut_profile(0.046, 0.036), aim_center=(0.0, -0.02, 0.0), closed_loop=True, mat_idx=0)
    # Armored Imperial pilot seat behind eye (visible in VR look-back)
    lib.append_beveled_box(bm, (0.0, -0.34, -0.22), (0.38, 0.10, 0.56), bevel=0.025, segs=2, rot_euler=(math.radians(-12.0), 0.0, 0.0), mat_idx=1)
    lib.append_beveled_box(bm, (0.0, -0.38, 0.14), (0.24, 0.09, 0.18), bevel=0.022, segs=2, mat_idx=0)

    # 3. Recessed Sienar Lower Console & Glowing Red/Emerald Instrument Jewels (z <= -0.20!)
    lib.append_beveled_box(bm, (0.0, 0.56, -0.34), (0.58, 0.26, 0.20), bevel=0.018, segs=2, rot_euler=(math.radians(20.0), 0.0, 0.0), mat_idx=0)
    # Flanking side cheek instrument consoles
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(
            bm, (sx * 0.42, 0.36, -0.32), (0.18, 0.38, 0.18), bevel=0.016, segs=2,
            rot_euler=(math.radians(10.0), math.radians(-sx * 24.0), math.radians(-sx * 28.0)), mat_idx=1,
        )
        # Overhead cheek status jewels (red/emerald Imperial indicator clusters!)
        for k in range(5):
            jc = Vector((sx * (0.28 + k * 0.028), 0.56 - k * 0.015, -0.22 - k * 0.012))
            lib.append_cylinder(bm, jc, jc + Vector((0.0, -0.014, 0.008)), 0.009, 0.007, segs=24, mat_idx=2)
            lib.append_cylinder(bm, jc + Vector((0.0, -0.012, 0.007)), jc + Vector((0.0, -0.019, 0.010)), 0.006, 0.005, segs=24, mat_idx=3 if k % 2 == 0 else 4)

    # Overhead Imperial warning annunciator bar tucked right above top octagon edge (y=0.60, z=0.382 -> +32.5 deg!)
    add_indicator_bar(
        bm, (0.0, 0.60, 0.382), (1.0, 0.0, 0.0), Vector((0.0, 0.78, -0.62)).normalized(),
        Vector((0.0, -0.62, -0.78)).normalized(), width=0.22, height=0.020, tiles=8,
        mat_housing=1, mat_em_list=(3, 3, 4, 4, 4, 4, 3, 3),
    )

    # 4. Authentic Twin Sienar TIE Flight Yoke Handles & Center Column!
    lib.append_cylinder(bm, (0.0, 0.44, -0.52), (0.0, 0.39, -0.32), 0.032, 0.026, segs=24, bevel=0.005, mat_idx=1)
    lib.append_beveled_box(bm, (0.0, 0.39, -0.31), (0.26, 0.055, 0.045), bevel=0.008, segs=2, mat_idx=0)
    for sx in (-1.0, 1.0):
        # Angled TIE yoke grip handles with red thumb fire triggers
        lib.append_cylinder(bm, (sx * 0.125, 0.385, -0.31), (sx * 0.145, 0.365, -0.215), 0.019, 0.016, segs=24, bevel=0.004, mat_idx=1)
        lib.append_cylinder(bm, (sx * 0.140, 0.360, -0.228), (sx * 0.145, 0.342, -0.222), 0.0065, 0.0055, segs=24, mat_idx=3)

    body_obj = make_multi_mat_object("TIELN_CockpitBody", bm, mats, parent=root, uv_scale=1.7, smooth_deg=34.0)

    # 5. Recessed Imperial Tactical Radar & Threat Displays (3 angled MFD quads!)
    bm_scr = bmesh.new()
    uv_l = bm_scr.loops.layers.uv.verify()
    # Center tactical pitch/ion screen
    c_n = Vector((0.0, -0.82, 0.57)).normalized()
    c_u = Vector((0.0, 0.57, 0.82)).normalized()
    add_uv_quad(bm_scr, uv_l, (0.0, 0.515, -0.258), (1.0, 0.0, 0.0), c_u, c_n, 0.175, 0.105, uv_rect=(0.335, 0.02, 0.665, 0.98), mat_idx=0)
    # Left octagonal threat radar scope
    l_n = Vector((0.36, -0.78, 0.51)).normalized()
    l_r = Vector((0.91, 0.41, 0.0)).normalized()
    l_u = l_n.cross(l_r).normalized()
    l_r = l_u.cross(l_n).normalized()
    add_uv_quad(bm_scr, uv_l, (-0.185, 0.495, -0.255), l_r, l_u, l_n, 0.145, 0.105, uv_rect=(0.01, 0.02, 0.33, 0.98), mat_idx=0)
    # Right emerald vector targeting monitor
    r_n = Vector((-0.36, -0.78, 0.51)).normalized()
    r_r = Vector((0.91, -0.41, 0.0)).normalized()
    r_u = r_n.cross(r_r).normalized()
    r_r = r_u.cross(r_n).normalized()
    add_uv_quad(bm_scr, uv_l, (0.185, 0.495, -0.255), r_r, r_u, r_n, 0.145, 0.105, uv_rect=(0.67, 0.02, 0.99, 0.98), mat_idx=0)
    scr_obj = make_uv_mesh_object("TIELN_TacticalDisplays", bm_scr, [m_scr], parent=root, smooth_deg=0.0)

    # Spherical Glazing Dome tucked cleanly into the 8-spoke outer ring
    bm_g = bmesh.new()
    g_rings = []
    for ip in range(10):
        pol = 1.2 + (54.0 - 1.2) * (ip / 9.0)
        g_rings.append([_on_tie_sphere(2.0 * math.pi * k / 40.0, pol) + Vector((0.0, 0.018, 0.0)) for k in range(41)])
    add_curved_glass_shell(bm_g, g_rings, mat_idx=0)
    uv_g = bm_g.loops.layers.uv.verify()
    for f in bm_g.faces:
        for lp in f.loops:
            lp[uv_g].uv = (lp.vert.co.x + 0.5, lp.vert.co.z + 0.5)
    g_obj = make_uv_mesh_object("TIELN_CanopyGlass", bm_g, [m_glass], parent=root, smooth_deg=60.0, recalc_normals=True)

    assert_clean_names([body_obj, scr_obj, g_obj], [g_obj.name])
    viols = audit_clear_combat_window([body_obj, scr_obj])
    assert len(viols) == 0, f"TIE/ln sightline blocked: {viols[:4]}"
    export_cockpit_glb(out_path, "tie_ln")


def build_sith_empire(cockpits_dir):
    """
    JOB B4: Sith Empire Angular Obsidian War-Cockpit (sith_empire.glb)
    For sith_fighter, sith_interceptor, sith_bomber, sith_fury, scimitar.
    Predatory razor-faceted dark obsidian & brushed titanium pillars, V-notched wide
    combat visor, crimson backlit Sith geometric flight console, twin angular throttle sticks
    & recessed crimson warning lamps.
    """
    lib.clear_scene()
    out_path = os.path.join(cockpits_dir, "sith_empire.glb")

    m_obs = lib.make_pbr_hull_material(
        "Sith_ObsidianArmor", base_rgb=(0.10, 0.10, 0.12), accent_rgb=(0.36, 0.07, 0.09),
        metallic=0.78, roughness=0.25, weather=0.35, panel_scale=6, style="gunmetal", size=2048, seed=931,
    )
    m_ti = lib.make_pbr_hull_material(
        "Sith_BrushedTitanium", base_rgb=(0.56, 0.58, 0.62), metallic=0.88,
        roughness=0.22, weather=0.28, panel_scale=8, style="military", size=1024, seed=932,
    )
    m_dark = lib.make_pbr_hull_material(
        "Sith_MatteChassis", base_rgb=(0.07, 0.07, 0.09), metallic=0.52,
        roughness=0.50, weather=0.30, panel_scale=8, style="gunmetal", size=1024, seed=933,
    )
    m_crim = lib.make_emissive_material("Sith_CrimsonLightEm", rgb=(1.0, 0.09, 0.12), strength=5.0)
    m_ember = lib.make_emissive_material("Sith_EmberWarnEm", rgb=(1.0, 0.34, 0.08), strength=4.2)
    m_scr = make_display_material("Sith_GeometricScreen", synth_sith_empire_telemetry(), emissive_strength=2.9)
    m_glass = make_cockpit_glass_material("SithEmpire_CanopyGlass", tint=(0.08, 0.03, 0.04), alpha=0.11)
    mats = [m_obs, m_ti, m_dark, m_crim, m_ember]

    root = lib.make_empty("Sith_WarCockpitRoot")
    bm = bmesh.new()

    def _dense_poly(pts, per_seg=10):
        out = []
        for idx in range(len(pts) - 1):
            a, b = Vector(pts[idx]), Vector(pts[idx + 1])
            for k in range(per_seg):
                out.append(a.lerp(b, k / float(per_seg)))
        out.append(Vector(pts[-1]))
        return out

    # 1. Predatory Razor-Faceted V-Notched Visor Brow & Swept Obsidian/Titanium A-Pillars!
    # Center V-notch vertex at (0.0, 0.68, 0.356) -> +27.6 deg (menacing Sith chevron right in FOV, 100% clear of +22 deg!)
    brow_dense = _dense_poly([
        (-0.34, 0.64, 0.340),
        (-0.16, 0.67, 0.374),
        ( 0.00, 0.68, 0.356),
        ( 0.16, 0.67, 0.374),
        ( 0.34, 0.64, 0.340),
    ], per_seg=8)
    append_swept_profile(bm, brow_dense, faceted_blade_profile(0.060, 0.048), aim_center=(0.0, 0.18, -0.06), mat_idx=0)
    # Brushed titanium razor accent edge inlaid along the brow underside
    brow_ti = [p + Vector((0.0, -0.012, -0.014)) for p in brow_dense]
    append_swept_profile(bm, brow_ti, beveled_rect_profile(0.016, 0.010, 0.25), aim_center=(0.0, 0.18, -0.06), mat_idx=1)

    for sx in (-1.0, 1.0):
        # Predatory angular swept A-pillars (|h_deg| >= 27 deg!)
        apil = _dense_poly([
            (sx * 0.50, 0.80, -0.21),
            (sx * 0.45, 0.74,  0.08),
            (sx * 0.34, 0.64,  0.340),
        ], per_seg=10)
        append_swept_profile(bm, apil, faceted_blade_profile(0.056, 0.044), aim_center=(0.0, 0.22, -0.05), mat_idx=0)
        # Brushed titanium inner bevel blade along each A-pillar
        apil_ti = [p + Vector((-sx * 0.014, -0.012, 0.0)) for p in apil]
        append_swept_profile(bm, apil_ti, beveled_rect_profile(0.016, 0.012, 0.25), aim_center=(0.0, 0.22, -0.05), mat_idx=1)
        # Crimson glowing vertical status slot embedded in upper miter joint
        lib.append_beveled_box(
            bm, (sx * 0.365, 0.635, 0.275), (0.012, 0.010, 0.062), bevel=0.002, segs=1,
            rot_euler=(math.radians(-18.0), math.radians(sx * 20.0), math.radians(-sx * 24.0)), mat_idx=3,
        )

        # Swept angular side visor rails & aft triangular quarter-strut
        roof_r = _dense_poly([
            (sx * 0.34, 0.64, 0.340),
            (sx * 0.42, 0.16, 0.425),
            (sx * 0.46, -0.34, 0.415),
        ], per_seg=10)
        append_swept_profile(bm, roof_r, faceted_blade_profile(0.052, 0.042), aim_center=(0.0, 0.10, -0.10), mat_idx=0)

        q_strut = _dense_poly([
            (sx * 0.56, 0.24, -0.22),
            (sx * 0.50, 0.20,  0.14),
            (sx * 0.42, 0.16,  0.425),
        ], per_seg=8)
        append_swept_profile(bm, q_strut, faceted_blade_profile(0.046, 0.036), aim_center=(0.0, 0.20, -0.05), mat_idx=0)

        # Armored polygonal side wall cheeks enclosing lower cockpit
        lib.append_beveled_box(
            bm, (sx * 0.52, 0.16, -0.34), (0.08, 1.06, 0.28), bevel=0.014, segs=2,
            rot_euler=(0.0, math.radians(-sx * 16.0), 0.0), mat_idx=2,
        )
        # Crimson light-pipe trim racing along side sills
        sill_em = _dense_poly([(sx * 0.47, 0.72, -0.22), (sx * 0.51, 0.24, -0.22), (sx * 0.49, -0.24, -0.22)], per_seg=8)
        append_swept_profile(bm, sill_em, beveled_rect_profile(0.010, 0.008, 0.25), aim_center=(0.0, 0.20, 0.10), mat_idx=3)

    # Dorsal obsidian armor spine & enclosed angular aft bulkhead + Sith throne seat
    d_spine = _dense_poly([(0.0, 0.68, 0.356), (0.0, 0.20, 0.448), (0.0, -0.36, 0.435)], per_seg=10)
    append_swept_profile(bm, d_spine, faceted_blade_profile(0.068, 0.044), aim_center=(0.0, 0.10, -0.20), mat_idx=0)
    # Aft polygonal bulkhead enclosing rear of war-cockpit
    aft_arch = _dense_poly([
        (-0.52, -0.36, -0.24),
        (-0.46, -0.34,  0.415),
        ( 0.00, -0.36,  0.440),
        ( 0.46, -0.34,  0.415),
        ( 0.52, -0.36, -0.24),
    ], per_seg=8)
    append_swept_profile(bm, aft_arch, faceted_blade_profile(0.066, 0.054), aim_center=(0.0, -0.36, -0.10), mat_idx=0)
    lib.append_beveled_box(bm, (0.0, -0.44, 0.06), (0.98, 0.08, 0.82), bevel=0.018, segs=2, mat_idx=2)
    # High-winged Sith pilot seat behind eye
    lib.append_beveled_box(bm, (0.0, -0.32, -0.24), (0.40, 0.10, 0.62), bevel=0.020, segs=2, rot_euler=(math.radians(-10.0), 0.0, 0.0), mat_idx=0)
    # Floor pan
    lib.append_beveled_box(bm, (0.0, 0.14, -0.48), (0.98, 1.24, 0.06), bevel=0.012, segs=2, mat_idx=2)

    # 2. Tiered Angular Obsidian Flight Console & Recessed Warning Status Lamps (z <= -0.195!)
    lib.append_beveled_box(bm, (0.0, 0.62, -0.34), (0.64, 0.34, 0.22), bevel=0.016, segs=2, rot_euler=(math.radians(18.0), 0.0, 0.0), mat_idx=0)
    # Angled sharp glare shield hood lip with crimson under-glow
    glare_pts = _dense_poly([
        (-0.46, 0.72, -0.22),
        (-0.22, 0.76, -0.205),
        ( 0.00, 0.78, -0.198),
        ( 0.22, 0.76, -0.205),
        ( 0.46, 0.72, -0.22),
    ], per_seg=8)
    append_swept_profile(bm, glare_pts, faceted_blade_profile(0.052, 0.038), aim_center=(0.0, 0.20, 0.10), mat_idx=0)
    glare_ti = [p + Vector((0.0, -0.014, 0.008)) for p in glare_pts]
    append_swept_profile(bm, glare_ti, beveled_rect_profile(0.014, 0.008, 0.25), aim_center=(0.0, 0.20, 0.10), mat_idx=1)

    # Overhead recessed crimson/ember warning lamp bar tucked behind V-notch brow
    add_indicator_bar(
        bm, (0.0, 0.61, 0.352), (1.0, 0.0, 0.0), Vector((0.0, 0.80, -0.60)).normalized(),
        Vector((0.0, -0.60, -0.80)).normalized(), width=0.22, height=0.018, tiles=8,
        mat_housing=2, mat_em_list=(3, 3, 4, 3, 3, 4, 3, 3),
    )

    # 3. Twin Angular Sith HOTAS Throttle & War-Flight Sticks!
    for sx in (-1.0, 1.0):
        # Armored angled armrest pod
        lib.append_beveled_box(
            bm, (sx * 0.34, 0.40, -0.34), (0.14, 0.30, 0.14), bevel=0.012, segs=2,
            rot_euler=(math.radians(8.0), 0.0, math.radians(-sx * 14.0)), mat_idx=0,
        )
        # Sharp faceted angular throttle / flight grip rising at (+-0.32, 0.42, -0.26)
        lib.append_beveled_box(
            bm, (sx * 0.32, 0.42, -0.245), (0.038, 0.052, 0.115), bevel=0.006, segs=2,
            rot_euler=(math.radians(-16.0), math.radians(sx * 10.0), math.radians(-sx * 14.0)), mat_idx=1,
        )
        # Crimson backlit grip trigger strip
        lib.append_beveled_box(
            bm, (sx * 0.302, 0.405, -0.215), (0.010, 0.016, 0.044), bevel=0.002, segs=1,
            rot_euler=(math.radians(-16.0), math.radians(sx * 10.0), math.radians(-sx * 14.0)), mat_idx=3,
        )

    body_obj = make_multi_mat_object("Sith_WarCockpitBody", bm, mats, parent=root, uv_scale=1.7, smooth_deg=26.0)

    # 4. Crimson Backlit Sith Geometric Flight Console Displays (3 angular MFD panels!)
    bm_scr = bmesh.new()
    uv_l = bm_scr.loops.layers.uv.verify()
    c_n = Vector((0.0, -0.78, 0.62)).normalized()
    c_u = Vector((0.0, 0.62, 0.78)).normalized()
    add_uv_quad(bm_scr, uv_l, (0.0, 0.56, -0.252), (1.0, 0.0, 0.0), c_u, c_n, 0.21, 0.115, uv_rect=(0.335, 0.02, 0.665, 0.98), mat_idx=0)
    for sx, u_rng in ((-1.0, (0.01, 0.33)), (1.0, (0.67, 0.99))):
        sn = Vector((-sx * 0.38, -0.76, 0.53)).normalized()
        sr = Vector((0.90, -sx * 0.43, 0.0)).normalized()
        su = sn.cross(sr).normalized()
        sr = su.cross(sn).normalized()
        add_uv_quad(bm_scr, uv_l, (sx * 0.21, 0.535, -0.252), sr, su, sn, 0.165, 0.110, uv_rect=(u_rng[0], 0.02, u_rng[1], 0.98), mat_idx=0)
    scr_obj = make_uv_mesh_object("Sith_GeometricDisplays", bm_scr, [m_scr], parent=root, smooth_deg=0.0)

    g_obj = _build_standard_glass_dome("SithEmpire_CanopyGlass", m_glass, root, y_fwd=0.82, y_aft=-0.36, rx=0.56, z_sill=-0.22, z_crown=0.38, z_aft_crown=0.45)

    assert_clean_names([body_obj, scr_obj, g_obj], [g_obj.name])
    viols = audit_clear_combat_window([body_obj, scr_obj])
    assert len(viols) == 0, f"Sith Empire sightline blocked: {viols[:4]}"
    export_cockpit_glb(out_path, "sith_empire")


def build_umbaran(cockpits_dir):
    """
    JOB B5: Umbaran Translucent Holo-Bubble Cockpit (umbaran.glb)
    For umbaran_fighter.
    Sleek dark obsidian curved lower pod rim, floating glowing neon-cyan holographic
    control arcs, twin floating energy control rings & delicate curved obsidian dome
    ribs framing a panoramic bubble dome!
    """
    lib.clear_scene()
    out_path = os.path.join(cockpits_dir, "umbaran.glb")

    m_umb = lib.make_pbr_hull_material(
        "Umb_ObsidianPod", base_rgb=(0.10, 0.12, 0.15), metallic=0.74,
        roughness=0.22, weather=0.22, panel_scale=6, style="umbaran", size=2048,
        seed=941, emissive_rgb=(0.08, 0.80, 1.0), emissive_strength=1.6,
    )
    m_rib = lib.make_pbr_hull_material(
        "Umb_RibObsidian", base_rgb=(0.07, 0.09, 0.12), metallic=0.82,
        roughness=0.18, weather=0.15, panel_scale=8, style="umbaran", size=1024,
        seed=942, emissive_rgb=(0.10, 0.85, 1.0), emissive_strength=1.2,
    )
    m_cyan = lib.make_emissive_material("Umb_NeonCyanEm", rgb=(0.14, 0.88, 1.0), strength=5.4)
    m_ice = lib.make_emissive_material("Umb_HoloCoreEm", rgb=(0.68, 0.96, 1.0), strength=6.2)
    holo_rgb, holo_a = synth_umbaran_holo_arcs()
    m_holo = make_display_material("Umb_HoloArcScreen", holo_rgb, emissive_strength=3.6, alpha_u8=holo_a)
    m_glass = make_cockpit_glass_material("Umbaran_CanopyGlass", tint=(0.04, 0.12, 0.18), alpha=0.10)
    mats = [m_umb, m_rib, m_cyan, m_ice]

    root = lib.make_empty("Umb_HoloBubbleRoot")
    bm = bmesh.new()

    # 1. Sleek Dark Obsidian Curved Lower Pod Bowl & Flowing Rear Headrest Cowl!
    pod_rings = []
    pod_stations = [
        (0.84, 0.34, -0.25, -0.40),
        (0.62, 0.54, -0.23, -0.46),
        (0.24, 0.58, -0.23, -0.49),
        (-0.18, 0.56, -0.22, -0.46),
        (-0.48, 0.46, -0.10, -0.36),
    ]
    for ys, rx, z_lip, z_bot in pod_stations:
        ring = []
        for k in range(31):
            a = math.radians(180.0 + 180.0 * (k / 30.0))
            ring.append((math.cos(a) * rx, ys, z_lip + (z_lip - z_bot) * math.sin(a)))
        pod_rings.append(ring)
    add_solid_curved_shell(bm, pod_rings, thickness=0.028, aim_center=(0.0, 0.15, 0.10), closed_u=False, cap_end=False, mat_idx=0)

    # Sculpted glossy obsidian rolled rim around the entire lower panoramic pod perimeter
    rim_pts = eval_cubic_bezier(
        (-0.56, 0.38, -0.23),
        (-0.44, 0.78, -0.235),
        ( 0.44, 0.78, -0.235),
        ( 0.56, 0.38, -0.23),
        steps=32,
    )
    append_swept_profile(bm, rim_pts, flanged_strut_profile(0.056, 0.044), aim_center=(0.0, 0.18, 0.12), mat_idx=1)
    # Recessed neon-cyan projector strip running along the top inner lip of the obsidian rim
    rim_em = [p + Vector((0.0, -0.010, 0.018)) for p in rim_pts[4:-4]]
    append_swept_profile(bm, rim_em, tubular_rail_profile(0.0055, segs=24), aim_center=(0.0, 0.18, 0.12), mat_idx=2)

    # Flowing curved double-walled dark obsidian rear seat cowl enclosing behind pilot
    rear_rings = []
    for ky in range(7):
        ty = ky / 6.0
        y = -0.38 - 0.24 * ty
        rad = 0.50 * math.sqrt(max(0.05, 1.0 - ty * ty * 0.90))
        rear_rings.append([(math.cos(2.0 * math.pi * i / 32.0) * rad, y, 0.05 + math.sin(2.0 * math.pi * i / 32.0) * rad * 0.85) for i in range(32)])
    add_solid_curved_shell(bm, rear_rings, thickness=0.028, aim_center=(0.0, -0.10, 0.05), closed_u=True, cap_end=True, mat_idx=0)

    # 2. Delicate Curved Obsidian Dome Ribs Framing the Panoramic Bubble Canopy!
    # Slender, graceful Umbaran ribs (leaving an ultra-wide panoramic sightline!)
    # Forward subtle halo crown arch (z = 0.39 at y = 0.62 -> +32.2 deg!)
    halo_pts = []
    for k in range(35):
        t = k / 34.0
        ang = math.radians(-10.0 + 200.0 * t)
        ca, sa = math.cos(ang), math.sin(ang)
        px = -ca * 0.57
        py = 0.48 + 0.16 * math.sin(t * math.pi)
        pz = -0.23 + 0.625 * (max(0.0, sa) ** 0.84) if sa >= 0.0 else (-0.23 + sa * 0.10)
        halo_pts.append(Vector((px, py, pz)))
    append_swept_profile(bm, halo_pts, beveled_rect_profile(0.028, 0.024, 0.34), aim_center=(0.0, 0.15, -0.05), mat_idx=1)
    # Hairline glowing cyan filament inlaid inside the obsidian dome rib
    halo_em = [p + (Vector((0.0, 0.15, -0.05)) - p).normalized() * 0.012 for p in halo_pts[4:-4]]
    append_swept_profile(bm, halo_em, tubular_rail_profile(0.0038, segs=24), aim_center=(0.0, 0.15, -0.05), mat_idx=2)

    # Mid & aft delicate panoramic bubble dome arches + twin swept peripheral ribs
    for y_a, z_top, r_x in ((0.06, 0.48, 0.59), (-0.36, 0.45, 0.55)):
        a_pts = []
        for k in range(33):
            t = k / 32.0
            ang = math.radians(-10.0 + 200.0 * t)
            a_pts.append(Vector((-math.cos(ang) * r_x, y_a, -0.23 + (z_top + 0.23) * (max(0.0, math.sin(ang)) ** 0.84))))
        append_swept_profile(bm, a_pts, beveled_rect_profile(0.026, 0.022, 0.34), aim_center=(0.0, y_a, -0.05), mat_idx=1)
        a_em = [p + (Vector((0.0, y_a, -0.05)) - p).normalized() * 0.011 for p in a_pts[5:-5]]
        append_swept_profile(bm, a_em, tubular_rail_profile(0.0032, segs=24), aim_center=(0.0, y_a, -0.05), mat_idx=2)

    for sx in (-1.0, 1.0):
        # Sweeping slender peripheral side rib (|h_deg| >= 30 deg!)
        s_rib = eval_cubic_bezier(
            (sx * 0.49, 0.74, -0.23),
            (sx * 0.50, 0.66,  0.08),
            (sx * 0.43, 0.56,  0.29),
            (sx * 0.28, 0.46,  0.415),
            steps=26,
        )
        append_swept_profile(bm, s_rib, beveled_rect_profile(0.026, 0.022, 0.34), aim_center=(0.0, 0.22, -0.05), mat_idx=1)
        s_em = [p + (Vector((0.0, 0.22, -0.05)) - p).normalized() * 0.011 for p in s_rib[2:-2]]
        append_swept_profile(bm, s_em, tubular_rail_profile(0.0034, segs=24), aim_center=(0.0, 0.22, -0.05), mat_idx=2)

    # 3. Twin Floating Energy Control Rings (Iconic Umbaran Magnetic-Field Hand Controllers!)
    for sx in (-1.0, 1.0):
        ring_c = Vector((sx * 0.245, 0.44, -0.255))
        # Curved obsidian emitter pedestal beneath each floating energy ring
        lib.append_cylinder(bm, ring_c + Vector((0.0, 0.02, -0.14)), ring_c + Vector((0.0, 0.01, -0.078)), 0.048, 0.032, segs=28, bevel=0.006, mat_idx=1)
        lib.append_cylinder(bm, ring_c + Vector((0.0, 0.01, -0.082)), ring_c + Vector((0.0, 0.01, -0.072)), 0.026, 0.024, segs=28, mat_idx=2)

        # Tilted coordinate basis for floating energy rings facing pilot's hands
        r_ax = Vector((sx * 0.90, -0.44, 0.0)).normalized()
        u_ax = Vector((sx * 0.16, 0.32, 0.93)).normalized()
        n_ax = r_ax.cross(u_ax).normalized()
        u_ax = n_ax.cross(r_ax).normalized()

        # Outer glowing neon-cyan control energy toroid (36 segments)
        outer_r = [ring_c + (r_ax * math.cos(2.0 * math.pi * k / 36.0) + u_ax * math.sin(2.0 * math.pi * k / 36.0)) * 0.068 for k in range(36)]
        append_swept_profile(bm, outer_r, tubular_rail_profile(0.0072, segs=24), aim_center=ring_c, closed_loop=True, mat_idx=2)
        # Inner ice-white energy core ring hovering inside the outer ring
        inner_r = [ring_c + (r_ax * math.cos(2.0 * math.pi * k / 32.0) + u_ax * math.sin(2.0 * math.pi * k / 32.0)) * 0.046 for k in range(32)]
        append_swept_profile(bm, inner_r, tubular_rail_profile(0.0038, segs=24), aim_center=ring_c, closed_loop=True, mat_idx=3)
        # Central floating energy orb
        lib.append_sphere(bm, ring_c, 0.012, 0.012, 0.012, segs=24, rings=12, mat_idx=3)

    # Recessed holo-projector lens nodes along lower obsidian rim
    for hx in (-0.28, -0.14, 0.0, 0.14, 0.28):
        py_h = 0.66 - abs(hx) * 0.22
        lib.append_cylinder(bm, (hx, py_h, -0.255), (hx, py_h, -0.232), 0.014, 0.011, segs=24, mat_idx=1)
        lib.append_cylinder(bm, (hx, py_h, -0.234), (hx, py_h, -0.228), 0.009, 0.008, segs=24, mat_idx=3)

    body_obj = make_multi_mat_object("Umb_PodStructure", bm, mats, parent=root, uv_scale=1.8, smooth_deg=44.0)

    # 4. Floating Glowing Neon-Cyan Holographic Control Arcs (hovering cleanly below -15 deg!)
    bm_holo = bmesh.new()
    uv_h = bm_holo.loops.layers.uv.verify()
    arc_main = eval_cubic_bezier(
        (-0.34, 0.56, -0.215),
        (-0.14, 0.64, -0.218),
        ( 0.14, 0.64, -0.218),
        ( 0.34, 0.56, -0.215),
        steps=28,
    )
    add_curved_uv_strip(bm_holo, uv_h, arc_main, Vector((0.0, 0.30, 0.95)).normalized(), height=0.112, uv_rect=(0.0, 0.0, 1.0, 1.0), mat_idx=0)
    # Secondary lower floating cyan holo-arc ribbon slightly closer to pilot
    arc_sub = eval_cubic_bezier(
        (-0.22, 0.52, -0.275),
        (-0.08, 0.56, -0.280),
        ( 0.08, 0.56, -0.280),
        ( 0.22, 0.52, -0.275),
        steps=24,
    )
    add_curved_uv_strip(bm_holo, uv_h, arc_sub, Vector((0.0, 0.42, 0.91)).normalized(), height=0.056, uv_rect=(0.15, 0.12, 0.85, 0.88), mat_idx=0)
    holo_obj = make_uv_mesh_object("Umb_FloatingHoloArcs", bm_holo, [m_holo], parent=root, smooth_deg=45.0)

    # Panoramic Bubble Canopy Glass
    g_obj = _build_standard_glass_dome("Umbaran_CanopyGlass", m_glass, root, y_fwd=0.84, y_aft=-0.38, rx=0.60, z_sill=-0.23, z_crown=0.41, z_aft_crown=0.49)

    assert_clean_names([body_obj, holo_obj, g_obj], [g_obj.name])
    viols = audit_clear_combat_window([body_obj, holo_obj])
    assert len(viols) == 0, f"Umbaran sightline blocked: {viols[:4]}"
    export_cockpit_glb(out_path, "umbaran")


# ==============================================================================
# 6. MAIN DISPATCHER
# ==============================================================================

JOB_A_BUILDERS = [
    ("razor_crest", upgrade_razor_crest),
    ("arc170",      upgrade_arc170),
    ("firespray",   upgrade_firespray),
    ("bwing",       upgrade_bwing),
    ("v19",         upgrade_v19),
]

JOB_B_BUILDERS = [
    ("cis_droid",    build_cis_droid),
    ("vong_organic", build_vong_organic),
    ("tie_ln",       build_tie_ln),
    ("sith_empire",  build_sith_empire),
    ("umbaran",      build_umbaran),
]


def main():
    opts = _parse_cli()
    cockpits_dir = _resolve_cockpits_dir(opts["cockpits_dir"])
    only = opts["only"]
    print("==============================================================================")
    print("Omega Squadrons AAA Wave 1 Cockpits Builder (Blender 5.3)")
    print(f"Target Cockpits Dir : {cockpits_dir}")
    print("Coordinate System   : Eye=(0,0,0), +Y=Forward, +Z=Up, +X=Right (export_yup=True)")
    print("==============================================================================")

    built = []
    if not opts["skip_a"]:
        for name, fn in JOB_A_BUILDERS:
            if only is not None and name not in only:
                continue
            print(f"\n--- [JOB A] Upgrading existing cockpit in-place: {name}.glb ---")
            fn(cockpits_dir)
            built.append(f"A:{name}")

    if not opts["skip_b"]:
        for name, fn in JOB_B_BUILDERS:
            if only is not None and name not in only:
                continue
            print(f"\n--- [JOB B] Building dedicated AAA cockpit: {name}.glb ---")
            fn(cockpits_dir)
            built.append(f"B:{name}")

    print("\n==============================================================================")
    print(f"[WAVE 1 COCKPITS DONE] Built {len(built)} cockpits: {', '.join(built)}")
    print("==============================================================================")


if __name__ == "__main__":
    main()
