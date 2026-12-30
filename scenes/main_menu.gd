extends Node3D

const _HudIcons := preload("res://scripts/ui/sw_hud_icons.gd")
const _BF2CompositorFX := preload("res://scripts/vfx/bf2_compositor_fx.gd")
const _BF2DecalKit := preload("res://scripts/vfx/bf2_decal_kit.gd")

# Omega Squadrons (v0.16.0) - Photorealistic 3D Orbital Hangar Menu, Chronological Battle Selector,
# 16 Flight Missions, 3D Ship Switcher, Native OpenXR 6DOF VR Mode & 18-Planet Galaxy Explorer Overlay.
# Strictly 7-bit ASCII.

var _world_env: WorldEnvironment
var _key_sun: DirectionalLight3D
var _fill: DirectionalLight3D
var _ship_pivot: Node3D
var _cam: Camera3D
var _galaxy_overlay: Control
var _ui_panel: Control
var _tab_content: VBoxContainer
var _tab_buttons: Dictionary = {}
var _tab_order: Array[String] = []
var _active_tab: String = "assault"
var _menu_screen: String = "home"
var _flow_mode: String = "battle"
var _hangar_user_yaw_deg: float = 0.0
var _hangar_disp_yaw_deg: float = 0.0
var _hangar_mouse_dragging: bool = false
var _hangar_drag_last_x: float = 0.0
var _hangar_show_all_ships: bool = false
var _screen_scrim: ColorRect = null
var _top_brand_dock: PanelContainer = null
var _top_back_btn: Button = null
var _home_screen: Control = null
var _level_screen: Control = null
var _mp_screen: Control = null
var _faction_screen: Control = null
var _hangar_screen: Control = null
var _options_screen: Control = null
var _playlist_screen: Control = null
var _playlist_era_filter: String = "all"
var _playlist_era_btns: Dictionary = {}
var _playlist_catalog_list: VBoxContainer = null
var _playlist_queue_list: VBoxContainer = null
var _playlist_queue_hdr: Label = null
var _playlist_launch_btn: Button = null
var _playlist_quick_btn: Button = null
var _home_tile_btns: Dictionary = {}
var _mp_server_cards: Dictionary = {}
var _mp_callsign_edit: LineEdit = null
var _mp_refresh_btn: Button = null
var _mp_header_lbl: Label = null
var _faction_back_btn: Button = null
var _level_mode_lbl: Label = null
var _level_card_btn: Button = null
var _level_card_tex: TextureRect = null
var _level_title_lbl: Label = null
var _level_era_lbl: Label = null
var _level_year_lbl: Label = null
var _level_counter_lbl: Label = null
var _level_continue_btn: Button = null
var _level_explorer_map_btn: Button = null
var _level_mp_bar: PanelContainer = null
var _level_mp_rooms_box: VBoxContainer = null
var _level_mp_rooms_open: bool = false
var _faction_header_lbl: Label = null
var _faction_ally_card: _FactionCardButton = null
var _faction_emp_card: _FactionCardButton = null
var _hangar_header_lbl: Label = null
var _hangar_ship_name_lbl: Label = null
var _hangar_ship_meta_lbl: Label = null
var _hangar_ship_idx_lbl: Label = null
var _hangar_ship_stats_lbl: Label = null
var _hangar_ship_prev_btn: Button = null
var _hangar_ship_next_btn: Button = null
var _hangar_all_ships_btn: Button = null
var _hangar_p2_row: HBoxContainer = null
var _hangar_p2_lbl: Label = null
var _hangar_split_btn: Button = null
var _options_gfx_col: VBoxContainer = null
var _options_split_col: VBoxContainer = null
var _options_tab: String = "gameplay" # "gameplay", "splitscreen", "graphics", "audio", "vr"
var _options_tab_btns: Dictionary = {}
var _options_tab_pages: Dictionary = {}
var _options_content_host: Control = null
var _credits_starfield: _StarfieldBackdrop = null
var _credits_speed_lbl: Label = null
var _credits_top_spacer: Control = null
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
var _credits_panel: Control = null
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
var _pc_gfx_btn: Button = null
var _bf2_comp_fx: CompositorEffect = null
var _hangar_cockpit_preview: bool = false
var _hangar_cockpit_node: Node3D = null
var _hangar_cockpit_btn: Button = null
const HANGAR_BASE_CAM_POS: Vector3 = Vector3(-4.0, 5.4, 27.9)
const HANGAR_BASE_CAM_LOOK: Vector3 = Vector3(1.8, 2.2, 1.7)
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
var _launch_start_fold_t: float = 1.0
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
	var open_next_battle_hangar: bool = bool(SquadronState.get("pending_next_battle_hangar"))
	var used_meta_next_hangar: bool = false
	if not open_next_battle_hangar and SquadronState.has_meta("pending_next_battle_hangar"):
		open_next_battle_hangar = bool(SquadronState.get_meta("pending_next_battle_hangar", false))
		used_meta_next_hangar = open_next_battle_hangar
	if open_next_battle_hangar:
		if used_meta_next_hangar:
			SquadronState.set_meta("pending_next_battle_hangar", false)
		else:
			SquadronState.set("pending_next_battle_hangar", false)
		_selected_battle_idx = ShipCatalog.get_theater_index(SquadronState.selected_map_id)
		if not ShipCatalog.THEATERS.is_empty():
			var next_th: Dictionary = ShipCatalog.THEATERS[clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)]
			SquadronState.selected_map_id = str(next_th.get("id", SquadronState.selected_map_id))
			SquadronState.selected_era = str(next_th.get("era", SquadronState.selected_era))
			if SquadronState.selected_faction != "empire":
				SquadronState.selected_faction = "alliance"
			var is_emp_next: bool = (SquadronState.selected_faction == "empire")
			var next_pool: Array = next_th.get("enemy_ships" if is_emp_next else "ally_ships", [])
			if next_pool.is_empty():
				next_pool = [str(next_th.get("enemy_ship" if is_emp_next else "ship", "xwing"))]
			var cur_ship_valid: bool = false
			for ps_next in next_pool:
				if str(ps_next) == SquadronState.selected_ship_id:
					cur_ship_valid = true
					break
			if not cur_ship_valid and not next_pool.is_empty():
				SquadronState.selected_ship_id = str(next_pool[0])
		_flow_mode = "playlist" if SquadronState.custom_playlist_active else ("explorer" if SquadronState.explorer_mode else "battle")
		_active_tab = "explorer" if _flow_mode == "explorer" else "assault"
		_hangar_show_all_ships = false
		SquadronState.mp_rotating_mode = false
		SquadronState.mp_online_match = false
	FlightAudio.stop_engine()
	if FlightAudio.has_signal("track_changed") and not FlightAudio.is_connected("track_changed", _on_music_track_changed):
		FlightAudio.connect("track_changed", _on_music_track_changed)
	FlightAudio.play_random_ost(true, 0.65)
	FlightAudio.set_hangar_ambience(true)
	_build_hangar_stage()
	_selected_battle_idx = ShipCatalog.get_theater_index(SquadronState.selected_map_id)
	_build_ui()
	_build_galaxy_overlay()
	_build_update_dialog()
	_build_credits_dialog()
	if open_next_battle_hangar:
		_hangar_user_yaw_deg = 0.0
		_refresh_level_screen_ui()
		_refresh_faction_screen_ui()
		_set_menu_screen("hangar")
		SquadronState.save_settings()
	_sync_now_playing_label()
	NetClient.servers_updated.connect(_on_servers_updated)
	if not NetClient.welcome_received.is_connected(_on_mp_welcome):
		NetClient.welcome_received.connect(_on_mp_welcome)
	if not NetClient.connect_error.is_connected(_on_mp_error):
		NetClient.connect_error.connect(_on_mp_error)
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
	if NetClient.welcome_received.is_connected(_on_mp_welcome):
		NetClient.welcome_received.disconnect(_on_mp_welcome)
	if NetClient.connect_error.is_connected(_on_mp_error):
		NetClient.connect_error.disconnect(_on_mp_error)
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

func _apply_menu_pc_graphics() -> void:
	if _world_env == null or _key_sun == null:
		return
	CinemaFX.apply_pc_graphics(_world_env, _key_sun, get_viewport())
	_bf2_comp_fx = _BF2CompositorFX.apply_to_world_env(_world_env, get_viewport(), SquadronState.pc_gfx_quality, VRManager.is_vr_or_preview(), SquadronState.is_mobile_mode())
	_sync_menu_bokeh_dof()
	if _pc_gfx_btn != null and is_instance_valid(_pc_gfx_btn):
		_pc_gfx_btn.text = "PC GRAPHICS: " + SquadronState.get_pc_gfx_label()

func _sync_menu_bokeh_dof() -> void:
	if _world_env == null or not is_instance_valid(_world_env):
		return
	var allow_dof: bool = (not SquadronState.is_mobile_mode()) and (not SquadronState.is_mobile_platform()) and (not VRManager.is_vr_or_preview()) and (not _hangar_cockpit_preview) and (not _launch_active) and (SquadronState.pc_gfx_quality == "ultra" or SquadronState.pc_gfx_quality == "high")
	if not allow_dof:
		if _world_env.camera_attributes != null:
			_world_env.camera_attributes = null
		return
	var attrs: CameraAttributesPractical = _world_env.camera_attributes as CameraAttributesPractical
	if attrs == null:
		attrs = CameraAttributesPractical.new()
		_world_env.camera_attributes = attrs
	attrs.dof_blur_near_enabled = false
	attrs.dof_blur_far_enabled = true
	if _in_briefing_room:
		attrs.dof_blur_far_distance = 13.5
		attrs.dof_blur_far_transition = 12.0
		attrs.dof_blur_amount = 0.058 if SquadronState.pc_gfx_quality == "ultra" else 0.042
	else:
		var hero_d: float = _hangar_ext_cam_pos.distance_to(_ship_base_pos) if _ship_base_pos != Vector3.ZERO else 25.0
		attrs.dof_blur_far_distance = maxf(24.0, hero_d + 16.0)
		attrs.dof_blur_far_transition = 26.0
		attrs.dof_blur_amount = 0.048 if SquadronState.pc_gfx_quality == "ultra" else 0.036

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
	_apply_menu_pc_graphics()
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())

func open_tab(tab_id: String) -> void:
	_switch_tab(tab_id)

func open_screen(screen_id: String) -> void:
	_set_menu_screen(screen_id)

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
		if SquadronState.selected_era == "clone_wars":
			return "cis"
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
		# Iconic co-op wingman defaults (e.g. Anakin <-> Obi-Wan on Coruscant!)
		if SquadronState.splitscreen_mode != "versus":
			if SquadronState.selected_ship_id == "eta2_anakin" and p2_pool.has("eta2_obiwan"):
				chosen = "eta2_obiwan"
			elif SquadronState.selected_ship_id == "eta2_obiwan" and p2_pool.has("eta2_anakin"):
				chosen = "eta2_anakin"
			elif p2_pool.size() > 1 and chosen == SquadronState.selected_ship_id:
				chosen = str(p2_pool[1])
		elif p2_pool.size() > 1 and chosen == SquadronState.selected_ship_id:
			chosen = str(p2_pool[1])
		if p2_pool.size() > 1 and not ShipCatalog.SHIPS.has(chosen):
			chosen = str(p2_pool[1])
		SquadronState.p2_ship_id = chosen
		if save_if_changed:
			SquadronState.save_settings()
	return SquadronState.p2_ship_id

func _short_ship_label(sid: String) -> String:
	var sp: Dictionary = ShipCatalog.get_ship(sid)
	return str(sp.get("name", sid)).replace("Mandalorian ", "").replace("T-65B ", "").replace("BTL-A4 ", "").replace("RZ-1 ", "").replace("A/SF-01 ", "").replace("UT-60D ", "").replace("Alpha-3 ", "").replace("TIE/ln ", "TIE ").replace("TIE/in ", "TIE ").replace("TIE/sa ", "TIE ").replace("TIE/d ", "TIE ").replace("TIE/ph ", "TIE ").replace("TIE/x1 ", "TIE ").replace("Black One T-70 ", "Black One ").replace("Resistance Orange T-70 ", "T-70 Orange ").replace("Resistance T-70 ", "T-70 ")

func _build_hangar_stage() -> void:
	_world_env = WorldEnvironment.new()
	add_child(_world_env)
	_key_sun = DirectionalLight3D.new()
	add_child(_key_sun)
	_fill = DirectionalLight3D.new()
	add_child(_fill)
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, "hangar")
	_apply_menu_pc_graphics()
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

	# Smooth fade-to-black overlay for cinematic hangar launch transition into hyperspace_jump.tscn
	var fl_layer := CanvasLayer.new()
	fl_layer.layer = 40
	add_child(fl_layer)
	_launch_flash_rect = ColorRect.new()
	_launch_flash_rect.color = Color(0.0, 0.0, 0.0, 0.0)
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
		_apply_menu_pc_graphics()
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
	elif kind == "cis":
		bay_glb = "res://assets/hangars/cis_separatist_hangar.glb"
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
	sh_m.set_shader_parameter("field_col", Color(0.22, 0.78, 1.0) if kind == "venator" else (Color(0.18, 0.86, 1.0) if kind == "cis" else (Color(0.56, 0.84, 1.0) if kind == "imperial" else Color(0.32, 0.72, 1.0))))
	shield.material_override = sh_m
	shield.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_hangar_stage_root.add_child(shield)

	# Soft indirect bounce lighting inside hangar bay (deck bounce + aperture space-field bounce; zero shadows)
	if not (is_mob_gfx and SquadronState.mobile_gfx_quality == "performance"):
		var deck_bounce := OmniLight3D.new()
		deck_bounce.name = "HangarDeckBounceFill"
		deck_bounce.position = Vector3(0.0, 1.5, 2.5)
		deck_bounce.omni_range = 40.0
		deck_bounce.omni_attenuation = 1.65
		deck_bounce.light_energy = 0.62
		deck_bounce.light_color = Color(0.76, 0.82, 0.92) if kind == "imperial" else (Color(0.92, 0.84, 0.74) if kind == "rebel" else Color(0.84, 0.88, 0.96))
		deck_bounce.shadow_enabled = false
		_hangar_stage_root.add_child(deck_bounce)

		var bay_bounce := OmniLight3D.new()
		bay_bounce.name = "HangarApertureBounceFill"
		bay_bounce.position = Vector3(0.0, 9.5, -24.0)
		bay_bounce.omni_range = 54.0
		bay_bounce.omni_attenuation = 1.50
		bay_bounce.light_energy = 0.54
		bay_bounce.light_color = Color(0.42, 0.78, 1.0) if kind != "rebel" else Color(0.56, 0.78, 0.98)
		bay_bounce.shadow_enabled = false
		_hangar_stage_root.add_child(bay_bounce)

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

	# Faction-authentic parked background starships & deck dressing (kept strictly clear of launch corridor, large hero pad & dual pads!)
	var parked: Array = []
	var props: Array = []
	if kind == "venator":
		parked = [
			["laat", Vector3(-20.5, 0.0, -20.0), 18.0, 17.5],
			["arc170", Vector3(20.5, 0.0, -18.5), -24.0, 16.5],
			["eta2_obiwan", Vector3(-21.2, 0.0, 5.2) if is_split_env else Vector3(-21.2, 0.0, 2.8), 26.0, 5.8],
			["vwing", Vector3(22.2, 0.0, 9.2) if is_split_env else Vector3(22.2, 0.0, 8.6), -28.0, 7.9],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(18.6, 0.0, 9.4), -40.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(20.2, 0.0, 7.8), -58.0],
				["res://assets/fotg/hangar/droid_wed.glb", 1.48, Vector3(-17.8, 0.0, 8.2), 28.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(21.2, 0.0, -6.0), 18.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(-21.2, 0.0, -7.5), -14.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(18.6, 0.0, -1.6), -40.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(20.0, 0.0, -0.2), -58.0],
				["res://assets/fotg/hangar/droid_wed.glb", 1.48, Vector3(-15.5, 0.0, -0.5), 28.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(21.2, 0.0, -7.0), 18.0],
				["res://assets/fotg/hangar/container_red.glb", 2.05, Vector3(-20.4, 0.0, -7.8), -14.0],
			]
	elif kind == "cis":
		parked = [
			["cis_shuttle", Vector3(-20.8, 0.0, -20.5), 22.0, 18.0],
			["tridroid", Vector3(20.6, 0.0, -17.5), -26.0, 5.8],
			["vulture", Vector3(-21.4, 0.0, 5.4) if is_split_env else Vector3(-21.4, 0.0, 3.2), 20.0, 6.9],
			["hyena", Vector3(22.0, 0.0, 9.4) if is_split_env else Vector3(22.0, 0.0, 8.8), -20.0, 11.2],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(18.6, 0.0, 9.2), -34.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.4, 0.0, -6.2), 10.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-21.0, 0.0, -7.2), -14.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(18.6, 0.0, -1.4), -34.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.2, 0.0, -6.8), 10.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-20.0, 0.0, -7.4), -14.0],
			]
	elif kind == "imperial":
		parked = [
			["lambda", Vector3(-21.0, 0.0, -21.0), 22.0, 20.0],
			["tie_interceptor", Vector3(20.5, 0.0, -16.5), -26.0, 9.6],
			["tie_fighter", Vector3(-21.6, 0.0, 5.8) if is_split_env else Vector3(-21.6, 0.0, 3.8), 18.0, 7.4],
			["tie_bomber", Vector3(22.4, 0.0, 9.6) if is_split_env else Vector3(22.4, 0.0, 9.2), -16.0, 9.8],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(18.8, 0.0, 9.2), -30.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.4, 0.0, -6.0), 0.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-21.0, 0.0, -7.0), 12.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(18.8, 0.0, -1.2), -30.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.4, 0.0, -6.8), 0.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(-19.8, 0.0, -7.2), 12.0],
			]
	else:
		parked = [
			["falcon", Vector3(20.5, 0.0, -25.5), -38.0, 21.5],
			["uwing", Vector3(-21.0, 0.0, -21.5), 24.0, 19.5],
			["ywing", Vector3(-23.5, 0.0, -4.5) if is_split_env else Vector3(-23.2, 0.0, -4.5), 16.0, 16.2],
			["awing", Vector3(24.0, 0.0, 11.5) if is_split_env else Vector3(23.5, 0.0, 11.2), -32.0, 7.6],
		]
		if is_split_env:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(18.6, 0.0, 9.6), -36.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(20.2, 0.0, 8.2), -54.0],
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(-17.8, 0.0, 8.8), 42.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.8, 0.0, -7.2), 22.0],
				["res://assets/fotg/hangar/yellow_ladder.glb", 2.35, Vector3(19.4, 0.0, -4.5), -24.0],
			]
		else:
			props = [
				["res://assets/fotg/hangar/droid_r2.glb", 1.09, Vector3(18.6, 0.0, -1.8), -36.0],
				["res://assets/fotg/hangar/droid_r5.glb", 1.05, Vector3(19.9, 0.0, -0.4), -54.0],
				["res://assets/fotg/hangar/droid_gonk.glb", 1.12, Vector3(-15.5, 0.0, 0.8), 42.0],
				["res://assets/fotg/hangar/container_green.glb", 2.05, Vector3(21.4, 0.0, -8.5), 22.0],
				["res://assets/fotg/hangar/yellow_ladder.glb", 2.35, Vector3(17.8, 0.0, -6.2), -24.0],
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
	hero_spot.light_color = Color(1.0, 0.94, 0.84) if kind == "rebel" else (Color(0.94, 0.96, 1.0) if kind == "venator" else (Color(0.76, 0.90, 1.0) if kind == "cis" else Color(0.86, 0.93, 1.0)))
	hero_spot.light_energy = 28.0 if is_split_env else 26.0
	hero_spot.spot_range = 56.0 if is_split_env else 48.0
	hero_spot.spot_angle = 58.0 if is_split_env else 44.0
	hero_spot.spot_attenuation = 0.85
	hero_spot.shadow_enabled = not is_mob_gfx
	hero_spot.shadow_reverse_cull_face = true
	hero_spot.shadow_bias = 0.08
	hero_spot.shadow_normal_bias = 2.2
	hero_spot.shadow_blur = 1.8
	hero_spot.position = Vector3(-6.0, 17.5, 9.0)
	hero_spot.look_at_from_position(hero_spot.position, Vector3(1.0 if is_split_env else 0.0, 1.4, -2.0), Vector3.UP)
	_hangar_stage_root.add_child(hero_spot)

	# Pillar 2 AAA Hangar Multi-Bounce GI: ReflectionProbe + colored upward floor-bounce fills (Desktop non-mobile)
	if not is_mob_gfx and not is_mob_os:
		var h_probe := ReflectionProbe.new()
		h_probe.name = "HangarReflectionProbe"
		h_probe.size = Vector3(68.0, 28.0, 72.0)
		h_probe.position = Vector3(0.0, 10.5, -4.0)
		h_probe.interior = false
		h_probe.update_mode = ReflectionProbe.UPDATE_ONCE
		h_probe.intensity = 1.05
		h_probe.ambient_mode = ReflectionProbe.AMBIENT_DISABLED
		h_probe.box_projection = true
		_hangar_stage_root.add_child(h_probe)

		var bay_floor_bounce := OmniLight3D.new()
		bay_floor_bounce.name = "HangarBayFloorBounce"
		bay_floor_bounce.light_color = Color(0.28, 0.72, 1.0) if kind == "venator" else (Color(0.18, 0.78, 1.0) if kind == "cis" else (Color(0.42, 0.76, 1.0) if kind == "rebel" else Color(0.56, 0.78, 1.0)))
		bay_floor_bounce.light_energy = 4.2
		bay_floor_bounce.omni_range = 34.0
		bay_floor_bounce.omni_attenuation = 1.15
		bay_floor_bounce.shadow_enabled = false
		bay_floor_bounce.position = Vector3(0.0, 0.65, -8.5)
		_hangar_stage_root.add_child(bay_floor_bounce)

		var deck_under_bounce := OmniLight3D.new()
		deck_under_bounce.name = "HangarDeckWarmBounce"
		deck_under_bounce.light_color = Color(1.0, 0.80, 0.56) if kind == "rebel" else (Color(0.86, 0.90, 0.98) if kind == "venator" else (Color(0.42, 0.76, 0.96) if kind == "cis" else Color(0.68, 0.78, 0.92)))
		deck_under_bounce.light_energy = 3.2
		deck_under_bounce.omni_range = 24.0
		deck_under_bounce.omni_attenuation = 1.25
		deck_under_bounce.shadow_enabled = false
		deck_under_bounce.position = Vector3(1.8, 0.55, 5.2)
		_hangar_stage_root.add_child(deck_under_bounce)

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

	if not (is_mob_gfx and SquadronState.mobile_gfx_quality == "performance"):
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
	elif kind == "cis":
		bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/env/providence_aaa.glb", "extent": 680.0, "rot_y": -114.0, "pos": Vector3(240.0, 88.0, -1480.0)})
		if not (is_mob_os and not is_auto):
			bg_items.append({"gen": _deferred_hangar_gen, "type": "capital", "glb": "res://assets/fotg/munificent.glb", "extent": 420.0, "rot_y": -124.0, "pos": Vector3(-280.0, 52.0, -1120.0)})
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
		var patrol_ids: Array = ["arc170", "vwing", "delta7"] if kind == "venator" else (["vulture", "tridroid", "nantex"] if kind == "cis" else (["tie_interceptor", "tie_fighter", "tie_interceptor"] if kind == "imperial" else ["xwing", "awing", "ywing"]))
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
	_BF2DecalKit.dress_landmark_decals("hangar_" + kind, _hangar_stage_root)
	if not is_mob_os and not is_mob_gfx:
		CinemaFX.attach_bf2_interior_lighting(_hangar_stage_root, Vector3(0.0, 9.5, -4.0), Vector3(64.0, 24.0, 72.0), {
			"ambient_col": Color(0.11, 0.14, 0.20) if kind == "imperial" else (Color(0.14, 0.12, 0.10) if kind == "rebel" else Color(0.10, 0.14, 0.19)),
			"ambient_energy": 0.48,
			"fog_density": 0.0038,
			"fog_albedo": Color(0.56, 0.68, 0.84) if kind != "rebel" else Color(0.76, 0.68, 0.56),
			"fog_edge_fade": 0.32,
		})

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
		ShipCatalog.set_landing_gear_state(cap, 0.0)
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
	_sync_menu_bokeh_dof()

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
		var def_sid: String = "arc170" if _hangar_kind == "venator" else ("vulture" if _hangar_kind == "cis" else ("tie_interceptor" if _hangar_kind == "imperial" else "xwing"))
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
	_set_menu_screen("hangar")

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
	_sync_menu_bokeh_dof()
	_launch_t = 0.0
	_launch_target_scene = target_scene
	_launch_start_yaw = _ship_pivot.rotation.y
	_launch_start_fold_t = _hangar_fold_t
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

static func _smootherstep(u: float) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return c * c * c * (c * (c * 6.0 - 15.0) + 10.0)

func _is_hangar_landing_only_wing_ship(ship_id: String) -> bool:
	if ShipCatalog.is_landing_only_wing_ship(ship_id):
		return true
	return ship_id in ["vwing", "v19", "lambda", "sentinel_shuttle", "nu_shuttle"]

func _apply_launch_frame(t: float) -> void:
	# Film-directed 3.15s launch sequence with C2-continuous quintic motion-control curves (zero jitter):
	# 0.00..1.15s: silky repulsor lift-off, pivot aligns smoothly to -Z bay aperture
	# 0.72..2.85s: full afterburner accelerate straight through forcefield out into space
	# 2.48..3.15s: smooth fade to pure black -> jump to hyperspace_jump.tscn
	var is_dual: bool = SquadronState.splitscreen_enabled and (_ship_pivot_p2 != null) and _ship_pivot_p2.visible
	var lift_u: float = clampf(t / 1.15, 0.0, 1.0)
	var lift_e: float = _smootherstep(lift_u)
	var cx_u: float = clampf(t / 1.10, 0.0, 1.0)
	var cx_e: float = _smootherstep(cx_u)
	var yaw_u: float = clampf(t / 1.15, 0.0, 1.0)
	var yaw_e: float = _smootherstep(yaw_u)
	var acc_u: float = clampf((t - 0.72) / 2.13, 0.0, 1.0)
	var acc_e: float = _smootherstep(acc_u)
	var thrust_dist: float = pow(acc_e, 1.85) * 95.5
	var pitch_e: float = _smootherstep((t - 0.65) / 1.45)
	var rot_u: float = clampf((t - 0.50) / 1.30, 0.0, 1.0)
	var rot_e: float = _smootherstep(rot_u)
	var extra_lift1: float = 3.8 if _hangar_landed_rot_p1 != Vector3.ZERO else 0.0
	var extra_lift2: float = 3.8 if _hangar_landed_rot_p2 != Vector3.ZERO else 0.0
	var form_half_x: float = clampf((_hangar_hero_ext_p1 + _hangar_hero_ext_p2) * 0.22, 3.6, 8.0)
	var tgt_x1: float = -form_half_x if is_dual else 0.0
	var ship_x: float = lerpf(_ship_base_pos.x, tgt_x1, cx_e)
	var ship_z: float = _ship_base_pos.z - thrust_dist
	var ship_y: float = _ship_base_y + lift_e * (3.8 + extra_lift1) + acc_e * 1.45
	_ship_pivot.position = Vector3(ship_x, ship_y, ship_z)
	_ship_pivot.rotation.y = lerp_angle(_launch_start_yaw, 0.0, yaw_e)
	_ship_pivot.rotation.x = pitch_e * 0.075
	# Subtle aerodynamic lean into lateral alignment slide, settling cleanly to level flight
	var align_bank1: float = sin(cx_e * PI) * clampf((_ship_base_pos.x - tgt_x1) * 0.018, -0.08, 0.08)
	_ship_pivot.rotation.z = align_bank1
	if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and _hangar_landed_rot_p1 != Vector3.ZERO:
		_hangar_hero_node.rotation_degrees = _hangar_landed_rot_p1.lerp(Vector3.ZERO, rot_e)
	if _hangar_wing_pivots.size() > 0:
		if _is_hangar_landing_only_wing_ship(SquadronState.selected_ship_id):
			var uf1: float = 1.0 - _smootherstep((t - 1.12) / 1.02)
			_hangar_wings_folded = uf1 > 0.5
			_hangar_fold_t = uf1
			ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots, uf1)
		else:
			var lf_e: float = _smootherstep(t / 0.68)
			var f1: float = lerpf(_launch_start_fold_t, 1.0, lf_e)
			_hangar_wings_folded = true
			_hangar_fold_t = f1
			ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots, f1)
	if _hangar_hero_node != null and is_instance_valid(_hangar_hero_node) and ShipCatalog.has_landing_gear(_hangar_hero_node):
		ShipCatalog.set_landing_gear_state(_hangar_hero_node, 1.0 - _smootherstep((t - 0.18) / 0.92))
	if _hangar_vulture_anim != null and _hangar_hero_node != null:
		var vb: float = 1.0 - _smootherstep(t / 0.94)
		_hangar_vulture_anim.apply_pose(vb, t, 0.0)
		_hangar_hero_node.position.y = lerpf(_hangar_vulture_flight_y, _hangar_vulture_walker_y, vb)
	if _launch_engine_light != null:
		_launch_engine_light.light_energy = 10.0 + acc_e * 38.0
	if is_dual:
		var p2_x: float = lerpf(_ship_base_pos_p2.x, form_half_x, cx_e)
		var p2_z: float = lerpf(_ship_base_pos_p2.z, _ship_base_pos.z + 0.5, cx_e) - thrust_dist
		var p2_y: float = _ship_base_y_p2 + lift_e * (3.9 + extra_lift2) + acc_e * 1.45
		_ship_pivot_p2.position = Vector3(p2_x, p2_y, p2_z)
		_ship_pivot_p2.rotation.y = lerp_angle(_launch_start_yaw_p2, 0.0, yaw_e)
		_ship_pivot_p2.rotation.x = pitch_e * 0.075
		var align_bank2: float = sin(cx_e * PI) * clampf((_ship_base_pos_p2.x - form_half_x) * 0.018, -0.08, 0.08)
		_ship_pivot_p2.rotation.z = align_bank2
		if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and _hangar_landed_rot_p2 != Vector3.ZERO:
			_hangar_hero_p2.rotation_degrees = _hangar_landed_rot_p2.lerp(Vector3.ZERO, rot_e)
		if _hangar_wing_pivots_p2.size() > 0:
			if _is_hangar_landing_only_wing_ship(_hangar_ship_id_p2):
				var uf2: float = 1.0 - _smootherstep((t - 1.12) / 1.02)
				ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, uf2)
			else:
				var lf2_e: float = _smootherstep(t / 0.68)
				ShipCatalog.set_wing_fold_amount(_hangar_wing_pivots_p2, lerpf(_launch_start_fold_t, 1.0, lf2_e))
		if _hangar_hero_p2 != null and is_instance_valid(_hangar_hero_p2) and ShipCatalog.has_landing_gear(_hangar_hero_p2):
			ShipCatalog.set_landing_gear_state(_hangar_hero_p2, 1.0 - _smootherstep((t - 0.18) / 0.92))
		if _hangar_vulture_anim_p2 != null and _hangar_hero_p2 != null:
			var vb2: float = 1.0 - _smootherstep(t / 0.94)
			_hangar_vulture_anim_p2.apply_pose(vb2, t, 0.0)
			_hangar_hero_p2.position.y = lerpf(_hangar_vulture_flight_y_p2, _hangar_vulture_walker_y_p2, vb2)
		if _launch_engine_light_p2 != null:
			_launch_engine_light_p2.light_energy = 10.0 + acc_e * 38.0
	if _cam != null:
		var ce: float = _smootherstep(t / 2.75)
		var look_e: float = _smootherstep(t / 1.35)
		var fov_e: float = _smootherstep(acc_u)
		if is_dual:
			var cam_p: Vector3 = _hangar_ext_cam_pos.lerp(Vector3(0.0, ship_y + 2.1, maxf(-28.0, ship_z + 15.5)), ce)
			var look_p: Vector3 = _hangar_ext_cam_look.lerp(Vector3(0.0, ship_y + 1.0, ship_z - 22.0), look_e)
			_cam.fov = lerpf(_hangar_ext_cam_fov, 74.0, fov_e)
			_cam.look_at_from_position(cam_p, look_p, Vector3.UP)
		else:
			var cam_p: Vector3 = _hangar_ext_cam_pos.lerp(Vector3(2.4, ship_y + 1.5, maxf(-30.0, ship_z + 12.0)), ce)
			var look_p: Vector3 = _hangar_ext_cam_look.lerp(Vector3(0.0, ship_y + 0.9, ship_z - 22.0), look_e)
			_cam.fov = lerpf(_hangar_ext_cam_fov, 72.0, fov_e)
			_cam.look_at_from_position(cam_p, look_p, Vector3.UP)
	if _launch_flash_rect != null:
		var fl_u: float = _smootherstep((t - 2.48) / 0.64)
		_launch_flash_rect.color = Color(0.0, 0.0, 0.0, smoothstep(0.0, 1.0, fl_u))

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
			var s1: float = clampf(_hangar_hero_ext_p1 * 1.12, 6.5, 22.0 if is_split else 28.0)
			pm1.size = Vector2(s1, s1)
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
		_ship_base_pos = Vector3(1.8, _ship_base_y, 3.5)
		if not _launch_active:
			_ship_pivot.position = _ship_base_pos
			_ship_pivot.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg + _hangar_disp_yaw_deg, 0.0)
		# Constant reference showcase camera independent of hero extent so canonical Star Wars ship scales are clear!
		var const_off: Vector3 = Vector3(-6.0, 5.8, 26.2) if is_mob_lay else Vector3(-5.8, 5.4, 24.4)
		_hangar_ext_cam_pos = _ship_base_pos + const_off
		_hangar_ext_cam_look = _ship_base_pos + Vector3(0.0, 2.2, -1.8)
		_hangar_ext_cam_fov = 46.0 if is_mob_lay else 44.0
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
			_ship_pivot.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg + _hangar_user_yaw_deg, 0.0)
			if _ship_pivot_p2 != null:
				_ship_pivot_p2.position = _ship_base_pos_p2
				_ship_pivot_p2.rotation_degrees = Vector3(0.0, _showcase_base_yaw_deg_p2 + _hangar_user_yaw_deg, 0.0)
		var total_w: float = sep + r1 + r2
		var fov_deg: float = 46.0 + size_t * 2.5
		var tan_v: float = tan(deg_to_rad(fov_deg * 0.5))
		var tan_h: float = tan_v * (16.0 / 9.0)
		var dist: float = clampf(total_w / (1.15 * tan_h), 22.0, 40.0)
		var fz_c: float = (p1_z + p2_z) * 0.5
		var cam_x: float = clampf(center_x - 3.2, -16.0, 4.0)
		var cam_y: float = clampf(5.0 + size_t * 2.8, 4.8, 8.4)
		var cam_z: float = clampf(fz_c + dist, 21.0, 34.0)
		_hangar_ext_cam_pos = Vector3(cam_x, cam_y, cam_z)
		_hangar_ext_cam_look = Vector3(center_x, 2.2 + size_t * 0.6, fz_c - 2.0)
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
		"firespray", "firespray_boba":
			return Vector3(90.0, 0.0, 0.0)
		_:
			return Vector3.ZERO

