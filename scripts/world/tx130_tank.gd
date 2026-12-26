class_name Tx130SaberTank
extends Node3D

# TX-130 Saber-Class Republic Fighter Tank - Agile Repulsorlift Combat Patrol Director.
# Drop-in self-contained Node3D ground combat vehicle for Clone Wars theaters (Geonosis, Umbara, etc.).
# Implements exact Omega Squadrons combat target interface (faction/team, alive, hp, max_hp,
# display_name/unit_name, hit_radius, walker_kind, apply_hit, apply_hit_at, signal destroyed).
# Features:
#   - Agile repulsorlift hover glide (~18-24 m/s) at ~2.2m AGL over ground_fn terrain
#   - Organic 4-point terrain slope conformance, banking roll into turns, subtle hover bob
#   - Cyan underside repulsor ground-wash glow + trailing hover-skirt dust/mist plumes
#   - Articulated CannonPod_L / CannonPod_R twin heavy laser cannons with elevation, recoil & muzzle flash
#   - Independent 360-deg DorsalTurret + DorsalGunPitch AA / flank rapid-beam bursts
#   - Progressive battle damage sparks/smoke + repulsor-loss crash skid into charred smoking wreck
# Strictly 7-bit ASCII. Zero bare autoload globals.

signal destroyed(unit: Node3D, by_player: bool)

const TX130_GLB := "res://assets/env/tx130_saber_tank_aaa.glb"
const DEFAULT_HERO_SCALE: float = 1.70
const HOVER_HEIGHT_AGL: float = 2.20
const CENTER_HEIGHT_OFFSET: float = 2.60

const REPULSOR_WASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 wash_col : source_color = vec3(0.16, 0.86, 1.0);
uniform float intensity = 0.62;
uniform float pulse_t = 0.0;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	p.x *= 1.18;
	float r = length(p);
	float core = exp(-r * r * 4.4);
	float ring = exp(-pow((r - 0.56) / 0.13, 2.0)) * 0.36;
	float edge = 1.0 - smoothstep(0.52, 0.96, r);
	float shimmer = 0.90 + 0.10 * sin(pulse_t * 14.0 + r * 9.0);
	float e = (core * 0.85 + ring) * edge * shimmer * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(wash_col, vec3(0.76, 0.97, 1.0), clamp(core * 0.55, 0.0, 0.80));
	ALBEDO = col * e * 1.85;
	ALPHA = clamp(e, 0.0, 0.82);
}
"""

const HOVER_DUST_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 dust_col : source_color = vec3(0.84, 0.56, 0.36);
uniform float opacity = 0.48;

void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(normalize(INV_VIEW_MATRIX[0].xyz) * length(MODEL_MATRIX[0].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[1].xyz) * length(MODEL_MATRIX[1].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[2].xyz) * length(MODEL_MATRIX[2].xyz), 0.0),
		MODEL_MATRIX[3]
	);
}

void fragment() {
	vec2 d = UV * 2.0 - vec2(1.0);
	float r = length(d);
	float ang = atan(d.y, d.x);
	float wisp = 0.84 + 0.16 * sin(ang * 5.0 + 1.1) * cos(ang * 3.0 - 0.8);
	float mask = smoothstep(1.0, 0.15, r / max(0.22, wisp));
	float shade = mix(0.74, 1.06, clamp(0.55 - d.y * 0.45, 0.0, 1.0));
	ALBEDO = dust_col * shade;
	ALPHA = clamp(mask * mask * opacity, 0.0, 0.78);
}
"""

const MUZZLE_FLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flash_col : source_color = vec3(0.22, 0.88, 1.0);
uniform float fade = 1.0;

void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(normalize(INV_VIEW_MATRIX[0].xyz) * length(MODEL_MATRIX[0].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[1].xyz) * length(MODEL_MATRIX[1].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[2].xyz) * length(MODEL_MATRIX[2].xyz), 0.0),
		MODEL_MATRIX[3]
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float core = exp(-r * r * 18.0);
	float halo = exp(-r * r * 5.2) * 0.42;
	float cross_s = exp(-abs(p.y) * 26.0) * exp(-abs(p.x) * 3.2) + exp(-abs(p.x) * 26.0) * exp(-abs(p.y) * 3.2);
	float edge = 1.0 - smoothstep(0.45, 0.92, r);
	float e = (core * 1.25 + halo + cross_s * 0.45) * edge * fade;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(flash_col, vec3(0.95, 0.99, 1.0), clamp(core * 0.85, 0.0, 0.88));
	ALBEDO = col * e * 2.85;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const WRECK_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 smoke_col : source_color = vec3(0.08, 0.08, 0.09);
uniform vec3 ember_col : source_color = vec3(1.0, 0.44, 0.09);
uniform float ember_amt = 0.45;
uniform float opacity = 0.72;

void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(
		vec4(normalize(INV_VIEW_MATRIX[0].xyz) * length(MODEL_MATRIX[0].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[1].xyz) * length(MODEL_MATRIX[1].xyz), 0.0),
		vec4(normalize(INV_VIEW_MATRIX[2].xyz) * length(MODEL_MATRIX[2].xyz), 0.0),
		MODEL_MATRIX[3]
	);
}

