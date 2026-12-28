import bmesh
import math
from mathutils import Vector, Matrix

from atact_v6_common import (
    PartCollector,
    MAT_ARMOR,
    MAT_MECH,
    MAT_ARMOR_DARK,
    MAT_CAVITY,
    MAT_FOOT,
    LEG_SPECS,
    HIP_Z,
    KNEE_Z,
    ANKLE_Z,
    THIGH_DZ,
    SHIN_LEN,
)

# Omega Squadrons Rogue One AT-ACT v6 - Specialist Module 3:
# ILM Giraffe Legs, Multi-Ringed Hip & Knee Mechanical Hubs, Flanged I-Beam
# Girders with Twin Tensor-Field Waveguide Channels, Trapezoidal Twin-Cap
# Ankle Housings, Sculpted Wishbone Caliper Yokes, Diagonal Telescopic
# Hydraulic Stabilizer Pistons & Tall Stepped Bell Footpads with 4 Ground Spades.
# Strictly 7-bit ASCII.


def _add_tapered_bar(
    lpc: PartCollector,
    x0: float,
    x1: float,
    y0_bot: float,
    y1_bot: float,
    y0_top: float,
    y1_top: float,
    z_bot: float,
    z_top: float,
    bone_name: str,
    mat_idx: int,
    bevel: float = 0.016,
    bevel_segs: int = 1,
):
    """Build a manifold 8-vertex beveled frustum following any linear Y taper."""
    xa, xb = (x0, x1) if x0 < x1 else (x1, x0)
    yb0, yb1 = (y0_bot, y1_bot) if y0_bot < y1_bot else (y1_bot, y0_bot)
    yt0, yt1 = (y0_top, y1_top) if y0_top < y1_top else (y1_top, y0_top)
    zb, zt = (z_bot, z_top) if z_bot < z_top else (z_top, z_bot)
    pts = [
        (xa, yb0, zb),
        (xb, yb0, zb),
        (xb, yb1, zb),
        (xa, yb1, zb),
        (xa, yt0, zt),
        (xb, yt0, zt),
        (xb, yt1, zt),
        (xa, yt1, zt),
    ]
    lpc.add_frustum_8(pts, bone_name, mat_idx, bevel=bevel, bevel_segs=bevel_segs)


def _add_radial_seam_strip(
    f_pc: PartCollector,
    fx: float,
    ang_deg: float,
    r_bot: float,
    r_top: float,
    z_bot: float,
    z_top: float,
    protrude: float,
    embed: float,
    half_w: float,
    bone_name: str,
    mat_idx: int,
    bevel: float = 0.010,
):
    """Build a crisp flush-mounted beveled armor panel seam rib along a conical wall."""
    rad_a = math.radians(ang_deg)
    m = Matrix.Translation((fx, 0.0, 0.0)) @ Matrix.Rotation(rad_a, 4, "Z")
    pts = [
        (r_bot - embed, -half_w, z_bot),
        (r_bot + protrude, -half_w * 0.72, z_bot),
        (r_bot + protrude,  half_w * 0.72, z_bot),
        (r_bot - embed,  half_w, z_bot),
        (r_top - embed, -half_w * 0.90, z_top),
        (r_top + protrude, -half_w * 0.65, z_top),
        (r_top + protrude,  half_w * 0.65, z_top),
        (r_top - embed,  half_w * 0.90, z_top),
    ]
    bm = bmesh.new()
    vs = [bm.verts.new(Vector(p)) for p in pts]
    for fi in (
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ):
        bm.faces.new([vs[i] for i in fi])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0.002:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel,
            segments=1,
            affect="EDGES",
            clamp_overlap=True,
        )
    bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
    f_pc.add_bm(bm, bone_name, mat_idx)


def _add_waveguide_assembly(
    lpc: PartCollector,
    bone_name: str,
    lx: float,
    z_top: float,
    z_bot: float,
    y_face_top: float,
    y_face_bot: float,
    face_sign: float,
    half_x: float = 0.36,
    strap_ts=(0.30, 0.70),
    add_end_clamps: bool = True,
):
    """Sculpt twin parallel vertical tensor-field waveguide channels on a girder face."""
    span_z = abs(z_top - z_bot)
    if span_z < 0.60:
        return

    def _y_at(z_val: float) -> float:
        t = (z_top - z_val) / max(1e-5, (z_top - z_bot))
        return y_face_top + (y_face_bot - y_face_top) * t

    def _signed_band(y_base: float, d_in: float, d_out: float):
        return face_sign * (y_base + d_in), face_sign * (y_base + d_out)

    # 1. Deep recessed dark waveguide trough backing
    yb0, yb1 = _signed_band(y_face_bot, -0.07, 0.025)
    yt0, yt1 = _signed_band(y_face_top, -0.07, 0.025)
    _add_tapered_bar(
        lpc,
        lx - half_x + 0.03,
        lx + half_x - 0.03,
        yb0,
        yb1,
        yt0,
        yt1,
        z_bot + 0.04,
        z_top - 0.04,
        bone_name,
        MAT_CAVITY,
        bevel=0.008,
    )

    # 2. Protruding beveled left/right side border rails
    rail_w = 0.125
    for rx0, rx1 in (
        (lx - half_x - 0.01, lx - half_x + rail_w),
        (lx + half_x - rail_w, lx + half_x + 0.01),
    ):
        rb0, rb1 = _signed_band(y_face_bot, -0.04, 0.13)
        rt0, rt1 = _signed_band(y_face_top, -0.04, 0.13)
        _add_tapered_bar(
            lpc,
            rx0,
            rx1,
            rb0,
            rb1,
            rt0,
            rt1,
            z_bot + 0.02,
            z_top - 0.02,
            bone_name,
            MAT_ARMOR,
            bevel=0.018,
        )

    # 3. Central waveguide divider spine fin separating the twin channels
    fb0, fb1 = _signed_band(y_face_bot, -0.04, 0.12)
    ft0, ft1 = _signed_band(y_face_top, -0.04, 0.12)
    _add_tapered_bar(
        lpc,
        lx - 0.052,
        lx + 0.052,
        fb0,
        fb1,
        ft0,
        ft1,
        z_bot + 0.04,
        z_top - 0.04,
        bone_name,
        MAT_ARMOR_DARK,
        bevel=0.014,
    )

    # 4. Twin metallic tensor-field waveguide conduit rods nestled in the channels
    rod_off = (half_x - rail_w + 0.052) * 0.5
    z_r_bot = z_bot + 0.12
    z_r_top = z_top - 0.12
    y_r_bot = face_sign * (_y_at(z_r_bot) + 0.068)
    y_r_top = face_sign * (_y_at(z_r_top) + 0.068)
    for sx_r in (-1.0, 1.0):
        rx = lx + sx_r * rod_off
        lpc.add_pipe_between(
            (rx, y_r_bot, z_r_bot),
            (rx, y_r_top, z_r_top),
            0.048,
            0.048,
            bone_name,
            MAT_MECH,
            segs=24,
            bevel=0.008,
        )

    # 5. Horizontal bolted clamping straps at specified fractional heights
    clamps = [(t, 0.125, True) for t in strap_ts]
    if add_end_clamps:
        clamps.extend([(0.035, 0.095, False), (0.965, 0.095, False)])

    for t_pos, hz, is_main in clamps:
        zc = z_top + (z_bot - z_top) * t_pos
        zb_s = max(z_bot, zc - hz)
        zt_s = min(z_top, zc + hz)
        yb_s = _y_at(zb_s)
        yt_s = _y_at(zt_s)
        sb0, sb1 = _signed_band(yb_s, -0.04, 0.175 if is_main else 0.155)
        st0, st1 = _signed_band(yt_s, -0.04, 0.175 if is_main else 0.155)
        _add_tapered_bar(
            lpc,
            lx - half_x - 0.05,
            lx + half_x + 0.05,
            sb0,
            sb1,
            st0,
            st1,
            zb_s,
            zt_s,
            bone_name,
            MAT_ARMOR if is_main else MAT_ARMOR_DARK,
            bevel=0.018,
        )
        if is_main:
            yc_bolt = face_sign * (_y_at(zc) + 0.182)
            for bx in (lx - half_x + 0.07, lx + half_x - 0.07):
                lpc.add_cyl(
                    (bx, yc_bolt, zc),
                    0.046,
                    0.042,
                    0.055,
                    "Y",
                    bone_name,
                    MAT_MECH,
                    segs=24,
                    bevel=0.008,
                )


