class_name TurboTankJuggernaut
extends Node3D

# HAVw A6 Juggernaut Clone Turbo Tank - Rolling Armored Fortress & Battlefield Chaos Director
# Features:
# - 52m colossal rolling fortress following closed multi-waypoint patrol loops ("seine Runden drehen")
# - Smooth 5-point terrain height, pitch & roll conformance (Umbara & Geonosis DEM/canyon compatible)
# - Exact physical angular wheel spin (omega = speed / 4.36m) across all 10 grooved titanium wheels
# - Blazing twin volumetric headlight cones + forward ground SpotLight3D/OmniLight3D (insane on Umbara!)
# - Volumetric dust/mud wheel-wake plumes (pure spatial billboard pool, zero screen-copy reads)
# - Rapid-ripple 6-10 missile ground barrages + elevated 4-6 missile skyward AA flak barrages
#   with curved smoky contrail ribbons, fiery warhead cores, cascading impact blasts & AOE damage
# - Live tracking Turret_Dorsal, Turret_Front, Sponson_L & Sponson_R firing Republic blue/green lasers
# - Full SpaceVFX.register_target destructible fortress contract (hp = 1800, hit_radius = 24)
# Strictly 7-bit ASCII. Zero bare autoload globals.

signal destroyed(unit: Node3D, by_player: bool)

const JUGGERNAUT_GLB := "res://assets/env/havw_a6_juggernaut_aaa.glb"
const WHEEL_RADIUS: float = 4.36
const CHASSIS_CENTER_H: float = 11.5

const HEADLIGHT_CONE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 beam_col : source_color = vec3(1.0, 0.94, 0.80);
uniform float intensity = 0.42;
uniform float beam_len = 148.0;

varying float v_along;

