import bmesh
import math
from mathutils import Vector, Matrix

from atact_v6_common import (
    PartCollector,
    MAT_ARMOR,
    MAT_MECH,
    MAT_VISOR,
    MAT_ARMOR_DARK,
    MAT_CAVITY,
    NECK_PIVOT_W,
    HEAD_REST_PITCH,
    CHEEK_GUN_X,
    CHEEK_GUN_Y,
    CHEEK_GUN_Z,
    BARREL_TIP_LEN,
)

# Omega Squadrons - Rogue One AT-ACT v6 AAA Sculptor
# Module: ILM Armored Cockpit Head, Pleated Accordion Neck & Taim & Bak MS-2 Cheek Cannons
# Strictly 7-bit ASCII.
#
# Coordinate convention (horizontal posed head space before -HEAD_REST_PITCH transform):
#   Z-up, -Y forward, X symmetric (-X -> atat_side_gun_l, +X -> atat_side_gun_r)
#   Neck pivot: NECK_PIVOT_W = (0.0, -10.20, 33.05)
#   Head span:  Y = -19.85 (snout beak) .. -11.35 (rear roof), neck bellows Y = -11.60 .. -8.80
#   Height:     Z = 29.85 (chin radiator bottom) .. 35.95 (comms aerial tip)
#   Width:      +/-3.25 (rear cab hip) tapering cleanly to +/-2.15 (front snout cheeks)
#   MS-2 Guns:  pivot (+/-3.18, -15.75, 31.75), exact muzzle face at Y = -15.75 - 7.00 = -22.7500


# ---------------------------------------------------------------------------
# Local Hard-Surface BMesh Sculpting Helpers
# ---------------------------------------------------------------------------

