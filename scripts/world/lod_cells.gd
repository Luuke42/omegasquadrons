extends RefCounted
# Levels of detail for big instance fields: forests, boulders, trench parts, asteroid gravel.
#
# One MultiMesh with a map-sized box is always drawn completely: every triangle, also behind the
# camera, and again for each of the four shadow splits. split() turns it into compact groups that are
# culled on their own and pick their own level of detail. with_lods() and with_hard_lods() build the
# levels. Every level stores how far it differs from the full mesh, and the engine switches as soon as
# that is less than one pixel, so the picture stays the same.
# Strictly 7-bit ASCII. No autoloads, because class_name scripts preload this file.

# Small groups cull better, big groups need fewer draw calls
const GROUP_TRIS: int = 90000
const GROUP_TRIS_MOBILE: int = 180000
const GROUP_MIN: int = 6
const GROUP_MAX: int = 64

# The engine's error also counts turned normals and colors. Measured on the rocks, trunks and trees
# of this game, the surface itself moves at most a third of it.
const ENGINE_ERROR_SCALE: float = 0.3

# Allowed error of the kit part levels, as a share of the model size
const HARD_STEPS: Array[float] = [0.012, 0.03, 0.08]

# Loose parts with at most this many triangles count as leaves
const LEAF_TRIS: int = 8


# The first group stays in mmi, the others become its children. Returns the number of groups.
static func split(mmi: MultiMeshInstance3D, is_mobile: bool = false) -> int:
	var src: MultiMesh = mmi.multimesh
	if src == null or src.mesh == null or src.instance_count < 1:
		return 0
	var xfs: Array[Transform3D] = []
	for i in range(src.instance_count):
		xfs.append(src.get_instance_transform(i))
	var budget: int = GROUP_TRIS_MOBILE if is_mobile else GROUP_TRIS
	var per_group: int = clampi(roundi(float(budget) / float(_triangle_count(src.mesh))), GROUP_MIN, GROUP_MAX)
	var groups: Array[PackedInt32Array] = _group_by_place(xfs, per_group)
	for g in range(groups.size()):
		var ids: PackedInt32Array = groups[g]
		var mm := MultiMesh.new()
		mm.transform_format = src.transform_format
		mm.use_colors = src.use_colors
		mm.use_custom_data = src.use_custom_data
		mm.mesh = src.mesh
		mm.instance_count = ids.size()
		var biggest: float = 0.0
		for k in range(ids.size()):
			var xf: Transform3D = xfs[ids[k]]
			mm.set_instance_transform(k, xf)
			if src.use_colors:
				mm.set_instance_color(k, src.get_instance_color(ids[k]))
			if src.use_custom_data:
				mm.set_instance_custom_data(k, src.get_instance_custom_data(ids[k]))
			biggest = maxf(biggest, maxf(xf.basis.x.length(), maxf(xf.basis.y.length(), xf.basis.z.length())))
		var node: MultiMeshInstance3D = mmi
		if g > 0:
			node = MultiMeshInstance3D.new()
			# Same name as the field, because the collision baker decides by name
			node.name = "%s_%d" % [mmi.name, g]
			node.material_override = mmi.material_override
			node.cast_shadow = mmi.cast_shadow
			node.layers = mmi.layers
		node.multimesh = mm
		node.custom_aabb = AABB()
		# The engine does not see the scale of the single instances
		node.lod_bias = biggest
		if g > 0:
			mmi.add_child(node)
	return groups.size()


# Halves the field across its longest side until every group is small enough.
static func _group_by_place(xfs: Array[Transform3D], per_group: int) -> Array[PackedInt32Array]:
	var done: Array[PackedInt32Array] = []
	var todo: Array[PackedInt32Array] = [PackedInt32Array(range(xfs.size()))]
	while not todo.is_empty():
		var ids: PackedInt32Array = todo.pop_back()
		if ids.size() <= per_group:
			done.append(ids)
			continue
		var box := AABB(xfs[ids[0]].origin, Vector3.ZERO)
		for i in ids:
			box = box.expand(xfs[i].origin)
		var axis: int = box.get_longest_axis_index()
		var order: Array = Array(ids)
		order.sort_custom(func(a: int, b: int) -> bool: return xfs[a].origin[axis] < xfs[b].origin[axis])
		var half: int = order.size() >> 1
		todo.append(PackedInt32Array(order.slice(0, half)))
		todo.append(PackedInt32Array(order.slice(half)))
	return done


static func _triangle_count(mesh: Mesh) -> int:
	var am := mesh as ArrayMesh
	if am == null:
		return 12
	var corners: int = 0
	for s in range(am.get_surface_count()):
		var indexed: int = am.surface_get_array_index_len(s)
		corners += indexed if indexed > 0 else am.surface_get_array_len(s)
	return maxi(1, roundi(float(corners) / 3.0))


