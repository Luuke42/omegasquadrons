#!/usr/bin/env python3
"""
Upgrade ST-70 Razor Crest (assets/og/razor_crest.glb):
1. Brighten packed hull Base Color texture to gleaming Mandalorian brushed silver-titanium
   (eliminates dark navy-blue mirror tint while keeping extreme shiny metallic clearcoat!).
2. Replace hidden retracted LandingGear mesh with true ShipCatalog 2-phase articulated
   LandingGear (GearStrutFront/Left/Right + GearDoorFront/Left/Right + GearWellFront/Left/Right)
   extending cleanly below the ventral cargo hull (Z = -4.65 vs belly Z = -3.49).
Strictly 7-bit ASCII.
"""

import os
import sys
import tempfile

import bpy
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import starfighter_aaa_lib as lib


def upgrade_razor_crest():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    glb_path = os.path.join(repo_root, "assets", "og", "razor_crest.glb")

    lib.clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    # 1. Brighten dark navy metallic albedo texture once to gleaming Mandalorian silver-titanium
    already_brightened = any("beskarsilver" in img.name.lower() for img in bpy.data.images)
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        mlow = mat.name.lower()
        if "glass" in mlow:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf is not None:
                bsdf.inputs["Base Color"].default_value = (0.04, 0.08, 0.13, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.04
                bsdf.inputs["Alpha"].default_value = 0.42
            continue
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is None:
            continue
        # Lift base color image luminance & desaturate cold navy bias into bright brushed silver-titanium
        bc_in = bsdf.inputs.get("Base Color")
        if (not already_brightened) and bc_in and bc_in.is_linked:
            src_node = bc_in.links[0].from_node
            if src_node.type == "TEX_IMAGE" and src_node.image is not None:
                img = src_node.image
                w, h = img.size[0], img.size[1]
                if w > 0 and h > 0:
                    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
                    rgb = px[:, :, :3]
                    # Preserve ochre/yellow Razor Crest stripes while lifting dark gunmetal-navy plates to bright Beskar silver
                    mx = np.max(rgb, axis=-1)
                    mn = np.min(rgb, axis=-1)
                    sat = (mx - mn) / np.maximum(mx, 1e-4)
                    # Neutral metal plates (low sat) get lifted strongly into bright gleaming silver (0.68..0.88)
                    is_metal_plate = np.clip(1.0 - (sat - 0.14) / 0.20, 0.0, 1.0)
                    luma = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
                    silver = np.clip(0.54 + np.power(np.clip(luma, 0.0, 1.0), 0.55) * 0.44, 0.48, 0.94)
                    silver_rgb = np.stack([silver * 0.97, silver * 0.99, silver * 1.02], axis=-1)
                    lifted_paint = np.clip(rgb * 1.45 + 0.06, 0.0, 0.96)
                    out_rgb = lifted_paint * (1.0 - is_metal_plate[..., None]) + silver_rgb * is_metal_plate[..., None]
                    out_u8 = np.clip(np.flipud(out_rgb) * 255.0, 0, 255).astype(np.uint8)
                    tmp_p = os.path.join(tempfile.gettempdir(), "os_rc_beskar_alb.jpg")
                    Image.fromarray(out_u8, mode="RGB").save(tmp_p, format="JPEG", quality=93, subsampling=0)
                    new_img = bpy.data.images.load(tmp_p, check_existing=False)
                    new_img.name = "RazorCrest_BeskarSilver_Alb"
                    new_img.colorspace_settings.name = "sRGB"
                    new_img.pack()
                    src_node.image = new_img
                    try:
                        os.remove(tmp_p)
                    except OSError:
                        pass
        # Keep extreme gleaming metallic finish
        r_in = bsdf.inputs.get("Roughness")
        if r_in and not r_in.is_linked:
            r_in.default_value = 0.16
        m_in = bsdf.inputs.get("Metallic")
        if m_in and not m_in.is_linked:
            m_in.default_value = 0.92

    # 2. Remove ALL previous procedural landing gear objects (idempotent re-runs) and measure real hull bounds
    old_gear = [
        o for o in list(bpy.data.objects)
        if o.name.lower() in ("landinggear", "landing_gear", "gear")
        or o.name.startswith("GearStrut")
        or o.name.startswith("GearDoor")
        or o.name.startswith("GearWell")
        or o.name.startswith("LandingGear")
    ]
    for og in old_gear:
        bpy.data.objects.remove(og, do_unlink=True)

    xs, ys, zs = [], [], []
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            mw = obj.matrix_world
            for v in obj.data.vertices:
                w = mw @ v.co
                xs.append(w.x)
                ys.append(w.y)
                zs.append(w.z)
    cx = 0.5 * (min(xs) + max(xs))
    belly_z = min(zs)
    span_x = max(xs) - min(xs)
    len_y = max(ys) - min(ys)
    print(f"RAZOR_CREST_BOUNDS: X=[{min(xs):.2f},{max(xs):.2f}] Y=[{min(ys):.2f},{max(ys):.2f}] Z=[{min(zs):.2f},{max(zs):.2f}]")

    # 3. Build proportionate, hull-seated articulated 2-phase Mandalorian landing gear tucked into real belly bays
    mat_hull = lib.make_pbr_hull_material(
        "RC_GearHull",
        base_rgb=(0.68, 0.70, 0.74),
        metallic=0.78,
        roughness=0.26,
        weather=0.35,
        size=1024,
        seed=81,
    )
    mat_mech = lib.make_pbr_hull_material(
        "RC_GearMech",
        base_rgb=(0.30, 0.32, 0.36),
        metallic=0.84,
        roughness=0.30,
        weather=0.40,
        style="gunmetal",
        size=1024,
        seed=89,
    )
    pad_sc = max(0.50, len_y * 0.030)
    gear_ground_z = belly_z - max(0.85, len_y * 0.050)
    # Seat nose strut directly inside forward gear door bay & twin main struts inside flat mid-aft keel
    nose_pt = (cx, min(ys) + len_y * 0.16, belly_z + 0.58)
    left_pt = (cx + 1.02, -0.35, belly_z + 0.44)
    right_pt = (cx - 1.02, -0.35, belly_z + 0.44)
    lib.build_articulated_landing_gear(None, mat_hull, mat_mech, nose_pt, left_pt, right_pt, gear_ground_z, pad_scale=pad_sc)

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    print(f"UPGRADED_RAZOR_CREST_OK: {glb_path} size={os.path.getsize(glb_path)//1024}KB")


if __name__ == "__main__":
    upgrade_razor_crest()
