extends Node

# Native Godot 4.8 OpenXR 6DOF VR lifecycle, GTX 1650 performance presets & XR controller bridge.
# Strictly 7-bit ASCII.

signal vr_state_changed(active: bool, preview_mode: bool)
signal vr_comfort_changed()
signal recenter_requested()

var vr_active: bool = false
var vr_cockpit_preview: bool = false
var vr_preset: String = "gtx1650_ssw"
var last_status: String = "Ready (OpenXR - Virtual Desktop / Steam Link / ALVR)"
var xr_interface: XRInterface = null

# VR Accessibility & Comfort Settings (persisted via SquadronState user://settings.cfg [vr])
var vr_comfort_vignette: String = "medium" # "off", "light", "medium", "strong"
var vr_roll_comfort: String = "smooth" # "smooth", "damped", "snap_30"
var vr_horizon_lock: String = "off" # "off", "soft", "strong"
var vr_reduce_shake: bool = true
var vr_reduce_flashes: bool = false
var vr_seat_height: float = 0.0 # meters (-0.20 .. +0.20)
var vr_seat_depth: float = 0.0 # meters (-0.15 .. +0.15)
var vr_hud_scale: float = 1.0 # 0.85, 1.0, 1.20, 1.35
var vr_hud_high_contrast: bool = false
var vr_swap_sticks: bool = false

# Polled live from XRController3D nodes inside VrCockpitRig
var ctrl_pitch: float = 0.0
var ctrl_yaw: float = 0.0
var ctrl_roll: float = 0.0
var ctrl_throttle_delta: float = 0.0
var ctrl_fire: bool = false
var ctrl_slot0_pressed: bool = false
var ctrl_slot1_pressed: bool = false
var ctrl_slot2_pressed: bool = false
var ctrl_boost_pressed: bool = false
var ctrl_torpedo_pressed: bool = false
var ctrl_repair_pressed: bool = false
var ctrl_link_pressed: bool = false
var ctrl_menu_pressed: bool = false

func _ready() -> void:
	var st_node: Node = get_node_or_null("/root/SquadronState")
	if st_node != null and st_node.has_method("get_saved_vr_settings"):
		apply_comfort_dict(st_node.call("get_saved_vr_settings") as Dictionary, false)
	var all_args: PackedStringArray = OS.get_cmdline_args()
	for ua in OS.get_cmdline_user_args():
		all_args.append(ua)
	for a in all_args:
		if a == "--vr":
			call_deferred("enable_openxr")
		elif a == "--vr-preview":
			call_deferred("set_cockpit_preview", true)

func is_vr_or_preview() -> bool:
	return vr_active or vr_cockpit_preview

func should_disable_volumetric_fog() -> bool:
	return is_vr_or_preview() and vr_preset != "ultra_pcvr"

func clear_ctrl_inputs() -> void:
	ctrl_pitch = 0.0
	ctrl_yaw = 0.0
	ctrl_roll = 0.0
	ctrl_throttle_delta = 0.0
	ctrl_fire = false
	ctrl_slot0_pressed = false
	ctrl_slot1_pressed = false
	ctrl_slot2_pressed = false
	ctrl_boost_pressed = false
	ctrl_torpedo_pressed = false
	ctrl_repair_pressed = false
	ctrl_link_pressed = false
	ctrl_menu_pressed = false

func get_preset_spec() -> Dictionary:
	match vr_preset:
		"gtx1650_90hz":
			return {
				"id": "gtx1650_90hz",
				"label": "GTX 1650 Fast (72-90Hz Native)",
				"render_scale": 0.74,
				"msaa": Viewport.MSAA_2X,
				"shadow_size": 1024,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS,
				"shadow_dist": 760.0,
				"foveation": 3,
				"glow_thresh": 1.26,
				"glow_int": 0.46,
				"heavy_ss": false,
			}
		"ultra_pcvr":
			return {
				"id": "ultra_pcvr",
				"label": "Ultra PCVR (RTX High-End)",
				"render_scale": 1.12,
				"msaa": Viewport.MSAA_4X,
				"shadow_size": 4096,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS,
				"shadow_dist": 1600.0,
				"foveation": 1,
				"glow_thresh": 1.15,
				"glow_int": 0.62,
				"heavy_ss": true,
			}
		_:
			return {
				"id": "gtx1650_ssw",
				"label": "GTX 1650 SSW (45->90Hz Crisp)",
				"render_scale": 1.0,
				"msaa": Viewport.MSAA_2X,
				"shadow_size": 2048,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS,
				"shadow_dist": 1150.0,
				"foveation": 2,
				"glow_thresh": 1.20,
				"glow_int": 0.56,
				"heavy_ss": false,
			}

