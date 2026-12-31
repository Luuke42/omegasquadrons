extends Node3D

# Battlefront II (2017)+ Starfighter Assault & Galaxy Explorer Battle Scene (v0.5.0).
# Uses photorealistic AI skybox planets & seamless zero-loading Orbit <-> Re-Entry <-> Clouds <-> Surface transitions.
# Strictly 7-bit ASCII.

const _BF2CompositorFX := preload("res://scripts/vfx/bf2_compositor_fx.gd")
const _BF2DecalKit := preload("res://scripts/vfx/bf2_decal_kit.gd")
const _VolumetricCloudDeck := preload("res://scripts/vfx/volumetric_cloud_deck.gd")
const _SkyVolumes := preload("res://scripts/vfx/sky_volumes.gd")
const _DsTrenchFX := preload("res://scripts/vfx/ds_trench_fx.gd")
const _BattlefieldPersistenceFX := preload("res://scripts/vfx/battlefield_persistence_fx.gd")
const _LodCells := preload("res://scripts/world/lod_cells.gd")
const _PhotoMode := preload("res://scripts/ui/photo_mode.gd")

var _world_env: WorldEnvironment
var _bf2_comp_fx: CompositorEffect = null
var _bf2_prev_cam_fwd: Vector3 = Vector3.FORWARD
var _vol_cloud_deck: Node3D = null
var _persistence_fx: Node3D = null
var _key_sun: DirectionalLight3D
var _fill: DirectionalLight3D
var _vfx: SpaceVFX
var _hud: FlightHUD
var _player: PlayerStarfighter
var _player2: PlayerStarfighter = null
var _hud2: FlightHUD = null
var _split_layer: CanvasLayer = null
var _split_bg: ColorRect = null
var _split_box: BoxContainer = null
var _svc1: SubViewportContainer = null
var _svc2: SubViewportContainer = null
var _sv1: SubViewport = null
var _sv2: SubViewport = null
var _shared_overlay_layer: CanvasLayer = null
var _pad_start_prev: Dictionary = {}
var _theater: Dictionary = {}
var _engaged: bool = false
var _level_music_started: bool = false
var _enemy_units: Array[Node3D] = []
var _ally_units: Array[Node3D] = []
var _all_bots: Array[AiSquadronShip] = []
var _bot_respawn_queue: Array[Dictionary] = []
var _wing_form_cd: float = 18.0
var _wing_form_units: Array[AiSquadronShip] = []
var _wing_form_target: Node3D = null
var _wing_form_is_cap: bool = false
var _explorer_cap_respawn_queue: Array[Dictionary] = []
var _explorer_watchdog_t: float = 0.0
var _enemy_caps: Array[SquadronCapital] = []
var _ds_turbolasers: Array = []
var _radar_contacts: Array = []
const MATCH_START_TICKETS: int = 240
const MATCH_ROUND_TIME_CAP: float = 360.0
var _match_start_tickets: int = MATCH_START_TICKETS
var _ally_tickets: int = MATCH_START_TICKETS
var _enemy_tickets: int = MATCH_START_TICKETS
var _player_kills: int = 0
var _player_deaths: int = 0
var _player_score: int = 0
var _round_over: bool = false
var _intermission_t: float = 0.0
var _mp_round_remaining: float = MATCH_ROUND_TIME_CAP
const WATER_LIGHTNING_SCR := preload("res://scripts/vfx/water_lightning_fx.gd")
const HYPERSPACE_ARRIVAL_SCR := preload("res://scripts/vfx/hyperspace_arrival.gd")
const MOBILE_TOUCH_SCR := preload("res://scripts/ui/mobile_touch_controls.gd")
const COCKPIT_LENS_SCR := preload("res://scripts/vfx/cockpit_lens_fx.gd")
const STARSHIP_CRASH_SCR := preload("res://scripts/vfx/starship_crash_fx.gd")
const STAR_WARS_WIPE_SCR := preload("res://scripts/ui/star_wars_wipe.gd")
const EXTENDED_THEATERS_SCR := preload("res://scripts/world/extended_theaters.gd")
const HOTH_BATTLE_SCR := preload("res://scripts/world/hoth_battle.gd")
const WORLD_DEVASTATOR_BATTLE_SCR := preload("res://scripts/world/world_devastator_battle.gd")

var _touch_controls: MobileTouchControls = null
var _lens_fx: CockpitLensFX = null
var _photo_mode: CanvasLayer = null
var _crash_fx: StarshipCrashFX = null
var _sw_wipe: StarWarsWipe = null
var _ext_theater: Node3D = null
var _vulture_perches: VulturePerchController = null
var _extra_subsystems: Array = []
var _match_end_fly_t: float = 0.0
var _match_end_title: String = ""
var _match_end_wiped: bool = false
var _outro_pending_black: bool = false
var _mobile_drs_timer: float = 0.0
var _mobile_drs_ema_fps: float = 60.0
var _mobile_drs_cooldown: float = 0.0

var _kamino_lightning_t: float = 4.0
var _kamino_flash: OmniLight3D = null
var _kamino_ocean_mat: ShaderMaterial = null
var _water_lightning: Node3D = null
var _hyperspace_arrival: Node3D = null
var _umbara_searchlights: Array[Dictionary] = []
var _umbara_t: float = 0.0
var _jakku_fire_lights: Array[Dictionary] = []
var _jakku_aa_origins: Array[Vector3] = []
var _jakku_aa_cd: float = 0.35
var _jakku_t: float = 0.0
var _mandalore_bombardment: MandaloreBombardment = null
var _hoth_battle: Node3D = null
var _hoth_orbital_tyrant: SquadronCapital = null
var _calamari_battle: Node3D = null
var _atollon_escaped: bool = false
var _hoth_ast_shatter_cd: float = 4.5
var _bespin_evac_node: Node3D = null
var _death_star_port: ExtendedTheaters.ReactorCoreTarget = null
var _starkiller_drain_t: float = 0.32
var _starkiller_drain_stage: int = 1
var _starkiller_preview_locked: bool = false
var _starkiller_headlights_auto: bool = false
var _weather_gpu: GPUParticles3D = null
var _weather_gpu_aux: GPUParticles3D = null
var _collision_spheres: Array[Dictionary] = []
var _prev_collision_pos: Dictionary = {}
var _tumbling_asteroids: Array[Dictionary] = []
var _ast_shatter_shards: Array[Dictionary] = []
var _ast_pending_impacts: Array[Dictionary] = []
var _ast_shard_packed: PackedScene = null
var _coruscant_battle_cd: float = 0.25
var _endor_battle_cd: float = 0.35
var _ambient_aa_cd: float = 0.45
var _ds_flak_cd: float = 0.55
var _jakku_plunging_isd: Node3D = null
var _jakku_plunge_origin: Vector3 = Vector3(1080.0, 620.0, -1820.0)
var _jakku_plunge_t: float = 0.0
var _kamino_squall_t: float = 0.0
const BATTLE_OUTRO_SCR := preload("res://scripts/world/battle_outro_director.gd")
const NARKINA5_DIRECTOR_SCR := preload("res://scripts/world/narkina5_director.gd")
const SINTA_GLACIER_DIRECTOR_SCR := preload("res://scripts/world/sinta_glacier_director.gd")
const JAKKU_DIRECTOR_SCR := preload("res://scripts/world/jakku_director.gd")
const BESPIN_CITY_DIRECTOR_SCR := preload("res://scripts/world/bespin_city_director.gd")
var _bespin_director: Node3D = null
const LOTHAL_CITY_DIRECTOR_SCR := preload("res://scripts/world/lothal_city_director.gd")
var _lothal_director: Node3D = null
const MAW_DIRECTOR_SCR := preload("res://scripts/world/maw_black_hole_director.gd")
var _maw_director: Node3D = null
var _narkina_rescue_ships: Array[Dictionary] = []
var _narkina_wake_cd: float = 0.0
var _narkina_director: Node3D = null
var _sinta_director: Node3D = null
var _jakku_director: Node3D = null
var _sinta_tunnel_hl_active: bool = false
var _outro_director: Node3D = null
var _sinta_ice_shards: Array[Dictionary] = []
var _arriving_live: bool = false
var _hs_prestage_held: bool = false
var _hs_prestage_frozen: bool = false
var _pending_col_jobs: Array[Dictionary] = []
var _pending_bot_spawns: Array[Dictionary] = []
var _deferred_cap_colliders: Array[Node3D] = []
var _last_terrain_heights: PackedFloat32Array = PackedFloat32Array()
var _last_terrain_grid_n: int = 0
static var _cached_terrain_meshes: Dictionary = {}
static var _cached_scarif_bathy_tex: ImageTexture = null
static var _scarif_ribbon_aabbs: Array = []
var _remote_peers: Dictionary = {}
var _scoreboard_refresh_t: float = 0.0
var _spatial_audio_t: float = 0.0
var _fleet_parent: Node3D = null
var _sq_center_e: Vector3 = Vector3(40.0, 130.0, -180.0)
var _sq_center_a: Vector3 = Vector3(-60.0, 135.0, -100.0)
var _min_floor_y: float = -160.0
var _bot_spawn_seq: int = 0
var _paused: bool = false
var _tab_held: bool = false

const ALLY_BOT_NAMES: Array[String] = ["Red Two", "Red Three", "Gold Leader", "Rogue Four", "Phoenix-2", "Blue Five"]
const ENEMY_BOT_NAMES: Array[String] = ["Obsidian-1", "Obsidian-4", "Black-3", "Viper-6", "Shadow-7", "Dagger-2"]

var _surface_root: Node3D = null
var _orbital_root: Node3D = null
var _atmo_transition: AtmosphereTransition = null
var _planetary_shield_dome: MeshInstance3D = null
var _planetary_shield_broken: bool = false

const SCARIF_RAM_SCR := preload("res://scripts/world/scarif_hammerhead_ram.gd")

# Scarif 6-Act Cinematic Sequence state
var _scarif_act: int = 1
var _scarif_timer: float = 0.0
var _scarif_isd1: SquadronCapital = null
var _scarif_isd2: SquadronCapital = null
var _scarif_gate: SquadronCapital = null
var _scarif_hammerhead: Node3D = null
var _scarif_ram_ctrl: ScarifHammerheadRam = null
var _scarif_death_star: Node3D = null
var _scarif_beam: MeshInstance3D = null
var _scarif_reinforce: SquadronCapital = null
var _scarif_ram_t: float = -1.0
var _scarif_collapse_t: float = 0.0
var _scarif_impact_t: float = 1.5
var _scarif_impact_pos: Vector3 = Vector3.ZERO
var _scarif_debris_spawned: bool = false
var _scarif_gate_crashed: bool = false
var _scarif_gate_shattered: bool = false
var _scarif_hh_impacted: bool = false
var _scarif_hh_thruster_mats: Array = []
var _scarif_hh_plumes: Array[Node3D] = []
var _scarif_hh_light: OmniLight3D = null
var _scarif_skybox_gate: Node3D = null
var _scarif_shield_mat: ShaderMaterial = null
var _scarif_debris_nodes: Array[Dictionary] = []
var _scarif_ion_cd: float = 0.0
var _scarif_ram_boom_cd: float = 0.0
var _scarif_preview_locked: bool = false
var _scarif_ds_alpha: float = 0.0
var _scarif_ds_announced: bool = false
var _scarif_walkers: Array[Node3D] = []
const SCARIF_WATER_Y: float = -171.0
const SCARIF_ORBIT_Y_SHIFT: float = 900.0
const SCARIF_CITADEL_XZ := Vector2(0.0, -340.0)
const SCARIF_TERRAIN_CENTER := Vector2(0.0, -80.0)
const SCARIF_TERRAIN_SIZE: float = 4200.0
const SCARIF_RIBBONS: Array = [
	# 1. South Landing Pad (SW-0608) foreground peninsula & curving eastern jungle spit
	[-230.0, 515.0, 0.0, 488.0, 62.0, 6.2],
	[0.0, 488.0, 210.0, 455.0, 64.0, 6.4],
	[210.0, 455.0, 390.0, 275.0, 46.0, 6.8],
	[390.0, 275.0, 305.0, 65.0, 42.0, 6.3],
	[305.0, 65.0, 520.0, -55.0, 44.0, 6.7],
	# 2. Mid-South causeway stepping-stone cay & flanking lagoon islets
	[-150.0, 145.0, 115.0, 118.0, 38.0, 5.6],
	[-330.0, 260.0, -210.0, 225.0, 34.0, 5.1],
	[145.0, 255.0, 275.0, 285.0, 30.0, 4.9],
	# 3. West-Southwest Landing Pad (SW-0614) ribbon network
	[-990.0, 245.0, -760.0, 138.0, 66.0, 7.0],
	[-760.0, 138.0, -560.0, 235.0, 48.0, 6.7],
	[-560.0, 235.0, -450.0, 455.0, 46.0, 6.8],
	[-760.0, 138.0, -860.0, -150.0, 44.0, 6.6],
	# 4. Detached Northwest Imperial Outpost & Coastal Spire cay
	[-725.0, -460.0, -520.0, -390.0, 62.0, 6.8],
	# 5. East-Southeast Landing Pad (SE-0602) ribbon network
	[520.0, -55.0, 762.0, 128.0, 64.0, 7.0],
	[762.0, 128.0, 1005.0, -65.0, 50.0, 7.2],
	[1005.0, -65.0, 915.0, -370.0, 46.0, 7.0],
	[762.0, 128.0, 885.0, 435.0, 44.0, 6.8],
	# 6. Northeast Archive Pad (NE-0519) & northern barrier ribbons
	[505.0, -800.0, 675.0, -920.0, 64.0, 7.0],
	[675.0, -920.0, 1055.0, -765.0, 46.0, 7.2],
	[-500.0, -870.0, -115.0, -965.0, 52.0, 7.2],
	[-115.0, -965.0, 285.0, -895.0, 48.0, 7.0],
	[-1130.0, -640.0, -800.0, -775.0, 52.0, 7.4],
	# 7. Outer curving barrier ribbons framing distant lagoon horizon
	[-450.0, 455.0, -315.0, 518.0, 42.0, 6.5],
	[-315.0, 518.0, -210.0, 515.0, 44.0, 6.2],
	[390.0, 275.0, 540.0, 525.0, 44.0, 6.6],
	[540.0, 525.0, 665.0, 775.0, 48.0, 7.0],
	[-1440.0, -110.0, -1210.0, 320.0, 56.0, 7.4],
	[665.0, 775.0, 1185.0, 610.0, 52.0, 7.2],
]
const SCARIF_CARGO_PADS: Array = [
	{"id": "SW-0608", "cx0": 0.0, "cz0": -185.0, "cx1": 0.0, "cz1": 404.0, "px": 0.0, "pz": 480.0, "pw": 92.0, "pd": 78.0},
	{"id": "SW-0614", "cx0": -118.0, "cz0": -278.0, "cx1": -700.0, "cz1": 100.0, "px": -760.0, "pz": 138.0, "pw": 92.0, "pd": 78.0},
	{"id": "SE-0602", "cx0": 118.0, "cz0": -278.0, "cx1": 702.0, "cz1": 90.0, "px": 762.0, "pz": 128.0, "pw": 92.0, "pd": 78.0},
	{"id": "NE-0519", "cx0": 98.0, "cz0": -432.0, "cx1": 558.0, "cz1": -836.0, "px": 612.0, "pz": -884.0, "pw": 92.0, "pd": 78.0},
]
const SCARIF_ISLETS: Array = [
	Vector3(165.0, 415.0, 46.0),
	Vector3(-260.0, 245.0, 36.0),
	Vector3(420.0, -130.0, 42.0),
]
const SCARIF_WADING_SEGS: Array = [
	[Vector2(-205.0, 215.0), Vector2(-175.0, 45.0)],
	[Vector2(215.0, 195.0), Vector2(180.0, 25.0)],
	[Vector2(355.0, -180.0), Vector2(475.0, -310.0)],
]
const SCARIF_WALKER_SCR := preload("res://scripts/world/scarif_walker.gd")
const TX130_TANK_SCR := preload("res://scripts/world/tx130_tank.gd")
const TURBO_TANK_SCR := preload("res://scripts/world/turbo_tank_juggernaut.gd")

# Order 66: Cato Neimoidia (1 vs ALL Solo Jedi Escape) state
var _cato_order66_t: float = 0.0
var _cato_order66_triggered: bool = false
var _cato_ring_node: Node3D = null
var _cato_ring_beacon: OmniLight3D = null
var _cato_ring_halo_mat: StandardMaterial3D = null
var _cato_ring_pos: Vector3 = Vector3(0.0, 310.0, -2450.0)
var _cato_ring_ready: bool = false
var _cato_kills_since_start: int = 0
var _cato_wingmen: Array[AiSquadronShip] = []
const CATO_ORDER66_BETRAYAL_T: float = 2.4
const CATO_RING_CHARGE_TIME: float = 35.0
const CATO_RING_CHARGE_KILLS: int = 4
const SCARIF_GROUND_BATTLE_SCR := preload("res://scripts/world/scarif_ground_battle.gd")
var _scarif_ground_battle: Node3D = null
const REALWORLD_TERRAIN_SCR := preload("res://scripts/world/realworld_terrain.gd")
var _realworld_terrain: Node3D = null
var _scarif_act_labels: Array[String] = [
	"Act 1/6: Disable ISD Persecutor Shield Domes",
	"Act 2/6: ISD Persecutor Disabled - Calling Hammerhead Corvette",
	"Act 3/6: Hammerhead Corvette Ramming ISD Into Shield Gate",
	"Act 4/6: Shield Gate Destroyed - Dive to Scarif Surface",
	"Act 5/6: Imperial Reinforcements Incoming",
	"Act 6/6: Death Star Arrival - Superlaser Ignition",
]

# Endor Death Star II ROTJ Superlaser & Geonosis SPHA-T beam state
var _endor_laser_root: Node3D = null
var _endor_laser_mats: Array[ShaderMaterial] = []
var _endor_laser_light: OmniLight3D = null
var _endor_laser_t: float = 1.95
var _endor_laser_cycle_dur: float = 26.0
var _endor_laser_focal_w: Vector3 = Vector3.ZERO
var _endor_laser_beam_k: float = 1.0
var _endor_laser_main_beams: Array[MeshInstance3D] = []
var _endor_laser_imp_core: MeshInstance3D = null
var _endor_laser_imp_halo: MeshInstance3D = null
var _endor_laser_sparks: MultiMeshInstance3D = null
var _endor_laser_target: SquadronCapital = null
var _endor_laser_target_pos: Vector3 = Vector3(-680.0, 138.0, -780.0)
var _endor_laser_impact_fired: bool = false
var _endor_laser_charge_announced: bool = false
var _endor_ds2_targets: Array[SquadronCapital] = []
var _endor_ds2_reinforce_idx: int = 0
var _geo_spha_mats: Array[ShaderMaterial] = []
var _geo_laser_t: float = 0.0
var _geo_core_ship: Node3D = null
var _geo_core_origin: Vector3 = Vector3(115.0, 92.0, -780.0)
var _geo_core_target: ExtendedTheaters.ReactorCoreTarget = null
var _geo_core_crash_t: float = -1.0
var _geo_core_impacted: bool = false
var _geo_dust_wave: MeshInstance3D = null
var _geo_dust_mat: ShaderMaterial = null
var _geo_sandstorm_vol: Node3D = null
var _geo_sandstorm_mat: ShaderMaterial = null
var _geo_storm_t: float = 0.0
var _geo_storm_intensity: float = 0.74
var _geo_spha_targets: Array[Node3D] = []
var _geo_spha_breach_announced: bool = false
var _geo_hc_collapses: Array[Dictionary] = []
var _geo_spha_beams: Array[Dictionary] = []
var _geo_ataps: Array[Dictionary] = []
var _geo_laats: Array[Dictionary] = []
var _geo_hailfires: Array[Dictionary] = []
var _geo_attes: Array[Vector3] = []
var _geo_spiders: Array[Vector3] = []
var _geo_walkers: Array[Node3D] = []
var _geo_vultures: Array[Dictionary] = []
var _geo_live_missiles: Array[Dictionary] = []
var _geo_battle_t: float = 0.0
var _geo_bolt_cd: float = 0.0
var _geo_expl_cd: float = 0.0
var _geo_missile_mat: Material = null
var _geo_rocket_mat: StandardMaterial3D = null
var _geo_rocket_halo_mat: StandardMaterial3D = null
var _geo_spire_mat: ShaderMaterial = null
var _scene_unique_heroes: Dictionary = {}

const GEO_MISSILE_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 smoke_tail_col : source_color = vec3(0.46, 0.34, 0.24);
uniform vec3 smoke_head_col : source_color = vec3(0.76, 0.62, 0.46);
uniform vec3 motor_col : source_color = vec3(1.0, 0.62, 0.22);
uniform float base_alpha = 0.40;

float gm_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float gm_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(gm_hash(i), gm_hash(i + vec2(1.0, 0.0)), f.x),
		mix(gm_hash(i + vec2(0.0, 1.0)), gm_hash(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float n1 = gm_noise(vec2(UV.x * 4.5, along * 11.0 - TIME * 1.4));
	float n2 = gm_noise(vec2(UV.x * 11.0 + n1 * 1.8, along * 28.0 - TIME * 2.6));
	float billow = n1 * 0.58 + n2 * 0.42;
	float across = abs(UV.x - 0.5) * 2.0;
	float puff_edge = 1.0 - smoothstep(0.10, 0.92, across + (billow - 0.5) * 0.68);
	float erode = smoothstep(0.18, 0.68, billow + along * 0.26);
	float tail_fade = smoothstep(0.0, 0.34, along);
	float head_cap = 1.0 - smoothstep(0.92, 1.0, along);
	float hot_k = smoothstep(0.86, 0.99, along) * (1.0 - smoothstep(0.0, 0.45, across));
	vec3 col = mix(smoke_tail_col, smoke_head_col, smoothstep(0.35, 0.92, along));
	col = mix(col, motor_col * 1.85, hot_k * 0.72);
	float alpha = max(puff_edge * erode * tail_fade * head_cap * base_alpha, hot_k * 0.62);
	if (alpha < 0.008) discard;
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.54);
}
"""

const JAKKU_BREACH_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(1.0, 0.92, 0.70);
uniform vec3 fire_col : source_color = vec3(1.0, 0.44, 0.10);
uniform float intensity = 4.2;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float ang = atan(p.y, p.x);
	float flk = 0.86 + 0.14 * sin(TIME * 9.5 + ang * 3.0) * cos(TIME * 6.2 - r * 5.0);
	float core = exp(-r * r * 14.0);
	float halo = exp(-r * r * 3.2);
	float edge = 1.0 - smoothstep(0.26, 0.96, r);
	vec3 col = mix(fire_col, core_col, clamp(core * 1.25, 0.0, 1.0));
	float e = (core * 1.40 + halo * 0.52) * edge * flk;
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const EXEGOL_SITH_WINDOWS_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 win_crimson : source_color = vec3(1.0, 0.20, 0.14);
uniform vec3 win_ice : source_color = vec3(0.76, 0.88, 1.0);
uniform float win_gain = 1.95;

varying vec3 v_wpos;
varying vec3 v_wn;

float sw_hash(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

void vertex() {
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 wn = normalize(v_wn);
	float vert_m = 1.0 - smoothstep(0.24, 0.44, abs(wn.y));
	if (vert_m < 0.02) discard;
	vec3 cell = floor(v_wpos * vec3(0.22, 0.42, 0.22));
	vec3 f = fract(v_wpos * vec3(0.22, 0.42, 0.22));
	float id = sw_hash(cell);
	float lit = step(0.955, id);
	if (lit < 0.5) discard;
	float box_y = smoothstep(0.26, 0.40, f.y) * (1.0 - smoothstep(0.60, 0.74, f.y));
	float box_x = smoothstep(0.18, 0.34, f.x) * (1.0 - smoothstep(0.66, 0.82, f.x));
	float box_z = smoothstep(0.18, 0.34, f.z) * (1.0 - smoothstep(0.66, 0.82, f.z));
	float pane = box_y * mix(box_x, box_z, step(abs(wn.z), abs(wn.x)));
	float cam_d = length(CAMERA_POSITION_WORLD - v_wpos);
	float dist_f = 1.0 - smoothstep(1400.0, 3200.0, cam_d);
	vec3 wcol = mix(win_crimson, win_ice, step(0.985, id) * 0.65);
	float a = pane * vert_m * dist_f;
	if (a < 0.02) discard;
	ALBEDO = wcol * win_gain * a;
	ALPHA = clamp(a, 0.0, 0.95);
}
"""

const GEO_DUST_WAVE_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, blend_mix;

uniform float progress = 0.0;
uniform vec3 dust_col : source_color = vec3(0.86, 0.56, 0.28);
uniform vec3 fire_col : source_color = vec3(1.0, 0.52, 0.14);

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float ang = atan(p.y, p.x);
	float turb = 0.88 + 0.12 * sin(ang * 11.0 + progress * 4.0) * cos(ang * 7.0 - progress * 3.0);
	float rr = r * turb;
	float ring = exp(-pow((rr - 0.66) / 0.24, 2.0));
	float inner = (1.0 - smoothstep(0.0, 0.72, rr)) * 0.52;
	float fire_edge = exp(-pow((rr - 0.28) / 0.16, 2.0)) * (1.0 - smoothstep(0.15, 0.85, progress));
	vec3 col = mix(dust_col, fire_col, clamp(fire_edge * 0.95 + (1.0 - smoothstep(0.0, 0.35, rr)) * 0.55 * (1.0 - progress), 0.0, 1.0));
	float fade = 1.0 - smoothstep(0.68, 1.0, progress);
	float edge_cut = 1.0 - smoothstep(0.86, 1.0, r);
	ALBEDO = col;
	ALPHA = clamp((ring * 0.78 + inner) * fade * edge_cut, 0.0, 0.86);
}
"""

const SUPERLASER_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.16, 1.0, 0.44);
uniform vec3 core_col : source_color = vec3(0.90, 1.0, 0.94);
uniform float intensity = 4.0;
uniform float pulse_speed = 9.0;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 3.2);
	float sheath = pow(ndv, 1.45);
	float pulse = 0.88 + 0.12 * sin(TIME * pulse_speed - UV.y * 18.0);
	vec3 col = mix(beam_col, core_col, core * 0.82);
	ALBEDO = col * (sheath * 0.65 + core * 0.85) * intensity * pulse;
	ALPHA = clamp(sheath, 0.0, 1.0);
}
"""

const SUPERLASER_DISH_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform float intensity = 1.0;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float disc = 1.0 - smoothstep(0.68, 1.0, r);
	float center = 1.0 - smoothstep(0.0, 0.55, r);
	float rim = exp(-pow((r - 0.88) / 0.11, 2.0)) * 0.55;
	float e = (disc * 0.42 + center * 0.55 + rim) * intensity;
	ALBEDO = mix(vec3(0.12, 1.0, 0.42), vec3(0.84, 1.0, 0.90), center * 0.65) * e;
	ALPHA = clamp(disc * 0.65, 0.0, 0.72);
}
"""

const SCARIF_PLANETARY_SHIELD_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 impact_pos = vec3(0.0, 2310.0, -520.0);
uniform float impact_t = 1.5;
uniform float collapse_t = 0.0;
uniform vec3 gate_pos = vec3(0.0, 2310.0, -520.0);
uniform float shimmer_gain = 1.0;

varying vec3 v_world;
varying vec3 v_local;
varying vec3 v_world_n;

float hex_edge(vec2 p, float lo, float hi) {
	vec2 s = vec2(1.0, 1.7320508);
	vec2 hh = s * 0.5;
	vec2 a = mod(p, s) - hh;
	vec2 b = mod(p - hh, s) - hh;
	vec2 gv = dot(a, a) < dot(b, b) ? a : b;
	vec2 ag = abs(gv);
	float hd = max(dot(ag, vec2(0.5, 0.8660254)), ag.x);
	return smoothstep(lo, hi, hd);
}

void vertex() {
	v_local = VERTEX;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float r = length(v_local.xz);
	vec3 view_dir = normalize(CAMERA_POSITION_WORLD - v_world);
	float ndv = abs(dot(normalize(v_world_n), view_dir));
	float fres = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.55);

	// Zone 1 (r <= 145m): Crisp luminous cyan-turquoise Shield Gate Aperture Iris + bright generator collar
	float hex_iris = hex_edge(v_local.xz * 0.044, 0.445, 0.492);
	float iris_m = 1.0 - smoothstep(134.0, 146.5, r);
	float collar = exp(-pow((r - 138.0) / 8.5, 2.0));
	float iris_pulse = 0.86 + 0.14 * sin(TIME * 2.8 - r * 0.055);
	float zone1_a = ((hex_iris * 0.36 + 0.22 * (1.0 - (r / 145.0) * 0.30)) * iris_m + collar * 0.56) * iris_pulse;

	// Zone 2 (145m < r <= 5800m): Delicate Rogue One planetary shield shimmer around gate
	float out_m = smoothstep(136.0, 154.0, r);
	float outer_fade = 1.0 - smoothstep(3200.0, 5800.0, r);
	float ang = atan(v_local.z, v_local.x);
	float wave1 = 0.5 + 0.5 * sin(r * 0.0085 - TIME * 1.45 + sin(ang * 3.0) * 1.4);
	float wave2 = 0.5 + 0.5 * cos(r * 0.0042 + TIME * 0.85 - ang * 2.0);
	float bands = 0.52 + 0.48 * (wave1 * 0.62 + wave2 * 0.38);
	float hex_out = hex_edge(v_local.xz * 0.024, 0.472, 0.496);
	float hex_near = hex_edge(v_local.xz * 0.044, 0.474, 0.496);
	float gate_halo = exp(-pow(max(0.0, r - 145.0) / 480.0, 1.30)) * out_m;
	float rim_glow = exp(-pow((r - 165.0) / 46.0, 2.0)) * out_m;
	float base_shimmer = (0.042 + fres * 0.095) * bands;
	float hex_shimmer = (hex_out * 0.052 * (0.45 + 0.55 * wave1) + hex_near * 0.032 * gate_halo) * (0.42 + 0.58 * fres);
	float halo_shimmer = gate_halo * (0.115 + hex_out * 0.065) * (0.76 + 0.24 * wave1) + rim_glow * 0.135;
	float zone2_a = (base_shimmer + hex_shimmer + halo_shimmer) * out_m * outer_fade * shimmer_gain;

	// Dynamic Impact Ripple (impact_t < 1.0): crisp electric-cyan shockwave ring + local hex flare
	float imp_e = 0.0;
	float imp_ring_hi = 0.0;
	if (impact_t < 1.0) {
		float d_imp = length(v_world.xz - impact_pos.xz);
		float ring_r = impact_t * 420.0;
		float ring_w = mix(12.0, 38.0, impact_t);
		float shock = exp(-pow((d_imp - ring_r) / ring_w, 2.0));
		float shock2 = exp(-pow((d_imp - ring_r * 0.62) / (ring_w * 0.72), 2.0)) * 0.48;
		float core_flare = exp(-(d_imp * d_imp) / (88.0 * 88.0)) * pow(1.0 - impact_t, 1.35) * 0.62;
		float hex_imp = hex_edge(v_world.xz * 0.048, 0.445, 0.494);
		float hex_zone = exp(-(d_imp * d_imp) / (230.0 * 230.0)) * hex_imp * (1.0 - impact_t * 0.75);
		float imp_fade = pow(1.0 - clamp(impact_t, 0.0, 1.0), 1.15);
		imp_ring_hi = shock * imp_fade;
		imp_e = ((shock * 0.88 + shock2 * 0.55) * (0.72 + hex_imp * 0.95) + core_flare + hex_zone * 0.92) * imp_fade;
	}

	// Radial Collapse Fracture Wave (collapse_t > 0.0)
	float col_mask = 1.0;
	float tear_e = 0.0;
	if (collapse_t > 0.001) {
		float break_r = collapse_t * 6200.0;
		float jagged = sin(ang * 9.0 + collapse_t * 5.0) * 65.0 + cos(ang * 17.0 - collapse_t * 8.0) * 38.0;
		float r_j = r + jagged;
		col_mask = smoothstep(break_r - 220.0, break_r + 65.0, r_j);
		float tear_band = exp(-pow((r_j - break_r) / 145.0, 2.0));
		float tear_core = exp(-pow((r_j - break_r) / 42.0, 2.0));
		float hex_tear = hex_edge(v_local.xz * 0.022, 0.43, 0.493);
		float end_fade = 1.0 - smoothstep(0.88, 1.0, collapse_t);
		tear_e = (tear_band * (0.85 + hex_tear * 1.65) + tear_core * 2.15) * end_fade;
	}

	float intact_a = (zone1_a + zone2_a) * col_mask;
	float total_a = clamp(intact_a + imp_e * 0.56 + tear_e * 0.85, 0.0, 0.94);
	if (total_a < 0.003) discard;

	vec3 cyan_base = vec3(0.10, 0.78, 0.96);
	vec3 cyan_hot = vec3(0.66, 0.98, 1.0);
	float hot_mix = clamp(collar * 0.72 + imp_ring_hi * 0.58 + tear_e * 0.78 + hex_iris * iris_m * 0.35 + hex_out * gate_halo * 0.25, 0.0, 1.0);
	vec3 col = mix(cyan_base, cyan_hot, hot_mix);
	float hdr_boost = 1.25 + zone1_a * 0.75 + collar * 1.15 + imp_e * 1.15 + tear_e * 2.6;
	ALBEDO = col * hdr_boost;
	ALPHA = total_a;
}
"""

const HAMMERHEAD_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(0.88, 0.98, 1.0);
uniform vec3 outer_col : source_color = vec3(0.18, 0.74, 1.0);
uniform float gain = 2.4;

varying float v_along;

void vertex() {
	// CylinderMesh height=42: y=-21 is bottom/nozzle (+X -> 1.0), y=+21 is top/tip (-X -> 0.0)
	v_along = clamp(0.5 - VERTEX.y / 42.0, 0.0, 1.0);
}

void fragment() {
	float along = v_along;
	float tip_fade = smoothstep(0.0, 0.45, along) * pow(along, 1.35);
	float base_soft = 1.0 - smoothstep(0.95, 1.0, along);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_soft = pow(ndv, 1.45);
	float turb = 0.88 + 0.12 * sin(TIME * 28.0 - along * 14.0 + UV.x * 12.566);
	float core_w = pow(ndv, 2.6) * smoothstep(0.22, 0.92, along);
	vec3 col = mix(outer_col, core_col, clamp(core_w * 0.92, 0.0, 1.0));
	float intensity = tip_fade * base_soft * edge_soft * turb;
	ALBEDO = col * intensity * gain;
	ALPHA = clamp(intensity * 0.95, 0.0, 0.95);
}
"""

func _ready() -> void:
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	process_priority = 5
	_scene_unique_heroes.clear()
	_pending_col_jobs.clear()
	_pending_bot_spawns.clear()
	_deferred_cap_colliders.clear()
	_arriving_live = SquadronState.arriving_from_hyperspace and not VRManager.is_vr_or_preview()
	_theater = ShipCatalog.get_theater(SquadronState.selected_map_id)
	var tid_m: String = str(_theater["id"])
	_level_music_started = false
	FlightAudio.set_hangar_ambience(false)
	FlightAudio.set_audio_3d_parent(self)
	if not _arriving_live:
		_start_level_music(0.85)
	_mp_round_remaining = maxf(MATCH_ROUND_TIME_CAP, float(SquadronState.mp_round_seconds))

	_world_env = WorldEnvironment.new()
	add_child(_world_env)
	_key_sun = DirectionalLight3D.new()
	add_child(_key_sun)
	_fill = DirectionalLight3D.new()
	add_child(_fill)
	CinemaFX.set_sky_volumes(tid_m if _wants_sky_volumes(tid_m) else "")
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, tid_m)
	CinemaFX.apply_pc_graphics(_world_env, _key_sun, get_viewport())
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	VRManager.apply_vr_graphics(_world_env, _key_sun, get_viewport())
	CinemaFX.apply_theater_bounce_lights(self, tid_m, SquadronState.pc_gfx_quality)
	_bf2_comp_fx = _BF2CompositorFX.apply_to_world_env(_world_env, get_viewport(), SquadronState.pc_gfx_quality, VRManager.is_vr_or_preview(), SquadronState.is_mobile_mode(), CinemaFX.is_space_battle(str(_theater.get("id", ""))))
	if SquadronState.has_signal("pc_settings_changed") and not SquadronState.pc_settings_changed.is_connected(_on_pc_settings_changed):
		SquadronState.pc_settings_changed.connect(_on_pc_settings_changed)
	if not VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.connect(_on_vr_state_changed)

	_match_start_tickets = SquadronState.get_match_start_tickets(MATCH_START_TICKETS) if SquadronState.has_method("get_match_start_tickets") else MATCH_START_TICKETS
	_ally_tickets = _match_start_tickets
	_enemy_tickets = _match_start_tickets
	_surface_root = Node3D.new()
	_surface_root.name = "SurfaceWorld"
	add_child(_surface_root)

	_orbital_root = Node3D.new()
	_orbital_root.name = "OrbitalWorld"
	add_child(_orbital_root)

	_vfx = SpaceVFX.new()
	_vfx.player_neutral = SquadronState.explorer_mode
	_vfx.player_landed_hit.connect(_on_player_intervened)
	_vfx.explosion_spawned.connect(_on_explosion_spawned)
	add_child(_vfx)

	_lens_fx = COCKPIT_LENS_SCR.new()
	add_child(_lens_fx)
	_lens_fx.set_filmic_profile(str(_theater.get("id", "")))
	if tid_m == "mustafar":
		if _lens_fx.has_method("set_ambient_heat_shimmer"):
			_lens_fx.call("set_ambient_heat_shimmer", 0.28, Color(1.0, 0.42, 0.12))
		if _lens_fx.has_method("set_ambient_ash_embers"):
			_lens_fx.call("set_ambient_ash_embers", 0.28)
	var old_vig: Node = get_node_or_null("PanavisionVignetteLayer")
	if old_vig is CanvasLayer:
		(old_vig as CanvasLayer).visible = false
	_persistence_fx = _BattlefieldPersistenceFX.get_or_create(self)
	_make_cloud_deck(tid_m)
	_crash_fx = STARSHIP_CRASH_SCR.new()
	add_child(_crash_fx)
	if _crash_fx.has_method("set_persistence_fx"):
		_crash_fx.call("set_persistence_fx", _persistence_fx)
	_sw_wipe = STAR_WARS_WIPE_SCR.new()
	add_child(_sw_wipe)
	_ext_theater = EXTENDED_THEATERS_SCR.new()
	add_child(_ext_theater)
	_ext_theater.connect("reactor_destroyed_notice", func(msg: String, col: Color):
		if _hud != null:
			_hud.show_notice(msg, col, 4.5)
		if _lens_fx != null:
			_lens_fx.trigger_flare(col, 0.72, Vector2(0.5, 0.48), 0.75)
	)
	_ext_theater.connect("objective_ticket_delta", func(team_damaged: String, ticket_loss: int):
		_apply_objective_ticket_delta(team_damaged, ticket_loss)
	)

	_hud = FlightHUD.new()
	add_child(_hud)
	_hud.open_hangar.connect(_return_to_main_menu)
	_hud.open_galaxy_map.connect(_return_to_main_menu)
	_hud.ability_clicked.connect(func(slot: int): _player.trigger_ability(slot))
	_hud.pause_toggled.connect(_on_pause_toggled)
	if _hud.has_signal("pause_respawn_requested"):
		_hud.pause_respawn_requested.connect(_on_pause_respawn_requested)
	_hud.photo_mode_requested.connect(open_photo_mode)
	_hud.next_map_requested.connect(_rotate_to_next_map)
	if _hud.has_signal("next_chronological_map_requested"):
		_hud.next_chronological_map_requested.connect(_launch_next_chronological_map)
	if _hud.has_method("set_next_chronological_map_label"):
		_hud.set_next_chronological_map_label(_get_next_chronological_button_label())
	if _hud.has_signal("rematch_requested"):
		_hud.rematch_requested.connect(_restart_current_battle)
	_hud.settings_changed.connect(func():
		if _player != null:
			_player.set_atmo_bank_enabled(not bool(_theater.get("orbital", false)))
		if _player2 != null:
			_player2.set_atmo_bank_enabled(not bool(_theater.get("orbital", false)))
	)
	_hud.splitscreen_settings_changed.connect(_apply_splitscreen_layout)
	_hud.mobile_gfx_changed.connect(func():
		CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	)
	_hud.mobile_controls_changed.connect(func():
		if _touch_controls != null:
			_touch_controls.sync_visibility(true)
	)
	_hud.camera_toggle_requested.connect(func():
		if _player != null: _player.cycle_camera()
	)
	_hud.respawn_ship_confirmed.connect(_on_respawn_ship_confirmed)

	_player = PlayerStarfighter.new()
	_player.player_index = 0
	_player.input_device = SquadronState.p1_input_device if (SquadronState.splitscreen_enabled and not VRManager.is_vr_or_preview()) else "auto"
	_player.enable_engine_audio = true
	_player.add_to_group("player")
	if tid_m == "scarif":
		_player.spawn_pos = Vector3(0.0, 1680.0 + SCARIF_ORBIT_Y_SHIFT, 520.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-10.0, 0.0, 0.0)
	elif tid_m == "death_star":
		_player.spawn_pos = Vector3(0.0, 96.0, 420.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.0, 0.0, 0.0)
	elif tid_m == "lucrehulk_dock" or tid_m == "naboo":
		_player.spawn_pos = Vector3(0.0, 118.0, 320.0)
		_player.position = _player.spawn_pos
	elif tid_m == "mandalore":
		_player.spawn_pos = Vector3(0.0, 95.0, 420.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-3.0, 0.0, 0.0)
	elif tid_m == "jakku":
		_player.spawn_pos = Vector3(0.0, 108.0, 410.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-3.5, 0.0, 0.0)
	elif tid_m == "tatooine":
		_player.spawn_pos = Vector3(520.0, -42.0, 580.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.0, 32.0, 0.0)
	elif tid_m == "geonosis":
		if SquadronState.selected_faction == "empire":
			_player.spawn_pos = Vector3(80.0, 145.0, -1620.0)
			_player.position = _player.spawn_pos
			_player.rotation_degrees = Vector3(-4.0, 180.0, 0.0)
		else:
			_player.spawn_pos = Vector3(0.0, 74.0, 480.0)
			_player.position = _player.spawn_pos
			_player.rotation_degrees = Vector3(-3.5, 0.0, 0.0)
	elif tid_m == "hoth":
		_player.spawn_pos = Vector3(0.0, 56.0, 480.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.5, 0.0, 0.0)
	elif tid_m == "mon_cala":
		_player.spawn_pos = Vector3(0.0, 32.0, 430.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-5.0, 0.0, 0.0)
	elif tid_m == "narkina_5":
		_player.spawn_pos = Vector3(0.0, -74.0, 740.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.0, 0.0, 0.0)
	elif tid_m == "cato_neimoidia":
		_player.spawn_pos = Vector3(0.0, 155.0, 1180.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.0, 0.0, 0.0)
	elif tid_m == "sinta_glacier":
		_player.spawn_pos = Vector3(0.0, 56.0, 5400.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-1.5, 0.0, 0.0)
	elif tid_m == "bespin_sunset":
		_player.spawn_pos = Vector3(0.0, 215.0, 540.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.5, 0.0, 0.0)
	elif tid_m == "eadu":
		_player.spawn_pos = Vector3(0.0, 118.0, 620.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-4.0, 0.0, 0.0)
	elif tid_m == "lothal":
		_player.spawn_pos = Vector3(-320.0, 152.0, 1860.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-3.5, 0.0, 0.0)
	elif tid_m == "dathomir":
		_player.spawn_pos = Vector3(0.0, 68.0, 820.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-3.0, 0.0, 0.0)
	elif tid_m == "the_maw":
		_player.spawn_pos = Vector3(0.0, 120.0, 620.0)
		_player.position = _player.spawn_pos
		_player.rotation_degrees = Vector3(-3.0, 0.0, 0.0)
	else:
		_player.spawn_pos = Vector3(0.0, 125.0, 420.0)
		_player.position = _player.spawn_pos
	add_child(_player)
	_player.setup(SquadronState.selected_ship_id, SquadronState.selected_faction, _vfx)
	var is_orb_t: bool = bool(_theater.get("orbital", false))
	var is_wat_t: bool = (tid_m == "kamino" or tid_m == "scarif" or tid_m == "mon_cala" or tid_m == "narkina_5")
	var flr_y_t: float = -175.0 if (tid_m == "kamino" or tid_m == "mon_cala") else (-148.0 if tid_m == "narkina_5" else (-1260.0 if tid_m == "cato_neimoidia" else (-171.0 if tid_m == "scarif" else (-14.0 if tid_m == "death_star" else (-205.0 if tid_m == "geonosis" else (-155.0 if tid_m == "tatooine" else (-480.0 if (tid_m == "bespin_sunset" or tid_m == "bespin_day") else (-132.0 if tid_m == "mandalore" else (-130.0 if (tid_m == "eadu" or tid_m == "lothal") else -135.0)))))))))
	_player.set_crash_fx(_crash_fx, is_orb_t, flr_y_t, is_wat_t)
	_apply_theater_map_bounds(_player, tid_m, flr_y_t)
	_player.set_atmo_bank_enabled(not is_orb_t)
	_player.await_external_respawn = (not SquadronState.explorer_mode)
	_player.player_damaged.connect(func(d: float): _hud.notify_damage(d <= 0.0))
	_player.player_destroyed.connect(_on_player_destroyed)
	_player.respawn_choice_needed.connect(_on_player_respawn_choice_needed)
	_player.hud_notice.connect(func(msg: String, col: Color, dur: float): _hud.show_notice(msg, col, dur))
	_player.bolt_emitted.connect(_on_player_bolt_emitted)
	_player.tow_cable_requested.connect(_on_tow_cable_requested)
	if _player.has_signal("hud_visibility_toggle_requested"):
		_player.connect("hud_visibility_toggle_requested", func(): _on_hud_visibility_toggle_requested(_hud))
	_vfx.register_target(_player)

	_vulture_perches = VulturePerchController.new()
	add_child(_vulture_perches)
	if _arriving_live:
		CollisionBaker.defer_queue.clear()
		CollisionBaker.defer_active = true
	_build_theater_world()
	_BF2DecalKit.dress_landmark_decals(tid_m, self, _orbital_root if tid_m == "fondor" else null)
	_spawn_fleet()
	_bake_world_collisions(tid_m)
	CollisionBaker.defer_active = false
	_wire_multiplayer_signals()
	if SquadronState.splitscreen_enabled and not VRManager.is_vr_or_preview() and not SquadronState.is_mobile_platform():
		_setup_splitscreen_player2_and_viewports(tid_m)
	_player.set_enemy_targets(_enemy_units)
	_seed_cinematic_laser_fire()

	if tid_m == "scarif" or tid_m == "bespin_sunset" or tid_m == "bespin_day" or tid_m == "hoth" or tid_m == "geonosis" or tid_m == "mandalore" or tid_m == "kamino" or tid_m == "umbara" or tid_m == "jakku" or tid_m == "tatooine" or tid_m == "mon_cala" or tid_m == "mustafar" or tid_m == "exegol" or tid_m == "narkina_5" or tid_m == "cato_neimoidia" or tid_m == "eadu" or tid_m == "lothal":
		_atmo_transition = AtmosphereTransition.new()
		add_child(_atmo_transition)
		var bz_surf_y: float = _sample_surface_ground_y(tid_m, 0.0, -400.0) + 120.0
		_atmo_transition.set_battle_zone_center(Vector3(0.0, bz_surf_y, -400.0))
		_atmo_transition.setup(_world_env, _key_sun, _fill, _player, _surface_root, tid_m, _orbital_root, tid_m == "scarif")
		if tid_m == "scarif" and _planetary_shield_dome != null:
			_atmo_transition.register_orbital_shield_dome(_planetary_shield_dome)

	if _vfx != null and _vfx.has_signal("seismic_charge_detonated"):
		_vfx.connect("seismic_charge_detonated", _on_seismic_shatter_asteroids)
	if _vfx != null and _vfx.has_signal("ai_friendly_fire_hit"):
		_vfx.connect("ai_friendly_fire_hit", _on_ai_friendly_fire_hit)
	if _vfx != null and _vfx.has_signal("ai_ion_disabled"):
		_vfx.connect("ai_ion_disabled", _on_ai_ion_disabled)
	if _player != null and _player.has_signal("ion_stunned"):
		_player.connect("ion_stunned", _on_player_ion_stunned)
	if _player != null and _player.has_signal("wing_ripped"):
		_player.connect("wing_ripped", func(_s: float, _d: float):
			if _hud != null:
				_hud.notify_damage(false)
		)
	if tid_m in ["umbara", "kamino", "sullust", "exegol", "eadu"]:
		_player.set_headlights_enabled(true, true)
		if _player2 != null:
			_player2.set_headlights_enabled(true, true)

	var pre_warm_hs: bool = SquadronState.hyperspace_prestaging and not VRManager.is_vr_or_preview()
	if SquadronState.arriving_from_hyperspace and not VRManager.is_vr_or_preview():
		SquadronState.arriving_from_hyperspace = false
		_hyperspace_arrival = HYPERSPACE_ARRIVAL_SCR.new()
		add_child(_hyperspace_arrival)
		if _hyperspace_arrival.has_signal("arrival_exited_hyperspace"):
			_hyperspace_arrival.connect("arrival_exited_hyperspace", func():
				_start_level_music(1.25)
			)
		if _hyperspace_arrival.has_method("set_world_ready"):
			_hyperspace_arrival.call("set_world_ready", _pending_col_jobs.is_empty() and _pending_bot_spawns.is_empty())
		_hyperspace_arrival.call("start_arrival", _player, tid_m, SquadronState.selected_faction, SquadronState.selected_era, bool(_theater.get("orbital", false)), pre_warm_hs)
	elif not _level_music_started and not pre_warm_hs:
		_start_level_music(0.85)

	_hud.set_explorer_status(SquadronState.explorer_mode, _engaged)
	_hud.visible = (not VRManager.is_vr_or_preview()) and (not pre_warm_hs)
	if not VRManager.is_vr_or_preview() and (SquadronState.is_mobile_platform() or not SquadronState.splitscreen_enabled):
		_touch_controls = MOBILE_TOUCH_SCR.new()
		add_child(_touch_controls)
		_touch_controls.setup(_player, _hud)
		if not SquadronState.active_input_mode_changed.is_connected(_on_mobile_input_mode_changed):
			SquadronState.active_input_mode_changed.connect(_on_mobile_input_mode_changed)
		if not SquadronState.mobile_settings_changed.is_connected(_on_mobile_settings_changed):
			SquadronState.mobile_settings_changed.connect(_on_mobile_settings_changed)
		if pre_warm_hs:
			_touch_controls.set_suppressed(true)
		elif SquadronState.is_mobile_platform() or SquadronState.should_show_touch_controls():
			var mob_msg := "TOUCH CONTROLS ACTIVE  |  GAMEPAD AUTO-DETECT ON" if SquadronState.should_show_touch_controls() else "GAMEPAD ACTIVE  |  TOUCH HUD HIDDEN"
			_hud.show_notice(mob_msg, Color(0.70, 0.94, 1.0), 3.4)
		else:
			_hud.show_notice("CLICK TO LOCK MOUSE  |  Y INVERTED: " + ("ON" if SquadronState.invert_flight_y else "OFF") + " [I]", Color(0.70, 0.94, 1.0), 3.4)
	if pre_warm_hs:
		_hs_prestage_held = true
		_hs_prestage_frozen = false
		_set_prestage_actors_frozen(true)

func _set_prestage_actors_frozen(frozen: bool) -> void:
	if _player != null and is_instance_valid(_player):
		_player.paused = frozen
		if frozen:
			FlightAudio.stop_engine()
	if _player2 != null and is_instance_valid(_player2):
		_player2.paused = frozen
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.set_process(not frozen)
	for b in _all_bots:
		if b != null and is_instance_valid(b):
			b.set_process(not frozen)
			b.set_physics_process(not frozen)
	for ch in get_children():
		if ch is SquadronCapital:
			ch.set_process(not frozen)
	if _orbital_root != null and is_instance_valid(_orbital_root):
		for oc in _orbital_root.get_children():
			if oc is SquadronCapital:
				oc.set_process(not frozen)
	if _surface_root != null and is_instance_valid(_surface_root):
		for sc in _surface_root.get_children():
			if sc is SquadronCapital:
				sc.set_process(not frozen)
	if _hud != null and is_instance_valid(_hud):
		_hud.visible = (not frozen) and (not VRManager.is_vr_or_preview())
	if _hud2 != null and is_instance_valid(_hud2):
		_hud2.visible = (not frozen) and (not VRManager.is_vr_or_preview())
	if _touch_controls != null and is_instance_valid(_touch_controls):
		_touch_controls.set_suppressed(frozen)

func is_prestage_world_ready() -> bool:
	var caps_ok: bool = (_hyperspace_arrival == null) or (not is_instance_valid(_hyperspace_arrival)) or (not _hyperspace_arrival.has_method("is_all_capitals_prepped")) or bool(_hyperspace_arrival.call("is_all_capitals_prepped"))
	return _pending_col_jobs.is_empty() and _pending_bot_spawns.is_empty() and _deferred_cap_colliders.is_empty() and caps_ok

func set_hyperspace_tunnel_freeze(frozen: bool) -> void:
	_hs_prestage_frozen = frozen
	visible = not frozen

func release_from_hyperspace() -> void:
	_hs_prestage_held = false
	_hs_prestage_frozen = false
	visible = true
	FlightAudio.set_audio_3d_parent(self)
	_set_prestage_actors_frozen(false)
	if _player != null and is_instance_valid(_player) and _player.enable_engine_audio:
		FlightAudio.start_engine(_player.ship_id)
	if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_prestage_hold"):
		_hyperspace_arrival.call("set_prestage_hold", false)
	elif not _level_music_started:
		_start_level_music(1.15)
	if _hud != null and is_instance_valid(_hud):
		if SquadronState.is_mobile_platform() or SquadronState.should_show_touch_controls():
			var mob_msg := "TOUCH CONTROLS ACTIVE  |  GAMEPAD AUTO-DETECT ON" if SquadronState.should_show_touch_controls() else "GAMEPAD ACTIVE  |  TOUCH HUD HIDDEN"
			_hud.show_notice(mob_msg, Color(0.70, 0.94, 1.0), 3.4)
		else:
			_hud.show_notice("CLICK TO LOCK MOUSE  |  Y INVERTED: " + ("ON" if SquadronState.invert_flight_y else "OFF") + " [I]", Color(0.70, 0.94, 1.0), 3.4)

func _apply_theater_map_bounds(pl: PlayerStarfighter, tid_m: String, flr_y: float) -> void:
	if pl == null:
		return
	if tid_m == "death_star":
		# Vast 6.4 km x 6.0 km playable Death Star surface sector over a 39 km curved armored moon cap!
		pl.set_map_bounds(Vector3(-3200.0, -4.0, -4200.0), Vector3(3200.0, 2400.0, 1800.0), Vector3(0.0, 145.0, -900.0))
	elif tid_m == "geonosis":
		# Vast 20 km x 20 km real-world DEM combat sector (deep -205m floor clears Trippa arches; full 5600m orbit ceiling!)
		pl.set_map_bounds(Vector3(-8400.0, -205.0, -9000.0), Vector3(8400.0, 5600.0, 7800.0), Vector3(0.0, 140.0, -600.0))
	elif tid_m == "sinta_glacier":
		# Colossal 20 km floating glacier continent + 5-route pure-ice tunnel network & 1.4 km Central Ice Atrium!
		pl.set_map_bounds(Vector3(-19500.0, -8200.0, -21000.0), Vector3(19500.0, 9200.0, 15000.0), Vector3(0.0, 150.0, -5600.0))
	elif tid_m == "narkina_5":
		# Vast Andor mirror lake with 6 monumental 850m brutalist hydro-prisons & distant quarry headlands!
		pl.set_map_bounds(Vector3(-5600.0, flr_y + 10.0, -6000.0), Vector3(5600.0, 5600.0, 3200.0), Vector3(-40.0, -30.0, -580.0))
	elif tid_m == "cato_neimoidia":
		# Colossal 18km x 16km Cato Neimoidia karst pillar forest, 5.2km mossy arches & 3.8km catenary bridge cities!
		pl.set_map_bounds(Vector3(-9600.0, -1200.0, -10800.0), Vector3(9600.0, 5600.0, 5200.0), Vector3(0.0, 140.0, -1450.0))
	elif tid_m == "bespin_sunset" or tid_m == "bespin_day":
		# Colossal 4.6 km playable Cloud City floating metropolis + surrounding golden/daytime cloud sea canyons!
		pl.set_map_bounds(Vector3(-5800.0, -480.0, -6800.0), Vector3(5800.0, 5600.0, 3600.0), Vector3(0.0, 210.0, -1400.0))
	elif tid_m == "eadu":
		pl.set_map_bounds(Vector3(-4800.0, flr_y + 10.0, -5600.0), Vector3(4800.0, 5600.0, 3200.0), Vector3(0.0, 150.0, -780.0))
	elif tid_m == "lothal":
		# Vast 15.2 km x 15.2 km Lothal Capital Megacity + Golden Farmlands & Ezra's Distant Comms Tower (5.5 km out)!
		pl.set_map_bounds(Vector3(-7600.0, flr_y + 10.0, -8400.0), Vector3(7600.0, 5600.0, 6800.0), Vector3(0.0, 180.0, -1400.0))
	elif tid_m == "dathomir":
		# Vast orbital space sector above blood-red planet Dathomir: New Republic vs Thrawn's Chimaera, Eye of Sion & Imperial Remnants!
		pl.set_map_bounds(Vector3(-5200.0, -1400.0, -6000.0), Vector3(5200.0, 2600.0, 3600.0), Vector3(0.0, 120.0, -820.0))
	elif tid_m == "the_maw":
		# Kessel Run Lagrange corridor between Twin Black Holes (Maw Alpha & Maw Beta) + Maw Installation!
		pl.set_map_bounds(Vector3(-4600.0, -1800.0, -5400.0), Vector3(4600.0, 2600.0, 3400.0), Vector3(0.0, 100.0, -1000.0))
	elif tid_m == "jakku" or tid_m == "tatooine" or tid_m == "hoth":
		# Vast 20 km x 20 km real-world DEM combat sector (16.8 km x 16.8 km playable space; generous 5600m orbit ceiling!)
		pl.set_map_bounds(Vector3(-8400.0, flr_y + 10.0, -9000.0), Vector3(8400.0, 5600.0, 7800.0), Vector3(0.0, 140.0, -600.0))
	else:
		pl.set_map_bounds(Vector3(-2800.0, flr_y + 10.0, -3400.0), Vector3(2800.0, 5600.0, 2400.0), Vector3(0.0, 160.0, -500.0))

func _setup_splitscreen_player2_and_viewports(tid_m: String) -> void:
	var p1_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var is_vs: bool = (SquadronState.splitscreen_mode == "versus")
	var p2_fac: String = ("alliance" if p1_fac == "empire" else "empire") if is_vs else p1_fac
	var pool_key := "enemy_ships" if (p2_fac == "empire") else "ally_ships"
	var p2_pool: Array = _theater.get(pool_key, [str(_theater.get("ship", "ywing"))])
	var p2_ship: String = SquadronState.p2_ship_id
	if not ShipCatalog.SHIPS.has(p2_ship) or (is_vs and str(ShipCatalog.get_ship(p2_ship).get("faction", "")) != p2_fac):
		p2_ship = str(p2_pool[0])

	_player2 = PlayerStarfighter.new()
	_player2.player_index = 1
	_player2.input_device = SquadronState.p2_input_device
	_player2.enable_engine_audio = false
	_player2.add_to_group("player")
	if is_vs:
		_player2.spawn_pos = Vector3(0.0, _player.spawn_pos.y + 8.0, -340.0)
		_player2.position = _player2.spawn_pos
		_player2.rotation_degrees = Vector3(0.0, 180.0, 0.0)
	else:
		_player2.spawn_pos = _player.spawn_pos + Vector3(34.0, -4.0, 14.0)
		_player2.position = _player2.spawn_pos
		_player2.rotation_degrees = _player.rotation_degrees
	add_child(_player2)
	_player2.setup(p2_ship, p2_fac, _vfx)
	var flr_y_p2: float = -175.0 if (tid_m == "kamino" or tid_m == "mon_cala") else (-148.0 if tid_m == "narkina_5" else (-1260.0 if tid_m == "cato_neimoidia" else (-171.0 if tid_m == "scarif" else (-14.0 if tid_m == "death_star" else (-480.0 if (tid_m == "bespin_sunset" or tid_m == "bespin_day") else (-132.0 if tid_m == "mandalore" else (-130.0 if (tid_m == "eadu" or tid_m == "lothal") else -135.0)))))))
	_apply_theater_map_bounds(_player2, tid_m, flr_y_p2)
	_player2.set_atmo_bank_enabled(not bool(_theater.get("orbital", false)))
	_player2.player_damaged.connect(func(d: float):
		if _hud2 != null: _hud2.notify_damage(d <= 0.0)
	)
	_player2.player_destroyed.connect(func():
		if not SquadronState.explorer_mode:
			if is_vs:
				_enemy_tickets = maxi(0, _enemy_tickets - 4)
			else:
				_ally_tickets = maxi(0, _ally_tickets - 4)
			_check_match_end()
	)
	_player2.hud_notice.connect(func(msg: String, col: Color, dur: float):
		if _hud2 != null: _hud2.show_notice(msg, col, dur)
	)
	if _player2.has_signal("hud_visibility_toggle_requested"):
		_player2.connect("hud_visibility_toggle_requested", func(): _on_hud_visibility_toggle_requested(_hud2))
	_vfx.register_target(_player2)

	if is_vs:
		_enemy_units.append(_player2)
		var p2_tgts: Array[Node3D] = []
		for au in _ally_units:
			p2_tgts.append(au)
		p2_tgts.append(_player)
		_player2.set_enemy_targets(p2_tgts)
		_radar_contacts.append({"node": _player2, "team": "enemy"})
	else:
		_ally_units.append(_player2)
		_player2.set_enemy_targets(_enemy_units)
		_radar_contacts.append({"node": _player2, "team": "ally"})

	# Build shared full-screen overlay layer for Pause / Scoreboard / Intermission
	_shared_overlay_layer = CanvasLayer.new()
	_shared_overlay_layer.layer = 30
	_shared_overlay_layer.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(_shared_overlay_layer)
	for ov in _hud.get_shared_overlays():
		if ov.get_parent() != null:
			ov.get_parent().remove_child(ov)
		_shared_overlay_layer.add_child(ov)

	# Build dual SubViewport splitscreen containers with 4px Holo-Blue divider
	_split_layer = CanvasLayer.new()
	_split_layer.layer = 5
	add_child(_split_layer)

	_split_bg = ColorRect.new()
	_split_bg.color = Color(0.10, 0.48, 0.88, 1.0)
	_split_bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	_split_layer.add_child(_split_bg)

	_split_box = HBoxContainer.new() if SquadronState.splitscreen_layout == "vertical" else VBoxContainer.new()
	_split_box.set_anchors_preset(Control.PRESET_FULL_RECT)
	_split_box.add_theme_constant_override("separation", 4)
	_split_bg.add_child(_split_box)

	var shared_w3d := get_viewport().world_3d
	_svc1 = SubViewportContainer.new()
	_svc1.stretch = true
	_svc1.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_svc1.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_split_box.add_child(_svc1)

	_sv1 = SubViewport.new()
	_sv1.world_3d = shared_w3d
	_sv1.transparent_bg = false
	_sv1.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_svc1.add_child(_sv1)

	_svc2 = SubViewportContainer.new()
	_svc2.stretch = true
	_svc2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_svc2.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_split_box.add_child(_svc2)

	_sv2 = SubViewport.new()
	_sv2.world_3d = shared_w3d
	_sv2.transparent_bg = false
	_sv2.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_svc2.add_child(_sv2)
	_apply_split_quality()

	_player.attach_camera_to_viewport(_sv1)
	_player2.attach_camera_to_viewport(_sv2)

	# Reparent P1 HUD into SubViewport 1 and create compact P2 HUD in SubViewport 2
	if _hud.get_parent() != null:
		_hud.get_parent().remove_child(_hud)
	_sv1.add_child(_hud)

	_hud2 = FlightHUD.new()
	_sv2.add_child(_hud2)
	_hud2.ability_clicked.connect(func(slot: int):
		if _player2 != null: _player2.trigger_ability(slot)
	)
	_hud2.set_explorer_status(SquadronState.explorer_mode, _engaged)
	_apply_splitscreen_layout()

	if tid_m == "scarif" and _hud2 != null:
		_hud2.show_notice("P2 READY - " + SquadronState.get_input_device_label(SquadronState.p2_input_device, true), Color(0.95, 0.84, 0.45), 3.0)

func _apply_split_quality() -> void:
	for sv: SubViewport in [_sv1, _sv2]:
		if sv != null and is_instance_valid(sv):
			CinemaFX.apply_pc_graphics(null, null, sv)

func _apply_splitscreen_layout() -> void:
	if _split_bg == null or _svc1 == null or _svc2 == null:
		return
	var want_vert: bool = (SquadronState.splitscreen_layout == "vertical")
	var is_vert: bool = (_split_box is HBoxContainer)
	if want_vert != is_vert:
		var old_box := _split_box
		var new_box: BoxContainer = HBoxContainer.new() if want_vert else VBoxContainer.new()
		new_box.set_anchors_preset(Control.PRESET_FULL_RECT)
		new_box.add_theme_constant_override("separation", 4)
		_split_bg.add_child(new_box)
		old_box.remove_child(_svc1)
		old_box.remove_child(_svc2)
		new_box.add_child(_svc1)
		new_box.add_child(_svc2)
		old_box.queue_free()
		_split_box = new_box
	if _player != null:
		_player.set_input_device(SquadronState.p1_input_device)
		if _player.cam_mode != SquadronState.default_cam_mode:
			_player.set_camera_mode(SquadronState.default_cam_mode, false)
	if _player2 != null:
		_player2.set_input_device(SquadronState.p2_input_device)
		if _player2.cam_mode != SquadronState.p2_cam_mode:
			_player2.set_camera_mode(SquadronState.p2_cam_mode, false)
	if _hud != null:
		_hud.set_split_pane(0, "P1  |  " + SquadronState.get_input_device_label(SquadronState.p1_input_device, true), SquadronState.p1_input_device, true)
	if _hud2 != null:
		_hud2.set_split_pane(1, "P2  |  " + SquadronState.get_input_device_label(SquadronState.p2_input_device, true), SquadronState.p2_input_device, false)

func _wants_sky_volumes(tid: String) -> bool:
	return _SkyVolumes.is_wanted(tid, VRManager.is_vr_or_preview(), SquadronState.is_mobile_mode())

# Ray-marched weather where the graphics card can draw it. Phones and VR keep the older cloud deck.
func _make_cloud_deck(tid: String) -> void:
	var volumes: bool = CinemaFX.has_sky_volumes(tid)
	var kind: GDScript = _VolumetricCloudDeck
	if volumes:
		kind = _SkyVolumes
	if _vol_cloud_deck != null and is_instance_valid(_vol_cloud_deck) and _vol_cloud_deck.get_script() != kind:
		_vol_cloud_deck.queue_free()
		_vol_cloud_deck = null
	if not volumes:
		_SkyVolumes.attach_effect(_world_env) # tells TAA how the stars move when the camera turns
	if _weather_gpu == null and tid in ["coruscant", "atollon", "fondor", "endor_executor", "supremacy_dqar", "star_forge", "vong_coruscant", "dathomir", "the_maw", "naboo", "lucrehulk_dock"]:
		_weather_gpu = CinemaFX.build_weather_particles("space_dust")
		_weather_gpu.amount_ratio = 0.50
		add_child(_weather_gpu)
	if _vol_cloud_deck == null:
		if not volumes and not _VolumetricCloudDeck.supports_theater(tid):
			return
		_vol_cloud_deck = kind.new() as Node3D
		_vol_cloud_deck.name = "SkyVolumes" if volumes else "VolumetricCloudDeck"
		add_child(_vol_cloud_deck)
	if volumes:
		_vol_cloud_deck.call("attach", _world_env, _key_sun)
		CinemaFX.set_sky_volumes(tid, _vol_cloud_deck)
	var vcd_prof: Dictionary = CinemaFX.get_theater_profile(tid)
	var vcd_sun: Vector3 = (vcd_prof.get("sun_dir", Vector3(-0.45, 0.38, -0.80)) as Vector3).normalized()
	_vol_cloud_deck.call("setup", tid, vcd_sun, SquadronState.pc_gfx_quality, SquadronState.is_mobile_mode(), VRManager.is_vr_or_preview(), vcd_prof)

# VR and the graphics card decide between the ray-marched weather and the older clouds. Sky and haze change with them.
func _switch_sky() -> void:
	var tid: String = str(_theater.get("id", ""))
	var want: bool = _wants_sky_volumes(tid)
	if want == CinemaFX.has_sky_volumes(tid):
		return
	CinemaFX.set_sky_volumes(tid if want else "")
	CinemaFX.apply_theater(_world_env, _key_sun, _fill, tid)
	if _atmo_transition != null:
		_atmo_transition.refresh_profile()

func _on_pc_settings_changed() -> void:
	_switch_sky()
	CinemaFX.apply_pc_graphics(_world_env, _key_sun, get_viewport())
	CinemaFX.apply_theater_bounce_lights(self, str(_theater.get("id", "")), SquadronState.pc_gfx_quality)
	_apply_split_quality()
	_bf2_comp_fx = _BF2CompositorFX.apply_to_world_env(_world_env, get_viewport(), SquadronState.pc_gfx_quality, VRManager.is_vr_or_preview(), SquadronState.is_mobile_mode(), CinemaFX.is_space_battle(str(_theater.get("id", ""))))
	_make_cloud_deck(str(_theater.get("id", "")))

func _on_vr_state_changed(active: bool, preview_mode: bool) -> void:
	var in_vr: bool = active or preview_mode
	if _hud != null:
		_hud.visible = not in_vr
	_switch_sky()
	if in_vr:
		VRManager.apply_vr_graphics(_world_env, _key_sun, get_viewport())
	else:
		CinemaFX.apply_theater(_world_env, _key_sun, _fill, str(_theater.get("id", "coruscant")))
		CinemaFX.apply_pc_graphics(_world_env, _key_sun, get_viewport())
		if _atmo_transition != null:
			_atmo_transition.refresh_profile()
	_bf2_comp_fx = _BF2CompositorFX.apply_to_world_env(_world_env, get_viewport(), SquadronState.pc_gfx_quality, in_vr, SquadronState.is_mobile_mode(), CinemaFX.is_space_battle(str(_theater.get("id", ""))))
	_make_cloud_deck(str(_theater.get("id", "")))

func _exit_tree() -> void:
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	FlightAudio.stop_engine()
	FlightAudio.stop_atmosphere_fx()
	FlightAudio.set_audio_3d_parent(null)
	if VRManager.vr_state_changed.is_connected(_on_vr_state_changed):
		VRManager.vr_state_changed.disconnect(_on_vr_state_changed)
	if SquadronState.has_signal("pc_settings_changed") and SquadronState.pc_settings_changed.is_connected(_on_pc_settings_changed):
		SquadronState.pc_settings_changed.disconnect(_on_pc_settings_changed)
	if SquadronState.active_input_mode_changed.is_connected(_on_mobile_input_mode_changed):
		SquadronState.active_input_mode_changed.disconnect(_on_mobile_input_mode_changed)
	if SquadronState.mobile_settings_changed.is_connected(_on_mobile_settings_changed):
		SquadronState.mobile_settings_changed.disconnect(_on_mobile_settings_changed)
	_BF2DecalKit.clear_live_decals()
	_BattlefieldPersistenceFX.clear_all_static()
	_bf2_comp_fx = null
	if CinemaFX.get_sky_volumes() == _vol_cloud_deck: # not when the next battle has already set its own
		CinemaFX.set_sky_volumes("")
	_unwire_multiplayer_signals()
	CollisionBaker.defer_active = false
	CollisionBaker.defer_queue.clear()
	ShipCatalog.clear_scene_cache()

func _on_mobile_input_mode_changed(_mode: String) -> void:
	if _touch_controls != null:
		_touch_controls.sync_visibility(true)

func _on_mobile_settings_changed() -> void:
	CinemaFX.apply_mobile_graphics(_world_env, _key_sun, get_viewport())
	if _touch_controls != null:
		_touch_controls.sync_visibility(false)

func _update_mobile_drs(delta: float) -> void:
	if not SquadronState.is_mobile_mode() or VRManager.is_vr_or_preview() or _paused:
		return
	var fps_now := clampf(1.0 / maxf(0.004, delta), 5.0, 120.0)
	_mobile_drs_ema_fps = lerpf(_mobile_drs_ema_fps, fps_now, 0.14)
	_mobile_drs_cooldown = maxf(0.0, _mobile_drs_cooldown - delta)
	_mobile_drs_timer += delta
	if _mobile_drs_timer < 0.65 or _mobile_drs_cooldown > 0.0:
		return
	_mobile_drs_timer = 0.0
	var vp := get_viewport()
	if vp == null:
		return
	var spec: Dictionary = CinemaFX.get_mobile_gfx_spec()
	var max_s: float = float(spec["scale"])
	var min_s: float = float(spec["min_scale"])
	if _mobile_drs_ema_fps < 34.0 and vp.scaling_3d_scale > min_s + 0.015:
		vp.scaling_3d_scale = maxf(min_s, vp.scaling_3d_scale - 0.06)
		_mobile_drs_cooldown = 1.4
	elif _mobile_drs_ema_fps > 54.0 and vp.scaling_3d_scale < max_s - 0.015:
		vp.scaling_3d_scale = minf(max_s, vp.scaling_3d_scale + 0.04)
		_mobile_drs_cooldown = 5.0

func _pick_theater_music_key(tid_m: String) -> String:
	if SquadronState.selected_ship_id == "clawcraft" and bool(_theater.get("orbital", true)):
		return "bach_toccata_fugue"
	return FlightAudio.get_theater_music_id(tid_m)

func _start_level_music(fade_sec: float = 1.0) -> void:
	if _level_music_started or _round_over:
		return
	_level_music_started = true
	var tid_m: String = str(_theater.get("id", ""))
	if SquadronState.explorer_mode and not _engaged:
		FlightAudio.play_theater_music(tid_m, true, fade_sec)
	else:
		var cid: String = _pick_theater_music_key(tid_m)
		FlightAudio.play_music(cid, true, fade_sec)

func _on_player_intervened() -> void:
	_hud.notify_hit_confirm()
	if not SquadronState.explorer_mode or _engaged:
		return
	_engaged = true
	_vfx.player_neutral = false
	for u in _enemy_units:
		if is_instance_valid(u):
			u.set("neutral_observer", false)
	for au in _ally_units:
		if is_instance_valid(au):
			au.set("neutral_observer", false)
	_hud.set_explorer_status(true, true)
	_level_music_started = true
	FlightAudio.play_music(_pick_theater_music_key(str(_theater["id"])), true, 1.0)

func _add_hero_wingman(ship_id: String, pos: Vector3, rot_deg: Vector3, extent_mul: float = 1.0, parent_node: Node3D = null) -> Node3D:
	if ShipCatalog.is_unique_hero_ship(ship_id):
		var p1_match: bool = (ship_id == SquadronState.selected_ship_id)
		var p2_match: bool = (SquadronState.splitscreen_enabled and ship_id == SquadronState.p2_ship_id)
		var scene_match: bool = _scene_unique_heroes.has(ship_id) and is_instance_valid(_scene_unique_heroes[ship_id])
		if p1_match or p2_match or scene_match:
			var sp_orig := ShipCatalog.get_ship(ship_id)
			var is_emp: bool = (str(sp_orig.get("faction", "alliance")) == "empire")
			var era_s: String = str(_theater.get("era", SquadronState.selected_era))
			if is_emp:
				ship_id = "vulture" if era_s == "clone_wars" else "tie_fighter"
			else:
				ship_id = "arc170" if era_s == "clone_wars" else "xwing"
			extent_mul = 1.0
	var sp := ShipCatalog.get_ship(ship_id)
	var m := ShipCatalog.instantiate_glb(str(sp["glb"]), float(sp["extent"]) * extent_mul, float(sp.get("rot_y", 180.0)), true, sp, true)
	m.name = "HeroWingman_" + ship_id
	m.position = pos
	m.rotation_degrees = rot_deg
	if parent_node != null:
		parent_node.add_child(m)
	else:
		add_child(m)
	if ShipCatalog.is_unique_hero_ship(ship_id):
		_scene_unique_heroes[ship_id] = m
	return m

func _get_scarif_shield_y(wx: float, wz: float) -> float:
	var r := Vector2(wx, wz + 520.0).length()
	return (1410.0 + SCARIF_ORBIT_Y_SHIFT) - (r * r) / 32000.0

func _trigger_scarif_shield_impact(hit_pos: Vector3) -> void:
	_scarif_impact_pos = hit_pos
	_scarif_impact_t = 0.0
	if _scarif_shield_mat != null:
		_scarif_shield_mat.set_shader_parameter("impact_pos", hit_pos)
		_scarif_shield_mat.set_shader_parameter("impact_t", 0.0)
	FlightAudio.play_sfx("shield_hit", -7.0)

func _build_scarif_planetary_shield() -> void:
	# Gently curved concentric spherical-cap planetary shield membrane (R_outer=5800m, R_planet=16000m)
	# centered flush at Shield Gate (0, 1410, -520), parallel to Scarif horizon underneath.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 48
	var radii: PackedFloat32Array = PackedFloat32Array()
	for ri in range(33):
		var rr: float = 0.0
		if ri <= 8:
			rr = float(ri) * (200.0 / 8.0)
		elif ri <= 18:
			var u1 := float(ri - 8) / 10.0
			rr = lerpf(200.0, 1250.0, u1 * u1 * 0.45 + u1 * 0.55)
		else:
			var u2 := float(ri - 18) / 14.0
			rr = lerpf(1250.0, 5800.0, u2 * u2 * 0.52 + u2 * 0.48)
		radii.append(rr)

	var rings: Array[PackedVector3Array] = []
	var norms: Array[PackedVector3Array] = []
	for ri in range(radii.size()):
		var rr: float = radii[ri]
		var y_loc: float = -(rr * rr) / 32000.0
		var r_pts := PackedVector3Array()
		var r_nrm := PackedVector3Array()
		for si in range(rad_segs):
			var ang: float = float(si) * TAU / float(rad_segs)
			var vx: float = cos(ang) * rr
			var vz: float = sin(ang) * rr
			r_pts.append(Vector3(vx, y_loc, vz))
			r_nrm.append(Vector3(vx / 16000.0, 1.0, vz / 16000.0).normalized())
		rings.append(r_pts)
		norms.append(r_nrm)

	for ri in range(radii.size() - 1):
		var p_in := rings[ri]
		var p_out := rings[ri + 1]
		var n_in := norms[ri]
		var n_out := norms[ri + 1]
		for si in range(rad_segs):
			var sn := (si + 1) % rad_segs
			if ri == 0:
				st.set_normal(n_in[0]); st.add_vertex(p_in[0])
				st.set_normal(n_out[sn]); st.add_vertex(p_out[sn])
				st.set_normal(n_out[si]); st.add_vertex(p_out[si])
			else:
				st.set_normal(n_in[si]); st.add_vertex(p_in[si])
				st.set_normal(n_in[sn]); st.add_vertex(p_in[sn])
				st.set_normal(n_out[sn]); st.add_vertex(p_out[sn])
				st.set_normal(n_in[si]); st.add_vertex(p_in[si])
				st.set_normal(n_out[sn]); st.add_vertex(p_out[sn])
				st.set_normal(n_out[si]); st.add_vertex(p_out[si])

	_planetary_shield_dome = MeshInstance3D.new()
	_planetary_shield_dome.name = "ScarifPlanetaryShieldMembrane"
	_planetary_shield_dome.mesh = st.commit()
	var sc_gate_pos := Vector3(0.0, 1410.0 + SCARIF_ORBIT_Y_SHIFT, -520.0)
	_planetary_shield_dome.position = sc_gate_pos
	var sh := Shader.new()
	sh.code = SCARIF_PLANETARY_SHIELD_SHADER
	_scarif_shield_mat = ShaderMaterial.new()
	_scarif_shield_mat.shader = sh
	_scarif_shield_mat.set_shader_parameter("gate_pos", sc_gate_pos)
	_scarif_shield_mat.set_shader_parameter("impact_pos", sc_gate_pos)
	_scarif_shield_mat.set_shader_parameter("impact_t", 1.5)
	_scarif_shield_mat.set_shader_parameter("collapse_t", 0.0)
	_scarif_shield_mat.set_shader_parameter("shimmer_gain", 1.0)
	_planetary_shield_dome.material_override = _scarif_shield_mat
	_planetary_shield_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_planetary_shield_dome.custom_aabb = AABB(Vector3(-6000.0, -1200.0, -6000.0), Vector3(12000.0, 1400.0, 12000.0))
	_orbital_root.add_child(_planetary_shield_dome)

func _attach_scarif_hammerhead_engines(hh: Node3D) -> void:
	_scarif_hh_thruster_mats.clear()
	_scarif_hh_plumes.clear()
	# Exact 3 Sphyrna-class stern engine nozzles on hammerhead.glb (+X prow, -X stern, extent=195.0)
	var nozzles: Array[Vector3] = [
		Vector3(-95.5, 6.5, -19.5),
		Vector3(-95.5, 6.5, 19.5),
		Vector3(-95.5, -22.0, 0.0),
	]
	var core_mat := StandardMaterial3D.new()
	core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	core_mat.albedo_color = Color(0.82, 0.96, 1.0)
	core_mat.emission_enabled = true
	core_mat.emission = Color(0.54, 0.92, 1.0)
	core_mat.emission_energy_multiplier = 4.2
	_scarif_hh_thruster_mats.append(core_mat)

	var plume_sh := Shader.new()
	plume_sh.code = HAMMERHEAD_PLUME_SHADER
	var plume_mat := ShaderMaterial.new()
	plume_mat.shader = plume_sh
	plume_mat.set_shader_parameter("core_col", Color(0.86, 0.97, 1.0))
	plume_mat.set_shader_parameter("outer_col", Color(0.16, 0.74, 1.0))
	plume_mat.set_shader_parameter("gain", 2.6)
	_scarif_hh_thruster_mats.append(plume_mat)

	for np in nozzles:
		var core := MeshInstance3D.new()
		core.name = "HammerheadEngineGlow"
		var csm := SphereMesh.new()
		csm.radius = 7.4
		csm.height = 14.8
		csm.radial_segments = 16
		csm.rings = 10
		core.mesh = csm
		core.scale = Vector3(0.48, 1.0, 1.0)
		core.position = np
		core.material_override = core_mat
		core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		hh.add_child(core)

		var piv := Node3D.new()
		piv.name = "HammerheadEnginePlume"
		piv.position = np
		hh.add_child(piv)
		var plume := MeshInstance3D.new()
		plume.name = "HammerheadEnginePlumeMesh"
		var pm := CylinderMesh.new()
		pm.top_radius = 1.6
		pm.bottom_radius = 9.4
		pm.height = 42.0
		pm.radial_segments = 18
		pm.cap_top = false
		pm.cap_bottom = false
		plume.mesh = pm
		plume.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		plume.position = Vector3(-21.0, 0.0, 0.0)
		plume.material_override = plume_mat
		plume.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(plume)
		_scarif_hh_plumes.append(piv)

	_scarif_hh_light = OmniLight3D.new()
	_scarif_hh_light.light_color = Color(0.45, 0.90, 1.0)
	_scarif_hh_light.light_energy = 14.0
	_scarif_hh_light.omni_range = 320.0
	_scarif_hh_light.light_volumetric_fog_energy = 0.0
	_scarif_hh_light.shadow_enabled = false
	_scarif_hh_light.position = Vector3(-118.0, -4.0, 0.0)
	hh.add_child(_scarif_hh_light)

func _build_theater_world() -> void:
	var tid: String = str(_theater["id"])
	match tid:
		"coruscant":
			# Episode III Battle over Coruscant: wide spaced 13-ship armada (>= 280m clear corridor between every pair).
			var cor_armada: Array = [
				["res://assets/fotg/venator.glb", 780.0, 156.0, Vector3(640.0, -110.0, 120.0), Vector3(0.0, 0.0, 8.0), true],
				["res://assets/fotg/venator.glb", 800.0, 166.0, Vector3(-420.0, -210.0, 480.0), Vector3(0.0, 0.0, -10.0), true],
				["res://assets/fotg/lucrehulk.glb", 1080.0, -32.0, Vector3(1060.0, 140.0, -1120.0), Vector3(0.0, 0.0, 0.0), true],
				["res://assets/fotg/lucrehulk.glb", 1120.0, 28.0, Vector3(-1020.0, 320.0, -2060.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/fotg/munificent.glb", 620.0, -56.0, Vector3(-1580.0, 420.0, -1060.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/fotg/munificent.glb", 600.0, -44.0, Vector3(-2360.0, 460.0, -1840.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/og/recusant.glb", 620.0, 116.0, Vector3(1280.0, 510.0, -2220.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/env/cis_missile_frigate_aaa.glb", 540.0, -36.0, Vector3(1480.0, 320.0, -120.0), Vector3(0.0, 0.0, 0.0), true],
				["res://assets/env/dreadnaught_cruiser_aaa.glb", 580.0, 24.0, Vector3(-2240.0, 480.0, -340.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/env/malevolence_aaa.glb", 1080.0, -34.0, Vector3(2420.0, 280.0, -1640.0), Vector3(0.0, 0.0, -4.0), false],
				["res://assets/fotg/venator.glb", 760.0, 132.0, Vector3(180.0, 620.0, -2400.0), Vector3(0.0, 0.0, 0.0), false],
				["res://assets/og/acclamator.glb", 600.0, 154.0, Vector3(-1140.0, -390.0, -980.0), Vector3(0.0, 0.0, 0.0), true],
			]
			for ci in range(cor_armada.size()):
				var cs: Array = cor_armada[ci]
				var c_glb := str(cs[0])
				if not ResourceLoader.exists(c_glb):
					continue
				var cship := ShipCatalog.instantiate_glb(c_glb, float(cs[1]), float(cs[2]))
				ShipCatalog.set_landing_gear_state(cship, 0.0)
				cship.name = "CoruscantArmada_%d" % ci
				cship.set_meta("coruscant_extent", float(cs[1]))
				var cpos: Vector3 = cs[3] as Vector3
				cship.position = cpos
				cship.rotation_degrees = cs[4]
				if not bool(cs[5]):
					CinemaFX._disable_shadow_recursive(cship)
				if cpos.z <= -1950.0:
					_apply_distant_atmo_ship(cship, Color(0.26, 0.26, 0.34), 0.34, 0.34, 0.78)
				add_child(cship)
				if _vulture_perches != null:
					_vulture_perches.populate_cis_capital(cship, c_glb, float(cs[1]), "vulture", 440.0)
			if ResourceLoader.exists("res://assets/env/coruscant_senate_dome_aaa.glb"):
				var cor_senate := ShipCatalog.instantiate_glb("res://assets/env/coruscant_senate_dome_aaa.glb", 1280.0, 22.0, false)
				cor_senate.name = "CoruscantSenateRotunda"
				cor_senate.position = Vector3(180.0, -1680.0, -1950.0)
				_apply_distant_atmo_ship(cor_senate, Color(0.26, 0.22, 0.30), 0.62, 0.48, 0.56)
				CinemaFX._disable_shadow_recursive(cor_senate)
				add_child(cor_senate)
			_spawn_distant_skybox_fleet(self, "CoruscantFleet", [
				["res://assets/fotg/venator.glb", 1180.0, Vector3(-1650.0, 560.0, -3200.0), Vector3(3.0, 132.0, -6.0)],
				["res://assets/fotg/lucrehulk.glb", 1620.0, Vector3(1720.0, 420.0, -3650.0), Vector3(-2.0, -34.0, 4.0)],
				["res://assets/fotg/munificent.glb", 920.0, Vector3(-420.0, 740.0, -4100.0), Vector3(4.0, -52.0, -4.0)],
				["res://assets/fotg/venator.glb", 1040.0, Vector3(980.0, 680.0, -3850.0), Vector3(-3.0, 148.0, 5.0)],
			], Color(0.32, 0.28, 0.26), 0.50, 0.44, 0.66)
			_add_hero_wingman("eta2_anakin", Vector3(-42.0, 132.0, 286.0), Vector3(-6.0, 12.0, -24.0))
			_add_hero_wingman("eta2_obiwan", Vector3(48.0, 134.0, 272.0), Vector3(-4.0, -14.0, 22.0))
			_add_hero_wingman("arc170", Vector3(82.0, 122.0, 210.0), Vector3(4.0, -16.0, 26.0))
			_add_hero_wingman("arc170", Vector3(-76.0, 118.0, 200.0), Vector3(-5.0, 14.0, -20.0))
			_add_hero_wingman("vulture", Vector3(32.0, 156.0, 130.0), Vector3(12.0, 162.0, 28.0))
			_add_hero_wingman("tridroid", Vector3(-28.0, 162.0, 95.0), Vector3(8.0, -168.0, -22.0))
			# 6 crisp hull impact explosions across the wide clashing capital battle corridors
			_vfx.spawn_explosion(Vector3(-420.0, 185.0, -520.0), 5.6, Color(1.0, 0.56, 0.14))
			_vfx.spawn_explosion(Vector3(640.0, 145.0, -820.0), 5.2, Color(1.0, 0.48, 0.12))
			_vfx.spawn_explosion(Vector3(980.0, 240.0, -340.0), 4.8, Color(1.0, 0.54, 0.14))
			_vfx.spawn_explosion(Vector3(240.0, 62.0, -240.0), 4.4, Color(1.0, 0.42, 0.10))
			_vfx.spawn_explosion(Vector3(-960.0, 290.0, -980.0), 4.2, Color(1.0, 0.52, 0.12))
			_vfx.spawn_explosion(Vector3(-340.0, 390.0, -1580.0), 5.0, Color(1.0, 0.48, 0.12))
			# 24 criss-crossing crimson CIS vs blue/emerald Republic capital broadsides
			for bi in range(24):
				var from_cis := (bi % 2 == 0)
				var b_orig := Vector3(-1180.0 + float(bi % 12) * 210.0, 48.0 + float(bi % 5) * 86.0, -180.0 - float(bi % 6) * 255.0)
				var b_dir := Vector3(0.84 if from_cis else -0.82, rng_cor_y(bi), -0.32 if from_cis else 0.36).normalized()
				var b_col := Color(1.0, 0.18, 0.14) if from_cis else (Color(0.24, 0.78, 1.0) if (bi % 4 != 3) else Color(0.24, 1.0, 0.36))
				_vfx.fire_bolt(b_orig, b_dir, 720.0, b_col, 1.55, 1.08, "empire" if from_cis else "alliance", 0.0, false)
		"endor_executor":
			# Photorealistic AI Endor + monumental ROTJ film Death Star II + 4 distant ISD silhouettes over Endor limb.
			var ds2_film_path: String = "res://assets/env/death_star_ii_film.glb"
			var use_film_ds2: bool = ResourceLoader.exists(ds2_film_path)
			var ds2_path: String = ds2_film_path if use_film_ds2 else "res://assets/fotg/death_star_ii.glb"
			var ds2: Node3D = ShipCatalog.instantiate_glb(ds2_path, 8800.0, 0.0 if use_film_ds2 else -24.0, false)
			ds2.name = "SkyboxDeathStarII"
			if not use_film_ds2:
				ShipCatalog.apply_gunmetal_ds2(ds2)
			_polish_endor_ds2_materials(ds2)
			ds2.position = Vector3(-1850.0, 2250.0, -11200.0)
			ds2.rotation_degrees = Vector3(0.0, 0.0, 0.0) if use_film_ds2 else Vector3(14.0, -18.0, 0.0)
			CinemaFX._disable_shadow_recursive(ds2)
			add_child(ds2)
			# 8 Imperial Star Destroyer silhouettes forming ROTJ's "It's a trap!" blockade wall + Rebel convoy escorts
			var endor_sil_specs: Array = [
				[Vector3(1180.0, 520.0, -2550.0), 460.0, Vector3(4.0, -76.0, -6.0)],
				[Vector3(1760.0, 860.0, -3150.0), 340.0, Vector3(6.0, -68.0, -4.0)],
				[Vector3(620.0, 460.0, -2950.0), 310.0, Vector3(3.0, -82.0, -5.0)],
				[Vector3(1020.0, 165.0, -2780.0), 360.0, Vector3(2.0, -72.0, -7.0)],
				[Vector3(-1240.0, 480.0, -2680.0), 420.0, Vector3(3.0, 62.0, 5.0)],
				[Vector3(-1880.0, 740.0, -3340.0), 380.0, Vector3(4.0, 54.0, 4.0)],
				[Vector3(1480.0, -120.0, -2380.0), 340.0, Vector3(-2.0, -64.0, -4.0)],
				[Vector3(-680.0, 790.0, -3520.0), 310.0, Vector3(5.0, 48.0, 3.0)],
			]
			for esi in range(endor_sil_specs.size()):
				var esp: Array = endor_sil_specs[esi]
				if ResourceLoader.exists("res://assets/fotg/isd.glb"):
					var sil_isd: Node3D = ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", float(esp[1]), 0.0, false)
					sil_isd.name = "SkyboxEndorISD_%d" % esi
					sil_isd.position = esp[0] as Vector3
					sil_isd.rotation_degrees = esp[2] as Vector3
					_apply_distant_atmo_ship(sil_isd, Color(0.18, 0.28, 0.44), 0.52, 0.48, 0.60)
					CinemaFX._disable_shadow_recursive(sil_isd)
					add_child(sil_isd)
			# Destructible Rebel Cruiser Fleet clearly in view of the Death Star II Superlaser (ROTJ)!
			_endor_ds2_targets.clear()
			_endor_ds2_reinforce_idx = 0
			_endor_laser_target = null
			_endor_laser_impact_fired = false
			_endor_laser_charge_announced = false
			if ResourceLoader.exists("res://assets/fotg/gr75.glb"):
				var gr75_ship := ShipCatalog.instantiate_glb("res://assets/fotg/gr75.glb", 135.0, 142.0)
				gr75_ship.position = Vector3(-860.0, 220.0, -480.0)
				if CinemaFX.is_mobile_gfx():
					CinemaFX._disable_shadow_recursive(gr75_ship)
				add_child(gr75_ship)
			# Iconic Endor Sanctuary Moon -> Death Star II Cyan Planetary Shield Projector Beam!
			var sh_beam_sh := Shader.new()
			sh_beam_sh.code = ExtendedTheaters.PLASMA_BEAM_SHADER
			var sh_beam_mat := ShaderMaterial.new()
			sh_beam_mat.shader = sh_beam_sh
			sh_beam_mat.set_shader_parameter("beam_col", Color(0.24, 0.86, 1.0))
			sh_beam_mat.set_shader_parameter("core_col", Color(0.86, 0.98, 1.0))
			sh_beam_mat.set_shader_parameter("intensity", 2.8)
			sh_beam_mat.set_shader_parameter("pulse_speed", 2.6)
			var sh_beam := MeshInstance3D.new()
			sh_beam.name = "EndorPlanetaryShieldBeam"
			var s_p0 := Vector3(-620.0, -3600.0, -8200.0)
			var s_p1 := ds2.position + Vector3(0.0, -3400.0, 0.0)
			var s_cm := CylinderMesh.new()
			s_cm.top_radius = 120.0
			s_cm.bottom_radius = 48.0
			s_cm.height = s_p0.distance_to(s_p1)
			s_cm.radial_segments = 24
			s_cm.cap_top = false
			s_cm.cap_bottom = false
			sh_beam.mesh = s_cm
			sh_beam.material_override = sh_beam_mat
			sh_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(sh_beam)
			var s_mid := (s_p0 + s_p1) * 0.5
			var s_up := (s_p1 - s_p0).normalized()
			var s_ref := Vector3.RIGHT if absf(s_up.dot(Vector3.RIGHT)) < 0.9 else Vector3.FORWARD
			var s_x := s_ref.cross(s_up).normalized()
			var s_z := s_x.cross(s_up).normalized()
			sh_beam.global_transform = Transform3D(Basis(s_x, s_up, s_z), s_mid)

			var lib_glb: String = "res://assets/env/mc80_liberty_aaa.glb" if ResourceLoader.exists("res://assets/env/mc80_liberty_aaa.glb") else "res://assets/fotg/mc40.glb"
			var liberty_cap: SquadronCapital = _spawn_endor_rebel_cruiser("MC80 Liberty", lib_glb, 520.0, Vector3(-680.0, 138.0, -780.0), 62.0, false)
			if ResourceLoader.exists("res://assets/fotg/mc40.glb"):
				_spawn_endor_rebel_cruiser("MC40a Star Cruiser", "res://assets/fotg/mc40.glb", 390.0, Vector3(-1080.0, 265.0, -1160.0), 48.0, false)
			if ResourceLoader.exists("res://assets/fotg/nebulon-b.glb"):
				_spawn_endor_rebel_cruiser("Nebulon-B Redemption", "res://assets/fotg/nebulon-b.glb", 330.0, Vector3(-420.0, 225.0, -420.0), 148.0, false)
			if ResourceLoader.exists("res://assets/fotg/cr90.glb"):
				_spawn_endor_rebel_cruiser("CR90 Tantive Escort", "res://assets/fotg/cr90.glb", 210.0, Vector3(-230.0, 102.0, -280.0), 162.0, false)

			_endor_laser_target = liberty_cap
			var first_tgt_pos: Vector3 = liberty_cap.get_hull_world_center() if (liberty_cap != null and is_instance_valid(liberty_cap)) else Vector3(-680.0, 144.0, -780.0)
			_build_endor_superlaser(ds2, first_tgt_pos)
			_add_hero_wingman("xwing", Vector3(58.0, 154.0, 260.0), Vector3(-5.0, -12.0, 24.0))
			_add_hero_wingman("tie_interceptor", Vector3(-38.0, 152.0, 140.0), Vector3(8.0, 156.0, -32.0))
			_add_hero_wingman("tie_interceptor", Vector3(88.0, 178.0, 110.0), Vector3(14.0, -162.0, 24.0))
			_vfx.spawn_explosion(Vector3(165.0, 165.0, -365.0), 5.8, Color(1.0, 0.50, 0.10))
			_vfx.spawn_explosion(Vector3(245.0, 128.0, -405.0), 4.2, Color(1.0, 0.42, 0.08))
		"naboo":
			# Photorealistic AI Naboo renders directly in the skybox + Flyable 3D Lucrehulk Interior!
			if _ext_theater != null:
				_ext_theater.call("build_flyable_lucrehulk", self, Vector3(0.0, 128.0, -960.0), 0.0, _vfx, _radar_contacts, _enemy_units, _extra_subsystems, _vulture_perches, "vulture_tpm")
			_spawn_distant_skybox_fleet(self, "NabooBlockade", [
				["res://assets/fotg/lucrehulk.glb", 1680.0, Vector3(-1950.0, 480.0, -3450.0), Vector3(4.0, 24.0, -5.0)],
				["res://assets/fotg/lucrehulk.glb", 1540.0, Vector3(2120.0, 390.0, -3780.0), Vector3(-3.0, -38.0, 4.0)],
				["res://assets/fotg/lucrehulk.glb", 1420.0, Vector3(380.0, 740.0, -4320.0), Vector3(2.0, 12.0, -3.0)],
			], Color(0.22, 0.34, 0.46), 0.48, 0.42, 0.66)
			_add_hero_wingman("n1", Vector3(-56.0, 148.0, 220.0), Vector3(-6.0, 18.0, -22.0))
			_add_hero_wingman("n1", Vector3(68.0, 138.0, 195.0), Vector3(4.0, -16.0, 20.0))
			_add_hero_wingman("vulture", Vector3(44.0, 162.0, 80.0), Vector3(10.0, 158.0, 26.0))
			_vfx.spawn_explosion(Vector3(150.0, 152.0, -320.0), 5.4, Color(1.0, 0.52, 0.12))
			_vfx.spawn_explosion(Vector3(-120.0, 116.0, -260.0), 3.8, Color(1.0, 0.42, 0.08))
		"bespin_sunset":
			var bsun_dir := Vector3(-0.48, 0.24, -0.84).normalized()
			var clouds := CinemaFX.build_cloud_sea(
				16500.0, Color(1.0, 0.80, 0.44), Color(0.78, 0.40, 0.20), Color(0.16, 0.09, 0.18), Color(1.0, 0.86, 0.56), bsun_dir
			)
			clouds.position = Vector3(0.0, -560.0, -2100.0)
			_surface_root.add_child(clouds)
			var vol_banks := CinemaFX.build_volumetric_cloud_banks({
				"top": Color(1.0, 0.91, 0.68),
				"mid": Color(0.92, 0.56, 0.30),
				"shadow": Color(0.32, 0.20, 0.30),
				"sun_tint": Color(1.0, 0.90, 0.64),
				"haze": Color(0.95, 0.66, 0.36),
				"sun_dir": bsun_dir,
				"box_center": Vector3(0.0, 260.0, -1850.0),
				"box_size": Vector3(13200.0, 1620.0, 13200.0),
				"coverage": 0.62,
				"density_mult": 0.020,
				"base_deck_y": -410.0,
				"tower_canyon_strength": 1.0,
				"canyon_half_w": 1150.0,
				"godray_strength": 0.46,
				"tunnel_arch_strength": 0.85,
				"arch_a_pos": Vector3(-1650.0, 240.0, -480.0),
				"arch_b_pos": Vector3(1680.0, 275.0, -820.0),
				"hero_clear_pos": Vector3(0.0, 160.0, -2450.0),
				"hero_clear_radius": 2800.0,
			}, 7)
			_surface_root.add_child(vol_banks)
			# Colossal 4,600m Playable Bespin Cloud City Megacity (265+ Art-Deco skyscrapers, Battlefront 2015 plazas, gardens, fountains, skybridges, triumphal arches, Platform 327 & living Cloud Car traffic!)
			_bespin_director = BESPIN_CITY_DIRECTOR_SCR.new() as Node3D
			_bespin_director.name = "BespinCityDirector"
			_surface_root.add_child(_bespin_director)
			var city_origin := Vector3(0.0, 92.0, -2450.0)
			if ResourceLoader.exists("res://assets/env/bespin_saucer_hull_aaa.glb"):
				_bespin_director.call("setup_hero_megacity", _surface_root, city_origin, true, CinemaFX.is_mobile_gfx())
			else:
				var city := _make_cloud_platform(620.0, 2200.0, Color(0.92, 0.91, 0.90), true)
				city.position = Vector3(0.0, 120.0, -1120.0)
				_surface_root.add_child(city)
			# Flanking AAA Tibanna Gas Refineries stationed outside the 4.6 km Cloud City rim!
			var plat_l := _make_tibanna_gas_mine(340.0, 24.0)
			plat_l.name = "TibannaGasMine_SunsetWest"
			plat_l.position = Vector3(-2680.0, 62.0, -1480.0)
			_surface_root.add_child(plat_l)
			var plat_r := _make_tibanna_gas_mine(320.0, -48.0)
			plat_r.name = "TibannaGasMine_SunsetEast"
			plat_r.position = Vector3(2720.0, 54.0, -1420.0)
			_surface_root.add_child(plat_r)
			# Platform 327 Evacuation Transport ascending out of Cloud City South Approach at sunset
			if ResourceLoader.exists("res://assets/fotg/gr75.glb"):
				_bespin_evac_node = ShipCatalog.instantiate_glb("res://assets/fotg/gr75.glb", 92.0, 162.0, false)
				_bespin_evac_node.name = "Platform327EvacTransport"
				_bespin_evac_node.position = Vector3(-185.0, 195.0, -960.0)
				_surface_root.add_child(_bespin_evac_node)
			var bespin_isd_glb: String = "res://assets/env/isd2_aaa.glb" if ResourceLoader.exists("res://assets/env/isd2_aaa.glb") else "res://assets/fotg/isd.glb"
			_spawn_distant_skybox_fleet(_surface_root, "BespinSunsetISD", [
				[bespin_isd_glb, 1680.0, Vector3(-2850.0, 720.0, -5650.0), Vector3(2.0, 32.0, -3.0)],
				[bespin_isd_glb, 1820.0, Vector3(2780.0, 860.0, -6150.0), Vector3(3.0, -46.0, 4.0)],
				[bespin_isd_glb, 1340.0, Vector3(740.0, 620.0, -5420.0), Vector3(1.0, -24.0, -2.0)],
			], Color(0.42, 0.24, 0.18), 0.30, 0.44, 0.52)
			_add_hero_wingman("falcon", Vector3(-76.0, 195.0, 345.0), Vector3(-6.0, 18.0, -24.0), 1.35, _surface_root)
			_add_hero_wingman("cloud_car", Vector3(78.0, 206.0, 355.0), Vector3(6.0, -14.0, 20.0), 1.15, _surface_root)
			_add_hero_wingman("tie_interceptor", Vector3(96.0, 242.0, 225.0), Vector3(12.0, 158.0, -28.0), 1.0, _surface_root)
			for tbi in range(6):
				var tb_o := Vector3(-160.0 + float(tbi) * 74.0, 212.0 + float(tbi % 3) * 28.0, -40.0 - float(tbi) * 95.0)
				var tb_d := Vector3(-0.32 if (tbi % 2 == 0) else 0.28, -0.08 + float(tbi % 2) * 0.14, 0.92).normalized()
				_vfx.fire_bolt(tb_o, tb_d, 680.0, Color(0.20, 1.0, 0.34), 1.45, 1.02, "empire", 0.0, false)
			_vfx.spawn_explosion(Vector3(140.0, 275.0, -560.0), 5.6, Color(1.0, 0.56, 0.14))
			_vfx.spawn_explosion(Vector3(-190.0, 238.0, -680.0), 4.4, Color(1.0, 0.48, 0.12))
		"bespin_day":
			var bday_dir := Vector3(-0.36, 0.34, -0.87).normalized()
			var dclouds := CinemaFX.build_cloud_sea(
				14500.0, Color(1.0, 0.99, 0.96), Color(0.84, 0.86, 0.91), Color(0.48, 0.54, 0.66), Color(1.0, 0.98, 0.94), bday_dir
			)
			dclouds.position = Vector3(0.0, -345.0, -900.0)
			_surface_root.add_child(dclouds)
			var vol_day := CinemaFX.build_volumetric_cloud_banks({
				"top": Color(1.0, 0.99, 0.97),
				"mid": Color(0.88, 0.90, 0.95),
				"shadow": Color(0.54, 0.62, 0.76),
				"sun_tint": Color(1.0, 0.97, 0.92),
				"haze": Color(0.82, 0.88, 0.96),
				"sun_dir": bday_dir,
				"box_center": Vector3(0.0, 140.0, -720.0),
				"box_size": Vector3(11200.0, 1320.0, 11200.0),
				"coverage": 0.54,
				"density_mult": 0.017,
				"base_deck_y": -145.0,
				"tower_canyon_strength": 0.94,
				"canyon_half_w": 720.0,
				"godray_strength": 0.38,
				"layered_sky_strength": 0.0,
				"tunnel_arch_strength": 0.48,
				"arch_a_pos": Vector3(680.0, 140.0, -240.0),
				"arch_b_pos": Vector3(-720.0, 165.0, -680.0),
				"hero_clear_pos": Vector3(260.0, 180.0, -1520.0),
				"hero_clear_radius": 1400.0,
			}, 19)
			_surface_root.add_child(vol_day)
			# Colossal 4,600m Cloud City floating majestically above the white cumulus deck in azure daytime Bespin sky!
			if ResourceLoader.exists("res://assets/env/bespin_saucer_hull_aaa.glb"):
				_bespin_director = BESPIN_CITY_DIRECTOR_SCR.new() as Node3D
				_bespin_director.name = "BespinDayMegacityDirector"
				_surface_root.add_child(_bespin_director)
				_bespin_director.call("setup_skybox_megacity", _surface_root, Vector3(1180.0, 740.0, -4450.0), 0.92, Color(0.70, 0.82, 0.95), 0.18, 0.16, 0.98)
			else:
				_spawn_skybox_cloud_city(
					_surface_root,
					Vector3(1060.0, 820.0, -4350.0),
					2780.0,
					2450.0,
					Color(0.70, 0.82, 0.95),
					0.22,
					0.20,
					0.96
				)
			# Playable Bespin Tibanna Gas Mining Complex (5 AAA Blender Refineries woven across multi-altitude cloud canyons)
			var tibanna_specs := [
				["TibannaGasMine_0", Vector3(-340.0, 62.0, -520.0), 295.0, 18.0],
				["TibannaGasMine_1", Vector3(540.0, 96.0, -980.0), 320.0, -42.0],
				["TibannaGasMine_2", Vector3(-135.0, 16.0, -1380.0), 285.0, 64.0],
				["TibannaGasMine_3", Vector3(-890.0, 142.0, -1040.0), 260.0, 112.0],
				["TibannaGasMine_4", Vector3(920.0, 32.0, -460.0), 250.0, -85.0],
			]
			var siph_sh := Shader.new()
			siph_sh.code = ExtendedTheaters.PLASMA_BEAM_SHADER
			var siph_mat := ShaderMaterial.new()
			siph_mat.shader = siph_sh
			siph_mat.set_shader_parameter("beam_col", Color(0.28, 0.86, 1.0))
			siph_mat.set_shader_parameter("core_col", Color(1.0, 0.92, 0.68))
			siph_mat.set_shader_parameter("intensity", 2.4)
			siph_mat.set_shader_parameter("pulse_speed", 3.2)
			for tms in tibanna_specs:
				var mine := _make_tibanna_gas_mine(float(tms[2]), float(tms[3]))
				mine.name = str(tms[0])
				mine.position = tms[1] as Vector3
				# Luminous Tibanna gas-harvester siphon column descending into the sunlit cloud deck below
				var s_beam := MeshInstance3D.new()
				s_beam.name = "TibannaGasSiphon"
				var scm := CylinderMesh.new()
				scm.top_radius = 9.0
				scm.bottom_radius = 22.0
				scm.height = 240.0
				scm.radial_segments = 24
				scm.cap_top = false
				scm.cap_bottom = false
				s_beam.mesh = scm
				s_beam.material_override = siph_mat
				s_beam.position = Vector3(0.0, -142.0, 0.0)
				s_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				mine.add_child(s_beam)
				_surface_root.add_child(mine)
			# Imperial Occupation Raid: 3 Destructible AAA Blender 5.3 Pressurized Tibanna Silo Tanks (ZERO atom rings!)
			for t_silo in [
				["TibannaSiloWest", "WEST TIBANNA REFINERY CORE", Vector3(-340.0, 134.0, -520.0)],
				["TibannaSiloEast", "EAST TIBANNA REFINERY CORE", Vector3(560.0, 162.0, -1040.0)],
				["TibannaSiloNorth", "NORTH TIBANNA REFINERY CORE", Vector3(-125.0, 98.0, -1420.0)],
			]:
				var silo := ExtendedTheaters.ReactorCoreTarget.new()
				silo.name = str(t_silo[0])
				_surface_root.add_child(silo)
				silo.position = t_silo[2] as Vector3
				silo.setup_core(str(t_silo[1]), "empire", 260.0, 34.0, Color(1.0, 0.62, 0.20), _vfx, false, true, true, "res://assets/env/tibanna_silo_aaa.glb", 78.0, -24.0)
				silo.core_destroyed.connect(func(sn: String, wp: Vector3):
					if _hud != null:
						_hud.show_notice("%s DESTROYED - TIBANNA SUPPLY CUT!" % sn, Color(1.0, 0.72, 0.24), 3.6)
					_apply_objective_ticket_delta("empire", 14)
					if _vfx != null:
						_vfx.spawn_explosion(wp, 7.2, Color(1.0, 0.56, 0.14), true)
				)
				_enemy_units.append(silo)
				_extra_subsystems.append(silo)
				_radar_contacts.append({"node": silo, "team": "capital"})
			_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
				[Vector3(-340.0, 140.0, -520.0), Vector3(540.0, 165.0, -980.0)],
				[210.0, 230.0],
				[22.0, 26.0],
				Color(0.55, 0.62, 0.72),
				Color(1.0, 0.64, 0.24),
				Vector3(0.8, 0.1, 0.5),
				1981
			))
			_add_hero_wingman("lambda", Vector3(-165.0, 142.0, -240.0), Vector3(0.0, 152.0, 0.0), 1.1, _surface_root)
			_spawn_distant_skybox_fleet(_surface_root, "BespinDayISD", [
				["res://assets/fotg/isd.glb", 1480.0, Vector3(-1940.0, 880.0, -4050.0), Vector3(2.0, 30.0, -2.0)],
				["res://assets/fotg/isd.glb", 1360.0, Vector3(-520.0, 1120.0, -4680.0), Vector3(1.0, 22.0, -2.0)],
			], Color(0.76, 0.84, 0.94), 0.44, 0.36, 0.80)
			_add_hero_wingman("xwing", Vector3(64.0, 110.0, 235.0), Vector3(-6.0, -16.0, 24.0), 1.0, _surface_root)
			_add_hero_wingman("tie_fighter", Vector3(-68.0, 152.0, 185.0), Vector3(10.0, 156.0, -24.0), 1.0, _surface_root)
			_add_hero_wingman("tie_interceptor", Vector3(92.0, 168.0, 145.0), Vector3(8.0, -162.0, 22.0), 1.0, _surface_root)
			for tbi in range(6):
				var tb_o := Vector3(-140.0 + float(tbi) * 68.0, 136.0 + float(tbi % 3) * 26.0, -50.0 - float(tbi) * 72.0)
				var tb_d := Vector3(0.30 if (tbi % 2 == 0) else -0.26, -0.06 + float(tbi % 2) * 0.12, 0.93).normalized()
				_vfx.fire_bolt(tb_o, tb_d, 680.0, Color(0.20, 1.0, 0.34), 1.45, 1.02, "empire", 0.0, false)
			_vfx.spawn_explosion(Vector3(175.0, 225.0, -340.0), 6.2, Color(1.0, 0.62, 0.16))
		"hoth":
			# --- SURFACE WORLD (Episode V / Battlefront-2015 Echo Base: 20 km Finse Norway DEM, V-150 Cliff, Trenches, IK AT-ATs & Wreck) ---
			_realworld_terrain = null
			var rw_hoth: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
			rw_hoth.name = "HothRealWorldTerrain"
			_surface_root.add_child(rw_hoth)
			rw_hoth.call("setup", {
				"dem_path": "res://assets/terrain/dem/hoth_dem_h16.png",
				"macro_albedo_path": "res://assets/terrain/dem/hoth_macro_albedo.jpg",
				"world_size": 20000.0,
				"center_xz": Vector2(0.0, -600.0),
				"h_min": -160.0,
				"h_max": 360.0,
				"biome": "snow",
				"cast_shadow": true,
				"base_col": Color(0.92, 0.95, 1.0),
				"cliff_col": Color(0.15, 0.17, 0.21),
				"accent_col": Color(0.68, 0.85, 1.0),
				"ambient_col": Color(0.38, 0.50, 0.70),
				"haze_col": Color(0.80, 0.88, 0.97),
				"macro_strength": 0.78,
				"detail_strength": 0.88,
				"strata_strength": 0.36,
				"haze_start": 4600.0,
				"haze_end": 17800.0,
				"haze_strength": 0.52,
			})
			_realworld_terrain = rw_hoth
			if _player != null:
				rw_hoth.call("update_camera_anchor", _player.position)
			var hoth_prof := CinemaFX.get_theater_profile("hoth")
			if _world_env != null and _world_env.environment != null and _world_env.environment.sky != null:
				var h_sm: ShaderMaterial = _world_env.environment.sky.sky_material as ShaderMaterial
				if h_sm != null:
					h_sm.set_shader_parameter("atmo_moon_dir", Vector3(0.635, 0.295, -0.713).normalized())
					h_sm.set_shader_parameter("atmo_moon2_dir", Vector3(0.515, 0.415, -0.750).normalized())
			# Imperial Death Squadron blockade in high polar sky (ZERO Home One!)
			_surface_root.add_child(CinemaFX.build_skybox_battle("hoth", "gcw", hoth_prof.get("sun_dir", Vector3(-0.42, 0.28, -0.86)), hoth_prof.get("fog_col", Color(0.80, 0.88, 0.97))))
			# Battlefront-2015 crisp icy-blue wispy polar clouds across 16 km skybox
			_surface_root.add_child(CinemaFX.build_sky_cumulus_layer({
				"top": Color(0.98, 0.99, 1.0),
				"mid": Color(0.80, 0.89, 0.97),
				"shadow": Color(0.46, 0.58, 0.74),
				"sun_tint": Color(1.0, 0.97, 0.92),
				"haze": Color(0.80, 0.88, 0.97),
				"sun_dir": hoth_prof.get("sun_dir", Vector3(-0.42, 0.28, -0.86)),
				"box_center": Vector3(0.0, 560.0, -520.0),
				"box_size": Vector3(16000.0, 740.0, 16000.0),
				"opacity": 0.76,
				"coverage": 0.46,
				"density_mult": 0.012,
				"storm_darkening": 0.10,
				"layered_sky_strength": 1.0,
				"godray_strength": 0.42,
				"tunnel_arch_strength": 0.48,
				"arch_a_pos": Vector3(-420.0, 265.0, -140.0),
				"arch_b_pos": Vector3(430.0, 305.0, -560.0),
				"hero_clear_pos": Vector3(0.0, 120.0, -860.0),
				"hero_clear_radius": 520.0,
				"hero_clear_strength": 0.78,
			}, 83))

			# --- ORBITAL WORLD (Seamless Surface-to-Orbit Death Squadron Blockade!) ---
			var p_fac_h: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
			var h_exec := SquadronCapital.new()
			h_exec.defer_collision_bake = _arriving_live
			h_exec.position = Vector3(240.0, 1760.0 + SCARIF_ORBIT_Y_SHIFT, -1420.0)
			_orbital_root.add_child(h_exec)
			h_exec.setup("SSD Executor", "res://assets/fotg/executor.glb", "empire", 2400.0, _vfx, -24.0)
			if _arriving_live:
				_deferred_cap_colliders.append(h_exec)
			h_exec.neutral_observer = SquadronState.explorer_mode
			h_exec.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
			h_exec.capital_destroyed.connect(_on_cap_destroyed)
			_radar_contacts.append({"node": h_exec, "team": "capital"})

			_hoth_orbital_tyrant = SquadronCapital.new()
			_hoth_orbital_tyrant.defer_collision_bake = _arriving_live
			_hoth_orbital_tyrant.position = Vector3(-520.0, 1620.0 + SCARIF_ORBIT_Y_SHIFT, -680.0)
			_orbital_root.add_child(_hoth_orbital_tyrant)
			_hoth_orbital_tyrant.setup("ISD Tyrant", "res://assets/fotg/isd.glb", "empire", 880.0, _vfx, 18.0)
			if _arriving_live:
				_deferred_cap_colliders.append(_hoth_orbital_tyrant)
			_hoth_orbital_tyrant.neutral_observer = SquadronState.explorer_mode
			_hoth_orbital_tyrant.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
			_hoth_orbital_tyrant.capital_destroyed.connect(_on_cap_destroyed)
			if p_fac_h != "empire":
				_enemy_units.append(_hoth_orbital_tyrant)
				_enemy_units.append_array(_hoth_orbital_tyrant.get_alive_subsystems())
				_enemy_caps.append(_hoth_orbital_tyrant)
			_radar_contacts.append({"node": _hoth_orbital_tyrant, "team": "capital"})

			var h_aveng := SquadronCapital.new()
			h_aveng.defer_collision_bake = _arriving_live
			h_aveng.position = Vector3(640.0, 1660.0 + SCARIF_ORBIT_Y_SHIFT, -760.0)
			_orbital_root.add_child(h_aveng)
			h_aveng.setup("ISD Avenger", "res://assets/fotg/isd.glb", "empire", 840.0, _vfx, -32.0)
			if _arriving_live:
				_deferred_cap_colliders.append(h_aveng)
			h_aveng.neutral_observer = SquadronState.explorer_mode
			_radar_contacts.append({"node": h_aveng, "team": "capital"})

			_hoth_battle = HOTH_BATTLE_SCR.new()
			_surface_root.add_child(_hoth_battle)
			_hoth_battle.notice_requested.connect(func(msg: String, col: Color, dur: float):
				if _hud != null:
					_hud.show_notice(msg, col, dur)
			)
			_hoth_battle.ticket_delta_requested.connect(func(team_d: String, d_val: int):
				_apply_objective_ticket_delta(team_d, abs(d_val))
			)
			_hoth_battle.setup(
				_surface_root,
				_vfx,
				Callable(self, "_sample_hoth_snow_y"),
				_player,
				_ally_units,
				_enemy_units,
				_radar_contacts,
				p_fac_h,
				SquadronState.explorer_mode,
				_hoth_orbital_tyrant
			)
			_weather_gpu = CinemaFX.build_weather_particles("snow")
			_surface_root.add_child(_weather_gpu)
			# 3D Volumetric Arctic Blowing Spindrift / Blizzard Volume hugging Hoth snow ridges
			_surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
				"HothVolumetricBlizzard",
				Vector3(0.0, -28.0, -520.0),
				Vector3(12000.0, 260.0, 12000.0),
				{
					"top_col": Color(0.92, 0.96, 1.0),
					"mid_col": Color(0.68, 0.78, 0.90),
					"shadow_col": Color(0.32, 0.42, 0.58),
					"sun_tint": Color(1.0, 0.96, 0.90),
					"haze_col": Color(0.62, 0.72, 0.86),
					"sun_dir": hoth_prof.get("sun_dir", Vector3(-0.42, 0.28, -0.86)),
					"opacity": 0.40,
					"coverage": 0.54,
					"density_mult": 0.0019,
					"storm_darkening": 0.08,
					"sandstorm_strength": 0.92,
					"near_fade_start": 95.0,
					"near_fade_end": 260.0,
					"hero_clear_pos": Vector3(0.0, -40.0, -860.0),
					"hero_clear_radius": 240.0,
					"hero_clear_strength": 0.42,
					"spawn_clear_pos": Vector3(0.0, 60.0, 420.0),
					"spawn_clear_radius": 220.0,
					"wind_speed": 44.0,
					"godray_strength": 0.34,
					"seed_offset": Vector2(19.0, 52.0),
				}
			))
			_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
				[Vector3(-190.0, _sample_hoth_snow_y(-190.0, -240.0) + 4.0, -240.0), Vector3(210.0, _sample_hoth_snow_y(210.0, -280.0) + 4.0, -280.0)],
				[260.0, 290.0],
				[28.0, 32.0],
				Color(0.11, 0.13, 0.16),
				Color(0.96, 0.46, 0.14),
				Vector3(0.84, 0.0, 0.44),
				19801
			))
			_add_hero_wingman("snowspeeder", Vector3(44.0, 62.0, 390.0), Vector3(-4.0, -12.0, 18.0), 1.0, _surface_root)
			_add_hero_wingman("snowspeeder", Vector3(-48.0, 58.0, 365.0), Vector3(-3.0, 10.0, -14.0), 1.0, _surface_root)
		"scarif":
			# --- SURFACE WORLD (Rogue One Archipelago, Bathymetry Lagoons, AT-ACT & AT-ST Walkers) ---
			_scarif_walkers.clear()
			var trop_mat: ShaderMaterial = CinemaFX.make_aaa_terrain_material(
				"tropical", Color(0.11, 0.36, 0.13), Color(0.46, 0.44, 0.38), Color(0.93, 0.90, 0.79), 0.0085
			)
			var trop: MeshInstance3D = _build_sculpted_aaa_terrain(
				"ScarifArchipelagoTerrain", SCARIF_TERRAIN_SIZE, 180, 96, SCARIF_TERRAIN_CENTER, Callable(self, "_sample_scarif_island_y"), trop_mat, 38.0
			)
			_surface_root.add_child(trop)
			var scar_prof := CinemaFX.get_theater_profile("scarif")
			_water_lightning = WATER_LIGHTNING_SCR.new()
			_surface_root.add_child(_water_lightning)
			_water_lightning.call("setup_ocean", _surface_root, "scarif", SCARIF_WATER_Y, (scar_prof.get("sun_dir", Vector3(-0.32, 0.44, -0.84)) as Vector3).normalized(), scar_prof.get("fog_col", Color(0.68, 0.88, 0.98)))
			var bathy_tex := _bake_scarif_bathymetry_texture()
			if bathy_tex != null and _water_lightning.has_method("set_scarif_bathymetry"):
				_water_lightning.call("set_scarif_bathymetry", bathy_tex, SCARIF_TERRAIN_CENTER, SCARIF_TERRAIN_SIZE)
			var sky_bat_scar := CinemaFX.build_skybox_battle("scarif", "gcw", scar_prof.get("sun_dir", Vector3(-0.32, 0.44, -0.84)), scar_prof.get("fog_col", Color(0.68, 0.88, 0.98)))
			_surface_root.add_child(sky_bat_scar)
			_scarif_skybox_gate = sky_bat_scar.find_child("SkyboxScarifShieldGate", true, false) as Node3D
			# Proposal B + D: 3-altitude sunlit tropical sky (coastal mist + cumulus islands w/ Cloud Wells + high cirrus) & 2 coastal cloud arches
			var scar_clouds := CinemaFX.build_sky_cumulus_layer({
				"top": Color(1.0, 0.99, 0.96),
				"mid": Color(0.84, 0.91, 0.97),
				"shadow": Color(0.46, 0.58, 0.72),
				"sun_tint": Color(1.0, 0.95, 0.84),
				"haze": Color(0.68, 0.88, 0.98),
				"sun_dir": scar_prof.get("sun_dir", Vector3(-0.32, 0.44, -0.84)),
				"box_center": Vector3(0.0, 440.0, -520.0),
				"box_size": Vector3(9400.0, 740.0, 9400.0),
				"opacity": 0.88,
				"coverage": 0.62,
				"density_mult": 0.015,
				"storm_darkening": 0.05,
				"layered_sky_strength": 1.0,
				"godray_strength": 0.45,
				"tunnel_arch_strength": 0.68,
				"arch_a_pos": Vector3(-340.0, 235.0, -340.0),
				"arch_b_pos": Vector3(365.0, 275.0, -640.0),
				"hero_clear_pos": Vector3(0.0, 120.0, -1080.0),
				"hero_clear_radius": 440.0,
				"hero_clear_strength": 0.68,
			}, 73)
			_surface_root.add_child(scar_clouds)
			_weather_gpu = CinemaFX.build_weather_particles("rain")
			_weather_gpu.amount_ratio = 0.0
			_surface_root.add_child(_weather_gpu)

			_build_scarif_architecture()
			_build_scarif_tropical_foliage()

			_add_hero_wingman("uwing", Vector3(-68.0, 148.0, 220.0), Vector3(-6.0, 16.0, -18.0), 1.0, _surface_root)
			_add_hero_wingman("xwing", Vector3(68.0, 140.0, 245.0), Vector3(5.0, -14.0, 22.0), 1.0, _surface_root)
			var surf_ties: Array[Node3D] = []
			for i in range(3):
				var tie_surf := AiSquadronShip.new()
				_surface_root.add_child(tie_surf)
				tie_surf.neutral_observer = SquadronState.explorer_mode
				tie_surf._player_target = _player
				tie_surf.setup("tie_interceptor", "empire", Vector3(-80.0, 145.0, -320.0), randf_range(160.0, 320.0), float(i) * 2.1, _vfx)
				_enemy_units.append(tie_surf)
				_radar_contacts.append({"node": tie_surf, "team": "enemy"})
				surf_ties.append(tie_surf)
			var surf_allies: Array[Node3D] = []
			for i in range(2):
				var xw_surf := AiSquadronShip.new()
				_surface_root.add_child(xw_surf)
				xw_surf.setup("xwing", "alliance", Vector3(-120.0, 165.0, -240.0), randf_range(180.0, 300.0), float(i) * 3.1, _vfx)
				_radar_contacts.append({"node": xw_surf, "team": "ally"})
				surf_allies.append(xw_surf)
			_spawn_scarif_walkers(surf_allies, surf_ties)
			_scarif_ground_battle = SCARIF_GROUND_BATTLE_SCR.new() as Node3D
			_scarif_ground_battle.name = "ScarifGroundBattle"
			_surface_root.add_child(_scarif_ground_battle)
			_scarif_ground_battle.call("setup", _surface_root, _vfx, _player, _scarif_walkers, Callable(self, "_sample_scarif_island_y"), SCARIF_WATER_Y, _enemy_units, _ally_units, _radar_contacts, SquadronState.selected_faction, CinemaFX.is_mobile_gfx())
			_scarif_ground_battle.connect("notice_requested", func(m: String, c: Color, d: float):
				if _hud != null:
					_hud.show_notice(m, c, d))
			_scarif_ground_battle.connect("ticket_delta_requested", func(team_d: String, d_val: int):
				_apply_objective_ticket_delta(team_d, maxi(2, int(roundf(float(abs(d_val)) * 0.5))))
			)
			if ResourceLoader.exists("res://scripts/world/scarif_surface_overhaul.gd"):
				var sc_ov_scr := ResourceLoader.load("res://scripts/world/scarif_surface_overhaul.gd") as Script
				if sc_ov_scr != null:
					sc_ov_scr.call("apply_to_scene", self, _surface_root, _water_lightning)

			# --- ORBITAL WORLD (Curved Parallel Planetary Shield, Shield Gate, Twin ISDs & Hammerhead) ---
			_scarif_act = 1
			_scarif_timer = 0.0
			_scarif_ram_t = -1.0
			_scarif_collapse_t = 0.0
			_scarif_impact_t = 1.5
			_scarif_debris_spawned = false
			_scarif_gate_crashed = false
			_scarif_gate_shattered = false
			_scarif_hh_impacted = false
			_scarif_ds_alpha = 0.0
			_scarif_ds_announced = false
			_scarif_debris_nodes.clear()
			_build_scarif_planetary_shield()

			var p_fac_sc: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
			_scarif_isd1 = SquadronCapital.new()
			_scarif_isd1.defer_collision_bake = _arriving_live
			_scarif_isd1.position = Vector3(-240.0, 1650.0 + SCARIF_ORBIT_Y_SHIFT, -520.0)
			_orbital_root.add_child(_scarif_isd1)
			_scarif_isd1.setup("ISD Persecutor", "res://assets/fotg/isd.glb", "empire", 520.0, _vfx, 6.0)
			if _arriving_live:
				_deferred_cap_colliders.append(_scarif_isd1)
			_scarif_isd1.neutral_observer = SquadronState.explorer_mode
			_scarif_isd1.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
			_scarif_isd1.capital_destroyed.connect(_on_cap_destroyed)
			if p_fac_sc != "empire":
				_enemy_units.append(_scarif_isd1)
				_enemy_units.append_array(_scarif_isd1.get_alive_subsystems())
				_enemy_caps.append(_scarif_isd1)
			_radar_contacts.append({"node": _scarif_isd1, "team": "capital"})

			_scarif_isd2 = SquadronCapital.new()
			_scarif_isd2.defer_collision_bake = _arriving_live
			_scarif_isd2.position = Vector3(245.0, 1625.0 + SCARIF_ORBIT_Y_SHIFT, -520.0)
			_orbital_root.add_child(_scarif_isd2)
			_scarif_isd2.setup("ISD Intimidator", "res://assets/fotg/isd.glb", "empire", 520.0, _vfx, -12.0)
			if _arriving_live:
				_deferred_cap_colliders.append(_scarif_isd2)
			_scarif_isd2.neutral_observer = SquadronState.explorer_mode
			_scarif_isd2.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
			_scarif_isd2.capital_destroyed.connect(_on_cap_destroyed)
			if p_fac_sc != "empire":
				_enemy_units.append(_scarif_isd2)
				_enemy_units.append_array(_scarif_isd2.get_alive_subsystems())
				_enemy_caps.append(_scarif_isd2)
			_radar_contacts.append({"node": _scarif_isd2, "team": "capital"})

			_scarif_hammerhead = ShipCatalog.instantiate_glb("res://assets/fotg/hammerhead.glb", 195.0, 0.0)
			_scarif_hammerhead.name = "HammerheadLightmaker"
			_scarif_hammerhead.position = Vector3(-620.0, 1645.0 + SCARIF_ORBIT_Y_SHIFT, -520.0)
			_scarif_hammerhead.rotation_degrees = Vector3.ZERO
			_attach_scarif_hammerhead_engines(_scarif_hammerhead)
			_orbital_root.add_child(_scarif_hammerhead)

			_scarif_ram_ctrl = SCARIF_RAM_SCR.new()
			_scarif_ram_ctrl.name = "ScarifHammerheadRamController"
			_orbital_root.add_child(_scarif_ram_ctrl)
			_scarif_ram_ctrl.setup({
				"orbital_root": _orbital_root,
				"isd1": _scarif_isd1,
				"isd2": _scarif_isd2,
				"hammerhead": _scarif_hammerhead,
				"gate": _scarif_gate,
				"skybox_gate": _scarif_skybox_gate,
				"vfx": _vfx,
				"player": _player,
				"lens_fx": _lens_fx,
				"orbit_y_shift": SCARIF_ORBIT_Y_SHIFT,
				"on_hh_impact": func() -> void: _scarif_hh_impacted = true,
				"on_isd_collision": func() -> void: _scarif_debris_spawned = true,
				"on_gate_crash": func(gpos: Vector3) -> void:
					_scarif_gate_crashed = true
					_trigger_scarif_shield_impact(gpos),
				"on_gate_shatter": func() -> void: _scarif_gate_shattered = true,
				"on_shield_break": func() -> void:
					if not _planetary_shield_broken:
						_planetary_shield_broken = true
						_scarif_act = 4
						if _hud != null:
							_hud.show_notice("SHIELD GATE DESTROYED - DIVE TO SCARIF SURFACE!", Color(0.38, 0.96, 1.0), 5.5),
				"on_collapse_progress": func(u: float) -> void:
					_scarif_collapse_t = u
					if _scarif_shield_mat != null:
						_scarif_shield_mat.set_shader_parameter("collapse_t", _scarif_collapse_t)
					if _atmo_transition != null:
						_atmo_transition.set_planetary_shield(1.0 - _scarif_collapse_t)
					if _scarif_collapse_t >= 1.0:
						if _planetary_shield_dome != null and is_instance_valid(_planetary_shield_dome):
							_planetary_shield_dome.visible = false
						if _atmo_transition != null:
							_atmo_transition.set_planetary_shield(0.0)
							_atmo_transition.set_planetary_shield_collapsed(true),
			})

			_add_hero_wingman("xwing", Vector3(68.0, 1682.0, 290.0), Vector3(-12.0, -14.0, 22.0), 1.0, _orbital_root)
			_add_hero_wingman("uwing", Vector3(-62.0, 1690.0, 265.0), Vector3(-10.0, 16.0, -18.0), 1.0, _orbital_root)
			_spawn_distant_skybox_fleet(_orbital_root, "ScarifEscort", [
				["res://assets/fotg/isd.glb", 1420.0, Vector3(-2150.0, 1980.0, -3450.0), Vector3(4.0, 26.0, -5.0)],
				["res://assets/fotg/isd.glb", 1360.0, Vector3(2280.0, 1920.0, -3720.0), Vector3(3.0, -32.0, 4.0)],
			], Color(0.24, 0.46, 0.72), 0.44, 0.40, 0.68)
			_vfx.spawn_explosion(Vector3(195.0, 1665.0, -560.0), 5.2, Color(1.0, 0.52, 0.12))
			_vfx.spawn_explosion(Vector3(-120.0, 1605.0, -440.0), 4.0, Color(1.0, 0.44, 0.10))
		"geonosis":
			# Star Wars Battlefront II (2017) & Episode II Geonosis - Trippa Hive / Pipeline Junction West (v0.23.1):
			# 20 km x 20 km real-world red-rock canyon & mesa 16-bit DEM (dedicated Geonosis biome 7 + terrain shadows),
			# 3D volumetric rolling haboob sandstorm + dual wind-sand particles, 4 organic sandstone arches,
			# 9 mesa-crown Trippa Hive Cathedral Spires, Pipeline Junction West CIS industrial complex,
			# 72 MultiMesh angular sandstone rock outcrops, 3 destructible Hardcell Transports,
			# 4 real destructible Republic SPHA-T Artillery Walkers firing electric-cyan beams at the lifting Core Ship,
			# landed South Ridge Republic Acclamators, and balanced AT-TE vs Hailfire & Spider Droid ground warfare!
			_realworld_terrain = null
			var rw_geo: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
			rw_geo.name = "GeonosisRealWorldTerrain"
			_surface_root.add_child(rw_geo)
			rw_geo.call("setup", {
				"dem_path": "res://assets/terrain/dem/geonosis_dem_h16.png",
				"macro_albedo_path": "res://assets/terrain/dem/geonosis_macro_albedo.jpg",
				"detail_alb_path": "res://assets/terrain/geonosis_dust.jpg",
				"detail_nrm_path": "res://assets/terrain/geonosis_dust_n.jpg",
				"detail_rgh_path": "res://assets/terrain/geonosis_dust_r.jpg",
				"cliff_alb_path": "res://assets/terrain/geonosis_mesa.jpg",
				"cliff_nrm_path": "res://assets/terrain/geonosis_mesa_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/geonosis_mesa_r.jpg",
				"detail_mean_col": Color(0.6697, 0.4189, 0.2625),
				"cliff_mean_col": Color(0.5858, 0.3157, 0.1958),
				"world_size": 20000.0,
				"center_xz": Vector2(0.0, -600.0),
				"h_min": -180.0,
				"h_max": 340.0,
				"biome": "geonosis",
				"cast_shadow": true,
				"base_col": Color(0.72, 0.44, 0.26),
				"cliff_col": Color(0.48, 0.24, 0.14),
				"accent_col": Color(0.86, 0.56, 0.34),
				"ambient_col": Color(0.38, 0.26, 0.22),
				"haze_col": Color(0.62, 0.40, 0.24),
				"macro_strength": 0.80,
				"detail_strength": 0.90,
				"strata_strength": 0.74,
				"strata_freq": 0.088,
				"haze_start": 880.0,
				"haze_end": 5800.0,
				"haze_strength": 0.54,
			})
			_realworld_terrain = rw_geo
			if _player != null:
				rw_geo.call("update_camera_anchor", _player.position)

			var geo_prof := CinemaFX.get_theater_profile("geonosis")
			var geo_sun: Vector3 = (geo_prof.get("sun_dir", Vector3(-0.35, 0.26, -0.90)) as Vector3).normalized()
			var geo_fog: Color = geo_prof.get("fog_col", Color(0.88, 0.60, 0.38))
			_surface_root.add_child(CinemaFX.build_skybox_battle("geonosis", "clone_wars", geo_sun, geo_fog))
			# Single hero 3D Volumetric Rolling Haboob Sandstorm + Dual GPU Wind-Sand Particles (no dual-raymarch overhead!)
			_geo_sandstorm_vol = CinemaFX.build_geonosis_sandstorm_volume(geo_sun, geo_fog)
			_surface_root.add_child(_geo_sandstorm_vol)
			_geo_sandstorm_mat = _geo_sandstorm_vol.get_meta("sandstorm_mat", null) as ShaderMaterial
			_weather_gpu = CinemaFX.build_weather_particles("sandstorm")
			_surface_root.add_child(_weather_gpu)
			_weather_gpu_aux = CinemaFX.build_weather_particles("sand_plumes")
			_surface_root.add_child(_weather_gpu_aux)
			_geo_storm_t = 0.0
			_geo_storm_intensity = 0.74
			_apply_geonosis_sandstorm_state(_geo_storm_intensity, 1.0)

			# 1. 4 Resculpted Organic Utah/BF2 Fly-Through Sandstone Rock Arches (rotated abutment sampling on flat ground!)
			var arch_specs: Array = [
				[Vector2(-175.0, -640.0), 305.0, 16.0, "GeonosisTrippaApproachArch"],
				[Vector2(-560.0, -350.0), 335.0, 34.0, "GeonosisWestCanyonArch"],
				[Vector2(730.0, -300.0), 345.0, -26.0, "GeonosisEastCanyonArch"],
				[Vector2(350.0, -30.0), 315.0, -42.0, "GeonosisSouthEastRidgeArch"],
			]
			for aspec in arch_specs:
				var axz: Vector2 = aspec[0] as Vector2
				var aext: float = float(aspec[1])
				var ayaw: float = float(aspec[2])
				var an := _instantiate_raw_glb_scaled("res://assets/env/geonosis_rock_arch.glb", aext, ayaw, true)
				if an != null:
					an.name = str(aspec[3])
					var arad: float = deg_to_rad(ayaw)
					var adir := Vector2(cos(arad), -sin(arad))
					var ay_base: float = _sample_geonosis_canyon_y(axz.x, axz.y)
					for frac_a in [-0.46, -0.36, -0.26, 0.26, 0.36, 0.46]:
						var sp_a: Vector2 = axz + adir * (aext * float(frac_a))
						ay_base = minf(ay_base, _sample_geonosis_canyon_y(sp_a.x, sp_a.y))
					# Arch GLB includes -3.0m subterranean talus skirt; sink skirt cleanly into terrain
					an.position = Vector3(axz.x, ay_base - aext * 0.052, axz.y)
					_surface_root.add_child(an)

			# 2. 9 Trippa Hive Cathedral Spires seated on verified flat mesa plateau crowns (12-point ring grounding!)
			var hive_specs: Array = [
				[Vector2(-1830.0, -700.0), 430.0, 22.0],
				[Vector2(-1800.0, -870.0), 495.0, -34.0],
				[Vector2(-1930.0, 50.0), 450.0, 68.0],
				[Vector2(1890.0, -450.0), 445.0, -18.0],
				[Vector2(1680.0, -1160.0), 530.0, 42.0],
				[Vector2(1450.0, -1590.0), 485.0, -56.0],
				[Vector2(-420.0, -2250.0), 550.0, 12.0],
				[Vector2(450.0, -2250.0), 515.0, -26.0],
				[Vector2(1380.0, -520.0), 435.0, 84.0],
			]
			for hsi_sp in range(hive_specs.size()):
				var hsp_d: Array = hive_specs[hsi_sp]
				var hxz: Vector2 = hsp_d[0] as Vector2
				var hext: float = float(hsp_d[1])
				var hyaw: float = float(hsp_d[2])
				var hnode := _instantiate_raw_glb_scaled("res://assets/env/geonosis_hive_spire.glb", hext, hyaw, false)
				if hnode != null:
					hnode.name = "GeonosisTrippaHiveSpire_%d" % hsi_sp
					var hy_ring: float = _sample_geonosis_canyon_y(hxz.x, hxz.y)
					var hr_rad: float = hext * 0.28
					for ri_sp in range(12):
						var ang_sp: float = float(ri_sp) * TAU / 12.0
						hy_ring = minf(hy_ring, _sample_geonosis_canyon_y(hxz.x + cos(ang_sp) * hr_rad, hxz.y + sin(ang_sp) * hr_rad))
					# Spire GLB includes extended -6.0m fluted bedrock pedestal skirt (-17.4% of total height)
					hnode.position = Vector3(hxz.x, hy_ring - hext * 0.145, hxz.y)
					_surface_root.add_child(hnode)

			# 2a. Iconic Episode II Petranaki Execution Arena carved seamlessly into the wide flat East Mesa plateau!
			if ResourceLoader.exists("res://assets/env/geonosis_petranaki_arena_aaa.glb"):
				var arena_xz := Vector2(1480.0, 80.0)
				var arena_ext: float = 620.0
				var arena_n := _instantiate_raw_glb_scaled("res://assets/env/geonosis_petranaki_arena_aaa.glb", arena_ext, 128.0, false)
				if arena_n != null:
					arena_n.name = "GeonosisPetranakiArena"
					var ay_min: float = _sample_geonosis_canyon_y(arena_xz.x, arena_xz.y)
					for ri_ar in range(16):
						var ang_ar: float = float(ri_ar) * TAU / 16.0
						ay_min = minf(ay_min, _sample_geonosis_canyon_y(arena_xz.x + cos(ang_ar) * arena_ext * 0.44, arena_xz.y + sin(ang_ar) * arena_ext * 0.44))
					# Seat subterranean sandstone mesa skirt (-46m bedrock foundation) deeply flush into the flat plateau!
					arena_n.position = Vector3(arena_xz.x, ay_min - arena_ext * 0.082, arena_xz.y)
					_surface_root.add_child(arena_n)

			# 2b. Battlefront II (2017) Pipeline Junction West & CIS Conduit Station East (with burning ruptured pipe smoke!)
			var pipe_smoke_pts: Array = []
			var pipe_specs: Array = [
				[Vector2(-560.0, -680.0), 165.0, 18.0, "GeonosisPipelineJunctionWest"],
				[Vector2(580.0, -680.0), 145.0, -158.0, "GeonosisPipelineConduitEast"],
			]
			for pspec in pipe_specs:
				var pxz: Vector2 = pspec[0] as Vector2
				var pext: float = float(pspec[1])
				var pyaw: float = float(pspec[2])
				var pnode := _instantiate_raw_glb_scaled("res://assets/env/geonosis_pipeline_junction.glb", pext, pyaw, true)
				if pnode != null:
					pnode.name = str(pspec[3])
					var py_min: float = _sample_geonosis_canyon_y(pxz.x, pxz.y)
					for ri_p in range(8):
						var ap_i: float = float(ri_p) * TAU / 8.0
						py_min = minf(py_min, _sample_geonosis_canyon_y(pxz.x + cos(ap_i) * pext * 0.42, pxz.y + sin(ap_i) * pext * 0.42))
					pnode.position = Vector3(pxz.x, py_min - pext * 0.032, pxz.y)
					_surface_root.add_child(pnode)
					var py_rad: float = deg_to_rad(pyaw)
					var leak_off := Vector3(cos(py_rad) * pext * 0.24, pext * 0.14, -sin(py_rad) * pext * 0.24)
					pipe_smoke_pts.append(pnode.position + leak_off)

			# 2c. 72 MultiMesh Sculpted Angular Geonosis Sandstone Rock Outcrops (replaces 8 flat pancake boulders!)
			var rock_glb_path := "res://assets/env/geonosis_rock_outcrop.glb"
			if ResourceLoader.exists(rock_glb_path):
				var rock_proto := _instantiate_raw_glb_scaled(rock_glb_path, 1.0, 0.0, false)
				var rock_mi_src: MeshInstance3D = null
				if rock_proto != null:
					for rch in rock_proto.find_children("*", "MeshInstance3D", true, false):
						if (rch as MeshInstance3D).mesh != null:
							rock_mi_src = rch as MeshInstance3D
							break
				if rock_mi_src != null:
					var rock_aabb: AABB = rock_mi_src.mesh.get_aabb()
					var rock_max_dim: float = maxf(0.01, maxf(rock_aabb.size.x, maxf(rock_aabb.size.y, rock_aabb.size.z)))
					var rock_rng := RandomNumberGenerator.new()
					rock_rng.seed = 23109
					var rock_xfs: Array[Transform3D] = []
					var avoid_pts: Array = [
						[Vector2(-385.0, -1065.0), 135.0], [Vector2(10.0, -1230.0), 145.0], [Vector2(415.0, -1025.0), 135.0],
						[Vector2(520.0, -1480.0), 340.0], [Vector2(-820.0, -1520.0), 340.0],
						[Vector2(-340.0, 620.0), 280.0], [Vector2(340.0, 620.0), 280.0],
						[Vector2(-240.0, 310.0), 115.0], [Vector2(255.0, 295.0), 115.0],
						[Vector2(-560.0, -680.0), 135.0], [Vector2(580.0, -680.0), 125.0],
						[Vector2(-175.0, -640.0), 110.0], [Vector2(0.0, 320.0), 320.0],
					]
					var attempts: int = 0
					while rock_xfs.size() < 72 and attempts < 400:
						attempts += 1
						var rx_o: float = rock_rng.randf_range(-1050.0, 1050.0)
						var rz_o: float = rock_rng.randf_range(-1550.0, 480.0)
						# Bias outcrops toward flanks, arch bases & cliff toes while keeping central AT-TE clash lane readable
						if absf(rx_o) < 155.0 and rz_o > -520.0 and rz_o < 240.0 and rock_rng.randf() < 0.72:
							continue
						var pt2 := Vector2(rx_o, rz_o)
						var blocked := false
						for av in avoid_pts:
							if pt2.distance_to(av[0] as Vector2) < float(av[1]):
								blocked = true
								break
						if blocked:
							continue
						var ry_c: float = _sample_geonosis_canyon_y(rx_o, rz_o)
						var target_sz: float = rock_rng.randf_range(22.0, 52.0)
						var r_sc: float = target_sz / rock_max_dim
						var ry_l: float = _sample_geonosis_canyon_y(rx_o - 14.0, rz_o)
						var ry_r: float = _sample_geonosis_canyon_y(rx_o + 14.0, rz_o)
						var ry_b: float = _sample_geonosis_canyon_y(rx_o, rz_o - 14.0)
						var ry_f: float = _sample_geonosis_canyon_y(rx_o, rz_o + 14.0)
						var ry_min: float = minf(ry_c, minf(minf(ry_l, ry_r), minf(ry_b, ry_f)))
						var r_nrm := Vector3(ry_l - ry_r, 28.0, ry_b - ry_f).normalized()
						var up_v: Vector3 = Vector3.UP.lerp(r_nrm, 0.45).normalized()
						var yaw_r: float = rock_rng.randf_range(0.0, TAU)
						var fwd_r := Vector3(sin(yaw_r), 0.0, cos(yaw_r))
						var right_r := up_v.cross(fwd_r).normalized()
						fwd_r = right_r.cross(up_v).normalized()
						var bas_r := Basis(right_r, up_v, fwd_r).scaled(Vector3(r_sc * rock_rng.randf_range(0.88, 1.24), r_sc * rock_rng.randf_range(0.72, 1.08), r_sc * rock_rng.randf_range(0.88, 1.24)))
						rock_xfs.append(Transform3D(bas_r, Vector3(rx_o, ry_min - target_sz * 0.04, rz_o)))
					var rmm := MultiMesh.new()
					rmm.transform_format = MultiMesh.TRANSFORM_3D
					rmm.mesh = _LodCells.with_lods(rock_mi_src.mesh)
					rmm.instance_count = rock_xfs.size()
					for rxi in range(rock_xfs.size()):
						rmm.set_instance_transform(rxi, rock_xfs[rxi])
					var rmmi := MultiMeshInstance3D.new()
					rmmi.name = "GeonosisRockOutcrops_GeoDynamic"
					rmmi.multimesh = rmm
					rmmi.material_override = rock_mi_src.get_active_material(0)
					rmmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if not SquadronState.is_mobile_mode() else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					_surface_root.add_child(rmmi)
					_LodCells.split(rmmi, SquadronState.is_mobile_mode())
				if rock_proto != null:
					rock_proto.queue_free()

			# Reset Geonosis live ground battle state
			_geo_core_ship = null
			_geo_core_target = null
			_geo_core_crash_t = -1.0
			_geo_core_impacted = false
			_geo_dust_wave = null
			_geo_dust_mat = null
			_geo_spha_beams.clear()
			_geo_spha_targets.clear()
			_geo_ataps.clear()
			_geo_spha_breach_announced = false
			_geo_hc_collapses.clear()
			_geo_laats.clear()
			_geo_hailfires.clear()
			_geo_attes.clear()
			_geo_spiders.clear()
			_geo_walkers.clear()
			_geo_vultures.clear()
			_geo_live_missiles.clear()
			_geo_battle_t = 0.0
			_geo_bolt_cd = 0.2
			_geo_expl_cd = 0.8

			var p_fac_geo: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
			var geo_ground_cb := Callable(self, "_sample_geonosis_canyon_y")

			# 3. 3 Iconic Destructible Battlefront II (2017) CIS Hardcell-Class Interstellar Transports!
			var hardcell_specs: Array = [
				[Vector2(-385.0, -1065.0), 255.0, 22.0, "HARDCELL TRANSPORT WEST"],
				[Vector2(10.0, -1230.0), 282.0, -14.0, "HARDCELL TRANSPORT PRIME"],
				[Vector2(415.0, -1025.0), 250.0, -38.0, "HARDCELL TRANSPORT EAST"],
			]
			for hci in range(hardcell_specs.size()):
				var hcs: Array = hardcell_specs[hci]
				var hcxz: Vector2 = hcs[0] as Vector2
				var hcext: float = float(hcs[1])
				var hcyaw: float = float(hcs[2])
				var hc_name: String = str(hcs[3])
				var hc_y := _sample_geonosis_canyon_y(hcxz.x, hcxz.y)
				var hc_rad: float = hcext * 0.27
				for ri_hc in range(8):
					var ahc: float = float(ri_hc) * TAU / 8.0
					hc_y = minf(hc_y, _sample_geonosis_canyon_y(hcxz.x + cos(ahc) * hc_rad, hcxz.y + sin(ahc) * hc_rad))
				var hc_node := _instantiate_raw_glb_scaled("res://assets/env/geonosis_hardcell.glb", hcext, hcyaw, true)
				if hc_node != null:
					hc_node.name = "GeonosisHardcell_%d" % hci
					hc_node.position = Vector3(hcxz.x, hc_y - 0.8, hcxz.y)
					_surface_root.add_child(hc_node)
					var fc_tgt := ExtendedTheaters.ReactorCoreTarget.new()
					fc_tgt.name = "HardcellFuelCells_%d" % hci
					_surface_root.add_child(fc_tgt)
					fc_tgt.position = Vector3(hcxz.x, hc_y + hcext * 0.28, hcxz.y)
					# start_shielded=false, custom_visual=true, hide_marker_mesh=true -> pure authored Hardcell glowing fuel cells (ZERO atom rings/spheres!)
					fc_tgt.setup_core(hc_name, "empire", 380.0, 62.0, Color(1.0, 0.54, 0.14), _vfx, false, true, true)
					var hc_ref: Node3D = hc_node
					var hc_base_pos: Vector3 = hc_node.position
					var hc_base_rot: Vector3 = hc_node.rotation_degrees
					fc_tgt.core_destroyed.connect(func(n_hc: String, wp_hc: Vector3):
						if _vfx != null:
							_vfx.spawn_explosion(wp_hc, 6.0, Color(1.0, 0.56, 0.14), true)
							_vfx.spawn_explosion(wp_hc + Vector3(0.0, 44.0, 0.0), 4.8, Color(1.0, 0.72, 0.24), false)
						if is_instance_valid(hc_ref):
							_tint_hull_materials(hc_ref, Color(0.26, 0.22, 0.20), 0.92, 0.35)
							_geo_hc_collapses.append({
								"node": hc_ref, "t": 0.0, "dur": 2.8,
								"base_pos": hc_base_pos, "base_rot": hc_base_rot,
								"tilt_z": 16.5 if (hci % 2 == 0) else -16.5,
							})
						_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
							[wp_hc + Vector3(0.0, 8.0, 0.0)], [320.0], [46.0],
							Color(0.16, 0.12, 0.10), Color(1.0, 0.50, 0.14), Vector3(0.88, 0.0, 0.46), 310 + hci
						))
						_apply_objective_ticket_delta("empire", 10)
						if p_fac_geo != "empire":
							_player_score += 350
						if _hud != null:
							_hud.show_notice("%s DESTROYED!" % n_hc, Color(1.0, 0.80, 0.32), 3.4)
							_hud.push_killfeed("%s DESTROYED (-10)" % n_hc, Color(1.0, 0.78, 0.30))
						if _player != null:
							_player.add_camera_shake(0.50)
					)
					if p_fac_geo != "empire":
						_enemy_units.append(fc_tgt)
						_extra_subsystems.append(fc_tgt)
						_radar_contacts.append({"node": fc_tgt, "team": "capital"})
					else:
						_ally_units.append(fc_tgt)
						_radar_contacts.append({"node": fc_tgt, "team": "ally"})

			# 4. 2 Properly Seated Trade Federation Core Ships (claws planted upright on Trippa basin floor, ZERO tilt or float!)
			var core_y_base := _sample_geonosis_canyon_y(520.0, -1480.0)
			for ri_cs in range(8):
				var acs: float = float(ri_cs) * TAU / 8.0
				core_y_base = minf(core_y_base, _sample_geonosis_canyon_y(520.0 + cos(acs) * 155.0, -1480.0 + sin(acs) * 155.0))
			var cs_hero := ShipCatalog.instantiate_glb("res://assets/fotg/core_ship.glb", 680.0, -22.0)
			var cs_hero_bb := ShipCatalog._calc_aabb(cs_hero)
			var cs_hero_bot: float = cs_hero_bb.position.y if cs_hero_bb.size.length_squared() > 0.01 else -340.0
			var core_pos := Vector3(520.0, core_y_base - cs_hero_bot - 6.0, -1480.0)
			_geo_core_origin = core_pos
			cs_hero.position = core_pos
			cs_hero.rotation_degrees = Vector3(0.0, -22.0, 0.0)
			_surface_root.add_child(cs_hero)
			_geo_core_ship = cs_hero
			var cs_far_y := _sample_geonosis_canyon_y(-1280.0, -1420.0)
			for ri_cf in range(8):
				var acf: float = float(ri_cf) * TAU / 8.0
				cs_far_y = minf(cs_far_y, _sample_geonosis_canyon_y(-1280.0 + cos(acf) * 155.0, -1420.0 + sin(acf) * 155.0))
			var cs_far := ShipCatalog.instantiate_glb("res://assets/fotg/core_ship.glb", 680.0, 35.0)
			var cs_far_bb := ShipCatalog._calc_aabb(cs_far)
			var cs_far_bot: float = cs_far_bb.position.y if cs_far_bb.size.length_squared() > 0.01 else -340.0
			cs_far.position = Vector3(-1280.0, cs_far_y - cs_far_bot - 6.0, -1420.0)
			cs_far.rotation_degrees = Vector3(0.0, 35.0, 0.0)
			_apply_distant_atmo_ship(cs_far, Color(0.62, 0.40, 0.24), 0.16, 0.14, 0.52)
			_surface_root.add_child(cs_far)
			if _vulture_perches != null:
				_vulture_perches.populate_cis_capital(cs_hero, "res://assets/fotg/core_ship.glb", 680.0, "vulture", 440.0)
				_vulture_perches.populate_cis_capital(cs_far, "res://assets/fotg/core_ship.glb", 680.0, "vulture", 440.0)

			# Exposed exterior Core Ship Stabilizer objective (strictly unshielded, zero placeholder sphere/atom-rings!)
			var core_tgt := ExtendedTheaters.ReactorCoreTarget.new()
			core_tgt.name = "GeonosisCoreStabilizer"
			_surface_root.add_child(core_tgt)
			core_tgt.position = core_pos + Vector3(-18.0, -112.0, 278.0)
			core_tgt.setup_core("CORE SHIP STABILIZER", "empire", 640.0, 74.0, Color(1.0, 0.56, 0.14), _vfx, false, true, true)
			core_tgt.core_destroyed.connect(func(_n: String, _wp: Vector3):
				_apply_objective_ticket_delta("empire", 20)
				if p_fac_geo != "empire":
					_player_score += 500
				if _hud != null:
					_hud.push_killfeed("CORE SHIP DESTROYED (-20)", Color(1.0, 0.72, 0.24))
				if _player != null:
					_player.add_camera_shake(0.90)
				trigger_geonosis_core_crash(0.0)
			)
			_geo_core_target = core_tgt
			if p_fac_geo != "empire":
				_enemy_units.append(core_tgt)
				_extra_subsystems.append(core_tgt)
				_radar_contacts.append({"node": core_tgt, "team": "capital"})
			else:
				_ally_units.append(core_tgt)
				_radar_contacts.append({"node": core_tgt, "team": "ally"})

			# 5. South Republic Forward Assault Ridge: 2 Landed Acclamator Assault Ships firmly seated across 4-corner keel footprint
			var acc_w_y := minf(_sample_geonosis_canyon_y(-340.0, 620.0), minf(
				minf(_sample_geonosis_canyon_y(-420.0, 520.0), _sample_geonosis_canyon_y(-260.0, 520.0)),
				minf(_sample_geonosis_canyon_y(-420.0, 720.0), _sample_geonosis_canyon_y(-260.0, 720.0))
			))
			var acc_low := ShipCatalog.instantiate_glb("res://assets/og/acclamator.glb", 560.0, 172.0, false, {}, false)
			acc_low.name = "GeonosisLandedAcclamatorWest"
			acc_low.position = Vector3(-340.0, acc_w_y + 56.0, 620.0)
			_surface_root.add_child(acc_low)
			var acc_e_y := minf(_sample_geonosis_canyon_y(340.0, 620.0), minf(
				minf(_sample_geonosis_canyon_y(260.0, 520.0), _sample_geonosis_canyon_y(420.0, 520.0)),
				minf(_sample_geonosis_canyon_y(260.0, 720.0), _sample_geonosis_canyon_y(420.0, 720.0))
			))
			var acc := ShipCatalog.instantiate_glb("res://assets/og/acclamator.glb", 560.0, -172.0, false, {}, false)
			acc.name = "GeonosisLandedAcclamatorEast"
			acc.position = Vector3(340.0, acc_e_y + 56.0, 620.0)
			_surface_root.add_child(acc)

			# 5b. 4 Real Grounded Destructible Republic SPHA-T Artillery Walkers firing electric-cyan beams at Core Ship!
			_build_geonosis_core_takedown(core_pos, p_fac_geo)

			# 6. 6 Live Articulated Republic AT-TE Walkers marching across Trippa Flats toward Hardcell Transports!
			var atte_specs: Array = [
				[Vector2(-240.0, 175.0), Vector2(-210.0, -280.0), 172.0],
				[Vector2(-105.0, 120.0), Vector2(-85.0, -340.0), 176.0],
				[Vector2(98.0, 110.0), Vector2(82.0, -355.0), -176.0],
				[Vector2(235.0, 155.0), Vector2(205.0, -305.0), -170.0],
				[Vector2(-165.0, -155.0), Vector2(-135.0, -560.0), 174.0],
				[Vector2(175.0, -170.0), Vector2(150.0, -575.0), -174.0],
			]
			for ai in range(atte_specs.size()):
				var at_s: Array = atte_specs[ai]
				var ap2: Vector2 = at_s[0] as Vector2
				var ape2: Vector2 = at_s[1] as Vector2
				var ap := Vector3(ap2.x, _sample_geonosis_canyon_y(ap2.x, ap2.y), ap2.y)
				var ap_end := Vector3(ape2.x, _sample_geonosis_canyon_y(ape2.x, ape2.y), ape2.y)
				var atte_w := SCARIF_WALKER_SCR.new() as Node3D
				var awps: Array[Vector3] = [ap, ap_end]
				_surface_root.add_child(atte_w)
				var atte_tgts: Array[Node3D] = _enemy_units if p_fac_geo != "empire" else _ally_units
				atte_w.call("setup", "atte", "REPUBLIC AT-TE %d" % (ai + 1), "alliance", awps, deg_to_rad(float(at_s[2])), 40 + ai, _vfx, geo_ground_cb, -999.0, Callable(), atte_tgts, _player, SquadronState.explorer_mode)
				var hc_t_idx: int = ai % 3
				var hc_txz: Vector2 = (hardcell_specs[hc_t_idx] as Array)[0] as Vector2
				atte_w.call("set_ground_bombard_target", Vector3(hc_txz.x, _sample_geonosis_canyon_y(hc_txz.x, hc_txz.y) + 82.0, hc_txz.y))
				atte_w.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
				if p_fac_geo == "empire":
					_enemy_units.append(atte_w)
					_radar_contacts.append({"node": atte_w, "team": "enemy"})
				else:
					_ally_units.append(atte_w)
					_radar_contacts.append({"node": atte_w, "team": "ally"})
				_vfx.register_target(atte_w)
				_geo_walkers.append(atte_w)
				_geo_attes.append(ap)

			# 6b. 4 Agile Republic TX-130 Saber-Class Fighter Tanks flanking the AT-TE advance across Trippa Flats!
			var tx_geo_routes: Array = [
				[Vector2(-295.0, 120.0), Vector2(-265.0, -165.0), Vector2(-175.0, -290.0), Vector2(-190.0, 20.0)],
				[Vector2(290.0, 115.0), Vector2(255.0, -175.0), Vector2(165.0, -305.0), Vector2(185.0, 15.0)],
				[Vector2(-135.0, 55.0), Vector2(-115.0, -235.0), Vector2(-30.0, -345.0), Vector2(-55.0, -30.0)],
				[Vector2(140.0, 45.0), Vector2(120.0, -250.0), Vector2(35.0, -360.0), Vector2(60.0, -35.0)],
			]
			var tx_geo_tgts: Array[Node3D] = _enemy_units if p_fac_geo != "empire" else _ally_units
			for txi in range(tx_geo_routes.size()):
				var tx_wps: Array[Vector3] = []
				for w2 in (tx_geo_routes[txi] as Array):
					var v2: Vector2 = w2 as Vector2
					tx_wps.append(Vector3(v2.x, _sample_geonosis_canyon_y(v2.x, v2.y), v2.y))
				var tx_n := TX130_TANK_SCR.new() as Node3D
				_surface_root.add_child(tx_n)
				tx_n.call("setup", "TX-130 SABER %d" % (txi + 1), "alliance", tx_wps, PI, txi, _vfx, geo_ground_cb, tx_geo_tgts, _player, SquadronState.explorer_mode, Color(0.86, 0.54, 0.34), 1.70)
				var hc_txz2: Vector2 = (hardcell_specs[txi % hardcell_specs.size()] as Array)[0] as Vector2
				tx_n.call("set_ground_bombard_target", Vector3(hc_txz2.x, _sample_geonosis_canyon_y(hc_txz2.x, hc_txz2.y) + 38.0, hc_txz2.y))
				tx_n.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
				if p_fac_geo == "empire":
					_enemy_units.append(tx_n)
					_radar_contacts.append({"node": tx_n, "team": "enemy"})
				else:
					_ally_units.append(tx_n)
					_radar_contacts.append({"node": tx_n, "team": "ally"})
				_vfx.register_target(tx_n)
				_geo_walkers.append(tx_n)

			# 6c. Rolling Republic HAVw A6 Juggernaut Clone Turbo Tank thundering across Trippa Flats!
			var geo_jugg := TURBO_TANK_SCR.new() as Node3D
			var geo_jugg_wps: Array[Vector3] = [
				Vector3(-55.0, 0.0, 65.0),
				Vector3(-42.0, 0.0, -310.0),
				Vector3(115.0, 0.0, -360.0),
				Vector3(110.0, 0.0, 45.0),
			]
			var geo_bombard_pts: Array[Vector3] = []
			for hc_s in hardcell_specs:
				var hxz_j: Vector2 = (hc_s as Array)[0] as Vector2
				geo_bombard_pts.append(Vector3(hxz_j.x, _sample_geonosis_canyon_y(hxz_j.x, hxz_j.y) + 28.0, hxz_j.y))
			_surface_root.add_child(geo_jugg)
			geo_jugg.call("setup", "HAVw A6 JUGGERNAUT 1", "alliance", geo_jugg_wps, 0.0, 10, _vfx, geo_ground_cb, tx_geo_tgts, _player, {
				"theater": "geonosis",
				"cruise_speed": 20.5,
				"loop_circuit": true,
				"headlights": true,
				"bombard_targets": geo_bombard_pts,
				"neutral_observer": SquadronState.explorer_mode,
			})
			geo_jugg.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
			if p_fac_geo == "empire":
				_enemy_units.append(geo_jugg)
				_radar_contacts.append({"node": geo_jugg, "team": "enemy"})
			else:
				_ally_units.append(geo_jugg)
				_radar_contacts.append({"node": geo_jugg, "team": "ally"})
			_vfx.register_target(geo_jugg)

			# 6d. Republic Recon & Support Detachments (AT-RT Walkers, BARC Speeders, ISP Swamp Speeders) across Trippa Flats!
			var geo_recon_specs: Array = [
				["res://assets/env/atrt_walker_aaa.glb", Vector2(-325.0, 210.0), 11.5, 170.0],
				["res://assets/env/atrt_walker_aaa.glb", Vector2(-155.0, 195.0), 11.5, 176.0],
				["res://assets/env/atrt_walker_aaa.glb", Vector2(165.0, 190.0), 11.5, -172.0],
				["res://assets/env/atrt_walker_aaa.glb", Vector2(315.0, 205.0), 11.5, -166.0],
				["res://assets/env/barc_speeder_aaa.glb", Vector2(-215.0, 85.0), 12.5, 174.0],
				["res://assets/env/barc_speeder_aaa.glb", Vector2(210.0, 72.0), 12.5, -174.0],
				["res://assets/env/barc_speeder_aaa.glb", Vector2(-90.0, -45.0), 12.5, 178.0],
				["res://assets/env/barc_speeder_aaa.glb", Vector2(95.0, -60.0), 12.5, -176.0],
				["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(-270.0, 10.0), 16.5, 168.0],
				["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(265.0, -10.0), 16.5, -168.0],
				["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(-45.0, 145.0), 16.5, 176.0],
				["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(45.0, 138.0), 16.5, -176.0],
			]
			for gri in range(geo_recon_specs.size()):
				var grs: Array = geo_recon_specs[gri]
				var gr_path: String = str(grs[0])
				if ResourceLoader.exists(gr_path):
					var gxz: Vector2 = grs[1] as Vector2
					var gr_n := _instantiate_raw_glb_scaled(gr_path, float(grs[2]), float(grs[3]), false)
					if gr_n != null:
						gr_n.name = "GeonosisRepublicRecon_%d" % gri
						var gy_r: float = _sample_geonosis_canyon_y(gxz.x, gxz.y)
						gr_n.position = Vector3(gxz.x, gy_r + (1.8 if ("barc" in gr_path or "isp" in gr_path) else -0.2), gxz.y)
						CinemaFX._disable_shadow_recursive(gr_n)
						_surface_root.add_child(gr_n)

			# 7. 7 Properly Scaled (14.5m), Grounded, Slope-Aligned & Destructible CIS Hailfire Droid Wheel-Tanks!
			var hf_glb := "res://assets/fotg/hailfire_rigged.glb" if ResourceLoader.exists("res://assets/fotg/hailfire_rigged.glb") else "res://assets/fotg/hailfire.glb"
			var hf_specs: Array = [
				[Vector2(-185.0, -95.0), 14.5, 162.0],
				[Vector2(175.0, -110.0), 15.2, -158.0],
				[Vector2(-75.0, -280.0), 14.0, 174.0],
				[Vector2(90.0, -320.0), 14.8, -166.0],
				[Vector2(-385.0, -415.0), 15.0, 152.0],
				[Vector2(255.0, -545.0), 14.5, -148.0],
				[Vector2(20.0, -720.0), 14.8, 180.0],
			]
			for hfi in range(hf_specs.size()):
				var hf_s: Array = hf_specs[hfi]
				var hf_ext: float = float(hf_s[1])
				# Instantiate at yaw 0 so parent pivot cleanly applies heading + true terrain-normal pitch/roll!
				var hf := ShipCatalog.instantiate_glb(hf_glb, hf_ext, 0.0)
				hf.name = "GeoDynamicHailfire_%d" % hfi
				var hf_bb := ShipCatalog._calc_aabb(hf)
				var exact_yoff: float = -hf_bb.position.y if hf_bb.size.length_squared() > 0.01 else hf_ext * 0.49
				var hxz2: Vector2 = hf_s[0] as Vector2
				var hy_g := _sample_geonosis_canyon_y(hxz2.x, hxz2.y)
				var h_pos := Vector3(hxz2.x, hy_g + exact_yoff, hxz2.y)
				var h_yaw := deg_to_rad(float(hf_s[2]))
				hf.position = h_pos
				hf.rotation = Vector3(0.0, h_yaw, 0.0)
				_surface_root.add_child(hf)
				var hf_l_spin := hf.find_child("hf_left_spin", true, false) as Node3D
				var hf_r_spin := hf.find_child("hf_right_spin", true, false) as Node3D
				var hf_chassis := hf.find_child("hf_chassis", true, false) as Node3D
				var hf_rack := hf.find_child("hf_rack_pivot", true, false) as Node3D
				var wheel_r := maxf(2.0, 3.69 * (hf_ext / 8.51))
				# Destructible target proxy riding on the Hailfire so strafing runs score real kills!
				var hf_tgt := ExtendedTheaters.ReactorCoreTarget.new()
				hf_tgt.name = "HailfireTarget_%d" % hfi
				hf.add_child(hf_tgt)
				hf_tgt.position = Vector3(0.0, exact_yoff * 0.25, 0.0)
				hf_tgt.setup_core("IG-227 HAILFIRE %d" % (hfi + 1), "empire", 155.0, 12.5, Color(1.0, 0.48, 0.16), _vfx, false, true, true)
				var hf_ref: Node3D = hf
				var hf_idx: int = hfi
				hf_tgt.core_destroyed.connect(func(n_hf: String, wp_hf: Vector3):
					if _vfx != null:
						_vfx.spawn_explosion(wp_hf, 3.6, Color(1.0, 0.52, 0.14), true)
					if is_instance_valid(hf_ref):
						_tint_hull_materials(hf_ref, Color(0.16, 0.14, 0.13), 0.94, 0.35)
						hf_ref.rotation_degrees.z += 38.0
					if hf_idx < _geo_hailfires.size():
						_geo_hailfires[hf_idx]["alive"] = false
					_apply_objective_ticket_delta("empire", 2)
					if p_fac_geo != "empire":
						_player_score += 150
					if _hud != null:
						_hud.push_killfeed("%s DESTROYED (-2)" % n_hf, Color(1.0, 0.72, 0.28))
				)
				if p_fac_geo != "empire":
					_enemy_units.append(hf_tgt)
				else:
					_ally_units.append(hf_tgt)
				_geo_hailfires.append({
					"node": hf,
					"target": hf_tgt,
					"alive": true,
					"left_spin": hf_l_spin,
					"right_spin": hf_r_spin,
					"chassis": hf_chassis,
					"rack": hf_rack,
					"wheel_r": wheel_r,
					"y_off": exact_yoff,
					"yaw_rad": h_yaw,
					"wheel_angle": float(hfi) * 0.7,
					"base_pos": h_pos,
					"dir": Vector3(sin(h_yaw), 0.0, cos(h_yaw)).normalized(),
					"speed": 0.48 + float(hfi % 3) * 0.14,
					"amp": 26.0 + float(hfi % 2) * 12.0,
					"phase": float(hfi) * 1.15,
					"missile_cd": 1.2 + float(hfi) * 0.48,
				})

			# 8. 5 Live Articulated CIS Homing Spider Droids & 5 Dwarf Spider Droids across Trippa Flats
			var hs_pos: Array = [
				Vector2(-245.0, -240.0), Vector2(230.0, -270.0),
				Vector2(-55.0, -490.0), Vector2(185.0, -610.0),
				Vector2(-210.0, -820.0),
			]
			var spider_tgts: Array[Node3D] = _ally_units if p_fac_geo != "empire" else _enemy_units
			for hsi in range(hs_pos.size()):
				var hsp2: Vector2 = hs_pos[hsi] as Vector2
				var hsp := Vector3(hsp2.x, _sample_geonosis_canyon_y(hsp2.x, hsp2.y), hsp2.y)
				var hsd_w := SCARIF_WALKER_SCR.new() as Node3D
				var hwps: Array[Vector3] = [hsp, hsp + Vector3(randf_range(-52.0, 52.0), 0.0, 115.0)]
				_surface_root.add_child(hsd_w)
				hsd_w.call("setup", "homing_spider", "OG-9 HOMING SPIDER %d" % (hsi + 1), "empire", hwps, randf_range(-0.45, 0.45), 60 + hsi, _vfx, geo_ground_cb, -999.0, Callable(), spider_tgts, _player, SquadronState.explorer_mode)
				hsd_w.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
				if p_fac_geo != "empire":
					_enemy_units.append(hsd_w)
					_radar_contacts.append({"node": hsd_w, "team": "enemy"})
				else:
					_ally_units.append(hsd_w)
					_radar_contacts.append({"node": hsd_w, "team": "ally"})
				_vfx.register_target(hsd_w)
				_geo_walkers.append(hsd_w)
				_geo_spiders.append(hsp)
			var ds_pos: Array = [
				Vector2(-120.0, -45.0), Vector2(105.0, -68.0),
				Vector2(-38.0, -265.0), Vector2(78.0, -385.0),
				Vector2(-165.0, -430.0),
			]
			for dsi in range(ds_pos.size()):
				var dsp2: Vector2 = ds_pos[dsi] as Vector2
				var dsp := Vector3(dsp2.x, _sample_geonosis_canyon_y(dsp2.x, dsp2.y), dsp2.y)
				var dsd_w := SCARIF_WALKER_SCR.new() as Node3D
				var dwps: Array[Vector3] = [dsp, dsp + Vector3(randf_range(-42.0, 42.0), 0.0, 95.0)]
				_surface_root.add_child(dsd_w)
				dsd_w.call("setup", "dwarf_spider", "DSD1 DWARF SPIDER %d" % (dsi + 1), "empire", dwps, randf_range(-0.55, 0.55), 80 + dsi, _vfx, geo_ground_cb, -999.0, Callable(), spider_tgts, _player, SquadronState.explorer_mode)
				dsd_w.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
				if p_fac_geo != "empire":
					_enemy_units.append(dsd_w)
					_radar_contacts.append({"node": dsd_w, "team": "enemy"})
				else:
					_ally_units.append(dsd_w)
					_radar_contacts.append({"node": dsd_w, "team": "ally"})
				_vfx.register_target(dsd_w)
				_geo_walkers.append(dsd_w)
				_geo_spiders.append(dsp)

			# 4 Properly Scaled (9.8m) Patrolling 4-Legged Walking Vulture Droids grounded dynamically on Trippa Flats!
			var geo_v_specs: Array = [
				[Vector2(-145.0, -140.0), 152.0, 0.2],
				[Vector2(138.0, -165.0), -148.0, 1.7],
				[Vector2(-72.0, -410.0), 166.0, 3.1],
				[Vector2(165.0, -460.0), -162.0, 4.4],
			]
			for gvs in geo_v_specs:
				var gvxz: Vector2 = gvs[0] as Vector2
				var gvp := Vector3(gvxz.x, _sample_geonosis_canyon_y(gvxz.x, gvxz.y), gvxz.y)
				var gvy: float = float(gvs[1])
				var gv_ph: float = float(gvs[2])
				var gvd := ShipCatalog.instantiate_glb("res://assets/fotg/vulture.glb", 9.8, gvy, false)
				gvd.name = "StandingVulture_Geo"
				gvd.position = gvp
				if SquadronState.is_mobile_mode():
					CinemaFX._disable_shadow_recursive(gvd)
				_surface_root.add_child(gvd)
				var gva := VultureAnimator.new(gvd)
				gva.apply_pose(1.0, gv_ph, 2.6)
				var gvb := ShipCatalog._calc_aabb(gvd)
				var gv_foot_off: float = (gvp.y - gvb.position.y) if gvb.size.length_squared() > 0.0001 else 0.0
				gvd.position.y += gv_foot_off
				_geo_vultures.append({
					"root": gvd, "anim": gva, "base_pos": gvd.position, "foot_off": gv_foot_off,
					"yaw_rad": deg_to_rad(gvy), "phase": gv_ph,
				})

			# 4 Swooping Destructible Republic LAAT/i Gunships (canon 18.5m scale, engine glow, wingtip ball-turret emerald beams!)
			var em_sh := Shader.new()
			em_sh.code = SUPERLASER_BEAM_SHADER
			var em_mat := ShaderMaterial.new()
			em_mat.shader = em_sh
			em_mat.set_shader_parameter("beam_col", Color(0.14, 1.0, 0.34))
			em_mat.set_shader_parameter("core_col", Color(0.86, 1.0, 0.88))
			em_mat.set_shader_parameter("intensity", 3.4)
			em_mat.set_shader_parameter("pulse_speed", 14.0)
			var laat_orbits: Array = [
				{"center": Vector3(-55.0, -34.0, -110.0), "rx": 155.0, "rz": 135.0, "ry": 14.0, "speed": 0.34, "phase": 0.35, "txz": Vector2(-55.0, -240.0)},
				{"center": Vector3(65.0, -28.0, -160.0), "rx": 165.0, "rz": 140.0, "ry": 16.0, "speed": -0.30, "phase": 2.1, "txz": Vector2(135.0, -265.0)},
				{"center": Vector3(-75.0, 4.0, -310.0), "rx": 195.0, "rz": 155.0, "ry": 18.0, "speed": 0.26, "phase": 4.0, "txz": Vector2(-95.0, -445.0)},
				{"center": Vector3(40.0, 28.0, -250.0), "rx": 215.0, "rz": 175.0, "ry": 20.0, "speed": -0.24, "phase": 5.2, "txz": Vector2(145.0, -460.0)},
			]
			var laat_spec := ShipCatalog.get_ship("laat")
			for loi in range(laat_orbits.size()):
				var lo: Dictionary = laat_orbits[loi]
				var lc: Vector3 = lo["center"]
				var lp0 := lc + Vector3(cos(float(lo["phase"])) * float(lo["rx"]), 0.0, sin(float(lo["phase"])) * float(lo["rz"]))
				var lship := ShipCatalog.instantiate_glb("res://assets/fotg/laat.glb", 18.5, 0.0, true, laat_spec, true)
				lship.name = "GeoDynamicLaat_%d" % loi
				lship.position = lp0
				_surface_root.add_child(lship)
				var beams: Array[MeshInstance3D] = []
				for _bi in range(2):
					var lb := MeshInstance3D.new()
					lb.name = "LaatBeam"
					var lbm := CylinderMesh.new(); lbm.top_radius = 0.38; lbm.bottom_radius = 0.38; lbm.height = 1.0; lbm.radial_segments = 16
					lb.mesh = lbm; lb.material_override = em_mat; lb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					_surface_root.add_child(lb)
					beams.append(lb)
				var ltxz: Vector2 = lo["txz"] as Vector2
				var ltgt := Vector3(ltxz.x, _sample_geonosis_canyon_y(ltxz.x, ltxz.y) + 3.0, ltxz.y)
				# Real lockable/shootable hitbox so EVERY Geonosis LAAT/i Gunship can be destroyed in flames!
				var laat_tgt := ExtendedTheaters.ReactorCoreTarget.new()
				laat_tgt.name = "GeoLaatTarget_%d" % loi
				lship.add_child(laat_tgt)
				laat_tgt.position = Vector3.ZERO
				laat_tgt.setup_core("LAAT/i GUNSHIP %d" % (loi + 1), "alliance", 240.0, 12.5, Color(0.26, 0.88, 1.0), _vfx, false, true, true)
				var laat_ref: Node3D = lship
				var laat_idx: int = loi
				var laat_beams_ref: Array[MeshInstance3D] = beams
				laat_tgt.core_destroyed.connect(func(n_lt: String, wp_lt: Vector3):
					if _vfx != null:
						_vfx.spawn_explosion(wp_lt, 4.4, Color(1.0, 0.56, 0.16), true)
					FlightAudio.play_explosion(false, wp_lt, 0.5)
					for lb_d in laat_beams_ref:
						if is_instance_valid(lb_d):
							lb_d.visible = false
					if is_instance_valid(laat_ref):
						_tint_hull_materials(laat_ref, Color(0.18, 0.15, 0.14), 0.94, 0.32)
					if laat_idx < _geo_laats.size():
						var ld_d: Dictionary = _geo_laats[laat_idx]
						ld_d["alive"] = false
						ld_d["crashing"] = true
						ld_d["crash_t"] = 0.0
						var f_dir: Vector3 = -laat_ref.global_transform.basis.z if is_instance_valid(laat_ref) else Vector3.FORWARD
						ld_d["crash_vel"] = f_dir * 62.0 + Vector3(randf_range(-14.0, 14.0), -18.0, randf_range(-14.0, 14.0))
						ld_d["crash_spin"] = Vector3(randf_range(-1.6, 1.6), randf_range(-1.2, 1.2), randf_range(2.4, 4.2) * (1.0 if (laat_idx % 2 == 0) else -1.0))
					_apply_objective_ticket_delta("alliance", 3)
					if p_fac_geo == "empire":
						_player_score += 175
					if _hud != null:
						var kcol := Color(1.0, 0.78, 0.30) if p_fac_geo == "empire" else Color(1.0, 0.44, 0.34)
						_hud.push_killfeed("%s DESTROYED (-3)" % n_lt, kcol)
						if p_fac_geo == "empire":
							_hud.show_notice("%s SHOT DOWN!" % n_lt, Color(1.0, 0.84, 0.32), 2.4)
				)
				if p_fac_geo == "empire":
					_enemy_units.append(laat_tgt)
					_radar_contacts.append({"node": laat_tgt, "team": "enemy"})
				else:
					_ally_units.append(laat_tgt)
					_radar_contacts.append({"node": laat_tgt, "team": "ally"})
				_geo_laats.append({
					"node": lship, "target_node": laat_tgt, "alive": true, "crashing": false,
					"crash_t": 0.0, "crash_vel": Vector3.ZERO, "crash_spin": Vector3.ZERO, "smoke_cd": 0.15,
					"center": lc, "rx": float(lo["rx"]), "rz": float(lo["rz"]),
					"ry": float(lo["ry"]), "speed": float(lo["speed"]), "phase": float(lo["phase"]),
					"beams": beams, "target": ltgt, "missile_cd": 1.3 + float(loi) * 0.65,
				})

			# Live animated missile smoke shader & motor glow materials (ZERO frozen static missile statues!)
			var gm_sh := Shader.new()
			gm_sh.code = GEO_MISSILE_SMOKE_SHADER
			var gm_mat := ShaderMaterial.new()
			gm_mat.shader = gm_sh
			gm_mat.set_shader_parameter("base_alpha", 0.40)
			_geo_missile_mat = gm_mat

			_geo_rocket_mat = StandardMaterial3D.new()
			_geo_rocket_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			_geo_rocket_mat.albedo_color = Color(1.0, 0.88, 0.64)
			_geo_rocket_mat.emission_enabled = true
			_geo_rocket_mat.emission = Color(1.0, 0.66, 0.28)
			_geo_rocket_mat.emission_energy_multiplier = 5.4

			_geo_rocket_halo_mat = StandardMaterial3D.new()
			_geo_rocket_halo_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			_geo_rocket_halo_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			_geo_rocket_halo_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
			_geo_rocket_halo_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
			_geo_rocket_halo_mat.albedo_color = Color(1.0, 0.68, 0.30, 0.38)
			_geo_rocket_halo_mat.emission_enabled = true
			_geo_rocket_halo_mat.emission = Color(1.0, 0.58, 0.22)
			_geo_rocket_halo_mat.emission_energy_multiplier = 2.8

			# Pre-spawn 5 live animated missiles on DEM-grounded trajectories (Hailfires firing South + LAATs firing North)
			for mi in range(5):
				var is_hf_m: bool = (mi < 3)
				var sx_m: float = -185.0 + float(mi) * 95.0
				var sz_m: float = -240.0 - float(mi) * 65.0 if is_hf_m else -80.0 - float(mi) * 55.0
				var tx_m: float = sx_m + (75.0 if (mi % 2 == 0) else -75.0)
				var tz_m: float = 85.0 - float(mi) * 35.0 if is_hf_m else -360.0 - float(mi) * 55.0
				var p0_m := Vector3(sx_m, _sample_geonosis_canyon_y(sx_m, sz_m) + (9.0 if is_hf_m else 75.0), sz_m)
				var p1_m := Vector3(tx_m, _sample_geonosis_canyon_y(tx_m, tz_m) + 2.5, tz_m)
				var c1_m := p0_m.lerp(p1_m, 0.34) + Vector3(randf_range(-48.0, 48.0), 68.0 if is_hf_m else 24.0, 0.0)
				var c2_m := p0_m.lerp(p1_m, 0.70) + Vector3(randf_range(-38.0, 38.0), 42.0 if is_hf_m else -12.0, 0.0)
				_spawn_geo_missile(p0_m, c1_m, c2_m, p1_m, 0.22 + float(mi) * 0.14, 2.7)
			_update_geonosis_battle(0.016)

			# Smoking battlefield wrecks grounding the wind-sheared volumetric smoke columns (environmental storytelling!)
			var wreck_smoke_pts: Array = []
			for ws_i in range(pipe_smoke_pts.size()):
				wreck_smoke_pts.append(pipe_smoke_pts[ws_i])
			var wreck_specs: Array = [
				["res://assets/fotg/laat.glb", Vector2(-285.0, -310.0), 19.0, Vector3(14.0, 48.0, -34.0)],
				["res://assets/fotg/atte.glb", Vector2(265.0, -210.0), 34.0, Vector3(8.0, -138.0, 22.0)],
				["res://assets/fotg/hailfire.glb", Vector2(-140.0, -490.0), 15.0, Vector3(-16.0, 62.0, 58.0)],
			]
			for wrk_s in wreck_specs:
				var wxz: Vector2 = wrk_s[1] as Vector2
				var wy_g: float = _sample_geonosis_canyon_y(wxz.x, wxz.y)
				var wn := ShipCatalog.instantiate_glb(str(wrk_s[0]), float(wrk_s[2]), 0.0, false)
				if wn != null:
					wn.name = "GeonosisBattleWreck"
					wn.position = Vector3(wxz.x, wy_g + float(wrk_s[2]) * 0.14, wxz.y)
					wn.rotation_degrees = wrk_s[3] as Vector3
					_tint_hull_materials(wn, Color(0.22, 0.18, 0.16), 0.94, 0.30)
					_surface_root.add_child(wn)
					wreck_smoke_pts.append(Vector3(wxz.x, wy_g + 2.5, wxz.y))
			# Wind-sheared 3D Volumetric Billow Smoke Plumes bent downwind by the Geonosis gale (ZERO legacy crossed-plane mud streaks!)
			var wrk_heights: Array = []
			var wrk_radii: Array = []
			for wi_s in range(wreck_smoke_pts.size()):
				wrk_heights.append(255.0 + float(wi_s % 3) * 35.0)
				wrk_radii.append(34.0 + float(wi_s % 2) * 10.0)
			_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
				wreck_smoke_pts, wrk_heights, wrk_radii,
				Color(0.20, 0.15, 0.12), Color(1.0, 0.50, 0.14), Vector3(0.88, 0.0, 0.46), 231
			))

			# 4 grounded Clone-Wars-colored flank desert explosions (outside immediate spawn reticle!)
			for ex_xz in [Vector2(-245.0, -165.0), Vector2(235.0, -195.0), Vector2(-190.0, -430.0), Vector2(210.0, -460.0)]:
				var ev2: Vector2 = ex_xz as Vector2
				_vfx.spawn_explosion(Vector3(ev2.x, _sample_geonosis_canyon_y(ev2.x, ev2.y) + 2.5, ev2.y), 3.4, Color(1.0, 0.52, 0.14))
		"death_star":
			# Photorealistic AI Yavin Prime + Yavin IV moon render in the skybox above a vast 39km curved ILM Death Star.
			var ds_dbl_shd: bool = not CinemaFX.is_mobile_gfx()
			# Extended 6.2km Hero Meridian Trench (18 segments curving naturally over BOTH far horizons!)
			for i in range(-4, 14):
				var tz_seg: float = 380.0 - float(i) * 345.0
				var tr := ShipCatalog.instantiate_glb("res://assets/og/ds_trench01.glb", 380.0, 0.0)
				if i >= -2 and i <= 9:
					tr.position = Vector3(0.0, 56.0, tz_seg)
				else:
					var cy_t: float = _ds_surface_y(0.0, tz_seg)
					var cn_t: Vector3 = _ds_surface_normal(0.0, tz_seg)
					tr.position = Vector3(0.0, cy_t - 60.0, tz_seg)
					var fwd_t: Vector3 = cn_t.cross(Vector3.RIGHT).normalized()
					tr.basis = Basis(Vector3.RIGHT, cn_t, -fwd_t).orthonormalized()
				if ds_dbl_shd and i >= -2 and i <= 10:
					_set_shadow_mode_recursive(tr, GeometryInstance3D.SHADOW_CASTING_SETTING_DOUBLE_SIDED)
				add_child(tr)
			_build_death_star_trench_greebles()
			_build_death_star_horizon_shell()
			# Episode IV Climax: AAA Blender 5.3 Armored Thermal Exhaust Port at Trench Terminus (Z = -2060)!
			_death_star_port = ExtendedTheaters.ReactorCoreTarget.new()
			_death_star_port.name = "DeathStarThermalExhaustPort"
			_death_star_port.position = Vector3(0.0, 10.0, -2060.0)
			add_child(_death_star_port)
			_death_star_port.setup_core("THERMAL EXHAUST PORT", "empire", 300.0, 36.0, Color(1.0, 0.44, 0.12), _vfx, false, true, true, "res://assets/env/ds_exhaust_port_aaa.glb", 84.0, -6.0)
			_death_star_port.core_destroyed.connect(func(_n: String, wp: Vector3):
				if _hud != null:
					_hud.show_notice("GREAT SHOT KID! THERMAL EXHAUST PORT HIT - DEATH STAR DETONATING!", Color(1.0, 0.82, 0.28), 5.5)
				if _vfx != null:
					_vfx.spawn_explosion(wp, 14.0, Color(1.0, 0.62, 0.18), true)
					_vfx.spawn_explosion(wp + Vector3(0.0, 32.0, 90.0), 9.5, Color(1.0, 0.44, 0.12), true)
				_apply_objective_ticket_delta("empire", MATCH_START_TICKETS)
			)
			var port_light := OmniLight3D.new()
			port_light.light_color = Color(1.0, 0.46, 0.14)
			port_light.light_energy = 18.0
			port_light.omni_range = 240.0
			port_light.position = Vector3(0.0, 38.0, -2050.0)
			add_child(port_light)
			_enemy_units.append(_death_star_port)
			_extra_subsystems.append(_death_star_port)
			_radar_contacts.append({"node": _death_star_port, "team": "capital"})
			_add_hero_wingman("xwing", Vector3(-24.0, 82.0, 295.0), Vector3(-4.0, 8.0, -22.0))
			_add_hero_wingman("tie_advanced", Vector3(20.0, 102.0, 195.0), Vector3(6.0, 170.0, 26.0))
			_add_hero_wingman("xwing", Vector3(-14.0, 52.0, 60.0), Vector3(-6.0, 4.0, 18.0))
			_vfx.spawn_explosion(Vector3(24.0, 48.0, -420.0), 3.0, Color(1.0, 0.54, 0.14))
			_vfx.spawn_explosion(Vector3(-32.0, 96.0, -640.0), 4.6, Color(1.0, 0.46, 0.10))
		"mandalore":
			# Night of a Thousand Tears (v0.17.0): 10x 3,800m Sundari megacity ruin, sculpted photogrammetry obsidian
			# caldera, clear dark storm sky, atmospheric skybox ISDs firing discrete green orbital turbolaser bolts,
			# targetable looping TIE/sa Bombers, gravity-falling bombs & multi-puff mushroom explosions.
			_build_mandalore_sundari()
			_mandalore_bombardment = MandaloreBombardment.new()
			_surface_root.add_child(_mandalore_bombardment)
			_mandalore_bombardment.setup(
				self,
				_surface_root,
				_vfx,
				_crash_fx,
				_enemy_units,
				_radar_contacts,
				CinemaFX.is_mobile_gfx()
			)
			# Hero Mandalorian wingmen flanking the approach toward the colossal 3,800m breached Sundari skyline
			_add_hero_wingman("gauntlet", Vector3(-84.0, 108.0, 255.0), Vector3(-4.0, 14.0, -18.0), 1.0, _surface_root)
			_add_hero_wingman("firespray_boba", Vector3(92.0, 104.0, 235.0), Vector3(3.0, -16.0, 20.0), 1.0, _surface_root)
			_weather_gpu = CinemaFX.build_weather_particles("embers")
			_surface_root.add_child(_weather_gpu)
		"kamino":
			_build_kamino_world()
		"mon_cala":
			_build_mon_cala_world()
		"narkina_5":
			_build_narkina_5_world()
		"cato_neimoidia":
			_build_cato_neimoidia_world()
		"sinta_glacier":
			_build_sinta_glacier_world()
		"umbara":
			_build_umbara_world()
		"atollon":
			_build_atollon_world()
		"hoth_asteroids":
			_build_hoth_asteroids_world()
		"jakku":
			_build_jakku_world()
		"tatooine":
			_build_tatooine_world()
		"eadu":
			_build_eadu_world()
		"lothal":
			_build_lothal_world()
		"dathomir":
			_build_dathomir_world()
		"the_maw":
			_build_the_maw_world()
		"lucrehulk_dock", "fondor", "star_forge", "geonosis_rings", "mustafar", "vong_coruscant", "starkiller_base", "supremacy_dqar", "exegol":
			_realworld_terrain = null
			if _ext_theater != null:
				_ext_theater.call("build_theater", tid, self, _surface_root, _vfx, _radar_contacts, _enemy_units, _extra_subsystems, _tumbling_asteroids, _collision_spheres, _vulture_perches)
				if _ext_theater.has_method("get_realworld_terrain"):
					_realworld_terrain = _ext_theater.call("get_realworld_terrain") as Node3D
					if _realworld_terrain != null and _player != null:
						_realworld_terrain.call("update_camera_anchor", _player.position)
			if tid == "starkiller_base":
				_starkiller_drain_t = 0.32
				_starkiller_drain_stage = 1
				_starkiller_preview_locked = false
				_starkiller_headlights_auto = false
				_weather_gpu = CinemaFX.build_weather_particles("snow")
				_surface_root.add_child(_weather_gpu)
				_apply_starkiller_drain_state(0.32)

func _apply_distant_atmo_ship(node: Node, atmo_col: Color, haze_strength: float = 0.52, desat: float = 0.45, brightness_mul: float = 0.68) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var std := mat as StandardMaterial3D
					var mlow: String = std.resource_name.to_lower()
					if std.blend_mode == BaseMaterial3D.BLEND_MODE_ADD:
						continue
					if std.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED and (("engine" in mlow) or ("thruster" in mlow) or ("glow" in mlow) or ("flame" in mlow) or ("beam" in mlow) or ("laser" in mlow) or ("flare" in mlow)):
						continue
					var atmo_mat: ShaderMaterial = CinemaFX.make_distant_atmo_ship_material(
						std, atmo_col, haze_strength, desat, brightness_mul
					)
					if atmo_mat != null:
						mi.set_surface_override_material(s, atmo_mat)
	for ch in node.get_children():
		_apply_distant_atmo_ship(ch, atmo_col, haze_strength, desat, brightness_mul)

func _spawn_distant_skybox_fleet(parent: Node3D, prefix: String, specs: Array, atmo_col: Color, haze_strength: float = 0.52, desat: float = 0.45, brightness_mul: float = 0.68) -> void:
	if parent == null:
		return
	for i in range(specs.size()):
		var sp: Array = specs[i]
		var glb_path: String = str(sp[0])
		if not ResourceLoader.exists(glb_path):
			continue
		var ship: Node3D = ShipCatalog.instantiate_glb(glb_path, float(sp[1]), 0.0, false)
		ship.name = "Skybox%s_%d" % [prefix, i]
		ship.position = sp[2] as Vector3
		ship.rotation_degrees = sp[3] as Vector3
		_apply_distant_atmo_ship(ship, atmo_col, haze_strength, desat, brightness_mul)
		CinemaFX._disable_shadow_recursive(ship)
		parent.add_child(ship)

func _apply_aniso_recursive_battle(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if sm.normal_enabled:
						sm.normal_scale = maxf(sm.normal_scale, 0.95)
	for ch in node.get_children():
		_apply_aniso_recursive_battle(ch)

func _instantiate_raw_glb_scaled(path: String, target_extent: float, rot_y_deg: float = 0.0, cast_shadows: bool = false) -> Node3D:
	# Loads custom film-reference GLB untouched (preserving all authored Blender PBR materials & sand aprons!)
	if not ResourceLoader.exists(path):
		return null
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return null
	var root := Node3D.new()
	root.add_child(inst)
	var aabb: AABB = ShipCatalog._calc_aabb(inst)
	var max_dim: float = maxf(0.001, maxf(aabb.size.x, maxf(aabb.size.y, aabb.size.z)))
	var sc: float = target_extent / max_dim
	var center: Vector3 = aabb.position + aabb.size * 0.5
	inst.scale = Vector3.ONE * sc
	# Seat local Y=0 strictly at the model's exact base (aabb.position.y) while centering X/Z!
	inst.position = Vector3(-center.x * sc, -aabb.position.y * sc, -center.z * sc)
	if absf(rot_y_deg) > 0.001:
		root.rotation_degrees.y = rot_y_deg
	_apply_aniso_recursive_battle(root)
	if not cast_shadows:
		CinemaFX._disable_shadow_recursive(root)
	return root

func _apply_jakku_isd_weathered_tint(node: Node) -> void:
	# Wave 1 Audit polish: darken ONLY JakkuISDHull and JakkuISDSuperstructure to scorched dark Imperial steel,
	# leaving JakkuSandDrift completely untouched so it blends seamlessly with the golden desert dunes!
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var std := mat as StandardMaterial3D
					var mname: String = std.resource_name
					if mname.is_empty():
						mname = mi.mesh.surface_get_name(s)
					if "JakkuSandDrift" in mname:
						var dm: StandardMaterial3D = StandardMaterial3D.new()
						dm.resource_name = "JakkuSandDriftSeamless"
						dm.albedo_color = Color(0.92, 0.84, 0.72)
						dm.roughness = 0.92
						dm.metallic = 0.0
						dm.uv1_triplanar = true
						dm.uv1_world_triplanar = true
						dm.uv1_scale = Vector3(0.085, 0.085, 0.085)
						if ResourceLoader.exists("res://assets/terrain/tatooine_sand.jpg"):
							dm.albedo_texture = ResourceLoader.load("res://assets/terrain/tatooine_sand.jpg") as Texture2D
						if ResourceLoader.exists("res://assets/terrain/tatooine_sand_n.jpg"):
							dm.normal_enabled = true
							dm.normal_texture = ResourceLoader.load("res://assets/terrain/tatooine_sand_n.jpg") as Texture2D
							dm.normal_scale = 1.25
						if ResourceLoader.exists("res://assets/terrain/tatooine_sand_r.jpg"):
							dm.roughness_texture = ResourceLoader.load("res://assets/terrain/tatooine_sand_r.jpg") as Texture2D
							dm.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
						dm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						mi.set_surface_override_material(s, dm)
						continue
					if ("JakkuISDHull" in mname) or ("JakkuISDSuperstructure" in mname):
						var sm: StandardMaterial3D = std.duplicate() as StandardMaterial3D
						sm.albedo_color = Color(0.56, 0.53, 0.50)
						sm.roughness = 0.88
						sm.metallic = 0.24
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						mi.set_surface_override_material(s, sm)
	for ch in node.get_children():
		_apply_jakku_isd_weathered_tint(ch)

func _build_sculpted_aaa_terrain(
	node_name: String,
	size_val: float,
	subdiv_desktop: int,
	subdiv_mobile: int,
	center_xz: Vector2,
	height_fn: Callable,
	mat: Material,
	uv_repeat: float = 28.0
) -> MeshInstance3D:
	var subdiv: int = subdiv_mobile if CinemaFX.is_mobile_gfx() else subdiv_desktop
	var cache_key: String = "%s_%d_%d" % [node_name, int(roundf(size_val)), subdiv]
	if _cached_terrain_meshes.has(cache_key):
		var cached_m: ArrayMesh = _cached_terrain_meshes[cache_key] as ArrayMesh
		if cached_m != null:
			var mi_c := MeshInstance3D.new()
			mi_c.name = node_name
			mi_c.mesh = cached_m
			mi_c.position = Vector3(center_xz.x, 0.0, center_xz.y)
			mi_c.material_override = mat
			mi_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			return mi_c

	var step: float = size_val / float(subdiv)
	var half: float = size_val * 0.5
	var grid_n: int = subdiv + 1
	var heights := PackedFloat32Array()
	heights.resize(grid_n * grid_n)

	for iz in range(grid_n):
		var lz: float = -half + float(iz) * step
		var wz: float = center_xz.y + lz
		for ix in range(grid_n):
			var lx: float = -half + float(ix) * step
			var wx: float = center_xz.x + lx
			heights[iz * grid_n + ix] = float(height_fn.call(wx, wz))
	_last_terrain_heights = heights
	_last_terrain_grid_n = grid_n

	var normals: Array[Vector3] = []
	normals.resize(grid_n * grid_n)
	for iz in range(grid_n):
		var izm: int = maxi(0, iz - 1)
		var izp: int = mini(subdiv, iz + 1)
		var dz_span: float = float(izp - izm) * step
		for ix in range(grid_n):
			var ixm: int = maxi(0, ix - 1)
			var ixp: int = mini(subdiv, ix + 1)
			var dx_span: float = float(ixp - ixm) * step
			var h_l: float = heights[iz * grid_n + ixm]
			var h_r: float = heights[iz * grid_n + ixp]
			var h_d: float = heights[izm * grid_n + ix]
			var h_u: float = heights[izp * grid_n + ix]
			normals[iz * grid_n + ix] = Vector3(
				(h_l - h_r) / maxf(0.01, dx_span),
				1.0,
				(h_d - h_u) / maxf(0.01, dz_span)
			).normalized()

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for iz in range(subdiv):
		var z0: float = -half + float(iz) * step
		var z1: float = z0 + step
		var v0: float = (float(iz) / float(subdiv)) * uv_repeat
		var v1: float = (float(iz + 1) / float(subdiv)) * uv_repeat
		for ix in range(subdiv):
			var i00: int = iz * grid_n + ix
			var i10: int = i00 + 1
			var i01: int = i00 + grid_n
			var i11: int = i01 + 1
			var x0: float = -half + float(ix) * step
			var x1: float = x0 + step
			var u0: float = (float(ix) / float(subdiv)) * uv_repeat
			var u1: float = (float(ix + 1) / float(subdiv)) * uv_repeat
			var p00 := Vector3(x0, heights[i00], z0)
			var p10 := Vector3(x1, heights[i10], z0)
			var p01 := Vector3(x0, heights[i01], z1)
			var p11 := Vector3(x1, heights[i11], z1)
			st.set_normal(normals[i00]); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(normals[i10]); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
			st.set_normal(normals[i11]); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(normals[i00]); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(normals[i11]); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(normals[i01]); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)

	st.generate_tangents()
	var built_m: ArrayMesh = st.commit()
	_cached_terrain_meshes[cache_key] = built_m
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = built_m
	mi.position = Vector3(center_xz.x, 0.0, center_xz.y)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _sample_hoth_snow_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	# Fallback procedural Episode V Glacial Valley when real-world DEM is unavailable
	var base_y: float = -114.0
	var drift_u: float = wx * 0.84 - wz * 0.54
	var drift_v: float = wx * 0.54 + wz * 0.84
	var warp: float = CinemaFX._fbm(wx * 0.0014 + 2.1, wz * 0.0014 - 1.4) * 2.3
	var sastrugi: float = (1.0 - absf(sin(drift_u * 0.0085 + warp))) * 11.5
	var roll_hills: float = (CinemaFX._fbm(wx * 0.0012, wz * 0.0012) - 0.45) * 34.0
	var ridge_n: float = 1.0 - absf(CinemaFX._fbm(drift_u * 0.0032 - 1.7, drift_v * 0.0022 + 3.2) * 2.0 - 1.0)
	# Flank canyon walls rise smoothly outside |x| > 640m
	var flank_t: float = clampf((absf(wx) - 620.0) / 860.0, 0.0, 1.0)
	flank_t = flank_t * flank_t * (3.0 - 2.0 * flank_t)
	# Echo Base North Ridge rises cleanly around Z < -680m into a defensive plateau
	var north_t: float = clampf((-680.0 - wz) / 280.0, 0.0, 1.0)
	north_t = north_t * north_t * (3.0 - 2.0 * north_t)
	var plateau_flat: float = 1.0 - clampf(Vector2(wx * 0.72, wz + 860.0).length() / 520.0, 0.0, 1.0)
	var h: float = roll_hills * (1.0 - plateau_flat * 0.78) + sastrugi * (0.28 + 0.72 * flank_t) * (1.0 - plateau_flat * 0.80)
	h += north_t * 36.0 + ridge_n * ridge_n * 118.0 * flank_t + flank_t * 72.0
	# Subtle recessed snow trench cuts at Z = -500, -355, -200
	for tz in [-500.0, -355.0, -200.0]:
		var td: float = absf(wz - float(tz))
		if absf(wx) < 460.0 and td < 24.0:
			var tt: float = 1.0 - td / 24.0
			h -= tt * tt * 6.5
	return base_y + h

static func _ensure_scarif_ribbon_aabbs() -> void:
	if not _scarif_ribbon_aabbs.is_empty():
		return
	for r in SCARIF_RIBBONS:
		var ax: float = float(r[0])
		var az: float = float(r[1])
		var bx: float = float(r[2])
		var bz: float = float(r[3])
		var abx: float = bx - ax
		var abz: float = bz - az
		var len_sq: float = abx * abx + abz * abz
		var inv_len_sq: float = (1.0 / len_sq) if len_sq > 0.001 else 0.0
		var pad: float = float(r[4]) * 1.95
		_scarif_ribbon_aabbs.append([
			minf(ax, bx) - pad, maxf(ax, bx) + pad,
			minf(az, bz) - pad, maxf(az, bz) + pad,
			ax, az, abx, abz, inv_len_sq, float(r[4]), float(r[5])
		])

func _sample_scarif_island_y(wx: float, wz: float) -> float:
	if _scarif_ribbon_aabbs.is_empty():
		_ensure_scarif_ribbon_aabbs()
	var max_h: float = -6.2

	# 1. Central Citadel Fortress Island Podium around SCARIF_CITADEL_XZ
	var d_cit: float = Vector2(wx - SCARIF_CITADEL_XZ.x, wz - SCARIF_CITADEL_XZ.y).length()
	if d_cit < 235.0:
		var cit_t: float = 1.0 - smoothstep(105.0, 225.0, d_cit)
		max_h = maxf(max_h, -2.8 + 8.6 * cit_t)

	# Attenuate domain warp near Citadel & 4 Cargo Pads so straight causeways dock cleanly
	var warp_scale: float = smoothstep(170.0, 330.0, d_cit)
	for pad_d in SCARIF_CARGO_PADS:
		var dp_w: float = Vector2(wx - float(pad_d["px"]), wz - float(pad_d["pz"])).length()
		warp_scale = minf(warp_scale, 0.14 + 0.86 * smoothstep(70.0, 180.0, dp_w))

	var n1: float = CinemaFX._fbm(wx * 0.0044 + 4.1, wz * 0.0044 - 2.3)
	var n2: float = CinemaFX._fbm(wx * 0.0044 - 3.4, wz * 0.0044 + 5.1)
	var n_fine: float = CinemaFX._fbm(wx * 0.0155 + 1.3, wz * 0.0155 - 2.7)
	var qx: float = wx + (n1 - 0.5) * 92.0 * warp_scale
	var qz: float = wz + (n2 - 0.5) * 92.0 * warp_scale
	var w_noise_mul: float = 0.78 + n1 * 0.40 + (n_fine - 0.5) * 0.18

	# 2. Winding sinuous tropical jungle & coral-sand ribbon peninsulas (AABB-pruned!)
	for ra in _scarif_ribbon_aabbs:
		if qx < float(ra[0]) or qx > float(ra[1]) or qz < float(ra[2]) or qz > float(ra[3]):
			continue
		var ax: float = float(ra[4])
		var az: float = float(ra[5])
		var abx: float = float(ra[6])
		var abz: float = float(ra[7])
		var inv_lsq: float = float(ra[8])
		var t_proj: float = clampf(((qx - ax) * abx + (qz - az) * abz) * inv_lsq, 0.0, 1.0)
		var dx: float = qx - (ax + abx * t_proj)
		var dz: float = qz - (az + abz * t_proj)
		var eff_w: float = float(ra[9]) * (0.74 + 0.26 * sin(PI * clampf(t_proj * 0.84 + 0.08, 0.0, 1.0))) * w_noise_mul
		var lim: float = eff_w * 1.48
		var dist_sq: float = dx * dx + dz * dz
		if dist_sq < lim * lim:
			var dist: float = sqrt(dist_sq)
			var u: float = 1.0 - smoothstep(0.0, eff_w * 1.18, dist)
			var h_r: float = -2.8 + (float(ra[10]) + 2.8) * smoothstep(0.0, 0.74, u) + (n_fine - 0.5) * 1.55 * u
			if h_r > max_h:
				max_h = h_r

	# 3. Level dry coral-sand shelves directly underneath the 4 Cargo Landing Pads
	for pad_d in SCARIF_CARGO_PADS:
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		var hw: float = float(pad_d["pw"]) * 0.52
		var hd: float = float(pad_d["pd"]) * 0.52
		var dp: float = maxf(absf(wx - px) - hw, absf(wz - pz) - hd)
		if dp < 42.0:
			var flat_w: float = 1.0 - smoothstep(0.0, 38.0, maxf(0.0, dp))
			max_h = lerpf(max_h, 2.2, flat_w)

	# 4. Small lagoon islets anchoring coastal shore turret bunkers (foreground right & left reef)
	for islet in SCARIF_ISLETS:
		var iv: Vector3 = islet as Vector3
		var di: float = Vector2(wx - iv.x, wz - iv.y).length()
		if di < iv.z * 1.4:
			var it: float = 1.0 - smoothstep(iv.z * 0.35, iv.z * 1.35, di)
			max_h = maxf(max_h, lerpf(-3.2, 3.1, it))

	# 5. Guarantee knee-deep shallow turquoise wading flats along the 3 AT-ACT reef patrol corridors
	for seg_act in SCARIF_WADING_SEGS:
		var sa: Vector2 = seg_act[0] as Vector2
		var sb: Vector2 = seg_act[1] as Vector2
		var sab: Vector2 = sb - sa
		var sl2: float = maxf(0.001, sab.length_squared())
		var tp_a: float = clampf((Vector2(wx, wz) - sa).dot(sab) / sl2, 0.0, 1.0)
		var da: float = Vector2(wx, wz).distance_to(sa + sab * tp_a)
		if da < 68.0:
			max_h = lerpf(-2.4, max_h, smoothstep(38.0, 68.0, da))

	# 6. Keep water-skim preview point (640, 280) strictly open turquoise lagoon
	var d_skim: float = Vector2(wx - 640.0, wz - 280.0).length()
	if d_skim < 145.0:
		max_h = lerpf(-5.6, max_h, smoothstep(95.0, 145.0, d_skim))

	return SCARIF_WATER_Y + max_h

func _sample_geonosis_canyon_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var base_y: float = -135.0
	var h: float = _sample_terrain_y(wx, wz, 4600.0, 96.0, base_y) - base_y
	var plain_d: float = Vector2(wx, wz + 110.0).length()
	var mesa_t: float = clampf((plain_d - 360.0) / 480.0, 0.0, 1.0)
	mesa_t = mesa_t * mesa_t * (3.0 - 2.0 * mesa_t)
	var raw_m: float = CinemaFX._fbm(wx * 0.0024 - 1.9, wz * 0.0024 + 2.8)
	var stepped: float = (floorf(raw_m * 4.0) + smoothstep(0.32, 0.78, fposmod(raw_m * 4.0, 1.0))) * 0.25
	var ridge: float = 1.0 - absf(CinemaFX._fbm(wx * 0.0058 + 3.1, wz * 0.0058 - 4.2) * 2.0 - 1.0)
	h += (stepped * 62.0 + ridge * ridge * 28.0) * mesa_t
	# Artillery mortar craters dotting the red dust plain
	for cp in [Vector2(-155.0, -35.0), Vector2(145.0, -55.0), Vector2(85.0, -180.0), Vector2(-125.0, -240.0)]:
		var cd: float = Vector2(wx, wz).distance_to(cp as Vector2)
		if cd < 58.0:
			var t_c: float = cd / 58.0
			h += -8.5 * exp(-t_c * t_c * 4.8) + 3.8 * exp(-pow((t_c - 0.68) / 0.20, 2.0))
	return base_y + h

func _sample_umbara_canyon_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var base_y: float = -142.0
	var h: float = _sample_terrain_y(wx, wz, 6200.0, 62.0, base_y) - base_y
	var base_d: float = Vector2(wx + 120.0, wz + 480.0).length()
	var base_flat: float = clampf((base_d - 190.0) / 180.0, 0.0, 1.0)
	base_flat = base_flat * base_flat * (3.0 - 2.0 * base_flat)
	var gorge: float = 1.0 - absf(CinemaFX._fbm(wx * 0.0026 + 4.3, wz * 0.0026 - 2.7) * 2.0 - 1.0)
	var gully: float = CinemaFX._fbm(wx * 0.0072 - 1.5, wz * 0.0072 + 3.9) - 0.5
	var wall_t: float = clampf((Vector2(wx, wz + 280.0).length() - 520.0) / 960.0, 0.0, 1.0)
	var extra: float = (gorge * gorge * 48.0 * wall_t + gully * 18.0) * base_flat
	return base_y + h * base_flat + extra

func _sample_mandalore_caldera_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var base_y: float = MandaloreBombardment.GROUND_Y
	# Keep 3,800m Sundari megacity basin strictly flush at GROUND_Y = -132.0 (dome centered at z=-1850, r~1900)
	var dist_s: float = Vector2(wx, wz + 1850.0).length()
	if dist_s <= 1860.0:
		return base_y
	var rim_t: float = clampf((dist_s - 1860.0) / 720.0, 0.0, 1.0)
	rim_t = rim_t * rim_t * rim_t * (rim_t * (rim_t * 6.0 - 15.0) + 10.0)
	# Multi-scale ridged obsidian basalt strata + terraced volcanic rubble ledges
	var macro_n: float = CinemaFX._fbm(wx * 0.0014 + 1.3, wz * 0.0014 - 2.1)
	var ridge_n: float = 1.0 - absf(CinemaFX._fbm(wx * 0.0038 - 3.4, wz * 0.0038 + 1.9) * 2.0 - 1.0)
	var detail_n: float = (CinemaFX._fbm(wx * 0.0115 + 5.7, wz * 0.0115 - 4.3) - 0.48) * 26.0
	var ledge: float = (floorf(macro_n * 5.0) + smoothstep(0.28, 0.72, fposmod(macro_n * 5.0, 1.0))) * 0.20
	var outer_t: float = clampf((dist_s - 2550.0) / 2100.0, 0.0, 1.0)
	var ridge_h: float = (maxf(0.0, ledge * 128.0 + ridge_n * ridge_n * 72.0 + detail_n) * rim_t) + outer_t * outer_t * 195.0
	# Foreground orbital bombardment craters & rubble shelves right under the player's approach (z > 65)
	if wz > 65.0:
		var app_t: float = clampf((wz - 65.0) / 140.0, 0.0, 1.0)
		var shelf: float = (CinemaFX._fbm(wx * 0.0062 + 2.4, wz * 0.0062 - 1.8) - 0.42) * 22.0
		ridge_h += maxf(0.0, shelf) * app_t * (1.0 - rim_t * 0.45)
		for cp in [
			[Vector2(-155.0, 290.0), 108.0, 15.0],
			[Vector2(175.0, 225.0), 124.0, 17.0],
			[Vector2(-25.0, 515.0), 132.0, 14.0],
			[Vector2(340.0, 440.0), 115.0, 16.0],
			[Vector2(-380.0, 410.0), 110.0, 15.0],
		]:
			var cd: float = Vector2(wx, wz).distance_to(cp[0] as Vector2)
			var cr: float = float(cp[1])
			if cd < cr:
				var ct: float = cd / cr
				var cdepth: float = float(cp[2])
				var bowl: float = -cdepth * exp(-ct * ct * 5.2) + cdepth * 0.48 * exp(-pow((ct - 0.68) / 0.19, 2.0))
				ridge_h += bowl * app_t
	return base_y + ridge_h

func _build_mandalore_caldera_terrain() -> MeshInstance3D:
	var tmat: ShaderMaterial = CinemaFX.make_aaa_terrain_material(
		"obsidian",
		Color(0.045, 0.052, 0.068),
		Color(0.09, 0.085, 0.082),
		Color(1.0, 0.38, 0.08),
		0.0045
	)
	return _build_sculpted_aaa_terrain(
		"MandoGlassedCaldera",
		10800.0,
		112,
		64,
		Vector2(0.0, -1500.0),
		Callable(self, "_sample_mandalore_caldera_y"),
		tmat,
		42.0
	)

func _build_mandalore_sundari() -> void:
	# 1. 20 km x 20 km Glassed Trinitite & Fusion-Bomb Crater Caldera DEM aligned to MandaloreBombardment.GROUND_Y = -132.0 (v0.23.3)
	_realworld_terrain = null
	var rw_mando: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_mando.name = "MandaloreRealWorldTerrain"
	_surface_root.add_child(rw_mando)
	rw_mando.call("setup", {
		"dem_path": "res://assets/terrain/dem/mandalore_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/mandalore_macro_albedo.jpg",
		"detail_alb_path": "res://assets/terrain/mandalore_glass.jpg",
		"detail_nrm_path": "res://assets/terrain/mandalore_glass_n.jpg",
		"detail_rgh_path": "res://assets/terrain/mandalore_glass_r.jpg",
		"cliff_alb_path": "res://assets/terrain/mandalore_basalt.jpg",
		"cliff_nrm_path": "res://assets/terrain/mandalore_basalt_n.jpg",
		"cliff_rgh_path": "res://assets/terrain/mandalore_basalt_r.jpg",
		"detail_mean_col": Color(0.3492, 0.3672, 0.3091),
		"cliff_mean_col": Color(0.3944, 0.3468, 0.3046),
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -1500.0),
		"h_min": -160.0,
		"h_max": 280.0,
		"biome": "obsidian",
		"cast_shadow": true,
		"base_col": Color(0.11, 0.13, 0.11),
		"cliff_col": Color(0.15, 0.13, 0.12),
		"accent_col": Color(1.0, 0.40, 0.10),
		"ambient_col": Color(0.24, 0.14, 0.10),
		"haze_col": Color(0.42, 0.18, 0.09),
		"macro_tint": Color(0.52, 0.56, 0.50),
		"macro_strength": 0.86,
		"detail_strength": 0.85,
		"strata_strength": 0.68,
		"strata_freq": 0.080,
		"haze_start": 1100.0,
		"haze_end": 6800.0,
		"haze_strength": 0.52,
	})
	_realworld_terrain = rw_mando
	if _player != null:
		rw_mando.call("update_camera_anchor", _player.position)
	# Blazing ember-lit storm cloud deck above the Night of a Thousand Tears bombardment
	_surface_root.add_child(CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.56, 0.38, 0.30),
		"mid": Color(0.46, 0.24, 0.16),
		"shadow": Color(0.14, 0.10, 0.12),
		"sun_tint": Color(1.0, 0.56, 0.22),
		"haze": Color(0.46, 0.22, 0.11),
		"sun_dir": Vector3(-0.35, 0.22, -0.91),
		"box_center": Vector3(0.0, 620.0, -900.0),
		"box_size": Vector3(11000.0, 620.0, 11000.0),
		"opacity": 0.78,
		"coverage": 0.62,
		"density_mult": 0.014,
		"storm_darkening": 0.36,
		"layered_sky_strength": 1.0,
	}, 151))

	# 2. Four monumental charred obsidian caldera mesas framing the 3,800m Sundari megacity perimeter (r >= 2500m)
	var mesa_specs: Array = [
		[Vector2(-2480.0, -1480.0), 860.0, 32.0],
		[Vector2(2520.0, -1560.0), 920.0, -48.0],
		[Vector2(-1960.0, -3960.0), 880.0, 128.0],
		[Vector2(2040.0, -4020.0), 840.0, -115.0],
	]
	for ms in mesa_specs:
		var mxz: Vector2 = ms[0] as Vector2
		var mext: float = float(ms[1])
		var m_rock: Node3D = ShipCatalog.instantiate_glb("res://assets/env/desert_rocks.glb", mext, float(ms[2]), false)
		ShipCatalog.apply_albedo_skin(m_rock, "res://assets/env/skins/desert_rocks_sullust_basalt_albedo.jpg", Color(0.24, 0.26, 0.30))
		var maabb: AABB = ShipCatalog._calc_aabb(m_rock)
		var mty: float = _sample_mandalore_caldera_y(mxz.x, mxz.y)
		m_rock.position = Vector3(mxz.x, mty - 0.14 * mext - (maabb.position.y if maabb.size.length_squared() > 0.01 else -mext * 0.35), mxz.y)
		_surface_root.add_child(m_rock)

	# 2b. Scattered sculpted dark basalt crag outcrops & shattered outer perimeter wall ruins along player approach flanks
	var crag_glb: String = "res://assets/env/mustafar_volcanic_crags.glb" if ResourceLoader.exists("res://assets/env/mustafar_volcanic_crags.glb") else "res://assets/env/desert_rocks.glb"
	for ospec in [
		[Vector2(-285.0, 265.0), 155.0, 24.0],
		[Vector2(315.0, 220.0), 170.0, -52.0],
		[Vector2(-460.0, 465.0), 210.0, 118.0],
		[Vector2(495.0, 420.0), 195.0, -134.0],
		[Vector2(-680.0, 140.0), 245.0, 62.0],
		[Vector2(710.0, 125.0), 235.0, -78.0],
	]:
		var oxz: Vector2 = ospec[0] as Vector2
		var oext: float = float(ospec[1])
		var outc: Node3D = ShipCatalog.instantiate_glb(crag_glb, oext, float(ospec[2]), false)
		outc.name = "MandoBasaltOutcrop"
		if crag_glb.ends_with("desert_rocks.glb"):
			ShipCatalog.apply_albedo_skin(outc, "res://assets/env/skins/desert_rocks_sullust_basalt_albedo.jpg", Color(0.22, 0.24, 0.28))
		else:
			_tint_hull_materials(outc, Color(0.32, 0.34, 0.40), 0.86, 0.14)
		var oaabb: AABB = ShipCatalog._calc_aabb(outc)
		var oty: float = _sample_mandalore_caldera_y(oxz.x, oxz.y)
		outc.position = Vector3(oxz.x, oty - 0.12 * oext - (oaabb.position.y if oaabb.size.length_squared() > 0.01 else -oext * 0.35), oxz.y)
		CinemaFX._disable_shadow_recursive(outc)
		_surface_root.add_child(outc)

	var mando_ruin_glb: String = "res://assets/env/mandalore_sundari_ruins_aaa.glb" if ResourceLoader.exists("res://assets/env/mandalore_sundari_ruins_aaa.glb") else "res://assets/env/jakku_wreck_ribs.glb"
	if ResourceLoader.exists(mando_ruin_glb):
		for wspec in [
			[Vector2(-215.0, 165.0), 135.0, 38.0],
			[Vector2(240.0, 145.0), 145.0, -44.0],
			[Vector2(-410.0, 310.0), 155.0, 112.0],
			[Vector2(430.0, 290.0), 150.0, -126.0],
		]:
			var wxz: Vector2 = wspec[0] as Vector2
			var wext: float = float(wspec[1])
			var ruin_w: Node3D = ShipCatalog.instantiate_glb(mando_ruin_glb, wext, float(wspec[2]), false)
			ruin_w.name = "MandoOuterWallRuin"
			var waabb: AABB = ShipCatalog._calc_aabb(ruin_w)
			var wty: float = _sample_mandalore_caldera_y(wxz.x, wxz.y)
			ruin_w.position = Vector3(wxz.x, wty - 4.0 - (waabb.position.y if waabb.size.length_squared() > 0.01 else -wext * 0.3), wxz.y)
			if CinemaFX.is_mobile_gfx():
				CinemaFX._disable_shadow_recursive(ruin_w)
			_surface_root.add_child(ruin_w)

	# 3. 10x Scale Film-Reference Shattered Sundari Megacity Ruin (3,800m diameter, 2048px PBR preserved untouched!)
	#    rot_y = -18.0 opens the colossal front-right breach & skyscraper canyons straight toward player spawn (0, 95, 420).
	#    Outer foundation skirt extends to raw y = -0.018 (ratio 0.729) so skirt_embed seals cleanly while plaza floor sits flush!
	if ResourceLoader.exists("res://assets/env/mandalore_sundari_dome.glb"):
		var dome: Node3D = ShipCatalog.instantiate_glb("res://assets/env/mandalore_sundari_dome.glb", 3800.0, -18.0, false)
		dome.name = "MandoSundariDome"
		var daabb: AABB = ShipCatalog._calc_aabb(dome)
		var skirt_embed: float = 0.017 * (daabb.size.y / 0.729) if daabb.size.y > 0.1 else 28.0
		var dome_y: float = MandaloreBombardment.GROUND_Y - daabb.position.y - skirt_embed
		dome.position = Vector3(0.0, dome_y, -1850.0)
		_surface_root.add_child(dome)

	# 4. High-energy blazing inferno lights illuminating the 3,800m shattered Sundari skyscrapers & hovering ISD undersides
	for fl_spec in [
		[Vector3(-560.0, -18.0, -1340.0), 92.0, 1850.0, Color(1.0, 0.46, 0.12)],
		[Vector3(640.0, -18.0, -1580.0), 88.0, 1850.0, Color(1.0, 0.44, 0.11)],
		[Vector3(0.0, 48.0, -1920.0), 110.0, 2200.0, Color(1.0, 0.50, 0.16)],
		[Vector3(0.0, 165.0, -920.0), 75.0, 1650.0, Color(1.0, 0.52, 0.18)],
		[Vector3(-420.0, -55.0, 320.0), 42.0, 980.0, Color(1.0, 0.40, 0.10)],
		[Vector3(380.0, -55.0, 260.0), 42.0, 980.0, Color(1.0, 0.42, 0.10)],
	]:
		var fl := OmniLight3D.new()
		fl.light_color = fl_spec[3] as Color
		fl.light_energy = float(fl_spec[1])
		fl.omni_range = float(fl_spec[2])
		fl.light_volumetric_fog_energy = 0.0
		fl.shadow_enabled = false
		fl.position = fl_spec[0] as Vector3
		_surface_root.add_child(fl)

	# 5. Colossal billowing volumetric dark smoke plumes rising across the 3,800m Sundari megacity ruins
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[
			Vector3(-1120.0, MandaloreBombardment.GROUND_Y, -1380.0),
			Vector3(1180.0, MandaloreBombardment.GROUND_Y, -1560.0),
			Vector3(-720.0, MandaloreBombardment.GROUND_Y, -2680.0),
			Vector3(840.0, MandaloreBombardment.GROUND_Y, -2780.0),
		],
		[680.0, 740.0, 820.0, 760.0],
		[84.0, 92.0, 102.0, 94.0],
		Color(0.075, 0.072, 0.078),
		Color(1.0, 0.42, 0.08),
		Vector3(1.0, 0.0, 0.25),
		1661
	))

func _set_shadow_mode_recursive(node: Node, mode: GeometryInstance3D.ShadowCastingSetting) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = mode
	for ch in node.get_children():
		_set_shadow_mode_recursive(ch, mode)

const DS_CENTER_Z := -900.0
const DS_MOON_RADIUS := 52000.0
const DS_FLAT_CORE_R := 560.0

func _ds_surface_y(wx: float, wz: float) -> float:
	var dx: float = wx
	var dz: float = wz - DS_CENTER_Z
	var r: float = sqrt(dx * dx + dz * dz)
	var reff: float = maxf(0.0, r - DS_FLAT_CORE_R)
	return 115.0 - (reff * reff) / (2.0 * DS_MOON_RADIUS)

func _ds_surface_normal(wx: float, wz: float) -> Vector3:
	var dx: float = wx
	var dz: float = wz - DS_CENTER_Z
	var r: float = sqrt(dx * dx + dz * dz)
	if r <= DS_FLAT_CORE_R + 1.0:
		return Vector3.UP
	var reff: float = r - DS_FLAT_CORE_R
	var slope: float = reff / DS_MOON_RADIUS
	return Vector3((dx / r) * slope, 1.0, (dz / r) * slope).normalized()

func _ds_normal_basis(n: Vector3, yaw_rad: float, scl: Vector3) -> Basis:
	var ref_z: Vector3 = Vector3(sin(yaw_rad), 0.0, cos(yaw_rad))
	var bx: Vector3 = n.cross(ref_z).normalized()
	if bx.length_squared() < 0.001:
		bx = Vector3.RIGHT
	var bz: Vector3 = bx.cross(n).normalized()
	return Basis(bx * scl.x, n * scl.y, bz * scl.z)

func _build_death_star_horizon_shell() -> void:
	# Unified ILM styrene-steel shader across BOTH trench and entire 39km curved Death Star moon (ZERO material seam!)
	var shell_mat: Material = ShipCatalog.get_ds_trench_shader_mat()
	var ds_sun_d: Vector3 = _key_sun.global_transform.basis.z.normalized() if (_key_sun != null and is_instance_valid(_key_sun)) else Vector3(-0.62, 0.58, -0.53).normalized()
	var ds_sun_c: Color = _key_sun.light_color if (_key_sun != null and is_instance_valid(_key_sun)) else Color(1.0, 0.96, 0.90)
	_DsTrenchFX.upgrade_material(shell_mat, ds_sun_d, ds_sun_c)

	# 1. Solid extended trench sub-floor slab sealing full 6.2km meridian canyon against space/void
	var sub_floor := MeshInstance3D.new()
	sub_floor.name = "DeathStarTrenchSubFloor"
	var sf_box := BoxMesh.new()
	sf_box.size = Vector3(210.0, 22.0, 6800.0)
	sub_floor.mesh = sf_box
	sub_floor.position = Vector3(0.0, -24.0, -1350.0)
	sub_floor.material_override = shell_mat
	sub_floor.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sub_floor)

	# 2. Seamless 39km Curved Moon-Scale Death Star Hull Cap (R = 52 km, outer radius = 19.5 km!)
	#    Starts flush right beneath the hero trench rim (|x| >= 148m, tucked 1.5m under trench lip)
	#    and curves naturally over its own geometric horizon (-3,335m drop at 19.5km -> ZERO saucer edge!).
	var center_pt := Vector3(0.0, 0.0, DS_CENTER_Z)
	var r_inner := 148.0
	var r_outer := 19500.0
	var az_segs := 96
	var rad_rings := 28
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ri in range(rad_rings):
		var t0 := float(ri) / float(rad_rings)
		var t1 := float(ri + 1) / float(rad_rings)
		# Dense radial rings near the playable 150m..4500m core, smoothly widening toward 19.5km horizon
		var r0 := lerpf(r_inner, r_outer, pow(t0, 2.25))
		var r1 := lerpf(r_inner, r_outer, pow(t1, 2.25))
		for ai in range(az_segs):
			var a0 := float(ai) / float(az_segs) * TAU
			var a1 := float(ai + 1) / float(az_segs) * TAU
			var x00 := center_pt.x + cos(a0) * r0
			var z00 := center_pt.z + sin(a0) * r0
			var x10 := center_pt.x + cos(a0) * r1
			var z10 := center_pt.z + sin(a0) * r1
			var x01 := center_pt.x + cos(a1) * r0
			var z01 := center_pt.z + sin(a1) * r0
			var x11 := center_pt.x + cos(a1) * r1
			var z11 := center_pt.z + sin(a1) * r1
			# Notch ONLY the open central Meridian Trench corridor (|x| < 56m within trench Z span)
			var mid_x := (x00 + x10 + x01 + x11) * 0.25
			var mid_z := (z00 + z10 + z01 + z11) * 0.25
			if absf(mid_x) < 62.0 and mid_z > -4250.0 and mid_z < 1850.0:
				continue
			# Subtle 1.8m tuck under hero ds_trench01 rim lip inside |x| < 188m prevents z-fighting while sealing gaps
			var tuck00: float = -1.8 if (absf(x00) < 188.0 and z00 > -4250.0 and z00 < 1850.0) else 0.0
			var tuck10: float = -1.8 if (absf(x10) < 188.0 and z10 > -4250.0 and z10 < 1850.0) else 0.0
			var tuck01: float = -1.8 if (absf(x01) < 188.0 and z01 > -4250.0 and z01 < 1850.0) else 0.0
			var tuck11: float = -1.8 if (absf(x11) < 188.0 and z11 > -4250.0 and z11 < 1850.0) else 0.0
			var p00 := Vector3(x00, _ds_surface_y(x00, z00) + tuck00, z00)
			var p10 := Vector3(x10, _ds_surface_y(x10, z10) + tuck10, z10)
			var p01 := Vector3(x01, _ds_surface_y(x01, z01) + tuck01, z01)
			var p11 := Vector3(x11, _ds_surface_y(x11, z11) + tuck11, z11)
			st.set_uv(Vector2(x00, z00) * 0.01); st.add_vertex(p00)
			st.set_uv(Vector2(x11, z11) * 0.01); st.add_vertex(p11)
			st.set_uv(Vector2(x10, z10) * 0.01); st.add_vertex(p10)
			st.set_uv(Vector2(x00, z00) * 0.01); st.add_vertex(p00)
			st.set_uv(Vector2(x01, z01) * 0.01); st.add_vertex(p01)
			st.set_uv(Vector2(x11, z11) * 0.01); st.add_vertex(p11)
	st.generate_normals()
	var shell_mi := MeshInstance3D.new()
	shell_mi.name = "DeathStarHorizonCurvedShell"
	shell_mi.mesh = st.commit()
	shell_mi.material_override = shell_mat
	shell_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(shell_mi)

	# 3. Load 4 XHigh Blender 5.3 Beveled ILM Death Star Surface Superstructure Modules (ZERO primitive cubes!)
	var mod_meshes: Array[Mesh] = []
	var mod_names: Array[String] = ["DS_Mod_ArmorPlateau", "DS_Mod_BunkerComplex", "DS_Mod_BastionBlock", "DS_Mod_CitadelTower"]
	if ResourceLoader.exists("res://assets/env/ds_surface_modules_aaa.glb"):
		var kit_scn := ResourceLoader.load("res://assets/env/ds_surface_modules_aaa.glb") as PackedScene
		if kit_scn != null:
			var kit_root := kit_scn.instantiate() as Node3D
			if kit_root != null:
				for mn in mod_names:
					var m_node := kit_root.find_child(mn, true, false) as MeshInstance3D
					if m_node != null and m_node.mesh != null:
						mod_meshes.append(_LodCells.with_hard_lods(m_node.mesh))
				kit_root.queue_free()
	if mod_meshes.is_empty():
		# Fallback to existing AAA greeble GLB if kit missing
		if ResourceLoader.exists("res://assets/env/ds_trench_greeble_aaa.glb"):
			var g_scn := ResourceLoader.load("res://assets/env/ds_trench_greeble_aaa.glb") as PackedScene
			if g_scn != null:
				var g_tmp := g_scn.instantiate() as Node3D
				if g_tmp != null:
					mod_meshes.append(ExtendedTheaters._bake_scene_to_array_mesh(g_tmp))
					g_tmp.queue_free()
	if mod_meshes.is_empty():
		var fb_b := BoxMesh.new()
		fb_b.size = Vector3(1.0, 1.0, 1.0)
		mod_meshes.append(fb_b)

	# 4. Seamless Concentric Curved Death Star Superstructure Carpet (r = 165m -> 13,600m!)
	#    NO rectangular plateau cliff! NO bare cubes! Smooth organic density & height taper to the curved horizon!
	var is_mob_ds: bool = CinemaFX.is_mobile_gfx()
	var rng := RandomNumberGenerator.new()
	rng.seed = 19770525
	var buckets: Array = []
	for _bi in range(mod_meshes.size()):
		buckets.append([])

	# 4a. Dense Flanking Trench-Border Armor Carpet (|x| = 185..1,650m, Z = -4,000..+1,700m)
	#     Seamlessly merges the hero ds_trench01 rims into endless multi-tiered Death Star architecture!
	var near_step_x: float = 215.0 if is_mob_ds else 168.0
	var near_step_z: float = 220.0 if is_mob_ds else 172.0
	var gx: float = -1650.0
	while gx <= 1650.0:
		var gz: float = -3950.0
		while gz <= 1650.0:
			var jx: float = gx + rng.randf_range(-28.0, 28.0)
			var jz: float = gz + rng.randf_range(-28.0, 28.0)
			var dist_c: float = Vector2(jx, jz - DS_CENTER_Z).length()
			# Leave open Meridian Trench corridor + 3 crisp Episode IV transverse service sub-trenches!
			var in_main_tr: bool = absf(jx) < 192.0 and jz > -4180.0 and jz < 1650.0
			var in_cross_tr: bool = (absf(jz + 320.0) < 42.0 or absf(jz + 1480.0) < 44.0 or absf(jz + 2820.0) < 46.0) and absf(jx) > 220.0
			if not in_main_tr and not in_cross_tr and dist_c < 2950.0:
				var sy: float = _ds_surface_y(jx, jz)
				var sn: Vector3 = _ds_surface_normal(jx, jz)
				var roll_m: float = rng.randf()
				var m_idx: int = 0 if roll_m < 0.36 else (1 if roll_m < 0.64 else (2 if roll_m < 0.84 else 3))
				m_idx = m_idx % mod_meshes.size()
				var yaw_q: float = float(rng.randi_range(0, 3)) * (PI * 0.5)
				var fp_w: float = rng.randf_range(128.0, 198.0) if m_idx != 3 else rng.randf_range(68.0, 118.0)
				var fp_d: float = rng.randf_range(128.0, 198.0) if m_idx != 3 else rng.randf_range(68.0, 118.0)
				var h_scl: float = rng.randf_range(26.0, 62.0) if m_idx != 3 else rng.randf_range(68.0, 138.0)
				# Extra dramatic Polar Reactor Citadel flanking the Exhaust Port terminus (Z = -2250..-2550)
				if jz < -2180.0 and jz > -2560.0 and absf(jx) < 520.0:
					h_scl *= 1.38
				var xf := Transform3D(_ds_normal_basis(sn, yaw_q, Vector3(fp_w, h_scl, fp_d)), Vector3(jx, sy - 4.0, jz))
				(buckets[m_idx] as Array).append(xf)
			gz += near_step_z
		gx += near_step_x

	# 4b. Concentric Outer Curved Moon Rings (r = 1,650m -> 13,600m, smooth organic radial taper!)
	var ring_defs: Array = [
		# [r_min, r_max, count_desktop, count_mobile, w_min, w_max, h_min, h_max, tower_prob]
		[1550.0,  3400.0, 620, 220, 150.0, 250.0, 26.0, 74.0, 0.18],
		[3400.0,  6600.0, 660, 250, 195.0, 340.0, 18.0, 52.0, 0.10],
		[6600.0, 10200.0, 480, 170, 250.0, 430.0, 12.0, 34.0, 0.04],
		[10200.0, 13800.0, 300, 100, 300.0, 500.0,  7.0, 20.0, 0.00],
	]
	for rd in ring_defs:
		var r_lo: float = float(rd[0])
		var r_hi: float = float(rd[1])
		var cnt: int = int(rd[3]) if is_mob_ds else int(rd[2])
		var w_lo: float = float(rd[4])
		var w_hi: float = float(rd[5])
		var h_lo: float = float(rd[6])
		var h_hi: float = float(rd[7])
		var tw_p: float = float(rd[8])
		for _ci in range(cnt):
			var ang: float = rng.randf_range(0.0, TAU)
			# Area-weighted radial distribution so outer rings never thin out abruptly!
			var u_r: float = rng.randf()
			var r_cur: float = sqrt(lerpf(r_lo * r_lo, r_hi * r_hi, u_r))
			var tx: float = center_pt.x + cos(ang) * r_cur
			var tz: float = center_pt.z + sin(ang) * r_cur
			if absf(tx) < 195.0 and tz > -4250.0 and tz < 1750.0:
				continue
			if absf(tx) < 1640.0 and tz > -3940.0 and tz < 1640.0:
				continue
			var ty: float = _ds_surface_y(tx, tz)
			var tn: Vector3 = _ds_surface_normal(tx, tz)
			var roll_o: float = rng.randf()
			var m_idx: int = 3 if roll_o < tw_p else (0 if roll_o < 0.50 else (1 if roll_o < 0.78 else 2))
			m_idx = m_idx % mod_meshes.size()
			var yaw_q: float = float(rng.randi_range(0, 3)) * (PI * 0.5)
			var fw: float = rng.randf_range(w_lo, w_hi)
			var fd: float = rng.randf_range(w_lo, w_hi)
			var fh: float = rng.randf_range(h_lo, h_hi) * (1.45 if m_idx == 3 else 1.0)
			# Smoothly flatten near r = 12,000..13,800m so structures melt seamlessly into the curved moon limb!
			var edge_fade: float = 1.0 - smoothstep(11500.0, 13800.0, r_cur)
			fh = maxf(5.0, fh * edge_fade)
			var xf := Transform3D(_ds_normal_basis(tn, yaw_q, Vector3(fw, fh, fd)), Vector3(tx, ty - 5.0, tz))
			(buckets[m_idx] as Array).append(xf)

	# One instanced field per module type, cut into groups with their own level of detail (~2,300 structures)
	var mmi_names: Array[String] = ["DeathStarHorizonTowers", "DeathStarSurfaceBunkers", "DeathStarSurfaceBastions", "DeathStarSurfaceCitadels"]
	for bi in range(mod_meshes.size()):
		var arr_xfs: Array = buckets[bi] as Array
		if arr_xfs.is_empty():
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mod_meshes[bi]
		mm.instance_count = arr_xfs.size()
		for ii in range(arr_xfs.size()):
			mm.set_instance_transform(ii, arr_xfs[ii] as Transform3D)
		var mmi := MultiMeshInstance3D.new()
		mmi.name = mmi_names[bi] if bi < mmi_names.size() else ("DeathStarSurfaceKit_%d" % bi)
		mmi.multimesh = mm
		mmi.material_override = shell_mat
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if is_mob_ds else (GeometryInstance3D.SHADOW_CASTING_SETTING_ON if bi == 3 else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)
		add_child(mmi)
		_LodCells.split(mmi, is_mob_ds)

func _build_death_star_trench_greebles() -> void:
	var trench_mat: Material = ShipCatalog.get_ds_trench_shader_mat()
	var rng := RandomNumberGenerator.new()
	rng.seed = 1977

	var box_m: Mesh = null
	if ResourceLoader.exists("res://assets/env/ds_trench_greeble_aaa.glb"):
		var g_scn_ds := ResourceLoader.load("res://assets/env/ds_trench_greeble_aaa.glb") as PackedScene
		if g_scn_ds != null:
			var g_tmp_ds := g_scn_ds.instantiate() as Node3D
			if g_tmp_ds != null:
				box_m = _LodCells.with_hard_lods(_LodCells.one_surface(ExtendedTheaters._bake_scene_to_array_mesh(g_tmp_ds)))
				g_tmp_ds.queue_free()
	if box_m == null:
		var fb_box := BoxMesh.new()
		fb_box.size = Vector3(1.0, 1.0, 1.0)
		box_m = fb_box

	# 1. Vertical stepped wall buttresses along both inner canyon walls (390 instances)
	#    Inner face stays strictly at |x| >= 45.0 so central flight lane x in [-34..+34] is clear.
	var wall_mm := MultiMesh.new()
	wall_mm.transform_format = MultiMesh.TRANSFORM_3D
	wall_mm.mesh = box_m
	var wall_xfs: Array[Transform3D] = []
	for i in range(195):
		for side in [-1, 1]:
			var w := rng.randf_range(5.0, 12.0)
			var h := rng.randf_range(28.0, 115.0)
			var d := rng.randf_range(6.0, 18.0)
			var px := float(side) * rng.randf_range(45.0 + w * 0.5, 58.0 + w * 0.25)
			var z := 760.0 - float(i) * 16.5 + rng.randf_range(-4.0, 4.0)
			var y_min := -14.0 + h * 0.5
			var y_max := maxf(y_min, 120.0 - h * 0.5)
			var py := rng.randf_range(y_min, y_max)
			wall_xfs.append(Transform3D(Basis().scaled(Vector3(w, h, d)), Vector3(px, py, z)))
	wall_mm.instance_count = wall_xfs.size()
	for i in range(wall_xfs.size()):
		wall_mm.set_instance_transform(i, wall_xfs[i])
	var wall_mmi := MultiMeshInstance3D.new()
	wall_mmi.name = "TrenchWallButtresses"
	wall_mmi.multimesh = wall_mm
	wall_mmi.material_override = trench_mat
	wall_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	add_child(wall_mmi)
	_LodCells.split(wall_mmi, SquadronState.is_mobile_mode())

	# 2. Dense stepped floor greebles & conduit vaults filling the shadowed trench floor (520 instances)
	#    Top face stays strictly <= 18.0 so y in [30..105] is cleanly flyable while floor <= 18 is solid.
	var flr_mm := MultiMesh.new()
	flr_mm.transform_format = MultiMesh.TRANSFORM_3D
	flr_mm.mesh = box_m
	flr_mm.instance_count = 520
	for i in range(520):
		var w := rng.randf_range(5.0, 18.0)
		var h := rng.randf_range(4.0, 22.0)
		var d := rng.randf_range(6.0, 24.0)
		var px := rng.randf_range(-38.0, 38.0)
		var py_top_lim := 18.0 - h * 0.5
		var py := rng.randf_range(minf(-18.0, py_top_lim), py_top_lim)
		var pz := rng.randf_range(-2450.0, 760.0)
		flr_mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(w, h, d)), Vector3(px, py, pz)))
	var flr_mmi := MultiMeshInstance3D.new()
	flr_mmi.name = "TrenchFloorGreebles"
	flr_mmi.multimesh = flr_mm
	flr_mmi.material_override = trench_mat
	flr_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	add_child(flr_mmi)
	_LodCells.split(flr_mmi, SquadronState.is_mobile_mode())

	# 3. Layered upper canyon rim superstructure clusters (560 instances)
	var rim_mm := MultiMesh.new()
	rim_mm.transform_format = MultiMesh.TRANSFORM_3D
	rim_mm.mesh = box_m
	rim_mm.instance_count = 560
	for i in range(560):
		var side := -1.0 if (i % 2 == 0) else 1.0
		var w := rng.randf_range(12.0, 42.0)
		var h := rng.randf_range(8.0, 28.0)
		var d := rng.randf_range(14.0, 46.0)
		var px := side * rng.randf_range(62.0, 260.0)
		var py := rng.randf_range(118.0, 148.0)
		var pz := rng.randf_range(-2450.0, 760.0)
		rim_mm.set_instance_transform(i, Transform3D(Basis().scaled(Vector3(w, h, d)), Vector3(px, py, pz)))
	var rim_mmi := MultiMeshInstance3D.new()
	rim_mmi.name = "TrenchRimSuperstructure"
	rim_mmi.multimesh = rim_mm
	rim_mmi.material_override = trench_mat
	rim_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	add_child(rim_mmi)
	_LodCells.split(rim_mmi, SquadronState.is_mobile_mode())

	# 4. Film-reference articulated Episode IV XX-9 Heavy Turbolaser emplacements (30 live towers)
	var tb_root := Node3D.new()
	tb_root.name = "DeathStarTurbolasers"
	add_child(tb_root)
	_ds_turbolasers.clear()
	var is_mob_ds: bool = SquadronState.is_mobile_mode()
	var tower_specs: Array = []
	# 18 rim towers flanking both sides of the trench canyon (sunk 4m into rim superstructure)
	for i in range(18):
		var side := -1.0 if (i % 2 == 0) else 1.0
		var px := side * rng.randf_range(68.0, 118.0)
		var pz := 390.0 - float(i) * 136.0 + rng.randf_range(-18.0, 18.0)
		tower_specs.append({"pos": Vector3(px, 128.0, pz), "h": 34.0, "yaw": -90.0 * side, "shadow": not is_mob_ds})
	# 16 outer surface deck XX-9 towers spanning the expanded curved Death Star plains
	var outer_pts: Array = [
		Vector2(-240.0, 140.0), Vector2(265.0, 40.0),
		Vector2(-340.0, -480.0), Vector2(380.0, -680.0),
		Vector2(-280.0, -1240.0), Vector2(310.0, -1480.0),
		Vector2(-680.0, 520.0), Vector2(720.0, 380.0),
		Vector2(-920.0, -240.0), Vector2(960.0, -520.0),
		Vector2(-1280.0, -1120.0), Vector2(1340.0, -1380.0),
		Vector2(-860.0, -2080.0), Vector2(910.0, -2260.0),
		Vector2(-1560.0, -2420.0), Vector2(1620.0, -2640.0),
	]
	for oi in range(outer_pts.size()):
		var op2: Vector2 = outer_pts[oi] as Vector2
		var oy_s: float = _ds_surface_y(op2.x, op2.y) + 18.0
		tower_specs.append({"pos": Vector3(op2.x, oy_s, op2.y), "h": 42.0, "yaw": 18.0 if op2.x < 0.0 else -18.0, "shadow": false})
	# 6 lower trench defense batteries (inner shelves at |x|=42, leaving central lane |x|<32 clean)
	for i in range(6):
		var side := -1.0 if (i % 2 == 0) else 1.0
		var pz := 220.0 - float(i) * 340.0
		tower_specs.append({"pos": Vector3(side * 42.0, 2.0, pz), "h": 18.0, "yaw": -90.0 * side, "shadow": false})
	for ti in range(tower_specs.size()):
		var spec: Dictionary = tower_specs[ti]
		var tw := DSTurbolaserTower.new()
		tw.name = "XX9Turbolaser_%d" % ti
		tw.position = spec["pos"] as Vector3
		tb_root.add_child(tw)
		tw.setup(_vfx, float(spec["h"]), float(spec["yaw"]), [], bool(spec["shadow"]))
		tw.neutral_observer = SquadronState.explorer_mode
		_ds_turbolasers.append(tw)

	# 6 overhead AAA Blender 5.3 skeletal cross-trench catwalk girder bridges spanning high canyon walls
	var g_zs: Array[float] = [-240.0, -580.0, -960.0, -1380.0, -1760.0, -2060.0]
	var has_truss_glb: bool = ResourceLoader.exists("res://assets/env/ds_catwalk_truss_aaa.glb")
	for gi in range(g_zs.size()):
		if has_truss_glb:
			var tr_n := ShipCatalog.instantiate_glb("res://assets/env/ds_catwalk_truss_aaa.glb", 98.0, 0.0, false)
			tr_n.name = "DeathStarCatwalkTruss_%d" % gi
			tr_n.position = Vector3(0.0, 112.0 + float(gi % 2) * 10.0, g_zs[gi])
			add_child(tr_n)
		else:
			var g_bm := BoxMesh.new()
			g_bm.size = Vector3(96.0, 5.5, 9.0)
			var gm := MeshInstance3D.new()
			gm.mesh = g_bm
			gm.material_override = trench_mat
			gm.position = Vector3(0.0, 112.0 + float(gi % 2) * 10.0, g_zs[gi])
			gm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			add_child(gm)

func _bake_scarif_bathymetry_texture() -> ImageTexture:
	if _cached_scarif_bathy_tex != null:
		return _cached_scarif_bathy_tex
	if _last_terrain_grid_n >= 32 and _last_terrain_heights.size() == _last_terrain_grid_n * _last_terrain_grid_n:
		var gn: int = _last_terrain_grid_n
		var bytes := PackedByteArray()
		bytes.resize(gn * gn)
		for idx in range(gn * gn):
			var rel_h: float = _last_terrain_heights[idx] - SCARIF_WATER_Y
			var norm_v: float = clampf((rel_h + 9.0) / 18.0, 0.0, 1.0)
			bytes[idx] = int(roundf(norm_v * 255.0))
		var img_fast := Image.create_from_data(gn, gn, false, Image.FORMAT_R8, bytes)
		_cached_scarif_bathy_tex = ImageTexture.create_from_image(img_fast)
		return _cached_scarif_bathy_tex
	var res: int = 128
	var bytes_fb := PackedByteArray()
	bytes_fb.resize(res * res)
	var half: float = SCARIF_TERRAIN_SIZE * 0.5
	for iz in range(res):
		var wz: float = SCARIF_TERRAIN_CENTER.y - half + (float(iz) / float(res - 1)) * SCARIF_TERRAIN_SIZE
		var row_off: int = iz * res
		for ix in range(res):
			var wx: float = SCARIF_TERRAIN_CENTER.x - half + (float(ix) / float(res - 1)) * SCARIF_TERRAIN_SIZE
			var rel_h: float = _sample_scarif_island_y(wx, wz) - SCARIF_WATER_Y
			var norm_v: float = clampf((rel_h + 9.0) / 18.0, 0.0, 1.0)
			bytes_fb[row_off + ix] = int(roundf(norm_v * 255.0))
	var img := Image.create_from_data(res, res, false, Image.FORMAT_R8, bytes_fb)
	_cached_scarif_bathy_tex = ImageTexture.create_from_image(img)
	return _cached_scarif_bathy_tex

func _is_clear_of_scarif_structures(wx: float, wz: float) -> bool:
	if Vector2(wx - SCARIF_CITADEL_XZ.x, wz - SCARIF_CITADEL_XZ.y).length() < 215.0:
		return false
	if Vector2(wx + 640.0, wz + 430.0).length() < 86.0:
		return false
	for pad_d in SCARIF_CARGO_PADS:
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		if absf(wx - px) < float(pad_d["pw"]) * 0.72 and absf(wz - pz) < float(pad_d["pd"]) * 0.72:
			return false
		var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
		var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
		var dv := p1 - p0
		var l2: float = maxf(1.0, dv.length_squared())
		var t: float = clampf((Vector2(wx, wz) - p0).dot(dv) / l2, 0.0, 1.0)
		if Vector2(wx, wz).distance_to(p0 + dv * t) < 34.0:
			return false
	for tp in [
		Vector2(165.0, 415.0), Vector2(-260.0, 245.0), Vector2(-580.0, -255.0),
		Vector2(420.0, -130.0), Vector2(-390.0, 475.0), Vector2(380.0, 495.0),
	]:
		if Vector2(wx, wz).distance_to(tp) < 32.0:
			return false
	# Keep AT-ACT & AT-ST patrol corridors unobstructed
	for wp_pair in [
		[Vector2(-205.0, 215.0), Vector2(-175.0, 45.0), 42.0],
		[Vector2(215.0, 195.0), Vector2(180.0, 25.0), 42.0],
		[Vector2(355.0, -180.0), Vector2(475.0, -310.0), 42.0],
		[Vector2(-95.0, 140.0), Vector2(90.0, 120.0), 22.0],
		[Vector2(110.0, 468.0), Vector2(225.0, 405.0), 22.0],
		[Vector2(-620.0, 148.0), Vector2(-505.0, 225.0), 22.0],
		[Vector2(565.0, 95.0), Vector2(685.0, 155.0), 22.0],
		[Vector2(-570.0, -390.0), Vector2(-465.0, -345.0), 22.0],
	]:
		var pa: Vector2 = wp_pair[0] as Vector2
		var pb: Vector2 = wp_pair[1] as Vector2
		var dv2 := pb - pa
		var t2: float = clampf((Vector2(wx, wz) - pa).dot(dv2) / maxf(1.0, dv2.length_squared()), 0.0, 1.0)
		if Vector2(wx, wz).distance_to(pa + dv2 * t2) < float(wp_pair[2]):
			return false
	return true

func _build_scarif_architecture() -> void:
	var is_mob: bool = CinemaFX.is_mobile_gfx()
	var arch_root := Node3D.new()
	arch_root.name = "ScarifArchitecture"
	_surface_root.add_child(arch_root)

	# 1. Central 8-Pronged Imperial Citadel Fortress Podium + 480m Citadel Tower
	if ResourceLoader.exists("res://assets/env/scarif_citadel_podium.glb"):
		var pod := ShipCatalog.instantiate_glb("res://assets/env/scarif_citadel_podium.glb", 386.0, 0.0, false)
		pod.name = "ScarifCitadelPodium"
		var pod_aabb := ShipCatalog._calc_aabb(pod)
		var pod_y := (SCARIF_WATER_Y + 7.5) - pod_aabb.size.y * 0.443 - pod_aabb.position.y
		pod.position = Vector3(SCARIF_CITADEL_XZ.x, pod_y, SCARIF_CITADEL_XZ.y)
		if is_mob:
			CinemaFX._disable_shadow_recursive(pod)
		arch_root.add_child(pod)

	var cit := ShipCatalog.instantiate_glb("res://assets/env/scarif_citadel.glb", 480.0, 24.0, false)
	cit.name = "ScarifCitadelTower"
	var cit_aabb := ShipCatalog._calc_aabb(cit)
	var cit_y := (SCARIF_WATER_Y + 18.0) - (cit_aabb.position.y if cit_aabb.size.length_squared() > 0.01 else 0.0)
	cit.position = Vector3(SCARIF_CITADEL_XZ.x, cit_y, SCARIF_CITADEL_XZ.y)
	CinemaFX._disable_shadow_recursive(cit)
	arch_root.add_child(cit)

	# 2. Four Rogue One Landing Pads, Elevated Lagoon Transit Causeways & Beach Transit Bunkers
	var has_cw := ResourceLoader.exists("res://assets/env/scarif_causeway_seg.glb")
	var has_bk := ResourceLoader.exists("res://assets/env/scarif_transit_bunker.glb")
	var has_pd := ResourceLoader.exists("res://assets/env/scarif_landing_pad.glb")
	for pad_d in SCARIF_CARGO_PADS:
		var pid: String = str(pad_d["id"])
		var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
		var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		var dv := p1 - p0
		var cw_len: float = dv.length()
		var yaw_rad: float = atan2(dv.x, dv.y)
		var yaw_deg: float = rad_to_deg(yaw_rad)

		if has_cw and cw_len > 10.0:
			var seg_cnt: int = maxi(1, int(ceilf(cw_len / 60.0)))
			var seg_len: float = cw_len / float(seg_cnt)
			var cw_grp := Node3D.new()
			cw_grp.name = "ScarifCauseway_%s" % pid
			arch_root.add_child(cw_grp)
			for si in range(seg_cnt):
				var frac: float = (float(si) + 0.5) / float(seg_cnt)
				var sp: Vector2 = p0.lerp(p1, frac)
				var seg := ShipCatalog.instantiate_glb("res://assets/env/scarif_causeway_seg.glb", 60.0, 0.0, false)
				seg.name = "ScarifCausewaySeg_%s_%d" % [pid, si]
				var seg_aabb := ShipCatalog._calc_aabb(seg)
				var seg_y := (SCARIF_WATER_Y + 5.8) - seg_aabb.size.y * 0.922 - seg_aabb.position.y
				seg.scale = Vector3(1.0, 1.0, seg_len / 60.0)
				seg.rotation.y = yaw_rad
				seg.position = Vector3(sp.x, seg_y, sp.y)
				CinemaFX._disable_shadow_recursive(seg)
				cw_grp.add_child(seg)

		if has_bk:
			var bk := ShipCatalog.instantiate_glb("res://assets/env/scarif_transit_bunker.glb", 54.0, yaw_deg, false)
			bk.name = "ScarifTransitBunker_%s" % pid
			var bk_aabb := ShipCatalog._calc_aabb(bk)
			var bky: float = (SCARIF_WATER_Y + 3.6) - bk_aabb.size.y * 0.297 - bk_aabb.position.y
			bk.position = Vector3(p1.x, bky, p1.y)
			if is_mob:
				CinemaFX._disable_shadow_recursive(bk)
			arch_root.add_child(bk)

		if has_pd:
			var pd := ShipCatalog.instantiate_glb("res://assets/env/scarif_landing_pad.glb", 92.0, yaw_deg, false)
			pd.name = "ScarifLandingPad_%s" % pid
			var pd_aabb := ShipCatalog._calc_aabb(pd)
			var pdy: float = (SCARIF_WATER_Y + 3.8) - pd_aabb.size.y * 0.3327 - pd_aabb.position.y
			pd.position = Vector3(px, pdy, pz)
			if is_mob:
				CinemaFX._disable_shadow_recursive(pd)
			arch_root.add_child(pd)

	# 3. Hero Secondary Coastal Spire (NW island) + 7 distant misty horizon spires
	if ResourceLoader.exists("res://assets/env/scarif_coastal_spire.glb"):
		var hero_sp := ShipCatalog.instantiate_glb("res://assets/env/scarif_coastal_spire.glb", 275.0, 28.0, false)
		hero_sp.name = "ScarifCoastalSpire_Hero"
		var hsp_aabb := ShipCatalog._calc_aabb(hero_sp)
		var hsy: float = maxf(SCARIF_WATER_Y + 1.5, _sample_scarif_island_y(-640.0, -430.0))
		hero_sp.position = Vector3(-640.0, hsy - hsp_aabb.size.y * 0.0649 - hsp_aabb.position.y, -430.0)
		_apply_distant_atmo_ship(hero_sp, Color(0.68, 0.87, 0.96), 0.24, 0.18, 0.95)
		CinemaFX._disable_shadow_recursive(hero_sp)
		arch_root.add_child(hero_sp)

		var dist_spires: Array = [
			[Vector2(-1280.0, -860.0), 215.0, 18.0],
			[Vector2(-1480.0, -160.0), 175.0, -32.0],
			[Vector2(-820.0, -1380.0), 190.0, 48.0],
			[Vector2(-160.0, -1680.0), 155.0, 82.0],
			[Vector2(880.0, -1420.0), 205.0, -54.0],
			[Vector2(1460.0, -740.0), 165.0, -112.0],
			[Vector2(1420.0, 480.0), 145.0, 134.0],
		]
		for si in range(dist_spires.size()):
			var dsp: Array = dist_spires[si]
			var sxz: Vector2 = dsp[0] as Vector2
			var sp := ShipCatalog.instantiate_glb("res://assets/env/scarif_coastal_spire.glb", float(dsp[1]), float(dsp[2]), false)
			sp.name = "ScarifHorizonSpire_%d" % si
			var sp_aabb := ShipCatalog._calc_aabb(sp)
			sp.position = Vector3(sxz.x, (SCARIF_WATER_Y + 0.5) - sp_aabb.size.y * 0.0649 - sp_aabb.position.y, sxz.y)
			_apply_distant_atmo_ship(sp, Color(0.68, 0.87, 0.96), 0.56, 0.42, 0.86)
			CinemaFX._disable_shadow_recursive(sp)
			arch_root.add_child(sp)

	# 4. Six Armored Shore Turret Bunkers (foreground beach spit, lagoon islets & island approaches)
	if ResourceLoader.exists("res://assets/env/scarif_shore_turret.glb"):
		var turret_specs: Array = [
			[Vector2(165.0, 415.0), -25.0],
			[Vector2(-260.0, 245.0), 14.0],
			[Vector2(-580.0, -255.0), 42.0],
			[Vector2(420.0, -130.0), -64.0],
			[Vector2(-390.0, 475.0), 12.0],
			[Vector2(380.0, 495.0), -38.0],
		]
		for ti in range(turret_specs.size()):
			var ts: Array = turret_specs[ti]
			var txz: Vector2 = ts[0] as Vector2
			var tur := ShipCatalog.instantiate_glb("res://assets/env/scarif_shore_turret.glb", 28.0, float(ts[1]), false)
			tur.name = "ScarifShoreTurret_%d" % ti
			var tur_aabb := ShipCatalog._calc_aabb(tur)
			var ty: float = maxf(SCARIF_WATER_Y + 0.2, _sample_scarif_island_y(txz.x, txz.y))
			tur.position = Vector3(txz.x, ty - tur_aabb.size.y * 0.3846 - tur_aabb.position.y, txz.y)
			CinemaFX._disable_shadow_recursive(tur)
			arch_root.add_child(tur)

	# 4b. Imperial AT-ST/A Garrison Walkers guarding the Scarif beachheads & landing causeways!
	if ResourceLoader.exists("res://assets/env/atsta_walker_aaa.glb"):
		for ast_i in range(4):
			var ast_specs: Array = [
				[Vector2(-135.0, 290.0), 16.5, 22.0],
				[Vector2(150.0, 280.0), 16.5, -26.0],
				[Vector2(-320.0, -140.0), 16.5, 58.0],
				[Vector2(340.0, -110.0), 16.5, -52.0],
			]
			var asp: Array = ast_specs[ast_i]
			var axz: Vector2 = asp[0] as Vector2
			var ast_n := _instantiate_raw_glb_scaled("res://assets/env/atsta_walker_aaa.glb", float(asp[1]), float(asp[2]), false)
			if ast_n != null:
				ast_n.name = "ScarifATSTA_%d" % ast_i
				var ay_s: float = maxf(SCARIF_WATER_Y + 0.1, _sample_scarif_island_y(axz.x, axz.y))
				ast_n.position = Vector3(axz.x, ay_s - 0.25, axz.y)
				CinemaFX._disable_shadow_recursive(ast_n)
				arch_root.add_child(ast_n)

func _spawn_scarif_walkers(surf_allies: Array[Node3D], surf_ties: Array[Node3D]) -> void:
	var p_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var tgt_pool: Array[Node3D] = surf_allies if p_fac != "empire" else surf_ties
	var shield_cb := func() -> bool: return not _planetary_shield_broken
	var ground_cb := Callable(self, "_sample_scarif_island_y")

	var atact_routes: Array = [
		["AT-ACT Reef Cargo 1", [Vector3(-205.0, 0.0, 215.0), Vector3(-175.0, 0.0, 45.0)], 162.0],
		["AT-ACT Reef Cargo 2", [Vector3(215.0, 0.0, 195.0), Vector3(180.0, 0.0, 25.0)], -164.0],
		["AT-ACT Citadel Guard 3", [Vector3(355.0, 0.0, -180.0), Vector3(475.0, 0.0, -310.0)], 135.0],
	]
	for i in range(atact_routes.size()):
		var ar: Array = atact_routes[i]
		var w := SCARIF_WALKER_SCR.new() as Node3D
		var wps: Array[Vector3] = []
		for pt in (ar[1] as Array):
			wps.append(pt as Vector3)
		_surface_root.add_child(w)
		w.call("setup", "atact", str(ar[0]), "empire", wps, deg_to_rad(float(ar[2])), i, _vfx, ground_cb, SCARIF_WATER_Y, shield_cb, tgt_pool, _player, SquadronState.explorer_mode)
		var b_aim_dir := Vector3(sin(deg_to_rad(float(ar[2]))), 0.0, cos(deg_to_rad(float(ar[2])))).normalized()
		var b_tgt_xz := (wps[0] as Vector3) + b_aim_dir * 420.0
		w.call("set_ground_bombard_target", Vector3(b_tgt_xz.x, maxf(SCARIF_WATER_Y + 2.0, _sample_scarif_island_y(b_tgt_xz.x, b_tgt_xz.z)) + 4.0, b_tgt_xz.z))
		w.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		_vfx.register_target(w)
		_scarif_walkers.append(w)
		if p_fac != "empire":
			_enemy_units.append(w)
			_radar_contacts.append({"node": w, "team": "enemy"})
		else:
			_ally_units.append(w)
			_radar_contacts.append({"node": w, "team": "ally"})

	var atst_routes: Array = [
		["AT-ST Beach Scout 1", [Vector3(-95.0, 0.0, 140.0), Vector3(90.0, 0.0, 120.0)], 95.0],
		["AT-ST Beach Scout 2", [Vector3(110.0, 0.0, 468.0), Vector3(225.0, 0.0, 405.0)], 120.0],
		["AT-ST Beach Scout 3", [Vector3(-620.0, 0.0, 148.0), Vector3(-505.0, 0.0, 225.0)], 56.0],
		["AT-ST Beach Scout 4", [Vector3(565.0, 0.0, 95.0), Vector3(685.0, 0.0, 155.0)], 64.0],
		["AT-ST Citadel Scout 5", [Vector3(-570.0, 0.0, -390.0), Vector3(-465.0, 0.0, -345.0)], 68.0],
	]
	for i in range(atst_routes.size()):
		var sr: Array = atst_routes[i]
		var sw := SCARIF_WALKER_SCR.new() as Node3D
		var swps: Array[Vector3] = []
		for pt in (sr[1] as Array):
			swps.append(pt as Vector3)
		_surface_root.add_child(sw)
		sw.call("setup", "atst", str(sr[0]), "empire", swps, deg_to_rad(float(sr[2])), i + 10, _vfx, ground_cb, SCARIF_WATER_Y, shield_cb, tgt_pool, _player, SquadronState.explorer_mode)
		sw.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		_vfx.register_target(sw)
		_scarif_walkers.append(sw)
		if p_fac != "empire":
			_enemy_units.append(sw)
			_radar_contacts.append({"node": sw, "team": "enemy"})
		else:
			_ally_units.append(sw)
			_radar_contacts.append({"node": sw, "team": "ally"})

func _build_scarif_tropical_foliage() -> void:
	# AAA Blender 5.3 feathery serrated 3D arching coconut palm groves + tropical fern understory (v0.23.3).
	var is_mob: bool = CinemaFX.is_mobile_gfx()
	var rng := RandomNumberGenerator.new()
	rng.seed = 201612

	var grove_mesh: Mesh = null
	if ResourceLoader.exists("res://assets/env/scarif_palm_cluster.glb"):
		var p_scn := ResourceLoader.load("res://assets/env/scarif_palm_cluster.glb") as PackedScene
		if p_scn != null:
			var p_inst := p_scn.instantiate() as Node3D
			if p_inst != null:
				grove_mesh = ExtendedTheaters._bake_scene_to_array_mesh(p_inst)
				p_inst.queue_free()

	if grove_mesh != null and grove_mesh.get_surface_count() > 0:
		var gxfs: Array[Transform3D] = []
		var groves_per_rib: int = 12 if is_mob else 26
		for r in SCARIF_RIBBONS:
			var ax: float = float(r[0]); var az: float = float(r[1])
			var abx: float = float(r[2]) - ax; var abz: float = float(r[3]) - az
			var hw: float = float(r[4])
			var seg_l: float = maxf(1.0, sqrt(abx * abx + abz * abz))
			var nx: float = -abz / seg_l; var nz: float = abx / seg_l
			for k in range(groves_per_rib):
				var u: float = (float(k) + rng.randf_range(0.12, 0.88)) / float(groves_per_rib)
				var perp: float = (rng.randf() - 0.5) * 2.0 * hw * 1.04
				var wx: float = ax + abx * u + nx * perp + rng.randf_range(-14.0, 14.0)
				var wz: float = az + abz * u + nz * perp + rng.randf_range(-14.0, 14.0)
				if not _is_clear_of_scarif_structures(wx, wz):
					continue
				var wy: float = _sample_scarif_island_y(wx, wz)
				if wy < SCARIF_WATER_Y + 1.85:
					continue
				var sc_h: float = rng.randf_range(1.15, 1.85)
				var sc_w: float = sc_h * rng.randf_range(0.92, 1.14)
				var b := Basis().rotated(Vector3.UP, rng.randf() * TAU).rotated(Vector3.RIGHT, rng.randf_range(-0.05, 0.05)).scaled(Vector3(sc_w, sc_h, sc_w))
				gxfs.append(Transform3D(b, Vector3(wx, wy - 0.35, wz)))
		if gxfs.size() > 0:
			var g_mm := MultiMesh.new()
			g_mm.transform_format = MultiMesh.TRANSFORM_3D
			g_mm.mesh = grove_mesh
			g_mm.instance_count = gxfs.size()
			for i in range(gxfs.size()):
				g_mm.set_instance_transform(i, gxfs[i])
			var gmmi := MultiMeshInstance3D.new()
			gmmi.name = "ScarifPalmGrovesAAA"
			gmmi.multimesh = g_mm
			gmmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			gmmi.custom_aabb = AABB(Vector3(-2600.0, -250.0, -2600.0), Vector3(5200.0, 420.0, 5200.0))
			_surface_root.add_child(gmmi)
			return

	# Procedural fallback only if AAA GLB is missing
	# 1. Gracefully curved tapering ringed trunk (height 12.2m, base at Y=0.0)
	var trunk_st := SurfaceTool.new()
	trunk_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var t_segs: int = 8
	var t_rings: int = 8
	for ri in range(t_rings - 1):
		var t0: float = float(ri) / float(t_rings - 1)
		var t1: float = float(ri + 1) / float(t_rings - 1)
		var y0: float = t0 * 12.2
		var y1: float = t1 * 12.2
		var r0: float = lerpf(0.62, 0.26, t0) * (1.0 + sin(y0 * 5.2) * 0.06)
		var r1: float = lerpf(0.62, 0.26, t1) * (1.0 + sin(y1 * 5.2) * 0.06)
		var x0: float = t0 * t0 * 1.45
		var x1: float = t1 * t1 * 1.45
		for si in range(t_segs):
			var a0: float = float(si) * TAU / float(t_segs)
			var a1: float = float(si + 1) * TAU / float(t_segs)
			var v00 := Vector3(x0 + cos(a0) * r0, y0, sin(a0) * r0)
			var v10 := Vector3(x0 + cos(a1) * r0, y0, sin(a1) * r0)
			var v01 := Vector3(x1 + cos(a0) * r1, y1, sin(a0) * r1)
			var v11 := Vector3(x1 + cos(a1) * r1, y1, sin(a1) * r1)
			trunk_st.add_vertex(v00); trunk_st.add_vertex(v10); trunk_st.add_vertex(v11)
			trunk_st.add_vertex(v00); trunk_st.add_vertex(v11); trunk_st.add_vertex(v01)
	trunk_st.generate_normals()
	var trunk_m: ArrayMesh = trunk_st.commit()

	# 2. 9 Arching V-folded pinnate palm fronds radiating from crown tip (1.45, 12.1, 0)
	var frond_st := SurfaceTool.new()
	frond_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs_along: int = 6
	for fi in range(9):
		var tier: int = 0 if fi < 5 else 1
		var cnt_t: float = 5.0 if tier == 0 else 4.0
		var azim: float = (float(fi if tier == 0 else fi - 5) / cnt_t) * TAU + float(tier) * 0.42
		var f_len: float = 6.2 if tier == 0 else 4.9
		var rise: float = 0.34 if tier == 0 else 0.68
		var droop: float = 2.75 if tier == 0 else 1.70
		var ca: float = cos(azim); var sa: float = sin(azim)
		var px: float = -sa; var pz: float = ca
		for si in range(segs_along):
			var u0: float = float(si) / float(segs_along)
			var u1: float = float(si + 1) / float(segs_along)
			var r0: float = u0 * f_len; var r1: float = u1 * f_len
			var y0: float = 12.1 + r0 * rise - u0 * u0 * droop
			var y1: float = 12.1 + r1 * rise - u1 * u1 * droop
			var cx0: float = 1.45 + ca * r0; var cz0: float = sa * r0
			var cx1: float = 1.45 + ca * r1; var cz1: float = sa * r1
			var hw0: float = sin(pow(maxf(0.001, u0), 0.65) * PI) * (1.02 if tier == 0 else 0.82) + 0.05
			var hw1: float = sin(pow(maxf(0.001, u1), 0.65) * PI) * (1.02 if tier == 0 else 0.82) + 0.05
			var vd0: float = hw0 * 0.34; var vd1: float = hw1 * 0.34
			var l0 := Vector3(cx0 - px * hw0, y0 - vd0, cz0 - pz * hw0)
			var m0 := Vector3(cx0, y0 + 0.06, cz0)
			var rg0 := Vector3(cx0 + px * hw0, y0 - vd0, cz0 + pz * hw0)
			var l1 := Vector3(cx1 - px * hw1, y1 - vd1, cz1 - pz * hw1)
			var m1 := Vector3(cx1, y1 + 0.06, cz1)
			var rg1 := Vector3(cx1 + px * hw1, y1 - vd1, cz1 + pz * hw1)
			frond_st.add_vertex(l0); frond_st.add_vertex(m0); frond_st.add_vertex(l1)
			frond_st.add_vertex(m0); frond_st.add_vertex(m1); frond_st.add_vertex(l1)
			frond_st.add_vertex(m0); frond_st.add_vertex(rg0); frond_st.add_vertex(m1)
			frond_st.add_vertex(rg0); frond_st.add_vertex(rg1); frond_st.add_vertex(m1)
	frond_st.generate_normals()
	var crown_m: ArrayMesh = frond_st.commit()

	# 3. Organic lobed jungle undergrowth cluster
	var bush_st := SurfaceTool.new()
	var sph := SphereMesh.new()
	sph.radius = 1.0; sph.height = 1.4; sph.radial_segments = 10; sph.rings = 6
	var mdt := MeshDataTool.new()
	var sm_arr := ArrayMesh.new()
	sm_arr.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, sph.get_mesh_arrays())
	mdt.create_from_surface(sm_arr, 0)
	for vi in range(mdt.get_vertex_count()):
		var v := mdt.get_vertex(vi)
		var lobe: float = 0.78 + 0.24 * sin(v.x * 4.3 + v.z * 3.7) + 0.16 * cos(v.y * 5.1 - v.x * 3.2)
		mdt.set_vertex(vi, Vector3(v.x * lobe, maxf(-0.22, v.y * lobe * 0.78), v.z * lobe))
	var bush_m := ArrayMesh.new()
	mdt.commit_to_surface(bush_m)
	var b_st := SurfaceTool.new(); b_st.create_from(bush_m, 0); b_st.generate_normals()
	bush_m = b_st.commit()

	var trunk_mat := StandardMaterial3D.new()
	trunk_mat.albedo_color = Color(0.38, 0.30, 0.22)
	trunk_mat.roughness = 0.90
	var leaf_mat := StandardMaterial3D.new()
	leaf_mat.vertex_color_use_as_albedo = true
	leaf_mat.albedo_color = Color(1.0, 1.0, 1.0)
	leaf_mat.roughness = 0.78
	leaf_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var bush_mat := StandardMaterial3D.new()
	bush_mat.vertex_color_use_as_albedo = true
	bush_mat.albedo_color = Color(1.0, 1.0, 1.0)
	bush_mat.roughness = 0.90

	var xfs: Array[Transform3D] = []
	var leaf_cols: Array[Color] = []
	var bush_xfs: Array[Transform3D] = []
	var bush_cols: Array[Color] = []
	var palms_per_rib: int = 44 if is_mob else 76
	for r in SCARIF_RIBBONS:
		var ax: float = float(r[0]); var az: float = float(r[1])
		var abx: float = float(r[2]) - ax; var abz: float = float(r[3]) - az
		var hw: float = float(r[4])
		var seg_l: float = maxf(1.0, sqrt(abx * abx + abz * abz))
		var nx: float = -abz / seg_l; var nz: float = abx / seg_l
		for k in range(palms_per_rib):
			var u: float = rng.randf()
			var perp: float = (rng.randf() - 0.5) * 2.0 * hw * 1.12
			var wx: float = ax + abx * u + nx * perp + rng.randf_range(-16.0, 16.0)
			var wz: float = az + abz * u + nz * perp + rng.randf_range(-16.0, 16.0)
			if not _is_clear_of_scarif_structures(wx, wz):
				continue
			var wy: float = _sample_scarif_island_y(wx, wz)
			if wy < SCARIF_WATER_Y + 2.0:
				continue
			var sc: float = rng.randf_range(1.25, 2.25)
			var b := Basis().rotated(Vector3.UP, rng.randf() * TAU).rotated(Vector3.RIGHT, rng.randf_range(0.04, 0.16)).scaled(Vector3.ONE * sc)
			xfs.append(Transform3D(b, Vector3(wx, wy - 0.35, wz)))
			leaf_cols.append(Color(rng.randf_range(0.08, 0.14), rng.randf_range(0.22, 0.34), rng.randf_range(0.06, 0.11)))
			if wy > SCARIF_WATER_Y + 2.4 and k % 2 == 0:
				var bx: float = wx + rng.randf_range(-10.0, 10.0)
				var bz: float = wz + rng.randf_range(-10.0, 10.0)
				if _is_clear_of_scarif_structures(bx, bz):
					var by: float = _sample_scarif_island_y(bx, bz)
					if by > SCARIF_WATER_Y + 2.1:
						var bsx: float = rng.randf_range(8.5, 16.0)
						var bsy: float = rng.randf_range(5.2, 10.2)
						bush_xfs.append(Transform3D(Basis().rotated(Vector3.UP, rng.randf() * TAU).scaled(Vector3(bsx, bsy, bsx)), Vector3(bx, by + 0.4, bz)))
						bush_cols.append(Color(rng.randf_range(0.05, 0.10), rng.randf_range(0.14, 0.23), rng.randf_range(0.04, 0.08)))

	if xfs.size() > 0:
		var t_mm := MultiMesh.new(); t_mm.transform_format = MultiMesh.TRANSFORM_3D; t_mm.mesh = trunk_m; t_mm.instance_count = xfs.size()
		var c_mm := MultiMesh.new(); c_mm.transform_format = MultiMesh.TRANSFORM_3D; c_mm.use_colors = true; c_mm.mesh = crown_m; c_mm.instance_count = xfs.size()
		for i in range(xfs.size()):
			t_mm.set_instance_transform(i, xfs[i])
			c_mm.set_instance_transform(i, xfs[i])
			c_mm.set_instance_color(i, leaf_cols[i])
		var tmmi := MultiMeshInstance3D.new(); tmmi.name = "ScarifPalmTrunks"; tmmi.multimesh = t_mm; tmmi.material_override = trunk_mat; tmmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; tmmi.custom_aabb = AABB(Vector3(-2400, -250, -2400), Vector3(4800, 400, 4800)); _surface_root.add_child(tmmi)
		var cmmi := MultiMeshInstance3D.new(); cmmi.name = "ScarifPalmFoliage"; cmmi.multimesh = c_mm; cmmi.material_override = leaf_mat; cmmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; cmmi.custom_aabb = AABB(Vector3(-2400, -250, -2400), Vector3(4800, 400, 4800)); _surface_root.add_child(cmmi)

	if bush_xfs.size() > 0:
		var b_mm := MultiMesh.new(); b_mm.transform_format = MultiMesh.TRANSFORM_3D; b_mm.use_colors = true; b_mm.mesh = bush_m; b_mm.instance_count = bush_xfs.size()
		for i in range(bush_xfs.size()):
			b_mm.set_instance_transform(i, bush_xfs[i])
			b_mm.set_instance_color(i, bush_cols[i])
		var bmmi := MultiMeshInstance3D.new(); bmmi.name = "ScarifJungleFoliage"; bmmi.multimesh = b_mm; bmmi.material_override = bush_mat; bmmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF; bmmi.custom_aabb = AABB(Vector3(-2400, -250, -2400), Vector3(4800, 400, 4800)); _surface_root.add_child(bmmi)

func _fbm_warp(wx: float, wz: float) -> float:
	return (CinemaFX._fbm(wx * 0.0012, wz * 0.0012) - 0.5) * 420.0

func _tint_hull_materials(node: Node, tint: Color, rough_override: float = -1.0, metal_override: float = -1.0) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					var mlow := sm.resource_name.to_lower()
					if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED or ("glow" in mlow) or ("window" in mlow) or ("light" in mlow) or ("engine" in mlow):
						continue
					sm.albedo_color = Color(
						sm.albedo_color.r * tint.r,
						sm.albedo_color.g * tint.g,
						sm.albedo_color.b * tint.b,
						sm.albedo_color.a
					)
					if rough_override >= 0.0:
						sm.roughness = rough_override
					if metal_override >= 0.0:
						sm.metallic = metal_override
					mi.set_surface_override_material(s, sm)
	for ch in node.get_children():
		_tint_hull_materials(ch, tint, rough_override, metal_override)

func _apply_mat_override_recursive(node: Node, mat: Material) -> void:
	if node is MeshInstance3D:
		(node as MeshInstance3D).material_override = mat
	for ch in node.get_children():
		_apply_mat_override_recursive(ch, mat)

func _polish_endor_ds2_materials(node: Node) -> void:
	var super_mi: MeshInstance3D = null
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			var nlow: String = mi.name.to_lower()
			if mi.mesh != null:
				if "superstructure" in nlow and super_mi == null:
					super_mi = mi
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						var mlow: String = sm.resource_name.to_lower()
						var changed: bool = false
						if mlow == "mat_ds2_armor" or ("ds2_armor" in mlow) or (nlow == "ds2_armor"):
							sm.albedo_color = Color(
								sm.albedo_color.r * 0.85,
								sm.albedo_color.g * 0.85,
								sm.albedo_color.b * 0.85,
								sm.albedo_color.a
							)
							if sm.emission_enabled:
								sm.emission_energy_multiplier *= 1.25
							changed = true
						elif nlow == "ds2_lightswarm" or ("lightswarm" in mlow):
							sm.emission_enabled = true
							sm.emission = Color(1.0, 0.72, 0.28)
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.40, 6.44)
							changed = true
						elif mlow == "mat_ds2_superstructure" or ("superstructure" in nlow) or nlow == "ds2_innercore" or nlow == "ds2_skeleton":
							if sm.emission_enabled:
								sm.emission = sm.emission.lerp(Color(1.0, 0.62, 0.20), 0.35)
								sm.emission_energy_multiplier *= 1.40
							else:
								sm.emission_enabled = true
								sm.emission = Color(1.0, 0.56, 0.18)
								if sm.albedo_texture != null:
									sm.emission_texture = sm.albedo_texture
									sm.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
								sm.emission_energy_multiplier = 0.44
							changed = true
						if changed:
							mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stack.append(ch)
	if super_mi != null and super_mi.mesh != null:
		# Subtle warm amber reactor construction glow deep inside the unbuilt hemisphere (inherits GLB scale)
		var super_aabb: AABB = super_mi.mesh.get_aabb()
		var core_r: float = maxf(0.01, super_aabb.size.length() * 0.14)
		var core_mi := MeshInstance3D.new()
		core_mi.name = "DS2ReactorInteriorGlow"
		var rsm := SphereMesh.new()
		rsm.radius = core_r
		rsm.height = core_r * 2.0
		rsm.radial_segments = 24
		rsm.rings = 14
		core_mi.mesh = rsm
		var rmat := StandardMaterial3D.new()
		rmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		rmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		rmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		rmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		rmat.albedo_color = Color(1.0, 0.62, 0.20, 0.22)
		rmat.emission_enabled = true
		rmat.emission = Color(1.0, 0.54, 0.14)
		rmat.emission_energy_multiplier = 1.85
		core_mi.material_override = rmat
		core_mi.position = super_aabb.get_center()
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		super_mi.add_child(core_mi)

func _polish_cloud_city_materials(node: Node) -> void:
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						var mlow: String = sm.resource_name.to_lower()
						var changed: bool = false
						if "ivory" in mlow:
							sm.roughness = 0.36
							sm.metallic = 0.22
							changed = true
						elif "underhull" in mlow:
							sm.albedo_color = Color(sm.albedo_color.r * 0.80, sm.albedo_color.g * 0.80, sm.albedo_color.b * 0.84, sm.albedo_color.a)
							sm.roughness = 0.56
							changed = true
						elif "window" in mlow:
							sm.emission_enabled = true
							sm.emission = Color(1.0, 0.92, 0.72)
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.45, 3.4)
							changed = true
						elif "amberbeacon" in mlow or "beacon" in mlow:
							sm.emission_enabled = true
							sm.emission = Color(1.0, 0.66, 0.22)
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.50, 4.4)
							changed = true
						elif "tibanna" in mlow:
							sm.emission_enabled = true
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.35, 3.0)
							changed = true
						if changed:
							mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stack.append(ch)

func _polish_tipoca_city_lights(city: Node3D, city_ext: float) -> void:
	var stack: Array[Node] = [city]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						var mlow: String = sm.resource_name.to_lower()
						if "windowribbon" in mlow or "window" in mlow:
							sm.emission_enabled = true
							sm.emission = Color(1.0, 0.96, 0.86)
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.60, 5.4)
							mi.set_surface_override_material(s, sm)
						elif "cyanbeacon" in mlow or "beacon" in mlow:
							sm.emission_enabled = true
							sm.emission = Color(0.42, 0.94, 1.0)
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier * 1.45, 6.8)
							mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stack.append(ch)
	# Warm-white + cool-cyan interior dome lights anchoring Tipoca City through storm rain
	var warm_l := OmniLight3D.new()
	warm_l.light_color = Color(1.0, 0.94, 0.82)
	warm_l.light_energy = 8.5
	warm_l.omni_range = city_ext * 0.72
	warm_l.light_volumetric_fog_energy = 0.0
	warm_l.shadow_enabled = false
	warm_l.position = Vector3(0.0, city_ext * 0.08, 0.0)
	city.add_child(warm_l)

	var cyan_l := OmniLight3D.new()
	cyan_l.light_color = Color(0.42, 0.92, 1.0)
	cyan_l.light_energy = 7.2
	cyan_l.omni_range = city_ext * 0.62
	cyan_l.light_volumetric_fog_energy = 0.0
	cyan_l.shadow_enabled = false
	cyan_l.position = Vector3(0.0, city_ext * 0.24, 0.0)
	city.add_child(cyan_l)

func _polish_tibanna_mine_materials(node: Node) -> void:
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if sm.normal_enabled:
							sm.normal_scale = maxf(sm.normal_scale, 0.95)
						var mlow: String = sm.resource_name.to_lower()
						if "windows" in mlow:
							sm.emission_enabled = true
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 3.2)
						elif "beacon" in mlow:
							sm.emission_enabled = true
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 4.6)
						elif "intake" in mlow:
							sm.emission_enabled = true
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 2.4)
						else:
							# Battlefront Bespin film-ref dark weathered gunmetal steel (not candy-orange plastic)
							var al: Color = sm.albedo_color
							var luma: float = al.r * 0.299 + al.g * 0.587 + al.b * 0.114
							sm.albedo_color = Color(
								clampf(lerpf(luma, al.r, 0.22) * 0.34, 0.10, 0.36),
								clampf(lerpf(luma, al.g, 0.22) * 0.32, 0.10, 0.35),
								clampf(lerpf(luma, al.b, 0.22) * 0.33, 0.11, 0.38),
								al.a
							)
							sm.metallic = clampf(maxf(sm.metallic, 0.56), 0.50, 0.78)
							sm.roughness = clampf(maxf(sm.roughness, 0.54), 0.48, 0.80)
							sm.metallic_specular = 0.42
						mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stack.append(ch)

func _make_tibanna_gas_mine(diameter: float, rot_y_deg: float = 0.0) -> Node3D:
	var root := Node3D.new()
	root.name = "TibannaGasMine"
	var glb_path := "res://assets/env/tibanna_gas_mine.glb"
	if not ResourceLoader.exists(glb_path):
		return _make_cloud_platform(diameter * 0.5, diameter * 2.2, Color(0.90, 0.74, 0.58), false)
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		return root
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return root
	# Authored in Blender at exact 100.0 diameter with main tank deck seated at Y = 0.0
	var sc: float = maxf(0.1, diameter / 100.0)
	inst.scale = Vector3.ONE * sc
	root.add_child(inst)
	if absf(rot_y_deg) > 0.001:
		root.rotation_degrees.y = rot_y_deg
	_polish_tibanna_mine_materials(root)
	CinemaFX._disable_shadow_recursive(root)
	return root

func _spawn_skybox_cloud_city(parent: Node3D, pos: Vector3, diameter: float, _stem_h: float, atmo_col: Color, haze_strength: float, desat: float, brightness_mul: float) -> Node3D:
	var cc_path: String = "res://assets/env/cloud_city_aaa.glb" if ResourceLoader.exists("res://assets/env/cloud_city_aaa.glb") else "res://assets/env/cloud_city.glb"
	if parent == null or not ResourceLoader.exists(cc_path):
		return null
	var sky_city := Node3D.new()
	sky_city.name = "SkyboxCloudCity"
	sky_city.position = pos
	parent.add_child(sky_city)
	var city_mdl: Node3D = ShipCatalog.instantiate_glb(cc_path, diameter, 18.0, false)
	city_mdl.name = "SkyboxCloudCityDisc"
	sky_city.add_child(city_mdl)
	_apply_distant_atmo_ship(sky_city, atmo_col, haze_strength, desat, brightness_mul)
	CinemaFX._disable_shadow_recursive(sky_city)
	return sky_city

func _make_cloud_platform(radius: float, _stem_h: float, tint: Color, is_hero: bool = true) -> Node3D:
	var use_aaa_cc: bool = is_hero and ResourceLoader.exists("res://assets/env/cloud_city_aaa.glb")
	var glb_path := "res://assets/env/cloud_city_aaa.glb" if use_aaa_cc else ("res://assets/env/cloud_city.glb" if is_hero else "res://assets/env/bespin_platform.glb")
	var extent_val := radius * 2.55 if use_aaa_cc else (radius * 2.15 if is_hero else radius * 2.35)
	var node := ShipCatalog.instantiate_glb(glb_path, extent_val, 22.0 if is_hero else 48.0, false)
	if not use_aaa_cc:
		_tint_hull_materials(node, tint)
		_polish_cloud_city_materials(node)
	if is_hero:
		# AAA Cloud City GLB includes sculpted Art-Deco promenade, Platform 327, ribbed reactor column & weather-vane spire (ZERO primitive GDScript patches!)
		node.position.y -= radius * (0.04 if use_aaa_cc else 0.18)
		var cc_light := OmniLight3D.new()
		cc_light.light_color = Color(1.0, 0.82, 0.52)
		cc_light.light_energy = 12.0
		cc_light.omni_range = radius * 1.65
		cc_light.light_volumetric_fog_energy = 0.0
		cc_light.shadow_enabled = false
		cc_light.position = Vector3(0.0, radius * 0.22, radius * 0.45)
		node.add_child(cc_light)
	return node

func _on_devastator_spawn_tie_droid(spawn_pos: Vector3, heading_dir: Vector3) -> void:
	if _paused or _round_over or _surface_root == null or not is_instance_valid(_surface_root):
		return
	var emp_alive: int = 0
	for b in _all_bots:
		if is_instance_valid(b) and b.alive and b.faction == "empire":
			emp_alive += 1
	if emp_alive >= 8:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var bot := AiSquadronShip.new()
	_surface_root.add_child(bot)
	bot.callsign = "TIE/D-%d" % (_bot_spawn_seq + 1)
	_bot_spawn_seq += 1
	bot.neutral_observer = SquadronState.explorer_mode and not _engaged
	bot._player_target = _player
	bot.set_floor_limit(_min_floor_y)
	bot.set_crash_fx(_crash_fx, false, -175.0, true)
	bot.setup("tie_droid", "empire", spawn_pos + heading_dir * 60.0, randf_range(160.0, 320.0), randf_range(0.0, TAU), _vfx)
	bot.global_position = spawn_pos
	bot.destroyed.connect(_on_ai_destroyed)
	bot.set_enemy_pool(_enemy_units if bot.faction == player_fac else _ally_units)
	_all_bots.append(bot)
	if player_fac != "empire":
		_enemy_units.append(bot)
		_radar_contacts.append({"node": bot, "team": "enemy"})
	else:
		_ally_units.append(bot)
		_radar_contacts.append({"node": bot, "team": "ally"})
	if _vfx != null:
		_vfx.register_target(bot)

func _build_mon_cala_world() -> void:
	# Battle of Calamari: Sunlit Turquoise Ocean + Floating Coral Cities + 3 World Devastators + V-Wings vs TIE/D Droids!
	var mc_prof := CinemaFX.get_theater_profile("mon_cala")
	var mc_sun: Vector3 = (mc_prof.get("sun_dir", Vector3(-0.34, 0.36, -0.87)) as Vector3).normalized()
	var mc_haze: Color = mc_prof.get("fog_col", Color(0.64, 0.86, 0.96))

	_water_lightning = WATER_LIGHTNING_SCR.new()
	_surface_root.add_child(_water_lightning)
	_water_lightning.call("setup_ocean", _surface_root, "mon_cala", -175.0, mc_sun, mc_haze)

	# High-orbit New Republic vs Imperial Remnant capital battle in maritime skybox
	_surface_root.add_child(CinemaFX.build_skybox_battle("mon_cala", "gcw", mc_sun, mc_haze))

	# Proposal B + D: Vast sunlit 3-altitude maritime cumulus sky spanning huge Mon Cala ocean arena
	var mc_clouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(1.0, 0.99, 0.96),
		"mid": Color(0.82, 0.91, 0.98),
		"shadow": Color(0.42, 0.56, 0.72),
		"sun_tint": Color(1.0, 0.94, 0.82),
		"haze": mc_haze,
		"sun_dir": mc_sun,
		"box_center": Vector3(0.0, 560.0, -900.0),
		"box_size": Vector3(22000.0, 860.0, 22000.0),
		"opacity": 0.84,
		"coverage": 0.58,
		"density_mult": 0.014,
		"storm_darkening": 0.06,
		"layered_sky_strength": 1.0,
		"godray_strength": 0.52,
		"tunnel_arch_strength": 0.60,
		"arch_a_pos": Vector3(-860.0, 250.0, -340.0),
		"arch_b_pos": Vector3(880.0, 285.0, -860.0),
		"hero_clear_pos": Vector3(0.0, 60.0, -980.0),
		"hero_clear_radius": 720.0,
		"hero_clear_strength": 0.76,
	}, 94)
	_surface_root.add_child(mc_clouds)

	# 16 Widely Scattered Pearlescent White Mon Calamari Coral-Palace Bio-Cities across the vast multi-km ocean!
	if ResourceLoader.exists("res://assets/env/mon_cala_coral_city.glb"):
		var coral_specs: Array = [
			["MonCalaPalace_WestHarbor", Vector3(-1180.0, -175.0, -360.0), 1.15, 24.0, true],
			["MonCalaPalace_EastReef", Vector3(1240.0, -175.0, -480.0), 1.05, -38.0, true],
			["MonCalaPalace_SouthAtoll", Vector3(-620.0, -175.0, 1480.0), 1.25, 62.0, false],
			["MonCalaPalace_SouthEastSpire", Vector3(1560.0, -175.0, 1180.0), 0.95, -18.0, false],
			["MonCalaPalace_FarWestLagoon", Vector3(-2680.0, -175.0, -1120.0), 1.48, 84.0, false],
			["MonCalaPalace_FarEastLagoon", Vector3(2820.0, -175.0, -1340.0), 1.38, -72.0, false],
			["MonCalaPalace_NorthRoyalCitadel", Vector3(-180.0, -175.0, -2950.0), 1.85, 14.0, false],
			["MonCalaPalace_NorthWestArch", Vector3(-2340.0, -175.0, -2780.0), 1.32, 118.0, false],
			["MonCalaPalace_NorthEastArch", Vector3(2460.0, -175.0, -2640.0), 1.28, -112.0, false],
			["MonCalaPalace_DeepSouthTrench", Vector3(480.0, -175.0, 2920.0), 1.42, 152.0, false],
			["MonCalaPalace_SouthWestIsle", Vector3(-2420.0, -175.0, 2080.0), 1.18, -144.0, false],
			["MonCalaPalace_OuterWestHorizon", Vector3(-4350.0, -175.0, -480.0), 1.62, 42.0, false],
			["MonCalaPalace_OuterEastHorizon", Vector3(4520.0, -175.0, 420.0), 1.54, -56.0, false],
			["MonCalaPalace_OuterNorthSpire", Vector3(1680.0, -175.0, -4650.0), 1.72, 168.0, false],
			["MonCalaPalace_OuterNorthWest", Vector3(-3480.0, -175.0, -4280.0), 1.46, -128.0, false],
			["MonCalaPalace_OuterSouthEast", Vector3(3680.0, -175.0, 3420.0), 1.35, 96.0, false],
		]
		var mc_city_scn := ResourceLoader.load("res://assets/env/mon_cala_coral_city.glb") as PackedScene
		if mc_city_scn != null:
			for csi in range(coral_specs.size()):
				var csp: Array = coral_specs[csi]
				var city_inst := mc_city_scn.instantiate() as Node3D
				if city_inst == null:
					continue
				city_inst.name = str(csp[0])
				city_inst.position = csp[1] as Vector3
				city_inst.scale = Vector3.ONE * float(csp[2])
				city_inst.rotation_degrees = Vector3(0.0, float(csp[3]), 0.0)
				_apply_aniso_recursive_battle(city_inst)
				_tint_hull_materials(city_inst, Color(0.95, 0.96, 0.98), 0.44, 0.16)
				CinemaFX._disable_shadow_recursive(city_inst)
				_surface_root.add_child(city_inst)
				if bool(csp[4]):
					CollisionBaker.attach_mesh_colliders(city_inst, 2, false, 3.5)
					var h_lt := OmniLight3D.new()
					h_lt.light_color = Color(0.32, 0.90, 1.0)
					h_lt.light_energy = 26.0
					h_lt.omni_range = 520.0
					h_lt.light_volumetric_fog_energy = 0.0
					h_lt.shadow_enabled = false
					h_lt.position = (csp[1] as Vector3) + Vector3(0.0, 62.0 * float(csp[2]), 0.0)
					_surface_root.add_child(h_lt)

	var p_fac_mc: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	_calamari_battle = WORLD_DEVASTATOR_BATTLE_SCR.new()
	_surface_root.add_child(_calamari_battle)
	_calamari_battle.connect("notice_requested", func(msg: String, col: Color, dur: float):
		if _hud != null:
			_hud.show_notice(msg, col, dur)
	)
	_calamari_battle.connect("ticket_delta_requested", func(team_d: String, d_val: int):
		_apply_objective_ticket_delta(team_d, abs(d_val))
	)
	_calamari_battle.connect("spawn_tie_droid_requested", _on_devastator_spawn_tie_droid)
	_calamari_battle.call(
		"setup",
		_surface_root,
		_vfx,
		_player,
		_ally_units,
		_enemy_units,
		_extra_subsystems,
		_radar_contacts,
		p_fac_mc,
		SquadronState.explorer_mode
	)

	# Hero New Republic V-Wing Airspeeder wingmen escorting the approach toward Silencer-7
	_add_hero_wingman("vwing_airspeeder", Vector3(44.0, 38.0, 360.0), Vector3(-5.0, -12.0, 16.0), 1.0, _surface_root)
	_add_hero_wingman("vwing_airspeeder", Vector3(-46.0, 34.0, 345.0), Vector3(-4.0, 11.0, -14.0), 1.0, _surface_root)

	# Orbital World (Seamless Ocean-to-Orbit New Republic MC80 vs Imperial Remnant Star Destroyer!)
	var mc_home := SquadronCapital.new()
	mc_home.defer_collision_bake = _arriving_live
	mc_home.position = Vector3(-1080.0, 1740.0, -1120.0)
	_orbital_root.add_child(mc_home)
	mc_home.setup("MC80 Home One", "res://assets/env/mc80_homeone_aaa.glb", "alliance", 820.0, _vfx, 152.0)
	if _arriving_live:
		_deferred_cap_colliders.append(mc_home)
	_radar_contacts.append({"node": mc_home, "team": "capital"})

	var mc_isd := SquadronCapital.new()
	mc_isd.defer_collision_bake = _arriving_live
	mc_isd.position = Vector3(1120.0, 1780.0, -1420.0)
	_orbital_root.add_child(mc_isd)
	mc_isd.setup("ISD Allegiance", "res://assets/env/isd2_aaa.glb" if ResourceLoader.exists("res://assets/env/isd2_aaa.glb") else "res://assets/fotg/isd.glb", "empire", 860.0, _vfx, -26.0)
	if _arriving_live:
		_deferred_cap_colliders.append(mc_isd)
	_radar_contacts.append({"node": mc_isd, "team": "capital"})

	# Ocean squall spray (the smelter smoke belongs to each World Devastator, see world_devastator_battle.gd)
	_weather_gpu = CinemaFX.build_weather_particles("sea_spray")
	_surface_root.add_child(_weather_gpu)

	if _hud != null and not SquadronState.explorer_mode:
		_hud.show_notice("MON CALAMARI: DESTROY TOP SHIELD GEN, THEN 2 FEET TO TOPPLE EACH DEVASTATOR!", Color(0.32, 0.88, 1.0), 5.5)

func _build_narkina_5_world() -> void:
	# Narkina 5 (Andor, 5 BBY): Iconic brutalist octagonal hydro-prisons on a vast cold glassy mirror lake,
	# dark charcoal uprising smoke plumes, pale limestone quarry cliffs, and Rebel prisoner rescue ships carving wakes!
	var n_prof := CinemaFX.get_theater_profile("narkina_5")
	var n_sun: Vector3 = (n_prof.get("sun_dir", Vector3(-0.36, 0.32, -0.88)) as Vector3).normalized()
	var n_haze: Color = n_prof.get("fog_col", Color(0.68, 0.72, 0.77))
	var lake_y: float = -148.0

	_water_lightning = WATER_LIGHTNING_SCR.new()
	_surface_root.add_child(_water_lightning)
	_water_lightning.call("setup_ocean", _surface_root, "narkina_5", lake_y, n_sun, n_haze)
	_weather_gpu = CinemaFX.build_weather_particles("rain")
	_weather_gpu.amount_ratio = 0.0
	_surface_root.add_child(_weather_gpu)
	if _crash_fx != null and is_instance_valid(_crash_fx) and _crash_fx.has_method("set_water_fx"):
		_crash_fx.call("set_water_fx", _water_lightning)

	# Soft overcast cloud canopy high above the cold hydro-electric lake
	var n_clouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.84, 0.87, 0.91),
		"mid": Color(0.62, 0.67, 0.74),
		"shadow": Color(0.36, 0.41, 0.49),
		"sun_tint": Color(0.92, 0.95, 1.0),
		"haze": n_haze,
		"sun_dir": n_sun,
		"box_center": Vector3(0.0, 560.0, -1400.0),
		"box_size": Vector3(15000.0, 720.0, 15000.0),
		"opacity": 0.68,
		"coverage": 0.72,
		"density_mult": 0.012,
		"storm_darkening": 0.22,
		"layered_sky_strength": 1.0,
		"godray_strength": 0.16,
		"tunnel_arch_strength": 0.0,
		"hero_clear_pos": Vector3(-40.0, -20.0, -580.0),
		"hero_clear_radius": 920.0,
		"hero_clear_strength": 0.68,
	}, 94)
	_surface_root.add_child(n_clouds)

	# 6 monumental 850m film-scale octagonal Imperial Narkina 5 hydro-electric prison complexes (y_scale=0.65 -> ~80m walls!)
	var prison_specs: Array = [
		["Narkina5_Facility5_Hero", Vector3(-40.0, lake_y, -580.0), 850.0, 12.0, true, 0.65],
		["Narkina5_Facility3_West", Vector3(-1950.0, lake_y, -1850.0), 800.0, 38.0, true, 0.65],
		["Narkina5_Facility7_East", Vector3(2050.0, lake_y, -1720.0), 810.0, -24.0, true, 0.65],
		["Narkina5_Facility2_FarWest", Vector3(-3450.0, lake_y, -3350.0), 780.0, 52.0, false, 0.65],
		["Narkina5_Facility4_FarCenter", Vector3(240.0, lake_y, -3650.0), 790.0, -8.0, false, 0.65],
		["Narkina5_Facility6_FarEast", Vector3(3550.0, lake_y, -3280.0), 785.0, 29.0, false, 0.65],
	]
	var plume_origins: Array = []
	var plume_heights: Array = []
	var plume_radii: Array = []
	var has_prison_glb: bool = ResourceLoader.exists("res://assets/env/narkina5_prison_aaa.glb")
	for pi in range(prison_specs.size()):
		var psp: Array = prison_specs[pi]
		var p_pos: Vector3 = psp[1] as Vector3
		var p_ext: float = float(psp[2])
		var p_yaw: float = float(psp[3])
		var is_smoking: bool = bool(psp[4])
		var y_sc: float = float(psp[5])
		if has_prison_glb:
			var p_inst: Node3D = ShipCatalog.instantiate_glb("res://assets/env/narkina5_prison_aaa.glb", p_ext, p_yaw, false)
			p_inst.name = str(psp[0])
			p_inst.scale = Vector3(1.0, y_sc, 1.0)
			# Seat the octagonal foundation deep in the mirror lake so raw waterline Y=0 sits exactly at lake_y
			p_inst.position = Vector3(p_pos.x, lake_y - p_ext * 0.0175 * y_sc, p_pos.z)
			_apply_aniso_recursive_battle(p_inst)
			CinemaFX._disable_shadow_recursive(p_inst)
			_surface_root.add_child(p_inst)
		if is_smoking:
			plume_origins.append(Vector3(p_pos.x + 22.0, lake_y + 58.0, p_pos.z - 14.0))
			plume_heights.append(510.0 if pi == 0 else (455.0 if pi == 1 else 430.0))
			plume_radii.append(33.0 if pi == 0 else (30.0 if pi == 1 else 28.0))
			# Subtle dim ember flicker deep inside the uprising shaft (keep Andor pure dark charcoal smoke aesthetic!)
			var riot_lt := OmniLight3D.new()
			riot_lt.light_color = Color(1.0, 0.48, 0.18)
			riot_lt.light_energy = 5.5 if pi == 0 else 3.8
			riot_lt.omni_range = 190.0
			riot_lt.light_volumetric_fog_energy = 0.0
			riot_lt.shadow_enabled = false
			riot_lt.position = Vector3(p_pos.x + 18.0, lake_y + 52.0, p_pos.z - 12.0)
			_surface_root.add_child(riot_lt)

	# Tightened strongly wind-sheared dark charcoal uprising smoke plumes curling northeast across the brooding sky
	if not plume_origins.is_empty():
		_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
			plume_origins,
			plume_heights,
			plume_radii,
			Color(0.055, 0.062, 0.074),
			Color(0.095, 0.105, 0.122),
			Vector3(0.92, 0.0, -0.39),
			5051
		))

	# 6 varied asymmetric stepped limestone quarry headlands across 2 far depth planes (4,800-6,450m)
	if ResourceLoader.exists("res://assets/env/narkina5_quarry_cliffs_aaa.glb"):
		var cliff_specs: Array = [
			["Narkina5_QuarryHeadlandNW", Vector3(-3950.0, lake_y, -4820.0), 3450.0, 26.0, 0.28],
			["Narkina5_QuarryHeadlandNorth", Vector3(480.0, lake_y, -5180.0), 3850.0, -11.0, 0.24],
			["Narkina5_QuarryHeadlandNE", Vector3(4420.0, lake_y, -4680.0), 3320.0, -44.0, 0.30],
			["Narkina5_QuarryFarRidgeWest", Vector3(-5650.0, lake_y, -2680.0), 3650.0, 78.0, 0.22],
			["Narkina5_QuarryFarRidgeCenter", Vector3(-1650.0, lake_y, -6450.0), 4200.0, 14.0, 0.20],
			["Narkina5_QuarryFarRidgeEast", Vector3(5850.0, lake_y, -2520.0), 3580.0, -68.0, 0.23],
		]
		for csp in cliff_specs:
			var cl_ext: float = float(csp[2])
			var y_squash: float = float(csp[4])
			var cl_n: Node3D = ShipCatalog.instantiate_glb("res://assets/env/narkina5_quarry_cliffs_aaa.glb", cl_ext, float(csp[3]), false)
			cl_n.name = str(csp[0])
			cl_n.scale = Vector3(cl_n.scale.x, cl_n.scale.y * y_squash, cl_n.scale.z)
			var base_p: Vector3 = csp[1] as Vector3
			cl_n.position = Vector3(base_p.x, lake_y + cl_ext * 0.0308 * y_squash, base_p.z)
			_apply_aniso_recursive_battle(cl_n)
			CinemaFX._disable_shadow_recursive(cl_n)
			_surface_root.add_child(cl_n)

	# Narkina5Director runs live escortable U-Wing/GR-75 transports, Gozanti TIE drops, Hydro-Reactors, AA flak & Warden Shuttle!
	_narkina_rescue_ships.clear()
	_narkina_wake_cd = 0.0
	_narkina_director = NARKINA5_DIRECTOR_SCR.new() as Node3D
	_narkina_director.name = "Narkina5Director"
	_surface_root.add_child(_narkina_director)
	_narkina_director.call("setup", self, _surface_root, _water_lightning, _vfx, Callable(self, "_on_narkina_gozanti_tie_dropped"), _crash_fx, prison_specs)
	_narkina_director.connect("ticket_delta_requested", func(team: String, loss: int) -> void:
		_apply_objective_ticket_delta(team, loss)
	)
	_narkina_director.connect("notice_requested", func(msg: String, col: Color, dur: float) -> void:
		if _hud != null and is_instance_valid(_hud) and not SquadronState.explorer_mode:
			_hud.show_notice(msg, col, dur)
	)
	var player_fac_n: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	for sub_n in (_narkina_director.call("get_extra_subsystems") as Array):
		if sub_n != null and is_instance_valid(sub_n):
			_extra_subsystems.append(sub_n)
	for en_n in (_narkina_director.call("get_enemy_units") as Array):
		if en_n != null and is_instance_valid(en_n):
			if player_fac_n == "alliance":
				if not _enemy_units.has(en_n):
					_enemy_units.append(en_n)
			else:
				if not _ally_units.has(en_n):
					_ally_units.append(en_n)
	for al_n in (_narkina_director.call("get_ally_units") as Array):
		if al_n != null and is_instance_valid(al_n):
			if player_fac_n == "alliance":
				if not _ally_units.has(al_n):
					_ally_units.append(al_n)
			else:
				if not _enemy_units.has(al_n):
					_enemy_units.append(al_n)
	for rc_entry in (_narkina_director.call("get_radar_entries") as Array):
		_radar_contacts.append(rc_entry)

	# Hero Rebel U-Wing & X-Wing escort framing the dramatic approach over the mirror lake
	_add_hero_wingman("xwing", Vector3(-54.0, -70.0, 672.0), Vector3(-4.0, 10.0, -14.0), 1.0, _surface_root)
	_add_hero_wingman("uwing", Vector3(62.0, -66.0, 654.0), Vector3(-3.0, -12.0, 12.0), 1.0, _surface_root)

	# Orbital Imperial picket cruiser + Rebel evacuation frigate for seamless lake-to-orbit flight!
	var n_orb_imp := SquadronCapital.new()
	n_orb_imp.defer_collision_bake = _arriving_live
	n_orb_imp.position = Vector3(520.0, 1660.0, -860.0)
	_orbital_root.add_child(n_orb_imp)
	n_orb_imp.setup("Imperial Patrol Cruiser", "res://assets/fotg/arquitens.glb", "empire", 340.0, _vfx, -28.0)
	if _arriving_live:
		_deferred_cap_colliders.append(n_orb_imp)
	_radar_contacts.append({"node": n_orb_imp, "team": "enemy"})

	var n_orb_reb := SquadronCapital.new()
	n_orb_reb.defer_collision_bake = _arriving_live
	n_orb_reb.position = Vector3(-560.0, 1620.0, -740.0)
	_orbital_root.add_child(n_orb_reb)
	n_orb_reb.setup("Rebel Extraction Frigate", "res://assets/fotg/nebulon-b.glb", "alliance", 420.0, _vfx, 146.0)
	if _arriving_live:
		_deferred_cap_colliders.append(n_orb_reb)
	_radar_contacts.append({"node": n_orb_reb, "team": "capital"})

	if _hud != null and not SquadronState.explorer_mode:
		_hud.show_notice("NARKINA 5: COVER THE PRISON BREAK - ESCORT REBEL RESCUE TRANSPORTS!", Color(0.76, 0.88, 1.0), 5.5)

func _build_cato_neimoidia_world() -> void:
	# Order 66: Cato Neimoidia (Episode III: Revenge of the Sith & TCW Film-Accurate Kilometer Scale!)
	# 3.2-4.1 km razor-slender catenary Neimoidian bridge cities (200-310m Art-Deco skyscrapers!),
	# 5.0-5.8 km colossal mossy limestone rock arches with 68 hanging stalactites,
	# 18 towering moss-capped Zhangjiajie/Cato karst cliff pillars (1.4-2.8 km tall) rising out of
	# a radiant golden-ivory canyon cloud sea, and a Jedi Syluire-31 Hyperspace Extraction Ring!
	_cato_order66_t = 0.0
	_cato_order66_triggered = false
	_cato_ring_node = null
	_cato_ring_beacon = null
	_cato_ring_halo_mat = null
	_cato_ring_pos = Vector3(0.0, 520.0, -5250.0)
	_cato_ring_ready = false
	_cato_kills_since_start = 0
	_cato_wingmen.clear()

	var c_prof := CinemaFX.get_theater_profile("cato_neimoidia")
	var c_sun: Vector3 = (c_prof.get("sun_dir", Vector3(-0.34, 0.36, -0.87)) as Vector3).normalized()
	var c_haze: Color = c_prof.get("fog_col", Color(0.87, 0.88, 0.84))

	# 1. Radiant sunlit canyon cloud sea glowing deep below the 3.8 km bridge cities (circular disc -> zero horizon seam!)
	var cloud_sea_floor := MeshInstance3D.new()
	cloud_sea_floor.name = "CatoCloudAbyssFloor"
	var csf_disc := CylinderMesh.new()
	csf_disc.top_radius = 36000.0
	csf_disc.bottom_radius = 36000.0
	csf_disc.height = 4.0
	csf_disc.radial_segments = 48
	csf_disc.rings = 1
	cloud_sea_floor.mesh = csf_disc
	var csf_mat := StandardMaterial3D.new()
	csf_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	csf_mat.albedo_color = Color(0.88, 0.89, 0.85)
	cloud_sea_floor.material_override = csf_mat
	cloud_sea_floor.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	cloud_sea_floor.position = Vector3(0.0, -1480.0, -2400.0)
	_surface_root.add_child(cloud_sea_floor)
	CinemaFX.add_painted_clouds(cloud_sea_floor) # the ray-marched clouds bring a cloud sea of their own

	var c_low_clouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(1.00, 0.99, 0.95),
		"mid": Color(0.88, 0.89, 0.87),
		"shadow": Color(0.56, 0.62, 0.66),
		"sun_tint": Color(1.00, 0.96, 0.86),
		"haze": c_haze,
		"sun_dir": c_sun,
		"box_center": Vector3(0.0, -1140.0, -2400.0),
		"box_size": Vector3(26000.0, 520.0, 26000.0),
		"opacity": 0.95,
		"coverage": 0.90,
		"density_mult": 0.015,
		"storm_darkening": 0.05,
		"layered_sky_strength": 0.95,
		"godray_strength": 0.32,
		"tunnel_arch_strength": 0.0,
		"hero_clear_pos": Vector3(0.0, 120.0, -1400.0),
		"hero_clear_radius": 320.0,
		"hero_clear_strength": 0.08,
	}, 6601)
	_surface_root.add_child(c_low_clouds)

	# 1b. Colossal billowing canyon cloud banks pouring around the karst pillars & under the 3.8 km bridge hulls!
	var mist_origins: Array = [
		Vector3(-1280.0, -940.0, 620.0),
		Vector3(1340.0, -940.0, -220.0),
		Vector3(-1920.0, -920.0, -1380.0),
		Vector3(1980.0, -920.0, -1520.0),
		Vector3(-560.0, -960.0, -2450.0),
		Vector3(780.0, -960.0, -2620.0),
		Vector3(-2240.0, -910.0, -3720.0),
		Vector3(2120.0, -910.0, -3880.0),
	]
	var mist_heights: Array = [960.0, 920.0, 1020.0, 1000.0, 900.0, 920.0, 1060.0, 1040.0]
	var mist_radii: Array = [290.0, 280.0, 340.0, 330.0, 270.0, 280.0, 360.0, 350.0]
	var c_mist: Node3D = CinemaFX.build_volumetric_billow_plumes(
		mist_origins,
		mist_heights,
		mist_radii,
		Color(0.96, 0.96, 0.93),
		Color(0.76, 0.80, 0.80),
		Vector3(0.32, 0.14, -0.94),
		6619
	)
	_surface_root.add_child(c_mist)
	CinemaFX.add_painted_clouds(c_mist)

	# 2. High alpine sky canopy soaring above the 1.8 km mossy rock arches
	var c_hi_clouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.99, 0.99, 0.96),
		"mid": Color(0.82, 0.84, 0.84),
		"shadow": Color(0.50, 0.56, 0.62),
		"sun_tint": Color(1.00, 0.95, 0.84),
		"haze": c_haze,
		"sun_dir": c_sun,
		"box_center": Vector3(0.0, 2350.0, -2600.0),
		"box_size": Vector3(26000.0, 780.0, 26000.0),
		"opacity": 0.52,
		"coverage": 0.60,
		"density_mult": 0.008,
		"storm_darkening": 0.10,
		"layered_sky_strength": 1.0,
		"godray_strength": 0.28,
		"tunnel_arch_strength": 0.0,
		"hero_clear_pos": Vector3(0.0, 480.0, -2200.0),
		"hero_clear_radius": 2400.0,
		"hero_clear_strength": 0.72,
	}, 6602)
	_surface_root.add_child(c_hi_clouds)

	# 3. Monumental 5.0-5.8 km Mossy Limestone Rock Arches & 3.2-4.1 km Catenary Bridge Cities (1:1 Lucasfilm/Ep III Scale!)
	var has_arch: bool = ResourceLoader.exists("res://assets/env/cato_rock_arch_aaa.glb")
	var has_bridge: bool = ResourceLoader.exists("res://assets/env/cato_bridge_city_aaa.glb")
	var has_pillar: bool = ResourceLoader.exists("res://assets/env/cato_karst_pillar_aaa.glb")

	# 3a. Hero Foreground Diagonal Bridge City slung between two colossal moss-capped karst pillars (exact 34192.jpg / 34193.webp layout!)
	if has_bridge:
		var br_fg: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cato_bridge_city_aaa.glb", 3250.0, -22.0, false)
		br_fg.name = "CatoBridgeCity_00_ForegroundSpan"
		br_fg.position = Vector3(-40.0, 145.0, 240.0)
		_apply_aniso_recursive_battle(br_fg)
		CinemaFX._disable_shadow_recursive(br_fg)
		_surface_root.add_child(br_fg)

	# 3b. 4 Colossal Kilometer-Scale Rock Arches (5.0-5.8 km wide!) + 3 Suspended Bridge Cities directly beneath their crowns!
	# [name, pos, arch_ext, yaw_deg, has_bridge_city, bridge_ext, bridge_y_off]
	var arch_specs: Array = [
		["CatoArch_01_HeroForeground", Vector3(0.0, -340.0, -1550.0), 5200.0, 7.0, true, 3950.0, 560.0],
		["CatoArch_02_MidGorge", Vector3(-460.0, -240.0, -3850.0), 5600.0, -12.0, true, 4150.0, 610.0],
		["CatoArch_03_DeepCathedral", Vector3(620.0, -160.0, -6450.0), 5900.0, 15.0, true, 4300.0, 640.0],
		["CatoArch_04_WestFlank", Vector3(-4650.0, -300.0, -2450.0), 5100.0, 56.0, false, 0.0, 0.0],
	]
	for ai in range(arch_specs.size()):
		var asp: Array = arch_specs[ai]
		var a_pos: Vector3 = asp[1] as Vector3
		var a_ext: float = float(asp[2])
		var a_yaw: float = float(asp[3])
		if has_arch:
			var arch_n: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cato_rock_arch_aaa.glb", a_ext, a_yaw, false)
			arch_n.name = str(asp[0])
			arch_n.position = a_pos
			_apply_aniso_recursive_battle(arch_n)
			CinemaFX._disable_shadow_recursive(arch_n)
			_surface_root.add_child(arch_n)
		if bool(asp[4]) and has_bridge:
			var b_ext: float = float(asp[5])
			var b_yoff: float = float(asp[6])
			var br_n: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cato_bridge_city_aaa.glb", b_ext, a_yaw, false)
			br_n.name = "CatoBridgeCity_%02d" % (ai + 1)
			br_n.position = Vector3(a_pos.x, a_pos.y + b_yoff, a_pos.z)
			_apply_aniso_recursive_battle(br_n)
			CinemaFX._disable_shadow_recursive(br_n)
			_surface_root.add_child(br_n)

	# 4. Forest of 18 Towering Moss-Capped Zhangjiajie/Cato Karst Pillars (1.3-2.9 km tall!) anchoring cables & framing the gorge!
	if has_pillar:
		# [name, pos, extent, yaw_deg, xz_scale]
		var pillar_specs: Array = [
			# Two colossal anchor pillars holding Foreground Bridge City 00's splayed suspension cables!
			["CatoKarstAnchor_FG_West", Vector3(-1640.0, 210.0, 910.0), 2250.0, 18.0, 1.15],
			["CatoKarstAnchor_FG_East", Vector3(1560.0, 250.0, -430.0), 2350.0, -34.0, 1.18],
			# Dramatic mid-canyon needle monoliths piercing up through the billowing cloud sea (exact 34192.jpg & 34191.jpg!)
			["CatoKarstSpire_01", Vector3(-1180.0, -180.0, -520.0), 1520.0, 42.0, 0.72],
			["CatoKarstSpire_02", Vector3(960.0, -210.0, -760.0), 1440.0, -28.0, 0.68],
			["CatoKarstSpire_03", Vector3(-2420.0, 140.0, 1680.0), 2150.0, 74.0, 0.95],
			["CatoKarstSpire_04", Vector3(2360.0, 180.0, 1240.0), 2280.0, -58.0, 1.02],
			["CatoKarstSpire_05", Vector3(-3150.0, 320.0, 180.0), 2650.0, 112.0, 1.12],
			["CatoKarstSpire_06", Vector3(3120.0, 290.0, -180.0), 2580.0, -96.0, 1.08],
			["CatoKarstSpire_07", Vector3(-1560.0, -120.0, -2640.0), 1680.0, 22.0, 0.78],
			["CatoKarstSpire_08", Vector3(1380.0, -140.0, -2780.0), 1620.0, -64.0, 0.74],
			["CatoKarstSpire_09", Vector3(-3650.0, 340.0, -1950.0), 2780.0, 146.0, 1.18],
			["CatoKarstSpire_10", Vector3(3480.0, 360.0, -2420.0), 2820.0, -124.0, 1.16],
			["CatoKarstSpire_11", Vector3(-1980.0, -80.0, -4950.0), 1860.0, 88.0, 0.85],
			["CatoKarstSpire_12", Vector3(1860.0, -60.0, -5120.0), 1920.0, -48.0, 0.88],
			["CatoKarstSpire_13", Vector3(-4450.0, 420.0, -4680.0), 2950.0, 36.0, 1.24],
			["CatoKarstSpire_14", Vector3(4250.0, 400.0, -4850.0), 2900.0, -76.0, 1.22],
			["CatoKarstSpire_15", Vector3(-2880.0, 240.0, -7200.0), 2680.0, 162.0, 1.10],
			["CatoKarstSpire_16", Vector3(3120.0, 260.0, -7450.0), 2740.0, -148.0, 1.14],
		]
		for psp in pillar_specs:
			var kp_n: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cato_karst_pillar_aaa.glb", float(psp[2]), float(psp[3]), false)
			kp_n.name = str(psp[0])
			var xzs: float = float(psp[4])
			kp_n.scale = Vector3(xzs, 1.0, xzs)
			kp_n.position = psp[1] as Vector3
			_apply_aniso_recursive_battle(kp_n)
			CinemaFX._disable_shadow_recursive(kp_n)
			_surface_root.add_child(kp_n)

	# 5. Jedi Syluire-31 Hyperspace Extraction Ring waiting beyond the colossal deep canyon arches!
	_cato_ring_node = Node3D.new()
	_cato_ring_node.name = "CatoHyperspaceExtractionRing"
	_cato_ring_node.position = _cato_ring_pos
	_surface_root.add_child(_cato_ring_node)
	if ResourceLoader.exists("res://assets/env/cato_hyperspace_ring_aaa.glb"):
		var ring_mesh: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cato_hyperspace_ring_aaa.glb", 78.0, 0.0, false)
		ring_mesh.name = "Syluire31Hull"
		_apply_aniso_recursive_battle(ring_mesh)
		CinemaFX._disable_shadow_recursive(ring_mesh)
		_cato_ring_node.add_child(ring_mesh)

	# Subtle inner hyperspace aperture shimmer tucked cleanly inside the Syluire-31 metallic ring!
	var halo_mi := MeshInstance3D.new()
	halo_mi.name = "ExtractionBeaconHalo"
	var halo_torus := TorusMesh.new()
	halo_torus.inner_radius = 23.2
	halo_torus.outer_radius = 25.0
	halo_torus.rings = 40
	halo_torus.ring_segments = 16
	halo_mi.mesh = halo_torus
	halo_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	_cato_ring_halo_mat = StandardMaterial3D.new()
	_cato_ring_halo_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_cato_ring_halo_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_cato_ring_halo_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_cato_ring_halo_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_cato_ring_halo_mat.albedo_color = Color(1.0, 0.68, 0.22, 0.36)
	halo_mi.material_override = _cato_ring_halo_mat
	halo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_cato_ring_node.add_child(halo_mi)

	_cato_ring_beacon = OmniLight3D.new()
	_cato_ring_beacon.light_color = Color(1.0, 0.72, 0.26)
	_cato_ring_beacon.light_energy = 8.5
	_cato_ring_beacon.omni_range = 340.0
	_cato_ring_beacon.light_volumetric_fog_energy = 0.0
	_cato_ring_beacon.shadow_enabled = false
	_cato_ring_node.add_child(_cato_ring_beacon)
	_radar_contacts.append({"node": _cato_ring_node, "team": "ally"})

	# 6. High-orbit Republic blockade fleet for seamless canyon-to-orbit Order 66 chase!
	var c_orb_ven := SquadronCapital.new()
	c_orb_ven.defer_collision_bake = _arriving_live
	c_orb_ven.position = Vector3(-920.0, 2680.0, -2440.0)
	_orbital_root.add_child(c_orb_ven)
	c_orb_ven.setup("Republic Orbital Venator", "res://assets/fotg/venator.glb", "empire", 1137.0, _vfx, 24.0)
	if _arriving_live:
		_deferred_cap_colliders.append(c_orb_ven)
	_radar_contacts.append({"node": c_orb_ven, "team": "enemy"})

	var c_orb_acc := SquadronCapital.new()
	c_orb_acc.defer_collision_bake = _arriving_live
	c_orb_acc.position = Vector3(1140.0, 2820.0, -3120.0)
	_orbital_root.add_child(c_orb_acc)
	c_orb_acc.setup("Republic Acclamator Blockade", "res://assets/og/acclamator.glb", "empire", 752.0, _vfx, -30.0)
	if _arriving_live:
		_deferred_cap_colliders.append(c_orb_acc)
	_radar_contacts.append({"node": c_orb_acc, "team": "enemy"})

	if _hud != null and not SquadronState.explorer_mode:
		var p_fac_c: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
		if p_fac_c == "alliance":
			_hud.show_notice("CATO NEIMOIDIA: PATROL FORMATION WITH CAPTAIN JAG & CLONE ESCORT...", Color(0.68, 0.90, 1.0), 3.0)
		else:
			_hud.show_notice("ORDER 66 ACTIVE: ELIMINATE THE JEDI MASTER BEFORE HYPERSPACE EXTRACTION!", Color(1.0, 0.36, 0.24), 5.0)

func _update_cato_order66_sequence(delta: float) -> void:
	if _paused or _round_over:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	_cato_order66_t += delta

	# 1. At t = 2.4s: Palpatine's Order 66 transmission triggers Captain Jag & Clone Seven-Two betrayal!
	if not _cato_order66_triggered and _cato_order66_t >= CATO_ORDER66_BETRAYAL_T:
		_cato_order66_triggered = true
		var want_neutral: bool = SquadronState.explorer_mode and not _engaged
		for wb in _cato_wingmen:
			if wb != null and is_instance_valid(wb):
				wb.neutral_observer = want_neutral
				if not want_neutral and _player != null and is_instance_valid(_player):
					wb.set("_current_target", _player)
					wb.set("_fire_cd", 0.35)
		if player_fac == "alliance":
			FlightAudio.play_sfx("lock_warn", -3.0)
			if _player != null and is_instance_valid(_player):
				_player.add_camera_shake(0.24)
			if _hud != null and not SquadronState.explorer_mode:
				_hud.show_notice("EXECUTE ORDER 66! CLONE ESCORTS TURNED HOSTILE - SURVIVE & REACH THE HYPERSPACE RING!", Color(1.0, 0.28, 0.18), 6.2)

	# 2. Animate Hyperspace Extraction Ring beacon & check readiness (35s survival OR 4 Republic kills)
	if player_fac == "alliance" and not _cato_ring_ready:
		if _cato_order66_t >= CATO_RING_CHARGE_TIME or _cato_kills_since_start >= CATO_RING_CHARGE_KILLS:
			_cato_ring_ready = true
			FlightAudio.play_sfx("ui_confirm", -3.0)
			if _hud != null and not SquadronState.explorer_mode:
				_hud.show_notice("HYPERSPACE RING CHARGED! FLY THROUGH THE CYAN RING TO ESCAPE ORDER 66!", Color(0.24, 0.92, 1.0), 6.0)

	if _cato_ring_node != null and is_instance_valid(_cato_ring_node):
		var pulse: float = 0.78 + 0.22 * sin(_cato_order66_t * (5.2 if _cato_ring_ready else 2.2))
		var col_ring: Color = Color(0.22, 0.92, 1.0) if _cato_ring_ready else Color(1.0, 0.68, 0.22)
		if _cato_ring_beacon != null and is_instance_valid(_cato_ring_beacon):
			_cato_ring_beacon.light_color = col_ring
			_cato_ring_beacon.light_energy = (15.5 if _cato_ring_ready else 7.5) * pulse
		if _cato_ring_halo_mat != null:
			_cato_ring_halo_mat.albedo_color = Color(col_ring.r, col_ring.g, col_ring.b, (0.48 if _cato_ring_ready else 0.24) * pulse)

	# 3. Check Jedi fly-through hyperspace ring extraction victory!
	if _cato_ring_ready and player_fac == "alliance" and not SquadronState.explorer_mode and _player != null and is_instance_valid(_player) and _player.alive:
		if _player.global_position.distance_to(_cato_ring_pos) <= 95.0:
			FlightAudio.play_sfx("hyperspace_jump", -2.0)
			_enemy_tickets = 0
			_end_round("VICTORY")

func get_cato_order66_state() -> Dictionary:
	var ally_bot_cnt: int = 0
	var enemy_bot_cnt: int = 0
	var arc_cnt: int = 0
	for b in _all_bots:
		if b == null or not is_instance_valid(b):
			continue
		if b.faction == "alliance":
			ally_bot_cnt += 1
		else:
			enemy_bot_cnt += 1
			if b.ship_id == "arc170":
				arc_cnt += 1
	return {
		"t": _cato_order66_t,
		"triggered": _cato_order66_triggered,
		"ring_ready": _cato_ring_ready,
		"ring_pos": _cato_ring_pos,
		"ring_valid": (_cato_ring_node != null and is_instance_valid(_cato_ring_node)),
		"kills": _cato_kills_since_start,
		"ally_bots": ally_bot_cnt,
		"enemy_bots": enemy_bot_cnt,
		"arc170_bots": arc_cnt,
		"wingmen_cnt": _cato_wingmen.size(),
	}

func _update_narkina_rescue_ships(delta: float, force_wake: bool = false) -> void:
	if _narkina_rescue_ships.is_empty():
		return
	_narkina_wake_cd -= delta
	var emit_wake: bool = force_wake or (_narkina_wake_cd <= 0.0)
	if emit_wake:
		_narkina_wake_cd = 0.14
	for rd in _narkina_rescue_ships:
		var rn: Node3D = rd.get("node", null) as Node3D
		if rn == null or not is_instance_valid(rn):
			continue
		var ph: float = float(rd["phase"]) + delta * float(rd["spd"])
		rd["phase"] = ph
		var c: Vector3 = rd["center"] as Vector3
		var rx: float = float(rd["rx"])
		var rz: float = float(rd["rz"])
		var px: float = c.x + cos(ph) * rx
		var pz: float = c.z + sin(ph) * rz
		var py: float = c.y + sin(ph * 2.0) * 2.4
		var vx: float = -sin(ph) * rx * float(rd["spd"])
		var vz: float = cos(ph) * rz * float(rd["spd"])
		var fwd := Vector3(vx, 0.0, vz).normalized()
		rn.position = Vector3(px, py, pz)
		if fwd.length_squared() > 0.01:
			rn.look_at(rn.position + fwd * 40.0, Vector3.UP)
			rn.rotate_object_local(Vector3.FORWARD, -0.26)
		if emit_wake and _water_lightning != null and _water_lightning.has_method("add_external_wake_point"):
			var right_v := fwd.cross(Vector3.UP).normalized()
			var wake_p := Vector3(px, -148.0, pz) - fwd * 12.0 + right_v * (4.5 if (int(ph * 10.0) % 2 == 0) else -4.5)
			_water_lightning.call("add_external_wake_point", wake_p, 0.92)

func _make_sinta_glacial_ice_shader_mat(is_shard: bool) -> ShaderMaterial:
	var sh_path := "res://scripts/world/sinta_glacial_ice.gdshader"
	if not ResourceLoader.exists(sh_path):
		return null
	var sh: Shader = ResourceLoader.load(sh_path) as Shader
	if sh == null:
		return null
	var smat := ShaderMaterial.new()
	smat.shader = sh
	smat.resource_name = "SintaIceShardShader" if is_shard else "SintaIceGlacierShader"
	if ResourceLoader.exists("res://assets/env/sinta_ice_tile_normal.jpg"):
		var n_tex: Texture2D = ResourceLoader.load("res://assets/env/sinta_ice_tile_normal.jpg") as Texture2D
		if n_tex != null:
			smat.set_shader_parameter("ice_normal_tex", n_tex)
	if ResourceLoader.exists("res://assets/env/sinta_ice_tile_depth.jpg"):
		var d_tex: Texture2D = ResourceLoader.load("res://assets/env/sinta_ice_tile_depth.jpg") as Texture2D
		if d_tex != null:
			smat.set_shader_parameter("ice_depth_tex", d_tex)
	smat.set_shader_parameter("is_shard_mode", 1.0 if is_shard else 0.0)
	smat.set_shader_parameter("portal_front_z", -1950.0)
	smat.set_shader_parameter("portal_rear_z", -9250.0)
	smat.set_shader_parameter("cavern_center_y", 56.0)
	smat.set_shader_parameter("mist_start", 6400.0)
	smat.set_shader_parameter("mist_end", 26000.0)
	if is_shard:
		smat.set_shader_parameter("sss_strength", 0.48)
		smat.set_shader_parameter("mist_max", 0.22)
	return smat

func _apply_sinta_materials_recursive(node: Node, ice_mat: ShaderMaterial) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				var mname: String = mat.resource_name if mat != null else ""
				var mlow: String = mname.to_lower()
				if ice_mat != null and ("sintaice" in mlow):
					mi.set_surface_override_material(s, ice_mat)
				elif mat is StandardMaterial3D:
					var std := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					std.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if "sintaportalglow" in mlow:
						std.albedo_color = Color(0.42, 0.96, 1.0)
						std.emission_enabled = true
						std.emission = Color(0.32, 0.95, 1.0)
						std.emission_energy_multiplier = 3.2
					elif "sintacolonyglow" in mlow:
						std.emission_enabled = true
						std.emission_energy_multiplier = 4.2
					mi.set_surface_override_material(s, std)
	for ch in node.get_children():
		_apply_sinta_materials_recursive(ch, ice_mat)

func _build_sinta_glacier_world() -> void:
	# Sinta Glacier Colony (Episode IX, 35 ABY): Colossal 20 km backlit turquoise-emerald floating
	# alpine glacier continent with branching 3D pure-ice tunnel network & 1.4 km Central Ice Atrium!
	_sinta_ice_shards.clear()
	var glacier_ice_mat: ShaderMaterial = _make_sinta_glacial_ice_shader_mat(false)
	var shard_ice_mat: ShaderMaterial = _make_sinta_glacial_ice_shader_mat(true)

	if ResourceLoader.exists("res://assets/env/sinta_glacier_colony_aaa.glb"):
		var gl_ext: float = 20000.0
		var gl_inst: Node3D = ShipCatalog.instantiate_glb("res://assets/env/sinta_glacier_colony_aaa.glb", gl_ext, 0.0, false)
		gl_inst.name = "SintaGlacierColonyMonolith"
		# Align Blender tunnel network origin (0, 0, +12.0 -> glTF 0, +12.0, 0) to exact world (0, 56.0, -5600.0)
		var raw_max_d: float = maxf(0.01, float(gl_inst.get_meta("raw_max_d", 2000.0)))
		var raw_center: Vector3 = gl_inst.get_meta("raw_center", Vector3(0.0, 85.0, -5.41)) as Vector3
		var scale_f: float = gl_ext / raw_max_d
		var bore_local: Vector3 = (Vector3(0.0, 12.0, 0.0) - raw_center) * scale_f
		gl_inst.position = Vector3(0.0, 56.0, -5600.0) - bore_local
		_apply_sinta_materials_recursive(gl_inst, glacier_ice_mat)
		CinemaFX._disable_shadow_recursive(gl_inst)
		add_child(gl_inst)

	# Balanced cinematic backlighting behind 20 km spires + moody cyan pure-ice tunnel network & Atrium skylights!
	var light_specs: Array = [
		[Vector3(-3200.0, 3600.0, -11800.0), Color(0.18, 0.90, 0.96), 38.0, 18500.0],
		[Vector3(2400.0, 2600.0, -11400.0), Color(0.12, 0.72, 0.88), 20.0, 15500.0],
		[Vector3(-800.0, -3000.0, -6000.0), Color(0.10, 0.66, 0.84), 24.0, 13500.0],
		[Vector3(0.0, 68.0, -1520.0), Color(0.20, 0.88, 1.0), 11.0, 1450.0],
		[Vector3(0.0, 60.0, -1980.0), Color(0.26, 0.95, 1.0), 18.0, 1600.0],
		[Vector3(-160.0, 74.0, -3550.0), Color(0.16, 0.82, 0.96), 12.0, 1850.0],
		[Vector3(0.0, 340.0, -5600.0), Color(0.22, 0.94, 1.0), 26.0, 2500.0],
		[Vector3(0.0, 95.0, -5600.0), Color(0.16, 0.84, 0.98), 14.0, 1900.0],
		[Vector3(160.0, 74.0, -7650.0), Color(0.16, 0.82, 0.96), 12.0, 1850.0],
		[Vector3(0.0, 60.0, -9220.0), Color(0.26, 0.95, 1.0), 18.0, 1600.0],
		[Vector3(-3400.0, 72.0, -4750.0), Color(0.16, 0.84, 0.98), 13.0, 1950.0],
		[Vector3(-6415.0, 56.0, -3240.0), Color(0.24, 0.94, 1.0), 16.0, 1500.0],
		[Vector3(3450.0, 72.0, -4800.0), Color(0.16, 0.84, 0.98), 13.0, 1950.0],
		[Vector3(6490.0, 56.0, -3295.0), Color(0.24, 0.94, 1.0), 16.0, 1500.0],
	]
	for lsp in light_specs:
		var lt := OmniLight3D.new()
		lt.light_color = lsp[1] as Color
		lt.light_energy = float(lsp[2])
		lt.omni_range = float(lsp[3])
		lt.light_volumetric_fog_energy = 0.0
		lt.shadow_enabled = false
		lt.position = lsp[0] as Vector3
		add_child(lt)

	# 36 slowly drifting colossal cleaved crystalline icebergs framing the 20 km glacier continent
	# (approach corridor, all 4 tunnel mouths, Finalizer flagship & clean wide silhouette kept 100% clear!)
	if ResourceLoader.exists("res://assets/env/sinta_ice_shard_aaa.glb"):
		var rng_s := RandomNumberGenerator.new()
		rng_s.seed = 9035
		for si in range(36):
			var ang: float = (float(si) / 36.0) * TAU + rng_s.randf_range(-0.10, 0.10)
			var sx: float = 0.0
			var sy: float = 0.0
			var sz: float = 0.0
			if si < 8:
				var side_f: float = -1.0 if (si % 2 == 0) else 1.0
				sx = side_f * rng_s.randf_range(7800.0, 12800.0)
				sy = rng_s.randf_range(-3400.0, 3200.0)
				sz = rng_s.randf_range(600.0, 4200.0)
			else:
				var dist_r: float = rng_s.randf_range(11200.0, 16800.0)
				sx = cos(ang) * dist_r * 1.18
				sz = -5600.0 + sin(ang) * dist_r * 0.85
				sy = rng_s.randf_range(-4400.0, 4800.0)
			# Strict clearance around 20km massif, tunnel approaches & Finalizer flagship!
			if absf(sx) < 1600.0 and sy > -900.0 and sy < 1000.0 and sz > -11500.0 and sz < 6200.0:
				sx = 2800.0 if sx >= 0.0 else -2800.0
			if absf(sx) < 11200.0 and sz > -10800.0 and sz < 3600.0 and sy > -4400.0 and sy < 6000.0:
				sx = (12200.0 if sx >= 0.0 else -12200.0)
			if Vector3(sx, sy, sz).distance_to(Vector3(7800.0, 2650.0, -1800.0)) < 3200.0:
				sy -= 3800.0
			var shard_ext: float = rng_s.randf_range(280.0, 1350.0)
			var sh_n: Node3D = ShipCatalog.instantiate_glb("res://assets/env/sinta_ice_shard_aaa.glb", shard_ext, rng_s.randf_range(0.0, 360.0), false)
			sh_n.name = "SintaIceShard_%d" % si
			sh_n.position = Vector3(sx, sy, sz)
			sh_n.rotation_degrees = Vector3(rng_s.randf_range(-40.0, 40.0), rng_s.randf_range(0.0, 360.0), rng_s.randf_range(-40.0, 40.0))
			_apply_sinta_materials_recursive(sh_n, shard_ice_mat)
			CinemaFX._disable_shadow_recursive(sh_n)
			add_child(sh_n)
			var sp_v := Vector3(rng_s.randf_range(-0.04, 0.04), rng_s.randf_range(-0.05, 0.05), rng_s.randf_range(-0.035, 0.035))
			_sinta_ice_shards.append({"node": sh_n, "spin": sp_v})
			_tumbling_asteroids.append({"node": sh_n, "spin": sp_v, "extent": shard_ext, "respawn_t": 0.0})

	# Hero Resistance T-70 X-Wing wingmen flanking the player approach toward the 20 km glacier
	_add_hero_wingman("xwing_t70_orange", Vector3(-76.0, 72.0, 5260.0), Vector3(-2.0, 10.0, -14.0), 1.0, self)
	_add_hero_wingman("xwing_t70_blue", Vector3(80.0, 44.0, 5230.0), Vector3(1.0, -11.0, 16.0), 1.0, self)

	# Zero-G shimmering diamond-dust cryo ice motes across the 20 km glacier & pure-ice tunnels!
	_weather_gpu = CinemaFX.build_weather_particles("cryo_crystals")
	add_child(_weather_gpu)

	_sinta_tunnel_hl_active = false
	_sinta_director = SINTA_GLACIER_DIRECTOR_SCR.new() as Node3D
	_sinta_director.name = "SintaGlacierDirector"
	add_child(_sinta_director)
	_sinta_director.call("setup", self, self, _vfx, glacier_ice_mat, Callable(self, "_on_narkina_gozanti_tie_dropped"))
	_sinta_director.connect("notice_requested", func(msg: String, col: Color, dur: float) -> void:
		if _hud != null and is_instance_valid(_hud) and not SquadronState.explorer_mode:
			_hud.show_notice(msg, col, dur)
	)
	_sinta_director.connect("ticket_delta_requested", func(team: String, loss: int) -> void:
		_apply_objective_ticket_delta(team, loss)
	)
	var player_fac_s: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	for sub_s in (_sinta_director.call("get_extra_subsystems") as Array):
		if sub_s != null and is_instance_valid(sub_s):
			_extra_subsystems.append(sub_s)
			if player_fac_s == "alliance":
				if not _enemy_units.has(sub_s):
					_enemy_units.append(sub_s)
			else:
				if not _ally_units.has(sub_s):
					_ally_units.append(sub_s)
	for rc_s in (_sinta_director.call("get_radar_entries") as Array):
		_radar_contacts.append(rc_s)

	if _hud != null and not SquadronState.explorer_mode:
		_hud.show_notice("SINTA GLACIER COLONY: WEAVE THROUGH THE 20 KM ICE TUNNEL NETWORK!", Color(0.32, 0.94, 1.0), 5.5)

func _build_kamino_world() -> void:
	# Stormy slate-teal towering 6-wave Gerstner ocean + wingtip skim physics + forked 3D lightning + Tipoca City spires
	_kamino_flash = OmniLight3D.new()
	_kamino_flash.light_color = Color(0.76, 0.90, 1.0)
	_kamino_flash.light_energy = 0.0
	_kamino_flash.omni_range = 4200.0
	_kamino_flash.light_volumetric_fog_energy = 0.0
	_kamino_flash.position = Vector3(-180.0, 480.0, -780.0)
	_surface_root.add_child(_kamino_flash)

	var kamino_haze := Color(0.24, 0.34, 0.44)
	_water_lightning = WATER_LIGHTNING_SCR.new()
	_surface_root.add_child(_water_lightning)
	_water_lightning.call("setup_ocean", _surface_root, "kamino", -175.0, Vector3(-0.34, 0.30, -0.89).normalized(), kamino_haze)
	_water_lightning.call("setup_kamino_lightning", _surface_root, _kamino_flash)

	# Proposal C + D: Towering Eye of the Storm Maelstrom Vortex Amphitheater over Tipoca City + internal 3D sheet-lightning
	var kclouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.34, 0.44, 0.56),
		"mid": Color(0.18, 0.26, 0.36),
		"shadow": Color(0.05, 0.09, 0.14),
		"sun_tint": Color(0.58, 0.76, 0.90),
		"haze": kamino_haze,
		"sun_dir": Vector3(-0.34, 0.30, -0.89),
		"box_center": Vector3(0.0, 420.0, -620.0),
		"box_size": Vector3(9600.0, 1280.0, 9600.0),
		"opacity": 0.94,
		"coverage": 0.78,
		"density_mult": 0.018,
		"storm_darkening": 0.64,
		"vortex_eye_strength": 1.0,
		"vortex_center": Vector3(0.0, 320.0, -680.0),
		"vortex_eye_radius": 680.0,
		"tunnel_arch_strength": 0.52,
		"arch_a_pos": Vector3(-360.0, 225.0, -260.0),
		"arch_b_pos": Vector3(380.0, 260.0, -540.0),
		"wind_speed": 18.0,
	}, 41)
	_surface_root.add_child(kclouds)

	# Sculpted AAA PBR Tipoca City multi-pod cloning complexes (upgraded Sketchfab AAA + warm-white & cool-cyan dome lighting!)
	var tipoca_glb: String = "res://assets/env/kamino_tipoca_city_aaa.glb" if ResourceLoader.exists("res://assets/env/kamino_tipoca_city_aaa.glb") else "res://assets/env/tipoca_city.glb"
	var tipoca_is_new: bool = ("kamino_tipoca_city_aaa" in tipoca_glb)
	for t_info in [
		[Vector3(0.0, -124.0 if tipoca_is_new else -32.0, -900.0), 680.0, 12.0],
		[Vector3(-640.0, -132.0 if tipoca_is_new else -68.0, -760.0), 480.0, 68.0],
		[Vector3(660.0, -130.0 if tipoca_is_new else -62.0, -820.0), 510.0, -44.0],
	]:
		var city_ext: float = float(t_info[1])
		var city := ShipCatalog.instantiate_glb(tipoca_glb, city_ext, float(t_info[2]), false)
		city.position = t_info[0]
		_polish_tipoca_city_lights(city, city_ext)
		CinemaFX._disable_shadow_recursive(city)
		_surface_root.add_child(city)

	_weather_gpu = CinemaFX.build_weather_particles("rain")
	_surface_root.add_child(_weather_gpu)
	_weather_gpu_aux = CinemaFX.build_weather_particles("sea_spray")
	_surface_root.add_child(_weather_gpu_aux)

	# Clone Wars S3 Tipoca Siege: 3 Destructible CIS Trident-Class Assault Ships drilling into Tipoca City domes!
	for tri_spec in [
		["KaminoTridentMain", "TRIDENT ASSAULT SHIP ALPHA", Vector3(-68.0, 54.0, -840.0)],
		["KaminoTridentWest", "TRIDENT ASSAULT SHIP BETA", Vector3(-605.0, 12.0, -720.0)],
		["KaminoTridentEast", "TRIDENT ASSAULT SHIP GAMMA", Vector3(620.0, 18.0, -780.0)],
	]:
		var tr_t := ExtendedTheaters.ReactorCoreTarget.new()
		tr_t.name = str(tri_spec[0])
		_surface_root.add_child(tr_t)
		tr_t.position = tri_spec[2] as Vector3
		tr_t.setup_core(str(tri_spec[1]), "empire", 280.0, 36.0, Color(1.0, 0.36, 0.16), _vfx, false, true, true, "res://assets/env/kamino_trident_drill_aaa.glb", 118.0, -18.0)
		tr_t.core_destroyed.connect(func(tn: String, wp: Vector3):
			if _hud != null:
				_hud.show_notice("%s DESTROYED - TIPOCA DOME SECURED!" % tn, Color(0.36, 0.90, 1.0), 3.6)
			_apply_objective_ticket_delta("empire", 12)
			if _vfx != null:
				_vfx.spawn_explosion(wp, 7.6, Color(1.0, 0.56, 0.16), true)
		)
		_enemy_units.append(tr_t)
		_extra_subsystems.append(tr_t)
		_radar_contacts.append({"node": tr_t, "team": "capital"})
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[Vector3(-68.0, 34.0, -840.0), Vector3(-605.0, -8.0, -720.0), Vector3(620.0, -2.0, -780.0)],
		[220.0, 195.0, 205.0],
		[24.0, 22.0, 24.0],
		Color(0.18, 0.24, 0.32),
		Color(1.0, 0.44, 0.16),
		Vector3(-0.75, 0.0, 0.55),
		2103
	))

	var rec := ShipCatalog.instantiate_glb("res://assets/og/recusant.glb", 620.0, -32.0)
	rec.position = Vector3(680.0, 460.0, -1440.0)
	_apply_distant_atmo_ship(rec, kamino_haze, 0.48, 0.42, 0.74)
	_surface_root.add_child(rec)
	if _vulture_perches != null:
		_vulture_perches.populate_cis_capital(rec, "res://assets/og/recusant.glb", 620.0, "vulture", 440.0)
	if ResourceLoader.exists("res://assets/env/cis_missile_frigate_aaa.glb"):
		var kam_mf: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cis_missile_frigate_aaa.glb", 480.0, 28.0)
		kam_mf.position = Vector3(-560.0, 440.0, -1380.0)
		_apply_distant_atmo_ship(kam_mf, kamino_haze, 0.48, 0.42, 0.74)
		CinemaFX._disable_shadow_recursive(kam_mf)
		_surface_root.add_child(kam_mf)
		if _vulture_perches != null:
			_vulture_perches.populate_cis_capital(kam_mf, "res://assets/env/cis_missile_frigate_aaa.glb", 480.0, "vulture", 440.0)
	_spawn_distant_skybox_fleet(_surface_root, "KaminoCIS", [
		["res://assets/fotg/munificent.glb", 1180.0, Vector3(-1780.0, 720.0, -3250.0), Vector3(4.0, 28.0, -4.0)],
		["res://assets/fotg/lucrehulk.glb", 1680.0, Vector3(1620.0, 860.0, -3850.0), Vector3(3.0, -34.0, 3.0)],
	], kamino_haze, 0.56, 0.46, 0.68)
	_add_hero_wingman("delta7", Vector3(-62.0, 134.0, 265.0), Vector3(-6.0, 16.0, -20.0), 1.0, _surface_root)
	_add_hero_wingman("arc170", Vector3(72.0, 142.0, 235.0), Vector3(4.0, -18.0, 22.0), 1.0, _surface_root)
	_add_hero_wingman("hyena", Vector3(-48.0, 168.0, 125.0), Vector3(10.0, 158.0, -26.0), 1.0, _surface_root)
	_vfx.spawn_explosion(Vector3(140.0, 190.0, -420.0), 4.8, Color(1.0, 0.56, 0.14))

const UMBARA_GROUND_FOG_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 fog_base_col : source_color = vec3(0.038, 0.052, 0.130);
uniform vec3 fog_crest_col : source_color = vec3(0.11, 0.15, 0.30);
uniform vec3 bio_glow_col : source_color = vec3(0.92, 0.06, 0.46);
uniform vec3 bio_cyan_col : source_color = vec3(0.12, 0.78, 0.96);
uniform vec3 fire_glow_col : source_color = vec3(1.0, 0.40, 0.06);
uniform vec3 base_glow_col : source_color = vec3(0.10, 0.72, 1.0);
uniform vec3 fire_pos_0 = vec3(-255.0, -54.0, -285.0);
uniform vec3 fire_pos_1 = vec3(225.0, -58.0, -480.0);
uniform vec3 fire_pos_2 = vec3(-60.0, -50.0, -810.0);
uniform vec3 fire_pos_3 = vec3(85.0, -56.0, -210.0);
uniform vec3 base_pos = vec3(-120.0, -104.0, -480.0);
uniform float base_alpha = 0.78;
uniform float noise_scale = 0.0024;
uniform vec2 flow_speed = vec2(0.014, 0.008);
uniform float layer_seed = 0.0;

varying vec3 v_world;
varying vec2 v_local_xz;

float u_hash(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.31);
	return fract(p.x * p.y);
}

float u_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = u_hash(i);
	float b = u_hash(i + vec2(1.0, 0.0));
	float c = u_hash(i + vec2(0.0, 1.0));
	float d = u_hash(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float u_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.54;
	mat2 r = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * u_noise(p);
		p = r * p * 2.04 + vec2(11.3, -7.1);
		a *= 0.49;
	}
	return v;
}

void vertex() {
	v_local_xz = VERTEX.xz;
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float wave = sin(wp.x * 0.0055 + TIME * 0.25 + layer_seed) * 4.0 + cos(wp.z * 0.0048 - TIME * 0.20 + layer_seed * 1.7) * 3.5;
	VERTEX.y += wave;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 xz = v_world.xz;
	vec2 uv1 = xz * noise_scale + TIME * flow_speed + vec2(layer_seed * 3.1, -layer_seed * 2.3);
	vec2 uv2 = xz * (noise_scale * 2.15) - TIME * flow_speed * 1.45 + vec2(-layer_seed * 1.9, layer_seed * 4.2);
	float n1 = u_fbm(uv1);
	float n2 = u_fbm(uv2 + vec2(n1 * 0.65, -n1 * 0.42));
	float billow = smoothstep(0.22, 0.82, n1 * 0.62 + n2 * 0.38);

	vec3 col = mix(fog_base_col, fog_crest_col, billow);

	// Subtle cyan-magenta bioluminescent undergrowth glow pools drifting through the mist
	float bio_m = smoothstep(0.60, 0.86, u_fbm(xz * 0.0026 + vec2(layer_seed * 0.8, 3.7)));
	float bio_c = smoothstep(0.64, 0.90, u_fbm(xz * 0.0022 - vec2(4.1, layer_seed * 1.1)));
	float near_valley = 1.0 - smoothstep(140.0, 1280.0, length(xz - vec2(0.0, -320.0)));
	col += bio_glow_col * bio_m * near_valley * (0.18 + 0.10 * n2);
	col += bio_cyan_col * bio_c * near_valley * (0.10 + 0.06 * n1);

	// Localized fiery orange scatter directly under the 4 air-strike fireball plumes
	float f0 = exp(-dot(xz - fire_pos_0.xz, xz - fire_pos_0.xz) / (155.0 * 155.0));
	float f1 = exp(-dot(xz - fire_pos_1.xz, xz - fire_pos_1.xz) / (150.0 * 150.0));
	float f2 = exp(-dot(xz - fire_pos_2.xz, xz - fire_pos_2.xz) / (170.0 * 170.0));
	float f3 = exp(-dot(xz - fire_pos_3.xz, xz - fire_pos_3.xz) / (145.0 * 145.0));
	float f_sum = clamp(f0 + f1 + f2 + f3, 0.0, 1.25);
	col += fire_glow_col * f_sum * (0.38 + 0.32 * billow);

	// Localized electric-cyan scatter around circular Umbaran airbase
	float bd = length(xz - base_pos.xz);
	float b_glow = exp(-bd * bd / (215.0 * 215.0));
	col += base_glow_col * b_glow * (0.58 + 0.28 * billow);

	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float cam_fade = smoothstep(22.0, 105.0, cam_dist);
	float radial = 1.0 - smoothstep(1150.0, 1860.0, length(v_local_xz));
	float arena_clear = smoothstep(82.0, 195.0, bd);
	float alpha = base_alpha * mix(0.58, 1.0, billow) * cam_fade * radial * mix(0.18, 1.0, arena_clear);
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.94);
}
"""

const UMBARA_FIREBALL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float seed = 0.0;

varying vec3 v_loc;
varying vec3 v_nrm;

float fb_hash(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float fb_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(fb_hash(i), fb_hash(i + vec2(1.0, 0.0)), u.x), mix(fb_hash(i + vec2(0.0, 1.0)), fb_hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

float fb_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.55;
	for (int i = 0; i < 4; i++) {
		v += a * fb_noise(p);
		p = p * 2.08 + vec2(3.7, -5.2);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	v_loc = VERTEX;
	v_nrm = normalize(NORMAL);
	float puff = fb_fbm(VERTEX.xz * 0.075 + vec2(seed, -TIME * 0.45 + VERTEX.y * 0.032));
	float puff2 = fb_fbm(VERTEX.xy * 0.092 - vec2(seed * 1.3, TIME * 0.32));
	VERTEX += v_nrm * ((puff * 0.65 + puff2 * 0.35) - 0.38) * 20.0;
}

void fragment() {
	vec2 p1 = vec2(v_loc.x + v_loc.z * 0.72, v_loc.y - TIME * 22.0) * 0.052 + vec2(seed, seed * 1.4);
	float turb = fb_fbm(p1);
	float turb2 = fb_fbm(p1 * 2.15 + vec2(turb * 1.1, -turb * 0.8));
	float fbm_v = turb * 0.58 + turb2 * 0.42;
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float heat = clamp(fbm_v * 1.15 + ndv * 0.48 - 0.24, 0.0, 1.25);

	vec3 c_rim = vec3(0.08, 0.02, 0.01);
	vec3 c_red = vec3(0.92, 0.16, 0.02);
	vec3 c_org = vec3(1.00, 0.48, 0.06);
	vec3 c_hot = vec3(1.00, 0.90, 0.52);
	vec3 col = mix(c_rim, c_red, smoothstep(0.14, 0.38, heat));
	col = mix(col, c_org, smoothstep(0.38, 0.66, heat));
	col = mix(col, c_hot, smoothstep(0.68, 0.98, heat));

	float edge = pow(ndv, 1.55);
	float alpha = smoothstep(0.28, 0.64, fbm_v + ndv * 0.30) * smoothstep(0.06, 0.40, edge);
	ALBEDO = col * (1.1 + smoothstep(0.45, 0.95, heat) * 2.2);
	ALPHA = clamp(alpha, 0.0, 0.96);
}
"""

const UMBARA_FERN_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled;

varying float v_phase;
varying float v_height;

void vertex() {
	float h = clamp(VERTEX.y, 0.0, 1.0);
	v_height = h;
	vec3 inst_pos = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	v_phase = inst_pos.x * 0.05 + inst_pos.z * 0.03;
	float sway = sin(TIME * 1.4 + VERTEX.x * 3.1 + v_phase) * 0.045;
	VERTEX.x += sway * h * h;
}

void fragment() {
	float pulse = 0.92 + 0.16 * sin(TIME * 2.2 + v_phase);
	// Vertical bioluminescent gradient: dark violet-black stalk root -> intense glowing neon-magenta tips
	vec3 root_c = vec3(0.015, 0.008, 0.036);
	vec3 mid_c = vec3(0.56, 0.018, 0.28);
	vec3 tip_c = vec3(1.0, 0.07, 0.52);
	float t_mid = smoothstep(0.32, 0.66, v_height);
	float t_tip = smoothstep(0.60, 0.94, v_height);
	vec3 col = mix(root_c, mid_c, t_mid);
	col = mix(col, tip_c * 3.1, t_tip);
	ALBEDO = col * mix(0.85, 1.15, clamp(COLOR.r, 0.0, 1.0)) * pulse;
}
"""

static func _make_umbara_thorn_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rings: int = 14
	var sides: int = 7
	var pts: Array[PackedVector3Array] = []
	for ri in range(rings + 1):
		var t: float = float(ri) / float(rings)
		var y: float = t
		# Graceful S-arc sweeping outward then hooking inward like a sickle thorn
		var cx: float = sin(t * PI * 1.05) * 0.19 - pow(t, 2.3) * 0.34
		var cz: float = sin(t * PI * 0.72) * 0.08
		var rad: float = lerpf(0.125, 0.008, pow(t, 0.76))
		var ring := PackedVector3Array()
		for si in range(sides):
			var ang: float = TAU * float(si) / float(sides) + t * 0.55
			ring.append(Vector3(cx + cos(ang) * rad, y, cz + sin(ang) * rad))
		pts.append(ring)
	for ri in range(rings):
		var r0 := pts[ri]
		var r1 := pts[ri + 1]
		for si in range(sides):
			var sn: int = (si + 1) % sides
			st.add_vertex(r0[si])
			st.add_vertex(r1[si])
			st.add_vertex(r1[sn])
			st.add_vertex(r0[si])
			st.add_vertex(r1[sn])
			st.add_vertex(r0[sn])
	st.generate_normals()
	var mesh := st.commit()
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.032, 0.028, 0.052)
	mat.roughness = 0.62
	mat.metallic = 0.18
	mesh.surface_set_material(0, mat)
	return mesh

static func _make_umbara_violet_arch_mesh() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	var rings: int = 12
	var sides: int = 6
	# Surface 0: dark obsidian curved arch stalk
	var st0 := SurfaceTool.new()
	st0.begin(Mesh.PRIMITIVE_TRIANGLES)
	var pts: Array[PackedVector3Array] = []
	var spine: Array[Vector3] = []
	for ri in range(rings + 1):
		var t: float = float(ri) / float(rings)
		var cx: float = sin(t * PI * 0.92) * 0.28 - pow(t, 1.9) * 0.42
		var cz: float = sin(t * PI * 0.5) * 0.06
		var rad: float = lerpf(0.11, 0.012, pow(t, 0.80))
		spine.append(Vector3(cx, t, cz))
		var ring := PackedVector3Array()
		for si in range(sides):
			var ang: float = TAU * float(si) / float(sides)
			ring.append(Vector3(cx + cos(ang) * rad, t, cz + sin(ang) * rad))
		pts.append(ring)
	for ri in range(rings):
		var r0 := pts[ri]
		var r1 := pts[ri + 1]
		for si in range(sides):
			var sn: int = (si + 1) % sides
			st0.add_vertex(r0[si])
			st0.add_vertex(r1[si])
			st0.add_vertex(r1[sn])
			st0.add_vertex(r0[si])
			st0.add_vertex(r1[sn])
			st0.add_vertex(r0[sn])
	st0.generate_normals()
	st0.commit(mesh)
	var mat0 := StandardMaterial3D.new()
	mat0.albedo_color = Color(0.036, 0.025, 0.064)
	mat0.roughness = 0.56
	mat0.metallic = 0.20
	mesh.surface_set_material(0, mat0)

	# Surface 1: inner glowing electric-violet ridge strip
	var st1 := SurfaceTool.new()
	st1.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ri in range(1, rings):
		var t0: float = float(ri) / float(rings)
		var t1: float = float(ri + 1) / float(rings)
		var p0 := spine[ri] + Vector3(0.0, 0.0, lerpf(0.11, 0.015, t0) * 1.04)
		var p1 := spine[ri + 1] + Vector3(0.0, 0.0, lerpf(0.11, 0.015, t1) * 1.04)
		var w0: float = lerpf(0.036, 0.008, t0)
		var w1: float = lerpf(0.036, 0.008, t1)
		st1.add_vertex(p0 + Vector3(-w0, 0.0, 0.0))
		st1.add_vertex(p1 + Vector3(-w1, 0.0, 0.0))
		st1.add_vertex(p1 + Vector3(w1, 0.0, 0.0))
		st1.add_vertex(p0 + Vector3(-w0, 0.0, 0.0))
		st1.add_vertex(p1 + Vector3(w1, 0.0, 0.0))
		st1.add_vertex(p0 + Vector3(w0, 0.0, 0.0))
	st1.generate_normals()
	st1.commit(mesh)
	var mat1 := StandardMaterial3D.new()
	mat1.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat1.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat1.albedo_color = Color(0.92, 0.24, 1.0)
	mat1.emission_enabled = true
	mat1.emission = Color(0.88, 0.18, 1.0)
	mat1.emission_energy_multiplier = 3.2
	mesh.surface_set_material(1, mat1)
	return mesh

static func _make_umbara_neon_fern_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var blade_count: int = 12
	var c_base := Color(0.02, 0.01, 0.05)
	var c_mid := Color(0.45, 0.01, 0.24)
	var c_tip_a := Color(0.95, 0.03, 0.38)
	var c_tip_b := Color(0.86, 0.05, 0.46)
	for bi in range(blade_count):
		var yaw: float = TAU * float(bi) / float(blade_count) + sin(float(bi) * 2.1) * 0.16
		var dir := Vector3(cos(yaw), 0.0, sin(yaw))
		var side := Vector3(-sin(yaw), 0.0, cos(yaw))
		var b_len: float = 0.68 + fmod(float(bi) * 0.37, 0.36)
		var b_spread: float = 0.24 + fmod(float(bi) * 0.19, 0.22)
		var c_tip: Color = c_tip_a if (bi % 2 == 0) else c_tip_b
		var p0 := dir * 0.03
		var p1 := dir * (b_spread * 0.50) + Vector3(0.0, b_len * 0.58, 0.0)
		var p2 := dir * b_spread + Vector3(0.0, b_len, 0.0)
		var w0: float = 0.034
		var w1: float = 0.044
		# Quad 0 (base -> mid)
		st.set_color(c_base); st.add_vertex(p0 - side * w0)
		st.set_color(c_mid); st.add_vertex(p1 - side * w1)
		st.set_color(c_mid); st.add_vertex(p1 + side * w1)
		st.set_color(c_base); st.add_vertex(p0 - side * w0)
		st.set_color(c_mid); st.add_vertex(p1 + side * w1)
		st.set_color(c_base); st.add_vertex(p0 + side * w0)
		# Triangle 1 (mid -> sharp glowing tip)
		st.set_color(c_mid); st.add_vertex(p1 - side * w1)
		st.set_color(c_tip); st.add_vertex(p2)
		st.set_color(c_mid); st.add_vertex(p1 + side * w1)
	var mesh := st.commit()
	var sh := Shader.new()
	sh.code = UMBARA_FERN_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = sh
	mesh.surface_set_material(0, smat)
	return mesh

func _build_umbara_world() -> void:
	# Shadow World (v0.23.3 AAA): 20 km x 20 km bioluminescent canyon DEM, curved AAA jellyfish-canopy shadow-trees,
	# sunken indigo valley mist blanket, raised circular cyan Umbaran Airbase plateau, roaring air-strike fireballs,
	# and sweeping cyan-cobalt searchlights (ZERO neon-magenta cardboard spikes!).
	var is_mob := SquadronState.is_mobile_mode()
	_realworld_terrain = null
	var rw_umb: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_umb.name = "UmbaraRealWorldTerrain"
	_surface_root.add_child(rw_umb)
	rw_umb.call("setup", {
		"dem_path": "res://assets/terrain/dem/umbara_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/umbara_macro_albedo.jpg",
		"detail_alb_path": "res://assets/terrain/umbara_moss.jpg",
		"detail_nrm_path": "res://assets/terrain/umbara_moss_n.jpg",
		"detail_rgh_path": "res://assets/terrain/umbara_moss_r.jpg",
		"cliff_alb_path": "res://assets/terrain/umbara_obsidian.jpg",
		"cliff_nrm_path": "res://assets/terrain/umbara_obsidian_n.jpg",
		"cliff_rgh_path": "res://assets/terrain/umbara_obsidian_r.jpg",
		"detail_mean_col": Color(0.2323, 0.3275, 0.4257),
		"cliff_mean_col": Color(0.2756, 0.3192, 0.4165),
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -600.0),
		"h_min": -150.0,
		"h_max": 290.0,
		"biome": "umbara",
		"cast_shadow": true,
		"base_col": Color(0.11, 0.13, 0.17),
		"cliff_col": Color(0.12, 0.13, 0.17),
		"accent_col": Color(0.16, 0.88, 1.0),
		"ambient_col": Color(0.09, 0.13, 0.22),
		"haze_col": Color(0.08, 0.14, 0.26),
		"macro_strength": 0.86,
		"detail_strength": 0.84,
		"strata_strength": 0.56,
		"strata_freq": 0.075,
		"haze_start": 1050.0,
		"haze_end": 6200.0,
		"haze_strength": 0.54,
	})
	_realworld_terrain = rw_umb
	if _player != null:
		rw_umb.call("update_camera_anchor", _player.position)

	var base_y_ab: float = _sample_umbara_canyon_y(0.0, -950.0)
	var base_pos := Vector3(0.0, base_y_ab, -950.0)
	var fire_xzs: Array[Vector2] = [
		Vector2(-310.0, -460.0),
		Vector2(290.0, -540.0),
		Vector2(-140.0, -1320.0),
		Vector2(210.0, -295.0),
	]
	var fire_positions: Array[Vector3] = []
	for fxz in fire_xzs:
		fire_positions.append(Vector3(fxz.x, _sample_umbara_canyon_y(fxz.x, fxz.y) + 28.0, fxz.y))

	# 1. 3D Raymarched Bioluminescent Midnight-Indigo Valley Fog Volume (replaces flat PlaneMesh & billboard wisps!)
	_surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
		"UmbaraVolumetricValleyFog",
		Vector3(0.0, -48.0, -760.0),
		Vector3(11000.0, 260.0, 11000.0),
		{
			"top_col": Color(0.18, 0.34, 0.58),
			"mid_col": Color(0.08, 0.14, 0.30),
			"shadow_col": Color(0.02, 0.04, 0.10),
			"sun_tint": Color(0.24, 0.86, 1.0),
			"haze_col": Color(0.08, 0.14, 0.28),
			"sun_dir": Vector3(-0.22, 0.28, -0.93),
			"opacity": 0.56,
			"coverage": 0.66,
			"density_mult": 0.0024,
			"storm_darkening": 0.32,
			"sandstorm_strength": 0.90,
			"near_fade_start": 88.0,
			"near_fade_end": 250.0,
			"hero_clear_pos": base_pos + Vector3(0.0, 40.0, 0.0),
			"hero_clear_radius": 240.0,
			"hero_clear_strength": 0.48,
			"spawn_clear_pos": Vector3(0.0, 125.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 18.0,
			"godray_strength": 0.34,
			"seed_offset": Vector2(61.0, -29.0),
		}
	))

	var rng := RandomNumberGenerator.new()
	rng.seed = 2011

	# 2. Macro distant dark basalt spires framing outer canyon perimeter on 20km DEM ridges
	for i in range(8):
		var side := -1.0 if (i % 2 == 0) else 1.0
		var px := side * rng.randf_range(760.0, 1480.0)
		var pz := rng.randf_range(-1680.0, 120.0)
		var ext := rng.randf_range(310.0, 520.0)
		var sp := ShipCatalog.instantiate_glb("res://assets/env/umbara_spire.glb", ext, rng.randf() * 360.0, false)
		var sp_aabb := ShipCatalog._calc_aabb(sp)
		var sty: float = _sample_umbara_canyon_y(px, pz)
		var sp_y := sty - 0.06 * ext - (sp_aabb.position.y if sp_aabb.size.length_squared() > 0.01 else -ext * 0.5)
		sp.position = Vector3(px, sp_y, pz)
		CinemaFX._disable_shadow_recursive(sp)
		_surface_root.add_child(sp)

	# 3. AAA Blender 5.3 Bioluminescent Umbaran Jellyfish-Canopy Shadow Forest (1 single GPU MultiMesh draw call!)
	if ResourceLoader.exists("res://assets/env/umbara_flora.glb"):
		var flora_scn := ResourceLoader.load("res://assets/env/umbara_flora.glb") as PackedScene
		var flora_mesh: Mesh = null
		if flora_scn != null:
			var f_inst := flora_scn.instantiate() as Node3D
			if f_inst != null:
				flora_mesh = _LodCells.with_lods(ExtendedTheaters._bake_scene_to_array_mesh(f_inst))
				f_inst.queue_free()
		if flora_mesh != null:
			var grove_xfs: Array[Transform3D] = []
			# Hero foreground & corridor framing groves right along player approach toward Umbaran Airbase
			var hero_groves: Array = [
				[Vector2(-240.0, -180.0), 1.75, 22.0],
				[Vector2(255.0, -210.0), 1.85, -38.0],
				[Vector2(-320.0, -440.0), 2.15, 74.0],
				[Vector2(315.0, -470.0), 2.05, -112.0],
				[Vector2(-265.0, -720.0), 1.90, 145.0],
				[Vector2(280.0, -745.0), 2.10, -56.0],
				[Vector2(-385.0, -960.0), 2.25, 18.0],
				[Vector2(375.0, -985.0), 2.20, -144.0],
				[Vector2(-195.0, 45.0), 1.55, 42.0],
				[Vector2(215.0, 20.0), 1.65, -72.0],
				[Vector2(-460.0, -280.0), 2.35, 118.0],
				[Vector2(485.0, -320.0), 2.30, -88.0],
			]
			for hg in hero_groves:
				var hxz: Vector2 = hg[0] as Vector2
				var hsc: float = float(hg[1])
				var hy: float = _sample_umbara_canyon_y(hxz.x, hxz.y) - 1.5
				var hb := Basis(Vector3.UP, deg_to_rad(float(hg[2]))).scaled(Vector3(hsc, hsc, hsc))
				grove_xfs.append(Transform3D(hb, Vector3(hxz.x, hy, hxz.y)))
			var extra_cnt: int = 34 if is_mob else 76
			var tries_f := 0
			while grove_xfs.size() < hero_groves.size() + extra_cnt and tries_f < extra_cnt * 6:
				tries_f += 1
				var fx := rng.randf_range(-1450.0, 1450.0)
				var fz := rng.randf_range(-1880.0, 320.0)
				if absf(fx) < 125.0 and fz > -380.0:
					continue
				if Vector2(fx - base_pos.x, fz - base_pos.z).length() < 235.0:
					continue
				var fy := _sample_umbara_canyon_y(fx, fz)
				if fy > 75.0:
					continue
				var fsc := rng.randf_range(1.45, 2.55)
				var fsy := fsc * rng.randf_range(0.92, 1.18)
				var fb := Basis.from_euler(Vector3(rng.randf_range(-0.06, 0.06), rng.randf() * TAU, rng.randf_range(-0.06, 0.06))).scaled(Vector3(fsc, fsy, fsc))
				grove_xfs.append(Transform3D(fb, Vector3(fx, fy - 1.5, fz)))
			var flora_mm := MultiMesh.new()
			flora_mm.transform_format = MultiMesh.TRANSFORM_3D
			flora_mm.mesh = flora_mesh
			flora_mm.instance_count = grove_xfs.size()
			for gi_u in range(grove_xfs.size()):
				flora_mm.set_instance_transform(gi_u, grove_xfs[gi_u])
			var flora_mmi := MultiMeshInstance3D.new()
			flora_mmi.name = "UmbaraBiolumForestAAA"
			flora_mmi.multimesh = flora_mm
			flora_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_surface_root.add_child(flora_mmi)
			_LodCells.split(flora_mmi, is_mob)

	# 4. Destructible AAA Blender 5.3 Umbaran Mobile Heavy Cannon (MHC) Spider-Tanks defending the Airbase!
	for mhc_i in range(4):
		var mhc_xzs := [
			Vector2(-225.0, -760.0),
			Vector2(235.0, -780.0),
			Vector2(-190.0, -1140.0),
			Vector2(205.0, -1160.0),
		]
		var mxz_u: Vector2 = mhc_xzs[mhc_i]
		var m_gy: float = _sample_umbara_canyon_y(mxz_u.x, mxz_u.y)
		var mhc_t := ExtendedTheaters.ReactorCoreTarget.new()
		mhc_t.name = "UmbaraMHC_%d" % mhc_i
		_surface_root.add_child(mhc_t)
		mhc_t.position = Vector3(mxz_u.x, m_gy + 16.0, mxz_u.y)
		mhc_t.setup_core("UMBARAN MHC %d" % (mhc_i + 1), "empire", 220.0, 32.0, Color(0.20, 0.92, 1.0), _vfx, false, true, true, "res://assets/env/umbara_mhc_aaa.glb", 78.0, -14.0)
		mhc_t.core_destroyed.connect(func(mn: String, wp: Vector3):
			if _hud != null:
				_hud.show_notice("%s DESTROYED!" % mn, Color(0.28, 0.92, 1.0), 3.0)
			_apply_objective_ticket_delta("empire", 8)
			if _vfx != null:
				_vfx.spawn_explosion(wp, 6.2, Color(0.28, 0.90, 1.0), true)
		)
		_enemy_units.append(mhc_t)
		_extra_subsystems.append(mhc_t)
		_radar_contacts.append({"node": mhc_t, "team": "enemy"})

	# 4b. 2 Rolling Republic HAVw A6 Juggernaut Clone Turbo Tanks + 4 501st TX-130 Saber Tanks assaulting Umbara!
	var p_fac_umb: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var umb_ground_cb := Callable(self, "_sample_umbara_canyon_y")
	var umb_rep_tgts: Array[Node3D] = _enemy_units if p_fac_umb != "empire" else _ally_units
	var umb_bombard_pts: Array[Vector3] = [
		Vector3(-225.0, _sample_umbara_canyon_y(-225.0, -760.0), -760.0),
		Vector3(235.0, _sample_umbara_canyon_y(235.0, -780.0), -780.0),
		Vector3(-190.0, _sample_umbara_canyon_y(-190.0, -1140.0), -1140.0),
		Vector3(205.0, _sample_umbara_canyon_y(205.0, -1160.0), -1160.0),
	]
	var umb_jugg_loops: Array = [
		{
			"name": "HAVw A6 JUGGERNAUT ALPHA",
			"speed": 19.5,
			"wps": [
				Vector3(-110.0, 0.0, -230.0),
				Vector3(-95.0, 0.0, -560.0),
				Vector3(120.0, 0.0, -640.0),
				Vector3(135.0, 0.0, -260.0),
			] as Array[Vector3],
		},
		{
			"name": "HAVw A6 JUGGERNAUT BRAVO",
			"speed": 18.0,
			"wps": [
				Vector3(145.0, 0.0, -390.0),
				Vector3(130.0, 0.0, -730.0),
				Vector3(-125.0, 0.0, -760.0),
				Vector3(-135.0, 0.0, -420.0),
			] as Array[Vector3],
		},
	]
	for ji in range(umb_jugg_loops.size()):
		var jd: Dictionary = umb_jugg_loops[ji]
		var jugg := TURBO_TANK_SCR.new() as Node3D
		_surface_root.add_child(jugg)
		jugg.call("setup", str(jd["name"]), "alliance", jd["wps"], 0.0, ji, _vfx, umb_ground_cb, umb_rep_tgts, _player, {
			"theater": "umbara",
			"cruise_speed": float(jd["speed"]),
			"loop_circuit": true,
			"headlights": true,
			"bombard_targets": umb_bombard_pts,
			"neutral_observer": SquadronState.explorer_mode,
		})
		jugg.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		if p_fac_umb == "empire":
			_enemy_units.append(jugg)
			_radar_contacts.append({"node": jugg, "team": "enemy"})
		else:
			_ally_units.append(jugg)
			_radar_contacts.append({"node": jugg, "team": "ally"})
		_vfx.register_target(jugg)

	var tx_umb_routes: Array = [
		[Vector2(-155.0, -470.0), Vector2(-175.0, -640.0), Vector2(-95.0, -720.0), Vector2(-80.0, -520.0)],
		[Vector2(160.0, -485.0), Vector2(180.0, -655.0), Vector2(100.0, -735.0), Vector2(85.0, -535.0)],
		[Vector2(-65.0, -560.0), Vector2(-135.0, -700.0), Vector2(-45.0, -775.0), Vector2(20.0, -620.0)],
		[Vector2(70.0, -575.0), Vector2(140.0, -715.0), Vector2(55.0, -790.0), Vector2(-15.0, -635.0)],
	]
	for txi in range(tx_umb_routes.size()):
		var tx_wps: Array[Vector3] = []
		for w2 in (tx_umb_routes[txi] as Array):
			var v2: Vector2 = w2 as Vector2
			tx_wps.append(Vector3(v2.x, _sample_umbara_canyon_y(v2.x, v2.y), v2.y))
		var tx_n := TX130_TANK_SCR.new() as Node3D
		_surface_root.add_child(tx_n)
		tx_n.call("setup", "501ST TX-130 SABER %d" % (txi + 1), "alliance", tx_wps, PI, 20 + txi, _vfx, umb_ground_cb, umb_rep_tgts, _player, SquadronState.explorer_mode, Color(0.24, 0.72, 0.92), 1.70)
		tx_n.call("set_ground_bombard_target", base_pos + Vector3(0.0, 26.0, 0.0))
		tx_n.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		if p_fac_umb == "empire":
			_enemy_units.append(tx_n)
			_radar_contacts.append({"node": tx_n, "team": "enemy"})
		else:
			_ally_units.append(tx_n)
			_radar_contacts.append({"node": tx_n, "team": "ally"})
		_vfx.register_target(tx_n)

	# 4c. 501st Legion Ground Recon Detachments (AT-RT Walkers, BARC Speeders, ISP Swamp Speeders) pushing toward Umbaran Airbase!
	var umb_recon_specs: Array = [
		["res://assets/env/atrt_walker_aaa.glb", Vector2(-120.0, -420.0), 11.5, 174.0],
		["res://assets/env/atrt_walker_aaa.glb", Vector2(125.0, -435.0), 11.5, -172.0],
		["res://assets/env/atrt_walker_aaa.glb", Vector2(-45.0, -510.0), 11.5, 178.0],
		["res://assets/env/atrt_walker_aaa.glb", Vector2(55.0, -525.0), 11.5, -176.0],
		["res://assets/env/barc_speeder_aaa.glb", Vector2(-185.0, -545.0), 12.5, 168.0],
		["res://assets/env/barc_speeder_aaa.glb", Vector2(190.0, -555.0), 12.5, -168.0],
		["res://assets/env/barc_speeder_aaa.glb", Vector2(-95.0, -615.0), 12.5, 174.0],
		["res://assets/env/barc_speeder_aaa.glb", Vector2(105.0, -625.0), 12.5, -174.0],
		["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(-145.0, -590.0), 16.5, 172.0],
		["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(145.0, -605.0), 16.5, -170.0],
		["res://assets/env/isp_swamp_speeder_aaa.glb", Vector2(10.0, -475.0), 16.5, 180.0],
	]
	for uri in range(umb_recon_specs.size()):
		var urs: Array = umb_recon_specs[uri]
		var ur_path: String = str(urs[0])
		if ResourceLoader.exists(ur_path):
			var uxz: Vector2 = urs[1] as Vector2
			var ur_n := _instantiate_raw_glb_scaled(ur_path, float(urs[2]), float(urs[3]), false)
			if ur_n != null:
				ur_n.name = "Umbara501stRecon_%d" % uri
				var uy_r: float = _sample_umbara_canyon_y(uxz.x, uxz.y)
				ur_n.position = Vector3(uxz.x, uy_r + (1.8 if ("barc" in ur_path or "isp" in ur_path) else -0.2), uxz.y)
				CinemaFX._disable_shadow_recursive(ur_n)
				_surface_root.add_child(ur_n)

	# 5. Sculpted AAA Umbaran Circular Airbase seated flush on the raised (0, -88, -950) plateau
	if ResourceLoader.exists("res://assets/env/umbara_airbase.glb"):
		var airbase := ShipCatalog.instantiate_glb("res://assets/env/umbara_airbase.glb", 380.0, 0.0, false)
		airbase.name = "UmbaraAirbase"
		var ab_aabb := ShipCatalog._calc_aabb(airbase)
		var ab_y := base_pos.y - 2.0 - (ab_aabb.position.y if ab_aabb.size.length_squared() > 0.01 else 0.0)
		airbase.position = Vector3(base_pos.x, ab_y, base_pos.z)
		CinemaFX._disable_shadow_recursive(airbase)
		_surface_root.add_child(airbase)
		CollisionBaker.attach_mesh_colliders(airbase, 2, false, 3.0)

	var base_light := OmniLight3D.new()
	base_light.light_color = Color(0.18, 0.90, 1.0)
	base_light.light_energy = 68.0
	base_light.omni_range = 760.0
	base_light.light_volumetric_fog_energy = 0.0
	base_light.shadow_enabled = false
	base_light.position = base_pos + Vector3(0.0, 74.0, 0.0)
	_surface_root.add_child(base_light)

	# 8. 4 Vivid Fiery Orange Air-Strike Volumetric Billow Plumes + Omni Illumination (replaces sphere lobes & billboard smoke!)
	var umb_plume_pts: Array[Vector3] = []
	for fi in range(fire_positions.size()):
		var fp: Vector3 = fire_positions[fi]
		umb_plume_pts.append(fp - Vector3(0.0, 22.0, 0.0))
		_vfx.spawn_explosion(fp + Vector3(0.0, 14.0, 0.0), 5.4, Color(1.0, 0.50, 0.12))
		var flt := OmniLight3D.new()
		flt.light_color = Color(1.0, 0.46, 0.14)
		flt.light_energy = 46.0
		flt.omni_range = 420.0
		flt.light_volumetric_fog_energy = 2.4
		flt.position = fp + Vector3(0.0, 28.0, 0.0)
		_surface_root.add_child(flt)
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		umb_plume_pts,
		[280.0, 310.0, 340.0, 260.0],
		[34.0, 38.0, 42.0, 32.0],
		Color(0.06, 0.07, 0.11),
		Color(1.0, 0.46, 0.12),
		Vector3(0.65, 0.0, 0.72),
		2012
	))

	_weather_gpu = CinemaFX.build_weather_particles("spores")
	_surface_root.add_child(_weather_gpu)

	# 9. Sweeping outpost SpotLight3D searchlights anchored around Umbaran airbase & ridges
	_umbara_searchlights.clear()
	var cone_sh := Shader.new()
	cone_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
uniform vec3 cone_col : source_color = vec3(0.22, 0.92, 1.0);
varying float v_along;
void vertex() {
	v_along = clamp(0.5 - VERTEX.y / 520.0, 0.0, 1.0);
}
void fragment() {
	float edge = pow(abs(dot(normalize(NORMAL), normalize(VIEW))), 1.45);
	float fade = (1.0 - smoothstep(0.05, 1.0, v_along)) * smoothstep(0.0, 0.04, v_along);
	ALBEDO = cone_col * edge * fade * 0.30;
	ALPHA = clamp(edge * fade * 0.32, 0.0, 0.38);
}
"""
	var sl_pos: Array = [
		[base_pos + Vector3(-135.0, 18.0, 75.0), Color(0.18, 0.94, 1.0), 0.0],
		[base_pos + Vector3(135.0, 18.0, -65.0), Color(0.32, 0.62, 1.0), 1.6],
		[Vector3(310.0, _sample_umbara_canyon_y(310.0, -480.0) + 18.0, -480.0), Color(0.20, 0.94, 1.0), 3.1],
		[Vector3(-310.0, _sample_umbara_canyon_y(-310.0, -560.0) + 18.0, -560.0), Color(0.34, 0.66, 1.0), 4.7],
	]
	for sld in sl_pos:
		var piv := Node3D.new()
		piv.position = sld[0]
		_surface_root.add_child(piv)
		var sl := SpotLight3D.new()
		sl.light_color = sld[1]
		sl.light_energy = 90.0
		sl.spot_range = 820.0
		sl.spot_angle = 19.0
		sl.spot_attenuation = 0.85
		sl.light_volumetric_fog_energy = 3.6
		sl.rotation_degrees = Vector3(58.0, 0.0, 0.0)
		piv.add_child(sl)
		var cm := CylinderMesh.new()
		cm.top_radius = 2.5; cm.bottom_radius = 74.0; cm.height = 520.0; cm.radial_segments = 16; cm.rings = 1; cm.cap_top = false; cm.cap_bottom = false
		var cmi := MeshInstance3D.new()
		cmi.name = "UmbaraSearchlightBeam"
		cmi.mesh = cm
		cmi.position = Vector3(0.0, 0.0, -260.0)
		cmi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		var cmat := ShaderMaterial.new(); cmat.shader = cone_sh; cmat.set_shader_parameter("cone_col", sld[1])
		cmi.material_override = cmat
		cmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		sl.add_child(cmi)
		_umbara_searchlights.append({"pivot": piv, "phase": float(sld[2])})

	# 10. Hero Clone Wars Air Action: 2 BTL-B Y-Wing bombers, LAAT gunship, Z-95, Umbaran fighter + AA tracers
	if ResourceLoader.exists("res://assets/env/cis_missile_frigate_aaa.glb"):
		var umb_mf: Node3D = ShipCatalog.instantiate_glb("res://assets/env/cis_missile_frigate_aaa.glb", 480.0, 22.0)
		umb_mf.position = Vector3(-420.0, 520.0, -1180.0)
		_apply_distant_atmo_ship(umb_mf, Color(0.08, 0.12, 0.24), 0.54, 0.46, 0.62)
		CinemaFX._disable_shadow_recursive(umb_mf)
		_surface_root.add_child(umb_mf)
		if _vulture_perches != null:
			_vulture_perches.populate_cis_capital(umb_mf, "res://assets/env/cis_missile_frigate_aaa.glb", 480.0, "vulture", 440.0)
	_spawn_distant_skybox_fleet(_surface_root, "UmbaraCIS", [
		["res://assets/fotg/munificent.glb", 1180.0, Vector3(-1680.0, 860.0, -3280.0), Vector3(4.0, 24.0, -4.0)],
		["res://assets/fotg/lucrehulk.glb", 1740.0, Vector3(1540.0, 980.0, -3960.0), Vector3(2.0, -32.0, 3.0)],
	], Color(0.08, 0.12, 0.24), 0.60, 0.52, 0.56)
	_add_hero_wingman("btlb_ywing", Vector3(-68.0, 146.0, 185.0), Vector3(-6.0, 12.0, -14.0), 1.0, _surface_root)
	_add_hero_wingman("btlb_ywing", Vector3(92.0, 134.0, 140.0), Vector3(-4.0, -10.0, 12.0), 1.0, _surface_root)
	var umb_laat := _add_hero_wingman("laat", Vector3(-130.0, 74.0, -20.0), Vector3(-2.0, 22.0, -8.0), 1.25, _surface_root)
	if umb_laat != null:
		var u_fac_p: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
		var ul_tgt := ExtendedTheaters.ReactorCoreTarget.new()
		ul_tgt.name = "UmbaraLaatTarget"
		umb_laat.add_child(ul_tgt)
		ul_tgt.setup_core("LAAT/i GUNSHIP", "alliance", 240.0, 12.5, Color(0.26, 0.88, 1.0), _vfx, false, true, true)
		var ul_ref: Node3D = umb_laat
		ul_tgt.core_destroyed.connect(func(n_ul: String, wp_ul: Vector3):
			if _vfx != null:
				_vfx.spawn_explosion(wp_ul, 4.6, Color(1.0, 0.54, 0.16), true)
			FlightAudio.play_explosion(false, wp_ul, 0.5)
			if is_instance_valid(ul_ref):
				ul_ref.visible = false
			_apply_objective_ticket_delta("alliance", 3)
			if u_fac_p == "empire":
				_player_score += 175
			if _hud != null:
				_hud.push_killfeed("%s DESTROYED (-3)" % n_ul, Color(1.0, 0.78, 0.30) if u_fac_p == "empire" else Color(1.0, 0.44, 0.34))
		)
		if u_fac_p == "empire":
			_enemy_units.append(ul_tgt)
			_radar_contacts.append({"node": ul_tgt, "team": "enemy"})
		else:
			_ally_units.append(ul_tgt)
			_radar_contacts.append({"node": ul_tgt, "team": "ally"})
	_add_hero_wingman("z95", Vector3(54.0, 118.0, 255.0), Vector3(4.0, -16.0, 18.0), 1.0, _surface_root)
	_add_hero_wingman("umbaran_fighter", Vector3(-28.0, 168.0, 88.0), Vector3(10.0, 160.0, -24.0), 1.0, _surface_root)
	for bi in range(10):
		var bx := -320.0 + float(bi) * 72.0
		var bz := -180.0 - float(bi % 4) * 145.0
		var b_dir := Vector3(rng.randf_range(-0.35, 0.35), rng.randf_range(0.32, 0.72), rng.randf_range(-0.55, 0.45)).normalized()
		var b_col := Color(0.18, 1.0, 0.48) if (bi % 2 == 0) else Color(0.22, 0.94, 1.0)
		_vfx.fire_bolt(Vector3(bx, -55.0 + float(bi % 3) * 42.0, bz), b_dir, 640.0, b_col, 1.40, 1.00, "empire", 0.0, false)

func _build_atollon_world() -> void:
	# Thrawn's Blockade: Interdictor Cruiser + AAA ISD-II, Arquitens, CR90 & XQ6 Imperial Staging Platform vs Phoenix Squadron!
	var isd_path_at: String = "res://assets/env/isd2_aaa.glb" if ResourceLoader.exists("res://assets/env/isd2_aaa.glb") else "res://assets/fotg/isd.glb"
	var arq_path_at: String = "res://assets/env/arquitens_aaa.glb" if ResourceLoader.exists("res://assets/env/arquitens_aaa.glb") else "res://assets/fotg/arquitens.glb"
	var cr90_path_at: String = "res://assets/env/cr90_aaa.glb" if ResourceLoader.exists("res://assets/env/cr90_aaa.glb") else "res://assets/fotg/cr90.glb"
	var isd_flank := ShipCatalog.instantiate_glb(isd_path_at, 880.0, -28.0)
	isd_flank.position = Vector3(720.0, 240.0, -1020.0)
	add_child(isd_flank)
	for ax in [-380.0, 320.0]:
		var arq := ShipCatalog.instantiate_glb(arq_path_at, 260.0, -16.0 if ax > 0 else 18.0)
		arq.position = Vector3(ax, 110.0, -560.0)
		add_child(arq)
	if ResourceLoader.exists("res://assets/env/xq6_platform_aaa.glb"):
		var xq6_at := ShipCatalog.instantiate_glb("res://assets/env/xq6_platform_aaa.glb", 460.0, 24.0)
		xq6_at.name = "AtollonXQ6Platform"
		xq6_at.position = Vector3(-720.0, 255.0, -780.0)
		add_child(xq6_at)
	var quasar := ShipCatalog.instantiate_glb("res://assets/og/quasar_fire.glb", 320.0, 154.0)
	quasar.position = Vector3(-560.0, 85.0, -260.0)
	add_child(quasar)
	var cr90 := ShipCatalog.instantiate_glb(cr90_path_at, 180.0, 168.0)
	cr90.position = Vector3(-240.0, 165.0, -140.0)
	add_child(cr90)
	_spawn_distant_skybox_fleet(self, "AtollonFleet", [
		[isd_path_at, 1480.0, Vector3(-1880.0, 440.0, -3150.0), Vector3(3.0, 28.0, -4.0)],
		[isd_path_at, 1560.0, Vector3(1960.0, 520.0, -3680.0), Vector3(4.0, -34.0, 5.0)],
		[isd_path_at, 1220.0, Vector3(240.0, 740.0, -4120.0), Vector3(2.0, -16.0, -3.0)],
	], Color(0.20, 0.24, 0.34), 0.46, 0.42, 0.68)
	_add_hero_wingman("ghost", Vector3(-68.0, 128.0, 250.0), Vector3(-6.0, 16.0, -18.0))
	_add_hero_wingman("awing", Vector3(72.0, 146.0, 220.0), Vector3(5.0, -20.0, 26.0))
	_add_hero_wingman("tie_defender", Vector3(38.0, 164.0, 115.0), Vector3(12.0, 162.0, -26.0))
	_vfx.spawn_explosion(Vector3(180.0, 185.0, -480.0), 5.2, Color(0.32, 0.88, 1.0))
	_vfx.spawn_explosion(Vector3(-120.0, 120.0, -320.0), 4.0, Color(1.0, 0.54, 0.14))

func _build_hoth_asteroids_world() -> void:
	# Episode V AAA Hoth Asteroid Field Chase: Exogorth Space Slug Cavern + Arch Canyons + 96 Hero Rocks + 2,200 MultiMesh Gravel + Volumetric Cold Space Dust + Death Squadron!
	_tumbling_asteroids.clear()
	_ast_shatter_shards.clear()
	_ast_pending_impacts.clear()
	var is_mob_ha: bool = CinemaFX.is_mobile_gfx()
	var cav_path: String = "res://assets/env/hoth_exogorth_cavern_asteroid.glb" if ResourceLoader.exists("res://assets/env/hoth_exogorth_cavern_asteroid.glb") else "res://assets/og/asteroid_cove.glb"
	var cove := ShipCatalog.instantiate_glb(cav_path, 520.0, 18.0)
	cove.name = "HothExogorthCavernTitan"
	cove.position = Vector3(-75.0, 82.0, -540.0)
	add_child(cove)
	var arch_path_ha: String = "res://assets/env/asteroid_aaa_arch_canyon.glb" if ResourceLoader.exists("res://assets/env/asteroid_aaa_arch_canyon.glb") else cav_path
	for ar_ha in [
		[Vector3(245.0, 138.0, -940.0), 440.0, -34.0],
		[Vector3(-340.0, 48.0, -1060.0), 390.0, 42.0],
	]:
		var arch_n := ShipCatalog.instantiate_glb(arch_path_ha, float(ar_ha[1]), float(ar_ha[2]))
		arch_n.position = ar_ha[0] as Vector3
		add_child(arch_n)

	var rock_glbs: Array[String] = [
		"res://assets/env/asteroid_aaa_mega.glb",
		"res://assets/env/asteroid_aaa_large.glb",
		"res://assets/env/asteroid_aaa_medium.glb",
		"res://assets/env/asteroid_aaa_small.glb",
	]
	var rng := RandomNumberGenerator.new()
	rng.seed = 198003
	var hero_rock_cnt: int = 58 if is_mob_ha else 96
	for i in range(hero_rock_cnt):
		var kind := i % rock_glbs.size()
		var ext := rng.randf_range(165.0, 275.0) if kind == 0 else (rng.randf_range(85.0, 150.0) if kind == 1 else (rng.randf_range(40.0, 80.0) if kind == 2 else rng.randf_range(18.0, 38.0)))
		var pos := Vector3(rng.randf_range(-1650.0, 1650.0), rng.randf_range(-380.0, 560.0), rng.randf_range(-1920.0, 440.0))
		if pos.distance_to(_player.spawn_pos) < 175.0 or pos.distance_to(cove.position) < 280.0:
			continue
		var rock := ShipCatalog.instantiate_glb(rock_glbs[kind], ext, rng.randf() * 360.0)
		rock.position = pos
		rock.rotation_degrees = Vector3(rng.randf() * 360.0, rng.randf() * 360.0, rng.randf() * 360.0)
		if is_mob_ha or i >= 36:
			CinemaFX._disable_shadow_recursive(rock)
		add_child(rock)
		var r_sb := AnimatableBody3D.new()
		r_sb.name = "SolidCollider"
		r_sb.sync_to_physics = false
		r_sb.collision_layer = 2
		r_sb.collision_mask = 0
		var r_cs := CollisionShape3D.new()
		var r_sp := SphereShape3D.new()
		r_sp.radius = ext * 0.44
		r_cs.shape = r_sp
		r_sb.add_child(r_cs)
		rock.add_child(r_sb)
		_tumbling_asteroids.append({
			"node": rock,
			"spin": Vector3(rng.randf_range(-0.18, 0.18), rng.randf_range(-0.22, 0.22), rng.randf_range(-0.16, 0.16)),
			"ext": ext,
			"respawn_t": 0.0,
		})

	# 2,200 GPU MultiMesh Chondrite Boulders & Ice-Gravel Shards (1 draw call, Episode V dense wall!)
	var grav_ha: String = "res://assets/env/asteroid_gravel_cluster.glb" if ResourceLoader.exists("res://assets/env/asteroid_gravel_cluster.glb") else "res://assets/env/asteroid_aaa_small.glb"
	if ResourceLoader.exists(grav_ha):
		var g_scn_ha := ResourceLoader.load(grav_ha) as PackedScene
		var g_mesh_ha: Mesh = null
		if g_scn_ha != null:
			var g_tmp_ha := g_scn_ha.instantiate() as Node3D
			if g_tmp_ha != null:
				g_mesh_ha = _LodCells.with_lods(ExtendedTheaters._bake_scene_to_array_mesh(g_tmp_ha))
				g_tmp_ha.queue_free()
		if g_mesh_ha != null:
			var g_cnt_ha: int = 620 if is_mob_ha else 2200
			var g_mm_ha := MultiMesh.new()
			g_mm_ha.transform_format = MultiMesh.TRANSFORM_3D
			g_mm_ha.mesh = g_mesh_ha
			g_mm_ha.instance_count = g_cnt_ha
			for gi in range(g_cnt_ha):
				var gx: float = rng.randf_range(-2400.0, 2400.0)
				var gy: float = rng.randf_range(-620.0, 780.0)
				var gz: float = rng.randf_range(-2550.0, 880.0)
				if Vector3(gx, gy, gz).distance_to(_player.spawn_pos) < 150.0:
					gz -= 280.0
				var gsc: float = rng.randf_range(0.65, 3.2)
				var gb := Basis.from_euler(Vector3(rng.randf() * TAU, rng.randf() * TAU, rng.randf() * TAU)).scaled(Vector3.ONE * gsc)
				g_mm_ha.set_instance_transform(gi, Transform3D(gb, Vector3(gx, gy, gz)))
			var g_mmi_ha := MultiMeshInstance3D.new()
			g_mmi_ha.name = "HothAsteroidBeltGravel"
			g_mmi_ha.multimesh = g_mm_ha
			g_mmi_ha.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(g_mmi_ha)
			_LodCells.split(g_mmi_ha, is_mob_ha)

	# 3D Volumetric Cold Blue-Slate Asteroid Belt Dust Nebula + Drifting Ice/Rock Motes
	add_child(CinemaFX.build_volumetric_weather_volume(
		"HothAsteroidDustNebula",
		Vector3(0.0, 100.0, -820.0),
		Vector3(6400.0, 920.0, 6400.0),
		{
			"top_col": Color(0.56, 0.72, 0.94),
			"mid_col": Color(0.24, 0.36, 0.56),
			"shadow_col": Color(0.06, 0.10, 0.18),
			"sun_tint": Color(0.86, 0.94, 1.0),
			"haze_col": Color(0.18, 0.28, 0.46),
			"sun_dir": Vector3(-0.84, 0.31, -0.44),
			"opacity": 0.34,
			"coverage": 0.54,
			"density_mult": 0.0017,
			"storm_darkening": 0.10,
			"sandstorm_strength": 0.80,
			"near_fade_start": 115.0,
			"near_fade_end": 340.0,
			"spawn_clear_pos": _player.spawn_pos,
			"spawn_clear_radius": 240.0,
			"wind_speed": 12.0,
			"godray_strength": 0.42,
			"seed_offset": Vector2(44.0, -68.0),
		}
	))
	_weather_gpu = CinemaFX.build_weather_particles("space_dust")
	add_child(_weather_gpu)

	# Pursuing Death Squadron Flanking ISD + Looming SSD Executor at the outer asteroid belt rim!
	if ResourceLoader.exists("res://assets/fotg/isd.glb"):
		var flank_isd := ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 880.0, 22.0)
		flank_isd.name = "DeathSquadronFlankISD"
		flank_isd.position = Vector3(-760.0, 310.0, -1180.0)
		CinemaFX._disable_shadow_recursive(flank_isd)
		add_child(flank_isd)
	_add_hero_wingman("falcon", Vector3(-52.0, 132.0, 260.0), Vector3(-6.0, 18.0, -28.0), 1.15)
	_add_hero_wingman("tie_fighter", Vector3(58.0, 154.0, 165.0), Vector3(12.0, 158.0, -26.0))
	_add_hero_wingman("tie_bomber", Vector3(-115.0, 178.0, 95.0), Vector3(8.0, -162.0, 18.0))
	_spawn_distant_skybox_fleet(self, "AsteroidFleet", [
		["res://assets/fotg/executor.glb", 2650.0, Vector3(-220.0, 640.0, -4250.0), Vector3(6.0, -14.0, 3.0)],
		["res://assets/fotg/isd.glb", 1420.0, Vector3(-1680.0, 560.0, -3050.0), Vector3(4.0, 24.0, -5.0)],
		["res://assets/fotg/isd.glb", 1580.0, Vector3(1740.0, 480.0, -3580.0), Vector3(3.0, -32.0, 4.0)],
	], Color(0.16, 0.22, 0.32), 0.48, 0.46, 0.64)
	_vfx.spawn_explosion(Vector3(145.0, 140.0, -320.0), 4.6, Color(1.0, 0.56, 0.14))

func _sample_terrain_y(wx: float, wz: float, size_val: float, amp: float, base_y: float) -> float:
	var h: float = CinemaFX._fbm(wx * 0.0018, wz * 0.0018) * amp * 1.4 - amp * 0.55
	h += (CinemaFX._fbm(wx * 0.0075 + 4.1, wz * 0.0075 - 2.3) - 0.5) * amp * 0.42
	var edge: float = clampf((Vector2(wx, wz).length() - size_val * 0.25) / (size_val * 0.25), 0.0, 1.0)
	h += edge * edge * amp * 1.65
	return base_y + h

func _build_jakku_contrail(p_top: Vector3, c1: Vector3, c2: Vector3, p_tip: Vector3) -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 24
	var pts: Array[Vector3] = []
	for i in range(segs + 1):
		var t: float = float(i) / float(segs)
		pts.append(_geo_bezier(p_top, c1, c2, p_tip, t))
	for i in range(segs):
		var t0: float = float(i) / float(segs)
		var t1: float = float(i + 1) / float(segs)
		var a: Vector3 = pts[i]
		var b: Vector3 = pts[i + 1]
		var tang: Vector3 = (b - a).normalized()
		var ref_v: Vector3 = Vector3.UP if absf(tang.y) < 0.90 else Vector3.RIGHT
		var s_a: Vector3 = tang.cross(ref_v).normalized()
		var s_b: Vector3 = tang.cross(s_a).normalized()
		# SKY_CONTRAIL_SHADER flips UV.y: UV.y=1 -> along=0 (hot wreck tip), UV.y=0 -> along=1 (wide upper smoke tail)
		var hw0: float = lerpf(265.0, 62.0, pow(t0, 0.68))
		var hw1: float = lerpf(265.0, 62.0, pow(t1, 0.68))
		var s_c: Vector3 = (s_a * 0.5 + s_b * 0.866025).normalized()
		var s_d: Vector3 = (-s_a * 0.5 + s_b * 0.866025).normalized()
		for side in [s_a, s_c, s_d]:
			var sv: Vector3 = side as Vector3
			st.set_uv(Vector2(0.0, t0)); st.add_vertex(a - sv * hw0)
			st.set_uv(Vector2(1.0, t0)); st.add_vertex(a + sv * hw0)
			st.set_uv(Vector2(1.0, t1)); st.add_vertex(b + sv * hw1)
			st.set_uv(Vector2(0.0, t0)); st.add_vertex(a - sv * hw0)
			st.set_uv(Vector2(1.0, t1)); st.add_vertex(b + sv * hw1)
			st.set_uv(Vector2(0.0, t1)); st.add_vertex(b - sv * hw1)

	var mi := MeshInstance3D.new()
	mi.name = "JakkuISDContrailPlume"
	mi.mesh = st.commit()
	var cmat := ShaderMaterial.new()
	cmat.shader = CinemaFX._contrail_shader
	cmat.set_shader_parameter("smoke_col", Color(0.075, 0.062, 0.058))
	cmat.set_shader_parameter("ember_col", Color(1.0, 0.56, 0.16))
	cmat.set_shader_parameter("haze_col", Color(0.86, 0.70, 0.48))
	mi.material_override = cmat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.custom_aabb = AABB(Vector3(-1200.0, 100.0, -3600.0), Vector3(3600.0, 2000.0, 2800.0))
	return mi

func _sample_jakku_dune_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var base_y: float = -135.0
	# Multi-octave asymmetric ridged barchan desert dunes oriented diagonally across the low golden sun
	var u: float = wx * 0.78 + wz * 0.62
	var v: float = -wx * 0.62 + wz * 0.78
	var warp: float = (CinemaFX._fbm(wx * 0.0011 + 1.7, wz * 0.0011 - 2.4) - 0.5) * 420.0
	var warp2: float = (CinemaFX._fbm(u * 0.0022 - 3.1, v * 0.0014 + 1.8) - 0.5) * 145.0
	var ph: float = fposmod((u + warp) * 0.0034, 1.0)
	# Asymmetric barchan profile: long windward ramp (0..0.74), sharp wind-carved leeward slip-face (0.74..1.0)
	var barchan: float = pow(ph / 0.74, 1.35) if ph < 0.74 else pow((1.0 - ph) / 0.26, 1.85)
	var ph2: float = fposmod((u * 0.55 - v * 0.42 + warp2) * 0.0052 + 0.37, 1.0)
	var sub_dune: float = pow(ph2 / 0.70, 1.25) if ph2 < 0.70 else pow((1.0 - ph2) / 0.30, 1.70)
	# Wind-scoured flat alkali/sand basins vs sweeping tall dune fields
	var flat_mask: float = clampf(CinemaFX._fbm(wx * 0.00085 + 5.2, wz * 0.00085 - 3.7) * 1.48 - 0.18, 0.26, 1.0)
	var micro_ripple: float = (CinemaFX._fbm(u * 0.011 + 4.1, v * 0.006 - 2.3) - 0.5) * 9.5
	var h: float = (barchan * 44.0 + sub_dune * 18.0 - 24.0) * flat_mask + micro_ripple
	# Broad desert horizon rise along outer vista margins
	var rad_d: float = Vector2(wx, wz + 600.0).length()
	var edge: float = clampf((rad_d - 2200.0) / 2100.0, 0.0, 1.0)
	h += edge * edge * 92.0

	# Plowed impact furrow & raised ejecta sand berms trailing into crashed ISD Inflictor (-560, -740)
	var furrow_p := Vector2(wx + 560.0, wz + 740.0)
	var f_along: float = furrow_p.x * 0.64 + furrow_p.y * 0.77
	var f_cross: float = absf(-furrow_p.x * 0.77 + furrow_p.y * 0.64)
	if f_along > -260.0 and f_along < 640.0 and f_cross < 340.0:
		var along_env: float = clampf(1.0 - absf(f_along - 160.0) / 480.0, 0.0, 1.0)
		var trench_k: float = exp(-pow(f_cross / 115.0, 2.0))
		var berm_k: float = exp(-pow((f_cross - 175.0) / 62.0, 2.0))
		h += (-18.0 * trench_k + 22.0 * berm_k) * along_env

	# Deformed blast & wreckage impact craters around JakkuWreckRibs_0..2 & foreground graveyard floor
	for cr in [
		[Vector2(360.0, -380.0), 145.0, 14.0],
		[Vector2(720.0, -920.0), 155.0, 15.0],
		[Vector2(180.0, -1180.0), 130.0, 13.0],
		[Vector2(-105.0, 60.0), 115.0, 11.5],
		[Vector2(195.0, -85.0), 120.0, 12.0],
	]:
		var cd: float = Vector2(wx, wz).distance_to(cr[0] as Vector2)
		var crad: float = float(cr[1])
		if cd < crad:
			var ct: float = cd / crad
			var cdep: float = float(cr[2])
			h += -cdep * exp(-ct * ct * 4.8) + cdep * 0.45 * exp(-pow((ct - 0.70) / 0.19, 2.0))

	# Smoothly flatten crash basin under JakkuInflictorISD's horizontal JakkuSandDrift apron for flush seating!
	var inf_d: float = Vector2(wx + 560.0, wz + 740.0).length()
	if inf_d < 780.0:
		var seat_t: float = 1.0 - clampf((inf_d - 420.0) / 360.0, 0.0, 1.0)
		seat_t = seat_t * seat_t * (3.0 - 2.0 * seat_t)
		h = lerpf(h, -10.0, seat_t)

	return base_y + h

func _build_jakku_world() -> void:
	# Battlefront / TFA Graveyard of Giants (v0.21.0): 20 km x 20 km real-world Rub' al Khali / Liwa Oasis
	# 16-bit DEM + AI-upscaled Star Wars macro-satellite albedo + 4-level GPU Geometry Clipmap mega-terrain,
	# film-reference Blender crashed ISD Inflictor (jakku_crashed_isd.glb), atmospheric distant Ravager SSD
	# & plunging ISD, 3 sculpted wreck ribs, outer-sector wreckage landmarks across the vast dune sea,
	# volumetric downwind smoke plumes & 12 low golden dust wisps.
	_jakku_fire_lights.clear()
	_jakku_aa_origins.clear()
	_jakku_aa_cd = 0.25
	_jakku_t = 0.0
	_realworld_terrain = null

	var rw_jakku: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_jakku.name = "JakkuRealWorldTerrain"
	_surface_root.add_child(rw_jakku)
	rw_jakku.call("setup", {
		"dem_path": "res://assets/terrain/dem/jakku_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/jakku_macro_albedo.jpg",
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -600.0),
		"h_min": -190.0,
		"h_max": 40.0,
		"biome": "desert",
		"cast_shadow": true,
		"base_col": Color(0.78, 0.60, 0.38),
		"cliff_col": Color(0.50, 0.36, 0.24),
		"accent_col": Color(0.92, 0.78, 0.54),
		"ambient_col": Color(0.36, 0.36, 0.42),
		"haze_col": Color(0.86, 0.70, 0.50),
		"macro_tint": Color(1.06, 1.02, 0.96),
		"macro_strength": 0.80,
		"detail_strength": 0.88,
		"strata_strength": 0.22,
		"haze_start": 4600.0,
		"haze_end": 17500.0,
		"haze_strength": 0.50,
	})
	_realworld_terrain = rw_jakku
	if _player != null:
		rw_jakku.call("update_camera_anchor", _player.position)

	var j_prof: Dictionary = CinemaFX.get_theater_profile("jakku")
	var j_sun: Vector3 = (j_prof.get("sun_dir", Vector3(-0.62, 0.22, -0.75)) as Vector3).normalized()
	# 3D Volumetric Sunlit Golden-Tan Jakku Desert Duststorm (replaces flat billboards!)
	_surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
		"JakkuVolumetricDuststorm",
		Vector3(0.0, -45.0, -760.0),
		Vector3(13000.0, 290.0, 13000.0),
		{
			"top_col": Color(0.92, 0.76, 0.52),
			"mid_col": Color(0.68, 0.52, 0.34),
			"shadow_col": Color(0.26, 0.18, 0.12),
			"sun_tint": Color(1.0, 0.90, 0.70),
			"haze_col": Color(0.72, 0.56, 0.38),
			"sun_dir": j_sun,
			"opacity": 0.42,
			"coverage": 0.56,
			"density_mult": 0.0020,
			"storm_darkening": 0.08,
			"sandstorm_strength": 0.92,
			"near_fade_start": 95.0,
			"near_fade_end": 265.0,
			"hero_clear_pos": Vector3(-560.0, -70.0, -740.0),
			"hero_clear_radius": 320.0,
			"hero_clear_strength": 0.42,
			"spawn_clear_pos": Vector3(0.0, 100.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 46.0,
			"godray_strength": 0.40,
			"seed_offset": Vector2(27.0, 81.0),
		}
	))
	_weather_gpu_aux = CinemaFX.build_weather_particles("sandstorm")
	_surface_root.add_child(_weather_gpu_aux)
	# Proposal B: High sun-bleached desert cumulus islands & wispy cirrus streaks over the 20 km Graveyard of Giants
	_surface_root.add_child(CinemaFX.build_sky_cumulus_layer({
		"top": Color(1.0, 0.96, 0.88),
		"mid": Color(0.92, 0.82, 0.66),
		"shadow": Color(0.56, 0.46, 0.36),
		"sun_tint": Color(1.0, 0.92, 0.76),
		"haze": Color(0.94, 0.80, 0.56),
		"sun_dir": j_sun,
		"box_center": Vector3(0.0, 620.0, -640.0),
		"box_size": Vector3(18000.0, 620.0, 18000.0),
		"opacity": 0.66,
		"coverage": 0.50,
		"density_mult": 0.012,
		"storm_darkening": 0.06,
		"layered_sky_strength": 1.0,
		"godray_strength": 0.34,
	}, 181))

	# Scattered wind-carved desert rock ridges & sandstone outcrops clear of the central graveyard & Inflictor apron
	for jr in [
		[Vector3(1380.0, 0.0, -1080.0), 560.0, 38.0],
		[Vector3(-1680.0, 0.0, -1380.0), 620.0, 112.0],
		[Vector3(920.0, 0.0, -320.0), 210.0, -64.0],
		[Vector3(-1160.0, 0.0, -80.0), 240.0, 148.0],
		[Vector3(540.0, 0.0, -1520.0), 320.0, 18.0],
	]:
		var jp: Vector3 = jr[0] as Vector3
		var jext: float = float(jr[1])
		var jrock: Node3D = ShipCatalog.instantiate_glb("res://assets/env/desert_rocks.glb", jext, float(jr[2]), false)
		ShipCatalog.apply_albedo_skin(jrock, "res://assets/terrain/tatooine_sand.jpg", Color(0.96, 0.82, 0.58))
		var jaabb: AABB = ShipCatalog._calc_aabb(jrock)
		var jty: float = _sample_jakku_dune_y(jp.x, jp.z)
		jrock.position = Vector3(jp.x, jty - 0.14 * jext - (jaabb.position.y if jaabb.size.length_squared() > 0.01 else -jext * 0.4), jp.z)
		_surface_root.add_child(jrock)

	# 1. Hero Film-Reference Crashed ISD Inflictor (jakku_crashed_isd.glb, 1350m, left-foreground matching TFA ref!)
	#    Loaded raw so JakkuSandDrift preserves its authored golden sand apron while JakkuISDHull/Superstructure
	#    receive weathered darker Imperial steel tint (Color(0.56, 0.53, 0.50), rough=0.88, metal=0.24).
	var inf_xz := Vector2(-560.0, -740.0)
	var inf_ground_y: float = _sample_jakku_dune_y(inf_xz.x, inf_xz.y)
	for off_v in [Vector2(-240.0, 0.0), Vector2(240.0, 0.0), Vector2(0.0, -240.0), Vector2(0.0, 240.0)]:
		var ov: Vector2 = off_v as Vector2
		inf_ground_y = minf(inf_ground_y, _sample_jakku_dune_y(inf_xz.x + ov.x, inf_xz.y + ov.y))
	if ResourceLoader.exists("res://assets/env/jakku_crashed_isd.glb"):
		var inflictor: Node3D = _instantiate_raw_glb_scaled("res://assets/env/jakku_crashed_isd.glb", 1350.0, 0.0, false)
		if inflictor != null:
			inflictor.name = "JakkuInflictorISD"
			# Sink forward ~46% of the pitched 1350m real-mesh ISD prow deeply into the real Jakku dunes
			# so the bow plunges underground while the colossal dead ion thruster bells rest heavy over the sand!
			inflictor.position = Vector3(inf_xz.x, inf_ground_y - 165.0, inf_xz.y)
			inflictor.rotation_degrees = Vector3.ZERO
			_apply_jakku_isd_weathered_tint(inflictor)
			_surface_root.add_child(inflictor)
	elif ResourceLoader.exists("res://assets/fotg/isd.glb"):
		var inf_fb: Node3D = ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 1350.0, 0.0, false)
		inf_fb.name = "JakkuInflictorISD"
		inf_fb.position = Vector3(inf_xz.x, inf_ground_y + 95.0, inf_xz.y)
		inf_fb.rotation_degrees = Vector3(26.0, 38.0, -14.0)
		_tint_hull_materials(inf_fb, Color(0.56, 0.53, 0.50), 0.88, 0.24)
		_surface_root.add_child(inf_fb)

	var inf_lt := OmniLight3D.new()
	inf_lt.name = "JakkuInflictorFireLight"
	inf_lt.light_color = Color(1.0, 0.46, 0.12)
	inf_lt.light_energy = 16.0
	inf_lt.omni_range = 240.0
	inf_lt.light_volumetric_fog_energy = 0.0
	inf_lt.position = Vector3(-420.0, inf_ground_y + 110.0, -560.0)
	_surface_root.add_child(inf_lt)
	_jakku_fire_lights.append({"light": inf_lt, "base": 16.0, "phase": 0.4})

	# 2. Monumental Distant SSD Ravager Silhouette Far Right-Background (>= 2000m lateral separation from Inflictor!)
	if ResourceLoader.exists("res://assets/fotg/executor.glb"):
		var ravager: Node3D = ShipCatalog.instantiate_glb("res://assets/fotg/executor.glb", 2400.0, 0.0, false)
		ravager.name = "JakkuRavagerSSD"
		ravager.position = Vector3(1720.0, -78.0, -2380.0)
		ravager.rotation_degrees = Vector3(14.0, -68.0, 6.0)
		_apply_distant_atmo_ship(ravager, Color(0.88, 0.74, 0.52), 0.54, 0.42, 0.74)
		CinemaFX._disable_shadow_recursive(ravager)
		_surface_root.add_child(ravager)

	# 3. Three Well-Spaced Film-Reference Curved Hull Wreck Ribs & KDY Engine Bells (jakku_wreck_ribs.glb)
	#    Seated strictly flush inside sculpted blast craters with local slope conformance.
	var rib_specs: Array = [
		[Vector2(360.0, -380.0), 175.0, 28.0],
		[Vector2(720.0, -920.0), 170.0, -46.0],
		[Vector2(180.0, -1180.0), 145.0, 142.0],
	]
	if ResourceLoader.exists("res://assets/env/jakku_wreck_ribs.glb"):
		for ri in range(rib_specs.size()):
			var rsp: Array = rib_specs[ri]
			var rxz: Vector2 = rsp[0] as Vector2
			var rext: float = float(rsp[1])
			var ryaw: float = float(rsp[2])
			var ribs: Node3D = ShipCatalog.instantiate_glb("res://assets/env/jakku_wreck_ribs.glb", rext, ryaw, false)
			ribs.name = "JakkuWreckRibs_%d" % ri
			var raabb: AABB = ShipCatalog._calc_aabb(ribs)
			var rty: float = _sample_jakku_dune_y(rxz.x, rxz.y)
			var eps: float = rext * 0.24
			var hy_px: float = _sample_jakku_dune_y(rxz.x + eps, rxz.y)
			var hy_nx: float = _sample_jakku_dune_y(rxz.x - eps, rxz.y)
			var hy_pz: float = _sample_jakku_dune_y(rxz.x, rxz.y + eps)
			var hy_nz: float = _sample_jakku_dune_y(rxz.x, rxz.y - eps)
			var slope_roll: float = clampf(rad_to_deg(atan2(hy_px - hy_nx, 2.0 * eps)), -6.5, 6.5)
			var slope_pitch: float = clampf(rad_to_deg(atan2(hy_nz - hy_pz, 2.0 * eps)), -6.5, 6.5)
			ribs.rotation_degrees = Vector3(slope_pitch, 0.0, slope_roll)
			var min_edge_y: float = minf(rty, minf(minf(hy_px, hy_nx), minf(hy_pz, hy_nz)))
			var seat_y: float = lerpf(rty, min_edge_y, 0.35) - raabb.position.y - 1.8
			ribs.position = Vector3(rxz.x, seat_y, rxz.y)
			_surface_root.add_child(ribs)

			_jakku_aa_origins.append(Vector3(rxz.x, rty + 26.0, rxz.y))
			var wlt := OmniLight3D.new()
			wlt.name = "JakkuWreckFireLight_%d" % ri
			wlt.light_color = Color(1.0, 0.46, 0.12)
			wlt.light_energy = 12.0
			wlt.omni_range = 140.0
			wlt.light_volumetric_fog_energy = 0.0
			wlt.position = Vector3(rxz.x, rty + 22.0, rxz.y + 12.0)
			_surface_root.add_child(wlt)
			_jakku_fire_lights.append({"light": wlt, "base": 12.0, "phase": float(ri) * 1.7 + 1.1})

	# Two weathered dark AT-AT hulks at authentic canon walker scale (~38-40m) on outer desert flanks
	var atat_specs: Array = [
		[Vector2(-1380.0, -420.0), 38.0, Vector3(6.0, 128.0, -10.0)],
		[Vector2(1160.0, -760.0), 40.0, Vector3(-4.0, -138.0, 8.0)],
	]
	for j_at in atat_specs:
		var axz: Vector2 = j_at[0] as Vector2
		var aext: float = float(j_at[1])
		var jat: Node3D = ShipCatalog.instantiate_glb("res://assets/fotg/atat.glb", aext, 0.0, false)
		jat.rotation_degrees = j_at[2] as Vector3
		_tint_hull_materials(jat, Color(0.28, 0.25, 0.23), 0.76, 0.24)
		var aaabb: AABB = ShipCatalog._calc_aabb(jat)
		var aty: float = _sample_jakku_dune_y(axz.x, axz.y)
		jat.position = Vector3(axz.x, aty - 0.06 * aext - (aaabb.position.y if aaabb.size.length_squared() > 0.01 else -aext * 0.45), axz.y)
		_surface_root.add_child(jat)
		_jakku_aa_origins.append(Vector3(axz.x, aty + 42.0, axz.y))

	_jakku_aa_origins.append(Vector3(-420.0, inf_ground_y + 120.0, -560.0))

	# 4. Plunging Burning Star Destroyer descending slowly across the golden Jakku sky trailing thick smoke!
	var fall_pos := Vector3(1080.0, 620.0, -1820.0)
	_jakku_plunge_origin = fall_pos
	_jakku_plunge_t = 0.0
	var falling: Node3D = ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 760.0, -14.0, false)
	falling.name = "JakkuPlungingISD"
	falling.position = fall_pos
	falling.rotation_degrees = Vector3(34.0, -32.0, -22.0)
	_apply_distant_atmo_ship(falling, Color(0.86, 0.70, 0.48), 0.28, 0.32, 0.80)
	CinemaFX._disable_shadow_recursive(falling)
	_surface_root.add_child(falling)
	_jakku_plunging_isd = falling

	# Live Battle of Jakku Ground Walkers advancing around the Graveyard of Giants!
	var p_fac_jk: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var jk_ground_cb := Callable(self, "_sample_jakku_dune_y")
	var jk_tgts: Array[Node3D] = _ally_units if p_fac_jk != "empire" else _enemy_units
	var jk_walker_specs: Array = [
		["atat", "AT-AT Jakku Vanguard 1", [Vector3(-120.0, 0.0, -480.0), Vector3(260.0, 0.0, -820.0)], 32.0],
		["atat", "AT-AT Jakku Vanguard 2", [Vector3(540.0, 0.0, -640.0), Vector3(140.0, 0.0, -1040.0)], -135.0],
		["atst", "AT-ST Scavenger Hunter 1", [Vector3(180.0, 0.0, -280.0), Vector3(-220.0, 0.0, -520.0)], -68.0],
		["atst", "AT-ST Scavenger Hunter 2", [Vector3(-340.0, 0.0, -240.0), Vector3(120.0, 0.0, -460.0)], 52.0],
	]
	for jwi in range(jk_walker_specs.size()):
		var jws: Array = jk_walker_specs[jwi]
		var jw_n := SCARIF_WALKER_SCR.new() as Node3D
		var jwps: Array[Vector3] = []
		for jpt in (jws[2] as Array):
			jwps.append(jpt as Vector3)
		_surface_root.add_child(jw_n)
		jw_n.call("setup", str(jws[0]), str(jws[1]), "empire", jwps, deg_to_rad(float(jws[3])), jwi + 60, _vfx, jk_ground_cb, -999.0, Callable(), jk_tgts, _player, SquadronState.explorer_mode)
		jw_n.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		_vfx.register_target(jw_n)
		_scarif_walkers.append(jw_n)
		if p_fac_jk != "empire":
			_enemy_units.append(jw_n)
			_radar_contacts.append({"node": jw_n, "team": "enemy"})
		else:
			_ally_units.append(jw_n)
			_radar_contacts.append({"node": jw_n, "team": "ally"})
	_surface_root.add_child(_build_jakku_contrail(
		Vector3(1860.0, 1520.0, -3040.0),
		Vector3(1540.0, 1160.0, -2540.0),
		Vector3(1275.0, 845.0, -2140.0),
		fall_pos + Vector3(16.0, -10.0, 28.0)
	))
	# Fiery orange-white ventral hull breach glow streaming beneath plunging ISD
	var breach_sh := Shader.new()
	breach_sh.code = JAKKU_BREACH_GLOW_SHADER
	for b_spec in [
		[fall_pos + Vector3(18.0, -34.0, 68.0), 175.0, 4.6],
		[fall_pos + Vector3(-28.0, -22.0, 18.0), 125.0, 3.8],
	]:
		var b_mat := ShaderMaterial.new()
		b_mat.shader = breach_sh
		b_mat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.74))
		b_mat.set_shader_parameter("fire_col", Color(1.0, 0.44, 0.10))
		b_mat.set_shader_parameter("intensity", float(b_spec[2]))
		var bq := QuadMesh.new()
		var bsz: float = float(b_spec[1])
		bq.size = Vector2(bsz, bsz)
		var bmi := MeshInstance3D.new()
		bmi.name = "JakkuPlungingBreachGlow"
		bmi.mesh = bq
		bmi.material_override = b_mat
		bmi.position = b_spec[0] as Vector3
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(bmi)

	var flt_isd := OmniLight3D.new()
	flt_isd.light_color = Color(1.0, 0.52, 0.14)
	flt_isd.light_energy = 72.0
	flt_isd.omni_range = 540.0
	flt_isd.light_volumetric_fog_energy = 0.0
	flt_isd.position = fall_pos + Vector3(24.0, -38.0, 85.0)
	_surface_root.add_child(flt_isd)
	_jakku_fire_lights.append({"light": flt_isd, "base": 72.0, "phase": 5.2})

	# Initial live upward AA orange-red blaster bolts fired from ground wreck sites
	for ai in range(_jakku_aa_origins.size()):
		var ao: Vector3 = _jakku_aa_origins[ai]
		var aim_x: float = 0.36 if ao.x < 0.0 else -0.36
		var ad: Vector3 = Vector3(aim_x + sin(float(ai) * 2.1) * 0.14, 0.84, -0.34).normalized()
		_vfx.fire_bolt(ao + ad * (35.0 + float(ai % 3) * 40.0), ad, 640.0, Color(1.0, 0.34, 0.10), 1.45, 1.05, "empire", 0.0, false)

	# 5. Volumetric multi-puff smoke plumes drifting dramatically downwind across the golden dunes
	var rib0_y: float = _sample_jakku_dune_y(360.0, -380.0)
	var rib1_y: float = _sample_jakku_dune_y(720.0, -920.0)
	var rav_y: float = _sample_jakku_dune_y(1520.0, -2160.0)
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[
			Vector3(-485.0, inf_ground_y + 92.0, -680.0),
			Vector3(360.0, rib0_y + 10.0, -380.0),
			Vector3(720.0, rib1_y + 12.0, -920.0),
			Vector3(1520.0, rav_y + 20.0, -2160.0),
		],
		[440.0, 245.0, 310.0, 560.0],
		[40.0, 22.0, 28.0, 54.0],
		Color(0.11, 0.10, 0.095),
		Color(1.0, 0.46, 0.10),
		Vector3(1.0, 0.0, 0.35),
		1662
	))
	_weather_gpu = CinemaFX.build_weather_particles("embers")
	_surface_root.add_child(_weather_gpu)
	_vfx.spawn_explosion(fall_pos + Vector3(20.0, -34.0, 75.0), 6.8, Color(1.0, 0.52, 0.14))
	_vfx.spawn_explosion(Vector3(-420.0, inf_ground_y + 105.0, -560.0), 4.8, Color(1.0, 0.46, 0.10))
	_vfx.spawn_explosion(Vector3(365.0, rib0_y + 22.0, -375.0), 3.6, Color(1.0, 0.44, 0.10))
	_add_hero_wingman("xwing", Vector3(-72.0, 106.0, 225.0), Vector3(-5.0, 14.0, -22.0), 1.0, _surface_root)
	_add_hero_wingman("tie_interceptor", Vector3(78.0, 132.0, 180.0), Vector3(7.0, 158.0, -24.0), 1.0, _surface_root)

	# 6. Outer-Sector 20 km Desert Graveyard Wrecks (downed Rebel CR90, Nebulon-B, distant wreck ribs & dune hulks)
	var outer_wrecks: Array = [
		["res://assets/fotg/cr90.glb", Vector2(-3150.0, -2420.0), 220.0, Vector3(11.0, 54.0, -16.0), "JakkuOuterCR90Wreck"],
		["res://assets/fotg/nebulon-b.glb", Vector2(3620.0, -3180.0), 340.0, Vector3(-14.0, -42.0, 22.0), "JakkuOuterNebulonWreck"],
		["res://assets/env/jakku_wreck_ribs.glb", Vector2(-2840.0, 1620.0), 195.0, Vector3(4.0, -62.0, 5.0), "JakkuOuterRibsWest"],
		["res://assets/env/jakku_wreck_ribs.glb", Vector2(3180.0, 1140.0), 185.0, Vector3(-3.0, 118.0, -4.0), "JakkuOuterRibsEast"],
		["res://assets/fotg/atat.glb", Vector2(4420.0, -1580.0), 42.0, Vector3(5.0, -112.0, -14.0), "JakkuOuterATATHulk"],
	]
	for ow in outer_wrecks:
		var ow_p: String = str(ow[0])
		if not ResourceLoader.exists(ow_p):
			continue
		var ow_xz: Vector2 = ow[1] as Vector2
		var ow_ext: float = float(ow[2])
		var ow_n: Node3D = ShipCatalog.instantiate_glb(ow_p, ow_ext, 0.0, false)
		ow_n.name = str(ow[4])
		ow_n.rotation_degrees = ow[3] as Vector3
		_tint_hull_materials(ow_n, Color(0.46, 0.43, 0.39), 0.84, 0.24)
		var ow_aabb: AABB = ShipCatalog._calc_aabb(ow_n)
		var ow_y: float = _sample_jakku_dune_y(ow_xz.x, ow_xz.y)
		ow_n.position = Vector3(ow_xz.x, ow_y - 0.10 * ow_ext - (ow_aabb.position.y if ow_aabb.size.length_squared() > 0.01 else -ow_ext * 0.35), ow_xz.y)
		CinemaFX._disable_shadow_recursive(ow_n)
		_surface_root.add_child(ow_n)

	# 7. Jakku AAA Graveyard Director (seamless Inflictor sand apron, real 41k-tri Executor Ravager,
	#    Niima Outpost, dune sand-veil ribbons, sun shafts, scavenger weld arcs & desert transports)
	_jakku_director = JAKKU_DIRECTOR_SCR.new() as Node3D
	_jakku_director.name = "JakkuDirector"
	_surface_root.add_child(_jakku_director)
	_jakku_director.call("setup", self, _surface_root, _vfx, Callable(self, "_sample_jakku_dune_y"))


func _sample_tatooine_canyon_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	return -153.2


func _build_tatooine_world() -> void:
	# Tatooine: Beggar's Canyon (v0.21.0): 20 km x 20 km real-world Canyonlands / Labyrinth Gorge + Upheaval Dome
	# 16-bit DEM (500 m true vertical canyon relief) + AI-upscaled bone-dry Episode IV satellite macro-albedo
	# + 4-level GPU Geometry Clipmap, Twin Suns (Tatoo I & Tatoo II), Mos Eisley & Moisture Farm canyon-rim
	# outposts, sandstone canyon rock formations, patrolling rigged AT-AT & AT-ST walkers, and distant ISDs.
	_scarif_walkers.clear()
	_realworld_terrain = null

	var rw_tat: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_tat.name = "TatooineRealWorldTerrain"
	_surface_root.add_child(rw_tat)
	rw_tat.call("setup", {
		"dem_path": "res://assets/terrain/dem/tatooine_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/tatooine_macro_albedo.jpg",
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -600.0),
		"h_min": -180.0,
		"h_max": 320.0,
		"biome": "canyon",
		"cast_shadow": true,
		"base_col": Color(0.82, 0.64, 0.42),
		"cliff_col": Color(0.60, 0.34, 0.22),
		"accent_col": Color(0.88, 0.56, 0.34),
		"ambient_col": Color(0.42, 0.32, 0.22),
		"haze_col": Color(0.88, 0.76, 0.62),
		"macro_strength": 0.78,
		"detail_strength": 0.88,
		"strata_strength": 0.68,
		"strata_freq": 0.085,
		"haze_start": 4600.0,
		"haze_end": 17500.0,
		"haze_strength": 0.50,
	})
	_realworld_terrain = rw_tat
	if _player != null:
		rw_tat.call("update_camera_anchor", _player.position)

	var t_prof: Dictionary = CinemaFX.get_theater_profile("tatooine")
	var t_sun: Vector3 = (t_prof.get("sun_dir", Vector3(-0.56, 0.18, -0.81)) as Vector3).normalized()
	# 3D Volumetric Beggar's Canyon Sunlit Dust & Heat-Haze Volume + Wind-Driven Sand Ribbons
	_surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
		"TatooineCanyonDustVolume",
		Vector3(0.0, -32.0, -680.0),
		Vector3(13000.0, 290.0, 13000.0),
		{
			"top_col": Color(0.94, 0.78, 0.54),
			"mid_col": Color(0.72, 0.54, 0.34),
			"shadow_col": Color(0.28, 0.18, 0.12),
			"sun_tint": Color(1.0, 0.92, 0.72),
			"haze_col": Color(0.74, 0.58, 0.40),
			"sun_dir": t_sun,
			"opacity": 0.36,
			"coverage": 0.52,
			"density_mult": 0.0018,
			"storm_darkening": 0.05,
			"sandstorm_strength": 0.88,
			"near_fade_start": 95.0,
			"near_fade_end": 270.0,
			"spawn_clear_pos": Vector3(0.0, 40.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 38.0,
			"godray_strength": 0.44,
			"seed_offset": Vector2(14.0, -63.0),
		}
	))
	_weather_gpu = CinemaFX.build_weather_particles("sandstorm")
	_surface_root.add_child(_weather_gpu)
	_surface_root.add_child(CinemaFX.build_sky_cumulus_layer({
		"top": Color(1.0, 0.99, 0.96),
		"mid": Color(0.92, 0.93, 0.95),
		"shadow": Color(0.50, 0.58, 0.70),
		"sun_tint": Color(1.0, 0.95, 0.84),
		"haze": Color(0.90, 0.84, 0.74),
		"sun_dir": t_sun,
		"box_center": Vector3(0.0, 740.0, -600.0),
		"box_size": Vector3(18000.0, 560.0, 18000.0),
		"opacity": 0.58,
		"coverage": 0.36,
		"density_mult": 0.011,
		"storm_darkening": 0.02,
		"layered_sky_strength": 0.92,
		"godray_strength": 0.24,
	}, 217))

	# 1. Battlefront-2015 Mos Eisley Spaceport Compound (sunken Docking Bay 94, towers & clustered domes) + canyon outposts
	var outpost_root := Node3D.new()
	outpost_root.name = "TatooineSettlements"
	_surface_root.add_child(outpost_root)
	if ResourceLoader.exists("res://assets/env/tatooine_mos_eisley_cluster.glb"):
		var mos_specs: Array = [
			# Hero sprawling Mos Eisley Spaceport on sunlit east mesa plateau overlooking Beggar's Canyon
			[Vector2(1420.0, -1480.0), 340.0, 18.0, "TatooineMosEisleySpaceportMain"],
			[Vector2(1740.0, -1380.0), 255.0, -74.0, "TatooineMosEisleySpaceportQuarter"],
			# Canyon-mouth Mos Eisley trade district with sunken circular Docking Bay right along Beggar's Canyon!
			[Vector2(225.0, 155.0), 195.0, 28.0, "TatooineMosEisleyCanyonPort"],
		]
		for mspec in mos_specs:
			var mxz: Vector2 = mspec[0] as Vector2
			var mext: float = float(mspec[1])
			var myaw: float = float(mspec[2])
			var mnode: Node3D = _instantiate_raw_glb_scaled("res://assets/env/tatooine_mos_eisley_cluster.glb", mext, myaw, false)
			if mnode != null:
				mnode.name = str(mspec[3])
				_tint_hull_materials(mnode, Color(0.84, 0.72, 0.56), 0.88, 0.06)
				var maabb: AABB = ShipCatalog._calc_aabb(mnode)
				var my: float = _sample_tatooine_canyon_y(mxz.x, mxz.y)
				# Sample surrounding corners so foundation skirts stay buried cleanly on gentle slopes
				for coff in [Vector2(mext * 0.25, 0.0), Vector2(-mext * 0.25, 0.0), Vector2(0.0, mext * 0.25), Vector2(0.0, -mext * 0.25)]:
					var cv: Vector2 = coff as Vector2
					my = minf(my, _sample_tatooine_canyon_y(mxz.x + cv.x, mxz.y + cv.y))
				mnode.position = Vector3(mxz.x, my + 2.5 - (maabb.position.y if maabb.size.length_squared() > 0.01 else 0.0), mxz.y)
				outpost_root.add_child(mnode)
	var outpost_specs: Array = [
		# Canyon-floor moisture farms & watchtowers along the deeper Beggar's Canyon bends
		[Vector2(-240.0, -260.0), 135.0, -48.0, "TatooineCanyonOutpostMid"],
		[Vector2(-740.0, -820.0), 125.0, 112.0, "TatooineCanyonOutpostNorth"],
		# West canyon-rim moisture homestead (+113m plateau)
		[Vector2(-1900.0, 1600.0), 165.0, 42.0, "TatooineMesaSettlementWest"],
		[Vector2(1180.0, -1240.0), 210.0, -22.0, "TatooineMosEisleyAAADistrict"],
	]
	var mos_kb_glb: String = "res://assets/env/mos_eisley_kitbash_aaa.glb" if ResourceLoader.exists("res://assets/env/mos_eisley_kitbash_aaa.glb") else "res://assets/env/tatooine_kitbash.glb"
	if ResourceLoader.exists(mos_kb_glb):
		for ospec in outpost_specs:
			var oxz: Vector2 = ospec[0] as Vector2
			var oext: float = float(ospec[1])
			var oyaw: float = float(ospec[2])
			var bld: Node3D = _instantiate_raw_glb_scaled(mos_kb_glb, oext, oyaw, false) if ("mos_eisley_kitbash_aaa" in mos_kb_glb) else ShipCatalog.instantiate_glb(mos_kb_glb, oext, oyaw, false)
			if bld == null:
				continue
			bld.name = str(ospec[3])
			if not ("mos_eisley_kitbash_aaa" in mos_kb_glb):
				_tint_hull_materials(bld, Color(0.92, 0.80, 0.62), 0.86, 0.08)
			var baabb: AABB = ShipCatalog._calc_aabb(bld)
			var oy: float = _sample_tatooine_canyon_y(oxz.x, oxz.y)
			bld.position = Vector3(oxz.x, oy - 3.0 - (baabb.position.y if baabb.size.length_squared() > 0.01 else -oext * 0.35), oxz.y)
			outpost_root.add_child(bld)

	# Moisture vaporator arrays clustered near each homestead & canyon floor terrace
	if ResourceLoader.exists("res://assets/env/vaporator.glb"):
		var vap_coords: Array = [
			Vector2(285.0, 165.0), Vector2(260.0, 88.0), Vector2(150.0, 180.0),
			Vector2(-175.0, -210.0), Vector2(-305.0, -310.0), Vector2(-205.0, -345.0),
			Vector2(-670.0, -760.0), Vector2(-810.0, -870.0),
			Vector2(1310.0, -1350.0), Vector2(1495.0, -1465.0), Vector2(1340.0, -1560.0),
			Vector2(1545.0, -1680.0), Vector2(-1820.0, 1540.0), Vector2(-1975.0, 1665.0),
		]
		for vi in range(vap_coords.size()):
			var vxz: Vector2 = vap_coords[vi] as Vector2
			var vext: float = 20.0 + float(vi % 3) * 3.0
			var vap: Node3D = ShipCatalog.instantiate_glb("res://assets/env/vaporator.glb", vext, float(vi) * 53.0, false)
			vap.name = "TatooineVaporator_%d" % vi
			_tint_hull_materials(vap, Color(0.84, 0.78, 0.68), 0.74, 0.28)
			var vaabb: AABB = ShipCatalog._calc_aabb(vap)
			var vy: float = _sample_tatooine_canyon_y(vxz.x, vxz.y)
			vap.position = Vector3(vxz.x, vy - 0.8 - (vaabb.position.y if vaabb.size.length_squared() > 0.01 else 0.0), vxz.y)
			outpost_root.add_child(vap)

	# 2. Wind-Carved Sandstone Canyon Outcrops & Natural Rock Pillars flanking Beggar's Canyon bends
	if ResourceLoader.exists("res://assets/env/desert_rocks.glb"):
		for trk in [
			[Vector2(495.0, 290.0), 230.0, 32.0],
			[Vector2(-440.0, -490.0), 260.0, -54.0],
			[Vector2(-1320.0, -1180.0), 340.0, 118.0],
			[Vector2(980.0, 820.0), 280.0, -18.0],
			[Vector2(-2140.0, -1720.0), 420.0, 74.0],
			[Vector2(1820.0, -960.0), 380.0, -126.0],
		]:
			var txz: Vector2 = trk[0] as Vector2
			var text: float = float(trk[1])
			var trock: Node3D = ShipCatalog.instantiate_glb("res://assets/env/desert_rocks.glb", text, float(trk[2]), false)
			ShipCatalog.apply_albedo_skin(trock, "res://assets/terrain/tatooine_sandstone.jpg", Color(0.92, 0.72, 0.50))
			var taabb: AABB = ShipCatalog._calc_aabb(trock)
			var ty: float = _sample_tatooine_canyon_y(txz.x, txz.y)
			trock.position = Vector3(txz.x, ty - 0.14 * text - (taabb.position.y if taabb.size.length_squared() > 0.01 else -text * 0.4), txz.y)
			_surface_root.add_child(trock)

	# 2b. Episode IV Icons: Fly-Through Beggar's Canyon Stone Arches ("Needle's Eye") + Jawa Sandcrawlers + Smoke Plumes!
	if ResourceLoader.exists("res://assets/env/tatooine_canyon_arch.glb"):
		for arch_t in [
			[Vector2(-45.0, -140.0), 215.0, 26.0],
			[Vector2(-520.0, -610.0), 245.0, -34.0],
		]:
			var axz_t: Vector2 = arch_t[0] as Vector2
			var aext_t: float = float(arch_t[1])
			var t_arch := ShipCatalog.instantiate_glb("res://assets/env/tatooine_canyon_arch.glb", aext_t, float(arch_t[2]), false)
			t_arch.name = "TatooineBeggarsCanyonArch"
			var ta_aabb := ShipCatalog._calc_aabb(t_arch)
			var ta_y: float = _sample_tatooine_canyon_y(axz_t.x, axz_t.y)
			t_arch.position = Vector3(axz_t.x, ta_y - 4.5 - (ta_aabb.position.y if ta_aabb.size.length_squared() > 0.01 else 0.0), axz_t.y)
			_surface_root.add_child(t_arch)
			CollisionBaker.attach_mesh_colliders(t_arch, 2, false, 3.0)
	if ResourceLoader.exists("res://assets/env/tatooine_sandcrawler.glb"):
		for sc_t in [
			[Vector2(145.0, -185.0), 68.0, -38.0],
			[Vector2(-385.0, -440.0), 72.0, 124.0],
		]:
			var sxz_t: Vector2 = sc_t[0] as Vector2
			var sext_t: float = float(sc_t[1])
			var sc_n := ShipCatalog.instantiate_glb("res://assets/env/tatooine_sandcrawler.glb", sext_t, float(sc_t[2]), false)
			sc_n.name = "TatooineJawaSandcrawler"
			var sc_aabb := ShipCatalog._calc_aabb(sc_n)
			var sc_y: float = _sample_tatooine_canyon_y(sxz_t.x, sxz_t.y)
			sc_n.position = Vector3(sxz_t.x, sc_y - 1.5 - (sc_aabb.position.y if sc_aabb.size.length_squared() > 0.01 else 0.0), sxz_t.y)
			_surface_root.add_child(sc_n)
			CollisionBaker.attach_mesh_colliders(sc_n, 2, false, 2.5)
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[Vector3(210.0, _sample_tatooine_canyon_y(210.0, 120.0) + 6.0, 120.0), Vector3(-260.0, _sample_tatooine_canyon_y(-260.0, -290.0) + 6.0, -290.0)],
		[210.0, 240.0],
		[22.0, 26.0],
		Color(0.24, 0.20, 0.16),
		Color(1.0, 0.52, 0.16),
		Vector3(0.86, 0.0, 0.44),
		1977
	))

	# 3. Patrolling Imperial AT-AT & AT-ST Ground Walkers (Order 42 multi-joint rigs + directional ragdoll topple)
	var p_fac_tat: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var tat_ground_cb := Callable(self, "_sample_tatooine_canyon_y")
	var tat_tgts: Array[Node3D] = _ally_units if p_fac_tat != "empire" else _enemy_units
	var tat_walker_specs: Array = [
		["atat", "AT-AT Canyon Patrol 1", [Vector3(560.0, 0.0, 440.0), Vector3(180.0, 0.0, 160.0)], 38.0],
		["atat", "AT-AT Canyon Patrol 2", [Vector3(-320.0, 0.0, -380.0), Vector3(-760.0, 0.0, -860.0)], 42.0],
		["atat", "AT-AT Mesa Overwatch 3", [Vector3(1340.0, 0.0, -1340.0), Vector3(1660.0, 0.0, -1580.0)], -132.0],
		["atst", "AT-ST Beggar Scout 1", [Vector3(340.0, 0.0, 260.0), Vector3(110.0, 0.0, 75.0)], 44.0],
		["atst", "AT-ST Beggar Scout 2", [Vector3(-90.0, 0.0, -130.0), Vector3(-340.0, 0.0, -410.0)], 40.0],
		["atst", "AT-ST Gorge Scout 3", [Vector3(-980.0, 0.0, -1040.0), Vector3(-1480.0, 0.0, -1260.0)], 64.0],
		["atst", "AT-ST Mesa Scout 4", [Vector3(1240.0, 0.0, -1480.0), Vector3(1540.0, 0.0, -1420.0)], -82.0],
	]
	for wi in range(tat_walker_specs.size()):
		var ws: Array = tat_walker_specs[wi]
		var w_node := SCARIF_WALKER_SCR.new() as Node3D
		var wps: Array[Vector3] = []
		for pt in (ws[2] as Array):
			wps.append(pt as Vector3)
		_surface_root.add_child(w_node)
		w_node.call("setup", str(ws[0]), str(ws[1]), "empire", wps, deg_to_rad(float(ws[3])), wi + 30, _vfx, tat_ground_cb, -999.0, Callable(), tat_tgts, _player, SquadronState.explorer_mode)
		w_node.connect("destroyed", Callable(self, "_on_ground_unit_destroyed"))
		_vfx.register_target(w_node)
		_scarif_walkers.append(w_node)
		if p_fac_tat != "empire":
			_enemy_units.append(w_node)
			_radar_contacts.append({"node": w_node, "team": "enemy"})
		else:
			_ally_units.append(w_node)
			_radar_contacts.append({"node": w_node, "team": "ally"})

	# 4. Distant High-Altitude Imperial Star Destroyers hovering in Tatooine's golden desert atmosphere
	_spawn_distant_skybox_fleet(
		_surface_root,
		"TatooineSkyboxISD",
		[
			["res://assets/fotg/isd.glb", 1550.0, Vector3(-4200.0, 1980.0, -5800.0), Vector3(4.0, 32.0, -3.0)],
			["res://assets/fotg/isd.glb", 1420.0, Vector3(2650.0, 2320.0, -6400.0), Vector3(3.0, -24.0, 2.0)],
		],
		Color(0.92, 0.76, 0.56),
		0.56,
		0.42,
		0.76
	)
	_add_hero_wingman("xwing", Vector3(445.0, -48.0, 445.0), Vector3(-4.0, 34.0, -16.0), 1.0, _surface_root)
	_add_hero_wingman("tie_fighter", Vector3(180.0, -32.0, 140.0), Vector3(6.0, -148.0, 22.0), 1.0, _surface_root)

func _sample_eadu_canyon_y(wx: float, wz: float) -> float:
	var base_y: float = -128.0
	# Dramatic wet black columnar basalt gorge running N-S with cliff alcove around Eadu Kyber Facility (0, -820)
	var meandering_x: float = sin(wz * 0.0018) * 165.0 + cos(wz * 0.0009 + 0.7) * 95.0
	var dx: float = absf(wx - meandering_x)
	var wall_t: float = clampf((dx - 290.0) / 560.0, 0.0, 1.0)
	wall_t = wall_t * wall_t * (3.0 - 2.0 * wall_t)
	var crag_n: float = CinemaFX._fbm(wx * 0.0024 + 1.9, wz * 0.0024 - 2.7)
	var sharp_r: float = 1.0 - absf(CinemaFX._fbm(wx * 0.0052 - 3.1, wz * 0.0052 + 4.4) * 2.0 - 1.0)
	var h: float = base_y + (crag_n - 0.45) * 22.0 + wall_t * (255.0 + crag_n * 160.0 + sharp_r * sharp_r * 135.0)
	# Carve dramatic back-wall amphitheater behind the cliff-embedded Kyber Lab (wz < -980)
	if wz < -920.0:
		var back_t: float = clampf((-wz - 920.0) / 680.0, 0.0, 1.0)
		back_t = back_t * back_t * (3.0 - 2.0 * back_t)
		h += back_t * (195.0 + crag_n * 120.0)
	# Level the facility canyon floor apron around (0..260, -860..-460)
	var lab_d: float = Vector2(wx - 45.0, wz + 690.0).length()
	if lab_d < 360.0:
		var lt: float = 1.0 - clampf((lab_d - 160.0) / 200.0, 0.0, 1.0)
		lt = lt * lt * (3.0 - 2.0 * lt)
		h = lerpf(h, base_y + 2.0, lt)
	return h

func _build_eadu_world() -> void:
	# Rogue One (0 BBY) Eadu Kyber Energy Conversion Lab: torrential rain, wet columnar basalt gorge & forked lightning!
	var eadu_haze := Color(0.11, 0.16, 0.21)
	_kamino_flash = OmniLight3D.new()
	_kamino_flash.light_color = Color(0.72, 0.88, 1.0)
	_kamino_flash.light_energy = 0.0
	_kamino_flash.omni_range = 4200.0
	_kamino_flash.light_volumetric_fog_energy = 0.0
	_kamino_flash.position = Vector3(-220.0, 520.0, -760.0)
	_surface_root.add_child(_kamino_flash)
	_water_lightning = WATER_LIGHTNING_SCR.new()
	_surface_root.add_child(_water_lightning)
	_water_lightning.call("setup_kamino_lightning", _surface_root, _kamino_flash)

	var basalt_mat := CinemaFX.make_aaa_terrain_material(
		"canyon",
		Color(0.10, 0.12, 0.15),
		Color(0.05, 0.06, 0.08),
		Color(0.17, 0.21, 0.25),
		0.011
	)
	var terr_mi := ExtendedTheaters._build_sculpted_aaa_terrain(
		"EaduBasaltGorgeTerrain", 7600.0, 112, 68, Vector2(0.0, -820.0),
		Callable(self, "_sample_eadu_canyon_y"), basalt_mat, 38.0
	)
	_surface_root.add_child(terr_mi)

	# Heavy overcast storm cloud deck sweeping over the gorge
	var eclouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.22, 0.28, 0.36),
		"mid": Color(0.11, 0.15, 0.21),
		"shadow": Color(0.03, 0.05, 0.08),
		"sun_tint": Color(0.46, 0.62, 0.78),
		"haze": eadu_haze,
		"sun_dir": Vector3(-0.36, 0.28, -0.89),
		"box_center": Vector3(0.0, 480.0, -780.0),
		"box_size": Vector3(9600.0, 1280.0, 9600.0),
		"opacity": 0.92,
		"coverage": 0.80,
		"density_mult": 0.018,
		"storm_darkening": 0.68,
		"wind_speed": 16.0,
	}, 77)
	_surface_root.add_child(eclouds)

	# Hero 1: Cliff-Embedded Imperial Kyber Energy Conversion Lab
	if ResourceLoader.exists("res://assets/env/eadu_kyber_facility_aaa.glb"):
		var lab := ShipCatalog.instantiate_glb("res://assets/env/eadu_kyber_facility_aaa.glb", 420.0, 0.0, false)
		lab.name = "EaduKyberFacilityAAA"
		var laabb := ShipCatalog._calc_aabb(lab)
		var ly: float = _sample_eadu_canyon_y(0.0, -820.0)
		lab.position = Vector3(0.0, ly - 10.0 - (laabb.position.y if laabb.size.length_squared() > 0.01 else 0.0), -840.0)
		_surface_root.add_child(lab)
		CollisionBaker.attach_mesh_colliders(lab, 2, false, 3.0)
		var lab_amber := OmniLight3D.new()
		lab_amber.light_color = Color(1.0, 0.66, 0.28)
		lab_amber.light_energy = 42.0
		lab_amber.omni_range = 640.0
		lab_amber.light_volumetric_fog_energy = 1.6
		lab_amber.position = Vector3(0.0, ly + 115.0, -640.0)
		_surface_root.add_child(lab_amber)
		var lab_rim := OmniLight3D.new()
		lab_rim.light_color = Color(0.56, 0.78, 1.0)
		lab_rim.light_energy = 32.0
		lab_rim.omni_range = 780.0
		lab_rim.light_volumetric_fog_energy = 1.2
		lab_rim.position = Vector3(-140.0, ly + 165.0, -520.0)
		_surface_root.add_child(lab_rim)

	# Hero 2: Cantilevered Circular Landing Platform & Covered Gantry Bridge
	if ResourceLoader.exists("res://assets/env/eadu_flight_platform_aaa.glb"):
		var plat := ShipCatalog.instantiate_glb("res://assets/env/eadu_flight_platform_aaa.glb", 265.0, -28.0, false)
		plat.name = "EaduFlightPlatformAAA"
		var paabb := ShipCatalog._calc_aabb(plat)
		var py: float = _sample_eadu_canyon_y(210.0, -510.0)
		plat.position = Vector3(210.0, py + 12.0 - (paabb.position.y if paabb.size.length_squared() > 0.01 else 0.0), -510.0)
		_surface_root.add_child(plat)
		CollisionBaker.attach_mesh_colliders(plat, 2, false, 3.0)
		var plat_l := OmniLight3D.new()
		plat_l.light_color = Color(1.0, 0.54, 0.16)
		plat_l.light_energy = 18.0
		plat_l.omni_range = 290.0
		plat_l.light_volumetric_fog_energy = 1.4
		plat_l.position = Vector3(210.0, py + 56.0, -510.0)
		_surface_root.add_child(plat_l)

	# Hero 3: 16 Towering Wet Black Columnar Basalt Spires framing the dramatic Eadu gorge!
	if ResourceLoader.exists("res://assets/env/eadu_basalt_spire_aaa.glb"):
		var spire_specs: Array = [
			[Vector2(-340.0, 120.0), 340.0, 18.0],
			[Vector2(370.0, 80.0), 360.0, -42.0],
			[Vector2(-460.0, -240.0), 420.0, 74.0],
			[Vector2(490.0, -260.0), 390.0, -112.0],
			[Vector2(-390.0, -640.0), 460.0, 36.0],
			[Vector2(470.0, -680.0), 440.0, -68.0],
			[Vector2(-560.0, -1080.0), 520.0, 124.0],
			[Vector2(540.0, -1120.0), 500.0, -24.0],
			[Vector2(-190.0, -1380.0), 560.0, 52.0],
			[Vector2(240.0, -1420.0), 540.0, -86.0],
			[Vector2(-780.0, -460.0), 480.0, 148.0],
			[Vector2(820.0, -520.0), 470.0, -144.0],
			[Vector2(-240.0, -290.0), 245.0, 92.0],
			[Vector2(270.0, -110.0), 230.0, -55.0],
		]
		for si in range(spire_specs.size()):
			var ss: Array = spire_specs[si]
			var sxz: Vector2 = ss[0] as Vector2
			var sext: float = float(ss[1])
			var sp_n := ShipCatalog.instantiate_glb("res://assets/env/eadu_basalt_spire_aaa.glb", sext, float(ss[2]), false)
			sp_n.name = "EaduBasaltSpire_%d" % si
			var saabb := ShipCatalog._calc_aabb(sp_n)
			var sy: float = _sample_eadu_canyon_y(sxz.x, sxz.y)
			sp_n.position = Vector3(sxz.x, sy - 16.0 - (saabb.position.y if saabb.size.length_squared() > 0.01 else 0.0), sxz.y)
			CinemaFX._disable_shadow_recursive(sp_n)
			_surface_root.add_child(sp_n)
			if si < 8:
				CollisionBaker.attach_mesh_colliders(sp_n, 2, false, 4.0)

	# Imperial AT-ST/A Garrison guarding the canyon floor & platform approach
	if ResourceLoader.exists("res://assets/env/atsta_walker_aaa.glb"):
		for ei in range(3):
			var exz: Vector2 = [Vector2(-115.0, -580.0), Vector2(85.0, -610.0), Vector2(-175.0, -340.0)][ei]
			var w_n := _instantiate_raw_glb_scaled("res://assets/env/atsta_walker_aaa.glb", 16.5, 18.0 - float(ei) * 28.0, false)
			if w_n != null:
				w_n.name = "EaduATSTA_%d" % ei
				w_n.position = Vector3(exz.x, _sample_eadu_canyon_y(exz.x, exz.y) - 0.2, exz.y)
				CinemaFX._disable_shadow_recursive(w_n)
				_surface_root.add_child(w_n)

	# Destructible Rebel Raid Objectives: Kyber Energy Conversion Conduits & Flight Platform Control!
	var p_fac_e: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	for eo in [
		["EaduKyberConduitWest", "KYBER CONVERSION CONDUIT WEST", Vector3(-92.0, _sample_eadu_canyon_y(-92.0, -760.0) + 92.0, -760.0)],
		["EaduKyberConduitEast", "KYBER CONVERSION CONDUIT EAST", Vector3(96.0, _sample_eadu_canyon_y(96.0, -775.0) + 96.0, -775.0)],
		["EaduPlatformControl", "FLIGHT PLATFORM RELAY", Vector3(210.0, _sample_eadu_canyon_y(210.0, -510.0) + 74.0, -510.0)],
	]:
		var etgt := ExtendedTheaters.ReactorCoreTarget.new()
		etgt.name = str(eo[0])
		_surface_root.add_child(etgt)
		etgt.position = eo[2] as Vector3
		etgt.setup_core(str(eo[1]), "empire", 290.0, 34.0, Color(0.28, 0.94, 0.42), _vfx, false, true, true)
		etgt.core_destroyed.connect(func(en_s: String, wp_e: Vector3):
			if _hud != null:
				_hud.show_notice("%s DESTROYED - KYBER RESEARCH CRIPPLED!" % en_s, Color(0.42, 1.0, 0.56), 3.6)
			_apply_objective_ticket_delta("empire", 14)
			if _vfx != null:
				_vfx.spawn_explosion(wp_e, 8.2, Color(0.42, 1.0, 0.48), true)
		)
		if p_fac_e != "empire":
			_enemy_units.append(etgt)
			_extra_subsystems.append(etgt)
			_radar_contacts.append({"node": etgt, "team": "capital"})
		else:
			_ally_units.append(etgt)
			_radar_contacts.append({"node": etgt, "team": "ally"})

	_weather_gpu = CinemaFX.build_weather_particles("rain")
	_surface_root.add_child(_weather_gpu)
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[Vector3(-85.0, -32.0, -760.0), Vector3(110.0, -24.0, -790.0)],
		[250.0, 270.0], [28.0, 32.0],
		Color(0.14, 0.19, 0.25), Color(1.0, 0.54, 0.16), Vector3(-0.72, 0.15, 0.64), 2016
	))
	var e_isd: String = "res://assets/env/isd2_aaa.glb" if ResourceLoader.exists("res://assets/env/isd2_aaa.glb") else "res://assets/fotg/isd.glb"
	var e_arq: String = "res://assets/env/arquitens_aaa.glb" if ResourceLoader.exists("res://assets/env/arquitens_aaa.glb") else "res://assets/fotg/arquitens.glb"
	_spawn_distant_skybox_fleet(_surface_root, "EaduImpBlockade", [
		[e_isd, 1480.0, Vector3(-1680.0, 740.0, -3250.0), Vector3(4.0, 28.0, -4.0)],
		[e_arq, 620.0, Vector3(1420.0, 620.0, -2850.0), Vector3(2.0, -32.0, 3.0)],
	], eadu_haze, 0.56, 0.48, 0.66)
	_add_hero_wingman("xwing", Vector3(-62.0, 126.0, 420.0), Vector3(-5.0, 14.0, -18.0), 1.0, _surface_root)
	_add_hero_wingman("ywing", Vector3(68.0, 120.0, 380.0), Vector3(-4.0, -12.0, 16.0), 1.0, _surface_root)
	_add_hero_wingman("uwing", Vector3(-118.0, 102.0, 290.0), Vector3(-3.0, 18.0, -10.0), 1.0, _surface_root)
	_add_hero_wingman("tie_brute", Vector3(42.0, 154.0, 140.0), Vector3(10.0, 164.0, -22.0), 1.0, _surface_root)
	_vfx.spawn_explosion(Vector3(165.0, 12.0, -520.0), 4.6, Color(1.0, 0.54, 0.14))

func _sample_lothal_steppe_y(wx: float, wz: float) -> float:
	return LothalCityDirector.sample_steppe_y(wx, wz)

func _build_lothal_world() -> void:
	# Star Wars Rebels / Ahsoka Lothal (v0.28.2 Colossal Megacity + Living 3D Farmlands & Distant Comms Tower):
	# Colossal ~4.4 km Capital Megacity (1.75x 1,120m Needle, 578m Governor Saucer, 160+ spires, 215+ quarters,
	# 5 Ahsoka plazas, 20 skywalks), sparkling blue 20 km Lothal Sea with 15 piers & 24 skiffs, 4.7 km highway,
	# Ezra's Comms Tower 5.5 km out in the open prairie, 977m Imperial Dome, 18,500+ swaying 3D wheat/grass tufts,
	# 680+ lush cypress hedgerow groves & 34 rural Lothal agricultural farmsteads!
	var lothal_sun := Vector3(-0.42, 0.34, -0.84).normalized()
	var lothal_haze := Color(0.72, 0.80, 0.88)
	_lothal_director = LOTHAL_CITY_DIRECTOR_SCR.new() as Node3D
	_lothal_director.name = "LothalCityDirector"
	_surface_root.add_child(_lothal_director)
	_lothal_director.call("setup", _surface_root, lothal_sun, lothal_haze, CinemaFX.is_mobile_gfx())

	var lclouds := CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.99, 0.99, 0.97),
		"mid": Color(0.84, 0.88, 0.92),
		"shadow": Color(0.46, 0.54, 0.68),
		"sun_tint": Color(1.0, 0.95, 0.84),
		"haze": lothal_haze,
		"sun_dir": lothal_sun,
		"box_center": Vector3(0.0, 1520.0, -1500.0),
		"box_size": Vector3(17600.0, 1120.0, 17600.0),
		"opacity": 0.78,
		"coverage": 0.45,
		"density_mult": 0.013,
		"storm_darkening": 0.04,
		"wind_speed": 10.5,
	}, 91)
	_surface_root.add_child(lclouds)

	# Imperial Garrison AT-ST/A Walkers patrolling the 977m Imperial Dome perimeter
	var dome_pos: Vector3 = LothalCityDirector.DOME_POS
	var dome_sc: float = LothalCityDirector.DOME_SCALE
	if ResourceLoader.exists("res://assets/env/atsta_walker_aaa.glb"):
		for li in range(4):
			var lxz: Vector2 = [
				Vector2(dome_pos.x - 195.0, dome_pos.z + 560.0),
				Vector2(dome_pos.x + 280.0, dome_pos.z + 510.0),
				Vector2(dome_pos.x - 490.0, dome_pos.z + 210.0),
				Vector2(dome_pos.x + 240.0, dome_pos.z - 520.0),
			][li]
			var ln := _instantiate_raw_glb_scaled("res://assets/env/atsta_walker_aaa.glb", 16.5, float(li) * 45.0 - 30.0, false)
			if ln != null:
				ln.name = "LothalATSTA_%d" % li
				ln.position = Vector3(lxz.x, _sample_lothal_steppe_y(lxz.x, lxz.y) - 0.2, lxz.y)
				CinemaFX._disable_shadow_recursive(ln)
				_surface_root.add_child(ln)

	# Destructible Rebel Liberation Objectives mounted directly on the 977m Lothal Imperial Dome!
	var p_fac_l: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	for lo in [
		["LothalDomeDeflector", "DOME DEFLECTOR ARRAY", dome_pos + Vector3(0.0, 298.0 * dome_sc, 0.0)],
		["LothalDefenderHangarWest", "TIE DEFENDER HANGAR WEST", dome_pos + Vector3(-232.0 * dome_sc, 158.0 * dome_sc, 72.0 * dome_sc)],
		["LothalDefenderHangarEast", "TIE DEFENDER HANGAR EAST", dome_pos + Vector3(232.0 * dome_sc, 158.0 * dome_sc, 72.0 * dome_sc)],
	]:
		var ltgt := ExtendedTheaters.ReactorCoreTarget.new()
		ltgt.name = str(lo[0])
		_surface_root.add_child(ltgt)
		ltgt.position = lo[2] as Vector3
		ltgt.setup_core(str(lo[1]), "empire", 310.0, 52.0, Color(0.28, 0.84, 1.0), _vfx, false, true, true)
		ltgt.core_destroyed.connect(func(ln_s: String, wp_l: Vector3):
			if _hud != null:
				_hud.show_notice("%s DESTROYED - LOTHAL LIBERATION ADVANCES!" % ln_s, Color(1.0, 0.84, 0.36), 3.6)
			_apply_objective_ticket_delta("empire", 14)
			if _vfx != null:
				_vfx.spawn_explosion(wp_l, 8.6, Color(1.0, 0.62, 0.18), true)
		)
		if p_fac_l != "empire":
			_enemy_units.append(ltgt)
			_extra_subsystems.append(ltgt)
			_radar_contacts.append({"node": ltgt, "team": "capital"})
		else:
			_ally_units.append(ltgt)
			_radar_contacts.append({"node": ltgt, "team": "ally"})

	# High Imperial Atmospheric Blockade & Orbital XQ6 Staging Platform!
	var l_isd: String = "res://assets/env/isd2_aaa.glb" if ResourceLoader.exists("res://assets/env/isd2_aaa.glb") else "res://assets/fotg/isd.glb"
	var l_dread: String = "res://assets/env/dreadnaught_cruiser_aaa.glb" if ResourceLoader.exists("res://assets/env/dreadnaught_cruiser_aaa.glb") else "res://assets/fotg/dreadnaught.glb"
	var l_arq: String = "res://assets/env/arquitens_aaa.glb" if ResourceLoader.exists("res://assets/env/arquitens_aaa.glb") else "res://assets/fotg/arquitens.glb"
	_spawn_distant_skybox_fleet(_surface_root, "LothalBlockade", [
		[l_isd, 1780.0, Vector3(-3480.0, 1480.0, -5680.0), Vector3(3.0, 24.0, -3.0)],
		[l_dread, 1080.0, Vector3(3280.0, 1340.0, -5180.0), Vector3(2.0, -32.0, 4.0)],
		[l_arq, 660.0, Vector3(2140.0, 1040.0, -4120.0), Vector3(1.0, -18.0, -2.0)],
	], lothal_haze, 0.36, 0.28, 0.86)
	if ResourceLoader.exists("res://assets/env/xq6_platform_aaa.glb"):
		var xq6_orb := ShipCatalog.instantiate_glb("res://assets/env/xq6_platform_aaa.glb", 540.0, 18.0, false)
		xq6_orb.name = "LothalOrbitalXQ6Platform"
		xq6_orb.position = Vector3(-720.0, 2480.0, -1820.0)
		_orbital_root.add_child(xq6_orb)
	_add_hero_wingman("ghost", Vector3(-420.0, 168.0, 1480.0), Vector3(-4.0, 14.0, -16.0), 1.0, _surface_root)
	_add_hero_wingman("awing", Vector3(-220.0, 176.0, 1420.0), Vector3(-5.0, -14.0, 20.0), 1.0, _surface_root)
	_add_hero_wingman("tie_defender", Vector3(280.0, 320.0, 220.0), Vector3(10.0, 166.0, -24.0), 1.0, _surface_root)
	_vfx.spawn_explosion(dome_pos + Vector3(-210.0, 270.0, 180.0), 5.6, Color(1.0, 0.58, 0.16))

func _build_dathomir_world() -> void:
	# Ahsoka / New Republic (9 ABY) Orbital Space Battle over Blood-Red Planet Dathomir:
	# New Republic Defense Fleet (MC80 Liberty, CR90s, Nebulon-B, E-Wings, X-Wings)
	# versus Grand Admiral Thrawn's Kintsugi ISD Chimaera, the 7-Core Eye of Sion Hyperspace Ring,
	# and Imperial Remnant Star Destroyers, Arquitens & Dreadnaught Cruisers!
	var p_fac_d: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"

	# Hero 1: Morgan Elsbeth's Colossal 3+3+1 7-Core Eye of Sion Hyperspace Ring
	# docked concentrically around Grand Admiral Thrawn's Kintsugi ISD Chimaera (1:1 Ahsoka film alignment!)
	var chim_pos := Vector3(160.0, 165.0, -1040.0)
	var chim_ext: float = 960.0
	var chim_rot_deg: float = -28.0
	var chim_scale: float = chim_ext / 326.46
	var eye_ext: float = 251.71 * chim_scale
	var chim_basis := Basis(Vector3.UP, deg_to_rad(chim_rot_deg))
	# Exact millimeter-calibrated docking offset (wingtips locked inside 9 & 3 o'clock hydraulic clamps!)
	var eye_pos: Vector3 = chim_pos + chim_basis * Vector3(0.0, -21.54 * chim_scale, -138.63 * chim_scale)
	if ResourceLoader.exists("res://assets/env/peridea_eye_of_sion_aaa.glb"):
		var eye_orb := ShipCatalog.instantiate_glb("res://assets/env/peridea_eye_of_sion_aaa.glb", eye_ext, 0.0, false)
		eye_orb.name = "DathomirEyeOfSionAAA"
		eye_orb.position = eye_pos
		eye_orb.rotation_degrees = Vector3(0.0, chim_rot_deg, 0.0)
		_surface_root.add_child(eye_orb)
		CollisionBaker.attach_mesh_colliders(eye_orb, 2, false, 4.5)
		var eye_glow := OmniLight3D.new()
		eye_glow.light_color = Color(0.32, 0.78, 1.0)
		eye_glow.light_energy = 44.0
		eye_glow.omni_range = 980.0
		eye_glow.position = eye_pos + chim_basis * Vector3(0.0, 0.0, -90.0)
		_surface_root.add_child(eye_glow)

	# 2 Destructible Eye of Sion Hyperdrive Engine Cluster Pylons (exact Port 9 o'clock & Starboard 3 o'clock pods!)
	for d_obj in [
		["DathomirEyeCorePort", "EYE OF SION PORT ENGINE CLUSTER", eye_pos + chim_basis * Vector3(-110.0 * chim_scale, 0.0, 0.0), Color(0.28, 0.78, 1.0)],
		["DathomirEyeCoreStarboard", "EYE OF SION STARBOARD ENGINE CLUSTER", eye_pos + chim_basis * Vector3(110.0 * chim_scale, 0.0, 0.0), Color(0.28, 0.78, 1.0)],
	]:
		var dtgt := ExtendedTheaters.ReactorCoreTarget.new()
		dtgt.name = str(d_obj[0])
		_surface_root.add_child(dtgt)
		dtgt.position = d_obj[2] as Vector3
		dtgt.setup_core(str(d_obj[1]), "empire", 380.0, 68.0, d_obj[3] as Color, _vfx, false, true, true)
		dtgt.core_destroyed.connect(func(dn_s: String, wp_d: Vector3):
			if _hud != null:
				_hud.show_notice("%s CRIPPLED - THRAWN'S HYPERDRIVE RING FAILING!" % dn_s, Color(0.34, 0.92, 1.0), 3.8)
			_apply_objective_ticket_delta("empire", 15)
			if _vfx != null:
				_vfx.spawn_explosion(wp_d, 9.2, Color(0.32, 0.82, 1.0), true)
		)
		if p_fac_d != "empire":
			_enemy_units.append(dtgt)
			_extra_subsystems.append(dtgt)
			_radar_contacts.append({"node": dtgt, "team": "capital"})
		else:
			_ally_units.append(dtgt)
			_radar_contacts.append({"node": dtgt, "team": "ally"})

	# Hero 2: Imperial Remnant Blockade Escorts flanking Thrawn's Kintsugi Chimaera (bow-forward toward New Republic!)
	var remnant_ships: Array = [
		["res://assets/env/isd2_aaa.glb", 820.0, Vector3(-1240.0, 310.0, -1620.0), Vector3(-4.0, 18.0, -3.0), "DathomirRemnantISD2"],
		["res://assets/env/arquitens_aaa.glb", 320.0, Vector3(-580.0, 35.0, -1080.0), Vector3(3.0, 16.0, -4.0), "DathomirRemnantArquitensPort"],
		["res://assets/env/arquitens_aaa.glb", 320.0, Vector3(940.0, -60.0, -1180.0), Vector3(-2.0, -22.0, 4.0), "DathomirRemnantArquitensStarboard"],
		["res://assets/env/dreadnaught_cruiser_aaa.glb", 470.0, Vector3(1380.0, 230.0, -1680.0), Vector3(4.0, -32.0, 3.0), "DathomirRemnantDreadnaught"],
	]
	for rs in remnant_ships:
		var r_glb: String = str(rs[0])
		if not ResourceLoader.exists(r_glb):
			continue
		var r_n := ShipCatalog.instantiate_glb(r_glb, float(rs[1]), 0.0, false)
		r_n.name = str(rs[4])
		r_n.position = rs[2] as Vector3
		r_n.rotation_degrees = rs[3] as Vector3
		_surface_root.add_child(r_n)
		CollisionBaker.attach_mesh_colliders(r_n, 2, false, 4.5)

	# Hero 3: New Republic Defense Task Force Escorts advancing beside MC80 Liberty flagship Mon Remonda!
	var nr_ships: Array = [
		["res://assets/env/cr90_aaa.glb", 260.0, Vector3(660.0, -45.0, 220.0), Vector3(2.0, -24.0, -4.0), "DathomirNewRepublicCR90East"],
		["res://assets/env/cr90_aaa.glb", 250.0, Vector3(-1240.0, 230.0, -220.0), Vector3(-3.0, 22.0, 5.0), "DathomirNewRepublicCR90West"],
		["res://assets/og/nebulon_b.glb", 360.0, Vector3(1080.0, 255.0, 520.0), Vector3(-2.0, -32.0, 2.0), "DathomirNewRepublicNebulon"],
	]
	for nrs in nr_ships:
		var n_glb: String = str(nrs[0])
		if not ResourceLoader.exists(n_glb):
			continue
		var n_n := ShipCatalog.instantiate_glb(n_glb, float(nrs[1]), 0.0, false)
		n_n.name = str(nrs[4])
		n_n.position = nrs[2] as Vector3
		n_n.rotation_degrees = nrs[3] as Vector3
		_surface_root.add_child(n_n)
		CollisionBaker.attach_mesh_colliders(n_n, 2, false, 4.0)

	# Hero 4: Sculpted AAA Orbital Asteroid & Battle Debris Ring (real craggy asteroid GLBs, zero primitive spheres!)
	var d_rng := RandomNumberGenerator.new()
	d_rng.seed = 909142
	var ast_glbs: Array[String] = [
		"res://assets/env/asteroid_aaa_large.glb",
		"res://assets/env/asteroid_aaa_medium.glb",
		"res://assets/env/asteroid_aaa_small.glb",
		"res://assets/env/asteroid_shatter_chunk.glb",
	]
	var ast_root := Node3D.new()
	ast_root.name = "DathomirOrbitalDebrisBelt"
	_surface_root.add_child(ast_root)
	for di in range(18):
		var aglb: String = ast_glbs[di % ast_glbs.size()]
		if not ResourceLoader.exists(aglb):
			continue
		var ang_d: float = float(di) * TAU / 18.0 + d_rng.randf_range(-0.16, 0.16)
		var rad_d: float = d_rng.randf_range(920.0, 2380.0)
		var dp := Vector3(cos(ang_d) * rad_d, d_rng.randf_range(-460.0, 560.0), -640.0 + sin(ang_d) * rad_d * 0.78)
		# Keep primary central hero sightline between New Republic fleet and Chimaera/Eye of Sion wide open!
		if absf(dp.x) < 460.0 and dp.z > -1650.0 and dp.z < 900.0:
			dp.x += 620.0 if dp.x >= 0.0 else -620.0
		var aext: float = d_rng.randf_range(42.0, 128.0)
		var an := ShipCatalog.instantiate_glb(aglb, aext, d_rng.randf_range(0.0, 360.0), false)
		an.name = "DathomirAsteroid_%d" % di
		an.position = dp
		an.rotation_degrees = Vector3(d_rng.randf_range(-45.0, 45.0), d_rng.randf_range(0.0, 360.0), d_rng.randf_range(-45.0, 45.0))
		CinemaFX._disable_shadow_recursive(an)
		ast_root.add_child(an)

	# Hero Squadrons & Cinematic Flak Bursts across the Orbital Battle Corridor
	_add_hero_wingman("xwing", Vector3(-68.0, 82.0, 540.0), Vector3(-4.0, 12.0, -14.0), 1.0, _surface_root)
	_add_hero_wingman("mando_n1", Vector3(64.0, 88.0, 500.0), Vector3(-5.0, -14.0, 18.0), 1.0, _surface_root)
	_add_hero_wingman("ghost", Vector3(-135.0, 124.0, 390.0), Vector3(-3.0, 18.0, -10.0), 1.0, _surface_root)
	_add_hero_wingman("tie_defender", Vector3(52.0, 152.0, -140.0), Vector3(8.0, 166.0, -24.0), 1.0, _surface_root)
	_vfx.spawn_explosion(Vector3(-340.0, 145.0, -860.0), 5.4, Color(1.0, 0.42, 0.16))
	_vfx.spawn_explosion(Vector3(380.0, 190.0, -1120.0), 4.8, Color(0.32, 0.84, 1.0))

func _build_the_maw_world() -> void:
	# Map #33: The Maw - Twin Black Holes (Kessel Run Lagrange Corridor + AAA Maw Installation)
	_maw_director = MAW_DIRECTOR_SCR.new() as Node3D
	add_child(_maw_director)
	_maw_director.call("setup", _world_env, SquadronState.pc_gfx_quality, SquadronState.is_mobile_mode())
	if _maw_director.has_signal("gravity_warning_changed"):
		_maw_director.connect("gravity_warning_changed", func(active: bool, closest_name: String, pull_frac: float):
			if active and _hud != null and pull_frac > 0.18:
				_hud.show_notice("GRAVITY WELL: %s (%d%% PULL) - STEER TO LAGRANGE CORRIDOR!" % [closest_name, int(round(pull_frac * 100.0))], Color(1.0, 0.62, 0.18), 1.6)
		)

	# Imperial Maw Blockade Escorts guarding the Installation between both singularities
	var maw_imp_ships: Array = [
		["res://assets/env/arquitens_aaa.glb", 320.0, Vector3(-420.0, -45.0, -1160.0), Vector3(4.0, 18.0, -5.0), "MawImperialArquitensPort"],
		["res://assets/env/dreadnaught_cruiser_aaa.glb", 460.0, Vector3(680.0, 120.0, -960.0), Vector3(-3.0, -24.0, 4.0), "MawImperialDreadnaught"],
	]
	for ms in maw_imp_ships:
		var m_glb: String = str(ms[0])
		if not ResourceLoader.exists(m_glb):
			continue
		var mn := ShipCatalog.instantiate_glb(m_glb, float(ms[1]), 0.0, false)
		mn.name = str(ms[4])
		mn.position = ms[2] as Vector3
		mn.rotation_degrees = ms[3] as Vector3
		add_child(mn)
		CollisionBaker.attach_mesh_colliders(mn, 2, false, 4.0)

	# Rebel / Smuggler Rescue Escorts entering the Kessel Run corridor
	var maw_ally_ships: Array = [
		["res://assets/env/cr90_aaa.glb", 260.0, Vector3(540.0, 40.0, 220.0), Vector3(-2.0, -22.0, -4.0), "MawRebelCR90East"],
		["res://assets/og/nebulon_b.glb", 350.0, Vector3(-860.0, 220.0, 440.0), Vector3(2.0, 26.0, 3.0), "MawRebelNebulonWest"],
	]
	for mas in maw_ally_ships:
		var ma_glb: String = str(mas[0])
		if not ResourceLoader.exists(ma_glb):
			continue
		var man := ShipCatalog.instantiate_glb(ma_glb, float(mas[1]), 0.0, false)
		man.name = str(mas[4])
		man.position = mas[2] as Vector3
		man.rotation_degrees = mas[3] as Vector3
		add_child(man)
		CollisionBaker.attach_mesh_colliders(man, 2, false, 4.0)

	# Hero Squadrons racing through the Lagrange pocket
	_add_hero_wingman("xwing", Vector3(-68.0, 134.0, 340.0), Vector3(-3.0, 10.0, -14.0), 1.0, self)
	_add_hero_wingman("awing", Vector3(72.0, 118.0, 310.0), Vector3(-4.0, -12.0, 16.0), 1.0, self)
	_add_hero_wingman("tie_interceptor", Vector3(44.0, 148.0, -220.0), Vector3(6.0, 168.0, -22.0), 1.0, self)
	_vfx.spawn_explosion(Vector3(-280.0, 140.0, -780.0), 4.6, Color(1.0, 0.56, 0.16))
	_vfx.spawn_explosion(Vector3(310.0, 165.0, -980.0), 4.2, Color(0.36, 0.82, 1.0))

func _build_fluted_spire_mesh(height: float, base_r: float, segs: int, rings: int, seed_v: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var grid: Array = []
	var rib_freq: float = 6.0 + fmod(absf(seed_v), 3.0)
	for ri in range(rings + 1):
		var v: float = float(ri) / float(rings)
		var y: float = v * height
		# Broad flared sandstone talus base tapering into stepped cathedral spire
		var base_taper: float = pow(1.0 - v, 1.48) * 0.88 + pow(1.0 - v, 3.6) * 0.24
		var ledge_step: float = 1.0 + 0.12 * sin(v * PI * 7.5 + seed_v) * (1.0 - v * 0.45) + 0.06 * cos(v * PI * 15.0 - seed_v * 1.3)
		var sway_x: float = sin(v * PI * 1.4 + seed_v) * base_r * 0.16 * v
		var sway_z: float = cos(v * PI * 1.2 - seed_v * 0.7) * base_r * 0.14 * v
		var row: Array[Vector3] = []
		for si in range(segs + 1):
			var u: float = float(si) / float(segs)
			var ang: float = u * TAU
			var rib_flute: float = 1.0 + (0.24 * cos(ang * rib_freq + v * 0.85 + seed_v) + 0.10 * sin(ang * (rib_freq * 2.0 + 1.0) - v * 2.8)) * (1.0 - v * 0.55)
			var rock_n: float = 1.0 + (CinemaFX._fbm(cos(ang) * 1.8 + v * 3.6 + seed_v, sin(ang) * 1.8 - v * 3.1) - 0.5) * 0.26
			var rad: float = maxf(base_r * 0.025, base_r * base_taper * ledge_step * rib_flute * rock_n)
			if ri == rings:
				rad = base_r * 0.018
			var y_jit: float = (sin(ang * 3.0 + seed_v) * 0.022 + cos(ang * 5.0 - seed_v) * 0.012) * height * v
			row.append(Vector3(sway_x + cos(ang) * rad, y + y_jit, sway_z + sin(ang) * rad))
		grid.append(row)

	for ri in range(rings):
		var v0: float = float(ri) / float(rings)
		var v1: float = float(ri + 1) / float(rings)
		var row0: Array = grid[ri] as Array
		var row1: Array = grid[ri + 1] as Array
		for si in range(segs):
			var u0: float = float(si) / float(segs)
			var u1: float = float(si + 1) / float(segs)
			var p00: Vector3 = row0[si]
			var p10: Vector3 = row0[si + 1]
			var p01: Vector3 = row1[si]
			var p11: Vector3 = row1[si + 1]
			st.set_uv(Vector2(u0 * 3.0, v0 * 5.0)); st.add_vertex(p00)
			st.set_uv(Vector2(u1 * 3.0, v1 * 5.0)); st.add_vertex(p11)
			st.set_uv(Vector2(u1 * 3.0, v0 * 5.0)); st.add_vertex(p10)
			st.set_uv(Vector2(u0 * 3.0, v0 * 5.0)); st.add_vertex(p00)
			st.set_uv(Vector2(u0 * 3.0, v1 * 5.0)); st.add_vertex(p01)
			st.set_uv(Vector2(u1 * 3.0, v1 * 5.0)); st.add_vertex(p11)

	# Cap jagged pinnacle crown cleanly
	var top_row: Array = grid[rings] as Array
	var apex := Vector3(sin(PI * 1.4 + seed_v) * base_r * 0.16, height * 1.035, cos(PI * 1.2 - seed_v * 0.7) * base_r * 0.14)
	for si in range(segs):
		var pa: Vector3 = top_row[si]
		var pb: Vector3 = top_row[si + 1]
		st.set_uv(Vector2(float(si) / float(segs), 1.0)); st.add_vertex(pa)
		st.set_uv(Vector2(0.5, 1.0)); st.add_vertex(apex)
		st.set_uv(Vector2(float(si + 1) / float(segs), 1.0)); st.add_vertex(pb)

	st.generate_normals()
	st.generate_tangents()
	return st.commit()

func _make_geonosis_spire(height: float, base_r: float) -> Node3D:
	var sp := Node3D.new()
	if _geo_spire_mat == null:
		_geo_spire_mat = CinemaFX.make_aaa_terrain_material(
			"canyon",
			Color(0.64, 0.34, 0.20),
			Color(0.38, 0.19, 0.11),
			Color(0.80, 0.44, 0.24),
			0.009
		)
	var seed_v: float = fmod(height * 0.137 + base_r * 0.731, 17.0)

	# Main >=24-segment (28-seg x 22-ring) eroded stepped terracotta termite-cathedral spire
	var main_mi := MeshInstance3D.new()
	main_mi.name = "GeonosisCathedralSpire"
	main_mi.mesh = _build_fluted_spire_mesh(height, base_r, 28, 22, seed_v)
	main_mi.material_override = _geo_spire_mat
	main_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sp.add_child(main_mi)

	# Fused subsidiary 24-segment fluted buttress turret flanking the lower-mid silhouette
	var flank_mi := MeshInstance3D.new()
	flank_mi.name = "GeonosisButtressPinnacle"
	flank_mi.mesh = _build_fluted_spire_mesh(height * 0.58, base_r * 0.46, 24, 16, seed_v + 4.3)
	flank_mi.position = Vector3(base_r * 0.44, -height * 0.02, -base_r * 0.22)
	flank_mi.rotation_degrees = Vector3(3.5, 42.0, -7.5)
	flank_mi.material_override = _geo_spire_mat
	flank_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sp.add_child(flank_mi)
	return sp

func _recommended_capital_extent(glb_path: String) -> float:
	var fname := glb_path.get_file().to_lower()
	if "executor" in fname:
		return 2450.0
	if "lucrehulk" in fname:
		return 1180.0
	if "malevolence" in fname:
		return 1080.0
	if "finalizer" in fname or "isd" in fname or "peridea_chimaera" in fname:
		return 920.0
	if "mc80_liberty" in fname:
		return 780.0
	if "homeone" in fname or "sith_battlecruiser" in fname:
		return 900.0
	if "providence" in fname or "vong_dreadnought" in fname or "interdictor" in fname:
		return 880.0
	if "victory1" in fname:
		return 820.0
	if "venator" in fname:
		return 740.0
	if "munificent" in fname or "recusant" in fname:
		return 680.0
	if "acclamator" in fname or "core_ship" in fname:
		return 640.0
	if "dreadnaught" in fname:
		return 600.0
	if "cis_missile_frigate" in fname:
		return 480.0
	if "mc40" in fname:
		return 460.0
	if "nebulon" in fname:
		return 300.0
	if "arquitens" in fname:
		return 275.0
	if "pelta" in fname:
		return 260.0
	if "hammerhead" in fname:
		return 230.0
	if "cr90" in fname or "naboo_cruiser" in fname:
		return 220.0
	if "gr75" in fname:
		return 200.0
	if "gozanti" in fname:
		return 190.0
	return 480.0

func _spawn_fleet() -> void:
	var tid: String = str(_theater["id"])
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var fleet_parent: Node3D = _orbital_root if tid == "scarif" else ( _surface_root if (tid == "bespin_sunset" or tid == "bespin_day" or tid == "hoth" or tid == "geonosis" or tid == "mandalore" or tid == "kamino" or tid == "mon_cala" or tid == "narkina_5" or tid == "cato_neimoidia" or tid == "umbara" or tid == "jakku" or tid == "tatooine" or tid == "mustafar" or tid == "exegol" or tid == "starkiller_base" or tid == "eadu" or tid == "lothal" or tid == "peridea") else self )
	var ally: SquadronCapital = null
	var a_cap_glb: String = "res://assets/env/mc75_profundity_aaa.glb" if tid == "scarif" else str(_theater.get("ally_cap", ""))
	if tid == "hoth":
		a_cap_glb = "" # GR-75 evacuation transports launch dynamically from Echo Base!
	if not a_cap_glb.is_empty():
		ally = SquadronCapital.new()
		ally.defer_collision_bake = _arriving_live
		var a_cap_name: String = "MC75 Profundity" if tid == "scarif" else ("Acclamator Assault Ship" if tid == "geonosis" else "Allied Flagship")
		var a_cap_ext: float = 880.0 if tid == "scarif" else _recommended_capital_extent(a_cap_glb)
		var a_cap_rot: float = 148.0 if tid == "scarif" else 162.0
		if tid == "scarif":
			ally.position = Vector3(-940.0, 1780.0 + SCARIF_ORBIT_Y_SHIFT, -280.0)
		elif tid == "coruscant":
			ally.position = Vector3(-1280.0, 135.0, -140.0)
		elif tid == "naboo":
			ally.position = Vector3(-290.0, 82.0, 40.0)
		elif tid == "bespin_sunset":
			ally.position = Vector3(-920.0, 240.0, 120.0)
		elif tid == "bespin_day":
			ally.position = Vector3(-560.0, 95.0, -40.0)
		elif tid == "mandalore":
			ally.position = Vector3(-1320.0, 320.0, 340.0)
		elif tid == "umbara":
			ally.position = Vector3(-680.0, 260.0, -220.0)
		elif tid == "kamino":
			ally.position = Vector3(-740.0, 310.0, -140.0)
		elif tid == "geonosis":
			ally.position = Vector3(780.0, 440.0, 860.0)
			a_cap_rot = 168.0
		elif tid == "geonosis_rings":
			ally.position = Vector3(-580.0, 120.0, 100.0)
		elif tid == "lucrehulk_dock":
			ally.position = Vector3(-720.0, 180.0, 80.0)
		elif tid == "mustafar":
			ally.position = Vector3(-680.0, 240.0, -120.0)
		elif tid == "fondor":
			ally.position = Vector3(-520.0, 130.0, 260.0)
		elif tid == "endor_executor":
			ally.position = Vector3(-780.0, 95.0, 80.0)
		elif tid == "jakku":
			ally.position = Vector3(-1520.0, 320.0, 140.0)
		elif tid == "vong_coruscant" or tid == "supremacy_dqar":
			ally.position = Vector3(-780.0, 130.0, -40.0)
		elif tid == "exegol":
			ally.position = Vector3(-820.0, 150.0, 80.0)
		elif tid == "narkina_5":
			ally.position = Vector3(-680.0, 48.0, 360.0)
			a_cap_name = "Rebel Rescue Transport"
			a_cap_ext = 115.0
			a_cap_rot = 156.0
		elif tid == "eadu":
			ally.position = Vector3(-520.0, 245.0, 340.0)
			a_cap_name = "Rebel Strike Corvette"
			a_cap_rot = 160.0
		elif tid == "lothal":
			ally.position = Vector3(-1180.0, 340.0, 820.0)
			a_cap_name = "Phoenix Liberator CR90"
			a_cap_rot = 154.0
		elif tid == "dathomir":
			ally.position = Vector3(-760.0, 65.0, 120.0)
			a_cap_name = "NR MC80 Mon Remonda"
			a_cap_ext = 860.0
			a_cap_rot = 148.0
		elif tid == "the_maw":
			ally.position = Vector3(-680.0, 95.0, 190.0)
			a_cap_name = "Rebel MC80 Vanguard"
			a_cap_ext = 780.0
			a_cap_rot = 152.0
		else:
			ally.position = Vector3(-340.0, 90.0, 180.0)
		fleet_parent.add_child(ally)
		if tid == "jakku":
			ally.ground_height_cb = Callable(self, "_sample_jakku_dune_y")
		elif tid == "tatooine":
			ally.ground_height_cb = Callable(self, "_sample_tatooine_canyon_y")
		ally.setup(a_cap_name, a_cap_glb, "alliance", a_cap_ext, _vfx, a_cap_rot)
		if _arriving_live:
			_deferred_cap_colliders.append(ally)
		ally.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
		ally.capital_destroyed.connect(_on_cap_destroyed)
		if player_fac != "alliance":
			ally.neutral_observer = SquadronState.explorer_mode
			_enemy_units.append(ally)
			_enemy_caps.append(ally)
			_radar_contacts.append({"node": ally, "team": "enemy"})
		else:
			_radar_contacts.append({"node": ally, "team": "capital"})

	var enemy: SquadronCapital = null
	var arq_bespin: String = "res://assets/env/arquitens_aaa.glb" if ResourceLoader.exists("res://assets/env/arquitens_aaa.glb") else "res://assets/fotg/arquitens.glb"
	var e_cap_glb: String = arq_bespin if (tid == "bespin_sunset" or tid == "bespin_day" or tid == "mandalore") else str(_theater.get("enemy_cap", ""))
	if tid == "hoth":
		e_cap_glb = "" # Death Squadron SSD Executor + ISDs live in Hoth _orbital_root!
	if not e_cap_glb.is_empty():
		enemy = SquadronCapital.new()
		enemy.defer_collision_bake = _arriving_live
		var e_ext: float = 640.0 if tid == "scarif" else _recommended_capital_extent(e_cap_glb)
		var e_rot: float = -18.0
		if tid == "endor_executor":
			enemy.position = Vector3(240.0, 45.0, -1420.0)
			enemy.rotation_degrees.x = 5.0
			e_ext = 2450.0
			e_rot = -28.0
		elif tid == "coruscant":
			enemy.position = Vector3(-260.0, 165.0, -640.0)
			e_ext = 880.0
			e_rot = -48.0
		elif tid == "naboo":
			enemy.position = Vector3(1280.0, 290.0, -1950.0)
			e_ext = 1180.0
			e_rot = -22.0
		elif tid == "lucrehulk_dock":
			enemy.position = Vector3(-760.0, 320.0, -980.0)
			e_ext = 680.0
			e_rot = -32.0
		elif tid == "scarif":
			enemy.position = Vector3(0.0, 1410.0 + SCARIF_ORBIT_Y_SHIFT, -520.0)
			e_ext = 640.0
			e_rot = 0.0
		elif tid == "bespin_sunset":
			enemy.position = Vector3(1140.0, 340.0, -580.0)
			e_ext = 310.0
			e_rot = -32.0
		elif tid == "bespin_day":
			enemy.position = Vector3(380.0, 210.0, -580.0)
			e_ext = 275.0
			e_rot = -22.0
		elif tid == "mandalore":
			enemy.position = Vector3(1780.0, 620.0, -240.0)
			e_ext = 320.0
			e_rot = -32.0
		elif tid == "fondor":
			enemy.position = Vector3(1420.0, 340.0, -760.0)
			e_ext = 900.0
			e_rot = -32.0
		elif tid == "kamino":
			enemy.position = Vector3(260.0, 340.0, -620.0)
			e_ext = 680.0
		elif tid == "geonosis":
			enemy.position = Vector3(1420.0, 540.0, -2140.0)
			e_ext = 680.0
			e_rot = -22.0
		elif tid == "geonosis_rings":
			enemy.position = Vector3(220.0, 185.0, -620.0)
			e_ext = 680.0
		elif tid == "umbara":
			enemy.position = Vector3(340.0, 460.0, -1040.0)
			e_ext = 1160.0
		elif tid == "mustafar":
			enemy.position = Vector3(260.0, 290.0, -760.0)
			e_ext = 880.0
		elif tid == "atollon":
			enemy.position = Vector3(60.0, 210.0, -820.0)
			e_ext = 880.0
		elif tid == "star_forge":
			enemy.position = Vector3(160.0, 185.0, -620.0)
			e_ext = 900.0
		elif tid == "hoth_asteroids":
			enemy.position = Vector3(460.0, 260.0, -860.0)
			e_ext = 920.0
		elif tid == "jakku":
			enemy.position = Vector3(-1480.0, 540.0, -1720.0)
			e_ext = 640.0
			e_rot = 34.0
		elif tid == "tatooine":
			enemy.position = Vector3(-960.0, 240.0, -1180.0)
			e_ext = 340.0
			e_rot = 26.0
		elif tid == "narkina_5":
			enemy.position = Vector3(760.0, 185.0, -1180.0)
			e_ext = 285.0
			e_rot = -28.0
		elif tid == "cato_neimoidia":
			# Positioned cleanly in open sky ABOVE all 5.6km rock arch crowns (max arch Y = 1905m -> Venator keel at Y = 2110m, ZERO clipping!)
			enemy.position = Vector3(780.0, 2240.0, -2450.0)
			e_ext = 1137.0
			e_rot = -28.0
		elif tid == "sinta_glacier":
			enemy.position = Vector3(5350.0, 2850.0, -3450.0)
			enemy.rotation_degrees.x = 9.0
			e_ext = 2250.0
			e_rot = -38.0
		elif tid == "vong_coruscant":
			enemy.position = Vector3(0.0, 220.0, -1850.0)
			e_ext = 2200.0
			e_rot = -22.0
		elif tid == "supremacy_dqar":
			enemy.position = Vector3(0.0, 125.0, -1560.0)
			enemy.rotation_degrees = Vector3(7.5, 0.0, -2.0)
			e_ext = 2900.0
			e_rot = -12.0
		elif tid == "exegol":
			enemy.position = Vector3(540.0, 390.0, -460.0)
			e_ext = 920.0
		elif tid == "eadu":
			enemy.position = Vector3(420.0, 390.0, -1180.0)
			e_ext = 320.0
			e_rot = -24.0
		elif tid == "lothal":
			# Menacing Imperial II Star Destroyer Relentless hovering directly above the colossal 4.4 km Capital City & 977m Imperial Dome!
			enemy.position = Vector3(520.0, 1080.0, -2520.0)
			e_ext = 1280.0
			e_rot = -32.0
		elif tid == "dathomir":
			# Grand Admiral Thrawn's Kintsugi Gold-Repaired ISD Chimaera docked concentrically inside the Eye of Sion above crimson Dathomir!
			enemy.position = Vector3(160.0, 165.0, -1040.0)
			e_ext = 960.0
			e_rot = -28.0
		elif tid == "the_maw":
			# Imperial II Star Destroyer guarding the Maw Installation between both black holes!
			enemy.position = Vector3(480.0, 185.0, -1380.0)
			e_ext = 920.0
			e_rot = -24.0
		else:
			enemy.position = Vector3(220.0, 185.0, -620.0)
		fleet_parent.add_child(enemy)
		if tid == "jakku":
			enemy.ground_height_cb = Callable(self, "_sample_jakku_dune_y")
		elif tid == "tatooine":
			enemy.ground_height_cb = Callable(self, "_sample_tatooine_canyon_y")
		var e_cap_name: String = "ISD Chimaera" if (tid == "atollon" or tid == "dathomir") else ("ISD Maw Blockade" if tid == "the_maw" else ("Shield Gate" if tid == "scarif" else ("Trade Federation Core Ship" if tid == "geonosis" else ("Republic Venator Blockade" if tid == "cato_neimoidia" else ("Imperial Garrison Cruiser" if tid == "eadu" else ("ISD Relentless" if tid == "lothal" else ("Mega-Class Supremacy" if tid == "supremacy_dqar" else ("Yuuzhan Vong Worldship" if tid == "vong_coruscant" else "Enemy Flagship"))))))))
		enemy.setup(e_cap_name, e_cap_glb, "empire", e_ext, _vfx, e_rot)
		if _arriving_live:
			_deferred_cap_colliders.append(enemy)
		if tid == "exegol":
			# Exegol hero upper-right Sith Eternal dreadnought: dark gunmetal PBR, crimson bridge/deck windows & axial superlaser cannon!
			var ex_hull: Node3D = enemy.find_child("HullRoot", false, false) as Node3D
			if ex_hull == null:
				ex_hull = enemy
			_tint_hull_materials(ex_hull, Color(0.42, 0.44, 0.48), 0.56, 0.48)
			var win_sh := Shader.new()
			win_sh.code = EXEGOL_SITH_WINDOWS_SHADER
			var win_pass := ShaderMaterial.new()
			win_pass.shader = win_sh
			var ex_stack: Array[Node] = [ex_hull]
			while not ex_stack.is_empty():
				var e_cur: Node = ex_stack.pop_back()
				if e_cur is MeshInstance3D:
					var emi: MeshInstance3D = e_cur as MeshInstance3D
					if emi.mesh != null:
						for s in range(emi.mesh.get_surface_count()):
							var emat: Material = emi.get_active_material(s)
							if emat is StandardMaterial3D:
								var edup: StandardMaterial3D = (emat as StandardMaterial3D).duplicate() as StandardMaterial3D
								var emlow: String = edup.resource_name.to_lower()
								if edup.blend_mode != BaseMaterial3D.BLEND_MODE_ADD and not ("engine" in emlow) and not ("thruster" in emlow):
									if edup.next_pass == null:
										edup.next_pass = win_pass
									emi.set_surface_override_material(s, edup)
				for ech in e_cur.get_children():
					ex_stack.append(ech)
			var can_path: String = "res://assets/env/xyston_axial_cannon.glb"
			if ResourceLoader.exists(can_path):
				var can_packed: PackedScene = ResourceLoader.load(can_path) as PackedScene
				if can_packed != null:
					var hero_can: Node3D = can_packed.instantiate() as Node3D
					if hero_can != null:
						hero_can.name = "HeroXystonAxialCannon"
						hero_can.position = Vector3(0.0, -56.0, 124.0)
						hero_can.scale = Vector3.ONE * 2.00
						CinemaFX._disable_shadow_recursive(hero_can)
						ExtendedTheaters._boost_xyston_cannon_glow(hero_can)
						ex_hull.add_child(hero_can)
			var ex_vent_l := OmniLight3D.new()
			ex_vent_l.light_color = Color(1.0, 0.16, 0.10)
			ex_vent_l.light_energy = 15.0
			ex_vent_l.omni_range = 280.0
			ex_vent_l.light_volumetric_fog_energy = 0.0
			ex_vent_l.shadow_enabled = false
			ex_vent_l.position = Vector3(0.0, -74.0, 148.0)
			ex_hull.add_child(ex_vent_l)
		if _vulture_perches != null:
			_vulture_perches.populate_cis_capital(enemy, e_cap_glb, e_ext, "vulture_tpm" if tid == "naboo" else "vulture", 440.0)
		enemy.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
		enemy.capital_destroyed.connect(_on_cap_destroyed)
		if player_fac != "empire":
			enemy.neutral_observer = SquadronState.explorer_mode
			_enemy_units.append(enemy)
			_enemy_caps.append(enemy)
		_radar_contacts.append({"node": enemy, "team": "capital"})
		if tid == "scarif":
			_scarif_gate = enemy
			if _scarif_ram_ctrl != null and is_instance_valid(_scarif_ram_ctrl):
				_scarif_ram_ctrl.set_gate(_scarif_gate, _scarif_skybox_gate)

	_fleet_parent = fleet_parent
	_sq_center_e = Vector3(40.0, 1665.0 + SCARIF_ORBIT_Y_SHIFT, -240.0) if tid == "scarif" else (Vector3(40.0, 145.0, -480.0) if tid == "geonosis" else (Vector3(110.0, 285.0, -480.0) if tid == "mandalore" else (Vector3(-420.0, -5.0, -480.0) if tid == "tatooine" else (Vector3(420.0, 260.0, 1950.0) if tid == "sinta_glacier" else (Vector3(-40.0, 20.0, -580.0) if tid == "narkina_5" else (Vector3(0.0, 260.0, -1250.0) if tid == "cato_neimoidia" else Vector3(40.0, 130.0, -180.0)))))))
	_sq_center_a = Vector3(-60.0, 1675.0 + SCARIF_ORBIT_Y_SHIFT, -160.0) if tid == "scarif" else (Vector3(-60.0, 145.0, 60.0) if tid == "geonosis" else (Vector3(-90.0, 245.0, -140.0) if tid == "mandalore" else (Vector3(160.0, -15.0, 120.0) if tid == "tatooine" else (Vector3(-320.0, 140.0, 3600.0) if tid == "sinta_glacier" else (Vector3(-160.0, 10.0, 320.0) if tid == "narkina_5" else (Vector3(0.0, 180.0, 560.0) if tid == "cato_neimoidia" else Vector3(-60.0, 135.0, -100.0)))))))
	_min_floor_y = (1320.0 + SCARIF_ORBIT_Y_SHIFT) if tid == "scarif" else (-7600.0 if tid == "sinta_glacier" else (-760.0 if tid == "cato_neimoidia" else (-136.0 if tid == "narkina_5" else (-140.0 if tid == "hoth" or tid == "geonosis" or tid == "umbara" or tid == "jakku" or tid == "mandalore" or tid == "starkiller_base" or tid == "eadu" or tid == "lothal" else (-155.0 if tid == "tatooine" else (-480.0 if tid == "bespin_sunset" or tid == "bespin_day" else (-150.0 if tid == "kamino" or tid == "mon_cala" else -160.0)))))))
	var is_mp: bool = SquadronState.mp_rotating_mode or SquadronState.mp_online_match
	var emp_cnt: int = (5 if player_fac == "empire" else 6) if is_mp else 6
	var ally_cnt: int = (5 if player_fac == "alliance" else 6) if is_mp else 5
	if not is_mp and SquadronState.has_method("get_battle_scale_mult"):
		var b_sc: float = SquadronState.get_battle_scale_mult()
		emp_cnt = clampi(int(roundf(float(emp_cnt) * b_sc)), 3, 10)
		ally_cnt = clampi(int(roundf(float(ally_cnt) * b_sc)), 2, 9)
	if tid == "cato_neimoidia" and not is_mp:
		# Order 66 strictly 1-vs-ALL: lone Jedi Master hunted by an entire Republic clone squadron!
		if player_fac == "alliance":
			ally_cnt = 0
			emp_cnt = clampi(emp_cnt + 2, 6, 10)
		else:
			ally_cnt = 1
			emp_cnt = clampi(emp_cnt, 5, 8)
	if SquadronState.is_mobile_mode() and not is_mp:
		if SquadronState.mobile_gfx_quality == "performance":
			emp_cnt = mini(emp_cnt, 3)
			ally_cnt = mini(ally_cnt, 2)
		elif SquadronState.mobile_gfx_quality != "high":
			emp_cnt = mini(emp_cnt, 4)
			ally_cnt = mini(ally_cnt, 3)
	_bot_spawn_seq = 0
	if _arriving_live:
		for i in range(emp_cnt):
			_pending_bot_spawns.append({"fac": "empire", "slot": i})
			_bot_spawn_seq = maxi(_bot_spawn_seq, i + 1)
		for i in range(ally_cnt):
			_pending_bot_spawns.append({"fac": "alliance", "slot": i})
			_bot_spawn_seq = maxi(_bot_spawn_seq, i + 1)
	else:
		for i in range(emp_cnt):
			_spawn_single_bot("empire", i)
			_bot_spawn_seq = maxi(_bot_spawn_seq, i + 1)
		for i in range(ally_cnt):
			_spawn_single_bot("alliance", i)
			_bot_spawn_seq = maxi(_bot_spawn_seq, i + 1)

	for b in _all_bots:
		b.set_enemy_pool(_enemy_units if b.faction == player_fac else _ally_units)
	if ally != null:
		ally.set_enemy_targets(_enemy_units if player_fac == "alliance" else _ally_units)
	if enemy != null:
		enemy.set_enemy_targets(_ally_units if player_fac == "alliance" else _enemy_units)
	if tid == "scarif":
		var isd_tgts: Array[Node3D] = _ally_units if player_fac == "alliance" else _enemy_units
		if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
			_scarif_isd1.set_enemy_targets(isd_tgts)
		if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
			_scarif_isd2.set_enemy_targets(isd_tgts)
	elif tid == "endor_executor":
		var reb_tgts: Array[Node3D] = _enemy_units if player_fac == "alliance" else _ally_units
		for rc_cap in _endor_ds2_targets:
			if rc_cap != null and is_instance_valid(rc_cap):
				rc_cap.set_enemy_targets(reb_tgts)
	if player_fac == "alliance":
		if enemy != null:
			_enemy_units.append_array(enemy.get_alive_subsystems())
	else:
		if ally != null:
			_enemy_units.append_array(ally.get_alive_subsystems())
	if tid == "death_star" and not _ds_turbolasers.is_empty():
		var ds_tb_tgts: Array = _ally_units if player_fac == "alliance" else _enemy_units
		for tw_any in _ds_turbolasers:
			if tw_any != null and is_instance_valid(tw_any):
				tw_any.call("set_targets", ds_tb_tgts)
				if player_fac == "alliance":
					_enemy_units.append(tw_any as Node3D)
	if _vulture_perches != null:
		var cis_enemy_pool: Array[Node3D] = _ally_units if player_fac == "alliance" else _enemy_units
		var cis_list: Array[Node3D] = _enemy_units if player_fac != "empire" else _ally_units
		_vulture_perches.setup(
			fleet_parent,
			_vfx,
			_all_bots,
			cis_list,
			_radar_contacts,
			_player,
			cis_enemy_pool,
			bool(_theater.get("orbital", false)),
			_min_floor_y,
			tid == "kamino" or tid == "scarif" or tid == "mon_cala",
			_crash_fx,
			Callable(self, "_on_ai_destroyed"),
			"enemy" if player_fac != "empire" else "ally"
		)

func _get_faction_ship_pool(fac: String) -> Array:
	if fac == "empire":
		var def_e: String = str(_theater.get("enemy_ship", "tie_interceptor" if str(_theater.get("era", "gcw")) == "gcw" else "vulture"))
		var raw_e: Variant = _theater.get("enemy_ships", [def_e])
		return (raw_e as Array) if raw_e is Array else [def_e]
	var def_a: String = str(_theater.get("ship", "xwing"))
	var raw_a: Variant = _theater.get("ally_ships", [def_a])
	return (raw_a as Array) if raw_a is Array else [def_a]

func get_max_npc_heroes_for_faction(fac: String) -> int:
	var pool: Array = _get_faction_ship_pool(fac)
	return int(floor(float(ShipCatalog.get_pool_heroes(pool).size()) * 0.5))

func get_npc_occupied_heroes(fac: String) -> Dictionary:
	var out: Dictionary = {}
	for b in _all_bots:
		if not is_instance_valid(b):
			continue
		if b.faction == fac and not b.is_hyperspace_exiting and ShipCatalog.is_unique_hero_ship(b.ship_id):
			out[b.ship_id] = b.callsign
	return out

func _pick_bot_ship_id(pool: Array, fac: String, player_fac: String, exclude_ids: Array[String], rng_idx: int) -> String:
	var pool_heroes: Array[String] = ShipCatalog.get_pool_heroes(pool)
	var pool_regs: Array[String] = ShipCatalog.get_pool_regulars(pool)
	var occupied: Dictionary = get_npc_occupied_heroes(fac)
	var max_h: int = int(floor(float(pool_heroes.size()) * 0.5))
	var excl: Array[String] = []
	for ex_id in exclude_ids:
		excl.append(ex_id)
	if fac == player_fac and _player != null and is_instance_valid(_player) and not excl.has(_player.ship_id):
		excl.append(_player.ship_id)
	if _player2 != null and is_instance_valid(_player2) and _player2.faction == fac and not excl.has(_player2.ship_id):
		excl.append(_player2.ship_id)
	var free_heroes: Array[String] = []
	for hid in pool_heroes:
		var scene_taken: bool = _scene_unique_heroes.has(hid) and is_instance_valid(_scene_unique_heroes[hid])
		if not occupied.has(hid) and not excl.has(hid) and not scene_taken:
			free_heroes.append(hid)
	if occupied.size() < max_h and not free_heroes.is_empty() and (rng_idx % 2 == 1 or pool_regs.is_empty()):
		return free_heroes[rng_idx % free_heroes.size()]
	if not pool_regs.is_empty():
		return pool_regs[rng_idx % pool_regs.size()]
	# Never spawn a duplicate hero if regulars are empty: pick any remaining unused hero first!
	if not free_heroes.is_empty():
		return free_heroes[rng_idx % free_heroes.size()]
	if pool.is_empty():
		return "tie_fighter" if fac == "empire" else "xwing"
	# Final non-hero fallback so every unique hero only ever spawns 1x!
	return "delta7" if str(_theater.get("id", "")) == "cato_neimoidia" and fac == "alliance" else ("tie_fighter" if fac == "empire" else "xwing")

func _spawn_single_bot(fac: String, slot_idx: int) -> AiSquadronShip:
	var tid: String = str(_theater.get("id", "coruscant"))
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var parent_n: Node3D = _fleet_parent if (_fleet_parent != null and is_instance_valid(_fleet_parent)) else self
	var pool: Array = _get_faction_ship_pool(fac)
	var excl: Array[String] = []
	if fac == player_fac and _player != null and is_instance_valid(_player):
		excl.append(_player.ship_id)
	if SquadronState.splitscreen_enabled and not VRManager.is_vr_or_preview() and not SquadronState.is_mobile_platform():
		var is_vs: bool = (SquadronState.splitscreen_mode == "versus")
		var p2_fac: String = ("alliance" if player_fac == "empire" else "empire") if is_vs else player_fac
		if p2_fac == fac:
			var p2_sid: String = _player2.ship_id if (_player2 != null and is_instance_valid(_player2)) else SquadronState.p2_ship_id
			if not p2_sid.is_empty() and not excl.has(p2_sid):
				excl.append(p2_sid)
	var sid: String = _pick_bot_ship_id(pool, fac, player_fac, excl, slot_idx)
	if tid == "cato_neimoidia":
		if fac == "empire" and slot_idx < 3:
			sid = "arc170"
		elif fac == "alliance" and slot_idx == 0:
			var occ_cato: Dictionary = get_npc_occupied_heroes(fac)
			if not occ_cato.has("delta7_plokoon") and not excl.has("delta7_plokoon"):
				sid = "delta7_plokoon"
	var bot := AiSquadronShip.new()
	parent_n.add_child(bot)
	var names_arr: Array[String] = ENEMY_BOT_NAMES if fac == "empire" else ALLY_BOT_NAMES
	bot.callsign = names_arr[slot_idx % names_arr.size()]
	if tid == "cato_neimoidia":
		if fac == "empire":
			var cato_clone_names: Array[String] = [
				"Captain Jag (ARC-170)",
				"Clone Seven-Two",
				"CT-5534 (Wolfpack)",
				"Republic Hunter-4",
				"V-Wing Leader",
				"Clone Squadron-6",
				"Republic Escort-7",
				"Clone Vanguard-8",
				"Republic Ace-9",
				"Clone Pursuer-10",
			]
			bot.callsign = cato_clone_names[slot_idx % cato_clone_names.size()]
		else:
			bot.callsign = "Master Plo Koon"
	bot.neutral_observer = SquadronState.explorer_mode and not _engaged
	bot._player_target = _player
	bot.set_floor_limit(_min_floor_y)
	if tid == "geonosis":
		bot.set_ground_height_fn(Callable(self, "_sample_geonosis_canyon_y"))
	elif tid == "hoth" or tid == "tatooine" or tid == "jakku":
		bot.set_ground_height_fn(func(wx: float, wz: float) -> float: return _sample_surface_ground_y(tid, wx, wz))
	var crash_flr: float = -175.0 if (tid == "kamino" or tid == "mon_cala") else (-148.0 if tid == "narkina_5" else (-1260.0 if tid == "cato_neimoidia" else (-171.0 if tid == "scarif" else (-132.0 if tid == "mandalore" else -135.0))))
	bot.set_crash_fx(_crash_fx, bool(_theater.get("orbital", false)), crash_flr, tid == "kamino" or tid == "scarif" or tid == "mon_cala" or tid == "narkina_5")
	var sq_ctr: Vector3 = _sq_center_e if fac == "empire" else _sq_center_a
	var r_lo: float = 190.0 if fac == "empire" else 160.0
	var r_hi: float = 420.0 if fac == "empire" else 360.0
	var ang_mul: float = 1.04 if fac == "empire" else 1.25
	bot.setup(sid, fac, sq_ctr, randf_range(r_lo, r_hi), float(slot_idx) * ang_mul, _vfx)
	if tid == "cato_neimoidia" and fac == "empire":
		if sid == "arc170":
			bot.set("_laser_col", Color(0.24, 1.0, 0.36))
		if player_fac == "alliance" and (slot_idx == 0 or slot_idx == 1) and _player != null and is_instance_valid(_player):
			# Iconic Episode III wingmen flying behind Plo Koon right before Order 66 triggers!
			var w_off: Vector3 = Vector3(-30.0, -5.0, 46.0) if slot_idx == 0 else Vector3(32.0, -4.0, 52.0)
			bot.position = _player.spawn_pos + w_off
			bot.rotation_degrees = Vector3(-2.0, 0.0, 0.0)
			bot.neutral_observer = true
			_cato_wingmen.append(bot)
	var sq_id: int = (slot_idx / 3) + (0 if fac == "alliance" else 100)
	var sq_slot: int = slot_idx % 3
	var sq_ldr: AiSquadronShip = null
	if sq_slot > 0:
		for existing_b in _all_bots:
			if existing_b != null and is_instance_valid(existing_b) and existing_b.faction == fac and existing_b.squad_id == sq_id and existing_b.is_squad_leader:
				sq_ldr = existing_b
				break
	bot.set_squad_role(sq_id, sq_slot, sq_ldr)
	if fac != player_fac and not _enemy_caps.is_empty() and is_instance_valid(_enemy_caps[0]):
		bot.set_friendly_capital(_enemy_caps[0] as Node3D)
	bot.destroyed.connect(_on_ai_destroyed)
	bot.cinematic_event.connect(_on_ai_cinematic_event)
	_all_bots.append(bot)
	if player_fac != fac:
		_enemy_units.append(bot)
		_radar_contacts.append({"node": bot, "team": "enemy"})
	else:
		_ally_units.append(bot)
		_radar_contacts.append({"node": bot, "team": "ally"})
	bot.set_enemy_pool(_enemy_units if bot.faction == player_fac else _ally_units)
	if _hs_prestage_held:
		bot.set_process(false)
		bot.set_physics_process(false)
	return bot

func _bake_world_collisions(_tid: String) -> void:
	if _arriving_live:
		CollisionBaker.defer_active = false
		_pending_col_jobs.clear()
		if not CollisionBaker.defer_queue.is_empty():
			_pending_col_jobs.append_array(CollisionBaker.defer_queue)
			CollisionBaker.defer_queue.clear()
		# Bake up to 4 nearest tumbling asteroids synchronously so immediate sweeps & selftests pass
		for i in range(_tumbling_asteroids.size()):
			var tn: Node3D = (_tumbling_asteroids[i] as Dictionary).get("node", null) as Node3D
			if tn != null and is_instance_valid(tn):
				if i < 4:
					CollisionBaker.attach_mesh_colliders(tn, 2, true, 3.0)
				else:
					_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(tn, 2, true, 3.0))
		if _geo_core_ship != null and is_instance_valid(_geo_core_ship):
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(_geo_core_ship, 2, true, 4.0))
		if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(_scarif_hammerhead, 2, true, 3.0))
		for cap_n in _deferred_cap_colliders:
			if cap_n != null and is_instance_valid(cap_n):
				_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(cap_n, 2, true, 4.0, true))
		_deferred_cap_colliders.clear()
		if _surface_root != null:
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(_surface_root, 2, false, 2.5))
		for ch in get_children():
			if not (ch is Node3D):
				continue
			if ch == _surface_root or ch == _orbital_root or ch is SquadronCapital:
				continue
			if CollisionBaker.is_non_solid_node(ch):
				continue
			if ch.name == "SintaGlacierColonyMonolith":
				CollisionBaker.attach_mesh_colliders(ch as Node3D, 2, false, 2.5)
				continue
			_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(ch as Node3D, 2, false, 2.5))
		if _orbital_root != null:
			for och in _orbital_root.get_children():
				if not (och is Node3D) or och is SquadronCapital:
					continue
				if CollisionBaker.is_non_solid_node(och):
					continue
				_pending_col_jobs.append_array(CollisionBaker.collect_bake_jobs(och as Node3D, 2, false, 2.5))
		return
	# Dynamic moving structures first so static passes skip them via SolidCollider check.
	for ta in _tumbling_asteroids:
		var tn: Node3D = ta.get("node", null) as Node3D
		if tn != null and is_instance_valid(tn):
			CollisionBaker.attach_mesh_colliders(tn, 2, true, 3.0)
	if _geo_core_ship != null and is_instance_valid(_geo_core_ship):
		CollisionBaker.attach_mesh_colliders(_geo_core_ship, 2, true, 4.0)
	if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
		CollisionBaker.attach_mesh_colliders(_scarif_hammerhead, 2, true, 3.0)
	if _surface_root != null:
		CollisionBaker.attach_mesh_colliders(_surface_root, 2, false, 2.5)
	# Bake solid scene-level structures (Death Star trench, Coruscant armada, Endor Liberty,
	# Atollon fleet, Asteroid Cove, etc.) and solid non-skybox props under _orbital_root.
	for ch in get_children():
		if not (ch is Node3D):
			continue
		if ch == _surface_root or ch == _orbital_root or ch is SquadronCapital:
			continue
		if CollisionBaker.is_non_solid_node(ch):
			continue
		CollisionBaker.attach_mesh_colliders(ch as Node3D, 2, false, 2.5)
	if _orbital_root != null:
		for och in _orbital_root.get_children():
			if not (och is Node3D) or och is SquadronCapital:
				continue
			if CollisionBaker.is_non_solid_node(och):
				continue
			CollisionBaker.attach_mesh_colliders(och as Node3D, 2, false, 2.5)

func _seed_cinematic_laser_fire() -> void:
	var tid: String = str(_theater["id"])
	if tid == "cato_neimoidia":
		return
	var is_cw: bool = (str(_theater.get("era", "")) == "clone_wars") or (tid == "coruscant" or tid == "naboo")
	var ally_col := Color(0.22, 0.78, 1.0) if is_cw else Color(1.0, 0.22, 0.16)
	var enemy_col := Color(1.0, 0.20, 0.16) if is_cw else Color(0.22, 1.0, 0.34)
	var base_y: float = (1615.0 + SCARIF_ORBIT_Y_SHIFT) if tid == "scarif" else (62.0 if tid == "geonosis" else 96.0)
	for i in range(8):
		var fx := -220.0 + float(i) * 58.0
		if tid == "geonosis" and absf(fx) < 75.0:
			fx += 110.0 if (i % 2 == 0) else -110.0
		var fy := base_y + float(i % 4) * 26.0
		var fz := (-520.0 if tid == "geonosis" else -320.0) + float(i % 3) * 150.0
		var d := Vector3(0.42 - float(i % 5) * 0.16, -0.06 + float(i % 3) * 0.05, 1.0).normalized()
		_vfx.fire_bolt(Vector3(fx, fy, fz), d, 580.0, enemy_col, 1.25, 0.90, "empire", 0.0, false)
		var ox := 190.0 - float(i) * 52.0
		if tid == "geonosis" and absf(ox) < 75.0:
			ox += 115.0 if (i % 2 == 0) else -115.0
		var oy := base_y + 16.0 + float(i % 3) * 28.0
		var oz := (-60.0 if tid == "geonosis" else 190.0) - float(i % 4) * 95.0
		var d2 := Vector3(-0.28 + float(i % 4) * 0.14, 0.04, -1.0).normalized()
		_vfx.fire_bolt(Vector3(ox, oy, oz), d2, 600.0, ally_col, 1.20, 0.88, "alliance", 0.0, false)
	if tid == "scarif":
		for i in range(4):
			var sx := -210.0 + float(i) * 125.0
			var sy := 115.0 + float(i % 3) * 28.0
			var d3 := Vector3(0.18 - float(i % 3) * 0.16, -0.08, -1.0).normalized()
			_vfx.fire_bolt(Vector3(sx, sy, 140.0), d3, 620.0, ally_col, 1.20, 0.88, "alliance", 0.0, false)

func _set_scarif_hh_thrust(mult: float) -> void:
	var m := clampf(mult, 0.6, 4.0)
	if _scarif_hh_thruster_mats.size() >= 1:
		var cm: StandardMaterial3D = _scarif_hh_thruster_mats[0]
		if cm != null:
			cm.emission_energy_multiplier = 4.2 * m
	if _scarif_hh_thruster_mats.size() >= 2:
		var pm: Material = _scarif_hh_thruster_mats[1] as Material
		if pm is ShaderMaterial:
			(pm as ShaderMaterial).set_shader_parameter("gain", 2.2 * m)
	var p_sc := lerpf(0.95, 2.05, clampf((m - 1.0) / 2.5, 0.0, 1.0))
	for piv in _scarif_hh_plumes:
		if is_instance_valid(piv):
			piv.scale = Vector3(p_sc, 1.0 + (p_sc - 1.0) * 0.22, 1.0 + (p_sc - 1.0) * 0.22)
	if _scarif_hh_light != null and is_instance_valid(_scarif_hh_light):
		_scarif_hh_light.light_energy = 14.0 * m

func _spawn_scarif_debris_piece(glb_path: String, ext: float, pos: Vector3, vel: Vector3, spin: Vector3, spawn_t: float) -> void:
	if _orbital_root == null or not ResourceLoader.exists(glb_path):
		return
	var d := ShipCatalog.instantiate_glb(glb_path, ext, randf() * 360.0, false)
	d.position = pos
	CinemaFX._disable_shadow_recursive(d)
	_orbital_root.add_child(d)
	_scarif_debris_nodes.append({
		"node": d,
		"base_pos": pos,
		"vel": vel,
		"spin": spin,
		"spawn_t": spawn_t,
	})

func _spawn_scarif_isd_collision_debris() -> void:
	if _scarif_debris_spawned:
		return
	_scarif_debris_spawned = true
	var oy: float = SCARIF_ORBIT_Y_SHIFT
	_spawn_scarif_debris_piece("res://assets/og/isd_debris_bridge.glb", 115.0, Vector3(205.0, 1685.0 + oy, -565.0), Vector3(26.0, 16.0, 14.0), Vector3(0.42, 0.58, -0.36), 6.2)
	_spawn_scarif_debris_piece("res://assets/og/isd_debris_mid.glb", 135.0, Vector3(145.0, 1620.0 + oy, -510.0), Vector3(-14.0, -28.0, 22.0), Vector3(-0.32, 0.44, 0.52), 6.2)
	_spawn_scarif_debris_piece("res://assets/og/isd_debris_bow.glb", 105.0, Vector3(175.0, 1605.0 + oy, -475.0), Vector3(18.0, -34.0, 30.0), Vector3(0.36, -0.42, 0.28), 6.2)
	if _vfx != null:
		_vfx.spawn_explosion(Vector3(145.0, 1620.0 + oy, -525.0), 8.2, Color(1.0, 0.54, 0.14), true)
		_vfx.spawn_explosion(Vector3(215.0, 1682.0 + oy, -580.0), 7.6, Color(1.0, 0.46, 0.10), true)
		_vfx.spawn_explosion(Vector3(175.0, 1595.0 + oy, -490.0), 6.4, Color(1.0, 0.62, 0.18), true)
	FlightAudio.play_sfx("exp_capital", -3.0)
	if _player != null:
		_player.add_camera_shake(0.78)

func _shatter_scarif_gate() -> void:
	if _scarif_gate_shattered:
		return
	_scarif_gate_shattered = true
	var oy: float = SCARIF_ORBIT_Y_SHIFT
	if _scarif_gate != null and is_instance_valid(_scarif_gate):
		_scarif_gate.visible = false
		_scarif_gate.alive = false
		_scarif_gate.set_colliders_enabled(false)
	if _scarif_skybox_gate != null and is_instance_valid(_scarif_skybox_gate):
		_scarif_skybox_gate.visible = false
	# Shattered Shield Gate perimeter ring chunks + burning ISD stern wreckage (keeping center dive path open!)
	var ring_debris: Array = [
		["res://assets/og/tdebris01.glb", 140.0, Vector3(-250.0, 1415.0 + oy, -520.0), Vector3(-34.0, 12.0, 18.0), Vector3(0.35, 0.48, -0.28)],
		["res://assets/og/tdebris02.glb", 135.0, Vector3(255.0, 1408.0 + oy, -515.0), Vector3(36.0, -14.0, 16.0), Vector3(-0.28, 0.40, 0.36)],
		["res://assets/og/tdebris03.glb", 125.0, Vector3(-165.0, 1412.0 + oy, -735.0), Vector3(-24.0, 10.0, -28.0), Vector3(0.42, -0.34, 0.25)],
		["res://assets/og/tdebris01.glb", 120.0, Vector3(175.0, 1404.0 + oy, -305.0), Vector3(22.0, -18.0, 32.0), Vector3(-0.36, 0.32, -0.44)],
		["res://assets/og/isd_debris_stern.glb", 155.0, Vector3(-190.0, 1375.0 + oy, -455.0), Vector3(-28.0, -32.0, 22.0), Vector3(0.26, 0.34, -0.40)],
		["res://assets/og/tdebris02.glb", 115.0, Vector3(210.0, 1392.0 + oy, -680.0), Vector3(26.0, -22.0, -24.0), Vector3(-0.40, -0.28, 0.34)],
	]
	for rd in ring_debris:
		_spawn_scarif_debris_piece(str(rd[0]), float(rd[1]), rd[2] as Vector3, rd[3] as Vector3, rd[4] as Vector3, 12.8)
	if _vfx != null:
		_vfx.spawn_explosion(Vector3(0.0, 1410.0 + oy, -520.0), 11.5, Color(0.36, 0.92, 1.0), true)
		_vfx.spawn_explosion(Vector3(-185.0, 1412.0 + oy, -520.0), 8.5, Color(1.0, 0.54, 0.14), true)
		_vfx.spawn_explosion(Vector3(195.0, 1408.0 + oy, -510.0), 8.5, Color(1.0, 0.48, 0.12), true)

func _enter_scarif_act2() -> void:
	if _scarif_act >= 2:
		return
	_scarif_act = 2
	if _scarif_isd1 != null and is_instance_valid(_scarif_isd1) and _vfx != null:
		_vfx.spawn_explosion(_scarif_isd1.global_position + Vector3(0.0, 35.0, -80.0), 6.2, Color(0.28, 0.86, 1.0), true)
	if _hud != null:
		_hud.show_notice("ISD PERSECUTOR DISABLED - CALLING HAMMERHEAD CORVETTE!", Color(0.38, 0.92, 1.0), 4.2)

func _start_scarif_hammerhead_ram() -> void:
	if _scarif_ram_t >= 0.0:
		return
	_scarif_act = 3
	_scarif_ram_t = 0.0
	if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
		_scarif_isd1.scripted_cinema = true
		_scarif_isd1.alive = true
		_scarif_isd1.visible = true
		_scarif_isd1.shields_up = false
	if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
		_scarif_isd2.scripted_cinema = true
	if _scarif_gate != null and is_instance_valid(_scarif_gate):
		_scarif_gate.scripted_cinema = true
	if _scarif_ram_ctrl != null and is_instance_valid(_scarif_ram_ctrl):
		_scarif_ram_ctrl.start_ram()
	if _hud != null:
		_hud.show_notice("HAMMERHEAD CORVETTE FULL BURN - RAMMING ISD PERSECUTOR!", Color(1.0, 0.86, 0.36), 4.6)

func _apply_scarif_ram_pose(t: float, spawn_fx: bool, dt: float) -> void:
	# 4-Stage Rogue One Hammerhead Corvette -> ISD Persecutor -> ISD Intimidator -> Shield Gate sequence (0..16.5s)
	if _scarif_ram_ctrl != null and is_instance_valid(_scarif_ram_ctrl):
		_scarif_ram_ctrl.apply_pose(t, spawn_fx, dt)
		return
	var oy: float = SCARIF_ORBIT_Y_SHIFT
	if t < 4.0:
		# Stage 3A (0.0..4.0s): Full burn charge nose-first into Persecutor port flank
		var u := clampf(t / 4.0, 0.0, 1.0)
		var e := u * u * (2.2 - 1.2 * u)
		_set_scarif_hh_thrust(lerpf(1.2, 3.5, clampf(u * 1.6, 0.0, 1.0)))
		if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
			_scarif_hammerhead.position = Vector3(lerpf(-620.0, -398.0, e), lerpf(1645.0 + oy, 1650.0 + oy, e), -520.0)
			_scarif_hammerhead.rotation_degrees = Vector3(0.0, 0.0, lerpf(0.0, -3.0, e))
		if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
			_scarif_isd1.position = Vector3(-240.0, 1650.0 + oy, -520.0)
			_scarif_isd1.rotation_degrees = Vector3.ZERO
		if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
			_scarif_isd2.position = Vector3(245.0, 1625.0 + oy, -520.0)
			_scarif_isd2.rotation_degrees = Vector3.ZERO
		if spawn_fx and t >= 3.8 and not _scarif_hh_impacted:
			_scarif_hh_impacted = true
			if _vfx != null:
				_vfx.spawn_explosion(Vector3(-312.0, 1650.0 + oy, -520.0), 6.8, Color(1.0, 0.56, 0.16), true)
				_vfx.spawn_explosion(Vector3(-308.0, 1656.0 + oy, -502.0), 4.6, Color(0.45, 0.92, 1.0), true)
			FlightAudio.play_sfx("exp_capital", -4.5)
			if _player != null:
				_player.add_camera_shake(0.68)
	elif t < 8.5:
		# Stage 3B (4.0..8.5s): Shoves Persecutor sideways into Intimidator port flank & bridge
		var u := clampf((t - 4.0) / 4.5, 0.0, 1.0)
		var e := u * u * (3.0 - 2.0 * u)
		_set_scarif_hh_thrust(3.5)
		var p1_pos := Vector3(lerpf(-240.0, 110.0, e), lerpf(1650.0 + oy, 1585.0 + oy, e), lerpf(-520.0, -535.0, e))
		var p1_rot := Vector3(lerpf(0.0, -8.0, e), lerpf(0.0, 22.0, e), lerpf(0.0, -22.0, e))
		if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
			_scarif_isd1.position = p1_pos
			_scarif_isd1.rotation_degrees = p1_rot
		if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
			_scarif_hammerhead.position = p1_pos + Vector3(-162.0, 4.0, 14.0)
			_scarif_hammerhead.rotation_degrees = Vector3(0.0, lerpf(0.0, 14.0, e), lerpf(-3.0, -14.0, e))
		var hit_u := clampf((u - 0.42) / 0.58, 0.0, 1.0)
		if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
			_scarif_isd2.position = Vector3(lerpf(245.0, 205.0, hit_u), lerpf(1625.0 + oy, 1560.0 + oy, hit_u), lerpf(-520.0, -510.0, hit_u))
			_scarif_isd2.rotation_degrees = Vector3(lerpf(0.0, -12.0, hit_u), lerpf(0.0, -8.0, hit_u), lerpf(0.0, 18.0, hit_u))
		if spawn_fx and u >= 0.48:
			_spawn_scarif_isd_collision_debris()
			_scarif_ram_boom_cd -= dt
			if _scarif_ram_boom_cd <= 0.0 and _vfx != null:
				_scarif_ram_boom_cd = 0.42
				var seam := p1_pos.lerp(Vector3(215.0, 1595.0 + oy, -520.0), 0.58)
				_vfx.spawn_explosion(seam + Vector3(randf_range(-42.0, 42.0), randf_range(-18.0, 44.0), randf_range(-52.0, 52.0)), randf_range(4.8, 7.2), Color(1.0, 0.52, 0.14), true)
	elif t < 12.8:
		# Stage 3C (8.5..12.8s): Hammerhead breaks away port-up while twin locked burning ISDs plunge into Shield Gate
		var u := clampf((t - 8.5) / 4.3, 0.0, 1.0)
		var e := u * u * (3.0 - 2.0 * u)
		var dive_e := pow(u, 1.45)
		_set_scarif_hh_thrust(lerpf(3.5, 1.6, u))
		if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
			_scarif_hammerhead.position = Vector3(lerpf(-52.0, -480.0, e), lerpf(1589.0 + oy, 1740.0 + oy, e), lerpf(-521.0, -340.0, e))
			_scarif_hammerhead.rotation_degrees = Vector3(lerpf(0.0, 14.0, e), lerpf(14.0, 148.0, e), lerpf(-14.0, 24.0, e))
		if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
			_scarif_isd1.position = Vector3(lerpf(110.0, -38.0, dive_e), lerpf(1585.0 + oy, 1345.0 + oy, dive_e), lerpf(-535.0, -515.0, dive_e))
			_scarif_isd1.rotation_degrees = Vector3(lerpf(-8.0, -44.0, dive_e), lerpf(22.0, 34.0, dive_e), lerpf(-22.0, -36.0, dive_e))
		if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
			_scarif_isd2.position = Vector3(lerpf(205.0, 58.0, dive_e), lerpf(1560.0 + oy, 1338.0 + oy, dive_e), lerpf(-510.0, -525.0, dive_e))
			_scarif_isd2.rotation_degrees = Vector3(lerpf(-12.0, -40.0, dive_e), lerpf(-8.0, -24.0, dive_e), lerpf(18.0, 28.0, dive_e))
		if spawn_fx:
			_spawn_scarif_isd_collision_debris()
			_scarif_ram_boom_cd -= dt
			if _scarif_ram_boom_cd <= 0.0 and _vfx != null:
				_scarif_ram_boom_cd = 0.36
				_vfx.spawn_explosion(Vector3(randf_range(-85.0, 85.0), lerpf(1540.0 + oy, 1385.0 + oy, dive_e), randf_range(-575.0, -465.0)), randf_range(5.4, 8.0), Color(1.0, 0.50, 0.12), true)
			if t >= 11.4 and not _scarif_gate_crashed:
				_scarif_gate_crashed = true
				_trigger_scarif_shield_impact(Vector3(0.0, 1410.0 + oy, -520.0))
				FlightAudio.play_sfx("shield_break", -3.0)
				FlightAudio.play_sfx("exp_capital", -2.0)
				if _vfx != null:
					_vfx.spawn_explosion(Vector3(0.0, 1415.0 + oy, -520.0), 10.5, Color(0.32, 0.90, 1.0), true)
					_vfx.spawn_explosion(Vector3(-48.0, 1425.0 + oy, -505.0), 9.2, Color(1.0, 0.54, 0.14), true)
					_vfx.spawn_explosion(Vector3(56.0, 1422.0 + oy, -535.0), 8.8, Color(1.0, 0.46, 0.10), true)
				if _player != null:
					_player.add_camera_shake(1.0)
				if _lens_fx != null:
					_lens_fx.trigger_flare(Color(0.36, 0.92, 1.0), 0.92, Vector2(0.50, 0.54), 1.05)
	else:
		# Stage 3D (12.8..16.0s): Shield Gate shatters, skybox gate hidden, radial planetary shield collapse!
		var u := clampf((t - 12.8) / 3.2, 0.0, 1.0)
		_set_scarif_hh_thrust(1.2)
		if _scarif_hammerhead != null and is_instance_valid(_scarif_hammerhead):
			_scarif_hammerhead.position = Vector3(-480.0 - u * 90.0, 1740.0 + oy + u * 25.0, -340.0 + u * 60.0)
			_scarif_hammerhead.rotation_degrees = Vector3(14.0, 148.0, 24.0)
		if spawn_fx:
			_spawn_scarif_isd_collision_debris()
			_shatter_scarif_gate()
		if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
			_scarif_isd1.alive = false
			_scarif_isd1.position = Vector3(lerpf(-38.0, -165.0, u), lerpf(1345.0 + oy, 1145.0 + oy, u), lerpf(-515.0, -490.0, u))
			_scarif_isd1.rotation_degrees = Vector3(lerpf(-44.0, -58.0, u), 34.0, lerpf(-36.0, -48.0, u))
			_scarif_isd1.visible = (u < 0.96)
			_scarif_isd1.set_colliders_enabled(u < 0.96)
		if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
			_scarif_isd2.alive = false
			_scarif_isd2.position = Vector3(lerpf(58.0, 185.0, u), lerpf(1338.0 + oy, 1140.0 + oy, u), lerpf(-525.0, -545.0, u))
			_scarif_isd2.rotation_degrees = Vector3(lerpf(-40.0, -54.0, u), -24.0, lerpf(28.0, 42.0, u))
			_scarif_isd2.visible = (u < 0.96)
			_scarif_isd2.set_colliders_enabled(u < 0.96)
		_scarif_collapse_t = u
		if _scarif_shield_mat != null:
			_scarif_shield_mat.set_shader_parameter("collapse_t", _scarif_collapse_t)
		if _atmo_transition != null:
			_atmo_transition.set_planetary_shield(1.0 - _scarif_collapse_t)
		if t >= 13.0 and not _planetary_shield_broken:
			_planetary_shield_broken = true
			_scarif_act = 4
			if _hud != null:
				_hud.show_notice("SHIELD GATE DESTROYED - DIVE TO SCARIF SURFACE!", Color(0.38, 0.96, 1.0), 5.5)
		if _scarif_collapse_t >= 1.0:
			if _planetary_shield_dome != null and is_instance_valid(_planetary_shield_dome):
				_planetary_shield_dome.visible = false
			if _atmo_transition != null:
				_atmo_transition.set_planetary_shield(0.0)
				_atmo_transition.set_planetary_shield_collapsed(true)

	# Deterministically tumble spawned ISD & Shield Gate debris chunks
	for dd in _scarif_debris_nodes:
		var dn: Node3D = dd["node"]
		if not is_instance_valid(dn):
			continue
		var age := maxf(0.0, t - float(dd["spawn_t"]))
		dn.position = (dd["base_pos"] as Vector3) + (dd["vel"] as Vector3) * age
		dn.rotation = (dd["spin"] as Vector3) * age

func _break_scarif_shield_immediate(with_gate_debris: bool = false) -> void:
	if _scarif_ram_ctrl != null and is_instance_valid(_scarif_ram_ctrl):
		_scarif_ram_ctrl.break_shield_immediate(with_gate_debris)
	_planetary_shield_broken = true
	_scarif_act = maxi(_scarif_act, 4)
	_scarif_collapse_t = 1.0
	if _scarif_shield_mat != null:
		_scarif_shield_mat.set_shader_parameter("collapse_t", 1.0)
	if _planetary_shield_dome != null and is_instance_valid(_planetary_shield_dome):
		_planetary_shield_dome.visible = false
	if with_gate_debris:
		_shatter_scarif_gate()
	else:
		if _scarif_gate != null and is_instance_valid(_scarif_gate):
			_scarif_gate.visible = false
			_scarif_gate.alive = false
			_scarif_gate.set_colliders_enabled(false)
		if _scarif_skybox_gate != null and is_instance_valid(_scarif_skybox_gate):
			_scarif_skybox_gate.visible = false
	if _scarif_isd1 != null and is_instance_valid(_scarif_isd1):
		_scarif_isd1.alive = false
		_scarif_isd1.visible = false
		_scarif_isd1.set_colliders_enabled(false)
	if _scarif_isd2 != null and is_instance_valid(_scarif_isd2):
		_scarif_isd2.alive = false
		_scarif_isd2.visible = false
		_scarif_isd2.set_colliders_enabled(false)
	if _atmo_transition != null:
		_atmo_transition.set_planetary_shield(0.0)
		_atmo_transition.set_planetary_shield_collapsed(true)

func _set_scarif_surface_ds_alpha(alpha: float) -> void:
	if _world_env != null and CinemaFX.has_method("set_scarif_surface_death_star"):
		CinemaFX.call("set_scarif_surface_death_star", _world_env, clampf(alpha, 0.0, 1.0))

func _update_scarif_sequence(delta: float) -> void:
	if _scarif_preview_locked:
		return
	_scarif_timer += delta
	if _scarif_ground_battle != null and is_instance_valid(_scarif_ground_battle):
		_scarif_ground_battle.call("update_battle", delta, false)

	# Advance dynamic shield impact shockwave ripple
	if _scarif_impact_t < 1.5:
		_scarif_impact_t = minf(1.5, _scarif_impact_t + delta * 0.72)
		if _scarif_shield_mat != null:
			_scarif_shield_mat.set_shader_parameter("impact_t", _scarif_impact_t)

	# Safety auto-progression for Explorer / passive play (Act 1 -> Act 2 at 32s, Act 2 -> Act 3 at 62s)
	if _scarif_act == 1 and _scarif_timer >= 32.0:
		_enter_scarif_act2()
	elif _scarif_act == 2:
		_scarif_ion_cd -= delta
		if _scarif_ion_cd <= 0.0 and _scarif_isd1 != null and is_instance_valid(_scarif_isd1) and _vfx != null:
			_scarif_ion_cd = 0.85
			var off := Vector3(randf_range(-90.0, 90.0), randf_range(-10.0, 48.0), randf_range(-120.0, 120.0))
			_vfx.spawn_explosion(_scarif_isd1.global_position + off, randf_range(2.6, 4.4), Color(0.28, 0.86, 1.0), false)
		if _scarif_timer >= 62.0:
			_start_scarif_hammerhead_ram()

	# Run 4-Stage Hammerhead Ram Choreography while active
	if _scarif_ram_t >= 0.0 and _scarif_ram_t < 16.5:
		_scarif_ram_t += delta
		_apply_scarif_ram_pose(_scarif_ram_t, true, delta)

	# Strictly keep orbital planetary shield membrane hidden on Scarif surface or after shield collapse
	if _planetary_shield_dome != null and is_instance_valid(_planetary_shield_dome):
		if _planetary_shield_broken or (_player != null and is_instance_valid(_player) and _player.global_position.y < 1100.0):
			_planetary_shield_dome.visible = false

	# Post-breach Scarif Surface Death Star I reveal + Acts 5 & 6
	if _planetary_shield_broken:
		if _player != null and is_instance_valid(_player) and _player.global_position.y < 920.0:
			if _scarif_ds_alpha < 1.0:
				_scarif_ds_alpha = minf(1.0, _scarif_ds_alpha + delta / 3.5)
				_set_scarif_surface_ds_alpha(_scarif_ds_alpha)
			if _scarif_ds_alpha >= 0.25 and not _scarif_ds_announced:
				_scarif_ds_announced = true
				if _hud != null:
					_hud.show_notice("DEATH STAR DETECTED IN SCARIF SKY!", Color(0.76, 0.90, 1.0), 4.5)
		if _scarif_act < 5 and _scarif_timer >= 240.0:
			_scarif_act = 5
			if _scarif_reinforce == null:
				_scarif_reinforce = SquadronCapital.new()
				_scarif_reinforce.position = Vector3(740.0, 1780.0 + SCARIF_ORBIT_Y_SHIFT, -1380.0)
				_orbital_root.add_child(_scarif_reinforce)
				_scarif_reinforce.setup("ISD Avenger", "res://assets/fotg/isd.glb", "empire", 880.0, _vfx, -22.0)
				_enemy_units.append(_scarif_reinforce)
		elif _scarif_act < 6 and _scarif_timer >= 360.0:
			_scarif_act = 6
			if _scarif_ds_alpha > 0.5:
				if _scarif_beam == null:
					var ds_dir: Vector3 = Vector3(-0.22, 0.24, -0.94).normalized()
					var target_p := Vector3(SCARIF_CITADEL_XZ.x, -165.0, SCARIF_CITADEL_XZ.y)
					var beam_orig: Vector3 = target_p + ds_dir * 4200.0
					_scarif_beam = MeshInstance3D.new()
					_scarif_beam.name = "ScarifSuperlaserBeam"
					var bm := CylinderMesh.new()
					bm.top_radius = 14.0
					bm.bottom_radius = 32.0
					bm.height = beam_orig.distance_to(target_p)
					bm.radial_segments = 16
					_scarif_beam.mesh = bm
					var bsh := Shader.new()
					bsh.code = SUPERLASER_BEAM_SHADER
					var bmat := ShaderMaterial.new()
					bmat.shader = bsh
					bmat.set_shader_parameter("beam_col", Color(0.18, 1.0, 0.42))
					bmat.set_shader_parameter("core_col", Color(0.90, 1.0, 0.94))
					bmat.set_shader_parameter("intensity", 5.8)
					bmat.set_shader_parameter("pulse_speed", 11.0)
					_scarif_beam.material_override = bmat
					_scarif_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					add_child(_scarif_beam)
					_orient_cylinder_between(_scarif_beam, beam_orig, target_p)
			elif _scarif_death_star == null:
				_scarif_death_star = ShipCatalog.instantiate_glb("res://assets/og/ds_globe.glb", 1800.0, 12.0)
				_scarif_death_star.name = "SkyboxScarifDeathStar"
				_scarif_death_star.position = Vector3(-1100.0, 1850.0, -3200.0)
				_apply_distant_atmo_ship(_scarif_death_star, Color(0.56, 0.78, 0.94), 0.44, 0.42, 0.72)
				add_child(_scarif_death_star)
				_scarif_beam = MeshInstance3D.new()
				_scarif_beam.name = "ScarifSuperlaserBeam"
				var bm2 := CylinderMesh.new(); bm2.top_radius = 16.0; bm2.bottom_radius = 28.0; bm2.height = 3200.0
				_scarif_beam.mesh = bm2
				_scarif_beam.position = Vector3(-520.0, 920.0, -1720.0)
				_scarif_beam.rotation_degrees = Vector3(62.0, 0.0, -28.0)
				var bmat2 := StandardMaterial3D.new()
				bmat2.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				bmat2.albedo_color = Color(0.28, 1.0, 0.42)
				bmat2.emission_enabled = true
				bmat2.emission = Color(0.22, 1.0, 0.36)
				bmat2.emission_energy_multiplier = 6.5
				_scarif_beam.material_override = bmat2
				add_child(_scarif_beam)

func setup_scarif_surface_ds_preview() -> void:
	if _player == null or str(_theater["id"]) != "scarif":
		return
	_break_scarif_shield_immediate(false)
	_scarif_preview_locked = true
	_player.set_process(false)
	_scarif_ds_alpha = 1.0
	_scarif_ds_announced = true
	_player.position = Vector3(45.0, 28.0, 320.0)
	_player.rotation_degrees = Vector3(6.0, 14.0, -16.0)
	if _atmo_transition != null:
		_atmo_transition.set_preview_state(0.0, 0.0)
		_atmo_transition.update_now()
		if _hud != null:
			_hud.set_altitude_status(28.0, _atmo_transition.get_phase_label())
	_set_scarif_surface_ds_alpha(1.0)
	var cam_w: Vector3 = _player.position + Vector3(-6.0, 2.6, 17.5)
	var look_dir: Vector3 = Vector3(-0.21, 0.145, -0.967).normalized()
	_player.set_preview_camera(cam_w, cam_w + look_dir * 1200.0, Vector3.UP, 60.0)
	if _hud != null:
		_hud.show_notice("DEATH STAR DETECTED IN SCARIF SKY!", Color(0.76, 0.90, 1.0), 4.5)

func setup_sinta_glacier_preview(cam_pos: Vector3, look_pos: Vector3, fov: float = 52.0, show_player: bool = false, player_pos: Vector3 = Vector3.ZERO, player_rot_deg: Vector3 = Vector3.ZERO) -> void:
	if _player == null or str(_theater["id"]) != "sinta_glacier":
		return
	_player.set_process(false)
	_player.set_physics_process(false)
	_player.visible = show_player
	if show_player:
		_player.cam_mode = 0
		if _player.has_method("_sync_camera_mode_state"):
			_player.call("_sync_camera_mode_state", true)
		_player.position = player_pos
		_player.rotation_degrees = player_rot_deg
	if _hud != null:
		_hud.visible = false
	if _touch_controls != null:
		_touch_controls.set_suppressed(true)
	_player.set_preview_camera(cam_pos, look_pos, Vector3.UP, fov)

func setup_scarif_ground_battle_preview(cam_pos: Vector3, look_pos: Vector3, advance_t: float = 0.0, fov: float = 58.0) -> void:
	if _player == null or str(_theater["id"]) != "scarif":
		return
	_break_scarif_shield_immediate(false)
	_scarif_preview_locked = true
	_player.set_process(false)
	_player.visible = false
	_player.global_position = Vector3(cam_pos.x, minf(cam_pos.y, -40.0), cam_pos.z)
	if _atmo_transition != null:
		_atmo_transition.set_preview_state(0.0, 0.0)
		_atmo_transition.update_now()
	if _surface_root != null:
		_surface_root.visible = true
	if _water_lightning != null:
		_water_lightning.call("_snap_ocean_to", cam_pos)
	if advance_t > 0.0:
		for w in _scarif_walkers:
			if is_instance_valid(w) and w.has_method("step_for_test"):
				w.call("step_for_test", advance_t, true)
		if _scarif_ground_battle != null and is_instance_valid(_scarif_ground_battle):
			_scarif_ground_battle.call("step_for_test", advance_t)
	_player.set_preview_camera(cam_pos, look_pos, Vector3.UP, fov)

func _apply_starkiller_drain_state(drain_t: float) -> void:
	var dt_clamped: float = clampf(drain_t, 0.0, 1.0)
	if CinemaFX.has_method("apply_starkiller_drain"):
		CinemaFX.call("apply_starkiller_drain", _world_env, _key_sun, _fill, dt_clamped)
	if _ext_theater != null and _ext_theater.has_method("set_starkiller_drain_fx"):
		_ext_theater.call("set_starkiller_drain_fx", dt_clamped)
	if dt_clamped >= 0.60 and not _starkiller_headlights_auto:
		_starkiller_headlights_auto = true
		if _player != null:
			_player.set_headlights_enabled(true, true)
		if _player2 != null:
			_player2.set_headlights_enabled(true, true)

func get_starkiller_drain_t() -> float:
	return _starkiller_drain_t

func setup_starkiller_preview(drain_t: float) -> void:
	if _player == null or str(_theater["id"]) != "starkiller_base":
		return
	_starkiller_preview_locked = true
	_starkiller_drain_t = clampf(drain_t, 0.0, 1.0)
	_starkiller_headlights_auto = false
	_player.set_process(false)
	_player.position = Vector3(32.0, 18.0, 165.0)
	_player.rotation_degrees = Vector3(-4.0, 8.0, -14.0)
	if _starkiller_drain_t >= 0.60:
		_player.set_headlights_enabled(true, true)
		_starkiller_headlights_auto = true
	else:
		_player.set_headlights_enabled(false, true)
	_apply_starkiller_drain_state(_starkiller_drain_t)
	var cam_w: Vector3 = _player.position + Vector3(-18.0, 14.0, 38.0)
	var look_w := Vector3(0.0, 14.0, -680.0)
	_player.set_preview_camera(cam_w, look_w, Vector3.UP, 64.0)
	if _hud != null:
		var pct: int = int(roundf(_starkiller_drain_t * 100.0))
		if _starkiller_drain_t >= 0.95:
			_hud.show_notice("STAR EXTINGUISHED - TOTAL DARKNESS", Color(1.0, 0.20, 0.14), 4.0)
		elif _starkiller_drain_t >= 0.50:
			_hud.show_notice("SOLAR DRAIN %d%% - DUSK FALLING" % pct, Color(1.0, 0.52, 0.24), 4.0)

func setup_scarif_hammerhead_preview(ram_t: float) -> void:
	if _player == null or str(_theater["id"]) != "scarif":
		return
	_scarif_preview_locked = true
	_player.set_process(false)
	_start_scarif_hammerhead_ram()
	_scarif_ram_t = clampf(ram_t, 0.0, 16.5)
	if _scarif_ram_ctrl != null and is_instance_valid(_scarif_ram_ctrl):
		_apply_scarif_ram_pose(_scarif_ram_t, true, 0.016)
		var cam_info: Dictionary = _scarif_ram_ctrl.get_recommended_preview_camera(_scarif_ram_t)
		_player.position = cam_info["player_pos"] as Vector3
		_player.rotation_degrees = cam_info["player_rot"] as Vector3
		_player.set_preview_camera(cam_info["cam_pos"] as Vector3, cam_info["look_pos"] as Vector3, Vector3.UP, float(cam_info["fov"]))
		if _hud != null:
			_hud.show_notice(str(cam_info["notice"]), cam_info["notice_col"] as Color, 4.5)
		if _atmo_transition != null:
			_atmo_transition.update_now()
		return
	if _scarif_ram_t >= 3.8:
		_scarif_hh_impacted = true
	if _scarif_ram_t >= 6.16:
		_spawn_scarif_isd_collision_debris()
	var oy: float = SCARIF_ORBIT_Y_SHIFT
	if _scarif_ram_t >= 11.4 and _scarif_ram_t < 12.8:
		_scarif_gate_crashed = true
		_trigger_scarif_shield_impact(Vector3(0.0, 1410.0 + oy, -520.0))
	elif _scarif_ram_t >= 12.8:
		_scarif_gate_crashed = true
		_scarif_impact_t = 1.5
		if _scarif_shield_mat != null:
			_scarif_shield_mat.set_shader_parameter("impact_t", 1.5)
		_shatter_scarif_gate()
	_apply_scarif_ram_pose(_scarif_ram_t, true, 0.016)
	if _scarif_ram_t >= 4.0 and _scarif_ram_t < 8.5:
		if _vfx != null:
			_vfx.spawn_explosion(Vector3(145.0, 1620.0 + oy, -520.0), 8.6, Color(1.0, 0.56, 0.16), false)
			_vfx.spawn_explosion(Vector3(212.0, 1672.0 + oy, -565.0), 7.4, Color(1.0, 0.46, 0.10), false)
			_vfx.spawn_explosion(Vector3(-85.0, 1618.0 + oy, -520.0), 5.2, Color(1.0, 0.62, 0.22), false)
		_player.position = Vector3(-165.0, 1755.0 + oy, 265.0)
		_player.rotation_degrees = Vector3(-10.0, -10.0, -14.0)
		var cam_w := Vector3(-235.0, 1795.0 + oy, 305.0)
		var look_w := Vector3(12.0, 1595.0 + oy, -520.0)
		_player.set_preview_camera(cam_w, look_w, Vector3.UP, 58.0)
		if _hud != null:
			_hud.show_notice("HAMMERHEAD CORVETTE RAMMING ISD PERSECUTOR!", Color(1.0, 0.86, 0.36), 4.0)
	else:
		if _vfx != null:
			_vfx.spawn_explosion(Vector3(0.0, 1415.0 + oy, -520.0), 11.8, Color(0.38, 0.94, 1.0), false)
			_vfx.spawn_explosion(Vector3(-42.0, 1425.0 + oy, -505.0), 9.5, Color(1.0, 0.54, 0.14), false)
			_vfx.spawn_explosion(Vector3(58.0, 1418.0 + oy, -535.0), 9.0, Color(1.0, 0.48, 0.12), false)
		_player.position = Vector3(28.0, 1710.0 + oy, 420.0)
		_player.rotation_degrees = Vector3(-16.0, 4.0, -12.0)
		var cam_w2 := Vector3(12.0, 1765.0 + oy, 480.0)
		var look_w2 := Vector3(0.0, 1410.0 + oy, -520.0)
		_player.set_preview_camera(cam_w2, look_w2, Vector3.UP, 64.0)
		if _hud != null:
			_hud.show_notice("SHIELD GATE DESTROYED - DIVE TO SCARIF SURFACE!", Color(0.38, 0.96, 1.0), 4.5)
	if _atmo_transition != null:
		_atmo_transition.update_now()

func setup_scarif_shield_bounce_preview() -> void:
	if _player == null or str(_theater["id"]) != "scarif":
		return
	_scarif_preview_locked = true
	_player.set_process(false)
	var hit_x := 220.0
	var hit_z := -170.0
	var sh_y := _get_scarif_shield_y(hit_x, hit_z)
	_player.position = Vector3(hit_x + 12.0, sh_y + 26.0, hit_z + 24.0)
	_player.rotation_degrees = Vector3(-14.0, 24.0, -26.0)
	_trigger_scarif_shield_impact(Vector3(hit_x, sh_y, hit_z))
	_scarif_impact_t = 0.28
	if _scarif_shield_mat != null:
		_scarif_shield_mat.set_shader_parameter("impact_t", _scarif_impact_t)
	if _hud != null:
		_hud.show_notice("PLANETARY SHIELD ACTIVE - DISABLE ISD PERSECUTOR!", Color(1.0, 0.44, 0.24), 4.0)
	var ext: float = float(_player.get("_extent"))
	var cam_w := _player.position + Vector3(ext * 4.4, ext * 3.8, ext * 6.8)
	var look_w := Vector3(hit_x - 135.0, sh_y + 18.0, hit_z - 195.0)
	_player.set_preview_camera(cam_w, look_w, Vector3.UP, 62.0)
	if _atmo_transition != null:
		_atmo_transition.update_now()

func set_altitude_preview(y_pos: float, pitch_deg: float, reentry_override: float = -1.0, cloud_override: float = -1.0, ascent_override: float = -1.0) -> void:
	if _player == null:
		return
	var tid: String = str(_theater["id"])
	_player.set_process(false)
	var pz: float = 520.0
	if tid == "scarif":
		if y_pos < 2250.0:
			_break_scarif_shield_immediate(y_pos > 1600.0)
		if y_pos >= 1250.0 and y_pos <= 2350.0:
			pz = 320.0
		elif y_pos > 650.0 and y_pos < 1250.0:
			pz = 320.0
		elif y_pos <= 500.0:
			pz = 380.0
	elif tid == "geonosis" and y_pos < 20.0:
		pz = 260.0
	_player.position = Vector3(0.0, y_pos, pz)
	_player.rotation_degrees = Vector3(pitch_deg, 0.0, 0.0)
	var m_ext: Node3D = _player.get("_model") as Node3D
	if m_ext != null:
		m_ext.rotation.z = -0.14
	var pcam: Camera3D = _player.camera
	if pcam != null:
		if _player.vr_rig != null:
			pcam.top_level = false
			pcam.near = 0.04
			pcam.fov = 94.0
			pcam.position = _player.vr_rig.cockpit_eye
			pcam.rotation = Vector3.ZERO
		else:
			var ext: float = float(_player.get("_extent"))
			var cam_w := _player.to_global(Vector3(ext * 0.14, ext * 0.24, ext * 1.38))
			var look_w := _player.global_position + (-_player.global_transform.basis.z) * (ext * 6.0) + _player.global_transform.basis.y * (ext * 0.08)
			_player.set_preview_camera(cam_w, look_w, _player.global_transform.basis.y, 66.0 if reentry_override > 0.2 else 62.0)
	if _atmo_transition != null:
		_atmo_transition.set_preview_state(reentry_override, cloud_override, ascent_override)
		_atmo_transition.update_now()
		_hud.set_altitude_status(y_pos, _atmo_transition.get_phase_label())

func setup_scarif_water_skim_preview() -> void:
	if _player == null or _water_lightning == null:
		return
	_player.set_process(false)
	var wy: float = -171.0 + float(WATER_LIGHTNING_SCR.sample_wave_height(640.0, 280.0, 0.0, false))
	_player.position = Vector3(640.0, wy + 2.8, 280.0)
	_player.rotation_degrees = Vector3(0.0, 18.0, -34.0)
	if _atmo_transition != null:
		_atmo_transition.set_preview_state(0.0, 0.0)
		_atmo_transition.update_now()
	_water_lightning.call("trigger_water_skim_preview", _player)
	var ext: float = float(_player.get("_extent"))
	var cam_w := _player.global_position + Vector3(-ext * 1.65, ext * 0.42, ext * 0.95)
	_player.set_preview_camera(cam_w, _player.global_position + Vector3(0.0, -0.6, -ext * 0.45), Vector3.UP, 58.0)

func setup_kamino_lightning_preview() -> void:
	if _player == null or _water_lightning == null:
		return
	_player.set_process(false)
	_player.position = Vector3(0.0, -58.0, 190.0)
	_player.rotation_degrees = Vector3(-4.0, 0.0, -14.0)
	_player.set_headlights_enabled(true, true)
	if _hud != null:
		_hud.trigger_emp_static(0.18)
		_hud.show_notice("LIGHTNING STRIKE - SHIELD SURGE", Color(0.55, 0.90, 1.0), 2.4)
	_water_lightning.call("_snap_ocean_to", _player.global_position)
	_water_lightning.call("trigger_player_strike", _player, _hud, true)
	var ext: float = float(_player.get("_extent"))
	var cam_w := _player.to_global(Vector3(ext * 1.55, ext * 0.36, ext * 3.55))
	_player.set_preview_camera(cam_w, _player.global_position + Vector3(0.0, 28.0, -ext * 1.4), Vector3.UP, 74.0)

func setup_kamino_wave_skim_preview() -> void:
	if _player == null or _water_lightning == null:
		return
	_player.set_process(false)
	var sim_t: float = float(WATER_LIGHTNING_SCR.sim_time)
	var best_x: float = 0.0
	var best_z: float = 180.0
	var best_h: float = -999.0
	for ix in range(-15, 16):
		var tx: float = float(ix) * 16.0
		for iz in range(-15, 16):
			var tz: float = 180.0 + float(iz) * 16.0
			var h: float = float(WATER_LIGHTNING_SCR.sample_wave_height(tx, tz, sim_t, true))
			if h > best_h:
				best_h = h
				best_x = tx
				best_z = tz
	var wy: float = -175.0 + best_h
	_player.position = Vector3(best_x, wy + 4.4, best_z)
	_player.rotation_degrees = Vector3(3.0, 20.0, -34.0)
	_player.set_headlights_enabled(false, true)
	if _atmo_transition != null:
		_atmo_transition.set_preview_state(0.0, 0.0)
		_atmo_transition.update_now()
	_water_lightning.call("_snap_ocean_to", _player.global_position)
	_water_lightning.call("trigger_water_skim_preview", _player)
	var ext: float = float(_player.get("_extent"))
	var cam_w := _player.global_position + Vector3(-ext * 1.95, ext * 0.72, ext * 1.65)
	var cam_wy: float = -175.0 + float(WATER_LIGHTNING_SCR.sample_wave_height(cam_w.x, cam_w.z, sim_t, true))
	cam_w.y = maxf(cam_w.y, cam_wy + 10.5)
	var look_w := _player.global_position + Vector3(ext * 0.25, -0.8, -ext * 0.75)
	_player.set_preview_camera(cam_w, look_w, Vector3.UP, 60.0)

func setup_scarif_hyperspace_arrival_preview() -> void:
	if _player == null:
		return
	_player.set_process(false)
	if _hyperspace_arrival == null:
		_hyperspace_arrival = HYPERSPACE_ARRIVAL_SCR.new()
		add_child(_hyperspace_arrival)
	_hyperspace_arrival.call("setup_preview_snapshot", _player, "scarif", "alliance", "gcw")

func _on_explosion_spawned(pos: Vector3, scale_val: float, col: Color) -> void:
	if _water_lightning != null and is_instance_valid(_water_lightning) and _water_lightning.has_method("register_reflection_flash") and scale_val >= 0.85:
		var rf_int: float = clampf(scale_val * 0.95, 0.85, 3.2)
		var rf_rad: float = clampf(115.0 + scale_val * 38.0, 120.0, 340.0)
		var rf_dur: float = clampf(0.32 + scale_val * 0.14, 0.35, 1.15)
		_water_lightning.call("register_reflection_flash", pos, col, rf_int, rf_rad, rf_dur)
	if _lens_fx == null or _player == null or scale_val < 1.35:
		return
	var cam := _player.get_active_camera()
	if cam == null:
		return
	var dist := cam.global_position.distance_to(pos)
	if dist < 145.0 and scale_val >= 1.5 and _lens_fx.has_method("trigger_combat_soot"):
		var proximity_k: float = clampf(1.0 - dist / 145.0, 0.15, 1.0)
		_lens_fx.call("trigger_combat_soot", proximity_k * 0.62, proximity_k * 0.70, col)
	if cam.is_position_behind(pos) or dist > 680.0:
		return
	var sz := get_viewport().get_visible_rect().size
	if sz.x < 10.0 or sz.y < 10.0:
		return
	var sp := cam.unproject_position(pos)
	var inten := clampf((1.0 - dist / 680.0) * scale_val * 0.28, 0.0, 0.72)
	_lens_fx.trigger_flare(col, inten, Vector2(sp.x / sz.x, sp.y / sz.y), 0.36)

func _is_online_multiplayer() -> bool:
	return NetClient.is_online()

func _return_to_main_menu() -> void:
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	_paused = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	FlightAudio.set_cavern_reverb(0.0)
	FlightAudio.fade_out_music(0.4)
	NetClient.disconnect_room()
	SquadronState.pending_next_battle_hangar = false
	SquadronState.mp_rotating_mode = false
	SquadronState.mp_online_match = false
	SquadronState.go_to("res://scenes/main_menu.tscn")

func _on_narkina_gozanti_tie_dropped(world_pos: Vector3, forward_dir: Vector3) -> void:
	if _all_bots.size() >= 18:
		return
	var tie_bot: AiSquadronShip = _spawn_single_bot("empire", _all_bots.size())
	if tie_bot != null and is_instance_valid(tie_bot):
		tie_bot.global_position = world_pos
		if forward_dir.length_squared() > 0.01:
			tie_bot.look_at(world_pos + forward_dir * 40.0, Vector3.UP)

func _restart_current_battle() -> void:
	_outro_pending_black = false
	_BattlefieldPersistenceFX.clear_all_static()
	if _outro_director != null and is_instance_valid(_outro_director):
		_outro_director.call("stop_and_cleanup")
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	_paused = false
	FlightAudio.set_cavern_reverb(0.0)
	FlightAudio.fade_out_music(0.4)
	SquadronState.go_to("res://scenes/starfighter_battle.tscn")

func _on_hud_visibility_toggle_requested(target_hud: FlightHUD = null) -> void:
	var h: FlightHUD = target_hud if target_hud != null else _hud
	if h == null or not is_instance_valid(h):
		return
	if _round_over or h.is_pause_open() or h.is_respawn_picker_open():
		return
	var hidden_now: bool = h.toggle_cinematic_hud()
	if h == _hud and _touch_controls != null:
		_touch_controls.set_suppressed(hidden_now)
	FlightAudio.play_sfx("ui_switch", -13.0)
	if not hidden_now:
		h.show_notice("HUD RESTORED  [L3 / F10]", Color(0.75, 0.94, 1.0), 1.4)

func _unhandled_input(event: InputEvent) -> void:
	if _hs_prestage_held:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		if event.physical_keycode == KEY_ESCAPE:
			if _round_over:
				if _hud != null and _hud.is_intermission_open():
					_return_to_main_menu()
				elif (not _outro_pending_black) and _match_end_fly_t > 0.0:
					_match_end_fly_t = 0.01
				return
			if _hud != null and _hud.is_respawn_picker_open():
				if _player != null and is_instance_valid(_player) and _player.alive:
					_hud.close_respawn_picker()
					_on_pause_toggled(false)
					if not SquadronState.is_mobile_platform() and not VRManager.is_vr_or_preview():
						Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
				return
			_hud.set_pause_open(not _hud.is_pause_open())
			return
		elif event.physical_keycode == KEY_F10 and _hud != null:
			_on_hud_visibility_toggle_requested(_hud)
			return
		elif event.physical_keycode == KEY_F6 and SquadronState.mp_rotating_mode:
			_rotate_to_next_map()
			return
		elif event.physical_keycode == KEY_F9:
			get_viewport().set_input_as_handled()
			open_photo_mode()
			return
	if event.is_action_pressed("galaxy_map") or event.is_action_pressed("hangar_return"):
		_return_to_main_menu()

func _on_pause_toggled(is_p: bool) -> void:
	var is_online_mp: bool = _is_online_multiplayer()
	_paused = is_p
	if _player != null:
		_player.set_paused(is_p)
	if _player2 != null:
		_player2.set_paused(is_p)
	if _touch_controls != null:
		_touch_controls.set_suppressed(is_p)
	if is_p:
		if not is_online_mp:
			if get_tree() != null:
				get_tree().paused = true
			FlightAudio.stop_engine()
			FlightAudio.stop_atmosphere_fx()
	else:
		if get_tree() != null and get_tree().paused:
			get_tree().paused = false
		for jid in Input.get_connected_joypads():
			_pad_start_prev[jid] = Input.is_joy_button_pressed(int(jid), JOY_BUTTON_START)
		if not is_online_mp and _player != null and is_instance_valid(_player) and _player.alive and _player.enable_engine_audio and not _hs_prestage_held:
			FlightAudio.start_engine(_player.ship_id)

# The battle stands still like in the pause menu, and scripts/ui/photo_mode.gd flies a camera around the ship.
func open_photo_mode() -> void:
	if _photo_mode != null or _round_over or _hud == null or _hud.is_respawn_picker_open() or not _hud.photo_mode_possible():
		return
	if _player == null or not is_instance_valid(_player) or not _player.alive:
		return
	if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and bool(_hyperspace_arrival.call("is_blocking_controls")):
		return
	if _hud.is_pause_open():
		_hud.set_pause_open(false)
	_on_pause_toggled(true)
	_hud.visible = false
	var film: ShaderMaterial = null
	if _lens_fx != null:
		_lens_fx.hide_canopy()
		film = _lens_fx.get_film_material()
	_photo_mode = _PhotoMode.new()
	_photo_mode.name = "PhotoMode"
	add_child(_photo_mode)
	_photo_mode.connect("closed", _on_photo_mode_closed)
	_photo_mode.call("open", _player, _world_env.environment, film, str(_theater["id"]), _photo_floor, _photo_keep_up)

func _on_photo_mode_closed() -> void:
	if _photo_mode != null:
		_photo_mode.queue_free()
		_photo_mode = null
	_hud.visible = true
	_on_pause_toggled(false)

# How low the camera of the photo mode may go
func _photo_floor(wx: float, wz: float) -> float:
	var tid: String = str(_theater["id"])
	if _water_lightning != null and is_instance_valid(_water_lightning):
		var y: float = -175.0 if (tid == "kamino" or tid == "mon_cala") else (-148.0 if tid == "narkina_5" else SCARIF_WATER_Y)
		y += float(WATER_LIGHTNING_SCR.sample_wave_height(wx, wz, float(WATER_LIGHTNING_SCR.sim_time), tid == "kamino", tid == "narkina_5"))
		return 1.6 + (maxf(y, _sample_scarif_island_y(wx, wz)) if tid == "scarif" else y)
	return _sample_surface_ground_y(tid, wx, wz) + 1.6 if bool(sample_ground_surface_at(wx, wz)["valid"]) else -INF

# What _process does for the camera of the game while the battle runs
func _photo_keep_up(cam: Camera3D) -> void:
	if _bf2_comp_fx != null:
		_bf2_comp_fx.call("update_frame_params", _key_sun.global_transform.basis.z.normalized(), cam, 0.0, Vector2.ZERO, false)
	if _vol_cloud_deck != null and is_instance_valid(_vol_cloud_deck):
		_vol_cloud_deck.call("update_deck", 0.0, cam.global_position, _player.global_position, clampf(float(_player.get("_atmo_blend_live")), 0.0, 1.0))
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain):
		_realworld_terrain.call("update_camera_anchor", cam.global_position)

func _on_player_destroyed() -> void:
	_player_deaths += 1
	if not SquadronState.explorer_mode:
		_ally_tickets = maxi(0, _ally_tickets - 4)
		_check_match_end()

func _on_pause_respawn_requested() -> void:
	if _player == null or _hud == null or _round_over:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var pool: Array = _get_faction_ship_pool(player_fac)
	var locked: Dictionary = get_npc_occupied_heroes(player_fac)
	var fac_lbl: String = str(_theater.get("enemy_faction_name", "GALACTIC EMPIRE")) if player_fac == "empire" else str(_theater.get("ally_faction_name", "REBEL ALLIANCE"))
	if _hud.is_pause_open():
		_hud.set_pause_open(false)
	# Keep simulation safely paused while the player chooses a new starfighter from the Pause Menu!
	_on_pause_toggled(true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if _touch_controls != null:
		_touch_controls.set_suppressed(true)
	_hud.open_respawn_picker(pool, _player.ship_id, locked, fac_lbl)

func _on_player_respawn_choice_needed() -> void:
	if _player == null or _hud == null or _round_over:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var pool: Array = _get_faction_ship_pool(player_fac)
	var locked: Dictionary = get_npc_occupied_heroes(player_fac)
	var fac_lbl: String = str(_theater.get("enemy_faction_name", "GALACTIC EMPIRE")) if player_fac == "empire" else str(_theater.get("ally_faction_name", "REBEL ALLIANCE"))
	if _hud.is_pause_open():
		_hud.set_pause_open(false)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if _touch_controls != null:
		_touch_controls.set_suppressed(true)
	_hud.open_respawn_picker(pool, _player.ship_id, locked, fac_lbl)

func _on_respawn_ship_confirmed(sid: String) -> void:
	if _player == null or _hud == null:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var locked: Dictionary = get_npc_occupied_heroes(player_fac)
	if locked.has(sid):
		_hud.show_notice("HERO CRAFT IN USE BY %s" % str(locked[sid]), Color(1.0, 0.52, 0.28), 2.0)
		_on_player_respawn_choice_needed()
		return
	if _scene_unique_heroes.has(sid):
		var old_hw: Node3D = _scene_unique_heroes[sid] as Node3D
		if old_hw != null and is_instance_valid(old_hw):
			old_hw.queue_free()
		_scene_unique_heroes.erase(sid)
	if _paused or (get_tree() != null and get_tree().paused):
		_on_pause_toggled(false)
	_player.respawn_as_ship(sid)
	SquadronState.selected_ship_id = sid
	if NetClient.is_online():
		NetClient.send_ship_change(sid)
	if _touch_controls != null:
		_touch_controls.set_suppressed(false)
	if not _paused and not SquadronState.is_mobile_platform() and not VRManager.is_vr_or_preview():
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func open_respawn_picker_preview() -> void:
	if _player == null or _hud == null:
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var pool: Array = _get_faction_ship_pool(player_fac)
	var locked: Dictionary = get_npc_occupied_heroes(player_fac)
	var fac_lbl: String = str(_theater.get("enemy_faction_name", "GALACTIC EMPIRE")) if player_fac == "empire" else str(_theater.get("ally_faction_name", "REBEL ALLIANCE"))
	if _hud.is_pause_open():
		_hud.set_pause_open(false)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if _touch_controls != null:
		_touch_controls.set_suppressed(true)
	_hud.open_respawn_picker(pool, _player.ship_id, locked, fac_lbl)

func _on_player_bolt_emitted(origin: Vector3, dir: Vector3, col: Color) -> void:
	if NetClient.is_online():
		NetClient.send_fire(origin, dir, "laser", col)

func _on_ai_destroyed(unit: AiSquadronShip, by_player: bool) -> void:
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	if unit.faction != player_fac:
		if not SquadronState.explorer_mode:
			_enemy_tickets = maxi(0, _enemy_tickets - 3)
		if by_player:
			_player_kills += 1
			_player_score += 100
			if str(_theater.get("id", "")) == "cato_neimoidia":
				_cato_kills_since_start += 1
			if _hud != null:
				_hud.notify_kill_confirm()
				_hud.show_notice("KILL: %s (+100)" % unit.callsign, Color(1.0, 0.88, 0.42), 2.0)
				_hud.push_killfeed("%s  X  %s" % [SquadronState.mp_callsign, unit.callsign], Color(1.0, 0.88, 0.42))
			if _player != null and is_instance_valid(_player):
				if _player.locked_target == unit:
					_player.locked_target = null
					_player.lock_progress = 0.0
				if _player.missile_seek_target == unit:
					_player.missile_seek_target = null
				_player.add_camera_shake(0.16)
	else:
		if not SquadronState.explorer_mode:
			_ally_tickets = maxi(0, _ally_tickets - 3)
		_hud.push_killfeed("%s LOST" % unit.callsign, Color(1.0, 0.46, 0.38))
	if unit.is_squad_leader:
		for wb in _all_bots:
			if wb != null and is_instance_valid(wb) and wb != unit and wb.alive and wb.faction == unit.faction and wb.squad_id == unit.squad_id:
				wb.notify_leader_lost()
	_bot_respawn_queue.append({"unit": unit, "t": 4.5 if SquadronState.explorer_mode else 6.0})
	_check_match_end()

func _on_ai_cinematic_event(kind: String, unit: AiSquadronShip, other: Node3D) -> void:
	if _hud == null or unit == null or not is_instance_valid(unit):
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var near_player: bool = (_player != null and is_instance_valid(_player) and unit.global_position.distance_to(_player.global_position) < 620.0)
	match kind:
		"obstacle_crash":
			if unit.faction != player_fac and near_player:
				_hud.show_notice("PURSUER CRASHED: %s" % unit.callsign, Color(1.0, 0.78, 0.28), 2.3)
				_hud.push_killfeed("%s CRASHED" % unit.callsign, Color(1.0, 0.72, 0.26))
		"midair_collision":
			if unit.faction != player_fac and near_player:
				var oname: String = str(other.get("callsign")) if (other != null and is_instance_valid(other) and other.get("callsign") != null) else "WINGMATE"
				_hud.show_notice("ENEMY COLLISION: %s / %s" % [unit.callsign, oname], Color(1.0, 0.72, 0.24), 2.4)
				_hud.push_killfeed("%s COLLIDED WITH %s" % [unit.callsign, oname], Color(1.0, 0.66, 0.24))
		"wingman_rescue_inbound":
			if unit.faction == player_fac:
				_hud.show_notice("%s: HOLD STEADY - CLEARING YOUR SIX!" % unit.callsign, Color(0.38, 0.92, 1.0), 2.4)
				FlightAudio.play_sfx("ui_select", -9.0)
		"wingman_buzz_scrape":
			if unit.faction == player_fac:
				_hud.show_notice("%s: BUZZ DROIDS SCRAPED OFF!" % unit.callsign, Color(0.34, 0.98, 0.66), 2.4)
				_hud.push_killfeed("%s CLEARED BUZZ DROIDS" % unit.callsign, Color(0.34, 0.96, 0.68))
		"ion_hulk_collision":
			if unit.faction != player_fac and near_player:
				var oname2: String = str(other.get("callsign")) if (other != null and is_instance_valid(other) and other.get("callsign") != null) else "WINGMATE"
				_hud.show_notice("DISABLED HULK COLLISION: %s / %s!" % [unit.callsign, oname2], Color(0.34, 0.90, 1.0), 2.4)
				_hud.push_killfeed("%s (ION) SLAMMED %s" % [unit.callsign, oname2], Color(0.34, 0.88, 1.0))

func _on_ai_ion_disabled(victim: Node3D, by_player: bool) -> void:
	if _hud == null or victim == null or not is_instance_valid(victim):
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var v_fac: String = str(victim.get("faction"))
	if v_fac == player_fac:
		return
	var near_player: bool = (_player != null and is_instance_valid(_player) and victim.global_position.distance_to(_player.global_position) < 880.0)
	var v_name: String = str(victim.get("callsign")) if victim.get("callsign") != null else "FIGHTER"
	if by_player:
		_hud.show_notice("ION DISABLED: %s (DRIFTING!)" % v_name, Color(0.30, 0.90, 1.0), 2.3)
		_hud.push_killfeed("ION DISABLED: %s" % v_name, Color(0.30, 0.88, 1.0))
	elif near_player:
		_hud.show_notice("ALLY ION-DISABLED: %s" % v_name, Color(0.38, 0.88, 1.0), 2.0)

func _on_player_ion_stunned(dur: float) -> void:
	if _hud != null:
		_hud.trigger_emp_static(dur)
		_hud.show_notice("ION HIT - ENGINES STUTTERING!", Color(0.34, 0.90, 1.0), 1.8)

func _resolve_player_attack_run_target() -> Dictionary:
	if _player == null or not is_instance_valid(_player) or not _player.alive:
		return {}
	var in_atmo_reentry: bool = (_atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.is_reentry_guidance_active())
	if _player.speed < 32.0 or _arriving_live or in_atmo_reentry:
		return {}
	if _vulture_perches != null and _vulture_perches.is_perched():
		return {}
	var p_pos: Vector3 = _player.global_position
	var p_fwd: Vector3 = (-_player.global_transform.basis.z).normalized()
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"

	# 1. Check player's actively locked target first (capital subsystem, capital hull, or enemy fighter/walker ahead)
	var lt: Node3D = _player.locked_target
	if lt != null and is_instance_valid(lt) and (lt.get("alive") == null or bool(lt.get("alive"))):
		var lt_fac: String = str(lt.get("faction")) if lt.get("faction") != null else ""
		if lt_fac != player_fac:
			var lt_pos: Vector3 = lt.call("get_hull_world_center") as Vector3 if lt.has_method("get_hull_world_center") else lt.global_position
			var to_lt: Vector3 = lt_pos - p_pos
			var d_lt: float = to_lt.length()
			var is_cap_lt: bool = (lt is SquadronCapital) or (lt.get("is_shield_gen") != null) or (lt.get("parent_capital") != null) or _extra_subsystems.has(lt)
			var max_d: float = 1950.0 if is_cap_lt else 1350.0
			var min_d: float = 240.0 if is_cap_lt else 180.0
			if d_lt >= min_d and d_lt <= max_d and p_fwd.dot(to_lt.normalized()) > (0.76 if is_cap_lt else 0.72):
				var lbl: String = str(lt.get("display_name")) if lt.get("display_name") != null else (str(lt.get("callsign")) if lt.get("callsign") != null else "TARGET")
				return {"target": lt, "is_capital": is_cap_lt, "label": lbl.to_upper()}

	# 2. Iconic Capital-Ship Attack Run detection: player diving/aiming toward an alive enemy Capital Ship!
	var best_cap_tgt: Node3D = null
	var best_cap_lbl: String = "CAPITAL SHIP"
	var best_score: float = -1.0
	for ec in _enemy_caps:
		if ec == null or not is_instance_valid(ec) or not ec.alive:
			continue
		var c_pos: Vector3 = ec.get_hull_world_center() if ec.has_method("get_hull_world_center") else ec.global_position
		var to_c: Vector3 = c_pos - p_pos
		var d_c: float = to_c.length()
		if d_c < 260.0 or d_c > 1950.0:
			continue
		var align_c: float = p_fwd.dot(to_c.normalized())
		if align_c < 0.80:
			continue
		var score: float = align_c * 2.0 - (d_c / 2400.0)
		if score > best_score:
			best_score = score
			best_cap_tgt = ec
			best_cap_lbl = ec.display_name.to_upper()
			var subs: Array[Node3D] = ec.get_alive_subsystems()
			if not subs.is_empty():
				var best_sub: Node3D = subs[0]
				var best_sd: float = 1.0e9
				for s_n in subs:
					var sd: float = p_pos.distance_to(s_n.global_position)
					if sd < best_sd:
						best_sd = sd
						best_sub = s_n
				best_cap_tgt = best_sub
	if best_cap_tgt != null:
		return {"target": best_cap_tgt, "is_capital": true, "label": best_cap_lbl}
	return {}

func get_player_formation_wingmen() -> Array[AiSquadronShip]:
	var active: Array[AiSquadronShip] = []
	for w in _wing_form_units:
		if w != null and is_instance_valid(w) and w.is_in_player_formation():
			active.append(w)
	return active

func trigger_wingman_attack_formation(target_node: Node3D = null, is_capital_run: bool = false, target_label: String = "", desired_count: int = 0) -> int:
	if _player == null or not is_instance_valid(_player) or not _player.alive:
		return 0
	var tgt: Node3D = target_node
	var is_cap: bool = is_capital_run
	var lbl: String = target_label
	if tgt == null or not is_instance_valid(tgt):
		var resolved: Dictionary = _resolve_player_attack_run_target()
		if resolved.is_empty():
			return 0
		tgt = resolved["target"] as Node3D
		is_cap = bool(resolved["is_capital"])
		lbl = str(resolved["label"])
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var p_pos: Vector3 = _player.global_position
	var cands: Array[Dictionary] = []
	for b in _all_bots:
		if b == null or not is_instance_valid(b) or not b.alive:
			continue
		if b.faction != player_fac or b.custom_flight_controlled or b.is_hyperspace_exiting:
			continue
		if b.is_spinning_out() or b.is_ion_disabled() or b.is_rescuing_player() or b.is_in_player_formation():
			continue
		if str(b.get("_flight_class")) == "shuttle":
			continue
		var d_b: float = b.global_position.distance_to(p_pos)
		if d_b <= 1650.0:
			cands.append({"bot": b, "dist": d_b})
	if cands.is_empty():
		return 0
	cands.sort_custom(func(a: Dictionary, b_d: Dictionary) -> bool: return float(a["dist"]) < float(b_d["dist"]))
	var want_n: int = clampi(desired_count, 1, 3) if desired_count > 0 else (randi_range(2, 3) if is_cap else randi_range(1, 3))
	want_n = mini(want_n, cands.size())
	var p_ext_scale: float = maxf(1.0, float(_player.get("_extent")) / 14.0)
	var slot_defs: Array = [
		[Vector3(22.0, -2.5, 11.0), 1.0],
		[Vector3(-22.0, 2.0, 14.0), -1.0],
		[Vector3(40.0, 8.5, 26.0), 1.0],
	]
	_wing_form_units.clear()
	_wing_form_target = tgt
	_wing_form_is_cap = is_cap
	var dur: float = randf_range(9.5, 13.5) if is_cap else randf_range(8.0, 11.5)
	for i in range(want_n):
		var wb: AiSquadronShip = cands[i]["bot"] as AiSquadronShip
		var sdef: Array = slot_defs[i] as Array
		var soff: Vector3 = (sdef[0] as Vector3) * p_ext_scale
		var bside: float = float(sdef[1])
		wb.assign_player_formation(soff, tgt, dur + float(i) * 0.45, is_cap, bside)
		_wing_form_units.append(wb)
	if _hud != null and not _wing_form_units.is_empty():
		var lead_cs: String = _wing_form_units[0].callsign
		var t_txt: String = lbl if not lbl.is_empty() else ("CAPITAL SHIP" if is_cap else "TARGET")
		if _wing_form_units.size() == 1:
			_hud.show_notice("%s: ON YOUR WING - ENGAGING %s!" % [lead_cs, t_txt], Color(0.42, 0.94, 1.0), 2.8)
		else:
			_hud.show_notice("%s + %d WINGMEN: FORMING UP ON %s!" % [lead_cs, _wing_form_units.size() - 1, t_txt], Color(0.42, 0.94, 1.0), 2.8)
		FlightAudio.play_sfx("ui_select", -10.0)
	return _wing_form_units.size()

func _update_wingman_attack_formation(delta: float) -> void:
	if _player == null or not is_instance_valid(_player):
		return
	# Prune finished/dead wingmen from active formation
	for i in range(_wing_form_units.size() - 1, -1, -1):
		var wb: AiSquadronShip = _wing_form_units[i]
		if wb == null or not is_instance_valid(wb) or not wb.is_in_player_formation():
			_wing_form_units.remove_at(i)

	if not _wing_form_units.is_empty():
		var in_atmo_reentry_u: bool = (_atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.is_reentry_guidance_active())
		if not _player.alive or _arriving_live or in_atmo_reentry_u:
			for wb in _wing_form_units:
				if wb != null and is_instance_valid(wb):
					wb.release_player_formation(false)
			_wing_form_units.clear()
			_wing_form_target = null
			return
		var tgt_ok: bool = _wing_form_target != null and is_instance_valid(_wing_form_target) and (_wing_form_target.get("alive") == null or bool(_wing_form_target.get("alive")))
		if not tgt_ok:
			var fresh: Dictionary = _resolve_player_attack_run_target()
			if not fresh.is_empty():
				_wing_form_target = fresh["target"] as Node3D
				_wing_form_is_cap = bool(fresh["is_capital"])
				for wb in _wing_form_units:
					wb.update_player_formation_target(_wing_form_target, _wing_form_is_cap)
			else:
				for wb in _wing_form_units:
					wb.release_player_formation(true)
				_wing_form_units.clear()
				_wing_form_target = null
		else:
			# Keep wingmen synced if player explicitly switches locked target mid-run
			var lt_now: Node3D = _player.locked_target
			if lt_now != null and is_instance_valid(lt_now) and lt_now != _wing_form_target and (lt_now.get("alive") == null or bool(lt_now.get("alive"))):
				var p_fac_f: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
				var lt_fac_f: String = str(lt_now.get("faction")) if lt_now.get("faction") != null else ""
				if lt_fac_f != p_fac_f:
					_wing_form_target = lt_now
					_wing_form_is_cap = (lt_now is SquadronCapital) or (lt_now.get("is_shield_gen") != null) or (lt_now.get("parent_capital") != null) or _extra_subsystems.has(lt_now)
					for wb in _wing_form_units:
						wb.update_player_formation_target(_wing_form_target, _wing_form_is_cap)
		return

	# Rare trigger check once global cooldown expires
	if not bool(SquadronState.wingman_support_enabled):
		return
	_wing_form_cd -= delta
	if _wing_form_cd > 0.0:
		return
	var run_info: Dictionary = _resolve_player_attack_run_target()
	if run_info.is_empty():
		_wing_form_cd = 1.8
		return
	var joined: int = trigger_wingman_attack_formation(run_info["target"] as Node3D, bool(run_info["is_capital"]), str(run_info["label"]))
	if joined > 0:
		_wing_form_cd = randf_range(40.0, 64.0)
	else:
		_wing_form_cd = 6.0

func _on_ai_friendly_fire_hit(victim: Node3D, shooter: Node3D, fatal: bool) -> void:
	if _hud == null or victim == null or not is_instance_valid(victim):
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var v_fac: String = str(victim.get("faction"))
	if v_fac == player_fac or not fatal:
		return
	var near_player: bool = (_player != null and is_instance_valid(_player) and victim.global_position.distance_to(_player.global_position) < 620.0)
	if near_player:
		var s_name: String = str(shooter.get("callsign")) if (shooter != null and is_instance_valid(shooter) and shooter.get("callsign") != null) else "ENEMY"
		var v_name: String = str(victim.get("callsign")) if victim.get("callsign") != null else "FIGHTER"
		_hud.show_notice("ENEMY FRIENDLY FIRE: %s DOWNED %s!" % [s_name, v_name], Color(1.0, 0.78, 0.30), 2.4)
		_hud.push_killfeed("%s  [FF]  %s" % [s_name, v_name], Color(1.0, 0.68, 0.28))

func _on_ground_unit_destroyed(unit: Node3D, by_player: bool) -> void:
	var wk: String = str(unit.get("walker_kind")) if unit.get("walker_kind") != null else ""
	var t_loss: int = 12
	var sc_add: int = 300
	match wk:
		"dwarf_spider":
			t_loss = 2
			sc_add = 75
		"homing_spider", "atst":
			t_loss = 3
			sc_add = 150
		"tx130":
			t_loss = 4
			sc_add = 200
		"atte":
			t_loss = 8
			sc_add = 250
		"atat", "atact":
			t_loss = 14
			sc_add = 300
		"juggernaut":
			t_loss = 16
			sc_add = 450
	var u_fac: String = str(unit.get("faction")) if unit.get("faction") != null else "empire"
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	_apply_objective_ticket_delta(u_fac, t_loss)
	if by_player and u_fac != player_fac:
		_player_score += sc_add
	var uname: String = str(unit.get("display_name"))
	var is_enemy_kill: bool = (u_fac != player_fac)
	var col_n: Color = Color(1.0, 0.84, 0.32) if is_enemy_kill else Color(1.0, 0.44, 0.34)
	var msg: String = "%s DESTROYED" % uname if SquadronState.explorer_mode else "%s DESTROYED (-%d)" % [uname, t_loss]
	if _hud != null:
		if is_enemy_kill or by_player or t_loss >= 10:
			_hud.show_notice(msg, col_n, 2.4 if t_loss < 10 else 2.8)
		_hud.push_killfeed(msg, Color(1.0, 0.72, 0.28) if is_enemy_kill else Color(1.0, 0.42, 0.34))
	if _player != null:
		_player.add_camera_shake(0.24 if t_loss < 10 else 0.45)

func _apply_objective_ticket_delta(team_damaged: String, loss: int) -> void:
	if SquadronState.is_endless_match():
		_ally_tickets = _match_start_tickets
		_enemy_tickets = _match_start_tickets
		return
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var amt: int = maxi(0, loss)
	if team_damaged != player_fac:
		_enemy_tickets = maxi(0, _enemy_tickets - amt)
	else:
		_ally_tickets = maxi(0, _ally_tickets - amt)
	_check_match_end()

func _on_tow_cable_requested(pl: Node3D) -> void:
	if _hoth_battle != null and is_instance_valid(_hoth_battle):
		_hoth_battle.try_toggle_tow_cable(pl)
	elif _hud != null:
		_hud.show_notice("HARPOON CABLE: DEPLOY NEAR AN IMPERIAL AT-AT ON HOTH!", Color(1.0, 0.72, 0.30), 2.4)

func _on_cap_subsystem_destroyed(cap_name: String, sub_name: String, fac: String, by_player: bool) -> void:
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	if fac != player_fac:
		if not SquadronState.explorer_mode:
			_enemy_tickets = maxi(0, _enemy_tickets - 12)
		if by_player:
			_player_score += 250
		_hud.show_notice("%s DESTROYED" % sub_name if SquadronState.explorer_mode else "%s DESTROYED (-12 TICKETS)" % sub_name, Color(0.42, 0.94, 1.0), 3.0)
		_hud.push_killfeed("%s DOWN" % sub_name if SquadronState.explorer_mode else "%s DOWN (-12)" % sub_name, Color(0.42, 0.94, 1.0))
		if str(_theater["id"]) == "atollon" and not _atollon_escaped and "GRAV" in sub_name.to_upper():
			var grav_left := 0
			for ec in _enemy_caps:
				if ec != null and is_instance_valid(ec):
					grav_left += ec.get_shield_gens_alive()
			if grav_left == 0:
				_atollon_escaped = true
				_hud.show_notice("GRAVITY WELLS DESTROYED - PHOENIX FLEET JUMPING TO HYPERSPACE!", Color(0.32, 0.96, 1.0), 4.6)
				if _vfx != null:
					_vfx.spawn_explosion(Vector3(-560.0, 85.0, -260.0), 6.2, Color(0.38, 0.88, 1.0), false)
					_vfx.spawn_explosion(Vector3(-240.0, 165.0, -140.0), 4.8, Color(0.38, 0.88, 1.0), false)
				if not SquadronState.explorer_mode:
					_enemy_tickets = maxi(0, _enemy_tickets - 24)
		if str(_theater["id"]) == "scarif" and _scarif_act < 3 and "SHIELD" in sub_name.to_upper():
			var is_isd1 := (cap_name == "ISD Persecutor")
			var is_gate := (cap_name == "Shield Gate" or cap_name == "Enemy Flagship")
			if is_isd1 or is_gate:
				var p_gens := _scarif_isd1.get_shield_gens_alive() if (_scarif_isd1 != null and is_instance_valid(_scarif_isd1)) else 0
				var g_gens := _scarif_gate.get_shield_gens_alive() if (_scarif_gate != null and is_instance_valid(_scarif_gate)) else 0
				if p_gens == 0 or g_gens == 0:
					_start_scarif_hammerhead_ram()
				elif _scarif_act == 1:
					_enter_scarif_act2()
	else:
		if not SquadronState.explorer_mode:
			_ally_tickets = maxi(0, _ally_tickets - 12)
		_hud.show_notice("ALLY %s LOST (%s)" % [sub_name, cap_name], Color(1.0, 0.46, 0.34), 2.8)
	if _player != null:
		_player.add_camera_shake(0.55)
	_check_match_end()

func _on_cap_destroyed(cap_name: String, fac: String, by_player: bool) -> void:
	var is_ds2_cinematic: bool = false
	for dc_cand in _endor_ds2_targets:
		if dc_cand != null and is_instance_valid(dc_cand) and dc_cand.display_name == cap_name and dc_cand.faction == fac and dc_cand.is_ds2_target:
			is_ds2_cinematic = true
			break
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var ticket_hit: int = 6 if is_ds2_cinematic else 30
	if fac != player_fac:
		if not SquadronState.explorer_mode:
			_enemy_tickets = maxi(0, _enemy_tickets - ticket_hit)
		if by_player:
			_player_score += 600
		if not is_ds2_cinematic:
			_hud.show_notice("%s DESTROYED!" % cap_name.to_upper(), Color(1.0, 0.86, 0.36), 3.8)
			_hud.push_killfeed("%s DESTROYED" % cap_name.to_upper() if SquadronState.explorer_mode else "%s DESTROYED (-%d)" % [cap_name.to_upper(), ticket_hit], Color(1.0, 0.86, 0.36))
		if str(_theater["id"]) == "scarif" and _scarif_act < 3 and (cap_name == "ISD Persecutor" or cap_name == "Shield Gate" or cap_name == "Enemy Flagship"):
			_start_scarif_hammerhead_ram()
	else:
		if not SquadronState.explorer_mode:
			_ally_tickets = maxi(0, _ally_tickets - ticket_hit)
	if SquadronState.explorer_mode and not is_ds2_cinematic:
		# Endless Explorer Mode: enqueue destroyed capital ships to jump back in as fresh reinforcements!
		for c_cand in _enemy_units + _ally_units:
			if c_cand is SquadronCapital and is_instance_valid(c_cand):
				var sc_c: SquadronCapital = c_cand as SquadronCapital
				if sc_c.display_name == cap_name and sc_c.faction == fac:
					var already_q: bool = false
					for eq in _explorer_cap_respawn_queue:
						if eq.get("cap", null) == sc_c:
							already_q = true
							break
					if not already_q:
						_explorer_cap_respawn_queue.append({"cap": sc_c, "t": 24.0})
					break
	if _player != null:
		_player.add_camera_shake(0.85)
	_check_match_end()

func _check_match_end() -> void:
	if SquadronState.is_endless_match():
		_ally_tickets = _match_start_tickets
		_enemy_tickets = _match_start_tickets
		return
	if _round_over:
		return
	if _enemy_tickets <= 0 or _ally_tickets <= 0:
		_end_round("VICTORY" if _enemy_tickets <= 0 else "DEFEAT")

func _end_round(title_txt: String) -> void:
	# Explorer / Endless Mode battles run infinitely -- never trigger victory/defeat/time-up round end!
	if _round_over or SquadronState.is_endless_match():
		return
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	_paused = false
	_round_over = true
	_intermission_t = 18.0
	_match_end_title = title_txt
	_match_end_fly_t = 3.0
	_match_end_wiped = false
	_outro_pending_black = false
	if _hud != null:
		if _hud.is_pause_open():
			_hud.set_pause_open(false)
		if _hud.is_respawn_picker_open():
			_hud.close_respawn_picker()
	if _touch_controls != null:
		_touch_controls.set_suppressed(true)
	FlightAudio.play_music("victory" if title_txt == "VICTORY" else "defeat", false, 0.20)
	if NetClient.is_online():
		NetClient.send_match_end()
	if _hud != null:
		_hud.set_scoreboard_data(_collect_scoreboard_rows(), "ROUND SUMMARY  |  " + title_txt)
	var tid_outro: String = str(_theater.get("id", SquadronState.selected_map_id))
	var has_outro: bool = BATTLE_OUTRO_SCR.has_outro_for_theater(tid_outro)
	var is_headless: bool = (DisplayServer.get_name() == "headless")
	if has_outro and _sw_wipe != null and _sw_wipe.has_method("fade_to_black_then") and not is_headless:
		# Pre-cutscene black curtain: fade cleanly to black BEFORE loading outro GLBs so there is zero hitch or frame-1 snap!
		_outro_pending_black = true
		_match_end_fly_t = 0.0
		_sw_wipe.call("fade_to_black_then", 0.30, Callable(self, "_begin_outro_behind_black").bind(title_txt), 0.42, 2)
	elif has_outro:
		_begin_outro_behind_black(title_txt)
	else:
		if _hud != null:
			_hud.set_cinematic_hud_hidden(true)
		if _hud2 != null:
			_hud2.set_cinematic_hud_hidden(true)
		if _lens_fx != null:
			_lens_fx.trigger_flare(Color(0.38, 0.90, 1.0) if title_txt == "VICTORY" else Color(1.0, 0.36, 0.22), 0.65, Vector2(0.5, 0.46), 0.85)

func _begin_outro_behind_black(title_txt: String) -> void:
	if not _round_over:
		_outro_pending_black = false
		return
	if _hud != null and is_instance_valid(_hud):
		if _hud.is_pause_open():
			_hud.set_pause_open(false)
		if _hud.is_respawn_picker_open():
			_hud.close_respawn_picker()
		_hud.set_cinematic_hud_hidden(true)
	if _hud2 != null and is_instance_valid(_hud2):
		_hud2.set_cinematic_hud_hidden(true)
	if _touch_controls != null and is_instance_valid(_touch_controls):
		_touch_controls.set_suppressed(true)
	var tid_outro: String = str(_theater.get("id", SquadronState.selected_map_id))
	if BATTLE_OUTRO_SCR.has_outro_for_theater(tid_outro):
		var p_won: bool = (title_txt == "VICTORY")
		var p_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
		var win_fac: String = p_fac if p_won else ("empire" if p_fac == "alliance" else "alliance")
		var p_ship: String = _player.ship_id if (_player != null and is_instance_valid(_player)) else SquadronState.selected_ship_id
		if _outro_director == null or not is_instance_valid(_outro_director):
			_outro_director = BATTLE_OUTRO_SCR.new() as Node3D
			add_child(_outro_director)
		_outro_director.call("start_outro", self, tid_outro, win_fac, p_won, p_ship)
		_match_end_fly_t = float(_outro_director.call("get_duration"))
	else:
		_match_end_fly_t = 3.0
	_outro_pending_black = false

func _reveal_round_summary_after_wipe() -> void:
	if _outro_director != null and is_instance_valid(_outro_director):
		_outro_director.call("stop_and_cleanup")
	if _player != null and is_instance_valid(_player):
		_player.set_paused(true)
	if _player2 != null and is_instance_valid(_player2):
		_player2.set_paused(true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var next_n := _get_next_map_name()
	var sub_im: String = ""
	if SquadronState.mp_rotating_mode and NetClient.is_online():
		sub_im = "NEXT BATTLE: %s IN %ds" % [next_n.to_upper(), maxi(0, int(ceilf(_intermission_t)))]
	elif SquadronState.custom_playlist_active and not SquadronState.custom_playlist_entries.is_empty():
		var pl_tag: String = SquadronState.get_playlist_progress_text()
		sub_im = "%s  |  %s  |  ALLIES %d - %d ENEMIES" % [pl_tag, str(_theater["name"]).to_upper(), _ally_tickets, _enemy_tickets]
	elif SquadronState.mp_rotating_mode:
		sub_im = "NEXT BATTLE: %s  |  ALLIES %d - %d ENEMIES" % [next_n.to_upper(), _ally_tickets, _enemy_tickets]
	else:
		sub_im = "%s  |  ALLIES %d - %d ENEMIES" % [str(_theater["name"]).to_upper(), _ally_tickets, _enemy_tickets]
	if _hud != null and is_instance_valid(_hud):
		_hud.set_scoreboard_data(_collect_scoreboard_rows(), "ROUND SUMMARY  |  " + _match_end_title)
		if _hud.has_method("set_next_chronological_map_label"):
			_hud.set_next_chronological_map_label(_get_next_chronological_button_label())
		_hud.set_intermission(true, _match_end_title, sub_im)

func _get_next_chronological_theater() -> Dictionary:
	var ths: Array = ShipCatalog.THEATERS
	if ths.is_empty():
		return _theater
	var cur_id: String = str(_theater.get("id", SquadronState.selected_map_id))
	var cur_idx: int = ShipCatalog.get_theater_index(cur_id)
	var next_idx: int = (cur_idx + 1) % ths.size()
	return ths[next_idx] as Dictionary

func _get_next_chronological_button_label() -> String:
	if SquadronState.custom_playlist_active:
		if SquadronState.has_next_playlist_entry():
			var ne: Dictionary = SquadronState.get_next_playlist_entry()
			var nth: Dictionary = ShipCatalog.get_theater(str(ne.get("map_id", "")))
			var nm_p: String = str(nth.get("name", ne.get("map_id", "Next Battle"))).split(":")[0].strip_edges().to_upper()
			var side_p: String = SquadronState.get_faction_side_short(str(nth.get("era", "gcw")), str(ne.get("faction", "alliance")))
			return "NEXT [%d/%d]: %s (%s)" % [SquadronState.custom_playlist_index + 2, SquadronState.custom_playlist_entries.size(), nm_p, side_p]
		return "PLAYLIST COMPLETE  |  RETURN TO MENU"
	var nxt: Dictionary = _get_next_chronological_theater()
	var nm: String = str(nxt.get("name", "Next Battle")).split(":")[0].strip_edges().to_upper()
	var yr: String = str(nxt.get("year_label", "")).strip_edges().to_upper()
	if not yr.is_empty():
		return "NEXT: %s (%s)" % [nm, yr]
	return "NEXT: %s" % nm

func _launch_next_chronological_map() -> void:
	if SquadronState.custom_playlist_active:
		if get_tree() != null and get_tree().paused:
			get_tree().paused = false
		_paused = false
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		FlightAudio.set_cavern_reverb(0.0)
		FlightAudio.fade_out_music(0.4)
		NetClient.disconnect_room()
		if SquadronState.advance_custom_playlist():
			SquadronState.pending_next_battle_hangar = true
		else:
			SquadronState.pending_next_battle_hangar = false
		SquadronState.go_to("res://scenes/main_menu.tscn")
		return
	var nxt: Dictionary = _get_next_chronological_theater()
	if nxt.is_empty():
		_restart_current_battle()
		return
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	_paused = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	FlightAudio.set_cavern_reverb(0.0)
	FlightAudio.fade_out_music(0.4)
	NetClient.disconnect_room()
	SquadronState.mp_rotating_mode = false
	SquadronState.mp_online_match = false
	SquadronState.selected_map_id = str(nxt.get("id", "death_star"))
	SquadronState.selected_era = str(nxt.get("era", "gcw"))
	var p_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var pool_key: String = "enemy_ships" if p_fac == "empire" else "ally_ships"
	var fallback_ship_key: String = "enemy_ship" if p_fac == "empire" else "ship"
	var valid_ships: Array = nxt.get(pool_key, [str(nxt.get(fallback_ship_key, "xwing"))]) as Array
	if valid_ships.is_empty():
		p_fac = "alliance"
		valid_ships = nxt.get("ally_ships", [str(nxt.get("ship", "xwing"))]) as Array
	SquadronState.selected_faction = p_fac
	if not (SquadronState.selected_ship_id in valid_ships):
		SquadronState.selected_ship_id = str(valid_ships[0]) if not valid_ships.is_empty() else str(nxt.get(fallback_ship_key, "xwing"))
	SquadronState.pending_next_battle_hangar = true
	SquadronState.go_to("res://scenes/main_menu.tscn")

func _get_next_map_dict() -> Dictionary:
	var plist := ShipCatalog.get_playlist_maps(SquadronState.mp_playlist_era)
	var ni := (SquadronState.mp_map_index + 1) % plist.size()
	return plist[ni]

func _get_next_map_name() -> String:
	return str(_get_next_map_dict().get("name", "Coruscant")).split(":")[0]

func _rotate_to_next_map() -> void:
	if get_tree() != null and get_tree().paused:
		get_tree().paused = false
	_paused = false
	var plist := ShipCatalog.get_playlist_maps(SquadronState.mp_playlist_era)
	SquadronState.mp_map_index = (SquadronState.mp_map_index + 1) % plist.size()
	var nxt: Dictionary = plist[SquadronState.mp_map_index]
	SquadronState.selected_map_id = str(nxt["id"])
	SquadronState.selected_era = str(nxt["era"])
	var p_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var pool_key: String = "enemy_ships" if p_fac == "empire" else "ally_ships"
	var fallback_ship_key: String = "enemy_ship" if p_fac == "empire" else "ship"
	var valid_ships: Array = nxt.get(pool_key, [str(nxt.get(fallback_ship_key, "xwing"))]) as Array
	if valid_ships.is_empty():
		p_fac = "alliance"
		valid_ships = nxt.get("ally_ships", [str(nxt.get("ship", "xwing"))]) as Array
	SquadronState.selected_faction = p_fac
	if not (SquadronState.selected_ship_id in valid_ships):
		SquadronState.selected_ship_id = str(valid_ships[0]) if not valid_ships.is_empty() else str(nxt.get(fallback_ship_key, "xwing"))
	FlightAudio.fade_out_music(0.45)
	if not NetClient.is_online():
		SquadronState.pending_next_battle_hangar = true
		SquadronState.go_to("res://scenes/main_menu.tscn")
	else:
		SquadronState.go_to("res://scenes/starfighter_battle.tscn")

func _collect_scoreboard_rows() -> Array:
	var rows: Array = []
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	rows.append({
		"callsign": SquadronState.mp_callsign,
		"faction": player_fac,
		"ship": _player.display_name if _player != null else "Fighter",
		"kills": _player_kills,
		"deaths": _player_deaths,
		"score": _player_score,
		"is_player": true,
		"is_bot": false,
	})
	for pid in _remote_peers.keys():
		var rp: Dictionary = _remote_peers[pid]
		rows.append({
			"callsign": str(rp.get("name", "Pilot")),
			"faction": str(rp.get("faction", "alliance")),
			"ship": str(rp.get("ship", "Fighter")),
			"kills": 0,
			"deaths": 0,
			"score": 0,
			"is_player": false,
			"is_bot": false,
		})
	for b in _all_bots:
		if not is_instance_valid(b):
			continue
		rows.append({
			"callsign": b.callsign,
			"faction": b.faction,
			"ship": b.display_name,
			"kills": b.kills,
			"deaths": b.deaths,
			"score": b.score,
			"is_player": false,
			"is_bot": true,
		})
	return rows

func _wire_multiplayer_signals() -> void:
	if not NetClient.peer_joined.is_connected(_on_mp_peer_joined):
		NetClient.peer_joined.connect(_on_mp_peer_joined)
	if not NetClient.peer_left.is_connected(_on_mp_peer_left):
		NetClient.peer_left.connect(_on_mp_peer_left)
	if not NetClient.peer_state.is_connected(_on_mp_peer_state):
		NetClient.peer_state.connect(_on_mp_peer_state)
	if not NetClient.peer_fired.is_connected(_on_mp_peer_fired):
		NetClient.peer_fired.connect(_on_mp_peer_fired)
	if not NetClient.peer_ship_changed.is_connected(_on_mp_peer_ship_changed):
		NetClient.peer_ship_changed.connect(_on_mp_peer_ship_changed)
	if not NetClient.local_hit.is_connected(_on_mp_local_hit):
		NetClient.local_hit.connect(_on_mp_local_hit)
	if not NetClient.map_changed.is_connected(_on_mp_map_changed):
		NetClient.map_changed.connect(_on_mp_map_changed)
	if not NetClient.disconnected.is_connected(_on_mp_disconnected):
		NetClient.disconnected.connect(_on_mp_disconnected)
	if NetClient.is_online():
		for pid in NetClient.active_peers.keys():
			if str(pid) != NetClient.local_id:
				var peer_d: Dictionary = NetClient.active_peers[pid]
				_spawn_remote_peer(peer_d)
				var pfac_init: String = str(peer_d.get("faction", "empire"))
				while _count_team_pilots(pfac_init) > 6:
					if _replace_bot_with_hyperspace_exit(pfac_init) == null:
						break

func _unwire_multiplayer_signals() -> void:
	if NetClient.peer_joined.is_connected(_on_mp_peer_joined):
		NetClient.peer_joined.disconnect(_on_mp_peer_joined)
	if NetClient.peer_left.is_connected(_on_mp_peer_left):
		NetClient.peer_left.disconnect(_on_mp_peer_left)
	if NetClient.peer_state.is_connected(_on_mp_peer_state):
		NetClient.peer_state.disconnect(_on_mp_peer_state)
	if NetClient.peer_fired.is_connected(_on_mp_peer_fired):
		NetClient.peer_fired.disconnect(_on_mp_peer_fired)
	if NetClient.peer_ship_changed.is_connected(_on_mp_peer_ship_changed):
		NetClient.peer_ship_changed.disconnect(_on_mp_peer_ship_changed)
	if NetClient.local_hit.is_connected(_on_mp_local_hit):
		NetClient.local_hit.disconnect(_on_mp_local_hit)
	if NetClient.map_changed.is_connected(_on_mp_map_changed):
		NetClient.map_changed.disconnect(_on_mp_map_changed)
	if NetClient.disconnected.is_connected(_on_mp_disconnected):
		NetClient.disconnected.disconnect(_on_mp_disconnected)

func _spawn_remote_peer(peer: Dictionary) -> void:
	var pid := str(peer.get("id", ""))
	if pid.is_empty() or _remote_peers.has(pid):
		return
	var sid := str(peer.get("ship", "xwing"))
	var spec := ShipCatalog.get_ship(sid)
	var holder := _RemotePeerShip.new()
	holder.peer_id = pid
	holder.faction = str(peer.get("faction", "empire"))
	holder.hit_radius = maxf(9.0, float(spec.get("extent", 12.0)) * 0.8)
	holder._vfx = _vfx
	var mdl := ShipCatalog.instantiate_glb(str(spec["glb"]), float(spec["extent"]), float(spec.get("rot_y", 180.0)), true, spec)
	mdl.name = "PeerVisualModel"
	holder.add_child(mdl)
	var lbl := Label3D.new()
	lbl.text = str(peer.get("name", "Pilot"))
	lbl.font_size = 42
	lbl.pixel_size = 0.14
	lbl.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	lbl.modulate = Color(0.54, 0.90, 1.0) if holder.faction == SquadronState.selected_faction else Color(1.0, 0.42, 0.36)
	lbl.position = Vector3(0.0, float(spec.get("extent", 12.0)) * 0.72, 0.0)
	holder.add_child(lbl)
	add_child(holder)
	_vfx.register_target(holder)
	_remote_peers[pid] = {
		"node": holder,
		"name": str(peer.get("name", "Pilot")),
		"faction": holder.faction,
		"ship": str(spec.get("name", sid)),
		"target_pos": Vector3.ZERO,
		"target_rot": Vector3.ZERO,
	}
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	if holder.faction != player_fac:
		_enemy_units.append(holder)
		_radar_contacts.append({"node": holder, "team": "enemy"})
	else:
		_ally_units.append(holder)
		_radar_contacts.append({"node": holder, "team": "ally"})

func _remove_node_from_radar(target_node: Node3D) -> void:
	for ri in range(_radar_contacts.size() - 1, -1, -1):
		var rc: Variant = _radar_contacts[ri]
		if rc is Dictionary and (rc as Dictionary).get("node", null) == target_node:
			_radar_contacts.remove_at(ri)

func _count_team_pilots(fac: String) -> int:
	var cnt: int = 0
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	if fac == player_fac:
		cnt += 1
	if _player2 != null and is_instance_valid(_player2) and _player2.faction == fac:
		cnt += 1
	for pid in _remote_peers.keys():
		var rp: Dictionary = _remote_peers[pid]
		if str(rp.get("faction", "")) == fac:
			cnt += 1
	for b in _all_bots:
		if not is_instance_valid(b):
			continue
		if b.faction == fac and not b.is_hyperspace_exiting:
			cnt += 1
	return cnt

func _replace_bot_with_hyperspace_exit(fac: String) -> AiSquadronShip:
	var ppos: Vector3 = _player.global_position if (_player != null and is_instance_valid(_player)) else Vector3.ZERO
	var best: AiSquadronShip = null
	var best_is_hero: bool = true
	var best_d2: float = -1.0
	for b in _all_bots:
		if not is_instance_valid(b):
			continue
		if b.faction != fac or not b.alive or b.is_hyperspace_exiting:
			continue
		var is_h: bool = ShipCatalog.is_hero_ship(b.ship_id)
		var d2: float = ppos.distance_squared_to(b.global_position)
		if best == null or (best_is_hero and not is_h) or (is_h == best_is_hero and d2 > best_d2):
			best = b
			best_is_hero = is_h
			best_d2 = d2
	if best == null:
		return null
	best.set_spatial_engine_active(false)
	_all_bots.erase(best)
	_enemy_units.erase(best)
	_ally_units.erase(best)
	_remove_node_from_radar(best)
	for qi in range(_bot_respawn_queue.size() - 1, -1, -1):
		if _bot_respawn_queue[qi].get("unit", null) == best:
			_bot_respawn_queue.remove_at(qi)
	best.jump_to_hyperspace_and_despawn()
	if _hud != null:
		_hud.show_notice("%s -> HYPERSPACE (PILOT SLOT)" % best.callsign, Color(0.56, 0.90, 1.0), 2.2)
	return best

func simulate_mp_peer_join_for_test(peer: Dictionary) -> AiSquadronShip:
	_spawn_remote_peer(peer)
	var pfac: String = str(peer.get("faction", "empire"))
	var exiting_bot: AiSquadronShip = null
	while _count_team_pilots(pfac) > 6:
		var b: AiSquadronShip = _replace_bot_with_hyperspace_exit(pfac)
		if b == null:
			break
		exiting_bot = b
	if exiting_bot == null and _hud != null:
		_hud.show_notice("PILOT JOINED: " + str(peer.get("name", "Pilot")), Color(0.54, 0.92, 1.0), 2.2)
	return exiting_bot

func _on_mp_peer_joined(peer: Dictionary) -> void:
	simulate_mp_peer_join_for_test(peer)

func _on_mp_peer_left(pid: String) -> void:
	if not _remote_peers.has(pid):
		return
	var rp: Dictionary = _remote_peers[pid]
	var left_fac: String = str(rp.get("faction", "empire"))
	var n: Node3D = rp.get("node", null) as Node3D
	if n != null:
		_enemy_units.erase(n)
		_ally_units.erase(n)
		_remove_node_from_radar(n)
		if is_instance_valid(n):
			n.queue_free()
	_remote_peers.erase(pid)
	if (SquadronState.mp_rotating_mode or SquadronState.mp_online_match) and _count_team_pilots(left_fac) < 6:
		_bot_spawn_seq += 1
		_spawn_single_bot(left_fac, _bot_spawn_seq)

func _on_mp_peer_state(pid: String, msg: Dictionary) -> void:
	if not _remote_peers.has(pid):
		return
	var rp: Dictionary = _remote_peers[pid]
	var p_arr: Array = msg.get("p", [0, 120, 0])
	var r_arr: Array = msg.get("r", [0, 0, 0])
	if p_arr.size() >= 3:
		rp["target_pos"] = Vector3(float(p_arr[0]), float(p_arr[1]), float(p_arr[2]))
	if r_arr.size() >= 3:
		rp["target_rot"] = Vector3(float(r_arr[0]), float(r_arr[1]), float(r_arr[2]))

func _on_mp_peer_fired(pid: String, msg: Dictionary) -> void:
	var o_a: Array = msg.get("o", [0, 0, 0])
	var d_a: Array = msg.get("d", [0, 0, -1])
	var c_a: Array = msg.get("c", [1.0, 0.3, 0.2])
	if o_a.size() >= 3 and d_a.size() >= 3:
		var fac := str(_remote_peers[pid]["faction"]) if _remote_peers.has(pid) else "empire"
		_vfx.fire_bolt(
			Vector3(float(o_a[0]), float(o_a[1]), float(o_a[2])),
			Vector3(float(d_a[0]), float(d_a[1]), float(d_a[2])),
			680.0,
			Color(float(c_a[0]), float(c_a[1]), float(c_a[2])),
			1.45, 1.15, fac, 12.0, false
		)

func _on_mp_local_hit(dmg: float) -> void:
	if _player != null:
		_player.apply_damage(dmg)

func _on_mp_peer_ship_changed(pid: String, new_ship: String) -> void:
	if not _remote_peers.has(pid):
		return
	var rp: Dictionary = _remote_peers[pid]
	var holder: _RemotePeerShip = rp.get("node", null) as _RemotePeerShip
	if holder == null or not is_instance_valid(holder):
		return
	var spec := ShipCatalog.get_ship(new_ship)
	var old_mdl := holder.get_node_or_null("PeerVisualModel")
	if old_mdl != null:
		old_mdl.queue_free()
	var mdl := ShipCatalog.instantiate_glb(str(spec["glb"]), float(spec["extent"]), float(spec.get("rot_y", 180.0)), true, spec)
	mdl.name = "PeerVisualModel"
	holder.add_child(mdl)
	holder.hit_radius = maxf(9.0, float(spec.get("extent", 12.0)) * 0.8)
	rp["ship"] = str(spec.get("name", new_ship))

func _on_mp_disconnected(reason: String) -> void:
	SquadronState.mp_online_match = false
	if _hud != null:
		_hud.show_notice("CLOUDFLARE SERVER DISCONNECTED: %s" % reason.to_upper(), Color(1.0, 0.44, 0.34), 4.0)

func _on_mp_map_changed(map_id: String) -> void:
	var norm_id: String = NetClient.normalize_map_id(map_id)
	var th := ShipCatalog.get_theater(norm_id)
	SquadronState.selected_map_id = str(th["id"])
	SquadronState.selected_era = str(th["era"])
	FlightAudio.fade_out_music(0.45)
	SquadronState.go_to("res://scenes/starfighter_battle.tscn")

class _GroundTargetUnit extends Node3D:
	signal destroyed(unit: Node3D, by_player: bool)
	var display_name: String = "AT-AT WALKER"
	var faction: String = "empire"
	var hp: float = 240.0
	var max_hp: float = 240.0
	var hit_radius: float = 44.0
	var alive: bool = true
	var velocity_world: Vector3 = Vector3.ZERO
	var _vfx: SpaceVFX = null
	var _fire_cd: float = 1.4
	var _toppling: bool = false
	var _topple_t: float = 0.0

	func apply_hit(dmg: float, from_player: bool) -> void:
		if not alive:
			return
		hp -= dmg
		if hp <= 0.0:
			alive = false
			_toppling = true
			if _vfx != null:
				_vfx.spawn_explosion(global_position + Vector3(0.0, 26.0, 0.0), 4.6, Color(1.0, 0.56, 0.14), true)
			destroyed.emit(self, from_player)

	func _process(delta: float) -> void:
		if _toppling:
			_topple_t += delta
			if _topple_t < 2.4:
				rotation.x = lerpf(rotation.x, 0.58, clampf(delta * 2.2, 0.0, 1.0))
				position.y -= delta * 11.0
				if randf() < delta * 3.0 and _vfx != null:
					_vfx.spawn_explosion(global_position + Vector3(randf_range(-18, 18), 16.0, randf_range(-18, 18)), 2.8, Color(1.0, 0.48, 0.12), false)
			return
		if not alive or _vfx == null:
			return
		_fire_cd -= delta
		if _fire_cd <= 0.0:
			_fire_cd = randf_range(1.6, 3.0)
			var hdir := Vector3(randf_range(-0.18, 0.18), randf_range(0.04, 0.14), 1.0).normalized()
			_vfx.fire_bolt(global_position + Vector3(-6.0, 34.0, 44.0), hdir, 560.0, Color(1.0, 0.18, 0.14), 1.35, 0.96, "empire", 8.0, false)
			_vfx.fire_bolt(global_position + Vector3(6.0, 34.0, 44.0), hdir, 560.0, Color(1.0, 0.18, 0.14), 1.35, 0.96, "empire", 8.0, false)

func _update_physical_collisions(_delta: float) -> void:
	_update_physical_collisions_for(_player, _hud)
	if _player2 != null:
		_update_physical_collisions_for(_player2, _hud2)

func sample_ground_surface_at(wx: float, wz: float) -> Dictionary:
	var tid: String = str(_theater.get("id", ""))
	if not (tid in ["hoth", "geonosis", "umbara", "jakku", "tatooine", "mandalore", "starkiller_base", "exegol", "mustafar"]):
		return {"valid": false}
	var y_c: float = _sample_surface_ground_y(tid, wx, wz)
	var eps: float = 3.5
	var y_l: float = _sample_surface_ground_y(tid, wx - eps, wz)
	var y_r: float = _sample_surface_ground_y(tid, wx + eps, wz)
	var y_d: float = _sample_surface_ground_y(tid, wx, wz - eps)
	var y_u: float = _sample_surface_ground_y(tid, wx, wz + eps)
	var n: Vector3 = Vector3(y_l - y_r, 2.0 * eps, y_d - y_u).normalized()
	if n.length_squared() < 0.001:
		n = Vector3.UP
	return {"valid": true, "y": y_c, "normal": n}

func _sample_surface_ground_y(tid: String, wx: float, wz: float) -> float:
	match tid:
		"hoth":
			return _sample_hoth_snow_y(wx, wz)
		"geonosis":
			return _sample_geonosis_canyon_y(wx, wz)
		"umbara":
			return _sample_umbara_canyon_y(wx, wz)
		"jakku":
			return _sample_jakku_dune_y(wx, wz)
		"tatooine":
			return _sample_tatooine_canyon_y(wx, wz)
		"mandalore":
			return _sample_mandalore_caldera_y(wx, wz)
		"starkiller_base":
			if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
				return float(_realworld_terrain.call("sample_height", wx, wz))
			if _ext_theater != null and _ext_theater.has_method("_sample_starkiller_y"):
				return float(_ext_theater.call("_sample_starkiller_y", wx, wz))
			return -118.0
		"exegol":
			if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
				return float(_realworld_terrain.call("sample_height", wx, wz))
			return -146.0
		"kamino", "scarif", "mon_cala", "narkina_5":
			return -148.0
		"cato_neimoidia":
			return -1260.0
		"bespin_sunset", "bespin_day":
			return -480.0
		"eadu":
			return _sample_eadu_canyon_y(wx, wz)
		"lothal":
			return _sample_lothal_steppe_y(wx, wz)
		"mustafar":
			if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
				return maxf(-135.4, float(_realworld_terrain.call("sample_height", wx, wz)))
			return -135.0
	return -118.0

func _update_physical_collisions_for(pl: PlayerStarfighter, hud: FlightHUD) -> void:
	if pl == null:
		return
	var iid: int = pl.get_instance_id()
	if not pl.alive or bool(pl.get("_in_preview")) or pl.is_vulture_walking() or (_hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and bool(_hyperspace_arrival.call("is_blocking_collisions"))):
		_prev_collision_pos.erase(iid)
		if hud != null:
			hud.set_altitude_warning(false)
		return
	var ppos := pl.global_position
	var tid: String = str(_theater["id"])
	var has_floor := (tid in ["hoth", "geonosis", "umbara", "jakku", "tatooine", "mandalore", "bespin_sunset", "bespin_day", "mustafar", "exegol", "starkiller_base", "cato_neimoidia", "eadu", "lothal"]) or (tid in ["kamino", "scarif", "mon_cala", "narkina_5"] and _water_lightning == null and ppos.y < 400.0)
	var warn_low := false
	if has_floor:
		var floor_y := _sample_surface_ground_y(tid, ppos.x, ppos.z)
		if ppos.y < floor_y + 24.0:
			warn_low = true
		if ppos.y < floor_y + 4.5:
			var terr_n := Vector3.UP
			if tid in ["geonosis", "hoth", "tatooine", "jakku"]:
				var d_s: float = 8.0
				var h_l := _sample_surface_ground_y(tid, ppos.x - d_s, ppos.z)
				var h_r := _sample_surface_ground_y(tid, ppos.x + d_s, ppos.z)
				var h_b := _sample_surface_ground_y(tid, ppos.x, ppos.z - d_s)
				var h_f := _sample_surface_ground_y(tid, ppos.x, ppos.z + d_s)
				terr_n = Vector3(h_l - h_r, 2.0 * d_s, h_b - h_f).normalized()
				if terr_n.y < 0.78:
					pl.global_position += Vector3(terr_n.x, 0.0, terr_n.z) * 6.5
			pl.global_position.y = maxf(pl.global_position.y, floor_y + 5.0)
			pl.apply_collision_bounce(terr_n, 22.0, "SURFACE IMPACT - PULL UP!")
	elif _water_lightning != null and ((tid == "kamino") or (tid == "mon_cala") or (tid == "narkina_5" and ppos.y < 400.0) or (tid == "scarif" and ppos.y < 400.0)):
		var wy_ref := -175.0 if (tid == "kamino" or tid == "mon_cala") else (-148.0 if tid == "narkina_5" else -171.0)
		var wy_live: float = wy_ref + float(WATER_LIGHTNING_SCR.sample_wave_height(ppos.x, ppos.z, float(WATER_LIGHTNING_SCR.sim_time), tid == "kamino", tid == "narkina_5"))
		if ppos.y < wy_live + (26.0 if tid == "kamino" else (18.0 if tid == "narkina_5" else 22.0)):
			warn_low = true
	if hud != null:
		hud.set_altitude_warning(warn_low)

	if tid == "scarif" and not _planetary_shield_broken:
		var sh_y := _get_scarif_shield_y(ppos.x, ppos.z)
		if ppos.y < sh_y + 18.0:
			pl.global_position.y = sh_y + 22.0
			var rad_v := Vector2(ppos.x, ppos.z + 520.0)
			var sh_n := Vector3(rad_v.x / 16000.0, 1.0, rad_v.y / 16000.0).normalized()
			_trigger_scarif_shield_impact(Vector3(ppos.x, sh_y, ppos.z))
			pl.apply_collision_bounce(sh_n, 6.0, "PLANETARY SHIELD ACTIVE - DISABLE ISD PERSECUTOR!")

	ppos = pl.global_position
	if not _prev_collision_pos.has(iid):
		_prev_collision_pos[iid] = ppos
	var prev_p: Vector3 = _prev_collision_pos[iid] as Vector3
	var sweep_r: float = clampf(pl.hit_radius * 0.42, 1.8, 6.2)
	var w3d := get_world_3d()
	if w3d != null:
		var col_hit := CollisionBaker.sweep_player_collision(w3d, prev_p, ppos, sweep_r, 2)
		if bool(col_hit["hit"]):
			var hit_n: Vector3 = col_hit["normal"] as Vector3
			var safe_p: Vector3 = col_hit["safe_pos"] as Vector3
			pl.global_position = safe_p + hit_n * maxf(1.8, sweep_r * 0.55)
			var grazing_sin: float = absf((-pl.global_transform.basis.z).dot(hit_n))
			if tid == "sinta_glacier" and grazing_sin < 0.42 and pl.has_method("apply_glancing_ice_scrape"):
				var scrape_dmg: float = clampf(12.0 * (grazing_sin / 0.42), 4.0, 12.0)
				pl.call("apply_glancing_ice_scrape", hit_n, scrape_dmg)
				if _vfx != null and is_instance_valid(_vfx):
					_vfx.spawn_explosion(safe_p, 0.95, Color(0.50, 0.94, 1.0), false)
			else:
				pl.deflect_velocity_from_normal(hit_n)
				var impact_k: float = clampf(grazing_sin, 0.35, 1.0)
				pl.apply_collision_bounce(hit_n, 55.0 * impact_k, "HULL COLLISION!")
	_prev_collision_pos[iid] = pl.global_position

class _RemotePeerShip extends Node3D:
	var peer_id: String = ""
	var faction: String = "empire"
	var hit_radius: float = 10.0
	var alive: bool = true
	var velocity_world: Vector3 = Vector3.ZERO
	var _vfx: SpaceVFX = null
	func apply_hit(dmg: float, from_player: bool) -> void:
		if from_player and NetClient.is_online():
			NetClient.send_hit(peer_id, dmg, "laser")
			if _vfx != null and is_instance_valid(_vfx):
				_vfx.spawn_explosion(global_position, 1.35, Color(0.42, 0.88, 1.0), false)

func rng_cor_y(i: int) -> float:
	return float((i % 3) - 1) * 0.14

func _orient_cylinder_between(mi: MeshInstance3D, p0: Vector3, p1: Vector3) -> void:
	var diff := p1 - p0
	var dist := diff.length()
	if dist < 0.01:
		return
	var d := diff / dist
	var ref_v := Vector3.UP if absf(d.y) < 0.95 else Vector3.RIGHT
	var right := ref_v.cross(d).normalized()
	var fwd := right.cross(d).normalized()
	mi.global_transform = Transform3D(Basis(right, d, fwd), (p0 + p1) * 0.5)

func _spawn_endor_rebel_cruiser(c_name: String, glb: String, ext: float, pos: Vector3, rot_y: float, is_reinforcement: bool = false) -> SquadronCapital:
	if not ResourceLoader.exists(glb):
		return null
	var cap := SquadronCapital.new()
	cap.name = "EndorRebelCruiser_" + c_name.replace(" ", "_").replace("-", "_")
	cap.defer_collision_bake = _arriving_live and not is_reinforcement
	cap.is_ds2_target = true
	cap.auto_free_on_superlaser = true
	cap.neutral_observer = SquadronState.explorer_mode
	cap.position = pos
	add_child(cap)
	cap.setup(c_name, glb, "alliance", ext, _vfx, rot_y)
	if cap.defer_collision_bake:
		_deferred_cap_colliders.append(cap)
	cap.subsystem_destroyed.connect(_on_cap_subsystem_destroyed)
	cap.capital_destroyed.connect(_on_cap_destroyed)
	cap.superlaser_annihilated.connect(_on_endor_ds2_cruiser_annihilated)
	_endor_ds2_targets.append(cap)
	var player_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	if player_fac != "alliance":
		_enemy_units.append(cap)
		_enemy_units.append_array(cap.get_alive_subsystems())
		_enemy_caps.append(cap)
		_radar_contacts.append({"node": cap, "team": "enemy"})
		cap.set_enemy_targets(_ally_units)
	else:
		_ally_units.append(cap)
		_radar_contacts.append({"node": cap, "team": "capital"})
		cap.set_enemy_targets(_enemy_units)
	if is_reinforcement:
		if _vfx != null:
			_vfx.spawn_explosion(pos, 7.2, Color(0.36, 0.90, 1.0), false)
		if _hud != null:
			_hud.show_notice("REBEL REINFORCEMENT ARRIVED: %s" % c_name.to_upper(), Color(0.42, 0.92, 1.0), 3.0)
	return cap

func _on_endor_ds2_cruiser_annihilated(cap: Node3D) -> void:
	if cap == null:
		return
	_endor_ds2_targets.erase(cap)
	_ally_units.erase(cap)
	_enemy_units.erase(cap)
	_enemy_caps.erase(cap)
	_remove_node_from_radar(cap)
	if _endor_laser_target == cap:
		_endor_laser_target = null
	if _player != null and is_instance_valid(_player):
		if _player.locked_target == cap:
			_player.locked_target = null
			_player.lock_progress = 0.0
		if _player.missile_seek_target == cap:
			_player.missile_seek_target = null

func _acquire_next_endor_ds2_target() -> SquadronCapital:
	for ti in range(_endor_ds2_targets.size() - 1, -1, -1):
		var cand: SquadronCapital = _endor_ds2_targets[ti]
		if cand == null or not is_instance_valid(cand) or not cand.alive or cand.is_dying():
			_endor_ds2_targets.remove_at(ti)
	if not _endor_ds2_targets.is_empty():
		return _endor_ds2_targets[0]
	# Spawn fresh Rebel reinforcement cruiser in clear DS2 sightline so long battles stay alive!
	var rein_specs: Array = [
		["MC80 Independence", "res://assets/env/mc80_liberty_aaa.glb", 510.0, Vector3(-760.0, 175.0, -880.0), 58.0],
		["MC40a Mon Karren", "res://assets/fotg/mc40.glb", 390.0, Vector3(-1120.0, 295.0, -1240.0), 44.0],
		["Nebulon-B Vigilance", "res://assets/fotg/nebulon-b.glb", 330.0, Vector3(-480.0, 240.0, -540.0), 142.0],
		["MC80 Defiance", "res://assets/env/mc80_liberty_aaa.glb", 500.0, Vector3(-920.0, 125.0, -980.0), 66.0],
	]
	var sp: Array = rein_specs[_endor_ds2_reinforce_idx % rein_specs.size()] as Array
	var wave_num: int = int(_endor_ds2_reinforce_idx / rein_specs.size()) + 1
	_endor_ds2_reinforce_idx += 1
	var glb_p: String = str(sp[1])
	if not ResourceLoader.exists(glb_p):
		glb_p = "res://assets/fotg/mc40.glb"
	var cname: String = str(sp[0]) if wave_num <= 1 else ("%s-%d" % [str(sp[0]), wave_num])
	var jitter := Vector3(randf_range(-90.0, 90.0), randf_range(-35.0, 45.0), randf_range(-90.0, 90.0))
	return _spawn_endor_rebel_cruiser(cname, glb_p, float(sp[2]), (sp[3] as Vector3) + jitter, float(sp[4]), true)

func _aim_endor_superlaser_at(target_pos: Vector3) -> void:
	_endor_laser_target_pos = target_pos
	var main_len: float = maxf(40.0, _endor_laser_focal_w.distance_to(target_pos))
	for bmi in _endor_laser_main_beams:
		if bmi == null or not is_instance_valid(bmi):
			continue
		var bcm: CylinderMesh = bmi.mesh as CylinderMesh
		if bcm != null:
			bcm.height = main_len
		_orient_cylinder_between(bmi, _endor_laser_focal_w, target_pos)
	if _endor_laser_imp_core != null and is_instance_valid(_endor_laser_imp_core):
		_endor_laser_imp_core.global_position = target_pos
	if _endor_laser_imp_halo != null and is_instance_valid(_endor_laser_imp_halo):
		_endor_laser_imp_halo.global_position = target_pos
	if _endor_laser_sparks != null and is_instance_valid(_endor_laser_sparks):
		_endor_laser_sparks.global_position = target_pos

func _build_endor_superlaser(ds2: Node3D, target_pos: Vector3) -> void:
	var dish_node: Node = ds2.find_child("DS2_Dish", true, false)
	var dish_mi: MeshInstance3D = dish_node as MeshInstance3D
	if dish_mi == null and dish_node != null:
		for dch in dish_node.get_children():
			if dch is MeshInstance3D:
				dish_mi = dch as MeshInstance3D
				break
	if dish_mi == null or dish_mi.mesh == null:
		return
	var dish_aabb: AABB = dish_mi.get_aabb()
	var dish_c: Vector3 = dish_aabb.get_center()
	var dish_xf: Transform3D = dish_mi.global_transform
	var dish_center_w: Vector3 = dish_xf * dish_c
	var radial_w: Vector3 = dish_center_w - ds2.global_position
	var want_dir_w: Vector3 = (target_pos - ds2.global_position).normalized()
	if radial_w.length_squared() > 1.0 and want_dir_w.length_squared() > 0.5:
		var cur_n: Vector3 = radial_w.normalized()
		# Step 1: Yaw Death Star II cleanly around world UP to face the Rebel fleet azimuth (keeps equatorial trench level)
		var cur_h := Vector3(cur_n.x, 0.0, cur_n.z)
		var want_h := Vector3(want_dir_w.x, 0.0, want_dir_w.z)
		if cur_h.length_squared() > 0.0001 and want_h.length_squared() > 0.0001:
			var yaw_q := Quaternion(cur_h.normalized(), want_h.normalized())
			ds2.global_transform.basis = (Basis(yaw_q) * ds2.global_transform.basis).orthonormalized()
			dish_xf = dish_mi.global_transform
			dish_center_w = dish_xf * dish_c
			cur_n = (dish_center_w - ds2.global_position).normalized()
		# Step 2: Pitch Death Star II cleanly in the target vertical plane so focal-to-target superlaser has ZERO kink!
		var pitch_q := Quaternion(cur_n, want_dir_w)
		ds2.global_transform.basis = (Basis(pitch_q) * ds2.global_transform.basis).orthonormalized()
		dish_xf = dish_mi.global_transform
		dish_center_w = dish_xf * dish_c
		radial_w = dish_center_w - ds2.global_position
	var dish_norm_w: Vector3 = radial_w.normalized() if radial_w.length_squared() > 1.0 else (target_pos - dish_center_w).normalized()
	var scale_w: float = dish_xf.basis.x.length()
	var rim_r_w: float = (maxf(dish_aabb.size.x, dish_aabb.size.y) * 0.465) * scale_w
	var beam_k := maxf(1.0, rim_r_w / 180.0)
	var ref_u := Vector3.UP if absf(dish_norm_w.y) < 0.92 else Vector3.RIGHT
	var u_w := ref_u.cross(dish_norm_w).normalized()
	var v_w := dish_norm_w.cross(u_w).normalized()
	var focal_w := dish_center_w + dish_norm_w * (rim_r_w * 0.94)
	_endor_laser_focal_w = focal_w
	_endor_laser_beam_k = beam_k

	_endor_laser_root = Node3D.new()
	_endor_laser_root.name = "EndorSuperlaser"
	add_child(_endor_laser_root)
	_endor_laser_mats.clear()
	_endor_laser_main_beams.clear()

	var beam_sh := Shader.new()
	beam_sh.code = SUPERLASER_BEAM_SHADER
	var dish_sh := Shader.new()
	dish_sh.code = SUPERLASER_DISH_GLOW_SHADER

	# 1. Soft emerald glow filling the concave dish + emerald omni bounce
	var dg_mat := ShaderMaterial.new()
	dg_mat.shader = dish_sh
	dg_mat.set_shader_parameter("intensity", 1.15)
	_endor_laser_mats.append(dg_mat)
	var dg := MeshInstance3D.new()
	var qm := QuadMesh.new()
	qm.size = Vector2(rim_r_w * 2.04, rim_r_w * 2.04)
	dg.mesh = qm
	dg.material_override = dg_mat
	dg.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(dg)
	dg.global_transform = Transform3D(Basis(u_w, v_w, dish_norm_w), dish_center_w + dish_norm_w * (rim_r_w * 0.14))

	_endor_laser_light = OmniLight3D.new()
	_endor_laser_light.light_color = Color(0.22, 1.0, 0.46)
	_endor_laser_light.light_energy = 8.0
	_endor_laser_light.omni_range = rim_r_w * 2.8
	_endor_laser_light.light_volumetric_fog_energy = 0.0
	_endor_laser_root.add_child(_endor_laser_light)
	_endor_laser_light.global_position = dish_center_w + dish_norm_w * (rim_r_w * 0.55)

	# 2. 8 convergent rim tributary beams + 1 central dish emitter beam
	var trib_core_mat := ShaderMaterial.new()
	trib_core_mat.shader = beam_sh
	trib_core_mat.set_shader_parameter("beam_col", Color(0.18, 1.0, 0.44))
	trib_core_mat.set_shader_parameter("core_col", Color(0.92, 1.0, 0.94))
	trib_core_mat.set_shader_parameter("intensity", 5.2)
	trib_core_mat.set_shader_parameter("pulse_speed", 12.0)
	_endor_laser_mats.append(trib_core_mat)

	var trib_sheath_mat := ShaderMaterial.new()
	trib_sheath_mat.shader = beam_sh
	trib_sheath_mat.set_shader_parameter("beam_col", Color(0.10, 0.96, 0.50))
	trib_sheath_mat.set_shader_parameter("core_col", Color(0.65, 1.0, 0.80))
	trib_sheath_mat.set_shader_parameter("intensity", 2.4)
	trib_sheath_mat.set_shader_parameter("pulse_speed", 10.0)
	_endor_laser_mats.append(trib_sheath_mat)

	var trib_origins: Array[Vector3] = [dish_center_w + dish_norm_w * (rim_r_w * 0.06)]
	for ti in range(8):
		var a: float = float(ti) * TAU / 8.0
		trib_origins.append(dish_center_w + dish_norm_w * (rim_r_w * 0.22) + (u_w * cos(a) + v_w * sin(a)) * rim_r_w)

	for orig in trib_origins:
		var tlen: float = orig.distance_to(focal_w)
		var tc := MeshInstance3D.new()
		var tcm := CylinderMesh.new(); tcm.top_radius = 1.5 * beam_k; tcm.bottom_radius = 1.5 * beam_k; tcm.height = tlen; tcm.radial_segments = 10
		tc.mesh = tcm; tc.material_override = trib_core_mat; tc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_endor_laser_root.add_child(tc)
		_orient_cylinder_between(tc, orig, focal_w)

		var ts_mi := MeshInstance3D.new()
		var tsm := CylinderMesh.new(); tsm.top_radius = 3.4 * beam_k; tsm.bottom_radius = 3.4 * beam_k; tsm.height = tlen; tsm.radial_segments = 10
		ts_mi.mesh = tsm; ts_mi.material_override = trib_sheath_mat; ts_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_endor_laser_root.add_child(ts_mi)
		_orient_cylinder_between(ts_mi, orig, focal_w)

	# 3. Focal ignition star floating in front of the concave dish
	var foc_core_mat := ShaderMaterial.new()
	foc_core_mat.shader = beam_sh
	foc_core_mat.set_shader_parameter("beam_col", Color(0.84, 1.0, 0.90))
	foc_core_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 1.0))
	foc_core_mat.set_shader_parameter("intensity", 7.2)
	_endor_laser_mats.append(foc_core_mat)
	var foc_core := MeshInstance3D.new()
	var fsm := SphereMesh.new(); fsm.radius = 16.0 * beam_k; fsm.height = 32.0 * beam_k; fsm.radial_segments = 24; fsm.rings = 14
	foc_core.mesh = fsm; foc_core.material_override = foc_core_mat; foc_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(foc_core)
	foc_core.global_position = focal_w

	var foc_halo_mat := ShaderMaterial.new()
	foc_halo_mat.shader = beam_sh
	foc_halo_mat.set_shader_parameter("beam_col", Color(0.14, 1.0, 0.44))
	foc_halo_mat.set_shader_parameter("core_col", Color(0.75, 1.0, 0.85))
	foc_halo_mat.set_shader_parameter("intensity", 3.4)
	_endor_laser_mats.append(foc_halo_mat)
	var foc_halo := MeshInstance3D.new()
	var fhm := SphereMesh.new(); fhm.radius = 44.0 * beam_k; fhm.height = 88.0 * beam_k; fhm.radial_segments = 24; fhm.rings = 14
	foc_halo.mesh = fhm; foc_halo.material_override = foc_halo_mat; foc_halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(foc_halo)
	foc_halo.global_position = focal_w

	# 4. Main 3-layer volumetric superlaser beam dynamically aimed at active Rebel cruiser target!
	var main_len: float = maxf(40.0, focal_w.distance_to(target_pos))
	var layers: Array = [
		[5.5 * beam_k * 0.72, 5.5, Color(0.90, 1.0, 0.94), Color(1.0, 1.0, 1.0), 6.5],
		[13.5 * beam_k * 0.72, 13.5, Color(0.16, 1.0, 0.44), Color(0.84, 1.0, 0.90), 4.0],
		[26.0 * beam_k * 0.72, 26.0, Color(0.10, 0.94, 0.56), Color(0.45, 1.0, 0.72), 1.8],
	]
	for ld in layers:
		var lm := ShaderMaterial.new()
		lm.shader = beam_sh
		lm.set_shader_parameter("beam_col", ld[2])
		lm.set_shader_parameter("core_col", ld[3])
		lm.set_shader_parameter("intensity", float(ld[4]))
		lm.set_shader_parameter("pulse_speed", 11.0)
		_endor_laser_mats.append(lm)
		var bmi := MeshInstance3D.new()
		var bcm := CylinderMesh.new()
		bcm.top_radius = float(ld[1])
		bcm.bottom_radius = float(ld[0])
		bcm.height = main_len
		bcm.radial_segments = 24
		bmi.mesh = bcm
		bmi.material_override = lm
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_endor_laser_root.add_child(bmi)
		_endor_laser_main_beams.append(bmi)

	# 5. Blinding impact flare + hull-shatter sparks dynamically repositioned onto active target hull
	_endor_laser_imp_core = MeshInstance3D.new()
	var ism := SphereMesh.new(); ism.radius = 22.0; ism.height = 44.0; ism.radial_segments = 24; ism.rings = 14
	_endor_laser_imp_core.mesh = ism; _endor_laser_imp_core.material_override = foc_core_mat; _endor_laser_imp_core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(_endor_laser_imp_core)

	_endor_laser_imp_halo = MeshInstance3D.new()
	var ihm := SphereMesh.new(); ihm.radius = 54.0; ihm.height = 108.0; ihm.radial_segments = 24; ihm.rings = 14
	_endor_laser_imp_halo.mesh = ihm; _endor_laser_imp_halo.material_override = foc_halo_mat; _endor_laser_imp_halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(_endor_laser_imp_halo)

	var sh_mm := MultiMesh.new()
	sh_mm.transform_format = MultiMesh.TRANSFORM_3D
	var sh_bm := BoxMesh.new(); sh_bm.size = Vector3(1.6, 1.6, 26.0)
	sh_mm.mesh = sh_bm
	sh_mm.instance_count = 28
	var sh_rng := RandomNumberGenerator.new(); sh_rng.seed = 1983
	for si in range(28):
		var s_dir := Vector3(sh_rng.randf_range(-1.0, 1.0), sh_rng.randf_range(-0.7, 0.9), sh_rng.randf_range(-1.0, 1.0)).normalized()
		var s_dist: float = sh_rng.randf_range(22.0, 74.0)
		var s_len: float = sh_rng.randf_range(0.65, 1.55)
		var sb := Basis().looking_at(s_dir, Vector3.UP).scaled_local(Vector3(1.0, 1.0, s_len))
		sh_mm.set_instance_transform(si, Transform3D(sb, s_dir * s_dist))
	var sh_mat := StandardMaterial3D.new()
	sh_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sh_mat.albedo_color = Color(1.0, 0.62, 0.18)
	sh_mat.emission_enabled = true
	sh_mat.emission = Color(1.0, 0.48, 0.10)
	sh_mat.emission_energy_multiplier = 6.2
	_endor_laser_sparks = MultiMeshInstance3D.new()
	_endor_laser_sparks.name = "EndorHullShatterSparks"
	_endor_laser_sparks.multimesh = sh_mm
	_endor_laser_sparks.material_override = sh_mat
	_endor_laser_sparks.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_endor_laser_root.add_child(_endor_laser_sparks)

	_aim_endor_superlaser_at(target_pos)
	_endor_laser_t = 1.95
	_endor_laser_impact_fired = false
	_endor_laser_charge_announced = false
	_update_endor_superlaser(0.0)

func _update_endor_superlaser(delta: float) -> void:
	if _endor_laser_root == null or _paused:
		return
	_endor_laser_t += delta
	if _endor_laser_t >= _endor_laser_cycle_dur:
		_endor_laser_t = fmod(_endor_laser_t, _endor_laser_cycle_dur)
		_endor_laser_impact_fired = false
		_endor_laser_charge_announced = false
		_endor_laser_target = null
	var ph: float = _endor_laser_t

	# Acquire next surviving Rebel capital cruiser target at the start of each charge cycle
	if ph < 2.25 and not _endor_laser_impact_fired:
		if _endor_laser_target == null or not is_instance_valid(_endor_laser_target) or not _endor_laser_target.alive or _endor_laser_target.is_dying():
			_endor_laser_target = _acquire_next_endor_ds2_target()
		if _endor_laser_target != null and is_instance_valid(_endor_laser_target):
			_aim_endor_superlaser_at(_endor_laser_target.get_hull_world_center())
			if ph >= 0.30 and ph < 1.80 and not _endor_laser_charge_announced:
				_endor_laser_charge_announced = true
				if _hud != null:
					_hud.show_notice("DEATH STAR II SUPERLASER TARGETING %s!" % _endor_laser_target.display_name.to_upper(), Color(0.36, 1.0, 0.56), 3.0)
	elif ph < 5.4 and _endor_laser_target != null and is_instance_valid(_endor_laser_target) and _endor_laser_target.alive:
		_aim_endor_superlaser_at(_endor_laser_target.get_hull_world_center())

	# Trigger TRUE catastrophic capital ship destruction on superlaser beam impact!
	if ph >= 2.25 and not _endor_laser_impact_fired:
		_endor_laser_impact_fired = true
		if _endor_laser_target != null and is_instance_valid(_endor_laser_target) and _endor_laser_target.alive and not _endor_laser_target.is_dying():
			var tpos: Vector3 = _endor_laser_target.get_hull_world_center()
			var bdir: Vector3 = (tpos - _endor_laser_focal_w).normalized()
			var tname: String = _endor_laser_target.display_name.to_upper()
			_aim_endor_superlaser_at(tpos)
			_endor_laser_target.trigger_superlaser_destruction(tpos, bdir)
			if _hud != null:
				_hud.show_notice("DEATH STAR II SUPERLASER DESTROYED %s!" % tname, Color(0.34, 1.0, 0.54), 4.2)
				_hud.push_killfeed("DEATH STAR II  X  %s" % tname, Color(0.32, 1.0, 0.52))
			if _player != null and is_instance_valid(_player):
				_player.add_camera_shake(0.75)
			if _lens_fx != null and _player != null and is_instance_valid(_player):
				var pcam := _player.get_active_camera()
				if pcam != null and not pcam.is_position_behind(tpos):
					var sz := get_viewport().get_visible_rect().size
					if sz.x > 10.0 and sz.y > 10.0:
						var sp := pcam.unproject_position(tpos)
						_lens_fx.trigger_flare(Color(0.24, 1.0, 0.50), 0.78, Vector2(clampf(sp.x / sz.x, 0.05, 0.95), clampf(sp.y / sz.y, 0.05, 0.95)), 0.85)

	var main_w: float = 0.0
	var dish_w: float = 0.0
	if ph < 2.25:
		dish_w = clampf(ph / 1.65, 0.0, 1.0)
		main_w = clampf((ph - 1.55) / 0.70, 0.0, 1.0)
	elif ph < 5.20:
		dish_w = 1.0
		main_w = 1.0
	elif ph < 6.80:
		var fd: float = 1.0 - (ph - 5.20) / 1.60
		dish_w = clampf(fd, 0.0, 1.0)
		main_w = clampf(fd, 0.0, 1.0)
	_endor_laser_root.visible = dish_w > 0.02 or main_w > 0.02
	if not _endor_laser_root.visible:
		return
	var base_int: Array[float] = [1.15, 5.2, 2.4, 7.2, 3.4, 6.5, 4.0, 1.8]
	for i in range(mini(_endor_laser_mats.size(), base_int.size())):
		var w: float = dish_w if i < 3 else main_w
		_endor_laser_mats[i].set_shader_parameter("intensity", base_int[i] * w)
	if _endor_laser_light != null:
		_endor_laser_light.light_energy = 8.0 * dish_w

func _build_geonosis_core_takedown(core_pos: Vector3, p_fac_geo: String = "alliance") -> void:
	_geo_spha_mats.clear()
	_geo_spha_beams.clear()
	_geo_spha_targets.clear()
	_geo_spha_breach_announced = false
	var sh := Shader.new()
	sh.code = SUPERLASER_BEAM_SHADER

	# Crisp Episode II electric-cyan SPHA-T turbolaser beams (saturated cyan sheath + tight core, ZERO white blowout!)
	var core_mat := ShaderMaterial.new()
	core_mat.shader = sh
	core_mat.set_shader_parameter("beam_col", Color(0.04, 0.70, 1.0))
	core_mat.set_shader_parameter("core_col", Color(0.76, 0.96, 1.0))
	core_mat.set_shader_parameter("intensity", 3.4)
	core_mat.set_shader_parameter("pulse_speed", 13.0)
	_geo_spha_mats.append(core_mat)

	var sheath_mat := ShaderMaterial.new()
	sheath_mat.shader = sh
	sheath_mat.set_shader_parameter("beam_col", Color(0.02, 0.45, 1.0))
	sheath_mat.set_shader_parameter("core_col", Color(0.32, 0.84, 1.0))
	sheath_mat.set_shader_parameter("intensity", 1.4)
	sheath_mat.set_shader_parameter("pulse_speed", 10.0)
	_geo_spha_mats.append(sheath_mat)

	# 4 Real Grounded AAA Republic SPHA-T Artillery Walkers on the verified flat South Republic Ridge (span 2..14m)
	# firing onto exterior lower-hemisphere hull points of the lifting Core Ship (~308m radius)
	var spha_specs: Array = [
		[Vector2(-240.0, 310.0), Vector3(-145.0, -108.0, 252.0)],
		[Vector2(-80.0, 340.0), Vector3(-48.0, -138.0, 272.0)],
		[Vector2(95.0, 335.0), Vector3(52.0, -134.0, 274.0)],
		[Vector2(255.0, 295.0), Vector3(148.0, -96.0, 256.0)],
	]
	for si in range(spha_specs.size()):
		var sp_e: Array = spha_specs[si] as Array
		var sxz: Vector2 = sp_e[0] as Vector2
		var loc_off: Vector3 = sp_e[1] as Vector3
		var fwd_h := Vector3(core_pos.x - sxz.x, 0.0, core_pos.z - sxz.y).normalized()
		var right_h := fwd_h.cross(Vector3.UP).normalized()
		# Ground SPHA-T across its 4-corner caterpillar footprint so zero legs float!
		var sy_g: float = _sample_geonosis_canyon_y(sxz.x, sxz.y)
		for cx_s in [-14.0, 14.0]:
			for cz_s in [-38.0, 38.0]:
				var gp := Vector2(sxz.x + right_h.x * cx_s + fwd_h.x * cz_s, sxz.y + right_h.z * cx_s + fwd_h.z * cz_s)
				sy_g = minf(sy_g, _sample_geonosis_canyon_y(gp.x, gp.y))
		var spha_pos := Vector3(sxz.x, sy_g - 0.65, sxz.y)
		var d_n: float = 18.0
		var h_l := _sample_geonosis_canyon_y(sxz.x - d_n, sxz.y)
		var h_r := _sample_geonosis_canyon_y(sxz.x + d_n, sxz.y)
		var h_b := _sample_geonosis_canyon_y(sxz.x, sxz.y - d_n)
		var h_f := _sample_geonosis_canyon_y(sxz.x, sxz.y + d_n)
		var terr_n := Vector3(h_l - h_r, 2.0 * d_n, h_b - h_f).normalized()
		var spha_up := Vector3.UP.lerp(terr_n, 0.55).normalized()
		var spha_r := fwd_h.cross(spha_up).normalized()
		var spha_f := spha_up.cross(spha_r).normalized()

		var spha_n := _instantiate_raw_glb_scaled("res://assets/fotg/spha_t.glb", 96.0, 0.0, not SquadronState.is_mobile_mode())
		var p0 := spha_pos + Vector3(0.0, 36.0, 0.0) + spha_f * 32.0
		var spha_tgt: ExtendedTheaters.ReactorCoreTarget = null
		if spha_n != null:
			spha_n.name = "GeonosisSPHAT_%d" % si
			spha_n.position = spha_pos
			spha_n.basis = Basis(spha_r, spha_up, -spha_f)
			_surface_root.add_child(spha_n)
			var muzzle_n := spha_n.find_child("SPHAT_Muzzle", true, false) as Node3D
			if muzzle_n != null:
				p0 = muzzle_n.global_position
			else:
				var sc_est: float = 96.0 / 143.366
				p0 = spha_n.to_global(Vector3(0.0, 58.231 * sc_est, -54.517 * sc_est))

			# Destructible CIS objective on every SPHA-T artillery walker (symmetric Republic vs CIS gameplay!)
			spha_tgt = ExtendedTheaters.ReactorCoreTarget.new()
			spha_tgt.name = "GeonosisSPHATTarget_%d" % si
			_surface_root.add_child(spha_tgt)
			spha_tgt.position = spha_pos + Vector3(0.0, 22.0, 0.0)
			spha_tgt.setup_core("REPUBLIC SPHA-T %d" % (si + 1), "alliance", 190.0, 28.0, Color(0.18, 0.82, 1.0), _vfx, false, true, true)
			var spha_ref: Node3D = spha_n
			var spha_idx: int = si
			spha_tgt.core_destroyed.connect(func(n_sp: String, wp_sp: Vector3):
				if _vfx != null:
					_vfx.spawn_explosion(wp_sp + Vector3(0.0, 8.0, 0.0), 5.2, Color(1.0, 0.56, 0.14), true)
					_vfx.spawn_explosion(wp_sp + Vector3(0.0, 24.0, 0.0), 3.6, Color(0.24, 0.84, 1.0), false)
				if is_instance_valid(spha_ref):
					_tint_hull_materials(spha_ref, Color(0.20, 0.18, 0.17), 0.94, 0.35)
					spha_ref.position.y -= 2.4
					spha_ref.rotation_degrees.z += (11.0 if (spha_idx % 2 == 0) else -11.0)
				_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
					[wp_sp + Vector3(0.0, 6.0, 0.0)], [240.0], [36.0],
					Color(0.16, 0.13, 0.11), Color(1.0, 0.52, 0.16), Vector3(0.88, 0.0, 0.46), 420 + spha_idx
				))
				_apply_objective_ticket_delta("alliance", 12)
				if p_fac_geo == "empire":
					_player_score += 250
				if _hud != null:
					_hud.show_notice("%s DESTROYED!" % n_sp, Color(0.38, 0.92, 1.0) if p_fac_geo == "empire" else Color(1.0, 0.48, 0.34), 3.2)
					_hud.push_killfeed("%s DESTROYED (-12)" % n_sp, Color(0.38, 0.92, 1.0) if p_fac_geo == "empire" else Color(1.0, 0.48, 0.34))
				if _player != null:
					_player.add_camera_shake(0.42)
			)
			_geo_spha_targets.append(spha_tgt)
			if p_fac_geo == "empire":
				_enemy_units.append(spha_tgt)
				_extra_subsystems.append(spha_tgt)
				_radar_contacts.append({"node": spha_tgt, "team": "capital"})
			else:
				_ally_units.append(spha_tgt)
				_radar_contacts.append({"node": spha_tgt, "team": "ally"})

		var p1: Vector3 = core_pos + loc_off
		var bc := MeshInstance3D.new()
		bc.name = "GeoSphaBeamCore"
		var bcm := CylinderMesh.new(); bcm.top_radius = 1.05; bcm.bottom_radius = 1.05; bcm.height = 1.0; bcm.radial_segments = 24
		bc.mesh = bcm; bc.material_override = core_mat; bc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(bc)
		_orient_cylinder_between(bc, p0, p1)
		bc.scale = Vector3(1.0, p0.distance_to(p1), 1.0)

		var bs := MeshInstance3D.new()
		bs.name = "GeoSphaBeamSheath"
		var bsm := CylinderMesh.new(); bsm.top_radius = 2.95; bsm.bottom_radius = 2.95; bsm.height = 1.0; bsm.radial_segments = 24
		bs.mesh = bsm; bs.material_override = sheath_mat; bs.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(bs)
		_orient_cylinder_between(bs, p0, p1)
		bs.scale = Vector3(1.0, p0.distance_to(p1), 1.0)

		# Tight, smooth 24x16 electric-cyan hull scorch flare (ZERO faceted white lollipop!)
		var fc := MeshInstance3D.new()
		fc.name = "GeoSphaFlareCore"
		var fsm := SphereMesh.new(); fsm.radius = 7.5; fsm.height = 15.0; fsm.radial_segments = 24; fsm.rings = 16
		fc.mesh = fsm; fc.material_override = core_mat; fc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(fc)
		fc.global_position = p1

		var fh := MeshInstance3D.new()
		fh.name = "GeoSphaFlareHalo"
		var fhm := SphereMesh.new(); fhm.radius = 18.0; fhm.height = 36.0; fhm.radial_segments = 24; fhm.rings = 16
		fh.mesh = fhm; fh.material_override = sheath_mat; fh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(fh)
		fh.global_position = p1

		_geo_spha_beams.append({
			"p0": p0, "off": loc_off, "core": bc, "sheath": bs, "flare_c": fc, "flare_h": fh,
			"spha_target": spha_tgt,
		})
		_vfx.spawn_explosion(p1 + Vector3(0.0, 12.0, 8.0), 3.4, Color(1.0, 0.56, 0.14))

	# 4 Animated Republic AT-AP Artillery Walkers (at_ap_walker_aaa.glb) flanking the South Ridge & firing mass-driver bolts!
	_geo_ataps.clear()
	if ResourceLoader.exists("res://assets/env/at_ap_walker_aaa.glb"):
		var atap_specs: Array = [
			[Vector2(-325.0, 275.0), true],
			[Vector2(-155.0, 245.0), false],
			[Vector2(175.0, 240.0), false],
			[Vector2(330.0, 270.0), true],
		]
		for ai in range(atap_specs.size()):
			var ae: Array = atap_specs[ai] as Array
			var axz: Vector2 = ae[0] as Vector2
			var walk_anim: bool = bool(ae[1])
			var afwd_h := Vector3(core_pos.x - axz.x, 0.0, core_pos.z - axz.y).normalized()
			var aright_h := afwd_h.cross(Vector3.UP).normalized()
			var ay_g: float = _sample_geonosis_canyon_y(axz.x, axz.y)
			for cx_a in [-4.5, 4.5]:
				for cz_a in [-5.5, 5.5]:
					var agp := Vector2(axz.x + aright_h.x * cx_a + afwd_h.x * cz_a, axz.y + aright_h.z * cx_a + afwd_h.z * cz_a)
					ay_g = minf(ay_g, _sample_geonosis_canyon_y(agp.x, agp.y))
			var atap_pos := Vector3(axz.x, ay_g - 0.35, axz.y)
			var atap_n := _instantiate_raw_glb_scaled("res://assets/env/at_ap_walker_aaa.glb", 26.0, 0.0, not SquadronState.is_mobile_mode())
			if atap_n != null:
				atap_n.name = "GeonosisATAP_%d" % ai
				atap_n.position = atap_pos
				atap_n.basis = Basis(aright_h, Vector3.UP, -afwd_h)
				_surface_root.add_child(atap_n)
				var ap_list: Array[Node] = atap_n.find_children("*", "AnimationPlayer", true, false)
				for ap_node in ap_list:
					var ap := ap_node as AnimationPlayer
					if ap == null:
						continue
					var want_clip: String = "Armature|Walker Walk" if walk_anim else "Armature|Idle"
					var chosen_clip: String = ""
					for aname in ap.get_animation_list():
						if aname == want_clip or (walk_anim and "Walk" in aname) or ((not walk_anim) and "Idle" in aname):
							chosen_clip = aname
							break
					if chosen_clip.is_empty() and ap.get_animation_list().size() > 0:
						chosen_clip = ap.get_animation_list()[0]
					if not chosen_clip.is_empty():
						var anim_res: Animation = ap.get_animation(chosen_clip)
						if anim_res != null:
							anim_res.loop_mode = Animation.LOOP_LINEAR
						ap.play(chosen_clip)
						ap.advance(float(ai) * 0.65)
				var atap_tgt := ExtendedTheaters.ReactorCoreTarget.new()
				atap_tgt.name = "GeonosisATAPTarget_%d" % ai
				_surface_root.add_child(atap_tgt)
				atap_tgt.position = atap_pos + Vector3(0.0, 10.5, 0.0)
				atap_tgt.setup_core("REPUBLIC AT-AP %d" % (ai + 1), "alliance", 120.0, 14.0, Color(0.24, 0.82, 1.0), _vfx, false, true, true)
				var atap_ref: Node3D = atap_n
				var atap_idx: int = ai
				atap_tgt.core_destroyed.connect(func(n_ap: String, wp_ap: Vector3):
					if _vfx != null:
						_vfx.spawn_explosion(wp_ap + Vector3(0.0, 4.0, 0.0), 3.8, Color(1.0, 0.56, 0.14), true)
					if is_instance_valid(atap_ref):
						_tint_hull_materials(atap_ref, Color(0.20, 0.18, 0.17), 0.94, 0.35)
						atap_ref.position.y -= 1.8
						atap_ref.rotation_degrees.z += (24.0 if (atap_idx % 2 == 0) else -24.0)
					_apply_objective_ticket_delta("alliance", 6)
					if p_fac_geo == "empire":
						_player_score += 150
					if _hud != null:
						_hud.show_notice("%s DESTROYED!" % n_ap, Color(0.38, 0.92, 1.0) if p_fac_geo == "empire" else Color(1.0, 0.48, 0.34), 2.8)
				)
				if p_fac_geo == "empire":
					_enemy_units.append(atap_tgt)
					_radar_contacts.append({"node": atap_tgt, "team": "enemy"})
				else:
					_ally_units.append(atap_tgt)
					_radar_contacts.append({"node": atap_tgt, "team": "ally"})
				var muz_w: Vector3 = atap_pos + Vector3(0.0, 14.5, 0.0) + afwd_h * 18.0
				_geo_ataps.append({
					"node": atap_n, "target": atap_tgt, "muzzle": muz_w, "fwd": afwd_h,
					"cd": 0.9 + float(ai) * 0.72,
				})

func _geo_bezier(p0: Vector3, c1: Vector3, c2: Vector3, p1: Vector3, t: float) -> Vector3:
	var u := 1.0 - t
	return u * u * u * p0 + 3.0 * u * u * t * c1 + 3.0 * u * t * t * c2 + t * t * t * p1

func _spawn_geo_missile(p0: Vector3, c1: Vector3, c2: Vector3, p1: Vector3, init_u: float = 0.0, dur: float = 2.8) -> void:
	if _geo_live_missiles.size() >= 14 or _geo_missile_mat == null or _surface_root == null:
		return
	var im := ImmediateMesh.new()
	var ribbon := MeshInstance3D.new()
	ribbon.name = "GeoMissileTrail"
	ribbon.mesh = im
	ribbon.material_override = _geo_missile_mat
	ribbon.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_surface_root.add_child(ribbon)

	var tip := MeshInstance3D.new()
	tip.name = "GeoMissileTip"
	var sm := SphereMesh.new(); sm.radius = 0.85; sm.height = 1.70; sm.radial_segments = 24; sm.rings = 12
	tip.mesh = sm
	tip.material_override = _geo_rocket_mat
	tip.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_surface_root.add_child(tip)
	if _geo_rocket_halo_mat != null:
		var halo := MeshInstance3D.new()
		halo.name = "GeoMissileHalo"
		var hsm := SphereMesh.new(); hsm.radius = 1.85; hsm.height = 3.70; hsm.radial_segments = 24; hsm.rings = 12
		halo.mesh = hsm
		halo.material_override = _geo_rocket_halo_mat
		halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		tip.add_child(halo)

	var entry := {
		"p0": p0, "c1": c1, "c2": c2, "p1": p1,
		"u": clampf(init_u, 0.0, 0.92), "dur": maxf(1.2, dur),
		"ribbon": ribbon, "im": im, "tip": tip,
	}
	_geo_live_missiles.append(entry)
	_redraw_geo_missile(entry)

func _redraw_geo_missile(m: Dictionary) -> void:
	var im: ImmediateMesh = m["im"]
	var u_head: float = float(m["u"])
	var u_tail: float = maxf(0.0, u_head - 0.56)
	var p0: Vector3 = m["p0"]; var c1: Vector3 = m["c1"]; var c2: Vector3 = m["c2"]; var p1: Vector3 = m["p1"]
	var segs := 16
	im.clear_surfaces()
	if u_head - u_tail > 0.02:
		var pts: Array[Vector3] = []
		for i in range(segs + 1):
			var ft := lerpf(u_tail, u_head, float(i) / float(segs))
			pts.append(_geo_bezier(p0, c1, c2, p1, ft))
		im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for i in range(pts.size()):
			var frac: float = float(i) / float(segs)
			var w: float = lerpf(2.0, 0.38, frac)
			var dir: Vector3 = (pts[mini(i + 1, pts.size() - 1)] - pts[maxi(i - 1, 0)]).normalized()
			var side: Vector3 = dir.cross(Vector3.UP)
			if side.length_squared() < 0.01:
				side = Vector3.RIGHT
			side = side.normalized() * w
			im.surface_set_uv(Vector2(0.0, frac)); im.surface_add_vertex(pts[i] - side)
			im.surface_set_uv(Vector2(1.0, frac)); im.surface_add_vertex(pts[i] + side)
		im.surface_end()
		im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for i in range(pts.size()):
			var frac: float = float(i) / float(segs)
			var w: float = lerpf(1.85, 0.35, frac)
			var up_v: Vector3 = Vector3.UP * w
			im.surface_set_uv(Vector2(0.0, frac)); im.surface_add_vertex(pts[i] - up_v)
			im.surface_set_uv(Vector2(1.0, frac)); im.surface_add_vertex(pts[i] + up_v)
		im.surface_end()
	var tip: MeshInstance3D = m["tip"]
	if is_instance_valid(tip):
		tip.position = _geo_bezier(p0, c1, c2, p1, u_head)

func _spawn_geonosis_impact_wave() -> void:
	if _geo_dust_wave != null or _surface_root == null:
		return
	var impact_p := Vector3(_geo_core_origin.x, _sample_geonosis_canyon_y(_geo_core_origin.x, _geo_core_origin.z) + 4.0, _geo_core_origin.z)
	var sh := Shader.new()
	sh.code = GEO_DUST_WAVE_SHADER
	_geo_dust_mat = ShaderMaterial.new()
	_geo_dust_mat.shader = sh
	_geo_dust_mat.set_shader_parameter("progress", 0.22)
	var pm := PlaneMesh.new()
	pm.size = Vector2(2.0, 2.0)
	_geo_dust_wave = MeshInstance3D.new()
	_geo_dust_wave.name = "GeonosisCoreDustWave"
	_geo_dust_wave.mesh = pm
	_geo_dust_wave.material_override = _geo_dust_mat
	_geo_dust_wave.position = impact_p + Vector3(0.0, 12.0, 0.0)
	_geo_dust_wave.scale = Vector3(140.0, 1.0, 140.0)
	_geo_dust_wave.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_surface_root.add_child(_geo_dust_wave)

	var crater_plumes: Array = []
	for ci in range(4):
		var ca := float(ci) * TAU * 0.25 + 0.35
		crater_plumes.append(impact_p + Vector3(cos(ca) * 145.0, 10.0, sin(ca) * 145.0))
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		crater_plumes, [520.0, 560.0, 490.0, 540.0], [66.0, 74.0, 62.0, 70.0],
		Color(0.22, 0.14, 0.10), Color(1.0, 0.56, 0.16), Vector3(0.88, 0.0, 0.46), 515
	))
	for ri in range(10):
		var ra := float(ri) * TAU / 10.0
		var ep := impact_p + Vector3(cos(ra) * 165.0, 28.0 + float(ri % 3) * 32.0, sin(ra) * 165.0)
		_vfx.spawn_explosion(ep, 6.2 + float(ri % 3) * 1.4, Color(1.0, 0.52, 0.14), true)
	FlightAudio.play_sfx("exp_capital", 0.0)
	if _lens_fx != null:
		_lens_fx.trigger_flare(Color(1.0, 0.62, 0.22), 0.92, Vector2(0.54, 0.52), 1.1)

func trigger_geonosis_core_crash(start_t: float = 0.0) -> void:
	_geo_core_crash_t = maxf(0.0, start_t)
	if _geo_core_target != null and is_instance_valid(_geo_core_target) and _geo_core_target.alive:
		_geo_core_target.alive = false
		_geo_core_target.hp = 0.0
		_geo_core_target.visible = false
	if _hud != null:
		_hud.show_notice("CORE SHIP DESTABILIZED - STAND BACK!", Color(1.0, 0.58, 0.18), 5.0)
	_apply_geonosis_core_pose()

func _apply_geonosis_core_pose(dt: float = 0.0) -> void:
	if _geo_core_ship == null or not is_instance_valid(_geo_core_ship):
		return
	var ct := _geo_core_crash_t
	var rot_d := Vector3(0.0, -22.0, 0.0)
	var pos := _geo_core_origin
	if ct >= 0.0:
		var u := clampf(ct / 5.2, 0.0, 1.0)
		var drop := pow(u, 1.85)
		rot_d = Vector3(lerpf(0.0, 26.0, u), lerpf(-22.0, -34.0, u), lerpf(0.0, -34.0, u))
		var crash_floor_y := _geo_core_origin.y - 95.0
		pos.y = lerpf(_geo_core_origin.y, crash_floor_y, drop)
		pos.x += sin(ct * 1.4) * 8.0 * (1.0 - u)
		if ct >= 5.2:
			if not _geo_core_impacted:
				_geo_core_impacted = true
				_spawn_geonosis_impact_wave()
			var wave_u := clampf((ct - 5.2) / 4.2, 0.0, 1.0)
			if _geo_dust_wave != null and is_instance_valid(_geo_dust_wave):
				var rad := lerpf(75.0, 920.0, pow(wave_u, 0.62))
				_geo_dust_wave.scale = Vector3(rad, 1.0, rad)
				if _geo_dust_mat != null:
					_geo_dust_mat.set_shader_parameter("progress", clampf(wave_u, 0.08, 0.96))
	_geo_core_ship.position = pos
	_geo_core_ship.rotation_degrees = rot_d

	var show_beams := (ct < 2.2)
	var core_rot_b := Basis.from_euler(Vector3(deg_to_rad(rot_d.x), deg_to_rad(rot_d.y + 22.0), deg_to_rad(rot_d.z)))
	for bd in _geo_spha_beams:
		var bc: MeshInstance3D = bd["core"]
		var bs: MeshInstance3D = bd["sheath"]
		var fc: MeshInstance3D = bd["flare_c"]
		var fh: MeshInstance3D = bd["flare_h"]
		var stgt: Node3D = bd.get("spha_target", null) as Node3D
		var spha_alive: bool = (stgt == null) or (is_instance_valid(stgt) and bool(stgt.get("alive")))
		var b_vis: bool = show_beams and spha_alive
		bc.visible = b_vis
		bs.visible = b_vis
		fc.visible = b_vis
		fh.visible = b_vis
		if b_vis:
			var p0: Vector3 = bd["p0"]
			var p1: Vector3 = pos + (core_rot_b * (bd["off"] as Vector3))
			var blen := p0.distance_to(p1)
			_orient_cylinder_between(bc, p0, p1)
			bc.scale = Vector3(1.0, blen, 1.0)
			_orient_cylinder_between(bs, p0, p1)
			bs.scale = Vector3(1.0, blen, 1.0)
			fc.global_position = p1
			fh.global_position = p1
	if dt > 0.0:
		for apd in _geo_ataps:
			var atgt: Node3D = apd.get("target", null) as Node3D
			if atgt != null and (not is_instance_valid(atgt) or not bool(atgt.get("alive"))):
				continue
			var acd: float = float(apd["cd"]) - dt
			if acd <= 0.0:
				apd["cd"] = randf_range(2.2, 3.6)
				if _vfx != null and not SquadronState.explorer_mode:
					var m_ap: Vector3 = apd["muzzle"] as Vector3
					var aim_ap: Vector3 = pos + Vector3(randf_range(-110.0, 110.0), randf_range(-115.0, -45.0), randf_range(-90.0, 90.0))
					var dir_ap: Vector3 = (aim_ap - m_ap).normalized()
					_vfx.fire_bolt(m_ap, dir_ap, 780.0, Color(0.24, 0.84, 1.0), 1.35, 0.85, "alliance", 14.0, false)
			else:
				apd["cd"] = acd

func _apply_geonosis_sandstorm_state(intensity: float, alt_factor: float = 1.0) -> void:
	var k: float = clampf(intensity, 0.0, 1.0)
	var af: float = clampf(alt_factor, 0.0, 1.0)
	if _geo_sandstorm_mat != null and is_instance_valid(_geo_sandstorm_mat):
		_geo_sandstorm_mat.set_shader_parameter("opacity", lerpf(0.62, 0.90, k))
		_geo_sandstorm_mat.set_shader_parameter("density_mult", lerpf(0.0026, 0.0044, k))
		_geo_sandstorm_mat.set_shader_parameter("coverage", lerpf(0.58, 0.78, k))
		_geo_sandstorm_mat.set_shader_parameter("wind_speed", lerpf(42.0, 68.0, k))
	if _vol_cloud_deck != null and is_instance_valid(_vol_cloud_deck) and _vol_cloud_deck.get_script() == _SkyVolumes:
		_vol_cloud_deck.set("dust_gain", lerpf(0.6, 1.3, k))
	if _atmo_transition != null and is_instance_valid(_atmo_transition):
		_atmo_transition.set_weather_fog_override(
			k * af,
			lerpf(1.15, 0.68, k),
			lerpf(1.12, 0.62, k),
			lerpf(-0.04, 0.16, k),
			lerpf(0.85, 1.55, k),
			lerpf(0.75, 1.65, k)
		)
	if _weather_gpu != null and is_instance_valid(_weather_gpu):
		_weather_gpu.amount_ratio = clampf(k * af, 0.0, 1.0)
	if _weather_gpu_aux != null and is_instance_valid(_weather_gpu_aux):
		_weather_gpu_aux.amount_ratio = clampf(k * af * af, 0.0, 1.0)
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and _realworld_terrain.has_method("get_material"):
		var rw_m: ShaderMaterial = _realworld_terrain.call("get_material") as ShaderMaterial
		if rw_m != null:
			rw_m.set_shader_parameter("haze_start", lerpf(920.0, 460.0, k * af))
			rw_m.set_shader_parameter("haze_end", lerpf(6200.0, 3600.0, k * af))
			rw_m.set_shader_parameter("haze_strength", lerpf(0.48, 0.68, k * af))
	if _lens_fx != null and is_instance_valid(_lens_fx) and _lens_fx.has_method("set_sandstorm_intensity"):
		_lens_fx.set_sandstorm_intensity(clampf(k * af * 0.72, 0.0, 0.78), Color(0.94, 0.62, 0.36))

func _update_geonosis_battle(delta: float) -> void:
	if _paused or _round_over:
		FlightAudio.update_sandstorm_ambience(0.0, false)
		return
	var dt := minf(delta, 0.05)
	_geo_battle_t += dt
	_geo_laser_t += dt
	_geo_storm_t += dt
	# Dynamic Battlefront II (2017) Geonosis rolling haboob surge cycle (breathes cleanly between 0.42 lull & 0.86 surge)
	var gust_wave: float = 0.5 + 0.5 * cos(_geo_storm_t * 0.14)
	var sub_gust: float = 0.5 + 0.5 * sin(_geo_storm_t * 0.41 + 0.8)
	_geo_storm_intensity = clampf(0.42 + gust_wave * 0.34 + sub_gust * 0.10, 0.42, 0.86)
	var alt_k: float = 1.0
	var in_ck: bool = false
	if _player != null and is_instance_valid(_player):
		alt_k = clampf(1.0 - (_player.global_position.y - 60.0) / 520.0, 0.0, 1.0)
		in_ck = (int(_player.cam_mode) == 2)
	_apply_geonosis_sandstorm_state(_geo_storm_intensity, alt_k)
	FlightAudio.update_sandstorm_ambience(clampf(_geo_storm_intensity * alt_k, 0.0, 1.0), in_ck)

	# 0. Smoothly animate collapsing destroyed Hardcell Transports
	var hci_c := _geo_hc_collapses.size() - 1
	while hci_c >= 0:
		var hc_d: Dictionary = _geo_hc_collapses[hci_c]
		var hc_n: Node3D = hc_d.get("node", null) as Node3D
		if hc_n == null or not is_instance_valid(hc_n):
			_geo_hc_collapses.remove_at(hci_c)
			hci_c -= 1
			continue
		var ct_h: float = float(hc_d["t"]) + dt
		hc_d["t"] = ct_h
		var dur_h: float = maxf(0.5, float(hc_d.get("dur", 2.8)))
		var u_h: float = clampf(ct_h / dur_h, 0.0, 1.0)
		var ease_h: float = u_h * u_h * (3.0 - 2.0 * u_h)
		var bpos_h: Vector3 = hc_d["base_pos"] as Vector3
		var brot_h: Vector3 = hc_d["base_rot"] as Vector3
		hc_n.position = bpos_h - Vector3(0.0, 26.0 * ease_h, 0.0)
		hc_n.rotation_degrees = brot_h + Vector3(4.5 * ease_h, 0.0, float(hc_d.get("tilt_z", 16.0)) * ease_h)
		if u_h >= 1.0:
			_geo_hc_collapses.remove_at(hci_c)
		hci_c -= 1

	# 1. Pulse SPHA-T artillery beams & chip Core Ship Stabilizer HP down to a 25% breach floor
	var p_w: float = 0.88 + 0.12 * sin(_geo_laser_t * 5.2)
	if not _geo_spha_mats.is_empty():
		_geo_spha_mats[0].set_shader_parameter("intensity", 3.4 * p_w)
		if _geo_spha_mats.size() > 1:
			_geo_spha_mats[1].set_shader_parameter("intensity", 1.4 * p_w)
	var alive_spha: int = 0
	for stgt_n in _geo_spha_targets:
		if stgt_n != null and is_instance_valid(stgt_n) and bool(stgt_n.get("alive")):
			alive_spha += 1
	var explorer_hold: bool = SquadronState.explorer_mode and not _engaged
	if not explorer_hold and alive_spha > 0 and _geo_core_crash_t < 0.0 and _geo_core_target != null and is_instance_valid(_geo_core_target) and _geo_core_target.alive:
		var floor_hp: float = _geo_core_target.max_hp * 0.25
		if _geo_core_target.hp > floor_hp:
			var chip: float = minf(_geo_core_target.hp - floor_hp, 5.2 * (float(alive_spha) / 4.0) * dt)
			if chip > 0.0:
				_geo_core_target.apply_hit(chip, false)
		elif not _geo_spha_breach_announced:
			_geo_spha_breach_announced = true
			if _hud != null:
				_hud.show_notice("SPHA-T BEAMS BREACHED CORE ARMOR - FINISH THE STABILIZER!", Color(0.36, 0.92, 1.0), 4.2)
	if _geo_core_crash_t >= 0.0:
		_geo_core_crash_t += dt
		if _geo_core_crash_t < 6.0 and fmod(_geo_core_crash_t, 0.34) < dt and _geo_core_ship != null:
			var ep := _geo_core_ship.position + Vector3(randf_range(-175.0, 175.0), randf_range(-90.0, 60.0), randf_range(95.0, 195.0))
			_vfx.spawn_explosion(ep, 6.4, Color(1.0, 0.56, 0.14), true)
	_apply_geonosis_core_pose(dt)

	# 2. Dynamically swooping destructible LAAT/i Gunships with wingtip-mounted emerald beams, damage smoke & fiery crash!
	for ld in _geo_laats:
		var ln: Node3D = ld["node"]
		if not is_instance_valid(ln):
			continue
		if not bool(ld.get("alive", true)):
			if bool(ld.get("crashing", false)):
				var ct: float = float(ld.get("crash_t", 0.0)) + dt
				ld["crash_t"] = ct
				var cvel: Vector3 = (ld.get("crash_vel", Vector3(0.0, -24.0, 0.0)) as Vector3) + Vector3(0.0, -34.0, 0.0) * dt
				ld["crash_vel"] = cvel
				var cspin: Vector3 = ld.get("crash_spin", Vector3(0.8, 0.5, 2.8)) as Vector3
				ln.position += cvel * dt
				ln.rotation += cspin * dt
				var scd: float = float(ld.get("smoke_cd", 0.0)) - dt
				if scd <= 0.0 and _vfx != null:
					scd = 0.09
					_vfx.spawn_explosion(ln.global_position, 1.55, Color(1.0, 0.42, 0.10), false)
				ld["smoke_cd"] = scd
				var floor_c: float = _sample_geonosis_canyon_y(ln.position.x, ln.position.z) + 3.2
				if ln.position.y <= floor_c or ct >= 5.5:
					ln.position.y = floor_c
					ld["crashing"] = false
					if _vfx != null:
						_vfx.spawn_explosion(ln.global_position, 5.6, Color(1.0, 0.50, 0.12), true)
					FlightAudio.play_explosion(false, ln.global_position, 1.0)
					ln.visible = false
			continue
		var ph := float(ld["phase"]) + _geo_battle_t * float(ld["speed"])
		var lc: Vector3 = ld["center"]
		var rx := float(ld["rx"]); var rz := float(ld["rz"]); var ry := float(ld["ry"])
		var p_now := lc + Vector3(cos(ph) * rx, sin(ph * 2.0) * ry, sin(ph) * rz)
		var g_under := _sample_geonosis_canyon_y(p_now.x, p_now.z)
		p_now.y = maxf(p_now.y, g_under + 42.0)
		var ph_n := ph + 0.08 * signf(float(ld["speed"]))
		var p_nxt := lc + Vector3(cos(ph_n) * rx, sin(ph_n * 2.0) * ry, sin(ph_n) * rz)
		p_nxt.y = maxf(p_nxt.y, _sample_geonosis_canyon_y(p_nxt.x, p_nxt.z) + 42.0)
		ln.look_at_from_position(p_now, p_nxt, Vector3.UP)
		ln.rotate_object_local(Vector3.BACK, -0.32 * signf(float(ld["speed"])))
		# Trailing fiery damage puffs when LAAT hull falls below 55% HP
		var lt_ref: Node3D = ld.get("target_node", null) as Node3D
		if lt_ref != null and is_instance_valid(lt_ref) and float(lt_ref.get("hp")) < float(lt_ref.get("max_hp")) * 0.55:
			var d_scd: float = float(ld.get("smoke_cd", 0.0)) - dt
			if d_scd <= 0.0 and _vfx != null:
				d_scd = 0.18
				_vfx.spawn_explosion(ln.global_position + ln.global_transform.basis.z * 5.0, 0.72, Color(1.0, 0.46, 0.14), false)
			ld["smoke_cd"] = d_scd
		var tgt_base: Vector3 = ld["target"] as Vector3
		var tx_l: float = tgt_base.x + sin(_geo_battle_t * 1.1 + ph) * 28.0
		var tz_l: float = tgt_base.z + cos(_geo_battle_t * 0.9 + ph) * 22.0
		var tgt := Vector3(tx_l, _sample_geonosis_canyon_y(tx_l, tz_l) + 3.0, tz_l)
		var laat_fwd := -ln.global_transform.basis.z
		var to_tgt_n := (tgt - p_now).normalized()
		var fire_beams: bool = (laat_fwd.dot(to_tgt_n) > 0.22) and (fmod(_geo_battle_t + absf(ph), 3.0) < 1.8)
		var beams: Array = ld["beams"]
		for bi in range(beams.size()):
			var lb: MeshInstance3D = beams[bi]
			lb.visible = fire_beams
			if fire_beams:
				var side_x := -8.97 if bi == 0 else 8.97
				var bp0 := p_now + ln.global_transform.basis.x * side_x + ln.global_transform.basis.y * (-1.5) + ln.global_transform.basis.z * 2.4
				var tgt_end := tgt + Vector3(side_x * 0.65, 0.0, 0.0)
				_orient_cylinder_between(lb, bp0, tgt_end)
				lb.scale = Vector3(1.0, bp0.distance_to(tgt_end), 1.0)
		ld["missile_cd"] = float(ld["missile_cd"]) - dt
		if float(ld["missile_cd"]) <= 0.0:
			ld["missile_cd"] = randf_range(2.6, 4.2)
			var mid_c1 := p_now.lerp(tgt, 0.35) + Vector3(randf_range(-48.0, 48.0), 28.0, randf_range(-26.0, 26.0))
			var mid_c2 := p_now.lerp(tgt, 0.72) + Vector3(randf_range(-34.0, 34.0), -14.0, randf_range(-26.0, 26.0))
			_spawn_geo_missile(p_now + Vector3(0.0, -2.6, 0.0), mid_c1, mid_c2, tgt, 0.0, 2.4)

	# 3. Rolling / charging Hailfire Droids with live slanted spoked wheel rotation, true DEM normal & south-aimed rockets
	var live_attes_hf: Array[Node3D] = []
	for gw_hf in _geo_walkers:
		if is_instance_valid(gw_hf) and bool(gw_hf.get("alive")) and str(gw_hf.get("faction")) == "alliance":
			live_attes_hf.append(gw_hf)
	for hd in _geo_hailfires:
		if not bool(hd.get("alive", true)):
			continue
		var hn: Node3D = hd["node"]
		if not is_instance_valid(hn):
			continue
		var bp: Vector3 = hd["base_pos"]
		var dv: Vector3 = hd["dir"]
		var hspd: float = float(hd["speed"])
		var hamp: float = float(hd["amp"])
		var ph := _geo_battle_t * hspd + float(hd["phase"])
		var inst_vel: float = cos(ph) * hamp * hspd
		var wheel_r: float = float(hd.get("wheel_r", 6.2))
		var w_ang: float = float(hd.get("wheel_angle", 0.0)) + (inst_vel / maxf(1.5, wheel_r)) * dt
		hd["wheel_angle"] = w_ang
		var l_spin: Node3D = hd.get("left_spin", null) as Node3D
		var r_spin: Node3D = hd.get("right_spin", null) as Node3D
		if l_spin != null and is_instance_valid(l_spin):
			l_spin.rotation.x = w_ang
		if r_spin != null and is_instance_valid(r_spin):
			r_spin.rotation.x = w_ang
		var ch_n: Node3D = hd.get("chassis", null) as Node3D
		var moving_fac := clampf(absf(inst_vel) / 4.0, 0.0, 1.0)
		if ch_n != null and is_instance_valid(ch_n):
			ch_n.position.y = sin(w_ang * 2.0) * 0.028 * moving_fac
			ch_n.rotation = Vector3(sin(w_ang * 0.7) * 0.014 * moving_fac, 0.0, sin(w_ang * 0.5) * 0.010 * moving_fac)
		var rk_n: Node3D = hd.get("rack", null) as Node3D
		if rk_n != null and is_instance_valid(rk_n):
			rk_n.rotation.x = -0.18 + sin(ph * 1.4) * 0.08
		var raw_p := bp + dv * (sin(ph) * hamp)
		var hf_gy := _sample_geonosis_canyon_y(raw_p.x, raw_p.z)
		var hf_yoff := float(hd.get("y_off", 7.2))
		hn.position = Vector3(raw_p.x, hf_gy + hf_yoff + absf(sin(ph * 6.0)) * 0.32 * moving_fac, raw_p.z)
		# True 4-point DEM terrain normal alignment (fixes inverted pitch at yaw ~162 deg!)
		var d_hf: float = 6.0
		var hf_hl := _sample_geonosis_canyon_y(raw_p.x - d_hf, raw_p.z)
		var hf_hr := _sample_geonosis_canyon_y(raw_p.x + d_hf, raw_p.z)
		var hf_hb := _sample_geonosis_canyon_y(raw_p.x, raw_p.z - d_hf)
		var hf_hf := _sample_geonosis_canyon_y(raw_p.x, raw_p.z + d_hf)
		var hf_n := Vector3(hf_hl - hf_hr, 2.0 * d_hf, hf_hb - hf_hf).normalized()
		var hf_up := Vector3.UP.lerp(hf_n, 0.75).normalized()
		var hf_r := hf_up.cross(dv).normalized()
		var hf_f := hf_r.cross(hf_up).normalized()
		hn.basis = Basis(hf_r, hf_up, hf_f)
		hd["missile_cd"] = float(hd["missile_cd"]) - dt
		if float(hd["missile_cd"]) <= 0.0:
			hd["missile_cd"] = randf_range(2.2, 3.8)
			var mp0 := hn.position + Vector3(0.0, 5.5, 0.0)
			var tx_hf: float = raw_p.x + randf_range(-110.0, 110.0)
			var tz_hf: float = raw_p.z + randf_range(160.0, 320.0)
			if not live_attes_hf.is_empty():
				var at_pick: Node3D = live_attes_hf[randi() % live_attes_hf.size()]
				tx_hf = at_pick.global_position.x + randf_range(-32.0, 32.0)
				tz_hf = at_pick.global_position.z + randf_range(-32.0, 32.0)
			var mp1 := Vector3(tx_hf, _sample_geonosis_canyon_y(tx_hf, tz_hf) + 3.0, tz_hf)
			var mc1 := mp0.lerp(mp1, 0.34) + Vector3(randf_range(-52.0, 52.0), randf_range(58.0, 88.0), 0.0)
			var mc2 := mp0.lerp(mp1, 0.72) + Vector3(randf_range(-36.0, 36.0), randf_range(28.0, 48.0), 0.0)
			_spawn_geo_missile(mp0, mc1, mc2, mp1, 0.0, 2.8)

	# 4. Patrolling 4-legged walking Vulture Droids dynamically grounded on DEM Trippa Flats
	for vd in _geo_vultures:
		var vn: Node3D = vd["root"]
		var va: VultureAnimator = vd["anim"]
		var ph := float(vd["phase"])
		if va != null and va.is_valid():
			va.apply_pose(1.0, _geo_battle_t + ph, 2.6)
		if is_instance_valid(vn):
			var bp: Vector3 = vd["base_pos"]
			var yr := float(vd["yaw_rad"])
			var step_off: float = sin((_geo_battle_t + ph) * 0.45) * 16.0
			var nx: float = bp.x + sin(yr) * step_off
			var nz: float = bp.z + cos(yr) * step_off
			var foot_off: float = float(vd.get("foot_off", 0.0))
			vn.position = Vector3(nx, _sample_geonosis_canyon_y(nx, nz) + foot_off, nz)

	# 5. Advance live flying missiles along cubic Bezier arcs
	var mi := _geo_live_missiles.size() - 1
	while mi >= 0:
		var m: Dictionary = _geo_live_missiles[mi]
		m["u"] = float(m["u"]) + dt / float(m["dur"])
		if float(m["u"]) >= 1.0:
			var end_p: Vector3 = m["p1"]
			if _vfx != null:
				_vfx.spawn_explosion(end_p, randf_range(3.2, 4.6), Color(1.0, 0.56, 0.16))
			(m["ribbon"] as Node).queue_free()
			(m["tip"] as Node).queue_free()
			_geo_live_missiles.remove_at(mi)
		else:
			_redraw_geo_missile(m)
		mi -= 1

	# 6. Recurring DEM-grounded distant battlefield artillery impacts (real walkers fire their own aimed weapons!)
	_geo_expl_cd -= dt
	if _geo_expl_cd <= 0.0:
		_geo_expl_cd = randf_range(0.85, 1.55)
		var rx := randf_range(-280.0, 280.0)
		if absf(rx) < 65.0:
			rx += 95.0 if randf() > 0.5 else -95.0
		var rz := randf_range(-560.0, -80.0)
		var ry := _sample_geonosis_canyon_y(rx, rz) + 2.5
		_vfx.spawn_explosion(Vector3(rx, ry, rz), randf_range(3.2, 4.8), Color(1.0, 0.52, 0.14))

func _update_spatial_bot_audio(delta: float) -> void:
	_spatial_audio_t += delta
	if _spatial_audio_t < 0.25:
		return
	_spatial_audio_t = 0.0
	var cam: Camera3D = _player.get_active_camera() if (_player != null and is_instance_valid(_player)) else (get_viewport().get_camera_3d() if get_viewport() != null else null)
	if cam == null or not is_instance_valid(cam):
		for b in _all_bots:
			if is_instance_valid(b):
				b.set_spatial_engine_active(false)
		return
	var cam_pos: Vector3 = cam.global_position
	var max_d2: float = 380.0 * 380.0
	var candidates: Array[Dictionary] = []
	for b in _all_bots:
		if not is_instance_valid(b):
			continue
		if not b.alive or b.is_hyperspace_exiting:
			b.set_spatial_engine_active(false)
			continue
		var d2: float = cam_pos.distance_squared_to(b.global_position)
		if d2 <= max_d2:
			candidates.append({"bot": b, "chasing": b.is_chasing_player(), "d2": d2})
		else:
			b.set_spatial_engine_active(false)
	candidates.sort_custom(func(a: Dictionary, c: Dictionary) -> bool:
		var ac: bool = bool(a["chasing"])
		var cc: bool = bool(c["chasing"])
		if ac != cc:
			return ac
		return float(a["d2"]) < float(c["d2"])
	)
	for i in range(candidates.size()):
		var bot_u: AiSquadronShip = candidates[i]["bot"] as AiSquadronShip
		bot_u.set_spatial_engine_active(i < 4)

func _process(delta: float) -> void:
	if _hs_prestage_held:
		if not _hs_prestage_frozen:
			if not _pending_col_jobs.is_empty():
				CollisionBaker.process_bake_jobs(_pending_col_jobs, 28000)
			if not _pending_bot_spawns.is_empty():
				var spawned_ps: int = 0
				while spawned_ps < 4 and not _pending_bot_spawns.is_empty():
					var bspec_ps: Dictionary = _pending_bot_spawns.pop_front()
					_spawn_single_bot(str(bspec_ps["fac"]), int(bspec_ps["slot"]))
					spawned_ps += 1
				if _pending_bot_spawns.is_empty():
					var pfac_ps: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
					for b_ps in _all_bots:
						if is_instance_valid(b_ps):
							b_ps.set_enemy_pool(_enemy_units if b_ps.faction == pfac_ps else _ally_units)
					if _player != null and is_instance_valid(_player):
						_player.set_enemy_targets(_enemy_units)
					if _player2 != null and is_instance_valid(_player2) and SquadronState.splitscreen_mode != "versus":
						_player2.set_enemy_targets(_enemy_units)
			if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("prepare_next_capital_prestage"):
				_hyperspace_arrival.call("prepare_next_capital_prestage")
			if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_world_ready"):
				_hyperspace_arrival.call("set_world_ready", is_prestage_world_ready())
		return
	if VRManager.vr_active and VRManager.ctrl_menu_pressed:
		SquadronState.go_to("res://scenes/main_menu.tscn")
		return
	# Drain deferred post-hyperspace collision baking & bot spawning BEFORE the starlines exit burst!
	var in_hs_tunnel: bool = _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("is_in_tunnel_warmup") and bool(_hyperspace_arrival.call("is_in_tunnel_warmup"))
	if not _pending_col_jobs.is_empty():
		CollisionBaker.process_bake_jobs(_pending_col_jobs, 28000 if in_hs_tunnel else 3500)
	if not _pending_bot_spawns.is_empty():
		var bot_limit: int = 4 if in_hs_tunnel else 2
		var spawned_now: int = 0
		while spawned_now < bot_limit and not _pending_bot_spawns.is_empty():
			var bspec: Dictionary = _pending_bot_spawns.pop_front()
			_spawn_single_bot(str(bspec["fac"]), int(bspec["slot"]))
			spawned_now += 1
		if _pending_bot_spawns.is_empty():
			var pfac_sync: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
			for b_sync in _all_bots:
				if is_instance_valid(b_sync):
					b_sync.set_enemy_pool(_enemy_units if b_sync.faction == pfac_sync else _ally_units)
			if _player != null and is_instance_valid(_player):
				_player.set_enemy_targets(_enemy_units)
			if _player2 != null and is_instance_valid(_player2):
				var is_vs_sync: bool = (SquadronState.splitscreen_mode == "versus")
				if not is_vs_sync:
					_player2.set_enemy_targets(_enemy_units)
	if _hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and _hyperspace_arrival.has_method("set_world_ready"):
		_hyperspace_arrival.call("set_world_ready", _pending_col_jobs.is_empty() and _pending_bot_spawns.is_empty())
	if not _level_music_started and not in_hs_tunnel:
		_start_level_music(1.15)
	_update_mobile_drs(delta)
	_update_spatial_bot_audio(delta)
	if _bf2_comp_fx != null and _bf2_comp_fx.has_method("update_frame_params"):
		var cam_bf2: Camera3D = _player.get_active_camera() if (_player != null and is_instance_valid(_player)) else (get_viewport().get_camera_3d() if get_viewport() != null else null)
		if cam_bf2 != null and is_instance_valid(cam_bf2):
			var sun_w: Vector3 = _key_sun.global_transform.basis.z.normalized() if (_key_sun != null and is_instance_valid(_key_sun)) else Vector3(0.3, 0.7, 0.6).normalized()
			var cur_fwd: Vector3 = -cam_bf2.global_transform.basis.z
			var d_fwd: Vector3 = cur_fwd - _bf2_prev_cam_fwd
			_bf2_prev_cam_fwd = cur_fwd
			var inv_dt: float = 1.0 / maxf(delta, 0.004)
			var ang_xy := Vector2(clampf(d_fwd.dot(cam_bf2.global_transform.basis.x) * inv_dt, -2.5, 2.5), clampf(d_fwd.dot(cam_bf2.global_transform.basis.y) * inv_dt, -2.5, 2.5))
			var boost_bf2: float = 0.0
			var is_cock_bf2: bool = false
			if _player != null and is_instance_valid(_player):
				is_cock_bf2 = (_player.cam_mode == 2)
				var sp_cur: float = _player.speed
				var sp_max: float = maxf(1.0, _player.boost_speed)
				boost_bf2 = clampf(maxf(_player.boost_t, (sp_cur / sp_max - 0.72) * 1.45), 0.0, 1.0)
				if _player.has_method("is_wing_ripped") and bool(_player.call("is_wing_ripped")):
					boost_bf2 = maxf(boost_bf2, 0.35 + 0.48 * float(_player.call("get_wing_rip_fraction")))
			if _outro_director != null and is_instance_valid(_outro_director) and _outro_director.has_method("is_active") and bool(_outro_director.call("is_active")):
				boost_bf2 = 0.0
				ang_xy *= 0.25
			_bf2_comp_fx.call("update_frame_params", sun_w, cam_bf2, boost_bf2, ang_xy, is_cock_bf2)
	if _touch_controls != null and _player != null:
		var sup_t: bool = _paused or _round_over or (_hud != null and (_hud.is_cinematic_hud_hidden() or _hud.is_respawn_picker_open())) or (not _player.alive) or (_hyperspace_arrival != null and is_instance_valid(_hyperspace_arrival) and bool(_hyperspace_arrival.call("is_blocking_controls")))
		_touch_controls.set_suppressed(sup_t)
	var tid: String = str(_theater["id"])
	if _lens_fx != null and _player != null:
		var rain_t: float = 0.90 if (tid == "eadu") else (0.84 if (tid == "kamino") else (0.58 if tid == "exegol" else 0.0))
		var spray_t: float = 0.0
		if tid == "kamino" or tid == "mon_cala" or (tid == "narkina_5" and _player.global_position.y < -100.0) or (tid == "scarif" and _player.global_position.y < -120.0):
			var fl_y: float = -175.0 if (tid == "kamino" or tid == "mon_cala") else (-148.0 if tid == "narkina_5" else -171.0)
			if _water_lightning != null:
				fl_y += float(WATER_LIGHTNING_SCR.sample_wave_height(_player.global_position.x, _player.global_position.z, float(WATER_LIGHTNING_SCR.sim_time), tid == "kamino", tid == "narkina_5"))
			var spray_band: float = 58.0 if tid == "kamino" else (24.0 if tid == "narkina_5" else 36.0)
			spray_t = clampf(1.0 - (_player.global_position.y - fl_y) / spray_band, 0.0, 1.0)
		var lflash: float = 0.0
		if _kamino_flash != null and is_instance_valid(_kamino_flash):
			lflash = clampf(_kamino_flash.light_energy / 8.0, 0.0, 1.0)
		var cloud_d: float = CinemaFX.sample_active_cloud_density(_player.global_position)
		if _vol_cloud_deck != null and is_instance_valid(_vol_cloud_deck):
			if lflash > 0.02 and _kamino_flash != null and is_instance_valid(_kamino_flash):
				_vol_cloud_deck.call("set_lightning_flash", lflash, _kamino_flash.global_position)
			var vcam: Camera3D = _player.get_active_camera()
			var vcam_pos: Vector3 = vcam.global_position if (vcam != null and is_instance_valid(vcam)) else _player.global_position
			var atmo_b_live: float = clampf(float(_player.get("_atmo_blend_live")), 0.0, 1.0)
			var vcd_d: float = float(_vol_cloud_deck.call("update_deck", delta, vcam_pos, _player.global_position, atmo_b_live))
			cloud_d = maxf(cloud_d, vcd_d)
			if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and _realworld_terrain.has_method("set_cloud_wind_sync"):
				_realworld_terrain.call("set_cloud_wind_sync", _vol_cloud_deck.call("get_wind_offset"), float(_vol_cloud_deck.call("get_cover_scale")))
			if _vol_cloud_deck.has_method("is_broken") and bool(_vol_cloud_deck.call("is_broken")):
				_on_pc_settings_changed() # the graphics card refused them: back to the older clouds
		if _water_lightning != null and is_instance_valid(_water_lightning) and _water_lightning.has_method("set_ship_reflection_glint") and _player.alive:
			var wf_y: float = -175.0 if (tid == "kamino" or tid == "mon_cala") else (-148.0 if tid == "narkina_5" else -171.0)
			var alt_w: float = _player.global_position.y - wf_y
			var glint_k: float = clampf(1.0 - maxf(0.0, alt_w) / 170.0, 0.0, 1.0)
			if glint_k > 0.02:
				var ec_glint: Color = _player.get("_eng_base_col") as Color
				var g_int: float = (0.52 + (0.68 if _player.boost_t > 0.0 else 0.0)) * glint_k
				_water_lightning.call("set_ship_reflection_glint", 0, _player.global_position, ec_glint, g_int, 115.0)
			else:
				_water_lightning.call("set_ship_reflection_glint", 0, _player.global_position, Color.BLACK, 0.0, 10.0)
		_player.set_cloud_cover_density(cloud_d)
		_lens_fx.set_cloud_immersion(cloud_d, CinemaFX.get_active_cloud_tint(), CinemaFX.get_active_cloud_sun_col())
		if _lens_fx.has_method("set_ocean_spray"):
			_lens_fx.call("set_ocean_spray", spray_t)
		if tid != "geonosis":
			var weather_grit: float = 0.0
			if tid == "jakku" or tid == "tatooine":
				weather_grit = 0.28 * clampf(1.0 - (_player.global_position.y + 80.0) / 360.0, 0.18, 1.0)
			elif tid == "mandalore" or tid == "mustafar":
				weather_grit = 0.24
				if tid == "mustafar":
					var vol_n: Node = _surface_root.get_node_or_null("MustafarVolcanoFX") if _surface_root != null else null
					var erupt_k: float = float(vol_n.call("get_eruption_intensity")) if (vol_n != null and vol_n.has_method("get_eruption_intensity")) else 0.30
					if _lens_fx.has_method("set_ambient_ash_embers"):
						_lens_fx.call("set_ambient_ash_embers", 0.24 + 0.28 * erupt_k)
					if _lens_fx.has_method("set_ambient_heat_shimmer"):
						_lens_fx.call("set_ambient_heat_shimmer", 0.26 + 0.24 * erupt_k, Color(1.0, 0.42, 0.12))
			elif tid == "hoth" or tid == "starkiller_base":
				weather_grit = 0.22 * clampf(1.0 - (_player.global_position.y + 40.0) / 340.0, 0.15, 1.0)
			_lens_fx.set_sandstorm_intensity(weather_grit)
		_lens_fx.update_state(delta, rain_t, spray_t, _player.speed, int(_player.cam_mode) == 2, lflash, _player.boost_t > 0.0, float(_player.get("_last_yaw_cmd")), float(_player.get("_last_pitch_cmd")), float(_player.get("_last_roll_in")))
		if _player.has_method("set_cockpit_weather_state"):
			var frost_t: float = 0.0
			if tid == "hoth":
				frost_t = 0.62 * clampf(1.0 - (_player.global_position.y + 40.0) / 420.0, 0.35, 1.0)
			elif tid == "starkiller_base":
				frost_t = 0.56 * clampf(1.0 - (_player.global_position.y + 60.0) / 460.0, 0.32, 1.0)
			elif tid == "sinta_glacier":
				frost_t = 0.78 + 0.18 * clampf(1.0 - absf(_player.global_position.y - 30.0) / 140.0, 0.0, 1.0)
			var is_space_th: bool = not bool(_theater.get("has_atmosphere", false))
			if tid in ["death_star", "endor_executor", "hoth_asteroids", "fondor", "atollon", "coruscant", "yavin", "exegol", "the_maw"]:
				is_space_th = true
			var fg: Dictionary = _lens_fx.get_active_flare_glint() if _lens_fx.has_method("get_active_flare_glint") else {}
			var fg_col: Color = fg.get("color", Color(1.0, 0.24, 0.18)) as Color
			var fg_int: float = float(fg.get("intensity", 0.0))
			_player.call("set_cockpit_weather_state", maxf(rain_t, spray_t * 0.65), frost_t, lflash, is_space_th, fg_col, fg_int)
			if fg_int > 0.45 and rain_t > 0.25 and _player.has_method("trigger_cockpit_rain_steam"):
				_player.call("trigger_cockpit_rain_steam", 0.65)
	if tid == "scarif":
		_update_scarif_sequence(delta)
	elif tid == "coruscant":
		if _vfx != null and not _paused:
			_coruscant_battle_cd -= delta
			if _coruscant_battle_cd <= 0.0:
				_coruscant_battle_cd = randf_range(0.45, 0.98)
				var from_cis: bool = (randi() % 2 == 0)
				var bo := Vector3(randf_range(-1080.0, 1080.0), randf_range(40.0, 420.0), randf_range(-1680.0, -180.0))
				var bd := Vector3(0.84 if from_cis else -0.84, randf_range(-0.18, 0.22), randf_range(-0.34, 0.34)).normalized()
				var bc := Color(1.0, 0.18, 0.14) if from_cis else Color(0.24, 0.80, 1.0)
				_vfx.fire_bolt(bo, bd, 760.0, bc, 1.55, 1.08, "empire" if from_cis else "alliance", 0.0, false)
				if randf() < 0.22:
					_vfx.spawn_explosion(bo + bd * randf_range(160.0, 380.0), randf_range(2.8, 4.8), Color(1.0, 0.52, 0.14), false)
	elif tid == "death_star":
		if _vfx != null and not _paused and _player != null:
			_ds_flak_cd -= delta
			if _ds_flak_cd <= 0.0:
				_ds_flak_cd = randf_range(0.55, 1.15)
				var fz: float = clampf(_player.global_position.z - randf_range(160.0, 420.0), -2020.0, 260.0)
				var fp := Vector3(randf_range(-34.0, 34.0), randf_range(28.0, 118.0), fz)
				_vfx.spawn_explosion(fp, randf_range(1.8, 3.2), Color(1.0, 0.62, 0.22), false)
	elif tid == "hoth":
		if _hoth_battle != null and is_instance_valid(_hoth_battle):
			_hoth_battle.update_battle(delta, _paused or _round_over)
	elif tid == "mon_cala":
		if _calamari_battle != null and is_instance_valid(_calamari_battle):
			_calamari_battle.call("update_battle", delta, _paused or _round_over)
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(0.95, 1.85)
				var co := Vector3(-470.0 if (randi() % 2 == 0) else 520.0, -110.0, -320.0)
				var cd := (Vector3(randf_range(-180.0, 180.0), -30.0, -680.0) - co).normalized()
				_vfx.fire_bolt(co, cd, 700.0, Color(0.24, 0.88, 1.0), 1.45, 1.02, "alliance", 0.0, false)
	elif tid == "bespin_sunset" or tid == "bespin_day":
		if _bespin_evac_node != null and is_instance_valid(_bespin_evac_node) and not _paused:
			_bespin_evac_node.position += Vector3(-9.0, 14.0, 18.0) * delta
			if _bespin_evac_node.position.y > 760.0:
				_bespin_evac_node.position = Vector3(-115.0, 148.0, -460.0)
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(1.05, 2.05)
				var b_o := Vector3(randf_range(-520.0, 520.0), randf_range(80.0, 190.0), randf_range(-1080.0, -420.0))
				var b_d := Vector3(randf_range(-0.45, 0.45), randf_range(0.22, 0.65), randf_range(0.35, 0.85)).normalized()
				_vfx.fire_bolt(b_o, b_d, 680.0, Color(0.22, 1.0, 0.34), 1.40, 1.00, "empire", 0.0, false)
	elif tid == "endor_executor":
		_update_endor_superlaser(delta)
		if _vfx != null and not _paused:
			_endor_battle_cd -= delta
			if _endor_battle_cd <= 0.0:
				_endor_battle_cd = randf_range(0.55, 1.15)
				var from_imp: bool = (randi() % 2 == 0)
				var eo := Vector3(randf_range(-780.0, 820.0), randf_range(40.0, 320.0), randf_range(-1480.0, -240.0))
				var ed := Vector3(-0.78 if from_imp else 0.78, randf_range(-0.18, 0.24), randf_range(-0.35, 0.45)).normalized()
				_vfx.fire_bolt(eo, ed, 780.0, Color(0.22, 1.0, 0.34) if from_imp else Color(1.0, 0.24, 0.16), 1.60, 1.10, "empire" if from_imp else "alliance", 0.0, false)
	elif tid == "geonosis":
		_update_geonosis_battle(delta)
	elif tid == "narkina_5":
		if not _paused:
			_update_narkina_rescue_ships(delta)
			if _narkina_director != null and is_instance_valid(_narkina_director):
				var narkina_pct: int = int(roundf(float(_enemy_tickets) * 100.0 / float(MATCH_START_TICKETS)))
				_narkina_director.call("step", delta, _player, _all_bots, _narkina_rescue_ships, narkina_pct)
	elif tid == "cato_neimoidia":
		_update_cato_order66_sequence(delta)
	elif tid == "sinta_glacier":
		for sh_d in _sinta_ice_shards:
			var sn_i: Node3D = sh_d["node"] as Node3D
			var sp_i: Vector3 = sh_d["spin"] as Vector3
			if is_instance_valid(sn_i):
				sn_i.rotate_x(sp_i.x * delta)
				sn_i.rotate_y(sp_i.y * delta)
				sn_i.rotate_z(sp_i.z * delta)
		if _sinta_director != null and is_instance_valid(_sinta_director):
			_sinta_director.call("step", delta, _player, _all_bots, _enemy_units, _paused)
			if _player != null and is_instance_valid(_player):
				var tf_s: float = float(_sinta_director.call("get_tunnel_factor", _player.global_position))
				FlightAudio.set_cavern_reverb(tf_s)
				if _lens_fx != null and is_instance_valid(_lens_fx) and _lens_fx.has_method("set_tunnel_framing"):
					_lens_fx.call("set_tunnel_framing", tf_s)
				var want_hl: bool = tf_s > 0.28
				if want_hl != _sinta_tunnel_hl_active:
					_sinta_tunnel_hl_active = want_hl
					_player.set_headlights_enabled(want_hl, true)
	elif tid == "kamino" and _water_lightning != null:
		_kamino_squall_t += delta
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(1.05, 1.95)
				var ko := Vector3(randf_range(-520.0, 520.0), -18.0, -820.0)
				var kd := Vector3(randf_range(-0.38, 0.38), randf_range(0.55, 0.92), randf_range(-0.35, 0.42)).normalized()
				_vfx.fire_bolt(ko, kd, 680.0, Color(0.26, 0.84, 1.0), 1.40, 1.00, "alliance", 0.0, false)
	elif tid == "umbara" and not _umbara_searchlights.is_empty():
		_umbara_t += delta
		for sd in _umbara_searchlights:
			var pv: Node3D = sd["pivot"]
			var ph: float = float(sd["phase"])
			if is_instance_valid(pv):
				pv.rotation.y = sin(_umbara_t * 0.42 + ph) * 0.78
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(0.75, 1.55)
				var uo := Vector3(randf_range(-260.0, 260.0), -64.0, randf_range(-1150.0, -720.0))
				var ud := Vector3(randf_range(-0.42, 0.42), randf_range(0.52, 0.90), randf_range(-0.35, 0.55)).normalized()
				_vfx.fire_bolt(uo, ud, 660.0, Color(0.18, 1.0, 0.54) if (randi() % 2 == 0) else Color(0.22, 0.92, 1.0), 1.40, 0.98, "empire", 0.0, false)
	elif tid == "mandalore":
		if _mandalore_bombardment != null and is_instance_valid(_mandalore_bombardment):
			_mandalore_bombardment.update_bombardment(delta, _paused or _round_over)
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(1.00, 1.95)
				var mo := Vector3(randf_range(-420.0, 420.0), -110.0, randf_range(-1240.0, -520.0))
				var md := Vector3(randf_range(-0.35, 0.35), randf_range(0.68, 0.96), randf_range(-0.35, 0.45)).normalized()
				_vfx.fire_bolt(mo, md, 700.0, Color(0.26, 0.84, 1.0), 1.38, 0.96, "alliance", 0.0, false)
	elif tid == "tatooine":
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(1.15, 2.25)
				var to := Vector3(randf_range(-340.0, 340.0), _sample_tatooine_canyon_y(0.0, -240.0) + 28.0, randf_range(-560.0, 120.0))
				var td := Vector3(randf_range(-0.42, 0.42), randf_range(0.48, 0.88), randf_range(-0.45, 0.45)).normalized()
				_vfx.fire_bolt(to, td, 680.0, Color(0.22, 1.0, 0.34), 1.38, 0.98, "empire", 0.0, false)
	elif tid == "atollon":
		if _vfx != null and not _paused:
			_ambient_aa_cd -= delta
			if _ambient_aa_cd <= 0.0:
				_ambient_aa_cd = randf_range(0.75, 1.50)
				var from_e_at: bool = (randi() % 2 == 0)
				var ato := Vector3(randf_range(-480.0, 560.0), randf_range(90.0, 260.0), randf_range(-920.0, -260.0))
				var atd := Vector3(randf_range(-0.65, 0.65), randf_range(-0.18, 0.22), 0.72 if from_e_at else -0.72).normalized()
				_vfx.fire_bolt(ato, atd, 740.0, Color(0.22, 1.0, 0.34) if from_e_at else Color(1.0, 0.24, 0.16), 1.55, 1.05, "empire" if from_e_at else "alliance", 0.0, false)
	elif tid == "the_maw":
		if _maw_director != null and is_instance_valid(_maw_director) and not _paused:
			for pl_m in [_player, _player2]:
				if pl_m != null and is_instance_valid(pl_m) and pl_m.alive:
					var haz_m: Dictionary = _maw_director.call("apply_ship_gravity", pl_m, delta) as Dictionary
					var pull_f: float = float(haz_m.get("pull_frac", 0.0))
					if pl_m == _player and _lens_fx != null and _lens_fx.has_method("set_ambient_heat_shimmer"):
						_lens_fx.call("set_ambient_heat_shimmer", pull_f * 0.42, Color(1.0, 0.62, 0.22))
					if bool(haz_m.get("killed", false)):
						if _vfx != null:
							_vfx.spawn_explosion(pl_m.global_position, 4.4, Color(1.0, 0.72, 0.28))
						if pl_m == _player and _hud != null:
							_hud.show_notice("CONSUMED BY %s EVENT HORIZON!" % str(haz_m.get("closest_name", "SINGULARITY")), Color(1.0, 0.32, 0.16), 3.6)
						pl_m.take_damage(9999.0)
	elif tid == "jakku":
		_jakku_t += delta
		if _jakku_director != null and is_instance_valid(_jakku_director):
			_jakku_director.call("step", delta, _player, _paused)
		if _jakku_plunging_isd != null and is_instance_valid(_jakku_plunging_isd) and not _paused:
			_jakku_plunge_t = fmod(_jakku_plunge_t + delta, 55.0)
			var descent_u: float = clampf(_jakku_plunge_t / 46.0, 0.0, 1.0)
			_jakku_plunging_isd.position = _jakku_plunge_origin + Vector3(-260.0, -340.0, 320.0) * descent_u
			_jakku_plunging_isd.rotation_degrees = Vector3(34.0 + descent_u * 8.0, -32.0, -22.0 - descent_u * 6.0)
		for fl_d in _jakku_fire_lights:
			var jlt: OmniLight3D = fl_d["light"]
			if is_instance_valid(jlt):
				var jph: float = float(fl_d["phase"])
				var flick: float = 0.80 + 0.22 * sin(_jakku_t * 7.5 + jph) + 0.10 * sin(_jakku_t * 17.3 - jph * 1.4)
				jlt.light_energy = float(fl_d["base"]) * flick
		if not _jakku_aa_origins.is_empty() and _vfx != null and not _paused:
			_jakku_aa_cd -= delta
			if _jakku_aa_cd <= 0.0:
				_jakku_aa_cd = randf_range(0.60, 1.25)
				var ao: Vector3 = _jakku_aa_origins[randi() % _jakku_aa_origins.size()]
				var cross_x: float = randf_range(0.18, 0.56) if ao.x < 0.0 else randf_range(-0.56, -0.18)
				var ad: Vector3 = Vector3(cross_x, randf_range(0.72, 0.94), randf_range(-0.46, 0.22)).normalized()
				_vfx.fire_bolt(ao, ad, 640.0, Color(1.0, 0.34, 0.10), 1.45, 1.05, "empire", 0.0, false)
	elif tid == "starkiller_base":
		if not _starkiller_preview_locked and not _paused:
			_starkiller_drain_t = clampf(_starkiller_drain_t + delta / 220.0, 0.0, 1.0)
			_apply_starkiller_drain_state(_starkiller_drain_t)
			if _starkiller_drain_stage < 1 and _starkiller_drain_t >= 0.25:
				_starkiller_drain_stage = 1
				if _hud != null:
					_hud.show_notice("SOLAR DRAIN 25% - THERMAL OSCILLATOR CHARGING", Color(1.0, 0.72, 0.36), 4.0)
			elif _starkiller_drain_stage < 2 and _starkiller_drain_t >= 0.50:
				_starkiller_drain_stage = 2
				if _hud != null:
					_hud.show_notice("SOLAR DRAIN 50% - DUSK FALLING", Color(1.0, 0.52, 0.24), 4.2)
			elif _starkiller_drain_stage < 3 and _starkiller_drain_t >= 0.75:
				_starkiller_drain_stage = 3
				if _hud != null:
					_hud.show_notice("SOLAR DRAIN 75% - HEADLIGHTS ENGAGED", Color(1.0, 0.34, 0.18), 4.5)
			elif _starkiller_drain_stage < 4 and _starkiller_drain_t >= 0.95:
				_starkiller_drain_stage = 4
				if _hud != null:
					_hud.show_notice("STAR EXTINGUISHED - TOTAL DARKNESS", Color(1.0, 0.20, 0.14), 5.0)
	elif tid == "hoth_asteroids" or tid == "geonosis_rings":
		for ast in _tumbling_asteroids:
			var an: Node3D = ast["node"]
			var sp: Vector3 = ast["spin"]
			var rsp_t: float = float(ast.get("respawn_t", 0.0))
			if rsp_t > 0.0:
				rsp_t = maxf(0.0, rsp_t - delta)
				ast["respawn_t"] = rsp_t
				if rsp_t <= 0.0 and is_instance_valid(an):
					an.visible = true
					an.scale = Vector3.ONE
					var sc_resp := an.get_node_or_null("SolidCollider") as CollisionObject3D
					if sc_resp != null:
						sc_resp.collision_layer = 2
			elif is_instance_valid(an):
				an.rotate_x(sp.x * delta)
				an.rotate_y(sp.y * delta)
				an.rotate_z(sp.z * delta)
		# Live spinning fractured rock shards from shattered asteroids!
		for si in range(_ast_shatter_shards.size() - 1, -1, -1):
			var sh: Dictionary = _ast_shatter_shards[si]
			var sn: Node3D = sh["node"] as Node3D
			sh["life"] = float(sh["life"]) - delta
			if not is_instance_valid(sn) or float(sh["life"]) <= 0.0:
				if is_instance_valid(sn):
					sn.queue_free()
				_ast_shatter_shards.remove_at(si)
				continue
			sn.position += (sh["vel"] as Vector3) * delta
			var ssp: Vector3 = sh["spin"] as Vector3
			sn.rotate_x(ssp.x * delta)
			sn.rotate_y(ssp.y * delta)
			sn.rotate_z(ssp.z * delta)
			var fade_k: float = clampf(float(sh["life"]) / 0.8, 0.0, 1.0)
			sn.scale = (sh["base_scale"] as Vector3) * fade_k
		# Delayed ISD turbolaser impact -> real asteroid shattering!
		for pi in range(_ast_pending_impacts.size() - 1, -1, -1):
			var imp: Dictionary = _ast_pending_impacts[pi]
			imp["t"] = float(imp["t"]) - delta
			if float(imp["t"]) <= 0.0:
				var ast_d: Dictionary = imp["ast"] as Dictionary
				_shatter_asteroid_entry(ast_d)
				_ast_pending_impacts.remove_at(pi)
		if tid == "hoth_asteroids" and not _paused and _vfx != null and not _tumbling_asteroids.is_empty():
			_hoth_ast_shatter_cd -= delta
			if _hoth_ast_shatter_cd <= 0.0:
				_hoth_ast_shatter_cd = randf_range(2.6, 5.2)
				var pick_ast: Dictionary = _tumbling_asteroids[randi() % _tumbling_asteroids.size()]
				var an2: Node3D = pick_ast["node"] as Node3D
				if an2 != null and is_instance_valid(an2) and an2.visible and float(pick_ast.get("respawn_t", 0.0)) <= 0.0:
					var tgt_p := an2.global_position
					var isd_orig := Vector3(460.0, 260.0, -860.0) if (randi() % 2 == 0) else Vector3(-760.0, 310.0, -1180.0)
					var b_spd: float = 640.0
					var to_a := tgt_p - isd_orig
					var dist_a: float = maxf(60.0, to_a.length())
					var dir_a := to_a / dist_a
					var right_a := dir_a.cross(Vector3.UP).normalized()
					if right_a.length_squared() < 0.01:
						right_a = Vector3.RIGHT
					# Twin green Imperial turbolaser salvo with real travel-time delayed shatter!
					_vfx.fire_bolt(isd_orig - right_a * 14.0, dir_a, b_spd, Color(0.24, 1.0, 0.34), 1.60, 1.12, "empire", 0.0, false)
					_vfx.fire_bolt(isd_orig + right_a * 14.0, dir_a, b_spd, Color(0.24, 1.0, 0.34), 1.60, 1.12, "empire", 0.0, false)
					_ast_pending_impacts.append({"ast": pick_ast, "t": clampf(dist_a / b_spd, 0.15, 2.2)})
	if _ext_theater != null:
		_ext_theater.call("update_effects", delta, _vfx, _lens_fx, _player)
	if _vulture_perches != null and _player != null and not _paused:
		_vulture_perches.update(delta, _player.global_position, _engaged)

	if _water_lightning != null:
		var act_pls: Array = [_player]
		var hud_m: Dictionary = {_player: _hud}
		if _player2 != null:
			act_pls.append(_player2)
			hud_m[_player2] = _hud2
		_water_lightning.call("update_water_physics", delta, act_pls, _vfx, hud_m)
		if tid == "kamino":
			_water_lightning.call("update_kamino_lightning", delta, act_pls, hud_m)

	if _weather_gpu != null and _player != null:
		if tid == "geonosis":
			var p_fwd: Vector3 = -_player.global_transform.basis.z
			var wind_anchor: Vector3 = _player.global_position + p_fwd * 42.0 - Vector3(0.88, -0.06, 0.46) * 58.0 + Vector3(0.0, 12.0, 0.0)
			_weather_gpu.global_position = wind_anchor
			if _weather_gpu_aux != null and is_instance_valid(_weather_gpu_aux):
				_weather_gpu_aux.global_position = wind_anchor + Vector3(0.0, -4.0, 0.0)
		else:
			_weather_gpu.global_position = _player.global_position + Vector3(0.0, 22.0, 0.0)
			if _weather_gpu_aux != null and is_instance_valid(_weather_gpu_aux):
				_weather_gpu_aux.global_position = _player.global_position + Vector3(0.0, 6.0, 0.0)
			# Mist from the waves ends above the water (both oceans lie at -175 m)
			var spray: GPUParticles3D = _weather_gpu_aux if tid == "kamino" else (_weather_gpu if tid == "mon_cala" else null)
			if spray != null:
				spray.amount_ratio = 1.0 - smoothstep(50.0, 150.0, _player.global_position.y + 175.0)
			if tid == "narkina_5" or tid == "scarif" or tid == "kamino":
				var sky_vol_r: Node3D = CinemaFX.get_sky_volumes()
				if sky_vol_r != null and sky_vol_r.has_method("get_weather"):
					var w_vec_r: Variant = sky_vol_r.call("get_weather")
					if w_vec_r is Vector2:
						var rw_val: float = clampf((w_vec_r as Vector2).y, 0.0, 1.0)
						var below_deck: float = 1.0 - smoothstep(420.0, 760.0, _player.global_position.y)
						if tid == "kamino":
							_weather_gpu.amount_ratio = lerpf(0.72, 1.0, rw_val) * below_deck
						else:
							_weather_gpu.amount_ratio = smoothstep(0.03, 0.50, rw_val) * below_deck
	_update_physical_collisions(delta)
	if _engaged and not _paused and not _round_over:
		_update_wingman_attack_formation(delta)

	# Process bot respawn queue (keep 50% NPC hero cap & player hero uniqueness safe on respawn)
	var player_fac_rq: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	for bi in range(_bot_respawn_queue.size() - 1, -1, -1):
		var rq: Dictionary = _bot_respawn_queue[bi]
		rq["t"] = float(rq["t"]) - delta
		if float(rq["t"]) <= 0.0:
			var bu: AiSquadronShip = rq["unit"] as AiSquadronShip
			if is_instance_valid(bu) and _all_bots.has(bu) and not bu.is_hyperspace_exiting:
				var hero_conflict: bool = false
				if ShipCatalog.is_hero_ship(bu.ship_id):
					var occ: Dictionary = get_npc_occupied_heroes(bu.faction)
					var max_h: int = get_max_npc_heroes_for_faction(bu.faction)
					if occ.has(bu.ship_id) or occ.size() >= max_h:
						hero_conflict = true
					elif _scene_unique_heroes.has(bu.ship_id) and is_instance_valid(_scene_unique_heroes[bu.ship_id]):
						hero_conflict = true
					elif bu.faction == player_fac_rq and _player != null and is_instance_valid(_player) and _player.ship_id == bu.ship_id:
						hero_conflict = true
					elif _player2 != null and is_instance_valid(_player2) and _player2.faction == bu.faction and _player2.ship_id == bu.ship_id:
						hero_conflict = true
				if hero_conflict:
					var b_fac: String = bu.faction
					var b_cs: String = bu.callsign
					bu.set_spatial_engine_active(false)
					_all_bots.erase(bu)
					_enemy_units.erase(bu)
					_ally_units.erase(bu)
					_remove_node_from_radar(bu)
					bu.queue_free()
					_bot_spawn_seq += 1
					var rep_bot: AiSquadronShip = _spawn_single_bot(b_fac, _bot_spawn_seq)
					if rep_bot != null:
						rep_bot.callsign = b_cs
				else:
					var sy: float = (1665.0 + SCARIF_ORBIT_Y_SHIFT) if tid == "scarif" else 145.0
					bu.respawn_at(Vector3(randf_range(-420.0, 420.0), sy + randf_range(-30.0, 80.0), randf_range(-480.0, 260.0)))
			_bot_respawn_queue.remove_at(bi)

	# Endless Explorer Mode reinforcement loop: respawn destroyed capital ships & guarantee squadrons never die out!
	if SquadronState.is_endless_match() and not _paused:
		_ally_tickets = _match_start_tickets
		_enemy_tickets = _match_start_tickets
		for ci in range(_explorer_cap_respawn_queue.size() - 1, -1, -1):
			var cq: Dictionary = _explorer_cap_respawn_queue[ci]
			cq["t"] = float(cq["t"]) - delta
			if float(cq["t"]) <= 0.0:
				var c_ref: SquadronCapital = cq.get("cap", null) as SquadronCapital
				if c_ref != null and is_instance_valid(c_ref) and not c_ref.alive:
					c_ref.respawn_reinforcement()
					if _hud != null:
						_hud.show_notice("REINFORCEMENT ARRIVED: %s" % c_ref.display_name.to_upper(), Color(0.42, 0.92, 1.0), 2.8)
				_explorer_cap_respawn_queue.remove_at(ci)
		_explorer_watchdog_t += delta
		if _explorer_watchdog_t >= 5.0:
			_explorer_watchdog_t = 0.0
			for b_chk in _all_bots:
				if b_chk != null and is_instance_valid(b_chk) and not b_chk.alive:
					var in_q: bool = false
					for rq_c in _bot_respawn_queue:
						if rq_c.get("unit", null) == b_chk:
							in_q = true
							break
					if not in_q:
						_bot_respawn_queue.append({"unit": b_chk, "t": 2.0})

	# Smoothly interpolate remote multiplayer peers + send local state at 10 Hz
	if NetClient.is_online() and _player != null:
		NetClient.send_state(_player.global_position, _player.rotation, _player.velocity_world, _player.hull, _player.shield, delta)
	for pid in _remote_peers.keys():
		var rp: Dictionary = _remote_peers[pid]
		var rn: Node3D = rp["node"]
		if is_instance_valid(rn):
			var tp: Vector3 = rp["target_pos"]
			var tr: Vector3 = rp["target_rot"]
			var a_peer: float = 1.0 - exp(-10.0 * minf(delta, 0.05))
			rn.global_position = rn.global_position.lerp(tp, a_peer)
			var cur_q := rn.global_transform.basis.orthonormalized().get_rotation_quaternion()
			var tgt_q := Basis.from_euler(tr).get_rotation_quaternion()
			rn.global_transform.basis = Basis(cur_q.slerp(tgt_q, a_peer))

	# Rotating 6v6 Multiplayer timer & cinematic match-end single dark wipe reveal
	if _round_over:
		if _outro_pending_black:
			pass
		else:
			var outro_running: bool = (_outro_director != null and is_instance_valid(_outro_director) and bool(_outro_director.call("is_active")))
			if outro_running:
				var dbg_o: Dictionary = _outro_director.call("get_debug_state") as Dictionary
				var cur_ot: float = float(dbg_o.get("t", 0.0))
				if not _match_end_wiped and (Input.is_key_pressed(KEY_SPACE) or Input.is_joy_button_pressed(0, JOY_BUTTON_A)):
					if cur_ot >= 2.0:
						_match_end_fly_t = 0.001
				# Keep outro gliding smoothly right up to 0.05s before end (prevents premature snap before dark wipe covers!)
				var max_ot: float = float(_outro_director.call("get_duration")) - 0.05
				if cur_ot < max_ot:
					_outro_director.call("step", minf(delta, max_ot - cur_ot))
			if _match_end_fly_t > 0.0 and not _match_end_wiped:
				_match_end_fly_t -= delta
				var wipe_lead_t: float = 0.62 if outro_running else 0.0
				if _match_end_fly_t <= wipe_lead_t:
					_match_end_wiped = true
					_match_end_fly_t = 0.0
					if _sw_wipe != null and _sw_wipe.has_method("play_single_dark_wipe"):
						_sw_wipe.call("play_single_dark_wipe", "diagonal", 0.62, Callable(self, "_reveal_round_summary_after_wipe"), 0.24)
					elif _sw_wipe != null:
						_sw_wipe.play_wipe("diagonal", 0.62, Callable(self, "_reveal_round_summary_after_wipe"))
					else:
						_reveal_round_summary_after_wipe()
			elif _match_end_wiped and SquadronState.mp_rotating_mode and NetClient.is_online():
				_intermission_t -= delta
				_hud.update_intermission_sub("NEXT BATTLE: %s IN %ds" % [_get_next_map_name().to_upper(), maxi(0, int(ceilf(_intermission_t)))])
				if _intermission_t <= 0.0:
					_rotate_to_next_map()
					return
	elif SquadronState.mp_rotating_mode and not SquadronState.explorer_mode and not _paused:
		_mp_round_remaining -= delta
		if _mp_round_remaining <= 0.0:
			_end_round("TIME UP - ROUND OVER")
		var mins := maxi(0, int(_mp_round_remaining) / 60)
		var secs := maxi(0, int(_mp_round_remaining) % 60)
		var mode_tag := ("ONLINE 6v6 %dms" % NetClient.ping_ms) if NetClient.is_online() else "6v6 BOT-BACKFILL"
		_hud.set_mp_banner(mode_tag, "%d:%02d" % [mins, secs], _get_next_map_name().to_upper())
	else:
		_hud.set_mp_banner("", "", "")

	# Hold TAB for live 6v6 Scoreboard
	var tab_now: bool = (not _round_over) and Input.is_key_pressed(KEY_TAB)
	if tab_now != _tab_held:
		_tab_held = tab_now
		_hud.set_scoreboard_open(_tab_held)
	if _tab_held or _round_over:
		_scoreboard_refresh_t -= delta
		if _scoreboard_refresh_t <= 0.0:
			_scoreboard_refresh_t = 0.25
			_hud.set_scoreboard_data(_collect_scoreboard_rows(), "6v6 SCOREBOARD  |  " + str(_theater["name"]).to_upper())

	var sub_txt: String = "SECTOR ASSAULT"
	if tid == "scarif":
		sub_txt = _scarif_act_labels[_scarif_act - 1]
	elif tid == "coruscant" or tid == "geonosis" or tid == "geonosis_rings" or tid == "naboo" or tid == "kamino" or tid == "umbara" or tid == "lucrehulk_dock" or tid == "mustafar":
		sub_txt = "REPUBLIC SECTOR"
	elif tid == "hoth" or tid == "hoth_asteroids" or tid == "bespin_sunset" or tid == "bespin_day" or tid == "atollon" or tid == "jakku" or tid == "tatooine" or tid == "fondor" or tid == "eadu" or tid == "lothal":
		sub_txt = "EADU - KYBER LAB RAID" if tid == "eadu" else ("LOTHAL SECTOR - IMPERIAL DOME" if tid == "lothal" else "OUTER RIM SECTOR")
	elif tid == "dathomir":
		sub_txt = "OUTER RIM - DATHOMIR ORBIT"
	elif tid == "the_maw":
		sub_txt = "KESSEL SECTOR - THE MAW TWIN SINGULARITIES"
	elif tid == "endor_executor":
		sub_txt = "ENDOR SECTOR"
	elif tid == "star_forge":
		sub_txt = "OLD REPUBLIC SECTOR - 3956 BBY"
	elif tid == "vong_coruscant":
		sub_txt = "NEW REPUBLIC SECTOR - YUUZHAN VONG WAR"
	elif tid == "starkiller_base" or tid == "supremacy_dqar" or tid == "exegol":
		sub_txt = "SEQUEL SECTOR"
	elif tid == "sinta_glacier":
		sub_txt = "UNKNOWN REGIONS - SINTA GLACIER COLONY"
	elif tid == "narkina_5":
		sub_txt = "NARKINA 5 SECTOR - ONE WAY OUT"
	elif tid == "cato_neimoidia":
		if _cato_ring_ready:
			sub_txt = "ORDER 66: CATO NEIMOIDIA - HYPERSPACE RING READY!"
		else:
			var rem_s: int = maxi(0, int(ceilf(CATO_RING_CHARGE_TIME - _cato_order66_t)))
			sub_txt = "ORDER 66: CATO NEIMOIDIA - SOLO ESCAPE (RING %ds | %d/%d KILLS)" % [rem_s, _cato_kills_since_start, CATO_RING_CHARGE_KILLS]
	elif tid == "death_star":
		sub_txt = "YAVIN SECTOR"
	elif tid == "mandalore":
		sub_txt = "MANDALORE SECTOR - NIGHT OF A THOUSAND TEARS"
	if tid != "scarif" and tid != "mandalore":
		sub_txt += " | Explorer Mode" if SquadronState.explorer_mode else " | Starfighter Assault"
	# Poll gamepad START button to toggle pause (supports P1/P2 controllers)
	for jid in Input.get_connected_joypads():
		var now_s: bool = Input.is_joy_button_pressed(int(jid), JOY_BUTTON_START)
		var prev_s: bool = bool(_pad_start_prev.get(jid, false))
		_pad_start_prev[jid] = now_s
		if now_s and not prev_s and _hud != null and not _round_over and not _hud.is_respawn_picker_open():
			_hud.set_pause_open(not _hud.is_pause_open())
			break

	var alive_subs: Array = []
	for ec in _enemy_caps:
		if is_instance_valid(ec) and bool(ec.get("alive")):
			alive_subs.append_array(ec.get_alive_subsystems())
	for xs in _extra_subsystems:
		if xs != null and is_instance_valid(xs) and bool(xs.get("alive")):
			alive_subs.append(xs)
	if _narkina_director != null and is_instance_valid(_narkina_director) and _narkina_director.has_method("get_extra_subsystems"):
		for nsub in (_narkina_director.call("get_extra_subsystems") as Array):
			if nsub != null and is_instance_valid(nsub) and bool(nsub.get("alive")) and not alive_subs.has(nsub):
				alive_subs.append(nsub)
	if _sinta_director != null and is_instance_valid(_sinta_director) and _sinta_director.has_method("get_extra_subsystems"):
		for ssub in (_sinta_director.call("get_extra_subsystems") as Array):
			if ssub != null and is_instance_valid(ssub) and bool(ssub.get("alive")) and not alive_subs.has(ssub):
				alive_subs.append(ssub)
	_sync_player_hud(_player, _hud, sub_txt, alive_subs)
	if _player2 != null and _hud2 != null:
		_sync_player_hud(_player2, _hud2, sub_txt, alive_subs)

func _build_tactical_contacts_for_player(pl: PlayerStarfighter, alive_subs: Array) -> Array:
	var out: Array = []
	var seen: Dictionary = {}
	var sub_ids: Dictionary = {}
	for sub in alive_subs:
		if sub != null and is_instance_valid(sub):
			sub_ids[sub.get_instance_id()] = true
	var pl_fac: String = pl.faction if pl != null else (SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance")
	var p1_fac: String = SquadronState.selected_faction if SquadronState.selected_faction == "empire" else "alliance"
	var flip_team: bool = (pl_fac != p1_fac)

	# 1. Include all valid _radar_contacts (capitals + registered fighters/units)
	for rc in _radar_contacts:
		if not (rc is Dictionary):
			continue
		var n: Node3D = (rc as Dictionary).get("node", null)
		if n == null or not is_instance_valid(n) or n == pl:
			continue
		var nid: int = n.get_instance_id()
		if seen.has(nid) or sub_ids.has(nid):
			continue
		if n.get("alive") != null and not bool(n.get("alive")):
			continue
		if n.get("is_hyperspace_exiting") != null and bool(n.get("is_hyperspace_exiting")):
			continue
		var t_raw: String = str((rc as Dictionary).get("team", "enemy"))
		var t_out: String = t_raw
		if t_raw != "capital":
			var nfac_v: Variant = n.get("faction")
			if nfac_v != null and not str(nfac_v).is_empty():
				t_out = "ally" if str(nfac_v) == pl_fac else "enemy"
			elif flip_team:
				t_out = "ally" if t_raw == "enemy" else "enemy"
		seen[nid] = true
		out.append({"node": n, "team": t_out})

	# 2. Ensure every living AI fighter / enemy / ally unit is also present
	var unit_lists: Array = [
		[_enemy_units, "ally" if flip_team else "enemy"],
		[_ally_units, "enemy" if flip_team else "ally"],
		[_all_bots, ""],
	]
	for entry in unit_lists:
		var ulist: Array = entry[0] as Array
		var def_team: String = str(entry[1])
		for u in ulist:
			if u == null or not is_instance_valid(u) or u == pl:
				continue
			if u is SquadronCapital:
				continue
			var uid: int = u.get_instance_id()
			if seen.has(uid) or sub_ids.has(uid):
				continue
			if u.get("is_shield_gen") != null:
				continue
			if u.get("alive") != null and not bool(u.get("alive")):
				continue
			if u.get("is_hyperspace_exiting") != null and bool(u.get("is_hyperspace_exiting")):
				continue
			var t_u: String = def_team
			var ufac_v: Variant = u.get("faction")
			if ufac_v != null and not str(ufac_v).is_empty():
				t_u = "ally" if str(ufac_v) == pl_fac else "enemy"
			if t_u.is_empty():
				continue
			seen[uid] = true
			out.append({"node": u, "team": t_u})

	# 3. In splitscreen, ensure P1 is also visible as a contact on P2's HUD
	if _player != null and is_instance_valid(_player) and _player != pl and _player.alive:
		var p1_id: int = _player.get_instance_id()
		if not seen.has(p1_id):
			seen[p1_id] = true
			out.append({"node": _player, "team": "ally" if _player.faction == pl_fac else "enemy"})

	return out

func _sync_player_hud(pl: PlayerStarfighter, hud: FlightHUD, sub_txt: String, alive_subs: Array) -> void:
	if pl == null or hud == null:
		return
	hud.set_info(str(_theater["name"]).to_upper(), sub_txt, pl.display_name, "")
	hud.set_vitals(pl.hull / pl.max_hull, pl.shield / pl.max_shield, pl.ability_cd)
	hud.set_ability_specs(pl.get_ability_hud_specs())
	hud.set_buzz_alert(pl.get_buzz_droid_count())
	hud.set_aim_stick(pl.aim_stick)
	hud.set_subsystems(alive_subs)
	var alt_lbl: String = ""
	if _atmo_transition != null:
		var ph: String = _atmo_transition.get_phase_label()
		var disp_alt: float = pl.global_position.y
		if ph == "SURFACE":
			var g_alt: float = _sample_surface_ground_y(str(_theater["id"]), pl.global_position.x, pl.global_position.z)
			disp_alt = maxf(0.0, pl.global_position.y - g_alt)
		hud.set_altitude_status(disp_alt, ph)
		alt_lbl = "%s  %dM" % [ph, int(maxf(0.0, disp_alt))]
		var bz_pos: Vector3 = _atmo_transition.get_battle_zone_center()
		var show_bz: bool = pl.global_position.y >= 1150.0
		var guide_on: bool = (pl == _player) and _atmo_transition.is_reentry_guidance_active()
		var guide_str: float = _atmo_transition.get_reentry_guidance_strength() if guide_on else 0.0
		hud.set_battle_zone_guidance(show_bz, bz_pos, guide_on, guide_str)
	else:
		hud.set_altitude_status(0.0, "")
		hud.set_battle_zone_guidance(false, Vector3.ZERO, false, 0.0)
	hud.set_tickets(_ally_tickets, _enemy_tickets, _match_start_tickets)
	var lead_d: Dictionary = pl.get_lead_point()
	var spd_f: float = clampf(pl.speed / maxf(1.0, pl.boost_speed), 0.0, 1.0)
	var tactical_contacts: Array = _build_tactical_contacts_for_player(pl, alive_subs)
	hud.set_tactical(
		pl.get_active_camera(),
		pl,
		tactical_contacts,
		lead_d,
		pl.locked_target,
		pl.lock_progress,
		spd_f,
		pl.weapon_heat,
		pl.overheated,
		pl.boost_t > 0.0,
		pl.get_fire_link_label(),
		pl.missile_seeking,
		pl.missile_seek_target
	)
	pl.update_cockpit_diegetic_hud(tactical_contacts, spd_f, alt_lbl)
	if pl.vr_rig != null:
		pl.vr_rig.update_telemetry(
			pl,
			tactical_contacts,
			pl.hull / pl.max_hull,
			pl.shield / pl.max_shield,
			spd_f,
			pl.weapon_heat,
			pl.overheated,
			pl.boost_t > 0.0,
			lead_d,
			pl.lock_progress,
			alt_lbl
		)

func _on_seismic_shatter_asteroids(blast_pos: Vector3, blast_radius: float) -> void:
	if _tumbling_asteroids.is_empty():
		return
	var r_lim: float = maxf(64.0, blast_radius)
	var rad_sq: float = r_lim * r_lim
	var shattered_n: int = 0
	for ast_d in _tumbling_asteroids:
		if shattered_n >= 3:
			break
		var an: Node3D = ast_d.get("node", null) as Node3D
		if an == null or not is_instance_valid(an) or not an.visible or float(ast_d.get("respawn_t", 0.0)) > 0.0:
			continue
		if an.global_position.distance_squared_to(blast_pos) <= rad_sq:
			_shatter_asteroid_entry(ast_d)
			shattered_n += 1

func _shatter_asteroid_entry(ast_d: Dictionary) -> void:
	var an: Node3D = ast_d.get("node", null) as Node3D
	if an == null or not is_instance_valid(an) or not an.visible:
		return
	var pos: Vector3 = an.global_position
	var ext: float = maxf(18.0, float(ast_d.get("ext", 48.0)))
	an.visible = false
	ast_d["respawn_t"] = randf_range(16.0, 26.0)
	var sc_n := an.get_node_or_null("SolidCollider") as CollisionObject3D
	if sc_n != null:
		sc_n.collision_layer = 0
	if _vfx != null:
		_vfx.spawn_explosion(pos, clampf(ext * 0.085, 2.2, 6.2), Color(1.0, 0.56, 0.18))
	var is_mob_sh: bool = SquadronState.is_mobile_platform()
	var max_shards: int = 24 if is_mob_sh else 48
	var spawn_n: int = 6 if is_mob_sh else randi_range(8, 10)
	if _ast_shatter_shards.size() + spawn_n > max_shards:
		spawn_n = maxi(0, max_shards - _ast_shatter_shards.size())
	if spawn_n <= 0:
		return
	var shard_glb: String = "res://assets/env/asteroid_shatter_chunk.glb"
	var has_shard_glb: bool = ResourceLoader.exists(shard_glb)
	for _si in range(spawn_n):
		var sc_base: float = clampf(ext * randf_range(0.14, 0.28), 5.0, 22.0)
		var sh_node: Node3D = null
		if has_shard_glb:
			sh_node = ShipCatalog.instantiate_glb(shard_glb, sc_base, randf_range(0.0, 360.0))
		else:
			var fallback_mi := MeshInstance3D.new()
			var fm := SphereMesh.new()
			fm.radial_segments = 10
			fm.rings = 6
			fm.radius = sc_base * 0.45
			fm.height = sc_base * 0.72
			fallback_mi.mesh = fm
			sh_node = fallback_mi
		if sh_node == null:
			continue
		CinemaFX._disable_shadow_recursive(sh_node)
		add_child(sh_node)
		var dir := Vector3(randf_range(-1.0, 1.0), randf_range(-1.0, 1.0), randf_range(-1.0, 1.0))
		if dir.length_squared() < 0.01:
			dir = Vector3.UP
		dir = dir.normalized()
		sh_node.global_position = pos + dir * randf_range(ext * 0.08, ext * 0.24)
		sh_node.rotation = Vector3(randf_range(0.0, TAU), randf_range(0.0, TAU), randf_range(0.0, TAU))
		var b_sc := Vector3(randf_range(0.82, 1.24), randf_range(0.76, 1.18), randf_range(0.82, 1.24))
		sh_node.scale = b_sc
		_ast_shatter_shards.append({
			"node": sh_node,
			"vel": dir * randf_range(38.0, 108.0),
			"spin": Vector3(randf_range(-2.8, 2.8), randf_range(-3.0, 3.0), randf_range(-2.6, 2.6)),
			"life": randf_range(2.6, 4.0),
			"base_scale": b_sc,
		})