def _add_lofted_shell(
    pc: PartCollector,
    stations,
    bone_name,
    mat_idx=MAT_ARMOR,
    bevel=0.05,
    bevel_segs=2,
    smooth_angle_deg=36.0,
    cap_start=True,
    cap_end=True,
):
    """Build a watertight multi-station faceted armor shell with clean edge bevels."""
    bm = bmesh.new()
    rings = []
    n_pts = len(stations[0])
    for st in stations:
        rings.append([bm.verts.new(Vector(p)) for p in st])

    for si in range(len(rings) - 1):
        r0 = rings[si]
        r1 = rings[si + 1]
        for i in range(n_pts):
            j = (i + 1) % n_pts
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))

    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    if cap_end:
        bm.faces.new(list(rings[-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0.003:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=bevel_segs,
            affect="EDGES",
            clamp_overlap=True,
        )
    pc.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=smooth_angle_deg)


def _add_box_on_frame(
    pc: PartCollector,
    center,
    ex,
    ey,
    ez,
    size,
    bone_name,
    mat_idx=MAT_ARMOR,
    bevel=0.02,
    bevel_segs=1,
    smooth_angle_deg=38.0,
):
    """Place a beveled box aligned to an explicit orthonormal right-handed 3D frame."""
    u = Vector(ex).normalized()
    v = Vector(ey).normalized()
    w = u.cross(v)
    if w.length < 1e-6:
        return
    w.normalize()
    if w.dot(Vector(ez)) < 0.0:
        v = -v
        w = u.cross(v).normalized()
    else:
        v = w.cross(u).normalized()

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)), verts=bm.verts)
    if bevel > 0.0:
        b = min(bevel, min(sx, sy, sz) * 0.34)
        if b > 0.002:
            bmesh.ops.bevel(
                bm,
                geom=list(bm.edges),
                offset=b,
                segments=bevel_segs,
                affect="EDGES",
                clamp_overlap=True,
            )

    rot = Matrix((
        (u.x, v.x, w.x, 0.0),
        (u.y, v.y, w.y, 0.0),
        (u.z, v.z, w.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    m = Matrix.Translation(Vector(center)) @ rot
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    pc.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=smooth_angle_deg)


def _add_tapered_x_cyl(
    pc: PartCollector,
    center,
    r_inboard,
    r_outboard,
    depth,
    sx,
    bone_name,
    mat_idx=MAT_ARMOR,
    segs=36,
    bevel=0.03,
    bevel_segs=1,
):
    """Mirror-safe tapered X-axis cylinder where r_inboard is closer to X=0."""
    if sx > 0.0:
        r1, r2 = r_inboard, r_outboard
    else:
        r1, r2 = r_outboard, r_inboard
    pc.add_cyl(
        center,
        r1,
        r2,
        depth,
        "X",
        bone_name,
        mat_idx,
        segs=max(24, segs),
        bevel=bevel,
        bevel_segs=bevel_segs,
        uv_mode="cyl_x",
    )


def _add_split_turret_dome(
    pc: PartCollector,
    center,
    radius,
    depth_scale,
    sx,
    bone_name,
    u_segs=32,
    v_low_segs=14,
    v_hi_segs=16,
    split_tilt_deg=38.0,
    v_split_frac=0.45,
):
    """Sculpt the iconic ILM Rogue One two-tone diagonally split cheek turret hemisphere."""
    cx, cy, cz = center
    sa = math.sin(math.radians(split_tilt_deg))
    ca = math.cos(math.radians(split_tilt_deg))
    v_split = v_split_frac * math.pi
    v_gap = 0.018 * math.pi

    def _dome_pt(u_ang, v_ang, r_scale=1.0, ds_scale=1.0):
        r_eff = radius * r_scale
        ds_eff = depth_scale * ds_scale
        p = r_eff * math.sin(u_ang)
        r_sl = r_eff * math.cos(u_ang)
        q = -r_sl * math.cos(v_ang)
        lx = r_sl * math.sin(v_ang) * ds_eff
        ly = p * ca + q * sa
        lz = -p * sa + q * ca
        return Vector((cx + sx * lx, cy + ly, cz + lz))

    def _emit_lune(v0, v1, nv, mat_idx, r_scale=1.0, ds_scale=1.0, cap_back=True):
        bm = bmesh.new()
        us = [-math.pi * 0.5 + (i / float(u_segs)) * math.pi for i in range(u_segs + 1)]
        vs = [v0 + (j / float(nv)) * (v1 - v0) for j in range(nv + 1)]

        pole_neg = bm.verts.new(_dome_pt(-math.pi * 0.5, 0.5 * (v0 + v1), r_scale, ds_scale))
        pole_pos = bm.verts.new(_dome_pt(math.pi * 0.5, 0.5 * (v0 + v1), r_scale, ds_scale))

        grid = []
        for i in range(1, u_segs):
            row = [bm.verts.new(_dome_pt(us[i], vj, r_scale, ds_scale)) for vj in vs]
            grid.append(row)

        for j in range(nv):
            bm.faces.new((pole_neg, grid[0][j + 1], grid[0][j]))
        for i in range(len(grid) - 1):
            r_a = grid[i]
            r_b = grid[i + 1]
            for j in range(nv):
                bm.faces.new((r_a[j], r_a[j + 1], r_b[j + 1], r_b[j]))
        last_row = grid[-1]
        for j in range(nv):
            bm.faces.new((last_row[j], last_row[j + 1], pole_pos))

        if cap_back:
            center_base = bm.verts.new(Vector((cx, cy, cz)))
            for i in range(len(grid) - 1):
                bm.faces.new((center_base, grid[i][0], grid[i + 1][0]))
            bm.faces.new((center_base, pole_neg, grid[0][0]))
            bm.faces.new((center_base, grid[-1][0], pole_pos))
            for i in range(len(grid) - 1):
                bm.faces.new((center_base, grid[i + 1][-1], grid[i][-1]))
            bm.faces.new((center_base, grid[0][-1], pole_neg))
            bm.faces.new((center_base, pole_pos, grid[-1][-1]))

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        pc.add_bm(bm, bone_name, mat_idx, "cyl_x", {"center": Vector(center)}, smooth_angle_deg=52.0)

    _emit_lune(0.0, v_split - v_gap * 0.5, v_low_segs, MAT_ARMOR, r_scale=1.000, ds_scale=1.000)
    _emit_lune(
        v_split - v_gap * 1.15,
        v_split + v_gap * 1.15,
        3,
        MAT_CAVITY,
        r_scale=0.986,
        ds_scale=0.965,
        cap_back=True,
    )
    _emit_lune(v_split + v_gap * 0.5, math.pi, v_hi_segs, MAT_ARMOR_DARK, r_scale=1.006, ds_scale=1.015)

# ---------------------------------------------------------------------------
# 1. Heavy Pleated Accordion Neck Bellows & Hydraulic Conduits
# ---------------------------------------------------------------------------

def _build_pleated_neck(pc: PartCollector):
    bn = "atat_neckHead"
    nz = NECK_PIVOT_W.z  # 33.05

    # Deep dark inner articulated core tube extending back into hull pocket (Y = -12.00 .. -8.25)
    # Guarantees zero floating gap across all head yaw/pitch angles in Godot.
    pc.add_cyl(
        (0.0, -10.12, nz),
        1.60,
        1.64,
        3.75,
        "Y",
        bn,
        MAT_MECH,
        segs=36,
        bevel=0.03,
        uv_mode="box",
    )
    # Rounded rear ball-socket anchor seated inside hull neck pocket (Y = -8.70 .. -8.00)
    pc.add_dome((0.0, -8.70, nz), 1.72, 0.42, "+Y", bn, MAT_CAVITY, segs=36, rings=8)

    # Heavy beveled rear bulkhead collar flange where neck enters cockpit head (Y = -11.66)
    pc.add_ring((0.0, -11.66, nz), 2.12, 1.80, 0.34, "Y", bn, MAT_ARMOR_DARK, segs=40, bevel=0.03)
    pc.add_ring((0.0, -11.52, nz), 1.98, 1.74, 0.14, "Y", bn, MAT_CAVITY, segs=36, bevel=0.01)
    for bi in range(8):
        ang = (bi / 8.0) * math.tau + math.pi / 8.0
        bx = math.cos(ang) * 1.98
        bz = nz + math.sin(ang) * 1.98
        pc.add_cyl((bx, -11.78, bz), 0.085, 0.080, 0.14, "Y", bn, MAT_MECH, segs=24, bevel=0.01, uv_mode="box")

    # 10 alternating large/small beveled flex-bellows rings spanning cleanly Y = -11.60 .. -8.80
    # Radii r ~ 1.72 .. 1.98 with crisp MAT_CAVITY shadow grooves between every pleat.
    n_rings = 10
    y_start = -11.49
    y_step = 0.286
    for ri in range(n_rings):
        ry = y_start + ri * y_step
        t = ri / float(n_rings - 1)
        is_large = (ri % 2 == 0)
        if is_large:
            rad = 1.94 + 0.04 * t  # 1.94 .. 1.98
            depth = 0.195
            mat_r = MAT_MECH
            bev = 0.045
        else:
            rad = 1.74 + 0.04 * t  # 1.74 .. 1.78
            depth = 0.175
            mat_r = MAT_ARMOR_DARK
            bev = 0.036

        pc.add_cyl(
            (0.0, ry, nz),
            rad,
            rad,
            depth,
            "Y",
            bn,
            mat_r,
            segs=40,
            bevel=bev,
            bevel_segs=2,
            uv_mode="box",
        )
        if ri < n_rings - 1:
            pc.add_cyl(
                (0.0, ry + y_step * 0.5, nz),
                1.67 + 0.02 * t,
                1.67 + 0.02 * t,
                0.085,
                "Y",
                bn,
                MAT_CAVITY,
                segs=36,
                bevel=0.008,
                uv_mode="box",
            )

    # Twin underside armored neck hydraulic flex conduits + clevis brackets & clamp rings
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 0.94, -11.78, nz - 1.90), (0.34, 0.36, 0.32), bn, MAT_ARMOR_DARK, bevel=0.025)
        pc.add_cyl((sx * 0.94, -11.62, nz - 1.92), 0.16, 0.14, 0.22, "Y", bn, MAT_MECH, segs=24, bevel=0.015, uv_mode="box")

        p0 = (sx * 0.94, -11.58, nz - 1.92)
        p1 = (sx * 1.00, -10.62, nz - 2.04)
        p2 = (sx * 1.00, -9.66, nz - 2.02)
        p3 = (sx * 0.92, -8.62, nz - 1.86)
        pc.add_pipe_between(p0, p1, 0.115, 0.110, bn, MAT_MECH, segs=24, bevel=0.012)
        pc.add_pipe_between(p1, p2, 0.110, 0.110, bn, MAT_ARMOR_DARK, segs=24, bevel=0.012)
        pc.add_pipe_between(p2, p3, 0.110, 0.118, bn, MAT_MECH, segs=24, bevel=0.012)

        q0 = (sx * 0.62, -11.58, nz - 1.98)
        q1 = (sx * 0.64, -10.15, nz - 2.08)
        q2 = (sx * 0.60, -8.68, nz - 1.94)
        pc.add_pipe_between(q0, q1, 0.068, 0.068, bn, MAT_ARMOR_DARK, segs=24, bevel=0.008)
        pc.add_pipe_between(q1, q2, 0.068, 0.070, bn, MAT_ARMOR_DARK, segs=24, bevel=0.008)

        for cy_c, cz_c in ((-11.08, nz - 1.98), (-10.14, nz - 2.03), (-9.18, nz - 1.95)):
            pc.add_cyl((sx * 0.98, cy_c, cz_c), 0.145, 0.145, 0.16, "Y", bn, MAT_ARMOR_DARK, segs=24, bevel=0.015, uv_mode="box")
            pc.add_box((sx * 0.80, cy_c, cz_c + 0.04), (0.36, 0.12, 0.09), bn, MAT_MECH, bevel=0.010)

        pc.add_pipe_between(
            (sx * 0.58, -11.56, nz + 1.88),
            (sx * 0.56, -8.72, nz + 1.92),
            0.072,
            0.072,
            bn,
            MAT_ARMOR_DARK,
            segs=24,
            bevel=0.008,
        )


# ---------------------------------------------------------------------------
# 2. Sculpted Multi-Plane Rogue One Armored Cockpit Head Shell
# ---------------------------------------------------------------------------