void vertex() {
	v_along = clamp(0.5 - VERTEX.y / max(1.0, beam_len), 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float soft_edge = pow(ndv, 1.75);
	float axial = smoothstep(0.0, 0.14, v_along) * pow(max(0.0, 1.0 - v_along), 1.60);
	float dust = 0.86 + 0.14 * sin(v_along * 26.0 - TIME * 2.8 + UV.x * 12.566);
	float e = soft_edge * axial * dust * intensity;
	if (e < 0.002) {
		discard;
	}
	ALBEDO = beam_col * e * 1.65;
	ALPHA = clamp(e, 0.0, 0.46);
}
"""

const DUST_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 puff_col : source_color = vec3(0.42, 0.38, 0.34);
uniform vec3 rim_col : source_color = vec3(0.56, 0.50, 0.46);
uniform float opacity = 0.48;
uniform float seed = 0.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(fwd_w * sz, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 d = UV * 2.0 - vec2(1.0);
	float r = length(d);
	float ang = atan(d.y, d.x);
	float wisp = 0.82 + 0.12 * sin(ang * 5.0 + seed * 3.1) + 0.08 * cos(ang * 3.0 - seed * 2.3);
	float mask = smoothstep(1.0, 0.16, r / max(0.25, wisp));
	float billow = 0.72 + 0.28 * sin(d.x * 4.2 + seed) * cos(d.y * 4.2 - seed * 1.7);
	vec3 col = mix(puff_col, rim_col, clamp(0.55 - d.y * 0.45, 0.0, 1.0)) * billow;
	float a = clamp(mask * mask * opacity, 0.0, 0.84);
	if (a < 0.01) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const ROCKET_CORE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flame_col : source_color = vec3(1.0, 0.56, 0.14);
uniform float gain = 7.5;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 1.8);
	float hot = pow(ndv, 4.2);
	float flicker = 0.88 + 0.12 * sin(TIME * 46.0 + UV.y * 14.0);
	vec3 col = mix(flame_col, vec3(1.0, 0.98, 0.90), clamp(hot * 0.92, 0.0, 0.95));
	ALBEDO = col * (core * 0.75 + hot * 1.15) * gain * flicker;
	ALPHA = clamp(core, 0.0, 1.0);
}
"""

const ROCKET_TRAIL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 smoke_col : source_color = vec3(0.62, 0.60, 0.58);
uniform vec3 ember_col : source_color = vec3(1.0, 0.54, 0.14);

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float across = abs(UV.x * 2.0 - 1.0);
	float cross_fade = pow(max(0.0, 1.0 - across), 1.45);
	float wisp = 0.78 + 0.22 * sin(along * 28.0 - TIME * 5.0 + UV.x * 7.0);
	float head_glow = pow(max(0.0, 1.0 - along), 4.8);
	float tail_fade = smoothstep(1.0, 0.12, along) * smoothstep(0.0, 0.04, along);
	vec3 col = mix(smoke_col, ember_col * 3.8, head_glow * 0.88);
	float a = clamp((cross_fade * tail_fade * 0.66 + head_glow * cross_fade * 0.55) * wisp, 0.0, 0.92);
	if (a < 0.01) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

# Public SpaceVFX / HUD / Battle target contract
var unit_name: String = "HAVw A6 JUGGERNAUT"
var display_name: String = "HAVw A6 JUGGERNAUT"
var walker_kind: String = "juggernaut"
var faction: String = "alliance"
var team: String = "alliance"
var hp: float = 1800.0
var max_hp: float = 1800.0
var hit_radius: float = 24.0
var alive: bool = true
var shields_up: bool = false
var shielded: bool = false
var neutral_observer: bool = false
var velocity_world: Vector3 = Vector3.ZERO

# Internal setup references
var _unit_idx: int = 0
var _theater: String = "umbara"
var _vfx: Node3D = null
var _ground_fn: Callable = Callable()
var _target_pool: Array[Node3D] = []
var _player_ref: Node3D = null
var _bombard_targets: Array[Vector3] = []
var _is_mobile: bool = false
var _rng := RandomNumberGenerator.new()

# Patrol movement & terrain conformance state
var _waypoints: Array[Vector3] = []
var _wp_idx: int = 1
var _loop_circuit: bool = true
var _cruise_speed: float = 19.0
var _cur_speed: float = 19.0
var _turn_rate: float = 0.34
var _ground_pos: Vector3 = Vector3.ZERO
var _yaw: float = 0.0
var _slope_pitch: float = 0.0
var _slope_roll: float = 0.0
var _recoil_pitch: float = 0.0
var _recoil_roll: float = 0.0
var _wheel_angle_l: float = 0.0
var _wheel_angle_r: float = 0.0
var _elapsed: float = 0.0
var _distance_driven: float = 0.0
var _waypoints_reached: int = 0
var _scale_mul: float = 1.0

# Hierarchy pivots from havw_a6_juggernaut_aaa.glb
var _chassis_pivot: Node3D = null
var _model_root: Node3D = null
var _wheels_l: Array[Node3D] = []
var _wheels_r: Array[Node3D] = []
var _turret_front: Node3D = null
var _turret_dorsal: Node3D = null
var _sponson_l: Node3D = null
var _sponson_r: Node3D = null
var _rocket_pod_l: Node3D = null
var _rocket_pod_r: Node3D = null
var _watchtower_mast: Node3D = null

var _dorsal_yaw: float = 0.0
var _front_yaw: float = 0.0
var _sponson_l_pitch: float = 0.0
var _sponson_r_pitch: float = 0.0
var _pod_pitch: float = 0.0
var _pod_pitch_target: float = 0.0

# Headlights, beacon & dust wake FX
var _headlight_nodes: Array[Node3D] = []
var _spot_lights: Array[SpotLight3D] = []
var _beacon_light: OmniLight3D = null
var _dust_cd: float = 0.0
var _dust_puffs: Array[Dictionary] = []

# Combat cadence: Rocket barrages (ground & AA) + Heavy laser turrets
var _salvo_cd: float = 2.4
var _salvo_counter: int = 0
var _queued_rockets: Array[Dictionary] = []
var _active_rockets: Array[Dictionary] = []
var _laser_dorsal_cd: float = 0.85
var _laser_front_cd: float = 1.15
var _laser_sponson_cd: float = 1.40
var _sponson_toggle: bool = false
var _front_barrel_toggle: int = 0
var _sponson_barrel_toggle: int = 0

# Damage, destruction & burning hulk state
var _dmg_smoke_cd: float = 0.0
var _death_t: float = 0.0
var _death_blasts_left: int = 0
var _death_blast_cd: float = 0.0
var _hull_charred: bool = false
var _col_body: AnimatableBody3D = null

# Telemetry counters for live QA verification
var _ground_rockets_fired: int = 0
var _aa_rockets_fired: int = 0
var _laser_shots_fired: int = 0
var _rocket_explosions_spawned: int = 0

# Shared procedural GPU meshes/shaders (zero per-instance shader recompilation!)
static var _sh_cone: Shader = null
static var _sh_dust: Shader = null
static var _sh_rocket_core: Shader = null
static var _sh_rocket_trail: Shader = null
static var _mesh_dust_quad: QuadMesh = null
static var _mesh_rocket_body: CylinderMesh = null
static var _mesh_rocket_core: SphereMesh = null
static var _mesh_rocket_flame: CylinderMesh = null
static var _mat_rocket_body: StandardMaterial3D = null
static var _mat_rocket_core: ShaderMaterial = null
static var _mat_rocket_trail: ShaderMaterial = null


func _is_mobile_mode() -> bool:
	var st := get_node_or_null("/root/SquadronState")
	if st != null and st.has_method("is_mobile_mode"):
		return bool(st.call("is_mobile_mode"))
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("is_mobile_gfx"):
		return bool(cfx.call("is_mobile_gfx"))
	return false


func _play_3d_sfx(world_pos: Vector3, kind: String, vol_db: float = -4.0, max_dist: float = 750.0) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_sfx_3d"):
		fa.call("play_sfx_3d", world_pos, kind, vol_db, max_dist)


func _play_3d_explosion(world_pos: Vector3, big: bool = false, vol_offset_db: float = -2.0) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_explosion"):
		fa.call("play_explosion", big, world_pos, vol_offset_db)


func _play_3d_laser(world_pos: Vector3, col: Color, vol_db: float = -6.0) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_laser_3d"):
		fa.call("play_laser_3d", world_pos, col, vol_db)


func _sample_ground(wx: float, wz: float) -> float:
	if _ground_fn.is_valid():
		return float(_ground_fn.call(wx, wz))
	return 0.0


func _ensure_shared_fx() -> void:
	if _sh_cone == null:
		_sh_cone = Shader.new()
		_sh_cone.code = HEADLIGHT_CONE_SHADER
	if _sh_dust == null:
		_sh_dust = Shader.new()
		_sh_dust.code = DUST_PLUME_SHADER
	if _sh_rocket_core == null:
		_sh_rocket_core = Shader.new()
		_sh_rocket_core.code = ROCKET_CORE_SHADER
	if _sh_rocket_trail == null:
		_sh_rocket_trail = Shader.new()
		_sh_rocket_trail.code = ROCKET_TRAIL_SHADER
	if _mesh_dust_quad == null:
		_mesh_dust_quad = QuadMesh.new()
		_mesh_dust_quad.size = Vector2(2.0, 2.0)
	if _mesh_rocket_body == null:
		_mesh_rocket_body = CylinderMesh.new()
		_mesh_rocket_body.top_radius = 0.08
		_mesh_rocket_body.bottom_radius = 0.24
		_mesh_rocket_body.height = 2.6
		_mesh_rocket_body.radial_segments = 8
		_mesh_rocket_body.rings = 1
	if _mesh_rocket_core == null:
		_mesh_rocket_core = SphereMesh.new()
		_mesh_rocket_core.radius = 0.72
		_mesh_rocket_core.height = 1.44
		_mesh_rocket_core.radial_segments = 10
		_mesh_rocket_core.rings = 6
	if _mesh_rocket_flame == null:
		_mesh_rocket_flame = CylinderMesh.new()
		_mesh_rocket_flame.top_radius = 0.56
		_mesh_rocket_flame.bottom_radius = 0.06
		_mesh_rocket_flame.height = 6.2
		_mesh_rocket_flame.radial_segments = 8
		_mesh_rocket_flame.rings = 1
		_mesh_rocket_flame.cap_top = false
		_mesh_rocket_flame.cap_bottom = false
	if _mat_rocket_body == null:
		_mat_rocket_body = StandardMaterial3D.new()
		_mat_rocket_body.albedo_color = Color(0.76, 0.22, 0.14)
		_mat_rocket_body.metallic = 0.55
		_mat_rocket_body.roughness = 0.36
		_mat_rocket_body.emission_enabled = true
		_mat_rocket_body.emission = Color(1.0, 0.42, 0.10)
		_mat_rocket_body.emission_energy_multiplier = 1.6
	if _mat_rocket_core == null:
		_mat_rocket_core = ShaderMaterial.new()
		_mat_rocket_core.shader = _sh_rocket_core
		_mat_rocket_core.set_shader_parameter("flame_col", Color(1.0, 0.54, 0.12))
		_mat_rocket_core.set_shader_parameter("gain", 7.8)
	if _mat_rocket_trail == null:
		_mat_rocket_trail = ShaderMaterial.new()
		_mat_rocket_trail.shader = _sh_rocket_trail
		_mat_rocket_trail.set_shader_parameter("smoke_col", Color(0.68, 0.65, 0.62))
		_mat_rocket_trail.set_shader_parameter("ember_col", Color(1.0, 0.52, 0.14))


func setup(
	name_lbl: String,
	fac: String,
	waypoints: Array[Vector3],
	init_yaw: float,
	unit_idx: int,
	vfx: Node3D,
	ground_fn: Callable,
	target_pool: Array[Node3D] = [],
	player_ref: Node3D = null,
	options: Dictionary = {}
) -> void:
	unit_name = name_lbl
	display_name = name_lbl
	name = "TurboTankJuggernaut_%d" % unit_idx
	faction = fac
	team = fac
	_unit_idx = unit_idx
	_vfx = vfx
	_ground_fn = ground_fn
	_target_pool = target_pool
	_player_ref = player_ref
	_is_mobile = _is_mobile_mode()
	_ensure_shared_fx()

	_theater = str(options.get("theater", "umbara")).to_lower()
	_cruise_speed = float(options.get("cruise_speed", 18.5))
	_cur_speed = _cruise_speed
	_loop_circuit = bool(options.get("loop_circuit", true))
	_scale_mul = float(options.get("scale_mul", 1.0))
	neutral_observer = bool(options.get("neutral_observer", false))
	hp = float(options.get("hp", 1800.0))
	max_hp = hp
	hit_radius = float(options.get("hit_radius", 24.0))
	alive = true

	_bombard_targets.clear()
	if options.has("bombard_targets"):
		var bts: Array = options["bombard_targets"] as Array
		for bt in bts:
			if bt is Vector3:
				_bombard_targets.append(bt)

	_rng.seed = 420600 + unit_idx * 131 + (_theater.hash() & 0xFFFF)
	_salvo_cd = float(options.get("initial_salvo_delay", 1.8 + float(unit_idx % 3) * 1.35))
	_laser_dorsal_cd = 0.65 + float(unit_idx % 3) * 0.30
	_laser_front_cd = 0.95 + float(unit_idx % 2) * 0.35
	_laser_sponson_cd = 1.25 + float(unit_idx % 4) * 0.25

	_waypoints.clear()
	for wp in waypoints:
		_waypoints.append(wp)
	if _waypoints.is_empty():
		_waypoints.append(Vector3.ZERO)
	_wp_idx = 1 if _waypoints.size() > 1 else 0

	var start_wp: Vector3 = _waypoints[0]
	var gy: float = _sample_ground(start_wp.x, start_wp.z)
	_ground_pos = Vector3(start_wp.x, gy, start_wp.z)
	_yaw = init_yaw
	if _waypoints.size() > 1 and absf(init_yaw) < 0.0001:
		var d0: Vector3 = _waypoints[1] - start_wp
		if Vector2(d0.x, d0.z).length_squared() > 1.0:
			_yaw = atan2(d0.x, d0.z)

	position = Vector3(_ground_pos.x, _ground_pos.y + CHASSIS_CENTER_H * _scale_mul, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)

	_chassis_pivot = Node3D.new()
	_chassis_pivot.name = "JuggernautChassisPivot"
	_chassis_pivot.position = Vector3(0.0, -CHASSIS_CENTER_H * _scale_mul, 0.0)
	add_child(_chassis_pivot)

	_build_model()
	if bool(options.get("headlights", true)):
		_build_headlights_and_beacon()
	_build_colliders()
	_conform_to_terrain(1.0)


func set_bombard_targets(targets: Array[Vector3]) -> void:
	_bombard_targets.clear()
	for t in targets:
		_bombard_targets.append(t)


func _build_model() -> void:
	var packed := ResourceLoader.load(JUGGERNAUT_GLB) as PackedScene
	if packed == null:
		push_error("TurboTankJuggernaut: failed to load %s" % JUGGERNAUT_GLB)
		return
	_model_root = packed.instantiate() as Node3D
	_model_root.name = "HAVwA6Model"
	_model_root.scale = Vector3.ONE * _scale_mul
	_chassis_pivot.add_child(_model_root)

	# Tune shadows cleanly for Desktop Forward+ vs Mobile Vulkan
	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi != null:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if _is_mobile else GeometryInstance3D.SHADOW_CASTING_SETTING_ON

	# Locate all 10 individually-pivoted wheels (Wheel_L0..L4, Wheel_R0..R4)
	_wheels_l.clear()
	_wheels_r.clear()
	for wi in range(5):
		var wl := _model_root.find_child("Wheel_L%d" % wi, true, false) as Node3D
		var wr := _model_root.find_child("Wheel_R%d" % wi, true, false) as Node3D
		if wl != null:
			_wheels_l.append(wl)
		if wr != null:
			_wheels_r.append(wr)

	_turret_front = _model_root.find_child("Turret_Front", true, false) as Node3D
	_turret_dorsal = _model_root.find_child("Turret_Dorsal", true, false) as Node3D
	_sponson_l = _model_root.find_child("Sponson_L", true, false) as Node3D
	_sponson_r = _model_root.find_child("Sponson_R", true, false) as Node3D
	_rocket_pod_l = _model_root.find_child("RocketPod_L", true, false) as Node3D
	_rocket_pod_r = _model_root.find_child("RocketPod_R", true, false) as Node3D
	_watchtower_mast = _model_root.find_child("Watchtower_Mast", true, false) as Node3D


func _build_headlights_and_beacon() -> void:
	_headlight_nodes.clear()
	_spot_lights.clear()
	var is_dark_map: bool = (_theater == "umbara" or _theater == "exegol" or _theater == "kamino" or _theater == "sullust")
	var beam_len: float = 152.0 if is_dark_map else 76.0
	var cone_int: float = 0.36 if is_dark_map else 0.12
	var beam_col: Color = Color(1.0, 0.95, 0.84) if is_dark_map else Color(1.0, 0.94, 0.78)

	# 4 Volumetric Additive Headlight Beam Cones projecting strictly forward from quad LED pods (+Z forward!)
	var cone_specs: Array = [
		[Vector3(4.95, 14.55, 24.45), Vector3(11.0, 3.0, 0.0), 0.72, 16.5, beam_len],
		[Vector3(-4.95, 14.55, 24.45), Vector3(11.0, -3.0, 0.0), 0.72, 16.5, beam_len],
		[Vector3(3.05, 11.75, 25.10), Vector3(14.5, 1.2, 0.0), 0.56, 12.5, beam_len * 0.70],
		[Vector3(-3.05, 11.75, 25.10), Vector3(14.5, -1.2, 0.0), 0.56, 12.5, beam_len * 0.70],
	]
	for cs in cone_specs:
		var pos_l: Vector3 = (cs[0] as Vector3) * _scale_mul
		var rot_d: Vector3 = cs[1] as Vector3
		var r_top: float = float(cs[2]) * _scale_mul
		var r_bot: float = float(cs[3]) * _scale_mul
		var blen: float = float(cs[4]) * _scale_mul

		var piv := Node3D.new()
		piv.position = pos_l
		piv.rotation_degrees = rot_d
		_chassis_pivot.add_child(piv)

		var cm := CylinderMesh.new()
		cm.top_radius = r_top
		cm.bottom_radius = r_bot
		cm.height = blen
		cm.radial_segments = 16
		cm.rings = 1
		cm.cap_top = false
		cm.cap_bottom = false

		var sm := ShaderMaterial.new()
		sm.shader = _sh_cone
		sm.set_shader_parameter("beam_col", beam_col)
		sm.set_shader_parameter("intensity", cone_int)
		sm.set_shader_parameter("beam_len", blen)

		var mi := MeshInstance3D.new()
		mi.name = "HeadlightCone"
		mi.mesh = cm
		# Cylinder top (+Y) at origin, bottom (-Y) extending forward along +Z!
		mi.rotation_degrees = Vector3(-90.0, 0.0, 0.0)
		mi.position = Vector3(0.0, 0.0, blen * 0.5)
		mi.material_override = sm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(mi)
		_headlight_nodes.append(piv)

	# Forward Ground-Illuminating SpotLight3D (cuts cleanly across Umbara's dark mossy hills!)
	if not _is_mobile:
		for sx: float in [-4.4, 4.4]:
			var sl := SpotLight3D.new()
			sl.name = "JuggernautHeadlightSpot"
			sl.light_color = Color(1.0, 0.94, 0.80)
			sl.light_energy = 95.0 if is_dark_map else 24.0
			sl.spot_range = 240.0 if is_dark_map else 120.0
			sl.spot_angle = 32.0
			sl.spot_attenuation = 0.72
			sl.shadow_enabled = false
			sl.light_volumetric_fog_energy = 2.6 if is_dark_map else 0.4
			sl.position = Vector3(sx * _scale_mul, 14.8 * _scale_mul, 24.6 * _scale_mul)
			# Godot SpotLight3D shines along -Z; rotate 180 deg in Y to shine +Z forward, pitched down 12 deg!
			sl.rotation_degrees = Vector3(-12.0, 180.0, 0.0)
			_chassis_pivot.add_child(sl)
			_spot_lights.append(sl)
			_headlight_nodes.append(sl)

		# Subtle crimson aviation beacon light atop the 34m Watchtower Mast
		_beacon_light = OmniLight3D.new()
		_beacon_light.name = "WatchtowerBeaconLight"
		_beacon_light.light_color = Color(1.0, 0.16, 0.08)
		_beacon_light.light_energy = 14.0 if is_dark_map else 5.0
		_beacon_light.omni_range = 42.0
		_beacon_light.shadow_enabled = false
		_beacon_light.light_volumetric_fog_energy = 0.8
		_beacon_light.position = Vector3(0.0, 35.8 * _scale_mul, -12.6 * _scale_mul)
		_chassis_pivot.add_child(_beacon_light)


func _build_colliders() -> void:
	_col_body = AnimatableBody3D.new()
	_col_body.name = "JuggernautCollisionBody"
	_col_body.collision_layer = 2
	_col_body.collision_mask = 0
	_col_body.sync_to_physics = false
	_chassis_pivot.add_child(_col_body)

	var hull_cs := CollisionShape3D.new()
	var hull_box := BoxShape3D.new()
	hull_box.size = Vector3(15.5, 11.2, 48.0) * _scale_mul
	hull_cs.shape = hull_box
	hull_cs.position = Vector3(0.0, 15.2 * _scale_mul, 0.5 * _scale_mul)
	_col_body.add_child(hull_cs)

	var wheel_cs := CollisionShape3D.new()
	var wheel_box := BoxShape3D.new()
	wheel_box.size = Vector3(23.5, 8.8, 49.5) * _scale_mul
	wheel_cs.shape = wheel_box
	wheel_cs.position = Vector3(0.0, 4.4 * _scale_mul, 1.5 * _scale_mul)
	_col_body.add_child(wheel_cs)


func _conform_to_terrain(blend_k: float) -> void:
	var fwd := Vector3(sin(_yaw), 0.0, cos(_yaw))
	var left_v := Vector3(cos(_yaw), 0.0, -sin(_yaw))
	var span_z: float = 19.5 * _scale_mul
	var span_x: float = 9.0 * _scale_mul

	var pf := _ground_pos + fwd * span_z
	var pb := _ground_pos - fwd * span_z
	var pl := _ground_pos + left_v * span_x
	var pr := _ground_pos - left_v * span_x

	var yc := _sample_ground(_ground_pos.x, _ground_pos.z)
	var yf := _sample_ground(pf.x, pf.z)
	var yb := _sample_ground(pb.x, pb.z)
	var yl := _sample_ground(pl.x, pl.z)
	var yr := _sample_ground(pr.x, pr.z)

	# Keep all 10 wheels grounded cleanly over gentle hills (blend center + axle average)
	var target_y: float = yc * 0.52 + (yf + yb + yl + yr) * 0.12
	_ground_pos.y = lerpf(_ground_pos.y, target_y, clampf(blend_k, 0.0, 1.0))

	# Pitch: +X rotation tilts +Z forward DOWN; if front is HIGHER (yf > yb), pitch must be NEGATIVE!
	var tgt_pitch: float = clampf(-atan2(yf - yb, span_z * 2.0), deg_to_rad(-22.0), deg_to_rad(22.0))
	# Roll: +Z rotation tilts +X (left) UP; if left is HIGHER (yl > yr), roll is POSITIVE!
	var tgt_roll: float = clampf(atan2(yl - yr, span_x * 2.0), deg_to_rad(-18.0), deg_to_rad(18.0))
	_slope_pitch = lerpf(_slope_pitch, tgt_pitch, clampf(blend_k, 0.0, 1.0))
	_slope_roll = lerpf(_slope_roll, tgt_roll, clampf(blend_k, 0.0, 1.0))

	position = Vector3(_ground_pos.x, _ground_pos.y + CHASSIS_CENTER_H * _scale_mul, _ground_pos.z)
	rotation = Vector3(0.0, _yaw, 0.0)
	if _chassis_pivot != null:
		var rumble: float = sin(_elapsed * 11.0 + float(_unit_idx)) * 0.0035 if alive else 0.0
		_chassis_pivot.rotation = Vector3(_slope_pitch + _recoil_pitch + rumble, 0.0, _slope_roll + _recoil_roll)


func _process(delta: float) -> void:
	var dt := minf(delta, 0.05)
	_elapsed += dt

	# Always update flying rockets & dust plumes even if tank just died!
	_update_active_rockets(dt)
	_update_dust_plumes(dt)

	if not alive:
		_process_wreck_state(dt)
		return

	# Decay recoil kick smoothly
	_recoil_pitch = lerpf(_recoil_pitch, 0.0, minf(1.0, dt * 6.5))
	_recoil_roll = lerpf(_recoil_roll, 0.0, minf(1.0, dt * 6.5))

	# 1. Roll smoothly along multi-waypoint patrol circuit ("seine Runden drehen")
	var prev_pos := _ground_pos
	var yaw_rate_cur: float = 0.0
	if _waypoints.size() >= 2:
		var target_wp: Vector3 = _waypoints[_wp_idx]
		var to_wp := Vector3(target_wp.x - _ground_pos.x, 0.0, target_wp.z - _ground_pos.z)
		var dist_wp := to_wp.length()
		if dist_wp < 36.0:
			_waypoints_reached += 1
			if _loop_circuit:
				_wp_idx = (_wp_idx + 1) % _waypoints.size()
			else:
				_wp_idx = mini(_wp_idx + 1, _waypoints.size() - 1)
			target_wp = _waypoints[_wp_idx]
			to_wp = Vector3(target_wp.x - _ground_pos.x, 0.0, target_wp.z - _ground_pos.z)
			dist_wp = to_wp.length()

		if dist_wp > 1.0:
			var desired_yaw := atan2(to_wp.x, to_wp.z)
			var yaw_err := wrapf(desired_yaw - _yaw, -PI, PI)
			var step_yaw := clampf(yaw_err, -_turn_rate * dt, _turn_rate * dt)
			_yaw = wrapf(_yaw + step_yaw, -PI, PI)
			yaw_rate_cur = step_yaw / maxf(0.001, dt)
			# Weighty corner slowdown for natural armored vehicle mass
			var turn_slow: float = clampf(1.0 - absf(yaw_err) * 0.28, 0.58, 1.0)
			_cur_speed = lerpf(_cur_speed, _cruise_speed * turn_slow, minf(1.0, dt * 2.5))
	else:
		_cur_speed = lerpf(_cur_speed, _cruise_speed * 0.7, minf(1.0, dt * 2.0))

	var fwd_xz := Vector3(sin(_yaw), 0.0, cos(_yaw))
	var step_dist: float = _cur_speed * dt
	_ground_pos.x += fwd_xz.x * step_dist
	_ground_pos.z += fwd_xz.z * step_dist
	_distance_driven += step_dist
	_conform_to_terrain(minf(1.0, dt * 5.2))
	velocity_world = (_ground_pos - prev_pos) / maxf(0.001, dt)

	# 2. Exact physical 10-wheel rotation (omega = v / R, differential left/right steering!)
	var eff_r: float = maxf(0.5, WHEEL_RADIUS * _scale_mul)
	var half_track: float = 8.95 * _scale_mul
	var v_left: float = _cur_speed - yaw_rate_cur * half_track * 0.45
	var v_right: float = _cur_speed + yaw_rate_cur * half_track * 0.45
	_wheel_angle_l = wrapf(_wheel_angle_l + (v_left / eff_r) * dt, 0.0, TAU)
	_wheel_angle_r = wrapf(_wheel_angle_r + (v_right / eff_r) * dt, 0.0, TAU)
	for wl in _wheels_l:
		if is_instance_valid(wl):
			wl.rotation.x = _wheel_angle_l
	for wr in _wheels_r:
		if is_instance_valid(wr):
			wr.rotation.x = _wheel_angle_r

	# 3. Volumetric Dust / Mud Wheel-Wake Plumes kicked up behind rolling wheels
	_dust_cd -= dt
	if _dust_cd <= 0.0 and _cur_speed > 2.5:
		_dust_cd = 0.24 if _is_mobile else 0.13
		_spawn_wheel_wake_puffs()

	# 4. Blinking Crimson Watchtower Aviation Beacon
	if _beacon_light != null and is_instance_valid(_beacon_light):
		var pulse: float = 0.5 + 0.5 * sin(_elapsed * 5.2 + float(_unit_idx) * 1.3)
		var is_dark: bool = (_theater == "umbara" or _theater == "exegol" or _theater == "kamino")
		_beacon_light.light_energy = (4.0 + 14.0 * pow(pulse, 3.0)) if is_dark else (2.0 + 5.0 * pow(pulse, 3.0))

	# 5. Smoothly articulate dorsal RocketPod_L & RocketPod_R elevation BEFORE launching rockets (zero 1-frame lag!)
	_pod_pitch = lerpf(_pod_pitch, _pod_pitch_target, minf(1.0, dt * 3.8))
	if _rocket_pod_l != null and is_instance_valid(_rocket_pod_l):
		_rocket_pod_l.rotation.x = _pod_pitch
	if _rocket_pod_r != null and is_instance_valid(_rocket_pod_r):
		_rocket_pod_r.rotation.x = _pod_pitch

	# 6. Combat Director: Rocket Barrages (Ground + Skyward AA) & Heavy Laser Turrets!
	if not neutral_observer:
		_process_rocket_barrage_director(dt)
		_process_laser_turrets(dt)

	# Progressive battle-damage smoke when below 55% HP
	if hp < max_hp * 0.55:
		_dmg_smoke_cd -= dt
		if _dmg_smoke_cd <= 0.0:
			_dmg_smoke_cd = 0.35 if hp < max_hp * 0.28 else 0.65
			var smoke_w := to_global(Vector3(_rng.randf_range(-4.0, 4.0), 8.5, _rng.randf_range(-10.0, 6.0)) * _scale_mul)
			_spawn_dust_puff(smoke_w, 4.8 * _scale_mul, Color(0.10, 0.09, 0.09), Color(0.32, 0.18, 0.10), Vector3(0.0, 12.5, 0.0), 1.8)


func _spawn_wheel_wake_puffs() -> void:
	if _chassis_pivot == null:
		return
	var dust_col: Color = Color(0.76, 0.44, 0.25)
	var rim_col: Color = Color(0.94, 0.64, 0.40)
	var op_mul: float = 0.68
	if _theater == "umbara":
		dust_col = Color(0.18, 0.26, 0.38)
		rim_col = Color(0.28, 0.58, 0.72)
		op_mul = 0.46
	elif _theater == "hoth":
		dust_col = Color(0.84, 0.90, 0.96)
		rim_col = Color(0.96, 0.98, 1.0)
		op_mul = 0.54

	var back_dir := -Vector3(sin(_yaw), 0.0, cos(_yaw))
	var side_dir := Vector3(cos(_yaw), 0.0, -sin(_yaw))
	var wheel_zs := [14.0, -2.5, -18.5] if not _is_mobile else [12.0, -18.0]
	var pick_z: float = float(wheel_zs[_rng.randi() % wheel_zs.size()]) * _scale_mul
	for sx: float in [-1.0, 1.0]:
		var local_p := Vector3(sx * 9.3 * _scale_mul, 1.2 * _scale_mul, pick_z)
		var wp := _chassis_pivot.to_global(local_p)
		wp.y = _sample_ground(wp.x, wp.z) + 2.2 * _scale_mul
		var vel: Vector3 = (
			back_dir * (_cur_speed * _rng.randf_range(0.35, 0.68))
			+ side_dir * (sx * _rng.randf_range(3.8, 8.6))
			+ Vector3(0.0, _rng.randf_range(4.4, 8.8), 0.0)
		)
		var r0: float = _rng.randf_range(4.2, 6.2) * _scale_mul if _theater == "geonosis" else _rng.randf_range(3.2, 4.8) * _scale_mul
		_spawn_dust_puff(wp, r0, dust_col, rim_col, vel, _rng.randf_range(1.45, 2.25), op_mul)


func _spawn_dust_puff(world_pos: Vector3, r0: float, col: Color, rim: Color, vel: Vector3, life: float, opacity_max: float = 0.50) -> void:
	if not is_inside_tree():
		return
	var max_puffs: int = 38 if _is_mobile else 90
	if _dust_puffs.size() >= max_puffs:
		return
	var mi := MeshInstance3D.new()
	mi.mesh = _mesh_dust_quad
	var sm := ShaderMaterial.new()
	sm.shader = _sh_dust
	sm.set_shader_parameter("puff_col", col)
	sm.set_shader_parameter("rim_col", rim)
	sm.set_shader_parameter("opacity", opacity_max)
	sm.set_shader_parameter("seed", _rng.randf_range(0.0, 24.0))
	mi.material_override = sm
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.top_level = true
	add_child(mi)
	mi.global_position = world_pos
	mi.scale = Vector3.ONE * r0
	_dust_puffs.append({
		"node": mi,
		"mat": sm,
		"vel": vel,
		"r0": r0,
		"r1": r0 * _rng.randf_range(2.3, 3.4),
		"age": 0.0,
		"life": life,
		"op_max": opacity_max,
	})


func _update_dust_plumes(dt: float) -> void:
	for i in range(_dust_puffs.size() - 1, -1, -1):
		var pd: Dictionary = _dust_puffs[i]
		var pn := pd["node"] as MeshInstance3D
		if pn == null or not is_instance_valid(pn):
			_dust_puffs.remove_at(i)
			continue
		var age: float = float(pd["age"]) + dt
		var life: float = float(pd["life"])
		if age >= life:
			pn.queue_free()
			_dust_puffs.remove_at(i)
			continue
		pd["age"] = age
		var f: float = age / life
		var vel: Vector3 = pd["vel"] as Vector3
		pn.global_position += vel * dt
		vel.x *= exp(-dt * 1.55)
		vel.z *= exp(-dt * 1.55)
		vel.y *= exp(-dt * 0.95)
		pd["vel"] = vel
		var r: float = lerpf(float(pd["r0"]), float(pd["r1"]), pow(f, 0.62))
		pn.scale = Vector3(r, r, r)
		var sm := pd["mat"] as ShaderMaterial
		if sm != null:
			var env: float = sin(clampf(f, 0.0, 1.0) * PI) * (1.0 - f * 0.32)
			sm.set_shader_parameter("opacity", env * float(pd["op_max"]))


# ---------------------------------------------------------------------------
# MASSIVE ROCKET BARRAGE DIRECTOR (Ground Salvos & Skyward Anti-Air Barrages!)
# ---------------------------------------------------------------------------

func _pick_enemy_target(prefer_air: bool, max_range: float) -> Node3D:
	var best: Node3D = null
	var best_score: float = 1.0e20
	for t in _target_pool:
		if not is_instance_valid(t) or t == self:
			continue
		if t.get("alive") != null and not bool(t.get("alive")):
			continue
		var tfac := str(t.get("faction")) if t.get("faction") != null else ""
		if tfac == faction:
			continue
		var d := global_position.distance_to(t.global_position)
		if d > max_range or d < 45.0:
			continue
		var alt: float = t.global_position.y - _sample_ground(t.global_position.x, t.global_position.z)
		var is_air: bool = alt > 48.0
		if prefer_air and not is_air:
			continue
		if (not prefer_air) and is_air:
			continue
		var score := d
		if score < best_score:
			best_score = score
			best = t
	return best


func _choose_ground_impact_zone() -> Vector3:
	# Priority 1: Live hostile ground unit (Umbaran MHC Spider-Tank, CIS Hailfire/Spider/Hardcell!)
	var enemy_gnd := _pick_enemy_target(false, 980.0)
	if enemy_gnd != null:
		return enemy_gnd.global_position + Vector3(_rng.randf_range(-16.0, 16.0), 2.0, _rng.randf_range(-16.0, 16.0))

	# Priority 2: Configured map bombard targets within striking range (120..920m)
	var valid_bts: Array[Vector3] = []
	for bt in _bombard_targets:
		var d := global_position.distance_to(bt)
		if d >= 110.0 and d <= 940.0:
			valid_bts.append(bt)
	if not valid_bts.is_empty():
		var chosen: Vector3 = valid_bts[_rng.randi() % valid_bts.size()]
		return chosen + Vector3(_rng.randf_range(-24.0, 24.0), 0.0, _rng.randf_range(-24.0, 24.0))

	# Priority 3: Dramatic forward/flank battlefield artillery bombardment zone ahead of the rolling tank!
	var fwd := Vector3(sin(_yaw), 0.0, cos(_yaw))
	var right_v := Vector3(-cos(_yaw), 0.0, sin(_yaw))
	var dist_fwd: float = _rng.randf_range(210.0, 440.0)
	var spread_lat: float = _rng.randf_range(-175.0, 175.0)
	var p := _ground_pos + fwd * dist_fwd + right_v * spread_lat
	p.y = _sample_ground(p.x, p.z) + 1.5
	return p


func fire_ground_rocket_salvo(target_pos: Vector3 = Vector3.ZERO, count: int = 8) -> void:
	var aim_center: Vector3 = target_pos if target_pos.length_squared() > 0.1 else _choose_ground_impact_zone()
	var n_rockets: int = clampi(count, 4, 12)
	# Pitch dorsal RocketPods cleanly to ground-barrage firing elevation (~+8 deg extra)
	_pod_pitch_target = deg_to_rad(-6.0)
	for ri in range(n_rockets):
		var spread := Vector3(_rng.randf_range(-34.0, 34.0), 0.0, _rng.randf_range(-34.0, 34.0))
		var pt := aim_center + spread
		pt.y = _sample_ground(pt.x, pt.z) + 1.2
		_queued_rockets.append({
			"delay": float(ri) * 0.13,
			"is_aa": false,
			"pod_side": ri % 2,
			"tube_idx": (ri / 2) % 8,
			"target_pos": pt,
			"homing": null,
		})


func fire_aa_rocket_salvo(count: int = 5) -> void:
	var n_rockets: int = clampi(count, 3, 8)
	var air_tgt := _pick_enemy_target(true, 1150.0)
	# Elevate dorsal RocketPod_L & RocketPod_R steeply skyward (+34 deg above resting 24 deg = ~58 deg!)
	_pod_pitch_target = deg_to_rad(-34.0)
	var fwd := Vector3(sin(_yaw), 0.0, cos(_yaw))
	var right_v := Vector3(-cos(_yaw), 0.0, sin(_yaw))
	for ri in range(n_rockets):
		var burst_pos: Vector3
		if air_tgt != null:
			burst_pos = air_tgt.global_position + Vector3(_rng.randf_range(-42.0, 42.0), _rng.randf_range(-18.0, 28.0), _rng.randf_range(-42.0, 42.0))
		else:
			var ang_spread := _rng.randf_range(-0.65, 0.65)
			var dir_xz := (fwd * cos(ang_spread) + right_v * sin(ang_spread)).normalized()
			var horiz := _rng.randf_range(190.0, 420.0)
			var alt := _rng.randf_range(175.0, 340.0)
			burst_pos = _ground_pos + dir_xz * horiz + Vector3(0.0, alt, 0.0)
		_queued_rockets.append({
			"delay": float(ri) * 0.16,
			"is_aa": true,
			"pod_side": ri % 2,
			"tube_idx": (ri / 2) % 8,
			"target_pos": burst_pos,
			"homing": air_tgt,
		})


func _process_rocket_barrage_director(dt: float) -> void:
	# Tick queued ripple-fire rockets
	for i in range(_queued_rockets.size() - 1, -1, -1):
		var q: Dictionary = _queued_rockets[i]
		var rem: float = float(q["delay"]) - dt
		q["delay"] = rem
		if rem <= 0.0:
			_launch_single_rocket(q)
			_queued_rockets.remove_at(i)

	# Return rocket pods smoothly to idle ready elevation when salvo finishes
	if _queued_rockets.is_empty():
		_pod_pitch_target = lerpf(_pod_pitch_target, 0.0, minf(1.0, dt * 1.4))

	# Salvo cadence timer (~4.5 to 6.2 seconds between massive barrages!)
	_salvo_cd -= dt
	if _salvo_cd <= 0.0 and _queued_rockets.is_empty():
		_salvo_counter += 1
		var do_aa: bool = (_salvo_counter % 3 == 0)
		if not do_aa and _salvo_counter % 2 == 0 and _pick_enemy_target(true, 950.0) != null:
			do_aa = true
		if do_aa:
			var aa_cnt: int = _rng.randi_range(4, 6)
			fire_aa_rocket_salvo(aa_cnt)
			_salvo_cd = _rng.randf_range(4.4, 5.8)
		else:
			var g_cnt: int = _rng.randi_range(6, 10)
			fire_ground_rocket_salvo(Vector3.ZERO, g_cnt)
			_salvo_cd = _rng.randf_range(4.6, 6.4)


func _get_rocket_tube_local_muzzle(tube_idx: int) -> Vector3:
	# Exact measured front launch tube centers on havw_a6_juggernaut_aaa.glb (2 rows x 4 cols, 24 deg rest tilt)
	var col_xs := [-0.820, -0.275, 0.275, 0.820]
	var lx: float = float(col_xs[tube_idx % 4])
	var is_upper: bool = ((tube_idx / 4) % 2) == 1
	var ly: float = 2.740 if is_upper else 2.192
	var lz: float = 4.859 if is_upper else 5.104
	return Vector3(lx, ly, lz)


func _get_rocket_tube_world_origin(pod_side: int, tube_idx: int) -> Dictionary:
	var pod_node: Node3D = _rocket_pod_l if pod_side == 0 else _rocket_pod_r
	var local_muzzle := _get_rocket_tube_local_muzzle(tube_idx)
	if pod_node != null and is_instance_valid(pod_node):
		var w_pos := pod_node.to_global(local_muzzle)
		# Exact 24-degree resting tube elevation in RocketPod local space (+Z forward, +Y up)
		var launch_dir := (pod_node.global_transform.basis * Vector3(0.0, sin(deg_to_rad(24.0)), cos(deg_to_rad(24.0)))).normalized()
		return {"pos": w_pos, "dir": launch_dir, "local": local_muzzle, "pod": pod_node}
	var sx: float = 2.68 if pod_side == 0 else -2.68
	var fallback_p := _chassis_pivot.to_global(Vector3(sx + local_muzzle.x, 18.95 + local_muzzle.y, 3.11 + local_muzzle.z) * _scale_mul)
	var fwd := (global_transform.basis * Vector3(0.0, sin(deg_to_rad(24.0)), cos(deg_to_rad(24.0)))).normalized()
	return {"pos": fallback_p, "dir": fwd, "local": local_muzzle, "pod": null}


func get_dorsal_muzzle_world() -> Vector3:
	if _turret_dorsal != null and is_instance_valid(_turret_dorsal):
		return _turret_dorsal.to_global(Vector3(0.0, 2.580, 7.575))
	return _chassis_pivot.to_global(Vector3(0.0, 23.20, 6.34) * _scale_mul)


func get_front_muzzle_world(barrel_idx: int = 0) -> Vector3:
	var offs := [
		Vector3(-0.220, 1.380, 5.490),
		Vector3(0.220, 1.380, 5.490),
		Vector3(-0.220, 0.980, 5.490),
		Vector3(0.220, 0.980, 5.490),
	]
	var loc: Vector3 = offs[posmod(barrel_idx, 4)]
	if _turret_front != null and is_instance_valid(_turret_front):
		return _turret_front.to_global(loc)
	return _chassis_pivot.to_global(Vector3(loc.x, 19.86 + loc.y, 17.47 + loc.z) * _scale_mul)


func get_sponson_muzzle_world(use_left: bool, barrel_idx: int = 0) -> Vector3:
	var sp: Node3D = _sponson_l if use_left else _sponson_r
	var s_sign: float = 1.0 if use_left else -1.0
	var by: float = 0.360 if (barrel_idx % 2 == 0) else -0.360
	var loc := Vector3(s_sign * 1.720, by, 5.040)
	if sp != null and is_instance_valid(sp):
		return sp.to_global(loc)
	return _chassis_pivot.to_global(Vector3(s_sign * 8.57, 17.35 + by, 4.81) * _scale_mul)


func _launch_single_rocket(q: Dictionary) -> void:
	if not is_inside_tree():
		return
	var is_aa: bool = bool(q["is_aa"])
	var pod_side: int = int(q["pod_side"])
	var tube_idx: int = int(q["tube_idx"])
	var tgt_pos: Vector3 = q["target_pos"] as Vector3
	var homing_t: Node3D = q.get("homing", null) as Node3D

	var muzzle := _get_rocket_tube_world_origin(pod_side, tube_idx)
	var origin: Vector3 = muzzle["pos"] as Vector3
	var tube_dir: Vector3 = (muzzle["dir"] as Vector3).normalized()
	var local_muzzle: Vector3 = muzzle["local"] as Vector3
	var pod_node: Node3D = muzzle["pod"] as Node3D

	# Compute initial velocity so rocket blasts straight out of its open launch tube, then curves cleanly onto target!
	var to_tgt := tgt_pos - origin
	var horiz_d := Vector2(to_tgt.x, to_tgt.z).length()
	var spd: float = _rng.randf_range(165.0, 210.0) if is_aa else _rng.randf_range(135.0, 168.0)
	var grav: float = 16.0 if is_aa else 46.0
	var flight_t: float = clampf(to_tgt.length() / maxf(40.0, spd), 1.15, 3.6 if is_aa else 3.2)

	var vel: Vector3
	var target_vel: Vector3
	if is_aa:
		# Launch straight out along the elevated AA tube axis, then steer boldly into skyward AA arc!
		var launch_dir := (to_tgt.normalized() + Vector3(_rng.randf_range(-0.14, 0.14), 0.34, _rng.randf_range(-0.14, 0.14))).normalized()
		target_vel = launch_dir * spd
		vel = tube_dir * (spd * 0.92)
	else:
		# Exact ballistic parabola hitting tgt_pos in flight_t seconds, starting cleanly along tube axis!
		var vx: float = to_tgt.x / flight_t
		var vz: float = to_tgt.z / flight_t
		var vy: float = (to_tgt.y + 0.5 * grav * flight_t * flight_t) / flight_t
		vy = maxf(vy, clampf(horiz_d * 0.24, 34.0, 92.0))
		target_vel = Vector3(vx, vy, vz)
		vel = tube_dir * maxf(85.0, target_vel.length() * 0.78)
		flight_t = clampf(flight_t * 1.18, 1.4, 4.2)

	# Build blazing rocket visual node emerging directly from the open launch tube mouth!
	var holder := Node3D.new()
	holder.top_level = true
	add_child(holder)
	holder.global_position = origin + tube_dir * 0.65
	var ref_up := Vector3.UP if absf(tube_dir.y) < 0.96 else Vector3.RIGHT
	holder.look_at(holder.global_position + tube_dir, ref_up)

	var body_mi := MeshInstance3D.new()
	body_mi.mesh = _mesh_rocket_body
	body_mi.rotation_degrees.x = 90.0
	body_mi.material_override = _mat_rocket_body
	body_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(body_mi)

	var core_mi := MeshInstance3D.new()
	core_mi.mesh = _mesh_rocket_core
	core_mi.position = Vector3(0.0, 0.0, 1.4)
	core_mi.material_override = _mat_rocket_core
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core_mi)

	var flame_mi := MeshInstance3D.new()
	flame_mi.mesh = _mesh_rocket_flame
	flame_mi.rotation_degrees.x = -90.0
	flame_mi.position = Vector3(0.0, 0.0, 4.4)
	flame_mi.material_override = _mat_rocket_core
	flame_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(flame_mi)

	# Curved world-space smoky contrail ribbon (ImmediateMesh, pure spatial shader!)
	var im := ImmediateMesh.new()
	var trail_mi := MeshInstance3D.new()
	trail_mi.top_level = true
	trail_mi.mesh = im
	trail_mi.material_override = _mat_rocket_trail
	trail_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(trail_mi)

	# Launch muzzle flash glued directly to the firing launch tube mouth, recoil kick & backblast smoke puff!
	if _vfx != null and _vfx.has_method("spawn_muzzle_flash"):
		if pod_node != null and is_instance_valid(pod_node):
			_vfx.call("spawn_muzzle_flash", pod_node, local_muzzle, Color(1.0, 0.58, 0.16), 2.3)
		else:
			_vfx.call("spawn_muzzle_flash", null, origin, Color(1.0, 0.58, 0.16), 2.3)
	_spawn_dust_puff(origin - tube_dir * 3.2, 2.6 * _scale_mul, Color(0.55, 0.50, 0.45), Color(1.0, 0.56, 0.18), -tube_dir * 14.0 + Vector3(0.0, 5.0, 0.0), 0.95, 0.62)
	_recoil_pitch = clampf(_recoil_pitch + deg_to_rad(0.42), -0.05, 0.05)
	_recoil_roll = clampf(_recoil_roll + (0.008 if pod_side == 0 else -0.008), -0.04, 0.04)
	_play_3d_sfx(origin, "torpedo", -3.0, 820.0)

	if is_aa:
		_aa_rockets_fired += 1
	else:
		_ground_rockets_fired += 1

	_active_rockets.append({
		"node": holder,
		"trail_mi": trail_mi,
		"trail_im": im,
		"history": [origin],
		"sample_cd": 0.0,
		"puff_cd": 0.0,
		"pos": holder.global_position,
		"vel": vel,
		"target_vel": target_vel,
		"grav": grav,
		"is_aa": is_aa,
		"target_pos": tgt_pos,
		"homing": homing_t,
		"age": 0.0,
		"max_life": flight_t,
		"detonated": false,
		"fade_t": 0.0,
		"weave_seed": _rng.randf_range(0.0, TAU),
	})


