class_name PlayerStarfighter
extends Node3D

const WingShearFX := preload("res://scripts/vfx/wing_shear_fx.gd")
const MachEnginePlume := preload("res://scripts/vfx/mach_engine_plume.gd")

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
signal wing_ripped(side: float, dur: float)
signal tow_cable_requested(player_node: Node3D)
signal camera_mode_changed(mode_idx: int)
signal respawn_choice_needed()
signal hud_visibility_toggle_requested()

const REAR_TURRET_SHIPS: Array[String] = [
	"laat", "uwing", "ywing", "btlb_ywing", "arc170",
	"lambda", "sentinel_shuttle", "nu_shuttle", "cis_shuttle", "t6_shuttle",
	"tie_reaper", "falcon", "ghost", "yt2400", "vt49",
	"ebon_hawk", "moldycrow", "ravenclaw", "punishing_one", "mist_hunter",
	"vong_gunship", "fo_tie_sf", "twilight"
]

const DORSAL_TURRET_SHIPS: Array[String] = [
	"ywing", "btlb_ywing", "falcon", "ghost", "yt2400",
	"vt49", "ebon_hawk", "laat", "uwing", "moldycrow",
	"ravenclaw", "punishing_one", "mist_hunter", "vong_gunship", "fo_tie_sf",
	"twilight"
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
const COCKPIT_DUST_SCR := preload("res://scripts/vfx/cockpit_dust_fx.gd")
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
var _pad_a_prev: bool = false
var _pad_a_hold_t: float = 0.0
var _pad_a_hud_fired: bool = false
var _pad_l3_prev: bool = false
var _pad_select_prev: bool = false
var _pad_b_prev: bool = false
var _pad_x_prev: bool = false
var _pad_r3_prev: bool = false
var _dpad_look_dir: String = "none" # "none", "rear", "left", "right", "down"
var _dpad_look_override: String = ""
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
var _mach_plume: Node3D = null
var _headlight_spot: SpotLight3D = null
var _headlight_fill: SpotLight3D = null
var _headlight_cones: Array[MeshInstance3D] = []
var _cam_prof: Dictionary = {}
var _in_preview: bool = false
var _cam_look_mode: String = "normal"
var _free_orbit_active: bool = false
var _free_orbit_yaw: float = 0.62
var _free_orbit_pitch: float = 0.24
var _cockpit_free_look_active: bool = false
var _cockpit_look_target_yaw: float = 0.0
var _cockpit_look_target_pitch: float = 0.0
var _cockpit_look_yaw: float = 0.0
var _cockpit_look_pitch: float = 0.0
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
var _ck_low_hp_light: OmniLight3D = null
var _ck_warn_lamp_root: Node3D = null
var _ck_warn_lamp_mesh: MeshInstance3D = null
var _ck_warn_lamp_mat: StandardMaterial3D = null
var _ck_low_hp_phase: float = 0.0
var _ck_eye_pos: Vector3 = Vector3(0.0, 0.02, 0.12)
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
var _ck_fx_preview_locked: bool = false
var _ck_rain_target: float = 0.0
var _ck_rain_blend: float = 0.0
var _ck_rain_flow: Vector2 = Vector2.ZERO
var _ck_rain_rad: float = 0.0
var _ck_rain_g: Vector2 = Vector2.ZERO
var _ck_rain_roll_s: float = 0.0
var _ck_prograde_s: Vector2 = Vector2.ZERO
var _ck_lightning_flash: float = 0.0
var _ck_rain_steam: float = 0.0
var _ck_laser_glint_col: Color = Color(1.0, 0.24, 0.18)
var _ck_laser_glint_int: float = 0.0
var _ck_frost_target: float = 0.0
var _ck_frost_blend: float = 0.0
var _ck_melt_rain: float = 0.0
var _ck_shd_wave_t: float = 1.0
var _ck_shd_wave_int: float = 0.0
var _ck_shd_wave_pos: Vector2 = Vector2.ZERO
var _ck_shd_wave_col: Color = Color(0.26, 0.88, 1.0)
var _pending_hit_world_pos: Vector3 = Vector3.ZERO
var _ck_dust_fx: Node3D = null
var _ck_is_space_theater: bool = true
var _ck_ion_interior_halo: Node3D = null
var _ck_prev_speed: float = 96.0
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
var ability_slots: Array[String] = ["repair", "torpedo"]
var ability_cd: Array[float] = [0.0, 0.0, 0.0]
var boost_t: float = 0.0
var boost_energy: float = 1.0
var boost_cooldown_t: float = 0.0
var boost_active: bool = false
var drift_active: bool = false
var _drift_hold_t: float = 0.0
var _drift_vel_vec: Vector3 = Vector3.ZERO
var _drift_exit_blend_t: float = 0.0
var _drift_flare_t: float = 0.0
var _drift_rcs_cd: float = 0.0
var _eng_base_col: Color = Color(1.0, 0.16, 0.44)
var _boost_burn_rate: float = 0.285
var _boost_recharge_rate: float = 0.143
var _boost_recharge_delay: float = 1.5
var _boost_ignite_cost: float = 0.10
var _boost_btn_prev: bool = false
var _boost_first_hold: bool = false
var _boost_first_hold_t: float = 0.0
var touch_boost_held: bool = false
var _env_cooling_bonus: float = 1.0
var _cryo_slip_boost_t: float = 0.0
var _cryo_slip_spd_mul: float = 1.0
var _cryo_slip_sfx_cd: float = 0.0
var _sinta_slingshot_t: float = 0.0
const BOOST_MIN_IGNITE: float = 0.25
const DRIFT_MAX_DURATION: float = 2.65
const POWER_BALANCED: int = 0
const POWER_ENGINES: int = 1
const POWER_WEAPONS: int = 2
const POWER_SHIELDS: int = 3
const PAD_A_HOLD_HUD_SEC: float = 0.45
var power_mode: int = POWER_BALANCED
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
var _vr_snap_roll_cd: float = 0.0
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
const WING_FOLD_DURATION: float = 0.88
const WING_UNFOLD_DURATION: float = 1.48
var _wing_pivots: Array[Dictionary] = []
var _cockpit_ext_wing_pivots: Array[Dictionary] = []
var _wings_folded: bool = false
var _wings_want_prev: bool = false
var _wings_fold_t: float = 0.0
var _wings_fold_u: float = 0.0
var _wings_fold_eval_last: float = 0.0
var _wings_unfold_hold_t: float = 0.0
var _wings_unfold_sfx_pending: bool = false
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
var _rear_turret_marker: Marker3D = null
var _dorsal_turret_marker: Marker3D = null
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
var _buzz_missile_node_r: Node3D = null
var _buzz_missile_t: float = 0.0
var _buzz_missile_active: bool = false
var _buzz_missile_from: Vector3 = Vector3.ZERO
var _buzz_missile_from_r: Vector3 = Vector3.ZERO
var _buzz_missile_to: Vector3 = Vector3.ZERO
var _buzz_missile_side_axis: Vector3 = Vector3.RIGHT
var _twin_missile_spin_accum: float = 0.0
var _twin_missile_colliding: bool = false
var _twin_missile_collide_t: float = 0.0
var _twin_missile_collide_l0: Vector3 = Vector3.ZERO
var _twin_missile_collide_r0: Vector3 = Vector3.ZERO
var _twin_missile_puff_cd: float = 0.0
var _twin_missile_spin_counters: int = 0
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
var _ion_arc_halo: Node3D = null
var _wing_ripped: bool = false
var _wing_rip_side: float = 1.0
var _wing_rip_t: float = 0.0
var _wing_rip_dur: float = 3.85
var _wing_rip_data: Dictionary = {}
var _wing_rip_ck_data: Dictionary = {}
var _wing_rip_stump: Node3D = null
var _wing_rip_ck_stump: Node3D = null
var _wing_rip_disabled_cannons: Array[int] = []
var _wing_rip_smoke_cd: float = 0.0
var _wing_rip_blast_cd: float = 0.0
var _wing_rip_damage_accum: float = 0.0
var _wing_rip_last_hit_side: float = 0.0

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
	_configure_ship_abilities_and_boost(raw_ab)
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
	_rear_turret_marker = m_dict.get("rear_turret", null) as Marker3D
	_dorsal_turret_marker = m_dict.get("dorsal_turret", null) as Marker3D
	_torp_i = 0
	if _cannon_markers.size() > barrel_count:
		barrel_count = _cannon_markers.size()
	_wings_folded = false
	_wings_want_prev = false
	_wings_fold_t = 0.0
	_wings_fold_u = 0.0
	_wings_fold_eval_last = 0.0
	_wings_unfold_hold_t = 0.0
	_wings_unfold_sfx_pending = false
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
	_eng_base_col = ec
	_eng_light.light_color = ec
	_eng_light.light_energy = 0.45
	_eng_light.omni_range = _extent * 0.75
	_eng_light.light_volumetric_fog_energy = 0.0
	_eng_light.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.35)) * _extent + _extent * 0.16)
	add_child(_eng_light)
	_attach_mach_plumes(spec)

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
	_pad_a_prev = false
	_pad_a_hold_t = 0.0
	_pad_a_hud_fired = false
	_pad_l3_prev = false
	_pad_select_prev = false
	_pad_b_prev = false
	_pad_x_prev = false
	_pad_r3_prev = false
	_dpad_look_dir = "none"
	_dpad_look_override = ""
	_pad_chord_slot = -1
	_pad_chord_timer = 0.0
	_pad_chord_consumed = false
	_boost_btn_prev = false
	_boost_first_hold = false
	_boost_first_hold_t = 0.0
	touch_boost_held = false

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
		var hit: Dictionary = _probe_vulture_landing_surface(95.0)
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
	var sf_key: String = "sfoils_close" if _wings_folded else "sfoils"
	var sid_l: String = ship_id.to_lower()
	if "bwing" in sid_l:
		sf_key = "sfoils_bwing"
	elif "uwing" in sid_l:
		sf_key = "sfoils_uwing"
	elif "lambda" in sid_l or "sentinel" in sid_l or "shuttle" in sid_l or "gauntlet" in sid_l:
		sf_key = "sfoils_lambda"
	FlightAudio.play_sfx(sf_key, -9.5)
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

func _sample_parent_ground_surface(wx: float, wz: float) -> Dictionary:
	var par: Node = get_parent()
	if par != null and is_instance_valid(par) and par.has_method("sample_ground_surface_at"):
		var res: Variant = par.call("sample_ground_surface_at", wx, wz)
		if res is Dictionary and bool((res as Dictionary).get("valid", false)):
			return res as Dictionary
	return {}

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
	if not _crash_in_space and not _crash_is_water:
		var gs: Dictionary = _sample_parent_ground_surface(origin.x, origin.z)
		if not gs.is_empty():
			var gy: float = float(gs.get("y", _crash_floor_y))
			var gn: Vector3 = (gs.get("normal", Vector3.UP) as Vector3).normalized()
			var gp: Vector3 = Vector3(origin.x, gy, origin.z)
			var gd: float = origin.y - gy
			if gd >= -12.0 and gd <= max_dist and origin.distance_squared_to(gp) < best_d2:
				best_d2 = origin.distance_squared_to(gp)
				best_hit = {
					"position": gp,
					"normal": gn if gn.length_squared() > 0.001 else Vector3.UP,
					"collider": null,
				}
		elif best_hit.is_empty() and global_position.y <= _crash_floor_y + max_dist:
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
	boost_active = false
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	_drift_rcs_cd = 0.0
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
	hud_notice.emit("WALKER MODE - WASD/STICK TO WALK  |  [F / SQUARE] TAKEOFF", Color(1.0, 0.56, 0.28), 2.4)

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
		var gs_w: Dictionary = _sample_parent_ground_surface(next_pos.x, next_pos.z)
		if not gs_w.is_empty():
			var gy_w: float = float(gs_w.get("y", _crash_floor_y))
			if next_pos.y <= gy_w + 18.0 and norm_u.y > 0.35:
				got_hit = true
				hit_pos = Vector3(next_pos.x, gy_w, next_pos.z)
				hit_norm = (gs_w.get("normal", Vector3.UP) as Vector3).normalized()
				if hit_norm.length_squared() < 0.001:
					hit_norm = Vector3.UP
				hit_col = null
		elif next_pos.y <= _crash_floor_y + 14.0 and norm_u.y > 0.5:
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
	var v: float = 1.0 if folded else 0.0
	_wings_fold_u = v
	_wings_fold_t = v
	_wings_fold_eval_last = v
	_wings_unfold_hold_t = 0.0
	_wings_unfold_sfx_pending = false
	if not _wing_pivots.is_empty():
		ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)
	if not _cockpit_ext_wing_pivots.is_empty():
		ShipCatalog.set_wing_fold_amount(_cockpit_ext_wing_pivots, _wings_fold_t)
	if _vulture_anim != null:
		_vulture_anim.apply_pose(_wings_fold_t, _vulture_t, 0.0)

func set_wings_hyperspace_arrival(hold_delay: float = 0.34, play_open_sfx: bool = true) -> void:
	if ShipCatalog.is_landing_only_wing_ship(ship_id) or _wing_pivots.is_empty():
		return
	_wings_folded = false
	_wings_want_prev = false
	_wings_fold_u = 1.0
	_wings_fold_t = 1.0
	_wings_fold_eval_last = 1.0
	_wings_unfold_hold_t = maxf(0.0, hold_delay)
	_wings_unfold_sfx_pending = play_open_sfx
	ShipCatalog.set_wing_fold_amount(_wing_pivots, 1.0)
	if not _cockpit_ext_wing_pivots.is_empty():
		ShipCatalog.set_wing_fold_amount(_cockpit_ext_wing_pivots, 1.0)

func has_foldable_wings() -> bool:
	return _has_foldable_combat_wings() or (_vulture_anim != null)

func is_free_orbit_active() -> bool:
	return _free_orbit_active or _cockpit_free_look_active

func is_cockpit_free_look_active() -> bool:
	return _cockpit_free_look_active

func set_touch_inputs(yaw_v: float, pitch_v: float, roll_v: float, thr_v: float, fire_v: bool, zoom_v: bool = false, walk_fwd_v: float = 0.0) -> void:
	touch_yaw = clampf(yaw_v, -1.0, 1.0)
	touch_pitch = clampf(pitch_v, -1.0, 1.0)
	touch_roll = clampf(roll_v, -1.0, 1.0)
	touch_throttle = clampf(thr_v, 0.20, 1.0) if thr_v >= 0.0 else -1.0
	touch_fire = fire_v
	touch_zoom = zoom_v
	touch_walk_fwd = clampf(walk_fwd_v, -1.0, 1.0)

func _configure_ship_abilities_and_boost(raw_ab: Array) -> void:
	# Boost + Drift is a universal core flight system (L3 / Shift / Touch) across all 82 ships.
	# Filter out legacy "boost" ability entries so ships cleanly have either 2 (L1/R1) or 3 (L1/L1+R1/R1) combat abilities.
	ability_slots.clear()
	for ab_any in raw_ab:
		var ab_s: String = str(ab_any)
		if ab_s != "boost" and not ab_s.is_empty():
			ability_slots.append(ab_s)
	if ability_slots.is_empty():
		ability_slots = ["repair", "torpedo"]
	ability_cd = [0.0, 0.0, 0.0]
	# Class-tuned Squadrons-style Boost Capacitor (interceptors burn longer & recharge faster; heavies carry heavier cooldown)
	if base_speed >= 140.0:
		_boost_burn_rate = 1.0 / 4.0
		_boost_recharge_rate = 1.0 / 6.0
		_boost_recharge_delay = 1.30
		_boost_ignite_cost = 0.10
	elif base_speed >= 115.0:
		_boost_burn_rate = 1.0 / 3.5
		_boost_recharge_rate = 1.0 / 7.0
		_boost_recharge_delay = 1.50
		_boost_ignite_cost = 0.10
	else:
		_boost_burn_rate = 1.0 / 2.8
		_boost_recharge_rate = 1.0 / 8.5
		_boost_recharge_delay = 1.80
		_boost_ignite_cost = 0.12
	boost_energy = 1.0
	boost_cooldown_t = 0.0
	boost_active = false
	boost_t = 0.0
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	_drift_rcs_cd = 0.0
	_boost_btn_prev = false
	_boost_first_hold = false
	_boost_first_hold_t = 0.0
	touch_boost_held = false
	power_mode = POWER_BALANCED

func has_shield_power_channel() -> bool:
	return max_shield >= 60.0

func get_power_mode() -> int:
	return power_mode

func get_power_mode_label() -> String:
	match power_mode:
		POWER_ENGINES:
			return "ENGINES"
		POWER_WEAPONS:
			return "WEAPONS"
		POWER_SHIELDS:
			return "SHIELDS"
		_:
			return "BALANCED"

func get_power_pips() -> Dictionary:
	var has_shd: bool = has_shield_power_channel()
	if has_shd:
		match power_mode:
			POWER_ENGINES:
				return {"wpn": 2, "eng": 8, "shd": 2, "max": 8, "has_shd": true, "mode": power_mode}
			POWER_WEAPONS:
				return {"wpn": 8, "eng": 2, "shd": 2, "max": 8, "has_shd": true, "mode": power_mode}
			POWER_SHIELDS:
				return {"wpn": 2, "eng": 2, "shd": 8, "max": 8, "has_shd": true, "mode": power_mode}
			_:
				return {"wpn": 4, "eng": 4, "shd": 4, "max": 8, "has_shd": true, "mode": power_mode}
	match power_mode:
		POWER_ENGINES:
			return {"wpn": 2, "eng": 8, "shd": 0, "max": 8, "has_shd": false, "mode": power_mode}
		POWER_WEAPONS:
			return {"wpn": 8, "eng": 2, "shd": 0, "max": 8, "has_shd": false, "mode": power_mode}
		_:
			return {"wpn": 4, "eng": 4, "shd": 0, "max": 8, "has_shd": false, "mode": power_mode}

func set_power_mode(mode: int, silent: bool = false) -> void:
	var tgt: int = clampi(mode, POWER_BALANCED, POWER_SHIELDS)
	if tgt == POWER_SHIELDS and not has_shield_power_channel():
		if not silent:
			FlightAudio.play_sfx("ui_switch", -13.0)
			hud_notice.emit("NO DEFLECTOR SHIELDS - POWER SHUNT: ENGINES / WEAPONS", Color(1.0, 0.78, 0.34), 1.6)
		tgt = POWER_BALANCED
	if power_mode == tgt:
		return
	power_mode = tgt
	if not silent:
		FlightAudio.play_sfx("ui_switch", -10.5)
		var p_col := Color(0.92, 0.88, 0.72)
		if power_mode == POWER_ENGINES:
			p_col = Color(0.76, 0.96, 1.0)
		elif power_mode == POWER_WEAPONS:
			p_col = Color(1.0, 0.44, 0.28)
		elif power_mode == POWER_SHIELDS:
			p_col = Color(0.32, 0.84, 1.0)
		hud_notice.emit("POWER: " + get_power_mode_label(), p_col, 1.4)

func cycle_power_mode() -> void:
	if has_shield_power_channel():
		set_power_mode((power_mode + 1) % 4, false)
	else:
		var next_m: int = POWER_ENGINES if power_mode == POWER_BALANCED else (POWER_WEAPONS if power_mode == POWER_ENGINES else POWER_BALANCED)
		set_power_mode(next_m, false)

func get_power_speed_mul() -> float:
	if power_mode == POWER_ENGINES:
		return 1.15
	if power_mode == POWER_WEAPONS:
		return 0.93
	if power_mode == POWER_SHIELDS and has_shield_power_channel():
		return 0.94
	return 1.0

func get_power_agility_mul() -> float:
	if power_mode == POWER_ENGINES:
		return 1.14
	if power_mode == POWER_WEAPONS or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 0.95
	return 1.0

func get_power_boost_recharge_mul() -> float:
	if power_mode == POWER_ENGINES:
		return 2.0
	if power_mode == POWER_WEAPONS or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 0.68
	return 1.0

func get_power_boost_delay_mul() -> float:
	if power_mode == POWER_ENGINES:
		return 0.78
	if power_mode == POWER_WEAPONS or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 1.15
	return 1.0

func get_power_weapon_dmg_mul() -> float:
	if power_mode == POWER_WEAPONS:
		return 1.25
	if power_mode == POWER_ENGINES or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 0.88
	return 1.0

func get_power_weapon_cool_mul() -> float:
	if power_mode == POWER_WEAPONS:
		return 1.70
	if power_mode == POWER_ENGINES or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 0.78
	return 1.0

func get_power_weapon_heat_mul() -> float:
	if power_mode == POWER_WEAPONS:
		return 0.84
	if power_mode == POWER_ENGINES or (power_mode == POWER_SHIELDS and has_shield_power_channel()):
		return 1.12
	return 1.0

func get_power_shield_regen_rate() -> float:
	var diff_mul: float = SquadronState.get_player_shield_regen_mult() if SquadronState.has_method("get_player_shield_regen_mult") else 1.0
	if power_mode == POWER_SHIELDS and has_shield_power_channel():
		return 30.0 * diff_mul
	if power_mode == POWER_ENGINES or power_mode == POWER_WEAPONS:
		return 7.0 * diff_mul
	return 14.0 * diff_mul

func get_power_shield_delay() -> float:
	if power_mode == POWER_SHIELDS and has_shield_power_channel():
		return 2.0
	return 3.2

func get_power_shield_cap_mul() -> float:
	if power_mode == POWER_SHIELDS and has_shield_power_channel():
		return 1.18
	return 1.0

func get_power_shield_dmg_mul() -> float:
	if power_mode == POWER_SHIELDS and has_shield_power_channel():
		return 0.85
	return 1.0

func is_boost_active() -> bool:
	return boost_active or boost_t > 0.0

func is_drift_active() -> bool:
	return drift_active

func get_boost_energy() -> float:
	return boost_energy

func get_boost_min_ignite() -> float:
	return BOOST_MIN_IGNITE

func set_touch_boost_held(held: bool) -> void:
	touch_boost_held = held

func _emit_drift_thruster_flare(is_exit: bool) -> void:
	_drift_flare_t = 0.34 if is_exit else 0.44
	if _eng_light != null and is_instance_valid(_eng_light) and not _cloak_active:
		_eng_light.light_color = Color(0.56, 0.94, 1.0)
		_eng_light.light_energy = 2.55 if is_exit else 2.20
	if _vfx == null or _cloak_active or not is_inside_tree():
		return
	var ion_col := Color(0.56, 0.94, 1.0)
	var rcs_col := Color(0.76, 0.96, 1.0)
	var rear_z: float = _extent * 0.44
	var fl_sc: float = clampf(_extent / 8.5, 1.10, 2.10) * (1.22 if is_exit else 1.0)
	_vfx.spawn_muzzle_flash(self, Vector3(0.0, 0.0, rear_z), ion_col, fl_sc)
	if not is_exit:
		var side_s: float = -1.0 if _last_yaw_cmd >= 0.0 else 1.0
		var rcs_sc: float = clampf(_extent / 13.0, 0.65, 1.25)
		_vfx.spawn_muzzle_flash(self, Vector3(side_s * _extent * 0.32, 0.0, -_extent * 0.28), rcs_col, rcs_sc)
		_vfx.spawn_muzzle_flash(self, Vector3(-side_s * _extent * 0.32, 0.0, _extent * 0.24), rcs_col, rcs_sc * 0.90)

func _emit_drift_rcs_puff(yaw_c: float, pitch_c: float) -> void:
	if _vfx == null or _cloak_active or not is_inside_tree():
		return
	var rcs_col := Color(0.68, 0.94, 1.0)
	var rcs_sc: float = clampf(_extent / 16.5, 0.48, 0.92)
	if absf(yaw_c) >= absf(pitch_c):
		var sx: float = -1.0 if yaw_c > 0.0 else 1.0
		_vfx.spawn_muzzle_flash(self, Vector3(sx * _extent * 0.30, 0.0, -_extent * 0.26), rcs_col, rcs_sc)
	else:
		var sy: float = -1.0 if pitch_c > 0.0 else 1.0
		_vfx.spawn_muzzle_flash(self, Vector3(0.0, sy * _extent * 0.14, -_extent * 0.30), rcs_col, rcs_sc)

func _update_universal_boost(delta: float, held: bool, steer_mag: float) -> void:
	var just_pressed: bool = held and not _boost_btn_prev
	var just_released: bool = (not held) and _boost_btn_prev
	_boost_btn_prev = held

	if drift_active:
		_drift_hold_t += delta
		if (not held) or _drift_hold_t >= DRIFT_MAX_DURATION or _vulture_walking:
			drift_active = false
			_drift_hold_t = 0.0
			_drift_exit_blend_t = 0.42
			boost_cooldown_t = maxf(boost_cooldown_t, _boost_recharge_delay * get_power_boost_delay_mul() * 0.70)
			# Crisp Squadrons snap-out boost impulse along new nose heading!
			var exit_b: Basis = global_transform.basis if is_inside_tree() else transform.basis
			var exit_fwd: Vector3 = -exit_b.z
			var exit_spd: float = maxf(speed, base_speed * 1.32)
			var exit_dir: Vector3 = _vel_dir.lerp(exit_fwd, 0.58)
			if exit_dir.length_squared() < 0.001:
				exit_dir = exit_fwd
			else:
				exit_dir = exit_dir.normalized()
			_vel_dir = exit_dir
			speed = exit_spd
			_drift_vel_vec = _vel_dir * speed
			punch_fov(3.2)
			add_camera_shake(0.18)
			if not _vulture_walking:
				FlightAudio.play_sfx("afterburner", -10.5)
				_emit_drift_thruster_flare(true)
				if _vfx != null and not _cloak_active and is_inside_tree() and _vfx.has_method("spawn_shockwave_ring"):
					var d_fwd: Vector3 = -global_transform.basis.z
					var d_pos: Vector3 = global_position - d_fwd * (_extent * 0.48)
					_vfx.call("spawn_shockwave_ring", d_pos, d_fwd, clampf(_extent * 1.35, 11.0, 26.0), Color(0.46, 0.92, 1.0), 0.42, 0.22)
		return

	if boost_active:
		if just_released:
			_boost_first_hold = false
		if _boost_first_hold:
			_boost_first_hold_t += delta
		# Crisp 2nd-press pure drift entry (even straight ahead!), plus deliberate hold+hard-steer fallback
		var enter_drift: bool = (just_pressed and not _boost_first_hold) or (_boost_first_hold and held and _boost_first_hold_t >= 0.55 and steer_mag > 0.78)
		if enter_drift and not _vulture_walking:
			boost_active = false
			boost_t = 0.0
			drift_active = true
			_drift_hold_t = 0.0
			_drift_exit_blend_t = 0.0
			_drift_rcs_cd = 0.08
			_boost_first_hold = false
			boost_cooldown_t = _boost_recharge_delay * get_power_boost_delay_mul()
			# Lock high-speed Newtonian slide momentum vector (>= 1.50x base_speed!)
			var cur_vel: Vector3 = _vel_dir * speed
			if cur_vel.length_squared() < 0.01:
				var ent_b: Basis = global_transform.basis if is_inside_tree() else transform.basis
				cur_vel = (-ent_b.z) * maxf(speed, base_speed * 1.50)
			var min_drift_spd: float = base_speed * 1.50
			if cur_vel.length() < min_drift_spd:
				cur_vel = cur_vel.normalized() * min_drift_spd
			_drift_vel_vec = cur_vel
			_vel_dir = _drift_vel_vec.normalized()
			speed = _drift_vel_vec.length()
			FlightAudio.play_sfx("sfoils", -9.5)
			FlightAudio.play_sfx("hyperspace_exit", -16.0)
			punch_fov(-2.2)
			add_camera_shake(0.18)
			_emit_drift_thruster_flare(false)
			return
		boost_energy = maxf(0.0, boost_energy - _boost_burn_rate * delta)
		boost_t = maxf(0.05, boost_energy / maxf(0.05, _boost_burn_rate))
		if boost_energy <= 0.001:
			boost_energy = 0.0
			boost_active = false
			boost_t = 0.0
			_boost_first_hold = false
			boost_cooldown_t = _boost_recharge_delay * get_power_boost_delay_mul()
		return

	if just_pressed:
		if boost_energy >= BOOST_MIN_IGNITE:
			if _vulture_walking:
				_exit_vulture_walker_mode(true)
			boost_active = true
			boost_energy = maxf(0.0, boost_energy - _boost_ignite_cost)
			boost_t = maxf(0.25, boost_energy / maxf(0.05, _boost_burn_rate))
			boost_cooldown_t = 0.0
			_boost_first_hold = true
			_boost_first_hold_t = 0.0
			add_camera_shake(0.26)
			punch_fov(6.0)
			FlightAudio.play_sfx("afterburner", -8.0)
			if _vfx != null and not _cloak_active and is_inside_tree() and _vfx.has_method("spawn_shockwave_ring"):
				var b_fwd: Vector3 = -global_transform.basis.z
				var b_pos: Vector3 = global_position - b_fwd * (_extent * 0.46)
				_vfx.call("spawn_shockwave_ring", b_pos, b_fwd, clampf(_extent * 1.15, 9.5, 22.0), Color(0.58, 0.90, 1.0), 0.38, 0.20)
			trigger_astromech_alert()
			if _buzz_droids.size() > 0 or _buzz_missile_active:
				shake_off_buzz_droids("boost")
		else:
			FlightAudio.play_sfx("ui_switch", -14.0)
	else:
		# Keep decaying manual boost_t if set directly by scripts/tests
		if boost_t > 0.0:
			boost_t = maxf(0.0, boost_t - delta)
		if boost_cooldown_t > 0.0:
			boost_cooldown_t = maxf(0.0, boost_cooldown_t - delta)
		else:
			boost_energy = minf(1.0, boost_energy + _boost_recharge_rate * get_power_boost_recharge_mul() * _env_cooling_bonus * delta)

