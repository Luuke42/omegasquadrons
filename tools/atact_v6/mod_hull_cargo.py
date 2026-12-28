import math
import bmesh
from mathutils import Vector, Matrix, Euler

from atact_v6_common import (
    PartCollector,
    MAT_ARMOR,
    MAT_CARGO,
    MAT_CRADLE,
    MAT_MECH,
    MAT_VISOR,
    MAT_ARMOR_DARK,
    MAT_CAVITY,
    MAT_FOOT,
    HIP_Z,
    LEG_SPECS,
    NECK_PIVOT_W,
)

# Omega Squadrons Rogue One AT-ACT v6 - Specialist Module 1
# ILM Hard-Surface Armored Superstructure, Massive Cylindrical Underbelly Turbine Core,
# Twin Circular Belly Drive Drums, Rear Oval Exhaust Housing, Modular Cargo Pod & Cradle.
# Strictly 7-bit ASCII. All vertices weighted to "atat_body".


# ---------------------------------------------------------------------------
# Internal Hard-Surface BMesh Helpers
# ---------------------------------------------------------------------------

def _mirror_frustum(pts, sx):
    if sx < 0.0:
        return [pts[1], pts[0], pts[3], pts[2], pts[5], pts[4], pts[7], pts[6]]
    return pts


def _stadium_pts_2d(rx, hz_straight, arc_segs=16):
    """Return strictly distinct CCW (x, z) points for a vertical stadium/oval contour."""
    pts = []
    # Top semicircle: angle 0 -> pi
    for i in range(arc_segs + 1):
        a = (i / float(arc_segs)) * math.pi
        pts.append((math.cos(a) * rx, hz_straight + math.sin(a) * rx))
    # Bottom semicircle: angle pi -> 2*pi
    for i in range(arc_segs + 1):
        a = math.pi + (i / float(arc_segs)) * math.pi
        if hz_straight < 1e-5 and (i == 0 or i == arc_segs):
            continue
        pts.append((math.cos(a) * rx, -hz_straight + math.sin(a) * rx))
    return pts


def _add_stadium_ring(
    pc: PartCollector,
    center,
    rx_out,
    hz_straight,
    wall_thick,
    depth,
    bone_name,
    mat_idx=MAT_ARMOR_DARK,
    rot_euler=None,
    arc_segs=16,
    bevel=0.030,
):
    """Hollow beveled stadium/oval shroud extruded along local Y."""
    out_2d = _stadium_pts_2d(rx_out, hz_straight, arc_segs)
    in_2d = _stadium_pts_2d(max(0.05, rx_out - wall_thick), hz_straight, arc_segs)
    n = len(out_2d)
    hy = depth * 0.5
    bm = bmesh.new()

    vo_b = [bm.verts.new((px, -hy, pz)) for px, pz in out_2d]
    vo_f = [bm.verts.new((px,  hy, pz)) for px, pz in out_2d]
    vi_b = [bm.verts.new((px, -hy, pz)) for px, pz in in_2d]
    vi_f = [bm.verts.new((px,  hy, pz)) for px, pz in in_2d]

    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vo_b[i], vo_b[j], vo_f[j], vo_f[i]))
        bm.faces.new((vi_f[i], vi_f[j], vi_b[j], vi_b[i]))
        bm.faces.new((vo_f[i], vo_f[j], vi_f[j], vi_f[i]))
        bm.faces.new((vi_b[i], vi_b[j], vo_b[j], vo_b[i]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0.002:
        rim_e = [e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-4]
        b = min(bevel, wall_thick * 0.28, depth * 0.28)
        if b > 0.002:
            bmesh.ops.bevel(bm, geom=rim_e, offset=b, segments=1, affect="EDGES", clamp_overlap=True)

    m = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    pc.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=42.0)


def _add_stadium_solid(
    pc: PartCollector,
    center,
    rx,
    hz_straight,
    depth,
    bone_name,
    mat_idx=MAT_CAVITY,
    rot_euler=None,
    arc_segs=16,
    bevel=0.025,
):
    """Solid capped beveled stadium/oval drum extruded along local Y."""
    pts_2d = _stadium_pts_2d(rx, hz_straight, arc_segs)
    n = len(pts_2d)
    hy = depth * 0.5
    bm = bmesh.new()

    v_b = [bm.verts.new((px, -hy, pz)) for px, pz in pts_2d]
    v_f = [bm.verts.new((px,  hy, pz)) for px, pz in pts_2d]

    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_b[i], v_b[j], v_f[j], v_f[i]))
    bm.faces.new(v_f)
    bm.faces.new(list(reversed(v_b)))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0.002:
        rim_e = [e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-4]
        b = min(bevel, rx * 0.25, depth * 0.25)
        if b > 0.002:
            bmesh.ops.bevel(bm, geom=rim_e, offset=b, segments=1, affect="EDGES", clamp_overlap=True)

    m = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    pc.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=42.0)


def _add_louver_bank(
    pc: PartCollector,
    center,
    size_xyz,
    slat_count,
    slat_axis,
    bone_name,
    frame_mat=MAT_ARMOR_DARK,
    slat_mat=MAT_ARMOR,
    rot_euler=None,
):
    """Recessed cooling louver bank with beveled surround, MAT_CAVITY well & angled slats."""
    sx, sy, sz = size_xyz
    m = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()

    def _to_world(local_pt):
        return m @ Vector(local_pt)

    # Outer beveled surround box + deep dark recessed well
    pc.add_box(center, (sx, sy, sz), bone_name, frame_mat, bevel=0.020, rot_euler=rot_euler)
    pc.add_box(
        _to_world((0.0, 0.0, sz * 0.24)),
        (sx * 0.84, sy * 0.84, sz * 0.64),
        bone_name,
        MAT_CAVITY,
        bevel=0.006,
        rot_euler=rot_euler,
    )

    if slat_axis == "Y":
        span = sy * 0.78
        step = span / max(1, slat_count)
        for i in range(slat_count):
            ly = -0.5 * span + (i + 0.5) * step
            pc.add_box(
                _to_world((0.0, ly, sz * 0.38)),
                (sx * 0.80, step * 0.42, sz * 0.44),
                bone_name,
                slat_mat,
                bevel=0.008,
                rot_euler=rot_euler,
            )
    else:
        span = sx * 0.78
        step = span / max(1, slat_count)
        for i in range(slat_count):
            lx = -0.5 * span + (i + 0.5) * step
            pc.add_box(
                _to_world((lx, 0.0, sz * 0.38)),
                (step * 0.42, sy * 0.80, sz * 0.44),
                bone_name,
                slat_mat,
                bevel=0.008,
                rot_euler=rot_euler,
            )