def _add_inner_hydraulic_actuator(
    lpc: PartCollector,
    bone_name: str,
    x_web: float,
    z_top: float,
    z_bot: float,
):
    """Build recessed inner-face hydraulic actuator cylinder, piston rod & bolt plates."""
    z_mid = z_top + (z_bot - z_top) * 0.54
    x_rod = x_web - 0.11

    # Upper & lower bolted armor mounting plates seated onto the inner I-beam web
    for zp in (z_top - 0.24, z_bot + 0.24):
        lpc.add_box(
            (x_web - 0.02, 0.0, zp),
            (0.11, 0.54, 0.44),
            bone_name,
            MAT_ARMOR_DARK,
            bevel=0.018,
        )
        for by in (-0.18, 0.18):
            lpc.add_cyl(
                (x_web - 0.075, by, zp),
                0.045,
                0.045,
                0.05,
                "X",
                bone_name,
                MAT_MECH,
                segs=24,
                bevel=0.008,
            )

    # Upper & lower clevis knuckles gripping the piston ends
    for zc in (z_top - 0.24, z_bot + 0.24):
        lpc.add_cyl(
            (x_rod, 0.0, zc),
            0.145,
            0.145,
            0.24,
            "Y",
            bone_name,
            MAT_ARMOR_DARK,
            segs=24,
            bevel=0.016,
        )
        lpc.add_cyl(
            (x_rod, 0.0, zc),
            0.075,
            0.075,
            0.30,
            "Y",
            bone_name,
            MAT_MECH,
            segs=24,
            bevel=0.008,
        )

    # Upper thicker dark hydraulic cylinder jacket
    lpc.add_pipe_between(
        (x_rod, 0.0, z_mid),
        (x_rod, 0.0, z_top - 0.28),
        0.130,
        0.130,
        bone_name,
        MAT_MECH,
        segs=24,
        bevel=0.014,
    )
    # Telescopic gland collar & dark wiper ring
    lpc.add_cyl(
        (x_rod, 0.0, z_mid + 0.06),
        0.158,
        0.158,
        0.18,
        "Z",
        bone_name,
        MAT_ARMOR_DARK,
        segs=24,
        bevel=0.014,
    )
    lpc.add_cyl(
        (x_rod, 0.0, z_mid - 0.05),
        0.112,
        0.112,
        0.06,
        "Z",
        bone_name,
        MAT_CAVITY,
        segs=24,
        bevel=0.006,
    )
    # Lower gleaming metallic piston rod
    lpc.add_pipe_between(
        (x_rod, 0.0, z_bot + 0.28),
        (x_rod, 0.0, z_mid + 0.04),
        0.078,
        0.078,
        bone_name,
        MAT_ARMOR,
        segs=24,
        bevel=0.010,
    )


def _build_hip_hub(u_pc: PartCollector, bn_u: str, lx: float):
    """Build multi-ringed ILM hip mechanical hub with iconic lock-key bar & inner bearing collar."""
    # Inner hull-connecting twin-ring mechanical bearing collar (x = -0.58 .. +0.10)
    u_pc.add_cyl(
        (-0.34, 0.0, 0.0),
        1.34,
        1.34,
        0.48,
        "X",
        bn_u,
        MAT_MECH,
        segs=32,
        bevel=0.032,
    )
    u_pc.add_cyl(
        (-0.08, 0.0, 0.0),
        1.60,
        1.64,
        0.34,
        "X",
        bn_u,
        MAT_MECH,
        segs=36,
        bevel=0.032,
    )
    u_pc.add_ring(
        (-0.24, 0.0, 0.0),
        1.66,
        1.36,
        0.16,
        "X",
        bn_u,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.022,
    )
    u_pc.add_ring(
        (-0.22, 0.0, 0.0),
        1.38,
        1.26,
        0.10,
        "X",
        bn_u,
        MAT_CAVITY,
        segs=32,
        bevel=0.010,
    )
    u_pc.add_ring(
        (-0.28, 0.0, 0.0),
        1.26,
        1.04,
        0.12,
        "X",
        bn_u,
        MAT_MECH,
        segs=32,
        bevel=0.016,
    )
    # 6 radial structural bearing gussets on the inner collar (visible on far legs!)
    for idx in range(6):
        ang = idx * (math.tau / 6.0)
        gy = math.cos(ang) * 1.48
        gz = math.sin(ang) * 1.48
        u_pc.add_box(
            (-0.20, gy, gz),
            (0.20, 0.24, 0.14),
            bn_u,
            MAT_ARMOR_DARK,
            bevel=0.014,
            rot_euler=(ang, 0.0, 0.0),
        )

    # Main beveled armor hip drum (r_outer = 1.72, x = -0.18 .. +0.86)
    u_pc.add_cyl(
        (lx + 0.02, 0.0, 0.0),
        1.72,
        1.72,
        1.04,
        "X",
        bn_u,
        MAT_ARMOR,
        segs=36,
        bevel=0.046,
        bevel_segs=2,
    )
    # Circumferential machined outer band rib around the drum barrel
    u_pc.add_ring(
        (lx + 0.02, 0.0, 0.0),
        1.745,
        1.69,
        0.18,
        "X",
        bn_u,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.016,
    )

    # Outer layered mechanical face (x = +0.76 .. +1.08)
    # 1. Stepped beveled outer armor rim ring
    u_pc.add_ring(
        (0.88, 0.0, 0.0),
        1.72,
        1.38,
        0.22,
        "X",
        bn_u,
        MAT_ARMOR,
        segs=36,
        bevel=0.030,
    )
    # 2. Inner chamfer collar inside rim
    u_pc.add_ring(
        (0.90, 0.0, 0.0),
        1.40,
        1.32,
        0.12,
        "X",
        bn_u,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.012,
    )
    # 3. Deep recessed dark circular shadow channel
    u_pc.add_ring(
        (0.84, 0.0, 0.0),
        1.36,
        1.22,
        0.12,
        "X",
        bn_u,
        MAT_CAVITY,
        segs=36,
        bevel=0.010,
    )
    # 4. Recessed circular cap disc
    u_pc.add_cyl(
        (0.81, 0.0, 0.0),
        1.24,
        1.24,
        0.12,
        "X",
        bn_u,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.018,
    )
    # 5. Thin gunmetal inner retaining ring
    u_pc.add_ring(
        (0.88, 0.0, 0.0),
        1.22,
        1.13,
        0.06,
        "X",
        bn_u,
        MAT_MECH,
        segs=32,
        bevel=0.008,
    )
    # Vertical center seam grooves splitting top & bottom recessed semicircles
    for sz in (-1.0, 1.0):
        u_pc.add_box(
            (0.88, 0.0, sz * 0.80),
            (0.07, 0.08, 0.72),
            bn_u,
            MAT_CAVITY,
            bevel=0.008,
        )
        for sy in (-0.44, 0.44):
            u_pc.add_cyl(
                (0.88, sy, sz * 0.80),
                0.08,
                0.08,
                0.06,
                "X",
                bn_u,
                MAT_CAVITY,
                segs=24,
                bevel=0.008,
            )

    # 6. ICONIC RAISED HORIZONTAL SLOTTED LOCK-KEY BAR WITH 2 CIRCULAR BOLT SOCKETS
    u_pc.add_box(
        (0.96, 0.0, 0.0),
        (0.22, 2.78, 0.82),
        bn_u,
        MAT_ARMOR,
        bevel=0.036,
        bevel_segs=2,
    )
    # Stepped beveled end-cap pads flanking the horizontal bar
    for sy in (-1.0, 1.0):
        u_pc.add_box(
            (0.99, sy * 1.18, 0.0),
            (0.14, 0.34, 0.68),
            bn_u,
            MAT_ARMOR_DARK,
            bevel=0.018,
        )
    # Twin prominent circular recessed bolt sockets along lock-key bar
    for by in (-0.64, 0.64):
        u_pc.add_cyl(
            (1.055, by, 0.0),
            0.185,
            0.185,
            0.075,
            "X",
            bn_u,
            MAT_CAVITY,
            segs=24,
            bevel=0.010,
        )
        u_pc.add_cyl(
            (1.072, by, 0.0),
            0.105,
            0.095,
            0.085,
            "X",
            bn_u,
            MAT_MECH,
            segs=24,
            bevel=0.012,
        )
    # Central horizontal milled keyway slot + metallic lock tongue
    u_pc.add_box(
        (1.06, 0.0, 0.0),
        (0.075, 0.68, 0.165),
        bn_u,
        MAT_CAVITY,
        bevel=0.012,
    )
    u_pc.add_box(
        (1.055, 0.0, 0.0),
        (0.055, 0.50, 0.065),
        bn_u,
        MAT_MECH,
        bevel=0.006,
    )
    # Top/bottom center clamp notches & side indicator slit on lock-key bar
    for sz in (-1.0, 1.0):
        u_pc.add_box(
            (1.04, 0.0, sz * 0.36),
            (0.10, 0.24, 0.12),
            bn_u,
            MAT_CAVITY,
            bevel=0.010,
        )
    u_pc.add_box(
        (1.065, -1.04, 0.0),
        (0.065, 0.14, 0.28),
        bn_u,
        MAT_CAVITY,
        bevel=0.008,
    )