def _build_head_shell_and_snout(pc: PartCollector):
    bn = "atat_neckHead"

    # --- 2A. Watertight Lofted Main Cockpit Hull (Rear Bulkhead -> Forehead/Visor Backwall) ---
    st_rear = [
        (-2.14, -11.35, 35.42), ( 2.14, -11.35, 35.42),
        ( 3.25, -11.62, 31.55), ( 2.38, -11.82, 30.65),
        (-2.38, -11.82, 30.65), (-3.25, -11.62, 31.55),
    ]
    st_mid = [
        (-2.04, -14.45, 34.92), ( 2.04, -14.45, 34.92),
        ( 3.08, -14.45, 31.18), ( 2.26, -14.45, 30.26),
        (-2.26, -14.45, 30.26), (-3.08, -14.45, 31.18),
    ]
    st_turret = [
        (-1.94, -15.75, 34.49), ( 1.94, -15.75, 34.49),
        ( 2.86, -15.75, 31.02), ( 2.12, -15.75, 30.18),
        (-2.12, -15.75, 30.18), (-2.86, -15.75, 31.02),
    ]
    st_fwd = [
        (-1.74, -18.88, 33.42), ( 1.74, -18.88, 33.42),
        ( 2.16, -18.88, 31.32), ( 1.74, -18.88, 30.22),
        (-1.74, -18.88, 30.22), (-2.16, -18.88, 31.32),
    ]
    _add_lofted_shell(pc, [st_rear, st_mid, st_turret, st_fwd], bn, MAT_ARMOR, bevel=0.055, bevel_segs=2)

    pts_rear_plate = [
        (-2.55, -11.78, 31.12), ( 2.55, -11.78, 31.12),
        ( 2.55, -11.46, 31.12), (-2.55, -11.46, 31.12),
        (-1.92, -11.52, 35.12), ( 1.92, -11.52, 35.12),
        ( 1.92, -11.24, 35.12), (-1.92, -11.24, 35.12),
    ]
    pc.add_frustum_8(pts_rear_plate, bn, MAT_ARMOR_DARK, bevel=0.035)

    # --- 2B. Dramatic Sloped Overhanging Brow Visor Hood & Deep Recessed Red Viewport ---
    pts_brow_hood = [
        (-1.74, -19.85, 32.84), ( 1.74, -19.85, 32.84),
        ( 1.88, -18.55, 33.18), (-1.88, -18.55, 33.18),
        (-1.72, -19.78, 33.10), ( 1.72, -19.78, 33.10),
        ( 1.92, -16.82, 34.11), (-1.92, -16.82, 34.11),
    ]
    pc.add_frustum_8(pts_brow_hood, bn, MAT_ARMOR, bevel=0.032, bevel_segs=2)

    brow_slope = math.atan2(34.11 - 33.10, 19.78 - 16.82)
    for sx in (-1.0, 1.0):
        # Flush tapered brow side-cheek pillars enclosing outer ends of the visor slot
        pts_wing = [
            (sx * 1.72, -19.56, 32.46), (sx * 1.87, -19.48, 32.46),
            (sx * 2.02, -18.68, 32.46), (sx * 1.78, -18.68, 32.46),
            (sx * 1.64, -19.74, 33.04), (sx * 1.74, -19.66, 33.04),
            (sx * 1.84, -18.68, 33.36), (sx * 1.70, -18.68, 33.36),
        ]
        if sx < 0.0:
            pts_wing = [pts_wing[1], pts_wing[0], pts_wing[3], pts_wing[2],
                        pts_wing[5], pts_wing[4], pts_wing[7], pts_wing[6]]
        pc.add_frustum_8(pts_wing, bn, MAT_ARMOR, bevel=0.020, bevel_segs=2)

        pc.add_box(
            (sx * 1.18, -19.34, 33.21),
            (0.42, 0.34, 0.095),
            bn,
            MAT_ARMOR_DARK,
            bevel=0.014,
            rot_euler=(brow_slope, 0.0, 0.0),
        )
        pc.add_box(
            (sx * 1.18, -19.46, 33.18),
            (0.28, 0.10, 0.055),
            bn,
            MAT_CAVITY,
            bevel=0.005,
            rot_euler=(brow_slope, 0.0, 0.0),
        )

    pc.add_box((0.0, -19.66, 32.88), (0.44, 0.16, 0.065), bn, MAT_MECH, bevel=0.008)

    # Deep dark recessed shadow visor slot (MAT_CAVITY) + armored sill ledge
    pc.add_box((0.0, -19.12, 32.68), (3.56, 0.76, 0.42), bn, MAT_CAVITY, bevel=0.01)
    pc.add_box((0.0, -19.38, 32.48), (3.62, 0.48, 0.10), bn, MAT_ARMOR_DARK, bevel=0.014)

    # Glowing crimson-red armored viewport (MAT_VISOR) recessed cleanly inside shadow slot
    pc.add_box((0.0, -19.44, 32.68), (2.10, 0.16, 0.26), bn, MAT_VISOR, bevel=0.008)
    for sx in (-1.0, 1.0):
        pts_vw = [
            (sx * 1.02, -19.50, 32.55), (sx * 1.72, -19.30, 32.55),
            (sx * 1.72, -19.14, 32.55), (sx * 1.02, -19.34, 32.55),
            (sx * 1.02, -19.50, 32.81), (sx * 1.72, -19.30, 32.81),
            (sx * 1.72, -19.14, 32.81), (sx * 1.02, -19.34, 32.81),
        ]
        if sx < 0.0:
            pts_vw = [pts_vw[1], pts_vw[0], pts_vw[3], pts_vw[2],
                      pts_vw[5], pts_vw[4], pts_vw[7], pts_vw[6]]
        pc.add_frustum_8(pts_vw, bn, MAT_VISOR, bevel=0.006)

    # 2 fine vertical structural window mullions (MAT_MECH) breaking the viewport into 3 crisp panes
    for sx in (-1.0, 1.0):
        pc.add_box(
            (sx * 0.66, -19.48, 32.68),
            (0.072, 0.16, 0.40),
            bn,
            MAT_MECH,
            bevel=0.008,
            rot_euler=(0.18, 0.0, 0.0),
        )
        pc.add_box(
            (sx * 1.70, -19.26, 32.68),
            (0.075, 0.16, 0.38),
            bn,
            MAT_ARMOR_DARK,
            bevel=0.008,
            rot_euler=(0.14, 0.0, sx * 0.24),
        )

    # --- 2C. Multi-Faceted Trapezoidal Front Snout & Twin Chin Armor Modules ---
    pts_snout_up = [
        (-2.06, -19.85, 31.54), ( 2.06, -19.85, 31.54),
        ( 2.15, -18.75, 31.54), (-2.15, -18.75, 31.54),
        (-1.84, -19.56, 32.48), ( 1.84, -19.56, 32.48),
        ( 2.00, -18.68, 32.48), (-2.00, -18.68, 32.48),
    ]
    pc.add_frustum_8(pts_snout_up, bn, MAT_ARMOR, bevel=0.038, bevel_segs=2)

    up_slope = math.atan2(19.85 - 19.56, 32.48 - 31.54)
    pc.add_box((0.0, -19.70, 32.01), (2.44, 0.08, 0.56), bn, MAT_ARMOR, bevel=0.018, rot_euler=(-up_slope, 0.0, 0.0))
    pc.add_box((0.0, -19.52, 32.45), (3.24, 0.14, 0.055), bn, MAT_CAVITY, bevel=0.005, rot_euler=(-up_slope, 0.0, 0.0))

    pts_snout_lo = [
        (-1.76, -19.24, 30.20), ( 1.76, -19.24, 30.20),
        ( 1.92, -18.42, 30.20), (-1.92, -18.42, 30.20),
        (-2.06, -19.85, 31.54), ( 2.06, -19.85, 31.54),
        ( 2.15, -18.75, 31.54), (-2.15, -18.75, 31.54),
    ]
    pc.add_frustum_8(pts_snout_lo, bn, MAT_ARMOR, bevel=0.038, bevel_segs=2)

    chin_p0 = Vector((0.0, -19.24, 30.20))
    chin_p1 = Vector((0.0, -19.85, 31.54))
    chin_tv = (chin_p1 - chin_p0).normalized()
    chin_tu = Vector((1.0, 0.0, 0.0))
    chin_n = chin_tu.cross(chin_tv).normalized()

    def _chin_pt(x, t, out=0.0):
        base = chin_p0.lerp(chin_p1, t)
        return Vector((x, base.y, base.z)) + chin_n * out

    _add_box_on_frame(
        pc, _chin_pt(0.0, 0.44, 0.025), chin_tu, chin_tv, chin_n,
        (1.66, 0.94, 0.07), bn, MAT_ARMOR_DARK, bevel=0.015,
    )
    for sx in (-1.0, 1.0):
        _add_box_on_frame(
            pc, _chin_pt(sx * 0.40, 0.44, 0.085), chin_tu, chin_tv, chin_n,
            (0.73, 0.84, 0.11), bn, MAT_ARMOR, bevel=0.022, bevel_segs=2,
        )
        _add_box_on_frame(
            pc, _chin_pt(sx * 0.40, 0.44, 0.135), chin_tu, chin_tv, chin_n,
            (0.54, 0.62, 0.025), bn, MAT_ARMOR_DARK, bevel=0.008,
        )
        _add_box_on_frame(
            pc, _chin_pt(sx * 0.24, 0.25, 0.145), chin_tu, chin_tv, chin_n,
            (0.14, 0.14, 0.03), bn, MAT_CAVITY, bevel=0.005,
        )
    _add_box_on_frame(
        pc, _chin_pt(0.0, 0.44, 0.115), chin_tu, chin_tv, chin_n,
        (0.055, 0.86, 0.08), bn, MAT_CAVITY, bevel=0.005,
    )
    _add_box_on_frame(
        pc, _chin_pt(0.0, 0.86, 0.065), chin_tu, chin_tv, chin_n,
        (0.96, 0.22, 0.10), bn, MAT_ARMOR_DARK, bevel=0.016,
    )
    _add_box_on_frame(
        pc, _chin_pt(0.0, 0.86, 0.105), chin_tu, chin_tv, chin_n,
        (0.42, 0.09, 0.04), bn, MAT_CAVITY, bevel=0.005,
    )

    for sx in (-1.0, 1.0):
        _add_box_on_frame(
            pc, _chin_pt(sx * 1.24, 0.46, 0.035), chin_tu, chin_tv, chin_n,
            (0.48, 0.58, 0.07), bn, MAT_ARMOR_DARK, bevel=0.014,
        )
        _add_box_on_frame(
            pc, _chin_pt(sx * 1.24, 0.46, 0.055), chin_tu, chin_tv, chin_n,
            (0.36, 0.46, 0.06), bn, MAT_CAVITY, bevel=0.006,
        )
        for vi in (-1, 0, 1):
            _add_box_on_frame(
                pc, _chin_pt(sx * 1.24, 0.46 + vi * 0.105, 0.082), chin_tu, chin_tv, chin_n,
                (0.34, 0.052, 0.045), bn, MAT_ARMOR, bevel=0.008,
            )

        pts_cheek_fl = [
            (sx * 1.58, -19.26, 30.22), (sx * 1.78, -19.16, 30.22),
            (sx * 1.78, -18.65, 30.22), (sx * 1.56, -18.65, 30.22),
            (sx * 1.86, -19.82, 31.52), (sx * 2.08, -19.74, 31.52),
            (sx * 2.14, -18.82, 31.34), (sx * 1.86, -18.82, 31.34),
        ]
        if sx < 0.0:
            pts_cheek_fl = [pts_cheek_fl[1], pts_cheek_fl[0], pts_cheek_fl[3], pts_cheek_fl[2],
                            pts_cheek_fl[5], pts_cheek_fl[4], pts_cheek_fl[7], pts_cheek_fl[6]]
        pc.add_frustum_8(pts_cheek_fl, bn, MAT_ARMOR, bevel=0.025, bevel_segs=2)

    # --- 2D. Stepped Armored Underside Chin Radiator Block with 6 Vertical Cooling Fins ---
    pts_chin_rad = [
        (-1.32, -18.88, 29.85), ( 1.32, -18.88, 29.85),
        ( 1.44, -16.82, 29.85), (-1.44, -16.82, 29.85),
        (-1.46, -19.12, 30.24), ( 1.46, -19.12, 30.24),
        ( 1.56, -16.72, 30.24), (-1.56, -16.72, 30.24),
    ]
    pc.add_frustum_8(pts_chin_rad, bn, MAT_ARMOR, bevel=0.032, bevel_segs=2)

    rad_ang = math.atan2(19.12 - 18.88, 30.24 - 29.85)
    pc.add_box((0.0, -19.01, 30.05), (2.18, 0.24, 0.36), bn, MAT_ARMOR_DARK, bevel=0.018, rot_euler=(rad_ang, 0.0, 0.0))
    pc.add_box((0.0, -19.04, 30.05), (1.96, 0.22, 0.32), bn, MAT_CAVITY, bevel=0.008, rot_euler=(rad_ang, 0.0, 0.0))

    for fi in range(6):
        fx = -0.75 + fi * 0.30
        pc.add_box(
            (fx, -19.06, 30.045),
            (0.088, 0.32, 0.35),
            bn,
            MAT_ARMOR,
            bevel=0.012,
            rot_euler=(rad_ang, 0.0, 0.0),
        )
        pc.add_box((fx, -18.22, 29.87), (0.082, 1.38, 0.065), bn, MAT_ARMOR_DARK, bevel=0.008)

    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.52, -18.08, 30.06), (0.38, 1.48, 0.24), bn, MAT_ARMOR_DARK, bevel=0.022)

    belly_slope = math.atan2(30.65 - 30.18, 15.75 - 11.82)
    pc.add_box((0.0, -14.35, 30.36), (2.96, 3.85, 0.16), bn, MAT_ARMOR_DARK, bevel=0.028, rot_euler=(belly_slope, 0.0, 0.0))
    pc.add_box((0.0, -14.55, 30.29), (2.14, 2.38, 0.09), bn, MAT_ARMOR, bevel=0.018, rot_euler=(belly_slope, 0.0, 0.0))
    for ri in (-1, 0, 1):
        ry_b = -14.55 + ri * 0.88
        rz_b = 30.27 + (ry_b - (-14.55)) * math.tan(belly_slope)
        pc.add_box((0.0, ry_b, rz_b), (2.68, 0.16, 0.12), bn, MAT_ARMOR_DARK, bevel=0.014, rot_euler=(belly_slope, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 0.82, -12.75, 30.48), (0.52, 0.56, 0.08), bn, MAT_CAVITY, bevel=0.008, rot_euler=(belly_slope, 0.0, 0.0))

