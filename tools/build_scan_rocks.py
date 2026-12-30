#!/usr/bin/env python3
"""Download Poly Haven CC0 rock photogrammetry scans and build 3-LOD geometry-only GLBs in Blender.

Usage:
    blender --background --factory-startup --python-exit-code 1 --python tools/build_scan_rocks.py -- \
        [--assets namaqualand_boulder_02,namaqualand_boulder_03,...] [--force]

Outputs in assets/env/rocks/:
    scan_<name>.glb  containing LOD0 (~2400 tris), LOD1 (~700 tris), LOD2 (~180 tris)
                     origin at foot (Y=0 in Godot), max dimension normalized to 1.0 m,
                     materials stripped so planet rock shader applies cleanly,
                     vertex colors (Col) encoded for BF2_SCATTER_SHADER:
                         R = contact height fade, G = geometric crevice AO, B = top dust mask, A = 0.0

Saves incremental manifest in OMEGA_OUT/scan_rocks_manifest.json and skips already-built GLBs
unless --force is passed. Renders studio preview to OMEGA_OUT/scan_rocks_preview.png.
Strictly 7-bit ASCII.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
ROCKS_DIR = ROOT / "assets" / "env" / "rocks"
SCRATCH = Path(os.environ.get("OMEGA_SCRATCH", os.environ.get("TEMP", "/tmp"))) / "rock_cache"
OUT_DIR = Path(os.environ.get("OMEGA_OUT", str(SCRATCH / "out")))
USER_AGENT = "texture-fetch/1.0"

DEFAULT_ASSETS = [
    "namaqualand_boulder_02",
    "namaqualand_boulder_03",
    "namaqualand_boulder_04",
    "namaqualand_boulder_05",
    "namaqualand_boulder_06",
    "boulder_01",
    "rock_face_01",
    "rock_face_02",
    "rock_moss_set_01",
]

LOD_TARGETS = [("LOD0", 2400), ("LOD1", 700), ("LOD2", 180)]


def fail(msg):
    print("ERROR [build_scan_rocks]: " + msg, file=sys.stderr, flush=True)
    raise SystemExit(1)


def http_json(url, retries=3):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            last_err = exc
            print("  WARN HTTP attempt %d/%d failed for %s: %s" % (attempt, retries, url, exc), flush=True)
            if attempt < retries:
                time.sleep(2.5 * attempt)
    fail("Failed to fetch JSON %s after %d tries: %s" % (url, retries, last_err))


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_cached(url, dest, expected_md5="", retries=3):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0 and (not expected_md5 or md5_file(dest) == expected_md5):
        return dest
    last_err = None
    for attempt in range(1, retries + 1):
        tmp = dest.with_suffix(dest.suffix + ".part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, 1 << 20)
            if tmp.stat().st_size == 0:
                raise RuntimeError("empty response body")
            if expected_md5 and md5_file(tmp) != expected_md5:
                raise RuntimeError("MD5 mismatch for " + dest.name)
            os.replace(str(tmp), str(dest))
            return dest
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            last_err = exc
            print("  WARN download attempt %d/%d failed for %s: %s" % (attempt, retries, dest.name, exc), flush=True)
            if attempt < retries:
                time.sleep(3.0 * attempt)
    fail("Download failed after %d tries for %s: %s" % (retries, dest.name, last_err))


def fetch_rock_gltf(name):
    meta = http_json("https://api.polyhaven.com/files/" + name)
    cache = SCRATCH / name
    gltf_block = meta.get("gltf", {})
    pick = None
    for res in ("1k", "2k", "4k"):
        if res in gltf_block and "gltf" in gltf_block[res]:
            pick = gltf_block[res]["gltf"]
            break
    if not pick:
        fail("No glTF entry in Poly Haven metadata for model '%s' (keys: %s)" % (name, sorted(meta.keys())))

    gltf_path = download_cached(pick["url"], cache / (name + ".gltf"), pick.get("md5", ""))
    for rel, info in (pick.get("include") or {}).items():
        if str(rel).lower().endswith(".bin"):
            download_cached(info["url"], cache / rel, info.get("md5", ""))

    doc = json.loads(gltf_path.read_text(encoding="utf-8"))
    for key in ("images", "textures", "samplers", "materials"):
        doc.pop(key, None)
    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            prim.pop("material", None)
    geom_path = cache / (name + "_geom.gltf")
    geom_path.write_text(json.dumps(doc), encoding="utf-8")
    return geom_path


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mesh_tri_count(obj):
    me = obj.data
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def prepare_base_mesh(name, geom_gltf):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(geom_gltf))

    meshes = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.polygons) > 0]
    if not meshes:
        fail("No mesh objects imported from %s" % geom_gltf.name)

    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    def bbox_vol(o):
        xs = [v.co.x for v in o.data.vertices]
        ys = [v.co.y for v in o.data.vertices]
        zs = [v.co.z for v in o.data.vertices]
        return (max(xs) - min(xs)) * (max(ys) - min(ys)) * (max(zs) - min(zs))

    if len(meshes) > 1 and "set" in name:
        meshes.sort(key=bbox_vol, reverse=True)
        keep = meshes[0]
        for extra in meshes[1:]:
            bpy.data.objects.remove(extra, do_unlink=True)
        obj = keep
    elif len(meshes) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
    else:
        obj = meshes[0]

    for o in list(bpy.data.objects):
        if o != obj:
            bpy.data.objects.remove(o, do_unlink=True)

    obj.data.materials.clear()
    obj.name = name + "_src"

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if len(bm.verts) < 12 or len(bm.faces) < 12:
        bm.free()
        fail("Degenerate mesh for '%s': %d verts, %d faces" % (name, len(bm.verts), len(bm.faces)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    min_z = min(zs)
    span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1e-5)
    inv_s = 1.0 / span

    for v in bm.verts:
        v.co.x = (v.co.x - cx) * inv_s
        v.co.y = (v.co.y - cy) * inv_s
        v.co.z = (v.co.z - min_z) * inv_s

    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()

    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def bake_vertex_colors(obj):
    """Encode BF2_SCATTER_SHADER vertex colors: R=contact_h, G=crevice_ao, B=top_dust, A=0."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()

    zs = [v.co.z for v in bm.verts]
    h = max(max(zs) - min(zs), 1e-4)

    vert_cols = {}
    for v in bm.verts:
        z01 = v.co.z / h
        contact_r = max(0.0, min(1.0, (z01 - 0.14) / 0.44))
        if v.link_edges:
            avg_off = Vector((0.0, 0.0, 0.0))
            for e in v.link_edges:
                avg_off += (e.other_vert(v).co - v.co)
            avg_off /= float(len(v.link_edges))
            edge_len = avg_off.length
            concavity = (avg_off.dot(v.normal) / max(edge_len, 1e-5)) if edge_len > 1e-6 else 0.0
            crev_g = max(0.22, min(1.0, 0.72 - concavity * 0.65))
        else:
            crev_g = 0.75
        top_b = max(0.0, min(1.0, (v.normal.z - 0.30) / 0.55))
        vert_cols[v.index] = (contact_r, crev_g, top_b, 0.0)

    bm.free()

    for attr in list(me.color_attributes):
        me.color_attributes.remove(attr)
    col_attr = me.color_attributes.new(name="Col", type="BYTE_COLOR", domain="CORNER")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            col_attr.data[li].color = vert_cols[vi]
    me.color_attributes.active_color = col_attr


