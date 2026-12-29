extends Node3D

# Godot Squadrons (v0.4.0) - Rogue Squadron & Classic Flight Missions Scene (16 Missions).
# Uses photorealistic AI skybox planets & seamless Orbit <-> Atmosphere transitions.
# Strictly 7-bit ASCII.

var _world_env: WorldEnvironment
var _key_sun: DirectionalLight3D
var _fill: DirectionalLight3D
var _vfx: SpaceVFX
var _hud: FlightHUD
var _player: PlayerStarfighter
var _player2: PlayerStarfighter = null
var _hud2: FlightHUD = null
var _split_layer: CanvasLayer = null
var _split_bg: ColorRect = null
var _split_box: BoxContainer = null
var _svc1: SubViewportContainer = null
var _svc2: SubViewportContainer = null
var _sv1: SubViewport = null
var _sv2: SubViewport = null
var _shared_overlay_layer: CanvasLayer = null
var _mission: Dictionary = {}
var _planet_key: String = "tatooine"
const WATER_LIGHTNING_SCR := preload("res://scripts/vfx/water_lightning_fx.gd")
const HYPERSPACE_ARRIVAL_SCR := preload("res://scripts/vfx/hyperspace_arrival.gd")
const MOBILE_TOUCH_SCR := preload("res://scripts/ui/mobile_touch_controls.gd")
const COCKPIT_LENS_SCR := preload("res://scripts/vfx/cockpit_lens_fx.gd")
const STARSHIP_CRASH_SCR := preload("res://scripts/vfx/starship_crash_fx.gd")
const STAR_WARS_WIPE_SCR := preload("res://scripts/ui/star_wars_wipe.gd")

var _touch_controls: MobileTouchControls = null
var _lens_fx: CockpitLensFX = null
var _crash_fx: StarshipCrashFX = null
var _sw_wipe: StarWarsWipe = null
var _complete_fly_t: float = 0.0
var _complete_wiped: bool = false
var _mission_paused: bool = false
var _mobile_drs_timer: float = 0.0
var _mobile_drs_ema_fps: float = 60.0
var _mobile_drs_cooldown: float = 0.0

var _surface_root: Node3D = null
var _atmo_transition: AtmosphereTransition = null
var _water_lightning: Node3D = null
var _hyperspace_arrival: Node3D = null
var _engaged: bool = false
var _wave: int = 1
var _max_waves: int = 3
var _enemy_units: Array[Node3D] = []
var _radar_contacts: Array = []
var _complete: bool = false
var _elapsed: float = 0.0
var _prev_collision_pos: Dictionary = {}
var _scene_unique_heroes: Dictionary = {}
var _pending_col_jobs: Array[Dictionary] = []
var _hs_prestage_held: bool = false
var _hs_prestage_frozen: bool = false