func _set_showcase_ship(ship_id: String) -> void:
	for ch in _ship_pivot.get_children():
		if ch != _launch_engine_light and ch != _p1_badge:
			ch.queue_free()
	var spec: Dictionary = ShipCatalog.get_ship(ship_id)
	SquadronState.selected_ship_id = ship_id
	var max_hero_ext: float = 21.5 if SquadronState.splitscreen_enabled else 26.5
	var hero_ext: float = clampf(float(spec.get("extent", 12.5)), 5.0, max_hero_ext)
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
	_hangar_user_yaw_deg = 0.0
	_hangar_disp_yaw_deg = 0.0
	_ensure_hangar_matches_selection()
	_refresh_hangar_layout()
	_sync_hangar_wings_btn()
	if _hangar_cockpit_preview:
		_rebuild_hangar_cockpit()
	if _menu_screen == "hangar" and _hangar_ship_name_lbl != null and is_instance_valid(_hangar_ship_name_lbl):
		_sync_hangar_ship_labels_only()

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
		_sync_menu_bokeh_dof()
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
	_sync_menu_bokeh_dof()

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
	if btn is _BattlefrontTileButton or btn is _FactionCardButton or btn.name == "LevelHeroCardBtn":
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

func _get_active_screen_root() -> Control:
	match _menu_screen:
		"level":
			return _level_screen
		"multiplayer":
			return _mp_screen
		"faction":
			return _faction_screen
		"hangar":
			return _hangar_screen
		"options":
			return _options_screen
		"playlist":
			return _playlist_screen
		_:
			return _home_screen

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

	var active_root: Control = _get_active_screen_root()
	if active_modal == null and not _pending_focus_name.is_empty():
		var want_name: String = _pending_focus_name
		_pending_focus_name = ""
		var restored: Control = _find_focusable_by_name(active_root, want_name)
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
				if _is_descendant_of(cur, active_root) or (_launch_dock != null and _launch_dock.visible and _is_descendant_of(cur, _launch_dock)) or (_top_brand_dock != null and _is_descendant_of(cur, _top_brand_dock)) or (_music_dock != null and _is_descendant_of(cur, _music_dock)) or (_now_playing_dock != null and _is_descendant_of(cur, _now_playing_dock)):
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
		match _menu_screen:
			"home":
				target = _home_tile_btns.get("battle", null) as Control
			"level":
				target = _level_card_btn if (_level_card_btn != null and _level_card_btn.is_visible_in_tree()) else _level_continue_btn
			"multiplayer":
				var pref_sid: String = SquadronState.mp_room_id if NetClient.is_valid_room_id(SquadronState.mp_room_id) else "cw-main"
				target = _mp_server_cards.get(pref_sid, _mp_server_cards.get("cw-main", null)) as Control
			"faction":
				target = _faction_emp_card if SquadronState.selected_faction == "empire" else _faction_ally_card
			"hangar":
				target = _floating_launch_btn if (_floating_launch_btn != null and _floating_launch_btn.is_visible_in_tree()) else _hangar_ship_next_btn
			"options":
				target = _find_first_focusable_button(_options_screen)
			"playlist":
				target = _playlist_launch_btn if (_playlist_launch_btn != null and not _playlist_launch_btn.disabled and _playlist_launch_btn.is_visible_in_tree()) else _find_first_focusable_button(_playlist_screen)
		if target == null:
			target = _find_first_focusable_button(active_root)
	if target != null and is_instance_valid(target):
		target.grab_focus()

func _go_back_menu() -> void:
	if _launch_active:
		return
	if _update_overlay != null and _update_overlay.visible:
		_close_update_dialog()
		return
	if _credits_overlay != null and _credits_overlay.visible:
		_close_credits_dialog()
		return
	if _galaxy_overlay != null and _galaxy_overlay.visible:
		_close_galaxy_map()
		return
	if _hangar_cockpit_preview:
		_toggle_hangar_cockpit(0)
		return
	match _menu_screen:
		"hangar":
			FlightAudio.play_sfx("ui_click", -10.0)
			if _flow_mode == "multiplayer":
				NetClient.disconnect_room()
			if _flow_mode == "playlist":
				_set_menu_screen("playlist")
			else:
				_set_menu_screen("faction")
		"playlist":
			FlightAudio.play_sfx("ui_click", -10.0)
			_set_menu_screen("home")
		"faction":
			FlightAudio.play_sfx("ui_click", -10.0)
			_set_menu_screen("multiplayer" if _flow_mode == "multiplayer" else "level")
		"multiplayer":
			FlightAudio.play_sfx("ui_click", -10.0)
			NetClient.disconnect_room()
			_set_menu_screen("home")
		"level":
			FlightAudio.play_sfx("ui_click", -10.0)
			_set_menu_screen("home")
		"options":
			FlightAudio.play_sfx("ui_click", -10.0)
			_set_menu_screen("home")

func _get_active_hangar_ship_pool() -> Array:
	if _flow_mode == "explorer" and _hangar_show_all_ships:
		return ShipCatalog.get_ships_for_era("all")
	var th: Dictionary = ShipCatalog.THEATERS[clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)]
	var is_emp: bool = (SquadronState.selected_faction == "empire")
	var pool: Array = th.get("enemy_ships" if is_emp else "ally_ships", [])
	if pool.is_empty():
		var fb: String = str(th.get("enemy_ship" if is_emp else "ship", "xwing"))
		pool = [fb]
	return pool

func _step_hangar_ship(dir: int) -> void:
	var pool: Array = _get_active_hangar_ship_pool()
	if pool.is_empty():
		return
	var idx: int = -1
	for i in range(pool.size()):
		if str(pool[i]) == SquadronState.selected_ship_id:
			idx = i
			break
	var next_idx: int = (idx + dir + pool.size()) % pool.size() if idx >= 0 else 0
	var next_sid: String = str(pool[next_idx])
	FlightAudio.play_sfx("ui_switch", -10.0)
	_set_showcase_ship(next_sid)
	SquadronState.save_settings()
	_refresh_hangar_screen_ui()

func _step_hangar_ship_p2(dir: int) -> void:
	var pool: Array = _get_p2_ship_pool()
	if pool.is_empty():
		return
	var idx: int = -1
	for i in range(pool.size()):
		if str(pool[i]) == SquadronState.p2_ship_id:
			idx = i
			break
	var next_idx: int = (idx + dir + pool.size()) % pool.size() if idx >= 0 else 0
	var next_sid: String = str(pool[next_idx])
	FlightAudio.play_sfx("ui_switch", -10.0)
	SquadronState.p2_ship_id = next_sid
	SquadronState.save_settings()
	_set_showcase_ship_p2(next_sid)
	_refresh_hangar_screen_ui()

func _cycle_nav_tab(dir: int) -> void:
	if _menu_screen == "level":
		_step_battle_map(dir)
	elif _menu_screen == "hangar":
		_step_hangar_ship(dir)
	elif _menu_screen == "multiplayer":
		var want_gcw: bool = (SquadronState.mp_room_id != "gcw-main")
		SquadronState.mp_room_id = "gcw-main" if want_gcw else "cw-main"
		FlightAudio.play_sfx("ui_switch", -10.0)
		var c_btn := _mp_server_cards.get(SquadronState.mp_room_id, null) as Control
		if c_btn != null:
			c_btn.grab_focus()
	elif _menu_screen == "faction":
		var want_emp: bool = (SquadronState.selected_faction != "empire")
		SquadronState.selected_faction = "empire" if want_emp else "alliance"
		FlightAudio.play_sfx("ui_switch", -10.0)
		if want_emp and _faction_emp_card != null:
			_faction_emp_card.grab_focus()
		elif not want_emp and _faction_ally_card != null:
			_faction_ally_card.grab_focus()

func _step_battle_map(dir: int, focus_name: String = "") -> void:
	if ShipCatalog.THEATERS.is_empty():
		return
	if not focus_name.is_empty():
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
	if _menu_screen != "level":
		return false
	if cur_focus != null and cur_focus is LineEdit:
		return false
	if _level_mp_bar != null and _level_mp_bar.visible and _is_descendant_of(cur_focus, _level_mp_bar):
		return false
	return true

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
	if _menu_screen == "level":
		FlightAudio.play_sfx("ui_confirm", -10.0)
		_set_menu_screen("faction")
		return
	if _menu_screen == "faction":
		var foc_f := get_viewport().gui_get_focus_owner()
		if foc_f == _faction_emp_card:
			_choose_faction_and_enter_hangar("empire")
		else:
			_choose_faction_and_enter_hangar("alliance")
		return
	if _menu_screen == "hangar" and _primary_launch_btn != null and is_instance_valid(_primary_launch_btn) and _primary_launch_btn.is_visible_in_tree() and not _primary_launch_btn.disabled:
		_primary_launch_btn.emit_signal("pressed")

func _input(event: InputEvent) -> void:
	# Mouse left-drag rotates starfighter smoothly on the 3D Hangar platform
	if _menu_screen == "hangar" and not _launch_active and not _hangar_cockpit_preview and (_update_overlay == null or not _update_overlay.visible) and (_credits_overlay == null or not _credits_overlay.visible) and (_galaxy_overlay == null or not _galaxy_overlay.visible):
		if event is InputEventMouseButton:
			var mb := event as InputEventMouseButton
			if mb.button_index == MOUSE_BUTTON_LEFT:
				if mb.pressed:
					var vp_h: float = get_viewport().get_visible_rect().size.y
					if mb.position.y > 68.0 and mb.position.y < vp_h - 148.0:
						_hangar_mouse_dragging = true
						_hangar_drag_last_x = mb.position.x
				else:
					_hangar_mouse_dragging = false
		elif event is InputEventMouseMotion and _hangar_mouse_dragging:
			var mm := event as InputEventMouseMotion
			var dx: float = mm.position.x - _hangar_drag_last_x
			_hangar_drag_last_x = mm.position.x
			_hangar_user_yaw_deg = wrapf(_hangar_user_yaw_deg + dx * 0.42, -180.0, 180.0)

	# Edge-triggered LT/RT & Left Stick navigation for Level Select, Hangar Ship Switcher & Galaxy Map
	if event is InputEventJoypadMotion:
		var jm := event as InputEventJoypadMotion
		var modal_open_t := (_update_overlay != null and _update_overlay.visible) or (_credits_overlay != null and _credits_overlay.visible) or (_galaxy_overlay != null and _galaxy_overlay.visible)
		if jm.axis == JOY_AXIS_TRIGGER_LEFT:
			if jm.axis_value > 0.55 and not _lt_trigger_held:
				_lt_trigger_held = true
				if not _launch_active and not modal_open_t:
					if _menu_screen == "level":
						_step_battle_map(-1)
						get_viewport().set_input_as_handled()
						return
					elif _menu_screen == "hangar":
						_step_hangar_ship(-1)
						get_viewport().set_input_as_handled()
						return
			elif jm.axis_value < 0.25:
				_lt_trigger_held = false
		elif jm.axis == JOY_AXIS_TRIGGER_RIGHT:
			if jm.axis_value > 0.55 and not _rt_trigger_held:
				_rt_trigger_held = true
				if not _launch_active and not modal_open_t:
					if _menu_screen == "level":
						_step_battle_map(1)
						get_viewport().set_input_as_handled()
						return
					elif _menu_screen == "hangar":
						_step_hangar_ship(1)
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
		elif not _launch_active and not modal_open_t and _pad_stick_nav_cd <= 0.0 and jm.axis == JOY_AXIS_LEFT_X and absf(jm.axis_value) > 0.64:
			var step_d: int = 1 if jm.axis_value > 0.0 else -1
			if _menu_screen == "level" and _should_dpad_switch_battle(get_viewport().gui_get_focus_owner()):
				_pad_stick_nav_cd = 0.22
				_step_battle_map(step_d)
				get_viewport().set_input_as_handled()
				return
			elif _menu_screen == "hangar":
				_pad_stick_nav_cd = 0.22
				_step_hangar_ship(step_d)
				get_viewport().set_input_as_handled()
				return

	# Keyboard Left/Right on Level Select & Hangar screens for effortless desktop cycling
	if event is InputEventKey and event.pressed and not event.echo:
		var kev := event as InputEventKey
		var modal_open_k := (_update_overlay != null and _update_overlay.visible) or (_credits_overlay != null and _credits_overlay.visible) or (_galaxy_overlay != null and _galaxy_overlay.visible)
		if not _launch_active and not modal_open_k and not (get_viewport().gui_get_focus_owner() is LineEdit):
			if _menu_screen == "level" and _should_dpad_switch_battle(get_viewport().gui_get_focus_owner()):
				if kev.physical_keycode == KEY_LEFT or kev.physical_keycode == KEY_A:
					_step_battle_map(-1)
					get_viewport().set_input_as_handled()
					return
				elif kev.physical_keycode == KEY_RIGHT or kev.physical_keycode == KEY_D:
					_step_battle_map(1)
					get_viewport().set_input_as_handled()
					return
			elif _menu_screen == "hangar":
				if kev.physical_keycode == KEY_LEFT or kev.physical_keycode == KEY_A:
					_step_hangar_ship(-1)
					get_viewport().set_input_as_handled()
					return
				elif kev.physical_keycode == KEY_RIGHT or kev.physical_keycode == KEY_D:
					_step_hangar_ship(1)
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
		_go_back_menu()
		get_viewport().set_input_as_handled()
		return
	if _launch_active:
		return
	if _credits_overlay != null and _credits_overlay.visible:
		if jb.button_index == JOY_BUTTON_DPAD_UP and _credits_scroll != null:
			_credits_user_hold = 1.4
			_credits_scroll_y = maxf(0.0, float(_credits_scroll.scroll_vertical) - 64.0)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_DPAD_DOWN and _credits_scroll != null:
			_credits_user_hold = 1.4
			var vb_c: VScrollBar = _credits_scroll.get_v_scroll_bar()
			var max_cy: float = maxf(0.0, vb_c.max_value - vb_c.page) if vb_c != null else 9999.0
			_credits_scroll_y = minf(max_cy, float(_credits_scroll.scroll_vertical) + 64.0)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
			get_viewport().set_input_as_handled()
			return
		elif jb.button_index == JOY_BUTTON_Y:
			_toggle_credits_pause()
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
		var d_step: int = -1 if jb.button_index == JOY_BUTTON_DPAD_LEFT else 1
		var foc_cur := get_viewport().gui_get_focus_owner()
		if _menu_screen == "level" and _should_dpad_switch_battle(foc_cur):
			_step_battle_map(d_step)
			get_viewport().set_input_as_handled()
			return
		elif _menu_screen == "hangar":
			_step_hangar_ship(d_step)
			get_viewport().set_input_as_handled()
			return
	if jb.button_index == JOY_BUTTON_LEFT_SHOULDER:
		_cycle_nav_tab(-1)
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_RIGHT_SHOULDER:
		_cycle_nav_tab(1)
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_Y:
		if _menu_screen == "hangar":
			_toggle_hangar_wings()
			get_viewport().set_input_as_handled()
		elif _menu_screen == "multiplayer":
			FlightAudio.play_sfx("ui_click", -10.0)
			_refresh_mp_servers_live()
			get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_START:
		_trigger_primary_launch()
		get_viewport().set_input_as_handled()
	elif jb.button_index == JOY_BUTTON_BACK:
		if _menu_screen == "hangar":
			FlightAudio.play_sfx("ui_switch", -10.0)
			_toggle_hangar_cockpit()
			get_viewport().set_input_as_handled()

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_ESCAPE:
			_go_back_menu()
			return
		if event.physical_keycode == KEY_F and _menu_screen == "hangar":
			_toggle_hangar_wings()
		elif event.physical_keycode == KEY_V and _menu_screen == "hangar":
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
	var menu_theme := SwUiTheme.build_theme()

	# Subtle dark atmospheric scrim behind non-hangar screens so Battlefront tiles pop cleanly
	_screen_scrim = ColorRect.new()
	_screen_scrim.name = "MenuScreenScrim"
	_screen_scrim.color = Color(0.010, 0.014, 0.024, 0.68)
	_screen_scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	_screen_scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(_screen_scrim)

	# Full-screen root container hosting all 5 screens (home / level / faction / hangar / options)
	_ui_panel = Control.new()
	_ui_panel.name = "MenuScreenRoot"
	_ui_panel.theme = menu_theme
	_ui_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	_ui_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui.add_child(_ui_panel)

	# Dummy hidden container kept for legacy helper compatibility
	_tab_content = VBoxContainer.new()
	_tab_content.visible = false
	_ui_panel.add_child(_tab_content)

	# Persistent Top-Left Brand + Back Pill (small crisp "Omega Squadrons", zero Omega emblem)
	_top_brand_dock = PanelContainer.new()
	_top_brand_dock.name = "MenuBrandDock"
	_top_brand_dock.theme = menu_theme
	_top_brand_dock.anchor_left = 0.0
	_top_brand_dock.anchor_right = 0.0
	_top_brand_dock.anchor_top = 0.0
	_top_brand_dock.anchor_bottom = 0.0
	_top_brand_dock.offset_left = 14 if is_mob_ui else 28
	_top_brand_dock.offset_top = 10 if is_mob_ui else 16
	_top_brand_dock.offset_right = 340 if is_mob_ui else 420
	_top_brand_dock.offset_bottom = 48 if is_mob_ui else 56
	var br_sb := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.80, 0, 0, 2)
	br_sb.border_color = SwUiTheme.AMBER_ACCENT
	br_sb.border_width_left = 3
	br_sb.content_margin_left = 10
	br_sb.content_margin_right = 12
	br_sb.content_margin_top = 4
	br_sb.content_margin_bottom = 4
	_top_brand_dock.add_theme_stylebox_override("panel", br_sb)
	var br_row := HBoxContainer.new()
	br_row.add_theme_constant_override("separation", 10)
	_top_brand_dock.add_child(br_row)

	_top_back_btn = Button.new()
	_top_back_btn.name = "MenuTopBackButton"
	_top_back_btn.text = "< BACK"
	_top_back_btn.custom_minimum_size = Vector2(74 if is_mob_ui else 82, 28)
	_top_back_btn.add_theme_font_size_override("font_size", 11)
	_top_back_btn.focus_mode = Control.FOCUS_ALL
	_top_back_btn.visible = false
	SwUiTheme.style_button(_top_back_btn, false, false)
	_top_back_btn.pressed.connect(func():
		_go_back_menu()
	)
	br_row.add_child(_top_back_btn)

	var brand_lbl := Label.new()
	brand_lbl.name = "MenuBrandLabel"
	brand_lbl.text = "OMEGA SQUADRONS"
	brand_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	brand_lbl.add_theme_font_size_override("font_size", 12 if is_mob_ui else 14)
	brand_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	br_row.add_child(brand_lbl)

	var ver_lbl := Label.new()
	ver_lbl.name = "MenuVersionLabel"
	ver_lbl.text = SquadronState.get_display_version()
	ver_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	ver_lbl.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	ver_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	br_row.add_child(ver_lbl)
	ui.add_child(_top_brand_dock)

	# Top-right Music Mute toggle (anchored top-right for instant mute & selftest contract)
	_music_dock = PanelContainer.new()
	_music_dock.name = "MenuMusicMuteDock"
	_music_dock.theme = menu_theme
	_music_dock.anchor_left = 1.0
	_music_dock.anchor_right = 1.0
	_music_dock.anchor_top = 0.0
	_music_dock.anchor_bottom = 0.0
	_music_dock.offset_left = -56 if is_mob_ui else -72
	_music_dock.offset_right = -14 if is_mob_ui else -28
	_music_dock.offset_top = 10 if is_mob_ui else 16
	_music_dock.offset_bottom = 48 if is_mob_ui else 56
	var mps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	mps.content_margin_left = 4
	mps.content_margin_right = 4
	mps.content_margin_top = 4
	mps.content_margin_bottom = 4
	_music_dock.add_theme_stylebox_override("panel", mps)
	_music_mute_btn = _SwMenuIconBtn.new()
	_music_mute_btn.name = "MenuMusicMuteButton"
	_music_mute_btn.text = ""
	_music_mute_btn.icon_radius = 11.0 if is_mob_ui else 10.5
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

	# Top-right Running Song / Now Playing Bar (directly left of top-right Mute button!)
	_now_playing_dock = PanelContainer.new()
	_now_playing_dock.name = "MenuNowPlayingDock"
	_now_playing_dock.theme = menu_theme
	_now_playing_dock.anchor_left = 1.0
	_now_playing_dock.anchor_right = 1.0
	_now_playing_dock.anchor_top = 0.0
	_now_playing_dock.anchor_bottom = 0.0
	_now_playing_dock.offset_left = -362 if is_mob_ui else -466
	_now_playing_dock.offset_right = -62 if is_mob_ui else -80
	_now_playing_dock.offset_top = 10 if is_mob_ui else 16
	_now_playing_dock.offset_bottom = 48 if is_mob_ui else 56
	var nps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.80, 0, 0, 2)
	nps.border_color = SwUiTheme.AMBER_ACCENT
	nps.border_width_right = 2
	nps.content_margin_left = 10
	nps.content_margin_right = 6
	nps.content_margin_top = 4
	nps.content_margin_bottom = 4
	_now_playing_dock.add_theme_stylebox_override("panel", nps)
	var np_row := HBoxContainer.new()
	np_row.add_theme_constant_override("separation", 7)
	_now_playing_dock.add_child(np_row)
	var np_ico := _SwMenuIconGlyph.new()
	np_ico.name = "MenuNowPlayingIcon"
	np_ico.icon_kind = "music_note"
	np_ico.icon_radius = 8.0
	np_ico.icon_color = SwUiTheme.AMBER_SOFT
	np_ico.custom_minimum_size = Vector2(18, 22)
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
	_now_playing_next_btn.tooltip_text = "Next soundtrack track"
	SwUiTheme.style_button(_now_playing_next_btn, false, false)
	_now_playing_next_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		FlightAudio.play_random_ost(true, 0.55)
		_sync_now_playing_label()
	)
	np_row.add_child(_now_playing_next_btn)
	ui.add_child(_now_playing_dock)
	_sync_now_playing_label()

	# Bottom-right floating Launch button (visible on Hangar screen)
	_launch_dock = PanelContainer.new()
	_launch_dock.name = "HangarLaunchDock"
	_launch_dock.theme = menu_theme
	_launch_dock.anchor_left = 1.0
	_launch_dock.anchor_right = 1.0
	_launch_dock.anchor_top = 1.0
	_launch_dock.anchor_bottom = 1.0
	_launch_dock.offset_left = -256 if is_mob_ui else -316
	_launch_dock.offset_right = -14 if is_mob_ui else -28
	_launch_dock.offset_top = -68 if is_mob_ui else -90
	_launch_dock.offset_bottom = -14 if is_mob_ui else -24
	var lps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.88, 0, 0, 2)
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
	_floating_launch_btn.custom_minimum_size = Vector2(0, 46 if is_mob_ui else 54)
	_floating_launch_btn.clip_text = true
	_floating_launch_btn.focus_mode = Control.FOCUS_ALL
	_floating_launch_btn.add_theme_font_size_override("font_size", 15 if is_mob_ui else 17)
	SwUiTheme.style_button(_floating_launch_btn, false, true)
	_floating_launch_btn.pressed.connect(func():
		if _floating_launch_cb.is_valid():
			_floating_launch_cb.call()
	)
	_launch_dock.add_child(_floating_launch_btn)
	ui.add_child(_launch_dock)
	_primary_launch_btn = _floating_launch_btn

	# Build all 7 screens once so navigation is instant and all controls exist immediately
	_build_home_screen(is_mob_ui)
	_build_level_screen(is_mob_ui)
	_build_playlist_screen(is_mob_ui)
	_build_mp_screen(is_mob_ui)
	_build_faction_screen(is_mob_ui)
	_build_hangar_screen(is_mob_ui)
	_build_options_screen(is_mob_ui)

	_apply_controller_focus_rings_recursive(_ui_panel)
	_apply_controller_focus_rings_recursive(_top_brand_dock)
	_apply_controller_focus_rings_recursive(_launch_dock)
	_apply_controller_focus_rings_recursive(_music_dock)
	_apply_controller_focus_rings_recursive(_now_playing_dock)

	_set_menu_screen("home")