def _build_thigh_girder(u_pc: PartCollector, bn_u: str, lx: float, thigh_len: float):
    """Build two-stage ILM flanged I-beam thigh with upper cuff, waveguides & inner actuator."""
    zt_top = -0.95
    zt_step = -thigh_len * 0.415
    zt_bot = -thigh_len + 1.00

    # --- Stage 1: Upper Thigh Armored Cuff (z = -0.95 .. zt_step) ---
    # Recessed central core web (x = -0.06 .. +0.70)
    _add_tapered_bar(
        u_pc,
        -0.06,
        0.70,
        -0.88,
        0.88,
        -1.06,
        1.06,
        zt_step,
        zt_top,
        bn_u,
        MAT_ARMOR_DARK,
        bevel=0.032,
    )
    # Protruding beveled front (-Y) and rear (+Y) armor side-flanges (x = -0.18 .. +0.82)
    for fy_s in (-1.0, 1.0):
        _add_tapered_bar(
            u_pc,
            -0.18,
            0.82,
            fy_s * 0.58,
            fy_s * 0.94,
            fy_s * 0.72,
            fy_s * 1.12,
            zt_step,
            zt_top,
            bn_u,
            MAT_ARMOR,
            bevel=0.036,
            bevel_segs=2,
        )
    # Outer (+X) upper-thigh framed recessed armor bay (signature 33813.webp detail!)
    u_pc.add_box(
        (0.75, 0.0, zt_top - 0.72),
        (0.14, 1.44, 0.28),
        bn_u,
        MAT_ARMOR,
        bevel=0.022,
    )
    u_pc.add_box(
        (0.75, 0.0, zt_step + 0.34),
        (0.14, 1.24, 0.26),
        bn_u,
        MAT_ARMOR,
        bevel=0.022,
    )
    z_bay_top = zt_top - 0.86
    z_bay_bot = zt_step + 0.48
    z_bay_mid = 0.5 * (z_bay_top + z_bay_bot)
    bay_h = abs(z_bay_top - z_bay_bot)
    u_pc.add_box(
        (0.71, 0.0, z_bay_mid),
        (0.05, 1.08, bay_h),
        bn_u,
        MAT_CAVITY,
        bevel=0.008,
    )
    u_pc.add_box(
        (0.745, 0.0, z_bay_mid),
        (0.09, 0.84, bay_h - 0.16),
        bn_u,
        MAT_ARMOR_DARK,
        bevel=0.018,
    )
    for z_latch in (z_bay_top - 0.48, z_bay_bot + 0.48):
        u_pc.add_box(
            (0.79, 0.0, z_latch),
            (0.07, 0.44, 0.18),
            bn_u,
            MAT_MECH,
            bevel=0.012,
        )

    # Front & rear twin waveguide channels on upper thigh cuff
    for fy_s in (-1.0, 1.0):
        _add_waveguide_assembly(
            u_pc,
            bn_u,
            lx,
            zt_top - 0.72,
            zt_step + 0.18,
            1.08,
            0.94,
            fy_s,
            half_x=0.36,
            strap_ts=(0.50,),
            add_end_clamps=True,
        )

    # Stepped horizontal collar belt at 42% thigh height
    u_pc.add_box(
        (lx, 0.0, zt_step),
        (1.06, 1.96, 0.28),
        bn_u,
        MAT_ARMOR,
        bevel=0.028,
    )
    u_pc.add_box(
        (lx, 0.0, zt_step - 0.16),
        (0.98, 1.84, 0.08),
        bn_u,
        MAT_CAVITY,
        bevel=0.008,
    )

    # --- Stage 2: Slender Flanged I-Beam Lower Thigh Girder (zt_step .. zt_bot) ---
    # Recessed dark inner core web (x = +0.06 .. +0.58)
    _add_tapered_bar(
        u_pc,
        0.06,
        0.58,
        -0.70,
        0.70,
        -0.78,
        0.78,
        zt_bot,
        zt_step - 0.06,
        bn_u,
        MAT_ARMOR_DARK,
        bevel=0.024,
    )
    # Protruding beveled front & rear I-beam flanges (x = -0.16 .. +0.80)
    for fy_s in (-1.0, 1.0):
        _add_tapered_bar(
            u_pc,
            -0.16,
            0.80,
            fy_s * 0.48,
            fy_s * 0.72,
            fy_s * 0.54,
            fy_s * 0.80,
            zt_bot,
            zt_step - 0.06,
            bn_u,
            MAT_ARMOR,
            bevel=0.032,
            bevel_segs=2,
        )

    # Outer (+X) recessed I-beam web stiffening spine, shadow grooves & clamp bands
    z_lw_top = zt_step - 0.26
    z_lw_bot = zt_bot + 0.44
    z_lw_mid = 0.5 * (z_lw_top + z_lw_bot)
    lw_h = abs(z_lw_top - z_lw_bot)
    for fy_g in (-0.46, 0.46):
        u_pc.add_box(
            (0.60, fy_g, z_lw_mid),
            (0.06, 0.07, lw_h),
            bn_u,
            MAT_CAVITY,
            bevel=0.006,
        )
    u_pc.add_box(
        (0.64, 0.0, z_lw_mid),
        (0.16, 0.28, lw_h - 0.14),
        bn_u,
        MAT_ARMOR,
        bevel=0.022,
    )
    u_pc.add_box(
        (0.71, 0.0, z_lw_mid),
        (0.06, 0.08, lw_h - 0.48),
        bn_u,
        MAT_CAVITY,
        bevel=0.006,
    )
    # Horizontal outer girder clamping straps at 30% & 70% of lower thigh
    for t_st in (0.30, 0.70):
        zs = z_lw_top + (z_lw_bot - z_lw_top) * t_st
        u_pc.add_box(
            (0.69, 0.0, zs),
            (0.20, 1.06, 0.24),
            bn_u,
            MAT_ARMOR_DARK,
            bevel=0.020,
        )
        for by in (-0.34, 0.34):
            u_pc.add_cyl(
                (0.79, by, zs),
                0.055,
                0.050,
                0.055,
                "X",
                bn_u,
                MAT_MECH,
                segs=24,
                bevel=0.008,
            )

    # Front & rear twin parallel tensor-field waveguide channels along lower thigh
    for fy_s in (-1.0, 1.0):
        _add_waveguide_assembly(
            u_pc,
            bn_u,
            lx,
            zt_step - 0.24,
            zt_bot + 0.56,
            0.79,
            0.72,
            fy_s,
            half_x=0.35,
            strap_ts=(0.30, 0.70),
            add_end_clamps=True,
        )

    # Inner (-X) face recessed mechanical hydraulic actuator & bolted plates
    _add_inner_hydraulic_actuator(u_pc, bn_u, 0.06, zt_step - 0.34, zt_bot + 0.58)

    # Stepped upper knee cuff guard wrapping thigh cleanly into knee hub
    _add_tapered_bar(
        u_pc,
        -0.17,
        0.81,
        -1.02,
        1.02,
        -0.78,
        0.78,
        -thigh_len + 0.96,
        -thigh_len + 1.72,
        bn_u,
        MAT_ARMOR,
        bevel=0.034,
    )
    u_pc.add_box(
        (lx, 0.0, -thigh_len + 1.72),
        (1.02, 1.62, 0.14),
        bn_u,
        MAT_ARMOR_DARK,
        bevel=0.016,
    )
    # Solid inner knee pivot core drum (prevents any daylight gap at high IK flexion)
    u_pc.add_cyl(
        (lx, 0.0, -thigh_len),
        1.24,
        1.24,
        1.02,
        "X",
        bn_u,
        MAT_MECH,
        segs=32,
        bevel=0.028,
    )