def make_lod_copy(src_obj, lod_name, target_tris):
    dup = src_obj.copy()
    dup.data = src_obj.data.copy()
    dup.name = lod_name
    dup.data.name = lod_name + "_Mesh"
    bpy.context.collection.objects.link(dup)

    cur_tris = mesh_tri_count(dup)
    if cur_tris > target_tris:
        mod = dup.modifiers.new(name="Decimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.005, min(1.0, float(target_tris) / float(cur_tris)))
        mod.use_collapse_triangulate = True
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.object.modifier_apply(modifier=mod.name)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(dup.data)
    bm.free()
    for p in dup.data.polygons:
        p.use_smooth = True
    bake_vertex_colors(dup)
    return dup


def build_one(name, force=False):
    ROCKS_DIR.mkdir(parents=True, exist_ok=True)
    out_glb = ROCKS_DIR / ("scan_%s.glb" % name)
    if out_glb.is_file() and out_glb.stat().st_size > 2048 and not force:
        kb = out_glb.stat().st_size / 1024.0
        print("  SKIP (cached) %s (%.1f KB)" % (out_glb.name, kb), flush=True)
        return out_glb, {"name": name, "glb": out_glb.name, "kb": round(kb, 1), "cached": True}

    print("Building scan rock:", name, flush=True)
    geom_gltf = fetch_rock_gltf(name)
    src = prepare_base_mesh(name, geom_gltf)
    src_tris = mesh_tri_count(src)

    lods = []
    counts = []
    for lod_name, target in LOD_TARGETS:
        o = make_lod_copy(src, lod_name, target)
        tc = mesh_tri_count(o)
        if tc < 20:
            fail("LOD %s of '%s' collapsed to %d tris" % (lod_name, name, tc))
        lods.append(o)
        counts.append(tc)

    bpy.data.objects.remove(src, do_unlink=True)

    bpy.ops.object.select_all(action="DESELECT")
    for o in lods:
        o.select_set(True)
    bpy.context.view_layer.objects.active = lods[0]

    tmp_glb = out_glb.with_suffix(".tmp.glb")
    bpy.ops.export_scene.gltf(
        filepath=str(tmp_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="NONE",
        export_attributes=True,
    )
    if not tmp_glb.is_file() or tmp_glb.stat().st_size < 1024:
        fail("GLB export failed or produced empty file for '%s'" % name)
    os.replace(str(tmp_glb), str(out_glb))

    kb = out_glb.stat().st_size / 1024.0
    print("  OK %s (%.1f KB) src=%d -> LOD0=%d LOD1=%d LOD2=%d" % (
        out_glb.name, kb, src_tris, counts[0], counts[1], counts[2]), flush=True)
    return out_glb, {
        "name": name,
        "source": "https://polyhaven.com/a/" + name,
        "license": "CC0",
        "glb": out_glb.name,
        "kb": round(kb, 1),
        "src_tris": src_tris,
        "lods": counts,
    }


def render_preview(glb_paths):
    if not glb_paths:
        return
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"

    mat = bpy.data.materials.new("PreviewRock")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.48, 0.36, 0.26, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85

    cols = min(3, len(glb_paths))
    rows = (len(glb_paths) + cols - 1) // cols
    spacing_x, spacing_y = 1.65, 1.55

    for idx, glb in enumerate(glb_paths):
        r, c = divmod(idx, cols)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        added = [o for o in bpy.data.objects if o not in before]
        lod0 = next((o for o in added if o.type == "MESH" and "LOD0" in o.name), None)
        for o in added:
            if o != lod0:
                bpy.data.objects.remove(o, do_unlink=True)
        if lod0:
            lod0.location = ((c - 0.5 * (cols - 1)) * spacing_x, (0.5 * (rows - 1) - r) * spacing_y, 0.0)
            lod0.data.materials.clear()
            lod0.data.materials.append(mat)

    bpy.ops.mesh.primitive_plane_add(size=16.0, location=(0.0, 0.0, 0.0))
    gmat = bpy.data.materials.new("Ground")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.28, 0.25, 0.22, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    bpy.context.active_object.data.materials.append(gmat)

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.14, 0.18, 0.24, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    bpy.ops.object.light_add(type="SUN", location=(5.0, -5.0, 6.0))
    sun = bpy.context.active_object
    sun.data.energy = 3.2
    sun.data.angle = math.radians(2.0)
    sun.rotation_euler = (math.radians(52.0), math.radians(15.0), math.radians(38.0))

    bpy.ops.object.camera_add(location=(0.0, -4.8, 3.8))
    cam = bpy.context.active_object
    direction = Vector((0.0, 0.0, 0.25)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 42.0
    scene.camera = cam

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_png = OUT_DIR / "scan_rocks_preview.png"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    print("Rendered rock preview:", out_png.name, flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets", default=",".join(DEFAULT_ASSETS), help="Comma-separated Poly Haven rock IDs")
    p.add_argument("--no-preview", action="store_true")
    p.add_argument("--force", action="store_true", help="Rebuild GLBs even if already present")
    args = p.parse_args(argv)

    names = [x.strip() for x in args.assets.split(",") if x.strip()]
    built = []
    manifest = []
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in names:
        glb, info = build_one(name, force=args.force)
        built.append(glb)
        manifest.append(info)
        tmp_m = OUT_DIR / "scan_rocks_manifest.json.part"
        tmp_m.write_text(json.dumps(manifest, indent=2) + "\n", encoding="ascii")
        os.replace(str(tmp_m), str(OUT_DIR / "scan_rocks_manifest.json"))

    if not args.no_preview:
        render_preview(built)


if __name__ == "__main__":
    main()
