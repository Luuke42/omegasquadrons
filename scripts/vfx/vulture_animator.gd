class_name VultureAnimator
extends RefCounted

# Canonical Episode I & III Vulture Droid & Hyena Droid Bomber transformation, 4-legged walking gait & crimson eye glow.
# Operates directly in raw vulture.glb / hyena.glb Godot coordinates (+Z front nose/face/claw prongs,
# -Z rear engines, +Y up) before ShipCatalog's rot_y=180 wrapper.
# Caches orthonormalized rest rotations & scales separately -> ZERO Basis normalization errors.
# Strictly 7-bit ASCII.

var _body: Node3D = null
var _neck: Node3D = null
var _head: Node3D = null
var _leg_fl: Node3D = null
var _leg_fr: Node3D = null
var _leg_rl: Node3D = null
var _leg_rr: Node3D = null
var _wing_l: Node3D = null
var _wing_r: Node3D = null
var _is_hyena: bool = false
var _is_tie_droid: bool = false

var _rest_pos: Dictionary = {}
var _rest_rot: Dictionary = {}
var _rest_scale: Dictionary = {}

var _eye_mat: StandardMaterial3D = null
var _eye_nodes: Array[MeshInstance3D] = []
var _alert_t: float = 0.0
var _last_u: float = 0.0

func _init(model_root: Node3D) -> void:
	if model_root == null:
		return
	_body = _find_sub(model_root, "VultureFuselage")
	if _body != null:
		_is_hyena = false
		_is_tie_droid = false
		_neck = _find_sub(model_root, "VultureNeck")
		_head = _find_sub(model_root, "VultureHead")
		_leg_fl = _find_sub(model_root, "VultureLegFL")
		_leg_fr = _find_sub(model_root, "VultureLegFR")
		_leg_rl = _find_sub(model_root, "VultureLegRL")
		_leg_rr = _find_sub(model_root, "VultureLegRR")
	else:
		_body = _find_sub(model_root, "HyenaFuselage")
		if _body != null:
			_is_hyena = true
			_is_tie_droid = false
			_neck = _find_sub(model_root, "HyenaNeck")
			_head = _find_sub(model_root, "HyenaHead")
			_leg_fl = _find_sub(model_root, "HyenaLegFL")
			_leg_fr = _find_sub(model_root, "HyenaLegFR")
			_leg_rl = _find_sub(model_root, "HyenaLegRL")
			_leg_rr = _find_sub(model_root, "HyenaLegRR")
		else:
			_body = _find_sub(model_root, "Pod_Body")
			if _body != null:
				_is_hyena = false
				_is_tie_droid = true
				_head = _find_sub(model_root, "Pod_Eye")
				_wing_l = _find_sub(model_root, "Wing_Left_Pivot")
				_wing_r = _find_sub(model_root, "Wing_Right_Pivot")
	for n in [_body, _neck, _head, _leg_fl, _leg_fr, _leg_rl, _leg_rr, _wing_l, _wing_r]:
		if n != null:
			_rest_pos[n] = n.position
			_rest_rot[n] = n.basis.orthonormalized()
			_rest_scale[n] = n.basis.get_scale()
	if not _is_tie_droid:
		_attach_eye_glow()

func is_valid() -> bool:
	if _is_tie_droid:
		return _body != null and _wing_l != null and _wing_r != null
	return _body != null and _leg_fl != null and _leg_fr != null and _leg_rl != null and _leg_rr != null

func is_hyena() -> bool:
	return _is_hyena

func is_tie_droid() -> bool:
	return _is_tie_droid

func _find_sub(node: Node, name_sub: String) -> Node3D:
	if node is Node3D and name_sub in node.name:
		return node as Node3D
	for ch in node.get_children():
		var found := _find_sub(ch, name_sub)
		if found != null:
			return found
	return null

