#!/usr/bin/env python3
"""
Omega Squadrons - Wave 1 Photorealistic AAA Rebuild Builder #3
Tier-D Mandalore, Naboo, Republic Freighter & CIS Craft (Blender 5.3+).
Strictly 7-bit ASCII.

Builds and exports 5 film-reference AAA GLB craft with packed 2K PBR maps
(Albedo + Normal + ORM), visible cockpit interiors beneath EXT_CanopyGlass,
articulated 2-phase LandingGear, working wing-fold/gyro pivots, and exact
normalized Godot ShipCatalog metadata JSONs:
  1. twilight      -> assets/og/twilight.glb        (twilight.json)
  2. gauntlet      -> assets/og/gauntlet.glb        (gauntlet.json)
  3. fang_fighter  -> assets/og/fang_fighter.glb    (fang_fighter.json)
  4. naboo_cruiser -> assets/og/naboo_cruiser.glb   (naboo_cruiser.json)
  5. cis_shuttle   -> assets/fotg/cis-shuttle.glb   (cis_shuttle.json)

Coordinate Convention (Blender world space):
  -Y = Nose (Forward), +Y = Stern (Aft),
  +Z = Up,             -Z = Down,
  +X = Port (Left),    -X = Starboard (Right).
"""

import argparse
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import starfighter_aaa_lib as lib


# ===========================================================================
# Shared High-Detail AAA Geometry Helpers
# ===========================================================================

def smoothstep(edge0, edge1, x):
    if edge1 == edge0:
        return 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def finalize_mesh(name, bm, mat, parent=None, uv_scale=0.16, smooth_deg=36.0, location=(0.0, 0.0, 0.0)):
    """Finalize non-empty bmesh safely as a linked mesh object."""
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
        location=location,
    )


def add_open_surface(bm, rings, mat_idx=0, flip=False):
    """Build an open quad-grid surface from a list of open point strips."""
    vrings = [[bm.verts.new(Vector(p)) for p in r] for r in rings]
    if len(vrings) < 2:
        return
    n = len(vrings[0])
    for i in range(len(vrings) - 1):
        r0 = vrings[i]
        r1 = vrings[i + 1]
        for j in range(n - 1):
            try:
                if flip:
                    f = bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
                else:
                    f = bm.faces.new((r0[j], r1[j], r1[j + 1], r0[j + 1]))
                f.material_index = mat_idx
            except ValueError:
                pass


def add_curved_tube(bm, pts, radius, segs=24, mat_idx=0):
    """Chain smooth cylinders along a 3D polyline for canopy mullions and conduits."""
    for i in range(len(pts) - 1):
        p0 = Vector(pts[i])
        p1 = Vector(pts[i + 1])
        if (p1 - p0).length > 1e-4:
            lib.append_cylinder(bm, p0, p1, radius, radius, segs=segs, mat_idx=mat_idx)


def add_aaa_turbine_nozzle(
    bm_mech,
    bm_glow,
    center,
    radius,
    length=0.88,
    dir_vec=(0.0, 1.0, 0.0),
    vane_count=8,
    fin_count=8,
    mat_mech=0,
    mat_glow=0,
):
    """
    True hollow thick-walled beveled Star Wars ion thruster bell.
    Leaves the exhaust exit completely open so the recessed plasma core,
    silhouetted radial stator vanes, and central turbine cone remain 100%
    visible from aft and oblique angles (no opaque exit cap occlusion).
    Returns the exact world/local exhaust exit center point.
    """
    c = Vector(center)
    d = Vector(dir_vec).normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = up.cross(d).normalized()
    v = d.cross(u).normalized()

    # 1. Outer armored mounting collar
    lib.append_cylinder(
        bm_mech,
        c - d * (length * 0.44),
        c + d * (length * 0.08),
        radius * 1.20,
        radius * 1.12,
        segs=32,
        bevel=radius * 0.05,
        mat_idx=mat_mech,
    )

    # 2. External radial cooling fins around the shroud collar
    for k in range(fin_count):
        ang = (2.0 * math.pi * k) / fin_count
        rad = u * math.cos(ang) + v * math.sin(ang)
        fin_p0 = c - d * (length * 0.34) + rad * (radius * 1.15)
        fin_p1 = c + d * (length * 0.22) + rad * (radius * 1.07)
        lib.append_cylinder(
            bm_mech,
            fin_p0,
            fin_p1,
            radius * 0.055,
            radius * 0.038,
            segs=24,
            mat_idx=mat_mech,
        )

    # 3. Watertight hollow thick-walled exhaust nozzle bell (open exit at +0.52*L)
    bell_profile = [
        (0.02, 1.13),  # outer base (capped deep at front)
        (0.22, 1.08),  # outer mid barrel
        (0.42, 1.01),  # outer taper
        (0.50, 0.96),  # outer lip bevel
        (0.52, 0.91),  # lip crest
        (0.49, 0.85),  # inner lip bevel
        (0.26, 0.80),  # inner wall mid
        (0.10, 0.74),  # deep combustion chamber backplate (capped deep inside)
    ]
    segs = 32
    rings = []
    for t_frac, r_fac in bell_profile:
        ring = []
        base_pt = c + d * (length * t_frac)
        rr = radius * r_fac
        for s in range(segs):
            ang = (2.0 * math.pi * s) / segs
            pt = base_pt + (u * math.cos(ang) + v * math.sin(ang)) * rr
            ring.append(pt)
        rings.append(ring)
    lib.add_loft(bm_mech, rings, cap_start=True, cap_end=True, mat_idx=mat_mech)

    # 4. Recessed luminous ion plasma core + glowing throat emitter step
    if bm_glow is not None:
        lib.append_cylinder(
            bm_glow,
            c + d * (length * 0.13),
            c + d * (length * 0.27),
            radius * 0.76,
            radius * 0.74,
            segs=28,
            mat_idx=mat_glow,
        )
        lib.append_cylinder(
            bm_glow,
            c + d * (length * 0.25),
            c + d * (length * 0.34),
            radius * 0.58,
            radius * 0.44,
            segs=28,
            mat_idx=mat_glow,
        )

    # 5. Radial turbine stator vanes silhouetted in front of the glowing plasma
    for k in range(vane_count):
        ang = (2.0 * math.pi * k) / vane_count
        rad = u * math.cos(ang) + v * math.sin(ang)
        p_in = c + d * (length * 0.35) + rad * (radius * 0.24)
        p_out = c + d * (length * 0.42) + rad * (radius * 0.83)
        lib.append_cylinder(
            bm_mech,
            p_in,
            p_out,
            radius * 0.040,
            radius * 0.030,
            segs=24,
            mat_idx=mat_mech,
        )

    # 6. Central tapered turbine exhaust spinner cone
    lib.append_cylinder(
        bm_mech,
        c + d * (length * 0.26),
        c + d * (length * 0.47),
        radius * 0.27,
        radius * 0.06,
        segs=24,
        mat_idx=mat_mech,
    )

    return c + d * (length * 0.49)


def add_beveled_wing_loft(bm, stations, axis="X", side=1.0, mat_idx=0):
    """
    Loft a beveled hexagonal/chamfered military wing or fin across stations.
    For axis="X": each station is (span_x, y_le, y_te, z_c, half_thick, le_chamfer, te_chamfer).
    For axis="Z": each station is (span_z, y_le, y_te, x_c, half_thick, le_chamfer, te_chamfer).
    """
    rings = []
    for st in stations:
        span, y_le, y_te, c_off, ht, le_c, te_c = st
        chord = max(0.08, y_te - y_le)
        y1 = y_le + chord * le_c
        y2 = y_te - chord * te_c
        if y2 <= y1 + 0.01:
            ym = 0.5 * (y_le + y_te)
            y1 = ym - 0.005
            y2 = ym + 0.005
        # 8-point beveled airfoil hex profile (clean sharp-chamfered armor wing)
        prof = [
            (y_le, c_off + ht * 0.18),
            (y1, c_off + ht),
            (y2, c_off + ht * 0.92),
            (y_te, c_off + ht * 0.16),
            (y_te, c_off - ht * 0.16),
            (y2, c_off - ht * 0.92),
            (y1, c_off - ht),
            (y_le, c_off - ht * 0.18),
        ]
        if side < 0.0:
            prof = list(reversed(prof))
        if axis == "X":
            ring = [(span * side, py, pz) for (py, pz) in prof]
        else:
            ring = [(px, py, span) for (py, px) in prof]
        rings.append(ring)
    lib.add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)


def add_smooth_airfoil_wing_loft(bm, stations, side=1.0, segs=28, camber_fac=0.14, mat_idx=0):
    """
    Loft a seamless high-resolution NACA-inspired rounded airfoil wing (for Nubian liquid chrome).
    Each station is (abs_x, y_le, y_te, z_c, half_thick).
    """
    rings = []
    for abs_x, y_le, y_te, z_c, ht in stations:
        chord = max(0.06, y_te - y_le)
        ring = []
        for k in range(segs):
            th = (2.0 * math.pi * k) / segs
            u = 0.5 * (1.0 - math.cos(th))
            # Rounded leading edge, sleekly tapered trailing edge
            yt = math.sin(th) * (0.52 + 0.48 * (1.0 - 0.36 * u))
            cam = camber_fac * ht * math.sin(math.pi * u)
            py = y_le + u * chord
            pz = z_c + cam + yt * ht
            ring.append((abs_x * side, py, pz))
        if side < 0.0:
            ring.reverse()
        rings.append(ring)
    lib.add_loft(bm, rings, cap_start=True, cap_end=True, mat_idx=mat_idx)


def add_dual_turret(
    bm_hull,
    bm_mech,
    base_pos,
    radius=0.52,
    dir_vec=(0.0, -1.0, 0.0),
    barrel_len=2.15,
    barrel_r=0.068,
    barrel_sep=0.34,
    elev_z=0.34,
    use_laser_cannon=True,
):
    """
    Build a detailed Star Wars armored turret cupola with dual parallel barrels.
    Returns (left_tip, right_tip, center_tip) in the bmesh coordinate space.
    """
    bp = Vector(base_pos)
    d = Vector(dir_vec).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = d.cross(up).normalized()
    if right.length < 1e-4:
        right = Vector((1.0, 0.0, 0.0))

    # Armored turret ring collar
    lib.append_cylinder(
        bm_mech,
        bp - up * 0.08,
        bp + up * (radius * 0.28),
        radius * 1.14,
        radius * 1.04,
        segs=28,
        bevel=0.03,
    )
    # Armored beveled turret cupola dome
    lib.append_sphere(
        bm_hull,
        bp + up * (radius * 0.30),
        radius * 0.94,
        radius * 1.02,
        radius * 0.66,
        segs=28,
        rings=14,
    )
    # Recessed hatch ring on turret crown
    lib.append_cylinder(
        bm_mech,
        bp + up * (radius * 0.80),
        bp + up * (radius * 0.94),
        radius * 0.42,
        radius * 0.38,
        segs=24,
        bevel=0.02,
    )
    # Elevation trunnion cheeks
    for sx in (-1.0, 1.0):
        trun = bp + up * elev_z + right * (sx * barrel_sep * 0.55) + d * (radius * 0.35)
        lib.append_beveled_box(
            bm_mech,
            trun,
            (radius * 0.32, radius * 0.72, radius * 0.38),
            bevel=0.03,
        )

    tips = []
    for sx in (-1.0, 1.0):
        b0 = bp + up * elev_z + right * (sx * barrel_sep * 0.5) + d * (radius * 0.25)
        if use_laser_cannon:
            tip = lib.add_laser_cannon(bm_mech, b0, length=barrel_len, radius=barrel_r, dir_vec=d)
        else:
            lib.append_cylinder(bm_mech, b0, b0 + d * (barrel_len * 0.42), barrel_r * 1.55, barrel_r * 1.30, segs=24, bevel=barrel_r * 0.12)
            lib.append_cylinder(bm_mech, b0 + d * (barrel_len * 0.40), b0 + d * (barrel_len * 0.88), barrel_r * 0.95, barrel_r * 0.78, segs=24)
            lib.append_cylinder(bm_mech, b0 + d * (barrel_len * 0.86), b0 + d * barrel_len, barrel_r * 1.08, barrel_r * 1.20, segs=24, bevel=barrel_r * 0.08)
            tip = b0 + d * barrel_len
        tips.append(tip)
    center_tip = (tips[0] + tips[1]) * 0.5
    return tips[0], tips[1], center_tip


# ===========================================================================
# SHIP 1: Clone Wars G9 Rigger-Class Light Freighter "Twilight" (~24m extent)
# ===========================================================================

