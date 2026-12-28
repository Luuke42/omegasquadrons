class_name AiSquadronShip
extends Node3D

const WingShearFX := preload("res://scripts/vfx/wing_shear_fx.gd")

# Smart 3D Dogfighting AI starfighter (Order42-inspired pursuit, evade, banking & respawns).
# Respects neutral_observer for Galaxy Explorer mode! Strictly 7-bit ASCII.

signal destroyed(unit: AiSquadronShip, by_player: bool)
signal exited_hyperspace(unit: AiSquadronShip)
signal cinematic_event(kind: String, unit: AiSquadronShip, other: Node3D)

var display_name: String = "Fighter"
var callsign: String = "Wingman"
var ship_id: String = "tie_fighter"
var faction: String = "empire"
var is_bot: bool = true
var hit_radius: float = 9.5
var hp: float = 65.0
var max_hp: float = 65.0
var alive: bool = true
var is_hyperspace_exiting: bool = false
var neutral_observer: bool = false
var custom_flight_controlled: bool = false
var velocity_world: Vector3 = Vector3.ZERO
var kills: int = 0
var deaths: int = 0
var score: int = 0
var ground_height_fn: Callable = Callable()
var tunnel_leash_bypass: bool = false
var corridor_steer_fn: Callable = Callable()
var pillar_bait_tight_ray: bool = false

var _player_target: Node3D = null
var _enemy_pool: Array[Node3D] = []
var _vfx: SpaceVFX
var _model: Node3D = null
var _center: Vector3 = Vector3.ZERO
var _orbit_r: float = 340.0
var _angle: float = 0.0
var _speed: float = 88.0
var _cruise_speed: float = 88.0
var _max_turn_rate: float = 1.20
var _turn_resp: float = 3.10
var _turn_ang_vel: Vector3 = Vector3.ZERO
var _flight_class: String = "fighter"
var _max_bank: float = 0.84
var _evade_style: String = "break_roll"
var _evade_rate_mul: float = 1.12
var _jink_amp: float = 0.24
var _evade_phase: float = 0.0
var _barrel_roll_vis: float = 0.0
var _barrel_roll_dir: float = 1.0
var _burst_left: int = 0
var _burst_cd: float = 0.0
var _burst_shots_cfg: int = 2
var _dmg_smoke_cd: float = 0.0
var _fire_cd: float = 1.2
var _laser_col: Color = Color(0.28, 1.0, 0.32)
var _state: String = "dogfight"
var _state_t: float = 0.0
var _chase_t: float = 0.0
var _evade_dir: Vector3 = Vector3.RIGHT
var _current_target: Node3D = null
var _bank_vis: float = 0.0
var _damage_cooldown: float = 0.0
var _target_pick_t: float = 0.0
var _last_pos: Vector3 = Vector3.ZERO
var _min_y: float = -60.0
var _wing_pivots: Array[Dictionary] = []
var _wings_fold_t: float = 0.0
var _cannon_markers: Array[Marker3D] = []
var _torpedo_markers: Array[Marker3D] = []
var _cannon_i: int = 0
var _extent: float = 10.0
var _crash_fx: StarshipCrashFX = null
var _crash_in_space: bool = false
var _crash_floor_y: float = -135.0
var _crash_is_water: bool = false

# v0.24.3 Curated Hydrogen-Swarm Cinematic AI State
var squad_id: int = -1
var is_squad_leader: bool = false
var _squad_leader: AiSquadronShip = null
var _squad_slot_idx: int = 0
var _squad_offset: Vector3 = Vector3.ZERO
var _friendly_cap: Node3D = null
var _panic_t: float = 0.0
var _tunnel_vision_t: float = 0.0
var _was_chasing_player_t: float = 0.0
var _obs_ray_cd: float = 0.0
var _obs_steer: Vector3 = Vector3.ZERO
var _obs_steer_t: float = 0.0
var _midair_cd: float = 0.0
var _buzz_launch_cd: float = 9.0
var _rescue_phase: String = ""
var _rescue_t: float = 0.0
var _rescue_target: Node3D = null
var _rescue_announced: bool = false
var _rescue_scraped_buzz: bool = false
var _wing_form_active: bool = false
var _wing_form_t: float = 0.0
var _wing_form_slot_offset: Vector3 = Vector3.ZERO
var _wing_form_target: Node3D = null
var _wing_form_is_capital: bool = false
const AI_VS_CAPITAL_DMG_SCALE: float = 0.38
var _wing_form_torp_fired: bool = false
var _wing_form_side: float = 1.0
var _player_engage_shots: int = 0
var _player_engage_reset_t: float = 0.0
var _spinning_out: bool = false
var _spin_t: float = 0.0
var _spin_from_player: bool = false
var _spin_axis: Vector3 = Vector3(0.4, 0.2, 1.0)
var _spin_drift: Vector3 = Vector3.ZERO
var _ai_wing_rip_data: Dictionary = {}
var _ai_wing_rip_stump: Node3D = null
var _ai_wing_rip_age: float = 0.0
var _ai_archetype: String = "standard"
var _ion_disabled_t: float = 0.0
var _ion_from_player: bool = false
var _ion_drift_vel: Vector3 = Vector3.ZERO
var _ion_roll_rate: float = 0.0
var _ion_arc_node: Node3D = null
var _ion_arc_light: OmniLight3D = null
var _ion_fire_cd: float = 4.0
var _has_ion_weapons: bool = false

static var _active_rescuer: AiSquadronShip = null
static var _rescue_global_cd: float = 4.0
static var _midair_global_cd: float = 0.0

var _eng_3d: AudioStreamPlayer3D = null
var _spatial_eng_on: bool = false
var _prev_cam_dist: float = 9999.0
var _prev_closing: bool = false
var _flyby_cd: float = 0.0
var _laser_sfx_cd: float = 0.0

var _hs_exit_t: float = -1.0
var _hs_start_pos: Vector3 = Vector3.ZERO
var _hs_fwd: Vector3 = Vector3.FORWARD
var _hs_flare: Node3D = null
var _hs_flare_mat: ShaderMaterial = null
var _hs_streak_mat: ShaderMaterial = null
var _hs_base_scale: Vector3 = Vector3.ONE
var _hs_done: bool = false

const FIGHTER_ION_STREAK_SCR: GDScript = preload("res://scripts/vfx/fighter_ion_streak.gd")
const CONTRAIL_KNOTS: int = 16
const CONTRAIL_STEP_SEC: float = 0.030

const AI_ENGINE_FLARE_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 eng_col : source_color = vec3(1.0, 0.46, 0.22);
uniform float base_size = 1.2;
uniform float gain = 4.6;

void vertex() {
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	// Compact up close, distance-adaptive pinpoint flare at 120-1600m dogfight range
	float dist_s = clamp(dist * 0.0092, base_size * 0.65, max(base_size * 6.5, 9.2));
	float eff_s = mix(base_size * 0.72, dist_s, smoothstep(45.0, 260.0, dist));
	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	mat4 bm = mat4(
		vec4(right_w * eff_s, 0.0),
		vec4(up_w * eff_s, 0.0),
		vec4(back_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.96) {
		discard;
	}
	float core = exp(-r * r * 20.0);
	float halo = exp(-r * r * 4.4) * 0.62;
	float h_glint = exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 3.2) * 0.42;
	float edge = 1.0 - smoothstep(0.45, 0.95, r);
	float pulse = 0.90 + 0.10 * sin(TIME * 26.0);
	float e = (core * 1.65 + halo + h_glint) * edge * pulse;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(eng_col, vec3(1.0, 0.98, 0.94), clamp(core * 1.05, 0.0, 0.94));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 0.96);
}
"""

const AI_CONTRAIL_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 wake_col : source_color = vec3(0.72, 0.86, 1.0);
uniform vec3 core_col : source_color = vec3(0.92, 0.96, 1.0);
uniform float opacity = 0.34;

varying vec3 v_world_pos;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float u = clamp(UV.x, 0.0, 1.0);
	float v = clamp(abs(UV.y * 2.0 - 1.0), 0.0, 1.0);
	float across = pow(max(0.0, 1.0 - v * v), 1.85);
	float head_in = smoothstep(0.0, 0.09, u);
	float tail_out = pow(max(0.0, 1.0 - u), 2.05);
	float cam_fade = smoothstep(4.0, 14.0, length(v_world_pos - CAMERA_POSITION_WORLD));
	float alpha = opacity * across * head_in * tail_out * cam_fade;
	if (alpha < 0.003) {
		discard;
	}
	vec3 col = mix(wake_col, core_col, clamp(across * (1.0 - u) * 0.72, 0.0, 1.0));
	ALBEDO = col * (1.15 + 0.45 * across * (1.0 - u));
	ALPHA = clamp(alpha, 0.0, 0.65);
}
"""

const AI_HULL_RIM_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 rim_col : source_color = vec3(0.68, 0.78, 0.92);
uniform float rim_power = 3.2;
uniform float near_gain = 0.14;
uniform float far_gain = 0.42;

varying float v_cam_dist;

void vertex() {
	vec3 w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_cam_dist = length(w_pos - CAMERA_POSITION_WORLD);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres = pow(1.0 - ndv, rim_power);
	float dist_k = smoothstep(35.0, 280.0, v_cam_dist);
	float gain = mix(near_gain, far_gain, dist_k);
	float e = fres * gain;
	if (e < 0.004) {
		discard;
	}
	ALBEDO = rim_col * e;
	ALPHA = clamp(e, 0.0, 0.58);
}
"""

var _ion_streak: MeshInstance3D = null
var _eng_flare_mi: MeshInstance3D = null
var _contrail_mi: MeshInstance3D = null
var _contrail_im: ImmediateMesh = null
var _contrail_knots: PackedVector3Array = PackedVector3Array()
var _contrail_active_count: int = 0
var _contrail_sample_acc: float = 0.0
var _contrail_prev_side: Vector3 = Vector3.RIGHT
var _contrail_enabled: bool = false
var _stern_local: Vector3 = Vector3(0.0, 0.0, 4.0)
var _streak_allowed: bool = false
var _cam_dist_sq: float = 99999999.0

static var _active_units: Array[AiSquadronShip] = []
static var _streak_rank_frame: int = -10
static var _ai_eng_flare_shader: Shader = null
static var _ai_contrail_shader: Shader = null
static var _ai_hull_rim_shader: Shader = null
static var _ai_flare_quad: QuadMesh = null
static var _ai_rim_mat_dark: ShaderMaterial = null
static var _ai_rim_mat_std: ShaderMaterial = null

const HS_STARFLASH_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 core_col : source_color = vec3(0.88, 0.96, 1.0);
uniform vec3 halo_col : source_color = vec3(0.28, 0.72, 1.0);
uniform float intensity = 4.5;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float radial = exp(-r * r * 6.5) * (1.0 - smoothstep(0.22, 1.0, r));
	float h_spike = exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 2.4) * (1.0 - smoothstep(0.15, 1.0, abs(p.x)));
	float v_spike = exp(-abs(p.x) * 18.0) * exp(-abs(p.y) * 3.6) * (1.0 - smoothstep(0.15, 1.0, abs(p.y)));
	float core = exp(-r * r * 26.0);
	float w = radial * 0.85 + h_spike * 0.72 + v_spike * 0.36 + core * 1.15;
	vec3 col = mix(halo_col, core_col, clamp(core * 0.85 + radial * 0.35, 0.0, 1.0));
	ALBEDO = col * w * intensity;
	ALPHA = clamp(w, 0.0, 1.0);
}
"""

const HS_STREAK_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 core_col : source_color = vec3(0.88, 0.97, 1.0);
uniform vec3 trail_col : source_color = vec3(0.24, 0.68, 1.0);
uniform float intensity = 3.8;
uniform float streak_len = 24.0;
varying float v_along;

void vertex() {
	v_along = clamp(VERTEX.y / max(streak_len, 0.001) + 0.5, 0.0, 1.0);
}

