class_name StarshipCrashFX
extends Node3D

# Archetype-specific 3D burning starship crash animations (order42 StarshipCrashSystem parity):
# - tie: high-RPM barrel-roll corkscrew + sheared solar wing panel
# - snub_sfoil: asymmetric snap-roll spiral dive + sheared S-foil blade
# - nacelle_bomber: heavy yaw-banking dive + detached burning engine nacelle
# - razor_interceptor: tight screaming corkscrew drift
# - asymmetric_heavy: slow dramatic listing roll + cascading secondary explosions
# - droid: chaotic multi-axis tumble + crackling blue-white electric sparks
# Strictly 7-bit ASCII.

var _active: Array[Dictionary] = []
var _pieces: Array[Dictionary] = []
var _flame_mat: StandardMaterial3D = null
var _spark_mat: StandardMaterial3D = null
var _debris_mat: StandardMaterial3D = null
var _water_splash_mat: StandardMaterial3D = null
var _water_fx: Node3D = null

func set_water_fx(wfx: Node3D) -> void:
	_water_fx = wfx

static func get_crash_archetype(ship_id: String) -> String:
	var sl := ship_id.to_lower()
	if sl.begins_with("tie") or "fo_tie" in sl or "clawcraft" in sl or "sith_" in sl:
		return "tie"
	if sl.begins_with("xwing") or sl in ["arc170", "z95", "ewing", "v19", "xj_wing"]:
		return "snub_sfoil"
	if sl in ["ywing", "btlb_ywing", "n1"] or "naboo" in sl:
		return "nacelle_bomber"
	if sl.begins_with("awing") or sl in ["vwing", "delta7", "delta7b", "cloud_car", "snowspeeder", "nantex", "aurek"] or sl.begins_with("eta2"):
		return "razor_interceptor"
	if "vulture" in sl or "tridroid" in sl or "hyena" in sl or "cis_" in sl or "belbullab" in sl or "vong" in sl:
		return "droid"
	return "asymmetric_heavy"

func _ensure_mats() -> void:
	if _flame_mat != null:
		return
	_flame_mat = StandardMaterial3D.new()
	_flame_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_flame_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_flame_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_flame_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_flame_mat.albedo_color = Color(1.0, 0.56, 0.14, 0.88)
	_flame_mat.emission_enabled = true
	_flame_mat.emission = Color(1.0, 0.48, 0.10)
	_flame_mat.emission_energy_multiplier = 4.6

	_spark_mat = StandardMaterial3D.new()
	_spark_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_spark_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_spark_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_spark_mat.albedo_color = Color(0.56, 0.90, 1.0, 0.92)
	_spark_mat.emission_enabled = true
	_spark_mat.emission = Color(0.38, 0.84, 1.0)
	_spark_mat.emission_energy_multiplier = 4.8

	_debris_mat = StandardMaterial3D.new()
	_debris_mat.albedo_color = Color(0.22, 0.22, 0.25)
	_debris_mat.roughness = 0.62
	_debris_mat.metallic = 0.68

	_water_splash_mat = StandardMaterial3D.new()
	_water_splash_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_water_splash_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_water_splash_mat.albedo_color = Color(0.84, 0.96, 1.0, 0.72)

func _make_sheared_piece(arch: String, ext: float) -> Node3D:
	var p := Node3D.new()
	var mi := MeshInstance3D.new()
	if arch == "tie":
		var bm := BoxMesh.new()
		bm.size = Vector3(ext * 0.08, ext * 0.76, ext * 0.68)
		mi.mesh = bm
	elif arch == "snub_sfoil":
		var bm := BoxMesh.new()
		bm.size = Vector3(ext * 0.56, ext * 0.06, ext * 0.22)
		mi.mesh = bm
	elif arch == "nacelle_bomber":
		var cm := CylinderMesh.new()
		cm.top_radius = ext * 0.075
		cm.bottom_radius = ext * 0.095
		cm.height = ext * 0.58
		cm.radial_segments = 10
		mi.mesh = cm
		mi.rotation_degrees.x = 90.0
	else:
		var bm := BoxMesh.new()
		bm.size = Vector3(ext * 0.38, ext * 0.07, ext * 0.34)
		mi.mesh = bm
	mi.material_override = _debris_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	p.add_child(mi)

	var fl := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = maxf(0.45, ext * 0.14)
	sm.height = sm.radius * 2.0
	fl.mesh = sm
	fl.material_override = _spark_mat if arch == "droid" else _flame_mat
	fl.position = Vector3(0.0, 0.0, ext * 0.18 if arch == "nacelle_bomber" else 0.0)
	fl.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	p.add_child(fl)
	return p

