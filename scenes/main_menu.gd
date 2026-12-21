extends Node3D

const _HudIcons := preload("res://scripts/ui/sw_hud_icons.gd")

# Omega Squadrons (v0.16.0) - Photorealistic 3D Orbital Hangar Menu, Chronological Battle Selector,
# 16 Flight Missions, 3D Ship Switcher, Native OpenXR 6DOF VR Mode & 18-Planet Galaxy Explorer Overlay.
# Strictly 7-bit ASCII.

var _world_env: WorldEnvironment
var _key_sun: DirectionalLight3D
var _fill: DirectionalLight3D
var _ship_pivot: Node3D
var _cam: Camera3D
var _galaxy_overlay: Control
var _ui_panel: PanelContainer
var _tab_content: VBoxContainer
var _tab_buttons: Dictionary = {}
var _tab_order: Array[String] = []
var _active_tab: String = "assault"
var _primary_launch_btn: Button = null
var _launch_dock: PanelContainer = null
var _floating_launch_btn: Button = null
var _music_dock: PanelContainer = null
var _music_mute_btn: _SwMenuIconBtn = null
var _now_playing_dock: PanelContainer = null
var _now_playing_lbl: Label = null
var _now_playing_next_btn: _SwMenuIconBtn = null
var _credits_btn: Button = null
var _credits_overlay: Control = null
var _credits_panel: PanelContainer = null
var _credits_scroll: ScrollContainer = null
var _credits_toggle_btn: Button = null
var _credits_paused: bool = false
var _credits_scroll_y: float = 0.0
var _credits_user_hold: float = 0.0
var _credits_back_btn: Button = null
var _battle_prev_btn: Button = null
var _battle_next_btn: Button = null
var _battle_timeline_bar: _ChronoTimelineBar = null
var _battle_ctrl_hint_lbl: Label = null
var _pending_focus_name: String = ""
var _lt_trigger_held: bool = false
var _rt_trigger_held: bool = false
var _pad_stick_nav_cd: float = 0.0
var _galaxy_pin_items: Array[Dictionary] = []
var _floating_launch_cb: Callable = Callable()
var _display_btn: Button = null
var _last_fs_state: bool = false
var _selected_battle_idx: int = 4
var _mp_status_lbl: Label = null
var _vr_origin: XROrigin3D = null
var _vr_menu_panel: MeshInstance3D = null
var _vr_menu_vp: SubViewport = null
var _ui_layer: CanvasLayer = null
var _ambient_flybys: Array[Dictionary] = []
var _menu_t: float = 0.0
var _hangar_wing_pivots: Array[Dictionary] = []
var _hangar_wings_folded: bool = true
var _hangar_fold_t: float = 1.0
var _hangar_vulture_anim: VultureAnimator = null
var _hangar_vulture_flight_y: float = 0.0
var _hangar_vulture_walker_y: float = 0.0
var _showcase_base_yaw_deg: float = -118.0
var _hangar_era_filter: String = "all"
var _hangar_wings_btn: Button = null
var _mobile_ctrl_btn: Button = null
var _mobile_gfx_btn: Button = null
var _mobile_ui_btn: Button = null
var _hangar_cockpit_preview: bool = false
var _hangar_cockpit_node: Node3D = null
var _hangar_cockpit_btn: Button = null
const HANGAR_BASE_CAM_POS: Vector3 = Vector3(-9.5, 4.8, 22.0)
const HANGAR_BASE_CAM_LOOK: Vector3 = Vector3(-0.6, 3.0, -10.0)
const BRIEFING_ROOM_ORIGIN: Vector3 = Vector3(58.0, 0.0, 0.0)
const BRIEFING_CAM_LOCAL_POS: Vector3 = Vector3(0.0, 3.6, 7.6)
const BRIEFING_CAM_LOCAL_LOOK: Vector3 = Vector3(-1.4, 2.0, -4.0)
const BRIEFING_CAM_FOV: float = 52.0
var _hangar_ext_cam_pos: Vector3 = HANGAR_BASE_CAM_POS
var _hangar_ext_cam_look: Vector3 = HANGAR_BASE_CAM_LOOK
var _hangar_ext_cam_fov: float = 44.0
var _briefing_room_root: Node3D = null
var _briefing_room_built: bool = false
var _briefing_holo_pivot: Node3D = null
var _briefing_holo_ring: Node3D = null
var _briefing_holo_moon: Node3D = null
var _briefing_holo_light: OmniLight3D = null
var _in_briefing_room: bool = false
var _deferred_hangar_queue: Array[Dictionary] = []
var _deferred_hangar_gen: int = 0
var _deferred_hangar_tick: int = 0
var _cam_cur_pos: Vector3 = HANGAR_BASE_CAM_POS
var _cam_cur_look: Vector3 = HANGAR_BASE_CAM_LOOK
var _cam_cur_fov: float = 44.0
var _cam_target_pos: Vector3 = HANGAR_BASE_CAM_POS
var _cam_target_look: Vector3 = HANGAR_BASE_CAM_LOOK
var _cam_target_fov: float = 44.0
var _cam_glide_active: bool = false
var _cam_glide_t: float = 1.0
var _cam_glide_dur: float = 0.90
var _cam_glide_from_pos: Vector3 = HANGAR_BASE_CAM_POS
var _cam_glide_from_look: Vector3 = HANGAR_BASE_CAM_LOOK
var _cam_glide_from_fov: float = 44.0
var _selected_mission_id: String = ""
var _mission_preview_tex: TextureRect = null
var _mission_preview_title: Label = null
var _mission_preview_meta: Label = null
var _mission_preview_brief: Label = null
var _mission_launch_btn: Button = null
var _mission_row_buttons: Dictionary = {}
var _mission_thumb_cache: Dictionary = {}
var _hangar_stage_root: Node3D = null
var _hangar_kind: String = ""
var _hangar_env_split: bool = false
var _hangar_parked_nodes: Dictionary = {}
const HANGAR_LAUNCH_DURATION: float = 3.15
var _launch_active: bool = false
var _launch_t: float = 0.0
var _launch_target_scene: String = ""
var _launch_flash_rect: ColorRect = null
var _launch_engine_light: OmniLight3D = null
var _launch_start_yaw: float = 0.0
var _launch_preview_mode: bool = false
var _ship_base_y: float = 0.0
var _ship_base_pos: Vector3 = Vector3(1.8, 0.0, 3.5)
var _hangar_hero_node: Node3D = null
var _hangar_landed_rot_p1: Vector3 = Vector3.ZERO
var _hangar_landed_y_p1: float = 0.0
var _hangar_hero_ext_p1: float = 12.5
var _hangar_hero_top_p1: float = 3.2
var _hangar_astromech: Node3D = null
var _hangar_astro_t: float = 1.6
var _hangar_astro_target: float = 0.0
var _hangar_astro_rng := RandomNumberGenerator.new()
var _ship_pivot_p2: Node3D = null
var _hangar_hero_p2: Node3D = null
var _hangar_landed_rot_p2: Vector3 = Vector3.ZERO
var _hangar_landed_y_p2: float = 0.0
var _hangar_ship_id_p2: String = ""
var _hangar_hero_ext_p2: float = 12.5
var _hangar_hero_top_p2: float = 3.2
var _hangar_wing_pivots_p2: Array[Dictionary] = []
var _hangar_vulture_anim_p2: VultureAnimator = null
var _hangar_vulture_flight_y_p2: float = 0.0
var _hangar_vulture_walker_y_p2: float = 0.0
var _hangar_astromech_p2: Node3D = null
var _hangar_astro_t_p2: float = 2.1
var _hangar_astro_target_p2: float = 0.0
var _contact_shadow_p1: MeshInstance3D = null
var _contact_shadow_p2: MeshInstance3D = null
var _p1_badge: Label3D = null
var _p2_badge: Label3D = null
var _launch_engine_light_p2: OmniLight3D = null
var _ship_base_pos_p2: Vector3 = Vector3(8.8, 0.0, 2.4)
var _ship_base_y_p2: float = 0.0
var _showcase_base_yaw_deg_p2: float = -124.0
var _launch_start_yaw_p2: float = 0.0
var _update_btn: Button = null
var _update_overlay: Control = null
var _update_panel: PanelContainer = null
var _upd_installed_lbl: Label = null
var _upd_platform_lbl: Label = null
var _upd_latest_lbl: Label = null
var _upd_size_lbl: Label = null
var _upd_status_lbl: Label = null
var _upd_notes_lbl: Label = null
var _upd_progress: ProgressBar = null
var _upd_check_btn: Button = null
var _upd_install_btn: Button = null
var _upd_cancel_btn: Button = null
var _upd_reset_btn: Button = null
var _upd_aux_row: HBoxContainer = null
var _update_dialog_preview: bool = false
var _boot_fade_waiting: bool = false
var _boot_fade_frames: int = 0
var _boot_fade_smooth: int = 0

func _ready() -> void:
	if SquadronState.has_method("apply_mobile_ui_scale"):
		SquadronState.apply_mobile_ui_scale()
	if SquadronState.has_method("is_scene_fade_active") and SquadronState.is_scene_fade_active():
		if _is_automated_run():
			SquadronState.fade_out_scene_overlay(0.0)
		else:
			_boot_fade_waiting = true
			_boot_fade_frames = 0
			_boot_fade_smooth = 0
	_hangar_astro_rng.randomize()
	FlightAudio.stop_engine()
	FlightAudio.play_random_menu_music(0.65)
	FlightAudio.set_hangar_ambience(true)
	_build_hangar_stage()
	_selected_battle_idx = ShipCatalog.get_theater_index(SquadronState.selected_map_id)
	_build_ui()
	_build_galaxy_overlay()
	_build_update_dialog()
	_build_credits_dialog()
	if FlightAudio.has_signal("track_changed") and not FlightAudio.is_connected("track_changed", _on_music_track_changed):
		FlightAudio.connect("track_changed", _on_music_track_changed)
	_sync_now_playing_label()
	NetClient.servers_updated.connect(_on_servers_updated)
	VRManager.vr_state_changed.connect(_on_vr_state_changed)
	SquadronState.active_input_mode_changed.connect(_on_mobile_state_changed)
	SquadronState.mobile_settings_changed.connect(_on_mobile_settings_changed)
	SquadronState.music_muted_changed.connect(_sync_music_mute_btn)
	var upd := get_node_or_null("/root/AppUpdater")
	if upd != null:
		if not upd.check_finished.is_connected(_on_update_check_finished):
			upd.check_finished.connect(_on_update_check_finished)
		if not upd.progress_changed.is_connected(_on_update_progress):
			upd.progress_changed.connect(_on_update_progress)
		_sync_update_ui(upd.get_info())
		if not _is_automated_run():
			var t_ota := get_tree().create_timer(0.25)
			t_ota.timeout.connect(_on_confirm_ota_boot_timer)
			var t := get_tree().create_timer(1.2)
			t.timeout.connect(_on_auto_update_timer)
	if VRManager.vr_active:
		_setup_hangar_vr()
	call_deferred("_ensure_gamepad_focus")

func _exit_tree() -> void:
	if _boot_fade_waiting and SquadronState.has_method("fade_out_scene_overlay"):
		_boot_fade_waiting = false
		SquadronState.fade_out_scene_overlay(0.0)
	if NetClient.servers_updated.is_connected(_on_servers_updated):
		NetClient.servers_updated.disconnect(_on_servers_updated)
	if VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.disconnect(_on_vr_state_changed)
	if SquadronState.active_input_mode_changed.is_connected(_on_mobile_state_changed):
		SquadronState.active_input_mode_changed.disconnect(_on_mobile_state_changed)
	if SquadronState.mobile_settings_changed.is_connected(_on_mobile_settings_changed):
		SquadronState.mobile_settings_changed.disconnect(_on_mobile_settings_changed)
	if SquadronState.music_muted_changed.is_connected(_sync_music_mute_btn):
		SquadronState.music_muted_changed.disconnect(_sync_music_mute_btn)
	if FlightAudio.has_signal("track_changed") and FlightAudio.is_connected("track_changed", _on_music_track_changed):
		FlightAudio.disconnect("track_changed", _on_music_track_changed)
	var upd := get_node_or_null("/root/AppUpdater")
	if upd != null:
		if upd.check_finished.is_connected(_on_update_check_finished):
			upd.check_finished.disconnect(_on_update_check_finished)
		if upd.progress_changed.is_connected(_on_update_progress):
			upd.progress_changed.disconnect(_on_update_progress)

func _is_automated_run() -> bool:
	if DisplayServer.get_name() == "headless":
		return true
	for a in OS.get_cmdline_args():
		if a == "--headless" or a == "--script" or a == "-s" or a == "--selftest":
			return true
	for ua in OS.get_cmdline_user_args():
		if ua == "--selftest-only" or ua == "--selftest" or ua.begins_with("--out="):
			return true
	return false

func _on_confirm_ota_boot_timer() -> void:
	if not is_inside_tree():
		return
	var upd := get_node_or_null("/root/AppUpdater")
	if upd != null and upd.has_method("confirm_ota_boot"):
		upd.call("confirm_ota_boot")

func _on_auto_update_timer() -> void:
	if not is_inside_tree() or _update_dialog_preview:
		return
	var upd := get_node_or_null("/root/AppUpdater")
	if upd != null and not bool(upd.get("checking")) and not bool(upd.get("downloading")):
		upd.call("check_for_updates", false)

func _on_mobile_state_changed(_mode: String) -> void:
	if _mobile_ctrl_btn != null and is_instance_valid(_mobile_ctrl_btn):
		_mobile_ctrl_btn.text = "IN: " + SquadronState.get_mobile_control_label()

func _on_mobile_settings_changed() -> void:
	if _mobile_ctrl_btn != null and is_instance_valid(_mobile_ctrl_btn):
		_mobile_ctrl_btn.text = "IN: " + SquadronState.get_mobile_control_label()
	if _mobile_gfx_btn != null and is_instance_valid(_mobile_gfx_btn):
		_mobile_gfx_btn.text = "GFX: " + SquadronState.get_mobile_gfx_label()
	if _mobile_ui_btn != null and is_instance_valid(_mobile_ui_btn):
		_mobile_ui_btn.text = "UI: " + SquadronState.get_mobile_ui_scale_label()
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())

func _on_vr_state_changed(active: bool, _preview_mode: bool) -> void:
	if active:
		_setup_hangar_vr()
	else:
		_teardown_hangar_vr()
	if _active_tab == "vr":
		_switch_tab("vr")

func _setup_hangar_vr() -> void:
	VRManager.apply_vr_graphics(_world_env, _key_sun, get_viewport())
	if _vr_origin == null:
		_vr_origin = XROrigin3D.new()
		_vr_origin.name = "HangarXROrigin"
		_vr_origin.position = Vector3(-1.2, 1.4, 17.8)
		_vr_origin.look_at_from_position(Vector3(-1.2, 1.4, 17.8), Vector3(4.5, -0.3, -4.0), Vector3.UP)
		add_child(_vr_origin)
		var xc := XRCamera3D.new()
		xc.near = 0.05
		xc.far = 28000.0
		xc.current = true
		_vr_origin.add_child(xc)
		_cam.current = false
	if _vr_menu_vp == null:
		_vr_menu_vp = SubViewport.new()
		_vr_menu_vp.size = Vector2i(760, 860)
		_vr_menu_vp.transparent_bg = true
		_vr_menu_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(_vr_menu_vp)
		_vr_menu_panel = MeshInstance3D.new()
		var qm := QuadMesh.new()
		qm.size = Vector2(2.4, 2.7)
		_vr_menu_panel.mesh = qm
		var mm := StandardMaterial3D.new()
		mm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mm.albedo_texture = _vr_menu_vp.get_texture()
		_vr_menu_panel.material_override = mm
		_vr_menu_panel.position = Vector3(-1.35, 0.0, -3.2)
		_vr_menu_panel.rotation_degrees = Vector3(0.0, 22.0, 0.0)
		_vr_origin.add_child(_vr_menu_panel)
		var info_lbl := Label.new()
		info_lbl.text = "OMEGA SQUADRONS VR\n" + SquadronState.get_display_version() + "\n" + VRManager.last_status + "\n[F8] Recenter  [F9] Exit VR"
		info_lbl.add_theme_font_size_override("font_size", 28)
		info_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
		info_lbl.position = Vector2(40, 240)
		_vr_menu_vp.add_child(info_lbl)

func _teardown_hangar_vr() -> void:
	if _vr_origin != null:
		_vr_origin.queue_free()
		_vr_origin = null
		_vr_menu_panel = null
	if _vr_menu_vp != null:
		_vr_menu_vp.queue_free()
		_vr_menu_vp = null
	if _cam != null:
		_cam.current = true
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, "hangar")
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())

func open_tab(tab_id: String) -> void:
	_switch_tab(tab_id)

func _ground_on_deck(node: Node3D, deck_y: float) -> void:
	var aabb := ShipCatalog._calc_aabb(node)
	if aabb.size.length_squared() > 0.0001:
		node.position.y += deck_y - aabb.position.y

func _apply_hangar_aniso_recursive(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					(mat as StandardMaterial3D).texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	for ch in node.get_children():
		_apply_hangar_aniso_recursive(ch)

func _apply_briefing_room_materials_recursive(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					dup.cull_mode = BaseMaterial3D.CULL_DISABLED
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_apply_briefing_room_materials_recursive(ch)

func _resolve_hangar_kind() -> String:
	if SquadronState.selected_faction == "empire":
		return "imperial"
	if SquadronState.selected_era == "clone_wars":
		return "venator"
	return "rebel"

func _make_deck_badge(tag_text: String, tag_col: Color) -> Label3D:
	var lbl := Label3D.new()
	lbl.name = tag_text + "DeckBadge"
	lbl.text = tag_text
	lbl.modulate = tag_col
	lbl.outline_modulate = Color(0.04, 0.05, 0.07, 0.92)
	lbl.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	lbl.font_size = 56
	lbl.pixel_size = 0.022
	lbl.outline_size = 8
	lbl.shaded = false
	lbl.position = Vector3(0.0, 4.2, 0.0)
	lbl.visible = false
	return lbl

func _is_p2_empire_faction() -> bool:
	var p1_is_emp: bool = (SquadronState.selected_faction == "empire")
	if SquadronState.splitscreen_mode == "versus":
		return not p1_is_emp
	return p1_is_emp

func _get_p2_ship_pool() -> Array:
	var th: Dictionary = ShipCatalog.get_theater(SquadronState.selected_map_id)
	var p2_is_emp: bool = _is_p2_empire_faction()
	var pool: Array = th.get("enemy_ships" if p2_is_emp else "ally_ships", [])
	if pool.is_empty():
		var fallback_sid: String = str(th.get("enemy_ship" if p2_is_emp else "ship", "ywing"))
		pool = [fallback_sid]
	return pool

func _validate_p2_ship_for_theater(save_if_changed: bool = true) -> String:
	var p2_pool: Array = _get_p2_ship_pool()
	var cur_p2: String = SquadronState.p2_ship_id
	var in_pool: bool = false
	for item in p2_pool:
		if str(item) == cur_p2:
			in_pool = true
			break
	if cur_p2.is_empty() or not in_pool or not ShipCatalog.SHIPS.has(cur_p2):
		var chosen: String = str(p2_pool[0])
		if p2_pool.size() > 1 and chosen == SquadronState.selected_ship_id:
			chosen = str(p2_pool[1])
		elif p2_pool.size() > 1 and not ShipCatalog.SHIPS.has(chosen):
			chosen = str(p2_pool[1])
		SquadronState.p2_ship_id = chosen
		if save_if_changed:
			SquadronState.save_settings()
	return SquadronState.p2_ship_id

func _short_ship_label(sid: String) -> String:
	var sp: Dictionary = ShipCatalog.get_ship(sid)
	return str(sp.get("name", sid)).replace("Mandalorian ", "").replace("T-65B ", "").replace("BTL-A4 ", "").replace("RZ-1 ", "").replace("A/SF-01 ", "").replace("UT-60D ", "").replace("Alpha-3 ", "").replace("TIE/ln ", "TIE ").replace("TIE/in ", "TIE ").replace("TIE/sa ", "TIE ").replace("TIE/d ", "TIE ").replace("TIE/ph ", "TIE ").replace("TIE/x1 ", "TIE ").replace("Black One ", "T-70 ")

func _build_hangar_stage() -> void:
	_world_env = WorldEnvironment.new()
	add_child(_world_env)
	_key_sun = DirectionalLight3D.new()
	add_child(_key_sun)
	_fill = DirectionalLight3D.new()
	add_child(_fill)
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, "hangar")
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())

	# Showcase Starfighter P1 pivot centered on standardized deck pad (1.8, 0, 3.5)
	_ship_pivot = Node3D.new()
	_ship_pivot.name = "ShipPivotP1"
	_ship_pivot.position = Vector3(1.8, 0.0, 3.5)
	_ship_pivot.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg, 0.0)
	add_child(_ship_pivot)
	_p1_badge = _make_deck_badge("P1", Color(1.0, 0.72, 0.24))
	_ship_pivot.add_child(_p1_badge)

	# Showcase Starfighter P2 pivot for 2-player local splitscreen dual-hangar
	_ship_pivot_p2 = Node3D.new()
	_ship_pivot_p2.name = "ShipPivotP2"
	_ship_pivot_p2.position = _ship_base_pos_p2
	_ship_pivot_p2.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg_p2, 0.0)
	_ship_pivot_p2.visible = false
	add_child(_ship_pivot_p2)
	_p2_badge = _make_deck_badge("P2", Color(0.92, 0.90, 0.80))
	_ship_pivot_p2.add_child(_p2_badge)

	# Cinematic hangar camera positioned on left-rear clearing so hero sits cleanly right of UI panel
	_cam = Camera3D.new()
	_cam.fov = 44.0
	_cam.near = 0.1
	_cam.far = 32000.0
	_cam.look_at_from_position(_hangar_ext_cam_pos, _hangar_ext_cam_look, Vector3.UP)
	add_child(_cam)

	var init_p1: String = SquadronState.selected_ship_id if ShipCatalog.SHIPS.has(SquadronState.selected_ship_id) else "xwing"
	SquadronState.selected_ship_id = init_p1
	_rebuild_hangar_environment(_resolve_hangar_kind())
	# Lazy-load Rebel Briefing Room GLB/textures/lights on first Missions tab visit for fast mobile boot.
	_briefing_room_root = Node3D.new()
	_briefing_room_root.name = "RebelBriefingRoomStage"
	_briefing_room_root.position = BRIEFING_ROOM_ORIGIN
	_briefing_room_root.visible = false
	add_child(_briefing_room_root)
	_briefing_room_built = false
	_set_showcase_ship(init_p1)
	if SquadronState.splitscreen_enabled or _is_automated_run():
		var init_p2: String = _validate_p2_ship_for_theater(false)
		_set_showcase_ship_p2(init_p2)
	_refresh_hangar_layout()
	_cam_cur_pos = _hangar_ext_cam_pos
	_cam_cur_look = _hangar_ext_cam_look
	_cam_cur_fov = _hangar_ext_cam_fov
	_cam_target_pos = _hangar_ext_cam_pos
	_cam_target_look = _hangar_ext_cam_look
	_cam_target_fov = _hangar_ext_cam_fov

	# Subtle screen-space launch flash overlay for cinematic jump cut into hyperspace_jump.tscn
	var fl_layer := CanvasLayer.new()
	fl_layer.layer = 40
	add_child(fl_layer)
	_launch_flash_rect = ColorRect.new()
	_launch_flash_rect.color = Color(0.84, 0.94, 1.0, 0.0)
	_launch_flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_launch_flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	fl_layer.add_child(_launch_flash_rect)

func _ensure_hangar_matches_selection() -> void:
	var want_k: String = _resolve_hangar_kind()
	if want_k != _hangar_kind or _hangar_env_split != SquadronState.splitscreen_enabled:
		_rebuild_hangar_environment(want_k)

func _rebuild_hangar_environment(kind: String) -> void:
	_hangar_kind = kind
	var is_split_env: bool = SquadronState.splitscreen_enabled
	var is_mob_os: bool = OS.has_feature("android") or OS.has_feature("ios")
	var is_mob_gfx: bool = SquadronState.is_mobile_mode()
	var is_auto: bool = _is_automated_run()
	var defer_bg: bool = not is_auto
	_deferred_hangar_gen += 1
	_deferred_hangar_queue.clear()
	_deferred_hangar_tick = 0
	_hangar_env_split = is_split_env
	_hangar_parked_nodes.clear()
	if _world_env != null and _key_sun != null and _fill != null:
		CinemaFX.apply_theater(_world_env, _key_sun, _fill, "hangar_" + kind)
		CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	if _hangar_stage_root != null and is_instance_valid(_hangar_stage_root):
		_hangar_stage_root.queue_free()
	_hangar_stage_root = Node3D.new()
	_hangar_stage_root.name = "HangarStage_" + kind
	add_child(_hangar_stage_root)
	_ambient_flybys.clear()
	_contact_shadow_p1 = null
	_contact_shadow_p2 = null

	var deck_y: float = 0.0
	var bay_glb: String = "res://assets/hangars/rebel_home_one_hangar.glb"
	if kind == "venator":
		bay_glb = "res://assets/hangars/venator_republic_hangar.glb"
	elif kind == "imperial":
		bay_glb = "res://assets/hangars/imperial_isd_hangar.glb"
	var bay_scn: PackedScene = ResourceLoader.load(bay_glb) as PackedScene
	if bay_scn != null:
		var bay_node: Node3D = bay_scn.instantiate() as Node3D
		if bay_node != null:
			bay_node.position = Vector3.ZERO
			bay_node.scale = Vector3.ONE
			_apply_hangar_aniso_recursive(bay_node)
			_hangar_stage_root.add_child(bay_node)

	# Subtle translucent atmospheric containment forcefield across open -Z space bay aperture
	var shield := MeshInstance3D.new()
	var spm := PlaneMesh.new()
	spm.size = Vector2(48.0, 17.5)
	shield.mesh = spm
	shield.position = Vector3(0.0, 8.8, -40.2)
	shield.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	var sh_code := Shader.new()
	sh_code.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 field_col : source_color = vec3(0.24, 0.72, 1.0);