void fragment() {
	float head_fade = smoothstep(0.0, 0.08, v_along);
	float tail_fade = pow(clamp(1.0 - v_along, 0.0, 1.0), 2.1);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres = pow(ndv, 1.9);
	float w = head_fade * tail_fade * fres;
	vec3 col = mix(trail_col, core_col, clamp(pow(1.0 - v_along, 1.5) * fres * 0.85, 0.0, 1.0));
	ALBEDO = col * w * intensity;
	ALPHA = clamp(w, 0.0, 1.0);
}
"""

func _ready() -> void:
	process_priority = -8
	if not _active_units.has(self):
		_active_units.append(self)

func _exit_tree() -> void:
	var idx: int = _active_units.find(self)
	if idx >= 0:
		_active_units.remove_at(idx)

static func _refresh_streak_budget(cam_pos: Vector3) -> void:
	var cur_frame: int = Engine.get_process_frames()
	if cur_frame - _streak_rank_frame < 4:
		return
	_streak_rank_frame = cur_frame
	var cap: int = 18 if SquadronState.is_mobile_mode() else 36

	# Clean invalid references in-place (zero allocations)
	for i in range(_active_units.size() - 1, -1, -1):
		var u: AiSquadronShip = _active_units[i]
		if u == null or not is_instance_valid(u) or not u.is_inside_tree():
			_active_units.remove_at(i)
			continue
		if u.alive and not u.is_hyperspace_exiting and u.visible:
			u._cam_dist_sq = u.global_position.distance_squared_to(cam_pos)
		else:
			u._cam_dist_sq = 1.0e12
			u._streak_allowed = false

	# In-place insertion sort on small active squadron list (zero heap allocations)
	var cnt: int = _active_units.size()
	for i in range(1, cnt):
		var key_u: AiSquadronShip = _active_units[i]
		var key_d: float = key_u._cam_dist_sq
		var j: int = i - 1
		while j >= 0 and _active_units[j]._cam_dist_sq > key_d:
			_active_units[j + 1] = _active_units[j]
			j -= 1
		_active_units[j + 1] = key_u

	var granted: int = 0
	for i in range(cnt):
		var u2: AiSquadronShip = _active_units[i]
		if u2.alive and not u2.is_hyperspace_exiting and u2.visible and granted < cap:
			u2._streak_allowed = true
			granted += 1
		else:
			u2._streak_allowed = false

func set_crash_fx(cfx: StarshipCrashFX, in_space: bool, floor_y: float, is_water: bool) -> void:
	_crash_fx = cfx
	_crash_in_space = in_space
	_crash_floor_y = floor_y
	_crash_is_water = is_water

static func get_flight_class_profile(p_ship_id: String, spec: Dictionary = {}) -> Dictionary:
	var sl: String = p_ship_id.to_lower()
	var ag: float = float(spec.get("agility", 1.25))
	var cls: String = "fighter"
	if sl in ["lambda", "sentinel_shuttle", "nu_shuttle", "cis_shuttle", "t6_shuttle", "naboo_cruiser"]:
		cls = "shuttle"
	elif sl in ["falcon", "ghost", "ebon_hawk", "yt2400", "razor_crest", "twilight", "moldycrow", "ravenclaw", "vt49"]:
		cls = "hero_freighter"
	elif sl in ["laat", "uwing", "tie_reaper", "vong_gunship"]:
		cls = "gunship"
	elif sl in ["ywing", "btlb_ywing", "tie_bomber", "fo_tie_bomber", "hyena", "sith_bomber"]:
		cls = "bomber"
	elif sl in ["arc170", "bwing", "firespray", "firespray_boba", "gauntlet", "scimitar", "sith_fury", "mist_hunter", "punishing_one", "skipray", "assault_gunboat", "missile_boat"]:
		cls = "heavy_fighter"
	elif sl in ["awing", "rz2_awing", "vwing", "vwing_airspeeder", "delta7", "delta7b", "delta7_plokoon", "n1", "fang_fighter", "ewing", "aurek", "tridroid", "nantex", "tie_interceptor", "tie_interceptor_181", "tie_interceptor_royal", "fo_tie_interceptor", "tie_defender", "tie_avenger", "tie_phantom", "tie_droid", "sith_interceptor", "vong_coralskipper"] or sl.begins_with("eta2"):
		cls = "interceptor"

	match cls:
		"interceptor":
			return {
				"class_id": "interceptor",
				"turn_rate": clampf(1.76 + (ag - 1.45) * 1.10, 1.80, 2.34),
				"turn_resp": 3.80,
				"speed_mul": 0.87,
				"max_bank": 1.05,
				"evade_style": "corkscrew",
				"evade_rate_mul": 1.18,
				"jink_amp": 0.36,
				"burst_shots": 3,
			}
		"fighter":
			return {
				"class_id": "fighter",
				"turn_rate": clampf(1.22 + (ag - 1.35) * 0.78, 1.20, 1.62),
				"turn_resp": 3.10,
				"speed_mul": 0.79,
				"max_bank": 0.84,
				"evade_style": "break_roll",
				"evade_rate_mul": 1.12,
				"jink_amp": 0.24,
				"burst_shots": 3,
			}
		"heavy_fighter":
			return {
				"class_id": "heavy_fighter",
				"turn_rate": clampf(0.84 + (ag - 1.15) * 0.46, 0.80, 1.06),
				"turn_resp": 2.50,
				"speed_mul": 0.73,
				"max_bank": 0.62,
				"evade_style": "weave",
				"evade_rate_mul": 1.06,
				"jink_amp": 0.13,
				"burst_shots": 2,
			}
		"bomber":
			return {
				"class_id": "bomber",
				"turn_rate": clampf(0.66 + (ag - 1.00) * 0.32, 0.62, 0.82),
				"turn_resp": 2.10,
				"speed_mul": 0.67,
				"max_bank": 0.48,
				"evade_style": "weave",
				"evade_rate_mul": 1.04,
				"jink_amp": 0.09,
				"burst_shots": 2,
			}
		"gunship":
			return {
				"class_id": "gunship",
				"turn_rate": clampf(0.54 + (ag - 1.00) * 0.25, 0.50, 0.68),
				"turn_resp": 1.90,
				"speed_mul": 0.64,
				"max_bank": 0.42,
				"evade_style": "wide_arc",
				"evade_rate_mul": 1.01,
				"jink_amp": 0.06,
				"burst_shots": 2,
			}
		"hero_freighter":
			return {
				"class_id": "hero_freighter",
				"turn_rate": clampf(0.53 + (ag - 1.05) * 0.26, 0.49, 0.67),
				"turn_resp": 1.90,
				"speed_mul": 0.65,
				"max_bank": 0.42,
				"evade_style": "wide_arc",
				"evade_rate_mul": 1.02,
				"jink_amp": 0.08,
				"burst_shots": 2,
			}
		_:
			# Heavy imperial/republic shuttles (Lambda, Sentinel, Nu, CIS, T-6): slow stately wide-arc turns!
			return {
				"class_id": "shuttle",
				"turn_rate": clampf(0.34 + (ag - 0.88) * 0.18, 0.31, 0.44),
				"turn_resp": 1.60,
				"speed_mul": 0.56,
				"max_bank": 0.30,
				"evade_style": "wide_arc",
				"evade_rate_mul": 1.00,
				"jink_amp": 0.03,
				"burst_shots": 1,
			}

func setup(p_ship_id: String, p_faction: String, center: Vector3, orbit_r: float, start_angle: float, p_vfx: SpaceVFX) -> void:
	ship_id = p_ship_id
	faction = p_faction
	_center = center
	_orbit_r = orbit_r
	_angle = start_angle
	_vfx = p_vfx
	var spec := ShipCatalog.get_ship(ship_id)
	display_name = str(spec.get("name", ship_id))
	_laser_col = spec["laser"]
	var prof: Dictionary = get_flight_class_profile(ship_id, spec)
	_flight_class = str(prof["class_id"])
	_max_turn_rate = float(prof["turn_rate"])
	_turn_resp = float(prof.get("turn_resp", 3.10))
	_turn_ang_vel = Vector3.ZERO
	_max_bank = float(prof["max_bank"])
	_evade_style = str(prof["evade_style"])
	_evade_rate_mul = float(prof["evade_rate_mul"])
	_jink_amp = float(prof["jink_amp"])
	_burst_shots_cfg = int(prof["burst_shots"])
	_cruise_speed = float(spec.get("speed", 118.0)) * float(prof["speed_mul"]) * randf_range(0.94, 1.06)
	_speed = _cruise_speed
	_evade_phase = randf() * TAU
	_barrel_roll_vis = 0.0
	_burst_left = 0
	_burst_cd = 0.0
	_dmg_smoke_cd = 0.0
	var sl_arch: String = ship_id.to_lower()
	if ("vulture" in sl_arch) or ("tridroid" in sl_arch) or ("hyena" in sl_arch) or ("tie_droid" in sl_arch):
		_ai_archetype = "cis_droid"
	elif ("tie" in sl_arch) or ("fo_tie" in sl_arch):
		_ai_archetype = "imperial_tie"
	elif ("firespray" in sl_arch) or ("scimitar" in sl_arch) or ("mist_hunter" in sl_arch) or ("punishing" in sl_arch):
		_ai_archetype = "bounty_hunter"
	else:
		_ai_archetype = "rebel_republic"
	_has_ion_weapons = sl_arch in ["ywing", "btlb_ywing", "bwing", "hyena", "tie_defender", "skipray", "mist_hunter", "punishing_one", "tie_bomber"]
	_ion_fire_cd = randf_range(3.5, 7.5)
	_buzz_launch_cd = randf_range(7.0, 14.0)
	_obs_ray_cd = randf_range(0.02, 0.12)
	_midair_cd = randf_range(0.08, 0.24)
	max_hp = clampf(float(spec.get("hull", 95.0)) * 0.72, 55.0, 145.0)
	hp = max_hp
	_extent = float(spec["extent"])
	hit_radius = maxf(9.0, _extent * 0.78)
	_model = ShipCatalog.instantiate_glb(str(spec["glb"]), _extent, float(spec.get("rot_y", 180.0)), true, spec)
	add_child(_model)
	_wing_pivots = ShipCatalog.setup_wing_pivots(_model, ship_id, false)
	var m_dict: Dictionary = ShipCatalog.attach_muzzle_markers(_model, _wing_pivots, ship_id, _extent)
	_cannon_markers.clear()
	for cm in m_dict.get("cannons", []):
		_cannon_markers.append(cm as Marker3D)
	_torpedo_markers.clear()
	for tm in m_dict.get("torpedoes", []):
		_torpedo_markers.append(tm as Marker3D)
	_place_start()
	_last_pos = global_position if is_inside_tree() else position
	_fire_cd = randf_range(0.65, 1.55)
	_target_pick_t = randf_range(0.2, 1.2)
	_eng_3d = AudioStreamPlayer3D.new()
	_eng_3d.name = "EngineAudio3D"
	_eng_3d.bus = FlightAudio.get_battle_bus_name()
	_eng_3d.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
	_eng_3d.unit_size = 24.0
	_eng_3d.max_distance = 360.0
	_eng_3d.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_IDLE_STEP
	_eng_3d.volume_db = clampf(-12.5 + FlightAudio.get_engine_gain_db(ship_id), -36.0, -3.0)
	var eng_stream: AudioStream = FlightAudio.get_engine_stream(ship_id)
	if eng_stream != null:
		_eng_3d.stream = eng_stream
	add_child(_eng_3d)
	_eng_3d.finished.connect(_on_eng_3d_finished)
	_setup_ion_streak(spec)
	_enhance_ai_visibility(spec)
	if _vfx != null:
		_vfx.register_target(self)

static func _ensure_ai_visibility_resources() -> void:
	if _ai_eng_flare_shader == null:
		_ai_eng_flare_shader = Shader.new()
		_ai_eng_flare_shader.code = AI_ENGINE_FLARE_SHADER
	if _ai_contrail_shader == null:
		_ai_contrail_shader = Shader.new()
		_ai_contrail_shader.code = AI_CONTRAIL_SHADER
	if _ai_hull_rim_shader == null:
		_ai_hull_rim_shader = Shader.new()
		_ai_hull_rim_shader.code = AI_HULL_RIM_SHADER
	if _ai_flare_quad == null:
		_ai_flare_quad = QuadMesh.new()
		_ai_flare_quad.size = Vector2(1.0, 1.0)
	if _ai_rim_mat_dark == null:
		_ai_rim_mat_dark = ShaderMaterial.new()
		_ai_rim_mat_dark.shader = _ai_hull_rim_shader
		_ai_rim_mat_dark.set_shader_parameter("rim_col", Color(0.68, 0.80, 0.96))
		_ai_rim_mat_dark.set_shader_parameter("rim_power", 2.85)
		_ai_rim_mat_dark.set_shader_parameter("near_gain", 0.18)
		_ai_rim_mat_dark.set_shader_parameter("far_gain", 0.52)
	if _ai_rim_mat_std == null:
		_ai_rim_mat_std = ShaderMaterial.new()
		_ai_rim_mat_std.shader = _ai_hull_rim_shader
		_ai_rim_mat_std.set_shader_parameter("rim_col", Color(0.84, 0.88, 0.94))
		_ai_rim_mat_std.set_shader_parameter("rim_power", 3.4)
		_ai_rim_mat_std.set_shader_parameter("near_gain", 0.10)
		_ai_rim_mat_std.set_shader_parameter("far_gain", 0.34)

func _is_dark_imperial_or_cis_ship(spec: Dictionary) -> bool:
	var sid_l: String = ship_id.to_lower()
	var prof: String = str(spec.get("pbr_profile", "")).to_lower()
	if prof == "anodized":
		return true
	return (
		("tie" in sid_l) or ("vulture" in sid_l) or ("hyena" in sid_l)
		or ("tridroid" in sid_l) or ("scimitar" in sid_l) or ("sith" in sid_l)
		or ("silencer" in sid_l) or ("clawcraft" in sid_l) or ("umbaran" in sid_l)
		or ("xwing_t70" == sid_l) or (faction == "empire")
	)

func _enhance_ai_visibility(spec: Dictionary) -> void:
	_ensure_ai_visibility_resources()
	if _model == null or not is_instance_valid(_model):
		return
	var eng_col: Color = Color(0.38, 0.78, 1.0)
	if spec.has("engine") and spec["engine"] is Color:
		eng_col = spec["engine"] as Color
	elif faction == "alliance":
		eng_col = Color(1.0, 0.42, 0.24)
	var is_dark_hull: bool = _is_dark_imperial_or_cis_ship(spec)
	var rim_mat: ShaderMaterial = _ai_rim_mat_dark if is_dark_hull else _ai_rim_mat_std

	# 1. Boost built-in engine glow nodes + polish dark hulls with specular/rim readability
	var stk: Array[Node] = [_model]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		var nlow: String = cur.name.to_lower()
		var is_eng_node: bool = ("engineglow" in nlow) or ("turbinestator" in nlow)
		if is_eng_node and cur is Node3D and ("engineglow" in nlow):
			(cur as Node3D).scale *= 1.18
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			var in_eng_tree: bool = is_eng_node
			var anc: Node = cur.get_parent()
			while anc != null and anc != _model and not in_eng_tree:
				if "engineglow" in anc.name.to_lower():
					in_eng_tree = true
				anc = anc.get_parent()
			if in_eng_tree:
				if mi.material_override is ShaderMaterial:
					var esm: ShaderMaterial = (mi.material_override as ShaderMaterial).duplicate() as ShaderMaterial
					var g_v: Variant = esm.get_shader_parameter("gain")
					if g_v != null:
						esm.set_shader_parameter("gain", clampf(float(g_v) * 1.75, 4.5, 16.0))
					mi.material_override = esm
				elif mi.material_override is StandardMaterial3D:
					var estd: StandardMaterial3D = (mi.material_override as StandardMaterial3D).duplicate() as StandardMaterial3D
					estd.emission_enabled = true
					estd.emission_energy_multiplier = maxf(estd.emission_energy_multiplier * 1.75, 5.2)
					mi.material_override = estd
			elif mi.mesh != null:
				var skip_rim: bool = false
				for s in range(mi.mesh.get_surface_count()):
					var m: Material = mi.get_active_material(s)
					if m is StandardMaterial3D:
						var sm: StandardMaterial3D = m as StandardMaterial3D
						if sm.blend_mode == BaseMaterial3D.BLEND_MODE_ADD or sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
							skip_rim = true
						elif is_dark_hull and sm.transparency == BaseMaterial3D.TRANSPARENCY_DISABLED:
							var max_c: float = maxf(sm.albedo_color.r, maxf(sm.albedo_color.g, sm.albedo_color.b))
							if max_c < 0.16 or sm.roughness > 0.62:
								var dsm: StandardMaterial3D = sm.duplicate() as StandardMaterial3D
								if max_c < 0.16:
									dsm.albedo_color = dsm.albedo_color.lerp(Color(0.24, 0.27, 0.32), 0.38)
								dsm.metallic = clampf(maxf(dsm.metallic, 0.34), 0.34, 0.82)
								dsm.roughness = clampf(dsm.roughness, 0.24, 0.54)
								mi.set_surface_override_material(s, dsm)
					elif m is ShaderMaterial:
						var sh_m: ShaderMaterial = m as ShaderMaterial
						if "canopy" in sh_m.resource_name.to_lower() or "glass" in sh_m.resource_name.to_lower():
							skip_rim = true
						elif is_dark_hull:
							var at_v: Variant = sh_m.get_shader_parameter("albedo_tint")
							var br_v: Variant = sh_m.get_shader_parameter("base_roughness")
							if at_v is Color or br_v != null:
								var sh_dup: ShaderMaterial = sh_m.duplicate() as ShaderMaterial
								if at_v is Color:
									var ac: Color = at_v as Color
									var mc: float = maxf(ac.r, maxf(ac.g, ac.b))
									if mc < 0.42:
										sh_dup.set_shader_parameter("albedo_tint", ac.lerp(Color(0.62, 0.66, 0.72), 0.32))
								if br_v != null:
									sh_dup.set_shader_parameter("base_roughness", clampf(float(br_v), 0.22, 0.54))
								mi.set_surface_override_material(s, sh_dup)
				if not skip_rim:
					mi.material_overlay = rim_mat
		for ch in cur.get_children():
			stk.append(ch)

	# 2. Distance-adaptive HDR thruster core pinpoint flare (reads clearly at 120-1600m!)
	if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
		_eng_flare_mi.queue_free()
	var flare_mat := ShaderMaterial.new()
	flare_mat.shader = _ai_eng_flare_shader
	flare_mat.set_shader_parameter("eng_col", eng_col)
	flare_mat.set_shader_parameter("base_size", clampf(_extent * 0.22, 1.35, 4.2))
	flare_mat.set_shader_parameter("gain", 5.0)
	_eng_flare_mi = MeshInstance3D.new()
	_eng_flare_mi.name = "AiEngineReadabilityFlare"
	_eng_flare_mi.mesh = _ai_flare_quad
	_eng_flare_mi.position = _stern_local
	_eng_flare_mi.material_override = flare_mat
	_eng_flare_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_model.add_child(_eng_flare_mi)

func _setup_ion_streak(spec: Dictionary) -> void:
	_ensure_ai_visibility_resources()
	if _ion_streak != null and is_instance_valid(_ion_streak):
		_ion_streak.queue_free()
	if _contrail_mi != null and is_instance_valid(_contrail_mi):
		_contrail_mi.queue_free()
	var eng_col: Color = Color(0.38, 0.78, 1.0)
	if spec.has("engine") and spec["engine"] is Color:
		eng_col = spec["engine"] as Color
	elif faction == "alliance":
		eng_col = Color(1.0, 0.42, 0.24)
	var ez_frac: float = float(spec.get("eng_z", 0.42))
	var ey_frac: float = 0.0
	if spec.has("engines3d") and spec["engines3d"] is Array:
		var e3: Array = spec["engines3d"] as Array
		if not e3.is_empty():
			var sum_y: float = 0.0
			var sum_z: float = 0.0
			for pt in e3:
				if pt is Array and (pt as Array).size() >= 3:
					sum_y += float((pt as Array)[1])
					sum_z += float((pt as Array)[2])
			ey_frac = sum_y / float(e3.size())
			ez_frac = sum_z / float(e3.size())
	_stern_local = Vector3(0.0, ey_frac * _extent, ez_frac * _extent)
	_ion_streak = FIGHTER_ION_STREAK_SCR.new() as MeshInstance3D
	_ion_streak.name = "FighterIonStreak"
	add_child(_ion_streak)
	_ion_streak.call("setup", eng_col, 0.58, clampf(_extent / 8.2, 0.95, 1.95))
	var start_w: Vector3 = to_global(_stern_local) if is_inside_tree() else (position + _stern_local)
	_ion_streak.call("reset", start_w)

	# Subtle high-contrast blend_mix vapor contrail (reads cleanly against bright Hoth snow, Bespin clouds & space!)
	_contrail_im = ImmediateMesh.new()
	var c_mat := ShaderMaterial.new()
	c_mat.shader = _ai_contrail_shader
	var wake_tint: Color = eng_col.lerp(Color(0.56, 0.68, 0.82), 0.48) if faction == "empire" else eng_col.lerp(Color(0.84, 0.76, 0.68), 0.42)
	c_mat.set_shader_parameter("wake_col", wake_tint)
	c_mat.set_shader_parameter("core_col", eng_col.lerp(Color(0.96, 0.98, 1.0), 0.58))
	c_mat.set_shader_parameter("opacity", 0.34)
	_contrail_mi = MeshInstance3D.new()
	_contrail_mi.name = "AiContrailRibbon"
	_contrail_mi.top_level = true
	_contrail_mi.mesh = _contrail_im
	_contrail_mi.material_override = c_mat
	_contrail_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_contrail_mi.visible = false
	add_child(_contrail_mi)
	_contrail_knots.resize(CONTRAIL_KNOTS)
	_reset_contrail(start_w)

func _reset_contrail(world_pos: Vector3) -> void:
	if _contrail_knots.size() != CONTRAIL_KNOTS:
		_contrail_knots.resize(CONTRAIL_KNOTS)
	for i in range(CONTRAIL_KNOTS):
		_contrail_knots[i] = world_pos
	_contrail_active_count = 1
	_contrail_sample_acc = 0.0
	if _contrail_im != null:
		_contrail_im.clear_surfaces()
	if _contrail_mi != null and is_instance_valid(_contrail_mi):
		_contrail_mi.visible = false

func _set_contrail_active(active: bool) -> void:
	if _contrail_enabled == active:
		return
	_contrail_enabled = active
	if not active:
		_contrail_active_count = 0
		_contrail_sample_acc = 0.0
		if _contrail_im != null:
			_contrail_im.clear_surfaces()
		if _contrail_mi != null and is_instance_valid(_contrail_mi):
			_contrail_mi.visible = false

func _update_contrail(delta: float, stern_w: Vector3, cam_pos: Vector3) -> void:
	if not _contrail_enabled or _contrail_im == null or _contrail_mi == null or not is_instance_valid(_contrail_mi):
		return
	if _contrail_active_count <= 0:
		_reset_contrail(stern_w)
		return
	if stern_w.distance_squared_to(_contrail_knots[0]) > 85.0 * 85.0:
		_reset_contrail(stern_w)
		return
	_contrail_sample_acc += minf(delta, 0.1)
	while _contrail_sample_acc >= CONTRAIL_STEP_SEC:
		_contrail_sample_acc -= CONTRAIL_STEP_SEC
		for i in range(CONTRAIL_KNOTS - 1, 0, -1):
			_contrail_knots[i] = _contrail_knots[i - 1]
		_contrail_knots[0] = stern_w
		if _contrail_active_count < CONTRAIL_KNOTS:
			_contrail_active_count += 1
	_contrail_knots[0] = stern_w
	if _contrail_active_count < 2:
		if stern_w.distance_squared_to(_contrail_knots[1]) > 0.25:
			_contrail_active_count = 2
		else:
			_contrail_mi.visible = false
			return
	var n: int = _contrail_active_count
	var frac: float = _contrail_sample_acc / CONTRAIL_STEP_SEC
	var denom: float = maxf(1.0, float(n) - 1.05)
	var side: Vector3 = _contrail_prev_side
	var w_mul: float = clampf(_extent / 9.2, 0.82, 1.75)

	_contrail_im.clear_surfaces()
	_contrail_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
	for k in range(n):
		var kp: Vector3 = _contrail_knots[k]
		var prev_i: int = k - 1 if k > 0 else 0
		var next_i: int = k + 1 if k < n - 1 else n - 1
		var tangent: Vector3 = _contrail_knots[prev_i] - _contrail_knots[next_i]
		var to_cam: Vector3 = cam_pos - kp
		var v_dist: float = to_cam.length()
		var cv: Vector3 = tangent.cross(to_cam)
		var cv_len_sq: float = cv.length_squared()
		if cv_len_sq > 0.000001:
			side = cv / sqrt(cv_len_sq)
		var u: float = 0.0 if k == 0 else clampf((float(k) - 1.0 + frac) / denom, 0.0, 1.0)
		var base_hw: float = lerpf(0.68, 0.22, u) * w_mul
		var dist_hw: float = minf(1.95, v_dist * 0.00145) * (1.0 - u * 0.45)
		var hw: float = maxf(base_hw, dist_hw)
		var off: Vector3 = side * hw
		_contrail_im.surface_set_uv(Vector2(u, 0.0))
		_contrail_im.surface_add_vertex(kp - off)
		_contrail_im.surface_set_uv(Vector2(u, 1.0))
		_contrail_im.surface_add_vertex(kp + off)
	_contrail_im.surface_end()
	_contrail_prev_side = side
	_contrail_mi.visible = true

func _update_ion_streak(delta: float, cam_a: Camera3D) -> void:
	if _ion_streak == null or not is_instance_valid(_ion_streak):
		return
	if cam_a == null or not is_instance_valid(cam_a) or not alive or is_hyperspace_exiting or not visible:
		_ion_streak.call("set_streak_active", false)
		_set_contrail_active(false)
		return
	var cam_pos: Vector3 = cam_a.global_position
	_refresh_streak_budget(cam_pos)
	if not _streak_allowed:
		_ion_streak.call("set_streak_active", false)
		_set_contrail_active(false)
		return
	_ion_streak.call("set_streak_active", true)
	_set_contrail_active(true)
	var stern_w: Vector3 = _model.to_global(_stern_local) if (_model != null and is_instance_valid(_model)) else to_global(_stern_local)
	_ion_streak.call("update_streak", delta, stern_w, cam_pos)
	_update_contrail(delta, stern_w, cam_pos)

func _on_eng_3d_finished() -> void:
	if _eng_3d == null or not is_instance_valid(_eng_3d):
		return
	if _spatial_eng_on and alive and not is_hyperspace_exiting and _eng_3d.is_inside_tree() and _eng_3d.stream != null:
		_eng_3d.play()

func set_spatial_engine_active(active: bool) -> void:
	_spatial_eng_on = active
	if _eng_3d == null or not is_instance_valid(_eng_3d):
		return
	if DisplayServer.get_name() == "headless":
		if not active and _eng_3d.playing:
			_eng_3d.stop()
		return
	if active and alive and not is_hyperspace_exiting and _eng_3d.is_inside_tree() and _eng_3d.stream != null:
		if not _eng_3d.playing:
			_eng_3d.play()
	else:
		if _eng_3d.playing:
			_eng_3d.stop()

func is_chasing_player() -> bool:
	return alive and not is_hyperspace_exiting and _state == "chase" and _current_target != null and _current_target == _player_target

func _build_hyperspace_flare() -> Node3D:
	var root: Node3D = Node3D.new()
	root.name = "HyperspaceExitFlare"

	var star_sh: Shader = Shader.new()
	star_sh.code = HS_STARFLASH_SHADER
	_hs_flare_mat = ShaderMaterial.new()
	_hs_flare_mat.shader = star_sh
	_hs_flare_mat.set_shader_parameter("core_col", Color(0.92, 0.98, 1.0))
	_hs_flare_mat.set_shader_parameter("halo_col", Color(0.26, 0.72, 1.0))
	_hs_flare_mat.set_shader_parameter("intensity", 4.2)

	var streak_sh: Shader = Shader.new()
	streak_sh.code = HS_STREAK_SHADER
	_hs_streak_mat = ShaderMaterial.new()
	_hs_streak_mat.shader = streak_sh
	_hs_streak_mat.set_shader_parameter("core_col", Color(0.90, 0.98, 1.0))
	_hs_streak_mat.set_shader_parameter("trail_col", Color(0.22, 0.66, 1.0))
	_hs_streak_mat.set_shader_parameter("intensity", 3.6)

	var burst_sz: float = maxf(6.5, _extent * 1.65)
	var star_angles: Array[Vector3] = [
		Vector3(0.0, 0.0, 0.0),
		Vector3(0.0, 90.0, 0.0),
		Vector3(90.0, 0.0, 0.0),
	]
	for ang_d in star_angles:
		var qm: QuadMesh = QuadMesh.new()
		qm.size = Vector2(burst_sz * 1.45, burst_sz)
		var qmi: MeshInstance3D = MeshInstance3D.new()
		qmi.mesh = qm
		qmi.rotation_degrees = ang_d
		qmi.material_override = _hs_flare_mat
		qmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(qmi)

	var streak: MeshInstance3D = MeshInstance3D.new()
	var sm: CylinderMesh = CylinderMesh.new()
	sm.top_radius = maxf(0.14, _extent * 0.04)
	sm.bottom_radius = maxf(0.95, _extent * 0.24)
	sm.height = maxf(10.0, _extent * 2.4)
	sm.radial_segments = 24
	sm.cap_top = false
	sm.cap_bottom = false
	_hs_streak_mat.set_shader_parameter("streak_len", sm.height)
	streak.mesh = sm
	streak.rotation_degrees.x = 90.0
	streak.position = Vector3(0.0, 0.0, sm.height * 0.48)
	streak.material_override = _hs_streak_mat
	streak.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(streak)

	var core_streak: MeshInstance3D = MeshInstance3D.new()
	var csm: CylinderMesh = CylinderMesh.new()
	csm.top_radius = maxf(0.08, _extent * 0.02)
	csm.bottom_radius = maxf(0.45, _extent * 0.11)
	csm.height = maxf(10.0, _extent * 2.4)
	csm.radial_segments = 24
	csm.cap_top = false
	csm.cap_bottom = false
	core_streak.mesh = csm
	core_streak.rotation_degrees.x = 90.0
	core_streak.position = Vector3(0.0, 0.0, csm.height * 0.46)
	core_streak.material_override = _hs_streak_mat
	core_streak.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(core_streak)
	return root

func jump_to_hyperspace_and_despawn() -> void:
	if is_hyperspace_exiting:
		return
	is_hyperspace_exiting = true
	alive = false
	_state = "hyperspace"
	_chase_t = 0.0
	_hs_done = false
	set_spatial_engine_active(false)
	if _ion_streak != null and is_instance_valid(_ion_streak):
		_ion_streak.call("set_streak_active", false)
	_set_contrail_active(false)
	if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
		_eng_flare_mi.visible = false
	_hs_start_pos = global_position if is_inside_tree() else position
	var raw_fwd: Vector3 = -global_transform.basis.z if is_inside_tree() else Vector3.FORWARD
	if raw_fwd.length_squared() < 0.001:
		raw_fwd = Vector3.FORWARD
	raw_fwd = raw_fwd.normalized()
	raw_fwd.y = clampf(raw_fwd.y, -0.35, 0.35)
	_hs_fwd = raw_fwd.normalized()
	_hs_base_scale = _model.scale if (_model != null and is_instance_valid(_model)) else Vector3.ONE
	if _hs_flare != null and is_instance_valid(_hs_flare):
		_hs_flare.queue_free()
	_hs_flare = _build_hyperspace_flare()
	_hs_flare.position = Vector3(0.0, 0.0, _extent * 0.42)
	_hs_flare.scale = Vector3.ONE * 0.35
	add_child(_hs_flare)
	FlightAudio.play_sfx_3d(_hs_start_pos, "hyperspace", -1.5, 950.0)
	_hs_exit_t = 0.0

func _process_hyperspace_exit(delta: float) -> void:
	if delta <= 0.0 or _hs_done:
		return
	_hs_exit_t += delta
	if _hs_exit_t < 0.32:
		var u0: float = clampf(_hs_exit_t / 0.32, 0.0, 1.0)
		var glide_spd: float = lerpf(_speed, _cruise_speed * 1.15, u0)
		var cur_fwd: Vector3 = (-global_transform.basis.z).slerp(_hs_fwd, clampf(delta * 8.0, 0.0, 1.0)).normalized()
		var nxt_p: Vector3 = global_position + cur_fwd * glide_spd * delta
		var ref_up: Vector3 = Vector3.UP if absf(cur_fwd.y) < 0.96 else Vector3.RIGHT
		if is_inside_tree():
			look_at_from_position(nxt_p, nxt_p + cur_fwd * 40.0, ref_up)
		else:
			position = nxt_p
		velocity_world = cur_fwd * glide_spd
		_bank_vis = lerpf(_bank_vis, 0.0, clampf(delta * 8.0, 0.0, 1.0))
		if _model != null and is_instance_valid(_model):
			_model.rotation.z = _bank_vis
		if _hs_flare != null and is_instance_valid(_hs_flare):
			var pulse: float = lerpf(0.35, 1.35, u0 * u0) * (1.0 + 0.14 * sin(_hs_exit_t * 42.0))
			_hs_flare.scale = Vector3.ONE * pulse
		if _hs_flare_mat != null:
			_hs_flare_mat.set_shader_parameter("intensity", lerpf(2.8, 7.5, u0))
		if _hs_streak_mat != null:
			_hs_streak_mat.set_shader_parameter("intensity", lerpf(1.4, 4.5, u0))
	elif _hs_exit_t < 0.95:
		var u1: float = clampf((_hs_exit_t - 0.32) / 0.63, 0.0, 1.0)
		var accel_spd: float = lerpf(_cruise_speed * 1.15, 2100.0, u1 * u1 * u1)
		var nxt_p2: Vector3 = global_position + _hs_fwd * accel_spd * delta
		var ref_up2: Vector3 = Vector3.UP if absf(_hs_fwd.y) < 0.96 else Vector3.RIGHT
		if is_inside_tree():
			look_at_from_position(nxt_p2, nxt_p2 + _hs_fwd * 40.0, ref_up2)
		else:
			position = nxt_p2
		velocity_world = _hs_fwd * accel_spd
		if _model != null and is_instance_valid(_model):
			var z_mul: float = lerpf(1.0, 16.0, u1 * u1)
			var xy_mul: float = lerpf(1.0, 0.62, u1)
			_model.scale = Vector3(_hs_base_scale.x * xy_mul, _hs_base_scale.y * xy_mul, _hs_base_scale.z * z_mul)
		if _hs_flare != null and is_instance_valid(_hs_flare):
			var xy_f: float = lerpf(1.15, 1.85, u1) * (1.0 - 0.42 * u1)
			var z_f: float = lerpf(1.1, 6.2, u1 * u1)
			_hs_flare.scale = Vector3(xy_f, xy_f, z_f)
		if _hs_flare_mat != null:
			_hs_flare_mat.set_shader_parameter("intensity", lerpf(6.8, 10.5, sin(u1 * PI)))
		if _hs_streak_mat != null:
			_hs_streak_mat.set_shader_parameter("intensity", lerpf(4.2, 7.2, sin(u1 * PI)))
	else:
		_hs_done = true
		visible = false
		velocity_world = Vector3.ZERO
		exited_hyperspace.emit(self)
		queue_free()

func set_enemy_pool(pool: Array[Node3D]) -> void:
	_enemy_pool = pool

func set_squad_role(p_squad_id: int, p_slot: int, p_leader: AiSquadronShip = null) -> void:
	squad_id = p_squad_id
	_squad_slot_idx = p_slot
	is_squad_leader = (p_slot == 0 or p_leader == null)
	_squad_leader = null if is_squad_leader else p_leader
	if p_slot == 1:
		_squad_offset = Vector3(-26.0, 6.0, 24.0)
	elif p_slot == 2:
		_squad_offset = Vector3(26.0, 6.0, 24.0)
	else:
		_squad_offset = Vector3(0.0, -9.0, 32.0)

func set_friendly_capital(cap: Node3D) -> void:
	_friendly_cap = cap

func notify_leader_lost() -> void:
	if not alive or _spinning_out:
		return
	_squad_leader = null
	_panic_t = randf_range(3.0, 4.4)
	_state = "evade"
	_chase_t = 0.0
	_state_t = randf_range(1.6, 2.6)
	var side_s: float = 1.0 if randf() > 0.5 else -1.0
	_barrel_roll_dir = side_s
	_barrel_roll_vis = TAU * side_s
	_evade_dir = (-global_transform.basis.z * 0.45 + global_transform.basis.x * (side_s * 0.78) + Vector3.UP * randf_range(-0.28, 0.48)).normalized()

func get_ai_state() -> String:
	return _state

func is_panicking() -> bool:
	return _panic_t > 0.0

func is_rescuing_player() -> bool:
	return alive and _state == "rescue_player"

func get_player_engage_shots() -> int:
	return _player_engage_shots

func compute_vs_player_shot_dir(muzzle_pos: Vector3, target_pos: Vector3, target_vel: Vector3, bolt_spd: float, shot_index: int, sp_mul: float = 1.0, force_warning_miss: bool = false) -> Vector3:
	var rel_tf: Vector3 = target_pos - muzzle_pos
	var lead_t: float = ShipCatalog.solve_intercept_time(rel_tf, target_vel, bolt_spd, 0.65)
	var lead_pt: Vector3 = target_pos + target_vel * lead_t
	var to_lead: Vector3 = (lead_pt - muzzle_pos).normalized()
	var ref_up: Vector3 = Vector3.UP if absf(to_lead.y) < 0.92 else Vector3.RIGHT
	var right_v: Vector3 = to_lead.cross(ref_up).normalized()
	var up_v: Vector3 = right_v.cross(to_lead).normalized()
	# First 4 shots of every pursuit/engagement ALWAYS visibly streak past the player's canopy/wings as warning shots;
	# afterwards ~62% of shots remain thrilling visible near-misses so you always notice & can evade a pursuer!
	var do_near_miss: bool = force_warning_miss or (shot_index <= 4) or (randf() < 0.62)
	if do_near_miss:
		var side_s: float = 1.0 if ((shot_index % 2) == 0) else -1.0
		var lat_m: float = randf_range(10.0, 17.5) if shot_index <= 4 else randf_range(8.5, 16.0)
		var vert_m: float = randf_range(-2.5, 9.5)
		var miss_pt: Vector3 = lead_pt + right_v * (lat_m * side_s) + up_v * vert_m
		return (miss_pt - muzzle_pos).normalized()
	var spread: Vector3 = Vector3(randf_range(-0.048, 0.048), randf_range(-0.036, 0.036), randf_range(-0.048, 0.048)) * sp_mul
	return (to_lead + spread).normalized()

func is_in_player_formation() -> bool:
	return alive and _wing_form_active and _state == "wingman_form"

func assign_player_formation(slot_offset: Vector3, target_node: Node3D, duration: float, is_capital_run: bool = false, break_side: float = 1.0) -> void:
	if not alive or _spinning_out or _ion_disabled_t > 0.0 or custom_flight_controlled:
		return
	if _active_rescuer == self:
		_active_rescuer = null
	_wing_form_active = true
	_wing_form_t = maxf(2.5, duration)
	_wing_form_slot_offset = slot_offset
	_wing_form_target = target_node
	_wing_form_is_capital = is_capital_run
	_wing_form_torp_fired = false
	_wing_form_side = 1.0 if break_side >= 0.0 else -1.0
	_state = "wingman_form"
	_chase_t = 0.0
	_panic_t = 0.0
	if target_node != null and is_instance_valid(target_node):
		_current_target = target_node

func update_player_formation_target(target_node: Node3D, is_capital_run: bool = false) -> void:
	if not _wing_form_active:
		return
	_wing_form_target = target_node
	_wing_form_is_capital = is_capital_run
	if target_node != null and is_instance_valid(target_node):
		_current_target = target_node

func release_player_formation(peel_off: bool = true) -> void:
	var was_active: bool = _wing_form_active
	_wing_form_active = false
	_wing_form_t = 0.0
	_wing_form_target = null
	_wing_form_is_capital = false
	_wing_form_torp_fired = false
	_player_engage_shots = 0
	_player_engage_reset_t = 0.0
	if was_active and _state == "wingman_form":
		if peel_off and alive and not _spinning_out and _ion_disabled_t <= 0.0:
			_state = "evade"
			_state_t = randf_range(1.6, 2.4)
			_barrel_roll_dir = _wing_form_side
			_barrel_roll_vis = TAU * _wing_form_side
			_evade_dir = (-global_transform.basis.z * 0.46 + global_transform.basis.x * (_wing_form_side * 0.78) + Vector3.UP * randf_range(0.30, 0.56)).normalized()
		else:
			_state = "dogfight"

func is_spinning_out() -> bool:
	return alive and _spinning_out

func is_ion_disabled() -> bool:
	return alive and _ion_disabled_t > 0.0

func _clear_ion_disable_fx() -> void:
	if _ion_arc_node != null and is_instance_valid(_ion_arc_node):
		_ion_arc_node.queue_free()
	_ion_arc_node = null
	_ion_arc_light = null

func _build_ion_arc_cage() -> Node3D:
	var grp := Node3D.new()
	grp.name = "IonDisableArcCage"
	var arc_mat := StandardMaterial3D.new()
	arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	arc_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	arc_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	arc_mat.albedo_color = Color(0.42, 0.90, 1.0, 0.94)
	arc_mat.emission_enabled = true
	arc_mat.emission = Color(0.24, 0.82, 1.0)
	arc_mat.emission_energy_multiplier = 7.2
	var core_mat := StandardMaterial3D.new()
	core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	core_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	core_mat.albedo_color = Color(0.88, 0.98, 1.0, 0.88)
	core_mat.emission_enabled = true
	core_mat.emission = Color(0.70, 0.95, 1.0)
	core_mat.emission_energy_multiplier = 8.0
	var r: float = maxf(2.2, _extent * 0.42)
	for i in range(10):
		var bolt := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(r * 0.055, r * (1.25 + float(i % 3) * 0.45), r * 0.055)
		bolt.mesh = bm
		var ang_a: float = float(i) * TAU / 10.0
		bolt.position = Vector3(cos(ang_a) * r * 0.48, sin(ang_a * 2.0) * r * 0.25, sin(ang_a) * r * 0.48)
		bolt.rotation_degrees = Vector3(float(i) * 41.0 - 55.0, float(i) * 67.0, float(i) * 33.0 + 18.0)
		bolt.material_override = core_mat if (i % 3 == 0) else arc_mat
		bolt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		grp.add_child(bolt)
	var ring := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = r * 0.84
	tm.outer_radius = r * 0.92
	tm.rings = 20
	tm.ring_segments = 8
	ring.mesh = tm
	ring.material_override = arc_mat
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	grp.add_child(ring)
	var ol := OmniLight3D.new()
	ol.light_color = Color(0.28, 0.86, 1.0)
	ol.light_energy = 3.8
	ol.omni_range = maxf(18.0, _extent * 2.6)
	ol.shadow_enabled = false
	ol.light_volumetric_fog_energy = 0.0
	grp.add_child(ol)
	_ion_arc_light = ol
	return grp

func apply_ion_disable(duration: float = 4.4, from_player: bool = false) -> void:
	if not alive or is_hyperspace_exiting or _spinning_out:
		return
	var was_disabled: bool = (_ion_disabled_t > 0.0)
	_ion_disabled_t = maxf(_ion_disabled_t, duration)
	_ion_from_player = _ion_from_player or from_player
	_state = "ion_disabled"
	_chase_t = 0.0
	_burst_left = 0
	_player_engage_shots = 0
	_player_engage_reset_t = 0.0
	_wing_form_active = false
	_wing_form_t = 0.0
	_wing_form_target = null
	if _active_rescuer == self:
		_active_rescuer = null
	if not was_disabled:
		var base_dir: Vector3 = velocity_world.normalized() if velocity_world.length_squared() > 1.0 else (-global_transform.basis.z)
		_ion_drift_vel = base_dir * maxf(54.0, _speed * 0.84)
		_ion_roll_rate = randf_range(1.75, 2.95) * (1.0 if randf() > 0.5 else -1.0)
		# Kill thrusters & audio visibly so the ship goes cold and dark in space!
		if _ion_streak != null and is_instance_valid(_ion_streak):
			_ion_streak.call("set_streak_active", false)
		_set_contrail_active(false)
		if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
			_eng_flare_mi.visible = false
		if _eng_3d != null and is_instance_valid(_eng_3d) and _eng_3d.playing:
			_eng_3d.stop()
		_clear_ion_disable_fx()
		_ion_arc_node = _build_ion_arc_cage()
		add_child(_ion_arc_node)
		cinematic_event.emit("ion_disabled", self, null)

func _process_ion_disabled(delta: float) -> void:
	_ion_disabled_t -= delta
	var cur_pos: Vector3 = global_position
	# Gentle momentum decay + subtle gravity droop on planetary maps
	_ion_drift_vel *= exp(-0.18 * delta)
	if ground_height_fn.is_valid():
		_ion_drift_vel.y -= 9.5 * delta
	var nxt_pos: Vector3 = cur_pos + _ion_drift_vel * delta
	global_position = nxt_pos
	# Helpless belly-roll & subtle pitch tumble while engines are dead!
	rotate_object_local(Vector3.FORWARD, _ion_roll_rate * delta)
	rotate_object_local(Vector3.RIGHT, 0.34 * sin(_ion_disabled_t * 2.1) * delta)
	velocity_world = _ion_drift_vel
	_last_pos = nxt_pos
	if _ion_arc_node != null and is_instance_valid(_ion_arc_node):
		var flicker: float = 0.78 + 0.42 * absf(sin(_ion_disabled_t * 34.0))
		_ion_arc_node.scale = Vector3.ONE * flicker
		_ion_arc_node.rotation = Vector3(_ion_disabled_t * 7.5, _ion_disabled_t * 11.2, -_ion_disabled_t * 6.4)
		if _ion_arc_light != null and is_instance_valid(_ion_arc_light):
			_ion_arc_light.light_energy = 1.6 + 3.4 * absf(sin(_ion_disabled_t * 42.0))
	# Drifting Hulk Collision Hazard: check solid obstacles, terrain, AND trailing squadmates!
	var drift_dir: Vector3 = _ion_drift_vel.normalized() if _ion_drift_vel.length_squared() > 1.0 else (-global_transform.basis.z)
	if _check_obstacle_avoid_or_crash(nxt_pos, drift_dir, delta):
		return
	for other in _active_units:
		if other == null or not is_instance_valid(other) or other == self or not other.alive or other.is_hyperspace_exiting:
			continue
		if other.faction != faction:
			continue
		var col_d: float = (hit_radius + other.hit_radius) * 0.92
		if nxt_pos.distance_squared_to(other.global_position) <= col_d * col_d:
			if _vfx != null:
				_vfx.spawn_explosion((nxt_pos + other.global_position) * 0.5, 2.8, Color(0.32, 0.88, 1.0), _ion_from_player)
			cinematic_event.emit("ion_hulk_collision", self, other)
			other._begin_death_spin(_ion_from_player)
			_force_kill_now(_ion_from_player)
			return
	var flr_y: float = _min_y + 12.0
	if ground_height_fn.is_valid():
		flr_y = maxf(flr_y, float(ground_height_fn.call(nxt_pos.x, nxt_pos.z)) + 6.0)
	if nxt_pos.y <= flr_y:
		_force_kill_now(_ion_from_player)
		return
	if _ion_disabled_t <= 0.0:
		# Emergency thrusters sputter back online!
		_ion_disabled_t = 0.0
		_clear_ion_disable_fx()
		if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
			_eng_flare_mi.visible = true
		if _spatial_eng_on:
			set_spatial_engine_active(true)
		_state = "evade"
		_state_t = 2.2
		_speed = _cruise_speed * 0.76
		_turn_ang_vel = Vector3.ZERO
		var rec_dir: Vector3 = drift_dir
		if absf(rec_dir.y) > 0.92:
			rec_dir = Vector3.FORWARD
		look_at_from_position(nxt_pos, nxt_pos + rec_dir * 40.0, Vector3.UP)
		_evade_dir = (-global_transform.basis.z * 0.55 + global_transform.basis.x * (0.72 if randf() > 0.5 else -0.72) + Vector3.UP * 0.28).normalized()

func _count_player_chasers() -> int:
	var n: int = 0
	for u in _active_units:
		if u != null and is_instance_valid(u) and u.alive and u.is_chasing_player():
			n += 1
	return n

func _find_player_chaser() -> AiSquadronShip:
	var best: AiSquadronShip = null
	var best_d: float = 99999.0
	if _player_target == null or not is_instance_valid(_player_target):
		return null
	var ppos: Vector3 = _player_target.global_position
	for u in _active_units:
		if u != null and is_instance_valid(u) and u.alive and u.faction != faction and u.is_chasing_player():
			var d: float = u.global_position.distance_to(ppos)
			if d < best_d:
				best_d = d
				best = u
	return best

func _clear_ai_wing_rip() -> void:
	if not _ai_wing_rip_data.is_empty():
		WingShearFX.restore_model(_ai_wing_rip_data)
		_ai_wing_rip_data = {}
	if _ai_wing_rip_stump != null and is_instance_valid(_ai_wing_rip_stump):
		if _ai_wing_rip_stump.get_parent() != null:
			_ai_wing_rip_stump.get_parent().remove_child(_ai_wing_rip_stump)
		_ai_wing_rip_stump.queue_free()
	_ai_wing_rip_stump = null
	_ai_wing_rip_age = 0.0

func _force_kill_now(from_player: bool) -> void:
	if not alive:
		return
	alive = false
	_spinning_out = false
	_clear_ai_wing_rip()
	_ion_disabled_t = 0.0
	_clear_ion_disable_fx()
	_wing_form_active = false
	_wing_form_t = 0.0
	_wing_form_target = null
	if _active_rescuer == self:
		_active_rescuer = null
	deaths += 1
	visible = false
	if _ion_streak != null and is_instance_valid(_ion_streak):
		_ion_streak.call("set_streak_active", false)
	_set_contrail_active(false)
	if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
		_eng_flare_mi.visible = false
	if _eng_3d != null and is_instance_valid(_eng_3d) and _eng_3d.playing:
		_eng_3d.stop()
	if _vfx != null:
		if _vfx.has_method("spawn_fighter_kill_explosion"):
			_vfx.call("spawn_fighter_kill_explosion", global_position, _extent, Color(1.0, 0.62, 0.16), from_player)
		else:
			_vfx.spawn_explosion(global_position, clampf(_extent * 0.34, 3.2, 5.2), Color(1.0, 0.60, 0.16), from_player)
	if _crash_fx != null:
		_crash_fx.spawn_crash(ship_id, global_transform, velocity_world, _vfx, _crash_in_space, _crash_floor_y, _crash_is_water)
	velocity_world = Vector3.ZERO
	destroyed.emit(self, from_player)

func _begin_death_spin(from_player: bool) -> void:
	if _spinning_out or not alive:
		return
	_spinning_out = true
	_state = "spin_out"
	_spin_t = randf_range(0.95, 1.55)
	_spin_from_player = from_player
	_chase_t = 0.0
	_wing_form_active = false
	_wing_form_t = 0.0
	_wing_form_target = null
	if _active_rescuer == self:
		_active_rescuer = null
	var side_s: float = 1.0 if randf() > 0.5 else -1.0
	_spin_axis = Vector3(randf_range(1.6, 3.2) * side_s, randf_range(-2.2, 2.2), randf_range(6.5, 10.5) * side_s)
	_spin_drift = (velocity_world.normalized() if velocity_world.length_squared() > 1.0 else (-global_transform.basis.z)) * maxf(85.0, _speed * 0.92) + Vector3(randf_range(-18.0, 18.0), randf_range(-26.0, -8.0), randf_range(-18.0, 18.0))
	# Detach REAL wing geometry & attach sculpted molten stump during AI death spin!
	if _model != null and is_instance_valid(_model) and DisplayServer.get_name() != "headless":
		_clear_ai_wing_rip()
		_ai_wing_rip_data = WingShearFX.detach_real_wing(_model, _wing_pivots, ship_id, side_s, _extent, _cannon_markers, true)
		if bool(_ai_wing_rip_data.get("ok", false)):
			var is_dr_ai: bool = StarshipCrashFX.get_crash_archetype(ship_id) == "droid"
			var st_loc: Vector3 = _ai_wing_rip_data.get("root_local", Vector3(side_s * _extent * 0.22, 0.0, 0.0)) as Vector3
			var st_sc: float = float(_ai_wing_rip_data.get("stump_scale", clampf(_extent * 0.12, 0.5, 1.7)))
			_ai_wing_rip_stump = WingShearFX.build_torn_wing_stump(side_s, st_sc, is_dr_ai, false, 1)
			_ai_wing_rip_stump.position = st_loc
			_model.add_child(_ai_wing_rip_stump)
			_ai_wing_rip_age = 0.0
			if _crash_fx != null and is_instance_valid(_crash_fx):
				var mwxf: Transform3D = _model.global_transform
				for pd_any in (_ai_wing_rip_data.get("detached_pieces", []) as Array):
					var pd: Dictionary = pd_any as Dictionary
					var pn: Node3D = pd.get("node", null) as Node3D
					if pn == null:
						continue
					var lxf: Transform3D = pd.get("local_xf", Transform3D.IDENTITY) as Transform3D
					var vb: Vector3 = pd.get("vel_bias", Vector3(side_s * 20.0, 8.0, 10.0)) as Vector3
					_crash_fx.spawn_detached_wing_piece(pn, mwxf * lxf, velocity_world * 0.65 + mwxf.basis * vb, Vector3(randf_range(-7.0, 7.0), randf_range(-8.0, 8.0), randf_range(-10.0, 10.0)), _vfx, _crash_in_space, _crash_floor_y, _crash_is_water, is_dr_ai, _extent * 0.42, 3.6)
	if _vfx != null:
		_vfx.spawn_explosion(global_position, clampf(_extent * 0.14, 1.2, 2.2), Color(1.0, 0.54, 0.14), false)

func _trigger_obstacle_crash(hit_pos: Vector3) -> void:
	if not alive:
		return
	var credit_player: bool = (_was_chasing_player_t > 0.0)
	if _vfx != null:
		_vfx.spawn_explosion(hit_pos, clampf(_extent * 0.38, 3.4, 5.5), Color(1.0, 0.52, 0.12), credit_player)
	cinematic_event.emit("obstacle_crash", self, null)
	_force_kill_now(credit_player)

func _check_obstacle_avoid_or_crash(cur_pos: Vector3, cur_fwd: Vector3, delta: float) -> bool:
	# Real 3D solid-world raycast (layer 2: asteroids, trenches, Star Destroyer hulls/towers, spires, canyons!)
	_obs_steer_t = maxf(0.0, _obs_steer_t - delta)
	_obs_ray_cd -= delta
	if _obs_ray_cd > 0.0 or not is_inside_tree():
		return false
	var is_tunnel: bool = (_state == "chase" and _tunnel_vision_t > 0.55) or (_panic_t > 0.0)
	_obs_ray_cd = 0.09 if is_tunnel else 0.14
	var w3d := get_world_3d()
	if w3d == null:
		return false
	var space := w3d.direct_space_state
	if space == null:
		return false
	# Tunnel-visioned chasers look much closer ahead & react late -> baited into asteroids/walls/bridges!
	var tight_bait: bool = pillar_bait_tight_ray and (_state == "chase" or _was_chasing_player_t > 0.0)
	var look_d: float = 34.0 if tight_bait else ((52.0 if _ai_archetype == "imperial_tie" else 60.0) if is_tunnel else 135.0)
	var rq := PhysicsRayQueryParameters3D.create(cur_pos + cur_fwd * (_extent * 0.45), cur_pos + cur_fwd * look_d, 2)
	rq.collide_with_areas = false
	rq.collide_with_bodies = true
	var hit: Dictionary = space.intersect_ray(rq)
	if hit.is_empty():
		return false
	var hpos: Vector3 = hit["position"] as Vector3
	var hnrm: Vector3 = (hit["normal"] as Vector3).normalized()
	var hd: float = cur_pos.distance_to(hpos)
	var crash_d: float = maxf(12.5, hit_radius * (1.35 if is_tunnel else 0.95))
	if hd <= crash_d:
		_trigger_obstacle_crash(hpos)
		return true
	# Steer away smoothly (delayed/weaker if tunnel-visioned so close-pass baiting actually works!)
	var avoid_v: Vector3 = (hnrm + Vector3.UP * (0.12 if corridor_steer_fn.is_valid() else 0.45)).normalized()
	_obs_steer = avoid_v * (0.36 if tight_bait else (0.55 if is_tunnel else 1.45))
	_obs_steer_t = 0.22 if tight_bait else (0.35 if is_tunnel else 0.65)
	return false

func _check_midair_swarm_collision(cur_pos: Vector3, delta: float) -> bool:
	_midair_cd -= delta
	if _midair_cd > 0.0 or _midair_global_cd > 0.0:
		return false
	_midair_cd = 0.18
	if _state != "chase" and not _spinning_out and _panic_t <= 0.0:
		return false
	for other in _active_units:
		if other == null or not is_instance_valid(other) or other == self or not other.alive:
			continue
		if other.faction != faction:
			continue
		if other.is_hyperspace_exiting:
			continue
		var col_d: float = (hit_radius + other.hit_radius) * (0.85 if _spinning_out else 0.56)
		var d_sq: float = cur_pos.distance_squared_to(other.global_position)
		if d_sq <= col_d * col_d:
			var other_hot: bool = (other._state == "chase" or other._panic_t > 0.0 or _spinning_out)
			if not other_hot:
				continue
			_midair_global_cd = 6.5
			var mid_p: Vector3 = (cur_pos + other.global_position) * 0.5
			if _vfx != null:
				_vfx.spawn_explosion(mid_p, 2.4, Color(1.0, 0.58, 0.16), _was_chasing_player_t > 0.0)
			cinematic_event.emit("midair_collision", self, other)
			var credit_p: bool = (_was_chasing_player_t > 0.0 or other._was_chasing_player_t > 0.0)
			other._begin_death_spin(credit_p)
			_force_kill_now(credit_p)
			return true
	return false

func _process_death_spin(delta: float) -> void:
	_spin_t -= delta
	var cur_pos: Vector3 = global_position
	var nxt_pos: Vector3 = cur_pos + _spin_drift * delta
	_spin_drift.y -= 18.0 * delta
	global_position = nxt_pos
	rotate_object_local(Vector3.RIGHT, _spin_axis.x * delta)
	rotate_object_local(Vector3.UP, _spin_axis.y * delta)
	rotate_object_local(Vector3.FORWARD, _spin_axis.z * delta)
	velocity_world = _spin_drift
	_last_pos = nxt_pos
	_ai_wing_rip_age += delta
	if _ai_wing_rip_stump != null and is_instance_valid(_ai_wing_rip_stump):
		WingShearFX.update_stump_fx(_ai_wing_rip_stump, _ai_wing_rip_age, 0.85, clampf(_ai_wing_rip_age / 1.6, 0.0, 1.0))
	# Trail thick sunlit smoke + fireballs + occasional wild stray bolt!
	_dmg_smoke_cd -= delta
	if _dmg_smoke_cd <= 0.0 and _vfx != null:
		_dmg_smoke_cd = 0.055
		var sp_pos: Vector3 = _ai_wing_rip_stump.global_position if (_ai_wing_rip_stump != null and is_instance_valid(_ai_wing_rip_stump)) else nxt_pos
		if _vfx.has_method("spawn_fighter_smoke_puff"):
			_vfx.call("spawn_fighter_smoke_puff", sp_pos, velocity_world * 0.10 + Vector3(0.0, 1.5, 0.0), clampf(_extent * 0.14, 1.0, 2.2), 1.35, 0.60, Color(1.0, 0.46, 0.12))
		else:
			_vfx.spawn_explosion(sp_pos, clampf(_extent * 0.06, 0.45, 0.95), Color(1.0, 0.46, 0.12), false)
		if randf() < 0.28:
			var wild_d: Vector3 = (-global_transform.basis.z + Vector3(randf_range(-0.35, 0.35), randf_range(-0.35, 0.35), randf_range(-0.35, 0.35))).normalized()
			var wild_m: Vector3 = nxt_pos + wild_d * (_extent * 0.5)
			if not _cannon_markers.is_empty():
				var wcm: Marker3D = _cannon_markers[_cannon_i % _cannon_markers.size()]
				_cannon_i += 1
				if is_instance_valid(wcm):
					wild_m = wcm.global_position
			_vfx.fire_bolt(wild_m, wild_d, 560.0, _laser_col, 1.0, 1.0, faction, 14.0, false, null, self, true)
	# Collateral hit on ground, obstacle, or nearby enemy fighter!
	if _check_midair_swarm_collision(nxt_pos, delta):
		return
	var flr_y: float = _min_y + 10.0
	if ground_height_fn.is_valid():
		flr_y = maxf(flr_y, float(ground_height_fn.call(nxt_pos.x, nxt_pos.z)) + 6.0)
	if nxt_pos.y <= flr_y or _spin_t <= 0.0:
		_force_kill_now(_spin_from_player)
		return
	var cam_s: Camera3D = _update_spatial_audio(delta)
	_update_ion_streak(delta, cam_s)

func set_floor_limit(min_y: float) -> void:
	_min_y = min_y

func set_ground_height_fn(cb: Callable) -> void:
	ground_height_fn = cb

func _place_start() -> void:
	var p := Vector3(
		_center.x + cos(_angle) * _orbit_r,
		_center.y + sin(_angle * 2.0) * 42.0,
		_center.z + sin(_angle) * _orbit_r * 0.85
	)
	if ground_height_fn.is_valid():
		var gy_s: float = float(ground_height_fn.call(p.x, p.z))
		p.y = maxf(p.y, gy_s + 65.0)
	var nxt := Vector3(
		_center.x + cos(_angle + 0.14) * _orbit_r,
		_center.y + sin((_angle + 0.14) * 2.0) * 42.0,
		_center.z + sin(_angle + 0.14) * _orbit_r * 0.85
	)
	if ground_height_fn.is_valid():
		var gy_n: float = float(ground_height_fn.call(nxt.x, nxt.z))
		nxt.y = maxf(nxt.y, gy_n + 65.0)
	if is_inside_tree():
		look_at_from_position(p, nxt, Vector3.UP)
	else:
		position = p

func respawn_at(pos: Vector3) -> void:
	alive = true
	is_hyperspace_exiting = false
	_hs_exit_t = -1.0
	_hs_done = false
	hp = max_hp
	visible = true
	_state = "dogfight"
	_state_t = 0.0
	_chase_t = 0.0
	_wing_form_active = false
	_wing_form_t = 0.0
	_wing_form_target = null
	_wing_form_is_capital = false
	_wing_form_torp_fired = false
	_player_engage_shots = 0
	_player_engage_reset_t = 0.0
	_turn_ang_vel = Vector3.ZERO
	_speed = _cruise_speed
	_barrel_roll_vis = 0.0
	_burst_left = 0
	_burst_cd = 0.0
	_dmg_smoke_cd = 0.0
	var sl_arch: String = ship_id.to_lower()
	if ("vulture" in sl_arch) or ("tridroid" in sl_arch) or ("hyena" in sl_arch) or ("tie_droid" in sl_arch):
		_ai_archetype = "cis_droid"
	elif ("tie" in sl_arch) or ("fo_tie" in sl_arch):
		_ai_archetype = "imperial_tie"
	elif ("firespray" in sl_arch) or ("scimitar" in sl_arch) or ("mist_hunter" in sl_arch) or ("punishing" in sl_arch):
		_ai_archetype = "bounty_hunter"
	else:
		_ai_archetype = "rebel_republic"
	_has_ion_weapons = sl_arch in ["ywing", "btlb_ywing", "bwing", "hyena", "tie_defender", "skipray", "mist_hunter", "punishing_one", "tie_bomber"]
	_ion_fire_cd = randf_range(3.5, 7.5)
	_buzz_launch_cd = randf_range(7.0, 14.0)
	_obs_ray_cd = randf_range(0.02, 0.12)
	_midair_cd = randf_range(0.08, 0.24)
	_fire_cd = randf_range(0.9, 1.8)
	_current_target = null
	_prev_cam_dist = 9999.0
	_prev_closing = false
	_flyby_cd = 1.0
	_laser_sfx_cd = 0.0
	_panic_t = 0.0
	_tunnel_vision_t = 0.0
	_was_chasing_player_t = 0.0
	_obs_steer_t = 0.0
	_rescue_phase = ""
	_rescue_t = 0.0
	_rescue_target = null
	_rescue_announced = false
	_rescue_scraped_buzz = false
	_spinning_out = false
	_spin_t = 0.0
	_clear_ai_wing_rip()
	_ion_disabled_t = 0.0
	_ion_from_player = false
	_clear_ion_disable_fx()
	_ion_fire_cd = randf_range(3.5, 7.5)
	_buzz_launch_cd = randf_range(7.0, 14.0)
	if _active_rescuer == self:
		_active_rescuer = null
	var spawn_p: Vector3 = pos
	if ground_height_fn.is_valid():
		var gy_r: float = float(ground_height_fn.call(spawn_p.x, spawn_p.z))
		spawn_p.y = maxf(spawn_p.y, gy_r + 65.0)
	var to_center: Vector3 = (_center - spawn_p).normalized()
	if to_center.length_squared() < 0.01:
		to_center = Vector3.FORWARD
	look_at_from_position(spawn_p, spawn_p + to_center * 80.0, Vector3.UP)
	_last_pos = spawn_p
	velocity_world = to_center * _cruise_speed
	if _ion_streak != null and is_instance_valid(_ion_streak):
		_ion_streak.call("reset", to_global(_stern_local))
	_reset_contrail(to_global(_stern_local))
	if _eng_flare_mi != null and is_instance_valid(_eng_flare_mi):
		_eng_flare_mi.visible = true
	if _model != null and ShipCatalog.has_method("set_hull_damage_frac"):
		ShipCatalog.call("set_hull_damage_frac", _model, 0.0)
	if _spatial_eng_on:
		set_spatial_engine_active(true)

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive:
		return
	var eff_dmg: float = dmg * 1.45 if _ion_disabled_t > 0.0 else dmg
	hp -= eff_dmg
	if _model != null and ShipCatalog.has_method("set_hull_damage_frac"):
		ShipCatalog.call("set_hull_damage_frac", _model, clampf(1.0 - hp / maxf(1.0, max_hp), 0.0, 1.0))
	var evade_hit_chance: float = 0.42 if _flight_class in ["interceptor", "fighter"] else 0.24
	var wounded_break: bool = (hp < max_hp * 0.76 and randf() < 0.62) or (_state == "chase" and hp < max_hp * 0.58)
	if _damage_cooldown <= 0.0 and (randf() < evade_hit_chance or wounded_break):
		_state = "evade"
		_chase_t = 0.0
		_state_t = randf_range(2.0, 3.2) if _flight_class in ["interceptor", "fighter"] else randf_range(2.8, 4.2)
		var side_s: float = 1.0 if randf() > 0.5 else -1.0
		_barrel_roll_dir = side_s
		var vert_bias: float = randf_range(0.16, 0.48) if _evade_style == "corkscrew" else randf_range(-0.24, 0.36)
		var fwd_ev: Vector3 = -global_transform.basis.z
		_evade_dir = (fwd_ev * 0.55 + global_transform.basis.x * (side_s * 0.75) + Vector3.UP * vert_bias).normalized()
		if _evade_style in ["corkscrew", "break_roll"] and absf(_barrel_roll_vis) < 0.25 and randf() < 0.72:
			_barrel_roll_vis = TAU * side_s
		_damage_cooldown = 2.6 if _flight_class == "interceptor" else (3.2 if _flight_class == "fighter" else 4.2)
	if hp <= 0.0:
		# Crippled fighters have a 38% chance to enter a dramatic 1-1.5s flaming death-spin (collateral crash!)
		if not _spinning_out and _flight_class in ["interceptor", "fighter"] and randf() < 0.38 and not is_hyperspace_exiting and DisplayServer.get_name() != "headless":
			hp = 1.0
			_begin_death_spin(from_player)
			return
		_force_kill_now(from_player)

func _pick_target() -> Node3D:
	var best: Node3D = null
	var best_d := 99999.0
	var my_pos := global_position
	for cand in _enemy_pool:
		if cand == null or not is_instance_valid(cand) or cand == self:
			continue
		if cand.get("alive") != null and not bool(cand.get("alive")):
			continue
		if str(cand.get("faction")) == faction:
			continue
		if neutral_observer and cand.is_in_group("player"):
			continue
		var d := my_pos.distance_to(cand.global_position)
		if d < best_d:
			best_d = d
			best = cand
	if not neutral_observer and _player_target != null and is_instance_valid(_player_target):
		if bool(_player_target.get("alive")) and str(_player_target.get("faction")) != faction:
			var pd := my_pos.distance_to(_player_target.global_position)
			if pd < 950.0 and pd < best_d * 1.15:
				best = _player_target
	return best

func _update_spatial_audio(delta: float) -> Camera3D:
	var pos_now: Vector3 = global_position if is_inside_tree() else position
	var cur_spd: float = velocity_world.length() if custom_flight_controlled else _speed
	# 3D Spatial Engine Hum pitch & chase-boosted volume
	if _spatial_eng_on and _eng_3d != null and is_instance_valid(_eng_3d) and _eng_3d.is_inside_tree() and _eng_3d.stream != null and DisplayServer.get_name() != "headless":
		if not _eng_3d.playing:
			_eng_3d.play()
		var spd_ratio: float = clampf(cur_spd / maxf(1.0, _cruise_speed), 0.65, 1.45)
		var eng_pitch: float = clampf(0.86 + (spd_ratio - 0.85) * 0.42, 0.78, 1.32)
		var eng_vol: float = clampf((-9.5 if _state == "chase" else -12.5) + FlightAudio.get_engine_gain_db(ship_id), -36.0, -3.0)
		_eng_3d.pitch_scale = lerpf(_eng_3d.pitch_scale, eng_pitch, clampf(delta * 4.0, 0.0, 1.0))
		_eng_3d.volume_db = lerpf(_eng_3d.volume_db, eng_vol, clampf(delta * 4.0, 0.0, 1.0))

	# 3D Doppler Flyby Whoosh on closest approach past active camera
	var vp_a: Viewport = get_viewport()
	var cam_a: Camera3D = vp_a.get_camera_3d() if vp_a != null else null
	if cam_a != null and is_instance_valid(cam_a):
		var cam_dist: float = pos_now.distance_to(cam_a.global_position)
		if _prev_cam_dist < 9000.0:
			var is_closing: bool = cam_dist < _prev_cam_dist
			if _prev_closing and not is_closing and cam_dist < 85.0 and _flyby_cd <= 0.0:
				var rel_vel: Vector3 = velocity_world
				if _player_target != null and is_instance_valid(_player_target) and _player_target.get("velocity_world") != null:
					var p_vel: Vector3 = _player_target.get("velocity_world")
					rel_vel = velocity_world - p_vel
				var rel_speed: float = maxf(rel_vel.length(), cur_spd)
				if rel_speed > 55.0:
					FlightAudio.play_flyby_3d(pos_now, ship_id, -2.5, clampf(rel_speed / 145.0, 0.85, 1.35))
					_flyby_cd = 3.2
			_prev_closing = is_closing
		else:
			_prev_closing = false
		_prev_cam_dist = cam_dist
	return cam_a

func _process(delta: float) -> void:
	if is_hyperspace_exiting:
		_process_hyperspace_exit(delta)
		return
	if not alive or delta <= 0.0:
		return
	if _spinning_out:
		_process_death_spin(delta)
		return
	if _ion_disabled_t > 0.0:
		_process_ion_disabled(delta)
		return
	_damage_cooldown = maxf(0.0, _damage_cooldown - delta)
	_ion_fire_cd = maxf(0.0, _ion_fire_cd - delta)
	_flyby_cd = maxf(0.0, _flyby_cd - delta)
	_laser_sfx_cd = maxf(0.0, _laser_sfx_cd - delta)
	_panic_t = maxf(0.0, _panic_t - delta)
	_was_chasing_player_t = maxf(0.0, _was_chasing_player_t - delta)
	_buzz_launch_cd = maxf(0.0, _buzz_launch_cd - delta)
	if _player_engage_reset_t > 0.0:
		_player_engage_reset_t = maxf(0.0, _player_engage_reset_t - delta)
		if _player_engage_reset_t <= 0.0:
			_player_engage_shots = 0
	if _rescue_global_cd > 0.0:
		_rescue_global_cd = maxf(0.0, _rescue_global_cd - delta * 0.14)
	if _midair_global_cd > 0.0:
		_midair_global_cd = maxf(0.0, _midair_global_cd - delta * 0.14)
	if custom_flight_controlled:
		if is_inside_tree():
			var cur_gpos: Vector3 = global_position
			velocity_world = (cur_gpos - _last_pos) / maxf(delta, 0.001)
			_last_pos = cur_gpos
		var cam_cf: Camera3D = _update_spatial_audio(delta)
		_update_ion_streak(delta, cam_cf)
		return
	_target_pick_t -= delta
	_state_t -= delta
	_chase_t = maxf(0.0, _chase_t - delta)
	if _target_pick_t <= 0.0:
		_target_pick_t = randf_range(0.85, 1.65)
		if _state != "rescue_player" and _state != "wingman_form":
			_current_target = _pick_target()

	var cur_pos: Vector3 = global_position
	var cur_fwd: Vector3 = -global_transform.basis.z
	var desired_dir: Vector3 = cur_fwd
	var tgt_spd: float = _cruise_speed

	# 1. Real 3D solid-world obstacle raycast & close-pass bait-crash check + mid-air swarm pileup!
	if _check_obstacle_avoid_or_crash(cur_pos, cur_fwd, delta):
		return
	if _check_midair_swarm_collision(cur_pos, delta):
		return

	var has_valid_player: bool = (
		not neutral_observer
		and _player_target != null
		and is_instance_valid(_player_target)
		and bool(_player_target.get("alive"))
	)
	var is_player_ally: bool = has_valid_player and str(_player_target.get("faction")) == faction
	var can_chase_player: bool = (
		has_valid_player
		and _current_target == _player_target
		and str(_player_target.get("faction")) != faction
	)

	# 2. Heroic Head-On Wingman Six-Clear Rescue & Buzz-Droid Scrape-Off Pass!
	if is_player_ally and _flight_class != "shuttle":
		if _active_rescuer != null and (not is_instance_valid(_active_rescuer) or not _active_rescuer.alive or _active_rescuer._state != "rescue_player"):
			_active_rescuer = null
		var p_buzz_cnt: int = int(_player_target.call("get_buzz_droid_count")) if _player_target.has_method("get_buzz_droid_count") else 0
		if _state != "rescue_player" and _state != "wingman_form" and _active_rescuer == null and _rescue_global_cd <= 0.0 and _panic_t <= 0.0:
			var chaser_u: AiSquadronShip = _find_player_chaser()
			var need_rescue: bool = (p_buzz_cnt > 0) or (chaser_u != null and _count_player_chasers() >= 1)
			if need_rescue and cur_pos.distance_to(_player_target.global_position) < 920.0:
				_active_rescuer = self
				_state = "rescue_player"
				_rescue_phase = "headon_dive"
				_rescue_t = 6.5
				_rescue_target = chaser_u
				_rescue_announced = false
				_rescue_scraped_buzz = false
				_rescue_global_cd = 11.0
				_current_target = chaser_u
		if _state == "rescue_player":
			_rescue_t -= delta
			var p_pos: Vector3 = _player_target.global_position
			var p_fwd: Vector3 = -_player_target.global_transform.basis.z.normalized()
			var p_up: Vector3 = _player_target.global_transform.basis.y.normalized()
			var p_right: Vector3 = _player_target.global_transform.basis.x.normalized()
			if _rescue_target == null or not is_instance_valid(_rescue_target) or not _rescue_target.alive:
				_rescue_target = _find_player_chaser()
				_current_target = _rescue_target
			if _rescue_t <= 0.0 or (_rescue_target == null and p_buzz_cnt <= 0 and _rescue_phase != "headon_dive"):
				_state = "dogfight"
				_rescue_phase = ""
				if _active_rescuer == self:
					_active_rescuer = null
			else:
				if not _rescue_announced and cur_pos.distance_to(p_pos) < 520.0:
					_rescue_announced = true
					cinematic_event.emit("wingman_rescue_inbound", self, _rescue_target)
				if _rescue_phase == "headon_dive":
					# Dive dramatically in from the FRONT right past the player's canopy!
					var flyby_pt: Vector3 = p_pos + p_fwd * 42.0 + p_up * 15.0 + p_right * 14.0
					desired_dir = (flyby_pt - cur_pos).normalized()
					tgt_spd = _cruise_speed * 1.34
					if cur_pos.distance_to(flyby_pt) < 88.0:
						_rescue_phase = "clear_tail"
						_barrel_roll_vis = TAU * (1.0 if randf() > 0.5 else -1.0)
						# Precision Anakin-style Buzz-Droid scrape-off laser burst!
						if p_buzz_cnt > 0 and not _rescue_scraped_buzz and _player_target.has_method("wingman_scrape_buzz_droids"):
							_rescue_scraped_buzz = true
							var scrape_dir: Vector3 = (p_pos + p_up * 2.5 - cur_pos).normalized()
							if _vfx != null:
								var scrape_m: Vector3 = cur_pos + new_fwd_fallback(cur_fwd) * (_extent * 0.5)
								var scrape_cm: Marker3D = null
								if not _cannon_markers.is_empty() and is_instance_valid(_cannon_markers[0]):
									scrape_cm = _cannon_markers[0]
									scrape_m = scrape_cm.global_position
								_vfx.fire_bolt(scrape_m, scrape_dir, 680.0, _laser_col, 1.1, 1.0, faction, 0.0, false)
								if scrape_cm != null:
									_vfx.spawn_muzzle_flash(scrape_cm, Vector3.ZERO, _laser_col, clampf(_extent / 12.0, 0.65, 1.25))
							_player_target.call("wingman_scrape_buzz_droids", callsign)
							cinematic_event.emit("wingman_buzz_scrape", self, _player_target)
				else:
					# Sweep right behind player's six to shred pursuing chasers!
					if _rescue_target != null and is_instance_valid(_rescue_target) and _rescue_target.alive:
						var rt_pos: Vector3 = _rescue_target.global_position
						var rt_vel: Vector3 = _rescue_target.velocity_world
						var lead_r: Vector3 = rt_pos + rt_vel * minf(cur_pos.distance_to(rt_pos) / 620.0, 0.45)
						desired_dir = (lead_r - cur_pos).normalized()
						tgt_spd = _cruise_speed * 1.26
					else:
						_state = "dogfight"
						_rescue_phase = ""
						if _active_rescuer == self:
							_active_rescuer = null

	# 2b. Rare Short-Duration Wingman Attack-Run Formation (1-3 allies form up beside player & fire on player's target!)
	var in_player_form: bool = false
	var wf_slot_dist: float = 9999.0
	if _wing_form_active and _state == "wingman_form":
		if not is_player_ally:
			release_player_formation(false)
		else:
			_wing_form_t -= delta
			var wf_tgt_alive: bool = (
				_wing_form_target != null
				and is_instance_valid(_wing_form_target)
				and (_wing_form_target.get("alive") == null or bool(_wing_form_target.get("alive")))
			)
			var wf_tgt_pos: Vector3 = Vector3.ZERO
			if wf_tgt_alive:
				if _wing_form_target.has_method("get_hull_world_center"):
					wf_tgt_pos = _wing_form_target.call("get_hull_world_center") as Vector3
				else:
					wf_tgt_pos = _wing_form_target.global_position
			var too_close_cap: bool = _wing_form_is_capital and wf_tgt_alive and (cur_pos.distance_to(wf_tgt_pos) < 165.0)
			if _wing_form_t <= 0.0 or not wf_tgt_alive or too_close_cap:
				release_player_formation(true)
			else:
				in_player_form = true
				_current_target = _wing_form_target
				var pf_pos: Vector3 = _player_target.global_position
				var pf_basis: Basis = _player_target.global_transform.basis
				var pf_fwd: Vector3 = (-pf_basis.z).normalized()
				var slot_w: Vector3 = pf_pos + pf_basis * _wing_form_slot_offset
				var to_slot: Vector3 = slot_w - cur_pos
				wf_slot_dist = to_slot.length()
				var p_spd_wf: float = _cruise_speed
				if _player_target.get("speed") != null:
					p_spd_wf = maxf(35.0, float(_player_target.get("speed")))
				elif _player_target.get("velocity_world") != null:
					p_spd_wf = maxf(35.0, (_player_target.get("velocity_world") as Vector3).length())
				if wf_slot_dist > 54.0:
					desired_dir = to_slot.normalized()
					tgt_spd = clampf(p_spd_wf + clampf(wf_slot_dist * 0.45, 24.0, 96.0), _cruise_speed * 0.92, _cruise_speed * 1.44)
				else:
					var slot_blend: float = clampf((wf_slot_dist - 6.0) / 48.0, 0.0, 1.0)
					var lead_dir: Vector3 = pf_fwd
					if wf_slot_dist < 42.0 and wf_tgt_pos.distance_to(cur_pos) < 1350.0:
						var to_tgt_n: Vector3 = (wf_tgt_pos - cur_pos).normalized()
						if to_tgt_n.dot(pf_fwd) > 0.76:
							lead_dir = pf_fwd.lerp(to_tgt_n, 0.35).normalized()
					desired_dir = lead_dir.lerp(to_slot.normalized(), slot_blend).normalized() if wf_slot_dist > 0.5 else lead_dir
					var along_err: float = pf_fwd.dot(slot_w - cur_pos)
					tgt_spd = clampf(p_spd_wf + clampf(along_err * 1.15, -36.0, 48.0), _cruise_speed * 0.65, _cruise_speed * 1.38)

	var dist_center: float = cur_pos.distance_to(_center)
	var eff_turn_rate: float = _max_turn_rate
	var eff_turn_resp: float = _turn_resp
	_evade_phase += delta * (2.35 if _ai_archetype == "cis_droid" else (2.05 if _evade_style == "corkscrew" else (1.45 if _evade_style == "break_roll" else 0.85)))
	if _state == "rescue_player":
		eff_turn_rate = _max_turn_rate * 1.22
		eff_turn_resp = maxf(_turn_resp, 4.2)
	elif in_player_form:
		eff_turn_rate = _max_turn_rate * 1.28
		eff_turn_resp = maxf(_turn_resp, 4.8)
	elif not tunnel_leash_bypass and dist_center > maxf(950.0, _orbit_r * 2.4):
		desired_dir = (_center - cur_pos).normalized()
		_state = "patrol"
		_chase_t = 0.0
		_tunnel_vision_t = 0.0
	elif _panic_t > 0.0:
		# Flight-Leader Decapitation Panic: erratic barrel-rolls & broken cohesion!
		eff_turn_rate = _max_turn_rate * 1.14
		var p_jink: Vector3 = global_transform.basis.x * sin(_evade_phase * 1.35) + Vector3.UP * cos(_evade_phase * 1.05) * 0.45
		desired_dir = (cur_fwd * 0.58 + _evade_dir * 0.55 + p_jink * 0.42).normalized()
		tgt_spd = _cruise_speed * 1.08
		_tunnel_vision_t = 0.0
	elif _state == "evade" and _state_t > 0.0:
		eff_turn_rate = _max_turn_rate * _evade_rate_mul
		_tunnel_vision_t = 0.0
		var side_ax: Vector3 = global_transform.basis.x
		var up_ax: Vector3 = global_transform.basis.y
		# Damaged Imperial fighters try to retreat under friendly Star Destroyer flak umbrella!
		var flak_pull: Vector3 = Vector3.ZERO
		if _ai_archetype == "imperial_tie" and hp < max_hp * 0.40 and _friendly_cap != null and is_instance_valid(_friendly_cap) and bool(_friendly_cap.get("alive")):
			flak_pull = (_friendly_cap.global_position + Vector3(0.0, 28.0, 0.0) - cur_pos).normalized() * 0.50
		if _evade_style == "corkscrew":
			var spiral: Vector3 = side_ax * cos(_evade_phase) + up_ax * sin(_evade_phase)
			desired_dir = (cur_fwd * 0.62 + _evade_dir * 0.52 + spiral * _jink_amp + flak_pull).normalized()
			tgt_spd = _cruise_speed * 1.08
		elif _evade_style == "break_roll":
			var weave: Vector3 = side_ax * sin(_evade_phase * 1.15) + up_ax * (0.24 + 0.26 * cos(_evade_phase))
			desired_dir = (cur_fwd * 0.68 + _evade_dir * 0.48 + weave * _jink_amp + flak_pull).normalized()
			tgt_spd = _cruise_speed * 1.05
		else:
			desired_dir = (cur_fwd * 0.82 + _evade_dir * 0.32 + flak_pull).normalized()
			tgt_spd = _cruise_speed * 1.02
	elif _current_target != null and is_instance_valid(_current_target) and bool(_current_target.get("alive")):
		var tpos: Vector3 = _current_target.global_position
		var to_t: Vector3 = tpos - cur_pos
		var dist_t: float = to_t.length()
		var tvel: Vector3 = Vector3.ZERO
		if _current_target.get("velocity_world") != null:
			tvel = _current_target.get("velocity_world")

		# Squad V-Formation approach: wingmen stay locked in chevron beside alive Flight Leader until close range!
		var hold_formation: bool = (
			not is_squad_leader
			and _squad_leader != null
			and is_instance_valid(_squad_leader)
			and _squad_leader.alive
			and not _squad_leader._spinning_out
			and _state != "chase"
			and dist_t > 275.0
		)
		var keep_chase: bool = false
		var can_pursue_class: bool = (_flight_class != "shuttle")
		if can_chase_player and can_pursue_class and _damage_cooldown <= 0.0:
			var cur_chasers: int = _count_player_chasers()
			if _state == "chase" and _chase_t > 0.0 and dist_t >= 62.0 and dist_t < 720.0:
				keep_chase = true
			elif _state != "chase" and cur_chasers < 3 and dist_t >= 110.0 and dist_t <= 590.0:
				_state = "chase"
				_player_engage_shots = 0
				_player_engage_reset_t = 0.0
				_chase_t = randf_range(6.0, 10.5) if _flight_class == "interceptor" else randf_range(4.8, 8.2)
				keep_chase = true

		if hold_formation:
			_state = "formation"
			_tunnel_vision_t = 0.0
			var ldr_b: Basis = _squad_leader.global_transform.basis
			var form_pt: Vector3 = _squad_leader.global_position + ldr_b * _squad_offset
			var to_f: Vector3 = form_pt - cur_pos
			var f_dist: float = to_f.length()
			if f_dist > 14.0:
				desired_dir = to_f.normalized()
			else:
				desired_dir = (-ldr_b.z).normalized()
			tgt_spd = clampf(_squad_leader._speed + clampf((f_dist - 18.0) * 0.85, -20.0, 28.0), _cruise_speed * 0.80, _cruise_speed * 1.16)
		elif keep_chase:
			_state = "chase"
			_tunnel_vision_t = minf(5.0, _tunnel_vision_t + delta)
			_was_chasing_player_t = 4.5
			# Staggered Hunter-Pack tail-chase slots so enemy groups bracket player's six cleanly!
			var pack_lat: float = 0.0 if _squad_slot_idx == 0 else (-26.0 if _squad_slot_idx == 1 else 26.0)
			var pack_up: float = 4.0 if _squad_slot_idx == 0 else (12.0 if _squad_slot_idx == 1 else -8.0)
			if dist_t < 220.0:
				var lead_c: Vector3 = tpos + tvel * minf(dist_t / 620.0, 0.55) + _player_target.global_transform.basis.x * (pack_lat * 0.35)
				desired_dir = (lead_c - cur_pos).normalized()
			else:
				var player_back: Vector3 = _player_target.global_transform.basis.z.normalized()
				var pursuit_pt: Vector3 = tpos + player_back * (135.0 if _flight_class == "interceptor" else 168.0) + _player_target.global_transform.basis.x * pack_lat + _player_target.global_transform.basis.y * pack_up
				desired_dir = (pursuit_pt - cur_pos).normalized()
			var p_spd: float = tvel.length()
			if _player_target.get("speed") != null:
				p_spd = maxf(p_spd, float(_player_target.get("speed")))
			var max_chase_mul: float = 1.16 if _flight_class == "interceptor" else (1.12 if _flight_class == "fighter" else 1.05)
			tgt_spd = clampf(p_spd * 1.04, _cruise_speed * 0.86, _cruise_speed * max_chase_mul)
		elif dist_t < (65.0 if _state == "chase" else 86.0):
			_state = "evade"
			_chase_t = 0.0
			_tunnel_vision_t = 0.0
			_state_t = randf_range(2.2, 3.4) if _flight_class in ["interceptor", "fighter"] else randf_range(3.0, 4.4)
			var br_side: float = 1.0 if randf() > 0.5 else -1.0
			_barrel_roll_dir = br_side
			var climb_k: float = randf_range(0.28, 0.58) if _flight_class in ["interceptor", "fighter"] else randf_range(0.08, 0.24)
			_evade_dir = (cur_fwd * 0.52 + global_transform.basis.x * (br_side * 0.72) + Vector3.UP * climb_k).normalized()
			if _evade_style in ["corkscrew", "break_roll"] and randf() < 0.55:
				_barrel_roll_vis = TAU * br_side
			desired_dir = _evade_dir
			tgt_spd = _cruise_speed * (1.07 if _flight_class == "interceptor" else 1.03)
		else:
			_state = "dogfight"
			_chase_t = 0.0
			_tunnel_vision_t = maxf(0.0, _tunnel_vision_t - delta * 1.5)
			var lead_pt: Vector3 = tpos + tvel * minf(dist_t / 620.0, 0.65)
			var base_aim: Vector3 = (lead_pt - cur_pos).normalized()
			# Hold a steady cinematic strafing vector inside attack range; only weave gently at long approach!
			if _ai_archetype == "cis_droid" and dist_t > 220.0:
				var droid_sw: float = clampf(sin(_evade_phase * 1.05) * 1.4, -1.0, 1.0)
				var droid_j: Vector3 = (global_transform.basis.x * droid_sw * 0.18 + Vector3.UP * cos(_evade_phase * 0.75) * 0.10)
				desired_dir = (base_aim + droid_j).normalized()
			elif _jink_amp > 0.16 and dist_t > 300.0:
				var jink_v: Vector3 = (global_transform.basis.x * sin(_evade_phase * 0.75) + Vector3.UP * cos(_evade_phase * 0.58) * 0.45) * (_jink_amp * 0.18)
				desired_dir = (base_aim + jink_v).normalized()
			else:
				desired_dir = base_aim
	else:
		_state = "patrol"
		_chase_t = 0.0
		_tunnel_vision_t = 0.0
		if not is_squad_leader and _squad_leader != null and is_instance_valid(_squad_leader) and _squad_leader.alive:
			var ldr_bp: Basis = _squad_leader.global_transform.basis
			var fpt_p: Vector3 = _squad_leader.global_position + ldr_bp * _squad_offset
			desired_dir = (fpt_p - cur_pos).normalized() if cur_pos.distance_to(fpt_p) > 16.0 else (-ldr_bp.z).normalized()
		else:
			_angle += delta * (0.32 if _flight_class == "interceptor" else (0.25 if _flight_class == "fighter" else 0.15))
			var patrol_pt: Vector3 = _center + Vector3(cos(_angle) * _orbit_r, sin(_angle * 1.7) * 55.0, sin(_angle) * _orbit_r * 0.85)
			desired_dir = (patrol_pt - cur_pos).normalized()

	# Apply solid-world obstacle steering (weaker when tunnel-visioned so players can bait chasers into crashes!)
	if _obs_steer_t > 0.0:
		desired_dir = (desired_dir + _obs_steer).normalized()
		if _tunnel_vision_t <= 0.55 and _panic_t <= 0.0:
			eff_turn_resp = maxf(eff_turn_resp, 4.6)

	# Blend gentle tunnel corridor-centering & tangent steering when inside 3D ice caves/tunnels
	if corridor_steer_fn.is_valid():
		var c_steer_v: Variant = corridor_steer_fn.call(cur_pos, cur_fwd)
		if c_steer_v is Vector3:
			var c_steer: Vector3 = c_steer_v as Vector3
			var c_len: float = c_steer.length()
			if c_len > 0.01:
				desired_dir = (desired_dir + c_steer).normalized()
				if c_len > 0.45:
					eff_turn_resp = maxf(eff_turn_resp, 4.4)

	# Keep above terrain/cloud floor cleanly (with tunnel-vision late pull-up allowing canyon-floor bait crashes!)
	var eff_floor_y: float = _min_y
	var clear_h: float = 65.0
	var chasing_tunnel: bool = (_state == "chase" and _tunnel_vision_t > 0.65)
	if ground_height_fn.is_valid():
		var gy: float = float(ground_height_fn.call(cur_pos.x, cur_pos.z))
		var ahead_p: Vector3 = cur_pos + cur_fwd * (55.0 if chasing_tunnel else 85.0)
		var gy_ahead: float = float(ground_height_fn.call(ahead_p.x, ahead_p.z))
		var ahead_far: Vector3 = cur_pos + cur_fwd * (95.0 if chasing_tunnel else 155.0)
		var gy_far: float = float(ground_height_fn.call(ahead_far.x, ahead_far.z))
		eff_floor_y = maxf(_min_y, maxf(gy, maxf(gy_ahead, gy_far - 18.0)))
		clear_h = 34.0 if chasing_tunnel else 58.0
	var terrain_tgt_y: float = eff_floor_y + clear_h
	if cur_pos.y < terrain_tgt_y:
		var climb_urg: float = clampf((terrain_tgt_y - cur_pos.y) / 48.0, 0.35, 1.45)
		desired_dir = (desired_dir + Vector3(0.0, (0.46 if chasing_tunnel else 0.72) * climb_urg, 0.0)).normalized()
		if ground_height_fn.is_valid() and not chasing_tunnel and cur_pos.y < eff_floor_y + 34.0:
			eff_turn_rate = maxf(eff_turn_rate, 2.15)
			eff_turn_resp = maxf(eff_turn_resp, 5.0)
	elif not tunnel_leash_bypass and cur_pos.y > maxf(_center.y + 380.0, eff_floor_y + 420.0):
		desired_dir = (desired_dir - Vector3(0.0, 0.45, 0.0)).normalized()

	# Aerodynamic angular-velocity momentum for wide, film-authentic banked curves (zero UFO snap-180s)
	var cur_ang: float = cur_fwd.angle_to(desired_dir)
	var tgt_ang_vel: Vector3 = Vector3.ZERO
	if cur_ang > 0.001:
		var rot_axis: Vector3 = cur_fwd.cross(desired_dir)
		if rot_axis.length_squared() < 1.0e-6:
			rot_axis = global_transform.basis.y if absf(cur_fwd.dot(global_transform.basis.y)) < 0.9 else global_transform.basis.x
		rot_axis = rot_axis.normalized()
		var turn_kp: float = eff_turn_resp * 0.42
		var tgt_omega: float = minf(eff_turn_rate, cur_ang * turn_kp)
		tgt_ang_vel = rot_axis * tgt_omega
	_turn_ang_vel -= cur_fwd * _turn_ang_vel.dot(cur_fwd)
	var eff_dt: float = minf(delta, 0.1)
	_turn_ang_vel = _turn_ang_vel.lerp(tgt_ang_vel, 1.0 - exp(-eff_turn_resp * eff_dt))
	var ang_spd: float = _turn_ang_vel.length()
	var cap_omega: float = eff_turn_rate * 1.04
	if ang_spd > cap_omega:
		_turn_ang_vel = _turn_ang_vel * (cap_omega / ang_spd)
		ang_spd = cap_omega
	var new_fwd: Vector3 = cur_fwd
	if ang_spd > 0.0005:
		var step_ang: float = minf(ang_spd * delta, eff_turn_rate * delta)
		new_fwd = cur_fwd.rotated(_turn_ang_vel / ang_spd, step_ang).normalized()

	var yaw_omega: float = _turn_ang_vel.dot(Vector3.UP)
	var bank_gain: float = 0.62 if _flight_class == "interceptor" else (0.68 if _flight_class == "fighter" else 0.58)
	_bank_vis = lerpf(_bank_vis, clampf(yaw_omega * bank_gain, -_max_bank, _max_bank), 1.0 - exp(-4.8 * eff_dt))
	if absf(_barrel_roll_vis) > 0.01:
		var roll_spd: float = (6.4 if _flight_class == "interceptor" else 5.0) * delta
		if absf(_barrel_roll_vis) <= roll_spd:
			_barrel_roll_vis = 0.0
		else:
			_barrel_roll_vis -= signf(_barrel_roll_vis) * roll_spd

	if _state != "rescue_player" and not in_player_form:
		var turn_load: float = clampf(ang_spd / maxf(0.1, _max_turn_rate), 0.0, 1.0)
		tgt_spd *= (1.0 - turn_load * 0.08)
	var spd_resp: float = 2.0 if _flight_class == "interceptor" else (1.55 if _flight_class == "fighter" else 1.20)
	_speed = lerpf(_speed, tgt_spd, 1.0 - exp(-spd_resp * eff_dt))
	var nxt_pos: Vector3 = cur_pos + new_fwd * _speed * delta
	var hard_min_y: float = _min_y + 18.0
	if ground_height_fn.is_valid():
		var nxt_gy: float = float(ground_height_fn.call(nxt_pos.x, nxt_pos.z))
		if chasing_tunnel and nxt_pos.y <= nxt_gy + 7.5:
			# Baited chaser slammed straight into planetary canyon/ground!
			_trigger_obstacle_crash(Vector3(nxt_pos.x, nxt_gy + 2.0, nxt_pos.z))
			return
		hard_min_y = maxf(hard_min_y, nxt_gy + 22.0)
	if nxt_pos.y < hard_min_y:
		nxt_pos.y = hard_min_y
		if new_fwd.y < 0.12:
			new_fwd = Vector3(new_fwd.x, 0.14, new_fwd.z).normalized()
			_turn_ang_vel *= 0.5
	var ref_up: Vector3 = Vector3.UP if absf(new_fwd.y) < 0.96 else Vector3.RIGHT
	look_at_from_position(nxt_pos, nxt_pos + new_fwd * 40.0, ref_up)
	if _model != null:
		_model.rotation.z = _bank_vis + _barrel_roll_vis
	if not _wing_pivots.is_empty():
		var want_f: float = 0.0 if ShipCatalog.is_landing_only_wing_ship(ship_id) else (1.0 if (_state == "evade" or _state == "formation") else 0.0)
		_wings_fold_t = lerpf(_wings_fold_t, want_f, clampf(delta * 4.5, 0.0, 1.0))
		ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)

	velocity_world = (nxt_pos - _last_pos) / maxf(0.001, delta)
	_last_pos = nxt_pos

	var cam_a: Camera3D = _update_spatial_audio(delta)
	_update_ion_streak(delta, cam_a)

	# 3. Active CIS Vulture / Tri-Fighter Droid Twin Discord-Missile Ambush Run (always 2 paired missiles!)
	if _ai_archetype == "cis_droid" and can_chase_player and _buzz_launch_cd <= 0.0 and _player_target.has_method("launch_discord_missile_from"):
		var d_pl_b: float = nxt_pos.distance_to(_player_target.global_position)
		if d_pl_b >= 135.0 and d_pl_b <= 520.0 and new_fwd.angle_to((_player_target.global_position - nxt_pos).normalized()) < 0.52:
			var launched: bool = bool(_player_target.call("launch_discord_missile_from", nxt_pos + new_fwd * (_extent * 0.6), self))
			if launched:
				_buzz_launch_cd = randf_range(20.0, 36.0)
				_state = "evade"
				_state_t = 2.2
				_barrel_roll_dir = 1.0 if randf() > 0.5 else -1.0
				_barrel_roll_vis = TAU * _barrel_roll_dir
				_evade_dir = (new_fwd * 0.52 + global_transform.basis.x * (_barrel_roll_dir * 0.74) + Vector3.UP * 0.42).normalized()

	# Progressive low-HP battle damage sparks/smoke trail so wounded fighters visibly smoke in dogfights!
	if hp < max_hp * 0.55 and _vfx != null and cam_a != null and is_instance_valid(cam_a):
		_dmg_smoke_cd -= delta
		if _dmg_smoke_cd <= 0.0:
			var d_cam_s: float = nxt_pos.distance_to(cam_a.global_position)
			if d_cam_s < 720.0:
				var dmg_sev: float = clampf(1.0 - (hp / maxf(1.0, max_hp * 0.55)), 0.0, 1.0)
				_dmg_smoke_cd = lerpf(0.36, 0.14, dmg_sev) * (1.45 if SquadronState.is_mobile_mode() else 1.0)
				var is_droid_c: bool = StarshipCrashFX.get_crash_archetype(ship_id) == "droid"
				var dmg_col := Color(0.34, 0.86, 1.0) if is_droid_c else Color(1.0, 0.48, 0.12)
				_vfx.spawn_explosion(nxt_pos - new_fwd * (_extent * 0.32), lerpf(0.26, 0.48, dmg_sev), dmg_col, false)
			else:
				_dmg_smoke_cd = 0.45

	_fire_cd -= delta
	_burst_cd = maxf(0.0, _burst_cd - delta)
	var ready_to_shoot: bool = (_burst_left > 0 and _burst_cd <= 0.0) or (_fire_cd <= 0.0)
	if ready_to_shoot and _vfx != null and _current_target != null and is_instance_valid(_current_target) and (_current_target.get("alive") == null or bool(_current_target.get("alive"))):
		var tpos_f: Vector3 = _current_target.call("get_hull_world_center") as Vector3 if _current_target.has_method("get_hull_world_center") else _current_target.global_position
		var dist_tf: float = nxt_pos.distance_to(tpos_f)
		var tgt_cloud_c: float = 0.0
		if _current_target.get("cloud_cover_density") != null:
			tgt_cloud_c = float(_current_target.get("cloud_cover_density"))
		var max_fire_d: float = 320.0 if tgt_cloud_c > 0.42 else (1380.0 if (in_player_form and _wing_form_is_capital) else (920.0 if in_player_form else 780.0))
		if dist_tf < max_fire_d:
			var tvel_f: Vector3 = Vector3.ZERO
			if _current_target.get("velocity_world") != null:
				tvel_f = _current_target.get("velocity_world")
			var base_ai_spd: float = ShipCatalog.get_ship_bolt_speed(ship_id) * (0.94 if in_player_form else 0.90)
			var b_spd_ai: float = base_ai_spd + maxf(0.0, velocity_world.dot(new_fwd)) * 0.75
			var lead_t_ai: float = ShipCatalog.solve_intercept_time(tpos_f - nxt_pos, tvel_f, b_spd_ai, 0.85)
			var aim_dir: Vector3 = (tpos_f + tvel_f * lead_t_ai - nxt_pos).normalized()
			var ang_to: float = new_fwd.angle_to(aim_dir)
			var fire_cone: float = 0.54 if in_player_form else (0.44 if _state == "rescue_player" else 0.34)
			if ang_to < fire_cone:
				if _burst_left <= 0:
					_burst_left = 3 if (_state == "rescue_player" or in_player_form) else mini(2, maxi(1, _burst_shots_cfg))
				_burst_left -= 1
				if _burst_left > 0:
					_burst_cd = 0.13 if (_state == "rescue_player" or in_player_form) else (0.16 if _flight_class == "interceptor" else 0.20)
				else:
					_fire_cd = (0.68 if _state == "rescue_player" else (randf_range(0.75, 1.30) if in_player_form else randf_range(1.45, 2.55))) * (1.45 if tgt_cloud_c > 0.42 else 1.0)
				var sp_mul: float = (0.48 if (_state == "rescue_player" or in_player_form) else (1.0 + tgt_cloud_c * 1.85)) * (1.85 if _panic_t > 0.0 else 1.0)
				var is_vs_player: bool = _current_target.is_in_group("player")
				var is_vs_capital: bool = _is_capital_or_subsystem_target(_current_target) or (in_player_form and _wing_form_is_capital)
				var diff_dmg: float = SquadronState.get_ai_damage_mult() if (is_vs_player and SquadronState.has_method("get_ai_damage_mult")) else 1.0
				var diff_acc: float = SquadronState.get_ai_accuracy_mult() if (is_vs_player and SquadronState.has_method("get_ai_accuracy_mult")) else 1.0
				sp_mul = sp_mul / maxf(0.45, diff_acc)
				var dmg: float = (5.5 * diff_dmg) if is_vs_player else (28.0 if _state == "rescue_player" else (18.0 if in_player_form else 14.0))
				if is_vs_capital and not is_vs_player:
					dmg *= AI_VS_CAPITAL_DMG_SCALE
				var muzzle_p: Vector3 = nxt_pos + new_fwd * (_extent * 0.50)
				var cm_n: Marker3D = null
				if not _cannon_markers.is_empty():
					cm_n = _cannon_markers[_cannon_i % _cannon_markers.size()]
					_cannon_i += 1
					if is_instance_valid(cm_n):
						muzzle_p = cm_n.global_position
				var bolt_d: Vector3
				if is_vs_player:
					_player_engage_shots += 1
					_player_engage_reset_t = 4.8
					bolt_d = compute_vs_player_shot_dir(muzzle_p, tpos_f, tvel_f, b_spd_ai, _player_engage_shots, sp_mul)
				else:
					var spread: Vector3 = Vector3(randf_range(-0.036, 0.036), randf_range(-0.028, 0.028), randf_range(-0.036, 0.036)) * sp_mul
					bolt_d = (aim_dir + spread).normalized()
				# Overeager enemy fighters can accidentally hit their own crossing squadmates!
				var allow_ff: bool = (not is_player_ally) and (_state == "chase" or _panic_t > 0.0 or _ai_archetype in ["imperial_tie", "cis_droid"])
				var fire_ion_shot: bool = _has_ion_weapons and _ion_fire_cd <= 0.0 and not is_vs_player
				if fire_ion_shot:
					_ion_fire_cd = randf_range(7.5, 13.0)
				var b_col: Color = Color(0.24, 0.86, 1.0) if fire_ion_shot else _laser_col
				_vfx.fire_bolt(muzzle_p, bolt_d, b_spd_ai, b_col, 1.12 if fire_ion_shot else 0.92, 1.02 if fire_ion_shot else 0.84, faction, dmg, false, null, self, allow_ff, fire_ion_shot)
				# Coordinated Capital-Ship Attack Run: settled wingmen also loose 1 proton torpedo alongside the player!
				if in_player_form and _wing_form_is_capital and not _wing_form_torp_fired and wf_slot_dist < 85.0 and dist_tf < 960.0 and _vfx.has_method("fire_torpedo"):
					_wing_form_torp_fired = true
					var t_col := Color(0.26, 0.86, 1.0) if faction == "alliance" else Color(1.0, 0.34, 0.16)
					var torp_p: Vector3 = nxt_pos + new_fwd * (_extent * 0.55)
					if not _torpedo_markers.is_empty() and is_instance_valid(_torpedo_markers[0]):
						torp_p = _torpedo_markers[0].global_position
					_vfx.fire_torpedo(torp_p, aim_dir, 430.0, t_col, faction, 95.0 * AI_VS_CAPITAL_DMG_SCALE, false, _current_target, "proton")
				if cam_a != null and is_instance_valid(cam_a):
					var fire_cam_d: float = nxt_pos.distance_to(cam_a.global_position)
					if cm_n != null and fire_cam_d < 450.0:
						_vfx.spawn_muzzle_flash(cm_n, Vector3.ZERO, b_col, clampf(_extent / 12.0, 0.65, 1.25))
					if fire_cam_d < 420.0 and _laser_sfx_cd <= 0.0:
						FlightAudio.play_laser_3d(muzzle_p, ship_id, -5.5)
						_laser_sfx_cd = 0.20
			else:
				_burst_left = 0
				_fire_cd = 0.25
		else:
			_burst_left = 0
			_fire_cd = 0.35

func _is_capital_or_subsystem_target(tgt: Node3D) -> bool:
	if tgt == null or not is_instance_valid(tgt):
		return false
	if tgt is SquadronCapital:
		return true
	if tgt.get("parent_cap") != null or tgt.get("is_shield_gen") != null:
		return true
	if tgt.has_method("get_alive_subsystems"):
		return true
	return false

func new_fwd_fallback(v: Vector3) -> Vector3:
	return v.normalized() if v.length_squared() > 0.001 else Vector3.FORWARD
