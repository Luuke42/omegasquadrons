class_name PlayerStarfighter
extends Node3D

# Superior-feel 6DOF starfighter controller surpassing both order42 & Battlefront II (2017):
# - Fluid mouse virtual-stick steering (nonlinear precision curve) + keyboard + full gamepad
# - Sweet-spot combat throttle agility curve (peak 1.28x turn rate around 45-60% throttle)
# - Boost-drift power slide (decouples velocity vector from nose for crisp snap-180 turns)
# - Spring-damped angular momentum with zero jitter, subtle G-force sway & laser recoil
# - Weapon heat, overheat cooling, Fire-Link toggle (U: SINGLE/DUAL/QUAD) with sfoils SFX
# - Auto-target lock-on with lead point calculation & homing proton torpedoes
# - Continuous dynamic per-ship FotG/Open-Galaxy engine hum & laser SFX

signal player_hit_enemy()
signal player_destroyed()
signal player_respawned()
signal player_damaged(amount: float)
signal bolt_emitted(origin: Vector3, dir: Vector3, col: Color)
signal hud_notice(msg: String, col: Color, dur: float)
signal ion_stunned(dur: float)
signal tow_cable_requested(player_node: Node3D)
signal camera_mode_changed(mode_idx: int)
signal respawn_choice_needed()
signal hud_visibility_toggle_requested()

const REAR_TURRET_SHIPS: Array[String] = [
	"laat", "uwing", "ywing", "btlb_ywing", "arc170",
	"lambda", "sentinel_shuttle", "nu_shuttle", "cis_shuttle", "t6_shuttle",
	"tie_reaper", "falcon", "ghost", "yt2400", "vt49",
	"ebon_hawk", "moldycrow", "ravenclaw", "punishing_one", "mist_hunter",
	"vong_gunship", "fo_tie_sf"
]

const DORSAL_TURRET_SHIPS: Array[String] = [
	"ywing", "btlb_ywing", "falcon", "ghost", "yt2400",
	"vt49", "ebon_hawk", "laat", "uwing", "moldycrow",
	"ravenclaw", "punishing_one", "mist_hunter", "vong_gunship", "fo_tie_sf"
]

const CLOAK_SHIMMER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_back;
uniform vec3 cloak_col : source_color = vec3(0.28, 0.86, 1.0);
uniform float pulse = 0.5;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres = pow(1.0 - ndv, 2.2);
	float scan = 0.78 + 0.22 * sin(TIME * 14.0 + FRAGCOORD.y * 0.18);
	float a = clamp((0.08 + fres * 0.46) * scan * (0.85 + 0.15 * pulse), 0.05, 0.58);
	ALBEDO = cloak_col * (0.65 + fres * 1.65);
	ALPHA = a;
}
"""

const DIEGETIC_HUD_SCR := preload("res://scripts/flight/cockpit_diegetic_hud.gd")
const LAYER_WORLD: int = 1
const LAYER_P1_COCKPIT: int = 2
const LAYER_P2_COCKPIT: int = 4
const LAYER_P1_EXT: int = 8
const LAYER_P2_EXT: int = 16
const LAYER_P1_CK_EXT: int = 32
const LAYER_P2_CK_EXT: int = 64

const HEADLIGHT_CONE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
uniform vec3 beam_col : source_color = vec3(0.84, 0.94, 1.0);
uniform float cone_len = 85.0;
uniform float intensity = 0.42;
varying float v_along;

void vertex() {
	v_along = clamp(0.5 - VERTEX.y / max(cone_len, 0.001), 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float near_fade = smoothstep(0.0, 0.06, v_along);
	float far_fade = pow(clamp(1.0 - v_along, 0.0, 1.0), 2.1);
	float edge_fade = pow(ndv, 1.55);
	float a = near_fade * far_fade * edge_fade;
	ALBEDO = beam_col * intensity;
	ALPHA = clamp(a, 0.0, 1.0);
}
"""

var player_index: int = 0
var input_device: String = "auto" # "auto", "kbm", "kb2", "pad0", "pad1", "pad2", "pad3"
var enable_engine_audio: bool = true
var _external_cam_vp: Viewport = null
var _pad_dpad_up_prev: bool = false
var _pad_dpad_down_prev: bool = false
var _pad_dpad_left_prev: bool = false
var _pad_dpad_right_prev: bool = false
var _pad_l3_prev: bool = false
var _pad_select_prev: bool = false
var _pad_link_prev: bool = false
var _pad_r3_prev: bool = false
var _kbm_prev: Dictionary = {}
var _kb2_prev: Dictionary = {}
var ship_id: String = "xwing"
var display_name: String = "T-65B X-Wing"
var faction: String = "alliance"
var alive: bool = true
var hit_radius: float = 8.5
var spawn_invuln_t: float = 0.0
var respawn_timer: float = 0.0
var await_external_respawn: bool = false
var _respawn_choice_emitted: bool = false
var paused: bool = false
var suppress_cam_update: bool = false
var headlights_enabled: bool = false
var _eng_light: OmniLight3D = null
var _headlight_spot: SpotLight3D = null
var _headlight_fill: SpotLight3D = null
var _headlight_cones: Array[MeshInstance3D] = []
var _cam_prof: Dictionary = {}
var _in_preview: bool = false
var _cam_look_mode: String = "normal"
var _free_orbit_active: bool = false
var _free_orbit_yaw: float = 0.62
var _free_orbit_pitch: float = 0.24
var _chase_init: bool = false
var _chase_fwd: Vector3 = Vector3.FORWARD
var _chase_up: Vector3 = Vector3.UP
var _chase_back: float = 16.0
var _chase_height: float = 3.0
var _chase_side: float = 0.0
var _shake_mag: float = 0.0
var _shake_smooth: float = 0.0
var _shake_time: float = 0.0
var _hit_spring_pos: Vector3 = Vector3.ZERO
var _hit_spring_vel: Vector3 = Vector3.ZERO
var _hit_roll_pos: float = 0.0
var _hit_roll_vel: float = 0.0
var _hit_dir_toggle: float = 1.0
var _hit_sfx_cd: float = 0.0
var _fov_punch: float = 0.0
var _smoke_cd: float = 0.0
var _collision_cd: float = 0.0
var _gear_deploy_t: float = 0.0
var _gear_retract_delay: float = 0.0
var _gear_sfx_played: bool = false
var _rear_turret_cd: float = 0.65
var _wing_trails: WingtipTrails = null
var cloud_cover_density: float = 0.0
var _base_cloud_cover_density: float = 0.0
var tow_cable_active: bool = false
var _desktop_cockpit: Node3D = null
var _desktop_cockpit_ext: Node3D = null
var _diegetic_hud: Node3D = null
var _ck_dash_light: OmniLight3D = null
var _ck_muzzle_light: OmniLight3D = null
var _ck_alert_light: OmniLight3D = null
var _ck_sun_light: SpotLight3D = null
var _ck_rim_light: OmniLight3D = null
var _ck_spec_light: OmniLight3D = null
var _ck_sun_energy: float = 2.0
var _ck_muzzle_flash: float = 0.0
var _ck_muzzle_col: Color = Color(1.0, 0.24, 0.18)
var _ck_alert_flash: float = 0.0
var _ck_alert_smooth: float = 0.0
var _ck_alert_col: Color = Color(0.24, 0.88, 1.0)
var _ck_glass_hits: int = 0
var _ck_glass_damage: float = 0.0
var _ck_hit_crack_flash: float = 0.0
var _cached_sun_light: DirectionalLight3D = null
var _cached_world_env: WorldEnvironment = null
var _cached_sky_col: Color = Color(0.49, 0.72, 0.92)
var _sun_lookup_done: bool = false
var _last_hull_dmg_frac: float = -1.0
var _crash_fx: StarshipCrashFX = null
var _crash_in_space: bool = false
var _crash_floor_y: float = -135.0
var _crash_is_water: bool = false
var _map_bounds_enabled: bool = false
var _map_bounds_min: Vector3 = Vector3(-2600.0, -600.0, -3000.0)
var _map_bounds_max: Vector3 = Vector3(2600.0, 4600.0, 2200.0)
var _map_bounds_center: Vector3 = Vector3(0.0, 130.0, -600.0)
var _map_turnback_t: float = 0.0
var _map_turnback_notice_cd: float = 0.0
var _death_wreck: Node3D = null
var _cockpit_sway_x: float = 0.0
var _cockpit_sway_y: float = 0.0
var _cockpit_sway_roll: float = 0.0
var _last_use_ck: bool = false
var _cam_blend_t: float = 1.0
var _cam_blend_dur: float = 0.24
var _cam_from_local_pos: Vector3 = Vector3.ZERO
var _cam_from_local_basis: Basis = Basis.IDENTITY
var _cam_from_fov: float = 64.0
var _orbit_local_off: Vector3 = Vector3.ZERO
var _orbit_local_init: bool = false
var _death_cam_t: float = 0.0
var _death_cam_angle: float = 0.0
var _death_cam_start_pos: Vector3 = Vector3.ZERO
var cam_user_switched: bool = false
var _atmo_bank_enabled: bool = true
var _last_yaw_cmd: float = 0.0
var _last_pitch_cmd: float = 0.0
var _last_roll_in: float = 0.0
var _captured_mouse_used: bool = false
var _mouse_idle_decay: bool = true
var speed: float = 96.0
var base_speed: float = 124.0
var boost_speed: float = 228.0
var agility: float = 1.18
var roll_speed: float = 3.4
var throttle: float = 0.62
var hull: float = 140.0
var max_hull: float = 140.0
var shield: float = 110.0
var max_shield: float = 110.0
var laser_color: Color = Color(1.0, 0.22, 0.16)
var fire_cd_base: float = 0.092
var heat_per_shot: float = 0.044
var barrel_count: int = 2
var fire_link_mode: int = 1
var weapon_heat: float = 0.0
var overheated: bool = false
var ability_slots: Array[String] = ["repair", "boost", "torpedo"]
var ability_cd: Array[float] = [0.0, 0.0, 0.0]
var boost_t: float = 0.0
var rapid_fire_t: float = 0.0
var _missile_ripple_left: int = 0
var _missile_ripple_cd: float = 0.0
var _missile_ripple_idx: int = 0
var _cloak_t: float = 0.0
var _cloak_active: bool = false
var _cloak_pulse_cd: float = 0.0
var _cloak_saved_mats: Array[Dictionary] = []
var _cloak_mat: ShaderMaterial = null
var _force_reflex_t: float = 0.0
var _turret_overdrive_t: float = 0.0
var _shield_overcharge_t: float = 0.0
var _evade_jammer_t: float = 0.0
var _jammer_pulse_cd: float = 0.0
var fire_cd: float = 0.0
var _pad_l1_prev: bool = false
var _pad_r1_prev: bool = false
var _pad_chord_slot: int = -1
var _pad_chord_timer: float = 0.0
var _pad_chord_consumed: bool = false
const CHORD_WINDOW: float = 0.09
const TOUCH_AUTO_AIM_CONE_RAD: float = 0.18326 # ~10.5 deg touch auto-aim cone
var cam_mode: int = 0
var spawn_pos: Vector3 = Vector3(0.0, 125.0, 420.0)
var locked_target: Node3D = null
var lock_progress: float = 0.0
var missile_seeking: bool = false
var missile_seek_slot: int = -1
var missile_seek_target: Node3D = null
var missile_lock_progress: float = 0.0
var _missile_seek_timeout: float = 0.0
var _missile_ripple_locked_target: Node3D = null
var drift_factor: float = 0.0
var zooming: bool = false
var aim_stick: Vector2 = Vector2.ZERO
var touch_yaw: float = 0.0
var touch_pitch: float = 0.0
var touch_roll: float = 0.0
var touch_throttle: float = -1.0
var touch_fire: bool = false
var touch_zoom: bool = false
var touch_walk_fwd: float = 0.0
var _touch_orbit_delta: Vector2 = Vector2.ZERO
var velocity_world: Vector3 = Vector3.ZERO
var _targets_ref: Array[Node3D] = []

var camera: Camera3D
var vr_rig: VrCockpitRig = null
var _model: Node3D
var _vfx: SpaceVFX
var _ang_vel: Vector3 = Vector3.ZERO
var _vel_dir: Vector3 = Vector3.FORWARD
var _bank_vis: float = -0.14
var _cannon_i: int = 0
var _extent: float = 12.0
var _elapsed: float = 0.0
var _touched_input: bool = false
var _lock_was_ready: bool = false
var _recoil: float = 0.0
var _shield_regen_delay: float = 0.0
var _atmo_reentry: float = 0.0
var _atmo_turb: float = 0.0
var _dive_slipstream: float = 0.0
var _atmo_ascent: float = 0.0
var _atmo_blend_live: float = 1.0
var _dust_mm: MultiMeshInstance3D = null
var _dust_offsets: Array[Vector3] = []

# Articulated S-Foil / Wing Folding state & real cannon/torpedo markers
var _wing_pivots: Array[Dictionary] = []
var _wings_folded: bool = false
var _wings_want_prev: bool = false
var _wings_fold_t: float = 0.0
var _vulture_anim: VultureAnimator = null
var _vulture_t: float = 0.0
var _vulture_walking: bool = false
var _walk_normal: Vector3 = Vector3.UP
var _walk_surface_body: Node3D = null
var _walk_head_yaw: float = 0.0
var _walk_speed_cur: float = 0.0
var _walk_yaw_vel: float = 0.0
var _walk_foot_clear: float = 2.6
var _model_walker_foot_y: float = 2.6
var _walk_gait_phase: float = 0.0
var _cannon_markers: Array[Marker3D] = []
var _torpedo_markers: Array[Marker3D] = []
var _torp_i: int = 0
var _pad_y_prev: bool = false

# Live rotating astromech dome runtime
var _astromech_dome: Node3D = null
var _astro_base_yaw: float = 0.0
var _astro_hold_t: float = 2.0
var _astro_target_yaw: float = 0.0
var _astro_rng := RandomNumberGenerator.new()

# Episode III Buzz Droid Discord Missile Swarm & Astromech Head Pop-Off
const BUZZ_SHIPS: Array[String] = ["eta2_anakin", "eta2_obiwan", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau", "arc170"]
const BUZZ_DROID_GLB_PATH: String = "res://assets/env/buzz_droid_aaa.glb"
const DISCORD_MISSILE_GLB_PATH: String = "res://assets/env/discord_missile_aaa.glb"
static var _buzz_droid_scene: PackedScene = null
static var _discord_missile_scene: PackedScene = null
var _buzz_next_timer: float = 60.0
var _buzz_missile_node: Node3D = null
var _buzz_missile_t: float = 0.0
var _buzz_missile_active: bool = false
var _buzz_missile_from: Vector3 = Vector3.ZERO
var _buzz_missile_to: Vector3 = Vector3.ZERO
var _buzz_droids: Array[Dictionary] = []
var _buzz_cockpit_droids: Array[Dictionary] = []
var _buzz_head_popped: bool = false
var _buzz_head_delay: float = 0.0
var _buzz_sfx_cd: float = 0.0
var _buzz_vfx_cd: float = 0.0
var _buzz_roll_accum: float = 0.0
var _buzz_preview_mode: bool = false
var _detached_debris: Array[Dictionary] = []
var _buzz_socket_arc: Node3D = null
var _ion_stun_t: float = 0.0

func _ready() -> void:
	# Update player ship & camera strictly BEFORE AI (-8), HyperspaceArrival (-5), battle scene (5), and FlightHUD (10)
	process_priority = -10

func setup(p_ship_id: String, p_faction: String, p_vfx: SpaceVFX) -> void:
	ship_id = p_ship_id
	faction = p_faction
	_vfx = p_vfx
	var spec := ShipCatalog.get_ship(p_ship_id)
	display_name = str(spec["name"])
	base_speed = float(spec.get("speed", 124.0))
	boost_speed = float(spec.get("boost_speed", base_speed * 1.85))
	agility = float(spec.get("agility", 1.18))
	roll_speed = float(spec.get("roll_speed", 3.4))
	fire_cd_base = float(spec.get("fire_cd", 0.092))
	heat_per_shot = float(spec.get("heat_per_shot", 0.044))
	barrel_count = int(spec.get("barrels", 2))
	fire_link_mode = 1 if barrel_count >= 2 else 0
	var raw_ab: Array = spec.get("abilities", ["repair", "boost", "torpedo"])
	ability_slots.clear()
	for si in range(3):
		ability_slots.append(str(raw_ab[si]))
	rapid_fire_t = 0.0
	_reset_ability_runtime_state()
	speed = base_speed * throttle
	max_hull = float(spec["hull"])
	hull = max_hull
	max_shield = float(spec["shield"])
	shield = max_shield
	laser_color = spec["laser"]
	_extent = float(spec["extent"])
	hit_radius = maxf(6.5, _extent * 0.52)
	alive = true
	spawn_invuln_t = 2.5
	respawn_timer = 0.0
	_cam_prof = ShipCatalog.get_chase_camera_profile(ship_id)
	var prof_back: float = float(_cam_prof.get("back", 1.42))
	var prof_h: float = float(_cam_prof.get("height", 0.26))
	var prof_look_up: float = float(_cam_prof.get("look_up", 0.08))
	_vel_dir = -global_transform.basis.z
	_chase_fwd = _vel_dir
	_chase_up = global_transform.basis.y
	_chase_back = _extent * prof_back
	_chase_height = _extent * prof_h
	_chase_init = false

	_model = ShipCatalog.instantiate_glb(str(spec["glb"]), _extent, float(spec.get("rot_y", 180.0)), true, spec, true)
	add_child(_model)
	_set_visual_layers(_model, _ext_layer())
	_sync_hull_damage_visual(true)
	_cache_wing_nodes()
	var m_dict: Dictionary = ShipCatalog.attach_muzzle_markers(_model, _wing_pivots, ship_id, _extent)
	_cannon_markers.clear()
	for cm in m_dict.get("cannons", []):
		_cannon_markers.append(cm as Marker3D)
	_torpedo_markers.clear()
	for tm in m_dict.get("torpedoes", []):
		_torpedo_markers.append(tm as Marker3D)
	_torp_i = 0
	if _cannon_markers.size() > barrel_count:
		barrel_count = _cannon_markers.size()
	_wings_folded = false
	_wings_want_prev = false
	_wings_fold_t = 0.0
	if ShipCatalog.has_landing_gear(_model):
		if not SquadronState.arriving_from_hyperspace:
			_gear_deploy_t = 1.0
			_gear_retract_delay = 0.25
			_gear_sfx_played = false
			ShipCatalog.set_landing_gear_state(_model, 1.0)
		else:
			_gear_deploy_t = 0.0
			_gear_retract_delay = 0.0
			_gear_sfx_played = true
			ShipCatalog.set_landing_gear_state(_model, 0.0)
	else:
		_gear_deploy_t = 0.0
		_gear_retract_delay = 0.0
		_gear_sfx_played = true
	_astro_rng.randomize()
	_astromech_dome = ShipCatalog.find_astromech_dome(_model)
	if _astromech_dome != null:
		_astro_base_yaw = _astromech_dome.rotation.y
		_astro_target_yaw = 0.0
		_astro_hold_t = _astro_rng.randf_range(2.2, 5.4)
	_buzz_next_timer = randf_range(38.0, 82.0)
	_clear_buzz_state()

	# Calibrated engine rim light (ZERO volumetric fog blowout & subtle hull wash)
	_eng_light = OmniLight3D.new()
	var ec: Color = spec.get("engine", Color(1.0, 0.16, 0.44))
	_eng_light.light_color = ec
	_eng_light.light_energy = 0.45
	_eng_light.omni_range = _extent * 0.75
	_eng_light.light_volumetric_fog_energy = 0.0
	_eng_light.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.35)) * _extent + _extent * 0.16)
	add_child(_eng_light)

	# Lightweight Battlefront II speed-dust streaks wrapping around the player
	_build_speed_dust()
	_set_visual_layers(_dust_mm, _ext_layer() | _cockpit_layer())
	_build_headlights()

	# Dynamic 3D wingtip contrail ribbons
	_wing_trails = WingtipTrails.new()
	_wing_trails.name = "WingtipTrails"
	add_child(_wing_trails)
	_wing_trails.setup(ship_id, _extent, Color(0.76, 0.92, 1.0) if faction == "alliance" else Color(0.68, 0.98, 0.80), _model)
	_wing_trails.set_atmosphere_active(_atmo_bank_enabled)
	_set_visual_layers(_wing_trails, _ext_layer())

	cam_mode = SquadronState.p2_cam_mode if player_index == 1 else SquadronState.default_cam_mode
	camera = Camera3D.new()
	camera.fov = 62.0
	camera.far = 85000.0
	add_child(camera)
	if not VRManager.is_vr_or_preview():
		camera.top_level = (_external_cam_vp == null)
		_sync_camera_mode_state(true)
		if cam_mode != 2:
			var init_is_close: bool = (cam_mode == 1)
			var init_back: float = float(_cam_prof.get("close_back", 0.92)) if init_is_close else prof_back
			var init_h: float = float(_cam_prof.get("close_height", 0.17)) if init_is_close else prof_h
			var init_fwd := -global_transform.basis.z
			var init_up := global_transform.basis.y
			var init_pos := global_position - init_fwd * (_extent * init_back) + init_up * (_extent * init_h) + global_transform.basis.x * (_extent * 0.14)
			camera.look_at_from_position(init_pos, global_position + init_fwd * (_extent * 5.2) + init_up * (_extent * prof_look_up), init_up)
			_chase_init = true
			_chase_fwd = init_fwd
			_chase_up = init_up
			_chase_back = _extent * init_back
			_chase_height = _extent * init_h
			_chase_side = _extent * 0.14
	else:
		camera.top_level = false
		camera.position = Vector3(_extent * 0.14, _extent * prof_h, _extent * prof_back)
		camera.look_at_from_position(camera.position, Vector3(0.0, _extent * prof_look_up, -_extent * 2.5), Vector3.UP)

	if enable_engine_audio and not SquadronState.hyperspace_prestaging:
		FlightAudio.start_engine(ship_id)
	if not VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.connect(_on_vr_state_changed)
	if not VRManager.recenter_requested.is_connected(_on_vr_recenter):
		VRManager.recenter_requested.connect(_on_vr_recenter)
	if VRManager.is_vr_or_preview():
		_enable_cockpit_rig()

func _uses_kbm() -> bool:
	return input_device == "auto" or input_device == "kbm"

func _uses_kb2() -> bool:
	return input_device == "kb2"

func _get_joy_id() -> int:
	if input_device == "auto":
		var pads := Input.get_connected_joypads()
		return int(pads[0]) if not pads.is_empty() else 0
	if input_device.begins_with("pad"):
		return int(input_device.substr(3))
	return -1

func _key_just(code: Key, cache: Dictionary) -> bool:
	var now: bool = Input.is_key_pressed(code)
	var prev: bool = bool(cache.get(code, false))
	cache[code] = now
	return now and not prev

func set_input_device(dev_id: String) -> void:
	input_device = dev_id
	aim_stick = Vector2.ZERO
	_kbm_prev.clear()
	_kb2_prev.clear()
	_pad_l1_prev = false
	_pad_r1_prev = false
	_pad_y_prev = false
	_pad_dpad_up_prev = false
	_pad_dpad_down_prev = false
	_pad_dpad_left_prev = false
	_pad_dpad_right_prev = false
	_pad_l3_prev = false
	_pad_select_prev = false
	_pad_link_prev = false
	_pad_r3_prev = false
	_pad_chord_slot = -1
	_pad_chord_timer = 0.0
	_pad_chord_consumed = false

func _ext_layer() -> int:
	return LAYER_P2_EXT if player_index == 1 else LAYER_P1_EXT

func _cockpit_layer() -> int:
	return LAYER_P2_COCKPIT if player_index == 1 else LAYER_P1_COCKPIT

func _cockpit_ext_layer() -> int:
	return LAYER_P2_CK_EXT if player_index == 1 else LAYER_P1_CK_EXT

func _other_ext_layer() -> int:
	return LAYER_P1_EXT if player_index == 1 else LAYER_P2_EXT

func _set_visual_layers(node: Node, mask: int) -> void:
	if node == null:
		return
	if node is VisualInstance3D:
		(node as VisualInstance3D).layers = mask
	for ch in node.get_children():
		_set_visual_layers(ch, mask)

func attach_camera_to_viewport(vp: Viewport) -> void:
	if camera == null or vp == null:
		return
	_external_cam_vp = vp
	if camera.get_parent() != null:
		camera.get_parent().remove_child(camera)
	vp.add_child(camera)
	camera.top_level = false
	camera.current = true
	_chase_init = false
	_orbit_local_init = false
	_sync_camera_mode_state(true)

func _exit_tree() -> void:
	if _external_cam_vp != null and camera != null and is_instance_valid(camera):
		camera.queue_free()
		camera = null
	if VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.disconnect(_on_vr_state_changed)
	if VRManager.recenter_requested.is_connected(_on_vr_recenter):
		VRManager.recenter_requested.disconnect(_on_vr_recenter)

func _on_vr_state_changed(active: bool, preview_mode: bool) -> void:
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		_headlight_spot.shadow_enabled = (not (active or preview_mode)) and (not SquadronState.is_mobile_mode())
	if active or preview_mode:
		if vr_rig == null:
			_enable_cockpit_rig()
		else:
			vr_rig.set_xr_camera_active(active)
			if camera != null:
				camera.current = not active
	else:
		_disable_cockpit_rig()

func _on_vr_recenter() -> void:
	if vr_rig != null and vr_rig.xr_origin != null:
		vr_rig.xr_origin.position = vr_rig.cockpit_eye

func _enable_cockpit_rig() -> void:
	if vr_rig != null:
		return
	if _model != null:
		_model.visible = false
	vr_rig = VrCockpitRig.new()
	vr_rig.name = "VrCockpitRig"
	add_child(vr_rig)
	vr_rig.setup(ship_id, self)
	_set_visual_layers(vr_rig, _cockpit_layer())
	if vr_rig.xr_cam != null:
		vr_rig.xr_cam.cull_mask = LAYER_WORLD | _cockpit_layer() | _other_ext_layer()
	if camera != null:
		camera.cull_mask = LAYER_WORLD | _cockpit_layer() | _cockpit_ext_layer() | _other_ext_layer()
		camera.top_level = false
		camera.near = 0.04
		camera.far = 85000.0
		camera.fov = 92.0
		camera.position = vr_rig.cockpit_eye
		camera.rotation = Vector3.ZERO
		camera.current = not VRManager.vr_active

func _disable_cockpit_rig() -> void:
	if vr_rig != null:
		vr_rig.queue_free()
		vr_rig = null
	if camera != null:
		camera.top_level = (_external_cam_vp == null)
		camera.near = 0.08
		camera.fov = 64.0
		camera.current = true
	_sync_camera_mode_state(true)

func get_active_camera() -> Camera3D:
	if VRManager.vr_active and vr_rig != null and vr_rig.xr_cam != null:
		return vr_rig.xr_cam
	return camera

func set_enemy_targets(list: Array[Node3D]) -> void:
	_targets_ref = list
	_bind_target_kill_signals()

func _bind_target_kill_signals() -> void:
	for t in _targets_ref:
		if t != null and is_instance_valid(t) and t.has_signal("destroyed"):
			if not t.is_connected("destroyed", _on_target_destroyed):
				t.connect("destroyed", _on_target_destroyed)

func _on_target_destroyed(_unit: Variant = null, by_player: bool = false) -> void:
	if by_player and alive:
		trigger_astromech_alert()

func notify_kill() -> void:
	if alive:
		trigger_astromech_alert()

func trigger_astromech_alert() -> void:
	if _astromech_dome == null or not is_instance_valid(_astromech_dome):
		return
	var dir_sign: float = -1.0 if _astro_target_yaw >= 0.0 else 1.0
	if absf(_astro_target_yaw) < 0.15:
		dir_sign = -1.0 if _astro_rng.randf() < 0.5 else 1.0
	_astro_target_yaw = deg_to_rad(dir_sign * 135.0)
	_astro_hold_t = _astro_rng.randf_range(1.2, 2.2)

func _update_astromech(delta: float) -> void:
	if _astromech_dome == null or not is_instance_valid(_astromech_dome) or _buzz_head_popped:
		return
	var desired_yaw: float = _astro_base_yaw + _astro_target_yaw
	var cur_yaw: float = _astromech_dome.rotation.y
	if absf(desired_yaw - cur_yaw) > 0.004:
		_astromech_dome.rotation.y = move_toward(cur_yaw, desired_yaw, 3.2 * delta)
	else:
		_astromech_dome.rotation.y = desired_yaw
		_astro_hold_t -= delta
		if _astro_hold_t <= 0.0:
			_astro_hold_t = _astro_rng.randf_range(2.2, 5.4)
			_astro_target_yaw = deg_to_rad(_astro_rng.randf_range(-115.0, 115.0))

func set_atmosphere_feel(reentry: float, turb: float, slipstream: float, ascent: float = 0.0, atmo_blend: float = -1.0) -> void:
	_atmo_reentry = clampf(reentry, 0.0, 1.0)
	_atmo_turb = clampf(turb, 0.0, 1.0)
	_dive_slipstream = clampf(slipstream, 0.0, 1.0)
	_atmo_ascent = clampf(ascent, 0.0, 1.0)
	if atmo_blend >= 0.0:
		_atmo_blend_live = clampf(atmo_blend, 0.0, 1.0)
		var want_atmo_bank: bool = _atmo_blend_live >= 0.42
		if _atmo_bank_enabled != want_atmo_bank:
			set_atmo_bank_enabled(want_atmo_bank)
	if _desktop_cockpit != null and _desktop_cockpit.visible and (not is_processing() or _in_preview):
		_sync_curved_cockpit_glass(_desktop_cockpit)