func _char_wreck_recursive(node: Node) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					if dup.blend_mode == BaseMaterial3D.BLEND_MODE_ADD:
						dup.albedo_color = Color(1.0, 0.42, 0.08, 0.65)
					else:
						dup.albedo_color = dup.albedo_color.darkened(0.68)
						dup.roughness = 0.90
						dup.emission_enabled = true
						dup.emission = Color(1.0, 0.32, 0.06)
						dup.emission_energy_multiplier = 0.55
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_char_wreck_recursive(ch)

func spawn_crash(ship_id: String, world_xf: Transform3D, vel: Vector3, vfx: SpaceVFX, in_space: bool = false, floor_y: float = -135.0, is_water: bool = false, max_life_override: float = -1.0) -> Node3D:
	_ensure_mats()
	var spec := ShipCatalog.get_ship(ship_id)
	var ext: float = float(spec.get("extent", 11.0))
	var arch := get_crash_archetype(ship_id)
	var side: float = 1.0 if randf() > 0.5 else -1.0

	# In space, lightweight TIEs / interceptors / droids immediately disintegrate into blazing sheared fragments
	# instead of leaving an intact-looking ship flying straight (prevents players shooting already-dead targets!).
	if in_space and max_life_override <= 0.0 and arch in ["tie", "razor_interceptor", "droid"]:
		var frag_cnt: int = 2 if SquadronState.is_mobile_mode() else 3
		for fi in range(frag_cnt):
			var piece := _make_sheared_piece(arch, ext * randf_range(0.85, 1.25))
			add_child(piece)
			var f_side: float = 1.0 if (fi % 2 == 0) else -1.0
			var f_dir: Vector3 = (world_xf.basis.x * f_side * randf_range(0.65, 1.15) + world_xf.basis.y * randf_range(-0.65, 0.85) - world_xf.basis.z * randf_range(0.15, 0.65)).normalized()
			piece.global_position = world_xf.origin + f_dir * (ext * 0.28)
			piece.global_basis = world_xf.basis
			_pieces.append({
				"node": piece,
				"vel": vel * 0.45 + f_dir * randf_range(34.0, 62.0),
				"ang": Vector3(randf_range(-8.5, 8.5), randf_range(-9.0, 9.0), randf_range(-11.0, 11.0)),
				"age": 0.0,
				"life": randf_range(1.6, 2.5),
				"gravity": 0.0,
			})
		return null

	var max_active: int = 3 if SquadronState.is_mobile_mode() else 6
	while _active.size() >= max_active:
		var old: Dictionary = _active.pop_front()
		var onode: Node3D = old.get("node", null)
		if onode != null and is_instance_valid(onode):
			onode.queue_free()

	var root := Node3D.new()
	root.name = "CrashWreck_" + ship_id
	add_child(root)
	root.global_transform = world_xf

	var wreck := ShipCatalog.instantiate_glb(str(spec["glb"]), ext, float(spec.get("rot_y", 180.0)), false, spec)
	if ShipCatalog.has_method("set_hull_damage_frac"):
		ShipCatalog.call("set_hull_damage_frac", wreck, 1.0)
	_char_wreck_recursive(wreck)
	root.add_child(wreck)

	# Prominent burning plasma/fire core on the dying hulk so it reads IMMEDIATELY as destroyed!
	var fire_core := MeshInstance3D.new()
	var fsm := SphereMesh.new()
	fsm.radius = maxf(1.35, ext * 0.34)
	fsm.height = fsm.radius * 2.0
	fire_core.mesh = fsm
	fire_core.material_override = _spark_mat if arch == "droid" else _flame_mat
	fire_core.position = Vector3(side * ext * 0.16, ext * 0.08, ext * 0.10)
	fire_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(fire_core)

	var ang_vel := Vector3.ZERO
	var corkscrew: float = 0.0
	var max_life: float = 1.35 if in_space else 2.6
	match arch:
		"tie":
			ang_vel = Vector3(1.15, side * 1.65, side * 10.5)
			corkscrew = 24.0 * side
			max_life = 1.15 if in_space else 2.4
		"snub_sfoil":
			ang_vel = Vector3(1.45, side * 1.55, side * 6.4)
			corkscrew = 20.0 * side
			max_life = 1.25 if in_space else 2.8
		"nacelle_bomber":
			ang_vel = Vector3(1.05, side * 2.5, side * 4.4)
			corkscrew = 15.0 * side
			max_life = 1.45 if in_space else 3.0
		"razor_interceptor":
			ang_vel = Vector3(1.65, side * 1.85, side * 12.0)
			corkscrew = 28.0 * side
			max_life = 1.10 if in_space else 2.2
		"droid":
			ang_vel = Vector3(4.6 * side, -4.2 * side, 7.2 * side)
			corkscrew = 18.0 * side
			max_life = 1.10 if in_space else 2.3
		_:
			ang_vel = Vector3(0.75, side * 0.95, side * 2.4)
			corkscrew = 9.0 * side
			max_life = 1.75 if in_space else 3.4
	if max_life_override > 0.0:
		max_life = max_life_override

	# Spawn 2 sheared wing / engine nacelle / hull fragments tumbling away
	for pi in range(2):
		var piece := _make_sheared_piece(arch, ext)
		add_child(piece)
		var ps: float = side if pi == 0 else -side
		piece.global_position = world_xf.origin + world_xf.basis.x * (ps * ext * 0.35)
		piece.global_basis = world_xf.basis
		_pieces.append({
			"node": piece,
			"vel": vel * 0.62 + world_xf.basis.x * (ps * randf_range(26.0, 44.0)) + Vector3(0.0, randf_range(6.0, 18.0), 0.0),
			"ang": Vector3(randf_range(-6.5, 6.5), randf_range(-7.0, 7.0), randf_range(-9.0, 9.0)),
			"age": 0.0,
			"life": max_life + 1.2,
			"gravity": 0.0 if in_space else 18.0,
			"floor_y": floor_y,
			"is_water": is_water,
		})

	_active.append({
		"node": root,
		"fire": fire_core,
		"arch": arch,
		"vel": (vel * 0.72) if vel.length() > 10.0 else (-world_xf.basis.z * 64.0),
		"ang": ang_vel,
		"cork": corkscrew,
		"gravity": 0.0 if in_space else 26.0,
		"floor_y": floor_y,
		"is_water": is_water,
		"age": 0.0,
		"max_life": max_life,
		"smoke_cd": 0.03,
		"sub_cd": 0.36 if in_space else (0.52 if arch == "asymmetric_heavy" else 0.72),
		"vfx": vfx,
		"ext": ext,
	})
	return root