def _add_cutout_panel(
    pc: PartCollector,
    sx,
    y0,
    y1,
    z0,
    z1,
    x_bot,
    x_top,
    bone_name,
    mat_face,
    mat_hole,
    holes,
    uv_params,
    depth=0.40,
    holes_in_global_uv=False,
):
    """
    Manifold, degenerate-free outer sloped face panel with truly carved beveled cutouts
    (rect, circle/oval, or capsule) and deep MAT_CAVITY recessed interiors.
    Uses uv_mode='planar_yz' on outer face + lip bevels for exact 1:1 stencil/weathering alignment.
    """
    ylen = y1 - y0
    zlen = z1 - z0

    local_holes = []
    if holes_in_global_uv:
        gy0, gy1 = uv_params["y0"], uv_params["y1"]
        gz0, gz1 = uv_params["z0"], uv_params["z1"]
        gylen = gy1 - gy0
        gzlen = gz1 - gz0
        for u0_g, u1_g, v0_g, v1_g, shape in holes:
            lu0 = ((gy0 + u0_g * gylen) - y0) / ylen
            lu1 = ((gy0 + u1_g * gylen) - y0) / ylen
            lv0 = ((gz0 + v0_g * gzlen) - z0) / zlen
            lv1 = ((gz0 + v1_g * gzlen) - z0) / zlen
            local_holes.append((lu0, lu1, lv0, lv1, shape))
    else:
        local_holes = list(holes)

    us = sorted({0.0, 1.0} | {u for h in local_holes for u in (h[0], h[1])})
    vs = sorted({0.0, 1.0} | {v for h in local_holes for v in (h[2], h[3])})
    nu, nv = len(us), len(vs)

    def _pt(u, v, x_in=0.0):
        y = y0 + u * ylen
        z = z0 + v * zlen
        x = (x_bot * (1.0 - v) + x_top * v - x_in) * sx
        return Vector((x, y, z))

    bm_face = bmesh.new()
    grid_v = [[bm_face.verts.new(_pt(us[iu], vs[iv], 0.0)) for iu in range(nu)] for iv in range(nv)]
    bm_hole = bmesh.new()

    def _find_hole(iu, iv):
        uc = 0.5 * (us[iu] + us[iu + 1])
        vc = 0.5 * (vs[iv] + vs[iv + 1])
        for h in local_holes:
            if h[0] < uc < h[1] and h[2] < vc < h[3]:
                return h
        return None

    def _emit_face(bm_t, verts):
        if sx > 0.0:
            bm_t.faces.new(verts)
        else:
            bm_t.faces.new(list(reversed(verts)))

    def _emit_rect_side(edge_vs, bv_start, bv_end):
        m = len(edge_vs) - 1
        for k in range(m - 1):
            _emit_face(bm_face, (edge_vs[k], edge_vs[k + 1], bv_start))
        _emit_face(bm_face, (edge_vs[m - 1], edge_vs[m], bv_end, bv_start))

    done_holes = set()
    for iv in range(nv - 1):
        for iu in range(nu - 1):
            h = _find_hole(iu, iv)
            if h is None:
                _emit_face(
                    bm_face,
                    (grid_v[iv][iu], grid_v[iv][iu + 1], grid_v[iv + 1][iu + 1], grid_v[iv + 1][iu]),
                )
                continue
            if h in done_holes:
                continue
            done_holes.add(h)

            u0, u1, v0, v1, shape = h
            iu0, iu1 = us.index(u0), us.index(u1)
            iv0, iv1 = vs.index(v0), vs.index(v1)
            c0 = grid_v[iv0][iu0]
            c1 = grid_v[iv0][iu1]
            c2 = grid_v[iv1][iu1]
            c3 = grid_v[iv1][iu0]
            bot_edge = [grid_v[iv0][k] for k in range(iu0, iu1 + 1)]
            rgt_edge = [grid_v[k][iu1] for k in range(iv0, iv1 + 1)]
            top_edge = [grid_v[iv1][k] for k in range(iu1, iu0 - 1, -1)]
            lft_edge = [grid_v[k][iu0] for k in range(iv1, iv0 - 1, -1)]

            if shape == "rect":
                cu, cv = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                du_c = (u1 - u0) * 0.43
                dv_c = (v1 - v0) * 0.44
                b_pts = [
                    _pt(cu - du_c, cv - dv_c, 0.055),
                    _pt(cu + du_c, cv - dv_c, 0.055),
                    _pt(cu + du_c, cv + dv_c, 0.055),
                    _pt(cu - du_c, cv + dv_c, 0.055),
                ]
                bv = [bm_face.verts.new(p) for p in b_pts]
                _emit_rect_side(bot_edge, bv[0], bv[1])
                _emit_rect_side(rgt_edge, bv[1], bv[2])
                _emit_rect_side(top_edge, bv[2], bv[3])
                _emit_rect_side(lft_edge, bv[3], bv[0])

                q_pts = [
                    _pt(cu - du_c, cv - dv_c, depth),
                    _pt(cu + du_c, cv - dv_c, depth),
                    _pt(cu + du_c, cv + dv_c, depth),
                    _pt(cu - du_c, cv + dv_c, depth),
                ]
                hv = [bm_hole.verts.new(p) for p in (b_pts + q_pts)]
                _emit_face(bm_hole, (hv[4], hv[5], hv[6], hv[7]))
                for k in range(4):
                    kn = (k + 1) % 4
                    _emit_face(bm_hole, (hv[k], hv[kn], hv[4 + kn], hv[4 + k]))
            else:
                # 24 strictly distinct CCW points: idx 0=left, 6=bottom, 12=right, 18=top
                uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                hy_m = 0.5 * (u1 - u0) * ylen
                hz_m = 0.5 * (v1 - v0) * zlen

                pts_2d = []
                pts_2d_b = []
                if shape == "capsule":
                    rad_m = min(hy_m, hz_m) * 0.74
                    shz = max(0.04, hz_m * 0.85 - rad_m)
                    rad_b = rad_m * 0.80
                    shz_b = shz * 0.96
                    # idx 0: left-mid
                    pts_2d.append((-rad_m, 0.0))
                    pts_2d_b.append((-rad_b, 0.0))
                    # idx 1..11: bottom semicircle (-pi .. 0)
                    for j in range(11):
                        ang = -math.pi + (j / 10.0) * math.pi
                        ca, sa = math.cos(ang), math.sin(ang)
                        pts_2d.append((ca * rad_m, sa * rad_m - shz))
                        pts_2d_b.append((ca * rad_b, sa * rad_b - shz_b))
                    # idx 12: right-mid
                    pts_2d.append((rad_m, 0.0))
                    pts_2d_b.append((rad_b, 0.0))
                    # idx 13..23: top semicircle (0 .. +pi)
                    for j in range(11):
                        ang = (j / 10.0) * math.pi
                        ca, sa = math.cos(ang), math.sin(ang)
                        pts_2d.append((ca * rad_m, sa * rad_m + shz))
                        pts_2d_b.append((ca * rad_b, sa * rad_b + shz_b))
                else:
                    # Smooth 24-segment circle or oval
                    rx_m = hy_m * 0.74
                    rz_m = hz_m * 0.74
                    if shape == "circle":
                        rm = min(rx_m, rz_m)
                        rx_m, rz_m = rm, rm
                    for j in range(24):
                        ang = -math.pi + (j / 24.0) * math.tau
                        ca, sa = math.cos(ang), math.sin(ang)
                        pts_2d.append((ca * rx_m, sa * rz_m))
                        pts_2d_b.append((ca * rx_m * 0.80, sa * rz_m * 0.80))

                n_seg = len(pts_2d)  # 24
                inner_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d]
                bevel_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d_b]

                iverts = [bm_face.verts.new(_pt(pu, pv, 0.0)) for pu, pv in inner_uv]
                bverts = [bm_face.verts.new(_pt(pu, pv, 0.058)) for pu, pv in bevel_uv]

                corner_ranges = [
                    (c0, [0, 1, 2, 3, 4, 5, 6]),
                    (c1, [6, 7, 8, 9, 10, 11, 12]),
                    (c2, [12, 13, 14, 15, 16, 17, 18]),
                    (c3, [18, 19, 20, 21, 22, 23, 0]),
                ]
                for cv_node, idxs in corner_ranges:
                    for j in range(len(idxs) - 1):
                        _emit_face(bm_face, (cv_node, iverts[idxs[j + 1]], iverts[idxs[j]]))

                for k in range(len(bot_edge) - 1):
                    _emit_face(bm_face, (bot_edge[k], bot_edge[k + 1], iverts[6]))
                for k in range(len(rgt_edge) - 1):
                    _emit_face(bm_face, (rgt_edge[k], rgt_edge[k + 1], iverts[12]))
                for k in range(len(top_edge) - 1):
                    _emit_face(bm_face, (top_edge[k], top_edge[k + 1], iverts[18]))
                for k in range(len(lft_edge) - 1):
                    _emit_face(bm_face, (lft_edge[k], lft_edge[k + 1], iverts[0]))

                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    _emit_face(bm_face, (iverts[k], iverts[kn], bverts[kn], bverts[k]))

                hf_v = [bm_hole.verts.new(_pt(pu, pv, 0.055)) for pu, pv in bevel_uv]
                hb_v = [bm_hole.verts.new(_pt(pu, pv, depth)) for pu, pv in bevel_uv]
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    _emit_face(bm_hole, (hf_v[k], hf_v[kn], hb_v[kn], hb_v[k]))
                _emit_face(bm_hole, hb_v)

    unused = [v for v in bm_face.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm_face, geom=unused, context="VERTS")

    pc.add_bm(bm_face, bone_name, mat_face, uv_mode="planar_yz", uv_params=uv_params, smooth_angle_deg=36.0)
    if len(bm_hole.faces) > 0:
        pc.add_bm(bm_hole, bone_name, mat_hole, uv_mode="box", smooth_angle_deg=40.0)
    else:
        bm_hole.free()


# ---------------------------------------------------------------------------
# 1. ILM Armored Superstructure, Dorsal Spine & Cylindrical Underbelly Turbine Core
# ---------------------------------------------------------------------------