func _ready() -> void:
	process_priority = 5
	_mission = ShipCatalog.get_mission(SquadronState.selected_mission_id)
	_max_waves = int(_mission.get("waves", 3))
	var mid: String = str(_mission.get("id", ""))
	if mid == "rs_jade_moon":
		_planet_key = "jade_moon"
	elif mid == "rs_balmorra":
		_planet_key = "balmorra"
	else:
		_planet_key = str(_mission.get("theater_env", "tatooine"))

	FlightAudio.set_hangar_ambience(false)
	var arrive_music_m: bool = SquadronState.arriving_from_hyperspace and not VRManager.is_vr_or_preview()
	if not arrive_music_m:
		FlightAudio.play_theater_music(_planet_key, SquadronState.explorer_mode, 0.85)

	_world_env = WorldEnvironment.new()
	add_child(_world_env)
	_key_sun = DirectionalLight3D.new()
	add_child(_key_sun)
	_fill = DirectionalLight3D.new()
	add_child(_fill)
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, _planet_key)
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	VRManager.apply_vr_graphics(_world_env, _key_sun, get_viewport())
	if not VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.connect(_on_vr_state_changed)

	_surface_root = Node3D.new()
	_surface_root.name = "SurfaceWorld"
	add_child(_surface_root)

	_vfx = SpaceVFX.new()
	_vfx.player_neutral = SquadronState.explorer_mode
	_vfx.player_landed_hit.connect(_on_player_intervened)
	_vfx.explosion_spawned.connect(_on_explosion_spawned)
	add_child(_vfx)

	_lens_fx = COCKPIT_LENS_SCR.new()
	add_child(_lens_fx)
	_crash_fx = STARSHIP_CRASH_SCR.new()
	add_child(_crash_fx)
	_sw_wipe = STAR_WARS_WIPE_SCR.new()
	add_child(_sw_wipe)

	_hud = FlightHUD.new()
	add_child(_hud)
	_hud.open_hangar.connect(func(): SquadronState.go_to("res://scenes/main_menu.tscn"))
	_hud.open_galaxy_map.connect(func(): SquadronState.go_to("res://scenes/main_menu.tscn"))
	_hud.ability_clicked.connect(func(slot: int): _player.trigger_ability(slot))
	_hud.pause_toggled.connect(func(is_p: bool):
		_mission_paused = is_p
		if _player != null: _player.set_paused(is_p)
		if _player2 != null: _player2.set_paused(is_p)
		if _touch_controls != null: _touch_controls.set_suppressed(is_p)
	)
	_hud.splitscreen_settings_changed.connect(_apply_splitscreen_layout)
	_hud.mobile_gfx_changed.connect(func():
		CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	)
	_hud.mobile_controls_changed.connect(func():
		if _touch_controls != null: _touch_controls.sync_visibility(true)
	)
	_hud.camera_toggle_requested.connect(func():
		if _player != null: _player.cycle_camera()
	)

	_player = PlayerStarfighter.new()
	_player.player_index = 0
	_player.input_device = SquadronState.p1_input_device if (SquadronState.splitscreen_enabled and not VRManager.is_vr_or_preview()) else "auto"
	_player.enable_engine_audio = true
	_player.add_to_group("player")
	_player.spawn_pos = Vector3(0.0, 118.0, 380.0)
	_player.position = _player.spawn_pos
	add_child(_player)
	var ship_id: String = SquadronState.selected_ship_id if not SquadronState.selected_ship_id.is_empty() else str(_mission.get("ship", "xwing"))
	_player.setup(ship_id, SquadronState.selected_faction, _vfx)
	_player.set_crash_fx(_crash_fx, _planet_key in ["coruscant", "death_star", "endor_executor"], -148.0 if _planet_key == "scarif" else -135.0, _planet_key == "scarif" or _planet_key == "kamino")
	_vfx.register_target(_player)

	_build_mission_world()
	_spawn_mission_forces()
	var arrive_m: bool = SquadronState.arriving_from_hyperspace and not VRManager.is_vr_or_preview()
	_pending_col_jobs.clear()
	if arrive_m:
		if _surface_root != null:
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(_surface_root, 2, false, 2.5))
		for ch_m in get_children():
			if not (ch_m is Node3D) or ch_m == _surface_root or ch_m is SquadronCapital:
				continue
			if CollisionBaker.is_non_solid_node(ch_m):
				continue
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(ch_m as Node3D, 2, false, 2.5))
	else:
		if _surface_root != null:
			CollisionBaker.attach_mesh_colliders(_surface_root, 2, false, 2.5)
		for ch_m in get_children():
			if not (ch_m is Node3D) or ch_m == _surface_root or ch_m is SquadronCapital:
				continue
			if CollisionBaker.is_non_solid_node(ch_m):
				continue
			CollisionBaker.attach_mesh_colliders(ch_m as Node3D, 2, false, 2.5)
	if SquadronState.splitscreen_enabled and not VRManager.is_vr_or_preview() and not SquadronState.is_mobile_platform():
		_setup_mission_splitscreen()
	_player.set_enemy_targets(_enemy_units)
	_seed_action()

	var prof := CinemaFX.get_theater_profile(_planet_key)
	if not bool(prof.get("orbital_start", false)):
		_atmo_transition = AtmosphereTransition.new()
		add_child(_atmo_transition)
		_atmo_transition.setup(_world_env, _key_sun, _fill, _player, _surface_root, _planet_key, null, false)

	if _planet_key in ["umbara", "kamino", "death_star", "hoth_asteroids", "sullust"]:
		_player.set_headlights_enabled(true, true)
		if _player2 != null:
			_player2.set_headlights_enabled(true, true)

	var pre_warm_m: bool = SquadronState.hyperspace_prestaging and not VRManager.is_vr_or_preview()
	if SquadronState.arriving_from_hyperspace and not VRManager.is_vr_or_preview():
		SquadronState.arriving_from_hyperspace = false
		_hyperspace_arrival = HYPERSPACE_ARRIVAL_SCR.new()
		add_child(_hyperspace_arrival)
		if _hyperspace_arrival.has_signal("arrival_exited_hyperspace"):
			_hyperspace_arrival.connect("arrival_exited_hyperspace", func():
				FlightAudio.play_theater_music(_planet_key, SquadronState.explorer_mode, 1.25)
			)
		if _hyperspace_arrival.has_method("set_world_ready"):
			_hyperspace_arrival.call("set_world_ready", _pending_col_jobs.is_empty())
		_hyperspace_arrival.call("start_arrival", _player, _planet_key, SquadronState.selected_faction, SquadronState.selected_era, bool(prof.get("orbital_start", false)), pre_warm_m)

	_hud.set_explorer_status(SquadronState.explorer_mode, _engaged)
	_hud.visible = (not VRManager.is_vr_or_preview()) and (not pre_warm_m)
	if not VRManager.is_vr_or_preview() and (SquadronState.is_mobile_platform() or not SquadronState.splitscreen_enabled):
		_touch_controls = MOBILE_TOUCH_SCR.new()
		add_child(_touch_controls)
		_touch_controls.setup(_player, _hud)
		if pre_warm_m:
			_touch_controls.set_suppressed(true)
		if not SquadronState.active_input_mode_changed.is_connected(_on_mobile_input_mode_changed):
			SquadronState.active_input_mode_changed.connect(_on_mobile_input_mode_changed)
		if not SquadronState.mobile_settings_changed.is_connected(_on_mobile_settings_changed):
			SquadronState.mobile_settings_changed.connect(_on_mobile_settings_changed)
	if pre_warm_m:
		_hs_prestage_held = true
		_hs_prestage_frozen = false
		_set_mission_prestage_frozen(true)

func _set_mission_prestage_frozen(frozen: bool) -> void:
	if _player != null and is_instance_valid(_player):
		_player.paused = frozen
		if frozen:
			FlightAudio.stop_engine()
	if _player2 != null and is_instance_valid(_player2):
		_player2.paused = frozen
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.set_process(not frozen)
	for eu in _enemy_units:
		if eu != null and is_instance_valid(eu):
			eu.set_process(not frozen)
			eu.set_physics_process(not frozen)
	if _hud != null and is_instance_valid(_hud):
		_hud.visible = (not frozen) and (not VRManager.is_vr_or_preview())
	if _hud2 != null and is_instance_valid(_hud2):
		_hud2.visible = (not frozen) and (not VRManager.is_vr_or_preview())
	if _touch_controls != null and is_instance_valid(_touch_controls):
		_touch_controls.set_suppressed(frozen)

func is_prestage_world_ready() -> bool:
	var caps_ok: bool = (_hyperspace_arrival == null) or (not is_instance_valid(_hyperspace_arrival)) or (not _hyperspace_arrival.has_method("is_all_capitals_prepped")) or bool(_hyperspace_arrival.call("is_all_capitals_prepped"))
	return _pending_col_jobs.is_empty() and caps_ok

func set_hyperspace_tunnel_freeze(frozen: bool) -> void:
	_hs_prestage_frozen = frozen
	visible = not frozen