func _build_home_screen(is_mob_ui: bool) -> void:
	_home_screen = Control.new()
	_home_screen.name = "HomeScreen"
	_home_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_home_screen.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_panel.add_child(_home_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 16 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_right", 16 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_top", 58 if is_mob_ui else 82)
	frame.add_theme_constant_override("margin_bottom", 14 if is_mob_ui else 28)
	_home_screen.add_child(frame)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 10 if is_mob_ui else 18)
	frame.add_child(vb)

	# Row 1: 3 LARGE TALL TILES (Battle / Explorer / Multiplayer) with title ABOVE image
	var row1 := HBoxContainer.new()
	row1.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row1.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row1.size_flags_stretch_ratio = 1.65
	row1.add_theme_constant_override("separation", 10 if is_mob_ui else 18)
	vb.add_child(row1)

	# Row 2: 3 FLATTER TILES (Options / Credits & Licenses / Quit) with title ABOVE image
	var row2 := HBoxContainer.new()
	row2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row2.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row2.size_flags_stretch_ratio = 0.94
	row2.add_theme_constant_override("separation", 10 if is_mob_ui else 18)
	vb.add_child(row2)

	_home_tile_btns.clear()
	# Column 1: BATTLE (tall)
	var battle_tile := _BattlefrontTileButton.new()
	battle_tile.name = "HomeTile_battle"
	battle_tile.setup_tile("BATTLE", "STARFIGHTER ASSAULT", "res://assets/ui/menu_tile_battle.jpg", SwUiTheme.AMBER_ACCENT, false, is_mob_ui)
	battle_tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	battle_tile.size_flags_vertical = Control.SIZE_EXPAND_FILL
	battle_tile.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_enter_mode_level_select("battle")
	)
	row1.add_child(battle_tile)
	_home_tile_btns["battle"] = battle_tile

	# Column 2: Halved vertically -> Top 50% EXPLORER, Bottom 50% PLAYLIST (Custom Battle Queue)
	var mid_col := VBoxContainer.new()
	mid_col.name = "HomeMidSplitCol"
	mid_col.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mid_col.size_flags_vertical = Control.SIZE_EXPAND_FILL
	mid_col.add_theme_constant_override("separation", 8 if is_mob_ui else 12)
	row1.add_child(mid_col)

	var exp_tile := _BattlefrontTileButton.new()
	exp_tile.name = "HomeTile_explorer"
	exp_tile.setup_tile("EXPLORER", "FREE FLIGHT & GALAXY", "res://assets/ui/menu_tile_explorer.jpg", Color(0.32, 0.76, 1.0), true, is_mob_ui)
	exp_tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	exp_tile.size_flags_vertical = Control.SIZE_EXPAND_FILL
	exp_tile.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_enter_mode_level_select("explorer")
	)
	mid_col.add_child(exp_tile)
	_home_tile_btns["explorer"] = exp_tile

	var pl_tile := _BattlefrontTileButton.new()
	pl_tile.name = "HomeTile_playlist"
	pl_tile.setup_tile("PLAYLIST", "CUSTOM BATTLE QUEUE", "res://assets/maps/coruscant.jpg", Color(0.98, 0.72, 0.24), true, is_mob_ui)
	pl_tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	pl_tile.size_flags_vertical = Control.SIZE_EXPAND_FILL
	pl_tile.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_enter_mode_level_select("playlist")
	)
	mid_col.add_child(pl_tile)
	_home_tile_btns["playlist"] = pl_tile

	# Column 3: MULTIPLAYER (tall)
	var mp_tile := _BattlefrontTileButton.new()
	mp_tile.name = "HomeTile_multiplayer"
	mp_tile.setup_tile("MULTIPLAYER", "2 CLOUDFLARE 6v6 SERVERS", "res://assets/ui/menu_tile_multiplayer.jpg", SwUiTheme.ALERT_RED, false, is_mob_ui)
	mp_tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mp_tile.size_flags_vertical = Control.SIZE_EXPAND_FILL
	mp_tile.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_enter_mode_level_select("multiplayer")
	)
	row1.add_child(mp_tile)
	_home_tile_btns["multiplayer"] = mp_tile

	var bot_defs: Array = [
		["options", "OPTIONS", "GAMEPLAY, GRAPHICS & AUDIO", "res://assets/ui/menu_tile_options.jpg", Color(0.30, 0.68, 1.0)],
		["credits", "CREDITS & LICENSES", "ASSETS & SOUNDTRACK", "res://assets/ui/menu_tile_credits.jpg", SwUiTheme.AUREBESH_SAND],
		["quit", "QUIT", "EXIT GAME", "res://assets/ui/menu_tile_quit.jpg", Color(0.76, 0.78, 0.84)],
	]
	for bd in bot_defs:
		var bid: String = str(bd[0])
		var tile := _BattlefrontTileButton.new()
		tile.name = "MenuCreditsButton" if bid == "credits" else ("HomeTile_" + bid)
		tile.setup_tile(str(bd[1]), str(bd[2]), str(bd[3]), bd[4] as Color, true, is_mob_ui)
		tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tile.size_flags_vertical = Control.SIZE_EXPAND_FILL
		if bid == "options":
			tile.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -9.5)
				_set_menu_screen("options")
			)
		elif bid == "credits":
			_credits_btn = tile
			tile.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -9.5)
				_open_credits_dialog()
			)
		elif bid == "quit":
			tile.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -9.5)
				get_tree().quit()
			)
		row2.add_child(tile)
		_home_tile_btns[bid] = tile

	# Wire explicit gamepad focus grid across all 7 Home tiles (Battle / Explorer+Playlist / Multiplayer + Options / Credits / Quit)
	var b_btn: Button = _home_tile_btns["battle"] as Button
	var e_btn: Button = _home_tile_btns["explorer"] as Button
	var p_btn: Button = _home_tile_btns["playlist"] as Button
	var m_btn: Button = _home_tile_btns["multiplayer"] as Button
	var o_btn: Button = _home_tile_btns["options"] as Button
	var c_btn: Button = _home_tile_btns["credits"] as Button
	var q_btn: Button = _home_tile_btns["quit"] as Button
	b_btn.focus_neighbor_left = b_btn.get_path_to(m_btn)
	b_btn.focus_neighbor_right = b_btn.get_path_to(e_btn)
	b_btn.focus_neighbor_bottom = b_btn.get_path_to(o_btn)
	e_btn.focus_neighbor_left = e_btn.get_path_to(b_btn)
	e_btn.focus_neighbor_right = e_btn.get_path_to(m_btn)
	e_btn.focus_neighbor_bottom = e_btn.get_path_to(p_btn)
	p_btn.focus_neighbor_top = p_btn.get_path_to(e_btn)
	p_btn.focus_neighbor_left = p_btn.get_path_to(b_btn)
	p_btn.focus_neighbor_right = p_btn.get_path_to(m_btn)
	p_btn.focus_neighbor_bottom = p_btn.get_path_to(c_btn)
	m_btn.focus_neighbor_left = m_btn.get_path_to(e_btn)
	m_btn.focus_neighbor_right = m_btn.get_path_to(b_btn)
	m_btn.focus_neighbor_bottom = m_btn.get_path_to(q_btn)
	o_btn.focus_neighbor_left = o_btn.get_path_to(q_btn)
	o_btn.focus_neighbor_right = o_btn.get_path_to(c_btn)
	o_btn.focus_neighbor_top = o_btn.get_path_to(b_btn)
	c_btn.focus_neighbor_left = c_btn.get_path_to(o_btn)
	c_btn.focus_neighbor_right = c_btn.get_path_to(q_btn)
	c_btn.focus_neighbor_top = c_btn.get_path_to(p_btn)
	q_btn.focus_neighbor_left = q_btn.get_path_to(c_btn)
	q_btn.focus_neighbor_right = q_btn.get_path_to(o_btn)
	q_btn.focus_neighbor_top = q_btn.get_path_to(m_btn)

	if not is_mob_ui or SquadronState.has_real_gamepad():
		var hint := Label.new()
		hint.text = "D-PAD / LEFT STICK: NAVIGATE   |   A / ENTER: SELECT   |   M: MUTE MUSIC"
		hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		hint.add_theme_font_size_override("font_size", 10)
		hint.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		vb.add_child(hint)

func _enter_mode_level_select(mode_id: String) -> void:
	_flow_mode = mode_id
	_level_mp_rooms_open = false
	if mode_id == "playlist":
		SquadronState.explorer_mode = false
		SquadronState.mp_rotating_mode = false
		SquadronState.mp_online_match = false
		_active_tab = "assault"
		_set_menu_screen("playlist")
	elif mode_id == "explorer":
		SquadronState.custom_playlist_active = false
		SquadronState.explorer_mode = true
		SquadronState.mp_rotating_mode = false
		SquadronState.mp_online_match = false
		_active_tab = "explorer"
		_set_menu_screen("level")
	elif mode_id == "multiplayer":
		SquadronState.custom_playlist_active = false
		SquadronState.explorer_mode = false
		SquadronState.mp_rotating_mode = true
		SquadronState.mp_online_match = true
		_active_tab = "mp"
		_set_menu_screen("multiplayer")
	else:
		SquadronState.custom_playlist_active = false
		SquadronState.explorer_mode = false
		SquadronState.mp_rotating_mode = false
		SquadronState.mp_online_match = false
		_active_tab = "assault"
		_set_menu_screen("level")

func _build_playlist_screen(is_mob_ui: bool) -> void:
	_playlist_screen = Control.new()
	_playlist_screen.name = "PlaylistScreen"
	_playlist_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_playlist_screen.visible = false
	_ui_panel.add_child(_playlist_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 14 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_right", 14 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_top", 56 if is_mob_ui else 76)
	frame.add_theme_constant_override("margin_bottom", 12 if is_mob_ui else 22)
	_playlist_screen.add_child(frame)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 8 if is_mob_ui else 12)
	frame.add_child(vb)

	var hdr := Label.new()
	hdr.text = "CUSTOM BATTLE PLAYLIST  |  QUEUE UNLIMITED BATTLES (DUPLICATES & PER-BATTLE SIDE)"
	hdr.add_theme_font_size_override("font_size", 14 if is_mob_ui else 17)
	hdr.add_theme_color_override("font_color", Color(0.98, 0.78, 0.34))
	vb.add_child(hdr)

	# Era filter row for left theater catalog
	var era_row := HBoxContainer.new()
	era_row.add_theme_constant_override("separation", 6 if is_mob_ui else 8)
	vb.add_child(era_row)
	_playlist_era_btns.clear()
	for ed in [
		["all", "ALL ERAS"],
		["clone_wars", "CLONE WARS"],
		["gcw", "GALACTIC CIVIL WAR"],
		["sequel", "SEQUEL ERA"],
	]:
		var eid: String = str(ed[0])
		var eb := Button.new()
		eb.name = "PlaylistEraBtn_" + eid
		eb.text = str(ed[1])
		eb.custom_minimum_size = Vector2(0, 32 if is_mob_ui else 34)
		eb.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
		eb.focus_mode = Control.FOCUS_ALL
		eb.pressed.connect(func():
			FlightAudio.play_sfx("ui_switch", -10.0)
			_playlist_era_filter = eid
			_refresh_playlist_screen_ui()
		)
		era_row.add_child(eb)
		_playlist_era_btns[eid] = eb

	# Main 2-column builder: Left = Available Theaters (+Light / +Dark), Right = Ordered Queue
	var cols := HBoxContainer.new()
	cols.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cols.size_flags_vertical = Control.SIZE_EXPAND_FILL
	cols.add_theme_constant_override("separation", 10 if is_mob_ui else 16)
	vb.add_child(cols)

	# Left Column Panel
	var left_pan := PanelContainer.new()
	left_pan.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_pan.size_flags_vertical = Control.SIZE_EXPAND_FILL
	left_pan.size_flags_stretch_ratio = 1.15
	left_pan.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.86, 10, 10, 2))
	cols.add_child(left_pan)

	var l_vb := VBoxContainer.new()
	l_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	l_vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	l_vb.add_theme_constant_override("separation", 6)
	left_pan.add_child(l_vb)

	var l_hdr := Label.new()
	l_hdr.text = "ADD BATTLES  (CLICK SIDE TO APPEND TO QUEUE)"
	l_hdr.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
	l_hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	l_vb.add_child(l_hdr)

	var l_sc := ScrollContainer.new()
	l_sc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	l_sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	l_sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	l_vb.add_child(l_sc)

	_playlist_catalog_list = VBoxContainer.new()
	_playlist_catalog_list.name = "PlaylistCatalogList"
	_playlist_catalog_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_playlist_catalog_list.add_theme_constant_override("separation", 5)
	l_sc.add_child(_playlist_catalog_list)

	# Right Column Panel (Ordered Playlist Queue)
	var right_pan := PanelContainer.new()
	right_pan.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right_pan.size_flags_vertical = Control.SIZE_EXPAND_FILL
	right_pan.size_flags_stretch_ratio = 1.0
	right_pan.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(Color(0.36, 0.84, 1.0), 0.86, 10, 10, 2))
	cols.add_child(right_pan)

	var r_vb := VBoxContainer.new()
	r_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	r_vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	r_vb.add_theme_constant_override("separation", 6)
	right_pan.add_child(r_vb)

	_playlist_queue_hdr = Label.new()
	_playlist_queue_hdr.name = "PlaylistQueueHeader"
	_playlist_queue_hdr.text = "BATTLE QUEUE (0)"
	_playlist_queue_hdr.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
	_playlist_queue_hdr.add_theme_color_override("font_color", Color(0.38, 0.86, 1.0))
	r_vb.add_child(_playlist_queue_hdr)

	var r_sc := ScrollContainer.new()
	r_sc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	r_sc.size_flags_vertical = Control.SIZE_EXPAND_FILL
	r_sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	r_vb.add_child(r_sc)

	_playlist_queue_list = VBoxContainer.new()
	_playlist_queue_list.name = "PlaylistQueueList"
	_playlist_queue_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_playlist_queue_list.add_theme_constant_override("separation", 5)
	r_sc.add_child(_playlist_queue_list)

	# Bottom Action Row
	var act_row := HBoxContainer.new()
	act_row.add_theme_constant_override("separation", 8 if is_mob_ui else 12)
	vb.add_child(act_row)

	var back_b := Button.new()
	back_b.name = "PlaylistBackBtn"
	back_b.text = "< BACK"
	back_b.custom_minimum_size = Vector2(96 if is_mob_ui else 120, 42 if is_mob_ui else 46)
	back_b.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(back_b, false, false)
	back_b.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_set_menu_screen("home")
	)
	act_row.add_child(back_b)

	var clear_b := Button.new()
	clear_b.name = "PlaylistClearBtn"
	clear_b.text = "CLEAR QUEUE"
	clear_b.custom_minimum_size = Vector2(115 if is_mob_ui else 140, 42 if is_mob_ui else 46)
	clear_b.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(clear_b, false, false)
	clear_b.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.clear_playlist()
		_refresh_playlist_screen_ui()
	)
	act_row.add_child(clear_b)

	var sp_mid := Control.new()
	sp_mid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	act_row.add_child(sp_mid)

	_playlist_quick_btn = Button.new()
	_playlist_quick_btn.name = "PlaylistQuickLaunchBtn"
	_playlist_quick_btn.text = "INSTANT LAUNCH"
	_playlist_quick_btn.custom_minimum_size = Vector2(145 if is_mob_ui else 185, 42 if is_mob_ui else 46)
	_playlist_quick_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_playlist_quick_btn, false, false)
	_playlist_quick_btn.pressed.connect(func():
		if SquadronState.custom_playlist_entries.is_empty():
			return
		FlightAudio.play_sfx("ui_confirm", -8.5)
		if SquadronState.apply_playlist_entry(0):
			_sync_selected_theater_by_id(SquadronState.selected_map_id)
			_flow_mode = "playlist"
			SquadronState.launch_via_hyperspace("res://scenes/starfighter_battle.tscn")
	)
	act_row.add_child(_playlist_quick_btn)

	_playlist_launch_btn = Button.new()
	_playlist_launch_btn.name = "PlaylistLaunchHangarBtn"
	_playlist_launch_btn.text = "CHOOSE SHIP & LAUNCH (0)"
	_playlist_launch_btn.custom_minimum_size = Vector2(195 if is_mob_ui else 260, 42 if is_mob_ui else 46)
	_playlist_launch_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_playlist_launch_btn, false, true)
	_playlist_launch_btn.pressed.connect(func():
		if SquadronState.custom_playlist_entries.is_empty():
			return
		FlightAudio.play_sfx("ui_confirm", -8.5)
		if SquadronState.apply_playlist_entry(0):
			_sync_selected_theater_by_id(SquadronState.selected_map_id)
			_flow_mode = "playlist"
			_set_showcase_ship(SquadronState.selected_ship_id)
			_set_menu_screen("hangar")
	)
	act_row.add_child(_playlist_launch_btn)

	_configure_touch_scroll_tree(_playlist_screen)

func _refresh_playlist_screen_ui() -> void:
	var is_mob_ui: bool = SquadronState.is_mobile_platform()
	for eid in _playlist_era_btns.keys():
		var eb: Button = _playlist_era_btns[eid] as Button
		if eb != null:
			SwUiTheme.style_button(eb, eid == _playlist_era_filter, false)
	if _playlist_catalog_list != null:
		for ch in _playlist_catalog_list.get_children():
			ch.queue_free()
		for th in ShipCatalog.THEATERS:
			var th_era: String = str(th.get("era", "gcw"))
			if _playlist_era_filter != "all" and th_era != _playlist_era_filter:
				continue
			var mid: String = str(th.get("id", ""))
			var mname: String = str(th.get("name", mid)).split(":")[0].strip_edges().to_upper()
			var row := HBoxContainer.new()
			row.add_theme_constant_override("separation", 6)
			_playlist_catalog_list.add_child(row)

			var lbl := Label.new()
			lbl.text = "%s  [%s]" % [mname, th_era.replace("_", " ").to_upper()]
			lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			lbl.clip_text = true
			lbl.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
			lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
			row.add_child(lbl)

			var b_light := Button.new()
			b_light.name = "PlaylistAddLight_" + mid
			b_light.text = "+ " + SquadronState.get_faction_side_short(th_era, "alliance")
			b_light.custom_minimum_size = Vector2(88 if is_mob_ui else 104, 30 if is_mob_ui else 32)
			b_light.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
			b_light.focus_mode = Control.FOCUS_ALL
			SwUiTheme.style_button(b_light, false, false)
			b_light.add_theme_color_override("font_color", Color(0.45, 0.88, 1.0))
			var cap_mid_l: String = mid
			b_light.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.5)
				SquadronState.add_playlist_entry(cap_mid_l, "alliance")
				_refresh_playlist_screen_ui()
			)
			row.add_child(b_light)

			var b_dark := Button.new()
			b_dark.name = "PlaylistAddDark_" + mid
			b_dark.text = "+ " + SquadronState.get_faction_side_short(th_era, "empire")
			b_dark.custom_minimum_size = Vector2(88 if is_mob_ui else 104, 30 if is_mob_ui else 32)
			b_dark.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
			b_dark.focus_mode = Control.FOCUS_ALL
			SwUiTheme.style_button(b_dark, false, false)
			b_dark.add_theme_color_override("font_color", Color(1.0, 0.48, 0.42))
			var cap_mid_d: String = mid
			b_dark.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.5)
				SquadronState.add_playlist_entry(cap_mid_d, "empire")
				_refresh_playlist_screen_ui()
			)
			row.add_child(b_dark)

	var entries: Array[Dictionary] = SquadronState.custom_playlist_entries
	if _playlist_queue_hdr != null:
		_playlist_queue_hdr.text = "BATTLE QUEUE (%d BATTLES)  -  CLICK SIDE TO SWITCH" % entries.size()
	if _playlist_queue_list != null:
		for ch in _playlist_queue_list.get_children():
			ch.queue_free()
		if entries.is_empty():
			var empty_l := Label.new()
			empty_l.text = "Queue is empty.\nClick + REPUBLIC / + CIS / + REBELLION / + EMPIRE on the left to add battles.\nYou can add the same battle multiple times on either side!"
			empty_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			empty_l.add_theme_font_size_override("font_size", 12)
			empty_l.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
			_playlist_queue_list.add_child(empty_l)
		else:
			for qi in range(entries.size()):
				var ent: Dictionary = entries[qi]
				var q_mid: String = str(ent.get("map_id", ""))
				var q_fac: String = str(ent.get("faction", "alliance"))
				var q_th: Dictionary = ShipCatalog.get_theater(q_mid)
				var q_era: String = str(q_th.get("era", "gcw"))
				var q_name: String = str(q_th.get("name", q_mid)).split(":")[0].strip_edges().to_upper()

				var qrow := HBoxContainer.new()
				qrow.add_theme_constant_override("separation", 4)
				_playlist_queue_list.add_child(qrow)

				var qlbl := Label.new()
				qlbl.text = "#%d  %s" % [qi + 1, q_name]
				qlbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				qlbl.clip_text = true
				qlbl.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
				qlbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
				qrow.add_child(qlbl)

				var side_btn := Button.new()
				side_btn.name = "PlaylistSideBtn_%d" % qi
				side_btn.text = SquadronState.get_faction_side_short(q_era, q_fac)
				side_btn.custom_minimum_size = Vector2(82 if is_mob_ui else 96, 28 if is_mob_ui else 30)
				side_btn.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
				side_btn.focus_mode = Control.FOCUS_ALL
				SwUiTheme.style_button(side_btn, q_fac == "empire", false)
				side_btn.add_theme_color_override("font_color", Color(1.0, 0.48, 0.42) if q_fac == "empire" else Color(0.45, 0.88, 1.0))
				var cap_qi_s: int = qi
				side_btn.pressed.connect(func():
					FlightAudio.play_sfx("ui_switch", -10.5)
					SquadronState.toggle_playlist_entry_faction(cap_qi_s)
					_refresh_playlist_screen_ui()
				)
				qrow.add_child(side_btn)

				var up_btn := Button.new()
				up_btn.text = "^"
				up_btn.custom_minimum_size = Vector2(28, 28)
				up_btn.disabled = (qi == 0)
				SwUiTheme.style_button(up_btn, false, false)
				var cap_qi_u: int = qi
				up_btn.pressed.connect(func():
					SquadronState.move_playlist_entry(cap_qi_u, -1)
					_refresh_playlist_screen_ui()
				)
				qrow.add_child(up_btn)

				var dn_btn := Button.new()
				dn_btn.text = "v"
				dn_btn.custom_minimum_size = Vector2(28, 28)
				dn_btn.disabled = (qi == entries.size() - 1)
				SwUiTheme.style_button(dn_btn, false, false)
				var cap_qi_d: int = qi
				dn_btn.pressed.connect(func():
					SquadronState.move_playlist_entry(cap_qi_d, 1)
					_refresh_playlist_screen_ui()
				)
				qrow.add_child(dn_btn)

				var dup_btn := Button.new()
				dup_btn.text = "+2"
				dup_btn.tooltip_text = "Duplicate entry"
				dup_btn.custom_minimum_size = Vector2(32, 28)
				SwUiTheme.style_button(dup_btn, false, false)
				var cap_qi_dup: int = qi
				dup_btn.pressed.connect(func():
					FlightAudio.play_sfx("ui_click", -10.5)
					SquadronState.duplicate_playlist_entry(cap_qi_dup)
					_refresh_playlist_screen_ui()
				)
				qrow.add_child(dup_btn)

				var rm_btn := Button.new()
				rm_btn.text = "X"
				rm_btn.custom_minimum_size = Vector2(28, 28)
				SwUiTheme.style_button(rm_btn, false, false)
				rm_btn.add_theme_color_override("font_color", SwUiTheme.ALERT_RED)
				var cap_qi_r: int = qi
				rm_btn.pressed.connect(func():
					FlightAudio.play_sfx("ui_click", -10.5)
					SquadronState.remove_playlist_entry(cap_qi_r)
					_refresh_playlist_screen_ui()
				)
				qrow.add_child(rm_btn)

	var has_entries: bool = not entries.is_empty()
	if _playlist_launch_btn != null:
		_playlist_launch_btn.disabled = not has_entries
		_playlist_launch_btn.text = "CHOOSE SHIP & LAUNCH (%d)" % entries.size()
	if _playlist_quick_btn != null:
		_playlist_quick_btn.disabled = not has_entries
	_apply_controller_focus_rings_recursive(_playlist_screen)

