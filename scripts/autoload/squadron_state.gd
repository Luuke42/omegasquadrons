extends Node

# Persistent state, flight settings, 2-player splitscreen config & multiplayer room context
# for Omega Squadrons (v0.25.13). Strictly 7-bit ASCII.

signal active_input_mode_changed(new_mode: String)
signal mobile_settings_changed()
signal pc_settings_changed()
signal music_muted_changed(muted: bool)

const SETTINGS_PATH: String = "user://settings.cfg"
const INPUT_DEVICE_IDS: Array[String] = ["kbm", "kb2", "pad0", "pad1", "pad2", "pad3"]
const PHANTOM_JOY_WORDS: Array[String] = [
	"fingerprint", "sec_touchkey", "haptic", "qpnp", "pmic", "headset",
	"volume", "keys", "virtual", "pwrkey", "uinput", "gpio", "sensor",
	"touchscreen", "accelerometer", "gyro", "vibrator", "imu", "lid",
	"hall", "proximity", "camera", "power", "button",
	"kpd", "keypad", "accdet", "earjack", "headphone", "jack", "pen",
	"stylus", "touch", "keyboard", "mouse", "trackpad", "cec", "hdmi",
	"avrcp", "remote", "sec_", "mtk", "exynos", "qcom", "adc", "codec",
	"s2mpu", "key",
]
const REAL_CONTROLLER_TOKENS: Array[String] = [
	"xbox", "dualsense", "dualshock", "playstation", "wireless controller",
	"gamepad", "pro controller", "8bitdo", "backbone", "kishi", "gamesir",
	"razer", "logitech", "steelseries", "moga", "nimbus", "stadia", "luna",
	"joy-con", "flydigi", "gulikit", "scuf", "hori", "ps4", "ps5", "switch",
	"nintendo",
]

var app_version: String = "0.26.2"
var music_muted: bool = false
var fullscreen_enabled: bool = true
var mobile_preview_enabled: bool = false
var mobile_control_mode: String = "auto" # "auto", "touch", "gamepad"
var mobile_gfx_quality: String = "performance" # "performance", "balanced", "high"
var _mobile_gfx_migrated_v2514: bool = false
var pc_gfx_quality: String = "ultra" # "ultra", "high", "balanced"
var mobile_ui_scale_mode: String = "auto" # "auto", "125", "150", "175", "100"
var mobile_auto_aim: bool = true
var active_input_mode: String = "kbm" # "touch", "gamepad", "kbm"
var _last_gamepad_activity_ms: int = 0
var _gamepad_used_this_session: bool = false
var _simulated_gamepad_override: int = -1 # -1 = auto real hardware, 0 = force disconnected, 1 = force connected
var _fade_layer: CanvasLayer = null
var _fade_rect: ColorRect = null
var _fade_tween: Tween = null
var _fade_active: bool = false
var _fade_hold_elapsed: float = 0.0
var _fade_fallback_limit: float = 2.0
var _fade_fallback_dur: float = 0.42
var pending_target_scene: String = ""
var pending_next_battle_hangar: bool = false
var arriving_from_hyperspace: bool = false
var hyperspace_prestaging: bool = false
var hyperspace_exit_sfx_played: bool = false
var hyperspace_wingmen_ids: Array[String] = []
var selected_era: String = "gcw"
var selected_faction: String = "alliance"
var selected_map_id: String = "death_star"
var selected_ship_id: String = "xwing"
var selected_mission_id: String = "rs_mos_eisley"
var explorer_mode: bool = false

# Persistent flight & camera settings (Y-axis inverted by default per user request!)
var invert_flight_y: bool = true
var mouse_sensitivity: float = 1.0
var auto_level_roll: bool = true
var default_cam_mode: int = 0 # 0 = CHASE, 1 = CLOSE, 2 = COCKPIT 3D
var dpad_mode: String = "look" # "look" = 4-way look-around (default), "power" = Squadrons power management