func release_from_hyperspace() -> void:
	_hs_prestage_held = false
	_hs_prestage_frozen = false
	visible = true
	_set_mission_prestage_frozen(false)
	if _player != null and is_instance_valid(_player) and _player.enable_engine_audio:
		FlightAudio.start_engine(_player.ship_id)
	if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_prestage_hold"):
		_hyperspace_arrival.call("set_prestage_hold", false)
	else:
		FlightAudio.play_theater_music(_planet_key, SquadronState.explorer_mode, 1.15)

func _setup_mission_splitscreen() -> void:
	var p2_ship: String = SquadronState.p2_ship_id if ShipCatalog.SHIPS.has(SquadronState.p2_ship_id) else str(_mission.get("ship", "ywing"))
	_player2 = PlayerStarfighter.new()
	_player2.player_index = 1
	_player2.input_device = SquadronState.p2_input_device
	_player2.enable_engine_audio = false
	_player2.add_to_group("player")
	_player2.spawn_pos = _player.spawn_pos + Vector3(32.0, -4.0, 14.0)
	_player2.position = _player2.spawn_pos
	add_child(_player2)
	_player2.setup(p2_ship, SquadronState.selected_faction, _vfx)
	_player2.set_enemy_targets(_enemy_units)
	_player2.player_damaged.connect(func(d: float):
		if _hud2 != null: _hud2.notify_damage(d <= 0.0)
	)
	_player2.hud_notice.connect(func(msg: String, col: Color, dur: float):
		if _hud2 != null: _hud2.show_notice(msg, col, dur)
	)
	_vfx.register_target(_player2)
	_radar_contacts.append({"node": _player2, "team": "ally"})

	_shared_overlay_layer = CanvasLayer.new()
	_shared_overlay_layer.layer = 30
	add_child(_shared_overlay_layer)
	for ov in _hud.get_shared_overlays():
		if ov.get_parent() != null:
			ov.get_parent().remove_child(ov)
		_shared_overlay_layer.add_child(ov)

	_split_layer = CanvasLayer.new()
	_split_layer.layer = 5
	add_child(_split_layer)
	_split_bg = ColorRect.new()
	_split_bg.color = Color(0.10, 0.48, 0.88, 1.0)
	_split_bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	_split_layer.add_child(_split_bg)
	_split_box = HBoxContainer.new() if SquadronState.splitscreen_layout == "vertical" else VBoxContainer.new()
	_split_box.set_anchors_preset(Control.PRESET_FULL_RECT)
	_split_box.add_theme_constant_override("separation", 4)
	_split_bg.add_child(_split_box)

	var shared_w3d := get_viewport().world_3d
	_svc1 = SubViewportContainer.new()
	_svc1.stretch = true
	_svc1.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_svc1.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_split_box.add_child(_svc1)
	_sv1 = SubViewport.new()
	_sv1.world_3d = shared_w3d
	_sv1.transparent_bg = false
	_sv1.msaa_3d = Viewport.MSAA_2X
	_sv1.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_svc1.add_child(_sv1)

	_svc2 = SubViewportContainer.new()
	_svc2.stretch = true
	_svc2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_svc2.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_split_box.add_child(_svc2)
	_sv2 = SubViewport.new()
	_sv2.world_3d = shared_w3d
	_sv2.transparent_bg = false
	_sv2.msaa_3d = Viewport.MSAA_2X
	_sv2.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_svc2.add_child(_sv2)

	_player.attach_camera_to_viewport(_sv1)
	_player2.attach_camera_to_viewport(_sv2)

	if _hud.get_parent() != null:
		_hud.get_parent().remove_child(_hud)
	_sv1.add_child(_hud)

	_hud2 = FlightHUD.new()
	_sv2.add_child(_hud2)
	_hud2.ability_clicked.connect(func(slot: int):
		if _player2 != null: _player2.trigger_ability(slot)
	)
	_hud2.set_explorer_status(SquadronState.explorer_mode, _engaged)
	_apply_splitscreen_layout()

func _apply_splitscreen_layout() -> void:
	if _split_bg == null or _svc1 == null or _svc2 == null:
		return
	var want_vert: bool = (SquadronState.splitscreen_layout == "vertical")
	var is_vert: bool = (_split_box is HBoxContainer)
	if want_vert != is_vert:
		var old_box := _split_box
		var new_box: BoxContainer = HBoxContainer.new() if want_vert else VBoxContainer.new()
		new_box.set_anchors_preset(Control.PRESET_FULL_RECT)
		new_box.add_theme_constant_override("separation", 4)
		_split_bg.add_child(new_box)
		old_box.remove_child(_svc1)
		old_box.remove_child(_svc2)
		new_box.add_child(_svc1)
		new_box.add_child(_svc2)
		old_box.queue_free()
		_split_box = new_box
	if _player != null:
		_player.set_input_device(SquadronState.p1_input_device)
		if _player.cam_mode != SquadronState.default_cam_mode:
			_player.set_camera_mode(SquadronState.default_cam_mode, false)
	if _player2 != null:
		_player2.set_input_device(SquadronState.p2_input_device)
		if _player2.cam_mode != SquadronState.p2_cam_mode:
			_player2.set_camera_mode(SquadronState.p2_cam_mode, false)
	if _hud != null:
		_hud.set_split_pane(0, "P1  |  " + SquadronState.get_input_device_label(SquadronState.p1_input_device, true), SquadronState.p1_input_device, true)
	if _hud2 != null:
		_hud2.set_split_pane(1, "P2  |  " + SquadronState.get_input_device_label(SquadronState.p2_input_device, true), SquadronState.p2_input_device, false)

func _on_vr_state_changed(active: bool, preview_mode: bool) -> void:
	var in_vr: bool = active or preview_mode
	if _hud != null:
		_hud.visible = not in_vr
	if in_vr:
		VRManager.apply_vr_graphics(_world_env, _key_sun, get_viewport())
	else:
		CinemaFX.apply_theater(_world_env, _key_sun, _fill, _planet_key)