func _build_level_screen(is_mob_ui: bool) -> void:
	_level_screen = Control.new()
	_level_screen.name = "LevelSelectScreen"
	_level_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_level_screen.visible = false
	_ui_panel.add_child(_level_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 16 if is_mob_ui else 64)
	frame.add_theme_constant_override("margin_right", 16 if is_mob_ui else 64)
	frame.add_theme_constant_override("margin_top", 56 if is_mob_ui else 76)
	frame.add_theme_constant_override("margin_bottom", 12 if is_mob_ui else 24)
	_level_screen.add_child(frame)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 8 if is_mob_ui else 12)
	frame.add_child(vb)

	# Header Row: Mode Title + Level Counter
	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 12)
	vb.add_child(hdr_row)
	_level_mode_lbl = Label.new()
	_level_mode_lbl.text = "BATTLE  |  SELECT THEATER"
	_level_mode_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_level_mode_lbl.add_theme_font_size_override("font_size", 14 if is_mob_ui else 16)
	_level_mode_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	hdr_row.add_child(_level_mode_lbl)
	_level_counter_lbl = Label.new()
	_level_counter_lbl.text = "01 / 26"
	_level_counter_lbl.add_theme_font_size_override("font_size", 13 if is_mob_ui else 15)
	_level_counter_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	hdr_row.add_child(_level_counter_lbl)

	# Central Hero Level Carousel Row:  <  [ LARGE LEVEL PREVIEW CARD ]  >
	var hero_row := HBoxContainer.new()
	hero_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hero_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	hero_row.size_flags_stretch_ratio = 2.6
	hero_row.add_theme_constant_override("separation", 10 if is_mob_ui else 18)
	vb.add_child(hero_row)

	_battle_prev_btn = Button.new()
	_battle_prev_btn.name = "BattlePrevButton"
	_battle_prev_btn.text = "<"
	_battle_prev_btn.custom_minimum_size = Vector2(48 if is_mob_ui else 68, 0)
	_battle_prev_btn.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_battle_prev_btn.add_theme_font_size_override("font_size", 24 if is_mob_ui else 32)
	_battle_prev_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_battle_prev_btn, false, false)
	_battle_prev_btn.pressed.connect(func():
		_step_battle_map(-1, "LevelHeroCardBtn")
	)
	hero_row.add_child(_battle_prev_btn)

	# Large Central Clickable Level Card
	_level_card_btn = Button.new()
	_level_card_btn.name = "LevelHeroCardBtn"
	_level_card_btn.text = ""
	_level_card_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_level_card_btn.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_level_card_btn.custom_minimum_size = Vector2(0, 180 if is_mob_ui else 320)
	_level_card_btn.focus_mode = Control.FOCUS_ALL
	var card_n := SwUiTheme.make_button_style(Color(0.03, 0.04, 0.06, 0.92), Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.55), 0, 2, 3, 0)
	card_n.content_margin_left = 3; card_n.content_margin_right = 3; card_n.content_margin_top = 3; card_n.content_margin_bottom = 3
	var card_f := SwUiTheme.make_button_style(Color(0.05, 0.06, 0.08, 0.95), SwUiTheme.AMBER_SOFT, 6, 3, 3, 0)
	card_f.content_margin_left = 3; card_f.content_margin_right = 3; card_f.content_margin_top = 3; card_f.content_margin_bottom = 3
	_level_card_btn.add_theme_stylebox_override("normal", card_n)
	_level_card_btn.add_theme_stylebox_override("hover", card_f)
	_level_card_btn.add_theme_stylebox_override("pressed", card_f)
	_level_card_btn.add_theme_stylebox_override("focus", card_f)
	_level_card_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_set_menu_screen("faction")
	)
	hero_row.add_child(_level_card_btn)

	var card_inner := Control.new()
	card_inner.set_anchors_preset(Control.PRESET_FULL_RECT)
	card_inner.offset_left = 3; card_inner.offset_right = -3; card_inner.offset_top = 3; card_inner.offset_bottom = -3
	card_inner.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_level_card_btn.add_child(card_inner)

	_level_card_tex = TextureRect.new()
	_level_card_tex.set_anchors_preset(Control.PRESET_FULL_RECT)
	_level_card_tex.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_level_card_tex.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_level_card_tex.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	_level_card_tex.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card_inner.add_child(_level_card_tex)

	# Bottom info scrim band on central level preview card
	var card_scrim := PanelContainer.new()
	card_scrim.anchor_left = 0.0
	card_scrim.anchor_right = 1.0
	card_scrim.anchor_top = 1.0
	card_scrim.anchor_bottom = 1.0
	card_scrim.offset_top = -78 if is_mob_ui else -96
	card_scrim.offset_bottom = 0
	card_scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var cs_sb := StyleBoxFlat.new()
	cs_sb.bg_color = Color(0.016, 0.020, 0.028, 0.84)
	cs_sb.border_color = SwUiTheme.AMBER_ACCENT
	cs_sb.border_width_left = 4
	cs_sb.content_margin_left = 18
	cs_sb.content_margin_right = 18
	cs_sb.content_margin_top = 10
	cs_sb.content_margin_bottom = 10
	card_scrim.add_theme_stylebox_override("panel", cs_sb)
	card_inner.add_child(card_scrim)

	var cs_row := HBoxContainer.new()
	cs_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cs_row.add_theme_constant_override("separation", 12)
	card_scrim.add_child(cs_row)
	var cs_left := VBoxContainer.new()
	cs_left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cs_left.alignment = BoxContainer.ALIGNMENT_CENTER
	cs_left.mouse_filter = Control.MOUSE_FILTER_IGNORE
	cs_left.add_theme_constant_override("separation", 2)
	cs_row.add_child(cs_left)

	_level_era_lbl = Label.new()
	_level_era_lbl.text = "GALACTIC CIVIL WAR"
	_level_era_lbl.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	_level_era_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_ACCENT)
	cs_left.add_child(_level_era_lbl)

	_level_title_lbl = Label.new()
	_level_title_lbl.text = "BATTLE OF HOTH"
	_level_title_lbl.add_theme_font_size_override("font_size", 18 if is_mob_ui else 26)
	_level_title_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	_level_title_lbl.clip_text = true
	cs_left.add_child(_level_title_lbl)

	_level_year_lbl = Label.new()
	_level_year_lbl.text = "3 ABY  |  Episode V: The Empire Strikes Back"
	_level_year_lbl.add_theme_font_size_override("font_size", 11 if is_mob_ui else 13)
	_level_year_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	cs_left.add_child(_level_year_lbl)

	var cta_lbl := Label.new()
	cta_lbl.text = "SELECT SIDE  >"
	cta_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	cta_lbl.add_theme_font_size_override("font_size", 13 if is_mob_ui else 15)
	cta_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	cs_row.add_child(cta_lbl)

	_battle_next_btn = Button.new()
	_battle_next_btn.name = "BattleNextButton"
	_battle_next_btn.text = ">"
	_battle_next_btn.custom_minimum_size = Vector2(48 if is_mob_ui else 68, 0)
	_battle_next_btn.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_battle_next_btn.add_theme_font_size_override("font_size", 24 if is_mob_ui else 32)
	_battle_next_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_battle_next_btn, false, false)
	_battle_next_btn.pressed.connect(func():
		_step_battle_map(1, "LevelHeroCardBtn")
	)
	hero_row.add_child(_battle_next_btn)

	# Chronological Timeline Projection directly underneath the central Level preview!
	var tl_frame := PanelContainer.new()
	var tfs := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.86, 0, 0, 2)
	tfs.content_margin_left = 6; tfs.content_margin_right = 6; tfs.content_margin_top = 4; tfs.content_margin_bottom = 4
	tl_frame.add_theme_stylebox_override("panel", tfs)
	vb.add_child(tl_frame)

	_battle_timeline_bar = _ChronoTimelineBar.new()
	_battle_timeline_bar.name = "BattleTimelineBar"
	_battle_timeline_bar.focus_mode = Control.FOCUS_ALL
	_battle_timeline_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_battle_timeline_bar.custom_minimum_size = Vector2(0, 68 if is_mob_ui else 82)
	_battle_timeline_bar.selected_idx = _selected_battle_idx
	_battle_timeline_bar.theaters = ShipCatalog.THEATERS
	_battle_timeline_bar.focus_entered.connect(func(): _battle_timeline_bar.queue_redraw())
	_battle_timeline_bar.focus_exited.connect(func(): _battle_timeline_bar.queue_redraw())
	_battle_timeline_bar.battle_picked.connect(func(idx: int):
		_pending_focus_name = "BattleTimelineBar"
		FlightAudio.play_sfx("ui_switch", -10.0)
		_select_battle_index(idx)
	)
	tl_frame.add_child(_battle_timeline_bar)

	_level_mp_bar = null
	_level_mp_rooms_box = null

	# Bottom Action Row: Back | Galaxy Map (Explorer) | Choose Faction >
	var act_row := HBoxContainer.new()
	act_row.add_theme_constant_override("separation", 12)
	vb.add_child(act_row)

	var back_b := Button.new()
	back_b.name = "LevelBackBtn"
	back_b.text = "< HOME"
	back_b.custom_minimum_size = Vector2(120 if is_mob_ui else 150, 42 if is_mob_ui else 46)
	back_b.add_theme_font_size_override("font_size", 13)
	back_b.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(back_b, false, false)
	back_b.pressed.connect(func():
		_go_back_menu()
	)
	act_row.add_child(back_b)

	_level_explorer_map_btn = Button.new()
	_level_explorer_map_btn.name = "LevelGalaxyMapBtn"
	_level_explorer_map_btn.text = "OPEN GALAXY MAP (%d)" % ShipCatalog.GALAXY_PLANETS.size()
	_level_explorer_map_btn.custom_minimum_size = Vector2(180 if is_mob_ui else 230, 42 if is_mob_ui else 46)
	_level_explorer_map_btn.add_theme_font_size_override("font_size", 12 if is_mob_ui else 13)
	_level_explorer_map_btn.focus_mode = Control.FOCUS_ALL
	_level_explorer_map_btn.visible = false
	SwUiTheme.style_button(_level_explorer_map_btn, false, false)
	_level_explorer_map_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -9.5)
		_open_galaxy_map()
	)
	act_row.add_child(_level_explorer_map_btn)

	var sp := Control.new()
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	act_row.add_child(sp)

	if not is_mob_ui:
		var hint_l := Label.new()
		hint_l.text = "STICK / D-PAD LEFT-RIGHT: LEVEL   |   A / ENTER: CHOOSE SIDE   |   B: BACK"
		hint_l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		hint_l.add_theme_font_size_override("font_size", 10)
		hint_l.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		act_row.add_child(hint_l)

	var sp2 := Control.new()
	sp2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	act_row.add_child(sp2)

	_level_continue_btn = Button.new()
	_level_continue_btn.name = "LevelContinueBtn"
	_level_continue_btn.text = "CHOOSE SIDE  >"
	_level_continue_btn.custom_minimum_size = Vector2(180 if is_mob_ui else 240, 42 if is_mob_ui else 46)
	_level_continue_btn.add_theme_font_size_override("font_size", 14 if is_mob_ui else 15)
	_level_continue_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_level_continue_btn, false, true)
	_level_continue_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_set_menu_screen("faction")
	)
	act_row.add_child(_level_continue_btn)

func _refresh_level_screen_ui() -> void:
	if ShipCatalog.THEATERS.is_empty():
		return
	_selected_battle_idx = clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)
	var th: Dictionary = ShipCatalog.THEATERS[_selected_battle_idx]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th.get("era", "gcw"))
	if _level_mode_lbl != null:
		match _flow_mode:
			"explorer":
				_level_mode_lbl.text = "EXPLORER  |  SELECT WORLD  (ENDLESS FREE FLIGHT)"
			"multiplayer":
				_level_mode_lbl.text = "MULTIPLAYER 6v6  |  SELECT STARTING THEATER"
			_:
				_level_mode_lbl.text = "BATTLE  |  SELECT THEATER"
	if _level_counter_lbl != null:
		_level_counter_lbl.text = "%02d / %02d" % [_selected_battle_idx + 1, ShipCatalog.THEATERS.size()]
	if _level_title_lbl != null:
		_level_title_lbl.text = str(th.get("name", "")).to_upper()
	if _level_era_lbl != null:
		_level_era_lbl.text = str(th.get("era_label", "GALACTIC CIVIL WAR")).to_upper()
	if _level_year_lbl != null:
		_level_year_lbl.text = "%s  |  %s" % [str(th.get("year_label", "0 BBY")), str(th.get("timeline_label", ""))]
	if _level_card_tex != null:
		var cpath: String = str(th.get("card", ""))
		_level_card_tex.texture = CinemaFX._load_tex(cpath)
	if _battle_timeline_bar != null:
		_battle_timeline_bar.selected_idx = _selected_battle_idx
		_battle_timeline_bar.theaters = ShipCatalog.THEATERS
		_battle_timeline_bar.queue_redraw()
	if _level_explorer_map_btn != null:
		_level_explorer_map_btn.visible = (_flow_mode == "explorer")

func _build_mp_screen(is_mob_ui: bool) -> void:
	_mp_screen = Control.new()
	_mp_screen.name = "MultiplayerServerScreen"
	_mp_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_mp_screen.visible = false
	_ui_panel.add_child(_mp_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 18 if is_mob_ui else 86)
	frame.add_theme_constant_override("margin_right", 18 if is_mob_ui else 86)
	frame.add_theme_constant_override("margin_top", 58 if is_mob_ui else 84)
	frame.add_theme_constant_override("margin_bottom", 16 if is_mob_ui else 34)
	_mp_screen.add_child(frame)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 10 if is_mob_ui else 16)
	frame.add_child(vb)

	# Header + Callsign + Refresh bar
	var top_bar := PanelContainer.new()
	var tbs := SwUiTheme.make_panel_style(SwUiTheme.ALERT_RED, 0.86, 0, 0, 2)
	tbs.border_color = SwUiTheme.ALERT_RED
	tbs.border_width_left = 3
	tbs.content_margin_left = 14
	tbs.content_margin_right = 14
	tbs.content_margin_top = 8
	tbs.content_margin_bottom = 8
	top_bar.add_theme_stylebox_override("panel", tbs)
	vb.add_child(top_bar)

	var top_row := HBoxContainer.new()
	top_row.add_theme_constant_override("separation", 12)
	top_bar.add_child(top_row)

	_mp_header_lbl = Label.new()
	_mp_header_lbl.text = "MULTIPLAYER 6v6  |  CLOUDFLARE SERVERS (2)"
	_mp_header_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_mp_header_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_mp_header_lbl.add_theme_font_size_override("font_size", 14 if is_mob_ui else 17)
	_mp_header_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	top_row.add_child(_mp_header_lbl)

	var cs_lbl := Label.new()
	cs_lbl.text = "CALLSIGN:"
	cs_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	cs_lbl.add_theme_font_size_override("font_size", 11)
	cs_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	top_row.add_child(cs_lbl)

	_mp_callsign_edit = LineEdit.new()
	_mp_callsign_edit.name = "MpCallsignEdit"
	_mp_callsign_edit.text = SquadronState.mp_callsign
	_mp_callsign_edit.max_length = 18
	_mp_callsign_edit.custom_minimum_size = Vector2(128 if is_mob_ui else 160, 32)
	_mp_callsign_edit.text_changed.connect(func(nt: String):
		var clean_n: String = nt.strip_edges().left(18)
		SquadronState.mp_callsign = clean_n if not clean_n.is_empty() else "Pilot-42"
		SquadronState.save_settings()
	)
	top_row.add_child(_mp_callsign_edit)

	_mp_refresh_btn = Button.new()
	_mp_refresh_btn.name = "MpRefreshBtn"
	_mp_refresh_btn.text = "REFRESH"
	_mp_refresh_btn.custom_minimum_size = Vector2(96, 32)
	_mp_refresh_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_mp_refresh_btn, false, false)
	_mp_refresh_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_refresh_mp_servers_live()
	)
	top_row.add_child(_mp_refresh_btn)

	# STRICTLY ONLY THE 2 DEDICATED CLOUDFLARE 6v6 SERVERS (cw-main & gcw-main)
	var srv_row := HBoxContainer.new()
	srv_row.name = "CloudflareServersRow"
	srv_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	srv_row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	srv_row.add_theme_constant_override("separation", 14 if is_mob_ui else 28)
	vb.add_child(srv_row)

	_mp_server_cards.clear()
	for spec in NetClient.CLOUDFLARE_SERVERS:
		var rid: String = str(spec["id"])
		var card := _FactionCardButton.new()
		card.name = "MpServerBtn_%s" % rid
		card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		card.size_flags_vertical = Control.SIZE_EXPAND_FILL
		var cap_rid: String = rid
		card.pressed.connect(func():
			_select_mp_cloudflare_server(cap_rid)
		)
		srv_row.add_child(card)
		_mp_server_cards[rid] = card

	var cw_c: Control = _mp_server_cards.get("cw-main", null) as Control
	var gcw_c: Control = _mp_server_cards.get("gcw-main", null) as Control
	if cw_c != null and gcw_c != null:
		cw_c.focus_neighbor_right = cw_c.get_path_to(gcw_c)
		cw_c.focus_neighbor_left = cw_c.get_path_to(gcw_c)
		gcw_c.focus_neighbor_left = gcw_c.get_path_to(cw_c)
		gcw_c.focus_neighbor_right = gcw_c.get_path_to(cw_c)

	# Status + Bottom Navigation Row
	_mp_status_lbl = Label.new()
	_mp_status_lbl.name = "MpServerStatusLabel"
	_mp_status_lbl.text = "Checking Cloudflare servers (%s)..." % SquadronState.mp_server_url
	_mp_status_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_mp_status_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_mp_status_lbl.add_theme_font_size_override("font_size", 11 if is_mob_ui else 12)
	_mp_status_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	vb.add_child(_mp_status_lbl)

	var bot_row := HBoxContainer.new()
	bot_row.add_theme_constant_override("separation", 12)
	vb.add_child(bot_row)

	var back_m := Button.new()
	back_m.name = "MpBackBtn"
	back_m.text = "< HOME"
	back_m.custom_minimum_size = Vector2(130, 40)
	back_m.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(back_m, false, false)
	back_m.pressed.connect(func(): _go_back_menu())
	bot_row.add_child(back_m)

	var hint_m := Label.new()
	hint_m.text = "LEFT / RIGHT: PICK SERVER   |   A / ENTER: SELECT SIDE   |   Y: REFRESH   |   B: HOME"
	hint_m.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint_m.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint_m.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hint_m.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	hint_m.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	bot_row.add_child(hint_m)

func _refresh_mp_servers_live() -> void:
	if _mp_status_lbl != null:
		_mp_status_lbl.text = "Checking Cloudflare servers (%s)..." % SquadronState.mp_server_url
		_mp_status_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	NetClient.fetch_servers()

func _refresh_mp_screen_ui() -> void:
	if _mp_callsign_edit != null and _mp_callsign_edit.text != SquadronState.mp_callsign:
		_mp_callsign_edit.text = SquadronState.mp_callsign
	for spec in NetClient.CLOUDFLARE_SERVERS:
		var rid: String = str(spec["id"])
		var card: _FactionCardButton = _mp_server_cards.get(rid, null) as _FactionCardButton
		if card == null:
			continue
		var info: Dictionary = NetClient.get_server_info(rid)
		var is_on: bool = bool(info.get("online", false))
		var cur_mid: String = NetClient.normalize_map_id(str(info.get("mapId", spec["default_map"])))
		var th: Dictionary = ShipCatalog.get_theater(cur_mid)
		var map_title: String = str(th.get("name", cur_mid)).split(":")[0].strip_edges().to_upper()
		var card_path: String = str(th.get("card", spec["card"]))
		var card_tex: Texture2D = CinemaFX._load_tex(card_path)
		var p_cnt: int = int(info.get("players", 0))
		var a_cnt: int = int(info.get("allianceCount", 0))
		var e_cnt: int = int(info.get("empireCount", 0))
		var a_lbl: String = str(spec["allianceLabel"])
		var e_lbl: String = str(spec["empireLabel"])
		var state_txt: String = ("ONLINE  |  %d / 12 PILOTS" % p_cnt) if is_on else "CLOUDFLARE SERVER  |  OFFLINE"
		var detail_txt: String = "%s %d/6  VS  %s %d/6   |   MAP: %s" % [a_lbl, a_cnt, e_lbl, e_cnt, map_title]
		var crest_id: String = "republic" if rid == "cw-main" else "rebel"
		var accent_col: Color = SwUiTheme.AMBER_ACCENT if rid == "cw-main" else SwUiTheme.ALERT_RED
		card.setup_faction(str(spec["name"]), crest_id, state_txt, detail_txt, accent_col, card_tex)

func _select_mp_cloudflare_server(room_id: String) -> void:
	if not NetClient.is_valid_room_id(room_id):
		return
	FlightAudio.play_sfx("ui_confirm", -9.0)
	_flow_mode = "multiplayer"
	SquadronState.mp_room_id = room_id
	SquadronState.mp_rotating_mode = true
	SquadronState.mp_online_match = true
	SquadronState.explorer_mode = false
	var info: Dictionary = NetClient.get_server_info(room_id)
	var sp: Dictionary = NetClient.get_server_spec(room_id)
	var mid: String = NetClient.normalize_map_id(str(info.get("mapId", sp["default_map"])))
	var th_idx: int = ShipCatalog.get_theater_index(mid)
	_selected_battle_idx = th_idx
	var th: Dictionary = ShipCatalog.THEATERS[clampi(th_idx, 0, ShipCatalog.THEATERS.size() - 1)]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(sp["era"])
	SquadronState.mp_playlist_era = str(sp["era"])
	SquadronState.save_settings()
	_set_menu_screen("faction")

func _build_faction_screen(is_mob_ui: bool) -> void:
	_faction_screen = Control.new()
	_faction_screen.name = "FactionSelectScreen"
	_faction_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_faction_screen.visible = false
	_ui_panel.add_child(_faction_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 18 if is_mob_ui else 86)
	frame.add_theme_constant_override("margin_right", 18 if is_mob_ui else 86)
	frame.add_theme_constant_override("margin_top", 60 if is_mob_ui else 88)
	frame.add_theme_constant_override("margin_bottom", 18 if is_mob_ui else 42)
	_faction_screen.add_child(frame)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 12 if is_mob_ui else 20)
	frame.add_child(vb)

	_faction_header_lbl = Label.new()
	_faction_header_lbl.text = "CHOOSE YOUR SIDE"
	_faction_header_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_faction_header_lbl.add_theme_font_size_override("font_size", 16 if is_mob_ui else 22)
	_faction_header_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	vb.add_child(_faction_header_lbl)

	# Two HUGE side-by-side faction tiles
	var row := HBoxContainer.new()
	row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.size_flags_vertical = Control.SIZE_EXPAND_FILL
	row.add_theme_constant_override("separation", 14 if is_mob_ui else 28)
	vb.add_child(row)

	_faction_ally_card = _FactionCardButton.new()
	_faction_ally_card.name = "BattleAllyFactionBtn"
	_faction_ally_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_faction_ally_card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_faction_ally_card.pressed.connect(func():
		_choose_faction_and_enter_hangar("alliance")
	)
	row.add_child(_faction_ally_card)

	_faction_emp_card = _FactionCardButton.new()
	_faction_emp_card.name = "BattleEmpireFactionBtn"
	_faction_emp_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_faction_emp_card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_faction_emp_card.pressed.connect(func():
		_choose_faction_and_enter_hangar("empire")
	)
	row.add_child(_faction_emp_card)

	_faction_ally_card.focus_neighbor_right = _faction_ally_card.get_path_to(_faction_emp_card)
	_faction_ally_card.focus_neighbor_left = _faction_ally_card.get_path_to(_faction_emp_card)
	_faction_emp_card.focus_neighbor_left = _faction_emp_card.get_path_to(_faction_ally_card)
	_faction_emp_card.focus_neighbor_right = _faction_emp_card.get_path_to(_faction_ally_card)

	var bot_row := HBoxContainer.new()
	bot_row.add_theme_constant_override("separation", 12)
	vb.add_child(bot_row)

	_faction_back_btn = Button.new()
	_faction_back_btn.name = "FactionBackBtn"
	_faction_back_btn.text = "< LEVELS"
	_faction_back_btn.custom_minimum_size = Vector2(130, 40)
	_faction_back_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_faction_back_btn, false, false)
	_faction_back_btn.pressed.connect(func(): _go_back_menu())
	bot_row.add_child(_faction_back_btn)

	var hint_f := Label.new()
	hint_f.text = "LEFT / RIGHT: PICK FACTION   |   A / ENTER: ENTER HANGAR   |   B: BACK"
	hint_f.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint_f.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint_f.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hint_f.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	hint_f.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	bot_row.add_child(hint_f)

func _refresh_faction_screen_ui() -> void:
	if ShipCatalog.THEATERS.is_empty():
		return
	var th: Dictionary = ShipCatalog.THEATERS[clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)]
	var era_s: String = str(th.get("era", "gcw"))
	var ally_name: String = str(th.get("ally_faction_name", "REBEL ALLIANCE"))
	var emp_name: String = str(th.get("enemy_faction_name", "GALACTIC EMPIRE"))
	var ally_pool: Array = th.get("ally_ships", [str(th.get("ship", "xwing"))])
	var emp_pool: Array = th.get("enemy_ships", [str(th.get("enemy_ship", "tie_fighter"))])
	var ally_names: Array[String] = []
	for sid in ally_pool:
		ally_names.append(_short_ship_label(str(sid)))
	var emp_names: Array[String] = []
	for sid in emp_pool:
		emp_names.append(_short_ship_label(str(sid)))
	var card_tex: Texture2D = CinemaFX._load_tex(str(th.get("card", "")))
	if _faction_back_btn != null:
		_faction_back_btn.text = "< SERVERS" if _flow_mode == "multiplayer" else "< LEVELS"
	if _faction_header_lbl != null:
		if _flow_mode == "multiplayer":
			var sp_mp: Dictionary = NetClient.get_server_spec(SquadronState.mp_room_id)
			_faction_header_lbl.text = "%s  |  CHOOSE YOUR SIDE" % str(sp_mp["name"])
		else:
			_faction_header_lbl.text = "%s  (%s)  |  CHOOSE YOUR SIDE" % [str(th.get("name", "")).to_upper(), str(th.get("year_label", ""))]
	var ally_crest: String = "republic" if era_s == "clone_wars" or era_s == "old_republic" else ("resistance" if era_s == "sequel" else "rebel")
	var emp_crest: String = "cis" if era_s == "clone_wars" else ("sith" if era_s == "old_republic" else ("first_order" if era_s == "sequel" else "empire"))
	if _faction_ally_card != null:
		_faction_ally_card.setup_faction(ally_name, ally_crest, "%d PLAYABLE CRAFT" % ally_pool.size(), "  |  ".join(ally_names), SwUiTheme.AMBER_ACCENT, card_tex)
	if _faction_emp_card != null:
		_faction_emp_card.setup_faction(emp_name, emp_crest, "%d PLAYABLE CRAFT" % emp_pool.size(), "  |  ".join(emp_names), SwUiTheme.ALERT_RED, card_tex)

func _choose_faction_and_enter_hangar(faction_id: String) -> void:
	FlightAudio.play_sfx("ui_confirm", -9.0)
	SquadronState.selected_faction = faction_id
	var th: Dictionary = ShipCatalog.THEATERS[clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th.get("era", "gcw"))
	var pool: Array = th.get("enemy_ships" if faction_id == "empire" else "ally_ships", [str(th.get("ship", "xwing"))])
	if not (SquadronState.selected_ship_id in pool) and not pool.is_empty():
		_set_showcase_ship(str(pool[0]))
	else:
		_ensure_hangar_matches_selection()
		_refresh_hangar_layout()
	if SquadronState.splitscreen_enabled:
		var p2_sid: String = _validate_p2_ship_for_theater()
		_set_showcase_ship_p2(p2_sid)
	SquadronState.save_settings()
	_set_menu_screen("hangar")

