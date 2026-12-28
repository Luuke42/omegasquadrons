class_name VrCockpitRig
extends Node3D

# Real 1:1 3D Star Wars cockpit rig with native Godot 4.8 OpenXR XROrigin3D/XRCamera3D/XRController3D
# and diegetic 3D holographic stereo HUD (bore sight, live arcs, lead diamond, 3D radar dish).
# ZERO flat 2D screen overlays, ZERO trick banners. Strictly 7-bit ASCII.

var cockpit_eye: Vector3 = Vector3(0.02, -0.02, 0.14)
var accent_col: Color = Color(0.32, 0.88, 1.0)
var xr_origin: XROrigin3D = null
var xr_cam: XRCamera3D = null
var left_ctrl: XRController3D = null
var right_ctrl: XRController3D = null

var _player: Node3D = null
var _holo_root: Node3D = null
var _bore_mat: StandardMaterial3D = null
var _shield_segs: Array[StandardMaterial3D] = []
var _hull_segs: Array[StandardMaterial3D] = []
var _speed_segs: Array[StandardMaterial3D] = []
var _heat_segs: Array[StandardMaterial3D] = []
var _lead_marker: Node3D = null
var _lead_mat: StandardMaterial3D = null
var _radar_root: Node3D = null
var _radar_blips: Array[Dictionary] = []
var _alt_label: Label3D = null
var _vr_dash_light: OmniLight3D = null
var _vr_muzzle_light: OmniLight3D = null
var _vr_alert_light: OmniLight3D = null
var _vr_muzzle_flash: float = 0.0
var _vr_alert_flash: float = 0.0
var _vr_alert_smooth: float = 0.0
var _vr_muzzle_col: Color = Color(1.0, 0.28, 0.22)
var _vr_alert_col: Color = Color(0.24, 0.88, 1.0)

const VR_COMFORT_VIGNETTE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_front;

uniform float tunnel_amount = 0.0;
uniform float inner_radius = 0.42;
uniform float outer_radius = 0.78;

