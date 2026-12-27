class_name WingShearFX
extends RefCounted

# Triple-A Real-Geometry Wing Shear & Torn Bulkhead VFX System (Omega Squadrons v0.26.2).
# - Tier 1: Detaches actual named wing-pivot subtrees (S-foils, folding wings) with full PBR textures.
# - Tier 2: Performs exact triangle-level jagged plane slicing on monolithic starfighter meshes
#           so EVERY ship (TIEs, A-Wings, Y-Wings, Delta-7, Eta-2, N-1, Falcon, etc.) loses its
#           REAL textured wing geometry while keeping original normals, UVs, and PBR shaders.
# - Instant zero-stutter respawn restore (original meshes/visibility cached cleanly).
# - Sculpted beveled torn structural bulkhead stump: bent steel ribs, curled armor shards,
#   molten sheared metal lip, curved severed conduits, animated slipstream plasma fire shader,
#   flickering electric short-circuit arcs, and dynamic firelight.
# Strictly 7-bit ASCII. Zero primitive box wing placeholders.

const SLICE_OVERRIDE_SHIPS: Array[String] = [
	"eta2_anakin", "eta2_obiwan", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau",
]

static var _stump_metal_mat: StandardMaterial3D = null
static var _stump_pipe_mat: StandardMaterial3D = null
static var _stump_molten_mat: ShaderMaterial = null
static var _stump_fire_mat: ShaderMaterial = null
static var _stump_fire_droid_mat: ShaderMaterial = null
static var _stump_arc_mat: StandardMaterial3D = null


