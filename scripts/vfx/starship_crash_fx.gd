class_name StarshipCrashFX
extends Node3D

const WingShearFX := preload("res://scripts/vfx/wing_shear_fx.gd")
const _BattlefieldPersistenceFX := preload("res://scripts/vfx/battlefield_persistence_fx.gd")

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
var _persistence_fx: Node3D = null

func set_water_fx(wfx: Node3D) -> void:
	_water_fx = wfx

func set_persistence_fx(pfx: Node3D) -> void:
	_persistence_fx = pfx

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

func spawn_detached_wing_piece(
	piece_node: Node3D,
	world_xf: Transform3D,
	vel: Vector3,
	ang_vel: Vector3,
	vfx: SpaceVFX,
	in_space: bool = false,
	floor_y: float = -135.0,
	is_water: bool = false,
	is_droid: bool = false,
	piece_extent: float = 4.0,
	max_life: float = 4.8
) -> Node3D:
	if piece_node == null or not is_instance_valid(piece_node):
		return null
	_ensure_mats()
	if piece_node.get_parent() != null:
		piece_node.get_parent().remove_child(piece_node)
	add_child(piece_node)
	piece_node.global_transform = world_xf
	# Attach sculpted molten fire core at the torn inner edge of the flying wing
	var flame_sc: float = clampf(piece_extent * 0.28, 0.35, 1.35)
	var plume: Node3D = WingShearFX.build_torn_wing_stump(1.0, flame_sc, is_droid, false, 1)
	plume.name = "DetachedWingBurn"
	piece_node.add_child(plume)
	_pieces.append({
		"node": piece_node,
		"stump": plume,
		"vel": vel,
		"ang": ang_vel,
		"age": 0.0,
		"life": max_life,
		"gravity": 0.0 if in_space else 21.0,
		"drag": 0.14 if in_space else 0.42,
		"floor_y": floor_y,
		"is_water": is_water,
		"is_droid": is_droid,
		"vfx": vfx,
		"smoke_cd": 0.05,
		"spark_cd": 0.14,
		"ext": piece_extent,
	})
	return piece_node