func _exit_tree() -> void:
	FlightAudio.stop_engine()
	FlightAudio.stop_atmosphere_fx()
	if VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.disconnect(_on_vr_state_changed)
	if SquadronState.active_input_mode_changed.is_connected(_on_mobile_input_mode_changed):
		SquadronState.active_input_mode_changed.disconnect(_on_mobile_input_mode_changed)
	if SquadronState.mobile_settings_changed.is_connected(_on_mobile_settings_changed):
		SquadronState.mobile_settings_changed.disconnect(_on_mobile_settings_changed)
	ShipCatalog.clear_scene_cache()

func _on_mobile_input_mode_changed(_mode: String) -> void:
	if _touch_controls != null:
		_touch_controls.sync_visibility(true)

func _on_mobile_settings_changed() -> void:
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	if _touch_controls != null:
		_touch_controls.sync_visibility(false)

func _update_mobile_drs(delta: float) -> void:
	if not SquadronState.is_mobile_mode() or VRManager.is_vr_or_preview() or _mission_paused:
		return
	var fps_now := clampf(1.0 / maxf(0.004, delta), 5.0, 120.0)
	_mobile_drs_ema_fps = lerpf(_mobile_drs_ema_fps, fps_now, 0.08)
	_mobile_drs_cooldown = maxf(0.0, _mobile_drs_cooldown - delta)
	_mobile_drs_timer += delta
	if _mobile_drs_timer < 1.2 or _mobile_drs_cooldown > 0.0:
		return
	_mobile_drs_timer = 0.0
	var vp := get_viewport()
	if vp == null:
		return
	var spec: Dictionary = CinemaFX.get_mobile_gfx_spec()
	var max_s: float = float(spec["scale"])
	var min_s: float = float(spec["min_scale"])
	if _mobile_drs_ema_fps < 27.0 and vp.scaling_3d_scale > min_s + 0.02:
		vp.scaling_3d_scale = maxf(min_s, vp.scaling_3d_scale - 0.06)
		_mobile_drs_cooldown = 2.0
	elif _mobile_drs_ema_fps > 52.0 and vp.scaling_3d_scale < max_s - 0.02:
		vp.scaling_3d_scale = minf(max_s, vp.scaling_3d_scale + 0.04)
		_mobile_drs_cooldown = 6.0

func _on_player_intervened() -> void:
	_hud.notify_hit_confirm()
	if not SquadronState.explorer_mode or _engaged:
		return
	_engaged = true
	_vfx.player_neutral = false
	for u in _enemy_units:
		if is_instance_valid(u):
			u.set("neutral_observer", false)
	_hud.set_explorer_status(true, true)

func _add_wingman(ship_id: String, pos: Vector3, rot_deg: Vector3) -> void:
	if ShipCatalog.is_unique_hero_ship(ship_id):
		var p1_m: bool = (ship_id == SquadronState.selected_ship_id)
		var p2_m: bool = (SquadronState.splitscreen_enabled and ship_id == SquadronState.p2_ship_id)
		if p1_m or p2_m or _scene_unique_heroes.has(ship_id):
			var sp_o := ShipCatalog.get_ship(ship_id)
			ship_id = "tie_fighter" if str(sp_o.get("faction", "alliance")) == "empire" else "xwing"
	var sp := ShipCatalog.get_ship(ship_id)
	var m := ShipCatalog.instantiate_glb(str(sp["glb"]), float(sp["extent"]), float(sp.get("rot_y", 180.0)), true, sp, true)
	m.name = "HeroWingman_" + ship_id
	m.position = pos
	m.rotation_degrees = rot_deg
	_surface_root.add_child(m)
	if ShipCatalog.is_unique_hero_ship(ship_id):
		_scene_unique_heroes[ship_id] = m