func clear_touch_inputs() -> void:
	touch_yaw = 0.0
	touch_pitch = 0.0
	touch_roll = 0.0
	touch_throttle = -1.0
	touch_fire = false
	touch_zoom = false
	touch_walk_fwd = 0.0
	touch_boost_held = false
	_touch_orbit_delta = Vector2.ZERO

func add_touch_orbit(d: Vector2) -> void:
	_touch_orbit_delta += d

func _attach_mach_plumes(spec: Dictionary) -> void:
	if _mach_plume != null and is_instance_valid(_mach_plume):
		if _mach_plume.get_parent() != null:
			_mach_plume.get_parent().remove_child(_mach_plume)
		_mach_plume.queue_free()
	_mach_plume = null
	if _model == null or not is_instance_valid(_model):
		return
	var plume_node: Node3D = MachEnginePlume.new()
	plume_node.name = "MachEnginePlume"
	_model.add_child(plume_node)
	plume_node.call("setup_from_ship_model", _model, spec, _extent, SquadronState.is_mobile_mode())
	plume_node.call("set_visual_layers", _ext_layer())
	_mach_plume = plume_node

func _build_headlights() -> void:
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		return
	headlights_enabled = false
	_headlight_spot = SpotLight3D.new()
	_headlight_spot.name = "HeadlightSpot"
	_headlight_spot.position = Vector3(0.0, -_extent * 0.02, -_extent * 0.74)
	_headlight_spot.spot_range = 320.0
	_headlight_spot.spot_angle = 32.0
	_headlight_spot.spot_attenuation = 0.50
	_headlight_spot.light_energy = 75.0
	_headlight_spot.light_color = Color(0.92, 0.97, 1.0)
	_headlight_spot.shadow_enabled = (not VRManager.is_vr_or_preview()) and (not SquadronState.is_mobile_mode())
	_headlight_spot.shadow_reverse_cull_face = true
	_headlight_spot.shadow_bias = 0.24
	_headlight_spot.shadow_normal_bias = 2.6
	_headlight_spot.shadow_blur = 2.4
	_headlight_spot.light_volumetric_fog_energy = 3.2
	_headlight_spot.visible = false
	add_child(_headlight_spot)

	_headlight_fill = SpotLight3D.new()
	_headlight_fill.name = "HeadlightFill"
	_headlight_fill.position = Vector3(0.0, 0.0, -_extent * 0.64)
	_headlight_fill.spot_range = 760.0
	_headlight_fill.spot_angle = 38.0
	_headlight_fill.spot_attenuation = 0.58
	_headlight_fill.light_energy = 38.0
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
	# Sync normalized hydraulic travel if external code or selftests wrote _wings_fold_t directly
	if absf(_wings_fold_t - _wings_fold_eval_last) > 0.004:
		_wings_fold_u = clampf(_wings_fold_t, 0.0, 1.0)
		_wings_fold_eval_last = _wings_fold_t
		_wings_unfold_hold_t = 0.0
	var want_fold: bool = false if ShipCatalog.is_landing_only_wing_ship(ship_id) else (_wings_folded or (boost_t > 0.0))
	if want_fold != _wings_want_prev:
		_wings_want_prev = want_fold
		_wings_unfold_hold_t = 0.0
		_wings_unfold_sfx_pending = false
		FlightAudio.play_sfx("sfoils", -9.5)
	if not want_fold and _wings_unfold_hold_t > 0.0:
		_wings_unfold_hold_t = maxf(0.0, _wings_unfold_hold_t - delta)
		_wings_fold_u = 1.0
		_wings_fold_t = 1.0
		_wings_fold_eval_last = 1.0
		ShipCatalog.set_wing_fold_amount(_wing_pivots, 1.0)
		if not _cockpit_ext_wing_pivots.is_empty():
			ShipCatalog.set_wing_fold_amount(_cockpit_ext_wing_pivots, 1.0)
		if _wings_unfold_hold_t <= 0.0 and _wings_unfold_sfx_pending:
			_wings_unfold_sfx_pending = false
			FlightAudio.play_sfx("sfoils", -9.5)
		return
	if not want_fold and _wings_unfold_sfx_pending:
		_wings_unfold_sfx_pending = false
		FlightAudio.play_sfx("sfoils", -9.5)
	var tgt := 1.0 if want_fold else 0.0
	var dur: float = WING_FOLD_DURATION if want_fold else WING_UNFOLD_DURATION
	_wings_fold_u = move_toward(_wings_fold_u, tgt, delta / maxf(0.15, dur))
	var u: float = clampf(_wings_fold_u, 0.0, 1.0)
	# Quintic smootherstep hydraulic S-curve: zero initial jerk, silky mid-sweep, cushioned lock-in!
	_wings_fold_t = u * u * u * (u * (u * 6.0 - 15.0) + 10.0)
	_wings_fold_eval_last = _wings_fold_t
	ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)
	if not _cockpit_ext_wing_pivots.is_empty():
		ShipCatalog.set_wing_fold_amount(_cockpit_ext_wing_pivots, _wings_fold_t)

func get_beam_muzzle_locals() -> Array[Vector3]:
	var out: Array[Vector3] = []
	if ship_id == "laat" and _cannon_markers.size() >= 4:
		# LAAT/i Gunship composite-beam turrets are the twin wingtip ball turrets (slots 2 & 3)
		var ck_shift: Vector3 = Vector3.ZERO
		if is_in_cockpit_view() and ShipCatalog.COCKPIT_EXT_MOUNTS.has("laat"):
			ck_shift = -(ShipCatalog.COCKPIT_EXT_MOUNTS["laat"].get("seat", Vector3.ZERO) as Vector3)
		for bi in [2, 3]:
			var bcm: Marker3D = _cannon_markers[bi]
			if is_instance_valid(bcm):
				out.append(to_local(bcm.global_position) + ck_shift)
		if out.size() >= 2:
			return out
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
	if ship_id == "laat" and not _cannon_markers.is_empty():
		# LAAT/i Gunship: tandem nose cockpit is shifted by -seat on CockpitExteriorShell; align chin cannons & wingtip ball turrets!
		var seat: Vector3 = ShipCatalog.COCKPIT_EXT_MOUNTS.get("laat", {}).get("seat", Vector3(0.0, 1.06, -3.45)) as Vector3
		var cm: Marker3D = _cannon_markers[cm_idx % _cannon_markers.size()]
		if is_instance_valid(cm):
			var loc_p: Vector3 = to_local(cm.global_position) - seat
			return {"use": true, "local": loc_p, "converge_dist": 240.0}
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
				_vfx.fire_bolt(m_pos, b_dir, 880.0, laser_color, 1.0, 1.0, faction, 18.0, true)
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
	if _buzz_missile_node_r != null and is_instance_valid(_buzz_missile_node_r):
		_buzz_missile_node_r.queue_free()
	_buzz_missile_node_r = null
	_buzz_missile_active = false
	_twin_missile_spin_accum = 0.0
	_twin_missile_colliding = false
	_twin_missile_collide_t = 0.0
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
	spark_mat.albedo_color = Color(1.0, 0.84, 0.34, 0.96)
	spark_mat.emission_enabled = true
	spark_mat.emission = Color(1.0, 0.62, 0.14)
	spark_mat.emission_energy_multiplier = 7.4

	var hot_mat := StandardMaterial3D.new()
	hot_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	hot_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	hot_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	hot_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	hot_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	hot_mat.albedo_color = Color(1.0, 0.96, 0.78, 0.98)
	hot_mat.emission_enabled = true
	hot_mat.emission = Color(1.0, 0.88, 0.56)
	hot_mat.emission_energy_multiplier = 9.0

	var arc_mat := StandardMaterial3D.new()
	arc_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	arc_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	arc_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	arc_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	arc_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	arc_mat.albedo_color = Color(0.54, 0.92, 1.0, 0.94)
	arc_mat.emission_enabled = true
	arc_mat.emission = Color(0.28, 0.82, 1.0)
	arc_mat.emission_energy_multiplier = 6.8

	# White-hot weld contact kernel
	var sp_core := MeshInstance3D.new()
	var spm := SphereMesh.new()
	spm.radius = 0.052 * sc
	spm.height = 0.104 * sc
	spm.radial_segments = 24
	spm.rings = 12
	sp_core.mesh = spm
	sp_core.material_override = hot_mat
	sp_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sp_grp.add_child(sp_core)

	# Directional welding spark spray fanning backward/upward along the saw tangent
	for si in range(11):
		var ray := MeshInstance3D.new()
		var rm := CylinderMesh.new()
		var r_len: float = (0.20 + float(si % 4) * 0.11) * sc
		rm.top_radius = 0.0018 * sc
		rm.bottom_radius = 0.0062 * sc
		rm.height = r_len
		rm.radial_segments = 6
		ray.mesh = rm
		var fan_a: float = -0.68 + (float(si) / 10.0) * 1.36
		var elev_a: float = 0.32 + float((si * 3) % 5) * 0.16
		var dir_v := Vector3(sin(fan_a) * 0.55 - 0.18, sin(elev_a) * 0.78 + 0.25, cos(fan_a) * 0.82 + 0.35).normalized()
		ray.position = dir_v * (r_len * 0.54 + 0.03 * sc)
		ray.basis = Basis.IDENTITY.looking_at(dir_v, Vector3.UP if absf(dir_v.y) < 0.92 else Vector3.RIGHT) * Basis(Vector3.RIGHT, PI * 0.5)
		ray.material_override = hot_mat if (si % 3 == 0) else spark_mat
		ray.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		sp_grp.add_child(ray)

	# Crackling electric cyan short-circuit arc cluster
	var arc_grp := Node3D.new()
	for ai in range(6):
		var bolt := MeshInstance3D.new()
		var bm := CylinderMesh.new()
		bm.top_radius = 0.0022 * sc
		bm.bottom_radius = 0.0052 * sc
		bm.height = (0.28 + float(ai % 3) * 0.12) * sc
		bm.radial_segments = 6
		bolt.mesh = bm
		bolt.position = Vector3(cos(float(ai) * 1.05) * 0.08 * sc, 0.07 * sc, sin(float(ai) * 1.05) * 0.08 * sc)
		bolt.rotation_degrees = Vector3(float(ai) * 38.0 - 45.0, float(ai) * 58.0, float(ai) * 41.0)
		bolt.material_override = arc_mat
		bolt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		arc_grp.add_child(bolt)
	sp_grp.add_child(arc_grp)

	# Glowing orange cut-heat hull scorch seam disc (24-segment layered incandescent weld pool)
	var scorch_mat := StandardMaterial3D.new()
	scorch_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	scorch_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	scorch_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	scorch_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	scorch_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	scorch_mat.albedo_color = Color(1.0, 0.42, 0.08, 0.0)
	scorch_mat.emission_enabled = true
	scorch_mat.emission = Color(1.0, 0.38, 0.06)
	scorch_mat.emission_energy_multiplier = 0.0

	var scorch_grp := Node3D.new()
	var sc_outer := MeshInstance3D.new()
	var sc_om := CylinderMesh.new()
	sc_om.top_radius = 0.105 * sc
	sc_om.bottom_radius = 0.115 * sc
	sc_om.height = 0.008 * sc
	sc_om.radial_segments = 24
	sc_outer.mesh = sc_om
	sc_outer.material_override = scorch_mat
	sc_outer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	scorch_grp.add_child(sc_outer)

	var sc_slit := MeshInstance3D.new()
	var sc_sm := CapsuleMesh.new()
	sc_sm.radius = 0.024 * sc
	sc_sm.height = 0.19 * sc
	sc_sm.radial_segments = 24
	sc_sm.rings = 8
	sc_slit.mesh = sc_sm
	sc_slit.rotation_degrees = Vector3(90.0, 18.0, 0.0)
	sc_slit.position.y = 0.005 * sc
	sc_slit.material_override = scorch_mat
	sc_slit.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	scorch_grp.add_child(sc_slit)

	# Magnetic-foot high-G grip spark burst cluster (flares when rolling / boosting!)
	var grip_grp := Node3D.new()
	grip_grp.visible = false
	for gi in range(6):
		var gr := MeshInstance3D.new()
		var grm := CylinderMesh.new()
		grm.top_radius = 0.0018 * sc
		grm.bottom_radius = 0.0055 * sc
		grm.height = (0.18 + float(gi % 2) * 0.10) * sc
		grm.radial_segments = 6
		gr.mesh = grm
		var ga: float = float(gi) * (TAU / 6.0) + 0.35
		gr.position = Vector3(cos(ga) * 0.24 * sc, 0.035 * sc, sin(ga) * 0.24 * sc)
		gr.rotation_degrees = Vector3(58.0, rad_to_deg(ga), 22.0)
		gr.material_override = arc_mat if (gi % 2 == 0) else spark_mat
		gr.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		grip_grp.add_child(gr)

	var ol: OmniLight3D = null
	if with_light:
		ol = OmniLight3D.new()
		ol.light_color = Color(1.0, 0.62, 0.18)
		ol.light_energy = 2.2
		ol.omni_range = maxf(2.2, sc * 3.8)
		ol.light_volumetric_fog_energy = 0.0
		ol.shadow_enabled = false
		if light_layer_mask != 0:
			ol.light_cull_mask = light_layer_mask
		sp_grp.add_child(ol)
	return {
		"spark": sp_grp,
		"arc": arc_grp,
		"light": ol,
		"scorch": scorch_grp,
		"scorch_mat": scorch_mat,
		"grip_spark": grip_grp,
	}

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
		var sm := SphereMesh.new()
		sm.radius = 0.42 * sc
		sm.height = 0.84 * sc
		sm.radial_segments = 24
		sm.rings = 16
		fallback_mi.mesh = sm
		fallback_mi.position.y = 0.42 * sc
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

	var scorch_n: Node3D = fx_d["scorch"] as Node3D
	if scorch_n != null:
		scorch_n.scale = Vector3.ONE * (sc if (saw_n != null and is_instance_valid(saw_n)) else 1.0)
		scorch_n.position = Vector3(-0.34 * sc, 0.014 * sc, -0.22 * sc)
		root.add_child(scorch_n)

	var grip_n: Node3D = fx_d["grip_spark"] as Node3D
	if grip_n != null:
		grip_n.scale = Vector3.ONE * (sc if (saw_n != null and is_instance_valid(saw_n)) else 1.0)
		grip_n.position = Vector3(0.0, 0.02 * sc, 0.0)
		root.add_child(grip_n)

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
		"scorch": scorch_n,
		"scorch_mat": fx_d["scorch_mat"],
		"grip_spark": grip_n,
		"scale_val": sc,
		"is_cockpit": false,
		"phase": randf() * TAU,
		"unfold_t": 1.0 if instant_open else 0.0,
		"crawl_t": 1.0 if instant_open else 0.0,
		"gait_phase": randf(),
		"gait_blend": 0.0,
		"prev_pos": Vector3.ZERO,
		"pos_init": false,
		"sab_t": 0.48 if instant_open else randf_range(0.0, 0.35),
		"scan_yaw": 0.0,
		"scan_pitch": -0.10 if instant_open else 0.0,
		"scan_target_yaw": 0.0,
		"scan_target_pitch": -0.12,
		"scan_hold_t": randf_range(0.45, 1.35),
		"hunker_f": 0.0,
		"sway_lat": 0.0,
		"scorch_heat": 0.85 if instant_open else 0.0,
		"repos_cd": randf_range(4.8, 8.2),
		"anchor_pos": Vector3.ZERO,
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
		cinfo["is_cockpit"] = true
		cinfo["start_pos"] = ck_starts[ci]
		cinfo["target_pos"] = ck_targets[ci]
		cinfo["anchor_pos"] = ck_targets[ci]
		cinfo["base_rot"] = ck_rots[ci]
		cn.position = ck_targets[ci] if _buzz_preview_mode else ck_starts[ci]
		cinfo["prev_pos"] = cn.position
		cinfo["pos_init"] = true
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
		dinfo["is_cockpit"] = false
		dinfo["start_pos"] = start_p
		dinfo["target_pos"] = tgt_p
		dinfo["anchor_pos"] = tgt_p
		dinfo["base_rot"] = b_rot
		dn.position = tgt_p if _buzz_preview_mode else start_p
		dinfo["prev_pos"] = dn.position
		dinfo["pos_init"] = true
		dn.rotation_degrees = b_rot
		_buzz_droids.append(dinfo)
	if vr_rig != null:
		for vi in range(2):
			var vinfo := _make_buzz_droid_mesh(0.56, vi == 0, _buzz_preview_mode)
			var vn: Node3D = vinfo["node"] as Node3D
			vr_rig.add_child(vn)
			var vp_t := Vector3(-0.66, -0.02, -1.80) if vi == 0 else Vector3(0.64, 0.02, -1.86)
			vinfo["is_cockpit"] = true
			vinfo["start_pos"] = vp_t + Vector3(-0.36 if vi == 0 else 0.36, -0.04, -0.40)
			vinfo["target_pos"] = vp_t
			vinfo["anchor_pos"] = vp_t
			vinfo["base_rot"] = Vector3(42.0, 148.0 if vi == 0 else -148.0, -30.0 if vi == 0 else 30.0)
			vn.position = vp_t if _buzz_preview_mode else (vinfo["start_pos"] as Vector3)
			vinfo["prev_pos"] = vn.position
			vinfo["pos_init"] = true
			vn.rotation_degrees = vinfo["base_rot"] as Vector3
			_buzz_droids.append(vinfo)
	_sync_cockpit_buzz_droids()
	_buzz_roll_accum = 0.0
	if _buzz_head_popped or not (ship_id in BUZZ_SHIPS):
		_buzz_head_delay = 0.0
	else:
		_buzz_head_delay = 1.15
	FlightAudio.play_sfx("buzz_droid", -6.5)
	FlightAudio.play_sfx("r2_upset", -8.0)

func is_jedi_interceptor() -> bool:
	return ship_id.begins_with("eta2") or ship_id.begins_with("delta7")

func get_incoming_twin_missile_count() -> int:
	if not _buzz_missile_active:
		return 0
	var cnt: int = 0
	if _buzz_missile_node != null and is_instance_valid(_buzz_missile_node):
		cnt += 1
	if _buzz_missile_node_r != null and is_instance_valid(_buzz_missile_node_r):
		cnt += 1
	return cnt

func get_twin_missile_spin_counter_count() -> int:
	return _twin_missile_spin_counters

func launch_discord_missile_from(from_pos: Vector3, attacker: Node3D = null) -> bool:
	if not alive or _buzz_missile_active or not _buzz_droids.is_empty():
		return false
	var parent_n := get_parent()
	if parent_n == null:
		return false
	# Episode III: CIS Vulture / Tri-Fighter droids ALWAYS fire 2 paired curving missiles simultaneously!
	var side_ax: Vector3 = attacker.global_transform.basis.x.normalized() if (attacker != null and is_instance_valid(attacker)) else global_transform.basis.x.normalized()
	if side_ax.length_squared() < 0.01:
		side_ax = Vector3.RIGHT
	_buzz_missile_side_axis = side_ax
	_buzz_missile_node = _make_discord_missile()
	_buzz_missile_node_r = _make_discord_missile()
	parent_n.add_child(_buzz_missile_node)
	parent_n.add_child(_buzz_missile_node_r)
	_buzz_missile_from = from_pos - side_ax * 8.5
	_buzz_missile_from_r = from_pos + side_ax * 8.5
	_buzz_missile_to = global_position + global_transform.basis.y * 1.6 - global_transform.basis.z * 2.5
	_buzz_missile_node.global_position = _buzz_missile_from
	_buzz_missile_node_r.global_position = _buzz_missile_from_r
	_buzz_missile_t = 0.0
	_buzz_missile_active = true
	_twin_missile_spin_accum = 0.0
	_twin_missile_colliding = false
	_twin_missile_collide_t = 0.0
	_twin_missile_puff_cd = 0.0
	FlightAudio.play_sfx("concussion_missile", -6.5)
	if is_jedi_interceptor():
		hud_notice.emit("TWIN CIS MISSILES INBOUND - SPIN TO COLLIDE!", Color(1.0, 0.72, 0.24), 2.4)
	else:
		hud_notice.emit("TWIN CIS MISSILES INBOUND!", Color(1.0, 0.56, 0.22), 2.0)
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
	_buzz_missile_side_axis = global_transform.basis.x.normalized()
	_buzz_missile_node = _make_discord_missile()
	_buzz_missile_node_r = _make_discord_missile()
	parent_n.add_child(_buzz_missile_node)
	parent_n.add_child(_buzz_missile_node_r)
	var base_from := global_position + global_transform.basis.y * 8.0 - global_transform.basis.z * 115.0
	_buzz_missile_from = base_from - _buzz_missile_side_axis * 16.0
	_buzz_missile_from_r = base_from + _buzz_missile_side_axis * 16.0
	_buzz_missile_to = global_position + global_transform.basis.y * 2.2 - global_transform.basis.z * 4.0
	_buzz_missile_node.global_position = _buzz_missile_from
	_buzz_missile_node_r.global_position = _buzz_missile_from_r
	_buzz_missile_t = 0.0
	_buzz_missile_active = true
	_twin_missile_spin_accum = 0.0
	_twin_missile_colliding = false
	_twin_missile_collide_t = 0.0
	_twin_missile_puff_cd = 0.0
	FlightAudio.play_sfx("torpedo", -7.0)

func _launch_detached_buzz_droid(bd: Dictionary, parent_n: Node, is_ck_layer: bool, violent_mul: float) -> void:
	var bn: Node3D = bd.get("node", null) as Node3D
	if bn == null or not is_instance_valid(bn):
		return
	var wxf := bn.global_transform
	if bn.get_parent() != null:
		bn.get_parent().remove_child(bn)
	if parent_n == null:
		bn.queue_free()
		return
	parent_n.add_child(bn)
	bn.global_transform = wxf
	var scorch_n: Node3D = bd.get("scorch", null) as Node3D
	if scorch_n != null and is_instance_valid(scorch_n):
		scorch_n.visible = false
	var grip_n: Node3D = bd.get("grip_spark", null) as Node3D
	if grip_n != null and is_instance_valid(grip_n):
		grip_n.visible = false
	var out_dir: Vector3
	if is_ck_layer:
		var side_s: float = signf((bd.get("target_pos", Vector3.LEFT) as Vector3).x)
		if absf(side_s) < 0.1:
			side_s = 1.0
		out_dir = (global_transform.basis.x * side_s * 0.72 + global_transform.basis.y * 0.48 + global_transform.basis.z * 0.50).normalized()
	else:
		out_dir = (wxf.origin - global_position).normalized()
		if out_dir.length_squared() < 0.01:
			out_dir = global_transform.basis.y
	var back_spd: float = randf_range(26.0, 44.0) * violent_mul if not is_ck_layer else randf_range(7.0, 11.5) * violent_mul
	var out_spd: float = randf_range(16.0, 28.0) * violent_mul if not is_ck_layer else randf_range(3.2, 5.8) * violent_mul
	var up_spd: float = randf_range(5.0, 14.0) * violent_mul if not is_ck_layer else randf_range(1.4, 2.8) * violent_mul
	var launch_vel: Vector3 = velocity_world * (0.28 if not is_ck_layer else 0.76) + out_dir * out_spd + global_transform.basis.z * back_spd + global_transform.basis.y * up_spd
	var spin_v := Vector3(
		(1.0 if randf() > 0.5 else -1.0) * randf_range(13.0, 22.0),
		(1.0 if randf() > 0.5 else -1.0) * randf_range(14.0, 24.0),
		(1.0 if randf() > 0.5 else -1.0) * randf_range(12.0, 21.0)
	)
	_detached_debris.append({
		"node": bn,
		"vel": launch_vel,
		"spin": spin_v,
		"life": 1.35 if is_ck_layer else 2.9,
		"is_buzz_droid": true,
		"is_cockpit_buzz": is_ck_layer,
		"flail_t": randf() * TAU,
		"spark_cd": randf_range(0.02, 0.08),
		"spark_flip": false,
		"core": bd.get("core", null),
		"shell_l": bd.get("shell_l", null),
		"shell_r": bd.get("shell_r", null),
		"leg_l": bd.get("leg_l", null),
		"leg_r": bd.get("leg_r", null),
		"leg_rear": bd.get("leg_rear", null),
		"arm_saw": bd.get("arm_saw", null),
		"saw": bd.get("saw", null),
		"arm_pincer": bd.get("arm_pincer", null),
		"arm_drill": bd.get("arm_drill", null),
		"v_drill": bd.get("v_drill", null),
		"spark": bd.get("spark", null),
		"arc": bd.get("arc", null),
		"light": bd.get("light", null),
	})

func shake_off_buzz_droids(reason: String = "boost") -> void:
	var parent_n := get_parent()
	if _buzz_missile_node != null and is_instance_valid(_buzz_missile_node):
		_buzz_missile_node.queue_free()
	_buzz_missile_node = null
	if _buzz_missile_node_r != null and is_instance_valid(_buzz_missile_node_r):
		_buzz_missile_node_r.queue_free()
	_buzz_missile_node_r = null
	_buzz_missile_active = false
	_twin_missile_colliding = false
	_twin_missile_spin_accum = 0.0
	var violent_mul: float = 1.28 if (reason == "scrape" or reason == "wingman_scrape") else 1.0
	var keep_ck_fling: bool = (parent_n != null and is_in_cockpit_view() and not _buzz_preview_mode)
	for cbd in _buzz_cockpit_droids:
		if keep_ck_fling:
			_launch_detached_buzz_droid(cbd, parent_n, true, violent_mul)
		else:
			var cbn: Node3D = cbd.get("node", null) as Node3D
			if cbn != null and is_instance_valid(cbn):
				cbn.queue_free()
	_buzz_cockpit_droids.clear()
	for bd in _buzz_droids:
		_launch_detached_buzz_droid(bd, parent_n, false, violent_mul)
	_buzz_droids.clear()
	_buzz_roll_accum = 0.0
	_buzz_next_timer = randf_range(38.0, 82.0)

static func _tripod_leg_sample(phase_u: float) -> Vector2:
	# Alternating 3-leg metachronal tripod wave: lift -> swing forward -> plant -> push back
	var u: float = fposmod(phase_u, 1.0)
	if u < 0.34:
		var p: float = u / 0.34
		var lift: float = sin(p * PI)
		var stride: float = lerpf(-1.0, 1.0, p * p * (3.0 - 2.0 * p))
		return Vector2(stride, lift)
	var p2: float = (u - 0.34) / 0.66
	var stride2: float = lerpf(1.0, -1.0, p2)
	return Vector2(stride2, 0.0)