func _process(delta: float) -> void:
	for i in range(_active.size() - 1, -1, -1):
		var c: Dictionary = _active[i]
		var n: Node3D = c["node"]
		if n == null or not is_instance_valid(n):
			_active.remove_at(i)
			continue
		var age: float = float(c["age"]) + delta
		c["age"] = age
		var vel: Vector3 = c["vel"]
		var grav: float = float(c["gravity"])
		vel.y -= grav * delta
		vel += n.global_transform.basis.x * (float(c["cork"]) * delta * 0.6)
		c["vel"] = vel
		n.global_position += vel * delta
		var av: Vector3 = c["ang"]
		n.rotate_object_local(Vector3.RIGHT, av.x * delta)
		n.rotate_object_local(Vector3.UP, av.y * delta)
		n.rotate_object_local(Vector3.BACK, av.z * delta)

		var fl: MeshInstance3D = c["fire"]
		if fl != null and is_instance_valid(fl):
			fl.scale = Vector3.ONE * (0.90 + 0.35 * sin(age * 34.0))

		var vfx: SpaceVFX = c["vfx"]
		c["smoke_cd"] = float(c["smoke_cd"]) - delta
		if float(c["smoke_cd"]) <= 0.0 and vfx != null and is_instance_valid(vfx):
			c["smoke_cd"] = 0.22 if SquadronState.is_mobile_mode() else 0.14
			var s_col := Color(0.32, 0.86, 1.0) if str(c["arch"]) == "droid" else Color(1.0, 0.54, 0.14)
			vfx.spawn_explosion(n.global_position, 0.55, s_col, false)

		c["sub_cd"] = float(c["sub_cd"]) - delta
		if float(c["sub_cd"]) <= 0.0 and vfx != null and is_instance_valid(vfx):
			c["sub_cd"] = randf_range(0.55, 0.95)
			vfx.spawn_explosion(n.global_position + Vector3(randf_range(-4, 4), randf_range(-3, 3), randf_range(-4, 4)), 1.35, Color(1.0, 0.56, 0.12), false)

		var hit_floor: bool = (grav > 0.0) and (n.global_position.y <= float(c["floor_y"]))
		if hit_floor or age >= float(c["max_life"]):
			var fl_y: float = float(c["floor_y"])
			var splash_pos := Vector3(n.global_position.x, fl_y, n.global_position.z)
			if hit_floor and bool(c["is_water"]):
				var has_geyser: bool = (_water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("trigger_aircraft_crash_geyser"))
				if has_geyser:
					var g_scale: float = clampf(float(c.get("ext", 11.0)) / 10.5, 0.78, 2.5)
					_water_fx.call("trigger_aircraft_crash_geyser", splash_pos, vel, g_scale)
				if vfx != null and is_instance_valid(vfx):
					vfx.spawn_explosion(splash_pos + Vector3(0.0, 2.5, 0.0), 1.9 if has_geyser else 3.4, Color(0.76, 0.90, 1.0), true)
			elif vfx != null and is_instance_valid(vfx):
				vfx.spawn_explosion(n.global_position, 3.2 if str(c["arch"]) == "asymmetric_heavy" else 2.5, Color(1.0, 0.58, 0.16), true)
			n.queue_free()
			_active.remove_at(i)

	for pi in range(_pieces.size() - 1, -1, -1):
		var pd: Dictionary = _pieces[pi]
		var pn: Node3D = pd["node"]
		if pn == null or not is_instance_valid(pn):
			_pieces.remove_at(pi)
			continue
		var pa: float = float(pd["age"]) + delta
		pd["age"] = pa
		var pv: Vector3 = pd["vel"]
		var pgrav: float = float(pd["gravity"])
		pv.y -= pgrav * delta
		pd["vel"] = pv
		pn.global_position += pv * delta
		var pa_v: Vector3 = pd["ang"]
		pn.rotate_x(pa_v.x * delta)
		pn.rotate_y(pa_v.y * delta)
		pn.rotate_z(pa_v.z * delta)
		var p_fl_y: float = float(pd.get("floor_y", -99999.0))
		var p_hit_water: bool = bool(pd.get("is_water", false)) and (pgrav > 0.0) and (pn.global_position.y <= p_fl_y)
		if p_hit_water:
			if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("add_bolt_water_impact"):
				_water_fx.call("add_bolt_water_impact", Vector3(pn.global_position.x, p_fl_y, pn.global_position.z), Color(0.86, 0.92, 0.98), 0.82)
			pn.queue_free()
			_pieces.remove_at(pi)
			continue
		if pa >= float(pd["life"]):
			pn.queue_free()
			_pieces.remove_at(pi)
