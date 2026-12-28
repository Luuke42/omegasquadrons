#!/usr/bin/env python3
"""
Wave 2 Iconic Imperial & First Order TIE Starfighters Photorealistic AAA Builder.
Builds and exports 5 film-reference TIE starfighters with 2K PBR Albedo + Normal + ORM textures,
visible pilot interiors under curved EXT_CanopyGlass 8-spoke octagonal viewports, and crisp
beveled flat/bent solar wings with zero smooth-normal warping:

  1. tie_interceptor_royal -> assets/og/tie_interceptor_royal.glb  (tie_interceptor_royal.json)
  2. fo_tie                -> assets/og/fo_tie.glb                 (fo_tie.json)
  3. fo_tie_sf             -> assets/og/fo_tie_sf.glb              (fo_tie_sf.json)
  4. tie_advanced          -> assets/fotg/tie_advanced.glb         (tie_advanced.json)
  5. tie_avenger           -> assets/fotg/tie-avenger.glb          (tie_avenger.json)

Requires Blender 5.3+ (bundled numpy, PIL/Pillow). Strictly 7-bit ASCII.
Coordinate convention: -Y Forward (Nose), +Y Aft (Stern), +Z Up, +X Port, -X Starboard.
"""

import argparse
import math
import os
import sys

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import starfighter_aaa_lib as lib


# ===========================================================================
# 1. Precision Mesh, UV, Beveled Rail & Solar Wing Primitives
# ===========================================================================