# Persistent 2-Player Local Splitscreen settings
var splitscreen_enabled: bool = false
var splitscreen_layout: String = "horizontal" # "horizontal" (top/bottom) or "vertical" (left/right)
var splitscreen_mode: String = "coop" # "coop" or "versus"
var p1_input_device: String = "kbm"
var p2_input_device: String = "pad0"
var p2_ship_id: String = "ywing"
var p2_cam_mode: int = 0

# Multiplayer 6v6 & Rotating Map Room state (strictly 2 Cloudflare servers: cw-main & gcw-main)
const DEFAULT_MP_SERVER_URL: String = "https://omega-squadrons-mp.omegasim.workers.dev"
var mp_server_url: String = DEFAULT_MP_SERVER_URL
var mp_callsign: String = "Pilot-42"
var mp_room_id: String = "cw-main"
var mp_rotating_mode: bool = false
var mp_playlist_era: String = "all"
var mp_round_seconds: float = 240.0
var mp_map_index: int = 0
var mp_online_match: bool = false

func _ready() -> void:
	# Keep fullscreen hotkey and scene fade active even during offline pause.
	process_mode = Node.PROCESS_MODE_ALWAYS
	# project.godot window/handheld/orientation=4 enforces sensorLandscape statically in AndroidManifest.xml
	# without triggering runtime Vulkan swapchain recreation during boot on Samsung/Mali devices.
	var all_args: PackedStringArray = OS.get_cmdline_args()
	for ua in OS.get_cmdline_user_args():
		all_args.append(ua)
	for a in all_args:
		if a == "--mobile-preview":
			mobile_preview_enabled = true
	load_settings()
	if not Input.joy_connection_changed.is_connected(_on_joy_connection_changed):
		Input.joy_connection_changed.connect(_on_joy_connection_changed)
	if get_tree() != null and get_tree().root != null and not get_tree().root.size_changed.is_connected(apply_mobile_ui_scale):
		get_tree().root.size_changed.connect(apply_mobile_ui_scale)
	_recompute_active_input_mode(false)
	call_deferred("apply_window_mode")
	call_deferred("apply_mobile_ui_scale")

func apply_window_mode() -> void:
	if OS.has_feature("android") or OS.has_feature("ios"):
		return
	if DisplayServer.get_name() == "headless":
		return
	if VRManager.is_vr_or_preview():
		return
	if mobile_preview_enabled:
		return
	var all_args: PackedStringArray = OS.get_cmdline_args()
	for ua in OS.get_cmdline_user_args():
		all_args.append(ua)
	for a in all_args:
		if a == "--script" or a == "--headless" or a == "--mobile-preview":
			return
	if fullscreen_enabled:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN)
		if DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN:
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)

func toggle_fullscreen() -> void:
	fullscreen_enabled = not fullscreen_enabled
	apply_window_mode()
	save_settings()

func _input(event: InputEvent) -> void:
	if event is InputEventJoypadButton and event.pressed:
		if event.button_index < 0 or event.button_index > 16:
			return
		if not _is_real_joy_device(event.device):
			return
		_gamepad_used_this_session = true
		_last_gamepad_activity_ms = Time.get_ticks_msec()
		if mobile_control_mode != "touch" and active_input_mode != "gamepad":
			active_input_mode = "gamepad"
			active_input_mode_changed.emit(active_input_mode)
	elif event is InputEventJoypadMotion and absf(event.axis_value) > 0.35:
		if event.axis < 0 or event.axis > 5:
			return
		if not _is_real_joy_device(event.device):
			return
		_gamepad_used_this_session = true
		_last_gamepad_activity_ms = Time.get_ticks_msec()
		if mobile_control_mode != "touch" and active_input_mode != "gamepad":
			active_input_mode = "gamepad"
			active_input_mode_changed.emit(active_input_mode)
	elif event is InputEventScreenTouch and event.pressed:
		if is_mobile_platform() and mobile_control_mode == "auto":
			if Time.get_ticks_msec() - _last_gamepad_activity_ms > 400 and active_input_mode != "touch":
				active_input_mode = "touch"
				active_input_mode_changed.emit(active_input_mode)
	elif event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_F11 or (event.alt_pressed and (event.physical_keycode == KEY_ENTER or event.physical_keycode == KEY_KP_ENTER)):
			toggle_fullscreen()
			if get_viewport() != null:
				get_viewport().set_input_as_handled()
			return
		if not is_mobile_platform() and active_input_mode == "gamepad":
			active_input_mode = "kbm"
			active_input_mode_changed.emit(active_input_mode)

