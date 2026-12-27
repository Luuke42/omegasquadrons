class_name FlightHUD
extends CanvasLayer

const _HudIcons := preload("res://scripts/ui/sw_hud_icons.gd")

# Order42 / Battlefront II (2017) Vector Flight HUD + Pause/Settings + 6v6 Scoreboard & Rotation.
# ZERO trick-name or combo-line overlays anywhere over gameplay! Strictly 7-bit ASCII.

signal open_galaxy_map()
signal open_hangar()
signal ability_clicked(slot: int)
signal pause_toggled(is_paused: bool)
signal next_map_requested()
signal next_chronological_map_requested()
signal rematch_requested()
signal settings_changed()
signal splitscreen_settings_changed()
signal camera_toggle_requested()
signal mobile_gfx_changed()
signal mobile_controls_changed()
signal respawn_ship_confirmed(ship_id: String)

var split_pane_index: int = -1 # -1 = fullscreen, 0 = P1, 1 = P2
var _pane_tag: String = ""
var _input_hint_mode: String = "auto"

var _canvas: Control
var _title_text: String = "STARFIGHTER ASSAULT"
var _sub_text: String = ""
var _ship_name: String = "X-WING"
var _ally_tickets: int = 240
var _enemy_tickets: int = 240
var _max_tickets: int = 240
var _explorer_active: bool = false
var _explorer_engaged: bool = false
var _hull_frac: float = 1.0
var _shield_frac: float = 1.0
var _speed_frac: float = 0.62
var _heat_frac: float = 0.0
var _overheated: bool = false
var _boosting: bool = false
var _cds: Array[float] = [0.0, 0.0, 0.0]
var _ability_specs: Array = [
	{"label": "REPAIR", "max_cd": 14.0, "active": false, "accent": Color(0.28, 0.94, 0.56)},
	{"label": "BOOST", "max_cd": 7.5, "active": false, "accent": Color(0.36, 0.88, 1.0)},
	{"label": "TORPEDO", "max_cd": 8.5, "active": false, "accent": Color(1.0, 0.56, 0.34)},
]
var _fire_link_lbl: String = "DUAL"
var _contacts: Array = []
var _subsystems: Array = []
var _cam: Camera3D = null
var _player: Node3D = null
var _lead_info: Dictionary = {}
var _lock_target: Node3D = null
var _lock_progress: float = 0.0
var _missile_seeking: bool = false
var _missile_seek_target: Node3D = null
var _aim_stick: Vector2 = Vector2.ZERO
var _hit_confirm_t: float = 0.0
var _kill_confirm_t: float = 0.0
var _dmg_flash_t: float = 0.0
var _dmg_flash_cur: float = 0.0
var _dmg_flash_shield: bool = false
var _emp_static_t: float = 0.0
var _time: float = 0.0
var _alt_text: String = ""
var _battle_zone_active: bool = false
var _battle_zone_pos: Vector3 = Vector3(0.0, 0.0, -400.0)
var _battle_zone_guidance: bool = false
var _battle_zone_guidance_strength: float = 0.0
var _buzz_count: int = 0
var _notice_text: String = ""
var _notice_col: Color = Color(0.75, 0.92, 1.0)
var _notice_t: float = 0.0
var _alt_warning: bool = false
var _killfeed: Array[Dictionary] = []

# Rotating MP room telemetry
var _mp_timer_text: String = ""
var _mp_next_map: String = ""
var _mp_mode_label: String = ""
var _scoreboard_rows: Array = []
var _scoreboard_open: bool = false
var _intermission_open: bool = false
var _intermission_title: String = ""
var _intermission_sub: String = ""
var _paused: bool = false
var _cinematic_hud_hidden: bool = false
var _cockpit_mode: bool = false
var _cockpit_reticle_style: String = "ot_rebel"
var _cockpit_reticle_col: Color = Color(0.90, 0.72, 0.42, 0.88)

var _top_right: PanelContainer
var _cam_btn: _SwHudIconBtn
var _explorer_bar: HBoxContainer
var _neutral_lbl: Label
var _pause_overlay: Control
var _pause_resume_btn: Button
var _pause_close_btn: Button = null
var _pause_invert_btn: Button
var _pause_sens_lbl: Label
var _pause_auto_btn: Button
var _pause_auto_aim_btn: Button = null
var _pause_cam_btn: Button
var _pause_dpad_mode_btn: Button = null
var _pause_music_btn: Button = null
var _pause_fullscreen_btn: Button
var _pause_next_btn: Button
var _pause_next_chrono_btn: Button = null
var _pause_restart_btn: Button = null
var _pause_split_box: VBoxContainer
var _pause_split_layout_btn: Button
var _pause_p1_ctrl_btn: Button
var _pause_p2_ctrl_btn: Button
var _pause_p1_view_btn: Button
var _pause_p2_view_btn: Button
var _pause_scroll: ScrollContainer = null
var _pause_mobile_box: VBoxContainer
var _pause_mobile_ctrl_btn: Button
var _pause_mobile_gfx_btn: Button
var _pause_mobile_ui_btn: Button = null
var _pause_hint_lbl: Label
var _pause_btn_node: _SwHudIconBtn
var _map_btn_node: _SwHudIconBtn
var _hangar_btn_node: _SwHudIconBtn
var _scoreboard_overlay: Control
var _sb_scroll: ScrollContainer = null
var _sb_list_box: VBoxContainer
var _sb_title_lbl: Label
var _sb_close_btn: Button = null
var _sb_resume_btn: Button = null
var _intermission_overlay: Control
var _im_title_lbl: Label
var _im_sub_lbl: Label
var _im_sb_scroll: ScrollContainer = null
var _im_sb_list_box: VBoxContainer = null
var _im_menu_btn: Button = null
var _im_next_btn: Button
var _im_chrono_btn: Button = null
var _im_chrono_label: String = "NEXT IN TIMELINE"
var _im_hint_lbl: Label = null
var _respawn_overlay: Control = null
var _respawn_scroll: ScrollContainer = null
var _respawn_grid: GridContainer = null
var _respawn_hdr_lbl: Label = null
var _respawn_hint_lbl: Label = null
var _respawn_close_btn: Button = null
var _respawn_continue_btn: Button = null
var _respawn_default_sid: String = ""
var _respawn_open: bool = false
var _respawn_buttons: Array[Button] = []
var _respawn_focus_btn: Button = null
var _last_fs_state: bool = false

func _ready() -> void:
	# Keep HUD pause menu & resume inputs responsive while offline simulation is frozen (get_tree().paused = true).
	process_mode = Node.PROCESS_MODE_ALWAYS
	# Self-heal SwUiTheme in ResourceCache if updated live via an older base APK's OtaBoot
	var sw_chk: Variant = ResourceLoader.load("res://scripts/ui/sw_ui_theme.gd")
	if sw_chk != null and not sw_chk.has_method("draw_hud_icon"):
		ResourceLoader.load("res://scripts/ui/sw_ui_theme.gd", "", ResourceLoader.CACHE_MODE_IGNORE)
	layer = 20
	# Update HUD strictly AFTER PlayerStarfighter (-10), AI (-8), HyperspaceArrival (-5), and scene (5)
	process_priority = 10
	_canvas = _Order42Canvas.new()
	_canvas.hud = self
	_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_canvas)
	_build_buttons()
	_build_pause_overlay()
	_build_scoreboard_overlay()
	_build_intermission_overlay()
	_build_respawn_overlay()
	if get_viewport() != null and not get_viewport().size_changed.is_connected(_clamp_overlay_scroll_heights):
		get_viewport().size_changed.connect(_clamp_overlay_scroll_heights)

func _make_scroll_pass_recursive(node: Node) -> void:
	if node is Control:
		var c := node as Control
		if c.mouse_filter != Control.MOUSE_FILTER_IGNORE:
			c.mouse_filter = Control.MOUSE_FILTER_PASS
	for ch in node.get_children():
		_make_scroll_pass_recursive(ch)

func _panel_style(_border_col: Color, alpha: float = 0.86) -> StyleBoxFlat:
	return SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, alpha, 0, 0, 2)

func _is_fullscreen_enabled() -> bool:
	var v = SquadronState.get("fullscreen_enabled")
	if v != null:
		return bool(v)
	var m := DisplayServer.window_get_mode()
	return m == DisplayServer.WINDOW_MODE_FULLSCREEN or m == DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN

func _apply_controller_focus_ring_btn(btn: Button, is_primary: bool = false) -> void:
	if btn == null or not is_instance_valid(btn):
		return
	var focus_bg: Color = Color(0.86, 0.54, 0.16, 0.98) if is_primary else Color(0.16, 0.19, 0.23, 0.96)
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
			var is_prim: bool = (b == _pause_resume_btn or b == _im_menu_btn or b == _im_chrono_btn or b == _respawn_continue_btn or b == _sb_resume_btn)
			_apply_controller_focus_ring_btn(b, is_prim)
	for ch in node.get_children():
		_apply_controller_focus_rings_recursive(ch)

func _is_descendant_of(node: Node, ancestor: Node) -> bool:
	if node == null or ancestor == null:
		return false
	var cur: Node = node
	while cur != null:
		if cur == ancestor:
			return true
		cur = cur.get_parent()
	return false

func _focus_pause_resume() -> void:
	if _paused and _pause_resume_btn != null and is_instance_valid(_pause_resume_btn) and _pause_resume_btn.is_visible_in_tree():
		_pause_resume_btn.grab_focus()

func _focus_intermission_btn() -> void:
	if not _intermission_open:
		return
	if _im_menu_btn != null and is_instance_valid(_im_menu_btn) and _im_menu_btn.is_visible_in_tree():
		_im_menu_btn.grab_focus()
	elif _im_next_btn != null and is_instance_valid(_im_next_btn) and _im_next_btn.is_visible_in_tree():
		_im_next_btn.grab_focus()

func _focus_scoreboard_btn() -> void:
	if _scoreboard_open and not _intermission_open and _sb_resume_btn != null and is_instance_valid(_sb_resume_btn) and _sb_resume_btn.is_visible_in_tree():
		_sb_resume_btn.grab_focus()

func _focus_respawn_btn() -> void:
	if _respawn_open and _respawn_focus_btn != null and is_instance_valid(_respawn_focus_btn) and not _respawn_focus_btn.disabled and _respawn_focus_btn.is_visible_in_tree():
		_respawn_focus_btn.grab_focus()

func _input(event: InputEvent) -> void:
	if _respawn_open and _respawn_overlay != null and _respawn_overlay.visible:
		if event is InputEventKey and (event as InputEventKey).pressed and (event as InputEventKey).physical_keycode == KEY_ESCAPE:
			get_viewport().set_input_as_handled()
			return
		if event is InputEventJoypadButton and (event as InputEventJoypadButton).pressed:
			var rjb := event as InputEventJoypadButton
			if rjb.button_index == JOY_BUTTON_B:
				get_viewport().set_input_as_handled()
				return
			if rjb.button_index == JOY_BUTTON_START:
				_confirm_default_respawn()
				get_viewport().set_input_as_handled()
				return
		if event.is_action_pressed("ui_cancel"):
			get_viewport().set_input_as_handled()
			return
		var is_pad_rs: bool = ((event is InputEventJoypadButton) and (event as InputEventJoypadButton).pressed) or ((event is InputEventJoypadMotion) and absf((event as InputEventJoypadMotion).axis_value) > 0.35)
		if is_pad_rs:
			var foc_rs := get_viewport().gui_get_focus_owner()
			if foc_rs == null or not _is_descendant_of(foc_rs, _respawn_overlay):
				_focus_respawn_btn()
		return
	if _intermission_open and _intermission_overlay != null and _intermission_overlay.visible:
		if event is InputEventKey and (event as InputEventKey).pressed and not (event as InputEventKey).echo and (event as InputEventKey).physical_keycode == KEY_ESCAPE:
			FlightAudio.play_sfx("ui_click", -10.0)
			get_viewport().set_input_as_handled()
			open_hangar.emit()
			return
		if event is InputEventJoypadButton and (event as InputEventJoypadButton).pressed:
			var ijb := event as InputEventJoypadButton
			if ijb.button_index == JOY_BUTTON_B:
				FlightAudio.play_sfx("ui_click", -10.0)
				get_viewport().set_input_as_handled()
				open_hangar.emit()
				return
			if ijb.button_index == JOY_BUTTON_DPAD_UP and _im_sb_scroll != null:
				_im_sb_scroll.scroll_vertical = maxi(0, _im_sb_scroll.scroll_vertical - 32)
				get_viewport().set_input_as_handled()
				return
			if ijb.button_index == JOY_BUTTON_DPAD_DOWN and _im_sb_scroll != null:
				_im_sb_scroll.scroll_vertical += 32
				get_viewport().set_input_as_handled()
				return
		if event.is_action_pressed("ui_cancel"):
			FlightAudio.play_sfx("ui_click", -10.0)
			get_viewport().set_input_as_handled()
			open_hangar.emit()
			return
		var is_pad_im: bool = ((event is InputEventJoypadButton) and (event as InputEventJoypadButton).pressed) or ((event is InputEventJoypadMotion) and absf((event as InputEventJoypadMotion).axis_value) > 0.35)
		if is_pad_im:
			var foc_im := get_viewport().gui_get_focus_owner()
			if foc_im == null or not _is_descendant_of(foc_im, _intermission_overlay):
				_focus_intermission_btn()
		return
	if _paused and _pause_overlay != null and _pause_overlay.visible:
		# Handled by _PauseKeyRelay attached directly to _pause_overlay so it works
		# both in single-viewport mode and when reparented to _shared_overlay_layer in splitscreen.
		return
	elif _scoreboard_open and _scoreboard_overlay != null and _scoreboard_overlay.visible:
		if event is InputEventJoypadButton and (event as InputEventJoypadButton).pressed and (event as InputEventJoypadButton).button_index == JOY_BUTTON_B:
			set_scoreboard_open(false)
			get_viewport().set_input_as_handled()
			return
		if event.is_action_pressed("ui_cancel"):
			set_scoreboard_open(false)
			get_viewport().set_input_as_handled()
			return
		var is_pad_sb: bool = ((event is InputEventJoypadButton) and (event as InputEventJoypadButton).pressed) or ((event is InputEventJoypadMotion) and absf((event as InputEventJoypadMotion).axis_value) > 0.35)
		if is_pad_sb:
			var foc_sb := get_viewport().gui_get_focus_owner()
			if foc_sb == null or not _is_descendant_of(foc_sb, _scoreboard_overlay):
				_focus_scoreboard_btn()

func _build_buttons() -> void:
	var th := SwUiTheme.build_theme()
	_top_right = PanelContainer.new()
	_top_right.theme = th
	_top_right.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	var is_mob := SquadronState.is_mobile_platform()
	var btn_w := 44 if is_mob else 34
	var btn_h := 40 if is_mob else 28
	var sep_w := 3 if is_mob else 4
	_top_right.offset_left = -212 if is_mob else -184
	_top_right.offset_top = 8 if is_mob else 12
	_top_right.offset_right = -10 if is_mob else -16
	_top_right.offset_bottom = 56 if is_mob else 48
	if is_mob:
		_top_right.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	var tr_panel_sb := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.80, 0, 0, 2)
	tr_panel_sb.content_margin_left = 5 if is_mob else 6
	tr_panel_sb.content_margin_right = 5 if is_mob else 6
	tr_panel_sb.content_margin_top = 4
	tr_panel_sb.content_margin_bottom = 4
	_top_right.add_theme_stylebox_override("panel", tr_panel_sb)
	add_child(_top_right)

	var trh := HBoxContainer.new()
	trh.alignment = BoxContainer.ALIGNMENT_END
	trh.add_theme_constant_override("separation", 3 if is_mob else 4)
	_top_right.add_child(trh)

	_cam_btn = _SwHudIconBtn.new()
	_cam_btn.icon_kind = "cam_far"
	_cam_btn.icon_state = 0
	_cam_btn.icon_radius = 10.5 if is_mob else 8.5
	_cam_btn.text = ""
	_cam_btn.tooltip_text = "Camera [C / Select]"
	_cam_btn.focus_mode = Control.FOCUS_NONE
	_cam_btn.custom_minimum_size = Vector2(btn_w, btn_h)
	SwUiTheme.style_button(_cam_btn, false, false)
	_cam_btn.pressed.connect(func(): camera_toggle_requested.emit())
	trh.add_child(_cam_btn)

	var sep1 := _SwTickDivider.new(); sep1.custom_minimum_size = Vector2(sep_w, 18); trh.add_child(sep1)

	var pause_btn := _SwHudIconBtn.new()
	pause_btn.icon_kind = "pause"
	pause_btn.icon_radius = 10.0 if is_mob else 8.0
	pause_btn.text = ""
	pause_btn.tooltip_text = "Pause [ESC / Start]"
	pause_btn.focus_mode = Control.FOCUS_NONE
	pause_btn.custom_minimum_size = Vector2(btn_w, btn_h)
	SwUiTheme.style_button(pause_btn, false, is_mob)
	pause_btn.pressed.connect(func(): set_pause_open(not is_pause_open()))
	trh.add_child(pause_btn)
	_pause_btn_node = pause_btn

	var sep2 := _SwTickDivider.new(); sep2.custom_minimum_size = Vector2(sep_w, 18); trh.add_child(sep2)

	var map_btn := _SwHudIconBtn.new()
	map_btn.icon_kind = "map"
	map_btn.icon_radius = 10.5 if is_mob else 8.5
	map_btn.text = ""
	map_btn.tooltip_text = "Map [M]"
	map_btn.focus_mode = Control.FOCUS_NONE
	map_btn.custom_minimum_size = Vector2(btn_w, btn_h)
	SwUiTheme.style_button(map_btn, false, false)
	map_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		open_galaxy_map.emit()
	)
	trh.add_child(map_btn)
	_map_btn_node = map_btn

	var sep3 := _SwTickDivider.new(); sep3.custom_minimum_size = Vector2(sep_w, 18); trh.add_child(sep3)

	var h_btn := _SwHudIconBtn.new()
	h_btn.icon_kind = "hangar"
	h_btn.icon_radius = 10.5 if is_mob else 8.5
	h_btn.text = ""
	h_btn.tooltip_text = "Hangar"
	h_btn.focus_mode = Control.FOCUS_NONE
	h_btn.custom_minimum_size = Vector2(btn_w, btn_h)
	SwUiTheme.style_button(h_btn, false, false)
	h_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		open_hangar.emit()
	)
	trh.add_child(h_btn)
	_hangar_btn_node = h_btn

	_explorer_bar = HBoxContainer.new()
	_explorer_bar.theme = th
	_explorer_bar.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_explorer_bar.offset_top = 86
	_explorer_bar.offset_bottom = 114
	_explorer_bar.alignment = BoxContainer.ALIGNMENT_CENTER
	_explorer_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_explorer_bar.visible = false
	add_child(_explorer_bar)

	var n_panel := PanelContainer.new()
	n_panel.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.84, 0, 0, 2))
	_neutral_lbl = Label.new()
	_neutral_lbl.text = "OBSERVER - NEUTRAL"
	_neutral_lbl.add_theme_font_size_override("font_size", 11)
	_neutral_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	n_panel.add_child(_neutral_lbl)
	_explorer_bar.add_child(n_panel)

