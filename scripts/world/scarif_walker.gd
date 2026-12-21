class_name GroundWalker
extends Node3D

# Articulated Imperial AT-ACT & AT-ST Ground Walker Controller (Order 42 port, v0.17.6).
# - AT-ACT: 14-bone GPU-skinned Skeleton3D (res://assets/fotg/atact.glb), strict 4-beat
#   sequential lateral gait (RL->FL->RR->FR) with exact 2-bone analytical leg IK,
#   lateral tripod weight shift, water-wake foam rings, twin chin-cannon tracking,
#   and 3 collapse choreographies (kneel, topple, side) resting cleanly on ground.
# - AT-ST: Hierarchical chicken-walker (res://assets/fotg/atst.glb) with alternating
#   stride, pelvis bob/sway, head tracking, twin chin blasters, and topple collapse.
# Strictly 7-bit ASCII.

signal destroyed(unit: Node3D, by_player: bool)

const ATACT_GLB := "res://assets/fotg/atact.glb"
const ATAT_GLB := "res://assets/fotg/atat_hoth_rigged.glb"
const ATST_GLB := "res://assets/fotg/atst.glb"

const ATAT_HALF_STRIDE_RAW: float = 5.0
const ATAT_STANCE_FRAC: float = 0.82
const ATAT_RAW_STRIDE_PER_CYCLE: float = (ATAT_HALF_STRIDE_RAW * 2.0) / ATAT_STANCE_FRAC
const ATAT_BEAT_STOMP_U: float = 0.22
const ATAT_REST_HEAD_PITCH: float = 1.32
const ATAT_LEG_BEAT_STARTS: Array[float] = [0.25, 0.75, 0.0, 0.5]
const ATAT_LEG_SPECS: Array = [
	{"name": "fl", "hx": 4.12, "hz": 9.35, "kdz": -0.17, "is_front": true, "is_left": true},
	{"name": "fr", "hx": -4.12, "hz": 9.35, "kdz": 1.80, "is_front": true, "is_left": false},
	{"name": "rl", "hx": 4.12, "hz": -9.35, "kdz": -1.77, "is_front": false, "is_left": true},
	{"name": "rr", "hx": -4.12, "hz": -9.35, "kdz": 0.22, "is_front": false, "is_left": false},
]

