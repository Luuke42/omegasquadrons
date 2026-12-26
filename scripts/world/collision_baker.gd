class_name CollisionBaker
extends RefCounted

# Exact 3D mesh collision baker & swept anti-tunneling collision resolver (v0.16.1).
# Builds StaticBody3D / AnimatableBody3D trimesh and MultiMesh primitive colliders on
# collision layer 2 while filtering out skyboxes, clouds, fog, ocean, foliage & VFX.
# Shares ConcavePolygonShape3D resources via WeakRef per Mesh for fast loads and low RAM.
# Strictly 7-bit ASCII.

const NON_SOLID_TOKENS: Array[String] = [
	"skybox",
	"headlightcone",
	"cloud",
	"fog",
	"smoke",
	"plume",
	"engine",
	"shield",
	"forcefield",
	"water",
	"ocean",
	"rain",
	"foliage",
	"palm",
	"grass",
	"spray",
	"lightning",
	"laser",
	"starlines",
	"explosion",
	"beam",
	"flare",
	"glow",
	"spark",
	"debris",
	"wake",
	"trail",
	"sandstorm",
	"dust",
	"atmo",
	"superlaser",
	"hyperspace",
	"aurora",
	"lens",
	"bolt",
	"missile",
	"mist",
	"fireball",
	"fern",
	"perchedvulture",
	"standingvulture",
	"herowingman",
	"flakstreak",
	"searchlight",
	"thornforest",
	"violetspines",
	"geodynamic",
	"godray",
	"slipstream",
	"corona",
	"chevron",
	"beacon",
	"squall",
	"skylight",
	"skydome",
	"horizonveil",
	"junglecanopy",
	"sandveil",
]

const SKIPPED_SCRIPT_FILES: Array[String] = [
	"player_starfighter.gd",
	"ai_squadron.gd",
	"space_vfx.gd",
	"starship_crash_fx.gd",
	"water_lightning_fx.gd",
	"atmosphere_transition.gd",
	"vulture_perch_controller.gd",
	"hyperspace_arrival.gd",
	"cockpit_lens_fx.gd",
	"wingtip_trails.gd",
	"vr_cockpit_rig.gd",
	"scarif_walker.gd",
	"tx130_tank.gd",
	"turbo_tank_juggernaut.gd",
	"realworld_terrain.gd",
	"narkina5_director.gd",
	"sinta_glacier_director.gd",
	"battle_outro_director.gd",
	"scarif_surface_overhaul.gd",
	"jakku_director.gd",
]

const MAX_SWEEP_DIST_SQ: float = 260.0 * 260.0

static var _trimesh_cache: Dictionary = {}
static var _sphere_pool: Dictionary = {}
static var defer_active: bool = false
static var defer_queue: Array[Dictionary] = []

static func _script_file_of(node: Node) -> String:
	var scr: Script = node.get_script() as Script
	if scr == null:
		return ""
	return scr.resource_path.get_file().to_lower()

static func is_non_solid_node(node: Node) -> bool:
	if node == null:
		return true
	if node is GPUParticles3D or node is CPUParticles3D or node is Light3D or node is Camera3D or node is CanvasLayer or node is AudioStreamPlayer or node is AudioStreamPlayer3D:
		return true
	var sfile: String = _script_file_of(node)
	if not sfile.is_empty() and sfile in SKIPPED_SCRIPT_FILES:
		return true

	var lo: String = String(node.name).to_lower()
	if lo.is_empty():
		return false

	# Always skip skybox backdrops & explicit VFX volumes first.
	if ("skybox" in lo) or ("groundmist" in lo) or ("groundfog" in lo) or ("sandstorm" in lo) or ("shieldmembrane" in lo) or ("clouddeck" in lo) or ("ocean" in lo) or ("water" in lo) or ("smokeplume" in lo) or ("contrail" in lo):
		return true

	# Structural solid-geometry whitelists whose names happen to contain VFX substrings
	# (e.g. "rain" inside "Terrain", "wreck" inside "wreckage").
	if ("terrain" in lo) or ("canyon" in lo) or ("mesa" in lo) or ("dune" in lo) or ("trench" in lo) or ("citadel" in lo) or ("inflictor" in lo) or ("ravager" in lo) or ("wreck" in lo) or ("spire" in lo) or ("industrial" in lo) or ("bunker" in lo) or ("hangar" in lo) or ("ruin" in lo) or ("archipelago" in lo):
		return false
	if ("cloudcity" in lo) or ("cloud_city" in lo):
		return false
	if (("shield-gate" in lo) or ("shield_gate" in lo) or ("shieldgen" in lo) or ("shield_gen" in lo)) and not ("membrane" in lo) and not ("barrier" in lo) and not ("shell" in lo):
		return false
	if ("turbolasertower" in lo) or ("turbolaser_turret" in lo):
		return false
	if ("_debris_lod" in lo) or ("debris_aft" in lo) or ("debris_bow" in lo) or ("debris_mid" in lo) or ("debris_tower" in lo) or ("bridge_debris" in lo) or ("stern_debris" in lo) or ("hull_debris" in lo) or ("bow_debris" in lo):
		return false
	if ("lucrehulk_engine" in lo) or ("venatorengines" in lo) or ("engine_lod" in lo):
		return false
	if "winglower" in lo:
		return false
	if ("missile_frigate" in lo) or ("missilefrigate" in lo):
		return false

	for tok in NON_SOLID_TOKENS:
		if tok in lo:
			return true
	return false