void fragment() {
	vec2 d = UV * 2.0 - vec2(1.0);
	float r = length(d);
	float ang = atan(d.y, d.x);
	float turb = 0.80 + 0.20 * sin(ang * 4.0 + TIME * 1.6) * cos(ang * 3.0 - TIME * 1.1);
	float mask = smoothstep(1.0, 0.16, r / max(0.25, turb));
	float core_hot = exp(-r * r * 4.2) * ember_amt;
	vec3 col = mix(smoke_col, ember_col * 2.8, clamp(core_hot, 0.0, 1.0));
	ALBEDO = col;
	ALPHA = clamp(mask * mask * opacity, 0.0, 0.88);
}
"""

# Public combat target interface (compatible with SpaceVFX, GroundWalker, starfighter_battle.gd)
var display_name: String = "TX-130 SABER TANK"
var unit_name: String = "TX-130 SABER TANK"
var walker_kind: String = "tx130"
var faction: String = "alliance"
var team: String = "alliance"
var hp: float = 280.0
var max_hp: float = 280.0
var hit_radius: float = 13.5
var alive: bool = true
var shields_up: bool = false
var shielded: bool = false
var neutral_observer: bool = false
var velocity_world: Vector3 = Vector3.ZERO
var loop_patrol: bool = true

# Runtime references & config
var _vfx: Node = null
var _ground_fn: Callable = Callable()
var _target_pool: Array[Node3D] = []
var _player_ref: Node3D = null
var _tank_idx: int = 0
var _is_mobile: bool = false
var _hero_scale: float = DEFAULT_HERO_SCALE
var _dust_col: Color = Color(0.84, 0.56, 0.36)
var _primary_ground_target: Vector3 = Vector3.ZERO
var _has_ground_target: bool = false
var _rng := RandomNumberGenerator.new()

# Scene hierarchy & articulated weapon pivots
var _hover_pivot: Node3D = null
var _hull_pivot: Node3D = null
var _model_root: Node3D = null
var _cannon_pod_l: Node3D = null
var _cannon_pod_r: Node3D = null
var _dorsal_turret: Node3D = null
var _dorsal_gun_pitch: Node3D = null
var _muzzle_l: Node3D = null
var _muzzle_r: Node3D = null
var _muzzle_dorsal: Node3D = null
var _pod_l_rest_pos: Vector3 = Vector3.ZERO
var _pod_r_rest_pos: Vector3 = Vector3.ZERO
var _dorsal_gun_rest_pos: Vector3 = Vector3.ZERO

# Hover glow, muzzle flashes, dust plumes, colliders & wreck FX
var _wash_mesh: MeshInstance3D = null
var _wash_mat: ShaderMaterial = null
var _under_light: OmniLight3D = null
var _flash_l: MeshInstance3D = null
var _flash_r: MeshInstance3D = null
var _flash_dorsal: MeshInstance3D = null
var _flash_l_mat: ShaderMaterial = null
var _flash_r_mat: ShaderMaterial = null
var _flash_d_mat: ShaderMaterial = null
var _flash_l_t: float = 0.0
var _flash_r_t: float = 0.0
var _flash_d_t: float = 0.0
var _dust_plumes: Array[Dictionary] = []
var _dust_cd: float = 0.0
var _col_body: AnimatableBody3D = null
var _col_live_shape: CollisionShape3D = null
var _col_wreck_shape: CollisionShape3D = null

# Patrol & hover flight state
var _waypoints: Array[Vector3] = []
var _wp_idx: int = 1
var _wp_dir: int = 1
var _ground_pos: Vector3 = Vector3.ZERO
var _hover_agl: float = HOVER_HEIGHT_AGL
var _yaw: float = 0.0
var _cruise_speed: float = 21.0
var _cur_speed: float = 16.0
var _turn_rate: float = 1.40
var _slope_pitch: float = 0.0
var _slope_roll: float = 0.0
var _bank_roll: float = 0.0
var _accel_pitch: float = 0.0
var _elapsed: float = 0.0

# Combat weapon articulation & firing state
var _cannon_pitch: float = 0.0
var _dorsal_yaw: float = 0.0
var _dorsal_pitch: float = -0.08
var _recoil_l: float = 0.0
var _recoil_r: float = 0.0
var _recoil_dorsal: float = 0.0
var _hull_recoil_t: float = 0.0
var _main_fire_cd: float = 0.9
var _salvo_second_t: float = -1.0
var _salvo_second_side: int = 1
var _salvo_aim_pos: Vector3 = Vector3.ZERO
var _dorsal_fire_cd: float = 1.2
var _dorsal_burst_rem: int = 0
var _dorsal_burst_cd: float = 0.0
var _dorsal_burst_aim: Vector3 = Vector3.ZERO
var _dorsal_barrel_side: float = 1.0
var _shots_fired: int = 0
var _dorsal_shots_fired: int = 0

# Damage, stagger & repulsor-crash wreck state
var _stagger_t: float = 0.0
var _stagger_pitch: float = 0.0
var _stagger_roll: float = 0.0
var _dmg_smoke_cd: float = 0.0
var _hull_charred: bool = false
var _crash_active: bool = false
var _crash_settled: bool = false
var _crash_t: float = 0.0
var _crash_vel: Vector3 = Vector3.ZERO
var _crash_pitch: float = 0.0
var _crash_roll: float = 0.0
var _crash_target_pitch: float = 0.24
var _crash_target_roll: float = 0.34
var _crash_slammed: bool = false
var _wreck_fx_root: Node3D = null
var _wreck_smoke_nodes: Array[MeshInstance3D] = []
var _wreck_smoke_mats: Array[ShaderMaterial] = []
var _wreck_fx_t: float = 0.0
var _wreck_wind_dir: Vector3 = Vector3(0.28, 1.0, -0.30)
var _debris_chunks: Array[Dictionary] = []

static var _shared_quad_mesh: QuadMesh = null
static var _shared_wash_mesh: PlaneMesh = null
static var _shared_wash_shader: Shader = null
static var _shared_dust_shader: Shader = null
static var _shared_flash_shader: Shader = null
static var _shared_smoke_shader: Shader = null
static var _shared_debris_mesh: BoxMesh = null
static var _shared_debris_mat: StandardMaterial3D = null


func _is_mobile_gfx() -> bool:
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("is_mobile_gfx"):
		return bool(cfx.call("is_mobile_gfx"))
	return OS.get_name() == "Android" or OS.get_name() == "iOS"


func _play_laser_sfx(world_pos: Vector3, preset: String, vol_db: float) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_laser_3d"):
		fa.call("play_laser_3d", world_pos, preset, vol_db)


func _play_3d_sfx(world_pos: Vector3, kind: String, vol_db: float, max_dist: float) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_sfx_3d"):
		fa.call("play_sfx_3d", world_pos, kind, vol_db, max_dist)


func _sample_ground(wx: float, wz: float) -> float:
	if _ground_fn.is_valid():
		return float(_ground_fn.call(wx, wz))
	return 0.0


func set_ground_bombard_target(world_pos: Vector3) -> void:
	_primary_ground_target = world_pos
	_has_ground_target = true


func setup(
	name_lbl: String,
	fac: String,
	waypoints: Array[Vector3],
	init_yaw: float,
	tank_idx: int,
	vfx: Node,
	ground_fn: Callable,
	target_pool: Array[Node3D],
	player_ref: Node3D = null,
	neutral_obs: bool = false,
	dust_col: Color = Color(0.84, 0.56, 0.36),
	hero_scale: float = DEFAULT_HERO_SCALE
) -> void:
	display_name = name_lbl
	unit_name = name_lbl
	name = "Tx130SaberTank_%d" % tank_idx
	faction = fac
	team = fac
	_tank_idx = tank_idx
	_vfx = vfx
	_ground_fn = ground_fn
	_target_pool = target_pool
	_player_ref = player_ref
	neutral_observer = neutral_obs
	_dust_col = dust_col
	_hero_scale = maxf(0.5, hero_scale)
	_is_mobile = _is_mobile_gfx()
	_rng.seed = 130000 + tank_idx * 131 + 17

	max_hp = 280.0
	hp = max_hp
	hit_radius = 7.9 * _hero_scale
	alive = true
	_cruise_speed = 19.5 + float(tank_idx % 3) * 1.85
	_cur_speed = _cruise_speed * 0.85
	_turn_rate = 1.38
	_main_fire_cd = 0.65 + float(tank_idx % 4) * 0.28
	_dorsal_fire_cd = 1.05 + float(tank_idx % 3) * 0.35

	_waypoints.clear()
	for wp in waypoints:
		_waypoints.append(wp)
	if _waypoints.is_empty():
		_waypoints.append(Vector3.ZERO)
	loop_patrol = _waypoints.size() >= 3
	_wp_idx = 1 if _waypoints.size() > 1 else 0
	_wp_dir = 1

	var start_wp: Vector3 = _waypoints[0]
	var gy := _sample_ground(start_wp.x, start_wp.z)
	_ground_pos = Vector3(start_wp.x, gy, start_wp.z)
	_hover_agl = HOVER_HEIGHT_AGL
	_yaw = init_yaw
	if _waypoints.size() >= 2 and absf(init_yaw) < 0.0001:
		var d0 := Vector2(_waypoints[1].x - start_wp.x, _waypoints[1].z - start_wp.z)
		if d0.length_squared() > 1.0:
			_yaw = atan2(d0.x, d0.y)

	position = Vector3(_ground_pos.x, _ground_pos.y + _hover_agl + CENTER_HEIGHT_OFFSET, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	_hover_pivot = Node3D.new()
	_hover_pivot.name = "HoverPivot"
	_hover_pivot.position = Vector3(0.0, -CENTER_HEIGHT_OFFSET, 0.0)
	add_child(_hover_pivot)

	_hull_pivot = Node3D.new()
	_hull_pivot.name = "HullPivot"
	_hover_pivot.add_child(_hull_pivot)

	_build_model()
	_build_repulsor_fx()
	_build_muzzle_flashes()
	_build_colliders()
	_align_initial_slope()


func _build_model() -> void:
	if not ResourceLoader.exists(TX130_GLB):
		push_error("Tx130SaberTank: missing asset %s" % TX130_GLB)
		return
	var packed := ResourceLoader.load(TX130_GLB) as PackedScene
	if packed == null:
		push_error("Tx130SaberTank: failed to load %s" % TX130_GLB)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "Tx130Model"
	_model_root.scale = Vector3.ONE * _hero_scale
	_hull_pivot.add_child(_model_root)

	# Locate articulated weapon pivots & muzzle sockets exported by tools/upgrade_tx130_aaa.py
	_cannon_pod_l = _model_root.find_child("CannonPod_L", true, false) as Node3D
	_cannon_pod_r = _model_root.find_child("CannonPod_R", true, false) as Node3D
	_dorsal_turret = _model_root.find_child("DorsalTurret", true, false) as Node3D
	_dorsal_gun_pitch = _model_root.find_child("DorsalGunPitch", true, false) as Node3D
	_muzzle_l = _model_root.find_child("Muzzle_L", true, false) as Node3D
	_muzzle_r = _model_root.find_child("Muzzle_R", true, false) as Node3D
	_muzzle_dorsal = _model_root.find_child("Muzzle_Dorsal", true, false) as Node3D

	if _cannon_pod_l != null:
		_pod_l_rest_pos = _cannon_pod_l.position
	if _cannon_pod_r != null:
		_pod_r_rest_pos = _cannon_pod_r.position
	if _dorsal_gun_pitch != null:
		_dorsal_gun_rest_pos = _dorsal_gun_pitch.position

	# Configure shadows & keep crisp PBR materials clean on PC / Mobile
	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi != null:
			mi.cast_shadow = (
				GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				if _is_mobile
				else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			)


func _ensure_shared_fx() -> void:
	if _shared_quad_mesh == null:
		_shared_quad_mesh = QuadMesh.new()
		_shared_quad_mesh.size = Vector2(2.0, 2.0)
	if _shared_wash_mesh == null:
		_shared_wash_mesh = PlaneMesh.new()
		_shared_wash_mesh.size = Vector2(12.8, 16.2)
	if _shared_wash_shader == null:
		_shared_wash_shader = Shader.new()
		_shared_wash_shader.code = REPULSOR_WASH_SHADER
	if _shared_dust_shader == null:
		_shared_dust_shader = Shader.new()
		_shared_dust_shader.code = HOVER_DUST_SHADER
	if _shared_flash_shader == null:
		_shared_flash_shader = Shader.new()
		_shared_flash_shader.code = MUZZLE_FLASH_SHADER
	if _shared_smoke_shader == null:
		_shared_smoke_shader = Shader.new()
		_shared_smoke_shader.code = WRECK_SMOKE_SHADER


func _build_repulsor_fx() -> void:
	_ensure_shared_fx()
	_wash_mesh = MeshInstance3D.new()
	_wash_mesh.name = "RepulsorGroundWash"
	_wash_mesh.mesh = _shared_wash_mesh
	_wash_mat = ShaderMaterial.new()
	_wash_mat.shader = _shared_wash_shader
	_wash_mat.set_shader_parameter("wash_col", Color(0.16, 0.86, 1.0))
	_wash_mat.set_shader_parameter("intensity", 0.56)
	_wash_mesh.material_override = _wash_mat
	_wash_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_wash_mesh.scale = Vector3.ONE * (_hero_scale / DEFAULT_HERO_SCALE)
	_wash_mesh.position = Vector3(0.0, -_hover_agl + 0.38, 0.0)
	_hover_pivot.add_child(_wash_mesh)

	if not _is_mobile:
		_under_light = OmniLight3D.new()
		_under_light.name = "RepulsorUnderGlow"
		_under_light.light_color = Color(0.18, 0.86, 1.0)
		_under_light.light_energy = 7.5
		_under_light.omni_range = 14.0 * _hero_scale
		_under_light.omni_attenuation = 1.65
		_under_light.shadow_enabled = false
		_under_light.position = Vector3(0.0, 0.45, 0.0)
		_hull_pivot.add_child(_under_light)


func _build_muzzle_flashes() -> void:
	_ensure_shared_fx()
	var specs := [
		["MuzzleFlash_L", Color(0.20, 0.88, 1.0), 1.05],
		["MuzzleFlash_R", Color(0.20, 0.88, 1.0), 1.05],
		["MuzzleFlash_Dorsal", Color(0.24, 1.0, 0.62), 0.56],
	]
	for si in range(specs.size()):
		var sp: Array = specs[si]
		var fm := MeshInstance3D.new()
		fm.name = str(sp[0])
		fm.mesh = _shared_quad_mesh
		var sm := ShaderMaterial.new()
		sm.shader = _shared_flash_shader
		sm.set_shader_parameter("flash_col", sp[1])
		sm.set_shader_parameter("fade", 0.0)
		fm.material_override = sm
		fm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		fm.top_level = true
		fm.visible = false
		fm.scale = Vector3.ONE * float(sp[2])
		add_child(fm)
		if si == 0:
			_flash_l = fm
			_flash_l_mat = sm
		elif si == 1:
			_flash_r = fm
			_flash_r_mat = sm
		else:
			_flash_dorsal = fm
			_flash_d_mat = sm


func _build_colliders() -> void:
	_col_body = AnimatableBody3D.new()
	_col_body.name = "Tx130Collider"
	_col_body.sync_to_physics = false
	_col_body.collision_layer = 2
	_col_body.collision_mask = 0
	_hull_pivot.add_child(_col_body)

	var bs := BoxShape3D.new()
	bs.size = Vector3(5.8 * _hero_scale, 3.0 * _hero_scale, 8.2 * _hero_scale)
	_col_live_shape = CollisionShape3D.new()
	_col_live_shape.shape = bs
	_col_live_shape.position = Vector3(0.0, 1.5 * _hero_scale, 0.0)
	_col_body.add_child(_col_live_shape)

	var ws := BoxShape3D.new()
	ws.size = Vector3(5.6 * _hero_scale, 2.2 * _hero_scale, 7.8 * _hero_scale)
	_col_wreck_shape = CollisionShape3D.new()
	_col_wreck_shape.shape = ws
	_col_wreck_shape.position = Vector3(0.0, 1.1 * _hero_scale, 0.0)
	_col_wreck_shape.disabled = true
	_col_body.add_child(_col_wreck_shape)


func _align_initial_slope() -> void:
	if not _ground_fn.is_valid():
		return
	var sp_d := 6.0
	var fx := sin(_yaw) * sp_d
	var fz := cos(_yaw) * sp_d
	var rx := cos(_yaw) * sp_d
	var rz := -sin(_yaw) * sp_d
	var yf := _sample_ground(_ground_pos.x + fx, _ground_pos.z + fz)
	var yb := _sample_ground(_ground_pos.x - fx, _ground_pos.z - fz)
	var yr := _sample_ground(_ground_pos.x + rx, _ground_pos.z + rz)
	var yl := _sample_ground(_ground_pos.x - rx, _ground_pos.z - rz)
	_slope_pitch = clampf(-atan2(yf - yb, sp_d * 2.0) * 0.85, -0.34, 0.34)
	_slope_roll = clampf(atan2(yr - yl, sp_d * 2.0) * 0.85, -0.28, 0.28)
	if _hull_pivot != null:
		_hull_pivot.rotation = Vector3(_slope_pitch, 0.0, _slope_roll)


func get_muzzle_world(slot: String) -> Vector3:
	if slot == "left":
		if _muzzle_l != null and is_inside_tree():
			return _muzzle_l.global_position
		if _cannon_pod_l != null and is_inside_tree():
			return _cannon_pod_l.to_global(Vector3(0.0008, 0.0739, 4.3437))
		return _hull_pivot.to_global(Vector3(1.782 * _hero_scale, 1.480 * _hero_scale, 2.065 * _hero_scale))
	if slot == "right":
		if _muzzle_r != null and is_inside_tree():
			return _muzzle_r.global_position
		if _cannon_pod_r != null and is_inside_tree():
			return _cannon_pod_r.to_global(Vector3(-0.0008, 0.0739, 4.3437))
		return _hull_pivot.to_global(Vector3(-1.782 * _hero_scale, 1.480 * _hero_scale, 2.065 * _hero_scale))
	if slot == "dorsal_l":
		if _dorsal_gun_pitch != null and is_inside_tree():
			return _dorsal_gun_pitch.to_global(Vector3(0.0583, -0.0017, 1.020))
	if slot == "dorsal_r":
		if _dorsal_gun_pitch != null and is_inside_tree():
			return _dorsal_gun_pitch.to_global(Vector3(-0.0583, -0.0017, 1.020))
	if _dorsal_gun_pitch != null and is_inside_tree():
		# Exact alternating twin dorsal barrel tip tracking DorsalTurret yaw, DorsalGunPitch elevation & recoil
		return _dorsal_gun_pitch.to_global(Vector3(_dorsal_barrel_side * 0.0583, -0.0017, 1.020))
	if _muzzle_dorsal != null and is_inside_tree():
		return _muzzle_dorsal.global_position
	return _hull_pivot.to_global(Vector3(0.0, 2.374 * _hero_scale, -0.577 * _hero_scale))


func _spawn_hover_dust_plume(side_sign: float, spd_ratio: float) -> void:
	if not is_inside_tree() or _hull_pivot == null:
		return
	var max_plumes := 8 if _is_mobile else 16
	if _dust_plumes.size() >= max_plumes:
		return
	_ensure_shared_fx()
	var back_local := Vector3(side_sign * 2.1 * _hero_scale, -_hover_agl + 0.55, -3.5 * _hero_scale)
	var spawn_w := _hover_pivot.to_global(back_local)
	spawn_w.y = _sample_ground(spawn_w.x, spawn_w.z) + _rng.randf_range(0.45, 1.05)

	var mi := MeshInstance3D.new()
	mi.mesh = _shared_quad_mesh
	var sm := ShaderMaterial.new()
	sm.shader = _shared_dust_shader
	sm.set_shader_parameter("dust_col", _dust_col)
	sm.set_shader_parameter("opacity", 0.36)
	mi.material_override = sm
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.top_level = true
	add_child(mi)
	mi.global_position = spawn_w
	var r0 := _rng.randf_range(1.6, 2.5) * (_hero_scale / DEFAULT_HERO_SCALE)
	var r1 := r0 * _rng.randf_range(2.2, 3.1)
	mi.scale = Vector3.ONE * r0

	var fwd_w := Vector3(sin(_yaw), 0.0, cos(_yaw))
	var side_w := Vector3(cos(_yaw), 0.0, -sin(_yaw))
	var vel := (
		-fwd_w * (4.5 + spd_ratio * 5.0)
		+ side_w * (side_sign * _rng.randf_range(2.2, 4.8))
		+ Vector3(0.0, _rng.randf_range(1.4, 2.8), 0.0)
	)
	_dust_plumes.append({
		"node": mi,
		"mat": sm,
		"vel": vel,
		"r0": r0,
		"r1": r1,
		"age": 0.0,
		"life": _rng.randf_range(0.72, 1.15),
	})


func _update_hover_dust(dt: float) -> void:
	for pi in range(_dust_plumes.size() - 1, -1, -1):
		var pd: Dictionary = _dust_plumes[pi]
		var pn := pd["node"] as MeshInstance3D
		if pn == null or not is_instance_valid(pn):
			_dust_plumes.remove_at(pi)
			continue
		var age := float(pd["age"]) + dt
		var life := float(pd["life"])
		if age >= life:
			pn.queue_free()
			_dust_plumes.remove_at(pi)
			continue
		pd["age"] = age
		var f := age / life
		var vel: Vector3 = pd["vel"] as Vector3
		pn.global_position += vel * dt
		vel.x *= exp(-dt * 2.1)
		vel.z *= exp(-dt * 2.1)
		vel.y *= exp(-dt * 1.2)
		pd["vel"] = vel
		var r := lerpf(float(pd["r0"]), float(pd["r1"]), pow(f, 0.68))
		pn.scale = Vector3(r, r, r)
		var sm := pd["mat"] as ShaderMaterial
		if sm != null:
			var op := sin(clampf(f, 0.0, 1.0) * PI) * (1.0 - f * 0.35) * 0.44
			sm.set_shader_parameter("opacity", op)


func _find_main_cannon_target() -> Dictionary:
	# Primary twin heavy laser cannons prioritize CIS enemy ground units within forward +-48 deg arc!
	var best_pos := Vector3.ZERO
	var best_score := 1.0e18
	var found := false
	var max_r := 720.0
	var max_r2 := max_r * max_r
	var max_arc := deg_to_rad(48.0)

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
		var rel_alt := c.global_position.y - _ground_pos.y
		if rel_alt > 38.0:
			continue
		var d2 := c.global_position.distance_squared_to(global_position)
		if d2 > max_r2 or d2 < 225.0:
			continue
		var dx := c.global_position.x - _ground_pos.x
		var dz := c.global_position.z - _ground_pos.z
		var rel_yaw := wrapf(atan2(dx, dz) - _yaw, -PI, PI)
		if absf(rel_yaw) > max_arc:
			continue
		var vel := Vector3.ZERO
		if c.get("velocity_world") is Vector3:
			vel = c.get("velocity_world") as Vector3
		elif c.get("_vel") is Vector3:
			vel = c.get("_vel") as Vector3
		var is_ground := (c.get("walker_kind") != null) or (rel_alt <= 32.0)
		var weight := 0.45 if is_ground else 1.25
		var score := d2 * weight
		if score < best_score:
			best_score = score
			best_pos = c.global_position + vel * 0.18
			found = true

	if (not found) and _has_ground_target:
		var gdx := _primary_ground_target.x - _ground_pos.x
		var gdz := _primary_ground_target.z - _ground_pos.z
		var gd := sqrt(gdx * gdx + gdz * gdz)
		var g_ry := wrapf(atan2(gdx, gdz) - _yaw, -PI, PI)
		if gd < 1650.0 and absf(g_ry) <= deg_to_rad(52.0):
			best_pos = _primary_ground_target + Vector3(
				_rng.randf_range(-16.0, 16.0),
				_rng.randf_range(-3.0, 5.0),
				_rng.randf_range(-16.0, 16.0)
			)
			found = true

	return {"found": found, "pos": best_pos}


func _find_dorsal_turret_target() -> Dictionary:
	# 360-degree DorsalTurret tracks overhead enemy starfighters for AA OR flanking ground droids!
	var best_pos := Vector3.ZERO
	var best_score := 1.0e18
	var found := false
	var max_r := 760.0
	var max_r2 := max_r * max_r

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
		var rel_alt := c.global_position.y - _ground_pos.y
		if rel_alt > 380.0:
			continue
		var d2 := c.global_position.distance_squared_to(global_position)
		if d2 > max_r2 or d2 < 256.0:
			continue
		var vel := Vector3.ZERO
		if c.get("velocity_world") is Vector3:
			vel = c.get("velocity_world") as Vector3
		elif c.get("_vel") is Vector3:
			vel = c.get("_vel") as Vector3
		# Favor low-flying enemy starfighters & nearby flanking ground units
		var is_air := (c.get("walker_kind") == null) and (rel_alt > 24.0)
		var weight := 0.58 if is_air else 0.90
		var score := d2 * weight
		if score < best_score:
			best_score = score
			var bolt_ref: float = 780.0 if is_air else 720.0
			var sc_node := get_node_or_null("/root/ShipCatalog")
			var lead_t: float = float(sc_node.call("solve_intercept_time", c.global_position - global_position, vel, bolt_ref, 0.85)) if (sc_node != null and sc_node.has_method("solve_intercept_time")) else clampf(sqrt(d2) / bolt_ref, 0.08, 0.85)
			best_pos = c.global_position + vel * lead_t
			found = true

	return {"found": found, "pos": best_pos}


func _fire_main_cannon_barrel(is_left: bool, aim_pos: Vector3) -> void:
	if _vfx == null:
		return
	var slot := "left" if is_left else "right"
	var muz := get_muzzle_world(slot)
	var spread := Vector3(_rng.randf_range(-5.5, 5.5), _rng.randf_range(-2.2, 2.2), _rng.randf_range(-5.5, 5.5))
	var dir := (aim_pos + spread - muz).normalized()
	# Iconic Republic TX-130 blue-green / cyan heavy laser bolts!
	var bolt_col := Color(0.20, 0.88, 1.0)
	_vfx.call("fire_bolt", muz, dir, 720.0, bolt_col, 1.38, 1.02, faction, 14.0, false)
	_shots_fired += 1

	if is_left:
		_recoil_l = 1.0
		_flash_l_t = 0.13
	else:
		_recoil_r = 1.0
		_flash_r_t = 0.13
	_hull_recoil_t = 0.22

	if _player_ref == null or not is_instance_valid(_player_ref) or _player_ref.global_position.distance_squared_to(muz) < 480.0 * 480.0:
		_play_laser_sfx(muz, "xwing", -5.2)


func _fire_dorsal_shot(aim_pos: Vector3) -> void:
	if _vfx == null:
		return
	_dorsal_barrel_side = -_dorsal_barrel_side
	var muz := get_muzzle_world("dorsal")
	var spread := Vector3(_rng.randf_range(-4.5, 4.5), _rng.randf_range(-3.0, 3.0), _rng.randf_range(-4.5, 4.5))
	var dir := (aim_pos + spread - muz).normalized()
	# Rapid emerald-cyan Republic dorsal AA / beam burst
	var bolt_col := Color(0.24, 1.0, 0.62)
	_vfx.call("fire_bolt", muz, dir, 780.0, bolt_col, 1.05, 0.78, faction, 7.0, false)
	_dorsal_shots_fired += 1
	_recoil_dorsal = 1.0
	_flash_d_t = 0.10

	if _player_ref == null or not is_instance_valid(_player_ref) or _player_ref.global_position.distance_squared_to(muz) < 380.0 * 380.0:
		_play_laser_sfx(muz, "xwing", -8.5)


func apply_hit(dmg: float, by_player: bool) -> void:
	if not alive:
		return
	var push_dir := Vector3(-sin(_yaw), 0.0, -cos(_yaw))
	if _player_ref != null and is_instance_valid(_player_ref):
		var away := global_position - _player_ref.global_position
		away.y = 0.0
		if away.length_squared() > 0.01:
			push_dir = away.normalized()
	apply_hit_at(dmg, by_player, global_position, -push_dir)


func apply_hit_at(dmg: float, by_player: bool, hit_pos: Vector3, hit_normal: Vector3 = Vector3.ZERO) -> void:
	if not alive:
		return
	var push_w := -hit_normal
	if push_w.length_squared() < 0.0001:
		var diff := global_position - hit_pos
		push_w = diff.normalized() if diff.length_squared() > 0.01 else Vector3(sin(_yaw), 0.0, cos(_yaw))
	else:
		push_w = push_w.normalized()

	hp -= dmg
	var inv_hit := Basis(Vector3.UP, -_yaw) * push_w
	_stagger_t = 0.34
	var stag_amp := clampf(dmg / maxf(25.0, max_hp * 0.14), 0.30, 1.0) * 0.11
	_stagger_pitch = inv_hit.z * stag_amp
	_stagger_roll = -inv_hit.x * stag_amp

	if hp <= 0.0:
		hp = 0.0
		alive = false
		_flash_l_t = 0.0
		_flash_r_t = 0.0
		_flash_d_t = 0.0
		if _flash_l != null:
			_flash_l.visible = false
		if _flash_r != null:
			_flash_r.visible = false
		if _flash_dorsal != null:
			_flash_dorsal.visible = false
		if _wash_mesh != null:
			_wash_mesh.visible = false
		if _under_light != null:
			_under_light.visible = false
		if _col_live_shape != null and is_instance_valid(_col_live_shape):
			_col_live_shape.set_deferred("disabled", true)
		if _col_wreck_shape != null and is_instance_valid(_col_wreck_shape):
			_col_wreck_shape.set_deferred("disabled", false)

		_char_tank_hull()
		_begin_crash_wreck(push_w)
		_spawn_wreck_smoke()
		_spawn_debris_chunks(5 if _is_mobile else 9)

		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", global_position, 3.6, Color(1.0, 0.54, 0.14), true)
			_vfx.call("spawn_explosion", global_position + Vector3(0.0, 1.2, 0.0), 2.2, Color(0.24, 0.86, 1.0), false)
		_play_3d_sfx(global_position, "exp_fighter", -2.0, 620.0)
		destroyed.emit(self, by_player)


func _char_tank_hull() -> void:
	if _hull_charred or _model_root == null:
		return
	_hull_charred = true
	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi == null or mi.mesh == null:
			continue
		for s in range(mi.mesh.get_surface_count()):
			var mat := mi.get_active_material(s)
			if mat is StandardMaterial3D:
				var dup := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
				dup.albedo_color = dup.albedo_color.darkened(0.58)
				dup.roughness = maxf(dup.roughness, 0.90)
				dup.emission_enabled = false
				mi.set_surface_override_material(s, dup)


func _begin_crash_wreck(push_w: Vector3) -> void:
	_crash_active = true
	_crash_settled = false
	_crash_t = 0.0
	_crash_slammed = false
	var fwd_w := Vector3(sin(_yaw), 0.0, cos(_yaw))
	_crash_vel = velocity_world * 0.72 + Vector3(push_w.x, 0.0, push_w.z).normalized() * 8.5
	_crash_vel.y = 1.6
	if _crash_vel.length_squared() < 4.0:
		_crash_vel = fwd_w * 12.0 + Vector3(0.0, 1.6, 0.0)
	_crash_pitch = _slope_pitch + _accel_pitch
	_crash_roll = _slope_roll + _bank_roll
	var roll_sign := 1.0 if (_tank_idx % 2 == 0) else -1.0
	_crash_target_pitch = _slope_pitch + 0.16
	_crash_target_roll = _slope_roll + roll_sign * _rng.randf_range(0.26, 0.42)


func _spawn_debris_chunks(count: int) -> void:
	if _hover_pivot == null:
		return
	if _shared_debris_mesh == null:
		_shared_debris_mesh = BoxMesh.new()
		_shared_debris_mesh.size = Vector3(1.1, 0.25, 1.4)
	if _shared_debris_mat == null:
		_shared_debris_mat = StandardMaterial3D.new()
		_shared_debris_mat.albedo_color = Color(0.14, 0.12, 0.12)
		_shared_debris_mat.metallic = 0.65
		_shared_debris_mat.roughness = 0.82
		_shared_debris_mat.emission_enabled = true
		_shared_debris_mat.emission = Color(0.95, 0.36, 0.08)
		_shared_debris_mat.emission_energy_multiplier = 0.18

	for _di in range(count):
		var mi := MeshInstance3D.new()
		mi.mesh = _shared_debris_mesh
		mi.material_override = _shared_debris_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.scale = Vector3(
			_rng.randf_range(0.65, 1.45),
			_rng.randf_range(0.55, 1.15),
			_rng.randf_range(0.75, 1.55)
		)
		mi.position = Vector3(_rng.randf_range(-2.6, 2.6), _rng.randf_range(1.2, 3.2), _rng.randf_range(-3.0, 3.0))
		mi.rotation = Vector3(_rng.randf() * TAU, _rng.randf() * TAU, _rng.randf() * TAU)
		_hover_pivot.add_child(mi)
		var ang := _rng.randf() * TAU
		var h_spd := _rng.randf_range(12.0, 28.0)
		_debris_chunks.append({
			"node": mi,
			"vel": Vector3(cos(ang) * h_spd, _rng.randf_range(10.0, 22.0), sin(ang) * h_spd),
			"spin": Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(-6.0, 6.0), _rng.randf_range(-6.0, 6.0)),
			"age": 0.0,
			"life": _rng.randf_range(2.2, 3.6),
		})


func _spawn_wreck_smoke() -> void:
	if _wreck_fx_root != null or _hover_pivot == null:
		return
	_ensure_shared_fx()
	_wreck_fx_root = Node3D.new()
	_wreck_fx_root.name = "Tx130WreckSmoke"
	_wreck_fx_root.position = Vector3(0.0, 2.2, -0.6)
	_hover_pivot.add_child(_wreck_fx_root)
	_wreck_wind_dir = Vector3(_rng.randf_range(-0.30, 0.30), 1.0, _rng.randf_range(-0.38, -0.14)).normalized()

	var puff_cnt := 4 if _is_mobile else 6
	for _pi in range(puff_cnt):
		var sn := MeshInstance3D.new()
		sn.mesh = _shared_quad_mesh
		var sm := ShaderMaterial.new()
		sm.shader = _shared_smoke_shader
		sm.set_shader_parameter("opacity", 0.0)
		sm.set_shader_parameter("ember_amt", 0.55)
		sn.material_override = sm
		sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_wreck_fx_root.add_child(sn)
		_wreck_smoke_nodes.append(sn)
		_wreck_smoke_mats.append(sm)


func _update_crash_and_wreck(dt: float) -> void:
	# 1. Crash drop & terrain skid once repulsorlifts die
	if _crash_active and not _crash_settled:
		_crash_t += dt
		_crash_vel.y -= 24.0 * dt
		_ground_pos.x += _crash_vel.x * dt
		_ground_pos.z += _crash_vel.z * dt
		var gy := _sample_ground(_ground_pos.x, _ground_pos.z)
		_ground_pos.y = gy
		_hover_agl += _crash_vel.y * dt
		if _hover_agl <= -0.18:
			_hover_agl = -0.18
			if not _crash_slammed:
				_crash_slammed = true
				if _vfx != null and _vfx.has_method("spawn_explosion"):
					_vfx.call("spawn_explosion", Vector3(_ground_pos.x, gy + 1.4, _ground_pos.z), 2.8, Color(1.0, 0.52, 0.14), false)
			_crash_vel.y = 0.0
			var fric := exp(-dt * 4.2)
			_crash_vel.x *= fric
			_crash_vel.z *= fric
		else:
			_crash_vel.x *= exp(-dt * 0.65)
			_crash_vel.z *= exp(-dt * 0.65)

		_crash_pitch = lerpf(_crash_pitch, _crash_target_pitch, clampf(dt * 3.8, 0.0, 1.0))
		_crash_roll = lerpf(_crash_roll, _crash_target_roll, clampf(dt * 3.8, 0.0, 1.0))
		position = Vector3(_ground_pos.x, _ground_pos.y + _hover_agl + CENTER_HEIGHT_OFFSET, _ground_pos.z)
		if _hull_pivot != null:
			_hull_pivot.rotation = Vector3(_crash_pitch, 0.0, _crash_roll)
		velocity_world = _crash_vel

		if _crash_slammed and Vector2(_crash_vel.x, _crash_vel.z).length() < 0.25 and _crash_t > 1.2:
			_crash_settled = true
			_crash_active = false
			velocity_world = Vector3.ZERO

	# 2. Update flying armor debris chunks
	for di in range(_debris_chunks.size() - 1, -1, -1):
		var d: Dictionary = _debris_chunks[di]
		var dn := d["node"] as MeshInstance3D
		if dn == null or not is_instance_valid(dn):
			_debris_chunks.remove_at(di)
			continue
		var age_d := float(d["age"]) + dt
		d["age"] = age_d
		if age_d >= float(d["life"]):
			dn.queue_free()
			_debris_chunks.remove_at(di)
			continue
		var vel_d: Vector3 = d["vel"] as Vector3
		vel_d.y -= 26.0 * dt
		dn.position += vel_d * dt
		if dn.position.y < 0.25:
			dn.position.y = 0.25
			vel_d.y = absf(vel_d.y) * 0.30
			vel_d.x *= 0.60
			vel_d.z *= 0.60
		d["vel"] = vel_d
		var sp_d: Vector3 = d["spin"] as Vector3
		dn.rotate_x(sp_d.x * dt)
		dn.rotate_y(sp_d.y * dt)
		dn.rotate_z(sp_d.z * dt)

	# 3. Persistent billowing dark smoke column rising from charred wreck
	if _wreck_fx_root != null and is_instance_valid(_wreck_fx_root):
		_wreck_fx_t += dt
		var sc := 5.8 * (_hero_scale / DEFAULT_HERO_SCALE)
		var cnt := _wreck_smoke_nodes.size()
		for si in range(cnt):
			var ph := fposmod(_wreck_fx_t * 0.28 + float(si) / float(maxi(1, cnt)), 1.0)
			var sn := _wreck_smoke_nodes[si]
			var sm := _wreck_smoke_mats[si]
			var rise := lerpf(sc * 0.18, sc * 4.2, ph)
			var shear := ph * ph * sc * 1.85
			sn.position = Vector3(_wreck_wind_dir.x * shear, rise, _wreck_wind_dir.z * shear)
			sn.scale = Vector3.ONE * sc * lerpf(0.95, 3.1, ph)
			sm.set_shader_parameter("opacity", sin(ph * PI) * 0.80)
			sm.set_shader_parameter("ember_amt", pow(1.0 - ph, 1.9) * 0.65)


func _advance_sim(dt: float, allow_combat: bool) -> void:
	_elapsed += dt
	_stagger_t = maxf(0.0, _stagger_t - dt)
	_hull_recoil_t = maxf(0.0, _hull_recoil_t - dt)
	_recoil_l = maxf(0.0, _recoil_l - dt * 4.2)
	_recoil_r = maxf(0.0, _recoil_r - dt * 4.2)
	_recoil_dorsal = maxf(0.0, _recoil_dorsal - dt * 6.0)
	_update_hover_dust(dt)

	if not alive:
		_update_crash_and_wreck(dt)
		return

	# 1. Agile Repulsorlift Patrol Navigation + Turn Banking
	var prev_x := _ground_pos.x
	var prev_z := _ground_pos.z
	var prev_spd := _cur_speed
	var dyaw := 0.0
	if _waypoints.size() >= 2:
		var tgt := _waypoints[_wp_idx]
		var to_wp := Vector2(tgt.x - _ground_pos.x, tgt.z - _ground_pos.z)
		if to_wp.length() < 22.0:
			if loop_patrol:
				_wp_idx = (_wp_idx + 1) % _waypoints.size()
			else:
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
		dyaw = wrapf(want_yaw - _yaw, -PI, PI)
		var yaw_step := clampf(dyaw, -_turn_rate * dt, _turn_rate * dt)
		_yaw = wrapf(_yaw + yaw_step, -PI, PI)
		var turn_slow := clampf(1.0 - maxf(0.0, absf(dyaw) - 0.30) / 1.8, 0.45, 1.0)
		var want_spd := _cruise_speed * turn_slow
		_cur_speed = lerpf(_cur_speed, want_spd, clampf(dt * 3.0, 0.0, 1.0))
		_ground_pos.x += sin(_yaw) * _cur_speed * dt
		_ground_pos.z += cos(_yaw) * _cur_speed * dt
	else:
		_cur_speed = lerpf(_cur_speed, 0.0, clampf(dt * 2.5, 0.0, 1.0))

	var gy := _sample_ground(_ground_pos.x, _ground_pos.z)
	_ground_pos.y = gy
	if dt > 0.0001:
		velocity_world = Vector3((_ground_pos.x - prev_x) / dt, 0.0, (_ground_pos.z - prev_z) / dt)

	# Organic dual-frequency repulsorlift hover bob around HOVER_HEIGHT_AGL (~2.2m)
	var bob := sin(_elapsed * 2.45 + float(_tank_idx) * 1.7) * 0.20 + cos(_elapsed * 4.10 + float(_tank_idx)) * 0.06
	_hover_agl = HOVER_HEIGHT_AGL + bob
	position = Vector3(_ground_pos.x, _ground_pos.y + _hover_agl + CENTER_HEIGHT_OFFSET, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	# 2. Smooth Terrain-Slope Conformance + Banking into Turns + Acceleration Pitch + Recoil/Stagger Rock
	# Turning left (dyaw > 0) dips left sponson (+X) downward -> negative Z rotation!
	var want_bank := clampf(-dyaw * 0.42, -0.24, 0.24)
	_bank_roll = lerpf(_bank_roll, want_bank, clampf(dt * 4.5, 0.0, 1.0))
	var accel_v := (_cur_speed - prev_spd) / maxf(0.005, dt)
	var want_acc_p := clampf(accel_v * 0.0055, -0.06, 0.06)
	_accel_pitch = lerpf(_accel_pitch, want_acc_p, clampf(dt * 4.0, 0.0, 1.0))

	if _ground_fn.is_valid():
		var sp_d := 6.5
		var fx := sin(_yaw) * sp_d
		var fz := cos(_yaw) * sp_d
		var rx := cos(_yaw) * sp_d
		var rz := -sin(_yaw) * sp_d
		var yf := _sample_ground(_ground_pos.x + fx, _ground_pos.z + fz)
		var yb := _sample_ground(_ground_pos.x - fx, _ground_pos.z - fz)
		var yr := _sample_ground(_ground_pos.x + rx, _ground_pos.z + rz)
		var yl := _sample_ground(_ground_pos.x - rx, _ground_pos.z - rz)
		var want_sp := clampf(-atan2(yf - yb, sp_d * 2.0) * 0.85, -0.34, 0.34)
		var want_sr := clampf(atan2(yr - yl, sp_d * 2.0) * 0.85, -0.28, 0.28)
		var sl_a := clampf(dt * 5.2, 0.0, 1.0)
		_slope_pitch = lerpf(_slope_pitch, want_sp, sl_a)
		_slope_roll = lerpf(_slope_roll, want_sr, sl_a)

	var rec_pitch := -0.036 * sin(clampf(_hull_recoil_t / 0.22, 0.0, 1.0) * PI)
	var stag_k := clampf(_stagger_t / 0.34, 0.0, 1.0)
	var stag_osc := sin(stag_k * PI) * stag_k
	if _hull_pivot != null:
		_hull_pivot.rotation = Vector3(
			_slope_pitch + _accel_pitch + rec_pitch + _stagger_pitch * stag_osc,
			0.0,
			_slope_roll + _bank_roll + _stagger_roll * stag_osc
		)

	# Keep underside repulsor ground-wash floating cleanly above micro-terrain undulations
	if _wash_mesh != null:
		_wash_mesh.position.y = -_hover_agl + 0.38
		_wash_mesh.rotation = Vector3(_slope_pitch, 0.0, _slope_roll)
	if _wash_mat != null:
		_wash_mat.set_shader_parameter("pulse_t", _elapsed + float(_tank_idx) * 1.3)
		var spd_f := clampf(_cur_speed / maxf(1.0, _cruise_speed), 0.2, 1.2)
		_wash_mat.set_shader_parameter("intensity", 0.48 + 0.18 * spd_f)
	if _under_light != null:
		_under_light.light_energy = 6.8 + 1.4 * sin(_elapsed * 9.0 + float(_tank_idx))

	# Trailing hover-skirt dust/mist plumes while cruising
	var fx_near := (
		_player_ref == null
		or not is_instance_valid(_player_ref)
		or _player_ref.global_position.distance_squared_to(global_position) < 680.0 * 680.0
	)
	if fx_near and _cur_speed > 3.5:
		_dust_cd -= dt
		if _dust_cd <= 0.0:
			var spd_r := clampf(_cur_speed / 22.0, 0.25, 1.25)
			_dust_cd = (0.24 if _is_mobile else 0.14) / spd_r
			_spawn_hover_dust_plume(-1.0 if int(floorf(_elapsed * 10.0)) % 2 == 0 else 1.0, spd_r)

	# Progressive low-HP battle damage sparks/smoke while wounded tank is still fighting
	if hp < max_hp * 0.50 and _vfx != null and _vfx.has_method("spawn_explosion"):
		_dmg_smoke_cd -= dt
		if _dmg_smoke_cd <= 0.0:
			var sev := clampf(1.0 - hp / maxf(1.0, max_hp * 0.50), 0.0, 1.0)
			_dmg_smoke_cd = lerpf(1.15, 0.38, sev) * (1.5 if _is_mobile else 1.0)
			if fx_near:
				var off_d := Vector3(_rng.randf_range(-2.6, 2.6), _rng.randf_range(0.4, 2.0), _rng.randf_range(-3.0, 3.0))
				_vfx.call("spawn_explosion", global_position + off_d, lerpf(0.55, 1.10, sev), Color(1.0, 0.48, 0.14), false)

	# 3. Combat Targeting, Articulated Cannon Pods & Swiveling Dorsal Gunner Turret
	var want_cannon_p := -0.04 + sin(_elapsed * 0.65 + float(_tank_idx)) * 0.04
	var want_dorsal_y := sin(_elapsed * 0.52 + float(_tank_idx) * 2.1) * 0.58
	var want_dorsal_p := -0.10 + cos(_elapsed * 0.44 + float(_tank_idx)) * 0.06
	var main_tgt := {"found": false, "pos": Vector3.ZERO}
	var dorsal_tgt := {"found": false, "pos": Vector3.ZERO}

	if allow_combat and not neutral_observer:
		main_tgt = _find_main_cannon_target()
		if bool(main_tgt["found"]):
			var tp: Vector3 = main_tgt["pos"] as Vector3
			if _hull_pivot != null and is_inside_tree():
				var loc_m := _hull_pivot.to_local(tp) - Vector3(0.0, 1.45 * _hero_scale, 0.0)
				var hdist := maxf(10.0, Vector2(loc_m.x, loc_m.z).length())
				want_cannon_p = clampf(-atan2(loc_m.y, hdist), deg_to_rad(-18.0), deg_to_rad(12.0))
			else:
				var dx := tp.x - global_position.x
				var dy := tp.y - (global_position.y + 0.4)
				var dz := tp.z - global_position.z
				var hdist := maxf(10.0, sqrt(dx * dx + dz * dz))
				want_cannon_p = clampf(-atan2(dy, hdist) - _slope_pitch, deg_to_rad(-18.0), deg_to_rad(12.0))

		dorsal_tgt = _find_dorsal_turret_target()
		if bool(dorsal_tgt["found"]):
			var dtp: Vector3 = dorsal_tgt["pos"] as Vector3
			if _hull_pivot != null and _dorsal_turret != null and is_inside_tree():
				var tur_orig := _hull_pivot.to_local(_dorsal_turret.global_position)
				var loc_d := _hull_pivot.to_local(dtp) - tur_orig
				var dh := maxf(10.0, Vector2(loc_d.x, loc_d.z).length())
				want_dorsal_y = wrapf(atan2(loc_d.x, loc_d.z), -PI, PI)
				want_dorsal_p = clampf(-atan2(loc_d.y, dh), deg_to_rad(-62.0), deg_to_rad(15.0))
			else:
				var ddx := dtp.x - global_position.x
				var ddy := dtp.y - (global_position.y + 1.8)
				var ddz := dtp.z - global_position.z
				var dh := maxf(10.0, sqrt(ddx * ddx + ddz * ddz))
				want_dorsal_y = wrapf(atan2(ddx, ddz) - _yaw, -PI, PI)
				want_dorsal_p = clampf(-atan2(ddy, dh), deg_to_rad(-62.0), deg_to_rad(15.0))

	_cannon_pitch = lerpf(_cannon_pitch, want_cannon_p, clampf(dt * 4.8, 0.0, 1.0))
	var d_yaw_err := wrapf(want_dorsal_y - _dorsal_yaw, -PI, PI)
	_dorsal_yaw = wrapf(_dorsal_yaw + clampf(d_yaw_err, -3.4 * dt, 3.4 * dt), -PI, PI)
	_dorsal_pitch = lerpf(_dorsal_pitch, want_dorsal_p, clampf(dt * 5.2, 0.0, 1.0))

	# Apply articulated transforms + recoil kickback along barrel axis (-Z local)
	if _cannon_pod_l != null:
		_cannon_pod_l.rotation = Vector3(_cannon_pitch, 0.0, 0.0)
		var rec_l_vec := Basis(Vector3.RIGHT, _cannon_pitch) * Vector3(0.0, 0.0, -0.34 * _recoil_l * _recoil_l)
		_cannon_pod_l.position = _pod_l_rest_pos + rec_l_vec
	if _cannon_pod_r != null:
		_cannon_pod_r.rotation = Vector3(_cannon_pitch, 0.0, 0.0)
		var rec_r_vec := Basis(Vector3.RIGHT, _cannon_pitch) * Vector3(0.0, 0.0, -0.34 * _recoil_r * _recoil_r)
		_cannon_pod_r.position = _pod_r_rest_pos + rec_r_vec
	if _dorsal_turret != null:
		_dorsal_turret.rotation = Vector3(0.0, _dorsal_yaw, 0.0)
	if _dorsal_gun_pitch != null:
		_dorsal_gun_pitch.rotation = Vector3(_dorsal_pitch, 0.0, 0.0)
		var rec_d_vec := Basis(Vector3.RIGHT, _dorsal_pitch) * Vector3(0.0, 0.0, -0.18 * _recoil_dorsal * _recoil_dorsal)
		_dorsal_gun_pitch.position = _dorsal_gun_rest_pos + rec_d_vec

	# 4. Weapon Firing Timers (Twin Heavy Laser Salvos + Dorsal AA Rapid Bursts)
	if allow_combat and not neutral_observer and _vfx != null:
		# Staggered second barrel of twin heavy laser salvo
		if _salvo_second_t > 0.0:
			_salvo_second_t -= dt
			if _salvo_second_t <= 0.0:
				_fire_main_cannon_barrel(_salvo_second_side == 0, _salvo_aim_pos)

		_main_fire_cd -= dt
		if _main_fire_cd <= 0.0 and bool(main_tgt["found"]):
			_main_fire_cd = _rng.randf_range(1.15, 1.85)
			_salvo_aim_pos = main_tgt["pos"] as Vector3
			var first_left := (_shots_fired % 2 == 0)
			_fire_main_cannon_barrel(first_left, _salvo_aim_pos)
			_salvo_second_side = 1 if first_left else 0
			_salvo_second_t = 0.11

		# Dorsal turret rapid 3-round burst
		if _dorsal_burst_rem > 0:
			_dorsal_burst_cd -= dt
			if _dorsal_burst_cd <= 0.0:
				_dorsal_burst_rem -= 1
				_dorsal_burst_cd = 0.13
				_fire_dorsal_shot(_dorsal_burst_aim)
		else:
			_dorsal_fire_cd -= dt
			if _dorsal_fire_cd <= 0.0 and bool(dorsal_tgt["found"]) and absf(d_yaw_err) < deg_to_rad(28.0):
				_dorsal_fire_cd = _rng.randf_range(1.65, 2.55)
				_dorsal_burst_aim = dorsal_tgt["pos"] as Vector3
				_dorsal_burst_rem = 3
				_dorsal_burst_cd = 0.0

	# 5. Update Muzzle Flashes (locked directly to live recoiling/pitching barrel tips!)
	_update_flash(_flash_l, _flash_l_mat, _flash_l_t, "left", 1.05, dt)
	_flash_l_t = maxf(0.0, _flash_l_t - dt)
	_update_flash(_flash_r, _flash_r_mat, _flash_r_t, "right", 1.05, dt)
	_flash_r_t = maxf(0.0, _flash_r_t - dt)
	_update_flash(_flash_dorsal, _flash_d_mat, _flash_d_t, "dorsal", 0.56, dt)
	_flash_d_t = maxf(0.0, _flash_d_t - dt)


func _update_flash(fm: MeshInstance3D, sm: ShaderMaterial, t_rem: float, slot: String, base_sc: float, _dt: float) -> void:
	if fm == null:
		return
	var on := t_rem > 0.0
	fm.visible = on
	if on:
		fm.global_position = get_muzzle_world(slot)
		var f := clampf(t_rem / 0.13, 0.0, 1.0)
		var sc := base_sc * (0.75 + 0.55 * f)
		fm.scale = Vector3(sc, sc, sc)
		if sm != null:
			sm.set_shader_parameter("fade", f)


func _process(delta: float) -> void:
	if not is_visible_in_tree():
		return
	var dt := minf(delta, 0.05)
	if _is_mobile and _player_ref != null and is_instance_valid(_player_ref):
		var d2 := _player_ref.global_position.distance_squared_to(global_position)
		if d2 > 1800.0 * 1800.0:
			if _model_root != null:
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


static func release_shared_fx() -> void:
	_shared_quad_mesh = null
	_shared_wash_mesh = null
	_shared_wash_shader = null
	_shared_dust_shader = null
	_shared_flash_shader = null
	_shared_smoke_shader = null
	_shared_debris_mesh = null
	_shared_debris_mat = null


func get_debug_state() -> Dictionary:
	return {
		"name": display_name,
		"unit_name": unit_name,
		"faction": faction,
		"team": team,
		"walker_kind": walker_kind,
		"alive": alive,
		"hp": hp,
		"max_hp": max_hp,
		"ground_pos": _ground_pos,
		"world_pos": global_position,
		"hover_agl": _hover_agl,
		"wp_idx": _wp_idx,
		"speed": _cur_speed,
		"yaw": _yaw,
		"slope_pitch": _slope_pitch,
		"slope_roll": _slope_roll,
		"bank_roll": _bank_roll,
		"cannon_pitch": _cannon_pitch,
		"dorsal_yaw": _dorsal_yaw,
		"dorsal_pitch": _dorsal_pitch,
		"shots_fired": _shots_fired,
		"dorsal_shots_fired": _dorsal_shots_fired,
		"has_cannon_l": _cannon_pod_l != null,
		"has_cannon_r": _cannon_pod_r != null,
		"has_dorsal_turret": _dorsal_turret != null,
		"has_dorsal_gun": _dorsal_gun_pitch != null,
		"muzzle_l": get_muzzle_world("left"),
		"muzzle_r": get_muzzle_world("right"),
		"muzzle_dorsal": get_muzzle_world("dorsal"),
		"hull_charred": _hull_charred,
		"crash_settled": _crash_settled,
		"has_wreck_smoke": _wreck_fx_root != null,
		"active_dust_plumes": _dust_plumes.size(),
	}
