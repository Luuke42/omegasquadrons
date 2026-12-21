extends Node3D

# Battle of Calamari: World Devastators Orchestrator (Omega Squadrons v0.19.0).
# - Sunlit Mon Calamari Ocean Theater with 4 floating Coral City spire complexes.
# - 3 Colossal Imperial World Devastators (Silencer-7, Silencer-4, Silencer-9) advancing
#   across the ocean with downward-pointing glowing Molecular Furnace maws sucking seawater & debris.
# - Exact 3-Stage Takedown Mechanic on every World Devastator:
#     Stage 1: Destroy Top Dorsal Shield Generator (feet are shielded while it stands).
#     Stage 2: Destroy 2 of the 4 Lower Clawed Foot Drive Joints (unlocked once shield drops).
#     Stage 3: Physics-based rotational topple under gravity into the Mon Calamari ocean +
#              massive water plumes & cascading Molecular Furnace chain explosions!
# - Heavy green turbolaser batteries & periodic TIE/D Droid factory launches.
# Strictly 7-bit ASCII.

signal notice_requested(msg: String, col: Color, dur: float)
signal ticket_delta_requested(team: String, delta_val: int)
signal spawn_tie_droid_requested(spawn_pos: Vector3, heading_dir: Vector3)

const DEVASTATOR_GLB := "res://assets/env/world_devastator.glb"
const CORAL_CITY_GLB := "res://assets/env/tipoca_city.glb"
const CORAL_SPIRE_GLB := "res://assets/env/scarif_coastal_spire.glb"
const WATER_Y: float = -175.0

const SHIELD_SHELL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 shield_col : source_color = vec3(0.24, 0.80, 1.0);
uniform float opacity = 0.24;
uniform float hit_pulse = 0.0;
void fragment() {
	float fres = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 2.3);
	float hex_grid = 0.72 + 0.28 * sin(UV.x * 84.0) * cos(UV.y * 42.0 - TIME * 1.4);
	float scan = 0.80 + 0.20 * sin(UV.y * 32.0 - TIME * 2.2);
	float a = clamp((fres * 0.85 + 0.06 + hit_pulse * 0.55) * hex_grid * scan * opacity, 0.0, 0.78);
	ALBEDO = shield_col * (1.2 + fres * 0.9 + hit_pulse * 2.2);
	ALPHA = a;
}
"""

const FURNACE_MAW_VORTEX_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 furnace_col : source_color = vec3(1.0, 0.44, 0.08);
uniform vec3 mist_col : source_color = vec3(0.42, 0.84, 0.96);
uniform float intensity = 1.0;
void fragment() {
	float v = clamp(UV.y, 0.0, 1.0);
	float swirl = 0.52 + 0.48 * sin(UV.x * 25.1327 + v * 10.0 - TIME * 5.2);
	float streak = 0.50 + 0.50 * sin(UV.x * 50.2654 - v * 16.0 - TIME * 7.8);
	float edge = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 0.75);
	float top_fade = smoothstep(0.0, 0.14, v) * (1.0 - smoothstep(0.78, 1.0, v));
	vec3 col = mix(furnace_col * 2.4, mist_col * 1.15, smoothstep(0.18, 0.88, v));
	float a = clamp((0.18 + swirl * 0.34 + streak * 0.22) * (0.45 + edge * 0.55) * top_fade * 0.55 * intensity, 0.0, 0.78);
	ALBEDO = col * intensity;
	ALPHA = a;
}
"""