func _animate_single_buzz_droid(bd: Dictionary, delta: float) -> void:
	var bn: Node3D = bd.get("node", null) as Node3D
	if bn == null or not is_instance_valid(bn):
		return
	var ph: float = float(bd.get("phase", 0.0))
	var t_now: float = _elapsed + ph
	var sc: float = maxf(0.25, float(bd.get("scale_val", 1.0)))
	var is_ck: bool = bool(bd.get("is_cockpit", false))

	# 0. Compute live centrifugal & roll/boost G-force strain (hunker down & splay wide!)
	var g_stress: float = 0.0
	var lat_g_dir: float = 0.0
	if not _buzz_preview_mode:
		var roll_rate: float = _ang_vel.z
		var turn_g: float = Vector2(_ang_vel.x, _ang_vel.y).length()
		var roll_s: float = clampf(absf(roll_rate) / 2.1 + absf(_last_roll_in) * 0.52 + _buzz_roll_accum * 0.16, 0.0, 1.35)
		var boost_s: float = 0.95 if boost_t > 0.0 else 0.0
		g_stress = clampf(maxf(roll_s, maxf(turn_g * 0.44, boost_s)), 0.0, 1.0)
		lat_g_dir = clampf(-roll_rate * 0.42 - _ang_vel.y * 0.32, -1.0, 1.0)
	var hunker_tgt: float = clampf((g_stress - 0.20) / 0.62, 0.0, 1.0)
	var hunker_f: float = lerpf(float(bd.get("hunker_f", 0.0)), hunker_tgt, 1.0 - exp(-8.5 * delta))
	bd["hunker_f"] = hunker_f
	var sway_lat: float = lerpf(float(bd.get("sway_lat", 0.0)), lat_g_dir * (0.45 + 0.55 * hunker_f), 1.0 - exp(-9.0 * delta))
	bd["sway_lat"] = sway_lat

	# 1. Smooth Episode III Clamshell Unfold (-58/+58 deg -> open!) + high-G streamline tuck
	var uf: float = clampf(float(bd.get("unfold_t", 1.0)) + delta * 2.35, 0.0, 1.0)
	bd["unfold_t"] = uf
	var uf_ease: float = 1.0 - pow(1.0 - uf, 3.0)
	var uf_snap: float = sin(uf * PI) * 0.075
	var sh_l: Node3D = bd.get("shell_l", null) as Node3D
	var sh_r: Node3D = bd.get("shell_r", null) as Node3D
	var hunker_tuck: float = deg_to_rad(26.0) * hunker_f
	var sh_flare: float = (0.065 + sin(t_now * 6.8) * 0.055) * uf_ease * (1.0 - hunker_f * 0.75)
	if sh_l != null and is_instance_valid(sh_l):
		sh_l.rotation.z = lerpf(deg_to_rad(-58.0), sh_flare + uf_snap, uf_ease) - hunker_tuck
	if sh_r != null and is_instance_valid(sh_r):
		sh_r.rotation.z = lerpf(deg_to_rad(58.0), -(sh_flare + uf_snap), uf_ease) + hunker_tuck

	# 2. Hull Surface Crawl + Periodic Seam Repositioning (strictly outside glass & crosshair!)
	var prev_pos: Vector3 = (bd.get("prev_pos", bn.position) as Vector3) if bool(bd.get("pos_init", false)) else bn.position
	var ct: float = float(bd.get("crawl_t", 1.0))
	if ct < 1.0:
		var crawl_rate: float = (0.72 if is_ck else 0.64) * (1.0 - hunker_f * 0.78)
		ct = clampf(ct + delta * crawl_rate, 0.0, 1.0)
		bd["crawl_t"] = ct
	elif not _buzz_preview_mode and hunker_f < 0.25 and uf_ease > 0.92:
		var r_cd: float = float(bd.get("repos_cd", 6.0)) - delta
		if r_cd <= 0.0:
			var anch: Vector3 = bd.get("anchor_pos", bn.position) as Vector3
			var next_t: Vector3
			if is_ck:
				var side_s: float = -1.0 if anch.x < 0.0 else 1.0
				next_t = Vector3(
					anch.x + randf_range(-0.08, 0.08),
					clampf(anch.y + randf_range(-0.04, 0.05), -0.14, 0.08),
					minf(-1.38, anch.z + randf_range(-0.18, 0.06))
				)
				if absf(next_t.x) < 0.48:
					next_t.x = side_s * 0.50
			else:
				var span: float = _extent * 0.055
				next_t = anch + Vector3(randf_range(-span, span), 0.0, randf_range(-span, span))
			bd["start_pos"] = bn.position
			bd["target_pos"] = next_t
			bd["crawl_t"] = 0.0
			ct = 0.0
			r_cd = randf_range(5.2, 8.8)
		bd["repos_cd"] = r_cd

	var s_pos: Vector3 = bd.get("start_pos", bn.position) as Vector3
	var t_pos: Vector3 = bd.get("target_pos", bn.position) as Vector3
	var crawl_u: float = ct * ct * (3.0 - 2.0 * ct)
	var desired_pos: Vector3 = s_pos.lerp(t_pos, crawl_u)
	var move_dist: float = desired_pos.distance_to(prev_pos)
	var move_spd: float = move_dist / maxf(0.001, delta)
	var stride_len: float = maxf(0.14, sc * 0.36)
	var gait_phase: float = float(bd.get("gait_phase", 0.0)) + (move_dist / stride_len)
	bd["gait_phase"] = fposmod(gait_phase, 100.0)
	var want_gait: float = clampf(move_spd / maxf(0.18, sc * 0.42), 0.0, 1.0) * (1.0 - hunker_f * 0.85)
	var gait_rate: float = 15.0 if want_gait > float(bd.get("gait_blend", 0.0)) else 11.5
	var gait_blend: float = lerpf(float(bd.get("gait_blend", 0.0)), want_gait, 1.0 - exp(-gait_rate * delta))
	bd["gait_blend"] = gait_blend
	bd["prev_pos"] = desired_pos
	bd["pos_init"] = true

	var step_bob: float = absf(sin(gait_phase * TAU)) * 0.014 * sc * gait_blend
	var g_vib: Vector3 = Vector3(sin(t_now * 52.0), cos(t_now * 47.0) * 0.4, sin(t_now * 61.0)) * (0.006 * sc * hunker_f)
	bn.position = desired_pos + Vector3(0.0, step_bob, 0.0) + g_vib
	if is_ck and bn.position.z > -1.32:
		bn.position.z = -1.32
	var b_rot: Vector3 = bd.get("base_rot", Vector3.ZERO) as Vector3
	var crawl_yaw_sway: float = sin(gait_phase * TAU) * 5.5 * gait_blend
	var g_lean_deg: float = sway_lat * 11.0 * hunker_f
	bn.rotation_degrees = b_rot + Vector3(
		sin(gait_phase * TAU * 2.0) * 2.2 * gait_blend,
		crawl_yaw_sway,
		g_lean_deg
	)

	# 3. Dynamic Pistoeka Eye-Dome Scanning & Rhythmic Plunge-Cut Sabotage Cycle
	var sab_t: float = float(bd.get("sab_t", 0.0))
	var can_cut: bool = (uf_ease > 0.72 and gait_blend < 0.32 and hunker_f < 0.55)
	if can_cut:
		sab_t = fposmod(sab_t + delta * 0.46, 1.0)
	else:
		sab_t = lerpf(sab_t, 0.08, 1.0 - exp(-5.0 * delta))
	bd["sab_t"] = sab_t

	# Plunge-cut envelope: 0.00..0.22 windup -> 0.24..0.76 active plunge-cut -> 0.78..1.00 recoil/glance
	var cut_active: float = 0.0
	var windup_f: float = 0.0
	if can_cut:
		if sab_t < 0.24:
			windup_f = sin(clampf(sab_t / 0.24, 0.0, 1.0) * PI)
		elif sab_t < 0.78:
			var cp: float = (sab_t - 0.24) / 0.54
			cut_active = smoothstep(0.0, 0.14, cp) * (1.0 - smoothstep(0.84, 1.0, cp))
		cut_active *= (1.0 - hunker_f * 0.85)

	# Eye-dome snappy servo scan holds (targets hull seams & flicks menacingly toward pilot canopy!)
	var scan_hold_t: float = float(bd.get("scan_hold_t", 0.8)) - delta
	if scan_hold_t <= 0.0:
		if cut_active > 0.55:
			# Focus down toward active saw kerf on hull seam
			bd["scan_target_yaw"] = randf_range(0.14, 0.36)
			bd["scan_target_pitch"] = randf_range(-0.22, -0.10)
			scan_hold_t = randf_range(0.32, 0.65)
		elif is_ck and randf() < 0.48:
			# Menacing head-cocked glance straight toward pilot canopy!
			var toward_pilot: float = -0.34 if (bn.position.x < 0.0) else 0.34
			bd["scan_target_yaw"] = toward_pilot + randf_range(-0.10, 0.10)
			bd["scan_target_pitch"] = randf_range(0.14, 0.26)
			scan_hold_t = randf_range(0.55, 1.15)
		else:
			bd["scan_target_yaw"] = randf_range(-0.48, 0.48)
			bd["scan_target_pitch"] = randf_range(-0.20, 0.14)
			scan_hold_t = randf_range(0.45, 1.10)
	bd["scan_hold_t"] = scan_hold_t
	var scan_yaw: float = lerpf(float(bd.get("scan_yaw", 0.0)), float(bd.get("scan_target_yaw", 0.0)), 1.0 - exp(-11.0 * delta))
	var scan_pitch: float = lerpf(float(bd.get("scan_pitch", 0.0)), float(bd.get("scan_target_pitch", -0.10)), 1.0 - exp(-10.5 * delta))
	bd["scan_yaw"] = scan_yaw
	bd["scan_pitch"] = scan_pitch

	var core_n: Node3D = bd.get("core", null) as Node3D
	var core_yaw: float = scan_yaw * (1.0 - hunker_f * 0.72) + sin(t_now * 34.0) * 0.022 * cut_active
	var core_pitch: float = scan_pitch * (1.0 - hunker_f * 0.65) - 0.16 * cut_active + 0.08 * windup_f + 0.09 * hunker_f + sin(t_now * 44.0) * 0.018 * cut_active
	var core_roll: float = sway_lat * 0.22 + sin(gait_phase * TAU) * 0.06 * gait_blend + sin(t_now * 48.0) * 0.024 * hunker_f
	if core_n != null and is_instance_valid(core_n):
		var by: float = float(bd.get("core_base_y", 0.42))
		var crawl_dip: float = -absf(cos(gait_phase * TAU)) * 0.018 * gait_blend
		core_n.position.y = by - 0.095 * hunker_f - 0.044 * cut_active + 0.018 * windup_f + crawl_dip
		core_n.rotation = Vector3(core_pitch, core_yaw, core_roll)

	# 4. Articulated Alternating Tripod Spider-Leg Gait + Planted Counter-Compensation + High-G Splay!
	var leg_l: Node3D = bd.get("leg_l", null) as Node3D
	var leg_r: Node3D = bd.get("leg_r", null) as Node3D
	var leg_rear: Node3D = bd.get("leg_rear", null) as Node3D
	var samp_l: Vector2 = _tripod_leg_sample(gait_phase)
	var samp_r: Vector2 = _tripod_leg_sample(gait_phase + 0.35)
	var samp_b: Vector2 = _tripod_leg_sample(gait_phase + 0.68)
	var pod_fold: float = (1.0 - uf_ease) * 0.55
	var splay_ang: float = 0.28 * hunker_f + 0.08 * cut_active
	var grip_jit: float = sin(t_now * 54.0) * 0.022 * hunker_f

	if leg_l != null and is_instance_valid(leg_l):
		var l_stride: float = samp_l.x * 0.36 * gait_blend
		var l_lift: float = samp_l.y * 0.34 * gait_blend
		var l_planted: float = 1.0 - clampf(samp_l.y * gait_blend, 0.0, 1.0)
		leg_l.rotation.y = -l_stride - core_yaw * 0.88 * l_planted
		leg_l.rotation.z = -l_lift - splay_ang - core_roll * 0.65 * l_planted + pod_fold + grip_jit
		leg_l.rotation.x = -core_pitch * 0.55 * l_planted
	if leg_r != null and is_instance_valid(leg_r):
		var r_stride: float = samp_r.x * 0.36 * gait_blend
		var r_lift: float = samp_r.y * 0.34 * gait_blend
		var r_planted: float = 1.0 - clampf(samp_r.y * gait_blend, 0.0, 1.0)
		leg_r.rotation.y = r_stride - core_yaw * 0.88 * r_planted
		leg_r.rotation.z = r_lift + splay_ang - core_roll * 0.65 * r_planted - pod_fold - grip_jit
		leg_r.rotation.x = -core_pitch * 0.55 * r_planted
	if leg_rear != null and is_instance_valid(leg_rear):
		var b_stride: float = samp_b.x * 0.32 * gait_blend
		var b_lift: float = samp_b.y * 0.30 * gait_blend
		var b_planted: float = 1.0 - clampf(samp_b.y * gait_blend, 0.0, 1.0)
		leg_rear.rotation.x = -b_lift + b_stride * 0.65 - splay_ang * 0.85 - core_pitch * 0.72 * b_planted + pod_fold * 0.85
		leg_rear.rotation.y = -core_yaw * 0.85 * b_planted + sin(gait_phase * TAU) * 0.14 * gait_blend
		leg_rear.rotation.z = -core_roll * 0.55 * b_planted + grip_jit

	# 5. High-RPM Buzz-Saw Plunge-Cuts, Twin Pincer Snapping, Plasma-Drill Jabbing & Ventral Boring!
	var arm_saw: Node3D = bd.get("arm_saw", null) as Node3D
	if arm_saw != null and is_instance_valid(arm_saw):
		var saw_plunge: float = (-0.28 * cut_active) + (0.24 * windup_f) + (0.30 * hunker_f)
		var saw_stroke: float = sin(t_now * 16.5) * (0.14 * cut_active + 0.04 * (1.0 - hunker_f))
		var saw_jitter: float = sin(t_now * 62.0) * 0.032 * cut_active
		arm_saw.rotation.z = (-0.08 + saw_plunge + saw_stroke + saw_jitter) * uf_ease
		arm_saw.rotation.y = (0.16 * cut_active + cos(t_now * 10.5) * (0.14 * cut_active + 0.06)) * uf_ease * (1.0 - hunker_f * 0.7)
		arm_saw.rotation.x = (-0.18 * cut_active + 0.10 * windup_f + saw_jitter * 0.8) * uf_ease
	var saw_n: Node3D = bd.get("saw", null) as Node3D
	if saw_n != null and is_instance_valid(saw_n):
		# Always >= 32 rad/s when unfolded; surges to 58 rad/s under load during plunge-cuts!
		var saw_rpm: float = lerpf(34.0, 58.0 + 8.0 * sin(t_now * 21.0), cut_active) * maxf(0.35, uf_ease)
		saw_n.rotate_object_local(Vector3.RIGHT, delta * saw_rpm)
	var arm_pinc: Node3D = bd.get("arm_pincer", null) as Node3D
	if arm_pinc != null and is_instance_valid(arm_pinc):
		var pinc_snap: float = sin(t_now * 12.5 + 1.2) * 0.22 + sin(t_now * 25.0) * 0.08 * cut_active
		var pinc_lean: float = 0.22 * cut_active - 0.24 * hunker_f
		arm_pinc.rotation.z = (0.06 + pinc_lean + pinc_snap * (1.0 - hunker_f * 0.7)) * uf_ease
		arm_pinc.rotation.y = (-0.14 * cut_active + sin(t_now * 8.2) * 0.18) * uf_ease * (1.0 - hunker_f * 0.75)
		arm_pinc.rotation.x = (-0.15 * cut_active + 0.12 * windup_f) * uf_ease
	var arm_drill: Node3D = bd.get("arm_drill", null) as Node3D
	if arm_drill != null and is_instance_valid(arm_drill):
		var drill_jab: float = sin(t_now * 26.0 + 0.5) * (0.16 * cut_active + 0.04)
		arm_drill.rotation.x = (-0.12 * cut_active + drill_jab + 0.20 * hunker_f) * uf_ease
		arm_drill.rotation.y = (cos(t_now * 7.2) * 0.15) * uf_ease * (1.0 - hunker_f * 0.75)
	var v_drill: Node3D = bd.get("v_drill", null) as Node3D
	if v_drill != null and is_instance_valid(v_drill):
		var vd_rpm: float = lerpf(32.0, 54.0, cut_active) * maxf(0.25, uf_ease)
		v_drill.rotate_y(delta * vd_rpm)

	# 6. Synchronized Directional Welding Sparks + Glowing Orange Cut-Heat Scorch + Grip Sparks!
	var scorch_heat: float = float(bd.get("scorch_heat", 0.0))
	if cut_active > 0.25:
		scorch_heat = lerpf(scorch_heat, clampf(0.55 + 0.45 * cut_active, 0.0, 1.0), 1.0 - exp(-9.5 * delta))
	else:
		scorch_heat = maxf(0.0, scorch_heat * exp(-2.1 * delta) - delta * 0.08)
	bd["scorch_heat"] = scorch_heat
	var scorch_n: Node3D = bd.get("scorch", null) as Node3D
	var scorch_mat: StandardMaterial3D = bd.get("scorch_mat", null) as StandardMaterial3D
	if scorch_n != null and is_instance_valid(scorch_n) and scorch_mat != null:
		var sc_vis: bool = (scorch_heat > 0.04 and uf_ease > 0.5 and gait_blend < 0.45)
		scorch_n.visible = sc_vis
		if sc_vis:
			var sc_pulse: float = 0.86 + 0.14 * sin(t_now * 31.0)
			var base_sc: float = sc if (saw_n != null and is_instance_valid(saw_n)) else 1.0
			scorch_n.scale = Vector3.ONE * base_sc * lerpf(0.55, 1.18, scorch_heat) * sc_pulse
			var glow_col: Color = Color(0.88, 0.16, 0.02).lerp(Color(1.0, 0.62, 0.14), scorch_heat)
			scorch_mat.albedo_color = Color(glow_col.r, glow_col.g, glow_col.b, clampf(scorch_heat * 0.92, 0.0, 0.92))
			scorch_mat.emission = glow_col
			scorch_mat.emission_energy_multiplier = scorch_heat * 7.8 * sc_pulse

	var sp_grp: Node3D = bd.get("spark", null) as Node3D
	if sp_grp != null and is_instance_valid(sp_grp):
		var sp_drive: float = maxf(cut_active, 0.18 * uf_ease * (1.0 - hunker_f))
		var burst_fl: float = (0.35 + 0.95 * absf(sin(_elapsed * 42.0 + ph))) * sp_drive * uf_ease
		sp_grp.visible = (burst_fl > 0.08)
		sp_grp.scale = Vector3.ONE * maxf(0.08, burst_fl * 1.15)
		sp_grp.rotation.y = sin(t_now * 23.0) * 0.45
		sp_grp.rotation.x = cos(t_now * 29.0) * 0.28

	var grip_n: Node3D = bd.get("grip_spark", null) as Node3D
	var grip_active: bool = (hunker_f > 0.32 and uf_ease > 0.6 and sin(_elapsed * 38.0 + ph * 2.1) > -0.25)
	if grip_n != null and is_instance_valid(grip_n):
		grip_n.visible = grip_active
		if grip_active:
			var g_base: float = sc if (saw_n != null and is_instance_valid(saw_n)) else 1.0
			grip_n.scale = Vector3.ONE * g_base * (0.65 + 0.60 * hunker_f)
			grip_n.rotation.y += delta * 24.0

	var arc_n: Node3D = bd.get("arc", null) as Node3D
	if arc_n != null and is_instance_valid(arc_n):
		var arc_on: bool = (uf_ease > 0.5 and (cut_active > 0.35 or hunker_f > 0.48) and sin(_elapsed * 31.0 + ph * 3.1) > -0.10)
		arc_n.visible = arc_on
		if arc_on:
			arc_n.rotation = Vector3(sin(_elapsed * 44.0 + ph), _elapsed * 26.0, cos(_elapsed * 36.0 + ph))

	var ol_n: OmniLight3D = bd.get("light", null) as OmniLight3D
	if ol_n != null and is_instance_valid(ol_n):
		var light_drive: float = maxf(cut_active * 1.15, maxf(scorch_heat * 0.45, 0.72 if grip_active else 0.0))
		ol_n.light_color = Color(0.45, 0.86, 1.0) if (grip_active and cut_active < 0.25) else Color(1.0, 0.58, 0.16)
		ol_n.light_energy = (0.35 + 2.85 * light_drive * (0.65 + 0.35 * absf(sin(_elapsed * 39.0 + ph)))) * uf_ease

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
	# Update detached astromech head & violently flung Buzz Droids with flailing limbs + electric/orange sparks!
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
		if bool(dd.get("is_buzz_droid", false)):
			var ft: float = float(dd.get("flail_t", 0.0)) + delta * 28.0
			dd["flail_t"] = ft
			var fl_l: Node3D = dd.get("leg_l", null) as Node3D
			var fl_r: Node3D = dd.get("leg_r", null) as Node3D
			var fl_b: Node3D = dd.get("leg_rear", null) as Node3D
			var f_shl: Node3D = dd.get("shell_l", null) as Node3D
			var f_shr: Node3D = dd.get("shell_r", null) as Node3D
			var f_saw_a: Node3D = dd.get("arm_saw", null) as Node3D
			var f_saw: Node3D = dd.get("saw", null) as Node3D
			var f_pinc: Node3D = dd.get("arm_pincer", null) as Node3D
			var f_drl: Node3D = dd.get("arm_drill", null) as Node3D
			var f_sp: Node3D = dd.get("spark", null) as Node3D
			var f_arc: Node3D = dd.get("arc", null) as Node3D
			var f_ol: OmniLight3D = dd.get("light", null) as OmniLight3D
			if fl_l != null and is_instance_valid(fl_l):
				fl_l.rotation = Vector3(sin(ft * 1.1) * 0.65, cos(ft * 0.9) * 0.72, -0.35 + sin(ft * 1.4) * 0.58)
			if fl_r != null and is_instance_valid(fl_r):
				fl_r.rotation = Vector3(cos(ft * 1.2) * 0.65, -sin(ft * 0.95) * 0.72, 0.35 + cos(ft * 1.3) * 0.58)
			if fl_b != null and is_instance_valid(fl_b):
				fl_b.rotation = Vector3(sin(ft * 1.35) * 0.78, cos(ft * 1.05) * 0.52, sin(ft * 0.85) * 0.42)
			if f_shl != null and is_instance_valid(f_shl):
				f_shl.rotation.z = -0.22 + sin(ft * 0.75) * 0.42
			if f_shr != null and is_instance_valid(f_shr):
				f_shr.rotation.z = 0.22 - sin(ft * 0.75 + 0.6) * 0.42
			if f_saw_a != null and is_instance_valid(f_saw_a):
				f_saw_a.rotation = Vector3(sin(ft * 1.1) * 0.55, cos(ft * 0.9) * 0.52, sin(ft * 1.25) * 0.60)
			if f_saw != null and is_instance_valid(f_saw):
				f_saw.rotate_object_local(Vector3.RIGHT, delta * 52.0)
			if f_pinc != null and is_instance_valid(f_pinc):
				f_pinc.rotation = Vector3(cos(ft * 1.2) * 0.55, sin(ft * 1.0) * 0.52, cos(ft * 1.3) * 0.62)
			if f_drl != null and is_instance_valid(f_drl):
				f_drl.rotation = Vector3(sin(ft * 1.4) * 0.55, cos(ft * 1.1) * 0.45, 0.0)
			if f_sp != null and is_instance_valid(f_sp):
				f_sp.visible = true
				f_sp.scale = Vector3.ONE * (0.75 + 0.65 * absf(sin(ft * 1.6)))
				f_sp.rotation.y += delta * 24.0
			if f_arc != null and is_instance_valid(f_arc):
				f_arc.visible = (sin(ft * 1.9) > -0.35)
				f_arc.rotation = Vector3(sin(ft * 1.5), ft * 0.9, cos(ft * 1.3))
			if f_ol != null and is_instance_valid(f_ol):
				f_ol.light_color = Color(0.36, 0.88, 1.0) if (sin(ft * 1.7) > 0.0) else Color(1.0, 0.56, 0.14)
				f_ol.light_energy = 1.6 + 1.8 * absf(sin(ft * 1.8))
			if _vfx != null and not bool(dd.get("is_cockpit_buzz", false)):
				var scd: float = float(dd.get("spark_cd", 0.0)) - delta
				if scd <= 0.0:
					scd = randf_range(0.09, 0.15)
					var flip_s: bool = not bool(dd.get("spark_flip", false))
					dd["spark_flip"] = flip_s
					var trail_col: Color = Color(0.32, 0.88, 1.0) if flip_s else Color(1.0, 0.58, 0.14)
					_vfx.spawn_explosion(dn.global_position, randf_range(0.24, 0.42), trail_col, false)
				dd["spark_cd"] = scd
		dd["life"] = life_l
		keep_debris.append(dd)
	_detached_debris = keep_debris

	if not apply_dmg:
		return
	if _buzz_missile_active:
		var has_l: bool = (_buzz_missile_node != null and is_instance_valid(_buzz_missile_node))
		var has_r: bool = (_buzz_missile_node_r != null and is_instance_valid(_buzz_missile_node_r))
		if has_l or has_r:
			# Episode III Anakin Spin Counter: spinning in a Jedi Interceptor makes both curving missiles whip past your wings & collide into each other!
			if is_jedi_interceptor() and not _twin_missile_colliding:
				var spin_drive: float = maxf(absf(_last_roll_in), absf(_ang_vel.z) * 0.55)
				if spin_drive > 0.52:
					_twin_missile_spin_accum += spin_drive * delta * 3.5
				else:
					_twin_missile_spin_accum = maxf(0.0, _twin_missile_spin_accum - delta * 1.1)
				if _twin_missile_spin_accum >= 1.65 and _buzz_missile_t >= 0.25 and has_l and has_r:
					_twin_missile_colliding = true
					_twin_missile_collide_t = 0.0
					_twin_missile_collide_l0 = _buzz_missile_node.global_position
					_twin_missile_collide_r0 = _buzz_missile_node_r.global_position

			_twin_missile_puff_cd -= delta
			var emit_puff: bool = (_twin_missile_puff_cd <= 0.0 and _vfx != null)
			if emit_puff:
				_twin_missile_puff_cd = 0.08

			if _twin_missile_colliding:
				_twin_missile_collide_t += delta / 0.36
				var cu: float = clampf(_twin_missile_collide_t, 0.0, 1.0)
				# Both missiles cross sharply behind/above the spinning Jedi Interceptor and slam straight into each other!
				var clash_pt: Vector3 = global_position + global_transform.basis.z * 14.0 + global_transform.basis.y * 3.2
				var arc_sw: float = sin(cu * PI) * 8.5
				if has_l:
					var lp: Vector3 = _twin_missile_collide_l0.lerp(clash_pt, cu) - global_transform.basis.x * arc_sw
					_buzz_missile_node.global_position = lp
					if lp.distance_squared_to(clash_pt) > 0.04:
						_buzz_missile_node.look_at(clash_pt, Vector3.UP)
					if emit_puff:
						_vfx.spawn_explosion(lp, 0.20, Color(0.92, 0.88, 0.80), false)
				if has_r:
					var rp: Vector3 = _twin_missile_collide_r0.lerp(clash_pt, cu) + global_transform.basis.x * arc_sw
					_buzz_missile_node_r.global_position = rp
					if rp.distance_squared_to(clash_pt) > 0.04:
						_buzz_missile_node_r.look_at(clash_pt, Vector3.UP)
					if emit_puff:
						_vfx.spawn_explosion(rp, 0.20, Color(0.92, 0.88, 0.80), false)
				if cu >= 1.0:
					if has_l:
						_buzz_missile_node.queue_free()
					if has_r:
						_buzz_missile_node_r.queue_free()
					_buzz_missile_node = null
					_buzz_missile_node_r = null
					_buzz_missile_active = false
					_twin_missile_colliding = false
					_twin_missile_spin_accum = 0.0
					_twin_missile_spin_counters += 1
					if _vfx != null:
						_vfx.spawn_explosion(clash_pt, 2.8, Color(1.0, 0.56, 0.14), true)
						_vfx.spawn_explosion(clash_pt + global_transform.basis.y * 2.2, 1.8, Color(1.0, 0.86, 0.42), false)
					FlightAudio.play_sfx("exp_medium", -4.5)
					_shake_mag = maxf(_shake_mag, 0.24)
					hud_notice.emit("TWIN MISSILES COLLIDED!", Color(0.36, 0.98, 0.72), 2.4)
			else:
				_buzz_missile_t += delta / 2.55
				var u := clampf(_buzz_missile_t, 0.0, 1.0)
				var s_ax: Vector3 = global_transform.basis.x.normalized()
				var u_ax: Vector3 = global_transform.basis.y.normalized()
				var bow_lat: float = sin(u * PI) * 24.0
				var bow_up: float = sin(u * PI) * 5.5
				var tgt_l := global_position - s_ax * 3.4 + u_ax * 1.4 - global_transform.basis.z * 2.2
				var tgt_r := global_position + s_ax * 3.4 + u_ax * 1.4 - global_transform.basis.z * 2.2
				if has_l:
					var pos_l: Vector3 = _buzz_missile_from.lerp(tgt_l, u) - s_ax * bow_lat + u_ax * bow_up
					_buzz_missile_node.global_position = pos_l
					if pos_l.distance_squared_to(tgt_l) > 0.04:
						_buzz_missile_node.look_at(tgt_l, Vector3.UP)
					if emit_puff:
						_vfx.spawn_explosion(pos_l, 0.18, Color(0.90, 0.86, 0.78), false)
				if has_r:
					var pos_r: Vector3 = _buzz_missile_from_r.lerp(tgt_r, u) + s_ax * bow_lat - u_ax * (bow_up * 0.6)
					_buzz_missile_node_r.global_position = pos_r
					if pos_r.distance_squared_to(tgt_r) > 0.04:
						_buzz_missile_node_r.look_at(tgt_r, Vector3.UP)
					if emit_puff:
						_vfx.spawn_explosion(pos_r, 0.18, Color(0.90, 0.86, 0.78), false)
				if _buzz_missile_t >= 1.0:
					var det_p: Vector3 = _buzz_missile_node.global_position if has_l else _buzz_missile_node_r.global_position
					var det_pr: Vector3 = _buzz_missile_node_r.global_position if has_r else det_p
					if has_l:
						_buzz_missile_node.queue_free()
					if has_r:
						_buzz_missile_node_r.queue_free()
					_buzz_missile_node = null
					_buzz_missile_node_r = null
					_buzz_missile_active = false
					_twin_missile_spin_accum = 0.0
					if _vfx != null:
						_vfx.spawn_explosion(det_p, 0.85, Color(1.0, 0.62, 0.18), false)
						_vfx.spawn_explosion(det_pr, 0.85, Color(1.0, 0.56, 0.14), false)
					if ship_id in BUZZ_SHIPS:
						_attach_buzz_swarm(randi_range(3, 6))
					else:
						apply_hit(18.0, false)
		else:
			_buzz_missile_active = false
			_twin_missile_colliding = false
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
	FlightAudio.play_sfx("heavy_rocket", -9.5)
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
	FlightAudio.play_sfx("concussion_missile", -6.5)
	hud_notice.emit("CLUSTER MISSILES x8 LAUNCHED", Color(1.0, 0.78, 0.28), 2.0)

