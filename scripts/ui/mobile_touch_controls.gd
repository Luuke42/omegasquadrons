class_name MobileTouchControls
extends CanvasLayer

const _HudIcons := preload("res://scripts/ui/sw_hud_icons.gd")

# Order42-Style Dual-Stick Virtual Touch Controls with OmegaSim kennlinie curve
# and automatic hide when a real Bluetooth/USB gamepad is connected.
# Strictly 7-bit ASCII. Zero trick-name or combo-line overlays anywhere!

const STICK_RADIAL_DZ: float = 0.10
const STICK_AXIS_DZ: float = 0.08
const STICK_EXPO: float = 1.78

var _player: PlayerStarfighter = null
var _hud: FlightHUD = null
var _canvas: _TouchOverlayCanvas = null
var _suppressed: bool = false
var _last_visible_state: bool = false

# Active multi-touch finger tracking
var _left_finger: int = -1
var _left_raw: Vector2 = Vector2.ZERO
var _left_shaped: Vector2 = Vector2.ZERO
var _right_finger: int = -1
var _right_raw: Vector2 = Vector2.ZERO
var _right_shaped: Vector2 = Vector2.ZERO
var _fire_finger: int = -1
var _zoom_finger: int = -1
var _orbit_finger: int = -1
var _orbit_last: Vector2 = Vector2.ZERO
var _pressed_btns: Dictionary = {} # finger_id -> button_id

# Live flight output state
var _out_yaw: float = 0.0
var _out_pitch: float = 0.0
var _out_roll: float = 0.0
var _out_throttle: float = 0.62
var _out_walk_fwd: float = 0.0
var _throttle_touched: bool = false
var _out_fire: bool = false
var _out_zoom: bool = false
var _sim_active: bool = false
var _pulse_t: float = 0.0

static func kennlinie(v: float, expo: float) -> float:
	if expo <= 0.0 or is_equal_approx(expo, 1.0) or is_zero_approx(v):
		return v
	return signf(v) * pow(absf(v), expo)

static func shape_touch_stick(
	raw_x: float,
	raw_y: float,
	radial_dz: float = STICK_RADIAL_DZ,
	expo: float = STICK_EXPO,
	axis_dz: float = STICK_AXIS_DZ
) -> Vector2:
	var mag: float = sqrt(raw_x * raw_x + raw_y * raw_y)
	if mag <= radial_dz:
		return Vector2.ZERO
	var norm_mag: float = minf(1.0, (mag - radial_dz) / maxf(0.001, 1.0 - radial_dz))
	var curved_mag: float = pow(norm_mag, expo)
	var sx: float = (raw_x / mag) * curved_mag
	var sy: float = (raw_y / mag) * curved_mag
	if axis_dz > 0.0:
		var ax: float = absf(raw_x)
		var ay: float = absf(raw_y)
		if ax <= axis_dz:
			sx = 0.0
		else:
			var ux: float = minf(1.0, (ax - axis_dz) / maxf(0.001, 1.0 - axis_dz))
			sx = kennlinie(signf(raw_x) * ux, expo)
		if ay <= axis_dz:
			sy = 0.0
		else:
			var uy: float = minf(1.0, (ay - axis_dz) / maxf(0.001, 1.0 - axis_dz))
			sy = kennlinie(signf(raw_y) * uy, expo)
		var out_mag: float = sqrt(sx * sx + sy * sy)
		if out_mag > 1.0:
			sx /= out_mag
			sy /= out_mag
	return Vector2(sx, sy)

func _ready() -> void:
	layer = 19
	_canvas = _TouchOverlayCanvas.new()
	_canvas.ctrl = self
	_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_canvas)
	if get_viewport() != null and not get_viewport().size_changed.is_connected(_on_viewport_resized):
		get_viewport().size_changed.connect(_on_viewport_resized)
	sync_visibility(false)

func _on_viewport_resized() -> void:
	if _canvas != null and is_instance_valid(_canvas):
		_canvas.queue_redraw()

func setup(player: PlayerStarfighter, hud: FlightHUD) -> void:
	_player = player
	_hud = hud
	if _player != null:
		_out_throttle = clampf(_player.throttle, 0.20, 1.0)
	sync_visibility(false)

func set_suppressed(sup: bool) -> void:
	_suppressed = sup
	if sup:
		_release_all_touches()
	sync_visibility(false)

func sync_visibility(notify_hud: bool = false) -> void:
	var want_show: bool = (not _suppressed) and SquadronState.should_show_touch_controls()
	var changed: bool = (want_show != _last_visible_state)
	_last_visible_state = want_show
	visible = want_show
	if _canvas != null:
		_canvas.visible = want_show
		if want_show:
			_canvas.queue_redraw()
	if not want_show:
		_release_all_touches()
	if _hud != null and is_instance_valid(_hud):
		_hud.set_input_hint_mode(SquadronState.get_active_hud_input_hint())
		if notify_hud and changed and not _suppressed:
			if want_show:
				_hud.show_notice("TOUCH CONTROLS ACTIVE", SwUiTheme.AMBER_SOFT, 2.2)
			else:
				_hud.show_notice("GAMEPAD DETECTED - TOUCH HUD HIDDEN", SwUiTheme.HUD_GREEN, 2.4)