func _on_joy_connection_changed(_dev: int, connected: bool) -> void:
	if connected and has_real_gamepad():
		var is_real_mob_os: bool = OS.has_feature("android") or OS.has_feature("ios")
		if is_real_mob_os and (not _gamepad_used_this_session) and _simulated_gamepad_override == -1:
			return
		_last_gamepad_activity_ms = Time.get_ticks_msec()
		if mobile_control_mode != "touch":
			var prev := active_input_mode
			active_input_mode = "gamepad"
			if prev != active_input_mode:
				active_input_mode_changed.emit(active_input_mode)
	else:
		_recompute_active_input_mode(true)

func is_mobile_platform() -> bool:
	return OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("mobile") or mobile_preview_enabled

func is_mobile_mode() -> bool:
	return is_mobile_platform() or RenderingServer.get_current_rendering_method() == "mobile"

func is_real_gamepad_name(raw_name: String, is_known: bool, is_mobile_os: bool) -> bool:
	var nm := raw_name.strip_edges().to_lower()
	for pw in PHANTOM_JOY_WORDS:
		if pw in nm:
			return false
	if is_mobile_os:
		for tok in REAL_CONTROLLER_TOKENS:
			if tok in nm:
				return true
		if is_known and not nm.is_empty():
			for stub in ["generic", "android", "samsung", "google", "input", "default", "device"]:
				if nm == stub:
					return false
			return true
		return false
	return is_known or not nm.is_empty()

func _is_real_joy_device(dev: int) -> bool:
	if _simulated_gamepad_override == 1:
		return true
	if _simulated_gamepad_override == 0:
		return false
	if dev < 0:
		return has_real_gamepad()
	var is_mob_os: bool = OS.has_feature("android") or OS.has_feature("ios")
	return is_real_gamepad_name(Input.get_joy_name(dev), Input.is_joy_known(dev), is_mob_os)

func has_real_gamepad() -> bool:
	if _simulated_gamepad_override == 1:
		return true
	if _simulated_gamepad_override == 0:
		return false
	var is_mob_os: bool = OS.has_feature("android") or OS.has_feature("ios")
	for jid in Input.get_connected_joypads():
		if is_real_gamepad_name(Input.get_joy_name(jid), Input.is_joy_known(jid), is_mob_os):
			return true
	return false

func should_use_touch_auto_aim() -> bool:
	return mobile_auto_aim and should_show_touch_controls()

func toggle_mobile_auto_aim() -> bool:
	mobile_auto_aim = not mobile_auto_aim
	save_settings()
	mobile_settings_changed.emit()
	return mobile_auto_aim

func get_mobile_auto_aim_label() -> String:
	return "ON" if mobile_auto_aim else "OFF"

func _ensure_fade_overlay() -> void:
	if _fade_layer != null and is_instance_valid(_fade_layer) and _fade_rect != null and is_instance_valid(_fade_rect):
		return
	_fade_layer = CanvasLayer.new()
	_fade_layer.name = "CrossSceneFadeLayer"
	_fade_layer.layer = 100
	add_child(_fade_layer)
	_fade_rect = ColorRect.new()
	_fade_rect.name = "CrossSceneFadeRect"
	_fade_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade_rect.color = Color(0.0, 0.0, 0.0, 0.0)
	_fade_rect.visible = false
	_fade_layer.add_child(_fade_rect)

func begin_scene_fade(col: Color, alpha: float = 1.0) -> void:
	_ensure_fade_overlay()
	if _fade_tween != null and is_instance_valid(_fade_tween):
		_fade_tween.kill()
	_fade_tween = null
	var a: float = clampf(alpha, 0.0, 1.0)
	_fade_rect.color = Color(col.r, col.g, col.b, a)
	_fade_rect.visible = a > 0.001
	_fade_active = _fade_rect.visible
	_fade_hold_elapsed = 0.0
	_fade_fallback_limit = 2.0