func _has_prop(obj: Object, prop_name: String) -> bool:
	if obj == null:
		return false
	for p in obj.get_property_list():
		if str(p.get("name", "")) == prop_name:
			return true
	return false

func _apply_xr_driver_opts() -> void:
	if xr_interface == null:
		return
	var spec: Dictionary = get_preset_spec()
	if _has_prop(xr_interface, "render_target_size_multiplier"):
		xr_interface.set("render_target_size_multiplier", float(spec["render_scale"]))
	if _has_prop(xr_interface, "foveation_level"):
		xr_interface.set("foveation_level", int(spec["foveation"]))
	if _has_prop(xr_interface, "foveation_dynamic"):
		xr_interface.set("foveation_dynamic", true)
	if _has_prop(xr_interface, "display_refresh_rate"):
		xr_interface.set("display_refresh_rate", 90.0)

func set_preset(preset_id: String) -> void:
	if preset_id != "gtx1650_ssw" and preset_id != "gtx1650_90hz" and preset_id != "ultra_pcvr":
		return
	vr_preset = preset_id
	var spec: Dictionary = get_preset_spec()
	last_status = "VR Preset: " + str(spec["label"])
	if vr_active:
		_apply_xr_driver_opts()
	_persist_vr_settings()
	vr_state_changed.emit(vr_active, vr_cockpit_preview)

func _persist_vr_settings() -> void:
	var st_node: Node = get_node_or_null("/root/SquadronState")
	if st_node != null and st_node.has_method("save_settings"):
		st_node.call("save_settings")

func get_comfort_settings() -> Dictionary:
	return {
		"vr_preset": vr_preset,
		"vr_comfort_vignette": vr_comfort_vignette,
		"vr_roll_comfort": vr_roll_comfort,
		"vr_horizon_lock": vr_horizon_lock,
		"vr_reduce_shake": vr_reduce_shake,
		"vr_reduce_flashes": vr_reduce_flashes,
		"vr_seat_height": vr_seat_height,
		"vr_seat_depth": vr_seat_depth,
		"vr_hud_scale": vr_hud_scale,
		"vr_hud_high_contrast": vr_hud_high_contrast,
		"vr_swap_sticks": vr_swap_sticks,
	}

func apply_comfort_dict(d: Dictionary, emit_and_save: bool = true) -> void:
	if d.is_empty():
		return
	var pr := str(d.get("vr_preset", vr_preset)).strip_edges().to_lower()
	if pr in ["gtx1650_ssw", "gtx1650_90hz", "ultra_pcvr"]:
		vr_preset = pr
	var vig := str(d.get("vr_comfort_vignette", vr_comfort_vignette)).strip_edges().to_lower()
	if vig in ["off", "light", "medium", "strong"]:
		vr_comfort_vignette = vig
	var rc := str(d.get("vr_roll_comfort", vr_roll_comfort)).strip_edges().to_lower()
	if rc in ["smooth", "damped", "snap_30"]:
		vr_roll_comfort = rc
	var hl := str(d.get("vr_horizon_lock", vr_horizon_lock)).strip_edges().to_lower()
	if hl in ["off", "soft", "strong"]:
		vr_horizon_lock = hl
	vr_reduce_shake = bool(d.get("vr_reduce_shake", vr_reduce_shake))
	vr_reduce_flashes = bool(d.get("vr_reduce_flashes", vr_reduce_flashes))
	vr_seat_height = snappedf(clampf(float(d.get("vr_seat_height", vr_seat_height)), -0.20, 0.20), 0.01)
	vr_seat_depth = snappedf(clampf(float(d.get("vr_seat_depth", vr_seat_depth)), -0.15, 0.15), 0.01)
	var hs: float = float(d.get("vr_hud_scale", vr_hud_scale))
	vr_hud_scale = clampf(hs, 0.85, 1.35)
	vr_hud_high_contrast = bool(d.get("vr_hud_high_contrast", vr_hud_high_contrast))
	vr_swap_sticks = bool(d.get("vr_swap_sticks", vr_swap_sticks))
	if emit_and_save:
		_persist_vr_settings()
		vr_comfort_changed.emit()