func _build_pause_overlay() -> void:
	_pause_overlay = ColorRect.new()
	_pause_overlay.process_mode = Node.PROCESS_MODE_ALWAYS
	_pause_overlay.theme = SwUiTheme.build_theme()
	_pause_overlay.color = Color(0.010, 0.012, 0.016, 0.78)
	_pause_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_pause_overlay.visible = false
	add_child(_pause_overlay)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	_pause_overlay.add_child(center)

	var panel := PanelContainer.new()
	var is_mob_p := SquadronState.is_mobile_platform()
	panel.custom_minimum_size = Vector2(456 if is_mob_p else 448, 0)
	panel.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.92, 0, 0, 2))
	center.add_child(panel)

	var outer_vb := VBoxContainer.new()
	outer_vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	outer_vb.add_theme_constant_override("separation", 6 if is_mob_p else 8)
	panel.add_child(outer_vb)

	# PINNED HEADER (always visible outside scroll region)
	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 6)
	outer_vb.add_child(hdr_row)

	var phdr := _SwOverlayHeader.new()
	phdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	phdr.custom_minimum_size = Vector2(360, 44)
	phdr.aurebesh_text = "PAUSE"
	phdr.title_text = "F L I G H T   P A U S E D"
	hdr_row.add_child(phdr)

	_pause_close_btn = Button.new()
	_pause_close_btn.text = "X"
	_pause_close_btn.custom_minimum_size = Vector2(44 if is_mob_p else 38, 44 if is_mob_p else 38)
	_pause_close_btn.add_theme_font_size_override("font_size", 16 if is_mob_p else 14)
	_pause_close_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_pause_close_btn, true, false)
	_pause_close_btn.pressed.connect(func(): set_pause_open(false))
	hdr_row.add_child(_pause_close_btn)

	# TOUCH-FRIENDLY SCROLL REGION (scroll_deadzone=12, follow_focus=true, child buttons MOUSE_FILTER_PASS)
	_pause_scroll = ScrollContainer.new()
	_pause_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_pause_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_pause_scroll.scroll_deadzone = 12
	_pause_scroll.follow_focus = true
	outer_vb.add_child(_pause_scroll)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 6 if is_mob_p else 8)
	_pause_scroll.add_child(vb)

	_pause_invert_btn = Button.new()
	_pause_invert_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_invert_btn.add_theme_font_size_override("font_size", 13)
		_pause_invert_btn.clip_text = true
	_pause_invert_btn.focus_mode = Control.FOCUS_ALL
	_pause_invert_btn.pressed.connect(func():
		SquadronState.invert_flight_y = not SquadronState.invert_flight_y
		SquadronState.save_settings()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	vb.add_child(_pause_invert_btn)

	var sens_row := HBoxContainer.new()
	sens_row.add_theme_constant_override("separation", 8)
	vb.add_child(sens_row)
	var s_dec := Button.new()
	s_dec.text = "SENS -"
	s_dec.custom_minimum_size = Vector2(96 if is_mob_p else 88, 40 if is_mob_p else 34)
	if is_mob_p:
		s_dec.add_theme_font_size_override("font_size", 13)
	s_dec.focus_mode = Control.FOCUS_ALL
	s_dec.pressed.connect(func():
		SquadronState.mouse_sensitivity = clampf(SquadronState.mouse_sensitivity - 0.15, 0.3, 2.5)
		SquadronState.save_settings()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	sens_row.add_child(s_dec)
	_pause_sens_lbl = Label.new()
	_pause_sens_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_sens_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	if is_mob_p:
		_pause_sens_lbl.add_theme_font_size_override("font_size", 13)
	sens_row.add_child(_pause_sens_lbl)
	var s_inc := Button.new()
	s_inc.text = "SENS +"
	s_inc.custom_minimum_size = Vector2(96 if is_mob_p else 88, 40 if is_mob_p else 34)
	if is_mob_p:
		s_inc.add_theme_font_size_override("font_size", 13)
	s_inc.focus_mode = Control.FOCUS_ALL
	s_inc.pressed.connect(func():
		SquadronState.mouse_sensitivity = clampf(SquadronState.mouse_sensitivity + 0.15, 0.3, 2.5)
		SquadronState.save_settings()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	sens_row.add_child(s_inc)

	_pause_auto_btn = Button.new()
	_pause_auto_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_auto_btn.add_theme_font_size_override("font_size", 13)
		_pause_auto_btn.clip_text = true
	_pause_auto_btn.focus_mode = Control.FOCUS_ALL
	_pause_auto_btn.pressed.connect(func():
		SquadronState.auto_level_roll = not SquadronState.auto_level_roll
		SquadronState.save_settings()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	vb.add_child(_pause_auto_btn)

	_pause_auto_aim_btn = Button.new()
	_pause_auto_aim_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_auto_aim_btn.add_theme_font_size_override("font_size", 13)
		_pause_auto_aim_btn.clip_text = true
	_pause_auto_aim_btn.focus_mode = Control.FOCUS_ALL
	_pause_auto_aim_btn.pressed.connect(func():
		if SquadronState.has_method("toggle_mobile_auto_aim"):
			SquadronState.toggle_mobile_auto_aim()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	vb.add_child(_pause_auto_aim_btn)

	_pause_cam_btn = Button.new()
	_pause_cam_btn.text = "VIEW [C/SEL]: FAR"
	_pause_cam_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_cam_btn.add_theme_font_size_override("font_size", 13)
		_pause_cam_btn.clip_text = true
	_pause_cam_btn.focus_mode = Control.FOCUS_ALL
	_pause_cam_btn.pressed.connect(func():
		if _player != null and is_instance_valid(_player) and _player.has_method("cycle_camera"):
			_player.call("cycle_camera")
			_refresh_pause_labels()
	)
	vb.add_child(_pause_cam_btn)

	_pause_dpad_mode_btn = Button.new()
	_pause_dpad_mode_btn.text = "D-PAD: LOOK AROUND"
	_pause_dpad_mode_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_dpad_mode_btn.add_theme_font_size_override("font_size", 13)
		_pause_dpad_mode_btn.clip_text = true
	_pause_dpad_mode_btn.focus_mode = Control.FOCUS_ALL
	_pause_dpad_mode_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		if SquadronState.has_method("toggle_dpad_mode"):
			SquadronState.toggle_dpad_mode()
		_refresh_pause_labels()
		settings_changed.emit()
	)
	vb.add_child(_pause_dpad_mode_btn)

	_pause_music_btn = Button.new()
	_pause_music_btn.text = "MUSIC [M]: ON"
	_pause_music_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_music_btn.add_theme_font_size_override("font_size", 13)
	_pause_music_btn.focus_mode = Control.FOCUS_ALL
	_pause_music_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_click", -10.0)
		SquadronState.toggle_music_muted()
		_refresh_pause_labels()
	)
	vb.add_child(_pause_music_btn)

	if not is_mob_p:
		_pause_fullscreen_btn = Button.new()
		_pause_fullscreen_btn.custom_minimum_size = Vector2(0, 36)
		_pause_fullscreen_btn.focus_mode = Control.FOCUS_ALL
		_pause_fullscreen_btn.pressed.connect(func():
			FlightAudio.play_sfx("ui_click", -10.0)
			if SquadronState.has_method("toggle_fullscreen"):
				SquadronState.call("toggle_fullscreen")
			else:
				var cur_fs := _is_fullscreen_enabled()
				DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED if cur_fs else DisplayServer.WINDOW_MODE_FULLSCREEN)
			_refresh_pause_labels()
		)
		vb.add_child(_pause_fullscreen_btn)

	_pause_next_btn = Button.new()
	_pause_next_btn.text = "SKIP TO NEXT MAP [F6]"
	_pause_next_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_next_btn.add_theme_font_size_override("font_size", 13)
	_pause_next_btn.focus_mode = Control.FOCUS_ALL
	_pause_next_btn.visible = false
	_pause_next_btn.pressed.connect(func():
		set_pause_open(false)
		next_map_requested.emit()
	)
	vb.add_child(_pause_next_btn)

	_pause_next_chrono_btn = Button.new()
	_pause_next_chrono_btn.text = "NEXT BATTLE (CHOOSE SHIP)"
	_pause_next_chrono_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_next_chrono_btn.add_theme_font_size_override("font_size", 13)
	_pause_next_chrono_btn.focus_mode = Control.FOCUS_ALL
	_pause_next_chrono_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		set_pause_open(false)
		next_chronological_map_requested.emit()
	)
	vb.add_child(_pause_next_chrono_btn)

	_pause_restart_btn = Button.new()
	_pause_restart_btn.text = "RESTART BATTLE"
	_pause_restart_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 36)
	if is_mob_p:
		_pause_restart_btn.add_theme_font_size_override("font_size", 13)
	_pause_restart_btn.focus_mode = Control.FOCUS_ALL
	_pause_restart_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		set_pause_open(false)
		rematch_requested.emit()
	)
	vb.add_child(_pause_restart_btn)

	_pause_split_box = VBoxContainer.new()
	_pause_split_box.add_theme_constant_override("separation", 6)
	_pause_split_box.visible = false
	vb.add_child(_pause_split_box)

	var sp_hdr := Label.new()
	sp_hdr.text = "2-PLAYER SPLITSCREEN & CONTROLLER"
	sp_hdr.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sp_hdr.add_theme_font_size_override("font_size", 10)
	sp_hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	_pause_split_box.add_child(sp_hdr)

	_pause_split_layout_btn = Button.new()
	_pause_split_layout_btn.custom_minimum_size = Vector2(0, 32)
	_pause_split_layout_btn.focus_mode = Control.FOCUS_ALL
	_pause_split_layout_btn.pressed.connect(func():
		SquadronState.splitscreen_layout = "vertical" if SquadronState.splitscreen_layout == "horizontal" else "horizontal"
		SquadronState.save_settings()
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	_pause_split_box.add_child(_pause_split_layout_btn)

	var ctrl_row := HBoxContainer.new()
	ctrl_row.add_theme_constant_override("separation", 6)
	_pause_split_box.add_child(ctrl_row)

	_pause_p1_ctrl_btn = Button.new()
	_pause_p1_ctrl_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_p1_ctrl_btn.custom_minimum_size = Vector2(0, 32)
	_pause_p1_ctrl_btn.focus_mode = Control.FOCUS_ALL
	_pause_p1_ctrl_btn.add_theme_font_size_override("font_size", 10)
	_pause_p1_ctrl_btn.pressed.connect(func():
		SquadronState.cycle_player_input_device(0)
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	ctrl_row.add_child(_pause_p1_ctrl_btn)

	_pause_p2_ctrl_btn = Button.new()
	_pause_p2_ctrl_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_p2_ctrl_btn.custom_minimum_size = Vector2(0, 32)
	_pause_p2_ctrl_btn.focus_mode = Control.FOCUS_ALL
	_pause_p2_ctrl_btn.add_theme_font_size_override("font_size", 10)
	_pause_p2_ctrl_btn.pressed.connect(func():
		SquadronState.cycle_player_input_device(1)
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	ctrl_row.add_child(_pause_p2_ctrl_btn)

	var swap_btn := Button.new()
	swap_btn.text = "SWAP CONTROLLERS (P1 <-> P2)"
	swap_btn.custom_minimum_size = Vector2(0, 30)
	swap_btn.focus_mode = Control.FOCUS_ALL
	swap_btn.add_theme_font_size_override("font_size", 10)
	swap_btn.pressed.connect(func():
		SquadronState.swap_player_controllers()
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	_pause_split_box.add_child(swap_btn)

	var view_row := HBoxContainer.new()
	view_row.add_theme_constant_override("separation", 6)
	_pause_split_box.add_child(view_row)

	_pause_p1_view_btn = Button.new()
	_pause_p1_view_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_p1_view_btn.custom_minimum_size = Vector2(0, 30)
	_pause_p1_view_btn.focus_mode = Control.FOCUS_ALL
	_pause_p1_view_btn.add_theme_font_size_override("font_size", 10)
	_pause_p1_view_btn.pressed.connect(func():
		SquadronState.cycle_default_cam_mode(0)
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	view_row.add_child(_pause_p1_view_btn)

	_pause_p2_view_btn = Button.new()
	_pause_p2_view_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_pause_p2_view_btn.custom_minimum_size = Vector2(0, 30)
	_pause_p2_view_btn.focus_mode = Control.FOCUS_ALL
	_pause_p2_view_btn.add_theme_font_size_override("font_size", 10)
	_pause_p2_view_btn.pressed.connect(func():
		SquadronState.cycle_default_cam_mode(1)
		_refresh_pause_labels()
		splitscreen_settings_changed.emit()
	)
	view_row.add_child(_pause_p2_view_btn)

	_pause_mobile_box = VBoxContainer.new()
	_pause_mobile_box.add_theme_constant_override("separation", 6)
	_pause_mobile_box.visible = SquadronState.is_mobile_platform() or SquadronState.mobile_control_mode == "touch"
	vb.add_child(_pause_mobile_box)

	var mob_hdr := Label.new()
	mob_hdr.text = "MOBILE CONTROLS & GRAPHICS"
	mob_hdr.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	mob_hdr.add_theme_font_size_override("font_size", 12 if is_mob_p else 10)
	mob_hdr.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	_pause_mobile_box.add_child(mob_hdr)

	_pause_mobile_ctrl_btn = Button.new()
	_pause_mobile_ctrl_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 34)
	if is_mob_p:
		_pause_mobile_ctrl_btn.add_theme_font_size_override("font_size", 13)
	_pause_mobile_ctrl_btn.focus_mode = Control.FOCUS_ALL
	_pause_mobile_ctrl_btn.pressed.connect(func():
		SquadronState.cycle_mobile_control_mode()
		_refresh_pause_labels()
		mobile_controls_changed.emit()
	)
	_pause_mobile_box.add_child(_pause_mobile_ctrl_btn)

	_pause_mobile_gfx_btn = Button.new()
	_pause_mobile_gfx_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 34)
	if is_mob_p:
		_pause_mobile_gfx_btn.add_theme_font_size_override("font_size", 13)
	_pause_mobile_gfx_btn.focus_mode = Control.FOCUS_ALL
	_pause_mobile_gfx_btn.pressed.connect(func():
		SquadronState.cycle_mobile_gfx_quality()
		_refresh_pause_labels()
		mobile_gfx_changed.emit()
	)
	_pause_mobile_box.add_child(_pause_mobile_gfx_btn)

	_pause_mobile_ui_btn = Button.new()
	_pause_mobile_ui_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 34)
	if is_mob_p:
		_pause_mobile_ui_btn.add_theme_font_size_override("font_size", 13)
	_pause_mobile_ui_btn.focus_mode = Control.FOCUS_ALL
	_pause_mobile_ui_btn.pressed.connect(func():
		SquadronState.cycle_mobile_ui_scale_mode()
		_refresh_pause_labels()
		_clamp_pause_scroll_height()
		call_deferred("_clamp_pause_scroll_height")
		mobile_gfx_changed.emit()
	)
	_pause_mobile_box.add_child(_pause_mobile_ui_btn)

	var hint := Label.new()
	hint.text = "KBM: Mouse=Aim | W/S=Throttle | A/D=Roll | Shift=Boost/Drift | X/F1-F4=Power | Q/R/E=Skills | C=Cam | U=Link | F=Wings | L=Lights\nPAD: L3=Boost/Drift | L1/R1=Skills | X/A=Power (Hold=HUD) | Tri/Y=Lights | Cir/B=FireMode | Sqr/X=Wings/Land | Sel=Cam | D-Pad=Look/Power | R3=Look"
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint.add_theme_font_size_override("font_size", 12 if is_mob_p else 10)
	hint.add_theme_color_override("font_color", SwUiTheme.TEXT_SOFT)
	vb.add_child(hint)
	_pause_hint_lbl = hint

	var leave_btn := Button.new()
	leave_btn.text = "RETURN TO HANGAR / MAIN MENU"
	leave_btn.custom_minimum_size = Vector2(0, 40 if is_mob_p else 38)
	if is_mob_p:
		leave_btn.add_theme_font_size_override("font_size", 13)
	leave_btn.focus_mode = Control.FOCUS_ALL
	leave_btn.pressed.connect(func():
		set_pause_open(false)
		open_hangar.emit()
	)
	vb.add_child(leave_btn)

	_make_scroll_pass_recursive(vb)

	# PINNED FOOTER (always visible outside scroll region - player can never get trapped!)
	var p_foot := HBoxContainer.new()
	p_foot.add_theme_constant_override("separation", 8)
	outer_vb.add_child(p_foot)

	var res_btn := Button.new()
	res_btn.text = "RESUME" if is_mob_p else "RESUME [ESC]"
	res_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	res_btn.custom_minimum_size = Vector2(0, 46 if is_mob_p else 40)
	res_btn.add_theme_font_size_override("font_size", 15 if is_mob_p else 13)
	res_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(res_btn, false, true)
	res_btn.pressed.connect(func(): set_pause_open(false))
	p_foot.add_child(res_btn)
	_pause_resume_btn = res_btn

	_clamp_overlay_scroll_heights()
	_refresh_pause_labels()
	_apply_controller_focus_rings_recursive(_pause_overlay)
	var pause_relay := _PauseKeyRelay.new()
	pause_relay.hud = self
	_pause_overlay.add_child(pause_relay)

func _handle_pause_overlay_input(event: InputEvent) -> void:
	if not _paused or _pause_overlay == null or not _pause_overlay.visible:
		return
	var vp := _pause_overlay.get_viewport()
	if vp == null:
		vp = get_viewport()
	if event is InputEventKey and (event as InputEventKey).pressed and not (event as InputEventKey).echo and (event as InputEventKey).physical_keycode == KEY_ESCAPE:
		set_pause_open(false)
		if vp != null:
			vp.set_input_as_handled()
		return
	if event is InputEventJoypadButton and (event as InputEventJoypadButton).pressed:
		var pjb := event as InputEventJoypadButton
		if pjb.button_index == JOY_BUTTON_B or pjb.button_index == JOY_BUTTON_START:
			set_pause_open(false)
			if vp != null:
				vp.set_input_as_handled()
			return
	if event.is_action_pressed("ui_cancel"):
		set_pause_open(false)
		if vp != null:
			vp.set_input_as_handled()
		return
	var is_pad: bool = ((event is InputEventJoypadButton) and (event as InputEventJoypadButton).pressed) or ((event is InputEventJoypadMotion) and absf((event as InputEventJoypadMotion).axis_value) > 0.35)
	if is_pad and vp != null:
		var foc_p := vp.gui_get_focus_owner()
		if foc_p == null or not _is_descendant_of(foc_p, _pause_overlay):
			_focus_pause_resume()

func _clamp_pause_scroll_height() -> void:
	_clamp_overlay_scroll_heights()

func _clamp_overlay_scroll_heights() -> void:
	var vh: float = 600.0
	if get_viewport() != null:
		vh = maxf(320.0, get_viewport().get_visible_rect().size.y)
	if _pause_scroll != null and is_instance_valid(_pause_scroll):
		_pause_scroll.custom_minimum_size = Vector2(420.0, clampf(vh - 164.0, 140.0, 440.0))
	if _respawn_scroll != null and is_instance_valid(_respawn_scroll):
		var rw: float = 532.0 if SquadronState.is_mobile_platform() else 656.0
		_respawn_scroll.custom_minimum_size = Vector2(rw, clampf(vh - 216.0, 130.0, 340.0))
	if _sb_scroll != null and is_instance_valid(_sb_scroll):
		var sw: float = 610.0 if SquadronState.is_mobile_platform() else 648.0
		_sb_scroll.custom_minimum_size = Vector2(sw, clampf(vh - 236.0, 120.0, 340.0))
	if _im_sb_scroll != null and is_instance_valid(_im_sb_scroll):
		var imw: float = 610.0 if SquadronState.is_mobile_platform() else 660.0
		_im_sb_scroll.custom_minimum_size = Vector2(imw, clampf(vh - 300.0, 108.0, 260.0))

func _refresh_pause_labels() -> void:
	_last_fs_state = _is_fullscreen_enabled()
	if _pause_invert_btn != null:
		_pause_invert_btn.text = "INVERT Y-AXIS [I]: " + ("ON (FLIGHT YOKE)" if SquadronState.invert_flight_y else "OFF (STANDARD)")
	if _pause_sens_lbl != null:
		_pause_sens_lbl.text = "MOUSE SENS: %.2fx" % SquadronState.mouse_sensitivity
	if _pause_auto_btn != null:
		_pause_auto_btn.text = "AUTO-BANK / LEVEL: " + ("ON" if SquadronState.auto_level_roll else "OFF")
	if _pause_auto_aim_btn != null:
		var aa_lbl: String = SquadronState.get_mobile_auto_aim_label() if SquadronState.has_method("get_mobile_auto_aim_label") else ("ON" if bool(SquadronState.get("mobile_auto_aim")) else "OFF")
		_pause_auto_aim_btn.text = "AUTO-AIM: " + aa_lbl
	if _pause_music_btn != null:
		_pause_music_btn.text = "MUSIC [M]: OFF" if SquadronState.music_muted else "MUSIC [M]: ON"
	if _pause_fullscreen_btn != null:
		_pause_fullscreen_btn.text = "FULLSCREEN [F11]: " + ("ON" if _last_fs_state else "OFF")
	if _pause_next_btn != null:
		_pause_next_btn.visible = SquadronState.mp_rotating_mode
	if _pause_next_chrono_btn != null:
		_pause_next_chrono_btn.visible = (not NetClient.is_online()) and (not SquadronState.mp_rotating_mode)
		_pause_next_chrono_btn.text = _im_chrono_label if (_im_chrono_label != "NEXT IN TIMELINE") else "NEXT BATTLE (CHOOSE SHIP)"
	if _pause_restart_btn != null:
		_pause_restart_btn.visible = not NetClient.is_online()
	if _pause_split_box != null:
		_pause_split_box.visible = SquadronState.splitscreen_enabled
	if _pause_split_layout_btn != null:
		_pause_split_layout_btn.text = "SPLIT: HORIZONTAL (TOP/BOT)" if SquadronState.splitscreen_layout == "horizontal" else "SPLIT: VERTICAL (LEFT/RIGHT)"
	if _pause_cam_btn != null:
		_pause_cam_btn.text = "VIEW [C/SEL]: " + SquadronState.get_cam_mode_label(SquadronState.default_cam_mode) + "  (FAR/NEAR/COCKPIT)"
	if _pause_dpad_mode_btn != null:
		var dp_lbl: String = SquadronState.get_dpad_mode_label() if SquadronState.has_method("get_dpad_mode_label") else "LOOK AROUND"
		_pause_dpad_mode_btn.text = "D-PAD: " + dp_lbl + ("  (UP=ENG L=WPN R=SHD DN=BAL)" if SquadronState.dpad_mode == "power" else "  (4-WAY LOOK AROUND)")
	if _pause_p1_ctrl_btn != null:
		_pause_p1_ctrl_btn.text = "P1: " + SquadronState.get_input_device_label(SquadronState.p1_input_device, true)
	if _pause_p2_ctrl_btn != null:
		_pause_p2_ctrl_btn.text = "P2: " + SquadronState.get_input_device_label(SquadronState.p2_input_device, true)
	if _pause_p1_view_btn != null:
		_pause_p1_view_btn.text = "P1 VIEW: " + SquadronState.get_cam_mode_label(SquadronState.default_cam_mode)
	if _pause_p2_view_btn != null:
		_pause_p2_view_btn.text = "P2 VIEW: " + SquadronState.get_cam_mode_label(SquadronState.p2_cam_mode)
	if _pause_mobile_box != null:
		_pause_mobile_box.visible = SquadronState.is_mobile_platform() or SquadronState.mobile_control_mode == "touch"
	if _pause_mobile_ctrl_btn != null:
		_pause_mobile_ctrl_btn.text = "INPUT: " + SquadronState.get_mobile_control_label()
	if _pause_mobile_gfx_btn != null:
		_pause_mobile_gfx_btn.text = "MOBILE GFX: " + SquadronState.get_mobile_gfx_label()
	if _pause_mobile_ui_btn != null:
		_pause_mobile_ui_btn.text = "UI SCALE: " + SquadronState.get_mobile_ui_scale_label()
	if _pause_hint_lbl != null:
		if SquadronState.is_mobile_platform():
			_pause_hint_lbl.text = "Left Stick=Throttle+Roll | Right Stick=Aim | Top Buttons=Fire & Skills\nConnect Bluetooth/USB Gamepad to Auto-Switch"
		else:
			_pause_hint_lbl.text = "KBM: Mouse=Aim | W/S=Throttle | A/D=Roll | Shift=Boost/Drift | X/F1-F4=Power | Q/R/E=Skills | C=Cam | U=Link | F=Wings | L=Lights\nPAD: L3=Boost/Drift | L1/R1=Skills | X/A=Power (Hold=HUD) | Tri/Y=Lights | Cir/B=FireMode | Sqr/X=Wings/Land | Sel=Cam | D-Pad=Look/Power | R3=Look"

func set_input_hint_mode(mode: String) -> void:
	_input_hint_mode = mode
	if _pause_btn_node != null:
		var is_mob_h: bool = SquadronState.is_mobile_platform() or mode == "touch"
		SwUiTheme.style_button(_pause_btn_node, false, is_mob_h)
		_pause_btn_node.queue_redraw()
	if _map_btn_node != null:
		_map_btn_node.queue_redraw()
	_refresh_pause_labels()

func set_split_pane(idx: int, tag_text: String, inp_dev: String, show_top_buttons: bool) -> void:
	split_pane_index = idx
	_pane_tag = tag_text
	_input_hint_mode = inp_dev
	if _top_right != null:
		_top_right.visible = show_top_buttons and (not _cinematic_hud_hidden)
		if show_top_buttons and SquadronState.splitscreen_layout == "vertical":
			_top_right.offset_top = 74
			_top_right.offset_bottom = 112
		else:
			_top_right.offset_top = 12
			_top_right.offset_bottom = 50
	if idx == 1:
		if _pause_overlay != null: _pause_overlay.visible = false
		if _scoreboard_overlay != null: _scoreboard_overlay.visible = false
		if _intermission_overlay != null: _intermission_overlay.visible = false
		if _respawn_overlay != null: _respawn_overlay.visible = false

func get_shared_overlays() -> Array[Control]:
	var out: Array[Control] = []
	if _pause_overlay != null: out.append(_pause_overlay)
	if _scoreboard_overlay != null: out.append(_scoreboard_overlay)
	if _intermission_overlay != null: out.append(_intermission_overlay)
	if _respawn_overlay != null: out.append(_respawn_overlay)
	return out

func _build_scoreboard_overlay() -> void:
	_scoreboard_overlay = ColorRect.new()
	_scoreboard_overlay.theme = SwUiTheme.build_theme()
	_scoreboard_overlay.color = Color(0.010, 0.012, 0.016, 0.78)
	_scoreboard_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_scoreboard_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_scoreboard_overlay.visible = false
	add_child(_scoreboard_overlay)

	var is_mob_sb: bool = SquadronState.is_mobile_platform()
	var cc := CenterContainer.new()
	cc.set_anchors_preset(Control.PRESET_FULL_RECT)
	cc.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_scoreboard_overlay.add_child(cc)

	var panel := PanelContainer.new()
	panel.custom_minimum_size = Vector2(640 if is_mob_sb else 680, 0)
	panel.mouse_filter = Control.MOUSE_FILTER_STOP
	panel.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.92, 0, 0, 2))
	cc.add_child(panel)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 6)
	panel.add_child(vb)

	# PINNED HEADER with X close button
	var sb_top_row := HBoxContainer.new()
	sb_top_row.add_theme_constant_override("separation", 6)
	vb.add_child(sb_top_row)

	var sb_hdr := _SwOverlayHeader.new()
	sb_hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sb_hdr.custom_minimum_size = Vector2(540, 42)
	sb_hdr.aurebesh_text = "COMBAT LOG"
	sb_hdr.title_text = "6 v 6   S T A R F I G H T E R   A S S A U L T"
	sb_top_row.add_child(sb_hdr)

	_sb_close_btn = Button.new()
	_sb_close_btn.text = "X"
	_sb_close_btn.custom_minimum_size = Vector2(44 if is_mob_sb else 36, 42 if is_mob_sb else 36)
	_sb_close_btn.add_theme_font_size_override("font_size", 15 if is_mob_sb else 13)
	SwUiTheme.style_button(_sb_close_btn, true, false)
	_sb_close_btn.pressed.connect(func(): set_scoreboard_open(false))
	sb_top_row.add_child(_sb_close_btn)

	_sb_title_lbl = Label.new()
	_sb_title_lbl.text = "6v6 STARFIGHTER ASSAULT SCOREBOARD"
	_sb_title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_sb_title_lbl.add_theme_font_size_override("font_size", 11)
	_sb_title_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	vb.add_child(_sb_title_lbl)

	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 6)
	var h_cols: Array = [["SIDE", 56], ["PILOT", 195], ["CRAFT", 190], ["K", 42], ["D", 42], ["SCORE", 68]]
	for hc in h_cols:
		var hl := Label.new()
		hl.text = str(hc[0])
		hl.custom_minimum_size = Vector2(float(hc[1]), 0.0)
		hl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT if (str(hc[0]) in ["K", "D", "SCORE"]) else HORIZONTAL_ALIGNMENT_LEFT
		hl.add_theme_font_size_override("font_size", 11)
		hl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
		hdr_row.add_child(hl)
	vb.add_child(hdr_row)

	var hsep := HSeparator.new()
	vb.add_child(hsep)

	_sb_scroll = ScrollContainer.new()
	_sb_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_sb_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_sb_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_sb_scroll.scroll_deadzone = 12
	_sb_scroll.follow_focus = true
	vb.add_child(_sb_scroll)

	_sb_list_box = VBoxContainer.new()
	_sb_list_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_sb_list_box.mouse_filter = Control.MOUSE_FILTER_PASS
	_sb_list_box.add_theme_constant_override("separation", 3)
	_sb_scroll.add_child(_sb_list_box)

	# PINNED FOOTER with WEITER button
	_sb_resume_btn = Button.new()
	_sb_resume_btn.text = "CONTINUE"
	_sb_resume_btn.custom_minimum_size = Vector2(0, 42 if is_mob_sb else 34)
	_sb_resume_btn.add_theme_font_size_override("font_size", 14 if is_mob_sb else 12)
	_sb_resume_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_sb_resume_btn, false, true)
	_sb_resume_btn.pressed.connect(func(): set_scoreboard_open(false))
	vb.add_child(_sb_resume_btn)
	_clamp_overlay_scroll_heights()
	_apply_controller_focus_rings_recursive(_scoreboard_overlay)