static func _is_vfx_material(mat: Material) -> bool:
	if mat == null:
		return false
	if mat is ShaderMaterial:
		var sm := mat as ShaderMaterial
		if sm.shader == null:
			return false
		var code_lo: String = sm.shader.code.to_lower()
		if ("depth_draw_never" in code_lo) or ("blend_add" in code_lo) or ("unshaded" in code_lo):
			return true
		if ("wave_h(" in code_lo) or ("storm_h(" in code_lo):
			return true
		return false
	if mat is StandardMaterial3D:
		var std := mat as StandardMaterial3D
		if std.blend_mode == BaseMaterial3D.BLEND_MODE_ADD:
			return true
		if std.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
			return true
		if std.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED and std.depth_draw_mode == BaseMaterial3D.DEPTH_DRAW_DISABLED:
			return true
	return false

static func is_non_solid_mesh(mi: MeshInstance3D) -> bool:
	if mi == null or mi.mesh == null or not mi.visible:
		return true
	if mi.mesh is ImmediateMesh:
		return true
	if is_non_solid_node(mi):
		return true
	if mi.material_override != null:
		return _is_vfx_material(mi.material_override)
	var sc: int = mi.mesh.get_surface_count()
	if sc <= 0:
		return true
	for s in range(sc):
		if not _is_vfx_material(mi.get_active_material(s)):
			return false
	return true

static func _is_non_solid_multimesh(mmi: MultiMeshInstance3D) -> bool:
	if mmi == null or not mmi.visible or mmi.multimesh == null or mmi.multimesh.mesh == null:
		return true
	if mmi.multimesh.instance_count <= 0:
		return true
	if is_non_solid_node(mmi):
		return true
	if mmi.material_override != null:
		return _is_vfx_material(mmi.material_override)
	var mm_mesh: Mesh = mmi.multimesh.mesh
	var sc: int = mm_mesh.get_surface_count()
	if sc <= 0:
		return true
	for s in range(sc):
		if not _is_vfx_material(mm_mesh.surface_get_material(s)):
			return false
	return true

static func _get_world_scale_vec(node: Node3D, root: Node3D) -> Vector3:
	if node.is_inside_tree():
		var b := node.global_transform.basis
		return Vector3(b.x.length(), b.y.length(), b.z.length())
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		if cur == root:
			break
		cur = cur.get_parent()
	return Vector3(xf.basis.x.length(), xf.basis.y.length(), xf.basis.z.length())