func _build_mission_world() -> void:
	var env_id: String = str(_mission.get("theater_env", "tatooine"))
	match env_id:
		"tatooine", "kessel":
			var sand := CinemaFX.build_textured_terrain(
				"res://assets/terrain/tatooine_sand", Color(0.58, 0.42, 0.24), Color(0.86, 0.70, 0.44), 4800.0, 92.0, 96, -9999.0
			)
			sand.position.y = -115.0
			_surface_root.add_child(sand)
			var town_specs: Array = [
				[Vector3(-310.0, -96.0, -290.0), 460.0, 26.0],
				[Vector3(120.0, -96.0, -340.0), 360.0, -68.0],
				[Vector3(-90.0, -98.0, -540.0), 410.0, 115.0],
				[Vector3(-420.0, -96.0, -490.0), 320.0, -142.0],
				[Vector3(260.0, -98.0, -590.0), 290.0, 48.0],
				[Vector3(-15.0, -96.0, -210.0), 260.0, 162.0],
			]
			for ts in town_specs:
				var tw_node := ShipCatalog.instantiate_glb("res://assets/env/tatooine_kitbash.glb", float(ts[1]), float(ts[2]))
				ShipCatalog.apply_albedo_skin(tw_node, "res://assets/env/skins/tatooine_kitbash_tatooine_sand_albedo.jpg")
				tw_node.position = ts[0]
				_surface_root.add_child(tw_node)
			_build_mos_eisley_settlement()
			for i in range(8):
				var vap := ShipCatalog.instantiate_glb("res://assets/env/vaporator.glb", 42.0, float(i) * 45.0)
				ShipCatalog.apply_albedo_skin(vap, "res://assets/env/skins/vaporator_tatooine_sand_albedo.jpg")
				vap.position = Vector3(-280.0 + float(i) * 86.0, -100.0, -175.0 - float(i % 3) * 115.0)
				_surface_root.add_child(vap)
			for i in range(6):
				var rk := ShipCatalog.instantiate_glb("res://assets/env/desert_rocks.glb", 420.0 + float(i % 2) * 120.0, float(i) * 62.0)
				ShipCatalog.apply_albedo_skin(rk, "res://assets/env/skins/desert_rocks_tatooine_sand_albedo.jpg")
				rk.position = Vector3(-920.0 + float(i) * 370.0, -86.0, -820.0 - float(i % 2) * 240.0)
				_surface_root.add_child(rk)
			_add_wingman(str(_mission.get("ship", "xwing")), Vector3(68.0, 142.0, 210.0), Vector3(-6.0, -16.0, 24.0))
			_add_wingman("tie_fighter", Vector3(-52.0, 146.0, 110.0), Vector3(12.0, 158.0, -28.0))
		"sullust":
			var lava := CinemaFX.build_textured_terrain(
				"res://assets/terrain/sullust_basalt", Color(0.14, 0.12, 0.12), Color(0.36, 0.24, 0.18), 4200.0, 105.0, 92, -9999.0
			)
			lava.position.y = -125.0
			_surface_root.add_child(lava)
			for i in range(4):
				var rk := ShipCatalog.instantiate_glb("res://assets/env/desert_rocks.glb", 320.0, float(i) * 85.0)
				ShipCatalog.apply_albedo_skin(rk, "res://assets/env/skins/desert_rocks_sullust_basalt_albedo.jpg")
				rk.position = Vector3(-580.0 + float(i) * 380.0, -112.0, -560.0)
				_surface_root.add_child(rk)
		"hoth":
			var snow := CinemaFX.build_textured_terrain(
				"res://assets/terrain/hoth_snow", Color(0.46, 0.58, 0.74), Color(0.84, 0.90, 0.96), 4600.0, 95.0, 92, -9999.0
			)
			snow.position.y = -110.0
			_surface_root.add_child(snow)
			var ridge := ShipCatalog.instantiate_glb("res://assets/env/alpine_glarus.glb", 1120.0, 16.0)
			ShipCatalog.apply_albedo_skin(ridge, "res://assets/env/skins/alpine_glarus_hoth_snow_albedo.jpg")
			ridge.position = Vector3(0.0, -55.0, -1080.0)
			_surface_root.add_child(ridge)
			for i in range(3):
				var atat := ShipCatalog.instantiate_glb("res://assets/fotg/atat.glb", 92.0, 180.0)
				atat.position = Vector3(-220.0 + float(i) * 220.0, -60.0, -320.0)
				_surface_root.add_child(atat)
		"mon_calamari", "chandrila", "corellia", "thyferra":
			var land := CinemaFX.build_textured_terrain(
				"res://assets/terrain/tython_meadow", Color(0.14, 0.34, 0.18), Color(0.58, 0.62, 0.42), 4200.0, 56.0, 92, -8.0 if env_id == "mon_calamari" else -9999.0
			)
			if env_id == "mon_calamari":
				for lch in land.get_children():
					if lch is MeshInstance3D and (lch as MeshInstance3D).material_override is ShaderMaterial:
						(lch as MeshInstance3D).visible = false
						lch.queue_free()
			land.position.y = -140.0
			_surface_root.add_child(land)
			if env_id == "mon_calamari":
				_water_lightning = WATER_LIGHTNING_SCR.new()
				_surface_root.add_child(_water_lightning)
				_water_lightning.call("setup_ocean", _surface_root, "scarif", -148.0, Vector3(-0.32, 0.44, -0.84).normalized(), Color(0.68, 0.88, 0.98))
		"bespin_sunset":
			var clouds := CinemaFX.build_cloud_sea(
				9600.0, Color(1.0, 0.80, 0.46), Color(0.84, 0.46, 0.20), Color(0.28, 0.14, 0.14), Color(1.0, 0.90, 0.60)
			)
			clouds.position = Vector3(0.0, -345.0, -800.0)
			_surface_root.add_child(clouds)
			var vol_t := CinemaFX.build_volumetric_cloud_banks({
				"top": Color(1.0, 0.91, 0.62),
				"mid": Color(0.86, 0.46, 0.22),
				"shadow": Color(0.28, 0.14, 0.20),
				"sun_tint": Color(1.0, 0.88, 0.56),
				"haze": Color(0.98, 0.62, 0.26),
				"sun_dir": Vector3(-0.48, 0.24, -0.84),
			}, 29)
			_surface_root.add_child(vol_t)
		_:
			# Orbital missions (jade_moon, balmorra, coruscant) use the photorealistic AI skybox planet directly.
			pass

	var prof_m := CinemaFX.get_theater_profile(_planet_key)
	if not bool(prof_m.get("orbital_start", false)) and env_id != "tatooine" and env_id != "bespin_sunset":
		var sky_bat := CinemaFX.build_skybox_battle(_planet_key, "gcw", prof_m.get("sun_dir", Vector3(-0.32, 0.44, -0.84)), prof_m.get("fog_col", Color(0.86, 0.72, 0.52)))
		_surface_root.add_child(sky_bat)