const WATER_SPLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 spray_col : source_color = vec3(0.84, 0.95, 1.0);
uniform float life_alpha = 1.0;
void fragment() {
	float v = clamp(UV.y, 0.0, 1.0);
	float billow = 0.55 + 0.45 * sin(UV.x * 31.4159 + v * 8.0 - TIME * 4.5);
	float mask = smoothstep(0.0, 0.12, v) * (1.0 - smoothstep(0.55, 1.0, v));
	ALBEDO = spray_col * (0.85 + 0.25 * (1.0 - v));
	ALPHA = clamp(mask * billow * life_alpha * 0.72, 0.0, 0.82);
}
"""

var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _player: Node3D = null
var _ally_units: Array[Node3D] = []
var _enemy_units: Array[Node3D] = []
var _extra_subs: Array = []
var _radar_contacts: Array = []
var _player_faction: String = "alliance"
var _neutral_obs: bool = false
var _is_mobile: bool = false

var devastators: Array[Dictionary] = []
var devastators_destroyed: int = 0
var _splash_effects: Array[Dictionary] = []
var _shield_shader: Shader = null
var _vortex_shader: Shader = null
var _splash_shader: Shader = null
var _rng := RandomNumberGenerator.new()

func setup(
	surface_root: Node3D,
	vfx: SpaceVFX,
	player_ref: Node3D,
	ally_units: Array[Node3D],
	enemy_units: Array[Node3D],
	extra_subs: Array,
	radar_contacts: Array,
	player_faction: String,
	neutral_obs: bool = false
) -> void:
	_surface_root = surface_root
	_vfx = vfx
	_player = player_ref
	_ally_units = ally_units
	_enemy_units = enemy_units
	_extra_subs = extra_subs
	_radar_contacts = radar_contacts
	_player_faction = player_faction
	_neutral_obs = neutral_obs
	_is_mobile = CinemaFX.is_mobile_gfx()
	_rng.seed = 19981203

	_shield_shader = Shader.new()
	_shield_shader.code = SHIELD_SHELL_SHADER
	_vortex_shader = Shader.new()
	_vortex_shader.code = FURNACE_MAW_VORTEX_SHADER
	_splash_shader = Shader.new()
	_splash_shader.code = WATER_SPLASH_SHADER

	_build_mon_calamari_coral_cities()
	_spawn_world_devastators()

func _build_mon_calamari_coral_cities() -> void:
	# 4 pearlescent floating Mon Calamari Coral City complexes framing the oceanic theater
	var coral_root := Node3D.new()
	coral_root.name = "MonCalamariCoralCities"
	_surface_root.add_child(coral_root)

	var city_specs: Array = [
		["CoralCity_Heurkea", Vector3(-1180.0, WATER_Y - 12.0, -340.0), 420.0, 22.0],
		["CoralCity_DacPrime", Vector3(1240.0, WATER_Y - 12.0, -280.0), 450.0, -34.0],
		["CoralCity_NewCoral", Vector3(-760.0, WATER_Y - 14.0, 960.0), 380.0, 142.0],
		["CoralCity_ReefSpire", Vector3(840.0, WATER_Y - 14.0, 1020.0), 390.0, -128.0],
	]
	for cs in city_specs:
		var cname: String = str(cs[0])
		var cpos: Vector3 = cs[1] as Vector3
		var cext: float = float(cs[2])
		var cyaw: float = float(cs[3])
		if ResourceLoader.exists(CORAL_CITY_GLB):
			var city := ShipCatalog.instantiate_glb(CORAL_CITY_GLB, cext, cyaw, false)
			city.name = cname
			var cab := ShipCatalog._calc_aabb(city)
			var base_y: float = cab.position.y if cab.size.length_squared() > 0.01 else 0.0
			city.position = Vector3(cpos.x, cpos.y - base_y, cpos.z)
			_tint_coral_architecture(city, Color(0.95, 0.92, 0.86), Color(0.24, 0.88, 0.96))
			CinemaFX._disable_shadow_recursive(city)
			coral_root.add_child(city)
			CollisionBaker.attach_mesh_colliders(city, 2, false, 4.0)
		if ResourceLoader.exists(CORAL_SPIRE_GLB):
			var spire := ShipCatalog.instantiate_glb(CORAL_SPIRE_GLB, cext * 0.56, cyaw + 40.0, false)
			spire.name = cname + "_Spire"
			var sab := ShipCatalog._calc_aabb(spire)
			var s_base: float = sab.position.y if sab.size.length_squared() > 0.01 else 0.0
			spire.position = Vector3(cpos.x + 115.0 * signf(cpos.x), WATER_Y - 4.0 - s_base, cpos.z - 85.0)
			_tint_coral_architecture(spire, Color(0.92, 0.89, 0.82), Color(0.26, 0.86, 0.98))
			CinemaFX._disable_shadow_recursive(spire)
			coral_root.add_child(spire)

func _tint_coral_architecture(node: Node, pearl_tint: Color, accent_glow: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					var mlow := sm.resource_name.to_lower()
					if sm.emission_enabled or ("light" in mlow) or ("window" in mlow):
						sm.emission = accent_glow
						sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 1.45)
					else:
						sm.albedo_color = sm.albedo_color.lerp(pearl_tint, 0.52)
						sm.roughness = clampf(sm.roughness, 0.34, 0.62)
					mi.set_surface_override_material(s, sm)
	for ch in node.get_children():
		_tint_coral_architecture(ch, pearl_tint, accent_glow)

func _spawn_world_devastators() -> void:
	# Three towering Imperial World Devastators advancing across Mon Calamari's sunlit ocean!
	# Forward maw faces local -Z in world_devastator.glb -> yaw=180 deg faces South (+Z) toward the player & Coral Cities!
	var specs: Array = [
		{"name": "SILENCER-7", "pos_xz": Vector2(0.0, -520.0), "extent": 350.0, "yaw_deg": 180.0, "speed": 2.8},
		{"name": "SILENCER-4", "pos_xz": Vector2(-650.0, -840.0), "extent": 320.0, "yaw_deg": 168.0, "speed": 2.4},
		{"name": "SILENCER-9", "pos_xz": Vector2(670.0, -870.0), "extent": 320.0, "yaw_deg": -166.0, "speed": 2.4},
	]
	for i in range(specs.size()):
		var sp: Dictionary = specs[i]
		_create_single_devastator(
			i,
			str(sp["name"]),
			sp["pos_xz"] as Vector2,
			float(sp["extent"]),
			float(sp["yaw_deg"]),
			float(sp["speed"])
		)

func _create_single_devastator(idx: int, d_name: String, pos_xz: Vector2, ext: float, yaw_deg: float, crawl_speed: float) -> void:
	var pivot := Node3D.new()
	pivot.name = "WorldDevastator_%d" % idx
	# Bottom of 4 clawed bell feet sits at local_y = -0.2916 * ext; seating at WATER_Y + 0.282 * ext
	# plants all 4 massive feet firmly into the rolling ocean waves while hovering the fiery maw above the sea!
	var base_y: float = WATER_Y + 0.282 * ext
	pivot.position = Vector3(pos_xz.x, base_y, pos_xz.y)
	pivot.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	_surface_root.add_child(pivot)

	var hull_node: Node3D = null
	if ResourceLoader.exists(DEVASTATOR_GLB):
		hull_node = ShipCatalog.instantiate_glb(DEVASTATOR_GLB, ext, 0.0, false)
		hull_node.name = "DevastatorHull"
		pivot.add_child(hull_node)
		CollisionBaker.attach_mesh_colliders(hull_node, 2, false, 3.5)

	# 1. Downward-Pointing Molecular Furnace Maw Vortex Column + Molten Glow Light
	var maw_local := Vector3(0.0, -0.258 * ext, -0.384 * ext)
	var vortex_mat := ShaderMaterial.new()
	vortex_mat.shader = _vortex_shader
	vortex_mat.set_shader_parameter("intensity", 1.0)
	var vortex_mi := MeshInstance3D.new()
	vortex_mi.name = "MolecularFurnaceVortex"
	var vcm := CylinderMesh.new()
	vcm.top_radius = ext * 0.095
	vcm.bottom_radius = ext * 0.165
	vcm.height = ext * 0.145
	vcm.radial_segments = 24
	vcm.cap_top = false
	vcm.cap_bottom = false
	vortex_mi.mesh = vcm
	vortex_mi.material_override = vortex_mat
	vortex_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vortex_mi.position = maw_local + Vector3(0.0, -ext * 0.055, 0.0)
	pivot.add_child(vortex_mi)

	var maw_light := OmniLight3D.new()
	maw_light.name = "FurnaceMawLight"
	maw_light.light_color = Color(1.0, 0.44, 0.10)
	maw_light.light_energy = 16.0
	maw_light.omni_range = ext * 0.65
	maw_light.shadow_enabled = false
	maw_light.light_volumetric_fog_energy = 0.0
	maw_light.position = maw_local + Vector3(0.0, -ext * 0.03, 0.0)
	pivot.add_child(maw_light)

	# 2. Translucent Cyan Deflector Shield Shell (drops when Stage 1 Shield Generator explodes!)
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = _shield_shader
	sh_mat.set_shader_parameter("opacity", 0.13)
	sh_mat.set_shader_parameter("hit_pulse", 0.0)
	var sh_mi := MeshInstance3D.new()
	sh_mi.name = "DevastatorShieldShell"
	var sh_sm := SphereMesh.new()
	sh_sm.radius = ext * 0.56
	sh_sm.height = ext * 0.88
	sh_sm.radial_segments = 32
	sh_sm.rings = 16
	sh_mi.mesh = sh_sm
	sh_mi.material_override = sh_mat
	sh_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sh_mi.scale = Vector3(0.86, 0.82, 1.06)
	sh_mi.position = Vector3(0.0, 0.02 * ext, -0.02 * ext)
	pivot.add_child(sh_mi)

	# 3. STAGE 1 TARGET: Top Dorsal Shield Generator mounted flush on Forward Tower crown!
	var sg := ExtendedTheaters.ReactorCoreTarget.new()
	sg.name = "TopShieldGenerator"
	sg.position = Vector3(0.0, 0.285 * ext, -0.370 * ext)
	pivot.add_child(sg)
	sg.setup_shield_gen(d_name + " SHIELD GEN", "empire", 260.0, ext * 0.105, _vfx)
	if _player_faction != "empire":
		_enemy_units.append(sg)
		_extra_subs.append(sg)
	else:
		_ally_units.append(sg)
	_radar_contacts.append({"node": sg, "team": "capital" if _player_faction != "empire" else "ally"})

	# 4. STAGE 2 TARGETS: 4 Lower Clawed Foot Drive Joints (LOCKED/SHIELDED until Stage 1 Shield Gen falls!)
	var foot_specs: Array = [
		["FL", "FRONT-LEFT FOOT", Vector3(-0.276, -0.214, -0.386)],
		["FR", "FRONT-RIGHT FOOT", Vector3( 0.276, -0.214, -0.386)],
		["RL", "REAR-LEFT FOOT", Vector3(-0.220, -0.218,  0.399)],
		["RR", "REAR-RIGHT FOOT", Vector3( 0.220, -0.218,  0.399)],
	]
	var feet: Array[Dictionary] = []
	for fs in foot_specs:
		var code: String = str(fs[0])
		var flabel: String = str(fs[1])
		var norm_off: Vector3 = fs[2] as Vector3
		var ft := ExtendedTheaters.ReactorCoreTarget.new()
		ft.name = "FootDrive_" + code
		ft.position = norm_off * ext
		pivot.add_child(ft)
		ft.setup_core(d_name + " " + flabel, "empire", 175.0, ext * 0.095, Color(1.0, 0.46, 0.14), _vfx, true, true)
		# Hull-wide DevastatorShieldShell already communicates shielded state cleanly without redundant foot bubbles
		if ft._shield_shell != null and is_instance_valid(ft._shield_shell):
			ft._shield_shell.visible = false
		if _player_faction != "empire":
			_enemy_units.append(ft)
			_extra_subs.append(ft)
		else:
			_ally_units.append(ft)
		_radar_contacts.append({"node": ft, "team": "capital" if _player_faction != "empire" else "ally"})

		# Sleek beveled 24-segment ankle drive thermal indicator collar (cyan shielded -> molten amber vulnerable!)
		var collar_mat := StandardMaterial3D.new()
		collar_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		collar_mat.albedo_color = Color(0.24, 0.78, 1.0)
		collar_mat.emission_enabled = true
		collar_mat.emission = Color(0.24, 0.78, 1.0)
		collar_mat.emission_energy_multiplier = 1.15
		var collar_mi := MeshInstance3D.new()
		collar_mi.name = "FootThermalCollar_" + code
		var cm := TorusMesh.new()
		cm.inner_radius = ext * 0.052
		cm.outer_radius = ext * 0.068
		cm.rings = 24
		cm.ring_segments = 12
		collar_mi.mesh = cm
		collar_mi.material_override = collar_mat
		collar_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		ft.add_child(collar_mi)

		feet.append({
			"code": code,
			"label": flabel,
			"target": ft,
			"norm_off": norm_off,
			"collar_mat": collar_mat,
			"collar_mi": collar_mi,
			"destroyed": false,
		})

	# 5. Turbolaser battery offsets (from build_world_devastator_proto.py dorsal & flank turrets)
	var battery_locals: Array[Vector3] = [
		Vector3(-0.115, 0.280, -0.410) * ext,
		Vector3( 0.115, 0.280, -0.410) * ext,
		Vector3(-0.084, 0.270,  0.205) * ext,
		Vector3( 0.084, 0.270,  0.205) * ext,
		Vector3(-0.082, 0.060, -0.034) * ext,
		Vector3( 0.082, 0.060, -0.034) * ext,
	]

	var dev_rec: Dictionary = {
		"idx": idx,
		"name": d_name,
		"pivot": pivot,
		"hull": hull_node,
		"extent": ext,
		"base_y": base_y,
		"base_yaw_deg": yaw_deg,
		"crawl_speed": crawl_speed,
		"stage": 1, # 1=Shielded, 2=Feet Vulnerable, 3=Physics Toppling, 4=Destroyed Wreck
		"shield_gen": sg,
		"shield_mesh": sh_mi,
		"shield_mat": sh_mat,
		"shield_pulse": 0.0,
		"vortex_mesh": vortex_mi,
		"vortex_mat": vortex_mat,
		"maw_light": maw_light,
		"feet": feet,
		"feet_destroyed": 0,
		"destroyed_foot_vecs": [],
		"cripple_tilt_pitch": 0.0,
		"cripple_tilt_roll": 0.0,
		"cur_pitch": 0.0,
		"cur_roll": 0.0,
		"ang_vel_pitch": 0.0,
		"ang_vel_roll": 0.0,
		"topple_dir_pitch": 0.0,
		"topple_dir_roll": 0.0,
		"topple_t": 0.0,
		"sink_vel": 0.0,
		"splash_triggered": false,
		"final_boom_done": false,
		"chain_cd": 0.0,
		"turret_cd": _rng.randf_range(0.8, 2.2),
		"batteries": battery_locals,
		"factory_cd": 14.0 + float(idx) * 8.0,
		"sway_phase": float(idx) * 2.1,
	}
	devastators.append(dev_rec)

	# Wire Stage 1 -> Stage 2 transition
	sg.core_destroyed.connect(func(_n: String, wp: Vector3):
		_on_shield_gen_destroyed(idx, wp)
	)
	# Wire Stage 2 -> Stage 3 physics topple transition on each of the 4 feet
	for fi in range(feet.size()):
		var f_target: ExtendedTheaters.ReactorCoreTarget = feet[fi]["target"] as ExtendedTheaters.ReactorCoreTarget
		f_target.shielded_hit_blocked.connect(func(_msg: String):
			_on_foot_shield_blocked(idx)
		)
		f_target.core_destroyed.connect(func(_n: String, wp: Vector3):
			_on_foot_destroyed(idx, fi, wp)
		)

func _on_foot_shield_blocked(dev_idx: int) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	d["shield_pulse"] = 1.0
	notice_requested.emit(str(d["name"]) + " SHIELDED - DESTROY TOP SHIELD GENERATOR FIRST!", Color(0.28, 0.88, 1.0), 3.0)

func _on_shield_gen_destroyed(dev_idx: int, wp: Vector3) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 2:
		return
	d["stage"] = 2
	var sh_m: MeshInstance3D = d["shield_mesh"] as MeshInstance3D
	if sh_m != null and is_instance_valid(sh_m):
		sh_m.visible = false
	for fd in (d["feet"] as Array):
		var ft: ExtendedTheaters.ReactorCoreTarget = fd["target"] as ExtendedTheaters.ReactorCoreTarget
		if ft != null and is_instance_valid(ft) and ft.alive:
			ft.set_shielded(false)
		var cmat: StandardMaterial3D = fd["collar_mat"] as StandardMaterial3D
		if cmat != null:
			cmat.albedo_color = Color(1.0, 0.46, 0.12)
			cmat.emission = Color(1.0, 0.36, 0.08)
			cmat.emission_energy_multiplier = 3.2
	if _vfx != null:
		_vfx.spawn_explosion(wp, 7.8, Color(0.28, 0.88, 1.0), true)
	FlightAudio.play_sfx_3d(wp, "shield_break", -2.0, 1200.0)
	ticket_delta_requested.emit("empire", 10)
	notice_requested.emit(str(d["name"]) + " SHIELDS DOWN! DESTROY 2 LOWER FEET TO TOPPLE IT!", Color(1.0, 0.72, 0.22), 4.5)

func _on_foot_destroyed(dev_idx: int, foot_idx: int, wp: Vector3) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 3:
		return
	var feet: Array = d["feet"] as Array
	if foot_idx < 0 or foot_idx >= feet.size():
		return
	var fd: Dictionary = feet[foot_idx]
	if bool(fd["destroyed"]):
		return
	fd["destroyed"] = true
	var cmi: MeshInstance3D = fd["collar_mi"] as MeshInstance3D
	if cmi != null and is_instance_valid(cmi):
		cmi.visible = false

	var f_cnt: int = int(d["feet_destroyed"]) + 1
	d["feet_destroyed"] = f_cnt
	var norm_off: Vector3 = fd["norm_off"] as Vector3
	var fvecs: Array = d["destroyed_foot_vecs"] as Array
	fvecs.append(norm_off)

	if _vfx != null:
		_vfx.spawn_explosion(wp, 6.8, Color(1.0, 0.50, 0.14), true)
	_spawn_ocean_splash(Vector3(wp.x, WATER_Y, wp.z), 48.0, 1.8)
	FlightAudio.play_sfx_3d(wp, "exp_capital", -3.0, 1200.0)
	ticket_delta_requested.emit("empire", 8)

	if f_cnt == 1:
		# First crippled foot causes visible structural sag toward that corner!
		d["cripple_tilt_roll"] = -signf(norm_off.x) * 7.5
		d["cripple_tilt_pitch"] = signf(norm_off.z) * 5.2
		notice_requested.emit(str(d["name"]) + ": 1/2 FEET CRIPPLED - DESTROY ONE MORE FOOT TO TOPPLE!", Color(1.0, 0.62, 0.18), 4.0)
	elif f_cnt >= 2:
		_begin_physics_topple(dev_idx)

func _begin_physics_topple(dev_idx: int) -> void:
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 3:
		return
	d["stage"] = 3
	d["topple_t"] = 0.0
	d["chain_cd"] = 0.08
	d["splash_triggered"] = false
	d["final_boom_done"] = false

	# Disable remaining foot targets so lock-on cleanly moves to remaining World Devastators
	for fd in (d["feet"] as Array):
		var ft: ExtendedTheaters.ReactorCoreTarget = fd["target"] as ExtendedTheaters.ReactorCoreTarget
		if ft != null and is_instance_valid(ft):
			ft.alive = false
			ft.hp = 0.0
		var cmi: MeshInstance3D = fd["collar_mi"] as MeshInstance3D
		if cmi != null and is_instance_valid(cmi):
			cmi.visible = false

	# Compute realistic center-of-support imbalance vector from the 2 destroyed feet!
	var avg := Vector3.ZERO
	var fvecs: Array = d["destroyed_foot_vecs"] as Array
	for v_any in fvecs:
		avg += (v_any as Vector3)
	if not fvecs.is_empty():
		avg /= float(fvecs.size())

	# In Godot local space (+X right, +Y up, -Z forward):
	# Rolling toward -X (port) is +Z rotation; rolling toward +X (stbd) is -Z rotation.
	# Pitching nose (-Z) down is -X rotation; pitching aft (+Z) down is +X rotation.
	var roll_axis: float = -avg.x * 2.8
	var pitch_axis: float = avg.z * 2.2
	# Guarantee dramatic dominant topple even if diagonally opposite feet were destroyed!
	if absf(roll_axis) < 0.35 and absf(pitch_axis) < 0.35:
		roll_axis = -0.92 if (dev_idx % 2 == 0) else 0.92
		pitch_axis = -0.42
	var norm_2 := Vector2(pitch_axis, roll_axis).normalized()
	d["topple_dir_pitch"] = norm_2.x
	d["topple_dir_roll"] = norm_2.y
	d["ang_vel_pitch"] = norm_2.x * 5.8
	d["ang_vel_roll"] = norm_2.y * 5.8
	d["sink_vel"] = 4.5

	var piv: Node3D = d["pivot"] as Node3D
	if piv != null and is_instance_valid(piv):
		FlightAudio.play_sfx_3d(piv.global_position, "exp_capital", 0.0, 1800.0)
	notice_requested.emit(str(d["name"]) + " STABILITY LOST - WORLD DEVASTATOR TOPPLING INTO THE OCEAN!", Color(1.0, 0.34, 0.12), 5.0)

func _spawn_ocean_splash(world_pos: Vector3, radius: float, duration: float = 2.6) -> void:
	if _surface_root == null or not is_instance_valid(_surface_root):
		return
	var mat := ShaderMaterial.new()
	mat.shader = _splash_shader
	mat.set_shader_parameter("spray_col", Color(0.84, 0.96, 1.0))
	mat.set_shader_parameter("life_alpha", 1.0)
	var mi := MeshInstance3D.new()
	mi.name = "DevastatorOceanSplash"
	var cm := CylinderMesh.new()
	cm.top_radius = radius * 1.35
	cm.bottom_radius = radius * 0.58
	cm.height = radius * 1.95
	cm.radial_segments = 24
	cm.cap_top = false
	cm.cap_bottom = false
	mi.mesh = cm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.position = Vector3(world_pos.x, WATER_Y + radius * 0.55, world_pos.z)
	mi.scale = Vector3(0.45, 0.25, 0.45)
	_surface_root.add_child(mi)
	_splash_effects.append({
		"node": mi,
		"mat": mat,
		"t": 0.0,
		"dur": duration,
	})

func update_battle(delta: float, paused: bool) -> void:
	if paused:
		return
	var dt: float = clampf(delta, 0.0, 0.05)

	# Update transient ocean splash plumes
	var si := _splash_effects.size() - 1
	while si >= 0:
		var sp: Dictionary = _splash_effects[si]
		var nt: float = float(sp["t"]) + dt
		var dur: float = maxf(0.2, float(sp["dur"]))
		sp["t"] = nt
		var mi: MeshInstance3D = sp["node"] as MeshInstance3D
		var smat: ShaderMaterial = sp["mat"] as ShaderMaterial
		if nt >= dur or mi == null or not is_instance_valid(mi):
			if mi != null and is_instance_valid(mi):
				mi.queue_free()
			_splash_effects.remove_at(si)
		else:
			var f: float = nt / dur
			var rise: float = sin(clampf(f * 1.35, 0.0, 1.0) * PI * 0.5)
			mi.scale = Vector3(lerpf(0.55, 1.65, f), lerpf(0.28, 1.38, rise), lerpf(0.55, 1.65, f))
			if smat != null:
				smat.set_shader_parameter("life_alpha", 1.0 - smoothstep(0.45, 1.0, f))
		si -= 1

	for i in range(devastators.size()):
		var d: Dictionary = devastators[i]
		var piv: Node3D = d["pivot"] as Node3D
		if piv == null or not is_instance_valid(piv):
			continue
		var stg: int = int(d["stage"])
		var ext: float = float(d["extent"])

		# Pulse shield hit feedback
		var spulse: float = float(d["shield_pulse"])
		if spulse > 0.0:
			spulse = maxf(0.0, spulse - dt * 2.6)
			d["shield_pulse"] = spulse
			var smat_sh: ShaderMaterial = d["shield_mat"] as ShaderMaterial
			if smat_sh != null:
				smat_sh.set_shader_parameter("hit_pulse", spulse)

		if stg == 1 or stg == 2:
			# Slow menacing crawl forward across the Mon Calamari ocean!
			var fwd: Vector3 = -piv.global_transform.basis.z
			fwd.y = 0.0
			if fwd.length_squared() > 0.001:
				fwd = fwd.normalized()
			piv.position += fwd * float(d["crawl_speed"]) * dt
			# Keep within combat ocean zone
			if piv.position.z > 420.0:
				piv.position.z = 420.0
			var sw_ph: float = float(d["sway_phase"]) + dt * 0.55
			d["sway_phase"] = sw_ph
			var tgt_pitch: float = float(d["cripple_tilt_pitch"]) + sin(sw_ph * 1.3) * 0.65
			var tgt_roll: float = float(d["cripple_tilt_roll"]) + cos(sw_ph) * 0.85
			d["cur_pitch"] = lerpf(float(d["cur_pitch"]), tgt_pitch, 1.0 - exp(-2.4 * dt))
			d["cur_roll"] = lerpf(float(d["cur_roll"]), tgt_roll, 1.0 - exp(-2.4 * dt))
			piv.rotation_degrees = Vector3(float(d["cur_pitch"]), float(d["base_yaw_deg"]), float(d["cur_roll"]))

			# Subtle molten furnace flicker
			var ml: OmniLight3D = d["maw_light"] as OmniLight3D
			if ml != null and is_instance_valid(ml):
				ml.light_energy = 15.0 + 3.5 * sin(sw_ph * 6.2)

			# Fire green heavy turbolasers from dorsal/flank batteries
			if not _neutral_obs:
				_update_devastator_turrets(d, dt)
				_update_devastator_factory(d, dt)
		elif stg == 3:
			# STAGE 3: Physics-based rotational topple under gravity + ocean crash + furnace detonation!
			var tt: float = float(d["topple_t"]) + dt
			d["topple_t"] = tt
			var cp: float = float(d["cur_pitch"])
			var cr: float = float(d["cur_roll"])
			var tilt_deg: float = sqrt(cp * cp + cr * cr)
			var grav_torque: float = 28.0 * sin(deg_to_rad(clampf(tilt_deg + 14.0, 14.0, 88.0)))
			var avp: float = float(d["ang_vel_pitch"]) + float(d["topple_dir_pitch"]) * grav_torque * dt
			var avr: float = float(d["ang_vel_roll"]) + float(d["topple_dir_roll"]) * grav_torque * dt
			# Water drag damps angular speed once hull slams past 72 deg into ocean
			if tilt_deg > 72.0:
				avp *= exp(-3.4 * dt)
				avr *= exp(-3.4 * dt)
			cp = clampf(cp + avp * dt, -92.0, 92.0)
			cr = clampf(cr + avr * dt, -92.0, 92.0)
			d["ang_vel_pitch"] = avp
			d["ang_vel_roll"] = avr
			d["cur_pitch"] = cp
			d["cur_roll"] = cr
			piv.rotation_degrees = Vector3(cp, float(d["base_yaw_deg"]), cr)

			var sv: float = float(d["sink_vel"]) + 15.0 * dt
			if piv.position.y < WATER_Y + 0.08 * ext:
				sv *= exp(-2.8 * dt)
			d["sink_vel"] = sv
			piv.position.y = maxf(WATER_Y - 0.04 * ext, piv.position.y - sv * dt)

			# Dim & sputter furnace suction vortex as it floods with ocean water
			var vm: ShaderMaterial = d["vortex_mat"] as ShaderMaterial
			if vm != null:
				vm.set_shader_parameter("intensity", clampf(1.0 - tt / 2.6, 0.0, 1.0))

			# Massive ocean impact wall-of-water splash as the 350m hull slams into the sea!
			if not bool(d["splash_triggered"]) and tilt_deg >= 26.0:
				d["splash_triggered"] = true
				var splash_dir := Vector3(-float(d["topple_dir_roll"]), 0.0, float(d["topple_dir_pitch"])).normalized()
				var splash_world: Vector3 = piv.global_position + splash_dir * (ext * 0.34)
				_spawn_ocean_splash(splash_world, ext * 0.24, 3.2)
				_spawn_ocean_splash(splash_world + Vector3(ext * 0.14, 0.0, -ext * 0.12), ext * 0.18, 2.8)
				FlightAudio.play_sfx_3d(splash_world, "exp_capital", 1.5, 2200.0)

			# Cascading multi-stage molecular-furnace chain explosions ripping across the toppling dreadnought!
			var ccd: float = float(d["chain_cd"]) - dt
			if ccd <= 0.0 and _vfx != null:
				ccd = 0.22 if tt < 3.6 else 0.40
				var rand_loc := Vector3(
					_rng.randf_range(-0.26, 0.26) * ext,
					_rng.randf_range(-0.18, 0.28) * ext,
					_rng.randf_range(-0.38, 0.34) * ext
				)
				var boom_wp: Vector3 = piv.to_global(rand_loc)
				var b_scale: float = _rng.randf_range(5.2, 9.8)
				var b_col := Color(1.0, 0.54, 0.14) if (_rng.randf() < 0.72) else Color(1.0, 0.82, 0.34)
				_vfx.spawn_explosion(boom_wp, b_scale, b_col, true)
			d["chain_cd"] = ccd

			# Climax Molecular Furnace Core Detonation!
			if not bool(d["final_boom_done"]) and tt >= 4.1:
				d["final_boom_done"] = true
				d["stage"] = 4
				devastators_destroyed += 1
				var vm_node: MeshInstance3D = d["vortex_mesh"] as MeshInstance3D
				if vm_node != null and is_instance_valid(vm_node):
					vm_node.visible = false
				var ml2: OmniLight3D = d["maw_light"] as OmniLight3D
				if ml2 != null and is_instance_valid(ml2):
					ml2.light_energy = 2.5
				var core_wp: Vector3 = piv.global_position + Vector3(0.0, 18.0, 0.0)
				if _vfx != null:
					_vfx.spawn_explosion(core_wp, 15.0, Color(1.0, 0.58, 0.16), true)
					_vfx.spawn_explosion(core_wp + Vector3(42.0, 22.0, -35.0), 11.5, Color(1.0, 0.42, 0.10), true)
					_vfx.spawn_explosion(core_wp + Vector3(-45.0, 14.0, 32.0), 10.5, Color(1.0, 0.76, 0.28), true)
				_spawn_ocean_splash(core_wp, ext * 0.32, 3.6)
				FlightAudio.play_sfx_3d(core_wp, "exp_capital", 2.5, 2600.0)
				_surface_root.add_child(CinemaFX.build_smoke_plumes(
					[Vector3(core_wp.x, WATER_Y + 6.0, core_wp.z)],
					Color(0.10, 0.09, 0.09), Color(0.32, 0.28, 0.26), Color(1.0, 0.44, 0.12), 420.0, 1.55
				))
				ticket_delta_requested.emit("empire", 35)
				if devastators_destroyed >= devastators.size():
					notice_requested.emit("ALL WORLD DEVASTATORS DESTROYED! MON CALAMARI IS SAVED!", Color(0.32, 1.0, 0.62), 6.0)
					ticket_delta_requested.emit("empire", 120)
				else:
					notice_requested.emit("%s DESTROYED! (%d/%d WORLD DEVASTATORS DOWN)" % [str(d["name"]), devastators_destroyed, devastators.size()], Color(1.0, 0.78, 0.24), 4.5)

func _update_devastator_turrets(d: Dictionary, dt: float) -> void:
	if _vfx == null:
		return
	var cd: float = float(d["turret_cd"]) - dt
	if cd > 0.0:
		d["turret_cd"] = cd
		return
	d["turret_cd"] = _rng.randf_range(0.55, 1.15)
	var piv: Node3D = d["pivot"] as Node3D
	var target_pos: Vector3 = Vector3.ZERO
	var best_d2: float = 1400.0 * 1400.0
	var has_t: bool = false
	if _player != null and is_instance_valid(_player) and _player_faction != "empire":
		var pd2: float = piv.global_position.distance_squared_to(_player.global_position)
		if pd2 < best_d2:
			best_d2 = pd2
			target_pos = _player.global_position
			has_t = true
	for a in _ally_units:
		if a != null and is_instance_valid(a):
			var ad2: float = piv.global_position.distance_squared_to(a.global_position)
			if ad2 < best_d2:
				best_d2 = ad2
				target_pos = a.global_position
				has_t = true
	if not has_t:
		return
	var bats: Array = d["batteries"] as Array
	if bats.is_empty():
		return
	var b_loc: Vector3 = bats[_rng.randi() % bats.size()] as Vector3
	var muz_wp: Vector3 = piv.to_global(b_loc)
	var aim_dir: Vector3 = (target_pos + Vector3(_rng.randf_range(-18.0, 18.0), _rng.randf_range(-12.0, 12.0), _rng.randf_range(-18.0, 18.0)) - muz_wp).normalized()
	_vfx.fire_bolt(muz_wp, aim_dir, 460.0, Color(0.24, 1.0, 0.30), 2.4, 2.8, "empire", 14.0, false)

func _update_devastator_factory(d: Dictionary, dt: float) -> void:
	var fcd: float = float(d["factory_cd"]) - dt
	if fcd > 0.0:
		d["factory_cd"] = fcd
		return
	d["factory_cd"] = 22.0
	var piv: Node3D = d["pivot"] as Node3D
	var ext: float = float(d["extent"])
	var launch_wp: Vector3 = piv.to_global(Vector3(0.0, -0.04 * ext, -0.48 * ext))
	var fwd: Vector3 = -piv.global_transform.basis.z
	spawn_tie_droid_requested.emit(launch_wp, fwd)

func trigger_topple_preview(dev_idx: int = 0) -> Dictionary:
	# Deterministic helper for automated selftest & visual verification screenshots:
	# Runs exact Stage 1 -> Stage 2 -> Stage 3 sequence and advances physics topple to mid-crash!
	var res: Dictionary = {"shield_blocked": false, "shield_down": false, "feet_broken": 0, "toppling": false}
	if dev_idx < 0 or dev_idx >= devastators.size():
		return res
	var d: Dictionary = devastators[dev_idx]
	var feet: Array = d["feet"] as Array
	if not feet.is_empty():
		var f0: ExtendedTheaters.ReactorCoreTarget = feet[0]["target"] as ExtendedTheaters.ReactorCoreTarget
		var hp_before: float = f0.hp
		f0.apply_hit(80.0, true)
		res["shield_blocked"] = (f0.hp == hp_before and f0.shielded)
	var sg: ExtendedTheaters.ReactorCoreTarget = d["shield_gen"] as ExtendedTheaters.ReactorCoreTarget
	if sg != null and is_instance_valid(sg) and sg.alive:
		sg.apply_hit(999.0, true)
	res["shield_down"] = (int(d["stage"]) == 2)
	if feet.size() >= 2:
		(feet[0]["target"] as ExtendedTheaters.ReactorCoreTarget).apply_hit(999.0, true)
		(feet[2]["target"] as ExtendedTheaters.ReactorCoreTarget).apply_hit(999.0, true)
	res["feet_broken"] = int(d["feet_destroyed"])
	res["toppling"] = (int(d["stage"]) == 3)
	for _k in range(72):
		update_battle(0.033, false)
	res["tilt_deg"] = sqrt(float(d["cur_pitch"]) * float(d["cur_pitch"]) + float(d["cur_roll"]) * float(d["cur_roll"]))
	return res