func _attach_eye_glow() -> void:
	if _head == null or not is_instance_valid(_head):
		return
	if _head.find_child("VultureEyeVisorL", false, false) != null:
		var ex_l := _head.find_child("VultureEyeVisorL", false, false) as MeshInstance3D
		if ex_l != null and ex_l.material_override is StandardMaterial3D:
			_eye_mat = ex_l.material_override as StandardMaterial3D
		return

	_eye_mat = StandardMaterial3D.new()
	_eye_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_eye_mat.albedo_color = Color(1.0, 0.16, 0.10)
	_eye_mat.emission_enabled = true
	_eye_mat.emission = Color(1.0, 0.08, 0.05)
	_eye_mat.emission_energy_multiplier = 2.6

	# Twin recessed crimson photoreceptor slit bars aligned directly on droid head snout face.
	# VultureHead: Blender-verified eye vertices at local (+-0.122, +0.274, +0.521), sloping along nose.
	# HyenaHead: Blender-verified carved twin slits at local (+-0.085, +0.595, +0.475), 22.5 deg slope.
	for side_i in [-1.0, 1.0]:
		var sx := float(side_i)
		var bar := MeshInstance3D.new()
		bar.name = "VultureEyeVisorL" if sx < 0.0 else "VultureEyeVisorR"
		var bm := BoxMesh.new()
		if _is_hyena:
			bm.size = Vector3(0.072, 0.046, 0.72)
		else:
			bm.size = Vector3(0.042, 0.036, 0.36)
		bar.mesh = bm
		bar.material_override = _eye_mat
		bar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if _is_hyena:
			bar.position = Vector3(sx * 0.085, 0.595, 0.475)
			bar.rotation_degrees = Vector3(22.5, 0.0, 0.0)
		else:
			bar.position = Vector3(sx * 0.122, 0.272, 0.56)
			bar.rotation_degrees = Vector3(17.0, sx * 4.5, sx * -10.0)
		_head.add_child(bar)
		_eye_nodes.append(bar)

func set_alert_glow(alert_t: float) -> void:
	_alert_t = clampf(alert_t, 0.0, 1.0)
	_refresh_eye_material(0.0)

func _refresh_eye_material(anim_t: float) -> void:
	if _eye_mat == null:
		return
	var idle_pulse := 2.35 + 0.55 * sin(anim_t * 3.4)
	var flight_e := 1.25
	var base_e := lerpf(flight_e, idle_pulse, _last_u)
	var alert_e := 6.5
	var final_e := lerpf(base_e, alert_e, _alert_t)
	_eye_mat.emission_energy_multiplier = final_e
	var hot_col := Color(1.0, 0.14, 0.08).lerp(Color(1.0, 0.42, 0.20), _alert_t * 0.72)
	_eye_mat.albedo_color = hot_col
	_eye_mat.emission = Color(1.0, 0.06, 0.04).lerp(Color(1.0, 0.18, 0.08), _alert_t)

func _apply_node_pose(
	n: Node3D,
	deg_euler: Vector3,
	u: float,
	pos_offset: Vector3 = Vector3.ZERO,
	scale_override: Vector3 = Vector3(-1.0, -1.0, -1.0)
) -> void:
	if n == null or not is_instance_valid(n):
		return
	var rb_rot: Basis = _rest_rot.get(n, Basis.IDENTITY)
	var rs: Vector3 = _rest_scale.get(n, Vector3.ONE)
	if scale_override.x >= 0.0:
		rs = rs.lerp(scale_override, u)
	var rp: Vector3 = _rest_pos.get(n, Vector3.ZERO)
	var target_rot := (
		rb_rot * Basis.from_euler(Vector3(deg_to_rad(deg_euler.x), deg_to_rad(deg_euler.y), deg_to_rad(deg_euler.z)))
	).orthonormalized()
	var blended_rot := rb_rot.slerp(target_rot, u).orthonormalized()
	n.basis = blended_rot.scaled_local(rs)
	n.position = rp + pos_offset * u

func _apply_leg_pose(
	n: Node3D,
	pitch_x_deg: float,
	splay_z_deg: float,
	yaw_y_deg: float,
	u: float,
	pos_offset: Vector3 = Vector3.ZERO
) -> void:
	if n == null or not is_instance_valid(n):
		return
	var rb_rot: Basis = _rest_rot.get(n, Basis.IDENTITY)
	var rs: Vector3 = _rest_scale.get(n, Vector3.ONE)
	var rp: Vector3 = _rest_pos.get(n, Vector3.ZERO)
	# Pitch long 4.2m claw prong downward around +X FIRST, then splay outward around +Z, then toe yaw around +Y.
	var r_pitch := Basis(Vector3.RIGHT, deg_to_rad(pitch_x_deg))
	var r_splay := Basis(Vector3.BACK, deg_to_rad(splay_z_deg))
	var r_yaw := Basis(Vector3.UP, deg_to_rad(yaw_y_deg))
	var target_rot := (rb_rot * r_yaw * r_splay * r_pitch).orthonormalized()
	var blended_rot := rb_rot.slerp(target_rot, u).orthonormalized()
	n.basis = blended_rot.scaled_local(rs)
	n.position = rp + pos_offset * u