func _update_active_rockets(dt: float) -> void:
	var cam := get_viewport().get_camera_3d() if is_inside_tree() else null
	var cam_pos := cam.global_position if cam != null else global_position + Vector3(0.0, 60.0, 120.0)

	for i in range(_active_rockets.size() - 1, -1, -1):
		var r: Dictionary = _active_rockets[i]
		var holder := r["node"] as Node3D
		var trail_mi := r["trail_mi"] as MeshInstance3D
		var im := r["trail_im"] as ImmediateMesh
		var hist: Array = r["history"] as Array

		if bool(r["detonated"]):
			# Linger smoky contrail ribbon briefly for dramatic battlefield silhouette!
			var ft: float = float(r["fade_t"]) + dt
			r["fade_t"] = ft
			if ft >= 0.85 or hist.size() < 2:
				if is_instance_valid(trail_mi):
					trail_mi.queue_free()
				_active_rockets.remove_at(i)
				continue
			if hist.size() > 2 and int(ft * 26.0) != int((ft - dt) * 26.0):
				hist.pop_front()
			_rebuild_rocket_ribbon(im, hist, cam_pos, 1.45 * (1.0 - ft * 0.65))
			continue

		var pos: Vector3 = r["pos"] as Vector3
		var vel: Vector3 = r["vel"] as Vector3
		var is_aa: bool = bool(r["is_aa"])
		var age: float = float(r["age"]) + dt
		var max_life: float = float(r["max_life"])
		r["age"] = age

		# Guidance & ballistic physics (short 0.14s tube-clearance phase before curving cleanly onto target!)
		if age < 0.14:
			var tv: Vector3 = r.get("target_vel", vel) as Vector3
			vel = vel.lerp(tv, minf(1.0, dt * 8.0))
		elif is_aa:
			var tgt_p: Vector3 = r["target_pos"] as Vector3
			var ht: Node3D = r.get("homing", null) as Node3D
			if ht != null and is_instance_valid(ht) and (ht.get("alive") == null or bool(ht.get("alive"))):
				tgt_p = ht.global_position
				r["target_pos"] = tgt_p
			var desired := (tgt_p - pos).normalized()
			var spd := vel.length()
			# Subtle corkscrew smoke weave + strong terminal steering toward target/airburst apex
			var ws: float = float(r["weave_seed"])
			var weave := Vector3(sin(age * 9.0 + ws), cos(age * 7.5 + ws) * 0.4, cos(age * 8.5 - ws)) * 0.06
			vel = (vel.normalized().lerp((desired + weave).normalized(), minf(1.0, dt * 2.6))).normalized() * minf(spd + 22.0 * dt, 240.0)
		else:
			if age < 0.28:
				var tv2: Vector3 = r.get("target_vel", vel) as Vector3
				vel = vel.lerp(tv2, minf(1.0, dt * 11.0))
			vel.y -= float(r["grav"]) * dt
			# Mild corkscrew flutter for authentic Star Wars Clone Wars rocket swarm look!
			var ws2: float = float(r["weave_seed"])
			vel.x += sin(age * 11.0 + ws2) * 8.5 * dt
			vel.z += cos(age * 10.0 - ws2) * 8.5 * dt

		var next_pos := pos + vel * dt
		r["pos"] = next_pos
		r["vel"] = vel

		if is_instance_valid(holder):
			holder.global_position = next_pos
			if vel.length_squared() > 1.0:
				var ref_up := Vector3.UP if absf(vel.normalized().y) < 0.96 else Vector3.RIGHT
				holder.look_at(next_pos + vel.normalized(), ref_up)

		# Append contrail ribbon samples & trailing smoke puffs
		var scd: float = float(r["sample_cd"]) - dt
		if scd <= 0.0:
			r["sample_cd"] = 0.032
			hist.append(next_pos)
			var max_pts: int = 20 if _is_mobile else 34
			if hist.size() > max_pts:
				hist.pop_front()
		else:
			r["sample_cd"] = scd
			if not hist.is_empty():
				hist[hist.size() - 1] = next_pos

		_rebuild_rocket_ribbon(im, hist, cam_pos, 1.35 if is_aa else 1.55)

		var pcd: float = float(r["puff_cd"]) - dt
		if pcd <= 0.0:
			r["puff_cd"] = 0.14 if _is_mobile else 0.085
			_spawn_dust_puff(
				next_pos,
				1.45,
				Color(0.54, 0.52, 0.50),
				Color(0.95, 0.62, 0.30) if age < 0.35 else Color(0.76, 0.75, 0.74),
				Vector3(_rng.randf_range(-2.0, 2.0), _rng.randf_range(1.5, 4.0), _rng.randf_range(-2.0, 2.0)),
				0.78,
				0.42
			)
		else:
			r["puff_cd"] = pcd

		# Check impact / airburst detonation!
		var hit_now: bool = false
		var blast_pos: Vector3 = next_pos
		var gy := _sample_ground(next_pos.x, next_pos.z)
		if (not is_aa) and next_pos.y <= gy + 1.5 and age > 0.25:
			hit_now = true
			blast_pos = Vector3(next_pos.x, gy + 2.0, next_pos.z)
		elif is_aa and (next_pos.distance_to(r["target_pos"] as Vector3) < 22.0 or age >= max_life):
			hit_now = true
			blast_pos = next_pos
		elif age >= max_life + 0.8:
			hit_now = true
			blast_pos = next_pos

		# Check direct hit against enemy targets in _target_pool
		if not hit_now and age > 0.22:
			for t in _target_pool:
				if not is_instance_valid(t) or t == self:
					continue
				if t.get("alive") != null and not bool(t.get("alive")):
					continue
				if str(t.get("faction")) == faction:
					continue
				var hrad: float = float(t.get("hit_radius")) if t.get("hit_radius") != null else 12.0
				if next_pos.distance_to(t.global_position) <= hrad + 4.5:
					hit_now = true
					blast_pos = next_pos
					break

		if hit_now:
			_detonate_rocket(r, blast_pos)