func _build_hangar_screen(is_mob_ui: bool) -> void:
	_hangar_screen = Control.new()
	_hangar_screen.name = "HangarScreen"
	_hangar_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_hangar_screen.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hangar_screen.visible = false
	_ui_panel.add_child(_hangar_screen)

	# Top-center subtle mission/faction badge leaving entire 3D Hangar & ship unobstructed
	var top_pill := PanelContainer.new()
	top_pill.anchor_left = 0.5
	top_pill.anchor_right = 0.5
	top_pill.anchor_top = 0.0
	top_pill.anchor_bottom = 0.0
	top_pill.offset_left = -220 if is_mob_ui else -270
	top_pill.offset_right = 220 if is_mob_ui else 270
	top_pill.offset_top = 56 if is_mob_ui else 16
	top_pill.offset_bottom = 86 if is_mob_ui else 54
	top_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var tps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.72, 0, 0, 2)
	tps.content_margin_left = 14; tps.content_margin_right = 14; tps.content_margin_top = 4; tps.content_margin_bottom = 4
	top_pill.add_theme_stylebox_override("panel", tps)
	_hangar_screen.add_child(top_pill)

	_hangar_header_lbl = Label.new()
	_hangar_header_lbl.text = "HOTH  |  REBEL ALLIANCE"
	_hangar_header_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_hangar_header_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_hangar_header_lbl.clip_text = true
	_hangar_header_lbl.add_theme_font_size_override("font_size", 11 if is_mob_ui else 13)
	_hangar_header_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	top_pill.add_child(_hangar_header_lbl)

	# Clean Bottom Ship Selector Dock (leaves bottom-right clear for HangarLaunchDock!)
	var ship_dock := PanelContainer.new()
	ship_dock.name = "HangarShipBar"
	ship_dock.anchor_left = 0.0
	ship_dock.anchor_right = 1.0
	ship_dock.anchor_top = 1.0
	ship_dock.anchor_bottom = 1.0
	ship_dock.offset_left = 14 if is_mob_ui else 28
	ship_dock.offset_right = -270 if is_mob_ui else -334
	ship_dock.offset_top = -124 if is_mob_ui else -134
	ship_dock.offset_bottom = -14 if is_mob_ui else -24
	var sds := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2)
	sds.border_color = SwUiTheme.AMBER_ACCENT
	sds.border_width_left = 3
	sds.content_margin_left = 12 if is_mob_ui else 16
	sds.content_margin_right = 12 if is_mob_ui else 16
	sds.content_margin_top = 8 if is_mob_ui else 10
	sds.content_margin_bottom = 8 if is_mob_ui else 10
	ship_dock.add_theme_stylebox_override("panel", sds)
	_hangar_screen.add_child(ship_dock)

	var sd_vb := VBoxContainer.new()
	sd_vb.add_theme_constant_override("separation", 5 if is_mob_ui else 6)
	ship_dock.add_child(sd_vb)

	# Row 1: <  [ Ship Name / Era / Index ]  >  [WINGS] [COCKPIT] [ALL SHIPS]
	var main_row := HBoxContainer.new()
	main_row.add_theme_constant_override("separation", 8 if is_mob_ui else 12)
	sd_vb.add_child(main_row)

	_hangar_ship_prev_btn = Button.new()
	_hangar_ship_prev_btn.name = "HangarShipPrevBtn"
	_hangar_ship_prev_btn.text = "<"
	_hangar_ship_prev_btn.custom_minimum_size = Vector2(44 if is_mob_ui else 52, 48 if is_mob_ui else 54)
	_hangar_ship_prev_btn.add_theme_font_size_override("font_size", 22)
	_hangar_ship_prev_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_hangar_ship_prev_btn, false, false)
	_hangar_ship_prev_btn.pressed.connect(func():
		_step_hangar_ship(-1)
	)
	main_row.add_child(_hangar_ship_prev_btn)

	var info_vb := VBoxContainer.new()
	info_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	info_vb.alignment = BoxContainer.ALIGNMENT_CENTER
	info_vb.add_theme_constant_override("separation", 1)
	main_row.add_child(info_vb)

	var name_row := HBoxContainer.new()
	name_row.add_theme_constant_override("separation", 10)
	info_vb.add_child(name_row)

	_hangar_ship_name_lbl = Label.new()
	_hangar_ship_name_lbl.text = "T-65B X-WING"
	_hangar_ship_name_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_hangar_ship_name_lbl.clip_text = true
	_hangar_ship_name_lbl.add_theme_font_size_override("font_size", 16 if is_mob_ui else 20)
	_hangar_ship_name_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	name_row.add_child(_hangar_ship_name_lbl)

	_hangar_ship_idx_lbl = Label.new()
	_hangar_ship_idx_lbl.text = "1 / 5"
	_hangar_ship_idx_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_hangar_ship_idx_lbl.add_theme_font_size_override("font_size", 12 if is_mob_ui else 13)
	_hangar_ship_idx_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	name_row.add_child(_hangar_ship_idx_lbl)

	_hangar_ship_meta_lbl = Label.new()
	_hangar_ship_meta_lbl.text = "STARFIGHTER  |  GALACTIC CIVIL WAR"
	_hangar_ship_meta_lbl.clip_text = true
	_hangar_ship_meta_lbl.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	_hangar_ship_meta_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	info_vb.add_child(_hangar_ship_meta_lbl)

	_hangar_ship_stats_lbl = Label.new()
	_hangar_ship_stats_lbl.text = "SPD 100%  |  HULL 100  |  SHIELD 100"
	_hangar_ship_stats_lbl.clip_text = true
	_hangar_ship_stats_lbl.add_theme_font_size_override("font_size", 10 if is_mob_ui else 11)
	_hangar_ship_stats_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	info_vb.add_child(_hangar_ship_stats_lbl)

	_hangar_ship_next_btn = Button.new()
	_hangar_ship_next_btn.name = "HangarShipNextBtn"
	_hangar_ship_next_btn.text = ">"
	_hangar_ship_next_btn.custom_minimum_size = Vector2(44 if is_mob_ui else 52, 48 if is_mob_ui else 54)
	_hangar_ship_next_btn.add_theme_font_size_override("font_size", 22)
	_hangar_ship_next_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_hangar_ship_next_btn, false, false)
	_hangar_ship_next_btn.pressed.connect(func():
		_step_hangar_ship(1)
	)
	main_row.add_child(_hangar_ship_next_btn)

	# Utility buttons (Wings Fold / Cockpit Preview / All Ships Explorer toggle)
	var util_vb := VBoxContainer.new()
	util_vb.add_theme_constant_override("separation", 4)
	main_row.add_child(util_vb)

	var u_top := HBoxContainer.new()
	u_top.add_theme_constant_override("separation", 6)
	util_vb.add_child(u_top)

	_hangar_wings_btn = Button.new()
	_hangar_wings_btn.name = "HangarWingsBtn"
	_hangar_wings_btn.custom_minimum_size = Vector2(106 if is_mob_ui else 138, 26)
	_hangar_wings_btn.add_theme_font_size_override("font_size", 10)
	_hangar_wings_btn.clip_text = true
	_hangar_wings_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_hangar_wings_btn, false, false)
	_hangar_wings_btn.pressed.connect(_toggle_hangar_wings)
	u_top.add_child(_hangar_wings_btn)

	_hangar_cockpit_btn = Button.new()
	_hangar_cockpit_btn.name = "HangarCockpitBtn"
	_hangar_cockpit_btn.custom_minimum_size = Vector2(86 if is_mob_ui else 108, 26)
	_hangar_cockpit_btn.add_theme_font_size_override("font_size", 10)
	_hangar_cockpit_btn.clip_text = true
	_hangar_cockpit_btn.focus_mode = Control.FOCUS_ALL
	_hangar_cockpit_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_toggle_hangar_cockpit()
	)
	u_top.add_child(_hangar_cockpit_btn)

	_hangar_all_ships_btn = Button.new()
	_hangar_all_ships_btn.name = "HangarAllShipsBtn"
	_hangar_all_ships_btn.text = "ROSTER: THEATER"
	_hangar_all_ships_btn.custom_minimum_size = Vector2(0, 24)
	_hangar_all_ships_btn.add_theme_font_size_override("font_size", 10)
	_hangar_all_ships_btn.focus_mode = Control.FOCUS_ALL
	_hangar_all_ships_btn.visible = false
	SwUiTheme.style_button(_hangar_all_ships_btn, false, false)
	_hangar_all_ships_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_hangar_show_all_ships = not _hangar_show_all_ships
		_refresh_hangar_screen_ui()
	)
	util_vb.add_child(_hangar_all_ships_btn)

	# Row 2: Desktop 1-Click 2P Local Splitscreen Toggle + P2 Ship Switcher + Controls Hint
	var sub_row := HBoxContainer.new()
	sub_row.add_theme_constant_override("separation", 10)
	sd_vb.add_child(sub_row)

	_hangar_split_btn = Button.new()
	_hangar_split_btn.name = "HangarSplitscreenBtn"
	_hangar_split_btn.text = "2P SPLIT: OFF"
	_hangar_split_btn.custom_minimum_size = Vector2(118, 24)
	_hangar_split_btn.add_theme_font_size_override("font_size", 10)
	_hangar_split_btn.focus_mode = Control.FOCUS_ALL
	_hangar_split_btn.visible = not is_mob_ui and not SquadronState.is_mobile_platform()
	SwUiTheme.style_button(_hangar_split_btn, false, false)
	_hangar_split_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -9.5)
		SquadronState.splitscreen_enabled = not SquadronState.splitscreen_enabled
		if SquadronState.splitscreen_enabled:
			var p2_def: String = _validate_p2_ship_for_theater(false)
			if SquadronState.splitscreen_mode != "versus" and SquadronState.selected_ship_id == "eta2_anakin" and _get_p2_ship_pool().has("eta2_obiwan"):
				SquadronState.p2_ship_id = "eta2_obiwan"
				p2_def = "eta2_obiwan"
			_set_showcase_ship_p2(p2_def)
		SquadronState.save_settings()
		_refresh_hangar_layout()
		_refresh_hangar_screen_ui()
	)
	sub_row.add_child(_hangar_split_btn)

	_hangar_p2_row = HBoxContainer.new()
	_hangar_p2_row.add_theme_constant_override("separation", 6)
	_hangar_p2_row.visible = false
	sub_row.add_child(_hangar_p2_row)

	var p2_prev := Button.new()
	p2_prev.text = "<"
	p2_prev.custom_minimum_size = Vector2(28, 24)
	SwUiTheme.style_button(p2_prev, false, false)
	p2_prev.pressed.connect(func(): _step_hangar_ship_p2(-1))
	_hangar_p2_row.add_child(p2_prev)

	_hangar_p2_lbl = Label.new()
	_hangar_p2_lbl.text = "P2: BTL-A4 Y-Wing"
	_hangar_p2_lbl.add_theme_font_size_override("font_size", 11)
	_hangar_p2_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	_hangar_p2_row.add_child(_hangar_p2_lbl)

	var p2_next := Button.new()
	p2_next.text = ">"
	p2_next.custom_minimum_size = Vector2(28, 24)
	SwUiTheme.style_button(p2_next, false, false)
	p2_next.pressed.connect(func(): _step_hangar_ship_p2(1))
	_hangar_p2_row.add_child(p2_next)

	var h_hint := Label.new()
	h_hint.text = "L-STICK / D-PAD: CHANGE SHIP   |   R-STICK / DRAG: ROTATE SHIP   |   Y: WINGS   |   A / START: DEPLOY"
	h_hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h_hint.clip_text = true
	h_hint.add_theme_font_size_override("font_size", 10)
	h_hint.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	sub_row.add_child(h_hint)

func _sync_hangar_ship_labels_only() -> void:
	var pool: Array = _get_active_hangar_ship_pool()
	var sid: String = SquadronState.selected_ship_id
	var s_idx: int = 0
	for i in range(pool.size()):
		if str(pool[i]) == sid:
			s_idx = i
			break
	var sp: Dictionary = ShipCatalog.get_ship(sid)
	if _hangar_ship_name_lbl != null:
		_hangar_ship_name_lbl.text = str(sp.get("name", sid)).to_upper()
	if _hangar_ship_idx_lbl != null:
		_hangar_ship_idx_lbl.text = "%d / %d" % [s_idx + 1, maxi(1, pool.size())]
	if _hangar_ship_meta_lbl != null:
		var era_txt: String = str(sp.get("era", "gcw")).replace("_", " ").to_upper()
		var role_txt: String = str(sp.get("role", "starfighter")).to_upper()
		_hangar_ship_meta_lbl.text = "%s  |  %s  |  CANON LENGTH %.1fm" % [role_txt, era_txt, float(sp.get("extent", 12.5))]
	if _hangar_ship_stats_lbl != null:
		var spd: int = int(round(float(sp.get("max_speed", 180.0))))
		var hull: int = int(round(float(sp.get("hp", 100.0))))
		var shd: int = int(round(float(sp.get("shield", 80.0))))
		_hangar_ship_stats_lbl.text = "TOP SPEED %d M/S   |   HULL %d   |   SHIELDS %d" % [spd, hull, shd]

func _refresh_hangar_screen_ui() -> void:
	var th: Dictionary = ShipCatalog.THEATERS[clampi(_selected_battle_idx, 0, ShipCatalog.THEATERS.size() - 1)]
	var is_emp: bool = (SquadronState.selected_faction == "empire")
	var fac_name: String = str(th.get("enemy_faction_name" if is_emp else "ally_faction_name", "EMPIRE" if is_emp else "ALLIANCE"))
	if _hangar_header_lbl != null:
		if _flow_mode == "multiplayer":
			var sp_h: Dictionary = NetClient.get_server_spec(SquadronState.mp_room_id)
			_hangar_header_lbl.text = "CLOUDFLARE 6v6  |  %s  |  %s" % [str(sp_h["name"]), fac_name.to_upper()]
		elif SquadronState.custom_playlist_active and not SquadronState.custom_playlist_entries.is_empty():
			var pl_tag: String = SquadronState.get_playlist_progress_text()
			_hangar_header_lbl.text = "%s  |  %s  |  %s" % [pl_tag, str(th.get("name", "")).to_upper(), fac_name.to_upper()]
		else:
			var mode_tag: String = "EXPLORER" if _flow_mode == "explorer" else "BATTLE"
			_hangar_header_lbl.text = "%s  |  %s  |  %s" % [mode_tag, str(th.get("name", "")).to_upper(), fac_name.to_upper()]

	var pool: Array = _get_active_hangar_ship_pool()
	var sid: String = SquadronState.selected_ship_id
	var s_idx: int = 0
	var found: bool = false
	for i in range(pool.size()):
		if str(pool[i]) == sid:
			s_idx = i
			found = true
			break
	if not found and not pool.is_empty():
		sid = str(pool[0])
		_set_showcase_ship(sid)
		s_idx = 0

	var sp: Dictionary = ShipCatalog.get_ship(sid)
	if _hangar_ship_name_lbl != null:
		_hangar_ship_name_lbl.text = str(sp.get("name", sid)).to_upper()
	if _hangar_ship_idx_lbl != null:
		_hangar_ship_idx_lbl.text = "%d / %d" % [s_idx + 1, maxi(1, pool.size())]
	if _hangar_ship_meta_lbl != null:
		var era_txt: String = str(sp.get("era", "gcw")).replace("_", " ").to_upper()
		var role_txt: String = str(sp.get("role", "starfighter")).to_upper()
		_hangar_ship_meta_lbl.text = "%s  |  %s  |  CANON LENGTH %.1fm" % [role_txt, era_txt, float(sp.get("extent", 12.5))]
	if _hangar_ship_stats_lbl != null:
		var spd: int = int(round(float(sp.get("max_speed", 180.0))))
		var hull: int = int(round(float(sp.get("hp", 100.0))))
		var shd: int = int(round(float(sp.get("shield", 80.0))))
		_hangar_ship_stats_lbl.text = "TOP SPEED %d M/S   |   HULL %d   |   SHIELDS %d" % [spd, hull, shd]
	if _hangar_all_ships_btn != null:
		_hangar_all_ships_btn.visible = (_flow_mode == "explorer")
		_hangar_all_ships_btn.text = ("ALL %d SHIPS" % ShipCatalog.SHIPS.size()) if _hangar_show_all_ships else "THEATER SHIPS"
		SwUiTheme.style_button(_hangar_all_ships_btn, _hangar_show_all_ships, false)
	if _hangar_split_btn != null:
		var allow_split_btn: bool = (_flow_mode != "multiplayer") and (not SquadronState.is_mobile_platform()) and (not SquadronState.mobile_preview_enabled)
		_hangar_split_btn.visible = allow_split_btn
		_hangar_split_btn.text = "2P SPLIT: ON" if SquadronState.splitscreen_enabled else "2P SPLIT: OFF"
		SwUiTheme.style_button(_hangar_split_btn, SquadronState.splitscreen_enabled, false)
	if _hangar_p2_row != null:
		_hangar_p2_row.visible = SquadronState.splitscreen_enabled and (_flow_mode != "multiplayer")
		if SquadronState.splitscreen_enabled and _hangar_p2_lbl != null:
			_hangar_p2_lbl.text = "P2: %s" % _short_ship_label(SquadronState.p2_ship_id)

	_sync_hangar_wings_btn()
	_sync_hangar_cockpit_btn()
	_sync_menu_bokeh_dof()

	# Configure primary Deploy button based on active mode
	var deploy_lbl: String = "DEPLOY 2P SPLITSCREEN" if SquadronState.splitscreen_enabled else "DEPLOY TO BATTLE"
	if SquadronState.custom_playlist_active and not SquadronState.custom_playlist_entries.is_empty():
		deploy_lbl = "DEPLOY [%d/%d]" % [SquadronState.custom_playlist_index + 1, SquadronState.custom_playlist_entries.size()]
	elif _flow_mode == "explorer":
		deploy_lbl = "LAUNCH EXPLORER"
	elif _flow_mode == "multiplayer":
		deploy_lbl = "JOIN CLOUDFLARE SERVER"
	_set_hangar_launch_action(deploy_lbl, func():
		FlightAudio.play_sfx("ui_confirm", -8.5)
		SquadronState.selected_map_id = str(th["id"])
		SquadronState.selected_era = str(th.get("era", "gcw"))
		SquadronState.explorer_mode = (_flow_mode == "explorer")
		SquadronState.mp_rotating_mode = (_flow_mode == "multiplayer")
		if _flow_mode == "multiplayer":
			SquadronState.mp_online_match = true
			SquadronState.save_settings()
			var rid_go: String = SquadronState.mp_room_id if NetClient.is_valid_room_id(SquadronState.mp_room_id) else "cw-main"
			if _floating_launch_btn != null:
				_floating_launch_btn.disabled = true
				_floating_launch_btn.text = "CONNECTING..."
			if _hangar_header_lbl != null:
				_hangar_header_lbl.text = "CONNECTING TO CLOUDFLARE SERVER (%s)..." % rid_go.to_upper()
			NetClient.connect_room(rid_go, SquadronState.selected_faction, SquadronState.selected_ship_id, SquadronState.mp_callsign)
			return
		SquadronState.mp_online_match = false
		if SquadronState.splitscreen_enabled:
			var p2_s: String = _validate_p2_ship_for_theater()
			if _hangar_ship_id_p2 != p2_s or _hangar_hero_p2 == null:
				_set_showcase_ship_p2(p2_s)
		SquadronState.save_settings()
		_start_hangar_launch("res://scenes/starfighter_battle.tscn")
	)

func _build_options_screen(is_mob_ui: bool) -> void:
	_options_screen = Control.new()
	_options_screen.name = "OptionsScreen"
	_options_screen.set_anchors_preset(Control.PRESET_FULL_RECT)
	_options_screen.visible = false
	_ui_panel.add_child(_options_screen)

	var frame := MarginContainer.new()
	frame.set_anchors_preset(Control.PRESET_FULL_RECT)
	frame.add_theme_constant_override("margin_left", 14 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_right", 14 if is_mob_ui else 56)
	frame.add_theme_constant_override("margin_top", 56 if is_mob_ui else 76)
	frame.add_theme_constant_override("margin_bottom", 14 if is_mob_ui else 28)
	_options_screen.add_child(frame)

	var card := PanelContainer.new()
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	card.size_flags_vertical = Control.SIZE_EXPAND_FILL
	var cps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.88, 0, 0, 2)
	cps.border_color = SwUiTheme.AMBER_ACCENT
	cps.border_width_left = 3
	cps.content_margin_left = 14 if is_mob_ui else 24
	cps.content_margin_right = 14 if is_mob_ui else 24
	cps.content_margin_top = 12 if is_mob_ui else 18
	cps.content_margin_bottom = 12 if is_mob_ui else 18
	card.add_theme_stylebox_override("panel", cps)
	frame.add_child(card)

	var outer_vb := VBoxContainer.new()
	outer_vb.add_theme_constant_override("separation", 10 if is_mob_ui else 12)
	card.add_child(outer_vb)

	var opt_hdr := Label.new()
	opt_hdr.text = "OPTIONS  |  GAMEPLAY, SPLITSCREEN, GRAPHICS, AUDIO & VR"
	opt_hdr.add_theme_font_size_override("font_size", 14 if is_mob_ui else 18)
	opt_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	outer_vb.add_child(opt_hdr)

	# Sub-category Tab Bar (v0.27.7): GAMEPLAY | SPLITSCREEN | GRAPHICS | AUDIO | VR
	var tab_row := HBoxContainer.new()
	tab_row.name = "OptionsCategoryTabs"
	tab_row.add_theme_constant_override("separation", 8)
	outer_vb.add_child(tab_row)
	_options_tab_btns.clear()
	for td_cat in [["gameplay", "GAMEPLAY"], ["splitscreen", "SPLITSCREEN"], ["graphics", "GRAPHICS"], ["audio", "AUDIO"], ["vr", "VR"]]:
		var cid: String = str(td_cat[0])
		var tb := Button.new()
		tb.name = "OptionsTabBtn_" + cid
		tb.text = str(td_cat[1])
		tb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tb.custom_minimum_size = Vector2(0, 38 if is_mob_ui else 40)
		tb.add_theme_font_size_override("font_size", 12 if is_mob_ui else 13)
		tb.focus_mode = Control.FOCUS_ALL
		tb.pressed.connect(func():
			FlightAudio.play_sfx("ui_switch", -10.0)
			_pending_focus_name = "OptionsTabBtn_" + cid
			set_options_tab(cid)
		)
		tab_row.add_child(tb)
		_options_tab_btns[cid] = tb

	var opt_scroll := ScrollContainer.new()
	opt_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	opt_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	opt_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	opt_scroll.follow_focus = true
	opt_scroll.scroll_deadzone = 12
	outer_vb.add_child(opt_scroll)

	_options_content_host = VBoxContainer.new()
	_options_content_host.name = "OptionsContentHost"
	_options_content_host.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_options_content_host.size_flags_vertical = Control.SIZE_EXPAND_FILL
	opt_scroll.add_child(_options_content_host)

	var bot_o := HBoxContainer.new()
	bot_o.add_theme_constant_override("separation", 10)
	outer_vb.add_child(bot_o)

	var back_o := Button.new()
	back_o.name = "OptionsBackBtn"
	back_o.text = "< BACK TO MENU"
	back_o.custom_minimum_size = Vector2(160, 40)
	back_o.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(back_o, false, true)
	back_o.pressed.connect(func(): _go_back_menu())
	bot_o.add_child(back_o)

	var sp_o := Control.new()
	sp_o.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bot_o.add_child(sp_o)

	# Persistent Update Button (always alive in scene tree for AppUpdater & selftest!)
	_update_btn = Button.new()
	_update_btn.name = "MenuUpdateButton"
	_update_btn.text = "UPDATE"
	_update_btn.custom_minimum_size = Vector2(150, 40)
	_update_btn.add_theme_font_size_override("font_size", 12)
	_update_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_update_btn, false, false)
	_update_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_open_update_dialog()
	)
	bot_o.add_child(_update_btn)

	_rebuild_options_columns()

func set_options_tab(tab_id: String) -> void:
	if not (tab_id in ["gameplay", "splitscreen", "graphics", "audio", "vr"]):
		tab_id = "gameplay"
	_options_tab = tab_id
	for cid in _options_tab_btns.keys():
		var tb := _options_tab_btns[cid] as Button
		if tb != null and is_instance_valid(tb):
			SwUiTheme.style_button(tb, cid == _options_tab, cid == _options_tab)
	for cid in _options_tab_pages.keys():
		var pg := _options_tab_pages[cid] as Control
		if pg != null and is_instance_valid(pg):
			pg.visible = (cid == _options_tab)
	_apply_controller_focus_rings_recursive(_options_screen)

func _make_options_two_col_page(page_name: String, is_mob_o: bool) -> Array:
	var page: BoxContainer = VBoxContainer.new() if is_mob_o else HBoxContainer.new()
	page.name = page_name
	page.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	page.add_theme_constant_override("separation", 14 if is_mob_o else 26)
	var col_l := VBoxContainer.new()
	col_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col_l.add_theme_constant_override("separation", 8)
	page.add_child(col_l)
	if not is_mob_o:
		page.add_child(VSeparator.new())
	var col_r := VBoxContainer.new()
	col_r.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col_r.add_theme_constant_override("separation", 8)
	page.add_child(col_r)
	return [page, col_l, col_r]

func _make_opt_sec_hdr(txt: String) -> Label:
	var l := Label.new()
	l.text = txt
	l.add_theme_font_size_override("font_size", 13)
	l.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	return l

func _make_opt_btn(bname: String, txt: String, active: bool = false, primary: bool = false, h: int = 36, fsz: int = 11) -> Button:
	var b := Button.new()
	b.name = bname
	b.text = txt
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.custom_minimum_size = Vector2(0, h)
	b.add_theme_font_size_override("font_size", fsz)
	b.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(b, active, primary)
	return b

func _add_volume_slider_row(parent: VBoxContainer, channel: String, title_txt: String, cur_val: float) -> void:
	var hdr := Label.new()
	var pct: int = int(roundf(clampf(cur_val, 0.0, 1.0) * 100.0))
	var bars: int = int(roundf(clampf(cur_val, 0.0, 1.0) * 10.0))
	var meter: String = ""
	for bi in range(10):
		meter += "|" if bi < bars else "."
	hdr.text = "%s:  %d%%   [%s]" % [title_txt, pct, meter]
	hdr.add_theme_font_size_override("font_size", 12)
	hdr.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE if pct > 0 else SwUiTheme.TEXT_MUTED)
	parent.add_child(hdr)

	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	parent.add_child(row)

	var b_dec := _make_opt_btn("OptionsVolDec_" + channel, "- 10%", false, false, 34, 11)
	b_dec.pressed.connect(func():
		_pending_focus_name = "OptionsVolDec_" + channel
		SquadronState.step_audio_volume(channel, -0.10)
		FlightAudio.play_sfx("ui_click", -10.0)
		_rebuild_options_columns()
	)
	row.add_child(b_dec)

	var b_mute := _make_opt_btn("OptionsVolMute_" + channel, "MUTE" if pct > 0 else "100%", pct == 0, false, 34, 11)
	b_mute.pressed.connect(func():
		_pending_focus_name = "OptionsVolMute_" + channel
		SquadronState.set_audio_volume(channel, 0.0 if pct > 0 else 1.0)
		FlightAudio.play_sfx("ui_switch", -10.0)
		_rebuild_options_columns()
	)
	row.add_child(b_mute)

	var b_inc := _make_opt_btn("OptionsVolInc_" + channel, "+ 10%", false, false, 34, 11)
	b_inc.pressed.connect(func():
		_pending_focus_name = "OptionsVolInc_" + channel
		SquadronState.step_audio_volume(channel, 0.10)
		FlightAudio.play_sfx("ui_click", -10.0)
		_rebuild_options_columns()
	)
	row.add_child(b_inc)