def build_upper_hull_and_underbelly(pc: PartCollector):
    bn = "atat_body"

    # Canonical Rogue One AT-ACT armored hull vertical tiers:
    z_sill = 29.85
    z_shld = 37.15
    z_roof = 39.85
    hull_h = z_shld - z_sill  # 7.30
    flank_ang = math.atan2(4.95 - 3.85, hull_h)

    def _y_front(z):
        t = (z - z_sill) / hull_h
        return -9.65 + 2.10 * t

    def _x_flank_f(z):
        t = (z - z_sill) / hull_h
        return 4.82 + (3.68 - 4.82) * t

    def _x_flank_r(z):
        t = (z - z_sill) / hull_h
        return 4.95 + (3.85 - 4.95) * t

    def _x_front_hull(y, z):
        yf = _y_front(z)
        u = max(0.0, min(1.0, (y - yf) / (-2.95 - yf)))
        return _x_flank_f(z) * (1.0 - u) + _x_flank_r(z) * u

    def _y_rear(z):
        t = (z - z_sill) / hull_h
        return 16.65 - 2.30 * t

    def _x_rear_hull(y, z):
        t = (z - z_sill) / hull_h
        x0 = 4.95 + (3.85 - 4.95) * t
        x1 = 4.46 + (3.24 - 4.46) * t
        yr = _y_rear(z)
        u = max(0.0, min(1.0, (y - 10.15) / max(1e-4, yr - 10.15)))
        return x0 * (1.0 - u) + x1 * u

    # =========================================================================
    # A1. FRONT ARMORED SUPERSTRUCTURE WITH TRUE 3D RECESSED NECK SOCKET POCKET
    # =========================================================================
    z_pk0 = 30.78
    z_pk1 = 36.22
    pk_depth = 1.68

    def _x_pk(z):
        t = (z - z_sill) / hull_h
        return 2.66 + (2.34 - 2.66) * t

    # Continuous left & right armored front cheek walls (zero outer seam line!)
    for sx in (-1.0, 1.0):
        pts_cheek = [
            (sx * _x_pk(z_sill), _y_front(z_sill), z_sill),
            (sx * _x_flank_f(z_sill), _y_front(z_sill), z_sill),
            (sx * _x_flank_r(z_sill), -2.95, z_sill),
            (sx * _x_pk(z_sill), -2.95, z_sill),
            (sx * _x_pk(z_shld), _y_front(z_shld), z_shld),
            (sx * _x_flank_f(z_shld), _y_front(z_shld), z_shld),
            (sx * _x_flank_r(z_shld), -2.95, z_shld),
            (sx * _x_pk(z_shld), -2.95, z_shld),
        ]
        pc.add_frustum_8(_mirror_frustum(pts_cheek, sx), bn, MAT_ARMOR, bevel=0.065, bevel_segs=2)

    # Solid central bulkhead behind the deep recessed neck pocket
    y_bk_lo = _y_front(z_sill) + pk_depth  # -7.97
    y_bk_hi = _y_front(z_shld) + pk_depth  # -5.87
    pts_fcore = [
        (-(_x_pk(z_sill) + 0.08), y_bk_lo, z_sill), ( (_x_pk(z_sill) + 0.08), y_bk_lo, z_sill),
        ( (_x_pk(z_sill) + 0.08), -2.95,   z_sill), (-(_x_pk(z_sill) + 0.08), -2.95,   z_sill),
        (-(_x_pk(z_shld) + 0.08), y_bk_hi, z_shld), ( (_x_pk(z_shld) + 0.08), y_bk_hi, z_shld),
        ( (_x_pk(z_shld) + 0.08), -2.95,   z_shld), (-(_x_pk(z_shld) + 0.08), -2.95,   z_shld),
    ]
    pc.add_frustum_8(pts_fcore, bn, MAT_ARMOR, bevel=0.05)

    # Lower armored chin threshold bridge under pocket
    pts_chin_br = [
        (-(_x_pk(z_sill) + 0.08), _y_front(z_sill), z_sill), ( (_x_pk(z_sill) + 0.08), _y_front(z_sill), z_sill),
        ( (_x_pk(z_sill) + 0.08), y_bk_lo + 0.14,   z_sill), (-(_x_pk(z_sill) + 0.08), y_bk_lo + 0.14,   z_sill),
        (-(_x_pk(z_pk0)  + 0.08), _y_front(z_pk0),  z_pk0),  ( (_x_pk(z_pk0)  + 0.08), _y_front(z_pk0),  z_pk0),
        ( (_x_pk(z_pk0)  + 0.08), _y_front(z_pk0) + pk_depth + 0.14, z_pk0),
        (-(_x_pk(z_pk0)  + 0.08), _y_front(z_pk0) + pk_depth + 0.14, z_pk0),
    ]
    pc.add_frustum_8(pts_chin_br, bn, MAT_ARMOR, bevel=0.05)

    # Upper armored brow bridge over pocket
    pts_brow_br = [
        (-(_x_pk(z_pk1)  + 0.08), _y_front(z_pk1),  z_pk1),  ( (_x_pk(z_pk1)  + 0.08), _y_front(z_pk1),  z_pk1),
        ( (_x_pk(z_pk1)  + 0.08), _y_front(z_pk1) + pk_depth + 0.14, z_pk1),
        (-(_x_pk(z_pk1)  + 0.08), _y_front(z_pk1) + pk_depth + 0.14, z_pk1),
        (-(_x_pk(z_shld) + 0.08), _y_front(z_shld), z_shld), ( (_x_pk(z_shld) + 0.08), _y_front(z_shld), z_shld),
        ( (_x_pk(z_shld) + 0.08), y_bk_hi + 0.14,   z_shld), (-(_x_pk(z_shld) + 0.08), y_bk_hi + 0.14,   z_shld),
    ]
    pc.add_frustum_8(pts_brow_br, bn, MAT_ARMOR, bevel=0.055)

    # Beveled dark armored collar frame outlining the raked front neck pocket (33817.webp)
    front_rake = math.atan2(2.10, hull_h)  # ~0.280 rad
    for sx in (-1.0, 1.0):
        pts_pframe = [
            (sx * (_x_pk(z_pk0) - 0.14), _y_front(z_pk0) - 0.12, z_pk0 - 0.12),
            (sx * (_x_pk(z_pk0) + 0.30), _y_front(z_pk0) - 0.12, z_pk0 - 0.12),
            (sx * (_x_pk(z_pk0) + 0.30), _y_front(z_pk0) + 0.42, z_pk0 - 0.12),
            (sx * (_x_pk(z_pk0) - 0.14), _y_front(z_pk0) + 0.42, z_pk0 - 0.12),
            (sx * (_x_pk(z_pk1) - 0.14), _y_front(z_pk1) - 0.12, z_pk1 + 0.12),
            (sx * (_x_pk(z_pk1) + 0.30), _y_front(z_pk1) - 0.12, z_pk1 + 0.12),
            (sx * (_x_pk(z_pk1) + 0.30), _y_front(z_pk1) + 0.42, z_pk1 + 0.12),
            (sx * (_x_pk(z_pk1) - 0.14), _y_front(z_pk1) + 0.42, z_pk1 + 0.12),
        ]
        pc.add_frustum_8(_mirror_frustum(pts_pframe, sx), bn, MAT_ARMOR_DARK, bevel=0.032)

    # Top & bottom horizontal collar lintel trim bars
    pc.add_box(
        (0.0, _y_front(z_pk1) + 0.10, z_pk1 + 0.08),
        (_x_pk(z_pk1) * 2.0 + 0.42, 0.50, 0.28),
        bn, MAT_ARMOR_DARK, bevel=0.030, rot_euler=(-front_rake, 0.0, 0.0),
    )
    pc.add_box(
        (0.0, _y_front(z_pk0) + 0.10, z_pk0 - 0.06),
        (_x_pk(z_pk0) * 2.0 + 0.42, 0.50, 0.24),
        bn, MAT_ARMOR_DARK, bevel=0.028, rot_euler=(-front_rake, 0.0, 0.0),
    )

    # Shadowed deep pocket back bulkhead liner & raked interior mechanical wall greebles (33817.webp)
    pts_pk_cav = [
        (-2.62, _y_front(z_pk0) + pk_depth - 0.18, z_pk0), ( 2.62, _y_front(z_pk0) + pk_depth - 0.18, z_pk0),
        ( 2.62, _y_front(z_pk0) + pk_depth + 0.12, z_pk0), (-2.62, _y_front(z_pk0) + pk_depth + 0.12, z_pk0),
        (-2.32, _y_front(z_pk1) + pk_depth - 0.18, z_pk1), ( 2.32, _y_front(z_pk1) + pk_depth - 0.18, z_pk1),
        ( 2.32, _y_front(z_pk1) + pk_depth + 0.12, z_pk1), (-2.32, _y_front(z_pk1) + pk_depth + 0.12, z_pk1),
    ]
    pc.add_frustum_8(pts_pk_cav, bn, MAT_CAVITY, bevel=0.0)

    # Central upper actuator rib & twin flanking recessed dark conduit panels above gimbal collar
    pc.add_box((0.0, -7.08, 35.68), (0.34, 0.42, 1.05), bn, MAT_ARMOR_DARK, bevel=0.020, rot_euler=(-front_rake, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        # Raked inner sidewall backing plate conforming strictly inside pocket opening
        pts_inwall = [
            (sx * (_x_pk(z_pk0) - 0.10), _y_front(z_pk0) + 0.36, z_pk0 + 0.06),
            (sx * (_x_pk(z_pk0) + 0.04), _y_front(z_pk0) + 0.36, z_pk0 + 0.06),
            (sx * (_x_pk(z_pk0) + 0.04), _y_front(z_pk0) + pk_depth - 0.12, z_pk0 + 0.06),
            (sx * (_x_pk(z_pk0) - 0.10), _y_front(z_pk0) + pk_depth - 0.12, z_pk0 + 0.06),
            (sx * (_x_pk(z_pk1) - 0.10), _y_front(z_pk1) + 0.36, z_pk1 - 0.06),
            (sx * (_x_pk(z_pk1) + 0.04), _y_front(z_pk1) + 0.36, z_pk1 - 0.06),
            (sx * (_x_pk(z_pk1) + 0.04), _y_front(z_pk1) + pk_depth - 0.12, z_pk1 - 0.06),
            (sx * (_x_pk(z_pk1) - 0.10), _y_front(z_pk1) + pk_depth - 0.12, z_pk1 - 0.06),
        ]
        pc.add_frustum_8(_mirror_frustum(pts_inwall, sx), bn, MAT_MECH, bevel=0.014)
        for ri in range(6):
            rz = 31.30 + ri * 0.82
            ry_wall = _y_front(rz) + 0.90
            rx_wall = _x_pk(rz) - 0.16
            pc.add_box((sx * rx_wall, ry_wall, rz), (0.18, 0.86, 0.14), bn, MAT_ARMOR_DARK, bevel=0.014)
        pc.add_pipe_between(
            (sx * (_x_pk(31.05) - 0.20), _y_front(31.05) + 0.68, 31.05),
            (sx * (_x_pk(35.85) - 0.20), _y_front(35.85) + 0.68, 35.85),
            0.095, 0.095, bn, MAT_MECH, segs=24,
        )
        pc.add_pipe_between(
            (sx * (_x_pk(31.05) - 0.24), _y_front(31.05) + 1.12, 31.05),
            (sx * (_x_pk(35.85) - 0.24), _y_front(35.85) + 1.12, 35.85),
            0.075, 0.075, bn, MAT_ARMOR_DARK, segs=24,
        )
        pc.add_box((sx * 1.24, -7.12, 35.62), (1.32, 0.24, 0.96), bn, MAT_MECH, bevel=0.020, rot_euler=(-front_rake, 0.0, 0.0))

    # Heavy multi-stepped circular neck gimbal collar aligned coaxially to NECK_PIVOT_W.z = 33.05!
    neck_cz = NECK_PIVOT_W.z  # 33.05 (exact match for Agent 2's pleated accordion neck!)
    pc.add_ring((0.0, -8.35, neck_cz), 2.38, 2.02, 0.94, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.036)
    pc.add_ring((0.0, -8.64, neck_cz), 2.16, 1.98, 0.36, "Y", bn, MAT_MECH, segs=36, bevel=0.022)
    pc.add_cyl((0.0, -7.85, neck_cz), 2.00, 1.96, 1.60, "Y", bn, MAT_CAVITY, segs=36, bevel=0.0)

    # Front Stepped Armored Roof Cap (Y = -7.55 .. -2.95, Z = 37.15 .. 39.72)
    pts_froof = [
        (-3.68, -7.55, z_shld - 0.04), ( 3.68, -7.55, z_shld - 0.04),
        ( 3.85, -2.95, z_shld - 0.04), (-3.85, -2.95, z_shld - 0.04),
        (-2.24, -5.92, z_roof - 0.15), ( 2.24, -5.92, z_roof - 0.15),
        ( 2.46, -2.95, z_roof - 0.08), (-2.46, -2.95, z_roof - 0.08),
    ]
    pc.add_frustum_8(pts_froof, bn, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    # Twin prominent front-brow horizontal cooling louver banks (top edge of 33817.webp!)
    froof_pitch = math.atan2(0.07, 2.97)
    for sx in (-1.0, 1.0):
        _add_louver_bank(
            pc, (sx * 1.04, -5.58, z_roof - 0.11), (1.42, 0.52, 0.16),
            slat_count=5, slat_axis="X", bone_name=bn,
            frame_mat=MAT_ARMOR_DARK, slat_mat=MAT_ARMOR, rot_euler=(froof_pitch, 0.0, 0.0),
        )
        # Secondary mid-front dorsal armor hatch & recessed vent pocket
        pc.add_box((sx * 1.05, -4.10, z_roof - 0.05), (1.36, 1.72, 0.14), bn, MAT_ARMOR, bevel=0.025)
        _add_louver_bank(
            pc, (sx * 1.05, -4.10, z_roof + 0.03), (0.98, 1.18, 0.10),
            slat_count=4, slat_axis="Y", bone_name=bn,
            frame_mat=MAT_ARMOR_DARK, slat_mat=MAT_ARMOR_DARK,
        )

    # Front Flank Hard-Surface Greebles (33813.webp & 33817.webp)
    for sx in (-1.0, 1.0):
        # Raised trapezoidal accent armor patch on sloped front flank (MAT_ARMOR_DARK)
        z_a0, z_a1 = 32.15, 35.60
        x_a0_f = _x_front_hull(-7.42, z_a0)
        x_a0_r = _x_front_hull(-5.12, z_a0)
        x_a1_f = _x_front_hull(-6.68, z_a1)
        x_a1_r = _x_front_hull(-4.98, z_a1)
        pts_ap = [
            (sx * (x_a0_f - 0.16), -7.42, z_a0), (sx * (x_a0_f + 0.13), -7.42, z_a0),
            (sx * (x_a0_r + 0.13), -5.12, z_a0), (sx * (x_a0_r - 0.16), -5.12, z_a0),
            (sx * (x_a1_f - 0.16), -6.68, z_a1), (sx * (x_a1_f + 0.13), -6.68, z_a1),
            (sx * (x_a1_r + 0.13), -4.98, z_a1), (sx * (x_a1_r - 0.16), -4.98, z_a1),
        ]
        pc.add_frustum_8(_mirror_frustum(pts_ap, sx), bn, MAT_ARMOR_DARK, bevel=0.032)

        # Recessed rectangular inspection hatch on forward cheek
        xh_f = _x_front_hull(-7.85, 33.45)
        pc.add_box((sx * (xh_f + 0.02), -7.85, 33.45), (0.12, 0.88, 1.18), bn, MAT_CAVITY, bevel=0.0,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_box((sx * (xh_f + 0.05), -7.85, 33.45), (0.10, 0.76, 1.04), bn, MAT_ARMOR, bevel=0.018,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))

        # Twin upper shoulder narrow dark vent slits (visible in 33813.webp!)
        for vy in (-6.65, -6.36):
            xv = _x_front_hull(vy, 36.25)
            pc.add_box((sx * (xv + 0.02), vy, 36.25), (0.10, 0.09, 0.44), bn, MAT_CAVITY, bevel=0.0,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))

        # Lower armored skirt sill trim beam
        pc.add_box((sx * 4.94, -6.30, z_sill + 0.14), (0.28, 6.72, 0.28), bn, MAT_ARMOR, bevel=0.028)
        pc.add_box((sx * 4.86, -6.30, z_sill - 0.04), (0.22, 6.56, 0.12), bn, MAT_ARMOR_DARK, bevel=0.016)

        # Twin vertical dark vent slot clusters along lower front skirt sill
        for vy in (-8.68, -8.40, -8.12):
            xv = _x_front_hull(vy, 30.62)
            pc.add_box((sx * (xv + 0.02), vy, 30.62), (0.12, 0.11, 0.64), bn, MAT_CAVITY, bevel=0.0,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        for vy in (-5.05, -4.77):
            xv = _x_front_hull(vy, 30.58)
            pc.add_box((sx * (xv + 0.02), vy, 30.58), (0.12, 0.11, 0.56), bn, MAT_CAVITY, bevel=0.0,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))

        # Armored tow-shackle & hydraulic service housing directly forward of cargo bay
        xs_t = _x_front_hull(-3.95, 30.92)
        pc.add_box((sx * (xs_t + 0.06), -3.95, 30.92), (0.24, 0.62, 0.96), bn, MAT_ARMOR_DARK, bevel=0.025,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_cyl((sx * (xs_t + 0.20), -3.82, 31.08), 0.21, 0.18, 0.20, "X", bn, MAT_ARMOR, segs=24, bevel=0.020)
        xs_tow = _x_front_hull(-8.98, 30.22)
        pc.add_ring((sx * (xs_tow + 0.14), -8.98, 30.22), 0.22, 0.11, 0.16, "Y", bn, MAT_MECH, segs=24, bevel=0.012)

    # =========================================================================
    # A2. CENTRAL CARGO BAY SHADOW CORE & MULTI-TIERED DORSAL ROOF SPINE
    # =========================================================================
    # Recessed dark cargo-bay perimeter shadow trough & structural inner bay box
    pts_core = [
        (-3.68, -3.05, 29.78), ( 3.68, -3.05, 29.78),
        ( 3.68, 10.18, 29.78), (-3.68, 10.18, 29.78),
        (-3.38, -3.05, z_shld + 0.04), ( 3.38, -3.05, z_shld + 0.04),
        ( 3.38, 10.18, z_shld + 0.04), (-3.38, 10.18, z_shld + 0.04),
    ]
    pc.add_frustum_8(pts_core, bn, MAT_CAVITY, bevel=0.04)

    # Front & rear recessed armored bulkhead jamb pillars flanking the cargo pod
    for y_jamb in (-3.04, 10.14):
        for sx in (-1.0, 1.0):
            pts_j = [
                (sx * 3.55, y_jamb - 0.12, 29.95), (sx * 4.86, y_jamb - 0.12, 29.95),
                (sx * 4.86, y_jamb + 0.12, 29.95), (sx * 3.55, y_jamb + 0.12, 29.95),
                (sx * 3.25, y_jamb - 0.12, z_shld), (sx * 3.84, y_jamb - 0.12, z_shld),
                (sx * 3.84, y_jamb + 0.12, z_shld), (sx * 3.25, y_jamb + 0.12, z_shld),
            ]
            pc.add_frustum_8(_mirror_frustum(pts_j, sx), bn, MAT_ARMOR_DARK, bevel=0.022)

    # Raised stepped overhanging central dorsal roof spine (Z = 37.15 .. 39.85, Y = -3.04 .. +10.20)
    pts_spine = [
        (-4.10, -3.04, z_shld), ( 4.10, -3.04, z_shld),
        ( 4.10, 10.20, z_shld), (-4.10, 10.20, z_shld),
        (-2.50, -3.04, z_roof), ( 2.50, -3.04, z_roof),
        ( 2.50, 10.20, z_roof), (-2.50, 10.20, z_roof),
    ]
    pc.add_frustum_8(pts_spine, bn, MAT_ARMOR, bevel=0.060, bevel_segs=2)

    # Deep recessed shadow eave directly under overhanging spine above cargo door
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 3.82, 3.58, z_shld - 0.18), (0.64, 13.18, 0.34), bn, MAT_CAVITY, bevel=0.012)
        for cy_lock in (-1.65, 0.95, 3.58, 6.20, 8.80):
            pc.add_box((sx * 3.98, cy_lock, z_shld - 0.04), (0.28, 0.56, 0.24), bn, MAT_ARMOR_DARK, bevel=0.018)

    # Transverse armored roof ribs, dark panel seams & sloped flank vent slots (33813.webp)
    ang_sp = math.atan2(4.10 - 2.50, z_roof - z_shld)
    z_sp_mid = 0.5 * (z_shld + z_roof)
    x_sp_mid = 0.5 * (4.10 + 2.50)
    for sx in (-1.0, 1.0):
        for ry in (-1.55, 1.00, 3.58, 6.16, 8.72):
            # Transverse armored rib strake
            pc.add_box(
                (sx * (x_sp_mid + 0.04), ry, z_sp_mid),
                (0.11, 0.18, 2.95),
                bn, MAT_ARMOR_DARK, bevel=0.018, rot_euler=(0.0, -sx * ang_sp, 0.0),
            )
            # Crisp dark seam groove adjacent to each transverse rib
            pc.add_box(
                (sx * (x_sp_mid + 0.01), ry + 0.14, z_sp_mid),
                (0.08, 0.05, 2.86),
                bn, MAT_CAVITY, bevel=0.004, rot_euler=(0.0, -sx * ang_sp, 0.0),
            )
        # Lower eave twin dark vent slot pockets along sloped spine flank
        for vy_pair in (-2.25, 0.30, 2.88, 5.46, 8.02, 9.48):
            pc.add_box(
                (sx * 3.74, vy_pair, z_shld + 0.52),
                (0.14, 0.24, 0.54),
                bn, MAT_CAVITY, bevel=0.008, rot_euler=(0.0, -sx * ang_sp, 0.0),
            )
        # Upper flank narrow recessed louvers near spine crown
        for ny in (-2.10, -1.82, 2.15, 2.43, 6.15, 6.43, 9.15, 9.43):
            pc.add_box(
                (sx * 2.74, ny, z_roof - 0.30),
                (0.11, 0.11, 0.42),
                bn, MAT_CAVITY, bevel=0.008, rot_euler=(0.0, -sx * ang_sp, 0.0),
            )

    # Multi-tiered stepped dorsal roof ridge plates & twin recessed cooling louver banks
    pc.add_box((0.0, 3.58, z_roof + 0.06), (4.68, 13.06, 0.16), bn, MAT_ARMOR, bevel=0.032)
    for hy_d, l_d in ((-1.10, 3.20), (3.58, 3.40), (8.25, 3.20)):
        pc.add_box((0.0, hy_d, z_roof + 0.16), (3.64, l_d, 0.12), bn, MAT_ARMOR, bevel=0.025)
        pc.add_box((0.0, hy_d, z_roof + 0.22), (1.76, l_d * 0.52, 0.08), bn, MAT_ARMOR_DARK, bevel=0.018)

    # Twin pairs of recessed dorsal cooling louver banks along the central cargo roof spine
    for ly_bank in (0.95, 6.20):
        for sx in (-1.0, 1.0):
            _add_louver_bank(
                pc, (sx * 1.18, ly_bank, z_roof + 0.16), (1.34, 1.66, 0.14),
                slat_count=6, slat_axis="Y", bone_name=bn,
                frame_mat=MAT_ARMOR_DARK, slat_mat=MAT_ARMOR,
            )

    # Central armored dorsal hatch boss & longitudinal conduit channels
    pc.add_cyl((0.0, 3.58, z_roof + 0.26), 0.52, 0.48, 0.10, "Z", bn, MAT_ARMOR_DARK, segs=32, bevel=0.018)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 2.08, 3.58, z_roof + 0.14), (0.20, 12.60, 0.10), bn, MAT_ARMOR_DARK, bevel=0.018)

    # =========================================================================
    # A3. SLOPED REAR ARMORED TAIL SECTION & ACCESS DOOR (Y = +10.15 .. +16.65)
    # =========================================================================
    pts_rear = [
        (-4.95, 10.15, z_sill), ( 4.95, 10.15, z_sill),
        ( 4.46, 16.65, z_sill), (-4.46, 16.65, z_sill),
        (-3.85, 10.15, z_shld), ( 3.85, 10.15, z_shld),
        ( 3.24, 14.35, z_shld), (-3.24, 14.35, z_shld),
    ]
    pc.add_frustum_8(pts_rear, bn, MAT_ARMOR, bevel=0.070, bevel_segs=2)

    pts_rroof = [
        (-3.85, 10.15, z_shld - 0.04), ( 3.85, 10.15, z_shld - 0.04),
        ( 3.24, 14.35, z_shld - 0.04), (-3.24, 14.35, z_shld - 0.04),
        (-2.46, 10.15, z_roof - 0.06), ( 2.46, 10.15, z_roof - 0.06),
        ( 2.04, 13.25, z_roof - 0.42), (-2.04, 13.25, z_roof - 0.42),
    ]
    pc.add_frustum_8(pts_rroof, bn, MAT_ARMOR, bevel=0.060, bevel_segs=2)

    # Rear roof stepped vents
    rroof_pitch = -math.atan2(0.36, 3.10)
    for sx in (-1.0, 1.0):
        _add_louver_bank(
            pc, (sx * 0.94, 11.75, z_roof - 0.20), (1.18, 1.48, 0.14),
            slat_count=4, slat_axis="Y", bone_name=bn,
            frame_mat=MAT_ARMOR_DARK, slat_mat=MAT_ARMOR, rot_euler=(rroof_pitch, 0.0, 0.0),
        )

    # Rear Flank Hard-Surface Greebles (matching 33813.webp)
    for sx in (-1.0, 1.0):
        # Lower armored skirt sill rail
        pc.add_box((sx * 4.74, 13.40, z_sill + 0.14), (0.26, 6.46, 0.28), bn, MAT_ARMOR, bevel=0.026)
        pc.add_box((sx * 4.66, 13.40, z_sill - 0.04), (0.20, 6.28, 0.12), bn, MAT_ARMOR_DARK, bevel=0.016)

        # Raised trapezoidal accent armor patch on rear sloped flank (MAT_ARMOR_DARK)
        z_r0, z_r1 = 32.35, 35.65
        xr0_f = _x_rear_hull(11.70, z_r0)
        xr0_r = _x_rear_hull(14.55, z_r0)
        xr1_f = _x_rear_hull(11.45, z_r1)
        xr1_r = _x_rear_hull(13.68, z_r1)
        pts_rp = [
            (sx * (xr0_f - 0.16), 11.70, z_r0), (sx * (xr0_f + 0.13), 11.70, z_r0),
            (sx * (xr0_r + 0.13), 14.55, z_r0), (sx * (xr0_r - 0.16), 14.55, z_r0),
            (sx * (xr1_f - 0.16), 11.45, z_r1), (sx * (xr1_f + 0.13), 11.45, z_r1),
            (sx * (xr1_r + 0.13), 13.68, z_r1), (sx * (xr1_r - 0.16), 13.68, z_r1),
        ]
        pc.add_frustum_8(_mirror_frustum(pts_rp, sx), bn, MAT_ARMOR_DARK, bevel=0.032)

        # Recessed inspection hatch on upper-mid rear flank
        xh_r = _x_rear_hull(12.85, 34.05)
        pc.add_box((sx * (xh_r + 0.12), 12.85, 34.05), (0.10, 1.15, 0.86), bn, MAT_CAVITY, bevel=0.008,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_box((sx * (xh_r + 0.15), 12.85, 34.05), (0.08, 1.02, 0.72), bn, MAT_ARMOR, bevel=0.015,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))

        # Lower-aft horizontal ventilation louver grille (visible on tail corner of 33813.webp)
        for li in range(4):
            zl = 31.02 + li * 0.19
            xl = _x_rear_hull(15.25, zl)
            pc.add_box((sx * (xl + 0.06), 15.25, zl), (0.12, 1.12, 0.09), bn, MAT_ARMOR_DARK, bevel=0.014,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
            pc.add_box((sx * (xl + 0.03), 15.25, zl - 0.08), (0.10, 1.04, 0.055), bn, MAT_CAVITY, bevel=0.005,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))

        # Twin vertical dark vent slot clusters & armored tow-shackle brackets along rear sill
        for ly in (11.55, 11.83, 13.78, 14.06, 14.34):
            xl = _x_rear_hull(ly, 30.56)
            pc.add_box((sx * (xl + 0.02), ly, 30.56), (0.12, 0.11, 0.58), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        for ly in (11.08, 12.38, 14.88):
            xl = _x_rear_hull(ly, 30.60)
            pc.add_box((sx * (xl + 0.05), ly, 30.60), (0.18, 0.34, 0.48), bn, MAT_ARMOR_DARK, bevel=0.020,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_ring((sx * 4.54, 15.72, 30.22), 0.22, 0.11, 0.16, "Y", bn, MAT_MECH, segs=24, bevel=0.012)

    # Sloped Rear Tail Upper Access Door & Recessed Exhaust Vents (33818.jpg)
    rear_tilt = math.atan2(2.30, hull_h)  # ~0.305 rad
    pts_rdoor = [
        (-2.05, _y_rear(33.75) - 0.28, 33.75), ( 2.05, _y_rear(33.75) - 0.28, 33.75),
        ( 2.05, _y_rear(33.75) + 0.16, 33.75), (-2.05, _y_rear(33.75) + 0.16, 33.75),
        (-1.82, _y_rear(36.68) - 0.28, 36.68), ( 1.82, _y_rear(36.68) - 0.28, 36.68),
        ( 1.82, _y_rear(36.68) + 0.16, 36.68), (-1.82, _y_rear(36.68) + 0.16, 36.68),
    ]
    pc.add_frustum_8(pts_rdoor, bn, MAT_ARMOR_DARK, bevel=0.040)
    # Inner door leaf + dark recessed perimeter seam + horizontal access vents
    pc.add_box((0.0, _y_rear(35.22) + 0.10, 35.22), (3.16, 0.14, 2.48), bn, MAT_CAVITY, bevel=0.010,
               rot_euler=(rear_tilt, 0.0, 0.0))
    pc.add_box((0.0, _y_rear(35.22) + 0.16, 35.22), (2.92, 0.14, 2.26), bn, MAT_ARMOR, bevel=0.024,
               rot_euler=(rear_tilt, 0.0, 0.0))
    for zi in range(3):
        zf = 34.45 + zi * 0.72
        pc.add_box((0.0, _y_rear(zf) + 0.23, zf), (2.28, 0.14, 0.16), bn, MAT_CAVITY, bevel=0.008,
                   rot_euler=(rear_tilt, 0.0, 0.0))
    # Flanking vertical rear corner armor buttresses
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 2.86, _y_rear(33.40) + 0.04, 33.40), (0.38, 0.34, 6.20), bn, MAT_ARMOR_DARK, bevel=0.030,
                   rot_euler=(rear_tilt, 0.0, 0.0))

    # =========================================================================
    # A4. MASSIVE CYLINDRICAL UNDERBELLY TURBINE / ENGINE CORE BARREL (33817.webp!)
    # =========================================================================
    # Dead-center between front legs (x=0, y=-5.55..-3.45, z=27.20):
    # Huge prominent forward circular turbine intake housing (r~2.20), stepped bevel rings,
    # recessed dark inner bore with 16 radial stator vanes & machined central boss cap!
    tz_f = 27.20
    # Heavy outer cylindrical turbine casing barrel (Y = -5.42 .. -3.40)
    pc.add_cyl((0.0, -4.41, tz_f), 2.20, 2.24, 2.02, "Y", bn, MAT_MECH, segs=40, bevel=0.045, bevel_segs=2)
    # Stepped front chamfered turbine bezel rings (concentric multi-tier intake face)
    pc.add_ring((0.0, -5.44, tz_f), 2.24, 1.92, 0.28, "Y", bn, MAT_ARMOR_DARK, segs=40, bevel=0.036)
    pc.add_ring((0.0, -5.54, tz_f), 2.12, 1.94, 0.14, "Y", bn, MAT_ARMOR, segs=40, bevel=0.022)
    # Deep dark annular shadow seam & secondary inner intake ring
    pc.add_ring((0.0, -5.42, tz_f), 1.94, 1.84, 0.24, "Y", bn, MAT_CAVITY, segs=36, bevel=0.0)
    pc.add_ring((0.0, -5.40, tz_f), 1.86, 1.62, 0.26, "Y", bn, MAT_MECH, segs=36, bevel=0.024)
    # Deep dark recessed turbine intake bore cavity
    pc.add_cyl((0.0, -4.92, tz_f), 1.68, 1.64, 1.10, "Y", bn, MAT_CAVITY, segs=36, bevel=0.0)

    # 16 angled radial stator vanes inside the recessed turbine intake bore!
    n_vanes = 16
    for vi in range(n_vanes):
        ang = (vi / float(n_vanes)) * math.tau
        r_mid = 1.24
        vx = math.cos(ang) * r_mid
        vz = tz_f + math.sin(ang) * r_mid
        pc.add_box(
            (vx, -5.14, vz),
            (0.84, 0.34, 0.085),
            bn,
            MAT_ARMOR_DARK if vi % 2 == 0 else MAT_MECH,
            bevel=0.010,
            rot_euler=(0.0, -ang, 0.42),
        )

    # Concentric stepped inner turbine hub ring + deep dark central bore + boss cap (33817.webp!)
    pc.add_ring((0.0, -5.34, tz_f), 1.18, 0.86, 0.30, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.024)
    pc.add_ring((0.0, -5.38, tz_f), 0.90, 0.78, 0.18, "Y", bn, MAT_CAVITY, segs=32, bevel=0.0)
    pc.add_cyl((0.0, -5.24, tz_f), 0.80, 0.76, 0.32, "Y", bn, MAT_MECH, segs=32, bevel=0.022)
    pc.add_cyl((0.0, -5.40, tz_f), 0.56, 0.46, 0.22, "Y", bn, MAT_ARMOR_DARK, segs=32, bevel=0.024)
    pc.add_cyl((0.0, -5.48, tz_f), 0.24, 0.24, 0.12, "Y", bn, MAT_CAVITY, segs=24, bevel=0.0)
    # 8 radial flange bolt lugs around the outer turbine bezel
    for bi in range(8):
        ang = (bi / 8.0) * math.tau + math.pi * 0.125
        pc.add_box(
            (math.cos(ang) * 2.24, -5.22, tz_f + math.sin(ang) * 2.24),
            (0.24, 0.36, 0.18),
            bn, MAT_ARMOR_DARK, bevel=0.018, rot_euler=(0.0, -ang, 0.0),
        )

    # Corrugated structural collar rings around the forward turbine drum
    for cy_ring in (-5.05, -4.45, -3.80):
        pc.add_ring((0.0, cy_ring, tz_f), 2.32, 2.16, 0.22, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.024)

    # Forward drive transition drum (Y = -3.45 .. -1.15)
    pc.add_cyl((0.0, -2.30, 27.08), 2.18, 2.14, 2.34, "Y", bn, MAT_MECH, segs=36, bevel=0.04)
    for cy_t in (-2.90, -1.75):
        pc.add_ring((0.0, cy_t, 27.08), 2.26, 2.12, 0.22, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.022)

    # Main continuous segmented cylindrical ribbed belly drive-core (Y = -1.25 .. +9.75, r~2.22)
    # Curves visibly underneath the cargo bay exactly like 33817.webp!
    tz_mid = 26.82
    pc.add_cyl((0.0, 4.25, tz_mid), 2.22, 2.22, 11.00, "Y", bn, MAT_MECH, segs=36, bevel=0.045)
    for ci in range(9):
        cy_band = -0.75 + ci * 1.25
        # Corrugated armored structural collar band
        pc.add_ring(
            (0.0, cy_band, tz_mid), 2.34, 2.16, 0.28, "Y", bn,
            MAT_ARMOR_DARK if ci % 2 == 0 else MAT_ARMOR, segs=36, bevel=0.026,
        )
        # Adjacent recessed expansion shadow groove
        if ci < 8:
            pc.add_ring((0.0, cy_band + 0.62, tz_mid), 2.25, 2.18, 0.10, "Y", bn, MAT_CAVITY, segs=32, bevel=0.0)

    # Aft cylindrical drive-core barrel running cleanly to rear oval exhaust housing (Y = +9.65 .. +14.65)
    tz_aft = 27.32
    pc.add_cyl((0.0, 12.15, tz_aft), 2.16, 1.98, 5.00, "Y", bn, MAT_MECH, segs=36, bevel=0.045)
    for cy_a, ra in ((10.45, 2.24), (11.65, 2.18), (12.90, 2.12), (14.05, 2.04)):
        pc.add_ring((0.0, cy_a, tz_aft), ra, ra - 0.16, 0.24, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.024)

    # Rear cylindrical drive tail-cap extending solidly into rear oval exhaust shroud (33813.webp & 33818.jpg)
    pc.add_cyl((0.0, 15.35, 27.48), 1.96, 1.70, 1.72, "Y", bn, MAT_MECH, segs=36, bevel=0.04)
    pc.add_ring((0.0, 16.18, 27.48), 1.70, 1.32, 0.22, "Y", bn, MAT_ARMOR_DARK, segs=36, bevel=0.024)
    pc.add_cyl((0.0, 16.20, 27.48), 1.30, 1.24, 0.18, "Y", bn, MAT_CAVITY, segs=32, bevel=0.0)

    # Ventral keel spine + twin flanking hydraulic conduits & longitudinal coolant pipes (Y = -4.9 .. +13.9)
    pc.add_box((0.0, 4.30, 24.58), (0.86, 17.60, 0.36), bn, MAT_ARMOR_DARK, bevel=0.036)
    for ky in range(9):
        pc.add_box((0.0, -3.40 + ky * 1.95, 24.42), (0.56, 0.92, 0.16), bn, MAT_CAVITY, bevel=0.0)
    for sx in (-1.0, 1.0):
        # Primary lower-flank longitudinal coolant pipe
        pc.add_pipe_between((sx * 1.72, -4.95, 25.32), (sx * 1.72, 13.75, 25.42), 0.21, 0.21, bn, MAT_MECH, segs=24)
        # Secondary outer hydraulic pressure conduit
        pc.add_pipe_between((sx * 2.24, -4.55, 26.05), (sx * 2.24, 13.45, 26.25), 0.145, 0.145, bn, MAT_ARMOR_DARK, segs=24)
        # Upper flank return fuel/coolant line tucked below arched hull girders
        pc.add_pipe_between((sx * 2.48, -3.80, 28.45), (sx * 2.48, 12.60, 28.45), 0.13, 0.13, bn, MAT_MECH, segs=24)
        # Saddle clamp collars holding pipes along belly barrel
        for py_c in (-3.6, -1.2, 1.4, 4.0, 6.6, 9.2, 11.8):
            pc.add_box((sx * 1.94, py_c, 25.68), (0.68, 0.26, 0.72), bn, MAT_ARMOR_DARK, bevel=0.020,
                       rot_euler=(0.0, sx * 0.55, 0.0))

    # =========================================================================
    # A5. REAR OVAL MECHANICAL DRIVE / EXHAUST HOUSING (33818.jpg!)
    # =========================================================================
    # Prominent vertical stadium/oval armored exhaust & reactor housing on the rear sloped tail,
    # anchored solidly into both the sloped rear armor plate and the aft belly drive-core cap!
    ov_ctr = (0.0, 15.88, 31.22)
    # Outer beveled dark armored stadium cowl
    _add_stadium_ring(
        pc, ov_ctr, rx_out=1.62, hz_straight=1.08, wall_thick=0.34, depth=1.80,
        bone_name=bn, mat_idx=MAT_ARMOR_DARK, rot_euler=(rear_tilt, 0.0, 0.0), arc_segs=16, bevel=0.040,
    )
    # Stepped intermediate machined gunmetal stadium collar
    _add_stadium_ring(
        pc, (0.0, 16.36, 31.32), rx_out=1.36, hz_straight=1.02, wall_thick=0.24, depth=0.72,
        bone_name=bn, mat_idx=MAT_MECH, rot_euler=(rear_tilt, 0.0, 0.0), arc_segs=16, bevel=0.025,
    )
    # Deep matte dark oval exhaust well backer (strictly proud of sloped rear plate, recessed inside cowl)
    _add_stadium_solid(
        pc, (0.0, 15.96, 31.22), rx=1.18, hz_straight=0.98, depth=0.90,
        bone_name=bn, mat_idx=MAT_CAVITY, rot_euler=(rear_tilt, 0.0, 0.0), arc_segs=16, bevel=0.0,
    )
    # 6 crisp horizontal recessed heat-exchanger exhaust vanes inside the dark oval bore
    for ei in range(6):
        ez = 29.96 + ei * 0.50
        ey = 16.48 - (ez - 31.22) * math.tan(rear_tilt)
        ew = 1.96 if 1 <= ei <= 4 else 1.48
        pc.add_box((0.0, ey, ez), (ew, 0.24, 0.13), bn, MAT_ARMOR_DARK, bevel=0.015, rot_euler=(rear_tilt + 0.18, 0.0, 0.0))
    # Upper armored exhaust hood cap & flanking curved rear hydraulic ducts
    pc.add_cyl((0.0, 15.26, 33.42), 1.38, 1.05, 0.85, "Z", bn, MAT_ARMOR_DARK, segs=32, bevel=0.035)
    for sx in (-1.0, 1.0):
        pc.add_pipe_between((sx * 1.65, 15.05, 28.20), (sx * 1.55, 15.38, 32.45), 0.14, 0.13, bn, MAT_MECH, segs=24)

    # =========================================================================
    # A6. ARCHED HEAVY GIRDER CHASSIS, TWIN BELLY DRIVE DRUMS & HIP SOCKETS (33813.webp!)
    # =========================================================================
    # Recessed structural upper chassis girder spine connecting cylindrical core to hull sill
    # (ZERO flat boxy belly slab!)
    pc.add_box((0.0, 4.30, 29.22), (5.50, 19.60, 1.24), bn, MAT_MECH, bevel=0.045)
    for sx in (-1.0, 1.0):
        # Recessed dark inner mechanical bay backing web along sides of chassis
        pc.add_box((sx * 2.86, 4.30, 28.68), (0.34, 15.20, 1.95), bn, MAT_CAVITY, bevel=0.015)
        # Longitudinal armored girder rails framing the top & lower flanks of the mechanical bay
        pc.add_box((sx * 3.16, 4.30, 29.52), (0.62, 17.80, 0.44), bn, MAT_ARMOR_DARK, bevel=0.030)
        pc.add_box((sx * 2.84, 4.30, 27.62), (0.48, 14.80, 0.38), bn, MAT_ARMOR_DARK, bevel=0.025)

    # Twin Prominent Recessed Circular Belly Drive Drums at y = +0.80 and y = +6.80 (33813.webp!)
    z_drum = 27.35
    for sx in (-1.0, 1.0):
        for dy_d in (0.80, 6.80):
            # Inner structural drive housing barrel emerging from central belly core
            pc.add_cyl((sx * 2.74, dy_d, z_drum), 1.48, 1.48, 1.56, "X", bn, MAT_MECH, segs=36, bevel=0.040)
            # Heavy stepped armored outer bezel ring
            pc.add_ring((sx * 3.54, dy_d, z_drum), 1.54, 1.22, 0.28, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.028)
            # Deep dark annular shadow recess ring
            pc.add_ring((sx * 3.55, dy_d, z_drum), 1.24, 1.10, 0.16, "X", bn, MAT_CAVITY, segs=32, bevel=0.0)
            # Machined concentric inner rotor disc
            pc.add_cyl((sx * 3.60, dy_d, z_drum), 1.12, 1.08, 0.22, "X", bn, MAT_ARMOR, segs=36, bevel=0.022)
            # Secondary recessed groove & raised central hub cap
            pc.add_ring((sx * 3.66, dy_d, z_drum), 0.84, 0.72, 0.10, "X", bn, MAT_CAVITY, segs=32, bevel=0.0)
            pc.add_cyl((sx * 3.70, dy_d, z_drum), 0.66, 0.62, 0.18, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.018)
            # Twin horizontal dark lock-bolt recesses + 6 radial flange bolt heads
            for by in (-0.28, 0.28):
                pc.add_box((sx * 3.80, dy_d + by, z_drum), (0.09, 0.18, 0.14), bn, MAT_CAVITY, bevel=0.0)
            for bi in range(6):
                ang = (bi / 6.0) * math.tau
                pc.add_cyl(
                    (sx * 3.68, dy_d + math.cos(ang) * 0.96, z_drum + math.sin(ang) * 0.96),
                    0.095, 0.085, 0.10, "X", bn, MAT_MECH, segs=24, bevel=0.008,
                )
            # Arched heavy girder shroud collar hugging the lower/side rim of each drive drum
            pc.add_arc_arm(
                (sx * 3.16, dy_d, z_drum), r_mid=1.64, thick_r=0.30, width_x=0.58,
                a0_deg=175.0, a1_deg=365.0, bone_name=bn, mat_idx=MAT_ARMOR_DARK, segs=20, bevel=0.024,
            )

        # Flanking dark mechanical rib gussets & arched girder struts between hips & drive drums
        for gy_rib in (-1.75, -0.95, 2.80, 3.80, 4.80, 8.75, 9.85):
            pc.add_box(
                (sx * 3.08, gy_rib, 28.48), (0.64, 0.28, 2.35),
                bn, MAT_ARMOR_DARK, bevel=0.024, rot_euler=(0.0, sx * 0.18, 0.0),
            )
            pc.add_box(
                (sx * 2.92, gy_rib, 27.60), (0.48, 0.22, 1.55),
                bn, MAT_MECH, bevel=0.018, rot_euler=(0.0, sx * 0.42, 0.0),
            )

        # Twin horizontal hydraulic torque rods linking the two circular belly drive drums
        for tz_rod in (26.65, 27.95):
            pc.add_pipe_between((sx * 3.36, 1.85, tz_rod), (sx * 3.36, 5.75, tz_rod), 0.15, 0.15, bn, MAT_MECH, segs=24)
            pc.add_cyl((sx * 3.36, 3.80, tz_rod), 0.23, 0.23, 1.35, "Y", bn, MAT_ARMOR_DARK, segs=24, bevel=0.020)

        # Angled heavy arched girder trusses from front/rear hips down to belly drive drums
        pc.add_pipe_between((sx * 3.18, -3.35, 27.45), (sx * 3.18, -0.40, 26.45), 0.24, 0.22, bn, MAT_ARMOR_DARK, segs=24)
        pc.add_pipe_between((sx * 3.18,  8.00, 26.45), (sx * 3.18, 11.75, 27.45), 0.22, 0.24, bn, MAT_ARMOR_DARK, segs=24)

    # Under-chin armored mechanical bay directly forward of the front turbine (Y = -9.50 .. -5.35, 33817.webp!)
    pts_chin_bay = [
        (-3.25, -8.35, 28.92), ( 3.25, -8.35, 28.92),
        ( 3.45, -5.25, 28.92), (-3.45, -5.25, 28.92),
        (-4.40, -9.45, 29.88), ( 4.40, -9.45, 29.88),
        ( 4.45, -5.25, 29.88), (-4.45, -5.25, 29.88),
    ]
    pc.add_frustum_8(pts_chin_bay, bn, MAT_ARMOR_DARK, bevel=0.060)
    # Recessed dark chin ventilation grate & transverse underside chassis ribs
    pc.add_box((0.0, -7.10, 28.86), (4.40, 2.35, 0.22), bn, MAT_CAVITY, bevel=0.012)
    for ri in range(5):
        pc.add_box((0.0, -8.05 + ri * 0.48, 28.80), (4.20, 0.14, 0.16), bn, MAT_ARMOR, bevel=0.014)
    # Structural turbine mounting yoke bolting the front turbine casing up into the hull floor
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.95, -4.40, 29.10), (0.62, 2.10, 1.50), bn, MAT_ARMOR_DARK, bevel=0.030,
                   rot_euler=(0.0, sx * 0.28, 0.0))
        pc.add_pipe_between((sx * 1.55, -7.80, 28.75), (sx * 1.48, -5.20, 28.55), 0.14, 0.14, bn, MAT_MECH, segs=24)

    # Transverse Front & Rear Hip Bearing Axle Drums & Socket Collars (matched to LEG_SPECS!)
    hip_ys = sorted({spec["hy"] for spec in LEG_SPECS})  # [-4.40, 12.90]
    for hy in hip_ys:
        pc.add_cyl((0.0, hy, HIP_Z), 1.86, 1.86, 7.42, "X", bn, MAT_MECH, segs=36, bevel=0.040)
        for sx in (-1.0, 1.0):
            # Stepped inner hip bearing housing collar seating Agent 3's leg hip hubs
            pc.add_ring((sx * 3.46, hy, HIP_Z), 2.06, 1.66, 0.54, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.032)
            pc.add_ring((sx * 3.68, hy, HIP_Z), 1.74, 1.56, 0.24, "X", bn, MAT_CAVITY, segs=32, bevel=0.0)
            pc.add_ring((sx * 3.74, hy, HIP_Z), 1.62, 1.38, 0.18, "X", bn, MAT_MECH, segs=32, bevel=0.016)
            # Arched armored hip yoke bracing hub up into hull sill
            pc.add_arc_arm(
                (sx * 3.42, hy, HIP_Z), r_mid=2.04, thick_r=0.34, width_x=0.68,
                a0_deg=20.0, a1_deg=160.0, bone_name=bn, mat_idx=MAT_ARMOR, segs=18, bevel=0.025,
            )