func set_cloud_cover_density(density: float) -> void:
	_base_cloud_cover_density = clampf(density, 0.0, 1.0)
	_refresh_effective_cloud_cover()

func _refresh_effective_cloud_cover() -> void:
	var stealth_cov: float = 0.96 if _cloak_active else (0.78 if _evade_jammer_t > 0.0 else 0.0)
	cloud_cover_density = maxf(_base_cloud_cover_density, stealth_cov)
	if _wing_trails != null:
		_wing_trails.set_cloud_humidity(_base_cloud_cover_density)

func get_fire_link_label() -> String:
	var eff_barrels: int = maxi(barrel_count, _cannon_markers.size())
	if eff_barrels >= 4:
		if fire_link_mode == 0: return "SINGLE"
		if fire_link_mode == 1: return "DUAL"
		return "QUAD" if eff_barrels == 4 else "ALL"
	if eff_barrels >= 2:
		return "SINGLE" if fire_link_mode == 0 else "LINKED"
	return "SINGLE"

func toggle_fire_link() -> void:
	var eff_barrels: int = maxi(barrel_count, _cannon_markers.size())
	if eff_barrels < 2:
		return
	var max_modes := 3 if eff_barrels >= 4 else 2
	fire_link_mode = (fire_link_mode + 1) % max_modes
	FlightAudio.play_sfx("ui_switch", -11.0)
	hud_notice.emit("FIRE MODE: " + get_fire_link_label(), Color(0.72, 0.92, 1.0), 1.4)

func _has_foldable_combat_wings() -> bool:
	if ShipCatalog.is_landing_only_wing_ship(ship_id):
		return false
	return not _wing_pivots.is_empty()

func toggle_wings_fold() -> void:
	if _vulture_anim != null:
		if _vulture_walking:
			_exit_vulture_walker_mode(false)
			return
		var hit: Dictionary = _probe_vulture_landing_surface(85.0)
		if not hit.is_empty():
			_enter_vulture_walker_mode(hit["position"] as Vector3, hit["normal"] as Vector3, hit.get("collider", null) as Node3D)
			return
		_wings_folded = false
		hud_notice.emit("APPROACH HULL OR GROUND TO LAND", Color(1.0, 0.80, 0.36), 1.8)
		return
	if ShipCatalog.is_landing_only_wing_ship(ship_id):
		_wings_folded = false
		hud_notice.emit("WINGS FOLD ONLY WHEN LANDING", Color(0.84, 0.92, 1.0), 1.6)
		return
	if _wing_pivots.is_empty():
		return
	_wings_folded = not _wings_folded
	FlightAudio.play_sfx("sfoils", -9.5)
	if _wings_folded:
		hud_notice.emit("S-FOILS LOCKED (CLOSED - FASTER HEAT)", Color(1.0, 0.72, 0.28), 1.8)
	else:
		hud_notice.emit("S-FOILS LOCKED IN ATTACK POSITION", Color(0.55, 0.92, 1.0), 1.6)
	if _buzz_droids.size() > 0 or _buzz_missile_active:
		shake_off_buzz_droids("wings")

func is_vulture_walking() -> bool:
	return _vulture_walking

func _align_basis_to_normal(surf_normal: Vector3, ref_fwd: Vector3) -> Basis:
	var up_v: Vector3 = surf_normal.normalized()
	if up_v.length_squared() < 0.001:
		up_v = Vector3.UP
	var fwd_proj: Vector3 = ref_fwd - up_v * ref_fwd.dot(up_v)
	if fwd_proj.length_squared() < 0.001:
		var fallback: Vector3 = Vector3.FORWARD if absf(up_v.dot(Vector3.FORWARD)) < 0.92 else Vector3.RIGHT
		fwd_proj = fallback - up_v * fallback.dot(up_v)
	var fwd_v: Vector3 = fwd_proj.normalized()
	var right_v: Vector3 = fwd_v.cross(up_v).normalized()
	var back_v: Vector3 = right_v.cross(up_v).normalized()
	return Basis(right_v, up_v, back_v).orthonormalized()

func _probe_vulture_landing_surface(max_dist: float) -> Dictionary:
	var best_hit: Dictionary = {}
	var best_d2: float = max_dist * max_dist + 1.0
	var origin: Vector3 = global_position
	var w3d: World3D = get_world_3d() if is_inside_tree() else null
	var dss: PhysicsDirectSpaceState3D = w3d.direct_space_state if w3d != null else null
	if dss != null:
		var dirs: Array[Vector3] = [
			-global_transform.basis.y.normalized(),
			-Vector3.UP,
			(-global_transform.basis.y - global_transform.basis.z * 0.45).normalized(),
		]
		for d_vec in dirs:
			if d_vec.length_squared() < 0.001:
				continue
			var q: PhysicsRayQueryParameters3D = PhysicsRayQueryParameters3D.create(origin, origin + d_vec * max_dist, 2)
			q.collide_with_areas = false
			q.collide_with_bodies = true
			var hit: Dictionary = dss.intersect_ray(q)
			if not hit.is_empty():
				var hpos: Vector3 = hit.get("position", origin) as Vector3
				var hnorm: Vector3 = hit.get("normal", Vector3.UP) as Vector3
				if hnorm.length_squared() < 0.001:
					hnorm = -d_vec
				elif hnorm.dot(d_vec) > 0.0:
					hnorm = -hnorm
				var d2: float = origin.distance_squared_to(hpos)
				if d2 < best_d2:
					best_d2 = d2
					best_hit = {
						"position": hpos,
						"normal": hnorm.normalized(),
						"collider": hit.get("collider", null) as Node3D,
					}
	if best_hit.is_empty():
		if not _crash_in_space and not _crash_is_water and global_position.y <= _crash_floor_y + max_dist:
			best_hit = {
				"position": Vector3(global_position.x, _crash_floor_y, global_position.z),
				"normal": Vector3.UP,
				"collider": null,
			}
	return best_hit

func _enter_vulture_walker_mode(hit_pos: Vector3, hit_norm: Vector3, hit_col: Node3D = null) -> void:
	_vulture_walking = true
	_wings_folded = true
	_wings_want_prev = true
	_walk_normal = hit_norm.normalized() if hit_norm.length_squared() > 0.001 else Vector3.UP
	_walk_surface_body = hit_col
	_walk_head_yaw = 0.0
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_foot_clear = _model_walker_foot_y if _model_walker_foot_y > 0.5 else maxf(1.2, _extent * 0.34)
	_ang_vel = Vector3.ZERO
	_bank_vis = 0.0
	if _model != null:
		_model.rotation.z = 0.0
	boost_t = 0.0
	drift_factor = 0.0
	speed = 0.0
	velocity_world = Vector3.ZERO
	var cur_fwd: Vector3 = -global_transform.basis.z
	global_transform.basis = _align_basis_to_normal(_walk_normal, cur_fwd)
	global_position = hit_pos + _walk_normal * _walk_foot_clear
	_vel_dir = -global_transform.basis.z
	if _wing_trails != null:
		_wing_trails.clear_trails()
	FlightAudio.play_sfx("sfoils", -9.0)
	hud_notice.emit("WALKER MODE - WASD/STICK TO WALK  |  [F/Y] TAKEOFF", Color(1.0, 0.56, 0.28), 2.4)

func _exit_vulture_walker_mode(with_boost: bool = false) -> void:
	if not _vulture_walking:
		return
	_vulture_walking = false
	_wings_folded = false
	_wings_want_prev = false
	_walk_surface_body = null
	_walk_head_yaw = 0.0
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	var take_norm: Vector3 = _walk_normal.normalized() if _walk_normal.length_squared() > 0.001 else Vector3.UP
	global_position += take_norm * 4.5
	var fwd_v: Vector3 = -global_transform.basis.z
	var launch_dir: Vector3 = (fwd_v + take_norm * 0.45).normalized()
	_vel_dir = launch_dir
	speed = base_speed * (0.85 if with_boost else 0.55)
	throttle = maxf(throttle, 0.55)
	velocity_world = _vel_dir * speed
	if is_inside_tree():
		var ref_up: Vector3 = take_norm if absf(launch_dir.dot(take_norm)) < 0.95 else Vector3.UP
		global_transform.basis = _build_look_xf(global_position, global_position + launch_dir * 40.0, ref_up).basis
	FlightAudio.play_sfx("afterburner", -8.0)
	FlightAudio.play_sfx("sfoils", -9.0)
	hud_notice.emit("VULTURE FLIGHT MODE", Color(0.55, 0.90, 1.0), 1.6)

func set_vulture_walker_preview(world_pos: Vector3, surf_normal: Vector3, walk_phase: float = 1.2) -> void:
	_in_preview = true
	_vulture_walking = true
	_wings_folded = true
	_wings_want_prev = true
	_wings_fold_t = 1.0
	_walk_normal = surf_normal.normalized() if surf_normal.length_squared() > 0.001 else Vector3.UP
	_walk_foot_clear = _model_walker_foot_y if _model_walker_foot_y > 0.5 else maxf(1.2, _extent * 0.34)
	_walk_head_yaw = 12.0
	_bank_vis = 0.0
	if _model != null:
		_model.rotation.z = 0.0
	var ref_fwd: Vector3 = -global_transform.basis.z if is_inside_tree() else -transform.basis.z
	var aligned_b: Basis = _align_basis_to_normal(_walk_normal, ref_fwd)
	var target_p: Vector3 = world_pos + _walk_normal * _walk_foot_clear
	if is_inside_tree():
		global_transform.basis = aligned_b
		global_position = target_p
	else:
		transform.basis = aligned_b
		position = target_p
	_vel_dir = -aligned_b.z
	speed = 0.0
	velocity_world = Vector3.ZERO
	if _vulture_anim != null:
		_vulture_anim.apply_pose(1.0, walk_phase, 6.0, 12.0)

func _update_vulture_walking(delta: float, fwd_in: float, turn_in: float, aim_x: float) -> void:
	var prev_pos: Vector3 = global_position
	var target_spd: float = clampf(fwd_in, -1.0, 1.0) * 26.0
	_walk_speed_cur = lerpf(_walk_speed_cur, target_spd, 1.0 - exp(-9.0 * delta))
	if absf(_walk_speed_cur) < 0.08 and absf(fwd_in) < 0.05:
		_walk_speed_cur = 0.0

	var target_yaw_v: float = clampf(turn_in, -1.0, 1.0) * 1.9
	_walk_yaw_vel = lerpf(_walk_yaw_vel, target_yaw_v, 1.0 - exp(-10.0 * delta))

	var target_head: float = clampf(-aim_x * 46.0 + turn_in * 14.0, -52.0, 52.0)
	_walk_head_yaw = lerpf(_walk_head_yaw, target_head, 1.0 - exp(-9.0 * delta))

	var norm_u: Vector3 = _walk_normal.normalized() if _walk_normal.length_squared() > 0.001 else Vector3.UP
	if absf(_walk_yaw_vel) > 0.001:
		var yaw_rot: Basis = Basis(norm_u, _walk_yaw_vel * delta)
		global_transform.basis = (yaw_rot * global_transform.basis).orthonormalized()

	var fwd_tan: Vector3 = -global_transform.basis.z
	fwd_tan = fwd_tan - norm_u * fwd_tan.dot(norm_u)
	if fwd_tan.length_squared() > 0.0001:
		fwd_tan = fwd_tan.normalized()
	else:
		fwd_tan = -global_transform.basis.z
	var next_pos: Vector3 = global_position + fwd_tan * _walk_speed_cur * delta

	var got_hit: bool = false
	var hit_pos: Vector3 = Vector3.ZERO
	var hit_norm: Vector3 = norm_u
	var hit_col: Node3D = null

	var w3d: World3D = get_world_3d() if is_inside_tree() else null
	var dss: PhysicsDirectSpaceState3D = w3d.direct_space_state if w3d != null else null
	if dss != null:
		var ray_from: Vector3 = next_pos + norm_u * 6.0
		var ray_to: Vector3 = ray_from - norm_u * 20.0
		var q: PhysicsRayQueryParameters3D = PhysicsRayQueryParameters3D.create(ray_from, ray_to, 2)
		q.collide_with_areas = false
		q.collide_with_bodies = true
		var hit: Dictionary = dss.intersect_ray(q)
		if not hit.is_empty():
			hit_pos = hit.get("position", next_pos) as Vector3
			hit_norm = hit.get("normal", norm_u) as Vector3
			if hit_norm.length_squared() < 0.001:
				hit_norm = norm_u
			elif hit_norm.dot(norm_u) < 0.0:
				hit_norm = -hit_norm
			hit_norm = hit_norm.normalized()
			hit_col = hit.get("collider", null) as Node3D
			got_hit = true

	if not got_hit and not _crash_in_space and not _crash_is_water:
		if next_pos.y <= _crash_floor_y + 14.0 and norm_u.y > 0.5:
			got_hit = true
			hit_pos = Vector3(next_pos.x, _crash_floor_y, next_pos.z)
			hit_norm = Vector3.UP
			hit_col = null

	if not got_hit:
		_exit_vulture_walker_mode(false)
		return

	_walk_surface_body = hit_col
	_walk_normal = _walk_normal.slerp(hit_norm, 1.0 - exp(-10.0 * delta)).normalized()
	var aligned_b: Basis = _align_basis_to_normal(_walk_normal, -global_transform.basis.z)
	global_transform.basis = global_transform.basis.orthonormalized().slerp(aligned_b, 1.0 - exp(-12.0 * delta)).orthonormalized()
	global_position = hit_pos + _walk_normal * _walk_foot_clear

	_ang_vel = Vector3.ZERO
	_bank_vis = 0.0
	if _model != null:
		_model.rotation.z = 0.0
	speed = absf(_walk_speed_cur)
	_vel_dir = -global_transform.basis.z
	velocity_world = (global_position - prev_pos) / maxf(0.001, delta)

	if enable_engine_audio:
		FlightAudio.update_engine(0.18 + clampf(absf(_walk_speed_cur) / 26.0, 0.0, 1.0) * 0.22, false)

	_vulture_t += delta
	_wings_fold_t = lerpf(_wings_fold_t, 1.0, 1.0 - exp(-7.5 * delta))
	var gait_spd: float = clampf(absf(_walk_speed_cur) / 26.0 * 9.0, 0.0, 9.5)
	_walk_gait_phase += delta * gait_spd * (1.0 if _walk_speed_cur >= 0.0 else -1.0)
	if _vulture_anim != null:
		_vulture_anim.apply_pose(_wings_fold_t, _vulture_t, gait_spd, _walk_head_yaw, _walk_gait_phase)

func set_wings_folded_instant(folded: bool) -> void:
	_wings_folded = folded
	_wings_want_prev = folded
	_wings_fold_t = 1.0 if folded else 0.0
	if not _wing_pivots.is_empty():
		ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)
	if _vulture_anim != null:
		_vulture_anim.apply_pose(_wings_fold_t, _vulture_t, 0.0)

func has_foldable_wings() -> bool:
	return _has_foldable_combat_wings() or (_vulture_anim != null)

func is_free_orbit_active() -> bool:
	return _free_orbit_active

func set_touch_inputs(yaw_v: float, pitch_v: float, roll_v: float, thr_v: float, fire_v: bool, zoom_v: bool = false, walk_fwd_v: float = 0.0) -> void:
	touch_yaw = clampf(yaw_v, -1.0, 1.0)
	touch_pitch = clampf(pitch_v, -1.0, 1.0)
	touch_roll = clampf(roll_v, -1.0, 1.0)
	touch_throttle = clampf(thr_v, 0.20, 1.0) if thr_v >= 0.0 else -1.0
	touch_fire = fire_v
	touch_zoom = zoom_v
	touch_walk_fwd = clampf(walk_fwd_v, -1.0, 1.0)

func clear_touch_inputs() -> void:
	touch_yaw = 0.0
	touch_pitch = 0.0
	touch_roll = 0.0
	touch_throttle = -1.0
	touch_fire = false
	touch_zoom = false
	touch_walk_fwd = 0.0
	_touch_orbit_delta = Vector2.ZERO

func add_touch_orbit(d: Vector2) -> void:
	_touch_orbit_delta += d

func _build_headlights() -> void:
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		return
	headlights_enabled = false
	_headlight_spot = SpotLight3D.new()
	_headlight_spot.name = "HeadlightSpot"
	_headlight_spot.position = Vector3(0.0, -_extent * 0.02, -_extent * 0.58)
	_headlight_spot.spot_range = 780.0
	_headlight_spot.spot_angle = 32.0
	_headlight_spot.spot_attenuation = 0.50
	_headlight_spot.light_energy = 95.0
	_headlight_spot.light_color = Color(0.92, 0.97, 1.0)
	_headlight_spot.shadow_enabled = (not VRManager.is_vr_or_preview()) and (not SquadronState.is_mobile_mode())
	_headlight_spot.shadow_bias = 0.14
	_headlight_spot.shadow_normal_bias = 1.6
	_headlight_spot.shadow_blur = 1.2
	_headlight_spot.light_volumetric_fog_energy = 3.2
	_headlight_spot.visible = false
	add_child(_headlight_spot)

	_headlight_fill = SpotLight3D.new()
	_headlight_fill.name = "HeadlightFill"
	_headlight_fill.position = Vector3(0.0, 0.0, -_extent * 0.56)
	_headlight_fill.spot_range = 240.0
	_headlight_fill.spot_angle = 48.0
	_headlight_fill.spot_attenuation = 0.65
	_headlight_fill.light_energy = 18.0
	_headlight_fill.light_color = Color(0.90, 0.96, 1.0)
	_headlight_fill.shadow_enabled = false
	_headlight_fill.light_volumetric_fog_energy = 1.8
	_headlight_fill.visible = false
	add_child(_headlight_fill)

	_headlight_cones.clear()
	var cone_len: float = 85.0
	var cone_sh := Shader.new()
	cone_sh.code = HEADLIGHT_CONE_SHADER
	var cone_mat := ShaderMaterial.new()
	cone_mat.shader = cone_sh
	cone_mat.set_shader_parameter("beam_col", Color(0.84, 0.94, 1.0))
	cone_mat.set_shader_parameter("cone_len", cone_len)
	cone_mat.set_shader_parameter("intensity", 0.58)
	for side in [-1.0, 1.0]:
		var cone_mi := MeshInstance3D.new()
		cone_mi.name = "HeadlightConeL" if side < 0.0 else "HeadlightConeR"
		var cm := CylinderMesh.new()
		cm.top_radius = maxf(0.16, _extent * 0.022)
		cm.bottom_radius = maxf(8.5, _extent * 0.72)
		cm.height = cone_len
		cm.radial_segments = 18
		cm.rings = 1
		cm.cap_top = false
		cm.cap_bottom = false
		cone_mi.mesh = cm
		cone_mi.material_override = cone_mat
		cone_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cone_mi.layers = _ext_layer()
		cone_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		cone_mi.position = Vector3(side * _extent * 0.14, -_extent * 0.01, -_extent * 0.48 - cone_len * 0.5)
		cone_mi.visible = false
		add_child(cone_mi)
		_headlight_cones.append(cone_mi)

func set_headlights_enabled(on: bool, silent: bool = false) -> void:
	headlights_enabled = on
	var vis: bool = on and alive
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		_headlight_spot.visible = vis
	if _headlight_fill != null and is_instance_valid(_headlight_fill):
		_headlight_fill.visible = vis and (not SquadronState.is_mobile_mode())
	for cone_mi in _headlight_cones:
		if cone_mi != null and is_instance_valid(cone_mi):
			cone_mi.visible = vis
	if not silent:
		FlightAudio.play_sfx("ui_switch", -11.0)
		hud_notice.emit("LIGHTS: " + ("ON" if headlights_enabled else "OFF"), Color(0.84, 0.95, 1.0), 1.4)

func toggle_headlights() -> void:
	set_headlights_enabled(not headlights_enabled, false)

func get_buzz_droid_count() -> int:
	return _buzz_droids.size()

func _cache_wing_nodes() -> void:
	_wing_pivots.clear()
	_vulture_anim = null
	_model_walker_foot_y = maxf(1.2, _extent * 0.34)
	if _model == null:
		return
	_wing_pivots = ShipCatalog.setup_wing_pivots(_model, ship_id, false)
	if ship_id == "vulture" or ship_id == "vulture_tpm" or ship_id == "hyena" or ship_id == "tie_droid":
		var va: VultureAnimator = VultureAnimator.new(_model)
		if va.is_valid():
			_vulture_anim = va
			_vulture_anim.apply_pose(1.0, 0.0, 0.0, 0.0)
			var wb: AABB = ShipCatalog._calc_aabb(_model)
			_vulture_anim.apply_pose(0.0, 0.0, 0.0, NAN)
			if wb.size.length_squared() > 0.0001 and wb.position.y < -0.1:
				_model_walker_foot_y = maxf(0.8, -wb.position.y - 0.08)

func _update_wing_fold(delta: float) -> void:
	if _vulture_walking:
		return
	if _vulture_anim != null:
		_vulture_t += delta
		# Droid walkers NEVER fold wings in flight or during boost (landing/walker mode only)
		_wings_folded = false
		_wings_want_prev = false
		_wings_fold_t = lerpf(_wings_fold_t, 0.0, 1.0 - exp(-5.6 * delta))
		_vulture_anim.apply_pose(_wings_fold_t, _vulture_t, 0.0)
		return
	if _wing_pivots.is_empty():
		return
	var want_fold: bool = false if ShipCatalog.is_landing_only_wing_ship(ship_id) else (_wings_folded or (boost_t > 0.0))
	if want_fold != _wings_want_prev:
		_wings_want_prev = want_fold
		FlightAudio.play_sfx("sfoils", -9.5)
	var tgt := 1.0 if want_fold else 0.0
	_wings_fold_t = lerpf(_wings_fold_t, tgt, 1.0 - exp(-5.6 * delta))
	ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)

func get_beam_muzzle_locals() -> Array[Vector3]:
	var out: Array[Vector3] = []
	for cm in _cannon_markers:
		if is_instance_valid(cm):
			out.append(to_local(cm.global_position))
	return out

func _get_cockpit_muzzle_override(cm_idx: int) -> Dictionary:
	# Physically accurate side-offset laser origins for asymmetric cockpits where the pilot does NOT sit centrally.
	if ship_id == "cloud_car":
		# Storm IV Cloud Car: pilot sits in Port (left) pod; port barrel is close-left, gunner pod barrel is far-right!
		# Millimeter-aligned with visible nose barrels in cockpits/cloud_car.glb (Port X=0, Starboard X=+3.30).
		var cc_m: Array[Vector3] = [
			Vector3(3.765, -0.389, -2.422),
			Vector3(-0.465, -0.389, -2.422),
		]
		return {"use": true, "local": cc_m[cm_idx % cc_m.size()], "converge_dist": 240.0}
	if ship_id == "falcon":
		# Millennium Falcon: pilot sits in starboard (far-right) cockpit tube; central dorsal & ventral turrets fire from the LEFT!
		var f_m: Array[Vector3] = [
			Vector3(-5.80, 1.55, -3.40),
			Vector3(-5.80, -1.45, -3.40),
		]
		return {"use": true, "local": f_m[cm_idx % f_m.size()], "converge_dist": 260.0}
	if ship_id == "yt2400":
		# YT-2400 Outrider: starboard cockpit pod; saucer turrets fire from the LEFT!
		var y_m: Array[Vector3] = [
			Vector3(-5.20, 1.35, -3.20),
			Vector3(-5.20, -1.25, -3.20),
		]
		return {"use": true, "local": y_m[cm_idx % y_m.size()], "converge_dist": 260.0}
	if ship_id == "punishing_one":
		# JumpMaster 5000: port crescent cockpit; starboard main hull cannon fires from far RIGHT!
		var p_m: Array[Vector3] = [
			Vector3(4.60, -0.35, -3.00),
			Vector3(-0.75, -0.35, -3.00),
		]
		return {"use": true, "local": p_m[cm_idx % p_m.size()], "converge_dist": 240.0}
	return {"use": false}

func fire_preview_salvo(with_torpedo: bool = false) -> void:
	if _vfx == null:
		return
	var fwd := -global_transform.basis.z
	var in_ck := is_in_cockpit_view()
	var aim_origin: Vector3 = camera.global_position if (in_ck and camera != null and is_instance_valid(camera)) else global_position
	if not _cannon_markers.is_empty():
		for ci in range(_cannon_markers.size()):
			var cm := _cannon_markers[ci]
			if is_instance_valid(cm):
				var ck_ov: Dictionary = _get_cockpit_muzzle_override(ci) if in_ck else {"use": false}
				var m_pos: Vector3 = (global_transform * (ck_ov["local"] as Vector3)) if bool(ck_ov.get("use", false)) else cm.global_position
				var b_dir: Vector3 = ((aim_origin + fwd * float(ck_ov["converge_dist"])) - m_pos).normalized() if bool(ck_ov.get("use", false)) else fwd
				_vfx.fire_bolt(m_pos, b_dir, 680.0, laser_color, 1.0, 1.0, faction, 18.0, true)
				if bool(ck_ov.get("use", false)):
					_vfx.spawn_muzzle_flash(self, ck_ov["local"] as Vector3, laser_color, clampf(_extent / 12.0, 0.78, 1.45))
				else:
					_vfx.spawn_muzzle_flash(cm, Vector3.ZERO, laser_color, clampf(_extent / 12.0, 0.78, 1.45))
				bolt_emitted.emit(m_pos, b_dir, laser_color)
	if with_torpedo:
		var port_pos: Vector3 = _torpedo_markers[0].global_position if not _torpedo_markers.is_empty() else (global_position + fwd * (_extent * 0.45))
		var is_imp: bool = (faction == "empire")
		var torp_col: Color = Color(1.0, 0.56, 0.16) if is_imp else Color(0.28, 0.84, 1.0)
		var kind: String = "concussion" if is_imp else "proton"
		_vfx.fire_torpedo(port_pos, fwd, 360.0, torp_col, faction, 135.0, true, null, kind)

func _clear_buzz_state() -> void:
	if _buzz_missile_node != null and is_instance_valid(_buzz_missile_node):
		_buzz_missile_node.queue_free()
	_buzz_missile_node = null
	_buzz_missile_active = false
	for bd in _buzz_droids:
		var bn: Node3D = bd.get("node", null) as Node3D
		if bn != null and is_instance_valid(bn):
			bn.queue_free()
	_buzz_droids.clear()
	for cbd in _buzz_cockpit_droids:
		var cbn: Node3D = cbd.get("node", null) as Node3D
		if cbn != null and is_instance_valid(cbn):
			cbn.queue_free()
	_buzz_cockpit_droids.clear()
	if _buzz_socket_arc != null and is_instance_valid(_buzz_socket_arc):
		_buzz_socket_arc.queue_free()
	_buzz_socket_arc = null
	for dd in _detached_debris:
		var dn: Node3D = dd.get("node", null) as Node3D
		if dn != null and is_instance_valid(dn):
			dn.queue_free()
	_detached_debris.clear()
	_buzz_head_popped = false
	_buzz_head_delay = 0.0
	_buzz_sfx_cd = 0.0
	_buzz_vfx_cd = 0.0
	_buzz_roll_accum = 0.0
	_buzz_preview_mode = false
	if _astromech_dome != null and is_instance_valid(_astromech_dome):
		_astromech_dome.visible = true

static func _ensure_buzz_scenes() -> void:
	if _buzz_droid_scene == null and ResourceLoader.exists(BUZZ_DROID_GLB_PATH):
		var res_b: Variant = ResourceLoader.load(BUZZ_DROID_GLB_PATH)
		if res_b is PackedScene:
			_buzz_droid_scene = res_b as PackedScene
	if _discord_missile_scene == null and ResourceLoader.exists(DISCORD_MISSILE_GLB_PATH):
		var res_m: Variant = ResourceLoader.load(DISCORD_MISSILE_GLB_PATH)
		if res_m is PackedScene:
			_discord_missile_scene = res_m as PackedScene

func _make_discord_missile() -> Node3D:
	_ensure_buzz_scenes()
	var root := Node3D.new()
	if _discord_missile_scene != null:
		var m_inst := _discord_missile_scene.instantiate() as Node3D
		m_inst.scale = Vector3.ONE * 1.65
		root.add_child(m_inst)
	else:
		var body_mat := StandardMaterial3D.new()
		body_mat.albedo_color = Color(0.28, 0.30, 0.35)
		body_mat.metallic = 0.85
		body_mat.roughness = 0.28
		var cyl := MeshInstance3D.new()
		var cm := CylinderMesh.new(); cm.top_radius = 0.16; cm.bottom_radius = 0.24; cm.height = 1.65; cm.radial_segments = 16
		cyl.mesh = cm; cyl.rotation_degrees.x = 90.0; cyl.material_override = body_mat; root.add_child(cyl)
	var flare := MeshInstance3D.new()
	var fm := SphereMesh.new(); fm.radius = 0.36; fm.height = 0.72; fm.radial_segments = 12; fm.rings = 8
	var fmat := StandardMaterial3D.new()
	fmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	fmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	fmat.albedo_color = Color(1.0, 0.66, 0.20, 0.92)
	fmat.emission_enabled = true; fmat.emission = Color(1.0, 0.50, 0.12); fmat.emission_energy_multiplier = 7.5
	flare.mesh = fm; flare.position.z = 1.24; flare.material_override = fmat; root.add_child(flare)
	var ml := OmniLight3D.new()
	ml.light_color = Color(1.0, 0.58, 0.18)
	ml.light_energy = 3.2
	ml.omni_range = 16.0
	ml.light_volumetric_fog_energy = 0.0
	ml.position = Vector3(0.0, 0.0, 1.32)
	root.add_child(ml)
	return root