# ---------------------------------------------------------------------------
# 3. Side Cab Architecture, 5 Emergency Ladder Rungs & Lower Jaw Louvers
# ---------------------------------------------------------------------------

def _build_side_cab_and_jaw_details(pc: PartCollector):
    bn = "atat_neckHead"

    p0_bot = Vector((3.25, -11.62, 31.55))
    p0_top = Vector((2.14, -11.35, 35.42))
    p1_bot = Vector((3.08, -14.45, 31.18))
    p1_top = Vector((2.04, -14.45, 34.92))

    j0_hi = Vector((3.10, -13.75, 31.26))
    j0_lo = Vector((2.28, -13.75, 30.35))
    j1_hi = Vector((2.64, -16.95, 31.08))
    j1_lo = Vector((2.04, -16.95, 30.16))

    for sx in (-1.0, 1.0):
        def _mirror(v):
            return Vector((sx * v.x, v.y, v.z))

        def _side_frame(u, v):
            a0 = _mirror(p0_bot).lerp(_mirror(p0_top), v)
            a1 = _mirror(p1_bot).lerp(_mirror(p1_top), v)
            pt = a0.lerp(a1, u)
            b0 = _mirror(p0_bot).lerp(_mirror(p1_bot), u)
            b1 = _mirror(p0_top).lerp(_mirror(p1_top), u)
            t_fwd = (a1 - a0).normalized()
            t_up = (b1 - b0).normalized()
            n_out = t_up.cross(t_fwd).normalized()
            if n_out.x * sx < 0.0:
                n_out = -n_out
            return pt, t_fwd, t_up, n_out

        # --- 3A. Faceted Side Armor Plates & Recessed Panel Bands ---
        pt, tf, tu, no = _side_frame(0.64, 0.74)
        _add_box_on_frame(pc, pt + no * 0.045, tf, tu, no, (1.68, 1.38, 0.11), bn, MAT_ARMOR, bevel=0.025, bevel_segs=2)

        pt, tf, tu, no = _side_frame(0.64, 0.49)
        _add_box_on_frame(pc, pt + no * 0.025, tf, tu, no, (1.76, 0.36, 0.07), bn, MAT_ARMOR_DARK, bevel=0.012)

        pt, tf, tu, no = _side_frame(0.64, 0.25)
        _add_box_on_frame(pc, pt + no * 0.038, tf, tu, no, (1.68, 1.24, 0.095), bn, MAT_ARMOR, bevel=0.022, bevel_segs=2)

        pt, tf, tu, no = _side_frame(0.95, 0.50)
        _add_box_on_frame(pc, pt + no * 0.065, tf, tu, no, (0.24, 3.42, 0.14), bn, MAT_ARMOR, bevel=0.020)

        pt, tf, tu, no = _side_frame(0.04, 0.50)
        _add_box_on_frame(pc, pt + no * 0.045, tf, tu, no, (0.22, 3.48, 0.10), bn, MAT_ARMOR_DARK, bevel=0.018)

        # --- 3B. Side Rear Recessed Pocket + 5 Crisp Cylindrical Emergency Ladder Rungs ---
        pt, tf, tu, no = _side_frame(0.21, 0.52)
        _add_box_on_frame(pc, pt + no * 0.032, tf, tu, no, (0.94, 3.12, 0.085), bn, MAT_ARMOR_DARK, bevel=0.016)
        _add_box_on_frame(pc, pt + no * 0.042, tf, tu, no, (0.78, 2.94, 0.060), bn, MAT_CAVITY, bevel=0.008)

        for li in range(5):
            v_rung = 0.20 + li * 0.16
            rp, rtf, rtu, rno = _side_frame(0.21, v_rung)

            _add_box_on_frame(pc, rp + rno * 0.052, rtf, rtu, rno, (0.68, 0.28, 0.055), bn, MAT_CAVITY, bevel=0.006)
            _add_box_on_frame(
                pc, rp + rtu * 0.15 + rno * 0.068, rtf, rtu, rno,
                (0.74, 0.065, 0.065), bn, MAT_ARMOR_DARK, bevel=0.010,
            )

            bar_a = rp - rtf * 0.30 + rno * 0.135
            bar_b = rp + rtf * 0.30 + rno * 0.135
            post_a0 = rp - rtf * 0.30 + rno * 0.010
            post_b0 = rp + rtf * 0.30 + rno * 0.010

            pc.add_pipe_between(bar_a, bar_b, 0.038, 0.038, bn, MAT_MECH, segs=24, bevel=0.009)
            pc.add_pipe_between(post_a0, bar_a, 0.036, 0.036, bn, MAT_MECH, segs=24, bevel=0.008)
            pc.add_pipe_between(post_b0, bar_b, 0.036, 0.036, bn, MAT_MECH, segs=24, bevel=0.008)
            _add_box_on_frame(pc, rp - rtf * 0.30 + rno * 0.065, rtf, rtu, rno, (0.09, 0.11, 0.045), bn, MAT_ARMOR_DARK, bevel=0.008)
            _add_box_on_frame(pc, rp + rtf * 0.30 + rno * 0.065, rtf, rtu, rno, (0.09, 0.11, 0.045), bn, MAT_ARMOR_DARK, bevel=0.008)

        # --- 3C. Small Armored Side Utility Boxes & Access Panels ---
        pt, tf, tu, no = _side_frame(0.62, 0.24)
        _add_box_on_frame(pc, pt + no * 0.12, tf, tu, no, (0.80, 0.66, 0.16), bn, MAT_ARMOR, bevel=0.024, bevel_segs=2)
        _add_box_on_frame(pc, pt + no * 0.19, tf, tu, no, (0.58, 0.46, 0.04), bn, MAT_ARMOR_DARK, bevel=0.010)
        _add_box_on_frame(pc, pt + tf * 0.12 + no * 0.205, tf, tu, no, (0.22, 0.22, 0.04), bn, MAT_CAVITY, bevel=0.006)
        for dz_c in (-0.18, 0.18):
            _add_box_on_frame(
                pc, pt - tf * 0.36 + tu * dz_c + no * 0.16, tf, tu, no,
                (0.10, 0.08, 0.07), bn, MAT_MECH, bevel=0.008,
            )

        pt, tf, tu, no = _side_frame(0.68, 0.72)
        _add_box_on_frame(pc, pt + no * 0.11, tf, tu, no, (0.52, 0.40, 0.11), bn, MAT_ARMOR_DARK, bevel=0.018)
        _add_box_on_frame(pc, pt + no * 0.155, tf, tu, no, (0.34, 0.09, 0.04), bn, MAT_CAVITY, bevel=0.005)

        # --- 3D. Stepped Lower-Side Radiator Louvers under Cheek Turret ---
        def _jaw_frame(u, v):
            a0 = _mirror(j0_lo).lerp(_mirror(j0_hi), v)
            a1 = _mirror(j1_lo).lerp(_mirror(j1_hi), v)
            pt_j = a0.lerp(a1, u)
            b0 = _mirror(j0_lo).lerp(_mirror(j1_lo), u)
            b1 = _mirror(j0_hi).lerp(_mirror(j1_hi), u)
            t_fwd = (a1 - a0).normalized()
            t_up = (b1 - b0).normalized()
            n_out = t_up.cross(t_fwd).normalized()
            if n_out.x * sx < 0.0:
                n_out = -n_out
            return pt_j, t_fwd, t_up, n_out

        jp, jtf, jtu, jno = _jaw_frame(0.50, 0.50)
        _add_box_on_frame(pc, jp + jno * 0.035, jtf, jtu, jno, (3.08, 0.88, 0.09), bn, MAT_ARMOR_DARK, bevel=0.018)
        _add_box_on_frame(pc, jp + jno * 0.055, jtf, jtu, jno, (2.86, 0.70, 0.075), bn, MAT_CAVITY, bevel=0.008)

        for ji in range(5):
            u_j = 0.14 + ji * 0.18
            lp, ltf, ltu, lno = _jaw_frame(u_j, 0.50)
            _add_box_on_frame(
                pc, lp + lno * 0.105, ltf, ltu, lno,
                (0.24, 0.72, 0.12), bn, MAT_ARMOR, bevel=0.016, bevel_segs=1,
            )
            _add_box_on_frame(
                pc, lp + ltf * 0.13 + lno * 0.095, ltf, ltu, lno,
                (0.07, 0.68, 0.09), bn, MAT_ARMOR_DARK, bevel=0.008,
            )

        pts_aft_jaw = [
            (sx * 2.26, -13.70, 30.36), (sx * 2.38, -11.88, 30.66),
            (sx * 2.52, -11.88, 30.66), (sx * 2.42, -13.70, 30.36),
            (sx * 3.06, -13.70, 31.26), (sx * 3.22, -11.66, 31.54),
            (sx * 3.30, -11.66, 31.54), (sx * 3.14, -13.70, 31.26),
        ]
        if sx < 0.0:
            pts_aft_jaw = [pts_aft_jaw[1], pts_aft_jaw[0], pts_aft_jaw[3], pts_aft_jaw[2],
                           pts_aft_jaw[5], pts_aft_jaw[4], pts_aft_jaw[7], pts_aft_jaw[6]]
        pc.add_frustum_8(pts_aft_jaw, bn, MAT_ARMOR_DARK, bevel=0.022)