def _build_knee_hub(l_pc: PartCollector, bn_l: str, lx: float):
    """Build multi-ringed ILM knee mechanical hub (r_outer=1.48) with angled lock bar."""
    # Main beveled armor knee drum (x = -0.25 .. +0.89)
    l_pc.add_cyl(
        (lx, 0.0, 0.0),
        1.48,
        1.48,
        1.14,
        "X",
        bn_l,
        MAT_ARMOR,
        segs=36,
        bevel=0.044,
        bevel_segs=2,
    )
    # Circumferential accent rib band
    l_pc.add_ring(
        (lx, 0.0, 0.0),
        1.505,
        1.45,
        0.16,
        "X",
        bn_l,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.015,
    )

    # Outer face multi-ringed mechanical hub (x = +0.82 .. +1.22)
    l_pc.add_ring(
        (0.92, 0.0, 0.0),
        1.48,
        1.22,
        0.20,
        "X",
        bn_l,
        MAT_ARMOR,
        segs=36,
        bevel=0.026,
    )
    l_pc.add_ring(
        (0.89, 0.0, 0.0),
        1.23,
        1.11,
        0.12,
        "X",
        bn_l,
        MAT_CAVITY,
        segs=32,
        bevel=0.010,
    )
    l_pc.add_cyl(
        (0.86, 0.0, 0.0),
        1.13,
        1.13,
        0.10,
        "X",
        bn_l,
        MAT_ARMOR_DARK,
        segs=32,
        bevel=0.014,
    )
    l_pc.add_ring(
        (0.92, 0.0, 0.0),
        1.11,
        1.03,
        0.05,
        "X",
        bn_l,
        MAT_MECH,
        segs=32,
        bevel=0.008,
    )

    # Iconic angled slotted cross-bar key across the knee face
    ang_key = 0.48
    ca_k, sa_k = math.cos(ang_key), math.sin(ang_key)
    l_pc.add_box(
        (0.99, 0.0, 0.0),
        (0.16, 2.34, 0.46),
        bn_l,
        MAT_ARMOR,
        bevel=0.024,
        bevel_segs=2,
        rot_euler=(ang_key, 0.0, 0.0),
    )
    # Recessed milled lock slots on each arm of the angled cross-bar
    for arm_s in (-1.0, 1.0):
        dy_s = arm_s * 0.78 * ca_k
        dz_s = arm_s * 0.78 * sa_k
        l_pc.add_box(
            (1.06, dy_s, dz_s),
            (0.06, 0.46, 0.13),
            bn_l,
            MAT_CAVITY,
            bevel=0.008,
            rot_euler=(ang_key, 0.0, 0.0),
        )
    # Perpendicular dark split groove on recessed knee cap disc
    l_pc.add_box(
        (0.91, 0.0, 0.0),
        (0.06, 2.12, 0.075),
        bn_l,
        MAT_CAVITY,
        bevel=0.008,
        rot_euler=(ang_key + math.pi * 0.5, 0.0, 0.0),
    )

    # Central stepped circular bearing cap & bolt boss
    l_pc.add_cyl(
        (1.08, 0.0, 0.0),
        0.44,
        0.37,
        0.22,
        "X",
        bn_l,
        MAT_ARMOR,
        segs=32,
        bevel=0.030,
        bevel_segs=2,
    )
    l_pc.add_ring(
        (1.17, 0.0, 0.0),
        0.31,
        0.24,
        0.045,
        "X",
        bn_l,
        MAT_CAVITY,
        segs=24,
        bevel=0.006,
    )
    l_pc.add_cyl(
        (1.18, 0.0, 0.0),
        0.23,
        0.20,
        0.08,
        "X",
        bn_l,
        MAT_MECH,
        segs=24,
        bevel=0.012,
    )

    # Inner face multi-ringed knee hub (visible on far legs in side & 3/4 views)
    l_pc.add_ring(
        (-0.27, 0.0, 0.0),
        1.42,
        1.14,
        0.16,
        "X",
        bn_l,
        MAT_ARMOR,
        segs=32,
        bevel=0.022,
    )
    l_pc.add_ring(
        (-0.26, 0.0, 0.0),
        1.15,
        1.04,
        0.08,
        "X",
        bn_l,
        MAT_CAVITY,
        segs=32,
        bevel=0.008,
    )
    l_pc.add_cyl(
        (-0.23, 0.0, 0.0),
        1.05,
        1.05,
        0.10,
        "X",
        bn_l,
        MAT_ARMOR_DARK,
        segs=32,
        bevel=0.014,
    )
    l_pc.add_box(
        (-0.29, 0.0, 0.0),
        (0.08, 1.98, 0.24),
        bn_l,
        MAT_ARMOR,
        bevel=0.016,
        rot_euler=(-0.35, 0.0, 0.0),
    )
    l_pc.add_cyl(
        (-0.32, 0.0, 0.0),
        0.44,
        0.38,
        0.16,
        "X",
        bn_l,
        MAT_MECH,
        segs=28,
        bevel=0.020,
    )

    # Lower stepped circular cuff guard wrapping knee smoothly into shin
    _add_tapered_bar(
        l_pc,
        -0.17,
        0.81,
        -0.84,
        0.84,
        -1.06,
        1.06,
        -1.72,
        -0.92,
        bn_l,
        MAT_ARMOR,
        bevel=0.034,
    )
    l_pc.add_box(
        (lx, 0.0, -1.72),
        (1.02, 1.72, 0.14),
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.016,
    )