func _make_buzz_spark_cluster(sc: float, with_light: bool, light_layer_mask: int = 0) -> Dictionary:
	var sp_grp := Node3D.new()
	var spark_mat := StandardMaterial3D.new()
	spark_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	spark_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	spark_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	spark_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	spark_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	spark_mat.albedo_color = Color(1.0, 0.86, 0.38, 0.95)
	spark_mat.emission_enabled = true; spark_mat.emission = Color(1.0, 0.68, 0.18); spark_mat.emission_energy_multiplier = 6.8

	var arc_mat := StandardMaterial3D.new()
	arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	arc_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	arc_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	arc_mat.albedo_color = Color(0.54, 0.92, 1.0, 0.92)
	arc_mat.emission_enabled = true; arc_mat.emission = Color(0.32, 0.84, 1.0); arc_mat.emission_energy_multiplier = 6.2

	var sp_core := MeshInstance3D.new()
	var spm := SphereMesh.new(); spm.radius = 0.055 * sc; spm.height = 0.11 * sc; spm.radial_segments = 10; spm.rings = 6
	sp_core.mesh = spm; sp_core.material_override = spark_mat; sp_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sp_grp.add_child(sp_core)
	for si in range(7):
		var ray := MeshInstance3D.new()
		var rm := BoxMesh.new(); rm.size = Vector3(0.009 * sc, (0.24 + float(si % 3) * 0.14) * sc, 0.009 * sc)
		ray.mesh = rm
		ray.position = Vector3(cos(float(si) * 1.15) * 0.06 * sc, 0.08 * sc, sin(float(si) * 1.15) * 0.06 * sc)
		ray.rotation_degrees = Vector3(float(si) * 38.0 - 50.0, float(si) * 51.0, 24.0 + float(si) * 33.0)
		ray.material_override = spark_mat
		ray.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		sp_grp.add_child(ray)

	var arc_grp := Node3D.new()
	for ai in range(4):
		var bolt := MeshInstance3D.new()
		var bm := BoxMesh.new(); bm.size = Vector3(0.008 * sc, (0.30 + float(ai % 2) * 0.15) * sc, 0.008 * sc)
		bolt.mesh = bm
		bolt.position = Vector3(cos(float(ai) * 1.6) * 0.09 * sc, 0.07 * sc, sin(float(ai) * 1.6) * 0.09 * sc)
		bolt.rotation_degrees = Vector3(float(ai) * 44.0 - 40.0, float(ai) * 62.0, float(ai) * 39.0)
		bolt.material_override = arc_mat
		bolt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		arc_grp.add_child(bolt)
	sp_grp.add_child(arc_grp)

	var ol: OmniLight3D = null
	if with_light:
		ol = OmniLight3D.new()
		ol.light_color = Color(1.0, 0.68, 0.22)
		ol.light_energy = 2.2
		ol.omni_range = maxf(2.2, sc * 3.8)
		ol.light_volumetric_fog_energy = 0.0
		ol.shadow_enabled = false
		if light_layer_mask != 0:
			ol.light_cull_mask = light_layer_mask
		sp_grp.add_child(ol)
	return {"spark": sp_grp, "arc": arc_grp, "light": ol}

func _make_buzz_droid_mesh(sc: float, with_light: bool = false, instant_open: bool = false, light_layer_mask: int = 0) -> Dictionary:
	_ensure_buzz_scenes()
	var root := Node3D.new()
	var core_n: Node3D = null
	var sh_l: Node3D = null
	var sh_r: Node3D = null
	var arm_saw: Node3D = null
	var saw_n: Node3D = null
	var arm_pinc: Node3D = null
	var arm_drill: Node3D = null
	var v_drill: Node3D = null
	var leg_l: Node3D = null
	var leg_r: Node3D = null
	var leg_rear: Node3D = null

	if _buzz_droid_scene != null:
		var inst := _buzz_droid_scene.instantiate() as Node3D
		inst.scale = Vector3.ONE * sc
		root.add_child(inst)
		core_n = inst.find_child("BuzzDroid_Core", true, false) as Node3D
		sh_l = inst.find_child("Shell_Left", true, false) as Node3D
		sh_r = inst.find_child("Shell_Right", true, false) as Node3D
		arm_saw = inst.find_child("Arm_Saw_L", true, false) as Node3D
		saw_n = inst.find_child("Saw_Blade", true, false) as Node3D
		arm_pinc = inst.find_child("Arm_Pincer_R", true, false) as Node3D
		arm_drill = inst.find_child("Arm_Drill_C", true, false) as Node3D
		v_drill = inst.find_child("Ventral_Drill", true, false) as Node3D
		leg_l = inst.find_child("Leg_L", true, false) as Node3D
		leg_r = inst.find_child("Leg_R", true, false) as Node3D
		leg_rear = inst.find_child("Leg_Rear", true, false) as Node3D
		# Start as compact rolling pod and snap open on landing (unless instant preview!)
		if not instant_open:
			if sh_l != null:
				sh_l.rotation.z = deg_to_rad(-58.0)
			if sh_r != null:
				sh_r.rotation.z = deg_to_rad(58.0)
	else:
		var fallback_mi := MeshInstance3D.new()
		var sm := SphereMesh.new(); sm.radius = 0.42 * sc; sm.height = 0.84 * sc
		fallback_mi.mesh = sm; fallback_mi.position.y = 0.42 * sc
		root.add_child(fallback_mi)

	var spark_sc: float = 1.0 if (saw_n != null and is_instance_valid(saw_n)) else sc
	var fx_d := _make_buzz_spark_cluster(spark_sc, with_light, light_layer_mask)
	var sp_grp: Node3D = fx_d["spark"] as Node3D
	if saw_n != null and is_instance_valid(saw_n):
		saw_n.get_parent().add_child(sp_grp)
		sp_grp.position = saw_n.position + Vector3(0.0, -0.04, 0.0)
	else:
		sp_grp.position = Vector3(-0.32 * sc, 0.14 * sc, -0.26 * sc)
		root.add_child(sp_grp)

	return {
		"node": root,
		"core": core_n,
		"core_base_y": core_n.position.y if core_n != null else 0.42,
		"shell_l": sh_l,
		"shell_r": sh_r,
		"arm_saw": arm_saw,
		"saw": saw_n,
		"arm_pincer": arm_pinc,
		"arm_drill": arm_drill,
		"v_drill": v_drill,
		"leg_l": leg_l,
		"leg_r": leg_r,
		"leg_rear": leg_rear,
		"spark": sp_grp,
		"arc": fx_d["arc"],
		"light": fx_d["light"],
		"phase": randf() * TAU,
		"unfold_t": 1.0 if instant_open else 0.0,
		"crawl_t": 1.0 if instant_open else 0.0,
		"start_pos": Vector3.ZERO,
		"target_pos": Vector3.ZERO,
		"base_rot": Vector3.ZERO,
	}

func _make_astromech_dome(sid: String) -> Node3D:
	var root := Node3D.new()
	var r: float = clampf(_extent * 0.036, 0.24, 0.40)
	var dome_col := Color(0.84, 0.87, 0.92)
	var panel_col := Color(0.10, 0.28, 0.72)
	if sid == "eta2_obiwan":
		dome_col = Color(0.92, 0.90, 0.88)
		panel_col = Color(0.62, 0.16, 0.12)
	elif sid == "arc170":
		dome_col = Color(0.82, 0.84, 0.88)
		panel_col = Color(0.58, 0.10, 0.12)

	var dmat := StandardMaterial3D.new()
	dmat.albedo_color = Color(0.84, 0.88, 0.94) if sid != "eta2_obiwan" else dome_col
	dmat.metallic = 0.82
	dmat.roughness = 0.22
	var neck_mat := StandardMaterial3D.new()
	neck_mat.albedo_color = Color(0.66, 0.70, 0.76)
	neck_mat.metallic = 0.80
	neck_mat.roughness = 0.25
	var pmat := StandardMaterial3D.new()
	pmat.albedo_color = panel_col
	pmat.metallic = 0.42
	pmat.roughness = 0.34
	var bezel_mat := StandardMaterial3D.new()
	bezel_mat.albedo_color = Color(0.12, 0.14, 0.18)
	bezel_mat.metallic = 0.85
	bezel_mat.roughness = 0.28
	var lens_mat := StandardMaterial3D.new()
	lens_mat.albedo_color = Color(0.03, 0.06, 0.14)
	lens_mat.metallic = 0.12
	lens_mat.roughness = 0.06
	var pip_mat := StandardMaterial3D.new()
	pip_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	pip_mat.albedo_color = Color(0.95, 0.18, 0.14)
	pip_mat.emission_enabled = true; pip_mat.emission = Color(0.95, 0.16, 0.10); pip_mat.emission_energy_multiplier = 3.0

	var dome := MeshInstance3D.new()
	var sm := SphereMesh.new(); sm.radius = r; sm.height = r * 1.12; sm.is_hemisphere = true; sm.radial_segments = 18; sm.rings = 10
	dome.mesh = sm; dome.material_override = dmat; root.add_child(dome)

	var skirt := MeshInstance3D.new()
	var cm := CylinderMesh.new(); cm.top_radius = r * 0.99; cm.bottom_radius = r * 1.03; cm.height = r * 0.26; cm.radial_segments = 18
	skirt.mesh = cm; skirt.position.y = -r * 0.11; skirt.material_override = pmat; root.add_child(skirt)

	var trim := MeshInstance3D.new()
	var trm := CylinderMesh.new(); trm.top_radius = r * 1.035; trm.bottom_radius = r * 1.035; trm.height = r * 0.06; trm.radial_segments = 18
	trim.mesh = trm; trim.position.y = -r * 0.23; trim.material_override = bezel_mat; root.add_child(trim)

	var neck_plate := MeshInstance3D.new()
	var npm := CylinderMesh.new(); npm.top_radius = r * 0.98; npm.bottom_radius = r * 0.98; npm.height = r * 0.05; npm.radial_segments = 18
	neck_plate.mesh = npm; neck_plate.position.y = -r * 0.265; neck_plate.material_override = neck_mat; root.add_child(neck_plate)

	var cap := MeshInstance3D.new()
	var cpm := CylinderMesh.new(); cpm.top_radius = r * 0.52; cpm.bottom_radius = r * 0.64; cpm.height = r * 0.14; cpm.radial_segments = 14
	cap.mesh = cpm; cap.position.y = r * 0.49; cap.material_override = pmat; root.add_child(cap)

	# Recessed dark navy radar eye + metallic trim bezel
	var eye_box := MeshInstance3D.new()
	var ebm := BoxMesh.new(); ebm.size = Vector3(r * 0.34, r * 0.24, r * 0.20)
	eye_box.mesh = ebm; eye_box.position = Vector3(0.0, r * 0.22, -r * 0.80); eye_box.material_override = bezel_mat; root.add_child(eye_box)

	var eye_lens := MeshInstance3D.new()
	var elm := CylinderMesh.new(); elm.top_radius = r * 0.09; elm.bottom_radius = r * 0.09; elm.height = r * 0.06; elm.radial_segments = 12
	eye_lens.mesh = elm; eye_lens.position = Vector3(0.0, r * 0.22, -r * 0.90); eye_lens.rotation_degrees.x = 90.0; eye_lens.material_override = lens_mat; root.add_child(eye_lens)

	var pip := MeshInstance3D.new()
	var pm := SphereMesh.new(); pm.radius = r * 0.055; pm.height = r * 0.11; pm.radial_segments = 8; pm.rings = 6
	pip.mesh = pm; pip.position = Vector3(r * 0.22, r * 0.06, -r * 0.92); pip.material_override = pip_mat; root.add_child(pip)

	# Subtle electric sparks trailing from severed neck collar
	var arc_mat := StandardMaterial3D.new()
	arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	arc_mat.albedo_color = Color(0.58, 0.92, 1.0, 0.90)
	arc_mat.emission_enabled = true; arc_mat.emission = Color(0.32, 0.84, 1.0); arc_mat.emission_energy_multiplier = 4.6
	for ai in range(4):
		var sp := MeshInstance3D.new()
		var bm := BoxMesh.new(); bm.size = Vector3(r * 0.05, r * 0.85, r * 0.05)
		sp.mesh = bm
		sp.position = Vector3(cos(float(ai) * 1.57) * r * 0.36, -r * 0.36, sin(float(ai) * 1.57) * r * 0.36)
		sp.rotation_degrees = Vector3(randf_range(-45, 45), randf_range(0, 180), randf_range(-45, 45))
		sp.material_override = arc_mat
		root.add_child(sp)
	return root

func _make_socket_electric_arc() -> Node3D:
	var grp := Node3D.new()
	var arc_mat := StandardMaterial3D.new()
	arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	arc_mat.albedo_color = Color(0.62, 0.95, 1.0, 0.92)
	arc_mat.emission_enabled = true; arc_mat.emission = Color(0.32, 0.84, 1.0); arc_mat.emission_energy_multiplier = 4.2
	var r: float = clampf(_extent * 0.048, 0.28, 0.52)
	var core := MeshInstance3D.new()
	var sm := SphereMesh.new(); sm.radius = r * 0.34; sm.height = r * 0.68; sm.radial_segments = 10; sm.rings = 6
	core.mesh = sm; core.material_override = arc_mat; grp.add_child(core)
	for i in range(6):
		var bolt := MeshInstance3D.new()
		var bm := BoxMesh.new(); bm.size = Vector3(r * 0.06, r * 1.9, r * 0.06)
		bolt.mesh = bm
		bolt.rotation_degrees = Vector3(float(i) * 32.0 - 40.0, float(i) * 55.0, float(i) * 44.0)
		bolt.material_override = arc_mat
		grp.add_child(bolt)
	return grp

func _get_astromech_socket_local() -> Vector3:
	if ship_id == "arc170":
		return Vector3(0.0, 0.085, 0.06) * _extent
	return Vector3(-0.18, 0.11, -0.05) * _extent

func _pop_astromech_head() -> void:
	if _buzz_head_popped:
		return
	_buzz_head_popped = true
	if _astromech_dome != null and is_instance_valid(_astromech_dome):
		_astromech_dome.visible = false
	var sock_l := _get_astromech_socket_local()
	var sock_w := _model.to_global(sock_l) if _model != null else to_global(sock_l)
	var parent_n := get_parent()
	if parent_n == null:
		return
	var dome := _make_astromech_dome(ship_id)
	parent_n.add_child(dome)
	dome.global_position = sock_w
	var launch_vel: Vector3
	var spin_v: Vector3 = Vector3(6.5, 11.0, -8.5)
	if _buzz_preview_mode:
		dome.rotation_degrees = Vector3(14.0, 210.0, -16.0)
		launch_vel = global_transform.basis.y * (_extent * 1.10) - global_transform.basis.z * (_extent * 0.20) + global_transform.basis.x * (_extent * 0.45)
		spin_v = Vector3(0.8, 2.2, -1.2)
	else:
		launch_vel = velocity_world * 0.58 + global_transform.basis.y * 18.0 + global_transform.basis.z * 20.0 - global_transform.basis.x * 10.0
	_detached_debris.append({
		"node": dome,
		"vel": launch_vel,
		"spin": spin_v,
		"life": 4.2,
	})
	if _buzz_socket_arc != null and is_instance_valid(_buzz_socket_arc):
		_buzz_socket_arc.queue_free()
	_buzz_socket_arc = _make_socket_electric_arc()
	if _model != null:
		_model.add_child(_buzz_socket_arc)
		_buzz_socket_arc.position = sock_l
	FlightAudio.play_sfx("hull_hit", -8.0)

func _compute_cockpit_outer_glass_z() -> float:
	# Find the outermost forward canopy glass Z in _desktop_cockpit local space so Buzz Droids ALWAYS sit OUTSIDE the glass!
	var min_z: float = -1.26
	if _desktop_cockpit == null or not is_instance_valid(_desktop_cockpit):
		return min_z
	var ck_ref: Node3D = _desktop_cockpit.get_meta("cockpit_ref_node", null) as Node3D
	var root_n: Node3D = ck_ref if (ck_ref != null and is_instance_valid(ck_ref)) else _desktop_cockpit
	var stack: Array[Node] = [root_n]
	var found_glass := false
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			var nlow: String = mi.name.to_lower()
			var is_gl: bool = ("glass" in nlow) or ("canopy" in nlow) or ("window" in nlow)
			if not is_gl and mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var m := mi.get_active_material(s)
					if m != null and (("glass" in m.resource_name.to_lower()) or ("canopy" in m.resource_name.to_lower())):
						is_gl = true
						break
			if is_gl and mi.mesh != null:
				var ab: AABB = mi.mesh.get_aabb()
				var xf: Transform3D = _desktop_cockpit.global_transform.affine_inverse() * mi.global_transform if (_desktop_cockpit.is_inside_tree() and mi.is_inside_tree()) else mi.transform
				for ci in range(8):
					var cp: Vector3 = xf * ab.get_endpoint(ci)
					if not found_glass or cp.z < min_z:
						min_z = cp.z
						found_glass = true
		for ch in cur.get_children():
			stack.append(ch)
	return clampf(min_z, -2.10, -1.18)

func _sync_cockpit_buzz_droids() -> void:
	# Place articulated Buzz Droids STRICTLY OUTSIDE the cockpit windshield glass (NEVER inside the cockpit!)
	var want_n: int = mini(2, _buzz_droids.size())
	if _desktop_cockpit == null or not is_instance_valid(_desktop_cockpit) or want_n <= 0:
		for cbd in _buzz_cockpit_droids:
			var cbn: Node3D = cbd.get("node", null) as Node3D
			if cbn != null and is_instance_valid(cbn):
				cbn.queue_free()
		_buzz_cockpit_droids.clear()
		return
	if _buzz_cockpit_droids.size() == want_n:
		return
	for cbd in _buzz_cockpit_droids:
		var cbn: Node3D = cbd.get("node", null) as Node3D
		if cbn != null and is_instance_valid(cbn):
			cbn.queue_free()
	_buzz_cockpit_droids.clear()
	var c_mask: int = _cockpit_layer()
	var is_eta2: bool = ship_id.begins_with("eta2")
	var ck_starts: Array[Vector3]
	var ck_targets: Array[Vector3]
	var ck_rots: Array[Vector3]
	var ck_sc: float = 0.58
	if is_eta2:
		# Eta-2 canopy dome sits at Z ~ -1.16..-1.52; clamp enlarged Episode III Buzz Droids cleanly OUTSIDE the diagonal canopy struts & glass!
		ck_starts = [Vector3(-1.24, -0.08, -2.42), Vector3(1.22, -0.04, -2.48)]
		ck_targets = [Vector3(-0.63, -0.02, -1.68), Vector3(0.61, 0.01, -1.74)]
		ck_rots = [Vector3(44.0, 146.0, -34.0), Vector3(44.0, -146.0, 34.0)]
		ck_sc = 0.62
	else:
		var out_z: float = minf(-1.42, _compute_cockpit_outer_glass_z() - 0.18)
		ck_starts = [Vector3(-0.96, -0.10, out_z - 0.50), Vector3(0.98, -0.06, out_z - 0.55)]
		ck_targets = [Vector3(-0.54, -0.08, out_z), Vector3(0.56, -0.04, out_z - 0.06)]
		ck_rots = [Vector3(38.0, 152.0, -24.0), Vector3(38.0, -152.0, 24.0)]
		ck_sc = 0.58
	for ci in range(want_n):
		var cinfo := _make_buzz_droid_mesh(ck_sc, ci == 0, _buzz_preview_mode, c_mask)
		var cn: Node3D = cinfo["node"] as Node3D
		_desktop_cockpit.add_child(cn)
		_set_visual_layers(cn, c_mask)
		cinfo["start_pos"] = ck_starts[ci]
		cinfo["target_pos"] = ck_targets[ci]
		cinfo["base_rot"] = ck_rots[ci]
		cn.position = ck_targets[ci] if _buzz_preview_mode else ck_starts[ci]
		cn.rotation_degrees = ck_rots[ci]
		_buzz_cockpit_droids.append(cinfo)

func _attach_buzz_swarm(count: int) -> void:
	if _model == null:
		return
	var slots: Array[Vector3]
	if ship_id == "arc170":
		slots = [
			Vector3(-0.15, 0.072, -0.04),
			Vector3(0.16, 0.068, -0.08),
			Vector3(-0.24, 0.056, 0.02),
			Vector3(0.23, 0.056, 0.04),
			Vector3(-0.09, 0.082, -0.18),
			Vector3(0.09, 0.082, -0.15),
		]
	elif ship_id.begins_with("eta2"):
		# Eta-2 AABB center is lifted by the tall vertical radiator wings, so the horizontal wing deck sits slightly below Y=0!
		slots = [
			Vector3(-0.24, -0.034, -0.06),
			Vector3(0.24, -0.034, -0.04),
			Vector3(-0.18, -0.044, -0.22),
			Vector3(0.19, -0.044, -0.20),
			Vector3(-0.28, -0.026, 0.09),
			Vector3(0.28, -0.026, 0.08),
		]
	else:
		slots = [
			Vector3(-0.25, 0.074, -0.12),
			Vector3(0.26, 0.070, -0.08),
			Vector3(-0.15, 0.068, -0.32),
			Vector3(0.16, 0.064, -0.28),
			Vector3(-0.29, 0.080, 0.12),
			Vector3(0.29, 0.076, 0.10),
		]
	var sc: float = clampf(_extent * 0.165, 1.15, 1.95)
	var attach_n := mini(count, slots.size())
	var ext_mask: int = LAYER_P2_EXT if player_index == 1 else LAYER_P1_EXT
	for i in range(attach_n):
		var dinfo := _make_buzz_droid_mesh(sc, i < 2, _buzz_preview_mode, ext_mask)
		var dn: Node3D = dinfo["node"] as Node3D
		_model.add_child(dn)
		_set_visual_layers(dn, ext_mask)
		var tgt_p: Vector3 = slots[i] * _extent
		# Start slightly farther out on the wing/nose so each droid actively scuttles inward toward the cockpit/astromech!
		var start_p: Vector3 = tgt_p + Vector3(signf(tgt_p.x) * (_extent * 0.14), 0.02 * _extent, -0.12 * _extent)
		var b_rot: Vector3 = Vector3(randf_range(-8, 8), atan2(-tgt_p.x, -tgt_p.z) * 57.2958 + randf_range(-24, 24), randf_range(-10, 10))
		dinfo["start_pos"] = start_p
		dinfo["target_pos"] = tgt_p
		dinfo["base_rot"] = b_rot
		dn.position = tgt_p if _buzz_preview_mode else start_p
		dn.rotation_degrees = b_rot
		_buzz_droids.append(dinfo)
	if vr_rig != null:
		for vi in range(2):
			var vinfo := _make_buzz_droid_mesh(0.56, vi == 0, _buzz_preview_mode)
			var vn: Node3D = vinfo["node"] as Node3D
			vr_rig.add_child(vn)
			var vp_t := Vector3(-0.66, -0.02, -1.80) if vi == 0 else Vector3(0.64, 0.02, -1.86)
			vinfo["start_pos"] = vp_t + Vector3(-0.36 if vi == 0 else 0.36, -0.04, -0.40)
			vinfo["target_pos"] = vp_t
			vinfo["base_rot"] = Vector3(42.0, 148.0 if vi == 0 else -148.0, -30.0 if vi == 0 else 30.0)
			vn.position = vp_t if _buzz_preview_mode else (vinfo["start_pos"] as Vector3)
			vn.rotation_degrees = vinfo["base_rot"] as Vector3
			_buzz_droids.append(vinfo)
	_sync_cockpit_buzz_droids()
	_buzz_roll_accum = 0.0
	if _buzz_head_popped or not (ship_id in BUZZ_SHIPS):
		_buzz_head_delay = 0.0
	else:
		_buzz_head_delay = 1.15
	FlightAudio.play_sfx("warn", -7.0)

func launch_discord_missile_from(from_pos: Vector3, _attacker: Node3D = null) -> bool:
	if not alive or _buzz_missile_active or not _buzz_droids.is_empty():
		return false
	var parent_n := get_parent()
	if parent_n == null:
		return false
	_buzz_missile_node = _make_discord_missile()
	parent_n.add_child(_buzz_missile_node)
	_buzz_missile_from = from_pos
	_buzz_missile_to = global_position + global_transform.basis.x * 4.0 + global_transform.basis.y * 2.0 - global_transform.basis.z * 3.5
	_buzz_missile_node.global_position = _buzz_missile_from
	_buzz_missile_t = 0.0
	_buzz_missile_active = true
	FlightAudio.play_sfx("torpedo", -7.0)
	return true

func wingman_scrape_buzz_droids(_wingman_name: String = "Wingman") -> int:
	if _buzz_droids.is_empty():
		return 0
	var cleared: int = _buzz_droids.size()
	if _vfx != null:
		_vfx.spawn_explosion(global_position + global_transform.basis.y * (_extent * 0.22), 1.45, Color(0.38, 0.92, 1.0), false)
	shake_off_buzz_droids("wingman_scrape")
	return cleared

func trigger_buzz_droid_attack(instant_attach: bool = false, pop_head_now: bool = false) -> void:
	if not (ship_id in BUZZ_SHIPS):
		return
	_clear_buzz_state()
	if instant_attach:
		_buzz_preview_mode = pop_head_now
		if pop_head_now:
			_pop_astromech_head()
		_attach_buzz_swarm(5)
		return
	var parent_n := get_parent()
	if parent_n == null:
		return
	_buzz_missile_node = _make_discord_missile()
	parent_n.add_child(_buzz_missile_node)
	_buzz_missile_from = global_position + global_transform.basis.x * 24.0 + global_transform.basis.y * 8.0 - global_transform.basis.z * 78.0
	_buzz_missile_to = global_position + global_transform.basis.x * 4.5 + global_transform.basis.y * 2.2 - global_transform.basis.z * 4.0
	_buzz_missile_node.global_position = _buzz_missile_from
	_buzz_missile_t = 0.0
	_buzz_missile_active = true
	FlightAudio.play_sfx("torpedo", -7.5)

func shake_off_buzz_droids(_reason: String = "boost") -> void:
	var parent_n := get_parent()
	if _buzz_missile_node != null and is_instance_valid(_buzz_missile_node):
		_buzz_missile_node.queue_free()
	_buzz_missile_node = null
	_buzz_missile_active = false
	for cbd in _buzz_cockpit_droids:
		var cbn: Node3D = cbd.get("node", null) as Node3D
		if cbn != null and is_instance_valid(cbn):
			cbn.queue_free()
	_buzz_cockpit_droids.clear()
	for bd in _buzz_droids:
		var bn: Node3D = bd.get("node", null) as Node3D
		if bn == null or not is_instance_valid(bn):
			continue
		var wpos := bn.global_position
		bn.get_parent().remove_child(bn)
		if parent_n != null:
			parent_n.add_child(bn)
			bn.global_position = wpos
			var out_dir := (wpos - global_position).normalized()
			if out_dir.length_squared() < 0.01:
				out_dir = Vector3.UP
			_detached_debris.append({
				"node": bn,
				"vel": out_dir * randf_range(16.0, 28.0) + global_transform.basis.z * randf_range(18.0, 34.0) + Vector3(0.0, randf_range(4.0, 12.0), 0.0),
				"spin": Vector3(randf_range(-12, 12), randf_range(-12, 12), randf_range(-12, 12)),
				"life": 3.0,
			})
		else:
			bn.queue_free()
	_buzz_droids.clear()
	_buzz_roll_accum = 0.0
	_buzz_next_timer = randf_range(38.0, 82.0)