func schedule_scene_fade_fallback(wait_sec: float = 1.20, fade_dur: float = 0.42) -> void:
	_fade_hold_elapsed = 0.0
	_fade_fallback_limit = maxf(0.25, wait_sec)
	_fade_fallback_dur = maxf(0.10, fade_dur)

func _process(delta: float) -> void:
	if not _fade_active or _fade_rect == null or not is_instance_valid(_fade_rect):
		return
	if not _fade_rect.visible or _fade_rect.color.a <= 0.05:
		return
	if _fade_tween != null and is_instance_valid(_fade_tween) and _fade_tween.is_running():
		_fade_hold_elapsed = 0.0
		return
	var cs: Node = get_tree().current_scene if get_tree() != null else null
	if cs != null and str(cs.name).to_lower().contains("hyperspace"):
		_fade_hold_elapsed = 0.0
		return
	_fade_hold_elapsed += minf(delta, 0.10)
	if _fade_hold_elapsed >= _fade_fallback_limit:
		_fade_hold_elapsed = 0.0
		fade_out_scene_overlay(_fade_fallback_dur)

func is_scene_fade_active() -> bool:
	return _fade_active and _fade_rect != null and is_instance_valid(_fade_rect) and _fade_rect.visible and _fade_rect.color.a > 0.001

func fade_out_scene_overlay(dur: float = 0.55) -> void:
	if _fade_rect == null or not is_instance_valid(_fade_rect):
		_fade_active = false
		return
	if _fade_tween != null and is_instance_valid(_fade_tween):
		_fade_tween.kill()
	_fade_tween = null
	if dur <= 0.001 or not _fade_rect.visible or _fade_rect.color.a <= 0.001:
		_fade_rect.color.a = 0.0
		_fade_rect.visible = false
		_fade_active = false
		_fade_hold_elapsed = 0.0
		return
	var end_col := Color(_fade_rect.color.r, _fade_rect.color.g, _fade_rect.color.b, 0.0)
	_fade_tween = create_tween()
	_fade_tween.set_trans(Tween.TRANS_CUBIC)
	_fade_tween.set_ease(Tween.EASE_OUT)
	_fade_tween.tween_property(_fade_rect, "color", end_col, dur)
	_fade_tween.finished.connect(func():
		if _fade_rect != null and is_instance_valid(_fade_rect):
			_fade_rect.visible = false
		_fade_active = false
	)

func _recompute_active_input_mode(emit_sig: bool = true) -> void:
	var prev := active_input_mode
	if mobile_control_mode == "touch":
		active_input_mode = "touch"
	elif mobile_control_mode == "gamepad":
		active_input_mode = "gamepad"
	elif is_mobile_platform():
		if _simulated_gamepad_override == 1 or (_gamepad_used_this_session and has_real_gamepad()):
			active_input_mode = "gamepad"
		else:
			active_input_mode = "touch"
	elif has_real_gamepad():
		active_input_mode = "gamepad"
	else:
		active_input_mode = "kbm"
	if emit_sig and prev != active_input_mode:
		active_input_mode_changed.emit(active_input_mode)

func should_show_touch_controls() -> bool:
	if VRManager.is_vr_or_preview() or (splitscreen_enabled and not is_mobile_platform()):
		return false
	if mobile_control_mode == "touch":
		return true
	if not is_mobile_platform():
		return false
	if mobile_control_mode == "gamepad":
		return false
	return active_input_mode == "touch"

func get_active_hud_input_hint() -> String:
	if should_show_touch_controls():
		return "touch"
	if is_mobile_platform() or active_input_mode == "gamepad":
		return "pad0"
	return "auto"

func get_mobile_control_label() -> String:
	if mobile_control_mode == "touch":
		return "TOUCH ONLY"
	if mobile_control_mode == "gamepad":
		return "GAMEPAD ONLY"
	return "AUTO (GAMEPAD)" if active_input_mode == "gamepad" else "AUTO (TOUCH)"