func _build_mos_eisley_settlement() -> void:
	# Weathered sandstone masonry compounds with recessed dark arches & stepped parapets (zero bare cylinders!)
	var rng := RandomNumberGenerator.new()
	rng.seed = 197705
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.84, 0.70, 0.50)
	mat.roughness = 0.90
	var alb := CinemaFX._load_tex("res://assets/terrain/tatooine_sand.jpg")
	var nrm := CinemaFX._load_tex("res://assets/textures/imperial_hull_normal.jpg")
	if alb != null:
		mat.albedo_texture = alb
	if nrm != null:
		mat.normal_enabled = true
		mat.normal_texture = nrm
		mat.normal_scale = 1.15
	mat.uv1_triplanar = true
	mat.uv1_world_triplanar = true
	mat.uv1_scale = Vector3(0.032, 0.032, 0.032)

	var dark_mat := mat.duplicate() as StandardMaterial3D
	dark_mat.albedo_color = Color(0.62, 0.48, 0.34)
	var arch_mat := StandardMaterial3D.new()
	arch_mat.albedo_color = Color(0.14, 0.10, 0.07)
	arch_mat.roughness = 0.98

	var center := Vector3(-140.0, -108.0, -340.0)
	for i in range(20):
		var ang := float(i) * 2.39996 + rng.randf_range(-0.18, 0.18)
		var rad := rng.randf_range(95.0, 410.0)
		var px := center.x + cos(ang) * rad
		var pz := center.z + sin(ang) * rad
		var cw := rng.randf_range(34.0, 68.0)
		var cd := rng.randf_range(28.0, 58.0)
		var ch := rng.randf_range(16.0, 34.0)
		var cy_rot := rng.randf() * TAU

		var blk := MeshInstance3D.new()
		var bx := BoxMesh.new(); bx.size = Vector3(cw, ch, cd)
		blk.mesh = bx; blk.position = Vector3(px, center.y + ch * 0.44, pz); blk.rotation.y = cy_rot
		blk.material_override = mat
		_surface_root.add_child(blk)

		# Stepped sandstone parapet cap + recessed dark entry alcoves
		var cap := MeshInstance3D.new()
		var cxm := BoxMesh.new(); cxm.size = Vector3(cw * 0.84, 4.8, cd * 0.84)
		cap.mesh = cxm; cap.position = Vector3(px, center.y + ch * 0.94 + 1.8, pz); cap.rotation.y = cy_rot
		cap.material_override = dark_mat
		_surface_root.add_child(cap)

		var upper := MeshInstance3D.new()
		var uxm := BoxMesh.new(); uxm.size = Vector3(cw * 0.46, 6.2, cd * 0.46)
		upper.mesh = uxm; upper.position = Vector3(px, center.y + ch * 0.94 + 6.8, pz); upper.rotation.y = cy_rot
		upper.material_override = mat
		_surface_root.add_child(upper)

		for side in [-1.0, 1.0]:
			var alc := MeshInstance3D.new()
			var am := BoxMesh.new(); am.size = Vector3(cw * 0.22, ch * 0.48, 2.8)
			alc.mesh = am
			var off := Vector3(side * cw * 0.20, 0.0, cd * 0.50).rotated(Vector3.UP, cy_rot)
			alc.position = Vector3(px + off.x, center.y + ch * 0.26, pz + off.z)
			alc.rotation.y = cy_rot
			alc.material_override = arch_mat
			_surface_root.add_child(alc)

func _recommended_mission_cap_extent(glb_path: String) -> float:
	var fname := glb_path.get_file().to_lower()
	if "isd" in fname:
		return 900.0
	if "homeone" in fname:
		return 880.0
	if "victory1" in fname:
		return 820.0
	if "mc40" in fname:
		return 460.0
	if "nebulon" in fname:
		return 300.0
	if "arquitens" in fname:
		return 275.0
	if "cr90" in fname:
		return 220.0
	if "gr75" in fname:
		return 200.0
	if "gozanti" in fname:
		return 190.0
	return 260.0

func _spawn_mission_forces() -> void:
	var a_glb: String = str(_mission.get("ally_cap", "res://assets/fotg/gr75.glb"))
	var a_ext: float = _recommended_mission_cap_extent(a_glb)
	var ally_cap := SquadronCapital.new()
	if a_ext >= 700.0:
		ally_cap.position = Vector3(-820.0, 145.0, -40.0)
	elif a_ext >= 400.0:
		ally_cap.position = Vector3(-560.0, 115.0, 60.0)
	else:
		ally_cap.position = Vector3(-420.0, 95.0, 60.0)
	if _planet_key == "death_star":
		ally_cap.position = Vector3(-420.0, 360.0, 60.0)
		ally_cap.set("min_sink_y", 230.0)
	add_child(ally_cap)
	ally_cap.setup("Allied Escort", a_glb, "alliance", a_ext, _vfx, 155.0)
	_radar_contacts.append({"node": ally_cap, "team": "capital"})

	var prof_s := CinemaFX.get_theater_profile(_planet_key)
	var is_surf_m := not bool(prof_s.get("orbital_start", false))
	var e_glb: String = str(_mission.get("enemy_cap", "res://assets/fotg/isd.glb"))
	if is_surf_m and e_glb == "res://assets/fotg/isd.glb":
		e_glb = "res://assets/fotg/arquitens.glb"
	var e_ext: float = _recommended_mission_cap_extent(e_glb)
	var e_pos := Vector3(320.0, 190.0, -580.0)
	if e_ext >= 800.0:
		e_pos = Vector3(420.0, 215.0, -860.0)
	elif e_ext <= 220.0:
		e_pos = Vector3(240.0, 145.0, -480.0)

	var enemy_cap := SquadronCapital.new()
	enemy_cap.position = e_pos
	add_child(enemy_cap)
	enemy_cap.setup("Imperial Flagship", e_glb, "empire", e_ext, _vfx, -22.0)
	enemy_cap.neutral_observer = SquadronState.explorer_mode
	_enemy_units.append(enemy_cap)
	_radar_contacts.append({"node": enemy_cap, "team": "capital"})

	var enemy_ship: String = str(_mission.get("enemy_ship", "tie_fighter"))
	var used_unique_m: Dictionary = {}
	if _player != null and ShipCatalog.is_unique_hero_ship(_player.ship_id):
		used_unique_m[_player.ship_id] = true
	if _player2 != null and ShipCatalog.is_unique_hero_ship(_player2.ship_id):
		used_unique_m[_player2.ship_id] = true
	for hk in _scene_unique_heroes.keys():
		if is_instance_valid(_scene_unique_heroes[hk]):
			used_unique_m[str(hk)] = true
	for i in range(7):
		var es_sid: String = enemy_ship
		if ShipCatalog.is_unique_hero_ship(es_sid):
			if used_unique_m.has(es_sid):
				es_sid = "tie_fighter"
			else:
				used_unique_m[es_sid] = true
		var es := AiSquadronShip.new()
		add_child(es)
		es.neutral_observer = SquadronState.explorer_mode
		es._player_target = _player
		es.setup(es_sid, "empire", Vector3(20.0, 105.0, -200.0), randf_range(160.0, 360.0), float(i) * 0.92, _vfx)
		es.set_crash_fx(_crash_fx, _planet_key in ["coruscant", "death_star", "endor_executor"], -148.0 if _planet_key == "scarif" else -135.0, _planet_key == "scarif" or _planet_key == "kamino")
		_enemy_units.append(es)
		_radar_contacts.append({"node": es, "team": "enemy"})
	var ally_ship: String = str(_mission.get("ship", "xwing"))
	for i in range(3):
		var als_sid: String = ally_ship
		if ShipCatalog.is_unique_hero_ship(als_sid):
			if used_unique_m.has(als_sid):
				als_sid = "xwing"
			else:
				used_unique_m[als_sid] = true
		var als := AiSquadronShip.new()
		add_child(als)
		als.setup(als_sid, "alliance", Vector3(-80.0, 118.0, -140.0), randf_range(150.0, 310.0), float(i) * 2.0, _vfx)
		als.set_crash_fx(_crash_fx, _planet_key in ["coruscant", "death_star", "endor_executor"], -148.0 if _planet_key == "scarif" else -135.0, _planet_key == "scarif" or _planet_key == "kamino")
		_radar_contacts.append({"node": als, "team": "ally"})