void fragment() {
	vec3 dir = normalize(VIEW);
	// Forward in camera view space is +Z for VIEW vector pointing toward camera -> dot with (0,0,1)
	float angle_r = acos(clamp(abs(dir.z), 0.0, 1.0));
	float mask = smoothstep(inner_radius, outer_radius, angle_r);
	float a = clamp(mask * tunnel_amount, 0.0, 0.94);
	ALBEDO = vec3(0.01, 0.015, 0.025);
	ALPHA = a;
}
"""

var _prev_lgrip: bool = false
var _prev_rgrip: bool = false
var _grip_chord_slot: int = -1
var _grip_chord_timer: float = 0.0
var _grip_chord_consumed: bool = false
var _prev_link: bool = false
var _prev_menu: bool = false
var _vignette_mesh: MeshInstance3D = null
var _vignette_mat: ShaderMaterial = null
var _comfort_tunnel_s: float = 0.0
var _horizon_roll_s: float = 0.0
const VR_CHORD_WINDOW: float = 0.09

func setup(ship_id: String, p_player: Node3D) -> void:
	_player = p_player
	var spec: Dictionary = ShipCatalog.get_cockpit_spec(ship_id)
	cockpit_eye = spec.get("eye", Vector3(0.02, -0.02, 0.14))
	accent_col = spec.get("accent", Color(0.32, 0.88, 1.0))

	var ck := ShipCatalog.instantiate_cockpit(ship_id)
	add_child(ck)

	xr_origin = XROrigin3D.new()
	xr_origin.name = "XROrigin3D"
	xr_origin.position = cockpit_eye
	add_child(xr_origin)

	xr_cam = XRCamera3D.new()
	xr_cam.name = "XRCamera3D"
	xr_cam.near = 0.04
	xr_cam.far = 36000.0
	xr_cam.current = VRManager.vr_active
	xr_origin.add_child(xr_cam)

	left_ctrl = XRController3D.new()
	left_ctrl.tracker = &"left_hand"
	xr_origin.add_child(left_ctrl)

	right_ctrl = XRController3D.new()
	right_ctrl.tracker = &"right_hand"
	xr_origin.add_child(right_ctrl)

	_build_holo_hud()
	_build_3d_radar()
	_build_cockpit_lights(ship_id)
	_build_comfort_vignette()
	apply_comfort_settings()
	if not VRManager.vr_comfort_changed.is_connected(apply_comfort_settings):
		VRManager.vr_comfort_changed.connect(apply_comfort_settings)

func _exit_tree() -> void:
	if VRManager.vr_comfort_changed.is_connected(apply_comfort_settings):
		VRManager.vr_comfort_changed.disconnect(apply_comfort_settings)

func get_effective_eye_pos() -> Vector3:
	return cockpit_eye + Vector3(0.0, VRManager.vr_seat_height, VRManager.vr_seat_depth)

func _build_comfort_vignette() -> void:
	if xr_cam == null:
		return
	var sh := Shader.new()
	sh.code = VR_COMFORT_VIGNETTE_SHADER
	_vignette_mat = ShaderMaterial.new()
	_vignette_mat.shader = sh
	_vignette_mat.render_priority = 120
	_vignette_mesh = MeshInstance3D.new()
	_vignette_mesh.name = "VrComfortVignette"
	var sm := SphereMesh.new()
	sm.radius = 0.14
	sm.height = 0.28
	sm.radial_segments = 24
	sm.rings = 14
	_vignette_mesh.mesh = sm
	_vignette_mesh.material_override = _vignette_mat
	_vignette_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vignette_mesh.visible = false
	xr_cam.add_child(_vignette_mesh)

func apply_comfort_settings() -> void:
	var eye_eff: Vector3 = get_effective_eye_pos()
	if xr_origin != null:
		xr_origin.position = eye_eff
	var hud_s: float = clampf(VRManager.vr_hud_scale, 0.85, 1.35)
	if _holo_root != null:
		_holo_root.position = eye_eff + Vector3(0.0, 0.0, -1.32)
		_holo_root.scale = Vector3.ONE * hud_s
	if _radar_root != null:
		_radar_root.position = eye_eff + Vector3(0.0, -0.22, -0.58)
		_radar_root.scale = Vector3.ONE * lerpf(1.0, hud_s, 0.65)
	if _vignette_mat != null:
		match VRManager.vr_comfort_vignette:
			"light":
				_vignette_mat.set_shader_parameter("inner_radius", 0.56)
				_vignette_mat.set_shader_parameter("outer_radius", 0.92)
			"strong":
				_vignette_mat.set_shader_parameter("inner_radius", 0.30)
				_vignette_mat.set_shader_parameter("outer_radius", 0.62)
			_:
				_vignette_mat.set_shader_parameter("inner_radius", 0.42)
				_vignette_mat.set_shader_parameter("outer_radius", 0.76)
	if _vignette_mesh != null and VRManager.vr_comfort_vignette == "off":
		_comfort_tunnel_s = 0.0
		_vignette_mesh.visible = false

func get_comfort_tunnel_amount() -> float:
	return _comfort_tunnel_s

func update_comfort(delta: float, yaw_rate: float, pitch_rate: float, roll_rate: float, boosting: bool) -> void:
	var max_a: float = VRManager.get_comfort_vignette_max_alpha()
	var motion_load: float = clampf(
		absf(yaw_rate) * 0.38 + absf(pitch_rate) * 0.38 + absf(roll_rate) * 0.44 + (0.28 if boosting else 0.0),
		0.0, 1.0
	)
	var tgt_t: float = motion_load * max_a
	var rate: float = 8.5 if tgt_t > _comfort_tunnel_s else 3.2
	_comfort_tunnel_s = lerpf(_comfort_tunnel_s, tgt_t, 1.0 - exp(-rate * delta))
	if _vignette_mesh != null and _vignette_mat != null:
		var show_v: bool = (_comfort_tunnel_s > 0.015) and (max_a > 0.01)
		_vignette_mesh.visible = show_v
		if show_v:
			_vignette_mat.set_shader_parameter("tunnel_amount", _comfort_tunnel_s)

	var h_str: float = VRManager.get_horizon_lock_strength()
	var tgt_hroll: float = clampf(-roll_rate * 0.22 * h_str, -0.32, 0.32) if h_str > 0.01 else 0.0
	_horizon_roll_s = lerpf(_horizon_roll_s, tgt_hroll, 1.0 - exp(-7.5 * delta))
	if xr_origin != null:
		xr_origin.rotation.z = _horizon_roll_s

func _build_cockpit_lights(ship_id: String) -> void:
	var sl := ship_id.to_lower()
	var dash_col := Color(0.42, 0.82, 1.0)
	if "vulture" in sl or "tridroid" in sl or "hyena" in sl:
		dash_col = Color(1.0, 0.26, 0.16)
	elif "laat" in sl:
		dash_col = Color(0.95, 0.84, 0.72)
	elif "snowspeeder" in sl or "vwing_airspeeder" in sl:
		dash_col = Color(1.0, 0.42, 0.34)
	elif sl == "n1" or "naboo" in sl:
		dash_col = Color(0.56, 0.84, 1.0)
	elif "tie" in sl or "lambda" in sl or "sentinel" in sl:
		dash_col = Color(0.96, 0.44, 0.24)
	_vr_dash_light = OmniLight3D.new()
	_vr_dash_light.light_color = dash_col
	_vr_dash_light.light_energy = 0.80
	_vr_dash_light.omni_range = 3.2
	_vr_dash_light.shadow_enabled = false
	_vr_dash_light.light_volumetric_fog_energy = 0.0
	_vr_dash_light.position = cockpit_eye + Vector3(0.0, 0.12, -0.36)
	add_child(_vr_dash_light)

	_vr_muzzle_light = OmniLight3D.new()
	_vr_muzzle_light.light_color = _vr_muzzle_col
	_vr_muzzle_light.light_energy = 0.0
	_vr_muzzle_light.omni_range = 4.6
	_vr_muzzle_light.shadow_enabled = false
	_vr_muzzle_light.light_volumetric_fog_energy = 0.0
	_vr_muzzle_light.position = cockpit_eye + Vector3(0.0, 0.24, -1.45)
	add_child(_vr_muzzle_light)

	_vr_alert_light = OmniLight3D.new()
	_vr_alert_light.light_color = _vr_alert_col
	_vr_alert_light.light_energy = 0.0
	_vr_alert_light.omni_range = 3.4
	_vr_alert_light.shadow_enabled = false
	_vr_alert_light.light_volumetric_fog_energy = 0.0
	_vr_alert_light.position = cockpit_eye + Vector3(0.0, 0.20, -0.18)
	add_child(_vr_alert_light)

func trigger_muzzle_flash(col: Color) -> void:
	_vr_muzzle_col = col
	_vr_muzzle_flash = 1.0

func trigger_damage_flash(col: Color) -> void:
	_vr_alert_col = col
	_vr_alert_flash = 1.0

func set_xr_camera_active(on: bool) -> void:
	if xr_cam != null:
		xr_cam.current = on

func _make_holo_mat(col: Color, energy: float = 2.6) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	m.albedo_color = col
	m.emission_enabled = true
	m.emission = Color(col.r, col.g, col.b)
	m.emission_energy_multiplier = energy
	return m

func _build_holo_hud() -> void:
	_holo_root = Node3D.new()
	_holo_root.name = "HoloCockpitHud"
	_holo_root.position = cockpit_eye + Vector3(0.0, 0.0, -1.32)
	add_child(_holo_root)

	_bore_mat = _make_holo_mat(Color(accent_col.r, accent_col.g, accent_col.b, 0.78), 2.8)

	var ring := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = 0.048
	tm.outer_radius = 0.053
	tm.rings = 32
	tm.ring_segments = 8
	ring.mesh = tm
	ring.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	ring.material_override = _bore_mat
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_holo_root.add_child(ring)

	for i in range(4):
		var tick := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.032, 0.0045, 0.002) if i < 2 else Vector3(0.0045, 0.032, 0.002)
		tick.mesh = bm
		var off: float = 0.072 if (i % 2 == 0) else -0.072
		tick.position = Vector3(off, 0.0, 0.0) if i < 2 else Vector3(0.0, off, 0.0)
		tick.material_override = _bore_mat
		tick.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_holo_root.add_child(tick)

	# 8 Shield segments (outer left) & 6 Hull segments (inner left)
	_build_arc(_shield_segs, -1.0, 0.258, 8, Color(0.32, 0.90, 1.0, 0.78), 0.011, 0.031)
	_build_arc(_hull_segs, -1.0, 0.232, 6, Color(0.24, 0.94, 0.50, 0.76), 0.0085, 0.034)

	# 8 Speed segments (outer right) & 6 Heat segments (inner right)
	_build_arc(_speed_segs, 1.0, 0.258, 8, Color(0.45, 0.92, 1.0, 0.78), 0.011, 0.031)
	_build_arc(_heat_segs, 1.0, 0.232, 6, Color(1.0, 0.62, 0.22, 0.76), 0.0085, 0.034)

	# World-projected 3D target lead diamond floating at 3.4m stereo depth
	_lead_marker = Node3D.new()
	_lead_marker.visible = false
	_lead_mat = _make_holo_mat(Color(1.0, 0.86, 0.30, 0.85), 3.0)
	for i in range(4):
		var edge := MeshInstance3D.new()
		var eb := BoxMesh.new()
		eb.size = Vector3(0.085, 0.010, 0.004)
		edge.mesh = eb
		var a: float = float(i) * PI * 0.5 + PI * 0.25
		edge.position = Vector3(cos(a) * 0.044, sin(a) * 0.044, 0.0)
		edge.rotation.z = a + PI * 0.5
		edge.material_override = _lead_mat
		edge.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_lead_marker.add_child(edge)
	add_child(_lead_marker)

	# Subtle diegetic 3D altitude/phase telemetry tucked below right holo arc
	_alt_label = Label3D.new()
	_alt_label.position = Vector3(0.28, -0.175, 0.0)
	_alt_label.pixel_size = 0.0012
	_alt_label.font_size = 24
	_alt_label.modulate = Color(0.68, 0.94, 1.0, 0.92)
	_alt_label.outline_modulate = Color(0.01, 0.04, 0.10, 0.85)
	_alt_label.outline_size = 4
	_alt_label.text = ""
	_alt_label.no_depth_test = true
	_holo_root.add_child(_alt_label)

func _build_arc(out_arr: Array[StandardMaterial3D], side: float, radius: float, segs: int, col: Color, sw: float, sh: float) -> void:
	var span: float = 0.92
	for i in range(segs):
		var u: float = float(i) / float(maxi(1, segs - 1))
		var ang: float = lerpf(-span * 0.5, span * 0.5, u)
		var bit := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(sw, sh, 0.002)
		bit.mesh = bm
		bit.position = Vector3(side * cos(ang) * radius, sin(ang) * radius, 0.0)
		bit.rotation.z = side * ang
		var sm := _make_holo_mat(col, 2.5)
		bit.material_override = sm
		bit.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_holo_root.add_child(bit)
		out_arr.append(sm)

func _build_3d_radar() -> void:
	_radar_root = Node3D.new()
	_radar_root.name = "HoloRadarDish"
	_radar_root.position = cockpit_eye + Vector3(0.0, -0.22, -0.58)
	_radar_root.rotation_degrees = Vector3(14.0, 0.0, 0.0)
	add_child(_radar_root)

	var dish_r: float = 0.088
	var rim_mat := _make_holo_mat(Color(accent_col.r, accent_col.g, accent_col.b, 0.65), 2.2)

	for rr in [dish_r, dish_r * 0.58]:
		var ring := MeshInstance3D.new()
		var tm := TorusMesh.new()
		tm.inner_radius = rr - 0.0018
		tm.outer_radius = rr + 0.0018
		tm.rings = 32
		tm.ring_segments = 6
		ring.mesh = tm
		ring.material_override = rim_mat
		ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_radar_root.add_child(ring)

	for i in range(2):
		var cross := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(dish_r * 2.0, 0.0012, 0.0018) if i == 0 else Vector3(0.0018, 0.0012, dish_r * 2.0)
		cross.mesh = bm
		cross.material_override = rim_mat
		cross.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_radar_root.add_child(cross)

	# Player center marker
	var center_dot := MeshInstance3D.new()
	var cb := BoxMesh.new()
	cb.size = Vector3(0.006, 0.004, 0.009)
	center_dot.mesh = cb
	center_dot.material_override = _make_holo_mat(Color(1.0, 1.0, 1.0, 0.90), 2.6)
	center_dot.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_radar_root.add_child(center_dot)

	# Pool of 18 real 3D holographic radar blips
	var sphere_m := SphereMesh.new()
	sphere_m.radius = 0.0042
	sphere_m.height = 0.0084
	sphere_m.radial_segments = 8
	sphere_m.rings = 6

	var cap_m := BoxMesh.new()
	cap_m.size = Vector3(0.008, 0.008, 0.008)

	var mat_enemy := _make_holo_mat(Color(1.0, 0.28, 0.24, 0.90), 3.0)
	var mat_ally := _make_holo_mat(Color(0.32, 0.88, 1.0, 0.86), 2.6)
	var mat_cap := _make_holo_mat(Color(1.0, 0.85, 0.28, 0.92), 3.2)

	for _i in range(18):
		var b := MeshInstance3D.new()
		b.mesh = sphere_m
		b.material_override = mat_enemy
		b.visible = false
		b.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_radar_root.add_child(b)
		_radar_blips.append({"node": b, "s_mesh": sphere_m, "c_mesh": cap_m, "me": mat_enemy, "ma": mat_ally, "mc": mat_cap})

func _poll_xr_controllers(delta: float) -> void:
	if not VRManager.vr_active:
		return
	var l_stick: Vector2 = Vector2.ZERO
	var r_stick: Vector2 = Vector2.ZERO
	var fire_on: bool = false
	var l_grip: bool = false
	var r_grip: bool = false
	var link_b: bool = false
	var menu_b: bool = false

	if left_ctrl != null and left_ctrl.get_has_tracking_data():
		l_stick = left_ctrl.get_vector2(&"primary")
		l_grip = left_ctrl.get_float(&"grip") > 0.5 or left_ctrl.is_button_pressed(&"ax_button")
		menu_b = left_ctrl.is_button_pressed(&"by_button")
		if left_ctrl.get_float(&"trigger") > 0.45:
			fire_on = true

	if right_ctrl != null and right_ctrl.get_has_tracking_data():
		r_stick = right_ctrl.get_vector2(&"primary")
		if right_ctrl.get_float(&"trigger") > 0.35:
			fire_on = true
		r_grip = right_ctrl.get_float(&"grip") > 0.5 or right_ctrl.is_button_pressed(&"ax_button")
		link_b = right_ctrl.is_button_pressed(&"primary_click")

	# 90ms chord: Left Grip = Slot 0, Both Grips = Slot 1, Right Grip = Slot 2
	var s0_ev: bool = false
	var s1_ev: bool = false
	var s2_ev: bool = false
	if l_grip and r_grip:
		if not _grip_chord_consumed:
			s1_ev = true
			_grip_chord_slot = -1
			_grip_chord_timer = 0.0
			_grip_chord_consumed = true
	else:
		var lg_just: bool = l_grip and not _prev_lgrip
		var rg_just: bool = r_grip and not _prev_rgrip
		if not _grip_chord_consumed:
			if lg_just and not r_grip:
				_grip_chord_slot = 0
				_grip_chord_timer = VR_CHORD_WINDOW
			elif rg_just and not l_grip:
				_grip_chord_slot = 2
				_grip_chord_timer = VR_CHORD_WINDOW
		if _grip_chord_slot != -1:
			_grip_chord_timer -= delta
			var still_held: bool = l_grip if _grip_chord_slot == 0 else r_grip
			if _grip_chord_timer <= 0.0 or not still_held:
				if _grip_chord_slot == 0:
					s0_ev = true
				elif _grip_chord_slot == 2:
					s2_ev = true
				_grip_chord_slot = -1
				_grip_chord_timer = 0.0
		if not l_grip and not r_grip:
			_grip_chord_consumed = false

	if VRManager.vr_swap_sticks:
		VRManager.ctrl_roll = -r_stick.x if absf(r_stick.x) > 0.14 else 0.0
		VRManager.ctrl_throttle_delta = r_stick.y if absf(r_stick.y) > 0.16 else 0.0
		VRManager.ctrl_yaw = -l_stick.x if absf(l_stick.x) > 0.14 else 0.0
		VRManager.ctrl_pitch = -l_stick.y if absf(l_stick.y) > 0.14 else 0.0
	else:
		VRManager.ctrl_roll = -l_stick.x if absf(l_stick.x) > 0.14 else 0.0
		VRManager.ctrl_throttle_delta = l_stick.y if absf(l_stick.y) > 0.16 else 0.0
		VRManager.ctrl_yaw = -r_stick.x if absf(r_stick.x) > 0.14 else 0.0
		VRManager.ctrl_pitch = -r_stick.y if absf(r_stick.y) > 0.14 else 0.0
	VRManager.ctrl_fire = fire_on
	VRManager.ctrl_slot0_pressed = s0_ev
	VRManager.ctrl_slot1_pressed = s1_ev
	VRManager.ctrl_slot2_pressed = s2_ev
	VRManager.ctrl_boost_pressed = false
	VRManager.ctrl_torpedo_pressed = false
	VRManager.ctrl_repair_pressed = false
	VRManager.ctrl_link_pressed = link_b and not _prev_link
	VRManager.ctrl_menu_pressed = menu_b and not _prev_menu

	_prev_lgrip = l_grip
	_prev_rgrip = r_grip
	_prev_link = link_b
	_prev_menu = menu_b

func _process(delta: float) -> void:
	_poll_xr_controllers(delta)
	if _vr_muzzle_flash > 0.001:
		_vr_muzzle_flash = maxf(0.0, _vr_muzzle_flash - delta * 8.5)
	if _vr_alert_flash > 0.001:
		_vr_alert_flash *= exp(-4.4 * delta)
		if _vr_alert_flash < 0.001:
			_vr_alert_flash = 0.0
	var vr_a_rate: float = 22.0 if _vr_alert_flash > _vr_alert_smooth else 5.5
	_vr_alert_smooth = lerpf(_vr_alert_smooth, _vr_alert_flash, 1.0 - exp(-vr_a_rate * delta))
	var flash_mul: float = 0.28 if VRManager.vr_reduce_flashes else 1.0
	if _vr_muzzle_light != null:
		_vr_muzzle_light.light_color = _vr_muzzle_col
		_vr_muzzle_light.light_energy = _vr_muzzle_flash * 7.0 * flash_mul
	if _vr_alert_light != null:
		_vr_alert_light.light_color = _vr_alert_col
		_vr_alert_light.light_energy = _vr_alert_smooth * 3.8 * flash_mul

func _update_arc(arr: Array[StandardMaterial3D], frac: float, lit_col: Color, dim_col: Color, lit_e: float) -> void:
	var n: int = arr.size()
	var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(n))
	for i in range(n):
		var sm: StandardMaterial3D = arr[i]
		if i < lit_n:
			sm.albedo_color = lit_col
			sm.emission = Color(lit_col.r, lit_col.g, lit_col.b)
			sm.emission_energy_multiplier = lit_e
		else:
			sm.albedo_color = dim_col
			sm.emission = Color(dim_col.r, dim_col.g, dim_col.b)
			sm.emission_energy_multiplier = 0.45

func update_telemetry(player: Node3D, contacts: Array, hull_f: float, shield_f: float, speed_f: float, heat_f: float, overheated: bool, boosting: bool, lead_info: Dictionary, lock_progress: float, alt_text: String) -> void:
	if player == null or not is_instance_valid(player):
		return

	var hc: bool = VRManager.vr_hud_high_contrast
	var e_mul: float = 1.45 if hc else 1.0
	var sh_col := (Color(0.20, 0.96, 1.0, 0.96) if hc else (Color(0.26, 0.62, 0.85, 0.72) if shield_f < 0.2 else Color(0.36, 0.92, 1.0, 0.84)))
	var hull_col := (Color(1.0, 0.92, 0.22, 0.96) if (hc and hull_f > 0.35) else (Color(0.22, 0.94, 0.48, 0.84) if hull_f > 0.5 else (Color(1.0, 0.72, 0.22, 0.84) if hull_f > 0.25 else Color(1.0, 0.24, 0.22, 0.94))))
	var spd_col := Color(0.98, 1.0, 1.0, 0.98) if (boosting or hc) else Color(0.46, 0.91, 1.0, 0.84)
	var heat_col := Color(1.0, 0.22, 0.18, 0.96) if overheated else (Color(1.0, 0.72, 0.16, 0.94) if (heat_f > 0.65 or hc) else Color(0.35, 0.86, 1.0, 0.82))
	var dim := Color(0.24, 0.58, 0.72, 0.26 if hc else 0.18)

	_update_arc(_shield_segs, shield_f, sh_col, dim, 2.8 * e_mul)
	_update_arc(_hull_segs, hull_f, hull_col, dim, 2.7 * e_mul)
	_update_arc(_speed_segs, speed_f, spd_col, dim, (3.0 if boosting else 2.6) * e_mul)
	_update_arc(_heat_segs, heat_f, heat_col, dim, (3.0 if overheated else 2.6) * e_mul)

	var on_tgt: bool = false
	if not lead_info.is_empty():
		var lpt: Vector3 = lead_info["point"]
		var rel_local: Vector3 = player.global_transform.basis.inverse() * (lpt - player.global_position)
		if rel_local.z < -2.0:
			on_tgt = float(lead_info.get("angle", 1.0)) < 0.085
			_lead_marker.visible = true
			_lead_marker.position = cockpit_eye + rel_local.normalized() * 3.4
			_lead_marker.scale = Vector3.ONE * (1.0 if lock_progress >= 1.0 else (1.38 - lock_progress * 0.38))
			var lc := Color(1.0, 0.32, 0.24, 0.92) if lock_progress >= 1.0 else Color(1.0, 0.86, 0.30, 0.84)
			_lead_mat.albedo_color = lc
			_lead_mat.emission = Color(lc.r, lc.g, lc.b)
		else:
			_lead_marker.visible = false
	else:
		_lead_marker.visible = false

	var bc := Color(1.0, 0.52, 0.26, 0.92) if on_tgt else Color(accent_col.r, accent_col.g, accent_col.b, 0.78)
	_bore_mat.albedo_color = bc
	_bore_mat.emission = Color(bc.r, bc.g, bc.b)

	if _alt_label != null:
		_alt_label.text = alt_text
		_alt_label.visible = not alt_text.is_empty()

	# Update 3D holographic radar blips in heading-relative local space
	var ppos: Vector3 = player.global_position
	var pfwd: Vector3 = -player.global_transform.basis.z
	var pright: Vector3 = player.global_transform.basis.x
	var pup: Vector3 = player.global_transform.basis.y
	var dish_r: float = 0.084
	var idx: int = 0
	for c in contacts:
		if idx >= _radar_blips.size():
			break
		if not (c is Dictionary):
			continue
		var n: Node3D = c.get("node", null)
		if n == null or not is_instance_valid(n):
			continue
		if n.get("alive") != null and not bool(n.get("alive")):
			continue
		var rel: Vector3 = n.global_position - ppos
		var nx: float = rel.dot(pright) / 1450.0
		var nz: float = -rel.dot(pfwd) / 1450.0
		var ny: float = clampf(rel.dot(pup) / 900.0, -0.45, 0.45)
		var mag: float = sqrt(nx * nx + nz * nz)
		if mag > 0.88:
			nx = nx / mag * 0.88
			nz = nz / mag * 0.88
		var bd: Dictionary = _radar_blips[idx]
		var bnode: MeshInstance3D = bd["node"]
		var team: String = str(c.get("team", "enemy"))
		if team == "capital":
			bnode.mesh = bd["c_mesh"]
			bnode.material_override = bd["mc"]
			bnode.rotation_degrees = Vector3(0.0, 45.0, 0.0)
		elif team == "enemy":
			bnode.mesh = bd["s_mesh"]
			bnode.material_override = bd["me"]
			bnode.rotation_degrees = Vector3.ZERO
		else:
			bnode.mesh = bd["s_mesh"]
			bnode.material_override = bd["ma"]
			bnode.rotation_degrees = Vector3.ZERO
		bnode.position = Vector3(nx * dish_r, ny * dish_r * 0.55, nz * dish_r)
		bnode.visible = true
		idx += 1

	while idx < _radar_blips.size():
		var bd2: Dictionary = _radar_blips[idx]
		(bd2["node"] as MeshInstance3D).visible = false
		idx += 1