def build_twilight(out_glb, meta_json, tex_size=2048):
    lib.clear_scene()
    root = lib.make_empty("TwilightRoot")

    # 2K PBR Materials
    mat_hull = lib.make_pbr_hull_material(
        "Twilight_HullOffWhite",
        base_rgb=(0.74, 0.71, 0.63),
        accent_rgb=(0.64, 0.45, 0.22),
        metallic=0.22,
        roughness=0.58,
        weather=0.72,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=101,
    )
    mat_ochre = lib.make_pbr_hull_material(
        "Twilight_ArmorOchre",
        base_rgb=(0.62, 0.43, 0.21),
        accent_rgb=(0.44, 0.26, 0.15),
        metallic=0.26,
        roughness=0.60,
        weather=0.76,
        panel_scale=6,
        style="military",
        size=tex_size,
        seed=107,
    )
    mat_mech = lib.make_pbr_hull_material(
        "Twilight_Gunmetal",
        base_rgb=(0.24, 0.23, 0.22),
        accent_rgb=(0.34, 0.24, 0.17),
        metallic=0.72,
        roughness=0.46,
        weather=0.66,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=113,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.05, 0.08, 0.12), alpha=0.40)
    mat_ion = lib.make_emissive_material("Twilight_IonOrange", rgb=(1.0, 0.44, 0.08), strength=5.2)
    mat_em = lib.make_emissive_material("Twilight_BridgeGlow", rgb=(0.26, 0.86, 0.96), strength=3.6)

    bm_hull = bmesh.new()
    bm_ochre = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_ion = bmesh.new()
    bm_em = bmesh.new()

    # 1. Corellian Boxy-Beveled Asymmetric Main Freighter Hull (y = -4.3 to +6.55)
    hull_stations = [
        # (y, cx, cz, rx, rz, super_exp, flat_bot)
        (-4.35, 0.15, -0.05, 2.25, 1.48, 0.62, 0.55),
        (-3.40, 0.12, 0.18, 2.55, 1.66, 0.58, 0.58),
        (-1.80, 0.08, 0.24, 2.75, 1.76, 0.56, 0.62),
        (0.40, 0.05, 0.25, 2.82, 1.78, 0.56, 0.64),
        (2.80, 0.05, 0.22, 2.78, 1.74, 0.58, 0.64),
        (5.10, 0.08, 0.16, 2.66, 1.60, 0.60, 0.60),
        (6.45, 0.10, 0.10, 2.38, 1.38, 0.64, 0.55),
    ]
    hull_rings = [
        lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=fb)
        for (y, cx, cz, rx, rz, se, fb) in hull_stations
    ]
    lib.add_loft(bm_hull, hull_rings, cap_start=True, cap_end=True)

    # Heavy external Corellian transverse structural hull ribs wrapping over hull
    for yr in (-2.8, -1.1, 0.7, 2.5, 4.3, 5.7):
        lib.append_beveled_box(bm_ochre, (0.08, yr, 1.96), (4.45, 0.36, 0.26), bevel=0.05)
        lib.append_beveled_box(bm_mech, (0.08, yr, -1.48), (4.20, 0.34, 0.22), bevel=0.04)
        for sx in (-1.0, 1.0):
            lib.append_beveled_box(bm_mech, (sx * 2.78 + 0.05, yr, 0.22), (0.24, 0.36, 2.35), bevel=0.04)

    # Recessed industrial side cargo bay hatches + hydraulic frames
    for sx in (-1.0, 1.0):
        hx = sx * 2.74 + 0.06
        lib.append_beveled_box(bm_ochre, (hx, 1.55, 0.18), (0.22, 3.15, 1.85), bevel=0.05)
        lib.append_beveled_box(bm_mech, (hx + sx * 0.06, 1.55, 0.18), (0.14, 2.65, 1.35), bevel=0.03)
        for dy in (-0.85, 0.0, 0.85):
            lib.append_beveled_box(bm_hull, (hx + sx * 0.10, 1.55 + dy, 0.18), (0.10, 0.56, 1.10), bevel=0.025)
    # Ventral cargo loading bay doors + ribs
    lib.append_beveled_box(bm_ochre, (0.08, 0.65, -1.52), (3.10, 4.10, 0.22), bevel=0.05)
    lib.append_beveled_box(bm_mech, (0.08, 0.65, -1.60), (2.55, 3.45, 0.12), bevel=0.03)

    # Dorsal utility deck armor plates & sensor mast / comm dish (starboard-dorsal)
    lib.append_beveled_box(bm_ochre, (-1.15, 2.35, 2.02), (1.85, 3.60, 0.24), bevel=0.05)
    lib.append_beveled_box(bm_mech, (-1.35, 3.65, 2.28), (0.95, 1.25, 0.42), bevel=0.04)
    # Dorsal sensor mast + angled rectenna dish
    lib.append_cylinder(bm_mech, (-1.45, 3.80, 2.42), (-1.65, 4.05, 3.85), 0.14, 0.09, segs=24, bevel=0.02)
    lib.append_beveled_box(bm_ochre, (-1.65, 3.85, 3.88), (1.05, 0.16, 0.64), bevel=0.03, rot_euler=(0.18, 0.0, 0.22))
    lib.append_cylinder(bm_mech, (-1.65, 3.82, 3.88), (-1.65, 3.32, 3.92), 0.045, 0.022, segs=24)
    lib.append_cylinder(bm_mech, (-0.95, 3.45, 2.42), (-0.95, 3.45, 3.48), 0.055, 0.030, segs=24)

    # 2. Forward Armored Lower Bridge Prow & Open Multi-Pane Greenhouse Bridge
    # Lower solid armored chin below cockpit floor (z = -1.35 to -0.25)
    prow_stations = [
        (-7.25, 0.22, -0.58, 1.38, 0.42, 0.58, 0.60),
        (-6.10, 0.22, -0.68, 1.72, 0.56, 0.56, 0.62),
        (-4.30, 0.18, -0.78, 2.12, 0.68, 0.56, 0.62),
    ]
    lib.add_loft(
        bm_hull,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in prow_stations],
        cap_start=True,
        cap_end=True,
    )
    # Armored nose bumper & twin forward headlight / sensor pods
    lib.append_beveled_box(bm_ochre, (0.22, -7.28, -0.58), (2.45, 0.45, 0.58), bevel=0.06)
    for sx in (-1.0, 1.0):
        lib.append_cylinder(bm_mech, (0.22 + sx * 1.18, -6.95, -0.56), (0.22 + sx * 1.18, -7.45, -0.56), 0.18, 0.15, segs=24, bevel=0.02)
        lib.append_cylinder(bm_em, (0.22 + sx * 1.18, -7.44, -0.56), (0.22 + sx * 1.18, -7.49, -0.56), 0.11, 0.11, segs=24)

    # Recessed Bridge Interior (100% visible under sloped EXT_CanopyGlass)
    bx = 0.22
    # Cockpit deck floor + side sill consoles + rear cabin bulkhead
    lib.append_beveled_box(bm_mech, (bx, -5.45, -0.22), (2.85, 2.65, 0.18), bevel=0.03)
    lib.append_beveled_box(bm_mech, (bx, -4.18, 0.72), (3.20, 0.28, 1.85), bevel=0.04)
    # Pilot & copilot bucket seats + helmets + yokes
    for sx in (-0.64, 0.64):
        lib.append_beveled_box(bm_mech, (bx + sx, -5.05, 0.32), (0.58, 0.22, 0.92), bevel=0.05, rot_euler=(-0.18, 0.0, 0.0))
        lib.append_beveled_box(bm_mech, (bx + sx, -5.25, -0.02), (0.58, 0.56, 0.18), bevel=0.04)
        lib.append_sphere(bm_mech, (bx + sx, -5.18, 0.88), 0.20, 0.22, 0.23, segs=24, rings=14)
        lib.append_cylinder(bm_mech, (bx + sx, -5.65, 0.05), (bx + sx, -5.55, 0.50), 0.045, 0.04, segs=24)
    # Sloped wrap-around bridge control console + 3 glowing cyan MFD panels
    lib.append_beveled_box(bm_mech, (bx, -6.22, 0.18), (2.55, 0.78, 0.56), bevel=0.05, rot_euler=(0.35, 0.0, 0.0))
    for mx in (-0.75, 0.0, 0.75):
        lib.append_beveled_box(bm_em, (bx + mx, -5.98, 0.44), (0.56, 0.08, 0.24), bevel=0.015, rot_euler=(0.45, 0.0, 0.0))

    # Armored Bridge Roof Visor Hood (z = +1.72 to +1.96, y = -4.95 to -3.85)
    lib.append_beveled_box(bm_hull, (bx, -4.42, 1.82), (3.45, 1.25, 0.28), bevel=0.06)
    lib.append_beveled_box(bm_ochre, (bx, -4.85, 1.88), (3.30, 0.46, 0.18), bevel=0.04, rot_euler=(0.24, 0.0, 0.0))
    # Lower bridge armored cheek sills flanking glass
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_ochre, (bx + sx * 1.62, -5.45, 0.02), (0.36, 2.55, 0.55), bevel=0.04, rot_euler=(0.0, 0.0, sx * -0.14))

    # Sloped 5-Pane Glazed Bridge Canopy (EXT_CanopyGlass)
    # Lower rim along nose sill (y=-6.90.. -4.25), upper rim along roof visor (y=-5.00..-4.20)
    bot_arc = [
        (bx + 1.88, -4.25, 0.16),
        (bx + 1.66, -5.65, 0.02),
        (bx + 1.22, -6.78, -0.14),
        (bx + 0.00, -6.96, -0.18),
        (bx - 1.22, -6.78, -0.14),
        (bx - 1.66, -5.65, 0.02),
        (bx - 1.88, -4.25, 0.16),
    ]
    top_arc = [
        (bx + 1.68, -4.25, 1.74),
        (bx + 1.52, -4.78, 1.74),
        (bx + 1.04, -5.06, 1.72),
        (bx + 0.00, -5.14, 1.72),
        (bx - 1.04, -5.06, 1.72),
        (bx - 1.52, -4.78, 1.74),
        (bx - 1.68, -4.25, 1.74),
    ]
    mid_arc = [
        tuple(0.5 * (a[k] + b[k]) + (0.04 if k == 2 else 0.0) for k in range(3))
        for a, b in zip(bot_arc, top_arc)
    ]
    add_open_surface(bm_glass, [bot_arc, mid_arc, top_arc], flip=False)
    # Heavy Corellian beveled mullions framing all 5 canopy panes
    add_curved_tube(bm_mech, bot_arc, 0.085, segs=24)
    add_curved_tube(bm_mech, top_arc, 0.085, segs=24)
    for bpt, tpt in zip(bot_arc, top_arc):
        lib.append_cylinder(bm_mech, bpt, tpt, 0.072, 0.072, segs=24)

    # 3. Port/Aft Engine Nacelle Block + Twin Large Warm-Orange Ion Thrusters (AFT FACE ONLY!)
    # Seamless industrial nacelle block along port-aft hull (+X, y=-1.35 to +6.95)
    nac_stations = [
        (-1.35, 2.55, 0.22, 1.65, 1.12, 0.58, 0.45),
        (0.20, 2.58, 0.22, 1.85, 1.24, 0.56, 0.45),
        (3.60, 2.58, 0.20, 1.92, 1.26, 0.56, 0.45),
        (6.88, 2.52, 0.20, 1.98, 1.24, 0.60, 0.45),
    ]
    lib.add_loft(
        bm_hull,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in nac_stations],
        cap_start=True,
        cap_end=True,
    )
    # Forward armored intake shutters on nacelle front face (ZERO thruster clipping!)
    lib.append_beveled_box(bm_mech, (2.55, -1.42, 0.22), (2.75, 0.34, 1.78), bevel=0.05)
    for kz in range(5):
        lz = -0.38 + kz * 0.30
        lib.append_beveled_box(bm_ochre, (2.55, -1.56, lz), (2.42, 0.14, 0.12), bevel=0.02, rot_euler=(0.35, 0.0, 0.0))
    # Coolant conduits running along port flank of engine nacelle
    for cz_p in (-0.35, 0.22, 0.78):
        lib.append_cylinder(bm_mech, (4.52, -0.45, cz_p), (4.52, 6.40, cz_p), 0.11, 0.11, segs=24)
    # Aft armored thruster bulkhead frame plate at y = +6.90
    lib.append_beveled_box(bm_mech, (2.50, 6.85, 0.20), (3.85, 0.36, 2.25), bevel=0.05)

    # Twin large warm-orange sublight ion thruster bells cleanly mounted on AFT FACE (+Y)
    eng_pts = []
    for ex in (1.46, 3.54):
        ep = add_aaa_turbine_nozzle(
            bm_mech,
            bm_ion,
            center=(ex, 7.05, 0.20),
            radius=0.80,
            length=1.18,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            fin_count=6,
        )
        eng_pts.append(ep)

    # 4. Wing 1: Massive Tall Fixed Dorsal-Port Vertical Wing Fin (+X, +Z up to z=+14.6)
    # Armored wing-root spine socket atop port nacelle / hull junction
    lib.append_beveled_box(bm_ochre, (2.25, 1.15, 1.88), (1.65, 7.10, 0.92), bevel=0.10)
    lib.append_beveled_box(bm_mech, (2.25, 1.15, 2.30), (1.28, 6.65, 0.36), bevel=0.06)
    dorsal_stations = [
        # (span_z, y_le, y_te, x_c, half_thick, le_c, te_c)
        (2.15, -1.85, 4.95, 2.25, 0.42, 0.16, 0.18),
        (4.20, -1.35, 4.88, 2.60, 0.36, 0.16, 0.18),
        (6.80, -0.62, 4.80, 3.05, 0.30, 0.16, 0.18),
        (9.60, 0.22, 4.72, 3.55, 0.24, 0.16, 0.18),
        (12.40, 1.10, 4.65, 4.05, 0.18, 0.16, 0.18),
        (14.58, 1.82, 4.55, 4.44, 0.12, 0.18, 0.18),
    ]
    add_beveled_wing_loft(bm_hull, dorsal_stations, axis="Z", side=1.0)
    # Stepped ochre armor plates & industrial louver ribs on dorsal wing faces
    for (zs, y_c, ch, xs, th_p) in [
        (5.4, 2.25, 4.2, 2.82, 0.34),
        (8.6, 2.68, 3.4, 3.38, 0.27),
        (11.6, 3.05, 2.5, 3.92, 0.21),
    ]:
        for side_x in (-1.0, 1.0):
            lib.append_beveled_box(
                bm_ochre,
                (xs + side_x * (th_p + 0.04), y_c, zs),
                (0.11, ch * 0.72, 2.15),
                bevel=0.025,
                rot_euler=(0.0, 0.17, 0.0),
            )
    # Leading-edge armored dorsal fin spine + tip sensor probe
    lib.append_cylinder(bm_mech, (2.25, -1.80, 2.25), (4.42, 1.85, 14.50), 0.16, 0.09, segs=24)
    lib.append_cylinder(bm_mech, (4.44, 1.95, 14.48), (4.44, -0.25, 14.48), 0.055, 0.025, segs=24)

    # 5. Wing 2: Medium Angled Upper-Starboard Stabilizer Wing (-X, +Z) + Heavy Wingtip Cannon
    lib.append_beveled_box(bm_ochre, (-2.68, 0.65, 0.88), (1.05, 5.20, 1.05), bevel=0.08)
    stbd_stations = [
        # (abs_x, y_le, y_te, z_c, half_thick, le_c, te_c)
        (2.45, -1.75, 3.65, 0.85, 0.36, 0.16, 0.18),
        (4.60, -1.32, 3.45, 1.75, 0.30, 0.16, 0.18),
        (7.20, -0.75, 3.20, 2.88, 0.24, 0.16, 0.18),
        (9.45, -0.22, 3.00, 3.85, 0.19, 0.16, 0.18),
        (10.85, 0.12, 2.85, 4.45, 0.15, 0.18, 0.18),
    ]
    add_beveled_wing_loft(bm_hull, stbd_stations, axis="X", side=-1.0)
    # Layered ochre armor panels on upper/lower starboard wing
    for (ax, yc, zc, ch) in [(5.2, 1.15, 2.02, 3.2), (8.1, 1.35, 3.28, 2.4)]:
        lib.append_beveled_box(bm_ochre, (-ax, yc, zc + 0.26), (2.25, ch * 0.72, 0.10), bevel=0.025, rot_euler=(0.0, 0.41, 0.0))
        lib.append_beveled_box(bm_mech, (-ax, yc, zc - 0.24), (2.05, ch * 0.62, 0.09), bevel=0.02, rot_euler=(0.0, 0.41, 0.0))
    # Starboard wingtip armored cannon housing + heavy laser cannon (#1)
    lib.append_cylinder(bm_ochre, (-10.88, 2.75, 4.45), (-10.88, -0.45, 4.45), 0.32, 0.26, segs=28, bevel=0.04)
    c1_tip = lib.add_laser_cannon(bm_mech, (-10.88, -0.35, 4.45), length=3.20, radius=0.105, dir_vec=(0.0, -1.0, 0.0))

    # 6. Wing 3: Folding Starboard Ventral Main Wing Parented to Hinge Empty "WingVentral"
    hinge_pos = Vector((-2.58, 0.78, -0.78))
    # Fuselage-side mechanical hinge socket collar
    lib.append_cylinder(bm_mech, (-2.58, -1.65, -0.78), (-2.58, 3.15, -0.78), 0.44, 0.44, segs=28, bevel=0.05)

    wing_ventral = lib.make_empty("WingVentral", parent=root, location=hinge_pos)
    bm_wv_hull = bmesh.new()
    bm_wv_ochre = bmesh.new()
    bm_wv_mech = bmesh.new()

    # Wing-side hinge knuckle & actuator collar (in WingVentral local space)
    lib.append_cylinder(bm_wv_mech, (0.0, -2.15, 0.0), (0.0, 2.05, 0.0), 0.38, 0.38, segs=28, bevel=0.04)
    wv_stations = [
        # (abs_x_local, y_le_local, y_te_local, z_c_local, half_thick, le_c, te_c)
        (0.05, -2.25, 2.45, -0.05, 0.36, 0.16, 0.18),
        (1.65, -1.92, 2.40, -2.05, 0.30, 0.16, 0.18),
        (3.40, -1.48, 2.34, -4.28, 0.24, 0.16, 0.18),
        (5.15, -1.02, 2.28, -6.50, 0.19, 0.16, 0.18),
        (6.62, -0.58, 2.18, -8.38, 0.13, 0.18, 0.18),
    ]
    add_beveled_wing_loft(bm_wv_hull, wv_stations, axis="X", side=-1.0)
    # Ochre armor strips & mechanical vent ribs along ventral wing
    for (ax, yc, zc, ch) in [(2.1, 0.28, -2.62, 3.1), (4.6, 0.62, -5.80, 2.4)]:
        lib.append_beveled_box(bm_wv_ochre, (-ax, yc, zc), (0.14, ch * 0.70, 2.25), bevel=0.025, rot_euler=(0.0, -0.67, 0.0))
    # Leading-edge reinforcement bar
    lib.append_cylinder(bm_wv_mech, (-0.15, -2.20, -0.15), (-6.58, -0.55, -8.35), 0.13, 0.075, segs=24)
    # Ventral folding wing heavy laser cannon (#2) mounted cleanly at mid-span pod
    lib.append_cylinder(bm_wv_ochre, (-3.45, 1.35, -4.35), (-3.45, -1.25, -4.35), 0.26, 0.22, segs=24, bevel=0.03)
    c2_local = lib.add_laser_cannon(bm_wv_mech, (-3.45, -1.15, -4.35), length=3.00, radius=0.095, dir_vec=(0.0, -1.0, 0.0))
    c2_tip = hinge_pos + c2_local

    finalize_mesh("Twilight_WingVentral_Hull", bm_wv_hull, mat_hull, parent=wing_ventral, uv_scale=0.14)
    finalize_mesh("Twilight_WingVentral_Ochre", bm_wv_ochre, mat_ochre, parent=wing_ventral, uv_scale=0.14)
    finalize_mesh("Twilight_WingVentral_Mech", bm_wv_mech, mat_mech, parent=wing_ventral, uv_scale=0.18)

    # 7. Dorsal Twin-Cannon Turret (Cannons #3 & #4 + dorsal_turret_pt) & Rear Defense Turret
    c3_tip, c4_tip, dorsal_turret_pt = add_dual_turret(
        bm_ochre,
        bm_mech,
        base_pos=(0.15, -1.85, 2.02),
        radius=0.58,
        dir_vec=(0.0, -1.0, 0.0),
        barrel_len=2.35,
        barrel_r=0.072,
        barrel_sep=0.62,
        elev_z=0.38,
        use_laser_cannon=True,
    )
    _, _, rear_turret_pt = add_dual_turret(
        bm_ochre,
        bm_mech,
        base_pos=(-1.35, 6.22, 1.48),
        radius=0.42,
        dir_vec=(0.0, 1.0, 0.0),
        barrel_len=1.48,
        barrel_r=0.055,
        barrel_sep=0.40,
        elev_z=0.28,
        use_laser_cannon=False,
    )

    # Finalize fixed meshes
    finalize_mesh("Twilight_Hull", bm_hull, mat_hull, parent=root, uv_scale=0.14)
    finalize_mesh("Twilight_OchreArmor", bm_ochre, mat_ochre, parent=root, uv_scale=0.15)
    finalize_mesh("Twilight_MechDetails", bm_mech, mat_mech, parent=root, uv_scale=0.20)
    finalize_mesh("Twilight_CanopyGlass", bm_glass, mat_glass, parent=root, uv_scale=0.25, smooth_deg=25.0)
    finalize_mesh("Twilight_IonGlow", bm_ion, mat_ion, parent=root, uv_scale=0.30)
    finalize_mesh("Twilight_BridgeEmissive", bm_em, mat_em, parent=root, uv_scale=0.30)

    # 8. Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        root,
        mat_hull,
        mat_mech,
        nose_pt=(0.22, -4.55, -1.42),
        left_pt=(2.25, 2.85, -1.42),
        right_pt=(-1.85, 2.85, -1.42),
        ground_z=-4.15,
        pad_scale=1.65,
    )

    cannon_pts = [c1_tip, c2_tip, c3_tip, c4_tip]
    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=eng_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 2: Mandalorian Kom'rk-Class Gauntlet Fighter / Transport (~16.5m)