func get_mobile_gfx_label() -> String:
	if mobile_gfx_quality == "performance":
		return "FAST (ROGUE 3D)"
	if mobile_gfx_quality == "high":
		return "HIGH"
	return "BALANCED"

func get_pc_gfx_label() -> String:
	if pc_gfx_quality == "balanced":
		return "BALANCED"
	if pc_gfx_quality == "high":
		return "HIGH"
	return "ULTRA"

func set_pc_gfx_quality(q: String) -> void:
	var nq: String = q.strip_edges().to_lower()
	if nq != "ultra" and nq != "high" and nq != "balanced":
		nq = "ultra"
	if pc_gfx_quality == nq:
		return
	pc_gfx_quality = nq
	save_settings()
	pc_settings_changed.emit()

func cycle_pc_gfx_quality() -> String:
	if pc_gfx_quality == "ultra":
		pc_gfx_quality = "high"
	elif pc_gfx_quality == "high":
		pc_gfx_quality = "balanced"
	else:
		pc_gfx_quality = "ultra"
	save_settings()
	pc_settings_changed.emit()
	return pc_gfx_quality

func get_effective_mobile_ui_scale() -> float:
	if not is_mobile_platform() or VRManager.is_vr_or_preview():
		return 1.0
	var raw_scale: float = 1.52
	if mobile_ui_scale_mode == "100":
		raw_scale = 1.0
	elif mobile_ui_scale_mode == "125":
		raw_scale = 1.25
	elif mobile_ui_scale_mode == "150":
		raw_scale = 1.50
	elif mobile_ui_scale_mode == "175":
		raw_scale = 1.65
	else:
		if mobile_preview_enabled and not OS.has_feature("android") and not OS.has_feature("ios"):
			raw_scale = 1.52
		else:
			var sz: Vector2i = DisplayServer.screen_get_size()
			var dpi: int = DisplayServer.screen_get_dpi()
			if dpi <= 0:
				dpi = 400
			if sz.x > 0 and sz.y > 0:
				var diag_in: float = sqrt(float(sz.x) * float(sz.x) + float(sz.y) * float(sz.y)) / float(dpi)
				if diag_in <= 7.2:
					raw_scale = 1.52
				elif diag_in <= 9.5:
					raw_scale = 1.30
				else:
					raw_scale = 1.15
			else:
				raw_scale = 1.52
	var ws: Vector2i = DisplayServer.window_get_size()
	if ws.x < 100 or ws.y < 100:
		ws = Vector2i(1600, 900)
	var aspect: float = maxf(1.33, float(ws.x) / maxf(1.0, float(ws.y)))
	var max_h_scale: float = 900.0 / 540.0
	var max_w_scale: float = (900.0 * aspect) / 960.0
	return clampf(raw_scale, 1.0, minf(1.65, minf(max_h_scale, max_w_scale)))

func apply_mobile_ui_scale() -> void:
	if get_tree() == null or get_tree().root == null:
		return
	get_tree().root.content_scale_factor = get_effective_mobile_ui_scale()

func get_mobile_ui_scale_label() -> String:
	var pct: int = int(round(get_effective_mobile_ui_scale() * 100.0))
	if mobile_ui_scale_mode == "auto":
		return "AUTO (%d%%)" % pct
	return "%d%%" % pct

func cycle_mobile_ui_scale_mode() -> String:
	if mobile_ui_scale_mode == "auto":
		mobile_ui_scale_mode = "125"
	elif mobile_ui_scale_mode == "125":
		mobile_ui_scale_mode = "150"
	elif mobile_ui_scale_mode == "150":
		mobile_ui_scale_mode = "175"
	elif mobile_ui_scale_mode == "175":
		mobile_ui_scale_mode = "100"
	else:
		mobile_ui_scale_mode = "auto"
	apply_mobile_ui_scale()
	save_settings()
	mobile_settings_changed.emit()
	return mobile_ui_scale_mode

func cycle_mobile_control_mode() -> String:
	if mobile_control_mode == "auto":
		mobile_control_mode = "touch"
	elif mobile_control_mode == "touch":
		mobile_control_mode = "gamepad"
	else:
		mobile_control_mode = "auto"
	_recompute_active_input_mode(true)
	save_settings()
	mobile_settings_changed.emit()
	return mobile_control_mode