func _animate_single_buzz_droid(bd: Dictionary, delta: float) -> void:
	var bn: Node3D = bd.get("node", null) as Node3D
	if bn == null or not is_instance_valid(bn):
		return
	var ph: float = float(bd.get("phase", 0.0))
	var t_now: float = _elapsed + ph

	# 1. Smooth Episode III Clamshell Unfold (-58 deg/+58 deg -> 0 deg open!) + menacing threat flutter
	var uf: float = clampf(float(bd.get("unfold_t", 1.0)) + delta * 2.4, 0.0, 1.0)
	bd["unfold_t"] = uf
	var uf_ease: float = 1.0 - pow(1.0 - uf, 3.0)
	var sh_l: Node3D = bd.get("shell_l", null) as Node3D
	var sh_r: Node3D = bd.get("shell_r", null) as Node3D
	var sh_waggle: float = sin(t_now * 7.5) * 0.085 * uf_ease
	if sh_l != null and is_instance_valid(sh_l):
		sh_l.rotation.z = lerpf(deg_to_rad(-58.0), 0.0, uf_ease) + sh_waggle
	if sh_r != null and is_instance_valid(sh_r):
		sh_r.rotation.z = lerpf(deg_to_rad(58.0), 0.0, uf_ease) - sh_waggle

	# 2. Active Spider-Crawl across hull/canopy before clamping down to saw!
	var ct: float = clampf(float(bd.get("crawl_t", 1.0)) + delta * 0.62, 0.0, 1.0)
	bd["crawl_t"] = ct
	var is_crawling: bool = (ct < 0.99)
	var s_pos: Vector3 = bd.get("start_pos", bn.position) as Vector3
	var t_pos: Vector3 = bd.get("target_pos", bn.position) as Vector3
	var crawl_wob: float = (1.0 - ct) * sin(t_now * 16.0) * 0.03
	bn.position = s_pos.lerp(t_pos, 1.0 - pow(1.0 - ct, 2.0)) + Vector3(crawl_wob, absf(crawl_wob) * 0.5, 0.0)
	var b_rot: Vector3 = bd.get("base_rot", Vector3.ZERO) as Vector3
	bn.rotation_degrees = b_rot + Vector3(sin(t_now * 9.0) * 3.5, sin(t_now * 5.2) * (10.0 if is_crawling else 6.0), cos(t_now * 11.0) * 3.0)

	# 3. Core chassis aggressive bob/hunch + alternating spider-leg stepping gait!
	var core_n: Node3D = bd.get("core", null) as Node3D
	if core_n != null and is_instance_valid(core_n):
		var by: float = float(bd.get("core_base_y", 0.42))
		core_n.position.y = by + sin(t_now * (18.0 if is_crawling else 13.0)) * (0.022 if is_crawling else 0.015)
		core_n.rotation.x = sin(t_now * 10.0) * 0.09
	var leg_l: Node3D = bd.get("leg_l", null) as Node3D
	var leg_r: Node3D = bd.get("leg_r", null) as Node3D
	var leg_rear: Node3D = bd.get("leg_rear", null) as Node3D
	var gait_amp: float = 0.28 if is_crawling else 0.06
	var gait_spd: float = 16.0 if is_crawling else 8.0
	if leg_l != null and is_instance_valid(leg_l):
		leg_l.rotation.y = sin(t_now * gait_spd) * gait_amp
		leg_l.rotation.z = maxf(0.0, cos(t_now * gait_spd)) * gait_amp * 0.75
	if leg_r != null and is_instance_valid(leg_r):
		leg_r.rotation.y = -sin(t_now * gait_spd) * gait_amp
		leg_r.rotation.z = -maxf(0.0, -cos(t_now * gait_spd)) * gait_amp * 0.75
	if leg_rear != null and is_instance_valid(leg_rear):
		leg_rear.rotation.x = cos(t_now * gait_spd) * gait_amp * 0.65

	# 4. Frantic Buzz-Saw spinning (local X), Saw-Arm hacking, Pincer snapping, Plasma-Drill jabbing & Ventral Drill spinning!
	var arm_saw: Node3D = bd.get("arm_saw", null) as Node3D
	if arm_saw != null and is_instance_valid(arm_saw):
		arm_saw.rotation.z = -0.12 + sin(t_now * 15.0) * 0.16 * uf_ease
		arm_saw.rotation.y = cos(t_now * 9.5) * 0.18 * uf_ease
	var saw_n: Node3D = bd.get("saw", null) as Node3D
	if saw_n != null and is_instance_valid(saw_n):
		saw_n.rotate_object_local(Vector3.RIGHT, delta * 46.0)
	var arm_pinc: Node3D = bd.get("arm_pincer", null) as Node3D
	if arm_pinc != null and is_instance_valid(arm_pinc):
		arm_pinc.rotation.z = 0.08 + sin(t_now * 13.5 + 1.4) * 0.22 * uf_ease
		arm_pinc.rotation.y = sin(t_now * 7.8) * 0.20 * uf_ease
	var arm_drill: Node3D = bd.get("arm_drill", null) as Node3D
	if arm_drill != null and is_instance_valid(arm_drill):
		arm_drill.rotation.x = -0.06 + sin(t_now * 21.0 + 0.7) * 0.14 * uf_ease
		arm_drill.rotation.y = cos(t_now * 6.5) * 0.14 * uf_ease
	var v_drill: Node3D = bd.get("v_drill", null) as Node3D
	if v_drill != null and is_instance_valid(v_drill):
		v_drill.rotate_y(delta * 38.0)

	# 5. Blazing Welding Spark Shower + Crackling Electric Short-Circuit Arcs + Flickering OmniLight!
	var sp_grp: Node3D = bd.get("spark", null) as Node3D
	if sp_grp != null and is_instance_valid(sp_grp):
		var fl := (0.65 + 0.75 * absf(sin(_elapsed * 34.0 + ph))) * uf_ease
		sp_grp.scale = Vector3.ONE * maxf(0.05, fl)
		sp_grp.rotation.y += delta * 18.0
	var arc_n: Node3D = bd.get("arc", null) as Node3D
	if arc_n != null and is_instance_valid(arc_n):
		var arc_on: bool = (uf_ease > 0.5 and sin(_elapsed * 27.0 + ph * 3.1) > -0.15)
		arc_n.visible = arc_on
		if arc_on:
			arc_n.rotation = Vector3(sin(_elapsed * 41.0 + ph), _elapsed * 22.0, cos(_elapsed * 33.0 + ph))
	var ol_n: OmniLight3D = bd.get("light", null) as OmniLight3D
	if ol_n != null and is_instance_valid(ol_n):
		ol_n.light_energy = (1.1 + 2.4 * absf(sin(_elapsed * 37.0 + ph))) * uf_ease

func advance_buzz_preview(dt: float) -> void:
	_elapsed += dt
	_update_buzz_visuals_and_debris(dt, false)

func _update_buzz_visuals_and_debris(delta: float, apply_dmg: bool) -> void:
	# Animate all exterior + desktop-cockpit articulated Buzz Droids!
	for bd in _buzz_droids:
		_animate_single_buzz_droid(bd, delta)
	for cbd in _buzz_cockpit_droids:
		_animate_single_buzz_droid(cbd, delta)
	if _buzz_socket_arc != null and is_instance_valid(_buzz_socket_arc):
		var afl := 0.80 + 0.52 * absf(sin(_elapsed * 37.0))
		_buzz_socket_arc.scale = Vector3.ONE * afl
		_buzz_socket_arc.rotation.y += delta * 11.0
	# Update detached astromech head & flung buzz droids in world space
	var keep_debris: Array[Dictionary] = []
	for dd in _detached_debris:
		var dn: Node3D = dd.get("node", null) as Node3D
		if dn == null or not is_instance_valid(dn):
			continue
		var life_l: float = float(dd.get("life", 0.0)) - delta
		if life_l <= 0.0:
			dn.queue_free()
			continue
		var v: Vector3 = dd["vel"]
		var spv: Vector3 = dd["spin"]
		dn.global_position += v * delta
		dn.rotate_x(spv.x * delta)
		dn.rotate_y(spv.y * delta)
		dn.rotate_z(spv.z * delta)
		dd["life"] = life_l
		keep_debris.append(dd)
	_detached_debris = keep_debris

	if not apply_dmg:
		return
	if _buzz_missile_active:
		if _buzz_missile_node != null and is_instance_valid(_buzz_missile_node):
			_buzz_missile_t += delta / 1.45
			var target_now := global_position + global_transform.basis.x * 3.8 + global_transform.basis.y * 1.6 - global_transform.basis.z * 2.5
			var u := clampf(_buzz_missile_t, 0.0, 1.0)
			_buzz_missile_node.global_position = _buzz_missile_from.lerp(target_now, u)
			_buzz_missile_node.look_at(target_now, Vector3.UP)
			if _buzz_missile_t >= 1.0:
				var det_p := _buzz_missile_node.global_position
				_buzz_missile_node.queue_free()
				_buzz_missile_node = null
				_buzz_missile_active = false
				if _vfx != null:
					_vfx.spawn_explosion(det_p, 0.55, Color(1.0, 0.62, 0.18))
				_attach_buzz_swarm(randi_range(3, 6))
		else:
			_buzz_missile_active = false
	elif _buzz_droids.size() > 0:
		# Rapid hard barrel roll (~300 deg sustained roll) shakes off latched Buzz Droids!
		if absf(_last_roll_in) > 0.65:
			_buzz_roll_accum += absf(_last_roll_in) * delta * 3.6
			if _buzz_roll_accum >= 4.2:
				shake_off_buzz_droids("barrel_roll")
				return
		else:
			_buzz_roll_accum = maxf(0.0, _buzz_roll_accum - delta * 1.4)
		if (ship_id in BUZZ_SHIPS) and not _buzz_head_popped:
			_buzz_head_delay -= delta
			if _buzz_head_delay <= 0.0:
				_pop_astromech_head()
		else:
			if boost_t > 0.0:
				shake_off_buzz_droids("boost")
				return
			hull -= max_hull * 0.085 * delta
			_ck_glass_damage = clampf(maxf(_ck_glass_damage, (1.0 - clampf(hull / maxf(1.0, max_hull), 0.0, 1.0)) * 0.90 + 0.14), 0.0, 1.0)
			_sync_hull_damage_visual(false)
			_buzz_sfx_cd -= delta
			if _buzz_sfx_cd <= 0.0:
				_buzz_sfx_cd = 0.72
				FlightAudio.play_sfx("hull_hit", -11.0)
			if hull <= 0.0:
				_trigger_death()
	elif ship_id in BUZZ_SHIPS:
		_buzz_next_timer -= delta
		if _buzz_next_timer <= 0.0:
			trigger_buzz_droid_attack(false, false)

static func _is_lockable_missile_ability(ab: String) -> bool:
	return ab == "torpedo" or ab == "missile_ripple" or ab == "cluster_missiles"

func _reset_ability_runtime_state() -> void:
	_end_cloak(false)
	_missile_ripple_left = 0
	_missile_ripple_cd = 0.0
	_missile_ripple_idx = 0
	_missile_ripple_locked_target = null
	missile_seeking = false
	missile_seek_slot = -1
	missile_seek_target = null
	missile_lock_progress = 0.0
	_missile_seek_timeout = 0.0
	lock_progress = 0.0
	_lock_was_ready = false
	_cloak_t = 0.0
	_cloak_pulse_cd = 0.0
	_force_reflex_t = 0.0
	_turret_overdrive_t = 0.0
	_shield_overcharge_t = 0.0
	_evade_jammer_t = 0.0
	_jammer_pulse_cd = 0.0
	_refresh_effective_cloud_cover()

func _get_all_combat_targets() -> Array[Node3D]:
	var out: Array[Node3D] = []
	var seen: Dictionary = {}
	for t in _targets_ref:
		if t != null and is_instance_valid(t) and t != self:
			var iid: int = t.get_instance_id()
			if not seen.has(iid):
				seen[iid] = true
				out.append(t)
	if _vfx != null:
		var v_tgts: Variant = _vfx.get("_targets")
		if v_tgts is Array:
			for vt in (v_tgts as Array):
				if vt is Node3D and is_instance_valid(vt) and vt != self:
					var vn: Node3D = vt as Node3D
					var iid2: int = vn.get_instance_id()
					if not seen.has(iid2):
						seen[iid2] = true
						out.append(vn)
	return out

func _gather_forward_enemies(max_dist: float, max_ang: float) -> Array[Node3D]:
	var fwd: Vector3 = -global_transform.basis.z
	var scored: Array[Dictionary] = []
	var lock_valid: bool = (locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction)
	for t in _get_all_combat_targets():
		if not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == faction:
			continue
		if not t.has_method("apply_hit"):
			continue
		var rel: Vector3 = t.global_position - global_position
		var dist: float = rel.length()
		if dist < 24.0 or dist > max_dist:
			continue
		var ang: float = fwd.angle_to(rel.normalized())
		if ang > max_ang and t != locked_target:
			continue
		var score: float = ang * 1300.0 + dist * 0.24
		if lock_valid and t == locked_target:
			score -= 2400.0
		scored.append({"node": t, "score": score})
	scored.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["score"]) < float(b["score"]))
	var out: Array[Node3D] = []
	for item in scored:
		out.append(item["node"] as Node3D)
	return out

func _find_nearest_forward_enemy(max_dist: float, max_ang: float) -> Node3D:
	var list: Array[Node3D] = _gather_forward_enemies(max_dist, max_ang)
	return list[0] if not list.is_empty() else null

func _fire_one_ripple_rocket() -> void:
	if _vfx == null or not alive:
		return
	var fwd: Vector3 = -global_transform.basis.z
	var ship_right: Vector3 = global_transform.basis.x
	var ship_up: Vector3 = global_transform.basis.y
	var side: float = -1.0 if (_missile_ripple_idx % 2 == 0) else 1.0
	var port_pos: Vector3 = global_position + fwd * (_extent * 0.36) + ship_right * (side * _extent * 0.30) - ship_up * (_extent * 0.06)
	if _torpedo_markers.size() >= 2:
		var tm: Marker3D = _torpedo_markers[_missile_ripple_idx % _torpedo_markers.size()]
		if is_instance_valid(tm):
			port_pos = tm.global_position
	var tgt: Node3D = null
	if _missile_ripple_locked_target != null and is_instance_valid(_missile_ripple_locked_target) and bool(_missile_ripple_locked_target.get("alive")) and str(_missile_ripple_locked_target.get("faction")) != faction:
		tgt = _missile_ripple_locked_target
	var launch_dir: Vector3 = (fwd + ship_right * (side * 0.06) + ship_up * 0.03).normalized()
	var rocket_col := Color(1.0, 0.56, 0.18)
	_vfx.fire_torpedo(port_pos, launch_dir, 415.0, rocket_col, faction, 62.0, true, tgt, "concussion")
	_vfx.spawn_muzzle_flash(self, to_local(port_pos), rocket_col, clampf(_extent * 0.065, 0.55, 1.15))
	add_camera_shake(0.11)
	FlightAudio.play_sfx("torpedo", -10.0)
	_missile_ripple_idx += 1

func _fire_cluster_missiles(forced_target: Node3D = null) -> void:
	if _vfx == null:
		return
	var fwd: Vector3 = -global_transform.basis.z
	var ship_right: Vector3 = global_transform.basis.x
	var ship_up: Vector3 = global_transform.basis.y
	var targets: Array[Node3D] = []
	if forced_target != null and is_instance_valid(forced_target) and bool(forced_target.get("alive")) and str(forced_target.get("faction")) != faction:
		targets.append(forced_target)
		for ft in _gather_forward_enemies(1950.0, 0.80):
			if ft != forced_target and targets.size() < 8:
				targets.append(ft)
	var cluster_col := Color(1.0, 0.74, 0.24)
	for mi in range(8):
		var ang: float = (float(mi) / 8.0) * TAU + 0.3927
		var ca: float = cos(ang)
		var sa: float = sin(ang)
		var port_pos: Vector3 = global_position + fwd * (_extent * 0.38) + ship_right * (ca * _extent * 0.28) + ship_up * (sa * _extent * 0.16)
		var fan_dir: Vector3 = (fwd + ship_right * (ca * 0.28) + ship_up * (sa * 0.20)).normalized()
		var tgt: Node3D = null
		if not targets.is_empty():
			tgt = targets[mi % mini(targets.size(), 8)]
		var spd: float = 375.0 + float(mi % 3) * 14.0
		_vfx.fire_torpedo(port_pos, fan_dir, spd, cluster_col, faction, 46.0, true, tgt, "concussion")
	_vfx.spawn_muzzle_flash(self, Vector3(0.0, 0.0, -_extent * 0.42), cluster_col, clampf(_extent * 0.10, 0.9, 1.6))
	add_camera_shake(0.36)
	punch_fov(3.0)
	FlightAudio.play_sfx("torpedo", -6.5)
	hud_notice.emit("CLUSTER MISSILES x8 LAUNCHED", Color(1.0, 0.78, 0.28), 2.0)

func _fire_ion_cannon_burst() -> void:
	if _vfx == null:
		return
	var fwd: Vector3 = -global_transform.basis.z
	var ship_right: Vector3 = global_transform.basis.x
	var ship_up: Vector3 = global_transform.basis.y
	var ion_col := Color(0.20, 0.78, 1.0)
	var bolt_spd: float = 760.0 + speed * 0.45
	var tgt: Node3D = null
	if locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction:
		tgt = locked_target
	else:
		tgt = _find_nearest_forward_enemy(1600.0, 0.26)
	var aim_pt: Vector3 = Vector3.ZERO
	var has_aim_pt: bool = false
	var soft_homing: Node3D = null
	var ion_dmg: float = 52.0
	if tgt != null:
		var dist: float = global_position.distance_to(tgt.global_position)
		var tvel: Vector3 = tgt.get("velocity_world") if tgt.get("velocity_world") != null else Vector3.ZERO
		var lead_pt: Vector3 = tgt.global_position + tvel * minf(dist / bolt_spd, 0.75)
		var ang: float = fwd.angle_to((lead_pt - global_position).normalized())
		if ang < 0.20:
			aim_pt = lead_pt
			has_aim_pt = true
			if ang < 0.16:
				soft_homing = tgt
		var is_shielded: bool = bool(tgt.get("shields_up")) or bool(tgt.get("shielded")) or (tgt.get("shield") != null and float(tgt.get("shield")) > 0.0)
		if is_shielded:
			ion_dmg = 82.0
	var offsets: Array[Vector3] = [
		Vector3(-0.24, 0.08, -0.44),
		Vector3(0.24, 0.08, -0.44),
		Vector3(-0.18, -0.08, -0.48),
		Vector3(0.18, -0.08, -0.48),
	]
	for bi in range(4):
		var muzzle: Vector3 = global_position + ship_right * (offsets[bi].x * _extent) + ship_up * (offsets[bi].y * _extent) + fwd * (-offsets[bi].z * _extent)
		var cm_node: Marker3D = null
		var cm_idx_ion: int = bi % maxi(1, _cannon_markers.size())
		var ck_ov_ion: Dictionary = _get_cockpit_muzzle_override(cm_idx_ion) if is_in_cockpit_view() else {"use": false}
		if bool(ck_ov_ion.get("use", false)):
			muzzle = global_transform * (ck_ov_ion["local"] as Vector3) + ship_up * ((0.03 if bi < 2 else -0.03) * _extent)
		elif not _cannon_markers.is_empty():
			cm_node = _cannon_markers[cm_idx_ion]
			if is_instance_valid(cm_node):
				muzzle = cm_node.global_position + ship_up * ((0.05 if bi < 2 else -0.05) * _extent)
		var aim_org_ion: Vector3 = camera.global_position if (camera != null and is_instance_valid(camera)) else global_position
		var shot_dir: Vector3 = ((aim_pt - muzzle).normalized()) if has_aim_pt else (((aim_org_ion + fwd * float(ck_ov_ion["converge_dist"])) - muzzle).normalized() if bool(ck_ov_ion.get("use", false)) else fwd)
		_vfx.fire_bolt(muzzle, shot_dir, bolt_spd, ion_col, 1.55, 1.65, faction, ion_dmg, true, soft_homing, self, false, true)
		_vfx.spawn_muzzle_flash(self, to_local(muzzle), ion_col, clampf(_extent / 11.0, 0.85, 1.55))
		bolt_emitted.emit(muzzle, shot_dir, ion_col)
	_recoil = 0.30
	_ck_muzzle_col = ion_col
	_ck_muzzle_flash = 1.0
	if vr_rig != null:
		vr_rig.trigger_muzzle_flash(ion_col)
	add_camera_shake(0.22)
	FlightAudio.play_sfx("shield_hit", -8.0)
	FlightAudio.play_laser(ship_id, -9.5)
	hud_notice.emit("ION CANNON BURST", Color(0.28, 0.84, 1.0), 1.6)

func _apply_cloak_materials_recursive(node: Node) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi: MeshInstance3D = node as MeshInstance3D
		_cloak_saved_mats.append({"node": mi, "mat": mi.material_override})
		mi.material_override = _cloak_mat
	for ch in node.get_children():
		_apply_cloak_materials_recursive(ch)

func _start_cloak(dur: float) -> void:
	if _cloak_mat == null:
		var csh := Shader.new()
		csh.code = CLOAK_SHIMMER_SHADER
		_cloak_mat = ShaderMaterial.new()
		_cloak_mat.shader = csh
		_cloak_mat.set_shader_parameter("cloak_col", Color(0.28, 0.86, 1.0))
		_cloak_mat.set_shader_parameter("pulse", 0.5)
	if not _cloak_active:
		_cloak_saved_mats.clear()
		if _model != null and is_instance_valid(_model):
			_apply_cloak_materials_recursive(_model)
	_cloak_active = true
	_cloak_t = dur
	_cloak_pulse_cd = 0.0
	if _eng_light != null and is_instance_valid(_eng_light):
		_eng_light.visible = false
	if _wing_trails != null and is_instance_valid(_wing_trails):
		_wing_trails.clear_trails()
	_break_enemy_locks_and_homing()
	_refresh_effective_cloud_cover()
	FlightAudio.play_sfx("sfoils", -8.5)
	hud_notice.emit("CLOAKING DEVICE ENGAGED", Color(0.45, 0.94, 1.0), 2.0)

func _end_cloak(show_notice: bool = false, broken_by_fire: bool = false) -> void:
	var was_active: bool = _cloak_active
	_cloak_active = false
	_cloak_t = 0.0
	for rec in _cloak_saved_mats:
		var mi: MeshInstance3D = rec.get("node", null) as MeshInstance3D
		if mi != null and is_instance_valid(mi):
			mi.material_override = rec.get("mat", null) as Material
	_cloak_saved_mats.clear()
	if _eng_light != null and is_instance_valid(_eng_light):
		_eng_light.visible = true
	_refresh_effective_cloud_cover()
	if was_active and show_notice:
		FlightAudio.play_sfx("sfoils", -10.5)
		var msg: String = "CLOAK BROKEN - WEAPONS FIRED" if broken_by_fire else "CLOAK DISENGAGED"
		hud_notice.emit(msg, Color(0.68, 0.88, 1.0), 1.5)

func _break_enemy_locks_and_homing() -> void:
	for t in _get_all_combat_targets():
		if str(t.get("faction")) == faction:
			continue
		if t.get("_current_target") == self:
			t.set("_current_target", null)
			if t.get("_chase_t") != null:
				t.set("_chase_t", 0.0)
			if str(t.get("_state")) == "chase":
				t.set("_state", "patrol")
			if t.get("_target_pick_t") != null:
				t.set("_target_pick_t", maxf(float(t.get("_target_pick_t")), 2.6))
	if _vfx != null:
		var torps: Variant = _vfx.get("_torpedoes")
		if torps is Array:
			for tp in (torps as Array):
				if tp is Dictionary and tp.get("homing", null) == self and str(tp.get("faction", "")) != faction:
					tp["homing"] = null
		var bolts: Variant = _vfx.get("_bolts")
		if bolts is Array:
			for b in (bolts as Array):
				if b is Dictionary and b.get("homing", null) == self and str(b.get("faction", "")) != faction:
					b["homing"] = null

func _update_auto_turrets() -> void:
	if _rear_turret_cd > 0.0 or _vfx == null or not alive or _vulture_walking or _cloak_active:
		return
	if not (ship_id in REAR_TURRET_SHIPS):
		return
	if bool(_vfx.get("player_neutral")):
		return
	var od_on: bool = _turret_overdrive_t > 0.0
	var is_dorsal: bool = ship_id in DORSAL_TURRET_SHIPS
	var max_range: float = 720.0 if od_on else (460.0 if is_dorsal else 480.0)
	var fwd: Vector3 = -global_transform.basis.z
	var tail_dir: Vector3 = global_transform.basis.z
	var ship_up: Vector3 = global_transform.basis.y
	var ship_right: Vector3 = global_transform.basis.x
	var best_tgt: Node3D = null
	var best_score: float = 1.0e20
	var best_d: float = max_range
	for t in _get_all_combat_targets():
		if not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == faction:
			continue
		if not t.has_method("apply_hit"):
			continue
		var rel: Vector3 = t.global_position - global_position
		var dist: float = rel.length()
		if dist < 20.0 or dist > max_range:
			continue
		var rel_n: Vector3 = rel / dist
		var in_arc: bool = false
		if is_dorsal:
			in_arc = od_on or (rel_n.dot(ship_up) > -0.45) or (rel_n.dot(fwd) < 0.30)
		else:
			in_arc = (rel_n.dot(fwd) < 0.35)
		if not in_arc:
			continue
		var hr: float = float(t.get("hit_radius")) if t.get("hit_radius") != null else 12.0
		var score: float = dist + (360.0 if hr >= 65.0 else 0.0)
		if score < best_score:
			best_score = score
			best_d = dist
			best_tgt = t
	if best_tgt == null:
		return
	_rear_turret_cd = 0.16 if od_on else 0.42
	var mount_base: Vector3 = (global_position + ship_up * (_extent * 0.24) + tail_dir * (_extent * 0.06)) if is_dorsal else (global_position + tail_dir * (_extent * 0.42) + ship_up * (_extent * 0.14))
	if is_in_cockpit_view() and (ship_id == "falcon" or ship_id == "yt2400"):
		# Starboard cockpit perspective: central dorsal turret sits to the pilot's LEFT
		mount_base -= ship_right * (_extent * 0.24)
	var tvel: Vector3 = best_tgt.get("velocity_world") if best_tgt.get("velocity_world") != null else Vector3.ZERO
	var lead_pt: Vector3 = best_tgt.global_position + tvel * minf(best_d / 640.0, 0.85)
	var is_ion_turret: bool = (ship_id == "ywing" or ship_id == "btlb_ywing")
	var t_col: Color = Color(0.24, 0.84, 1.0) if is_ion_turret else laser_color.lerp(Color(1.0, 0.96, 0.82), 0.32 if od_on else 0.16)
	var barrel_sep: float = maxf(0.45, _extent * 0.08)
	for side in [-1.0, 1.0]:
		var m_pos: Vector3 = mount_base + ship_right * (side * barrel_sep)
		var b_dir: Vector3 = (lead_pt - m_pos).normalized()
		_vfx.fire_bolt(m_pos, b_dir, 640.0, t_col, 1.28, 1.18, faction, 22.0, true, null, self, false, is_ion_turret)
		_vfx.spawn_muzzle_flash(self, to_local(m_pos), t_col, clampf(_extent * 0.055, 0.45, 0.95))
	FlightAudio.play_laser_3d(mount_base, ship_id, -9.5)

func get_ability_hud_specs() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for slot in range(3):
		var ab: String = ability_slots[slot]
		if ab == "repair":
			out.append({"label": "REPAIR", "max_cd": 14.0, "active": false, "accent": Color(0.28, 0.94, 0.56), "icon_kind": "repair"})
		elif ab == "boost":
			var b_cd: float = 6.5 if ship_id == "awing" else 7.5
			out.append({"label": "BOOST", "max_cd": b_cd, "active": boost_t > 0.0, "accent": Color(0.36, 0.88, 1.0), "icon_kind": "boost"})
		elif ab == "rapid_fire":
			out.append({"label": "RAPID", "max_cd": 13.0, "active": rapid_fire_t > 0.0, "accent": Color(1.0, 0.84, 0.28), "icon_kind": "rapid"})
		elif ab == "seismic":
			out.append({"label": "SEISMIC", "max_cd": 14.0, "active": false, "accent": Color(0.28, 0.90, 1.0), "icon_kind": "seismic"})
		elif ab == "beam":
			out.append({"label": "BEAM", "max_cd": 13.0, "active": false, "accent": Color(0.26, 1.0, 0.44), "icon_kind": "beam"})
		elif ab == "tow_cable":
			out.append({"label": "TOW CABLE", "max_cd": 2.0, "active": tow_cable_active, "accent": Color(1.0, 0.78, 0.28), "icon_kind": "tow_cable"})
		elif ab == "missile_ripple":
			out.append({"label": "ROCKET SALVO", "max_cd": 11.0, "active": (missile_seeking and missile_seek_slot == slot) or _missile_ripple_left > 0, "accent": Color(1.0, 0.54, 0.24), "icon_kind": "missile_ripple"})
		elif ab == "cluster_missiles":
			out.append({"label": "CLUSTER x8", "max_cd": 11.5, "active": missile_seeking and missile_seek_slot == slot, "accent": Color(1.0, 0.74, 0.24), "icon_kind": "cluster_missiles"})
		elif ab == "ion_cannon":
			out.append({"label": "ION BLAST", "max_cd": 9.0, "active": false, "accent": Color(0.24, 0.80, 1.0), "icon_kind": "ion_cannon"})
		elif ab == "cloak":
			out.append({"label": "CLOAK", "max_cd": 16.0, "active": _cloak_active, "accent": Color(0.42, 0.92, 1.0), "icon_kind": "cloak"})
		elif ab == "force_reflex":
			out.append({"label": "FORCE", "max_cd": 14.0, "active": _force_reflex_t > 0.0, "accent": Color(0.56, 0.92, 1.0), "icon_kind": "force_reflex"})
		elif ab == "turret_overdrive":
			out.append({"label": "TURRET OD", "max_cd": 13.0, "active": _turret_overdrive_t > 0.0, "accent": Color(1.0, 0.66, 0.24), "icon_kind": "turret_overdrive"})
		elif ab == "shield_overcharge":
			out.append({"label": "SHIELD+", "max_cd": 13.5, "active": _shield_overcharge_t > 0.0, "accent": Color(0.28, 0.76, 1.0), "icon_kind": "shield_overcharge"})
		elif ab == "evade_jammer":
			out.append({"label": "JAMMER", "max_cd": 10.5, "active": _evade_jammer_t > 0.0, "accent": Color(0.86, 0.46, 1.0), "icon_kind": "evade_jammer"})
		else:
			out.append({"label": "TORPEDO", "max_cd": 8.5, "active": missile_seeking and missile_seek_slot == slot, "accent": Color(1.0, 0.56, 0.34), "icon_kind": "torp"})
	return out