func _build_intermission_overlay() -> void:
	_intermission_overlay = ColorRect.new()
	_intermission_overlay.name = "MatchEndOverlay"
	_intermission_overlay.theme = SwUiTheme.build_theme()
	_intermission_overlay.color = Color(0.010, 0.012, 0.016, 0.82)
	_intermission_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_intermission_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	_intermission_overlay.visible = false
	add_child(_intermission_overlay)

	var is_mob_im: bool = SquadronState.is_mobile_platform()
	var cc := CenterContainer.new()
	cc.set_anchors_preset(Control.PRESET_FULL_RECT)
	_intermission_overlay.add_child(cc)

	var panel := PanelContainer.new()
	panel.custom_minimum_size = Vector2(650 if is_mob_im else 760, 0)
	var im_ps := SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.94, 0, 0, 2)
	im_ps.border_color = SwUiTheme.AMBER_ACCENT
	im_ps.border_width_left = 3
	im_ps.content_margin_left = 14 if is_mob_im else 20
	im_ps.content_margin_right = 14 if is_mob_im else 20
	im_ps.content_margin_top = 12 if is_mob_im else 16
	im_ps.content_margin_bottom = 12 if is_mob_im else 16
	panel.add_theme_stylebox_override("panel", im_ps)
	cc.add_child(panel)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 8 if is_mob_im else 10)
	panel.add_child(vb)

	var im_hdr := _SwOverlayHeader.new()
	im_hdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	im_hdr.custom_minimum_size = Vector2(560 if is_mob_im else 640, 42)
	im_hdr.aurebesh_text = "DEBRIEF"
	im_hdr.title_text = "M A T C H   C O M P L E T E"
	vb.add_child(im_hdr)

	_im_title_lbl = Label.new()
	_im_title_lbl.text = "ROUND COMPLETE"
	_im_title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_im_title_lbl.add_theme_font_size_override("font_size", 24 if is_mob_im else 26)
	_im_title_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
	vb.add_child(_im_title_lbl)

	_im_sub_lbl = Label.new()
	_im_sub_lbl.text = "SECTOR DEBRIEF READY"
	_im_sub_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_im_sub_lbl.add_theme_font_size_override("font_size", 12 if is_mob_im else 13)
	_im_sub_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	vb.add_child(_im_sub_lbl)

	# Embedded Post-Match Scoreboard Table
	var hdr_row := HBoxContainer.new()
	hdr_row.add_theme_constant_override("separation", 6)
	var h_cols: Array = [["SIDE", 56], ["PILOT", 195], ["CRAFT", 190], ["K", 42], ["D", 42], ["SCORE", 68]]
	for hc in h_cols:
		var hl := Label.new()
		hl.text = str(hc[0])
		hl.custom_minimum_size = Vector2(float(hc[1]), 0.0)
		hl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT if (str(hc[0]) in ["K", "D", "SCORE"]) else HORIZONTAL_ALIGNMENT_LEFT
		hl.add_theme_font_size_override("font_size", 11)
		hl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
		hdr_row.add_child(hl)
	vb.add_child(hdr_row)

	vb.add_child(HSeparator.new())

	_im_sb_scroll = ScrollContainer.new()
	_im_sb_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_im_sb_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_im_sb_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_im_sb_scroll.scroll_deadzone = 12
	vb.add_child(_im_sb_scroll)

	_im_sb_list_box = VBoxContainer.new()
	_im_sb_list_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_im_sb_list_box.mouse_filter = Control.MOUSE_FILTER_PASS
	_im_sb_list_box.add_theme_constant_override("separation", 3)
	_im_sb_scroll.add_child(_im_sb_list_box)

	vb.add_child(HSeparator.new())

	# Two crisp, large, controller-focusable action buttons directly below the scoreboard
	var action_row := HBoxContainer.new()
	action_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	action_row.add_theme_constant_override("separation", 10)
	vb.add_child(action_row)

	_im_menu_btn = Button.new()
	_im_menu_btn.name = "MatchEndMainMenuBtn"
	_im_menu_btn.text = "RETURN TO MAIN MENU"
	_im_menu_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_im_menu_btn.custom_minimum_size = Vector2(0, 48 if is_mob_im else 44)
	_im_menu_btn.add_theme_font_size_override("font_size", 14 if is_mob_im else 13)
	_im_menu_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_im_menu_btn, false, true)
	_im_menu_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		open_hangar.emit()
	)
	action_row.add_child(_im_menu_btn)

	_im_next_btn = Button.new()
	_im_next_btn.name = "MatchEndPlayAgainBtn"
	_im_next_btn.text = "PLAY AGAIN"
	_im_next_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_im_next_btn.custom_minimum_size = Vector2(0, 48 if is_mob_im else 44)
	_im_next_btn.add_theme_font_size_override("font_size", 14 if is_mob_im else 13)
	_im_next_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_im_next_btn, false, false)
	_im_next_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		if SquadronState.mp_rotating_mode:
			next_map_requested.emit()
		else:
			rematch_requested.emit()
	)
	action_row.add_child(_im_next_btn)

	_im_chrono_btn = Button.new()
	_im_chrono_btn.name = "MatchEndNextChronoBtn"
	_im_chrono_btn.text = _im_chrono_label
	_im_chrono_btn.clip_text = true
	_im_chrono_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_im_chrono_btn.size_flags_stretch_ratio = 1.35
	_im_chrono_btn.custom_minimum_size = Vector2(0, 48 if is_mob_im else 44)
	_im_chrono_btn.add_theme_font_size_override("font_size", 13 if is_mob_im else 12)
	_im_chrono_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_im_chrono_btn, false, true)
	_im_chrono_btn.pressed.connect(func():
		FlightAudio.play_sfx("ui_confirm", -9.0)
		next_chronological_map_requested.emit()
	)
	action_row.add_child(_im_chrono_btn)

	_im_menu_btn.focus_neighbor_right = _im_menu_btn.get_path_to(_im_next_btn)
	_im_menu_btn.focus_neighbor_left = _im_menu_btn.get_path_to(_im_chrono_btn)
	_im_next_btn.focus_neighbor_left = _im_next_btn.get_path_to(_im_menu_btn)
	_im_next_btn.focus_neighbor_right = _im_next_btn.get_path_to(_im_chrono_btn)
	_im_chrono_btn.focus_neighbor_left = _im_chrono_btn.get_path_to(_im_next_btn)
	_im_chrono_btn.focus_neighbor_right = _im_chrono_btn.get_path_to(_im_menu_btn)

	_im_hint_lbl = Label.new()
	_im_hint_lbl.text = "[A / ENTER] SELECT   |   [B / ESC] MAIN MENU   |   [D-PAD] NAVIGATE"
	_im_hint_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_im_hint_lbl.add_theme_font_size_override("font_size", 10)
	_im_hint_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	vb.add_child(_im_hint_lbl)

	_clamp_overlay_scroll_heights()
	_apply_controller_focus_rings_recursive(_intermission_overlay)

func _build_respawn_overlay() -> void:
	_respawn_overlay = ColorRect.new()
	_respawn_overlay.name = "RespawnPickerOverlay"
	_respawn_overlay.theme = SwUiTheme.build_theme()
	_respawn_overlay.color = Color(0.010, 0.012, 0.016, 0.80)
	_respawn_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_respawn_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	_respawn_overlay.visible = false
	add_child(_respawn_overlay)

	var cc := CenterContainer.new()
	cc.set_anchors_preset(Control.PRESET_FULL_RECT)
	_respawn_overlay.add_child(cc)

	var is_mob_r: bool = SquadronState.is_mobile_platform()
	var panel := PanelContainer.new()
	panel.custom_minimum_size = Vector2(560.0 if is_mob_r else 690.0, 0.0)
	var panel_sb: StyleBoxFlat = SwUiTheme.make_button_style(
		Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.92),
		SwUiTheme.AMBER_ACCENT,
		0,
		0,
		2,
		3
	)
	panel_sb.content_margin_left = 14
	panel_sb.content_margin_right = 14
	panel_sb.content_margin_top = 12
	panel_sb.content_margin_bottom = 12
	panel.add_theme_stylebox_override("panel", panel_sb)
	cc.add_child(panel)

	var vb := VBoxContainer.new()
	vb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vb.add_theme_constant_override("separation", 8)
	panel.add_child(vb)

	# PINNED HEADER with X quick-redeploy close button
	var rhdr_row := HBoxContainer.new()
	rhdr_row.add_theme_constant_override("separation", 6)
	vb.add_child(rhdr_row)

	var rhdr := _SwOverlayHeader.new()
	rhdr.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	rhdr.custom_minimum_size = Vector2(460.0 if is_mob_r else 580.0, 44.0)
	rhdr.aurebesh_text = "REDEPLOY"
	rhdr.title_text = "S E L E C T   S T A R F I G H T E R"
	rhdr_row.add_child(rhdr)

	_respawn_close_btn = Button.new()
	_respawn_close_btn.text = "X"
	_respawn_close_btn.custom_minimum_size = Vector2(44 if is_mob_r else 38, 44 if is_mob_r else 38)
	_respawn_close_btn.add_theme_font_size_override("font_size", 16 if is_mob_r else 14)
	_respawn_close_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_respawn_close_btn, true, false)
	_respawn_close_btn.pressed.connect(_confirm_default_respawn)
	rhdr_row.add_child(_respawn_close_btn)

	_respawn_hdr_lbl = Label.new()
	_respawn_hdr_lbl.text = "SQUADRON DEPLOYMENT"
	_respawn_hdr_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_respawn_hdr_lbl.add_theme_font_size_override("font_size", 11)
	_respawn_hdr_lbl.add_theme_color_override("font_color", SwUiTheme.AUREBESH_SAND)
	vb.add_child(_respawn_hdr_lbl)

	_respawn_grid = GridContainer.new()
	_respawn_grid.columns = 3
	_respawn_grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_respawn_grid.mouse_filter = Control.MOUSE_FILTER_PASS
	_respawn_grid.add_theme_constant_override("h_separation", 8)
	_respawn_grid.add_theme_constant_override("v_separation", 8)

	_respawn_scroll = ScrollContainer.new()
	_respawn_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_respawn_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_respawn_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	_respawn_scroll.scroll_deadzone = 12
	_respawn_scroll.follow_focus = true
	_respawn_scroll.add_child(_respawn_grid)
	vb.add_child(_respawn_scroll)

	# PINNED FOOTER with unmistakable WEITER quick-deploy action
	_respawn_continue_btn = Button.new()
	_respawn_continue_btn.text = "CONTINUE (REDEPLOY)"
	_respawn_continue_btn.custom_minimum_size = Vector2(0, 44 if is_mob_r else 38)
	_respawn_continue_btn.add_theme_font_size_override("font_size", 14 if is_mob_r else 12)
	_respawn_continue_btn.focus_mode = Control.FOCUS_ALL
	SwUiTheme.style_button(_respawn_continue_btn, false, true)
	_respawn_continue_btn.pressed.connect(_confirm_default_respawn)
	vb.add_child(_respawn_continue_btn)

	_respawn_hint_lbl = Label.new()
	_respawn_hint_lbl.text = "TAP SHIP OR CONTINUE TO REDEPLOY  |  HERO CRAFT IN USE ARE LOCKED"
	_respawn_hint_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_respawn_hint_lbl.add_theme_font_size_override("font_size", 10)
	_respawn_hint_lbl.add_theme_color_override("font_color", SwUiTheme.TEXT_MUTED)
	vb.add_child(_respawn_hint_lbl)
	_clamp_overlay_scroll_heights()
	_apply_controller_focus_rings_recursive(_respawn_overlay)

func _confirm_default_respawn() -> void:
	if not _respawn_open:
		return
	var sid: String = _respawn_default_sid
	if sid.is_empty() and _respawn_focus_btn != null and is_instance_valid(_respawn_focus_btn):
		sid = str(_respawn_focus_btn.get_meta("ship_id", ""))
	if sid.is_empty():
		sid = SquadronState.selected_ship_id
	FlightAudio.play_sfx("ui_click", -8.0)
	close_respawn_picker()
	respawn_ship_confirmed.emit(sid)