# For fields that use one material_override anyway: all surfaces in one draw call.
static func one_surface(mesh: Mesh) -> ArrayMesh:
	var st := SurfaceTool.new()
	for s in range(mesh.get_surface_count()):
		st.append_from(mesh, s, Transform3D.IDENTITY)
	return st.commit()


# Rocks, trunks and trees: the engine's own simplifier, as for imported models. A level that keeps less
# than min_area of the surface is left out, otherwise crowns turn bald in the distance.
static func with_lods(mesh: Mesh, min_area: float = 0.7) -> Mesh:
	var src := mesh as ArrayMesh
	if src == null or src.get_surface_count() == 0:
		return mesh
	var im: ImporterMesh = ImporterMesh.from_mesh(src)
	im.generate_lods(25.0, 60.0, [])
	var out := ArrayMesh.new()
	for s in range(src.get_surface_count()):
		var arrays: Array = im.get_surface_arrays(s)
		var levels: Dictionary = {}
		if arrays[Mesh.ARRAY_INDEX] != null:
			var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			levels = _leaf_levels(verts, idx)
			if levels.is_empty():
				var full_area: float = _area(verts, idx)
				for l in range(im.get_surface_lod_count(s)):
					var simpler: PackedInt32Array = im.get_surface_lod_indices(s, l)
					if _area(verts, simpler) < min_area * full_area:
						break
					levels[im.get_surface_lod_size(s, l) * ENGINE_ERROR_SCALE] = simpler
		_add_surface(out, src, s, arrays, levels)
	return out


# Beveled boxes and plates: the engine's simplifier keeps every bevel because the normals turn there.
# Here a level leaves out bevel strips and whole parts that are thinner than the allowed error.
static func with_hard_lods(mesh: Mesh) -> Mesh:
	var src := mesh as ArrayMesh
	if src == null or src.get_surface_count() == 0:
		return mesh
	var out := ArrayMesh.new()
	for s in range(src.get_surface_count()):
		var arrays: Array = src.surface_get_arrays(s)
		var levels: Dictionary = {}
		if arrays[Mesh.ARRAY_INDEX] != null:
			levels = _hard_levels(arrays[Mesh.ARRAY_VERTEX], arrays[Mesh.ARRAY_INDEX], src.get_aabb().get_longest_axis_size())
		_add_surface(out, src, s, arrays, levels)
	return out


static func _add_surface(out: ArrayMesh, src: ArrayMesh, s: int, arrays: Array, levels: Dictionary) -> void:
	out.add_surface_from_arrays(src.surface_get_primitive_type(s), arrays, [], levels)
	out.surface_set_material(out.get_surface_count() - 1, src.surface_get_material(s))


static func _hard_levels(verts: PackedVector3Array, idx: PackedInt32Array, model_size: float) -> Dictionary:
	# Per triangle: area and height above its longest edge
	var areas := PackedFloat32Array()
	var heights := PackedFloat32Array()
	for t in range(0, idx.size(), 3):
		var a: Vector3 = verts[idx[t]]
		var b: Vector3 = verts[idx[t + 1]]
		var c: Vector3 = verts[idx[t + 2]]
		var twice: float = (b - a).cross(c - a).length()
		areas.append(twice * 0.5)
		heights.append(twice / maxf(0.000001, maxf(a.distance_to(b), maxf(b.distance_to(c), c.distance_to(a)))))
	var parts: Array = _loose_parts(verts, idx)
	var kept: Array = parts.duplicate()
	var levels: Dictionary = {}
	var last: int = idx.size()
	for step in HARD_STEPS:
		var allowed: float = step * model_size
		var out := PackedInt32Array()
		for p in range(parts.size()):
			var tris: Array = parts[p]
			var sides: Array = _part_sides(verts, idx, tris)
			if float(sides[1]) < allowed:
				kept[p] = []
			else:
				var wide: Array = []
				var wide_area: float = 0.0
				var full_area: float = 0.0
				for t in tris:
					full_area += areas[t]
					if heights[t] >= allowed:
						wide.append(t)
						wide_area += areas[t]
				# Round pipes consist of narrow strips only: they stay as they are until they are too thin
				if wide_area >= 0.7 * full_area and wide.size() < (kept[p] as Array).size():
					kept[p] = wide
			for t in kept[p]:
				out.append(idx[t * 3])
				out.append(idx[t * 3 + 1])
				out.append(idx[t * 3 + 2])
		if not out.is_empty() and out.size() < last:
			levels[allowed] = out
			last = out.size()
	return levels


