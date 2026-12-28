import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

# Shared coordinate frame, material indices & hard-surface BMesh PartCollector
# for Omega Squadrons Rogue One AT-ACT v6 (Multi-Agent AAA Film-Reference Rebuild).
# Strictly 7-bit ASCII.
#
# Coordinate system (Blender world space, Z-up, -Y forward, +X left):
#   Total Height H ~ 42.60 (canonical 31.85m * 1.3375 raw -> scaled 1.26 in Godot -> ~53.7m)
#   Hip Height     = 28.00 (65.7% of H -- matches ILM 33813.webp & 33817.webp!)
#   Knee Height    = 15.60
#   Ankle Height   = 3.45  (taller bell footpad drum matching 33813.webp & 33817.webp!)
#   Hull Sill      = 29.85 -> Shoulder = 37.15 -> Roof Spine = 39.85 (compact aggressive profile)
#   Front Hip Y    = -4.40 | Rear Hip Y = 12.90 (Wheelbase = 17.30)
#   Head Neck Pivot = (0.0, -10.20, 33.05) | Cheek Guns at X=+/-3.18, Y=-15.75, Z=31.75
#   Barrel Tip Len = 7.00  -> exact Godot cheek gun tip (0.0, 5.8135, 3.8992)

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atact.glb"
SCRATCH_V6_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\atact_v6"
TEX_V6_DIR = os.path.join(SCRATCH_V6_DIR, "tex")

REF_ILM_SIDE = r"C:\Users\roese\.t3\userdata\attachments\79538652-70f3-40d7-a49c-4a3aa2b40cbe-a2130c00-3dd5-4c7c-806d-414b84c62aa1.webp"
REF_ILM_LOW = r"C:\Users\roese\.t3\userdata\attachments\79538652-70f3-40d7-a49c-4a3aa2b40cbe-8799b3be-82d5-427d-bf18-6c4c7a34e04e.webp"
REF_GUIDE = r"C:\Users\roese\.t3\userdata\attachments\79538652-70f3-40d7-a49c-4a3aa2b40cbe-a21cce9a-4f86-43c0-9bfa-f22b02e6fc67.jpg"
REF_BEACH = r"C:\Users\roese\.t3\userdata\attachments\79538652-70f3-40d7-a49c-4a3aa2b40cbe-5c90927f-dea7-4926-8c8-366caf68f48b.jpg"

# Exact Armature & Bone Constants (100% compatible with scarif_walker.gd 16-bone IK rig!)
ARM_LOC = Vector((0.0, 4.40, 38.60))
BODY_HEAD_W = Vector((0.0, 4.40, 36.60))
NECK_PIVOT_W = Vector((0.0, -10.20, 33.05))
HEAD_REST_PITCH = 0.98  # scarif_walker.gd applies +0.98 rad around +X to level head

LEG_SPECS = [
    {"key": "fl", "sx":  1.0, "is_front": True,  "hx":  3.88, "hy": -4.40, "kdz": -0.15},
    {"key": "fr", "sx": -1.0, "is_front": True,  "hx": -3.88, "hy": -4.40, "kdz":  1.45},
    {"key": "rl", "sx":  1.0, "is_front": False, "hx":  3.88, "hy": 12.90, "kdz": -1.45},
    {"key": "rr", "sx": -1.0, "is_front": False, "hx": -3.88, "hy": 12.90, "kdz":  0.18},
]

HIP_Z = 28.00
KNEE_Z = 15.60
ANKLE_Z = 3.45
SHIN_LEN = KNEE_Z - ANKLE_Z   # 12.150
THIGH_DZ = HIP_Z - KNEE_Z     # 12.400

# Cheek gun pivot in horizontal posed head space
CHEEK_GUN_X = 3.18
CHEEK_GUN_Y = -15.75
CHEEK_GUN_Z = 31.75
BARREL_TIP_LEN = 7.00

# Material indices (8 slots -- shared across all modules)
MAT_ARMOR = 0        # Primary dark weathered ILM military durasteel hull & legs
MAT_CARGO = 1        # Weathered burnt-ochre cargo door with faded white Imperial half-circle stencil
MAT_CRADLE = 2       # Darker oiled rust-ochre lower cargo cradle skirt
MAT_MECH = 3         # Heavy cast-iron / gunmetal turbine core, joints, neck bellows, pistons
MAT_VISOR = 4        # Glowing crimson-red cockpit viewport + optical turret LEDs
MAT_ARMOR_DARK = 5   # Accent medium-dark panel variation durasteel (armor patches, cowls, shrouds)
MAT_CAVITY = 6       # Pitch-black matte deep shadow recesses / vents / winch sockets
MAT_FOOT = 7         # Salt-weathered, sandy-dusted lower foot bell & ground spades


