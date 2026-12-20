class_name MobileTouchControls
extends CanvasLayer

# Holographic Star Wars Multi-Touch Flight Controls with auto-hide on Gamepad connect.
# Zero trick-name or combo-line overlays anywhere over gameplay! Strictly 7-bit ASCII.

var _player: PlayerStarfighter = null
var _hud: FlightHUD = null
var _canvas: _TouchOverlayCanvas = null
var _suppressed: bool = false
var _last_visible_state: bool = false

# Active finger tracking by touch index
var _stick_finger: int = -1
var _stick_origin: Vector2 = Vector2.ZERO
var _stick_pos: Vector2 = Vector2.ZERO
var _throttle_finger: int = -1
var _fire_finger: int = -1
var _zoom_finger: int = -1
var _roll_l_finger: int = -1
var _roll_r_finger: int = -1
var _orbit_finger: int = -1
var _orbit_last: Vector2 = Vector2.ZERO
var _ability_fingers: Array[int] = [-1, -1, -1]

# Live output state
var _out_yaw: float = 0.0
var _out_pitch: float = 0.0
var _out_roll: float = 0.0
var _out_throttle: float = 0.62
var _throttle_touched: bool = false
var _out_fire: bool = false
var _out_zoom: bool = false
var _sim_active: bool = false
var _pulse_t: float = 0.0

func _ready() -> void:
	layer = 19
	_canvas = _TouchOverlayCanvas.new()
	_canvas.ctrl = self
	_canvas.set_anchors_preset(Control.PRESET_FULL_RECT)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_canvas)
	sync_visibility(false)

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
	var g := _compute_layout()
	var s_home: Vector2 = g["stick_home"]
	var s_rad: float = float(g["stick_rad"])
	_stick_origin = s_home
	_stick_pos = s_home + Vector2(-yaw_v, pitch_v).limit_length(1.0) * s_rad * 0.85
	_stick_finger = 99 if (absf(yaw_v) > 0.01 or absf(pitch_v) > 0.01) else -1
	_fire_finger = 98 if fire_v else -1
	_push_to_player()
	if _canvas != null:
		_canvas.queue_redraw()

func clear_simulation() -> void:
	_sim_active = false
	_release_all_touches()

func _release_all_touches() -> void:
	_stick_finger = -1
	_throttle_finger = -1
	_fire_finger = -1
	_zoom_finger = -1
	_roll_l_finger = -1
	_roll_r_finger = -1
	_orbit_finger = -1
	_ability_fingers = [-1, -1, -1]
	_out_yaw = 0.0
	_out_pitch = 0.0
	_out_roll = 0.0
	_out_fire = false
	_out_zoom = false
	_throttle_touched = false
	if _player != null and is_instance_valid(_player):
		_player.clear_touch_inputs()