# ===========================================================================

def build_gauntlet(out_glb, meta_json, tex_size=2048):
    lib.clear_scene()
    root = lib.make_empty("GauntletRoot")

    # 2K PBR Materials (Mandalorian Slate-Grey, Nite Owl Cobalt-Blue, Weathered Titanium)
    mat_slate = lib.make_pbr_hull_material(
        "Gauntlet_SlateGrey",
        base_rgb=(0.45, 0.49, 0.54),
        accent_rgb=(0.16, 0.30, 0.54),
        metallic=0.34,
        roughness=0.50,
        weather=0.52,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=201,
    )
    mat_blue = lib.make_pbr_hull_material(
        "Gauntlet_NiteOwlBlue",
        base_rgb=(0.14, 0.30, 0.56),
        accent_rgb=(0.72, 0.76, 0.80),
        metallic=0.28,
        roughness=0.48,
        weather=0.48,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=207,
    )
    mat_mech = lib.make_pbr_hull_material(
        "Gauntlet_Titanium",
        base_rgb=(0.23, 0.26, 0.30),
        metallic=0.76,
        roughness=0.38,
        weather=0.44,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=213,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.07, 0.14), alpha=0.38)
    mat_ion = lib.make_emissive_material("Gauntlet_IonCyan", rgb=(0.28, 0.88, 1.0), strength=5.2)
    mat_em = lib.make_emissive_material("Gauntlet_CockpitEm", rgb=(0.30, 0.86, 1.0), strength=3.6)

    bm_slate = bmesh.new()
    bm_blue = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_ion = bmesh.new()
    bm_em = bmesh.new()

    # 1. Twin-Mandible Armored Forward Prow (y = -7.65 to -1.95)
    for side in (-1.0, 1.0):
        mand_stations = [
            # (y, cx, cz, rx, rz, se, fb)
            (-7.62, side * 1.02, -0.02, 0.24, 0.22, 0.55, 0.30),
            (-6.80, side * 1.14, 0.00, 0.42, 0.36, 0.56, 0.35),
            (-5.40, side * 1.32, 0.04, 0.58, 0.48, 0.58, 0.40),
            (-3.60, side * 1.48, 0.08, 0.72, 0.62, 0.60, 0.45),
            (-2.05, side * 1.35, 0.06, 0.88, 0.74, 0.62, 0.45),
        ]
        lib.add_loft(
            bm_slate,
            [lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in mand_stations],
            cap_start=True,
            cap_end=True,
        )
        # Nite Owl cobalt-blue dorsal cheek armor stripe on each mandible
        lib.append_beveled_box(
            bm_blue,
            (side * 1.24, -5.05, 0.48),
            (0.68, 3.85, 0.14),
            bevel=0.03,
            rot_euler=(0.06, side * -0.14, side * -0.08),
        )
        # Recessed forward sensor/cooling vent slats on mandible outer face
        lib.append_beveled_box(
            bm_mech,
            (side * 1.98, -4.15, 0.08),
            (0.18, 2.25, 0.44),
            bevel=0.03,
            rot_euler=(0.0, 0.0, side * -0.08),
        )
        # Armored inner mandible chin keel guard
        lib.append_beveled_box(
            bm_mech,
            (side * 1.18, -5.95, -0.34),
            (0.50, 2.45, 0.20),
            bevel=0.03,
            rot_euler=(0.0, 0.0, side * -0.08),
        )

    # Central Armored Nose Bridge Cross-Keel beneath the Cockpit (y = -5.05 to -1.75)
    lib.append_beveled_box(bm_slate, (0.0, -3.45, -0.34), (2.45, 3.25, 0.74), bevel=0.12)
    lib.append_beveled_box(bm_mech, (0.0, -3.55, -0.76), (1.75, 2.75, 0.24), bevel=0.04)

    # 2. Recessed Forward Cockpit Canopy + Mandalorian Mullions + Pilot Interior
    # Placed between mandibles (y = -4.65 to -1.85), clear above lower keel
    lib.add_cockpit_interior_and_canopy(
        bm_blue,
        bm_mech,
        bm_glass,
        bm_em,
        center=(0.0, -3.30, 0.34),
        rx=0.92,
        ry=1.42,
        rz=0.78,
        style="fighter",
    )
    # Armored cockpit coaming cheeks & rear headrest cowling
    lib.append_beveled_box(bm_slate, (0.0, -1.92, 0.68), (1.82, 0.82, 0.88), bevel=0.12)
    lib.append_beveled_box(bm_blue, (0.0, -1.88, 1.12), (1.12, 0.92, 0.24), bevel=0.05)

    # 3. Cylindrical Gyroscopic Core Spine (y = -1.95 to +3.15, r <= 1.12m for 90-deg WingRotor clearance!)
    spine_stations = [
        (-2.05, 0.0, 0.0, 1.10, 1.06, 0.96, 0.0),
        (-1.15, 0.0, 0.0, 1.10, 1.10, 1.00, 0.0),
        (0.40, 0.0, 0.0, 1.12, 1.12, 1.00, 0.0),
        (1.95, 0.0, 0.0, 1.10, 1.10, 1.00, 0.0),
        (3.15, 0.0, 0.0, 1.18, 1.12, 0.92, 0.0),
    ]
    lib.add_loft(
        bm_mech,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in spine_stations],
        cap_start=True,
        cap_end=True,
    )
    # Machined gyro bearing race rings fore and aft of rotor collar
    for y_race in (-1.35, 2.25):
        lib.append_cylinder(bm_slate, (0.0, y_race - 0.18, 0.0), (0.0, y_race + 0.18, 0.0), 1.24, 1.24, segs=32, bevel=0.04)

    # 4. Armored Aft Troop Bay & Twin Wide Cyan Ion Thruster Housings (y = +3.05 to +7.50)
    aft_stations = [
        (2.95, 0.0, 0.04, 1.38, 1.14, 0.78, 0.25),
        (4.10, 0.0, 0.08, 2.08, 1.26, 0.64, 0.40),
        (5.55, 0.0, 0.08, 2.34, 1.28, 0.58, 0.45),
        (6.85, 0.0, 0.06, 2.26, 1.16, 0.58, 0.45),
        (7.45, 0.0, 0.06, 2.02, 0.98, 0.62, 0.42),
    ]
    lib.add_loft(
        bm_slate,
        [lib.ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in aft_stations],
        cap_start=True,
        cap_end=True,
    )
    # Nite Owl blue dorsal spine armor & twin armored aft stabilizer fins
    lib.append_beveled_box(bm_blue, (0.0, 5.15, 1.34), (1.35, 3.65, 0.26), bevel=0.06)
    lib.append_beveled_box(bm_mech, (0.0, 5.30, 1.54), (0.48, 2.85, 0.22), bevel=0.04)
    # Troop drop-bay ventral hatch & side boarding hatches
    lib.append_beveled_box(bm_mech, (0.0, 5.10, -1.04), (2.25, 2.85, 0.20), bevel=0.04)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_blue, (sx * 2.28, 5.25, 0.14), (0.24, 2.45, 1.12), bevel=0.04)
        # Wide armored aft thruster shroud hoods framing the twin cyan bells
        lib.append_beveled_box(bm_mech, (sx * 1.24, 7.12, 0.06), (1.72, 0.72, 1.56), bevel=0.06)

    # 2 Wide Aft Cyan Ion Exhaust Thrusters
    eng_pts = []
    for sx in (-1.0, 1.0):
        ep = add_aaa_turbine_nozzle(
            bm_mech,
            bm_ion,
            center=(sx * 1.24, 7.18, 0.06),
            radius=0.66,
            length=1.02,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            fin_count=6,
        )
        eng_pts.append(ep)

    # 5. Heavy Forward Laser Cannons Integrated into Twin Nose Mandibles
    c_right = lib.add_laser_cannon(bm_mech, (-1.18, -4.65, -0.18), length=3.15, radius=0.090, dir_vec=(0.0, -1.0, 0.0))
    c_left = lib.add_laser_cannon(bm_mech, (1.18, -4.65, -0.18), length=3.15, radius=0.090, dir_vec=(0.0, -1.0, 0.0))
    cannon_pts = [c_right, c_left]

    # 6. Rotating Gyroscopic Twin Swept Wings Parented to "WingRotor" at (0, 0.4, 0)
    rotor_pos = Vector((0.0, 0.4, 0.0))
    wing_rotor = lib.make_empty("WingRotor", parent=root, location=rotor_pos)
    bm_wr_slate = bmesh.new()
    bm_wr_blue = bmesh.new()
    bm_wr_mech = bmesh.new()

    # Heavy cylindrical gyroscopic rotor collar wrapping the core spine (closed watertight annulus)
    collar_profile = [
        (-1.52, 1.38),
        (-1.25, 1.48),
        (1.30, 1.48),
        (1.62, 1.36),
        (1.56, 1.18),
        (-1.46, 1.18),
        (-1.52, 1.38),
    ]
    c_rings = []
    for cy_l, cr in collar_profile:
        c_rings.append([(math.cos(2.0 * math.pi * s / 32) * cr, cy_l, math.sin(2.0 * math.pi * s / 32) * cr) for s in range(32)])
    lib.add_loft(bm_wr_mech, c_rings, cap_start=False, cap_end=False)
    # Beveled outer slate-grey collar armor retaining rings
    lib.append_cylinder(bm_wr_slate, (0.0, -1.45, 0.0), (0.0, -0.95, 0.0), 1.54, 1.54, segs=32, bevel=0.04)
    lib.append_cylinder(bm_wr_slate, (0.0, 1.02, 0.0), (0.0, 1.52, 0.0), 1.54, 1.54, segs=32, bevel=0.04)

    # Twin Mandalorian Swept Trapezoidal Wings (wingtip-to-wingtip = 16.5m)
    for side in (-1.0, 1.0):
        # Armored wing-root fairing shoulder socket
        lib.append_beveled_box(bm_wr_slate, (side * 1.62, 0.05, 0.0), (1.10, 3.25, 0.92), bevel=0.10)
        # Lofted beveled wing core (local x out to +-8.25m!)
        w_stations = [
            # (abs_x, y_le, y_te, z_c, half_thick, le_c, te_c)
            (1.35, -1.65, 1.95, 0.00, 0.36, 0.16, 0.18),
            (2.85, -2.05, 2.25, 0.00, 0.30, 0.15, 0.18),
            (4.65, -1.45, 2.55, 0.00, 0.24, 0.15, 0.18),
            (6.55, -0.58, 2.82, 0.00, 0.18, 0.16, 0.18),
            (8.18, 0.32, 3.02, 0.00, 0.12, 0.18, 0.18),
        ]
        add_beveled_wing_loft(bm_wr_slate, w_stations, axis="X", side=side)

        # Layered beveled trapezoidal Nite Owl cobalt-blue armor plates (top & bottom)
        for sz in (-1.0, 1.0):
            lib.append_beveled_box(
                bm_wr_blue,
                (side * 3.55, 0.25, sz * 0.27),
                (2.45, 2.65, 0.10),
                bevel=0.03,
                rot_euler=(0.0, 0.0, side * 0.24),
            )
            lib.append_beveled_box(
                bm_wr_blue,
                (side * 6.05, 1.10, sz * 0.19),
                (2.25, 2.05, 0.08),
                bevel=0.025,
                rot_euler=(0.0, 0.0, side * 0.34),
            )
            # Mechanical wing spar rib groove plates
            lib.append_beveled_box(
                bm_wr_mech,
                (side * 4.85, 0.72, sz * 0.23),
                (0.32, 2.75, 0.10),
                bevel=0.02,
                rot_euler=(0.0, 0.0, side * 0.16),
            )

        # Sculpted leading-edge air-scoops / intake cowls at mid-wing
        lib.append_beveled_box(bm_wr_mech, (side * 3.25, -1.92, 0.0), (1.15, 0.88, 0.56), bevel=0.06, rot_euler=(0.0, 0.0, side * -0.14))
        lib.append_beveled_box(bm_wr_blue, (side * 3.25, -1.78, 0.28), (1.18, 0.78, 0.12), bevel=0.03, rot_euler=(0.0, 0.0, side * -0.14))
        lib.append_beveled_box(bm_wr_blue, (side * 3.25, -1.78, -0.28), (1.18, 0.78, 0.12), bevel=0.03, rot_euler=(0.0, 0.0, side * -0.14))
        # Recessed dark scoop intake slats
        for kz in (-0.12, 0.0, 0.12):
            lib.append_beveled_box(bm_wr_mech, (side * 3.25, -2.30, kz), (0.88, 0.12, 0.05), bevel=0.01)

        # Wingtip stabilizer fins (upper & lower canted blades at x = +-8.18)
        tip_poly = [
            (0.18, -0.12),
            (1.35, -0.82),
            (3.18, -0.68),
            (3.10, 0.68),
            (1.35, 0.82),
            (0.18, 0.12),
        ]
        lib.append_prism_extrude(
            bm_wr_blue,
            tip_poly,
            -0.08,
            0.08,
            bevel=0.025,
            segs=2,
            axis="X",
            offset=(side * 8.18, 0.0, 0.0),
        )
        lib.append_cylinder(bm_wr_mech, (side * 8.18, 0.28, 0.0), (side * 8.18, -0.45, 0.0), 0.11, 0.045, segs=24)

    finalize_mesh("Gauntlet_WingRotor_Slate", bm_wr_slate, mat_slate, parent=wing_rotor, uv_scale=0.14)
    finalize_mesh("Gauntlet_WingRotor_Blue", bm_wr_blue, mat_blue, parent=wing_rotor, uv_scale=0.15)
    finalize_mesh("Gauntlet_WingRotor_Mech", bm_wr_mech, mat_mech, parent=wing_rotor, uv_scale=0.20)

    # Finalize fixed fuselage meshes
    finalize_mesh("Gauntlet_HullSlate", bm_slate, mat_slate, parent=root, uv_scale=0.15)
    finalize_mesh("Gauntlet_ArmorBlue", bm_blue, mat_blue, parent=root, uv_scale=0.16)
    finalize_mesh("Gauntlet_MechTitanium", bm_mech, mat_mech, parent=root, uv_scale=0.20)
    finalize_mesh("Gauntlet_CanopyGlass", bm_glass, mat_glass, parent=root, uv_scale=0.25, smooth_deg=28.0)
    finalize_mesh("Gauntlet_IonGlow", bm_ion, mat_ion, parent=root, uv_scale=0.30)
    finalize_mesh("Gauntlet_CockpitEmissive", bm_em, mat_em, parent=root, uv_scale=0.30)

    # 7. Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        root,
        mat_slate,
        mat_mech,
        nose_pt=(0.0, -4.35, -0.82),
        left_pt=(1.75, 4.75, -1.04),
        right_pt=(-1.75, 4.75, -1.04),
        ground_z=-2.85,
        pad_scale=1.22,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=eng_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 3: Mandalorian Protectorate Fang Fighter (~10.6m extent)