def _build_shin_and_ankle(l_pc: PartCollector, bn_l: str, lx: float):
    """Build flanged I-beam shin with twin waveguides + beveled twin-cap ankle block."""
    zs_top = -1.64
    zs_bot = -9.76

    # --- Slender Flanged I-Beam Shin Girder ---
    # Recessed inner core web (x = +0.06 .. +0.58)
    _add_tapered_bar(
        l_pc,
        0.06,
        0.58,
        -0.72,
        0.72,
        -0.82,
        0.82,
        zs_bot,
        zs_top,
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.024,
    )
    # Protruding beveled front (-Y) and rear (+Y) armor side-flanges (x = -0.15 .. +0.79)
    for fy_s in (-1.0, 1.0):
        _add_tapered_bar(
            l_pc,
            -0.15,
            0.79,
            fy_s * 0.50,
            fy_s * 0.74,
            fy_s * 0.58,
            fy_s * 0.84,
            zs_bot,
            zs_top,
            bn_l,
            MAT_ARMOR,
            bevel=0.032,
            bevel_segs=2,
        )

    # Outer (+X) recessed I-beam web spine, shadow grooves & horizontal clamp bands
    z_sw_top = zs_top - 0.24
    z_sw_bot = zs_bot + 0.28
    z_sw_mid = 0.5 * (z_sw_top + z_sw_bot)
    sw_h = abs(z_sw_top - z_sw_bot)
    for fy_g in (-0.47, 0.47):
        l_pc.add_box(
            (0.60, fy_g, z_sw_mid),
            (0.06, 0.07, sw_h),
            bn_l,
            MAT_CAVITY,
            bevel=0.006,
        )
    l_pc.add_box(
        (0.64, 0.0, z_sw_mid),
        (0.16, 0.28, sw_h - 0.14),
        bn_l,
        MAT_ARMOR,
        bevel=0.022,
    )
    l_pc.add_box(
        (0.71, 0.0, z_sw_mid),
        (0.06, 0.08, sw_h - 0.50),
        bn_l,
        MAT_CAVITY,
        bevel=0.006,
    )
    # Horizontal clamping straps at 30% & 70% shin height
    for t_st in (0.30, 0.70):
        zs = z_sw_top + (z_sw_bot - z_sw_top) * t_st
        l_pc.add_box(
            (0.69, 0.0, zs),
            (0.20, 1.08, 0.26),
            bn_l,
            MAT_ARMOR_DARK,
            bevel=0.020,
        )
        for by in (-0.36, 0.36):
            l_pc.add_cyl(
                (0.79, by, zs),
                0.055,
                0.050,
                0.055,
                "X",
                bn_l,
                MAT_MECH,
                segs=24,
                bevel=0.008,
            )

    # Front & rear twin parallel vertical tensor-field waveguide channels
    for fy_s in (-1.0, 1.0):
        _add_waveguide_assembly(
            l_pc,
            bn_l,
            lx,
            zs_top - 0.14,
            zs_bot + 0.14,
            0.83,
            0.73,
            fy_s,
            half_x=0.35,
            strap_ts=(0.30, 0.70),
            add_end_clamps=True,
        )

    # Inner (-X) face hydraulic actuator piston rod & armored bolt plates
    _add_inner_hydraulic_actuator(l_pc, bn_l, 0.06, zs_top - 0.36, zs_bot + 0.42)

    # --- Beveled Trapezoidal Ankle Block (z_local = -9.60 .. -12.00, world Z = 6.00 .. 3.60) ---
    za_collar = -9.60
    za_top = -9.82
    za_mid = -11.62
    za_bot = -11.98

    # Upper ankle cuff transition band
    l_pc.add_box(
        (lx, 0.0, 0.5 * (za_collar + za_top)),
        (1.12, 1.92, 0.32),
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.026,
    )
    # Main tapered trapezoidal ankle armor block
    _add_tapered_bar(
        l_pc,
        -0.32,
        0.96,
        -1.44,
        1.44,
        -1.06,
        1.06,
        za_mid,
        za_top,
        bn_l,
        MAT_ARMOR,
        bevel=0.048,
        bevel_segs=2,
    )
    # Lower beveled hexagonal chin underside
    _add_tapered_bar(
        l_pc,
        -0.28,
        0.92,
        -1.02,
        1.02,
        -1.42,
        1.42,
        za_bot,
        za_mid + 0.04,
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.038,
    )

    # Front & rear angled beveled caliper entry socket hoods
    for fy_s in (-1.0, 1.0):
        l_pc.add_box(
            (lx, fy_s * 1.24, -11.50),
            (0.92, 0.32, 0.56),
            bn_l,
            MAT_CAVITY,
            bevel=0.012,
        )
        l_pc.add_box(
            (lx, fy_s * 1.34, -10.80),
            (1.06, 0.34, 0.48),
            bn_l,
            MAT_ARMOR_DARK,
            bevel=0.024,
            rot_euler=(fy_s * 0.22, 0.0, 0.0),
        )

    # TWO PROMINENT CIRCULAR BOLTED BEARING CAPS SIDE-BY-SIDE ON OUTER (+X) FACE
    # Authentic weathered durasteel medallion relief matching 33813.webp
    z_cap = -10.82
    for by in (-0.63, 0.63):
        l_pc.add_ring(
            (0.96, by, z_cap),
            0.54,
            0.49,
            0.09,
            "X",
            bn_l,
            MAT_CAVITY,
            segs=32,
            bevel=0.008,
        )
        l_pc.add_cyl(
            (1.04, by, z_cap),
            0.51,
            0.45,
            0.22,
            "X",
            bn_l,
            MAT_ARMOR,
            segs=32,
            bevel=0.038,
            bevel_segs=2,
        )
        l_pc.add_ring(
            (1.135, by, z_cap),
            0.35,
            0.29,
            0.045,
            "X",
            bn_l,
            MAT_ARMOR_DARK,
            segs=28,
            bevel=0.008,
        )
        l_pc.add_cyl(
            (1.15, by, z_cap),
            0.25,
            0.22,
            0.075,
            "X",
            bn_l,
            MAT_ARMOR_DARK,
            segs=24,
            bevel=0.014,
        )
        # Asymmetric outer locking lug & bolt boss matching 33813.webp
        l_pc.add_box(
            (1.155, by + (0.28 if by > 0 else -0.28), z_cap),
            (0.06, 0.14, 0.09),
            bn_l,
            MAT_MECH,
            bevel=0.008,
        )
        l_pc.add_cyl(
            (1.15, by + (-0.31 if by > 0 else 0.31), z_cap),
            0.052,
            0.048,
            0.05,
            "X",
            bn_l,
            MAT_MECH,
            segs=24,
            bevel=0.008,
        )
    # Subtle recessed center panel seam & upper armored brow rib
    l_pc.add_box(
        (0.96, 0.0, z_cap),
        (0.05, 0.04, 1.28),
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.006,
    )
    l_pc.add_box(
        (0.96, 0.0, -9.98),
        (0.11, 1.88, 0.16),
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.018,
    )

    # Inner (-X) ankle face: matching low-profile twin bearing bosses +
    # protruding hydraulic stabilizer damper trunnion boss & compact pitch saddle
    for by in (-0.62, 0.62):
        l_pc.add_cyl(
            (-0.35, by, z_cap),
            0.38,
            0.40,
            0.12,
            "X",
            bn_l,
            MAT_ARMOR_DARK,
            segs=28,
            bevel=0.018,
        )
    # Tapered circular hydraulic stabilizer boss protruding inward (-X) at world Z = 5.17
    z_damper = -SHIN_LEN + 1.72  # -10.43 (world Z = 5.17)
    l_pc.add_cyl(
        (-0.58, 0.0, z_damper),
        0.24,
        0.38,
        0.58,
        "X",
        bn_l,
        MAT_ARMOR,
        segs=28,
        bevel=0.026,
    )
    # Sleek pitch-guide saddle keeping the foot-weighted hydraulic strut collar
    # visually seated against the ankle damper boss during every stride pitch
    l_pc.add_box(
        (-0.76, 0.0, z_damper),
        (0.20, 0.48, 0.26),
        bn_l,
        MAT_ARMOR_DARK,
        bevel=0.020,
    )
    l_pc.add_cyl(
        (-0.88, 0.0, z_damper),
        0.15,
        0.15,
        0.32,
        "X",
        bn_l,
        MAT_MECH,
        segs=24,
        bevel=0.014,
    )

    # Dark recessed central ankle pivot collar & cylindrical turret neck
    l_pc.add_ring(
        (lx, 0.0, -11.96),
        1.02,
        0.76,
        0.22,
        "Z",
        bn_l,
        MAT_CAVITY,
        segs=32,
        bevel=0.014,
    )
    l_pc.add_cyl(
        (lx, 0.0, -12.14),
        0.78,
        0.84,
        0.56,
        "Z",
        bn_l,
        MAT_MECH,
        segs=32,
        bevel=0.026,
    )