func spawn_crash(ship_id: String, world_xf: Transform3D, vel: Vector3, vfx: SpaceVFX, in_space: bool = false, floor_y: float = -135.0, is_water: bool = false, max_life_override: float = -1.0) -> Node3D:
	_ensure_mats()
	var spec := ShipCatalog.get_ship(ship_id)
	var ext: float = float(spec.get("extent", 11.0))
	var arch := get_crash_archetype(ship_id)
	var side: float = 1.0 if randf() > 0.5 else -1.0
	var is_droid: bool = (arch == "droid")

	# In space, lightweight TIEs / interceptors / droids immediately disintegrate into real sheared wing fragments
	if in_space and max_life_override <= 0.0 and arch in ["tie", "razor_interceptor", "droid"]:
		var tmp_model := ShipCatalog.instantiate_glb(str(spec["glb"]), ext, float(spec.get("rot_y", 180.0)), false, spec)
		if tmp_model != null:
			var tmp_pivots: Array = ShipCatalog.setup_wing_pivots(tmp_model, ship_id, false)
			var rip_a: Dictionary = WingShearFX.detach_real_wing(tmp_model, tmp_pivots, ship_id, side, ext, [], true)
			var rip_b: Dictionary = WingShearFX.detach_real_wing(tmp_model, tmp_pivots, ship_id, -side, ext, [], true)
			var spawned_any: bool = false
			for rip_d in [rip_a, rip_b]:
				var ps_side: float = float(rip_d.get("side", 1.0))
				for pd_any in (rip_d.get("detached_pieces", []) as Array):
					var pd: Dictionary = pd_any as Dictionary
					var pn: Node3D = pd.get("node", null) as Node3D
					if pn == null:
						continue
					var lxf: Transform3D = pd.get("local_xf", Transform3D.IDENTITY) as Transform3D
					var p_wxf: Transform3D = world_xf * lxf
					var f_dir: Vector3 = (world_xf.basis.x * ps_side * randf_range(0.65, 1.15) + world_xf.basis.y * randf_range(-0.55, 0.75) - world_xf.basis.z * randf_range(0.10, 0.55)).normalized()
					var p_vel: Vector3 = vel * 0.48 + f_dir * randf_range(28.0, 56.0)
					var p_ang := Vector3(randf_range(-7.5, 7.5), randf_range(-8.0, 8.0), randf_range(-10.5, 10.5))
					spawn_detached_wing_piece(pn, p_wxf, p_vel, p_ang, vfx, true, floor_y, false, is_droid, ext * 0.42, randf_range(1.8, 2.8))
					spawned_any = true
			tmp_model.queue_free()
			if spawned_any:
				return null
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
	var wreck_pivots: Array = ShipCatalog.setup_wing_pivots(wreck, ship_id, false)
	var wreck_rip: Dictionary = WingShearFX.detach_real_wing(wreck, wreck_pivots, ship_id, side, ext, [], true)

	# Sculpted burning torn wing-root stump on the dying hulk (zero primitive box/sphere stubs!)
	var stump_pos: Vector3 = wreck_rip.get("root_local", Vector3(side * ext * 0.18, ext * 0.04, ext * 0.06)) as Vector3
	var stump_sc: float = float(wreck_rip.get("stump_scale", clampf(ext * 0.12, 0.55, 1.8)))
	var fire_core: Node3D = WingShearFX.build_torn_wing_stump(side, stump_sc, is_droid, false, 1)
	fire_core.position = stump_pos
	root.add_child(fire_core)

	var ang_vel := Vector3.ZERO
	var corkscrew: float = 0.0
	# On planetary gravity maps give downed craft plenty of lifetime to plummet all the way to terrain/ocean and shatter on impact!
	var max_life: float = 1.45 if in_space else 7.8
	match arch:
		"tie":
			ang_vel = Vector3(1.15, side * 1.65, side * 10.5)
			corkscrew = 24.0 * side
			max_life = 1.25 if in_space else 7.2
		"snub_sfoil":
			ang_vel = Vector3(1.45, side * 1.55, side * 6.4)
			corkscrew = 20.0 * side
			max_life = 1.35 if in_space else 8.2
		"nacelle_bomber":
			ang_vel = Vector3(1.05, side * 2.5, side * 4.4)
			corkscrew = 15.0 * side
			max_life = 1.55 if in_space else 8.8
		"razor_interceptor":
			ang_vel = Vector3(1.65, side * 1.85, side * 12.0)
			corkscrew = 28.0 * side
			max_life = 1.20 if in_space else 7.0
		"droid":
			ang_vel = Vector3(4.6 * side, -4.2 * side, 7.2 * side)
			corkscrew = 18.0 * side
			max_life = 1.20 if in_space else 7.2
		_:
			ang_vel = Vector3(0.75, side * 0.95, side * 2.4)
			corkscrew = 9.0 * side
			max_life = 1.85 if in_space else 9.5
	if max_life_override > 0.0:
		max_life = max_life_override

	# Launch real detached wing piece(s) tumbling away from the wreck
	var det_list: Array = wreck_rip.get("detached_pieces", []) as Array
	for pd_any in det_list:
		var pd: Dictionary = pd_any as Dictionary
		var pn: Node3D = pd.get("node", null) as Node3D
		if pn == null:
			continue
		var lxf: Transform3D = pd.get("local_xf", Transform3D.IDENTITY) as Transform3D
		var vb_loc: Vector3 = pd.get("vel_bias", Vector3(side * 22.0, 10.0, 12.0)) as Vector3
		var p_wxf: Transform3D = world_xf * lxf
		var p_vel: Vector3 = vel * 0.62 + world_xf.basis * vb_loc
		var p_ang := Vector3(randf_range(-6.5, 6.5), randf_range(-7.0, 7.0), randf_range(-9.5, 9.5))
		spawn_detached_wing_piece(pn, p_wxf, p_vel, p_ang, vfx, in_space, floor_y, is_water, is_droid, ext * 0.42, max_life + 1.4)

	_active.append({
		"node": root,
		"fire": fire_core,
		"arch": arch,
		"vel": (vel * 0.72) if vel.length() > 10.0 else (-world_xf.basis.z * 64.0),
		"ang": ang_vel,
		"cork": corkscrew,
		"gravity": 0.0 if in_space else 38.0,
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

		var fl: Node3D = c["fire"] as Node3D
		if fl != null and is_instance_valid(fl):
			WingShearFX.update_stump_fx(fl, age, clampf(vel.length() / 110.0, 0.3, 1.4), clampf(age / maxf(0.5, float(c["max_life"])), 0.0, 1.0))

		var vfx: SpaceVFX = c["vfx"]
		c["smoke_cd"] = float(c["smoke_cd"]) - delta
		if float(c["smoke_cd"]) <= 0.0 and vfx != null and is_instance_valid(vfx):
			c["smoke_cd"] = 0.12 if SquadronState.is_mobile_mode() else 0.055
			var s_col := Color(0.32, 0.86, 1.0) if str(c["arch"]) == "droid" else Color(1.0, 0.50, 0.12)
			if vfx.has_method("spawn_fighter_smoke_puff"):
				vfx.call("spawn_fighter_smoke_puff", n.global_position, vel * 0.10 + Vector3(0.0, 1.8, 0.0), clampf(float(c["ext"]) * 0.15, 1.1, 2.4), 1.45, 0.56, s_col)
			else:
				vfx.spawn_explosion(n.global_position, 0.48, s_col, false)

		c["sub_cd"] = float(c["sub_cd"]) - delta
		if float(c["sub_cd"]) <= 0.0 and vfx != null and is_instance_valid(vfx):
			c["sub_cd"] = randf_range(0.55, 0.95)
			vfx.spawn_explosion(n.global_position + Vector3(randf_range(-4, 4), randf_range(-3, 3), randf_range(-4, 4)), 1.35, Color(1.0, 0.56, 0.12), false)

		var hit_floor: bool = (grav > 0.0) and (n.global_position.y <= float(c["floor_y"]))
		if hit_floor or age >= float(c["max_life"]):
			var fl_y: float = float(c["floor_y"])
			var splash_pos := Vector3(n.global_position.x, fl_y, n.global_position.z)
			var is_cloud_abyss: bool = str(SquadronState.selected_map_id) in ["cato_neimoidia", "bespin_sunset", "bespin_day", "sinta_glacier"]
			if hit_floor and is_cloud_abyss:
				# Deep cloud-chasm world (Cato Neimoidia / Bespin): vanish cleanly into the abyssal clouds with ZERO burning ground craters!
				pass
			elif hit_floor and bool(c["is_water"]):
				var has_geyser: bool = (_water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("trigger_aircraft_crash_geyser"))
				if has_geyser:
					var g_scale: float = clampf(float(c.get("ext", 11.0)) / 10.5, 0.78, 2.5)
					_water_fx.call("trigger_aircraft_crash_geyser", splash_pos, vel, g_scale)
				if vfx != null and is_instance_valid(vfx):
					vfx.spawn_explosion(splash_pos + Vector3(0.0, 2.5, 0.0), 1.9 if has_geyser else 3.4, Color(0.76, 0.90, 1.0), true)
			elif hit_floor and not bool(c["is_water"]):
				var crater_parent: Node3D = get_parent() as Node3D
				if crater_parent == null or not is_instance_valid(crater_parent):
					crater_parent = self
				var cr_rad: float = clampf(float(c.get("ext", 11.0)) * 0.62, 4.5, 16.0)
				if _persistence_fx != null and is_instance_valid(_persistence_fx) and _persistence_fx.has_method("spawn_ground_crater"):
					_persistence_fx.call("spawn_ground_crater", crater_parent, splash_pos, Vector3.UP, cr_rad, vfx)
				else:
					_BattlefieldPersistenceFX.spawn_ground_crater_static(crater_parent, splash_pos, Vector3.UP, cr_rad, vfx)
				if vfx != null and is_instance_valid(vfx):
					vfx.spawn_explosion(splash_pos, 4.4 if str(c["arch"]) == "asymmetric_heavy" else 3.4, Color(1.0, 0.58, 0.16), true)
					vfx.spawn_explosion(splash_pos + Vector3(0.0, 3.5, 0.0), 2.8, Color(1.0, 0.78, 0.34), false)
					if vfx.has_method("spawn_shockwave_ring"):
						vfx.call("spawn_shockwave_ring", splash_pos + Vector3(0.0, 1.5, 0.0), Vector3.UP, clampf(cr_rad * 4.2, 24.0, 72.0), Color(1.0, 0.68, 0.24), 0.75, 0.18)
			elif vfx != null and is_instance_valid(vfx) and not is_cloud_abyss:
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
		var pdrag: float = float(pd.get("drag", 0.18))
		pv *= exp(-pdrag * delta)
		pv.y -= pgrav * delta
		pd["vel"] = pv
		pn.global_position += pv * delta
		var pa_v: Vector3 = pd["ang"]
		pn.rotate_x(pa_v.x * delta)
		pn.rotate_y(pa_v.y * delta)
		pn.rotate_z(pa_v.z * delta)
		var pstump: Node3D = pd.get("stump", null) as Node3D
		if pstump != null and is_instance_valid(pstump):
			WingShearFX.update_stump_fx(pstump, pa, clampf(pv.length() / 90.0, 0.25, 1.3), clampf(pa / maxf(0.5, float(pd["life"])), 0.0, 1.0))
		var pvfx: SpaceVFX = pd.get("vfx", null) as SpaceVFX
		if pvfx != null and is_instance_valid(pvfx):
			var sm_cd: float = float(pd.get("smoke_cd", 0.08)) - delta
			if sm_cd <= 0.0:
				sm_cd = 0.12 if SquadronState.is_mobile_mode() else 0.055
				var p_col := Color(0.32, 0.88, 1.0) if bool(pd.get("is_droid", false)) else Color(1.0, 0.46, 0.10)
				if pvfx.has_method("spawn_fighter_smoke_puff"):
					pvfx.call("spawn_fighter_smoke_puff", pn.global_position, pv * 0.10 + Vector3(0.0, 1.2, 0.0), clampf(float(pd.get("ext", 4.0)) * 0.20, 0.72, 1.55), 1.25, 0.55, p_col)
			pd["smoke_cd"] = sm_cd
			var sp_cd: float = float(pd.get("spark_cd", 0.22)) - delta
			if sp_cd <= 0.0:
				sp_cd = randf_range(0.22, 0.44)
				var sp_col := Color(0.36, 0.90, 1.0) if bool(pd.get("is_droid", false)) else Color(1.0, 0.62, 0.16)
				pvfx.spawn_explosion(pn.global_position, 0.42, sp_col, false)
			pd["spark_cd"] = sp_cd
		var p_fl_y: float = float(pd.get("floor_y", -99999.0))
		var p_hit_floor: bool = (pgrav > 0.0) and (pn.global_position.y <= p_fl_y)
		if p_hit_floor:
			if bool(pd.get("is_water", false)):
				if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("add_bolt_water_impact"):
					_water_fx.call("add_bolt_water_impact", Vector3(pn.global_position.x, p_fl_y, pn.global_position.z), Color(0.86, 0.94, 1.0), 1.15)
				if pvfx != null and is_instance_valid(pvfx):
					pvfx.spawn_explosion(Vector3(pn.global_position.x, p_fl_y + 1.5, pn.global_position.z), 1.2, Color(0.76, 0.90, 1.0), false)
			elif pvfx != null and is_instance_valid(pvfx):
				pvfx.spawn_explosion(pn.global_position, 1.35, Color(1.0, 0.54, 0.14), false)
			pn.queue_free()
			_pieces.remove_at(pi)
			continue
		if pa >= float(pd["life"]):
			pn.queue_free()
			_pieces.remove_at(pi)