static func _get_or_create_trimesh(mesh: Mesh) -> ConcavePolygonShape3D:
	if mesh == null:
		return null
	var mid: int = mesh.get_instance_id()
	if _trimesh_cache.has(mid):
		var entry: Dictionary = _trimesh_cache[mid]
		var m_wr: WeakRef = entry.get("mesh_wr")
		var s_wr: WeakRef = entry.get("shape_wr")
		if m_wr != null and s_wr != null and m_wr.get_ref() == mesh:
			var cached := s_wr.get_ref() as ConcavePolygonShape3D
			if cached != null:
				return cached
		_trimesh_cache.erase(mid)

	var shape := mesh.create_trimesh_shape()
	if shape == null or shape.get_faces().is_empty():
		return null
	shape.backface_collision = true

	if _trimesh_cache.size() > 512:
		var stale_keys: Array = []
		for k in _trimesh_cache.keys():
			var e: Dictionary = _trimesh_cache[k]
			var sw: WeakRef = e.get("shape_wr")
			if sw == null or sw.get_ref() == null:
				stale_keys.append(k)
		for k in stale_keys:
			_trimesh_cache.erase(k)

	_trimesh_cache[mid] = {
		"mesh_wr": weakref(mesh),
		"shape_wr": weakref(shape),
	}
	return shape

static func attach_mesh_colliders(root: Node3D, layer_mask: int = 2, dynamic_body: bool = false, min_extent: float = 2.5) -> Array[Node3D]:
	var created: Array[Node3D] = []
	if root == null or not is_instance_valid(root):
		return created
	if defer_active:
		defer_queue.append_array(collect_bake_jobs(root, layer_mask, dynamic_body, min_extent))
		return created

	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null or not is_instance_valid(cur):
			continue
		if cur != root and _script_file_of(cur) == "capital_ship.gd":
			continue
		if is_non_solid_node(cur):
			continue
		if not (cur is MeshInstance3D) and cur.get_node_or_null("SolidCollider") != null:
			continue

		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if not is_non_solid_mesh(mi) and mi.get_node_or_null("SolidCollider") == null:
				var aabb: AABB = mi.mesh.get_aabb()
				var sc: Vector3 = _get_world_scale_vec(mi, root)
				var max_ext: float = maxf(aabb.size.x * sc.x, maxf(aabb.size.y * sc.y, aabb.size.z * sc.z))
				if max_ext >= min_extent:
					var shape := _get_or_create_trimesh(mi.mesh)
					if shape != null:
						var body: PhysicsBody3D = AnimatableBody3D.new() if dynamic_body else StaticBody3D.new()
						body.name = "SolidCollider"
						body.collision_layer = layer_mask
						body.collision_mask = 0
						if dynamic_body:
							(body as AnimatableBody3D).sync_to_physics = false
						var cs := CollisionShape3D.new()
						cs.name = "MeshShape"
						cs.shape = shape
						body.add_child(cs)
						mi.add_child(body)
						created.append(body)

		elif cur is MultiMeshInstance3D:
			var mmi := cur as MultiMeshInstance3D
			if not _is_non_solid_multimesh(mmi) and mmi.get_node_or_null("SolidCollider") == null:
				var mm_body := _build_multimesh_body(mmi, root, layer_mask, dynamic_body, min_extent)
				if mm_body != null:
					mmi.add_child(mm_body)
					created.append(mm_body)

		for ch in cur.get_children():
			if ch is PhysicsBody3D and ch.name == "SolidCollider":
				continue
			stack.append(ch)

	return created

static func collect_bake_jobs(root: Node3D, layer_mask: int = 2, dynamic_body: bool = false, min_extent: float = 2.5, include_capitals: bool = false) -> Array[Dictionary]:
	var jobs: Array[Dictionary] = []
	if root == null or not is_instance_valid(root):
		return jobs

	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null or not is_instance_valid(cur):
			continue
		if not include_capitals and cur != root and _script_file_of(cur) == "capital_ship.gd":
			continue
		if is_non_solid_node(cur):
			continue

		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if not is_non_solid_mesh(mi) and mi.get_node_or_null("SolidCollider") == null:
				jobs.append({
					"kind": "mesh",
					"node": mi,
					"root": root,
					"layer_mask": layer_mask,
					"dynamic_body": dynamic_body,
					"min_extent": min_extent,
				})
		elif cur is MultiMeshInstance3D:
			var mmi := cur as MultiMeshInstance3D
			if not _is_non_solid_multimesh(mmi) and mmi.get_node_or_null("SolidCollider") == null:
				jobs.append({
					"kind": "multimesh",
					"node": mmi,
					"root": root,
					"layer_mask": layer_mask,
					"dynamic_body": dynamic_body,
					"min_extent": min_extent,
				})

		for ch in cur.get_children():
			if ch is PhysicsBody3D and ch.name == "SolidCollider":
				continue
			stack.append(ch)

	return jobs