func _rebuild_options_columns() -> void:
	if _options_content_host == null:
		return
	var is_mob_o: bool = SquadronState.is_mobile_platform()
	for ch in _options_content_host.get_children():
		_options_content_host.remove_child(ch)
		ch.queue_free()
	_options_tab_pages.clear()
	_options_gfx_col = null
	_options_split_col = null
	_display_btn = null
	_pc_gfx_btn = null
	_mobile_ctrl_btn = null
	_mobile_gfx_btn = null
	_mobile_ui_btn = null

	# =====================================================================
	# TAB 1: GAMEPLAY (Match Length, Difficulty, Battle Scale, Flight Controls)
	# =====================================================================
	var gp_pack := _make_options_two_col_page("OptionsPage_gameplay", is_mob_o)
	var gp_page := gp_pack[0] as Control
	var gp_l := gp_pack[1] as VBoxContainer
	var gp_r := gp_pack[2] as VBoxContainer
	_options_content_host.add_child(gp_page)
	_options_tab_pages["gameplay"] = gp_page

	gp_l.add_child(_make_opt_sec_hdr("BATTLE RULES & MATCH SETTINGS"))

	var b_mlen := _make_opt_btn("OptionsMatchLengthBtn", "MATCH DURATION: " + SquadronState.get_match_length_label(), SquadronState.match_length != "standard", false, 38, 12)
	b_mlen.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsMatchLengthBtn"
		SquadronState.cycle_match_length()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_mlen)

	var b_diff := _make_opt_btn("OptionsDifficultyBtn", "DIFFICULTY: " + SquadronState.get_difficulty_label(), SquadronState.difficulty != "pilot", false, 38, 12)
	b_diff.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsDifficultyBtn"
		SquadronState.cycle_difficulty()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_diff)

	var b_scale := _make_opt_btn("OptionsBattleScaleBtn", "SQUADRON SCALE: " + SquadronState.get_battle_scale_label(), SquadronState.battle_scale != "standard", false, 36, 11)
	b_scale.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsBattleScaleBtn"
		SquadronState.cycle_battle_scale()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_scale)

	var b_wing := _make_opt_btn("OptionsWingmanBtn", "WINGMAN FORMATION RUNS: " + ("ON" if SquadronState.wingman_support_enabled else "OFF"), SquadronState.wingman_support_enabled, false, 36, 11)
	b_wing.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsWingmanBtn"
		SquadronState.wingman_support_enabled = not SquadronState.wingman_support_enabled
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_wing)

	var b_lead := _make_opt_btn("OptionsLeadIndicatorBtn", "TARGET LEAD PIP: " + ("ON" if SquadronState.lead_indicator_enabled else "OFF"), SquadronState.lead_indicator_enabled, false, 36, 11)
	b_lead.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsLeadIndicatorBtn"
		SquadronState.lead_indicator_enabled = not SquadronState.lead_indicator_enabled
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_lead)

	var b_shake := _make_opt_btn("OptionsCameraShakeBtn", "CAMERA SHAKE: " + SquadronState.get_camera_shake_label(), SquadronState.camera_shake_mode == "cinematic", false, 36, 11)
	b_shake.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsCameraShakeBtn"
		SquadronState.cycle_camera_shake_mode()
		_rebuild_options_columns()
	)
	gp_l.add_child(b_shake)

	gp_r.add_child(_make_opt_sec_hdr("FLIGHT CONTROLS & CAMERA"))

	var inv_btn := _make_opt_btn("OptionsInvertYBtn", "INVERT PITCH Y-AXIS: " + ("ON (FLIGHT YOKE)" if SquadronState.invert_flight_y else "OFF (STANDARD)"), SquadronState.invert_flight_y, false, 36, 11)
	inv_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsInvertYBtn"
		SquadronState.invert_flight_y = not SquadronState.invert_flight_y
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	gp_r.add_child(inv_btn)

	var sens_row := HBoxContainer.new()
	sens_row.add_theme_constant_override("separation", 6)
	gp_r.add_child(sens_row)
	var b_sdec := _make_opt_btn("OptionsSensDecBtn", "SENS -", false, false, 34, 11)
	b_sdec.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsSensDecBtn"
		SquadronState.mouse_sensitivity = clampf(SquadronState.mouse_sensitivity - 0.15, 0.3, 2.5)
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	sens_row.add_child(b_sdec)
	var s_lbl := Label.new()
	s_lbl.text = "AIM SENS: %.2fx" % SquadronState.mouse_sensitivity
	s_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	s_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	s_lbl.add_theme_font_size_override("font_size", 11)
	s_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	sens_row.add_child(s_lbl)
	var b_sinc := _make_opt_btn("OptionsSensIncBtn", "SENS +", false, false, 34, 11)
	b_sinc.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsSensIncBtn"
		SquadronState.mouse_sensitivity = clampf(SquadronState.mouse_sensitivity + 0.15, 0.3, 2.5)
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	sens_row.add_child(b_sinc)

	var b_autolvl := _make_opt_btn("OptionsAutoLevelBtn", "AUTO-BANK / HORIZON LEVEL: " + ("ON" if SquadronState.auto_level_roll else "OFF"), SquadronState.auto_level_roll, false, 36, 11)
	b_autolvl.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsAutoLevelBtn"
		SquadronState.auto_level_roll = not SquadronState.auto_level_roll
		SquadronState.save_settings()
		_rebuild_options_columns()
	)
	gp_r.add_child(b_autolvl)

	var b_dpad := _make_opt_btn("OptionsDpadModeBtn", "GAMEPAD D-PAD: " + SquadronState.get_dpad_mode_label(), SquadronState.dpad_mode == "power", false, 36, 11)
	b_dpad.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsDpadModeBtn"
		SquadronState.toggle_dpad_mode()
		_rebuild_options_columns()
	)
	gp_r.add_child(b_dpad)

	var b_aim := _make_opt_btn("OptionsAutoAimBtn", "TOUCH AUTO-AIM ASSIST: " + SquadronState.get_mobile_auto_aim_label(), SquadronState.mobile_auto_aim, false, 36, 11)
	b_aim.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsAutoAimBtn"
		SquadronState.toggle_mobile_auto_aim()
		_rebuild_options_columns()
	)
	gp_r.add_child(b_aim)

	var cam_hdr := Label.new()
	cam_hdr.text = "STARTING CAMERA VIEW"
	cam_hdr.add_theme_font_size_override("font_size", 11)
	cam_hdr.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	gp_r.add_child(cam_hdr)
	var cam_row := HBoxContainer.new()
	cam_row.add_theme_constant_override("separation", 6)
	gp_r.add_child(cam_row)
	for md in [[0, "FAR CHASE"], [1, "NEAR CHASE"], [2, "3D COCKPIT"]]:
		var mid: int = int(md[0])
		var mb := _make_opt_btn("OptionsCamBtn_%d" % mid, str(md[1]), SquadronState.default_cam_mode == mid, false, 34, 11)
		mb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "OptionsCamBtn_%d" % mid
			SquadronState.default_cam_mode = mid
			SquadronState.save_settings()
			_rebuild_options_columns()
		)
		cam_row.add_child(mb)

	# =====================================================================
	# TAB 2: SPLITSCREEN (2-Player Local Splitscreen & Controllers)
	# =====================================================================
	var sp_pack := _make_options_two_col_page("OptionsPage_splitscreen", is_mob_o)
	var sp_page := sp_pack[0] as Control
	var sp_l := sp_pack[1] as VBoxContainer
	var sp_r := sp_pack[2] as VBoxContainer
	_options_split_col = sp_l
	_options_content_host.add_child(sp_page)
	_options_tab_pages["splitscreen"] = sp_page

	sp_l.add_child(_make_opt_sec_hdr("2-PLAYER LOCAL SPLITSCREEN"))

	var master_btn := _make_opt_btn("SplitMasterBtn", "SPLITSCREEN: ENABLED (2P)" if SquadronState.splitscreen_enabled else "SPLITSCREEN: OFF (1P SOLO)", SquadronState.splitscreen_enabled, SquadronState.splitscreen_enabled, 38, 12)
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
		_rebuild_options_columns()
	)
	sp_l.add_child(master_btn)

	var lay_row := HBoxContainer.new()
	lay_row.add_theme_constant_override("separation", 6)
	sp_l.add_child(lay_row)
	for ld in [["horizontal", "HORIZONTAL (TOP / BOT)"], ["vertical", "VERTICAL (LEFT / RIGHT)"]]:
		var lid: String = str(ld[0])
		var lb := _make_opt_btn("SplitLayoutBtn_" + lid, str(ld[1]), SquadronState.splitscreen_layout == lid, false, 34, 10)
		lb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitLayoutBtn_" + lid
			SquadronState.splitscreen_layout = lid
			SquadronState.save_settings()
			_rebuild_options_columns()
		)
		lay_row.add_child(lb)

	var p1_lbl_short := SquadronState.get_input_device_label(SquadronState.p1_input_device, true)
	var p2_lbl_short := SquadronState.get_input_device_label(SquadronState.p2_input_device, true)
	var p1_ship_n := str(ShipCatalog.get_ship(SquadronState.selected_ship_id).get("name", "X-Wing"))
	var p2_ship_n := str(ShipCatalog.get_ship(SquadronState.p2_ship_id).get("name", "Y-Wing"))
	var prev_w := _SplitPreviewWidget.new()
	prev_w.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	prev_w.custom_minimum_size = Vector2(0, 84)
	prev_w.is_vertical = (SquadronState.splitscreen_layout == "vertical")
	prev_w.p1_text = "P1  |  %s  |  %s" % [p1_lbl_short, p1_ship_n]
	prev_w.p2_text = "P2  |  %s  |  %s" % [p2_lbl_short, p2_ship_n]
	sp_l.add_child(prev_w)

	var tm_row := HBoxContainer.new()
	tm_row.add_theme_constant_override("separation", 6)
	sp_l.add_child(tm_row)
	for td in [["coop", "CO-OP (ALLIED)"], ["versus", "VERSUS (P1 vs P2)"]]:
		var tid: String = str(td[0])
		var tb := _make_opt_btn("SplitTeamBtn_" + tid, str(td[1]), SquadronState.splitscreen_mode == tid, false, 34, 10)
		tb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "SplitTeamBtn_" + tid
			SquadronState.splitscreen_mode = tid
			var p2_sid: String = _validate_p2_ship_for_theater()
			SquadronState.save_settings()
			_set_showcase_ship_p2(p2_sid)
			_refresh_hangar_layout()
			_rebuild_options_columns()
		)
		tm_row.add_child(tb)

	var vm_row := HBoxContainer.new()
	vm_row.add_theme_constant_override("separation", 6)
	sp_l.add_child(vm_row)
	var p1_vbtn := _make_opt_btn("SplitP1ViewBtn", "P1 CAM: " + SquadronState.get_cam_mode_label(SquadronState.default_cam_mode), SquadronState.default_cam_mode == 2, false, 32, 10)
	p1_vbtn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "SplitP1ViewBtn"
		SquadronState.cycle_default_cam_mode(0)
		_rebuild_options_columns()
	)
	vm_row.add_child(p1_vbtn)
	var p2_vbtn := _make_opt_btn("SplitP2ViewBtn", "P2 CAM: " + SquadronState.get_cam_mode_label(SquadronState.p2_cam_mode), SquadronState.p2_cam_mode == 2, false, 32, 10)
	p2_vbtn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "SplitP2ViewBtn"
		SquadronState.cycle_default_cam_mode(1)
		_rebuild_options_columns()
	)
	vm_row.add_child(p2_vbtn)

	sp_r.add_child(_make_opt_sec_hdr("CONTROLLER ASSIGNMENT"))
	var conn_pads := Input.get_connected_joypads()
	var pad_names: Array[String] = []
	for jid in conn_pads:
		pad_names.append("Pad %d: %s" % [int(jid) + 1, Input.get_joy_name(int(jid)).left(20)])
	var conn_lbl := Label.new()
	conn_lbl.text = "GAMEPADS: " + (", ".join(pad_names) if not pad_names.is_empty() else "none (KB+MOUSE / KB2 ready)")
	conn_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	conn_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	conn_lbl.add_theme_font_size_override("font_size", 10)
	sp_r.add_child(conn_lbl)

	var opts := SquadronState.get_input_device_options()
	for pidx in range(2):
		var pl_lbl := Label.new()
		var side_txt := ("TOP" if SquadronState.splitscreen_layout == "horizontal" else "LEFT") if pidx == 0 else ("BOT" if SquadronState.splitscreen_layout == "horizontal" else "RIGHT")
		pl_lbl.text = "PLAYER %d (%s)" % [pidx + 1, side_txt]
		pl_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_ACCENT if pidx == 0 else SwUiTheme.AMBER_SOFT)
		pl_lbl.add_theme_font_size_override("font_size", 10)
		sp_r.add_child(pl_lbl)

		var g := GridContainer.new()
		g.columns = 3
		g.add_theme_constant_override("h_separation", 5)
		g.add_theme_constant_override("v_separation", 4)
		sp_r.add_child(g)
		var cur_dev := SquadronState.p1_input_device if pidx == 0 else SquadronState.p2_input_device
		for od in opts:
			var oid: String = str(od["id"])
			var ob := _make_opt_btn("SplitDevBtn_%d_%s" % [pidx, oid], str(od["short_label"]), cur_dev == oid, false, 30, 10)
			ob.tooltip_text = str(od["full_label"])
			var pidx_c: int = pidx
			ob.pressed.connect(func():
				FlightAudio.play_sfx("ui_click", -10.0)
				_pending_focus_name = "SplitDevBtn_%d_%s" % [pidx_c, oid]
				SquadronState.set_player_input_device(pidx_c, oid)
				_rebuild_options_columns()
			)
			g.add_child(ob)

	var swap_btn := _make_opt_btn("SplitSwapBtn", "SWAP CONTROLLERS (P1 <-> P2)", false, false, 34, 10)
	swap_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "SplitSwapBtn"
		SquadronState.swap_player_controllers()
		_rebuild_options_columns()
	)
	sp_r.add_child(swap_btn)

	# =====================================================================
	# TAB 3: GRAPHICS (Display, PC/Mobile Quality, UI Scale & OpenXR VR)
	# =====================================================================
	var gx_pack := _make_options_two_col_page("OptionsPage_graphics", is_mob_o)
	var gx_page := gx_pack[0] as Control
	var gx_l := gx_pack[1] as VBoxContainer
	var gx_r := gx_pack[2] as VBoxContainer
	_options_gfx_col = gx_l
	_options_content_host.add_child(gx_page)
	_options_tab_pages["graphics"] = gx_page

	gx_l.add_child(_make_opt_sec_hdr("DISPLAY & RENDER QUALITY"))

	if not is_mob_o:
		_display_btn = _make_opt_btn("OptionsDisplayBtn", "DISPLAY: FULLSCREEN", false, false, 38, 12)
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
		gx_l.add_child(_display_btn)

		_pc_gfx_btn = _make_opt_btn("OptionsPcGfxQualityBtn", "PC GRAPHICS: " + SquadronState.get_pc_gfx_label(), SquadronState.pc_gfx_quality == "ultra", false, 38, 12)
		_pc_gfx_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "OptionsPcGfxQualityBtn"
			SquadronState.cycle_pc_gfx_quality()
			_apply_menu_pc_graphics()
			_rebuild_options_columns()
		)
		gx_l.add_child(_pc_gfx_btn)
		var gfx_hint := Label.new()
		gfx_hint.text = SquadronState.get_pc_gfx_hint()
		gfx_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		gfx_hint.add_theme_font_size_override("font_size", 11)
		gfx_hint.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
		gx_l.add_child(gfx_hint)

	_mobile_gfx_btn = _make_opt_btn("OptionsGfxQualityBtn", "MOBILE GFX: " + SquadronState.get_mobile_gfx_label(), false, false, 36, 11)
	_mobile_gfx_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.cycle_mobile_gfx_quality()
		_on_mobile_settings_changed()
	)
	gx_l.add_child(_mobile_gfx_btn)

	_mobile_ui_btn = _make_opt_btn("OptionsUiScaleBtn", "UI SCALE: " + SquadronState.get_mobile_ui_scale_label(), false, false, 36, 11)
	_mobile_ui_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.cycle_mobile_ui_scale_mode()
		_on_mobile_settings_changed()
	)
	gx_l.add_child(_mobile_ui_btn)

	_mobile_ctrl_btn = _make_opt_btn("OptionsInputModeBtn", "INPUT MODE: " + SquadronState.get_mobile_control_label(), false, false, 36, 11)
	_mobile_ctrl_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.cycle_mobile_control_mode()
		_on_mobile_settings_changed()
	)
	gx_l.add_child(_mobile_ctrl_btn)

	gx_r.add_child(_make_opt_sec_hdr("VR & COMFORT SETTINGS"))
	var gx_vr_info := Label.new()
	gx_vr_info.text = "VR Mode, GPU Presets, Seat Calibration & Accessibility Comfort settings now live in the dedicated VR tab."
	gx_vr_info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	gx_vr_info.add_theme_font_size_override("font_size", 11)
	gx_vr_info.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	gx_r.add_child(gx_vr_info)

	var gx_vr_jump := _make_opt_btn("OptionsOpenVrTabBtn", "OPEN VR & ACCESSIBILITY MENU ->", false, false, 38, 12)
	gx_vr_jump.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsTabBtn_vr"
		set_options_tab("vr")
	)
	gx_r.add_child(gx_vr_jump)

	# =====================================================================
	# TAB 4: AUDIO (Master, Music, SFX/Blasters & Engine Mixers)
	# =====================================================================
	var au_pack := _make_options_two_col_page("OptionsPage_audio", is_mob_o)
	var au_page := au_pack[0] as Control
	var au_l := au_pack[1] as VBoxContainer
	var au_r := au_pack[2] as VBoxContainer
	_options_content_host.add_child(au_page)
	_options_tab_pages["audio"] = au_page

	au_l.add_child(_make_opt_sec_hdr("MASTER & MUSIC MIXER"))
	_add_volume_slider_row(au_l, "master", "MASTER VOLUME", SquadronState.master_volume)
	_add_volume_slider_row(au_l, "music", "ORCHESTRAL MUSIC", SquadronState.music_volume)

	var b_mmute := _make_opt_btn("OptionsMusicMuteBtn", "MUSIC MUTE [M]: " + ("MUTED" if SquadronState.music_muted else "PLAYING"), SquadronState.music_muted, false, 36, 11)
	b_mmute.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsMusicMuteBtn"
		SquadronState.toggle_music_muted()
		_rebuild_options_columns()
	)
	au_l.add_child(b_mmute)

	au_r.add_child(_make_opt_sec_hdr("COMBAT SFX & ENGINES"))
	_add_volume_slider_row(au_r, "sfx", "BLASTERS, EXPLOSIONS & UI", SquadronState.sfx_volume)
	_add_volume_slider_row(au_r, "engine", "STARFIGHTER ENGINES & AMBIENCE", SquadronState.engine_volume)

	var b_test_sfx := _make_opt_btn("OptionsAudioTestBtn", "TEST BLASTER & SOUND MIX", false, false, 36, 11)
	b_test_sfx.pressed.connect(func():
		FlightAudio.play_laser("xwing", false)
	)
	au_r.add_child(b_test_sfx)

	# =====================================================================
	# TAB 5: VR (OpenXR 6DOF, GPU Presets, Seat Calibration & Accessibility)
	# =====================================================================
	var vr_pack := _make_options_two_col_page("OptionsPage_vr", is_mob_o)
	var vr_page := vr_pack[0] as Control
	var vr_l := vr_pack[1] as VBoxContainer
	var vr_r := vr_pack[2] as VBoxContainer
	_options_content_host.add_child(vr_page)
	_options_tab_pages["vr"] = vr_page

	vr_l.add_child(_make_opt_sec_hdr("OPENXR 6DOF VR & GPU PRESETS"))
	var vr_st := Label.new()
	vr_st.text = "VR Status: " + VRManager.last_status
	vr_st.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	vr_st.add_theme_font_size_override("font_size", 11)
	vr_st.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	vr_l.add_child(vr_st)

	var vr_row := HBoxContainer.new()
	vr_row.add_theme_constant_override("separation", 6)
	vr_l.add_child(vr_row)
	var vr_go := _make_opt_btn("OptionsVrToggleBtn", "EXIT VR" if VRManager.vr_active else "START OPENXR VR", VRManager.vr_active, VRManager.vr_active, 38, 11)
	vr_go.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.5)
		_pending_focus_name = "OptionsVrToggleBtn"
		if VRManager.vr_active:
			VRManager.disable_vr()
		else:
			VRManager.enable_openxr()
		_rebuild_options_columns()
	)
	vr_row.add_child(vr_go)

	var vr_prev := _make_opt_btn("OptionsVrPreviewBtn", "VR PREVIEW: ON" if VRManager.vr_cockpit_preview else "VR PREVIEW: OFF", VRManager.vr_cockpit_preview, false, 38, 11)
	vr_prev.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "OptionsVrPreviewBtn"
		VRManager.set_cockpit_preview(not VRManager.vr_cockpit_preview)
		_rebuild_options_columns()
	)
	vr_row.add_child(vr_prev)

	var vp_row := HBoxContainer.new()
	vp_row.add_theme_constant_override("separation", 6)
	vr_l.add_child(vp_row)
	for pr in [["gtx1650_ssw", "GTX1650 SSW"], ["gtx1650_90hz", "GTX1650 90Hz"], ["ultra_pcvr", "ULTRA PCVR"]]:
		var pid: String = str(pr[0])
		var pb := _make_opt_btn("OptionsVrPreset_" + pid, str(pr[1]), VRManager.vr_preset == pid, false, 34, 10)
		pb.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			_pending_focus_name = "OptionsVrPreset_" + pid
			VRManager.set_preset(pid)
			_rebuild_options_columns()
		)
		vp_row.add_child(pb)

	vr_l.add_child(_make_opt_sec_hdr("SEATED CALIBRATION & EYE OFFSET"))
	var h_row := HBoxContainer.new()
	h_row.add_theme_constant_override("separation", 6)
	vr_l.add_child(h_row)
	var b_hdec := _make_opt_btn("OptionsVrHeightDecBtn", "HEIGHT -4cm", false, false, 34, 10)
	b_hdec.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrHeightDecBtn"
		VRManager.step_seat_height(-0.04)
		_rebuild_options_columns()
	)
	h_row.add_child(b_hdec)
	var h_lbl := Label.new()
	h_lbl.text = "SEAT Y: %+d cm" % int(roundf(VRManager.vr_seat_height * 100.0))
	h_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	h_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	h_lbl.add_theme_font_size_override("font_size", 11)
	h_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	h_row.add_child(h_lbl)
	var b_hinc := _make_opt_btn("OptionsVrHeightIncBtn", "HEIGHT +4cm", false, false, 34, 10)
	b_hinc.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrHeightIncBtn"
		VRManager.step_seat_height(0.04)
		_rebuild_options_columns()
	)
	h_row.add_child(b_hinc)

	var d_row := HBoxContainer.new()
	d_row.add_theme_constant_override("separation", 6)
	vr_l.add_child(d_row)
	var b_ddec := _make_opt_btn("OptionsVrDepthDecBtn", "FORWARD -3cm", false, false, 34, 10)
	b_ddec.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrDepthDecBtn"
		VRManager.step_seat_depth(-0.03)
		_rebuild_options_columns()
	)
	d_row.add_child(b_ddec)
	var d_lbl := Label.new()
	d_lbl.text = "SEAT Z: %+d cm" % int(roundf(VRManager.vr_seat_depth * 100.0))
	d_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	d_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	d_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	d_lbl.add_theme_font_size_override("font_size", 11)
	d_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	d_row.add_child(d_lbl)
	var b_dinc := _make_opt_btn("OptionsVrDepthIncBtn", "BACK +3cm", false, false, 34, 10)
	b_dinc.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrDepthIncBtn"
		VRManager.step_seat_depth(0.03)
		_rebuild_options_columns()
	)
	d_row.add_child(b_dinc)

	var rec_row := HBoxContainer.new()
	rec_row.add_theme_constant_override("separation", 6)
	vr_l.add_child(rec_row)
	var b_recenter := _make_opt_btn("OptionsVrRecenterBtn", "RECENTER HMD [F8]", false, false, 34, 11)
	b_recenter.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -10.0)
		_pending_focus_name = "OptionsVrRecenterBtn"
		VRManager.recenter()
	)
	rec_row.add_child(b_recenter)
	var b_seat_rst := _make_opt_btn("OptionsVrSeatResetBtn", "RESET SEAT", false, false, 34, 11)
	b_seat_rst.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrSeatResetBtn"
		VRManager.reset_seat_offset()
		_rebuild_options_columns()
	)
	rec_row.add_child(b_seat_rst)

	vr_r.add_child(_make_opt_sec_hdr("VR ACCESSIBILITY & MOTION COMFORT"))

	var b_vig := _make_opt_btn("OptionsVrVignetteBtn", "COMFORT VIGNETTE (TUNNELING): " + VRManager.get_comfort_vignette_label(), VRManager.vr_comfort_vignette != "off", false, 36, 11)
	b_vig.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrVignetteBtn"
		VRManager.cycle_comfort_vignette()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_vig)

	var b_rollc := _make_opt_btn("OptionsVrRollComfortBtn", "ROLL COMFORT MODE: " + VRManager.get_roll_comfort_label(), VRManager.vr_roll_comfort != "smooth", false, 36, 11)
	b_rollc.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrRollComfortBtn"
		VRManager.cycle_roll_comfort()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_rollc)

	var b_hor := _make_opt_btn("OptionsVrHorizonLockBtn", "HORIZON STABILIZATION: " + VRManager.get_horizon_lock_label(), VRManager.vr_horizon_lock != "off", false, 36, 11)
	b_hor.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrHorizonLockBtn"
		VRManager.cycle_horizon_lock()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_hor)

	var b_rshk := _make_opt_btn("OptionsVrReduceShakeBtn", "REDUCE CAMERA SHAKE (VR): " + ("ON (COMFORT)" if VRManager.vr_reduce_shake else "OFF"), VRManager.vr_reduce_shake, false, 36, 11)
	b_rshk.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrReduceShakeBtn"
		VRManager.toggle_reduce_shake()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_rshk)

	var b_rfl := _make_opt_btn("OptionsVrReduceFlashesBtn", "DIM FLASHES / STROBES: " + ("ON (SAFE)" if VRManager.vr_reduce_flashes else "OFF"), VRManager.vr_reduce_flashes, false, 36, 11)
	b_rfl.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrReduceFlashesBtn"
		VRManager.toggle_reduce_flashes()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_rfl)

	var hud_row := HBoxContainer.new()
	hud_row.add_theme_constant_override("separation", 6)
	vr_r.add_child(hud_row)
	var b_huds := _make_opt_btn("OptionsVrHudScaleBtn", "3D HUD SCALE: " + VRManager.get_hud_scale_label(), absf(VRManager.vr_hud_scale - 1.0) > 0.01, false, 36, 11)
	b_huds.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrHudScaleBtn"
		VRManager.cycle_hud_scale()
		_rebuild_options_columns()
	)
	hud_row.add_child(b_huds)
	var b_hc := _make_opt_btn("OptionsVrHighContrastBtn", "HIGH-CONTRAST HUD: " + ("ON" if VRManager.vr_hud_high_contrast else "OFF"), VRManager.vr_hud_high_contrast, false, 36, 11)
	b_hc.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrHighContrastBtn"
		VRManager.toggle_hud_high_contrast()
		_rebuild_options_columns()
	)
	hud_row.add_child(b_hc)

	var b_swap := _make_opt_btn("OptionsVrSwapSticksBtn", "LEFT-HANDED VR STICKS: " + ("ON (SWAPPED)" if VRManager.vr_swap_sticks else "OFF (DEFAULT)"), VRManager.vr_swap_sticks, false, 36, 11)
	b_swap.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_pending_focus_name = "OptionsVrSwapSticksBtn"
		VRManager.toggle_swap_sticks()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_swap)

	var b_vr_rst := _make_opt_btn("OptionsVrResetAllBtn", "RESET VR ACCESSIBILITY DEFAULTS", false, false, 34, 10)
	b_vr_rst.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_pending_focus_name = "OptionsVrResetAllBtn"
		VRManager.reset_comfort_defaults()
		_rebuild_options_columns()
	)
	vr_r.add_child(b_vr_rst)

	_configure_touch_scroll_tree(_options_content_host)
	set_options_tab(_options_tab)