func _fire_ion_cannon_burst() -> void:
	if _vfx == null:
		return
	var fwd: Vector3 = -global_transform.basis.z
	var ship_right: Vector3 = global_transform.basis.x
	var ship_up: Vector3 = global_transform.basis.y
	var ion_col := Color(0.20, 0.78, 1.0)
	var bolt_spd: float = 820.0 + maxf(0.0, velocity_world.dot(fwd)) * 0.85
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
		var tvel: Vector3 = tgt.get("velocity_world") if tgt.get("velocity_world") != null else Vector3.ZERO
		var lead_t_ion: float = ShipCatalog.solve_intercept_time(tgt.global_position - global_position, tvel, bolt_spd, 1.40)
		var lead_pt: Vector3 = tgt.global_position + tvel * lead_t_ion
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
	var use_dorsal_ion: bool = (ship_id == "ywing" or ship_id == "btlb_ywing") and _dorsal_turret_marker != null and is_instance_valid(_dorsal_turret_marker) and not is_in_cockpit_view()
	var ion_shots: int = 2 if use_dorsal_ion else clampi(maxi(2, _cannon_markers.size()), 2, 4)
	for bi in range(ion_shots):
		var muzzle: Vector3 = global_position + ship_right * (offsets[bi % offsets.size()].x * _extent) + ship_up * (offsets[bi % offsets.size()].y * _extent) + fwd * (-offsets[bi % offsets.size()].z * _extent)
		var cm_node: Marker3D = null
		var flash_local: Vector3 = Vector3.ZERO
		var cm_idx_ion: int = bi % maxi(1, _cannon_markers.size())
		var ck_ov_ion: Dictionary = _get_cockpit_muzzle_override(cm_idx_ion) if is_in_cockpit_view() else {"use": false}
		if use_dorsal_ion:
			var side_ion: float = -1.0 if (bi == 0) else 1.0
			var ion_sep: float = clampf(_extent * 0.011, 0.14, 0.24)
			cm_node = _dorsal_turret_marker
			flash_local = Vector3(side_ion * ion_sep, 0.0, 0.0)
			muzzle = cm_node.global_transform * flash_local
		elif bool(ck_ov_ion.get("use", false)):
			muzzle = global_transform * (ck_ov_ion["local"] as Vector3)
		elif not _cannon_markers.is_empty():
			cm_node = _cannon_markers[cm_idx_ion]
			if is_instance_valid(cm_node):
				muzzle = cm_node.global_position
		var aim_org_ion: Vector3 = camera.global_position if (camera != null and is_instance_valid(camera)) else global_position
		var shot_dir: Vector3 = ((aim_pt - muzzle).normalized()) if has_aim_pt else (((aim_org_ion + fwd * float(ck_ov_ion["converge_dist"])) - muzzle).normalized() if bool(ck_ov_ion.get("use", false)) else fwd)
		_vfx.fire_bolt(muzzle, shot_dir, bolt_spd, ion_col, 1.55, 1.65, faction, ion_dmg, true, soft_homing, self, false, true)
		if cm_node != null and is_instance_valid(cm_node):
			_vfx.spawn_muzzle_flash(cm_node, flash_local, ion_col, clampf(_extent / 11.0, 0.85, 1.55))
		else:
			_vfx.spawn_muzzle_flash(self, to_local(muzzle), ion_col, clampf(_extent / 11.0, 0.85, 1.55))
		bolt_emitted.emit(muzzle, shot_dir, ion_col)
	_recoil = 0.30
	_ck_muzzle_col = ion_col
	_ck_muzzle_flash = 1.0
	if vr_rig != null:
		vr_rig.trigger_muzzle_flash(ion_col)
	add_camera_shake(0.22)
	FlightAudio.play_sfx("ion_cannon", -7.5)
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
	if _mach_plume != null and is_instance_valid(_mach_plume):
		_mach_plume.visible = false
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
	if _mach_plume != null and is_instance_valid(_mach_plume):
		_mach_plume.visible = alive and (not _vulture_walking)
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
	# v0.27.4: Rear / dorsal / ventral gunners ONLY fire when actively engaged by the player!
	if _turret_overdrive_t <= 0.0:
		return
	var od_on: bool = true
	var is_dorsal: bool = ship_id in DORSAL_TURRET_SHIPS
	var max_range: float = 720.0 if od_on else (460.0 if is_dorsal else 480.0)
	var fwd: Vector3 = -global_transform.basis.z
	var tail_dir: Vector3 = global_transform.basis.z
	var ship_up: Vector3 = global_transform.basis.y
	var ship_right: Vector3 = global_transform.basis.x
	var is_ventral_turret_ship: bool = (ship_id == "fo_tie_sf")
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
		if is_ventral_turret_ship:
			in_arc = od_on or (rel_n.dot(-ship_up) > -0.45) or (rel_n.dot(fwd) < 0.35)
		elif is_dorsal:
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
	# Anchor dorsal, ventral & rear auto-turrets strictly onto the real measured Marker3D turret mounts!
	var to_tgt_n: Vector3 = (best_tgt.global_position - global_position).normalized()
	var turret_mk: Marker3D = null
	var single_barrel_turret: bool = false
	var use_rear_mount: bool = false
	if ship_id == "laat":
		if to_tgt_n.dot(tail_dir) > 0.25 and _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			single_barrel_turret = true
			use_rear_mount = true
		elif _cannon_markers.size() >= 4:
			var ball_idx: int = 2 if to_tgt_n.dot(ship_right) >= 0.0 else 3
			if is_instance_valid(_cannon_markers[ball_idx]):
				turret_mk = _cannon_markers[ball_idx]
				single_barrel_turret = true
	elif ship_id == "falcon" or ship_id == "yt2400":
		if to_tgt_n.dot(ship_up) < -0.15 and _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			use_rear_mount = true
		elif _dorsal_turret_marker != null and is_instance_valid(_dorsal_turret_marker):
			turret_mk = _dorsal_turret_marker
	elif ship_id == "ywing" or ship_id == "btlb_ywing" or ship_id == "ebon_hawk" or ship_id == "fo_tie_sf":
		if _dorsal_turret_marker != null and is_instance_valid(_dorsal_turret_marker):
			turret_mk = _dorsal_turret_marker
		elif _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			use_rear_mount = true
	elif is_dorsal:
		if to_tgt_n.dot(tail_dir) > 0.35 and _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			use_rear_mount = true
		elif _dorsal_turret_marker != null and is_instance_valid(_dorsal_turret_marker):
			turret_mk = _dorsal_turret_marker
		elif _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			use_rear_mount = true
	else:
		if _rear_turret_marker != null and is_instance_valid(_rear_turret_marker):
			turret_mk = _rear_turret_marker
			use_rear_mount = true

	var in_ck_turret: bool = is_in_cockpit_view()
	var mount_base: Vector3 = Vector3.ZERO
	var attach_to_marker: bool = (turret_mk != null and is_instance_valid(turret_mk) and not (in_ck_turret and (ship_id == "falcon" or ship_id == "yt2400")))
	if turret_mk != null and is_instance_valid(turret_mk):
		mount_base = turret_mk.global_position
	elif is_dorsal:
		var dorsal_h: float = 0.080 if (ship_id == "falcon" or ship_id == "yt2400") else 0.095
		mount_base = global_position + ship_up * (_extent * dorsal_h) + tail_dir * (_extent * 0.04)
	else:
		mount_base = global_position + tail_dir * (_extent * 0.34) + ship_up * (_extent * 0.055)
	if in_ck_turret and (ship_id == "falcon" or ship_id == "yt2400"):
		# Starboard cockpit perspective: central dorsal/ventral turret sits to the pilot's LEFT
		mount_base -= ship_right * (_extent * 0.24)
	var tvel: Vector3 = best_tgt.get("velocity_world") if best_tgt.get("velocity_world") != null else Vector3.ZERO
	var turret_dir0: Vector3 = (best_tgt.global_position - mount_base).normalized()
	var turret_spd: float = 840.0 + maxf(0.0, velocity_world.dot(turret_dir0)) * 0.65
	var turret_lead_t: float = ShipCatalog.solve_intercept_time(best_tgt.global_position - mount_base, tvel, turret_spd, 1.25)
	var lead_pt: Vector3 = best_tgt.global_position + tvel * turret_lead_t
	var is_ion_turret: bool = (ship_id == "ywing" or ship_id == "btlb_ywing")
	var t_col: Color = Color(0.24, 0.84, 1.0) if is_ion_turret else laser_color.lerp(Color(1.0, 0.96, 0.82), 0.32 if od_on else 0.16)
	var barrel_sep: float = (_extent * 0.027) if ship_id == "arc170" else (clampf(_extent * 0.014, 0.14, 0.36) if use_rear_mount else clampf(_extent * 0.012, 0.14, 0.34))
	var sides: Array = [0.0] if single_barrel_turret else [-1.0, 1.0]
	var bolt_dmg: float = 34.0 if single_barrel_turret else 22.0
	for side_v in sides:
		var side: float = float(side_v)
		var loc_off := Vector3(side * barrel_sep, 0.0, 0.0)
		var m_pos: Vector3 = (turret_mk.global_transform * loc_off) if attach_to_marker else (mount_base + ship_right * (side * barrel_sep))
		var b_dir: Vector3 = (lead_pt - m_pos).normalized()
		var b_spd_t: float = 840.0 + maxf(0.0, velocity_world.dot(b_dir)) * 0.65
		_vfx.fire_bolt(m_pos, b_dir, b_spd_t, t_col, 1.10, 0.96, faction, bolt_dmg, true, null, self, false, is_ion_turret)
		if attach_to_marker:
			_vfx.spawn_muzzle_flash(turret_mk, loc_off, t_col, clampf(_extent * 0.036, 0.42, 0.85))
		else:
			_vfx.spawn_muzzle_flash(self, to_local(m_pos), t_col, clampf(_extent * 0.036, 0.42, 0.85))
	FlightAudio.play_laser_3d(mount_base, ship_id, -9.5)

func get_ability_hud_specs() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for slot in range(ability_slots.size()):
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
			out.append({"label": "TURRET", "max_cd": 13.0, "active": _turret_overdrive_t > 0.0, "accent": Color(1.0, 0.66, 0.24), "icon_kind": "turret_overdrive"})
		elif ab == "shield_overcharge":
			out.append({"label": "SHIELD+", "max_cd": 13.5, "active": _shield_overcharge_t > 0.0, "accent": Color(0.28, 0.76, 1.0), "icon_kind": "shield_overcharge"})
		elif ab == "evade_jammer":
			out.append({"label": "JAMMER", "max_cd": 10.5, "active": _evade_jammer_t > 0.0, "accent": Color(0.86, 0.46, 1.0), "icon_kind": "evade_jammer"})
		else:
			out.append({"label": "TORPEDO", "max_cd": 8.5, "active": missile_seeking and missile_seek_slot == slot, "accent": Color(1.0, 0.56, 0.34), "icon_kind": "torp"})
	return out

func trigger_ability(slot: int) -> void:
	if slot < 0 or slot >= ability_slots.size():
		return
	var ab: String = ability_slots[slot]
	# Allow immediate manual stand-down if turret gunners are currently active
	if ab == "turret_overdrive" and _turret_overdrive_t > 0.0:
		_turret_overdrive_t = 0.0
		_rear_turret_cd = 0.0
		FlightAudio.play_sfx("sfoils", -10.5)
		hud_notice.emit("TURRET STAND DOWN", Color(0.76, 0.88, 1.0), 1.4)
		return
	if ability_cd[slot] > 0.0:
		return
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
			if ship_id == "laat":
				_turret_overdrive_t = 6.5
				_rear_turret_cd = 0.0
			add_camera_shake(0.38)
			FlightAudio.play_sfx("plasma_beam", -6.5)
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
		FlightAudio.play_sfx("ion_arc", -8.0)
		trigger_astromech_alert()
		hud_notice.emit("FORCE REFLEX ACTIVE", Color(0.58, 0.94, 1.0), 1.8)
	elif ab == "turret_overdrive":
		ability_cd[slot] = 13.0
		_turret_overdrive_t = 8.5
		_rear_turret_cd = 0.0
		add_camera_shake(0.16)
		FlightAudio.play_sfx("sfoils", -7.5)
		hud_notice.emit("TURRET GUNNERS ENGAGED", Color(1.0, 0.74, 0.28), 1.8)
	elif ab == "shield_overcharge":
		ability_cd[slot] = 13.5
		var cap_base: float = maxf(max_shield, 60.0)
		shield = minf(cap_base * 1.35, shield + cap_base * 0.60)
		_shield_overcharge_t = 6.0
		_shield_regen_delay = 0.0
		_ck_alert_col = Color(0.26, 0.86, 1.0)
		_ck_alert_flash = 0.85
		FlightAudio.play_sfx("ion_arc", -8.0)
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
		FlightAudio.play_sfx("countermeasure", -7.5)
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
	if _buzz_droids.size() > 0 or _buzz_missile_active:
		shake_off_buzz_droids("scrape")
		hud_notice.emit("BUZZ DROIDS SCRAPED OFF!", Color(0.42, 0.92, 1.0), 1.8)
	if _vfx != null:
		_vfx.spawn_explosion(global_position - n * (_extent * 0.35), 1.1, Color(1.0, 0.66, 0.24), false)
	if _wing_ripped:
		var is_wat_hit: bool = _crash_is_water or ("WATER" in notice_msg.to_upper())
		_detonate_wing_rip_crash(n, is_wat_hit)
		return
	var head_on_k: float = absf((-global_transform.basis.z).dot(n))
	var scrape_side: float = global_transform.basis.x.dot(-n)
	if absf(scrape_side) < 0.08:
		scrape_side = 1.0 if randf() > 0.5 else -1.0
	else:
		scrape_side = 1.0 if scrape_side >= 0.0 else -1.0
	_wing_rip_last_hit_side = scrape_side
	if dmg > 0.0:
		var saved_inv: float = spawn_invuln_t
		if saved_inv > 0.0 and _elapsed >= 1.2:
			spawn_invuln_t = 0.0
		var would_rip_glancing: bool = (head_on_k < 0.74 and dmg >= 16.0 and shield <= dmg * 0.4 and (hull - dmg) <= max_hull * 0.20)
		var would_die_head_on: bool = (head_on_k >= 0.76 and shield <= 0.0 and (hull - dmg) <= 0.0)
		if would_die_head_on:
			hull = 0.0
			_trigger_death()
		elif would_rip_glancing:
			shield = 0.0
			if not trigger_wing_rip(scrape_side, randf_range(3.4, 4.2)):
				apply_damage(dmg)
		else:
			apply_damage(dmg)
		if saved_inv > 0.0 and _elapsed >= 1.2 and alive:
			spawn_invuln_t = saved_inv
	if not notice_msg.is_empty() and not _wing_ripped:
		hud_notice.emit(notice_msg, Color(1.0, 0.44, 0.24), 1.8)

func set_env_cooling_bonus(mult: float) -> void:
	_env_cooling_bonus = clampf(mult, 0.5, 3.0)

func apply_cryo_slipstream(dt: float, push_dir: Vector3, boost_k: float = 1.0) -> void:
	if not alive or _vulture_walking or _in_preview:
		return
	var k: float = clampf(boost_k, 0.1, 2.0)
	var pd: Vector3 = push_dir.normalized() if push_dir.length_squared() > 0.001 else (-global_transform.basis.z)
	_vel_dir = _vel_dir.lerp(pd, 1.0 - exp(-2.8 * k * dt)).normalized()
	_cryo_slip_boost_t = maxf(_cryo_slip_boost_t, 0.28)
	_cryo_slip_spd_mul = maxf(_cryo_slip_spd_mul, 1.0 + 0.42 * k)
	boost_energy = minf(1.0, boost_energy + dt * 0.52 * k)
	boost_cooldown_t = 0.0
	weapon_heat = maxf(0.0, weapon_heat - dt * 0.90 * k)
	if overheated and weapon_heat <= 0.22:
		overheated = false
	punch_fov(clampf(dt * 14.0 * k, 0.0, 1.6))
	add_camera_shake(0.09 * k)
	if _cryo_slip_sfx_cd <= 0.0:
		_cryo_slip_sfx_cd = 1.45
		FlightAudio.play_sfx("afterburner", -13.5)

func apply_glancing_ice_scrape(hit_n: Vector3, dmg: float) -> void:
	if not alive or _vulture_walking:
		return
	var n: Vector3 = hit_n.normalized() if hit_n.length_squared() > 0.01 else Vector3.UP
	deflect_velocity_from_normal(n)
	if _collision_cd > 0.0:
		return
	_collision_cd = 0.34
	global_position += n * maxf(3.2, _extent * 0.28)
	speed = maxf(base_speed * 0.78, speed * 0.88)
	add_camera_shake(0.28)
	if _buzz_droids.size() > 0 or _buzz_missile_active:
		shake_off_buzz_droids("scrape")
		hud_notice.emit("BUZZ DROIDS SCRAPED OFF!", Color(0.42, 0.92, 1.0), 1.8)
	if _vfx != null:
		_vfx.spawn_explosion(global_position - n * (_extent * 0.30), 0.75, Color(0.42, 0.95, 1.0), false)
	FlightAudio.play_sfx("shield_hit", -11.5)
	if dmg > 0.0:
		var saved_inv: float = spawn_invuln_t
		if saved_inv > 0.0 and _elapsed >= 1.2:
			spawn_invuln_t = 0.0
		apply_damage(dmg)
		if saved_inv > 0.0 and _elapsed >= 1.2 and alive:
			spawn_invuln_t = saved_inv

func trigger_sinta_skip_slingshot(exit_dir: Vector3) -> void:
	if not alive or _vulture_walking or _in_preview:
		return
	var ed: Vector3 = exit_dir.normalized() if exit_dir.length_squared() > 0.01 else (-global_transform.basis.z)
	_sinta_slingshot_t = 1.35
	_vel_dir = _vel_dir.lerp(ed, 0.55).normalized()
	speed = maxf(speed, boost_speed * 1.38)
	boost_energy = minf(1.0, boost_energy + 0.36)
	boost_cooldown_t = 0.0
	weapon_heat = maxf(0.0, weapon_heat - 0.50)
	_break_enemy_locks_and_homing()
	punch_fov(7.5)
	add_camera_shake(0.36)
	FlightAudio.play_sfx("hyperspace_exit", -7.0)
	if _vfx != null:
		_vfx.spawn_shield_ripple(global_position + ed * 14.0, ed, maxf(24.0, _extent * 2.2), Color(0.32, 0.96, 1.0))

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
		if _dpad_look_dir != "none" and _dpad_look_override.is_empty():
			var was_rear: bool = (_dpad_look_dir == "rear")
			_dpad_look_dir = "none"
			if was_rear and cam_mode == 2 and vr_rig == null and alive:
				_sync_camera_mode_state(true)
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	else:
		# Latch currently held gamepad buttons so closing Pause/Overlays with Circle/B or Start never triggers a flight action
		var jid_u: int = _get_joy_id()
		if jid_u >= 0:
			_pad_l1_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_LEFT_SHOULDER)
			_pad_r1_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_RIGHT_SHOULDER)
			_pad_a_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_A)
			_pad_a_hold_t = 0.0
			_pad_a_hud_fired = _pad_a_prev
			_pad_y_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_Y)
			_pad_b_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_B)
			_pad_x_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_X)
			_pad_select_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_BACK)
			_pad_l3_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_LEFT_STICK)
			_pad_r3_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_RIGHT_STICK)
			_pad_dpad_up_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_DPAD_UP)
			_pad_dpad_down_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_DPAD_DOWN)
			_pad_dpad_left_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_DPAD_LEFT)
			_pad_dpad_right_prev = Input.is_joy_button_pressed(jid_u, JOY_BUTTON_DPAD_RIGHT)
			_boost_btn_prev = _pad_l3_prev or (_uses_kbm() and Input.is_key_pressed(KEY_SHIFT))
			_pad_chord_slot = -1
			_pad_chord_timer = 0.0
			_pad_chord_consumed = _pad_l1_prev or _pad_r1_prev
		else:
			_pad_a_hold_t = 0.0
			_pad_a_hud_fired = false
			_boost_btn_prev = _uses_kbm() and Input.is_key_pressed(KEY_SHIFT)
		if not _in_preview and not VRManager.vr_active and _uses_kbm() and not SquadronState.is_mobile_platform():
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func add_camera_shake(amount: float) -> void:
	if player_index == 0 and VRManager.is_vr_or_preview() and VRManager.vr_reduce_shake:
		return
	var shake_mul: float = SquadronState.get_camera_shake_mult() if SquadronState.has_method("get_camera_shake_mult") else 1.0
	var clamped: float = clampf(amount * shake_mul, 0.0, 1.0)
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
	if player_index == 0 and VRManager.is_vr_or_preview() and VRManager.vr_reduce_shake:
		return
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
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
	_cockpit_look_yaw = 0.0
	_cockpit_look_pitch = 0.0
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