func trigger_ability(slot: int) -> void:
	if slot < 0 or slot >= 3 or ability_cd[slot] > 0.0:
		return
	var ab: String = ability_slots[slot]
	if _is_lockable_missile_ability(ab):
		# SWBF2 two-press missile flow: Press 1 arms seeker without cooldown; Press 2 fires (homing if locked >= 0.92, else dumbfire).
		if not missile_seeking or missile_seek_slot != slot:
			missile_seeking = true
			missile_seek_slot = slot
			var init_t: Node3D = locked_target if (locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction) else _find_nearest_forward_enemy(2600.0, 0.48)
			missile_seek_target = init_t
			missile_lock_progress = 0.0
			lock_progress = 0.0
			_lock_was_ready = false
			_missile_seek_timeout = 6.0
			return
		var locked_tgt: Node3D = null
		if missile_seek_target != null and is_instance_valid(missile_seek_target) and bool(missile_seek_target.get("alive")) and str(missile_seek_target.get("faction")) != faction and missile_lock_progress >= 0.92:
			locked_tgt = missile_seek_target
		missile_seeking = false
		missile_seek_slot = -1
		missile_seek_target = null
		missile_lock_progress = 0.0
		lock_progress = 0.0
		_lock_was_ready = false
		_missile_seek_timeout = 0.0
		if _cloak_active:
			_end_cloak(true, true)
		if ab == "missile_ripple":
			_missile_ripple_locked_target = locked_tgt
			ability_cd[slot] = 11.0
			_missile_ripple_idx = 0
			_fire_one_ripple_rocket()
			_missile_ripple_left = 5
			_missile_ripple_cd = 0.13
			hud_notice.emit("ROCKET SALVO x6", Color(1.0, 0.62, 0.28), 1.8)
			return
		elif ab == "cluster_missiles":
			ability_cd[slot] = 11.5
			_fire_cluster_missiles(locked_tgt)
			return
		else:
			ability_cd[slot] = 8.5
			if _vfx != null:
				var fwd_t := -global_transform.basis.z
				var port_pos := global_position + fwd_t * (_extent * 0.45)
				if not _torpedo_markers.is_empty():
					var tm: Marker3D = _torpedo_markers[_torp_i % _torpedo_markers.size()]
					_torp_i += 1
					if is_instance_valid(tm):
						port_pos = tm.global_position
				var is_imp: bool = (faction == "empire")
				var torp_col: Color = Color(1.0, 0.56, 0.16) if is_imp else Color(0.28, 0.84, 1.0)
				var kind: String = "concussion" if is_imp else "proton"
				_vfx.fire_torpedo(port_pos, fwd_t, 390.0, torp_col, faction, 135.0, true, locked_tgt, kind)
				add_camera_shake(0.24)
				FlightAudio.play_sfx("torpedo", -7.5)
			return
	if ab == "boost":
		if _vulture_walking:
			_exit_vulture_walker_mode(true)
		boost_t = 3.6 if ship_id == "awing" else 3.4
		ability_cd[slot] = 6.5 if ship_id == "awing" else 7.5
		add_camera_shake(0.28)
		punch_fov(6.0)
		FlightAudio.play_sfx("afterburner", -8.0)
		trigger_astromech_alert()
		if _buzz_droids.size() > 0 or _buzz_missile_active:
			shake_off_buzz_droids("boost")
	elif ab == "torpedo":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 8.5
		if _vfx != null:
			var fwd := -global_transform.basis.z
			var tgt: Node3D = locked_target if (locked_target != null and is_instance_valid(locked_target) and lock_progress >= 1.0) else null
			var port_pos := global_position + fwd * (_extent * 0.45)
			if not _torpedo_markers.is_empty():
				var tm: Marker3D = _torpedo_markers[_torp_i % _torpedo_markers.size()]
				_torp_i += 1
				if is_instance_valid(tm):
					port_pos = tm.global_position
			var is_imp: bool = (faction == "empire")
			var torp_col: Color = Color(1.0, 0.56, 0.16) if is_imp else Color(0.28, 0.84, 1.0)
			var kind: String = "concussion" if is_imp else "proton"
			_vfx.fire_torpedo(port_pos, fwd, 390.0, torp_col, faction, 135.0, true, tgt, kind)
			add_camera_shake(0.24)
			FlightAudio.play_sfx("torpedo", -7.5)
	elif ab == "repair":
		hull = minf(max_hull, hull + max_hull * 0.50)
		_ck_glass_hits = 0
		_ck_glass_damage = 0.0
		_ck_hit_crack_flash = 0.0
		_sync_hull_damage_visual(true)
		shield = maxf(shield, max_shield)
		overheated = false
		weapon_heat = 0.0
		ability_cd[slot] = 14.0
		FlightAudio.play_sfx("repair", -7.5)
	elif ab == "rapid_fire":
		rapid_fire_t = 4.5
		overheated = false
		weapon_heat *= 0.25
		ability_cd[slot] = 13.0
		FlightAudio.play_sfx("sfoils", -7.0)
	elif ab == "seismic":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 14.0
		if _vfx != null:
			var drop_p := global_position - global_transform.basis.y * (_extent * 0.35) + global_transform.basis.z * (_extent * 0.45)
			var drop_v := velocity_world * 0.35 - global_transform.basis.y * 12.0
			_vfx.spawn_seismic_charge(drop_p, drop_v, faction, true, false)
			add_camera_shake(0.55)
			hud_notice.emit("SEISMIC CHARGE DEPLOYED", Color(0.36, 0.94, 1.0), 2.0)
	elif ab == "beam":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 13.0
		if _vfx != null:
			_vfx.fire_composite_beam(self, 2.2, faction, true)
			add_camera_shake(0.38)
			FlightAudio.play_sfx("torpedo", -6.0)
			hud_notice.emit("COMPOSITE BEAM ENGAGED", Color(0.30, 1.0, 0.46), 2.0)
	elif ab == "tow_cable":
		ability_cd[slot] = 1.6
		tow_cable_requested.emit(self)
	elif ab == "missile_ripple":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 11.0
		_missile_ripple_idx = 0
		_fire_one_ripple_rocket()
		_missile_ripple_left = 5
		_missile_ripple_cd = 0.13
		hud_notice.emit("ROCKET SALVO x6", Color(1.0, 0.62, 0.28), 1.8)
	elif ab == "cluster_missiles":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 11.5
		_fire_cluster_missiles()
	elif ab == "ion_cannon":
		if _cloak_active:
			_end_cloak(true, true)
		ability_cd[slot] = 9.0
		_fire_ion_cannon_burst()
	elif ab == "cloak":
		ability_cd[slot] = 16.0
		_start_cloak(5.5)
	elif ab == "force_reflex":
		ability_cd[slot] = 14.0
		_force_reflex_t = 4.5
		weapon_heat = 0.0
		overheated = false
		_ck_alert_col = Color(0.46, 0.92, 1.0)
		_ck_alert_flash = 0.65
		punch_fov(3.5)
		FlightAudio.play_sfx("repair", -9.5)
		trigger_astromech_alert()
		hud_notice.emit("FORCE REFLEX ACTIVE", Color(0.58, 0.94, 1.0), 1.8)
	elif ab == "turret_overdrive":
		ability_cd[slot] = 13.0
		_turret_overdrive_t = 6.5
		_rear_turret_cd = 0.0
		add_camera_shake(0.16)
		FlightAudio.play_sfx("sfoils", -7.5)
		hud_notice.emit("AUTO-TURRET OVERDRIVE", Color(1.0, 0.72, 0.28), 2.0)
	elif ab == "shield_overcharge":
		ability_cd[slot] = 13.5
		var cap_base: float = maxf(max_shield, 60.0)
		shield = minf(cap_base * 1.35, shield + cap_base * 0.60)
		_shield_overcharge_t = 6.0
		_shield_regen_delay = 0.0
		_ck_alert_col = Color(0.26, 0.86, 1.0)
		_ck_alert_flash = 0.85
		FlightAudio.play_sfx("repair", -8.0)
		hud_notice.emit("SHIELDS OVERCHARGED", Color(0.32, 0.84, 1.0), 1.8)
	elif ab == "evade_jammer":
		ability_cd[slot] = 10.5
		_evade_jammer_t = 3.5
		_jammer_pulse_cd = 0.45
		speed = maxf(speed, base_speed * 1.28)
		_break_enemy_locks_and_homing()
		_refresh_effective_cloud_cover()
		add_camera_shake(0.20)
		punch_fov(4.5)
		FlightAudio.play_sfx("afterburner", -9.0)
		if _buzz_droids.size() > 0 or _buzz_missile_active:
			shake_off_buzz_droids("boost")
		hud_notice.emit("ECM JAMMER - EVASIVE SURGE", Color(0.88, 0.56, 1.0), 1.8)

func deflect_velocity_from_normal(push_normal: Vector3) -> void:
	if not alive or _vulture_walking:
		return
	var n := push_normal.normalized()
	if n.length_squared() < 0.01:
		n = Vector3.UP
	var vn: float = _vel_dir.dot(n)
	if vn < 0.12:
		_vel_dir = (_vel_dir - n * (vn - 0.25)).normalized()
	var fwd := -global_transform.basis.z
	var fn: float = fwd.dot(n)
	if fn < 0.18:
		var target_fwd := (fwd - n * (fn - 0.30)).normalized()
		if target_fwd.length_squared() > 0.01:
			var ref_up := global_transform.basis.y.normalized()
			if absf(target_fwd.dot(ref_up)) > 0.94:
				ref_up = Vector3.RIGHT if absf(target_fwd.dot(Vector3.RIGHT)) < 0.85 else Vector3.UP
			var target_b := _build_look_xf(global_position, global_position + target_fwd * 40.0, ref_up).basis.orthonormalized()
			global_transform.basis = global_transform.basis.orthonormalized().slerp(target_b, 0.42).orthonormalized()

func apply_collision_bounce(push_normal: Vector3, dmg: float, notice_msg: String) -> void:
	if not alive or _vulture_walking:
		return
	var n := push_normal.normalized()
	if n.length_squared() < 0.01:
		n = Vector3.UP
	deflect_velocity_from_normal(n)
	if _collision_cd > 0.0:
		return
	_collision_cd = 0.50
	global_position += n * maxf(4.5, _extent * 0.42)
	_vel_dir = (_vel_dir - n * (1.85 * minf(0.0, _vel_dir.dot(n)))).normalized()
	if _vel_dir.dot(n) < 0.18:
		_vel_dir = (_vel_dir + n * 0.65).normalized()
	var fwd := -global_transform.basis.z
	if fwd.dot(n) < 0.25:
		var target_fwd := (fwd - n * (fwd.dot(n) - 0.38)).normalized()
		if target_fwd.length_squared() > 0.01:
			var ref_up := global_transform.basis.y.normalized()
			if absf(target_fwd.dot(ref_up)) > 0.94:
				ref_up = Vector3.RIGHT if absf(target_fwd.dot(Vector3.RIGHT)) < 0.85 else Vector3.UP
			var target_b := _build_look_xf(global_position, global_position + target_fwd * 40.0, ref_up).basis.orthonormalized()
			global_transform.basis = global_transform.basis.orthonormalized().slerp(target_b, 0.55).orthonormalized()
	speed = maxf(base_speed * 0.38, speed * 0.58)
	add_camera_shake(0.62)
	if _vfx != null:
		_vfx.spawn_explosion(global_position - n * (_extent * 0.35), 1.1, Color(1.0, 0.66, 0.24), false)
	if dmg > 0.0:
		var saved_inv: float = spawn_invuln_t
		if saved_inv > 0.0 and _elapsed >= 1.2:
			spawn_invuln_t = 0.0
		apply_damage(dmg)
		if saved_inv > 0.0 and _elapsed >= 1.2 and alive:
			spawn_invuln_t = saved_inv
	if not notice_msg.is_empty():
		hud_notice.emit(notice_msg, Color(1.0, 0.44, 0.24), 1.8)

func set_map_bounds(b_min: Vector3, b_max: Vector3, center: Vector3) -> void:
	_map_bounds_enabled = true
	_map_bounds_min = b_min
	_map_bounds_max = b_max
	_map_bounds_center = center

func _apply_map_boundary_turnback(delta: float) -> void:
	if not _map_bounds_enabled or not alive or _in_preview or _vulture_walking:
		return
	_map_turnback_notice_cd = maxf(0.0, _map_turnback_notice_cd - delta)
	var pos: Vector3 = global_position
	var out_x: bool = pos.x < _map_bounds_min.x or pos.x > _map_bounds_max.x
	var out_z: bool = pos.z < _map_bounds_min.z or pos.z > _map_bounds_max.z
	var out_y: bool = pos.y < _map_bounds_min.y or pos.y > _map_bounds_max.y
	if out_x or out_z or out_y:
		_map_turnback_t = maxf(_map_turnback_t, 1.35)
		if _map_turnback_notice_cd <= 0.0:
			_map_turnback_notice_cd = 3.0
			hud_notice.emit("SECTOR BOUNDARY - RETURNING TO COMBAT ZONE", Color(1.0, 0.72, 0.24), 2.4)
	if _map_turnback_t > 0.0:
		_map_turnback_t = maxf(0.0, _map_turnback_t - delta)
		var tgt_y: float = clampf(_map_bounds_center.y, _map_bounds_min.y + 70.0, _map_bounds_max.y - 70.0)
		var to_c: Vector3 = Vector3(_map_bounds_center.x - global_position.x, tgt_y - global_position.y, _map_bounds_center.z - global_position.z)
		if to_c.length_squared() > 1.0:
			var want_dir: Vector3 = to_c.normalized()
			var cur_fwd: Vector3 = (-global_transform.basis.z).normalized()
			var side_dot: float = global_transform.basis.x.dot(want_dir)
			var up_ref: Vector3 = Vector3.UP if absf(want_dir.y) < 0.94 else Vector3.RIGHT
			var tgt_b: Basis = Basis.looking_at(want_dir, up_ref).orthonormalized() * Basis(Vector3.BACK, clampf(-side_dot * 0.65, -0.65, 0.65))
			global_transform.basis = global_transform.basis.orthonormalized().slerp(tgt_b, 1.0 - exp(-3.4 * delta)).orthonormalized()
			_vel_dir = _vel_dir.lerp(want_dir, 1.0 - exp(-4.2 * delta)).normalized()
			_ang_vel *= exp(-6.0 * delta)
			if not (out_x or out_z or out_y) and cur_fwd.dot(want_dir) > 0.76:
				_map_turnback_t = 0.0
		global_position.x = clampf(global_position.x, _map_bounds_min.x - 210.0, _map_bounds_max.x + 210.0)
		global_position.z = clampf(global_position.z, _map_bounds_min.z - 210.0, _map_bounds_max.z + 210.0)
		global_position.y = clampf(global_position.y, _map_bounds_min.y - 6.0, _map_bounds_max.y + 180.0)

func set_atmo_bank_enabled(v: bool) -> void:
	_atmo_bank_enabled = v
	if _wing_trails != null:
		_wing_trails.set_atmosphere_active(v)

func set_paused(p: bool) -> void:
	paused = p
	if p:
		aim_stick = Vector2.ZERO
		clear_touch_inputs()
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	elif not _in_preview and not VRManager.vr_active and _uses_kbm() and not SquadronState.is_mobile_platform():
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func add_camera_shake(amount: float) -> void:
	var clamped: float = clampf(amount, 0.0, 1.0)
	if clamped <= 0.001:
		return
	var delta_imp: float = clampf(clamped - _shake_mag * 0.45, 0.05, 0.68)
	_shake_mag = minf(1.0, maxf(_shake_mag, clamped))
	_hit_dir_toggle = -_hit_dir_toggle
	var side_s: float = _hit_dir_toggle * (0.72 + 0.28 * sin(_elapsed * 7.3))
	var vert_s: float = -0.52 + 0.34 * cos(_elapsed * 5.9)
	# Smooth velocity-only spring impulse: zero frame-1 position snap/twitch
	_hit_spring_vel += Vector3(side_s * 1.40, vert_s * 1.05, 0.90) * delta_imp
	_hit_spring_vel = _hit_spring_vel.limit_length(2.2)
	_hit_roll_vel = clampf(_hit_roll_vel + side_s * delta_imp * 0.40, -0.48, 0.48)

func punch_fov(deg: float) -> void:
	_fov_punch = clampf(_fov_punch + deg, -5.0, 8.0)

func set_preview_camera(world_pos: Vector3, look_pt: Vector3, up_vec: Vector3, fov_deg: float) -> void:
	_in_preview = true
	_cam_blend_t = 1.0
	if camera == null:
		return
	camera.top_level = true
	camera.fov = fov_deg
	camera.look_at_from_position(world_pos, look_pt, up_vec)

func set_free_orbit_preview(yaw_rad: float, pitch_rad: float) -> void:
	_free_orbit_active = true
	_cam_look_mode = "normal"
	_free_orbit_yaw = yaw_rad
	_free_orbit_pitch = clampf(pitch_rad, -1.15, 1.25)
	_sync_camera_mode_state(true)
	if camera != null and vr_rig == null:
		var ship_fwd := -global_transform.basis.z
		var ship_up := global_transform.basis.y
		var ship_right := global_transform.basis.x
		var dist_mul: float = 1.56 if float(_cam_prof.get("back", 1.42)) > 1.55 else 1.48
		var dist := _extent * dist_mul
		var cp := cos(_free_orbit_pitch)
		var sp := sin(_free_orbit_pitch)
		var sy := sin(_free_orbit_yaw)
		var cy := cos(_free_orbit_yaw)
		_orbit_local_off = Vector3(sy * cp * dist, sp * dist, cy * cp * dist)
		_orbit_local_init = true
		var target_p := global_position - ship_fwd * (cy * cp * dist) + ship_right * (sy * cp * dist) + ship_up * (sp * dist)
		camera.fov = 64.0
		camera.look_at_from_position(target_p, global_position, ship_up)

func _toggle_free_orbit() -> void:
	cam_user_switched = true
	_free_orbit_active = not _free_orbit_active
	if _free_orbit_active:
		_cam_look_mode = "normal"
		_free_orbit_yaw = 0.62
		_free_orbit_pitch = 0.24
	_sync_camera_mode_state(false)
	FlightAudio.play_sfx("ui_switch", -11.0)
	hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.6)

func get_camera_mode_label() -> String:
	if _free_orbit_active:
		return "FREE ORBIT"
	if _cam_look_mode == "rear":
		return "REAR VIEW"
	if _cam_look_mode == "top":
		return "TOP VIEW"
	if cam_mode == 1:
		return "NEAR"
	if cam_mode == 2:
		return "COCKPIT"
	return "FAR"

