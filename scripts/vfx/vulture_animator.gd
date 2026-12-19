class_name VultureAnimator
extends RefCounted

# Smooth Episode I & III Vulture Droid transformation & 4-legged walking gait controller.
# Drives VultureFuselage, VultureNeck, VultureHead, VultureLegFL/FR/RL/RR inside vulture.glb.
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

func _apply_node_pose(n: Node3D, deg_euler: Vector3, u: float, pos_offset: Vector3 = Vector3.ZERO, scale_override: Vector3 = Vector3(-1.0, -1.0, -1.0)) -> void:
	if n == null or not is_instance_valid(n):
		return
	var rb_rot: Basis = _rest_rot.get(n, Basis.IDENTITY)
	var rs: Vector3 = _rest_scale.get(n, Vector3.ONE)
	if scale_override.x >= 0.0:
		rs = rs.lerp(scale_override, u)
	var rp: Vector3 = _rest_pos.get(n, Vector3.ZERO)
	var target_rot := (rb_rot * Basis.from_euler(Vector3(deg_to_rad(deg_euler.x), deg_to_rad(deg_euler.y), deg_to_rad(deg_euler.z)))).orthonormalized()
	n.basis = rb_rot.slerp(target_rot, u).scaled_local(rs)
	n.position = rp + pos_offset * u

func apply_pose(walker_blend: float, anim_t: float, walk_speed: float = 0.0) -> void:
	if not is_valid():
		return
	var raw_u := clampf(walker_blend, 0.0, 1.0)
	var u := raw_u * raw_u * (3.0 - 2.0 * raw_u)
	var gait_a := 0.0
	if walk_speed > 0.01:
		gait_a = sin(anim_t * walk_speed) * 10.5
	var gait_b := -gait_a

	_apply_node_pose(_leg_fl, Vector3(-62.0 + gait_a, 10.0, 11.0), u)
	_apply_node_pose(_leg_fr, Vector3(-62.0 + gait_b, -10.0, -11.0), u)
	_apply_node_pose(_leg_rl, Vector3(40.0 + gait_b * 0.85, -10.0, 13.0), u)
	_apply_node_pose(_leg_rr, Vector3(40.0 + gait_a * 0.85, 10.0, -13.0), u)

	var bob_y := 0.10 * absf(sin(anim_t * maxf(1.2, walk_speed)))
	_apply_node_pose(_body, Vector3(16.0, 0.0, 0.0), u, Vector3(0.0, bob_y, 0.0))
	_apply_node_pose(_neck, Vector3(22.0, 0.0, 0.0), u, Vector3(0.0, 0.16, 0.04), Vector3(0.85, 1.05, 0.85))
	var scan_y := sin(anim_t * 1.05) * 28.0
	var scan_x := -8.0 + sin(anim_t * 1.45) * 4.5
	_apply_node_pose(_head, Vector3(scan_x, scan_y, 0.0), u, Vector3(0.0, 0.88, 0.30))