func _rebuild_rocket_ribbon(im: ImmediateMesh, hist: Array, cam_pos: Vector3, base_width: float) -> void:
	im.clear_surfaces()
	var n: int = hist.size()
	if n < 2:
		return
	im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
	for idx in range(n):
		var p: Vector3 = hist[idx] as Vector3
		var prev_p: Vector3 = hist[maxi(0, idx - 1)] as Vector3
		var next_p: Vector3 = hist[mini(n - 1, idx + 1)] as Vector3
		var tang := (next_p - prev_p).normalized()
		if tang.length_squared() < 0.001:
			tang = Vector3.UP
		var to_cam := (cam_pos - p).normalized()
		var side := tang.cross(to_cam)
		if side.length_squared() < 0.001:
			side = Vector3.RIGHT
		else:
			side = side.normalized()
		# u_along = 0.0 at fiery warhead head (idx = n-1), 1.0 at dissipating smoke tail (idx = 0)
		var u_along: float = 1.0 - (float(idx) / float(n - 1))
		var w: float = base_width * (0.45 + 1.15 * u_along)
		im.surface_set_uv(Vector2(0.0, u_along))
		im.surface_add_vertex(p - side * w)
		im.surface_set_uv(Vector2(1.0, u_along))
		im.surface_add_vertex(p + side * w)
	im.surface_end()