func is_in_cockpit_view() -> bool:
	return (vr_rig != null) or (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal" and alive)

func update_cockpit_diegetic_hud(contacts: Array, speed_f: float, alt_text: String) -> void:
	if _diegetic_hud == null or not is_instance_valid(_diegetic_hud) or _desktop_cockpit == null or not is_instance_valid(_desktop_cockpit) or not _desktop_cockpit.visible:
		return
	_diegetic_hud.update_telemetry(
		self,
		contacts,
		hull / maxf(1.0, max_hull),
		shield / maxf(1.0, max_shield),
		speed_f,
		weapon_heat,
		overheated,
		boost_t > 0.0,
		ability_cd,
		get_ability_hud_specs(),
		get_fire_link_label(),
		lock_progress,
		alt_text,
		_buzz_droids.size()
	)

func _ensure_desktop_cockpit() -> void:
	if _desktop_cockpit != null or vr_rig != null:
		return
	_desktop_cockpit = ShipCatalog.instantiate_cockpit(ship_id)
	add_child(_desktop_cockpit)
	var sp := ShipCatalog.get_cockpit_spec(ship_id)
	_desktop_cockpit.position = -(sp.get("eye", Vector3(0.0, 0.02, 0.12)) as Vector3)
	_diegetic_hud = DIEGETIC_HUD_SCR.new() as Node3D
	_diegetic_hud.name = "CockpitDiegeticHUD"
	_desktop_cockpit.add_child(_diegetic_hud)
	_diegetic_hud.setup(ship_id, _desktop_cockpit, sp)
	_bind_cockpit_glass_reflection_tex(_desktop_cockpit)
	_set_visual_layers(_desktop_cockpit, _cockpit_layer())
	_configure_cockpit_shadows(_desktop_cockpit)
	_desktop_cockpit_ext = ShipCatalog.instantiate_cockpit_exterior_shell(ship_id)
	if _desktop_cockpit_ext != null:
		_desktop_cockpit.add_child(_desktop_cockpit_ext)
		_set_visual_layers(_desktop_cockpit_ext, _cockpit_ext_layer())
	_setup_desktop_cockpit_lights()

func _bind_cockpit_glass_reflection_tex(ck_root: Node3D) -> void:
	if ck_root == null or not is_instance_valid(ck_root) or _diegetic_hud == null or not is_instance_valid(_diegetic_hud):
		return
	if not _diegetic_hud.has_method("get_viewport_texture"):
		return
	var vp_tex: Variant = _diegetic_hud.call("get_viewport_texture")
	if vp_tex == null:
		return
	var gm_v: Variant = ck_root.get_meta("cockpit_glass_mats") if ck_root.has_meta("cockpit_glass_mats") else null
	if gm_v is Array:
		for g_any in (gm_v as Array):
			var gsm := g_any as ShaderMaterial
			if gsm != null:
				gsm.set_shader_parameter("dash_refl_tex", vp_tex)
				gsm.set_shader_parameter("has_dash_refl", 1.0)

func set_cockpit_damage_preview(frac: float, hit_flash: float = 0.0) -> void:
	_ck_glass_damage = clampf(frac, 0.0, 1.0)
	_ck_hit_crack_flash = clampf(hit_flash, 0.0, 1.0)
	_ck_glass_hits = roundi(_ck_glass_damage * 5.0)
	if _desktop_cockpit != null and is_instance_valid(_desktop_cockpit):
		_sync_curved_cockpit_glass(_desktop_cockpit)

func _configure_cockpit_shadows(node: Node) -> void:
	if node == null:
		return
	var is_hud_branch: bool = (node == _diegetic_hud) or ("diegetic" in node.name.to_lower())
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var nlow: String = mi.name.to_lower()
		var is_glass_or_hud: bool = is_hud_branch or ("glass" in nlow) or ("window" in nlow) or ("hud" in nlow) or (("canopy" in nlow) and not ("frame" in nlow) and not ("strut" in nlow) and not ("hoop" in nlow) and not ("arch" in nlow))
		if not is_glass_or_hud and mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat != null:
					var mlow: String = mat.resource_name.to_lower()
					if ("glass" in mlow) or ("window" in mlow) or ("hud" in mlow) or (("canopy" in mlow) and not ("frame" in mlow)):
						is_glass_or_hud = true
						break
					if mat is StandardMaterial3D and (mat as StandardMaterial3D).transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
						is_glass_or_hud = true
						break
		if is_glass_or_hud:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		else:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_DOUBLE_SIDED
	for ch in node.get_children():
		if is_hud_branch:
			if ch is MeshInstance3D:
				(ch as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		else:
			_configure_cockpit_shadows(ch)

func _setup_desktop_cockpit_lights() -> void:
	if _desktop_cockpit == null or _ck_dash_light != null:
		return
	var sl := ship_id.to_lower()
	var is_eta2: bool = sl.begins_with("eta2")
	var use_shadows: bool = not SquadronState.is_mobile_mode()
	var dash_col := Color(0.84, 0.64, 0.36)
	if _diegetic_hud != null and is_instance_valid(_diegetic_hud) and _diegetic_hud.has_method("get_theme"):
		var theme_v: Variant = _diegetic_hud.call("get_theme")
		if theme_v is Dictionary and (theme_v as Dictionary).has("dash_light"):
			dash_col = (theme_v as Dictionary)["dash_light"]
	elif "vulture" in sl or "tridroid" in sl or "hyena" in sl or "tie_droid" in sl:
		dash_col = Color(0.82, 0.38, 0.20)
	elif "laat" in sl:
		dash_col = Color(0.82, 0.70, 0.54)
	elif "firespray" in sl:
		dash_col = Color(0.84, 0.46, 0.26)
	elif "uwing" in sl:
		dash_col = Color(0.52, 0.78, 0.56)
	elif "snowspeeder" in sl or "vwing_airspeeder" in sl:
		dash_col = Color(0.86, 0.44, 0.32)
	elif sl == "n1" or "naboo" in sl:
		dash_col = Color(0.54, 0.78, 0.94)
	elif "tie" in sl or "lambda" in sl or "sentinel" in sl:
		dash_col = Color(0.76, 0.34, 0.26)
	var c_mask := _cockpit_layer()

	# Dedicated high-resolution cockpit sun-shaft light casting crisp real-time 3D canopy strut shadows!
	_ck_sun_light = SpotLight3D.new()
	_ck_sun_light.name = "CockpitSunShadowLight"
	_ck_sun_light.light_color = Color(1.0, 0.95, 0.86)
	_ck_sun_light.light_energy = 2.0 if is_eta2 else 2.6
	_ck_sun_light.light_specular = 1.45
	_ck_sun_light.spot_range = 9.5
	_ck_sun_light.spot_angle = 54.0
	_ck_sun_light.spot_attenuation = 0.22
	_ck_sun_light.spot_angle_attenuation = 0.24
	_ck_sun_light.light_cull_mask = c_mask
	_ck_sun_light.shadow_enabled = use_shadows
	_ck_sun_light.shadow_bias = 0.008
	_ck_sun_light.shadow_normal_bias = 0.026
	_ck_sun_light.shadow_blur = 1.75
	_ck_sun_light.shadow_opacity = 0.92
	_ck_sun_light.light_volumetric_fog_energy = 0.0
	_ck_sun_light.position = Vector3(1.6, 2.6, -1.8)
	add_child(_ck_sun_light)

	# Subtle sky/planet bounce light from above canopy so shadow troughs stay readable and atmospheric
	_ck_rim_light = OmniLight3D.new()
	_ck_rim_light.name = "CockpitSkyBounceLight"
	_ck_rim_light.light_color = _cached_sky_col
	_ck_rim_light.light_energy = 0.12 if is_eta2 else 0.24
	_ck_rim_light.light_specular = 1.55
	_ck_rim_light.omni_range = 3.2
	_ck_rim_light.light_cull_mask = c_mask
	_ck_rim_light.shadow_enabled = false
	_ck_rim_light.light_volumetric_fog_energy = 0.0
	_ck_rim_light.position = Vector3(0.0, 0.56, -0.42)
	add_child(_ck_rim_light)

	# Crisp forward canopy specular catch-light so brushed metal bezels & molded clearcoat plastic gleam realistically even in space
	_ck_spec_light = OmniLight3D.new()
	_ck_spec_light.name = "CockpitSpecularCatchLight"
	_ck_spec_light.light_color = _cached_sky_col.lerp(Color(0.86, 0.92, 1.0), 0.45)
	_ck_spec_light.light_energy = 0.09 if is_eta2 else 0.14
	_ck_spec_light.light_specular = 2.0
	_ck_spec_light.omni_range = 2.6
	_ck_spec_light.omni_attenuation = 1.45
	_ck_spec_light.light_cull_mask = c_mask
	_ck_spec_light.shadow_enabled = false
	_ck_spec_light.light_volumetric_fog_energy = 0.0
	_ck_spec_light.position = Vector3(0.18, 0.44, -0.76)
	add_child(_ck_spec_light)

	# Intimate instrument-console glow light illuminating glare shield, stick & lower struts in shadow
	_ck_dash_light = OmniLight3D.new()
	_ck_dash_light.light_color = dash_col
	_ck_dash_light.light_energy = 0.36 if is_eta2 else 0.56
	_ck_dash_light.light_specular = 1.45
	_ck_dash_light.omni_range = 1.75
	_ck_dash_light.omni_attenuation = 1.35
	_ck_dash_light.light_cull_mask = c_mask
	_ck_dash_light.shadow_enabled = false
	_ck_dash_light.light_volumetric_fog_energy = 0.0
	_ck_dash_light.position = Vector3(0.0, -0.14, -0.52)
	add_child(_ck_dash_light)

	# Forward weapon flash light casting dynamic colored shadows across canopy frame & dashboard when firing!
	_ck_muzzle_light = OmniLight3D.new()
	_ck_muzzle_light.light_color = laser_color
	_ck_muzzle_light.light_energy = 0.0
	_ck_muzzle_light.light_specular = 1.75
	_ck_muzzle_light.omni_range = 5.2
	_ck_muzzle_light.light_cull_mask = c_mask
	_ck_muzzle_light.shadow_enabled = use_shadows
	_ck_muzzle_light.shadow_bias = 0.014
	_ck_muzzle_light.shadow_normal_bias = 0.030
	_ck_muzzle_light.shadow_blur = 1.5
	_ck_muzzle_light.light_volumetric_fog_energy = 0.0
	_ck_muzzle_light.position = Vector3(0.0, 0.22, -1.65)
	add_child(_ck_muzzle_light)

	_ck_alert_light = OmniLight3D.new()
	_ck_alert_light.light_color = _ck_alert_col
	_ck_alert_light.light_energy = 0.0
	_ck_alert_light.omni_range = 3.2
	_ck_alert_light.light_cull_mask = c_mask
	_ck_alert_light.shadow_enabled = false
	_ck_alert_light.light_volumetric_fog_energy = 0.0
	_ck_alert_light.position = Vector3(0.0, 0.18, -0.22)
	add_child(_ck_alert_light)

func set_crash_fx(cfx: StarshipCrashFX, in_space: bool, floor_y: float, is_water: bool) -> void:
	_crash_fx = cfx
	_crash_in_space = in_space
	_crash_floor_y = floor_y
	_crash_is_water = is_water

func set_cockpit_fire_preview(col: Color) -> void:
	cam_mode = 2
	_free_orbit_active = false
	_cam_look_mode = "normal"
	_sync_camera_mode_state(true)
	_ck_muzzle_col = col
	_ck_muzzle_flash = 1.0
	if _ck_muzzle_light != null:
		_ck_muzzle_light.light_color = col
		_ck_muzzle_light.light_energy = 7.2
	if _desktop_cockpit != null and _desktop_cockpit.visible:
		_sync_curved_cockpit_glass(_desktop_cockpit)
	if vr_rig != null:
		vr_rig.trigger_muzzle_flash(col)
		var vr_ck := vr_rig.get_node_or_null("VrCockpitModel") as Node3D
		if vr_ck != null:
			_sync_curved_cockpit_glass(vr_ck)

func _sync_hull_damage_visual(force: bool = false) -> void:
	if _model == null or not is_instance_valid(_model):
		return
	var frac: float = 1.0 - clampf(hull / maxf(1.0, max_hull), 0.0, 1.0)
	if force or absf(frac - _last_hull_dmg_frac) >= 0.025 or (frac <= 0.001 and _last_hull_dmg_frac > 0.001):
		_last_hull_dmg_frac = frac
		ShipCatalog.set_hull_damage_frac(_model, frac)
		if _desktop_cockpit_ext != null and is_instance_valid(_desktop_cockpit_ext):
			ShipCatalog.set_hull_damage_frac(_desktop_cockpit_ext, frac)

func _sync_curved_cockpit_glass(ck_root: Node3D) -> void:
	if ck_root == null or not is_instance_valid(ck_root):
		return
	var synced_v: Variant = ck_root.get_meta("cockpit_synced_mats") if ck_root.has_meta("cockpit_synced_mats") else null
	var fallback_mat: ShaderMaterial = (ck_root.get_meta("curved_canopy_mat") as ShaderMaterial) if ck_root.has_meta("curved_canopy_mat") else null
	var has_list: bool = (synced_v is Array) and not (synced_v as Array).is_empty()
	var has_ck_sun: bool = (_ck_sun_light != null and is_instance_valid(_ck_sun_light))
	if not has_list and fallback_mat == null and not has_ck_sun:
		return
	if not _sun_lookup_done or (_cached_sun_light != null and not is_instance_valid(_cached_sun_light)):
		_cached_sun_light = null
		_cached_world_env = null
		var tree := get_tree()
		var cur_scene := tree.current_scene if tree != null else null
		if cur_scene != null:
			_sun_lookup_done = true
			var best_e: float = -1.0
			var mask_out_ck: int = _cockpit_layer() if (has_ck_sun and not SquadronState.is_mobile_mode()) else 0
			for ch in cur_scene.get_children():
				if ch is DirectionalLight3D:
					var dl := ch as DirectionalLight3D
					if mask_out_ck != 0:
						dl.light_cull_mask &= ~mask_out_ck
					if dl.visible and dl.light_energy > best_e:
						best_e = dl.light_energy
						_cached_sun_light = dl
				elif ch is WorldEnvironment and _cached_world_env == null:
					_cached_world_env = ch as WorldEnvironment
			for n in cur_scene.find_children("*", "DirectionalLight3D", true, false):
				if n is DirectionalLight3D:
					var dl2 := n as DirectionalLight3D
					if mask_out_ck != 0:
						dl2.light_cull_mask &= ~mask_out_ck
					if _cached_sun_light == null and dl2.visible and dl2.light_energy > best_e:
						best_e = dl2.light_energy
						_cached_sun_light = dl2
			if _cached_sun_light != null:
				_ck_sun_energy = clampf(_cached_sun_light.light_energy, 0.85, 3.4)
			if _cached_world_env != null and _cached_world_env.environment != null:
				var env := _cached_world_env.environment
				var sc_c: Color = env.ambient_light_color
				if env.sky != null and env.sky.sky_material is ShaderMaterial:
					var sky_sm := env.sky.sky_material as ShaderMaterial
					var ab_v: Variant = sky_sm.get_shader_parameter("atmo_blend")
					var ab_f: float = float(ab_v) if (ab_v is float or ab_v is int) else 1.0
					if ab_f < 0.35:
						var pb_v: Variant = sky_sm.get_shader_parameter("ibl_planet_bounce")
						var pb_c: Color = (pb_v as Color) if (pb_v is Color) else Color(0.24, 0.34, 0.48)
						sc_c = Color(0.025, 0.035, 0.055).lerp(pb_c * 0.22, 0.60)
					else:
						var hc_v: Variant = sky_sm.get_shader_parameter("horizon_col")
						if hc_v is Color:
							sc_c = (hc_v as Color).lerp(Color(0.49, 0.72, 0.92), 0.35)
				if (sc_c.r + sc_c.g + sc_c.b) > 0.03:
					_cached_sky_col = sc_c
	var world_sun_dir := Vector3(0.45, 0.72, -0.52).normalized()
	var sun_col_v := Color(1.0, 0.95, 0.86)
	if _cached_sun_light != null and is_instance_valid(_cached_sun_light):
		world_sun_dir = _cached_sun_light.global_transform.basis.z.normalized()
		sun_col_v = _cached_sun_light.light_color
		_ck_sun_energy = clampf(_cached_sun_light.light_energy, 0.85, 3.4)
	# Drive real-time shadow-casting cockpit sun-shaft SpotLight3D + sky bounce for ALL 82 cockpits!
	if has_ck_sun and ck_root == _desktop_cockpit:
		var ship_sun: Vector3 = (global_transform.basis.orthonormalized().inverse() * world_sun_dir).normalized()
		var ck_focus := Vector3(0.0, -0.06, -0.34)
		var sun_pos: Vector3 = ck_focus + ship_sun * 3.6
		var sun_fwd: Vector3 = (ck_focus - sun_pos).normalized()
		var up_ref := Vector3.UP if absf(sun_fwd.y) < 0.96 else Vector3.RIGHT
		_ck_sun_light.transform = Transform3D(Basis.IDENTITY.looking_at(sun_fwd, up_ref), sun_pos)
		_ck_sun_light.light_color = sun_col_v
		# Smoothly eclipse direct sunlight when sun falls behind the ship's solid armored floor (and diffuse inside thick clouds)
		var floor_vis: float = smoothstep(-0.34, 0.14, ship_sun.y)
		var eta_scale: float = 0.72 if ship_id.begins_with("eta2") else 1.0
		var cloud_dim: float = 1.0 - _atmo_turb * 0.42
		_ck_sun_light.light_energy = clampf(_ck_sun_energy * 1.68 * eta_scale, 1.45, 4.2) * floor_vis * cloud_dim
		var re_flick: float = 0.84 + 0.16 * sin(_elapsed * 29.0)
		if _ck_rim_light != null and is_instance_valid(_ck_rim_light):
			var rim_c: Color = _cached_sky_col
			if _atmo_reentry > 0.01:
				rim_c = rim_c.lerp(Color(1.0, 0.44, 0.10), clampf(_atmo_reentry * 0.92, 0.0, 0.92))
			elif _atmo_ascent > 0.01:
				rim_c = rim_c.lerp(Color(0.58, 0.84, 1.0), clampf(_atmo_ascent * 0.65, 0.0, 0.65))
			_ck_rim_light.light_color = rim_c
			var sky_lum: float = clampf((_cached_sky_col.r + _cached_sky_col.g + _cached_sky_col.b) / 1.4, 0.35, 1.0)
			_ck_rim_light.light_energy = (0.12 if ship_id.begins_with("eta2") else 0.24) * sky_lum + _atmo_reentry * 1.15 * re_flick + _atmo_turb * 0.26 + _atmo_ascent * 0.34
		if _ck_spec_light != null and is_instance_valid(_ck_spec_light):
			var sp_c: Color = _cached_sky_col.lerp(sun_col_v, 0.35).lerp(Color(0.88, 0.93, 1.0), 0.35)
			if _atmo_reentry > 0.01:
				sp_c = sp_c.lerp(Color(1.0, 0.56, 0.16), clampf(_atmo_reentry * 0.88, 0.0, 0.88))
			elif _atmo_ascent > 0.01:
				sp_c = sp_c.lerp(Color(0.76, 0.92, 1.0), clampf(_atmo_ascent * 0.60, 0.0, 0.60))
			_ck_spec_light.light_color = sp_c
			var spec_e: float = 0.10 if ship_id.begins_with("eta2") else 0.16
			_ck_spec_light.light_energy = spec_e * clampf(0.65 + floor_vis * 0.55, 0.65, 1.2) + _atmo_reentry * 0.42 * re_flick + _atmo_ascent * 0.14
	var ref_node: Node3D = ck_root.get_meta("cockpit_ref_node", null) as Node3D
	if ref_node == null or not is_instance_valid(ref_node):
		ref_node = ck_root.get_meta("curved_canopy_mesh", null) as Node3D
	if ref_node == null or not is_instance_valid(ref_node):
		ref_node = ck_root
	var local_sun: Vector3 = (ref_node.global_transform.basis.orthonormalized().inverse() * world_sun_dir).normalized()
	var dash_col_v: Color = _ck_dash_light.light_color if (_ck_dash_light != null and is_instance_valid(_ck_dash_light)) else (ck_root.get_meta("cockpit_accent", Color(0.32, 0.88, 1.0)) as Color)
	var m_int: float = _ck_muzzle_flash * 0.72
	if has_list:
		var mats_arr: Array = synced_v as Array
		for i in range(mats_arr.size()):
			var sm: ShaderMaterial = mats_arr[i] as ShaderMaterial
			if sm != null:
				sm.set_shader_parameter("ck_sun_dir", local_sun)
				sm.set_shader_parameter("ck_sun_col", sun_col_v)
				sm.set_shader_parameter("ck_sky_col", _cached_sky_col)
				sm.set_shader_parameter("ck_dash_col", dash_col_v)
				sm.set_shader_parameter("ck_muzzle_col", _ck_muzzle_col)
				sm.set_shader_parameter("ck_muzzle_int", m_int)
				sm.set_shader_parameter("ck_damage", _ck_glass_damage)
				sm.set_shader_parameter("ck_hit_flash", _ck_hit_crack_flash)
				sm.set_shader_parameter("ck_reentry", _atmo_reentry)
				sm.set_shader_parameter("ck_cloud_mist", _atmo_turb)
				sm.set_shader_parameter("ck_ascent", _atmo_ascent)
	elif fallback_mat != null:
		fallback_mat.set_shader_parameter("ck_sun_dir", local_sun)
		fallback_mat.set_shader_parameter("ck_sun_col", sun_col_v)
		fallback_mat.set_shader_parameter("ck_sky_col", _cached_sky_col)
		fallback_mat.set_shader_parameter("ck_dash_col", dash_col_v)
		fallback_mat.set_shader_parameter("ck_muzzle_col", _ck_muzzle_col)
		fallback_mat.set_shader_parameter("ck_muzzle_int", m_int)
		fallback_mat.set_shader_parameter("ck_damage", _ck_glass_damage)
		fallback_mat.set_shader_parameter("ck_hit_flash", _ck_hit_crack_flash)
		fallback_mat.set_shader_parameter("ck_reentry", _atmo_reentry)
		fallback_mat.set_shader_parameter("ck_cloud_mist", _atmo_turb)
		fallback_mat.set_shader_parameter("ck_ascent", _atmo_ascent)

const COCKPIT_BASE_FOV: float = 66.0
const COCKPIT_BOOST_FOV: float = 73.0
const COCKPIT_GLASS_FORWARD_Z: float = -0.095
const COCKPIT_GLASS_LIFT_Y: float = 0.012

func _apply_cockpit_camera_now() -> void:
	if camera == null:
		return
	var ck_rumble: float = _shake_smooth * _shake_smooth
	var ck_shk_x: float = clampf(_hit_spring_pos.x * 0.020 + ck_rumble * 0.0045 * sin(_shake_time), -0.026, 0.026)
	var ck_shk_y: float = clampf(_hit_spring_pos.y * 0.016 + ck_rumble * 0.0038 * cos(_shake_time * 0.87 + 0.5), -0.020, 0.020)
	var ck_shk_z: float = clampf(_hit_spring_pos.z * 0.015, -0.016, 0.022)
	var ck_shk_roll: float = clampf(_hit_roll_pos * 0.32 + ck_rumble * 0.006 * sin(_shake_time * 0.74), -0.020, 0.020)
	var ck_off := Vector3(_cockpit_sway_x * 0.25 + ck_shk_x, COCKPIT_GLASS_LIFT_Y + _cockpit_sway_y * 0.25 + ck_shk_y, COCKPIT_GLASS_FORWARD_Z + _recoil * 0.05 + ck_shk_z)
	var ck_basis := Basis.from_euler(Vector3(_cockpit_sway_y + ck_shk_y * 0.55, _cockpit_sway_x - ck_shk_x * 0.45, _cockpit_sway_roll + ck_shk_roll))
	camera.global_transform = global_transform * Transform3D(ck_basis, ck_off)

func _build_look_xf(eye: Vector3, target: Vector3, up_vec: Vector3) -> Transform3D:
	var fwd := target - eye
	if fwd.length_squared() < 0.0001:
		return Transform3D(global_transform.basis.orthonormalized(), eye)
	var safe_up := up_vec.normalized() if up_vec.length_squared() > 0.0001 else Vector3.UP
	if absf(fwd.normalized().dot(safe_up)) > 0.995:
		safe_up = global_transform.basis.y.normalized()
	if absf(fwd.normalized().dot(safe_up)) > 0.995:
		safe_up = Vector3.RIGHT
	return Transform3D(Basis.IDENTITY.looking_at(fwd, safe_up), eye)

func _sync_camera_mode_state(immediate: bool = false) -> void:
	if vr_rig != null or camera == null:
		return
	var use_ck: bool = (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal" and alive)
	# Capture current camera transform in ship-local space BEFORE changing mode
	if not immediate and is_inside_tree():
		var inv_s := global_transform.affine_inverse()
		var loc := inv_s * camera.global_transform
		_cam_from_local_pos = loc.origin
		_cam_from_local_basis = loc.basis.orthonormalized()
		_cam_from_fov = camera.fov

	# Keep exterior _model visible always so the OTHER splitscreen pilot sees your hull!
	if _model != null:
		_model.visible = alive
	# NEVER toggle camera.top_level between Cockpit and Exterior modes (prevents 1-frame Godot world jump!)
	camera.top_level = (_external_cam_vp == null)

	var ck_cut: bool = immediate or (use_ck != _last_use_ck)
	var ship_fwd := -global_transform.basis.z
	var ship_up := global_transform.basis.y
	var is_close := (cam_mode == 1)
	var p_back := float(_cam_prof.get("close_back", 0.96)) if is_close else float(_cam_prof.get("back", 1.46))
	var p_h := float(_cam_prof.get("close_height", 0.29)) if is_close else float(_cam_prof.get("height", 0.40))
	var p_look_up := float(_cam_prof.get("look_up", 0.14))

	if use_ck:
		_ensure_desktop_cockpit()
		if _desktop_cockpit != null:
			_desktop_cockpit.visible = true
			_sync_cockpit_buzz_droids()
		camera.cull_mask = LAYER_WORLD | _cockpit_layer() | _cockpit_ext_layer() | _other_ext_layer()
		camera.near = 0.04
		_cam_blend_t = 1.0
		_orbit_local_init = false
		_cockpit_sway_x = 0.0
		_cockpit_sway_y = 0.0
		_cockpit_sway_roll = 0.0
		if ck_cut:
			camera.fov = COCKPIT_BASE_FOV
		if is_inside_tree():
			_apply_cockpit_camera_now()
	else:
		if _desktop_cockpit != null:
			_desktop_cockpit.visible = false
		camera.cull_mask = LAYER_WORLD | LAYER_P1_EXT | LAYER_P2_EXT
		camera.near = 0.08
		# Always re-sync chase vectors to current ship heading so leaving Cockpit/Orbit/Rear/Top NEVER whips!
		_chase_fwd = ship_fwd
		_chase_up = ship_up
		_chase_back = _extent * p_back
		_chase_height = _extent * p_h
		_chase_side = 0.0
		_chase_init = true
		_orbit_local_init = false
		if ck_cut:
			_cam_blend_t = 1.0
			camera.fov = 64.0
			if is_inside_tree() and alive:
				var cut_pos := global_position - _chase_fwd * _chase_back + _chase_up * _chase_height
				var cut_look := global_position + ship_fwd * (_extent * 5.2) + _chase_up * (_extent * p_look_up)
				camera.global_transform = _build_look_xf(cut_pos, cut_look, _chase_up)
		else:
			_cam_blend_t = 0.0
			_cam_blend_dur = 0.24
	_last_use_ck = use_ck

func set_camera_mode(mode_idx: int, persist: bool = true) -> void:
	cam_mode = clampi(mode_idx, 0, 2)
	_free_orbit_active = false
	_cam_look_mode = "normal"
	_sync_camera_mode_state(false)
	if persist and not _in_preview:
		if player_index == 1:
			SquadronState.p2_cam_mode = cam_mode
		else:
			SquadronState.default_cam_mode = cam_mode
		SquadronState.save_settings()
	camera_mode_changed.emit(cam_mode)

func cycle_camera() -> void:
	cam_user_switched = true
	if _free_orbit_active or _cam_look_mode != "normal":
		_free_orbit_active = false
		_cam_look_mode = "normal"
	else:
		cam_mode = (cam_mode + 1) % 3
	_sync_camera_mode_state(false)
	if not _in_preview:
		if player_index == 1:
			SquadronState.p2_cam_mode = cam_mode
		else:
			SquadronState.default_cam_mode = cam_mode
		SquadronState.save_settings()
	FlightAudio.play_sfx("ui_switch", -11.0)
	camera_mode_changed.emit(cam_mode)
	hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.6)

func apply_hit(dmg: float, _from_player: bool = false) -> void:
	apply_damage(dmg)

func apply_damage(dmg: float) -> void:
	if not alive or dmg <= 0.0 or spawn_invuln_t > 0.0:
		return
	_shield_regen_delay = 3.2
	var shield_hit := false
	var can_sfx: bool = (_hit_sfx_cd <= 0.0)
	if shield > 0.0:
		var absorb := minf(shield, dmg)
		shield -= absorb
		dmg -= absorb
		shield_hit = true
		if can_sfx:
			FlightAudio.play_sfx("shield_hit", -10.5)
			_hit_sfx_cd = 0.09
		add_camera_shake(0.18)
	if dmg > 0.0:
		hull -= dmg
		_sync_hull_damage_visual(false)
		if can_sfx:
			FlightAudio.play_sfx("hull_hit", -10.0)
			_hit_sfx_cd = 0.09
		add_camera_shake(0.34)
	_ck_glass_hits = mini(_ck_glass_hits + 1, 8)
	var hull_loss_f: float = 1.0 - clampf(hull / maxf(1.0, max_hull), 0.0, 1.0)
	var hit_step_f: float = float(_ck_glass_hits) * (0.16 if dmg > 0.0 else 0.09)
	_ck_glass_damage = clampf(maxf(_ck_glass_damage, hit_step_f + hull_loss_f * 0.85), 0.0, 1.0)
	_ck_hit_crack_flash = 1.0 if dmg > 0.0 else 0.55
	_ck_alert_flash = 1.0
	_ck_alert_col = Color(0.24, 0.88, 1.0) if (dmg <= 0.0 and shield_hit) else Color(1.0, 0.18, 0.14)
	if vr_rig != null:
		vr_rig.trigger_damage_flash(_ck_alert_col)
	trigger_astromech_alert()
	player_damaged.emit(dmg)
	if hull <= 0.0:
		_trigger_death()

func _trigger_death() -> void:
	if not alive:
		return
	alive = false
	hull = 0.0
	respawn_timer = 2.8
	_respawn_choice_emitted = false
	_vulture_walking = false
	_walk_surface_body = null
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_head_yaw = 0.0
	aim_stick = Vector2.ZERO
	boost_t = 0.0
	rapid_fire_t = 0.0
	_reset_ability_runtime_state()
	if _model != null:
		_model.visible = false
	if _desktop_cockpit != null:
		_desktop_cockpit.visible = false
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		_headlight_spot.visible = false
	if _headlight_fill != null and is_instance_valid(_headlight_fill):
		_headlight_fill.visible = false
	for cone_mi in _headlight_cones:
		if cone_mi != null and is_instance_valid(cone_mi):
			cone_mi.visible = false
	if _vfx != null:
		_vfx.spawn_explosion(global_position, 3.8, Color(1.0, 0.56, 0.14), true)
	if _crash_fx != null:
		_death_wreck = _crash_fx.spawn_crash(ship_id, global_transform, velocity_world, _vfx, _crash_in_space, _crash_floor_y, _crash_is_water, 2.75)
	_death_cam_t = 0.0
	_death_cam_start_pos = camera.global_position if camera != null else (global_position + global_transform.basis.z * (_extent * 2.2))
	var d_rel := _death_cam_start_pos - global_position
	_death_cam_angle = atan2(d_rel.z, d_rel.x)
	add_camera_shake(0.95)
	_clear_buzz_state()
	player_destroyed.emit()
	hud_notice.emit("SHIP DESTROYED - RESPAWNING...", Color(1.0, 0.44, 0.34), 2.5)

func respawn_as_ship(new_ship_id: String) -> void:
	var target_sid: String = new_ship_id if not new_ship_id.is_empty() else ship_id
	_vulture_walking = false
	_respawn_choice_emitted = false
	_walk_surface_body = null
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_head_yaw = 0.0
	_death_wreck = null
	if target_sid != ship_id:
		_reset_ability_runtime_state()
		_clear_buzz_state()
		var had_vr_rig: bool = (vr_rig != null)
		if had_vr_rig:
			_disable_cockpit_rig()
		var prev_lights: bool = headlights_enabled
		var spec: Dictionary = ShipCatalog.get_ship(target_sid)
		ship_id = target_sid
		display_name = str(spec["name"])
		base_speed = float(spec.get("speed", 124.0))
		boost_speed = float(spec.get("boost_speed", base_speed * 1.85))
		agility = float(spec.get("agility", 1.18))
		roll_speed = float(spec.get("roll_speed", 3.4))
		fire_cd_base = float(spec.get("fire_cd", 0.092))
		heat_per_shot = float(spec.get("heat_per_shot", 0.044))
		barrel_count = int(spec.get("barrels", 2))
		fire_link_mode = 1 if barrel_count >= 2 else 0
		var raw_ab: Array = spec.get("abilities", ["repair", "boost", "torpedo"])
		ability_slots.clear()
		for si in range(3):
			ability_slots.append(str(raw_ab[si]))
		ability_cd = [0.0, 0.0, 0.0]
		boost_t = 0.0
		rapid_fire_t = 0.0
		fire_cd = 0.0
		max_hull = float(spec["hull"])
		max_shield = float(spec["shield"])
		laser_color = spec["laser"]
		_extent = float(spec["extent"])
		hit_radius = maxf(6.5, _extent * 0.52)
		_cam_prof = ShipCatalog.get_chase_camera_profile(ship_id)
		speed = base_speed * throttle

		if _model != null and is_instance_valid(_model):
			if _model.get_parent() != null:
				_model.get_parent().remove_child(_model)
			_model.queue_free()
		_model = null

		if _desktop_cockpit != null and is_instance_valid(_desktop_cockpit):
			if _desktop_cockpit.get_parent() != null:
				_desktop_cockpit.get_parent().remove_child(_desktop_cockpit)
			_desktop_cockpit.queue_free()
		_desktop_cockpit = null
		_diegetic_hud = null
		for ck_l in [_ck_dash_light, _ck_muzzle_light, _ck_alert_light]:
			var ck_node: OmniLight3D = ck_l as OmniLight3D
			if ck_node != null and is_instance_valid(ck_node):
				if ck_node.get_parent() != null:
					ck_node.get_parent().remove_child(ck_node)
				ck_node.queue_free()
		_ck_dash_light = null
		_ck_muzzle_light = null
		_ck_alert_light = null

		if _wing_trails != null and is_instance_valid(_wing_trails):
			if _wing_trails.get_parent() != null:
				_wing_trails.get_parent().remove_child(_wing_trails)
			_wing_trails.queue_free()
		_wing_trails = null

		if _headlight_spot != null and is_instance_valid(_headlight_spot):
			if _headlight_spot.get_parent() != null:
				_headlight_spot.get_parent().remove_child(_headlight_spot)
			_headlight_spot.queue_free()
		_headlight_spot = null
		if _headlight_fill != null and is_instance_valid(_headlight_fill):
			if _headlight_fill.get_parent() != null:
				_headlight_fill.get_parent().remove_child(_headlight_fill)
			_headlight_fill.queue_free()
		_headlight_fill = null
		for cone_mi in _headlight_cones:
			if cone_mi != null and is_instance_valid(cone_mi):
				if cone_mi.get_parent() != null:
					cone_mi.get_parent().remove_child(cone_mi)
				cone_mi.queue_free()
		_headlight_cones.clear()

		if _eng_light != null and is_instance_valid(_eng_light):
			if _eng_light.get_parent() != null:
				_eng_light.get_parent().remove_child(_eng_light)
			_eng_light.queue_free()
		_eng_light = null

		_wing_pivots.clear()
		_vulture_anim = null
		_cannon_markers.clear()
		_torpedo_markers.clear()
		_astromech_dome = null
		_cannon_i = 0
		_torp_i = 0

		_model = ShipCatalog.instantiate_glb(str(spec["glb"]), _extent, float(spec.get("rot_y", 180.0)), true, spec, true)
		add_child(_model)
		_set_visual_layers(_model, _ext_layer())
		_last_hull_dmg_frac = -1.0
		_cache_wing_nodes()
		var m_dict: Dictionary = ShipCatalog.attach_muzzle_markers(_model, _wing_pivots, ship_id, _extent)
		for cm in m_dict.get("cannons", []):
			_cannon_markers.append(cm as Marker3D)
		for tm in m_dict.get("torpedoes", []):
			_torpedo_markers.append(tm as Marker3D)
		if _cannon_markers.size() > barrel_count:
			barrel_count = _cannon_markers.size()
		_wings_folded = false
		_wings_want_prev = false
		_wings_fold_t = 0.0
		if ShipCatalog.has_landing_gear(_model):
			_gear_deploy_t = 1.0
			_gear_retract_delay = 0.25
			_gear_sfx_played = false
			ShipCatalog.set_landing_gear_state(_model, 1.0)
		else:
			_gear_deploy_t = 0.0
			_gear_retract_delay = 0.0
			_gear_sfx_played = true
		_astromech_dome = ShipCatalog.find_astromech_dome(_model)
		if _astromech_dome != null:
			_astro_base_yaw = _astromech_dome.rotation.y
			_astro_target_yaw = 0.0
			_astro_hold_t = _astro_rng.randf_range(2.2, 5.4)

		_eng_light = OmniLight3D.new()
		var ec: Color = spec.get("engine", Color(1.0, 0.16, 0.44))
		_eng_light.light_color = ec
		_eng_light.light_energy = 0.45
		_eng_light.omni_range = _extent * 0.75
		_eng_light.light_volumetric_fog_energy = 0.0
		_eng_light.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.35)) * _extent + _extent * 0.16)
		add_child(_eng_light)

		_build_headlights()
		if prev_lights:
			headlights_enabled = true

		_wing_trails = WingtipTrails.new()
		_wing_trails.name = "WingtipTrails"
		add_child(_wing_trails)
		_wing_trails.setup(ship_id, _extent, Color(0.76, 0.92, 1.0) if faction == "alliance" else Color(0.68, 0.98, 0.80), _model)
		_wing_trails.set_atmosphere_active(_atmo_bank_enabled)
		_set_visual_layers(_wing_trails, _ext_layer())

		_last_use_ck = false
		if player_index == 0:
			SquadronState.selected_ship_id = ship_id
		if enable_engine_audio:
			FlightAudio.start_engine(ship_id)
		if had_vr_rig:
			_enable_cockpit_rig()
	_do_respawn()