func get_comfort_vignette_label() -> String:
	match vr_comfort_vignette:
		"off": return "OFF (FULL FOV)"
		"light": return "LIGHT TUNNEL"
		"strong": return "STRONG TUNNEL"
		_: return "MEDIUM TUNNEL"

func get_comfort_vignette_max_alpha() -> float:
	match vr_comfort_vignette:
		"off": return 0.0
		"light": return 0.42
		"strong": return 0.88
		_: return 0.66

func cycle_comfort_vignette() -> String:
	var order: Array[String] = ["off", "light", "medium", "strong"]
	var idx: int = order.find(vr_comfort_vignette)
	vr_comfort_vignette = order[(idx + 1) % order.size()]
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_comfort_vignette

func get_roll_comfort_label() -> String:
	match vr_roll_comfort:
		"damped": return "DAMPED + AUTO-LEVEL"
		"snap_30": return "SNAP ROLL (30 DEG)"
		_: return "SMOOTH (FULL 6DOF)"

func cycle_roll_comfort() -> String:
	var order: Array[String] = ["smooth", "damped", "snap_30"]
	var idx: int = order.find(vr_roll_comfort)
	vr_roll_comfort = order[(idx + 1) % order.size()]
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_roll_comfort

func get_horizon_lock_label() -> String:
	match vr_horizon_lock:
		"soft": return "SOFT (35%)"
		"strong": return "STRONG (70%)"
		_: return "OFF (SHIP-LOCKED)"

func get_horizon_lock_strength() -> float:
	match vr_horizon_lock:
		"soft": return 0.35
		"strong": return 0.70
		_: return 0.0

func cycle_horizon_lock() -> String:
	var order: Array[String] = ["off", "soft", "strong"]
	var idx: int = order.find(vr_horizon_lock)
	vr_horizon_lock = order[(idx + 1) % order.size()]
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_horizon_lock

func toggle_reduce_shake() -> bool:
	vr_reduce_shake = not vr_reduce_shake
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_reduce_shake

func toggle_reduce_flashes() -> bool:
	vr_reduce_flashes = not vr_reduce_flashes
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_reduce_flashes

func step_seat_height(delta_m: float) -> float:
	vr_seat_height = snappedf(clampf(vr_seat_height + delta_m, -0.20, 0.20), 0.01)
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_seat_height

func step_seat_depth(delta_m: float) -> float:
	vr_seat_depth = snappedf(clampf(vr_seat_depth + delta_m, -0.15, 0.15), 0.01)
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_seat_depth

func reset_seat_offset() -> void:
	vr_seat_height = 0.0
	vr_seat_depth = 0.0
	_persist_vr_settings()
	vr_comfort_changed.emit()

func get_hud_scale_label() -> String:
	return "%d%%" % int(roundf(vr_hud_scale * 100.0))

func cycle_hud_scale() -> float:
	var order: Array[float] = [0.85, 1.0, 1.20, 1.35]
	var best_i: int = 1
	var best_d: float = 99.0
	for i in range(order.size()):
		var d: float = absf(vr_hud_scale - order[i])
		if d < best_d:
			best_d = d
			best_i = i
	vr_hud_scale = order[(best_i + 1) % order.size()]
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_hud_scale

func toggle_hud_high_contrast() -> bool:
	vr_hud_high_contrast = not vr_hud_high_contrast
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_hud_high_contrast

func toggle_swap_sticks() -> bool:
	vr_swap_sticks = not vr_swap_sticks
	_persist_vr_settings()
	vr_comfort_changed.emit()
	return vr_swap_sticks