func _compute_layout() -> Dictionary:
	var sz: Vector2 = get_viewport().get_visible_rect().size
	var w: float = maxf(640.0, sz.x)
	var h: float = maxf(360.0, sz.y)
	var s_rad: float = clampf(h * 0.135, 62.0, 82.0)
	var stick_home := Vector2(clampf(w * 0.165, 132.0, 210.0), h - clampf(h * 0.255, 118.0, 175.0))
	var thr_rect := Rect2(16.0, clampf(h * 0.24, 96.0, 180.0), 38.0, clampf(h * 0.48, 220.0, 340.0))
	var roll_y: float = h - 46.0
	var roll_w: float = 70.0
	var roll_h: float = 34.0
	var roll_l_rect := Rect2(stick_home.x - roll_w - 6.0, roll_y, roll_w, roll_h)
	var roll_r_rect := Rect2(stick_home.x + 6.0, roll_y, roll_w, roll_h)

	var fire_r: float = clampf(h * 0.092, 44.0, 56.0)
	var fire_c := Vector2(w - fire_r - 32.0, h - fire_r - 36.0)
	var ab_r: float = clampf(h * 0.052, 26.0, 34.0)
	var r_arc: float = fire_r + ab_r + 18.0
	var ab_centers: Array[Vector2] = [
		Vector2(fire_c.x - r_arc * 1.03, fire_c.y + r_arc * 0.14),
		Vector2(fire_c.x - r_arc * 0.72, fire_c.y - r_arc * 0.76),
		Vector2(fire_c.x + r_arc * 0.14, fire_c.y - r_arc * 1.04),
	]

	var pill_w: float = 78.0
	var pill_h: float = 34.0
	var rx: float = w - pill_w - 16.0
	var rx2: float = rx - pill_w - 8.0
	var py0: float = 66.0
	var util_pills: Array[Dictionary] = [
		{"id": "zoom", "label": "ZOOM", "rect": Rect2(rx, py0, pill_w, pill_h)},
		{"id": "link", "label": "LINK", "rect": Rect2(rx2, py0, pill_w, pill_h)},
		{"id": "lights", "label": "LIGHT", "rect": Rect2(rx, py0 + pill_h + 8.0, pill_w, pill_h)},
		{"id": "orbit", "label": "ORBIT", "rect": Rect2(rx2, py0 + pill_h + 8.0, pill_w, pill_h)},
		{"id": "wings", "label": "WINGS", "rect": Rect2(rx, py0 + (pill_h + 8.0) * 2.0, pill_w, pill_h)},
	]

	return {
		"w": w,
		"h": h,
		"stick_home": stick_home,
		"stick_rad": s_rad,
		"thr_rect": thr_rect,
		"roll_l_rect": roll_l_rect,
		"roll_r_rect": roll_r_rect,
		"fire_c": fire_c,
		"fire_r": fire_r,
		"ab_r": ab_r,
		"ab_centers": ab_centers,
		"util_pills": util_pills,
	}

func _in_excluded_hud_zone(pos: Vector2, g: Dictionary) -> bool:
	var w: float = float(g["w"])
	if pos.y < 62.0:
		return true
	if pos.x > w - 410.0 and pos.y < 64.0:
		return true
	return false

func _update_throttle_from_y(py: float, thr_rect: Rect2) -> void:
	var frac: float = 1.0 - clampf((py - thr_rect.position.y) / maxf(1.0, thr_rect.size.y), 0.0, 1.0)
	_out_throttle = lerpf(0.20, 1.0, frac)
	_throttle_touched = true

func _update_stick_from_pos(pos: Vector2, s_rad: float) -> void:
	var delta_v := pos - _stick_origin
	var dist := delta_v.length()
	var clamped := delta_v.normalized() * minf(dist, s_rad) if dist > 0.001 else Vector2.ZERO
	_stick_pos = _stick_origin + clamped
	var norm := clamped / maxf(1.0, s_rad)
	var mag := norm.length()
	if mag < 0.08:
		_out_yaw = 0.0
		_out_pitch = 0.0
		return
	var curved := pow(clampf((mag - 0.08) / 0.92, 0.0, 1.0), 1.32)
	var dir := norm / mag
	_out_yaw = -dir.x * curved
	_out_pitch = dir.y * curved

func _input(event: InputEvent) -> void:
	if not visible or _suppressed or _player == null or not is_instance_valid(_player):
		return
	var g := _compute_layout()
	if event is InputEventScreenTouch:
		var te := event as InputEventScreenTouch
		if te.pressed:
			_handle_touch_down(te.index, te.position, g)
		else:
			_handle_touch_up(te.index)
	elif event is InputEventScreenDrag:
		var de := event as InputEventScreenDrag
		_handle_touch_drag(de.index, de.position, g)