static func _transform_to_ancestor(node: Node3D, ancestor: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf


static func _calc_aabb_in_root(node: Node, model_root: Node3D) -> Dictionary:
	var has_b: bool = false
	var bmin := Vector3(1.0e20, 1.0e20, 1.0e20)
	var bmax := Vector3(-1.0e20, -1.0e20, -1.0e20)
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null:
			continue
		if cur is Node3D and not (cur as Node3D).visible:
			continue
		var nl: String = String(cur.name).to_lower()
		if nl.begins_with("engineglow") or nl.begins_with("wingripstump") or nl.begins_with("headlight") or nl.begins_with("iondisable"):
			continue
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var lb: AABB = mi.mesh.get_aabb()
				if lb.size.length_squared() > 0.00001:
					var to_r: Transform3D = _transform_to_ancestor(mi, model_root)
					for cx in [lb.position.x, lb.end.x]:
						for cy in [lb.position.y, lb.end.y]:
							for cz in [lb.position.z, lb.end.z]:
								var wp: Vector3 = to_r * Vector3(cx, cy, cz)
								bmin = Vector3(minf(bmin.x, wp.x), minf(bmin.y, wp.y), minf(bmin.z, wp.z))
								bmax = Vector3(maxf(bmax.x, wp.x), maxf(bmax.y, wp.y), maxf(bmax.z, wp.z))
								has_b = true
		for ch in cur.get_children():
			stack.append(ch)
	if not has_b:
		return {"valid": false, "aabb": AABB()}
	return {"valid": true, "aabb": AABB(bmin, bmax - bmin)}


static func _get_cut_x_fraction(ship_id: String) -> float:
	var sl: String = ship_id.to_lower()
	if sl.begins_with("tie") or "fo_tie" in sl or "clawcraft" in sl or "sith_" in sl:
		return 0.24
	if sl in ["falcon", "ghost", "ebon_hawk", "yt2400", "moldycrow", "ravenclaw", "vt49", "laat", "twilight", "firespray", "firespray_boba", "punishing_one", "mist_hunter"]:
		return 0.34
	if sl in ["ywing", "btlb_ywing", "n1", "razor_crest", "gauntlet"] or sl.begins_with("eta2") or sl.begins_with("delta7"):
		return 0.26
	return 0.28


static func _signed_jag_dist(p_root: Vector3, side: float, cut_x: float, half_w: float) -> float:
	var inv_hw: float = 1.0 / maxf(0.5, half_w)
	var jag: float = sin(p_root.z * 9.5 * inv_hw + side * 1.65) * (half_w * 0.032) + cos(p_root.y * 14.0 * inv_hw) * (half_w * 0.018)
	return (p_root.x - (cut_x + jag)) * side


static func _is_skip_mesh_node(n: Node) -> bool:
	var nl: String = String(n.name).to_lower()
	if nl.begins_with("engineglow") or nl.begins_with("wingripstump") or nl.begins_with("headlight"):
		return true
	if nl.begins_with("iondisable") or nl.begins_with("buzz") or nl.begins_with("astromech"):
		return true
	if nl == "gear" or nl == "landinggear" or nl == "landing_gear":
		return true
	return false


static func _strip_engine_glows_recursive(node: Node) -> void:
	if node == null:
		return
	for ch in node.get_children():
		var nl: String = String(ch.name).to_lower()
		if nl.begins_with("engineglow") or nl.begins_with("cannonmuzzle") or nl.begins_with("torpedoport") or nl.begins_with("wingripstump"):
			ch.get_parent().remove_child(ch)
			ch.queue_free()
		else:
			_strip_engine_glows_recursive(ch)


static func _reset_visual_layers_recursive(node: Node, layer_mask: int) -> void:
	if node == null:
		return
	if node is VisualInstance3D:
		(node as VisualInstance3D).layers = layer_mask
	for ch in node.get_children():
		_reset_visual_layers_recursive(ch, layer_mask)


static func _append_tri_to_buf(
	buf: Dictionary,
	p0: Vector3, p1: Vector3, p2: Vector3,
	n0: Vector3, n1: Vector3, n2: Vector3,
	uv0: Vector2, uv1: Vector2, uv2: Vector2,
	uv2_0: Vector2, uv2_1: Vector2, uv2_2: Vector2,
	c0: Color, c1: Color, c2: Color,
	t0: Plane, t1: Plane, t2: Plane,
	has_n: bool, has_uv: bool, has_uv2: bool, has_col: bool, has_tan: bool
) -> void:
	var vp: PackedVector3Array = buf["v"]
	vp.append(p0)
	vp.append(p1)
	vp.append(p2)
	buf["v"] = vp
	if has_n:
		var np: PackedVector3Array = buf["n"]
		np.append(n0)
		np.append(n1)
		np.append(n2)
		buf["n"] = np
	if has_uv:
		var uvp: PackedVector2Array = buf["uv"]
		uvp.append(uv0)
		uvp.append(uv1)
		uvp.append(uv2)
		buf["uv"] = uvp
	if has_uv2:
		var uv2p: PackedVector2Array = buf["uv2"]
		uv2p.append(uv2_0)
		uv2p.append(uv2_1)
		uv2p.append(uv2_2)
		buf["uv2"] = uv2p
	if has_col:
		var cp: PackedColorArray = buf["c"]
		cp.append(c0)
		cp.append(c1)
		cp.append(c2)
		buf["c"] = cp
	if has_tan:
		var tp: PackedFloat32Array = buf["t"]
		for pl in [t0, t1, t2]:
			tp.append(pl.normal.x)
			tp.append(pl.normal.y)
			tp.append(pl.normal.z)
			tp.append(pl.d)
		buf["t"] = tp


static func _lerp_plane(a: Plane, b: Plane, w: float) -> Plane:
	var nv: Vector3 = a.normal.lerp(b.normal, w)
	if nv.length_squared() > 0.00001:
		nv = nv.normalized()
	else:
		nv = a.normal
	return Plane(nv, a.d)


static func _build_array_mesh_from_surf_bufs(surf_bufs: Array[Dictionary]) -> ArrayMesh:
	var am := ArrayMesh.new()
	for sb in surf_bufs:
		var vp: PackedVector3Array = sb["v"]
		if vp.size() < 3:
			continue
		var arr: Array = []
		arr.resize(Mesh.ARRAY_MAX)
		arr[Mesh.ARRAY_VERTEX] = vp
		if bool(sb["has_n"]):
			arr[Mesh.ARRAY_NORMAL] = sb["n"]
		if bool(sb["has_uv"]):
			arr[Mesh.ARRAY_TEX_UV] = sb["uv"]
		if bool(sb["has_uv2"]):
			arr[Mesh.ARRAY_TEX_UV2] = sb["uv2"]
		if bool(sb["has_col"]):
			arr[Mesh.ARRAY_COLOR] = sb["c"]
		if bool(sb["has_tan"]):
			arr[Mesh.ARRAY_TANGENT] = sb["t"]
		am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
		var mat: Material = sb["mat"] as Material
		if mat != null:
			am.surface_set_material(am.get_surface_count() - 1, mat)
	return am


static func _slice_mesh_instance(
	mi: MeshInstance3D,
	to_root: Transform3D,
	side: float,
	cut_x: float,
	half_w: float,
	spawn_detached: bool
) -> Dictionary:
	var orig_mesh: Mesh = mi.mesh
	if orig_mesh == null:
		return {"changed": false}
	var lb: AABB = orig_mesh.get_aabb()
	if lb.size.length_squared() < 0.00001:
		return {"changed": false}

	var jag_pad: float = half_w * 0.06
	var min_d: float = 1.0e20
	var max_d: float = -1.0e20
	for cx in [lb.position.x, lb.end.x]:
		for cy in [lb.position.y, lb.end.y]:
			for cz in [lb.position.z, lb.end.z]:
				var pr: Vector3 = to_root * Vector3(cx, cy, cz)
				var d: float = (pr.x - cut_x) * side
				min_d = minf(min_d, d)
				max_d = maxf(max_d, d)

	if max_d < -jag_pad:
		return {"changed": false, "all_keep": true}
	if min_d > jag_pad:
		return {"changed": true, "all_rip": true}

	var keep_surfs: Array[Dictionary] = []
	var rip_surfs: Array[Dictionary] = []
	var any_rip: bool = false
	var any_keep: bool = false
	var seam_sum := Vector3.ZERO
	var seam_cnt: int = 0

	for s in range(orig_mesh.get_surface_count()):
		if orig_mesh is ArrayMesh:
			var ptype: int = (orig_mesh as ArrayMesh).surface_get_primitive_type(s)
			if ptype != Mesh.PRIMITIVE_TRIANGLES:
				continue
		var arr: Array = orig_mesh.surface_get_arrays(s)
		if arr.size() <= Mesh.ARRAY_VERTEX or not (arr[Mesh.ARRAY_VERTEX] is PackedVector3Array):
			continue
		var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		if verts.size() < 3:
			continue
		var has_n: bool = arr.size() > Mesh.ARRAY_NORMAL and arr[Mesh.ARRAY_NORMAL] is PackedVector3Array and (arr[Mesh.ARRAY_NORMAL] as PackedVector3Array).size() == verts.size()
		var has_uv: bool = arr.size() > Mesh.ARRAY_TEX_UV and arr[Mesh.ARRAY_TEX_UV] is PackedVector2Array and (arr[Mesh.ARRAY_TEX_UV] as PackedVector2Array).size() == verts.size()
		var has_uv2: bool = arr.size() > Mesh.ARRAY_TEX_UV2 and arr[Mesh.ARRAY_TEX_UV2] is PackedVector2Array and (arr[Mesh.ARRAY_TEX_UV2] as PackedVector2Array).size() == verts.size()
		var has_col: bool = arr.size() > Mesh.ARRAY_COLOR and arr[Mesh.ARRAY_COLOR] is PackedColorArray and (arr[Mesh.ARRAY_COLOR] as PackedColorArray).size() == verts.size()
		var has_tan: bool = arr.size() > Mesh.ARRAY_TANGENT and arr[Mesh.ARRAY_TANGENT] is PackedFloat32Array and (arr[Mesh.ARRAY_TANGENT] as PackedFloat32Array).size() == verts.size() * 4

		var norms: PackedVector3Array = arr[Mesh.ARRAY_NORMAL] if has_n else PackedVector3Array()
		var uvs: PackedVector2Array = arr[Mesh.ARRAY_TEX_UV] if has_uv else PackedVector2Array()
		var uv2s: PackedVector2Array = arr[Mesh.ARRAY_TEX_UV2] if has_uv2 else PackedVector2Array()
		var cols: PackedColorArray = arr[Mesh.ARRAY_COLOR] if has_col else PackedColorArray()
		var tans: PackedFloat32Array = arr[Mesh.ARRAY_TANGENT] if has_tan else PackedFloat32Array()

		var indices: PackedInt32Array = PackedInt32Array()
		var has_idx: bool = arr.size() > Mesh.ARRAY_INDEX and arr[Mesh.ARRAY_INDEX] is PackedInt32Array and not (arr[Mesh.ARRAY_INDEX] as PackedInt32Array).is_empty()
		if has_idx:
			indices = arr[Mesh.ARRAY_INDEX]

		# Precompute per-vertex signed distance in model_root space once
		var vdists := PackedFloat32Array()
		vdists.resize(verts.size())
		for vi in range(verts.size()):
			var pr_v: Vector3 = to_root * verts[vi]
			vdists[vi] = _signed_jag_dist(pr_v, side, cut_x, half_w)

		var surf_mat: Material = mi.get_active_material(s)
		var kb: Dictionary = {
			"v": PackedVector3Array(), "n": PackedVector3Array(),
			"uv": PackedVector2Array(), "uv2": PackedVector2Array(),
			"c": PackedColorArray(), "t": PackedFloat32Array(),
			"has_n": has_n, "has_uv": has_uv, "has_uv2": has_uv2, "has_col": has_col, "has_tan": has_tan,
			"mat": surf_mat,
		}
		var rb: Dictionary = {
			"v": PackedVector3Array(), "n": PackedVector3Array(),
			"uv": PackedVector2Array(), "uv2": PackedVector2Array(),
			"c": PackedColorArray(), "t": PackedFloat32Array(),
			"has_n": has_n, "has_uv": has_uv, "has_uv2": has_uv2, "has_col": has_col, "has_tan": has_tan,
			"mat": surf_mat,
		}

		var tri_count: int = (indices.size() / 3) if has_idx else (verts.size() / 3)
		for ti in range(tri_count):
			var i0: int = indices[ti * 3] if has_idx else (ti * 3)
			var i1: int = indices[ti * 3 + 1] if has_idx else (ti * 3 + 1)
			var i2: int = indices[ti * 3 + 2] if has_idx else (ti * 3 + 2)
			var d0: float = vdists[i0]
			var d1: float = vdists[i1]
			var d2: float = vdists[i2]

			var p0: Vector3 = verts[i0]
			var p1: Vector3 = verts[i1]
			var p2: Vector3 = verts[i2]
			var n0: Vector3 = norms[i0] if has_n else Vector3.UP
			var n1: Vector3 = norms[i1] if has_n else Vector3.UP
			var n2: Vector3 = norms[i2] if has_n else Vector3.UP
			var uv0: Vector2 = uvs[i0] if has_uv else Vector2.ZERO
			var uv1: Vector2 = uvs[i1] if has_uv else Vector2.ZERO
			var uv2: Vector2 = uvs[i2] if has_uv else Vector2.ZERO
			var u20: Vector2 = uv2s[i0] if has_uv2 else Vector2.ZERO
			var u21: Vector2 = uv2s[i1] if has_uv2 else Vector2.ZERO
			var u22: Vector2 = uv2s[i2] if has_uv2 else Vector2.ZERO
			var c0: Color = cols[i0] if has_col else Color.WHITE
			var c1: Color = cols[i1] if has_col else Color.WHITE
			var c2: Color = cols[i2] if has_col else Color.WHITE
			var t0: Plane = Plane(Vector3(tans[i0 * 4], tans[i0 * 4 + 1], tans[i0 * 4 + 2]), tans[i0 * 4 + 3]) if has_tan else Plane(Vector3.RIGHT, 1.0)
			var t1: Plane = Plane(Vector3(tans[i1 * 4], tans[i1 * 4 + 1], tans[i1 * 4 + 2]), tans[i1 * 4 + 3]) if has_tan else Plane(Vector3.RIGHT, 1.0)
			var t2: Plane = Plane(Vector3(tans[i2 * 4], tans[i2 * 4 + 1], tans[i2 * 4 + 2]), tans[i2 * 4 + 3]) if has_tan else Plane(Vector3.RIGHT, 1.0)

			var r0: bool = d0 > 0.0
			var r1: bool = d1 > 0.0
			var r2: bool = d2 > 0.0

			if not r0 and not r1 and not r2:
				any_keep = true
				_append_tri_to_buf(kb, p0, p1, p2, n0, n1, n2, uv0, uv1, uv2, u20, u21, u22, c0, c1, c2, t0, t1, t2, has_n, has_uv, has_uv2, has_col, has_tan)
			elif r0 and r1 and r2:
				any_rip = true
				if spawn_detached:
					_append_tri_to_buf(rb, p0, p1, p2, n0, n1, n2, uv0, uv1, uv2, u20, u21, u22, c0, c1, c2, t0, t1, t2, has_n, has_uv, has_uv2, has_col, has_tan)
			else:
				any_keep = true
				any_rip = true
				# Rotate triangle indices so lone vertex is always at slot a (preserves winding!)
				var rip_cnt: int = (1 if r0 else 0) + (1 if r1 else 0) + (1 if r2 else 0)
				var lone_is_rip: bool = (rip_cnt == 1)
				var rot: int = 0
				if lone_is_rip:
					rot = 0 if r0 else (1 if r1 else 2)
				else:
					rot = 0 if not r0 else (1 if not r1 else 2)

				var ps: Array[Vector3] = [p0, p1, p2]
				var ns: Array[Vector3] = [n0, n1, n2]
				var us: Array[Vector2] = [uv0, uv1, uv2]
				var u2s: Array[Vector2] = [u20, u21, u22]
				var cs: Array[Color] = [c0, c1, c2]
				var ts: Array[Plane] = [t0, t1, t2]
				var ds: Array[float] = [d0, d1, d2]

				var a: int = rot
				var b: int = (rot + 1) % 3
				var c: int = (rot + 2) % 3

				var wab: float = clampf(ds[a] / (ds[a] - ds[b]), 0.001, 0.999) if absf(ds[a] - ds[b]) > 0.00001 else 0.5
				var wac: float = clampf(ds[a] / (ds[a] - ds[c]), 0.001, 0.999) if absf(ds[a] - ds[c]) > 0.00001 else 0.5

				var pab: Vector3 = ps[a].lerp(ps[b], wab)
				var pac: Vector3 = ps[a].lerp(ps[c], wac)
				seam_sum += to_root * ((pab + pac) * 0.5)
				seam_cnt += 1

				var nab: Vector3 = ns[a].lerp(ns[b], wab).normalized() if has_n else Vector3.UP
				var nac: Vector3 = ns[a].lerp(ns[c], wac).normalized() if has_n else Vector3.UP
				var uab: Vector2 = us[a].lerp(us[b], wab) if has_uv else Vector2.ZERO
				var uac: Vector2 = us[a].lerp(us[c], wac) if has_uv else Vector2.ZERO
				var u2ab: Vector2 = u2s[a].lerp(u2s[b], wab) if has_uv2 else Vector2.ZERO
				var u2ac: Vector2 = u2s[a].lerp(u2s[c], wac) if has_uv2 else Vector2.ZERO
				var cab: Color = cs[a].lerp(cs[b], wab) if has_col else Color.WHITE
				var cac: Color = cs[a].lerp(cs[c], wac) if has_col else Color.WHITE
				var tab: Plane = _lerp_plane(ts[a], ts[b], wab) if has_tan else Plane(Vector3.RIGHT, 1.0)
				var tac: Plane = _lerp_plane(ts[a], ts[c], wac) if has_tan else Plane(Vector3.RIGHT, 1.0)

				if lone_is_rip:
					if spawn_detached:
						_append_tri_to_buf(rb, ps[a], pab, pac, ns[a], nab, nac, us[a], uab, uac, u2s[a], u2ab, u2ac, cs[a], cab, cac, ts[a], tab, tac, has_n, has_uv, has_uv2, has_col, has_tan)
					_append_tri_to_buf(kb, pab, ps[b], ps[c], nab, ns[b], ns[c], uab, us[b], us[c], u2ab, u2s[b], u2s[c], cab, cs[b], cs[c], tab, ts[b], ts[c], has_n, has_uv, has_uv2, has_col, has_tan)
					_append_tri_to_buf(kb, pab, ps[c], pac, nab, ns[c], nac, uab, us[c], uac, u2ab, u2s[c], u2ac, cab, cs[c], cac, tab, ts[c], tac, has_n, has_uv, has_uv2, has_col, has_tan)
				else:
					_append_tri_to_buf(kb, ps[a], pab, pac, ns[a], nab, nac, us[a], uab, uac, u2s[a], u2ab, u2ac, cs[a], cab, cac, ts[a], tab, tac, has_n, has_uv, has_uv2, has_col, has_tan)
					if spawn_detached:
						_append_tri_to_buf(rb, pab, ps[b], ps[c], nab, ns[b], ns[c], uab, us[b], us[c], u2ab, u2s[b], u2s[c], cab, cs[b], cs[c], tab, ts[b], ts[c], has_n, has_uv, has_uv2, has_col, has_tan)
						_append_tri_to_buf(rb, pab, ps[c], pac, nab, ns[c], nac, uab, us[c], uac, u2ab, u2s[c], u2ac, cab, cs[c], cac, tab, ts[c], tac, has_n, has_uv, has_uv2, has_col, has_tan)

		if (kb["v"] as PackedVector3Array).size() >= 3:
			keep_surfs.append(kb)
		if spawn_detached and (rb["v"] as PackedVector3Array).size() >= 3:
			rip_surfs.append(rb)

	if not any_rip:
		return {"changed": false}

	var keep_mesh: ArrayMesh = _build_array_mesh_from_surf_bufs(keep_surfs) if any_keep else ArrayMesh.new()
	var rip_mesh: ArrayMesh = _build_array_mesh_from_surf_bufs(rip_surfs) if (spawn_detached and not rip_surfs.is_empty()) else null
	return {
		"changed": true,
		"all_rip": not any_keep,
		"keep_mesh": keep_mesh,
		"rip_mesh": rip_mesh,
		"seam_sum": seam_sum,
		"seam_cnt": seam_cnt,
	}


static func detach_real_wing(
	model_root: Node3D,
	wing_pivots: Array,
	ship_id: String,
	side: float,
	extent: float,
	cannon_markers: Array = [],
	spawn_detached: bool = true
) -> Dictionary:
	var s_dir: float = 1.0 if side >= 0.0 else -1.0
	var out: Dictionary = {
		"ok": false,
		"mode": "none",
		"side": s_dir,
		"root_local": Vector3(s_dir * extent * 0.24, 0.0, extent * 0.04),
		"stump_scale": clampf(extent / 11.5, 0.55, 2.2),
		"disabled_cannons": [] as Array[int],
		"hidden_nodes": [] as Array[Node3D],
		"sliced_meshes": [] as Array[MeshInstance3D],
		"detached_pieces": [] as Array[Dictionary],
	}
	if model_root == null or not is_instance_valid(model_root):
		return out

	var full_d: Dictionary = _calc_aabb_in_root(model_root, model_root)
	var full_box: AABB = full_d["aabb"] if bool(full_d["valid"]) else AABB(Vector3(-extent * 0.5, -extent * 0.2, -extent * 0.5), Vector3(extent, extent * 0.4, extent))
	var half_w: float = maxf(extent * 0.25, maxf(absf(full_box.position.x), absf(full_box.end.x)))

	# TIER 1: Exact named wing-pivot detachment (multi-part S-foils / folding wings)
	var use_tier1: bool = (not wing_pivots.is_empty()) and (not (ship_id.to_lower() in SLICE_OVERRIDE_SHIPS))
	if use_tier1:
		var matched: Array[Dictionary] = []
		var comb_min := Vector3(1.0e20, 1.0e20, 1.0e20)
		var comb_max := Vector3(-1.0e20, -1.0e20, -1.0e20)
		var has_comb: bool = false
		for wd in wing_pivots:
			if not (wd is Dictionary):
				continue
			var wn: Node3D = (wd as Dictionary).get("node", null) as Node3D
			if wn == null or not is_instance_valid(wn) or not wn.visible:
				continue
			var wb_d: Dictionary = _calc_aabb_in_root(wn, model_root)
			if not bool(wb_d["valid"]):
				continue
			var wb: AABB = wb_d["aabb"]
			var ctr: Vector3 = wb.get_center()
			if ctr.x * s_dir > half_w * 0.14:
				matched.append({"wd": wd, "node": wn, "aabb": wb})
				comb_min = Vector3(minf(comb_min.x, wb.position.x), minf(comb_min.y, wb.position.y), minf(comb_min.z, wb.position.z))
				comb_max = Vector3(maxf(comb_max.x, wb.end.x), maxf(comb_max.y, wb.end.y), maxf(comb_max.z, wb.end.z))
				has_comb = true

		# Ensure Tier-1 wings are substantial wings (not tiny decorative flaps)
		var span_x: float = (comb_max.x - comb_min.x) if has_comb else 0.0
		if not matched.is_empty() and span_x >= half_w * 0.24:
			var hidden_arr: Array[Node3D] = out["hidden_nodes"]
			var dis_c: Array[int] = out["disabled_cannons"]
			var pieces: Array[Dictionary] = out["detached_pieces"]
			var inner_x: float = comb_min.x if s_dir > 0.0 else comb_max.x
			# Clamp inner seam cleanly onto fuselage shoulder so the stump sits flush!
			var root_x: float = clampf(inner_x, half_w * 0.12, half_w * 0.42) if s_dir > 0.0 else clampf(inner_x, -half_w * 0.42, -half_w * 0.12)
			var root_y: float = (comb_min.y + comb_max.y) * 0.5
			var root_z: float = (comb_min.z + comb_max.z) * 0.5
			out["root_local"] = Vector3(root_x, root_y, root_z)
			out["stump_scale"] = clampf((comb_max.z - comb_min.z) * 0.38, extent * 0.06, extent * 0.18)

			for mi_idx in range(matched.size()):
				var md: Dictionary = matched[mi_idx]
				var wn: Node3D = md["node"] as Node3D
				var wd: Dictionary = md["wd"] as Dictionary
				var wb_m: AABB = md["aabb"]
				var to_r: Transform3D = _transform_to_ancestor(wn, model_root)

				if spawn_detached:
					var clone_w: Node3D = wn.duplicate() as Node3D
					if clone_w != null:
						clone_w.visible = true
						_strip_engine_glows_recursive(clone_w)
						_reset_visual_layers_recursive(clone_w, 1)
						var wrap := Node3D.new()
						wrap.name = "DetachedWing_" + ship_id + "_" + str(mi_idx)
						# Center detached piece around its wing centroid so tumbling spin looks natural!
						var wing_ctr: Vector3 = wb_m.get_center()
						var loc_off: Transform3D = Transform3D(Basis.IDENTITY, -wing_ctr) * to_r
						clone_w.transform = loc_off
						wrap.add_child(clone_w)
						var vert_kick: float = 1.0 if (wb_m.get_center().y >= root_y) else -0.75
						pieces.append({
							"node": wrap,
							"local_xf": Transform3D(Basis.IDENTITY, wing_ctr),
							"vel_bias": Vector3(s_dir * randf_range(16.0, 26.0), vert_kick * randf_range(6.0, 14.0), randf_range(12.0, 22.0)),
							"aabb_size": wb_m.size,
						})

				wn.visible = false
				hidden_arr.append(wn)
				if wd.has("cannons") and wd["cannons"] is Array:
					for cs_v in (wd["cannons"] as Array):
						var cs_i: int = int(cs_v)
						if cs_i >= 0 and not (cs_i in dis_c):
							dis_c.append(cs_i)
				var sc_i: int = int(wd.get("cannon", -1))
				if sc_i >= 0 and not (sc_i in dis_c):
					dis_c.append(sc_i)

			# Also hide any remaining unparented EngineGlow_* on the ripped side
			_hide_ripped_side_engine_glows(model_root, s_dir, absf(root_x) * 0.80, hidden_arr)
			_collect_ripped_side_cannons(model_root, cannon_markers, s_dir, absf(root_x) * 0.82, dis_c)

			out["ok"] = true
			out["mode"] = "pivot"
			return out

	# TIER 2: Real triangle-level jagged plane slicer (all monolithic meshes: TIEs, A-Wing, Y-Wing, Delta-7, Eta-2, Falcon, etc.)
	var cut_frac: float = _get_cut_x_fraction(ship_id)
	var cut_x: float = s_dir * clampf(half_w * cut_frac, extent * 0.08, half_w * 0.55)
	var hidden_arr2: Array[Node3D] = out["hidden_nodes"]
	var sliced_arr: Array[MeshInstance3D] = out["sliced_meshes"]
	var pieces2: Array[Dictionary] = out["detached_pieces"]
	var dis_c2: Array[int] = out["disabled_cannons"]

	var det_holder: Node3D = Node3D.new() if spawn_detached else null
	if det_holder != null:
		det_holder.name = "DetachedSlicedWing_" + ship_id
	var det_has_mesh: bool = false
	var seam_sum := Vector3.ZERO
	var seam_cnt: int = 0
	var rip_min := Vector3(1.0e20, 1.0e20, 1.0e20)
	var rip_max := Vector3(-1.0e20, -1.0e20, -1.0e20)
	var has_rip_b: bool = false

	var stack: Array[Node] = [model_root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null:
			continue
		if cur != model_root and _is_skip_mesh_node(cur):
			continue
		if cur is Node3D and not (cur as Node3D).visible:
			continue
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var to_r: Transform3D = _transform_to_ancestor(mi, model_root)
				var sres: Dictionary = _slice_mesh_instance(mi, to_r, s_dir, cut_x, half_w, spawn_detached)
				if bool(sres.get("changed", false)):
					if bool(sres.get("all_rip", false)):
						if spawn_detached and det_holder != null:
							var dup_mi := MeshInstance3D.new()
							dup_mi.mesh = mi.mesh
							for si in range(mi.mesh.get_surface_count()):
								var smat: Material = mi.get_active_material(si)
								if smat != null:
									dup_mi.set_surface_override_material(si, smat)
							dup_mi.transform = to_r
							dup_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
							dup_mi.layers = 1
							det_holder.add_child(dup_mi)
							det_has_mesh = true
							var rb_a: AABB = mi.mesh.get_aabb()
							for cx in [rb_a.position.x, rb_a.end.x]:
								for cy in [rb_a.position.y, rb_a.end.y]:
									for cz in [rb_a.position.z, rb_a.end.z]:
										var wp: Vector3 = to_r * Vector3(cx, cy, cz)
										rip_min = Vector3(minf(rip_min.x, wp.x), minf(rip_min.y, wp.y), minf(rip_min.z, wp.z))
										rip_max = Vector3(maxf(rip_max.x, wp.x), maxf(rip_max.y, wp.y), maxf(rip_max.z, wp.z))
										has_rip_b = true
						mi.visible = false
						hidden_arr2.append(mi)
					else:
						if not mi.has_meta("wing_rip_orig_mesh"):
							mi.set_meta("wing_rip_orig_mesh", mi.mesh)
						mi.mesh = sres["keep_mesh"] as ArrayMesh
						sliced_arr.append(mi)
						seam_sum += sres["seam_sum"] as Vector3
						seam_cnt += int(sres["seam_cnt"])
						var rmesh: ArrayMesh = sres.get("rip_mesh", null) as ArrayMesh
						if spawn_detached and det_holder != null and rmesh != null and rmesh.get_surface_count() > 0:
							var r_mi := MeshInstance3D.new()
							r_mi.mesh = rmesh
							r_mi.transform = to_r
							r_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
							r_mi.layers = 1
							det_holder.add_child(r_mi)
							det_has_mesh = true
							var rb_b: AABB = rmesh.get_aabb()
							for cx in [rb_b.position.x, rb_b.end.x]:
								for cy in [rb_b.position.y, rb_b.end.y]:
									for cz in [rb_b.position.z, rb_b.end.z]:
										var wp2: Vector3 = to_r * Vector3(cx, cy, cz)
										rip_min = Vector3(minf(rip_min.x, wp2.x), minf(rip_min.y, wp2.y), minf(rip_min.z, wp2.z))
										rip_max = Vector3(maxf(rip_max.x, wp2.x), maxf(rip_max.y, wp2.y), maxf(rip_max.z, wp2.z))
										has_rip_b = true
		for ch in cur.get_children():
			stack.append(ch)

	if seam_cnt > 0:
		out["root_local"] = seam_sum / float(seam_cnt)
	elif has_rip_b:
		out["root_local"] = Vector3(cut_x, (rip_min.y + rip_max.y) * 0.5, (rip_min.z + rip_max.z) * 0.5)
	else:
		out["root_local"] = Vector3(cut_x, full_box.get_center().y, full_box.get_center().z)

	if has_rip_b:
		var rsz: Vector3 = rip_max - rip_min
		out["stump_scale"] = clampf(maxf(rsz.z * 0.30, rsz.y * 0.34), extent * 0.065, extent * 0.18)

	if spawn_detached and det_holder != null:
		if det_has_mesh:
			var wing_ctr2: Vector3 = ((rip_min + rip_max) * 0.5) if has_rip_b else Vector3(cut_x + s_dir * half_w * 0.35, 0.0, 0.0)
			var wrap2 := Node3D.new()
			wrap2.name = "DetachedWing_" + ship_id
			det_holder.position = -wing_ctr2
			wrap2.add_child(det_holder)
			pieces2.append({
				"node": wrap2,
				"local_xf": Transform3D(Basis.IDENTITY, wing_ctr2),
				"vel_bias": Vector3(s_dir * randf_range(18.0, 28.0), randf_range(5.0, 14.0), randf_range(12.0, 24.0)),
				"aabb_size": (rip_max - rip_min) if has_rip_b else Vector3(extent * 0.35, extent * 0.15, extent * 0.35),
			})
		else:
			det_holder.queue_free()

	_hide_ripped_side_engine_glows(model_root, s_dir, absf(cut_x) * 0.85, hidden_arr2)
	_collect_ripped_side_cannons(model_root, cannon_markers, s_dir, absf(cut_x) * 0.85, dis_c2)

	out["ok"] = (not sliced_arr.is_empty()) or (not hidden_arr2.is_empty())
	out["mode"] = "slice"
	return out


static func _hide_ripped_side_engine_glows(model_root: Node3D, s_dir: float, min_abs_x: float, hidden_arr: Array[Node3D]) -> void:
	var stack: Array[Node] = [model_root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null:
			continue
		if cur is Node3D and String(cur.name).to_lower().begins_with("engineglow"):
			var en := cur as Node3D
			if en.visible:
				var p_r: Vector3 = _transform_to_ancestor(en, model_root).origin
				if p_r.x * s_dir >= min_abs_x:
					en.visible = false
					hidden_arr.append(en)
			continue
		for ch in cur.get_children():
			stack.append(ch)


static func _collect_ripped_side_cannons(model_root: Node3D, cannon_markers: Array, s_dir: float, min_abs_x: float, dis_c: Array[int]) -> void:
	for ci in range(cannon_markers.size()):
		var cm := cannon_markers[ci] as Node3D
		if cm == null or not is_instance_valid(cm):
			continue
		var p_r: Vector3 = _transform_to_ancestor(cm, model_root).origin
		if p_r.x * s_dir >= min_abs_x and not (ci in dis_c):
			dis_c.append(ci)


static func restore_model(rip_data: Dictionary) -> void:
	if rip_data.is_empty():
		return
	var hidden_v: Variant = rip_data.get("hidden_nodes", [])
	if hidden_v is Array:
		for n_any in (hidden_v as Array):
			var n := n_any as Node3D
			if n != null and is_instance_valid(n):
				n.visible = true
	var sliced_v: Variant = rip_data.get("sliced_meshes", [])
	if sliced_v is Array:
		for m_any in (sliced_v as Array):
			var mi := m_any as MeshInstance3D
			if mi != null and is_instance_valid(mi) and mi.has_meta("wing_rip_orig_mesh"):
				var orig: Mesh = mi.get_meta("wing_rip_orig_mesh") as Mesh
				if orig != null:
					mi.mesh = orig
				mi.remove_meta("wing_rip_orig_mesh")


static func _ensure_stump_materials() -> void:
	if _stump_metal_mat != null:
		return
	_stump_metal_mat = StandardMaterial3D.new()
	_stump_metal_mat.albedo_color = Color(0.11, 0.11, 0.13)
	_stump_metal_mat.metallic = 0.84
	_stump_metal_mat.roughness = 0.56
	_stump_metal_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	_stump_pipe_mat = StandardMaterial3D.new()
	_stump_pipe_mat.albedo_color = Color(0.24, 0.21, 0.18)
	_stump_pipe_mat.metallic = 0.78
	_stump_pipe_mat.roughness = 0.44

	var molten_sh := Shader.new()
	molten_sh.code = """
shader_type spatial;
render_mode cull_disabled;
uniform float heat_k = 1.0;
void fragment() {
	float pulse = 0.78 + 0.22 * sin(TIME * 19.0 + UV.x * 16.0 + UV.y * 9.0);
	float edge = smoothstep(0.18, 0.92, UV.x);
	vec3 char_col = vec3(0.06, 0.05, 0.05);
	vec3 hot_col = mix(vec3(1.0, 0.28, 0.04), vec3(1.0, 0.84, 0.42), edge);
	ALBEDO = mix(char_col, vec3(0.18, 0.10, 0.06), edge);
	METALLIC = 0.72 * (1.0 - edge * 0.5);
	ROUGHNESS = 0.62;
	EMISSION = hot_col * (3.6 * edge * heat_k * pulse);
}
"""
	_stump_molten_mat = ShaderMaterial.new()
	_stump_molten_mat.shader = molten_sh
	_stump_molten_mat.set_shader_parameter("heat_k", 1.0)

	var fire_sh := Shader.new()
	fire_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 core_col : source_color = vec3(1.0, 0.92, 0.62);
uniform vec3 mid_col : source_color = vec3(1.0, 0.42, 0.08);
uniform vec3 tip_col : source_color = vec3(0.82, 0.12, 0.02);
uniform float speed_k = 1.0;
float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}
float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = hash21(i);
	float b = hash21(i + vec2(1.0, 0.0));
	float c = hash21(i + vec2(0.0, 1.0));
	float d = hash21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}
void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float across = abs(UV.x * 2.0 - 1.0);
	float t = TIME * (7.5 + speed_k * 5.5);
	float n1 = vnoise(vec2(UV.x * 5.0, along * 4.5 - t));
	float n2 = vnoise(vec2(UV.x * 11.0 + 3.1, along * 9.0 - t * 1.45));
	float turb = n1 * 0.62 + n2 * 0.38;
	float width_env = 1.0 - smoothstep(0.18 + (1.0 - along) * 0.55, 1.0, across + (turb - 0.5) * 0.48);
	float len_env = smoothstep(0.0, 0.10, along) * pow(max(0.0, 1.0 - along), 1.25);
	float mask = width_env * len_env * (0.65 + 0.70 * turb);
	vec3 col = mix(core_col, mid_col, smoothstep(0.05, 0.48, along));
	col = mix(col, tip_col, smoothstep(0.45, 0.94, along));
	ALBEDO = col * (2.2 + 1.5 * (1.0 - along));
	ALPHA = clamp(mask * 0.82, 0.0, 0.82);
}
"""
	_stump_fire_mat = ShaderMaterial.new()
	_stump_fire_mat.shader = fire_sh
	_stump_fire_mat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.66))
	_stump_fire_mat.set_shader_parameter("mid_col", Color(1.0, 0.44, 0.08))
	_stump_fire_mat.set_shader_parameter("tip_col", Color(0.84, 0.14, 0.03))
	_stump_fire_mat.set_shader_parameter("speed_k", 1.0)

	_stump_fire_droid_mat = ShaderMaterial.new()
	_stump_fire_droid_mat.shader = fire_sh
	_stump_fire_droid_mat.set_shader_parameter("core_col", Color(0.86, 0.98, 1.0))
	_stump_fire_droid_mat.set_shader_parameter("mid_col", Color(0.28, 0.84, 1.0))
	_stump_fire_droid_mat.set_shader_parameter("tip_col", Color(0.12, 0.38, 0.95))
	_stump_fire_droid_mat.set_shader_parameter("speed_k", 1.0)

	_stump_arc_mat = StandardMaterial3D.new()
	_stump_arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_stump_arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_stump_arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_stump_arc_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_stump_arc_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_stump_arc_mat.albedo_color = Color(0.76, 0.96, 1.0, 0.95)
	_stump_arc_mat.emission_enabled = true
	_stump_arc_mat.emission = Color(0.36, 0.88, 1.0)
	_stump_arc_mat.emission_energy_multiplier = 6.5


static func _build_torn_bulkhead_mesh(side: float, sc: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# Sculpted jagged bent armor plates & flanged structural I-beam ribs projecting out of tear
	var plate_specs: Array = [
		[0.0, 0.18, -0.52, 0.62, 0.24, 0.18, 0.16],
		[0.0, 0.20, -0.10, 0.78, 0.28, 0.22, -0.12],
		[0.0, 0.16, 0.36, 0.68, 0.24, 0.15, 0.22],
		[0.0, -0.18, -0.44, 0.72, 0.26, -0.20, -0.18],
		[0.0, -0.20, 0.04, 0.85, 0.30, -0.26, 0.10],
		[0.0, -0.16, 0.44, 0.58, 0.22, -0.14, -0.24],
	]
	for ps in plate_specs:
		var y0: float = float(ps[1]) * sc
		var z0: float = float(ps[2]) * sc
		var out_len: float = float(ps[3]) * sc * side
		var chord: float = float(ps[4]) * sc
		var curl_y: float = float(ps[5]) * sc
		var sweep_z: float = float(ps[6]) * sc
		var thk: float = sc * 0.055

		var b0 := Vector3(-0.08 * sc * side, y0 - thk, z0 - chord * 0.5)
		var b1 := Vector3(-0.08 * sc * side, y0 - thk, z0 + chord * 0.5)
		var m0 := Vector3(out_len * 0.58, y0 + curl_y * 0.35, z0 - chord * 0.42 + sweep_z * 0.4)
		var m1 := Vector3(out_len * 0.52, y0 + curl_y * 0.28, z0 + chord * 0.46 + sweep_z * 0.4)
		var tip0 := Vector3(out_len * 1.05, y0 + curl_y, z0 - chord * 0.24 + sweep_z)
		var tip_mid := Vector3(out_len * 0.76, y0 + curl_y * 0.72, z0 + chord * 0.04 + sweep_z * 0.85)
		var tip1 := Vector3(out_len * 0.96, y0 + curl_y * 1.08, z0 + chord * 0.26 + sweep_z * 1.1)

		var tris: Array = [
			[b0, m0, m1], [b0, m1, b1],
			[m0, tip0, tip_mid], [m0, tip_mid, m1], [m1, tip_mid, tip1],
		]
		for tr in tris:
			var a: Vector3 = tr[0]
			var b: Vector3 = tr[1]
			var c: Vector3 = tr[2]
			var nrm: Vector3 = (b - a).cross(c - a).normalized()
			if nrm.length_squared() < 0.001:
				nrm = Vector3.UP
			st.set_normal(nrm); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(a)
			st.set_normal(nrm); st.set_uv(Vector2(0.5, 0.5)); st.add_vertex(b)
			st.set_normal(nrm); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(c)

	# Structural cross-spar beams protruding from wing root
	for si in range(3):
		var sz: float = (-0.34 + float(si) * 0.34) * sc
		var slen: float = (0.72 + float(si % 2) * 0.32) * sc * side
		var hw: float = sc * 0.055
		var hh: float = sc * 0.085
		var p_in := Vector3(-0.10 * sc * side, 0.0, sz)
		var p_out := Vector3(slen, (0.06 if si == 1 else -0.05) * sc, sz + sc * 0.14)
		for fi in range(4):
			var ang0: float = float(fi) * PI * 0.5 + PI * 0.25
			var ang1: float = float(fi + 1) * PI * 0.5 + PI * 0.25
			var o0 := Vector3(0.0, sin(ang0) * hh, cos(ang0) * hw)
			var o1 := Vector3(0.0, sin(ang1) * hh, cos(ang1) * hw)
			var q0 := p_in + o0
			var q1 := p_in + o1
			var q2 := p_out + o1 * 0.72
			var q3 := p_out + o0 * 0.72
			var fn: Vector3 = (q1 - q0).cross(q2 - q0).normalized()
			st.set_normal(fn); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(q0)
			st.set_normal(fn); st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(q1)
			st.set_normal(fn); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(q2)
			st.set_normal(fn); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(q0)
			st.set_normal(fn); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(q2)
			st.set_normal(fn); st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(q3)

	return st.commit()


static func _build_molten_fracture_lip_mesh(side: float, sc: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 20
	for i in range(segs):
		var u0: float = float(i) / float(segs)
		var u1: float = float(i + 1) / float(segs)
		var a0: float = u0 * TAU
		var a1: float = u1 * TAU
		var r0: float = 1.0 + 0.18 * sin(a0 * 5.0 + side)
		var r1: float = 1.0 + 0.18 * sin(a1 * 5.0 + side)
		var ry: float = sc * 0.24
		var rz: float = sc * 0.62
		var p_in0 := Vector3(-0.04 * sc * side, sin(a0) * ry * 0.62, cos(a0) * rz * 0.72)
		var p_in1 := Vector3(-0.04 * sc * side, sin(a1) * ry * 0.62, cos(a1) * rz * 0.72)
		var jag0: float = (0.14 + 0.14 * absf(sin(a0 * 7.0))) * sc * side
		var jag1: float = (0.14 + 0.14 * absf(sin(a1 * 7.0))) * sc * side
		var p_out0 := Vector3(jag0, sin(a0) * ry * r0, cos(a0) * rz * r0)
		var p_out1 := Vector3(jag1, sin(a1) * ry * r1, cos(a1) * rz * r1)
		var nrm: Vector3 = Vector3(side, sin((a0 + a1) * 0.5) * 0.4, cos((a0 + a1) * 0.5) * 0.4).normalized()
		st.set_normal(nrm); st.set_uv(Vector2(0.0, u0)); st.add_vertex(p_in0)
		st.set_normal(nrm); st.set_uv(Vector2(0.0, u1)); st.add_vertex(p_in1)
		st.set_normal(nrm); st.set_uv(Vector2(1.0, u1)); st.add_vertex(p_out1)
		st.set_normal(nrm); st.set_uv(Vector2(0.0, u0)); st.add_vertex(p_in0)
		st.set_normal(nrm); st.set_uv(Vector2(1.0, u1)); st.add_vertex(p_out1)
		st.set_normal(nrm); st.set_uv(Vector2(1.0, u0)); st.add_vertex(p_out0)
	return st.commit()


static func _build_curved_conduits_mesh(side: float, sc: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var pipe_defs: Array = [
		[Vector3(0.0, 0.08, -0.32), Vector3(0.55, 0.16, 0.22), 0.034],
		[Vector3(0.0, -0.06, -0.14), Vector3(0.84, -0.18, 0.46), 0.042],
		[Vector3(0.0, 0.04, 0.18), Vector3(0.68, -0.06, 0.72), 0.032],
		[Vector3(0.0, -0.12, 0.30), Vector3(0.52, 0.12, 0.88), 0.028],
	]
	var ring_segs: int = 8
	var len_segs: int = 5
	for pd in pipe_defs:
		var p0: Vector3 = (pd[0] as Vector3) * sc
		var p2_raw: Vector3 = pd[1] as Vector3
		var p2 := Vector3(p2_raw.x * sc * side, p2_raw.y * sc, p2_raw.z * sc)
		var p1 := Vector3(p2.x * 0.72, (p0.y + p2.y) * 0.5 + sc * 0.08, p0.z + (p2.z - p0.z) * 0.32)
		var rad: float = float(pd[2]) * sc
		var prev_ring: Array[Vector3] = []
		for li in range(len_segs + 1):
			var u: float = float(li) / float(len_segs)
			var omt: float = 1.0 - u
			var ctr: Vector3 = p0 * (omt * omt) + p1 * (2.0 * omt * u) + p2 * (u * u)
			var tang: Vector3 = (2.0 * omt * (p1 - p0) + 2.0 * u * (p2 - p1)).normalized()
			if tang.length_squared() < 0.001:
				tang = Vector3(side, 0.0, 0.0)
			var up_ref: Vector3 = Vector3.UP if absf(tang.y) < 0.92 else Vector3.BACK
			var ax_x: Vector3 = up_ref.cross(tang).normalized()
			var ax_y: Vector3 = tang.cross(ax_x).normalized()
			var cur_ring: Array[Vector3] = []
			for ri in range(ring_segs):
				var ang: float = float(ri) * TAU / float(ring_segs)
				cur_ring.append(ctr + (ax_x * cos(ang) + ax_y * sin(ang)) * rad)
			if not prev_ring.is_empty():
				for ri in range(ring_segs):
					var rn: int = (ri + 1) % ring_segs
					var q0: Vector3 = prev_ring[ri]
					var q1: Vector3 = prev_ring[rn]
					var q2: Vector3 = cur_ring[rn]
					var q3: Vector3 = cur_ring[ri]
					var nrm: Vector3 = (q1 - q0).cross(q2 - q0).normalized()
					st.set_normal(nrm); st.add_vertex(q0)
					st.set_normal(nrm); st.add_vertex(q1)
					st.set_normal(nrm); st.add_vertex(q2)
					st.set_normal(nrm); st.add_vertex(q0)
					st.set_normal(nrm); st.add_vertex(q2)
					st.set_normal(nrm); st.add_vertex(q3)
			prev_ring = cur_ring
	return st.commit()


static func _build_fire_plume_mesh(side: float, sc: float) -> ArrayMesh:
	# Crossed tapered slipstream fire ribbons streaming back along +Z & slightly outward
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var plume_len: float = sc * 2.85
	var base_w: float = sc * 0.38
	var tip_w: float = sc * 0.10
	var angles: Array[float] = [0.0, PI / 3.0, 2.0 * PI / 3.0]
	var segs: int = 8
	for ang in angles:
		var nx: float = cos(ang)
		var ny: float = sin(ang)
		for si in range(segs):
			var u0: float = float(si) / float(segs)
			var u1: float = float(si + 1) / float(segs)
			var w0: float = lerpf(base_w, tip_w, pow(u0, 0.8)) * (1.0 + 0.18 * sin(u0 * PI))
			var w1: float = lerpf(base_w, tip_w, pow(u1, 0.8)) * (1.0 + 0.18 * sin(u1 * PI))
			var c0 := Vector3(side * sc * (0.24 + u0 * 0.42), sin(u0 * 3.0) * sc * 0.06, -sc * 0.15 + u0 * plume_len)
			var c1 := Vector3(side * sc * (0.24 + u1 * 0.42), sin(u1 * 3.0) * sc * 0.06, -sc * 0.15 + u1 * plume_len)
			var off0 := Vector3(nx * w0 * 0.65, ny * w0, 0.0)
			var off1 := Vector3(nx * w1 * 0.65, ny * w1, 0.0)
			st.set_uv(Vector2(0.0, u0)); st.add_vertex(c0 - off0)
			st.set_uv(Vector2(1.0, u0)); st.add_vertex(c0 + off0)
			st.set_uv(Vector2(1.0, u1)); st.add_vertex(c1 + off1)
			st.set_uv(Vector2(0.0, u0)); st.add_vertex(c0 - off0)
			st.set_uv(Vector2(1.0, u1)); st.add_vertex(c1 + off1)
			st.set_uv(Vector2(0.0, u1)); st.add_vertex(c1 - off1)
	return st.commit()


static func _build_jagged_arc_mesh(sc: float, bolt_count: int = 5, radius_mul: float = 0.95) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rng := RandomNumberGenerator.new()
	rng.seed = 42071
	var segs: int = 10
	for bi in range(bolt_count):
		var a0: float = float(bi) * TAU / float(maxi(1, bolt_count))
		var p_start := Vector3(cos(a0) * sc * 0.12, sin(a0) * sc * 0.12, rng.randf_range(-0.22, 0.22) * sc)
		var p_end := Vector3(cos(a0 + 0.8) * sc * radius_mul, sin(a0 + 0.5) * sc * radius_mul, rng.randf_range(-0.48, 0.78) * sc)
		var pts: Array[Vector3] = []
		for si in range(segs + 1):
			var u: float = float(si) / float(segs)
			var p: Vector3 = p_start.lerp(p_end, u)
			if si > 0 and si < segs:
				var jamp: float = sc * 0.20 * sin(u * PI)
				p += Vector3(rng.randf_range(-jamp, jamp), rng.randf_range(-jamp, jamp), rng.randf_range(-jamp, jamp))
			pts.append(p)
		var half_w: float = maxf(0.005, sc * 0.011)
		for si in range(segs):
			var q0: Vector3 = pts[si]
			var q1: Vector3 = pts[si + 1]
			var d: Vector3 = (q1 - q0).normalized()
			var s1: Vector3 = d.cross(Vector3.UP if absf(d.y) < 0.9 else Vector3.RIGHT).normalized() * half_w
			var s2: Vector3 = d.cross(s1).normalized() * half_w
			for sv in [s1, s2]:
				st.add_vertex(q0 - sv)
				st.add_vertex(q0 + sv)
				st.add_vertex(q1 + sv)
				st.add_vertex(q0 - sv)
				st.add_vertex(q1 + sv)
				st.add_vertex(q1 - sv)
	return st.commit()


static func build_torn_wing_stump(side: float, stump_scale: float, is_droid: bool = false, is_cockpit_ext: bool = false, layer_mask: int = 1) -> Node3D:
	_ensure_stump_materials()
	var s_dir: float = 1.0 if side >= 0.0 else -1.0
	var sc: float = maxf(0.45, stump_scale)
	var root := Node3D.new()
	root.name = "WingRipStump"

	var bulkhead_mi := MeshInstance3D.new()
	bulkhead_mi.name = "TornBulkheadSpars"
	bulkhead_mi.mesh = _build_torn_bulkhead_mesh(s_dir, sc)
	bulkhead_mi.material_override = _stump_metal_mat
	bulkhead_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	bulkhead_mi.layers = layer_mask
	root.add_child(bulkhead_mi)

	var lip_mi := MeshInstance3D.new()
	lip_mi.name = "MoltenShearLip"
	lip_mi.mesh = _build_molten_fracture_lip_mesh(s_dir, sc)
	lip_mi.material_override = _stump_molten_mat.duplicate()
	lip_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	lip_mi.layers = layer_mask
	root.add_child(lip_mi)

	var pipes_mi := MeshInstance3D.new()
	pipes_mi.name = "SeveredConduits"
	pipes_mi.mesh = _build_curved_conduits_mesh(s_dir, sc)
	pipes_mi.material_override = _stump_pipe_mat
	pipes_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	pipes_mi.layers = layer_mask
	root.add_child(pipes_mi)

	var fire_mi := MeshInstance3D.new()
	fire_mi.name = "SlipstreamFirePlume"
	fire_mi.mesh = _build_fire_plume_mesh(s_dir, sc)
	fire_mi.material_override = (_stump_fire_droid_mat if is_droid else _stump_fire_mat).duplicate()
	fire_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	fire_mi.layers = layer_mask
	root.add_child(fire_mi)

	var arc_mi := MeshInstance3D.new()
	arc_mi.name = "ShortCircuitArcs"
	arc_mi.mesh = _build_jagged_arc_mesh(sc, 6, 0.92)
	arc_mi.position = Vector3(s_dir * sc * 0.45, 0.0, sc * 0.12)
	arc_mi.material_override = _stump_arc_mat
	arc_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_mi.layers = layer_mask
	root.add_child(arc_mi)

	var fl_light := OmniLight3D.new()
	fl_light.name = "StumpFireLight"
	fl_light.light_color = Color(0.32, 0.88, 1.0) if is_droid else Color(1.0, 0.46, 0.12)
	fl_light.light_energy = 2.6 if is_cockpit_ext else 4.2
	fl_light.omni_range = maxf(6.5, sc * 7.5)
	fl_light.shadow_enabled = false
	fl_light.light_volumetric_fog_energy = 0.0
	fl_light.light_cull_mask = layer_mask
	fl_light.position = Vector3(s_dir * sc * 0.55, sc * 0.12, sc * 0.25)
	root.add_child(fl_light)

	root.set_meta("fire_mi", fire_mi)
	root.set_meta("arc_mi", arc_mi)
	root.set_meta("lip_mi", lip_mi)
	root.set_meta("fire_light", fl_light)
	root.set_meta("base_light_e", fl_light.light_energy)
	return root


static func update_stump_fx(stump: Node3D, t_elapsed: float, speed_frac: float, cool_frac: float = 0.0) -> void:
	if stump == null or not is_instance_valid(stump):
		return
	var fire_mi := stump.get_meta("fire_mi") as MeshInstance3D if stump.has_meta("fire_mi") else null
	if fire_mi != null and is_instance_valid(fire_mi):
		var flick: float = 0.86 + 0.28 * sin(t_elapsed * 29.0) + 0.14 * cos(t_elapsed * 47.0)
		fire_mi.scale = Vector3(0.92 + 0.16 * sin(t_elapsed * 23.0), flick, 0.82 + clampf(speed_frac, 0.2, 1.4) * 0.55)
		if fire_mi.material_override is ShaderMaterial:
			(fire_mi.material_override as ShaderMaterial).set_shader_parameter("speed_k", clampf(speed_frac, 0.3, 1.6))
	var arc_mi := stump.get_meta("arc_mi") as MeshInstance3D if stump.has_meta("arc_mi") else null
	if arc_mi != null and is_instance_valid(arc_mi):
		var burst_on: bool = sin(t_elapsed * 19.0) + cos(t_elapsed * 31.0) > 0.35
		arc_mi.visible = burst_on
		if burst_on:
			arc_mi.rotation = Vector3(t_elapsed * 14.0, t_elapsed * 19.0, -t_elapsed * 11.0)
			arc_mi.scale = Vector3.ONE * (0.78 + 0.45 * absf(sin(t_elapsed * 43.0)))
	var lip_mi := stump.get_meta("lip_mi") as MeshInstance3D if stump.has_meta("lip_mi") else null
	if lip_mi != null and is_instance_valid(lip_mi) and lip_mi.material_override is ShaderMaterial:
		(lip_mi.material_override as ShaderMaterial).set_shader_parameter("heat_k", lerpf(1.25, 0.52, clampf(cool_frac, 0.0, 1.0)))
	var fl := stump.get_meta("fire_light") as OmniLight3D if stump.has_meta("fire_light") else null
	if fl != null and is_instance_valid(fl):
		var base_e: float = float(stump.get_meta("base_light_e")) if stump.has_meta("base_light_e") else 3.5
		fl.light_energy = base_e * (0.72 + 0.48 * absf(sin(t_elapsed * 27.0 + 0.6)))


static func build_ion_stun_arc_halo(extent: float, layer_mask: int = 1) -> Node3D:
	_ensure_stump_materials()
	var root := Node3D.new()
	root.name = "PlayerIonArcHalo"
	var sc: float = maxf(1.8, extent * 0.44)
	var arc_mi := MeshInstance3D.new()
	arc_mi.name = "IonArcBolts"
	arc_mi.mesh = _build_jagged_arc_mesh(sc, 10, 1.18)
	arc_mi.material_override = _stump_arc_mat
	arc_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_mi.layers = layer_mask
	root.add_child(arc_mi)

	var arc_mi2 := MeshInstance3D.new()
	arc_mi2.name = "IonArcBoltsOuter"
	arc_mi2.mesh = _build_jagged_arc_mesh(sc * 0.82, 8, 1.32)
	arc_mi2.rotation = Vector3(0.8, 1.4, 0.5)
	arc_mi2.material_override = _stump_arc_mat
	arc_mi2.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_mi2.layers = layer_mask
	root.add_child(arc_mi2)

	var ol := OmniLight3D.new()
	ol.name = "IonArcLight"
	ol.light_color = Color(0.28, 0.88, 1.0)
	ol.light_energy = 4.2
	ol.omni_range = maxf(16.0, extent * 2.4)
	ol.shadow_enabled = false
	ol.light_volumetric_fog_energy = 0.0
	ol.light_cull_mask = layer_mask
	root.add_child(ol)

	root.set_meta("arc1", arc_mi)
	root.set_meta("arc2", arc_mi2)
	root.set_meta("light", ol)
	return root


static func update_ion_stun_arc_halo(halo: Node3D, t_rem: float) -> void:
	if halo == null or not is_instance_valid(halo):
		return
	var a1 := halo.get_meta("arc1") as MeshInstance3D if halo.has_meta("arc1") else null
	var a2 := halo.get_meta("arc2") as MeshInstance3D if halo.has_meta("arc2") else null
	var ol := halo.get_meta("light") as OmniLight3D if halo.has_meta("light") else null
	var env: float = clampf(t_rem / 0.35, 0.0, 1.0)
	if a1 != null and is_instance_valid(a1):
		a1.rotation = Vector3(t_rem * 9.5, t_rem * 14.2, -t_rem * 8.4)
		a1.scale = Vector3.ONE * ((0.82 + 0.34 * absf(sin(t_rem * 38.0))) * env)
	if a2 != null and is_instance_valid(a2):
		a2.rotation = Vector3(-t_rem * 12.1, t_rem * 7.8, t_rem * 13.5)
		a2.scale = Vector3.ONE * ((0.88 + 0.28 * absf(cos(t_rem * 44.0))) * env)
	if ol != null and is_instance_valid(ol):
		ol.light_energy = (2.0 + 3.6 * absf(sin(t_rem * 42.0))) * env