# ---------------------------------------------------------------------------
# 2. Deeply Sculpted Modular Cargo Container & Stepped Burnt-Ochre Cradle Skirt
# ---------------------------------------------------------------------------

def build_cargo_module_and_cradle(pc: PartCollector):
    bn = "atat_body"

    # Canonical Rogue One modular cargo container bounds (exact planar_yz UV match for Agent 4!)
    y_c0, y_c1 = -3.00, 10.00
    z_c0, z_c1 = 30.40, 36.75
    ymid = 0.5 * (y_c0 + y_c1)   # +3.50
    ylen = y_c1 - y_c0           # 13.00
    zlen = z_c1 - z_c0           #  6.35
    x_bot = 5.14
    x_top = 4.14
    slope_ang = math.atan2(x_bot - x_top, zlen)

    def _x_at_z(z_val, offset=0.0):
        t = (z_val - z_c0) / zlen
        return x_bot * (1.0 - t) + x_top * t + offset

    uv_cargo = {"y0": y_c0, "y1": y_c1, "z0": z_c0, "z1": z_c1}

    # 5 authentic carved winch-port tie-down sockets in GLOBAL cargo UV (1:1 aligned to 33813.webp & Agent 4!):
    # 2 tall vertical oblong upper capsule ports + 1 small upper-center port + 2 lower round/oval ports
    cargo_holes = [
        (0.270, 0.312, 0.635, 0.845, "capsule"),  # front-upper vertical oblong winch port (u=0.291, v=0.740)
        (0.688, 0.730, 0.635, 0.845, "capsule"),  # rear-upper vertical oblong winch port  (u=0.709, v=0.740)
        (0.483, 0.517, 0.712, 0.770, "oval"),     # small upper-center port                (u=0.500, v=0.741)
        (0.362, 0.398, 0.308, 0.372, "circle"),   # front-lower round winch port           (u=0.380, v=0.340)
        (0.602, 0.638, 0.308, 0.372, "circle"),   # rear-lower round winch port            (u=0.620, v=0.340)
    ]

    for sx in (-1.0, 1.0):
        # Solid inner modular container shell seated into dark cargo bay pocket
        pts_pod = [
            (sx * 3.36, y_c0, z_c0), (sx * (x_bot - 0.42), y_c0, z_c0),
            (sx * (x_bot - 0.42), y_c1, z_c0), (sx * 3.36, y_c1, z_c0),
            (sx * 3.20, y_c0 + 0.14, z_c1), (sx * (x_top - 0.42), y_c0 + 0.14, z_c1),
            (sx * (x_top - 0.42), y_c1 - 0.14, z_c1), (sx * 3.20, y_c1 - 0.14, z_c1),
        ]
        pc.add_frustum_8(
            _mirror_frustum(pts_pod, sx), bn, MAT_CARGO,
            bevel=0.18, bevel_segs=2, uv_mode="planar_yz", uv_params=uv_cargo,
        )

        # Main outer sculpted cargo door panel with 5 genuinely carved winch-port recesses
        p_y0, p_y1 = y_c0 + 0.34, y_c1 - 0.34
        p_z0, p_z1 = z_c0 + 0.32, z_c1 - 0.32
        _add_cutout_panel(
            pc, sx, p_y0, p_y1, p_z0, p_z1,
            _x_at_z(p_z0), _x_at_z(p_z1),
            bn, MAT_CARGO, MAT_CAVITY, cargo_holes, uv_cargo,
            depth=0.42, holes_in_global_uv=True,
        )

        # Recessed metallic winch-pin tie-down bars & inner socket hardware inside every carved port!
        for u0_g, u1_g, v0_g, v1_g, shape in cargo_holes:
            hy_c = y_c0 + 0.5 * (u0_g + u1_g) * ylen
            hz_c = z_c0 + 0.5 * (v0_g + v1_g) * zlen
            hx_c = _x_at_z(hz_c, -0.24)
            if shape == "capsule":
                # Twin recessed horizontal heavy steel winch crossbars inside tall oblong socket
                for dz_pin in (-0.30, 0.24):
                    pc.add_cyl(
                        (sx * _x_at_z(hz_c + dz_pin, -0.22), hy_c, hz_c + dz_pin),
                        0.062, 0.062, 0.36, "Y", bn, MAT_MECH, segs=24, bevel=0.008,
                    )
                pc.add_box(
                    (sx * (hx_c - 0.08), hy_c, hz_c), (0.10, 0.32, 0.88),
                    bn, MAT_ARMOR_DARK, bevel=0.012, rot_euler=(0.0, -sx * slope_ang, 0.0),
                )
            else:
                # Recessed circular tie-down anchor lug inside round/oval port
                pc.add_ring(
                    (sx * (hx_c + 0.06), hy_c, hz_c), 0.14, 0.085, 0.12, "X",
                    bn, MAT_MECH, segs=24, bevel=0.008,
                )
                pc.add_cyl(
                    (sx * (hx_c - 0.04), hy_c, hz_c), 0.065, 0.065, 0.16, "X",
                    bn, MAT_ARMOR_DARK, segs=24, bevel=0.008,
                )

        # Crisp chamfered overhanging brow lip across top of cargo door + dark shadow slot beneath (33813.webp!)
        pc.add_box(
            (sx * (x_top - 0.14), ymid, z_c1 - 0.14), (0.70, ylen - 0.18, 0.34),
            bn, MAT_CARGO, bevel=0.085, bevel_segs=2,
            rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="planar_yz", uv_params=uv_cargo,
        )
        # Protruding sharp overhang brow bevel bar
        pc.add_box(
            (sx * (x_top + 0.06), ymid, z_c1 - 0.18), (0.28, ylen - 0.30, 0.18),
            bn, MAT_CARGO, bevel=0.045, bevel_segs=2,
            rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="planar_yz", uv_params=uv_cargo,
        )
        # Razor-sharp MAT_CAVITY shadow groove tucked directly beneath the overhanging brow lip
        pc.add_box(
            (sx * (_x_at_z(z_c1 - 0.32, -0.02)), ymid, z_c1 - 0.31), (0.18, ylen - 0.56, 0.105),
            bn, MAT_CAVITY, bevel=0.008, rot_euler=(0.0, -sx * slope_ang, 0.0),
        )

        # Chamfered lower frame rail + front & rear vertical perimeter end-rails
        pc.add_box(
            (sx * (x_bot - 0.22), ymid, z_c0 + 0.16), (0.58, ylen - 0.20, 0.34),
            bn, MAT_CARGO, bevel=0.09, bevel_segs=2,
            rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="planar_yz", uv_params=uv_cargo,
        )
        for fy, end_s in ((y_c0 + 0.18, -1.0), (y_c1 - 0.18, 1.0)):
            pc.add_box(
                (sx * (0.5 * (x_bot + x_top) - 0.22), fy, 0.5 * (z_c0 + z_c1)),
                (0.58, 0.38, zlen - 0.10),
                bn, MAT_CARGO, bevel=0.09, bevel_segs=2,
                rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="planar_yz", uv_params=uv_cargo,
            )
            # Recessed vertical stiffening ribs along the exposed front/rear end walls of container (33817.webp!)
            for zr in (31.45, 33.55, 35.45):
                pc.add_box(
                    (sx * (_x_at_z(zr, -0.34)), fy + end_s * 0.18, zr),
                    (0.46, 0.10, 0.42),
                    bn, MAT_ARMOR_DARK, bevel=0.015,
                )

        # Front & Rear Vertical Columns of 7 Raised Horizontal Ventilation Louvers (33813.webp!)
        for col_y in (y_c0 + 1.46, y_c1 - 1.46):
            for li in range(7):
                zf = z_c0 + 1.02 + li * 0.48
                xf = _x_at_z(zf, 0.042)
                # Beveled angled louver slat pitched slightly outward-downward
                pc.add_box(
                    (sx * xf, col_y, zf), (0.15, 1.48, 0.19),
                    bn, MAT_CARGO, bevel=0.042, bevel_segs=1,
                    rot_euler=(0.0, -sx * (slope_ang + 0.16), 0.0),
                    uv_mode="planar_yz", uv_params=uv_cargo,
                )
                # Deep dark intake shadow slot recessed directly underneath each slat
                pc.add_box(
                    (sx * (xf - 0.032), col_y, zf - 0.105), (0.11, 1.38, 0.075),
                    bn, MAT_CAVITY, bevel=0.008, rot_euler=(0.0, -sx * slope_ang, 0.0),
                )

        # Stepped lower locking lip rail & crisp dark divider groove above cradle
        pts_rail = [
            (sx * 3.45, y_c0 + 0.05, z_c0 - 0.06), (sx * (x_bot + 0.04), y_c0 + 0.05, z_c0 - 0.06),
            (sx * (x_bot + 0.04), y_c1 - 0.05, z_c0 - 0.06), (sx * 3.45, y_c1 - 0.05, z_c0 - 0.06),
            (sx * 3.45, y_c0 + 0.03, z_c0 + 0.28), (sx * (x_bot - 0.02), y_c0 + 0.03, z_c0 + 0.28),
            (sx * (x_bot - 0.02), y_c1 - 0.03, z_c0 + 0.28), (sx * 3.45, y_c1 - 0.03, z_c0 + 0.28),
        ]
        pc.add_frustum_8(
            _mirror_frustum(pts_rail, sx), bn, MAT_CARGO,
            bevel=0.050, bevel_segs=2, uv_mode="planar_yz", uv_params=uv_cargo,
        )
        # Crisp dark separation slot between cargo pod bottom & cradle top
        pc.add_box((sx * (x_bot - 0.22), ymid, z_c0 - 0.10), (0.54, ylen - 0.16, 0.12), bn, MAT_CAVITY, bevel=0.010)

        # Twin heavy 3-ribbed corner lock-clasp latch housings + mid-bay locking clasps (33813.webp!)
        for lug_y in (y_c0 + 1.06, y_c1 - 1.06):
            pc.add_box(
                (sx * (x_bot + 0.06), lug_y, z_c0 + 0.24), (0.34, 1.06, 0.64),
                bn, MAT_CARGO, bevel=0.045, bevel_segs=2, uv_mode="planar_yz", uv_params=uv_cargo,
            )
            for ri in (-1, 0, 1):
                pc.add_box((sx * (x_bot + 0.19), lug_y + ri * 0.26, z_c0 + 0.24), (0.10, 0.095, 0.54), bn, MAT_CAVITY, bevel=0.008)
            pc.add_box((sx * (x_bot + 0.14), lug_y, z_c0 - 0.04), (0.18, 0.62, 0.18), bn, MAT_MECH, bevel=0.018)
        for mid_lug_y in (ymid - 2.25, ymid + 2.25):
            pc.add_box(
                (sx * (x_bot + 0.04), mid_lug_y, z_c0 + 0.14), (0.20, 0.56, 0.34),
                bn, MAT_CARGO, bevel=0.030, uv_mode="planar_yz", uv_params=uv_cargo,
            )
            pc.add_box((sx * (x_bot + 0.12), mid_lug_y, z_c0 + 0.14), (0.08, 0.34, 0.14), bn, MAT_MECH, bevel=0.010)

        # =====================================================================
        # B2. STEPPED TRAPEZOIDAL LOWER BURNT-OCHRE CRADLE SKIRT (Z = 28.35 .. 30.35)
        # =====================================================================
        cy0, cy1 = y_c0 + 0.06, y_c1 - 0.06  # -2.94 .. +9.94
        cz_bot = 28.35
        cz_mid = 29.75
        cz_top = 30.35
        uv_cradle = {"y0": cy0, "y1": cy1, "z0": cz_bot, "z1": cz_top}

        # Upper full-width stepped burnt-ochre cradle collar beam (Z = 29.75 .. 30.35)
        pts_cr_top = [
            (sx * 3.30, cy0, cz_mid), (sx * 4.86, cy0, cz_mid),
            (sx * 4.86, cy1, cz_mid), (sx * 3.30, cy1, cz_mid),
            (sx * 3.30, cy0, cz_top), (sx * 5.04, cy0, cz_top),
            (sx * 5.04, cy1, cz_top), (sx * 3.30, cy1, cz_top),
        ]
        pc.add_frustum_8(
            _mirror_frustum(pts_cr_top, sx), bn, MAT_CRADLE,
            bevel=0.052, bevel_segs=2, uv_mode="planar_yz", uv_params=uv_cradle,
        )
        # Crisp dark horizontal recessed shadow step between upper collar and lower trapezoidal apron
        pc.add_box((sx * 4.78, ymid, cz_mid - 0.03), (0.28, (cy1 - cy0) - 1.30, 0.09), bn, MAT_CAVITY, bevel=0.008)

        # Solid lower tapered trapezoidal cradle core (recessed behind outer carved panel for wall thickness)
        pts_cr_bot = [
            (sx * 3.26, cy0 + 2.25, cz_bot), (sx * 3.92, cy0 + 2.25, cz_bot),
            (sx * 3.92, cy1 - 2.25, cz_bot), (sx * 3.26, cy1 - 2.25, cz_bot),
            (sx * 3.28, cy0 + 0.65, cz_mid + 0.02), (sx * 4.44, cy0 + 0.65, cz_mid + 0.02),
            (sx * 4.44, cy1 - 0.65, cz_mid + 0.02), (sx * 3.28, cy1 - 0.65, cz_mid + 0.02),
        ]
        pc.add_frustum_8(
            _mirror_frustum(pts_cr_bot, sx), bn, MAT_CRADLE,
            bevel=0.050, uv_mode="planar_yz", uv_params=uv_cradle,
        )

        # Center outer apron panel with 3 genuinely carved deep dark vertical vent slots (33813.webp!)
        ap_y0, ap_y1 = cy0 + 2.25, cy1 - 2.25  # -0.69 .. +7.69 (center = 3.50)
        ap_z0, ap_z1 = cz_bot + 0.08, cz_mid - 0.04
        cradle_holes = [
            (0.262, 0.344, 0.16, 0.84, "rect"),
            (0.458, 0.542, 0.16, 0.84, "rect"),
            (0.656, 0.738, 0.16, 0.84, "rect"),
        ]
        _add_cutout_panel(
            pc, sx, ap_y0, ap_y1, ap_z0, ap_z1,
            4.28, 4.82, bn, MAT_CRADLE, MAT_CAVITY, cradle_holes, uv_cradle,
            depth=0.38, holes_in_global_uv=False,
        )
        # Internal recessed dark baffle vanes inside the 3 vertical cradle vent slots
        cr_ang = math.atan2(4.82 - 4.28, ap_z1 - ap_z0)
        for u0_h, u1_h, _, _, _ in cradle_holes:
            sy_slot = ap_y0 + 0.5 * (u0_h + u1_h) * (ap_y1 - ap_y0)
            pc.add_box(
                (sx * 4.38, sy_slot, 0.5 * (ap_z0 + ap_z1)),
                (0.16, 0.10, (ap_z1 - ap_z0) * 0.62),
                bn, MAT_MECH, bevel=0.010, rot_euler=(0.0, sx * cr_ang, 0.0),
            )

        # Tapered front & rear trapezoidal outer wing cheeks of the lower cradle apron
        for wing_s, wy0_t, wy1_t, wy_b in (
            (-1.0, cy0 + 0.65, ap_y0, ap_y0),
            ( 1.0, ap_y1, cy1 - 0.65, ap_y1),
        ):
            y_b0 = wy_b if wing_s < 0.0 else wy_b - 0.12
            y_b1 = wy_b + 0.12 if wing_s < 0.0 else wy_b
            pts_w = [
                (sx * 3.90, y_b0, cz_bot + 0.06), (sx * 4.28, y_b0, cz_bot + 0.06),
                (sx * 4.28, y_b1, cz_bot + 0.06), (sx * 3.90, y_b1, cz_bot + 0.06),
                (sx * 4.42, wy0_t, cz_mid - 0.02), (sx * 4.82, wy0_t, cz_mid - 0.02),
                (sx * 4.82, wy1_t, cz_mid - 0.02), (sx * 4.42, wy1_t, cz_mid - 0.02),
            ]
            pc.add_frustum_8(
                _mirror_frustum(pts_w, sx), bn, MAT_CRADLE,
                bevel=0.036, uv_mode="planar_yz", uv_params=uv_cradle,
            )

        # Twin Recessed Side Cooling Louver Triplets flanking the 3 central vertical slots (33813.webp!)
        for side_s, base_y in ((-1.0, ymid - 2.92), (1.0, ymid + 2.92)):
            for ri in range(3):
                rz = cz_bot + 0.34 + ri * 0.34
                t_r = (rz - ap_z0) / max(1e-4, ap_z1 - ap_z0)
                rx = 4.28 + t_r * (4.82 - 4.28)
                l_len = 1.48 + ri * 0.24
                y_shift = side_s * (ri * 0.12)
                # Raised beveled cradle louver bar
                pc.add_box(
                    (sx * (rx + 0.045), base_y + y_shift, rz + 0.03),
                    (0.13, l_len, 0.13),
                    bn, MAT_CRADLE, bevel=0.024,
                    rot_euler=(0.0, sx * cr_ang, 0.0), uv_mode="planar_yz", uv_params=uv_cradle,
                )
                # Deep dark cooling shadow recess tucked directly beneath each louver bar
                pc.add_box(
                    (sx * (rx + 0.012), base_y + y_shift, rz - 0.068),
                    (0.10, l_len - 0.12, 0.065),
                    bn, MAT_CAVITY, bevel=0.006, rot_euler=(0.0, sx * cr_ang, 0.0),
                )

        # Heavy beveled lower cradle bumper flange & underside structural tie brackets
        pc.add_box(
            (sx * 4.10, ymid, cz_bot + 0.07), (0.44, (ap_y1 - ap_y0) + 0.16, 0.16),
            bn, MAT_CRADLE, bevel=0.028, uv_mode="planar_yz", uv_params=uv_cradle,
        )
        for by_br in (0.15, 2.35, 4.65, 6.85):
            pc.add_box((sx * 3.68, by_br, cz_bot + 0.22), (0.86, 0.26, 0.24), bn, MAT_ARMOR_DARK, bevel=0.020)