func _seed_action() -> void:
	for i in range(10):
		var ox := -180.0 + float(i) * 42.0
		var oy := 96.0 + float(i % 3) * 28.0
		var oz := -260.0 + float(i % 2) * 140.0
		_vfx.fire_bolt(Vector3(ox, oy, oz), Vector3(0.24 - float(i % 3) * 0.16, -0.06, 1.0).normalized(), 210.0, Color(0.22, 1.0, 0.34), 2.1, 1.45, "empire", 0.0, false)
		_vfx.fire_bolt(Vector3(-ox, oy + 14.0, 140.0 - float(i % 3) * 80.0), Vector3(-0.18, 0.04, -1.0).normalized(), 220.0, Color(1.0, 0.22, 0.16), 2.0, 1.4, "alliance", 0.0, false)
	_vfx.spawn_explosion(Vector3(120.0, 120.0, -340.0), 4.2, Color(1.0, 0.54, 0.12))
	_vfx.spawn_explosion(Vector3(-140.0, 62.0, -240.0), 3.4, Color(1.0, 0.46, 0.10))

func _on_explosion_spawned(pos: Vector3, scale_val: float, col: Color) -> void:
	if _lens_fx == null or _player == null or scale_val < 1.35:
		return
	var cam := _player.get_active_camera()
	if cam == null or cam.is_position_behind(pos):
		return
	var dist := cam.global_position.distance_to(pos)
	if dist > 680.0:
		return
	var sz := get_viewport().get_visible_rect().size
	if sz.x < 10.0 or sz.y < 10.0:
		return
	var sp := cam.unproject_position(pos)
	_lens_fx.trigger_flare(col, clampf((1.0 - dist / 680.0) * scale_val * 0.28, 0.0, 0.72), Vector2(sp.x / sz.x, sp.y / sz.y), 0.36)

func _unhandled_input(event: InputEvent) -> void:
	if _hs_prestage_held:
		return
	if event is InputEventKey and event.pressed and not event.echo and event.physical_keycode == KEY_F10 and _hud != null:
		var hide_now := not _hud.is_cinematic_hud_hidden()
		_hud.set_cinematic_hud_hidden(hide_now)
		if _touch_controls != null:
			_touch_controls.set_suppressed(hide_now)
		return
	if event.is_action_pressed("galaxy_map") or event.is_action_pressed("hangar_return"):
		SquadronState.go_to("res://scenes/main_menu.tscn")

func _process(delta: float) -> void:
	if _hs_prestage_held:
		if not _hs_prestage_frozen:
			if not _pending_col_jobs.is_empty():
				CollisionBaker.process_bake_jobs(_pending_col_jobs, 28000)
			if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("prepare_next_capital_prestage"):
				_hyperspace_arrival.call("prepare_next_capital_prestage")
			if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_world_ready"):
				_hyperspace_arrival.call("set_world_ready", is_prestage_world_ready())
		return
	if VRManager.vr_active and VRManager.ctrl_menu_pressed:
		SquadronState.go_to("res://scenes/main_menu.tscn")
		return
	var in_hs_tunnel_m: bool = _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("is_in_tunnel_warmup") and bool(_hyperspace_arrival.call("is_in_tunnel_warmup"))
	if not _pending_col_jobs.is_empty():
		CollisionBaker.process_bake_jobs(_pending_col_jobs, 28000 if in_hs_tunnel_m else 3500)
	if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_world_ready"):
		_hyperspace_arrival.call("set_world_ready", _pending_col_jobs.is_empty())
	_elapsed += delta
	_update_mobile_drs(delta)
	if _touch_controls != null and _player != null:
		var sup_t: bool = _mission_paused or _complete or (_hud != null and _hud.is_cinematic_hud_hidden()) or (not _player.alive) or (_hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and bool(_hyperspace_arrival.call("is_blocking_controls")))
		_touch_controls.set_suppressed(sup_t)
	if _lens_fx != null and _player != null:
		var rain_t := 0.90 if (_planet_key == "kamino" or _planet_key == "eadu") else 0.0
		var spray_t := clampf(1.0 - (_player.global_position.y - (-148.0)) / 36.0, 0.0, 1.0) if _planet_key == "scarif" else 0.0
		_lens_fx.update_state(delta, rain_t, spray_t, _player.speed, int(_player.cam_mode) == 2, 0.0, _player.boost_t > 0.0, float(_player.get("_last_yaw_cmd")), float(_player.get("_last_pitch_cmd")), float(_player.get("_last_roll_in")))
	if _water_lightning != null:
		var m_pls: Array = [_player]
		var m_huds: Dictionary = {_player: _hud}
		if _player2 != null:
			m_pls.append(_player2)
			m_huds[_player2] = _hud2
		_water_lightning.call("update_water_physics", delta, m_pls, _vfx, m_huds)
	_update_mission_collisions()
	var alive_enemies := 0
	for u in _enemy_units:
		if is_instance_valid(u) and bool(u.get("alive")):
			alive_enemies += 1
	if alive_enemies == 0 and not _complete:
		if _wave < _max_waves:
			_wave += 1
			_spawn_mission_forces()
		else:
			_complete = true
			_complete_fly_t = 3.0
			_complete_wiped = false
			if _hud != null:
				_hud.set_cinematic_hud_hidden(true)
			if _lens_fx != null:
				_lens_fx.trigger_flare(Color(0.38, 0.90, 1.0), 0.65, Vector2(0.5, 0.46), 0.85)
			FlightAudio.play_music("victory", false, 0.20)
	if _complete and not _complete_wiped:
		_complete_fly_t -= delta
		if _complete_fly_t <= 0.0:
			_complete_wiped = true
			var rev := func():
				if _player != null: _player.set_paused(true)
				if _hud != null: _hud.set_intermission(true, "MISSION COMPLETE", str(_mission.get("name", "MISSION")).to_upper())
			if _sw_wipe != null:
				_sw_wipe.play_wipe("diagonal", 0.90, rev)
			else:
				rev.call()
	var status: String = "MISSION COMPLETE" if _complete else ("Wave %d/%d | %s" % [_wave, _max_waves, str(_mission.get("duration_hint", "3-5 min"))])
	_sync_mission_hud(_player, _hud, status, alive_enemies)
	if _player2 != null and _hud2 != null:
		_sync_mission_hud(_player2, _hud2, status, alive_enemies)