func set_cockpit_free_look_preview(yaw_rad: float, pitch_rad: float) -> void:
	cam_mode = 2
	_free_orbit_active = false
	_cam_look_mode = "normal"
	_cockpit_free_look_active = true
	_cockpit_look_target_yaw = clampf(yaw_rad, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
	_cockpit_look_target_pitch = clampf(pitch_rad, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
	_cockpit_look_yaw = _cockpit_look_target_yaw
	_cockpit_look_pitch = _cockpit_look_target_pitch
	_sync_camera_mode_state(true)
	if camera != null and vr_rig == null and is_inside_tree():
		_apply_cockpit_camera_now()

func _toggle_free_orbit() -> void:
	cam_user_switched = true
	var in_desktop_ck: bool = (cam_mode == 2 and vr_rig == null and _cam_look_mode == "normal" and alive and not _free_orbit_active)
	if _cockpit_free_look_active or in_desktop_ck:
		_free_orbit_active = false
		_cockpit_free_look_active = not _cockpit_free_look_active
		aim_stick = Vector2.ZERO
		_touch_orbit_delta = Vector2.ZERO
		if _cockpit_free_look_active:
			_cockpit_look_target_yaw = clampf(_cockpit_look_yaw, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
			_cockpit_look_target_pitch = clampf(_cockpit_look_pitch, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
			FlightAudio.play_sfx("ui_switch", -11.0)
			hud_notice.emit("COCKPIT LOOK (R3 TO CENTER)", Color(0.55, 0.90, 1.0), 2.0)
		else:
			_cockpit_look_target_yaw = 0.0
			_cockpit_look_target_pitch = 0.0
			FlightAudio.play_sfx("ui_switch", -11.0)
			hud_notice.emit("COCKPIT LOOK: OFF", Color(0.55, 0.90, 1.0), 1.4)
		return
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
	_free_orbit_active = not _free_orbit_active
	if _free_orbit_active:
		_cam_look_mode = "normal"
		_free_orbit_yaw = 0.62
		_free_orbit_pitch = 0.24
	_sync_camera_mode_state(false)
	FlightAudio.play_sfx("ui_switch", -11.0)
	hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.6)

func get_dpad_look_dir() -> String:
	return _dpad_look_dir

func _capture_cam_blend_start(dur: float = 0.16) -> void:
	if camera == null or not is_inside_tree():
		return
	var inv_s := global_transform.affine_inverse()
	var loc := inv_s * camera.global_transform
	_cam_from_local_pos = loc.origin
	_cam_from_local_basis = loc.basis.orthonormalized()
	_cam_from_fov = camera.fov
	_cam_blend_t = 0.0
	_cam_blend_dur = dur

func set_dpad_look_preview(dir: String) -> void:
	var norm_d: String = dir.to_lower()
	if not (norm_d in ["none", "rear", "left", "right", "down"]):
		norm_d = "none"
	_dpad_look_override = "" if norm_d == "none" else norm_d
	var prev_d: String = _dpad_look_dir
	_dpad_look_dir = norm_d
	if (prev_d == "rear") != (_dpad_look_dir == "rear") and cam_mode == 2 and vr_rig == null and alive:
		_sync_camera_mode_state(true)
	if cam_mode == 2 and _dpad_look_dir != "rear":
		if _dpad_look_dir == "left":
			_cockpit_look_yaw = 1.72
			_cockpit_look_pitch = 0.06
		elif _dpad_look_dir == "right":
			_cockpit_look_yaw = -1.72
			_cockpit_look_pitch = 0.06
		elif _dpad_look_dir == "down":
			_cockpit_look_yaw = 0.0
			_cockpit_look_pitch = -0.78
		else:
			_cockpit_look_yaw = 0.0
			_cockpit_look_pitch = 0.0
		if camera != null and vr_rig == null and is_inside_tree():
			_apply_cockpit_camera_now()
	else:
		_orbit_local_init = false
		_cam_blend_t = 1.0

func get_camera_mode_label() -> String:
	if _free_orbit_active:
		return "FREE ORBIT"
	if _dpad_look_dir == "rear":
		return "REAR VIEW"
	if _dpad_look_dir == "left":
		return "LOOK LEFT"
	if _dpad_look_dir == "right":
		return "LOOK RIGHT"
	if _dpad_look_dir == "down":
		return "LOOK DOWN"
	if _cockpit_free_look_active:
		return "COCKPIT LOOK"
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
	return (vr_rig != null) or (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal" and _dpad_look_dir != "rear" and alive)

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
	_ck_eye_pos = sp.get("eye", Vector3(0.0, 0.02, 0.12)) as Vector3
	_desktop_cockpit.position = -_ck_eye_pos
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
		_cockpit_ext_wing_pivots = ShipCatalog.setup_wing_pivots(_desktop_cockpit_ext, ship_id, false)
		if not _cockpit_ext_wing_pivots.is_empty():
			ShipCatalog.set_wing_fold_amount(_cockpit_ext_wing_pivots, _wings_fold_t)
		if _wing_ripped:
			_apply_wing_rip_to_cockpit_ext()
	_setup_desktop_cockpit_lights()
	if _wing_ripped:
		_apply_wing_rip_to_cockpit_ext()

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
	# Tuned to EA Star Wars Squadrons moody dark cockpit contrast (zero bright white-plastic over-lit wash!)
	_ck_sun_light = SpotLight3D.new()
	_ck_sun_light.name = "CockpitSunShadowLight"
	_ck_sun_light.light_color = Color(1.0, 0.94, 0.84)
	_ck_sun_light.light_energy = 1.45 if is_eta2 else 1.80
	_ck_sun_light.light_specular = 1.35
	_ck_sun_light.spot_range = 9.5
	_ck_sun_light.spot_angle = 52.0
	_ck_sun_light.spot_attenuation = 0.28
	_ck_sun_light.spot_angle_attenuation = 0.26
	_ck_sun_light.light_cull_mask = c_mask
	_ck_sun_light.shadow_enabled = use_shadows
	_ck_sun_light.shadow_bias = 0.008
	_ck_sun_light.shadow_normal_bias = 0.026
	_ck_sun_light.shadow_blur = 1.75
	_ck_sun_light.shadow_opacity = 0.95
	_ck_sun_light.light_volumetric_fog_energy = 0.0
	_ck_sun_light.position = Vector3(1.6, 2.6, -1.8)
	add_child(_ck_sun_light)

	# Restrained sky/planet bounce light keeping deep cinematic shadow troughs inside the cockpit tub
	_ck_rim_light = OmniLight3D.new()
	_ck_rim_light.name = "CockpitSkyBounceLight"
	_ck_rim_light.light_color = _cached_sky_col
	_ck_rim_light.light_energy = 0.06 if is_eta2 else 0.095
	_ck_rim_light.light_specular = 1.25
	_ck_rim_light.omni_range = 2.8
	_ck_rim_light.light_cull_mask = c_mask
	_ck_rim_light.shadow_enabled = false
	_ck_rim_light.light_volumetric_fog_energy = 0.0
	_ck_rim_light.position = Vector3(0.0, 0.56, -0.42)
	add_child(_ck_rim_light)

	# Subtle forward canopy specular catch-light for metallic bezels without washing out dark matte consoles
	_ck_spec_light = OmniLight3D.new()
	_ck_spec_light.name = "CockpitSpecularCatchLight"
	_ck_spec_light.light_color = _cached_sky_col.lerp(Color(0.86, 0.92, 1.0), 0.45)
	_ck_spec_light.light_energy = 0.045 if is_eta2 else 0.068
	_ck_spec_light.light_specular = 1.85
	_ck_spec_light.omni_range = 2.2
	_ck_spec_light.omni_attenuation = 1.65
	_ck_spec_light.light_cull_mask = c_mask
	_ck_spec_light.shadow_enabled = false
	_ck_spec_light.light_volumetric_fog_energy = 0.0
	_ck_spec_light.position = Vector3(0.18, 0.44, -0.76)
	add_child(_ck_spec_light)

	# Tight localized instrument-console glow illuminating bezels & stick in shadow without whiteout wash
	_ck_dash_light = OmniLight3D.new()
	_ck_dash_light.light_color = dash_col
	_ck_dash_light.light_energy = 0.22 if is_eta2 else 0.30
	_ck_dash_light.light_specular = 1.20
	_ck_dash_light.omni_range = 1.35
	_ck_dash_light.omni_attenuation = 1.65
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

	# Dedicated low-health silent red cockpit warning beacon + sculpted Master-Caution brow lamp!
	_build_cockpit_warn_lamp(_ck_eye_pos, c_mask)

	# Pillar 4: Inertial Zero-G / Sunlit Floating Cockpit Dust Motes (visible in Desktop 1st-person & Stereo VR!)
	if _ck_dust_fx != null and is_instance_valid(_ck_dust_fx):
		_ck_dust_fx.queue_free()
	_ck_dust_fx = COCKPIT_DUST_SCR.new() as Node3D
	_ck_dust_fx.name = "CockpitZeroGDustFX"
	add_child(_ck_dust_fx)
	_ck_dust_fx.call("setup", _ck_eye_pos, c_mask, _ck_is_space_theater)

static func _st_add_oriented_quad(st: SurfaceTool, p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, out_hint: Vector3) -> void:
	var n_chk: Vector3 = Plane(p0, p1, p2).normal
	if n_chk.dot(out_hint) >= 0.0:
		st.add_vertex(p0); st.add_vertex(p1); st.add_vertex(p2)
		st.add_vertex(p0); st.add_vertex(p2); st.add_vertex(p3)
	else:
		st.add_vertex(p0); st.add_vertex(p2); st.add_vertex(p1)
		st.add_vertex(p0); st.add_vertex(p3); st.add_vertex(p2)

static func _build_stadium_ring_pts(rx: float, ry: float, half_flat: float, segs: int) -> Array[Vector2]:
	var pts: Array[Vector2] = []
	for i in range(segs):
		var a: float = (float(i) / float(segs)) * TAU
		var ca: float = cos(a)
		var sa: float = sin(a)
		var px: float = ca * rx + (half_flat if ca >= 0.0 else -half_flat)
		var py: float = sa * ry
		pts.append(Vector2(px, py))
	return pts

static func _build_master_caution_housing_mesh() -> ArrayMesh:
	# Multi-layered chamfered glare-shield annunciator hood & mounting cowl (32-segment stadium profile)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	var r_back: Array[Vector2] = _build_stadium_ring_pts(0.0115, 0.0108, 0.0190, segs)
	var r_mid: Array[Vector2] = _build_stadium_ring_pts(0.0110, 0.0102, 0.0182, segs)
	var r_front: Array[Vector2] = _build_stadium_ring_pts(0.0094, 0.0086, 0.0168, segs)
	var r_inner: Array[Vector2] = _build_stadium_ring_pts(0.0074, 0.0066, 0.0154, segs)
	var z_back: float = -0.022
	var z_mid: float = -0.004
	var z_front: float = 0.0025
	var z_recess: float = -0.0035
	for i in range(segs):
		var j: int = (i + 1) % segs
		var p_dir := Vector3((r_mid[i].x + r_mid[j].x) * 0.5, (r_mid[i].y + r_mid[j].y) * 0.5, 0.0).normalized()
		# Outer cowl barrel (back -> mid -> chamfered front lip)
		var b0 := Vector3(r_back[i].x, r_back[i].y, z_back)
		var b1 := Vector3(r_back[j].x, r_back[j].y, z_back)
		var m0 := Vector3(r_mid[i].x, r_mid[i].y, z_mid)
		var m1 := Vector3(r_mid[j].x, r_mid[j].y, z_mid)
		var f0 := Vector3(r_front[i].x, r_front[i].y, z_front + (0.0042 if r_front[i].y > 0.0 else 0.0))
		var f1 := Vector3(r_front[j].x, r_front[j].y, z_front + (0.0042 if r_front[j].y > 0.0 else 0.0))
		var in0 := Vector3(r_inner[i].x, r_inner[i].y, z_recess)
		var in1 := Vector3(r_inner[j].x, r_inner[j].y, z_recess)
		_st_add_oriented_quad(st, b0, b1, m1, m0, p_dir)
		_st_add_oriented_quad(st, m0, m1, f1, f0, (p_dir + Vector3(0.0, 0.0, 0.55)).normalized())
		# Recessed inner bevel leading down to ruby lens pocket
		_st_add_oriented_quad(st, f0, f1, in1, in0, (-p_dir * 0.65 + Vector3(0.0, 0.0, 0.75)).normalized())
		# Rear closure cap (strictly -Z outward normal)
		var rc := Vector3(0.0, 0.0, z_back)
		if Plane(rc, b0, b1).normal.z <= 0.0:
			st.add_vertex(rc); st.add_vertex(b0); st.add_vertex(b1)
		else:
			st.add_vertex(rc); st.add_vertex(b1); st.add_vertex(b0)
	st.generate_normals()
	return st.commit()

static func _build_master_caution_bezel_mesh() -> ArrayMesh:
	# Machined brushed-titanium inner retaining bezel collar + twin protective cage ribs (32 segments)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	var r_out: Array[Vector2] = _build_stadium_ring_pts(0.0080, 0.0072, 0.0158, segs)
	var r_in: Array[Vector2] = _build_stadium_ring_pts(0.0064, 0.0056, 0.0144, segs)
	var z_f: float = 0.0012
	var z_b: float = -0.0032
	for i in range(segs):
		var j: int = (i + 1) % segs
		var p_dir := Vector3((r_out[i].x + r_out[j].x) * 0.5, (r_out[i].y + r_out[j].y) * 0.5, 0.0).normalized()
		var o0 := Vector3(r_out[i].x, r_out[i].y, z_f)
		var o1 := Vector3(r_out[j].x, r_out[j].y, z_f)
		var i0 := Vector3(r_in[i].x, r_in[i].y, z_f + 0.0006)
		var i1 := Vector3(r_in[j].x, r_in[j].y, z_f + 0.0006)
		var ib0 := Vector3(r_in[i].x, r_in[i].y, z_b)
		var ib1 := Vector3(r_in[j].x, r_in[j].y, z_b)
		_st_add_oriented_quad(st, o0, o1, i1, i0, Vector3(0.0, 0.0, 1.0))
		_st_add_oriented_quad(st, i0, i1, ib1, ib0, -p_dir)
	st.generate_normals()
	return st.commit()

static func _build_master_caution_lens_mesh() -> ArrayMesh:
	# Sculpted convex 32-segment stadium Fresnel ruby warning lens with smooth optical ribs
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	var rings: int = 5
	var ring_pts: Array = []
	for ri in range(rings):
		var frac: float = float(ri) / float(rings - 1)
		var scale_r: float = lerpf(1.0, 0.16, frac)
		var bulge: float = sin(frac * PI * 0.5) * 0.0046
		var rib: float = sin(frac * PI * 3.0) * 0.00035
		var pts: Array[Vector2] = _build_stadium_ring_pts(0.0063 * scale_r, 0.0055 * scale_r, 0.0143 * lerpf(1.0, 0.62, frac), segs)
		var ring_3d: Array[Vector3] = []
		for p in pts:
			ring_3d.append(Vector3(p.x, p.y, -0.0022 + bulge + rib))
		ring_pts.append(ring_3d)
	for ri in range(rings - 1):
		var ra: Array = ring_pts[ri] as Array
		var rb: Array = ring_pts[ri + 1] as Array
		for i in range(segs):
			var j: int = (i + 1) % segs
			var a0: Vector3 = ra[i] as Vector3
			var a1: Vector3 = ra[j] as Vector3
			var b0: Vector3 = rb[i] as Vector3
			var b1: Vector3 = rb[j] as Vector3
			_st_add_oriented_quad(st, a0, a1, b1, b0, Vector3(0.0, 0.0, 1.0))
	var top_r: Array = ring_pts[rings - 1] as Array
	var apex := Vector3(0.0, 0.0, 0.0026)
	for i in range(segs):
		var j: int = (i + 1) % segs
		var p0: Vector3 = top_r[i] as Vector3
		var p1: Vector3 = top_r[j] as Vector3
		var n_chk: Vector3 = Plane(apex, p0, p1).normal
		if n_chk.z >= 0.0:
			st.add_vertex(apex); st.add_vertex(p0); st.add_vertex(p1)
		else:
			st.add_vertex(apex); st.add_vertex(p1); st.add_vertex(p0)
	st.generate_normals()
	return st.commit()

func _build_cockpit_warn_lamp(eye_pos: Vector3, c_mask: int) -> void:
	if _desktop_cockpit == null or not is_instance_valid(_desktop_cockpit):
		return
	var mount_pos: Vector3 = eye_pos + Vector3(0.0, -0.08, -0.38)

	_ck_low_hp_light = OmniLight3D.new()
	_ck_low_hp_light.name = "CockpitLowHullWarningLight"
	_ck_low_hp_light.light_color = Color(1.0, 0.09, 0.05)
	_ck_low_hp_light.light_energy = 0.0
	_ck_low_hp_light.light_specular = 1.45
	_ck_low_hp_light.omni_range = 2.15
	_ck_low_hp_light.omni_attenuation = 1.15
	_ck_low_hp_light.light_cull_mask = c_mask
	_ck_low_hp_light.shadow_enabled = false
	_ck_low_hp_light.light_volumetric_fog_energy = 0.0
	_ck_low_hp_light.position = mount_pos
	_desktop_cockpit.add_child(_ck_low_hp_light)

	# Keep the sculpted Master-Caution indicator hidden inside bespoke cockpits so it NEVER floats over
	# authored brow displays; the real native cockpit HUD flashes crimson while _ck_low_hp_light pulses red!
	_ck_warn_lamp_root = Node3D.new()
	_ck_warn_lamp_root.name = "CockpitMasterCautionLamp"
	_ck_warn_lamp_root.position = mount_pos
	_ck_warn_lamp_root.rotation_degrees = Vector3(16.0, 0.0, 0.0)
	_ck_warn_lamp_root.visible = false
	_desktop_cockpit.add_child(_ck_warn_lamp_root)

	var cowl_mat := StandardMaterial3D.new()
	cowl_mat.albedo_color = Color(0.08, 0.09, 0.11)
	cowl_mat.metallic = 0.85
	cowl_mat.roughness = 0.36
	cowl_mat.clearcoat_enabled = true
	cowl_mat.clearcoat = 0.18

	var bezel_mat := StandardMaterial3D.new()
	bezel_mat.albedo_color = Color(0.32, 0.35, 0.39)
	bezel_mat.metallic = 0.90
	bezel_mat.roughness = 0.26

	_ck_warn_lamp_mat = StandardMaterial3D.new()
	_ck_warn_lamp_mat.albedo_color = Color(0.22, 0.02, 0.015)
	_ck_warn_lamp_mat.metallic = 0.08
	_ck_warn_lamp_mat.roughness = 0.10
	_ck_warn_lamp_mat.clearcoat_enabled = true
	_ck_warn_lamp_mat.clearcoat = 0.94
	_ck_warn_lamp_mat.clearcoat_roughness = 0.05
	_ck_warn_lamp_mat.emission_enabled = true
	_ck_warn_lamp_mat.emission = Color(1.0, 0.10, 0.06)
	_ck_warn_lamp_mat.emission_energy_multiplier = 0.0

	var hood_mi := MeshInstance3D.new()
	hood_mi.name = "MasterCautionHood"
	hood_mi.mesh = _build_master_caution_housing_mesh()
	hood_mi.material_override = cowl_mat
	hood_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_ck_warn_lamp_root.add_child(hood_mi)

	var bezel_mi := MeshInstance3D.new()
	bezel_mi.name = "MasterCautionBezel"
	bezel_mi.mesh = _build_master_caution_bezel_mesh()
	bezel_mi.material_override = bezel_mat
	bezel_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_ck_warn_lamp_root.add_child(bezel_mi)

	_ck_warn_lamp_mesh = MeshInstance3D.new()
	_ck_warn_lamp_mesh.name = "MasterCautionLens"
	_ck_warn_lamp_mesh.mesh = _build_master_caution_lens_mesh()
	_ck_warn_lamp_mesh.material_override = _ck_warn_lamp_mat
	_ck_warn_lamp_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_ck_warn_lamp_root.add_child(_ck_warn_lamp_mesh)

	# Four machined 24-segment corner fastener collars & twin subtle wire guard dividers
	var bolt_mesh := CylinderMesh.new()
	bolt_mesh.top_radius = 0.0014
	bolt_mesh.bottom_radius = 0.0016
	bolt_mesh.height = 0.0022
	bolt_mesh.radial_segments = 24
	for bx in [-0.0235, 0.0235]:
		for by in [-0.0056, 0.0056]:
			var b_mi := MeshInstance3D.new()
			b_mi.mesh = bolt_mesh
			b_mi.position = Vector3(bx, by, 0.0022)
			b_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
			b_mi.material_override = bezel_mat
			b_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_ck_warn_lamp_root.add_child(b_mi)

	var bar_mesh := CylinderMesh.new()
	bar_mesh.top_radius = 0.00075
	bar_mesh.bottom_radius = 0.00075
	bar_mesh.height = 0.0124
	bar_mesh.radial_segments = 24
	for gx in [-0.0072, 0.0072]:
		var g_mi := MeshInstance3D.new()
		g_mi.mesh = bar_mesh
		g_mi.position = Vector3(gx, 0.0, 0.0028)
		g_mi.material_override = cowl_mat
		g_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_ck_warn_lamp_root.add_child(g_mi)

	_set_visual_layers(_ck_warn_lamp_root, c_mask)

func _update_cockpit_low_hp_warning(delta: float, show_ck_l: bool) -> void:
	# Strictly visual silent low-health crimson warning beacon (ZERO audio!)
	var hull_frac: float = clampf(hull / maxf(1.0, max_hull), 0.0, 1.0)
	var low_hp: bool = alive and (hull_frac <= COCKPIT_LOW_HP_THRESHOLD or _wing_ripped)
	if low_hp:
		var sev: float = 1.0 if _wing_ripped else clampf((COCKPIT_LOW_HP_THRESHOLD - hull_frac) / 0.20, 0.0, 1.0)
		var hz: float = 4.6 if _wing_ripped else lerpf(1.6, 3.2, sev)
		_ck_low_hp_phase = fmod(_ck_low_hp_phase + delta * hz * TAU, TAU)
		var pulse: float = pow(0.5 + 0.5 * sin(_ck_low_hp_phase), lerpf(1.55, 2.20, sev))
		if _ck_low_hp_light != null and is_instance_valid(_ck_low_hp_light):
			_ck_low_hp_light.visible = show_ck_l
			_ck_low_hp_light.light_color = Color(1.0, 0.10, 0.06)
			_ck_low_hp_light.light_energy = lerpf(0.14, lerpf(2.40, 4.40, sev), pulse) if show_ck_l else 0.0
		if _ck_warn_lamp_mat != null:
			_ck_warn_lamp_mat.albedo_color = Color(0.24, 0.02, 0.015).lerp(Color(1.0, 0.16, 0.10), pulse * 0.88)
			_ck_warn_lamp_mat.emission = Color(1.0, 0.10, 0.06)
			_ck_warn_lamp_mat.emission_energy_multiplier = lerpf(0.35, lerpf(5.0, 8.6, sev), pulse)
	else:
		_ck_low_hp_phase = 0.0
		if _ck_low_hp_light != null and is_instance_valid(_ck_low_hp_light):
			_ck_low_hp_light.visible = show_ck_l
			_ck_low_hp_light.light_energy = 0.0
		if _ck_warn_lamp_mat != null:
			_ck_warn_lamp_mat.albedo_color = Color(0.22, 0.02, 0.015)
			_ck_warn_lamp_mat.emission_energy_multiplier = 0.0

func set_crash_fx(cfx: StarshipCrashFX, in_space: bool, floor_y: float, is_water: bool) -> void:
	_crash_fx = cfx
	_crash_in_space = in_space
	_crash_floor_y = floor_y
	_crash_is_water = is_water

func set_cockpit_fire_preview(col: Color) -> void:
	cam_mode = 2
	_free_orbit_active = false
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
	_cockpit_look_yaw = 0.0
	_cockpit_look_pitch = 0.0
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
	var vr_flash_mul: float = 1.0
	if player_index == 0 and VRManager.is_vr_or_preview() and VRManager.vr_reduce_flashes:
		vr_flash_mul = 0.28
	var eff_rain: float = clampf(maxf(_ck_rain_blend, _ck_melt_rain), 0.0, 1.0)
	var eff_rain_spd: float = clampf((speed - 22.0) / 145.0, 0.0, 1.25) + (0.28 if boost_t > 0.0 else 0.0)
	var shd_frac: float = clampf(shield / maxf(1.0, max_shield), 0.0, 1.0) if max_shield > 0.5 else 0.0
	var eff_ion_t: float = clampf(_ion_stun_t / 0.45, 0.0, 1.0) * vr_flash_mul
	if _ck_fx_preview_locked and _ck_ion_preview_t > 0.0:
		eff_ion_t = clampf(_ck_ion_preview_t, 0.0, 1.0) * vr_flash_mul
	var eff_shd_w_int: float = _ck_shd_wave_int * vr_flash_mul
	var eff_lflash: float = _ck_lightning_flash * vr_flash_mul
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
				sm.set_shader_parameter("ck_rain", eff_rain)
				sm.set_shader_parameter("ck_rain_speed", eff_rain_spd)
				sm.set_shader_parameter("ck_rain_flow", _ck_rain_flow)
				sm.set_shader_parameter("ck_rain_rad", _ck_rain_rad)
				sm.set_shader_parameter("ck_rain_g", _ck_rain_g)
				sm.set_shader_parameter("ck_rain_roll", _ck_rain_roll_s)
				sm.set_shader_parameter("ck_prograde", _ck_prograde_s)
				sm.set_shader_parameter("ck_lightning", eff_lflash)
				sm.set_shader_parameter("ck_shield_frac", shd_frac)
				sm.set_shader_parameter("ck_rain_steam", _ck_rain_steam)
				sm.set_shader_parameter("ck_laser_glint_col", _ck_laser_glint_col)
				sm.set_shader_parameter("ck_laser_glint_int", _ck_laser_glint_int * vr_flash_mul)
				sm.set_shader_parameter("ck_frost", _ck_frost_blend)
				sm.set_shader_parameter("ck_shd_wave_t", _ck_shd_wave_t)
				sm.set_shader_parameter("ck_shd_wave_int", eff_shd_w_int)
				sm.set_shader_parameter("ck_shd_wave_pos", _ck_shd_wave_pos)
				sm.set_shader_parameter("ck_shd_wave_col", _ck_shd_wave_col)
				sm.set_shader_parameter("ck_ion_t", eff_ion_t)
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
		fallback_mat.set_shader_parameter("ck_rain", eff_rain)
		fallback_mat.set_shader_parameter("ck_rain_speed", eff_rain_spd)
		fallback_mat.set_shader_parameter("ck_rain_flow", _ck_rain_flow)
		fallback_mat.set_shader_parameter("ck_rain_rad", _ck_rain_rad)
		fallback_mat.set_shader_parameter("ck_rain_g", _ck_rain_g)
		fallback_mat.set_shader_parameter("ck_rain_roll", _ck_rain_roll_s)
		fallback_mat.set_shader_parameter("ck_prograde", _ck_prograde_s)
		fallback_mat.set_shader_parameter("ck_lightning", eff_lflash)
		fallback_mat.set_shader_parameter("ck_shield_frac", shd_frac)
		fallback_mat.set_shader_parameter("ck_rain_steam", _ck_rain_steam)
		fallback_mat.set_shader_parameter("ck_laser_glint_col", _ck_laser_glint_col)
		fallback_mat.set_shader_parameter("ck_laser_glint_int", _ck_laser_glint_int * vr_flash_mul)
		fallback_mat.set_shader_parameter("ck_frost", _ck_frost_blend)
		fallback_mat.set_shader_parameter("ck_shd_wave_t", _ck_shd_wave_t)
		fallback_mat.set_shader_parameter("ck_shd_wave_int", eff_shd_w_int)
		fallback_mat.set_shader_parameter("ck_shd_wave_pos", _ck_shd_wave_pos)
		fallback_mat.set_shader_parameter("ck_shd_wave_col", _ck_shd_wave_col)
		fallback_mat.set_shader_parameter("ck_ion_t", eff_ion_t)

const COCKPIT_BASE_FOV: float = 66.0
const COCKPIT_BOOST_FOV: float = 73.0
const COCKPIT_GLASS_FORWARD_Z: float = -0.095
const COCKPIT_GLASS_LIFT_Y: float = 0.012
const COCKPIT_LOOK_MAX_YAW: float = 2.23402144    # 128 deg
const COCKPIT_LOOK_MIN_PITCH: float = -0.90757121 # -52 deg
const COCKPIT_LOOK_MAX_PITCH: float = 1.18682389  # +68 deg
const COCKPIT_LOW_HP_THRESHOLD: float = 0.35

func _apply_cockpit_camera_now() -> void:
	if camera == null:
		return
	var ck_rumble: float = _shake_smooth * _shake_smooth
	var ck_shk_x: float = clampf(_hit_spring_pos.x * 0.020 + ck_rumble * 0.0045 * sin(_shake_time), -0.026, 0.026)
	var ck_shk_y: float = clampf(_hit_spring_pos.y * 0.016 + ck_rumble * 0.0038 * cos(_shake_time * 0.87 + 0.5), -0.020, 0.020)
	var ck_shk_z: float = clampf(_hit_spring_pos.z * 0.015, -0.016, 0.022)
	var ck_shk_roll: float = clampf(_hit_roll_pos * 0.32 + ck_rumble * 0.006 * sin(_shake_time * 0.74), -0.020, 0.020)
	var look_yaw: float = _cockpit_look_yaw
	var look_pitch: float = _cockpit_look_pitch
	var look_yaw_norm: float = clampf(look_yaw / COCKPIT_LOOK_MAX_YAW, -1.0, 1.0)
	var look_pitch_norm: float = clampf(look_pitch / COCKPIT_LOOK_MAX_PITCH, -1.0, 1.0)
	# Subtle natural head-offset parallax (+-0.04m) so turning reveals side consoles, canopy rails, wings & headrest
	var head_off_x: float = clampf(-sin(look_yaw) * 0.040, -0.040, 0.040)
	var head_off_y: float = clampf(sin(look_pitch) * 0.022 + absf(look_yaw_norm) * 0.010, -0.032, 0.036)
	var head_off_z: float = clampf(-absf(look_yaw_norm) * 0.026 - maxf(0.0, -look_pitch_norm) * 0.014, -0.040, 0.040)
	var sway_scale: float = 0.35 if (_cockpit_free_look_active or _dpad_look_dir != "none") else 1.0
	var ck_off := Vector3(
		_cockpit_sway_x * 0.25 * sway_scale + head_off_x + ck_shk_x,
		COCKPIT_GLASS_LIFT_Y + _cockpit_sway_y * 0.25 * sway_scale + head_off_y + ck_shk_y,
		COCKPIT_GLASS_FORWARD_Z + _recoil * 0.05 + head_off_z + ck_shk_z
	)
	var ck_basis := Basis.from_euler(Vector3(
		look_pitch + _cockpit_sway_y * sway_scale + ck_shk_y * 0.55,
		look_yaw + _cockpit_sway_x * sway_scale - ck_shk_x * 0.45,
		_cockpit_sway_roll * sway_scale + ck_shk_roll
	))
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
	var use_ck: bool = (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal" and _dpad_look_dir != "rear" and alive)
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
		_cockpit_free_look_active = false
		_cockpit_look_target_yaw = 0.0
		_cockpit_look_target_pitch = 0.0
		_cockpit_look_yaw = 0.0
		_cockpit_look_pitch = 0.0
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
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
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
		_cockpit_free_look_active = false
		_cockpit_look_target_yaw = 0.0
		_cockpit_look_target_pitch = 0.0
		_cam_look_mode = "normal"
	else:
		_cockpit_free_look_active = false
		_cockpit_look_target_yaw = 0.0
		_cockpit_look_target_pitch = 0.0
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

var _ck_ion_preview_t: float = 0.0

func set_cockpit_weather_state(rain_target: float, frost_target: float, lightning_flash: float, is_space_theater: bool, laser_glint_col: Color = Color(1.0, 0.24, 0.18), laser_glint_int: float = 0.0) -> void:
	if _ck_fx_preview_locked:
		return
	_ck_rain_target = clampf(rain_target, 0.0, 1.0)
	_ck_frost_target = clampf(frost_target, 0.0, 1.0)
	_ck_lightning_flash = clampf(lightning_flash, 0.0, 1.0)
	_ck_is_space_theater = is_space_theater
	if laser_glint_int > _ck_laser_glint_int:
		_ck_laser_glint_col = laser_glint_col
		_ck_laser_glint_int = clampf(laser_glint_int, 0.0, 1.2)

func trigger_cockpit_rain_steam(amount: float = 0.72) -> void:
	if _ck_rain_blend > 0.12 or _ck_melt_rain > 0.12 or _ck_rain_target > 0.12:
		_ck_rain_steam = clampf(maxf(_ck_rain_steam, amount), 0.0, 1.0)

func trigger_cockpit_shield_wave(hit_world_pos: Vector3, shield_soaked: bool) -> void:
	var origin_2d := Vector2(randf_range(-0.48, 0.48), randf_range(-0.22, 0.36))
	if hit_world_pos != Vector3.ZERO:
		var loc: Vector3 = global_transform.basis.orthonormalized().inverse() * (hit_world_pos - global_position)
		var denom: float = maxf(0.35, absf(loc.z) + 0.35)
		origin_2d = Vector2(clampf(loc.x / denom, -0.82, 0.82), clampf(loc.y / denom, -0.52, 0.58))
		if _ck_dust_fx != null and is_instance_valid(_ck_dust_fx):
			_ck_dust_fx.call("apply_hit_impulse", -loc.normalized(), 0.75)
	_ck_shd_wave_pos = origin_2d
	_ck_shd_wave_t = 0.01
	_ck_shd_wave_int = 1.0 if shield_soaked else 0.92
	_ck_shd_wave_col = Color(0.26, 0.88, 1.0) if shield_soaked else Color(1.0, 0.36, 0.10)

func trigger_cockpit_fx_preview(rain: float, frost: float, shd_wave_t: float, shd_wave_pos: Vector2, ion_t: float, lightning: float = 0.0, shd_col: Color = Color(0.26, 0.88, 1.0)) -> void:
	_ck_fx_preview_locked = true
	_ck_rain_blend = clampf(rain, 0.0, 1.0)
	_ck_rain_target = _ck_rain_blend
	_ck_frost_blend = clampf(frost, 0.0, 1.0)
	_ck_frost_target = _ck_frost_blend
	_ck_lightning_flash = clampf(lightning, 0.0, 1.0)
	_ck_shd_wave_t = clampf(shd_wave_t, 0.0, 1.0)
	_ck_shd_wave_pos = shd_wave_pos
	_ck_shd_wave_col = shd_col
	_ck_shd_wave_int = 1.0 if (shd_wave_t > 0.005 and shd_wave_t < 0.995) else 0.0
	_ck_ion_preview_t = clampf(ion_t, 0.0, 1.0)
	_ck_rain_g = Vector2(0.45, -0.18)
	_ck_prograde_s = Vector2(-0.24, 0.08)
	_ck_rain_flow = Vector2(-0.62, -0.85)
	_ck_rain_rad = 1.45
	if _desktop_cockpit != null:
		_sync_curved_cockpit_glass(_desktop_cockpit)
	if vr_rig != null and is_instance_valid(vr_rig):
		var vr_ck := vr_rig.get_node_or_null("VrCockpitModel") as Node3D
		if vr_ck != null:
			_sync_curved_cockpit_glass(vr_ck)

func get_cockpit_fx_state() -> Dictionary:
	return {
		"rain": maxf(_ck_rain_blend, _ck_melt_rain),
		"melt_rain": _ck_melt_rain,
		"frost": _ck_frost_blend,
		"prograde": _ck_prograde_s,
		"shd_wave_t": _ck_shd_wave_t,
		"shd_wave_int": _ck_shd_wave_int,
		"shd_wave_pos": _ck_shd_wave_pos,
		"ion_t": clampf(_ion_stun_t / 0.45, 0.0, 1.0),
		"ion_interior_active": (_ck_ion_interior_halo != null and is_instance_valid(_ck_ion_interior_halo)),
		"dust_count": int(_ck_dust_fx.call("get_mote_count")) if (_ck_dust_fx != null and is_instance_valid(_ck_dust_fx)) else 0,
	}

func _update_cockpit_aaa_fx(delta: float, show_ck: bool) -> void:
	var dt: float = minf(maxf(delta, 0.0), 0.05)
	if not _ck_fx_preview_locked:
		var r_rate: float = 3.2 if _ck_rain_target > _ck_rain_blend else 1.8
		_ck_rain_blend = lerpf(_ck_rain_blend, _ck_rain_target, 1.0 - exp(-r_rate * dt))
		if _ck_rain_blend < 0.004 and _ck_rain_target <= 0.001:
			_ck_rain_blend = 0.0

		var s_k: float = 1.0 - exp(-8.0 * dt)
		_ck_rain_g.x = lerpf(_ck_rain_g.x, clampf(_last_yaw_cmd, -1.0, 1.0), s_k)
		_ck_rain_g.y = lerpf(_ck_rain_g.y, clampf(_last_pitch_cmd, -1.0, 1.0), s_k)
		_ck_rain_roll_s = lerpf(_ck_rain_roll_s, clampf(_last_roll_in, -1.0, 1.0), s_k)

		# True 3D aerodynamic prograde stagnation point (shifts strongly sideways during Boost-Drift!)
		var loc_v: Vector3 = global_transform.basis.orthonormalized().inverse() * _vel_dir
		var vz: float = maxf(0.35, -loc_v.z)
		var prog_tgt := Vector2(clampf(loc_v.x / vz, -0.68, 0.68), clampf(loc_v.y / vz, -0.48, 0.48))
		_ck_prograde_s = _ck_prograde_s.lerp(prog_tgt, 1.0 - exp(-6.5 * dt))

		var spd_f: float = clampf((speed - 22.0) / 145.0, 0.0, 1.25) + (0.28 if boost_t > 0.0 else 0.0)
		_ck_rain_rad += dt * (0.26 + spd_f * 1.48)
		_ck_rain_flow.x += (-_ck_rain_g.x * 1.38 - _ck_prograde_s.x * 0.95 - _ck_rain_roll_s * 0.48) * dt * (0.55 + minf(spd_f, 1.25) * 0.72)
		_ck_rain_flow.y += (-0.28 * (1.0 - minf(spd_f, 1.0) * 0.58) - _ck_rain_g.y * 1.18 - _ck_prograde_s.y * 0.72) * dt

		if _ck_rain_steam > 0.0:
			_ck_rain_steam = maxf(0.0, _ck_rain_steam - dt * 0.68)
		if _ck_laser_glint_int > 0.0:
			_ck_laser_glint_int = maxf(0.0, _ck_laser_glint_int - dt * 2.8)

		# Pillar 2: Dynamic Crystalline Frost growth on cold worlds + live melt-to-water on Boost / Heat!
		var heat_melt: float = 0.0
		if boost_t > 0.0:
			heat_melt += 0.46
		if weapon_heat > 0.42:
			heat_melt += (weapon_heat - 0.42) * 0.55
		if _atmo_reentry > 0.05:
			heat_melt += _atmo_reentry * 1.2
		if heat_melt > 0.01 and _ck_frost_blend > 0.01:
			var prev_fr: float = _ck_frost_blend
			_ck_frost_blend = maxf(0.0, _ck_frost_blend - dt * heat_melt)
			var melted: float = maxf(0.0, prev_fr - _ck_frost_blend)
			_ck_melt_rain = clampf(_ck_melt_rain + melted * 2.6, 0.0, 0.72)
		else:
			var speed_chill: float = lerpf(1.18, 0.62, clampf((speed - 35.0) / 170.0, 0.0, 1.0))
			var fr_tgt: float = clampf(_ck_frost_target * speed_chill, 0.0, 0.96)
			var fr_rate: float = 0.22 if fr_tgt > _ck_frost_blend else 0.55
			_ck_frost_blend = lerpf(_ck_frost_blend, fr_tgt, 1.0 - exp(-fr_rate * dt))
			if _ck_frost_blend < 0.004 and fr_tgt <= 0.001:
				_ck_frost_blend = 0.0
		if _ck_melt_rain > 0.0:
			_ck_melt_rain = maxf(0.0, _ck_melt_rain - dt * 0.24)

		# Pillar 3: Advance directional 3D deflector shield impact shockwave
		if _ck_shd_wave_int > 0.002:
			_ck_shd_wave_t += dt / 0.54
			if _ck_shd_wave_t >= 1.0:
				_ck_shd_wave_t = 1.0
				_ck_shd_wave_int = 0.0

	# Pillar 4: Update Zero-G / Cabin Floating Dust Motes in both Desktop 1st-Person and 6DOF VR
	var show_dust: bool = show_ck or (vr_rig != null and is_instance_valid(vr_rig))
	if _ck_dust_fx != null and is_instance_valid(_ck_dust_fx):
		_ck_dust_fx.visible = show_dust
		if show_dust:
			var accel_kick: float = clampf((speed - _ck_prev_speed) / maxf(0.016, dt) * 0.012, -1.5, 1.8) + (0.45 if boost_t > 0.0 else 0.0)
			var sun_c := _cached_sun_light.light_color if (_cached_sun_light != null and is_instance_valid(_cached_sun_light)) else Color(1.0, 0.95, 0.86)
			var d_col := _ck_dash_light.light_color if (_ck_dash_light != null and is_instance_valid(_ck_dash_light)) else Color(0.42, 0.82, 1.0)
			var eye_c := vr_rig.get_effective_eye_pos() if (vr_rig != null and is_instance_valid(vr_rig)) else _ck_eye_pos
			var eff_ion_d: float = clampf(_ion_stun_t / 0.45, 0.0, 1.0)
			_ck_dust_fx.call("update_dust", dt, _ang_vel, accel_kick, sun_c, d_col, _ck_muzzle_col, _ck_muzzle_flash, eff_ion_d, eye_c, _ck_is_space_theater)
	_ck_prev_speed = speed

func apply_hit(dmg: float, _from_player: bool = false) -> void:
	_pending_hit_world_pos = Vector3.ZERO
	apply_damage(dmg)

func apply_hit_at(dmg: float, _from_player: bool = false, hit_pos: Vector3 = Vector3.ZERO, _hit_normal: Vector3 = Vector3.UP) -> void:
	_pending_hit_world_pos = hit_pos
	if hit_pos != Vector3.ZERO:
		var rel_x: float = (hit_pos - global_position).dot(global_transform.basis.x)
		if absf(rel_x) > 0.25:
			_wing_rip_last_hit_side = 1.0 if rel_x >= 0.0 else -1.0
	apply_damage(dmg)
	_pending_hit_world_pos = Vector3.ZERO

func is_wing_ripped() -> bool:
	return alive and _wing_ripped

func get_wing_rip_side() -> float:
	return _wing_rip_side

func get_wing_rip_fraction() -> float:
	return clampf(_wing_rip_t / maxf(0.1, _wing_rip_dur), 0.0, 1.0) if _wing_ripped else 0.0

func get_wing_rip_remaining() -> float:
	return maxf(0.0, _wing_rip_dur - _wing_rip_t) if _wing_ripped else 0.0

func _is_droid_ship() -> bool:
	return StarshipCrashFX.get_crash_archetype(ship_id) == "droid"

func _build_cockpit_ion_interior_fx(layer_mask: int) -> Node3D:
	# Razor-fine cockpit-scale electric cyan EMP spark filaments strictly along lower left/right glare-shield & side struts!
	# Keeps center gunsight & MFD gauges 100% readable (zero giant exterior triangles in pilot's face!).
	var root := Node3D.new()
	root.name = "CockpitIonInteriorFX"
	root.position = _ck_eye_pos

	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.albedo_color = Color(0.56, 0.94, 1.0, 0.92)
	mat.emission_enabled = true
	mat.emission = Color(0.32, 0.88, 1.0)
	mat.emission_energy_multiplier = 3.8

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rng := RandomNumberGenerator.new()
	rng.seed = 990277
	# 6 delicate hairline arcs jumping along outer left/right console rails & side canopy arches
	var endpoints: Array = [
		[Vector3(-0.34, -0.22, -0.58), Vector3(-0.46, -0.02, -0.64)],
		[Vector3( 0.34, -0.22, -0.58), Vector3( 0.46, -0.02, -0.64)],
		[Vector3(-0.42,  0.04, -0.56), Vector3(-0.28,  0.28, -0.66)],
		[Vector3( 0.42,  0.04, -0.56), Vector3( 0.28,  0.28, -0.66)],
		[Vector3(-0.26, -0.25, -0.52), Vector3(-0.10, -0.23, -0.56)],
		[Vector3( 0.26, -0.25, -0.52), Vector3( 0.10, -0.23, -0.56)],
	]
	for pair in endpoints:
		var a: Vector3 = pair[0] as Vector3
		var b: Vector3 = pair[1] as Vector3
		var segs: int = 8
		var prev_p: Vector3 = a
		for s in range(1, segs + 1):
			var t: float = float(s) / float(segs)
			var cur_p: Vector3 = a.lerp(b, t)
			if s < segs:
				var env_j: float = sin(t * PI)
				cur_p += Vector3(rng.randf_range(-0.026, 0.026), rng.randf_range(-0.026, 0.026), rng.randf_range(-0.016, 0.016)) * env_j
			var seg_d: Vector3 = (cur_p - prev_p).normalized()
			var side_v: Vector3 = seg_d.cross(Vector3.FORWARD).normalized()
			if side_v.length_squared() < 0.01:
				side_v = seg_d.cross(Vector3.UP).normalized()
			var up_v: Vector3 = seg_d.cross(side_v).normalized()
			var hw: float = 0.0028
			for axis in [side_v, up_v]:
				var off: Vector3 = (axis as Vector3) * hw
				st.add_vertex(prev_p - off); st.add_vertex(prev_p + off); st.add_vertex(cur_p + off)
				st.add_vertex(prev_p - off); st.add_vertex(cur_p + off); st.add_vertex(cur_p - off)
			prev_p = cur_p

	var arc_mi := MeshInstance3D.new()
	arc_mi.name = "CockpitHairlineIonArcs"
	arc_mi.mesh = st.commit()
	arc_mi.material_override = mat
	arc_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_mi.layers = layer_mask
	root.add_child(arc_mi)

	var ol := OmniLight3D.new()
	ol.name = "CockpitIonFlickerLight"
	ol.light_color = Color(0.28, 0.88, 1.0)
	ol.light_energy = 1.6
	ol.omni_range = 2.6
	ol.shadow_enabled = false
	ol.light_volumetric_fog_energy = 0.0
	ol.light_cull_mask = layer_mask
	ol.position = Vector3(0.0, -0.06, -0.45)
	root.add_child(ol)

	root.set_meta("arc_mi", arc_mi)
	root.set_meta("ion_light", ol)
	return root

func _update_cockpit_ion_interior_fx(fx: Node3D, t_rem: float) -> void:
	if fx == null or not is_instance_valid(fx):
		return
	var env: float = clampf(t_rem / 0.35, 0.0, 1.0)
	var vr_mul: float = 0.28 if (player_index == 0 and VRManager.is_vr_or_preview() and VRManager.vr_reduce_flashes) else 1.0
	var arc_mi := fx.get_meta("arc_mi") as MeshInstance3D if fx.has_meta("arc_mi") else null
	if arc_mi != null and is_instance_valid(arc_mi):
		var flick: float = 0.65 + 0.35 * absf(sin(t_rem * 46.0))
		arc_mi.visible = (sin(t_rem * 58.0) > -0.55)
		arc_mi.scale = Vector3(1.0 + 0.05 * sin(t_rem * 37.0), 1.0 + 0.05 * cos(t_rem * 41.0), 1.0) * env
		var am := arc_mi.material_override as StandardMaterial3D
		if am != null:
			am.emission_energy_multiplier = 3.8 * flick * vr_mul
	var ol := fx.get_meta("ion_light") as OmniLight3D if fx.has_meta("ion_light") else null
	if ol != null and is_instance_valid(ol):
		ol.light_energy = (0.8 + 1.4 * absf(sin(t_rem * 48.0))) * env * vr_mul

func _clear_ion_arc_halo() -> void:
	if _ion_arc_halo != null and is_instance_valid(_ion_arc_halo):
		if _ion_arc_halo.get_parent() != null:
			_ion_arc_halo.get_parent().remove_child(_ion_arc_halo)
		_ion_arc_halo.queue_free()
	_ion_arc_halo = null
	if _ck_ion_interior_halo != null and is_instance_valid(_ck_ion_interior_halo):
		if _ck_ion_interior_halo.get_parent() != null:
			_ck_ion_interior_halo.get_parent().remove_child(_ck_ion_interior_halo)
		_ck_ion_interior_halo.queue_free()
	_ck_ion_interior_halo = null

func _clear_wing_rip_state() -> void:
	if not _wing_rip_data.is_empty():
		WingShearFX.restore_model(_wing_rip_data)
		_wing_rip_data = {}
	if not _wing_rip_ck_data.is_empty():
		WingShearFX.restore_model(_wing_rip_ck_data)
		_wing_rip_ck_data = {}
	if _wing_rip_stump != null and is_instance_valid(_wing_rip_stump):
		if _wing_rip_stump.get_parent() != null:
			_wing_rip_stump.get_parent().remove_child(_wing_rip_stump)
		_wing_rip_stump.queue_free()
	_wing_rip_stump = null
	if _wing_rip_ck_stump != null and is_instance_valid(_wing_rip_ck_stump):
		if _wing_rip_ck_stump.get_parent() != null:
			_wing_rip_ck_stump.get_parent().remove_child(_wing_rip_ck_stump)
		_wing_rip_ck_stump.queue_free()
	_wing_rip_ck_stump = null
	_wing_ripped = false
	_wing_rip_t = 0.0
	_wing_rip_damage_accum = 0.0
	_wing_rip_disabled_cannons.clear()

func _apply_wing_rip_to_cockpit_ext() -> void:
	if not _wing_ripped:
		return
	if _wing_rip_ck_stump != null and is_instance_valid(_wing_rip_ck_stump):
		return
	if _desktop_cockpit_ext != null and is_instance_valid(_desktop_cockpit_ext):
		_wing_rip_ck_data = WingShearFX.detach_real_wing(_desktop_cockpit_ext, _cockpit_ext_wing_pivots, ship_id, _wing_rip_side, _extent, [], false)
		var root_loc: Vector3 = _wing_rip_ck_data.get("root_local", Vector3(_wing_rip_side * _extent * 0.20, 0.0, 0.0)) as Vector3
		var stump_sc: float = float(_wing_rip_ck_data.get("stump_scale", clampf(_extent * 0.11, 0.50, 1.8)))
		_wing_rip_ck_stump = WingShearFX.build_torn_wing_stump(_wing_rip_side, stump_sc, _is_droid_ship(), true, _cockpit_ext_layer())
		_wing_rip_ck_stump.position = root_loc
		_desktop_cockpit_ext.add_child(_wing_rip_ck_stump)
	elif _desktop_cockpit != null and is_instance_valid(_desktop_cockpit):
		# Self-contained cockpit GLBs (X-Wing, TIE, A-Wing, Y-Wing, Eta-2): hide any built-in wing meshes on ripped side & mount burning stump right outside side glass!
		var hidden_ck: Array[Node3D] = []
		var stk: Array[Node] = [_desktop_cockpit]
		var found_wing_loc := Vector3.ZERO
		var found_wing: bool = false
		while not stk.is_empty():
			var cur: Node = stk.pop_back()
			if cur == null or cur == _diegetic_hud:
				continue
			if cur is Node3D and cur != _desktop_cockpit:
				var nl: String = String(cur.name).to_lower()
				if ("wing" in nl or "foil" in nl or "pylon" in nl or "nacelle" in nl) and not ("cockpit" in nl) and not ("canopy" in nl) and not ("hull" in nl):
					var wb_d: Dictionary = WingShearFX._calc_aabb_in_root(cur, _desktop_cockpit)
					if bool(wb_d.get("valid", false)):
						var wb: AABB = wb_d["aabb"]
						if wb.get_center().x * _wing_rip_side > 0.45:
							(cur as Node3D).visible = false
							hidden_ck.append(cur as Node3D)
							if not found_wing:
								found_wing_loc = Vector3(_wing_rip_side * maxf(1.15, absf(wb.position.x if _wing_rip_side > 0.0 else wb.end.x)), clampf(wb.get_center().y, -0.35, 0.25), clampf(wb.get_center().z, -1.6, 0.35))
								found_wing = true
							continue
			for ch in cur.get_children():
				stk.append(ch)
		_wing_rip_ck_data = {"hidden_nodes": hidden_ck, "sliced_meshes": []}
		_wing_rip_ck_stump = WingShearFX.build_torn_wing_stump(_wing_rip_side, 0.34, _is_droid_ship(), true, _cockpit_layer())
		_wing_rip_ck_stump.position = found_wing_loc if found_wing else Vector3(_wing_rip_side * 0.90, -0.22, -0.78)
		_desktop_cockpit.add_child(_wing_rip_ck_stump)

func trigger_wing_rip(side: float = 0.0, dur: float = 3.85) -> bool:
	if not alive or _wing_ripped or _vulture_walking or _model == null or not is_instance_valid(_model):
		return false
	var s_dir: float = side
	if absf(s_dir) < 0.05:
		if absf(_wing_rip_last_hit_side) > 0.05:
			s_dir = _wing_rip_last_hit_side
		else:
			s_dir = 1.0 if randf() > 0.5 else -1.0
	else:
		s_dir = 1.0 if s_dir >= 0.0 else -1.0

	var rip_res: Dictionary = WingShearFX.detach_real_wing(_model, _wing_pivots, ship_id, s_dir, _extent, _cannon_markers, true)
	if not bool(rip_res.get("ok", false)):
		return false

	_wing_ripped = true
	_wing_rip_side = s_dir
	_wing_rip_t = 0.0
	_wing_rip_dur = clampf(dur, 2.2, 5.5)
	_wing_rip_data = rip_res
	_wing_rip_disabled_cannons.clear()
	for ci_any in (rip_res.get("disabled_cannons", []) as Array):
		_wing_rip_disabled_cannons.append(int(ci_any))
	_wing_rip_smoke_cd = 0.02
	_wing_rip_blast_cd = randf_range(0.60, 0.90)
	_wing_rip_damage_accum = 0.0

	# Pin hull at critical surviving threshold while player fights the dying ship
	hull = clampf(max_hull * 0.05, 1.0, 8.0)
	shield = 0.0
	boost_active = false
	boost_t = 0.0
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	if _cloak_active:
		_end_cloak(false, false)
	_sync_hull_damage_visual(true)

	# Mount sculpted torn structural bulkhead stump on exterior model
	var root_loc: Vector3 = rip_res.get("root_local", Vector3(s_dir * _extent * 0.22, 0.0, _extent * 0.04)) as Vector3
	var stump_sc: float = float(rip_res.get("stump_scale", clampf(_extent * 0.12, 0.55, 1.8)))
	var is_dr: bool = _is_droid_ship()
	_wing_rip_stump = WingShearFX.build_torn_wing_stump(s_dir, stump_sc, is_dr, false, _ext_layer())
	_wing_rip_stump.position = root_loc
	_model.add_child(_wing_rip_stump)

	# Mirror exact wing tear & blazing stump onto 3D cockpit exterior/canopy!
	if _desktop_cockpit != null and is_instance_valid(_desktop_cockpit):
		_apply_wing_rip_to_cockpit_ext()

	# Launch detached real wing mesh(es) tumbling dramatically past the ship/camera
	var model_wxf: Transform3D = _model.global_transform
	var det_list: Array = rip_res.get("detached_pieces", []) as Array
	for pi_idx in range(det_list.size()):
		var pd: Dictionary = det_list[pi_idx] as Dictionary
		var pn: Node3D = pd.get("node", null) as Node3D
		if pn == null:
			continue
		var lxf: Transform3D = pd.get("local_xf", Transform3D.IDENTITY) as Transform3D
		var vb_loc: Vector3 = pd.get("vel_bias", Vector3(s_dir * 20.0, 9.0, 16.0)) as Vector3
		var aabb_sz: Vector3 = pd.get("aabb_size", Vector3.ONE * (_extent * 0.35)) as Vector3
		var p_wxf: Transform3D = model_wxf * lxf
		# Slight rearward drag relative to player velocity makes detached wing sweep past cockpit/chase camera!
		var p_vel: Vector3 = velocity_world * 0.72 + model_wxf.basis * vb_loc
		var p_ang := Vector3(randf_range(-5.8, 5.8), s_dir * randf_range(3.5, 7.5), -s_dir * randf_range(5.5, 9.5))
		var piece_ext: float = maxf(2.2, maxf(aabb_sz.x, maxf(aabb_sz.y, aabb_sz.z)))
		if _crash_fx != null and is_instance_valid(_crash_fx):
			_crash_fx.spawn_detached_wing_piece(pn, p_wxf, p_vel, p_ang, _vfx, _crash_in_space, _crash_floor_y, _crash_is_water, is_dr, piece_ext, _wing_rip_dur + 1.4)
		else:
			var parent_w: Node = get_parent()
			if parent_w != null:
				parent_w.add_child(pn)
				pn.global_transform = p_wxf
			else:
				pn.queue_free()

	# Immediate visceral shear blast, angular jolt, cockpit glass cracks & audio cue
	var stump_wpos: Vector3 = _wing_rip_stump.global_position if is_inside_tree() else (global_transform * root_loc)
	if _vfx != null:
		var blast_col := Color(0.32, 0.88, 1.0) if is_dr else Color(1.0, 0.56, 0.14)
		_vfx.spawn_explosion(stump_wpos, clampf(_extent * 0.068, 0.58, 0.96), blast_col, true)
		if _vfx.has_method("spawn_fighter_smoke_puff"):
			_vfx.call("spawn_fighter_smoke_puff", stump_wpos, Vector3(0.0, 1.8, 0.0), clampf(_extent * 0.16, 1.2, 2.2), 1.45, 0.78, blast_col)
	_ang_vel.z += -s_dir * 2.45
	_ang_vel.y += -s_dir * 0.75
	_ang_vel.x -= 0.36
	add_camera_shake(0.95)
	punch_fov(4.8)
	_ck_glass_damage = clampf(maxf(_ck_glass_damage, 0.92), 0.0, 1.0)
	_ck_hit_crack_flash = 1.0
	_ck_alert_col = Color(1.0, 0.14, 0.08)
	_ck_alert_flash = 1.0
	if vr_rig != null:
		vr_rig.trigger_damage_flash(Color(1.0, 0.14, 0.08))
	trigger_astromech_alert()
	FlightAudio.play_explosion(false, stump_wpos, -0.5)
	FlightAudio.play_sfx("crash_impact", -5.5)
	FlightAudio.play_sfx("warn", -6.5)
	wing_ripped.emit(s_dir, _wing_rip_dur)
	var side_lbl: String = "STARBOARD" if s_dir > 0.0 else "PORT"
	hud_notice.emit("%s WING SHEARED - CONTROL FAILING!" % side_lbl, Color(1.0, 0.24, 0.14), 3.2)
	return true

func _detonate_wing_rip_crash(impact_n: Vector3 = Vector3.UP, hit_water: bool = false) -> void:
	if not alive:
		return
	var pos: Vector3 = global_position
	if hit_water and _crash_fx != null and is_instance_valid(_crash_fx):
		var wfx: Variant = _crash_fx.get("_water_fx")
		if wfx != null and is_instance_valid(wfx) and wfx.has_method("trigger_aircraft_crash_geyser"):
			wfx.call("trigger_aircraft_crash_geyser", pos, velocity_world, clampf(_extent / 10.0, 0.9, 2.4))
	if _vfx != null:
		var exp_c := Color(0.76, 0.92, 1.0) if hit_water else Color(1.0, 0.56, 0.14)
		if _vfx.has_method("spawn_fighter_kill_explosion") and not hit_water:
			_vfx.call("spawn_fighter_kill_explosion", pos, _extent * 1.15, exp_c, true)
		else:
			_vfx.spawn_explosion(pos, clampf(_extent * 0.36, 3.6, 5.8), exp_c, true)
	if impact_n.length_squared() > 0.5 and not hit_water and not _crash_in_space:
		var par: Node = get_parent()
		if par != null:
			var sc_d: Decal = BF2DecalKit.stamp_scorch(par, pos, impact_n, clampf(_extent * 0.85, 6.0, 18.0))
			if sc_d != null:
				sc_d.modulate = Color(0.08, 0.06, 0.05, 0.92)
	_trigger_death()

func apply_damage(dmg: float) -> void:
	if not alive or dmg <= 0.0 or spawn_invuln_t > 0.0:
		return
	if _wing_ripped:
		_wing_rip_damage_accum += dmg
		add_camera_shake(0.32)
		_ck_alert_flash = 1.0
		_ck_alert_col = Color(1.0, 0.16, 0.10)
		var thresh: float = maxf(26.0, max_hull * 0.26)
		if _wing_rip_damage_accum >= thresh:
			_wing_rip_damage_accum -= thresh
			_wing_rip_t += 0.95
			if _vfx != null and _wing_rip_stump != null and is_instance_valid(_wing_rip_stump):
				_vfx.spawn_explosion(_wing_rip_stump.global_position, 1.35, Color(1.0, 0.52, 0.12), false)
			if _wing_rip_t >= _wing_rip_dur:
				_detonate_wing_rip_crash(Vector3.UP, false)
		return
	_shield_regen_delay = get_power_shield_delay()
	var shield_hit := false
	var can_sfx: bool = (_hit_sfx_cd <= 0.0)
	if shield > 0.0:
		var shd_dmg: float = dmg * get_power_shield_dmg_mul()
		var absorb := minf(shield, shd_dmg)
		shield -= absorb
		var soaked_ratio: float = clampf(absorb / maxf(0.001, shd_dmg), 0.0, 1.0)
		dmg = maxf(0.0, dmg * (1.0 - soaked_ratio))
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
	trigger_cockpit_shield_wave(_pending_hit_world_pos, dmg <= 0.0 and shield_hit)
	if dmg > 0.0:
		trigger_cockpit_rain_steam(0.62)
	if vr_rig != null:
		vr_rig.trigger_damage_flash(_ck_alert_col)
	trigger_astromech_alert()
	player_damaged.emit(dmg)
	if hull <= 0.0:
		if not trigger_wing_rip(_wing_rip_last_hit_side, randf_range(3.5, 4.3)):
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
	boost_active = false
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	rapid_fire_t = 0.0
	_reset_ability_runtime_state()
	_ion_stun_t = 0.0
	_clear_ion_arc_halo()
	var was_ripped_death: bool = _wing_ripped
	_clear_wing_rip_state()
	if _model != null:
		_model.visible = false
	if _desktop_cockpit != null:
		_desktop_cockpit.visible = false
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
	_cockpit_look_yaw = 0.0
	_cockpit_look_pitch = 0.0
	_dpad_look_dir = "none"
	_dpad_look_override = ""
	_ck_low_hp_phase = 0.0
	if _ck_low_hp_light != null and is_instance_valid(_ck_low_hp_light):
		_ck_low_hp_light.light_energy = 0.0
		_ck_low_hp_light.visible = false
	if _ck_warn_lamp_mat != null:
		_ck_warn_lamp_mat.emission_energy_multiplier = 0.0
	if _headlight_spot != null and is_instance_valid(_headlight_spot):
		_headlight_spot.visible = false
	if _headlight_fill != null and is_instance_valid(_headlight_fill):
		_headlight_fill.visible = false
	for cone_mi in _headlight_cones:
		if cone_mi != null and is_instance_valid(cone_mi):
			cone_mi.visible = false
	if _vfx != null and not was_ripped_death:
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
	boost_energy = 1.0
	boost_cooldown_t = 0.0
	boost_active = false
	boost_t = 0.0
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	_boost_first_hold = false
	_boost_first_hold_t = 0.0
	_walk_surface_body = null
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_head_yaw = 0.0
	_death_wreck = null
	_ion_stun_t = 0.0
	_clear_ion_arc_halo()
	_clear_wing_rip_state()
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
		_configure_ship_abilities_and_boost(raw_ab)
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
		_ck_low_hp_light = null
		_ck_warn_lamp_root = null
		_ck_warn_lamp_mesh = null
		_ck_warn_lamp_mat = null
		_ck_low_hp_phase = 0.0
		for ck_l in [_ck_dash_light, _ck_muzzle_light, _ck_alert_light, _ck_rim_light, _ck_spec_light]:
			var ck_node: OmniLight3D = ck_l as OmniLight3D
			if ck_node != null and is_instance_valid(ck_node):
				if ck_node.get_parent() != null:
					ck_node.get_parent().remove_child(ck_node)
				ck_node.queue_free()
		if _ck_sun_light != null and is_instance_valid(_ck_sun_light):
			if _ck_sun_light.get_parent() != null:
				_ck_sun_light.get_parent().remove_child(_ck_sun_light)
			_ck_sun_light.queue_free()
		_ck_sun_light = null
		_ck_rim_light = null
		_ck_spec_light = null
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
		if _mach_plume != null and is_instance_valid(_mach_plume):
			if _mach_plume.get_parent() != null:
				_mach_plume.get_parent().remove_child(_mach_plume)
			_mach_plume.queue_free()
		_mach_plume = null

		_wing_pivots.clear()
		_vulture_anim = null
		_cannon_markers.clear()
		_torpedo_markers.clear()
		_rear_turret_marker = null
		_dorsal_turret_marker = null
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
		_rear_turret_marker = m_dict.get("rear_turret", null) as Marker3D
		_dorsal_turret_marker = m_dict.get("dorsal_turret", null) as Marker3D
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
		_eng_base_col = ec
		_eng_light.light_color = ec
		_eng_light.light_energy = 0.45
		_eng_light.omni_range = _extent * 0.75
		_eng_light.light_volumetric_fog_energy = 0.0
		_eng_light.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.35)) * _extent + _extent * 0.16)
		add_child(_eng_light)
		_attach_mach_plumes(spec)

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
	_ion_stun_t = 0.0
	_clear_ion_arc_halo()
	_clear_wing_rip_state()
	_respawn_choice_emitted = false
	power_mode = POWER_BALANCED
	_pad_a_hold_t = 0.0
	_pad_a_hud_fired = false
	boost_energy = 1.0
	boost_cooldown_t = 0.0
	boost_active = false
	boost_t = 0.0
	drift_active = false
	_drift_hold_t = 0.0
	_drift_vel_vec = Vector3.ZERO
	_drift_exit_blend_t = 0.0
	_drift_flare_t = 0.0
	_boost_first_hold = false
	_boost_first_hold_t = 0.0
	_vulture_walking = false
	_walk_surface_body = null
	_walk_speed_cur = 0.0
	_walk_yaw_vel = 0.0
	_walk_head_yaw = 0.0
	_wings_folded = false
	_wings_want_prev = false
	_wings_fold_t = 0.0
	_wings_fold_u = 0.0
	_wings_fold_eval_last = 0.0
	_wings_unfold_hold_t = 0.0
	_wings_unfold_sfx_pending = false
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
	_ck_frost_blend = 0.0
	_ck_melt_rain = 0.0
	_ck_rain_steam = 0.0
	_ck_shd_wave_int = 0.0
	_ck_shd_wave_t = 1.0
	_ck_fx_preview_locked = false
	_ck_ion_preview_t = 0.0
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
	_ck_low_hp_phase = 0.0
	_cockpit_free_look_active = false
	_cockpit_look_target_yaw = 0.0
	_cockpit_look_target_pitch = 0.0
	_cockpit_look_yaw = 0.0
	_cockpit_look_pitch = 0.0
	_dpad_look_dir = "none"
	_dpad_look_override = ""
	_update_cockpit_low_hp_warning(0.0, false)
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

func get_base_bolt_speed() -> float:
	return ShipCatalog.get_ship_bolt_speed(ship_id)

func get_effective_bolt_speed(shot_dir: Vector3 = Vector3.ZERO) -> float:
	var dir: Vector3 = shot_dir.normalized() if shot_dir.length_squared() > 0.0001 else (-global_transform.basis.z)
	# Drift-safe forward velocity inheritance: crisp boost shots with zero lateral crosshair deflection!
	var fwd_proj: float = maxf(0.0, velocity_world.dot(dir))
	return get_base_bolt_speed() + fwd_proj * 0.85

func get_lead_point(bolt_speed: float = -1.0) -> Dictionary:
	if locked_target == null or not is_instance_valid(locked_target) or not bool(locked_target.get("alive")):
		return {}
	var eff_spd: float = bolt_speed if bolt_speed > 0.0 else get_effective_bolt_speed()
	var tpos := locked_target.global_position
	var rel := tpos - global_position
	var dist := rel.length()
	var vel := Vector3.ZERO
	if locked_target.get("velocity_world") != null:
		vel = locked_target.get("velocity_world")
	var t_flight: float = ShipCatalog.solve_intercept_time(rel, vel, eff_spd, 1.60)
	var lead := tpos + vel * t_flight
	var fwd := -global_transform.basis.z
	var ang := fwd.angle_to((lead - global_position).normalized())
	return {"target": locked_target, "point": lead, "dist": dist, "angle": ang}

func _find_touch_auto_aim_lead(bolt_speed: float = -1.0) -> Dictionary:
	var eff_spd: float = bolt_speed if bolt_speed > 0.0 else get_effective_bolt_speed()
	var fwd: Vector3 = -global_transform.basis.z
	if locked_target != null and is_instance_valid(locked_target) and bool(locked_target.get("alive")) and str(locked_target.get("faction")) != faction:
		var lp_d: Dictionary = get_lead_point(eff_spd)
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
		var rel: Vector3 = tpos - global_position
		var dist: float = rel.length()
		if dist < 20.0 or dist > 2400.0:
			continue
		var vel: Vector3 = Vector3.ZERO
		if t.get("velocity_world") != null:
			vel = t.get("velocity_world")
		var t_flight: float = ShipCatalog.solve_intercept_time(rel, vel, eff_spd, 1.60)
		var lead_pt: Vector3 = tpos + vel * t_flight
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
			elif _cockpit_free_look_active:
				_cockpit_look_target_yaw = clampf(_cockpit_look_target_yaw - mm.relative.x * 0.0048 * SquadronState.mouse_sensitivity, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
				_cockpit_look_target_pitch = clampf(_cockpit_look_target_pitch - mm.relative.y * 0.0042 * SquadronState.mouse_sensitivity, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
				_touched_input = true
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
				if ability_slots.size() >= 3:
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
			_cockpit_free_look_active = false
			_cockpit_look_target_yaw = 0.0
			_cockpit_look_target_pitch = 0.0
			_cam_look_mode = "normal" if _cam_look_mode == "rear" else "rear"
			_sync_camera_mode_state(false)
			hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.4)
		elif event.physical_keycode == KEY_N:
			cam_user_switched = true
			_free_orbit_active = false
			_cockpit_free_look_active = false
			_cockpit_look_target_yaw = 0.0
			_cockpit_look_target_pitch = 0.0
			_cam_look_mode = "normal" if _cam_look_mode == "top" else "top"
			_sync_camera_mode_state(false)
			hud_notice.emit("CAM: " + get_camera_mode_label(), Color(0.55, 0.90, 1.0), 1.4)
		elif event.physical_keycode == KEY_O:
			_toggle_free_orbit()
		elif event.physical_keycode == KEY_L:
			toggle_headlights()
		elif event.physical_keycode == KEY_X:
			cycle_power_mode()
		elif event.physical_keycode == KEY_F1:
			set_power_mode(POWER_WEAPONS)
		elif event.physical_keycode == KEY_F2:
			set_power_mode(POWER_ENGINES)
		elif event.physical_keycode == KEY_F3:
			set_power_mode(POWER_SHIELDS)
		elif event.physical_keycode == KEY_F4:
			set_power_mode(POWER_BALANCED)
		elif event.physical_keycode == KEY_Q or event.physical_keycode == KEY_1:
			trigger_ability(0)
		elif event.physical_keycode == KEY_2:
			trigger_ability(1)
		elif event.physical_keycode == KEY_3:
			if ability_slots.size() >= 3:
				trigger_ability(2)
	elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_RIGHT:
		zooming = event.pressed

func apply_ion_stun(dur: float = 1.35) -> void:
	if not alive or spawn_invuln_t > 0.0:
		return
	_ion_stun_t = maxf(_ion_stun_t, dur)
	_ck_alert_col = Color(0.24, 0.86, 1.0)
	_ck_alert_flash = 1.0
	add_camera_shake(0.32)
	if _ion_arc_halo == null or not is_instance_valid(_ion_arc_halo):
		_ion_arc_halo = WingShearFX.build_ion_stun_arc_halo(_extent, _ext_layer())
		add_child(_ion_arc_halo)
	if _ck_ion_interior_halo == null or not is_instance_valid(_ck_ion_interior_halo):
		_ck_ion_interior_halo = _build_cockpit_ion_interior_fx(_cockpit_layer())
		add_child(_ck_ion_interior_halo)
	if _ck_dust_fx != null and is_instance_valid(_ck_dust_fx):
		_ck_dust_fx.call("apply_hit_impulse", Vector3(0.0, 0.3, 1.0), 0.9)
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
		if _ion_arc_halo != null and is_instance_valid(_ion_arc_halo):
			WingShearFX.update_ion_stun_arc_halo(_ion_arc_halo, _ion_stun_t)
		if _ck_ion_interior_halo != null and is_instance_valid(_ck_ion_interior_halo):
			var show_ion_ck: bool = (cam_mode == 2) or (vr_rig != null and is_instance_valid(vr_rig))
			_ck_ion_interior_halo.visible = show_ion_ck
			if show_ion_ck:
				_update_cockpit_ion_interior_fx(_ck_ion_interior_halo, _ion_stun_t)
		if _ion_stun_t <= 0.0:
			_clear_ion_arc_halo()
	elif _ion_arc_halo != null or _ck_ion_interior_halo != null:
		_clear_ion_arc_halo()
	if paused or _in_preview:
		return
	if spawn_invuln_t > 0.0:
		spawn_invuln_t = maxf(0.0, spawn_invuln_t - delta)
	_fov_punch = lerpf(_fov_punch, 0.0, 1.0 - exp(-9.0 * delta))
	if _cryo_slip_sfx_cd > 0.0:
		_cryo_slip_sfx_cd = maxf(0.0, _cryo_slip_sfx_cd - delta)
	if _cryo_slip_boost_t > 0.0:
		_cryo_slip_boost_t = maxf(0.0, _cryo_slip_boost_t - delta)
	else:
		_cryo_slip_spd_mul = lerpf(_cryo_slip_spd_mul, 1.0, 1.0 - exp(-5.0 * delta))
	if _sinta_slingshot_t > 0.0:
		_sinta_slingshot_t = maxf(0.0, _sinta_slingshot_t - delta)
	if _hit_sfx_cd > 0.0:
		_hit_sfx_cd = maxf(0.0, _hit_sfx_cd - delta)
	# Smooth low-frequency trauma envelope + critically-damped hit spring (zero frame-1 twitch)
	var buzz_shake_p := (0.045 if _buzz_droids.size() > 0 else 0.0)
	var rip_shake_p := (0.20 + 0.16 * get_wing_rip_fraction()) if _wing_ripped else 0.0
	var env_shake_p := _atmo_reentry * 0.16 + _atmo_ascent * 0.11 + _atmo_turb * 0.09 + buzz_shake_p + rip_shake_p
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
	_update_cockpit_low_hp_warning(delta, show_ck_l)
	_update_cockpit_aaa_fx(delta, show_ck_l)
	if show_ck_l:
		_sync_curved_cockpit_glass(_desktop_cockpit)
	if vr_rig != null and is_instance_valid(vr_rig):
		var vr_ck := vr_rig.get_node_or_null("VrCockpitModel") as Node3D
		if vr_ck != null and vr_ck.visible:
			_sync_curved_cockpit_glass(vr_ck)

	for i in range(ability_cd.size()):
		ability_cd[i] = maxf(0.0, ability_cd[i] - delta)
	_collision_cd = maxf(0.0, _collision_cd - delta)
	_rear_turret_cd = maxf(0.0, _rear_turret_cd - delta)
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
	var shd_cap: float = max_shield * get_power_shield_cap_mul()
	if _shield_regen_delay <= 0.0 and shield < shd_cap:
		shield = minf(shd_cap, shield + delta * get_power_shield_regen_rate())
	elif _shield_overcharge_t <= 0.0 and shield > shd_cap:
		shield = maxf(shd_cap, shield - maxf(12.0, max_shield * 0.12) * delta)

	# Weapon heat cooling
	var cool_rate := (0.34 if not overheated else 0.42) * (1.8 if _force_reflex_t > 0.0 else 1.0) * get_power_weapon_cool_mul() * _env_cooling_bonus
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
				if _cockpit_free_look_active:
					if Input.is_key_pressed(KEY_LEFT):
						_cockpit_look_target_yaw = clampf(_cockpit_look_target_yaw + delta * 2.2, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
					if Input.is_key_pressed(KEY_RIGHT):
						_cockpit_look_target_yaw = clampf(_cockpit_look_target_yaw - delta * 2.2, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
					if Input.is_key_pressed(KEY_UP):
						_cockpit_look_target_pitch = clampf(_cockpit_look_target_pitch + delta * 1.8, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
					if Input.is_key_pressed(KEY_DOWN):
						_cockpit_look_target_pitch = clampf(_cockpit_look_target_pitch - delta * 1.8, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
				else:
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
	var pad_l3_held: bool = false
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
				if _cockpit_free_look_active:
					var ck_lx: float = signf(pad_rx) * ((absf(pad_rx) - 0.12) / 0.88) if absf(pad_rx) > 0.12 else 0.0
					var ck_ly: float = signf(pad_ry) * ((absf(pad_ry) - 0.12) / 0.88) if absf(pad_ry) > 0.12 else 0.0
					_cockpit_look_target_yaw = clampf(_cockpit_look_target_yaw - ck_lx * delta * 2.55, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
					_cockpit_look_target_pitch = clampf(_cockpit_look_target_pitch - ck_ly * delta * 2.05, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
				else:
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
		pad_l3_held = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_STICK)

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
		elif _cockpit_free_look_active:
			if _touch_orbit_delta.length_squared() > 0.0001:
				_cockpit_look_target_yaw = clampf(_cockpit_look_target_yaw - _touch_orbit_delta.x * 0.0062, -COCKPIT_LOOK_MAX_YAW, COCKPIT_LOOK_MAX_YAW)
				_cockpit_look_target_pitch = clampf(_cockpit_look_target_pitch - _touch_orbit_delta.y * 0.0052, COCKPIT_LOOK_MIN_PITCH, COCKPIT_LOOK_MAX_PITCH)
				_touch_orbit_delta = Vector2.ZERO
			if absf(touch_roll) > 0.001:
				roll_in += touch_roll
				_touched_input = true
			if touch_throttle >= 0.0:
				throttle = clampf(touch_throttle, 0.20, 1.0)
				_touched_input = true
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

	# Dynamic 2-or-3 ship ability triggers on L1 / R1:
	# - 2-ability ships: L1 = Slot 0 (instant 0ms), R1 = Slot 1 (instant 0ms)
	# - 3-ability ships: L1 = Slot 0, L1+R1 chord (90ms) = Slot 1, R1 = Slot 2
	if jid >= 0:
		var pad_l1: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_SHOULDER)
		var pad_r1: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_RIGHT_SHOULDER)
		if ability_slots.size() <= 2:
			if pad_l1 and not _pad_l1_prev:
				trigger_ability(0)
			if pad_r1 and not _pad_r1_prev:
				trigger_ability(1)
			_pad_chord_slot = -1
			_pad_chord_timer = 0.0
			_pad_chord_consumed = false
		elif pad_l1 and pad_r1:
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
		# Face & stick buttons (PS / Xbox):
		#   Triangle / Y  = Headlights toggle
		#   Circle / B    = Fire mode cycle (SINGLE / DUAL / LINKED / QUAD)
		#   Square / X    = Wings fold / Vulture Droid land & takeoff near ground or hull
		#   Cross / A     = Tap: Cycle Power Preset | Hold (>=0.45s): Toggle HUD visibility
		#   L3            = Squadrons Boost (tap) & Drift (press/hold while boosting)
		#   Select / Back = Cycle camera (FAR / NEAR / COCKPIT)
		var pad_y: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_Y)
		if pad_y and not _pad_y_prev:
			toggle_headlights()
		_pad_y_prev = pad_y
		var pad_b: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_B)
		if pad_b and not _pad_b_prev:
			toggle_fire_link()
		_pad_b_prev = pad_b
		var pad_x: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_X)
		if pad_x and not _pad_x_prev:
			toggle_wings_fold()
		_pad_x_prev = pad_x
		var pad_a: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_A)
		if pad_a:
			if not _pad_a_prev:
				_pad_a_hold_t = 0.0
				_pad_a_hud_fired = false
			else:
				_pad_a_hold_t += delta
				if _pad_a_hold_t >= PAD_A_HOLD_HUD_SEC and not _pad_a_hud_fired:
					_pad_a_hud_fired = true
					hud_visibility_toggle_requested.emit()
		elif _pad_a_prev:
			if not _pad_a_hud_fired:
				cycle_power_mode()
			_pad_a_hold_t = 0.0
			_pad_a_hud_fired = false
		_pad_a_prev = pad_a
		var pad_select: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_BACK)
		if pad_select and not _pad_select_prev:
			cycle_camera()
		_pad_select_prev = pad_select
		_pad_l3_prev = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_STICK)

	# D-Pad: either 4-Way Hold-to-Look (default) OR Squadrons Power Management (Pause Menu toggle)
	var want_dpad_look: String = "none"
	if not _dpad_look_override.is_empty():
		want_dpad_look = _dpad_look_override
	elif jid >= 0:
		var dp_up: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_UP)
		var dp_down: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_DOWN)
		var dp_left: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_LEFT)
		var dp_right: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_DPAD_RIGHT)
		if SquadronState.dpad_mode == "power":
			if dp_up and not _pad_dpad_up_prev:
				set_power_mode(POWER_ENGINES)
			elif dp_left and not _pad_dpad_left_prev:
				set_power_mode(POWER_WEAPONS)
			elif dp_right and not _pad_dpad_right_prev:
				set_power_mode(POWER_SHIELDS)
			elif dp_down and not _pad_dpad_down_prev:
				set_power_mode(POWER_BALANCED)
		elif not _free_orbit_active:
			if dp_up:
				want_dpad_look = "rear"
			elif dp_down:
				want_dpad_look = "down"
			elif dp_left:
				want_dpad_look = "left"
			elif dp_right:
				want_dpad_look = "right"
		_pad_dpad_up_prev = dp_up
		_pad_dpad_down_prev = dp_down
		_pad_dpad_left_prev = dp_left
		_pad_dpad_right_prev = dp_right
	if want_dpad_look != _dpad_look_dir:
		var prev_dpad: String = _dpad_look_dir
		_dpad_look_dir = want_dpad_look
		if (prev_dpad == "rear") != (_dpad_look_dir == "rear"):
			if cam_mode == 2 and vr_rig == null and not _free_orbit_active and _cam_look_mode == "normal":
				_sync_camera_mode_state(true)
			elif not _free_orbit_active and _cam_look_mode == "normal":
				_capture_cam_blend_start(0.16)
				_orbit_local_init = false
		elif cam_mode != 2 and not _free_orbit_active and _cam_look_mode == "normal":
			_capture_cam_blend_start(0.16)
			_orbit_local_init = false

	# Inverted Y-axis default: +1 means mouse DOWN / stick DOWN / Arrow DOWN pitches nose UP
	var kb2_zoom := use_kb2 and Input.is_key_pressed(KEY_SEMICOLON)
	var is_zoom := (use_kbm and not SquadronState.is_mobile_platform() and zooming) or kb2_zoom or pad_zoom or (player_index == 0 and touch_zoom)
	var zoom_sens := 0.56 if is_zoom else 1.0
	var y_sign: float = 1.0 if SquadronState.invert_flight_y else -1.0
	var pitch_cmd := clampf((key_pitch + aim_stick.y * 1.18) * y_sign * zoom_sens, -1.0, 1.0)
	var yaw_cmd := clampf((key_yaw - aim_stick.x * 1.18) * zoom_sens, -1.0, 1.0)
	if player_index == 0 and not _vulture_walking and not _free_orbit_active and not _cockpit_free_look_active and SquadronState.has_method("should_use_touch_auto_aim") and SquadronState.should_use_touch_auto_aim():
		var aa_lead: Dictionary = _find_touch_auto_aim_lead(get_effective_bolt_speed())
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
		if Input.is_action_just_pressed("torpedo"):
			trigger_ability(ability_slots.size() - 1)
		if Input.is_action_just_pressed("repair"):
			if ability_slots.size() >= 3:
				trigger_ability(1)
			else:
				var rep_idx: int = ability_slots.find("repair")
				if rep_idx != -1:
					trigger_ability(rep_idx)
		if Input.is_action_just_pressed("camera_toggle") or _key_just(KEY_C, _kbm_prev):
			cycle_camera()
	elif input_device == "kbm":
		if _key_just(KEY_E, _kbm_prev):
			trigger_ability(ability_slots.size() - 1)
		if _key_just(KEY_R, _kbm_prev):
			if ability_slots.size() >= 3:
				trigger_ability(1)
			else:
				var rep_idx2: int = ability_slots.find("repair")
				if rep_idx2 != -1:
					trigger_ability(rep_idx2)
		if _key_just(KEY_C, _kbm_prev) or _key_just(KEY_V, _kbm_prev):
			cycle_camera()

	# Universal Squadrons-style Boost (tap) & Drift (press/hold while boosting) on L3 / Shift / Touch
	var kbm_boost_held: bool = use_kbm and Input.is_key_pressed(KEY_SHIFT)
	var kb2_boost_held: bool = use_kb2 and (Input.is_key_pressed(KEY_BACKSPACE) or (ability_slots.size() <= 2 and (Input.is_key_pressed(KEY_KP_3) or Input.is_key_pressed(KEY_9))))
	var want_boost_held: bool = (not _wing_ripped) and (_ion_stun_t <= 0.0) and (pad_l3_held or kbm_boost_held or kb2_boost_held or (player_index == 0 and touch_boost_held))
	_update_universal_boost(delta, want_boost_held, maxf(absf(yaw_cmd), absf(pitch_cmd)))

	# Terminal Wing-Rip countdown, stump fire/arc animation, smoke plumes & secondary blasts
	if _wing_ripped:
		_wing_rip_t += delta
		var rip_u_tick: float = clampf(_wing_rip_t / maxf(0.1, _wing_rip_dur), 0.0, 1.0)
		var spd_f_rip: float = clampf(speed / maxf(1.0, base_speed), 0.25, 1.5)
		WingShearFX.update_stump_fx(_wing_rip_stump, _elapsed, spd_f_rip, rip_u_tick)
		WingShearFX.update_stump_fx(_wing_rip_ck_stump, _elapsed, spd_f_rip, rip_u_tick)
		var stump_wpos: Vector3 = _wing_rip_stump.global_position if (_wing_rip_stump != null and is_instance_valid(_wing_rip_stump)) else (global_position + global_transform.basis.x * (_wing_rip_side * _extent * 0.24))
		_wing_rip_smoke_cd -= delta
		if _wing_rip_smoke_cd <= 0.0 and _vfx != null:
			_wing_rip_smoke_cd = 0.085 if SquadronState.is_mobile_mode() else 0.036
			var rip_col := Color(0.32, 0.88, 1.0) if _is_droid_ship() else Color(1.0, 0.44, 0.10)
			if _vfx.has_method("spawn_fighter_smoke_puff"):
				_vfx.call("spawn_fighter_smoke_puff", stump_wpos, velocity_world * 0.12 + Vector3(0.0, 1.2, 0.0), clampf(_extent * 0.13, 1.0, 1.9), 1.30, 0.62, rip_col)
			else:
				_vfx.spawn_explosion(stump_wpos, 0.34, rip_col, false)
		_wing_rip_blast_cd -= delta
		if _wing_rip_blast_cd <= 0.0 and _vfx != null:
			_wing_rip_blast_cd = randf_range(0.68, 1.02)
			var bcol := Color(0.34, 0.90, 1.0) if _is_droid_ship() else Color(1.0, 0.54, 0.14)
			_vfx.spawn_explosion(stump_wpos, clampf(_extent * 0.044, 0.36, 0.62), bcol, false)
			add_camera_shake(0.40)
			punch_fov(2.0)
			_ck_alert_col = Color(1.0, 0.14, 0.08)
			_ck_alert_flash = 0.85
			FlightAudio.play_sfx("hull_hit", -7.5)
		if _wing_rip_t >= _wing_rip_dur:
			_detonate_wing_rip_crash(Vector3.UP, false)
			return

	var intro_w: float = 0.0 if (_touched_input or _vulture_walking or _wing_ripped) else clampf(1.0 - (_elapsed - 0.8) / 0.6, 0.0, 1.0)
	if _vulture_walking:
		_update_vulture_walking(delta, walk_fwd_in, walk_turn_in, walk_aim_x)
	else:
		# Sweet-spot combat throttle agility curve (peak 1.28x turn authority at 45-60% throttle!)
		var sweet_dist: float = absf(throttle - 0.52)
		var sweet_mul: float = lerpf(1.28, 0.90, clampf(sweet_dist / 0.48, 0.0, 1.0))
		var ion_agil_mul: float = 0.58 if _ion_stun_t > 0.0 else 1.0
		var ab_agil_mul: float = (1.35 if _force_reflex_t > 0.0 else 1.0) * (1.28 if _evade_jammer_t > 0.0 else 1.0) * get_power_agility_mul() * ion_agil_mul
		var turn_rate: float = 1.62 * agility * sweet_mul * ab_agil_mul

		# Squadrons Boost-Drift power slide (L3/Shift during boost) or KBM airbrake slide (S+turn)
		var kbm_slide: bool = (not _wing_ripped) and use_kbm and Input.is_key_pressed(KEY_S) and absf(yaw_cmd) > 0.35
		var drifting: bool = (not _wing_ripped) and (drift_active or kbm_slide)
		drift_factor = lerpf(drift_factor, 1.0 if drifting else 0.0, 1.0 - exp((-11.0 if drifting else -6.0) * delta))

		# Auto-bank into turns & gentle auto-level when flying in atmospheric theaters (disabled during pure drift so nose whips freely!)
		var roll_rate_cmd: float = roll_in * roll_speed * 0.72 * ab_agil_mul
		var vr_comfort_roll_mode: String = VRManager.vr_roll_comfort if (player_index == 0 and VRManager.is_vr_or_preview()) else "smooth"
		if _vr_snap_roll_cd > 0.0:
			_vr_snap_roll_cd = maxf(0.0, _vr_snap_roll_cd - delta)
		if vr_comfort_roll_mode == "snap_30" and not _wing_ripped:
			roll_rate_cmd = 0.0
			if absf(roll_in) > 0.48 and _vr_snap_roll_cd <= 0.0:
				rotate_object_local(Vector3.BACK, signf(roll_in) * (PI / 6.0))
				_vr_snap_roll_cd = 0.26
		elif vr_comfort_roll_mode == "damped" and not _wing_ripped:
			roll_rate_cmd *= 0.55
		var nose_fwd: Vector3 = -global_transform.basis.z
		var want_auto_lvl: bool = SquadronState.auto_level_roll or (vr_comfort_roll_mode == "damped")
		if (not _wing_ripped) and (not drift_active) and _atmo_bank_enabled and want_auto_lvl and absf(roll_in) < 0.05 and absf(nose_fwd.y) < 0.88:
			var cur_bank: float = asin(clampf(global_transform.basis.x.dot(Vector3.UP), -1.0, 1.0))
			var target_bank: float = clampf(yaw_cmd * 0.56, -0.56, 0.56)
			roll_rate_cmd += (target_bank - cur_bank) * 2.25
			# Gentle coordinated turn around world UP
			global_transform.basis = Basis(Vector3.UP, cur_bank * 0.55 * delta * clampf(speed / 65.0, 0.0, 1.0)) * global_transform.basis

		# Spring-damped angular momentum with razor-sharp Pure Drift whip authority (FIXED roll sign: A=left, D=right!)
		var drift_pitch_mul: float = 1.75 if drift_active else (1.22 if drifting else 1.0)
		var drift_yaw_mul: float = 1.90 if drift_active else (1.22 if drifting else 1.0)
		var drift_roll_mul: float = 1.45 if drift_active else 1.0
		var tgt_ang: Vector3 = Vector3(pitch_cmd * turn_rate * drift_pitch_mul, yaw_cmd * turn_rate * 0.86 * drift_yaw_mul, roll_rate_cmd * drift_roll_mul)
		if _wing_ripped:
			# Limited desperate fight-back control (~54% -> 34%) battling relentless asymmetric roll/yaw/dive torque!
			var rip_u: float = clampf(_wing_rip_t / maxf(0.1, _wing_rip_dur), 0.0, 1.0)
			var ctrl_auth: float = lerpf(0.54, 0.34, rip_u)
			var asym_roll: float = -_wing_rip_side * lerpf(1.75, 3.65, rip_u)
			var asym_yaw: float = -_wing_rip_side * lerpf(0.46, 0.90, rip_u)
			var asym_pitch: float = lerpf(-0.24, -0.60, rip_u) if (not _crash_in_space) else (sin(_wing_rip_t * 3.8) * 0.30)
			var buffet := Vector3(
				sin(_elapsed * 19.0) * 0.24,
				cos(_elapsed * 16.0) * 0.20,
				sin(_elapsed * 23.0) * 0.34
			)
			tgt_ang = Vector3(
				pitch_cmd * turn_rate * ctrl_auth + asym_pitch,
				yaw_cmd * turn_rate * 0.84 * ctrl_auth + asym_yaw,
				roll_in * roll_speed * 0.62 * ctrl_auth + asym_roll
			) + buffet
		var ang_damp: float = -6.2 if _wing_ripped else (-13.5 if drift_active else -10.5)
		_ang_vel = _ang_vel.lerp(tgt_ang, 1.0 - exp(ang_damp * delta))
		rotate_object_local(Vector3.RIGHT, _ang_vel.x * delta)
		rotate_object_local(Vector3.UP, _ang_vel.y * delta)
		rotate_object_local(Vector3.BACK, _ang_vel.z * delta)

		# Keep initial screenshot framing in heroic Battlefront II bank, fading smoothly instead of stepping at 1.2s
		var base_bank: float = clampf(yaw_cmd * (0.52 if drift_active else 0.42) + roll_in * 0.22, -0.70, 0.70)
		if _wing_ripped:
			base_bank = clampf(-_wing_rip_side * 0.28 + sin(_elapsed * 17.0) * 0.06, -0.55, 0.55)
		var tgt_bank: float = lerpf(base_bank, -0.14, intro_w)
		_bank_vis = lerpf(_bank_vis, tgt_bank, 1.0 - exp(-6.5 * delta))
		if _model != null:
			_model.rotation.z = _bank_vis

		# Velocity & True Newtonian Pure Drift slide (decoupled momentum vector allows full 180-deg reverse strafing!)
		nose_fwd = -global_transform.basis.z
		if _drift_exit_blend_t > 0.0:
			_drift_exit_blend_t = maxf(0.0, _drift_exit_blend_t - delta)
		if drift_active and not _wing_ripped:
			if _drift_vel_vec.length_squared() < 0.01:
				_drift_vel_vec = _vel_dir * maxf(speed, base_speed * 1.50)
			var drift_spd: float = maxf(base_speed * 0.68, _drift_vel_vec.length() * exp(-0.22 * delta))
			var drift_dir: Vector3 = _drift_vel_vec.normalized()
			var pure_align_a: float = 1.0 - exp(-0.12 * delta)
			var blended_dir: Vector3 = drift_dir.lerp(nose_fwd, pure_align_a)
			if blended_dir.length_squared() < 0.0001:
				blended_dir = drift_dir
			else:
				blended_dir = blended_dir.normalized()
			_drift_vel_vec = blended_dir * drift_spd
			_vel_dir = blended_dir
			speed = drift_spd
			velocity_world = _drift_vel_vec
			_drift_rcs_cd -= delta
			if _drift_rcs_cd <= 0.0 and (absf(yaw_cmd) + absf(pitch_cmd) > 0.28):
				_drift_rcs_cd = 0.24 if SquadronState.is_mobile_mode() else 0.14
				_emit_drift_rcs_puff(yaw_cmd, pitch_cmd)
		else:
			var align_rate: float = 2.6 if _wing_ripped else (10.5 if _drift_exit_blend_t > 0.0 else lerpf(6.8, 1.65, drift_factor))
			var next_dir: Vector3 = _vel_dir.lerp(nose_fwd, 1.0 - exp(-align_rate * delta))
			_vel_dir = next_dir.normalized() if next_dir.length_squared() > 0.0001 else nose_fwd
			var combat_wings_closed_spd: float = 1.08 if (_wings_folded and _has_foldable_combat_wings()) else 1.0
			var evade_spd_mul: float = 1.18 if _evade_jammer_t > 0.0 else 1.0
			var pwr_spd_mul: float = get_power_speed_mul()
			var sinta_spd_mul: float = _cryo_slip_spd_mul * (1.26 if _sinta_slingshot_t > 0.0 else 1.0)
			var tgt_spd: float = lerpf(base_speed * 0.42, boost_speed if boost_t > 0.0 else base_speed, throttle) * (1.0 + _dive_slipstream * 0.38) * combat_wings_closed_spd * evade_spd_mul * pwr_spd_mul * sinta_spd_mul
			if _wing_ripped:
				var rip_u_s: float = clampf(_wing_rip_t / maxf(0.1, _wing_rip_dur), 0.0, 1.0)
				tgt_spd = base_speed * lerpf(0.84, 0.58, rip_u_s) * (0.94 + 0.08 * sin(_elapsed * 19.0))
			var spd_rate: float = 2.4 if _wing_ripped else (2.2 if _drift_exit_blend_t > 0.0 else 4.2)
			speed = lerpf(speed, tgt_spd, 1.0 - exp(-spd_rate * delta))
			velocity_world = _vel_dir * speed
			_drift_vel_vec = velocity_world
		if _wing_ripped and not _crash_in_space:
			var rip_u_g: float = clampf(_wing_rip_t / maxf(0.1, _wing_rip_dur), 0.0, 1.0)
			velocity_world.y -= lerpf(7.5, 24.0, rip_u_g)
		global_position += velocity_world * delta
		_apply_map_boundary_turnback(delta)

		# Smooth ion exhaust rim-light flare decay after drift ignition / snap-out exit
		if _drift_flare_t > 0.0:
			_drift_flare_t = maxf(0.0, _drift_flare_t - delta)
			if _eng_light != null and is_instance_valid(_eng_light) and not _cloak_active:
				var fl_u: float = clampf(_drift_flare_t / 0.44, 0.0, 1.0)
				_eng_light.light_color = _eng_base_col.lerp(Color(0.56, 0.94, 1.0), fl_u)
				_eng_light.light_energy = lerpf(0.45, 2.35, fl_u * fl_u)
		elif drift_active and _eng_light != null and is_instance_valid(_eng_light) and not _cloak_active:
			_eng_light.light_color = _eng_base_col.lerp(Color(0.52, 0.90, 1.0), 0.55)
			_eng_light.light_energy = 0.92 + 0.25 * sin(_elapsed * 22.0)
		elif _eng_light != null and is_instance_valid(_eng_light) and not _cloak_active:
			_eng_light.light_color = _eng_base_col
			_eng_light.light_energy = 0.85 if boost_t > 0.0 else 0.45

		if _mach_plume != null and is_instance_valid(_mach_plume):
			var show_plume: bool = alive and (not _cloak_active) and (not _vulture_walking)
			_mach_plume.visible = show_plume
			if show_plume:
				var boost_u: float = 1.0 if (boost_active or boost_t > 0.05) else clampf(boost_t * 4.0, 0.0, 1.0)
				var drift_u: float = clampf((0.85 if drift_active else 0.0) + clampf(_drift_flare_t / 0.44, 0.0, 1.0), 0.0, 1.0)
				var is_ion_st: bool = _ion_stun_t > 0.05
				var eng_over: bool = (power_mode == POWER_ENGINES)
				var eff_thr: float = clampf(throttle, 0.12, 1.0)
				_mach_plume.call("update_plume", delta, eff_thr, boost_u, drift_u, is_ion_st, eng_over)

		if enable_engine_audio:
			if _wing_ripped:
				FlightAudio.update_engine(clampf(0.46 + 0.34 * sin(_elapsed * 21.0), 0.16, 0.85), false)
			elif drift_active:
				var drift_eng_f: float = clampf(0.42 + (absf(_ang_vel.y) + absf(_ang_vel.x)) * 0.18, 0.35, 1.15)
				FlightAudio.update_engine(drift_eng_f, false)
			else:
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
		_wing_trails.update_trails(delta, g_load, (boost_t > 0.0) or drift_active, show_trails)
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
		var fired_any_shot: bool = false
		var sparked_rip_stump: bool = false
		for bi in range(count):
			var muzzle := global_position + fwd * (_extent * 0.45)
			var cm_node: Marker3D = null
			var cm_idx: int = (_cannon_i + bi) % maxi(1, _cannon_markers.size())
			if _wing_ripped and not _wing_rip_disabled_cannons.is_empty() and (cm_idx in _wing_rip_disabled_cannons) and _wing_rip_disabled_cannons.size() < _cannon_markers.size():
				# Ripped-off wing cannon cannot fire: emit brief electrical short-circuit spark at torn root!
				if not sparked_rip_stump and _wing_rip_stump != null and is_instance_valid(_wing_rip_stump):
					sparked_rip_stump = true
					_vfx.spawn_explosion(_wing_rip_stump.global_position, 0.34, Color(0.50, 0.92, 1.0), false)
				continue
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
			var bolt_spd: float = get_effective_bolt_speed(shot_dir)
			if player_index == 0 and SquadronState.has_method("should_use_touch_auto_aim") and SquadronState.should_use_touch_auto_aim():
				var aa_d: Dictionary = _find_touch_auto_aim_lead(bolt_spd)
				if not aa_d.is_empty():
					var to_aa: Vector3 = ((aa_d["point"] as Vector3) - muzzle).normalized()
					if fwd.angle_to(to_aa) <= TOUCH_AUTO_AIM_CONE_RAD + 0.03:
						shot_dir = to_aa
						bolt_spd = get_effective_bolt_speed(shot_dir)
			elif locked_target != null and is_instance_valid(locked_target):
				var lp_d := get_lead_point(bolt_spd)
				if not lp_d.is_empty() and float(lp_d["angle"]) < 0.09:
					shot_dir = ((lp_d["point"] as Vector3) - muzzle).normalized()
					bolt_spd = get_effective_bolt_speed(shot_dir)
			_vfx.fire_bolt(muzzle, shot_dir, bolt_spd, bolt_col, 1.0, 1.0, faction, 16.0 * dmg_mul * get_power_weapon_dmg_mul(), true)
			fired_any_shot = true
			if use_ck_ov:
				_vfx.spawn_muzzle_flash(self, ck_ov["local"] as Vector3, bolt_col, clampf(_extent / 12.0, 0.75, 1.45))
			else:
				_vfx.spawn_muzzle_flash(cm_node, Vector3.ZERO if cm_node != null else muzzle, bolt_col, clampf(_extent / 12.0, 0.75, 1.45))
			bolt_emitted.emit(muzzle, shot_dir, bolt_col)
		if ck_flash_n > 0 and _ck_muzzle_light != null and is_instance_valid(_ck_muzzle_light):
			var avg_fx: float = clampf((ck_flash_x_sum / float(ck_flash_n)) * 0.55, -2.4, 2.4)
			_ck_muzzle_light.position = Vector3(avg_fx, 0.20, -1.65)
		_cannon_i += count
		if fired_any_shot:
			var combat_wings_closed: bool = _wings_folded and _has_foldable_combat_wings()
			var wing_heat_mul: float = 2.15 if combat_wings_closed else 1.0
			weapon_heat = minf(1.0, weapon_heat + heat_per_shot * heat_mul * (0.35 if rf_on else 1.0) * wing_heat_mul * get_power_weapon_heat_mul())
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
			vr_rig.update_comfort(delta, _ang_vel.y, _ang_vel.x, _ang_vel.z, boost_t > 0.0)
			if not VRManager.vr_active and camera != null:
				var preview_fov: float = 92.0 if VRManager.vr_reduce_shake else (98.0 if boost_t > 0.0 else 92.0)
				camera.fov = lerpf(camera.fov, preview_fov, 1.0 - exp(-5.8 * delta))
				camera.position = vr_rig.get_effective_eye_pos()
				camera.rotation = Vector3(0.0, 0.0, vr_rig.xr_origin.rotation.z if vr_rig.xr_origin != null else 0.0)
		elif camera != null:
			var use_ck: bool = (cam_mode == 2 and not _free_orbit_active and _cam_look_mode == "normal" and _dpad_look_dir != "rear")
			if use_ck:
				var force_fov_ck: float = 3.5 if _force_reflex_t > 0.0 else 0.0
				var drift_fov_ck: float = 3.2 * drift_factor if (drift_active and not is_zoom) else 0.0
				var tgt_cfov := (38.0 if is_zoom else (COCKPIT_BOOST_FOV if boost_t > 0.0 else COCKPIT_BASE_FOV)) + _atmo_reentry * 4.2 + _atmo_ascent * 3.4 + _atmo_turb * 1.8 + force_fov_ck + drift_fov_ck + _fov_punch
				camera.fov = lerpf(camera.fov, tgt_cfov, 1.0 - exp(-8.0 * delta))
				_cockpit_sway_x = lerpf(_cockpit_sway_x, -yaw_cmd * 0.045, 1.0 - exp(-7.0 * delta))
				_cockpit_sway_y = lerpf(_cockpit_sway_y, pitch_cmd * 0.032, 1.0 - exp(-7.0 * delta))
				_cockpit_sway_roll = lerpf(_cockpit_sway_roll, -yaw_cmd * 0.03, 1.0 - exp(-7.0 * delta))
				if _dpad_look_dir == "left" or _dpad_look_dir == "right" or _dpad_look_dir == "down":
					var dp_yaw: float = 1.72 if _dpad_look_dir == "left" else (-1.72 if _dpad_look_dir == "right" else 0.0)
					var dp_pitch: float = -0.78 if _dpad_look_dir == "down" else 0.06
					var dp_k: float = 1.0 - exp(-15.0 * delta)
					_cockpit_look_yaw = lerpf(_cockpit_look_yaw, dp_yaw, dp_k)
					_cockpit_look_pitch = lerpf(_cockpit_look_pitch, dp_pitch, dp_k)
				elif _cockpit_free_look_active:
					var look_k: float = 1.0 - exp(-12.5 * delta)
					_cockpit_look_yaw = lerpf(_cockpit_look_yaw, _cockpit_look_target_yaw, look_k)
					_cockpit_look_pitch = lerpf(_cockpit_look_pitch, _cockpit_look_target_pitch, look_k)
				else:
					var rec_k: float = 1.0 - exp(-10.5 * delta)
					_cockpit_look_yaw = lerpf(_cockpit_look_yaw, 0.0, rec_k)
					_cockpit_look_pitch = lerpf(_cockpit_look_pitch, 0.0, rec_k)
					if absf(_cockpit_look_yaw) < 0.0005:
						_cockpit_look_yaw = 0.0
					if absf(_cockpit_look_pitch) < 0.0005:
						_cockpit_look_pitch = 0.0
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
				elif _cam_look_mode == "rear" or _dpad_look_dir == "rear":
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
				elif _dpad_look_dir == "left" or _dpad_look_dir == "right":
					_chase_init = false
					var side_s: float = 1.0 if _dpad_look_dir == "left" else -1.0
					var want_loc_s := Vector3(side_s * _extent * 1.28, _extent * 0.24, _extent * 0.26)
					if not _orbit_local_init:
						_orbit_local_off = want_loc_s
						_orbit_local_init = true
					else:
						_orbit_local_off = _orbit_local_off.lerp(want_loc_s, 1.0 - exp(-15.0 * delta))
					var cam_ps := global_transform * _orbit_local_off
					var look_ps := global_position - ship_right * (side_s * _extent * 4.8) + ship_fwd * (_extent * 0.35)
					target_xf = _build_look_xf(cam_ps, look_ps, ship_up)
					target_fov = 68.0
					fov_rate = 9.0
				elif _dpad_look_dir == "down":
					_chase_init = false
					var want_loc_d := Vector3(0.0, _extent * 1.48, _extent * 0.62)
					if not _orbit_local_init:
						_orbit_local_off = want_loc_d
						_orbit_local_init = true
					else:
						_orbit_local_off = _orbit_local_off.lerp(want_loc_d, 1.0 - exp(-14.0 * delta))
					var cam_pd := global_transform * _orbit_local_off
					var look_pd := global_position - ship_up * (_extent * 4.2) + ship_fwd * (_extent * 0.90)
					target_xf = _build_look_xf(cam_pd, look_pd, ship_fwd)
					target_fov = 70.0
					fov_rate = 9.0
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
					# Cinematic Pure Drift chase-camera lag & side-profile framing (reticle stays dead-center!)
					var drift_cam_w: float = clampf(drift_factor, 0.0, 1.0) if drift_active else clampf(drift_factor * 0.40, 0.0, 1.0)
					var drift_vel_dir: Vector3 = _drift_vel_vec.normalized() if _drift_vel_vec.length_squared() > 0.01 else _vel_dir
					var slip_right: float = clampf(drift_vel_dir.dot(ship_right), -1.0, 1.0)
					var cam_target_fwd: Vector3 = ship_fwd
					if drift_cam_w > 0.01 and not _vulture_walking:
						var vel_blend: float = 0.38 * drift_cam_w
						var raw_fwd: Vector3 = ship_fwd * (1.0 - vel_blend) + drift_vel_dir * vel_blend
						if raw_fwd.length_squared() < 0.08:
							var lat_sign: float = -1.0 if yaw_cmd >= 0.0 else 1.0
							raw_fwd = (ship_fwd + ship_right * (lat_sign * 0.42)).normalized()
						else:
							raw_fwd = raw_fwd.normalized()
						cam_target_fwd = raw_fwd
					var want_back: float = _extent * p_back + boost_k * _extent * 0.16 + drift_cam_w * _extent * 0.22 + _recoil * 1.4 + (_extent * 0.18 if _wing_ripped else 0.0)
					var want_h: float = _extent * p_h - pitch_cmd * _extent * 0.08 + (_extent * 0.07 if _wing_ripped else 0.0)
					var want_side: float = -yaw_cmd * _extent * 0.22 - slip_right * _extent * 0.32 * drift_cam_w + _extent * 0.08 * intro_w + (_wing_rip_side * _extent * 0.14 if _wing_ripped else 0.0)
					var desired_up: Vector3 = ship_up
					var stiffness: float = 13.0 if (is_zoom or is_close) else 7.4
					if drift_cam_w > 0.01 and not _vulture_walking:
						stiffness = lerpf(stiffness, 5.2, drift_cam_w)
					if _vulture_walking:
						want_back = _extent * 1.15 + _recoil * 0.8
						want_h = _extent * 0.42
						want_side = 0.0
						desired_up = _walk_normal.normalized() if _walk_normal.length_squared() > 0.001 else ship_up
						stiffness = 11.0
					if not _chase_init or ((not drift_active) and _chase_fwd.dot(cam_target_fwd) < -0.92):
						_chase_fwd = cam_target_fwd
						_chase_up = desired_up
						_chase_back = want_back
						_chase_height = want_h
						_chase_side = want_side
						_chase_init = true
					var fwd_a: float = 1.0 - exp(-stiffness * delta)
					var up_rate: float = 0.85 if _wing_ripped else maxf(3.4, stiffness * 0.44)
					var up_a: float = 1.0 - exp(-up_rate * delta)
					var next_cfwd: Vector3 = _chase_fwd.lerp(cam_target_fwd, fwd_a)
					_chase_fwd = next_cfwd.normalized() if next_cfwd.length_squared() > 0.0001 else cam_target_fwd
					_chase_up = _chase_up.lerp(desired_up, up_a).normalized()
					_chase_back = lerpf(_chase_back, want_back, fwd_a)
					_chase_height = lerpf(_chase_height, want_h, fwd_a)
					_chase_side = lerpf(_chase_side, want_side, 1.0 - exp(-6.5 * delta))

					if _vulture_walking:
						target_fov = (44.0 if is_zoom else 62.0) + _fov_punch
					else:
						var force_fov_ch: float = 4.0 if _force_reflex_t > 0.0 else 0.0
						var drift_fov_ch: float = (4.5 * drift_cam_w) if not is_zoom else 0.0
						target_fov = (40.0 if is_zoom else (76.0 if boost_k > 0.5 else 64.0)) + _atmo_reentry * 7.8 + _atmo_ascent * 5.2 + _atmo_turb * 3.2 + force_fov_ch + drift_fov_ch + _fov_punch
					fov_rate = 10.5 if is_zoom else 5.8
					var shk_vec: Vector3 = ship_right * local_shk_x + _chase_up * local_shk_y - _chase_fwd * local_shk_z
					var cam_pos: Vector3 = global_position - _chase_fwd * _chase_back + _chase_up * _chase_height + ship_right * _chase_side + shk_vec
					var look_dist: float = _extent * (2.8 if _vulture_walking else 5.2)
					var look_up_h: float = _extent * (0.22 if _vulture_walking else p_look_up)
					var look_pt: Vector3 = global_position + ship_fwd * look_dist + _chase_up * look_up_h
					target_xf = _build_look_xf(cam_pos, look_pt, _chase_up)
					var drift_bank_roll: float = clampf(-slip_right * 0.085 - yaw_cmd * 0.045, -0.11, 0.11) * drift_cam_w if not _vulture_walking else 0.0
					var total_roll: float = shk_roll + drift_bank_roll
					if absf(total_roll) > 0.0005:
						target_xf.basis = target_xf.basis * Basis(Vector3.BACK, total_roll)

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
	var use_vec_dust: bool = (drift_factor > 0.05) and velocity_world.length_squared() > 1.0
	if use_vec_dust:
		var loc_flow: Vector3 = -(global_transform.basis.inverse() * velocity_world)
		var flow_dir: Vector3 = loc_flow.normalized()
		var ref_u: Vector3 = Vector3.UP if absf(flow_dir.y) < 0.96 else Vector3.RIGHT
		var sx: Vector3 = ref_u.cross(flow_dir).normalized()
		var sy: Vector3 = flow_dir.cross(sx).normalized()
		var dust_b := Basis(sx, sy, flow_dir * streak_len)
		var step_v: Vector3 = loc_flow * (delta * 1.22)
		for i in range(_dust_offsets.size()):
			var p := _dust_offsets[i] + step_v
			if p.x > 56.0:
				p.x -= 112.0
			elif p.x < -56.0:
				p.x += 112.0
			if p.y > 30.0:
				p.y -= 60.0
			elif p.y < -30.0:
				p.y += 60.0
			if p.z > 28.0:
				p.z -= 143.0
			elif p.z < -115.0:
				p.z += 143.0
			_dust_offsets[i] = p
			mm.set_instance_transform(i, Transform3D(dust_b, p))
		return
	for i in range(_dust_offsets.size()):
		var p := _dust_offsets[i]
		p.z += speed * delta * 1.22
		if p.z > 28.0:
			p.z -= 143.0
		_dust_offsets[i] = p
		mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(1.0, 1.0, streak_len)), p))