func _set_menu_screen(screen_id: String) -> void:
	if screen_id == "credits":
		_open_credits_dialog()
		return
	if _hangar_cockpit_preview and screen_id != "hangar":
		_toggle_hangar_cockpit(0)
	_hangar_mouse_dragging = false
	_menu_screen = screen_id
	if _home_screen != null:
		_home_screen.visible = (screen_id == "home")
	if _level_screen != null:
		_level_screen.visible = (screen_id == "level")
	if _mp_screen != null:
		_mp_screen.visible = (screen_id == "multiplayer")
	if _faction_screen != null:
		_faction_screen.visible = (screen_id == "faction")
	if _hangar_screen != null:
		_hangar_screen.visible = (screen_id == "hangar")
	if _options_screen != null:
		_options_screen.visible = (screen_id == "options")
	if _playlist_screen != null:
		_playlist_screen.visible = (screen_id == "playlist")
	if _screen_scrim != null:
		_screen_scrim.visible = (screen_id != "hangar")
	if _top_back_btn != null:
		_top_back_btn.visible = (screen_id != "home")

	match screen_id:
		"level":
			_refresh_level_screen_ui()
		"playlist":
			_refresh_playlist_screen_ui()
		"multiplayer":
			_refresh_mp_screen_ui()
			_refresh_mp_servers_live()
		"faction":
			_refresh_faction_screen_ui()
		"hangar":
			_ensure_hangar_matches_selection()
			_refresh_hangar_layout()
			_refresh_hangar_screen_ui()
		"options":
			_rebuild_options_columns()

	_sync_launch_dock_visibility()
	call_deferred("_ensure_gamepad_focus")

func _want_launch_dock_visible() -> bool:
	return not _launch_active and _menu_screen == "hangar" and _ui_panel != null and _ui_panel.visible and (_galaxy_overlay == null or not _galaxy_overlay.visible) and (_update_overlay == null or not _update_overlay.visible) and (_credits_overlay == null or not _credits_overlay.visible)

func _want_top_chrome_visible() -> bool:
	return not _launch_active and _ui_panel != null and _ui_panel.visible and (_galaxy_overlay == null or not _galaxy_overlay.visible) and (_update_overlay == null or not _update_overlay.visible) and (_credits_overlay == null or not _credits_overlay.visible)

func _on_music_track_changed(_title: String, _composer: String, _track_id: String) -> void:
	_sync_now_playing_label()

func _sync_now_playing_label() -> void:
	if _now_playing_lbl == null or not is_instance_valid(_now_playing_lbl):
		return
	var lbl: String = FlightAudio.get_current_track_display_name()
	if lbl.is_empty() and not _launch_active:
		lbl = FlightAudio.play_random_ost(false, 0.55)
	if lbl.is_empty():
		_now_playing_lbl.text = ""
		_now_playing_lbl.tooltip_text = ""
		return
	var prefix: String = "MUTED  |  " if bool(SquadronState.music_muted) else ""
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
	var vis_launch: bool = _want_launch_dock_visible()
	var vis_chrome: bool = _want_top_chrome_visible()
	if _launch_dock != null:
		_launch_dock.visible = vis_launch
	if _now_playing_dock != null:
		_now_playing_dock.visible = vis_chrome
	if _top_brand_dock != null:
		_top_brand_dock.visible = vis_chrome
	if _music_dock != null:
		_music_dock.visible = not _launch_active and _ui_panel != null and _ui_panel.visible
	if _screen_scrim != null:
		_screen_scrim.visible = (not _launch_active) and (_menu_screen != "hangar") and (_galaxy_overlay == null or not _galaxy_overlay.visible)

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

func _switch_tab(tab: String) -> void:
	if tab == "missions":
		tab = "assault"
	_active_tab = tab
	_set_briefing_room_mode(false, false)
	match tab:
		"assault":
			_flow_mode = "battle"
			_set_menu_screen("hangar")
		"split", "vr":
			_set_menu_screen("options")
		"explorer":
			_enter_mode_level_select("explorer")
		"mp":
			_enter_mode_level_select("multiplayer")
		_:
			_set_menu_screen("home")

func _sync_selected_theater_by_id(tid: String) -> Dictionary:
	var idx: int = ShipCatalog.get_theater_index(tid)
	_selected_battle_idx = clampi(idx, 0, maxi(0, ShipCatalog.THEATERS.size() - 1))
	var th: Dictionary = ShipCatalog.THEATERS[_selected_battle_idx]
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th.get("era", "gcw"))
	return th

func _on_mp_welcome(info: Dictionary) -> void:
	SquadronState.mp_rotating_mode = true
	SquadronState.mp_online_match = true
	SquadronState.explorer_mode = false
	var rid_w: String = str(info.get("roomId", SquadronState.mp_room_id))
	if NetClient.is_valid_room_id(rid_w):
		SquadronState.mp_room_id = rid_w
	var mid: String = NetClient.normalize_map_id(str(info.get("mapId", SquadronState.selected_map_id)))
	_sync_selected_theater_by_id(mid)
	SquadronState.selected_faction = str(info.get("faction", SquadronState.selected_faction))
	_start_hangar_launch("res://scenes/starfighter_battle.tscn")

func _on_mp_error(reason: String) -> void:
	if _floating_launch_btn != null and _menu_screen == "hangar" and _flow_mode == "multiplayer":
		_floating_launch_btn.disabled = false
		_floating_launch_btn.text = "JOIN CLOUDFLARE SERVER"
	if _hangar_header_lbl != null and _menu_screen == "hangar" and _flow_mode == "multiplayer":
		_hangar_header_lbl.text = "SERVER ERROR: %s" % reason.to_upper()
	if _mp_status_lbl != null:
		_mp_status_lbl.text = "Cloudflare error: %s" % reason
		_mp_status_lbl.add_theme_color_override("font_color", SwUiTheme.ALERT_RED)