def _build_foot_caliper_piston_and_bell(f_pc: PartCollector, bn_f: str, fx: float):
    """Build wishbone caliper yokes, diagonal hydraulic stabilizer piston, tall bell & 4 toes."""
    z_gnd = -ANKLE_Z  # Exact world Z = 0.0000

    # --- 1. Curved Horseshoe / Wishbone Caliper Yoke Arms (bone = bn_f) ---
    arc_ctr = (fx, 0.0, -0.10)
    r_arc = 1.94
    for a0, a1, a0_r, a1_r in (
        (-25.0, 56.0, -18.0, 42.0),
        (124.0, 205.0, 138.0, 198.0),
    ):
        # Primary thick beveled curved steel yoke arm
        f_pc.add_arc_arm(
            arc_ctr,
            r_arc,
            0.28,
            0.82,
            a0,
            a1,
            bn_f,
            MAT_ARMOR,
            segs=20,
            bevel=0.028,
        )
        # Raised beveled outer spine rib along the horseshoe arch
        f_pc.add_arc_arm(
            arc_ctr,
            r_arc + 0.15,
            0.11,
            0.34,
            a0_r,
            a1_r,
            bn_f,
            MAT_ARMOR_DARK,
            segs=16,
            bevel=0.014,
        )
        # Recessed dark cast-girder side flutes on both faces of each caliper arm
        for sx_fl in (-1.0, 1.0):
            f_pc.add_arc_arm(
                (fx + sx_fl * 0.405, 0.0, -0.10),
                r_arc,
                0.11,
                0.05,
                a0_r,
                a1_r,
                bn_f,
                MAT_CAVITY,
                segs=14,
                bevel=0.006,
            )

    # Front (-Y) & rear (+Y) circular pivot knuckles gripping the tall bell drum
    knuckle_a = math.radians(-25.0)
    ky_kn = math.cos(knuckle_a) * r_arc          # ~1.758
    kz_kn = -0.10 + math.sin(knuckle_a) * r_arc  # ~-0.920 (world Z = 2.53)
    for py_s in (-1.0, 1.0):
        py = py_s * ky_kn
        f_pc.add_cyl(
            (fx, py, kz_kn),
            0.34,
            0.34,
            0.94,
            "X",
            bn_f,
            MAT_ARMOR,
            segs=28,
            bevel=0.028,
            bevel_segs=2,
        )
        for sx_r in (-1.0, 1.0):
            f_pc.add_ring(
                (fx + sx_r * 0.47, py, kz_kn),
                0.29,
                0.20,
                0.06,
                "X",
                bn_f,
                MAT_CAVITY,
                segs=24,
                bevel=0.006,
            )
        f_pc.add_cyl(
            (fx, py, kz_kn),
            0.185,
            0.185,
            1.10,
            "X",
            bn_f,
            MAT_MECH,
            segs=24,
            bevel=0.016,
        )
        # Heavy horizontal pivot stub boss anchoring the knuckle solidly into bell wall
        f_pc.add_cyl(
            (fx, py_s * 1.54, kz_kn),
            0.27,
            0.27,
            0.52,
            "Y",
            bn_f,
            MAT_ARMOR_DARK,
            segs=24,
            bevel=0.022,
        )
        f_pc.add_ring(
            (fx, py_s * 1.62, kz_kn),
            0.32,
            0.24,
            0.10,
            "Y",
            bn_f,
            MAT_MECH,
            segs=24,
            bevel=0.010,
        )

    # --- 2. Signature Diagonal Telescopic Hydraulic Stabilizer Piston (bone = bn_f) ---
    # Exact ILM Rogue One placement (33817.webp & 33813.webp): projects diagonally
    # down-inward (-X) from the inner ankle damper boss to the reinforced clevis
    # pedestal atop the inner (180 deg) toe-actuator housing on the foot skirt.
    p_top = Vector((-0.90, 0.0, 1.72))             # world Z = 5.17
    p_bot = Vector((-2.14, 0.0, z_gnd + 1.18))     # world Z = 1.18
    p_mid_u = p_top.lerp(p_bot, 0.56)
    p_mid_l = p_top.lerp(p_bot, 0.52)

    # Upper pivot knuckle collar seated onto inner ankle trunnion
    f_pc.add_cyl(
        p_top,
        0.24,
        0.24,
        0.36,
        "Y",
        bn_f,
        MAT_ARMOR_DARK,
        segs=24,
        bevel=0.022,
    )
    f_pc.add_cyl(
        p_top,
        0.135,
        0.135,
        0.44,
        "Y",
        bn_f,
        MAT_MECH,
        segs=24,
        bevel=0.012,
    )
    # Upper hydraulic cylinder jacket (thicker dark gunmetal casing)
    f_pc.add_pipe_between(
        p_top.lerp(p_bot, 0.02),
        p_top.lerp(p_bot, 0.10),
        0.205,
        0.195,
        bn_f,
        MAT_ARMOR_DARK,
        segs=24,
        bevel=0.014,
    )
    f_pc.add_pipe_between(
        p_top,
        p_mid_u,
        0.165,
        0.165,
        bn_f,
        MAT_MECH,
        segs=24,
        bevel=0.016,
    )
    # Mid-cylinder reinforcing clamp ring & lower gland-seal collar
    f_pc.add_pipe_between(
        p_top.lerp(p_bot, 0.28),
        p_top.lerp(p_bot, 0.34),
        0.195,
        0.195,
        bn_f,
        MAT_ARMOR_DARK,
        segs=24,
        bevel=0.012,
    )
    f_pc.add_pipe_between(
        p_top.lerp(p_bot, 0.51),
        p_top.lerp(p_bot, 0.575),
        0.208,
        0.200,
        bn_f,
        MAT_ARMOR_DARK,
        segs=24,
        bevel=0.014,
    )
    f_pc.add_pipe_between(
        p_top.lerp(p_bot, 0.57),
        p_top.lerp(p_bot, 0.595),
        0.140,
        0.140,
        bn_f,
        MAT_CAVITY,
        segs=24,
        bevel=0.006,
    )
    # Lower gleaming metallic piston rod
    f_pc.add_pipe_between(
        p_mid_l,
        p_bot,
        0.102,
        0.102,
        bn_f,
        MAT_ARMOR,
        segs=24,
        bevel=0.012,
    )
    f_pc.add_pipe_between(
        p_top.lerp(p_bot, 0.89),
        p_top.lerp(p_bot, 0.97),
        0.148,
        0.155,
        bn_f,
        MAT_MECH,
        segs=24,
        bevel=0.010,
    )
    # Heavy bolted dual-ear mounting clevis anchored atop the inner toe housing pedestal
    f_pc.add_box(
        (-2.06, 0.0, z_gnd + 1.07),
        (0.48, 0.56, 0.14),
        bn_f,
        MAT_ARMOR_DARK,
        bevel=0.018,
    )
    for ey in (-0.17, 0.17):
        f_pc.add_box(
            (-2.12, ey, z_gnd + 1.18),
            (0.34, 0.10, 0.30),
            bn_f,
            MAT_ARMOR_DARK,
            bevel=0.016,
        )
    f_pc.add_cyl(
        p_bot,
        0.11,
        0.11,
        0.52,
        "Y",
        bn_f,
        MAT_MECH,
        segs=24,
        bevel=0.012,
    )

    # --- 3. Tall Stepped Cylindrical Bell Footpad + Flared Armored Skirt ---
    # Tier 1: Beveled base sole disc resting EXACTLY flush on world Z = 0.0000
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 0.075),
        2.72,
        2.70,
        0.150,
        "Z",
        bn_f,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.024,
    )
    # Tier 2: Flared armored lower skirt base wall (z_world = 0.11 .. 0.86)
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 0.485),
        2.68,
        2.54,
        0.750,
        "Z",
        bn_f,
        MAT_FOOT,
        segs=36,
        bevel=0.042,
        bevel_segs=2,
    )
    # Recessed lower perimeter seam groove
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 0.24),
        2.685,
        2.61,
        0.048,
        "Z",
        bn_f,
        MAT_CAVITY,
        segs=36,
        bevel=0.006,
    )
    # Tier 3: Flared wide conical skirt shoulder (z_world = 0.80 .. 1.34)
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 1.070),
        2.55,
        1.94,
        0.540,
        "Z",
        bn_f,
        MAT_FOOT,
        segs=36,
        bevel=0.048,
        bevel_segs=2,
    )
    # 4 flush-mounted beveled diagonal armor panel ribs on the conical skirt shoulder
    for diag_deg in (45.0, 135.0, 225.0, 315.0):
        _add_radial_seam_strip(
            f_pc,
            fx,
            diag_deg,
            2.47,
            1.96,
            z_gnd + 0.87,
            z_gnd + 1.31,
            protrude=0.045,
            embed=0.09,
            half_w=0.105,
            bone_name=bn_f,
            mat_idx=MAT_ARMOR_DARK,
            bevel=0.012,
        )

    # Tier 4: Recessed dark shadow transition collar between skirt and tall bell drum
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 1.340),
        1.96,
        1.88,
        0.200,
        "Z",
        bn_f,
        MAT_CAVITY,
        segs=36,
        bevel=0.018,
    )
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 1.385),
        1.92,
        1.80,
        0.10,
        "Z",
        bn_f,
        MAT_MECH,
        segs=36,
        bevel=0.012,
    )

    # Tier 5: TALL beveled upper cylindrical bell drum (z_world = 1.32 .. 3.26)
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 2.290),
        1.82,
        1.48,
        1.940,
        "Z",
        bn_f,
        MAT_FOOT,
        segs=36,
        bevel=0.055,
        bevel_segs=2,
    )
    # Horizontal mid-bell machined seam groove & subtle upper bell lip flange
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 1.98),
        1.72,
        1.67,
        0.042,
        "Z",
        bn_f,
        MAT_CAVITY,
        segs=36,
        bevel=0.006,
    )
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 3.16),
        1.54,
        1.45,
        0.13,
        "Z",
        bn_f,
        MAT_ARMOR_DARK,
        segs=36,
        bevel=0.016,
    )
    # 4 flush-mounted beveled vertical armor panel seam strips along tall bell taper
    for diag_deg in (45.0, 135.0, 225.0, 315.0):
        _add_radial_seam_strip(
            f_pc,
            fx,
            diag_deg,
            1.79,
            1.50,
            z_gnd + 1.44,
            z_gnd + 3.12,
            protrude=0.036,
            embed=0.07,
            half_w=0.070,
            bone_name=bn_f,
            mat_idx=MAT_ARMOR_DARK,
            bevel=0.009,
        )

    # Tier 6: Stepped dark mechanical top collar ring & recessed turret well
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 3.280),
        1.46,
        1.16,
        0.14,
        "Z",
        bn_f,
        MAT_MECH,
        segs=36,
        bevel=0.018,
    )
    f_pc.add_ring(
        (fx, 0.0, z_gnd + 3.260),
        1.18,
        0.80,
        0.10,
        "Z",
        bn_f,
        MAT_CAVITY,
        segs=32,
        bevel=0.008,
    )
    f_pc.add_cyl(
        (fx, 0.0, z_gnd + 3.310),
        0.86,
        0.82,
        0.24,
        "Z",
        bn_f,
        MAT_ARMOR_DARK,
        segs=32,
        bevel=0.020,
    )

    # --- 4. Four Radial Toe Assemblies at 0, 90, 180, 270 deg (exact ILM layout) ---
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rad_a = math.radians(ang_deg)
        rot_z = Matrix.Rotation(rad_a, 4, "Z")
        toe_m = Matrix.Translation((fx, 0.0, 0.0)) @ rot_z

        t_pc = PartCollector()

        # A) Sharp beveled wedge ground-spade pad resting flat on exact Z = 0.0000
        pts_spade = [
            (2.24, -0.54, z_gnd + 0.000),
            (3.46, -0.34, z_gnd + 0.000),
            (3.46,  0.34, z_gnd + 0.000),
            (2.24,  0.54, z_gnd + 0.000),
            (2.24, -0.46, z_gnd + 0.440),
            (3.44, -0.28, z_gnd + 0.125),
            (3.44,  0.28, z_gnd + 0.125),
            (2.24,  0.46, z_gnd + 0.440),
        ]
        t_pc.add_frustum_8(pts_spade, bn_f, MAT_FOOT, bevel=0.032, bevel_segs=2)

        # Sloped central armor spine ridge atop the ground spade
        pts_ridge = [
            (2.58, -0.14, z_gnd + 0.300),
            (3.34, -0.09, z_gnd + 0.125),
            (3.34,  0.09, z_gnd + 0.125),
            (2.58,  0.14, z_gnd + 0.300),
            (2.58, -0.10, z_gnd + 0.410),
            (3.32, -0.06, z_gnd + 0.190),
            (3.32,  0.06, z_gnd + 0.190),
            (2.58,  0.10, z_gnd + 0.410),
        ]
        t_pc.add_frustum_8(pts_ridge, bn_f, MAT_ARMOR_DARK, bevel=0.015)

        # Twin recessed dark shoulder notches on spade cheeks
        for ny in (-0.36, 0.36):
            t_pc.add_box(
                (2.94, ny, z_gnd + 0.165),
                (0.24, 0.08, 0.09),
                bn_f,
                MAT_CAVITY,
                bevel=0.008,
                rot_euler=(0.0, 0.26, 0.0),
            )

        # B) Heavy beveled rectangular armored toe-actuator housing bolted onto skirt
        pts_house = [
            (2.28, -0.46, z_gnd + 0.140),
            (2.84, -0.44, z_gnd + 0.140),
            (2.84,  0.44, z_gnd + 0.140),
            (2.28,  0.46, z_gnd + 0.140),
            (2.08, -0.38, z_gnd + 1.040),
            (2.70, -0.36, z_gnd + 1.040),
            (2.70,  0.36, z_gnd + 1.040),
            (2.08,  0.38, z_gnd + 1.040),
        ]
        t_pc.add_frustum_8(pts_house, bn_f, MAT_FOOT, bevel=0.032, bevel_segs=2)

        # Twin recessed dark vertical slots on the outer angled face of toe housing
        slope_h = -math.atan2(2.84 - 2.70, 1.04 - 0.14)
        for sy_slot in (-0.16, 0.16):
            t_pc.add_box(
                (2.77, sy_slot, z_gnd + 0.59),
                (0.10, 0.11, 0.72),
                bn_f,
                MAT_CAVITY,
                bevel=0.008,
                rot_euler=(0.0, slope_h, 0.0),
            )
        # Central vertical divider rib between the twin slots
        t_pc.add_box(
            (2.78, 0.0, z_gnd + 0.59),
            (0.09, 0.10, 0.76),
            bn_f,
            MAT_ARMOR_DARK,
            bevel=0.012,
            rot_euler=(0.0, slope_h, 0.0),
        )
        # Top beveled armored actuator cap plate + twin hydraulic bolt studs
        t_pc.add_box(
            (2.39, 0.0, z_gnd + 1.04),
            (0.58, 0.68, 0.10),
            bn_f,
            MAT_ARMOR_DARK,
            bevel=0.018,
        )
        for by_st in (-0.22, 0.22):
            t_pc.add_cyl(
                (2.50, by_st, z_gnd + 1.10),
                0.055,
                0.050,
                0.06,
                "Z",
                bn_f,
                MAT_MECH,
                segs=24,
                bevel=0.008,
            )

        for bm, _, mat_idx, uv_mode, uv_params, sm_ang in t_pc.parts:
            bmesh.ops.transform(bm, matrix=toe_m, verts=bm.verts)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            if "center" in uv_params:
                uv_params = dict(uv_params)
                uv_params["center"] = toe_m @ uv_params["center"]
            f_pc.add_bm(bm, bn_f, mat_idx, uv_mode, uv_params, sm_ang)