func open_respawn_picker(available_ships: Array, current_ship_id: String, locked_heroes: Dictionary, faction_label: String) -> void:
	if _respawn_overlay == null or _respawn_grid == null:
		return
	for ch in _respawn_grid.get_children():
		_respawn_grid.remove_child(ch)
		ch.queue_free()
	_respawn_buttons.clear()
	_respawn_focus_btn = null

	var flbl: String = faction_label.to_upper() if not faction_label.is_empty() else "SQUADRON"
	if _respawn_hdr_lbl != null:
		_respawn_hdr_lbl.text = "%s  |  CHOOSE STARFIGHTER FOR REDEPLOYMENT" % flbl

	var is_mob_r: bool = SquadronState.is_mobile_platform()
	_clamp_overlay_scroll_heights()
	var first_unlocked: Button = null
	var current_btn: Button = null

	for raw_sid in available_ships:
		var sid: String = str(raw_sid)
		var spec: Dictionary = ShipCatalog.get_ship(sid)
		var short_name: String = str(spec.get("name", sid))
		var is_hero: bool = ShipCatalog.is_hero_ship(sid)
		var is_locked: bool = locked_heroes.has(sid)
		var is_cur: bool = (sid == current_ship_id) and not is_locked

		var btn := Button.new()
		btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		btn.custom_minimum_size = Vector2(168.0 if is_mob_r else 206.0, 58.0)
		btn.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		btn.mouse_filter = Control.MOUSE_FILTER_PASS
		btn.add_theme_font_size_override("font_size", 13 if is_mob_r else 11)
		btn.set_meta("ship_id", sid)

		if is_locked:
			btn.disabled = true
			btn.focus_mode = Control.FOCUS_NONE
			btn.text = "%s\n[IN USE: %s]" % [short_name, str(locked_heroes[sid])]
			SwUiTheme.style_button(btn, false, false)
			var lock_sb: StyleBoxFlat = SwUiTheme.make_button_style(
				Color(0.055, 0.044, 0.048, 0.78),
				Color(0.76, 0.30, 0.24, 0.82),
				0,
				0,
				2,
				2
			)
			btn.add_theme_stylebox_override("disabled", lock_sb)
			btn.add_theme_color_override("font_disabled_color", Color(0.74, 0.68, 0.66, 0.92))
			btn.modulate = Color(1.0, 1.0, 1.0, 1.0)
		else:
			btn.disabled = false
			btn.focus_mode = Control.FOCUS_ALL
			if is_hero and is_cur:
				btn.text = "%s\n[HERO]  CURRENT" % short_name
			elif is_hero:
				btn.text = "%s\n[HERO]" % short_name
			elif is_cur:
				btn.text = "%s\n[CURRENT]" % short_name
			else:
				btn.text = short_name
			if is_cur:
				SwUiTheme.style_button(btn, true, false)
			else:
				SwUiTheme.style_button(btn, false, false)
				if is_hero:
					btn.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
			var chosen_sid: String = sid
			btn.pressed.connect(func():
				if not _respawn_open:
					return
				FlightAudio.play_sfx("ui_click", -8.0)
				close_respawn_picker()
				respawn_ship_confirmed.emit(chosen_sid)
			)
			if first_unlocked == null:
				first_unlocked = btn
			if is_cur:
				current_btn = btn

		_respawn_grid.add_child(btn)
		_respawn_buttons.append(btn)

	_respawn_focus_btn = current_btn if current_btn != null else first_unlocked
	_respawn_default_sid = str(_respawn_focus_btn.get_meta("ship_id", current_ship_id)) if _respawn_focus_btn != null else current_ship_id
	if current_btn == null and first_unlocked != null:
		SwUiTheme.style_button(first_unlocked, true, false)
	if _respawn_continue_btn != null:
		var dspec: Dictionary = ShipCatalog.get_ship(_respawn_default_sid)
		_respawn_continue_btn.text = "CONTINUE  (%s)" % str(dspec.get("name", _respawn_default_sid)).to_upper()

	_respawn_open = true
	_respawn_overlay.visible = true
	_apply_controller_focus_rings_recursive(_respawn_overlay)
	if _respawn_focus_btn != null and is_inside_tree():
		_focus_respawn_btn()
	call_deferred("_focus_respawn_btn")

func close_respawn_picker() -> void:
	_respawn_open = false
	if _respawn_overlay != null:
		_respawn_overlay.visible = false

func is_respawn_picker_open() -> bool:
	return _respawn_open

func get_respawn_picker_buttons() -> Array[Button]:
	var out: Array[Button] = []
	for btn in _respawn_buttons:
		if is_instance_valid(btn):
			out.append(btn)
	return out

func set_pause_open(open: bool) -> void:
	if open and _respawn_open:
		return
	_paused = open
	_pause_overlay.visible = open
	_refresh_pause_labels()
	pause_toggled.emit(open)
	if open:
		_clamp_pause_scroll_height()
		_focus_pause_resume()
		call_deferred("_focus_pause_resume")

func is_pause_open() -> bool:
	return _paused

func set_cinematic_hud_hidden(hidden: bool) -> void:
	_cinematic_hud_hidden = hidden
	if _canvas != null:
		_canvas.visible = not hidden
	if _top_right != null:
		_top_right.visible = (not hidden) and (split_pane_index != 1)
	if _explorer_bar != null:
		_explorer_bar.visible = (not hidden) and _explorer_active

func toggle_cinematic_hud() -> bool:
	set_cinematic_hud_hidden(not _cinematic_hud_hidden)
	return _cinematic_hud_hidden

func is_cinematic_hud_hidden() -> bool:
	return _cinematic_hud_hidden

func set_scoreboard_open(open: bool) -> void:
	_scoreboard_open = open
	_scoreboard_overlay.visible = open and not _intermission_open
	if _scoreboard_overlay.visible:
		_clamp_overlay_scroll_heights()
		_rebuild_scoreboard()
		call_deferred("_focus_scoreboard_btn")

func set_scoreboard_data(rows: Array, header_text: String = "") -> void:
	_scoreboard_rows = rows
	if not header_text.is_empty() and _sb_title_lbl != null:
		_sb_title_lbl.text = header_text
	if _scoreboard_overlay != null and _scoreboard_overlay.visible:
		_rebuild_scoreboard()
	if _intermission_open and _im_sb_list_box != null:
		_populate_scoreboard_rows(_im_sb_list_box)

func _rebuild_scoreboard() -> void:
	_populate_scoreboard_rows(_sb_list_box)

func _populate_scoreboard_rows(target_box: VBoxContainer) -> void:
	if target_box == null or not is_instance_valid(target_box):
		return
	for ch in target_box.get_children():
		ch.queue_free()
	var sorted := _scoreboard_rows.duplicate()
	sorted.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return int(a.get("score", 0)) > int(b.get("score", 0))
	)
	for r in sorted:
		var d: Dictionary = r
		var fac: String = str(d.get("faction", "alliance"))
		var tag := "ALLY " if fac == "alliance" else "ENEM "
		var nm: String = str(d.get("callsign", "Pilot")).left(18)
		if bool(d.get("is_bot", false)):
			nm += " [BOT]"
		var sh: String = str(d.get("ship", "Fighter")).left(20)
		var row_hb := HBoxContainer.new()
		row_hb.mouse_filter = Control.MOUSE_FILTER_PASS
		row_hb.add_theme_constant_override("separation", 6)
		var col := Color(0.54, 0.90, 1.0) if fac == "alliance" else Color(1.0, 0.56, 0.48)
		if bool(d.get("is_player", false)):
			col = Color(1.0, 0.92, 0.42)
		var vals: Array = [
			[tag.strip_edges(), 56, HORIZONTAL_ALIGNMENT_LEFT],
			[nm, 195, HORIZONTAL_ALIGNMENT_LEFT],
			[sh, 190, HORIZONTAL_ALIGNMENT_LEFT],
			[str(int(d.get("kills", 0))), 42, HORIZONTAL_ALIGNMENT_RIGHT],
			[str(int(d.get("deaths", 0))), 42, HORIZONTAL_ALIGNMENT_RIGHT],
			[str(int(d.get("score", 0))), 68, HORIZONTAL_ALIGNMENT_RIGHT],
		]
		for cv in vals:
			var cl := Label.new()
			cl.text = str(cv[0])
			cl.custom_minimum_size = Vector2(float(cv[1]), 0.0)
			cl.horizontal_alignment = int(cv[2])
			cl.clip_text = true
			cl.mouse_filter = Control.MOUSE_FILTER_PASS
			cl.add_theme_font_size_override("font_size", 11)
			cl.add_theme_color_override("font_color", col)
			row_hb.add_child(cl)
		target_box.add_child(row_hb)

func set_intermission(active: bool, title_txt: String, sub_txt: String) -> void:
	var just_opened: bool = active and not _intermission_open
	_intermission_open = active
	_intermission_title = title_txt
	_intermission_sub = sub_txt
	if _intermission_overlay != null:
		_intermission_overlay.visible = active
	if _scoreboard_overlay != null and active:
		_scoreboard_overlay.visible = false
	if _im_title_lbl != null:
		_im_title_lbl.text = title_txt
		var up_t: String = title_txt.to_upper()
		if "VICTORY" in up_t:
			_im_title_lbl.add_theme_color_override("font_color", SwUiTheme.AMBER_SOFT)
		elif "DEFEAT" in up_t:
			_im_title_lbl.add_theme_color_override("font_color", Color(1.0, 0.36, 0.30))
		else:
			_im_title_lbl.add_theme_color_override("font_color", SwUiTheme.HOLO_WHITE)
	if _im_sub_lbl != null:
		_im_sub_lbl.text = sub_txt
	if _im_next_btn != null:
		_im_next_btn.text = "NEXT ROTATION" if SquadronState.mp_rotating_mode else "PLAY AGAIN"
	if _im_chrono_btn != null:
		_im_chrono_btn.text = _im_chrono_label
		_im_chrono_btn.visible = true
	if active:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		_clamp_overlay_scroll_heights()
		_populate_scoreboard_rows(_im_sb_list_box)
		var foc := get_viewport().gui_get_focus_owner() if get_viewport() != null else null
		if just_opened or foc == null or not _is_descendant_of(foc, _intermission_overlay):
			_focus_intermission_btn()
			call_deferred("_focus_intermission_btn")

func update_intermission_sub(sub_txt: String) -> void:
	_intermission_sub = sub_txt
	if _im_sub_lbl != null and is_instance_valid(_im_sub_lbl):
		_im_sub_lbl.text = sub_txt

func set_next_chronological_map_label(lbl_txt: String) -> void:
	_im_chrono_label = lbl_txt if not lbl_txt.strip_edges().is_empty() else "NEXT IN TIMELINE"
	if _im_chrono_btn != null and is_instance_valid(_im_chrono_btn):
		_im_chrono_btn.text = _im_chrono_label
	if _pause_next_chrono_btn != null and is_instance_valid(_pause_next_chrono_btn):
		_pause_next_chrono_btn.text = _im_chrono_label

func is_intermission_open() -> bool:
	return _intermission_open

func set_mp_banner(mode_lbl: String, timer_txt: String, next_map: String) -> void:
	_mp_mode_label = mode_lbl
	_mp_timer_text = timer_txt
	_mp_next_map = next_map

func set_info(title: String, sub: String, right_txt: String, _target_txt: String = "") -> void:
	_title_text = title
	_sub_text = sub
	_ship_name = right_txt

func set_vitals(hull_pct: float, shield_pct: float, cds: Array[float]) -> void:
	_hull_frac = clampf(hull_pct, 0.0, 1.0)
	_shield_frac = clampf(shield_pct, 0.0, 1.0)
	_cds = cds

func set_ability_specs(specs: Array) -> void:
	if specs.size() >= 1 and specs.size() <= 3:
		_ability_specs = specs

func set_subsystems(subs: Array) -> void:
	_subsystems = subs

func set_aim_stick(v: Vector2) -> void:
	_aim_stick = v

func is_cockpit_hud_mode() -> bool:
	return _cockpit_mode

static func get_target_health_fraction(n: Node3D) -> float:
	if n == null or not is_instance_valid(n):
		return -1.0
	var cur_h: float = 0.0
	var max_h: float = 0.0
	var has_h: bool = false
	var hp_v: Variant = n.get("hp")
	var mhp_v: Variant = n.get("max_hp")
	if hp_v != null and mhp_v != null and float(mhp_v) > 0.0:
		cur_h = maxf(0.0, float(hp_v))
		max_h = float(mhp_v)
		has_h = true
	else:
		var hull_v: Variant = n.get("hull")
		var mhull_v: Variant = n.get("max_hull")
		if hull_v != null and mhull_v != null and float(mhull_v) > 0.0:
			cur_h = maxf(0.0, float(hull_v))
			max_h = float(mhull_v)
			has_h = true
	if not has_h:
		return -1.0
	var cur_sh: float = 0.0
	var max_sh: float = 0.0
	var sh_v: Variant = n.get("shield")
	var msh_v: Variant = n.get("max_shield")
	if sh_v != null and msh_v != null and float(msh_v) > 0.0:
		cur_sh = maxf(0.0, float(sh_v))
		max_sh = float(msh_v)
	else:
		var shs_v: Variant = n.get("shields")
		var mshs_v: Variant = n.get("max_shields")
		if shs_v != null and mshs_v != null and float(mshs_v) > 0.0:
			cur_sh = maxf(0.0, float(shs_v))
			max_sh = float(mshs_v)
	return clampf((cur_h + cur_sh) / maxf(1.0, max_h + max_sh), 0.0, 1.0)

func set_tactical(cam: Camera3D, player: Node3D, contacts: Array, lead: Dictionary, lock_tgt: Node3D, lock_p: float, speed_f: float, heat_f: float, overheated: bool, boosting: bool, link_lbl: String, missile_seeking: bool = false, missile_seek_tgt: Node3D = null) -> void:
	_cam = cam
	_player = player
	_cockpit_mode = (player != null and is_instance_valid(player) and player.has_method("is_in_cockpit_view") and bool(player.call("is_in_cockpit_view")))
	if _cockpit_mode:
		var dh: Variant = player.get("_diegetic_hud")
		if dh != null and is_instance_valid(dh) and dh.has_method("get_theme"):
			var th_v: Variant = dh.call("get_theme")
			if th_v is Dictionary:
				var th_d: Dictionary = th_v
				_cockpit_reticle_style = str(th_d.get("reticle_style", "ot_rebel"))
				_cockpit_reticle_col = th_d.get("reticle_col", Color(0.90, 0.72, 0.42, 0.88))
	_contacts = contacts
	_lead_info = lead
	_lock_target = lock_tgt
	_lock_progress = lock_p
	_missile_seeking = missile_seeking
	_missile_seek_target = missile_seek_tgt
	_speed_frac = clampf(speed_f, 0.0, 1.0)
	_heat_frac = clampf(heat_f, 0.0, 1.0)
	_overheated = overheated
	_boosting = boosting
	_fire_link_lbl = link_lbl
	if _cam_btn != null and player != null and is_instance_valid(player):
		var cm := int(player.get("cam_mode"))
		var new_k: String = "cam_far" if cm == 0 else ("cam_near" if cm == 1 else "cam_cockpit")
		if _cam_btn.icon_kind != new_k or _cam_btn.icon_state != cm:
			_cam_btn.icon_kind = new_k
			_cam_btn.icon_state = cm
			_cam_btn.queue_redraw()

func set_tickets(ally_t: int, enemy_t: int, max_t: int = 240) -> void:
	_ally_tickets = ally_t
	_enemy_tickets = enemy_t
	_max_tickets = max(1, max_t)

func notify_hit_confirm() -> void:
	_hit_confirm_t = 0.18

func notify_kill_confirm() -> void:
	_kill_confirm_t = 0.44
	_hit_confirm_t = maxf(_hit_confirm_t, 0.24)

func notify_damage(shield_only: bool = false) -> void:
	_dmg_flash_t = 0.42
	_dmg_flash_shield = shield_only

func trigger_emp_static(dur: float = 1.1) -> void:
	_emp_static_t = maxf(_emp_static_t, dur)

func show_notice(msg: String, col: Color = Color(0.82, 0.94, 1.0), dur: float = 2.4) -> void:
	_notice_text = msg
	_notice_col = col
	_notice_t = dur

func set_altitude_warning(active: bool) -> void:
	_alt_warning = active

func push_killfeed(text: String, col: Color = Color(0.95, 0.88, 0.52)) -> void:
	_killfeed.push_front({"text": text, "col": col, "t": 4.5})
	while _killfeed.size() > 3:
		_killfeed.pop_back()

func set_buzz_alert(cnt: int) -> void:
	_buzz_count = maxi(0, cnt)

func set_altitude_status(alt_m: float, phase_lbl: String) -> void:
	if phase_lbl.is_empty() and alt_m <= 0.0:
		_alt_text = ""
		return
	var clamped_alt := int(maxf(0.0, alt_m))
	if phase_lbl.is_empty():
		_alt_text = "%dM" % clamped_alt
	else:
		_alt_text = "%s  %dM" % [phase_lbl, clamped_alt]

func set_battle_zone_guidance(active: bool, world_pos: Vector3, guidance_on: bool = false, strength: float = 0.0) -> void:
	_battle_zone_active = active
	_battle_zone_pos = world_pos
	_battle_zone_guidance = guidance_on
	_battle_zone_guidance_strength = clampf(strength, 0.0, 1.0)

func set_explorer_status(active: bool, engaged: bool) -> void:
	_explorer_active = active
	_explorer_engaged = engaged
	_explorer_bar.visible = active and (not _cinematic_hud_hidden)
	_neutral_lbl.text = "ENDLESS BATTLE - ENGAGED" if engaged else "EXPLORER - ENDLESS BATTLE"
	_neutral_lbl.add_theme_color_override("font_color", SwUiTheme.ALERT_RED if engaged else SwUiTheme.AMBER_SOFT)

func _process(delta: float) -> void:
	if _paused and _pause_fullscreen_btn != null:
		var fs_now := _is_fullscreen_enabled()
		if fs_now != _last_fs_state:
			_last_fs_state = fs_now
			_pause_fullscreen_btn.text = "FULLSCREEN [F11]: " + ("ON" if fs_now else "OFF")
	if get_tree() != null and get_tree().paused:
		return
	_time += delta
	_hit_confirm_t = maxf(0.0, _hit_confirm_t - delta)
	_kill_confirm_t = maxf(0.0, _kill_confirm_t - delta)
	_dmg_flash_t = maxf(0.0, _dmg_flash_t - delta)
	var dmg_tgt: float = clampf(_dmg_flash_t / 0.42, 0.0, 1.0)
	dmg_tgt = dmg_tgt * dmg_tgt
	var dmg_rate: float = 22.0 if dmg_tgt > _dmg_flash_cur else 6.8
	_dmg_flash_cur = lerpf(_dmg_flash_cur, dmg_tgt, 1.0 - exp(-dmg_rate * delta))
	if _dmg_flash_cur < 0.002 and _dmg_flash_t <= 0.0:
		_dmg_flash_cur = 0.0
	_emp_static_t = maxf(0.0, _emp_static_t - delta)
	_notice_t = maxf(0.0, _notice_t - delta)
	for ki in range(_killfeed.size() - 1, -1, -1):
		_killfeed[ki]["t"] = float(_killfeed[ki]["t"]) - delta
		if float(_killfeed[ki]["t"]) <= 0.0:
			_killfeed.remove_at(ki)
	_canvas.queue_redraw()


class _SwTickDivider extends Control:
	func _draw() -> void:
		draw_line(Vector2(size.x * 0.5, 4.0), Vector2(size.x * 0.5, size.y - 4.0), Color(1.0, 1.0, 1.0, 0.18), 1.0)


class _SwHudIconBtn extends Button:
	var icon_kind: String = "pause"
	var icon_state: int = 0
	var icon_radius: float = 9.0
	var icon_accent: Color = SwUiTheme.HOLO_WHITE

	func _draw() -> void:
		var col: Color = icon_accent
		if disabled:
			col = SwUiTheme.TEXT_MUTED
		elif is_hovered() or has_focus():
			col = SwUiTheme.HOLO_WHITE
		elif icon_kind != "pause":
			col = SwUiTheme.TEXT_SOFT
		_HudIcons.draw_hud_icon(self, icon_kind, size * 0.5, icon_radius, col, icon_state)