# ===========================================================================

def build_fang_fighter(out_glb, meta_json, tex_size=2048):
    lib.clear_scene()
    root = lib.make_empty("FangFighterRoot")

    # 2K PBR Materials (Concord Dawn Cool-Blue, Matte Light-Slate, Dark Charcoal - ZERO glitter plastic!)
    mat_slate = lib.make_pbr_hull_material(
        "Fang_MatteSlate",
        base_rgb=(0.56, 0.60, 0.64),
        accent_rgb=(0.24, 0.42, 0.58),
        metallic=0.18,
        roughness=0.58,
        weather=0.45,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=301,
    )
    mat_blue = lib.make_pbr_hull_material(
        "Fang_ConcordBlue",
        base_rgb=(0.21, 0.41, 0.59),
        accent_rgb=(0.68, 0.72, 0.76),
        metallic=0.20,
        roughness=0.55,
        weather=0.42,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=307,
    )
    mat_char = lib.make_pbr_hull_material(
        "Fang_Charcoal",
        base_rgb=(0.17, 0.19, 0.22),
        metallic=0.62,
        roughness=0.44,
        weather=0.42,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=313,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.03, 0.06, 0.11), alpha=0.38)
    mat_ion = lib.make_emissive_material("Fang_IonCyan", rgb=(0.26, 0.88, 1.0), strength=5.0)
    mat_em = lib.make_emissive_material("Fang_HudEm", rgb=(0.30, 0.92, 1.0), strength=3.6)

    bm_slate = bmesh.new()
    bm_blue = bmesh.new()
    bm_char = bmesh.new()
    bm_glass = bmesh.new()
    bm_ion = bmesh.new()
    bm_em = bmesh.new()

    # 1. Razor-Sleek Aggressive Dart Fuselage with Recessed Flush Cockpit Tub (y = -5.25 to +3.95)
    fuse_specs = [
        # (y, rx, rz, cz, super_exp, cut_y)
        (-5.25, 0.05, 0.04, -0.04, 0.75, 0.0),
        (-4.55, 0.22, 0.14, -0.04, 0.72, 0.0),
        (-3.55, 0.48, 0.28, -0.02, 0.68, 0.0),
        (-2.55, 0.74, 0.44, 0.02, 0.66, 0.0),
        (-2.15, 0.84, 0.54, 0.06, 0.68, 0.35),
        (-1.60, 0.90, 0.62, 0.08, 0.72, 1.00),
        (-0.85, 0.88, 0.64, 0.08, 0.76, 1.00),
        (-0.25, 0.82, 0.62, 0.06, 0.86, 0.25),
        (0.15, 0.72, 0.68, 0.00, 0.98, 0.0),   # Cylindrical gyro core begins
        (0.80, 0.70, 0.70, 0.00, 1.00, 0.0),   # WingRotor center
        (1.65, 0.72, 0.70, 0.00, 0.98, 0.0),
        (2.45, 0.88, 0.62, 0.04, 0.74, 0.0),   # Stern thruster housing
        (3.35, 0.94, 0.56, 0.04, 0.66, 0.0),
        (3.88, 0.88, 0.48, 0.04, 0.66, 0.0),
    ]
    fuse_rings = []
    segs = 28
    for (y, rx, rz, cz, se, cut_y) in fuse_specs:
        ring = []
        for s in range(segs):
            ang = (2.0 * math.pi * s) / segs
            ca = math.cos(ang)
            sa = math.sin(ang)
            sx = math.copysign(abs(ca) ** se, ca)
            sz = math.copysign(abs(sa) ** se, sa)
            px = sx * rx
            pz = cz + sz * rz
            # Smoothly recess upper crown in cockpit zone so interior is 100% visible
            if cut_y > 0.0 and sa > 0.22:
                ca_m = smoothstep(0.22, 0.48, sa) * cut_y
                pz = pz * (1.0 - ca_m) + min(pz, 0.14) * ca_m
            ring.append((px, y, pz))
        fuse_rings.append(ring)
    lib.add_loft(bm_slate, fuse_rings, cap_start=True, cap_end=True)

    # Concord Dawn armored nose cheek strakes & dorsal spine ridge
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(
            bm_blue,
            (sx * 0.56, -3.15, -0.02),
            (0.28, 2.35, 0.24),
            bevel=0.04,
            rot_euler=(0.0, 0.0, sx * 0.21),
        )
        # Wing-root cannon cheek pods
        lib.append_beveled_box(
            bm_char,
            (sx * 0.88, -1.55, -0.10),
            (0.28, 1.35, 0.30),
            bevel=0.04,
            rot_euler=(0.0, 0.0, sx * 0.06),
        )
    # Sculpted dorsal spine ridge running aft from cockpit headrest to stern
    spine_poly = [
        (-0.22, 0.58),
        (0.18, 0.88),
        (1.65, 0.72),
        (3.75, 0.64),
        (3.82, 0.38),
        (-0.18, 0.38),
    ]
    lib.append_prism_extrude(bm_blue, spine_poly, -0.14, 0.14, bevel=0.03, segs=2, axis="X")
    # Armored ventral intake scoop & aft stern dorsal vent grilles
    lib.append_beveled_box(bm_char, (0.0, -2.95, -0.44), (0.64, 1.65, 0.22), bevel=0.04)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_char, (sx * 0.58, 2.95, 0.54), (0.36, 1.12, 0.14), bevel=0.025)

    # 2. Sleek Recessed Flush Cockpit Interior + EXT_CanopyGlass + Thin Mullions
    cy = -1.25
    # Cockpit interior tub, pilot seat, Mandalorian helmet silhouette, glowing cyan HUD
    lib.append_beveled_box(bm_char, (0.0, cy + 0.05, 0.14), (0.86, 1.68, 0.12), bevel=0.02)
    lib.append_beveled_box(bm_char, (0.0, cy + 0.42, 0.42), (0.48, 0.16, 0.56), bevel=0.04, rot_euler=(-0.28, 0.0, 0.0))
    lib.append_sphere(bm_blue, (0.0, cy + 0.25, 0.58), 0.17, 0.19, 0.19, segs=24, rings=14)
    lib.append_beveled_box(bm_char, (0.0, cy - 0.58, 0.28), (0.72, 0.38, 0.26), bevel=0.03, rot_euler=(0.32, 0.0, 0.0))
    lib.append_beveled_box(bm_em, (0.0, cy - 0.46, 0.39), (0.50, 0.06, 0.14), bevel=0.01, rot_euler=(0.40, 0.0, 0.0))

    # Flush streamlined canopy dome (EXT_CanopyGlass)
    c_stations = [
        (-2.32, 0.22, 0.14, 0.32),
        (-1.88, 0.56, 0.44, 0.30),
        (-1.30, 0.66, 0.58, 0.28),
        (-0.68, 0.62, 0.56, 0.28),
        (-0.12, 0.42, 0.38, 0.34),
        (0.18, 0.18, 0.16, 0.42),
    ]
    c_segs = 20
    c_rings = []
    for (yc, rxc, rzc, z0) in c_stations:
        ring = []
        for k in range(c_segs):
            ang = math.radians(-8.0 + (196.0 * k) / (c_segs - 1))
            ring.append((math.cos(ang) * rxc, yc, z0 + math.sin(ang) * rzc))
        c_rings.append(ring)
    add_open_surface(bm_glass, c_rings, flip=False)

    # Crisp thin canopy mullions (2 curved hoops + 2 sleek swept longitudinal ribs)
    for (yh, rxh, rzh, z0h) in [(-1.72, 0.61, 0.50, 0.29), (-0.75, 0.64, 0.58, 0.28)]:
        hoop = [
            (math.cos(math.radians(-6.0 + 192.0 * k / 10.0)) * rxh, yh, z0h + math.sin(math.radians(-6.0 + 192.0 * k / 10.0)) * rzh)
            for k in range(11)
        ]
        add_curved_tube(bm_char, hoop, 0.028, segs=24)
    for sx in (-0.42, 0.42):
        rib = [
            (sx * 0.34, -2.28, 0.39),
            (sx * 0.68, -1.62, 0.72),
            (sx * 0.68, -0.78, 0.80),
            (sx * 0.38, 0.06, 0.58),
        ]
        add_curved_tube(bm_char, rib, 0.026, segs=24)

    # 3. Forward Wing-Root Cheek Laser Cannons (2 crisp cannons)
    c_right = lib.add_laser_cannon(bm_char, (-0.88, -1.65, -0.10), length=2.35, radius=0.062, dir_vec=(0.0, -1.0, 0.0))
    c_left = lib.add_laser_cannon(bm_char, (0.88, -1.65, -0.10), length=2.35, radius=0.062, dir_vec=(0.0, -1.0, 0.0))
    cannon_pts = [c_right, c_left]

    # 4. Inner Core Aft Cyan Ion Thrusters (2 of 4 nozzles)
    eng_pts = []
    for sx in (-1.0, 1.0):
        ep = add_aaa_turbine_nozzle(
            bm_char,
            bm_ion,
            center=(sx * 0.43, 3.78, 0.04),
            radius=0.31,
            length=0.58,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            fin_count=6,
        )
        eng_pts.append(ep)

    # 5. Gyroscopic Rotating Swept Arrowhead Wings Parented to "WingRotor"
    rotor_pos = Vector((0.0, 0.80, 0.0))
    wing_rotor = lib.make_empty("WingRotor", parent=root, location=rotor_pos)
    bm_wr_slate = bmesh.new()
    bm_wr_blue = bmesh.new()
    bm_wr_char = bmesh.new()
    bm_wr_ion = bmesh.new()

    # Machined cylindrical gyro-bearing ring around the core waist
    lib.append_cylinder(bm_wr_char, (0.0, -0.68, 0.0), (0.0, 0.88, 0.0), 0.86, 0.86, segs=32, bevel=0.04)
    lib.append_cylinder(bm_wr_slate, (0.0, -0.58, 0.0), (0.0, -0.22, 0.0), 0.94, 0.94, segs=32, bevel=0.03)
    lib.append_cylinder(bm_wr_slate, (0.0, 0.42, 0.0), (0.0, 0.78, 0.0), 0.94, 0.94, segs=32, bevel=0.03)

    # Twin Swept Arrowhead Wings (wingspan = 10.6m, x_local out to +-5.30m!)
    for side in (-1.0, 1.0):
        # Armored wing root collar fairing
        lib.append_beveled_box(bm_wr_slate, (side * 1.15, 0.15, 0.0), (0.85, 2.35, 0.56), bevel=0.08)

        # Swept arrowhead wing loft
        fw_stations = [
            # (abs_x, y_le, y_te, z_c, half_thick, le_c, te_c)
            (0.86, -1.10, 1.75, 0.00, 0.24, 0.16, 0.18),
            (1.72, -1.68, 2.08, 0.00, 0.20, 0.16, 0.18),
            (2.85, -1.12, 1.55, 0.00, 0.16, 0.15, 0.18),
            (4.10, -0.25, 1.68, 0.00, 0.12, 0.16, 0.18),
            (5.28, 0.88, 2.15, 0.00, 0.07, 0.18, 0.18),
        ]
        add_beveled_wing_loft(bm_wr_slate, fw_stations, axis="X", side=side)

        # Dual-edge sculpted beveled leading/trailing Concord Dawn blue armor fins
        for sz in (-1.0, 1.0):
            lib.append_beveled_box(
                bm_wr_blue,
                (side * 2.55, 0.18, sz * 0.17),
                (1.85, 1.95, 0.07),
                bevel=0.02,
                rot_euler=(0.0, 0.0, side * 0.46),
            )
            lib.append_beveled_box(
                bm_wr_blue,
                (side * 4.08, 0.72, sz * 0.12),
                (1.72, 1.25, 0.06),
                bevel=0.02,
                rot_euler=(0.0, 0.0, side * 0.58),
            )
            # Crisp charcoal leading-edge dual-blade bevel strip
            lib.append_cylinder(
                bm_wr_char,
                (side * 1.72, -1.62, sz * 0.05),
                (side * 5.25, 0.90, sz * 0.03),
                0.055,
                0.032,
                segs=24,
            )

        # Sculpted trailing outboard thruster fairing pod + outer cyan ion bell (nozzles 3 & 4)
        pod_stations = [
            (0.65, side * 1.95, 0.0, 0.34, 0.28, 0.66, 0.0),
            (1.65, side * 1.95, 0.0, 0.42, 0.34, 0.68, 0.0),
            (2.62, side * 1.95, 0.0, 0.40, 0.34, 0.76, 0.0),
        ]
        lib.add_loft(
            bm_wr_char,
            [lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in pod_stations],
            cap_start=True,
            cap_end=True,
        )
        ep_local = add_aaa_turbine_nozzle(
            bm_wr_char,
            bm_wr_ion,
            center=(side * 1.95, 2.74, 0.0),
            radius=0.32,
            length=0.58,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            fin_count=6,
        )
        eng_pts.append(rotor_pos + ep_local)

    finalize_mesh("Fang_WingRotor_Slate", bm_wr_slate, mat_slate, parent=wing_rotor, uv_scale=0.18)
    finalize_mesh("Fang_WingRotor_Blue", bm_wr_blue, mat_blue, parent=wing_rotor, uv_scale=0.18)
    finalize_mesh("Fang_WingRotor_Charcoal", bm_wr_char, mat_char, parent=wing_rotor, uv_scale=0.22)
    finalize_mesh("Fang_WingRotor_IonGlow", bm_wr_ion, mat_ion, parent=wing_rotor, uv_scale=0.30)

    # Finalize fixed fuselage meshes
    finalize_mesh("Fang_HullSlate", bm_slate, mat_slate, parent=root, uv_scale=0.18)
    finalize_mesh("Fang_ArmorBlue", bm_blue, mat_blue, parent=root, uv_scale=0.18)
    finalize_mesh("Fang_CharcoalMech", bm_char, mat_char, parent=root, uv_scale=0.22)
    finalize_mesh("Fang_CanopyGlass", bm_glass, mat_glass, parent=root, uv_scale=0.30, smooth_deg=32.0)
    finalize_mesh("Fang_IonGlow", bm_ion, mat_ion, parent=root, uv_scale=0.30)
    finalize_mesh("Fang_HudEmissive", bm_em, mat_em, parent=root, uv_scale=0.30)

    # 6. Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        root,
        mat_slate,
        mat_char,
        nose_pt=(0.0, -2.95, -0.44),
        left_pt=(0.82, 2.25, -0.56),
        right_pt=(-0.82, 2.25, -0.56),
        ground_z=-1.82,
        pad_scale=0.82,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=eng_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 4: Episode I J-Type 327 Nubian Royal Starship (~24m extent)