def _build_single_leg(pc: PartCollector, spec: dict):
    key = spec["key"]
    sx = spec["sx"]
    hx = spec["hx"]
    hy = spec["hy"]
    kdz = spec["kdz"]

    bn_u = f"atat_{key}_upper"
    bn_l = f"atat_{key}_lower"
    bn_f = f"atat_{key}_foot"

    hip_w = Vector((hx, hy, HIP_Z))
    knee_w = Vector((hx, hy - kdz, KNEE_Z))
    ankle_w = Vector((hx, hy - kdz, ANKLE_Z))

    thigh_len = math.hypot(THIGH_DZ, kdz)
    rest_thigh_a = math.atan2(kdz, THIGH_DZ)

    # Unified lateral leg axis in local space (+X = outward from hull center)
    lx = 0.32

    def _place_leg_parts(local_pc: PartCollector, bone_name: str, target_mat: Matrix):
        mirror_m = Matrix.Diagonal((sx, 1.0, 1.0, 1.0))
        full_m = target_mat @ mirror_m
        for bm, _, mat_idx, uv_mode, uv_params, sm_ang in local_pc.parts:
            bmesh.ops.transform(bm, matrix=full_m, verts=bm.verts)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            if "center" in uv_params:
                uv_params = dict(uv_params)
                uv_params["center"] = full_m @ uv_params["center"]
            pc.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params, sm_ang)

    # 1. Upper leg: Multi-ringed hip hub + flanged I-beam thigh with waveguides
    u_pc = PartCollector()
    _build_hip_hub(u_pc, bn_u, lx)
    _build_thigh_girder(u_pc, bn_u, lx, thigh_len)
    mat_upper = Matrix.Translation(hip_w) @ Matrix.Rotation(-rest_thigh_a, 4, "X")
    _place_leg_parts(u_pc, bn_u, mat_upper)

    # 2. Lower leg: Multi-ringed knee hub + flanged I-beam shin + twin-cap ankle block
    l_pc = PartCollector()
    _build_knee_hub(l_pc, bn_l, lx)
    _build_shin_and_ankle(l_pc, bn_l, lx)
    _place_leg_parts(l_pc, bn_l, Matrix.Translation(knee_w))

    # 3. Foot: Curved wishbone caliper yokes + diagonal hydraulic piston + tall bell + 4 toes
    f_pc = PartCollector()
    _build_foot_caliper_piston_and_bell(f_pc, bn_f, lx)
    _place_leg_parts(f_pc, bn_f, Matrix.Translation(ankle_w))


def build_four_legs(pc: PartCollector):
    for spec in LEG_SPECS:
        _build_single_leg(pc, spec)