func simulate_touch_state(yaw_v: float, pitch_v: float, roll_v: float, thr_v: float, fire_v: bool) -> void:
	_sim_active = true
	_out_yaw = clampf(yaw_v, -1.0, 1.0)
	_out_pitch = clampf(pitch_v, -1.0, 1.0)
	_out_roll = clampf(roll_v, -1.0, 1.0)
	_out_throttle = clampf(thr_v, 0.20, 1.0)
	_throttle_touched = true
	_out_fire = fire_v
	_right_raw = Vector2(-_out_yaw, _out_pitch).limit_length(1.0)
	_right_shaped = _right_raw
	_right_finger = 99 if _right_raw.length() > 0.01 else -1
	var thr_norm: float = clampf((_out_throttle - 0.60) / 0.40, -1.0, 1.0)
	_left_raw = Vector2(-_out_roll, -thr_norm).limit_length(1.0)
	_left_shaped = _left_raw
	_left_finger = 97 if _left_raw.length() > 0.01 else -1
	_fire_finger = 98 if fire_v else -1
	_push_to_player()
	if _canvas != null:
		_canvas.queue_redraw()

func clear_simulation() -> void:
	_sim_active = false
	_release_all_touches()

func _release_all_touches() -> void:
	_left_finger = -1
	_left_raw = Vector2.ZERO
	_left_shaped = Vector2.ZERO
	_right_finger = -1
	_right_raw = Vector2.ZERO
	_right_shaped = Vector2.ZERO
	_fire_finger = -1
	_zoom_finger = -1
	_orbit_finger = -1
	_pressed_btns.clear()
	_out_yaw = 0.0
	_out_pitch = 0.0
	_out_roll = 0.0
	_out_walk_fwd = 0.0
	_out_fire = false
	_out_zoom = false
	_throttle_touched = false
	if _player != null and is_instance_valid(_player):
		_player.clear_touch_inputs()

func _resolve_ability_mapping() -> Dictionary:
	# Universal Boost + Drift occupies the dedicated cyan BOOST button on all 82 ships;
	# remaining ship abilities map cleanly onto HVY/TORPEDO (left secondary) and AUX/REPAIR (right secondary).
	var slots: Array[String] = ["repair", "torpedo"]
	if _player != null and is_instance_valid(_player):
		slots = _player.ability_slots
	var n_s: int = maxi(1, slots.size())
	var repair_slot: int = slots.find("repair")
	var torp_slot: int = slots.find("torpedo")
	if torp_slot == -1:
		torp_slot = slots.find("missile_ripple")
	if torp_slot == -1:
		torp_slot = slots.find("cluster_missiles")
	if torp_slot == -1:
		torp_slot = slots.find("beam")
	if torp_slot == -1:
		torp_slot = slots.find("seismic")
	if torp_slot == -1:
		torp_slot = slots.find("tow_cable")
	var used: Array[int] = []
	if repair_slot != -1:
		used.append(repair_slot)
	if torp_slot != -1 and not (torp_slot in used):
		used.append(torp_slot)
	for i in range(n_s):
		if not (i in used):
			if torp_slot == -1:
				torp_slot = i
			elif repair_slot == -1:
				repair_slot = i
			used.append(i)
	return {
		"boost": -1,
		"repair": clampi(repair_slot if repair_slot != -1 else 0, 0, n_s - 1),
		"torpedo": clampi(torp_slot if torp_slot != -1 else maxi(0, n_s - 1), 0, n_s - 1),
	}