static func process_bake_jobs(jobs: Array[Dictionary], budget_usec: int = 3500) -> int:
	if jobs.is_empty():
		return 0
	var t0: int = Time.get_ticks_usec()
	var baked: int = 0
	var cursor: int = 0
	var total: int = jobs.size()
	while cursor < total:
		var job: Dictionary = jobs[cursor]
		cursor += 1
		var raw_root: Variant = job.get("root", null)
		if not is_instance_valid(raw_root) or not (raw_root is Node3D):
			continue
		var root_n: Node3D = raw_root as Node3D
		var layer_mask: int = int(job.get("layer_mask", 2))
		var dynamic_body: bool = bool(job.get("dynamic_body", false))
		var min_extent: float = float(job.get("min_extent", 2.5))
		var kind: String = str(job.get("kind", "mesh"))
		if kind == "mesh":
			var raw_mi: Variant = job.get("node", null)
			if not is_instance_valid(raw_mi) or not (raw_mi is MeshInstance3D):
				continue
			var mi: MeshInstance3D = raw_mi as MeshInstance3D
			if mi.mesh == null or mi.get_node_or_null("SolidCollider") != null:
				continue
			var aabb: AABB = mi.mesh.get_aabb()
			var sc: Vector3 = _get_world_scale_vec(mi, root_n)
			var max_ext: float = maxf(aabb.size.x * sc.x, maxf(aabb.size.y * sc.y, aabb.size.z * sc.z))
			if max_ext >= min_extent:
				var shape := _get_or_create_trimesh(mi.mesh)
				if shape != null:
					var body: PhysicsBody3D = AnimatableBody3D.new() if dynamic_body else StaticBody3D.new()
					body.name = "SolidCollider"
					body.collision_layer = layer_mask
					body.collision_mask = 0
					if dynamic_body:
						(body as AnimatableBody3D).sync_to_physics = false
					var cs := CollisionShape3D.new()
					cs.name = "MeshShape"
					cs.shape = shape
					body.add_child(cs)
					mi.add_child(body)
					baked += 1
		elif kind == "multimesh":
			var raw_mmi: Variant = job.get("node", null)
			if not is_instance_valid(raw_mmi) or not (raw_mmi is MultiMeshInstance3D):
				continue
			var mmi: MultiMeshInstance3D = raw_mmi as MultiMeshInstance3D
			if mmi.get_node_or_null("SolidCollider") != null:
				continue
			var mm_body := _build_multimesh_body(mmi, root_n, layer_mask, dynamic_body, min_extent)
			if mm_body != null:
				mmi.add_child(mm_body)
				baked += 1
		if baked >= 1 and (Time.get_ticks_usec() - t0) >= budget_usec:
			break
	if cursor >= total:
		jobs.clear()
	elif cursor > 0:
		var remain: Array[Dictionary] = jobs.slice(cursor)
		jobs.clear()
		jobs.append_array(remain)
	return baked