# ---------------------------------------------------------------------------
# 4. Detailed Cockpit Roof (Command Hatch, Dorsal Spine Ribs, Rangefinder, Aerial)
# ---------------------------------------------------------------------------

def _build_cockpit_roof(pc: PartCollector):
    bn = "atat_neckHead"

    rear_slope = math.atan2(35.42 - 34.92, 14.45 - 11.35)
    fwd_slope = math.atan2(34.92 - 33.14, 19.76 - 14.45)

    def _z_rear(y):
        t = (y - (-11.35)) / (-14.45 - (-11.35))
        return 35.42 + t * (34.92 - 35.42)

    def _z_fwd(y):
        t = (y - (-14.45)) / (-19.76 - (-14.45))
        return 34.92 + t * (33.14 - 34.92)

    # --- 4A. Recessed Armored Top Command Hatch with Raised Hinge Bars ---
    hy = -13.02
    hz = _z_rear(hy)
    pc.add_box((0.0, hy, hz + 0.07), (2.18, 1.98, 0.14), bn, MAT_ARMOR, bevel=0.030, bevel_segs=2, rot_euler=(rear_slope, 0.0, 0.0))
    pc.add_box((0.0, hy, hz + 0.115), (1.88, 1.68, 0.09), bn, MAT_CAVITY, bevel=0.010, rot_euler=(rear_slope, 0.0, 0.0))
    pc.add_box((0.0, hy, hz + 0.155), (1.68, 1.48, 0.10), bn, MAT_ARMOR_DARK, bevel=0.025, bevel_segs=2, rot_euler=(rear_slope, 0.0, 0.0))
    pc.add_box((0.0, hy, hz + 0.205), (1.02, 0.88, 0.045), bn, MAT_ARMOR, bevel=0.012, rot_euler=(rear_slope, 0.0, 0.0))
    pc.add_box((0.0, hy - 0.62, hz + 0.11), (0.42, 0.14, 0.07), bn, MAT_MECH, bevel=0.010, rot_euler=(rear_slope, 0.0, 0.0))

    for sx in (-1.0, 1.0):
        hx = sx * 0.56
        hy_hinge = hy + 0.78
        hz_hinge = _z_rear(hy_hinge) + 0.17
        pc.add_box((hx, hy_hinge, hz_hinge), (0.26, 0.34, 0.11), bn, MAT_ARMOR_DARK, bevel=0.014, rot_euler=(rear_slope, 0.0, 0.0))
        pc.add_cyl((hx, hy_hinge + 0.04, hz_hinge + 0.045), 0.048, 0.048, 0.34, "X", bn, MAT_MECH, segs=24, bevel=0.008)

    # --- 4B. Twin Parallel Chamfered Dorsal Spine Ribs ---
    for sx in (-1.0, 1.0):
        pts_rib_r = [
            (sx * 1.24, -14.48, _z_rear(-14.48) - 0.02), (sx * 1.66, -14.48, _z_rear(-14.48) - 0.02),
            (sx * 1.66, -11.52, _z_rear(-11.52) - 0.02), (sx * 1.24, -11.52, _z_rear(-11.52) - 0.02),
            (sx * 1.32, -14.40, _z_rear(-14.40) + 0.20), (sx * 1.56, -14.40, _z_rear(-14.40) + 0.20),
            (sx * 1.56, -11.60, _z_rear(-11.60) + 0.20), (sx * 1.32, -11.60, _z_rear(-11.60) + 0.20),
        ]
        if sx < 0.0:
            pts_rib_r = [pts_rib_r[1], pts_rib_r[0], pts_rib_r[3], pts_rib_r[2],
                         pts_rib_r[5], pts_rib_r[4], pts_rib_r[7], pts_rib_r[6]]
        pc.add_frustum_8(pts_rib_r, bn, MAT_ARMOR, bevel=0.024, bevel_segs=2)

        pts_rib_f = [
            (sx * 1.18, -17.55, _z_fwd(-17.55) - 0.02), (sx * 1.54, -17.55, _z_fwd(-17.55) - 0.02),
            (sx * 1.64, -14.52, _z_fwd(-14.52) - 0.02), (sx * 1.24, -14.52, _z_fwd(-14.52) - 0.02),
            (sx * 1.24, -17.45, _z_fwd(-17.45) + 0.14), (sx * 1.46, -17.45, _z_fwd(-17.45) + 0.14),
            (sx * 1.54, -14.58, _z_fwd(-14.58) + 0.18), (sx * 1.32, -14.58, _z_fwd(-14.58) + 0.18),
        ]
        if sx < 0.0:
            pts_rib_f = [pts_rib_f[1], pts_rib_f[0], pts_rib_f[3], pts_rib_f[2],
                         pts_rib_f[5], pts_rib_f[4], pts_rib_f[7], pts_rib_f[6]]
        pc.add_frustum_8(pts_rib_f, bn, MAT_ARMOR, bevel=0.022, bevel_segs=2)

    y_gl = -16.15
    pc.add_box(
        (0.0, y_gl, _z_fwd(y_gl) + 0.045),
        (2.14, 2.65, 0.11),
        bn,
        MAT_ARMOR,
        bevel=0.026,
        bevel_segs=2,
        rot_euler=(fwd_slope, 0.0, 0.0),
    )
    pc.add_box((0.0, -14.95, _z_fwd(-14.95) + 0.09), (1.68, 0.16, 0.07), bn, MAT_CAVITY, bevel=0.008, rot_euler=(fwd_slope, 0.0, 0.0))

    # --- 4C. Forward Optical Rangefinder Blister ---
    rf_y = -18.28
    rf_z = _z_fwd(rf_y)
    pc.add_box((0.0, rf_y, rf_z + 0.11), (1.06, 0.94, 0.22), bn, MAT_ARMOR, bevel=0.032, bevel_segs=2, rot_euler=(fwd_slope, 0.0, 0.0))
    pc.add_box((0.0, rf_y + 0.08, rf_z + 0.20), (0.82, 0.64, 0.09), bn, MAT_ARMOR_DARK, bevel=0.016, rot_euler=(fwd_slope, 0.0, 0.0))
    pc.add_box((0.0, rf_y - 0.44, rf_z - 0.03), (0.74, 0.14, 0.13), bn, MAT_CAVITY, bevel=0.006, rot_euler=(fwd_slope, 0.0, 0.0))
    pc.add_cyl((0.0, rf_y - 0.48, rf_z - 0.04), 0.055, 0.055, 0.08, "Y", bn, MAT_MECH, segs=24, bevel=0.006, uv_mode="box")
    for vi in range(4):
        vy = rf_y - 0.12 + vi * 0.14
        vz = _z_fwd(vy) + 0.222
        pc.add_box((0.0, vy, vz), (0.64, 0.048, 0.032), bn, MAT_CAVITY, bevel=0.004, rot_euler=(fwd_slope, 0.0, 0.0))

    # --- 4D. Low-Profile Comms Aerial Stub (exact top Z = 35.95) ---
    ant_x, ant_y = 1.44, -11.96
    ant_z = _z_rear(ant_y) + 0.19
    pc.add_cyl((ant_x, ant_y, ant_z + 0.04), 0.17, 0.14, 0.10, "Z", bn, MAT_ARMOR_DARK, segs=24, bevel=0.015)
    pc.add_cyl((ant_x, ant_y, ant_z + 0.11), 0.10, 0.08, 0.08, "Z", bn, MAT_MECH, segs=24, bevel=0.010)
    p_ant0 = (ant_x, ant_y, ant_z + 0.14)
    p_ant1 = (ant_x, ant_y + 0.16, 35.95)
    pc.add_pipe_between(p_ant0, p_ant1, 0.042, 0.018, bn, MAT_MECH, segs=24, bevel=0.005)
    pc.add_cyl((ant_x, ant_y + 0.16, 35.935), 0.028, 0.022, 0.03, "Z", bn, MAT_ARMOR_DARK, segs=24, bevel=0.004)

    tr_y = -12.02
    tr_z = _z_rear(tr_y) + 0.19
    pc.add_cyl((-1.44, tr_y, tr_z + 0.04), 0.16, 0.13, 0.09, "Z", bn, MAT_ARMOR_DARK, segs=24, bevel=0.015)
    pc.add_cyl((-1.44, tr_y, tr_z + 0.09), 0.085, 0.075, 0.05, "Z", bn, MAT_MECH, segs=24, bevel=0.008)