func _compute_layout() -> Dictionary:
	var vp: Viewport = get_viewport()
	var sz: Vector2 = vp.get_visible_rect().size if vp != null else Vector2(1280.0, 600.0)
	var w: float = maxf(640.0, sz.x)
	var h: float = maxf(360.0, sz.y)

	# Order42 stick proportions: generous full-radius thumb travel, safely clear of center reticle
	var stick_diam: float = clampf(minf(w * 0.23, h * 0.40), 112.0, 174.0)
	var s_rad: float = stick_diam * 0.5
	var margin_x: float = clampf(w * 0.020, 14.0, 26.0)
	var margin_b: float = clampf(h * 0.026, 12.0, 22.0)

	var left_c := Vector2(margin_x + s_rad, h - margin_b - s_rad)
	var right_c := Vector2(w - margin_x - s_rad, h - margin_b - s_rad)

	var col_w: float = clampf(stick_diam + 30.0, 168.0, 226.0)
	var gap: float = 6.0
	var main_h: float = clampf(h * 0.100, 38.0, 50.0)
	var util_h: float = clampf(h * 0.072, 28.0, 34.0)
	var row_gap: float = 6.0

	var left_x0: float = margin_x
	var right_x0: float = w - margin_x - col_w
	var main_y: float = left_c.y - s_rad - 10.0 - main_h
	var util_y: float = main_y - row_gap - util_h

	# Above Left Stick: Large crimson FIRE + amber TORPEDO/HVY
	var fire_w: float = floorf((col_w - gap) * 0.58)
	var torp_w: float = col_w - gap - fire_w
	var fire_rect := Rect2(left_x0, main_y, fire_w, main_h)
	var torp_rect := Rect2(left_x0 + fire_w + gap, main_y, torp_w, main_h)

	# Above Right Stick: Cyan BOOST + emerald REPAIR/AUX
	var boost_w: float = floorf((col_w - gap) * 0.54)
	var repair_w: float = col_w - gap - boost_w
	var boost_rect := Rect2(right_x0, main_y, boost_w, main_h)
	var repair_rect := Rect2(right_x0 + boost_w + gap, main_y, repair_w, main_h)

	# Compact utility pills directly above both main rows (icon-only vector HUD)
	var l_pill_w: float = (col_w - gap * 2.0) / 3.0
	var left_utils: Array[Dictionary] = [
		{"id": "orbit", "rect": Rect2(left_x0, util_y, l_pill_w, util_h)},
		{"id": "lights", "rect": Rect2(left_x0 + l_pill_w + gap, util_y, l_pill_w, util_h)},
		{"id": "zoom", "rect": Rect2(left_x0 + (l_pill_w + gap) * 2.0, util_y, l_pill_w, util_h)},
	]

	var has_wings: bool = (_player != null and is_instance_valid(_player) and _player.has_foldable_wings())
	var right_utils: Array[Dictionary] = []
	if has_wings:
		var r_pill_w: float = (col_w - gap * 2.0) / 3.0
		right_utils = [
			{"id": "cam", "rect": Rect2(right_x0, util_y, r_pill_w, util_h)},
			{"id": "link", "rect": Rect2(right_x0 + r_pill_w + gap, util_y, r_pill_w, util_h)},
			{"id": "wings", "rect": Rect2(right_x0 + (r_pill_w + gap) * 2.0, util_y, r_pill_w, util_h)},
		]
	else:
		var r_pill_w2: float = (col_w - gap) * 0.5
		right_utils = [
			{"id": "cam", "rect": Rect2(right_x0, util_y, r_pill_w2, util_h)},
			{"id": "link", "rect": Rect2(right_x0 + r_pill_w2 + gap, util_y, r_pill_w2, util_h)},
		]

	# Standalone compact icon pause button (when FlightHUD is absent)
	var pause_rect := Rect2(w - 60.0, 10.0, 46.0, 40.0)

	return {
		"w": w,
		"h": h,
		"stick_rad": s_rad,
		"left_c": left_c,
		"right_c": right_c,
		"fire_rect": fire_rect,
		"torp_rect": torp_rect,
		"boost_rect": boost_rect,
		"repair_rect": repair_rect,
		"left_utils": left_utils,
		"right_utils": right_utils,
		"pause_rect": pause_rect,
		"show_local_pause": _hud == null or not is_instance_valid(_hud),
	}

func _in_excluded_hud_zone(pos: Vector2, g: Dictionary) -> bool:
	var w: float = float(g["w"])
	# Protect entire FlightHUD top bar (including || PAUSE, CAM, MAP, HANGAR & ticket bar)
	if pos.y < 64.0:
		return true
	if pos.x > w - 430.0 and pos.y < 68.0:
		return true
	return false

func _update_left_stick(pos: Vector2, center: Vector2, s_rad: float) -> void:
	var raw: Vector2 = (pos - center) / maxf(1.0, s_rad)
	if raw.length() > 1.0:
		raw = raw.normalized()
	_left_raw = raw
	_left_shaped = shape_touch_stick(raw.x, raw.y, STICK_RADIAL_DZ, STICK_EXPO, STICK_AXIS_DZ)
	# Roll right (+X) => negative roll_in in PlayerStarfighter (matches gamepad Left Stick X)
	_out_roll = -_left_shaped.x
	_out_walk_fwd = -_left_shaped.y
	if absf(_left_shaped.y) > 0.01:
		_throttle_touched = true

func _update_right_stick(pos: Vector2, center: Vector2, s_rad: float) -> void:
	var raw: Vector2 = (pos - center) / maxf(1.0, s_rad)
	if raw.length() > 1.0:
		raw = raw.normalized()
	_right_raw = raw
	_right_shaped = shape_touch_stick(raw.x, raw.y, STICK_RADIAL_DZ, STICK_EXPO, STICK_AXIS_DZ)
	if _player != null and is_instance_valid(_player) and _player.is_free_orbit_active():
		_out_yaw = 0.0
		_out_pitch = 0.0
	else:
		# Right (+X) => negative yaw (turn right); Down (+Y) => positive pitch (inverted yoke pulls nose up)
		_out_yaw = -_right_shaped.x
		_out_pitch = _right_shaped.y

func _input(event: InputEvent) -> void:
	if not visible or _suppressed:
		return
	var g := _compute_layout()
	if event is InputEventScreenTouch:
		var te := event as InputEventScreenTouch
		var consumed: bool = false
		if te.pressed:
			consumed = _handle_touch_down(te.index, te.position, g)
		else:
			consumed = _handle_touch_up(te.index)
		if consumed and get_viewport() != null:
			get_viewport().set_input_as_handled()
	elif event is InputEventScreenDrag:
		var de := event as InputEventScreenDrag
		if _handle_touch_drag(de.index, de.position, g) and get_viewport() != null:
			get_viewport().set_input_as_handled()