func cycle_mobile_gfx_quality() -> String:
	if mobile_gfx_quality == "performance":
		mobile_gfx_quality = "balanced"
	elif mobile_gfx_quality == "balanced":
		mobile_gfx_quality = "high"
	else:
		mobile_gfx_quality = "performance"
	save_settings()
	mobile_settings_changed.emit()
	return mobile_gfx_quality

func set_simulated_gamepad(connected: bool) -> void:
	_simulated_gamepad_override = 1 if connected else 0
	_on_joy_connection_changed(0, connected)

func clear_simulated_gamepad() -> void:
	_simulated_gamepad_override = -1
	_recompute_active_input_mode(true)

func get_display_version() -> String:
	return "v%s" % app_version

func get_input_device_options() -> Array[Dictionary]:
	var connected := Input.get_connected_joypads()
	var opts: Array[Dictionary] = [
		{"id": "kbm", "short_label": "KB + MOUSE", "full_label": "Keyboard + Mouse (WASD)", "connected": true},
		{"id": "kb2", "short_label": "KB 2 (IJKL)", "full_label": "Keyboard 2 (IJKL / Num)", "connected": true},
	]
	for jid in range(4):
		var is_conn: bool = (jid in connected)
		var raw_name: String = Input.get_joy_name(jid).strip_edges() if is_conn else ""
		var clean_name := raw_name.left(18) if not raw_name.is_empty() else ""
		var short_l := "PAD %d" % (jid + 1)
		if is_conn and not clean_name.is_empty():
			var lower_n := clean_name.to_lower()
			if "xbox" in lower_n:
				short_l = "PAD %d (XB)" % (jid + 1)
			elif "dual" in lower_n or "ps" in lower_n or "playstation" in lower_n:
				short_l = "PAD %d (PS)" % (jid + 1)
			elif "pro" in lower_n or "switch" in lower_n or "joy" in lower_n:
				short_l = "PAD %d (SW)" % (jid + 1)
			else:
				short_l = "PAD %d*" % (jid + 1)
		var full_l := ("Controller %d: %s" % [jid + 1, raw_name]) if is_conn else ("Controller %d (free)" % (jid + 1))
		opts.append({"id": "pad%d" % jid, "short_label": short_l, "full_label": full_l, "connected": is_conn})
	return opts

func get_input_device_label(dev_id: String, compact: bool = true) -> String:
	for opt in get_input_device_options():
		if str(opt["id"]) == dev_id:
			return str(opt["short_label"]) if compact else str(opt["full_label"])
	return "AUTO"

func set_player_input_device(player_idx: int, dev_id: String) -> void:
	if not (dev_id in INPUT_DEVICE_IDS):
		return
	if player_idx == 0:
		if p2_input_device == dev_id:
			p2_input_device = p1_input_device
		p1_input_device = dev_id
	else:
		if p1_input_device == dev_id:
			p1_input_device = p2_input_device
		p2_input_device = dev_id
	save_settings()

func swap_player_controllers() -> void:
	var tmp := p1_input_device
	p1_input_device = p2_input_device
	p2_input_device = tmp
	save_settings()

func get_cam_mode_label(mode: int) -> String:
	if mode == 2:
		return "COCKPIT"
	if mode == 1:
		return "NEAR"
	return "FAR"

func cycle_default_cam_mode(player_idx: int = 0) -> int:
	var cur := p2_cam_mode if player_idx == 1 else default_cam_mode
	var nxt := (cur + 1) % 3
	if player_idx == 1:
		p2_cam_mode = nxt
	else:
		default_cam_mode = nxt
	save_settings()
	return nxt

func cycle_player_input_device(player_idx: int) -> void:
	var cur := p1_input_device if player_idx == 0 else p2_input_device
	var pos := INPUT_DEVICE_IDS.find(cur)
	if pos == -1:
		pos = 0
	var next_id := INPUT_DEVICE_IDS[(pos + 1) % INPUT_DEVICE_IDS.size()]
	set_player_input_device(player_idx, next_id)

