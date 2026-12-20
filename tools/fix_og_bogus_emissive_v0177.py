#!/usr/bin/env python3
"""
Strip bogus albedo-plugged-into-emissiveTexture bindings across assets/og/*.glb
and assets/fotg/ravenclaw.glb (Omega Squadrons v0.17.7).

Preserves intentional glow/engine/magma/light/hud/window materials untouched.
Strictly 7-bit ASCII.
"""

import json
import os
import struct

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

KEEP_GLOW_KEYWORDS = (
    "engine",
    "glow",
    "light",
    "magma",
    "plasma",
    "laser",
    "hud",
    "bl_mat",
    "thruster",
    "exhaust",
    "lamp",
    "window",
)


def parse_glb(path):
    with open(path, "rb") as rf:
        data = rf.read()
    if len(data) < 20:
        return None, None
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION or total_len > len(data):
        return None, None
    off = 12
    json_bytes = None
    bin_bytes = None
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        if off + clen > total_len:
            return None, None
        payload = data[off : off + clen]
        off += clen
        if ctype == CHUNK_JSON and json_bytes is None:
            json_bytes = payload
        elif ctype == CHUNK_BIN and bin_bytes is None:
            bin_bytes = payload
    if json_bytes is None or bin_bytes is None:
        return None, None
    gltf = json.loads(json_bytes.decode("utf-8"))
    return gltf, bin_bytes


def write_glb(path, gltf, bin_bytes):
    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    jpad = (-len(json_bytes)) % 4
    if jpad:
        json_bytes += b" " * jpad
    bpad = (-len(bin_bytes)) % 4
    if bpad:
        bin_bytes = bin_bytes + (b"\x00" * bpad)
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    tmp_path = path + ".v0177_tmp"
    with open(tmp_path, "wb") as wf:
        wf.write(struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len))
        wf.write(struct.pack("<II", len(json_bytes), CHUNK_JSON))
        wf.write(json_bytes)
        wf.write(struct.pack("<II", len(bin_bytes), CHUNK_BIN))
        wf.write(bin_bytes)
    os.replace(tmp_path, path)


def texture_image_source(textures, tex_info):
    if not isinstance(tex_info, dict):
        return None
    ti = tex_info.get("index")
    if not isinstance(ti, int) or ti < 0 or ti >= len(textures):
        return None
    tex = textures[ti]
    src = tex.get("source")
    if src is None and isinstance(tex.get("extensions"), dict):
        for ext_val in tex["extensions"].values():
            if isinstance(ext_val, dict) and isinstance(ext_val.get("source"), int):
                src = ext_val["source"]
                break
    return src if isinstance(src, int) else None


def patch_glb(path):
    gltf, bin_bytes = parse_glb(path)
    if gltf is None:
        return 0, []
    textures = gltf.get("textures") or []
    materials = gltf.get("materials") or []
    patched = []

    for mi, mat in enumerate(materials):
        if not isinstance(mat, dict):
            continue
        pbr = mat.get("pbrMetallicRoughness") or {}
        bi = texture_image_source(textures, pbr.get("baseColorTexture"))
        ei = texture_image_source(textures, mat.get("emissiveTexture"))
        if bi is None or ei is None or bi != ei:
            continue
        mname = str(mat.get("name", ""))
        mlow = mname.lower()
        if any(kw in mlow for kw in KEEP_GLOW_KEYWORDS):
            continue
        changed_mat = False
        if "emissiveTexture" in mat:
            del mat["emissiveTexture"]
            changed_mat = True
        if "emissiveFactor" in mat:
            del mat["emissiveFactor"]
            changed_mat = True
        exts = mat.get("extensions")
        if isinstance(exts, dict) and "KHR_materials_emissive_strength" in exts:
            del exts["KHR_materials_emissive_strength"]
            if not exts:
                del mat["extensions"]
            changed_mat = True
        if changed_mat:
            patched.append(f"{mi}:{mname}")

    if not patched:
        return 0, []

    still_uses_em_strength = False
    for mat in materials:
        exts = mat.get("extensions") if isinstance(mat, dict) else None
        if isinstance(exts, dict) and "KHR_materials_emissive_strength" in exts:
            still_uses_em_strength = True
            break
    if not still_uses_em_strength:
        for key in ("extensionsUsed", "extensionsRequired"):
            arr = gltf.get(key)
            if isinstance(arr, list) and "KHR_materials_emissive_strength" in arr:
                arr = [e for e in arr if e != "KHR_materials_emissive_strength"]
                if arr:
                    gltf[key] = arr
                else:
                    del gltf[key]

    write_glb(path, gltf, bin_bytes)
    return len(patched), patched


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    targets = []
    og_dir = os.path.join(root, "assets", "og")
    for fn in sorted(os.listdir(og_dir)):
        if fn.lower().endswith(".glb"):
            targets.append(os.path.join(og_dir, fn))
    rav = os.path.join(root, "assets", "fotg", "ravenclaw.glb")
    if os.path.isfile(rav):
        targets.append(rav)

    total_files = 0
    total_mats = 0
    for path in targets:
        cnt, names = patch_glb(path)
        if cnt > 0:
            total_files += 1
            total_mats += cnt
            rel = os.path.relpath(path, root).replace("\\", "/")
            print(f"PATCHED {rel} ({cnt}): {', '.join(names[:8])}" + (" ..." if len(names) > 8 else ""))
    print(f"DONE: patched_glbs={total_files} patched_materials={total_mats}")


if __name__ == "__main__":
    main()
