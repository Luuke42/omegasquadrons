class_name VultureAnimator
extends RefCounted

# Canonical Episode I & III Vulture Droid transformation, 4-legged walking gait & crimson eye glow.
# Operates directly in raw vulture.glb Godot coordinates (+Z front nose/face/4.2m claw prongs,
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
	_neck = _find_sub(model_root, "VultureNeck")
	_head = _find_sub(model_root, "VultureHead")
	_leg_fl = _find_sub(model_root, "VultureLegFL")
	_leg_fr = _find_sub(model_root, "VultureLegFR")
	_leg_rl = _find_sub(model_root, "VultureLegRL")
	_leg_rr = _find_sub(model_root, "VultureLegRR")
	for n in [_body, _neck, _head, _leg_fl, _leg_fr, _leg_rl, _leg_rr]:
		if n != null:
			_rest_pos[n] = n.position
			_rest_rot[n] = n.basis.orthonormalized()
			_rest_scale[n] = n.basis.get_scale()
	_attach_eye_glow()

func is_valid() -> bool:
	return _body != null and _leg_fl != null and _leg_fr != null and _leg_rl != null and _leg_rr != null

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

	# Twin recessed crimson photoreceptor slit bars aligned directly on VultureHead snout face.
	# Blender-verified red emissive eye vertices sit at local (+-0.122, +0.274, +0.521), sloping
	# cleanly along the curved nose toward (+-0.132, +0.220, +0.76).
	for side_i in [-1.0, 1.0]:
		var sx := float(side_i)
		var bar := MeshInstance3D.new()
		bar.name = "VultureEyeVisorL" if sx < 0.0 else "VultureEyeVisorR"
		var bm := BoxMesh.new()
		bm.size = Vector3(0.042, 0.036, 0.36)
		bar.mesh = bm
		bar.material_override = _eye_mat
		bar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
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
		gait_a = sin(ph) * 11.0 * stride_k
		lift_a = maxf(0.0, cos(ph)) * 0.22 * stride_k
		lift_b = maxf(0.0, -cos(ph)) * 0.22 * stride_k
	var gait_b: float = -gait_a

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