static func _build_multimesh_body(mmi: MultiMeshInstance3D, root: Node3D, layer_mask: int, dynamic_body: bool, min_extent: float) -> PhysicsBody3D:
	var mm: MultiMesh = mmi.multimesh
	var base_mesh: Mesh = mm.mesh
	var count: int = mm.visible_instance_count if mm.visible_instance_count >= 0 else mm.instance_count
	if count <= 0:
		return null

	var base_aabb: AABB = base_mesh.get_aabb()
	var local_center: Vector3 = base_aabb.get_center()
	var mmi_sc: Vector3 = _get_world_scale_vec(mmi, root)

	var body: PhysicsBody3D = AnimatableBody3D.new() if dynamic_body else StaticBody3D.new()
	body.name = "SolidCollider"
	body.collision_layer = layer_mask
	body.collision_mask = 0
	if dynamic_body:
		(body as AnimatableBody3D).sync_to_physics = false

	var added := 0
	for i in range(count):
		var xf: Transform3D = mm.get_instance_transform(i)
		var sx: float = xf.basis.x.length()
		var sy: float = xf.basis.y.length()
		var sz: float = xf.basis.z.length()
		if sx < 0.001 or sy < 0.001 or sz < 0.001:
			continue
		var wx: float = base_aabb.size.x * sx * mmi_sc.x
		var wy: float = base_aabb.size.y * sy * mmi_sc.y
		var wz: float = base_aabb.size.z * sz * mmi_sc.z
		if maxf(wx, maxf(wy, wz)) < min_extent:
			continue

		var rot_b: Basis = xf.basis.orthonormalized()
		if rot_b.determinant() < 0.0:
			rot_b.x = -rot_b.x
		var cs_xf := Transform3D(rot_b, xf * local_center)

		var shp: Shape3D = null
		if base_mesh is BoxMesh:
			var bm := base_mesh as BoxMesh
			var bs := BoxShape3D.new()
			bs.size = Vector3(bm.size.x * sx, bm.size.y * sy, bm.size.z * sz)
			shp = bs
		elif base_mesh is CylinderMesh:
			var cm := base_mesh as CylinderMesh
			var cyl := CylinderShape3D.new()
			cyl.radius = maxf(cm.top_radius, cm.bottom_radius) * maxf(sx, sz)
			cyl.height = cm.height * sy
			shp = cyl
		elif base_mesh is SphereMesh:
			var sm := base_mesh as SphereMesh
			if absf(sx - sy) <= 0.05 * sx and absf(sx - sz) <= 0.05 * sx:
				var ss := SphereShape3D.new()
				ss.radius = maxf(sm.radius, sm.height * 0.5) * sx
				shp = ss
			else:
				var bs2 := BoxShape3D.new()
				bs2.size = Vector3(base_aabb.size.x * sx, base_aabb.size.y * sy, base_aabb.size.z * sz)
				shp = bs2
		else:
			var bs3 := BoxShape3D.new()
			bs3.size = Vector3(base_aabb.size.x * sx, base_aabb.size.y * sy, base_aabb.size.z * sz)
			shp = bs3

		var cs := CollisionShape3D.new()
		cs.shape = shp
		cs.transform = cs_xf
		body.add_child(cs)
		added += 1

	if added == 0:
		body.free()
		return null
	return body

static func set_colliders_enabled(root: Node3D, enabled: bool) -> void:
	if root == null or not is_instance_valid(root):
		return
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur == null or not is_instance_valid(cur):
			continue
		if cur is CollisionShape3D:
			(cur as CollisionShape3D).disabled = not enabled
		for ch in cur.get_children():
			stack.append(ch)

static func _get_sweep_sphere(radius: float) -> SphereShape3D:
	var eff_r: float = maxf(0.8, radius)
	var key: int = int(roundf(eff_r * 10.0))
	if _sphere_pool.has(key):
		return _sphere_pool[key] as SphereShape3D
	var sp := SphereShape3D.new()
	sp.radius = float(key) * 0.1
	if _sphere_pool.size() > 64:
		_sphere_pool.clear()
	_sphere_pool[key] = sp
	return sp