func _update_mission_collisions() -> void:
	_update_mission_collisions_for(_player, _hud)
	if _player2 != null:
		_update_mission_collisions_for(_player2, _hud2)

func _update_mission_collisions_for(pl: PlayerStarfighter, hud: FlightHUD) -> void:
	if pl == null:
		return
	var iid: int = pl.get_instance_id()
	if _mission_paused or not pl.alive or bool(pl.get("_in_preview")) or (_hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and bool(_hyperspace_arrival.call("is_blocking_collisions"))):
		_prev_collision_pos.erase(iid)
		if hud != null:
			hud.set_altitude_warning(false)
		return
	var ppos := pl.global_position
	var env_id: String = str(_mission.get("theater_env", "tatooine"))
	var has_floor := env_id in ["tatooine", "kessel", "sullust", "hoth", "chandrila", "corellia", "thyferra", "bespin_sunset"]
	var warn_low := false
	if has_floor:
		var floor_y := -155.0 if env_id == "bespin_sunset" else (-125.0 if env_id == "sullust" else (-115.0 if (env_id == "tatooine" or env_id == "kessel") else (-110.0 if env_id == "hoth" else -132.0)))
		if ppos.y < floor_y + 34.0:
			warn_low = true
		if ppos.y < floor_y + 8.0:
			pl.apply_collision_bounce(Vector3.UP, 26.0, "SURFACE IMPACT - PULL UP!")
	elif _water_lightning != null and env_id == "mon_calamari":
		var wy_live: float = -148.0 + float(WATER_LIGHTNING_SCR.sample_wave_height(ppos.x, ppos.z, float(WATER_LIGHTNING_SCR.sim_time), false))
		if ppos.y < wy_live + 22.0:
			warn_low = true
	if hud != null:
		hud.set_altitude_warning(warn_low)

	ppos = pl.global_position
	if not _prev_collision_pos.has(iid):
		_prev_collision_pos[iid] = ppos
	var prev_p: Vector3 = _prev_collision_pos[iid] as Vector3
	var sweep_r: float = clampf(pl.hit_radius * 0.42, 1.8, 6.2)
	var w3d := get_world_3d()
	if w3d != null:
		var col_hit := CollisionBaker.sweep_player_collision(w3d, prev_p, ppos, sweep_r, 2)
		if bool(col_hit["hit"]):
			var hit_n: Vector3 = col_hit["normal"] as Vector3
			var safe_p: Vector3 = col_hit["safe_pos"] as Vector3
			pl.global_position = safe_p + hit_n * maxf(1.8, sweep_r * 0.55)
			pl.deflect_velocity_from_normal(hit_n)
			var impact_k: float = clampf(absf((-pl.global_transform.basis.z).dot(hit_n)), 0.35, 1.0)
			pl.apply_collision_bounce(hit_n, 55.0 * impact_k, "HULL COLLISION!")
	_prev_collision_pos[iid] = pl.global_position

func _sync_mission_hud(pl: PlayerStarfighter, hud: FlightHUD, status: String, alive_enemies: int) -> void:
	if pl == null or hud == null:
		return
	hud.set_info(str(_mission["name"]).to_upper(), "%s | %s" % [status, str(_mission.get("planet", ""))], pl.display_name, "")
	hud.set_vitals(pl.hull / pl.max_hull, pl.shield / pl.max_shield, pl.ability_cd)
	hud.set_ability_specs(pl.get_ability_hud_specs())
	hud.set_buzz_alert(pl.get_buzz_droid_count())
	hud.set_aim_stick(pl.aim_stick)
	var alt_lbl: String = ""
	if _atmo_transition != null:
		var ph: String = _atmo_transition.get_phase_label()
		hud.set_altitude_status(pl.global_position.y, ph)
		alt_lbl = "%s  %dM" % [ph, int(maxf(0.0, pl.global_position.y))]
	else:
		hud.set_altitude_status(0.0, "")
	hud.set_tickets(100, mini(100, alive_enemies * 12), 100)
	var lead_d: Dictionary = pl.get_lead_point()
	var spd_f: float = clampf(pl.speed / maxf(1.0, pl.boost_speed), 0.0, 1.0)
	hud.set_tactical(
		pl.get_active_camera(),
		pl,
		_radar_contacts,
		lead_d,
		pl.locked_target,
		pl.lock_progress,
		spd_f,
		pl.weapon_heat,
		pl.overheated,
		pl.boost_t > 0.0,
		pl.get_fire_link_label()
	)
	pl.update_cockpit_diegetic_hud(_radar_contacts, spd_f, alt_lbl)
	if pl.vr_rig != null:
		pl.vr_rig.update_telemetry(
			pl,
			_radar_contacts,
			pl.hull / pl.max_hull,
			pl.shield / pl.max_shield,
			spd_f,
			pl.weapon_heat,
			pl.overheated,
			pl.boost_t > 0.0,
			lead_d,
			pl.lock_progress,
			alt_lbl
		)