func _apply_tie_droid_wing(n: Node3D, pitch_x_deg: float, extra_cant_z_deg: float, u: float) -> void:
	if n == null or not is_instance_valid(n):
		return
	var rb_rot: Basis = _rest_rot.get(n, Basis.IDENTITY)
	var rs: Vector3 = _rest_scale.get(n, Vector3.ONE)
	var rp: Vector3 = _rest_pos.get(n, Vector3.ZERO)
	# Outer splay around Z wraps the baked 16-deg A-frame cant; inner pitch around local X swings the solar wing downward!
	var r_splay := Basis(Vector3.BACK, deg_to_rad(extra_cant_z_deg))
	var r_pitch := Basis(Vector3.RIGHT, deg_to_rad(pitch_x_deg))
	var target_rot := (r_splay * rb_rot * r_pitch).orthonormalized()
	var blended_rot := rb_rot.slerp(target_rot, u).orthonormalized()
	n.basis = blended_rot.scaled_local(rs)
	n.position = rp

func apply_pose(walker_blend: float, anim_t: float, walk_speed: float = 0.0, head_yaw_override: float = NAN, gait_phase_override: float = NAN) -> void:
	if not is_valid():
		return
	var raw_u: float = clampf(walker_blend, 0.0, 1.0)
	var u: float = raw_u * raw_u * (3.0 - 2.0 * raw_u)
	_last_u = u

	var gait_a: float = 0.0
	var lift_a: float = 0.0
	var lift_b: float = 0.0
	var stride_k: float = clampf(walk_speed / 1.8, 0.0, 1.0)
	if walk_speed > 0.01:
		var ph: float = (anim_t * walk_speed) if is_nan(gait_phase_override) else gait_phase_override
		if _is_hyena:
			gait_a = sin(ph) * 9.5 * stride_k
			lift_a = maxf(0.0, cos(ph)) * 0.28 * stride_k
			lift_b = maxf(0.0, -cos(ph)) * 0.28 * stride_k
		else:
			gait_a = sin(ph) * 11.0 * stride_k
			lift_a = maxf(0.0, cos(ph)) * 0.22 * stride_k
			lift_b = maxf(0.0, -cos(ph)) * 0.22 * stride_k
	var gait_b: float = -gait_a

	if _is_tie_droid:
		# Imperial TIE/D Automated Droid Starfighter standing & alternating mechanical walking gait:
		# Movable wing servos pitch twin solar wings ~88 deg downward around local +X while preserving
		# the iconic 16-deg outward A-frame cant (/ \) baked into Wing_Left_Pivot / Wing_Right_Pivot!
		var swing_l: float = 0.0
		var swing_r: float = 0.0
		var splay_l: float = 0.0
		var splay_r: float = 0.0
		var body_pitch: float = 0.0
		var body_roll: float = 0.0
		var body_yaw: float = 0.0
		var td_bob_y: float = 0.035 * sin(anim_t * 1.65)
		if walk_speed > 0.01:
			var tph: float = (anim_t * walk_speed) if is_nan(gait_phase_override) else gait_phase_override
			swing_l = sin(tph) * 13.5 * stride_k
			swing_r = -swing_l
			splay_l = maxf(0.0, cos(tph)) * 6.5 * stride_k
			splay_r = maxf(0.0, -cos(tph)) * 6.5 * stride_k
			body_roll = -sin(tph) * 3.8 * stride_k
			body_pitch = cos(tph * 2.0) * 2.2 * stride_k
			body_yaw = sin(tph) * 3.2 * stride_k
			td_bob_y = lerpf(td_bob_y, 0.08 * absf(sin(tph)), stride_k)
		_apply_tie_droid_wing(_wing_l, -88.0 + swing_l, -splay_l, u)
		_apply_tie_droid_wing(_wing_r, -88.0 + swing_r,  splay_r, u)
		_apply_node_pose(_body, Vector3(-2.0 + body_pitch, body_yaw, -body_roll), u, Vector3(0.0, td_bob_y, 0.0))
		var td_eye_y: float = sin(anim_t * 0.92) * 24.0 if is_nan(head_yaw_override) else clampf(head_yaw_override, -52.0, 52.0)
		_apply_node_pose(_head, Vector3(-2.0, td_eye_y, 0.0), u, Vector3.ZERO)
		return

	if _is_hyena:
		# Canonical Clone Wars Hyena Droid Bomber heavy 4-legged walker stance:
		# 5.18m twin split-wing struts scissor-fold symmetrically (+66 deg forward / +114 deg rear)
		# so all 4 armored claw prongs plant cleanly on flat deck y=0 with wide splayed bomber footing.
		_apply_leg_pose(_leg_fl, 66.0 + gait_a, -11.5, -4.0, u, Vector3(-0.08, lift_a, 0.08))
		_apply_leg_pose(_leg_fr, 66.0 + gait_b,  11.5,  4.0, u, Vector3( 0.08, lift_b, 0.08))
		_apply_leg_pose(_leg_rl, 114.0 + gait_b * 0.82, -13.5,  4.0, u, Vector3(-0.05, lift_b, -0.08))
		_apply_leg_pose(_leg_rr, 114.0 + gait_a * 0.82,  13.5, -4.0, u, Vector3( 0.05, lift_a, -0.08))

		var h_idle_bob: float = 0.035 * sin(anim_t * 1.55)
		var h_bob_y: float = h_idle_bob
		if walk_speed > 0.01:
			var h_bob_ph: float = (anim_t * maxf(1.1, walk_speed)) if is_nan(gait_phase_override) else gait_phase_override
			h_bob_y = lerpf(h_idle_bob, 0.08 * absf(sin(h_bob_ph)), stride_k)
		_apply_node_pose(_body, Vector3(3.5, 0.0, 0.0), u, Vector3(0.0, 0.06 + h_bob_y, 0.0))

		# Starboard hydraulic neck telescopes cleanly out of dual-hull bomber fuselage socket.
		_apply_node_pose(_neck, Vector3(28.0, 0.0, 0.0), u, Vector3(0.0, 0.10 + h_bob_y * 0.6, 0.22), Vector3(1.10, 1.18, 1.10))

		var h_scan_y: float = sin(anim_t * 0.95) * 26.0 if is_nan(head_yaw_override) else clampf(head_yaw_override, -56.0, 56.0)
		var h_scan_x: float = 32.0 + sin(anim_t * 1.35) * 4.0
		_apply_node_pose(_head, Vector3(h_scan_x, h_scan_y, 0.0), u, Vector3(0.0, 1.16 + h_bob_y * 0.8, 0.78))
	else:
		# Canonical Episode I / III Vulture Droid 4-legged walker stance:
		# All 4 long 4.2m dark-claw prongs rotate downward to touch the deck evenly (FL/FR angled forward
		# at +68 deg, RL/RR angled backward at +112 deg, forming the iconic crossed upper scissor-X and
		# wide splayed menacing insectoid stance).
		_apply_leg_pose(_leg_fl, 68.0 + gait_a, -10.5, -4.0, u, Vector3(-0.06, lift_a, 0.06))
		_apply_leg_pose(_leg_fr, 68.0 + gait_b,  10.5,  4.0, u, Vector3( 0.06, lift_b, 0.06))
		_apply_leg_pose(_leg_rl, 112.0 + gait_b * 0.85, -12.5,  4.0, u, Vector3(-0.04, lift_b, -0.06))
		_apply_leg_pose(_leg_rr, 112.0 + gait_a * 0.85,  12.5, -4.0, u, Vector3( 0.04, lift_a, -0.06))

		var idle_bob: float = 0.04 * sin(anim_t * 1.8)
		var bob_y: float = idle_bob
		if walk_speed > 0.01:
			var bob_ph: float = (anim_t * maxf(1.2, walk_speed)) if is_nan(gait_phase_override) else gait_phase_override
			bob_y = lerpf(idle_bob, 0.09 * absf(sin(bob_ph)), stride_k)
		_apply_node_pose(_body, Vector3(4.0, 0.0, 0.0), u, Vector3(0.0, 0.08 + bob_y, 0.0))

		# Hydraulic neck telescopes out of rear fuselage socket, leaning forward into head base.
		_apply_node_pose(_neck, Vector3(28.0, 0.0, 0.0), u, Vector3(0.0, 0.14 + bob_y * 0.6, 0.30), Vector3(1.05, 1.52, 1.05))

		var scan_y: float = sin(anim_t * 1.05) * 28.0 if is_nan(head_yaw_override) else clampf(head_yaw_override, -58.0, 58.0)
		var scan_x: float = 32.0 + sin(anim_t * 1.45) * 4.5
		_apply_node_pose(_head, Vector3(scan_x, scan_y, 0.0), u, Vector3(0.0, 1.22 + bob_y * 0.8, 0.98))

	_refresh_eye_material(anim_t)