# ===========================================================================

def build_naboo_cruiser(out_glb, meta_json, tex_size=2048):
    lib.clear_scene()
    root = lib.make_empty("NabooCruiserRoot")

    # 2K PBR Materials (Mirror-Chrome Royal Hull, Dark Titanium Internals, Royal Brushed Gold)
    mat_chrome = lib.make_pbr_hull_material(
        "Naboo_RoyalChrome",
        base_rgb=(0.90, 0.93, 0.97),
        metallic=0.96,
        roughness=0.07,
        weather=0.08,
        panel_scale=6,
        style="chrome",
        size=tex_size,
        seed=401,
    )
    mat_dark = lib.make_pbr_hull_material(
        "Naboo_DarkChrome",
        base_rgb=(0.20, 0.23, 0.28),
        metallic=0.84,
        roughness=0.26,
        weather=0.18,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=407,
    )
    mat_gold = lib.make_pbr_hull_material(
        "Naboo_RoyalGold",
        base_rgb=(0.86, 0.68, 0.32),
        metallic=0.88,
        roughness=0.22,
        weather=0.08,
        panel_scale=8,
        style="chrome",
        size=tex_size,
        seed=413,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.02, 0.05, 0.11), alpha=0.38)
    mat_ion = lib.make_emissive_material("Naboo_IonCyan", rgb=(0.24, 0.92, 1.0), strength=5.8)
    mat_em_gold = lib.make_emissive_material("Naboo_BridgeGoldEm", rgb=(1.0, 0.78, 0.28), strength=4.0)
    mat_em_cyan = lib.make_emissive_material("Naboo_BridgeCyanEm", rgb=(0.28, 0.92, 1.0), strength=3.8)

    bm_chrome = bmesh.new()
    bm_dark = bmesh.new()
    bm_gold = bmesh.new()
    bm_glass = bmesh.new()
    bm_ion = bmesh.new()
    bm_em_gold = bmesh.new()
    bm_em_cyan = bmesh.new()

    # 1. Seamless Art-Deco 36-Seg Lofted Teardrop Fuselage (y = -12.0 to +12.0 -> 24.0m!)
    # Sculpted with a genuine recessed royal bridge opening across y = -5.50 to -2.55
    fuse_stations = [
        # (y, rx, rz, cz)
        (-12.00, 0.04, 0.03, -0.06),
        (-11.55, 0.22, 0.14, -0.05),
        (-10.60, 0.56, 0.32, -0.03),
        (-9.20, 0.96, 0.52, -0.01),
        (-7.60, 1.38, 0.74, 0.02),
        (-6.20, 1.66, 0.92, 0.06),
        (-5.55, 1.76, 1.00, 0.08),
        (-5.10, 1.84, 1.06, 0.10),
        (-4.35, 1.92, 1.12, 0.12),
        (-3.55, 1.98, 1.15, 0.12),
        (-2.85, 2.02, 1.16, 0.12),
        (-2.40, 2.04, 1.16, 0.12),
        (-1.40, 2.06, 1.14, 0.10),
        (0.00, 2.02, 1.08, 0.08),
        (1.60, 1.90, 0.98, 0.06),
        (3.20, 1.68, 0.86, 0.04),
        (4.80, 1.38, 0.72, 0.03),
        (6.40, 1.04, 0.56, 0.02),
        (8.00, 0.70, 0.38, 0.01),
        (9.50, 0.42, 0.24, 0.00),
        (10.85, 0.20, 0.12, -0.01),
        (12.00, 0.04, 0.03, -0.02),
    ]
    segs = 36
    fuse_rings = []
    for (y, rx, rz, cz) in fuse_stations:
        # Smooth bridge window cutout mask between y = -5.50 and y = -2.45
        cut_y = smoothstep(-5.55, -5.05, y) * (1.0 - smoothstep(-2.90, -2.40, y))
        ring = []
        for s in range(segs):
            ang = (2.0 * math.pi * s) / segs
            ca = math.cos(ang)
            sa = math.sin(ang)
            px = ca * rx
            # Slight graceful flattening along the lower belly for boarding ramp aesthetics
            sz = sa * (0.86 if sa < 0.0 else 1.0)
            pz = cz + sz * rz
            if cut_y > 0.0 and sa > 0.34:
                cut_a = smoothstep(0.34, 0.54, sa) * cut_y
                pz = pz * (1.0 - cut_a) + min(pz, 0.54) * cut_a
            ring.append((px, y, pz))
        fuse_rings.append(ring)
    lib.add_loft(bm_chrome, fuse_rings, cap_start=True, cap_end=True)

    # Graceful Art-Deco dorsal chrome spine crest aft of the royal bridge
    crest_stations = [
        (-2.25, 0.0, 1.18, 0.32, 0.12),
        (0.00, 0.0, 1.16, 0.26, 0.16),
        (3.40, 0.0, 0.94, 0.18, 0.18),
        (6.80, 0.0, 0.58, 0.10, 0.14),
        (10.20, 0.0, 0.22, 0.04, 0.06),
    ]
    crest_rings = [
        lib.ellipse_ring(y, cx, cz, rx, rz, segs=24, super_exp=0.85)
        for (y, cx, cz, rx, rz) in crest_stations
    ]
    lib.add_loft(bm_chrome, crest_rings, cap_start=True, cap_end=True)

    # Subtle ventral boarding ramp chrome door seam & dark edge reveal
    lib.append_beveled_box(bm_dark, (0.0, -3.65, -0.82), (1.36, 3.10, 0.12), bevel=0.03)
    lib.append_beveled_box(bm_chrome, (0.0, -3.65, -0.85), (1.22, 2.92, 0.10), bevel=0.03)

    # 2. Sweeping Curved Blended Manta-Delta Chrome Wings (Port +X and Starboard -X)
    wing_stations = [
        # (abs_x, y_le, y_te, z_c, half_thick)
        (0.95, -4.40, 5.60, -0.04, 0.66),
        (1.50, -3.95, 5.25, -0.06, 0.56),
        (2.15, -3.25, 4.85, -0.08, 0.46),
        (2.85, -2.35, 4.50, -0.10, 0.38),
        (3.55, -1.35, 4.26, -0.11, 0.32),
        (4.25, -0.25, 4.14, -0.10, 0.28),
        (4.95, 0.82, 4.16, -0.07, 0.24),
        (5.65, 1.82, 4.30, -0.02, 0.20),
        (6.30, 2.72, 4.52, 0.05, 0.16),
        (6.88, 3.48, 4.76, 0.12, 0.12),
        (7.35, 4.08, 4.96, 0.18, 0.08),
        (7.68, 4.52, 5.06, 0.22, 0.05),
        (7.85, 4.82, 5.00, 0.24, 0.03),
    ]
    for side in (-1.0, 1.0):
        add_smooth_airfoil_wing_loft(bm_chrome, wing_stations, side=side, segs=28, camber_fac=0.14)

    # 3. Properly Sculpted Recessed Wrap-Around Royal Bridge Windshield & Illuminated Interior
    # Bridge dark polished deck + curved wrap-around royal gold-trimmed helm console
    lib.append_beveled_box(bm_dark, (0.0, -3.98, 0.56), (2.45, 2.65, 0.10), bevel=0.02)
    lib.append_beveled_box(bm_dark, (0.0, -2.62, 0.88), (2.55, 0.24, 0.66), bevel=0.04)
    lib.append_beveled_box(bm_gold, (0.0, -2.72, 1.08), (1.45, 0.12, 0.14), bevel=0.02)

    # Curved royal helm console + warm gold & cool cyan holographic instrument screens
    lib.append_beveled_box(bm_dark, (0.0, -4.92, 0.72), (2.05, 0.58, 0.34), bevel=0.05, rot_euler=(0.22, 0.0, 0.0))
    lib.append_beveled_box(bm_gold, (0.0, -4.90, 0.88), (2.10, 0.18, 0.07), bevel=0.02)
    # Central cyan holographic nav display + twin warm gold royal side telemetry consoles
    lib.append_beveled_box(bm_em_cyan, (0.0, -4.74, 0.84), (0.64, 0.08, 0.18), bevel=0.015, rot_euler=(0.40, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(
            bm_em_gold,
            (sx * 0.72, -4.64, 0.82),
            (0.52, 0.08, 0.16),
            bevel=0.015,
            rot_euler=(0.38, 0.0, sx * -0.28),
        )

    # 3 Sculpted Royal Captain's Chairs (central forward pilot throne + twin staggered bridge seats)
    chair_specs = [
        (0.0, -4.18, 0.58),
        (-0.74, -3.48, 0.58),
        (0.74, -3.48, 0.58),
    ]
    for (cx_s, cy_s, cz_s) in chair_specs:
        # Gold pedestal & sculpted seat cushion + high royal backrest
        lib.append_cylinder(bm_gold, (cx_s, cy_s, cz_s), (cx_s, cy_s, cz_s + 0.16), 0.14, 0.10, segs=24)
        lib.append_beveled_box(bm_dark, (cx_s, cy_s - 0.06, cz_s + 0.20), (0.44, 0.42, 0.10), bevel=0.03)
        lib.append_beveled_box(bm_gold, (cx_s, cy_s + 0.14, cz_s + 0.42), (0.42, 0.14, 0.46), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
        # Pilot / royal officer silhouette
        lib.append_sphere(bm_dark, (cx_s, cy_s + 0.04, cz_s + 0.54), 0.12, 0.13, 0.14, segs=24, rings=14)

    # Panoramic Curved Wrap-Around Bridge Glass Dome (EXT_CanopyGlass)
    # Contoured flush to the exact compound curvature of the teardrop fuselage!
    b_stations = [
        (-5.58, 1.60, 0.98, 0.08),
        (-5.25, 1.78, 1.06, 0.10),
        (-4.70, 1.88, 1.13, 0.12),
        (-4.00, 1.95, 1.18, 0.12),
        (-3.25, 1.99, 1.19, 0.12),
        (-2.65, 2.02, 1.18, 0.12),
        (-2.38, 1.96, 1.16, 0.12),
    ]
    g_segs = 24
    g_rings = []
    for idx, (yb, rxb, rzb, czb) in enumerate(b_stations):
        # Taper angular width slightly at front/back for clean teardrop windshield sweep
        t_end = 0.0
        if idx == 0:
            t_end = 0.35
        elif idx == len(b_stations) - 1:
            t_end = 0.28
        ang_min = math.radians(24.0 + t_end * 44.0)
        ang_max = math.radians(156.0 - t_end * 44.0)
        ring = []
        for k in range(g_segs):
            ang = ang_min + (ang_max - ang_min) * k / (g_segs - 1)
            px = math.cos(ang) * rxb * 1.01
            pz = czb + math.sin(ang) * rzb * 1.03
            ring.append((px, yb, pz))
        g_rings.append(ring)
    add_open_surface(bm_glass, g_rings, flip=False)

    # Sleek Art-Deco polished chrome perimeter bezel & slender curved bridge mullions
    def _sample_arc(arc):
        pts = list(arc[::3])
        if pts[-1] != arc[-1]:
            pts.append(arc[-1])
        return pts

    add_curved_tube(bm_chrome, _sample_arc(g_rings[0]), 0.046, segs=24)
    add_curved_tube(bm_chrome, _sample_arc(g_rings[-1]), 0.046, segs=24)
    add_curved_tube(bm_chrome, [r[0] for r in g_rings], 0.046, segs=24)
    add_curved_tube(bm_chrome, [r[-1] for r in g_rings], 0.046, segs=24)
    for k_rib in (6, 11, 17):
        add_curved_tube(bm_chrome, [r[k_rib] for r in g_rings], 0.034, segs=24)
    add_curved_tube(bm_chrome, _sample_arc(g_rings[3]), 0.032, segs=24)

    # 4. Twin Iconic Long Slender Underslung Outboard Sublight Engine Nacelles
    # Seated at x = +-4.55, z = -0.62 with glowing cyan ion bells INSIDE the open rear openings!
    eng_pts = []
    for side in (-1.0, 1.0):
        nx = side * 4.55
        nz = -0.64

        # Sleek sculpted chrome teardrop wing pylon connecting nacelle to underwing
        pylon_stations = [
            # (span_z, y_le, y_te, x_c, half_thick, le_c, te_c)
            (-0.52, -0.65, 3.25, nx, 0.22, 0.22, 0.24),
            (-0.28, -0.85, 3.55, nx * 0.97, 0.26, 0.22, 0.24),
            (-0.04, -1.05, 3.85, nx * 0.94, 0.34, 0.22, 0.24),
        ]
        add_beveled_wing_loft(bm_chrome, pylon_stations, axis="Z", side=1.0)

        # Seamless 36-seg Art-Deco chrome nacelle barrel (open recessed intake front, open wide bell aft)
        # Forward intake lip curls smoothly inside to dark compressor housing
        nac_profile = [
            # (y, radius)
            (-3.20, 0.44),  # inner intake throat back (capped deep at compressor face)
            (-3.75, 0.48),  # inner intake wall
            (-4.08, 0.53),  # front chrome lip inner bevel
            (-4.14, 0.58),  # front chrome intake rim crest
            (-4.02, 0.63),  # front outer lip bevel
            (-3.35, 0.70),  # forward nacelle shoulder
            (-2.00, 0.75),  # mid-forward swell
            (0.00, 0.78),   # maximum graceful Art-Deco barrel girth
            (2.20, 0.76),   # mid-aft barrel
            (3.95, 0.72),   # aft turbine shoulder
            (4.85, 0.69),   # outer rear shroud collar
        ]
        n_rings = []
        for (yn, rn) in nac_profile:
            ring = []
            for s in range(36):
                ang = (2.0 * math.pi * s) / 36
                ring.append((nx + math.cos(ang) * rn, yn, nz + math.sin(ang) * rn))
            n_rings.append(ring)
        lib.add_loft(bm_chrome, n_rings, cap_start=True, cap_end=True)

        # Recessed dark turbine intake compressor fan & polished chrome intake spinner cone
        lib.append_cylinder(bm_dark, (nx, -3.22, nz), (nx, -3.55, nz), 0.46, 0.46, segs=28)
        lib.append_cylinder(bm_chrome, (nx, -3.38, nz), (nx, -4.02, nz), 0.18, 0.03, segs=24)
        for kb in range(8):
            ang = (2.0 * math.pi * kb) / 8
            p_in = (nx + math.cos(ang) * 0.14, -3.50, nz + math.sin(ang) * 0.14)
            p_out = (nx + math.cos(ang) * 0.46, -3.45, nz + math.sin(ang) * 0.46)
            lib.append_cylinder(bm_dark, p_in, p_out, 0.025, 0.020, segs=24)

        # Subtle Art-Deco dark intake gill slots & brushed gold accent ring along nacelle flank
        lib.append_cylinder(bm_gold, (nx, -2.55, nz), (nx, -2.42, nz), 0.755, 0.758, segs=36)
        lib.append_beveled_box(bm_dark, (nx + side * 0.73, -0.35, nz), (0.10, 2.85, 0.22), bevel=0.02)

        # Bright Glowing Cyan Ion Turbine Bell Cleanly Seated INSIDE Rear Engine Bell Opening!
        ep = add_aaa_turbine_nozzle(
            bm_dark,
            bm_ion,
            center=(nx, 5.24, nz),
            radius=0.52,
            length=1.12,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=8,
            fin_count=6,
        )
        # Sleek outer chrome shroud collar seamlessly framing the open rear turbine bell (zero overlap!)
        shroud_rings = []
        for (ys, rs) in [
            (4.78, 0.70),
            (5.32, 0.67),
            (5.64, 0.63),
            (5.66, 0.60),
            (5.58, 0.57),
            (4.86, 0.59),
            (4.78, 0.70),
        ]:
            shroud_rings.append([(nx + math.cos(2.0 * math.pi * s / 36) * rs, ys, nz + math.sin(2.0 * math.pi * s / 36) * rs) for s in range(36)])
        lib.add_loft(bm_chrome, shroud_rings, cap_start=False, cap_end=False)

        eng_pts.append(ep)

    # 5. Two Subtle Retractable Defensive Blasters Nestled Under Inner Wing Roots
    cannon_pts = []
    for side in (-1.0, 1.0):
        bx = side * 2.18
        lib.append_sphere(bm_chrome, (bx, -1.95, -0.44), 0.24, 0.95, 0.18, segs=24, rings=14)
        lib.append_cylinder(bm_dark, (bx, -2.55, -0.46), (bx, -3.55, -0.46), 0.068, 0.052, segs=24, bevel=0.012)
        lib.append_cylinder(bm_chrome, (bx, -3.50, -0.46), (bx, -4.05, -0.46), 0.044, 0.036, segs=24)
        lib.append_cylinder(bm_dark, (bx, -3.98, -0.46), (bx, -4.16, -0.46), 0.048, 0.054, segs=24, bevel=0.008)
        cannon_pts.append(Vector((bx, -4.16, -0.46)))

    # Finalize meshes (high smooth_deg=60.0 on liquid mirror chrome for seamless reflections!)
    finalize_mesh("Naboo_ChromeHull", bm_chrome, mat_chrome, parent=root, uv_scale=0.10, smooth_deg=60.0)
    finalize_mesh("Naboo_DarkInternals", bm_dark, mat_dark, parent=root, uv_scale=0.22, smooth_deg=38.0)
    finalize_mesh("Naboo_RoyalGoldTrim", bm_gold, mat_gold, parent=root, uv_scale=0.22, smooth_deg=48.0)
    finalize_mesh("Naboo_CanopyGlass", bm_glass, mat_glass, parent=root, uv_scale=0.20, smooth_deg=55.0)
    finalize_mesh("Naboo_IonGlow", bm_ion, mat_ion, parent=root, uv_scale=0.30)
    finalize_mesh("Naboo_BridgeGoldGlow", bm_em_gold, mat_em_gold, parent=root, uv_scale=0.30)
    finalize_mesh("Naboo_BridgeCyanGlow", bm_em_cyan, mat_em_cyan, parent=root, uv_scale=0.30)

    # 6. Articulated Sleek Chrome 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        root,
        mat_chrome,
        mat_dark,
        nose_pt=(0.0, -6.15, -0.58),
        left_pt=(2.85, 2.05, -0.48),
        right_pt=(-2.85, 2.05, -0.48),
        ground_z=-2.55,
        pad_scale=1.18,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=eng_pts,
        cannon_pts=cannon_pts,
        meta_out_json=meta_json,
    )


# ===========================================================================
# SHIP 5: Episode III / Clone Wars Sheathipede-Class CIS Shuttle (~18m extent)
# ===========================================================================

def build_cis_shuttle(out_glb, meta_json, tex_size=2048):
    lib.clear_scene()
    root = lib.make_empty("CISShuttleRoot")

    # 2K PBR Materials (Weathered CIS Ivory-Tan, Separatist Slate-Blue, Dark Charcoal)
    mat_ivory = lib.make_pbr_hull_material(
        "CIS_IvoryTan",
        base_rgb=(0.75, 0.71, 0.60),
        accent_rgb=(0.24, 0.36, 0.52),
        metallic=0.20,
        roughness=0.54,
        weather=0.52,
        panel_scale=8,
        style="military",
        size=tex_size,
        seed=501,
    )
    mat_blue = lib.make_pbr_hull_material(
        "CIS_SlateBlue",
        base_rgb=(0.22, 0.34, 0.50),
        accent_rgb=(0.74, 0.70, 0.60),
        metallic=0.26,
        roughness=0.50,
        weather=0.48,
        panel_scale=7,
        style="military",
        size=tex_size,
        seed=507,
    )
    mat_char = lib.make_pbr_hull_material(
        "CIS_Charcoal",
        base_rgb=(0.18, 0.20, 0.23),
        metallic=0.68,
        roughness=0.42,
        weather=0.50,
        panel_scale=10,
        style="gunmetal",
        size=tex_size,
        seed=513,
    )
    mat_glass = lib.make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.13), alpha=0.38)
    mat_ion = lib.make_emissive_material("CIS_IonCyan", rgb=(0.24, 0.90, 1.0), strength=5.4)
    mat_em = lib.make_emissive_material("CIS_BridgeAmber", rgb=(0.98, 0.68, 0.22), strength=3.8)

    bm_ivory = bmesh.new()
    bm_blue = bmesh.new()
    bm_char = bmesh.new()
    bm_glass = bmesh.new()
    bm_ion = bmesh.new()
    bm_em = bmesh.new()

    # 1. Iconic Organic-Industrial Scarab-Beetle Armored Dorsal Carapace (y = -9.1 to +7.8)
    # Recessed lower nose deck across y = -6.7 to -4.1 for stepped twin brow viewports!
    cara_specs = [
        # (y, rx, rz, cz, super_exp, flat_bot, brow_dip)
        (-9.15, 0.95, 0.42, -0.45, 0.68, 0.50, 0.0),   # Armored boarding prow tip
        (-8.20, 1.75, 0.66, -0.35, 0.66, 0.55, 0.0),
        (-7.05, 2.48, 0.96, -0.18, 0.66, 0.58, 0.0),
        (-6.20, 2.95, 1.32, 0.05, 0.68, 0.60, 0.85),   # Recessed front viewport sill
        (-5.10, 3.36, 1.68, 0.28, 0.72, 0.62, 1.00),
        (-3.95, 3.60, 1.98, 0.46, 0.76, 0.64, 0.25),   # Carapace brow shoulder
        (-2.20, 3.74, 2.22, 0.52, 0.80, 0.65, 0.0),    # Broad scarab dome peak
        (0.20, 3.78, 2.28, 0.50, 0.82, 0.65, 0.0),
        (2.60, 3.68, 2.16, 0.44, 0.80, 0.64, 0.0),
        (4.80, 3.48, 1.92, 0.34, 0.74, 0.62, 0.0),
        (6.45, 3.25, 1.56, 0.20, 0.66, 0.58, 0.0),
        (7.35, 3.05, 1.24, 0.10, 0.60, 0.54, 0.0),     # Broad stern thruster gallery
    ]
    segs = 32
    cara_rings = []
    for (y, rx, rz, cz, se, fb, dip) in cara_specs:
        ring = []
        for s in range(segs):
            ang = (2.0 * math.pi * s) / segs
            ca = math.cos(ang)
            sa = math.sin(ang)
            sx = math.copysign(abs(ca) ** se, ca)
            sz = math.copysign(abs(sa) ** se, sa)
            if fb > 0.0 and sz < -fb:
                sz = -fb + (sz + fb) * 0.22
            px = sx * rx
            pz = cz + sz * rz
            if dip > 0.0 and sa > 0.24:
                d_mask = smoothstep(0.24, 0.48, sa) * dip
                pz = pz * (1.0 - d_mask) + min(pz, 0.62) * d_mask
            ring.append((px, y, pz))
        cara_rings.append(ring)
    lib.add_loft(bm_ivory, cara_rings, cap_start=True, cap_end=True)

    # Overlapping Stepped Scarab-Beetle Carapace Armor Arches (4 ribbed shell segments matching se=0.79!)
    for idx_a, (ya, rxa, rza, cza, sea) in enumerate([
        (-2.35, 3.82, 2.26, 0.52, 0.80),
        (-0.15, 3.86, 2.32, 0.50, 0.82),
        (2.15, 3.76, 2.20, 0.44, 0.80),
        (4.35, 3.54, 1.96, 0.34, 0.75),
    ]):
        # Curved arched armor band spanning top 160 deg of carapace, hugging exact super-ellipse contour
        band_mat = bm_blue if (idx_a % 2 == 0) else bm_ivory
        arch_r0 = []
        arch_r1 = []
        for k in range(21):
            ang = math.radians(10.0 + 160.0 * k / 20.0)
            ca, sa = math.cos(ang), math.sin(ang)
            scx = math.copysign(abs(ca) ** sea, ca)
            scz = math.copysign(abs(sa) ** sea, sa)
            arch_r0.append((scx * (rxa + 0.08), ya - 0.52, cza + scz * (rza + 0.09)))
            arch_r1.append((scx * (rxa + 0.14), ya + 0.52, cza + scz * (rza + 0.15)))
        # Stepped armor plate + dark shadow riser lips
        arch_in0 = [(p[0] * 0.96, p[1], p[2] - 0.12) for p in arch_r0]
        arch_in1 = [(p[0] * 0.96, p[1], p[2] - 0.12) for p in arch_r1]
        add_open_surface(band_mat, [arch_r0, arch_r1], flip=False)
        add_open_surface(bm_char, [arch_in0, arch_r0], flip=False)
        add_open_surface(bm_char, [arch_r1, arch_in1], flip=False)
        # Flanking side vent ribs on carapace cheeks
        for sx in (-1.0, 1.0):
            lib.append_beveled_box(bm_char, (sx * (rxa - 0.12), ya, 0.18), (0.36, 0.88, 0.46), bevel=0.04)

    # Armored Nose Boarding Prow + Ribbed Underside Boarding Ramp & Cheek Mandibles
    lib.append_beveled_box(bm_blue, (0.0, -8.35, -0.25), (2.45, 2.15, 0.56), bevel=0.08)
    lib.append_beveled_box(bm_char, (0.0, -7.85, -0.78), (2.15, 2.95, 0.28), bevel=0.04, rot_euler=(0.12, 0.0, 0.0))
    for kr in range(5):
        lib.append_beveled_box(bm_ivory, (0.0, -8.85 + kr * 0.50, -0.88 + kr * 0.05), (1.78, 0.22, 0.10), bevel=0.02)
    for sx in (-1.0, 1.0):
        # Armored prow cheek bumpers
        lib.append_beveled_box(bm_ivory, (sx * 1.65, -7.55, -0.22), (0.72, 2.25, 0.72), bevel=0.08, rot_euler=(0.0, 0.0, sx * 0.28))

    # 2. Stepped Twin Armored Front Viewports (EXT_CanopyGlass + Visible Bridge Interior)
    # Recessed bridge cabin floor, tactical droid & Neimoidian pilot chairs, glowing amber console
    lib.append_beveled_box(bm_char, (0.0, -5.25, 0.62), (4.20, 2.15, 0.16), bevel=0.03)
    lib.append_beveled_box(bm_char, (0.0, -4.15, 1.38), (4.45, 0.28, 1.48), bevel=0.04)
    # Central armored nose bridge pillar separating the iconic twin scarab eye viewports!
    lib.append_beveled_box(bm_blue, (0.0, -5.45, 1.35), (0.68, 2.35, 1.35), bevel=0.07, rot_euler=(-0.38, 0.0, 0.0))
    lib.append_beveled_box(bm_ivory, (0.0, -4.75, 2.08), (3.95, 1.85, 0.34), bevel=0.08)
    lib.append_beveled_box(bm_blue, (0.0, -5.25, 2.12), (3.55, 0.82, 0.22), bevel=0.05, rot_euler=(0.24, 0.0, 0.0))

    # Pilot & tactical droid seats + glowing CIS amber wrap consoles (left & right viewport bays)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_char, (sx * 1.15, -5.05, 1.12), (0.62, 0.20, 0.82), bevel=0.04, rot_euler=(-0.22, 0.0, 0.0))
        lib.append_sphere(bm_ivory, (sx * 1.15, -5.18, 1.56), 0.18, 0.20, 0.22, segs=24, rings=14)
        lib.append_beveled_box(bm_char, (sx * 1.18, -5.98, 0.96), (1.35, 0.64, 0.44), bevel=0.04, rot_euler=(0.30, 0.0, sx * -0.22))
        lib.append_beveled_box(bm_em, (sx * 1.16, -5.78, 1.18), (0.92, 0.08, 0.22), bevel=0.015, rot_euler=(0.42, 0.0, sx * -0.22))
        # Armored outer bridge cheek guard framing each twin viewport
        lib.append_beveled_box(bm_ivory, (sx * 2.38, -5.05, 1.28), (0.65, 2.05, 1.18), bevel=0.07, rot_euler=(0.0, 0.0, sx * -0.28))

        # Twin Stepped Curved Glazed Brow Viewports (EXT_CanopyGlass)
        if sx > 0:
            v_bot = [(0.36, -6.58, 0.72), (1.28, -6.32, 0.74), (2.18, -5.78, 0.82)]
            v_top = [(0.34, -5.58, 1.98), (1.18, -5.38, 1.96), (1.98, -4.92, 1.88)]
        else:
            v_bot = [(-2.18, -5.78, 0.82), (-1.28, -6.32, 0.74), (-0.36, -6.58, 0.72)]
            v_top = [(-1.98, -4.92, 1.88), (-1.18, -5.38, 1.96), (-0.34, -5.58, 1.98)]
        v_mid = [
            (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]) - 0.14, 0.5 * (a[2] + b[2]) + 0.06)
            for a, b in zip(v_bot, v_top)
        ]
        add_open_surface(bm_glass, [v_bot, v_mid, v_top], flip=True)
        # Beveled dark armored viewport bezels & center divider mullion
        add_curved_tube(bm_char, v_bot, 0.078, segs=24)
        add_curved_tube(bm_char, v_top, 0.078, segs=24)
        for bpt, mpt, tpt in zip(v_bot, v_mid, v_top):
            add_curved_tube(bm_char, [bpt, mpt, tpt], 0.068, segs=24)

    # 3. Lower Side Winglet Nacelles (Port +X and Starboard -X)
    for side in (-1.0, 1.0):
        # Armored root shoulder fairing
        lib.append_beveled_box(bm_blue, (side * 3.55, 1.95, -0.35), (1.05, 4.95, 1.05), bevel=0.08)
        wl_stations = [
            # (abs_x, y_le, y_te, z_c, half_thick, le_c, te_c)
            (3.25, -0.75, 4.95, -0.35, 0.42, 0.18, 0.18),
            (4.35, -0.25, 4.75, -0.45, 0.34, 0.18, 0.18),
            (5.45, 0.45, 4.55, -0.58, 0.24, 0.18, 0.18),
            (6.15, 1.15, 4.35, -0.72, 0.16, 0.20, 0.20),
        ]
        add_beveled_wing_loft(bm_ivory, wl_stations, axis="X", side=side)
        # Leading-edge intake scoop & downturned outer finlet blade
        lib.append_beveled_box(bm_char, (side * 4.25, -0.35, -0.42), (0.85, 0.72, 0.56), bevel=0.05)
        lib.append_beveled_box(bm_blue, (side * 4.75, 2.35, -0.22), (1.55, 2.65, 0.10), bevel=0.025, rot_euler=(0.0, side * -0.10, 0.0))
        finlet_poly = [
            (1.10, -0.60),
            (4.45, -0.55),
            (4.65, -1.68),
            (2.25, -1.48),
        ]
        lib.append_prism_extrude(bm_blue, finlet_poly, -0.09, 0.09, bevel=0.025, segs=2, axis="X", offset=(side * 6.12, 0.0, 0.0))

    # 4. Broad Armored Stern Thruster Bay & 4 Clearly Visible Recessed Glowing Cyan Nozzles
    # Recessed armored exhaust surround gallery (top, bottom, outer side baffles + 3 vertical dividers)
    lib.append_beveled_box(bm_char, (0.0, 7.12, 1.12), (6.35, 1.05, 0.34), bevel=0.05)
    lib.append_beveled_box(bm_char, (0.0, 7.12, -0.96), (6.35, 1.05, 0.32), bevel=0.05)
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_blue, (sx * 3.12, 7.08, 0.08), (0.34, 1.18, 2.22), bevel=0.05)
    for vx in (-1.53, 0.0, 1.53):
        lib.append_beveled_box(bm_char, (vx, 7.15, 0.08), (0.18, 0.96, 1.85), bevel=0.03)

    # 4 Recessed Hollow Glowing Cyan Ion Engine Nozzles Across Stern Bay
    eng_pts = []
    for (ex, ez) in [(-2.30, 0.06), (-0.77, 0.10), (0.77, 0.10), (2.30, 0.06)]:
        ep = add_aaa_turbine_nozzle(
            bm_char,
            bm_ion,
            center=(ex, 7.22, ez),
            radius=0.56,
            length=0.92,
            dir_vec=(0.0, 1.0, 0.0),
            vane_count=6,
            fin_count=6,
        )
        eng_pts.append(ep)

    # 5. Folding Tall Dorsal Stabilizer Fin Parented to Hinge Empty "WingDorsal"
    dorsal_hinge = Vector((0.0, 0.95, 2.55))
    # Armored carapace spine hinge cradle & hydraulic folding rams
    lib.append_beveled_box(bm_char, (0.0, 0.95, 2.52), (1.15, 7.85, 0.55), bevel=0.08)
    lib.append_cylinder(bm_char, (0.0, -2.85, 2.58), (0.0, 4.75, 2.58), 0.34, 0.34, segs=28, bevel=0.04)

    wing_dorsal = lib.make_empty("WingDorsal", parent=root, location=dorsal_hinge)
    bm_wd_ivory = bmesh.new()
    bm_wd_blue = bmesh.new()
    bm_wd_char = bmesh.new()

    # Fin-side hinge knuckle & sweeping tall Sheathipede dorsal fin (rises to world z = +10.05!)
    lib.append_cylinder(bm_wd_char, (0.0, -3.45, 0.0), (0.0, 3.65, 0.0), 0.30, 0.30, segs=28, bevel=0.03)
    df_stations = [
        # (span_z_local, y_le_local, y_te_local, x_c, half_thick, le_c, te_c)
        (0.08, -3.55, 4.10, 0.0, 0.34, 0.18, 0.18),
        (1.65, -2.55, 4.25, 0.0, 0.28, 0.18, 0.18),
        (3.45, -1.35, 4.35, 0.0, 0.23, 0.18, 0.18),
        (5.25, -0.05, 4.38, 0.0, 0.18, 0.18, 0.18),
        (6.75, 1.15, 4.25, 0.0, 0.13, 0.18, 0.18),
        (7.52, 1.95, 3.92, 0.0, 0.09, 0.20, 0.20),
    ]
    add_beveled_wing_loft(bm_wd_ivory, df_stations, axis="Z", side=1.0)
    # Separatist slate-blue chevron armor panels & cooling louvers on both fin faces
    for side_x in (-1.0, 1.0):
        lib.append_beveled_box(bm_wd_blue, (side_x * 0.26, 1.35, 2.45), (0.09, 3.95, 2.15), bevel=0.025)
        lib.append_beveled_box(bm_wd_blue, (side_x * 0.19, 2.25, 5.15), (0.08, 2.55, 1.85), bevel=0.025)
        for kz in (1.1, 2.3, 3.5, 4.7):
            lib.append_beveled_box(bm_wd_char, (side_x * 0.24, 3.65, kz), (0.08, 0.62, 0.32), bevel=0.015)
    # Leading-edge armored spine & twin upper tip comm antennas
    lib.append_cylinder(bm_wd_char, (0.0, -3.48, 0.12), (0.0, 1.98, 7.48), 0.12, 0.065, segs=24)
    lib.append_cylinder(bm_wd_char, (0.0, 2.05, 7.46), (0.0, 0.25, 7.46), 0.048, 0.020, segs=24)
    lib.append_cylinder(bm_wd_char, (0.0, 2.65, 7.48), (0.0, 2.65, 8.35), 0.040, 0.018, segs=24)

    finalize_mesh("CIS_WingDorsal_Ivory", bm_wd_ivory, mat_ivory, parent=wing_dorsal, uv_scale=0.14)
    finalize_mesh("CIS_WingDorsal_Blue", bm_wd_blue, mat_blue, parent=wing_dorsal, uv_scale=0.15)
    finalize_mesh("CIS_WingDorsal_Charcoal", bm_wd_char, mat_char, parent=wing_dorsal, uv_scale=0.18)

    # 6. Armament: 2 Sculpted Chin Laser Cannons + Rear Defense Turret
    cannon_pts = []
    for sx in (-1.0, 1.0):
        lib.append_beveled_box(bm_blue, (sx * 1.28, -6.25, -0.78), (0.58, 1.35, 0.44), bevel=0.06)
        tip = lib.add_laser_cannon(bm_char, (sx * 1.28, -6.58, -0.78), length=2.45, radius=0.082, dir_vec=(0.0, -1.0, 0.0))
        cannon_pts.append(tip)

    _, _, rear_turret_pt = add_dual_turret(
        bm_blue,
        bm_char,
        base_pos=(0.0, 6.28, 1.62),
        radius=0.52,
        dir_vec=(0.0, 1.0, 0.0),
        barrel_len=1.55,
        barrel_r=0.056,
        barrel_sep=0.44,
        elev_z=0.32,
        use_laser_cannon=False,
    )

    # Finalize fixed shuttle meshes
    finalize_mesh("CIS_CarapaceIvory", bm_ivory, mat_ivory, parent=root, uv_scale=0.14, smooth_deg=42.0)
    finalize_mesh("CIS_CarapaceBlue", bm_blue, mat_blue, parent=root, uv_scale=0.15, smooth_deg=40.0)
    finalize_mesh("CIS_CharcoalMech", bm_char, mat_char, parent=root, uv_scale=0.20)
    finalize_mesh("CIS_CanopyGlass", bm_glass, mat_glass, parent=root, uv_scale=0.25, smooth_deg=28.0)
    finalize_mesh("CIS_IonGlow", bm_ion, mat_ion, parent=root, uv_scale=0.30)
    finalize_mesh("CIS_BridgeAmberGlow", bm_em, mat_em, parent=root, uv_scale=0.30)

    # 7. Articulated 2-Phase LandingGear
    lib.build_articulated_landing_gear(
        root,
        mat_ivory,
        mat_char,
        nose_pt=(0.0, -5.85, -1.12),
        left_pt=(2.55, 3.65, -1.16),
        right_pt=(-2.55, 3.65, -1.16),
        ground_z=-3.35,
        pad_scale=1.42,
    )

    return lib.export_starfighter_glb(
        out_glb,
        engine_pts=eng_pts,
        cannon_pts=cannon_pts,
        rear_turret_pt=rear_turret_pt,
        meta_out_json=meta_json,
    )