func reset_comfort_defaults() -> void:
	vr_comfort_vignette = "medium"
	vr_roll_comfort = "smooth"
	vr_horizon_lock = "off"
	vr_reduce_shake = true
	vr_reduce_flashes = false
	vr_seat_height = 0.0
	vr_seat_depth = 0.0
	vr_hud_scale = 1.0
	vr_hud_high_contrast = false
	vr_swap_sticks = false
	_persist_vr_settings()
	vr_comfort_changed.emit()

func check_openxr_available() -> bool:
	if OS.has_feature("android"):
		last_status = "Android Mobile Mode - PCVR OpenXR disabled"
		return false
	var iface: XRInterface = XRServer.find_interface("OpenXR")
	return iface != null

func enable_openxr() -> bool:
	if OS.has_feature("android"):
		last_status = "Android Mobile Mode - PCVR OpenXR disabled"
		return false
	xr_interface = XRServer.find_interface("OpenXR")
	if xr_interface == null:
		last_status = "Desktop Mode: Launch launch_vr.bat (--xr-mode on) for Meta Quest OpenXR or use VR Cockpit Preview"
		return false
	var ok: bool = xr_interface.is_initialized()
	if not ok:
		ok = xr_interface.initialize()
	if not ok:
		last_status = "OpenXR runtime not found - start Virtual Desktop / Steam Link / ALVR"
		return false
	var vp: Viewport = get_viewport()
	if vp != null:
		vp.use_xr = true
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.physics_ticks_per_second = 90
	_apply_xr_driver_opts()
	vr_active = true
	vr_cockpit_preview = false
	recenter()
	var spec: Dictionary = get_preset_spec()
	last_status = "OpenXR ACTIVE (6DOF 90Hz) - " + str(spec["label"])
	vr_state_changed.emit(true, false)
	return true

func set_cockpit_preview(on: bool) -> void:
	if on and vr_active:
		var vp: Viewport = get_viewport()
		if vp != null:
			vp.use_xr = false
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)
		Engine.physics_ticks_per_second = 60
		vr_active = false
	vr_cockpit_preview = on
	clear_ctrl_inputs()
	if on:
		var spec: Dictionary = get_preset_spec()
		last_status = "VR Cockpit Preview (Desktop) - " + str(spec["label"])
	else:
		last_status = "Ready (OpenXR - Virtual Desktop / Steam Link / ALVR)"
	vr_state_changed.emit(vr_active, vr_cockpit_preview)

func disable_vr() -> void:
	var vp: Viewport = get_viewport()
	if vp != null:
		vp.use_xr = false
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)
	Engine.physics_ticks_per_second = 60
	vr_active = false
	vr_cockpit_preview = false
	clear_ctrl_inputs()
	last_status = "VR exited - Desktop Forward+ active"
	vr_state_changed.emit(false, false)

func recenter() -> void:
	if vr_active:
		XRServer.center_on_hmd(XRServer.RESET_BUT_KEEP_TILT, true)
	recenter_requested.emit()

func apply_vr_graphics(world_env: WorldEnvironment, key_sun: DirectionalLight3D, vp: Viewport = null) -> void:
	if not is_vr_or_preview():
		return
	var spec: Dictionary = get_preset_spec()
	var target_vp: Viewport = vp if vp != null else get_viewport()
	if target_vp != null:
		target_vp.msaa_3d = int(spec["msaa"])
	RenderingServer.directional_shadow_atlas_set_size(int(spec["shadow_size"]), true)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		var heavy: bool = bool(spec["heavy_ss"])
		env.ssao_enabled = heavy
		env.ssil_enabled = heavy
		env.ssr_enabled = heavy
		if not heavy:
			env.volumetric_fog_enabled = false
		env.glow_hdr_threshold = float(spec["glow_thresh"])
		env.glow_intensity = float(spec["glow_int"])
	if key_sun != null:
		key_sun.directional_shadow_mode = int(spec["shadow_splits"])
		key_sun.directional_shadow_max_distance = float(spec["shadow_dist"])

func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("vr_recenter"):
		recenter()
	elif event.is_action_pressed("vr_toggle"):
		if vr_active or vr_cockpit_preview:
			disable_vr()
		elif not enable_openxr():
			set_cockpit_preview(true)