func load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SETTINGS_PATH) != OK:
		return
	invert_flight_y = bool(cfg.get_value("flight", "invert_flight_y", true))
	mouse_sensitivity = clampf(float(cfg.get_value("flight", "mouse_sensitivity", 1.0)), 0.3, 2.5)
	auto_level_roll = bool(cfg.get_value("flight", "auto_level_roll", true))
	default_cam_mode = clampi(int(cfg.get_value("flight", "default_cam_mode", 0)), 0, 2)
	var dpm := str(cfg.get_value("flight", "dpad_mode", "look"))
	dpad_mode = dpm if (dpm == "look" or dpm == "power") else "look"
	splitscreen_enabled = bool(cfg.get_value("splitscreen", "enabled", false))
	if OS.has_feature("android") or OS.has_feature("ios"):
		splitscreen_enabled = false
	var sl := str(cfg.get_value("splitscreen", "layout", "horizontal"))
	splitscreen_layout = sl if (sl == "horizontal" or sl == "vertical") else "horizontal"
	var sm := str(cfg.get_value("splitscreen", "mode", "coop"))
	splitscreen_mode = sm if (sm == "coop" or sm == "versus") else "coop"
	var d1 := str(cfg.get_value("splitscreen", "p1_device", "kbm"))
	var d2 := str(cfg.get_value("splitscreen", "p2_device", "pad0"))
	p1_input_device = d1 if (d1 in INPUT_DEVICE_IDS) else "kbm"
	p2_input_device = d2 if (d2 in INPUT_DEVICE_IDS) else "pad0"
	if p1_input_device == p2_input_device:
		p2_input_device = "pad0" if p1_input_device != "pad0" else "kbm"
	var saved_p2s := str(cfg.get_value("splitscreen", "p2_ship_id", "ywing")).strip_edges()
	if not saved_p2s.is_empty():
		p2_ship_id = saved_p2s
	p2_cam_mode = clampi(int(cfg.get_value("splitscreen", "p2_cam_mode", 0)), 0, 2)
	mp_callsign = str(cfg.get_value("mp", "callsign", "Pilot-42")).strip_edges().left(18)
	if mp_callsign.is_empty():
		mp_callsign = "Pilot-42"
	var saved_url: String = str(cfg.get_value("mp", "server_url", DEFAULT_MP_SERVER_URL)).strip_edges()
	if saved_url.is_empty() or saved_url == "https://open-squadrons-mp.workers.dev" or saved_url == "https://open-squadrons-mp.workers.dev/":
		mp_server_url = DEFAULT_MP_SERVER_URL
	else:
		mp_server_url = saved_url
	mp_playlist_era = str(cfg.get_value("mp", "playlist_era", "all"))
	mp_round_seconds = clampf(float(cfg.get_value("mp", "round_seconds", 240.0)), 120.0, 600.0)
	var mcm := str(cfg.get_value("mobile", "control_mode", "auto"))
	mobile_control_mode = mcm if (mcm == "auto" or mcm == "touch" or mcm == "gamepad") else "auto"
	var mgfx := str(cfg.get_value("mobile", "gfx_quality", "performance"))
	_mobile_gfx_migrated_v2514 = bool(cfg.get_value("mobile", "gfx_migrated_v2514", false))
	mobile_gfx_quality = mgfx if (mgfx == "performance" or mgfx == "balanced" or mgfx == "high") else "performance"
	# One-time upgrade for existing Android installs (Galaxy A14 & midrange Mali/Adreno) to Rogue-3D fast default
	if not _mobile_gfx_migrated_v2514 and (OS.has_feature("android") or OS.has_feature("ios")):
		if mobile_gfx_quality == "balanced":
			mobile_gfx_quality = "performance"
		_mobile_gfx_migrated_v2514 = true
		cfg.set_value("mobile", "gfx_quality", mobile_gfx_quality)
		cfg.set_value("mobile", "gfx_migrated_v2514", true)
		cfg.save(SETTINGS_PATH)
	var mus := str(cfg.get_value("mobile", "ui_scale_mode", "auto"))
	mobile_ui_scale_mode = mus if (mus == "auto" or mus == "125" or mus == "150" or mus == "175" or mus == "100") else "auto"
	mobile_auto_aim = bool(cfg.get_value("mobile", "auto_aim", true))
	var pgfx := str(cfg.get_value("graphics", "pc_gfx_quality", "ultra")).strip_edges().to_lower()
	pc_gfx_quality = pgfx if (pgfx == "ultra" or pgfx == "high" or pgfx == "balanced") else "ultra"
	music_muted = bool(cfg.get_value("audio", "music_muted", false))
	fullscreen_enabled = bool(cfg.get_value("display", "fullscreen_enabled", true))