const WAKE_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 foam_col : source_color = vec3(0.88, 0.99, 1.0);
uniform float opacity = 0.62;
void fragment() {
	float r = UV.y;
	float ring = smoothstep(0.0, 0.26, r) * (1.0 - smoothstep(0.54, 1.0, r));
	float ripples = 0.68 + 0.32 * sin(r * 16.0 - TIME * 4.2 + UV.x * 12.56637);
	ALBEDO = foam_col;
	ALPHA = clamp(ring * ripples * opacity, 0.0, 0.85);
}
"""

var display_name: String = "AT-ACT WALKER"
var walker_kind: String = "atact"
var faction: String = "empire"
var hp: float = 480.0
var max_hp: float = 480.0
var hit_radius: float = 38.0
var alive: bool = true
var neutral_observer: bool = false
var velocity_world: Vector3 = Vector3.ZERO

var _center_h: float = 38.0
var _vfx: SpaceVFX = null
var _ground_fn: Callable = Callable()
var _water_y: float = -171.0
var _shield_active_fn: Callable = Callable()
var _target_pool: Array[Node3D] = []
var _player_ref: Node3D = null
var _snow_mode: bool = false
var _primary_ground_target: Vector3 = Vector3.ZERO
var _has_ground_target: bool = false

func _is_quadruped() -> bool:
	return walker_kind == "atact" or walker_kind == "atat"

func set_ground_bombard_target(world_pos: Vector3) -> void:
	_primary_ground_target = world_pos
	_has_ground_target = true

func get_leg_anchor_world() -> Vector3:
	return Vector3(_ground_pos.x, _ground_pos.y + (16.5 if walker_kind == "atat" else 22.0), _ground_pos.z)

func trigger_tow_cable_topple(by_player: bool = true) -> void:
	if not alive:
		return
	_collapse_style = "topple"
	if _vfx != null:
		_vfx.spawn_explosion(get_leg_anchor_world(), 3.6, Color(0.86, 0.94, 1.0), false)
	apply_hit(maxf(hp + 200.0, 9999.0), by_player)

var _rig_pivot: Node3D = null
var _model_root: Node3D = null
var _skel: Skeleton3D = null
var _b_body: int = -1
var _b_head: int = -1
var _rest_body_pos: Vector3 = Vector3(0.0, -2.0, 0.0)
var _rest_head_pos: Vector3 = Vector3(0.0, 1.2, 15.6)
var _leg_bones: Array[Dictionary] = []

var _atst_pelvis: Node3D = null
var _atst_head: Node3D = null
var _atst_leg_l: Node3D = null
var _atst_leg_r: Node3D = null
var _rest_pelvis_y: float = 0.0
var _rest_head_y: float = 5.75
var _rest_leg_l_y: float = 4.45
var _rest_leg_r_y: float = 4.45
var _atst_muzzles: Array[Node3D] = []

var _wake_rings: Array[MeshInstance3D] = []
var _wake_mats: Array[ShaderMaterial] = []
var _muzzle_flashes: Array[MeshInstance3D] = []
var _flash_t: float = 0.0

var _col_body: AnimatableBody3D = null
var _col_standing_shapes: Array[CollisionShape3D] = []
var _col_wreck_shape: CollisionShape3D = null

var _waypoints: Array[Vector3] = []
var _wp_idx: int = 1
var _wp_dir: int = 1
var _ground_pos: Vector3 = Vector3.ZERO
var _yaw: float = 0.0
var _move_speed: float = 10.5
var _turn_rate: float = 0.42
var _walk_scale: Vector3 = Vector3(1.42, 1.66, 1.54)
var _walk_phase: float = 0.0
var _last_stomp_idx: int = -999
var _head_yaw: float = 0.0
var _head_pitch: float = 0.08
var _fire_cd: float = 1.6
var _elapsed: float = 0.0

var _collapse_t: float = 0.0
var _collapse_style: String = "kneel"
var _collapse_dir: float = 1.0
var _collapse_stage: int = 0
var _walker_idx: int = 0
var _is_mobile: bool = false
var _rng := RandomNumberGenerator.new()

static var _shared_ring_mesh: ArrayMesh = null
static var _shared_ring_shader: Shader = null

static func _smoothstep(edge0: float, edge1: float, x: float) -> float:
	var t := clampf((x - edge0) / maxf(0.00001, edge1 - edge0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)

static func _quat_xyz(rx: float, ry: float, rz: float) -> Quaternion:
	# Exact Three.js Euler('XYZ') = Rx * Ry * Rz
	return Quaternion(Vector3.RIGHT, rx) * Quaternion(Vector3.UP, ry) * Quaternion(Vector3.BACK, rz)

static func _quat_yxz(rx: float, ry: float, rz: float) -> Quaternion:
	# Exact Three.js Euler('YXZ') = Ry * Rx * Rz
	return Quaternion(Vector3.UP, ry) * Quaternion(Vector3.RIGHT, rx) * Quaternion(Vector3.BACK, rz)

static func _get_ring_mesh() -> ArrayMesh:
	if _shared_ring_mesh != null:
		return _shared_ring_mesh
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 24
	var r_in: float = 3.2
	var r_out: float = 9.4
	for i in range(segs):
		var u0: float = float(i) / float(segs)
		var u1: float = float(i + 1) / float(segs)
		var a0: float = u0 * TAU
		var a1: float = u1 * TAU
		var c0 := cos(a0); var s0 := sin(a0)
		var c1 := cos(a1); var s1 := sin(a1)
		var p00 := Vector3(c0 * r_in, 0.0, s0 * r_in)
		var p01 := Vector3(c0 * r_out, 0.0, s0 * r_out)
		var p10 := Vector3(c1 * r_in, 0.0, s1 * r_in)
		var p11 := Vector3(c1 * r_out, 0.0, s1 * r_out)
		st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p00)
		st.set_uv(Vector2(u1, 1.0)); st.add_vertex(p11)
		st.set_uv(Vector2(u0, 1.0)); st.add_vertex(p01)
		st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p00)
		st.set_uv(Vector2(u1, 0.0)); st.add_vertex(p10)
		st.set_uv(Vector2(u1, 1.0)); st.add_vertex(p11)
	st.generate_normals()
	_shared_ring_mesh = st.commit()
	return _shared_ring_mesh

func _get_ring_material() -> ShaderMaterial:
	if _shared_ring_shader == null:
		_shared_ring_shader = Shader.new()
		_shared_ring_shader.code = WAKE_RING_SHADER
	var sm := ShaderMaterial.new()
	sm.shader = _shared_ring_shader
	return sm

func _sample_ground(wx: float, wz: float) -> float:
	if _ground_fn.is_valid():
		return float(_ground_fn.call(wx, wz))
	return _water_y

func setup(
	kind: String,
	name_lbl: String,
	fac: String,
	waypoints: Array[Vector3],
	init_yaw: float,
	walker_idx: int,
	vfx: SpaceVFX,
	ground_fn: Callable,
	water_y: float,
	shield_active_fn: Callable,
	target_pool: Array[Node3D],
	player_ref: Node3D,
	neutral_obs: bool = false
) -> void:
	walker_kind = kind
	display_name = name_lbl
	name = "GroundWalker_%s_%d" % [kind, walker_idx]
	faction = fac
	_walker_idx = walker_idx
	_vfx = vfx
	_ground_fn = ground_fn
	_water_y = water_y
	_shield_active_fn = shield_active_fn
	_target_pool = target_pool
	_player_ref = player_ref
	neutral_observer = neutral_obs
	_is_mobile = CinemaFX.is_mobile_gfx()
	_snow_mode = (kind == "atat") or (_water_y < -400.0)
	_rng.seed = 201600 + walker_idx * 97 + (17 if _is_quadruped() else 53)

	_waypoints.clear()
	for wp in waypoints:
		_waypoints.append(wp)
	if _waypoints.is_empty():
		_waypoints.append(Vector3.ZERO)
	_wp_idx = 1 if _waypoints.size() > 1 else 0
	_wp_dir = 1

	var start_wp: Vector3 = _waypoints[0]
	var gy := _sample_ground(start_wp.x, start_wp.z)
	if kind == "atact":
		max_hp = 480.0
		hp = 480.0
		hit_radius = 38.0
		_center_h = 38.0
		_move_speed = 11.2
		_turn_rate = 0.42
		_walk_scale = Vector3(1.42, 1.66, 1.54)
		_walk_phase = float(walker_idx) * 1.95
		_fire_cd = 1.4 + float(walker_idx) * 0.45
		var styles := ["kneel", "topple", "side"]
		_collapse_style = styles[walker_idx % styles.size()]
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
		gy = maxf(_water_y - 3.6, gy)
	elif kind == "atat":
		max_hp = 540.0
		hp = 540.0
		hit_radius = 34.0
		_center_h = 31.0
		_move_speed = 9.2
		_turn_rate = 0.34
		_walk_scale = Vector3(1.12, 1.32, 1.22)
		_walk_phase = float(walker_idx) * 1.85
		_fire_cd = 1.6 + float(walker_idx) * 0.55
		var h_styles := ["topple", "kneel", "side"]
		_collapse_style = h_styles[walker_idx % h_styles.size()]
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	else:
		max_hp = 165.0
		hp = 165.0
		hit_radius = 14.5
		_center_h = 12.0
		_move_speed = 9.8
		_turn_rate = 1.55
		_walk_scale = Vector3(2.45, 2.45, 2.45)
		_walk_phase = float(walker_idx) * 1.55
		_fire_cd = 0.9 + float(walker_idx) * 0.35
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
		if not _snow_mode:
			gy = maxf(_water_y - 1.6, gy)

	_ground_pos = Vector3(start_wp.x, gy, start_wp.z)
	_yaw = init_yaw
	position = Vector3(_ground_pos.x, _ground_pos.y + _center_h, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	_rig_pivot = Node3D.new()
	_rig_pivot.name = "WalkerRigPivot"
	_rig_pivot.position = Vector3(0.0, -_center_h, 0.0)
	add_child(_rig_pivot)

	if _is_quadruped():
		_build_atact_rig()
	else:
		_build_atst_rig()

	_build_muzzle_flashes()
	_build_colliders()

	if _is_quadruped():
		_apply_atact_pose(_walk_phase, 1.0, _head_yaw, _head_pitch, 0.0)
		_last_stomp_idx = int(floorf((_walk_phase / TAU - ATAT_BEAT_STOMP_U) * 4.0))
	else:
		_apply_atst_pose(_walk_phase, 1.0, _head_yaw, _head_pitch, 0.0)

func _build_atact_rig() -> void:
	var glb_path := ATAT_GLB if (walker_kind == "atat" and ResourceLoader.exists(ATAT_GLB)) else ATACT_GLB
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null and glb_path != ATACT_GLB:
		packed = ResourceLoader.load(ATACT_GLB) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load %s" % glb_path)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "AtAtModel" if walker_kind == "atat" else "AtActModel"
	_model_root.scale = _walk_scale
	_rig_pivot.add_child(_model_root)

	_skel = _model_root.find_child("*", true, false) as Skeleton3D
	if _skel == null:
		for ch in _model_root.find_children("*", "Skeleton3D", true, false):
			_skel = ch as Skeleton3D
			break

	if _skel != null:
		_b_body = _skel.find_bone("atat_body")
		_b_head = _skel.find_bone("atat_neckHead")
		if _b_body >= 0:
			_rest_body_pos = _skel.get_bone_rest(_b_body).origin
		if _b_head >= 0:
			_rest_head_pos = _skel.get_bone_rest(_b_head).origin
		_leg_bones.clear()
		for ls in ATAT_LEG_SPECS:
			var lname: String = str(ls["name"])
			var bi_u: int = _skel.find_bone("atat_%s_upper" % lname)
			var bi_l: int = _skel.find_bone("atat_%s_lower" % lname)
			var bi_f: int = _skel.find_bone("atat_%s_foot" % lname)
			var kdz: float = float(ls["kdz"])
			_leg_bones.append({
				"upper": bi_u,
				"lower": bi_l,
				"foot": bi_f,
				"hx": float(ls["hx"]),
				"hz": float(ls["hz"]),
				"is_front": bool(ls["is_front"]),
				"is_left": bool(ls["is_left"]),
				"l1": sqrt(9.7 * 9.7 + kdz * kdz),
				"l2": 10.3,
				"rest_thigh_a": atan2(kdz, 9.7),
				"beat_start": ATAT_LEG_BEAT_STARTS[_leg_bones.size()],
			})

	# Disable shadows on distant mobile for smooth 60+ FPS; keep shadows on desktop
	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi != null:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if _is_mobile else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			if mi.mesh != null:
				for si in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(si)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.roughness = maxf(sm.roughness, 0.56)
						sm.metallic = minf(sm.metallic, 0.48)
						mi.set_surface_override_material(si, sm)

	# 4 turquoise reef water-wake foam rings tracking each foot bone at waterline
	var ring_m := _get_ring_mesh()
	for r in range(4):
		var rmi := MeshInstance3D.new()
		rmi.name = "WaterWakeRing_%d" % r
		rmi.mesh = ring_m
		var rmat := _get_ring_material()
		rmi.material_override = rmat
		rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rmi.top_level = true
		rmi.visible = false
		add_child(rmi)
		_wake_rings.append(rmi)
		_wake_mats.append(rmat)

func _build_atst_rig() -> void:
	var packed := ResourceLoader.load(ATST_GLB) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load %s" % ATST_GLB)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "AtStModel"
	_model_root.scale = _walk_scale
	_rig_pivot.add_child(_model_root)

	_atst_pelvis = _model_root.find_child("Pelvis", true, false) as Node3D
	_atst_head = _model_root.find_child("Head", true, false) as Node3D
	_atst_leg_l = _model_root.find_child("LegLeft", true, false) as Node3D
	_atst_leg_r = _model_root.find_child("LegRight", true, false) as Node3D
	if _atst_pelvis != null:
		_rest_pelvis_y = _atst_pelvis.position.y
	if _atst_head != null:
		_rest_head_y = _atst_head.position.y
	if _atst_leg_l != null:
		_rest_leg_l_y = _atst_leg_l.position.y
	if _atst_leg_r != null:
		_rest_leg_r_y = _atst_leg_r.position.y

	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi != null:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if _is_mobile else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			if mi.mesh != null:
				for si in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(si)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.roughness = maxf(sm.roughness, 0.56)
						sm.metallic = minf(sm.metallic, 0.48)
						mi.set_surface_override_material(si, sm)

	_atst_muzzles.clear()
	for side in [-1.0, 1.0]:
		var mz := Node3D.new()
		mz.name = "ChinMuzzle"
		if _atst_head != null:
			mz.position = Vector3(side * 0.28, -0.55, 2.98)
			_atst_head.add_child(mz)
		else:
			mz.position = Vector3(side * 0.7, 5.2, 3.2)
			_model_root.add_child(mz)
		_atst_muzzles.append(mz)

	# Single surf foam ring when wading shallow beach shallows
	var rmi := MeshInstance3D.new()
	rmi.name = "WaterWakeRing_0"
	rmi.mesh = _get_ring_mesh()
	var rmat := _get_ring_material()
	rmat.set_shader_parameter("opacity", 0.48)
	rmi.material_override = rmat
	rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	rmi.top_level = true
	rmi.visible = false
	add_child(rmi)
	_wake_rings.append(rmi)
	_wake_mats.append(rmat)

func _build_muzzle_flashes() -> void:
	var qm := SphereMesh.new()
	qm.radius = 2.8 if _is_quadruped() else 1.25
	qm.height = qm.radius * 2.0
	qm.radial_segments = 10
	qm.rings = 6
	var fmat := StandardMaterial3D.new()
	fmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	fmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	fmat.albedo_color = Color(1.0, 0.28, 0.16, 0.92)
	fmat.emission_enabled = true
	fmat.emission = Color(1.0, 0.24, 0.12)
	fmat.emission_energy_multiplier = 4.5
	for i in range(2):
		var fm := MeshInstance3D.new()
		fm.name = "MuzzleFlash_%d" % i
		fm.mesh = qm
		fm.material_override = fmat
		fm.top_level = true
		fm.visible = false
		fm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(fm)
		_muzzle_flashes.append(fm)

func _build_colliders() -> void:
	_col_body = AnimatableBody3D.new()
	_col_body.name = "WalkerCollisionBody"
	_col_body.collision_layer = 2
	_col_body.collision_mask = 0
	_col_body.sync_to_physics = false
	_rig_pivot.add_child(_col_body)
	_col_standing_shapes.clear()

	if _is_quadruped():
		var q_s: float = 0.80 if walker_kind == "atat" else 1.0
		var torso := CollisionShape3D.new()
		var tb := BoxShape3D.new()
		tb.size = Vector3(19.5, 29.0, 48.0) * q_s
		torso.shape = tb
		torso.position = Vector3(0.0, 56.0, -7.5) * q_s
		_col_body.add_child(torso)
		_col_standing_shapes.append(torso)

		var legs := CollisionShape3D.new()
		var lb := BoxShape3D.new()
		lb.size = Vector3(24.0, 40.0, 44.0) * q_s
		legs.shape = lb
		legs.position = Vector3(0.0, 20.0, -7.5) * q_s
		_col_body.add_child(legs)
		_col_standing_shapes.append(legs)

		var head := CollisionShape3D.new()
		var hb := BoxShape3D.new()
		hb.size = Vector3(14.0, 18.0, 18.0) * q_s
		head.shape = hb
		head.position = Vector3(0.0, 52.0, 24.0) * q_s
		_col_body.add_child(head)
		_col_standing_shapes.append(head)

		_col_wreck_shape = CollisionShape3D.new()
		var wb := BoxShape3D.new()
		wb.size = Vector3(24.0, 18.0, 54.0) * q_s
		_col_wreck_shape.shape = wb
		_col_wreck_shape.position = Vector3(0.0, 9.0, -4.0) * q_s
		_col_wreck_shape.disabled = true
		_col_body.add_child(_col_wreck_shape)
	else:
		var hull := CollisionShape3D.new()
		var sb := BoxShape3D.new()
		sb.size = Vector3(8.6, 20.0, 10.5)
		hull.shape = sb
		hull.position = Vector3(0.0, 10.5, 0.0)
		_col_body.add_child(hull)
		_col_standing_shapes.append(hull)

		_col_wreck_shape = CollisionShape3D.new()
		var wb := BoxShape3D.new()
		wb.size = Vector3(12.0, 6.5, 11.0)
		_col_wreck_shape.shape = wb
		_col_wreck_shape.position = Vector3(0.0, 3.2, 0.0)
		_col_wreck_shape.disabled = true
		_col_body.add_child(_col_wreck_shape)

func _apply_atact_pose(walk_phase: float, stride_amp: float, head_yaw: float, head_pitch: float, col: float) -> void:
	if _skel == null or _b_body < 0 or _b_head < 0:
		return
	var c := clampf(col, 0.0, 1.0)
	var amp := clampf(stride_amp, 0.0, 1.0) * (1.0 - c)

	var extra_hp: float = 0.0
	var extra_hy: float = 0.0
	if c > 0.0:
		if _collapse_style == "kneel":
			extra_hp = _smoothstep(0.15, 0.85, c) * 0.34
		elif _collapse_style == "topple":
			extra_hp = -_smoothstep(0.0, 0.65, c) * 0.24
		else:
			extra_hp = _smoothstep(0.08, 0.50, c) * 0.52
			extra_hy = _collapse_dir * _smoothstep(0.08, 0.50, c) * 0.38
	_skel.set_bone_pose_position(_b_head, _rest_head_pos)
	_skel.set_bone_pose_rotation(
		_b_head,
		_quat_yxz(ATAT_REST_HEAD_PITCH + head_pitch + extra_hp, head_yaw * (1.0 - c * 0.85) + extra_hy, 0.0)
	)

	if c <= 0.0001:
		var u := fposmod(walk_phase / TAU, 1.0)
		var swing_start: float = 0.04
		var swing_end: float = ATAT_BEAT_STOMP_U
		var swing_dur: float = swing_end - swing_start
		var stance_dur: float = ATAT_STANCE_FRAC
		var half_stride: float = ATAT_HALF_STRIDE_RAW * amp
		var lift_max: float = 4.2 * amp

		var slot_u := fposmod(u * 4.0, 1.0)
		var active_beat := int(floorf(u * 4.0))
		var active_is_front := (active_beat == 1 or active_beat == 3)

		var side_shift := tanh(sin(u * TAU) * 2.2)
		var stomp_age := fposmod(slot_u - swing_end * 4.0, 1.0)
		var stomp_pulse := exp(-stomp_age * 14.0) * _smoothstep(0.0, 0.045, stomp_age)

		var body_drop := 1.15 * amp
		var stomp_dip := -0.38 * amp * stomp_pulse
		var body_heave := sin(slot_u * PI) * 0.14 * amp + stomp_dip
		var body_x := -side_shift * 0.36 * amp
		var body_y_off := -body_drop + body_heave
		var body_z := sin(u * TAU * 4.0) * 0.14 * amp
		var body_pitch := (1.0 if active_is_front else -1.0) * 0.015 * amp * stomp_pulse + sin(u * TAU * 2.0) * 0.008 * amp
		var body_roll := side_shift * 0.020 * amp

		_skel.set_bone_pose_position(_b_body, _rest_body_pos + Vector3(body_x, body_y_off, body_z))
		_skel.set_bone_pose_rotation(_b_body, _quat_xyz(body_pitch, 0.0, body_roll))

		var cos_p := cos(body_pitch)
		var sin_p := sin(body_pitch)
		var sin_r := sin(body_roll)

		for lb in _leg_bones:
			var leg_u := fposmod(u - float(lb["beat_start"]) + 1.0, 1.0)
			var z_norm: float = 0.0
			var foot_lift_y: float = 0.0
			var toe_pitch: float = 0.0
			if leg_u >= swing_start and leg_u < swing_end:
				var s := (leg_u - swing_start) / swing_dur
				z_norm = -1.0 + 2.0 * _smoothstep(0.10, 0.88, s)
				var lift := _smoothstep(0.0, 0.26, s) * (1.0 - pow(_smoothstep(0.66, 1.0, s), 1.85))
				foot_lift_y = lift * lift_max
				toe_pitch = 0.20 * lift * (1.0 - s) * amp
			else:
				var st_raw := (leg_u - swing_end) if leg_u >= swing_end else (leg_u + 1.0 - swing_end)
				var st_u := st_raw / stance_dur
				z_norm = 1.0 - 2.0 * st_u

			var hx: float = float(lb["hx"])
			var hz: float = float(lb["hz"])
			var l1: float = float(lb["l1"])
			var l2: float = float(lb["l2"])
			var rest_ta: float = float(lb["rest_thigh_a"])

			var hip_wy := -2.0 + body_y_off + (-7.8 * cos_p - hz * sin_p) + hx * sin_r
			var hip_wz := body_z + (-7.8 * sin_p + hz * cos_p)
			var tgt_az := hz + z_norm * half_stride
			var tgt_ay := -29.8 + foot_lift_y
			var dz := tgt_az - hip_wz
			var dy_down := maxf(4.0, hip_wy - tgt_ay)
			var d := clampf(sqrt(dz * dz + dy_down * dy_down), absf(l1 - l2) + 0.6, l1 + l2 - 0.05)

			var base_a := atan2(dz, dy_down)
			var cos_b := clampf((l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d), -1.0, 1.0)
			var alpha1 := base_a + acos(cos_b)
			var knee_z := l1 * sin(alpha1)
			var knee_d := l1 * cos(alpha1)
			var alpha2 := atan2(dz - knee_z, dy_down - knee_d)

			var rx1 := rest_ta - alpha1 - body_pitch
			var rx2 := -alpha2 - body_pitch - rx1
			var rx_ft := -(body_pitch + rx1 + rx2) + toe_pitch

			_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(rx1, 0.0, -body_roll * 0.85))
			_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(rx2, 0.0, 0.0))
			_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(rx_ft, 0.0, 0.0))
	else:
		var e_f := _smoothstep(0.0, 0.58, c)
		var e_r := _smoothstep(0.20, 0.86, c)
		if _collapse_style == "kneel":
			var drop_f := e_f * 22.0
			var drop_r := e_r * 20.5
			var drop_avg := (drop_f + drop_r) * 0.5
			var bp := atan2(drop_f - drop_r, 21.0) * 0.85
			var br := _collapse_dir * _smoothstep(0.55, 1.0, c) * 0.14
			_skel.set_bone_pose_position(_b_body, _rest_body_pos + Vector3(0.0, -drop_avg, 0.0))
			_skel.set_bone_pose_rotation(_b_body, _quat_xyz(bp, 0.0, br))
			for lb in _leg_bones:
				var is_f := bool(lb["is_front"])
				var e := e_f if is_f else e_r
				var dir_s := 1.0 if is_f else -1.0
				var rta := float(lb["rest_thigh_a"])
				var hip_a := -dir_s * e * 0.92 + rta * (1.0 - e)
				var knee_a := dir_s * e * 1.88 - rta * (1.0 - e)
				_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(hip_a, 0.0, (1.0 if bool(lb["is_left"]) else -1.0) * e * 0.08))
				_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(knee_a, 0.0, 0.0))
				_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(-(hip_a + knee_a) * 0.82, 0.0, 0.0))
		elif _collapse_style == "topple":
			var e_trip := pow(_smoothstep(0.0, 0.65, c), 1.6)
			var e_settle := _smoothstep(0.55, 1.0, c)
			var drop := e_trip * 21.0 + e_settle * 6.0
			_skel.set_bone_pose_position(_b_body, _rest_body_pos + Vector3(0.0, -drop, e_trip * 4.0))
			_skel.set_bone_pose_rotation(_b_body, _quat_xyz(e_trip * 0.42 - e_settle * 0.08, 0.0, _collapse_dir * (e_trip * 0.16 + e_settle * 0.24)))
			for lb in _leg_bones:
				var tow_in := (-1.0 if bool(lb["is_left"]) else 1.0) * (0.14 + e_trip * 0.12)
				var rta := float(lb["rest_thigh_a"])
				if bool(lb["is_front"]):
					var ha := -e_trip * 1.08 + rta * (1.0 - e_trip)
					var ka := e_trip * 2.05 - rta * (1.0 - e_trip)
					_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(ha, 0.0, tow_in))
					_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(ka, 0.0, 0.0))
					_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(-(ha + ka) * 0.85, 0.0, -tow_in * 0.5))
				else:
					var ha2 := e_trip * 0.72 + e_settle * 0.32 + rta * (1.0 - e_trip)
					var ka2 := -(e_trip * 1.15 + e_settle * 0.48) - rta * (1.0 - e_trip)
					_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(ha2, 0.0, tow_in))
					_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(ka2, 0.0, 0.0))
					_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(-(ha2 + ka2) * 0.75, 0.0, -tow_in * 0.5))
		else:
			var e_buck := _smoothstep(0.0, 0.48, c)
			var e_roll := pow(_smoothstep(0.18, 0.96, c), 1.55)
			var drop := e_buck * 11.5 + e_roll * 15.5
			_skel.set_bone_pose_position(_b_body, _rest_body_pos + Vector3(_collapse_dir * e_roll * 6.5, -drop, 0.0))
			_skel.set_bone_pose_rotation(_b_body, _quat_xyz(e_roll * 0.10, 0.0, _collapse_dir * e_roll * 1.44))
			for lb in _leg_bones:
				var dir_s := 1.0 if bool(lb["is_front"]) else -1.0
				var rta := float(lb["rest_thigh_a"])
				var ha := -dir_s * e_buck * 0.78 + rta * (1.0 - e_buck)
				var ka := dir_s * e_buck * 1.48 - rta * (1.0 - e_buck)
				var splay_z := (1.0 if bool(lb["is_left"]) else -1.0) * e_roll * 0.22
				_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(ha, 0.0, splay_z))
				_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(ka, 0.0, 0.0))
				_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(-(ha + ka) * 0.72, 0.0, 0.0))

func _apply_atst_pose(walk_phase: float, stride_amp: float, head_yaw: float, head_pitch: float, col: float) -> void:
	if _model_root == null:
		return
	var c := clampf(col, 0.0, 1.0)
	var amp := clampf(stride_amp, 0.0, 1.0) * (1.0 - c)
	var s := sin(walk_phase)
	var cs := cos(walk_phase)
	var bob := absf(s) * 0.24 * amp
	var sway_z := s * 0.045 * amp
	var pitch_x := sin(walk_phase * 2.0) * 0.03 * amp

	if c <= 0.0001:
		_model_root.position = Vector3.ZERO
		_model_root.rotation = Vector3.ZERO
		if _atst_pelvis != null:
			_atst_pelvis.position.y = _rest_pelvis_y + bob
			_atst_pelvis.rotation = Vector3(pitch_x, s * 0.05 * amp, sway_z)
		if _atst_leg_l != null:
			_atst_leg_l.position.y = _rest_leg_l_y + bob * 0.65 + maxf(0.0, cs) * 0.28 * amp
			_atst_leg_l.rotation = Vector3(s * 0.44 * amp, 0.0, -sway_z * 0.5)
		if _atst_leg_r != null:
			_atst_leg_r.position.y = _rest_leg_r_y + bob * 0.65 + maxf(0.0, -cs) * 0.28 * amp
			_atst_leg_r.rotation = Vector3(-s * 0.44 * amp, 0.0, -sway_z * 0.5)
		if _atst_head != null:
			_atst_head.position.y = _rest_head_y + bob
			_atst_head.quaternion = _quat_yxz(head_pitch + pitch_x * 0.5, head_yaw, sway_z * 0.6)
	else:
		var ease_c := c * c
		_model_root.position = Vector3(_collapse_dir * ease_c * 2.6, -ease_c * 2.8, 0.0)
		_model_root.rotation = Vector3(ease_c * 0.26, 0.0, _collapse_dir * ease_c * 1.18)
		if _atst_leg_l != null:
			_atst_leg_l.rotation = Vector3(-ease_c * 0.72, 0.0, ease_c * 0.22)
		if _atst_leg_r != null:
			_atst_leg_r.rotation = Vector3(ease_c * 0.58, 0.0, -ease_c * 0.22)
		if _atst_head != null:
			_atst_head.position.y = _rest_head_y
			_atst_head.rotation = Vector3(0.32 * ease_c, head_yaw * (1.0 - ease_c), 0.0)

func get_muzzle_world(side: float) -> Vector3:
	if _is_quadruped() and _skel != null and _b_head >= 0:
		var hg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_b_head)
		return hg * Vector3(side * 1.9, 11.9, 10.2)
	if walker_kind == "atst" and not _atst_muzzles.is_empty():
		var idx := 0 if side < 0.0 else 1
		if idx < _atst_muzzles.size() and is_instance_valid(_atst_muzzles[idx]):
			return _atst_muzzles[idx].global_position
	return global_position + Vector3(side * 2.5, 4.0, 12.0)

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive:
		return
	hp -= dmg
	if hp <= 0.0:
		alive = false
		_collapse_t = 0.001
		_collapse_stage = 0
		_flash_t = 0.0
		velocity_world = Vector3.ZERO
		for fm in _muzzle_flashes:
			fm.visible = false
		for wr in _wake_rings:
			wr.visible = false
		for cs in _col_standing_shapes:
			if is_instance_valid(cs):
				cs.set_deferred("disabled", true)
		if _col_wreck_shape != null and is_instance_valid(_col_wreck_shape):
			_col_wreck_shape.set_deferred("disabled", false)
		if _vfx != null:
			var sc := 4.4 if _is_quadruped() else 2.2
			_vfx.spawn_explosion(global_position, sc, Color(1.0, 0.56, 0.14), true)
		destroyed.emit(self, from_player)

func _update_wake_rings() -> void:
	if _snow_mode:
		for wr in _wake_rings:
			if wr.visible:
				wr.visible = false
		return
	if _is_quadruped() and _skel != null:
		var in_water := (_ground_pos.y < _water_y + 0.85) and alive
		var u := fposmod(_walk_phase / TAU, 1.0)
		var ring_beats := [0.75, 0.25, 0.50, 0.0]
		for r in range(mini(_wake_rings.size(), _leg_bones.size())):
			var wr := _wake_rings[r]
			if not in_water:
				wr.visible = false
				continue
			var bi_f := int(_leg_bones[r]["foot"])
			var fw := (_skel.global_transform * _skel.get_bone_global_pose(bi_f)).origin
			var leg_u := fposmod(u - float(ring_beats[r]) + 1.0, 1.0)
			var stomp_age := fposmod(leg_u - ATAT_BEAT_STOMP_U + 1.0, 1.0)
			var pulse := 0.92 + exp(-stomp_age * 6.5) * 0.42
			wr.visible = true
			wr.global_position = Vector3(fw.x, _water_y + 0.22, fw.z)
			wr.scale = Vector3(pulse, 1.0, pulse)
	elif walker_kind == "atst" and not _wake_rings.is_empty():
		var wr0 := _wake_rings[0]
		var wet := (_ground_pos.y < _water_y + 0.45) and alive
		wr0.visible = wet
		if wet:
			var p := 0.55 + absf(sin(_walk_phase)) * 0.14
			wr0.global_position = Vector3(_ground_pos.x, _water_y + 0.18, _ground_pos.z)
			wr0.scale = Vector3(p, 1.0, p)

func _find_combat_target() -> Dictionary:
	var best_pos := Vector3.ZERO
	var found := false
	var max_r := 820.0 if _is_quadruped() else 460.0
	var best_d2 := max_r * max_r
	var max_arc := 0.88 if _is_quadruped() else 1.38
	var head_y := _ground_pos.y + ((52.0 if walker_kind == "atat" else 64.0) if _is_quadruped() else 16.0)

	var candidates: Array[Node3D] = []
	if _player_ref != null and is_instance_valid(_player_ref):
		candidates.append(_player_ref)
	for n in _target_pool:
		if is_instance_valid(n):
			candidates.append(n)

	for c in candidates:
		if c == self or not is_instance_valid(c):
			continue
		if c.get("alive") != null and not bool(c.get("alive")):
			continue
		var c_fac := str(c.get("faction")) if c.get("faction") != null else ""
		if c_fac.is_empty() or c_fac == faction:
			continue
		if c.global_position.y > _water_y + 520.0:
			continue
		var d2 := c.global_position.distance_squared_to(global_position)
		if d2 >= best_d2:
			continue
		var dx := c.global_position.x - _ground_pos.x
		var dz := c.global_position.z - _ground_pos.z
		var rel_yaw := wrapf(atan2(dx, dz) - _yaw, -PI, PI)
		if absf(rel_yaw) <= max_arc:
			best_d2 = d2
			var vel := Vector3.ZERO
			if c.get("velocity_world") is Vector3:
				vel = c.get("velocity_world") as Vector3
			elif c.get("_vel") is Vector3:
				vel = c.get("_vel") as Vector3
			best_pos = c.global_position + vel * 0.25
			found = true
	if not found and _has_ground_target and _is_quadruped():
		var gdx := _primary_ground_target.x - _ground_pos.x
		var gdz := _primary_ground_target.z - _ground_pos.z
		var gd := sqrt(gdx * gdx + gdz * gdz)
		var g_ry := wrapf(atan2(gdx, gdz) - _yaw, -PI, PI)
		if gd < 1850.0 and absf(g_ry) <= 0.92:
			best_pos = _primary_ground_target + Vector3(_rng.randf_range(-28.0, 28.0), _rng.randf_range(-6.0, 12.0), _rng.randf_range(-28.0, 28.0))
			found = true
	return {"found": found, "pos": best_pos, "head_y": head_y}

func _walker_blast(local_off: Vector3, scale_v: float, splash_water: bool = false) -> void:
	if _vfx == null:
		return
	var wp := _rig_pivot.to_global(local_off)
	var col := Color(0.72, 0.98, 0.96) if splash_water else Color(1.0, 0.56, 0.16)
	_vfx.spawn_explosion(wp, scale_v, col, true)

func _update_collapse(dt: float) -> void:
	if _is_quadruped():
		var rate := 0.36 if _collapse_style == "kneel" else (0.34 if _collapse_style == "topple" else 0.52)
		_collapse_t = minf(1.0, _collapse_t + dt * rate)
		var jolt := sin(clampf(_collapse_t / 0.24, 0.0, 1.0) * PI) * 2.2 if _collapse_style == "side" else 0.0
		position = Vector3(_ground_pos.x, _ground_pos.y + _center_h + jolt, _ground_pos.z)
		_apply_atact_pose(0.0, 0.0, _head_yaw, _head_pitch, _collapse_t)
		var reef := (not _snow_mode) and (_ground_pos.y < _water_y + 0.5)
		var sc_y := 0.80 if walker_kind == "atat" else 1.0
		if _collapse_stage == 0 and _collapse_t >= 0.12:
			_collapse_stage = 1
			_walker_blast(Vector3(0.0, 56.0 * sc_y, 18.0 * sc_y), 3.0)
		elif _collapse_stage == 1 and _collapse_t >= 0.42:
			_collapse_stage = 2
			_walker_blast(Vector3(_collapse_dir * 7.0, 44.0 * sc_y, -8.0), 2.8)
		elif _collapse_stage == 2 and _collapse_t >= 0.88:
			_collapse_stage = 3
			_walker_blast(Vector3(_collapse_dir * 8.0, 18.0 * sc_y, 8.0), 3.8, reef or _snow_mode)
			if _player_ref != null and is_instance_valid(_player_ref):
				FlightAudio.play_sfx_3d(global_position, "exp_capital", -2.5, 680.0)
	else:
		_collapse_t = minf(1.0, _collapse_t + dt * 0.72)
		_apply_atst_pose(_walk_phase, 0.0, _head_yaw, _head_pitch, _collapse_t)
		if _collapse_stage == 0 and _collapse_t >= 0.55:
			_collapse_stage = 1
			_walker_blast(Vector3(0.0, 6.0, 0.0), 2.2, _ground_pos.y < _water_y + 0.4)

func _advance_sim(dt: float, allow_combat: bool) -> void:
	_elapsed += dt
	if not alive:
		if _collapse_t < 1.0:
			_update_collapse(dt)
		return

	# 1. Waypoint Patrol Navigation (true walking across lagoon reefs & sand beaches)
	var prev_gx := _ground_pos.x
	var prev_gz := _ground_pos.z
	if _waypoints.size() >= 2:
		var tgt := _waypoints[_wp_idx]
		var to_wp := Vector2(tgt.x - _ground_pos.x, tgt.z - _ground_pos.z)
		var dist_wp := to_wp.length()
		if dist_wp < (26.0 if _is_quadruped() else 14.0):
			_wp_idx += _wp_dir
			if _wp_idx >= _waypoints.size():
				_wp_dir = -1
				_wp_idx = maxi(0, _waypoints.size() - 2)
			elif _wp_idx < 0:
				_wp_dir = 1
				_wp_idx = mini(_waypoints.size() - 1, 1)
			tgt = _waypoints[_wp_idx]
			to_wp = Vector2(tgt.x - _ground_pos.x, tgt.z - _ground_pos.z)

		var want_yaw := atan2(to_wp.x, to_wp.y)
		var dyaw := wrapf(want_yaw - _yaw, -PI, PI)
		_yaw += clampf(dyaw, -_turn_rate * dt, _turn_rate * dt)
		var spd_fac := clampf(1.0 - maxf(0.0, absf(dyaw) - 0.35) / 1.4, 0.25, 1.0)
		var fwd := Vector2(sin(_yaw), cos(_yaw))
		_ground_pos.x += fwd.x * _move_speed * spd_fac * dt
		_ground_pos.z += fwd.y * _move_speed * spd_fac * dt

		if _is_quadruped():
			var world_stride := ATAT_RAW_STRIDE_PER_CYCLE * _walk_scale.z
			_walk_phase += (_move_speed * spd_fac / maxf(1.0, world_stride)) * TAU * dt
		else:
			_walk_phase += dt * 2.55 * (0.45 + 0.55 * spd_fac)
	else:
		_walk_phase += dt * (0.85 if _is_quadruped() else 2.55)

	var gy := _sample_ground(_ground_pos.x, _ground_pos.z)
	if not _snow_mode:
		gy = maxf(_water_y - (3.6 if _is_quadruped() else 1.6), gy)
	_ground_pos.y = gy
	if dt > 0.0001:
		velocity_world = Vector3((_ground_pos.x - prev_gx) / dt, 0.0, (_ground_pos.z - prev_gz) / dt)
	position = Vector3(_ground_pos.x, _ground_pos.y + _center_h, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	# 2. Stomp footfall audio (3D spatialized when near player)
	if _is_quadruped():
		var stomp_idx := int(floorf((_walk_phase / TAU - ATAT_BEAT_STOMP_U) * 4.0))
		if stomp_idx != _last_stomp_idx:
			_last_stomp_idx = stomp_idx
			if _player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(global_position) < 480.0 * 480.0:
				FlightAudio.play_sfx_3d(_ground_pos, "atat_step", -3.5, 480.0)
	else:
		var prev_step := int(floorf((_walk_phase - dt * 2.55) / PI))
		var next_step := int(floorf(_walk_phase / PI))
		if next_step != prev_step and _player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(global_position) < 340.0 * 340.0:
			FlightAudio.play_sfx_3d(_ground_pos, "atst_step", -5.5, 340.0)

	# 3. Head/turret tracking & elongated chin-cannon blaster fire
	var shield_up := false
	if _shield_active_fn.is_valid():
		shield_up = bool(_shield_active_fn.call())

	var want_hy := sin(_elapsed * 0.45 + float(_walker_idx) * 1.9) * 0.36
	var want_hp := 0.08 + cos(_elapsed * 0.35 + float(_walker_idx)) * 0.05
	var tgt_info := {"found": false, "pos": Vector3.ZERO, "head_y": _ground_pos.y + 44.0}
	if allow_combat and not neutral_observer and not shield_up:
		tgt_info = _find_combat_target()
		if bool(tgt_info["found"]):
			var tp: Vector3 = tgt_info["pos"] as Vector3
			var dx := tp.x - _ground_pos.x
			var dy := tp.y - float(tgt_info["head_y"])
			var dz := tp.z - _ground_pos.z
			var hdist := maxf(10.0, sqrt(dx * dx + dz * dz))
			var ry := wrapf(atan2(dx, dz) - _yaw, -PI, PI)
			if _is_quadruped():
				want_hy = clampf(ry, -0.58, 0.58)
				want_hp = clampf(-atan2(dy, hdist), -0.28, 0.32)
			else:
				want_hy = clampf(ry, -1.18, 1.18)
				want_hp = clampf(-atan2(dy, hdist), -0.58, 0.38)

	var slew := clampf(dt * (2.6 if _is_quadruped() else 4.5), 0.0, 1.0)
	_head_yaw = lerpf(_head_yaw, want_hy, slew)
	_head_pitch = lerpf(_head_pitch, want_hp, slew)

	if _is_quadruped():
		_apply_atact_pose(_walk_phase, 1.0, _head_yaw, _head_pitch, 0.0)
	else:
		_apply_atst_pose(_walk_phase, 1.0, _head_yaw, _head_pitch, 0.0)

	_update_wake_rings()

	if _flash_t > 0.0:
		_flash_t = maxf(0.0, _flash_t - dt)
		var f_on := _flash_t > 0.0
		for ci in range(_muzzle_flashes.size()):
			var fm := _muzzle_flashes[ci]
			fm.visible = f_on
			if f_on:
				var side_s := -1.0 if ci == 0 else 1.0
				fm.global_position = get_muzzle_world(side_s)
				var sc := 0.8 + (_flash_t / 0.14) * 0.6
				fm.scale = Vector3(sc, sc, sc)

	if allow_combat and not neutral_observer and not shield_up and _vfx != null:
		_fire_cd -= dt
		if _fire_cd <= 0.0 and bool(tgt_info["found"]):
			_fire_cd = _rng.randf_range(1.15, 1.85) if _is_quadruped() else _rng.randf_range(0.95, 1.65)
			_flash_t = 0.14
			var tp2: Vector3 = tgt_info["pos"] as Vector3
			for side_s in [-1.0, 1.0]:
				var muz := get_muzzle_world(side_s)
				var aim := tp2 + Vector3(_rng.randf_range(-10.0, 10.0), _rng.randf_range(-6.0, 6.0), _rng.randf_range(-10.0, 10.0))
				var dir := (aim - muz).normalized()
				var spd := 430.0 if _is_quadruped() else 440.0
				var lmul := 1.45 if _is_quadruped() else 1.05
				var wmul := 1.25 if _is_quadruped() else 0.90
				var dmg := 12.0 if _is_quadruped() else 6.0
				_vfx.fire_bolt(muz, dir, spd, Color(1.0, 0.22, 0.16), lmul, wmul, faction, dmg, false)
			var mid_muz := get_muzzle_world(0.0)
			if _player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(mid_muz) < 420.0 * 420.0:
				FlightAudio.play_sfx_3d(mid_muz, "atat" if _is_quadruped() else "ui_click", -3.0, 520.0)

func _process(delta: float) -> void:
	if not is_visible_in_tree():
		return
	var dt := minf(delta, 0.05)
	if _is_mobile and _player_ref != null and is_instance_valid(_player_ref):
		var d2 := _player_ref.global_position.distance_squared_to(global_position)
		var max_d := 2600.0 if _is_quadruped() else 1500.0
		if d2 > max_d * max_d:
			if _model_root != null and walker_kind == "atst":
				_model_root.visible = false
			return
		elif _model_root != null and not _model_root.visible:
			_model_root.visible = true
	_advance_sim(dt, true)

func step_for_test(dt: float, allow_combat: bool = true) -> void:
	var rem := maxf(0.0, dt)
	while rem > 0.0:
		var s := minf(rem, 0.05)
		_advance_sim(s, allow_combat)
		rem -= s

func get_debug_state() -> Dictionary:
	var fl_rot := Quaternion.IDENTITY
	if _skel != null and _leg_bones.size() > 0:
		fl_rot = _skel.get_bone_pose_rotation(int(_leg_bones[0]["upper"]))
	var leg_l_rx := _atst_leg_l.rotation.x if _atst_leg_l != null else 0.0
	var leg_r_rx := _atst_leg_r.rotation.x if _atst_leg_r != null else 0.0
	return {
		"kind": walker_kind,
		"name": display_name,
		"alive": alive,
		"hp": hp,
		"ground_pos": _ground_pos,
		"world_pos": global_position,
		"yaw": _yaw,
		"walk_phase": _walk_phase,
		"collapse_t": _collapse_t,
		"collapse_style": _collapse_style,
		"bone_count": _skel.get_bone_count() if _skel != null else 0,
		"fl_upper_rot": fl_rot,
		"atst_leg_l_rx": leg_l_rx,
		"atst_leg_r_rx": leg_r_rx,
		"muzzle_l": get_muzzle_world(-1.0),
		"head_yaw": _head_yaw,
		"head_pitch": _head_pitch,
	}