func _handle_touch_down(idx: int, pos: Vector2, g: Dictionary) -> void:
	if _in_excluded_hud_zone(pos, g):
		return
	_sim_active = false

	# 1. Right-upper utility pills
	var utils: Array = g["util_pills"]
	for u in utils:
		var uid: String = str(u["id"])
		if uid == "wings" and not _player.has_foldable_wings():
			continue
		var ur: Rect2 = u["rect"]
		if ur.grow(6.0).has_point(pos):
			if uid == "zoom":
				_zoom_finger = idx
				_out_zoom = true
			elif uid == "link":
				_player.toggle_fire_link()
			elif uid == "lights":
				_player.toggle_headlights()
			elif uid == "orbit":
				_player._toggle_free_orbit()
			elif uid == "wings":
				_player.toggle_wings_fold()
			_push_to_player()
			return

	# 2. Primary fire button
	var fire_c: Vector2 = g["fire_c"]
	var fire_r: float = float(g["fire_r"])
	if pos.distance_to(fire_c) <= fire_r + 14.0 and _fire_finger == -1:
		_fire_finger = idx
		_out_fire = true
		_push_to_player()
		return

	# 3. 3 ability arc buttons
	var ab_centers: Array = g["ab_centers"]
	var ab_r: float = float(g["ab_r"])
	for si in range(3):
		var ac: Vector2 = ab_centers[si]
		if pos.distance_to(ac) <= ab_r + 12.0:
			_ability_fingers[si] = idx
			_player.trigger_ability(si)
			return

	# 4. Roll L / Roll R buttons
	var rl: Rect2 = g["roll_l_rect"]
	var rr: Rect2 = g["roll_r_rect"]
	if rl.grow(8.0).has_point(pos) and _roll_l_finger == -1:
		_roll_l_finger = idx
		_recompute_roll()
		return
	if rr.grow(8.0).has_point(pos) and _roll_r_finger == -1:
		_roll_r_finger = idx
		_recompute_roll()
		return

	# 5. Vertical throttle bar
	var thr_rect: Rect2 = g["thr_rect"]
	if thr_rect.grow(14.0).has_point(pos) and _throttle_finger == -1:
		_throttle_finger = idx
		_update_throttle_from_y(pos.y, thr_rect)
		_push_to_player()
		return

	# 6. Free-orbit drag on center/right open screen when orbit camera active
	var w: float = float(g["w"])
	var h: float = float(g["h"])
	if _player.is_free_orbit_active() and _orbit_finger == -1 and pos.x > w * 0.25:
		_orbit_finger = idx
		_orbit_last = pos
		return

	# 7. Left floating/anchored virtual flight stick
	var s_rad: float = float(g["stick_rad"])
	if pos.x < w * 0.48 and pos.y > h * 0.18 and _stick_finger == -1:
		_stick_finger = idx
		_stick_origin = Vector2(
			clampf(pos.x, 76.0 + s_rad * 0.65, w * 0.40),
			clampf(pos.y, h * 0.30, h - s_rad - 54.0)
		)
		_stick_pos = _stick_origin
		_update_stick_from_pos(pos, s_rad)
		_push_to_player()

func _handle_touch_drag(idx: int, pos: Vector2, g: Dictionary) -> void:
	if idx == _stick_finger:
		_update_stick_from_pos(pos, float(g["stick_rad"]))
		_push_to_player()
	elif idx == _throttle_finger:
		_update_throttle_from_y(pos.y, g["thr_rect"])
		_push_to_player()
	elif idx == _orbit_finger:
		var dv := pos - _orbit_last
		_orbit_last = pos
		_player.add_touch_orbit(dv)

func _handle_touch_up(idx: int) -> void:
	if idx == _stick_finger:
		_stick_finger = -1
		_out_yaw = 0.0
		_out_pitch = 0.0
		_stick_pos = _stick_origin
	elif idx == _throttle_finger:
		_throttle_finger = -1
	elif idx == _fire_finger:
		_fire_finger = -1
		_out_fire = false
	elif idx == _zoom_finger:
		_zoom_finger = -1
		_out_zoom = false
	elif idx == _roll_l_finger:
		_roll_l_finger = -1
		_recompute_roll()
	elif idx == _roll_r_finger:
		_roll_r_finger = -1
		_recompute_roll()
	elif idx == _orbit_finger:
		_orbit_finger = -1
	for si in range(3):
		if _ability_fingers[si] == idx:
			_ability_fingers[si] = -1
	_push_to_player()