func _handle_touch_down(idx: int, pos: Vector2, g: Dictionary) -> bool:
	# Standalone fallback pause button when FlightHUD is absent
	if bool(g["show_local_pause"]):
		var pr: Rect2 = g["pause_rect"]
		if pr.grow(6.0).has_point(pos):
			_pressed_btns[idx] = "pause"
			return true

	if _in_excluded_hud_zone(pos, g):
		return false
	if _player == null or not is_instance_valid(_player):
		return false
	_sim_active = false

	# 1. Primary FIRE button
	var fire_r: Rect2 = g["fire_rect"]
	if fire_r.grow(6.0).has_point(pos) and _fire_finger == -1:
		_fire_finger = idx
		_out_fire = true
		_push_to_player()
		return true

	# 2. Ship ability buttons (BOOST, REPAIR/AUX, TORPEDO/HVY)
	var ab_map: Dictionary = _resolve_ability_mapping()
	var torp_r: Rect2 = g["torp_rect"]
	if torp_r.grow(6.0).has_point(pos):
		_pressed_btns[idx] = "torpedo"
		_player.trigger_ability(int(ab_map["torpedo"]))
		return true
	var boost_r: Rect2 = g["boost_rect"]
	if boost_r.grow(6.0).has_point(pos):
		_pressed_btns[idx] = "boost"
		_player.set_touch_boost_held(true)
		return true
	var rep_r: Rect2 = g["repair_rect"]
	if rep_r.grow(6.0).has_point(pos):
		_pressed_btns[idx] = "repair"
		_player.trigger_ability(int(ab_map["repair"]))
		return true

	# 3. Utility pills (left + right)
	for plist in [g["left_utils"], g["right_utils"]]:
		for u in (plist as Array):
			var ur: Rect2 = u["rect"]
			if ur.grow(5.0).has_point(pos):
				var uid: String = str(u["id"])
				_pressed_btns[idx] = uid
				if uid == "zoom":
					_zoom_finger = idx
					_out_zoom = true
				elif uid == "link":
					_player.toggle_fire_link()
				elif uid == "lights":
					_player.toggle_headlights()
				elif uid == "cam":
					_player.cycle_camera()
				elif uid == "orbit":
					_player._toggle_free_orbit()
				elif uid == "wings":
					_player.toggle_wings_fold()
				_push_to_player()
				return true

	# 4. Left Virtual Stick (Throttle + Roll)
	var s_rad: float = float(g["stick_rad"])
	var left_c: Vector2 = g["left_c"]
	var right_c: Vector2 = g["right_c"]
	if pos.distance_to(left_c) <= s_rad * 1.24 and _left_finger == -1:
		_left_finger = idx
		_update_left_stick(pos, left_c, s_rad)
		_push_to_player()
		return true

	# 5. Right Virtual Stick (Precision Aim / Orbit)
	if pos.distance_to(right_c) <= s_rad * 1.24 and _right_finger == -1:
		_right_finger = idx
		_update_right_stick(pos, right_c, s_rad)
		_push_to_player()
		return true

	# 6. Generous bottom-half fallback catch zones for thumbs slightly outside stick rims
	var w: float = float(g["w"])
	var h: float = float(g["h"])
	if pos.y > h * 0.48:
		if pos.x < w * 0.42 and _left_finger == -1:
			_left_finger = idx
			_update_left_stick(pos, left_c, s_rad)
			_push_to_player()
			return true
		if pos.x > w * 0.58 and _right_finger == -1:
			_right_finger = idx
			_update_right_stick(pos, right_c, s_rad)
			_push_to_player()
			return true

	# 7. Free-orbit open screen drag
	if _player.is_free_orbit_active() and _orbit_finger == -1:
		_orbit_finger = idx
		_orbit_last = pos
		return true

	return false

func _handle_touch_drag(idx: int, pos: Vector2, g: Dictionary) -> bool:
	var s_rad: float = float(g["stick_rad"])
	if idx == _left_finger:
		_update_left_stick(pos, g["left_c"], s_rad)
		_push_to_player()
		return true
	if idx == _right_finger:
		_update_right_stick(pos, g["right_c"], s_rad)
		_push_to_player()
		return true
	if idx == _orbit_finger and _player != null and is_instance_valid(_player):
		var dv := pos - _orbit_last
		_orbit_last = pos
		_player.add_touch_orbit(dv)
		return true
	return false