static func sweep_player_collision(world: World3D, prev_pos: Vector3, cur_pos: Vector3, radius: float, layer_mask: int = 2, exclude_rids: Array[RID] = []) -> Dictionary:
	var clear_res := {"hit": false, "safe_pos": cur_pos, "normal": Vector3.UP, "collider": null}
	if world == null:
		return clear_res
	var space := world.direct_space_state
	if space == null:
		return clear_res

	var sweep_sp: SphereShape3D = _get_sweep_sphere(radius)
	var eff_r: float = sweep_sp.radius
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = sweep_sp
	q.collision_mask = layer_mask
	q.collide_with_bodies = true
	q.collide_with_areas = false
	if not exclude_rids.is_empty():
		q.exclude = exclude_rids

	var motion: Vector3 = cur_pos - prev_pos
	var motion_len_sq: float = motion.length_squared()
	var do_sweep: bool = motion_len_sq > 0.0001 and motion_len_sq <= MAX_SWEEP_DIST_SQ

	if do_sweep:
		q.transform = Transform3D(Basis.IDENTITY, prev_pos)
		q.motion = motion
		var cast_res: PackedFloat32Array = space.cast_motion(q)
		if cast_res.size() >= 2:
			var safe_f: float = cast_res[0]
			var unsafe_f: float = cast_res[1]
			if unsafe_f < 1.0:
				var hit_origin: Vector3 = prev_pos + motion * unsafe_f
				q.transform = Transform3D(Basis.IDENTITY, hit_origin)
				q.motion = Vector3.ZERO
				var info: Dictionary = space.get_rest_info(q)
				var nrm: Vector3 = Vector3.ZERO
				var col: Object = null
				if not info.is_empty():
					nrm = info.get("normal", Vector3.ZERO) as Vector3
					var cid: int = int(info.get("collider_id", 0))
					if cid != 0:
						col = instance_from_id(cid)
				if nrm.length_squared() < 0.0001:
					var m_dir: Vector3 = motion.normalized()
					var ray_to: Vector3 = prev_pos + motion + m_dir * (eff_r + 1.0)
					var rq := PhysicsRayQueryParameters3D.create(prev_pos, ray_to, layer_mask, exclude_rids)
					rq.collide_with_bodies = true
					rq.collide_with_areas = false
					var rhit: Dictionary = space.intersect_ray(rq)
					if not rhit.is_empty():
						nrm = rhit.get("normal", Vector3.ZERO) as Vector3
						if col == null:
							col = rhit.get("collider", null)
				if nrm.length_squared() < 0.0001:
					nrm = -motion.normalized()
				else:
					nrm = nrm.normalized()
					if unsafe_f > 0.0001 and nrm.dot(motion) > 0.0:
						nrm = -nrm
				var safe_pos: Vector3 = prev_pos + motion * maxf(0.0, safe_f - 0.02)
				if unsafe_f <= 0.0001 and not info.is_empty():
					var pt0: Vector3 = info.get("point", hit_origin) as Vector3
					var pen0: float = clampf(eff_r - (hit_origin - pt0).dot(nrm), 0.0, eff_r * 2.0)
					safe_pos = hit_origin + nrm * pen0
				return {"hit": true, "safe_pos": safe_pos, "normal": nrm, "collider": col}
		# Backup thin-wall raycast sweep prevents single-frame tunneling through double-sided trimeshes at low mobile FPS.
		var m_dir_b: Vector3 = motion.normalized()
		var rq_b := PhysicsRayQueryParameters3D.create(prev_pos, cur_pos + m_dir_b * eff_r, layer_mask, exclude_rids)
		rq_b.collide_with_bodies = true
		rq_b.collide_with_areas = false
		var rhit_b: Dictionary = space.intersect_ray(rq_b)
		if not rhit_b.is_empty():
			var rn_b: Vector3 = (rhit_b.get("normal", -m_dir_b) as Vector3)
			if rn_b.length_squared() < 0.0001:
				rn_b = -m_dir_b
			else:
				rn_b = rn_b.normalized()
				if rn_b.dot(motion) > 0.0:
					rn_b = -rn_b
			var rpt_b: Vector3 = rhit_b.get("position", prev_pos) as Vector3
			return {"hit": true, "safe_pos": rpt_b + rn_b * eff_r, "normal": rn_b, "collider": rhit_b.get("collider", null)}

	# Overlap / grazing fallback at current position (handles tiny motion or moving hulls).
	q.transform = Transform3D(Basis.IDENTITY, cur_pos)
	q.motion = Vector3.ZERO
	var rest: Dictionary = space.get_rest_info(q)
	if not rest.is_empty():
		var rn: Vector3 = rest.get("normal", Vector3.ZERO) as Vector3
		if rn.length_squared() < 0.0001:
			rn = -motion.normalized() if motion_len_sq > 0.0001 else Vector3.UP
		else:
			rn = rn.normalized()
		var rcol: Object = null
		var rcid: int = int(rest.get("collider_id", 0))
		if rcid != 0:
			rcol = instance_from_id(rcid)
		var pt: Vector3 = rest.get("point", cur_pos) as Vector3
		var signed_d: float = (cur_pos - pt).dot(rn)
		var pen: float = clampf(eff_r - signed_d, 0.0, eff_r * 2.0)
		var push_pos: Vector3 = cur_pos + rn * pen
		return {"hit": true, "safe_pos": push_pos, "normal": rn, "collider": rcol}

	return clear_res
