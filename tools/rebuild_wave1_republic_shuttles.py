#!/usr/bin/env python3
"""
Omega Squadrons AAA Wave 1 Builder -- Republic Starfighters & Jedi Shuttles.
Builds and exports 5 film-reference AAA Tier-D craft with 2K PBR packed textures:
  1. vwing      -> assets/fotg/v-wing.glb      (meta: vwing.json)
  2. v19        -> assets/fotg/v19.glb         (meta: v19.json)
  3. eta2_yoda  -> assets/fotg/eta2_yoda.glb   (meta: eta2_yoda.json)
  4. nu_shuttle -> assets/og/nu_shuttle.glb    (meta: nu_shuttle.json)
  5. t6_shuttle -> assets/og/t6_shuttle.glb    (meta: t6_shuttle.json)

Requires Blender 5.3+ (bundled numpy, PIL/Pillow). Strictly 7-bit ASCII.

Coordinate Convention (Blender world space):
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

from starfighter_aaa_lib import (
    add_cockpit_interior_and_canopy,
    add_laser_cannon,
    add_loft,
    add_turbine_nozzle,
    append_beveled_box,
    append_cylinder,
    append_sphere,
    build_articulated_landing_gear,
    clear_scene,
    ellipse_ring,
    export_starfighter_glb,
    make_canopy_glass_material,
    make_emissive_material,
    make_empty,
    make_mesh_object,
    make_pbr_hull_material,
)


# ===========================================================================
# Shared Film-Reference Geometric Helpers (Watertight, Beveled, >=24 seg)
# ===========================================================================

def _finalize_part(name, bm, mat, parent, uv_scale=0.18, smooth_deg=36.0, location=(0.0, 0.0, 0.0)):
    """Create a mesh object only when the bmesh has geometry; otherwise free cleanly."""
    if len(bm.verts) == 0:
        bm.free()
        return None
    return make_mesh_object(
        name,
        bm,
        mat=mat,
        parent=parent,
        uv_scale=uv_scale,
        smooth_deg=smooth_deg,
        location=location,
    )


def add_annular_ring(bm, center, r_in, r_out, length, axis="Y", segs=36, bevel=0.04, rot_euler=(0.0, 0.0, 0.0)):
    """
    Build a watertight hollow beveled annular collar centered at `center`.
    axis="Y": ring opens along Y (longitudinal gyro collars, circular viewports).
    axis="Z": ring opens along Z (astromech sockets, dorsal hatches).
    axis="X": ring opens along X (lateral wing pivot hubs).
    """
    tmp = bmesh.new()
    h = length * 0.5
    b = min(bevel, (r_out - r_in) * 0.32, h * 0.42)
    prof = [
        (r_in + b, -h),
        (r_out - b, -h),
        (r_out, -h + b),
        (r_out, h - b),
        (r_out - b, h),
        (r_in + b, h),
        (r_in, h - b),
        (r_in, -h + b),
    ]
    n_p = len(prof)
    n_s = max(24, segs)
    rings = []
    for k in range(n_s):
        ang = (2.0 * math.pi * k) / n_s
        ca = math.cos(ang)
        sa = math.sin(ang)
        ring = []
        for rad, ax in prof:
            if axis == "Y":
                ring.append(tmp.verts.new((rad * ca, ax, rad * sa)))
            elif axis == "X":
                ring.append(tmp.verts.new((ax, rad * ca, rad * sa)))
            else:
                ring.append(tmp.verts.new((rad * ca, rad * sa, ax)))
        rings.append(ring)
    for k in range(n_s):
        kn = (k + 1) % n_s
        r0 = rings[k]
        r1 = rings[kn]
        for j in range(n_p):
            jn = (j + 1) % n_p
            try:
                tmp.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    m = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=m, verts=list(tmp.verts))
    _copy_tmp(tmp, bm)
    tmp.free()


def _copy_tmp(src, dst):
    vmap = {}
    for v in src.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            dst.faces.new([vmap[v] for v in f.verts])
        except ValueError:
            pass


def add_cooling_louvers(bm, center, count, step_vec, slat_size, rot_euler=(0.0, 0.0, 0.0), bevel=0.012):
    """Build a crisp array of beveled cooling louver slats centered around `center`."""
    c = Vector(center)
    sv = Vector(step_vec)
    half = 0.5 * (count - 1)
    for i in range(count):
        p = c + sv * (i - half)
        append_beveled_box(bm, p, slat_size, bevel=bevel, segs=1, rot_euler=rot_euler)


def add_pipe_run(bm, pts, radius, segs=24):
    """Connect 3D polyline points with smooth cylindrical conduits and spherical elbows."""
    for i in range(len(pts) - 1):
        append_cylinder(bm, pts[i], pts[i + 1], radius, radius, segs=segs)
    for i in range(1, len(pts) - 1):
        append_sphere(bm, pts[i], radius * 1.12, radius * 1.12, radius * 1.12, segs=24, rings=12)


def add_airfoil_section_ring(p_lead, p_trail, up_vec, half_thick, camber=0.0):
    """
    Build a closed 12-point beveled airfoil cross-section ring from leading point
    to trailing point, extruded symmetrically (+/- half_thick) along `up_vec`.
    """
    pl = Vector(p_lead)
    pt = Vector(p_trail)
    uv = Vector(up_vec).normalized()
    chord = pt - pl
    # Parametric (u along chord, thickness scale top, thickness scale bot)
    profile = [
        (0.00,  0.14, -0.14),
        (0.07,  0.64, -0.60),
        (0.24,  1.00, -0.94),
        (0.54,  0.94, -0.88),
        (0.84,  0.58, -0.54),
        (0.97,  0.22, -0.20),
    ]
    pts_top = []
    pts_bot = []
    for u, st, sb in profile:
        base = pl + chord * u
        cm = camber * math.sin(u * math.pi)
        pts_top.append(tuple(base + uv * (half_thick * st + cm)))
        pts_bot.append(tuple(base + uv * (half_thick * sb + cm)))
    return pts_top + list(reversed(pts_bot))


def add_astromech_unit(parent, location, scale, mat_dome, mat_trim, mat_mech, mat_eye, mat_glow, style="r2"):
    """
    Build a rotating `AstromechDome` Empty centered at `location` with a detailed
    multi-material astromech dome (Q7/R4 cylindrical-domed or R2 hemispherical).
    """
    astro = make_empty("AstromechDome", parent=parent, location=location)
    bm_dome = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_eye = bmesh.new()
    bm_glow = bmesh.new()

    r = 0.25 * scale
    if style == "q7":
        # Alpha-3 V-wing Q7/R4 compact cylindrical-crowned dome
        append_cylinder(bm_dome, (0.0, 0.0, -0.10 * scale), (0.0, 0.0, 0.14 * scale), r, r * 0.94, segs=32, bevel=0.025 * scale)
        append_sphere(bm_dome, (0.0, 0.0, 0.13 * scale), r * 0.94, r * 0.94, r * 0.42, segs=32, rings=14)
        # Crown top cap plate
        append_cylinder(bm_trim, (0.0, 0.0, 0.20 * scale), (0.0, 0.0, 0.255 * scale), r * 0.56, r * 0.46, segs=24, bevel=0.012 * scale)
    else:
        # Classic R2 hemispherical dome
        append_cylinder(bm_dome, (0.0, 0.0, -0.10 * scale), (0.0, 0.0, 0.02 * scale), r, r, segs=32)
        append_sphere(bm_dome, (0.0, 0.0, 0.01 * scale), r, r, r * 0.96, segs=32, rings=16)
        append_cylinder(bm_trim, (0.0, 0.0, 0.205 * scale), (0.0, 0.0, 0.255 * scale), r * 0.44, r * 0.34, segs=24, bevel=0.01 * scale)

    # Lower metallic skirt ring
    add_annular_ring(bm_mech, (0.0, 0.0, -0.05 * scale), r * 0.86, r * 1.04, 0.055 * scale, axis="Z", segs=28, bevel=0.008 * scale)

    # Radial painted Republic/Jedi trim panels around dome
    for k in range(6):
        ang = math.radians(30.0 + k * 60.0)
        px = math.cos(ang) * (r * 0.96)
        py = math.sin(ang) * (r * 0.96)
        append_beveled_box(
            bm_trim,
            (px, py, 0.04 * scale),
            (0.032 * scale, 0.075 * scale, 0.11 * scale),
            bevel=0.006 * scale,
            segs=1,
            rot_euler=(0.0, 0.0, ang),
        )

    # Forward primary photoreceptor visor housing (faces -Y forward)
    append_beveled_box(bm_trim, (0.0, -r * 0.92, 0.075 * scale), (0.11 * scale, 0.065 * scale, 0.088 * scale), bevel=0.012 * scale, segs=1)
    append_sphere(bm_eye, (0.0, -r * 1.01, 0.075 * scale), 0.036 * scale, 0.028 * scale, 0.036 * scale, segs=24, rings=12)

    # Holoprojector lens + diagnostic status LED
    append_cylinder(bm_mech, (0.085 * scale, -r * 0.72, 0.13 * scale), (0.105 * scale, -r * 0.98, 0.14 * scale), 0.028 * scale, 0.024 * scale, segs=24)
    append_sphere(bm_glow, (-0.085 * scale, -r * 0.96, 0.035 * scale), 0.018 * scale, 0.018 * scale, 0.018 * scale, segs=24, rings=12)

    _finalize_part("AstromechDomeShell", bm_dome, mat_dome, astro, uv_scale=0.65, smooth_deg=48.0)
    _finalize_part("AstromechDomeTrim", bm_trim, mat_trim, astro, uv_scale=0.65, smooth_deg=36.0)
    _finalize_part("AstromechDomeMech", bm_mech, mat_mech, astro, uv_scale=0.80, smooth_deg=36.0)
    _finalize_part("AstromechDomeEye", bm_eye, mat_eye, astro, uv_scale=1.0, smooth_deg=60.0)
    _finalize_part("AstromechDomeGlow", bm_glow, mat_glow, astro, uv_scale=1.0, smooth_deg=60.0)
    return astro


def add_wedge_section_ring(y_pos, half_w, top_w, bot_w, z_top, z_chine, z_bot, bev=0.05):
    """
    Create a 16-point closed faceted Republic arrowhead/trapezoid cross-section ring
    in the XZ plane at `y_pos`, with chamfered corners for clean specular highlights.
    """
    b = min(bev, half_w * 0.22, max(0.01, (z_top - z_bot) * 0.18))
    # 8 base vertices ordered CCW in XZ plane -> expanded to 16 chamfered vertices
    pts = [
        (top_w - b, y_pos, z_top),
        (top_w, y_pos, z_top - b * 0.7),
        (half_w - b * 0.5, y_pos, z_chine + b),
        (half_w, y_pos, z_chine),
        (half_w - b * 0.5, y_pos, z_chine - b),
        (bot_w, y_pos, z_bot + b * 0.7),
        (bot_w - b, y_pos, z_bot),
        (0.0, y_pos, z_bot - b * 0.35),
        (-(bot_w - b), y_pos, z_bot),
        (-bot_w, y_pos, z_bot + b * 0.7),
        (-(half_w - b * 0.5), y_pos, z_chine - b),
        (-half_w, y_pos, z_chine),
        (-(half_w - b * 0.5), y_pos, z_chine + b),
        (-top_w, y_pos, z_top - b * 0.7),
        (-(top_w - b), y_pos, z_top),
        (0.0, y_pos, z_top + b * 0.35),
    ]
    return pts


def _make_republic_materials(prefix, seed_base, accent_rgb=(0.54, 0.11, 0.12), accent_name="Crimson", hull_rgb=(0.78, 0.77, 0.73), glow_rgb=(0.30, 0.82, 1.0)):
    """Create a cohesive 2K PBR Republic material suite (size=2048) for a ship."""
    mats = {}
    mats["hull"] = make_pbr_hull_material(
        f"{prefix}_HullWhite",
        base_rgb=hull_rgb,
        accent_rgb=None,
        metallic=0.18,
        roughness=0.46,
        weather=0.42,
        panel_scale=8,
        style="military",
        size=2048,
        seed=seed_base,
    )
    mats["accent"] = make_pbr_hull_material(
        f"{prefix}_{accent_name}",
        base_rgb=accent_rgb,
        accent_rgb=None,
        metallic=0.17,
        roughness=0.44,
        weather=0.46,
        panel_scale=8,
        style="military",
        size=2048,
        seed=seed_base + 19,
    )
    mats["trim"] = make_pbr_hull_material(
        f"{prefix}_ArmorSlate",
        base_rgb=(0.30, 0.32, 0.35),
        accent_rgb=None,
        metallic=0.38,
        roughness=0.46,
        weather=0.44,
        panel_scale=10,
        style="military",
        size=2048,
        seed=seed_base + 37,
    )
    mats["mech"] = make_pbr_hull_material(
        f"{prefix}_Gunmetal",
        base_rgb=(0.17, 0.18, 0.21),
        accent_rgb=None,
        metallic=0.78,
        roughness=0.35,
        weather=0.40,
        panel_scale=12,
        style="gunmetal",
        size=2048,
        seed=seed_base + 53,
    )
    mats["glass"] = make_canopy_glass_material("EXT_CanopyGlass", tint=(0.04, 0.08, 0.13), alpha=0.42)
    mats["glow"] = make_emissive_material(f"{prefix}_EngineGlow", rgb=glow_rgb, strength=5.0)
    mats["mfd"] = make_emissive_material(f"{prefix}_CockpitMFD", rgb=(0.18, 0.90, 0.68), strength=3.4)
    mats["nav"] = make_emissive_material(f"{prefix}_SensorGlow", rgb=(1.0, 0.30, 0.16), strength=3.8)
    return mats


# ===========================================================================
# SHIP 1: Episode III Alpha-3 Nimbus V-Wing (vwing -> assets/fotg/v-wing.glb)
# ===========================================================================

def build_vwing(repo_root, meta_dir):
    clear_scene()
    root = make_empty("VWingRoot")
    mats = _make_republic_materials(
        "VWing",
        seed_base=101,
        accent_rgb=(0.56, 0.11, 0.12),
        accent_name="Crimson",
        hull_rgb=(0.79, 0.78, 0.74),
        glow_rgb=(0.45, 0.86, 1.0),
    )

    bm_hull = bmesh.new()
    bm_red = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_mfd = bmesh.new()
    bm_nav = bmesh.new()

    # 1. 100% WATERTIGHT Alpha-3 Nimbus Arrowhead Wedge Fuselage Loft
    #    Nose tip at y=-4.10 to aft closed engine bulkhead at y=+2.72
    stations = [
        # (y,    half_w, top_w, bot_w, z_top, z_chine, z_bot, bev)
        (-4.10,  0.10,   0.06,  0.07,  0.05,  -0.01,  -0.06, 0.015),
        (-3.92,  0.24,   0.14,  0.16,  0.11,  -0.01,  -0.11, 0.025),
        (-3.20,  0.54,   0.30,  0.34,  0.22,  -0.02,  -0.18, 0.040),
        (-2.20,  0.88,   0.48,  0.54,  0.34,  -0.02,  -0.26, 0.050),
        (-1.10,  1.16,   0.64,  0.72,  0.46,  -0.01,  -0.34, 0.055),
        ( 0.00,  1.34,   0.74,  0.84,  0.55,   0.00,  -0.40, 0.060),
        ( 1.05,  1.44,   0.78,  0.88,  0.60,   0.02,  -0.44, 0.060),
        ( 1.92,  1.26,   0.72,  0.78,  0.65,   0.04,  -0.48, 0.060),
        ( 2.52,  0.96,   0.58,  0.62,  0.68,   0.04,  -0.52, 0.055),
        ( 2.74,  0.82,   0.50,  0.54,  0.64,   0.04,  -0.48, 0.045),
    ]
    rings = [add_wedge_section_ring(*st) for st in stations]
    add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # 2. Multi-Layered Beveled Republic Wedge Armor & Crimson Livery Plates
    # Forward crimson nose arrowhead stripe & dorsal intake spine
    append_beveled_box(bm_red, (0.0, -2.55, 0.30), (0.34, 2.55, 0.14), bevel=0.03, rot_euler=(0.105, 0.0, 0.0))
    append_beveled_box(bm_hull, (0.0, -2.20, 0.42), (0.20, 1.90, 0.12), bevel=0.025, rot_euler=(0.115, 0.0, 0.0))
    # Forward nose dorsal intake scoop lip & recessed louvers
    append_beveled_box(bm_trim, (0.0, -3.12, 0.24), (0.24, 0.38, 0.12), bevel=0.02, rot_euler=(0.10, 0.0, 0.0))
    append_beveled_box(bm_mech, (0.0, -3.32, 0.21), (0.16, 0.08, 0.08), bevel=0.01)

    # Angled side cheek armor plates, Republic crimson flashes, and lateral intake scoops
    for sx in (-1.0, 1.0):
        # Upper wedge deck stepped armor panel
        append_beveled_box(
            bm_hull,
            (sx * 0.66, -1.55, 0.24),
            (0.46, 2.35, 0.10),
            bevel=0.025,
            rot_euler=(0.08, -sx * 0.26, -sx * 0.22),
        )
        # Crimson flank racing chevron stripe
        append_beveled_box(
            bm_red,
            (sx * 0.86, -0.65, 0.28),
            (0.36, 1.95, 0.09),
            bevel=0.022,
            rot_euler=(0.05, -sx * 0.28, -sx * 0.18),
        )
        # Aft upper shoulder crimson plate
        append_beveled_box(
            bm_red,
            (sx * 0.84, 1.48, 0.44),
            (0.48, 1.15, 0.12),
            bevel=0.025,
            rot_euler=(-0.04, -sx * 0.20, sx * 0.12),
        )
        # Forward lateral air intake scoop + dark recess + louver slats
        append_beveled_box(
            bm_trim,
            (sx * 0.94, -1.20, -0.02),
            (0.28, 0.92, 0.24),
            bevel=0.025,
            rot_euler=(0.0, 0.0, -sx * 0.22),
        )
        append_beveled_box(
            bm_mech,
            (sx * 0.90, -1.66, -0.02),
            (0.18, 0.10, 0.16),
            bevel=0.012,
            rot_euler=(0.0, 0.0, -sx * 0.22),
        )
        add_cooling_louvers(
            bm_mech,
            (sx * 1.14, 0.05, 0.02),
            count=5,
            step_vec=(0.0, 0.16, 0.0),
            slat_size=(0.14, 0.04, 0.16),
            rot_euler=(0.0, 0.0, -sx * 0.10),
        )
        # Ventral armored strake rail
        append_beveled_box(
            bm_trim,
            (sx * 0.44, -0.45, -0.38),
            (0.26, 2.85, 0.10),
            bevel=0.022,
            rot_euler=(-0.06, 0.0, -sx * 0.12),
        )

    # Ventral nose sensor keel & targeting blister
    append_beveled_box(bm_trim, (0.0, -2.85, -0.22), (0.32, 1.45, 0.14), bevel=0.028, rot_euler=(-0.09, 0.0, 0.0))
    append_sphere(bm_nav, (0.0, -3.55, -0.15), 0.055, 0.065, 0.045, segs=24, rings=12)

    # 3. Curved Beveled Teardrop EXT_CanopyGlass Canopy + Pilot Interior Tub
    # Sealed cockpit coaming collar sitting watertight on top of the wedge fuselage
    append_beveled_box(bm_trim, (0.0, -0.05, 0.54), (1.06, 2.38, 0.18), bevel=0.045)
    add_cockpit_interior_and_canopy(
        bm_trim,
        bm_mech,
        bm_glass,
        bm_mfd,
        center=(0.0, -0.02, 0.56),
        rx=0.49,
        ry=1.14,
        rz=0.45,
        style="fighter",
    )
    # Sculpted rear canopy headrest fairing smoothly bridging canopy to dorsal spine
    append_beveled_box(bm_hull, (0.0, 1.08, 0.68), (0.82, 0.68, 0.34), bevel=0.06, rot_euler=(-0.18, 0.0, 0.0))
    append_beveled_box(bm_red, (0.0, 1.12, 0.82), (0.42, 0.58, 0.10), bevel=0.025, rot_euler=(-0.22, 0.0, 0.0))

    # 4. Recessed Armored Astromech Socket + Articulated Q7/R4 AstromechDome
    astro_pos = (0.0, 1.66, 0.65)
    add_annular_ring(bm_trim, (0.0, 1.66, 0.64), 0.25, 0.37, 0.16, axis="Z", segs=32, bevel=0.022)
    add_annular_ring(bm_red, (0.0, 1.66, 0.71), 0.28, 0.35, 0.04, axis="Z", segs=32, bevel=0.008)
    append_cylinder(bm_mech, (0.0, 1.66, 0.45), (0.0, 1.66, 0.60), 0.24, 0.24, segs=28)
    add_astromech_unit(
        root,
        location=(astro_pos[0], astro_pos[1], astro_pos[2] + 0.08),
        scale=1.0,
        mat_dome=mats["hull"],
        mat_trim=mats["accent"],
        mat_mech=mats["mech"],
        mat_eye=mats["glass"],
        mat_glow=mats["nav"],
        style="q7",
    )

    # 5. Twin Vertically Stacked Recessed Aft Ion Turbine Nacelles + Ribbed Heat Sinks
    # Heavy figure-8 armored aft engine cowling box
    append_beveled_box(bm_trim, (0.0, 2.38, 0.05), (1.12, 0.96, 1.24), bevel=0.08)
    append_beveled_box(bm_hull, (0.0, 2.32, 0.68), (0.86, 0.88, 0.18), bevel=0.04)
    append_beveled_box(bm_hull, (0.0, 2.32, -0.58), (0.86, 0.88, 0.18), bevel=0.04)
    # Side ribbed heat sinks flanking the stacked aft ion nacelles
    for sx in (-1.0, 1.0):
        add_cooling_louvers(
            bm_mech,
            (sx * 0.62, 2.36, 0.05),
            count=7,
            step_vec=(0.0, 0.0, 0.14),
            slat_size=(0.16, 0.74, 0.045),
            bevel=0.01,
        )
        # Aft stabilizer strake finlets
        append_beveled_box(bm_red, (sx * 0.68, 2.48, 0.52), (0.12, 0.66, 0.20), bevel=0.02, rot_euler=(0.0, -sx * 0.35, 0.0))
        append_beveled_box(bm_red, (sx * 0.68, 2.48, -0.42), (0.12, 0.66, 0.20), bevel=0.02, rot_euler=(0.0, sx * 0.35, 0.0))

    eng_upper = (0.0, 2.66, 0.36)
    eng_lower = (0.0, 2.66, -0.26)
    add_turbine_nozzle(bm_mech, bm_glow, eng_upper, radius=0.31, length=0.72, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
    add_turbine_nozzle(bm_mech, bm_glow, eng_lower, radius=0.31, length=0.72, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
    engine_pts = [
        (eng_upper[0], eng_upper[1] + 0.34, eng_upper[2]),
        (eng_lower[0], eng_lower[1] + 0.34, eng_lower[2]),
    ]

    # 6. Outer Circular Wing Hubs (r = 0.55m) + Twin Swivel-Mounted Twin-Barrel Laser Cannons
    hub_x = 1.68
    hub_y = 1.02
    hub_z = 0.04
    cannon_pts = []
    for sx in (1.0, -1.0):
        # Armored pylon bridging fuselage flank to circular wing hub
        append_beveled_box(bm_hull, (sx * 1.38, hub_y, hub_z), (0.52, 0.92, 0.44), bevel=0.045)
        append_beveled_box(bm_trim, (sx * 1.38, hub_y, hub_z + 0.24), (0.46, 0.72, 0.08), bevel=0.02)
        # Main r=0.55m beveled circular wing-pivot hub drum
        append_cylinder(
            bm_hull,
            (sx * 1.44, hub_y, hub_z),
            (sx * 1.94, hub_y, hub_z),
            0.55,
            0.55,
            segs=32,
            bevel=0.045,
        )
        # Crimson Republic outer drum trim ring & dark mechanical bearing races
        add_annular_ring(bm_red, (sx * 1.69, hub_y, hub_z), 0.48, 0.58, 0.22, axis="X", segs=32, bevel=0.02)
        add_annular_ring(bm_mech, (sx * 1.93, hub_y, hub_z), 0.26, 0.45, 0.08, axis="X", segs=28, bevel=0.015)

        # Swivel turret pod mounted on outer hub face
        tur_x = sx * 2.04
        append_cylinder(bm_mech, (sx * 1.90, hub_y, hub_z), (sx * 2.16, hub_y, hub_z), 0.25, 0.21, segs=28, bevel=0.02)
        append_beveled_box(bm_trim, (tur_x + sx * 0.06, hub_y - 0.14, hub_z), (0.18, 0.56, 0.44), bevel=0.03)
        # Twin vertically stacked laser cannon barrels per hub (4 total barrels)
        for sz_bar in (0.15, -0.15):
            tip = add_laser_cannon(
                bm_mech,
                (tur_x + sx * 0.08, hub_y - 0.18, hub_z + sz_bar),
                length=1.68,
                radius=0.046,
                dir_vec=(0.0, -1.0, 0.0),
            )
            cannon_pts.append((float(tip.x), float(tip.y), float(tip.z)))

    # 7. Four Articulating Side Radiator Wings (WingUpperLeft/Right, WingLowerLeft/Right)
    wing_specs = [
        ("WingUpperLeft",  +1.0, +1.0),
        ("WingUpperRight", -1.0, +1.0),
        ("WingLowerLeft",  +1.0, -1.0),
        ("WingLowerRight", -1.0, -1.0),
    ]
    for wname, sx, sz in wing_specs:
        piv_loc = (sx * hub_x, hub_y, hub_z + sz * 0.46)
        wpiv = make_empty(wname, parent=root, location=piv_loc)
        bm_wh = bmesh.new()
        bm_wr = bmesh.new()
        bm_wm = bmesh.new()

        # Hinge knuckle collar anchored right at pivot (0, 0, 0)
        append_cylinder(bm_wm, (-0.12, -0.26, 0.0), (0.12, -0.26, 0.0), 0.14, 0.14, segs=24, bevel=0.02)
        append_cylinder(bm_wm, (-0.12, 0.26, 0.0), (0.12, 0.26, 0.0), 0.14, 0.14, segs=24, bevel=0.02)

        # Multi-station sculpted airfoil radiator fin extending vertically (+/-Z) and swept aft (+Y)
        w_rings = []
        w_stations = [
            # (frac_z, x_off,  y_lead, y_trail, half_t)
            (0.00,    0.00,  -0.62,   0.82,    0.095),
            (0.22,    0.05,  -0.54,   1.38,    0.088),
            (0.55,    0.11,  -0.30,   2.18,    0.074),
            (0.85,    0.16,  -0.02,   2.62,    0.056),
            (1.00,    0.19,   0.26,   2.74,    0.040),
        ]
        span_h = 2.02
        for fz, xo, yl, yt, ht in w_stations:
            zc = sz * fz * span_h
            xc = sx * xo
            w_rings.append(
                add_airfoil_section_ring(
                    (xc, yl, zc),
                    (xc, yt, zc),
                    up_vec=(sx, 0.0, 0.0),
                    half_thick=ht,
                )
            )
        add_loft(bm_wh, w_rings, cap_start=True, cap_end=True)

        # Crimson Republic leading-edge & tip armor overlays (both sides of fin)
        append_beveled_box(
            bm_wr,
            (sx * 0.10, 0.42, sz * 1.10),
            (0.18, 0.88, 0.92),
            bevel=0.022,
            rot_euler=(-sz * 0.34, sx * sz * 0.094, 0.0),
        )
        append_beveled_box(
            bm_wr,
            (sx * 0.17, 1.52, sz * 1.82),
            (0.13, 1.68, 0.34),
            bevel=0.02,
            rot_euler=(0.0, sx * sz * 0.094, 0.0),
        )
        # Recessed dark gunmetal inner radiator louver grille (visible from inside & rear!)
        add_cooling_louvers(
            bm_wm,
            (sx * 0.02, 1.02, sz * 1.05),
            count=8,
            step_vec=(sx * 0.016, 0.12, sz * 0.17),
            slat_size=(0.06, 1.28, 0.05),
            rot_euler=(0.0, sx * sz * 0.094, 0.0),
            bevel=0.008,
        )
        # Outer structural rib reinforcement bar & aft tip stabilizer finlet
        append_beveled_box(
            bm_wm,
            (sx * 0.18, 1.24, sz * 1.00),
            (0.055, 0.14, 1.58),
            bevel=0.012,
            rot_euler=(-sz * 0.22, sx * sz * 0.094, 0.0),
        )
        append_beveled_box(
            bm_wm,
            (sx * 0.20, 2.52, sz * 1.98),
            (0.09, 0.56, 0.10),
            bevel=0.015,
        )

        _finalize_part(f"{wname}_Hull", bm_wh, mats["hull"], wpiv, uv_scale=0.22, smooth_deg=36.0)
        _finalize_part(f"{wname}_Crimson", bm_wr, mats["accent"], wpiv, uv_scale=0.24, smooth_deg=34.0)
        _finalize_part(f"{wname}_Mech", bm_wm, mats["mech"], wpiv, uv_scale=0.35, smooth_deg=34.0)

    # Finalize fixed fuselage meshes
    _finalize_part("VWing_Hull", bm_hull, mats["hull"], root, uv_scale=0.22, smooth_deg=36.0)
    _finalize_part("VWing_Crimson", bm_red, mats["accent"], root, uv_scale=0.24, smooth_deg=34.0)
    _finalize_part("VWing_Trim", bm_trim, mats["trim"], root, uv_scale=0.26, smooth_deg=34.0)
    _finalize_part("VWing_Mech", bm_mech, mats["mech"], root, uv_scale=0.34, smooth_deg=35.0)
    _finalize_part("VWing_CanopyGlass", bm_glass, mats["glass"], root, uv_scale=0.30, smooth_deg=65.0)
    _finalize_part("VWing_EngineGlow", bm_glow, mats["glow"], root, uv_scale=0.40, smooth_deg=50.0)
    _finalize_part("VWing_CockpitMFD", bm_mfd, mats["mfd"], root, uv_scale=0.40, smooth_deg=35.0)
    _finalize_part("VWing_SensorGlow", bm_nav, mats["nav"], root, uv_scale=0.50, smooth_deg=50.0)

    # 8. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mats["hull"],
        mats["mech"],
        nose_pt=(0.0, -2.20, -0.26),
        left_pt=(0.94, 1.32, -0.44),
        right_pt=(-0.94, 1.32, -0.44),
        ground_z=-1.52,
        pad_scale=0.82,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "v-wing.glb")
    out_meta = os.path.join(meta_dir, "vwing.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 2: Clone Wars V-19 Torrent Starfighter (v19 -> assets/fotg/v19.glb)
# ===========================================================================

def build_v19(repo_root, meta_dir):
    clear_scene()
    root = make_empty("V19Root")
    mats = _make_republic_materials(
        "V19",
        seed_base=209,
        accent_rgb=(0.58, 0.10, 0.12),
        accent_name="Crimson",
        hull_rgb=(0.80, 0.79, 0.75),
        glow_rgb=(0.28, 0.80, 1.0),
    )

    bm_hull = bmesh.new()
    bm_red = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_mfd = bmesh.new()
    bm_nav = bmesh.new()

    # 1. Sleek Sculpted Republic White & Crimson Fuselage Loft (Watertight)
    #    Beveled nose cone y=-4.40 back to twin-engine aft bulkhead y=+2.55
    stations = [
        # (y,    cx, cz,   rx,   rz,   super_exp, flat_bot)
        (-4.40, 0.0, -0.08, 0.09, 0.08, 0.90, 0.00),
        (-4.12, 0.0, -0.08, 0.24, 0.20, 0.88, 0.08),
        (-3.35, 0.0, -0.05, 0.46, 0.34, 0.84, 0.16),
        (-2.35, 0.0,  0.00, 0.66, 0.44, 0.80, 0.22),
        (-1.25, 0.0,  0.05, 0.82, 0.50, 0.76, 0.28),
        ( 0.00, 0.0,  0.08, 0.94, 0.56, 0.74, 0.32),
        ( 1.20, 0.0,  0.10, 1.02, 0.58, 0.74, 0.32),
        ( 2.10, 0.0,  0.08, 0.96, 0.54, 0.76, 0.28),
        ( 2.58, 0.0,  0.06, 0.84, 0.46, 0.78, 0.24),
    ]
    rings = [ellipse_ring(y, cx, cz, rx, rz, segs=28, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in stations]
    add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # Beveled metallic nose sensor cone + crimson Republic nose band
    append_cylinder(bm_mech, (0.0, -4.52, -0.08), (0.0, -4.32, -0.08), 0.04, 0.11, segs=24, bevel=0.015)
    append_cylinder(bm_red, (0.0, -4.18, -0.08), (0.0, -3.45, -0.05), 0.22, 0.45, segs=28, bevel=0.025)
    # Forward nose dorsal crimson stripe & armored chin radome
    append_beveled_box(bm_red, (0.0, -2.55, 0.36), (0.28, 1.65, 0.10), bevel=0.022, rot_euler=(0.12, 0.0, 0.0))
    append_beveled_box(bm_trim, (0.0, -2.65, -0.34), (0.36, 1.85, 0.14), bevel=0.025, rot_euler=(-0.08, 0.0, 0.0))
    append_sphere(bm_nav, (0.0, -3.56, -0.26), 0.055, 0.065, 0.045, segs=24, rings=12)

    # 2. Iconic Twin Side-Intake Nacelle Tunnels Running into Fixed Twin Rear Ion Engines
    engine_pts = []
    for sx in (1.0, -1.0):
        # Outer sculpted intake housing along flanks (x = +/-0.74, y = -1.95 .. +2.45)
        append_beveled_box(bm_hull, (sx * 0.74, 0.28, 0.08), (0.58, 4.30, 0.62), bevel=0.07)
        # Forward intake lip cowl in crimson & dark recessed intake duct
        append_beveled_box(bm_red, (sx * 0.76, -1.86, 0.08), (0.62, 0.32, 0.66), bevel=0.045)
        append_beveled_box(bm_mech, (sx * 0.76, -1.98, 0.08), (0.44, 0.14, 0.48), bevel=0.02)
        # Vertical splitter intake louvers inside each forward intake mouth
        add_cooling_louvers(
            bm_trim,
            (sx * 0.76, -1.94, 0.08),
            count=3,
            step_vec=(sx * 0.11, 0.0, 0.0),
            slat_size=(0.03, 0.24, 0.44),
            bevel=0.006,
        )
        # Side Republic crimson fuselage racing stripe & recessed flank armor panels
        append_beveled_box(bm_red, (sx * 1.04, -0.15, 0.14), (0.08, 2.85, 0.24), bevel=0.018)
        append_beveled_box(bm_trim, (sx * 0.98, 1.65, 0.26), (0.14, 1.35, 0.22), bevel=0.025)

        # Fixed aft engine nacelle cowling (NEVER attached to moving wings!)
        eng_c = (sx * 0.68, 2.66, 0.14)
        append_cylinder(bm_hull, (sx * 0.68, 1.85, 0.14), (sx * 0.68, 2.54, 0.14), 0.47, 0.45, segs=32, bevel=0.04)
        add_annular_ring(bm_red, (sx * 0.68, 2.24, 0.14), 0.42, 0.50, 0.24, axis="Y", segs=32, bevel=0.02)
        add_turbine_nozzle(bm_mech, bm_glow, eng_c, radius=0.39, length=0.80, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((eng_c[0], eng_c[1] + 0.38, eng_c[2]))

        # Armored cylindrical wing-root hinge drums mounted solidly on fuselage flanks
        append_cylinder(bm_trim, (sx * 0.92, 0.22, -0.10), (sx * 0.92, 1.24, -0.10), 0.30, 0.28, segs=28, bevel=0.03)
        add_annular_ring(bm_mech, (sx * 1.06, 0.72, -0.10), 0.18, 0.31, 0.36, axis="Y", segs=28, bevel=0.02)

    # 3. Stepped Curved Bubble EXT_CanopyGlass Canopy + Clone Pilot Interior
    append_beveled_box(bm_trim, (0.0, -0.52, 0.48), (1.16, 2.75, 0.18), bevel=0.045)
    add_cockpit_interior_and_canopy(
        bm_trim,
        bm_mech,
        bm_glass,
        bm_mfd,
        center=(0.0, -0.48, 0.50),
        rx=0.54,
        ry=1.34,
        rz=0.50,
        style="fighter",
    )
    # Stepped rear canopy spine fairing
    append_beveled_box(bm_hull, (0.0, 0.92, 0.66), (0.86, 0.66, 0.34), bevel=0.055, rot_euler=(-0.15, 0.0, 0.0))

    # 4. Recessed Dorsal Cooling Louver Spine + Mechanical Pipes
    append_beveled_box(bm_trim, (0.0, 1.72, 0.58), (0.76, 1.56, 0.20), bevel=0.035)
    append_beveled_box(bm_mech, (0.0, 1.72, 0.64), (0.50, 1.38, 0.12), bevel=0.02)
    add_cooling_louvers(
        bm_trim,
        (0.0, 1.72, 0.70),
        count=11,
        step_vec=(0.0, 0.12, 0.0),
        slat_size=(0.46, 0.055, 0.07),
        rot_euler=(0.38, 0.0, 0.0),
        bevel=0.008,
    )
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_red, (sx * 0.36, 1.72, 0.68), (0.12, 1.48, 0.10), bevel=0.02)
        add_pipe_run(
            bm_mech,
            [(sx * 0.28, 1.05, 0.66), (sx * 0.28, 2.38, 0.62), (sx * 0.44, 2.48, 0.42)],
            radius=0.032,
            segs=24,
        )

    # Ventral ordinance bay fairing + ventral tail hinge bracket
    append_beveled_box(bm_hull, (0.0, 0.35, -0.44), (0.98, 2.65, 0.24), bevel=0.05)
    append_cylinder(bm_trim, (-0.24, 2.08, -0.52), (0.24, 2.08, -0.52), 0.24, 0.24, segs=28, bevel=0.03)

    # 5. Folding Airfoil Wings: WingLeft & WingRight (with Wingtip Laser Cannons!)
    cannon_pts = []
    for wname, sx in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv_loc = (sx * 1.12, 0.72, -0.10)
        wpiv = make_empty(wname, parent=root, location=piv_loc)
        bm_wh = bmesh.new()
        bm_wr = bmesh.new()
        bm_wt = bmesh.new()
        bm_wm = bmesh.new()

        # Root hinge yoke anchored at (0, 0, 0)
        append_cylinder(bm_wm, (0.0, -0.42, 0.0), (0.0, 0.42, 0.0), 0.20, 0.20, segs=24, bevel=0.025)
        append_beveled_box(bm_wt, (sx * 0.24, 0.0, -0.05), (0.56, 1.24, 0.26), bevel=0.04)

        # Multi-station sculpted anhedral swept airfoil loft (extending to +/-4.58m local -> +/-5.70m world!)
        anhedral_rad = math.radians(22.0)
        ca = math.cos(anhedral_rad)
        sa = math.sin(anhedral_rad)
        up_n = Vector((sx * sa, 0.0, ca))
        w_stations = [
            # (span, y_lead, y_trail, half_t)
            (0.08,  -0.88,   0.92,    0.155),
            (0.95,  -0.78,   0.88,    0.140),
            (2.10,  -0.56,   0.84,    0.115),
            (3.45,  -0.28,   0.80,    0.086),
            (4.65,  -0.02,   0.78,    0.062),
        ]
        w_rings = []
        for sp, yl, yt, ht in w_stations:
            px = sx * sp * ca
            pz = -sp * sa
            w_rings.append(add_airfoil_section_ring((px, yl, pz), (px, yt, pz), up_n, ht, camber=0.015))
        add_loft(bm_wh, w_rings, cap_start=True, cap_end=True)

        # Republic crimson wing stripes & beveled armor control surfaces
        for sp_mid, y_mid, w_len, c_len in [
            (1.35, 0.08, 0.72, 1.38),
            (3.15, 0.24, 0.86, 0.96),
        ]:
            px = sx * sp_mid * ca
            pz = -sp_mid * sa
            append_beveled_box(
                bm_wr,
                (px, y_mid, pz),
                (w_len, c_len, 0.24),
                bevel=0.025,
                rot_euler=(0.0, sx * anhedral_rad, 0.0),
            )
        # Trailing-edge flap & recessed mechanical louver strip
        px_f = sx * 2.25 * ca
        pz_f = -2.25 * sa
        append_beveled_box(
            bm_wt,
            (px_f, 0.66, pz_f),
            (2.45, 0.34, 0.15),
            bevel=0.02,
            rot_euler=(0.0, sx * anhedral_rad, 0.0),
        )
        add_cooling_louvers(
            bm_wm,
            (sx * 1.90 * ca, -0.18, -1.90 * sa + 0.09),
            count=6,
            step_vec=(sx * 0.24 * ca, 0.04, -0.24 * sa),
            slat_size=(0.14, 0.38, 0.06),
            rot_euler=(0.0, sx * anhedral_rad, 0.0),
            bevel=0.008,
        )

        # Armored wingtip weapon nacelle pod + wingtip stabilizing finlet
        tip_x = sx * 4.72 * ca
        tip_z = -4.72 * sa
        append_cylinder(bm_wt, (tip_x, -0.28, tip_z), (tip_x, 0.98, tip_z), 0.17, 0.14, segs=28, bevel=0.025)
        append_beveled_box(
            bm_wr,
            (tip_x + sx * 0.14, 0.42, tip_z),
            (0.10, 0.92, 0.42),
            bevel=0.018,
            rot_euler=(0.0, sx * anhedral_rad, 0.0),
        )

        # Twin Multi-Stage Laser Cannon mounted cleanly at forward tip of WingLeft / WingRight
        local_tip = add_laser_cannon(
            bm_wm,
            (tip_x, -0.22, tip_z),
            length=2.25,
            radius=0.068,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((
            float(piv_loc[0] + local_tip.x),
            float(piv_loc[1] + local_tip.y),
            float(piv_loc[2] + local_tip.z),
        ))

        _finalize_part(f"{wname}_Hull", bm_wh, mats["hull"], wpiv, uv_scale=0.20, smooth_deg=38.0)
        _finalize_part(f"{wname}_Crimson", bm_wr, mats["accent"], wpiv, uv_scale=0.22, smooth_deg=35.0)
        _finalize_part(f"{wname}_Trim", bm_wt, mats["trim"], wpiv, uv_scale=0.26, smooth_deg=35.0)
        _finalize_part(f"{wname}_Mech", bm_wm, mats["mech"], wpiv, uv_scale=0.32, smooth_deg=35.0)

    # 6. Folding Ventral Tail Fin: WingCenter (pivots cleanly under aft fuselage)
    wc_piv_loc = (0.0, 2.08, -0.52)
    wc_piv = make_empty("WingCenter", parent=root, location=wc_piv_loc)
    bm_ch = bmesh.new()
    bm_cr = bmesh.new()
    bm_ct = bmesh.new()
    bm_cm = bmesh.new()

    append_cylinder(bm_cm, (-0.18, 0.0, 0.0), (0.18, 0.0, 0.0), 0.18, 0.18, segs=24, bevel=0.022)
    c_stations = [
        # (z_loc, y_lead, y_trail, half_t)
        (-0.04,  -0.78,   0.98,    0.155),
        (-0.85,  -0.62,   0.94,    0.130),
        (-1.85,  -0.36,   0.88,    0.102),
        (-2.75,  -0.08,   0.82,    0.075),
        (-3.28,   0.18,   0.78,    0.052),
    ]
    c_rings = [add_airfoil_section_ring((0.0, yl, zl), (0.0, yt, zl), (1.0, 0.0, 0.0), ht) for (zl, yl, yt, ht) in c_stations]
    add_loft(bm_ch, c_rings, cap_start=True, cap_end=True)

    # Republic crimson stripes, recessed rudder control panel, and ventral tip pod
    append_beveled_box(bm_cr, (0.0, 0.24, -1.35), (0.24, 0.88, 0.68), bevel=0.025)
    append_beveled_box(bm_cr, (0.0, 0.44, -2.85), (0.15, 0.72, 0.56), bevel=0.02)
    append_beveled_box(bm_ct, (0.0, 0.76, -1.75), (0.16, 0.28, 1.95), bevel=0.02)
    append_cylinder(bm_cm, (0.0, 0.05, -3.30), (0.0, 0.88, -3.30), 0.075, 0.06, segs=24, bevel=0.015)

    _finalize_part("WingCenter_Hull", bm_ch, mats["hull"], wc_piv, uv_scale=0.20, smooth_deg=38.0)
    _finalize_part("WingCenter_Crimson", bm_cr, mats["accent"], wc_piv, uv_scale=0.22, smooth_deg=35.0)
    _finalize_part("WingCenter_Trim", bm_ct, mats["trim"], wc_piv, uv_scale=0.26, smooth_deg=35.0)
    _finalize_part("WingCenter_Mech", bm_cm, mats["mech"], wc_piv, uv_scale=0.34, smooth_deg=35.0)

    # Finalize fixed fuselage meshes
    _finalize_part("V19_Hull", bm_hull, mats["hull"], root, uv_scale=0.20, smooth_deg=38.0)
    _finalize_part("V19_Crimson", bm_red, mats["accent"], root, uv_scale=0.22, smooth_deg=35.0)
    _finalize_part("V19_Trim", bm_trim, mats["trim"], root, uv_scale=0.26, smooth_deg=35.0)
    _finalize_part("V19_Mech", bm_mech, mats["mech"], root, uv_scale=0.32, smooth_deg=35.0)
    _finalize_part("V19_CanopyGlass", bm_glass, mats["glass"], root, uv_scale=0.28, smooth_deg=65.0)
    _finalize_part("V19_EngineGlow", bm_glow, mats["glow"], root, uv_scale=0.40, smooth_deg=50.0)
    _finalize_part("V19_CockpitMFD", bm_mfd, mats["mfd"], root, uv_scale=0.40, smooth_deg=35.0)
    _finalize_part("V19_SensorGlow", bm_nav, mats["nav"], root, uv_scale=0.50, smooth_deg=50.0)

    # 7. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mats["hull"],
        mats["mech"],
        nose_pt=(0.0, -2.55, -0.34),
        left_pt=(0.88, 1.15, -0.42),
        right_pt=(-0.88, 1.15, -0.42),
        ground_z=-1.68,
        pad_scale=0.92,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "v19.glb")
    out_meta = os.path.join(meta_dir, "v19.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 3: Yoda's Custom Eta-2 Actis Interceptor (eta2_yoda -> assets/fotg/eta2_yoda.glb)
# ===========================================================================

def _build_eta2_spherical_cockpit(bm_hull, bm_green, bm_trim, bm_mech, bm_glass, bm_mfd, center):
    """
    Build Yoda's iconic compact spherical Eta-2 Actis cockpit pod with an open
    forward glass hemisphere, TIE/Kuat circular front viewport bezel + 6 radial
    bow mullions, and clearly visible Jedi pilot seat + glowing instrument dash.
    """
    cx, cy, cz = center
    rx, ry, rz = 0.68, 0.86, 0.64

    # 1. Aft armored opaque spherical shell (covers rear + lower belly, leaving front-upper open for glass!)
    #    Loft rings from rear pole (phi=pi) forward to the circular canopy opening ring
    aft_rings = []
    segs = 32
    aft_phis = [math.radians(a) for a in (172.0, 154.0, 134.0, 114.0, 96.0, 80.0)]
    for phi in aft_phis:
        sp = math.sin(phi)
        cp = math.cos(phi)  # -1 at rear (+Y), +1 at front (-Y)
        ring = []
        for k in range(segs):
            th = (2.0 * math.pi * k) / segs
            px = cx + rx * sp * math.cos(th)
            pz = cz + rz * sp * math.sin(th)
            # Tilt opening slightly forward at the bottom chin so belly stays sealed
            y_shift = -cp * ry + (0.16 * ry if math.sin(th) < 0.0 else -0.04 * ry) * (1.0 - abs(cp))
            ring.append((px, cy + y_shift, pz))
        aft_rings.append(ring)
    add_loft(bm_green, aft_rings, cap_start=True, cap_end=False)

    # Lower armored chin hull belly under the front canopy (watertight lower bowl)
    append_beveled_box(bm_hull, (cx, cy - 0.16, cz - 0.42), (1.02, 1.32, 0.28), bevel=0.07)
    append_beveled_box(bm_trim, (cx, cy - 0.48, cz - 0.30), (0.86, 0.68, 0.24), bevel=0.05, rot_euler=(0.24, 0.0, 0.0))

    # Top circular cockpit entry hatch collar + green armor plates on rear pod
    add_annular_ring(bm_trim, (cx, cy + 0.14, cz + 0.59), 0.22, 0.38, 0.09, axis="Z", segs=28, bevel=0.016)
    append_cylinder(bm_hull, (cx, cy + 0.14, cz + 0.56), (cx, cy + 0.14, cz + 0.64), 0.23, 0.21, segs=28, bevel=0.015)
    for sx in (-1.0, 1.0):
        append_beveled_box(
            bm_hull,
            (cx + sx * 0.56, cy + 0.34, cz + 0.12),
            (0.24, 0.72, 0.48),
            bevel=0.05,
            rot_euler=(0.0, sx * 0.22, -sx * 0.18),
        )

    # 2. Visible Jedi Pilot Cockpit Interior (seat, headrest, flight yoke, glowing MFD dash)
    append_beveled_box(bm_mech, (cx, cy + 0.02, cz - 0.26), (0.84, 1.04, 0.14), bevel=0.03)
    # Recessed interior aft bulkhead behind pilot seat
    append_cylinder(bm_mech, (cx, cy + 0.42, cz + 0.02), (cx, cy + 0.54, cz + 0.02), 0.54, 0.50, segs=28)
    # Compact Jedi pilot seat + angled backrest + headrest
    append_beveled_box(bm_mech, (cx, cy + 0.24, cz + 0.05), (0.42, 0.16, 0.48), bevel=0.04, rot_euler=(-0.22, 0.0, 0.0))
    append_beveled_box(bm_trim, (cx, cy + 0.28, cz + 0.26), (0.28, 0.10, 0.18), bevel=0.03)
    # Slanted forward instrument dashboard + glowing holographic MFD screen
    append_beveled_box(bm_mech, (cx, cy - 0.36, cz - 0.08), (0.76, 0.26, 0.28), bevel=0.035, rot_euler=(0.35, 0.0, 0.0))
    append_beveled_box(bm_mfd, (cx, cy - 0.28, cz + 0.03), (0.50, 0.05, 0.12), bevel=0.01, rot_euler=(0.35, 0.0, 0.0))
    # Twin control stick columns
    append_cylinder(bm_mech, (cx - 0.14, cy - 0.24, cz - 0.18), (cx - 0.14, cy - 0.18, cz + 0.02), 0.025, 0.022, segs=24)
    append_cylinder(bm_mech, (cx + 0.14, cy - 0.24, cz - 0.18), (cx + 0.14, cy - 0.18, cz + 0.02), 0.025, 0.022, segs=24)

    # 3. Sweeping Front-Facing Curved EXT_CanopyGlass Dome
    g_phis = [math.radians(a) for a in (10.0, 26.0, 44.0, 62.0, 80.0, 94.0)]
    g_rings = []
    g_segs = 28
    for phi in g_phis:
        sp = math.sin(phi)
        cp = math.cos(phi)
        ring = []
        for k in range(g_segs):
            # Upper 210 deg arc from -15 deg to +195 deg
            th = math.radians(-15.0 + (210.0 * k) / (g_segs - 1))
            px = cx + (rx * 0.96) * sp * math.cos(th)
            pz = cz + (rz * 0.96) * sp * math.sin(th)
            py = cy - (ry * 0.98) * cp
            ring.append((px, py, pz))
        g_rings.append(ring)
    vrings = [[bm_glass.verts.new(Vector(p)) for p in r] for r in g_rings]
    for i in range(len(vrings) - 1):
        for j in range(g_segs - 1):
            try:
                bm_glass.faces.new((vrings[i][j], vrings[i + 1][j], vrings[i + 1][j + 1], vrings[i][j + 1]))
            except ValueError:
                pass
    # Cap front nose glass disc cleanly (outward normal toward -Y)
    try:
        bm_glass.faces.new(tuple(reversed(vrings[0])))
    except ValueError:
        pass

    # 4. Iconic Kuat / Eta-2 Circular Front Viewport Bezel + 6 Radial Metallic Bow Mullions
    ring_y = cy - ry * 0.80
    ring_r = 0.34
    add_annular_ring(
        bm_trim,
        (cx, ring_y, cz + 0.12),
        ring_r - 0.045,
        ring_r + 0.045,
        0.075,
        axis="Y",
        segs=32,
        bevel=0.014,
        rot_euler=(0.18, 0.0, 0.0),
    )
    # Radial structural bow spokes radiating from the circular front ring back to the cockpit frame
    for ang_deg in (18.0, 56.0, 90.0, 124.0, 162.0, 200.0, 340.0):
        ang = math.radians(ang_deg)
        p0 = Vector((cx + math.cos(ang) * ring_r, ring_y, cz + 0.12 + math.sin(ang) * ring_r))
        p1 = Vector((cx + math.cos(ang) * (rx * 0.99), cy + 0.06, cz + math.sin(ang) * (rz * 0.99)))
        append_cylinder(bm_trim, p0, p1, 0.028, 0.032, segs=24)

    # Main mid-canopy structural hoop arch
    prev = None
    for k in range(15):
        th = math.radians(-12.0 + (204.0 * k) / 14.0)
        pt = Vector((cx + rx * 1.00 * math.cos(th), cy + 0.05, cz + rz * 1.00 * math.sin(th)))
        if prev is not None:
            append_cylinder(bm_trim, prev, pt, 0.036, 0.036, segs=24)
        prev = pt


def build_eta2_yoda(repo_root, meta_dir):
    clear_scene()
    root = make_empty("Eta2YodaRoot")
    mats = _make_republic_materials(
        "Eta2Yoda",
        seed_base=317,
        accent_rgb=(0.38, 0.54, 0.24),
        accent_name="YodaOlive",
        hull_rgb=(0.80, 0.79, 0.75),
        glow_rgb=(0.32, 0.84, 1.0),
    )

    bm_hull = bmesh.new()
    bm_green = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_mfd = bmesh.new()
    bm_nav = bmesh.new()

    # 1. Crisp Razor-Sharp Compact Twin-Forked Dagger Fuselage
    # Central armored bridge deck behind the fork bay (connects port & starboard daggers cleanly)
    append_beveled_box(bm_trim, (0.0, 0.36, -0.02), (1.76, 2.28, 0.24), bevel=0.045)
    append_beveled_box(bm_hull, (0.0, -0.68, -0.04), (1.06, 0.54, 0.22), bevel=0.04)

    # Port (+X) and Starboard (-X) Razor-Beveled Dagger Forks (length y=-2.82 to +1.48)
    for sx in (1.0, -1.0):
        # Multi-station faceted diamond-bevel airfoil loft for crisp razor dagger silhouette
        f_stations = [
            # (y_pos, x_in, x_out, z_top, z_bot)
            (-2.82,  0.46, 0.62,  0.035, -0.040),
            (-2.48,  0.42, 0.80,  0.065, -0.070),
            (-1.82,  0.39, 1.12,  0.095, -0.100),
            (-1.02,  0.38, 1.44,  0.125, -0.125),
            (-0.18,  0.46, 1.66,  0.145, -0.135),
            ( 0.68,  0.52, 1.68,  0.140, -0.130),
            ( 1.46,  0.56, 1.56,  0.105, -0.105),
        ]
        f_rings = []
        for yp, xi, xo, zt, zb in f_stations:
            mid_x = 0.5 * (xi + xo)
            xm1 = xi + (xo - xi) * 0.22
            xm2 = xi + (xo - xi) * 0.78
            ring = [
                (sx * xi,  yp,  zt * 0.45),
                (sx * xm1, yp,  zt),
                (sx * mid_x, yp, zt * 1.08),
                (sx * xm2, yp,  zt * 0.88),
                (sx * xo,  yp,  zt * 0.28),
                (sx * xo,  yp,  zb * 0.28),
                (sx * xm2, yp,  zb * 0.88),
                (sx * mid_x, yp, zb * 1.08),
                (sx * xm1, yp,  zb),
                (sx * xi,  yp,  zb * 0.45),
            ]
            if sx < 0.0:
                ring.reverse()
            f_rings.append(ring)
        add_loft(bm_hull, f_rings, cap_start=True, cap_end=True)

        # Layered Yoda Lime-Olive Green Armor Plates (both upper & lower fork surfaces)
        for sz_face in (1.0, -1.0):
            # Primary swept olive-green dagger armor panel
            append_beveled_box(
                bm_green,
                (sx * 0.94, -0.82, sz_face * 0.13),
                (0.56, 2.08, 0.065),
                bevel=0.018,
                rot_euler=(0.0, 0.0, -sx * 0.26),
            )
            # Forward tip green chevron flash
            append_beveled_box(
                bm_green,
                (sx * 0.62, -2.18, sz_face * 0.085),
                (0.24, 0.96, 0.055),
                bevel=0.014,
                rot_euler=(0.0, 0.0, -sx * 0.24),
            )
            # Aft olive-green wing root panel
            append_beveled_box(
                bm_green,
                (sx * 1.18, 0.68, sz_face * 0.145),
                (0.68, 1.16, 0.065),
                bevel=0.018,
            )
            # Recessed dark mechanical radiator grill slot in mid-wing
            add_cooling_louvers(
                bm_mech,
                (sx * 1.14, 0.18, sz_face * 0.155),
                count=5,
                step_vec=(0.0, 0.11, 0.0),
                slat_size=(0.36, 0.04, 0.04),
                bevel=0.006,
            )

        # Inner Fork Bay Armored Wall, Mechanical Pipes & Structural Ribs
        append_beveled_box(bm_mech, (sx * 0.37, -1.65, -0.02), (0.08, 1.92, 0.15), bevel=0.015)
        add_pipe_run(
            bm_mech,
            [(sx * 0.34, -0.82, 0.04), (sx * 0.34, -1.78, 0.04), (sx * 0.39, -2.35, 0.00)],
            radius=0.022,
            segs=24,
        )
        # Subtle outer-fork compact ion cannon barrel (visual detail matching film Eta-2!)
        append_cylinder(bm_mech, (sx * 1.14, -1.10, -0.02), (sx * 1.04, -1.78, -0.02), 0.048, 0.032, segs=24, bevel=0.008)
        append_cylinder(bm_mech, (sx * 1.04, -1.76, -0.02), (sx * 1.02, -2.02, -0.02), 0.024, 0.020, segs=24)

        # Outboard S-foil hinge rail bar along wing edge
        append_cylinder(bm_mech, (sx * 1.66, -0.22, 0.0), (sx * 1.66, 1.24, 0.0), 0.085, 0.085, segs=24, bevel=0.015)

    # Central fork bay forward sensor/targeting bulkhead
    append_beveled_box(bm_mech, (0.0, -0.88, -0.02), (0.64, 0.24, 0.18), bevel=0.025)
    append_sphere(bm_nav, (0.0, -1.02, -0.02), 0.05, 0.045, 0.05, segs=24, rings=12)

    # 2. Primary Forward Laser Cannons Nestled Inside Inner Fork Bay (2 Cannons!)
    cannon_pts = []
    for sx in (1.0, -1.0):
        tip = add_laser_cannon(
            bm_mech,
            (sx * 0.30, -0.78, -0.03),
            length=1.92,
            radius=0.046,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((float(tip.x), float(tip.y), float(tip.z)))

    # 3. Spherical Aft Cockpit Pod + Curved Front EXT_CanopyGlass Bubble
    _build_eta2_spherical_cockpit(bm_hull, bm_green, bm_trim, bm_mech, bm_glass, bm_mfd, center=(0.0, 0.42, 0.20))

    # 4. Recessed Port-Wing (+X) R2 Astromech Socket & AstromechDome Node
    astro_x, astro_y, astro_z = 0.96, -0.44, 0.12
    add_annular_ring(bm_trim, (astro_x, astro_y, astro_z + 0.02), 0.22, 0.31, 0.11, axis="Z", segs=32, bevel=0.018)
    add_annular_ring(bm_green, (astro_x, astro_y, astro_z + 0.07), 0.24, 0.30, 0.035, axis="Z", segs=32, bevel=0.008)
    # Ventral droid socket foot-housing blister under port wing
    append_cylinder(bm_trim, (astro_x, astro_y, -0.10), (astro_x, astro_y, -0.26), 0.24, 0.19, segs=28, bevel=0.02)
    add_astromech_unit(
        root,
        location=(astro_x, astro_y, astro_z + 0.08),
        scale=0.88,
        mat_dome=mats["hull"],
        mat_trim=mats["accent"],
        mat_mech=mats["mech"],
        mat_eye=mats["glass"],
        mat_glow=mats["glow"],
        style="r2",
    )

    # 5. Twin Recessed Aft Ion Engines (add_turbine_nozzle)
    engine_pts = []
    for sx in (1.0, -1.0):
        # Armored engine housing pod under/flanking aft cockpit
        append_cylinder(bm_trim, (sx * 0.46, 0.96, -0.02), (sx * 0.46, 1.72, -0.02), 0.32, 0.29, segs=28, bevel=0.03)
        append_beveled_box(bm_green, (sx * 0.46, 1.38, 0.24), (0.34, 0.72, 0.10), bevel=0.02)
        eng_c = (sx * 0.46, 1.90, -0.02)
        add_turbine_nozzle(bm_mech, bm_glow, eng_c, radius=0.26, length=0.66, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((eng_c[0], eng_c[1] + 0.32, eng_c[2]))

    # 6. Four Opening S-Foil Radiator Wing Flaps (WingTopLeft/Right, WingBottomLeft/Right)
    sfoil_specs = [
        ("WingTopLeft",     +1.0, +1.0),
        ("WingTopRight",    -1.0, +1.0),
        ("WingBottomLeft",  +1.0, -1.0),
        ("WingBottomRight", -1.0, -1.0),
    ]
    open_ang = math.radians(34.0)
    co = math.cos(open_ang)
    so = math.sin(open_ang)
    for wname, sx, sz in sfoil_specs:
        piv_loc = (sx * 1.66, 0.50, sz * 0.06)
        wpiv = make_empty(wname, parent=root, location=piv_loc)
        bm_wh = bmesh.new()
        bm_wg = bmesh.new()
        bm_wm = bmesh.new()

        # Cylindrical hinge knuckles at pivot origin
        append_cylinder(bm_wm, (0.0, -0.45, 0.0), (0.0, -0.22, 0.0), 0.065, 0.065, segs=24, bevel=0.01)
        append_cylinder(bm_wm, (0.0, 0.22, 0.0), (0.0, 0.45, 0.0), 0.065, 0.065, segs=24, bevel=0.01)

        # Swept trapezoidal S-foil panel angled cleanly open in flight pose!
        # Local unit vectors: radial out along flap = (sx * so, 0, sz * co), normal = (sx * co, 0, -sz * so)
        rad_v = Vector((sx * so, 0.0, sz * co))
        nrm_v = Vector((sx * co, 0.0, -sz * so))
        # Build beveled trapezoidal flap loft along radial span s = 0.04 .. 0.88
        s_stations = [
            (0.04, -0.68, 0.78, 0.036),
            (0.32, -0.58, 0.82, 0.032),
            (0.64, -0.44, 0.84, 0.028),
            (0.88, -0.28, 0.82, 0.022),
        ]
        s_rings = []
        for sp, yl, yt, ht in s_stations:
            base = rad_v * sp
            s_rings.append(
                add_airfoil_section_ring(
                    (base.x, yl, base.z),
                    (base.x, yt, base.z),
                    up_vec=nrm_v,
                    half_thick=ht,
                )
            )
        add_loft(bm_wh, s_rings, cap_start=True, cap_end=True)

        # Outer armored lime-olive green plating & bezel frame
        mid_p = rad_v * 0.46 + nrm_v * 0.022
        rot_y = -sx * sz * (math.pi * 0.5 - open_ang)
        append_beveled_box(
            bm_wg,
            (mid_p.x, 0.16, mid_p.z),
            (0.68, 1.06, 0.038),
            bevel=0.012,
            rot_euler=(0.0, rot_y, 0.0),
        )
        # Inner face dark gunmetal radiator cooling louver slats (classic Eta-2 S-foil detail!)
        inner_base = rad_v * 0.46 - nrm_v * 0.032
        add_cooling_louvers(
            bm_wm,
            (inner_base.x, 0.18, inner_base.z),
            count=8,
            step_vec=(rad_v.x * 0.085, 0.025, rad_v.z * 0.085),
            slat_size=(0.042, 0.96, 0.034),
            rot_euler=(0.0, rot_y, 0.0),
            bevel=0.006,
        )
        # Inner perimeter radiator rail bars
        for y_rail in (-0.36, 0.72):
            p0 = rad_v * 0.08 - nrm_v * 0.03 + Vector((0.0, y_rail, 0.0))
            p1 = rad_v * 0.84 - nrm_v * 0.03 + Vector((0.0, y_rail + 0.12, 0.0))
            append_cylinder(bm_wm, p0, p1, 0.024, 0.024, segs=24)

        _finalize_part(f"{wname}_Hull", bm_wh, mats["hull"], wpiv, uv_scale=0.28, smooth_deg=36.0)
        _finalize_part(f"{wname}_Olive", bm_wg, mats["accent"], wpiv, uv_scale=0.28, smooth_deg=34.0)
        _finalize_part(f"{wname}_Radiator", bm_wm, mats["mech"], wpiv, uv_scale=0.40, smooth_deg=34.0)

    # Finalize fixed ship meshes
    _finalize_part("Eta2Yoda_Hull", bm_hull, mats["hull"], root, uv_scale=0.26, smooth_deg=38.0)
    _finalize_part("Eta2Yoda_Olive", bm_green, mats["accent"], root, uv_scale=0.26, smooth_deg=44.0)
    _finalize_part("Eta2Yoda_Trim", bm_trim, mats["trim"], root, uv_scale=0.30, smooth_deg=36.0)
    _finalize_part("Eta2Yoda_Mech", bm_mech, mats["mech"], root, uv_scale=0.38, smooth_deg=36.0)
    _finalize_part("Eta2Yoda_CanopyGlass", bm_glass, mats["glass"], root, uv_scale=0.35, smooth_deg=65.0)
    _finalize_part("Eta2Yoda_EngineGlow", bm_glow, mats["glow"], root, uv_scale=0.45, smooth_deg=50.0)
    _finalize_part("Eta2Yoda_CockpitMFD", bm_mfd, mats["mfd"], root, uv_scale=0.45, smooth_deg=35.0)
    _finalize_part("Eta2Yoda_SensorGlow", bm_nav, mats["nav"], root, uv_scale=0.50, smooth_deg=50.0)

    # 7. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mats["hull"],
        mats["mech"],
        nose_pt=(0.0, -0.68, -0.18),
        left_pt=(0.86, 0.96, -0.18),
        right_pt=(-0.86, 0.96, -0.18),
        ground_z=-0.98,
        pad_scale=0.60,
    )

    out_glb = os.path.join(repo_root, "assets", "fotg", "eta2_yoda.glb")
    out_meta = os.path.join(meta_dir, "eta2_yoda.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, meta_out_json=out_meta)


# ===========================================================================
# SHIP 4: Clone Wars Nu-Class Republic Attack Shuttle (nu_shuttle -> assets/og/nu_shuttle.glb)
# ===========================================================================

def _build_nu_bridge(bm_hull, bm_red, bm_trim, bm_mech, bm_glass, bm_mfd):
    """
    Build the raised armored forward command bridge superstructure of the Nu-class
    Republic Attack Shuttle with angled V-shaped multi-pane EXT_CanopyGlass windshield
    and clearly visible dual-seat Clone pilot cockpit interior.
    """
    # Armored bridge base pedestal & aft roof superstructure (open in front for glass!)
    append_beveled_box(bm_hull, (0.0, -2.55, 1.72), (2.78, 4.10, 0.56), bevel=0.10)
    # Aft armored bridge cabin enclosure (y = -3.15 to -0.85)
    append_beveled_box(bm_hull, (0.0, -2.05, 2.38), (2.48, 2.55, 1.02), bevel=0.12)
    # Forward overhanging beveled bridge brow roof (y = -4.95 to -2.85)
    append_beveled_box(bm_hull, (0.0, -3.72, 2.74), (2.24, 2.25, 0.28), bevel=0.07, rot_euler=(0.14, 0.0, 0.0))
    append_beveled_box(bm_red, (0.0, -3.40, 2.92), (1.16, 2.45, 0.12), bevel=0.03, rot_euler=(0.08, 0.0, 0.0))

    # Visible 2-Seat Clone Pilot Cockpit Interior inside bridge cavity
    append_beveled_box(bm_mech, (0.0, -3.70, 1.98), (2.05, 1.95, 0.16), bevel=0.03)
    for sx in (-0.54, 0.54):
        # Pilot bucket seat + headrest + Clone helmet silhouette
        append_beveled_box(bm_mech, (sx, -3.45, 2.30), (0.48, 0.20, 0.62), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
        append_sphere(bm_hull, (sx, -3.54, 2.52), 0.16, 0.18, 0.19, segs=24, rings=12)
    # Wide forward angled tactical instrument console + dual glowing MFD strips
    append_beveled_box(bm_mech, (0.0, -4.42, 2.12), (1.76, 0.52, 0.38), bevel=0.04, rot_euler=(0.32, 0.0, 0.0))
    append_beveled_box(bm_mfd, (-0.48, -4.28, 2.26), (0.58, 0.08, 0.16), bevel=0.015, rot_euler=(0.32, 0.0, 0.0))
    append_beveled_box(bm_mfd, (0.48, -4.28, 2.26), (0.58, 0.08, 0.16), bevel=0.015, rot_euler=(0.32, 0.0, 0.0))

    # Multi-pane angled V-shaped EXT_CanopyGlass wrap-around armored windshield
    bot_pts = [
        (-1.26, -3.05, 1.96),
        (-1.14, -4.35, 1.94),
        (-0.56, -4.98, 1.92),
        ( 0.00, -5.22, 1.92),
        ( 0.56, -4.98, 1.92),
        ( 1.14, -4.35, 1.94),
        ( 1.26, -3.05, 1.96),
    ]
    top_pts = [
        (-1.12, -2.98, 2.78),
        (-0.98, -4.12, 2.66),
        (-0.48, -4.64, 2.58),
        ( 0.00, -4.82, 2.56),
        ( 0.48, -4.64, 2.58),
        ( 0.98, -4.12, 2.66),
        ( 1.12, -2.98, 2.78),
    ]
    vb = [bm_glass.verts.new(Vector(p)) for p in bot_pts]
    vt = [bm_glass.verts.new(Vector(p)) for p in top_pts]
    for i in range(len(bot_pts) - 1):
        try:
            bm_glass.faces.new((vb[i], vb[i + 1], vt[i + 1], vt[i]))
        except ValueError:
            pass
    # Armored windshield vertical pillars + upper/lower perimeter frame rails
    for i in range(len(bot_pts)):
        append_cylinder(bm_trim, bot_pts[i], top_pts[i], 0.055, 0.052, segs=24)
    for i in range(len(bot_pts) - 1):
        append_cylinder(bm_trim, bot_pts[i], bot_pts[i + 1], 0.058, 0.058, segs=24)
        append_cylinder(bm_trim, top_pts[i], top_pts[i + 1], 0.058, 0.058, segs=24)

    # Dorsal bridge sensor domes & comm aerials
    for sx in (-0.76, 0.76):
        append_cylinder(bm_trim, (sx, -2.35, 2.86), (sx, -2.35, 3.06), 0.20, 0.16, segs=24, bevel=0.02)
        append_sphere(bm_mech, (sx, -2.35, 3.08), 0.14, 0.14, 0.10, segs=24, rings=12)


def build_nu_shuttle(repo_root, meta_dir):
    clear_scene()
    root = make_empty("NuShuttleRoot")
    mats = _make_republic_materials(
        "NuShuttle",
        seed_base=421,
        accent_rgb=(0.50, 0.10, 0.13),
        accent_name="Maroon",
        hull_rgb=(0.77, 0.76, 0.72),
        glow_rgb=(0.26, 0.78, 1.0),
    )

    bm_hull = bmesh.new()
    bm_red = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_mfd = bmesh.new()
    bm_nav = bmesh.new()

    # 1. Heavily Armored Trapezoidal Clone-Trooper Main Hull Loft (Watertight)
    #    Sloped assault ramp prow y=-7.25 to heavy stern engine bulkhead y=+7.00
    stations = [
        # (y,     half_w, top_w, bot_w, z_top, z_chine, z_bot, bev)
        (-7.25,   1.32,   0.92,  1.06,  0.34,  -0.25,  -0.88, 0.09),
        (-6.50,   1.82,   1.26,  1.42,  0.88,  -0.12,  -1.08, 0.11),
        (-5.10,   2.28,   1.56,  1.78,  1.42,   0.02,  -1.18, 0.13),
        (-3.20,   2.54,   1.72,  2.02,  1.58,   0.08,  -1.22, 0.14),
        (-0.80,   2.64,   1.76,  2.10,  1.62,   0.10,  -1.24, 0.15),
        ( 1.80,   2.66,   1.74,  2.12,  1.62,   0.10,  -1.24, 0.15),
        ( 4.60,   2.56,   1.66,  2.04,  1.56,   0.08,  -1.20, 0.14),
        ( 6.40,   2.34,   1.52,  1.86,  1.46,   0.06,  -1.14, 0.12),
        ( 7.00,   2.18,   1.42,  1.72,  1.38,   0.06,  -1.06, 0.10),
    ]
    rings = [add_wedge_section_ring(*st) for st in stations]
    add_loft(bm_hull, rings, cap_start=True, cap_end=True)

    # 2. Forward Sloped Troop Assault Ramp Prow + Hydraulic Rams + Landing Floodlights
    append_beveled_box(bm_trim, (0.0, -6.58, 0.05), (2.28, 0.42, 1.56), bevel=0.06, rot_euler=(0.48, 0.0, 0.0))
    append_beveled_box(bm_hull, (0.0, -6.70, 0.02), (1.84, 0.24, 1.24), bevel=0.04, rot_euler=(0.48, 0.0, 0.0))
    append_beveled_box(bm_red, (0.0, -6.76, 0.22), (1.56, 0.16, 0.36), bevel=0.025, rot_euler=(0.48, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        # Twin heavy assault ramp hydraulic pistons
        append_cylinder(bm_mech, (sx * 0.88, -6.85, -0.78), (sx * 0.88, -6.25, 0.68), 0.095, 0.085, segs=24, bevel=0.015)
        # Forward chin assault floodlights
        append_beveled_box(bm_trim, (sx * 1.46, -6.28, -0.45), (0.36, 0.42, 0.28), bevel=0.03)
        append_beveled_box(bm_nav, (sx * 1.46, -6.50, -0.45), (0.22, 0.08, 0.16), bevel=0.01)

    # Side hull Republic crimson-maroon bands, recessed cooling vents & armor overlays
    for sx in (1.0, -1.0):
        append_beveled_box(bm_red, (sx * 2.48, 0.45, 0.48), (0.28, 7.80, 0.48), bevel=0.04, rot_euler=(0.0, sx * 0.36, 0.0))
        append_beveled_box(bm_hull, (sx * 2.52, -3.50, 0.32), (0.30, 3.20, 0.88), bevel=0.05, rot_euler=(0.0, sx * 0.34, 0.0))
        append_beveled_box(bm_trim, (sx * 2.42, 4.45, 0.56), (0.32, 2.85, 0.72), bevel=0.05, rot_euler=(0.0, sx * 0.36, 0.0))
        # Recessed troop-bay side heat exchanger louvers
        add_cooling_louvers(
            bm_mech,
            (sx * 2.56, 4.45, 0.56),
            count=7,
            step_vec=(0.0, 0.32, 0.0),
            slat_size=(0.14, 0.12, 0.48),
            rot_euler=(0.0, sx * 0.36, 0.0),
            bevel=0.012,
        )
        # Heavy armored wing-root pivot drum sponsons (x = +/-2.55, y = +1.05, z = +0.25)
        append_cylinder(bm_trim, (sx * 2.48, -0.45, 0.25), (sx * 2.48, 2.55, 0.25), 0.72, 0.68, segs=32, bevel=0.06)
        add_annular_ring(bm_red, (sx * 2.52, 1.05, 0.25), 0.56, 0.78, 0.92, axis="Y", segs=32, bevel=0.035)
        # Ventral armored strake rails
        append_beveled_box(bm_trim, (sx * 1.15, 0.65, -1.26), (0.56, 9.80, 0.22), bevel=0.04)

    # 3. Raised Forward Bridge Superstructure + Angled EXT_CanopyGlass + Dual Interior
    _build_nu_bridge(bm_hull, bm_red, bm_trim, bm_mech, bm_glass, bm_mfd)

    # 4. UNMISTAKABLE TALL BEVELED DORSAL STABILIZER FIN (Full Dorsal Spine!)
    #    Rises boldly from dorsal roof z=+1.55 up to z=+8.35!
    fin_stations = [
        # (z_h,  y_lead, y_trail, half_t)
        (1.52,  -1.25,   6.88,    0.44),
        (2.45,  -0.38,   6.92,    0.37),
        (3.85,   0.92,   6.96,    0.30),
        (5.45,   2.40,   6.98,    0.24),
        (7.05,   3.76,   6.94,    0.18),
        (8.35,   4.72,   6.82,    0.13),
    ]
    fin_rings = [add_airfoil_section_ring((0.0, yl, zh), (0.0, yt, zh), (1.0, 0.0, 0.0), ht) for (zh, yl, yt, ht) in fin_stations]
    add_loft(bm_hull, fin_rings, cap_start=True, cap_end=True)

    # Dorsal fin root armored fairing collar + recessed dorsal cooling louvers
    append_beveled_box(bm_trim, (0.0, 2.85, 1.72), (1.42, 7.65, 0.44), bevel=0.08)
    for sx in (-1.0, 1.0):
        add_cooling_louvers(
            bm_mech,
            (sx * 0.72, 2.45, 1.78),
            count=8,
            step_vec=(0.0, 0.52, 0.0),
            slat_size=(0.14, 0.22, 0.26),
            bevel=0.015,
        )
    # Bold crimson-maroon Republic stripes along dorsal stabilizer fin (mid-chord & upper tip!)
    append_beveled_box(bm_red, (0.0, 4.18, 4.45), (0.62, 2.15, 1.55), bevel=0.04, rot_euler=(0.35, 0.0, 0.0))
    append_beveled_box(bm_red, (0.0, 5.62, 7.45), (0.34, 2.08, 1.05), bevel=0.03)
    # Stepped armor reinforcement ribs & leading edge armor guard
    append_cylinder(bm_trim, (0.0, -1.15, 1.62), (0.0, 4.72, 8.32), 0.18, 0.11, segs=24, bevel=0.02)
    append_beveled_box(bm_trim, (0.0, 6.72, 5.05), (0.32, 0.46, 5.45), bevel=0.035)
    # Dual forward-swept sensor & comms aerial tips atop dorsal fin crest
    append_cylinder(bm_mech, (0.0, 5.05, 8.32), (0.0, 3.65, 8.65), 0.075, 0.028, segs=24)
    append_cylinder(bm_mech, (0.0, 6.35, 8.32), (0.0, 5.45, 8.58), 0.060, 0.022, segs=24)
    append_sphere(bm_nav, (0.0, 3.62, 8.66), 0.055, 0.055, 0.055, segs=24, rings=12)

    # 5. Four Heavy Laser Cannons (2 Forward Cheek Cannons + 2 Wider Hull-Shoulder Cannons)
    cannon_pts = []
    for sx in (1.0, -1.0):
        # Forward heavy cheek cannon pod
        append_beveled_box(bm_trim, (sx * 1.78, -5.05, 0.16), (0.58, 1.42, 0.52), bevel=0.06)
        tip_fwd = add_laser_cannon(
            bm_mech,
            (sx * 1.78, -5.45, 0.16),
            length=2.58,
            radius=0.105,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((float(tip_fwd.x), float(tip_fwd.y), float(tip_fwd.z)))

        # Wider hull-shoulder heavy cannon sponson (clear of folding lower wings!)
        append_beveled_box(bm_trim, (sx * 2.82, -1.78, 0.88), (0.78, 1.85, 0.62), bevel=0.07)
        append_beveled_box(bm_red, (sx * 2.94, -1.78, 1.22), (0.52, 1.38, 0.14), bevel=0.025)
        tip_sh = add_laser_cannon(
            bm_mech,
            (sx * 2.94, -2.25, 0.88),
            length=3.05,
            radius=0.115,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((float(tip_sh.x), float(tip_sh.y), float(tip_sh.z)))

    # 6. Rear Defensive Blaster Turret Mount (rear_turret_pt)
    append_beveled_box(bm_trim, (0.0, 6.72, 1.92), (0.94, 0.96, 0.64), bevel=0.07)
    append_sphere(bm_mech, (0.0, 7.12, 1.94), 0.34, 0.32, 0.28, segs=28, rings=14)
    for sx_b in (-0.13, 0.13):
        append_cylinder(bm_mech, (sx_b, 7.15, 1.94), (sx_b, 8.15, 1.94), 0.055, 0.042, segs=24, bevel=0.01)
    rear_turret_pt = (0.0, 8.18, 1.94)

    # 7. Twin Oversized Recessed Rear Blue Ion Turbines (add_turbine_nozzle)
    append_beveled_box(bm_trim, (0.0, 6.45, 0.16), (4.55, 1.48, 2.38), bevel=0.14)
    engine_pts = []
    for sx in (1.0, -1.0):
        eng_c = (sx * 1.32, 6.76, 0.16)
        add_annular_ring(bm_hull, (sx * 1.32, 6.62, 0.16), 0.96, 1.18, 0.72, axis="Y", segs=32, bevel=0.05)
        add_turbine_nozzle(bm_mech, bm_glow, eng_c, radius=0.94, length=1.38, dir_vec=(0.0, 1.0, 0.0), vane_count=14)
        engine_pts.append((eng_c[0], eng_c[1] + 0.68, eng_c[2]))

    # 8. Two Folding Swept Lower Wings (WingLeft & WingRight)
    anhedral = math.radians(24.0)
    ca = math.cos(anhedral)
    sa = math.sin(anhedral)
    for wname, sx in (("WingLeft", 1.0), ("WingRight", -1.0)):
        piv_loc = (sx * 2.55, 1.05, 0.25)
        wpiv = make_empty(wname, parent=root, location=piv_loc)
        bm_wh = bmesh.new()
        bm_wr = bmesh.new()
        bm_wt = bmesh.new()
        bm_wm = bmesh.new()

        # Root cylindrical hinge collar anchored at (0, 0, 0)
        append_cylinder(bm_wm, (0.0, -1.05, 0.0), (0.0, 1.05, 0.0), 0.44, 0.42, segs=28, bevel=0.04)
        append_beveled_box(bm_wt, (sx * 0.45, 0.0, -0.18), (0.98, 2.85, 0.54), bevel=0.06)

        # Sculpted swept beveled airfoil wing loft (extends +/-7.55m local -> +/-10.10m world!)
        up_n = Vector((sx * sa, 0.0, ca))
        w_stations = [
            # (span, y_lead, y_trail, half_t)
            (0.18,  -1.85,   2.18,    0.34),
            (1.90,  -1.32,   2.26,    0.29),
            (4.10,  -0.54,   2.34,    0.23),
            (6.25,   0.30,   2.40,    0.17),
            (8.20,   1.12,   2.46,    0.12),
        ]
        w_rings = []
        for sp, yl, yt, ht in w_stations:
            px = sx * sp * ca
            pz = -sp * sa
            w_rings.append(add_airfoil_section_ring((px, yl, pz), (px, yt, pz), up_n, ht, camber=0.02))
        add_loft(bm_wh, w_rings, cap_start=True, cap_end=True)

        # Republic crimson-maroon wing bands & armored flap overlays
        for sp_m, y_m, w_len, c_len in [
            (2.45, 0.48, 1.38, 2.75),
            (6.35, 1.42, 1.65, 1.72),
        ]:
            px = sx * sp_m * ca
            pz = -sp_m * sa
            append_beveled_box(
                bm_wr,
                (px, y_m, pz),
                (w_len, c_len, 0.52),
                bevel=0.04,
                rot_euler=(0.0, sx * anhedral, 0.0),
            )
        # Upper & lower recessed radiator louver bays on wing mid-span
        for sz_s in (1.0, -1.0):
            base_l = Vector((sx * 4.20 * ca, 0.96, -4.20 * sa)) + up_n * (sz_s * 0.22)
            add_cooling_louvers(
                bm_wm,
                base_l,
                count=6,
                step_vec=(sx * 0.34 * ca, 0.08, -0.34 * sa),
                slat_size=(0.20, 1.12, 0.09),
                rot_euler=(0.0, sx * anhedral, 0.0),
                bevel=0.012,
            )
        # Leading-edge armor guard & wingtip sensor housing
        p_le0 = Vector((sx * 0.65 * ca, -1.68, -0.65 * sa))
        p_le1 = Vector((sx * 8.15 * ca, 1.12, -8.15 * sa))
        append_cylinder(bm_wt, p_le0, p_le1, 0.16, 0.095, segs=24, bevel=0.02)
        tip_p = Vector((sx * 8.26 * ca, 1.78, -8.26 * sa))
        append_beveled_box(bm_wt, tip_p, (0.32, 1.68, 0.34), bevel=0.04, rot_euler=(0.0, sx * anhedral, 0.0))

        _finalize_part(f"{wname}_Hull", bm_wh, mats["hull"], wpiv, uv_scale=0.14, smooth_deg=38.0)
        _finalize_part(f"{wname}_Maroon", bm_wr, mats["accent"], wpiv, uv_scale=0.16, smooth_deg=35.0)
        _finalize_part(f"{wname}_Trim", bm_wt, mats["trim"], wpiv, uv_scale=0.18, smooth_deg=35.0)
        _finalize_part(f"{wname}_Mech", bm_wm, mats["mech"], wpiv, uv_scale=0.22, smooth_deg=35.0)

    # Finalize fixed shuttle hull meshes
    _finalize_part("NuShuttle_Hull", bm_hull, mats["hull"], root, uv_scale=0.14, smooth_deg=36.0)
    _finalize_part("NuShuttle_Maroon", bm_red, mats["accent"], root, uv_scale=0.16, smooth_deg=34.0)
    _finalize_part("NuShuttle_Trim", bm_trim, mats["trim"], root, uv_scale=0.18, smooth_deg=35.0)
    _finalize_part("NuShuttle_Mech", bm_mech, mats["mech"], root, uv_scale=0.22, smooth_deg=35.0)
    _finalize_part("NuShuttle_CanopyGlass", bm_glass, mats["glass"], root, uv_scale=0.20, smooth_deg=60.0)
    _finalize_part("NuShuttle_EngineGlow", bm_glow, mats["glow"], root, uv_scale=0.30, smooth_deg=50.0)
    _finalize_part("NuShuttle_CockpitMFD", bm_mfd, mats["mfd"], root, uv_scale=0.30, smooth_deg=35.0)
    _finalize_part("NuShuttle_SensorGlow", bm_nav, mats["nav"], root, uv_scale=0.40, smooth_deg=50.0)

    # 9. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mats["hull"],
        mats["mech"],
        nose_pt=(0.0, -4.40, -1.16),
        left_pt=(1.76, 3.55, -1.18),
        right_pt=(-1.76, 3.55, -1.18),
        ground_z=-3.55,
        pad_scale=1.80,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "nu_shuttle.glb")
    out_meta = os.path.join(meta_dir, "nu_shuttle.json")
    return export_starfighter_glb(out_glb, engine_pts, cannon_pts, rear_turret_pt=rear_turret_pt, meta_out_json=out_meta)


# ===========================================================================
# SHIP 5: Ahsoka / Clone Wars T-6 1974 Jedi Shuttle (t6_shuttle -> assets/og/t6_shuttle.glb)
# ===========================================================================

def _t6_crescent_geom(side, s):
    """
    Evaluate outer leading edge (x_l, y_l), inner trailing edge (x_t, y_t), and
    airfoil half-thickness (ht) for one symmetrical 90-deg wing half of the
    iconic 180-deg semi-circular T-6 Jedi Shuttle crescent wing.
    s in [0.0, 1.0]: 0.0 = circular gyro collar mount, 1.0 = outer crescent wingtip.
    """
    phi_0 = math.asin(1.92 / 11.00)
    phi = phi_0 + s * (math.pi * 0.5 - phi_0)
    x_l = side * (11.00 * math.sin(phi))
    y_l = 3.45 - 5.65 * math.cos(phi)

    # Inner concave trailing arc wrapping cleanly around the aft hyperdrive bay
    x_t = side * (1.92 + 8.83 * math.sin(s * math.pi * 0.5))
    y_t = 1.66 + 2.88 * (1.0 - math.cos(s * math.pi * 0.5))

    # Symmetrical airfoil half-thickness tapering smoothly toward tips
    ht = 0.54 * (1.0 - 0.58 * (s ** 1.25))
    return (x_l, y_l), (x_t, y_t), ht


def _add_t6_curved_overlay_band(bm, side, s0, s1, c0, c1, lift=0.045, steps=12):
    """
    Loft a smooth curved beveled Jedi armor stripe panel hugging BOTH upper (+Z)
    and lower (-Z) cambered airfoil faces of the T-6 crescent wing.
    """
    for sz in (1.0, -1.0):
        rings = []
        for k in range(steps + 1):
            s = s0 + (s1 - s0) * (k / float(steps))
            pl, pt, ht = _t6_crescent_geom(side, s)
            vl = Vector((pl[0], pl[1], 0.0))
            vt = Vector((pt[0], pt[1], 0.0))
            ch = vt - vl

            # Airfoil thickness envelope matches add_airfoil_section_ring profile
            def _z_at(c):
                env = math.sin(max(0.06, min(0.94, c)) * math.pi) ** 0.58
                return sz * (ht * (0.28 + 0.72 * env))

            p0 = vl + ch * c0
            p1 = vl + ch * c1
            pm = vl + ch * (0.5 * (c0 + c1))
            z0 = _z_at(c0)
            z1 = _z_at(c1)
            zm = _z_at(0.5 * (c0 + c1))
            z_in0 = sz * (abs(z0) - 0.025)
            z_in1 = sz * (abs(z1) - 0.025)
            z_out0 = sz * (abs(z0) + lift * 0.75)
            z_outm = sz * (abs(zm) + lift)
            z_out1 = sz * (abs(z1) + lift * 0.75)
            ring = [
                (p0.x, p0.y, z_in0),
                (p0.x, p0.y, z_out0),
                (pm.x, pm.y, z_outm),
                (p1.x, p1.y, z_out1),
                (p1.x, p1.y, z_in1),
            ]
            if sz < 0.0:
                ring.reverse()
            rings.append(ring)
        add_loft(bm, rings, cap_start=True, cap_end=True)


def _build_t6_cockpit_pod(bm_hull, bm_red, bm_trim, bm_mech, bm_glass, bm_mfd):
    """
    Build the fixed central cylindrical/ovoid Jedi fuselage pod of the T-6 1974
    Shuttle protruding forward from the hollow gyro center, with wrap-around
    multi-pane EXT_CanopyGlass bridge windows and visible dual-seat interior.
    """
    # 1. Central Cylindrical Structural Tube (passes cleanly inside WingCrescent's r_in=1.68m collar!)
    core_stations = [
        # (y_pos, cx, cz, rx, rz, super_exp, flat_bot)
        (-2.85, 0.0, 0.00, 1.48, 1.38, 0.96, 0.00),
        (-1.80, 0.0, 0.00, 1.50, 1.48, 0.98, 0.00),
        ( 0.00, 0.0, 0.00, 1.50, 1.48, 0.98, 0.00),
        ( 1.85, 0.0, 0.00, 1.50, 1.48, 0.98, 0.00),
        ( 2.85, 0.0, 0.04, 1.62, 1.34, 0.88, 0.14),
        ( 4.15, 0.0, 0.06, 1.72, 1.18, 0.80, 0.20),
        ( 5.05, 0.0, 0.06, 1.62, 1.04, 0.78, 0.22),
    ]
    core_rings = [ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in core_stations]
    add_loft(bm_hull, core_rings, cap_start=True, cap_end=True)

    # Fore & aft circular armored bearing stop collars flanking the rotating WingCrescent hub
    add_annular_ring(bm_trim, (0.0, -2.42, 0.0), 1.44, 1.72, 0.34, axis="Y", segs=36, bevel=0.04)
    add_annular_ring(bm_red, (0.0, -2.68, 0.0), 1.42, 1.62, 0.22, axis="Y", segs=36, bevel=0.03)
    add_annular_ring(bm_trim, (0.0, 2.02, 0.0), 1.44, 1.74, 0.36, axis="Y", segs=36, bevel=0.04)
    add_annular_ring(bm_red, (0.0, 2.34, 0.0), 1.48, 1.72, 0.24, axis="Y", segs=36, bevel=0.03)

    # 2. Forward Protruding Ovoid Jedi Cockpit Bridge Pod (y = -6.85 to -2.75)
    #    Lower ovoid armored chin hull (solid & watertight below the panoramic glass window band!)
    nose_bot_stations = [
        (-6.85, 0.0, -0.18, 0.28, 0.22, 0.90, 0.08),
        (-6.50, 0.0, -0.22, 0.82, 0.44, 0.88, 0.14),
        (-5.70, 0.0, -0.32, 1.38, 0.62, 0.86, 0.18),
        (-4.50, 0.0, -0.36, 1.56, 0.72, 0.88, 0.18),
        (-3.40, 0.0, -0.34, 1.54, 0.78, 0.90, 0.14),
        (-2.75, 0.0, -0.26, 1.48, 0.86, 0.92, 0.10),
    ]
    nb_rings = [ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in nose_bot_stations]
    add_loft(bm_hull, nb_rings, cap_start=True, cap_end=True)

    # Upper ovoid armored bridge roof dome above the panoramic glass band (z = +0.58 .. +1.36)
    roof_stations = [
        (-6.05, 0.0, 0.68, 0.42, 0.12, 0.92, 0.30),
        (-5.50, 0.0, 0.82, 0.96, 0.24, 0.88, 0.34),
        (-4.60, 0.0, 0.96, 1.32, 0.34, 0.88, 0.36),
        (-3.55, 0.0, 1.04, 1.44, 0.38, 0.90, 0.34),
        (-2.75, 0.0, 1.04, 1.44, 0.38, 0.92, 0.30),
    ]
    rf_rings = [ellipse_ring(y, cx, cz, rx, rz, segs=32, super_exp=se, flat_bottom=fb) for (y, cx, cz, rx, rz, se, fb) in roof_stations]
    add_loft(bm_hull, rf_rings, cap_start=True, cap_end=True)

    # Aft bridge side bulkheads sealing the rear of the cockpit canopy into the central tube
    for sx in (-1.0, 1.0):
        append_beveled_box(bm_hull, (sx * 1.32, -3.15, 0.36), (0.36, 1.08, 1.02), bevel=0.06)
        append_beveled_box(bm_red, (sx * 1.48, -4.50, -0.24), (0.22, 2.35, 0.34), bevel=0.04, rot_euler=(0.0, 0.0, -sx * 0.12))
    # Crimson Jedi nose stripes & dorsal cockpit roof trim
    append_beveled_box(bm_red, (0.0, -4.45, 1.32), (0.72, 2.35, 0.12), bevel=0.03, rot_euler=(0.14, 0.0, 0.0))
    append_beveled_box(bm_red, (0.0, -6.28, -0.06), (1.35, 0.92, 0.26), bevel=0.05, rot_euler=(0.24, 0.0, 0.0))

    # 3. Visible Jedi Bridge Interior (dual chairs, consoles, glowing cyan holographic dash)
    append_beveled_box(bm_mech, (0.0, -4.45, 0.04), (2.25, 2.55, 0.16), bevel=0.03)
    for sx in (-0.56, 0.56):
        append_beveled_box(bm_mech, (sx, -4.18, 0.42), (0.48, 0.22, 0.64), bevel=0.04, rot_euler=(-0.18, 0.0, 0.0))
        append_beveled_box(bm_trim, (sx, -4.10, 0.72), (0.34, 0.14, 0.20), bevel=0.03)
    # Curved wrap-around flight control console + glowing holographic MFD panels
    append_beveled_box(bm_mech, (0.0, -5.25, 0.26), (1.88, 0.54, 0.36), bevel=0.04, rot_euler=(0.28, 0.0, 0.0))
    append_beveled_box(bm_mfd, (-0.52, -5.12, 0.40), (0.62, 0.08, 0.16), bevel=0.015, rot_euler=(0.28, 0.0, 0.0))
    append_beveled_box(bm_mfd, (0.52, -5.12, 0.40), (0.62, 0.08, 0.16), bevel=0.015, rot_euler=(0.28, 0.0, 0.0))
    append_beveled_box(bm_mfd, (0.0, -5.22, 0.40), (0.28, 0.08, 0.14), bevel=0.015, rot_euler=(0.28, 0.0, 0.0))

    # 4. Sweeping Multi-Pane Wrap-Around EXT_CanopyGlass Bridge Windows + Mullions
    #    Spans -82 deg to +82 deg horizontally around the forward ovoid nose!
    g_segs = 17
    bot_pts = []
    top_pts = []
    for k in range(g_segs):
        ang = math.radians(-82.0 + (164.0 * k) / (g_segs - 1))
        sa = math.sin(ang)
        ca = math.cos(ang)
        bot_pts.append((1.44 * sa, -3.55 - 2.68 * ca, 0.14 + 0.04 * (1.0 - ca)))
        top_pts.append((1.30 * sa, -3.55 - 2.34 * ca, 0.86 - 0.12 * ca))
    vb = [bm_glass.verts.new(Vector(p)) for p in bot_pts]
    vt = [bm_glass.verts.new(Vector(p)) for p in top_pts]
    for i in range(g_segs - 1):
        try:
            bm_glass.faces.new((vb[i], vb[i + 1], vt[i + 1], vt[i]))
        except ValueError:
            pass
    # Wrap-around armored upper & lower window sill rails + 5 vertical bridge mullions
    for i in range(g_segs - 1):
        append_cylinder(bm_trim, bot_pts[i], bot_pts[i + 1], 0.055, 0.055, segs=24)
        append_cylinder(bm_trim, top_pts[i], top_pts[i + 1], 0.055, 0.055, segs=24)
    for m_idx in (0, 3, 6, 8, 10, 13, 16):
        append_cylinder(bm_trim, bot_pts[m_idx], top_pts[m_idx], 0.050, 0.046, segs=24)


def build_t6_shuttle(repo_root, meta_dir):
    clear_scene()
    root = make_empty("T6ShuttleRoot")
    mats = _make_republic_materials(
        "T6Shuttle",
        seed_base=547,
        accent_rgb=(0.56, 0.11, 0.12),
        accent_name="JediCrimson",
        hull_rgb=(0.78, 0.77, 0.73),
        glow_rgb=(0.24, 0.80, 1.0),
    )

    bm_hull = bmesh.new()
    bm_red = bmesh.new()
    bm_trim = bmesh.new()
    bm_mech = bmesh.new()
    bm_glass = bmesh.new()
    bm_glow = bmesh.new()
    bm_mfd = bmesh.new()
    bm_nav = bmesh.new()

    # 1. Central Fixed Cylindrical/Ovoid Jedi Cockpit Fuselage Pod + Aft Hyperdrive Housing
    _build_t6_cockpit_pod(bm_hull, bm_red, bm_trim, bm_mech, bm_glass, bm_mfd)

    # Aft hyperdrive engineering deck detail, dorsal/ventral radiator fins & armored cowlings
    append_beveled_box(bm_trim, (0.0, 3.85, 0.06), (3.42, 2.48, 1.98), bevel=0.18)
    append_beveled_box(bm_hull, (0.0, 3.75, 1.02), (2.48, 2.38, 0.34), bevel=0.07)
    append_beveled_box(bm_red, (0.0, 3.75, 1.18), (1.36, 1.92, 0.12), bevel=0.03)
    append_beveled_box(bm_hull, (0.0, 3.75, -0.92), (2.48, 2.38, 0.34), bevel=0.07)
    for sx in (-1.0, 1.0):
        add_cooling_louvers(
            bm_mech,
            (sx * 1.72, 3.80, 0.06),
            count=6,
            step_vec=(0.0, 0.34, 0.0),
            slat_size=(0.14, 0.14, 1.12),
            bevel=0.015,
        )
        # Side aft stabilizer strakes flanking the hyperdrive block
        append_beveled_box(bm_red, (sx * 1.88, 4.35, 0.06), (0.34, 1.56, 0.24), bevel=0.035)

    # Twin Recessed Rectangular/Oval Hooded Blue Rear Ion Drives (add_turbine_nozzle)
    engine_pts = []
    for sx in (1.0, -1.0):
        eng_c = (sx * 0.90, 5.18, 0.04)
        # Hooded rectangular/oval Slayn & Korpil exhaust baffle shroud
        append_beveled_box(bm_hull, (sx * 0.90, 5.02, 0.04), (1.58, 0.88, 1.48), bevel=0.12)
        add_annular_ring(bm_trim, (sx * 0.90, 5.16, 0.04), 0.62, 0.78, 0.56, axis="Y", segs=32, bevel=0.04)
        add_turbine_nozzle(bm_mech, bm_glow, eng_c, radius=0.60, length=1.12, dir_vec=(0.0, 1.0, 0.0), vane_count=12)
        engine_pts.append((eng_c[0], eng_c[1] + 0.54, eng_c[2]))

    # 2. Twin Chin/Pod Forward Laser Cannons (add_laser_cannon)
    cannon_pts = []
    for sx in (1.0, -1.0):
        append_beveled_box(bm_trim, (sx * 1.08, -3.72, -0.94), (0.48, 1.38, 0.44), bevel=0.055)
        append_beveled_box(bm_red, (sx * 1.08, -3.72, -1.16), (0.36, 1.06, 0.10), bevel=0.02)
        tip = add_laser_cannon(
            bm_mech,
            (sx * 1.08, -4.05, -0.94),
            length=2.48,
            radius=0.088,
            dir_vec=(0.0, -1.0, 0.0),
        )
        cannon_pts.append((float(tip.x), float(tip.y), float(tip.z)))

    # 3. Dorsal/Rear Defensive Turret (rear_turret_pt & dorsal_turret_pt)
    add_annular_ring(bm_trim, (0.0, 3.45, 1.24), 0.36, 0.56, 0.24, axis="Z", segs=28, bevel=0.03)
    append_sphere(bm_hull, (0.0, 3.45, 1.38), 0.44, 0.46, 0.32, segs=28, rings=14)
    append_beveled_box(bm_red, (0.0, 3.45, 1.62), (0.36, 0.52, 0.10), bevel=0.02)
    for sx_b in (-0.14, 0.14):
        append_cylinder(bm_mech, (sx_b, 3.62, 1.44), (sx_b, 4.72, 1.56), 0.052, 0.040, segs=24, bevel=0.01)
    rear_turret_pt = (0.0, 4.75, 1.56)
    dorsal_turret_pt = (0.0, 3.45, 1.72)

    # 4. ICONIC SWEEPING SEMI-CIRCULAR CRESCENT WING (WingCrescent at (0, 0, 0))
    #    Rotates 90 deg smoothly around longitudinal flight axis (Blender Y / Godot Z)!
    wc_piv = make_empty("WingCrescent", parent=root, location=(0.0, 0.0, 0.0))
    bm_wh = bmesh.new()
    bm_wr = bmesh.new()
    bm_wt = bmesh.new()
    bm_wm = bmesh.new()
    bm_wn = bmesh.new()

    # Central hollow circular gyro-bearing hub collar (r_in=1.64m clears fuselage r=1.50m!)
    add_annular_ring(bm_wh, (0.0, -0.22, 0.0), 1.64, 2.18, 3.92, axis="Y", segs=36, bevel=0.09)
    add_annular_ring(bm_wr, (0.0, -1.65, 0.0), 1.68, 2.24, 0.52, axis="Y", segs=36, bevel=0.04)
    add_annular_ring(bm_wr, (0.0, 1.22, 0.0), 1.68, 2.24, 0.52, axis="Y", segs=36, bevel=0.04)
    add_annular_ring(bm_wm, (0.0, -0.22, 0.0), 1.58, 1.70, 4.02, axis="Y", segs=36, bevel=0.02)
    # Radial gyro-hub mechanical lock clamps around collar
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        px = math.cos(ang) * 2.12
        pz = math.sin(ang) * 2.12
        append_beveled_box(
            bm_wt,
            (px, -0.22, pz),
            (0.24, 3.40, 0.28),
            bevel=0.03,
            rot_euler=(0.0, -ang, 0.0),
        )

    # Full 180-Degree Sweeping Semi-Circular Crescent Airfoil (Port +X & Starboard -X halves)
    for side in (1.0, -1.0):
        n_st = 22
        c_rings = []
        for k in range(n_st + 1):
            s = k / float(n_st)
            pl, pt, ht = _t6_crescent_geom(side, s)
            ring = add_airfoil_section_ring(
                (pl[0], pl[1], 0.0),
                (pt[0], pt[1], 0.0),
                up_vec=(0.0, 0.0, 1.0),
                half_thick=ht,
            )
            if side < 0.0:
                ring.reverse()
            c_rings.append(ring)
        add_loft(bm_wh, c_rings, cap_start=True, cap_end=True)

        # Curved Jedi Crimson-Red Crescent Armor Livery Bands (hug BOTH +Z & -Z airfoil curvature!)
        # Outer sweeping leading-edge crimson arc
        _add_t6_curved_overlay_band(bm_wr, side, s0=0.04, s1=0.92, c0=0.06, c1=0.22, lift=0.045, steps=14)
        # Broad inner-mid Jedi crimson crescent panel
        _add_t6_curved_overlay_band(bm_wr, side, s0=0.14, s1=0.46, c0=0.40, c1=0.72, lift=0.042, steps=8)
        # Outer-mid Jedi crimson crescent accent panel
        _add_t6_curved_overlay_band(bm_wr, side, s0=0.60, s1=0.86, c0=0.38, c1=0.68, lift=0.038, steps=7)
        # Dark slate trailing-edge control trim strip
        _add_t6_curved_overlay_band(bm_wt, side, s0=0.08, s1=0.90, c0=0.78, c1=0.93, lift=0.032, steps=12)

        # Recessed Engine Cooling Vent / Radiator Louver Bays on BOTH +Z and -Z faces
        for s_bay in (0.28, 0.54, 0.76):
            pl, pt, ht = _t6_crescent_geom(side, s_bay)
            pl_n, _, _ = _t6_crescent_geom(side, min(1.0, s_bay + 0.04))
            tang = Vector((pl_n[0] - pl[0], pl_n[1] - pl[1], 0.0))
            yaw = math.atan2(tang.y, tang.x)
            mx = 0.55 * pl[0] + 0.45 * pt[0]
            my = 0.55 * pl[1] + 0.45 * pt[1]
            for sz in (1.0, -1.0):
                z_surf = sz * (ht * 0.94)
                append_beveled_box(
                    bm_wt,
                    (mx, my, z_surf),
                    (1.26, 0.88, 0.08),
                    bevel=0.02,
                    rot_euler=(0.0, 0.0, yaw),
                )
                add_cooling_louvers(
                    bm_wm,
                    (mx, my, z_surf + sz * 0.035),
                    count=5,
                    step_vec=(math.cos(yaw) * 0.21, math.sin(yaw) * 0.21, 0.0),
                    slat_size=(0.08, 0.72, 0.055),
                    rot_euler=(0.0, 0.0, yaw),
                    bevel=0.01,
                )

        # Beveled Outer Wingtip Sensor & Maneuvering Thruster Pods
        pl_tip, pt_tip, ht_tip = _t6_crescent_geom(side, 1.0)
        tip_x = 0.5 * (pl_tip[0] + pt_tip[0]) + side * 0.14
        tip_y = 0.5 * (pl_tip[1] + pt_tip[1])
        append_beveled_box(bm_wt, (tip_x, tip_y, 0.0), (0.62, 1.82, 0.58), bevel=0.07)
        append_beveled_box(bm_wr, (tip_x + side * 0.18, tip_y + 0.12, 0.0), (0.32, 1.38, 0.36), bevel=0.04)
        # Forward tip sensor antenna & nav strobe emitter
        append_cylinder(bm_wm, (tip_x, tip_y - 0.85, 0.0), (tip_x, tip_y - 1.55, 0.0), 0.11, 0.055, segs=24, bevel=0.015)
        append_sphere(bm_wn, (tip_x, tip_y - 1.58, 0.0), 0.065, 0.065, 0.065, segs=24, rings=12)
        # Aft tip micro maneuvering thruster nozzle
        append_cylinder(bm_wm, (tip_x, tip_y + 0.82, 0.0), (tip_x, tip_y + 1.18, 0.0), 0.15, 0.12, segs=24, bevel=0.02)

    _finalize_part("WingCrescent_Hull", bm_wh, mats["hull"], wc_piv, uv_scale=0.12, smooth_deg=48.0)
    _finalize_part("WingCrescent_Crimson", bm_wr, mats["accent"], wc_piv, uv_scale=0.14, smooth_deg=44.0)
    _finalize_part("WingCrescent_Trim", bm_wt, mats["trim"], wc_piv, uv_scale=0.18, smooth_deg=36.0)
    _finalize_part("WingCrescent_Mech", bm_wm, mats["mech"], wc_piv, uv_scale=0.22, smooth_deg=36.0)
    _finalize_part("WingCrescent_Nav", bm_wn, mats["nav"], wc_piv, uv_scale=0.40, smooth_deg=50.0)

    # Finalize fixed central fuselage meshes
    _finalize_part("T6_Hull", bm_hull, mats["hull"], root, uv_scale=0.14, smooth_deg=44.0)
    _finalize_part("T6_Crimson", bm_red, mats["accent"], root, uv_scale=0.16, smooth_deg=36.0)
    _finalize_part("T6_Trim", bm_trim, mats["trim"], root, uv_scale=0.18, smooth_deg=36.0)
    _finalize_part("T6_Mech", bm_mech, mats["mech"], root, uv_scale=0.22, smooth_deg=36.0)
    _finalize_part("T6_CanopyGlass", bm_glass, mats["glass"], root, uv_scale=0.22, smooth_deg=65.0)
    _finalize_part("T6_EngineGlow", bm_glow, mats["glow"], root, uv_scale=0.30, smooth_deg=50.0)
    _finalize_part("T6_CockpitMFD", bm_mfd, mats["mfd"], root, uv_scale=0.30, smooth_deg=35.0)
    _finalize_part("T6_SensorGlow", bm_nav, mats["nav"], root, uv_scale=0.40, smooth_deg=50.0)

    # 5. Articulated 2-Phase LandingGear
    build_articulated_landing_gear(
        root,
        mats["hull"],
        mats["mech"],
        nose_pt=(0.0, -4.35, -1.04),
        left_pt=(1.32, 2.75, -1.04),
        right_pt=(-1.32, 2.75, -1.04),
        ground_z=-3.05,
        pad_scale=1.62,
    )

    out_glb = os.path.join(repo_root, "assets", "og", "t6_shuttle.glb")
    out_meta = os.path.join(meta_dir, "t6_shuttle.json")
    return export_starfighter_glb(
        out_glb,
        engine_pts,
        cannon_pts,
        rear_turret_pt=rear_turret_pt,
        dorsal_turret_pt=dorsal_turret_pt,
        meta_out_json=out_meta,
    )


# ===========================================================================
# CLI Entry Point (Blender --python rebuild_wave1_republic_shuttles.py -- ...)
# ===========================================================================

SHIP_BUILDERS = {
    "vwing": build_vwing,
    "v19": build_v19,
    "eta2_yoda": build_eta2_yoda,
    "nu_shuttle": build_nu_shuttle,
    "t6_shuttle": build_t6_shuttle,
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(
        description="Build and export Wave 1 AAA Republic starfighters and Jedi shuttles."
    )
    parser.add_argument(
        "--repo-root",
        default=r"C:\Users\roese\Documents\godot-squadrons",
        help="Path to the godot-squadrons repository root.",
    )
    parser.add_argument(
        "--meta-dir",
        default="tools/_rebuild_meta",
        help="Output directory for normalized ship metadata JSON files (relative to repo-root if not absolute).",
    )
    parser.add_argument(
        "--ships",
        nargs="*",
        default=list(SHIP_BUILDERS.keys()),
        help="Optional subset of ship keys to build.",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    repo_root = os.path.abspath(args.repo_root)
    if os.path.isabs(args.meta_dir):
        meta_dir = args.meta_dir
    else:
        meta_dir = os.path.join(repo_root, args.meta_dir)
    os.makedirs(meta_dir, exist_ok=True)

    selected = []
    for item in args.ships:
        for tok in item.split(","):
            tok = tok.strip()
            if tok:
                selected.append(tok)

    summary = {}
    for key in selected:
        if key not in SHIP_BUILDERS:
            raise ValueError(f"Unknown ship key: {key}. Valid: {list(SHIP_BUILDERS.keys())}")
        print(f"=== Building AAA Wave 1 Ship: {key} ===")
        meta = SHIP_BUILDERS[key](repo_root, meta_dir)
        summary[key] = meta

    print("=== Wave 1 Republic & Jedi Shuttles Complete ===")
    for key, meta in summary.items():
        print(
            f"  {key:12s} | tris={meta['triangles']:6d} | max_d={meta['raw_max_d']:6.2f}m"
            f" | glb={meta['glb_bytes'] // 1024:4d}KB | eng={len(meta['engines3d'])}"
            f" | can={len(meta['cannons'])}"
        )


if __name__ == "__main__":
    main()