func _on_servers_updated(servers: Array, error_text: String) -> void:
	_refresh_mp_screen_ui()
	if _mp_status_lbl == null:
		return
	if not error_text.is_empty():
		_mp_status_lbl.text = error_text
		_mp_status_lbl.add_theme_color_override("font_color", SwUiTheme.ALERT_RED)
		return
	var total_p: int = 0
	for s in servers:
		if s is Dictionary:
			total_p += int(s.get("players", 0))
	_mp_status_lbl.text = "CLOUDFLARE ONLINE  |  2 DEDICATED 6v6 SERVERS READY  (%d PILOTS ACTIVE)" % total_p
	_mp_status_lbl.add_theme_color_override("font_color", Color(0.38, 0.92, 1.0))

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
	bg.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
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
		pbtn.mouse_entered.connect(func():
			if _galaxy_overlay != null and _galaxy_overlay.visible and not _launch_active:
				pbtn.grab_focus()
		)
		pbtn.pressed.connect(func():
			FlightAudio.play_sfx("hyperspace", -8.0)
			FlightAudio.set_hangar_ambience(false)
			SquadronState.explorer_mode = true
			SquadronState.mp_online_match = false
			SquadronState.mp_rotating_mode = false
			if kind == "mission":
				SquadronState.selected_mission_id = pid
				_close_galaxy_map()
				_start_hangar_launch("res://scenes/flight_mission.tscn")
			else:
				var th: Dictionary = _sync_selected_theater_by_id(pid)
				if not ShipCatalog.SHIPS.has(SquadronState.selected_ship_id):
					_set_showcase_ship(str(th["ship"]))
				_close_galaxy_map()
				SquadronState.save_settings()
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

func _add_credits_asset_row(parent: VBoxContainer, asset_name: String, creator: String, lic: String, is_mob_c: bool) -> void:
	var card := PanelContainer.new()
	card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.020, 0.028, 0.044, 0.42)
	sb.border_color = Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.28)
	sb.border_width_left = 2
	sb.border_width_bottom = 1
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 7
	sb.content_margin_bottom = 7
	card.add_theme_stylebox_override("panel", sb)
	card.mouse_filter = Control.MOUSE_FILTER_PASS
	parent.add_child(card)

	var hb := HBoxContainer.new()
	hb.add_theme_constant_override("separation", 12)
	hb.mouse_filter = Control.MOUSE_FILTER_PASS
	card.add_child(hb)

	var left_vb := VBoxContainer.new()
	left_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left_vb.add_theme_constant_override("separation", 2)
	left_vb.mouse_filter = Control.MOUSE_FILTER_PASS
	hb.add_child(left_vb)

	var name_l := Label.new()
	name_l.text = asset_name
	name_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	name_l.add_theme_font_size_override("font_size", 13 if is_mob_c else 15)
	name_l.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	left_vb.add_child(name_l)

	var cr_l := Label.new()
	cr_l.text = "Creator: " + creator
	cr_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	cr_l.add_theme_font_size_override("font_size", 11 if is_mob_c else 12)
	cr_l.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	left_vb.add_child(cr_l)

	var lic_l := Label.new()
	lic_l.text = lic
	lic_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	lic_l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	lic_l.custom_minimum_size = Vector2(180 if is_mob_c else 300, 0)
	lic_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	lic_l.add_theme_font_size_override("font_size", 10 if is_mob_c else 12)
	lic_l.add_theme_color_override("font_color", SwUiTheme.HOLO_ICE)
	hb.add_child(lic_l)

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

	# Full-screen twinkling deep-space starfield sky backdrop!
	_credits_starfield = _StarfieldBackdrop.new()
	_credits_starfield.name = "CreditsStarfield"
	_credits_starfield.set_anchors_preset(Control.PRESET_FULL_RECT)
	_credits_starfield.mouse_filter = Control.MOUSE_FILTER_STOP
	_credits_overlay.add_child(_credits_starfield)

	var is_mob_c: bool = SquadronState.is_mobile_platform()
	_credits_panel = MarginContainer.new()
	_credits_panel.name = "CreditsPanel"
	_credits_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	_credits_panel.add_theme_constant_override("margin_left", 16 if is_mob_c else 140)
	_credits_panel.add_theme_constant_override("margin_right", 16 if is_mob_c else 140)
	_credits_panel.add_theme_constant_override("margin_top", 12 if is_mob_c else 22)
	_credits_panel.add_theme_constant_override("margin_bottom", 12 if is_mob_c else 22)
	_credits_overlay.add_child(_credits_panel)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8 if is_mob_c else 12)
	_credits_panel.add_child(vb)

	# Translucent floating header over stars
	var hdr_bar := PanelContainer.new()
	var hsb := StyleBoxFlat.new()
	hsb.bg_color = Color(0.012, 0.016, 0.026, 0.62)
	hsb.border_color = SwUiTheme.AMBER_ACCENT
	hsb.border_width_left = 3
	hsb.content_margin_left = 14; hsb.content_margin_right = 12; hsb.content_margin_top = 6; hsb.content_margin_bottom = 6
	hdr_bar.add_theme_stylebox_override("panel", hsb)
	vb.add_child(hdr_bar)

	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 10)
	hdr_bar.add_child(hdr_row)

	var hdr_lbl := Label.new()
	hdr_lbl.text = "CREDITS & LICENSES  |  OMEGA SQUADRONS  |  ALL ASSETS (A - Z)"
	hdr_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hdr_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hdr_lbl.add_theme_font_size_override("font_size", 13 if is_mob_c else 16)
	hdr_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	hdr_row.add_child(hdr_lbl)

	_credits_speed_lbl = Label.new()
	_credits_speed_lbl.text = "AUTO 1.0x"
	_credits_speed_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_credits_speed_lbl.add_theme_font_size_override("font_size", 11 if is_mob_c else 12)
	_credits_speed_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	hdr_row.add_child(_credits_speed_lbl)

	var top_close_btn := Button.new()
	top_close_btn.name = "CreditsTopCloseBtn"
	top_close_btn.text = "X"
	top_close_btn.custom_minimum_size = Vector2(40, 36)
	top_close_btn.add_theme_font_size_override("font_size", 15)
	top_close_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(top_close_btn, false, true)
	top_close_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		_close_credits_dialog()
	)
	hdr_row.add_child(top_close_btn)

	# Transparent starfield scroll viewport so credits fly cleanly from bottom to top over stars!
	_credits_scroll = ScrollContainer.new()
	_credits_scroll.name = "CreditsScroll"
	_credits_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_credits_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_credits_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_credits_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_SHOW_NEVER
	_credits_scroll.scroll_deadzone = 10
	_credits_scroll.gui_input.connect(func(ev: InputEvent):
		if ev is InputEventMouseButton or ev is InputEventScreenDrag or ev is InputEventPanGesture:
			_credits_user_hold = 1.6
			_credits_scroll_y = float(_credits_scroll.scroll_vertical)
	)
	vb.add_child(_credits_scroll)

	var roll := VBoxContainer.new()
	roll.name = "CreditsRoll"
	roll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	roll.add_theme_constant_override("separation", 8)
	roll.mouse_filter = Control.MOUSE_FILTER_PASS
	_credits_scroll.add_child(roll)

	# Start credits emerging from below the bottom of the screen!
	_credits_top_spacer = Control.new()
	_credits_top_spacer.custom_minimum_size = Vector2(0, 220 if is_mob_c else 420)
	roll.add_child(_credits_top_spacer)

	_add_credits_line(roll, "O M E G A   S Q U A D R O N S", SwUiTheme.AMBER_SOFT, 24 if is_mob_c else 34)
	_add_credits_line(roll, "A Star Wars Starfighter Assault Fan Experience  |  " + SquadronState.get_display_version(), SwUiTheme.AUREBESH_SAND, 12 if is_mob_c else 14)
	_add_credits_gap(roll, 18.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 14.0)

	_add_credits_line(roll, "DIRECTION, ENGINEERING & ENGINE", SwUiTheme.AMBER_ACCENT, 14 if is_mob_c else 17)
	_add_credits_line(roll, "Prompting, Direction & Design  -  Luuke42", SwUiTheme.HOLO_WHITE, 13 if is_mob_c else 15)
	_add_credits_line(roll, "Engineering & 3D Asset Pipelines  -  Gemini 4 Neon & Carbon / Claude Opus", SwUiTheme.TEXT_SOFT, 12 if is_mob_c else 14)
	_add_credits_line(roll, "Code License: GNU AGPL-3.0-or-later  |  Runtime: Godot Engine 4.8 (MIT)", SwUiTheme.HOLO_ICE, 11 if is_mob_c else 13)

	_add_credits_gap(roll, 18.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 12.0)
	_add_credits_line(roll, "LEGAL & NON-COMMERCIAL FAN PROJECT NOTICE", SwUiTheme.AMBER_ACCENT, 14 if is_mob_c else 17)
	_add_credits_line(roll, "Omega Squadrons is a free, non-commercial, open-source fan project with zero monetization (no sales, ads, or donations).", SwUiTheme.TEXT_SOFT, 11 if is_mob_c else 13)
	_add_credits_line(roll, "NOT affiliated with, endorsed, sponsored, or approved by The Walt Disney Company, Lucasfilm Ltd. LLC, or Electronic Arts.", SwUiTheme.TEXT_SOFT, 11 if is_mob_c else 13)
	_add_credits_line(roll, "Star Wars, Battlefront, Rogue Squadron & related marks belong to their respective owners. Third-party assets retain their original CC BY 4.0 / CC BY-SA 4.0 / CC BY-NC 4.0 / CC BY-NC-SA 4.0 / Public Domain licenses (see THIRD_PARTY_LICENSES.md).", SwUiTheme.HOLO_ICE, 10 if is_mob_c else 12)
	_add_credits_line(roll, "Rights holders may request immediate removal or attribution updates via github.com/Luuke42/omegasquadrons.", SwUiTheme.AUREBESH_SAND, 10 if is_mob_c else 12)

	_add_credits_gap(roll, 22.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 14.0)
	_add_credits_line(roll, "COMPLETE ASSET & AUDIO LICENSES (ALPHABETICAL A - Z)", SwUiTheme.AMBER_ACCENT, 14 if is_mob_c else 18)
	_add_credits_gap(roll, 8.0)

	# Strictly alphabetical list of all 3D models, audio packs, classical works & terrain datasets
	var all_assets: Array = [
		["A-Wing RZ-1 & 3D Cockpit", "Fate of the Galaxy / OpenGalaxy Community", "Community Fan Mod (Non-Commercial)"],
		["A-Wing RZ-2 Resistance Interceptor", "Blue-Six6 (Sketchfab) / Blender AAA Livery", "CC BY 4.0"],
		["AAT Armored Assault Tank", "ARKON MAREK / ARKON-83 (Sketchfab)", "CC BY 4.0"],
		["Acclamator-Class Assault Ship", "OpenGalaxy / FOTG Community", "Community Fan Mod (Non-Commercial)"],
		["Adagio in D Minor, BWV 974 (Bach / Marcello)", "Constantin Stephan (2019)", "Public Domain / CC0"],
		["Alpha-3 Nimbus V-Wing & Clone Wars Fleet", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["ARC-170 Starfighter & 3D Cockpit", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Arquitens-Class Light Cruiser (AAA)", "A308 Digital (Sketchfab)", "CC BY 4.0"],
		["AT-ACT & AT-AT Walkers (14-Bone Rigged)", "Fate of the Galaxy / Escape Order 42 / Blender AAA", "Community Fan Mod / AGPL-3.0"],
		["AT-AP All Terrain Attack Pod Walker", "ARKON MAREK / ARKON-83 (Sketchfab)", "CC BY 4.0"],
		["AT-M6 First Order Heavy Assault Walker", "_Vadim2020_ / Maha_Knox (Sketchfab)", "CC BY 4.0"],
		["AT-RT Republic Recon Walker", "Just Ryk / dryk4085 (Sketchfab)", "CC BY 4.0"],
		["AT-ST Walker (10-Bone Rigged)", "super7 (Sketchfab) / Order 42 Rig", "CC BY 4.0"],
		["AT-ST/A Imperial Scout Walker", "ARKON MAREK / ARKON-83 (Sketchfab)", "CC BY 4.0"],
		["AT-TE Tactical Enforcer Walker", "R3negadeAidan (Sketchfab)", "CC BY 4.0"],
		["Aurek Tactical Striker & Old Republic Fleet", "OpenGalaxy Community", "Community Fan Mod (Non-Commercial)"],
		["B-Wing A/SF-01 & 3D Cockpit", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["BARC Republic Speeder Bike", "ARKON MAREK / ARKON-83 (Sketchfab)", "CC BY 4.0"],
		["Bespin Cloud City & Tibanna Gas Mines", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["BTL-A4 Y-Wing & 3D Cockpit", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["BTL-B Clone Wars Republic Y-Wing", "Sketchfab Community / Blender AAA Remaster", "CC BY 4.0"],
		["Cato Neimoidia, Eadu, Lothal & Dathomir Landmarks", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["Clone Turbo Tank (HAVw A6 Juggernaut)", "bruhepic925 (Sketchfab) / Blender AAA Remaster", "CC BY 4.0"],
		["Coruscant Galactic Senate Dome", "Loire Dessin Patrimoine 3D / loiredessin (Sketchfab)", "CC BY 4.0"],
		["Coruscant Skyline Buildings", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["CR90 Corellian Corvette (AAA) & Nebulon-B Frigate", "DanielAndersson (Sketchfab) / FOTG Community", "CC BY 4.0 / Community Fan Mod"],
		["Death Star Trench & Surface Modules", "OpenGalaxy / Omega Squadrons AAA", "Community Fan Mod / AGPL-3.0"],
		["Delta-7 & Delta-7B Aethersprite (Anakin / Obi-Wan / Plo Koon)", "DrEgguin & Teck S. (Sketchfab) / Blender AAA", "CC BY 4.0"],
		["Dreadnaught-Class Heavy Cruiser (AAA)", "flannelandfilm (Sketchfab)", "CC BY 4.0"],
		["Dwarf Spider Droid & Homing Spider Droid", "Mind Mulch for The Masses (Sketchfab)", "CC BY 4.0"],
		["E-Wing & Z-95 Headhunter", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Ebon Hawk & Sith Fury-Class Interceptor", "OpenGalaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Eta-2 Actis-Class Interceptor (7 Variants)", "Rowen Halpern (Sketchfab)", "CC BY 4.0"],
		["Executor-Class Super Star Destroyer", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["Firespray-31 Patrol Craft & Ghost VCX-100", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Fondor Haulcraft (Luthen Rael)", "Eliott LH / eliottlh3D (Sketchfab) / Blender PBR", "CC BY-NC 4.0"],
		["G9 Rigger Freighter (The Twilight)", "A308 Digital (Sketchfab)", "CC BY 4.0"],
		["Geonosis Petranaki Execution Arena", "StrangeUsernames1 (Sketchfab)", "CC BY 4.0"],
		["Gozanti-Class Light Cruiser", "Cpt.Kirk (Sketchfab)", "CC BY 4.0"],
		["GR-75 Medium Transport", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["Hailfire Droid Tank (Rigged)", "Pedro Valim (Sketchfab) / Order 42 Rig", "CC BY 4.0"],
		["Home One, Venator & Imperial Hangars", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["Hoth, Jakku & Tatooine 20 km Real-World DEMs", "ESA Copernicus / AWS Open Data Terrain Tiles", "Open Data / CC BY 4.0"],
		["Imperial II-Class Star Destroyer (AAA)", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["In the Hall of the Mountain King (Edvard Grieg)", "Public Domain Orchestral Archive", "Public Domain / CC0"],
		["ISP Republic Swamp Speeder", "ARKON MAREK / ARKON-83 (Sketchfab)", "CC BY 4.0"],
		["Kamino Tipoca City Complex (AAA)", "Cpt.Kirk / CaptainJamesKirk (Sketchfab)", "CC BY 4.0"],
		["LAAT/i Republic Gunship & Coruscant Corps", "smithson17 & Just Ryk (Sketchfab)", "CC BY 4.0"],
		["Lambda-Class T-4a Imperial Shuttle", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Lucrehulk-Class Battleship & Core Ship", "Orbital Ring-Dock & ThrillDaWill (Sketchfab)", "CC BY 4.0"],
		["Malevolence (Subjugator-Class Heavy Cruiser)", "dandruffkielbasa (Sketchfab)", "CC BY-NC 4.0"],
		["Mandalorian Modified N-1 Starfighter", "ImADefaultCube117 / 20193dd085 (Sketchfab)", "CC BY-NC 4.0"],
		["MC75 Profundity, MC95 & Nebulon-C Capital Fleet", "daltourdart (Sketchfab) / Blender AAA Remaster", "CC BY 4.0"],
		["MC80 Liberty Star Cruiser (AAA)", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["Millennium Falcon YT-1300 (AAA Exterior & 3D Cockpit)", "Stym (Sketchfab) / Fate of the Galaxy Community", "CC BY-SA 4.0 / Community Fan Mod"],
		["Mon Calamari Star Cruiser (MC80 Home One)", "Cpt.Kirk (Sketchfab) / Blender AAA Remaster", "CC BY 4.0"],
		["Mos Eisley Tatooine Architecture Kitbash", "chuckcg (Sketchfab)", "CC BY 4.0"],
		["Munificent-Class Frigate & Vulture Droid", "A308 Digital / lolqeeeeeeeeee (Sketchfab)", "CC BY 4.0"],
		["N-1 Naboo Starfighter & Royal Cruiser", "Fate of the Galaxy / OpenGalaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Naboo Royal Starship (J-Type 327 Nubian)", "hobbit84 (Sketchfab)", "CC BY-NC 4.0"],
		["Narkina 5 Imperial Prison & Sinta Glacier Colony", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["Night on Bald Mountain (Modest Mussorgsky)", "Public Domain Orchestral Archive", "Public Domain / CC0"],
		["Omicron-Class Attack Shuttle (Havoc Marauder)", "HeresyLordCZ / czheresylord (Sketchfab)", "CC BY 4.0"],
		["Poe Dameron Black One & Resistance T-70 X-Wings (3 Liveries)", "Sketchfab Community / Blender AAA Remaster", "CC BY 4.0"],
		["Raider-Class Imperial Corvette", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["Razor Crest ST-70 Gunship & 3D Cockpit", "Quiznos323 (Sketchfab) / Blender AAA Chrome", "CC BY-NC-SA 4.0"],
		["Rhapsody on a Theme of Paganini (Rachmaninoff)", "Public Domain Orchestral Archive", "Public Domain / CC0"],
		["Scarif Citadel, Shield Gate & Archipelago", "Omega Squadrons / Blender AAA Custom", "GNU AGPL-3.0"],
		["Sentinel-Class Landing Craft (Clone Wars)", "IGB (Sketchfab)", "CC BY 4.0"],
		["Snowspeeder T-47, Cloud Car & U-Wing UT-60D", "Fate of the Galaxy Community", "Community Fan Mod (Non-Commercial)"],
		["Starfighter Combat SFX & Engine Audio", "Fate of the Galaxy / OpenGalaxy Audio Team", "Community Fan Mod (Non-Commercial)"],
		["Symphony No. 7, II. Allegretto (Beethoven)", "Public Domain Orchestral Archive", "Public Domain / CC0"],
		["Symphony No. 9 'New World' III & IV (Dvorak)", "Public Domain Orchestral Archive", "Public Domain / CC0"],
		["Tatooine Sandcrawler", "tegnemaskin (Sketchfab)", "CC BY 4.0"],
		["The Four Seasons: Summer Presto (Vivaldi)", "The Modena Chamber Orchestra", "Public Domain / CC0"],
		["The Planets: Mars, Mercury, Jupiter, Saturn, Neptune", "Gustav Holst / Public Domain Archive", "Public Domain / CC0"],
		["TIE Fighter, Interceptor, Bomber, Defender & Droid", "Fate of the Galaxy / Omega Squadrons", "Community Fan Mod / AGPL-3.0"],
		["TIE/rb Heavy Brute Starfighter", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
		["Toccata & Fugue in D Minor, BWV 565 (J.S. Bach)", "Public Domain Organ Archive", "Public Domain / CC0"],
		["TX-130 Saber-Class Republic Fighter Tank", "LarsH. (Sketchfab) / Blender AAA Remaster", "CC BY 4.0"],
		["V-19 Torrent, V-Wing Airspeeder & World Devastator", "Fate of the Galaxy / Omega Squadrons AAA", "Community Fan Mod / AGPL-3.0"],
		["Venator-Class Republic Star Destroyer", "ForkyForklift (Sketchfab)", "CC BY 4.0"],
		["X-Wing T-65B, XJ-Wing & First Order / Vong Fleets", "Fate of the Galaxy / OpenGalaxy Community", "Community Fan Mod (Non-Commercial)"],
		["XQ6 Imperial Orbital Platform", "Daniel / DanielAndersson (Sketchfab)", "CC BY 4.0"],
	]
	all_assets.sort_custom(func(a, b): return str(a[0]).to_lower() < str(b[0]).to_lower())
	for entry in all_assets:
		_add_credits_asset_row(roll, str(entry[0]), str(entry[1]), str(entry[2]), is_mob_c)

	_add_credits_gap(roll, 26.0)
	_add_credits_divider(roll)
	_add_credits_gap(roll, 18.0)
	_add_credits_line(roll, "MAY THE FORCE BE WITH YOU", SwUiTheme.AMBER_SOFT, 18 if is_mob_c else 24)
	_add_credits_gap(roll, 240.0 if is_mob_c else 420.0)

	_configure_touch_scroll_tree(roll)

	# Translucent bottom control strip over stars
	var foot_bar := PanelContainer.new()
	var fsb := StyleBoxFlat.new()
	fsb.bg_color = Color(0.012, 0.016, 0.026, 0.62)
	fsb.content_margin_left = 12; fsb.content_margin_right = 12; fsb.content_margin_top = 6; fsb.content_margin_bottom = 6
	foot_bar.add_theme_stylebox_override("panel", fsb)
	vb.add_child(foot_bar)

	var btn_row := HBoxContainer.new()
	btn_row.add_theme_constant_override("separation", 10)
	foot_bar.add_child(btn_row)

	var back_btn := Button.new()
	back_btn.name = "CreditsBackBtn"
	back_btn.text = "< BACK [B]"
	back_btn.custom_minimum_size = Vector2(118, 36)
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
	_credits_toggle_btn.custom_minimum_size = Vector2(104, 36)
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
	restart_btn.custom_minimum_size = Vector2(104, 36)
	restart_btn.add_theme_font_size_override("font_size", 12)
	restart_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(restart_btn, false, false)
	restart_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_switch", -10.0)
		_reset_credits_roll()
	)
	btn_row.add_child(restart_btn)

	var cr_hint := Label.new()
	cr_hint.text = "RIGHT STICK UP/DOWN: REWIND / FAST FORWARD   |   WHEEL / DRAG: SCROLL"
	cr_hint.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cr_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	cr_hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	cr_hint.clip_text = true
	cr_hint.add_theme_font_size_override("font_size", 10 if is_mob_c else 11)
	cr_hint.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	btn_row.add_child(cr_hint)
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
	if _credits_speed_lbl != null and is_instance_valid(_credits_speed_lbl):
		_credits_speed_lbl.text = "AUTO 1.0x"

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
	card_rect.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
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
	_sync_menu_bokeh_dof()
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
	_refresh_level_screen_ui()
	_refresh_faction_screen_ui()
	_refresh_hangar_screen_ui()

func _process(raw_delta: float) -> void:
	var delta: float = minf(raw_delta, 0.05)
	if _bf2_comp_fx != null and _bf2_comp_fx.has_method("update_frame_params") and _cam != null and is_instance_valid(_cam):
		var sun_m: Vector3 = _key_sun.global_transform.basis.z.normalized() if (_key_sun != null and is_instance_valid(_key_sun)) else Vector3(0.3, 0.7, 0.6).normalized()
		_bf2_comp_fx.call("update_frame_params", sun_m, _cam, 0.0, Vector2.ZERO, false)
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

	# Right Stick X rotates the starfighter smoothly on the 3D Hangar platform!
	if _menu_screen == "hangar" and not _launch_active and not _hangar_cockpit_preview and (_update_overlay == null or not _update_overlay.visible) and (_credits_overlay == null or not _credits_overlay.visible) and (_galaxy_overlay == null or not _galaxy_overlay.visible):
		var rot_rx: float = 0.0
		for jid_r in Input.get_connected_joypads():
			var rx_v: float = Input.get_joy_axis(int(jid_r), JOY_AXIS_RIGHT_X)
			if absf(rx_v) > 0.16:
				rot_rx += rx_v
		if absf(rot_rx) > 0.01:
			_hangar_user_yaw_deg = wrapf(_hangar_user_yaw_deg + clampf(rot_rx, -1.0, 1.0) * 112.0 * delta, -180.0, 180.0)

	# Starfield Credits: smooth bottom-to-top flight + Right Stick speed/rewind control!
	if _credits_overlay != null and _credits_overlay.visible and _credits_scroll != null:
		var stick_y: float = 0.0
		for jid in Input.get_connected_joypads():
			var j_i: int = int(jid)
			var ry: float = Input.get_joy_axis(j_i, JOY_AXIS_RIGHT_Y)
			var ly: float = Input.get_joy_axis(j_i, JOY_AXIS_LEFT_Y)
			if absf(ry) > 0.16:
				stick_y = ry
				break
			elif absf(ly) > 0.24:
				stick_y = ly
			elif Input.is_joy_button_pressed(j_i, JOY_BUTTON_DPAD_UP):
				stick_y = -0.65
			elif Input.is_joy_button_pressed(j_i, JOY_BUTTON_DPAD_DOWN):
				stick_y = 0.65
		if Input.is_key_pressed(KEY_UP):
			stick_y = -0.65
		elif Input.is_key_pressed(KEY_DOWN):
			stick_y = 0.65

		var vb_sc: VScrollBar = _credits_scroll.get_v_scroll_bar()
		var max_y: float = maxf(1.0, vb_sc.max_value - vb_sc.page) if (vb_sc != null and vb_sc.max_value > vb_sc.page + 4.0) else 0.0
		var eff_vel: float = 0.0
		if absf(stick_y) > 0.05 and max_y > 1.0:
			_credits_user_hold = 0.0
			# Push stick down -> fast forward (up to 10x), push stick up -> rewind backward!
			eff_vel = stick_y * 420.0
			_credits_scroll_y = clampf(_credits_scroll_y + eff_vel * delta, 0.0, max_y)
			_credits_scroll.scroll_vertical = int(_credits_scroll_y)
			if _credits_speed_lbl != null:
				_credits_speed_lbl.text = ("REWIND %.1fx" % absf(eff_vel / 44.0)) if eff_vel < 0.0 else ("FAST %.1fx" % (eff_vel / 44.0))
		elif not _credits_paused and max_y > 1.0:
			if _credits_user_hold > 0.0:
				_credits_user_hold = maxf(0.0, _credits_user_hold - delta)
				_credits_scroll_y = float(_credits_scroll.scroll_vertical)
				if _credits_speed_lbl != null:
					_credits_speed_lbl.text = "MANUAL"
			else:
				eff_vel = 44.0
				_credits_scroll_y += delta * eff_vel
				if _credits_scroll_y > max_y + 24.0:
					_credits_scroll_y = 0.0
				_credits_scroll.scroll_vertical = int(clampf(_credits_scroll_y, 0.0, max_y))
				if _credits_speed_lbl != null:
					_credits_speed_lbl.text = "AUTO 1.0x"
		elif _credits_speed_lbl != null:
			_credits_speed_lbl.text = "PAUSED"
		if _credits_starfield != null and is_instance_valid(_credits_starfield):
			_credits_starfield.advance(delta, eff_vel)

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
	if _launch_active:
		if not _launch_preview_mode:
			_launch_t += delta
			_apply_launch_frame(_launch_t)
			if _launch_t >= HANGAR_LAUNCH_DURATION:
				_launch_active = false
				if SquadronState.has_method("begin_scene_fade"):
					SquadronState.begin_scene_fade(Color(0.0, 0.0, 0.0), 1.0)
				SquadronState.launch_via_hyperspace(_launch_target_scene)
				return
	elif _ship_pivot != null:
		var yaw_k: float = 1.0 - exp(-delta * 11.5)
		_hangar_disp_yaw_deg = rad_to_deg(lerp_angle(deg_to_rad(_hangar_disp_yaw_deg), deg_to_rad(_hangar_user_yaw_deg), yaw_k))
		_ship_pivot.rotation.y = deg_to_rad(_showcase_base_yaw_deg + _hangar_disp_yaw_deg)
		_ship_pivot.position.y = _ship_base_y
		if _ship_pivot_p2 != null and _ship_pivot_p2.visible:
			_ship_pivot_p2.rotation.y = deg_to_rad(_showcase_base_yaw_deg_p2 + _hangar_disp_yaw_deg)
			_ship_pivot_p2.position.y = _ship_base_y_p2
	if _has_any_hangar_wings() and not _launch_active:
		var want_hf: float = 1.0 if _hangar_wings_folded else 0.0
		_hangar_fold_t = lerpf(_hangar_fold_t, want_hf, 1.0 - exp(-delta * 5.8))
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
		var tang := Vector3(-sin(ph) * rx, cos(ph * 2.0) * 28.0, cos(ph) * rz)
		if tang.length_squared() > 0.001:
			fn.look_at_from_position(pos, pos + tang.normalized() * 12.0, Vector3.UP)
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
			var e: float = _smootherstep(_cam_glide_t)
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


class _BattlefrontTileButton extends Button:
	var title_text: String = ""
	var subtitle_text: String = ""
	var accent_col: Color = SwUiTheme.AMBER_ACCENT
	var is_compact: bool = false
	var _tex_rect: TextureRect = null
	var _title_lbl: Label = null
	var _sub_lbl: Label = null
	var _hdr_panel: PanelContainer = null
	var _hdr_sb_norm: StyleBoxFlat = null
	var _hdr_sb_hi: StyleBoxFlat = null

	func setup_tile(p_title: String, p_sub: String, img_path: String, p_accent: Color, compact: bool, is_mob: bool) -> void:
		title_text = p_title
		subtitle_text = p_sub
		accent_col = p_accent
		is_compact = compact
		text = ""
		focus_mode = Control.FOCUS_ALL
		clip_contents = true

		var bn := StyleBoxFlat.new()
		bn.bg_color = Color(0.022, 0.028, 0.038, 0.94)
		bn.border_color = Color(1.0, 1.0, 1.0, 0.14)
		bn.border_width_left = 1; bn.border_width_right = 1; bn.border_width_top = 1; bn.border_width_bottom = 1
		bn.corner_radius_top_left = 3; bn.corner_radius_top_right = 3; bn.corner_radius_bottom_left = 3; bn.corner_radius_bottom_right = 3

		var bh := StyleBoxFlat.new()
		bh.bg_color = Color(0.036, 0.044, 0.058, 0.98)
		bh.border_color = p_accent
		bh.border_width_left = 2; bh.border_width_right = 2; bh.border_width_top = 2; bh.border_width_bottom = 2
		bh.corner_radius_top_left = 3; bh.corner_radius_top_right = 3; bh.corner_radius_bottom_left = 3; bh.corner_radius_bottom_right = 3
		bh.shadow_color = Color(p_accent.r, p_accent.g, p_accent.b, 0.35)
		bh.shadow_size = 8

		var bf := bh.duplicate() as StyleBoxFlat
		bf.border_color = SwUiTheme.AMBER_SOFT
		bf.border_width_left = 3; bf.border_width_right = 3; bf.border_width_top = 3; bf.border_width_bottom = 3

		add_theme_stylebox_override("normal", bn)
		add_theme_stylebox_override("hover", bh)
		add_theme_stylebox_override("pressed", bf)
		add_theme_stylebox_override("focus", bf)

		var vb := VBoxContainer.new()
		vb.set_anchors_preset(Control.PRESET_FULL_RECT)
		vb.offset_left = 2; vb.offset_right = -2; vb.offset_top = 2; vb.offset_bottom = -2
		vb.add_theme_constant_override("separation", 0)
		vb.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(vb)

		# Header strip ABOVE the artwork image (Title left, Subtitle right)
		_hdr_panel = PanelContainer.new()
		_hdr_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_hdr_panel.custom_minimum_size = Vector2(0, (30 if compact else 36) if is_mob else (38 if compact else 46))
		_hdr_sb_norm = StyleBoxFlat.new()
		_hdr_sb_norm.bg_color = Color(0.026, 0.032, 0.044, 0.96)
		_hdr_sb_norm.border_color = p_accent
		_hdr_sb_norm.border_width_left = 3
		_hdr_sb_norm.border_width_bottom = 1
		_hdr_sb_norm.content_margin_left = 12 if is_mob else 16
		_hdr_sb_norm.content_margin_right = 10 if is_mob else 14
		_hdr_sb_norm.content_margin_top = 4
		_hdr_sb_norm.content_margin_bottom = 4
		_hdr_sb_hi = _hdr_sb_norm.duplicate() as StyleBoxFlat
		_hdr_sb_hi.bg_color = Color(p_accent.r * 0.24 + 0.04, p_accent.g * 0.20 + 0.04, p_accent.b * 0.18 + 0.05, 0.98)
		_hdr_sb_hi.border_width_left = 5
		_hdr_panel.add_theme_stylebox_override("panel", _hdr_sb_norm)
		vb.add_child(_hdr_panel)

		var hrow := HBoxContainer.new()
		hrow.mouse_filter = Control.MOUSE_FILTER_IGNORE
		hrow.add_theme_constant_override("separation", 8)
		_hdr_panel.add_child(hrow)

		_title_lbl = Label.new()
		_title_lbl.text = p_title
		_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_title_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_title_lbl.clip_text = true
		_title_lbl.add_theme_font_size_override("font_size", (13 if compact else 16) if is_mob else (16 if compact else 21))
		_title_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
		hrow.add_child(_title_lbl)

		_sub_lbl = Label.new()
		_sub_lbl.text = p_sub
		_sub_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_sub_lbl.add_theme_font_size_override("font_size", 9 if is_mob else 10)
		_sub_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		hrow.add_child(_sub_lbl)

		# Clean full-bleed artwork image BELOW header strip
		var img_wrap := Control.new()
		img_wrap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		img_wrap.size_flags_vertical = Control.SIZE_EXPAND_FILL
		img_wrap.clip_contents = true
		img_wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
		vb.add_child(img_wrap)

		_tex_rect = TextureRect.new()
		_tex_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
		_tex_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		_tex_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
		_tex_rect.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		_tex_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var tex: Texture2D = CinemaFX._load_tex(img_path)
		if tex != null:
			_tex_rect.texture = tex
		img_wrap.add_child(_tex_rect)

		mouse_entered.connect(_sync_visual_state)
		mouse_exited.connect(_sync_visual_state)
		focus_entered.connect(_sync_visual_state)
		focus_exited.connect(_sync_visual_state)
		_sync_visual_state()

	func _sync_visual_state() -> void:
		var hi: bool = is_hovered() or has_focus()
		if _hdr_panel != null:
			_hdr_panel.add_theme_stylebox_override("panel", _hdr_sb_hi if hi else _hdr_sb_norm)
		if _title_lbl != null:
			_title_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT if hi else SwUiTheme.HOLO_WHITE)
		if _tex_rect != null:
			_tex_rect.modulate = Color(1.08, 1.08, 1.08, 1.0) if hi else Color(0.90, 0.92, 0.96, 1.0)


class _FactionEmblemCanvas extends Control:
	var crest_kind: String = "rebel"
	var accent_col: Color = SwUiTheme.AMBER_ACCENT

	func _draw() -> void:
		var c := size * 0.5
		var r := minf(size.x, size.y) * 0.34
		if r < 12.0:
			return
		var glow := Color(accent_col.r, accent_col.g, accent_col.b, 0.16)
		var ring_c := Color(accent_col.r, accent_col.g, accent_col.b, 0.85)
		var core_c := Color(1.0, 0.97, 0.92, 0.94)
		draw_circle(c, r * 1.12, glow)
		draw_arc(c, r, 0.0, TAU, 48, ring_c, 3.0, true)
		draw_arc(c, r * 0.86, 0.0, TAU, 48, Color(ring_c.r, ring_c.g, ring_c.b, 0.38), 1.5, true)

		if crest_kind == "empire" or crest_kind == "first_order":
			# Authentic Imperial 6-spoke notched gear-cog crest
			draw_arc(c, r * 0.88, 0.0, TAU, 64, core_c, 5.5, true)
			draw_arc(c, r * 0.56, 0.0, TAU, 48, core_c, 4.0, true)
			draw_circle(c, r * 0.20, core_c)
			for i in range(6):
				var a := float(i) * (TAU / 6.0) - PI * 0.5
				var d := Vector2(cos(a), sin(a))
				var perp := Vector2(-d.y, d.x)
				var spoke := PackedVector2Array([
					c + d * (r * 0.22) - perp * (r * 0.055),
					c + d * (r * 0.22) + perp * (r * 0.055),
					c + d * (r * 0.86) + perp * (r * 0.095),
					c + d * (r * 0.86) - perp * (r * 0.095),
				])
				draw_colored_polygon(spoke, core_c)
				# Iconic trapezoid cutout tooth on outer ring between spokes
				var am := a + (TAU / 12.0)
				var dm := Vector2(cos(am), sin(am))
				var pm := Vector2(-dm.y, dm.x)
				var notch := PackedVector2Array([
					c + dm * (r * 0.62) - pm * (r * 0.10),
					c + dm * (r * 0.62) + pm * (r * 0.10),
					c + dm * (r * 0.82) + pm * (r * 0.15),
					c + dm * (r * 0.82) - pm * (r * 0.15),
				])
				draw_colored_polygon(notch, Color(0.04, 0.02, 0.03, 0.85))
				draw_polyline(PackedVector2Array([notch[0], notch[1], notch[2], notch[3], notch[0]]), ring_c, 2.0, true)
		elif crest_kind == "cis" or crest_kind == "sith":
			# Separatist CIS / Sith sharp geometric hexagonal crest
			var pts := PackedVector2Array()
			for i in range(6):
				var a := float(i) * (TAU / 6.0) - PI * 0.5
				pts.append(c + Vector2(cos(a), sin(a)) * (r * 0.82))
			pts.append(pts[0])
			draw_polyline(pts, core_c, 4.5, true)
			for i in range(6):
				var a := float(i) * (TAU / 6.0) - PI * 0.5
				var d := Vector2(cos(a), sin(a))
				var perp := Vector2(-d.y, d.x)
				var ray := PackedVector2Array([
					c + d * (r * 0.20) - perp * (r * 0.045),
					c + d * (r * 0.20) + perp * (r * 0.045),
					c + d * (r * 0.78) + perp * (r * 0.015),
					c + d * (r * 0.78) - perp * (r * 0.015),
				])
				draw_colored_polygon(ray, ring_c)
			draw_circle(c, r * 0.18, core_c)
		elif crest_kind == "republic":
			# Galactic Republic 8-spoke Bendu crest
			draw_arc(c, r * 0.86, 0.0, TAU, 56, core_c, 5.0, true)
			draw_arc(c, r * 0.52, 0.0, TAU, 48, ring_c, 3.5, true)
			draw_circle(c, r * 0.20, core_c)
			for i in range(8):
				var a := float(i) * (TAU / 8.0)
				var d := Vector2(cos(a), sin(a))
				var perp := Vector2(-d.y, d.x)
				var spk := PackedVector2Array([
					c + d * (r * 0.20) - perp * (r * 0.045),
					c + d * (r * 0.20) + perp * (r * 0.045),
					c + d * (r * 0.84) + perp * (r * 0.065),
					c + d * (r * 0.84) - perp * (r * 0.065),
				])
				draw_colored_polygon(spk, core_c)
		else:
			# Authentic sweeping Rebel Alliance Phoenix Starbird crest
			var outer_pts: Array[Vector2] = []
			var inner_pts: Array[Vector2] = []
			for side in [-1.0, 1.0]:
				var s := float(side)
				var wing := PackedVector2Array([
					c + Vector2(0.0, r * 0.78),
					c + Vector2(s * r * 0.44, r * 0.64),
					c + Vector2(s * r * 0.76, r * 0.26),
					c + Vector2(s * r * 0.82, -r * 0.24),
					c + Vector2(s * r * 0.58, -r * 0.66),
					c + Vector2(s * r * 0.40, -r * 0.56),
					c + Vector2(s * r * 0.54, -r * 0.20),
					c + Vector2(s * r * 0.44, r * 0.14),
					c + Vector2(s * r * 0.18, r * 0.34),
					c + Vector2(0.0, r * 0.36),
				])
				draw_colored_polygon(wing, core_c)
				# Side crown feather
				var fth := PackedVector2Array([
					c + Vector2(s * r * 0.08, r * 0.24),
					c + Vector2(s * r * 0.34, -r * 0.18),
					c + Vector2(s * r * 0.28, -r * 0.54),
					c + Vector2(s * r * 0.14, -r * 0.14),
				])
				draw_colored_polygon(fth, core_c)
			var spear := PackedVector2Array([
				c + Vector2(0.0, -r * 0.86),
				c + Vector2(-r * 0.15, -r * 0.36),
				c + Vector2(-r * 0.07, -r * 0.16),
				c + Vector2(-r * 0.14, r * 0.08),
				c + Vector2(0.0, r * 0.46),
				c + Vector2(r * 0.14, r * 0.08),
				c + Vector2(r * 0.07, -r * 0.16),
				c + Vector2(r * 0.15, -r * 0.36),
			])
			draw_colored_polygon(spear, ring_c)
			outer_pts.clear()
			inner_pts.clear()


class _FactionCardButton extends Button:
	var _bg_tex: TextureRect = null
	var _tint_rect: ColorRect = null
	var _emblem: _FactionEmblemCanvas = null
	var _title_lbl: Label = null
	var _count_lbl: Label = null
	var _ships_lbl: Label = null
	var _hdr_panel: PanelContainer = null
	var _hdr_norm: StyleBoxFlat = null
	var _hdr_hi: StyleBoxFlat = null
	var _built: bool = false

	func _ensure_built() -> void:
		if _built:
			return
		_built = true
		text = ""
		focus_mode = Control.FOCUS_ALL
		clip_contents = true
		var vb := VBoxContainer.new()
		vb.set_anchors_preset(Control.PRESET_FULL_RECT)
		vb.offset_left = 3; vb.offset_right = -3; vb.offset_top = 3; vb.offset_bottom = -3
		vb.add_theme_constant_override("separation", 0)
		vb.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(vb)

		_hdr_panel = PanelContainer.new()
		_hdr_panel.custom_minimum_size = Vector2(0, 52)
		_hdr_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		vb.add_child(_hdr_panel)

		var hrow := HBoxContainer.new()
		hrow.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_hdr_panel.add_child(hrow)

		_title_lbl = Label.new()
		_title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		_title_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_title_lbl.add_theme_font_size_override("font_size", 22)
		_title_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
		hrow.add_child(_title_lbl)

		_count_lbl = Label.new()
		_count_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_count_lbl.add_theme_font_size_override("font_size", 11)
		_count_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
		hrow.add_child(_count_lbl)

		var art_box := Control.new()
		art_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		art_box.size_flags_vertical = Control.SIZE_EXPAND_FILL
		art_box.clip_contents = true
		art_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
		vb.add_child(art_box)

		_bg_tex = TextureRect.new()
		_bg_tex.set_anchors_preset(Control.PRESET_FULL_RECT)
		_bg_tex.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		_bg_tex.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
		_bg_tex.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		_bg_tex.mouse_filter = Control.MOUSE_FILTER_IGNORE
		art_box.add_child(_bg_tex)

		_tint_rect = ColorRect.new()
		_tint_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
		_tint_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
		art_box.add_child(_tint_rect)

		_emblem = _FactionEmblemCanvas.new()
		_emblem.set_anchors_preset(Control.PRESET_FULL_RECT)
		_emblem.offset_bottom = -58
		_emblem.mouse_filter = Control.MOUSE_FILTER_IGNORE
		art_box.add_child(_emblem)

		var foot := PanelContainer.new()
		foot.anchor_left = 0.0; foot.anchor_right = 1.0; foot.anchor_top = 1.0; foot.anchor_bottom = 1.0
		foot.offset_top = -56; foot.offset_bottom = 0
		foot.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var fsb := StyleBoxFlat.new()
		fsb.bg_color = Color(0.014, 0.018, 0.026, 0.86)
		fsb.content_margin_left = 14; fsb.content_margin_right = 14; fsb.content_margin_top = 8; fsb.content_margin_bottom = 8
		foot.add_theme_stylebox_override("panel", fsb)
		art_box.add_child(foot)

		_ships_lbl = Label.new()
		_ships_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_ships_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		_ships_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		_ships_lbl.add_theme_font_size_override("font_size", 12)
		_ships_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
		foot.add_child(_ships_lbl)

		mouse_entered.connect(_sync_vis)
		mouse_exited.connect(_sync_vis)
		focus_entered.connect(_sync_vis)
		focus_exited.connect(_sync_vis)

	func setup_faction(fac_name: String, crest: String, count_txt: String, ships_txt: String, accent: Color, bg_tex: Texture2D) -> void:
		_ensure_built()
		_title_lbl.text = fac_name.to_upper()
		_count_lbl.text = count_txt
		_ships_lbl.text = ships_txt
		_bg_tex.texture = bg_tex
		_tint_rect.color = Color(accent.r * 0.14 + 0.01, accent.g * 0.10 + 0.014, accent.b * 0.12 + 0.022, 0.72)
		_emblem.crest_kind = crest
		_emblem.accent_col = accent
		_emblem.queue_redraw()

		var bn := StyleBoxFlat.new()
		bn.bg_color = Color(0.02, 0.025, 0.035, 0.94)
		bn.border_color = Color(accent.r, accent.g, accent.b, 0.45)
		bn.border_width_left = 2; bn.border_width_right = 2; bn.border_width_top = 2; bn.border_width_bottom = 2
		bn.corner_radius_top_left = 3; bn.corner_radius_top_right = 3; bn.corner_radius_bottom_left = 3; bn.corner_radius_bottom_right = 3

		var bh := bn.duplicate() as StyleBoxFlat
		bh.border_color = accent
		bh.border_width_left = 3; bh.border_width_right = 3; bh.border_width_top = 3; bh.border_width_bottom = 3
		bh.shadow_color = Color(accent.r, accent.g, accent.b, 0.42)
		bh.shadow_size = 10

		add_theme_stylebox_override("normal", bn)
		add_theme_stylebox_override("hover", bh)
		add_theme_stylebox_override("pressed", bh)
		add_theme_stylebox_override("focus", bh)

		_hdr_norm = StyleBoxFlat.new()
		_hdr_norm.bg_color = Color(0.022, 0.028, 0.038, 0.96)
		_hdr_norm.border_color = accent
		_hdr_norm.border_width_left = 4
		_hdr_norm.content_margin_left = 16; _hdr_norm.content_margin_right = 14; _hdr_norm.content_margin_top = 6; _hdr_norm.content_margin_bottom = 6
		_hdr_hi = _hdr_norm.duplicate() as StyleBoxFlat
		_hdr_hi.bg_color = Color(accent.r * 0.28 + 0.03, accent.g * 0.20 + 0.03, accent.b * 0.16 + 0.04, 0.98)
		_hdr_hi.border_width_left = 6
		_sync_vis()

	func _sync_vis() -> void:
		if not _built or _hdr_panel == null or _hdr_norm == null:
			return
		var hi: bool = is_hovered() or has_focus()
		_hdr_panel.add_theme_stylebox_override("panel", _hdr_hi if hi else _hdr_norm)
		_title_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT if hi else SwUiTheme.HOLO_WHITE)


class _StarfieldBackdrop extends Control:
	var _stars: Array = []
	var _scroll_off: float = 0.0
	var _time: float = 0.0

	func _init() -> void:
		var rng := RandomNumberGenerator.new()
		rng.seed = 421977
		for _i in range(280):
			var depth: float = rng.randf_range(0.25, 1.0)
			var tint_pick: float = rng.randf()
			var col: Color = Color(0.95, 0.97, 1.0)
			if tint_pick < 0.20:
				col = Color(0.76, 0.88, 1.0)
			elif tint_pick < 0.34:
				col = Color(1.0, 0.92, 0.78)
			_stars.append({
				"x": rng.randf(),
				"y": rng.randf(),
				"r": rng.randf_range(0.7, 2.1) * depth,
				"d": depth,
				"ph": rng.randf_range(0.0, TAU),
				"sp": rng.randf_range(1.2, 3.8),
				"col": col,
			})

	func advance(delta: float, scroll_vel: float) -> void:
		_time += delta
		_scroll_off += scroll_vel * delta * 0.00018
		queue_redraw()

	func _draw() -> void:
		var w: float = maxf(1.0, size.x)
		var h: float = maxf(1.0, size.y)
		# Deep space midnight-black canvas
		draw_rect(Rect2(0.0, 0.0, w, h), Color(0.004, 0.006, 0.014, 1.0), true)
		# Subtle distant galactic nebula band
		draw_circle(Vector2(w * 0.25, h * 0.35), minf(w, h) * 0.42, Color(0.028, 0.052, 0.115, 0.12))
		draw_circle(Vector2(w * 0.76, h * 0.68), minf(w, h) * 0.38, Color(0.085, 0.050, 0.024, 0.09))
		for s in _stars:
			var d: float = float(s["d"])
			var sy: float = fposmod(float(s["y"]) - _scroll_off * d, 1.0) * h
			var sx: float = float(s["x"]) * w
			var tw: float = 0.62 + 0.38 * sin(_time * float(s["sp"]) + float(s["ph"]))
			var c: Color = s["col"] as Color
			var alpha: float = clampf((0.28 + 0.72 * d) * tw, 0.15, 1.0)
			var r: float = float(s["r"])
			draw_circle(Vector2(sx, sy), r, Color(c.r, c.g, c.b, alpha))
			if r > 1.55:
				draw_circle(Vector2(sx, sy), r * 2.1, Color(c.r, c.g, c.b, alpha * 0.18))