class _SwOverlayHeader extends Control:
	var aurebesh_text: String = "SYSTEM"
	var title_text: String = "STAR WARS"

	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		var font := ThemeDB.fallback_font
		draw_rect(Rect2(0.0, 0.0, w, h), SwUiTheme.BG_MATTE, true)
		SwUiTheme.draw_omega_emblem(self, Vector2(w - 22.0, h * 0.5 - 1.0), 11.5, SwUiTheme.AMBER_ACCENT, 1.8)
		SwUiTheme.draw_aurebesh(self, Vector2(6.0, 5.0), aurebesh_text, 6.2, SwUiTheme.AUREBESH_SAND, 1.15)
		draw_string(font, Vector2(6.0, 31.0), title_text, HORIZONTAL_ALIGNMENT_LEFT, int(w - 56.0), 14, SwUiTheme.AMBER_SOFT)
		draw_line(Vector2(4.0, h - 2.0), Vector2(w - 4.0, h - 2.0), Color(1.0, 1.0, 1.0, 0.16), 1.0)


class _Order42Canvas extends Control:
	var hud: FlightHUD

	func _draw_health_perimeter_diamond(sp: Vector2, half_sz: float, hp_frac: float, base_col: Color, bold_col: Color, thickness_scale: float = 1.0) -> void:
		# Sleek diamond (Raute) enemy health marker: half-width border at 100% HP (2.1px) that thins further as damage is dealt.
		var r: float = half_sz * 1.24
		var p0 := sp + Vector2(0.0, -r)
		var p1 := sp + Vector2(r, 0.0)
		var p2 := sp + Vector2(0.0, r)
		var p3 := sp + Vector2(-r, 0.0)
		var full_loop := PackedVector2Array([p0, p1, p2, p3, p0])
		var track_w: float = 0.72 * thickness_scale
		draw_polyline(full_loop, Color(0.01, 0.015, 0.028, 0.64), track_w + 0.85, true)
		draw_polyline(full_loop, Color(base_col.r, base_col.g, base_col.b, 0.32), track_w, true)
		var frac: float = clampf(hp_frac, 0.0, 1.0)
		var side_len: float = r * 1.41421356
		var rem: float = frac * (side_len * 4.0)
		if rem <= 0.1:
			return
		var pts := PackedVector2Array([p0])
		var corners: Array[Vector2] = [p0, p1, p2, p3, p0]
		for si in range(4):
			var a: Vector2 = corners[si]
			var b: Vector2 = corners[si + 1]
			if rem >= side_len - 0.01:
				pts.append(b)
				rem -= side_len
			else:
				var end_pt: Vector2 = a.lerp(b, clampf(rem / side_len, 0.0, 1.0))
				pts.append(end_pt)
				rem = 0.0
				break
		if pts.size() >= 2:
			var bold_w: float = lerpf(0.75, 2.1, frac) * thickness_scale
			var back_w: float = bold_w + lerpf(0.75, 1.35, frac) * thickness_scale
			draw_polyline(pts, Color(0.01, 0.015, 0.028, 0.90), back_w, true)
			draw_polyline(pts, bold_col, bold_w, true)
			if frac > 0.02 and frac < 0.99:
				draw_circle(pts[pts.size() - 1], lerpf(1.0, 1.5, frac) * thickness_scale, Color(1.0, 1.0, 1.0, 0.90))

	func _draw_health_perimeter_square(sp: Vector2, half_sz: float, hp_frac: float, base_col: Color, bold_col: Color) -> void:
		_draw_health_perimeter_diamond(sp, half_sz, hp_frac, base_col, bold_col, 1.0)

	func _draw_seg_arc(cx: float, cy: float, radius: float, start_a: float, end_a: float, segs: int, frac: float, lit_col: Color, dim_col: Color, lw: float) -> void:
		var span := end_a - start_a
		var step := span / float(segs)
		var gap := step * 0.22
		var lit_n := roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var a_min: float = minf(start_a, end_a)
		var a_max: float = maxf(start_a, end_a)
		draw_arc(Vector2(cx, cy), radius, a_min, a_max, 24, Color(SwUiTheme.HOLO_BLUE.r, SwUiTheme.HOLO_BLUE.g, SwUiTheme.HOLO_BLUE.b, 0.16), lw + 6.0, true)
		draw_arc(Vector2(cx, cy), radius, a_min, a_max, 24, Color(0.012, 0.024, 0.055, 0.62), lw + 2.8, true)
		for i in range(segs):
			var a0 := start_a + float(i) * step + gap * 0.5
			var a1 := start_a + float(i + 1) * step - gap * 0.5
			var col := lit_col if i < lit_n else dim_col
			draw_arc(Vector2(cx, cy), radius, minf(a0, a1), maxf(a0, a1), 4, col, lw, true)

	func _resolve_tile_icon(lbl: String, explicit_kind: String = "") -> String:
		if not explicit_kind.is_empty():
			return explicit_kind
		var up: String = lbl.to_upper()
		if "RIPPLE" in up or "BARRAGE" in up:
			return "missile_ripple"
		if "CLUSTER" in up:
			return "cluster_missiles"
		if "ION" in up:
			return "ion_cannon"
		if "CLOAK" in up or "STEALTH" in up:
			return "cloak"
		if "FORCE" in up or "REFLEX" in up:
			return "force_reflex"
		if "TURRET" in up:
			return "turret_overdrive"
		if "SHIELD" in up or "OVERCHARGE" in up:
			return "shield_overcharge"
		if "JAM" in up or "EVADE" in up or "ECM" in up:
			return "evade_jammer"
		if "BEAM" in up:
			return "beam"
		if "SEISM" in up:
			return "seismic"
		if "TOW" in up or "CABLE" in up or "HARPOON" in up:
			return "tow_cable"
		if "RAPID" in up:
			return "rapid"
		if "BOOST" in up:
			return "boost"
		if "REPAIR" in up or "HEAL" in up:
			return "repair"
		return "torp"

	func _draw_chamfer_tile(tx: float, ty: float, tw: float, th: float, key_lbl: String, lbl: String, fill_f: float, ready: bool, active: bool, accent: Color, font: Font, cd_secs: float = 0.0, icon_kind: String = "") -> void:
		var x0 := tx - tw * 0.5
		var y0 := ty
		var pts := PackedVector2Array([
			Vector2(x0 + 4, y0), Vector2(x0 + tw, y0), Vector2(x0 + tw, y0 + th - 4),
			Vector2(x0 + tw - 4, y0 + th), Vector2(x0, y0 + th), Vector2(x0, y0 + 4),
		])
		var bg: Color = SwUiTheme.BG_MATTE_ACTIVE if active else (SwUiTheme.BG_MATTE if ready else Color(0.022, 0.026, 0.034, 0.68))
		draw_colored_polygon(pts, bg)
		var clamped_f: float = clampf(fill_f, 0.0, 1.0)
		var kw := 30.0 if tw < 106.0 else 36.0
		var div_x := x0 + (34.0 if tw < 106.0 else 40.0)
		if not ready and not active and clamped_f > 0.01:
			var sweep_w: float = maxf(0.0, (x0 + tw - div_x - 3.0) * clamped_f)
			draw_rect(Rect2(div_x + 1.0, y0 + 2.0, sweep_w, th - 6.0), Color(accent.r, accent.g, accent.b, 0.14), true)
		if active:
			var apulse: float = 0.72 + 0.28 * sin(hud._time * 10.0)
			draw_rect(Rect2(x0, y0 + 4.0, 3.0, th - 4.0), accent, true)
			draw_rect(Rect2(x0 + 3.0, y0 + 2.0, tw - 5.0, th - 6.0), Color(accent.r, accent.g, accent.b, 0.16 * apulse), true)
			draw_line(Vector2(x0 + 4.0, y0 + 0.5), Vector2(x0 + tw, y0 + 0.5), Color(accent.r, accent.g, accent.b, 0.78 * apulse), 1.4, true)
		draw_string(font, Vector2(x0 + 2, y0 + (16 if tw < 106.0 else 18)), key_lbl, HORIZONTAL_ALIGNMENT_CENTER, int(kw), 7 if tw < 106.0 else 8, SwUiTheme.HOLO_WHITE if active else SwUiTheme.AMBER_SOFT)
		draw_line(Vector2(div_x, y0 + 5.0), Vector2(div_x, y0 + th - 6.0), Color(1.0, 1.0, 1.0, 0.22), 1.0)
		var ic_c := Vector2(div_x + (x0 + tw - div_x) * 0.5, y0 + (th - 3.0) * 0.5)
		var ic_k: String = _resolve_tile_icon(lbl, icon_kind)
		var ic_col: Color = accent.lerp(SwUiTheme.HOLO_WHITE, 0.45) if active else (SwUiTheme.HOLO_WHITE if ready else SwUiTheme.TEXT_MUTED)
		_HudIcons.draw_hud_icon(self, ic_k, ic_c, minf(th * 0.29, 9.0), ic_col, 0)
		if not ready and not active and cd_secs > 0.05:
			draw_string(font, Vector2(x0 + tw - 22.0, y0 + 14.0), "%d" % int(ceilf(cd_secs)), HORIZONTAL_ALIGNMENT_RIGHT, 17, 9, SwUiTheme.HOLO_WHITE)
		var bw := tw - 10.0
		draw_rect(Rect2(x0 + 5.0, y0 + th - 3.0, bw, 2.0), Color(1.0, 1.0, 1.0, 0.12), true)
		var bar_col: Color = SwUiTheme.AMBER_SOFT if active else (accent if ready else SwUiTheme.AMBER_ACCENT)
		draw_rect(Rect2(x0 + 5.0, y0 + th - 3.0, bw * clamped_f, 2.0), bar_col, true)

	func _draw() -> void:
		if hud == null:
			return
		var sz := size
		var w := sz.x
		var h := sz.y
		var font := ThemeDB.fallback_font
		var cx := w * 0.5
		var cy := h * 0.5

		# Smooth feathered edge vignette pulse (soft attack + ease-out, cyan on shield soak / crimson on hull hit)
		if hud._dmg_flash_cur > 0.003:
			var dk := clampf(hud._dmg_flash_cur, 0.0, 1.0)
			var base_col := Color(0.24, 0.78, 1.0, 1.0) if hud._dmg_flash_shield else Color(1.0, 0.16, 0.12, 1.0)
			var max_a: float = (0.14 if hud._dmg_flash_shield else 0.22) * dk
			var band_w: float = 14.0 + dk * 28.0
			for bi in range(4):
				var t0: float = float(bi) / 4.0
				var t1: float = float(bi + 1) / 4.0
				var bw_in: float = band_w * t0
				var bw_out: float = band_w * t1
				var thick: float = bw_out - bw_in
				var band_a: float = max_a * pow(1.0 - t0, 1.85)
				var fc := Color(base_col.r, base_col.g, base_col.b, band_a)
				# Top & bottom strips clipped inside left/right strips so corners never double-stack
				draw_rect(Rect2(bw_in, bw_in, maxf(0.0, w - bw_in * 2.0), thick), fc, true)
				draw_rect(Rect2(bw_in, h - bw_out, maxf(0.0, w - bw_in * 2.0), thick), fc, true)
				draw_rect(Rect2(bw_in, bw_out, thick, maxf(0.0, h - bw_out * 2.0)), fc, true)
				draw_rect(Rect2(w - bw_out, bw_out, thick, maxf(0.0, h - bw_out * 2.0)), fc, true)

		# Brief blue-white lightning EMP scanline interference
		if hud._emp_static_t > 0.0:
			var ek := clampf(hud._emp_static_t / 1.1, 0.0, 1.0)
			var flash_a := ek * (0.28 + 0.18 * absf(sin(hud._time * 47.0)))
			draw_rect(Rect2(0, 0, w, h), Color(0.55, 0.86, 1.0, flash_a * 0.22), true)
			for ei in range(18):
				var sy := fmod(float(ei) * 53.7 + hud._time * 920.0 + sin(hud._time * 31.0 + float(ei)) * 18.0, maxf(1.0, h))
				var sh := 1.5 + fmod(float(ei) * 3.1, 4.5)
				var sx := sin(hud._time * 63.0 + float(ei) * 4.3) * 42.0 * ek
				var sw := w * (0.35 + 0.55 * absf(cos(float(ei) * 2.7 + hud._time * 23.0)))
				draw_rect(Rect2(sx, sy, sw, sh), Color(0.76, 0.94, 1.0, flash_a * 0.72), true)

		# Terminal Wing-Rip Structural Failure Feedback: pulsing crimson outer rim + directional damage gauge (ZERO trick banners!)
		var p_wing_rip: bool = (hud._player != null and is_instance_valid(hud._player) and hud._player.has_method("is_wing_ripped") and bool(hud._player.call("is_wing_ripped")))
		if p_wing_rip:
			var rip_f: float = float(hud._player.call("get_wing_rip_fraction")) if hud._player.has_method("get_wing_rip_fraction") else 0.5
			var rip_side: float = float(hud._player.call("get_wing_rip_side")) if hud._player.has_method("get_wing_rip_side") else 1.0
			var rip_rem: float = float(hud._player.call("get_wing_rip_remaining")) if hud._player.has_method("get_wing_rip_remaining") else 2.0
			var rp: float = 0.48 + 0.52 * sin(hud._time * (14.0 + rip_f * 10.0))
			var rw: float = 18.0 + rip_f * 26.0
			var ra: float = (0.14 + 0.16 * rp) * (0.65 + 0.35 * rip_f)
			for ri in range(3):
				var rt0: float = float(ri) / 3.0
				var rt1: float = float(ri + 1) / 3.0
				var rin: float = rw * rt0
				var rout: float = rw * rt1
				var rthk: float = rout - rin
				var rba: float = ra * pow(1.0 - rt0, 1.65)
				var rcol := Color(1.0, 0.14, 0.08, rba)
				draw_rect(Rect2(rin, rin, maxf(0.0, w - rin * 2.0), rthk), rcol, true)
				draw_rect(Rect2(rin, h - rout, maxf(0.0, w - rin * 2.0), rthk), rcol, true)
				draw_rect(Rect2(rin, rout, rthk, maxf(0.0, h - rout * 2.0)), rcol, true)
				draw_rect(Rect2(w - rout, rout, rthk, maxf(0.0, h - rout * 2.0)), rcol, true)
			# Compact diegetic structural-failure telemetry bar at top-center below tickets (leaves center sight 100% clear)
			var bw_r: float = 248.0
			var bx_r: float = cx - bw_r * 0.5
			var by_r: float = 72.0
			draw_rect(Rect2(bx_r, by_r, bw_r, 24.0), Color(0.08, 0.015, 0.012, 0.84), true)
			draw_rect(Rect2(bx_r, by_r, bw_r, 24.0), Color(1.0, 0.24, 0.14, 0.55 + 0.45 * rp), false, 1.5)
			var side_t: String = "STBD WING LOST" if rip_side > 0.0 else "PORT WING LOST"
			draw_string(font, Vector2(bx_r + 8.0, by_r + 14.0), "%s  -  CORE %.1fs" % [side_t, rip_rem], HORIZONTAL_ALIGNMENT_CENTER, int(bw_r - 16.0), 10, Color(1.0, 0.86, 0.78, 0.96))
			draw_rect(Rect2(bx_r + 8.0, by_r + 18.0, (bw_r - 16.0) * (1.0 - rip_f), 3.0), Color(1.0, 0.28, 0.12, 0.95), true)

		# Episode III Buzz Droid Sabotage Visual Feedback: pulsing crimson rim + crackling electric short-circuit arcs & welding sparks
		if hud._buzz_count > 0:
			var b_sev: float = clampf(0.45 + float(hud._buzz_count) * 0.12, 0.50, 1.0)
			var b_pulse: float = 0.52 + 0.48 * sin(hud._time * 13.5)
			var rim_w: float = 16.0 + b_sev * 24.0
			var rim_a: float = (0.11 + 0.11 * b_pulse) * b_sev
			for bi in range(3):
				var t0: float = float(bi) / 3.0
				var t1: float = float(bi + 1) / 3.0
				var r_in: float = rim_w * t0
				var r_out: float = rim_w * t1
				var thk: float = r_out - r_in
				var ba: float = rim_a * pow(1.0 - t0, 1.7)
				var rc := Color(1.0, 0.16, 0.08, ba)
				draw_rect(Rect2(r_in, r_in, maxf(0.0, w - r_in * 2.0), thk), rc, true)
				draw_rect(Rect2(r_in, h - r_out, maxf(0.0, w - r_in * 2.0), thk), rc, true)
				draw_rect(Rect2(r_in, r_out, thk, maxf(0.0, h - r_out * 2.0)), rc, true)
				draw_rect(Rect2(w - r_out, r_out, thk, maxf(0.0, h - r_out * 2.0)), rc, true)
			# Crackling jagged cyan-white & hot-amber electrical sabotage arcs snapping along the 4 screen edges
			var arc_cnt: int = mini(10, 4 + hud._buzz_count)
			var t_step: float = floorf(hud._time * 18.0)
			for ai in range(arc_cnt):
				var edge_i: int = (ai + int(t_step)) % 4
				var seed_v: float = float(ai) * 19.37 + t_step * 7.13
				var frac_p: float = fposmod(sin(seed_v) * 43758.5453, 1.0)
				var is_spark: bool = (ai % 3 == 0)
				var arc_col: Color = Color(1.0, 0.72, 0.24, 0.85 * b_sev) if is_spark else Color(0.46, 0.90, 1.0, 0.82 * b_sev)
				var core_col: Color = Color(1.0, 0.96, 0.86, 0.92 * b_sev)
				var pts := PackedVector2Array()
				var segs_a: int = 7
				for si in range(segs_a):
					var u_s: float = float(si) / float(segs_a - 1)
					var jit: float = sin(seed_v * 3.1 + float(si) * 5.7) * 16.0
					var depth_in: float = (6.0 + u_s * (34.0 + b_sev * 28.0)) * sin(u_s * PI)
					var pt: Vector2
					if edge_i == 0:
						pt = Vector2(clampf(frac_p * w + (u_s - 0.5) * 145.0 + jit, 4.0, w - 4.0), depth_in)
					elif edge_i == 1:
						pt = Vector2(clampf(frac_p * w + (u_s - 0.5) * 145.0 + jit, 4.0, w - 4.0), h - depth_in)
					elif edge_i == 2:
						pt = Vector2(depth_in, clampf(frac_p * h + (u_s - 0.5) * 130.0 + jit, 4.0, h - 4.0))
					else:
						pt = Vector2(w - depth_in, clampf(frac_p * h + (u_s - 0.5) * 130.0 + jit, 4.0, h - 4.0))
					pts.append(pt)
				if pts.size() >= 2:
					draw_polyline(pts, Color(arc_col.r, arc_col.g, arc_col.b, arc_col.a * 0.42), 4.6, true)
					draw_polyline(pts, arc_col, 2.0, true)
					draw_polyline(pts, core_col, 0.9, true)
			# Subtle peripheral horizontal avionics short-circuit glitch bars (outer 16% edges only)
			for gi in range(5):
				var gy: float = fposmod(float(gi) * 137.5 + t_step * 61.0, maxf(1.0, h - 20.0)) + 10.0
				var g_right: bool = ((gi + int(t_step)) % 2 == 0)
				var gw: float = w * (0.06 + 0.08 * absf(sin(float(gi) * 3.1 + t_step)))
				var gx: float = (w - gw - 6.0) if g_right else 6.0
				draw_rect(Rect2(gx, gy, gw, 2.2), Color(0.55, 0.92, 1.0, 0.34 * b_sev), true)

		# 1. TOP-LEFT MINIMAL OMEGA EMBLEM (+ P1/P2 splitscreen tag when active; no redundant ship name text)
		var is_mob_hud: bool = SquadronState.is_mobile_platform()
		var mob_f: int = 2 if is_mob_hud else 0
		var compact: bool = (hud.split_pane_index >= 0) or (w < 980.0) or (h < 560.0)
		var narrow: bool = (w < 960.0)
		var hx: float = 14.0 if compact else 22.0
		var hy: float = 12.0 if compact else 18.0
		if not hud._cockpit_mode:
			SwUiTheme.draw_omega_emblem(self, Vector2(hx + 12.0, hy + 12.0), 10.5 if compact else 12.0, SwUiTheme.AMBER_ACCENT, 1.9)
		if hud.split_pane_index >= 0 and not hud._pane_tag.is_empty():
			var pcol: Color = SwUiTheme.AMBER_ACCENT if hud.split_pane_index == 0 else SwUiTheme.AMBER_SOFT
			var pby := hy if hud._cockpit_mode else (hy + 32.0)
			var pbw := 136.0 if narrow else 162.0
			draw_rect(Rect2(hx, pby, pbw, 20.0), SwUiTheme.BG_MATTE, true)
			draw_rect(Rect2(hx, pby, 2.5, 20.0), pcol, true)
			draw_string(font, Vector2(hx + 7.0, pby + 14.0), hud._pane_tag, HORIZONTAL_ALIGNMENT_LEFT, int(pbw - 11.0), 9 if narrow else 10, SwUiTheme.HOLO_WHITE)

		# 2. TOP-CENTER SLIM TICKET & OBJECTIVE STRIP (subtitle text removed for clean HUD)
		var tw_top := clampf(w - 260.0, 260.0, 420.0) if narrow else 496.0
		var tx0 := cx - tw_top * 0.5
		if is_mob_hud:
			tw_top = clampf(w - 420.0, 260.0, 460.0)
			var mob_max_tx0: float = maxf(12.0, w - 224.0 - tw_top)
			var mob_min_tx0: float = minf(hx + 44.0, mob_max_tx0)
			tx0 = clampf(cx - tw_top * 0.5, mob_min_tx0, mob_max_tx0)
		var bar_cx := tx0 + tw_top * 0.5
		var bar_w := (tw_top - 64.0) * 0.5
		var top_h := (62.0 if is_mob_hud else 58.0) if not hud._mp_timer_text.is_empty() else (46.0 if is_mob_hud else 44.0)
		draw_rect(Rect2(tx0, 10, tw_top, top_h), SwUiTheme.BG_MATTE, true)
		var tick_n := 24
		for ti in range(tick_n + 1):
			var tu := float(ti) / float(tick_n)
			var tx_tk := lerpf(tx0 + 14.0, tx0 + tw_top - 14.0, tu)
			var is_maj := (ti % 4 == 0)
			var tk_h := 5.0 if is_maj else 2.5
			draw_line(Vector2(tx_tk, 11.0), Vector2(tx_tk, 11.0 + tk_h), Color(1.0, 1.0, 1.0, 0.52 if is_maj else 0.22), 1.0)
		draw_string(font, Vector2(tx0 + 8, 30 if is_mob_hud else 29), hud._title_text, HORIZONTAL_ALIGNMENT_CENTER, int(tw_top - 16), (11 if narrow else 12) + mob_f, SwUiTheme.AMBER_SOFT)
		var ally_p := clampf(float(hud._ally_tickets) / float(max(1, hud._max_tickets)), 0.0, 1.0)
		var emp_p := clampf(float(hud._enemy_tickets) / float(max(1, hud._max_tickets)), 0.0, 1.0)
		var bar_y := 42.0 if is_mob_hud else 40.0
		draw_rect(Rect2(tx0 + 24.0, bar_y, bar_w, 4.5), Color(1.0, 1.0, 1.0, 0.12), true)
		draw_rect(Rect2(tx0 + 24.0 + bar_w * (1.0 - ally_p), bar_y, bar_w * ally_p, 4.5), Color(0.92, 0.94, 0.96, 0.92), true)
		draw_line(Vector2(bar_cx, bar_y - 4.0), Vector2(bar_cx, bar_y + 8.0), SwUiTheme.HOLO_WHITE, 1.5)
		draw_rect(Rect2(bar_cx + 8.0, bar_y, bar_w, 4.5), Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, 0.16), true)
		draw_rect(Rect2(bar_cx + 8.0, bar_y, bar_w * emp_p, 4.5), SwUiTheme.ALERT_RED, true)
		if not hud._mp_timer_text.is_empty():
			var mp_line := "%s  |  %s  |  %s" % [hud._mp_mode_label, hud._mp_timer_text, hud._mp_next_map]
			draw_string(font, Vector2(tx0 + 8, 63 if is_mob_hud else 60), mp_line, HORIZONTAL_ALIGNMENT_CENTER, int(tw_top - 16), 9 + mob_f, SwUiTheme.AUREBESH_SAND)

		# Subtle diegetic avionics telemetry cue while gentle off-course re-entry guidance is active
		if hud._battle_zone_guidance and hud._battle_zone_guidance_strength > 0.04:
			var g_pulse: float = 0.76 + 0.24 * sin(hud._time * 6.0)
			var g_alpha: float = clampf(hud._battle_zone_guidance_strength * 1.4, 0.35, 1.0) * g_pulse
			var g_w: float = 256.0 if is_mob_hud else 224.0
			var g_h: float = 21.0 if is_mob_hud else 18.0
			var g_y: float = 120.0 if hud._explorer_active else ((78.0 if is_mob_hud else 74.0) if not hud._mp_timer_text.is_empty() else (62.0 if is_mob_hud else 59.0))
			var g_x: float = cx - g_w * 0.5
			var g_col := Color(0.42, 0.94, 1.0, 0.92 * g_alpha)
			draw_rect(Rect2(g_x, g_y, g_w, g_h), Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.76 * g_alpha), true)
			draw_rect(Rect2(g_x, g_y, 2.5, g_h), g_col, true)
			draw_rect(Rect2(g_x + g_w - 2.5, g_y, 2.5, g_h), g_col, true)
			draw_string(font, Vector2(g_x + 6.0, g_y + (15.0 if is_mob_hud else 13.0)), "RE-ENTRY CORRIDOR GUIDANCE", HORIZONTAL_ALIGNMENT_CENTER, int(g_w - 12.0), 9 + mob_f, g_col)

		# 3. CENTER CURVED COCKPIT ARCS (hidden in cockpit camera; rendered diegetically inside cockpit)
		if not hud._cockpit_mode:
			var arc_r := minf(126.0, h * 0.19)
			var gap := 8.5
			var sh_col := Color(0.26, 0.60, 0.80) if hud._shield_frac < 0.2 else Color(0.39, 0.92, 1.0)
			var hull_col := Color(0.22, 0.92, 0.47) if hud._hull_frac > 0.5 else (Color(1.0, 0.73, 0.22) if hud._hull_frac > 0.25 else Color(1.0, 0.24, 0.22))
			_draw_seg_arc(cx, cy, arc_r, PI * 0.80, PI * 1.20, 12, hud._shield_frac, sh_col, Color(0.36, 0.85, 1.0, 0.16), 4.0)
			_draw_seg_arc(cx, cy, arc_r - gap, PI * 0.83, PI * 1.17, 10, hud._hull_frac, hull_col, Color(0.36, 0.85, 1.0, 0.12), 3.4)
			var spd_col := Color(0.90, 0.99, 1.0) if hud._boosting else Color(0.48, 0.91, 1.0)
			var heat_col := Color(1.0, 0.22, 0.18) if hud._overheated else (Color(1.0, 0.66, 0.20) if hud._heat_frac > 0.65 else Color(0.35, 0.86, 1.0))
			_draw_seg_arc(cx, cy, arc_r, PI * 0.20, -PI * 0.20, 12, hud._speed_frac, spd_col, Color(0.36, 0.85, 1.0, 0.16), 4.0)
			_draw_seg_arc(cx, cy, arc_r - gap, PI * 0.17, -PI * 0.17, 10, hud._heat_frac, heat_col, Color(0.36, 0.85, 1.0, 0.12), 3.4)
			if not hud._alt_text.is_empty():
				var ax := cx + arc_r * 0.72 - 12.0
				var ay := cy + arc_r * 0.68 + 18.0
				var alt_w := 148 if is_mob_hud else 120
				draw_string(font, Vector2(ax + 1.0, ay + 1.0), hud._alt_text, HORIZONTAL_ALIGNMENT_CENTER, alt_w, 10 + mob_f, Color(0.01, 0.04, 0.10, 0.86))
				draw_string(font, Vector2(ax, ay), hud._alt_text, HORIZONTAL_ALIGNMENT_CENTER, alt_w, 10 + mob_f, Color(0.68, 0.94, 1.0, 0.92))

		# 4. SUBSYSTEM DIAMONDS + LEAD PIP + LOCK BRACKET + VIRTUAL STICK RETICLE
		var on_tgt := false
		if hud._cam != null and is_instance_valid(hud._cam):
			if hud._player != null and is_instance_valid(hud._player):
				var ppos_s := hud._player.global_position
				var best_sub: Node3D = null
				var best_sub_sp := Vector2.ZERO
				var best_sub_d: float = 99999.0
				var sub_entries: Array = []
				for sub in hud._subsystems:
					if sub == null or not is_instance_valid(sub) or not bool(sub.get("alive")):
						continue
					var spos: Vector3 = sub.global_position
					if hud._cam.is_position_behind(spos):
						continue
					var sp_s := hud._cam.unproject_position(spos)
					if sp_s.x < 12 or sp_s.x > w - 12 or sp_s.y < 12 or sp_s.y > h - 12:
						continue
					var sd_scr := sp_s.distance_to(Vector2(cx, cy))
					var s_col := Color(0.28, 0.88, 1.0) if (sub.get("is_shield_gen") == true) else Color(1.0, 0.72, 0.24)
					sub_entries.append({"node": sub, "sp": sp_s, "col": s_col, "dist": int(ppos_s.distance_to(spos))})
					if sub == hud._lock_target or (best_sub != hud._lock_target and sd_scr < best_sub_d):
						best_sub_d = sd_scr
						best_sub = sub
						best_sub_sp = sp_s
				for se in sub_entries:
					var sp_p: Vector2 = se["sp"]
					var sc: Color = se["col"]
					var is_sel: bool = (se["node"] == best_sub)
					var dr: float = 7.0 if is_sel else 4.8
					var dia_pts := PackedVector2Array([Vector2(sp_p.x, sp_p.y - dr), Vector2(sp_p.x + dr, sp_p.y), Vector2(sp_p.x, sp_p.y + dr), Vector2(sp_p.x - dr, sp_p.y), Vector2(sp_p.x, sp_p.y - dr)])
					var fg_w: float = 1.8 if is_sel else 1.2
					draw_polyline(dia_pts, Color(0.01, 0.015, 0.025, 0.90), fg_w + 2.8, true)
					draw_polyline(dia_pts, sc, fg_w, true)
					if is_sel:
						var sub_n: Node3D = se["node"]
						var lbl_s := "%s  %dm" % [str(sub_n.get("display_name")), int(se["dist"])]
						var sub_lbl_w: float = 250.0 if is_mob_hud else 220.0
						var f_sz: int = 9 + mob_f
						var txt_w: float = font.get_string_size(lbl_s, HORIZONTAL_ALIGNMENT_CENTER, -1, f_sz).x
						var pill_w: float = clampf(txt_w + 16.0, 66.0, sub_lbl_w)
						var pill_h: float = 22.0 if is_mob_hud else 19.0
						var near_ret_or_lock: bool = (sub_n == hud._lock_target) or (sp_p.distance_to(Vector2(cx, cy)) < 48.0)
						var lbl_off_y: float = -44.0 if near_ret_or_lock else -36.0
						var pill_cx: float = clampf(sp_p.x, pill_w * 0.5 + 10.0, w - pill_w * 0.5 - 10.0)
						var pill_bot_y: float = maxf(68.0 + pill_h, sp_p.y + lbl_off_y)
						var pill_top_y: float = pill_bot_y - pill_h
						var pill_rect := Rect2(pill_cx - pill_w * 0.5, pill_top_y, pill_w, pill_h)
						draw_rect(pill_rect, Color(0.015, 0.018, 0.024, 0.76), true)
						draw_rect(pill_rect, Color(sc.r, sc.g, sc.b, 0.34), false, 1.0)
						var txt_y: float = pill_top_y + (13.0 if is_mob_hud else 11.5)
						draw_string(font, Vector2(pill_cx - sub_lbl_w * 0.5 + 1.0, txt_y + 1.0), lbl_s, HORIZONTAL_ALIGNMENT_CENTER, int(sub_lbl_w), f_sz, Color(0.01, 0.015, 0.025, 0.90))
						draw_string(font, Vector2(pill_cx - sub_lbl_w * 0.5, txt_y), lbl_s, HORIZONTAL_ALIGNMENT_CENTER, int(sub_lbl_w), f_sz, sc)
						var shp := float(sub_n.get("hp")) / maxf(1.0, float(sub_n.get("max_hp")))
						var bar_w_s: float = minf(pill_w - 14.0, 56.0)
						var bar_y_s: float = pill_bot_y - 4.5
						draw_rect(Rect2(pill_cx - bar_w_s * 0.5, bar_y_s, bar_w_s, 2.5), Color(0.0, 0.0, 0.0, 0.75), true)
						draw_rect(Rect2(pill_cx - bar_w_s * 0.5, bar_y_s, bar_w_s * clampf(shp, 0.0, 1.0), 2.5), sc, true)

			# Orbital Surface Battle-Zone Diegetic Marker & Off-Screen Edge Arrow (y >= 1,150 m)
			if hud._battle_zone_active and hud._player != null and is_instance_valid(hud._player):
				var bz_pos: Vector3 = hud._battle_zone_pos
				var bz_dist_m: float = hud._player.global_position.distance_to(bz_pos)
				var bz_lbl: String = ("BATTLE ZONE - %.1f KM" % (bz_dist_m / 1000.0)) if bz_dist_m >= 1000.0 else ("BATTLE ZONE - %d M" % int(roundf(bz_dist_m)))
				var bz_behind: bool = hud._cam.is_position_behind(bz_pos)
				var bz_sp: Vector2 = hud._cam.unproject_position(bz_pos)
				var bz_in_view: bool = (not bz_behind) and bz_sp.x >= 36.0 and bz_sp.x <= w - 36.0 and bz_sp.y >= 84.0 and bz_sp.y <= h - 68.0
				var bz_pulse: float = 0.80 + 0.20 * sin(hud._time * 4.5)
				var bz_col: Color = Color(0.38, 0.94, 1.0, 0.92 * bz_pulse) if not hud._battle_zone_guidance else Color(0.46, 0.96, 1.0, 0.96)
				var bz_acc: Color = SwUiTheme.AMBER_SOFT if hud._battle_zone_guidance else Color(0.76, 0.98, 1.0, 0.90)
				var bz_sh := Color(0.01, 0.015, 0.028, 0.88)
				if bz_in_view:
					var dr_b: float = 11.5 if is_mob_hud else 10.0
					var bz_dia := PackedVector2Array([
						bz_sp + Vector2(0.0, -dr_b),
						bz_sp + Vector2(dr_b, 0.0),
						bz_sp + Vector2(0.0, dr_b),
						bz_sp + Vector2(-dr_b, 0.0),
						bz_sp + Vector2(0.0, -dr_b),
					])
					draw_polyline(bz_dia, bz_sh, 3.8, true)
					draw_polyline(bz_dia, bz_col, 1.7, true)
					var ch_r: float = dr_b * 0.48
					var bz_chev := PackedVector2Array([
						bz_sp + Vector2(-ch_r, -ch_r * 0.35),
						bz_sp + Vector2(0.0, ch_r * 0.65),
						bz_sp + Vector2(ch_r, -ch_r * 0.35),
					])
					draw_polyline(bz_chev, bz_sh, 3.0, true)
					draw_polyline(bz_chev, bz_acc, 1.5, true)
					var bz_fsz: int = 9 + mob_f
					var bz_tw: float = font.get_string_size(bz_lbl, HORIZONTAL_ALIGNMENT_CENTER, -1, bz_fsz).x
					var bz_pw: float = clampf(bz_tw + 14.0, 112.0, 224.0)
					var bz_ph: float = 18.0 if is_mob_hud else 15.5
					var bz_px: float = clampf(bz_sp.x, bz_pw * 0.5 + 12.0, w - bz_pw * 0.5 - 12.0)
					var bz_py: float = clampf(bz_sp.y + dr_b + 6.0, 72.0, h - bz_ph - 48.0)
					draw_rect(Rect2(bz_px - bz_pw * 0.5, bz_py, bz_pw, bz_ph), Color(0.014, 0.020, 0.030, 0.72), true)
					draw_rect(Rect2(bz_px - bz_pw * 0.5, bz_py, bz_pw, bz_ph), Color(bz_col.r, bz_col.g, bz_col.b, 0.36), false, 1.0)
					draw_string(font, Vector2(bz_px - bz_pw * 0.5 + 1.0, bz_py + (13.0 if is_mob_hud else 11.5) + 1.0), bz_lbl, HORIZONTAL_ALIGNMENT_CENTER, int(bz_pw), bz_fsz, bz_sh)
					draw_string(font, Vector2(bz_px - bz_pw * 0.5, bz_py + (13.0 if is_mob_hud else 11.5)), bz_lbl, HORIZONTAL_ALIGNMENT_CENTER, int(bz_pw), bz_fsz, bz_col)
				else:
					var dv_b := bz_sp - Vector2(cx, cy)
					if bz_behind:
						dv_b = -dv_b
					if dv_b.length_squared() < 1.0:
						dv_b = Vector2(0.0, 1.0)
					var dir_b := dv_b.normalized()
					var min_xb: float = 36.0
					var max_xb: float = w - 36.0
					var min_yb: float = 88.0
					var max_yb: float = h - 68.0
					var te_b: float = 99999.0
					if absf(dir_b.x) > 0.0001:
						var txb: float = ((max_xb - cx) if dir_b.x > 0.0 else (min_xb - cx)) / dir_b.x
						if txb > 0.0:
							te_b = minf(te_b, txb)
					if absf(dir_b.y) > 0.0001:
						var tyb: float = ((max_yb - cy) if dir_b.y > 0.0 else (min_yb - cy)) / dir_b.y
						if tyb > 0.0:
							te_b = minf(te_b, tyb)
					var tip_b := Vector2(clampf(cx + dir_b.x * te_b, min_xb, max_xb), clampf(cy + dir_b.y * te_b, min_yb, max_yb))
					var perp_b := Vector2(-dir_b.y, dir_b.x)
					var esz_b: float = 11.5 if is_mob_hud else 10.0
					var arr_sh := PackedVector2Array([
						tip_b + dir_b * (esz_b + 2.0),
						tip_b - dir_b * (esz_b * 0.65 + 1.4) - perp_b * (esz_b * 0.72 + 1.6),
						tip_b - dir_b * (esz_b * 0.16),
						tip_b - dir_b * (esz_b * 0.65 + 1.4) + perp_b * (esz_b * 0.72 + 1.6),
					])
					var arr_fg := PackedVector2Array([
						tip_b + dir_b * esz_b,
						tip_b - dir_b * (esz_b * 0.65) - perp_b * (esz_b * 0.68),
						tip_b - dir_b * (esz_b * 0.24),
						tip_b - dir_b * (esz_b * 0.65) + perp_b * (esz_b * 0.68),
					])
					draw_colored_polygon(arr_sh, bz_sh)
					draw_colored_polygon(arr_fg, bz_col)
					var b_fsz: int = 8 + mob_f
					var b_pw: float = 136.0 if is_mob_hud else 118.0
					var b_ph: float = 17.0 if is_mob_hud else 14.5
					var b_in: Vector2 = tip_b - dir_b * 34.0
					var b_px: float = clampf(b_in.x, b_pw * 0.5 + 12.0, w - b_pw * 0.5 - 12.0)
					var b_py: float = clampf(b_in.y - b_ph * 0.5, 76.0, h - b_ph - 48.0)
					var short_bz: String = ("BATTLE %.1f KM" % (bz_dist_m / 1000.0)) if bz_dist_m >= 1000.0 else ("BATTLE %d M" % int(roundf(bz_dist_m)))
					draw_rect(Rect2(b_px - b_pw * 0.5, b_py, b_pw, b_ph), Color(0.014, 0.020, 0.030, 0.72), true)
					draw_rect(Rect2(b_px - b_pw * 0.5, b_py, b_pw, b_ph), Color(bz_col.r, bz_col.g, bz_col.b, 0.36), false, 1.0)
					draw_string(font, Vector2(b_px - b_pw * 0.5, b_py + (12.5 if is_mob_hud else 11.0)), short_bz, HORIZONTAL_ALIGNMENT_CENTER, int(b_pw), b_fsz, bz_col)

			# High-contrast 3D-to-2D projected tactical starfighter markers (readable over Hoth snow, Geonosis dust & deep space)
			var ref_pos: Vector3 = hud._player.global_position if (hud._player != null and is_instance_valid(hud._player)) else hud._cam.global_position
			for c in hud._contacts:
				if not (c is Dictionary):
					continue
				var team_c: String = str(c.get("team", ""))
				if team_c != "enemy" and team_c != "ally":
					continue
				var n: Node3D = c.get("node", null)
				if n == null or not is_instance_valid(n) or n == hud._player:
					continue
				if n.get("alive") != null and not bool(n.get("alive")):
					continue
				if n.get("is_hyperspace_exiting") != null and bool(n.get("is_hyperspace_exiting")):
					continue
				var is_gw: bool = (n.get("walker_kind") != null)
				var gw_kind: String = str(n.get("walker_kind")) if is_gw else ""
				var is_small_gw: bool = is_gw and (gw_kind == "dwarf_spider" or gw_kind == "homing_spider" or gw_kind == "atst")
				var is_heavy_gw: bool = is_gw and (gw_kind == "atat" or gw_kind == "atact" or gw_kind == "atte")
				var npos: Vector3 = n.global_position
				var dist: float = ref_pos.distance_to(npos)
				var behind: bool = hud._cam.is_position_behind(npos)
				var sp: Vector2 = hud._cam.unproject_position(npos)
				var in_view: bool = (not behind) and sp.x >= 20.0 and sp.x <= w - 20.0 and sp.y >= 20.0 and sp.y <= h - 20.0
				if team_c == "enemy":
					if in_view:
						if n != hud._lock_target:
							if is_small_gw:
								if dist <= 680.0:
									var gdf: float = clampf(dist / 680.0, 0.0, 1.0)
									var half_sz: float = lerpf(6.5, 4.6, gdf)
									var gma: float = lerpf(0.88, 0.48, gdf)
									var gen_col := Color(1.0, 0.36, 0.22, gma)
									var ghp_raw: float = FlightHUD.get_target_health_fraction(n)
									var ghp_f: float = 1.0 if ghp_raw < 0.0 else ghp_raw
									_draw_health_perimeter_diamond(sp, half_sz, ghp_f, Color(1.0, 0.56, 0.30, gma), gen_col, 0.62)
							elif dist <= 1800.0:
								var df: float = clampf(dist / 1800.0, 0.0, 1.0)
								var mr: float = lerpf(11.5, 4.8, sqrt(df))
								var ma: float = lerpf(0.95, 0.56, df)
								var en_ion: bool = n.has_method("is_ion_disabled") and bool(n.call("is_ion_disabled"))
								var en_col := Color(0.28, 0.92, 1.0, ma) if en_ion else (Color(1.0, 0.34, 0.20, ma) if dist < 850.0 else Color(1.0, 0.54, 0.24, ma))
								var en_base := Color(0.38, 0.94, 1.0, ma) if en_ion else Color(1.0, 0.58, 0.30, ma)
								var hp_raw: float = FlightHUD.get_target_health_fraction(n)
								var hp_f: float = 1.0 if hp_raw < 0.0 else hp_raw
								_draw_health_perimeter_diamond(sp, mr, hp_f, en_base, en_col, 0.72 if dist < 950.0 else 0.58)
								if en_ion and dist < 1100.0:
									draw_string(font, Vector2(sp.x - 16.0, sp.y + mr + 10.0), "ION", HORIZONTAL_ALIGNMENT_CENTER, 32, 8 + mob_f, Color(0.36, 0.94, 1.0, ma))
								if dist < 950.0 and dist > 420.0:
									draw_circle(sp, 1.8, Color(0.012, 0.016, 0.028, ma * 0.85))
									draw_circle(sp, 1.0, en_col)
					elif (not is_small_gw) and (((not is_gw) and dist <= 1200.0) or (is_heavy_gw and dist <= 720.0)):
						var dv := sp - Vector2(cx, cy)
						if behind:
							dv = -dv
						if dv.length_squared() < 1.0:
							continue
						var dir := dv.normalized()
						var min_x: float = 28.0
						var max_x: float = w - 28.0
						var min_y: float = 84.0
						var max_y: float = h - 54.0
						var t_edge: float = 99999.0
						if absf(dir.x) > 0.0001:
							var tx_e: float = ((max_x - cx) if dir.x > 0.0 else (min_x - cx)) / dir.x
							if tx_e > 0.0:
								t_edge = minf(t_edge, tx_e)
						if absf(dir.y) > 0.0001:
							var ty_e: float = ((max_y - cy) if dir.y > 0.0 else (min_y - cy)) / dir.y
							if ty_e > 0.0:
								t_edge = minf(t_edge, ty_e)
						var tip := Vector2(clampf(cx + dir.x * t_edge, min_x, max_x), clampf(cy + dir.y * t_edge, min_y, max_y))
						var perp := Vector2(-dir.y, dir.x)
						var max_edge_d: float = 720.0 if is_heavy_gw else 1200.0
						var pf: float = clampf(1.0 - dist / max_edge_d, 0.0, 1.0)
						var ea: float = lerpf(0.56, 0.96, pf)
						var esz: float = lerpf(7.0, 10.5, pf)
						var sh_arr := PackedVector2Array([
							tip + dir * (esz + 1.8),
							tip - dir * (esz * 0.62 + 1.2) - perp * (esz * 0.64 + 1.5),
							tip - dir * (esz * 0.16),
							tip - dir * (esz * 0.62 + 1.2) + perp * (esz * 0.64 + 1.5),
						])
						var fg_arr := PackedVector2Array([
							tip + dir * esz,
							tip - dir * (esz * 0.62) - perp * (esz * 0.60),
							tip - dir * (esz * 0.24),
							tip - dir * (esz * 0.62) + perp * (esz * 0.60),
						])
						draw_colored_polygon(sh_arr, Color(0.012, 0.016, 0.028, ea * 0.88))
						draw_colored_polygon(fg_arr, Color(1.0, 0.30, 0.22, ea))
				elif team_c == "ally" and in_view and dist <= (680.0 if is_small_gw else 1400.0):
					var af: float = clampf(dist / 1400.0, 0.0, 1.0)
					var ar: float = lerpf(7.2, 4.0, sqrt(af))
					var aa: float = lerpf(0.86, 0.44, af)
					var ac := sp + Vector2(0.0, -ar * 0.35)
					var chev := PackedVector2Array([
						ac + Vector2(-ar, ar * 0.46),
						ac + Vector2(0.0, -ar * 0.64),
						ac + Vector2(ar, ar * 0.46),
					])
					draw_polyline(chev, Color(0.01, 0.02, 0.04, aa * 0.86), 3.3, true)
					draw_polyline(chev, Color(0.36, 0.88, 1.0, aa), 1.6, true)

			if not hud._lead_info.is_empty():
				var lpt: Vector3 = hud._lead_info["point"]
				if not hud._cam.is_position_behind(lpt):
					var lp := hud._cam.unproject_position(lpt)
					on_tgt = lp.distance_to(Vector2(cx, cy)) < 26.0
					if hud._lock_target != null and is_instance_valid(hud._lock_target) and not hud._cam.is_position_behind(hud._lock_target.global_position):
						var tp := hud._cam.unproject_position(hud._lock_target.global_position)
						draw_dashed_line(tp, lp, Color(1.0, 0.85, 0.31, 0.44), 1.2, 4.0)
					var lr := 8.2
					var lead_dia := PackedVector2Array([Vector2(lp.x, lp.y - lr), Vector2(lp.x + lr, lp.y), Vector2(lp.x, lp.y + lr), Vector2(lp.x - lr, lp.y), Vector2(lp.x, lp.y - lr)])
					draw_polyline(lead_dia, Color(0.01, 0.015, 0.028, 0.82), 3.6, true)
					draw_polyline(lead_dia, Color(1.0, 0.86, 0.32), 1.85, true)

			var seek_t: Node3D = hud._missile_seek_target if (hud._missile_seeking and hud._missile_seek_target != null and is_instance_valid(hud._missile_seek_target)) else hud._lock_target
			var m_locked_tgt: bool = hud._missile_seeking and hud._lock_progress >= 0.92 and seek_t != null and is_instance_valid(seek_t)
			if hud._lock_target != null and is_instance_valid(hud._lock_target):
				var tpos := hud._lock_target.global_position
				if not hud._cam.is_position_behind(tpos):
					var sp := hud._cam.unproject_position(tpos)
					var raw_hp: float = FlightHUD.get_target_health_fraction(hud._lock_target)
					var hp_f: float = 1.0 if raw_hp < 0.0 else raw_hp
					var bold_col: Color
					var lock_ion: bool = hud._lock_target.has_method("is_ion_disabled") and bool(hud._lock_target.call("is_ion_disabled"))
					if lock_ion:
						bold_col = Color(0.28, 0.94, 1.0, 0.98)
					elif m_locked_tgt and hud._lock_target == seek_t:
						bold_col = Color(1.0, 0.24, 0.20, 0.98)
					elif hp_f >= 0.55:
						bold_col = Color(1.0, 0.42, 0.22, 0.96)
					elif hp_f >= 0.25:
						bold_col = Color(1.0, 0.74, 0.20, 0.96)
					else:
						var lp_p: float = 0.65 + 0.35 * sin(hud._time * 12.0)
						bold_col = Color(1.0, 0.18, 0.16, lp_p)
					_draw_health_perimeter_diamond(sp, 19.5, hp_f, Color(0.36, 0.94, 1.0) if lock_ion else Color(1.0, 0.62, 0.34), bold_col, 1.0)
					if lock_ion:
						draw_string(font, Vector2(sp.x - 28.0, sp.y + 30.0), "ION DISABLED", HORIZONTAL_ALIGNMENT_CENTER, 56, 9 + mob_f, Color(0.36, 0.95, 1.0, 0.96))
			if hud._missile_seeking:
				var ring_c := Color(1.0, 0.32, 0.24, 0.62) if m_locked_tgt else Color(1.0, 0.66, 0.22, 0.52)
				for qi in range(4):
					var qa0: float = float(qi) * (PI * 0.5) + 0.24
					var qa1: float = qa0 + (PI * 0.5) - 0.48
					draw_arc(Vector2(cx, cy), 58.0, qa0, qa1, 14, ring_c, 1.6, true)
				if seek_t != null and is_instance_valid(seek_t) and not hud._cam.is_position_behind(seek_t.global_position):
					var sp_s: Vector2 = hud._cam.unproject_position(seek_t.global_position)
					if seek_t != hud._lock_target:
						var s_hp_raw: float = FlightHUD.get_target_health_fraction(seek_t)
						var s_hp: float = 1.0 if s_hp_raw < 0.0 else s_hp_raw
						var s_col: Color = Color(1.0, 0.24, 0.20, 0.98) if m_locked_tgt else Color(1.0, 0.62, 0.24, 0.96)
						_draw_health_perimeter_diamond(sp_s, 19.5, s_hp, Color(1.0, 0.62, 0.34), s_col, 1.0)
					var prog_s: float = clampf(hud._lock_progress, 0.0, 1.0)
					var szb: float = lerpf(44.0, 25.0, prog_s)
					var b: float = szb * 0.36
					var lc := Color(1.0, 0.26, 0.20) if m_locked_tgt else Color(1.0, 0.68, 0.22)
					var lsh := Color(0.01, 0.015, 0.028, 0.88)
					var lb_tl := PackedVector2Array([sp_s + Vector2(-szb, -szb + b), sp_s + Vector2(-szb, -szb), sp_s + Vector2(-szb + b, -szb)])
					var lb_tr := PackedVector2Array([sp_s + Vector2(szb - b, -szb), sp_s + Vector2(szb, -szb), sp_s + Vector2(szb, -szb + b)])
					var lb_bl := PackedVector2Array([sp_s + Vector2(-szb, szb - b), sp_s + Vector2(-szb, szb), sp_s + Vector2(-szb + b, szb)])
					var lb_br := PackedVector2Array([sp_s + Vector2(szb - b, szb), sp_s + Vector2(szb, szb), sp_s + Vector2(szb, szb - b)])
					draw_polyline(lb_tl, lsh, 4.0, true)
					draw_polyline(lb_tr, lsh, 4.0, true)
					draw_polyline(lb_bl, lsh, 4.0, true)
					draw_polyline(lb_br, lsh, 4.0, true)
					draw_polyline(lb_tl, lc, 2.2, true)
					draw_polyline(lb_tr, lc, 2.2, true)
					draw_polyline(lb_bl, lc, 2.2, true)
					draw_polyline(lb_br, lc, 2.2, true)
					if m_locked_tgt:
						var pulse_d: float = 29.0 + sin(hud._time * 10.0) * 2.0
						var lock_dia := PackedVector2Array([sp_s + Vector2(0.0, -pulse_d), sp_s + Vector2(pulse_d, 0.0), sp_s + Vector2(0.0, pulse_d), sp_s + Vector2(-pulse_d, 0.0), sp_s + Vector2(0.0, -pulse_d)])
						draw_polyline(lock_dia, Color(0.01, 0.015, 0.028, 0.72), 3.0, true)
						draw_polyline(lock_dia, Color(1.0, 0.28, 0.22, 0.92), 1.6, true)
						_HudIcons.draw_hud_icon(self, "lock", sp_s + Vector2(0.0, -34.0), 6.5, Color(1.0, 0.30, 0.24), 0)

		# Virtual-stick steering indicator (shows exact live mouse/stick deflection)
		if hud._aim_stick.length() > 0.03:
			var s_off := hud._aim_stick.limit_length(1.0) * 68.0
			var sp_pt := Vector2(cx, cy) + s_off
			var st_col: Color = hud._cockpit_reticle_col if hud._cockpit_mode else Color(0.86, 0.98, 1.0, 0.82)
			draw_dashed_line(Vector2(cx, cy), sp_pt, Color(st_col.r, st_col.g, st_col.b, 0.38), 1.0, 4.0)
			draw_arc(sp_pt, 5.5, 0.0, TAU, 16, Color(st_col.r, st_col.g, st_col.b, 0.84), 1.4, true)
			draw_circle(sp_pt, 1.8, Color.WHITE)

		# Bore sight reticle: authentic Era x Faction cockpit gunsight in cockpit view,
		# clean Star Wars cobalt-ice ring in 3rd-person view.
		var ret_sh := Color(0.01, 0.015, 0.022, 0.72)
		if hud._cockpit_mode:
			var rc: Color = SwUiTheme.ALERT_RED if on_tgt else hud._cockpit_reticle_col
			var r_ctr := Vector2(cx, cy)
			match hud._cockpit_reticle_style:
				"ot_empire":
					# Original Trilogy Sienar TIE / Imperial angular octagonal gunsight
					var oct_pts := PackedVector2Array()
					var r_o: float = 19.0
					for oi in range(9):
						var ang: float = PI * 0.125 + float(oi % 8) * (TAU / 8.0)
						oct_pts.append(r_ctr + Vector2(cos(ang) * r_o, sin(ang) * r_o))
					draw_polyline(oct_pts, ret_sh, 3.2, true)
					draw_polyline(oct_pts, rc, 1.45, true)
					for d_sgn in [Vector2(-1.0, -1.0), Vector2(1.0, -1.0), Vector2(-1.0, 1.0), Vector2(1.0, 1.0)]:
						var dv: Vector2 = (d_sgn as Vector2).normalized()
						draw_line(r_ctr + dv * 23.0, r_ctr + dv * 9.0, ret_sh, 3.0)
						draw_line(r_ctr + dv * 23.0, r_ctr + dv * 9.0, rc, 1.45)
					draw_line(Vector2(cx - 6.0, cy), Vector2(cx + 6.0, cy), ret_sh, 2.6)
					draw_line(Vector2(cx, cy - 6.0), Vector2(cx, cy + 6.0), ret_sh, 2.6)
					draw_line(Vector2(cx - 6.0, cy), Vector2(cx + 6.0, cy), rc, 1.2)
					draw_line(Vector2(cx, cy - 6.0), Vector2(cx, cy + 6.0), rc, 1.2)
					draw_circle(r_ctr, 1.8, rc)
				"pt_republic":
					# Prequel Republic & Jedi sleek thin-hairline concentric holo gunsight
					draw_arc(r_ctr, 17.5, 0.0, TAU, 40, ret_sh, 2.8, true)
					draw_arc(r_ctr, 17.5, 0.0, TAU, 40, rc, 1.2, true)
					for qi in range(4):
						var qa0: float = float(qi) * (PI * 0.5) + 0.28
						var qa1: float = qa0 + (PI * 0.5) - 0.56
						draw_arc(r_ctr, 10.5, qa0, qa1, 12, ret_sh, 2.4, true)
						draw_arc(r_ctr, 10.5, qa0, qa1, 12, Color(rc.r, rc.g, rc.b, rc.a * 0.85), 1.05, true)
					for ai in range(4):
						var ang_v: float = PI * 0.25 + float(ai) * (PI * 0.5)
						var dv_v := Vector2(cos(ang_v), sin(ang_v))
						draw_line(r_ctr + dv_v * 14.0, r_ctr + dv_v * 22.0, ret_sh, 2.6)
						draw_line(r_ctr + dv_v * 14.0, r_ctr + dv_v * 22.0, rc, 1.15)
					draw_circle(r_ctr, 1.9, Color(0.95, 0.98, 1.0, 0.92))
				"pt_cis":
					# Prequel CIS Separatist / Sith hexagonal droid-optic scanner sight
					var hex_pts := PackedVector2Array()
					var r_h: float = 18.5
					for hi in range(7):
						var ang_h: float = float(hi % 6) * (TAU / 6.0)
						hex_pts.append(r_ctr + Vector2(cos(ang_h) * r_h, sin(ang_h) * r_h))
					draw_polyline(hex_pts, ret_sh, 3.2, true)
					draw_polyline(hex_pts, rc, 1.4, true)
					for ti in range(3):
						var ang_t: float = -PI * 0.5 + float(ti) * (TAU / 3.0)
						var dv_t := Vector2(cos(ang_t), sin(ang_t))
						var pv_t := Vector2(-dv_t.y, dv_t.x)
						var chev_t := PackedVector2Array([
							r_ctr + dv_t * 23.0 - pv_t * 4.2,
							r_ctr + dv_t * 11.5,
							r_ctr + dv_t * 23.0 + pv_t * 4.2,
						])
						draw_polyline(chev_t, ret_sh, 2.8, true)
						draw_polyline(chev_t, rc, 1.35, true)
					draw_circle(r_ctr, 2.0, rc)
				_:
					# Original Trilogy Rebel / Resistance / Bespin 1977 ANH open targeting brackets
					var bw: float = 20.0
					var bh: float = 15.0
					var lip: float = 6.5
					var br_l := PackedVector2Array([Vector2(cx - bw + lip, cy - bh), Vector2(cx - bw, cy - bh), Vector2(cx - bw, cy + bh), Vector2(cx - bw + lip, cy + bh)])
					var br_r := PackedVector2Array([Vector2(cx + bw - lip, cy - bh), Vector2(cx + bw, cy - bh), Vector2(cx + bw, cy + bh), Vector2(cx + bw - lip, cy + bh)])
					draw_polyline(br_l, ret_sh, 3.2, true)
					draw_polyline(br_r, ret_sh, 3.2, true)
					draw_polyline(br_l, rc, 1.45, true)
					draw_polyline(br_r, rc, 1.45, true)
					draw_arc(r_ctr, 8.5, 0.0, TAU, 28, ret_sh, 2.5, true)
					draw_arc(r_ctr, 8.5, 0.0, TAU, 28, Color(rc.r, rc.g, rc.b, rc.a * 0.82), 1.1, true)
					draw_line(Vector2(cx - 25.0, cy), Vector2(cx - 12.0, cy), ret_sh, 2.6)
					draw_line(Vector2(cx + 12.0, cy), Vector2(cx + 25.0, cy), ret_sh, 2.6)
					draw_line(Vector2(cx, cy - 19.0), Vector2(cx, cy - 11.0), ret_sh, 2.6)
					draw_line(Vector2(cx, cy + 11.0), Vector2(cx, cy + 19.0), ret_sh, 2.6)
					draw_line(Vector2(cx - 25.0, cy), Vector2(cx - 12.0, cy), rc, 1.25)
					draw_line(Vector2(cx + 12.0, cy), Vector2(cx + 25.0, cy), rc, 1.25)
					draw_line(Vector2(cx, cy - 19.0), Vector2(cx, cy - 11.0), rc, 1.25)
					draw_line(Vector2(cx, cy + 11.0), Vector2(cx, cy + 19.0), rc, 1.25)
					draw_circle(r_ctr, 1.9, Color(0.96, 0.92, 0.80, 0.94))
		else:
			var bc := SwUiTheme.ALERT_RED if on_tgt else SwUiTheme.HOLO_ICE
			SwUiTheme.draw_glow_ring(self, Vector2(cx, cy), 16.0, bc, 1.35, 36)
			draw_line(Vector2(cx - 23, cy), Vector2(cx - 11, cy), bc, 1.4)
			draw_line(Vector2(cx + 11, cy), Vector2(cx + 23, cy), bc, 1.4)
			draw_line(Vector2(cx, cy - 23), Vector2(cx, cy - 11), bc, 1.4)
			draw_line(Vector2(cx, cy + 11), Vector2(cx, cy + 23), bc, 1.4)
			draw_circle(Vector2(cx, cy), 2.1, SwUiTheme.HOLO_WHITE)

		# Hit-confirm flash
		if hud._hit_confirm_t > 0.0:
			var k := clampf(hud._hit_confirm_t / 0.18, 0.0, 1.0)
			var hc := Color(1.0, 0.88, 0.46, k)
			var ri := 10.0 + (1.0 - k) * 4.0
			var ro := ri + 7.5
			draw_line(Vector2(cx - ro, cy - ro), Vector2(cx - ri, cy - ri), hc, 2.2)
			draw_line(Vector2(cx + ro, cy - ro), Vector2(cx + ri, cy - ri), hc, 2.2)
			draw_line(Vector2(cx - ro, cy + ro), Vector2(cx - ri, cy + ri), hc, 2.2)
			draw_line(Vector2(cx + ro, cy + ro), Vector2(cx + ri, cy + ri), hc, 2.2)

		# Unmistakable geometric Kill-Confirm double-X + shock-diamond flash (ZERO text/trick banners!)
		if hud._kill_confirm_t > 0.0:
			var kk: float = clampf(hud._kill_confirm_t / 0.44, 0.0, 1.0)
			var ease_out: float = 1.0 - pow(1.0 - kk, 2.0)
			var kc := Color(1.0, 0.26, 0.14, ease_out)
			var kw := Color(1.0, 0.92, 0.72, ease_out * 0.92)
			var kri: float = 11.0 + (1.0 - kk) * 14.0
			var kro: float = kri + 13.0
			for sgn in [Vector2(-1.0, -1.0), Vector2(1.0, -1.0), Vector2(-1.0, 1.0), Vector2(1.0, 1.0)]:
				var sv: Vector2 = sgn as Vector2
				draw_line(Vector2(cx, cy) + sv * kri, Vector2(cx, cy) + sv * kro, Color(0.01, 0.015, 0.025, ease_out * 0.85), 5.2)
				draw_line(Vector2(cx, cy) + sv * kri, Vector2(cx, cy) + sv * kro, kc, 3.0)
				draw_line(Vector2(cx, cy) + sv * (kri + 2.0), Vector2(cx, cy) + sv * (kro - 3.5), kw, 1.4)
			var dr_k: float = 18.0 + (1.0 - kk) * 26.0
			var k_dia := PackedVector2Array([
				Vector2(cx, cy - dr_k), Vector2(cx + dr_k, cy),
				Vector2(cx, cy + dr_k), Vector2(cx - dr_k, cy), Vector2(cx, cy - dr_k)
			])
			draw_polyline(k_dia, Color(1.0, 0.44, 0.18, ease_out * 0.82), 2.0, true)

		# Pull-Up altitude warning (compact icon-only chevron badge)
		if hud._alt_warning:
			var wp := 0.55 + 0.45 * sin(hud._time * 14.0)
			var pu_w := 46.0 if is_mob_hud else 40.0
			var pu_h := 28.0 if is_mob_hud else 24.0
			var pu_x := cx - pu_w * 0.5
			draw_rect(Rect2(pu_x, cy + 44, pu_w, pu_h), SwUiTheme.BG_MATTE, true)
			draw_rect(Rect2(pu_x, cy + 44 + pu_h - 2.0, pu_w, 2.0), Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, wp), true)
			_HudIcons.draw_hud_icon(self, "pull_up", Vector2(cx, cy + 44 + pu_h * 0.46), 11.0 if is_mob_hud else 9.5, Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, 0.72 + wp * 0.28), 0)

		# Compact top-right combat killfeed (strictly NO trick/combo overlays!)
		var kf_w := 334.0 if is_mob_hud else 302.0
		var kf_h := 20.0 if is_mob_hud else 17.0
		var kf_step := 23.0 if is_mob_hud else 20.0
		var kf_x := w - (kf_w + 16.0)
		for ki in range(hud._killfeed.size()):
			var kf: Dictionary = hud._killfeed[ki]
			var ka := clampf(float(kf["t"]) / 0.8, 0.0, 1.0)
			var kc: Color = kf["col"]
			var ky := 62.0 + float(ki) * kf_step
			draw_rect(Rect2(kf_x, ky, kf_w, kf_h), Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.76 * ka), true)
			draw_rect(Rect2(w - 18.0, ky, 2.0, kf_h), Color(kc.r, kc.g, kc.b, ka), true)
			draw_string(font, Vector2(kf_x + 6.0, ky + (14.5 if is_mob_hud else 12.5)), str(kf["text"]), HORIZONTAL_ALIGNMENT_RIGHT, int(kf_w - 14.0), 9 + mob_f, Color(kc.r, kc.g, kc.b, ka))

		# 5. BOTTOM-CENTER ABILITY TILES (2 OR 3 DYNAMIC) + SQUADRONS BOOST/DRIFT BAR + FIRE-LINK PILL + SHORT TACTICAL NOTICE
		var tw := 94.0 if compact else 114.0
		var th := 26.0 if compact else 30.0
		var tile_y := h - th - (10.0 if compact else 16.0)
		var gap_ab := 6.0 if compact else 8.0
		var stride := tw + gap_ab
		var n_ab: int = clampi(hud._ability_specs.size(), 1, 3)
		var bst_h := 15.0 if is_mob_hud else 14.0
		var bst_y := tile_y - bst_h - 6.0
		var has_emerg: bool = (hud._buzz_count > 0 or hud._overheated)
		if hud._notice_t > 0.0 and not hud._notice_text.is_empty():
			var np := clampf(hud._notice_t / 0.4, 0.0, 1.0)
			var nh := 22.0 if is_mob_hud else 18.0
			var ny: float = (h - ((74.0 if is_mob_hud else 68.0) if has_emerg else (48.0 if is_mob_hud else 46.0))) if hud._cockpit_mode else (bst_y - ((76.0 if is_mob_hud else 70.0) if hud._buzz_count > 0 else (54.0 if is_mob_hud else 49.0)))
			var nw := minf(380.0 if is_mob_hud else 320.0, w - 40.0)
			draw_rect(Rect2(cx - nw * 0.5, ny, nw, nh), Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.86 * np), true)
			draw_rect(Rect2(cx - nw * 0.5, ny, 2.5, nh), Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.90 * np), true)
			draw_string(font, Vector2(cx - nw * 0.5 + 4.0, ny + (15.5 if is_mob_hud else 13.0)), hud._notice_text, HORIZONTAL_ALIGNMENT_CENTER, int(nw - 8.0), 10 + mob_f, Color(hud._notice_col.r, hud._notice_col.g, hud._notice_col.b, np))
		if has_emerg:
			var bpulse := 0.55 + 0.45 * sin(hud._time * 14.0)
			var is_buzz_al: bool = hud._buzz_count > 0
			var bw_pill := (346.0 if is_buzz_al else 296.0) if is_mob_hud else (306.0 if is_buzz_al else 248.0)
			var bh_pill := (24.0 if is_buzz_al else 20.0) if is_mob_hud else (20.0 if is_buzz_al else 16.0)
			var by_pill: float = (h - (52.0 if is_mob_hud else 50.0)) if hud._cockpit_mode else (bst_y - (56.0 if is_mob_hud else 51.0))
			var wing_key := "[SQR]" if hud._input_hint_mode.begins_with("pad") else "[F]"
			var alert_txt: String = ("BUZZ DROIDS (%d) - BOOST / %s WINGS / ROLL" % [hud._buzz_count, wing_key]) if is_buzz_al else "WEAPONS OVERHEATED"
			var bg_al: Color = Color(0.18, 0.03, 0.025, 0.90) if is_buzz_al else SwUiTheme.BG_MATTE
			draw_rect(Rect2(cx - bw_pill * 0.5, by_pill, bw_pill, bh_pill), bg_al, true)
			var red_a := 0.62 + bpulse * 0.38
			draw_rect(Rect2(cx - bw_pill * 0.5, by_pill, bw_pill, bh_pill), Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, red_a * 0.72), false, 1.4 if is_buzz_al else 1.0)
			draw_rect(Rect2(cx - bw_pill * 0.5, by_pill, 3.0, bh_pill), Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, red_a), true)
			draw_rect(Rect2(cx - bw_pill * 0.5, by_pill + bh_pill - 2.0, bw_pill, 2.0), Color(SwUiTheme.ALERT_RED.r, SwUiTheme.ALERT_RED.g, SwUiTheme.ALERT_RED.b, red_a), true)
			SwUiTheme.draw_crimson_glyph(self, Vector2(cx - bw_pill * 0.5 + 14.0, by_pill + bh_pill * 0.5), 5.4 if is_buzz_al else 4.8)
			draw_string(font, Vector2(cx - bw_pill * 0.5 + 24.0, by_pill + (16.5 if is_mob_hud else 14.0)), alert_txt, HORIZONTAL_ALIGNMENT_CENTER, int(bw_pill - 28.0), (9 if is_buzz_al else 8) + mob_f, SwUiTheme.HOLO_WHITE)
		if not hud._cockpit_mode:
			var key_badges: Array[String] = []
			if n_ab <= 2:
				if hud._input_hint_mode.begins_with("pad"):
					key_badges = ["L1", "R1"]
				elif hud._input_hint_mode == "kb2":
					key_badges = ["KP1", "KP2"]
				elif hud._input_hint_mode == "kbm":
					key_badges = ["Q", "E"]
				else:
					key_badges = ["L1/Q", "R1/E"]
			else:
				if hud._input_hint_mode.begins_with("pad"):
					key_badges = ["L1", "L+R", "R1"]
				elif hud._input_hint_mode == "kb2":
					key_badges = ["KP1", "KP2", "KP3"]
				elif hud._input_hint_mode == "kbm":
					key_badges = ["Q", "R", "E"]
				else:
					key_badges = ["L1/Q", "L+R/R", "R1/E"]
			var has_fold_wings := (hud._player != null and is_instance_valid(hud._player) and hud._player.has_method("has_foldable_wings") and bool(hud._player.call("has_foldable_wings")))
			var show_wing_icon: bool = has_fold_wings and (hud._input_hint_mode.begins_with("pad") or hud._input_hint_mode == "kb2")
			var link_state: int = 0
			if hud._player != null and is_instance_valid(hud._player):
				link_state = int(hud._player.get("fire_link_mode"))
			elif "QUAD" in hud._fire_link_lbl.to_upper():
				link_state = 2
			elif "DUAL" in hud._fire_link_lbl.to_upper():
				link_state = 1
			var pw := (84.0 if is_mob_hud else 72.0) if show_wing_icon else (64.0 if is_mob_hud else 56.0)
			var ph := 22.0 if is_mob_hud else 20.0
			var pill_y := (h - (30.0 if is_mob_hud else 26.0)) if hud._input_hint_mode == "touch" else (bst_y - ph - 5.0)
			var has_pwr_w: bool = (hud._player != null and is_instance_valid(hud._player) and hud._player.has_method("get_power_pips"))
			var pwr_w: float = (154.0 if is_mob_hud else 142.0) if has_pwr_w else 0.0
			var gap_p: float = 8.0 if has_pwr_w else 0.0
			var total_pw: float = pw + gap_p + pwr_w
			var link_x0: float = cx - total_pw * 0.5
			var link_cx: float = link_x0 + pw * 0.5
			draw_rect(Rect2(link_x0, pill_y, pw, ph), SwUiTheme.BG_MATTE, true)
			draw_rect(Rect2(link_x0, pill_y + ph - 1.5, pw, 1.5), SwUiTheme.AMBER_ACCENT, true)
			if show_wing_icon:
				_HudIcons.draw_hud_icon(self, "link", Vector2(link_cx - pw * 0.24, pill_y + ph * 0.48), 7.5 if is_mob_hud else 6.8, SwUiTheme.AMBER_SOFT, link_state)
				draw_line(Vector2(link_cx, pill_y + 4.0), Vector2(link_cx, pill_y + ph - 5.0), Color(1.0, 1.0, 1.0, 0.20), 1.0)
				var wf_st: int = 1 if (hud._player != null and is_instance_valid(hud._player) and bool(hud._player.get("_wings_folded"))) else 0
				_HudIcons.draw_hud_icon(self, "wings", Vector2(link_cx + pw * 0.24, pill_y + ph * 0.48), 7.2 if is_mob_hud else 6.5, SwUiTheme.AMBER_SOFT, wf_st)
			else:
				_HudIcons.draw_hud_icon(self, "link", Vector2(link_cx, pill_y + ph * 0.48), 7.8 if is_mob_hud else 7.0, SwUiTheme.AMBER_SOFT, link_state)
			if has_pwr_w:
				# Squadrons 3-System Power Distribution Widget (WPN / ENG / SHD) paired cleanly beside Fire-Link pill
				var pwr_x0: float = link_x0 + pw + gap_p
				var pips_d: Dictionary = hud._player.call("get_power_pips") as Dictionary
				var pm: int = int(pips_d.get("mode", 0))
				var p_has_shd: bool = bool(pips_d.get("has_shd", true))
				var p_acc: Color = Color(0.76, 0.96, 1.0) if pm == 1 else (Color(1.0, 0.42, 0.26) if pm == 2 else (Color(0.30, 0.84, 1.0) if pm == 3 else SwUiTheme.AMBER_ACCENT))
				draw_rect(Rect2(pwr_x0, pill_y, pwr_w, ph), SwUiTheme.BG_MATTE, true)
				draw_rect(Rect2(pwr_x0, pill_y + ph - 1.5, pwr_w, 1.5), p_acc, true)
				var p_key: String = ("DPAD" if SquadronState.dpad_mode == "power" else "A") if hud._input_hint_mode.begins_with("pad") else ("X" if hud._input_hint_mode == "kbm" else "X/A")
				var pk_w: float = 28.0 if p_key.length() > 3 else 22.0
				draw_string(font, Vector2(pwr_x0 + 2.0, pill_y + ph - 5.5), p_key, HORIZONTAL_ALIGNMENT_CENTER, int(pk_w), 7 + (1 if is_mob_hud else 0), SwUiTheme.AUREBESH_SAND)
				draw_line(Vector2(pwr_x0 + pk_w + 2.0, pill_y + 4.0), Vector2(pwr_x0 + pk_w + 2.0, pill_y + ph - 5.0), Color(1.0, 1.0, 1.0, 0.18), 1.0)
				var ch_defs: Array = [
					["W", int(pips_d.get("wpn", 4)), Color(1.0, 0.36, 0.24), pm == 2, true],
					["E", int(pips_d.get("eng", 4)), Color(0.84, 0.98, 1.0), pm == 1, true],
					["S", int(pips_d.get("shd", 4)), Color(0.28, 0.84, 1.0), pm == 3, p_has_shd],
				]
				var ch_area_x: float = pwr_x0 + pk_w + 6.0
				var ch_area_w: float = pwr_w - pk_w - 10.0
				var ch_slot_w: float = ch_area_w / 3.0
				for ci in range(3):
					var ch: Array = ch_defs[ci] as Array
					var ch_x: float = ch_area_x + float(ci) * ch_slot_w
					var ch_lbl: String = str(ch[0])
					var ch_val: int = int(ch[1])
					var ch_col: Color = ch[2] as Color
					var ch_hi: bool = bool(ch[3])
					var ch_en: bool = bool(ch[4])
					draw_string(font, Vector2(ch_x, pill_y + ph - 5.5), ch_lbl, HORIZONTAL_ALIGNMENT_LEFT, 10, 8 + (1 if is_mob_hud else 0), (ch_col if ch_hi else SwUiTheme.HOLO_WHITE) if ch_en else Color(0.36, 0.40, 0.46, 0.72))
					var bar_x0: float = ch_x + 10.0
					var bar_w_tot: float = maxf(16.0, ch_slot_w - 13.0)
					var pip_cnt: int = 4
					var pip_gap: float = 1.5
					var pip_w: float = (bar_w_tot - pip_gap * float(pip_cnt - 1)) / float(pip_cnt)
					var lit_pips: int = clampi(int(roundf(float(ch_val) * 0.5)), 0, pip_cnt) if ch_en else 0
					var pip_h: float = 7.0 if is_mob_hud else 6.0
					var pip_y: float = pill_y + (ph - pip_h) * 0.5 - 1.0
					for pi in range(pip_cnt):
						var px_i: float = bar_x0 + float(pi) * (pip_w + pip_gap)
						var is_lit: bool = pi < lit_pips
						var pc: Color = (ch_col if ch_hi else Color(ch_col.r, ch_col.g, ch_col.b, 0.80)) if is_lit else Color(1.0, 1.0, 1.0, 0.10 if ch_en else 0.04)
						draw_rect(Rect2(px_i, pip_y, pip_w, pip_h), pc, true)
			if hud._input_hint_mode != "touch":
				# Universal Squadrons Boost / Drift Capacitor Gauge directly above ability tiles
				var row_w: float = float(n_ab) * tw + float(n_ab - 1) * gap_ab
				var bst_w: float = maxf(212.0, row_w)
				var bst_x: float = cx - bst_w * 0.5
				var bst_e: float = 1.0
				var bst_min: float = 0.25
				var bst_act: bool = hud._boosting
				var drf_act: bool = false
				if hud._player != null and is_instance_valid(hud._player):
					if hud._player.has_method("get_boost_energy"):
						bst_e = clampf(float(hud._player.call("get_boost_energy")), 0.0, 1.0)
					if hud._player.has_method("get_boost_min_ignite"):
						bst_min = clampf(float(hud._player.call("get_boost_min_ignite")), 0.05, 0.8)
					if hud._player.has_method("is_boost_active"):
						bst_act = bool(hud._player.call("is_boost_active"))
					if hud._player.has_method("is_drift_active"):
						drf_act = bool(hud._player.call("is_drift_active"))
				var bst_rdy: bool = (bst_e >= bst_min) or bst_act or drf_act
				var bst_key: String = "L3" if hud._input_hint_mode.begins_with("pad") else ("SHF" if hud._input_hint_mode == "kbm" else ("BKSP" if hud._input_hint_mode == "kb2" else "L3/SHF"))
				var bst_col: Color = Color(1.0, 0.78, 0.24) if drf_act else (Color(0.72, 0.98, 1.0) if bst_act else (Color(0.32, 0.88, 1.0) if bst_rdy else Color(0.46, 0.56, 0.66)))
				draw_rect(Rect2(bst_x, bst_y, bst_w, bst_h), SwUiTheme.BG_MATTE, true)
				draw_rect(Rect2(bst_x, bst_y, bst_w, bst_h), Color(bst_col.r, bst_col.g, bst_col.b, 0.82 if (bst_act or drf_act) else 0.44), false, 1.0)
				var lbl_l_w: float = 42.0 if bst_key.length() > 3 else 28.0
				var lbl_r_w: float = 38.0
				var trk_x: float = bst_x + lbl_l_w + 4.0
				var trk_w: float = maxf(40.0, bst_w - lbl_l_w - lbl_r_w - 10.0)
				var trk_y: float = bst_y + 3.0
				var trk_h: float = bst_h - 6.0
				draw_rect(Rect2(trk_x, trk_y, trk_w, trk_h), Color(1.0, 1.0, 1.0, 0.10), true)
				if bst_e > 0.005:
					draw_rect(Rect2(trk_x, trk_y, trk_w * bst_e, trk_h), bst_col, true)
				var tick_x: float = trk_x + trk_w * bst_min
				draw_line(Vector2(tick_x, bst_y + 1.5), Vector2(tick_x, bst_y + bst_h - 1.5), Color(1.0, 1.0, 1.0, 0.55), 1.0)
				draw_string(font, Vector2(bst_x + 4.0, bst_y + bst_h - 2.5), bst_key, HORIZONTAL_ALIGNMENT_LEFT, int(lbl_l_w), 8 + mob_f, Color(bst_col.r, bst_col.g, bst_col.b, 0.95))
				var bst_st: String = "DRIFT" if drf_act else ("BOOST" if bst_act else ("RDY" if bst_rdy else ("%d%%" % int(roundf(bst_e * 100.0)))))
				draw_string(font, Vector2(bst_x + bst_w - lbl_r_w - 3.0, bst_y + bst_h - 2.5), bst_st, HORIZONTAL_ALIGNMENT_RIGHT, int(lbl_r_w), 8 + mob_f, bst_col)
				for si in range(n_ab):
					var sp_d: Dictionary = hud._ability_specs[si]
					var cd_v: float = hud._cds[si] if si < hud._cds.size() else 0.0
					var max_cd: float = maxf(0.1, float(sp_d.get("max_cd", 8.0)))
					var ready: bool = cd_v <= 0.05
					var act: bool = bool(sp_d.get("active", false))
					var lbl_s: String = str(sp_d.get("label", "SKILL"))
					var ik_s: String = str(sp_d.get("icon_kind", ""))
					var acc: Color = sp_d.get("accent", Color(0.36, 0.88, 1.0))
					var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)
					var tile_cx: float = cx + (float(si) - float(n_ab - 1) * 0.5) * stride
					_draw_chamfer_tile(tile_cx, tile_y, tw, th, key_badges[si], lbl_s, fill_f, ready, act, acc, font, cd_v, ik_s)

class _PauseKeyRelay extends Node:
	var hud: FlightHUD = null

	func _ready() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS

	func _input(event: InputEvent) -> void:
		if hud != null and is_instance_valid(hud) and hud.is_pause_open():
			hud._handle_pause_overlay_input(event)
