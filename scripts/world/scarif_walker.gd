class_name GroundWalker
extends Node3D

# Articulated Ground Walker Controller with Film-Reference Biomechanical Gaits,
# Zero-Slip Stride Lock & Directional Ragdoll Topple Physics (v0.25.16).
# Supports:
# - AT-AT / AT-ACT: 16-bone GPU-skinned Skeleton3D, Phil Tippett 4-beat lateral gait
#   (RL->FL->RR->FR at 0.00/0.25/0.50/0.75), exact zero-slip 2-bone IK, hydraulic lift/cock/
#   pendulum-dwell/stomp profile, weight-transfer roll/pitch, counter-stabilized head & tow cinch.
# - AT-ST: 10-bone GPU-skinned reverse-knee chicken-walker with exact analytical reverse-knee
#   2-bone IK (0.0 m/s foot slip), brisk ROTJ trot (~1.38s), hip sway, bounce & turret recoil.
# - AT-TE: 124-bone hexapod with exact 6-leg alternating-tripod 3D IK (0.0 m/s slip),
#   hydraulic piston aim tracking, articulated center torso slope flex & mass-driver recoil.
# - AT-AP: 29-bone bipedal artillery scout (stride-locked walk + authentic 3rd center
#   stabilizer leg deployment into terrain before heavy axial sniper cannon fire & recoil).
# - Homing Spider & Dwarf Spider: 10-bone stride-locked diagonal 4-leg scuttle + turret beam.
# - All walkers: coupled rigid-body + articulated limb/head ragdoll topple driven by lethal
#   projectile / blast impact direction and multi-point ground contact solver.
# Strictly 7-bit ASCII.

signal destroyed(unit: Node3D, by_player: bool)

const ATACT_GLB := "res://assets/fotg/atact.glb"
const ATAT_GLB := "res://assets/fotg/atat_hoth_rigged.glb"
const ATST_RIGGED_GLB := "res://assets/fotg/atst_rigged.glb"
const ATST_GLB := "res://assets/fotg/atst.glb"
const ATTE_GLB := "res://assets/fotg/atte.glb"
const ATAP_GLB := "res://assets/env/at_ap_walker_aaa.glb"
const HOMING_SPIDER_RIGGED_GLB := "res://assets/fotg/homing_spider_rigged.glb"
const HOMING_SPIDER_GLB := "res://assets/fotg/homing_spider.glb"
const DWARF_SPIDER_RIGGED_GLB := "res://assets/fotg/dwarf_spider_rigged.glb"
const DWARF_SPIDER_GLB := "res://assets/fotg/dwarf_spider.glb"

# Film-reference stride & cadence constants (strictly locked: speed = world_stride / cycle_period)
const ATAT_HALF_STRIDE_RAW: float = 5.2
const ATACT_HALF_STRIDE_RAW: float = 6.2
const ATAT_STANCE_FRAC: float = 0.75
const ATAT_RAW_STRIDE_PER_CYCLE: float = (ATAT_HALF_STRIDE_RAW * 2.0) / ATAT_STANCE_FRAC
const ATACT_RAW_STRIDE_PER_CYCLE: float = (ATACT_HALF_STRIDE_RAW * 2.0) / ATAT_STANCE_FRAC
const ATAT_CYCLE_PERIOD: float = 4.30
const ATACT_CYCLE_PERIOD: float = 4.45
const ATAT_BEAT_STOMP_U: float = 0.0
const ATAT_REST_HEAD_PITCH: float = 0.98
const ATAT_MAX_HEAD_YAW: float = deg_to_rad(20.0)
const ATAT_MIN_HEAD_PITCH: float = 0.0
const ATAT_MAX_HEAD_PITCH: float = deg_to_rad(20.0)
const ATAT_SIDE_GUN_MAX_UP: float = deg_to_rad(28.0)
# Stomp phases in [FL, FR, RL, RR] order -> exact ESB sequence RL(0.00)->FL(0.25)->RR(0.50)->FR(0.75)
const ATAT_LEG_BEAT_STARTS: Array[float] = [0.25, 0.75, 0.0, 0.5]
const ATAT_LEG_SPECS: Array = [
	{"name": "fl", "hx": 4.12, "hz": 9.35, "kdz": -0.17, "is_front": true, "is_left": true},
	{"name": "fr", "hx": -4.12, "hz": 9.35, "kdz": 1.80, "is_front": true, "is_left": false},
	{"name": "rl", "hx": 4.12, "hz": -9.35, "kdz": -1.77, "is_front": false, "is_left": true},
	{"name": "rr", "hx": -4.12, "hz": -9.35, "kdz": 0.22, "is_front": false, "is_left": false},
]

const ATST_HALF_STRIDE_RAW: float = 1.95
const ATST_STANCE_FRAC: float = 0.52
const ATST_RAW_STRIDE_PER_CYCLE: float = (ATST_HALF_STRIDE_RAW * 2.0) / ATST_STANCE_FRAC
const ATST_CYCLE_PERIOD: float = 1.32

const ATTE_HALF_STRIDE_RAW: float = 1.32
const ATTE_STANCE_FRAC: float = 0.54
const ATTE_RAW_STRIDE_PER_CYCLE: float = (ATTE_HALF_STRIDE_RAW * 2.0) / ATTE_STANCE_FRAC
const ATTE_CYCLE_PERIOD: float = 2.90

const ATAP_RAW_V_CLIP: float = 5.93
const ATAP_CLIP_LEN: float = 1.6666667
const ATAP_RAW_STRIDE_PER_CYCLE: float = ATAP_RAW_V_CLIP * ATAP_CLIP_LEN
const ATAP_CYCLE_PERIOD: float = 1.65

const HOMING_SPIDER_STANCE_FRAC: float = 0.56
const HOMING_SPIDER_SWING_RAD: float = 0.36
const HOMING_SPIDER_CYCLE_PERIOD: float = 1.35
const DWARF_SPIDER_STANCE_FRAC: float = 0.56
const DWARF_SPIDER_SWING_RAD: float = 0.40
const DWARF_SPIDER_CYCLE_PERIOD: float = 0.72

const SPIDER_LEG_NAMES: Array[String] = ["fl", "fr", "rl", "rr"]
const SPIDER_LEG_PHASES: Array[float] = [0.0, PI, PI, 0.0]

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