func _detonate_rocket(r: Dictionary, blast_pos: Vector3) -> void:
	r["detonated"] = true
	r["fade_t"] = 0.0
	var holder := r["node"] as Node3D
	if is_instance_valid(holder):
		holder.queue_free()
	r["node"] = null

	var is_aa: bool = bool(r["is_aa"])
	_rocket_explosions_spawned += 1

	# Massive fiery explosion + shockwave ring + blast light via SpaceVFX!
	if _vfx != null and _vfx.has_method("spawn_explosion"):
		var escale: float = _rng.randf_range(3.6, 4.9) if is_aa else _rng.randf_range(4.4, 5.9)
		var ecol: Color = Color(1.0, 0.62, 0.18) if is_aa else Color(1.0, 0.50, 0.12)
		_vfx.call("spawn_explosion", blast_pos, escale, ecol, true)
	else:
		_play_3d_explosion(blast_pos, not is_aa, -2.5)

	# Kick up dramatic ground debris smoke OR dark high-altitude AA flak cloud!
	if is_aa:
		for fi in range(3):
			var off := Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(-4.0, 5.0), _rng.randf_range(-6.0, 6.0))
			_spawn_dust_puff(blast_pos + off, _rng.randf_range(5.5, 8.5), Color(0.08, 0.07, 0.07), Color(0.95, 0.42, 0.12), off * 1.4 + Vector3(0.0, 3.0, 0.0), 1.65, 0.72)
	else:
		var g_col: Color = Color(0.16, 0.22, 0.30) if _theater == "umbara" else Color(0.68, 0.38, 0.22)
		for gi in range(3):
			var ang := float(gi) * (TAU / 3.0) + _rng.randf_range(-0.4, 0.4)
			var vel := Vector3(cos(ang) * 18.0, _rng.randf_range(12.0, 24.0), sin(ang) * 18.0)
			_spawn_dust_puff(blast_pos + Vector3(cos(ang) * 4.0, 2.0, sin(ang) * 4.0), _rng.randf_range(5.2, 8.0), g_col, Color(1.0, 0.48, 0.14), vel, 1.55, 0.68)

	# Deal real AOE blast damage to nearby hostile targets!
	var aoe_rad: float = 34.0 if is_aa else 32.0
	var aoe_dmg: float = 42.0 if is_aa else 55.0
	for t in _target_pool:
		if not is_instance_valid(t) or t == self:
			continue
		if t.get("alive") != null and not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == faction:
			continue
		var hrad: float = float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0
		var dist := blast_pos.distance_to(t.global_position)
		if dist <= aoe_rad + hrad and t.has_method("apply_hit"):
			var falloff: float = clampf(1.0 - dist / maxf(1.0, aoe_rad + hrad), 0.25, 1.0)
			t.call("apply_hit", aoe_dmg * falloff, false)