def make_mesh_object_ex(
    name,
    bm,
    mats=None,
    parent=None,
    uv_scale=0.18,
    smooth_deg=35.0,
    location=(0.0, 0.0, 0.0),
    keep_uv=False,
):
    """Finalize bmesh with outward normals, optional custom UV preservation, and multi-material support."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if not keep_uv:
        lib.apply_box_uv(bm, uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    lib.set_smooth_weighted(me, smooth_deg)
    if mats is not None:
        if isinstance(mats, (list, tuple)):
            for m in mats:
                if m is not None:
                    me.materials.append(m)
        else:
            me.materials.append(mats)
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(location)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_glass_mesh_object(name, bm, mat, parent=None, center_ref=(0.0, 0.0, 0.0), uv_scale=0.25):
    """Finalize thin curved EXT_CanopyGlass shell with guaranteed outward normals (no auto-flip)."""
    cref = Vector(center_ref)
    for f in bm.faces:
        f.normal_update()
        if f.normal.dot(f.calc_center_median() - cref) < 0.0:
            f.normal_flip()
        f.smooth = True
    lib.apply_box_uv(bm, uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.update()
    if mat is not None:
        me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def append_ring_collar(bm, center, axis_vec, profile_2d, segs=32, phase_rad=0.0, scale_v=1.0, mat_idx=0):
    """
    Sweep a closed 2D (radius, axial_offset) profile around an arbitrary 3D axis.
    Ideal for beveled viewport bezels, octagonal hub rings, top hatch collars, and pylon flanges.
    """
    c = Vector(center)
    a = Vector(axis_vec).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(a.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(a).normalized()
    v = a.cross(u).normalized()

    pcount = len(profile_2d)
    rings = []
    for i in range(segs):
        ang = phase_rad + (2.0 * math.pi * i) / segs
        rad_dir = u * math.cos(ang) + v * (math.sin(ang) * scale_v)
        ring = []
        for r_val, z_val in profile_2d:
            pt = c + rad_dir * r_val + a * z_val
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(segs):
        inext = (i + 1) % segs
        r0 = rings[i]
        r1 = rings[inext]
        for j in range(pcount):
            jnext = (j + 1) % pcount
            try:
                f = bm.faces.new((r0[j], r1[j], r1[jnext], r0[jnext]))
                f.material_index = mat_idx
            except ValueError:
                pass


def append_chamfered_beam(
    bm,
    p0,
    p1,
    normal_dir,
    width,
    half_thick,
    bevel_frac=0.28,
    extend=0.0,
    mat_idx=0,
):
    """
    Build a watertight, 45-deg chamfered rectangular beam along 3D segment p0->p1
    with beveled ends. Zero degenerate faces and razor-sharp specular highlights.
    """
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    e_dir = dv / length
    n_raw = Vector(normal_dir)
    if n_raw.length < 1e-5:
        n_raw = Vector((1.0, 0.0, 0.0))
    w_dir = n_raw.cross(e_dir)
    if w_dir.length < 1e-5:
        alt = Vector((0.0, 0.0, 1.0)) if abs(e_dir.z) < 0.9 else Vector((1.0, 0.0, 0.0))
        w_dir = alt.cross(e_dir)
    w_dir.normalize()
    n_dir = e_dir.cross(w_dir).normalized()

    hw = width * 0.5
    ht = half_thick
    bw = hw * bevel_frac
    bt = ht * bevel_frac

    a0 = v0 - e_dir * extend
    a1 = v1 + e_dir * extend
    end_bev = min(bw, bt, (a1 - a0).length * 0.14)

    sec_full = [
        (hw - bw, ht),
        (hw, ht - bt),
        (hw, -ht + bt),
        (hw - bw, -ht),
        (-hw + bw, -ht),
        (-hw, -ht + bt),
        (-hw, ht - bt),
        (-hw + bw, ht),
    ]
    sc = 0.78
    sec_end = [(w * sc, t * sc) for (w, t) in sec_full]

    def make_ring(pt, sec):
        return [pt + w_dir * w + n_dir * t for (w, t) in sec]

    rings = [
        make_ring(a0, sec_end),
        make_ring(a0 + e_dir * end_bev, sec_full),
        make_ring(a1 - e_dir * end_bev, sec_full),
        make_ring(a1, sec_end),
    ]
    lib.add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)


def _intersect_2d_lines(p1, d1, p2, d2):
    det = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(det) < 1e-7:
        return (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    t = (dx * d2[1] - dy * d2[0]) / det
    return (p1[0] + d1[0] * t, p1[1] + d1[1] * t)


def append_solar_quad_panel(
    bm_solar,
    corners,
    side_sign,
    frame_inset=0.10,
    half_thick=0.032,
    nu=4,
    nv=3,
    uv_scale=0.28,
):
    """
    Build a mathematically flat, subdivided, closed convex solar panel slab directly into bm_solar
    with planar local-tangent UVs aligned to flight axis (U) and wing span (V).
    """
    pts = [Vector(p) for p in corners]
    c_mid = (pts[0] + pts[1] + pts[2] + pts[3]) * 0.25
    n_vec = (pts[1] - pts[0]).cross(pts[3] - pts[0])
    if n_vec.length < 1e-6:
        return
    n_vec.normalize()
    if n_vec.x * side_sign < 0.0:
        n_vec = -n_vec
        pts = [pts[0], pts[3], pts[2], pts[1]]

    # Orthonormal panel plane basis: T_u aligned with -Y (forward), T_v along wing span
    fwd = Vector((0.0, -1.0, 0.0))
    t_u = fwd - n_vec * fwd.dot(n_vec)
    if t_u.length < 1e-5:
        t_u = Vector((0.0, 0.0, 1.0)) - n_vec * n_vec.z
    t_u.normalize()
    t_v = n_vec.cross(t_u).normalized()

    # Project corners to local 2D (u, v) and ensure CCW winding
    p2 = [((p - c_mid).dot(t_u), (p - c_mid).dot(t_v)) for p in pts]
    area2 = 0.0
    for k in range(4):
        kn = (k + 1) % 4
        area2 += p2[k][0] * p2[kn][1] - p2[kn][0] * p2[k][1]
    if area2 < 0.0:
        pts = [pts[0], pts[3], pts[2], pts[1]]
        p2 = [p2[0], p2[3], p2[2], p2[1]]

    # Offset each edge inward by frame_inset
    edge_lines = []
    for k in range(4):
        a = p2[k]
        b = p2[(k + 1) % 4]
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        el = math.hypot(dx, dy)
        if el < 1e-6:
            edge_lines.append((a, (1.0, 0.0)))
            continue
        in_x = -dy / el
        in_y = dx / el
        # Verify inward toward centroid (0, 0)
        mx = 0.5 * (a[0] + b[0])
        my = 0.5 * (a[1] + b[1])
        if in_x * (-mx) + in_y * (-my) < 0.0:
            in_x, in_y = -in_x, -in_y
        edge_lines.append(((a[0] + in_x * frame_inset, a[1] + in_y * frame_inset), (dx / el, dy / el)))

    q2 = []
    for k in range(4):
        l_prev = edge_lines[(k - 1) % 4]
        l_curr = edge_lines[k]
        q2.append(_intersect_2d_lines(l_prev[0], l_prev[1], l_curr[0], l_curr[1]))

    q3 = [c_mid + t_u * u + t_v * v for (u, v) in q2]

    def bilerp(s, t):
        a = q3[0].lerp(q3[1], s)
        b = q3[3].lerp(q3[2], s)
        return a.lerp(b, t)

    uv_layer = bm_solar.loops.layers.uv.verify()

    # Build outer (+n_vec) and inner (-n_vec) subdivided grids
    g_out = []
    g_in = []
    for j in range(nv + 1):
        tj = j / float(nv)
        row_o = []
        row_i = []
        for i in range(nu + 1):
            si = i / float(nu)
            bp = bilerp(si, tj)
            row_o.append(bm_solar.verts.new(bp + n_vec * half_thick))
            row_i.append(bm_solar.verts.new(bp - n_vec * half_thick))
        g_out.append(row_o)
        g_in.append(row_i)

    def assign_face_uv(face):
        for lp in face.loops:
            rel = lp.vert.co - c_mid
            u = rel.dot(t_u) * uv_scale + 0.5
            v = rel.dot(t_v) * uv_scale + 0.5
            lp[uv_layer].uv = (u, v)

    for j in range(nv):
        for i in range(nu):
            try:
                fo = bm_solar.faces.new((g_out[j][i], g_out[j][i + 1], g_out[j + 1][i + 1], g_out[j + 1][i]))
                assign_face_uv(fo)
            except ValueError:
                pass
            try:
                fi = bm_solar.faces.new((g_in[j][i], g_in[j + 1][i], g_in[j + 1][i + 1], g_in[j][i + 1]))
                assign_face_uv(fi)
            except ValueError:
                pass

    # Closed perimeter rim walls
    border_o = (
        [g_out[0][i] for i in range(nu)]
        + [g_out[j][nu] for j in range(nv)]
        + [g_out[nv][i] for i in range(nu, 0, -1)]
        + [g_out[j][0] for j in range(nv, 0, -1)]
    )
    border_i = (
        [g_in[0][i] for i in range(nu)]
        + [g_in[j][nu] for j in range(nv)]
        + [g_in[nv][i] for i in range(nu, 0, -1)]
        + [g_in[j][0] for j in range(nv, 0, -1)]
    )
    nb = len(border_o)
    for k in range(nb):
        kn = (k + 1) % nb
        try:
            fr = bm_solar.faces.new((border_o[k], border_i[k], border_i[kn], border_o[kn]))
            assign_face_uv(fr)
        except ValueError:
            pass


def add_tie_wing_quad(
    bm_frame,
    bm_solar,
    corners,
    side_sign,
    frame_w=0.17,
    frame_half_t=0.075,
    solar_half_t=0.032,
    edge_flags=(True, True, True, True),
    ribs=None,
    rib_w=0.095,
    corner_gussets=True,
    uv_scale=0.28,
):
    """
    Build one complete convex TIE wing panel segment:
      - Recessed subdivided photovoltaic solar panel with planar UVs
      - Proud 45-deg beveled outer perimeter armor rails
      - Optional internal beveled structural ribs
      - Optional beveled corner armor splice brackets
    """
    pts = [Vector(p) for p in corners]
    c_mid = (pts[0] + pts[1] + pts[2] + pts[3]) * 0.25
    n_vec = (pts[1] - pts[0]).cross(pts[3] - pts[0]).normalized()
    if n_vec.x * side_sign < 0.0:
        n_vec = -n_vec

    # 1. Recessed solar panel core tucked inside frame rails
    append_solar_quad_panel(
        bm_solar,
        pts,
        side_sign=side_sign,
        frame_inset=frame_w * 0.56,
        half_thick=solar_half_t,
        nu=4,
        nv=3,
        uv_scale=uv_scale,
    )

    # 2. Proud beveled perimeter frame rails
    for k in range(4):
        if not edge_flags[k]:
            continue
        p0 = pts[k]
        p1 = pts[(k + 1) % 4]
        dv = p1 - p0
        if dv.length < 1e-5:
            continue
        e_dir = dv.normalized()
        in_dir = n_vec.cross(e_dir).normalized()
        mid_e = (p0 + p1) * 0.5
        if in_dir.dot(c_mid - mid_e) < 0.0:
            in_dir = -in_dir
        shift = in_dir * (frame_w * 0.42)
        append_chamfered_beam(
            bm_frame,
            p0 + shift,
            p1 + shift,
            normal_dir=n_vec,
            width=frame_w,
            half_thick=frame_half_t,
            bevel_frac=0.30,
            extend=frame_w * 0.36,
        )

    # 3. Internal beveled structural ribs
    if ribs:
        for (r0, r1) in ribs:
            append_chamfered_beam(
                bm_frame,
                Vector(r0),
                Vector(r1),
                normal_dir=n_vec,
                width=rib_w,
                half_thick=frame_half_t * 0.84,
                bevel_frac=0.30,
                extend=rib_w * 0.15,
            )

    # 4. Corner armor gusset plates on outer & inner edges
    if corner_gussets:
        for k in range(4):
            if not (edge_flags[k] or edge_flags[(k - 1) % 4]):
                continue
            pk = pts[k]
            to_c = (c_mid - pk).normalized()
            g_pos = pk + to_c * (frame_w * 0.52)
            # Align small chamfered gusset plate with the panel normal
            e_ref = (pts[(k + 1) % 4] - pk).normalized()
            append_chamfered_beam(
                bm_frame,
                g_pos - e_ref * (frame_w * 0.42),
                g_pos + e_ref * (frame_w * 0.42),
                normal_dir=n_vec,
                width=frame_w * 0.92,
                half_thick=frame_half_t * 1.12,
                bevel_frac=0.32,
                extend=0.0,
            )


# ===========================================================================
# 2. Shared 32-Seg Open-Front TIE Cockpit Pod + Pilot Interior + 8-Spoke Viewport
# ===========================================================================

def build_tie_cockpit_pod(
    parent_root,
    mat_hull,
    mat_trim,
    mat_mech,
    mat_glass,
    mat_mfd,
    center=(0.0, 0.0, 0.0),
    radii=(1.24, 1.24, 1.24),
    mat_port_accent=None,
    aft_gunner_viewport=False,
    chin_sensor_style="standard",
    dorsal_comms_mast=False,
    name_prefix="TIE",
):
    """
    Build a film-accurate 32-seg x 22-ring open-front spherical TIE cockpit pod with:
      - True recessed dark cabin interior (solid walls, pilot seat, TIE pilot helmet + hoses,
        flight yoke, wrap-around console, glowing MFD screens)
      - Curved outward-normal EXT_CanopyGlass viewport dome
      - Heavy beveled 8-spoke octagonal dark-gunmetal viewport bezel + 16 bolts + brow hood
      - Top circular skylight hatch (+Z) with 6 radial spokes + hinges
      - Optional crimson Special Forces port hemisphere paint slot (zero z-fighting!)
      - Optional aft gunner viewport & rear gunner interior (fo_tie_sf)
      - Optional dorsal tactical comms antenna mast (fo_tie_sf)
    """
    cx, cy, cz = center
    rx, ry, rz = radii
    c_vec = Vector((cx, cy, cz))

    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_mfd = bmesh.new()

    # -----------------------------------------------------------------------
    # A. 32-seg x 22-ring Open-Front Cockpit Sphere (polar axis along Y)
    # -----------------------------------------------------------------------
    segs = 32
    v_rings = 22
    theta_vp = math.radians(35.0)
    theta_aft_cut = math.radians(171.0)

    def sphere_pt(th, ph, scale=1.0):
        st = math.sin(th)
        ct = math.cos(th)
        return Vector((
            cx + rx * scale * st * math.cos(ph),
            cy - ry * scale * ct,
            cz + rz * scale * st * math.sin(ph),
        ))

    # Build outer sphere rings from theta_vp to theta_aft_cut
    ring_thetas = [
        theta_vp + (theta_aft_cut - theta_vp) * (i / float(v_rings))
        for i in range(v_rings + 1)
    ]
    vrings = []
    for th in ring_thetas:
        ring = []
        for j in range(segs):
            ph = (2.0 * math.pi * j) / segs
            ring.append(bm_hull.verts.new(sphere_pt(th, ph, 1.0)))
        vrings.append(ring)

    for i in range(v_rings):
        th_mid = 0.5 * (ring_thetas[i] + ring_thetas[i + 1])
        r0 = vrings[i]
        r1 = vrings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            ph_mid = (2.0 * math.pi * (j + 0.5)) / segs
            # Wrap phi to [-pi, pi] for clean port-side check
            ph_wrap = ((ph_mid + math.pi) % (2.0 * math.pi)) - math.pi

            # Optional rear gunner viewport opening on fo_tie_sf (+Y, +Z upper rear)
            if aft_gunner_viewport:
                if math.radians(124.0) < th_mid < math.radians(160.0) and math.radians(52.0) < ph_wrap < math.radians(128.0):
                    continue

            mat_idx = 0
            if mat_port_accent is not None:
                # Special Forces asymmetric crimson-red paint on port (+X) hemisphere
                if math.radians(39.0) < th_mid < math.radians(136.0) and math.radians(-32.0) < ph_wrap < math.radians(64.0):
                    mat_idx = 1

            try:
                f = bm_hull.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
                f.material_index = mat_idx
            except ValueError:
                pass

    # Close aft pole cleanly with flat bulkhead cap (sits behind aft reactor housing)
    try:
        fc = bm_hull.faces.new(tuple(reversed(vrings[-1])))
        fc.material_index = 0
    except ValueError:
        pass

    # Fold viewport rim inward to form a crisp armored coaming lip (closed inner flange)
    lip_r1 = [bm_hull.verts.new(sphere_pt(theta_vp, (2.0 * math.pi * j) / segs, 0.94)) for j in range(segs)]
    lip_r2 = [bm_hull.verts.new(sphere_pt(theta_vp + math.radians(5.0), (2.0 * math.pi * j) / segs, 0.90)) for j in range(segs)]
    for j in range(segs):
        jn = (j + 1) % segs
        try:
            bm_hull.faces.new((vrings[0][j], vrings[0][jn], lip_r1[jn], lip_r1[j]))
            bm_hull.faces.new((lip_r1[j], lip_r1[jn], lip_r2[jn], lip_r2[j]))
        except ValueError:
            pass

    # -----------------------------------------------------------------------
    # B. Hull Armor Seam Bands, Flank Greebles & Chin Sensor Array
    # -----------------------------------------------------------------------
    # Crisp raised longitudinal armor band ribs along sphere meridians
    for ph_deg in (90.0, 42.0, 138.0, -42.0, -138.0):
        ph = math.radians(ph_deg)
        prev = None
        for k in range(11):
            th = math.radians(40.0 + k * 11.5)
            if aft_gunner_viewport and ph_deg == 90.0 and th > math.radians(118.0):
                break
            pt = sphere_pt(th, ph, 1.012)
            if prev is not None:
                n_out = (pt - c_vec).normalized()
                append_chamfered_beam(
                    bm_trim,
                    prev,
                    pt,
                    normal_dir=n_out,
                    width=0.075 * rx,
                    half_thick=0.022 * rx,
                    bevel_frac=0.30,
                    extend=0.01,
                )
            prev = pt

    # Equatorial armored belt panels on top-aft and bottom cheeks
    for sx in (-1.0, 1.0):
        # Upper cheek louver plate
        lib.append_beveled_box(
            bm_trim,
            (cx + sx * 0.72 * rx, cy - 0.16 * ry, cz + 0.72 * rz),
            (0.24 * rx, 0.44 * ry, 0.08 * rz),
            bevel=0.02,
            rot_euler=(0.12, sx * -0.78, 0.0),
        )
        # Lower flank heat-sink vent pad
        lib.append_beveled_box(
            bm_mech,
            (cx + sx * 0.78 * rx, cy + 0.18 * ry, cz - 0.62 * rz),
            (0.20 * rx, 0.50 * ry, 0.10 * rz),
            bevel=0.02,
            rot_euler=(-0.10, sx * 0.68, 0.0),
        )

    # Chin sensor & targeting blister housing below viewport
    if chin_sensor_style == "guns":
        # Heavy chin gun carriage block (fo_tie, fo_tie_sf, tie_advanced)
        lib.append_beveled_box(
            bm_trim,
            (cx, cy - 0.76 * ry, cz - 0.64 * rz),
            (0.76 * rx, 0.56 * ry, 0.30 * rz),
            bevel=0.04,
            rot_euler=(0.18, 0.0, 0.0),
        )
        lib.append_beveled_box(
            bm_mech,
            (cx, cy - 0.94 * ry, cz - 0.68 * rz),
            (0.46 * rx, 0.24 * ry, 0.16 * rz),
            bevel=0.02,
        )
    else:
        # Clean ventral chin targeting sensor pod + micro cooling slits (interceptor / avenger)
        lib.append_beveled_box(
            bm_trim,
            (cx, cy - 0.72 * ry, cz - 0.68 * rz),
            (0.58 * rx, 0.50 * ry, 0.22 * rz),
            bevel=0.04,
            rot_euler=(0.24, 0.0, 0.0),
        )
        for sx in (-0.18, 0.18):
            lib.append_cylinder(
                bm_mech,
                (cx + sx * rx, cy - 0.88 * ry, cz - 0.72 * rz),
                (cx + sx * rx, cy - 1.06 * ry, cz - 0.72 * rz),
                0.055 * rx,
                0.042 * rx,
                segs=24,
                bevel=0.008,
            )

    # -----------------------------------------------------------------------
    # C. True Recessed Dark Pilot Cockpit Interior (100% Solid Manifold Parts)
    # -----------------------------------------------------------------------
    # Dark interior bulkhead behind pilot, floor deck, ceiling liner, left/right side consoles
    lib.append_beveled_box(
        bm_mech,
        (cx, cy + 0.42 * ry, cz + 0.02 * rz),
        (1.42 * rx, 0.18 * ry, 1.38 * rz),
        bevel=0.04,
    )
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - 0.12 * ry, cz - 0.58 * rz),
        (1.36 * rx, 1.18 * ry, 0.14 * rz),
        bevel=0.03,
    )
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - 0.05 * ry, cz + 0.62 * rz),
        (1.22 * rx, 1.02 * ry, 0.12 * rz),
        bevel=0.03,
    )
    for sx in (-1.0, 1.0):
        # Angled cockpit side console walls
        lib.append_beveled_box(
            bm_mech,
            (cx + sx * 0.62 * rx, cy - 0.12 * ry, cz - 0.18 * rz),
            (0.22 * rx, 1.08 * ry, 0.56 * rz),
            bevel=0.03,
            rot_euler=(0.0, sx * -0.22, 0.0),
        )
        # Side console indicator light strip
        lib.append_beveled_box(
            bm_mfd,
            (cx + sx * 0.52 * rx, cy - 0.24 * ry, cz - 0.12 * rz),
            (0.04 * rx, 0.44 * ry, 0.06 * rz),
            bevel=0.008,
        )

    # Forward wrap-around slanted instrument dashboard + 3 glowing MFD targeting displays
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - 0.64 * ry, cz - 0.34 * rz),
        (1.06 * rx, 0.34 * ry, 0.32 * rz),
        bevel=0.03,
        rot_euler=(0.42, 0.0, 0.0),
    )
    # Center targeting computer screen + flanking wing-status MFDs
    lib.append_beveled_box(
        bm_mfd,
        (cx, cy - 0.56 * ry, cz - 0.22 * rz),
        (0.32 * rx, 0.04 * ry, 0.16 * rz),
        bevel=0.008,
        rot_euler=(0.42, 0.0, 0.0),
    )
    for sx in (-0.34, 0.34):
        lib.append_beveled_box(
            bm_mfd,
            (cx + sx * rx, cy - 0.52 * ry, cz - 0.24 * rz),
            (0.20 * rx, 0.04 * ry, 0.12 * rz),
            bevel=0.008,
            rot_euler=(0.42, 0.0, sx * -0.28),
        )

    # Pilot bucket seat + side bolsters + angled backrest + headrest
    lib.append_beveled_box(
        bm_mech,
        (cx, cy + 0.16 * ry, cz + 0.04 * rz),
        (0.56 * rx, 0.16 * ry, 0.72 * rz),
        bevel=0.04,
        rot_euler=(-0.18, 0.0, 0.0),
    )
    lib.append_beveled_box(
        bm_mech,
        (cx, cy + 0.22 * ry, cz + 0.40 * rz),
        (0.34 * rx, 0.14 * ry, 0.22 * rz),
        bevel=0.03,
    )
    # Sculpted TIE Pilot torso, shoulders, chest life-support box, helmet & twin breathing hoses
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - 0.02 * ry, cz - 0.08 * rz),
        (0.46 * rx, 0.24 * ry, 0.44 * rz),
        bevel=0.06,
    )
    # Chest armor life-support box + subtle status LED
    lib.append_beveled_box(
        bm_trim,
        (cx, cy - 0.15 * ry, cz - 0.06 * rz),
        (0.22 * rx, 0.08 * ry, 0.20 * rz),
        bevel=0.015,
    )
    lib.append_beveled_box(
        bm_mfd,
        (cx, cy - 0.195 * ry, cz - 0.04 * rz),
        (0.10 * rx, 0.02 * ry, 0.04 * rz),
        bevel=0.004,
    )
    # Iconic TIE Pilot helmet (24-seg dome + flared lower rim + twin respirator hoses)
    lib.append_sphere(
        bm_mech,
        (cx, cy - 0.02 * ry, cz + 0.24 * rz),
        0.19 * rx,
        0.21 * ry,
        0.21 * rz,
        segs=24,
        rings=14,
    )
    lib.append_cylinder(
        bm_mech,
        (cx, cy - 0.02 * ry, cz + 0.10 * rz),
        (cx, cy - 0.02 * ry, cz + 0.20 * rz),
        0.22 * rx,
        0.18 * rx,
        segs=24,
        bevel=0.015,
    )
    for sx in (-1.0, 1.0):
        # Twin respirator hoses curving from helmet cheeks to chest box
        lib.append_cylinder(
            bm_mech,
            (cx + sx * 0.11 * rx, cy - 0.15 * ry, cz + 0.14 * rz),
            (cx + sx * 0.07 * rx, cy - 0.17 * ry, cz - 0.02 * rz),
            0.028 * rx,
            0.026 * rx,
            segs=24,
        )
        # Pilot arms reaching forward to dual flight yoke handles
        lib.append_cylinder(
            bm_mech,
            (cx + sx * 0.23 * rx, cy - 0.04 * ry, cz - 0.02 * rz),
            (cx + sx * 0.16 * rx, cy - 0.36 * ry, cz - 0.16 * rz),
            0.055 * rx,
            0.045 * rx,
            segs=24,
        )
    # Twin-grip TIE flight yoke column
    lib.append_cylinder(
        bm_mech,
        (cx, cy - 0.44 * ry, cz - 0.48 * rz),
        (cx, cy - 0.38 * ry, cz - 0.18 * rz),
        0.045 * rx,
        0.038 * rx,
        segs=24,
    )
    lib.append_beveled_box(
        bm_mech,
        (cx, cy - 0.38 * ry, cz - 0.18 * rz),
        (0.36 * rx, 0.06 * ry, 0.07 * rz),
        bevel=0.015,
    )

    # -----------------------------------------------------------------------
    # D. Curved EXT_CanopyGlass Dome (guaranteed outward normals)
    # -----------------------------------------------------------------------
    g_segs = 32
    g_rings = 9
    th_g_max = theta_vp + math.radians(2.0)
    th_g_min = math.radians(2.0)
    g_vrings = []
    for i in range(g_rings + 1):
        th = th_g_min + (th_g_max - th_g_min) * (i / float(g_rings))
        ring = []
        for j in range(g_segs):
            ph = (2.0 * math.pi * j) / g_segs
            ring.append(bm_glass.verts.new(sphere_pt(th, ph, 0.985)))
        g_vrings.append(ring)
    for i in range(g_rings):
        r0 = g_vrings[i]
        r1 = g_vrings[i + 1]
        for j in range(g_segs):
            jn = (j + 1) % g_segs
            try:
                bm_glass.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
            except ValueError:
                pass
    try:
        bm_glass.faces.new(tuple(reversed(g_vrings[0])))
    except ValueError:
        pass

    # -----------------------------------------------------------------------
    # E. Iconic Beveled 8-Spoke Octagonal TIE Viewport Frame
    # -----------------------------------------------------------------------
    r_vp_x = rx * math.sin(theta_vp)
    y_vp = cy - ry * math.cos(theta_vp)

    # Outer heavy stepped beveled viewport bezel ring (32-seg closed profile)
    vp_scale_z = rz / max(rx, 1e-4)
    bezel_prof = [
        (r_vp_x * 0.94, -0.025),
        (r_vp_x * 0.97, 0.055),
        (r_vp_x * 1.07, 0.062),
        (r_vp_x * 1.13, 0.020),
        (r_vp_x * 1.12, -0.045),
        (r_vp_x * 0.98, -0.050),
    ]
    append_ring_collar(
        bm_mech,
        center=(cx, y_vp, cz),
        axis_vec=(0.0, -1.0, 0.0),
        profile_2d=bezel_prof,
        segs=32,
        phase_rad=0.0,
        scale_v=vp_scale_z,
    )

    # 16 perimeter bezel armor bolt studs around outer viewport flange
    for k in range(16):
        ang = math.radians(11.25 + k * 22.5)
        bx = cx + math.cos(ang) * (r_vp_x * 1.06)
        bz = cz + math.sin(ang) * (r_vp_x * 1.06 * vp_scale_z)
        lib.append_beveled_box(
            bm_mech,
            (bx, y_vp - 0.048, bz),
            (0.052 * rx, 0.040 * ry, 0.052 * rz),
            bevel=0.012,
            segs=1,
            rot_euler=(0.0, -ang, 0.0),
        )

    # Upper brow cowling visor over top arc of viewport
    prev_brow = None
    for k in range(9):
        ang = math.radians(32.0 + k * 14.5)
        pt = Vector((
            cx + math.cos(ang) * (r_vp_x * 1.09),
            y_vp - 0.052,
            cz + math.sin(ang) * (r_vp_x * 1.09 * vp_scale_z),
        ))
        if prev_brow is not None:
            append_chamfered_beam(
                bm_trim,
                prev_brow,
                pt,
                normal_dir=(0.0, -1.0, 0.0),
                width=0.095 * rx,
                half_thick=0.042 * ry,
                bevel_frac=0.30,
                extend=0.015,
            )
        prev_brow = pt

    # Inner octagonal hub ring at theta = 11.8 deg (8 vertices at 22.5 + 45*k deg)
    th_hub = math.radians(11.8)
    r_hub = rx * math.sin(th_hub) * 1.015
    y_hub = cy - ry * math.cos(th_hub) * 1.012
    hub_prof = [
        (r_hub * 0.84, -0.025),
        (r_hub * 0.88, 0.032),
        (r_hub * 1.14, 0.032),
        (r_hub * 1.18, -0.025),
    ]
    append_ring_collar(
        bm_mech,
        center=(cx, y_hub, cz),
        axis_vec=(0.0, -1.0, 0.0),
        profile_2d=hub_prof,
        segs=8,
        phase_rad=math.radians(22.5),
        scale_v=vp_scale_z,
    )

    # 8 curved beveled radial spiderweb spokes hugging the dome curvature
    for k in range(8):
        ph = math.radians(22.5 + k * 45.0)
        sub_steps = 4
        for s in range(sub_steps):
            t0 = th_hub + (theta_vp - th_hub) * (s / float(sub_steps))
            t1 = th_hub + (theta_vp - th_hub) * ((s + 1) / float(sub_steps))
            p0 = sphere_pt(t0, ph, 1.012)
            p1 = sphere_pt(t1, ph, 1.012)
            n_mid = ((p0 + p1) * 0.5 - c_vec).normalized()
            append_chamfered_beam(
                bm_mech,
                p0,
                p1,
                normal_dir=n_mid,
                width=0.056 * rx,
                half_thick=0.028 * rx,
                bevel_frac=0.30,
                extend=0.014,
            )

    # -----------------------------------------------------------------------
    # F. Top Circular Hatch & 6-Spoke Skylight (+Z)
    # -----------------------------------------------------------------------
    hatch_c = Vector((cx, cy + 0.04 * ry, cz + rz * 0.97))
    r_hatch = 0.44 * rx
    hatch_prof = [
        (r_hatch * 0.80, -0.05),
        (r_hatch * 0.84, 0.055),
        (r_hatch * 1.02, 0.060),
        (r_hatch * 1.12, 0.015),
        (r_hatch * 1.10, -0.06),
    ]
    append_ring_collar(
        bm_trim,
        center=hatch_c,
        axis_vec=(0.0, 0.0, 1.0),
        profile_2d=hatch_prof,
        segs=32,
    )
    # Skylight recessed glass disc
    sky_verts = []
    for j in range(24):
        ang = (2.0 * math.pi * j) / 24.0
        sky_verts.append(bm_glass.verts.new(Vector((
            hatch_c.x + math.cos(ang) * r_hatch * 0.84,
            hatch_c.y + math.sin(ang) * r_hatch * 0.84,
            hatch_c.z + 0.018,
        ))))
    sky_ctr = bm_glass.verts.new(Vector((hatch_c.x, hatch_c.y, hatch_c.z + 0.045)))
    for j in range(24):
        jn = (j + 1) % 24
        try:
            bm_glass.faces.new((sky_ctr, sky_verts[j], sky_verts[jn]))
        except ValueError:
            pass
    # 6 radial hatch spokes + central boss + aft hinge knuckles
    for k in range(6):
        ang = math.radians(30.0 + k * 60.0)
        p_out = Vector((
            hatch_c.x + math.cos(ang) * r_hatch * 0.90,
            hatch_c.y + math.sin(ang) * r_hatch * 0.90,
            hatch_c.z + 0.036,
        ))
        append_chamfered_beam(
            bm_mech,
            Vector((hatch_c.x, hatch_c.y, hatch_c.z + 0.050)),
            p_out,
            normal_dir=(0.0, 0.0, 1.0),
            width=0.042 * rx,
            half_thick=0.020 * rx,
            bevel_frac=0.30,
        )
    lib.append_cylinder(
        bm_mech,
        (hatch_c.x, hatch_c.y, hatch_c.z + 0.01),
        (hatch_c.x, hatch_c.y, hatch_c.z + 0.075),
        0.11 * rx,
        0.09 * rx,
        segs=24,
        bevel=0.012,
    )
    for sx in (-0.16, 0.16):
        lib.append_beveled_box(
            bm_mech,
            (hatch_c.x + sx * rx, hatch_c.y + r_hatch * 1.06, hatch_c.z + 0.02),
            (0.08 * rx, 0.14 * ry, 0.08 * rz),
            bevel=0.015,
            segs=1,
        )

    # -----------------------------------------------------------------------
    # G. Optional Aft Gunner Viewport & Rear Gunner (fo_tie_sf Two-Seater)
    # -----------------------------------------------------------------------
    if aft_gunner_viewport:
        aft_axis = Vector((0.0, 0.80, 0.60)).normalized()
        aft_pos = Vector((cx, cy + ry * 0.78, cz + rz * 0.56))
        r_aft = 0.44 * rx
        aft_prof = [
            (r_aft * 0.82, -0.05),
            (r_aft * 0.86, 0.045),
            (r_aft * 1.06, 0.050),
            (r_aft * 1.14, -0.04),
        ]
        append_ring_collar(
            bm_mech,
            center=aft_pos,
            axis_vec=aft_axis,
            profile_2d=aft_prof,
            segs=24,
        )
        # Rear gunner glass dome
        ref_u = Vector((1.0, 0.0, 0.0))
        ref_v = aft_axis.cross(ref_u).normalized()
        ag_ring = []
        for j in range(24):
            ang = (2.0 * math.pi * j) / 24.0
            pt = aft_pos + (ref_u * math.cos(ang) + ref_v * math.sin(ang)) * (r_aft * 0.86) + aft_axis * 0.015
            ag_ring.append(bm_glass.verts.new(pt))
        ag_ctr = bm_glass.verts.new(aft_pos + aft_axis * 0.09)
        for j in range(24):
            jn = (j + 1) % 24
            try:
                bm_glass.faces.new((ag_ctr, ag_ring[j], ag_ring[jn]))
            except ValueError:
                pass
        # 6 beveled mullions across rear gunner window
        for k in range(6):
            ang = math.radians(k * 60.0)
            p_edge = aft_pos + (ref_u * math.cos(ang) + ref_v * math.sin(ang)) * (r_aft * 0.90) + aft_axis * 0.032
            append_chamfered_beam(
                bm_mech,
                aft_pos + aft_axis * 0.095,
                p_edge,
                normal_dir=aft_axis,
                width=0.042 * rx,
                half_thick=0.020 * rx,
                bevel_frac=0.30,
            )
        # Rear-facing gunner torso, helmet & console visible behind aft glass
        lib.append_beveled_box(
            bm_mech,
            (cx, cy + 0.56 * ry, cz - 0.02 * rz),
            (0.42 * rx, 0.22 * ry, 0.38 * rz),
            bevel=0.04,
            segs=1,
        )
        lib.append_sphere(
            bm_mech,
            (cx, cy + 0.56 * ry, cz + 0.24 * rz),
            0.18 * rx,
            0.19 * ry,
            0.20 * rz,
            segs=24,
            rings=14,
        )
        lib.append_beveled_box(
            bm_mfd,
            (cx, cy + 0.72 * ry, cz + 0.14 * rz),
            (0.28 * rx, 0.04 * ry, 0.10 * rz),
            bevel=0.008,
            rot_euler=(-0.45, 0.0, 0.0),
        )

    # -----------------------------------------------------------------------
    # H. Optional Dorsal Tactical Comms Antenna Mast (fo_tie_sf)
    # -----------------------------------------------------------------------
    if dorsal_comms_mast:
        mx = cx + 0.62 * rx
        my = cy + 0.18 * ry
        mz = cz + 0.92 * rz
        # Armored base housing nestled into upper-port hull shoulder
        lib.append_beveled_box(
            bm_trim,
            (mx, my, mz),
            (0.28 * rx, 0.58 * ry, 0.26 * rz),
            bevel=0.03,
            rot_euler=(0.0, -0.32, 0.0),
        )
        # Sleek swept dorsal antenna fin mast
        mast_poly = [
            (my - 0.22 * ry, mz + 0.04 * rz),
            (my + 0.24 * ry, mz + 0.04 * rz),
            (my + 0.34 * ry, mz + 0.86 * rz),
            (my + 0.02 * ry, mz + 0.88 * rz),
        ]
        lib.append_prism_extrude(
            bm_mech,
            mast_poly,
            mx - 0.045 * rx,
            mx + 0.045 * rx,
            bevel=0.015,
            segs=2,
            axis="X",
        )
        # Forward-facing transceiver sensor tube + dual whip prongs
        lib.append_cylinder(
            bm_mech,
            (mx, my + 0.24 * ry, mz + 0.76 * rz),
            (mx, my - 0.28 * ry, mz + 0.76 * rz),
            0.055 * rx,
            0.036 * rx,
            segs=24,
            bevel=0.008,
        )
        lib.append_cylinder(
            bm_mech,
            (mx, my + 0.18 * ry, mz + 0.86 * rz),
            (mx, my + 0.36 * ry, mz + 1.24 * rz),
            0.022 * rx,
            0.010 * rx,
            segs=24,
        )
        lib.append_beveled_box(
            bm_trim,
            (mx, my + 0.14 * ry, mz + 0.44 * rz),
            (0.14 * rx, 0.30 * ry, 0.12 * rz),
            bevel=0.018,
            segs=1,
        )

    # Finalize cockpit mesh objects
    hull_mats = [mat_hull, mat_port_accent] if mat_port_accent is not None else mat_hull
    make_mesh_object_ex(f"{name_prefix}_CockpitSphere", bm_hull, mats=hull_mats, parent=parent_root, uv_scale=0.28, smooth_deg=38.0)
    make_mesh_object_ex(f"{name_prefix}_CockpitTrim", bm_trim, mats=mat_trim, parent=parent_root, uv_scale=0.30, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_ViewportAndInterior", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.36, smooth_deg=34.0)
    make_glass_mesh_object(f"{name_prefix}_ViewportGlass", bm_glass, mat=mat_glass, parent=parent_root, center_ref=center)
    make_mesh_object_ex(f"{name_prefix}_InteriorMFD", bm_mfd, mats=mat_mfd, parent=parent_root, uv_scale=0.40, smooth_deg=30.0)


# ===========================================================================
# 3. Shared Wing Pylon Builders & Wing Hub Assemblies
# ===========================================================================

def build_tubular_tie_pylons(
    parent_root,
    mat_pylon,
    mat_hub,
    mat_mech,
    x_root=1.06,
    x_wing=3.06,
    y_center=0.0,
    z_center=0.0,
    mat_port_accent=None,
    name_prefix="TIE",
):
    """
    Build Sienar tapered octagonal wing pylons with stepped root collars, radiating gusset fins,
    external machined coolant pipes + clamps, and layered hexagonal inner/outer wing hubs.
    """
    bm_pylon = bmesh.new()
    bm_hub = bmesh.new()
    bm_mech = bmesh.new()
    bm_accent = bmesh.new() if mat_port_accent is not None else None

    for side in (-1.0, 1.0):
        # 1. Tapered octagonal armored pylon spar lofted along X
        stations = [
            (x_root * 0.96, 0.56, 0.44),
            (x_root + (x_wing - x_root) * 0.25, 0.46, 0.34),
            (x_root + (x_wing - x_root) * 0.72, 0.42, 0.30),
            (x_wing * 0.99, 0.50, 0.38),
        ]
        rings = []
        for x_s, ry_s, rz_s in stations:
            ring = []
            for k in range(16):
                ang = math.radians(11.25 + k * 22.5)
                ca = math.cos(ang)
                sa = math.sin(ang)
                # Chamfered octagonal super-ellipse
                sy = math.copysign(abs(ca) ** 0.78, ca)
                sz = math.copysign(abs(sa) ** 0.78, sa)
                ring.append((side * x_s, y_center + sy * ry_s, z_center + sz * rz_s))
            rings.append(ring)
        if side < 0.0:
            rings = [list(reversed(r)) for r in rings]
        lib.add_loft(bm_pylon, rings, cap_start=True, cap_end=True)

        # 2. Stepped 32-seg root collar flange + 8 radiating gusset fins at sphere junction
        collar_prof = [
            (0.46, -0.10),
            (0.64, -0.08),
            (0.66, 0.04),
            (0.56, 0.16),
            (0.45, 0.18),
        ]
        append_ring_collar(
            bm_pylon,
            center=(side * (x_root + 0.08), y_center, z_center),
            axis_vec=(side, 0.0, 0.0),
            profile_2d=collar_prof,
            segs=32,
        )
        for k in range(8):
            ang = math.radians(k * 45.0)
            fy = y_center + math.cos(ang) * 0.52
            fz = z_center + math.sin(ang) * 0.44
            lib.append_beveled_box(
                bm_pylon,
                (side * (x_root + 0.16), fy, fz),
                (0.32, 0.16, 0.075),
                bevel=0.015,
                segs=1,
                rot_euler=(ang, 0.0, 0.0),
            )

        # 3. Mid-pylon armored cuff sleeve (crimson on port side for fo_tie_sf!)
        cuff_bm = bm_accent if (bm_accent is not None and side > 0.0) else bm_pylon
        x_mid = x_root + (x_wing - x_root) * 0.52
        lib.append_beveled_box(
            cuff_bm,
            (side * x_mid, y_center, z_center),
            (0.42, 0.94, 0.70),
            bevel=0.045,
            segs=2,
        )

        # 4. 4 External gunmetal power/coolant conduit tubes + clamp rings
        for (oy, oz) in [(-0.34, 0.25), (0.34, 0.25), (-0.34, -0.25), (0.34, -0.25)]:
            lib.append_cylinder(
                bm_mech,
                (side * (x_root + 0.05), y_center + oy, z_center + oz),
                (side * (x_wing - 0.06), y_center + oy, z_center + oz),
                0.042,
                0.040,
                segs=24,
            )

        # 5. Inner & Outer Beveled Hexagonal Wing-Hub Mounting Plates
        hex_r_in = 0.78
        hex_poly = [
            (y_center + math.cos(math.radians(k * 60.0)) * hex_r_in, z_center + math.sin(math.radians(k * 60.0)) * hex_r_in)
            for k in range(6)
        ]
        # Inner wing mount plate (facing cockpit)
        lib.append_prism_extrude(
            bm_hub,
            hex_poly,
            side * (x_wing - 0.18),
            side * (x_wing - 0.03),
            bevel=0.03,
            segs=2,
            axis="X",
        )
        # Outer wing hub armor plate (outside face of wing)
        outer_bm = bm_accent if (bm_accent is not None and side > 0.0) else bm_hub
        lib.append_prism_extrude(
            outer_bm,
            hex_poly,
            side * (x_wing + 0.04),
            side * (x_wing + 0.16),
            bevel=0.03,
            segs=2,
            axis="X",
        )
        # Outer octagonal hub cap boss + cooling vent ring
        lib.append_cylinder(
            bm_mech,
            (side * (x_wing + 0.12), y_center, z_center),
            (side * (x_wing + 0.24), y_center, z_center),
            0.38,
            0.30,
            segs=24,
            bevel=0.025,
        )
        lib.append_cylinder(
            bm_hub,
            (side * (x_wing + 0.22), y_center, z_center),
            (side * (x_wing + 0.28), y_center, z_center),
            0.22,
            0.18,
            segs=24,
            bevel=0.015,
        )

    make_mesh_object_ex(f"{name_prefix}_Pylons", bm_pylon, mats=mat_pylon, parent=parent_root, uv_scale=0.26, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_WingHubs", bm_hub, mats=mat_hub, parent=parent_root, uv_scale=0.28, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_PylonConduits", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.38, smooth_deg=34.0)
    if bm_accent is not None and len(bm_accent.verts) > 0:
        make_mesh_object_ex(f"{name_prefix}_PylonAccent", bm_accent, mats=mat_port_accent, parent=parent_root, uv_scale=0.28, smooth_deg=26.0)
    elif bm_accent is not None:
        bm_accent.free()


def build_broad_tie_pylons(
    parent_root,
    mat_hull,
    mat_trim,
    mat_mech,
    x_root=1.02,
    x_wing=4.48,
    y_front_root=-0.42,
    y_aft_root=1.72,
    y_front_tip=-0.62,
    y_aft_tip=1.36,
    half_z_root=0.34,
    half_z_tip=0.26,
    name_prefix="TIE",
):
    """
    Build broad, beveled, armored trapezoidal wing struts for Darth Vader's TIE/x1
    and the TIE/ad Avenger, complete with recessed cooling trenches, louver ribs,
    coolant conduits, and outer armored hexagonal hub bosses.
    """
    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()

    for side in (-1.0, 1.0):
        # 1. Lofted beveled airfoil/trapezoidal strut box from hull flank to outer wing
        fracs = [0.0, 0.14, 0.86, 1.0]
        rings = []
        for f in fracs:
            xf = side * (x_root + (x_wing - x_root) * f)
            yf = y_front_root + (y_front_tip - y_front_root) * f
            ya = y_aft_root + (y_aft_tip - y_aft_root) * f
            hz = half_z_root + (half_z_tip - half_z_root) * f
            if f in (0.0, 1.0):
                hz *= 1.12
            bev_y = 0.18
            bev_z = hz * 0.36
            # 8-point chamfered airfoil cross-section in YZ plane
            ring = [
                (xf, yf, 0.0),
                (xf, yf + bev_y, hz - bev_z * 0.4),
                (xf, yf + bev_y * 2.2, hz),
                (xf, ya - bev_y * 1.8, hz),
                (xf, ya, hz - bev_z),
                (xf, ya, -hz + bev_z),
                (xf, ya - bev_y * 1.8, -hz),
                (xf, yf + bev_y * 2.2, -hz),
                (xf, yf + bev_y, -hz + bev_z * 0.4),
            ]
            if side < 0.0:
                ring = list(reversed(ring))
            rings.append(ring)
        lib.add_loft(bm_hull, rings, cap_start=True, cap_end=True)

        # 2. Recessed dorsal & ventral mechanical cooling trenches + 6 transverse cooling ribs
        x_mid = side * (0.5 * (x_root + x_wing))
        y_mid = 0.25 * (y_front_root + y_aft_root + y_front_tip + y_aft_tip)
        span_len = (x_wing - x_root) * 0.72
        for sz in (-1.0, 1.0):
            z_surf = sz * (0.5 * (half_z_root + half_z_tip) + 0.015)
            lib.append_beveled_box(
                bm_trim,
                (x_mid, y_mid, z_surf),
                (span_len, 0.74, 0.08),
                bevel=0.02,
                segs=1,
            )
            for k in range(6):
                xk = side * (x_root + (x_wing - x_root) * (0.20 + k * 0.12))
                lib.append_beveled_box(
                    bm_mech,
                    (xk, y_mid, z_surf + sz * 0.035),
                    (0.10, 0.62, 0.07),
                    bevel=0.012,
                    segs=1,
                )

        # 3. Leading & trailing machined gunmetal conduit pipes along strut
        for (yr, yt) in [(y_front_root + 0.28, y_front_tip + 0.26), (y_aft_root - 0.24, y_aft_tip - 0.22)]:
            for sz in (-0.65, 0.65):
                lib.append_cylinder(
                    bm_mech,
                    (side * (x_root + 0.08), yr, sz * half_z_root),
                    (side * (x_wing - 0.08), yt, sz * half_z_tip),
                    0.042,
                    0.038,
                    segs=24,
                )

        # 4. Outer armored hexagonal wing-hub fairing plate + circular cap boss
        y_hub = 0.5 * (y_front_tip + y_aft_tip)
        hub_poly = [
            (y_hub - 0.92, 0.0),
            (y_hub - 0.50, 0.44),
            (y_hub + 0.50, 0.44),
            (y_hub + 0.92, 0.0),
            (y_hub + 0.50, -0.44),
            (y_hub - 0.50, -0.44),
        ]
        lib.append_prism_extrude(
            bm_trim,
            hub_poly,
            side * (x_wing + 0.04),
            side * (x_wing + 0.17),
            bevel=0.03,
            segs=2,
            axis="X",
        )
        lib.append_cylinder(
            bm_mech,
            (side * (x_wing + 0.14), y_hub, 0.0),
            (side * (x_wing + 0.24), y_hub, 0.0),
            0.30,
            0.24,
            segs=24,
            bevel=0.02,
        )

    make_mesh_object_ex(f"{name_prefix}_BroadPylons", bm_hull, mats=mat_hull, parent=parent_root, uv_scale=0.22, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_PylonArmor", bm_trim, mats=mat_trim, parent=parent_root, uv_scale=0.26, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_PylonMech", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.36, smooth_deg=34.0)


# ===========================================================================
# 4. Shared Vertical Hexagonal Wing Builder (First Order TIE/fo & TIE/sf)
# ===========================================================================

def build_hex_solar_wings(
    parent_root,
    mat_frame,
    mat_solar,
    mat_mech,
    x_wing=3.08,
    half_h=3.60,
    mid_half_y=3.02,
    top_half_y=1.66,
    name_prefix="FOTIE",
):
    """
    Build tall vertical First Order hexagonal solar wings with crisp light-grey/off-white
    beveled perimeter frames, 8-quadrant radial/vertical lattice ribs, horizontal stiffeners,
    corner splice brackets, and flat dark-charcoal 2K tie_solar panels (smooth_deg=24.0).
    """
    bm_frame = bmesh.new()
    bm_solar = bmesh.new()
    bm_mech = bmesh.new()

    for side in (-1.0, 1.0):
        xw = side * x_wing
        n_out = Vector((side, 0.0, 0.0))

        p_mf = Vector((xw, -mid_half_y, 0.0))
        p_tf = Vector((xw, -top_half_y, half_h))
        p_ta = Vector((xw, top_half_y, half_h))
        p_ma = Vector((xw, mid_half_y, 0.0))
        p_ba = Vector((xw, top_half_y, -half_h))
        p_bf = Vector((xw, -top_half_y, -half_h))
        p_ctr = Vector((xw, 0.0, 0.0))

        # Horizontal secondary cross-bar height at 52% up/down
        z_bar = half_h * 0.52
        y_bar = mid_half_y + (top_half_y - mid_half_y) * 0.52

        # Upper convex trapezoid panel + 3 radial ribs (front-top, vertical center, aft-top) + crossbar
        upper_ribs = [
            (p_ctr, p_tf),
            (p_ctr, Vector((xw, 0.0, half_h))),
            (p_ctr, p_ta),
            (Vector((xw, -y_bar, z_bar)), Vector((xw, y_bar, z_bar))),
        ]
        add_tie_wing_quad(
            bm_frame,
            bm_solar,
            corners=[p_mf, p_tf, p_ta, p_ma],
            side_sign=side,
            frame_w=0.20,
            frame_half_t=0.078,
            solar_half_t=0.034,
            edge_flags=(True, True, True, False),
            ribs=upper_ribs,
            rib_w=0.105,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Lower convex trapezoid panel + mirrored ribs
        lower_ribs = [
            (p_ctr, p_bf),
            (p_ctr, Vector((xw, 0.0, -half_h))),
            (p_ctr, p_ba),
            (Vector((xw, -y_bar, -z_bar)), Vector((xw, y_bar, -z_bar))),
        ]
        add_tie_wing_quad(
            bm_frame,
            bm_solar,
            corners=[p_mf, p_ma, p_ba, p_bf],
            side_sign=side,
            frame_w=0.20,
            frame_half_t=0.078,
            solar_half_t=0.034,
            edge_flags=(False, True, True, True),
            ribs=lower_ribs,
            rib_w=0.105,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Heavy horizontal center spine beam running Mid-Front to Mid-Aft
        append_chamfered_beam(
            bm_frame,
            p_mf,
            p_ma,
            normal_dir=n_out,
            width=0.18,
            half_thick=0.088,
            bevel_frac=0.30,
            extend=0.04,
        )

        # Leading & trailing edge recessed dark gunmetal radiator bracket caps
        for p_end in (p_mf, p_ma):
            lib.append_beveled_box(
                bm_mech,
                (p_end.x, p_end.y, 0.0),
                (0.19, 0.24, 0.34),
                bevel=0.025,
                segs=1,
            )
        for z_sgn in (-1.0, 1.0):
            lib.append_beveled_box(
                bm_mech,
                (xw, 0.0, z_sgn * (half_h - 0.04)),
                (0.19, 0.42, 0.16),
                bevel=0.02,
                segs=1,
            )

    make_mesh_object_ex(f"{name_prefix}_WingFrames", bm_frame, mats=mat_frame, parent=parent_root, uv_scale=0.22, smooth_deg=24.0)
    make_mesh_object_ex(f"{name_prefix}_SolarPanels", bm_solar, mats=mat_solar, parent=parent_root, uv_scale=0.28, smooth_deg=20.0, keep_uv=True)
    make_mesh_object_ex(f"{name_prefix}_WingEdgeCaps", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.36, smooth_deg=26.0)


# ===========================================================================
# 5. Shared Aft Armored Hyperdrive / Reactor Tail Deck (TIE/x1 & TIE/ad)
# ===========================================================================

def _interp_stations(stations, y_val):
    """Linearly interpolate (half_w, top_z, bot_z) along aft hull stations at y_val."""
    if y_val <= stations[0][0]:
        return stations[0][1], stations[0][2], stations[0][3]
    for i in range(len(stations) - 1):
        y0, hw0, tz0, bz0 = stations[i]
        y1, hw1, tz1, bz1 = stations[i + 1]
        if y_val <= y1:
            t = (y_val - y0) / max(y1 - y0, 1e-6)
            return (
                hw0 + (hw1 - hw0) * t,
                tz0 + (tz1 - tz0) * t,
                bz0 + (bz1 - bz0) * t,
            )
    return stations[-1][1], stations[-1][2], stations[-1][3]


def build_aft_reactor_deck(
    parent_root,
    mat_hull,
    mat_trim,
    mat_mech,
    stations,
    louver_count=9,
    louver_y_range=(1.10, 2.75),
    louver_z=0.64,
    dorsal_fin=False,
    name_prefix="TIE",
):
    """
    Build an elongated beveled aft hyperdrive/reactor tail housing with layered top armor,
    twin recessed dorsal cooling louver bays, flank radiator slats, ventral shield keel,
    and optional swept dorsal stabilizer ridge (for TIE/ad Avenger).
    stations: list of (y_pos, half_w, top_z, bot_z)
    """
    bm_hull = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()

    # 1. Multi-station beveled octagonal-trapezoid aft hull loft
    rings = []
    for (yp, hw, tz, bz) in stations:
        bw = hw * 0.24
        bt = (tz - bz) * 0.18
        ring = [
            (hw - bw, yp, tz),
            (hw, yp, tz - bt),
            (hw, yp, bz + bt),
            (hw - bw, yp, bz),
            (-hw + bw, yp, bz),
            (-hw, yp, bz + bt),
            (-hw, yp, tz - bt),
            (-hw + bw, yp, tz),
        ]
        rings.append(ring)
    lib.add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    y_start = stations[0][0]
    y_end = stations[-1][0]
    ly0, ly1 = louver_y_range
    l_len = ly1 - ly0
    ly_mid = 0.5 * (ly0 + ly1)

    hw_mid, tz_mid, bz_mid = _interp_stations(stations, ly_mid)
    _, tz_l0, _ = _interp_stations(stations, ly0)
    _, tz_l1, _ = _interp_stations(stations, ly1)
    deck_slope = math.atan2(tz_l1 - tz_l0, max(l_len, 1e-4))

    # 2. Recessed dorsal cooling vent bays + crisp angled beveled radiator louver blades
    for sx in (-1.0, 1.0):
        # Dark recessed bay floor flush with sloped upper deck
        lib.append_beveled_box(
            bm_mech,
            (sx * hw_mid * 0.44, ly_mid, tz_mid + 0.01),
            (hw_mid * 0.44, l_len, 0.07),
            bevel=0.015,
            segs=1,
            rot_euler=(deck_slope, 0.0, 0.0),
        )
        # Beveled louver fin blades interpolated smoothly along exact sloped deck profile
        for k in range(louver_count):
            yk = ly0 + (k + 0.5) * (l_len / float(louver_count))
            hw_k, tz_k, _ = _interp_stations(stations, yk)
            lib.append_beveled_box(
                bm_trim,
                (sx * hw_k * 0.44, yk, tz_k + 0.055),
                (hw_k * 0.40, 0.055, 0.11),
                bevel=0.010,
                segs=1,
                rot_euler=(0.48, 0.0, 0.0),
            )
        # Outer raised armored deck shoulder cheek rails
        lib.append_beveled_box(
            bm_trim,
            (sx * hw_mid * 0.78, ly_mid, tz_mid - 0.01),
            (hw_mid * 0.22, l_len * 1.10, 0.13),
            bevel=0.025,
            segs=1,
            rot_euler=(deck_slope, 0.0, 0.0),
        )
        # Flank armored heat-sink side pods
        lib.append_beveled_box(
            bm_trim,
            (sx * (hw_mid * 0.94), ly_mid + 0.10, 0.04),
            (0.14, l_len * 0.90, (tz_mid - bz_mid) * 0.50),
            bevel=0.025,
            segs=1,
        )
        # Dorsal reactor coolant conduit pipe along center spine
        _, tz_p0, _ = _interp_stations(stations, y_start + 0.35)
        _, tz_p1, _ = _interp_stations(stations, y_end - 0.22)
        lib.append_cylinder(
            bm_mech,
            (sx * 0.14, y_start + 0.35, tz_p0 + 0.04),
            (sx * 0.14, y_end - 0.22, tz_p1 + 0.04),
            0.036,
            0.032,
            segs=24,
        )

    # 3. Central dorsal spine ridge OR swept TIE/ad Avenger dorsal stabilizer fin
    if dorsal_fin:
        _, tz_f0, _ = _interp_stations(stations, y_start + 0.45)
        _, tz_f1, _ = _interp_stations(stations, y_end - 0.18)
        fin_poly = [
            (y_start + 0.45, tz_f0 - 0.04),
            (y_end - 0.18, tz_f1 - 0.04),
            (y_end - 0.04, tz_f1 + 0.86),
            (y_end - 0.55, tz_f1 + 0.92),
            (y_start + 0.85, tz_f0 + 0.24),
        ]
        lib.append_prism_extrude(
            bm_hull,
            fin_poly,
            -0.085,
            0.085,
            bevel=0.024,
            segs=2,
            axis="X",
        )
        # Gunmetal dorsal fin spine cap rail
        append_chamfered_beam(
            bm_mech,
            (0.0, y_start + 0.85, tz_f0 + 0.25),
            (0.0, y_end - 0.55, tz_f1 + 0.93),
            normal_dir=(1.0, 0.0, 0.0),
            width=0.09,
            half_thick=0.075,
            bevel_frac=0.30,
        )
    else:
        # Vader TIE/x1 armored hyperdrive spine ridge
        lib.append_beveled_box(
            bm_hull,
            (0.0, ly_mid, tz_mid + 0.06),
            (0.26, l_len * 1.18, 0.20),
            bevel=0.035,
            segs=2,
            rot_euler=(deck_slope, 0.0, 0.0),
        )

    # 4. Ventral armored shield generator keel bulge
    _, _, bz_l0 = _interp_stations(stations, ly0)
    _, _, bz_l1 = _interp_stations(stations, ly1)
    keel_slope = math.atan2(bz_l1 - bz_l0, max(l_len, 1e-4))
    lib.append_beveled_box(
        bm_trim,
        (0.0, ly_mid - 0.08, bz_mid - 0.06),
        (hw_mid * 0.90, l_len * 1.04, 0.22),
        bevel=0.045,
        segs=2,
        rot_euler=(keel_slope, 0.0, 0.0),
    )

    # 5. Stern thruster bay bumper cowling framing the twin rear ion nozzles
    hw_st = stations[-1][1]
    tz_st = stations[-1][2]
    bz_st = stations[-1][3]
    lib.append_beveled_box(
        bm_trim,
        (0.0, y_end + 0.04, tz_st + 0.02),
        (hw_st * 1.65, 0.26, 0.12),
        bevel=0.025,
        segs=1,
    )
    lib.append_beveled_box(
        bm_trim,
        (0.0, y_end + 0.04, bz_st - 0.02),
        (hw_st * 1.65, 0.26, 0.12),
        bevel=0.025,
        segs=1,
    )

    make_mesh_object_ex(f"{name_prefix}_AftHull", bm_hull, mats=mat_hull, parent=parent_root, uv_scale=0.22, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_AftArmor", bm_trim, mats=mat_trim, parent=parent_root, uv_scale=0.26, smooth_deg=26.0)
    make_mesh_object_ex(f"{name_prefix}_AftMech", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.36, smooth_deg=30.0)


# ===========================================================================
# 6. Helper for Aft Circular Reactor Ring & Twin Ion Exhaust Nozzles
# ===========================================================================

def add_tie_aft_reactor_and_nozzles(
    parent_root,
    mat_housing,
    mat_mech,
    mat_glow,
    nozzle_x=0.34,
    nozzle_y=1.42,
    nozzle_z=0.0,
    nozzle_r=0.22,
    nozzle_len=0.56,
    add_sphere_collar=True,
    collar_y=1.18,
    collar_r=0.72,
    name_prefix="TIE",
):
    """Build twin rear ion turbine nozzles (+ optional circular aft sphere reactor shroud)."""
    bm_house = bmesh.new()
    bm_mech = bmesh.new()
    bm_glow = bmesh.new()

    if add_sphere_collar:
        collar_prof = [
            (collar_r * 0.84, -0.14),
            (collar_r * 1.02, -0.10),
            (collar_r * 1.00, 0.14),
            (collar_r * 0.88, 0.24),
            (collar_r * 0.72, 0.24),
        ]
        append_ring_collar(
            bm_house,
            center=(0.0, collar_y, nozzle_z),
            axis_vec=(0.0, 1.0, 0.0),
            profile_2d=collar_prof,
            segs=32,
        )
        # Central recessed reactor grille boss between twin ion ports
        lib.append_cylinder(
            bm_mech,
            (0.0, collar_y + 0.06, nozzle_z),
            (0.0, collar_y + 0.24, nozzle_z),
            collar_r * 0.74,
            collar_r * 0.70,
            segs=28,
            bevel=0.02,
        )
        # Horizontal divider bar & cooling slots
        lib.append_beveled_box(
            bm_house,
            (0.0, collar_y + 0.24, nozzle_z),
            (collar_r * 1.56, 0.12, 0.14),
            bevel=0.02,
            segs=1,
        )

    engine_pts = []
    for sx in (-1.0, 1.0):
        nc = Vector((sx * nozzle_x, nozzle_y, nozzle_z))
        lib.add_turbine_nozzle(
            bm_mech,
            bm_glow,
            center=nc,
            radius=nozzle_r,
            length=nozzle_len,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=12,
        )
        engine_pts.append((nc.x, nc.y + nozzle_len * 0.42, nc.z))

    if len(bm_house.verts) > 0:
        make_mesh_object_ex(f"{name_prefix}_AftHousing", bm_house, mats=mat_housing, parent=parent_root, uv_scale=0.28, smooth_deg=32.0)
    else:
        bm_house.free()
    make_mesh_object_ex(f"{name_prefix}_IonNozzles", bm_mech, mats=mat_mech, parent=parent_root, uv_scale=0.38, smooth_deg=36.0)
    make_mesh_object_ex(f"{name_prefix}_EngineGlow", bm_glow, mats=mat_glow, parent=parent_root, uv_scale=0.40, smooth_deg=34.0)
    return engine_pts


# ===========================================================================
# 7. Ship 1: Emperor's Royal Guard Crimson TIE/in Interceptor
# ===========================================================================

def build_tie_interceptor_royal(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Interceptor_Royal_Root")

    # 2K PBR Materials (exact Royal Guard lacquered blood-crimson palette)
    mat_crimson = lib.make_pbr_hull_material(
        "RoyalCrimson_Hull",
        base_rgb=(0.56, 0.055, 0.065),
        metallic=0.22,
        roughness=0.34,
        weather=0.22,
        panel_scale=8,
        style="military",
        size=2048,
        seed=101,
    )
    mat_dark_crimson = lib.make_pbr_hull_material(
        "RoyalCrimson_Trim",
        base_rgb=(0.35, 0.032, 0.042),
        metallic=0.28,
        roughness=0.38,
        weather=0.25,
        panel_scale=10,
        style="military",
        size=2048,
        seed=102,
    )
    mat_solar = lib.make_pbr_hull_material(
        "Royal_SolarPanel",
        base_rgb=(0.065, 0.070, 0.085),
        metallic=0.24,
        roughness=0.38,
        weather=0.10,
        panel_scale=10,
        style="tie_solar",
        size=2048,
        seed=103,
    )
    mat_gunmetal = lib.make_pbr_hull_material(
        "Royal_Gunmetal",
        base_rgb=(0.15, 0.16, 0.19),
        metallic=0.68,
        roughness=0.36,
        weather=0.30,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=104,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.05, 0.08), alpha=0.38)
    mat_eng_glow = lib.make_emissive_material("Royal_EngineGlow", rgb=(0.98, 0.22, 0.16), strength=5.2)
    mat_mfd_glow = lib.make_emissive_material("Royal_MFDGlow", rgb=(1.0, 0.28, 0.18), strength=2.6)

    # 1. 32-seg Royal Crimson Cockpit Sphere + Visible Pilot Interior + 8-Spoke Viewport
    build_tie_cockpit_pod(
        root,
        mat_hull=mat_crimson,
        mat_trim=mat_dark_crimson,
        mat_mech=mat_gunmetal,
        mat_glass=mat_glass,
        mat_mfd=mat_mfd_glow,
        center=(0.0, 0.24, 0.0),
        radii=(1.24, 1.24, 1.24),
        chin_sensor_style="sensor",
        name_prefix="RoyalInt",
    )

    # 2. Twin Crimson-Shrouded Rear Ion Drive Nozzles
    engine_pts = add_tie_aft_reactor_and_nozzles(
        root,
        mat_housing=mat_crimson,
        mat_mech=mat_gunmetal,
        mat_glow=mat_eng_glow,
        nozzle_x=0.34,
        nozzle_y=1.48,
        nozzle_z=0.0,
        nozzle_r=0.22,
        nozzle_len=0.56,
        add_sphere_collar=True,
        collar_y=1.24,
        collar_r=0.72,
        name_prefix="RoyalInt",
    )

    # 3. Wing Pylons & Crimson Hub Plates
    build_tubular_tie_pylons(
        root,
        mat_pylon=mat_crimson,
        mat_hub=mat_dark_crimson,
        mat_mech=mat_gunmetal,
        x_root=1.04,
        x_wing=3.02,
        y_center=0.28,
        z_center=0.0,
        name_prefix="RoyalInt",
    )

    # 4. Razor-Sharp Bent Dagger Solar Wings (4 convex segments per wing, smooth_deg=24.0)
    bm_wframe = bmesh.new()
    bm_wsolar = bmesh.new()
    bm_weapons = bmesh.new()
    bm_pods = bmesh.new()
    cannon_pts = []

    x_mid = 3.02
    x_tip = 1.60
    z_fold = 0.74
    z_tip = 2.86

    for side in (-1.0, 1.0):
        # Center vertical section split cleanly along z = 0 (100% convex upper & lower quads!)
        p_notch = Vector((side * x_mid, -0.62, 0.0))
        p_aft_c = Vector((side * x_mid, 4.26, 0.0))
        p_fu = Vector((side * x_mid, -2.55, z_fold))
        p_au = Vector((side * x_mid, 3.38, z_fold))
        p_fl = Vector((side * x_mid, -2.55, -z_fold))
        p_al = Vector((side * x_mid, 3.38, -z_fold))

        # Upper & Lower Dagger Blade Tips (angled inward 33.8 deg from vertical)
        p_tu_f = Vector((side * x_tip, -4.55, z_tip))
        p_tu_a = Vector((side * x_tip, 1.68, z_tip))
        p_tl_f = Vector((side * x_tip, -4.55, -z_tip))
        p_tl_a = Vector((side * x_tip, 1.68, -z_tip))

        # Upper-center vertical quad
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_notch, p_fu, p_au, p_aft_c],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(True, False, True, False),
            ribs=[(Vector((side * x_mid, 0.30, 0.0)), Vector((side * x_mid, 0.45, z_fold)))],
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )
        # Lower-center vertical quad
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_notch, p_aft_c, p_al, p_fl],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(False, True, False, True),
            ribs=[(Vector((side * x_mid, 0.30, 0.0)), Vector((side * x_mid, 0.45, -z_fold)))],
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Horizontal center spine beam along z = 0
        append_chamfered_beam(
            bm_wframe,
            p_notch,
            p_aft_c,
            normal_dir=(side, 0.0, 0.0),
            width=0.17,
            half_thick=0.088,
            bevel_frac=0.30,
            extend=0.04,
        )

        # Upper Bent Dagger Blade
        u_mid_f = p_fu.lerp(p_tu_f, 0.52)
        u_mid_a = p_au.lerp(p_tu_a, 0.52)
        u_ribs = [
            (Vector((side * x_mid, 0.32, z_fold)), p_tu_f.lerp(p_tu_a, 0.44)),
            (u_mid_f, u_mid_a),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fu, p_tu_f, p_tu_a, p_au],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(True, True, True, False),
            ribs=u_ribs,
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Lower Bent Dagger Blade
        l_mid_f = p_fl.lerp(p_tl_f, 0.52)
        l_mid_a = p_al.lerp(p_tl_a, 0.52)
        l_ribs = [
            (Vector((side * x_mid, 0.32, -z_fold)), p_tl_f.lerp(p_tl_a, 0.44)),
            (l_mid_f, l_mid_a),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fl, p_al, p_tl_a, p_tl_f],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(False, True, True, True),
            ribs=l_ribs,
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Heavy beveled fold-crease hinge spars bridging bend seams at z = +/-z_fold
        for (pa, pb, sz) in [(p_fu, p_au, 1.0), (p_fl, p_al, -1.0)]:
            n_bisect = Vector((side * 0.92, 0.0, sz * 0.38)).normalized()
            append_chamfered_beam(
                bm_wframe,
                pa,
                pb,
                normal_dir=n_bisect,
                width=0.22,
                half_thick=0.095,
                bevel_frac=0.32,
                extend=0.06,
            )

        # 4 Wingtip Dagger Laser Cannon Housings + add_laser_cannon
        for sz in (1.0, -1.0):
            pod_pos = Vector((side * (x_tip + 0.04), -4.18, sz * (z_tip - 0.06)))
            lib.append_beveled_box(
                bm_pods,
                pod_pos,
                (0.24, 0.88, 0.24),
                bevel=0.04,
                segs=2,
            )
            tip = lib.add_laser_cannon(
                bm_weapons,
                base_pos=(pod_pos.x, -4.24, pod_pos.z),
                length=1.14,
                radius=0.048,
                dir_vec=(0.0, -1.0, 0.0),
            )
            cannon_pts.append((tip.x, tip.y, tip.z))

    make_mesh_object_ex("RoyalInt_WingFrames", bm_wframe, mats=mat_crimson, parent=root, uv_scale=0.22, smooth_deg=24.0)
    make_mesh_object_ex("RoyalInt_SolarPanels", bm_wsolar, mats=mat_solar, parent=root, uv_scale=0.28, smooth_deg=20.0, keep_uv=True)
    make_mesh_object_ex("RoyalInt_CannonPods", bm_pods, mats=mat_dark_crimson, parent=root, uv_scale=0.30, smooth_deg=26.0)
    make_mesh_object_ex("RoyalInt_WingCannons", bm_weapons, mats=mat_gunmetal, parent=root, uv_scale=0.40, smooth_deg=36.0)

    out_glb = os.path.join(repo_root, "assets", "og", "tie_interceptor_royal.glb")
    meta_json = os.path.join(meta_dir, "tie_interceptor_royal.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=meta_json)


# ===========================================================================
# 8. Ship 2: Episode VII First Order TIE/fo Space Superiority Fighter
# ===========================================================================

def build_fo_tie(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("FO_TIE_Fighter_Root")

    # Authentic First Order INVERTED color scheme (matte obsidian pod + crisp white wing frames)
    mat_obsidian = lib.make_pbr_hull_material(
        "FO_ObsidianHull",
        base_rgb=(0.09, 0.10, 0.12),
        metallic=0.26,
        roughness=0.42,
        weather=0.22,
        panel_scale=8,
        style="military",
        size=2048,
        seed=201,
    )
    mat_white_frame = lib.make_pbr_hull_material(
        "FO_WhiteWingFrame",
        base_rgb=(0.76, 0.78, 0.82),
        metallic=0.18,
        roughness=0.48,
        weather=0.24,
        panel_scale=8,
        style="military",
        size=2048,
        seed=202,
    )
    mat_solar = lib.make_pbr_hull_material(
        "FO_SolarPanel",
        base_rgb=(0.085, 0.092, 0.110),
        metallic=0.24,
        roughness=0.40,
        weather=0.12,
        panel_scale=12,
        style="tie_solar",
        size=2048,
        seed=203,
    )
    mat_gunmetal = lib.make_pbr_hull_material(
        "FO_Gunmetal",
        base_rgb=(0.14, 0.15, 0.18),
        metallic=0.72,
        roughness=0.35,
        weather=0.28,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=204,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.05, 0.08), alpha=0.38)
    mat_eng_glow = lib.make_emissive_material("FO_EngineGlow", rgb=(1.0, 0.16, 0.12), strength=5.4)
    mat_mfd_glow = lib.make_emissive_material("FO_MFDGlow", rgb=(1.0, 0.25, 0.15), strength=2.6)

    # 1. Matte Obsidian 32-seg Cockpit Sphere + Visible Pilot Interior + 8-Spoke Viewport + Top Hatch
    build_tie_cockpit_pod(
        root,
        mat_hull=mat_obsidian,
        mat_trim=mat_obsidian,
        mat_mech=mat_gunmetal,
        mat_glass=mat_glass,
        mat_mfd=mat_mfd_glow,
        center=(0.0, 0.0, 0.0),
        radii=(1.26, 1.26, 1.26),
        chin_sensor_style="guns",
        name_prefix="FOTIE",
    )

    # 2. Twin Crisp Chin Laser Cannons
    bm_guns = bmesh.new()
    cannon_pts = []
    for sx in (-1.0, 1.0):
        tip = lib.add_laser_cannon(
            bm_guns,
            base_pos=(sx * 0.30, -1.04, -0.82),
            length=1.12,
            radius=0.046,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((tip.x, tip.y, tip.z))
    make_mesh_object_ex("FOTIE_ChinCannons", bm_guns, mats=mat_gunmetal, parent=root, uv_scale=0.40, smooth_deg=36.0)

    # 3. Twin Glowing Crimson-Red First Order Rear Ion Exhaust Ports
    engine_pts = add_tie_aft_reactor_and_nozzles(
        root,
        mat_housing=mat_obsidian,
        mat_mech=mat_gunmetal,
        mat_glow=mat_eng_glow,
        nozzle_x=0.34,
        nozzle_y=1.30,
        nozzle_z=0.0,
        nozzle_r=0.22,
        nozzle_len=0.54,
        add_sphere_collar=True,
        collar_y=1.06,
        collar_r=0.74,
        name_prefix="FOTIE",
    )

    # 4. Obsidian Wing Pylons Meeting Off-White Wing Hubs
    build_tubular_tie_pylons(
        root,
        mat_pylon=mat_obsidian,
        mat_hub=mat_white_frame,
        mat_mech=mat_gunmetal,
        x_root=1.06,
        x_wing=3.08,
        y_center=0.0,
        z_center=0.0,
        name_prefix="FOTIE",
    )

    # 5. Tall Vertical Hexagonal Wings (Crisp White Frames + Dark-Charcoal tie_solar)
    build_hex_solar_wings(
        root,
        mat_frame=mat_white_frame,
        mat_solar=mat_solar,
        mat_mech=mat_gunmetal,
        x_wing=3.08,
        half_h=3.60,
        mid_half_y=3.02,
        top_half_y=1.66,
        name_prefix="FOTIE",
    )

    out_glb = os.path.join(repo_root, "assets", "og", "fo_tie.glb")
    meta_json = os.path.join(meta_dir, "fo_tie.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=meta_json)


# ===========================================================================
# 9. Ship 3: Episode VII First Order Special Forces TIE/sf Two-Seater
# ===========================================================================

def build_ventral_sf_turret(parent_root, mat_obsidian, mat_crimson, mat_gunmetal, mat_optic):
    """
    Build the iconic Episode VII TIE/sf 3D sculpted ventral swivel twin-barrel heavy
    gunner turret dome beneath the cockpit belly, returning the twin-barrel muzzle point.
    """
    bm_obs = bmesh.new()
    bm_crim = bmesh.new()
    bm_mech = bmesh.new()
    bm_opt = bmesh.new()

    tz_base = -1.24
    ty_ctr = 0.04

    # 1. Heavy 32-seg stepped azimuth bearing turret collar integrated into belly
    ring_prof = [
        (0.46, 0.14),
        (0.66, 0.12),
        (0.66, -0.04),
        (0.56, -0.14),
        (0.42, -0.14),
    ]
    append_ring_collar(
        bm_mech,
        center=(0.0, ty_ctr, tz_base),
        axis_vec=(0.0, 0.0, 1.0),
        profile_2d=ring_prof,
        segs=32,
    )
    # 8 perimeter azimuth lock bolts
    for k in range(8):
        ang = math.radians(22.5 + k * 45.0)
        lib.append_beveled_box(
            bm_obs,
            (math.cos(ang) * 0.59, ty_ctr + math.sin(ang) * 0.59, tz_base - 0.04),
            (0.08, 0.08, 0.08),
            bevel=0.015,
            segs=1,
            rot_euler=(0.0, 0.0, ang),
        )

    # 2. Sculpted armored swivel turret hemisphere + beveled forward cheek shrouds
    lib.append_sphere(
        bm_obs,
        (0.0, ty_ctr, tz_base - 0.24),
        0.52,
        0.58,
        0.38,
        segs=28,
        rings=16,
    )
    lib.append_beveled_box(
        bm_obs,
        (0.0, ty_ctr - 0.06, tz_base - 0.42),
        (0.76, 0.86, 0.30),
        bevel=0.055,
        segs=2,
    )
    # Signature Special Forces crimson accent stripe on port cheek of turret housing
    lib.append_beveled_box(
        bm_crim,
        (0.39, ty_ctr - 0.04, tz_base - 0.40),
        (0.06, 0.62, 0.18),
        bevel=0.015,
        segs=1,
    )
    # Rear turret power capacitor drum & cooling radiator fins
    lib.append_cylinder(
        bm_mech,
        (-0.34, ty_ctr + 0.44, tz_base - 0.40),
        (0.34, ty_ctr + 0.44, tz_base - 0.40),
        0.16,
        0.16,
        segs=24,
        bevel=0.02,
    )
    # Side elevation trunnion bosses
    for sx in (-1.0, 1.0):
        lib.append_cylinder(
            bm_mech,
            (sx * 0.36, ty_ctr - 0.12, tz_base - 0.42),
            (sx * 0.48, ty_ctr - 0.12, tz_base - 0.42),
            0.14,
            0.12,
            segs=24,
            bevel=0.018,
        )

    # Forward optical targeting sensor pod with glowing crimson lens
    lib.append_beveled_box(
        bm_mech,
        (0.0, ty_ctr - 0.46, tz_base - 0.48),
        (0.22, 0.26, 0.18),
        bevel=0.025,
        segs=1,
    )
    lib.append_cylinder(
        bm_opt,
        (0.0, ty_ctr - 0.56, tz_base - 0.48),
        (0.0, ty_ctr - 0.61, tz_base - 0.48),
        0.055,
        0.050,
        segs=24,
    )

    # 3. Twin Heavy Swivel Autocannon Barrels (add_laser_cannon) + Barrel Brace Clamp
    gun_dir = Vector((0.0, -0.996, -0.087)).normalized()
    tips = []
    for sx in (-1.0, 1.0):
        tip = lib.add_laser_cannon(
            bm_mech,
            base_pos=(sx * 0.20, ty_ctr - 0.22, tz_base - 0.44),
            length=1.24,
            radius=0.055,
            dir_vec=gun_dir,
        )
        tips.append(tip)
    # Twin barrel stabilizer cross-clamp
    lib.append_beveled_box(
        bm_obs,
        (0.0, ty_ctr - 0.78, tz_base - 0.49),
        (0.50, 0.14, 0.12),
        bevel=0.02,
        segs=1,
    )

    make_mesh_object_ex("FOSF_TurretHousing", bm_obs, mats=mat_obsidian, parent=parent_root, uv_scale=0.30, smooth_deg=32.0)
    make_mesh_object_ex("FOSF_TurretCrimson", bm_crim, mats=mat_crimson, parent=parent_root, uv_scale=0.32, smooth_deg=26.0)
    make_mesh_object_ex("FOSF_TurretBarrels", bm_mech, mats=mat_gunmetal, parent=parent_root, uv_scale=0.40, smooth_deg=36.0)
    make_mesh_object_ex("FOSF_TurretOptic", bm_opt, mats=mat_optic, parent=parent_root, uv_scale=0.40, smooth_deg=34.0)

    mid_tip = (tips[0] + tips[1]) * 0.5
    return (mid_tip.x, mid_tip.y, mid_tip.z)


def build_fo_tie_sf(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("FO_TIE_SF_Root")

    # Authentic First Order Special Forces Materials (2K PBR)
    mat_obsidian = lib.make_pbr_hull_material(
        "FOSF_ObsidianHull",
        base_rgb=(0.09, 0.10, 0.12),
        metallic=0.26,
        roughness=0.42,
        weather=0.24,
        panel_scale=8,
        style="military",
        size=2048,
        seed=301,
    )
    mat_crimson = lib.make_pbr_hull_material(
        "FOSF_CrimsonMarking",
        base_rgb=(0.64, 0.065, 0.075),
        metallic=0.20,
        roughness=0.38,
        weather=0.26,
        panel_scale=8,
        style="military",
        size=2048,
        seed=302,
    )
    mat_white_frame = lib.make_pbr_hull_material(
        "FOSF_WhiteWingFrame",
        base_rgb=(0.76, 0.78, 0.82),
        metallic=0.18,
        roughness=0.48,
        weather=0.24,
        panel_scale=8,
        style="military",
        size=2048,
        seed=303,
    )
    mat_solar = lib.make_pbr_hull_material(
        "FOSF_SolarPanel",
        base_rgb=(0.085, 0.092, 0.110),
        metallic=0.24,
        roughness=0.40,
        weather=0.12,
        panel_scale=12,
        style="tie_solar",
        size=2048,
        seed=304,
    )
    mat_gunmetal = lib.make_pbr_hull_material(
        "FOSF_Gunmetal",
        base_rgb=(0.15, 0.16, 0.19),
        metallic=0.72,
        roughness=0.34,
        weather=0.30,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=305,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.05, 0.08), alpha=0.38)
    mat_eng_glow = lib.make_emissive_material("FOSF_EngineGlow", rgb=(1.0, 0.16, 0.12), strength=5.4)
    mat_mfd_glow = lib.make_emissive_material("FOSF_MFDGlow", rgb=(1.0, 0.24, 0.14), strength=2.6)

    # 1. Two-Seater Obsidian Sphere + Port Crimson Markings + Aft Gunner Window + Dorsal Comms Mast
    build_tie_cockpit_pod(
        root,
        mat_hull=mat_obsidian,
        mat_trim=mat_obsidian,
        mat_mech=mat_gunmetal,
        mat_glass=mat_glass,
        mat_mfd=mat_mfd_glow,
        center=(0.0, 0.0, 0.0),
        radii=(1.32, 1.40, 1.30),
        mat_port_accent=mat_crimson,
        aft_gunner_viewport=True,
        chin_sensor_style="guns",
        dorsal_comms_mast=True,
        name_prefix="FOSF",
    )

    # 2. Forward Twin Chin Laser Cannons + Center Mag-Pulse Launcher Blister
    bm_guns = bmesh.new()
    cannon_pts = []
    for sx in (-1.0, 1.0):
        tip = lib.add_laser_cannon(
            bm_guns,
            base_pos=(sx * 0.34, -1.14, -0.80),
            length=1.14,
            radius=0.048,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((tip.x, tip.y, tip.z))
    lib.append_cylinder(
        bm_guns,
        (0.0, -0.96, -0.92),
        (0.0, -1.32, -0.92),
        0.11,
        0.09,
        segs=24,
        bevel=0.015,
    )
    make_mesh_object_ex("FOSF_ChinCannons", bm_guns, mats=mat_gunmetal, parent=root, uv_scale=0.40, smooth_deg=36.0)

    # 3. Sculpted 3D Ventral Swivel Twin-Barrel Heavy Gunner Turret Dome
    ventral_turret_pt = build_ventral_sf_turret(
        root,
        mat_obsidian=mat_obsidian,
        mat_crimson=mat_crimson,
        mat_gunmetal=mat_gunmetal,
        mat_optic=mat_eng_glow,
    )

    # 4. Twin Crimson-Red Rear Ion Exhaust Ports (seated cleanly below rear gunner window)
    engine_pts = add_tie_aft_reactor_and_nozzles(
        root,
        mat_housing=mat_obsidian,
        mat_mech=mat_gunmetal,
        mat_glow=mat_eng_glow,
        nozzle_x=0.38,
        nozzle_y=1.44,
        nozzle_z=-0.16,
        nozzle_r=0.22,
        nozzle_len=0.54,
        add_sphere_collar=True,
        collar_y=1.20,
        collar_r=0.70,
        name_prefix="FOSF",
    )

    # 5. Obsidian Pylons + Port Crimson Special Forces Accents + White Wing Hubs
    build_tubular_tie_pylons(
        root,
        mat_pylon=mat_obsidian,
        mat_hub=mat_white_frame,
        mat_mech=mat_gunmetal,
        x_root=1.12,
        x_wing=3.24,
        y_center=0.0,
        z_center=0.0,
        mat_port_accent=mat_crimson,
        name_prefix="FOSF",
    )

    # 6. Tall Vertical First Order Hexagonal Solar Wings (~7.5m extent)
    build_hex_solar_wings(
        root,
        mat_frame=mat_white_frame,
        mat_solar=mat_solar,
        mat_mech=mat_gunmetal,
        x_wing=3.24,
        half_h=3.74,
        mid_half_y=3.12,
        top_half_y=1.72,
        name_prefix="FOSF",
    )

    out_glb = os.path.join(repo_root, "assets", "og", "fo_tie_sf.glb")
    meta_json = os.path.join(meta_dir, "fo_tie_sf.json")
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts,
        cannon_pts,
        rear_turret_pt=ventral_turret_pt,
        dorsal_turret_pt=ventral_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# 10. Ship 4: Episode IV Darth Vader's Sienar TIE/x1 Advanced Prototype
# ===========================================================================

def build_tie_advanced(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Advanced_x1_Root")

    # 2K PBR Materials (Imperial light-blue-grey Vader TIE/x1 palette)
    mat_hull = lib.make_pbr_hull_material(
        "TIEAdv_Hull",
        base_rgb=(0.56, 0.60, 0.66),
        metallic=0.24,
        roughness=0.46,
        weather=0.34,
        panel_scale=8,
        style="military",
        size=2048,
        seed=401,
    )
    mat_dark_armor = lib.make_pbr_hull_material(
        "TIEAdv_DarkArmor",
        base_rgb=(0.36, 0.40, 0.46),
        metallic=0.30,
        roughness=0.44,
        weather=0.38,
        panel_scale=10,
        style="military",
        size=2048,
        seed=402,
    )
    mat_solar = lib.make_pbr_hull_material(
        "TIEAdv_Solar",
        base_rgb=(0.070, 0.078, 0.095),
        metallic=0.22,
        roughness=0.40,
        weather=0.14,
        panel_scale=11,
        style="tie_solar",
        size=2048,
        seed=403,
    )
    mat_gunmetal = lib.make_pbr_hull_material(
        "TIEAdv_Gunmetal",
        base_rgb=(0.17, 0.19, 0.23),
        metallic=0.70,
        roughness=0.36,
        weather=0.34,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=404,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.06, 0.10), alpha=0.38)
    mat_eng_glow = lib.make_emissive_material("TIEAdv_EngineGlow", rgb=(0.45, 0.80, 1.0), strength=4.8)
    mat_mfd_glow = lib.make_emissive_material("TIEAdv_MFDGlow", rgb=(0.95, 0.35, 0.20), strength=2.4)

    # 1. 32-seg Spherical Cockpit Pod + Pilot Interior + Beveled 8-Spoke Viewport
    build_tie_cockpit_pod(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_dark_armor,
        mat_mech=mat_gunmetal,
        mat_glass=mat_glass,
        mat_mfd=mat_mfd_glow,
        center=(0.0, -0.35, 0.0),
        radii=(1.24, 1.24, 1.24),
        chin_sensor_style="guns",
        name_prefix="TIEAdv",
    )

    # 2. Elongated Aft Armored Hyperdrive & Shield Deck Tail Housing + Dorsal Cooling Vents
    aft_stations = [
        (0.10, 1.08, 0.76, -0.68),
        (0.95, 1.12, 0.74, -0.64),
        (2.20, 0.96, 0.62, -0.52),
        (3.06, 0.78, 0.48, -0.40),
        (3.30, 0.70, 0.42, -0.34),
    ]
    build_aft_reactor_deck(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_dark_armor,
        mat_mech=mat_gunmetal,
        stations=aft_stations,
        louver_count=10,
        louver_y_range=(1.05, 2.75),
        louver_z=0.68,
        dorsal_fin=False,
        name_prefix="TIEAdv",
    )

    # 3. Twin Recessed Rear Ion Nozzles in Stern Bay
    engine_pts = add_tie_aft_reactor_and_nozzles(
        root,
        mat_housing=mat_dark_armor,
        mat_mech=mat_gunmetal,
        mat_glow=mat_eng_glow,
        nozzle_x=0.42,
        nozzle_y=3.24,
        nozzle_z=0.04,
        nozzle_r=0.25,
        nozzle_len=0.60,
        add_sphere_collar=False,
        name_prefix="TIEAdv",
    )

    # 4. Two Heavy Fixed Chin Laser Cannons
    bm_guns = bmesh.new()
    cannon_pts = []
    for sx in (-1.0, 1.0):
        # Armored gun shroud collar under chin
        lib.append_beveled_box(
            bm_guns,
            (sx * 0.36, -1.28, -0.78),
            (0.24, 0.46, 0.22),
            bevel=0.03,
            segs=1,
        )
        tip = lib.add_laser_cannon(
            bm_guns,
            base_pos=(sx * 0.36, -1.36, -0.78),
            length=1.54,
            radius=0.060,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((tip.x, tip.y, tip.z))
    make_mesh_object_ex("TIEAdv_ChinCannons", bm_guns, mats=mat_gunmetal, parent=root, uv_scale=0.40, smooth_deg=36.0)

    # 5. Broad Armored Wing Pylons Spanning Wide (~9.2m wingspan)
    build_broad_tie_pylons(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_dark_armor,
        mat_mech=mat_gunmetal,
        x_root=1.04,
        x_wing=4.46,
        y_front_root=-0.42,
        y_aft_root=1.74,
        y_front_tip=-0.64,
        y_aft_tip=1.38,
        half_z_root=0.34,
        half_z_tip=0.26,
        name_prefix="TIEAdv",
    )

    # 6. Iconic Sharply Angled / Bent Upper & Lower Hexagonal Solar Wings (smooth_deg=26.0!)
    bm_wframe = bmesh.new()
    bm_wsolar = bmesh.new()

    x_mid = 4.50
    x_tip = 3.26
    z_fold = 0.52
    z_tip = 2.18

    for side in (-1.0, 1.0):
        # Center vertical band (split at z = 0 into 2 convex trapezoids)
        p_mf = Vector((side * x_mid, -3.04, 0.0))
        p_ma = Vector((side * x_mid, 2.92, 0.0))
        p_fu = Vector((side * x_mid, -2.74, z_fold))
        p_au = Vector((side * x_mid, 2.72, z_fold))
        p_fl = Vector((side * x_mid, -2.74, -z_fold))
        p_al = Vector((side * x_mid, 2.72, -z_fold))

        # Bent upper & lower hexagonal wing panels (angled inward 36.7 deg from vertical)
        p_tu_f = Vector((side * x_tip, -1.48, z_tip))
        p_tu_a = Vector((side * x_tip, 1.92, z_tip))
        p_tl_f = Vector((side * x_tip, -1.48, -z_tip))
        p_tl_a = Vector((side * x_tip, 1.92, -z_tip))

        # Upper-center vertical strip
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_mf, p_fu, p_au, p_ma],
            side_sign=side,
            frame_w=0.18,
            frame_half_t=0.078,
            solar_half_t=0.032,
            edge_flags=(True, False, True, False),
            ribs=[
                (Vector((side * x_mid, -0.82, 0.0)), Vector((side * x_mid, -0.78, z_fold))),
                (Vector((side * x_mid, 0.88, 0.0)), Vector((side * x_mid, 0.84, z_fold))),
            ],
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )
        # Lower-center vertical strip
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_mf, p_ma, p_al, p_fl],
            side_sign=side,
            frame_w=0.18,
            frame_half_t=0.078,
            solar_half_t=0.032,
            edge_flags=(False, True, False, True),
            ribs=[
                (Vector((side * x_mid, -0.82, 0.0)), Vector((side * x_mid, -0.78, -z_fold))),
                (Vector((side * x_mid, 0.88, 0.0)), Vector((side * x_mid, 0.84, -z_fold))),
            ],
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Horizontal center spine beam along z = 0
        append_chamfered_beam(
            bm_wframe,
            p_mf,
            p_ma,
            normal_dir=(side, 0.0, 0.0),
            width=0.19,
            half_thick=0.092,
            bevel_frac=0.30,
            extend=0.05,
        )

        # Upper bent hexagonal panel (3 radial beveled ribs + mid horizontal crossbar)
        u_ribs = [
            (Vector((side * x_mid, -0.85, z_fold)), p_tu_f.lerp(p_tu_a, 0.22)),
            (Vector((side * x_mid, 0.12, z_fold)), p_tu_f.lerp(p_tu_a, 0.50)),
            (Vector((side * x_mid, 1.05, z_fold)), p_tu_f.lerp(p_tu_a, 0.78)),
            (p_fu.lerp(p_tu_f, 0.52), p_au.lerp(p_tu_a, 0.52)),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fu, p_tu_f, p_tu_a, p_au],
            side_sign=side,
            frame_w=0.19,
            frame_half_t=0.080,
            solar_half_t=0.032,
            edge_flags=(True, True, True, False),
            ribs=u_ribs,
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Lower bent hexagonal panel (mirror of upper)
        l_ribs = [
            (Vector((side * x_mid, -0.85, -z_fold)), p_tl_f.lerp(p_tl_a, 0.22)),
            (Vector((side * x_mid, 0.12, -z_fold)), p_tl_f.lerp(p_tl_a, 0.50)),
            (Vector((side * x_mid, 1.05, -z_fold)), p_tl_f.lerp(p_tl_a, 0.78)),
            (p_fl.lerp(p_tl_f, 0.52), p_al.lerp(p_tl_a, 0.52)),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fl, p_al, p_tl_a, p_tl_f],
            side_sign=side,
            frame_w=0.19,
            frame_half_t=0.080,
            solar_half_t=0.032,
            edge_flags=(False, True, True, True),
            ribs=l_ribs,
            rib_w=0.10,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Heavy beveled fold-crease hinge spars along z = +/-z_fold
        for (pa, pb, sz) in [(p_fu, p_au, 1.0), (p_fl, p_al, -1.0)]:
            n_bisect = Vector((side * 0.90, 0.0, sz * 0.42)).normalized()
            append_chamfered_beam(
                bm_wframe,
                pa,
                pb,
                normal_dir=n_bisect,
                width=0.23,
                half_thick=0.098,
                bevel_frac=0.32,
                extend=0.06,
            )

    make_mesh_object_ex("TIEAdv_WingFrames", bm_wframe, mats=mat_hull, parent=root, uv_scale=0.22, smooth_deg=26.0)
    make_mesh_object_ex("TIEAdv_SolarPanels", bm_wsolar, mats=mat_solar, parent=root, uv_scale=0.28, smooth_deg=20.0, keep_uv=True)

    out_glb = os.path.join(repo_root, "assets", "fotg", "tie_advanced.glb")
    meta_json = os.path.join(meta_dir, "tie_advanced.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=meta_json)


# ===========================================================================
# 11. Ship 5: Sienar TIE/ad Avenger Advanced Starfighter
# ===========================================================================

def build_tie_avenger(repo_root, meta_dir):
    lib.clear_scene()
    root = lib.make_empty("TIE_Avenger_Root")

    # 2K PBR Materials (Sleek Imperial dark-blue-grey + crisp gunmetal wing borders)
    mat_hull = lib.make_pbr_hull_material(
        "TIEAv_Hull",
        base_rgb=(0.44, 0.49, 0.56),
        metallic=0.28,
        roughness=0.42,
        weather=0.30,
        panel_scale=8,
        style="military",
        size=2048,
        seed=501,
    )
    mat_border_gunmetal = lib.make_pbr_hull_material(
        "TIEAv_BorderGunmetal",
        base_rgb=(0.22, 0.25, 0.30),
        metallic=0.58,
        roughness=0.38,
        weather=0.30,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=502,
    )
    mat_solar = lib.make_pbr_hull_material(
        "TIEAv_Solar",
        base_rgb=(0.062, 0.070, 0.088),
        metallic=0.22,
        roughness=0.38,
        weather=0.12,
        panel_scale=11,
        style="tie_solar",
        size=2048,
        seed=503,
    )
    mat_mech = lib.make_pbr_hull_material(
        "TIEAv_Mech",
        base_rgb=(0.15, 0.17, 0.21),
        metallic=0.72,
        roughness=0.34,
        weather=0.32,
        panel_scale=10,
        style="gunmetal",
        size=2048,
        seed=504,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.10), alpha=0.38)
    mat_eng_glow = lib.make_emissive_material("TIEAv_EngineGlow", rgb=(0.55, 0.85, 1.0), strength=5.0)
    mat_mfd_glow = lib.make_emissive_material("TIEAv_MFDGlow", rgb=(0.35, 0.82, 1.0), strength=2.6)

    # 1. Sleek Elongated Cockpit Pod + Pilot Interior + Beveled 8-Spoke Viewport
    build_tie_cockpit_pod(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_border_gunmetal,
        mat_mech=mat_mech,
        mat_glass=mat_glass,
        mat_mfd=mat_mfd_glow,
        center=(0.0, -0.35, 0.0),
        radii=(1.24, 1.38, 1.18),
        chin_sensor_style="sensor",
        name_prefix="TIEAv",
    )

    # 2. Extended Streamlined Aft Reactor Deck + Swept Dorsal Stabilizer Ridge
    aft_stations = [
        (0.18, 1.04, 0.72, -0.64),
        (1.22, 0.96, 0.66, -0.54),
        (2.58, 0.78, 0.52, -0.40),
        (3.66, 0.62, 0.38, -0.28),
        (3.92, 0.55, 0.32, -0.24),
    ]
    build_aft_reactor_deck(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_border_gunmetal,
        mat_mech=mat_mech,
        stations=aft_stations,
        louver_count=8,
        louver_y_range=(1.15, 3.25),
        louver_z=0.60,
        dorsal_fin=True,
        name_prefix="TIEAv",
    )

    # 3. Twin Recessed Pale-Blue Rear Ion Nozzles
    engine_pts = add_tie_aft_reactor_and_nozzles(
        root,
        mat_housing=mat_border_gunmetal,
        mat_mech=mat_mech,
        mat_glow=mat_eng_glow,
        nozzle_x=0.38,
        nozzle_y=3.86,
        nozzle_z=0.02,
        nozzle_r=0.23,
        nozzle_len=0.56,
        add_sphere_collar=False,
        name_prefix="TIEAv",
    )

    # 4. Swept Broad Low-Profile Wing Pylons
    build_broad_tie_pylons(
        root,
        mat_hull=mat_hull,
        mat_trim=mat_border_gunmetal,
        mat_mech=mat_mech,
        x_root=1.02,
        x_wing=3.68,
        y_front_root=-0.26,
        y_aft_root=1.74,
        y_front_tip=-0.16,
        y_aft_tip=1.46,
        half_z_root=0.30,
        half_z_tip=0.23,
        name_prefix="TIEAv",
    )

    # 5. Swept Forward-Notched Bent Dagger Solar Wings (Crisp Beveled Gunmetal Borders!)
    bm_wframe = bmesh.new()
    bm_wsolar = bmesh.new()
    bm_pods = bmesh.new()
    bm_weapons = bmesh.new()
    cannon_pts = []

    x_mid = 3.72
    x_tip = 2.30
    z_fold = 0.50
    z_tip = 2.28

    for side in (-1.0, 1.0):
        # Center vertical band with aggressive forward V-notch (2 convex quads split at z = 0)
        p_notch = Vector((side * x_mid, -0.60, 0.0))
        p_aft_c = Vector((side * x_mid, 3.55, 0.0))
        p_fu = Vector((side * x_mid, -2.32, z_fold))
        p_au = Vector((side * x_mid, 2.86, z_fold))
        p_fl = Vector((side * x_mid, -2.32, -z_fold))
        p_al = Vector((side * x_mid, 2.86, -z_fold))

        # Sleek swept dagger tips angled inward 38.6 deg from vertical
        p_tu_f = Vector((side * x_tip, -4.42, z_tip))
        p_tu_a = Vector((side * x_tip, 1.32, z_tip))
        p_tl_f = Vector((side * x_tip, -4.42, -z_tip))
        p_tl_a = Vector((side * x_tip, 1.32, -z_tip))

        # Upper-center vertical quad
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_notch, p_fu, p_au, p_aft_c],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(True, False, True, False),
            ribs=[(Vector((side * x_mid, 0.65, 0.0)), Vector((side * x_mid, 0.55, z_fold)))],
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )
        # Lower-center vertical quad
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_notch, p_aft_c, p_al, p_fl],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(False, True, False, True),
            ribs=[(Vector((side * x_mid, 0.65, 0.0)), Vector((side * x_mid, 0.55, -z_fold)))],
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Horizontal center spine beam
        append_chamfered_beam(
            bm_wframe,
            p_notch,
            p_aft_c,
            normal_dir=(side, 0.0, 0.0),
            width=0.18,
            half_thick=0.088,
            bevel_frac=0.30,
            extend=0.04,
        )

        # Upper swept dagger wing blade
        u_ribs = [
            (Vector((side * x_mid, 0.45, z_fold)), p_tu_f.lerp(p_tu_a, 0.44)),
            (p_fu.lerp(p_tu_f, 0.50), p_au.lerp(p_tu_a, 0.50)),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fu, p_tu_f, p_tu_a, p_au],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(True, True, True, False),
            ribs=u_ribs,
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Lower swept dagger wing blade
        l_ribs = [
            (Vector((side * x_mid, 0.45, -z_fold)), p_tl_f.lerp(p_tl_a, 0.44)),
            (p_fl.lerp(p_tl_f, 0.50), p_al.lerp(p_tl_a, 0.50)),
        ]
        add_tie_wing_quad(
            bm_wframe,
            bm_wsolar,
            corners=[p_fl, p_al, p_tl_a, p_tl_f],
            side_sign=side,
            frame_w=0.17,
            frame_half_t=0.076,
            solar_half_t=0.032,
            edge_flags=(False, True, True, True),
            ribs=l_ribs,
            rib_w=0.095,
            corner_gussets=True,
            uv_scale=0.28,
        )

        # Heavy beveled fold-crease hinge spars along z = +/-z_fold
        for (pa, pb, sz) in [(p_fu, p_au, 1.0), (p_fl, p_al, -1.0)]:
            n_bisect = Vector((side * 0.89, 0.0, sz * 0.45)).normalized()
            append_chamfered_beam(
                bm_wframe,
                pa,
                pb,
                normal_dir=n_bisect,
                width=0.22,
                half_thick=0.094,
                bevel_frac=0.32,
                extend=0.06,
            )

        # 4 Wingtip Heavy Laser Cannons mounted on all 4 forward dagger wingtips
        for sz in (1.0, -1.0):
            pod_pos = Vector((side * (x_tip + 0.04), -4.14, sz * (z_tip - 0.06)))
            lib.append_beveled_box(
                bm_pods,
                pod_pos,
                (0.24, 0.90, 0.24),
                bevel=0.04,
                segs=2,
            )
            tip = lib.add_laser_cannon(
                bm_weapons,
                base_pos=(pod_pos.x, -4.20, pod_pos.z),
                length=1.22,
                radius=0.054,
                dir_vec=(0.0, -1.0, 0.0),
            )
            cannon_pts.append((tip.x, tip.y, tip.z))

    make_mesh_object_ex("TIEAv_WingFrames", bm_wframe, mats=mat_border_gunmetal, parent=root, uv_scale=0.24, smooth_deg=26.0)
    make_mesh_object_ex("TIEAv_SolarPanels", bm_wsolar, mats=mat_solar, parent=root, uv_scale=0.28, smooth_deg=20.0, keep_uv=True)
    make_mesh_object_ex("TIEAv_CannonPods", bm_pods, mats=mat_hull, parent=root, uv_scale=0.30, smooth_deg=26.0)
    make_mesh_object_ex("TIEAv_WingCannons", bm_weapons, mats=mat_mech, parent=root, uv_scale=0.40, smooth_deg=36.0)

    # NOTE exact filename with hyphen: assets/fotg/tie-avenger.glb, meta JSON: tie_avenger.json
    out_glb = os.path.join(repo_root, "assets", "fotg", "tie-avenger.glb")
    meta_json = os.path.join(meta_dir, "tie_avenger.json")
    return lib.export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=meta_json)


# ===========================================================================
# 12. CLI Entrypoint
# ===========================================================================

BUILDERS = [
    ("tie_interceptor_royal", build_tie_interceptor_royal),
    ("fo_tie", build_fo_tie),
    ("fo_tie_sf", build_fo_tie_sf),
    ("tie_advanced", build_tie_advanced),
    ("tie_avenger", build_tie_avenger),
]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Rebuild Wave 2 Iconic Imperial & First Order TIEs (AAA 2K PBR).")
    p.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to godot-squadrons repository root.",
    )
    p.add_argument(
        "--meta-dir",
        default="tools/_rebuild_meta",
        help="Output directory for Godot metadata JSON files (relative to repo-root or absolute).",
    )
    p.add_argument(
        "--only",
        default="",
        help="Optional comma-separated subset of ship keys to build.",
    )
    return p.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    if os.path.isabs(args.meta_dir):
        meta_dir = args.meta_dir
    else:
        meta_dir = os.path.join(repo_root, args.meta_dir)
    os.makedirs(meta_dir, exist_ok=True)

    wanted = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None
    results = {}
    for key, fn in BUILDERS:
        if wanted is not None and key not in wanted:
            continue
        print(f"=== Building AAA TIE: {key} ===")
        meta = fn(repo_root, meta_dir)
        results[key] = meta

    print("\n=== Wave 2 Iconic TIEs (Batch B) Summary ===")
    for key, m in results.items():
        print(
            f"  {key:24s} tris={m['triangles']:6d}  max_d={m['raw_max_d']:5.2f}m  "
            f"size={m['glb_bytes'] // 1024:5d}KB  engines={len(m['engines3d'])}  "
            f"cannons={len(m['cannons'])}  glb={m['glb_path']}"
        )


if __name__ == "__main__":
    main()