func _handle_touch_up(idx: int) -> bool:
	var consumed: bool = false
	if idx == _left_finger:
		_left_finger = -1
		_left_raw = Vector2.ZERO
		_left_shaped = Vector2.ZERO
		_out_roll = 0.0
		_out_walk_fwd = 0.0
		consumed = true
	elif idx == _right_finger:
		_right_finger = -1
		_right_raw = Vector2.ZERO
		_right_shaped = Vector2.ZERO
		_out_yaw = 0.0
		_out_pitch = 0.0
		consumed = true
	elif idx == _fire_finger:
		_fire_finger = -1
		_out_fire = false
		consumed = true
	elif idx == _zoom_finger:
		_zoom_finger = -1
		_out_zoom = false
		consumed = true
	elif idx == _orbit_finger:
		_orbit_finger = -1
		consumed = true
	if _pressed_btns.has(idx):
		if str(_pressed_btns[idx]) == "boost" and _player != null and is_instance_valid(_player):
			_player.set_touch_boost_held(false)
		_pressed_btns.erase(idx)
		consumed = true
	if consumed:
		_push_to_player()
	return consumed

func _push_to_player() -> void:
	if _player == null or not is_instance_valid(_player):
		return
	var thr_val: float = _out_throttle if _throttle_touched else -1.0
	_player.set_touch_inputs(_out_yaw, _out_pitch, _out_roll, thr_val, _out_fire, _out_zoom, _out_walk_fwd)

func _process(delta: float) -> void:
	if not visible:
		return
	_pulse_t += delta
	if _player != null and is_instance_valid(_player):
		if _left_finger != -1 and not _sim_active and not _player.is_vulture_walking():
			# Responsive sticky throttle adjustment from left stick Y (push UP -> accelerate, pull DOWN -> brake)
			if absf(_left_shaped.y) > 0.01:
				_out_throttle = clampf(_out_throttle - _left_shaped.y * delta * 1.15, 0.20, 1.0)
				_throttle_touched = true
		elif not _throttle_touched:
			_out_throttle = clampf(_player.throttle, 0.20, 1.0)

		if _right_finger != -1 and not _sim_active and _player.is_free_orbit_active():
			if _right_shaped.length() > 0.01:
				_player.add_touch_orbit(_right_shaped * delta * 340.0)

		if _left_finger != -1 or _right_finger != -1 or _fire_finger != -1 or _zoom_finger != -1 or _sim_active:
			_push_to_player()
	if _canvas != null:
		_canvas.queue_redraw()