# Palm fronds are hundreds of loose leaflets, and the engine's simplifier drops them one by one.
# Here every leaflet stays: first drawn with two triangles and without the thin stems, then with one.
# Returns nothing if the surface is not made of leaves.
static func _leaf_levels(verts: PackedVector3Array, idx: PackedInt32Array) -> Dictionary:
	var leaves: Array = []
	var leaf_tris: int = 0
	for part in _loose_parts(verts, idx):
		if (part as Array).size() <= LEAF_TRIS:
			leaves.append(part)
			leaf_tris += (part as Array).size()
	if leaf_tris * 6 < idx.size() or leaf_tris <= leaves.size() * 2:
		return {}
	var two := PackedInt32Array()
	var one := PackedInt32Array()
	var lengths: float = 0.0
	for leaf in leaves:
		lengths += float(_part_sides(verts, idx, leaf)[2])
		var redrawn: PackedInt32Array = _redraw_leaf(verts, idx, leaf)
		one.append_array(redrawn.slice(0, 3))
		two.append_array(redrawn)
	var leaf_length: float = lengths / float(leaves.size())
	return {0.2 * leaf_length: two, 0.5 * leaf_length: one}


# Biggest triangle between the corners of the leaf, plus the corner that adds most to it.
static func _redraw_leaf(verts: PackedVector3Array, idx: PackedInt32Array, tris: Array) -> PackedInt32Array:
	var corners: Dictionary = {}
	var facing := Vector3.ZERO
	for t in tris:
		for k in range(3):
			corners[verts[idx[t * 3 + k]]] = idx[t * 3 + k]
		var o: Vector3 = verts[idx[t * 3]]
		facing += (verts[idx[t * 3 + 1]] - o).cross(verts[idx[t * 3 + 2]] - o)
	var ids: Array = corners.values()
	var best := PackedInt32Array([idx[tris[0] * 3], idx[tris[0] * 3 + 1], idx[tris[0] * 3 + 2]])
	var best_size: float = 0.0
	for i in range(ids.size()):
		for j in range(i + 1, ids.size()):
			for k in range(j + 1, ids.size()):
				var face: Vector3 = (verts[ids[j]] - verts[ids[i]]).cross(verts[ids[k]] - verts[ids[i]])
				if face.length() > best_size:
					best_size = face.length()
					best = PackedInt32Array([ids[i], ids[j], ids[k]] if face.dot(facing) >= 0.0 else [ids[i], ids[k], ids[j]])
	var extra := PackedInt32Array()
	var extra_size: float = 0.12 * best_size
	for q in ids:
		if best.has(q):
			continue
		for e in range(3):
			var from: int = best[e]
			var to: int = best[(e + 1) % 3]
			var face: Vector3 = (verts[to] - verts[q]).cross(verts[from] - verts[q])
			if face.dot(facing) > 0.0 and face.length() > extra_size:
				extra_size = face.length()
				extra = PackedInt32Array([q, to, from])
	best.append_array(extra)
	return best


# Triangle numbers of every connected part. Vertices at the same place belong together, also when
# their normals or texture coordinates differ.
static func _loose_parts(verts: PackedVector3Array, idx: PackedInt32Array) -> Array:
	var box := AABB(verts[0], Vector3.ZERO)
	for v in verts:
		box = box.expand(v)
	var grain: Vector3 = Vector3.ONE * maxf(0.0001 * box.get_longest_axis_size(), 0.000001)
	var place_of: Dictionary = {}
	var place := PackedInt32Array()
	for v in verts:
		var spot: Vector3 = v.snapped(grain)
		if not place_of.has(spot):
			place_of[spot] = place_of.size()
		place.append(place_of[spot])
	var up := PackedInt32Array(range(place_of.size()))
	for t in range(0, idx.size(), 3):
		var first: int = place[idx[t]]
		while up[first] != first:
			up[first] = up[up[first]]
			first = up[first]
		for k in range(1, 3):
			var other: int = place[idx[t + k]]
			while up[other] != other:
				up[other] = up[up[other]]
				other = up[other]
			up[other] = first
	var parts: Dictionary = {}
	for t in range(0, idx.size(), 3):
		var top: int = place[idx[t]]
		while up[top] != top:
			top = up[top]
		if not parts.has(top):
			parts[top] = []
		(parts[top] as Array).append(int(t / 3.0))
	return parts.values()


# Box sides of a part, shortest first. The middle one tells how wide the part looks at least.
static func _part_sides(verts: PackedVector3Array, idx: PackedInt32Array, tris: Array) -> Array:
	var box := AABB(verts[idx[tris[0] * 3]], Vector3.ZERO)
	for t in tris:
		for k in range(3):
			box = box.expand(verts[idx[t * 3 + k]])
	var sides: Array = [box.size.x, box.size.y, box.size.z]
	sides.sort()
	return sides


static func _area(verts: PackedVector3Array, idx: PackedInt32Array) -> float:
	var twice: float = 0.0
	for t in range(0, idx.size(), 3):
		var a: Vector3 = verts[idx[t]]
		twice += (verts[idx[t + 1]] - a).cross(verts[idx[t + 2]] - a).length()
	return twice * 0.5