const STOMP_PUFF_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;
uniform vec3 puff_col : source_color = vec3(0.90, 0.94, 0.98);
uniform float opacity = 0.55;
void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(normalize(INV_VIEW_MATRIX[0].xyz) * length(MODEL_MATRIX[0].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[1].xyz) * length(MODEL_MATRIX[1].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[2].xyz) * length(MODEL_MATRIX[2].xyz), 0.0),
		MODEL_MATRIX[3]
	);
}
void fragment() {
	vec2 d = UV * 2.0 - 1.0;
	float r2 = dot(d, d);
	float ang = atan(d.y, d.x);
	float wisp = 0.86 + 0.14 * sin(ang * 5.0 + 1.3) * cos(ang * 3.0 - 0.7);
	float mask = smoothstep(1.0, 0.14, sqrt(r2) / max(0.2, wisp));
	float shade = mix(0.76, 1.04, clamp(0.55 - d.y * 0.45, 0.0, 1.0));
	ALBEDO = puff_col * shade;
	ALPHA = clamp(mask * mask * opacity, 0.0, 0.82);
}
"""

var display_name: String = "AT-ACT WALKER"
var walker_kind: String = "atact"
var faction: String = "empire"
var hp: float = 480.0
var max_hp: float = 480.0
var hit_radius: float = 38.0
var alive: bool = true
var shields_up: bool = false
var shielded: bool = false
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
var _tow_cinch: float = 0.0

func _is_quadruped() -> bool:
	return walker_kind == "atact" or walker_kind == "atat"

func _is_spider() -> bool:
	return walker_kind == "homing_spider" or walker_kind == "dwarf_spider"

func _is_atte() -> bool:
	return walker_kind == "atte"

func _is_atap() -> bool:
	return walker_kind == "atap"

func _is_heavy_walker() -> bool:
	return _is_quadruped() or _is_atte()

func set_ground_bombard_target(world_pos: Vector3) -> void:
	_primary_ground_target = world_pos
	_has_ground_target = true

func set_tow_cinch(val: float) -> void:
	_tow_cinch = clampf(val, 0.0, 1.0)

func get_leg_anchor_world() -> Vector3:
	return Vector3(_ground_pos.x, _ground_pos.y + (16.5 if walker_kind == "atat" else 22.0), _ground_pos.z)

func trigger_tow_cable_topple(by_player: bool = true) -> void:
	if not alive:
		return
	_tow_cinch = 1.0
	_tow_trip_active = true
	_collapse_style = "topple"
	var fwd_w := Vector3(sin(_yaw), 0.0, cos(_yaw)).normalized()
	var side_w := Vector3(cos(_yaw), 0.0, -sin(_yaw)).normalized()
	var trip_push := (fwd_w + side_w * (_collapse_dir * 0.16)).normalized()
	if _vfx != null:
		_vfx.spawn_explosion(get_leg_anchor_world(), 3.6, Color(0.86, 0.94, 1.0), false)
	apply_hit_at(maxf(hp + 200.0, 9999.0), by_player, get_leg_anchor_world(), -trip_push)

var _rig_pivot: Node3D = null
var _ragdoll_pivot: Node3D = null
var _model_root: Node3D = null
var _skel: Skeleton3D = null
var _b_body: int = -1
var _b_head: int = -1
var _b_side_gun_l: int = -1
var _b_side_gun_r: int = -1
var _rest_body_pos: Vector3 = Vector3(0.0, -2.0, 0.0)
var _rest_head_pos: Vector3 = Vector3(0.0, 1.2, 15.6)
var _leg_bones: Array[Dictionary] = []

# AT-ST 10-bone skeleton & unrigged fallback state
var _atst_has_skel: bool = false
var _atst_b_pelvis: int = -1
var _atst_b_head: int = -1
var _atst_rest_pelvis_pos: Vector3 = Vector3(0.0, 4.45, -0.25)
var _atst_rest_head_pos: Vector3 = Vector3(0.0, 1.0, 0.6)
var _atst_leg_bones: Array[Dictionary] = []
var _atst_cur_leg_rx: Array[float] = [0.0, 0.0]
var _atst_pelvis: Node3D = null
var _atst_head: Node3D = null
var _atst_leg_l: Node3D = null
var _atst_leg_r: Node3D = null
var _rest_pelvis_y: float = 0.0
var _rest_head_y: float = 5.75
var _rest_leg_l_y: float = 4.45
var _rest_leg_r_y: float = 4.45
var _atst_muzzles: Array[Node3D] = []
var _atst_fire_side: float = 1.0
var _atst_last_step_idx: int = -999

# AT-TE 6-leg alternating-tripod 3D IK, torso flex, pistons & dorsal turret state
var _atte_anim: AnimationPlayer = null
var _atte_clip_name: String = ""
var _atte_b_hips: int = -1
var _atte_b_head: int = -1
var _atte_b_butt: int = -1
var _atte_b_turret_yaw: int = -1
var _atte_b_turret_pitch: int = -1
var _atte_b_ball_l: int = -1
var _atte_b_ball_r: int = -1
var _atte_b_ball_bl: int = -1
var _atte_b_ball_br: int = -1
var _atte_b_ball_rear_l: int = -1
var _atte_b_ball_rear_r: int = -1
var _atte_ball_cd: float = 0.65
var _atte_ball_side: int = 0
var _atte_rear_ball_cd: float = 0.85
var _atte_rear_ball_side: int = 0
var _atte_rest_hips_pos: Vector3 = Vector3.ZERO
var _atte_rest_hips_q: Quaternion = Quaternion.IDENTITY
var _atte_rest_head_q: Quaternion = Quaternion.IDENTITY
var _atte_rest_butt_q: Quaternion = Quaternion.IDENTITY
var _atte_rest_yaw_q: Quaternion = Quaternion.IDENTITY
var _atte_rest_pitch_q: Quaternion = Quaternion.IDENTITY
var _atte_rest_pitch_pos: Vector3 = Vector3.ZERO
var _atte_cur_speed: float = 0.0
var _atte_leg_chains: Array[Dictionary] = []
var _atte_pistons: Array[Dictionary] = []
var _atte_last_tripod_idx: int = -999
var _atte_torso_flex: float = 0.0

# AT-AP bipedal artillery scout + 3rd center stabilizer leg deployment state
var _atap_anim: AnimationPlayer = null
var _atap_walk_clip: String = ""
var _atap_raise_clip: String = ""
var _atap_idle_clip: String = ""
var _atap_raise_len: float = 0.9583
var _atap_walk_len: float = ATAP_CLIP_LEN
var _atap_b_body: int = -1
var _atap_b_gun_top: int = -1
var _atap_b_gun_top_end: int = -1
var _atap_b_gun_bottom: int = -1
var _atap_b_foot_l: int = -1
var _atap_b_foot_r: int = -1
var _atap_b_foot_front: int = -1
var _atap_sec_cd: float = 0.85
var _atap_sec_toggle: bool = false
var _atap_mode: String = "walk"
var _atap_brace_u: float = 0.0
var _atap_mode_t: float = 0.0
var _atap_march_timer: float = 4.5
var _atap_brace_forced: bool = false
var _atap_last_step_idx: int = -999
var _atap_walk_t: float = 0.0
var _atap_lut_t: Array[float] = []
var _atap_raw_stride: float = ATAP_RAW_STRIDE_PER_CYCLE

var _stomp_puffs: Array[Dictionary] = []
static var _shared_puff_mesh: QuadMesh = null
static var _shared_puff_shader: Shader = null
static var _repaired_atact_mesh: ArrayMesh = null

# Spider droid 10-bone skeleton state + Episode II dish-laser beam & glowing optics
var _spider_has_skel: bool = false
var _spider_b_body: int = -1
var _spider_b_turret: int = -1
var _spider_rest_body_pos: Vector3 = Vector3(0.0, 3.4, 0.0)
var _spider_rest_turret_pos: Vector3 = Vector3(0.0, 0.25, 0.0)
var _spider_legs: Array[Dictionary] = []
var _spider_glow_root: Node3D = null
var _spider_dish_mat: StandardMaterial3D = null
var _spider_beam_root: Node3D = null
var _spider_beam_core: MeshInstance3D = null
var _spider_beam_sheath: MeshInstance3D = null
var _spider_beam_core_mat: StandardMaterial3D = null
var _spider_beam_sheath_mat: StandardMaterial3D = null
var _spider_beam_t: float = 0.0
var _spider_beam_dur: float = 0.55
var _spider_beam_end: Vector3 = Vector3.ZERO
var _spider_beam_sweep: Vector3 = Vector3.ZERO
var _spider_under_cd: float = 0.75

var _wake_rings: Array[MeshInstance3D] = []
var _wake_mats: Array[ShaderMaterial] = []
var _muzzle_flashes: Array[MeshInstance3D] = []
var _flash_t: float = 0.0
var _flash_use_side_cannons: bool = false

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
var _walk_scale: Vector3 = Vector3(1.52, 1.52, 1.52)
var _walk_phase: float = 0.0
var _last_stomp_idx: int = -999
var _head_yaw: float = 0.0
var _head_pitch: float = 0.08
var _side_gun_pitch: float = 0.0
var _use_side_cannons: bool = false
var _fire_cd: float = 1.6
var _elapsed: float = 0.0
var _slope_pitch: float = 0.0
var _slope_roll: float = 0.0
var _stagger_t: float = 0.0
var _stagger_pitch: float = 0.0
var _stagger_roll: float = 0.0
var _recoil_t: float = 0.0
var _dmg_smoke_cd: float = 0.0
var _hull_charred: bool = false
var _slam_secondary_t: float = -1.0
var _slam_impact_loc: Vector3 = Vector3.ZERO
var _wreck_fx_root: Node3D = null
var _wreck_smoke_nodes: Array[MeshInstance3D] = []
var _wreck_smoke_mats: Array[ShaderMaterial] = []
var _wreck_fire_node: MeshInstance3D = null
var _wreck_fire_mat: ShaderMaterial = null
var _wreck_fx_t: float = 0.0
var _wreck_wind_dir: Vector3 = Vector3(0.28, 1.0, -0.32)
var _debris_chunks: Array[Dictionary] = []

static var _debris_box_mesh: BoxMesh = null
static var _debris_char_mat: StandardMaterial3D = null

var _collapse_t: float = 0.0
var _collapse_style: String = "kneel"
var _collapse_dir: float = 1.0
var _collapse_stage: int = 0
var _walker_idx: int = 0
var _is_mobile: bool = false
var _rng := RandomNumberGenerator.new()

# Directional hit momentum tracking & coupled rigid-body + articulated ragdoll state
var _hit_push_accum: Vector3 = Vector3.ZERO
var _hit_pos_last: Vector3 = Vector3.ZERO
var _has_hit_dir: bool = false
var _last_hit_time: float = -10.0
var _tow_trip_active: bool = false

var _ragdoll_active: bool = false
var _rd_settled: bool = false
var _rd_time: float = 0.0
var _rd_slammed: bool = false
var _fall_push_dir: Vector3 = Vector3.ZERO
var _rd_push_loc: Vector3 = Vector3(0.0, 0.0, 1.0)
var _rd_tip_axis: Vector3 = Vector3.RIGHT
var _rd_com_local: Vector3 = Vector3(0.0, 44.0, 0.0)
var _rd_inertia: Vector3 = Vector3(240.0, 260.0, 150.0)
var _rd_probes: Array[Vector3] = []
var _rd_pos: Vector3 = Vector3.ZERO
var _rd_vel: Vector3 = Vector3.ZERO
var _rd_basis: Basis = Basis.IDENTITY
var _rd_ang_vel: Vector3 = Vector3.ZERO
var _rd_prev_vel: Vector3 = Vector3.ZERO
var _rd_limbs: Array[Dictionary] = []
var _rd_head_p: float = 0.0
var _rd_head_y: float = 0.0
var _rd_head_r: float = 0.0
var _rd_head_vp: float = 0.0
var _rd_head_vy: float = 0.0
var _rd_head_vr: float = 0.0

# Live last-frame joint cache for zero-pop ragdoll initialization
var _live_body_pos_off: Vector3 = Vector3.ZERO
var _live_body_rot: Vector3 = Vector3.ZERO
var _live_leg_angles: Array[Dictionary] = []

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

func _is_mobile_gfx() -> bool:
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("is_mobile_gfx"):
		return bool(cfx.call("is_mobile_gfx"))
	return OS.get_name() == "Android" or OS.get_name() == "iOS"

func _play_sfx_3d(world_pos: Vector3, kind: String, vol_db: float, max_dist: float) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_sfx_3d"):
		fa.call("play_sfx_3d", world_pos, kind, vol_db, max_dist)

func _play_laser_3d(world_pos: Vector3, preset: String, vol_db: float) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_laser_3d"):
		fa.call("play_laser_3d", world_pos, preset, vol_db)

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
	_is_mobile = _is_mobile_gfx()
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
		_center_h = 35.0
		_walk_scale = Vector3(1.26, 1.26, 1.26)
		_move_speed = (ATACT_RAW_STRIDE_PER_CYCLE * _walk_scale.z) / ATACT_CYCLE_PERIOD
		_turn_rate = 0.36
		_walk_phase = fposmod(float(walker_idx) * 1.95, TAU)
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
		_walk_scale = Vector3(1.12, 1.32, 1.22)
		_move_speed = (ATAT_RAW_STRIDE_PER_CYCLE * _walk_scale.z) / ATAT_CYCLE_PERIOD
		_turn_rate = 0.30
		_walk_phase = fposmod(float(walker_idx) * 1.85, TAU)
		_fire_cd = 1.6 + float(walker_idx) * 0.55
		var h_styles := ["topple", "kneel", "side"]
		_collapse_style = h_styles[walker_idx % h_styles.size()]
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	elif kind == "atte":
		max_hp = 420.0
		hp = 420.0
		hit_radius = 22.0
		_center_h = 9.5
		_walk_scale = Vector3(2.10, 2.10, 2.10)
		_move_speed = (ATTE_RAW_STRIDE_PER_CYCLE * _walk_scale.z) / ATTE_CYCLE_PERIOD
		_turn_rate = 0.34
		_walk_phase = fposmod(float(walker_idx) * 1.45, TAU)
		_fire_cd = 1.2 + float(walker_idx) * 0.40
		_collapse_style = "side"
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	elif kind == "atap":
		max_hp = 210.0
		hp = 210.0
		hit_radius = 15.0
		_center_h = 13.5
		_walk_scale = Vector3(1.85, 1.85, 1.85)
		_move_speed = (ATAP_RAW_STRIDE_PER_CYCLE * _walk_scale.z) / ATAP_CYCLE_PERIOD
		_turn_rate = 1.25
		_walk_phase = fposmod(float(walker_idx) * 1.65, TAU)
		_fire_cd = 1.8 + float(walker_idx) * 0.45
		_atap_march_timer = 4.2 + float(walker_idx % 3) * 1.3
		_collapse_style = "side"
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	elif kind == "homing_spider":
		max_hp = 190.0
		hp = 190.0
		hit_radius = 12.5
		_center_h = 7.0
		_walk_scale = Vector3.ONE * 1.85
		var hs_stride_raw := (2.0 * 2.92 * sin(HOMING_SPIDER_SWING_RAD)) / HOMING_SPIDER_STANCE_FRAC
		_move_speed = (hs_stride_raw * _walk_scale.z) / HOMING_SPIDER_CYCLE_PERIOD
		_turn_rate = 1.15
		_walk_phase = fposmod(float(walker_idx) * 1.35, TAU)
		_fire_cd = 1.1 + float(walker_idx) * 0.35
		_collapse_style = "side"
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	elif kind == "dwarf_spider":
		max_hp = 110.0
		hp = 110.0
		hit_radius = 6.5
		_center_h = 3.0
		_walk_scale = Vector3.ONE * 2.40
		var ds_stride_raw := (2.0 * 0.59 * sin(DWARF_SPIDER_SWING_RAD)) / DWARF_SPIDER_STANCE_FRAC
		_move_speed = (ds_stride_raw * _walk_scale.z) / DWARF_SPIDER_CYCLE_PERIOD
		_turn_rate = 1.65
		_walk_phase = fposmod(float(walker_idx) * 1.75, TAU)
		_fire_cd = 0.9 + float(walker_idx) * 0.28
		_collapse_style = "side"
		_collapse_dir = 1.0 if (walker_idx % 2 == 0) else -1.0
	else:
		walker_kind = "atst"
		max_hp = 165.0
		hp = 165.0
		hit_radius = 14.5
		_center_h = 12.0
		_walk_scale = Vector3(2.45, 2.45, 2.45)
		_move_speed = (ATST_RAW_STRIDE_PER_CYCLE * _walk_scale.z) / ATST_CYCLE_PERIOD
		_turn_rate = 1.65
		_walk_phase = fposmod(float(walker_idx) * 1.55, TAU)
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

	_ragdoll_pivot = Node3D.new()
	_ragdoll_pivot.name = "WalkerRagdollPivot"
	_rig_pivot.add_child(_ragdoll_pivot)

	if _is_quadruped():
		_build_atact_rig()
	elif _is_atte():
		_build_atte_rig()
	elif _is_atap():
		_build_atap_rig()
	elif _is_spider():
		_build_spider_rig()
	else:
		_build_atst_rig()

	_init_ragdoll_profile()
	_build_muzzle_flashes()
	_build_colliders()

	if _is_quadruped():
		_apply_atact_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)
		_last_stomp_idx = int(floorf((_walk_phase / TAU) * 4.0))
	elif _is_atte():
		_apply_atte_pose(0.016, _move_speed, _head_yaw, _head_pitch)
		_atte_last_tripod_idx = int(floorf((_walk_phase / TAU) * 2.0))
	elif _is_atap():
		_apply_atap_pose(0.0, _move_speed, _head_yaw, _head_pitch)
		_atap_last_step_idx = int(floorf((_walk_phase / TAU) * 2.0))
	elif _is_spider():
		_apply_spider_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)
	else:
		_apply_atst_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)
		_atst_last_step_idx = int(floorf((_walk_phase / TAU) * 2.0))

func _tune_walker_materials(root_n: Node3D) -> void:
	var is_atact := (walker_kind == "atact")
	for mi_n in root_n.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi != null:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if _is_mobile else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			if mi.mesh != null:
				for si in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(si)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						if is_atact:
							# Preserve authored 2K Rogue One PBR ORM metallic/roughness & crimson visor glow
							if sm.emission_enabled:
								sm.roughness = minf(sm.roughness, 0.14)
							else:
								if sm.metallic_texture == null:
									sm.metallic = minf(sm.metallic, 0.48)
								if sm.roughness_texture == null:
									sm.roughness = maxf(sm.roughness, 0.52)
								if sm.ao_enabled:
									sm.ao_light_affect = maxf(sm.ao_light_affect, 0.42)
								if sm.normal_enabled:
									sm.normal_scale = maxf(sm.normal_scale, 0.85)
						else:
							sm.roughness = maxf(sm.roughness, 0.56)
							sm.metallic = minf(sm.metallic, 0.48)
						mi.set_surface_override_material(si, sm)

func _find_first_skeleton(root_n: Node3D) -> Skeleton3D:
	if root_n == null:
		return null
	for ch in root_n.find_children("*", "Skeleton3D", true, false):
		return ch as Skeleton3D
	return null

func _spawn_stomp_plume(world_pos: Vector3, base_radius: float, col: Color) -> void:
	if not is_inside_tree():
		return
	if _shared_puff_mesh == null:
		_shared_puff_mesh = QuadMesh.new()
		_shared_puff_mesh.size = Vector2(2.0, 2.0)
	if _shared_puff_shader == null:
		_shared_puff_shader = Shader.new()
		_shared_puff_shader.code = STOMP_PUFF_SHADER
	var cnt := 3 if _is_mobile else 5
	for pi in range(cnt):
		var ang := float(pi) * (TAU / float(cnt)) + _rng.randf_range(-0.28, 0.28)
		var out_spd := base_radius * _rng.randf_range(0.85, 1.45)
		var mi := MeshInstance3D.new()
		mi.mesh = _shared_puff_mesh
		var sm := ShaderMaterial.new()
		sm.shader = _shared_puff_shader
		sm.set_shader_parameter("puff_col", col)
		sm.set_shader_parameter("opacity", 0.52)
		mi.material_override = sm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.top_level = true
		add_child(mi)
		mi.global_position = world_pos + Vector3(cos(ang) * base_radius * 0.35, base_radius * 0.28, sin(ang) * base_radius * 0.35)
		mi.scale = Vector3.ONE * (base_radius * 0.65)
		_stomp_puffs.append({
			"node": mi,
			"mat": sm,
			"vel": Vector3(cos(ang) * out_spd, base_radius * _rng.randf_range(0.45, 0.85), sin(ang) * out_spd),
			"r0": base_radius * _rng.randf_range(0.65, 0.95),
			"r1": base_radius * _rng.randf_range(1.65, 2.35),
			"age": 0.0,
			"life": _rng.randf_range(0.68, 0.98),
		})

func _update_stomp_plumes(dt: float) -> void:
	for pi in range(_stomp_puffs.size() - 1, -1, -1):
		var pd: Dictionary = _stomp_puffs[pi]
		var pn: MeshInstance3D = pd["node"] as MeshInstance3D
		if pn == null or not is_instance_valid(pn):
			_stomp_puffs.remove_at(pi)
			continue
		var age: float = float(pd["age"]) + dt
		var life: float = float(pd["life"])
		if age >= life:
			pn.queue_free()
			_stomp_puffs.remove_at(pi)
			continue
		pd["age"] = age
		var f := age / life
		var vel: Vector3 = pd["vel"] as Vector3
		pn.global_position += vel * dt
		vel.x *= exp(-dt * 2.4)
		vel.z *= exp(-dt * 2.4)
		vel.y *= exp(-dt * 1.4)
		pd["vel"] = vel
		var r := lerpf(float(pd["r0"]), float(pd["r1"]), pow(f, 0.65))
		pn.scale = Vector3(r, r, r)
		var sm: ShaderMaterial = pd["mat"] as ShaderMaterial
		if sm != null:
			var op := sin(clampf(f, 0.0, 1.0) * PI) * (1.0 - f * 0.35) * 0.56
			sm.set_shader_parameter("opacity", op)

func _repair_atact_leg_skinning() -> void:
	# Runtime skinning guard: atact.glb shipped with all 4 legs accidentally weighted to atat_body (bone 0).
	# Re-bind only leg vertices (y < 23.1, or hip discs y < 26.9 & |x| > 3.2) cleanly to the 12 leg bones!
	if _skel == null or _model_root == null:
		return
	var hull_mi: MeshInstance3D = null
	for ch in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := ch as MeshInstance3D
		if mi != null and mi.mesh != null:
			hull_mi = mi
			break
	if hull_mi == null or not (hull_mi.mesh is ArrayMesh):
		return
	var b_fl_f := _skel.find_bone("atat_fl_foot")
	if b_fl_f < 0:
		return
	# Quick probe: if fl_foot already owns vertices (e.g. atat_hoth_rigged.glb), nothing to repair!
	var mdt_chk := MeshDataTool.new()
	var has_leg_weights := false
	for si in range(hull_mi.mesh.get_surface_count()):
		if mdt_chk.create_from_surface(hull_mi.mesh as ArrayMesh, si) != OK:
			continue
		for vi in range(mdt_chk.get_vertex_count()):
			var bs := mdt_chk.get_vertex_bones(vi)
			var ws := mdt_chk.get_vertex_weights(vi)
			for k in range(bs.size()):
				if bs[k] == b_fl_f and ws[k] > 0.2:
					has_leg_weights = true
					break
			if has_leg_weights:
				break
		if has_leg_weights:
			break
	if has_leg_weights:
		return
	if _repaired_atact_mesh != null:
		hull_mi.mesh = _repaired_atact_mesh
		return

	var b_body := _b_body
	var leg_ids := {
		"fl": [_skel.find_bone("atat_fl_upper"), _skel.find_bone("atat_fl_lower"), _skel.find_bone("atat_fl_foot")],
		"fr": [_skel.find_bone("atat_fr_upper"), _skel.find_bone("atat_fr_lower"), _skel.find_bone("atat_fr_foot")],
		"rl": [_skel.find_bone("atat_rl_upper"), _skel.find_bone("atat_rl_lower"), _skel.find_bone("atat_rl_foot")],
		"rr": [_skel.find_bone("atat_rr_upper"), _skel.find_bone("atat_rr_lower"), _skel.find_bone("atat_rr_foot")],
	}
	var src_mesh := hull_mi.mesh as ArrayMesh
	var dst_mesh := ArrayMesh.new()
	for si in range(src_mesh.get_surface_count()):
		var mdt := MeshDataTool.new()
		if mdt.create_from_surface(src_mesh, si) != OK:
			continue
		var mat := src_mesh.surface_get_material(si)
		for vi in range(mdt.get_vertex_count()):
			var bs := mdt.get_vertex_bones(vi)
			var ws := mdt.get_vertex_weights(vi)
			var dom_b := 0
			var dom_w := -1.0
			for k in range(bs.size()):
				if ws[k] > dom_w:
					dom_w = ws[k]
					dom_b = bs[k]
			if dom_b != b_body:
				continue
			var v := mdt.get_vertex(vi)
			if v.y >= 26.9:
				continue
			if v.y >= 12.7 and (absf(v.x) < 3.3 or (v.z > -11.2 and v.z < 1.6)):
				continue
			var key := ("f" if v.z > -4.8 else "r") + ("l" if v.x >= 0.0 else "r")
			var ids: Array = leg_ids[key] as Array
			var tgt_b := int(ids[2]) if v.y < 2.55 else (int(ids[1]) if v.y < 12.7 else int(ids[0]))
			if tgt_b >= 0:
				var new_bs := PackedInt32Array([tgt_b, 0, 0, 0])
				var new_ws := PackedFloat32Array([1.0, 0.0, 0.0, 0.0])
				mdt.set_vertex_bones(vi, new_bs)
				mdt.set_vertex_weights(vi, new_ws)
		mdt.commit_to_surface(dst_mesh)
		if mat != null:
			dst_mesh.surface_set_material(dst_mesh.get_surface_count() - 1, mat)
	_repaired_atact_mesh = dst_mesh
	hull_mi.mesh = _repaired_atact_mesh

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
	_ragdoll_pivot.add_child(_model_root)

	_skel = _find_first_skeleton(_model_root)
	if _skel != null:
		_b_body = _skel.find_bone("atat_body")
		_b_head = _skel.find_bone("atat_neckHead")
		_b_side_gun_l = _skel.find_bone("atat_side_gun_l")
		_b_side_gun_r = _skel.find_bone("atat_side_gun_r")
		if _b_body >= 0:
			_rest_body_pos = _skel.get_bone_rest(_b_body).origin
		if _b_head >= 0:
			_rest_head_pos = _skel.get_bone_rest(_b_head).origin
		_leg_bones.clear()
		var use_skel_leg_rest := (walker_kind == "atact")
		for ls in ATAT_LEG_SPECS:
			var lname: String = str(ls["name"])
			var bi_u: int = _skel.find_bone("atat_%s_upper" % lname)
			var bi_l: int = _skel.find_bone("atat_%s_lower" % lname)
			var bi_f: int = _skel.find_bone("atat_%s_foot" % lname)
			var kdz: float = float(ls["kdz"])
			var hx_v: float = float(ls["hx"])
			var hz_v: float = float(ls["hz"])
			var hip_dy_v: float = -7.8
			var l1_v: float = sqrt(9.7 * 9.7 + kdz * kdz)
			var l2_v: float = 10.3
			var rest_ta_v: float = atan2(kdz, 9.7)
			var ankle_ry_v: float = -29.8
			if use_skel_leg_rest and bi_u >= 0 and bi_l >= 0 and bi_f >= 0:
				var u_o: Vector3 = _skel.get_bone_rest(bi_u).origin
				var l_o: Vector3 = _skel.get_bone_rest(bi_l).origin
				var f_o: Vector3 = _skel.get_bone_rest(bi_f).origin
				hx_v = u_o.x
				hip_dy_v = u_o.y
				hz_v = u_o.z
				l1_v = sqrt(l_o.y * l_o.y + l_o.z * l_o.z)
				l2_v = sqrt(f_o.y * f_o.y + f_o.z * f_o.z)
				rest_ta_v = atan2(l_o.z, maxf(0.1, -l_o.y))
				ankle_ry_v = _rest_body_pos.y + u_o.y + l_o.y + f_o.y
			_leg_bones.append({
				"upper": bi_u,
				"lower": bi_l,
				"foot": bi_f,
				"hx": hx_v,
				"hz": hz_v,
				"hip_dy": hip_dy_v,
				"ankle_rest_y": ankle_ry_v,
				"is_front": bool(ls["is_front"]),
				"is_left": bool(ls["is_left"]),
				"l1": l1_v,
				"l2": l2_v,
				"rest_thigh_a": rest_ta_v,
				"beat_start": ATAT_LEG_BEAT_STARTS[_leg_bones.size()],
			})

	_repair_atact_leg_skinning()
	_tune_walker_materials(_model_root)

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
	var use_rigged := ResourceLoader.exists(ATST_RIGGED_GLB)
	var packed: PackedScene = null
	if use_rigged:
		packed = ResourceLoader.load(ATST_RIGGED_GLB) as PackedScene
	if packed == null:
		packed = ResourceLoader.load(ATST_GLB) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load AT-ST GLB")
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "AtStModel"
	_model_root.scale = _walk_scale
	_ragdoll_pivot.add_child(_model_root)

	_skel = _find_first_skeleton(_model_root)
	_atst_has_skel = false
	_atst_leg_bones.clear()
	if _skel != null:
		_atst_b_pelvis = _skel.find_bone("atst_pelvis")
		_atst_b_head = _skel.find_bone("atst_head")
		var bl_h := _skel.find_bone("atst_l_hip")
		var br_h := _skel.find_bone("atst_r_hip")
		if _atst_b_pelvis >= 0 and _atst_b_head >= 0 and bl_h >= 0 and br_h >= 0:
			_atst_has_skel = true
			_atst_rest_pelvis_pos = _skel.get_bone_rest(_atst_b_pelvis).origin
			_atst_rest_head_pos = _skel.get_bone_rest(_atst_b_head).origin
			for side_d in [["l", 1.0], ["r", -1.0]]:
				var sname: String = str(side_d[0])
				var bi_h := _skel.find_bone("atst_%s_hip" % sname)
				var bi_k := _skel.find_bone("atst_%s_knee" % sname)
				var bi_a := _skel.find_bone("atst_%s_ankle" % sname)
				var bi_f := _skel.find_bone("atst_%s_foot" % sname)
				var hip_o := _skel.get_bone_rest(bi_h).origin if bi_h >= 0 else Vector3(float(side_d[1]) * 1.35, -0.10, 0.55)
				var v1 := _skel.get_bone_rest(bi_k).origin if bi_k >= 0 else Vector3(0.0, -0.03, -2.08)
				var v2 := _skel.get_bone_rest(bi_a).origin if bi_a >= 0 else Vector3(0.0, -2.54, -0.20)
				var v3 := _skel.get_bone_rest(bi_f).origin if bi_f >= 0 else Vector3(0.0, -1.24, 1.02)
				_atst_leg_bones.append({
					"side": sname,
					"sx": float(side_d[1]),
					"hip": bi_h,
					"knee": bi_k,
					"ankle": bi_a,
					"foot": bi_f,
					"hip_o": hip_o,
					"v1": v1,
					"v2": v2,
					"v3": v3,
					"l2": sqrt(v2.y * v2.y + v2.z * v2.z),
					"l3": sqrt(v3.y * v3.y + v3.z * v3.z),
					"a2_rest": atan2(v2.z, -v2.y),
					"a3_rest": atan2(v3.z, -v3.y),
					"foot_y_rest": _atst_rest_pelvis_pos.y + hip_o.y + v1.y + v2.y + v3.y,
					"hip_y_rest": _atst_rest_pelvis_pos.y + hip_o.y,
				})

	if not _atst_has_skel:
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

	_tune_walker_materials(_model_root)

	_atst_muzzles.clear()
	if not _atst_has_skel:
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

func _build_atte_rig() -> void:
	var packed := ResourceLoader.load(ATTE_GLB) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load %s" % ATTE_GLB)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "AtTeModel"
	_model_root.scale = _walk_scale
	_ragdoll_pivot.add_child(_model_root)

	_skel = _find_first_skeleton(_model_root)
	_atte_b_ball_l = -1
	_atte_b_ball_r = -1
	_atte_b_ball_bl = -1
	_atte_b_ball_br = -1
	_atte_b_ball_rear_l = -1
	_atte_b_ball_rear_r = -1
	_atte_ball_cd = 0.45 + float(_walker_idx % 4) * 0.16
	_atte_rear_ball_cd = 0.75 + float(_walker_idx % 3) * 0.18
	_atte_leg_chains.clear()
	_atte_pistons.clear()

	for ap_n in _model_root.find_children("*", "AnimationPlayer", true, false):
		_atte_anim = ap_n as AnimationPlayer
		break
	if _atte_anim != null:
		var alist := _atte_anim.get_animation_list()
		if "Action" in alist:
			_atte_clip_name = "Action"
		elif alist.size() > 0:
			_atte_clip_name = str(alist[0])
		if not _atte_clip_name.is_empty():
			# Seek Action t=0.0 ONCE to establish atte.glb's horizontal upright neutral pose
			# (pure GLTF rest has Hips_56 rotated 90 deg nose-up!).
			_atte_anim.play(_atte_clip_name)
			_atte_anim.speed_scale = 0.0
			_atte_anim.seek(0.0, true)
		_atte_anim.active = false

	if _skel != null:
		_skel.force_update_all_bone_transforms()
		_atte_b_hips = _skel.find_bone("Hips_56")
		_atte_b_head = _skel.find_bone("Head_21")
		_atte_b_butt = _skel.find_bone("Butt_36")
		_atte_b_turret_yaw = _skel.find_bone("Turret_12")
		if _atte_b_turret_yaw < 0:
			_atte_b_turret_yaw = _skel.find_bone("Turret_Base_Pivot_13")
		_atte_b_turret_pitch = _skel.find_bone("Turret_Barrel_11")
		if _atte_b_hips >= 0:
			_atte_rest_hips_pos = _skel.get_bone_pose_position(_atte_b_hips)
			_atte_rest_hips_q = _skel.get_bone_pose_rotation(_atte_b_hips)
		if _atte_b_head >= 0:
			_atte_rest_head_q = _skel.get_bone_pose_rotation(_atte_b_head)
		if _atte_b_butt >= 0:
			_atte_rest_butt_q = _skel.get_bone_pose_rotation(_atte_b_butt)
		if _atte_b_turret_yaw >= 0:
			_atte_rest_yaw_q = _skel.get_bone_pose_rotation(_atte_b_turret_yaw)
		if _atte_b_turret_pitch >= 0:
			_atte_rest_pitch_q = _skel.get_bone_pose_rotation(_atte_b_turret_pitch)
			_atte_rest_pitch_pos = _skel.get_bone_pose_position(_atte_b_turret_pitch)
		var b_cnt := _skel.get_bone_count()
		for bi in range(b_cnt):
			var bn := _skel.get_bone_name(bi)
			if bn.begins_with("Left_Front_Top_BallTurret_End"):
				_atte_b_ball_l = bi
			elif bn.begins_with("Left_Front_Top_BallTurret") and _atte_b_ball_l < 0:
				_atte_b_ball_l = bi
			elif bn.begins_with("Right_Front_Top_BallTurret_End"):
				_atte_b_ball_r = bi
			elif bn.begins_with("Right_Front_Top_BallTurret") and _atte_b_ball_r < 0:
				_atte_b_ball_r = bi
			elif bn.begins_with("Left_Front_Bottom_BallTurret_End"):
				_atte_b_ball_bl = bi
			elif bn.begins_with("Right_Front_Bottom_BallTurret_End"):
				_atte_b_ball_br = bi
			elif bn.begins_with("Left_Back_BallTurret_End"):
				_atte_b_ball_rear_l = bi
			elif bn.begins_with("Right_Back_BallTurret_End"):
				_atte_b_ball_rear_r = bi

		# Upright atte.glb skeleton space (at Action t=0): +X = Left, +Y = Forward, -Z = Up!
		# Alternating Tripod Gait: Group A (0.00) = LF + RM + LB; Group B (0.50) = RF + LM + RB
		var leg_defs := [
			{"id": "lf", "u": "LeftFrontLeg_5", "l": "LeftFrontLowLeg_4", "ik": "LeftFrontAnkle.IK_89", "bot": "Left_FrontFootBottom_81", "phase": 0.0, "y_ctr": 6.10, "x_tuck": 0.0, "z_gnd": -1.69, "lift": 1.10},
			{"id": "rf", "u": "RightFrontLeg_19", "l": "RightFrontLowLeg_18", "ik": "RightFrontAnkle.IK_100", "bot": "Right_FrontFootBottom_92", "phase": 0.5, "y_ctr": 6.10, "x_tuck": 0.0, "z_gnd": -1.69, "lift": 1.10},
			{"id": "lm", "u": "LeftMiddleLeg_43", "l": "LeftMiddleLowLeg_38", "ik": "LeftMiddleAnkle.IK_111", "bot": "Left_MiddleFootBottom_103", "phase": 0.5, "y_ctr": 0.0, "x_tuck": -0.35, "z_gnd": -2.07, "lift": 1.20},
			{"id": "rm", "u": "RightMiddleLeg_50", "l": "RightMiddleLowLeg_45", "ik": "RightMiddleAnkle.IK_122", "bot": "Right_MediumFootBottom_114", "phase": 0.0, "y_ctr": 0.0, "x_tuck": 0.35, "z_gnd": -2.07, "lift": 1.20},
			{"id": "lb", "u": "LeftBackLeg_23", "l": "LeftBackLowLeg_22", "ik": "LeftBackAnkle.IK_67", "bot": "Left_BackFootBottom_65", "phase": 0.0, "y_ctr": -5.10, "x_tuck": 0.0, "z_gnd": -1.69, "lift": 1.05},
			{"id": "rb", "u": "RightBackLeg_30", "l": "RightBackLowLeg_29", "ik": "RightBackAnkle.IK_78", "bot": "Right_BackFootBottom_70", "phase": 0.5, "y_ctr": -5.10, "x_tuck": 0.0, "z_gnd": -1.69, "lift": 1.05},
		]
		for ld in leg_defs:
			var bi_u := _skel.find_bone(str(ld["u"]))
			var bi_l := _skel.find_bone(str(ld["l"]))
			var bi_ik := _skel.find_bone(str(ld["ik"]))
			var bi_bot := _skel.find_bone(str(ld["bot"]))
			if bi_u < 0 or bi_l < 0 or bi_ik < 0:
				continue
			var gp_u := _skel.get_bone_global_pose(bi_u)
			var gp_l := _skel.get_bone_global_pose(bi_l)
			var gp_ik := _skel.get_bone_global_pose(bi_ik)
			var p_h := gp_u.origin
			var p_k := gp_l.origin
			var p_ik := gp_ik.origin
			var l1 := p_h.distance_to(p_k)
			var l2 := p_k.distance_to(p_ik)
			var chord := (p_ik - p_h).normalized()
			var perp := (p_k - p_h) - chord * (p_k - p_h).dot(chord)
			var pole := perp.normalized() if perp.length() > 0.01 else Vector3(0.0, 0.0, -1.0)
			var u_aim_local := (gp_u.basis.inverse() * (p_k - p_h).normalized()).normalized()
			var l_aim_local := (gp_l.basis.inverse() * (p_ik - p_k).normalized()).normalized()
			var u_base_xf := Transform3D(Basis(_skel.get_bone_pose_rotation(bi_u)), _skel.get_bone_pose_position(bi_u))
			var l_base_xf := Transform3D(Basis(_skel.get_bone_pose_rotation(bi_l)), _skel.get_bone_pose_position(bi_l))
			_atte_leg_chains.append({
				"id": str(ld["id"]),
				"u": bi_u,
				"l": bi_l,
				"ik": bi_ik,
				"bot": bi_bot,
				"par_u": _skel.get_bone_parent(bi_u),
				"u_base_xf": u_base_xf,
				"l_base_xf": l_base_xf,
				"l1": l1,
				"l2": l2,
				"pole": pole,
				"u_aim_local": u_aim_local,
				"l_aim_local": l_aim_local,
				"rest_ik_pos": Vector3(p_ik.x + float(ld["x_tuck"]), float(ld["y_ctr"]), float(ld["z_gnd"])),
				"rest_ik_q": _skel.get_bone_pose_rotation(bi_ik),
				"phase": float(ld["phase"]),
				"lift": float(ld["lift"]),
			})

		# Hydraulic piston aim pairs captured in upright Action t=0 pose!
		var piston_defs := [
			["Left_Middle_Piston_52", "Left_Middle_PistonTarget_37"],
			["Right_Middle_Piston_54", "Right_Middle_PistonTarget_44"],
			["Left_Front_MidDriver_2", "Left_Front_MidTarget_40"],
			["Right_Front_MidDriver_0", "Right_Front_MidTarget_47"],
			["Left_Back_MidDriver_25", "Left_Back_MidTarget_42"],
			["Right_Back_MidDriver_32", "Right_Back_MidTarget_49"],
		]
		for pd in piston_defs:
			var bi_p := _skel.find_bone(str(pd[0]))
			var bi_t := _skel.find_bone(str(pd[1]))
			if bi_p >= 0 and bi_t >= 0:
				var gpp := _skel.get_bone_global_pose(bi_p)
				var gpt := _skel.get_bone_global_pose(bi_t)
				var rest_d := (gpt.origin - gpp.origin)
				if rest_d.length() > 0.01:
					_atte_pistons.append({
						"p": bi_p,
						"t": bi_t,
						"par": _skel.get_bone_parent(bi_p),
						"base_xf": Transform3D(Basis(_skel.get_bone_pose_rotation(bi_p)), _skel.get_bone_pose_position(bi_p)),
						"aim_local": (gpp.basis.inverse() * rest_d.normalized()).normalized(),
					})

	_tune_walker_materials(_model_root)

func _build_atap_rig() -> void:
	var packed := ResourceLoader.load(ATAP_GLB) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load %s" % ATAP_GLB)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "AtApModel"
	_model_root.scale = _walk_scale
	# AT-AP GLB faces -Z natively; rotate PI so GroundWalker +Z matches forward cannon & stride!
	_model_root.rotation = Vector3(0.0, PI, 0.0)
	_ragdoll_pivot.add_child(_model_root)

	_skel = _find_first_skeleton(_model_root)
	if _skel != null:
		_atap_b_body = _skel.find_bone("Body_01")
		_atap_b_gun_top = _skel.find_bone("GunTop_02")
		_atap_b_gun_top_end = _skel.find_bone("GunTop_end_019")
		_atap_b_gun_bottom = _skel.find_bone("GunBottom_03")
		_atap_b_foot_l = _skel.find_bone("FootBack.L_014")
		_atap_b_foot_r = _skel.find_bone("FootBack.R_010")
		_atap_b_foot_front = _skel.find_bone("FootFront_07")

	for ap_n in _model_root.find_children("*", "AnimationPlayer", true, false):
		_atap_anim = ap_n as AnimationPlayer
		break
	if _atap_anim != null:
		for cname in _atap_anim.get_animation_list():
			var an := str(cname)
			if "Walk" in an:
				_atap_walk_clip = an
			elif "Foot Raise" in an or "Raise" in an:
				_atap_raise_clip = an
			elif "Idle" in an:
				_atap_idle_clip = an
		if not _atap_walk_clip.is_empty():
			var wa := _atap_anim.get_animation(_atap_walk_clip)
			if wa != null:
				wa.loop_mode = Animation.LOOP_LINEAR
				_atap_walk_len = maxf(0.1, wa.length)
			_atap_anim.play(_atap_walk_clip)
			_atap_anim.speed_scale = 0.0
			# Build exact 64-sample stance arc-length LUT so planted foot has ~0.00 m/s slip!
			_build_atap_arc_length_lut()
		if not _atap_raise_clip.is_empty():
			var ra := _atap_anim.get_animation(_atap_raise_clip)
			if ra != null:
				ra.loop_mode = Animation.LOOP_NONE
				_atap_raise_len = maxf(0.1, ra.length)

	_tune_walker_materials(_model_root)

func _build_atap_arc_length_lut() -> void:
	_atap_lut_t.clear()
	_atap_raw_stride = ATAP_RAW_STRIDE_PER_CYCLE
	if _atap_anim == null or _skel == null or _atap_b_foot_l < 0 or _atap_b_foot_r < 0:
		return
	var n := 128
	var pts_l: Array[Vector3] = []
	var pts_r: Array[Vector3] = []
	var min_yl := 1.0e9
	var min_yr := 1.0e9
	var sk_xf := _skel.transform
	var cur_p := _skel.get_parent()
	while cur_p != null and cur_p != _model_root:
		if cur_p is Node3D:
			sk_xf = (cur_p as Node3D).transform * sk_xf
		cur_p = cur_p.get_parent()
	for i in range(n + 1):
		var t := _atap_walk_len * float(i) / float(n)
		_atap_anim.seek(t, true)
		_skel.force_update_all_bone_transforms()
		var pl := (sk_xf * _skel.get_bone_global_pose(_atap_b_foot_l)).origin
		var pr := (sk_xf * _skel.get_bone_global_pose(_atap_b_foot_r)).origin
		pts_l.append(pl)
		pts_r.append(pr)
		min_yl = minf(min_yl, pl.y)
		min_yr = minf(min_yr, pr.y)
	var cum_s: Array[float] = [0.0]
	var total_s := 0.0
	for i in range(1, n + 1):
		var ds_l := pts_l[i].z - pts_l[i - 1].z
		var ds_r := pts_r[i].z - pts_r[i - 1].z
		var l_st := (pts_l[i].y <= min_yl + 0.032) and (pts_l[i - 1].y <= min_yl + 0.032) and ds_l > 0.0
		var r_st := (pts_r[i].y <= min_yr + 0.032) and (pts_r[i - 1].y <= min_yr + 0.032) and ds_r > 0.0
		var ds := 0.0
		if l_st and r_st:
			ds = (ds_l + ds_r) * 0.5
		elif l_st:
			ds = ds_l
		elif r_st:
			ds = ds_r
		else:
			ds = maxf(0.03, maxf(ds_l, ds_r))
		total_s += maxf(0.015, ds)
		cum_s.append(total_s)
	if total_s > 2.0:
		_atap_raw_stride = total_s
		_move_speed = (_atap_raw_stride * _walk_scale.z) / ATAP_CYCLE_PERIOD
		# Invert cum_s -> uniform u in [0..1] lookup table for exact zero-slip phase-warping!
		var j := 0
		for ui in range(n + 1):
			var target_s := total_s * float(ui) / float(n)
			while j < n - 1 and cum_s[j + 1] < target_s:
				j += 1
			var s0 := cum_s[j]
			var s1 := cum_s[j + 1]
			var frac := clampf((target_s - s0) / maxf(0.0001, s1 - s0), 0.0, 1.0)
			var t_mapped := _atap_walk_len * (float(j) + frac) / float(n)
			_atap_lut_t.append(t_mapped)

func set_atap_brace_for_test(deploy_frac: float) -> void:
	if not _is_atap():
		return
	if deploy_frac < 0.0:
		_atap_brace_forced = false
		_atap_mode = "walk"
		_atap_brace_u = 0.0
	else:
		_atap_brace_forced = true
		_atap_brace_u = clampf(deploy_frac, 0.0, 1.0)
		_atap_mode = "braced_fire" if _atap_brace_u > 0.5 else "deploying"
	_apply_atap_pose(0.0, 0.0 if _atap_brace_u > 0.01 else _move_speed, _head_yaw, _head_pitch)

func _build_spider_rig() -> void:
	var is_homing := (walker_kind == "homing_spider")
	var rigged_p := HOMING_SPIDER_RIGGED_GLB if is_homing else DWARF_SPIDER_RIGGED_GLB
	var fallback_p := HOMING_SPIDER_GLB if is_homing else DWARF_SPIDER_GLB
	var packed: PackedScene = null
	if ResourceLoader.exists(rigged_p):
		packed = ResourceLoader.load(rigged_p) as PackedScene
	if packed == null:
		packed = ResourceLoader.load(fallback_p) as PackedScene
	if packed == null:
		push_error("GroundWalker: failed to load spider GLB for %s" % walker_kind)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "HomingSpiderModel" if is_homing else "DwarfSpiderModel"
	_model_root.scale = _walk_scale
	_ragdoll_pivot.add_child(_model_root)

	_skel = _find_first_skeleton(_model_root)
	_spider_has_skel = false
	_spider_legs.clear()
	if _skel != null:
		_spider_b_body = _skel.find_bone("%s_body" % walker_kind)
		_spider_b_turret = _skel.find_bone("%s_turret" % walker_kind)
		if _spider_b_body >= 0 and _spider_b_turret >= 0:
			_spider_has_skel = true
			_spider_rest_body_pos = _skel.get_bone_rest(_spider_b_body).origin
			_spider_rest_turret_pos = _skel.get_bone_rest(_spider_b_turret).origin
			for li in range(4):
				var lname := SPIDER_LEG_NAMES[li]
				var bi_u := _skel.find_bone("%s_%s_upper" % [walker_kind, lname])
				var bi_l := _skel.find_bone("%s_%s_lower" % [walker_kind, lname])
				_spider_legs.append({
					"name": lname,
					"upper": bi_u,
					"lower": bi_l,
					"sx": 1.0 if (lname == "fl" or lname == "rl") else -1.0,
					"sz": 1.0 if (lname == "fl" or lname == "fr") else -1.0,
					"phase": SPIDER_LEG_PHASES[li],
				})

	_tune_walker_materials(_model_root)
	_build_spider_optics_and_beam(is_homing)

func _build_spider_optics_and_beam(is_homing: bool) -> void:
	# Subtle crimson photoreceptor eye & heated top dish emitter so Spider Droids read crisply through sandstorm haze
	_spider_glow_root = Node3D.new()
	_spider_glow_root.name = "SpiderOpticsRoot"
	if _spider_has_skel and _skel != null and _spider_b_turret >= 0:
		_skel.add_child(_spider_glow_root)
	elif _model_root != null:
		_spider_glow_root.position = Vector3(0.0, 3.65, 0.0) if is_homing else Vector3(0.0, 1.03, -0.35)
		_model_root.add_child(_spider_glow_root)

	var eye_mat := StandardMaterial3D.new()
	eye_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	eye_mat.albedo_color = Color(1.0, 0.22, 0.12)
	eye_mat.emission_enabled = true
	eye_mat.emission = Color(1.0, 0.16, 0.08)
	eye_mat.emission_energy_multiplier = 3.8

	var halo_mat := StandardMaterial3D.new()
	halo_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	halo_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	halo_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	halo_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	halo_mat.albedo_color = Color(1.0, 0.16, 0.08, 0.34)
	halo_mat.emission_enabled = true
	halo_mat.emission = Color(1.0, 0.14, 0.06)
	halo_mat.emission_energy_multiplier = 2.4

	var eye_r: float = 0.22 if is_homing else 0.10
	var eye_pos: Vector3 = Vector3(0.0, -0.17, 1.33) if is_homing else Vector3(0.0, 0.14, 0.39)
	var eye_sm := SphereMesh.new()
	eye_sm.radius = eye_r
	eye_sm.height = eye_r * 2.0
	eye_sm.radial_segments = 24
	eye_sm.rings = 12
	var eye_mi := MeshInstance3D.new()
	eye_mi.name = "SpiderPhotoreceptorEye"
	eye_mi.mesh = eye_sm
	eye_mi.material_override = eye_mat
	eye_mi.position = eye_pos
	eye_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_glow_root.add_child(eye_mi)

	var eye_hsm := SphereMesh.new()
	eye_hsm.radius = eye_r * 2.1
	eye_hsm.height = eye_r * 4.2
	eye_hsm.radial_segments = 24
	eye_hsm.rings = 12
	var eye_hmi := MeshInstance3D.new()
	eye_hmi.name = "SpiderPhotoreceptorHalo"
	eye_hmi.mesh = eye_hsm
	eye_hmi.material_override = halo_mat
	eye_hmi.position = eye_pos
	eye_hmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_glow_root.add_child(eye_hmi)

	if not is_homing:
		return

	# Heated crimson top dish emitter at exact measured turret-local barrel tip (-0.098, 1.801, 1.754)
	_spider_dish_mat = StandardMaterial3D.new()
	_spider_dish_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_spider_dish_mat.albedo_color = Color(1.0, 0.30, 0.16)
	_spider_dish_mat.emission_enabled = true
	_spider_dish_mat.emission = Color(1.0, 0.18, 0.10)
	_spider_dish_mat.emission_energy_multiplier = 2.8

	var dish_pos := Vector3(-0.098, 1.801, 1.754)
	var dish_sm := SphereMesh.new()
	dish_sm.radius = 0.22
	dish_sm.height = 0.44
	dish_sm.radial_segments = 24
	dish_sm.rings = 12
	var dish_mi := MeshInstance3D.new()
	dish_mi.name = "HomingSpiderDishEmitter"
	dish_mi.mesh = dish_sm
	dish_mi.material_override = _spider_dish_mat
	dish_mi.position = dish_pos
	dish_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_glow_root.add_child(dish_mi)

	var dish_hsm := SphereMesh.new()
	dish_hsm.radius = 0.56
	dish_hsm.height = 1.12
	dish_hsm.radial_segments = 24
	dish_hsm.rings = 12
	var dish_hmi := MeshInstance3D.new()
	dish_hmi.name = "HomingSpiderDishHalo"
	dish_hmi.mesh = dish_hsm
	dish_hmi.material_override = halo_mat
	dish_hmi.position = dish_pos
	dish_hmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_glow_root.add_child(dish_hmi)

	# Episode II iconic sustained crimson dish-laser beam (pulsing core + soft additive glow sheath)
	_spider_beam_root = Node3D.new()
	_spider_beam_root.name = "HomingSpiderDishLaserBeam"
	_spider_beam_root.top_level = true
	_spider_beam_root.visible = false
	add_child(_spider_beam_root)

	_spider_beam_core_mat = StandardMaterial3D.new()
	_spider_beam_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_spider_beam_core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_spider_beam_core_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_spider_beam_core_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_spider_beam_core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_spider_beam_core_mat.albedo_color = Color(1.0, 0.78, 0.70, 0.96)
	_spider_beam_core_mat.emission_enabled = true
	_spider_beam_core_mat.emission = Color(1.0, 0.24, 0.14)
	_spider_beam_core_mat.emission_energy_multiplier = 6.5

	var core_cm := CylinderMesh.new()
	core_cm.top_radius = 0.24
	core_cm.bottom_radius = 0.28
	core_cm.height = 1.0
	core_cm.radial_segments = 24
	core_cm.cap_top = false
	core_cm.cap_bottom = false
	_spider_beam_core = MeshInstance3D.new()
	_spider_beam_core.name = "DishBeamCore"
	_spider_beam_core.mesh = core_cm
	_spider_beam_core.material_override = _spider_beam_core_mat
	_spider_beam_core.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	_spider_beam_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_beam_root.add_child(_spider_beam_core)

	_spider_beam_sheath_mat = StandardMaterial3D.new()
	_spider_beam_sheath_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_spider_beam_sheath_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_spider_beam_sheath_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_spider_beam_sheath_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_spider_beam_sheath_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_spider_beam_sheath_mat.albedo_color = Color(1.0, 0.14, 0.08, 0.42)
	_spider_beam_sheath_mat.emission_enabled = true
	_spider_beam_sheath_mat.emission = Color(1.0, 0.12, 0.06)
	_spider_beam_sheath_mat.emission_energy_multiplier = 3.2

	var sheath_cm := CylinderMesh.new()
	sheath_cm.top_radius = 0.78
	sheath_cm.bottom_radius = 0.92
	sheath_cm.height = 1.0
	sheath_cm.radial_segments = 24
	sheath_cm.cap_top = false
	sheath_cm.cap_bottom = false
	_spider_beam_sheath = MeshInstance3D.new()
	_spider_beam_sheath.name = "DishBeamGlowSheath"
	_spider_beam_sheath.mesh = sheath_cm
	_spider_beam_sheath.material_override = _spider_beam_sheath_mat
	_spider_beam_sheath.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	_spider_beam_sheath.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spider_beam_root.add_child(_spider_beam_sheath)

func _build_muzzle_flashes() -> void:
	var qm := SphereMesh.new()
	var flash_r := 1.25
	if walker_kind == "atat":
		flash_r = 2.4
	elif walker_kind == "atact":
		flash_r = 1.65
	elif _is_atte():
		flash_r = 1.95
	elif _is_atap():
		flash_r = 1.85
	elif walker_kind == "homing_spider":
		flash_r = 0.92
	elif walker_kind == "dwarf_spider":
		flash_r = 0.46
	elif walker_kind == "atst":
		flash_r = 0.56
	qm.radius = flash_r
	qm.height = qm.radius * 2.0
	qm.radial_segments = 10
	qm.rings = 6
	var fcol := Color(0.24, 0.76, 1.0, 0.94) if (_is_atte() or _is_atap()) else Color(1.0, 0.28, 0.16, 0.92)
	var fmat := StandardMaterial3D.new()
	fmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	fmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	fmat.albedo_color = fcol
	fmat.emission_enabled = true
	fmat.emission = Color(fcol.r, fcol.g, fcol.b)
	fmat.emission_energy_multiplier = 4.5
	var fcount := 1 if (_is_atte() or _is_atap() or _is_spider()) else 2
	for i in range(fcount):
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
	elif _is_atte():
		var hull := CollisionShape3D.new()
		var sb := BoxShape3D.new()
		sb.size = Vector3(18.0, 14.0, 36.0)
		hull.shape = sb
		hull.position = Vector3(0.0, 8.0, 0.0)
		_col_body.add_child(hull)
		_col_standing_shapes.append(hull)

		_col_wreck_shape = CollisionShape3D.new()
		var wb := BoxShape3D.new()
		wb.size = Vector3(20.0, 10.0, 36.0)
		_col_wreck_shape.shape = wb
		_col_wreck_shape.position = Vector3(0.0, 5.0, 0.0)
		_col_wreck_shape.disabled = true
		_col_body.add_child(_col_wreck_shape)
	elif _is_atap():
		var hull := CollisionShape3D.new()
		var sb := BoxShape3D.new()
		sb.size = Vector3(11.0, 24.0, 14.0)
		hull.shape = sb
		hull.position = Vector3(0.0, 12.5, 0.0)
		_col_body.add_child(hull)
		_col_standing_shapes.append(hull)

		_col_wreck_shape = CollisionShape3D.new()
		var wb := BoxShape3D.new()
		wb.size = Vector3(14.0, 7.5, 14.0)
		_col_wreck_shape.shape = wb
		_col_wreck_shape.position = Vector3(0.0, 3.8, 0.0)
		_col_wreck_shape.disabled = true
		_col_body.add_child(_col_wreck_shape)
	elif _is_spider():
		var is_h := (walker_kind == "homing_spider")
		var hull := CollisionShape3D.new()
		var sb := BoxShape3D.new()
		sb.size = Vector3(11.0, 13.5, 11.0) if is_h else Vector3(5.0, 6.0, 5.0)
		hull.shape = sb
		hull.position = Vector3(0.0, 6.8 if is_h else 3.0, 0.0)
		_col_body.add_child(hull)
		_col_standing_shapes.append(hull)

		_col_wreck_shape = CollisionShape3D.new()
		var wb := BoxShape3D.new()
		wb.size = Vector3(12.5, 6.0, 12.5) if is_h else Vector3(5.4, 2.8, 5.4)
		_col_wreck_shape.shape = wb
		_col_wreck_shape.position = Vector3(0.0, 3.0 if is_h else 1.4, 0.0)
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

func _init_ragdoll_profile() -> void:
	_build_ragdoll_probes(Vector3(0.0, 0.0, 1.0))

func _build_ragdoll_probes(push_loc: Vector3) -> void:
	_rd_probes.clear()
	var long_bias := clampf(absf(push_loc.z) - absf(push_loc.x) * 0.5, 0.0, 1.0)
	if _is_quadruped():
		var qs: float = 0.80 if walker_kind == "atat" else 1.0
		_rd_com_local = Vector3(0.0, 44.0, 0.0) * qs
		_rd_inertia = Vector3(260.0, 290.0, 160.0) * (qs * qs)
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				var zp: float = 15.0 if sz > 0.0 else -16.0
				_rd_probes.append(Vector3(sx * 9.5, 34.0, zp) * qs)
				_rd_probes.append(Vector3(sx * 9.0, 64.0, zp) * qs)
		_rd_probes.append(Vector3(0.0, 56.0, 22.0) * qs)
	elif _is_atte():
		_rd_com_local = Vector3(0.0, 8.2, 0.0)
		_rd_inertia = Vector3(72.0, 88.0, 46.0)
		var bz: float = 8.2 if long_bias > 0.35 else 12.5
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				_rd_probes.append(Vector3(sx * 7.6, 4.4, sz * bz))
				_rd_probes.append(Vector3(sx * 6.8, 12.8, sz * (bz + 1.5)))
	elif _is_atap():
		_rd_com_local = Vector3(0.0, 14.5, 0.0)
		_rd_inertia = Vector3(36.0, 32.0, 28.0)
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				_rd_probes.append(Vector3(sx * 4.5, 9.5, 4.0 if sz > 0.0 else -4.0))
				_rd_probes.append(Vector3(sx * 4.2, 23.0, 6.5 if sz > 0.0 else -3.5))
	elif walker_kind == "homing_spider":
		_rd_com_local = Vector3(0.0, 6.9, 0.0)
		_rd_inertia = Vector3(16.0, 16.0, 16.0)
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				_rd_probes.append(Vector3(sx * 3.3, 3.3, sz * 3.3))
				_rd_probes.append(Vector3(sx * 3.0, 10.5, sz * 3.0))
	elif walker_kind == "dwarf_spider":
		_rd_com_local = Vector3(0.0, 2.7, -0.6)
		_rd_inertia = Vector3(6.0, 6.0, 6.0)
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				_rd_probes.append(Vector3(sx * 1.3, 1.3, sz * 1.3 - 0.5))
				_rd_probes.append(Vector3(sx * 1.1, 4.9, sz * 1.1 - 0.5))
	else:
		_rd_com_local = Vector3(0.0, 13.8, 0.5)
		_rd_inertia = Vector3(28.0, 24.0, 22.0)
		for sx in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				_rd_probes.append(Vector3(sx * 3.6, 9.4, 3.0 if sz > 0.0 else -3.4))
				_rd_probes.append(Vector3(sx * 3.8, 20.8, 6.0 if sz > 0.0 else -2.2))

# ---------------------------------------------------------------------------
# Film-Reference Biomechanical Gaits & Zero-Slip Analytical IK Solvers
# ---------------------------------------------------------------------------

func _apply_atact_pose(walk_phase: float, stride_amp: float, head_yaw: float, head_pitch: float) -> void:
	if _skel == null or _b_body < 0 or _b_head < 0:
		return
	var amp := clampf(stride_amp, 0.0, 1.0)
	var tow := clampf(_tow_cinch, 0.0, 1.0)
	var is_atact := (walker_kind == "atact")

	# Phil Tippett 4-beat lateral gait: RL(0.00) -> FL(0.25) -> RR(0.50) -> FR(0.75)
	# Duty factor = 0.75 (3 legs ALWAYS firmly planted; 1 leg executes 4-stage mechanical swing!)
	var u := fposmod(walk_phase / TAU, 1.0)
	var stance_dur: float = ATAT_STANCE_FRAC
	var half_stride: float = (ATACT_HALF_STRIDE_RAW if is_atact else ATAT_HALF_STRIDE_RAW) * amp
	var lift_max: float = (5.35 if is_atact else 4.45) * amp

	var slot_u := fposmod(u * 4.0, 1.0)
	var active_beat := int(floorf(u * 4.0))
	# Beat 0=RL(rear), 1=FL(front), 2=RR(rear), 3=FR(front)
	var active_is_front := (active_beat == 1 or active_beat == 3)

	# Weight shifts smoothly AWAY from whichever lateral pair is swinging:
	# RL(0.75..1.00) & FL(0.00..0.25) are LEFT -> centered at u=0.00 -> cos(u * TAU) > 0!
	# RR(0.25..0.50) & FR(0.50..0.75) are RIGHT -> centered at u=0.50 -> cos(u * TAU) < 0!
	var side_shift := tanh(cos(u * TAU) * 2.1)
	# Decisive hydraulic compression dip right after each foot slams down at slot_u = 0.0!
	var stomp_pulse := exp(-slot_u * 10.5) * _smoothstep(0.0, 0.055, slot_u)

	var body_drop := 0.62 * amp
	var stomp_dip := -0.36 * amp * stomp_pulse
	var body_heave := sin(slot_u * PI) * 0.14 * amp + stomp_dip
	var body_x := -side_shift * 0.48 * amp
	var body_y_off := -body_drop + body_heave
	var body_z := -sin(slot_u * TAU) * 0.16 * amp
	var stag_k := clampf(_stagger_t / 0.45, 0.0, 1.0)
	var stag_osc := sin(stag_k * PI * 3.0) * stag_k
	# Subtle earth-shaking pitch shudder (+/- 1.2 deg) & lateral weight-transfer roll (+/- 1.6 deg)
	var body_pitch := (0.021 if active_is_front else -0.017) * amp * stomp_pulse + sin(u * TAU * 2.0) * 0.008 * amp + _stagger_pitch * stag_osc
	var body_roll := side_shift * 0.028 * amp + sin(walk_phase * 5.2) * 0.042 * tow + _stagger_roll * stag_osc

	# Articulated neck/head counter-stabilization (0.45x counter-pitch, 0.50x counter-roll)
	# + sharp chin heavy-blaster recoil kickback! Head NEVER pitches upward (0..+20 deg invariant!).
	var rec_k := clampf(_recoil_t / 0.28, 0.0, 1.0)
	var rec_kick := rec_k * rec_k
	var hy_cl := clampf(head_yaw, -ATAT_MAX_HEAD_YAW, ATAT_MAX_HEAD_YAW)
	var hp_cl := clampf(head_pitch, ATAT_MIN_HEAD_PITCH, ATAT_MAX_HEAD_PITCH)
	var eff_hp := clampf(hp_cl - body_pitch * 0.45 + rec_kick * 0.035, ATAT_MIN_HEAD_PITCH, ATAT_MAX_HEAD_PITCH)
	_skel.set_bone_pose_position(_b_head, _rest_head_pos + Vector3(0.0, -stomp_dip * 0.42, -rec_kick * 1.45))
	_skel.set_bone_pose_rotation(
		_b_head,
		_quat_yxz(ATAT_REST_HEAD_PITCH + eff_hp, hy_cl, -body_roll * 0.50)
	)
	var sg_q := _quat_yxz(_side_gun_pitch, 0.0, 0.0)
	if _b_side_gun_l >= 0:
		_skel.set_bone_pose_rotation(_b_side_gun_l, sg_q)
	if _b_side_gun_r >= 0:
		_skel.set_bone_pose_rotation(_b_side_gun_r, sg_q)

	_live_body_pos_off = Vector3(body_x, body_y_off, body_z)
	_live_body_rot = Vector3(body_pitch, 0.0, body_roll)
	_skel.set_bone_pose_position(_b_body, _rest_body_pos + _live_body_pos_off)
	_skel.set_bone_pose_rotation(_b_body, _quat_xyz(body_pitch, 0.0, body_roll))

	var cos_p := cos(body_pitch)
	var sin_p := sin(body_pitch)
	var sin_r := sin(body_roll)
	var sy_inv := 1.0 / maxf(0.45, _walk_scale.y)
	var cy_w := cos(_yaw)
	var sy_w := sin(_yaw)

	if _live_leg_angles.size() != _leg_bones.size():
		_live_leg_angles.resize(_leg_bones.size())

	for li in range(_leg_bones.size()):
		var lb: Dictionary = _leg_bones[li]
		# leg_u = 0.00 is exact stomp plant! 0.00..0.75 stance, 0.75..1.00 3-stage Phil Tippett swing!
		var leg_u := fposmod(u - float(lb["beat_start"]) + 1.0, 1.0)
		var z_norm: float = 0.0
		var foot_lift_y: float = 0.0
		var toe_pitch: float = 0.0
		if leg_u < stance_dur:
			# 0.00..0.75 Stance Phase: strictly linear backward sweep -> 0.000 m/s foot slip!
			var st_u := leg_u / stance_dur
			z_norm = 1.0 - 2.0 * st_u
			foot_lift_y = 0.0
			toe_pitch = 0.0
		elif leg_u < 0.82:
			# 0.75..0.82 Hydraulic Lift & Ankle Cock: toe drops, knee breaks cleanly above snow/lagoon!
			var s_l := (leg_u - stance_dur) / (0.82 - stance_dur)
			var l_k := _smoothstep(0.0, 1.0, s_l)
			z_norm = lerpf(-1.0, -0.84, s_l * s_l)
			foot_lift_y = l_k * 0.86 * lift_max
			toe_pitch = 0.30 * l_k * amp
		elif leg_u < 0.94:
			# 0.82..0.94 Heavy Pendulum Forward Swing + Mechanical Dwell at full reach!
			var s_sw := (leg_u - 0.82) / 0.12
			var z_prog := _smoothstep(0.0, 0.82, s_sw)
			var dwell_settle := _smoothstep(0.82, 1.0, s_sw)
			z_norm = lerpf(-0.84, 1.03, z_prog) - 0.03 * dwell_settle
			var arch := lerpf(0.86, 1.0, sin(clampf(s_sw * 1.35, 0.0, 1.0) * PI * 0.5))
			var hover_drop := lerpf(1.0, 0.44, _smoothstep(0.62, 1.0, s_sw))
			foot_lift_y = arch * hover_drop * lift_max
			toe_pitch = lerpf(0.28, -0.05, _smoothstep(0.14, 0.86, s_sw)) * amp
		else:
			# 0.94..1.00 Decisive Earth-Shaking Vertical Stomp Plant squarely onto landing zone!
			var s_st := (leg_u - 0.94) / 0.06
			z_norm = 1.0
			foot_lift_y = 0.44 * (1.0 - pow(s_st, 1.35)) * lift_max
			toe_pitch = lerpf(-0.05, 0.0, s_st) * amp

		var hx: float = float(lb["hx"])
		var hz: float = float(lb["hz"])
		var hip_dy: float = float(lb.get("hip_dy", -7.8))
		var ankle_rest_y: float = float(lb.get("ankle_rest_y", -29.8))
		var l1: float = float(lb["l1"])
		var l2: float = float(lb["l2"])
		var rest_ta: float = float(lb["rest_thigh_a"])

		var hip_wy := _rest_body_pos.y + body_y_off + (hip_dy * cos_p - hz * sin_p) + hx * sin_r
		var hip_wz := body_z + (hip_dy * sin_p + hz * cos_p)
		var tgt_az := hz + z_norm * half_stride
		# Per-foot world terrain height conforming so all 4 feet plant flush on Hoth/Jakku slopes!
		var foot_g_off := 0.0
		if _ground_fn.is_valid():
			var lx_w := hx * _walk_scale.x
			var lz_w := tgt_az * _walk_scale.z
			var fx_w := _ground_pos.x + lx_w * cy_w + lz_w * sy_w
			var fz_w := _ground_pos.z - lx_w * sy_w + lz_w * cy_w
			var fy_w := _sample_ground(fx_w, fz_w)
			if not _snow_mode:
				fy_w = maxf(_water_y - 3.6, fy_w)
			foot_g_off = clampf((fy_w - _ground_pos.y) * sy_inv, -4.6, 4.6)
		var tgt_ay := ankle_rest_y + foot_lift_y + foot_g_off
		var dz := tgt_az - hip_wz
		var dy_down := maxf(4.0, hip_wy - tgt_ay)
		var d := clampf(sqrt(dz * dz + dy_down * dy_down), absf(l1 - l2) + 0.6, l1 + l2 - 0.06)

		var base_a := atan2(dz, dy_down)
		var cos_b := clampf((l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d), -1.0, 1.0)
		var alpha1 := base_a + acos(cos_b)
		var knee_z := l1 * sin(alpha1)
		var knee_d := l1 * cos(alpha1)
		var alpha2 := atan2(dz - knee_z, dy_down - knee_d)

		var rx1 := rest_ta - alpha1 - body_pitch
		var rx2 := -alpha2 - body_pitch - rx1
		var rx_ft := -(body_pitch + rx1 + rx2) + toe_pitch

		var tow_roll := (-1.0 if bool(lb["is_left"]) else 1.0) * tow * 0.16
		var tow_in_pitch := (-1.0 if bool(lb["is_front"]) else 1.0) * tow * 0.18
		var u_rx := rx1 + tow_in_pitch
		var u_rz := tow_roll - body_roll
		var f_rx := rx_ft - tow_in_pitch * 0.6
		var f_rz := -tow_roll * 0.7

		_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(u_rx, 0.0, u_rz))
		_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(rx2, 0.0, 0.0))
		_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(f_rx, 0.0, f_rz))
		_live_leg_angles[li] = {"ux": u_rx, "uy": 0.0, "uz": u_rz, "lx": rx2, "lz": 0.0, "fx": f_rx, "fz": f_rz}

static func _rot_x_yz(v: Vector3, ang: float) -> Vector2:
	var c := cos(ang)
	var s := sin(ang)
	return Vector2(v.y * c - v.z * s, v.y * s + v.z * c)

func _apply_atst_pose(walk_phase: float, stride_amp: float, head_yaw: float, head_pitch: float) -> void:
	if _model_root == null:
		return
	var amp := clampf(stride_amp, 0.0, 1.0)
	var u := fposmod(walk_phase / TAU, 1.0)

	if _atst_has_skel and _skel != null and _atst_leg_bones.size() == 2:
		# Exact analytical reverse-knee 2-bone IK chicken-walker stride (0.000 m/s foot slip!)
		# Left leg stomps at u=0.00 (stance 0.00..0.52, swing 0.52..1.00); Right at u=0.50!
		var slot_u := fposmod(u * 2.0, 1.0)
		var stomp_pulse := exp(-slot_u * 10.0) * _smoothstep(0.0, 0.075, slot_u)
		var stag_k := clampf(_stagger_t / 0.42, 0.0, 1.0)
		var stag_osc := sin(stag_k * PI * 3.0) * stag_k
		var rec_k := clampf(_recoil_t / 0.24, 0.0, 1.0)

		# Signature AT-ST hip sway (+/- 3.8 deg roll), brisk vertical bounce (+/- 0.45m world),
		# agile forward crouch & snappy pelvis counter-yaw!
		var pel_drop := -0.44 * amp
		var pel_bob := sin(slot_u * PI) * 0.20 * amp - 0.16 * amp * stomp_pulse
		var pel_y_off := pel_drop + pel_bob
		var weight_l := sin(u * TAU) # >0 when Left(0.0..0.5) in stance; <0 when Right(0.5..1.0) in stance
		var pel_x_off := weight_l * 0.24 * amp
		var pel_z_off := -cos(slot_u * TAU) * 0.08 * amp
		var pel_pitch := 0.042 * amp + sin(slot_u * TAU) * 0.034 * amp + 0.032 * stomp_pulse * amp + _stagger_pitch * stag_osc
		var pel_yaw := -cos(u * TAU) * 0.068 * amp
		var pel_roll := -weight_l * 0.066 * amp + _stagger_roll * stag_osc

		_live_body_pos_off = Vector3(pel_x_off, pel_y_off, pel_z_off)
		_live_body_rot = Vector3(pel_pitch, pel_yaw, pel_roll)
		var pel_pos := _atst_rest_pelvis_pos + _live_body_pos_off
		var pel_q := _quat_xyz(pel_pitch, pel_yaw, pel_roll)
		var pel_b := Basis(pel_q)
		_skel.set_bone_pose_position(_atst_b_pelvis, pel_pos)
		_skel.set_bone_pose_rotation(_atst_b_pelvis, pel_q)

		# Cocky counter-stabilized AT-ST head turret + rapid alternating twin chin-blaster kickback!
		var rec_kick := rec_k * rec_k
		var head_rec_yaw := _atst_fire_side * rec_kick * 0.035
		_skel.set_bone_pose_position(_atst_b_head, _atst_rest_head_pos + Vector3(0.0, -pel_bob * 0.30, -rec_kick * 0.22))
		_skel.set_bone_pose_rotation(
			_atst_b_head,
			_quat_yxz(head_pitch - pel_pitch * 0.55 - rec_kick * 0.04, head_yaw - pel_yaw * 0.65 + head_rec_yaw, -pel_roll * 0.68)
		)

		var half_stride := ATST_HALF_STRIDE_RAW * amp
		var lift_max := 1.72 * amp
		var z_center := -0.82
		var sy_inv := 1.0 / maxf(0.45, _walk_scale.y)
		var cy_w := cos(_yaw)
		var sy_w := sin(_yaw)

		if _live_leg_angles.size() != 2:
			_live_leg_angles.resize(2)

		for li in range(2):
			var lb: Dictionary = _atst_leg_bones[li]
			var leg_u := fposmod(u - (0.0 if li == 0 else 0.5) + 1.0, 1.0)
			var z_norm: float = 0.0
			var foot_lift: float = 0.0
			var toe_pitch: float = 0.0
			var hip_world_rx: float = 0.0

			if leg_u < ATST_STANCE_FRAC:
				# Strict linear backward foot sweep -> 0.000 m/s foot slip!
				var st_u := leg_u / ATST_STANCE_FRAC
				z_norm = 1.0 - 2.0 * st_u
				foot_lift = 0.0
				toe_pitch = 0.0
				hip_world_rx = lerpf(-0.28, 0.20, st_u) * amp
			else:
				# Crisp reverse-knee chicken-walker spring lift & forward whip!
				var sw_u := (leg_u - ATST_STANCE_FRAC) / (1.0 - ATST_STANCE_FRAC)
				z_norm = -1.0 + 2.0 * _smoothstep(0.10, 0.88, sw_u)
				var lift_curve := _smoothstep(0.0, 0.24, sw_u) * (1.0 - pow(_smoothstep(0.64, 1.0, sw_u), 1.65))
				foot_lift = lift_curve * lift_max
				toe_pitch = 0.36 * lift_curve * (1.0 - sw_u * 0.65) * amp
				hip_world_rx = (lerpf(0.20, -0.28, _smoothstep(0.08, 0.90, sw_u)) + 0.14 * lift_curve) * amp

			var hip_o: Vector3 = lb["hip_o"] as Vector3
			var hip_skel := pel_pos + pel_b * hip_o
			var v1: Vector3 = lb["v1"] as Vector3
			var l2: float = float(lb["l2"])
			var l3: float = float(lb["l3"])
			var a2_rest: float = float(lb["a2_rest"])
			var a3_rest: float = float(lb["a3_rest"])
			var foot_y_rest: float = float(lb["foot_y_rest"])

			var tgt_z := z_center + z_norm * half_stride
			var foot_g_off := 0.0
			if _ground_fn.is_valid():
				var lx_w := hip_skel.x * _walk_scale.x
				var lz_w := tgt_z * _walk_scale.z
				var fx_w := _ground_pos.x + lx_w * cy_w + lz_w * sy_w
				var fz_w := _ground_pos.z - lx_w * sy_w + lz_w * cy_w
				var fy_w := _sample_ground(fx_w, fz_w)
				if not _snow_mode:
					fy_w = maxf(_water_y - 1.6, fy_w)
				foot_g_off = clampf((fy_w - _ground_pos.y) * sy_inv, -1.2, 1.2)
			var tgt_y := foot_y_rest + foot_lift + foot_g_off

			# Hip -> Knee via exact sagittal plane lock (cancels pel_yaw/pel_roll so planted foot has 0.00m slip!)
			var k_off := _rot_x_yz(v1, hip_world_rx)
			var knee_y := hip_skel.y + k_off.x
			var knee_z := hip_skel.z + k_off.y
			var dy_down := knee_y - tgt_y
			var dz := tgt_z - knee_z
			var d := clampf(sqrt(dy_down * dy_down + dz * dz), absf(l2 - l3) + 0.14, l2 + l3 - 0.03)
			var base_a := atan2(dz, dy_down)
			var cos_b := clampf((l2 * l2 + d * d - l3 * l3) / (2.0 * l2 * d), -1.0, 1.0)
			var alpha2 := base_a - acos(cos_b) # Reverse knee: ankle joint angles BACKWARD (-Z)!
			var ank_z := knee_z + l2 * sin(alpha2)
			var ank_y := knee_y - l2 * cos(alpha2)
			var alpha3 := atan2(tgt_z - ank_z, ank_y - tgt_y)

			var hip_local_q := (pel_q.inverse() * _quat_xyz(hip_world_rx, 0.0, 0.0)).normalized()
			var world_rx2 := a2_rest - alpha2
			var world_rx3 := a3_rest - alpha3
			var k_rx := world_rx2 - hip_world_rx
			var a_rx := world_rx3 - world_rx2
			var f_rx := -world_rx3 + toe_pitch

			_skel.set_bone_pose_rotation(int(lb["hip"]), hip_local_q)
			_skel.set_bone_pose_rotation(int(lb["knee"]), _quat_xyz(k_rx, 0.0, 0.0))
			_skel.set_bone_pose_rotation(int(lb["ankle"]), _quat_xyz(a_rx, 0.0, 0.0))
			_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(f_rx, 0.0, 0.0))
			_atst_cur_leg_rx[li] = hip_world_rx + k_rx
			_live_leg_angles[li] = {"hx": hip_world_rx - pel_pitch, "hz": -pel_roll, "kx": k_rx, "ax": a_rx, "fx": f_rx}
		return

	# Unrigged 4-node fallback (atst.glb) with FIXED forward-swing lift sign!
	var s := sin(walk_phase)
	var cs := cos(walk_phase)
	var bob := absf(s) * 0.24 * amp
	var sway_z := s * 0.062 * amp
	var pitch_x := sin(walk_phase * 2.0) * 0.036 * amp
	var lift_l := maxf(0.0, -cs) * 0.36 * amp
	var lift_r := maxf(0.0, cs) * 0.36 * amp

	_model_root.position = Vector3.ZERO
	_model_root.rotation = Vector3.ZERO
	if _atst_pelvis != null:
		_atst_pelvis.position.y = _rest_pelvis_y + bob
		_atst_pelvis.rotation = Vector3(pitch_x, s * 0.06 * amp, sway_z)
	if _atst_leg_l != null:
		_atst_leg_l.position.y = _rest_leg_l_y + bob * 0.65 + lift_l
		_atst_leg_l.rotation = Vector3(s * 0.48 * amp, 0.0, -sway_z * 0.5)
		_atst_cur_leg_rx[0] = _atst_leg_l.rotation.x
	if _atst_leg_r != null:
		_atst_leg_r.position.y = _rest_leg_r_y + bob * 0.65 + lift_r
		_atst_leg_r.rotation = Vector3(-s * 0.48 * amp, 0.0, -sway_z * 0.5)
		_atst_cur_leg_rx[1] = _atst_leg_r.rotation.x
	if _atst_head != null:
		_atst_head.position.y = _rest_head_y + bob
		_atst_head.quaternion = _quat_yxz(head_pitch + pitch_x * 0.5, head_yaw, sway_z * 0.6)
	if _live_leg_angles.size() != 2:
		_live_leg_angles.resize(2)
	_live_leg_angles[0] = {"hx": _atst_cur_leg_rx[0], "hz": -sway_z * 0.5, "kx": 0.0, "ax": 0.0, "fx": 0.0}
	_live_leg_angles[1] = {"hx": _atst_cur_leg_rx[1], "hz": -sway_z * 0.5, "kx": 0.0, "ax": 0.0, "fx": 0.0}

func _apply_atte_pose(dt: float, cur_spd: float, turret_yaw: float, turret_pitch: float) -> void:
	_atte_cur_speed = cur_spd
	if _skel == null:
		return

	var u := fposmod(_walk_phase / TAU, 1.0)
	var amp := clampf(cur_spd / maxf(0.5, _move_speed), 0.0, 1.0)
	if amp < 0.05 and _waypoints.size() <= 1:
		amp = 1.0
	var slot_u := fposmod(u * 2.0, 1.0)
	var tripod_pulse := exp(-slot_u * 9.5) * _smoothstep(0.0, 0.06, slot_u)
	var rec_k := clampf(_recoil_t / 0.30, 0.0, 1.0)
	var rec_kick := rec_k * rec_k
	var stag_k := clampf(_stagger_t / 0.45, 0.0, 1.0)
	var stag_osc := sin(stag_k * PI * 3.0) * stag_k

	# 1. Heavy low-slung armored chassis stance + articulated center torso flex over canyon terrain!
	# Upright atte.glb skeleton space (at Action t=0): +X = left, +Y = forward, -Z = up!
	var hips_drop := 0.42 * amp
	var hips_heave := sin(slot_u * PI) * 0.08 * amp - 0.12 * amp * tripod_pulse
	var body_roll := sin(u * TAU) * 0.015 * amp + _stagger_roll * stag_osc
	var body_pitch := sin(slot_u * TAU) * 0.012 * amp - rec_kick * 0.032 + _stagger_pitch * stag_osc
	if _atte_b_hips >= 0:
		_skel.set_bone_pose_position(_atte_b_hips, _atte_rest_hips_pos + Vector3(0.0, 0.0, hips_drop - hips_heave))
		_skel.set_bone_pose_rotation(_atte_b_hips, _atte_rest_hips_q * Quaternion(Vector3.RIGHT, body_pitch) * Quaternion(Vector3.BACK, body_roll))

	# Center torso flex joint (Head_21 front cab & Butt_36 rear troop hull pitch subtly across slopes!)
	var flex_p := _atte_torso_flex + sin(u * TAU * 2.0) * 0.010 * amp
	if _atte_b_head >= 0:
		_skel.set_bone_pose_rotation(_atte_b_head, _atte_rest_head_q * Quaternion(Vector3.BACK, flex_p * 0.55 - rec_kick * 0.025))
	if _atte_b_butt >= 0:
		_skel.set_bone_pose_rotation(_atte_b_butt, _atte_rest_butt_q * Quaternion(Vector3.BACK, flex_p * 0.45))

	# Dorsal heavy mass-driver cannon aim + sharp recoil kickback!
	if _atte_b_turret_yaw >= 0:
		var yaw_cl := clampf(turret_yaw, -1.35, 1.35)
		_skel.set_bone_pose_rotation(_atte_b_turret_yaw, _atte_rest_yaw_q * Quaternion(Vector3.UP, yaw_cl))
	if _atte_b_turret_pitch >= 0 and _atte_b_turret_pitch != _atte_b_turret_yaw:
		var pitch_cl := clampf(-turret_pitch + rec_kick * 0.075, -0.35, 0.48)
		_skel.set_bone_pose_rotation(_atte_b_turret_pitch, _atte_rest_pitch_q * Quaternion(Vector3.BACK, pitch_cl))
		_skel.set_bone_pose_position(_atte_b_turret_pitch, _atte_rest_pitch_pos + Vector3(-rec_kick * 0.72, 0.0, 0.0))

	_skel.force_update_all_bone_transforms()

	# 2. Exact 6-Leg Alternating Tripod 3D 2-Bone IK (0.000 m/s foot slip, 3+ claws always planted!)
	var half_stride := ATTE_HALF_STRIDE_RAW * amp
	var sy_inv := 1.0 / maxf(0.45, _walk_scale.y)
	var cy_w := cos(_yaw)
	var sy_w := sin(_yaw)

	for lc in _atte_leg_chains:
		var leg_u := fposmod(u - float(lc["phase"]) + 1.0, 1.0)
		var f_norm: float = 0.0 # +1 = forward (+Y in skel), -1 = aft (-Y in skel)
		var lift_up: float = 0.0
		var toe_tilt: float = 0.0
		if leg_u < ATTE_STANCE_FRAC:
			var st_u := leg_u / ATTE_STANCE_FRAC
			f_norm = 1.0 - 2.0 * st_u
			lift_up = 0.0
			toe_tilt = 0.0
		else:
			var sw_u := (leg_u - ATTE_STANCE_FRAC) / (1.0 - ATTE_STANCE_FRAC)
			f_norm = -1.0 + 2.0 * _smoothstep(0.08, 0.86, sw_u)
			var lift_k := _smoothstep(0.0, 0.25, sw_u) * (1.0 - pow(_smoothstep(0.65, 1.0, sw_u), 1.6))
			lift_up = lift_k * float(lc["lift"]) * amp
			toe_tilt = 0.14 * lift_k * amp

		var rest_ik: Vector3 = lc["rest_ik_pos"] as Vector3
		# Upright skel space: +Y = forward, -Z = up!
		var tgt_ik := Vector3(rest_ik.x, rest_ik.y + f_norm * half_stride, rest_ik.z - lift_up)
		if _ground_fn.is_valid():
			var lx_w := tgt_ik.x * _walk_scale.x
			var lz_w := tgt_ik.y * _walk_scale.z
			var fx_w := _ground_pos.x + lx_w * cy_w + lz_w * sy_w
			var fz_w := _ground_pos.z - lx_w * sy_w + lz_w * cy_w
			var fy_w := _sample_ground(fx_w, fz_w)
			tgt_ik.z -= clampf((fy_w - _ground_pos.y) * sy_inv, -1.35, 1.35)

		var bi_u: int = int(lc["u"])
		var bi_l: int = int(lc["l"])
		var bi_ik: int = int(lc["ik"])
		var par_u: int = int(lc["par_u"])
		var par_gxf: Transform3D = _skel.get_bone_global_pose(par_u) if par_u >= 0 else Transform3D.IDENTITY
		var u_rest_gxf: Transform3D = par_gxf * (lc["u_base_xf"] as Transform3D)
		var hip_pos := u_rest_gxf.origin

		var l1: float = float(lc["l1"])
		var l2: float = float(lc["l2"])
		var to_tgt := tgt_ik - hip_pos
		var d_raw := to_tgt.length()
		var d := clampf(d_raw, absf(l1 - l2) + 0.08, l1 + l2 - 0.04)
		var dir := to_tgt / maxf(0.0001, d_raw)
		if d_raw > d:
			tgt_ik = hip_pos + dir * d

		var pole: Vector3 = lc["pole"] as Vector3
		var bend_p := pole - dir * pole.dot(dir)
		if bend_p.length_squared() < 0.0001:
			bend_p = Vector3(0.0, 0.0, -1.0)
		else:
			bend_p = bend_p.normalized()

		var cos_a := clampf((l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d), -1.0, 1.0)
		var sin_a := sqrt(maxf(0.0, 1.0 - cos_a * cos_a))
		var knee_pos := hip_pos + (dir * cos_a + bend_p * sin_a) * l1
		var want_u_dir := (knee_pos - hip_pos).normalized()
		var want_l_dir := (tgt_ik - knee_pos).normalized()

		var cur_u_dir := (u_rest_gxf.basis * (lc["u_aim_local"] as Vector3)).normalized()
		var dq_u := Quaternion(cur_u_dir, want_u_dir)
		var u_grot := (dq_u * u_rest_gxf.basis.get_rotation_quaternion()).normalized()
		var par_q := par_gxf.basis.get_rotation_quaternion()
		_skel.set_bone_pose_rotation(bi_u, (par_q.inverse() * u_grot).normalized())

		var u_gxf := Transform3D(Basis(u_grot), hip_pos)
		var l_rest_gxf := u_gxf * (lc["l_base_xf"] as Transform3D)
		var cur_l_dir := (l_rest_gxf.basis * (lc["l_aim_local"] as Vector3)).normalized()
		var dq_l := Quaternion(cur_l_dir, want_l_dir)
		var l_grot := (dq_l * l_rest_gxf.basis.get_rotation_quaternion()).normalized()
		_skel.set_bone_pose_rotation(bi_l, (u_grot.inverse() * l_grot).normalized())

		_skel.set_bone_pose_position(bi_ik, tgt_ik)
		var rest_ik_q: Quaternion = lc["rest_ik_q"] as Quaternion
		_skel.set_bone_pose_rotation(bi_ik, rest_ik_q * Quaternion(Vector3.RIGHT, toe_tilt))

	# 3. Re-aim hydraulic piston rods cleanly onto their leg target sockets!
	if not _atte_pistons.is_empty():
		_skel.force_update_all_bone_transforms()
		for pd in _atte_pistons:
			var bi_p: int = int(pd["p"])
			var bi_t: int = int(pd["t"])
			var par_p: int = int(pd["par"])
			var par_gxf: Transform3D = _skel.get_bone_global_pose(par_p) if par_p >= 0 else Transform3D.IDENTITY
			var p_rest_gxf := par_gxf * (pd["base_xf"] as Transform3D)
			var t_pos := _skel.get_bone_global_pose(bi_t).origin
			var to_t := t_pos - p_rest_gxf.origin
			if to_t.length_squared() > 0.0004:
				var cur_d := (p_rest_gxf.basis * (pd["aim_local"] as Vector3)).normalized()
				var dq_p := Quaternion(cur_d, to_t.normalized())
				var p_grot := (dq_p * p_rest_gxf.basis.get_rotation_quaternion()).normalized()
				_skel.set_bone_pose_rotation(bi_p, (par_gxf.basis.get_rotation_quaternion().inverse() * p_grot).normalized())

func _apply_atap_pose(_dt: float, _cur_spd: float, _head_yaw: float, _head_pitch: float) -> void:
	if _atap_anim == null or _model_root == null:
		return
	var rec_k := clampf(_recoil_t / 0.36, 0.0, 1.0)
	var rec_kick := rec_k * rec_k
	if _atap_brace_u > 0.001 and not _atap_raise_clip.is_empty():
		# Authentic 3rd center stabilizer leg deployment: Foot Raise t=0.0 is DEPLOYED on ground, t=len is RAISED!
		if _atap_anim.current_animation != _atap_raise_clip:
			_atap_anim.play(_atap_raise_clip)
			_atap_anim.speed_scale = 0.0
		var seek_t := clampf((1.0 - _atap_brace_u) * _atap_raise_len, 0.0, _atap_raise_len)
		_atap_anim.seek(seek_t, true)
	elif not _atap_walk_clip.is_empty():
		# Exact zero-slip bipedal artillery stride via stance arc-length phase-warp LUT!
		if _atap_anim.current_animation != _atap_walk_clip:
			_atap_anim.play(_atap_walk_clip)
			_atap_anim.speed_scale = 0.0
		var u := fposmod(_walk_phase / TAU, 1.0)
		if _atap_lut_t.size() >= 2:
			var f_idx := u * float(_atap_lut_t.size() - 1)
			var i0 := clampi(int(floorf(f_idx)), 0, _atap_lut_t.size() - 2)
			var frac := f_idx - float(i0)
			_atap_walk_t = lerpf(_atap_lut_t[i0], _atap_lut_t[i0 + 1], frac)
		else:
			_atap_walk_t = u * _atap_walk_len
		_atap_anim.seek(_atap_walk_t, true)
	# Heavy axial sniper mass-driver recoil shudder absorbed into the deployed 3rd stabilizer leg!
	_model_root.position = Vector3(0.0, -rec_kick * 0.35, -rec_kick * 1.45)
	_model_root.rotation = Vector3(-rec_kick * 0.055, PI, 0.0)

func _apply_spider_pose(walk_phase: float, stride_amp: float, turret_yaw: float, turret_pitch: float) -> void:
	var amp := clampf(stride_amp, 0.0, 1.0)
	var is_homing := (walker_kind == "homing_spider")
	var stance_f := HOMING_SPIDER_STANCE_FRAC if is_homing else DWARF_SPIDER_STANCE_FRAC
	var swing_r := HOMING_SPIDER_SWING_RAD if is_homing else DWARF_SPIDER_SWING_RAD

	if _spider_has_skel and _skel != null:
		var ty := clampf(turret_yaw, -1.25, 1.25)
		var tp := clampf(turret_pitch, -0.35, 0.35)
		_skel.set_bone_pose_position(_spider_b_turret, _spider_rest_turret_pos)
		_skel.set_bone_pose_rotation(_spider_b_turret, _quat_yxz(tp, ty, 0.0))

		var bob_amp := 0.28 if is_homing else 0.07
		var by_off := absf(sin(walk_phase * 2.0)) * bob_amp * amp
		var bp := sin(walk_phase) * 0.028 * amp
		var br := cos(walk_phase) * 0.032 * amp
		_live_body_pos_off = Vector3(0.0, by_off, 0.0)
		_live_body_rot = Vector3(bp, 0.0, br)
		_skel.set_bone_pose_position(_spider_b_body, _spider_rest_body_pos + _live_body_pos_off)
		_skel.set_bone_pose_rotation(_spider_b_body, _quat_xyz(bp, 0.0, br))

		if _live_leg_angles.size() != _spider_legs.size():
			_live_leg_angles.resize(_spider_legs.size())

		for li in range(_spider_legs.size()):
			var lg: Dictionary = _spider_legs[li]
			var sx: float = float(lg["sx"])
			var sz: float = float(lg["sz"])
			var lph := walk_phase + float(lg["phase"])
			var cycle_u := fposmod(lph / TAU, 1.0)
			# Exact zero-slip linear stance sweep (0..stance_f) + crisp mechanical lift swing (stance_f..1.0)
			var swing_v: float = 0.0
			var lift_v: float = 0.0
			if cycle_u < stance_f:
				var st_u := cycle_u / stance_f
				swing_v = lerpf(1.0, -1.0, st_u) * amp
				lift_v = 0.0
			else:
				var su := (cycle_u - stance_f) / (1.0 - stance_f)
				swing_v = lerpf(-1.0, 1.0, _smoothstep(0.08, 0.90, su)) * amp
				lift_v = _smoothstep(0.0, 0.26, su) * (1.0 - _smoothstep(0.68, 1.0, su)) * amp
			# Positive yaw on left legs (+sx) moves foot aft (-Z), so multiply by -sx so +swing_v = forward!
			var ux := sz * lift_v * 0.22
			var uy := -sx * swing_v * swing_r
			var uz := sx * lift_v * (0.26 if is_homing else 0.30)
			var lx := -sz * lift_v * 0.28
			var lz := -sx * lift_v * (0.36 if is_homing else 0.42)
			_skel.set_bone_pose_rotation(int(lg["upper"]), _quat_xyz(ux, uy, uz))
			_skel.set_bone_pose_rotation(int(lg["lower"]), _quat_xyz(lx, 0.0, lz))
			_live_leg_angles[li] = {"ux": ux, "uy": uy, "uz": uz, "lx": lx, "lz": lz, "sx": sx, "sz": sz}
		if _spider_glow_root != null and is_instance_valid(_spider_glow_root) and _spider_b_turret >= 0:
			_spider_glow_root.transform = _skel.get_bone_global_pose(_spider_b_turret)
	elif _model_root != null:
		var bob := absf(sin(walk_phase * 2.0)) * (0.30 if is_homing else 0.08) * amp
		_model_root.position.y = bob
		_model_root.rotation = Vector3(sin(walk_phase) * 0.04 * amp, 0.0, cos(walk_phase) * 0.04 * amp)

func get_atte_ball_muzzle_world(is_right: bool) -> Vector3:
	return get_atte_ball_slot_muzzle_world(1 if is_right else 0)

func get_atte_ball_slot_muzzle_world(slot_idx: int) -> Vector3:
	if _skel != null:
		var bi := -1
		match slot_idx:
			0:
				bi = _atte_b_ball_l
			1:
				bi = _atte_b_ball_r
			2:
				bi = _atte_b_ball_bl
			3:
				bi = _atte_b_ball_br
			4:
				bi = _atte_b_ball_rear_l
			5:
				bi = _atte_b_ball_rear_r
		if bi >= 0:
			return (_skel.global_transform * _skel.get_bone_global_pose(bi)).origin
	var is_rear := (slot_idx >= 4)
	var is_right := (slot_idx % 2 == 1)
	var fy := 8.26 if (slot_idx == 2 or slot_idx == 3) else 11.43
	var fz := -16.83 if is_rear else (19.24 if (slot_idx == 2 or slot_idx == 3) else 18.66)
	var fx := (-1.66 if is_right else 1.65) if is_rear else (-2.45 if is_right else 2.45)
	return _rig_pivot.to_global(Vector3(fx, fy, fz))

func get_atap_top_muzzle_world() -> Vector3:
	if _skel != null:
		if _atap_b_gun_top_end >= 0:
			var ag: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atap_b_gun_top_end)
			return ag * Vector3(0.0, 4.430, -0.030)
		if _atap_b_gun_top >= 0:
			var tg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atap_b_gun_top)
			return tg * Vector3(0.0, 6.830, -0.030)
	return _rig_pivot.to_global(Vector3(0.0, 17.226, 14.116))

func get_atap_chin_muzzle_world() -> Vector3:
	if _skel != null and _atap_b_gun_bottom >= 0:
		var bg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atap_b_gun_bottom)
		return bg * Vector3(0.0, 3.509, -0.220)
	return _rig_pivot.to_global(Vector3(0.0, 10.344, 12.784))

func get_homing_spider_underside_muzzle_world() -> Vector3:
	if _spider_has_skel and _skel != null and _spider_b_turret >= 0:
		var tg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_spider_b_turret)
		return tg * Vector3(-0.156, -2.236, 2.405)
	return _rig_pivot.to_global(Vector3(-0.289, 2.616, 4.450))

func get_side_cannon_muzzle_world(side: float) -> Vector3:
	if _skel != null:
		if absf(side) <= 0.1 and _b_side_gun_l >= 0 and _b_side_gun_r >= 0:
			return 0.5 * (get_side_cannon_muzzle_world(-1.0) + get_side_cannon_muzzle_world(1.0))
		var bi_sg: int = _b_side_gun_l if side < 0.0 else _b_side_gun_r
		if bi_sg >= 0:
			var sg_xf: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(bi_sg)
			if walker_kind == "atact":
				# Exact measured Rogue One AT-ACT v5 cheek blaster tip in atat_side_gun_l/r local space
				return sg_xf * Vector3(0.0, 5.8133, 3.8992)
			# Exact measured ESB AT-AT cheek medium cannon tip in atat_side_gun_l/r local space
			var sx_off: float = -0.274 if side < 0.0 else 0.274
			return sg_xf * Vector3(sx_off, 4.996, 1.066)
	if _skel != null and _b_head >= 0:
		var hg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_b_head)
		if walker_kind == "atact":
			return hg * Vector3(side * 3.45, 7.65, 12.85)
		return hg * Vector3(side * 4.92, 9.35, 6.80)
	return global_position + Vector3(side * 4.9, 4.0, 12.0)

func get_muzzle_world(side: float) -> Vector3:
	if _is_quadruped() and _skel != null and _b_head >= 0:
		# Film-Ref Rogue One AT-ACT has NO chin heavy cannons - ALWAYS fires strictly from cheek blasters!
		if walker_kind == "atact":
			return get_side_cannon_muzzle_world(side)
		if _use_side_cannons and _b_side_gun_l >= 0 and _b_side_gun_r >= 0:
			return get_side_cannon_muzzle_world(side)
		var hg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_b_head)
		return hg * Vector3(side * 1.90, 11.826, 10.273)
	if walker_kind == "atst":
		if _atst_has_skel and _skel != null and _atst_b_head >= 0:
			var hg2: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atst_b_head)
			# Exact measured twin chin blaster tips on atst_rigged.glb (offset +0.15 in head X)
			if side < -0.1:
				return hg2 * Vector3(0.014, -0.285, 2.987)
			if side > 0.1:
				return hg2 * Vector3(0.284, -0.276, 2.980)
			return hg2 * Vector3(0.149, -0.280, 2.984)
		if not _atst_muzzles.is_empty():
			var idx := 0 if side < 0.0 else 1
			if idx < _atst_muzzles.size() and is_instance_valid(_atst_muzzles[idx]):
				return _atst_muzzles[idx].global_position
	if _is_atte():
		if _skel != null and _atte_b_turret_pitch >= 0:
			var bg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atte_b_turret_pitch)
			# Exact measured Turret_Barrel_11 mass-driver barrel tip (+6.052 along bone X)
			return bg * Vector3(6.052, 0.0, 0.0)
		return _rig_pivot.to_global(Vector3(0.0, 15.80, 23.35))
	if _is_atap():
		# Primary braced axial heavy mass-driver sniper cannon tip (weighted to Body_01, Z = +21.68m)
		if _skel != null and _atap_b_body >= 0:
			var ab: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_atap_b_body)
			return ab * Vector3(0.0, 11.620, 0.600)
		if _skel != null and _atap_b_gun_top_end >= 0:
			return get_atap_top_muzzle_world()
		return _rig_pivot.to_global(Vector3(0.0, 14.69, 21.68))
	if _is_spider():
		var is_h := (walker_kind == "homing_spider")
		if _spider_has_skel and _skel != null and _spider_b_turret >= 0:
			var tg: Transform3D = _skel.global_transform * _skel.get_bone_global_pose(_spider_b_turret)
			# Exact measured Homing Spider top dish laser tip & Dwarf Spider forward blaster tip
			return tg * (Vector3(-0.098, 1.801, 1.754) if is_h else Vector3(0.038, -0.060, 1.276))
		return _rig_pivot.to_global(Vector3(-0.18 if is_h else 0.09, 10.09 if is_h else 2.33, 3.24 if is_h else 2.22))
	return global_position + Vector3(side * 2.5, 4.0, 12.0)

# ---------------------------------------------------------------------------
# Fire-Direction-Driven Ragdoll Topple Physics Engine
# ---------------------------------------------------------------------------

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive:
		return
	var fallback_push := Vector3.ZERO
	if _has_hit_dir and _hit_push_accum.length_squared() > 0.001:
		fallback_push = _hit_push_accum.normalized()
	elif _player_ref != null and is_instance_valid(_player_ref):
		var away := global_position - _player_ref.global_position
		away.y = 0.0
		if away.length_squared() > 0.01:
			fallback_push = away.normalized()
	if fallback_push.length_squared() < 0.001:
		var side_v := Vector3(cos(_yaw), 0.0, -sin(_yaw)) * _collapse_dir
		var fwd_v := Vector3(sin(_yaw), 0.0, cos(_yaw))
		if _collapse_style == "side":
			fallback_push = side_v
		elif _collapse_style == "topple":
			fallback_push = (fwd_v + side_v * 0.18).normalized()
		else:
			fallback_push = (fwd_v * 0.85 + side_v * 0.22).normalized()
	apply_hit_at(dmg, from_player, global_position + Vector3(0.0, _center_h * 0.22, 0.0), -fallback_push)

func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, hit_normal: Vector3 = Vector3.ZERO) -> void:
	if not alive:
		return
	var push_w := -hit_normal
	if push_w.length_squared() < 0.0001:
		var diff := global_position - hit_pos
		if diff.length_squared() > 0.01:
			push_w = diff.normalized()
		else:
			push_w = Vector3(sin(_yaw), 0.0, cos(_yaw))
	else:
		push_w = push_w.normalized()

	var dt_hit := maxf(0.0, _elapsed - _last_hit_time)
	var decay := exp(-dt_hit * 1.45)
	_hit_push_accum = _hit_push_accum * decay + push_w * maxf(1.0, dmg)
	_hit_pos_last = hit_pos
	_has_hit_dir = true
	_last_hit_time = _elapsed

	hp -= dmg
	# Visible impact stagger rock on direct weapon hits!
	var inv_y_hit := Basis(Vector3.UP, -_yaw) * push_w
	_stagger_t = 0.44 if _is_heavy_walker() else 0.36
	var stag_amp := clampf(dmg / maxf(35.0, max_hp * 0.14), 0.35, 1.0) * (0.045 if _is_heavy_walker() else 0.095)
	_stagger_pitch = inv_y_hit.z * stag_amp
	_stagger_roll = -inv_y_hit.x * stag_amp
	if hp <= 0.0:
		alive = false
		_collapse_t = 0.001
		_collapse_stage = 0
		_flash_t = 0.0
		_spider_beam_t = 0.0
		velocity_world = Vector3.ZERO
		if _spider_beam_root != null and is_instance_valid(_spider_beam_root):
			_spider_beam_root.visible = false
		if _spider_glow_root != null and is_instance_valid(_spider_glow_root):
			_spider_glow_root.visible = false
		for fm in _muzzle_flashes:
			fm.visible = false
		for wr in _wake_rings:
			wr.visible = false
		for cs in _col_standing_shapes:
			if is_instance_valid(cs):
				cs.set_deferred("disabled", true)
		if _col_wreck_shape != null and is_instance_valid(_col_wreck_shape):
			_col_wreck_shape.set_deferred("disabled", false)
		_char_walker_hull()
		_begin_ragdoll_topple(push_w)
		_spawn_wreck_smoke_and_fire()
		if _vfx != null:
			var sc := 4.8 if _is_quadruped() else (3.8 if _is_atte() else 2.8)
			_vfx.spawn_explosion(global_position + Vector3(0.0, _center_h * 0.15, 0.0), sc, Color(1.0, 0.58, 0.14), true)
			var hit_ex := hit_pos if hit_pos.distance_squared_to(global_position) < 2500.0 else global_position
			_vfx.spawn_explosion(hit_ex, sc * 0.62, Color(1.0, 0.76, 0.28), false)
		_spawn_impact_debris(_rig_pivot.to_local(global_position) if is_inside_tree() else _rd_com_local, 4 if _is_mobile else 6, 1.0)
		destroyed.emit(self, from_player)

func _begin_ragdoll_topple(last_push_w: Vector3) -> void:
	var final_push := _hit_push_accum if _hit_push_accum.length_squared() > 0.001 else last_push_w
	var horiz := Vector3(final_push.x, 0.0, final_push.z)
	if horiz.length_squared() < 0.001:
		horiz = Vector3(sin(_yaw), 0.0, cos(_yaw))
	_fall_push_dir = horiz.normalized()

	# Convert world push direction into walker local (_rig_pivot) horizontal frame
	var inv_b := Basis(Vector3.UP, -_yaw)
	var push_loc := inv_b * _fall_push_dir
	push_loc.y = 0.0
	if push_loc.length_squared() < 0.0001:
		push_loc = Vector3(0.0, 0.0, 1.0)
	else:
		push_loc = push_loc.normalized()
	_rd_push_loc = push_loc
	_build_ragdoll_probes(push_loc)

	# Exact right-hand tipping torque axis: UP x push_loc = (pz, 0, -px)
	# Shot from behind (push=+Z) -> axis=(+1,0,0) -> +rot_x pitches nose FORWARD (+Z)!
	# Shot from right (push=+X) -> axis=(0,0,-1) -> -rot_z rolls hull LEFT (+X)!
	_rd_tip_axis = Vector3.UP.cross(push_loc)
	if _rd_tip_axis.length_squared() < 0.0001:
		_rd_tip_axis = Vector3.RIGHT
	else:
		_rd_tip_axis = _rd_tip_axis.normalized()

	if _tow_trip_active:
		_collapse_style = "topple"
	elif absf(push_loc.x) > absf(push_loc.z):
		_collapse_style = "side"
		_collapse_dir = -1.0 if push_loc.x > 0.0 else 1.0
	elif push_loc.z > 0.0:
		_collapse_style = "topple"
	else:
		_collapse_style = "kneel"

	# Seamless zero-pop rigid-body initialization from live walking offset
	var world_off := Vector3(
		_live_body_pos_off.x * _walk_scale.x,
		_live_body_pos_off.y * _walk_scale.y,
		_live_body_pos_off.z * _walk_scale.z
	)
	var init_b := Basis(_quat_xyz(_live_body_rot.x, _live_body_rot.y, _live_body_rot.z))
	_rd_pos = _rd_com_local + world_off
	_rd_basis = init_b
	_rd_time = 0.0
	_rd_slammed = false
	_rd_settled = false
	_ragdoll_active = true

	# Reset root skeleton body bone cleanly to rest so _ragdoll_pivot carries 100% of hull motion
	if _is_quadruped() and _skel != null and _b_body >= 0:
		_skel.set_bone_pose_position(_b_body, _rest_body_pos)
		_skel.set_bone_pose_rotation(_b_body, Quaternion.IDENTITY)
	elif walker_kind == "atst" and _atst_has_skel and _skel != null and _atst_b_pelvis >= 0:
		_skel.set_bone_pose_position(_atst_b_pelvis, _atst_rest_pelvis_pos)
		_skel.set_bone_pose_rotation(_atst_b_pelvis, Quaternion.IDENTITY)
	elif _is_spider() and _spider_has_skel and _skel != null and _spider_b_body >= 0:
		_skel.set_bone_pose_position(_spider_b_body, _spider_rest_body_pos)
		_skel.set_bone_pose_rotation(_spider_b_body, Quaternion.IDENTITY)
	elif _is_atte() and _atte_anim != null:
		_atte_anim.pause()

	# Compute off-center hit lever arm for realistic height leverage & yaw spin on impact
	var hit_loc := _rig_pivot.to_local(_hit_pos_last) if is_inside_tree() else _rd_com_local
	var rel_h := hit_loc - _rd_com_local
	var h_scale := maxf(4.0, _rd_com_local.y * 0.5)
	var height_boost := clampf(1.0 + (rel_h.y / h_scale) * 0.35, 0.78, 1.38)
	var yaw_arm := clampf((rel_h.x * push_loc.z - rel_h.z * push_loc.x) / maxf(4.0, h_scale), -1.0, 1.0)

	var long_f := clampf(absf(push_loc.z) - absf(push_loc.x) * 0.4, 0.0, 1.0)
	# Heavy quadrupeds (AT-AT/AT-ACT) NEVER hop into the air on death: knees buckle & drop heavily!
	var lin_kick: float = 8.2 if _is_quadruped() else (8.8 if _is_atte() else 9.6)
	var up_kick: float = -1.8 if _is_quadruped() else ((1.6 if long_f > 0.35 else 1.2) if _is_atte() else 1.8)
	var omega_kick: float = ((0.72 + long_f * 0.42) if _is_quadruped() else ((1.65 + long_f * 0.52) if _is_atte() else 1.28)) * height_boost
	if _tow_trip_active:
		lin_kick = 14.5
		up_kick = -2.4
		omega_kick = 1.24

	_rd_vel = push_loc * lin_kick + Vector3(0.0, up_kick, 0.0)
	_rd_prev_vel = _rd_vel
	_rd_ang_vel = _rd_tip_axis * omega_kick + Vector3(0.0, yaw_arm * (0.28 if _is_heavy_walker() else 0.48), 0.0)

	# Initialize independent articulated ragdoll head & limbs seamlessly from live pose
	_rd_head_p = _head_pitch
	_rd_head_y = _head_yaw
	_rd_head_r = 0.0
	# Head whips slightly backward on sudden hull push (inertia!)
	_rd_head_vp = -push_loc.z * 1.45 - 0.35
	_rd_head_vy = push_loc.x * 1.25
	_rd_head_vr = -push_loc.x * 0.95

	_rd_limbs.clear()
	var push_2d := Vector2(push_loc.x, push_loc.z)
	if _is_quadruped():
		for li in range(_leg_bones.size()):
			var lb: Dictionary = _leg_bones[li]
			var la: Dictionary = _live_leg_angles[li] if li < _live_leg_angles.size() else {}
			var ldir := Vector2(float(lb["hx"]), float(lb["hz"])).normalized()
			var downside := ldir.dot(push_2d)
			var is_f := bool(lb["is_front"])
			var is_l := bool(lb["is_left"])
			var dir_s := 1.0 if is_f else -1.0
			var tgt_ux := (-dir_s * 0.98 if downside >= -0.1 else dir_s * 0.45)
			var tgt_lx := (dir_s * 1.78 if downside >= -0.1 else -dir_s * 0.85)
			var tgt_uz := (-1.0 if is_l else 1.0) * (0.28 if _tow_trip_active else (-0.24 if downside > 0.1 else 0.32))
			if _tow_trip_active:
				tgt_ux = -1.12 if is_f else 0.88
				tgt_lx = 2.02 if is_f else -1.35
			_rd_limbs.append({
				"downside": downside,
				"ux": float(la.get("ux", 0.0)), "vux": -downside * 1.4 - push_loc.z * 0.8, "tux": tgt_ux,
				"uz": float(la.get("uz", 0.0)), "vuz": (-1.0 if is_l else 1.0) * (0.6 if downside < 0.0 else -0.5), "tuz": tgt_uz,
				"lx": float(la.get("lx", 0.0)), "vlx": downside * 2.2, "tlx": tgt_lx,
				"fx": float(la.get("fx", 0.0)), "vfx": 0.0,
			})
	elif walker_kind == "atst":
		for li in range(2):
			var sx: float = 1.0 if li == 0 else -1.0
			var la: Dictionary = _live_leg_angles[li] if li < _live_leg_angles.size() else {}
			var downside := Vector2(sx, 0.0).dot(push_2d)
			var buckle := 1.0 if downside >= -0.05 else -1.0
			_rd_limbs.append({
				"sx": sx,
				"downside": downside,
				"hx": float(la.get("hx", 0.0)), "vhx": -push_loc.z * 2.1 + buckle * 1.4, "thx": -0.78 if buckle > 0.0 else 0.48,
				"hz": float(la.get("hz", 0.0)), "vhz": sx * (-1.3 if buckle > 0.0 else 1.8), "thz": sx * (-0.36 if buckle > 0.0 else 0.42),
				"kx": float(la.get("kx", 0.0)), "vkx": buckle * 2.6, "tkx": 1.15 if buckle > 0.0 else -0.55,
				"ax": float(la.get("ax", 0.0)), "vax": -buckle * 2.2, "tax": -0.95 if buckle > 0.0 else 0.72,
				"fx": float(la.get("fx", 0.0)), "vfx": 0.0, "tfx": 0.35 if buckle > 0.0 else -0.45,
			})
	elif _is_spider():
		for li in range(_spider_legs.size()):
			var lg: Dictionary = _spider_legs[li]
			var la: Dictionary = _live_leg_angles[li] if li < _live_leg_angles.size() else {}
			var sx: float = float(lg["sx"])
			var sz: float = float(lg["sz"])
			var downside := Vector2(sx, sz).normalized().dot(push_2d)
			var b_s := 1.0 if downside >= 0.0 else -0.5
			_rd_limbs.append({
				"sx": sx, "sz": sz, "downside": downside,
				"ux": float(la.get("ux", 0.0)), "vux": sz * b_s * 1.8, "tux": sz * (0.44 if downside >= 0.0 else -0.18),
				"uy": float(la.get("uy", 0.0)), "vuy": -push_loc.x * 1.4, "tuy": sx * push_loc.z * 0.25,
				"uz": float(la.get("uz", 0.0)), "vuz": sx * b_s * 2.2, "tuz": sx * (0.62 if downside >= 0.0 else 0.16),
				"lx": float(la.get("lx", 0.0)), "vlx": -sz * b_s * 1.6, "tlx": -sz * (0.35 if downside >= 0.0 else -0.12),
				"lz": float(la.get("lz", 0.0)), "vlz": -sx * b_s * 2.4, "tlz": -sx * (0.78 if downside >= 0.0 else 0.22),
			})

	_sync_ragdoll_visuals()

static func _step_joint(ang: float, vel: float, tgt: float, stiff: float, damp: float, kick: float, lim_lo: float, lim_hi: float, dt: float) -> Vector2:
	var acc := (tgt - ang) * stiff - vel * damp + kick
	vel += acc * dt
	ang += vel * dt
	if ang < lim_lo:
		ang = lim_lo
		vel = maxf(0.0, -vel * 0.24)
	elif ang > lim_hi:
		ang = lim_hi
		vel = minf(0.0, -vel * 0.24)
	return Vector2(ang, vel)

func _step_ragdoll_physics(dt: float) -> void:
	if not _ragdoll_active or _rd_settled:
		return
	var rem := dt
	var grav: float = 24.0 if _is_heavy_walker() else 28.0
	var tip_dur: float = 0.65 if _is_quadruped() else (0.72 if _is_atte() else 0.48)
	var tip_str: float = 1.35 if _is_quadruped() else (3.40 if _is_atte() else 1.85)
	var overhang_str: float = 1.45 if _is_quadruped() else (3.60 if _is_atte() else 1.95)

	while rem > 0.0001:
		var h := minf(rem, 0.016)
		rem -= h
		_rd_time += h

		# 1. Gravity + inverted-pendulum overhang torque + leg-buckle tipping pulse (tapered near 82 deg)
		var leg_support := maxf(0.0, 1.0 - _rd_time / 0.24) * 0.28
		_rd_vel.y -= grav * (1.0 - leg_support) * h

		var up_now := _rd_basis * Vector3.UP
		var tilt_rad := acos(clampf(up_now.y, -1.0, 1.0))
		var tip_gate := clampf(1.0 - tilt_rad / 1.38, 0.0, 1.0)
		if _rd_time < tip_dur and tip_gate > 0.0:
			var decay_t := 1.0 - (_rd_time / tip_dur)
			_rd_ang_vel += _rd_tip_axis * (tip_str * decay_t * tip_gate * h)

		var horiz_up := Vector3(up_now.x, 0.0, up_now.z)
		var lean_len := horiz_up.length()
		if lean_len > 0.02 and tilt_rad < 1.38:
			var ov_axis := Vector3.UP.cross(horiz_up / lean_len)
			_rd_ang_vel += ov_axis * (overhang_str * lean_len * tip_gate * h)

		# Prevent tall hulls from somersaulting upside-down onto their roofs (>98 deg):
		# apply realistic armored-flank ground-catch resistance if forward roll passes horizontal
		if tilt_rad > 1.56:
			var over_axis := Vector3.UP.cross(horiz_up / maxf(0.001, lean_len))
			var roll_spd := _rd_ang_vel.dot(over_axis)
			if roll_spd > 0.0:
				_rd_ang_vel -= over_axis * (roll_spd * clampf(h * 14.0, 0.0, 0.85))
			_rd_ang_vel -= over_axis * ((tilt_rad - 1.56) * 4.5 * h)

		# 2. Integrate hull linear & angular state
		_rd_pos += _rd_vel * h
		var w_len := _rd_ang_vel.length()
		if w_len > 0.00001:
			_rd_basis = (Basis(_rd_ang_vel / w_len, w_len * h) * _rd_basis).orthonormalized()

		# 3. Multi-point ground plane contact impulse solver (2 iterations, zero clipping!)
		var contact_cnt := 0
		var max_impact_v := 0.0
		var impact_pt := Vector3.ZERO
		for _iter in range(2):
			for p_loc in _rd_probes:
				var r := _rd_basis * (p_loc - _rd_com_local)
				var p_cur := _rd_pos + r
				var pen := 0.15 - p_cur.y
				if pen > 0.0:
					contact_cnt += 1
					_rd_pos.y += pen * 0.55
					var v_pt := _rd_vel + _rd_ang_vel.cross(r)
					var vn := v_pt.y
					if vn < 0.0:
						if -vn > max_impact_v:
							max_impact_v = -vn
							impact_pt = p_cur
						var rn := r.cross(Vector3.UP)
						var rn_loc := _rd_basis.transposed() * rn
						var ang_term := (rn_loc.x * rn_loc.x) / _rd_inertia.x + (rn_loc.y * rn_loc.y) / _rd_inertia.y + (rn_loc.z * rn_loc.z) / _rd_inertia.z
						var k_n := 1.0 + ang_term
						var restit := 0.22 if (-vn > 3.5) else 0.0
						var j_n := -(1.0 + restit) * vn / maxf(0.001, k_n)
						_rd_vel.y += j_n
						var dw_loc := Vector3(rn_loc.x / _rd_inertia.x, rn_loc.y / _rd_inertia.y, rn_loc.z / _rd_inertia.z) * j_n
						_rd_ang_vel += _rd_basis * dw_loc

						# Coulomb horizontal ground friction
						var vt := Vector3(v_pt.x, 0.0, v_pt.z)
						var vt_len := vt.length()
						if vt_len > 0.01:
							var t_dir := vt / vt_len
							var rt := r.cross(t_dir)
							var rt_loc := _rd_basis.transposed() * rt
							var k_t := 1.0 + (rt_loc.x * rt_loc.x) / _rd_inertia.x + (rt_loc.y * rt_loc.y) / _rd_inertia.y + (rt_loc.z * rt_loc.z) / _rd_inertia.z
							var j_t := clampf(-vt_len / maxf(0.001, k_t), -0.68 * j_n, 0.0)
							_rd_vel += t_dir * j_t
							var dwt_loc := Vector3(rt_loc.x / _rd_inertia.x, rt_loc.y / _rd_inertia.y, rt_loc.z / _rd_inertia.z) * j_t
							_rd_ang_vel += _rd_basis * dwt_loc

		# Trigger dramatic ground-slam dust/snow/water impact plume + secondary reactor detonation & debris!
		if (not _rd_slammed) and max_impact_v > (5.8 if _is_heavy_walker() else 4.6):
			_rd_slammed = true
			_slam_impact_loc = Vector3(impact_pt.x, maxf(1.5, impact_pt.y), impact_pt.z)
			_slam_secondary_t = 0.24
			var reef := (not _snow_mode) and (_ground_pos.y < _water_y + 0.5)
			var plume_sc := 5.2 if _is_quadruped() else (4.2 if _is_atte() else 2.8)
			_walker_blast(_slam_impact_loc, plume_sc, reef or _snow_mode)
			_walker_blast(_rd_pos + _rd_basis * Vector3(0.0, 4.0, 8.0 if _is_quadruped() else 2.0), plume_sc * 0.78, false)
			_spawn_impact_debris(_slam_impact_loc, 5 if _is_mobile else 8, 1.35)
			if _player_ref != null and is_instance_valid(_player_ref):
				_play_sfx_3d(global_position, "exp_capital" if _is_heavy_walker() else "exp_fighter", -1.5, 820.0)
				var pd_s := _player_ref.global_position.distance_to(global_position)
				if pd_s < 460.0 and _player_ref.has_method("add_camera_shake"):
					_player_ref.call("add_camera_shake", clampf((1.0 - pd_s / 460.0) * (0.65 if _is_heavy_walker() else 0.35), 0.12, 0.65))

		# 4. Damping (light in air, firmer once multiple hull points rest on terrain)
		var damp_lin := exp(-(2.4 if contact_cnt >= 2 else 0.28) * h)
		var damp_ang := exp(-(2.8 if contact_cnt >= 2 else 0.35) * h)
		_rd_vel *= damp_lin
		_rd_ang_vel *= damp_ang

		# 5. Inertial acceleration felt by articulated limbs & head/turret
		var lin_acc := (_rd_vel - _rd_prev_vel) / maxf(0.001, h)
		_rd_prev_vel = _rd_vel
		var acc_loc := (_rd_basis.transposed() * lin_acc).limit_length(38.0)
		var g_loc := _rd_basis.transposed() * Vector3.DOWN

		# Head / neck / turret ragdoll dynamics
		var hp_tgt := clampf(g_loc.z * 0.72 + 0.32, -0.55, 0.78)
		var hy_tgt := clampf(g_loc.x * 0.62, -0.82, 0.82)
		var hr_tgt := clampf(-g_loc.x * 0.32, -0.42, 0.42)
		var r_hp := _step_joint(_rd_head_p, _rd_head_vp, hp_tgt, 11.0, 3.2, -acc_loc.z * 0.08 + acc_loc.y * 0.05, -0.68, 0.88, h)
		var r_hy := _step_joint(_rd_head_y, _rd_head_vy, hy_tgt, 9.0, 3.0, -acc_loc.x * 0.07, -1.05, 1.05, h)
		var r_hr := _step_joint(_rd_head_r, _rd_head_vr, hr_tgt, 10.0, 3.2, acc_loc.x * 0.05, -0.55, 0.55, h)
		_rd_head_p = r_hp.x; _rd_head_vp = r_hp.y
		_rd_head_y = r_hy.x; _rd_head_vy = r_hy.y
		_rd_head_r = r_hr.x; _rd_head_vr = r_hr.y

		# Articulated limb ragdoll joint chains
		if _is_quadruped():
			for li in range(_rd_limbs.size()):
				var st: Dictionary = _rd_limbs[li]
				var ds := float(st["downside"])
				var k_ux := -acc_loc.z * 0.06 + g_loc.z * (1.2 if ds < 0.0 else 0.4)
				var k_uz := acc_loc.x * 0.05 + g_loc.x * (1.1 if ds < 0.0 else 0.3)
				var k_lx := acc_loc.y * 0.07 - g_loc.z * 0.9
				var rux := _step_joint(float(st["ux"]), float(st["vux"]), float(st["tux"]), 14.0, 3.8, k_ux, -1.35, 1.25, h)
				var ruz := _step_joint(float(st["uz"]), float(st["vuz"]), float(st["tuz"]), 12.0, 3.6, k_uz, -0.58, 0.58, h)
				var rlx := _step_joint(float(st["lx"]), float(st["vlx"]), float(st["tlx"]), 16.0, 4.0, k_lx, -1.95, 2.15, h)
				var f_tgt := -(rux.x + rlx.x) * 0.78
				var rfx := _step_joint(float(st["fx"]), float(st["vfx"]), f_tgt, 18.0, 4.5, 0.0, -1.1, 1.1, h)
				st["ux"] = rux.x; st["vux"] = rux.y
				st["uz"] = ruz.x; st["vuz"] = ruz.y
				st["lx"] = rlx.x; st["vlx"] = rlx.y
				st["fx"] = rfx.x; st["vfx"] = rfx.y
		elif walker_kind == "atst":
			for li in range(_rd_limbs.size()):
				var st: Dictionary = _rd_limbs[li]
				var sx := float(st["sx"])
				var ds := float(st["downside"])
				var whip := 1.4 if ds < 0.0 else 0.5
				var rhx := _step_joint(float(st["hx"]), float(st["vhx"]), float(st["thx"]), 14.0, 3.4, -acc_loc.z * 0.08 * whip + g_loc.z * 1.4, -1.15, 1.10, h)
				var rhz := _step_joint(float(st["hz"]), float(st["vhz"]), float(st["thz"]), 12.0, 3.4, (acc_loc.x * 0.06 + g_loc.x * 1.2) * sx, -0.65, 0.65, h)
				var rkx := _step_joint(float(st["kx"]), float(st["vkx"]), float(st["tkx"]), 15.0, 3.6, acc_loc.y * 0.08 * whip, -1.05, 1.45, h)
				var rax := _step_joint(float(st["ax"]), float(st["vax"]), float(st["tax"]), 15.0, 3.6, -acc_loc.y * 0.07 * whip, -1.35, 1.35, h)
				var rfx := _step_joint(float(st["fx"]), float(st["vfx"]), float(st["tfx"]), 14.0, 3.8, 0.0, -0.95, 0.95, h)
				st["hx"] = rhx.x; st["vhx"] = rhx.y
				st["hz"] = rhz.x; st["vhz"] = rhz.y
				st["kx"] = rkx.x; st["vkx"] = rkx.y
				st["ax"] = rax.x; st["vax"] = rax.y
				st["fx"] = rfx.x; st["vfx"] = rfx.y
		elif _is_spider():
			for li in range(_rd_limbs.size()):
				var st: Dictionary = _rd_limbs[li]
				var sx := float(st["sx"])
				var sz := float(st["sz"])
				var rux := _step_joint(float(st["ux"]), float(st["vux"]), float(st["tux"]), 14.0, 3.6, g_loc.z * sz * 1.1, -0.85, 0.85, h)
				var ruy := _step_joint(float(st["uy"]), float(st["vuy"]), float(st["tuy"]), 11.0, 3.4, -acc_loc.x * 0.05, -0.65, 0.65, h)
				var ruz := _step_joint(float(st["uz"]), float(st["vuz"]), float(st["tuz"]), 14.0, 3.6, g_loc.x * sx * 1.3, -0.95, 0.95, h)
				var rlx := _step_joint(float(st["lx"]), float(st["vlx"]), float(st["tlx"]), 15.0, 3.8, 0.0, -0.95, 0.95, h)
				var rlz := _step_joint(float(st["lz"]), float(st["vlz"]), float(st["tlz"]), 15.0, 3.8, -g_loc.x * sx * 1.1, -1.15, 1.15, h)
				st["ux"] = rux.x; st["vux"] = rux.y
				st["uy"] = ruy.x; st["vuy"] = ruy.y
				st["uz"] = ruz.x; st["vuz"] = ruz.y
				st["lx"] = rlx.x; st["vlx"] = rlx.y
				st["lz"] = rlz.x; st["vlz"] = rlz.y

		# 6. Clean settle / sleep condition so resting wrecks cost zero CPU
		if _rd_time > 1.35 and contact_cnt >= 2 and _rd_vel.length() < 0.28 and _rd_ang_vel.length() < 0.06:
			_rd_settled = true
			_ragdoll_active = false
			break
		if _rd_time > 4.6:
			_rd_settled = true
			_ragdoll_active = false
			break

	_sync_ragdoll_visuals()

func _sync_ragdoll_visuals() -> void:
	if _ragdoll_pivot != null:
		_ragdoll_pivot.basis = _rd_basis
		_ragdoll_pivot.position = _rd_pos - _rd_basis * _rd_com_local
	if _col_wreck_shape != null and is_instance_valid(_col_wreck_shape):
		_col_wreck_shape.position = Vector3(_rd_pos.x, maxf(3.0, _rd_pos.y * 0.35), _rd_pos.z)

	if _is_quadruped() and _skel != null:
		if _b_head >= 0:
			_skel.set_bone_pose_position(_b_head, _rest_head_pos)
			_skel.set_bone_pose_rotation(_b_head, _quat_yxz(ATAT_REST_HEAD_PITCH + _rd_head_p, _rd_head_y, _rd_head_r))
		for li in range(mini(_leg_bones.size(), _rd_limbs.size())):
			var lb: Dictionary = _leg_bones[li]
			var st: Dictionary = _rd_limbs[li]
			_skel.set_bone_pose_rotation(int(lb["upper"]), _quat_xyz(float(st["ux"]), 0.0, float(st["uz"])))
			_skel.set_bone_pose_rotation(int(lb["lower"]), _quat_xyz(float(st["lx"]), 0.0, 0.0))
			_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(float(st["fx"]), 0.0, -float(st["uz"]) * 0.5))
	elif walker_kind == "atst":
		if _atst_has_skel and _skel != null:
			if _atst_b_head >= 0:
				_skel.set_bone_pose_position(_atst_b_head, _atst_rest_head_pos)
				_skel.set_bone_pose_rotation(_atst_b_head, _quat_yxz(_rd_head_p, _rd_head_y, _rd_head_r))
			for li in range(mini(_atst_leg_bones.size(), _rd_limbs.size())):
				var lb: Dictionary = _atst_leg_bones[li]
				var st: Dictionary = _rd_limbs[li]
				var hx := float(st["hx"])
				var kx := float(st["kx"])
				_skel.set_bone_pose_rotation(int(lb["hip"]), _quat_xyz(hx, 0.0, float(st["hz"])))
				_skel.set_bone_pose_rotation(int(lb["knee"]), _quat_xyz(kx, 0.0, 0.0))
				_skel.set_bone_pose_rotation(int(lb["ankle"]), _quat_xyz(float(st["ax"]), 0.0, 0.0))
				_skel.set_bone_pose_rotation(int(lb["foot"]), _quat_xyz(float(st["fx"]), 0.0, 0.0))
				_atst_cur_leg_rx[li] = hx + kx
		else:
			if _atst_head != null:
				_atst_head.position.y = _rest_head_y
				_atst_head.quaternion = _quat_yxz(_rd_head_p, _rd_head_y, _rd_head_r)
			if _rd_limbs.size() >= 2:
				if _atst_leg_l != null:
					_atst_leg_l.rotation = Vector3(float(_rd_limbs[0]["hx"]), 0.0, float(_rd_limbs[0]["hz"]))
					_atst_cur_leg_rx[0] = _atst_leg_l.rotation.x
				if _atst_leg_r != null:
					_atst_leg_r.rotation = Vector3(float(_rd_limbs[1]["hx"]), 0.0, float(_rd_limbs[1]["hz"]))
					_atst_cur_leg_rx[1] = _atst_leg_r.rotation.x
	elif _is_atte() and _skel != null:
		if _atte_b_turret_yaw >= 0:
			var rest_y := _skel.get_bone_rest(_atte_b_turret_yaw).basis.get_rotation_quaternion()
			_skel.set_bone_pose_rotation(_atte_b_turret_yaw, rest_y * Quaternion(Vector3.UP, clampf(_rd_head_y, -1.35, 1.35)))
		if _atte_b_turret_pitch >= 0 and _atte_b_turret_pitch != _atte_b_turret_yaw:
			var rest_p := _skel.get_bone_rest(_atte_b_turret_pitch).basis.get_rotation_quaternion()
			_skel.set_bone_pose_rotation(_atte_b_turret_pitch, rest_p * Quaternion(Vector3.BACK, clampf(-_rd_head_p, -0.45, 0.45)))
	elif _is_spider() and _spider_has_skel and _skel != null:
		if _spider_b_turret >= 0:
			_skel.set_bone_pose_position(_spider_b_turret, _spider_rest_turret_pos)
			_skel.set_bone_pose_rotation(_spider_b_turret, _quat_yxz(_rd_head_p * 0.6, _rd_head_y, _rd_head_r))
		for li in range(mini(_spider_legs.size(), _rd_limbs.size())):
			var lg: Dictionary = _spider_legs[li]
			var st: Dictionary = _rd_limbs[li]
			_skel.set_bone_pose_rotation(int(lg["upper"]), _quat_xyz(float(st["ux"]), float(st["uy"]), float(st["uz"])))
			_skel.set_bone_pose_rotation(int(lg["lower"]), _quat_xyz(float(st["lx"]), 0.0, float(st["lz"])))

func _update_wake_rings() -> void:
	if _snow_mode or _is_atte() or _is_atap() or _is_spider():
		for wr in _wake_rings:
			if wr.visible:
				wr.visible = false
		return
	if _is_quadruped() and _skel != null:
		var in_water := (_ground_pos.y < _water_y + 0.85) and alive
		var u := fposmod(_walk_phase / TAU, 1.0)
		for r in range(mini(_wake_rings.size(), _leg_bones.size())):
			var wr := _wake_rings[r]
			if not in_water:
				wr.visible = false
				continue
			var bi_f := int(_leg_bones[r]["foot"])
			var fw := (_skel.global_transform * _skel.get_bone_global_pose(bi_f)).origin
			# Synchronized to EXACT foot plant beat_start (RL=0.00, FL=0.25, RR=0.50, FR=0.75)!
			var stomp_age := fposmod(u - float(_leg_bones[r]["beat_start"]) + 1.0, 1.0)
			var expand := 0.86 + clampf(stomp_age * 2.2, 0.0, 0.95) * exp(-stomp_age * 2.8) * 1.15
			var alpha_p := clampf(0.32 + exp(-stomp_age * 4.5) * 0.56, 0.20, 0.86)
			wr.visible = true
			wr.global_position = Vector3(fw.x, _water_y + 0.22, fw.z)
			wr.scale = Vector3(expand, 1.0, expand)
			if r < _wake_mats.size() and _wake_mats[r] != null:
				_wake_mats[r].set_shader_parameter("opacity", alpha_p)
	elif walker_kind == "atst" and not _wake_rings.is_empty():
		var wr0 := _wake_rings[0]
		var wet := (_ground_pos.y < _water_y + 0.45) and alive
		wr0.visible = wet
		if wet:
			var p := 0.55 + absf(sin(_walk_phase)) * 0.16
			wr0.global_position = Vector3(_ground_pos.x, _water_y + 0.18, _ground_pos.z)
			wr0.scale = Vector3(p, 1.0, p)

func _find_combat_target() -> Dictionary:
	var best_pos := Vector3.ZERO
	var found := false
	var max_r := 820.0 if _is_quadruped() else (680.0 if _is_atte() else (560.0 if walker_kind == "homing_spider" else 460.0))
	var max_r2 := max_r * max_r
	var best_score := 1.0e18
	var max_arc := 0.88 if _is_quadruped() else (1.42 if (_is_atte() or _is_spider()) else 1.38)
	var head_y := _ground_pos.y + ((52.0 if walker_kind == "atat" else 64.0) if _is_quadruped() else (15.5 if _is_atte() else (12.8 if walker_kind == "homing_spider" else (3.2 if walker_kind == "dwarf_spider" else 16.0))))

	var candidates: Array[Node3D] = []
	if _player_ref != null and is_instance_valid(_player_ref):
		candidates.append(_player_ref)
	for n in _target_pool:
		if is_instance_valid(n):
			candidates.append(n)

	var best_g_pos := Vector3.ZERO
	var best_g_score := 1.0e18
	var found_ground_unit := false
	for c in candidates:
		if c == self or not is_instance_valid(c):
			continue
		if c.get("alive") != null and not bool(c.get("alive")):
			continue
		var c_fac := str(c.get("faction")) if c.get("faction") != null else ""
		if c_fac.is_empty() or c_fac == faction:
			continue
		# Ground-relative altitude cap: AT-AT/AT-ACT focus strictly on ground & very low-altitude targets!
		var rel_alt := c.global_position.y - _ground_pos.y
		var is_ground_walker: bool = (c.get("walker_kind") != null)
		if _is_quadruped():
			if not is_ground_walker and rel_alt > 46.0:
				continue
		elif rel_alt > 320.0:
			continue
		var d2 := c.global_position.distance_squared_to(global_position)
		if d2 >= max_r2:
			continue
		if _is_quadruped() and not is_ground_walker and d2 > 480.0 * 480.0:
			continue
		var dx := c.global_position.x - _ground_pos.x
		var dz := c.global_position.z - _ground_pos.z
		var rel_yaw := wrapf(atan2(dx, dz) - _yaw, -PI, PI)
		var eff_arc: float = ATAT_MAX_HEAD_YAW if (_is_quadruped() and not is_ground_walker) else max_arc
		if absf(rel_yaw) > eff_arc:
			continue
		var vel := Vector3.ZERO
		if c.get("velocity_world") is Vector3:
			vel = c.get("velocity_world") as Vector3
		elif c.get("_vel") is Vector3:
			vel = c.get("_vel") as Vector3
		var aim_pt := c.global_position + vel * 0.25
		if is_ground_walker or rel_alt <= 22.0:
			if d2 < best_g_score:
				best_g_score = d2
				best_g_pos = aim_pt
				found_ground_unit = true
		else:
			var weight: float = 0.45 if rel_alt < 85.0 else 1.45
			var score_d2: float = d2 * weight
			if score_d2 < best_score:
				best_score = score_d2
				best_pos = aim_pt
				found = true
	if found_ground_unit:
		return {"found": true, "pos": best_g_pos, "head_y": head_y}
	# Quadruped walkers (AT-AT / AT-ACT) primarily bombard ground objectives (Echo Base / beach defenses),
	# only breaking off briefly if a very low-flying target passes right down their forward chin guns!
	var prefer_ground_obj: bool = _has_ground_target and (_is_quadruped() or (_is_atte() and not found))
	if prefer_ground_obj and (not found or (_is_quadruped() and best_score > 260.0 * 260.0 * 0.45)):
		var gdx := _primary_ground_target.x - _ground_pos.x
		var gdz := _primary_ground_target.z - _ground_pos.z
		var gd := sqrt(gdx * gdx + gdz * gdz)
		var g_ry := wrapf(atan2(gdx, gdz) - _yaw, -PI, PI)
		if gd < 2100.0 and absf(g_ry) <= 1.20:
			best_pos = _primary_ground_target + Vector3(_rng.randf_range(-28.0, 28.0), _rng.randf_range(-4.0, 6.0), _rng.randf_range(-28.0, 28.0))
			found = true
	return {"found": found, "pos": best_pos, "head_y": head_y}

func _find_ground_ball_target(rear_arc: bool = false) -> Dictionary:
	var best_pos := Vector3.ZERO
	var found := false
	var max_r2 := 520.0 * 520.0
	var best_d2 := max_r2
	for c in _target_pool:
		if c == self or not is_instance_valid(c):
			continue
		if c.get("alive") != null and not bool(c.get("alive")):
			continue
		var c_fac := str(c.get("faction")) if c.get("faction") != null else ""
		if c_fac.is_empty() or c_fac == faction:
			continue
		var rel_alt := c.global_position.y - _ground_pos.y
		if rel_alt > 95.0:
			continue
		var d2 := c.global_position.distance_squared_to(global_position)
		if d2 >= best_d2:
			continue
		var dx := c.global_position.x - _ground_pos.x
		var dz := c.global_position.z - _ground_pos.z
		var rel_yaw := wrapf(atan2(dx, dz) - _yaw, -PI, PI)
		var in_arc := (absf(rel_yaw) >= deg_to_rad(100.0)) if rear_arc else (absf(rel_yaw) <= 1.35)
		if in_arc:
			best_d2 = d2
			best_pos = c.global_position
			found = true
	return {"found": found, "pos": best_pos}

func _char_walker_hull() -> void:
	if _hull_charred or _model_root == null:
		return
	_hull_charred = true
	var stk: Array[Node] = [_model_root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var dup := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						dup.albedo_color = dup.albedo_color.darkened(0.52)
						dup.roughness = maxf(dup.roughness, 0.88)
						mi.set_surface_override_material(s, dup)
		for ch in cur.get_children():
			stk.append(ch)

func _spawn_impact_debris(local_origin: Vector3, count: int, speed_mul: float = 1.0) -> void:
	if _rig_pivot == null:
		return
	if _debris_box_mesh == null:
		_debris_box_mesh = BoxMesh.new()
		_debris_box_mesh.size = Vector3(1.0, 0.28, 1.35)
	if _debris_char_mat == null:
		_debris_char_mat = StandardMaterial3D.new()
		_debris_char_mat.albedo_color = Color(0.11, 0.11, 0.12)
		_debris_char_mat.metallic = 0.62
		_debris_char_mat.roughness = 0.82
		_debris_char_mat.emission_enabled = true
		_debris_char_mat.emission = Color(0.95, 0.34, 0.08)
		_debris_char_mat.emission_energy_multiplier = 0.12
	var base_sc := 3.4 if _is_quadruped() else (2.4 if _is_atte() else 1.4)
	for di in range(count):
		var mi := MeshInstance3D.new()
		mi.mesh = _debris_box_mesh
		mi.material_override = _debris_char_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.scale = Vector3(
			base_sc * _rng.randf_range(0.55, 1.35),
			base_sc * _rng.randf_range(0.45, 1.15),
			base_sc * _rng.randf_range(0.65, 1.45)
		)
		mi.position = local_origin + Vector3(_rng.randf_range(-4.0, 4.0), _rng.randf_range(0.5, 4.5), _rng.randf_range(-4.0, 4.0))
		mi.rotation = Vector3(_rng.randf() * TAU, _rng.randf() * TAU, _rng.randf() * TAU)
		_rig_pivot.add_child(mi)
		var ang_d := _rng.randf() * TAU
		var h_spd := _rng.randf_range(16.0, 42.0) * speed_mul * (1.25 if _is_heavy_walker() else 0.85)
		_debris_chunks.append({
			"node": mi,
			"vel": Vector3(cos(ang_d) * h_spd, _rng.randf_range(16.0, 36.0) * speed_mul, sin(ang_d) * h_spd),
			"spin": Vector3(_rng.randf_range(-7.0, 7.0), _rng.randf_range(-7.0, 7.0), _rng.randf_range(-7.0, 7.0)),
			"age": 0.0,
			"life": _rng.randf_range(2.6, 4.4),
		})

func _spawn_wreck_smoke_and_fire() -> void:
	# Persistent Battlefront-style dark billowing smoke column & smoldering hull fire rising from the downed walker!
	if _wreck_fx_root != null or _rig_pivot == null or _vfx == null:
		return
	_vfx._ensure_vfx_textures()
	var soot_sh: Shader = _vfx._soot_shader
	var puff_t: Texture2D = _vfx._puff_tex
	if soot_sh == null:
		return
	_wreck_fx_root = Node3D.new()
	_wreck_fx_root.name = "WalkerWreckSmokeColumn"
	_wreck_fx_root.position = Vector3(_rd_pos.x, maxf(3.0, _rd_pos.y), _rd_pos.z)
	_rig_pivot.add_child(_wreck_fx_root)
	_wreck_wind_dir = Vector3(_rng.randf_range(-0.32, 0.32), 1.0, _rng.randf_range(-0.42, -0.14)).normalized()

	var sc := 16.0 if _is_quadruped() else (11.5 if _is_atte() else 7.2)
	var puff_cnt := 4 if _is_mobile else 6
	for pi in range(puff_cnt):
		var sn := MeshInstance3D.new()
		sn.mesh = _vfx._quad_mesh
		sn.scale = Vector3.ONE * sc
		var smat := ShaderMaterial.new()
		smat.shader = soot_sh
		if puff_t != null:
			smat.set_shader_parameter("puff_tex", puff_t)
		smat.set_shader_parameter("ember_col", Color(1.0, 0.44, 0.08))
		smat.set_shader_parameter("ember_amt", 0.52)
		smat.set_shader_parameter("opacity", 0.0)
		sn.material_override = smat
		sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_wreck_fx_root.add_child(sn)
		_wreck_smoke_nodes.append(sn)
		_wreck_smoke_mats.append(smat)

	# Glowing pulsing furnace core inside cracked upper armor
	SquadronCapital._ensure_breach_resources()
	if SquadronCapital._furnace_shader != null:
		_wreck_fire_mat = ShaderMaterial.new()
		_wreck_fire_mat.shader = SquadronCapital._furnace_shader
		_wreck_fire_mat.set_shader_parameter("pulse_t", 0.0)
		_wreck_fire_mat.set_shader_parameter("seed", float(_walker_idx) * 2.13 + 0.7)
		_wreck_fire_mat.set_shader_parameter("gain", 3.4)
		_wreck_fire_mat.set_shader_parameter("billboard", 1.0)
		_wreck_fire_node = MeshInstance3D.new()
		var fq := QuadMesh.new()
		fq.size = Vector2(sc * 0.92, sc * 0.92)
		_wreck_fire_node.mesh = fq
		_wreck_fire_node.position = Vector3(0.0, sc * 0.12, 0.0)
		_wreck_fire_node.material_override = _wreck_fire_mat
		_wreck_fire_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_wreck_fx_root.add_child(_wreck_fire_node)

func _update_wreck_fx(dt: float) -> void:
	# 1. Update flying molten armor debris chunks
	for di in range(_debris_chunks.size() - 1, -1, -1):
		var d: Dictionary = _debris_chunks[di]
		var dn: MeshInstance3D = d["node"] as MeshInstance3D
		if dn == null or not is_instance_valid(dn):
			_debris_chunks.remove_at(di)
			continue
		var age_d: float = float(d["age"]) + dt
		d["age"] = age_d
		if age_d >= float(d["life"]):
			dn.queue_free()
			_debris_chunks.remove_at(di)
			continue
		var vel_d: Vector3 = d["vel"] as Vector3
		vel_d.y -= 28.0 * dt
		dn.position += vel_d * dt
		if dn.position.y < 0.35:
			dn.position.y = 0.35
			vel_d.y = absf(vel_d.y) * 0.32
			vel_d.x *= 0.62
			vel_d.z *= 0.62
		d["vel"] = vel_d
		var sp_d: Vector3 = d["spin"] as Vector3
		dn.rotate_x(sp_d.x * dt)
		dn.rotate_y(sp_d.y * dt)
		dn.rotate_z(sp_d.z * dt)

	# 2. Delayed Empire-Strikes-Back secondary neck/reactor detonation right after ground slam!
	if _slam_secondary_t > 0.0:
		_slam_secondary_t -= dt
		if _slam_secondary_t <= 0.0:
			var sec_sc := 5.8 if _is_quadruped() else (4.4 if _is_atte() else 3.0)
			var neck_off := _rd_pos + _rd_basis * Vector3(0.0, 6.0, 12.0 if _is_quadruped() else 3.0)
			_walker_blast(neck_off, sec_sc, false)

	# 3. Persistent billowing dark smoke column + flickering hull fire rising from fallen wreck
	if _wreck_fx_root == null or not is_instance_valid(_wreck_fx_root):
		return
	_wreck_fx_t += dt
	var anchor_h := maxf(2.6, _rd_pos.y * 0.85)
	_wreck_fx_root.position = Vector3(_rd_pos.x, anchor_h, _rd_pos.z)
	if _wreck_fire_mat != null:
		_wreck_fire_mat.set_shader_parameter("pulse_t", _wreck_fx_t)
	var sc := 16.0 if _is_quadruped() else (11.5 if _is_atte() else 7.2)
	var cnt := _wreck_smoke_nodes.size()
	for si in range(cnt):
		var ph := fposmod(_wreck_fx_t * 0.22 + float(si) / float(maxi(1, cnt)), 1.0)
		var sn := _wreck_smoke_nodes[si]
		var sm := _wreck_smoke_mats[si]
		var rise := lerpf(sc * 0.16, sc * 4.4, ph)
		var shear := ph * ph * sc * 1.95
		sn.position = Vector3(_wreck_wind_dir.x * shear, rise, _wreck_wind_dir.z * shear)
		sn.scale = Vector3.ONE * sc * lerpf(1.15, 3.65, ph)
		sm.set_shader_parameter("opacity", sin(ph * PI) * 0.84)
		sm.set_shader_parameter("ember_amt", pow(1.0 - ph, 1.85) * 0.62)

func _walker_blast(local_off: Vector3, scale_v: float, splash_water: bool = false) -> void:
	if _vfx == null:
		return
	var wp := _rig_pivot.to_global(local_off) if is_inside_tree() else (global_position + local_off - Vector3(0.0, _center_h, 0.0))
	var col := Color(0.84, 0.94, 0.98) if splash_water else Color(1.0, 0.56, 0.16)
	_vfx.spawn_explosion(wp, scale_v, col, true)

func _update_collapse(dt: float) -> void:
	var rate := 0.34 if _is_heavy_walker() else 0.48
	_collapse_t = minf(1.0, _collapse_t + dt * rate)
	_step_ragdoll_physics(dt)
	_update_wreck_fx(dt)

	if _is_quadruped():
		var sc_y := 0.80 if walker_kind == "atat" else 1.0
		if _collapse_stage == 0 and _collapse_t >= 0.10:
			_collapse_stage = 1
			_walker_blast(_rd_pos + _rd_basis * Vector3(0.0, 8.0 * sc_y, 16.0 * sc_y), 3.4)
		elif _collapse_stage == 1 and _collapse_t >= 0.38:
			_collapse_stage = 2
			_walker_blast(_rd_pos + _rd_basis * Vector3(_collapse_dir * 6.0, 2.0 * sc_y, -8.0), 3.2)
		elif _collapse_stage == 2 and _collapse_t >= 0.82:
			_collapse_stage = 3
			var reef := (not _snow_mode) and (_ground_pos.y < _water_y + 0.5)
			if not _rd_slammed:
				_walker_blast(Vector3(_rd_pos.x, 4.0, _rd_pos.z), 4.6, reef or _snow_mode)
	else:
		if _collapse_stage == 0 and _collapse_t >= 0.45:
			_collapse_stage = 1
			if not _rd_slammed:
				_walker_blast(Vector3(_rd_pos.x, 3.0, _rd_pos.z), 2.8, (not _snow_mode) and (_ground_pos.y < _water_y + 0.4))

func get_world_stride_length() -> float:
	if walker_kind == "atact":
		return ATACT_RAW_STRIDE_PER_CYCLE * _walk_scale.z
	if walker_kind == "atat":
		return ATAT_RAW_STRIDE_PER_CYCLE * _walk_scale.z
	if _is_atte():
		return ATTE_RAW_STRIDE_PER_CYCLE * _walk_scale.z
	if _is_atap():
		return _atap_raw_stride * _walk_scale.z
	if walker_kind == "homing_spider":
		return ((2.0 * 2.92 * sin(HOMING_SPIDER_SWING_RAD)) / HOMING_SPIDER_STANCE_FRAC) * _walk_scale.z
	if walker_kind == "dwarf_spider":
		return ((2.0 * 0.59 * sin(DWARF_SPIDER_SWING_RAD)) / DWARF_SPIDER_STANCE_FRAC) * _walk_scale.z
	return ATST_RAW_STRIDE_PER_CYCLE * _walk_scale.z

func get_cycle_period() -> float:
	if walker_kind == "atact":
		return ATACT_CYCLE_PERIOD
	if walker_kind == "atat":
		return ATAT_CYCLE_PERIOD
	if _is_atte():
		return ATTE_CYCLE_PERIOD
	if _is_atap():
		return ATAP_CYCLE_PERIOD
	if walker_kind == "homing_spider":
		return HOMING_SPIDER_CYCLE_PERIOD
	if walker_kind == "dwarf_spider":
		return DWARF_SPIDER_CYCLE_PERIOD
	return ATST_CYCLE_PERIOD

func get_foot_world_positions() -> Array[Vector3]:
	var out: Array[Vector3] = []
	if _skel == null or not is_inside_tree():
		return out
	_skel.force_update_all_bone_transforms()
	if _is_quadruped():
		for lb in _leg_bones:
			var bi := int(lb["foot"])
			if bi >= 0:
				out.append((_skel.global_transform * _skel.get_bone_global_pose(bi)).origin)
	elif _is_atte():
		for lc in _atte_leg_chains:
			var bi := int(lc["bot"])
			if bi < 0:
				bi = int(lc["ik"])
			if bi >= 0:
				out.append((_skel.global_transform * _skel.get_bone_global_pose(bi)).origin)
	elif _is_atap():
		for bi in [_atap_b_foot_l, _atap_b_foot_r, _atap_b_foot_front]:
			if bi >= 0:
				out.append((_skel.global_transform * _skel.get_bone_global_pose(bi)).origin)
	elif walker_kind == "atst" and _atst_has_skel:
		for lb in _atst_leg_bones:
			var bi := int(lb["foot"])
			if bi >= 0:
				out.append((_skel.global_transform * _skel.get_bone_global_pose(bi)).origin)
	return out

func _advance_sim(dt: float, allow_combat: bool) -> void:
	_elapsed += dt
	_stagger_t = maxf(0.0, _stagger_t - dt)
	_recoil_t = maxf(0.0, _recoil_t - dt)
	_update_stomp_plumes(dt)
	if not alive:
		if _collapse_t < 1.0 or _ragdoll_active:
			_update_collapse(dt)
		else:
			_update_wreck_fx(dt)
		return

	# 0. AT-AP 3rd Center Stabilizer Leg Deployment State Machine (March -> Brace -> Fire -> Retract)
	var atap_can_walk := true
	if _is_atap():
		if _atap_brace_forced:
			atap_can_walk = (_atap_brace_u <= 0.001)
		else:
			if _atap_mode == "walk":
				if allow_combat and not neutral_observer:
					_atap_march_timer -= dt
					if _atap_march_timer <= 0.0:
						_atap_mode = "deploying"
						_atap_mode_t = 0.0
			elif _atap_mode == "deploying":
				atap_can_walk = false
				_atap_brace_u = minf(1.0, _atap_brace_u + dt / 0.55)
				if _atap_brace_u >= 1.0:
					_atap_mode = "braced_fire"
					_atap_mode_t = 0.0
					if _skel != null and _atap_b_foot_front >= 0 and is_inside_tree():
						var f3p := (_skel.global_transform * _skel.get_bone_global_pose(_atap_b_foot_front)).origin
						_spawn_stomp_plume(Vector3(f3p.x, _ground_pos.y + 0.35, f3p.z), 2.8, Color(0.84, 0.56, 0.36))
			elif _atap_mode == "braced_fire":
				atap_can_walk = false
				_atap_mode_t += dt
				if _atap_mode_t >= 1.45:
					_atap_mode = "retracting"
					_atap_mode_t = 0.0
			elif _atap_mode == "retracting":
				atap_can_walk = false
				_atap_brace_u = maxf(0.0, _atap_brace_u - dt / 0.50)
				if _atap_brace_u <= 0.0:
					_atap_mode = "walk"
					_atap_march_timer = _rng.randf_range(4.8, 7.2)

	# 1. Waypoint Patrol Navigation with EXACT Zero-Slip Stride-Length Lock!
	var prev_gx := _ground_pos.x
	var prev_gz := _ground_pos.z
	var cur_travel_spd := 0.0
	var world_stride := maxf(0.5, get_world_stride_length())
	if _waypoints.size() >= 2 and atap_can_walk:
		var tgt := _waypoints[_wp_idx]
		var to_wp := Vector2(tgt.x - _ground_pos.x, tgt.z - _ground_pos.z)
		var dist_wp := to_wp.length()
		if dist_wp < (26.0 if _is_heavy_walker() else 14.0):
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
		cur_travel_spd = _move_speed * spd_fac
		_ground_pos.x += fwd.x * cur_travel_spd * dt
		_ground_pos.z += fwd.y * cur_travel_spd * dt
		# Exact mathematical stride lock: d(walk_phase)/dt = (v / world_stride) * TAU -> 0.000 m/s foot slip!
		_walk_phase += (cur_travel_spd / world_stride) * TAU * dt
	elif atap_can_walk:
		cur_travel_spd = _move_speed * 0.5
		_walk_phase += (cur_travel_spd / world_stride) * TAU * dt

	var gy := _sample_ground(_ground_pos.x, _ground_pos.z)
	if not _snow_mode and not _is_atte() and not _is_atap() and not _is_spider():
		gy = maxf(_water_y - (3.6 if _is_quadruped() else 1.6), gy)
	_ground_pos.y = gy
	if dt > 0.0001:
		velocity_world = Vector3((_ground_pos.x - prev_gx) / dt, 0.0, (_ground_pos.z - prev_gz) / dt)
	position = Vector3(_ground_pos.x, _ground_pos.y + _center_h, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	# Terrain-slope alignment + AT-TE center torso flex over uneven canyon slopes!
	if _ground_fn.is_valid() and _rig_pivot != null:
		var sp_d := 12.0 if _is_heavy_walker() else 5.5
		var fx_s := sin(_yaw) * sp_d
		var fz_s := cos(_yaw) * sp_d
		var rx_s := cos(_yaw) * sp_d
		var rz_s := -sin(_yaw) * sp_d
		var yf := _sample_ground(_ground_pos.x + fx_s, _ground_pos.z + fz_s)
		var yb := _sample_ground(_ground_pos.x - fx_s, _ground_pos.z - fz_s)
		var yr := _sample_ground(_ground_pos.x + rx_s, _ground_pos.z + rz_s)
		var yl := _sample_ground(_ground_pos.x - rx_s, _ground_pos.z - rz_s)
		var slope_k := 0.85 if _is_atte() else (0.76 if _is_spider() else (0.30 if _is_quadruped() else 0.25))
		var want_sp := clampf(-atan2(yf - yb, sp_d * 2.0) * slope_k, -0.34, 0.34)
		var want_sr := clampf(atan2(yr - yl, sp_d * 2.0) * slope_k, -0.28, 0.28)
		var sl_a := clampf(dt * 4.2, 0.0, 1.0)
		_slope_pitch = lerpf(_slope_pitch, want_sp, sl_a)
		_slope_roll = lerpf(_slope_roll, want_sr, sl_a)
		if _is_atte():
			var crest_curv := clampf((yf + yb - 2.0 * _ground_pos.y) / maxf(8.0, sp_d * 2.0), -0.20, 0.20)
			_atte_torso_flex = lerpf(_atte_torso_flex, crest_curv * 0.85, sl_a)
		var atte_rec := (-0.042 * clampf(_recoil_t / 0.28, 0.0, 1.0)) if _is_atte() else 0.0
		_rig_pivot.rotation = Vector3(_slope_pitch + atte_rec, 0.0, _slope_roll)

	# Progressive low-HP battle damage sparks/smoke while wounded walker is still advancing!
	if hp < max_hp * 0.50 and _vfx != null:
		_dmg_smoke_cd -= dt
		if _dmg_smoke_cd <= 0.0:
			var sev := clampf(1.0 - hp / maxf(1.0, max_hp * 0.50), 0.0, 1.0)
			_dmg_smoke_cd = lerpf(1.25, 0.42, sev) * (1.5 if _is_mobile else 1.0)
			var p_near := _player_ref == null or not is_instance_valid(_player_ref) or _player_ref.global_position.distance_squared_to(global_position) < 950.0 * 950.0
			if p_near:
				var off_d := Vector3(_rng.randf_range(-4.5, 4.5), _center_h * 0.22, _rng.randf_range(-6.0, 6.0))
				_vfx.spawn_explosion(global_position + off_d, lerpf(0.65, 1.35, sev), Color(1.0, 0.50, 0.14), false)

	# 2. Synchronized Foot-Stomp Audio & Volumetric Snow / Lagoon-Spray / Geonosis-Dust Plumes!
	var fx_in_range := (_player_ref == null) or (is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(global_position) < 620.0 * 620.0)
	var sfx_in_range := (_player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(global_position) < 520.0 * 520.0)
	if _is_quadruped():
		var stomp_idx := int(floorf((_walk_phase / TAU) * 4.0))
		if stomp_idx != _last_stomp_idx:
			_last_stomp_idx = stomp_idx
			if sfx_in_range:
				_play_sfx_3d(_ground_pos, "atat_step", -3.2, 520.0)
			if fx_in_range and _skel != null and _leg_bones.size() == 4 and is_inside_tree():
				# Map exact beat index (0:RL, 1:FL, 2:RR, 3:FR) to _leg_bones order (0:FL, 1:FR, 2:RL, 3:RR)
				var beat_to_leg := [2, 0, 3, 1]
				var li_s: int = beat_to_leg[posmod(stomp_idx, 4)]
				var bi_f := int(_leg_bones[li_s]["foot"])
				if bi_f >= 0:
					var fpos := (_skel.global_transform * _skel.get_bone_global_pose(bi_f)).origin
					var wading_water: bool = (not _snow_mode) and (_ground_pos.y <= _water_y + 1.8)
					if wading_water:
						_spawn_stomp_plume(Vector3(fpos.x, _water_y + 0.85, fpos.z), 4.6, Color(0.86, 0.97, 1.0))
					else:
						var puff_col := Color(0.92, 0.96, 1.0) if _snow_mode else Color(0.84, 0.74, 0.60)
						_spawn_stomp_plume(Vector3(fpos.x, _sample_ground(fpos.x, fpos.z) + 0.45, fpos.z), 4.2 if _snow_mode else 3.4, puff_col)
	elif _is_atte():
		var tri_idx := int(floorf((_walk_phase / TAU) * 2.0))
		if tri_idx != _atte_last_tripod_idx:
			_atte_last_tripod_idx = tri_idx
			if sfx_in_range:
				_play_sfx_3d(_ground_pos, "atat_step", -5.5, 420.0)
			if fx_in_range and _skel != null and not _atte_leg_chains.is_empty() and is_inside_tree():
				var grp_a := (posmod(tri_idx, 2) == 0)
				var puff_legs := [0, 3, 4] if grp_a else [1, 2, 5]
				for pli in puff_legs:
					if pli < _atte_leg_chains.size():
						var bi_b := int(_atte_leg_chains[pli]["bot"])
						if bi_b >= 0:
							var fp := (_skel.global_transform * _skel.get_bone_global_pose(bi_b)).origin
							_spawn_stomp_plume(Vector3(fp.x, _sample_ground(fp.x, fp.z) + 0.35, fp.z), 2.4, Color(0.82, 0.56, 0.36))
	elif _is_atap():
		if atap_can_walk:
			var ap_step := int(floorf((_walk_phase / TAU) * 2.0))
			if ap_step != _atap_last_step_idx:
				_atap_last_step_idx = ap_step
				if sfx_in_range:
					_play_sfx_3d(_ground_pos, "atst_step", -5.0, 360.0)
				if fx_in_range and _skel != null and is_inside_tree():
					var bi_af := _atap_b_foot_l if (posmod(ap_step, 2) == 0) else _atap_b_foot_r
					if bi_af >= 0:
						var fp_ap := (_skel.global_transform * _skel.get_bone_global_pose(bi_af)).origin
						_spawn_stomp_plume(Vector3(fp_ap.x, _sample_ground(fp_ap.x, fp_ap.z) + 0.35, fp_ap.z), 2.2, Color(0.82, 0.56, 0.36))
	elif walker_kind == "atst":
		var step_idx := int(floorf((_walk_phase / TAU) * 2.0))
		if step_idx != _atst_last_step_idx:
			_atst_last_step_idx = step_idx
			if sfx_in_range:
				_play_sfx_3d(_ground_pos, "atst_step", -5.2, 360.0)
			if fx_in_range and is_inside_tree():
				var st_pos := _ground_pos
				if _atst_has_skel and _skel != null and _atst_leg_bones.size() == 2:
					var bi_sf := int(_atst_leg_bones[posmod(step_idx, 2)]["foot"])
					if bi_sf >= 0:
						st_pos = (_skel.global_transform * _skel.get_bone_global_pose(bi_sf)).origin
				var puff_c := Color(0.92, 0.96, 1.0) if _snow_mode else Color(0.84, 0.74, 0.60)
				_spawn_stomp_plume(Vector3(st_pos.x, _sample_ground(st_pos.x, st_pos.z) + 0.3, st_pos.z), 2.2 if _snow_mode else 1.8, puff_c)

	# 3. Head/turret tracking & cannon fire
	var shield_up := false
	if _shield_active_fn.is_valid():
		shield_up = bool(_shield_active_fn.call())

	var want_hy := sin(_elapsed * 0.45 + float(_walker_idx) * 1.9) * (0.24 if _is_quadruped() else 0.42)
	var want_hp := (deg_to_rad(7.0) + cos(_elapsed * 0.35 + float(_walker_idx)) * deg_to_rad(3.5)) if _is_quadruped() else (0.02 + cos(_elapsed * 0.35 + float(_walker_idx)) * 0.05)
	var want_side_p := 0.0
	_use_side_cannons = (walker_kind == "atact") and (_b_side_gun_l >= 0 and _b_side_gun_r >= 0)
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
				# AT-AT / AT-ACT armored head NEVER points upward (strictly 0..+20 deg level/downward onto ground targets!)
				var raw_p := -atan2(dy, hdist)
				want_hy = clampf(ry, -ATAT_MAX_HEAD_YAW, ATAT_MAX_HEAD_YAW)
				want_hp = clampf(raw_p, ATAT_MIN_HEAD_PITCH, ATAT_MAX_HEAD_PITCH)
				var total_side_p := clampf(raw_p, -ATAT_SIDE_GUN_MAX_UP, ATAT_MAX_HEAD_PITCH)
				want_side_p = clampf(total_side_p - want_hp, -ATAT_SIDE_GUN_MAX_UP, deg_to_rad(15.0))
				if walker_kind == "atact":
					_use_side_cannons = (_b_side_gun_l >= 0 and _b_side_gun_r >= 0)
				else:
					_use_side_cannons = (raw_p < -deg_to_rad(4.0)) and (_b_side_gun_l >= 0 and _b_side_gun_r >= 0)
			elif _is_atte():
				want_hy = clampf(ry, -1.35, 1.35)
				want_hp = clampf(-atan2(dy, hdist), -0.45, 0.25)
			elif _is_atap():
				want_hy = clampf(ry, -0.45, 0.45)
				want_hp = clampf(-atan2(dy, hdist), -0.35, 0.22)
			elif _is_spider():
				want_hy = clampf(ry, -1.25, 1.25)
				want_hp = clampf(-atan2(dy, hdist), -0.35, 0.35)
			else:
				want_hy = clampf(ry, -1.18, 1.18)
				want_hp = clampf(-atan2(dy, hdist), -0.58, 0.38)

	var slew := clampf(dt * (2.6 if _is_heavy_walker() else 4.8), 0.0, 1.0)
	_head_yaw = lerpf(_head_yaw, want_hy, slew)
	_head_pitch = lerpf(_head_pitch, want_hp, slew)
	if _is_quadruped():
		_head_yaw = clampf(_head_yaw, -ATAT_MAX_HEAD_YAW, ATAT_MAX_HEAD_YAW)
		_head_pitch = clampf(_head_pitch, ATAT_MIN_HEAD_PITCH, ATAT_MAX_HEAD_PITCH)
		_side_gun_pitch = lerpf(_side_gun_pitch, want_side_p, clampf(dt * 4.8, 0.0, 1.0))

	if _is_quadruped():
		_apply_atact_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)
	elif _is_atte():
		_apply_atte_pose(dt, cur_travel_spd, _head_yaw, _head_pitch)
	elif _is_atap():
		_apply_atap_pose(dt, cur_travel_spd, _head_yaw, _head_pitch)
	elif _is_spider():
		_apply_spider_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)
	else:
		_apply_atst_pose(_walk_phase, 1.0, _head_yaw, _head_pitch)

	_update_wake_rings()

	if allow_combat and not neutral_observer and not shield_up and _vfx != null:
		_fire_cd -= dt
		var atap_ready_fire := (not _is_atap()) or (_atap_brace_u >= 0.95)
		if _fire_cd <= 0.0 and bool(tgt_info["found"]) and atap_ready_fire:
			if _is_quadruped():
				_fire_cd = _rng.randf_range(1.75, 2.75)
			elif _is_atte():
				_fire_cd = _rng.randf_range(1.95, 2.95)
			elif _is_atap():
				_fire_cd = _rng.randf_range(2.10, 3.10)
			elif walker_kind == "homing_spider":
				_fire_cd = _rng.randf_range(1.65, 2.55)
			else:
				_fire_cd = _rng.randf_range(1.05, 1.85)
			_flash_t = 0.14
			_flash_use_side_cannons = _use_side_cannons or (walker_kind == "atact")
			_recoil_t = 0.36 if _is_atap() else (0.30 if _is_heavy_walker() else 0.24)
			if walker_kind == "atst":
				_atst_fire_side = -_atst_fire_side
			var tp2: Vector3 = tgt_info["pos"] as Vector3
			var sides: Array = [0.0] if (_is_atte() or _is_atap() or _is_spider()) else [-1.0, 1.0]
			var bolt_col := Color(0.24, 0.78, 1.0) if (_is_atte() or _is_atap()) else Color(1.0, 0.22, 0.16)
			for side_s in sides:
				var muz := get_muzzle_world(float(side_s))
				var aim := tp2 + Vector3(_rng.randf_range(-10.0, 10.0), _rng.randf_range(-4.0, 4.0), _rng.randf_range(-10.0, 10.0))
				var dir := (aim - muz).normalized()
				var spd := 640.0 if _is_quadruped() else (760.0 if _is_atap() else (680.0 if _is_atte() else 650.0))
				var lmul := 1.18 if _is_quadruped() else (1.55 if _is_atap() else (1.45 if _is_atte() else 0.98))
				var wmul := 0.92 if _is_quadruped() else (1.12 if (_is_atte() or _is_atap()) else 0.80)
				var dmg := 15.0 if _is_atap() else (12.0 if _is_heavy_walker() else 6.0)
				_vfx.fire_bolt(muz, dir, spd, bolt_col, lmul, wmul, faction, dmg, false)
				var near_fx := _player_ref == null or not is_instance_valid(_player_ref) or _player_ref.global_position.distance_squared_to(muz) < 950.0 * 950.0
				if (_is_atte() or _is_atap()) and near_fx:
					_vfx.spawn_explosion(muz, 0.85 if _is_atap() else 0.78, Color(0.56, 0.84, 1.0), false)
				elif walker_kind == "homing_spider" and _spider_beam_root != null:
					_spider_beam_t = _spider_beam_dur
					var b_dist := minf(560.0, muz.distance_to(aim))
					_spider_beam_end = muz + dir * maxf(18.0, b_dist)
					_spider_beam_sweep = Vector3(_rng.randf_range(-9.0, 9.0), _rng.randf_range(-2.2, 2.2), _rng.randf_range(-9.0, 9.0))
					if near_fx:
						_vfx.spawn_explosion(_spider_beam_end, 0.92, Color(1.0, 0.24, 0.14), false)
			var mid_muz := get_muzzle_world(0.0)
			if _player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(mid_muz) < 420.0 * 420.0:
				if _is_heavy_walker() or _is_atap():
					_play_sfx_3d(mid_muz, "atat", -3.0, 520.0)
				else:
					_play_laser_3d(mid_muz, "vulture" if _is_spider() else "tie_fighter", -4.5)

		# Episode II AT-TE 4 front + 2 rear ball-turrets: rapid green anti-personnel bolts from exact End bones
		if _is_atte():
			_atte_ball_cd -= dt
			if _atte_ball_cd <= 0.0:
				_atte_ball_cd = _rng.randf_range(0.42, 0.72)
				var btgt := _find_ground_ball_target(false)
				var bpos := Vector3.ZERO
				var has_btgt := bool(btgt["found"])
				if has_btgt:
					bpos = btgt["pos"] as Vector3
				elif bool(tgt_info["found"]) and ((tgt_info["pos"] as Vector3).y < _ground_pos.y + 95.0):
					has_btgt = true
					bpos = tgt_info["pos"] as Vector3
				if has_btgt:
					var bmuz := get_atte_ball_slot_muzzle_world(_atte_ball_side % 4)
					_atte_ball_side = (_atte_ball_side + 1) % 4
					var baim := bpos + Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(-2.5, 4.5), _rng.randf_range(-6.0, 6.0))
					var bdir := (baim - bmuz).normalized()
					var bcol := Color(0.22, 1.0, 0.36)
					_vfx.fire_bolt(bmuz, bdir, 480.0, bcol, 0.95, 0.78, faction, 5.0, false)
					if _vfx.has_method("spawn_muzzle_flash"):
						_vfx.spawn_muzzle_flash(null, bmuz, bcol, 0.95)
					if _player_ref != null and is_instance_valid(_player_ref) and _player_ref.global_position.distance_squared_to(bmuz) < 340.0 * 340.0:
						_play_laser_3d(bmuz, "xwing", -8.5)
			_atte_rear_ball_cd -= dt
			if _atte_rear_ball_cd <= 0.0:
				_atte_rear_ball_cd = _rng.randf_range(0.55, 0.95)
				var rtgt := _find_ground_ball_target(true)
				if bool(rtgt["found"]):
					var rmuz := get_atte_ball_slot_muzzle_world(4 + (_atte_rear_ball_side % 2))
					_atte_rear_ball_side = 1 - _atte_rear_ball_side
					var rpos: Vector3 = rtgt["pos"] as Vector3
					var rdir := (rpos + Vector3(_rng.randf_range(-5.0, 5.0), _rng.randf_range(-2.0, 4.0), _rng.randf_range(-5.0, 5.0)) - rmuz).normalized()
					var rcol := Color(0.22, 1.0, 0.36)
					_vfx.fire_bolt(rmuz, rdir, 480.0, rcol, 0.92, 0.76, faction, 5.0, false)
					if _vfx.has_method("spawn_muzzle_flash"):
						_vfx.spawn_muzzle_flash(null, rmuz, rcol, 0.90)

		# Episode III AT-AP secondary dorsal heavy blaster (GunTop_02) & chin blaster (GunBottom_03)
		if _is_atap() and bool(tgt_info["found"]):
			_atap_sec_cd -= dt
			if _atap_sec_cd <= 0.0:
				_atap_sec_cd = _rng.randf_range(0.75, 1.35)
				_atap_sec_toggle = not _atap_sec_toggle
				var smuz := get_atap_top_muzzle_world() if _atap_sec_toggle else get_atap_chin_muzzle_world()
				var stp: Vector3 = tgt_info["pos"] as Vector3
				var sdir := (stp + Vector3(_rng.randf_range(-7.0, 7.0), _rng.randf_range(-3.0, 3.0), _rng.randf_range(-7.0, 7.0)) - smuz).normalized()
				var scol := Color(0.24, 0.84, 1.0)
				_vfx.fire_bolt(smuz, sdir, 660.0, scol, 1.05, 0.82, faction, 8.0, false)
				if _vfx.has_method("spawn_muzzle_flash"):
					_vfx.spawn_muzzle_flash(null, smuz, scol, 1.05)

		# Episode II Homing Spider underside rapid anti-personnel blaster cannon
		if walker_kind == "homing_spider" and bool(tgt_info["found"]):
			_spider_under_cd -= dt
			if _spider_under_cd <= 0.0:
				_spider_under_cd = _rng.randf_range(0.65, 1.15)
				var umuz := get_homing_spider_underside_muzzle_world()
				var utp: Vector3 = tgt_info["pos"] as Vector3
				var udir := (utp + Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(-2.5, 2.5), _rng.randf_range(-6.0, 6.0)) - umuz).normalized()
				var ucol := Color(1.0, 0.22, 0.16)
				_vfx.fire_bolt(umuz, udir, 620.0, ucol, 0.92, 0.72, faction, 5.5, false)
				if _vfx.has_method("spawn_muzzle_flash"):
					_vfx.spawn_muzzle_flash(null, umuz, ucol, 0.85)

	if _flash_t > 0.0:
		var f_on := _flash_t > 0.0
		for ci in range(_muzzle_flashes.size()):
			var fm := _muzzle_flashes[ci]
			fm.visible = f_on
			if f_on:
				var side_s := 0.0 if _muzzle_flashes.size() == 1 else (-1.0 if ci == 0 else 1.0)
				if _is_quadruped() and _flash_use_side_cannons and _b_side_gun_l >= 0 and _b_side_gun_r >= 0:
					fm.global_position = get_side_cannon_muzzle_world(side_s)
				else:
					fm.global_position = get_muzzle_world(side_s)
				var sc := 0.8 + (_flash_t / 0.14) * 0.6
				fm.scale = Vector3(sc, sc, sc)
		_flash_t = maxf(0.0, _flash_t - dt)
		if _flash_t <= 0.0:
			for fm in _muzzle_flashes:
				fm.visible = false

	if _spider_beam_t > 0.0 and _spider_beam_root != null and is_instance_valid(_spider_beam_root):
		if not is_inside_tree():
			_spider_beam_root.visible = false
		else:
			var b_frac := 1.0 - (_spider_beam_t / maxf(0.01, _spider_beam_dur))
			var b_env := lerpf(0.38, 1.0, _smoothstep(0.0, 0.08, b_frac)) * (1.0 - _smoothstep(0.74, 1.0, b_frac))
			var b_pulse := (0.86 + 0.18 * sin(_elapsed * 64.0)) * b_env
			var orig_b := get_muzzle_world(0.0)
			var end_b := _spider_beam_end + _spider_beam_sweep * (b_frac - 0.5)
			var delta_b := end_b - orig_b
			var blen := delta_b.length()
			if blen > 1.0:
				var bdir := delta_b / blen
				var mid_b := (orig_b + end_b) * 0.5
				var up_b := Vector3.UP if absf(bdir.y) < 0.94 else Vector3.RIGHT
				_spider_beam_root.visible = true
				_spider_beam_root.look_at_from_position(mid_b, end_b, up_b)
				var rad_k := maxf(0.28, b_pulse)
				if _spider_beam_core != null:
					_spider_beam_core.scale = Vector3(rad_k, blen, rad_k)
				if _spider_beam_sheath != null:
					_spider_beam_sheath.scale = Vector3(rad_k * 1.15, blen, rad_k * 1.15)
				if _spider_beam_core_mat != null:
					_spider_beam_core_mat.albedo_color.a = clampf(0.96 * b_env, 0.0, 1.0)
					_spider_beam_core_mat.emission_energy_multiplier = 6.5 * b_pulse
				if _spider_beam_sheath_mat != null:
					_spider_beam_sheath_mat.albedo_color.a = clampf(0.42 * b_env, 0.0, 1.0)
					_spider_beam_sheath_mat.emission_energy_multiplier = 3.2 * b_pulse
				if _spider_dish_mat != null:
					_spider_dish_mat.emission_energy_multiplier = lerpf(2.8, 8.2, b_pulse)
			else:
				_spider_beam_root.visible = false
		_spider_beam_t = maxf(0.0, _spider_beam_t - dt)
		if _spider_beam_t <= 0.0:
			_spider_beam_root.visible = false
			if _spider_dish_mat != null:
				_spider_dish_mat.emission_energy_multiplier = 2.8

func _process(delta: float) -> void:
	if not is_visible_in_tree():
		return
	var dt := minf(delta, 0.05)
	if _is_mobile and _player_ref != null and is_instance_valid(_player_ref):
		var d2 := _player_ref.global_position.distance_squared_to(global_position)
		var max_d := 2600.0 if _is_heavy_walker() else 1500.0
		if d2 > max_d * max_d:
			if _model_root != null and not _is_heavy_walker():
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
	if _skel != null:
		if _is_quadruped() and _leg_bones.size() > 0:
			fl_rot = _skel.get_bone_pose_rotation(int(_leg_bones[0]["upper"]))
		elif _is_spider() and _spider_legs.size() > 0:
			fl_rot = _skel.get_bone_pose_rotation(int(_spider_legs[0]["upper"]))
		elif _is_atte() and _atte_b_turret_yaw >= 0:
			fl_rot = _skel.get_bone_pose_rotation(_atte_b_turret_yaw)
	var leg_l_rx := _atst_cur_leg_rx[0] if walker_kind == "atst" else (_atst_leg_l.rotation.x if _atst_leg_l != null else 0.0)
	var leg_r_rx := _atst_cur_leg_rx[1] if walker_kind == "atst" else (_atst_leg_r.rotation.x if _atst_leg_r != null else 0.0)
	var tilt_deg := rad_to_deg(acos(clampf((_rd_basis * Vector3.UP).dot(Vector3.UP), -1.0, 1.0))) if not alive else 0.0
	var fall_up_w := Basis(Vector3.UP, _yaw) * (_rd_basis * Vector3.UP)
	return {
		"kind": walker_kind,
		"name": display_name,
		"alive": alive,
		"hp": hp,
		"ground_pos": _ground_pos,
		"world_pos": global_position,
		"yaw": _yaw,
		"walk_phase": _walk_phase,
		"move_speed": _move_speed,
		"world_stride": get_world_stride_length(),
		"cycle_period": get_cycle_period(),
		"atap_mode": _atap_mode,
		"atap_brace_u": _atap_brace_u,
		"collapse_t": _collapse_t,
		"collapse_style": _collapse_style,
		"bone_count": _skel.get_bone_count() if _skel != null else 0,
		"fl_upper_rot": fl_rot,
		"atst_leg_l_rx": leg_l_rx,
		"atst_leg_r_rx": leg_r_rx,
		"muzzle_l": get_muzzle_world(-1.0),
		"head_yaw": _head_yaw,
		"head_pitch": _head_pitch,
		"side_gun_pitch": _side_gun_pitch,
		"has_side_gun_bones": (_b_side_gun_l >= 0 and _b_side_gun_r >= 0),
		"use_side_cannons": _use_side_cannons,
		"ragdoll_active": _ragdoll_active,
		"fall_push_dir": _fall_push_dir,
		"ragdoll_tilt_deg": tilt_deg,
		"ragdoll_up_world": fall_up_w,
		"slope_pitch": _slope_pitch,
		"slope_roll": _slope_roll,
		"hull_charred": _hull_charred,
		"has_wreck_smoke": _wreck_fx_root != null,
	}
