#!/usr/bin/env python3
"""
Build AAA Film-Reference Natural Alpine Foliage & Volcanic Basalt Crag Assets
for Omega Squadrons Starkiller Base (Ilum) Overhaul (v2 Film-Ref Polish).

Exports two single-mesh, MultiMesh-ready packed 1K PBR GLB assets (Y-up glTF 2.0):
  1. assets/env/snow_pine.glb
     - 3-tree asymmetric tall slender Ilum alpine spruce cluster (~4,500-7,500 tris)
     - 24-segment gnarled trunks grounded at Z=0.0 + deadwood lower stubs
     - 10-13 cascading irregular tiers of shaggy drooping snow-heavy conifer boughs
       with lateral branching sub-fronds, rich dark boreal spruce needles underneath,
       and plush overhanging fluffy white snow drapes on top (ZERO bare poles, ZERO cones!)
     - Packed 1K PBR textures (bark + snow-laden spruce needles)
  2. assets/env/sk_alpine_crag_aaa.glb
     - Single unified jagged fractured Ilum volcanic basalt crag massif (~4,000-6,500 tris)
     - Monolithic interlocking stratified dark volcanic basalt pinnacles with sharp
       tectonic ledges, diagonal snow-packed crevices, and stark black-and-white contrast
     - Base skirt extending cleanly below Z=0.0 (to Z=-3.2m) for steep slope embedment
     - Packed 1K object-space-baked seamless PBR textures (~90% UV atlas coverage!)

Also re-imports both exported GLBs and renders 3-panel hero + opposite + closeup
verification showcase sheets in Blender 5.3 EEVEE.

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import struct
import time

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
ENV_DIR = os.path.join(REPO_ROOT, "assets", "env")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TMP_TEX_DIR = os.path.join(SCRATCH_DIR, "_agent09_tex_tmp")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Fast Vectorized 2D & 3D Procedural Noise Engine (NumPy)
# ===========================================================================

def _make_perm(seed=7919):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM3 = _make_perm(9073)


def _hash3(ix, iy, iz):
    h = PERM3[(PERM3[(PERM3[ix & 255] + (iy & 255)) & 255] + (iz & 255)) & 255]
    return h.astype(np.float32) * (1.0 / 255.0)


def noise3(x, y, z):
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    iz = np.floor(z).astype(np.int32)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    c000 = _hash3(ix, iy, iz)
    c100 = _hash3(ix + 1, iy, iz)
    c010 = _hash3(ix, iy + 1, iz)
    c110 = _hash3(ix + 1, iy + 1, iz)
    c001 = _hash3(ix, iy, iz + 1)
    c101 = _hash3(ix + 1, iy, iz + 1)
    c011 = _hash3(ix, iy + 1, iz + 1)
    c111 = _hash3(ix + 1, iy + 1, iz + 1)

    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def fbm3(x, y, z, octaves=5, lacunarity=2.07, gain=0.50):
    tot = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        tot += amp * noise3(
            x * freq + i * 19.31,
            y * freq - i * 13.73,
            z * freq + i * 27.19,
        )
        norm += amp
        freq *= lacunarity
        amp *= gain
    return tot / max(1e-6, norm)


def ridged3(x, y, z, octaves=5, lacunarity=2.12, gain=0.49):
    tot = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    w = np.ones_like(x, dtype=np.float32)
    for i in range(octaves):
        n = noise3(
            x * freq + i * 14.9,
            y * freq + i * 31.3,
            z * freq - i * 9.7,
        )
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        r = r * r * w
        w = np.clip(r * 1.85, 0.22, 1.0)
        tot += r * amp
        norm += amp
        freq *= lacunarity
        amp *= gain
    return tot / max(1e-6, norm)


def _hash2(ix, iy, seed=0):
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + int(seed) * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n.astype(np.float32) / 4294967295.0


def _tileable_noise(size, period, seed=0):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period
    iy = np.floor(gy).astype(np.int64) % period
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.50):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 31)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged_tileable(size, base_period=6, octaves=4, seed=41, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 37)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _height_to_normal(height_map, strength=3.4):
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), -1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), 1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0)
        )
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), -1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), 1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1)
        )
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=90):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


# Scalar 3D helpers for fast per-vertex displacement during geometry sculpt
def _sc_noise3(x, y, z):
    ix = int(math.floor(x))
    iy = int(math.floor(y))
    iz = int(math.floor(z))
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    def h(a, b, c):
        return float(PERM3[(PERM3[(PERM3[a & 255] + (b & 255)) & 255] + (c & 255)) & 255]) * (1.0 / 255.0)

    c000 = h(ix, iy, iz)
    c100 = h(ix + 1, iy, iz)
    c010 = h(ix, iy + 1, iz)
    c110 = h(ix + 1, iy + 1, iz)
    c001 = h(ix, iy, iz + 1)
    c101 = h(ix + 1, iy, iz + 1)
    c011 = h(ix, iy + 1, iz + 1)
    c111 = h(ix + 1, iy + 1, iz + 1)

    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def _sc_ridged3(x, y, z, octaves=4):
    tot = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    w = 1.0
    for i in range(octaves):
        n = _sc_noise3(x * freq + i * 14.9, y * freq + i * 31.3, z * freq - i * 9.7)
        r = 1.0 - abs(n * 2.0 - 1.0)
        r = r * r * w
        w = max(0.22, min(1.0, r * 1.85))
        tot += r * amp
        norm += amp
        freq *= 2.12
        amp *= 0.49
    return tot / max(1e-6, norm)


def _sc_fbm3(x, y, z, octaves=4):
    tot = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        tot += amp * _sc_noise3(x * freq + i * 19.3, y * freq - i * 13.7, z * freq + i * 27.1)
        norm += amp
        freq *= 2.06
        amp *= 0.5
    return tot / max(1e-6, norm)


def _fracture_cleavage(x, y, z, seed_ph=0.0):
    """Intersecting oblique tectonic cleavage planes for sharp angular volcanic basalt facets."""
    planes = (
        (0.84, 0.36, 0.40, 0.3 + seed_ph),
        (-0.56, 0.78, 0.27, 1.4 - seed_ph * 0.7),
        (0.24, -0.66, 0.71, 2.7 + seed_ph * 0.5),
        (-0.74, -0.34, 0.58, 4.1 + seed_ph * 1.1),
        (0.42, 0.52, -0.74, 5.5 - seed_ph * 0.4),
    )
    acc = 0.0
    sharp_min = 1.0
    for px, py, pz, ph in planes:
        d = x * px + y * py + z * pz + ph
        tri = abs((d % 2.0) - 1.0)
        acc += tri
        if tri < sharp_min:
            sharp_min = tri
    return 0.62 * (acc / float(len(planes))) + 0.38 * sharp_min


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM Material & Export Utilities
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(name, alb_path, nrm_path=None, orm_path=None, nrm_strength=1.15, roughness=0.80):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=False)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=False)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        tex_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.node_tree = _get_gltf_occlusion_group()
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])
    else:
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = roughness

    if nrm_path:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(nrm_path, check_existing=False)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def ground_bmesh_to_z0(bm):
    if not bm.verts:
        return 0.0
    min_z = min(v.co.z for v in bm.verts)
    if abs(min_z) > 1e-5:
        for v in bm.verts:
            v.co.z -= min_z
    return min_z


def finalize_mesh_obj(name, bm, mats, split_angle_deg=0.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(obj, out_glb):
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )

    with open(out_glb, "rb") as f:
        _magic, _ver, _length = struct.unpack("<4sII", f.read(12))
        jlen, _jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    nodes = gltf.get("nodes", [])
    images = gltf.get("images", [])
    materials = gltf.get("materials", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            pmin = pa.get("min", [0, 0, 0])
            pmax = pa.get("max", [0, 0, 0])
            for k in range(3):
                gmin[k] = min(gmin[k], pmin[k])
                gmax[k] = max(gmax[k], pmax[k])

    size_kb = os.path.getsize(out_glb) / 1024.0
    stats = {
        "name": os.path.basename(out_glb),
        "path": out_glb,
        "node_names": [n.get("name", "") for n in nodes],
        "mesh_names": [m.get("name", "") for m in meshes],
        "material_names": [m.get("name", "") for m in materials],
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        "EXPORTED %s | tris=%d | meshes=%d %s | mats=%d %s | imgs=%d | %.1f KB | "
        "glTF_Y_up min=%s max=%s size=%s"
        % (
            stats["name"],
            stats["tris"],
            stats["meshes"],
            stats["mesh_names"],
            len(materials),
            stats["material_names"],
            stats["images"],
            stats["size_kb"],
            stats["bbox_min"],
            stats["bbox_max"],
            stats["bbox_size"],
        )
    )
    return stats


# ===========================================================================
# 3. ASSET 1: AAA ILUM SNOW-LADEN ALPINE SPRUCE CLUSTER (snow_pine.glb)
# ===========================================================================

def generate_snow_pine_textures(tex_dir):
    """Generate crisp 1024x1024 PBR sets: weathered spruce bark & shaggy snow-laden spruce needles."""
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. 1024x1024 Deeply Fissured Subarctic Spruce Bark
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fb1 = _fbm_tileable(S, 8, 5, seed=7103)
    fb2 = _fbm_tileable(S, 32, 4, seed=7121)
    rg1 = _ridged_tileable(S, 14, 4, seed=7151)

    plate_x = xx * 26.0 + (fb1 - 0.5) * 3.8 + (fb2 - 0.5) * 0.9
    fissure = np.power(np.abs(np.sin(plate_x * math.pi)), 0.52)
    scale_y = np.abs(np.sin((yy * 14.0 + fb1 * 2.4 + np.floor(plate_x) * 0.37) * math.pi))
    scale_step = smoothstep(0.06, 0.24, scale_y)
    h_bark = np.clip(fissure * 0.54 * (0.45 + 0.55 * scale_step) + rg1 * 0.28 + fb2 * 0.18, 0.0, 1.0)

    c_crev = np.array([0.070, 0.056, 0.048], dtype=np.float32)
    c_mid = np.array([0.168, 0.130, 0.106], dtype=np.float32)
    c_cap = np.array([0.275, 0.228, 0.194], dtype=np.float32)
    balb = (
        c_crev[None, None, :] * (1.0 - smoothstep(0.18, 0.62, h_bark)[..., None])
        + c_mid[None, None, :] * smoothstep(0.18, 0.62, h_bark)[..., None] * (1.0 - smoothstep(0.62, 0.92, h_bark)[..., None])
        + c_cap[None, None, :] * smoothstep(0.62, 0.92, h_bark)[..., None]
    )
    bfrost = smoothstep(0.58, 0.84, fb1 * 0.62 + (1.0 - scale_step) * 0.38) * smoothstep(0.32, 0.72, h_bark) * 0.50
    balb = balb * (1.0 - bfrost[..., None]) + np.array([0.82, 0.88, 0.95], dtype=np.float32) * bfrost[..., None]

    bnrm = _height_to_normal(h_bark, strength=4.6)
    borm = np.stack(
        [
            np.clip(0.38 + h_bark * 0.62, 0.30, 1.0),
            np.clip(0.90 - bfrost * 0.22 + (fb2 - 0.5) * 0.08, 0.64, 0.97),
            np.full((S, S), 0.01, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["bark_alb"] = os.path.join(tex_dir, "sk_pine_bark_alb.jpg")
    paths["bark_nrm"] = os.path.join(tex_dir, "sk_pine_bark_nrm.jpg")
    paths["bark_orm"] = os.path.join(tex_dir, "sk_pine_bark_orm.jpg")
    _save_jpg(np.clip(balb * 255.0, 8, 240).astype(np.uint8), paths["bark_alb"], 90)
    _save_jpg(bnrm, paths["bark_nrm"], 90)
    _save_jpg(np.clip(borm * 255.0, 0, 255).astype(np.uint8), paths["bark_orm"], 88)

    # 2. 1024x1024 Shaggy Snow-Laden Spruce Boughs Atlas
    #    V in [0.00 .. 0.44]: Rich dark boreal forest-spruce needle sprays (clearly evergreen, never black ink!)
    #    V in [0.40 .. 0.60]: Wide organic ragged snow-clump-over-needles feathered transition zone!
    #    V in [0.58 .. 1.00]: Fluffy sculpted crystalline alpine snow drift blanket
    SF = 1024
    fy, fx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    v_coord = 1.0 - fy

    fb_lo = _fbm_tileable(SF, 6, 5, seed=7207)
    fb_md = _fbm_tileable(SF, 18, 4, seed=7229)
    fb_hi = _fbm_tileable(SF, 64, 4, seed=7247)
    rg_m = _ridged_tileable(SF, 16, 4, seed=7267)

    # Multi-scale radiating herringbone conifer needle clusters
    needle_accum = np.zeros((SF, SF), dtype=np.float32)
    twig_mask = np.zeros((SF, SF), dtype=np.float32)
    for layer_idx, (n_shoots, freq_n, phase_s, wt) in enumerate(
        [(5.0, 84.0, 0.0, 0.48), (9.0, 128.0, 1.7, 0.34), (14.0, 174.0, 3.3, 0.24)]
    ):
        su = (fx * n_shoots + fy * 1.4 + fb_lo * 0.48 + phase_s) % 1.0 - 0.5
        sv = (fy * (n_shoots * 0.85) + fb_md * 0.38 + phase_s * 0.7) % 1.0
        herring = (sv * freq_n - np.abs(su) * (freq_n * 1.38) + fb_hi * 4.8) * math.pi
        blades = np.power(0.5 + 0.5 * np.sin(herring), 1.55)
        shoot_env = 1.0 - smoothstep(0.16, 0.48, np.abs(su))
        needle_accum += blades * shoot_env * wt
        twig_mask = np.maximum(
            twig_mask,
            (1.0 - smoothstep(0.012, 0.032, np.abs(su))) * (0.48 if layer_idx == 0 else 0.28),
        )

    fine_needles = np.power(
        0.5 + 0.5 * np.sin((fx * 210.0 + np.abs(fy - 0.24) * 155.0 + fb_hi * 5.0) * math.pi),
        1.7,
    )
    needle_h = np.clip(needle_accum * 0.74 + fine_needles * 0.16 + rg_m * 0.16, 0.0, 1.0)

    # Rich legible cold Ilum boreal spruce palette (calibrated for AgX/ACES: unmistakably evergreen, never flat black!)
    c_spruce_deep = np.array([0.052, 0.118, 0.088], dtype=np.float32)
    c_spruce_mid = np.array([0.112, 0.228, 0.162], dtype=np.float32)
    c_spruce_tip = np.array([0.195, 0.340, 0.242], dtype=np.float32)
    c_twig = np.array([0.125, 0.092, 0.072], dtype=np.float32)

    t_mid = smoothstep(0.14, 0.58, needle_h)
    t_hi = smoothstep(0.56, 0.90, needle_h)
    pine_col = (
        c_spruce_deep[None, None, :] * (1.0 - t_mid[..., None])
        + c_spruce_mid[None, None, :] * (t_mid * (1.0 - t_hi))[..., None]
        + c_spruce_tip[None, None, :] * t_hi[..., None]
    )
    pine_col = pine_col * (1.0 - twig_mask[..., None] * 0.48) + c_twig[None, None, :] * (twig_mask[..., None] * 0.48)

    # Frosted rime dusting on outer spruce needle sprays (natural icy alpine sparkle!)
    rime = smoothstep(0.52, 0.84, fb_md * 0.52 + needle_h * 0.48) * smoothstep(0.36, 0.76, fb_lo) * 0.54
    pine_col = pine_col * (1.0 - rime[..., None]) + np.array([0.74, 0.84, 0.91], dtype=np.float32) * rime[..., None]

    # Fluffy sculpted alpine snow pillows with organic wind-drifted micro-relief
    drift_wave = 0.5 + 0.5 * np.sin((fx * 8.0 + fy * 5.0 + fb_lo * 4.2) * math.pi)
    snow_h = np.clip(0.50 + fb_lo * 0.26 + drift_wave * 0.14 + fb_md * 0.08 + (fb_hi - 0.5) * 0.06, 0.0, 1.0)
    c_sn_sh = np.array([0.75, 0.83, 0.93], dtype=np.float32)
    c_sn_hi = np.array([0.96, 0.978, 1.00], dtype=np.float32)
    sn_t = smoothstep(0.30, 0.88, snow_h)
    snow_col = c_sn_sh[None, None, :] * (1.0 - sn_t[..., None]) + c_sn_hi[None, None, :] * sn_t[..., None]
    sparkle = smoothstep(0.76, 0.95, fb_hi)

    # Wide, ragged, heavily feathered snow-over-needle overhang edge (centered around V=0.50, +-0.14 wavy!)
    snow_edge = 0.49 + (fb_lo - 0.5) * 0.22 + (fb_md - 0.5) * 0.10 + (needle_h - 0.5) * 0.09
    snow_mask = smoothstep(snow_edge - 0.045, snow_edge + 0.045, v_coord)
    # Occasional snow flecks caught in needle clusters just below the snowline
    clump_flecks = smoothstep(0.68, 0.86, fb_md * 0.65 + needle_h * 0.35) * smoothstep(0.24, 0.46, v_coord) * 0.65
    snow_mask = np.maximum(snow_mask, clump_flecks)

    falb = pine_col * (1.0 - snow_mask[..., None]) + snow_col * snow_mask[..., None]
    h_bough = needle_h * 0.92 * (1.0 - snow_mask) + snow_h * 0.58 * snow_mask
    fnrm = _height_to_normal(h_bough, strength=4.3)

    ao_bough = np.clip((0.44 + needle_h * 0.52) * (1.0 - snow_mask) + (0.84 + sn_t * 0.16) * snow_mask, 0.36, 1.0)
    rgh_bough = np.clip(
        (0.84 - rime * 0.16 + (fb_hi - 0.5) * 0.08) * (1.0 - snow_mask)
        + (0.72 - sn_t * 0.12 - sparkle * 0.14) * snow_mask,
        0.46,
        0.94,
    )
    form = np.stack([ao_bough, rgh_bough, np.full((SF, SF), 0.01, dtype=np.float32)], axis=-1)

    paths["bough_alb"] = os.path.join(tex_dir, "sk_pine_boughs_alb.jpg")
    paths["bough_nrm"] = os.path.join(tex_dir, "sk_pine_boughs_nrm.jpg")
    paths["bough_orm"] = os.path.join(tex_dir, "sk_pine_boughs_orm.jpg")
    _save_jpg(np.clip(falb * 255.0, 8, 255).astype(np.uint8), paths["bough_alb"], 90)
    _save_jpg(fnrm, paths["bough_nrm"], 90)
    _save_jpg(np.clip(form * 255.0, 0, 255).astype(np.uint8), paths["bough_orm"], 88)

    return paths


def _trunk_center(base_xy, height, lean_xy, phase, fz):
    cx = base_xy[0] + lean_xy[0] * (fz ** 1.38) + math.sin(fz * 4.8 + phase) * 0.12 * (1.0 - 0.55 * fz)
    cy = base_xy[1] + lean_xy[1] * (fz ** 1.38) + math.cos(fz * 4.1 - phase) * 0.10 * (1.0 - 0.55 * fz)
    return cx, cy


def _add_gnarled_spruce_trunk(bm, uv, base_xy, height, r_bot, r_top, lean_xy, phase, rng, mat_idx=0):
    """Build a 24-segment gnarled alpine spruce trunk with root flares and exposed lower deadwood stubs."""
    segs = 24
    z_fracs = [0.0, 0.08, 0.26, 0.60, 0.92]
    rings = []
    for ri, fz in enumerate(z_fracs):
        z = height * fz
        flare = 1.65 if ri == 0 else (1.16 if ri == 1 else 1.0)
        r_base = (r_bot * ((1.0 - fz) ** 0.90) + r_top * fz) * flare
        cx, cy = _trunk_center(base_xy, height, lean_xy, phase, fz)
        ring = []
        for s in range(segs):
            a = (math.tau * s) / float(segs)
            if ri == 0:
                flute = 1.0 + 0.22 * math.sin(a * 5.0 + phase) + 0.09 * math.cos(a * 3.0 - phase * 0.7)
            elif ri == 1:
                flute = 1.0 + 0.10 * math.sin(a * 5.0 + phase + 0.3)
            else:
                flute = 1.0 + 0.045 * math.sin(a * 4.0 + phase + fz * 5.2)
            co = Vector((cx + math.cos(a) * r_base * flute, cy + math.sin(a) * r_base * flute, z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = z_fracs[i] * 3.8
        v1 = z_fracs[i + 1] * 3.8
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * 2.0
            u1 = ((s + 1) / float(segs)) * 2.0
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)

    n_stubs = 4 if height > 19.0 else 3
    for si in range(n_stubs):
        fz_s = float(rng.uniform(0.045, 0.115))
        zs = height * fz_s
        cx, cy = _trunk_center(base_xy, height, lean_xy, phase, fz_s)
        ang = phase + si * (math.tau / float(n_stubs)) + float(rng.uniform(-0.4, 0.4))
        slen = float(rng.uniform(0.75, 1.35)) * (height / 24.0)
        sdroop = slen * float(rng.uniform(0.30, 0.48))
        fwd = Vector((math.cos(ang), math.sin(ang), 0.0))
        right = Vector((-math.sin(ang), math.cos(ang), 0.0))
        up = Vector((0.0, 0.0, 1.0))
        r0_s = 0.090 * (height / 24.0)
        r1_s = 0.030 * (height / 24.0)
        p0 = Vector((cx, cy, zs))
        p1 = p0 + fwd * (slen * 0.55) - up * (sdroop * 0.45) + right * float(rng.uniform(-0.14, 0.14))
        p2 = p0 + fwd * slen - up * sdroop + right * float(rng.uniform(-0.22, 0.22))
        srings = []
        for pt, rad in ((p0, r0_s), (p1, r0_s * 0.58), (p2, r1_s)):
            sring = []
            for k in range(4):
                ka = k * math.pi * 0.5 + 0.4
                sring.append(bm.verts.new(pt + right * (math.cos(ka) * rad) + up * (math.sin(ka) * rad)))
            srings.append(sring)
        for ri in range(2):
            ra, rb = srings[ri], srings[ri + 1]
            for k in range(4):
                kn = (k + 1) % 4
                f = bm.faces.new((ra[k], ra[kn], rb[kn], rb[k]))
                f.material_index = mat_idx
                f.smooth = True
                for lp, uv_c in zip(f.loops, ((0.1, 0.1), (0.5, 0.1), (0.5, 0.8), (0.1, 0.8))):
                    lp[uv].uv = uv_c


def _add_shaggy_snow_bough(
    bm,
    uv,
    origin,
    yaw_rad,
    length,
    width,
    thickness,
    droop,
    curve_bend,
    roll_rad,
    snow_bias,
    mat_idx=1,
    u_offset=0.0,
):
    """
    Build a lush, shaggy, organic volumetric snow-laden conifer bough (30 tris):
      - 6-vert rounded pillow-over-drooping-needle cross-section across 3 stations + curved tip.
      - Fluffy snow crest drapes asymmetrically OVER the upper shoulders (NO uniform dark comic outline!),
        while rich textured dark evergreen spruce needle clusters hang thickly underneath and peek
        unevenly along the ruffled drooping sides and tip!
    """
    up_w = Vector((0.0, 0.0, 1.0))
    fwd0 = Vector((math.cos(yaw_rad), math.sin(yaw_rad), 0.0))
    right0 = Vector((-math.sin(yaw_rad), math.cos(yaw_rad), 0.0))
    cr, sr = math.cos(roll_rad), math.sin(roll_rad)
    right_r = right0 * cr + up_w * sr
    up_r = up_w * cr - right0 * sr

    def spine_pt(fl):
        # Heavy arctic snow-weighted catenary sweep with gentle curved tip flare
        sag = droop * (0.28 * fl + 0.90 * (fl * fl) - 0.18 * (fl * fl * fl))
        lat = curve_bend * length * (fl * fl)
        return origin + fwd0 * (length * fl) + right0 * lat - up_w * sag

    # Asymmetric snow bulge (left/right organic drift variation so boughs never look stamped!)
    asym = 0.14 * math.sin(u_offset * 19.0 + yaw_rad)
    # (fl, width_scale, snow_h, snow_shoulder_w, needle_drop_h, needle_flare_w)
    stations = [
        (0.02, 0.34, 0.72, 0.86, 0.42, 0.92),
        (0.42, 1.08, 1.15, 0.96, 0.82, 1.02),
        (0.76, 0.82, 0.84, 0.90, 0.66, 0.98),
    ]

    rings = []
    for si, (fl, ws, sh, sw_m, nh, nw_m) in enumerate(stations):
        c = spine_pt(fl)
        hw = width * 0.5 * ws
        th_top = thickness * sh * (0.85 + 0.30 * snow_bias)
        th_bot = thickness * nh
        # Slight organic wobble along bough cross-section
        w_l = hw * (1.0 - asym)
        w_r = hw * (1.0 + asym)
        # 6-vert organic draped cross-section:
        # 0: plush snow dome crest
        # 1: snow right billowing shoulder (overhanging softly!)
        # 2: dark spruce right drooping needle fringe
        # 3: dark spruce lush underside belly
        # 4: dark spruce left drooping needle fringe
        # 5: snow left billowing shoulder
        pts = [
            c + right_r * (hw * asym * 0.5) + up_r * th_top,
            c + right_r * (w_r * sw_m) + up_r * (th_top * 0.28),
            c + right_r * (w_r * nw_m) - up_r * (th_bot * 0.54),
            c - up_r * (th_bot * 0.92),
            c - right_r * (w_l * nw_m) - up_r * (th_bot * 0.54),
            c - right_r * (w_l * sw_m) + up_r * (th_top * 0.28),
        ]
        rings.append([bm.verts.new(p) for p in pts])

    tip_co = spine_pt(1.00) - up_r * (thickness * 0.08)
    v_tip = bm.verts.new(tip_co)

    # Organic UV V-mapping across the feathered snow-over-needle atlas:
    #   v0 (crest) = 0.94 (pure snowy dome)
    #   v1, v5 (billowing snow overhang shoulders) = 0.56..0.64 (fluffy snow spilling into ragged frost!)
    #   v2, v4 (drooping spruce needle fringes) = 0.26..0.34 (textured frosted dark green spruce!)
    #   v3 (underside belly) = 0.06 (deep moody boreal spruce shadows!)
    sb = (snow_bias - 0.5) * 0.14
    uv_v = (
        0.95,
        max(0.46, min(0.76, 0.59 + sb)),
        max(0.18, min(0.40, 0.30 + sb * 0.5)),
        0.07,
        max(0.18, min(0.40, 0.28 - sb * 0.4)),
        max(0.46, min(0.76, 0.57 - sb)),
    )

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        u0 = u_offset + 0.06 + 0.40 * i
        u1 = u_offset + 0.06 + 0.40 * (i + 1)
        for j in range(6):
            jn = (j + 1) % 6
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = mat_idx
            f.smooth = True
            va, vb = uv_v[j], uv_v[jn]
            f.loops[0][uv].uv = (u0, va)
            f.loops[1][uv].uv = (u0, vb)
            f.loops[2][uv].uv = (u1, vb)
            f.loops[3][uv].uv = (u1, va)

    r_last = rings[-1]
    tip_v = 0.52 + sb * 0.8
    for j in range(6):
        jn = (j + 1) % 6
        f = bm.faces.new((r_last[j], r_last[jn], v_tip))
        f.material_index = mat_idx
        f.smooth = True
        va, vb = uv_v[j], uv_v[jn]
        f.loops[0][uv].uv = (u_offset + 0.78, va)
        f.loops[1][uv].uv = (u_offset + 0.78, vb)
        f.loops[2][uv].uv = (u_offset + 0.96, tip_v)

    return spine_pt(0.44)


def _add_sub_frond_spray(bm, uv, origin, yaw_rad, length, width, thickness, droop, snow_bias, mat_idx=1, u_offset=0.0):
    """Build a feathered lateral drooping conifer sub-frond branching off a main bough (16 tris)."""
    up = Vector((0.0, 0.0, 1.0))
    fwd = Vector((math.cos(yaw_rad), math.sin(yaw_rad), 0.0))
    right = Vector((-math.sin(yaw_rad), math.cos(yaw_rad), 0.0))

    p0 = origin
    p1 = origin + fwd * (length * 0.52) - up * (droop * 0.46)
    ptip = origin + fwd * length - up * droop

    r0_w, r1_w = width * 0.24, width * 0.52
    r0 = [
        bm.verts.new(p0 + up * (thickness * 0.55)),
        bm.verts.new(p0 + right * r0_w - up * (thickness * 0.15)),
        bm.verts.new(p0 - up * (thickness * 0.52)),
        bm.verts.new(p0 - right * r0_w - up * (thickness * 0.15)),
    ]
    r1 = [
        bm.verts.new(p1 + up * (thickness * 0.78)),
        bm.verts.new(p1 + right * r1_w - up * (thickness * 0.26)),
        bm.verts.new(p1 - up * (thickness * 0.62)),
        bm.verts.new(p1 - right * r1_w - up * (thickness * 0.26)),
    ]
    vt = bm.verts.new(ptip)

    sb = (snow_bias - 0.5) * 0.16
    uv_v = (0.86 + sb * 0.5, 0.36 + sb, 0.10, 0.34 - sb * 0.5)
    for j in range(4):
        jn = (j + 1) % 4
        f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
        f.material_index = mat_idx
        f.smooth = True
        va, vb = uv_v[j], uv_v[jn]
        f.loops[0][uv].uv = (u_offset + 0.10, va)
        f.loops[1][uv].uv = (u_offset + 0.10, vb)
        f.loops[2][uv].uv = (u_offset + 0.62, vb)
        f.loops[3][uv].uv = (u_offset + 0.62, va)

        f2 = bm.faces.new((r1[j], r1[jn], vt))
        f2.material_index = mat_idx
        f2.smooth = True
        f2.loops[0][uv].uv = (u_offset + 0.62, va)
        f2.loops[1][uv].uv = (u_offset + 0.62, vb)
        f2.loops[2][uv].uv = (u_offset + 0.94, 0.42 + sb)


def _add_snow_pine_tree(bm, uv, base_xy, height, max_rad, n_whorls, lean_xy, seed, mat_bark=0, mat_bough=1):
    rng = np.random.default_rng(seed)
    phase = float(rng.uniform(0.0, math.tau))
    sc_h = height / 25.0
    r_bot = 0.42 * sc_h
    r_top = 0.068 * sc_h
    _add_gnarled_spruce_trunk(bm, uv, base_xy, height, r_bot, r_top, lean_xy, phase, rng, mat_idx=mat_bark)

    # Dense continuous cascading boreal spruce whorls from 9% height all the way to 96% crown!
    z_start = height * 0.095
    z_end = height * 0.955
    golden_ang = 2.39996323
    ang_base = float(rng.uniform(0.0, math.tau))

    for wi in range(n_whorls):
        t = wi / float(max(1, n_whorls - 1))
        z_w = z_start + (z_end - z_start) * (t ** 0.96)
        fz = z_w / height
        cx, cy = _trunk_center(base_xy, height, lean_xy, phase, fz)

        # Full lush cascading slender alpine spruce silhouette (ZERO skinny bare pole gaps near top!)
        skirt_swell = 1.0 + 0.14 * math.sin(min(1.0, t * 2.1) * math.pi)
        rad_t = max_rad * ((1.0 - t * 0.92) ** 0.76) * skirt_swell + 0.56 * sc_h

        if t < 0.32:
            n_boughs = 7 if height > 22.0 else 6
        elif t < 0.72:
            n_boughs = 6 if height > 19.0 else 5
        else:
            n_boughs = 5

        whorl_rot = ang_base + wi * golden_ang + float(rng.uniform(-0.16, 0.16))
        whorl_rad_var = float(rng.uniform(0.90, 1.12))

        for bi in range(n_boughs):
            a = whorl_rot + (math.tau * bi) / float(n_boughs) + float(rng.uniform(-0.24, 0.24))
            b_len = rad_t * whorl_rad_var * float(rng.uniform(0.80, 1.20))
            b_wid = max(0.82 * sc_h, b_len * float(rng.uniform(0.76, 1.04)))
            # Keep upper boughs plush & thick enough to cloak the trunk naturally!
            b_thk = max(0.36 * sc_h, (0.86 - 0.34 * t) * sc_h * float(rng.uniform(0.88, 1.14)))
            # Steeper snow-laden downward droop on upper crown so tiers cascade seamlessly like a blizzard-mantled spruce!
            droop_mult = 0.52 + 0.20 * (t ** 1.2)
            b_droop = b_len * droop_mult * float(rng.uniform(0.86, 1.16))
            z_jit = z_w + float(rng.uniform(-0.34, 0.34)) * (1.0 - 0.35 * t)
            max_droop = max(0.30, z_jit - b_thk * 0.80 - 0.42)
            b_droop = min(b_droop, max_droop)

            org = Vector((cx, cy, z_jit))
            u_off = float(rng.uniform(0.0, 0.5))
            sbias = float(rng.uniform(0.45, 0.92))
            mid_pt = _add_shaggy_snow_bough(
                bm,
                uv,
                org,
                a,
                b_len,
                b_wid,
                b_thk,
                b_droop,
                curve_bend=float(rng.uniform(-0.14, 0.14)),
                roll_rad=float(rng.uniform(-0.16, 0.16)),
                snow_bias=sbias,
                mat_idx=mat_bough,
                u_offset=u_off,
            )

            # Compound branching lateral sub-fronds on lower/mid whorls to break silhouette organically!
            if t < 0.58 and (bi % 2 == 0):
                side_sgn = 1.0 if ((wi + bi) % 2 == 0) else -1.0
                sub_a = a + side_sgn * float(rng.uniform(0.48, 0.74))
                sub_len = b_len * float(rng.uniform(0.48, 0.66))
                sub_wid = sub_len * float(rng.uniform(0.68, 0.92))
                sub_thk = b_thk * 0.72
                sub_droop = sub_len * float(rng.uniform(0.48, 0.68))
                sub_droop = min(sub_droop, max(0.22, mid_pt.z - sub_thk * 0.7 - 0.38))
                _add_sub_frond_spray(
                    bm,
                    uv,
                    mid_pt,
                    sub_a,
                    sub_len,
                    sub_wid,
                    sub_thk,
                    sub_droop,
                    snow_bias=float(rng.uniform(0.28, 0.68)),
                    mat_idx=mat_bough,
                    u_offset=u_off + 0.25,
                )

    # Organic shaggy hooded alpine spruce apex (cascading tight snow-draped spire tufts up to exact height!)
    cx_t, cy_t = _trunk_center(base_xy, height, lean_xy, phase, 0.98)
    for k in range(5):
        kf = k / 4.0
        a = ang_base + k * golden_ang + 0.4
        zk = height * (0.935 + 0.048 * kf)
        _add_sub_frond_spray(
            bm,
            uv,
            Vector((cx_t, cy_t, zk)),
            a,
            (1.18 - 0.52 * kf) * sc_h,
            (0.86 - 0.36 * kf) * sc_h,
            (0.42 - 0.12 * kf) * sc_h,
            (0.88 - 0.28 * kf) * sc_h,
            snow_bias=0.82,
            mat_idx=mat_bough,
            u_offset=0.18 * k,
        )
    # Soft rounded fluffy snow cap crowning the very tip at exact height (zero pointy spear!)
    v_top_ring = []
    cap_r = 0.28 * sc_h
    z_cap_base = height - 0.95 * sc_h
    z_cap_mid = height - 0.36 * sc_h
    r_mid = []
    for s in range(6):
        a = s * (math.tau / 6.0) + phase
        jit = 0.88 + 0.22 * math.sin(s * 2.3 + phase)
        v_top_ring.append(bm.verts.new(Vector((cx_t + math.cos(a) * cap_r * jit, cy_t + math.sin(a) * cap_r * jit, z_cap_base))))
        r_mid.append(bm.verts.new(Vector((cx_t + math.cos(a) * cap_r * 0.68 * jit, cy_t + math.sin(a) * cap_r * 0.68 * jit, z_cap_mid))))
    v_apex = bm.verts.new(Vector((cx_t, cy_t, height)))
    for s in range(6):
        sn = (s + 1) % 6
        f = bm.faces.new((v_top_ring[s], v_top_ring[sn], r_mid[sn], r_mid[s]))
        f.material_index = mat_bough
        f.smooth = True
        for lp, uvc in zip(f.loops, ((0.2, 0.56), (0.6, 0.56), (0.6, 0.84), (0.2, 0.84))):
            lp[uv].uv = uvc
        f2 = bm.faces.new((r_mid[s], r_mid[sn], v_apex))
        f2.material_index = mat_bough
        f2.smooth = True
        for lp, uvc in zip(f2.loops, ((0.2, 0.82), (0.6, 0.82), (0.4, 0.96))):
            lp[uv].uv = uvc


def build_snow_pine_glb():
    print("\n--- Building Asset 1: snow_pine.glb (3-tree Ilum Alpine Spruce Cluster v2) ---")
    clear_scene()
    tex_dir = os.path.join(TMP_TEX_DIR, "snow_pine")
    tp = generate_snow_pine_textures(tex_dir)

    mats = [
        make_pbr_mat("Mat_SnowPine_Bark", tp["bark_alb"], tp["bark_nrm"], tp["bark_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_SnowPine_Boughs", tp["bough_alb"], tp["bough_nrm"], tp["bough_orm"], nrm_strength=1.20),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 3 asymmetric tall slender Ilum alpine spruces (13, 11, 10 dense cascading whorls!)
    _add_snow_pine_tree(bm, uv, (0.45, -0.70), 25.8, 3.85, 13, (0.48, -0.30), seed=9101)
    _add_snow_pine_tree(bm, uv, (-2.65, 1.55), 21.4, 3.32, 11, (-0.54, 0.36), seed=9137)
    _add_snow_pine_tree(bm, uv, (2.68, 1.78), 16.6, 2.74, 10, (0.48, 0.40), seed=9173)

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Starkiller_Snow_Pine_Cluster", bm, mats, split_angle_deg=0.0)
    out_glb = os.path.join(ENV_DIR, "snow_pine.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 4. ASSET 2: AAA ILUM VOLCANIC BASALT ALPINE CRAG (sk_alpine_crag_aaa.glb)
# ===========================================================================

def _add_jagged_basalt_massif_spire(
    bm,
    uv_layer,
    uv_rect,
    ox,
    oy,
    z_embed,
    height,
    rx,
    ry,
    yaw,
    lean_x,
    lean_y,
    seed_ph,
    n_rad=28,
    n_rings=20,
    is_snow_ramp=False,
):
    """
    Build a monolithic fractured Ilum volcanic basalt crag spire with:
      - Solid flared embedment skirt extending cleanly to z_embed (< 0.0)
      - Strict non-inverting radial bounds (ZERO pinched/twisted summit artifacts!)
      - Bold oblique stratified tectonic cliff shelves (catches bright alpine snow!)
      - Built-in continuous rectangular UV unwrap inside `uv_rect=(u0, v0, u1, v1)`
        with clean wrap seam column -> ~90% UV atlas coverage & 4x crisp 1K texel density!
    """
    u_min, v_min, u_max, v_max = uv_rect
    cyaw, syaw = math.cos(yaw), math.sin(yaw)

    # Precompute 3D ring coordinates for si in 0..n_rad-1, then duplicate si=0 as si=n_rad for seam-free UV!
    ring_coords = []
    for ri in range(n_rings):
        if ri == 0:
            t_raw = -0.18
            z_nom = z_embed
            rad_env = 1.24
        elif ri == 1:
            t_raw = 0.0
            z_nom = -0.30
            rad_env = 1.12
        else:
            t = (ri - 1) / float(n_rings - 1)  # 0 .. (n_rings-2)/(n_rings-1) < 1.0
            t_raw = t
            if is_snow_ramp:
                z_nom = -0.30 + (height + 0.30) * math.sin(t * math.pi * 0.5)
                rad_env = 1.12 * math.pow(max(0.08, 1.0 - t * 0.90), 0.72)
            else:
                z_nom = -0.30 + (height + 0.30) * (t ** 0.90)
                # Broad solid rocky shoulder tapering cleanly to a strong jagged ridge crest (never inverted!)
                rad_env = 1.12 * math.pow(max(0.06, 1.0 - t * 0.91), 0.62)

        t_pos = max(0.0, t_raw)
        blade_y = 1.0 - (0.38 if is_snow_ramp else 0.58) * (t_pos ** 0.85)
        cx = ox + lean_x * (t_pos ** 1.22) + math.sin(t_pos * 3.1 + seed_ph) * rx * 0.06
        cy = oy + lean_y * (t_pos ** 1.22) + math.cos(t_pos * 2.7 - seed_ph) * ry * 0.05

        row = []
        for si in range(n_rad):
            ang = (math.tau * si) / float(n_rad)
            ca, sa = math.cos(ang), math.sin(ang)

            if is_snow_ramp:
                # Wind-carved angular sastrugi snow-cornice drift ridge (sharp asymmetric wind ridge, NOT egg!)
                ridge_lobe = (
                    0.26 * math.cos(ang * 2.0 + seed_ph)
                    + 0.14 * (1.0 - 2.0 * abs(math.sin(ang * 1.5 - seed_ph * 0.5)))
                    + 0.08 * math.cos(ang * 3.0 + t_pos * 1.2)
                )
                r_mult = rad_env * max(0.45, 1.0 + ridge_lobe * (0.55 + 0.45 * (1.0 - t_pos)))
                lx = ca * rx * r_mult
                ly = sa * ry * r_mult * blade_y
                wx = lx * cyaw - ly * syaw
                wy = lx * syaw + ly * cyaw
                px = cx + wx
                py = cy + wy
                n_s = (_sc_fbm3(px * 0.16 + seed_ph, py * 0.16, z_nom * 0.22, octaves=3) - 0.5) * 0.95
                # Sharpen crest along drift spine
                crest_k = (1.0 - abs(sa)) * 0.65 * (t_pos ** 0.9)
                pz = z_nom + n_s * (0.20 if ri == 0 else 0.65) + crest_k
            else:
                # Sharp columnar volcanic basalt buttress ribs & fracture flutes
                rib = (
                    0.22 * math.cos(ang * 3.0 + seed_ph + t_pos * 1.2)
                    + 0.16 * (1.0 - 2.0 * abs(math.sin(ang * 2.0 - t_pos * 1.6 + seed_ph * 0.7)))
                    + 0.10 * math.cos(ang * 5.0 + t_pos * 2.3 - seed_ph)
                )
                r_mult = rad_env * max(0.50, 1.0 + rib * (0.36 + 0.64 * (1.0 - t_pos * 0.65)))
                lx = ca * rx * r_mult
                ly = sa * ry * r_mult * blade_y
                wx = lx * cyaw - ly * syaw
                wy = lx * syaw + ly * cyaw
                px = cx + wx
                py = cy + wy
                pz = z_nom

                if ri >= 2:
                    # Multi-tooth jagged summit spine modulation along major axis
                    teeth = (
                        0.10 * math.sin(ca * 3.0 + seed_ph)
                        + 0.045 * math.cos(ca * 6.0 - sa * 2.0 + seed_ph * 1.3)
                    ) * height * (t_pos ** 1.3)
                    pz = max(z_embed + 0.4, pz + teeth)

                    # Bold oblique tectonic strata ledges (flat-ish snow-catching terraces + sheer vertical basalt!)
                    strata_c = pz * 0.52 + px * 0.12 - py * 0.09 + seed_ph
                    saw = (strata_c / math.tau) % 1.0
                    # Sharp stair-step shelf wave creates real horizontal/diagonal snow ledges!
                    terrace = math.sin(strata_c) + 0.48 * math.sin(strata_c * 2.0 + 0.50) + 0.30 * (1.0 - 2.0 * saw)
                    strata_push = terrace * 0.68 * (0.35 + 0.65 * (1.0 - t_pos * 0.45))

                    cleav = _fracture_cleavage(px * 0.16 + seed_ph, py * 0.16, pz * 0.19, seed_ph=seed_ph)
                    crag = _sc_ridged3(px * 0.14 + seed_ph, py * 0.14 - seed_ph, pz * 0.16, octaves=4)

                    rad_l = math.hypot(wx, wy)
                    dxn = wx / rad_l if rad_l > 1e-4 else math.cos(seed_ph)
                    dyn = wy / rad_l if rad_l > 1e-4 else math.sin(seed_ph)

                    # CRITICAL: Attenuate inward displacement strictly relative to local radius -> ZERO pinch/inversion!
                    disp_env = math.sin(min(1.0, (0.14 + t_pos * 0.86)) * math.pi * 0.86) * (1.0 - 0.55 * (t_pos ** 2.4))
                    raw_disp = ((crag - 0.46) * 2.05 + (cleav - 0.50) * 1.75 + strata_push) * (0.32 + 0.68 * disp_env)
                    # Clamp inward push to <= 34% of current ring radius so faces NEVER fold inside-out!
                    clamped_disp = max(-0.34 * rad_l, min(0.55 * rad_l + 1.2, raw_disp))
                    px += dxn * clamped_disp
                    py += dyn * clamped_disp
                    pz += (crag - 0.48) * 0.92 * (1.0 - 0.55 * t_pos)
                else:
                    j_sk = (_sc_fbm3(px * 0.22 + seed_ph, py * 0.22, pz * 0.22, octaves=2) - 0.5) * 0.95
                    px += ca * j_sk
                    py += sa * j_sk

            row.append(Vector((px, py, pz)))
        ring_coords.append(row)

    # Create BMesh vertices (sharing si=0..n_rad-1 per ring, no duplicate geometry -- UV seam lives cleanly on loops!)
    ring_verts = [[bm.verts.new(p) for p in row] for row in ring_coords]

    # Clean convex non-intersecting summit crest apex directly above the top ring centroid!
    top_row = ring_coords[-1]
    top_cx = sum(p.x for p in top_row) / float(n_rad)
    top_cy = sum(p.y for p in top_row) / float(n_rad)
    top_zmax = max(p.z for p in top_row)
    apex_lift = (0.32 if is_snow_ramp else 0.78) * min(2.2, height * 0.10)
    v_apex = bm.verts.new(Vector((top_cx, top_cy, top_zmax + apex_lift)))

    faces = []
    # Map rings 0..n_rings-1 to v_min .. v_max*0.92, and apex to v_max
    v_span = v_max - v_min
    u_span = u_max - u_min
    for ri in range(n_rings - 1):
        r0 = ring_verts[ri]
        r1 = ring_verts[ri + 1]
        v0 = v_min + v_span * (0.90 * ri / float(n_rings - 1))
        v1 = v_min + v_span * (0.90 * (ri + 1) / float(n_rings - 1))
        for si in range(n_rad):
            sn = (si + 1) % n_rad
            u0 = u_min + u_span * (si / float(n_rad))
            u1 = u_min + u_span * ((si + 1) / float(n_rad))
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = 0
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    # Summit cap fan (monotonically upward to centroid apex -> ZERO pinches or self-intersections!)
    r_top = ring_verts[-1]
    v_top = v_min + v_span * 0.90
    for si in range(n_rad):
        sn = (si + 1) % n_rad
        u0 = u_min + u_span * (si / float(n_rad))
        u1 = u_min + u_span * ((si + 1) / float(n_rad))
        um = 0.5 * (u0 + u1)
        f = bm.faces.new((r_top[si], r_top[sn], v_apex))
        f.material_index = 0
        f.smooth = True
        f.loops[0][uv_layer].uv = (u0, v_top)
        f.loops[1][uv_layer].uv = (u1, v_top)
        f.loops[2][uv_layer].uv = (um, v_max)
        faces.append(f)

    return faces


def _dilate_rgba_buffers(valid_mask, buffers, passes=10):
    """Fast 8-neighbor UV gutter dilation so mipmaps never bleed black across UV chart margins."""
    mask = valid_mask.copy()
    out_bufs = [b.copy() for b in buffers]
    shifts = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    for _ in range(passes):
        inv = ~mask
        if not np.any(inv):
            break
        w_sum = np.zeros(mask.shape, dtype=np.float32)
        acc = [np.zeros_like(b, dtype=np.float32) for b in out_bufs]
        for dy, dx in shifts:
            wt = 1.0 if (dy == 0 or dx == 0) else 0.707
            sm = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            use = inv & sm
            if not np.any(use):
                continue
            w_sum[use] += wt
            for bi, b in enumerate(out_bufs):
                sb = np.roll(np.roll(b, dy, axis=0), dx, axis=1)
                acc[bi][use] += sb[use] * wt
        filled = inv & (w_sum > 0.0)
        if not np.any(filled):
            break
        for bi, b in enumerate(out_bufs):
            if b.ndim == 3:
                b[filled] = acc[bi][filled] / w_sum[filled, None]
            else:
                b[filled] = acc[bi][filled] / w_sum[filled]
        mask[filled] = True
    return out_bufs


def bake_crag_worldspace_pbr(obj, snow_drift_face_flags, tex_dir, size=1024):
    """
    Rasterize the high-coverage packed UV atlas (~90% texel density!) in NumPy and evaluate
    a stark, film-reference 3D Ilum Volcanic Basalt + Wind-Packed Alpine Snow PBR shader
    directly into 1024x1024 Albedo, Seamless Tangent-Space Normal, and ORM maps.
    """
    t0 = time.time()
    os.makedirs(tex_dir, exist_ok=True)
    me = obj.data
    me.calc_loop_triangles()

    uv_layer = me.uv_layers.active.data
    verts = me.vertices
    n_verts = len(verts)

    v_pos = np.empty((n_verts, 3), dtype=np.float32)
    v_nrm = np.empty((n_verts, 3), dtype=np.float32)
    for vi, v in enumerate(verts):
        v_pos[vi] = (v.co.x, v.co.y, v.co.z)
        v_nrm[vi] = (v.normal.x, v.normal.y, v.normal.z)

    # Geometric crevice / concavity factor from local neighbor average offset along normal
    nbr_sum = np.zeros((n_verts, 3), dtype=np.float32)
    nbr_cnt = np.zeros(n_verts, dtype=np.float32)
    for e in me.edges:
        a, b = e.vertices[0], e.vertices[1]
        nbr_sum[a] += v_pos[b]
        nbr_sum[b] += v_pos[a]
        nbr_cnt[a] += 1.0
        nbr_cnt[b] += 1.0
    nbr_avg = nbr_sum / np.maximum(1.0, nbr_cnt[:, None])
    v_concav = np.sum((nbr_avg - v_pos) * v_nrm, axis=1)
    v_concav = np.clip(v_concav * 1.05 + 0.34, 0.0, 1.0)

    S = size
    valid = np.zeros((S, S), dtype=bool)
    pos_buf = np.zeros((S, S, 3), dtype=np.float32)
    nrm_buf = np.zeros((S, S, 3), dtype=np.float32)
    tan_buf = np.zeros((S, S, 3), dtype=np.float32)
    bitan_buf = np.zeros((S, S, 3), dtype=np.float32)
    concav_buf = np.zeros((S, S), dtype=np.float32)
    drift_buf = np.zeros((S, S), dtype=np.float32)

    for lt in me.loop_triangles:
        p_idx = lt.polygon_index
        is_drift = 1.0 if (p_idx < len(snow_drift_face_flags) and snow_drift_face_flags[p_idx]) else 0.0
        li0, li1, li2 = lt.loops[0], lt.loops[1], lt.loops[2]
        vi0, vi1, vi2 = lt.vertices[0], lt.vertices[1], lt.vertices[2]

        u0, v0 = uv_layer[li0].uv.x, uv_layer[li0].uv.y
        u1, v1 = uv_layer[li1].uv.x, uv_layer[li1].uv.y
        u2, v2 = uv_layer[li2].uv.x, uv_layer[li2].uv.y

        x0, y0 = u0 * S - 0.5, (1.0 - v0) * S - 0.5
        x1, y1 = u1 * S - 0.5, (1.0 - v1) * S - 0.5
        x2, y2 = u2 * S - 0.5, (1.0 - v2) * S - 0.5

        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(S - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(S - 1, int(math.ceil(max(y0, y1, y2))))
        if max_x < min_x or max_y < min_y:
            continue

        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-8:
            continue
        inv_d = 1.0 / denom

        xs = np.arange(min_x, max_x + 1, dtype=np.float32)[None, :]
        ys = np.arange(min_y, max_y + 1, dtype=np.float32)[:, None]

        w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) * inv_d
        w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) * inv_d
        w2 = 1.0 - w0 - w1

        inside = (w0 >= -0.025) & (w1 >= -0.025) & (w2 >= -0.025)
        if not np.any(inside):
            continue

        p0, p1, p2 = v_pos[vi0], v_pos[vi1], v_pos[vi2]
        n0, n1, n2 = v_nrm[vi0], v_nrm[vi1], v_nrm[vi2]

        dp1 = p1 - p0
        dp2 = p2 - p0
        du1, dv1 = u1 - u0, v1 - v0
        du2, dv2 = u2 - u0, v2 - v0
        det = du1 * dv2 - du2 * dv1
        if abs(det) > 1e-10:
            inv_det = 1.0 / det
            t_vec = (dp1 * dv2 - dp2 * dv1) * inv_det
            b_vec = (dp2 * du1 - dp1 * du2) * inv_det
            tl = float(np.linalg.norm(t_vec))
            bl = float(np.linalg.norm(b_vec))
            t_vec = t_vec / tl if tl > 1e-8 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
            b_vec = b_vec / bl if bl > 1e-8 else np.array([0.0, 1.0, 0.0], dtype=np.float32)
        else:
            t_vec = np.array([1.0, 0.0, 0.0], dtype=np.float32)
            b_vec = np.array([0.0, 1.0, 0.0], dtype=np.float32)

        sub_valid = valid[min_y : max_y + 1, min_x : max_x + 1]
        sub_valid |= inside

        iy, ix = np.where(inside)
        gy = iy + min_y
        gx = ix + min_x
        bw0 = w0[iy, ix]
        bw1 = w1[iy, ix]
        bw2 = w2[iy, ix]

        pos_buf[gy, gx] = bw0[:, None] * p0 + bw1[:, None] * p1 + bw2[:, None] * p2
        n_interp = bw0[:, None] * n0 + bw1[:, None] * n1 + bw2[:, None] * n2
        n_interp = n_interp / (np.linalg.norm(n_interp, axis=1, keepdims=True) + 1e-8)
        nrm_buf[gy, gx] = n_interp
        tan_buf[gy, gx] = t_vec
        bitan_buf[gy, gx] = b_vec
        concav_buf[gy, gx] = bw0 * v_concav[vi0] + bw1 * v_concav[vi1] + bw2 * v_concav[vi2]
        drift_buf[gy, gx] = is_drift

    vy, vx = np.where(valid)
    P = pos_buf[vy, vx]
    N = nrm_buf[vy, vx]
    T = tan_buf[vy, vx]
    B = bitan_buf[vy, vx]
    concav = concav_buf[vy, vx]
    is_drift = drift_buf[vy, vx]

    px, py, pz = P[:, 0], P[:, 1], P[:, 2]
    nx, ny, nz = N[:, 0], N[:, 1], N[:, 2]

    def eval_surface_height(ex, ey, ez):
        # 1. Crisp oblique volcanic strata bands (tilted ~18 deg across dark basalt cliff walls!)
        warp = fbm3(ex * 0.24 + 3.1, ey * 0.24 - 1.7, ez * 0.24 + 0.9, octaves=3) - 0.5
        s_coord = ez * 1.55 + ex * 0.34 - ey * 0.24 + warp * 2.2
        strata = 0.5 + 0.5 * np.sin(s_coord * math.pi)
        strata_sharp = smoothstep(0.16, 0.84, strata)

        # 2. Sharp angular basalt cleavage ridges & micro-fractures
        rg_maj = ridged3(ex * 0.36 + 1.2, ey * 0.36 - 2.4, ez * 0.40 + 0.7, octaves=4)
        rg_fine = ridged3(ex * 1.28 - 4.1, ey * 1.28 + 2.8, ez * 1.38 - 1.9, octaves=4)
        micro = fbm3(ex * 3.1, ey * 3.1, ez * 3.1, octaves=3)

        # Deep crisp fracture fissure cracks cutting across strata
        crack_n = ridged3(ex * 0.62 + 7.2, ey * 0.62 - 3.3, ez * 0.68 + 4.1, octaves=3)
        cracks = smoothstep(0.68, 0.91, crack_n)

        h_rock = np.clip(
            0.34 * strata_sharp + 0.30 * rg_maj + 0.24 * rg_fine + 0.12 * micro - 0.46 * cracks,
            0.0,
            1.0,
        )
        # 3. Wind-carved alpine snow sastrugi ripples
        swirl = ex * 0.48 + ey * 0.30 + warp * 1.5
        sastrugi = 0.5 + 0.5 * np.sin(swirl * 4.0 + ez * 0.90)
        h_snow = np.clip(
            0.50 + 0.24 * sastrugi + 0.18 * fbm3(ex * 0.95, ey * 0.95, ez * 0.95, octaves=3) + 0.08 * micro,
            0.0,
            1.0,
        )
        return h_rock, h_snow, strata_sharp, rg_maj, rg_fine, cracks, micro

    h_rock, h_snow, strata_s, rg_maj, rg_fine, cracks, micro = eval_surface_height(px, py, pz)

    # STARK HIGH-CONTRAST TFA ILUM SNOW ACCUMULATION MASK (matching 436f8850 black-and-white crags!)
    # Snow packs generously onto:
    #   (a) upward-facing basalt caps, shoulders & summit slopes (nz > 0.34)
    #   (b) oblique horizontal stratified cliff ledges (crisp white strata snow stripes across black cliffs!)
    #   (c) diagonal blizzard-packed couloirs & fracture crevices
    #   (d) sweeping ground snow apron around the crag base (seamless terrain blend!)
    wind_dot = np.clip(-0.32 * nx - 0.26 * ny + 0.91 * nz, -1.0, 1.0)
    drift_n = fbm3(px * 0.30 + 5.1, py * 0.30 - 2.3, pz * 0.34 + 1.8, octaves=4)
    # Diagonal snow-filled fracture chutes running down cliff faces
    chute_n = ridged3(px * 0.22 + pz * 0.14 + 2.4, py * 0.22 - pz * 0.10, pz * 0.18, octaves=3)
    chute_snow = smoothstep(0.62, 0.86, chute_n) * smoothstep(0.06, 0.34, nz) * 0.52

    strata_shelf = smoothstep(0.56, 0.84, strata_s) * smoothstep(0.08, 0.38, nz) * 0.44
    crevice_snow = smoothstep(0.38, 0.72, concav) * smoothstep(0.04, 0.36, nz) * 0.48
    summit_cap = smoothstep(8.5, 16.5, pz) * smoothstep(0.24, 0.56, nz) * 0.36
    base_apron = (1.0 - smoothstep(-0.4, 3.2, pz)) * smoothstep(0.10, 0.42, nz) * 0.56

    snow_score = (
        wind_dot * 0.62
        + nz * 0.52
        + (drift_n - 0.5) * 0.38
        + strata_shelf
        + crevice_snow
        + chute_snow
        + summit_cap
        + base_apron
        - cracks * 0.20
    )
    # Razor-sharp organic TFA black-and-white snow boundary (NOT muddy grey gradient!)
    snow_mask = smoothstep(0.46, 0.57, snow_score)
    # On sculpted snow-apron ramps, keep snow dominant with occasional wind-scoured rock outcrops poking through
    ramp_snow = smoothstep(0.12, 0.36, nz + (drift_n - 0.5) * 0.35 + 0.30)
    snow_mask = np.where(is_drift > 0.5, np.maximum(snow_mask, ramp_snow), snow_mask)

    # Stark Dark Ilum Volcanic Basalt Palette (deep obsidian-charcoal fractures -> cold wet slate -> frosted ridge edges)
    c_b_crev = np.array([0.024, 0.029, 0.040], dtype=np.float32)
    c_b_dark = np.array([0.062, 0.072, 0.092], dtype=np.float32)
    c_b_mid = np.array([0.132, 0.148, 0.178], dtype=np.float32)
    c_b_edge = np.array([0.238, 0.264, 0.308], dtype=np.float32)

    b_t1 = smoothstep(0.18, 0.56, h_rock)
    b_t2 = smoothstep(0.56, 0.88, rg_maj * 0.52 + rg_fine * 0.48)
    rock_col = (
        c_b_dark[None, :] * (1.0 - b_t1[:, None])
        + c_b_mid[None, :] * (b_t1 * (1.0 - b_t2))[:, None]
        + c_b_edge[None, :] * b_t2[:, None]
    )
    crack_dk = np.clip(cracks * 0.82 + (1.0 - smoothstep(0.10, 0.46, concav)) * 0.14, 0.0, 0.86)
    rock_col = rock_col * (1.0 - crack_dk[:, None]) + c_b_crev[None, :] * crack_dk[:, None]

    # Crisp icy frost-rime crystals clinging along sharp volcanic ridges near snow edges
    rime_rock = smoothstep(0.32, 0.48, snow_score) * smoothstep(0.52, 0.84, rg_fine) * 0.48
    rock_col = rock_col * (1.0 - rime_rock[:, None]) + np.array([0.76, 0.84, 0.94], dtype=np.float32) * rime_rock[:, None]

    # Luminous Wind-Packed Ilum Alpine Snow Palette
    c_s_sh = np.array([0.74, 0.82, 0.93], dtype=np.float32)
    c_s_hi = np.array([0.96, 0.98, 1.00], dtype=np.float32)
    s_t = smoothstep(0.26, 0.86, h_snow * 0.74 + (1.0 - concav * 0.32) * 0.26)
    snow_col = c_s_sh[None, :] * (1.0 - s_t[:, None]) + c_s_hi[None, :] * s_t[:, None]

    alb_pix = rock_col * (1.0 - snow_mask[:, None]) + snow_col * snow_mask[:, None]

    # Seamless 3D Tetrahedron Finite-Difference Gradient -> Tangent-Space Normal Map
    eps = 0.075
    hr0, hs0, *_ = eval_surface_height(px + eps, py + eps, pz + eps)
    hr1, hs1, *_ = eval_surface_height(px + eps, py - eps, pz - eps)
    hr2, hs2, *_ = eval_surface_height(px - eps, py + eps, pz - eps)
    hr3, hs3, *_ = eval_surface_height(px - eps, py - eps, pz + eps)

    h0 = hr0 * 1.50 * (1.0 - snow_mask) + hs0 * 0.45 * snow_mask
    h1 = hr1 * 1.50 * (1.0 - snow_mask) + hs1 * 0.45 * snow_mask
    h2 = hr2 * 1.50 * (1.0 - snow_mask) + hs2 * 0.45 * snow_mask
    h3 = hr3 * 1.50 * (1.0 - snow_mask) + hs3 * 0.45 * snow_mask

    inv_4e = 1.0 / (4.0 * eps)
    gx = (h0 + h1 - h2 - h3) * inv_4e
    gy = (h0 - h1 + h2 - h3) * inv_4e
    gz = (h0 - h1 - h2 + h3) * inv_4e

    nt_dot = np.sum(N * T, axis=1, keepdims=True)
    T_o = T - N * nt_dot
    T_o = T_o / (np.linalg.norm(T_o, axis=1, keepdims=True) + 1e-8)
    cross_nt = np.cross(N, T_o)
    sign_b = np.where(np.sum(cross_nt * B, axis=1, keepdims=True) >= 0.0, 1.0, -1.0)
    B_o = cross_nt * sign_b

    g3 = np.stack([gx, gy, gz], axis=1)
    dh_dt = np.sum(g3 * T_o, axis=1)
    dh_db = np.sum(g3 * B_o, axis=1)

    n_str = 0.62 * (1.0 - snow_mask) + 0.32 * snow_mask
    tnx = -dh_dt * n_str
    tny = -dh_db * n_str
    tnz = np.ones_like(tnx)
    tnl = np.sqrt(tnx * tnx + tny * tny + tnz * tnz) + 1e-8
    nrm_pix = np.stack([tnx / tnl * 0.5 + 0.5, tny / tnl * 0.5 + 0.5, tnz / tnl * 0.5 + 0.5], axis=1)

    ao_rock = np.clip(0.34 + 0.50 * h_rock - 0.24 * cracks - 0.16 * concav + 0.18 * np.maximum(0.0, nz), 0.22, 0.96)
    ao_snow = np.clip(0.84 + 0.16 * s_t - 0.10 * concav, 0.68, 1.00)
    ao_pix = ao_rock * (1.0 - snow_mask) + ao_snow * snow_mask

    rgh_rock = np.clip(0.82 - 0.20 * b_t2 + 0.10 * cracks - 0.12 * rime_rock + (micro - 0.5) * 0.08, 0.54, 0.94)
    rgh_snow = np.clip(0.66 - 0.12 * s_t - 0.08 * smoothstep(0.72, 0.94, micro), 0.46, 0.76)
    rgh_pix = rgh_rock * (1.0 - snow_mask) + rgh_snow * snow_mask
    met_pix = np.full_like(rgh_pix, 0.02)
    orm_pix = np.stack([ao_pix, rgh_pix, met_pix], axis=1)

    alb_img = np.zeros((S, S, 3), dtype=np.float32)
    nrm_img = np.zeros((S, S, 3), dtype=np.float32)
    orm_img = np.zeros((S, S, 3), dtype=np.float32)
    alb_img[vy, vx] = alb_pix
    nrm_img[vy, vx] = nrm_pix
    orm_img[vy, vx] = orm_pix

    alb_img, nrm_img, orm_img = _dilate_rgba_buffers(valid, [alb_img, nrm_img, orm_img], passes=10)
    empty = (alb_img[..., 0] + alb_img[..., 1] + alb_img[..., 2]) < 1e-6
    alb_img[empty] = np.array([0.09, 0.11, 0.14], dtype=np.float32)
    nrm_img[empty] = np.array([0.5, 0.5, 1.0], dtype=np.float32)
    orm_img[empty] = np.array([0.75, 0.80, 0.02], dtype=np.float32)

    paths = {
        "alb": os.path.join(tex_dir, "sk_crag_alb.jpg"),
        "nrm": os.path.join(tex_dir, "sk_crag_nrm.jpg"),
        "orm": os.path.join(tex_dir, "sk_crag_orm.jpg"),
    }
    _save_jpg(np.clip(alb_img * 255.0, 4, 255).astype(np.uint8), paths["alb"], 90)
    _save_jpg(np.clip(nrm_img * 255.0, 0, 255).astype(np.uint8), paths["nrm"], 90)
    _save_jpg(np.clip(orm_img * 255.0, 0, 255).astype(np.uint8), paths["orm"], 88)
    print(
        "  Baked 1024x1024 seamless 3D crag PBR maps in %.2fs (UV coverage=%.1f%%, snow=%.1f%%)"
        % (time.time() - t0, 100.0 * valid.mean(), 100.0 * float(snow_mask.mean()))
    )
    return paths


def build_alpine_crag_glb():
    print("\n--- Building Asset 2: sk_alpine_crag_aaa.glb (Ilum Volcanic Basalt Crag Massif v2) ---")
    clear_scene()
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    snow_drift_face_flags = []

    def _mark(faces, is_drift):
        for _ in faces:
            snow_drift_face_flags.append(is_drift)

    z_embed = -3.2  # Clean solid embed skirt below Z=0.0 for zero floating edges on steep cliffs!

    # Packed continuous UV atlas rectangles (~89% total UV coverage -> 4x higher 1K texel crispness!)
    # 1. Hero Towering Jagged Ilum Basalt Pinnacle (H=+17.6m, broad monolithic massif core)
    f1 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.01, 0.48, 0.51, 0.99),
        ox=-0.4,
        oy=-0.4,
        z_embed=z_embed,
        height=17.6,
        rx=9.2,
        ry=6.8,
        yaw=math.radians(16.0),
        lean_x=2.0,
        lean_y=-0.9,
        seed_ph=1.15,
        n_rad=30,
        n_rings=21,
    )
    _mark(f1, False)

    # 2. Secondary Interlocking Flank Blade Spire (H=+13.6m, fused solidly into hero core!)
    f2 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.53, 0.53, 0.99, 0.99),
        ox=-6.2,
        oy=2.2,
        z_embed=z_embed,
        height=13.6,
        rx=7.4,
        ry=5.8,
        yaw=math.radians(48.0),
        lean_x=-1.6,
        lean_y=1.1,
        seed_ph=3.42,
        n_rad=26,
        n_rings=18,
    )
    _mark(f2, False)

    # 3. Broad Stepped Stratified Cliff Shoulder Buttress (H=+10.6m)
    f3 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.01, 0.01, 0.45, 0.46),
        ox=6.4,
        oy=1.6,
        z_embed=z_embed,
        height=10.6,
        rx=7.2,
        ry=5.6,
        yaw=math.radians(-32.0),
        lean_x=1.5,
        lean_y=0.8,
        seed_ph=5.68,
        n_rad=24,
        n_rings=16,
    )
    _mark(f3, False)

    # 4. Forward Fractured Volcanic Ridge Spur (H=+8.2m)
    f4 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.47, 0.25, 0.72, 0.51),
        ox=2.2,
        oy=-5.2,
        z_embed=z_embed,
        height=8.2,
        rx=5.8,
        ry=4.2,
        yaw=math.radians(12.0),
        lean_x=0.9,
        lean_y=-1.0,
        seed_ph=8.12,
        n_rad=22,
        n_rings=14,
    )
    _mark(f4, False)

    # 5. Rear Angular Counter-Buttress Ridge (H=+9.2m)
    f5 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.74, 0.25, 0.99, 0.51),
        ox=-3.4,
        oy=-4.6,
        z_embed=z_embed,
        height=9.2,
        rx=6.0,
        ry=4.6,
        yaw=math.radians(-54.0),
        lean_x=-1.0,
        lean_y=-0.8,
        seed_ph=10.44,
        n_rad=22,
        n_rings=14,
    )
    _mark(f5, False)

    # 6. Wind-Carved Swept Snow-Drift Apron Ramp nestled into the leeward rock saddle (sharp ridge, NOT egg!)
    fs1 = _add_jagged_basalt_massif_spire(
        bm,
        uv,
        uv_rect=(0.47, 0.01, 0.72, 0.23),
        ox=2.8,
        oy=4.2,
        z_embed=-2.6,
        height=4.8,
        rx=6.4,
        ry=4.2,
        yaw=math.radians(-28.0),
        lean_x=-0.8,
        lean_y=-0.9,
        seed_ph=2.3,
        n_rad=20,
        n_rings=10,
        is_snow_ramp=True,
    )
    _mark(fs1, True)

    # 7. Four Angular Fractured Basalt Talus Boulders anchoring the massif perimeter
    talus_specs = [
        ((0.74, 0.13, 0.86, 0.23), -10.8, -1.2, 4.2, 3.6, 2.5, 24.0, 12.1),
        ((0.87, 0.13, 0.99, 0.23), 10.6, -2.6, 3.8, 3.3, 2.4, -46.0, 14.3),
        ((0.74, 0.01, 0.86, 0.11), -1.8, 7.6, 4.4, 3.8, 2.7, 62.0, 16.5),
        ((0.87, 0.01, 0.99, 0.11), -5.8, -7.4, 3.4, 3.0, 2.2, -18.0, 18.7),
    ]
    for uvr, tx, ty, th, trx, try_, tyaw, tph in talus_specs:
        ft = _add_jagged_basalt_massif_spire(
            bm,
            uv,
            uv_rect=uvr,
            ox=tx,
            oy=ty,
            z_embed=-2.6,
            height=th,
            rx=trx,
            ry=try_,
            yaw=math.radians(tyaw),
            lean_x=0.35 * math.cos(tph),
            lean_y=0.35 * math.sin(tph),
            seed_ph=tph,
            n_rad=14,
            n_rings=7,
        )
        _mark(ft, False)

    # Preserve Z_min = -3.2m embedment skirt (do NOT ground to Z=0!)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Starkiller_Alpine_Crag_Cluster_Mesh")
    bm.to_mesh(me)
    bm.free()

    for poly in me.polygons:
        poly.use_smooth = True

    obj = bpy.data.objects.new("Starkiller_Alpine_Crag_Cluster", me)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    tex_dir = os.path.join(TMP_TEX_DIR, "alpine_crag")
    tp = bake_crag_worldspace_pbr(obj, snow_drift_face_flags, tex_dir, size=1024)

    mat_crag = make_pbr_mat(
        "Mat_Ilum_Alpine_Crag_BasaltSnow",
        tp["alb"],
        tp["nrm"],
        tp["orm"],
        nrm_strength=1.32,
    )
    me.materials.append(mat_crag)

    # Crisp angular volcanic basalt fracture facets without increasing triangle count!
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(40.0)
    mod.use_edge_sharp = True

    out_glb = os.path.join(ENV_DIR, "sk_alpine_crag_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 5. Blender 5.3 EEVEE Hero Verification Renderer (Re-Imported GLBs!)
# ===========================================================================

def _setup_ilum_studio(ground_z=-0.01, ground_size=400.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.22

    world = bpy.data.worlds.new("IlumStudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.24, 0.31, 0.42, 1.0)
        bg.inputs["Strength"].default_value = 0.96

    lights = [
        ("KeySun", (44, 0, 134), 3.7, (1.00, 0.96, 0.91)),
        ("SkyFill", (66, 0, -52), 1.55, (0.68, 0.82, 1.00)),
        ("RimSun", (112, 0, 22), 1.55, (0.96, 0.90, 0.84)),
    ]
    for lname, rot_deg, energy, col in lights:
        ldata = bpy.data.lights.new(lname, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.2)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = ground_z
    me = bpy.data.meshes.new("IlumSnowGroundMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("IlumSnowGroundMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.66, 0.72, 0.81, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.86
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("IlumSnowGround", me)
    bpy.context.collection.objects.link(gobj)


def _render_view(glb_path, out_png, cam_pos, target, lens, res_xy, ground_z=-0.01):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    _setup_ilum_studio(ground_z=ground_z, ground_size=400.0)

    scene = bpy.context.scene
    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.15
    cam_d.clip_end = 2500.0
    cam_d.lens = lens
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    cam_o.location = Vector(cam_pos)
    cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def render_hero_showcase(stats, out_png, title, hero_cam, alt_cam, closeup_cam, ground_z=-0.01):
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    tmp_dir = os.path.join(TMP_TEX_DIR, "renders")
    os.makedirs(tmp_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(out_png))[0]

    p_hero = os.path.join(tmp_dir, stem + "_main.png")
    p_alt = os.path.join(tmp_dir, stem + "_alt.png")
    p_cu = os.path.join(tmp_dir, stem + "_cu.png")

    _render_view(stats["path"], p_hero, hero_cam[0], hero_cam[1], hero_cam[2], (1000, 920), ground_z=ground_z)
    _render_view(stats["path"], p_alt, alt_cam[0], alt_cam[1], alt_cam[2], (600, 460), ground_z=ground_z)
    _render_view(stats["path"], p_cu, closeup_cam[0], closeup_cam[1], closeup_cam[2], (600, 460), ground_z=ground_z)

    hdr_h = 60
    sheet = Image.new("RGB", (1600, 920 + hdr_h), (18, 22, 28))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_sub = ImageFont.truetype("arial.ttf", 15)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    im_hero = Image.open(p_hero).convert("RGB")
    im_alt = Image.open(p_alt).convert("RGB")
    im_cu = Image.open(p_cu).convert("RGB")

    sheet.paste(im_hero, (0, hdr_h))
    sheet.paste(im_alt, (1000, hdr_h))
    sheet.paste(im_cu, (1000, hdr_h + 460))

    draw.rectangle([0, 0, 1600, hdr_h], fill=(16, 20, 26))
    sub = (
        "%s  |  %d tris  |  %d mesh %s  |  %d packed 1K imgs  |  %.1f KB  |  "
        "glTF Y=%.2f..%.2fm  W=%.1fx%.1fm"
        % (
            stats["name"],
            stats["tris"],
            stats["meshes"],
            stats["mesh_names"],
            stats["images"],
            stats["size_kb"],
            stats["bbox_min"][1],
            stats["bbox_max"][1],
            stats["bbox_size"][0],
            stats["bbox_size"][2],
        )
    )
    draw.text((16, 8), title, fill=(238, 244, 252), font=font_hdr)
    draw.text((16, 36), sub, fill=(162, 188, 214), font=font_sub)

    for bx, by, bw, bh, lbl in [
        (0, hdr_h, 1000, 920, "HERO 3/4 VIEW (RE-IMPORTED GLB)"),
        (1000, hdr_h, 600, 460, "OPPOSITE 3/4 SILHOUETTE & GROUNDING"),
        (1000, hdr_h + 460, 600, 460, "CLOSE-UP SURFACE & PBR DETAIL"),
    ]:
        draw.rectangle([bx, by + bh - 26, bx + bw, by + bh], fill=(14, 18, 24))
        draw.text((bx + 10, by + bh - 22), lbl, fill=(220, 232, 246), font=font_sub)
        draw.rectangle([bx, by, bx + bw - 1, by + bh - 1], outline=(76, 94, 114), width=1)

    sheet.save(out_png, format="PNG")
    print("RENDERED VERIFICATION: %s" % out_png)


def main():
    t_start = time.time()
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    os.makedirs(TMP_TEX_DIR, exist_ok=True)

    pine_stats = build_snow_pine_glb()
    crag_stats = build_alpine_crag_glb()

    render_hero_showcase(
        pine_stats,
        os.path.join(SCRATCH_DIR, "agent09_snow_pine_hero.png"),
        "STARKILLER BASE AAA NATURE (AGENT 09) - ILUM SNOW-LADEN ALPINE SPRUCE GROVE",
        hero_cam=((24.0, -35.0, 16.5), (0.0, 0.5, 12.4), 44.0),
        alt_cam=((-27.0, 32.0, 15.5), (0.0, 0.5, 12.2), 44.0),
        closeup_cam=((9.2, -12.4, 9.2), (0.4, -0.3, 8.8), 48.0),
        ground_z=-0.01,
    )

    render_hero_showcase(
        crag_stats,
        os.path.join(SCRATCH_DIR, "agent09_alpine_crag_hero.png"),
        "STARKILLER BASE AAA NATURE (AGENT 09) - ILUM VOLCANIC BASALT ALPINE CRAG",
        hero_cam=((25.0, -34.0, 15.8), (-0.4, -0.3, 6.2), 40.0),
        alt_cam=((-26.0, 31.0, 16.2), (-0.4, -0.3, 6.0), 40.0),
        closeup_cam=((12.4, -14.8, 10.6), (-0.8, -0.3, 8.0), 46.0),
        ground_z=0.0,
    )

    summary = {"snow_pine": pine_stats, "sk_alpine_crag_aaa": crag_stats}
    print("\n=== AGENT 09 SUMMARY (%.1fs) ===" % (time.time() - t_start))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