func _do_respawn() -> void:
	alive = true
	_reset_ability_runtime_state()
	_respawn_choice_emitted = false
	_vulture_walking = false
	_walk_surface_body = null
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_head_yaw = 0.0
	_wings_folded = false
	_wings_want_prev = false
	_wings_fold_t = 0.0
	if ShipCatalog.has_landing_gear(_model):
		if not SquadronState.arriving_from_hyperspace:
			_gear_deploy_t = 1.0
			_gear_retract_delay = 0.25
			_gear_sfx_played = false
			ShipCatalog.set_landing_gear_state(_model, 1.0)
		else:
			_gear_deploy_t = 0.0
			_gear_retract_delay = 0.0
			_gear_sfx_played = true
			ShipCatalog.set_landing_gear_state(_model, 0.0)
	else:
		_gear_deploy_t = 0.0
		_gear_retract_delay = 0.0
		_gear_sfx_played = true
	hull = max_hull
	_ck_glass_hits = 0
	_ck_glass_damage = 0.0
	_ck_hit_crack_flash = 0.0
	_sync_hull_damage_visual(true)
	shield = max_shield
	weapon_heat = 0.0
	overheated = false
	spawn_invuln_t = 3.0
	_buzz_next_timer = randf_range(38.0, 82.0)
	global_position = spawn_pos
	rotation = Vector3.ZERO
	_vel_dir = -global_transform.basis.z
	speed = base_speed * throttle
	velocity_world = _vel_dir * speed
	_ang_vel = Vector3.ZERO
	_chase_init = false
	_orbit_local_init = false
	_cam_blend_t = 1.0
	_shake_mag = 0.0
	_shake_smooth = 0.0
	_hit_spring_pos = Vector3.ZERO
	_hit_spring_vel = Vector3.ZERO
	_hit_roll_pos = 0.0
	_hit_roll_vel = 0.0
	_hit_sfx_cd = 0.0
	_ck_alert_flash = 0.0
	_ck_alert_smooth = 0.0
	_fov_punch = 0.0
	_recoil = 0.0
	_bank_vis = 0.0
	_cockpit_sway_x = 0.0
	_cockpit_sway_y = 0.0
	_cockpit_sway_roll = 0.0
	if _vulture_anim != null:
		_vulture_anim.apply_pose(0.0, _vulture_t, 0.0)
	if _wing_trails != null:
		_wing_trails.clear_trails()
	if _model != null:
		_model.rotation.z = 0.0
		_model.visible = (vr_rig == null)
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		_headlight_spot.visible = headlights_enabled
	if _headlight_fill != null and is_instance_valid(_headlight_fill):
		_headlight_fill.visible = headlights_enabled and (not SquadronState.is_mobile_mode())
	for cone_mi in _headlight_cones:
		if cone_mi != null and is_instance_valid(cone_mi):
			cone_mi.visible = headlights_enabled
	if _astromech_dome != null and is_instance_valid(_astromech_dome):
		_astromech_dome.visible = true
		_astromech_dome.rotation.y = _astro_base_yaw
		_astro_target_yaw = 0.0
		_astro_hold_t = _astro_rng.randf_range(2.2, 5.4)
	_sync_camera_mode_state(true)
	player_respawned.emit()
	hud_notice.emit("REINFORCEMENT LAUNCHED", Color(0.45, 0.96, 0.65), 1.8)

func get_lead_point(bolt_speed: float = 680.0) -> Dictionary:
	if locked_target == null or not is_instance_valid(locked_target) or not bool(locked_target.get("alive")):
		return {}
	var tpos := locked_target.global_position
	var dist := global_position.distance_to(tpos)
	var t_flight := dist / maxf(120.0, bolt_speed)
	var vel := Vector3.ZERO
	if locked_target.get("velocity_world") != null:
		vel = locked_target.get("velocity_world")
	var lead := tpos + vel * minf(t_flight, 0.85)
	var fwd := -global_transform.basis.z
	var ang := fwd.angle_to((lead - global_position).normalized())
	return {"target": locked_target, "point": lead, "dist": dist, "angle": ang}

func _find_touch_auto_aim_lead(bolt_speed: float = 680.0) -> Dictionary:
	var fwd: Vector3 = -global_transform.basis.z
	if locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction:
		var lp_d: Dictionary = get_lead_point(bolt_speed)
		if not lp_d.is_empty():
			var lang: float = float(lp_d["angle"])
			var ldist: float = float(lp_d["dist"])
			if lang <= TOUCH_AUTO_AIM_CONE_RAD and ldist >= 20.0 and ldist <= 2400.0:
				return lp_d
	var best: Node3D = null
	var best_lead: Vector3 = Vector3.ZERO
	var best_ang: float = TOUCH_AUTO_AIM_CONE_RAD + 0.001
	var best_dist: float = 99999.0
	for t in _targets_ref:
		if t == null or not is_instance_valid(t):
			continue
		if not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == faction:
			continue
		var tpos: Vector3 = t.global_position
		var dist: float = global_position.distance_to(tpos)
		if dist < 20.0 or dist > 2400.0:
			continue
		var vel: Vector3 = Vector3.ZERO
		if t.get("velocity_world") != null:
			vel = t.get("velocity_world")
		var t_flight: float = dist / maxf(120.0, bolt_speed)
		var lead_pt: Vector3 = tpos + vel * minf(t_flight, 0.85)
		var to_lead: Vector3 = (lead_pt - global_position).normalized()
		var ang: float = fwd.angle_to(to_lead)
		if ang <= TOUCH_AUTO_AIM_CONE_RAD and ang < best_ang:
			best = t
			best_lead = lead_pt
			best_ang = ang
			best_dist = dist
	if best == null:
		return {}
	return {"target": best, "point": best_lead, "dist": best_dist, "angle": best_ang}

func _update_target_lock(delta: float) -> void:
	var best: Node3D = null
	var best_score := 99999.0
	var fwd := -global_transform.basis.z
	for t in _targets_ref:
		if not is_instance_valid(t):
			continue
		if t.has_signal("destroyed") and not t.is_connected("destroyed", _on_target_destroyed):
			t.connect("destroyed", _on_target_destroyed)
		if not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == faction:
			continue
		var rel := t.global_position - global_position
		var dist := rel.length()
		if dist < 24.0 or dist > 2600.0:
			continue
		var ang := fwd.angle_to(rel.normalized())
		if ang > 0.44:
			continue
		var score := ang * 1400.0 + dist * 0.22
		if score < best_score:
			best_score = score
			best = t
	if best != locked_target:
		locked_target = best
	if missile_seeking:
		var seek_ok: bool = false
		if missile_seek_target != null and is_instance_valid(missile_seek_target) and bool(missile_seek_target.get("alive")) and str(missile_seek_target.get("faction")) != faction:
			var srel: Vector3 = missile_seek_target.global_position - global_position
			var sdist: float = srel.length()
			if sdist >= 24.0 and sdist <= 2600.0:
				var sang: float = fwd.angle_to(srel.normalized())
				if sang <= 0.52:
					seek_ok = true
		if not seek_ok:
			var next_st: Node3D = locked_target if (locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction) else _find_nearest_forward_enemy(2600.0, 0.48)
			if next_st != missile_seek_target:
				missile_seek_target = next_st
				missile_lock_progress = 0.0
				_lock_was_ready = false
		if missile_seek_target != null and is_instance_valid(missile_seek_target):
			_missile_seek_timeout = 6.0
			var lock_rate: float = 1.45 * (2.2 if _force_reflex_t > 0.0 else 1.0)
			missile_lock_progress = minf(1.0, missile_lock_progress + delta * lock_rate)
			if missile_lock_progress >= 0.92 and not _lock_was_ready:
				_lock_was_ready = true
		else:
			missile_lock_progress = maxf(0.0, missile_lock_progress - delta * 2.0)
			_lock_was_ready = false
			_missile_seek_timeout -= delta
			if _missile_seek_timeout <= 0.0:
				missile_seeking = false
				missile_seek_slot = -1
				missile_seek_target = null
				missile_lock_progress = 0.0
		lock_progress = missile_lock_progress
	else:
		lock_progress = 0.0
		_lock_was_ready = false

func _input(event: InputEvent) -> void:
	if paused or _in_preview or VRManager.vr_active or SquadronState.is_mobile_platform():
		return
	if not _uses_kbm():
		return
	if event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
			_captured_mouse_used = true
			if _free_orbit_active:
				_free_orbit_yaw -= mm.relative.x * 0.0055 * SquadronState.mouse_sensitivity
				_free_orbit_pitch = clampf(_free_orbit_pitch + mm.relative.y * 0.0045 * SquadronState.mouse_sensitivity, -1.1, 1.2)
			else:
				aim_stick.x = clampf(aim_stick.x + mm.relative.x * 0.0042 * SquadronState.mouse_sensitivity, -1.0, 1.0)
				aim_stick.y = clampf(aim_stick.y + mm.relative.y * 0.0042 * SquadronState.mouse_sensitivity, -1.0, 1.0)
				_touched_input = true
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
			_captured_mouse_used = true

func _unhandled_input(event: InputEvent) -> void:
	if paused or _in_preview:
		return
	if _uses_kb2():
		if event is InputEventKey and event.pressed and not event.echo:
			if event.physical_keycode == KEY_KP_1 or event.physical_keycode == KEY_7:
				trigger_ability(0)
			elif event.physical_keycode == KEY_KP_2 or event.physical_keycode == KEY_8:
				trigger_ability(1)
			elif event.physical_keycode == KEY_KP_3 or event.physical_keycode == KEY_9:
				trigger_ability(2)
			elif event.physical_keycode == KEY_P or event.physical_keycode == KEY_KP_4:
				toggle_wings_fold()
			elif event.physical_keycode == KEY_SLASH or event.physical_keycode == KEY_KP_5:
				cycle_camera()
		return
	if not _uses_kbm():
		return
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_U:
			toggle_fire_link()
		elif event.physical_keycode == KEY_F:
			toggle_wings_fold()
		elif event.physical_keycode == KEY_I:
			if input_device == "auto":
				SquadronState.invert_flight_y = not SquadronState.invert_flight_y
				SquadronState.save_settings()
				hud_notice.emit("INVERT Y-AXIS: " + ("ON" if SquadronState.invert_flight_y else "OFF"), Color(1.0, 0.88, 0.42), 1.8)
		elif event.physical_keycode == KEY_B:
			cam_user_switched = true
			_free_orbit_active = false
			_cam_look_mode = "normal" if _cam_look_mode == "rear" else "rear"
			_sync_camera_mode_state(false)
			hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.4)
		elif event.physical_keycode == KEY_N:
			cam_user_switched = true
			_free_orbit_active = false
			_cam_look_mode = "normal" if _cam_look_mode == "top" else "top"
			_sync_camera_mode_state(false)
			hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.4)
		elif event.physical_keycode == KEY_O:
			_toggle_free_orbit()
		elif event.physical_keycode == KEY_L:
			toggle_headlights()
		elif event.physical_keycode == KEY_Q or event.physical_keycode == KEY_1:
			trigger_ability(0)
		elif event.physical_keycode == KEY_2:
			trigger_ability(1)
		elif event.physical_keycode == KEY_3:
			trigger_ability(2)
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_RIGHT:
		zooming = event.pressed

func apply_ion_stun(dur: float = 1.35) -> void:
	if not alive or spawn_invuln_t > 0.0:
		return
	_ion_stun_t = maxf(_ion_stun_t, dur)
	_ck_alert_col = Color(0.24, 0.86, 1.0)
	_ck_alert_flash = 1.0
	if vr_rig != null:
		vr_rig.trigger_damage_flash(Color(0.24, 0.86, 1.0))
	FlightAudio.play_sfx("shield_hit", -6.5)
	ion_stunned.emit(dur)

func is_ion_stunned() -> bool:
	return _ion_stun_t > 0.0