void fragment() {
	vec2 p = abs(UV * 2.0 - vec2(1.0));
	float rim = smoothstep(0.76, 1.0, max(p.x, p.y));
	float scan = 0.5 + 0.5 * sin(UV.y * 120.0 - TIME * 4.5);
	ALBEDO = field_col * (0.04 + rim * 0.65 + scan * 0.05);
	ALPHA = clamp(0.04 + rim * 0.24 + scan * 0.02, 0.0, 0.34);
}
"""
	var sh_m := ShaderMaterial.new()
	sh_m.shader = sh_code
	sh_m.set_shader_parameter("field_col", Color(0.22, 0.78, 1.0) if kind == "venator" else (Color(0.56, 0.84, 1.0) if kind == "imperial" else Color(0.32, 0.72, 1.0)))
	shield.material_override = sh_m
	shield.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_hangar_stage_root.add_child(shield)

	# Grounding contact shadows beneath P1 and P2 showcase pads (sharing shader material)
	var csh_sh := Shader.new()
	csh_sh.code = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, fog_disabled;
void fragment() {
	float r = length(UV * 2.0 - vec2(1.0));
	float a = (1.0 - smoothstep(0.16, 0.96, r)) * 0.58;
	ALBEDO = vec3(0.01, 0.015, 0.025);
	ALPHA = a;
}
"""
	var csh_m := ShaderMaterial.new()
	csh_m.shader = csh_sh

	var csh := MeshInstance3D.new()
	csh.name = "ContactShadowP1"
	var cpm := PlaneMesh.new()
	cpm.size = Vector2(14.5, 14.5)
	csh.mesh = cpm
	csh.position = Vector3(_ship_base_pos.x, 0.03, _ship_base_pos.z)
	csh.material_override = csh_m
	csh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_hangar_stage_root.add_child(csh)
	_contact_shadow_p1 = csh

	var csh2 := MeshInstance3D.new()
	csh2.name = "ContactShadowP2"
	var cpm2 := PlaneMesh.new()
	cpm2.size = Vector2(14.5, 14.5)
	csh2.mesh = cpm2
	csh2.position = Vector3(_ship_base_pos_p2.x, 0.03, _ship_base_pos_p2.z)
	csh2.material_override = csh_m
	csh2.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	csh2.visible = is_split_env
	_hangar_stage_root.add_child(csh2)
	_contact_shadow_p2 = csh2

	# Faction-authentic parked background starships & deck dressing (kept strictly clear of launch corridor & dual pads!)
	var parked: Array = []
	var props: Array = []
	if kind == "venator":
		parked = [
			["laat", Vector3(-20.5, 0.0, -20.0), 18.0, 17.5],
			["arc170", Vector3(20.5, 0.0, -18.5), -24.0, 16.5],
			["eta2_obiwan", Vector3(-21.0, 0.0, 5.2) if is_split_env else Vector3(-17.0, 0.0, 3.5), 26.0, 5.8],
			["vwing", Vector3(21.6, 0.0, 8.8) if is_split_env else Vector3(18.5, 0.0, 7.0), -28.0, 7.9],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(16.6, 0.0, 9.4), -40.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(18.2, 0.0, 7.8), -58.0],
				["res://assets/fotg/hangar/droid_wed.glb", 1.48, Vector3(-15.8, 0.0, 8.2), 28.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(20.2, 0.0, -4.5), 18.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(-20.2, 0.0, -6.5), -14.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(7.8, 0.0, 5.4), -40.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(9.2, 0.0, 4.1), -58.0],
				["res://assets/fotg/hangar/droid_wed.glb", 1.48, Vector3(-5.6, 0.0, 1.2), 28.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(12.2, 0.0, -5.5), 18.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(-12.8, 0.0, -8.5), -14.0],
			]
	elif kind == "imperial":
		parked = [
			["lambda", Vector3(-20.5, 0.0, -20.5), 22.0, 20.0],
			["tie_interceptor", Vector3(18.5, 0.0, -14.5), -26.0, 9.6],
			["tie_fighter", Vector3(-21.2, 0.0, 5.8) if is_split_env else Vector3(-17.5, 0.0, 4.0), 18.0, 7.4],
			["tie_bomber", Vector3(21.6, 0.0, 9.2) if is_split_env else Vector3(18.5, 0.0, 7.5), -16.0, 9.8],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(16.6, 0.0, 9.2), -30.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(20.2, 0.0, -4.5), 0.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-20.2, 0.0, -6.5), 12.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(7.8, 0.0, 5.4), -30.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(13.2, 0.0, -4.5), 0.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-13.4, 0.0, -6.5), 12.0],
			]
	else:
		parked = [
			["falcon", Vector3(20.5, 0.0, -25.5), -38.0, 21.5],
			["uwing", Vector3(-21.0, 0.0, -21.5), 24.0, 19.5],
			["ywing", Vector3(-23.5, 0.0, -1.5) if is_split_env else Vector3(-22.5, 0.0, 2.5), 16.0, 16.2],
			["awing", Vector3(24.0, 0.0, 11.5) if is_split_env else Vector3(22.5, 0.0, 10.5), -32.0, 7.6],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(16.4, 0.0, 9.4), -36.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(18.0, 0.0, 8.0), -54.0],
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(-15.6, 0.0, 8.6), 42.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(20.4, 0.0, -3.0), 22.0],
				["res://assets/fotg/hangar/yellow_ladder.glb", 2.35, Vector3(18.2, 0.0, -1.0), -24.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(7.8, 0.0, 5.4), -36.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(9.2, 0.0, 4.1), -54.0],
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(-5.6, 0.0, 1.2), 42.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(12.6, 0.0, -3.0), 22.0],
				["res://assets/fotg/hangar/yellow_ladder.glb", 2.35, Vector3(8.4, 0.0, -3.5), -24.0],
			]

	var bg_items: Array[Dictionary] = []
	var parked_eff: Array = parked
	if is_mob_os and not is_auto and parked.size() >= 4:
		parked_eff = [parked[0], parked[3]] if kind == "rebel" else [parked[0], parked[1]]
	for pd in parked_eff:
		var psid: String = str(pd[0])
		if psid == SquadronState.selected_ship_id:
			continue
		if is_split_env and psid == SquadronState.p2_ship_id:
			continue
		bg_items.append({"gen": _deferred_hangar_gen, "type": "parked", "pd": pd})

	if not (is_mob_os and not is_auto):
		for pr in props:
			if not ResourceLoader.exists(str(pr[0])):
				continue
			bg_items.append({"gen": _deferred_hangar_gen, "type": "prop", "pr": pr})

	# Dramatic cinematic hangar lighting (hero SpotLight3D + deck glow + bay opening bounce)
	var hero_spot := SpotLight3D.new()
	hero_spot.light_color = Color(1.0, 0.94, 0.84) if kind == "rebel" else (Color(0.94, 0.96, 1.0) if kind == "venator" else Color(0.86, 0.93, 1.0))
	hero_spot.light_energy = 28.0 if is_split_env else 26.0
	hero_spot.spot_range = 56.0 if is_split_env else 48.0
	hero_spot.spot_angle = 58.0 if is_split_env else 44.0
	hero_spot.spot_attenuation = 0.85
	hero_spot.shadow_enabled = not is_mob_gfx
	hero_spot.shadow_blur = 1.4
	hero_spot.position = Vector3(-6.0, 17.5, 9.0)
	hero_spot.look_at_from_position(hero_spot.position, Vector3(1.0 if is_split_env else 0.0, 1.4, -2.0), Vector3.UP)
	_hangar_stage_root.add_child(hero_spot)

	var rim_spot := SpotLight3D.new()
	rim_spot.light_color = Color(0.36, 0.78, 1.0) if kind != "imperial" else Color(0.70, 0.88, 1.0)
	rim_spot.light_energy = 18.0
	rim_spot.spot_range = 62.0
	rim_spot.spot_angle = 58.0
	rim_spot.position = Vector3(14.0, 13.0, -28.0)
	rim_spot.look_at_from_position(rim_spot.position, Vector3(0.0, 2.5, 0.0), Vector3.UP)
	_hangar_stage_root.add_child(rim_spot)

	var bay_glow := OmniLight3D.new()
	bay_glow.light_color = Color(0.28, 0.74, 1.0) if kind == "venator" else (Color(0.54, 0.80, 1.0) if kind == "imperial" else Color(0.42, 0.76, 1.0))
	bay_glow.light_energy = 16.0
	bay_glow.omni_range = 52.0
	bay_glow.position = Vector3(0.0, 7.5, -34.0)
	_hangar_stage_root.add_child(bay_glow)

	var side_fill_l := OmniLight3D.new()
	side_fill_l.light_color = Color(0.34, 0.72, 1.0) if kind == "venator" else (Color(1.0, 0.78, 0.50) if kind == "rebel" else Color(0.84, 0.90, 1.0))
	side_fill_l.light_energy = 9.0
	side_fill_l.omni_range = 40.0
	side_fill_l.position = Vector3(-18.0, 8.5, -6.0)
	_hangar_stage_root.add_child(side_fill_l)

	var side_fill_r := OmniLight3D.new()
	side_fill_r.light_color = Color(0.34, 0.72, 1.0) if kind == "venator" else (Color(0.76, 0.86, 1.0) if kind == "rebel" else Color(0.84, 0.90, 1.0))
	side_fill_r.light_energy = 9.0
	side_fill_r.omni_range = 40.0
	side_fill_r.position = Vector3(18.0, 8.5, -8.0)
	_hangar_stage_root.add_child(side_fill_r)

	# Warm golden overhead work-light pool (skipped on Android/iOS to stay safely <= 8 Forward Mobile lights)
	if (kind == "venator" or kind == "rebel") and not is_mob_os:
		var work_spot := SpotLight3D.new()
		work_spot.name = "HangarWarmWorkLight"
		work_spot.light_color = Color(1.0, 0.78, 0.48)
		work_spot.light_energy = 4.6 if is_split_env else 4.2
		work_spot.spot_range = 36.0 if is_split_env else 30.0
		work_spot.spot_angle = 62.0 if is_split_env else 48.0
		work_spot.spot_attenuation = 0.65
		work_spot.position = Vector3(1.8, 12.8, 2.0 if is_split_env else 3.5)
		work_spot.look_at_from_position(work_spot.position, Vector3(1.8, 0.0, 2.0 if is_split_env else 3.5), Vector3.FORWARD)
		_hangar_stage_root.add_child(work_spot)
		var work_pool := OmniLight3D.new()
		work_pool.name = "HangarWarmDeckPool"
		work_pool.light_color = Color(1.0, 0.78, 0.48)
		work_pool.light_energy = 4.5 if is_split_env else 4.2
		work_pool.omni_range = 26.0 if is_split_env else 18.0
		work_pool.omni_attenuation = 0.85
		work_pool.position = Vector3(1.8, 3.4, 2.0 if is_split_env else 3.5)
		_hangar_stage_root.add_child(work_pool)

	# Distant era-authentic capital fleet visible right outside the open -Z bay aperture
	if kind == "venator":
		bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/venator.glb", "extent": 680.0, "rot_y": 114.0, "pos": Vector3(-220.0, 85.0, -1480.0)})
		if not (is_mob_os and not is_auto):
			bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/og/acclamator.glb", "extent": 420.0, "rot_y": 128.0, "pos": Vector3(360.0, 42.0, -1220.0)})
	elif kind == "imperial":
		bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/isd.glb", "extent": 720.0, "rot_y": -118.0, "pos": Vector3(260.0, 92.0, -1580.0)})
		if not (is_mob_os and not is_auto):
			bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/arquitens.glb", "extent": 260.0, "rot_y": -108.0, "pos": Vector3(-240.0, 56.0, -980.0)})
	else:
		bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/cr90.glb", "extent": 250.0, "rot_y": 122.0, "pos": Vector3(-160.0, 62.0, -980.0)})
		if not (is_mob_os and not is_auto):
			bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/nebulon-b.glb", "extent": 420.0, "rot_y": 112.0, "pos": Vector3(290.0, 98.0, -1520.0)})

	# Ambient patrolling starfighters & dust motes (desktop/automated only to save mobile RAM/draw calls)
	if not (is_mob_os and not is_auto):
		var patrol_ids: Array = ["arc170", "vwing", "delta7"] if kind == "venator" else (["tie_interceptor", "tie_fighter", "tie_interceptor"] if kind == "imperial" else ["xwing", "awing", "ywing"])
		for pi in range(3):
			bg_items.append({"gen": _deferred_hangar_gen, "type": "patrol", "ship_id": str(patrol_ids[pi]), "pi": pi})
		bg_items.append({"gen": _deferred_hangar_gen, "type": "motes"})

	if defer_bg:
		for bg_it in bg_items:
			_deferred_hangar_queue.append(bg_it)
	else:
		for bg_it in bg_items:
			_spawn_hangar_bg_item(bg_it)
	_sync_contact_shadows()

func _spawn_hangar_bg_item(item: Dictionary) -> void:
	if _hangar_stage_root == null or not is_instance_valid(_hangar_stage_root):
		return
	var kind_s: String = str(item.get("type", ""))
	if kind_s == "parked":
		var pd: Array = item["pd"] as Array
		var psid: String = str(pd[0])
		if _hangar_parked_nodes.has(psid):
			return
		var psp: Dictionary = ShipCatalog.get_ship(psid)
		var pn: Node3D = ShipCatalog.instantiate_glb(str(psp["glb"]), float(pd[3]), float(psp.get("rot_y", 180.0)), false, psp, false)
		ShipCatalog.setup_wing_pivots(pn, psid, true)
		pn.position = pd[1] as Vector3
		pn.rotation_degrees.y = float(pd[2])
		pn.visible = (psid != SquadronState.selected_ship_id) and (not SquadronState.splitscreen_enabled or psid != SquadronState.p2_ship_id)
		_hangar_stage_root.add_child(pn)
		_ground_on_deck(pn, 0.0)
		_hangar_parked_nodes[psid] = pn
	elif kind_s == "prop":
		var pr: Array = item["pr"] as Array
		if not ResourceLoader.exists(str(pr[0])):
			return
		var prn: Node3D = ShipCatalog.instantiate_glb(str(pr[0]), float(pr[1]), float(pr[3]), false)
		prn.position = pr[2] as Vector3
		_hangar_stage_root.add_child(prn)
		_ground_on_deck(prn, 0.0)
	elif kind_s == "capital":
		var cap := ShipCatalog.instantiate_glb(str(item["glb"]), float(item["extent"]), float(item["rot_y"]))
		cap.position = item["pos"] as Vector3
		_hangar_stage_root.add_child(cap)
	elif kind_s == "patrol":
		var pi: int = int(item["pi"])
		var sp_p: Dictionary = ShipCatalog.get_ship(str(item["ship_id"]))
		var pm_n: Node3D = ShipCatalog.instantiate_glb(str(sp_p["glb"]), float(sp_p["extent"]) * 1.1, float(sp_p.get("rot_y", 180.0)), true, sp_p, true)
		_hangar_stage_root.add_child(pm_n)
		_ambient_flybys.append({
			"node": pm_n,
			"phase": float(pi) * 2.094,
			"speed": 0.16 + float(pi) * 0.03,
			"rx": 280.0 + float(pi) * 85.0,
			"rz": 160.0 + float(pi) * 55.0,
			"y": 14.0 + float(pi) * 18.0,
			"cz": -560.0 - float(pi) * 160.0,
		})
	elif kind_s == "motes":
		var motes := GPUParticles3D.new()
		motes.name = "HangarAtmosphereMotes"
		motes.amount = 110
		motes.lifetime = 6.0
		motes.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var m_pm := ParticleProcessMaterial.new()
		m_pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
		m_pm.emission_box_extents = Vector3(24.0, 8.0, 22.0)
		m_pm.initial_velocity_min = 0.22
		m_pm.initial_velocity_max = 0.78
		m_pm.gravity = Vector3(0.06, 0.10, 0.0)
		motes.process_material = m_pm
		var m_qm := QuadMesh.new(); m_qm.size = Vector2(0.085, 0.085)
		motes.draw_pass_1 = m_qm
		var m_mat := StandardMaterial3D.new()
		m_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		m_mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		m_mat.albedo_color = Color(0.76, 0.90, 1.0, 0.24)
		motes.material_override = m_mat
		motes.position = Vector3(0.0, 5.5, -10.0)
		_hangar_stage_root.add_child(motes)

func _ensure_briefing_room_built() -> void:
	if _briefing_room_built and _briefing_room_root != null and is_instance_valid(_briefing_room_root):
		return
	_build_rebel_briefing_room()

func _build_rebel_briefing_room() -> void:
	_briefing_holo_pivot = null
	_briefing_holo_ring = null
	_briefing_holo_moon = null
	_briefing_holo_light = null
	if _briefing_room_root == null or not is_instance_valid(_briefing_room_root):
		_briefing_room_root = Node3D.new()
		_briefing_room_root.name = "RebelBriefingRoomStage"
		_briefing_room_root.position = BRIEFING_ROOM_ORIGIN
		add_child(_briefing_room_root)
	else:
		for ch in _briefing_room_root.get_children():
			ch.queue_free()
	_briefing_room_root.visible = true
	_briefing_room_built = true
	var is_mob_os: bool = OS.has_feature("android") or OS.has_feature("ios")

	var br_glb: String = "res://assets/hangars/rebel_briefing_room.glb"
	if ResourceLoader.exists(br_glb):
		var br_scn: PackedScene = ResourceLoader.load(br_glb) as PackedScene
		if br_scn != null:
			var br_node: Node3D = br_scn.instantiate() as Node3D
			if br_node != null:
				br_node.name = "HomeOneBriefingMesh"
				br_node.position = Vector3.ZERO
				br_node.scale = Vector3.ONE
				_apply_briefing_room_materials_recursive(br_node)
				_briefing_room_root.add_child(br_node)

	# Rotating translucent cyan holographic tactical Death Star II + Endor orbital shield projection
	_briefing_holo_pivot = Node3D.new()
	_briefing_holo_pivot.name = "BriefingHoloProjection"
	_briefing_holo_pivot.position = Vector3(0.0, 2.15, -0.20)
	_briefing_room_root.add_child(_briefing_holo_pivot)

	var holo_ds_sh := Shader.new()
	holo_ds_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 holo_col : source_color = vec3(0.24, 0.86, 1.0);
uniform vec3 accent_col : source_color = vec3(1.0, 0.68, 0.24);
varying vec3 v_pos;
void vertex() {
	v_pos = VERTEX;
}
void fragment() {
	vec3 p = normalize(v_pos);
	float ndv = abs(dot(normalize(NORMAL), normalize(VIEW)));
	float fres = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.85);
	float scan = 0.55 + 0.45 * sin(v_pos.y * 135.0 - TIME * 4.2);
	float lat = smoothstep(0.92, 0.99, abs(sin(p.y * 24.0)));
	float lon = smoothstep(0.94, 0.995, abs(sin(atan(p.x, p.z) * 14.0)));
	float eq = 1.0 - smoothstep(0.018, 0.058, abs(p.y));
	vec3 dish_dir = normalize(vec3(0.32, 0.46, 0.82));
	float dish_d = distance(p, dish_dir);
	float dish_ring = (1.0 - smoothstep(0.18, 0.22, dish_d)) * smoothstep(0.14, 0.17, dish_d);
	float dish_core = 1.0 - smoothstep(0.02, 0.055, dish_d);
	// Unfinished ROTJ Death Star II lattice sector on upper-right hemisphere
	float unfinished = step(0.10, p.y) * step(0.12, p.x) * step(-0.35, p.z);
	float lattice = max(smoothstep(0.84, 0.96, abs(sin(v_pos.x * 36.0))), smoothstep(0.84, 0.96, abs(sin(v_pos.y * 36.0))));
	float shell_mask = mix(1.0, 0.25 + 0.75 * lattice, unfinished);
	float line_k = max(max(lat, lon) * 0.55, max(eq * 0.95, dish_ring * 1.15));
	vec3 col = mix(holo_col, vec3(0.82, 0.97, 1.0), clamp(eq * 0.65 + fres * 0.45, 0.0, 1.0));
	col = mix(col, accent_col, clamp(dish_core + dish_ring * 0.45, 0.0, 1.0));
	float alpha = (0.14 + fres * 0.62 + line_k * 0.42 + dish_core * 0.55) * scan * shell_mask;
	ALBEDO = col * (0.85 + fres * 1.15 + line_k * 0.85);
	ALPHA = clamp(alpha, 0.0, 0.92);
}
"""
	var holo_ds_mat := ShaderMaterial.new()
	holo_ds_mat.shader = holo_ds_sh

	var ds_sphere := MeshInstance3D.new()
	ds_sphere.name = "HoloDeathStarII"
	var dsm := SphereMesh.new()
	dsm.radius = 0.66
	dsm.height = 1.32
	dsm.radial_segments = 40
	dsm.rings = 24
	ds_sphere.mesh = dsm
	ds_sphere.material_override = holo_ds_mat
	ds_sphere.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_pivot.add_child(ds_sphere)

	# Glowing tactical reactor core & main attack shaft vector inside Death Star II
	var core_mat := StandardMaterial3D.new()
	core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	core_mat.albedo_color = Color(1.0, 0.72, 0.24, 0.88)

	var core_mi := MeshInstance3D.new()
	core_mi.name = "HoloReactorCore"
	var cm := SphereMesh.new()
	cm.radius = 0.13
	cm.height = 0.26
	cm.radial_segments = 24
	cm.rings = 14
	core_mi.mesh = cm
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_pivot.add_child(core_mi)

	var shaft_mi := MeshInstance3D.new()
	shaft_mi.name = "HoloAttackShaft"
	var sfm := CylinderMesh.new()
	sfm.top_radius = 0.014
	sfm.bottom_radius = 0.014
	sfm.height = 0.76
	sfm.radial_segments = 16
	shaft_mi.mesh = sfm
	shaft_mi.position = Vector3(0.0, 0.0, 0.34)
	shaft_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	shaft_mi.material_override = core_mat
	shaft_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_pivot.add_child(shaft_mi)

	# Tilted orbital deflector shield rings + Endor sanctuary moon hologram
	_briefing_holo_ring = Node3D.new()
	_briefing_holo_ring.name = "HoloOrbitalShieldRing"
	_briefing_holo_ring.rotation_degrees = Vector3(16.0, 0.0, -14.0)
	_briefing_holo_pivot.add_child(_briefing_holo_ring)

	var ring_sh := Shader.new()
	ring_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 ring_col : source_color = vec3(0.26, 0.88, 1.0);
uniform float dash_freq = 28.0;
void fragment() {
	float pulse = 0.65 + 0.35 * sin(UV.x * dash_freq - TIME * 3.0);
	ALBEDO = ring_col * (0.95 + pulse * 0.65);
	ALPHA = clamp(0.28 + pulse * 0.42, 0.0, 0.82);
}
"""
	var ring_mat := ShaderMaterial.new()
	ring_mat.shader = ring_sh
	ring_mat.set_shader_parameter("ring_col", Color(0.26, 0.90, 1.0))
	ring_mat.set_shader_parameter("dash_freq", 30.0)

	var inner_ring := MeshInstance3D.new()
	inner_ring.name = "HoloShieldRingInner"
	var irm := TorusMesh.new()
	irm.inner_radius = 0.96
	irm.outer_radius = 1.02
	irm.rings = 48
	irm.ring_segments = 16
	inner_ring.mesh = irm
	inner_ring.material_override = ring_mat
	inner_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_ring.add_child(inner_ring)

	var outer_ring_mat := ShaderMaterial.new()
	outer_ring_mat.shader = ring_sh
	outer_ring_mat.set_shader_parameter("ring_col", Color(0.96, 0.68, 0.24))
	outer_ring_mat.set_shader_parameter("dash_freq", 44.0)

	var outer_ring := MeshInstance3D.new()
	outer_ring.name = "HoloFleetOrbitRing"
	var orm := TorusMesh.new()
	orm.inner_radius = 1.32
	orm.outer_radius = 1.355
	orm.rings = 56
	orm.ring_segments = 12
	outer_ring.mesh = orm
	outer_ring.rotation_degrees = Vector3(-9.0, 0.0, 12.0)
	outer_ring.material_override = outer_ring_mat
	outer_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_ring.add_child(outer_ring)

	_briefing_holo_moon = Node3D.new()
	_briefing_holo_moon.name = "HoloEndorMoon"
	_briefing_holo_moon.position = Vector3(-1.12, -0.06, 0.14)
	_briefing_holo_ring.add_child(_briefing_holo_moon)

	var moon_mi := MeshInstance3D.new()
	var mm_sh := SphereMesh.new()
	mm_sh.radius = 0.22
	mm_sh.height = 0.44
	mm_sh.radial_segments = 28
	mm_sh.rings = 16
	moon_mi.mesh = mm_sh
	var moon_mat := StandardMaterial3D.new()
	moon_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	moon_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	moon_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	moon_mat.albedo_color = Color(0.28, 0.92, 0.72, 0.72)
	moon_mi.material_override = moon_mat
	moon_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_moon.add_child(moon_mi)

	# Shield emitter beam cone connecting Endor Forest Moon to Death Star II deflector envelope
	var beam_mi := MeshInstance3D.new()
	beam_mi.name = "HoloShieldProjectorBeam"
	var bm_c := CylinderMesh.new()
	bm_c.top_radius = 0.34
	bm_c.bottom_radius = 0.04
	bm_c.height = 0.92
	bm_c.radial_segments = 24
	beam_mi.mesh = bm_c
	beam_mi.position = Vector3(0.46, 0.02, -0.06)
	beam_mi.rotation_degrees = Vector3(0.0, 0.0, -90.0)
	var beam_mat := StandardMaterial3D.new()
	beam_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	beam_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	beam_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	beam_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	beam_mat.albedo_color = Color(0.22, 0.88, 1.0, 0.22)
	beam_mi.material_override = beam_mat
	beam_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_holo_moon.add_child(beam_mi)

	# Upward light-cone rising cleanly from HoloProjectorPedestal emitter (Y = 1.35m -> 2.15m)
	var emitter_cone := MeshInstance3D.new()
	emitter_cone.name = "HoloPedestalUpBeam"
	var ecm := CylinderMesh.new()
	ecm.top_radius = 1.18
	ecm.bottom_radius = 0.56
	ecm.height = 0.92
	ecm.radial_segments = 32
	emitter_cone.mesh = ecm
	emitter_cone.position = Vector3(0.0, 1.72, -0.20)
	var cone_sh := Shader.new()
	cone_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