# ---------------------------------------------------------------------------
# CONTINUOUS HEAVY LASER TURRET FIRE (Dorsal, Front Dome, Side Sponsons)
# ---------------------------------------------------------------------------

func _process_laser_turrets(dt: float) -> void:
	# 1. Dorsal Heavy Anti-Armor / AA Laser Turret (360 deg tracking!)
	var dorsal_tgt := _pick_enemy_target(true, 1050.0)
	if dorsal_tgt == null:
		dorsal_tgt = _pick_enemy_target(false, 950.0)

	var desired_dorsal_yaw: float = sin(_elapsed * 0.48 + float(_unit_idx)) * 1.15
	if dorsal_tgt != null:
		var loc_t := _chassis_pivot.to_local(dorsal_tgt.global_position)
		if _turret_dorsal != null and is_instance_valid(_turret_dorsal):
			loc_t -= _chassis_pivot.to_local(_turret_dorsal.global_position)
		desired_dorsal_yaw = atan2(loc_t.x, loc_t.z)
	_dorsal_yaw = lerp_angle(_dorsal_yaw, desired_dorsal_yaw, minf(1.0, dt * 2.8))
	if _turret_dorsal != null and is_instance_valid(_turret_dorsal):
		_turret_dorsal.rotation.y = _dorsal_yaw

	_laser_dorsal_cd -= dt
	if _laser_dorsal_cd <= 0.0:
		_laser_dorsal_cd = _rng.randf_range(0.85, 1.45)
		_fire_dorsal_laser(dorsal_tgt)

	# 2. Forward Bridge Rotary / Twin Blaster Dome (tracks +/- 75 deg forward!)
	var front_tgt := _pick_enemy_target(false, 880.0)
	var desired_front_yaw: float = sin(_elapsed * 0.65 + 1.2 + float(_unit_idx)) * 0.55
	if front_tgt != null:
		var loc_f := _chassis_pivot.to_local(front_tgt.global_position)
		if _turret_front != null and is_instance_valid(_turret_front):
			loc_f -= _chassis_pivot.to_local(_turret_front.global_position)
		if loc_f.z > 6.0:
			desired_front_yaw = clampf(atan2(loc_f.x, loc_f.z), deg_to_rad(-72.0), deg_to_rad(72.0))
	_front_yaw = lerp_angle(_front_yaw, desired_front_yaw, minf(1.0, dt * 3.4))
	if _turret_front != null and is_instance_valid(_turret_front):
		_turret_front.rotation.y = _front_yaw

	_laser_front_cd -= dt
	if _laser_front_cd <= 0.0:
		_laser_front_cd = _rng.randf_range(0.68, 1.18)
		_fire_front_blaster(front_tgt)

	# 3. Circular Side Sponson Blaster Pods (Sponson_L, Sponson_R)
	_sponson_l_pitch = lerpf(_sponson_l_pitch, sin(_elapsed * 0.9) * 0.16, minf(1.0, dt * 3.0))
	_sponson_r_pitch = lerpf(_sponson_r_pitch, -sin(_elapsed * 0.85) * 0.16, minf(1.0, dt * 3.0))
	if _sponson_l != null and is_instance_valid(_sponson_l):
		_sponson_l.rotation.x = _sponson_l_pitch
	if _sponson_r != null and is_instance_valid(_sponson_r):
		_sponson_r.rotation.x = _sponson_r_pitch

	_laser_sponson_cd -= dt
	if _laser_sponson_cd <= 0.0:
		_laser_sponson_cd = _rng.randf_range(0.95, 1.65)
		_sponson_toggle = not _sponson_toggle
		_fire_sponson_laser(_sponson_toggle)