func _process(raw_delta: float) -> void:
	var delta: float = minf(raw_delta, 0.05)
	_elapsed += delta
	if _ion_stun_t > 0.0:
		_ion_stun_t = maxf(0.0, _ion_stun_t - delta)
		speed = lerpf(speed, base_speed * 0.42, clampf(delta * 4.5, 0.0, 1.0))
	if paused or _in_preview:
		return
	if spawn_invuln_t > 0.0:
		spawn_invuln_t = maxf(0.0, spawn_invuln_t - delta)
	_fov_punch = lerpf(_fov_punch, 0.0, 1.0 - exp(-9.0 * delta))
	if _hit_sfx_cd > 0.0:
		_hit_sfx_cd = maxf(0.0, _hit_sfx_cd - delta)
	# Smooth low-frequency trauma envelope + critically-damped hit spring (zero frame-1 twitch)
	var buzz_shake_p := (0.045 if _buzz_droids.size() > 0 else 0.0)
	var env_shake_p := _atmo_reentry * 0.16 + _atmo_ascent * 0.11 + _atmo_turb * 0.09 + buzz_shake_p
	if _shake_mag > 0.001:
		_shake_mag *= exp(-3.4 * delta)
		if _shake_mag < 0.001:
			_shake_mag = 0.0
	var eff_shake_p := maxf(_shake_mag, env_shake_p)
	var shk_rate: float = 14.0 if eff_shake_p > _shake_smooth else 6.2
	_shake_smooth = lerpf(_shake_smooth, eff_shake_p, 1.0 - exp(-shk_rate * delta))
	if _shake_smooth < 0.0005 and eff_shake_p <= 0.0:
		_shake_smooth = 0.0
	if _shake_smooth > 0.0005 or _hit_spring_pos.length_squared() > 0.000001 or _hit_spring_vel.length_squared() > 0.000001 or absf(_hit_roll_pos) > 0.0001 or absf(_hit_roll_vel) > 0.0001:
		_shake_time += delta * 11.5
		var sub_n: int = 2 if delta > 0.02 else 1
		var sub_dt: float = delta / float(sub_n)
		var sp_k: float = 110.25
		var sp_c: float = 16.38
		for _si in range(sub_n):
			var sp_acc: Vector3 = -sp_k * _hit_spring_pos - sp_c * _hit_spring_vel
			_hit_spring_vel += sp_acc * sub_dt
			_hit_spring_pos += _hit_spring_vel * sub_dt
			var r_acc: float = -sp_k * _hit_roll_pos - sp_c * _hit_roll_vel
			_hit_roll_vel += r_acc * sub_dt
			_hit_roll_pos += _hit_roll_vel * sub_dt
		if _hit_spring_pos.length_squared() < 0.000001 and _hit_spring_vel.length_squared() < 0.000001:
			_hit_spring_pos = Vector3.ZERO
			_hit_spring_vel = Vector3.ZERO
		if absf(_hit_roll_pos) < 0.0001 and absf(_hit_roll_vel) < 0.0001:
			_hit_roll_pos = 0.0
			_hit_roll_vel = 0.0

	if not alive:
		respawn_timer -= delta
		if camera != null and vr_rig == null:
			_death_cam_t += delta
			var track_pt := _death_wreck.global_position if (_death_wreck != null and is_instance_valid(_death_wreck)) else global_position
			var orb_ang := _death_cam_angle + _death_cam_t * 0.62
			var orb_p := track_pt + Vector3(cos(orb_ang) * _extent * 3.8, _extent * 1.4, sin(orb_ang) * _extent * 3.8)
			var ease_d := smoothstep(0.0, 1.0, clampf(_death_cam_t / 0.45, 0.0, 1.0))
			var cam_d_pos := _death_cam_start_pos.lerp(orb_p, ease_d)
			camera.global_transform = _build_look_xf(cam_d_pos, track_pt, Vector3.UP)
		if respawn_timer <= 0.0:
			if await_external_respawn:
				if not _respawn_choice_emitted:
					_respawn_choice_emitted = true
					respawn_choice_needed.emit()
				return
			_death_wreck = null
			_do_respawn()
		return

	if _ck_muzzle_flash > 0.001:
		_ck_muzzle_flash = maxf(0.0, _ck_muzzle_flash - delta * 8.5)
	if _ck_hit_crack_flash > 0.001:
		_ck_hit_crack_flash = maxf(0.0, _ck_hit_crack_flash - delta * 1.65)
	if _ck_alert_flash > 0.001:
		_ck_alert_flash *= exp(-4.4 * delta)
		if _ck_alert_flash < 0.001:
			_ck_alert_flash = 0.0
	var ck_a_rate: float = 22.0 if _ck_alert_flash > _ck_alert_smooth else 5.5
	_ck_alert_smooth = lerpf(_ck_alert_smooth, _ck_alert_flash, 1.0 - exp(-ck_a_rate * delta))
	var show_ck_l: bool = (cam_mode == 2 and _desktop_cockpit != null and _desktop_cockpit.visible)
	if _ck_sun_light != null:
		_ck_sun_light.visible = show_ck_l
	if _ck_rim_light != null:
		_ck_rim_light.visible = show_ck_l
	if _ck_dash_light != null:
		_ck_dash_light.visible = show_ck_l
	if _ck_muzzle_light != null:
		_ck_muzzle_light.visible = show_ck_l
		_ck_muzzle_light.light_color = _ck_muzzle_col
		_ck_muzzle_light.light_energy = _ck_muzzle_flash * 7.2
	if _ck_alert_light != null:
		_ck_alert_light.visible = show_ck_l
		var buzz_strobe: float = (0.35 + 0.55 * absf(sin(_elapsed * 16.0))) if not _buzz_droids.is_empty() else 0.0
		if buzz_strobe > _ck_alert_smooth:
			_ck_alert_light.light_color = Color(1.0, 0.28, 0.10)
			_ck_alert_light.light_energy = buzz_strobe * 3.4
		else:
			_ck_alert_light.light_color = _ck_alert_col
			_ck_alert_light.light_energy = _ck_alert_smooth * 3.8
	if show_ck_l:
		_sync_curved_cockpit_glass(_desktop_cockpit)
	if vr_rig != null and is_instance_valid(vr_rig):
		var vr_ck := vr_rig.get_node_or_null("VrCockpitModel") as Node3D
		if vr_ck != null and vr_ck.visible:
			_sync_curved_cockpit_glass(vr_ck)

	for i in range(3):
		ability_cd[i] = maxf(0.0, ability_cd[i] - delta)
	_collision_cd = maxf(0.0, _collision_cd - delta)
	_rear_turret_cd = maxf(0.0, _rear_turret_cd - delta)
	boost_t = maxf(0.0, boost_t - delta)
	rapid_fire_t = maxf(0.0, rapid_fire_t - delta)
	_force_reflex_t = maxf(0.0, _force_reflex_t - delta)
	_turret_overdrive_t = maxf(0.0, _turret_overdrive_t - delta)
	_shield_overcharge_t = maxf(0.0, _shield_overcharge_t - delta)
	if _evade_jammer_t > 0.0:
		_evade_jammer_t = maxf(0.0, _evade_jammer_t - delta)
		_jammer_pulse_cd -= delta
		if _jammer_pulse_cd <= 0.0:
			_jammer_pulse_cd = 0.45
			_break_enemy_locks_and_homing()
		if _evade_jammer_t <= 0.0:
			_refresh_effective_cloud_cover()
	if _cloak_active:
		_cloak_t = maxf(0.0, _cloak_t - delta)
		if _cloak_mat != null:
			_cloak_mat.set_shader_parameter("pulse", 0.5 + 0.5 * sin(_elapsed * 6.0))
		_cloak_pulse_cd -= delta
		if _cloak_pulse_cd <= 0.0:
			_cloak_pulse_cd = 0.40
			_break_enemy_locks_and_homing()
		if _cloak_t <= 0.0:
			_end_cloak(true, false)
	if _missile_ripple_left > 0:
		_missile_ripple_cd -= delta
		if _missile_ripple_cd <= 0.0:
			_fire_one_ripple_rocket()
			_missile_ripple_left -= 1
			_missile_ripple_cd = 0.13
	fire_cd = maxf(0.0, fire_cd - delta)
	_recoil = maxf(0.0, _recoil - delta * 6.0)
	_shield_regen_delay = maxf(0.0, _shield_regen_delay - delta)
	if _shield_regen_delay <= 0.0 and shield < max_shield:
		shield = minf(max_shield, shield + delta * 14.0)
	elif _shield_overcharge_t <= 0.0 and shield > max_shield:
		shield = maxf(max_shield, shield - maxf(12.0, max_shield * 0.12) * delta)

	# Weapon heat cooling
	var cool_rate := (0.34 if not overheated else 0.42) * (1.8 if _force_reflex_t > 0.0 else 1.0)
	weapon_heat = maxf(0.0, weapon_heat - delta * cool_rate)
	if overheated and weapon_heat <= 0.22:
		overheated = false

	# Controls: strictly isolated per player input_device ("auto", "kbm", "kb2", "pad0".."pad3")
	var key_yaw: float = 0.0
	var key_pitch: float = 0.0
	var roll_in: float = 0.0
	var walk_fwd_in: float = 0.0
	var walk_turn_in: float = 0.0
	var walk_aim_x: float = 0.0
	var use_kbm: bool = _uses_kbm()
	var use_kb2: bool = _uses_kb2()
	var jid: int = _get_joy_id()
	if jid >= 0:
		var pad_r3: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_RIGHT_STICK)
		if pad_r3 and not _pad_r3_prev:
			_toggle_free_orbit()
		_pad_r3_prev = pad_r3
	if not _free_orbit_active:
		if _vulture_walking:
			if use_kbm:
				if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP): walk_fwd_in += 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN): walk_fwd_in -= 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT): walk_turn_in += 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT): walk_turn_in -= 1.0; _touched_input = true
			if use_kb2:
				if Input.is_key_pressed(KEY_I): walk_fwd_in += 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_K): walk_fwd_in -= 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_J): walk_turn_in += 1.0; _touched_input = true
				if Input.is_key_pressed(KEY_L): walk_turn_in -= 1.0; _touched_input = true
		else:
			if use_kbm:
				if Input.is_key_pressed(KEY_A): roll_in += 1.0
				if Input.is_key_pressed(KEY_D): roll_in -= 1.0
				if Input.is_key_pressed(KEY_W): throttle = minf(1.0, throttle + delta * 0.85); _touched_input = true
				if Input.is_key_pressed(KEY_S): throttle = maxf(0.20, throttle - delta * 0.85); _touched_input = true
				if Input.is_key_pressed(KEY_LEFT): key_yaw += 1.0
				if Input.is_key_pressed(KEY_RIGHT): key_yaw -= 1.0
				# Arrow DOWN pulls nose UP when Y-inverted (matching flight yoke / order42)
				if Input.is_key_pressed(KEY_DOWN): key_pitch += 1.0
				if Input.is_key_pressed(KEY_UP): key_pitch -= 1.0
			if use_kb2:
				if Input.is_key_pressed(KEY_J): key_yaw += 1.0
				if Input.is_key_pressed(KEY_L): key_yaw -= 1.0
				if Input.is_key_pressed(KEY_K): key_pitch += 1.0
				if Input.is_key_pressed(KEY_I): key_pitch -= 1.0
				if Input.is_key_pressed(KEY_U): roll_in += 1.0
				if Input.is_key_pressed(KEY_O): roll_in -= 1.0
				if Input.is_key_pressed(KEY_KP_ADD) or Input.is_key_pressed(KEY_PAGEUP):
					throttle = minf(1.0, throttle + delta * 0.85); _touched_input = true
				if Input.is_key_pressed(KEY_KP_SUBTRACT) or Input.is_key_pressed(KEY_PAGEDOWN):
					throttle = maxf(0.20, throttle - delta * 0.85); _touched_input = true

	# Spring return for captured mouse virtual stick (exact order42 exp(-4.2 * dt) feel)
	if use_kbm and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		if _mouse_idle_decay:
			aim_stick *= exp(-3.8 * delta)
			if aim_stick.length() < 0.002:
				aim_stick = Vector2.ZERO
	else:
		# Keep aim centered when cursor is visible (prevents runaway roll from idle desktop cursor!)
		aim_stick = aim_stick.lerp(Vector2.ZERO, 1.0 - exp(-10.0 * delta))

	# Full per-controller gamepad support with cross-axis gate on Left Stick
	var pad_zoom: bool = false
	var pad_fire: bool = false
	var pad_drift: bool = false
	if jid >= 0:
		var pad_lx: float = Input.get_joy_axis(jid, JOY_AXIS_LEFT_X)
		var pad_ly: float = Input.get_joy_axis(jid, JOY_AXIS_LEFT_Y)
		var pad_rx: float = Input.get_joy_axis(jid, JOY_AXIS_RIGHT_X)
		var pad_ry: float = Input.get_joy_axis(jid, JOY_AXIS_RIGHT_Y)
		var abs_lx: float = absf(pad_lx)
		var abs_ly: float = absf(pad_ly)
		var g_lx: float = signf(pad_lx) * ((abs_lx - 0.18) / 0.82) if abs_lx > 0.18 else 0.0
		var g_ly: float = signf(pad_ly) * ((abs_ly - 0.18) / 0.82) if abs_ly > 0.18 else 0.0
		if abs_ly > 0.24 and abs_lx < abs_ly * 0.62:
			g_lx = 0.0
		elif abs_lx > 0.24 and abs_ly < abs_lx * 0.62:
			g_ly = 0.0
		if not _free_orbit_active:
			if _vulture_walking:
				if abs_ly > 0.16:
					walk_fwd_in -= signf(pad_ly) * ((abs_ly - 0.16) / 0.84)
					_touched_input = true
				if abs_lx > 0.16:
					walk_turn_in -= signf(pad_lx) * ((abs_lx - 0.16) / 0.84)
					_touched_input = true
				if absf(pad_rx) > 0.14:
					walk_aim_x += signf(pad_rx) * ((absf(pad_rx) - 0.14) / 0.86)
					_touched_input = true
			else:
				if absf(g_lx) > 0.01: roll_in -= g_lx
				if absf(g_ly) > 0.01: throttle = clampf(throttle - g_ly * delta * 0.9, 0.20, 1.0)
				if absf(pad_rx) > 0.14:
					key_yaw -= signf(pad_rx) * pow(clampf((absf(pad_rx) - 0.14) / 0.86, 0.0, 1.0), 1.38)
				if absf(pad_ry) > 0.14:
					key_pitch += signf(pad_ry) * pow(clampf((absf(pad_ry) - 0.14) / 0.86, 0.0, 1.0), 1.38)
		else:
			var orb_x: float = signf(pad_rx) * ((absf(pad_rx) - 0.12) / 0.88) if absf(pad_rx) > 0.12 else 0.0
			var orb_y: float = signf(pad_ry) * ((absf(pad_ry) - 0.12) / 0.88) if absf(pad_ry) > 0.12 else 0.0
			_free_orbit_yaw -= orb_x * delta * 2.3
			_free_orbit_pitch = clampf(_free_orbit_pitch + orb_y * delta * 1.9, -1.15, 1.25)
		pad_zoom = Input.get_joy_axis(jid, JOY_AXIS_TRIGGER_LEFT) > 0.4
		pad_fire = Input.get_joy_axis(jid, JOY_AXIS_TRIGGER_RIGHT) > 0.35
		pad_drift = Input.is_joy_button_pressed(jid, JOY_BUTTON_B)

	# Mix in native OpenXR controller inputs seamlessly
	if VRManager.vr_active and player_index == 0:
		roll_in += VRManager.ctrl_roll
		throttle = clampf(throttle + VRManager.ctrl_throttle_delta * delta * 0.9, 0.20, 1.0)
		key_yaw += VRManager.ctrl_yaw
		key_pitch += VRManager.ctrl_pitch
		if VRManager.ctrl_slot0_pressed: trigger_ability(0)
		if VRManager.ctrl_slot1_pressed: trigger_ability(1)
		if VRManager.ctrl_slot2_pressed: trigger_ability(2)
		if VRManager.ctrl_link_pressed: toggle_fire_link()

	# Mix in mobile multi-touch flight controls seamlessly
	if player_index == 0:
		if _free_orbit_active:
			if _touch_orbit_delta.length_squared() > 0.0001:
				_free_orbit_yaw -= _touch_orbit_delta.x * 0.0065
				_free_orbit_pitch = clampf(_free_orbit_pitch + _touch_orbit_delta.y * 0.0055, -1.15, 1.25)
				_touch_orbit_delta = Vector2.ZERO
		elif _vulture_walking:
			if absf(touch_walk_fwd) > 0.05:
				walk_fwd_in += clampf(touch_walk_fwd, -1.0, 1.0)
				_touched_input = true
			elif absf(touch_pitch) > 0.05:
				walk_fwd_in += clampf(-touch_pitch, -1.0, 1.0)
				_touched_input = true
			if absf(touch_yaw) > 0.05 or absf(touch_roll) > 0.05:
				walk_turn_in += clampf(touch_yaw + touch_roll, -1.0, 1.0)
				_touched_input = true
		else:
			if absf(touch_yaw) > 0.001 or absf(touch_pitch) > 0.001 or absf(touch_roll) > 0.001:
				key_yaw += touch_yaw
				key_pitch += touch_pitch
				roll_in += touch_roll
				_touched_input = true
			if touch_throttle >= 0.0:
				throttle = clampf(touch_throttle, 0.20, 1.0)
				_touched_input = true

	if _vulture_walking and not _free_orbit_active:
		walk_aim_x = clampf(walk_aim_x + aim_stick.x, -1.0, 1.0)
		walk_fwd_in = clampf(walk_fwd_in, -1.0, 1.0)
		walk_turn_in = clampf(walk_turn_in, -1.0, 1.0)

	# Battlefront II gamepad shoulder chord (90ms): L1 = Slot 0, L1+R1 = Slot 1, R1 = Slot 2
	if jid >= 0:
		var pad_l1: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_SHOULDER)
		var pad_r1: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_RIGHT_SHOULDER)
		if pad_l1 and pad_r1:
			if not _pad_chord_consumed:
				trigger_ability(1)
				_pad_chord_slot = -1
				_pad_chord_timer = 0.0
				_pad_chord_consumed = true
		else:
			var l1_just: bool = pad_l1 and not _pad_l1_prev
			var r1_just: bool = pad_r1 and not _pad_r1_prev
			if not _pad_chord_consumed:
				if l1_just and not pad_r1:
					_pad_chord_slot = 0
					_pad_chord_timer = CHORD_WINDOW
				elif r1_just and not pad_l1:
					_pad_chord_slot = 2
					_pad_chord_timer = CHORD_WINDOW
			if _pad_chord_slot != -1:
				_pad_chord_timer -= delta
				var still_held: bool = pad_l1 if _pad_chord_slot == 0 else pad_r1
				if _pad_chord_timer <= 0.0 or not still_held:
					trigger_ability(_pad_chord_slot)
					_pad_chord_slot = -1
					_pad_chord_timer = 0.0
			if not pad_l1 and not pad_r1:
				_pad_chord_consumed = false
		_pad_l1_prev = pad_l1
		_pad_r1_prev = pad_r1
		var pad_y: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_Y)
		if pad_y and not _pad_y_prev:
			toggle_wings_fold()
		_pad_y_prev = pad_y
		var pad_select: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_BACK)
		if pad_select and not _pad_select_prev:
			cycle_camera()
		_pad_select_prev = pad_select
		var pad_dpad_down: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_DOWN)
		if pad_dpad_down and not _pad_dpad_down_prev:
			cycle_camera()
		_pad_dpad_down_prev = pad_dpad_down
		var pad_dpad_up: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_UP)
		if pad_dpad_up and not _pad_dpad_up_prev:
			toggle_headlights()
		_pad_dpad_up_prev = pad_dpad_up
		var pad_dpad_left: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_LEFT)
		if pad_dpad_left and not _pad_dpad_left_prev:
			toggle_wings_fold()
		_pad_dpad_left_prev = pad_dpad_left
		var pad_dpad_right: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_RIGHT)
		if pad_dpad_right and not _pad_dpad_right_prev:
			toggle_fire_link()
		_pad_dpad_right_prev = pad_dpad_right
		var pad_l3: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_STICK)
		if pad_l3 and not _pad_l3_prev:
			hud_visibility_toggle_requested.emit()
		_pad_l3_prev = pad_l3
		var pad_lnk: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_X)
		if pad_lnk and not _pad_link_prev:
			toggle_fire_link()
		_pad_link_prev = pad_lnk

	# Inverted Y-axis default: +1 means mouse DOWN / stick DOWN / Arrow DOWN pitches nose UP
	var kb2_zoom := use_kb2 and Input.is_key_pressed(KEY_SEMICOLON)
	var is_zoom := (use_kbm and not SquadronState.is_mobile_platform() and zooming) or kb2_zoom or pad_zoom or (player_index == 0 and touch_zoom)
	var zoom_sens := 0.56 if is_zoom else 1.0
	var y_sign: float = 1.0 if SquadronState.invert_flight_y else -1.0
	var pitch_cmd := clampf((key_pitch + aim_stick.y * 1.18) * y_sign * zoom_sens, -1.0, 1.0)
	var yaw_cmd := clampf((key_yaw - aim_stick.x * 1.18) * zoom_sens, -1.0, 1.0)
	if player_index == 0 and not _vulture_walking and not _free_orbit_active and SquadronState.has_method("should_use_touch_auto_aim") and SquadronState.should_use_touch_auto_aim():
		var aa_lead: Dictionary = _find_touch_auto_aim_lead(680.0 + speed * 0.45)
		if not aa_lead.is_empty():
			var mag_active: bool = touch_fire or absf(touch_yaw) > 0.04 or absf(touch_pitch) > 0.04
			if mag_active:
				var aa_pt: Vector3 = aa_lead["point"] as Vector3
				var aa_ang: float = float(aa_lead["angle"])
				var loc_dir: Vector3 = global_transform.basis.inverse() * (aa_pt - global_position).normalized()
				var denom: float = maxf(0.05, sin(TOUCH_AUTO_AIM_CONE_RAD))
				var err_yaw: float = clampf(-loc_dir.x / denom, -1.0, 1.0)
				var err_pitch: float = clampf(loc_dir.y / denom, -1.0, 1.0)
				var cone_w: float = 1.0 - smoothstep(0.0, TOUCH_AUTO_AIM_CONE_RAD, aa_ang) * 0.45
				var stick_mag: float = clampf(sqrt(touch_yaw * touch_yaw + touch_pitch * touch_pitch), 0.0, 1.0)
				var pull_gain: float = (0.42 if touch_fire else 0.28) * cone_w * (1.0 - stick_mag * 0.55)
				yaw_cmd = clampf(yaw_cmd + err_yaw * pull_gain, -1.0, 1.0)
				pitch_cmd = clampf(pitch_cmd + err_pitch * pull_gain, -1.0, 1.0)
	_last_yaw_cmd = yaw_cmd
	_last_pitch_cmd = pitch_cmd
	_last_roll_in = roll_in
	if absf(pitch_cmd) > 0.02 or absf(yaw_cmd) > 0.02 or absf(roll_in) > 0.02:
		_touched_input = true

	if input_device == "auto":
		if Input.is_action_just_pressed("boost"):
			trigger_ability(1)
		if Input.is_action_just_pressed("torpedo"):
			trigger_ability(2)
		if Input.is_action_just_pressed("repair"):
			var rep_idx: int = ability_slots.find("repair")
			if rep_idx != -1:
				trigger_ability(rep_idx)
		if Input.is_action_just_pressed("camera_toggle") or _key_just(KEY_C, _kbm_prev):
			cycle_camera()
	elif input_device == "kbm":
		if _key_just(KEY_SHIFT, _kbm_prev):
			trigger_ability(1)
		if _key_just(KEY_E, _kbm_prev):
			trigger_ability(2)
		if _key_just(KEY_R, _kbm_prev):
			var rep_idx2: int = ability_slots.find("repair")
			if rep_idx2 != -1:
				trigger_ability(rep_idx2)
		if _key_just(KEY_C, _kbm_prev) or _key_just(KEY_V, _kbm_prev):
			cycle_camera()

	var intro_w: float = 0.0 if (_touched_input or _vulture_walking) else clampf(1.0 - (_elapsed - 0.8) / 0.6, 0.0, 1.0)
	if _vulture_walking:
		_update_vulture_walking(delta, walk_fwd_in, walk_turn_in, walk_aim_x)
	else:
		# Sweet-spot combat throttle agility curve (peak 1.28x turn authority at 45-60% throttle!)
		var sweet_dist: float = absf(throttle - 0.52)
		var sweet_mul: float = lerpf(1.28, 0.90, clampf(sweet_dist / 0.48, 0.0, 1.0))
		var ab_agil_mul: float = (1.35 if _force_reflex_t > 0.0 else 1.0) * (1.28 if _evade_jammer_t > 0.0 else 1.0)
		var turn_rate: float = 1.62 * agility * sweet_mul * ab_agil_mul

		# Boost-Drift power slide when holding airbrake (S) + turning or Space/B while boosting
		var drifting: bool = (boost_t > 0.0 and ((use_kbm and Input.is_key_pressed(KEY_SPACE)) or pad_drift)) or (use_kbm and Input.is_key_pressed(KEY_S) and absf(yaw_cmd) > 0.35)
		drift_factor = lerpf(drift_factor, 1.0 if drifting else 0.0, 1.0 - exp(-5.0 * delta))

		# Auto-bank into turns & gentle auto-level when flying in atmospheric theaters (order42 feel)
		var roll_rate_cmd: float = roll_in * roll_speed * 0.72 * ab_agil_mul
		var nose_fwd: Vector3 = -global_transform.basis.z
		if _atmo_bank_enabled and SquadronState.auto_level_roll and absf(roll_in) < 0.05 and absf(nose_fwd.y) < 0.88:
			var cur_bank: float = asin(clampf(global_transform.basis.x.dot(Vector3.UP), -1.0, 1.0))
			var target_bank: float = clampf(yaw_cmd * 0.56, -0.56, 0.56)
			roll_rate_cmd += (target_bank - cur_bank) * 2.25
			# Gentle coordinated turn around world UP
			global_transform.basis = Basis(Vector3.UP, cur_bank * 0.55 * delta * clampf(speed / 65.0, 0.0, 1.0)) * global_transform.basis

		# Spring-damped angular momentum with FIXED roll sign (+Vector3.BACK: A=left, D=right!)
		var tgt_ang: Vector3 = Vector3(pitch_cmd * turn_rate * (1.22 if drifting else 1.0), yaw_cmd * turn_rate * 0.86 * (1.22 if drifting else 1.0), roll_rate_cmd)
		_ang_vel = _ang_vel.lerp(tgt_ang, 1.0 - exp(-10.5 * delta))
		rotate_object_local(Vector3.RIGHT, _ang_vel.x * delta)
		rotate_object_local(Vector3.UP, _ang_vel.y * delta)
		rotate_object_local(Vector3.BACK, _ang_vel.z * delta)

		# Keep initial screenshot framing in heroic Battlefront II bank, fading smoothly instead of stepping at 1.2s
		var base_bank: float = clampf(yaw_cmd * 0.42 + roll_in * 0.22, -0.62, 0.62)
		var tgt_bank: float = lerpf(base_bank, -0.14, intro_w)
		_bank_vis = lerpf(_bank_vis, tgt_bank, 1.0 - exp(-6.5 * delta))
		if _model != null:
			_model.rotation.z = _bank_vis

		# Velocity & inertial drift slide
		nose_fwd = -global_transform.basis.z
		var align_rate: float = lerpf(6.8, 1.65, drift_factor)
		_vel_dir = _vel_dir.lerp(nose_fwd, 1.0 - exp(-align_rate * delta)).normalized()
		var combat_wings_closed_spd: float = 1.08 if (_wings_folded and _has_foldable_combat_wings()) else 1.0
		var evade_spd_mul: float = 1.18 if _evade_jammer_t > 0.0 else 1.0
		var tgt_spd: float = lerpf(base_speed * 0.42, boost_speed if boost_t > 0.0 else base_speed, throttle) * (1.0 + _dive_slipstream * 0.38) * combat_wings_closed_spd * evade_spd_mul
		speed = lerpf(speed, tgt_spd, 1.0 - exp(-4.2 * delta))
		velocity_world = _vel_dir * speed
		global_position += velocity_world * delta
		_apply_map_boundary_turnback(delta)

		if enable_engine_audio:
			FlightAudio.update_engine(speed / maxf(1.0, base_speed), boost_t > 0.0)
		_update_wing_fold(delta)
		if _gear_deploy_t > 0.0 and _model != null:
			if _gear_retract_delay > 0.0:
				_gear_retract_delay = maxf(0.0, _gear_retract_delay - delta)
			else:
				if not _gear_sfx_played:
					_gear_sfx_played = true
					FlightAudio.play_sfx("sfoils", -12.0)
				_gear_deploy_t = maxf(0.0, _gear_deploy_t - delta / 1.15)
				ShipCatalog.set_landing_gear_state(_model, _gear_deploy_t)

	_update_astromech(delta)
	_update_buzz_visuals_and_debris(delta, true)
	_update_speed_dust(delta)
	_update_target_lock(delta)
	if _wing_trails != null:
		var g_load: float = absf(_ang_vel.x) + absf(_ang_vel.y)
		var show_trails: bool = (vr_rig == null) and alive and (not _vulture_walking) and (not _cloak_active)
		_wing_trails.update_trails(delta, g_load, boost_t > 0.0, show_trails)
	# Auto defensive dorsal & rear tail-turrets for multi-crew craft
	_update_auto_turrets()

	# Low-hull damage smoke trail
	if hull < max_hull * 0.45 and _vfx != null:
		_smoke_cd -= delta
		if _smoke_cd <= 0.0:
			_smoke_cd = 0.16
			_vfx.spawn_explosion(global_position + global_transform.basis.z * (_extent * 0.42), 0.36, Color(0.28, 0.24, 0.22), false)

	# Weapon firing with Fire-Link (SINGLE / DUAL / LINKED / QUAD) & folded-wing heat
	var allow_kbm_fire: bool = not SquadronState.is_mobile_platform()
	var fire_kbm := allow_kbm_fire and ((input_device == "auto" and Input.is_action_pressed("fire_primary")) or (input_device == "kbm" and (Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT) or Input.is_key_pressed(KEY_SPACE))))
	var fire_kb2 := use_kb2 and (Input.is_key_pressed(KEY_ENTER) or Input.is_key_pressed(KEY_KP_0))
	var want_fire := (not paused) and (fire_kbm or fire_kb2 or pad_fire or (player_index == 0 and touch_fire) or (VRManager.vr_active and player_index == 0 and VRManager.ctrl_fire))
	if want_fire and fire_cd <= 0.0 and not overheated and _vfx != null:
		if _cloak_active:
			_end_cloak(true, true)
		var eff_barrels: int = maxi(barrel_count, _cannon_markers.size())
		var count: int = 1
		if fire_link_mode == 0 or eff_barrels <= 1:
			count = 1
		elif eff_barrels >= 4:
			count = 2 if fire_link_mode == 1 else mini(eff_barrels, 6)
		else:
			count = eff_barrels
		var cd_mul: float = 1.0 if count <= 1 else (1.35 if count == 2 else (1.60 if count == 3 else 1.85))
		var heat_mul: float = 0.85 if count <= 1 else (1.35 if count == 2 else (1.72 if count == 3 else 2.10))
		var dmg_mul: float = 1.0 if count <= 1 else (1.15 if count == 2 else (1.25 if count == 3 else 1.40))
		var rf_on: bool = rapid_fire_t > 0.0
		fire_cd = fire_cd_base * cd_mul * (0.60 if rf_on else 1.0)
		var fwd := -global_transform.basis.z
		var in_ck_fire: bool = is_in_cockpit_view()
		var ck_aim_origin: Vector3 = camera.global_position if (in_ck_fire and camera != null and is_instance_valid(camera)) else global_position
		var bolt_col: Color = laser_color.lerp(Color(1.0, 0.96, 0.72), 0.38) if rf_on else laser_color
		var ck_flash_x_sum: float = 0.0
		var ck_flash_n: int = 0
		for bi in range(count):
			var muzzle := global_position + fwd * (_extent * 0.45)
			var cm_node: Marker3D = null
			var cm_idx: int = (_cannon_i + bi) % maxi(1, _cannon_markers.size())
			var ck_ov: Dictionary = _get_cockpit_muzzle_override(cm_idx) if in_ck_fire else {"use": false}
			var use_ck_ov: bool = bool(ck_ov.get("use", false))
			if use_ck_ov:
				var loc_m: Vector3 = ck_ov["local"] as Vector3
				muzzle = global_transform * loc_m
				ck_flash_x_sum += loc_m.x
				ck_flash_n += 1
			elif not _cannon_markers.is_empty():
				cm_node = _cannon_markers[cm_idx]
				if is_instance_valid(cm_node):
					muzzle = cm_node.global_position
			var shot_dir := ((ck_aim_origin + fwd * float(ck_ov["converge_dist"])) - muzzle).normalized() if use_ck_ov else fwd
			var bolt_spd: float = 680.0 + speed * 0.45
			if player_index == 0 and SquadronState.has_method("should_use_touch_auto_aim") and SquadronState.should_use_touch_auto_aim():
				var aa_d: Dictionary = _find_touch_auto_aim_lead(bolt_spd)
				if not aa_d.is_empty():
					var to_aa: Vector3 = ((aa_d["point"] as Vector3) - muzzle).normalized()
					if fwd.angle_to(to_aa) <= TOUCH_AUTO_AIM_CONE_RAD + 0.03:
						shot_dir = to_aa
			elif locked_target != null and is_instance_valid(locked_target):
				var lp_d := get_lead_point(680.0)
				if not lp_d.is_empty() and float(lp_d["angle"]) < 0.09:
					shot_dir = ((lp_d["point"] as Vector3) - muzzle).normalized()
			_vfx.fire_bolt(muzzle, shot_dir, bolt_spd, bolt_col, 1.0, 1.0, faction, 16.0 * dmg_mul, true)
			if use_ck_ov:
				_vfx.spawn_muzzle_flash(self, ck_ov["local"] as Vector3, bolt_col, clampf(_extent / 12.0, 0.75, 1.45))
			else:
				_vfx.spawn_muzzle_flash(cm_node, Vector3.ZERO if cm_node != null else muzzle, bolt_col, clampf(_extent / 12.0, 0.75, 1.45))
			bolt_emitted.emit(muzzle, shot_dir, bolt_col)
		if ck_flash_n > 0 and _ck_muzzle_light != null and is_instance_valid(_ck_muzzle_light):
			var avg_fx: float = clampf((ck_flash_x_sum / float(ck_flash_n)) * 0.55, -2.4, 2.4)
			_ck_muzzle_light.position = Vector3(avg_fx, 0.20, -1.65)
		_cannon_i += count
		var combat_wings_closed: bool = _wings_folded and _has_foldable_combat_wings()
		var wing_heat_mul: float = 2.15 if combat_wings_closed else 1.0
		weapon_heat = minf(1.0, weapon_heat + heat_per_shot * heat_mul * (0.35 if rf_on else 1.0) * wing_heat_mul)
		if weapon_heat >= 1.0:
			overheated = true
			FlightAudio.play_sfx("warn", -9.0)
		_recoil = 0.24
		_ck_muzzle_col = bolt_col
		_ck_muzzle_flash = 1.0
		if vr_rig != null:
			vr_rig.trigger_muzzle_flash(bolt_col)
		FlightAudio.play_laser(ship_id, -10.5)

	# Dynamic zero-jitter camera rig (constant top_level, ship-local orbit smoothing, smooth mode transitions)
	if not suppress_cam_update:
		if vr_rig != null:
			if not VRManager.vr_active and camera != null:
				camera.fov = lerpf(camera.fov, 98.0 if boost_t > 0.0 else 92.0, 1.0 - exp(-5.8 * delta))
				camera.position = vr_rig.cockpit_eye
				camera.rotation = Vector3.ZERO
		elif camera != null:
			var use_ck: bool = (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal")
			if use_ck:
				var force_fov_ck: float = 3.5 if _force_reflex_t > 0.0 else 0.0
				var tgt_cfov := (38.0 if is_zoom else (COCKPIT_BOOST_FOV if boost_t > 0.0 else COCKPIT_BASE_FOV)) + _atmo_reentry * 4.2 + _atmo_ascent * 3.4 + _atmo_turb * 1.8 + force_fov_ck + _fov_punch
				camera.fov = lerpf(camera.fov, tgt_cfov, 1.0 - exp(-8.0 * delta))
				_cockpit_sway_x = lerpf(_cockpit_sway_x, -yaw_cmd * 0.045, 1.0 - exp(-7.0 * delta))
				_cockpit_sway_y = lerpf(_cockpit_sway_y, pitch_cmd * 0.032, 1.0 - exp(-7.0 * delta))
				_cockpit_sway_roll = lerpf(_cockpit_sway_roll, -yaw_cmd * 0.03, 1.0 - exp(-7.0 * delta))
				_apply_cockpit_camera_now()
			else:
				var ship_fwd := -global_transform.basis.z
				var ship_up := global_transform.basis.y
				var ship_right := global_transform.basis.x
				var boost_k := 1.0 if boost_t > 0.0 else 0.0
				var rumble_amp: float = _shake_smooth * _shake_smooth * _extent * 0.042
				var rumble_x: float = (sin(_shake_time) * 0.65 + sin(_shake_time * 1.61 + 1.1) * 0.35) * rumble_amp
				var rumble_y: float = (cos(_shake_time * 0.87 + 0.5) * 0.65 + cos(_shake_time * 1.43 + 2.3) * 0.35) * rumble_amp
				var local_shk_x: float = _hit_spring_pos.x * (_extent * 0.13) + rumble_x
				var local_shk_y: float = _hit_spring_pos.y * (_extent * 0.13) + rumble_y
				var local_shk_z: float = _hit_spring_pos.z * (_extent * 0.09)
				var shk_roll: float = clampf(_hit_roll_pos * 0.72 + _shake_smooth * _shake_smooth * 0.014 * sin(_shake_time * 0.74), -0.045, 0.045)

				var target_xf := Transform3D.IDENTITY
				var target_fov: float = 64.0
				var fov_rate: float = 7.0
				if _free_orbit_active:
					_chase_init = false
					var dist_mul: float = 1.56 if float(_cam_prof.get("back", 1.42)) > 1.55 else 1.48
					var dist := _extent * dist_mul
					var cp := cos(_free_orbit_pitch)
					var sp := sin(_free_orbit_pitch)
					var sy := sin(_free_orbit_yaw)
					var cy := cos(_free_orbit_yaw)
					var want_loc := Vector3(sy * cp * dist, sp * dist, cy * cp * dist)
					if not _orbit_local_init:
						_orbit_local_off = want_loc
						_orbit_local_init = true
					else:
						_orbit_local_off = _orbit_local_off.lerp(want_loc, 1.0 - exp(-12.0 * delta))
					var cam_p := global_transform * _orbit_local_off
					target_xf = _build_look_xf(cam_p, global_position, ship_up)
					target_fov = 64.0
					fov_rate = 7.0
				elif _cam_look_mode == "rear":
					_chase_init = false
					var want_loc_r := Vector3(0.0, _extent * 0.28, -_extent * 1.32)
					if not _orbit_local_init:
						_orbit_local_off = want_loc_r
						_orbit_local_init = true
					else:
						_orbit_local_off = _orbit_local_off.lerp(want_loc_r, 1.0 - exp(-14.0 * delta))
					var cam_pr := global_transform * _orbit_local_off
					target_xf = _build_look_xf(cam_pr, global_position - ship_fwd * (_extent * 4.5), ship_up)
					target_fov = 70.0
					fov_rate = 8.0
				elif _cam_look_mode == "top":
					_chase_init = false
					var want_loc_t := Vector3(0.0, _extent * 1.95, _extent * 0.25)
					if not _orbit_local_init:
						_orbit_local_off = want_loc_t
						_orbit_local_init = true
					else:
						_orbit_local_off = _orbit_local_off.lerp(want_loc_t, 1.0 - exp(-12.0 * delta))
					var cam_pt := global_transform * _orbit_local_off
					target_xf = _build_look_xf(cam_pt, global_position, ship_fwd)
					target_fov = 64.0
					fov_rate = 8.0
				else:
					_orbit_local_init = false
					var is_close: bool = (cam_mode == 1)
					var p_back: float = float(_cam_prof.get("close_back", 0.96)) if is_close else float(_cam_prof.get("back", 1.46))
					var p_h: float = float(_cam_prof.get("close_height", 0.29)) if is_close else float(_cam_prof.get("height", 0.40))
					var p_look_up: float = float(_cam_prof.get("look_up", 0.14))
					var want_back: float = _extent * p_back + boost_k * _extent * 0.16 + _recoil * 1.4
					var want_h: float = _extent * p_h - pitch_cmd * _extent * 0.08
					var want_side: float = -yaw_cmd * _extent * 0.22 + _extent * 0.08 * intro_w
					var desired_up: Vector3 = ship_up
					var stiffness: float = 13.0 if (is_zoom or is_close) else 7.4
					if _vulture_walking:
						want_back = _extent * 1.15 + _recoil * 0.8
						want_h = _extent * 0.42
						want_side = 0.0
						desired_up = _walk_normal.normalized() if _walk_normal.length_squared() > 0.001 else ship_up
						stiffness = 11.0
					if not _chase_init or _chase_fwd.dot(ship_fwd) < -0.92:
						_chase_fwd = ship_fwd
						_chase_up = desired_up
						_chase_back = want_back
						_chase_height = want_h
						_chase_side = want_side
						_chase_init = true
					var fwd_a: float = 1.0 - exp(-stiffness * delta)
					var up_a: float = 1.0 - exp(-maxf(3.4, stiffness * 0.44) * delta)
					_chase_fwd = _chase_fwd.lerp(ship_fwd, fwd_a).normalized()
					_chase_up = _chase_up.lerp(desired_up, up_a).normalized()
					_chase_back = lerpf(_chase_back, want_back, fwd_a)
					_chase_height = lerpf(_chase_height, want_h, fwd_a)
					_chase_side = lerpf(_chase_side, want_side, 1.0 - exp(-6.5 * delta))

					if _vulture_walking:
						target_fov = (44.0 if is_zoom else 62.0) + _fov_punch
					else:
						var force_fov_ch: float = 4.0 if _force_reflex_t > 0.0 else 0.0
						target_fov = (40.0 if is_zoom else (76.0 if boost_k > 0.5 else 64.0)) + _atmo_reentry * 7.8 + _atmo_ascent * 5.2 + _atmo_turb * 3.2 + force_fov_ch + _fov_punch
					fov_rate = 10.5 if is_zoom else 5.8
					var shk_vec: Vector3 = ship_right * local_shk_x + _chase_up * local_shk_y - _chase_fwd * local_shk_z
					var cam_pos: Vector3 = global_position - _chase_fwd * _chase_back + _chase_up * _chase_height + ship_right * _chase_side + shk_vec
					var look_dist: float = _extent * (2.8 if _vulture_walking else 5.2)
					var look_up_h: float = _extent * (0.22 if _vulture_walking else p_look_up)
					var look_pt: Vector3 = global_position + ship_fwd * look_dist + _chase_up * look_up_h
					target_xf = _build_look_xf(cam_pos, look_pt, _chase_up)
					if absf(shk_roll) > 0.0005:
						target_xf.basis = target_xf.basis * Basis(Vector3.BACK, shk_roll)

				if _cam_blend_t < 1.0:
					_cam_blend_t = minf(1.0, _cam_blend_t + delta / maxf(0.05, _cam_blend_dur))
					var e := smoothstep(0.0, 1.0, _cam_blend_t)
					var from_world := Transform3D((global_transform.basis.orthonormalized() * _cam_from_local_basis).orthonormalized(), global_transform * _cam_from_local_pos)
					camera.global_transform = from_world.interpolate_with(target_xf, e)
					camera.fov = lerpf(_cam_from_fov, target_fov, e)
				else:
					camera.global_transform = target_xf
					camera.fov = lerpf(camera.fov, target_fov, 1.0 - exp(-fov_rate * delta))

func _build_speed_dust() -> void:
	if _dust_mm != null:
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = 1138
	var is_mob := SquadronState.is_mobile_mode()
	var cnt := 28 if is_mob else 52
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	var qm := BoxMesh.new()
	qm.size = Vector3(0.052, 0.052, 1.0)
	mm.mesh = qm
	mm.instance_count = cnt
	_dust_offsets.clear()
	for i in range(cnt):
		var p := Vector3(rng.randf_range(-56.0, 56.0), rng.randf_range(-30.0, 30.0), rng.randf_range(-115.0, 28.0))
		_dust_offsets.append(p)
		mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(1.0, 1.0, 2.2)), p))
		mm.set_instance_color(i, Color(1.0, 1.0, 1.0, rng.randf_range(0.28, 0.88)))
	var map_id: String = str(SquadronState.selected_map_id).to_lower()
	var dust_col := Color(0.76, 0.88, 1.0, 0.28)
	if map_id in ["jakku", "geonosis", "bespin_sunset", "tatooine", "kessel"]:
		dust_col = Color(1.0, 0.82, 0.56, 0.24)
	elif map_id in ["hoth", "starkiller_base"]:
		dust_col = Color(0.88, 0.94, 1.0, 0.30)
	elif map_id in ["mandalore", "mustafar", "sullust"]:
		dust_col = Color(1.0, 0.52, 0.22, 0.34)
	elif map_id in ["kamino", "exegol"]:
		dust_col = Color(0.68, 0.82, 0.98, 0.24)
	var dsh := Shader.new()
	dsh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec4 tint_col : source_color = vec4(0.76, 0.88, 1.0, 0.28);
varying float v_inst_a;
varying float v_cam_d;
varying float v_along;
void vertex() {
	v_inst_a = COLOR.a;
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	v_cam_d = length(inst_pos - CAMERA_POSITION_WORLD);
	v_along = clamp(VERTEX.z + 0.5, 0.0, 1.0);
}
void fragment() {
	float tail = pow(v_along, 2.0);
	float head = 1.0 - smoothstep(0.86, 1.0, v_along);
	float d_env = smoothstep(5.0, 16.0, v_cam_d) * (1.0 - smoothstep(78.0, 118.0, v_cam_d));
	float a = tint_col.a * v_inst_a * tail * head * d_env;
	ALBEDO = tint_col.rgb * (1.25 + 0.85 * tail);
	ALPHA = clamp(a, 0.0, 0.85);
}
"""
	var dmat := ShaderMaterial.new()
	dmat.shader = dsh
	dmat.set_shader_parameter("tint_col", dust_col)
	_dust_mm = MultiMeshInstance3D.new()
	_dust_mm.name = "SpeedDustStreaks"
	_dust_mm.multimesh = mm
	_dust_mm.material_override = dmat
	_dust_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_dust_mm.custom_aabb = AABB(Vector3(-85.0, -55.0, -145.0), Vector3(170.0, 110.0, 195.0))
	add_child(_dust_mm)

func _update_speed_dust(delta: float) -> void:
	if _dust_mm == null:
		return
	var in_vr := VRManager.vr_active
	_dust_mm.visible = not in_vr
	if in_vr:
		return
	var mm := _dust_mm.multimesh
	var streak_len := clampf(speed / 50.0, 1.2, 6.2)
	for i in range(_dust_offsets.size()):
		var p := _dust_offsets[i]
		p.z += speed * delta * 1.22
		if p.z > 28.0:
			p.z -= 143.0
		_dust_offsets[i] = p
		mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(1.0, 1.0, streak_len)), p))