void fragment() {
	float fade = pow(1.0 - clamp(UV.y, 0.0, 1.0), 1.45);
	float rays = 0.72 + 0.28 * sin(UV.x * 96.0 + TIME * 1.4);
	ALBEDO = vec3(0.20, 0.84, 1.0) * fade * rays * 0.52;
	ALPHA = clamp(fade * rays * 0.24, 0.0, 0.32);
}
"""
	var cone_mat := ShaderMaterial.new()
	cone_mat.shader = cone_sh
	emitter_cone.material_override = cone_mat
	emitter_cone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_briefing_room_root.add_child(emitter_cone)

	# Warm Mon Calamari architectural overhead & wall alcove lights + cool tactical cyan holo glow
	var ceil_spot := SpotLight3D.new()
	ceil_spot.name = "BriefingWarmCeilSpot"
	ceil_spot.light_color = Color(1.0, 0.87, 0.70)
	ceil_spot.light_energy = 11.5
	ceil_spot.spot_range = 24.0
	ceil_spot.spot_angle = 74.0
	ceil_spot.spot_attenuation = 0.75
	ceil_spot.shadow_enabled = false
	ceil_spot.position = Vector3(0.0, 8.5, 0.6)
	ceil_spot.look_at_from_position(ceil_spot.position, Vector3(0.0, 0.8, -0.4), Vector3.FORWARD)
	_briefing_room_root.add_child(ceil_spot)

	var rear_warm := OmniLight3D.new()
	rear_warm.name = "BriefingRearWarmFill"
	rear_warm.light_color = Color(1.0, 0.84, 0.62)
	rear_warm.light_energy = 5.2
	rear_warm.omni_range = 19.0
	rear_warm.omni_attenuation = 0.90
	rear_warm.position = Vector3(0.0, 5.8, 5.4)
	_briefing_room_root.add_child(rear_warm)

	if not is_mob_os:
		var left_warm := OmniLight3D.new()
		left_warm.name = "BriefingLeftWarmAlcove"
		left_warm.light_color = Color(1.0, 0.80, 0.54)
		left_warm.light_energy = 4.2
		left_warm.omni_range = 16.0
		left_warm.omni_attenuation = 0.95
		left_warm.position = Vector3(-7.4, 4.6, 0.8)
		_briefing_room_root.add_child(left_warm)

		var right_warm := OmniLight3D.new()
		right_warm.name = "BriefingRightWarmAlcove"
		right_warm.light_color = Color(1.0, 0.80, 0.54)
		right_warm.light_energy = 4.2
		right_warm.omni_range = 16.0
		right_warm.omni_attenuation = 0.95
		right_warm.position = Vector3(7.4, 4.6, 0.8)
		_briefing_room_root.add_child(right_warm)

	_briefing_holo_light = OmniLight3D.new()
	_briefing_holo_light.name = "BriefingHoloCyanGlow"
	_briefing_holo_light.light_color = Color(0.24, 0.86, 1.0)
	_briefing_holo_light.light_energy = 6.4
	_briefing_holo_light.omni_range = 13.0
	_briefing_holo_light.omni_attenuation = 0.85
	_briefing_holo_light.position = Vector3(0.0, 2.35, -0.20)
	_briefing_room_root.add_child(_briefing_holo_light)

	if not is_mob_os:
		var screen_glow := OmniLight3D.new()
		screen_glow.name = "BriefingScreenCyanBounce"
		screen_glow.light_color = Color(0.32, 0.84, 1.0)
		screen_glow.light_energy = 4.6
		screen_glow.omni_range = 14.0
		screen_glow.omni_attenuation = 0.90
		screen_glow.position = Vector3(0.0, 3.6, -5.8)
		_briefing_room_root.add_child(screen_glow)

func _get_briefing_cam_pos() -> Vector3:
	return BRIEFING_ROOM_ORIGIN + BRIEFING_CAM_LOCAL_POS

func _get_briefing_cam_look() -> Vector3:
	var local_look: Vector3 = BRIEFING_CAM_LOCAL_LOOK
	if SquadronState.is_mobile_platform():
		local_look = Vector3(-1.75, 2.0, -4.0)
	return BRIEFING_ROOM_ORIGIN + local_look

func _get_briefing_cam_fov() -> float:
	return 56.0 if SquadronState.is_mobile_platform() else BRIEFING_CAM_FOV

func _set_briefing_room_mode(want_briefing: bool, snap: bool = false) -> void:
	if want_briefing and _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
	var was_briefing: bool = _in_briefing_room
	_in_briefing_room = want_briefing
	if _in_briefing_room:
		_ensure_briefing_room_built()
		if _briefing_room_root != null and is_instance_valid(_briefing_room_root):
			_briefing_room_root.visible = true
		_cam_target_pos = _get_briefing_cam_pos()
		_cam_target_look = _get_briefing_cam_look()
		_cam_target_fov = _get_briefing_cam_fov()
	else:
		if snap and _briefing_room_root != null and is_instance_valid(_briefing_room_root):
			_briefing_room_root.visible = false
		_cam_target_pos = _hangar_ext_cam_pos
		_cam_target_look = _hangar_ext_cam_look
		_cam_target_fov = _hangar_ext_cam_fov
	if snap:
		_cam_cur_pos = _cam_target_pos
		_cam_cur_look = _cam_target_look
		_cam_cur_fov = _cam_target_fov
		_cam_glide_active = false
		_cam_glide_t = 1.0
		if _cam != null and not _hangar_cockpit_preview and not _launch_active and not VRManager.vr_active:
			_cam.fov = _cam_cur_fov
			_cam.near = 0.1
			_cam.look_at_from_position(_cam_cur_pos, _cam_cur_look, Vector3.UP)
	elif was_briefing != want_briefing:
		_cam_glide_from_pos = _cam_cur_pos
		_cam_glide_from_look = _cam_cur_look
		_cam_glide_from_fov = _cam_cur_fov
		_cam_glide_t = 0.0
		_cam_glide_active = true

func set_briefing_room_preview(active: bool) -> void:
	if _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
	_launch_active = false
	_launch_preview_mode = false
	if _ui_panel != null:
		_ui_panel.visible = true
	if _galaxy_overlay != null:
		_galaxy_overlay.visible = false
	if _update_overlay != null:
		_update_overlay.visible = false
	if active:
		if _active_tab != "missions":
			_switch_tab("missions")
		_set_briefing_room_mode(true, true)
	else:
		if _active_tab == "missions":
			_switch_tab("assault")
		_set_briefing_room_mode(false, true)

func set_hangar_kind_preview(era: String, faction: String, ship_id: String = "") -> void:
	_in_briefing_room = false
	_cam_glide_active = false
	SquadronState.selected_era = era
	SquadronState.selected_faction = faction
	_rebuild_hangar_environment(_resolve_hangar_kind())
	if not ship_id.is_empty():
		_set_showcase_ship(ship_id)
	else:
		var def_sid: String = "arc170" if _hangar_kind == "venator" else ("tie_interceptor" if _hangar_kind == "imperial" else "xwing")
		_set_showcase_ship(def_sid)
	if SquadronState.splitscreen_enabled:
		var p2_sid: String = _validate_p2_ship_for_theater(false)
		_set_showcase_ship_p2(p2_sid)
	_refresh_hangar_layout()

func set_splitscreen_hangar_preview(p1_sid: String = "xwing", p2_sid: String = "awing") -> void:
	if _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
	_in_briefing_room = false
	_cam_glide_active = false
	_launch_active = false
	_launch_preview_mode = false
	if _ui_panel != null:
		_ui_panel.visible = true
	if _galaxy_overlay != null:
		_galaxy_overlay.visible = false
	if _update_overlay != null:
		_update_overlay.visible = false
	if _credits_overlay != null:
		_credits_overlay.visible = false
	var p1_id: String = p1_sid if ShipCatalog.SHIPS.has(p1_sid) else "xwing"
	var p2_id: String = p2_sid if ShipCatalog.SHIPS.has(p2_sid) else "awing"
	var spec1: Dictionary = ShipCatalog.get_ship(p1_id)
	var spec2: Dictionary = ShipCatalog.get_ship(p2_id)
	var p1_era: String = str(spec1.get("era", "gcw"))
	var p1_fac: String = str(spec1.get("faction", "alliance"))
	var p2_fac: String = str(spec2.get("faction", p1_fac))
	SquadronState.splitscreen_enabled = true
	SquadronState.splitscreen_mode = "versus" if (p2_fac != p1_fac) else "coop"
	SquadronState.selected_era = p1_era
	SquadronState.selected_faction = p1_fac
	SquadronState.selected_ship_id = p1_id
	SquadronState.p2_ship_id = p2_id

	var p1_pool_key: String = "enemy_ships" if p1_fac == "empire" else "ally_ships"
	var p2_pool_key: String = "enemy_ships" if p2_fac == "empire" else "ally_ships"
	var keep_cur: bool = false
	if _selected_battle_idx >= 0 and _selected_battle_idx < ShipCatalog.THEATERS.size():
		var cur_th: Dictionary = ShipCatalog.THEATERS[_selected_battle_idx]
		var cur_p1_pool: Array = cur_th.get(p1_pool_key, [])
		var cur_p2_pool: Array = cur_th.get(p2_pool_key, [])
		if str(cur_th.get("era", "gcw")) == p1_era and (p1_id in cur_p1_pool) and (p2_id in cur_p2_pool):
			keep_cur = true
	if not keep_cur:
		var best_idx: int = -1
		var both_idx: int = -1
		var fallback_idx: int = -1
		var lead_key: String = "enemy_ship" if p1_fac == "empire" else "ship"
		for ti in range(ShipCatalog.THEATERS.size()):
			var th: Dictionary = ShipCatalog.THEATERS[ti]
			var th_p1_pool: Array = th.get(p1_pool_key, [])
			var th_p2_pool: Array = th.get(p2_pool_key, [])
			var has_p1: bool = (p1_id in th_p1_pool)
			var has_p2: bool = (p2_id in th_p2_pool)
			if has_p1 and has_p2:
				if str(th.get(lead_key, "")) == p1_id:
					best_idx = ti
					break
				if both_idx == -1:
					both_idx = ti
			elif has_p1 and fallback_idx == -1:
				fallback_idx = ti
		if best_idx < 0:
			best_idx = both_idx if both_idx >= 0 else fallback_idx
		if best_idx >= 0:
			_selected_battle_idx = best_idx
			var chosen_th: Dictionary = ShipCatalog.THEATERS[best_idx]
			SquadronState.selected_map_id = str(chosen_th["id"])
			SquadronState.selected_era = str(chosen_th.get("era", p1_era))

	_rebuild_hangar_environment(_resolve_hangar_kind())
	_set_showcase_ship(p1_id)
	_set_showcase_ship_p2(p2_id)
	_refresh_hangar_layout()
	_switch_tab("assault")

func _start_hangar_launch(target_scene: String) -> void:
	if _launch_active:
		return
	if _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
	_in_briefing_room = false
	_cam_glide_active = false
	_cam_cur_pos = _hangar_ext_cam_pos
	_cam_cur_look = _hangar_ext_cam_look
	_cam_cur_fov = _hangar_ext_cam_fov
	_launch_active = true
	_launch_preview_mode = false
	_launch_t = 0.0
	_launch_target_scene = target_scene
	_launch_start_yaw = _ship_pivot.rotation.y
	if _p1_badge != null:
		_p1_badge.visible = false
	if _p2_badge != null:
		_p2_badge.visible = false
	if _ui_panel != null:
		_ui_panel.visible = false
	if _galaxy_overlay != null:
		_galaxy_overlay.visible = false
	if _update_overlay != null:
		_update_overlay.visible = false
	if _credits_overlay != null:
		_credits_overlay.visible = false
	_sync_launch_dock_visibility()
	FlightAudio.set_hangar_ambience(false)
	FlightAudio.fade_out_music(1.45)
	FlightAudio.play_sfx("sfoils", -9.0)
	FlightAudio.play_sfx("afterburner", -6.5)
	if _launch_engine_light == null:
		_launch_engine_light = OmniLight3D.new()
		_launch_engine_light.light_color = Color(0.54, 0.86, 1.0)
		_launch_engine_light.omni_range = 28.0
		_launch_engine_light.position = Vector3(0.0, 1.4, 5.2)
		_ship_pivot.add_child(_launch_engine_light)
	_launch_engine_light.light_energy = 8.0
	if SquadronState.splitscreen_enabled and _ship_pivot_p2 != null:
		_ship_pivot_p2.visible = true
		_launch_start_yaw_p2 = _ship_pivot_p2.rotation.y
		if _launch_engine_light_p2 == null:
			_launch_engine_light_p2 = OmniLight3D.new()
			_launch_engine_light_p2.light_color = Color(0.54, 0.86, 1.0)
			_launch_engine_light_p2.omni_range = 28.0
			_launch_engine_light_p2.position = Vector3(0.0, 1.4, 5.2)
			_ship_pivot_p2.add_child(_launch_engine_light_p2)
		_launch_engine_light_p2.light_energy = 8.0
	elif _launch_engine_light_p2 != null:
		_launch_engine_light_p2.light_energy = 0.0

func _is_hangar_landing_only_wing_ship(ship_id: String) -> bool:
	if ShipCatalog.is_landing_only_wing_ship(ship_id):
		return true
	return ship_id in ["vwing", "v19", "lambda", "sentinel_shuttle", "nu_shuttle"]

func _apply_launch_frame(t: float) -> void:
	# Film-directed 3.15s launch sequence (slower, weightier liftoff & acceleration):
	# 0.00..1.05s: repulsor lift-off, pivot aligns smoothly to -Z bay aperture
	# 0.78..2.85s: full afterburner accelerate straight through forcefield out into space
	# 2.48..3.15s: cobalt-white hyperspace stretch flash -> jump to hyperspace_jump.tscn
	var is_dual: bool = SquadronState.splitscreen_enabled and (_ship_pivot_p2 != null) and _ship_pivot_p2.visible
	var lift_u: float = clampf(t / 1.05, 0.0, 1.0)
	var lift_e: float = lift_u * lift_u * (3.0 - 2.0 * lift_u)
	var cx_u: float = clampf(t / 1.00, 0.0, 1.0)
	var cx_e: float = cx_u * cx_u * (3.0 - 2.0 * cx_u)
	var yaw_u: float = clampf(t / 1.05, 0.0, 1.0)
	var yaw_e: float = yaw_u * yaw_u * (3.0 - 2.0 * yaw_u)
	var acc_u: float = clampf((t - 0.78) / 2.07, 0.0, 1.0)
	var rot_u: float = clampf((t - 0.55) / 1.25, 0.0, 1.0)
	var rot_e: float = rot_u * rot_u * (3.0 - 2.0 * rot_u)
	var extra_lift1: float = 3.8 if _hangar_landed_rot_p1 != Vector3.ZERO else 0.0
	var extra_lift2: float = 3.8 if _hangar_landed_rot_p2 != Vector3.ZERO else 0.0
	var form_half_x: float = clampf((_hangar_hero_ext_p1 + _hangar_hero_ext_p2) * 0.22, 3.6, 8.0)
	var ship_x: float = lerpf(_ship_base_pos.x, -form_half_x if is_dual else 0.0, cx_e)
	var ship_z: float = _ship_base_pos.z - pow(acc_u, 2.45) * 95.5
	var ship_y: float = _ship_base_y + lift_e * (3.8 + extra_lift1) + acc_u * 1.4
	_ship_pivot.position = Vector3(ship_x, ship_y, ship_z)
	_ship_pivot.rotation.y = lerp_angle(_launch_start_yaw, 0.0, yaw_e)
	_ship_pivot.rotation.x = clampf(acc_u * 0.08, 0.0, 0.08)
	_ship_pivot.rotation.z = sin(t * 20.0) * 0.012 * acc_u
	if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and _hangar_landed_rot_p1 != Vector3.ZERO:
		_hangar_hero_node.rotation_degrees = _hangar_landed_rot_p1.lerp(Vector3.ZERO, rot_e)
	if _hangar_wing_pivots.size() > 0:
		if _is_hangar_landing_only_wing_ship(SquadronState.selected_ship_id):
			var uf1: float = 1.0 - clampf((t - 1.15) / 1.00, 0.0, 1.0)
			_hangar_wings_folded = uf1 > 0.5
			_hangar_fold_t = uf1
			ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots, uf1)
		else:
			_hangar_wings_folded = true
			_hangar_fold_t = 1.0
			ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots, 1.0)
	if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and ShipCatalog.has_landing_gear(_hangar_hero_node):
		ShipCatalog.set_landing_gear_state(_hangar_hero_node, 1.0 - clampf((t - 0.18) / 0.90, 0.0, 1.0))
	if _hangar_vulture_anim != null and _hangar_hero_node != null:
		var vb: float = 1.0 - clampf(t / 0.90, 0.0, 1.0)
		_hangar_vulture_anim.apply_pose(vb, t, 0.0)
		_hangar_hero_node.position.y = lerpf(_hangar_vulture_flight_y, _hangar_vulture_walker_y, vb)
	if _launch_engine_light != null:
		_launch_engine_light.light_energy = 10.0 + acc_u * 38.0
	if is_dual:
		var p2_x: float = lerpf(_ship_base_pos_p2.x, form_half_x, cx_e)
		var p2_z: float = lerpf(_ship_base_pos_p2.z, _ship_base_pos.z + 0.5, cx_e) - pow(acc_u, 2.45) * 95.5
		var p2_y: float = _ship_base_y_p2 + lift_e * (3.9 + extra_lift2) + acc_u * 1.4
		_ship_pivot_p2.position = Vector3(p2_x, p2_y, p2_z)
		_ship_pivot_p2.rotation.y = lerp_angle(_launch_start_yaw_p2, 0.0, yaw_e)
		_ship_pivot_p2.rotation.x = clampf(acc_u * 0.08, 0.0, 0.08)
		_ship_pivot_p2.rotation.z = sin(t * 20.0 + 1.1) * 0.012 * acc_u
		if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and _hangar_landed_rot_p2 != Vector3.ZERO:
			_hangar_hero_p2.rotation_degrees = _hangar_landed_rot_p2.lerp(Vector3.ZERO, rot_e)
		if _hangar_wing_pivots_p2.size() > 0:
			if _is_hangar_landing_only_wing_ship(_hangar_ship_id_p2):
				var uf2: float = 1.0 - clampf((t - 1.15) / 1.00, 0.0, 1.0)
				ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, uf2)
			else:
				ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, 1.0)
		if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and ShipCatalog.has_landing_gear(_hangar_hero_p2):
			ShipCatalog.set_landing_gear_state(_hangar_hero_p2, 1.0 - clampf((t - 0.18) / 0.90, 0.0, 1.0))
		if _hangar_vulture_anim_p2 != null and _hangar_hero_p2 != null:
			var vb2: float = 1.0 - clampf(t / 0.90, 0.0, 1.0)
			_hangar_vulture_anim_p2.apply_pose(vb2, t, 0.0)
			_hangar_hero_p2.position.y = lerpf(_hangar_vulture_flight_y_p2, _hangar_vulture_walker_y_p2, vb2)
		if _launch_engine_light_p2 != null:
			_launch_engine_light_p2.light_energy = 10.0 + acc_u * 38.0
	if _cam != null:
		var cu: float = clampf(t / 2.75, 0.0, 1.0)
		var ce: float = cu * cu * (3.0 - 2.0 * cu)
		if is_dual:
			var cam_p: Vector3 = _hangar_ext_cam_pos.lerp(Vector3(0.0, ship_y + 2.1, maxf(-28.0, ship_z + 15.5)), ce)
			cam_p.x += sin(t * 36.0) * 0.08 * acc_u
			cam_p.y += cos(t * 42.0) * 0.06 * acc_u
			var look_p: Vector3 = Vector3(0.0, ship_y + 1.0, ship_z - 22.0)
			_cam.fov = lerpf(48.0, 74.0, pow(acc_u, 1.6))
			_cam.look_at_from_position(cam_p, look_p, Vector3.UP)
		else:
			var cam_p: Vector3 = _hangar_ext_cam_pos.lerp(Vector3(2.4, ship_y + 1.5, maxf(-30.0, ship_z + 12.0)), ce)
			cam_p.x += sin(t * 36.0) * 0.08 * acc_u
			cam_p.y += cos(t * 42.0) * 0.06 * acc_u
			var look_p: Vector3 = Vector3(0.0, ship_y + 0.9, ship_z - 22.0)
			_cam.fov = lerpf(44.0, 72.0, pow(acc_u, 1.6))
			_cam.look_at_from_position(cam_p, look_p, Vector3.UP)
	if _launch_flash_rect != null:
		var fl_u: float = clampf((t - 2.48) / 0.64, 0.0, 1.0)
		_launch_flash_rect.color = Color(0.82, 0.94, 1.0, fl_u * fl_u)

func set_hangar_launch_preview(t_sec: float = 1.85) -> void:
	if _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
	_in_briefing_room = false
	_cam_glide_active = false
	_launch_active = true
	_launch_preview_mode = true
	_launch_start_yaw = deg_to_rad(_showcase_base_yaw_deg)
	if _p1_badge != null:
		_p1_badge.visible = false
	if _p2_badge != null:
		_p2_badge.visible = false
	if _ui_panel != null:
		_ui_panel.visible = false
	if _galaxy_overlay != null:
		_galaxy_overlay.visible = false
	if _update_overlay != null:
		_update_overlay.visible = false
	if _credits_overlay != null:
		_credits_overlay.visible = false
	_sync_launch_dock_visibility()
	if _launch_engine_light == null:
		_launch_engine_light = OmniLight3D.new()
		_launch_engine_light.light_color = Color(0.54, 0.86, 1.0)
		_launch_engine_light.omni_range = 32.0
		_launch_engine_light.position = Vector3(0.0, 1.4, 5.2)
		_ship_pivot.add_child(_launch_engine_light)
	if SquadronState.splitscreen_enabled and _ship_pivot_p2 != null:
		_ship_pivot_p2.visible = true
		_launch_start_yaw_p2 = deg_to_rad(_showcase_base_yaw_deg_p2)
		if _launch_engine_light_p2 == null:
			_launch_engine_light_p2 = OmniLight3D.new()
			_launch_engine_light_p2.light_color = Color(0.54, 0.86, 1.0)
			_launch_engine_light_p2.omni_range = 32.0
			_launch_engine_light_p2.position = Vector3(0.0, 1.4, 5.2)
			_ship_pivot_p2.add_child(_launch_engine_light_p2)
	_launch_t = t_sec
	_apply_launch_frame(t_sec)

func _apply_astromech_skin(node: Node, tex: Texture2D) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D and not mat.has_meta("r7_a7_ceramic"):
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_texture = tex
					dup.albedo_color = Color(1.0, 1.0, 1.0)
					dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_apply_astromech_skin(ch, tex)

func _sync_contact_shadows() -> void:
	var is_split: bool = SquadronState.splitscreen_enabled
	if _contact_shadow_p1 != null and is_instance_valid(_contact_shadow_p1):
		_contact_shadow_p1.visible = true
		_contact_shadow_p1.position = Vector3(_ship_base_pos.x, 0.03, _ship_base_pos.z)
		var pm1: PlaneMesh = _contact_shadow_p1.mesh as PlaneMesh
		if pm1 != null:
			if is_split:
				var s1: float = clampf(_hangar_hero_ext_p1 * 1.12, 7.5, 22.0)
				pm1.size = Vector2(s1, s1)
			else:
				pm1.size = Vector2(14.5, 14.5)
	if _contact_shadow_p2 != null and is_instance_valid(_contact_shadow_p2):
		_contact_shadow_p2.visible = is_split
		_contact_shadow_p2.position = Vector3(_ship_base_pos_p2.x, 0.03, _ship_base_pos_p2.z)
		var pm2: PlaneMesh = _contact_shadow_p2.mesh as PlaneMesh
		if pm2 != null:
			var s2: float = clampf(_hangar_hero_ext_p2 * 1.12, 7.5, 22.0)
			pm2.size = Vector2(s2, s2)

func _refresh_hangar_layout() -> void:
	if _ship_pivot == null:
		return
	var is_split: bool = SquadronState.splitscreen_enabled
	if is_split and _hangar_hero_p2 == null:
		_set_showcase_ship_p2(_validate_p2_ship_for_theater(false))
	var show_ext: bool = not _hangar_cockpit_preview
	_ship_pivot.visible = show_ext
	if _ship_pivot_p2 != null:
		_ship_pivot_p2.visible = is_split and show_ext
	if _p1_badge != null:
		_p1_badge.visible = is_split and show_ext and not _launch_active
		_p1_badge.position = Vector3(0.0, _hangar_hero_top_p1 + 1.25, 0.0)
	if _p2_badge != null:
		_p2_badge.visible = is_split and show_ext and not _launch_active
		_p2_badge.position = Vector3(0.0, _hangar_hero_top_p2 + 1.25, 0.0)

	for psid_k in _hangar_parked_nodes.keys():
		var pn: Node3D = _hangar_parked_nodes[psid_k] as Node3D
		if pn != null and is_instance_valid(pn):
			var sid_s: String = str(psid_k)
			pn.visible = (sid_s != SquadronState.selected_ship_id) and (not is_split or sid_s != SquadronState.p2_ship_id)

	if not is_split:
		var is_mob_lay: bool = SquadronState.is_mobile_platform()
		_ship_base_y = 0.0
		_ship_base_pos = Vector3(2.6, _ship_base_y, 3.5) if _hangar_hero_ext_p1 > 18.0 else Vector3(1.8, _ship_base_y, 3.5)
		if not _launch_active:
			_ship_pivot.position = _ship_base_pos
			_ship_pivot.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg, 0.0)
		var cam_mul: float = clampf(_hangar_hero_ext_p1 / 12.5, 0.94, 1.48)
		if is_mob_lay:
			# Mobile landscape (368px left menu): shift camera left/back so starfighter sits unobstructed & centered in right 65%
			var mob_off: Vector3 = Vector3(-11.8, 5.2, 19.6) * cam_mul
			var mob_cam: Vector3 = _ship_base_pos + mob_off
			mob_cam.x = clampf(mob_cam.x, -26.0, -5.5)
			mob_cam.y = clampf(mob_cam.y, 3.0, 12.2)
			mob_cam.z = clampf(mob_cam.z, 15.5, 34.0)
			_hangar_ext_cam_pos = mob_cam
			_hangar_ext_cam_look = _ship_base_pos + Vector3(-2.6, 2.0, -11.5)
			_hangar_ext_cam_fov = 46.0
		else:
			var base_off: Vector3 = HANGAR_BASE_CAM_POS - Vector3(1.8, 0.0, 3.5)
			var base_dir: Vector3 = HANGAR_BASE_CAM_LOOK - HANGAR_BASE_CAM_POS
			var scaled_cam: Vector3 = _ship_base_pos + base_off * cam_mul
			scaled_cam.x = clampf(scaled_cam.x, -26.0, -4.5)
			scaled_cam.y = clampf(scaled_cam.y, 2.8, 12.0)
			scaled_cam.z = clampf(scaled_cam.z, 14.0, 33.0)
			_hangar_ext_cam_pos = scaled_cam
			_hangar_ext_cam_look = _hangar_ext_cam_pos + base_dir
			_hangar_ext_cam_fov = 44.0
	else:
		var ext1: float = _hangar_hero_ext_p1
		var ext2: float = _hangar_hero_ext_p2
		var r1: float = ext1 * 0.48
		var r2: float = ext2 * 0.48
		var sep: float = clampf(r1 + r2 + 3.4, 10.5, 23.8)
		var size_t: float = clampf(((ext1 + ext2) - 16.0) / 27.0, 0.0, 1.0)
		var base_z: float = 2.6 - size_t * 10.5
		var center_x: float = 1.2
		var p1_x: float = center_x - 0.5 * (sep + r2 - r1)
		var p2_x: float = p1_x + sep
		var p1_z: float = base_z + 0.9
		var p2_z: float = base_z - 0.7
		_ship_base_y = 0.0
		_ship_base_y_p2 = 0.0
		_ship_base_pos = Vector3(p1_x, _ship_base_y, p1_z)
		_ship_base_pos_p2 = Vector3(p2_x, _ship_base_y_p2, p2_z)
		if not _launch_active:
			_ship_pivot.position = _ship_base_pos
			_ship_pivot.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg, 0.0)
			if _ship_pivot_p2 != null:
				_ship_pivot_p2.position = _ship_base_pos_p2
				_ship_pivot_p2.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg_p2, 0.0)
		var total_w: float = sep + r1 + r2
		var fov_deg: float = 46.0 + size_t * 2.5
		var tan_v: float = tan(deg_to_rad(fov_deg * 0.5))
		var tan_h: float = tan_v * (16.0 / 9.0)
		var dist: float = clampf(total_w / (0.94 * tan_h), 24.0, 43.0)
		var cam_angle: float = 0.22
		var fz_c: float = (p1_z + p2_z) * 0.5
		var shift_left: float = 0.34 * dist * tan_h
		var cam_x: float = clampf(center_x - shift_left - sin(cam_angle) * dist * 0.55, -21.0, -8.0)
		var cam_y: float = clampf(5.2 + size_t * 3.0, 5.0, 8.5)
		var cam_z: float = clampf(fz_c + cos(cam_angle) * dist, 23.0, 34.0)
		_hangar_ext_cam_pos = Vector3(cam_x, cam_y, cam_z)
		_hangar_ext_cam_look = Vector3(center_x - shift_left * 0.96, 2.5 + size_t * 0.7, fz_c - 10.0)
		_hangar_ext_cam_fov = fov_deg

	_sync_contact_shadows()
	if not _in_briefing_room:
		_cam_target_pos = _hangar_ext_cam_pos
		_cam_target_look = _hangar_ext_cam_look
		_cam_target_fov = _hangar_ext_cam_fov
		if not _cam_glide_active:
			_cam_cur_pos = _hangar_ext_cam_pos
			_cam_cur_look = _hangar_ext_cam_look
			_cam_cur_fov = _hangar_ext_cam_fov
			if _cam != null and not _hangar_cockpit_preview and not _launch_active and not VRManager.vr_active:
				_cam.fov = _hangar_ext_cam_fov
				_cam.near = 0.1
				_cam.look_at_from_position(_hangar_ext_cam_pos, _hangar_ext_cam_look, Vector3.UP)

func _get_hangar_landed_rot_deg(ship_id: String) -> Vector3:
	match ship_id:
		"bwing":
			return Vector3(0.0, 0.0, -90.0)
		"firespray":
			return Vector3(90.0, 0.0, 0.0)
		_:
			return Vector3.ZERO

func _set_showcase_ship(ship_id: String) -> void:
	for ch in _ship_pivot.get_children():
		if ch != _launch_engine_light and ch != _p1_badge:
			ch.queue_free()
	var spec: Dictionary = ShipCatalog.get_ship(ship_id)
	SquadronState.selected_ship_id = ship_id
	var hero_ext: float = clampf(float(spec.get("extent", 12.5)), 5.4, 21.5)
	_hangar_hero_ext_p1 = hero_ext
	var hero: Node3D = ShipCatalog.instantiate_glb(str(spec["glb"]), hero_ext, float(spec.get("rot_y", 180.0)), true, spec, false)
	_hangar_hero_node = hero
	_hangar_vulture_anim = null
	_hangar_wing_pivots = ShipCatalog.setup_wing_pivots(hero, ship_id, true)
	_hangar_wings_folded = true
	_hangar_fold_t = 1.0
	_ship_pivot.add_child(hero)
	_hangar_landed_rot_p1 = _get_hangar_landed_rot_deg(ship_id)
	hero.rotation_degrees = _hangar_landed_rot_p1
	_hangar_astromech = hero.find_child("AstromechDome", true, false) as Node3D
	_hangar_astro_t = 1.6
	_hangar_astro_target = 0.0
	if ship_id == "eta2_ahsoka" and _hangar_astromech != null:
		var r7_tex: Texture2D = ShipCatalog._load_pbr_tex("res://assets/liveries/eta2_ahsoka_r7.png")
		if r7_tex != null:
			_apply_astromech_skin(_hangar_astromech, r7_tex)
	# Ground hero cleanly onto deck_y = 0.0 inside standardized Blender hangars
	var hb: AABB = ShipCatalog._calc_aabb(hero)
	if hb.size.length_squared() > 0.0001:
		hero.position.y += (0.04 - hb.position.y)
	_hangar_landed_y_p1 = hero.position.y
	if ship_id == "vulture" or ship_id == "vulture_tpm" or ship_id == "hyena" or ship_id == "tie_droid":
		_showcase_base_yaw_deg = 158.0 if ship_id == "hyena" else (-152.0 if ship_id == "tie_droid" else -168.0)
		_hangar_vulture_flight_y = hero.position.y
		var va := VultureAnimator.new(hero)
		if va.is_valid():
			_hangar_vulture_anim = va
			_hangar_vulture_anim.apply_pose(1.0, 0.0, 0.0)
			var hb_w: AABB = ShipCatalog._calc_aabb(hero)
			if hb_w.size.length_squared() > 0.0001:
				_hangar_vulture_walker_y = hero.position.y + (0.04 - hb_w.position.y)
			else:
				_hangar_vulture_walker_y = hero.position.y
			hero.position.y = _hangar_vulture_walker_y
	else:
		_showcase_base_yaw_deg = -118.0
	var final_bb: AABB = ShipCatalog._calc_aabb(hero)
	_hangar_hero_top_p1 = clampf(final_bb.end.y, 1.8, 9.5) if final_bb.size.length_squared() > 0.0001 else 3.2
	_ship_base_y = 0.0
	_ensure_hangar_matches_selection()
	_refresh_hangar_layout()
	_sync_hangar_wings_btn()
	if _hangar_cockpit_preview:
		_rebuild_hangar_cockpit()

func _set_showcase_ship_p2(ship_id: String) -> void:
	if _ship_pivot_p2 == null:
		return
	for ch in _ship_pivot_p2.get_children():
		if ch != _launch_engine_light_p2 and ch != _p2_badge:
			ch.queue_free()
	var resolved_id: String = ship_id if ShipCatalog.SHIPS.has(ship_id) else "ywing"
	SquadronState.p2_ship_id = resolved_id
	_hangar_ship_id_p2 = resolved_id
	var spec: Dictionary = ShipCatalog.get_ship(resolved_id)
	var hero_ext: float = clampf(float(spec.get("extent", 12.5)), 5.4, 21.5)
	_hangar_hero_ext_p2 = hero_ext
	var hero: Node3D = ShipCatalog.instantiate_glb(str(spec["glb"]), hero_ext, float(spec.get("rot_y", 180.0)), true, spec, false)
	_hangar_hero_p2 = hero
	_hangar_vulture_anim_p2 = null
	_hangar_wing_pivots_p2 = ShipCatalog.setup_wing_pivots(hero, resolved_id, true)
	if not _hangar_wings_folded and not _hangar_wing_pivots_p2.is_empty():
		ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, _hangar_fold_t)
	_ship_pivot_p2.add_child(hero)
	_hangar_landed_rot_p2 = _get_hangar_landed_rot_deg(resolved_id)
	hero.rotation_degrees = _hangar_landed_rot_p2
	_hangar_astromech_p2 = hero.find_child("AstromechDome", true, false) as Node3D
	_hangar_astro_t_p2 = 2.1
	_hangar_astro_target_p2 = 0.0
	if resolved_id == "eta2_ahsoka" and _hangar_astromech_p2 != null:
		var r7_tex: Texture2D = ShipCatalog._load_pbr_tex("res://assets/liveries/eta2_ahsoka_r7.png")
		if r7_tex != null:
			_apply_astromech_skin(_hangar_astromech_p2, r7_tex)
	# Ground P2 hero cleanly onto deck_y = 0.0 inside standardized Blender hangars
	var hb: AABB = ShipCatalog._calc_aabb(hero)
	if hb.size.length_squared() > 0.0001:
		hero.position.y += (0.04 - hb.position.y)
	_hangar_landed_y_p2 = hero.position.y
	if resolved_id == "vulture" or resolved_id == "vulture_tpm" or resolved_id == "hyena" or resolved_id == "tie_droid":
		_showcase_base_yaw_deg_p2 = -152.0 if resolved_id == "tie_droid" else -162.0
		_hangar_vulture_flight_y_p2 = hero.position.y
		var va := VultureAnimator.new(hero)
		if va.is_valid():
			_hangar_vulture_anim_p2 = va
			_hangar_vulture_anim_p2.apply_pose(1.0, 0.0, 0.0)
			var hb_w: AABB = ShipCatalog._calc_aabb(hero)
			if hb_w.size.length_squared() > 0.0001:
				_hangar_vulture_walker_y_p2 = hero.position.y + (0.04 - hb_w.position.y)
			else:
				_hangar_vulture_walker_y_p2 = hero.position.y
			var pose_b: float = 1.0 if _hangar_wings_folded else _hangar_fold_t
			_hangar_vulture_anim_p2.apply_pose(pose_b, 0.0, 0.0)
			hero.position.y = lerpf(_hangar_vulture_flight_y_p2, _hangar_vulture_walker_y_p2, pose_b)
	else:
		_showcase_base_yaw_deg_p2 = -124.0
	var final_bb: AABB = ShipCatalog._calc_aabb(hero)
	_hangar_hero_top_p2 = clampf(final_bb.end.y, 1.8, 9.5) if final_bb.size.length_squared() > 0.0001 else 3.2
	_ship_base_y_p2 = 0.0
	_ensure_hangar_matches_selection()
	_refresh_hangar_layout()
	_sync_hangar_wings_btn()

func _has_any_hangar_wings() -> bool:
	var p1_has: bool = (not _hangar_wing_pivots.is_empty()) or (_hangar_vulture_anim != null) or (_hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and ShipCatalog.has_landing_gear(_hangar_hero_node))
	var p2_has: bool = SquadronState.splitscreen_enabled and ((not _hangar_wing_pivots_p2.is_empty()) or (_hangar_vulture_anim_p2 != null) or (_hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and ShipCatalog.has_landing_gear(_hangar_hero_p2)))
	return p1_has or p2_has

func _toggle_hangar_wings() -> void:
	if not _has_any_hangar_wings():
		return
	_hangar_wings_folded = not _hangar_wings_folded
	FlightAudio.play_sfx("sfoils", -9.5)
	_sync_hangar_wings_btn()

func _sync_hangar_wings_btn() -> void:
	if _hangar_wings_btn != null and is_instance_valid(_hangar_wings_btn):
		_hangar_wings_btn.visible = _has_any_hangar_wings()
		var is_mob_w: bool = SquadronState.is_mobile_platform()
		var any_vulture: bool = (_hangar_vulture_anim != null) or (SquadronState.splitscreen_enabled and _hangar_vulture_anim_p2 != null)
		var any_foil: bool = (not _hangar_wing_pivots.is_empty()) or (SquadronState.splitscreen_enabled and not _hangar_wing_pivots_p2.is_empty())
		if any_vulture and not any_foil:
			if is_mob_w:
				_hangar_wings_btn.text = "MODE: WALKER" if _hangar_wings_folded else "MODE: FLIGHT"
			else:
				_hangar_wings_btn.text = "MODE: WALKER [F/Y]" if _hangar_wings_folded else "MODE: FLIGHT [F/Y]"
		else:
			if is_mob_w:
				_hangar_wings_btn.text = "WINGS: LANDED" if _hangar_wings_folded else "WINGS: ATTACK"
			else:
				_hangar_wings_btn.text = "WINGS: LANDED [F/Y]" if _hangar_wings_folded else "WINGS: ATTACK [F/Y]"

func set_hangar_cockpit_preview(on: bool) -> void:
	_toggle_hangar_cockpit(1 if on else 0)

func _toggle_hangar_cockpit(force_val: int = -1) -> void:
	var want: bool = (not _hangar_cockpit_preview) if force_val < 0 else (force_val == 1)
	if want == _hangar_cockpit_preview and (_hangar_cockpit_node != null or not want):
		_sync_hangar_cockpit_btn()
		return
	_hangar_cockpit_preview = want
	if want:
		_in_briefing_room = false
		_cam_glide_active = false
		if _ship_pivot != null:
			_ship_pivot.visible = false
		if _ship_pivot_p2 != null:
			_ship_pivot_p2.visible = false
		_rebuild_hangar_cockpit()
	else:
		if _hangar_cockpit_node != null and is_instance_valid(_hangar_cockpit_node):
			_hangar_cockpit_node.queue_free()
		_hangar_cockpit_node = null
		_refresh_hangar_layout()
	_sync_hangar_cockpit_btn()

func _rebuild_hangar_cockpit() -> void:
	if _hangar_cockpit_node != null and is_instance_valid(_hangar_cockpit_node):
		_hangar_cockpit_node.queue_free()
		_hangar_cockpit_node = null
	var sid := SquadronState.selected_ship_id if not SquadronState.selected_ship_id.is_empty() else "xwing"
	_hangar_cockpit_node = ShipCatalog.instantiate_cockpit(sid)
	_hangar_cockpit_node.position = Vector3(0.0, 2.2, 2.0)
	_hangar_cockpit_node.rotation_degrees = Vector3(0.0, 0.0, 0.0)
	add_child(_hangar_cockpit_node)
	var sp := ShipCatalog.get_cockpit_spec(sid)
	var eye_local: Vector3 = sp.get("eye", Vector3(0.02, -0.02, 0.14))
	if _cam != null:
		_cam.near = 0.04
		_cam.fov = 82.0
		var eye_w := _hangar_cockpit_node.to_global(eye_local)
		var look_w := _hangar_cockpit_node.to_global(eye_local + Vector3(0.0, -0.02, -6.0))
		_cam.look_at_from_position(eye_w, look_w, Vector3.UP)

func _sync_hangar_cockpit_btn() -> void:
	if _hangar_cockpit_btn != null and is_instance_valid(_hangar_cockpit_btn):
		if SquadronState.is_mobile_platform():
			_hangar_cockpit_btn.text = "EXTERIOR" if _hangar_cockpit_preview else "COCKPIT"
		else:
			_hangar_cockpit_btn.text = "EXTERIOR [V]" if _hangar_cockpit_preview else "COCKPIT [V]"
		SwUiTheme.style_button(_hangar_cockpit_btn, _hangar_cockpit_preview, false)
		_apply_controller_focus_ring_btn(_hangar_cockpit_btn, false)

func _add_view_mode_row(parent: VBoxContainer, tab_to_refresh: String) -> void:
	var is_mob_v: bool = SquadronState.is_mobile_platform()
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 5)
	parent.add_child(row)
	var lbl := Label.new()
	lbl.text = "VIEW:"
	lbl.custom_minimum_size = Vector2(68 if is_mob_v else 58, 0)
	lbl.add_theme_font_size_override("font_size", 11 if is_mob_v else 10)
	lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	row.add_child(lbl)
	for md in [[0, "FAR"], [1, "NEAR"], [2, "COCKPIT"]]:
		var mid: int = int(md[0])
		var mb := Button.new()
		mb.name = "ViewModeBtn_%d" % mid
		mb.text = str(md[1])
		mb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		mb.custom_minimum_size = Vector2(0, 34 if is_mob_v else 26)
		mb.add_theme_font_size_override("font_size", 12 if is_mob_v else 10)
		mb.focus_mode = Control.FOCUS_ALL
		SwUiTheme.style_button(mb, SquadronState.default_cam_mode == mid, false)
		mb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "ViewModeBtn_%d" % mid
			SquadronState.default_cam_mode = mid
			SquadronState.save_settings()
			_switch_tab(tab_to_refresh)
		)
		row.add_child(mb)

func _is_fullscreen_enabled() -> bool:
	var v = SquadronState.get("fullscreen_enabled")
	if v != null:
		return bool(v)
	var m := DisplayServer.window_get_mode()
	return m == DisplayServer.WINDOW_MODE_FULLSCREEN or m == DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN

func _sync_display_btn() -> void:
	_last_fs_state = _is_fullscreen_enabled()
	if _display_btn != null and is_instance_valid(_display_btn):
		_display_btn.text = "DISPLAY: FULLSCREEN [F11]" if _last_fs_state else "DISPLAY: WINDOWED [F11]"

func _is_descendant_of(node: Node, ancestor: Node) -> bool:
	if node == null or ancestor == null:
		return false
	var cur: Node = node
	while cur != null:
		if cur == ancestor:
			return true
		cur = cur.get_parent()
	return false

func _apply_controller_focus_ring_btn(btn: Button, is_primary: bool = false) -> void:
	if btn == null or not is_instance_valid(btn):
		return
	var focus_bg: Color = Color(0.86, 0.54, 0.16, 0.98) if is_primary else Color(0.16, 0.19, 0.24, 0.96)
	var border_c: Color = SwUiTheme.HOLO_WHITE if is_primary else SwUiTheme.AMBER_SOFT
	var sb := SwUiTheme.make_button_style(focus_bg, border_c, 4, 2, 2, 3)
	sb.shadow_color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.40)
	btn.add_theme_stylebox_override("focus", sb)
	btn.add_theme_color_override("font_focus_color", SwUiTheme.HOLO_WHITE)

func _apply_controller_focus_rings_recursive(node: Node) -> void:
	if node == null or not is_instance_valid(node):
		return
	if node is Button:
		var b := node as Button
		if b.focus_mode != Control.FOCUS_NONE:
			var is_prim: bool = (b == _floating_launch_btn or b == _credits_back_btn or b == _upd_install_btn)
			_apply_controller_focus_ring_btn(b, is_prim)
	for ch in node.get_children():
		_apply_controller_focus_rings_recursive(ch)

func _find_focusable_by_name(root: Node, target_name: String) -> Control:
	if root == null or not is_instance_valid(root) or target_name.is_empty():
		return null
	if root is Control and str(root.name) == target_name:
		var c := root as Control
		if c.is_visible_in_tree() and c.focus_mode != Control.FOCUS_NONE:
			if not (c is BaseButton and (c as BaseButton).disabled):
				return c
	for ch in root.get_children():
		if ch == null or not is_instance_valid(ch) or ch.is_queued_for_deletion():
			continue
		var found := _find_focusable_by_name(ch, target_name)
		if found != null:
			return found
	return null

func _find_first_focusable_button(root: Node) -> Control:
	if root == null or not is_instance_valid(root):
		return null
	for ch in root.get_children():
		if ch == null or not is_instance_valid(ch) or ch.is_queued_for_deletion():
			continue
		if ch is BaseButton:
			var bb := ch as BaseButton
			if bb.is_visible_in_tree() and not bb.disabled and bb.focus_mode != Control.FOCUS_NONE:
				return bb
		var sub := _find_first_focusable_button(ch)
		if sub != null:
			return sub
	return null

func _find_last_focusable_control(root: Node) -> Control:
	if root == null or not is_instance_valid(root):
		return null
	var children := root.get_children()
	for i in range(children.size() - 1, -1, -1):
		var ch := children[i]
		if ch == null or not is_instance_valid(ch) or ch.is_queued_for_deletion():
			continue
		var sub := _find_last_focusable_control(ch)
		if sub != null:
			return sub
		if ch is Control:
			var c := ch as Control
			if c.is_visible_in_tree() and c.focus_mode != Control.FOCUS_NONE:
				if not (c is BaseButton and (c as BaseButton).disabled):
					return c
	return null

func _ensure_gamepad_focus() -> void:
	if not is_inside_tree() or _launch_active:
		return
	var active_modal: Control = null
	if _update_overlay != null and _update_overlay.visible:
		active_modal = _update_panel
	elif _credits_overlay != null and _credits_overlay.visible:
		active_modal = _credits_panel
	elif _galaxy_overlay != null and _galaxy_overlay.visible:
		active_modal = _galaxy_overlay

	if active_modal == null and not _pending_focus_name.is_empty():
		var want_name: String = _pending_focus_name
		_pending_focus_name = ""
		var restored: Control = _find_focusable_by_name(_tab_content, want_name)
		if restored == null:
			restored = _find_focusable_by_name(_ui_panel, want_name)
		if restored == null and _launch_dock != null:
			restored = _find_focusable_by_name(_launch_dock, want_name)
		if restored != null and is_instance_valid(restored):
			restored.grab_focus()
			return

	var cur: Control = get_viewport().gui_get_focus_owner()
	if cur != null and is_instance_valid(cur) and not cur.is_queued_for_deletion() and cur.is_visible_in_tree():
		var blocked_disabled := (cur is BaseButton and (cur as BaseButton).disabled)
		if not blocked_disabled:
			if active_modal != null:
				if _is_descendant_of(cur, active_modal):
					return
			else:
				if _is_descendant_of(cur, _ui_panel) or (_launch_dock != null and _is_descendant_of(cur, _launch_dock)) or (_music_dock != null and _is_descendant_of(cur, _music_dock)) or (_now_playing_dock != null and _is_descendant_of(cur, _now_playing_dock)):
					return

	var target: Control = null
	if active_modal != null:
		if active_modal == _credits_panel and _credits_back_btn != null and is_instance_valid(_credits_back_btn) and _credits_back_btn.is_visible_in_tree():
			target = _credits_back_btn
		elif active_modal == _update_panel:
			if _upd_install_btn != null and is_instance_valid(_upd_install_btn) and not _upd_install_btn.disabled and _upd_install_btn.is_visible_in_tree():
				target = _upd_install_btn
			elif _upd_check_btn != null and is_instance_valid(_upd_check_btn) and not _upd_check_btn.disabled and _upd_check_btn.is_visible_in_tree():
				target = _upd_check_btn
			else:
				target = _find_first_focusable_button(_update_panel)
		elif active_modal == _galaxy_overlay and not _galaxy_pin_items.is_empty():
			for pi in _galaxy_pin_items:
				if str(pi.get("id", "")) == SquadronState.selected_map_id:
					target = pi.get("btn", null) as Control
					break
			if target == null:
				target = _galaxy_pin_items[0].get("btn", null) as Control
		else:
			target = _find_first_focusable_button(active_modal)
	else:
		if _active_tab == "assault" and _battle_timeline_bar != null and is_instance_valid(_battle_timeline_bar) and _battle_timeline_bar.is_visible_in_tree():
			target = _battle_timeline_bar
		else:
			target = _find_first_focusable_button(_tab_content)
		if target == null:
			target = _find_first_focusable_button(_ui_panel)
	if target != null and is_instance_valid(target):
		target.grab_focus()

func _cycle_nav_tab(dir: int) -> void:
	if _tab_order.is_empty():
		return
	var idx := _tab_order.find(_active_tab)
	if idx < 0:
		idx = 0
	var next_idx := (idx + dir + _tab_order.size()) % _tab_order.size()
	_pending_focus_name = ""
	FlightAudio.play_sfx("ui_switch", -10.0)
	_switch_tab(_tab_order[next_idx])

func _step_battle_map(dir: int, focus_name: String = "") -> void:
	if ShipCatalog.THEATERS.is_empty():
		return
	if focus_name.is_empty():
		var cur_f := get_viewport().gui_get_focus_owner() if get_viewport() != null else null
		if cur_f != null and is_instance_valid(cur_f):
			focus_name = str(cur_f.name)
		else:
			focus_name = "BattleTimelineBar"
	_pending_focus_name = focus_name
	FlightAudio.play_sfx("ui_switch", -10.0)
	_select_battle_index((_selected_battle_idx + dir + ShipCatalog.THEATERS.size()) % ShipCatalog.THEATERS.size())

func _is_in_multi_col_row(ctrl: Control) -> bool:
	if ctrl == null or not is_instance_valid(ctrl):
		return false
	var par := ctrl.get_parent()
	if par == null or not is_instance_valid(par):
		return false
	if par is GridContainer:
		return (par as GridContainer).columns > 1
	if par is HBoxContainer:
		var focusable_cnt: int = 0
		for ch in par.get_children():
			if ch is Control:
				var c := ch as Control
				if c.is_visible_in_tree() and c.focus_mode != Control.FOCUS_NONE:
					if not (c is BaseButton and (c as BaseButton).disabled):
						focusable_cnt += 1
		return focusable_cnt > 1
	return false

func _should_dpad_switch_battle(cur_focus: Control) -> bool:
	if _active_tab != "assault":
		return false
	if cur_focus == null or not is_instance_valid(cur_focus):
		return true
	if cur_focus == _battle_prev_btn or cur_focus == _battle_next_btn or cur_focus == _battle_timeline_bar or cur_focus == _floating_launch_btn:
		return true
	if _is_descendant_of(cur_focus, _tab_content) and not _is_in_multi_col_row(cur_focus):
		return true
	return false

func _navigate_galaxy_pin(dir: Vector2) -> bool:
	if _galaxy_pin_items.is_empty() or dir.length_squared() < 0.01:
		return false
	var ndir := dir.normalized()
	var cur := get_viewport().gui_get_focus_owner()
	var cur_idx: int = -1
	for i in range(_galaxy_pin_items.size()):
		if _galaxy_pin_items[i].get("btn", null) == cur:
			cur_idx = i
			break
	if cur_idx < 0:
		var first_btn: Control = _galaxy_pin_items[0].get("btn", null) as Control
		if first_btn != null and is_instance_valid(first_btn):
			first_btn.grab_focus()
			return true
		return false
	var cur_xy: Vector2 = _galaxy_pin_items[cur_idx]["xy"] as Vector2
	var best_idx: int = -1
	var best_score: float = 99999.0
	for i in range(_galaxy_pin_items.size()):
		if i == cur_idx:
			continue
		var p_xy: Vector2 = _galaxy_pin_items[i]["xy"] as Vector2
		var dvec: Vector2 = p_xy - cur_xy
		var along: float = dvec.dot(ndir)
		if along <= 0.015:
			continue
		var perp: float = absf(dvec.x * (-ndir.y) + dvec.y * ndir.x)
		if perp > along * 2.4 + 0.14:
			continue
		var score: float = along + perp * 2.15
		if score < best_score:
			best_score = score
			best_idx = i
	if best_idx < 0:
		# Soft wrap around to the opposite side of the galaxy along ndir
		var worst_along: float = 99999.0
		for i in range(_galaxy_pin_items.size()):
			if i == cur_idx:
				continue
			var p_xy: Vector2 = _galaxy_pin_items[i]["xy"] as Vector2
			var dvec: Vector2 = p_xy - cur_xy
			var along: float = dvec.dot(ndir)
			var perp: float = absf(dvec.x * (-ndir.y) + dvec.y * ndir.x)
			var wrap_score: float = along + perp * 0.45
			if wrap_score < worst_along:
				worst_along = wrap_score
				best_idx = i
	if best_idx >= 0:
		var target_btn: Control = _galaxy_pin_items[best_idx].get("btn", null) as Control
		if target_btn != null and is_instance_valid(target_btn):
			FlightAudio.play_sfx("ui_switch", -12.0)
			target_btn.grab_focus()
			return true
	return false

func _trigger_primary_launch() -> void:
	if _launch_active:
		return
	if _update_overlay != null and _update_overlay.visible:
		if _upd_install_btn != null and is_instance_valid(_upd_install_btn) and not _upd_install_btn.disabled:
			_upd_install_btn.emit_signal("pressed")
		return
	if _credits_overlay != null and _credits_overlay.visible:
		return
	if _galaxy_overlay != null and _galaxy_overlay.visible:
		var cur_g := get_viewport().gui_get_focus_owner()
		if cur_g is BaseButton and _is_descendant_of(cur_g, _galaxy_overlay):
			(cur_g as BaseButton).emit_signal("pressed")
		return
	if _primary_launch_btn != null and is_instance_valid(_primary_launch_btn) and _primary_launch_btn.is_visible_in_tree() and not _primary_launch_btn.disabled:
		_primary_launch_btn.emit_signal("pressed")

func _input(event: InputEvent) -> void:
	# Edge-triggered LT / RT triggers for instant chronological battle cycling from anywhere on BATTLE tab
	if event is InputEventJoypadMotion:
		var jm := event as InputEventJoypadMotion
		if jm.axis == JOY_AXIS_TRIGGER_LEFT:
			if jm.axis_value > 0.55 and not _lt_trigger_held:
				_lt_trigger_held = true
				var modal_open_t := (_update_overlay != null and _update_overlay.visible) or (_credits_overlay != null and _credits_overlay.visible) or (_galaxy_overlay != null and _galaxy_overlay.visible)
				if not _launch_active and not modal_open_t and _active_tab == "assault":
					_step_battle_map(-1)
					get_viewport().set_input_as_handled()
					return
			elif jm.axis_value < 0.25:
				_lt_trigger_held = false
		elif jm.axis == JOY_AXIS_TRIGGER_RIGHT:
			if jm.axis_value > 0.55 and not _rt_trigger_held:
				_rt_trigger_held = true
				var modal_open_t2 := (_update_overlay != null and _update_overlay.visible) or (_credits_overlay != null and _credits_overlay.visible) or (_galaxy_overlay != null and _galaxy_overlay.visible)
				if not _launch_active and not modal_open_t2 and _active_tab == "assault":
					_step_battle_map(1)
					get_viewport().set_input_as_handled()
					return
			elif jm.axis_value < 0.25:
				_rt_trigger_held = false
		elif _galaxy_overlay != null and _galaxy_overlay.visible and _pad_stick_nav_cd <= 0.0:
			if jm.axis == JOY_AXIS_LEFT_X and absf(jm.axis_value) > 0.62:
				_pad_stick_nav_cd = 0.22
				_navigate_galaxy_pin(Vector2(signf(jm.axis_value), 0.0))
				get_viewport().set_input_as_handled()
				return
			elif jm.axis == JOY_AXIS_LEFT_Y and absf(jm.axis_value) > 0.62:
				_pad_stick_nav_cd = 0.22
				_navigate_galaxy_pin(Vector2(0.0, signf(jm.axis_value)))
				get_viewport().set_input_as_handled()
				return

	var is_pad_btn: bool = (event is InputEventJoypadButton) and (event as InputEventJoypadButton).pressed
	var is_pad_axis: bool = (event is InputEventJoypadMotion) and absf((event as InputEventJoypadMotion).axis_value) > 0.35
	if not is_pad_btn and not is_pad_axis:
		return
	if get_viewport().gui_get_focus_owner() == null:
		_ensure_gamepad_focus()
	if not is_pad_btn:
		return
	var jb := event as InputEventJoypadButton
	if jb.button_index == JOY_BUTTON_B:
		if _update_overlay != null and _update_overlay.visible:
			FlightAudio.play_sfx("ui_click", -10.0)
			_close_update_dialog()
			get_viewport().set_input_as_handled()
			return
		if _credits_overlay != null and _credits_overlay.visible:
			FlightAudio.play_sfx("ui_click", -10.0)
			_close_credits_dialog()
			get_viewport().set_input_as_handled()
			return
		if _galaxy_overlay != null and _galaxy_overlay.visible:
			FlightAudio.play_sfx("ui_click", -10.0)
			_close_galaxy_map()
			get_viewport().set_input_as_handled()
			return
	if _launch_active:
		return
	if _credits_overlay != null and _credits_overlay.visible:
		if jb.button_index == JOY_BUTTON_DPAD_UP and _credits_scroll != null:
			_credits_user_hold = 2.0
			_credits_scroll_y = maxf(0.0, float(_credits_scroll.scroll_vertical) - 48.0)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_DPAD_DOWN and _credits_scroll != null:
			_credits_user_hold = 2.0
			var vb_c: VScrollBar = _credits_scroll.get_v_scroll_bar()
			var max_cy: float = maxf(0.0, vb_c.max_value - vb_c.page) if vb_c != null else 9999.0
			_credits_scroll_y = minf(max_cy, float(_credits_scroll.scroll_vertical) + 48.0)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
			get_viewport().set_input_as_handled()
			return
		return
	if _galaxy_overlay != null and _galaxy_overlay.visible:
		if jb.button_index == JOY_BUTTON_DPAD_LEFT:
			_navigate_galaxy_pin(Vector2.LEFT)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_DPAD_RIGHT:
			_navigate_galaxy_pin(Vector2.RIGHT)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_DPAD_UP:
			_navigate_galaxy_pin(Vector2.UP)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_DPAD_DOWN:
			_navigate_galaxy_pin(Vector2.DOWN)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_A or jb.button_index == JOY_BUTTON_START:
			var foc_g := get_viewport().gui_get_focus_owner()
			if foc_g is BaseButton and _is_descendant_of(foc_g, _galaxy_overlay):
				(foc_g as BaseButton).emit_signal("pressed")
				get_viewport().set_input_as_handled()
				return
		return
	if _update_overlay != null and _update_overlay.visible:
		return
	if jb.button_index == JOY_BUTTON_DPAD_LEFT or jb.button_index == JOY_BUTTON_DPAD_RIGHT:
		var foc_cur := get_viewport().gui_get_focus_owner()
		if _should_dpad_switch_battle(foc_cur):
			var d_step: int = -1 if jb.button_index == JOY_BUTTON_DPAD_LEFT else 1
			var keep_name: String = str(foc_cur.name) if (foc_cur != null and is_instance_valid(foc_cur)) else "BattleTimelineBar"
			_step_battle_map(d_step, keep_name)
			get_viewport().set_input_as_handled()
			return
	if jb.button_index == JOY_BUTTON_LEFT_SHOULDER:
		_cycle_nav_tab(-1)
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_RIGHT_SHOULDER:
		_cycle_nav_tab(1)
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_Y:
		_toggle_hangar_wings()
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_START:
		_trigger_primary_launch()
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_BACK:
		FlightAudio.play_sfx("ui_switch", -10.0)
		_toggle_hangar_cockpit()
		get_viewport().set_input_as_handled()

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_ESCAPE:
			if _update_overlay != null and _update_overlay.visible:
				_close_update_dialog()
				return
			if _credits_overlay != null and _credits_overlay.visible:
				_close_credits_dialog()
				return
			if _galaxy_overlay != null and _galaxy_overlay.visible:
				_close_galaxy_map()
				return
		if event.physical_keycode == KEY_F:
			_toggle_hangar_wings()
		elif event.physical_keycode == KEY_V:
			FlightAudio.play_sfx("ui_switch", -10.0)
			_toggle_hangar_cockpit()
		elif event.physical_keycode == KEY_M:
			if not (get_viewport().gui_get_focus_owner() is LineEdit):
				FlightAudio.play_sfx("ui_click", -10.0)
				SquadronState.toggle_music_muted()
				_sync_music_mute_btn()

func _build_ui() -> void:
	_ui_layer = CanvasLayer.new()
	_ui_layer.layer = 10
	add_child(_ui_layer)
	var ui: CanvasLayer = _ui_layer

	var is_mob_ui := SquadronState.is_mobile_platform()
	_ui_panel = PanelContainer.new()
	_ui_panel.theme = SwUiTheme.build_theme()
	_ui_panel.anchor_left = 0.0
	_ui_panel.anchor_right = 0.0
	_ui_panel.anchor_top = 0.0
	_ui_panel.anchor_bottom = 1.0
	_ui_panel.offset_left = 10 if is_mob_ui else 36
	_ui_panel.offset_top = 8 if is_mob_ui else 28
	_ui_panel.offset_right = 368 if is_mob_ui else 532
	_ui_panel.offset_bottom = -8 if is_mob_ui else -28
	var ps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.80, 0, 0, 2)
	ps.content_margin_left = 10 if is_mob_ui else 22
	ps.content_margin_right = 10 if is_mob_ui else 22
	ps.content_margin_top = 8 if is_mob_ui else 16
	ps.content_margin_bottom = 8 if is_mob_ui else 16
	_ui_panel.add_theme_stylebox_override("panel", ps)
	ui.add_child(_ui_panel)

	# Bottom-right floating Launch button (outside left scroll sidebar so zero scrolling needed)
	_launch_dock = PanelContainer.new()
	_launch_dock.name = "HangarLaunchDock"
	_launch_dock.theme = SwUiTheme.build_theme()
	_launch_dock.anchor_left = 1.0
	_launch_dock.anchor_right = 1.0
	_launch_dock.anchor_top = 1.0
	_launch_dock.anchor_bottom = 1.0
	_launch_dock.offset_left = -266 if is_mob_ui else -316
	_launch_dock.offset_right = -12 if is_mob_ui else -36
	_launch_dock.offset_top = -64 if is_mob_ui else -86
	_launch_dock.offset_bottom = -10 if is_mob_ui else -28
	var lps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	lps.content_margin_left = 4
	lps.content_margin_right = 4
	lps.content_margin_top = 4
	lps.content_margin_bottom = 4
	_launch_dock.add_theme_stylebox_override("panel", lps)
	_floating_launch_btn = Button.new()
	_floating_launch_btn.name = "HangarLaunchButton"
	_floating_launch_btn.text = "DEPLOY TO BATTLE"
	_floating_launch_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_floating_launch_btn.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_floating_launch_btn.custom_minimum_size = Vector2(0, 46 if is_mob_ui else 50)
	_floating_launch_btn.clip_text = true
	_floating_launch_btn.focus_mode = Control.FOCUS_ALL
	_floating_launch_btn.add_theme_font_size_override("font_size", 16 if is_mob_ui else 17)
	SwUiTheme.style_button(_floating_launch_btn, false, true)
	_floating_launch_btn.pressed.connect(func():
		if _floating_launch_cb.is_valid():
			_floating_launch_cb.call()
	)
	_launch_dock.add_child(_floating_launch_btn)
	ui.add_child(_launch_dock)
	_primary_launch_btn = _floating_launch_btn

	# Top-right floating Music Mute toggle (stays reachable without scrolling)
	_music_dock = PanelContainer.new()
	_music_dock.name = "MenuMusicMuteDock"
	_music_dock.theme = SwUiTheme.build_theme()
	_music_dock.anchor_left = 1.0
	_music_dock.anchor_right = 1.0
	_music_dock.anchor_top = 0.0
	_music_dock.anchor_bottom = 0.0
	_music_dock.offset_left = -64 if is_mob_ui else -84
	_music_dock.offset_right = -12 if is_mob_ui else -36
	_music_dock.offset_top = 8 if is_mob_ui else 28
	_music_dock.offset_bottom = 60 if is_mob_ui else 76
	var mps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	mps.content_margin_left = 4
	mps.content_margin_right = 4
	mps.content_margin_top = 4
	mps.content_margin_bottom = 4
	_music_dock.add_theme_stylebox_override("panel", mps)
	_music_mute_btn = _SwMenuIconBtn.new()
	_music_mute_btn.name = "MenuMusicMuteButton"
	_music_mute_btn.text = ""
	_music_mute_btn.icon_radius = 12.0 if is_mob_ui else 11.0
	_music_mute_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_music_mute_btn.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_music_mute_btn.focus_mode = Control.FOCUS_ALL
	_music_mute_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.toggle_music_muted()
		_sync_music_mute_btn()
	)
	_music_dock.add_child(_music_mute_btn)
	ui.add_child(_music_dock)
	_sync_music_mute_btn()

	# Bottom-center Now Playing classical music banner (between left sidebar & bottom-right Launch dock)
	_now_playing_dock = PanelContainer.new()
	_now_playing_dock.name = "MenuNowPlayingDock"
	_now_playing_dock.theme = SwUiTheme.build_theme()
	_now_playing_dock.anchor_left = 0.0
	_now_playing_dock.anchor_right = 1.0
	_now_playing_dock.anchor_top = 1.0
	_now_playing_dock.anchor_bottom = 1.0
	_now_playing_dock.offset_left = 378 if is_mob_ui else 548
	_now_playing_dock.offset_right = -276 if is_mob_ui else -332
	_now_playing_dock.offset_top = -50 if is_mob_ui else -66
	_now_playing_dock.offset_bottom = -10 if is_mob_ui else -28
	var nps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.78, 0, 0, 2)
	nps.content_margin_left = 8 if is_mob_ui else 11
	nps.content_margin_right = 6 if is_mob_ui else 8
	nps.content_margin_top = 4
	nps.content_margin_bottom = 4
	_now_playing_dock.add_theme_stylebox_override("panel", nps)
	var np_row := HBoxContainer.new()
	np_row.add_theme_constant_override("separation", 6 if is_mob_ui else 8)
	_now_playing_dock.add_child(np_row)
	var np_ico := _SwMenuIconGlyph.new()
	np_ico.name = "MenuNowPlayingIcon"
	np_ico.icon_kind = "music_note"
	np_ico.icon_radius = 8.0 if is_mob_ui else 8.5
	np_ico.icon_color = SwUiTheme.AMBER_SOFT
	np_ico.custom_minimum_size = Vector2(20, 22)
	np_row.add_child(np_ico)
	_now_playing_lbl = Label.new()
	_now_playing_lbl.name = "MenuNowPlayingLabel"
	_now_playing_lbl.text = "NOW PLAYING"
	_now_playing_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_now_playing_lbl.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_now_playing_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_now_playing_lbl.clip_text = true
	_now_playing_lbl.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	_now_playing_lbl.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	_now_playing_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	np_row.add_child(_now_playing_lbl)
	_now_playing_next_btn = _SwMenuIconBtn.new()
	_now_playing_next_btn.name = "MenuNextTrackButton"
	_now_playing_next_btn.text = ""
	_now_playing_next_btn.icon_kind = "next_track"
	_now_playing_next_btn.icon_radius = 7.0
	_now_playing_next_btn.custom_minimum_size = Vector2(28, 28)
	_now_playing_next_btn.focus_mode = Control.FOCUS_ALL
	_now_playing_next_btn.tooltip_text = "Play another random classical track"
	SwUiTheme.style_button(_now_playing_next_btn, false, false)
	_now_playing_next_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		FlightAudio.play_random_menu_music(0.55)
		_sync_now_playing_label()
	)
	np_row.add_child(_now_playing_next_btn)
	ui.add_child(_now_playing_dock)
	_sync_now_playing_label()

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 6 if is_mob_ui else 7)
	_ui_panel.add_child(vb)

	var header := _SwMenuHeader.new()
	header.custom_minimum_size = Vector2(0, 72 if is_mob_ui else 108)
	header.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	header.version_text = SquadronState.get_display_version()
	vb.add_child(header)

	# Navigation tabs
	_tab_buttons.clear()
	_tab_order.clear()
	var tab_row := HBoxContainer.new()
	tab_row.add_theme_constant_override("separation", 4)
	vb.add_child(tab_row)
	var tabs := [
		["assault", "BATTLE"],
		["split", "2P SPLIT"],
		["explorer", "EXPLORER"],
		["vr", "VR 6DOF"],
		["mp", "MP 6v6"],
	]
	if is_mob_ui:
		tabs = [
			["assault", "BATTLE"],
			["explorer", "EXPLORER"],
			["mp", "MP 6v6"],
		]
	for tb in tabs:
		var b := Button.new()
		b.text = tb[1]
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.custom_minimum_size = Vector2(0, 38 if is_mob_ui else 34)
		b.add_theme_font_size_override("font_size", 11 if is_mob_ui else 10)
		if is_mob_ui:
			b.clip_text = true
		b.focus_mode = Control.FOCUS_ALL
		var tid: String = tb[0]
		b.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_switch_tab(tid)
		)
		SwUiTheme.style_button(b, tid == _active_tab, false)
		_tab_buttons[tid] = b
		_tab_order.append(tid)
		tab_row.add_child(b)

	if is_mob_ui:
		var mob_row := HBoxContainer.new()
		mob_row.add_theme_constant_override("separation", 4)
		vb.add_child(mob_row)
		_mobile_ctrl_btn = Button.new()
		_mobile_ctrl_btn.text = "IN: " + SquadronState.get_mobile_control_label()
		_mobile_ctrl_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_mobile_ctrl_btn.custom_minimum_size = Vector2(0, 34)
		_mobile_ctrl_btn.add_theme_font_size_override("font_size", 10)
		_mobile_ctrl_btn.clip_text = true
		SwUiTheme.style_button(_mobile_ctrl_btn, false, false)
		_mobile_ctrl_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			SquadronState.cycle_mobile_control_mode()
			_on_mobile_settings_changed()
		)
		mob_row.add_child(_mobile_ctrl_btn)

		_mobile_gfx_btn = Button.new()
		_mobile_gfx_btn.text = "GFX: " + SquadronState.get_mobile_gfx_label()
		_mobile_gfx_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_mobile_gfx_btn.custom_minimum_size = Vector2(0, 34)
		_mobile_gfx_btn.add_theme_font_size_override("font_size", 10)
		_mobile_gfx_btn.clip_text = true
		SwUiTheme.style_button(_mobile_gfx_btn, false, false)
		_mobile_gfx_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			SquadronState.cycle_mobile_gfx_quality()
			_on_mobile_settings_changed()
		)
		mob_row.add_child(_mobile_gfx_btn)

		_mobile_ui_btn = Button.new()
		_mobile_ui_btn.text = "UI: " + SquadronState.get_mobile_ui_scale_label()
		_mobile_ui_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_mobile_ui_btn.custom_minimum_size = Vector2(0, 34)
		_mobile_ui_btn.add_theme_font_size_override("font_size", 10)
		_mobile_ui_btn.clip_text = true
		SwUiTheme.style_button(_mobile_ui_btn, false, false)
		_mobile_ui_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			SquadronState.cycle_mobile_ui_scale_mode()
			_on_mobile_settings_changed()
		)
		mob_row.add_child(_mobile_ui_btn)

	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.follow_focus = true
	scroll.scroll_deadzone = 12
	vb.add_child(scroll)

	_tab_content = VBoxContainer.new()
	_tab_content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_tab_content.mouse_filter = Control.MOUSE_FILTER_PASS
	_tab_content.add_theme_constant_override("separation", 5)
	scroll.add_child(_tab_content)

	var bottom_row := HBoxContainer.new()
	bottom_row.add_theme_constant_override("separation", 6)
	vb.add_child(bottom_row)

	_credits_btn = Button.new()
	_credits_btn.name = "MenuCreditsButton"
	_credits_btn.text = "CREDITS"
	_credits_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL if is_mob_ui else Control.SIZE_FILL
	_credits_btn.custom_minimum_size = Vector2(88 if is_mob_ui else 78, 40 if is_mob_ui else 34)
	_credits_btn.add_theme_font_size_override("font_size", 12 if is_mob_ui else 10)
	_credits_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_credits_btn, false, false)
	_credits_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_open_credits_dialog()
	)
	bottom_row.add_child(_credits_btn)

	_update_btn = Button.new()
	_update_btn.text = "UPDATE"
	_update_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL if is_mob_ui else Control.SIZE_FILL
	_update_btn.custom_minimum_size = Vector2(88 if is_mob_ui else 76, 40 if is_mob_ui else 34)
	_update_btn.add_theme_font_size_override("font_size", 12 if is_mob_ui else 10)
	_update_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_update_btn, false, false)
	_update_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_open_update_dialog()
	)
	bottom_row.add_child(_update_btn)

	if not is_mob_ui:
		_display_btn = Button.new()
		_display_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_display_btn.custom_minimum_size = Vector2(0, 34)
		_display_btn.add_theme_font_size_override("font_size", 10)
		_display_btn.clip_text = true
		_display_btn.focus_mode = Control.FOCUS_ALL
		SwUiTheme.style_button(_display_btn, false, false)
		_display_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			if SquadronState.has_method("toggle_fullscreen"):
				SquadronState.call("toggle_fullscreen")
			else:
				var cur_fs := _is_fullscreen_enabled()
				DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED if cur_fs else DisplayServer.WINDOW_MODE_FULLSCREEN)
			_sync_display_btn()
		)
		_sync_display_btn()
		bottom_row.add_child(_display_btn)

	var quit_btn := Button.new()
	quit_btn.text = "QUIT"
	quit_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL if is_mob_ui else Control.SIZE_FILL
	quit_btn.custom_minimum_size = Vector2(76 if is_mob_ui else 66, 40 if is_mob_ui else 34)
	quit_btn.add_theme_font_size_override("font_size", 12 if is_mob_ui else 10)
	quit_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(quit_btn, false, false)
	quit_btn.pressed.connect(func(): get_tree().quit())
	bottom_row.add_child(quit_btn)

	_apply_controller_focus_rings_recursive(_ui_panel)
	_apply_controller_focus_rings_recursive(_launch_dock)
	_apply_controller_focus_rings_recursive(_music_dock)
	_apply_controller_focus_rings_recursive(_now_playing_dock)
	_switch_tab("assault")

func _want_launch_dock_visible() -> bool:
	return not _launch_active and _ui_panel != null and _ui_panel.visible and (_galaxy_overlay == null or not _galaxy_overlay.visible) and (_update_overlay == null or not _update_overlay.visible) and (_credits_overlay == null or not _credits_overlay.visible)

func _on_music_track_changed(_title: String, _composer: String, _track_id: String) -> void:
	_sync_now_playing_label()

func _sync_now_playing_label() -> void:
	if _now_playing_lbl == null or not is_instance_valid(_now_playing_lbl):
		return
	var lbl: String = FlightAudio.get_current_track_label()
	if lbl.is_empty():
		_now_playing_lbl.text = "CLASSICAL SOUNDTRACK"
		_now_playing_lbl.tooltip_text = "Classical Soundtrack"
		return
	var prefix: String = "MUTED  |  " if bool(SquadronState.music_muted) else "NOW PLAYING  |  "
	_now_playing_lbl.text = prefix + lbl
	_now_playing_lbl.tooltip_text = lbl
	_now_playing_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED if bool(SquadronState.music_muted) else SwUiTheme.HOLO_WHITE)

func _sync_music_mute_btn(_muted_arg: bool = false) -> void:
	if _music_mute_btn == null or not is_instance_valid(_music_mute_btn):
		return
	var muted: bool = bool(SquadronState.music_muted)
	_music_mute_btn.icon_kind = "music_off" if muted else "music_on"
	_music_mute_btn.tooltip_text = "Unmute music [M]" if muted else "Mute music [M]"
	SwUiTheme.style_button(_music_mute_btn, muted, false)
	_apply_controller_focus_ring_btn(_music_mute_btn, false)
	_music_mute_btn.queue_redraw()
	_sync_now_playing_label()

func _sync_launch_dock_visibility() -> void:
	var vis: bool = _want_launch_dock_visible()
	if _launch_dock != null:
		_launch_dock.visible = vis
	if _now_playing_dock != null:
		_now_playing_dock.visible = vis
	if _music_dock != null:
		_music_dock.visible = not _launch_active and _ui_panel != null and _ui_panel.visible

func _set_hangar_launch_action(label_text: String, cb: Callable, active_style: bool = false) -> void:
	if _floating_launch_btn == null:
		return
	_floating_launch_btn.text = label_text
	_floating_launch_cb = cb
	_floating_launch_btn.disabled = false
	SwUiTheme.style_button(_floating_launch_btn, active_style, true)
	_apply_controller_focus_ring_btn(_floating_launch_btn, true)
	_primary_launch_btn = _floating_launch_btn
	_sync_launch_dock_visibility()

func _style_btn(b: Button) -> void:
	b.focus_mode = Control.FOCUS_ALL
	b.mouse_filter = Control.MOUSE_FILTER_PASS
	SwUiTheme.style_button(b, false, false)
	b.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)

func _configure_touch_scroll_tree(node: Node) -> void:
	if node == null:
		return
	if node is Control and not (node is LineEdit):
		(node as Control).mouse_filter = Control.MOUSE_FILTER_PASS
	for ch in node.get_children():
		_configure_touch_scroll_tree(ch)

func _get_mission_thumb_tex(mid: String, fallback_card: String = "") -> Texture2D:
	if _mission_thumb_cache.has(mid):
		return _mission_thumb_cache[mid] as Texture2D
	var tex: Texture2D = null
	var p: String = "res://assets/missions/" + mid + ".jpg"
	if ResourceLoader.exists(p):
		tex = ResourceLoader.load(p) as Texture2D
	elif not fallback_card.is_empty() and ResourceLoader.exists(fallback_card):
		tex = ResourceLoader.load(fallback_card) as Texture2D
	if tex != null:
		_mission_thumb_cache[mid] = tex
	return tex

func _launch_selected_mission(mid: String) -> void:
	var m: Dictionary = ShipCatalog.get_mission(mid)
	FlightAudio.play_sfx("ui_confirm", -9.0)
	SquadronState.explorer_mode = false
	SquadronState.selected_mission_id = str(m["id"])
	if not ShipCatalog.SHIPS.has(SquadronState.selected_ship_id):
		SquadronState.selected_ship_id = str(m.get("ship", "xwing"))
	_start_hangar_launch("res://scenes/flight_mission.tscn")

func _select_mission_preview(mid: String, play_sfx: bool = false) -> void:
	if play_sfx and mid != _selected_mission_id:
		FlightAudio.play_sfx("ui_switch", -11.0)
	_selected_mission_id = mid
	SquadronState.selected_mission_id = mid
	var m: Dictionary = ShipCatalog.get_mission(mid)
	var m_ship_id: String = str(m.get("ship", "xwing"))
	var m_ship_name: String = str(ShipCatalog.get_ship(m_ship_id).get("name", m_ship_id))
	if _mission_preview_tex != null and is_instance_valid(_mission_preview_tex):
		_mission_preview_tex.texture = _get_mission_thumb_tex(mid, str(m.get("card", "")))
	if _mission_preview_title != null and is_instance_valid(_mission_preview_title):
		_mission_preview_title.text = str(m.get("name", mid)).to_upper()
	if _mission_preview_meta != null and is_instance_valid(_mission_preview_meta):
		_mission_preview_meta.text = "%s  |  %s  |  %s" % [
			str(m.get("planet", "")).to_upper(),
			m_ship_name.to_upper(),
			str(m.get("duration_hint", "4-5 min")).to_upper(),
		]
	if _mission_preview_brief != null and is_instance_valid(_mission_preview_brief):
		_mission_preview_brief.text = str(m.get("brief", ""))
	for k in _mission_row_buttons.keys():
		var rb: Button = _mission_row_buttons[k] as Button
		if rb != null and is_instance_valid(rb):
			var is_sel: bool = (str(k) == mid)
			SwUiTheme.style_button(rb, is_sel, false)
			rb.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE if is_sel else SwUiTheme.TEXT_SOFT)

func _build_missions_tab(is_mob_t: bool) -> void:
	if _selected_mission_id.is_empty():
		_selected_mission_id = SquadronState.selected_mission_id
	var ms_list: Array = ShipCatalog.MISSIONS
	var found_m: bool = false
	for m_chk in ms_list:
		if str(m_chk["id"]) == _selected_mission_id:
			found_m = true
			break
	if not found_m and not ms_list.is_empty():
		_selected_mission_id = str(ms_list[0]["id"])

	var hdr := Label.new()
	hdr.text = "HOME ONE BRIEFING  |  16 FLIGHT MISSIONS"
	hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	hdr.add_theme_font_size_override("font_size", 12 if is_mob_t else 13)
	_tab_content.add_child(hdr)

	# Prominent Omega-amber-framed Mission Preview Card
	var preview_panel := PanelContainer.new()
	var pps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.90, 0, 0, 2)
	pps.bg_color = Color(0.044, 0.050, 0.062, 0.92)
	pps.border_color = SwUiTheme.AMBER_ACCENT
	pps.border_width_left = 2
	pps.border_width_right = 2
	pps.border_width_top = 2
	pps.border_width_bottom = 2
	pps.content_margin_left = 6
	pps.content_margin_right = 6
	pps.content_margin_top = 6
	pps.content_margin_bottom = 8
	preview_panel.add_theme_stylebox_override("panel", pps)
	_tab_content.add_child(preview_panel)

	var p_vb := VBoxContainer.new()
	p_vb.add_theme_constant_override("separation", 5)
	preview_panel.add_child(p_vb)

	_mission_preview_tex = TextureRect.new()
	_mission_preview_tex.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_mission_preview_tex.custom_minimum_size = Vector2(0, 148 if is_mob_t else 168)
	_mission_preview_tex.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_mission_preview_tex.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	p_vb.add_child(_mission_preview_tex)

	_mission_preview_title = Label.new()
	_mission_preview_title.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	_mission_preview_title.add_theme_font_size_override("font_size", 14 if is_mob_t else 15)
	_mission_preview_title.clip_text = true
	p_vb.add_child(_mission_preview_title)

	_mission_preview_meta = Label.new()
	_mission_preview_meta.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	_mission_preview_meta.add_theme_font_size_override("font_size", 10 if is_mob_t else 11)
	_mission_preview_meta.clip_text = true
	p_vb.add_child(_mission_preview_meta)

	_mission_preview_brief = Label.new()
	_mission_preview_brief.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_mission_preview_brief.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	_mission_preview_brief.add_theme_font_size_override("font_size", 11)
	p_vb.add_child(_mission_preview_brief)

	_set_hangar_launch_action("LAUNCH MISSION", func():
		_launch_selected_mission(_selected_mission_id)
	)
	_mission_launch_btn = _floating_launch_btn

	_add_view_mode_row(_tab_content, "missions")

	var thumb_frame_style := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.90, 0, 0, 2)
	thumb_frame_style.border_color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.65)
	thumb_frame_style.border_width_left = 1
	thumb_frame_style.border_width_right = 1
	thumb_frame_style.border_width_top = 1
	thumb_frame_style.border_width_bottom = 1
	thumb_frame_style.content_margin_left = 1
	thumb_frame_style.content_margin_right = 1
	thumb_frame_style.content_margin_top = 1
	thumb_frame_style.content_margin_bottom = 1

	var m_idx: int = 0
	for m in ShipCatalog.MISSIONS:
		m_idx += 1
		var mid: String = str(m["id"])
		var row := HBoxContainer.new()
		row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_theme_constant_override("separation", 6)
		_tab_content.add_child(row)

		var t_frame := PanelContainer.new()
		t_frame.add_theme_stylebox_override("panel", thumb_frame_style)
		row.add_child(t_frame)

		var t_btn := TextureButton.new()
		t_btn.custom_minimum_size = Vector2(72, 40)
		t_btn.ignore_texture_size = true
		t_btn.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_COVERED
		t_btn.focus_mode = Control.FOCUS_NONE
		var m_tex := _get_mission_thumb_tex(mid, str(m.get("card", "")))
		if m_tex != null:
			t_btn.texture_normal = m_tex
		t_btn.mouse_entered.connect(func():
			_select_mission_preview(mid, false)
		)
		t_btn.pressed.connect(func():
			if _selected_mission_id == mid:
				_launch_selected_mission(mid)
			else:
				_select_mission_preview(mid, true)
		)
		t_frame.add_child(t_btn)

		var b := Button.new()
		b.text = "%02d. %s (%s)" % [m_idx, str(m["name"]), str(m["planet"])]
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.custom_minimum_size = Vector2(0, 44 if is_mob_t else 42)
		b.add_theme_font_size_override("font_size", 11 if is_mob_t else 12)
		b.clip_text = true
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.focus_mode = Control.FOCUS_ALL
		b.mouse_entered.connect(func():
			_select_mission_preview(mid, false)
		)
		b.focus_entered.connect(func():
			_select_mission_preview(mid, false)
		)
		b.pressed.connect(func():
			if _selected_mission_id == mid:
				_launch_selected_mission(mid)
			else:
				_select_mission_preview(mid, true)
		)
		_style_btn(b)
		_mission_row_buttons[mid] = b
		row.add_child(b)

	_select_mission_preview(_selected_mission_id, false)

func _switch_tab(tab: String) -> void:
	if tab == "missions":
		tab = "assault"
	_active_tab = tab
	_set_briefing_room_mode(false, false)
	var is_mob_t: bool = SquadronState.is_mobile_platform()
	for tk in _tab_buttons.keys():
		var tbtn: Button = _tab_buttons[tk] as Button
		if tbtn != null:
			SwUiTheme.style_button(tbtn, str(tk) == tab, false)
	for ch in _tab_content.get_children():
		ch.queue_free()
	_mp_status_lbl = null
	_hangar_wings_btn = null
	_hangar_cockpit_btn = null
	_battle_prev_btn = null
	_battle_next_btn = null
	_battle_timeline_bar = null
	_battle_ctrl_hint_lbl = null
	_primary_launch_btn = null
	_mission_preview_tex = null
	_mission_preview_title = null
	_mission_preview_meta = null
	_mission_preview_brief = null
	_mission_launch_btn = null
	_mission_row_buttons.clear()

	match tab:
		"assault":
			_build_battle_selector_tab()
		"split":
			_build_splitscreen_tab()
		"missions":
			_build_missions_tab(is_mob_t)
		"explorer":
			var hdr := Label.new()
			hdr.text = "GALAXY EXPLORER (NEUTRAL UNTIL HIT)"
			hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
			hdr.add_theme_font_size_override("font_size", 14 if is_mob_t else 13)
			_tab_content.add_child(hdr)
			var era_row := HBoxContainer.new()
			era_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(era_row)
			for e in [["old_republic", "Old Rep"], ["clone_wars", "Clone Wars"], ["gcw", "GCW"], ["sequel", "Vong / Seq"]]:
				var eb := Button.new(); eb.text = str(e[1]); eb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				if is_mob_t:
					eb.custom_minimum_size = Vector2(0, 38)
					eb.add_theme_font_size_override("font_size", 12)
					eb.clip_text = true
				var eid: String = str(e[0])
				eb.name = "ExplorerEraBtn_" + eid
				eb.focus_mode = Control.FOCUS_ALL
				SwUiTheme.style_button(eb, SquadronState.selected_era == eid, false)
				eb.pressed.connect(func():
					_pending_focus_name = "ExplorerEraBtn_" + eid
					SquadronState.selected_era = eid
					_ensure_hangar_matches_selection()
					_refresh_hangar_layout()
					_switch_tab("explorer")
				)
				era_row.add_child(eb)
			var fac_row := HBoxContainer.new()
			fac_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(fac_row)
			for f in [["alliance", "Alliance / Republic"], ["empire", "Empire / CIS"]]:
				var fb := Button.new(); fb.text = str(f[1]); fb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				if is_mob_t:
					fb.custom_minimum_size = Vector2(0, 40)
					fb.add_theme_font_size_override("font_size", 13)
					fb.clip_text = true
				var fid: String = str(f[0])
				fb.name = "ExplorerFacBtn_" + fid
				fb.focus_mode = Control.FOCUS_ALL
				SwUiTheme.style_button(fb, SquadronState.selected_faction == fid, false)
				fb.pressed.connect(func():
					_pending_focus_name = "ExplorerFacBtn_" + fid
					SquadronState.selected_faction = fid
					_validate_p2_ship_for_theater()
					_set_showcase_ship_p2(SquadronState.p2_ship_id)
					_ensure_hangar_matches_selection()
					_refresh_hangar_layout()
					_switch_tab("explorer")
				)
				fac_row.add_child(fb)
			_set_hangar_launch_action("OPEN GALAXY MAP (%d)" % ShipCatalog.GALAXY_PLANETS.size(), func():
				_open_galaxy_map()
			)
			var sh_hdr := Label.new()
			sh_hdr.text = "HANGAR STARSHIP SWITCHER (%d SHIPS)" % ShipCatalog.SHIPS.size()
			sh_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
			sh_hdr.add_theme_font_size_override("font_size", 14 if is_mob_t else 13)
			_tab_content.add_child(sh_hdr)

			var flt_row := HBoxContainer.new()
			flt_row.add_theme_constant_override("separation", 4)
			_tab_content.add_child(flt_row)
			var era_tabs := [
				["all", "ALL (%d)" % ShipCatalog.SHIPS.size()],
				["clone_wars", "CW"],
				["gcw", "GCW"],
				["old_republic", "OLD"],
				["sequel", "SEQ"],
			]
			for et in era_tabs:
				var eid: String = str(et[0])
				var ebtn := Button.new()
				ebtn.name = "ExplorerFilterBtn_" + eid
				ebtn.text = str(et[1])
				ebtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				ebtn.custom_minimum_size = Vector2(0, 32 if is_mob_t else 26)
				ebtn.add_theme_font_size_override("font_size", 11 if is_mob_t else 10)
				if is_mob_t:
					ebtn.clip_text = true
				ebtn.focus_mode = Control.FOCUS_ALL
				SwUiTheme.style_button(ebtn, _hangar_era_filter == eid, false)
				ebtn.pressed.connect(func():
					FlightAudio.play_sfx("ui_click", -10.0)
					_pending_focus_name = "ExplorerFilterBtn_" + eid
					_hangar_era_filter = eid
					_switch_tab("explorer")
				)
				flt_row.add_child(ebtn)

			var ex_btn_row := HBoxContainer.new()
			ex_btn_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(ex_btn_row)
			_hangar_wings_btn = Button.new()
			_hangar_wings_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			_hangar_wings_btn.custom_minimum_size = Vector2(0, 36 if is_mob_t else 30)
			_hangar_wings_btn.add_theme_font_size_override("font_size", 12 if is_mob_t else 10)
			if is_mob_t:
				_hangar_wings_btn.clip_text = true
			SwUiTheme.style_button(_hangar_wings_btn, false, false)
			_hangar_wings_btn.pressed.connect(_toggle_hangar_wings)
			_sync_hangar_wings_btn()
			ex_btn_row.add_child(_hangar_wings_btn)
			_hangar_cockpit_btn = Button.new()
			_hangar_cockpit_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			_hangar_cockpit_btn.custom_minimum_size = Vector2(0, 36 if is_mob_t else 30)
			_hangar_cockpit_btn.add_theme_font_size_override("font_size", 12 if is_mob_t else 10)
			if is_mob_t:
				_hangar_cockpit_btn.clip_text = true
			_hangar_cockpit_btn.pressed.connect(func():
				FlightAudio.play_sfx("ui_switch", -10.0)
				_toggle_hangar_cockpit()
			)
			_sync_hangar_cockpit_btn()
			ex_btn_row.add_child(_hangar_cockpit_btn)
			_add_view_mode_row(_tab_content, "explorer")

			var ship_grid := GridContainer.new()
			ship_grid.columns = 2
			ship_grid.add_theme_constant_override("h_separation", 6)
			ship_grid.add_theme_constant_override("v_separation", 4)
			_tab_content.add_child(ship_grid)
			var ship_keys := ShipCatalog.get_ships_for_era(_hangar_era_filter)
			for sk in ship_keys:
				var sp := ShipCatalog.get_ship(sk)
				var sb := Button.new()
				sb.name = "ExplorerShipBtn_" + sk
				sb.text = str(sp["name"])
				sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				sb.custom_minimum_size = Vector2(0, 36 if is_mob_t else 28)
				sb.add_theme_font_size_override("font_size", 12 if is_mob_t else 10)
				sb.clip_text = true
				sb.alignment = HORIZONTAL_ALIGNMENT_LEFT
				sb.focus_mode = Control.FOCUS_ALL
				var key_copy: String = sk
				sb.pressed.connect(func():
					FlightAudio.play_sfx("ui_switch", -10.0)
					_pending_focus_name = "ExplorerShipBtn_" + key_copy
					_set_showcase_ship(key_copy)
					_switch_tab("explorer")
				)
				SwUiTheme.style_button(sb, sk == SquadronState.selected_ship_id, false)
				ship_grid.add_child(sb)
		"vr":
			var hdr := Label.new()
			hdr.text = "META QUEST / OPENXR 6DOF VR MODE"
			hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
			hdr.add_theme_font_size_override("font_size", 13)
			_tab_content.add_child(hdr)

			var st_lbl := Label.new()
			st_lbl.text = "Status: " + VRManager.last_status
			st_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			st_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
			st_lbl.add_theme_font_size_override("font_size", 12)
			_tab_content.add_child(st_lbl)

			_set_hangar_launch_action("EXIT VR" if VRManager.vr_active else "START OPENXR VR", func():
				FlightAudio.play_sfx("ui_confirm", -9.0)
				if VRManager.vr_active:
					VRManager.disable_vr()
				else:
					VRManager.enable_openxr()
				_switch_tab("vr")
			, VRManager.vr_active)

			var prev_btn := Button.new()
			prev_btn.text = ("DISABLE " if VRManager.vr_cockpit_preview else "ENABLE ") + "VR COCKPIT PREVIEW (DESKTOP 6DOF)"
			prev_btn.custom_minimum_size = Vector2(0, 38)
			prev_btn.pressed.connect(func():
				FlightAudio.play_sfx("ui_switch", -10.0)
				VRManager.set_cockpit_preview(not VRManager.vr_cockpit_preview)
				_switch_tab("vr")
			)
			_style_btn(prev_btn)
			_tab_content.add_child(prev_btn)

			var pr_hdr := Label.new()
			pr_hdr.text = "GPU PERFORMANCE PRESET"
			pr_hdr.add_theme_color_override("font_color", Color(0.95, 0.82, 0.44))
			pr_hdr.add_theme_font_size_override("font_size", 13)
			_tab_content.add_child(pr_hdr)

			var presets := [
				["gtx1650_ssw", "GTX 1650 SSW (45->90Hz Crisp)"],
				["gtx1650_90hz", "GTX 1650 Fast (72-90Hz Native)"],
				["ultra_pcvr", "Ultra PCVR (RTX High-End)"],
			]
			for pr in presets:
				var pid: String = pr[0]
				var pb := Button.new()
				pb.text = ("[ACTIVE] " if VRManager.vr_preset == pid else "") + str(pr[1])
				pb.custom_minimum_size = Vector2(0, 36)
				pb.alignment = HORIZONTAL_ALIGNMENT_LEFT
				pb.pressed.connect(func():
					FlightAudio.play_sfx("ui_click", -10.0)
					VRManager.set_preset(pid)
					_switch_tab("vr")
				)
				_style_btn(pb)
				_tab_content.add_child(pb)

			var rec_btn := Button.new()
			rec_btn.text = "RECENTER SEATED VIEW [F8]"
			rec_btn.custom_minimum_size = Vector2(0, 36)
			rec_btn.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.0)
				VRManager.recenter()
			)
			_style_btn(rec_btn)
			_tab_content.add_child(rec_btn)

			var hint := Label.new()
			hint.text = "Meta Quest + GTX 1650: Launch Virtual Desktop, Steam Link, or ALVR -> then click START OPENXR VR. F8 = Recenter, F9 = VR Toggle. Controls: Quest Sticks, Gamepad, HOTAS, or Mouse+WASD."
			hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			hint.add_theme_color_override("font_color", Color(0.80, 0.88, 0.96))
			hint.add_theme_font_size_override("font_size", 11)
			_tab_content.add_child(hint)
		"mp":
			var hdr := Label.new()
			hdr.text = "MULTIPLAYER 6v6 ROTATING-MAP ROOM"
			hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
			hdr.add_theme_font_size_override("font_size", 14 if is_mob_t else 13)
			_tab_content.add_child(hdr)
			_add_view_mode_row(_tab_content, "mp")

			var cs_row := HBoxContainer.new()
			cs_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(cs_row)
			var cs_lbl := Label.new()
			cs_lbl.text = "CALLSIGN:"
			cs_lbl.custom_minimum_size = Vector2(84 if is_mob_t else 78, 0)
			cs_lbl.add_theme_font_size_override("font_size", 12 if is_mob_t else 11)
			cs_row.add_child(cs_lbl)
			var cs_edit := LineEdit.new()
			cs_edit.text = SquadronState.mp_callsign
			cs_edit.max_length = 18
			cs_edit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			if is_mob_t:
				cs_edit.custom_minimum_size = Vector2(0, 36)
				cs_edit.add_theme_font_size_override("font_size", 13)
			cs_edit.text_changed.connect(func(nt: String):
				SquadronState.mp_callsign = nt.strip_edges().left(18)
				SquadronState.save_settings()
			)
			cs_row.add_child(cs_edit)

			var pl_hdr := Label.new()
			pl_hdr.text = "ROTATING MAP PLAYLIST"
			pl_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
			pl_hdr.add_theme_font_size_override("font_size", 13 if is_mob_t else 11)
			_tab_content.add_child(pl_hdr)

			var pl_row := HBoxContainer.new()
			pl_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(pl_row)
			for pe in [["all", "ALL %d" % ShipCatalog.THEATERS.size()], ["old_republic", "OLD"], ["clone_wars", "CW"], ["gcw", "GCW"], ["sequel", "SEQ"]]:
				var pe_id: String = pe[0]
				var pb := Button.new()
				pb.text = ("[X] " if SquadronState.mp_playlist_era == pe_id else "") + str(pe[1])
				pb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				pb.custom_minimum_size = Vector2(0, 36 if is_mob_t else 30)
				if is_mob_t:
					pb.add_theme_font_size_override("font_size", 12)
					pb.clip_text = true
				pb.pressed.connect(func():
					SquadronState.mp_playlist_era = pe_id
					SquadronState.mp_map_index = 0
					SquadronState.save_settings()
					_switch_tab("mp")
				)
				SwUiTheme.style_button(pb, SquadronState.mp_playlist_era == pe_id, false)
				pl_row.add_child(pb)

			var rt_row := HBoxContainer.new()
			rt_row.add_theme_constant_override("separation", 6)
			_tab_content.add_child(rt_row)
			for sec in [120, 240, 360, 600]:
				var rb_t := Button.new()
				rb_t.text = ("%d MIN" % (sec / 60)) if int(SquadronState.mp_round_seconds) != sec else ("[%d MIN]" % (sec / 60))
				rb_t.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				rb_t.custom_minimum_size = Vector2(0, 36 if is_mob_t else 28)
				if is_mob_t:
					rb_t.add_theme_font_size_override("font_size", 12)
					rb_t.clip_text = true
				var s_val: float = float(sec)
				rb_t.pressed.connect(func():
					SquadronState.mp_round_seconds = s_val
					SquadronState.save_settings()
					_switch_tab("mp")
				)
				SwUiTheme.style_button(rb_t, int(SquadronState.mp_round_seconds) == sec, false)
				rt_row.add_child(rb_t)

			var q_maps := ShipCatalog.get_playlist_maps(SquadronState.mp_playlist_era)
			var q_names: Array[String] = []
			for qi in range(mini(6, q_maps.size())):
				q_names.append(str(q_maps[qi]["name"]).split(":")[0])
			var q_lbl := Label.new()
			q_lbl.text = "QUEUE (%d maps): %s..." % [q_maps.size(), " -> ".join(q_names)]
			q_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			q_lbl.add_theme_font_size_override("font_size", 12 if is_mob_t else 10)
			q_lbl.add_theme_color_override("font_color", Color(0.80, 0.90, 0.98))
			_tab_content.add_child(q_lbl)

			_set_hangar_launch_action("START 6v6 BATTLE", func():
				FlightAudio.play_sfx("ui_confirm", -8.0)
				SquadronState.mp_rotating_mode = true
				SquadronState.mp_online_match = false
				SquadronState.explorer_mode = false
				SquadronState.mp_map_index = 0
				var plist := ShipCatalog.get_playlist_maps(SquadronState.mp_playlist_era)
				var first_t: Dictionary = plist[0]
				SquadronState.selected_map_id = str(first_t["id"])
				SquadronState.selected_era = str(first_t["era"])
				if not ShipCatalog.SHIPS.has(SquadronState.selected_ship_id):
					SquadronState.selected_ship_id = str(first_t["ship"])
				_start_hangar_launch("res://scenes/starfighter_battle.tscn")
			)

			var url_edit := LineEdit.new()
			url_edit.text = SquadronState.mp_server_url
			url_edit.placeholder_text = "https://open-squadrons-mp.workers.dev"
			if is_mob_t:
				url_edit.custom_minimum_size = Vector2(0, 36)
				url_edit.add_theme_font_size_override("font_size", 12)
			url_edit.text_changed.connect(func(nu: String):
				SquadronState.mp_server_url = nu.strip_edges()
				SquadronState.save_settings()
			)
			_tab_content.add_child(url_edit)

			_mp_status_lbl = Label.new()
			_mp_status_lbl.text = "Online Cloudflare 6v6 rooms: click Refresh or Join."
			_mp_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			_mp_status_lbl.add_theme_font_size_override("font_size", 12 if is_mob_t else 11)
			_tab_content.add_child(_mp_status_lbl)

			var ref := Button.new()
			ref.text = "REFRESH ONLINE SERVERS"
			ref.custom_minimum_size = Vector2(0, 40 if is_mob_t else 34)
			if is_mob_t:
				ref.add_theme_font_size_override("font_size", 12)
			ref.pressed.connect(func(): NetClient.fetch_servers())
			_tab_content.add_child(ref)

			if not NetClient.welcome_received.is_connected(_on_mp_welcome):
				NetClient.welcome_received.connect(_on_mp_welcome)
			if not NetClient.connect_error.is_connected(_on_mp_error):
				NetClient.connect_error.connect(_on_mp_error)

			for room in [["cw-main", "JOIN ONLINE: Clone Wars 6v6 (cw-main)"], ["gcw-main", "JOIN ONLINE: Galactic Civil War 6v6 (gcw-main)"]]:
				var rb := Button.new()
				rb.text = room[1]
				rb.custom_minimum_size = Vector2(0, 40 if is_mob_t else 34)
				if is_mob_t:
					rb.add_theme_font_size_override("font_size", 12)
					rb.clip_text = true
				var rid: String = room[0]
				rb.pressed.connect(func():
					SquadronState.mp_room_id = rid
					if _mp_status_lbl != null:
						_mp_status_lbl.text = "Connecting to %s..." % rid
					NetClient.connect_room(rid, SquadronState.selected_faction, SquadronState.selected_ship_id, SquadronState.mp_callsign)
				)
				_style_btn(rb)
				_tab_content.add_child(rb)
	_configure_touch_scroll_tree(_tab_content)
	_apply_controller_focus_rings_recursive(_tab_content)
	_apply_controller_focus_rings_recursive(_ui_panel)
	if _floating_launch_btn != null and is_instance_valid(_floating_launch_btn):
		var last_c := _find_last_focusable_control(_tab_content)
		if last_c != null and is_instance_valid(last_c):
			_floating_launch_btn.focus_neighbor_top = _floating_launch_btn.get_path_to(last_c)
	call_deferred("_ensure_gamepad_focus")

func _on_mp_welcome(info: Dictionary) -> void:
	SquadronState.mp_rotating_mode = true
	SquadronState.mp_online_match = true
	SquadronState.explorer_mode = false
	var mid: String = str(info.get("mapId", SquadronState.selected_map_id))
	var th := ShipCatalog.get_theater(mid)
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th["era"])
	SquadronState.selected_faction = str(info.get("faction", "alliance"))
	_start_hangar_launch("res://scenes/starfighter_battle.tscn")

func _on_mp_error(reason: String) -> void:
	if _mp_status_lbl != null:
		_mp_status_lbl.text = "Online error: %s  (Use START 6v6 ROTATING ROOM above for instant play!)" % reason

func _on_servers_updated(servers: Array, error_text: String) -> void:
	if _mp_status_lbl == null:
		return
	if not error_text.is_empty():
		_mp_status_lbl.text = error_text
		return
	var lines: Array[String] = []
	for s in servers:
		if s is Dictionary:
			var cnt := int(s.get("players", s.get("count", 0)))
			var mid := str(s.get("mapId", "?"))
			lines.append("%s: %d/12 pilots  [Map: %s]" % [str(s.get("id", "?")), cnt, mid])
	_mp_status_lbl.text = "\n".join(lines) if not lines.is_empty() else "No active rooms reported."

func _build_galaxy_overlay() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 30
	add_child(layer)

	_galaxy_overlay = Control.new()
	_galaxy_overlay.theme = SwUiTheme.build_theme()
	_galaxy_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_galaxy_overlay.visible = false
	layer.add_child(_galaxy_overlay)

	var bg := TextureRect.new()
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	if ResourceLoader.exists("res://assets/maps/galaxy.jpg"):
		bg.texture = ResourceLoader.load("res://assets/maps/galaxy.jpg") as Texture2D
	bg.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	bg.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_galaxy_overlay.add_child(bg)

	var is_mob_g: bool = SquadronState.is_mobile_platform()
	var hdr := PanelContainer.new()
	hdr.set_anchors_preset(Control.PRESET_TOP_WIDE)
	hdr.offset_bottom = 60 if is_mob_g else 64
	var hs := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.90, 0, 0, 0)
	hs.content_margin_left = 10
	hs.content_margin_right = 10
	hs.content_margin_top = 6
	hs.content_margin_bottom = 6
	hdr.add_theme_stylebox_override("panel", hs)
	_galaxy_overlay.add_child(hdr)

	var hh := HBoxContainer.new()
	hh.add_theme_constant_override("separation", 10 if is_mob_g else 18)
	hdr.add_child(hh)
	var title := Label.new()
	if is_mob_g:
		title.text = "OMEGA SQUADRONS  |  GALAXY MAP (%d)" % ShipCatalog.GALAXY_PLANETS.size()
	else:
		title.text = "  OMEGA SQUADRONS  |  GALAXY EXPLORER (%d)  |  D-PAD: SELECT  |  A: LAUNCH  |  B: CLOSE" % ShipCatalog.GALAXY_PLANETS.size()
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.clip_text = true
	title.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	title.add_theme_font_size_override("font_size", 14 if is_mob_g else 16)
	hh.add_child(title)
	var cls := Button.new()
	cls.name = "GalaxyCloseBtn"
	cls.text = "X  CLOSE"
	cls.custom_minimum_size = Vector2(148 if is_mob_g else 184, 44 if is_mob_g else 40)
	cls.add_theme_font_size_override("font_size", 13 if is_mob_g else 12)
	cls.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(cls, false, true)
	cls.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_galaxy_map()
	)
	hh.add_child(cls)

	# 18+ Interactive planet pins across the spiral-arm galaxy (borderless matte + crisp amber/white controller focus)
	_galaxy_pin_items.clear()
	var badge_style := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	badge_style.content_margin_left = 4
	badge_style.content_margin_right = 4
	badge_style.content_margin_top = 2
	badge_style.content_margin_bottom = 2
	var badge_focus_style := SwUiTheme.make_panel_style(SwUiTheme.AMBER_SOFT, 0.96, 4, 2, 2)
	badge_focus_style.border_color = SwUiTheme.AMBER_SOFT
	badge_focus_style.border_width_left = 3
	badge_focus_style.border_width_right = 3
	badge_focus_style.border_width_top = 3
	badge_focus_style.border_width_bottom = 3
	badge_focus_style.shadow_color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.55)
	badge_focus_style.shadow_size = 5
	badge_focus_style.content_margin_left = 4
	badge_focus_style.content_margin_right = 4
	badge_focus_style.content_margin_top = 2
	badge_focus_style.content_margin_bottom = 2

	for gp in ShipCatalog.GALAXY_PLANETS:
		var xy: Array = gp["xy"]
		var node := VBoxContainer.new()
		node.anchor_left = float(xy[0])
		node.anchor_right = float(xy[0])
		node.anchor_top = float(xy[1])
		node.anchor_bottom = float(xy[1])
		node.offset_left = -38.0
		node.offset_top = -32.0
		node.alignment = BoxContainer.ALIGNMENT_CENTER
		node.add_theme_constant_override("separation", 2)

		var frame := PanelContainer.new()
		frame.add_theme_stylebox_override("panel", badge_style)
		var pbtn := TextureButton.new()
		pbtn.name = "GalaxyPin_" + str(gp["id"])
		pbtn.custom_minimum_size = Vector2(56, 40)
		pbtn.ignore_texture_size = true
		pbtn.stretch_mode = TextureButton.STRETCH_KEEP_ASPECT_COVERED
		pbtn.focus_mode = Control.FOCUS_ALL
		if ResourceLoader.exists(str(gp["card"])):
			pbtn.texture_normal = ResourceLoader.load(str(gp["card"])) as Texture2D
		var pid: String = gp["id"]
		var kind: String = gp["kind"]
		pbtn.pressed.connect(func():
			FlightAudio.play_sfx("hyperspace", -8.0)
			FlightAudio.set_hangar_ambience(false)
			SquadronState.explorer_mode = true
			if kind == "mission":
				SquadronState.selected_mission_id = pid
				_start_hangar_launch("res://scenes/flight_mission.tscn")
			else:
				var th := ShipCatalog.get_theater(pid)
				SquadronState.selected_map_id = pid
				if not ShipCatalog.SHIPS.has(SquadronState.selected_ship_id):
					SquadronState.selected_ship_id = str(th["ship"])
				_start_hangar_launch("res://scenes/starfighter_battle.tscn")
		)
		frame.add_child(pbtn)
		node.add_child(frame)

		var lbl_box := PanelContainer.new()
		lbl_box.add_theme_stylebox_override("panel", badge_style)
		var lbl := Label.new()
		lbl.text = str(gp["label"])
		lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		lbl.add_theme_font_size_override("font_size", 11)
		lbl.add_theme_color_override("font_color", Color(0.95, 0.98, 1.0))
		lbl_box.add_child(lbl)
		node.add_child(lbl_box)
		pbtn.focus_entered.connect(func():
			frame.add_theme_stylebox_override("panel", badge_focus_style)
			lbl_box.add_theme_stylebox_override("panel", badge_focus_style)
			lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
		)
		pbtn.focus_exited.connect(func():
			frame.add_theme_stylebox_override("panel", badge_style)
			lbl_box.add_theme_stylebox_override("panel", badge_style)
			lbl.add_theme_color_override("font_color", Color(0.95, 0.98, 1.0))
		)
		_galaxy_overlay.add_child(node)
		_galaxy_pin_items.append({
			"btn": pbtn,
			"frame": frame,
			"lbl": lbl,
			"id": pid,
			"xy": Vector2(float(xy[0]), float(xy[1])),
		})
	_apply_controller_focus_rings_recursive(_galaxy_overlay)

func _open_galaxy_map() -> void:
	show_galaxy_map(true)

func _close_galaxy_map() -> void:
	show_galaxy_map(false)

func show_galaxy_map(vis: bool) -> void:
	_galaxy_overlay.visible = vis
	_ui_panel.visible = not vis
	_sync_launch_dock_visibility()
	call_deferred("_ensure_gamepad_focus")

func _make_update_info_row(parent: VBoxContainer, key_text: String) -> Label:
	var is_mob_r: bool = SquadronState.is_mobile_platform()
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8 if is_mob_r else 10)
	parent.add_child(row)
	var k_lbl := Label.new()
	k_lbl.text = key_text
	k_lbl.custom_minimum_size = Vector2(156 if is_mob_r else 196, 0)
	k_lbl.add_theme_font_size_override("font_size", 11 if is_mob_r else 12)
	k_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	row.add_child(k_lbl)
	var v_lbl := Label.new()
	v_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v_lbl.add_theme_font_size_override("font_size", 12 if is_mob_r else 13)
	v_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	row.add_child(v_lbl)
	return v_lbl

func _build_update_dialog() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 35
	add_child(layer)

	_update_overlay = Control.new()
	_update_overlay.name = "UpdateDialogOverlay"
	_update_overlay.theme = SwUiTheme.build_theme()
	_update_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_update_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	_update_overlay.visible = false
	layer.add_child(_update_overlay)

	var scrim := ColorRect.new()
	scrim.color = Color(0.010, 0.012, 0.016, 0.78)
	scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	scrim.mouse_filter = Control.MOUSE_FILTER_STOP
	_update_overlay.add_child(scrim)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_update_overlay.add_child(center)

	var is_mob_u: bool = SquadronState.is_mobile_platform()
	_update_panel = PanelContainer.new()
	_update_panel.name = "UpdateDialogPanel"
	_update_panel.custom_minimum_size = Vector2(540, 0) if is_mob_u else Vector2(616, 0)
	var ps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.94, 0, 0, 2)
	ps.content_margin_left = 16 if is_mob_u else 24
	ps.content_margin_right = 16 if is_mob_u else 24
	ps.content_margin_top = 12 if is_mob_u else 18
	ps.content_margin_bottom = 14 if is_mob_u else 20
	_update_panel.add_theme_stylebox_override("panel", ps)
	center.add_child(_update_panel)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8 if is_mob_u else 12)
	_update_panel.add_child(vb)

	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 8)
	vb.add_child(hdr_row)

	var hdr := _SwUpdateHeader.new()
	hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hdr.custom_minimum_size = Vector2(0, 56 if is_mob_u else 62)
	hdr_row.add_child(hdr)

	var top_close_btn := Button.new()
	top_close_btn.name = "UpdateTopCloseBtn"
	top_close_btn.text = "X"
	top_close_btn.custom_minimum_size = Vector2(50 if is_mob_u else 46, 50 if is_mob_u else 46)
	top_close_btn.add_theme_font_size_override("font_size", 18)
	top_close_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(top_close_btn, false, true)
	top_close_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_update_dialog()
	)
	hdr_row.add_child(top_close_btn)

	var body_parent: VBoxContainer = vb
	if is_mob_u:
		var u_scroll := ScrollContainer.new()
		u_scroll.custom_minimum_size = Vector2(0, 224)
		u_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		u_scroll.follow_focus = true
		u_scroll.scroll_deadzone = 12
		vb.add_child(u_scroll)
		var u_inner := VBoxContainer.new()
		u_inner.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		u_inner.add_theme_constant_override("separation", 8)
		u_inner.mouse_filter = Control.MOUSE_FILTER_PASS
		u_scroll.add_child(u_inner)
		body_parent = u_inner

	var info_card := PanelContainer.new()
	var ics := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.86, 0, 0, 2)
	ics.bg_color = Color(0.052, 0.060, 0.074, 0.88)
	ics.border_color = SwUiTheme.AMBER_ACCENT
	ics.border_width_left = 2
	ics.content_margin_left = 12 if is_mob_u else 14
	ics.content_margin_right = 12 if is_mob_u else 14
	ics.content_margin_top = 8 if is_mob_u else 10
	ics.content_margin_bottom = 8 if is_mob_u else 10
	info_card.add_theme_stylebox_override("panel", ics)
	body_parent.add_child(info_card)

	var info_vb := VBoxContainer.new()
	info_vb.add_theme_constant_override("separation", 5 if is_mob_u else 7)
	info_card.add_child(info_vb)

	_upd_installed_lbl = _make_update_info_row(info_vb, "INSTALLED VERSION:")
	_upd_installed_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	_upd_platform_lbl = _make_update_info_row(info_vb, "PLATFORM MODE:")
	_upd_latest_lbl = _make_update_info_row(info_vb, "LATEST RELEASE:")
	_upd_size_lbl = _make_update_info_row(info_vb, "PACKAGE SIZE:")

	var status_card := PanelContainer.new()
	var scs := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.86, 0, 0, 2)
	scs.bg_color = Color(0.045, 0.052, 0.064, 0.86)
	scs.content_margin_left = 12 if is_mob_u else 14
	scs.content_margin_right = 12 if is_mob_u else 14
	scs.content_margin_top = 8 if is_mob_u else 10
	scs.content_margin_bottom = 8 if is_mob_u else 10
	status_card.add_theme_stylebox_override("panel", scs)
	body_parent.add_child(status_card)

	var status_vb := VBoxContainer.new()
	status_vb.add_theme_constant_override("separation", 6 if is_mob_u else 8)
	status_card.add_child(status_vb)

	_upd_status_lbl = Label.new()
	_upd_status_lbl.text = "Ready to check for updates."
	_upd_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_upd_status_lbl.add_theme_font_size_override("font_size", 12 if is_mob_u else 13)
	_upd_status_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	status_vb.add_child(_upd_status_lbl)

	_upd_notes_lbl = Label.new()
	_upd_notes_lbl.text = ""
	_upd_notes_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_upd_notes_lbl.add_theme_font_size_override("font_size", 11)
	_upd_notes_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	_upd_notes_lbl.visible = false
	status_vb.add_child(_upd_notes_lbl)

	_upd_progress = ProgressBar.new()
	_upd_progress.min_value = 0.0
	_upd_progress.max_value = 100.0
	_upd_progress.value = 0.0
	_upd_progress.show_percentage = true
	_upd_progress.custom_minimum_size = Vector2(0, 22)
	_upd_progress.visible = false
	status_vb.add_child(_upd_progress)
	if is_mob_u:
		_configure_touch_scroll_tree(body_parent)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 8)
	vb.add_child(btn_row)

	_upd_check_btn = Button.new()
	_upd_check_btn.text = "CHECK"
	_upd_check_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_upd_check_btn.custom_minimum_size = Vector2(90 if is_mob_u else 110, 40 if is_mob_u else 38)
	_upd_check_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		_upd_check_btn.clip_text = true
	SwUiTheme.style_button(_upd_check_btn, false, false)
	_upd_check_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_update_dialog_preview = false
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null:
			upd.call("check_for_updates", true)
	)
	btn_row.add_child(_upd_check_btn)

	_upd_install_btn = Button.new()
	_upd_install_btn.text = "UPDATE NOW"
	_upd_install_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_upd_install_btn.custom_minimum_size = Vector2(130 if is_mob_u else 156, 40 if is_mob_u else 38)
	_upd_install_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		_upd_install_btn.clip_text = true
	_upd_install_btn.disabled = true
	SwUiTheme.style_button(_upd_install_btn, false, true)
	_upd_install_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null:
			upd.call("install_update")
	)
	btn_row.add_child(_upd_install_btn)

	var rel_btn := Button.new()
	rel_btn.text = "RELEASES"
	rel_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	rel_btn.custom_minimum_size = Vector2(96 if is_mob_u else 114, 40 if is_mob_u else 38)
	rel_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		rel_btn.clip_text = true
	SwUiTheme.style_button(rel_btn, false, false)
	rel_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null:
			upd.call("open_releases_page")
	)
	btn_row.add_child(rel_btn)

	var close_btn := Button.new()
	close_btn.text = "CLOSE"
	close_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	close_btn.custom_minimum_size = Vector2(104 if is_mob_u else 124, 40 if is_mob_u else 38)
	close_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		close_btn.clip_text = true
	SwUiTheme.style_button(close_btn, false, false)
	close_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_update_dialog()
	)
	btn_row.add_child(close_btn)

	_upd_aux_row = HBoxContainer.new()
	_upd_aux_row.add_theme_constant_override("separation", 8)
	_upd_aux_row.visible = false
	vb.add_child(_upd_aux_row)

	_upd_cancel_btn = Button.new()
	_upd_cancel_btn.text = "CANCEL"
	_upd_cancel_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_upd_cancel_btn.custom_minimum_size = Vector2(120 if is_mob_u else 140, 38 if is_mob_u else 34)
	_upd_cancel_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		_upd_cancel_btn.clip_text = true
	_upd_cancel_btn.visible = false
	SwUiTheme.style_button(_upd_cancel_btn, false, false)
	_upd_cancel_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null and upd.has_method("cancel_update"):
			upd.call("cancel_update")
	)
	_upd_aux_row.add_child(_upd_cancel_btn)

	_upd_reset_btn = Button.new()
	_upd_reset_btn.text = "FACTORY RESET"
	_upd_reset_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_upd_reset_btn.custom_minimum_size = Vector2(140 if is_mob_u else 160, 38 if is_mob_u else 34)
	_upd_reset_btn.add_theme_font_size_override("font_size", 12)
	if is_mob_u:
		_upd_reset_btn.clip_text = true
	_upd_reset_btn.visible = false
	SwUiTheme.style_button(_upd_reset_btn, false, false)
	_upd_reset_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -9.5)
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null and upd.has_method("reset_to_builtin_and_reload"):
			upd.call("reset_to_builtin_and_reload")
	)
	_upd_aux_row.add_child(_upd_reset_btn)
	_apply_controller_focus_rings_recursive(_update_panel)

func _open_update_dialog(auto_check: bool = true) -> void:
	if _update_overlay == null:
		return
	_update_overlay.visible = true
	_sync_launch_dock_visibility()
	var upd := get_node_or_null("/root/AppUpdater")
	if upd != null:
		_sync_update_ui(upd.get_info())
		if auto_check and not _update_dialog_preview and not _is_automated_run() and not bool(upd.get("checking")) and not bool(upd.get("downloading")):
			upd.call("check_for_updates", true)
	call_deferred("_ensure_gamepad_focus")

func _close_update_dialog() -> void:
	if _update_overlay != null:
		_update_overlay.visible = false
	_sync_launch_dock_visibility()
	call_deferred("_ensure_gamepad_focus")

func _add_credits_divider(parent: VBoxContainer) -> void:
	var sep := ColorRect.new()
	sep.color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.36)
	sep.custom_minimum_size = Vector2(0, 1)
	sep.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	parent.add_child(sep)

func _add_credits_line(parent: VBoxContainer, txt: String, col: Color, fsize: int) -> Label:
	var lbl := Label.new()
	lbl.text = txt
	lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	lbl.add_theme_color_override("font_color", col)
	lbl.add_theme_font_size_override("font_size", fsize)
	parent.add_child(lbl)
	return lbl

func _add_credits_gap(parent: VBoxContainer, px: float) -> void:
	var sp := Control.new()
	sp.custom_minimum_size = Vector2(0, px)
	parent.add_child(sp)

func _build_credits_dialog() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 36
	add_child(layer)

	_credits_overlay = Control.new()
	_credits_overlay.name = "CreditsOverlay"
	_credits_overlay.theme = SwUiTheme.build_theme()
	_credits_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_credits_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	_credits_overlay.visible = false
	layer.add_child(_credits_overlay)

	var scrim := ColorRect.new()
	scrim.color = Color(0.008, 0.010, 0.015, 0.84)
	scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	scrim.mouse_filter = Control.MOUSE_FILTER_STOP
	_credits_overlay.add_child(scrim)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_credits_overlay.add_child(center)

	var is_mob_c: bool = SquadronState.is_mobile_platform()
	_credits_panel = PanelContainer.new()
	_credits_panel.name = "CreditsPanel"
	_credits_panel.custom_minimum_size = Vector2(600, 360) if is_mob_c else Vector2(720, 560)
	var ps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.94, 0, 0, 2)
	ps.content_margin_left = 16 if is_mob_c else 24
	ps.content_margin_right = 16 if is_mob_c else 24
	ps.content_margin_top = 12 if is_mob_c else 18
	ps.content_margin_bottom = 12 if is_mob_c else 18
	_credits_panel.add_theme_stylebox_override("panel", ps)
	center.add_child(_credits_panel)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8 if is_mob_c else 12)
	_credits_panel.add_child(vb)

	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 8)
	vb.add_child(hdr_row)

	var hdr := _SwCreditsHeader.new()
	hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hdr.custom_minimum_size = Vector2(0, 52 if is_mob_c else 60)
	hdr_row.add_child(hdr)

	var top_close_btn := Button.new()
	top_close_btn.name = "CreditsTopCloseBtn"
	top_close_btn.text = "X"
	top_close_btn.custom_minimum_size = Vector2(48 if is_mob_c else 46, 48 if is_mob_c else 46)
	top_close_btn.add_theme_font_size_override("font_size", 18)
	top_close_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(top_close_btn, false, true)
	top_close_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_credits_dialog()
	)
	hdr_row.add_child(top_close_btn)

	var stage_card := PanelContainer.new()
	stage_card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	stage_card.custom_minimum_size = Vector2(0, 200 if is_mob_c else 390)
	var scs := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.90, 0, 0, 2)
	scs.bg_color = Color(0.022, 0.026, 0.036, 0.94)
	scs.border_color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.45)
	scs.border_width_left = 2
	scs.border_width_top = 1
	scs.border_width_bottom = 1
	scs.content_margin_left = 14 if is_mob_c else 24
	scs.content_margin_right = 14 if is_mob_c else 24
	scs.content_margin_top = 8
	scs.content_margin_bottom = 8
	stage_card.add_theme_stylebox_override("panel", scs)
	vb.add_child(stage_card)

	_credits_scroll = ScrollContainer.new()
	_credits_scroll.name = "CreditsScroll"
	_credits_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_credits_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_credits_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_credits_scroll.scroll_deadzone = 10
	_credits_scroll.gui_input.connect(func(ev: InputEvent):
		if ev is InputEventMouseButton or ev is InputEventScreenDrag or ev is InputEventPanGesture:
			_credits_user_hold = 2.0
			_credits_scroll_y = float(_credits_scroll.scroll_vertical)
	)
	stage_card.add_child(_credits_scroll)

	var roll := VBoxContainer.new()
	roll.name = "CreditsRoll"
	roll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	roll.add_theme_constant_override("separation", 6)
	roll.mouse_filter = Control.MOUSE_FILTER_PASS
	_credits_scroll.add_child(roll)

	_add_credits_gap(roll, 12.0)
	_add_credits_line(roll, "O M E G A   S Q U A D R O N S", SwUiTheme.AMBER_SOFT, 22 if is_mob_c else 26)
	_add_credits_line(roll, "A Star Wars Starfighter Assault Fan Experience  |  " + SquadronState.get_display_version(), SwUiTheme.AUREBESH_SAND, 11 if is_mob_c else 12)
	_add_credits_gap(roll, 14.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 10.0)

	_add_credits_line(roll, "CREATION & DIRECTION", SwUiTheme.AMBER_ACCENT, 13 if is_mob_c else 15)
	_add_credits_line(roll, "Prompting, Direction & Design", SwUiTheme.TEXT_MUTED, 11)
	_add_credits_line(roll, "Luuke42", SwUiTheme.HOLO_WHITE, 15 if is_mob_c else 17)
	_add_credits_gap(roll, 6.0)
	_add_credits_line(roll, "Programming & Engineering", SwUiTheme.TEXT_MUTED, 11)
	_add_credits_line(roll, "Gemini 4 Neon & Gemini 4 Carbon", SwUiTheme.HOLO_WHITE, 14 if is_mob_c else 16)
	_add_credits_gap(roll, 6.0)
	_add_credits_line(roll, "Architecture, Polish & Review", SwUiTheme.TEXT_MUTED, 11)
	_add_credits_line(roll, "Claude Opus", SwUiTheme.HOLO_WHITE, 14 if is_mob_c else 16)
	_add_credits_gap(roll, 6.0)
	_add_credits_line(roll, "Engine & Runtime", SwUiTheme.TEXT_MUTED, 11)
	_add_credits_line(roll, "Godot Engine 4.8 (Vulkan 1.4 Forward Mobile / Native OpenXR 6DOF VR)", SwUiTheme.TEXT_SOFT, 12)

	_add_credits_gap(roll, 14.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 10.0)

	_add_credits_line(roll, "STARSHIPS, COCKPITS & AUDIO", SwUiTheme.AMBER_ACCENT, 13 if is_mob_c else 15)
	_add_credits_line(roll, "Starfighter models, 3D VR cockpits, capital fleets & weapon/engine audio inspired by and adapted from the Star Wars: Fate of the Galaxy / OpenGalaxy FreeSpace Open community project.", SwUiTheme.TEXT_SOFT, 12)

	_add_credits_gap(roll, 14.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 10.0)

	_add_credits_line(roll, "3D ASSETS (CC BY 4.0 / SKETCHFAB)", SwUiTheme.AMBER_ACCENT, 13 if is_mob_c else 15)
	var asset_credits: Array[String] = [
		"\"Star Wars LAAT/i Gunship\" - smithson17",
		"\"Laat Coruscant Corps\" - Just Ryk (sketchfab.com/dryk4085)",
		"\"Delta-7 Aethersprite\" - DrEgguin",
		"\"Eta-2 Actis Interceptor\" - Rowen Halpern",
		"\"Vulture Droid\" & \"Munificent-Class Star Frigate\" - A308 Digital / lolqeeeeeeeeee",
		"\"Lucrehulk Battleship\" - Orbital Ring-Dock 3D Model",
		"\"Star Wars Separatist Core Ship\" - ThrillDaWill",
		"\"Venator Class Star Destroyer\" - ForkyForklift",
		"\"Star Wars: Buildings Coruscant\" & \"Executor-Class Star Destroyer\" - Daniel",
		"\"AT-ST\" - super7",
		"\"AT-TE Walker (Animated)\" - R3negadeAidan",
		"\"Gozanti Light Cruiser\" - Cpt.Kirk",
		"\"Sentinel Shuttle (Clone Wars Style)\" - IGB",
		"\"Star Wars AAT\" - ARKON-83",
		"\"Hailfire Droid\" - Pedro Valim",
		"\"Dwarf Spider Droid\" & \"Homing Spider Droid\" - Mind Mulch for The Masses",
	]
	for ac in asset_credits:
		_add_credits_line(roll, ac, SwUiTheme.TEXT_SOFT, 11 if is_mob_c else 12)

	_add_credits_gap(roll, 14.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 10.0)

	_add_credits_line(roll, "CLASSICAL MUSIC (PUBLIC DOMAIN / CC0)", SwUiTheme.AMBER_ACCENT, 13 if is_mob_c else 15)
	var music_credits: Array[String] = [
		"\"Bach / Marcello - Adagio, BWV 974\" - Constantin Stephan (2019)",
		"\"Vivaldi - The Four Seasons: Summer, RV 315 - III. Presto\" - The Modena Chamber Orchestra",
		"J.S. Bach - Toccata & Fugue in D Minor, BWV 565",
		"Ludwig van Beethoven - Symphony No. 7, II. Allegretto",
		"Sergei Rachmaninoff - Rhapsody on a Theme of Paganini, Op. 43",
		"Gustav Holst - The Planets (Mars, Mercury, Jupiter, Saturn, Neptune)",
		"Antonin Dvorak - Symphony No. 9 'From the New World' (III. Scherzo & IV. Allegro con fuoco)",
		"Modest Mussorgsky - Night on Bald Mountain",
		"Nikolai Rimsky-Korsakov - Scheherazade: IV. Festival at Baghdad",
		"Edvard Grieg - In the Hall of the Mountain King",
	]
	for mc in music_credits:
		_add_credits_line(roll, mc, SwUiTheme.TEXT_SOFT, 11 if is_mob_c else 12)

	_add_credits_gap(roll, 18.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 14.0)
	_add_credits_line(roll, "MAY THE FORCE BE WITH YOU", SwUiTheme.AMBER_SOFT, 16 if is_mob_c else 18)
	_add_credits_gap(roll, 42.0)

	_configure_touch_scroll_tree(roll)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 8)
	vb.add_child(btn_row)

	var back_btn := Button.new()
	back_btn.name = "CreditsBackBtn"
	back_btn.text = "BACK"
	back_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	back_btn.custom_minimum_size = Vector2(100, 38 if is_mob_c else 36)
	back_btn.add_theme_font_size_override("font_size", 12)
	back_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(back_btn, false, true)
	back_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_credits_dialog()
	)
	btn_row.add_child(back_btn)
	_credits_back_btn = back_btn

	_credits_toggle_btn = Button.new()
	_credits_toggle_btn.name = "CreditsToggleBtn"
	_credits_toggle_btn.text = "PAUSE"
	_credits_toggle_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_credits_toggle_btn.custom_minimum_size = Vector2(100, 38 if is_mob_c else 36)
	_credits_toggle_btn.add_theme_font_size_override("font_size", 12)
	_credits_toggle_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_credits_toggle_btn, false, false)
	_credits_toggle_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_toggle_credits_pause()
	)
	btn_row.add_child(_credits_toggle_btn)

	var restart_btn := Button.new()
	restart_btn.name = "CreditsRestartBtn"
	restart_btn.text = "RESTART"
	restart_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	restart_btn.custom_minimum_size = Vector2(100, 38 if is_mob_c else 36)
	restart_btn.add_theme_font_size_override("font_size", 12)
	restart_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(restart_btn, false, false)
	restart_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_reset_credits_roll()
	)
	btn_row.add_child(restart_btn)
	_apply_controller_focus_rings_recursive(_credits_panel)

func _reset_credits_roll() -> void:
	_credits_paused = false
	_credits_user_hold = 0.0
	_credits_scroll_y = 0.0
	if _credits_scroll != null and is_instance_valid(_credits_scroll):
		_credits_scroll.scroll_vertical = 0
	if _credits_toggle_btn != null and is_instance_valid(_credits_toggle_btn):
		_credits_toggle_btn.text = "PAUSE"
		SwUiTheme.style_button(_credits_toggle_btn, false, false)
		_apply_controller_focus_ring_btn(_credits_toggle_btn, false)

func _toggle_credits_pause() -> void:
	_credits_paused = not _credits_paused
	if _credits_toggle_btn != null and is_instance_valid(_credits_toggle_btn):
		_credits_toggle_btn.text = "RESUME" if _credits_paused else "PAUSE"
		SwUiTheme.style_button(_credits_toggle_btn, _credits_paused, false)
		_apply_controller_focus_ring_btn(_credits_toggle_btn, false)

func _open_credits_dialog() -> void:
	show_credits_dialog(true)

func _close_credits_dialog() -> void:
	show_credits_dialog(false)

func show_credits_dialog(vis: bool) -> void:
	if _credits_overlay == null:
		return
	_credits_overlay.visible = vis
	if vis:
		_reset_credits_roll()
	_sync_launch_dock_visibility()
	call_deferred("_ensure_gamepad_focus")

func set_update_dialog_preview(on: bool, sim_latest: String = "0.15.0") -> void:
	_update_dialog_preview = on
	if not on:
		_close_update_dialog()
		var upd := get_node_or_null("/root/AppUpdater")
		if upd != null:
			_sync_update_ui(upd.get_info())
		return
	var upd := get_node_or_null("/root/AppUpdater")
	var plat_mode := str(upd.call("get_platform_mode")) if upd != null else "windows_standalone"
	var plat_lbl := str(upd.call("get_platform_label")) if upd != null else "Windows PC (Standalone)"
	var sim_info := {
		"installed_version": SquadronState.app_version,
		"platform_mode": plat_mode,
		"platform_label": plat_lbl,
		"checking": false,
		"downloading": false,
		"update_available": true,
		"latest_version": sim_latest,
		"latest_tag": "gs-v" + sim_latest,
		"apk_size_mb": 146.8,
		"win_zip_size_mb": 182.4,
		"asset_size_mb": 1.4,
		"ota_mode": "in_app_ota",
		"ota_tier": "code_patch",
		"ota_tier_label": "In-App Quick Patch (Code/Scenes)",
		"ota_active": false,
		"ota_active_version": "",
		"ota_rolled_back_version": "",
		"ota_requires_new_binary": false,
		"status_text": "New update v%s (gs-v%s) available! Ready for in-app installation." % [sim_latest, sim_latest],
		"release_notes": "Release gs-v%s: In-App Direct OTA Patch + Android Mobile Vulkan & Windows x64." % sim_latest,
		"git_behind_count": 0,
	}
	_open_update_dialog(false)
	_sync_update_ui(sim_info)
	if _upd_progress != null:
		_upd_progress.visible = false
		_upd_progress.value = 0.0

func _sync_update_ui(info: Dictionary) -> void:
	var inst_ver := str(info.get("installed_version", SquadronState.app_version))
	var plat_lbl := str(info.get("platform_label", "Desktop"))
	var latest_ver := str(info.get("latest_version", ""))
	var latest_tag := str(info.get("latest_tag", ""))
	var avail: bool = bool(info.get("update_available", false))
	var is_chk: bool = bool(info.get("checking", false))
	var is_dl: bool = bool(info.get("downloading", false))
	var sz_mb: float = float(info.get("asset_size_mb", 0.0))
	var apk_mb: float = float(info.get("apk_size_mb", 0.0))
	var win_mb: float = float(info.get("win_zip_size_mb", 0.0))
	var st_txt := str(info.get("status_text", "Ready to check for updates."))
	var notes_txt := str(info.get("release_notes", "")).strip_edges()
	var git_behind: int = int(info.get("git_behind_count", 0))
	var ota_mode := str(info.get("ota_mode", ""))
	var ota_tier_lbl := str(info.get("ota_tier_label", ""))
	var ota_active: bool = bool(info.get("ota_active", false))
	var ota_rb_ver := str(info.get("ota_rolled_back_version", "")).strip_edges()

	if _update_btn != null and is_instance_valid(_update_btn):
		if avail:
			_update_btn.text = ("UPDATE v%s" % latest_ver) if not latest_ver.is_empty() else "UPDATE AVAILABLE"
			SwUiTheme.style_button(_update_btn, false, true)
			_apply_controller_focus_ring_btn(_update_btn, true)
			_update_btn.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND.lerp(SwUiTheme.HOLO_WHITE, 0.55))
		else:
			_update_btn.text = "UPDATE"
			SwUiTheme.style_button(_update_btn, false, false)
			_apply_controller_focus_ring_btn(_update_btn, false)

	if _upd_installed_lbl != null:
		_upd_installed_lbl.text = ("v%s  (OTA active)" % inst_ver) if ota_active else ("v%s" % inst_ver)
	if _upd_platform_lbl != null:
		_upd_platform_lbl.text = plat_lbl
	if _upd_latest_lbl != null:
		if not latest_ver.is_empty():
			_upd_latest_lbl.text = "v%s  (%s)" % [latest_ver, latest_tag] if not latest_tag.is_empty() else ("v%s" % latest_ver)
			_upd_latest_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT if avail else SwUiTheme.TEXT_SOFT)
		elif git_behind > 0:
			_upd_latest_lbl.text = "origin/godot-squadrons (+%d Commits)" % git_behind
			_upd_latest_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND.lerp(SwUiTheme.HOLO_WHITE, 0.35))
		else:
			_upd_latest_lbl.text = "Not checked yet" if not is_chk else "Checking..."
			_upd_latest_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_MUTED)
	if _upd_size_lbl != null:
		if ota_mode == "in_app_ota" and sz_mb > 0.01:
			var tier_txt := ota_tier_lbl if not ota_tier_lbl.is_empty() else "In-App OTA"
			_upd_size_lbl.text = "%.1f MB (%s)" % [sz_mb, tier_txt]
		elif apk_mb > 0.05 and win_mb > 0.05:
			_upd_size_lbl.text = "%.1f MB (Windows ZIP)  |  %.1f MB (Android APK)" % [win_mb, apk_mb]
		elif sz_mb > 0.05:
			_upd_size_lbl.text = "%.1f MB" % sz_mb
		else:
			_upd_size_lbl.text = "--"
	if _upd_status_lbl != null:
		_upd_status_lbl.text = st_txt
		_upd_status_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT if avail else SwUiTheme.TEXT_SOFT)
	if _upd_notes_lbl != null:
		var combined_notes := notes_txt
		if not ota_rb_ver.is_empty():
			var rb_notice := "Watchdog rollback from v%s completed." % ota_rb_ver
			combined_notes = rb_notice if combined_notes.is_empty() else (rb_notice + "  " + combined_notes)
		_upd_notes_lbl.text = combined_notes.left(240)
		_upd_notes_lbl.visible = not combined_notes.is_empty()
	if _upd_check_btn != null:
		_upd_check_btn.disabled = is_chk or is_dl
	if _upd_install_btn != null:
		_upd_install_btn.disabled = (not avail) or is_chk or is_dl
		SwUiTheme.style_button(_upd_install_btn, false, avail and not is_dl)
		_apply_controller_focus_ring_btn(_upd_install_btn, avail and not is_dl)
	if _upd_cancel_btn != null:
		_upd_cancel_btn.visible = is_dl
	if _upd_reset_btn != null:
		_upd_reset_btn.visible = ota_active and not is_dl
	if _upd_aux_row != null:
		_upd_aux_row.visible = (_upd_cancel_btn != null and _upd_cancel_btn.visible) or (_upd_reset_btn != null and _upd_reset_btn.visible)
	if _upd_progress != null and not is_dl:
		_upd_progress.visible = false

func _on_update_check_finished(info: Dictionary) -> void:
	if _update_dialog_preview:
		return
	_sync_update_ui(info)

func _on_update_progress(state: String, pct: float, message: String) -> void:
	if _update_dialog_preview:
		return
	var is_busy: bool = (state == "downloading" or state == "verifying" or state == "installing")
	if _upd_status_lbl != null:
		_upd_status_lbl.text = message
		if state == "error":
			_upd_status_lbl.add_theme_color_override("font_color", SwUiTheme.ALERT_RED.lerp(SwUiTheme.HOLO_WHITE, 0.35))
		elif is_busy:
			_upd_status_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND.lerp(SwUiTheme.HOLO_WHITE, 0.45))
		else:
			_upd_status_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	if _upd_progress != null:
		_upd_progress.visible = is_busy
		if is_busy:
			_upd_progress.value = clampf(pct, 0.0, 100.0)
	if _upd_check_btn != null:
		_upd_check_btn.disabled = (state == "checking" or is_busy)
	if _upd_install_btn != null:
		if state == "checking" or is_busy:
			_upd_install_btn.disabled = true
		else:
			var upd := get_node_or_null("/root/AppUpdater")
			_upd_install_btn.disabled = not (upd != null and bool(upd.get("update_available")))
	var ob := get_node_or_null("/root/OtaBoot")
	var ota_act: bool = (ob != null and bool(ob.get("ota_active")))
	if _upd_cancel_btn != null:
		_upd_cancel_btn.visible = (state == "downloading")
	if _upd_reset_btn != null:
		_upd_reset_btn.visible = ota_act and not is_busy
	if _upd_aux_row != null:
		_upd_aux_row.visible = (_upd_cancel_btn != null and _upd_cancel_btn.visible) or (_upd_reset_btn != null and _upd_reset_btn.visible)

func _build_battle_selector_tab() -> void:
	if _selected_battle_idx < 0 or _selected_battle_idx >= ShipCatalog.THEATERS.size():
		_selected_battle_idx = ShipCatalog.get_theater_index("death_star")
	var th: Dictionary = ShipCatalog.THEATERS[_selected_battle_idx]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th.get("era", "gcw"))
	var is_emp: bool = (SquadronState.selected_faction == "empire")
	var ally_pool: Array = th.get("ally_ships", [str(th["ship"])])
	var enemy_pool: Array = th.get("enemy_ships", [str(th.get("enemy_ship", "tie_fighter"))])
	var active_pool: Array = enemy_pool if is_emp else ally_pool
	var cur_ship: String = SquadronState.selected_ship_id
	if not ShipCatalog.SHIPS.has(cur_ship):
		cur_ship = str(active_pool[0])
		_set_showcase_ship(cur_ship)
	if SquadronState.splitscreen_enabled:
		if SquadronState.p2_ship_id.is_empty() or not ShipCatalog.SHIPS.has(SquadronState.p2_ship_id):
			_validate_p2_ship_for_theater()
		if _hangar_ship_id_p2 != SquadronState.p2_ship_id or _hangar_hero_p2 == null:
			_set_showcase_ship_p2(SquadronState.p2_ship_id)

	# 1. Title + Era Badge Row with < / > chronological steppers
	var is_mob_b: bool = SquadronState.is_mobile_platform()
	var nav_row := HBoxContainer.new()
	nav_row.add_theme_constant_override("separation", 8)
	_tab_content.add_child(nav_row)

	var prev_btn := Button.new()
	prev_btn.name = "BattlePrevButton"
	prev_btn.text = "<"
	prev_btn.custom_minimum_size = Vector2(44, 48) if is_mob_b else Vector2(36, 46)
	if is_mob_b:
		prev_btn.add_theme_font_size_override("font_size", 18)
	_style_btn(prev_btn)
	prev_btn.pressed.connect(func():
		_step_battle_map(-1, "BattlePrevButton")
	)
	nav_row.add_child(prev_btn)
	_battle_prev_btn = prev_btn

	var title_box := VBoxContainer.new()
	title_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title_box.alignment = BoxContainer.ALIGNMENT_CENTER
	title_box.add_theme_constant_override("separation", 1)
	var b_title := Label.new()
	b_title.text = str(th["name"]).to_upper()
	b_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	b_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	b_title.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	b_title.add_theme_font_size_override("font_size", 17 if is_mob_b else 15)
	title_box.add_child(b_title)
	var era_lbl := Label.new()
	era_lbl.text = str(th.get("era_label", "GALACTIC CIVIL WAR"))
	era_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	era_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	era_lbl.add_theme_font_size_override("font_size", 12 if is_mob_b else 10)
	title_box.add_child(era_lbl)
	nav_row.add_child(title_box)

	var next_btn := Button.new()
	next_btn.name = "BattleNextButton"
	next_btn.text = ">"
	next_btn.custom_minimum_size = Vector2(44, 48) if is_mob_b else Vector2(36, 46)
	if is_mob_b:
		next_btn.add_theme_font_size_override("font_size", 18)
	_style_btn(next_btn)
	next_btn.pressed.connect(func():
		_step_battle_map(1, "BattleNextButton")
	)
	nav_row.add_child(next_btn)
	_battle_next_btn = next_btn

	# 2. Planet Battle Card Preview Image (borderless matte)
	var card_frame := PanelContainer.new()
	var cfs := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.90, 0, 0, 2)
	cfs.content_margin_left = 2
	cfs.content_margin_right = 2
	cfs.content_margin_top = 2
	cfs.content_margin_bottom = 2
	card_frame.add_theme_stylebox_override("panel", cfs)
	var card_rect := TextureRect.new()
	card_rect.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	if is_mob_b:
		card_rect.custom_minimum_size = Vector2(0, 106)
	else:
		card_rect.custom_minimum_size = Vector2(448, 118 if SquadronState.splitscreen_enabled else 146)
	card_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	card_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	var card_path: String = str(th.get("card", ""))
	var card_tex: Texture2D = CinemaFX._load_tex(card_path)
	if card_tex != null:
		card_rect.texture = card_tex
	card_frame.add_child(card_rect)
	_tab_content.add_child(card_frame)

	# 3. Factions Row directly underneath Planet Image
	var fac_row := HBoxContainer.new()
	fac_row.add_theme_constant_override("separation", 8)
	_tab_content.add_child(fac_row)

	var ally_btn := Button.new()
	ally_btn.name = "BattleAllyFactionBtn"
	ally_btn.text = str(th.get("ally_faction_name", "ALLIANCE"))
	ally_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ally_btn.custom_minimum_size = Vector2(0, 42 if is_mob_b else 38)
	if is_mob_b:
		ally_btn.add_theme_font_size_override("font_size", 13)
		ally_btn.clip_text = true
	ally_btn.focus_mode = Control.FOCUS_ALL
	_style_faction_btn(ally_btn, not is_emp, SwUiTheme.AMBER_ACCENT)
	ally_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "BattleAllyFactionBtn"
		SquadronState.selected_faction = "alliance"
		_set_showcase_ship(str(ally_pool[0]))
		_validate_p2_ship_for_theater()
		_set_showcase_ship_p2(SquadronState.p2_ship_id)
		_switch_tab("assault")
	)
	fac_row.add_child(ally_btn)

	var emp_btn := Button.new()
	emp_btn.name = "BattleEmpireFactionBtn"
	emp_btn.text = str(th.get("enemy_faction_name", "EMPIRE"))
	emp_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	emp_btn.custom_minimum_size = Vector2(0, 42 if is_mob_b else 38)
	if is_mob_b:
		emp_btn.add_theme_font_size_override("font_size", 13)
		emp_btn.clip_text = true
	emp_btn.focus_mode = Control.FOCUS_ALL
	_style_faction_btn(emp_btn, is_emp, SwUiTheme.ALERT_RED)
	emp_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "BattleEmpireFactionBtn"
		SquadronState.selected_faction = "empire"
		_set_showcase_ship(str(enemy_pool[0]))
		_validate_p2_ship_for_theater()
		_set_showcase_ship_p2(SquadronState.p2_ship_id)
		_switch_tab("assault")
	)
	fac_row.add_child(emp_btn)

	# 4. Compact Ship Selector Pills (Solo single grid, or Dual P1 + P2 grids in Splitscreen!)
	var ship_hdr_row := HBoxContainer.new()
	ship_hdr_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(ship_hdr_row)
	var ship_hdr := Label.new()
	ship_hdr.text = "P1 STARFIGHTER" if SquadronState.splitscreen_enabled else ("STARFIGHTER" if is_mob_b else "STARFIGHTER LOADOUT")
	ship_hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ship_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_ACCENT if SquadronState.splitscreen_enabled else SwUiTheme.AMBER_SOFT)
	ship_hdr.add_theme_font_size_override("font_size", 11 if is_mob_b else 10)
	if is_mob_b:
		ship_hdr.clip_text = true
	ship_hdr_row.add_child(ship_hdr)
	_hangar_wings_btn = Button.new()
	_hangar_wings_btn.custom_minimum_size = Vector2(102 if is_mob_b else 124, 30 if is_mob_b else 22)
	_hangar_wings_btn.add_theme_font_size_override("font_size", 10 if is_mob_b else 9)
	if is_mob_b:
		_hangar_wings_btn.clip_text = true
	SwUiTheme.style_button(_hangar_wings_btn, false, false)
	_hangar_wings_btn.pressed.connect(_toggle_hangar_wings)
	_sync_hangar_wings_btn()
	ship_hdr_row.add_child(_hangar_wings_btn)
	_hangar_cockpit_btn = Button.new()
	_hangar_cockpit_btn.custom_minimum_size = Vector2(76 if is_mob_b else 96, 30 if is_mob_b else 22)
	_hangar_cockpit_btn.add_theme_font_size_override("font_size", 10 if is_mob_b else 9)
	if is_mob_b:
		_hangar_cockpit_btn.clip_text = true
	_hangar_cockpit_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_toggle_hangar_cockpit()
	)
	_sync_hangar_cockpit_btn()
	ship_hdr_row.add_child(_hangar_cockpit_btn)

	var ship_grid := GridContainer.new()
	if is_mob_b:
		ship_grid.columns = mini(2, maxi(1, active_pool.size()))
	else:
		ship_grid.columns = 3 if active_pool.size() > 3 else maxi(1, active_pool.size())
	ship_grid.add_theme_constant_override("h_separation", 6)
	ship_grid.add_theme_constant_override("v_separation", 4)
	_tab_content.add_child(ship_grid)
	for sk in active_pool:
		var sid: String = str(sk)
		var sb := Button.new()
		sb.name = "BattleShipBtn_" + sid
		sb.text = _short_ship_label(sid)
		sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sb.custom_minimum_size = Vector2(0, 36 if is_mob_b else (26 if SquadronState.splitscreen_enabled else 28))
		sb.clip_text = true
		sb.focus_mode = Control.FOCUS_ALL
		sb.add_theme_font_size_override("font_size", 12 if is_mob_b else 10)
		SwUiTheme.style_button(sb, sid == cur_ship, false)
		sb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "BattleShipBtn_" + sid
			_set_showcase_ship(sid)
			_switch_tab("assault")
		)
		ship_grid.add_child(sb)

	if SquadronState.splitscreen_enabled:
		var p2_pool: Array = _get_p2_ship_pool()
		var p2_hdr := Label.new()
		var p2_mode_tag: String = "VERSUS" if SquadronState.splitscreen_mode == "versus" else "CO-OP"
		p2_hdr.text = "P2 STARFIGHTER (%s)" % p2_mode_tag
		p2_hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		p2_hdr.add_theme_font_size_override("font_size", 12 if is_mob_b else 10)
		_tab_content.add_child(p2_hdr)

		var ship_grid_p2 := GridContainer.new()
		if is_mob_b:
			ship_grid_p2.columns = mini(2, maxi(1, p2_pool.size()))
		else:
			ship_grid_p2.columns = 3 if p2_pool.size() > 3 else maxi(1, p2_pool.size())
		ship_grid_p2.add_theme_constant_override("h_separation", 6)
		ship_grid_p2.add_theme_constant_override("v_separation", 4)
		_tab_content.add_child(ship_grid_p2)
		for sk2 in p2_pool:
			var sid2: String = str(sk2)
			var sb2 := Button.new()
			sb2.text = _short_ship_label(sid2)
			sb2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			sb2.custom_minimum_size = Vector2(0, 36 if is_mob_b else 26)
			sb2.clip_text = true
			sb2.add_theme_font_size_override("font_size", 12 if is_mob_b else 10)
			SwUiTheme.style_button(sb2, sid2 == SquadronState.p2_ship_id, false)
			sb2.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.0)
				SquadronState.p2_ship_id = sid2
				SquadronState.save_settings()
				_set_showcase_ship_p2(sid2)
				_switch_tab("assault")
			)
			ship_grid_p2.add_child(sb2)

	# 5. Year + Episode / Timeline Readout directly underneath (borderless matte + warm amber left bar)
	var yr_panel := PanelContainer.new()
	var ys := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	ys.bg_color = Color(0.052, 0.060, 0.072, 0.86)
	ys.border_color = SwUiTheme.AMBER_ACCENT
	ys.border_width_left = 2
	ys.content_margin_left = 10
	ys.content_margin_right = 10
	ys.content_margin_top = 6
	ys.content_margin_bottom = 6
	yr_panel.add_theme_stylebox_override("panel", ys)
	var yr_lbl := Label.new()
	yr_lbl.text = "%s  |  %s" % [str(th.get("year_label", "0 BBY")), str(th.get("timeline_label", ""))]
	yr_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	if is_mob_b:
		yr_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	yr_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	yr_lbl.add_theme_font_size_override("font_size", 13 if is_mob_b else 12)
	yr_panel.add_child(yr_lbl)
	_tab_content.add_child(yr_panel)

	# 6. Interactive Chronological Timeline Bar (32 BBY -> 35 ABY, fully focusable with D-Pad Left/Right)
	var tl_bar := _ChronoTimelineBar.new()
	tl_bar.name = "BattleTimelineBar"
	tl_bar.focus_mode = Control.FOCUS_ALL
	tl_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	tl_bar.custom_minimum_size = Vector2(0, 62) if is_mob_b else Vector2(448, 64)
	tl_bar.selected_idx = _selected_battle_idx
	tl_bar.theaters = ShipCatalog.THEATERS
	tl_bar.focus_entered.connect(func(): tl_bar.queue_redraw())
	tl_bar.focus_exited.connect(func(): tl_bar.queue_redraw())
	tl_bar.battle_picked.connect(func(idx: int):
		_pending_focus_name = "BattleTimelineBar"
		FlightAudio.play_sfx("ui_switch", -10.0)
		_select_battle_index(idx)
	)
	_tab_content.add_child(tl_bar)
	_battle_timeline_bar = tl_bar

	# 6b. Compact 2-Player Splitscreen status & quick-toggle row
	var sp_row := HBoxContainer.new()
	sp_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(sp_row)
	var sp_toggle := Button.new()
	var lay_tag: String = "HORIZ" if SquadronState.splitscreen_layout == "horizontal" else "VERT"
	var p1_s: String = SquadronState.get_input_device_label(SquadronState.p1_input_device, true)
	var p2_s: String = SquadronState.get_input_device_label(SquadronState.p2_input_device, true)
	sp_toggle.text = ("2P [%s] %s / %s" % [lay_tag, p1_s, p2_s]) if SquadronState.splitscreen_enabled else "MODE: 1P SOLO (CLICK FOR 2P)"
	sp_toggle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sp_toggle.custom_minimum_size = Vector2(0, 34 if is_mob_b else 30)
	sp_toggle.add_theme_font_size_override("font_size", 11 if is_mob_b else 10)
	sp_toggle.clip_text = true
	SwUiTheme.style_button(sp_toggle, SquadronState.splitscreen_enabled, false)
	sp_toggle.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.splitscreen_enabled = not SquadronState.splitscreen_enabled
		if SquadronState.splitscreen_enabled and VRManager.vr_active:
			VRManager.disable_vr()
		if SquadronState.splitscreen_enabled and VRManager.vr_cockpit_preview:
			VRManager.set_cockpit_preview(false)
		var p2_sid: String = _validate_p2_ship_for_theater()
		SquadronState.save_settings()
		_ensure_hangar_matches_selection()
		_set_showcase_ship_p2(p2_sid)
		_refresh_hangar_layout()
		_switch_tab("assault")
	)
	sp_row.add_child(sp_toggle)
	var sp_setup := Button.new()
	sp_setup.text = "SETUP"
	sp_setup.custom_minimum_size = Vector2(76 if is_mob_b else 68, 34 if is_mob_b else 30)
	sp_setup.add_theme_font_size_override("font_size", 11 if is_mob_b else 10)
	SwUiTheme.style_button(sp_setup, false, false)
	sp_setup.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_switch_tab("split")
	)
	sp_row.add_child(sp_setup)
	_add_view_mode_row(_tab_content, "assault")

	if (not is_mob_b) or SquadronState.has_real_gamepad():
		_battle_ctrl_hint_lbl = Label.new()
		_battle_ctrl_hint_lbl.name = "BattleControllerHintLabel"
		_battle_ctrl_hint_lbl.text = "LB/RB: TABS  |  LT/RT or D-PAD: MAPS  |  START: DEPLOY  |  Y: WINGS  |  BACK: COCKPIT"
		_battle_ctrl_hint_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_battle_ctrl_hint_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_battle_ctrl_hint_lbl.add_theme_font_size_override("font_size", 9)
		_battle_ctrl_hint_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		_tab_content.add_child(_battle_ctrl_hint_lbl)

	# 7. Primary Deploy Button (anchored bottom-right outside scroll sidebar)
	_set_hangar_launch_action("DEPLOY 2P SPLITSCREEN" if SquadronState.splitscreen_enabled else "DEPLOY TO BATTLE", func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		SquadronState.explorer_mode = false
		SquadronState.selected_map_id = str(th["id"])
		_start_hangar_launch("res://scenes/starfighter_battle.tscn")
	)

func _style_faction_btn(b: Button, active: bool, accent: Color) -> void:
	var bg_col: Color = Color(accent.r * 0.26, accent.g * 0.18, accent.b * 0.12, 0.92) if active else SwUiTheme.BG_MATTE
	var hover_bg: Color = Color(accent.r * 0.34, accent.g * 0.24, accent.b * 0.16, 0.94) if active else SwUiTheme.BG_MATTE_HOVER
	b.add_theme_stylebox_override("normal", SwUiTheme.make_button_style(bg_col, accent if active else Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 2 if active else 0))
	b.add_theme_stylebox_override("hover", SwUiTheme.make_button_style(hover_bg, accent, 0, 0, 2, 2))
	b.add_theme_stylebox_override("pressed", SwUiTheme.make_button_style(bg_col.lightened(0.08), SwUiTheme.AMBER_SOFT, 0, 0, 2, 2))
	b.add_theme_stylebox_override("focus", SwUiTheme.make_button_style(hover_bg, SwUiTheme.HOLO_WHITE if active else accent, 0, 0, 2, 2))
	b.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE if active else SwUiTheme.TEXT_SOFT)
	b.add_theme_color_override("font_hover_color", SwUiTheme.HOLO_WHITE)
	b.add_theme_color_override("font_pressed_color", SwUiTheme.HOLO_WHITE)
	b.add_theme_color_override("font_focus_color", SwUiTheme.HOLO_WHITE)

func _select_battle_index(idx: int) -> void:
	_selected_battle_idx = clampi(idx, 0, ShipCatalog.THEATERS.size() - 1)
	var th: Dictionary = ShipCatalog.THEATERS[_selected_battle_idx]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th.get("era", "gcw"))
	var pool: Array = th.get("enemy_ships", [str(th["ship"])]) if SquadronState.selected_faction == "empire" else th.get("ally_ships", [str(th["ship"])])
	_set_showcase_ship(str(pool[0]))
	var p2_sid: String = _validate_p2_ship_for_theater()
	_set_showcase_ship_p2(p2_sid)
	_switch_tab("assault")

func _process(raw_delta: float) -> void:
	var delta: float = minf(raw_delta, 0.05)
	if _boot_fade_waiting:
		_boot_fade_frames += 1
		var is_mob_bf: bool = OS.has_feature("android") or OS.has_feature("ios")
		var smooth_lim: float = 0.068 if is_mob_bf else 0.05
		# Pre-drain deferred hangar background props behind the boot veil so mobile never hitches on reveal
		var drain_budget: int = 2 if is_mob_bf else 1
		while drain_budget > 0 and not _deferred_hangar_queue.is_empty():
			drain_budget -= 1
			var bg_pre: Dictionary = _deferred_hangar_queue.pop_front()
			if int(bg_pre.get("gen", -1)) == _deferred_hangar_gen:
				_spawn_hangar_bg_item(bg_pre)
		if raw_delta < smooth_lim and _deferred_hangar_queue.is_empty():
			_boot_fade_smooth += 1
		else:
			_boot_fade_smooth = 0
		var min_f: int = 4 if is_mob_bf else 3
		var max_f: int = 14 if is_mob_bf else 10
		if (_boot_fade_frames >= min_f and _boot_fade_smooth >= 2) or _boot_fade_frames >= max_f:
			_boot_fade_waiting = false
			SquadronState.fade_out_scene_overlay(0.38 if is_mob_bf else 0.45)
		delta = 0.0
	_menu_t += delta
	_pad_stick_nav_cd = maxf(0.0, _pad_stick_nav_cd - delta)
	if _credits_overlay != null and _credits_overlay.visible and _credits_scroll != null:
		var pad_scroll_dir: float = 0.0
		for jid in Input.get_connected_joypads():
			var j_i: int = int(jid)
			if Input.is_joy_button_pressed(j_i, JOY_BUTTON_DPAD_UP):
				pad_scroll_dir -= 1.0
			if Input.is_joy_button_pressed(j_i, JOY_BUTTON_DPAD_DOWN):
				pad_scroll_dir += 1.0
			var ly: float = Input.get_joy_axis(j_i, JOY_AXIS_LEFT_Y)
			var ry: float = Input.get_joy_axis(j_i, JOY_AXIS_RIGHT_Y)
			if absf(ly) > 0.28:
				pad_scroll_dir += ly
			elif absf(ry) > 0.28:
				pad_scroll_dir += ry
		if absf(pad_scroll_dir) > 0.05:
			_credits_user_hold = 2.0
			var vb_cp: VScrollBar = _credits_scroll.get_v_scroll_bar()
			var max_cpy: float = maxf(0.0, vb_cp.max_value - vb_cp.page) if vb_cp != null else 9999.0
			_credits_scroll_y = clampf(float(_credits_scroll.scroll_vertical) + pad_scroll_dir * delta * 260.0, 0.0, max_cpy)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
	if not _deferred_hangar_queue.is_empty():
		_deferred_hangar_tick += 1
		if _deferred_hangar_tick >= 3:
			_deferred_hangar_tick = 0
			var bg_it: Dictionary = _deferred_hangar_queue.pop_front()
			if int(bg_it.get("gen", -1)) == _deferred_hangar_gen:
				_spawn_hangar_bg_item(bg_it)
	if _display_btn != null and is_instance_valid(_display_btn):
		var fs_now: bool = _is_fullscreen_enabled()
		if fs_now != _last_fs_state:
			_sync_display_btn()
	_sync_launch_dock_visibility()
	if _credits_overlay != null and _credits_overlay.visible and _credits_scroll != null and not _credits_paused:
		if _credits_user_hold > 0.0:
			_credits_user_hold = maxf(0.0, _credits_user_hold - delta)
			_credits_scroll_y = float(_credits_scroll.scroll_vertical)
		else:
			var vb_sc: VScrollBar = _credits_scroll.get_v_scroll_bar()
			if vb_sc != null and vb_sc.max_value > vb_sc.page + 4.0:
				var max_y: float = maxf(1.0, vb_sc.max_value - vb_sc.page)
				_credits_scroll_y += delta * 34.0
				if _credits_scroll_y > max_y + 28.0:
					_credits_scroll_y = 0.0
				_credits_scroll.scroll_vertical = int(clampf(_credits_scroll_y, 0.0, max_y))
	if _launch_active:
		if not _launch_preview_mode:
			_launch_t += delta
			_apply_launch_frame(_launch_t)
			if _launch_t >= HANGAR_LAUNCH_DURATION:
				_launch_active = false
				SquadronState.launch_via_hyperspace(_launch_target_scene)
				return
	elif _ship_pivot != null:
		_ship_pivot.rotation.y = deg_to_rad(_showcase_base_yaw_deg)
		_ship_pivot.position.y = _ship_base_y
		if _ship_pivot_p2 != null and _ship_pivot_p2.visible:
			_ship_pivot_p2.rotation.y = deg_to_rad(_showcase_base_yaw_deg_p2)
			_ship_pivot_p2.position.y = _ship_base_y_p2
	if _has_any_hangar_wings() and not _launch_active:
		var want_hf: float = 1.0 if _hangar_wings_folded else 0.0
		_hangar_fold_t = lerpf(_hangar_fold_t, want_hf, clampf(delta * 5.2, 0.0, 1.0))
		if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and ShipCatalog.has_landing_gear(_hangar_hero_node):
			ShipCatalog.set_landing_gear_state(_hangar_hero_node, _hangar_fold_t)
		if not _hangar_wing_pivots.is_empty():
			ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots, _hangar_fold_t)
			if SquadronState.selected_ship_id == "bwing" and _hangar_hero_node != null and is_instance_valid(_hangar_hero_node):
				_hangar_hero_node.position.y = _hangar_landed_y_p1 + (1.0 - _hangar_fold_t) * 4.4
		elif _hangar_vulture_anim != null:
			_hangar_vulture_anim.apply_pose(_hangar_fold_t, _menu_t, 0.0)
			if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node):
				_hangar_hero_node.position.y = lerpf(_hangar_vulture_flight_y, _hangar_vulture_walker_y, _hangar_fold_t)
		if SquadronState.splitscreen_enabled:
			if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and ShipCatalog.has_landing_gear(_hangar_hero_p2):
				ShipCatalog.set_landing_gear_state(_hangar_hero_p2, _hangar_fold_t)
			if not _hangar_wing_pivots_p2.is_empty():
				ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, _hangar_fold_t)
				if _hangar_ship_id_p2 == "bwing" and _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2):
					_hangar_hero_p2.position.y = _hangar_landed_y_p2 + (1.0 - _hangar_fold_t) * 4.4
			elif _hangar_vulture_anim_p2 != null:
				_hangar_vulture_anim_p2.apply_pose(_hangar_fold_t, _menu_t + 0.7, 0.0)
				if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2):
					_hangar_hero_p2.position.y = lerpf(_hangar_vulture_flight_y_p2, _hangar_vulture_walker_y_p2, _hangar_fold_t)
	if _hangar_astromech != null and is_instance_valid(_hangar_astromech):
		_hangar_astro_t -= delta
		if _hangar_astro_t <= 0.0:
			_hangar_astro_t = _hangar_astro_rng.randf_range(2.2, 4.8)
			_hangar_astro_target = deg_to_rad(_hangar_astro_rng.randf_range(-110.0, 110.0))
		var astro_diff: float = wrapf(_hangar_astro_target - _hangar_astromech.rotation.y, -PI, PI)
		var astro_step: float = clampf(absf(astro_diff) * 4.5, 0.35, 3.0) * delta
		if absf(astro_diff) <= astro_step:
			_hangar_astromech.rotation.y = _hangar_astro_target
		else:
			_hangar_astromech.rotation.y += signf(astro_diff) * astro_step
	if SquadronState.splitscreen_enabled and _hangar_astromech_p2 != null and is_instance_valid(_hangar_astromech_p2):
		_hangar_astro_t_p2 -= delta
		if _hangar_astro_t_p2 <= 0.0:
			_hangar_astro_t_p2 = _hangar_astro_rng.randf_range(2.2, 4.8)
			_hangar_astro_target_p2 = deg_to_rad(_hangar_astro_rng.randf_range(-110.0, 110.0))
		var astro_diff_p2: float = wrapf(_hangar_astro_target_p2 - _hangar_astromech_p2.rotation.y, -PI, PI)
		var astro_step_p2: float = clampf(absf(astro_diff_p2) * 4.5, 0.35, 3.0) * delta
		if absf(astro_diff_p2) <= astro_step_p2:
			_hangar_astromech_p2.rotation.y = _hangar_astro_target_p2
		else:
			_hangar_astromech_p2.rotation.y += signf(astro_diff_p2) * astro_step_p2
	for fb in _ambient_flybys:
		var fn: Node3D = fb["node"]
		if not is_instance_valid(fn):
			continue
		var ph: float = float(fb["phase"]) + _menu_t * float(fb["speed"])
		var rx: float = float(fb["rx"])
		var rz: float = float(fb["rz"])
		var cz: float = float(fb["cz"])
		var by: float = float(fb["y"])
		var pos := Vector3(cos(ph) * rx, by + sin(ph * 2.0) * 14.0, cz + sin(ph) * rz)
		var nxt := Vector3(cos(ph + 0.08) * rx, by + sin((ph + 0.08) * 2.0) * 14.0, cz + sin(ph + 0.08) * rz)
		fn.look_at_from_position(pos, nxt, Vector3.UP)
		fn.rotate_object_local(Vector3.BACK, -0.24)
	# Animate Home One Rebel Briefing Room holographic Death Star II & orbital shield rings
	if _briefing_holo_pivot != null and is_instance_valid(_briefing_holo_pivot):
		_briefing_holo_pivot.rotation.y += delta * 0.34
		_briefing_holo_pivot.position.y = 2.15 + sin(_menu_t * 1.45) * 0.045
	if _briefing_holo_ring != null and is_instance_valid(_briefing_holo_ring):
		_briefing_holo_ring.rotation.y -= delta * 0.24
	if _briefing_holo_light != null and is_instance_valid(_briefing_holo_light):
		_briefing_holo_light.light_energy = 6.2 + sin(_menu_t * 2.6) * 0.55
	# Smooth eased camera glide between Hangar showcase and Home One Rebel Briefing Room
	if _cam != null and not _hangar_cockpit_preview and not _launch_active and not VRManager.vr_active:
		if _cam_glide_active:
			_cam_glide_t = minf(1.0, _cam_glide_t + delta / maxf(0.05, _cam_glide_dur))
			var e: float = _cam_glide_t * _cam_glide_t * (3.0 - 2.0 * _cam_glide_t)
			_cam_cur_pos = _cam_glide_from_pos.lerp(_cam_target_pos, e)
			_cam_cur_look = _cam_glide_from_look.lerp(_cam_target_look, e)
			_cam_cur_fov = lerpf(_cam_glide_from_fov, _cam_target_fov, e)
			if _cam_glide_t >= 1.0:
				_cam_glide_active = false
				_cam_cur_pos = _cam_target_pos
				_cam_cur_look = _cam_target_look
				_cam_cur_fov = _cam_target_fov
				if not _in_briefing_room and _briefing_room_root != null and is_instance_valid(_briefing_room_root):
					_briefing_room_root.visible = false
			_cam.fov = _cam_cur_fov
			_cam.near = 0.1
			_cam.look_at_from_position(_cam_cur_pos, _cam_cur_look, Vector3.UP)
		elif _cam_cur_pos.distance_squared_to(_cam_target_pos) > 0.0001 or _cam_cur_look.distance_squared_to(_cam_target_look) > 0.0001 or absf(_cam_cur_fov - _cam_target_fov) > 0.01:
			var k: float = 1.0 - exp(-delta * 8.0)
			_cam_cur_pos = _cam_cur_pos.lerp(_cam_target_pos, k)
			_cam_cur_look = _cam_cur_look.lerp(_cam_target_look, k)
			_cam_cur_fov = lerpf(_cam_cur_fov, _cam_target_fov, k)
			_cam.fov = _cam_cur_fov
			_cam.near = 0.1
			_cam.look_at_from_position(_cam_cur_pos, _cam_cur_look, Vector3.UP)


class _SwMenuHeader extends Control:
	var version_text: String = "v0.16.0"

	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		var font := ThemeDB.fallback_font
		# Borderless Operation Skyhook matte backdrop (zero blue borders!)
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE, true)
		draw_rect(Rect2(0.0, 0.0, 2.5, h), SwUiTheme.AMBER_ACCENT, true)

		var div_y: float = h - 22.0
		if h <= 80.0:
			# Compact mobile header (h = 72): zero overlap between title, ruler band, and bottom strip
			SwUiTheme.draw_aurebesh(self, Vector2(10.0, 5.0), "OMEGA SQUADRONS", 6.0, SwUiTheme.AUREBESH_SAND, 1.2)
			var title_c: String = "O M E G A   S Q U A D R O N S"
			var title_fs_c: int = 14 if w < 355.0 else 17
			draw_string(font, Vector2(10.0, 31.0), title_c, HORIZONTAL_ALIGNMENT_LEFT, int(w - 20.0), title_fs_c, SwUiTheme.AMBER_SOFT)

			var band_c: float = (34.0 + div_y) * 0.5
			var ruler_x0_c: float = 12.0
			var ruler_x1_c: float = w - 42.0
			if ruler_x1_c > ruler_x0_c + 24.0:
				draw_line(Vector2(ruler_x0_c, band_c), Vector2(ruler_x1_c, band_c), Color(1.0, 1.0, 1.0, 0.16), 1.0)
				var ticks_c := 20
				for ti in range(ticks_c + 1):
					var tx_c := lerpf(ruler_x0_c, ruler_x1_c, float(ti) / float(ticks_c))
					var maj_c := (ti % 4 == 0)
					draw_line(Vector2(tx_c, band_c - (3.0 if maj_c else 1.5)), Vector2(tx_c, band_c + (3.0 if maj_c else 1.5)), Color(1.0, 1.0, 1.0, 0.42 if maj_c else 0.18), 1.0)
			SwUiTheme.draw_scanline_disc(self, Vector2(w - 22.0, band_c), 5.5, SwUiTheme.AMBER_ACCENT, Color(0.45, 0.24, 0.08, 0.85), 2.4, 0.28, 1.0)

			draw_line(Vector2(8.0, div_y), Vector2(w - 8.0, div_y), Color(1.0, 1.0, 1.0, 0.16), 1.0)
			SwUiTheme.draw_crimson_glyph(self, Vector2(20.0, h - 10.5), 5.5)
			draw_line(Vector2(34.0, h - 16.0), Vector2(34.0, h - 5.5), Color(1.0, 1.0, 1.0, 0.24), 1.0)
			draw_string(font, Vector2(44.0, h - 6.5), "SECTOR HANGAR  |  " + version_text, HORIZONTAL_ALIGNMENT_LEFT, int(w - 54.0), 11, SwUiTheme.TEXT_SOFT)
			return

		# Micro Aurebesh script above warm-amber wide-spaced OMEGA SQUADRONS title
		SwUiTheme.draw_aurebesh(self, Vector2(10.0, 6.0), "OMEGA SQUADRONS", 7.0, SwUiTheme.AUREBESH_SAND, 1.3)
		var title_str: String = "O M E G A   S Q U A D R O N S"
		draw_string(font, Vector2(10.0, 36.0), title_str, HORIZONTAL_ALIGNMENT_LEFT, int(w - 20.0), 18, SwUiTheme.AMBER_SOFT)

		# Mid-band Operation Skyhook compass tick ruler + amber scanline disc
		var band_y: float = minf(61.0, (37.0 + div_y) * 0.5)
		var avail_half: float = maxf(7.0, (div_y - band_y) - 3.0)
		var disc_r: float = minf(14.5, avail_half)
		var ruler_x0: float = 12.0
		var ruler_x1: float = w - 58.0
		if ruler_x1 > ruler_x0 + 24.0:
			draw_line(Vector2(ruler_x0, band_y), Vector2(ruler_x1, band_y), Color(1.0, 1.0, 1.0, 0.16), 1.0)
			var ticks := 24
			for ti in range(ticks + 1):
				var tx := lerpf(ruler_x0, ruler_x1, float(ti) / float(ticks))
				var maj := (ti % 4 == 0)
				draw_line(Vector2(tx, band_y - (4.5 if maj else 2.2)), Vector2(tx, band_y + (4.5 if maj else 2.2)), Color(1.0, 1.0, 1.0, 0.42 if maj else 0.18), 1.0)
		SwUiTheme.draw_scanline_disc(self, Vector2(w - 28.0, band_y), disc_r, SwUiTheme.AMBER_ACCENT, Color(0.45, 0.24, 0.08, 0.85), 3.5, 0.28, 1.0)

		# Bottom translucent white hairline divider with crimson glyph and sector/version readout
		draw_line(Vector2(8.0, div_y), Vector2(w - 8.0, div_y), Color(1.0, 1.0, 1.0, 0.16), 1.0)
		SwUiTheme.draw_crimson_glyph(self, Vector2(20.0, h - 10.5), 5.8)
		draw_line(Vector2(34.0, h - 16.0), Vector2(34.0, h - 5.5), Color(1.0, 1.0, 1.0, 0.24), 1.0)
		draw_string(font, Vector2(44.0, h - 6.5), "SECTOR HANGAR  |  " + version_text, HORIZONTAL_ALIGNMENT_LEFT, int(w - 54.0), 10, SwUiTheme.TEXT_SOFT)


class _ChronoTimelineBar extends Control:
	signal battle_picked(idx: int)
	var theaters: Array = []
	var selected_idx: int = 4

	func _node_x(i: int, w: float) -> float:
		var n: int = maxi(1, theaters.size() - 1)
		return lerpf(24.0, w - 24.0, float(i) / float(n))

	func _gui_input(event: InputEvent) -> void:
		if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
			grab_focus()
			var mx: float = event.position.x
			var best_i: int = selected_idx
			var best_d: float = 99999.0
			for i in range(theaters.size()):
				var d := absf(mx - _node_x(i, size.x))
				if d < best_d:
					best_d = d
					best_i = i
			battle_picked.emit(best_i)
			accept_event()
		elif theaters.size() > 0:
			if event.is_action_pressed("ui_left"):
				battle_picked.emit((selected_idx - 1 + theaters.size()) % theaters.size())
				accept_event()
			elif event.is_action_pressed("ui_right"):
				battle_picked.emit((selected_idx + 1) % theaters.size())
				accept_event()

	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		var font := ThemeDB.fallback_font
		var is_compact_tl: bool = (h < 63.5)
		var track_y: float = 36.0 if is_compact_tl else 38.0
		var focused: bool = has_focus()
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE_HOVER if focused else SwUiTheme.BG_MATTE, true)
		if focused:
			draw_rect(Rect2(1.0, 1.0, w - 2.0, h - 2.0), SwUiTheme.AMBER_SOFT, false, 2.0)
			draw_rect(Rect2(0.0, 0.0, 3.0, h), SwUiTheme.AMBER_ACCENT, true)

		# Micro sand Aurebesh label & dynamic era region bands (Old Rep / CW / GCW / Vong & Seq)
		SwUiTheme.draw_aurebesh(self, Vector2(8.0, 5.0), "ERA", 6.0, SwUiTheme.AUREBESH_SAND, 1.1)
		var eras := ["old_republic", "clone_wars", "gcw", "sequel"]
		var era_labels := {"old_republic": "OLD", "clone_wars": "CW (EP I-III)", "gcw": "GCW (EP IV-VI)", "sequel": "VONG / SEQ"}
		var era_cols := {
			"old_republic": Color(0.90, 0.58, 0.20, 0.20),
			"clone_wars": Color(1.0, 1.0, 1.0, 0.10),
			"gcw": Color(0.96, 0.76, 0.42, 0.16),
			"sequel": Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, 0.18),
		}
		var n_th := theaters.size()
		for er in eras:
			var i0 := -1
			var i1 := -1
			for ti in range(n_th):
				if str(theaters[ti].get("era", "gcw")) == er:
					if i0 == -1: i0 = ti
					i1 = ti
			if i0 == -1:
				continue
			var x0 := maxf(36.0, _node_x(i0, w) - 10.0) if i0 == 0 else (_node_x(i0 - 1, w) + _node_x(i0, w)) * 0.5
			var x1 := (w - 10.0) if i1 == n_th - 1 else (_node_x(i1, w) + _node_x(i1 + 1, w)) * 0.5
			draw_rect(Rect2(x0 + 1.0, 4.0, maxf(8.0, x1 - x0 - 2.0), 14.0), era_cols[er], true)
			draw_string(font, Vector2(x0 + 2.0, 14.0), str(era_labels[er]), HORIZONTAL_ALIGNMENT_CENTER, int(maxf(28.0, x1 - x0 - 4.0)), 8, SwUiTheme.HOLO_WHITE)
			if i1 < n_th - 1:
				draw_line(Vector2(x1, 20.0), Vector2(x1, 52.0), Color(1.0, 1.0, 1.0, 0.18), 1.0)

		# Clean translucent white timeline spine
		draw_line(Vector2(18.0, track_y), Vector2(w - 18.0, track_y), Color(1.0, 1.0, 1.0, 0.24), 1.4)

		# Chronological node markers (active node renders crisp warm-amber target marker)
		for i in range(n_th):
			var nx: float = _node_x(i, w)
			var is_sel: bool = (i == selected_idx)
			var e_k: String = str(theaters[i].get("era", "gcw"))
			var col: Color = SwUiTheme.AMBER_SOFT if e_k == "old_republic" else (SwUiTheme.HOLO_WHITE if e_k == "clone_wars" else (SwUiTheme.ALERT_RED if e_k == "sequel" else SwUiTheme.AUREBESH_SAND))
			if is_sel:
				draw_arc(Vector2(nx, track_y), 6.5, 0.0, TAU, 20, SwUiTheme.AMBER_ACCENT, 1.8, true)
				draw_circle(Vector2(nx, track_y), 3.4, SwUiTheme.AMBER_SOFT)
			else:
				draw_circle(Vector2(nx, track_y), 3.0, col)

		# Dynamic key year ticks across the full 3956 BBY -> 35 ABY span
		var tick_idxs: Array[int] = [0]
		if n_th > 6:
			tick_idxs.append(int(n_th * 0.24))
			tick_idxs.append(int(n_th * 0.48))
			tick_idxs.append(int(n_th * 0.72))
		if n_th > 1:
			tick_idxs.append(n_th - 1)
		var yr_lbl_y: float = (h - 3.0) if is_compact_tl else 64.0
		for idx_t in tick_idxs:
			if idx_t >= 0 and idx_t < n_th:
				var tx: float = _node_x(idx_t, w)
				var active_t: bool = (idx_t == selected_idx)
				draw_string(font, Vector2(tx - 26.0, yr_lbl_y), str(theaters[idx_t].get("year_label", "")), HORIZONTAL_ALIGNMENT_CENTER, 52, 9, SwUiTheme.AMBER_SOFT if active_t else SwUiTheme.TEXT_MUTED)

func _build_splitscreen_tab() -> void:
	var hdr := Label.new()
	hdr.text = "2-PLAYER LOCAL SPLITSCREEN"
	hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	hdr.add_theme_font_size_override("font_size", 13)
	_tab_content.add_child(hdr)

	var master_btn := Button.new()
	master_btn.name = "SplitMasterBtn"
	master_btn.text = "SPLITSCREEN: ENABLED" if SquadronState.splitscreen_enabled else "SPLITSCREEN: OFF (1P SOLO)"
	master_btn.custom_minimum_size = Vector2(0, 38)
	master_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(master_btn, SquadronState.splitscreen_enabled, true)
	master_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -9.5)
		_pending_focus_name = "SplitMasterBtn"
		SquadronState.splitscreen_enabled = not SquadronState.splitscreen_enabled
		if SquadronState.splitscreen_enabled:
			if VRManager.vr_active:
				VRManager.disable_vr()
			if VRManager.vr_cockpit_preview:
				VRManager.set_cockpit_preview(false)
		var p2_sid: String = _validate_p2_ship_for_theater()
		SquadronState.save_settings()
		_ensure_hangar_matches_selection()
		_set_showcase_ship_p2(p2_sid)
		_refresh_hangar_layout()
		_switch_tab("split")
	)
	_tab_content.add_child(master_btn)

	# Split Layout Selector + live matte preview
	var lay_hdr := Label.new()
	lay_hdr.text = "SPLIT LAYOUT / SCREEN DIVISION"
	lay_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	lay_hdr.add_theme_font_size_override("font_size", 11)
	_tab_content.add_child(lay_hdr)

	var lay_row := HBoxContainer.new()
	lay_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(lay_row)
	for ld in [["horizontal", "HORIZONTAL (TOP / BOTTOM)"], ["vertical", "VERTICAL (LEFT / RIGHT)"]]:
		var lid: String = str(ld[0])
		var lb := Button.new()
		lb.name = "SplitLayoutBtn_" + lid
		lb.text = str(ld[1])
		lb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		lb.custom_minimum_size = Vector2(0, 32)
		lb.add_theme_font_size_override("font_size", 10)
		lb.focus_mode = Control.FOCUS_ALL
		SwUiTheme.style_button(lb, SquadronState.splitscreen_layout == lid, false)
		lb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitLayoutBtn_" + lid
			SquadronState.splitscreen_layout = lid
			SquadronState.save_settings()
			_switch_tab("split")
		)
		lay_row.add_child(lb)

	var p1_lbl_short := SquadronState.get_input_device_label(SquadronState.p1_input_device, true)
	var p2_lbl_short := SquadronState.get_input_device_label(SquadronState.p2_input_device, true)
	var p1_ship_n := str(ShipCatalog.get_ship(SquadronState.selected_ship_id).get("name", "X-Wing"))
	var p2_ship_n := str(ShipCatalog.get_ship(SquadronState.p2_ship_id).get("name", "Y-Wing"))
	var prev_w := _SplitPreviewWidget.new()
	prev_w.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	prev_w.custom_minimum_size = Vector2(0, 86) if SquadronState.is_mobile_platform() else Vector2(448, 86)
	prev_w.is_vertical = (SquadronState.splitscreen_layout == "vertical")
	prev_w.p1_text = "P1  |  %s  |  %s" % [p1_lbl_short, p1_ship_n]
	prev_w.p2_text = "P2  |  %s  |  %s" % [p2_lbl_short, p2_ship_n]
	_tab_content.add_child(prev_w)

	# Team Mode
	var tm_hdr := Label.new()
	tm_hdr.text = "TEAM MODE & STARTING VIEW"
	tm_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	tm_hdr.add_theme_font_size_override("font_size", 11)
	_tab_content.add_child(tm_hdr)

	var tm_row := HBoxContainer.new()
	tm_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(tm_row)
	for td in [["coop", "CO-OP (ALLIED)"], ["versus", "VERSUS (P1 vs P2)"]]:
		var tid: String = str(td[0])
		var tb := Button.new()
		tb.name = "SplitTeamBtn_" + tid
		tb.text = str(td[1])
		tb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tb.custom_minimum_size = Vector2(0, 30)
		tb.add_theme_font_size_override("font_size", 10)
		tb.focus_mode = Control.FOCUS_ALL
		SwUiTheme.style_button(tb, SquadronState.splitscreen_mode == tid, false)
		tb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitTeamBtn_" + tid
			SquadronState.splitscreen_mode = tid
			var p2_sid: String = _validate_p2_ship_for_theater()
			SquadronState.save_settings()
			_set_showcase_ship_p2(p2_sid)
			_refresh_hangar_layout()
			_switch_tab("split")
		)
		tm_row.add_child(tb)

	var vm_row := HBoxContainer.new()
	vm_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(vm_row)
	var p1_vbtn := Button.new()
	p1_vbtn.name = "SplitP1ViewBtn"
	p1_vbtn.text = "P1: " + SquadronState.get_cam_mode_label(SquadronState.default_cam_mode)
	p1_vbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	p1_vbtn.custom_minimum_size = Vector2(0, 28)
	p1_vbtn.add_theme_font_size_override("font_size", 10)
	p1_vbtn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(p1_vbtn, SquadronState.default_cam_mode == 2, false)
	p1_vbtn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "SplitP1ViewBtn"
		SquadronState.cycle_default_cam_mode(0)
		_switch_tab("split")
	)
	vm_row.add_child(p1_vbtn)
	var p2_vbtn := Button.new()
	p2_vbtn.name = "SplitP2ViewBtn"
	p2_vbtn.text = "P2: " + SquadronState.get_cam_mode_label(SquadronState.p2_cam_mode)
	p2_vbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	p2_vbtn.custom_minimum_size = Vector2(0, 28)
	p2_vbtn.add_theme_font_size_override("font_size", 10)
	p2_vbtn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(p2_vbtn, SquadronState.p2_cam_mode == 2, false)
	p2_vbtn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "SplitP2ViewBtn"
		SquadronState.cycle_default_cam_mode(1)
		_switch_tab("split")
	)
	vm_row.add_child(p2_vbtn)

	# Controller Assignment + live joypad detection
	var pad_hdr_row := HBoxContainer.new()
	pad_hdr_row.add_theme_constant_override("separation", 6)
	_tab_content.add_child(pad_hdr_row)
	var ctrl_hdr := Label.new()
	ctrl_hdr.text = "CONTROLLER ASSIGNMENT"
	ctrl_hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	ctrl_hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	ctrl_hdr.add_theme_font_size_override("font_size", 11)
	pad_hdr_row.add_child(ctrl_hdr)
	var ref_btn := Button.new()
	ref_btn.text = "REFRESH"
	ref_btn.custom_minimum_size = Vector2(72, 24)
	ref_btn.add_theme_font_size_override("font_size", 9)
	SwUiTheme.style_button(ref_btn, false, false)
	ref_btn.pressed.connect(func(): _switch_tab("split"))
	pad_hdr_row.add_child(ref_btn)

	var conn_pads := Input.get_connected_joypads()
	var pad_names: Array[String] = []
	for jid in conn_pads:
		pad_names.append("Pad %d: %s" % [int(jid) + 1, Input.get_joy_name(int(jid)).left(22)])
	var conn_lbl := Label.new()
	conn_lbl.text = "DETECTED GAMEPADS: " + (", ".join(pad_names) if not pad_names.is_empty() else "none (KB+MOUSE / KB 2 ready)")
	conn_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	conn_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	conn_lbl.add_theme_font_size_override("font_size", 10)
	_tab_content.add_child(conn_lbl)

	var opts := SquadronState.get_input_device_options()
	for pidx in range(2):
		var pl_lbl := Label.new()
		var side_txt := ("TOP" if SquadronState.splitscreen_layout == "horizontal" else "LEFT") if pidx == 0 else ("BOTTOM" if SquadronState.splitscreen_layout == "horizontal" else "RIGHT")
		pl_lbl.text = "PLAYER %d (P%d - %s)" % [pidx + 1, pidx + 1, side_txt]
		pl_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_ACCENT if pidx == 0 else SwUiTheme.AMBER_SOFT)
		pl_lbl.add_theme_font_size_override("font_size", 10)
		_tab_content.add_child(pl_lbl)

		var g := GridContainer.new()
		g.columns = 3
		g.add_theme_constant_override("h_separation", 5)
		g.add_theme_constant_override("v_separation", 4)
		_tab_content.add_child(g)
		var cur_dev := SquadronState.p1_input_device if pidx == 0 else SquadronState.p2_input_device
		for od in opts:
			var oid: String = str(od["id"])
			var ob := Button.new()
			ob.name = "SplitDevBtn_%d_%s" % [pidx, oid]
			ob.text = str(od["short_label"])
			ob.tooltip_text = str(od["full_label"])
			ob.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			ob.custom_minimum_size = Vector2(0, 28)
			ob.add_theme_font_size_override("font_size", 10)
			ob.focus_mode = Control.FOCUS_ALL
			SwUiTheme.style_button(ob, cur_dev == oid, false)
			var pidx_c: int = pidx
			ob.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.0)
				_pending_focus_name = "SplitDevBtn_%d_%s" % [pidx_c, oid]
				SquadronState.set_player_input_device(pidx_c, oid)
				_switch_tab("split")
			)
			g.add_child(ob)

	var swap_btn := Button.new()
	swap_btn.name = "SplitSwapBtn"
	swap_btn.text = "SWAP CONTROLLERS (P1 <-> P2)"
	swap_btn.custom_minimum_size = Vector2(0, 30)
	swap_btn.add_theme_font_size_override("font_size", 10)
	swap_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(swap_btn, false, false)
	swap_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "SplitSwapBtn"
		SquadronState.swap_player_controllers()
		_switch_tab("split")
	)
	_tab_content.add_child(swap_btn)

	# Direct Player 1 & Player 2 Ship Selectors (live 3D dual-hangar sync!)
	var th_cur: Dictionary = ShipCatalog.get_theater(SquadronState.selected_map_id)
	var p1_is_emp: bool = (SquadronState.selected_faction == "empire")
	var p1_pool: Array = th_cur.get("enemy_ships" if p1_is_emp else "ally_ships", [str(th_cur.get("ship", "xwing"))])
	var p2_is_emp: bool = _is_p2_empire_faction()
	var p2_pool: Array = _get_p2_ship_pool()

	var s1_hdr := Label.new()
	s1_hdr.text = "PLAYER 1 STARFIGHTER (%s)" % ("EMPIRE / CIS" if p1_is_emp else "ALLIANCE / REPUBLIC")
	s1_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_ACCENT)
	s1_hdr.add_theme_font_size_override("font_size", 10)
	_tab_content.add_child(s1_hdr)

	var s1_grid := GridContainer.new()
	s1_grid.columns = 3 if p1_pool.size() > 3 else maxi(1, p1_pool.size())
	s1_grid.add_theme_constant_override("h_separation", 5)
	s1_grid.add_theme_constant_override("v_separation", 4)
	_tab_content.add_child(s1_grid)
	for sk1 in p1_pool:
		var sid1: String = str(sk1)
		var sb1 := Button.new()
		sb1.name = "SplitP1ShipBtn_" + sid1
		sb1.text = _short_ship_label(sid1)
		sb1.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sb1.custom_minimum_size = Vector2(0, 26)
		sb1.clip_text = true
		sb1.focus_mode = Control.FOCUS_ALL
		sb1.add_theme_font_size_override("font_size", 9)
		SwUiTheme.style_button(sb1, SquadronState.selected_ship_id == sid1, false)
		sb1.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitP1ShipBtn_" + sid1
			_set_showcase_ship(sid1)
			SquadronState.save_settings()
			_switch_tab("split")
		)
		s1_grid.add_child(sb1)

	var s2_hdr := Label.new()
	s2_hdr.text = "PLAYER 2 STARFIGHTER (%s)" % ("EMPIRE / CIS" if p2_is_emp else "ALLIANCE / REPUBLIC")
	s2_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	s2_hdr.add_theme_font_size_override("font_size", 10)
	_tab_content.add_child(s2_hdr)

	var s2_grid := GridContainer.new()
	s2_grid.columns = 3 if p2_pool.size() > 3 else maxi(1, p2_pool.size())
	s2_grid.add_theme_constant_override("h_separation", 5)
	s2_grid.add_theme_constant_override("v_separation", 4)
	_tab_content.add_child(s2_grid)
	for sk in p2_pool:
		var sid: String = str(sk)
		var sb := Button.new()
		sb.name = "SplitP2ShipBtn_" + sid
		sb.text = _short_ship_label(sid)
		sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sb.custom_minimum_size = Vector2(0, 26)
		sb.clip_text = true
		sb.focus_mode = Control.FOCUS_ALL
		sb.add_theme_font_size_override("font_size", 9)
		SwUiTheme.style_button(sb, SquadronState.p2_ship_id == sid, false)
		sb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitP2ShipBtn_" + sid
			SquadronState.p2_ship_id = sid
			SquadronState.save_settings()
			_set_showcase_ship_p2(sid)
			_switch_tab("split")
		)
		s2_grid.add_child(sb)

	_set_hangar_launch_action("START 2P SPLITSCREEN", func():
		FlightAudio.play_sfx("ui_confirm", -8.0)
		FlightAudio.set_hangar_ambience(false)
		SquadronState.splitscreen_enabled = true
		SquadronState.explorer_mode = false
		if VRManager.vr_active:
			VRManager.disable_vr()
		if VRManager.vr_cockpit_preview:
			VRManager.set_cockpit_preview(false)
		var p2_sid: String = _validate_p2_ship_for_theater()
		SquadronState.save_settings()
		_ensure_hangar_matches_selection()
		if _hangar_ship_id_p2 != p2_sid or _hangar_hero_p2 == null:
			_set_showcase_ship_p2(p2_sid)
		_refresh_hangar_layout()
		_start_hangar_launch("res://scenes/starfighter_battle.tscn")
	)


class _SplitPreviewWidget extends Control:
	var is_vertical: bool = false
	var p1_text: String = "P1"
	var p2_text: String = "P2"

	func _draw() -> void:
		var w := size.x
		var h := size.y
		var font := ThemeDB.fallback_font
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE, true)
		var gap := 4.0
		var r1: Rect2
		var r2: Rect2
		if is_vertical:
			var pw := (w - gap - 8.0) * 0.5
			r1 = Rect2(4.0, 4.0, pw, h - 8.0)
			r2 = Rect2(4.0 + pw + gap, 4.0, pw, h - 8.0)
		else:
			var ph := (h - gap - 8.0) * 0.5
			r1 = Rect2(4.0, 4.0, w - 8.0, ph)
			r2 = Rect2(4.0, 4.0 + ph + gap, w - 8.0, ph)
		draw_rect(r1, Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.14), true)
		draw_rect(Rect2(r1.position.x, r1.position.y, 2.5, r1.size.y), SwUiTheme.AMBER_ACCENT, true)
		draw_rect(r2, Color(1.0, 1.0, 1.0, 0.08), true)
		draw_rect(Rect2(r2.position.x, r2.position.y, 2.5, r2.size.y), SwUiTheme.AMBER_SOFT, true)
		draw_string(font, Vector2(r1.position.x + 8.0, r1.position.y + r1.size.y * 0.5 + 4.0), p1_text, HORIZONTAL_ALIGNMENT_CENTER, int(r1.size.x - 16.0), 10, SwUiTheme.HOLO_WHITE)
		draw_string(font, Vector2(r2.position.x + 8.0, r2.position.y + r2.size.y * 0.5 + 4.0), p2_text, HORIZONTAL_ALIGNMENT_CENTER, int(r2.size.x - 16.0), 10, SwUiTheme.AMBER_SOFT)


class _SwUpdateHeader extends Control:
	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		var font := ThemeDB.fallback_font
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE, true)
		draw_rect(Rect2(0.0, 0.0, 2.5, h), SwUiTheme.AMBER_ACCENT, true)
		SwUiTheme.draw_aurebesh(self, Vector2(12.0, 6.0), "HOLONET UPDATE", 6.5, SwUiTheme.AUREBESH_SAND, 1.2)
		draw_string(font, Vector2(12.0, 34.0), "SYSTEM UPDATE  |  OMEGA SQUADRONS", HORIZONTAL_ALIGNMENT_LEFT, int(w - 24.0), 16, SwUiTheme.AMBER_SOFT)
		var div_y: float = h - 18.0
		draw_line(Vector2(8.0, div_y), Vector2(w - 8.0, div_y), Color(1.0, 1.0, 1.0, 0.16), 1.0)
		SwUiTheme.draw_crimson_glyph(self, Vector2(20.0, h - 9.0), 5.2)
		draw_line(Vector2(34.0, h - 14.0), Vector2(34.0, h - 4.0), Color(1.0, 1.0, 1.0, 0.24), 1.0)
		draw_string(font, Vector2(44.0, h - 5.5), "AUTOMATED RELEASE DISTRIBUTION  |  GS-V* CHANNEL", HORIZONTAL_ALIGNMENT_LEFT, int(w - 54.0), 10, SwUiTheme.TEXT_SOFT)


class _SwCreditsHeader extends Control:
	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		var font := ThemeDB.fallback_font
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE, true)
		draw_rect(Rect2(0.0, 0.0, 2.5, h), SwUiTheme.AMBER_ACCENT, true)
		SwUiTheme.draw_aurebesh(self, Vector2(12.0, 6.0), "OMEGA SQUADRONS", 6.5, SwUiTheme.AUREBESH_SAND, 1.2)
		draw_string(font, Vector2(12.0, 34.0), "CREDITS  |  OMEGA SQUADRONS", HORIZONTAL_ALIGNMENT_LEFT, int(w - 24.0), 16, SwUiTheme.AMBER_SOFT)
		var div_y: float = h - 18.0
		draw_line(Vector2(8.0, div_y), Vector2(w - 8.0, div_y), Color(1.0, 1.0, 1.0, 0.16), 1.0)
		SwUiTheme.draw_crimson_glyph(self, Vector2(20.0, h - 9.0), 5.2)
		draw_line(Vector2(34.0, h - 14.0), Vector2(34.0, h - 4.0), Color(1.0, 1.0, 1.0, 0.24), 1.0)
		draw_string(font, Vector2(44.0, h - 5.5), "STAR WARS FAN PROJECT  |  CC BY 4.0 & PUBLIC DOMAIN CREDITS", HORIZONTAL_ALIGNMENT_LEFT, int(w - 54.0), 10, SwUiTheme.TEXT_SOFT)


class _SwMenuIconGlyph extends Control:
	var icon_kind: String = "music_note"
	var icon_radius: float = 8.5
	var icon_color: Color = SwUiTheme.AMBER_SOFT

	func _draw() -> void:
		_HudIcons.draw_hud_icon(self, icon_kind, size * 0.5, icon_radius, icon_color, 0)


class _SwMenuIconBtn extends Button:
	var icon_kind: String = "music_on"
	var icon_radius: float = 11.0

	func _draw() -> void:
		var col: Color = SwUiTheme.HOLO_WHITE
		if is_hovered() or has_focus():
			col = SwUiTheme.AMBER_SOFT
		if icon_kind == "music_off":
			col = SwUiTheme.AMBER_SOFT if (is_hovered() or has_focus()) else SwUiTheme.HOLO_WHITE
		_HudIcons.draw_hud_icon(self, icon_kind, size * 0.5, icon_radius, col, 0)