class PartCollector:
    def __init__(self):
        self.parts = []

    def add_bm(self, bm, bone_name, mat_idx=MAT_ARMOR, uv_mode="box", uv_params=None, smooth_angle_deg=38.0):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        self.parts.append((bm, bone_name, mat_idx, uv_mode, uv_params or {}, smooth_angle_deg))

    def add_box(self, center, size, bone_name, mat_idx=MAT_ARMOR, bevel=0.04, bevel_segs=1, rot_euler=None, uv_mode="box", uv_params=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        sx, sy, sz = size
        bmesh.ops.transform(bm, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)), verts=bm.verts)
        if bevel > 0.0:
            b = min(bevel, min(sx, sy, sz) * 0.36)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=1, affect="EDGES", clamp_overlap=True)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params)

    def add_frustum_8(self, pts, bone_name, mat_idx=MAT_ARMOR, bevel=0.06, bevel_segs=1, uv_mode="box", uv_params=None):
        bm = bmesh.new()
        vs = [bm.verts.new(Vector(p)) for p in pts]
        for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([vs[i] for i in fi])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.003:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        self.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params)

    def add_cyl(self, center, r1, r2, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, bevel=0.035, bevel_segs=1, cap=True, rot_euler=None, uv_mode=None):
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=cap, cap_tris=False, segments=max(24, segs),
            radius1=r1, radius2=r2, depth=depth
        )
        if bevel > 0.002 and cap:
            cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            b = min(bevel, min(r1, r2, depth) * 0.30)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=cap_edges, offset=b, segments=1, affect="EDGES", clamp_overlap=True)
        if axis == "X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        if uv_mode is None:
            uv_mode = f"cyl_{axis.lower()}"
        self.add_bm(bm, bone_name, mat_idx, uv_mode, {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_pipe_between(self, p0, p1, r0, r1, bone_name, mat_idx=MAT_MECH, segs=24, bevel=0.015, cap=True):
        v0 = Vector(p0)
        v1 = Vector(p1)
        d = v1 - v0
        length = d.length
        if length < 1e-4:
            return
        mid = (v0 + v1) * 0.5
        q = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized())
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=cap, cap_tris=False, segments=max(24, segs),
            radius1=r0, radius2=r1, depth=length
        )
        if bevel > 0.002 and cap:
            cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            b = min(bevel, min(r0, r1, length) * 0.25)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=cap_edges, offset=b, segments=1, affect="EDGES", clamp_overlap=True)
        m = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=42.0)

    def add_ring(self, center, r_outer, r_inner, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, bevel=0.025, rot_euler=None):
        segs = max(24, segs)
        bm = bmesh.new()
        hz = depth * 0.5
        rings = []
        for r in (r_outer, r_inner):
            for z in (-hz, hz):
                ring = []
                for i in range(segs):
                    a = (i / segs) * math.tau
                    ring.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, z)))
                rings.append(ring)
        ro_b, ro_t, ri_b, ri_t = rings
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((ro_b[i], ro_b[j], ro_t[j], ro_t[i]))
            bm.faces.new((ri_b[j], ri_b[i], ri_t[i], ri_t[j]))
            bm.faces.new((ro_t[i], ro_t[j], ri_t[j], ri_t[i]))
            bm.faces.new((ri_b[i], ri_b[j], ro_b[j], ro_b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.002:
            rim_e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            b = min(bevel, (r_outer - r_inner) * 0.28, depth * 0.28)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=rim_e, offset=b, segments=1, affect="EDGES", clamp_overlap=True)
        if axis == "X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, f"cyl_{axis.lower()}", {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_dome(self, center, radius, depth_scale, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, rings=10):
        segs = max(24, segs)
        bm = bmesh.new()
        ring_vs = []
        for ri in range(rings):
            phi = (ri / float(rings)) * (math.pi * 0.5)
            r = math.cos(phi) * radius
            z = math.sin(phi) * radius * depth_scale
            rv = []
            for si in range(segs):
                th = (si / float(segs)) * math.tau
                rv.append(bm.verts.new((math.cos(th) * r, math.sin(th) * r, z)))
            ring_vs.append(rv)
        pole = bm.verts.new((0.0, 0.0, radius * depth_scale))
        for ri in range(rings - 1):
            for si in range(segs):
                sj = (si + 1) % segs
                bm.faces.new((ring_vs[ri][si], ring_vs[ri][sj], ring_vs[ri + 1][sj], ring_vs[ri + 1][si]))
        for si in range(segs):
            sj = (si + 1) % segs
            bm.faces.new((ring_vs[-1][si], ring_vs[-1][sj], pole))
        bm.faces.new(list(reversed(ring_vs[0])))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if axis == "+X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "-X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(-math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "-Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        elif axis == "+Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(-math.pi * 0.5, 4, "X"), verts=bm.verts)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)), verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=50.0)

    def add_arc_arm(self, center, r_mid, thick_r, width_x, a0_deg, a1_deg, bone_name, mat_idx=MAT_ARMOR, segs=18, bevel=0.025):
        bm = bmesh.new()
        r_in = r_mid - thick_r * 0.5
        r_out = r_mid + thick_r * 0.5
        hx = width_x * 0.5
        slices = []
        for i in range(segs + 1):
            t = i / float(segs)
            a = math.radians(a0_deg + (a1_deg - a0_deg) * t)
            cy = math.cos(a)
            cz = math.sin(a)
            v0 = bm.verts.new((-hx, cy * r_in,  cz * r_in))
            v1 = bm.verts.new(( hx, cy * r_in,  cz * r_in))
            v2 = bm.verts.new(( hx, cy * r_out, cz * r_out))
            v3 = bm.verts.new((-hx, cy * r_out, cz * r_out))
            slices.append((v0, v1, v2, v3))
        for i in range(segs):
            a0, a1, a2, a3 = slices[i]
            b0, b1, b2, b3 = slices[i + 1]
            bm.faces.new((a0, a1, b1, b0))
            bm.faces.new((a1, a2, b2, b1))
            bm.faces.new((a2, a3, b3, b2))
            bm.faces.new((a3, a0, b0, b3))
        bm.faces.new((slices[0][0], slices[0][3], slices[0][2], slices[0][1]))
        bm.faces.new((slices[-1][0], slices[-1][1], slices[-1][2], slices[-1][3]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.002:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, thick_r * 0.24, width_x * 0.24), segments=1, affect="EDGES", clamp_overlap=True)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)), verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx)

    def transform_bone_parts(self, bone_names, mat4):
        target = set(bone_names)
        for bm, bn, _, _, uv_params, _ in self.parts:
            if bn in target:
                bmesh.ops.transform(bm, matrix=mat4, verts=bm.verts)
                if "center" in uv_params:
                    uv_params["center"] = mat4 @ uv_params["center"]