# ---------------------------------------------------------------------------
# 5. Hero Taim & Bak MS-2 Heavy Cheek Laser Cannons & Swivel Turret Drums
# ---------------------------------------------------------------------------

def _build_cheek_turrets_and_ms2_cannons(pc: PartCollector):
    bn_head = "atat_neckHead"
    gy = CHEEK_GUN_Y  # -15.75
    gz = CHEEK_GUN_Z  #  31.75

    # Bone convention from reference_v5.py: -X -> atat_side_gun_l, +X -> atat_side_gun_r
    for sx, gun_bn in ((-1.0, "atat_side_gun_l"), (1.0, "atat_side_gun_r")):
        gx = sx * CHEEK_GUN_X  # +/-3.18

        # --- 5A. Head-Mounted Stepped Circular Mounting Collar & Blister Fairing ---
        _add_tapered_x_cyl(
            pc, (sx * 2.52, gy, gz), 1.38, 1.27, 0.72, sx,
            bn_head, MAT_ARMOR, segs=40, bevel=0.04, bevel_segs=2,
        )
        pc.add_ring((sx * 2.86, gy, gz), 1.26, 1.12, 0.22, "X", bn_head, MAT_ARMOR_DARK, segs=40, bevel=0.024)
        pc.add_ring((sx * 2.91, gy, gz), 1.14, 1.00, 0.18, "X", bn_head, MAT_CAVITY, segs=36, bevel=0.010)
        pc.add_ring((sx * 2.95, gy, gz), 1.09, 0.96, 0.14, "X", bn_head, MAT_MECH, segs=36, bevel=0.015)

        # --- 5B. Swivel Cheek Turret Drum & Split Hemispherical Armored Dome ---
        _add_tapered_x_cyl(
            pc, (sx * 2.96, gy, gz), 1.07, 1.06, 0.22, sx,
            gun_bn, MAT_ARMOR_DARK, segs=40, bevel=0.022, bevel_segs=2,
        )
        pc.add_ring((sx * 3.01, gy, gz), 1.065, 1.01, 0.055, "X", gun_bn, MAT_CAVITY, segs=40, bevel=0.006)

        _add_split_turret_dome(
            pc,
            (sx * 3.01, gy, gz),
            radius=1.06,
            depth_scale=0.54,
            sx=sx,
            bone_name=gun_bn,
        )

        # Sleek contoured cannon breech cradle & lower optic fairing hugging dome front curve
        pc.add_cyl((gx, gy - 0.72, gz), 0.295, 0.265, 0.42, "Y", gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.030, bevel_segs=2, uv_mode="box")
        pc.add_box((gx, gy - 0.76, gz - 0.16), (0.34, 0.40, 0.38), gun_bn, MAT_ARMOR_DARK, bevel=0.042, bevel_segs=2)
        pc.add_cyl((gx + sx * 0.16, gy - 0.72, gz), 0.105, 0.095, 0.07, "X", gun_bn, MAT_MECH, segs=24, bevel=0.010)

        # --- 5C. Recessed Circular Optical Target Pod with Glowing Crimson-Orange Target LED ---
        ox = gx + sx * 0.05
        oy = gy - 0.96
        oz = gz - 0.27
        pc.add_ring((ox, oy, oz), 0.165, 0.114, 0.14, "Y", gun_bn, MAT_ARMOR_DARK, segs=28, bevel=0.015)
        pc.add_cyl((ox, oy + 0.02, oz), 0.116, 0.116, 0.10, "Y", gun_bn, MAT_CAVITY, segs=24, bevel=0.005, uv_mode="box")
        pc.add_ring((ox, oy - 0.04, oz), 0.108, 0.070, 0.055, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.008)
        pc.add_dome((ox, oy - 0.035, oz), 0.068, 0.52, "-Y", gun_bn, MAT_VISOR, segs=24, rings=6)

        # --- 5D. Detailed Taim & Bak MS-2 Barrel Assembly (EXACT length BARREL_TIP_LEN = 7.00!) ---
        # Heavy stepped armored breech block & recoil collar (d = 0.66 .. 1.50)
        pc.add_cyl(
            (gx, gy - 0.96, gz), 0.265, 0.235, 0.58, "Y",
            gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.024, bevel_segs=2, uv_mode="box",
        )
        for rx_off in (-0.21, 0.21):
            pc.add_box((gx + rx_off, gy - 0.96, gz), (0.07, 0.46, 0.13), gun_bn, MAT_MECH, bevel=0.012)
        pc.add_cyl(
            (gx, gy - 1.36, gz), 0.252, 0.218, 0.26, "Y",
            gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.022, bevel_segs=2, uv_mode="box",
        )
        pc.add_cyl((gx, gy - 1.50, gz), 0.192, 0.192, 0.055, "Y", gun_bn, MAT_CAVITY, segs=28, bevel=0.006, uv_mode="box")

        # Cylindrical cooling shroud jacket with 4 machined cooling rings (d = 1.52 .. 2.74)
        pc.add_cyl(
            (gx, gy - 2.13, gz), 0.196, 0.184, 1.22, "Y",
            gun_bn, MAT_MECH, segs=32, bevel=0.018, uv_mode="box",
        )
        for ci in range(4):
            dc = 1.67 + ci * 0.28
            ring_mat = MAT_MECH if (ci % 2 == 0) else MAT_ARMOR_DARK
            pc.add_cyl(
                (gx, gy - dc, gz), 0.236, 0.236, 0.095, "Y",
                gun_bn, ring_mat, segs=32, bevel=0.015, bevel_segs=2, uv_mode="box",
            )
            if ci < 3:
                pc.add_cyl(
                    (gx, gy - (dc + 0.14), gz), 0.184, 0.184, 0.065, "Y",
                    gun_bn, MAT_CAVITY, segs=28, bevel=0.006, uv_mode="box",
                )
        for sz_r in (-1.0, 1.0):
            pc.add_box((gx, gy - 2.12, gz + sz_r * 0.198), (0.065, 1.12, 0.055), gun_bn, MAT_ARMOR_DARK, bevel=0.008)

        pc.add_cyl(
            (gx, gy - 2.87, gz), 0.188, 0.136, 0.30, "Y",
            gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.016, uv_mode="box",
        )

        # Slender medium-dark grey gunmetal tapered barrel (MAT_ARMOR_DARK, NOT pitch black!)
        pc.add_cyl(
            (gx, gy - 4.62, gz), 0.128, 0.096, 3.24, "Y",
            gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.010, uv_mode="box",
        )

        # Mid-barrel clamping collar & lock bands (d = 4.35 .. 4.79)
        pc.add_cyl(
            (gx, gy - 4.57, gz), 0.146, 0.140, 0.28, "Y",
            gun_bn, MAT_ARMOR, segs=32, bevel=0.014, uv_mode="box",
        )
        for d_lock in (4.39, 4.75):
            pc.add_cyl(
                (gx, gy - d_lock, gz), 0.156, 0.156, 0.065, "Y",
                gun_bn, MAT_MECH, segs=28, bevel=0.008, uv_mode="box",
            )
        for sz_l in (-1.0, 1.0):
            pc.add_box((gx, gy - 4.57, gz + sz_l * 0.144), (0.072, 0.22, 0.055), gun_bn, MAT_ARMOR_DARK, bevel=0.008)

        # Authentic flared slotted cylindrical muzzle flash-suppressor ending at EXACT gy - BARREL_TIP_LEN!
        d_tip = BARREL_TIP_LEN
        pc.add_cyl(
            (gx, gy - (d_tip - 0.67), gz), 0.110, 0.164, 0.22, "Y",
            gun_bn, MAT_ARMOR_DARK, segs=32, bevel=0.014, uv_mode="box",
        )
        pc.add_ring(
            (gx, gy - (d_tip - 0.33), gz), 0.120, 0.076, 0.58, "Y",
            gun_bn, MAT_CAVITY, segs=28, bevel=0.005,
        )
        pc.add_cyl(
            (gx, gy - (d_tip - 0.62), gz), 0.082, 0.082, 0.06, "Y",
            gun_bn, MAT_CAVITY, segs=24, bevel=0.004, uv_mode="box",
        )

        for ti in range(6):
            ang = (ti / 6.0) * math.tau + math.pi / 6.0
            ca = math.cos(ang)
            sa = math.sin(ang)
            r_tine = 0.144
            t_center = Vector((gx + ca * r_tine, gy - (d_tip - 0.365), gz + sa * r_tine))
            e_rad = Vector((ca, 0.0, sa))
            e_tan = Vector((-sa, 0.0, ca))
            e_fwd = Vector((0.0, -1.0, 0.0))
            _add_box_on_frame(
                pc, t_center, e_rad, e_tan, e_fwd,
                (0.044, 0.056, 0.45), gun_bn, MAT_ARMOR_DARK, bevel=0.006,
            )

        crown_depth = 0.170
        pc.add_ring(
            (gx, gy - (d_tip - crown_depth * 0.5), gz),
            0.170,
            0.092,
            crown_depth,
            "Y",
            gun_bn,
            MAT_ARMOR,
            segs=32,
            bevel=0.012,
        )
        pc.add_ring(
            (gx, gy - (d_tip - 0.085), gz),
            0.094,
            0.076,
            0.14,
            "Y",
            gun_bn,
            MAT_MECH,
            segs=28,
            bevel=0.004,
        )


# ---------------------------------------------------------------------------
# Public Module Entrypoint
# ---------------------------------------------------------------------------

def build_head_and_cheek_guns(pc: PartCollector):
    """Build the complete ILM Rogue One AT-ACT head, accordion neck & MS-2 cheek cannons."""
    _build_pleated_neck(pc)
    _build_head_shell_and_snout(pc)
    _build_side_cab_and_jaw_details(pc)
    _build_cockpit_roof(pc)
    _build_cheek_turrets_and_ms2_cannons(pc)

    # Mandatory rigging transform: apply -HEAD_REST_PITCH around +X through NECK_PIVOT_W
    # so scarif_walker.gd's +HEAD_REST_PITCH levels the head & cheek cannons perfectly.
    m_head_rest = (
        Matrix.Translation(NECK_PIVOT_W)
        @ Matrix.Rotation(-HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-NECK_PIVOT_W)
    )
    pc.transform_bone_parts(["atat_neckHead", "atat_side_gun_l", "atat_side_gun_r"], m_head_rest)