# ===========================================================================
# CLI Entrypoint
# ===========================================================================

SHIP_BUILDERS = [
    ("twilight", os.path.join("assets", "og", "twilight.glb"), "twilight.json", build_twilight),
    ("gauntlet", os.path.join("assets", "og", "gauntlet.glb"), "gauntlet.json", build_gauntlet),
    ("fang_fighter", os.path.join("assets", "og", "fang_fighter.glb"), "fang_fighter.json", build_fang_fighter),
    ("naboo_cruiser", os.path.join("assets", "og", "naboo_cruiser.glb"), "naboo_cruiser.json", build_naboo_cruiser),
    ("cis_shuttle", os.path.join("assets", "fotg", "cis-shuttle.glb"), "cis_shuttle.json", build_cis_shuttle),
]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(
        description="Rebuild Wave 1 Tier-D CIS, Mandalore, Naboo & Freighter AAA starfighters."
    )
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default=os.path.join(SCRIPT_DIR, "_rebuild_meta"),
        help="Output directory for Godot normalized metadata JSONs.",
    )
    parser.add_argument(
        "--tex-size",
        type=int,
        default=2048,
        help="Packed PBR texture resolution (default: 2048).",
    )
    parser.add_argument(
        "--only",
        "--ships",
        dest="only",
        default="",
        help="Optional comma-separated ship IDs to build.",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    meta_dir = os.path.abspath(args.meta_dir)
    os.makedirs(meta_dir, exist_ok=True)

    wanted = None
    if args.only.strip():
        wanted = {s.strip().lower() for s in args.only.split(",") if s.strip()}

    results = {}
    for ship_id, rel_glb, meta_name, fn in SHIP_BUILDERS:
        if wanted is not None and ship_id not in wanted:
            continue
        out_glb = os.path.join(repo_root, rel_glb)
        meta_json = os.path.join(meta_dir, meta_name)
        print(f"=== BUILDING WAVE1 CIS/MANDALORE AAA SHIP: {ship_id} -> {out_glb} ===")
        meta = fn(out_glb, meta_json, tex_size=args.tex_size)
        results[ship_id] = meta

    print("=== WAVE1 CIS/MANDALORE AAA REBUILD SUMMARY ===")
    for ship_id, meta in results.items():
        print(
            f"  {ship_id:14s}: tris={meta['triangles']:6d}  "
            f"raw_max_d={meta['raw_max_d']:6.2f}m  "
            f"engines={len(meta['engines3d'])}  "
            f"cannons={len(meta['cannons'])}  "
            f"size={meta['glb_bytes'] // 1024}KB"
        )


if __name__ == "__main__":
    main()