class _TouchOverlayCanvas extends Control:
	var ctrl: MobileTouchControls

	func _draw_chamfer_btn(
		r: Rect2,
		bg_col: Color,
		border_col: Color,
		active: bool,
		cooling: bool,
		meter_frac: float,
		meter_col: Color,
		cut: float = 6.0
	) -> void:
		var x0: float = r.position.x
		var y0: float = r.position.y
		var x1: float = x0 + r.size.x
		var y1: float = y0 + r.size.y
		var c: float = minf(cut, minf(r.size.x, r.size.y) * 0.28)
		var poly := PackedVector2Array([
			Vector2(x0 + c, y0),
			Vector2(x1, y0),
			Vector2(x1, y1 - c),
			Vector2(x1 - c, y1),
			Vector2(x0, y1),
			Vector2(x0, y0 + c),
		])
		var loop := PackedVector2Array([
			Vector2(x0 + c, y0),
			Vector2(x1, y0),
			Vector2(x1, y1 - c),
			Vector2(x1 - c, y1),
			Vector2(x0, y1),
			Vector2(x0, y0 + c),
			Vector2(x0 + c, y0),
		])
		var alpha_mul: float = 0.56 if cooling else 1.0
		var fill_c := Color(bg_col.r, bg_col.g, bg_col.b, bg_col.a * alpha_mul)
		if active:
			fill_c = fill_c.lerp(Color(border_col.r, border_col.g, border_col.b, 0.72), 0.35)
		draw_colored_polygon(poly, fill_c)
		# Subtle top bevel sheen matching Order42 tactile vector tiles
		draw_line(Vector2(x0 + c + 1.0, y0 + 1.5), Vector2(x1 - 2.0, y0 + 1.5), Color(1.0, 1.0, 1.0, 0.14 * alpha_mul), 1.0, true)
		var bcol := Color(1.0, 1.0, 1.0, 0.96) if active else Color(border_col.r, border_col.g, border_col.b, border_col.a * alpha_mul)
		if active:
			draw_polyline(loop, Color(border_col.r, border_col.g, border_col.b, 0.38), 4.2, true)
		draw_polyline(loop, bcol, 1.8 if active else 1.35, true)
		# Bottom progress/cooldown/heat meter bar (Order42 .tBtnMeter)
		if meter_frac >= 0.0:
			var mx0: float = x0 + 5.0
			var mw: float = maxf(4.0, r.size.x - 10.0 - c * 0.5)
			var my: float = y1 - 4.5
			draw_rect(Rect2(mx0, my, mw, 2.5), Color(1.0, 1.0, 1.0, 0.15), true)
			var mf: float = clampf(meter_frac, 0.0, 1.0)
			if mf > 0.005:
				draw_rect(Rect2(mx0, my, mw * mf, 2.5), meter_col, true)

	func _draw_vector_stick(
		center: Vector2,
		rad: float,
		raw_vec: Vector2,
		active: bool,
		rim_col: Color,
		knob_hi: Color,
		knob_lo: Color,
		tag_text: String,
		font: Font,
		show_thr_arc: bool,
		thr_val: float
	) -> void:
		# Translucent dark navy circle + soft inner rim glow (Order42 .tStick)
		var bg_a: float = 0.44 if active else 0.28
		draw_circle(center, rad, Color(0.039, 0.063, 0.102, bg_a))
		draw_arc(center, rad - 3.5, 0.0, TAU, 48, Color(rim_col.r, rim_col.g, rim_col.b, 0.16 if active else 0.09), 5.5, true)
		draw_arc(center, rad, 0.0, TAU, 48, Color(rim_col.r, rim_col.g, rim_col.b, 0.88 if active else 0.40), 2.2 if active else 1.7, true)

		# Subtle crosshair lines (22%..78% span matching Order42 ::before / ::after)
		var ch_len: float = rad * 0.56
		var ch_col := Color(1.0, 1.0, 1.0, 0.20 if active else 0.12)
		draw_line(center + Vector2(-ch_len, 0.0), center + Vector2(ch_len, 0.0), ch_col, 1.1)
		draw_line(center + Vector2(0.0, -ch_len), center + Vector2(0.0, ch_len), ch_col, 1.1)
		draw_arc(center, rad * 0.14, 0.0, TAU, 20, Color(1.0, 1.0, 1.0, 0.10), 1.0, true)

		# Live perimeter throttle gauge arc on Left Stick (20%..100% + 52% agility sweet-spot tick)
		if show_thr_arc:
			var thr_frac: float = clampf((thr_val - 0.20) / 0.80, 0.0, 1.0)
			var a_bot: float = PI * 0.72
			var a_top: float = PI * 1.28
			draw_arc(center, rad + 4.5, a_bot, a_top, 24, Color(1.0, 1.0, 1.0, 0.16), 3.0, true)
			var a_cur: float = lerpf(a_bot, a_top, thr_frac)
			if thr_frac > 0.01:
				draw_arc(center, rad + 4.5, a_bot, a_cur, 24, Color(0.45, 0.92, 1.0, 0.92), 3.4, true)
			# 52% sweet-spot agility notch (frac = 0.40)
			var a_sw: float = lerpf(a_bot, a_top, 0.40)
			var sw_dir := Vector2(cos(a_sw), sin(a_sw))
			draw_line(center + sw_dir * (rad + 1.0), center + sw_dir * (rad + 8.5), SwUiTheme.AMBER_SOFT, 1.8)

		# Glossy spherical knob (38% diameter, seated cleanly inside outer ring via vis_r = rad * 0.62)
		var knob_r: float = rad * 0.36
		var vis_r: float = rad * 0.62
		var knob_c: Vector2 = center + raw_vec.limit_length(1.0) * vis_r
		if active and raw_vec.length() > 0.05:
			draw_line(center, knob_c, Color(rim_col.r, rim_col.g, rim_col.b, 0.45), 1.6, true)
		# Soft drop shadow + layered radial gloss
		draw_circle(knob_c + Vector2(0.0, 2.5), knob_r + 1.5, Color(0.0, 0.0, 0.0, 0.34))
		draw_circle(knob_c, knob_r, Color(knob_lo.r, knob_lo.g, knob_lo.b, 0.56 if active else 0.40))
		draw_circle(knob_c - Vector2(knob_r * 0.14, knob_r * 0.14), knob_r * 0.72, Color(knob_hi.r, knob_hi.g, knob_hi.b, 0.50 if active else 0.36))
		draw_circle(knob_c - Vector2(knob_r * 0.26, knob_r * 0.26), knob_r * 0.30, Color(1.0, 1.0, 1.0, 0.38 if active else 0.24))
		draw_arc(knob_c, knob_r, 0.0, TAU, 32, Color(1.0, 1.0, 1.0, 0.78 if active else 0.52), 1.6, true)

		# Bottom icon + numeric badge inside ring (zero text labels)
		var tag_y: float = center.y + rad - 13.0
		var rim_dim := Color(rim_col.r, rim_col.g, rim_col.b, 0.80)
		if show_thr_arc:
			if tag_text == "walker":
				_HudIcons.draw_hud_icon(self, "walker", Vector2(center.x, tag_y), 6.5, rim_dim, 0)
			else:
				_HudIcons.draw_hud_icon(self, "throttle", Vector2(center.x - 18.0, tag_y), 5.0, rim_dim, 0)
				draw_string(font, Vector2(center.x - 10.0, tag_y + 4.0), tag_text, HORIZONTAL_ALIGNMENT_LEFT, 48, 10, rim_dim)
		else:
			if tag_text == "orbit":
				_HudIcons.draw_hud_icon(self, "orbit", Vector2(center.x, tag_y), 6.5, rim_dim, 0)
			else:
				_HudIcons.draw_hud_icon(self, "aim", Vector2(center.x, tag_y), 6.5, rim_dim, 1 if tag_text == "1" else 0)

	func _resolve_ability_icon(raw_lbl: String, fallback_key: String) -> String:
		var up: String = raw_lbl.to_upper()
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
		if "TORP" in up or "MISSILE" in up:
			return "torp"
		if fallback_key == "torpedo":
			return "torp"
		return fallback_key

	func _draw() -> void:
		if ctrl == null or not ctrl.visible:
			return
		var p := ctrl._player
		var font := ThemeDB.fallback_font
		var g := ctrl._compute_layout()
		var s_rad: float = float(g["stick_rad"])

		# 1. Left Dual Stick (Cyan: Throttle + Roll) - icon + numeric percent only
		var left_c: Vector2 = g["left_c"]
		var is_walking: bool = (p != null and is_instance_valid(p) and p.is_vulture_walking())
		var thr_tag: String = "walker" if is_walking else ("%d%%" % int(round(ctrl._out_throttle * 100.0)))
		_draw_vector_stick(
			left_c, s_rad, ctrl._left_raw, ctrl._left_finger != -1,
			Color(0.569, 0.878, 1.0, 1.0),
			Color(0.686, 0.933, 1.0, 1.0),
			Color(0.176, 0.549, 0.824, 1.0),
			thr_tag, font, true, ctrl._out_throttle
		)

		# 2. Right Dual Stick (Amber-Gold: Precision Aim / Free Orbit) - icon only
		var right_c: Vector2 = g["right_c"]
		var is_orb: bool = (p != null and is_instance_valid(p) and p.is_free_orbit_active())
		var aa_on: bool = SquadronState.has_method("should_use_touch_auto_aim") and SquadronState.should_use_touch_auto_aim()
		var aim_tag: String = "orbit" if is_orb else ("1" if aa_on else "0")
		_draw_vector_stick(
			right_c, s_rad, ctrl._right_raw, ctrl._right_finger != -1,
			Color(1.0, 0.847, 0.451, 1.0),
			Color(1.0, 0.918, 0.647, 1.0),
			Color(0.824, 0.549, 0.149, 1.0),
			aim_tag, font, false, 0.0
		)

		# Gather ship abilities & weapon heat state
		var ab_map: Dictionary = ctrl._resolve_ability_mapping()
		var specs: Array = []
		var cds: Array = [0.0, 0.0, 0.0]
		var heat_f: float = 0.0
		var overh: bool = false
		if p != null and is_instance_valid(p):
			if p.has_method("get_ability_hud_specs"):
				specs = p.call("get_ability_hud_specs")
			cds = p.ability_cd
			heat_f = clampf(float(p.weapon_heat), 0.0, 1.0)
			overh = bool(p.overheated)

		# 3. Primary Fire Button (icon-only crosshair / overheat emblem + live heat bar)
		var fire_r: Rect2 = g["fire_rect"]
		var f_on: bool = ctrl._fire_finger != -1
		var heat_col: Color = Color(1.0, 0.22, 0.18) if overh else (Color(1.0, 0.72, 0.24) if heat_f > 0.65 else Color(1.0, 0.48, 0.44))
		_draw_chamfer_btn(
			fire_r,
			Color(0.71, 0.15, 0.17, 0.72 if f_on else 0.58),
			Color(1.0, 0.44, 0.40, 0.88),
			f_on, overh,
			heat_f, heat_col, 7.0
		)
		var f_center := fire_r.position + Vector2(fire_r.size.x * 0.5, fire_r.size.y * 0.45)
		_HudIcons.draw_hud_icon(self, "overheat" if overh else "fire", f_center, minf(fire_r.size.y * 0.30, 13.0), Color.WHITE, 0)

		# 4. Ability Buttons: icon-only + cooldown bar (+ compact numeric seconds only when cooling)
		var ab_defs: Array[Dictionary] = [
			{"key": "torpedo", "slot": int(ab_map["torpedo"]), "rect": g["torp_rect"], "bg": Color(0.72, 0.49, 0.10, 0.58), "bdr": Color(1.0, 0.86, 0.37, 0.82)},
			{"key": "boost", "slot": int(ab_map["boost"]), "rect": g["boost_rect"], "bg": Color(0.08, 0.48, 0.72, 0.68), "bdr": Color(0.44, 0.96, 1.0, 0.90)},
			{"key": "repair", "slot": int(ab_map["repair"]), "rect": g["repair_rect"], "bg": Color(0.09, 0.46, 0.30, 0.60), "bdr": Color(0.32, 0.95, 0.58, 0.84)},
		]
		for ad in ab_defs:
			var slot: int = int(ad["slot"])
			var rect_a: Rect2 = ad["rect"]
			var is_univ_boost: bool = (str(ad["key"]) == "boost" and slot < 0)
			var sp: Dictionary = {"label": "BOOST", "max_cd": 1.0, "active": false}
			var cd_v: float = 0.0
			var max_cd: float = 1.0
			var ready: bool = true
			var act: bool = false
			var fill_f: float = 1.0
			var bg_c: Color = ad["bg"]
			var bd_c: Color = ad["bdr"]
			if is_univ_boost:
				var bst_e_m: float = float(p.call("get_boost_energy")) if (p != null and is_instance_valid(p) and p.has_method("get_boost_energy")) else 1.0
				var bst_min_m: float = float(p.call("get_boost_min_ignite")) if (p != null and is_instance_valid(p) and p.has_method("get_boost_min_ignite")) else 0.25
				var bst_act_m: bool = bool(p.call("is_boost_active")) if (p != null and is_instance_valid(p) and p.has_method("is_boost_active")) else false
				var drf_act_m: bool = bool(p.call("is_drift_active")) if (p != null and is_instance_valid(p) and p.has_method("is_drift_active")) else false
				act = bst_act_m or drf_act_m
				ready = (bst_e_m >= bst_min_m) or act
				fill_f = clampf(bst_e_m, 0.0, 1.0)
				if drf_act_m:
					bg_c = Color(0.68, 0.46, 0.08, 0.72)
					bd_c = Color(1.0, 0.80, 0.24, 0.94)
			else:
				sp = specs[slot] if slot >= 0 and slot < specs.size() else {"label": str(ad["key"]), "max_cd": 8.0, "active": false}
				cd_v = float(cds[slot]) if slot >= 0 and slot < cds.size() else 0.0
				max_cd = maxf(0.1, float(sp.get("max_cd", 8.0)))
				ready = cd_v <= 0.05
				act = bool(sp.get("active", false))
				fill_f = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)
			var pressed_a: bool = str(ad["key"]) in ctrl._pressed_btns.values()
			var raw_lbl: String = str(sp.get("label", ""))
			if raw_lbl.to_upper() == "RAPID":
				bg_c = Color(0.68, 0.50, 0.10, 0.62)
				bd_c = Color(1.0, 0.86, 0.34, 0.86)
			_draw_chamfer_btn(rect_a, bg_c, bd_c, act or pressed_a, not ready and not act, fill_f, bd_c, 6.0)
			var ic_kind: String = _resolve_ability_icon(raw_lbl, str(ad["key"]))
			var ic_col: Color = Color.WHITE if (ready or act) else SwUiTheme.TEXT_MUTED
			var ic_center := rect_a.position + Vector2(rect_a.size.x * 0.5, rect_a.size.y * 0.45)
			_HudIcons.draw_hud_icon(self, ic_kind, ic_center, minf(rect_a.size.y * 0.28, 12.0), ic_col, 0)
			if not is_univ_boost and not ready and not act:
				draw_string(font, Vector2(rect_a.position.x + rect_a.size.x - 22.0, rect_a.position.y + 13.0), "%d" % int(ceilf(cd_v)), HORIZONTAL_ALIGNMENT_RIGHT, 17, 11, SwUiTheme.HOLO_WHITE)

		# 5. Compact Utility Pills (pure vector icons reflecting live state)
		for plist in [g["left_utils"], g["right_utils"]]:
			for u in (plist as Array):
				var uid: String = str(u["id"])
				var ur: Rect2 = u["rect"]
				var active_u: bool = (uid in ctrl._pressed_btns.values())
				var ic_k: String = uid
				var ic_state: int = 0
				if p != null and is_instance_valid(p):
					if uid == "zoom":
						active_u = ctrl._out_zoom
					elif uid == "link":
						var lm: int = int(p.fire_link_mode)
						ic_state = lm
						active_u = lm > 0
					elif uid == "lights":
						active_u = bool(p.get("headlights_enabled"))
						ic_state = 1 if active_u else 0
					elif uid == "cam":
						var cm_i: int = int(p.cam_mode)
						ic_k = "cam_far" if cm_i == 0 else ("cam_near" if cm_i == 1 else "cam_cockpit")
						ic_state = cm_i
					elif uid == "orbit":
						active_u = p.is_free_orbit_active()
					elif uid == "wings":
						if p.is_vulture_walking():
							ic_k = "walker"
							ic_state = 1
							active_u = true
						elif p.ship_id == "vulture" or p.ship_id == "vulture_tpm":
							ic_k = "walker"
							ic_state = 0
							active_u = bool(p.get("_wings_folded"))
						else:
							ic_k = "wings"
							ic_state = 1 if bool(p.get("_wings_folded")) else 0
							active_u = bool(p.get("_wings_folded"))
				var pill_bdr := Color(0.37, 0.85, 1.0, 0.72) if active_u else Color(0.37, 0.85, 1.0, 0.36)
				_draw_chamfer_btn(ur, Color(0.039, 0.063, 0.102, 0.72), pill_bdr, active_u, false, -1.0, pill_bdr, 4.5)
				_HudIcons.draw_hud_icon(self, ic_k, ur.position + ur.size * 0.5, minf(ur.size.y * 0.34, 10.5), Color.WHITE if active_u else SwUiTheme.TEXT_SOFT, ic_state)

		# 6. Standalone compact icon pause button when rendered without FlightHUD
		if bool(g["show_local_pause"]):
			var pr: Rect2 = g["pause_rect"]
			var p_act: bool = "pause" in ctrl._pressed_btns.values()
			_draw_chamfer_btn(pr, Color(0.76, 0.46, 0.12, 0.88), SwUiTheme.AMBER_SOFT, p_act, false, -1.0, SwUiTheme.AMBER_SOFT, 5.0)
			_HudIcons.draw_hud_icon(self, "pause", pr.position + pr.size * 0.5, 10.5, Color.WHITE, 0)