func _fire_dorsal_laser(target: Node3D) -> void:
	if _vfx == null or not _vfx.has_method("fire_bolt"):
		return
	var local_tip := Vector3(0.0, 2.580, 7.575)
	var origin := get_dorsal_muzzle_world()
	var barrel_fwd: Vector3
	var aim_dir: Vector3
	if _turret_dorsal != null and is_instance_valid(_turret_dorsal):
		barrel_fwd = (_turret_dorsal.global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
		aim_dir = (_turret_dorsal.global_transform.basis * Vector3(0.0, 0.14, 0.99)).normalized()
	else:
		barrel_fwd = (global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
		aim_dir = (global_transform.basis * Vector3(0.0, 0.14, 0.99)).normalized()

	if target != null and is_instance_valid(target):
		var to_t := (target.global_position + Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(-4.0, 4.0), _rng.randf_range(-6.0, 6.0)) - origin).normalized()
		if to_t.dot(barrel_fwd) > 0.78:
			aim_dir = to_t
	else:
		aim_dir = (aim_dir + Vector3(_rng.randf_range(-0.10, 0.10), _rng.randf_range(0.04, 0.24), _rng.randf_range(-0.10, 0.10))).normalized()

	var bolt_col := Color(0.24, 0.68, 1.0)
	_vfx.call("fire_bolt", origin, aim_dir, 660.0, bolt_col, 1.55, 1.18, faction, 26.0, false, null, self)
	if _vfx.has_method("spawn_muzzle_flash"):
		if _turret_dorsal != null and is_instance_valid(_turret_dorsal):
			_vfx.call("spawn_muzzle_flash", _turret_dorsal, local_tip, bolt_col, 2.1)
		else:
			_vfx.call("spawn_muzzle_flash", null, origin, bolt_col, 2.1)
	_play_3d_laser(origin, bolt_col, -6.5)
	_laser_shots_fired += 1


func _fire_front_blaster(target: Node3D) -> void:
	if _vfx == null or not _vfx.has_method("fire_bolt"):
		return
	var bolt_col := Color(0.26, 0.74, 1.0)
	# Cycle upper pair (0,1) and lower pair (2,3) across the exact 4 rotary barrels!
	var pair_base := (_front_barrel_toggle % 2) * 2
	_front_barrel_toggle = (_front_barrel_toggle + 1) % 2
	var rotary_tips := [
		Vector3(-0.220, 1.380, 5.490),
		Vector3(0.220, 1.380, 5.490),
		Vector3(-0.220, 0.980, 5.490),
		Vector3(0.220, 0.980, 5.490),
	]
	for bi_off in range(2):
		var bidx := pair_base + bi_off
		var local_tip: Vector3 = rotary_tips[bidx]
		var origin := get_front_muzzle_world(bidx)
		var barrel_fwd: Vector3
		var aim_dir: Vector3
		if _turret_front != null and is_instance_valid(_turret_front):
			barrel_fwd = (_turret_front.global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
			aim_dir = (_turret_front.global_transform.basis * Vector3(0.0, -0.04, 1.0)).normalized()
		else:
			barrel_fwd = (global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
			aim_dir = (global_transform.basis * Vector3(0.0, -0.04, 1.0)).normalized()

		if target != null and is_instance_valid(target):
			var to_t := (target.global_position + Vector3(_rng.randf_range(-5.0, 5.0), _rng.randf_range(-2.0, 3.0), _rng.randf_range(-5.0, 5.0)) - origin).normalized()
			if to_t.dot(barrel_fwd) > 0.78:
				aim_dir = to_t
		else:
			aim_dir = (aim_dir + Vector3(_rng.randf_range(-0.08, 0.08), _rng.randf_range(-0.06, 0.06), _rng.randf_range(-0.06, 0.06))).normalized()

		_vfx.call("fire_bolt", origin, aim_dir, 620.0, bolt_col, 1.25, 0.92, faction, 16.0, false, null, self)
		if _vfx.has_method("spawn_muzzle_flash"):
			if _turret_front != null and is_instance_valid(_turret_front):
				_vfx.call("spawn_muzzle_flash", _turret_front, local_tip, bolt_col, 1.35)
			else:
				_vfx.call("spawn_muzzle_flash", null, origin, bolt_col, 1.35)
	_play_3d_laser(global_position, bolt_col, -8.0)
	_laser_shots_fired += 2


func _fire_sponson_laser(use_left: bool) -> void:
	if _vfx == null or not _vfx.has_method("fire_bolt"):
		return
	var sp: Node3D = _sponson_l if use_left else _sponson_r
	var s_sign: float = 1.0 if use_left else -1.0
	var bolt_col := Color(0.24, 0.96, 0.44)
	var bidx := _sponson_barrel_toggle % 2
	_sponson_barrel_toggle = (_sponson_barrel_toggle + 1) % 2
	var by: float = 0.360 if (bidx == 0) else -0.360
	var local_tip := Vector3(s_sign * 1.720, by, 5.040)
	var origin := get_sponson_muzzle_world(use_left, bidx)
	var barrel_fwd: Vector3
	var aim_dir: Vector3
	if sp != null and is_instance_valid(sp):
		barrel_fwd = (sp.global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
		aim_dir = (sp.global_transform.basis * Vector3(s_sign * 0.08, _rng.randf_range(-0.06, 0.10), 0.99)).normalized()
	else:
		barrel_fwd = (global_transform.basis * Vector3(0.0, 0.0, 1.0)).normalized()
		aim_dir = (global_transform.basis * Vector3(s_sign * 0.10, 0.04, 0.99)).normalized()

	var tgt := _pick_enemy_target(false, 820.0)
	if tgt != null:
		var to_t := (tgt.global_position - origin).normalized()
		if to_t.dot(barrel_fwd) > 0.72:
			aim_dir = to_t

	_vfx.call("fire_bolt", origin, aim_dir, 600.0, bolt_col, 1.28, 0.94, faction, 18.0, false, null, self)
	if _vfx.has_method("spawn_muzzle_flash"):
		if sp != null and is_instance_valid(sp):
			_vfx.call("spawn_muzzle_flash", sp, local_tip, bolt_col, 1.35)
		else:
			_vfx.call("spawn_muzzle_flash", null, origin, bolt_col, 1.35)
	_laser_shots_fired += 1


# ---------------------------------------------------------------------------
# DESTRUCTIBLE FORTRESS DAMAGE & BURNING WRECK SEQUENCE
# ---------------------------------------------------------------------------

func apply_hit(dmg: float, from_player: bool = false) -> void:
	apply_hit_at(dmg, from_player, global_position, Vector3.UP)


func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, _hit_normal: Vector3 = Vector3.ZERO) -> void:
	if not alive:
		return
	hp = maxf(0.0, hp - maxf(0.0, dmg))
	_recoil_roll = clampf(_recoil_roll + _rng.randf_range(-0.025, 0.025), -0.06, 0.06)
	if _vfx != null and _vfx.has_method("spawn_explosion") and dmg >= 22.0:
		_vfx.call("spawn_explosion", hit_pos, 1.45, Color(1.0, 0.62, 0.20), false)
	if hp <= 0.0:
		_trigger_destruction(from_player)


func _trigger_destruction(by_player: bool) -> void:
	if not alive:
		return
	alive = false
	_cur_speed = 0.0
	velocity_world = Vector3.ZERO
	_queued_rockets.clear()
	_death_t = 0.0
	_death_blasts_left = 5
	_death_blast_cd = 0.05

	# Extinguish headlights & beacon
	for hn in _headlight_nodes:
		if is_instance_valid(hn):
			hn.visible = false
	if _beacon_light != null and is_instance_valid(_beacon_light):
		_beacon_light.visible = false

	# Initial colossal main reactor & magazine blast
	if _vfx != null and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", global_position + Vector3(0.0, 6.0, 0.0), 7.8, Color(1.0, 0.52, 0.14), true)
	else:
		_play_3d_explosion(global_position, true, 1.5)

	_char_hull_materials()
	emit_signal("destroyed", self, by_player)


func _char_hull_materials() -> void:
	if _hull_charred or _model_root == null:
		return
	_hull_charred = true
	for mi_n in _model_root.find_children("*", "MeshInstance3D", true, false):
		var mi := mi_n as MeshInstance3D
		if mi == null or mi.mesh == null:
			continue
		for si in range(mi.mesh.get_surface_count()):
			var mat := mi.get_active_material(si)
			if mat is StandardMaterial3D:
				var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
				sm.albedo_color = sm.albedo_color * Color(0.24, 0.22, 0.20)
				sm.roughness = 0.94
				sm.emission_enabled = false
				mi.set_surface_override_material(si, sm)


func _process_wreck_state(dt: float) -> void:
	_death_t += dt
	# Heavy listing tilt as hydraulic suspension collapses
	if _chassis_pivot != null:
		var settle := minf(1.0, _death_t * 0.85)
		_chassis_pivot.position.y = lerpf(-CHASSIS_CENTER_H * _scale_mul, -(CHASSIS_CENTER_H + 1.45) * _scale_mul, settle)
		_chassis_pivot.rotation = Vector3(_slope_pitch + deg_to_rad(4.5) * settle, 0.0, _slope_roll + deg_to_rad(9.5) * settle)

	if _death_blasts_left > 0:
		_death_blast_cd -= dt
		if _death_blast_cd <= 0.0:
			_death_blasts_left -= 1
			_death_blast_cd = _rng.randf_range(0.32, 0.62)
			var bp := _chassis_pivot.to_global(Vector3(_rng.randf_range(-7.5, 7.5), _rng.randf_range(9.0, 21.0), _rng.randf_range(-18.0, 18.0)) * _scale_mul)
			if _vfx != null and _vfx.has_method("spawn_explosion"):
				_vfx.call("spawn_explosion", bp, _rng.randf_range(4.2, 6.4), Color(1.0, 0.46, 0.10), true)

	# Persistent smoldering dark smoke & ember plumes rising from charred fortress hulk
	_dmg_smoke_cd -= dt
	if _dmg_smoke_cd <= 0.0:
		_dmg_smoke_cd = 0.42 if _is_mobile else 0.24
		var sp := _chassis_pivot.to_global(Vector3(_rng.randf_range(-5.0, 5.0), 17.5, _rng.randf_range(-12.0, 10.0)) * _scale_mul)
		_spawn_dust_puff(sp, _rng.randf_range(6.5, 10.5) * _scale_mul, Color(0.06, 0.055, 0.055), Color(0.95, 0.36, 0.08), Vector3(_rng.randf_range(-3.0, 3.0), _rng.randf_range(12.0, 19.0), _rng.randf_range(-3.0, 3.0)), 2.8, 0.74)


func get_telemetry() -> Dictionary:
	return {
		"unit_name": unit_name,
		"alive": alive,
		"hp": hp,
		"max_hp": max_hp,
		"position": global_position,
		"ground_pos": _ground_pos,
		"yaw_deg": rad_to_deg(_yaw),
		"speed_mps": _cur_speed,
		"distance_driven_m": _distance_driven,
		"waypoints_reached": _waypoints_reached,
		"wheel_count": _wheels_l.size() + _wheels_r.size(),
		"wheel_angle_l_rad": _wheel_angle_l,
		"wheel_angle_r_rad": _wheel_angle_r,
		"pod_pitch_deg": rad_to_deg(_pod_pitch),
		"dorsal_yaw_deg": rad_to_deg(_dorsal_yaw),
		"front_yaw_deg": rad_to_deg(_front_yaw),
		"ground_rockets_fired": _ground_rockets_fired,
		"aa_rockets_fired": _aa_rockets_fired,
		"laser_shots_fired": _laser_shots_fired,
		"rocket_explosions_spawned": _rocket_explosions_spawned,
		"active_rockets": _active_rockets.size(),
		"dust_puffs": _dust_puffs.size(),
	}