func _recompute_roll() -> void:
	var r := 0.0
	if _roll_l_finger != -1:
		r += 1.0
	if _roll_r_finger != -1:
		r -= 1.0
	_out_roll = r

func _push_to_player() -> void:
	if _player == null or not is_instance_valid(_player):
		return
	var thr_val: float = _out_throttle if _throttle_touched else -1.0
	_player.set_touch_inputs(_out_yaw, _out_pitch, _out_roll, thr_val, _out_fire, _out_zoom)

func _process(delta: float) -> void:
	if not visible:
		return
	_pulse_t += delta
	if _player != null and is_instance_valid(_player):
		if not _throttle_touched:
			_out_throttle = clampf(_player.throttle, 0.20, 1.0)
		if _stick_finger != -1 or _throttle_finger != -1 or _roll_l_finger != -1 or _roll_r_finger != -1 or _fire_finger != -1 or _zoom_finger != -1 or _sim_active:
			_push_to_player()
	if _canvas != null:
		_canvas.queue_redraw()

class _TouchOverlayCanvas extends Control:
	var ctrl: MobileTouchControls

	func _draw() -> void:
		if ctrl == null or not ctrl.visible:
			return
		var p := ctrl._player
		var font := ThemeDB.fallback_font
		var g := ctrl._compute_layout()

		# 1. Left Vertical Throttle Bar (borderless Operation Skyhook matte + warm-amber segments)
		var thr_rect: Rect2 = g["thr_rect"]
		var thr_frac: float = clampf((ctrl._out_throttle - 0.20) / 0.80, 0.0, 1.0)
		var thr_active := ctrl._throttle_finger != -1
		draw_rect(thr_rect, Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.64), true)
		var thr_accent := SwUiTheme.AMBER_ACCENT if thr_active else Color(1.0, 1.0, 1.0, 0.24)
		draw_rect(Rect2(thr_rect.position.x, thr_rect.position.y, 2.0, thr_rect.size.y), thr_accent, true)
		var seg_n := 10
		var seg_gap := 3.0
		var seg_h := (thr_rect.size.y - 12.0 - float(seg_n - 1) * seg_gap) / float(seg_n)
		for i in range(seg_n):
			var u := float(i + 1) / float(seg_n)
			var sy := thr_rect.position.y + thr_rect.size.y - 6.0 - float(i + 1) * seg_h - float(i) * seg_gap
			var lit := thr_frac + 0.01 >= u
			var sc := SwUiTheme.AMBER_SOFT if lit else Color(1.0, 1.0, 1.0, 0.11)
			if lit and thr_active:
				sc = SwUiTheme.AMBER_ACCENT.lerp(SwUiTheme.HOLO_WHITE, 0.25)
			elif lit:
				sc.a = 0.82
			draw_rect(Rect2(thr_rect.position.x + 6.0, sy, thr_rect.size.x - 12.0, seg_h), sc, true)
		# Agility sweet-spot marker (~52% throttle => frac = 0.40)
		var sweet_y := thr_rect.position.y + thr_rect.size.y * (1.0 - 0.40)
		draw_line(Vector2(thr_rect.position.x - 3.0, sweet_y), Vector2(thr_rect.position.x + thr_rect.size.x + 3.0, sweet_y), SwUiTheme.AMBER_ACCENT, 1.5)
		draw_string(font, Vector2(thr_rect.position.x - 4.0, thr_rect.position.y - 8.0), "THR", HORIZONTAL_ALIGNMENT_CENTER, int(thr_rect.size.x + 8.0), 12, SwUiTheme.AMBER_SOFT)
		draw_string(font, Vector2(thr_rect.position.x - 6.0, thr_rect.position.y + thr_rect.size.y + 15.0), "%d%%" % int(round(ctrl._out_throttle * 100.0)), HORIZONTAL_ALIGNMENT_CENTER, int(thr_rect.size.x + 12.0), 11, SwUiTheme.HOLO_WHITE)

		# 2. Virtual Flight Stick (floating origin when touched, anchored home when idle)
		var s_rad: float = float(g["stick_rad"])
		var s_orig: Vector2 = ctrl._stick_origin if ctrl._stick_finger != -1 else g["stick_home"]
		var s_knob: Vector2 = ctrl._stick_pos if ctrl._stick_finger != -1 else s_orig
		var s_active := ctrl._stick_finger != -1
		var ring_col := SwUiTheme.AMBER_ACCENT if s_active else Color(1.0, 1.0, 1.0, 0.36)
		draw_circle(s_orig, s_rad, Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.44 if s_active else 0.30))
		draw_arc(s_orig, s_rad, 0.0, TAU, 40, ring_col, 1.9 if s_active else 1.2, true)
		draw_arc(s_orig, s_rad * 0.45, 0.0, TAU, 24, Color(1.0, 1.0, 1.0, 0.16), 1.0, true)
		draw_line(s_orig + Vector2(-s_rad, 0), s_orig + Vector2(-s_rad + 10, 0), ring_col, 1.4)
		draw_line(s_orig + Vector2(s_rad - 10, 0), s_orig + Vector2(s_rad, 0), ring_col, 1.4)
		draw_line(s_orig + Vector2(0, -s_rad), s_orig + Vector2(0, -s_rad + 10), ring_col, 1.4)
		draw_line(s_orig + Vector2(0, s_rad - 10), s_orig + Vector2(0, s_rad), ring_col, 1.4)
		if s_active:
			draw_line(s_orig, s_knob, Color(SwUiTheme.AMBER_SOFT.r, SwUiTheme.AMBER_SOFT.g, SwUiTheme.AMBER_SOFT.b, 0.62), 1.5)
		var knob_r := 26.0 if s_active else 22.0
		draw_circle(s_knob, knob_r, Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, 0.38 if s_active else 0.16))
		draw_arc(s_knob, knob_r, 0.0, TAU, 28, SwUiTheme.AMBER_SOFT if s_active else Color(1.0, 1.0, 1.0, 0.56), 1.8 if s_active else 1.2, true)
		draw_circle(s_knob, 5.0, SwUiTheme.HOLO_WHITE)

		# 3. Roll L / Roll R Buttons
		var rl: Rect2 = g["roll_l_rect"]
		var rr: Rect2 = g["roll_r_rect"]
		_draw_pill(rl, "< ROLL", ctrl._roll_l_finger != -1, SwUiTheme.AMBER_ACCENT, font, 12)
		_draw_pill(rr, "ROLL >", ctrl._roll_r_finger != -1, SwUiTheme.AMBER_ACCENT, font, 12)

		# 4. Primary FIRE Trigger
		var fire_c: Vector2 = g["fire_c"]
		var fire_r: float = float(g["fire_r"])
		var f_on := ctrl._fire_finger != -1
		var f_col := SwUiTheme.ALERT_RED if f_on else SwUiTheme.AMBER_ACCENT
		draw_circle(fire_c, fire_r, Color(f_col.r * 0.38, f_col.g * 0.14, f_col.b * 0.14, 0.74) if f_on else Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.60))
		draw_arc(fire_c, fire_r, 0.0, TAU, 40, f_col, 2.6 if f_on else 1.8, true)
		draw_arc(fire_c, fire_r - 7.0, 0.0, TAU, 32, Color(1.0, 1.0, 1.0, 0.28), 1.0, true)
		draw_string(font, fire_c + Vector2(-fire_r, 6.0), "FIRE", HORIZONTAL_ALIGNMENT_CENTER, int(fire_r * 2.0), 16, SwUiTheme.HOLO_WHITE)

		# 5. 3 Ship Ability Arc Buttons
		var ab_centers: Array = g["ab_centers"]
		var ab_r: float = float(g["ab_r"])
		var specs: Array = []
		var cds: Array = [0.0, 0.0, 0.0]
		if p != null and is_instance_valid(p) and p.has_method("get_ability_hud_specs"):
			specs = p.call("get_ability_hud_specs")
			cds = p.ability_cd
		for si in range(3):
			var ac: Vector2 = ab_centers[si]
			var sp: Dictionary = specs[si] if si < specs.size() else {"label": "SKL", "max_cd": 8.0, "active": false, "accent": SwUiTheme.AMBER_SOFT}
			var cd_v: float = float(cds[si]) if si < cds.size() else 0.0
			var max_cd: float = maxf(0.1, float(sp.get("max_cd", 8.0)))
			var ready: bool = cd_v <= 0.05
			var act: bool = bool(sp.get("active", false))
			var arc_col: Color = SwUiTheme.AMBER_ACCENT if act else (SwUiTheme.AMBER_SOFT if ready else Color(1.0, 1.0, 1.0, 0.55))
			var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)
			var bg_a: float = 0.74 if (act or ctrl._ability_fingers[si] != -1) else (0.56 if ready else 0.36)
			draw_circle(ac, ab_r, Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, bg_a))
			if act:
				var pulse := 0.45 + 0.35 * sin(ctrl._pulse_t * 10.0)
				draw_circle(ac, ab_r - 3.0, Color(SwUiTheme.AMBER_ACCENT.r, SwUiTheme.AMBER_ACCENT.g, SwUiTheme.AMBER_ACCENT.b, pulse * 0.42))
			draw_arc(ac, ab_r, 0.0, TAU, 28, Color(1.0, 1.0, 1.0, 0.18), 1.4, true)
			if fill_f > 0.01:
				draw_arc(ac, ab_r, -PI * 0.5, -PI * 0.5 + TAU * fill_f, 28, arc_col, 2.4, true)
			var raw_lbl := str(sp.get("label", "SKL")).left(5)
			if raw_lbl == "TORPE":
				raw_lbl = "TORP"
			elif raw_lbl == "REPAI":
				raw_lbl = "RPAIR"
			var disp := raw_lbl if ready else "%.0fs" % ceilf(cd_v)
			draw_string(font, ac + Vector2(-ab_r, 4.5), disp, HORIZONTAL_ALIGNMENT_CENTER, int(ab_r * 2.0), 11, SwUiTheme.HOLO_WHITE if ready else SwUiTheme.TEXT_MUTED)

		# 6. Right-Upper Utility Pills
		var utils: Array = g["util_pills"]
		for u in utils:
			var uid: String = str(u["id"])
			if uid == "wings" and (p == null or not p.has_foldable_wings()):
				continue
			var ur: Rect2 = u["rect"]
			var active_u := false
			var lbl := str(u["label"])
			if p != null and is_instance_valid(p):
				if uid == "zoom":
					active_u = ctrl._out_zoom
				elif uid == "link":
					var lm := int(p.fire_link_mode)
					lbl = "LNK %s" % ("1X" if lm == 0 else ("2X" if lm == 1 else "4X"))
					active_u = (lm > 0)
				elif uid == "lights":
					active_u = bool(p.get("headlights_enabled"))
				elif uid == "orbit":
					active_u = p.is_free_orbit_active()
				elif uid == "wings":
					active_u = bool(p.get("_wings_folded"))
			_draw_pill(ur, lbl, active_u, SwUiTheme.AMBER_ACCENT, font, 12)

	func _draw_pill(r: Rect2, text: String, active: bool, col: Color, font: Font, fsz: int) -> void:
		var bg := SwUiTheme.BG_MATTE_ACTIVE if active else Color(SwUiTheme.BG_MATTE.r, SwUiTheme.BG_MATTE.g, SwUiTheme.BG_MATTE.b, 0.64)
		draw_rect(r, bg, true)
		var bar_col := col if active else Color(1.0, 1.0, 1.0, 0.28)
		draw_rect(Rect2(r.position.x, r.position.y, 2.5 if active else 1.5, r.size.y), bar_col, true)
		draw_string(font, Vector2(r.position.x + 2.0, r.position.y + r.size.y * 0.5 + float(fsz) * 0.36), text, HORIZONTAL_ALIGNMENT_CENTER, int(r.size.x - 4.0), fsz, SwUiTheme.HOLO_WHITE if active else SwUiTheme.TEXT_SOFT)