func save_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.set_value("display", "fullscreen_enabled", fullscreen_enabled)
	cfg.set_value("flight", "invert_flight_y", invert_flight_y)
	cfg.set_value("flight", "mouse_sensitivity", mouse_sensitivity)
	cfg.set_value("flight", "auto_level_roll", auto_level_roll)
	cfg.set_value("flight", "default_cam_mode", default_cam_mode)
	cfg.set_value("flight", "dpad_mode", dpad_mode)
	cfg.set_value("splitscreen", "enabled", splitscreen_enabled)
	cfg.set_value("splitscreen", "layout", splitscreen_layout)
	cfg.set_value("splitscreen", "mode", splitscreen_mode)
	cfg.set_value("splitscreen", "p1_device", p1_input_device)
	cfg.set_value("splitscreen", "p2_device", p2_input_device)
	cfg.set_value("splitscreen", "p2_ship_id", p2_ship_id)
	cfg.set_value("splitscreen", "p2_cam_mode", p2_cam_mode)
	cfg.set_value("mp", "callsign", mp_callsign)
	cfg.set_value("mp", "server_url", mp_server_url)
	cfg.set_value("mp", "playlist_era", mp_playlist_era)
	cfg.set_value("mp", "round_seconds", mp_round_seconds)
	cfg.set_value("mobile", "control_mode", mobile_control_mode)
	cfg.set_value("mobile", "gfx_quality", mobile_gfx_quality)
	cfg.set_value("mobile", "gfx_migrated_v2514", true)
	cfg.set_value("mobile", "ui_scale_mode", mobile_ui_scale_mode)
	cfg.set_value("mobile", "auto_aim", mobile_auto_aim)
	cfg.set_value("graphics", "pc_gfx_quality", pc_gfx_quality)
	cfg.set_value("audio", "music_muted", music_muted)
	cfg.save(SETTINGS_PATH)

func set_music_muted(muted: bool, save: bool = true) -> void:
	if music_muted == muted:
		var fa0 := get_node_or_null("/root/FlightAudio")
		if fa0 != null and fa0.has_method("set_music_muted"):
			fa0.call("set_music_muted", music_muted)
		return
	music_muted = muted
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("set_music_muted"):
		fa.call("set_music_muted", music_muted)
	music_muted_changed.emit(music_muted)
	if save:
		save_settings()

func toggle_dpad_mode() -> String:
	dpad_mode = "power" if dpad_mode == "look" else "look"
	save_settings()
	return dpad_mode

func get_dpad_mode_label() -> String:
	return "POWER MGMT" if dpad_mode == "power" else "LOOK AROUND"

func toggle_music_muted() -> bool:
	set_music_muted(not music_muted, true)
	return music_muted

func go_to(scene_path: String) -> void:
	hyperspace_prestaging = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().paused = false
	get_tree().change_scene_to_file(scene_path)

func launch_via_hyperspace(target_scene: String) -> void:
	begin_scene_fade(Color(0.0, 0.0, 0.0), 1.0)
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("fade_out_music"):
		fa.call("fade_out_music", 0.55)
	pending_target_scene = target_scene
	arriving_from_hyperspace = true
	hyperspace_prestaging = false
	hyperspace_exit_sfx_played = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().paused = false
	get_tree().change_scene_to_file("res://scenes/hyperspace_jump.tscn")
