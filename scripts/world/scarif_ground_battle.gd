class_name ScarifGroundBattle
extends Node3D

# Battle of Scarif: Rogue One Beachhead Ground Combat Director (Omega Squadrons).
# - Seats 4 AAA Imperial Cargo Depots (scarif_cargo_depot_aaa.glb) on SCARIF_CARGO_PADS
#   with destructible explosive Rhydonium fuel silos that chain-detonate & ignite smoke plumes.
# - Establishes 4 sculpted Rebel Pathfinder Beachhead Positions (scarif_rebel_beachhead_aaa.glb)
#   on coral-sand spits with active tripod anti-walker fire & rifle tracer skirmishes.
# - Places 2 smoking downed Zeta-class Cargo Shuttle beach wrecks (scarif_wrecked_shuttle_aaa.glb)
#   and 6 towering Rogue One billowing black-charcoal smoke plumes contrasting sunlit turquoise skies.
# - Deploys 2 low-sweeping Rebel U-Wing Dropships with blue ion thruster wash & door-gunner fire.
# - Activates all 6 Imperial Shore Turrets as firing, targetable, destructible ground objectives.
# - Feeds live Rebel Beachhead targets into AT-ACT walkers & drives pooled 60+ FPS vertical
#   turquoise water-column splash geysers and coral-sand mortar/laser impact eruptions.
# - Scatters batched AAA coastal coral limestone outcrops & washed-up battle debris clear of lanes.
# Strictly 7-bit ASCII.

signal notice_requested(msg: String, col: Color, dur: float)
signal ticket_delta_requested(team: String, delta_val: int)

const DEPOT_GLB := "res://assets/env/scarif_cargo_depot_aaa.glb"
const BEACHHEAD_GLB := "res://assets/env/scarif_rebel_beachhead_aaa.glb"
const WRECK_GLB := "res://assets/env/scarif_wrecked_shuttle_aaa.glb"
const CORAL_GLB := "res://assets/env/scarif_coral_outcrop_aaa.glb"
const UWING_GLB := "res://assets/fotg/u-wing.glb"

const SCARIF_CITADEL_XZ := Vector2(0.0, -340.0)

const CARGO_PADS: Array = [
	{"id": "SW-0608", "cx0": 0.0, "cz0": -185.0, "cx1": 0.0, "cz1": 404.0, "px": 0.0, "pz": 480.0, "pw": 92.0, "pd": 78.0},
	{"id": "SW-0614", "cx0": -118.0, "cz0": -278.0, "cx1": -700.0, "cz1": 100.0, "px": -760.0, "pz": 138.0, "pw": 92.0, "pd": 78.0},
	{"id": "SE-0602", "cx0": 118.0, "cz0": -278.0, "cx1": 702.0, "cz1": 90.0, "px": 762.0, "pz": 128.0, "pw": 92.0, "pd": 78.0},
	{"id": "NE-0519", "cx0": 98.0, "cz0": -432.0, "cx1": 558.0, "cz1": -836.0, "px": 612.0, "pz": -884.0, "pw": 92.0, "pd": 78.0},
]

const SHORE_TURRET_SPECS: Array = [
	[Vector2(165.0, 415.0), -25.0],
	[Vector2(-260.0, 245.0), 14.0],
	[Vector2(-580.0, -255.0), 42.0],
	[Vector2(420.0, -130.0), -64.0],
	[Vector2(-390.0, 475.0), 12.0],
	[Vector2(380.0, 495.0), -38.0],
]

const WALKER_CORRIDORS: Array = [
	[Vector2(-205.0, 215.0), Vector2(-175.0, 45.0), 44.0],
	[Vector2(215.0, 195.0), Vector2(180.0, 25.0), 44.0],
	[Vector2(355.0, -180.0), Vector2(475.0, -310.0), 44.0],
	[Vector2(-95.0, 140.0), Vector2(90.0, 120.0), 24.0],
	[Vector2(110.0, 468.0), Vector2(225.0, 405.0), 24.0],
	[Vector2(-620.0, 148.0), Vector2(-505.0, 225.0), 24.0],
	[Vector2(565.0, 95.0), Vector2(685.0, 155.0), 24.0],
	[Vector2(-570.0, -390.0), Vector2(-465.0, -345.0), 24.0],
]

const CORAL_RIBBON_SPITS: Array = [
	[Vector2(-230.0, 515.0), Vector2(210.0, 455.0), 58.0],
	[Vector2(210.0, 455.0), Vector2(390.0, 275.0), 46.0],
	[Vector2(390.0, 275.0), Vector2(305.0, 65.0), 42.0],
	[Vector2(305.0, 65.0), Vector2(520.0, -55.0), 44.0],
	[Vector2(-150.0, 145.0), Vector2(115.0, 118.0), 38.0],
	[Vector2(-330.0, 260.0), Vector2(-210.0, 225.0), 34.0],
	[Vector2(145.0, 255.0), Vector2(275.0, 285.0), 30.0],
	[Vector2(-760.0, 138.0), Vector2(-450.0, 455.0), 48.0],
	[Vector2(-450.0, 455.0), Vector2(-210.0, 515.0), 44.0],
	[Vector2(520.0, -55.0), Vector2(762.0, 128.0), 58.0],
]

# Vertical Y-aligned billboard shader for tall foaming turquoise water-column splash geysers
# and sunlit coral-sand / fire impact plumes (pure spatial shader, 60+ FPS).
const IMPACT_GEYSER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 base_col : source_color = vec3(0.32, 0.84, 0.88);
uniform vec3 crest_col : source_color = vec3(0.98, 1.0, 1.0);
uniform vec3 flash_col : source_color = vec3(1.0, 0.68, 0.24);
uniform float progress = 0.0;
uniform float is_water = 1.0;
uniform float seed = 0.0;
uniform float opacity = 0.90;

float g_hash(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.53);
	return fract(p.x * p.y);
}

float g_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(g_hash(i), g_hash(i + vec2(1.0, 0.0)), u.x),
		mix(g_hash(i + vec2(0.0, 1.0)), g_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float g_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.54;
	for (int i = 0; i < 4; i++) {
		v += a * g_noise(p);
		p = p * 2.08 + vec2(3.1, -2.7);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	// Cylindrical Y-axis billboard facing camera horizontally so geyser stays vertical
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos - inst_pos;
	to_cam.y = 0.0;
	float d_len = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / d_len;
	vec3 up_w = vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(up_w, fwd_w));
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	float p = clamp(progress, 0.0, 1.0);
	float y = clamp(1.0 - UV.y, 0.0, 1.0);
	float x = (UV.x - 0.5) * 2.0;
	float ax = abs(x);

	// Fast ballistic rise (0..0.28) followed by lacy gravity water-droplet cascade (0.28..1.0)
	float rise_h = smoothstep(0.0, 0.25, p) * (1.0 - smoothstep(0.64, 1.0, p) * 0.32);
	float y_norm = y / max(0.08, rise_h);
	if (y_norm > 1.06) {
		discard;
	}

	// Crisp dramatic ballistic plume silhouette: aerated base apron, narrow jet stem, mist crown
	float flare_base = exp(-y_norm * 6.2) * (is_water > 0.5 ? 0.30 : 0.38);
	float flare_top = smoothstep(0.38, 0.96, y_norm) * (is_water > 0.5 ? (0.16 + p * 0.28) : (0.22 + p * 0.30));
	float col_w = clamp((is_water > 0.5 ? 0.16 : 0.25) + flare_base + flare_top + p * 0.10, 0.12, is_water > 0.5 ? 0.62 : 0.80);

	float flow_y = y_norm * 3.8 - p * (is_water > 0.5 ? 3.2 : 2.2);
	float n1 = g_fbm(vec2(x * 3.6 + seed * 4.1, flow_y + seed * 2.3));
	float n2 = g_fbm(vec2(x * 8.4 - seed * 2.7, flow_y * 2.1 + n1 * 0.9));
	float streak = g_noise(vec2(x * 20.0 + seed * 9.0, y_norm * 3.2 - p * 4.2));
	float droplets = smoothstep(0.32, 0.82, g_noise(vec2(x * 26.0 - seed * 5.0, y_norm * 14.0 + p * 3.0)));

	float edge_jitter = (n1 - 0.5) * 0.28 + (n2 - 0.5) * 0.14;
	float mask_x = 1.0 - smoothstep(col_w * 0.38, col_w + edge_jitter, ax);
	float mask_top = 1.0 - smoothstep(0.72, 1.02, y_norm + (n1 - 0.5) * 0.28);
	float mask_bot = smoothstep(0.0, 0.06, y);

	float breakup = mix(1.0, 0.45 + 0.55 * droplets, smoothstep(0.45, 0.95, y_norm));
	float density = mask_x * mask_top * mask_bot * breakup * (0.54 + 0.44 * n2 + 0.28 * streak);
	float life_a = smoothstep(0.0, 0.06, p) * (1.0 - smoothstep(0.54, 1.0, p));
	float a = clamp(density * life_a * opacity, 0.0, 0.90);
	if (a < 0.02) {
		discard;
	}

	vec3 col = mix(base_col, crest_col, clamp(y_norm * 0.72 + n2 * 0.36 + streak * 0.22, 0.0, 1.0));
	// Crisp backlit sunlit water sparkle or fiery sand mortar base flash
	float flash_m = (1.0 - smoothstep(0.0, 0.26, p)) * exp(-y_norm * 3.8) * exp(-ax * ax * 4.4);
	col += flash_col * flash_m * (is_water > 0.5 ? 0.55 : 2.80);
	ALBEDO = col;
	ALPHA = a;
}
"""

const SPLASH_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 foam_col : source_color = vec3(0.90, 0.98, 1.0);
uniform float progress = 0.0;

void fragment() {
	vec2 d = UV * 2.0 - vec2(1.0);
	float r = length(d);
	float p = clamp(progress, 0.0, 1.0);
	float ring_r = mix(0.16, 0.92, pow(p, 0.68));
	float band = exp(-pow((r - ring_r) / 0.11, 2.0));
	float inner = exp(-pow((r - ring_r * 0.62) / 0.14, 2.0)) * 0.52;
	float ang = atan(d.y, d.x);
	float breakup = 0.68 + 0.32 * sin(ang * 14.0 + r * 12.0 - p * 8.0);
	float fade = smoothstep(0.0, 0.08, p) * (1.0 - smoothstep(0.45, 1.0, p));
	float a = clamp((band + inner) * breakup * fade * (1.0 - smoothstep(0.92, 1.0, r)) * 0.82, 0.0, 0.85);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = foam_col;
	ALPHA = a;
}
"""

var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _player: Node3D = null
var _walkers: Array = []
var _ground_cb: Callable = Callable()
var _water_y: float = -171.0
var _enemy_units: Array = []
var _ally_units: Array = []
var _radar_contacts: Array = []
var _p_fac: String = "alliance"
var _is_mobile: bool = false
var _neutral_obs: bool = false

var _battle_root: Node3D = null
var _rng := RandomNumberGenerator.new()

var _depots: Array[Dictionary] = []
var _beachheads: Array[Dictionary] = []
var _wrecks: Array[Dictionary] = []
var _shore_turrets: Array[Dictionary] = []
var _uwings: Array[Dictionary] = []
var _geysers: Array[Dictionary] = []
var _geyser_shader: Shader = null
var _ring_shader: Shader = null
var _geyser_quad: QuadMesh = null
var _ring_plane: PlaneMesh = null

var _elapsed: float = 0.0
var _geyser_cd: float = 0.35
var _walker_splash_cd: float = 0.45
var _atact_sync_cd: float = 0.0
var _skirmish_cd: float = 0.42
var _uwing_preseeded: bool = false


func _sample_ground(wx: float, wz: float) -> float:
	if _ground_cb.is_valid():
		return float(_ground_cb.call(wx, wz))
	return _water_y


func _is_clear_for_prop(wx: float, wz: float, extra_pad: float = 0.0) -> bool:
	var pt := Vector2(wx, wz)
	if pt.distance_to(SCARIF_CITADEL_XZ) < 220.0 + extra_pad:
		return false
	if pt.distance_to(Vector2(-640.0, -430.0)) < 90.0 + extra_pad:
		return false
	for pad_d in CARGO_PADS:
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		if absf(wx - px) < float(pad_d["pw"]) * 0.68 + extra_pad and absf(wz - pz) < float(pad_d["pd"]) * 0.68 + extra_pad:
			return false
		var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
		var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
		var dv := p1 - p0
		var t: float = clampf((pt - p0).dot(dv) / maxf(1.0, dv.length_squared()), 0.0, 1.0)
		if pt.distance_to(p0 + dv * t) < 36.0 + extra_pad:
			return false
	for ts in SHORE_TURRET_SPECS:
		var tp: Vector2 = ts[0] as Vector2
		if pt.distance_to(tp) < 34.0 + extra_pad:
			return false
	for wc in WALKER_CORRIDORS:
		var pa: Vector2 = wc[0] as Vector2
		var pb: Vector2 = wc[1] as Vector2
		var dv2 := pb - pa
		var t2: float = clampf((pt - pa).dot(dv2) / maxf(1.0, dv2.length_squared()), 0.0, 1.0)
		if pt.distance_to(pa + dv2 * t2) < float(wc[2]) + extra_pad:
			return false
	return true


func _find_dry_sand_spot(pref_x: float, pref_z: float, min_above_water: float = 1.6, clearance: float = 8.0) -> Vector3:
	var best := Vector3(pref_x, _sample_ground(pref_x, pref_z), pref_z)
	if best.y >= _water_y + min_above_water and _is_clear_for_prop(pref_x, pref_z, clearance):
		return best
	var best_h: float = best.y if _is_clear_for_prop(pref_x, pref_z, clearance) else -9999.0
	for r_step in [10.0, 20.0, 32.0, 46.0]:
		for ai in range(12):
			var ang: float = (float(ai) / 12.0) * TAU
			var tx: float = pref_x + cos(ang) * r_step
			var tz: float = pref_z + sin(ang) * r_step
			if not _is_clear_for_prop(tx, tz, clearance):
				continue
			var hy: float = _sample_ground(tx, tz)
			if hy > best_h:
				best_h = hy
				best = Vector3(tx, hy, tz)
			if hy >= _water_y + min_above_water + 0.6:
				return best
	best.y = maxf(best.y, _water_y + 0.8)
	return best


func _seat_grounded_glb(node: Node3D, wx: float, wy: float, wz: float, ground_frac: float, extra_sink: float = 0.0) -> Vector3:
	var aabb := ShipCatalog._calc_aabb(node)
	var base_y: float = aabb.position.y if aabb.size.length_squared() > 0.01 else 0.0
	var h_span: float = aabb.size.y if aabb.size.length_squared() > 0.01 else 10.0
	var y_pos: float = wy - base_y - h_span * ground_frac - extra_sink
	var pos := Vector3(wx, y_pos, wz)
	node.position = pos
	return pos


func setup(
	surface_root: Node3D,
	vfx: SpaceVFX,
	player: Node3D,
	walkers: Array,
	ground_y_cb: Callable,
	water_y: float,
	enemy_units: Array,
	ally_units: Array,
	radar_contacts: Array,
	p_fac: String,
	is_mobile: bool
) -> void:
	_surface_root = surface_root
	_vfx = vfx
	_player = player
	_walkers = walkers
	_ground_cb = ground_y_cb
	_water_y = water_y
	_enemy_units = enemy_units
	_ally_units = ally_units
	_radar_contacts = radar_contacts
	_p_fac = p_fac if p_fac == "empire" else "alliance"
	_is_mobile = is_mobile
	_neutral_obs = bool(SquadronState.explorer_mode) if SquadronState != null else false
	_rng.seed = 20161216

	_depots.clear()
	_beachheads.clear()
	_wrecks.clear()
	_shore_turrets.clear()
	_uwings.clear()
	_geysers.clear()
	_elapsed = 0.0
	_uwing_preseeded = false

	_battle_root = Node3D.new()
	_battle_root.name = "ScarifGroundBattleAAA"
	_surface_root.add_child(_battle_root)

	_build_cargo_depots()
	_build_rebel_beachheads()
	_build_beach_wrecks()
	_build_rogue_one_smoke_columns()
	_activate_shore_turrets()
	_spawn_rebel_uwings()
	_init_impact_geyser_pool()
	_build_coastal_coral_outcrops()
	_sync_atact_bombard_targets()


# ---------------------------------------------------------------------------
# 1. Four AAA Imperial Cargo Depots + Destructible Explosive Fuel Silos
# ---------------------------------------------------------------------------

func _build_cargo_depots() -> void:
	var has_depot: bool = ResourceLoader.exists(DEPOT_GLB)
	var pad_deck_y: float = _water_y + 3.8

	for pi in range(CARGO_PADS.size()):
		var pad_d: Dictionary = CARGO_PADS[pi] as Dictionary
		var pid: String = str(pad_d["id"])
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
		var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
		var dv := p1 - p0
		var yaw_rad: float = atan2(dv.x, dv.y)
		var yaw_deg: float = rad_to_deg(yaw_rad)

		var depot_node: Node3D = null
		if has_depot:
			depot_node = ShipCatalog.instantiate_glb(DEPOT_GLB, 69.0, yaw_deg, false)
			depot_node.name = "ScarifCargoDepot_%s" % pid
			_seat_grounded_glb(depot_node, px, pad_deck_y, pz, 0.018, 0.10)
			if _is_mobile:
				CinemaFX._disable_shadow_recursive(depot_node)
			_battle_root.add_child(depot_node)
			CollisionBaker.attach_mesh_colliders(depot_node, 2, false, 3.0)

		# Destructible Rhydonium Fuel Silo objective positioned squarely at the twin fuel silos
		var silo_world: Vector3 = Vector3(px, pad_deck_y + 7.5, pz) + Basis(Vector3.UP, yaw_rad) * Vector3(22.0, 0.0, 11.5)
		var fuel_tgt := ExtendedTheaters.ReactorCoreTarget.new()
		fuel_tgt.name = "ScarifFuelSilos_%s" % pid
		fuel_tgt.position = silo_world
		_battle_root.add_child(fuel_tgt)
		fuel_tgt.setup_core(
			"PAD %s FUEL SILOS" % pid,
			"empire",
			165.0,
			19.0,
			Color(1.0, 0.56, 0.16),
			_vfx,
			false,
			true,
			true
		)
		var depot_idx: int = _depots.size()
		fuel_tgt.core_destroyed.connect(_on_fuel_silo_destroyed.bind(depot_idx))
		if _vfx != null:
			_vfx.register_target(fuel_tgt)
		if _p_fac != "empire":
			_enemy_units.append(fuel_tgt)
			_radar_contacts.append({"node": fuel_tgt, "team": "enemy"})
		else:
			_ally_units.append(fuel_tgt)
			_radar_contacts.append({"node": fuel_tgt, "team": "ally"})

		_depots.append({
			"id": pid,
			"root": depot_node,
			"target": fuel_tgt,
			"pad_pos": Vector3(px, pad_deck_y, pz),
			"silo_pos": silo_world,
			"yaw_rad": yaw_rad,
			"destroyed": false,
		})


func _on_fuel_silo_destroyed(core_name: String, world_pos: Vector3, depot_idx: int) -> void:
	if depot_idx < 0 or depot_idx >= _depots.size():
		return
	var dd: Dictionary = _depots[depot_idx]
	if bool(dd["destroyed"]):
		return
	dd["destroyed"] = true
	var yaw_r: float = float(dd["yaw_rad"])
	var b := Basis(Vector3.UP, yaw_r)

	# Massive Rogue One chain-reaction fuel explosion across the cargo pad!
	if _vfx != null:
		_vfx.spawn_explosion(world_pos, 6.2, Color(1.0, 0.54, 0.14), true)
		_vfx.spawn_explosion(world_pos + b * Vector3(-11.0, -2.5, 6.5), 4.8, Color(1.0, 0.68, 0.22), false)
		_vfx.spawn_explosion(world_pos + b * Vector3(5.5, 2.0, -7.0), 4.4, Color(1.0, 0.42, 0.10), false)

	# Ignite a tall lingering dark charcoal smoke column & orange fire glow on the bombed pad
	_battle_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[world_pos + Vector3(0.0, 2.0, 0.0)],
		[285.0],
		[26.0],
		Color(0.048, 0.052, 0.062),
		Color(1.0, 0.46, 0.10),
		Vector3(0.76, 0.0, -0.44),
		7100 + depot_idx * 41
	))
	var flt := OmniLight3D.new()
	flt.light_color = Color(1.0, 0.46, 0.12)
	flt.light_energy = 18.0
	flt.omni_range = 140.0
	flt.light_volumetric_fog_energy = 0.0
	flt.shadow_enabled = false
	flt.position = world_pos + Vector3(0.0, 8.0, 0.0)
	_battle_root.add_child(flt)

	# Char the depot cargo meshes to match the blast damage
	var dnode: Node3D = dd["root"] as Node3D
	if dnode != null and is_instance_valid(dnode):
		_char_node_meshes(dnode, 0.36)

	notice_requested.emit("%s DETONATED - IMPERIAL SUPPLY CHAIN DISRUPTED!" % core_name, Color(1.0, 0.72, 0.26), 3.6)
	ticket_delta_requested.emit("empire", -8)


# ---------------------------------------------------------------------------
# 2. Four Sculpted Rebel Pathfinder Beachhead Positions
# ---------------------------------------------------------------------------

func _build_rebel_beachheads() -> void:
	var has_bh: bool = ResourceLoader.exists(BEACHHEAD_GLB)
	# Beachhead placement specs: [name, preferred XZ, aim target XZ]
	var bh_specs: Array = [
		["Beachhead Alpha (SW-0608 West)", Vector2(-165.0, 488.0), Vector2(-60.0, 320.0)],
		["Beachhead Bravo (Mid-Lagoon Cay)", Vector2(-132.0, 148.0), Vector2(-215.0, 195.0)],
		["Beachhead Charlie (East Palm Spit)", Vector2(282.0, 292.0), Vector2(195.0, 145.0)],
		["Beachhead Delta (Citadel East Spit)", Vector2(342.0, 48.0), Vector2(385.0, -180.0)],
	]

	for bi in range(bh_specs.size()):
		var bs: Array = bh_specs[bi] as Array
		var pref: Vector2 = bs[1] as Vector2
		var aim_xz: Vector2 = bs[2] as Vector2
		var pos3: Vector3 = _find_dry_sand_spot(pref.x, pref.y, 1.55, 6.0)
		var to_aim := Vector2(aim_xz.x - pos3.x, aim_xz.y - pos3.z)
		var yaw_rad: float = atan2(to_aim.x, to_aim.y)
		var yaw_deg: float = rad_to_deg(yaw_rad)

		var bh_node: Node3D = null
		if has_bh:
			bh_node = ShipCatalog.instantiate_glb(BEACHHEAD_GLB, 38.0, yaw_deg, false)
			bh_node.name = "ScarifRebelBeachhead_%d" % bi
			# Beachhead berm skirt goes down to -2.2m out of ~11.6m total height (ground_frac ~ 0.19)
			_seat_grounded_glb(bh_node, pos3.x, pos3.y, pos3.z, 0.19, 0.35)
			if _is_mobile:
				CinemaFX._disable_shadow_recursive(bh_node)
			_battle_root.add_child(bh_node)

		var fwd := Vector3(sin(yaw_rad), 0.0, cos(yaw_rad)).normalized()
		var right := Vector3(cos(yaw_rad), 0.0, -sin(yaw_rad)).normalized()
		var gun_muzzle := pos3 + fwd * 8.5 + Vector3(0.0, 3.9, 0.0)
		_beachheads.append({
			"name": str(bs[0]),
			"root": bh_node,
			"pos": pos3,
			"gun_pos": gun_muzzle,
			"fwd": fwd,
			"right": right,
			"yaw_rad": yaw_rad,
			"fire_cd": _rng.randf_range(0.18, 0.85),
			"rifle_cd": _rng.randf_range(0.12, 0.55),
		})


# ---------------------------------------------------------------------------
# 3. Two Smoking Downed Zeta-Class Cargo Shuttle Beach Wrecks
# ---------------------------------------------------------------------------

func _build_beach_wrecks() -> void:
	if not ResourceLoader.exists(WRECK_GLB):
		return
	var wreck_specs: Array = [
		["DownedShuttle_SW0608", Vector2(-102.0, 492.0), 34.0, 42.0],
		["DownedShuttle_EastReef", Vector2(348.0, 182.0), -118.0, 40.0],
	]
	for wi in range(wreck_specs.size()):
		var ws: Array = wreck_specs[wi] as Array
		var pref: Vector2 = ws[1] as Vector2
		var pos3: Vector3 = _find_dry_sand_spot(pref.x, pref.y, 1.4, 4.0)
		var wn := ShipCatalog.instantiate_glb(WRECK_GLB, float(ws[3]), float(ws[2]), false)
		wn.name = str(ws[0])
		# Plowed sand trench skirt goes down to -2.4m out of ~15.4m total height (ground_frac ~ 0.156)
		_seat_grounded_glb(wn, pos3.x, pos3.y, pos3.z, 0.156, 0.35)
		if _is_mobile:
			CinemaFX._disable_shadow_recursive(wn)
		_battle_root.add_child(wn)
		CollisionBaker.attach_mesh_colliders(wn, 2, false, 3.0)

		# Flickering molten breach fire light inside downed shuttle engine bay
		var fl := OmniLight3D.new()
		fl.name = "WreckBreachLight_%d" % wi
		fl.light_color = Color(1.0, 0.44, 0.10)
		fl.light_energy = 16.0
		fl.omni_range = 95.0
		fl.light_volumetric_fog_energy = 0.0
		fl.shadow_enabled = false
		fl.position = pos3 + Vector3(0.0, 5.5, 0.0)
		_battle_root.add_child(fl)

		_wrecks.append({
			"node": wn,
			"pos": pos3,
			"light": fl,
			"phase": float(wi) * 2.1,
		})


# ---------------------------------------------------------------------------
# 4. Iconic Rogue One Towering Billowing Black-Charcoal Smoke Plumes
# ---------------------------------------------------------------------------

func _build_rogue_one_smoke_columns() -> void:
	var pad_y: float = _water_y + 3.8
	var origins: Array = []
	var heights: Array = []
	var radii: Array = []

	# Sleek, atmospheric Rogue One battle smoke ribbons rising cleanly from wrecks & outer pads
	# without smudging out the bright sunlit tropical turquoise sky!
	for wi in range(_wrecks.size()):
		var wp: Vector3 = (_wrecks[wi] as Dictionary)["pos"] as Vector3
		origins.append(wp + Vector3(0.0, 3.5, 0.0))
		heights.append(125.0 if wi == 0 else 135.0)
		radii.append(7.2 if wi == 0 else 7.8)

	# Outer Landing Pads SW-0614 & SE-0602 framing wide tropical archipelago vistas
	origins.append(Vector3(-738.0, pad_y + 4.0, 118.0))
	heights.append(185.0)
	radii.append(11.5)

	origins.append(Vector3(736.0, pad_y + 4.0, 106.0))
	heights.append(180.0)
	radii.append(11.0)

	# Distant NE-0519 battle plume framing far Citadel horizon
	origins.append(Vector3(595.0, pad_y + 4.0, -860.0))
	heights.append(190.0)
	radii.append(12.0)

	var plumes := CinemaFX.build_volumetric_billow_plumes(
		origins,
		heights,
		radii,
		Color(0.165, 0.190, 0.220),
		Color(0.380, 0.435, 0.485),
		Vector3(0.76, 0.0, -0.44),
		201612
	)
	plumes.name = "ScarifRogueOneSmokeColumns"
	_battle_root.add_child(plumes)


# ---------------------------------------------------------------------------
# 5. Active Imperial Shore Turrets (6 Living, Targetable & Destructible Guns)
# ---------------------------------------------------------------------------

func _activate_shore_turrets() -> void:
	var arch_root: Node = _surface_root.get_node_or_null("ScarifArchitecture")
	for ti in range(SHORE_TURRET_SPECS.size()):
		var ts: Array = SHORE_TURRET_SPECS[ti] as Array
		var txz: Vector2 = ts[0] as Vector2
		var base_yaw: float = deg_to_rad(float(ts[1]))
		var ty: float = maxf(_water_y + 0.2, _sample_ground(txz.x, txz.y))
		var t_node: Node3D = null
		if arch_root != null:
			t_node = arch_root.get_node_or_null("ScarifShoreTurret_%d" % ti) as Node3D

		var gun_center := Vector3(txz.x, ty + 11.4, txz.y)
		var tgt := ExtendedTheaters.ReactorCoreTarget.new()
		tgt.name = "ScarifShoreTurretTarget_%d" % ti
		tgt.position = Vector3(txz.x, ty + 7.5, txz.y)
		_battle_root.add_child(tgt)
		tgt.setup_core(
			"IMPERIAL SHORE TURRET %d" % (ti + 1),
			"empire",
			140.0,
			16.5,
			Color(0.24, 1.0, 0.36),
			_vfx,
			false,
			true,
			true
		)
		var tidx: int = _shore_turrets.size()
		tgt.core_destroyed.connect(_on_shore_turret_destroyed.bind(tidx))
		if _vfx != null:
			_vfx.register_target(tgt)
		if _p_fac != "empire":
			_enemy_units.append(tgt)
			_radar_contacts.append({"node": tgt, "team": "enemy"})
		else:
			_ally_units.append(tgt)
			_radar_contacts.append({"node": tgt, "team": "ally"})

		_shore_turrets.append({
			"idx": ti,
			"node": t_node,
			"target": tgt,
			"pos": Vector3(txz.x, ty, txz.y),
			"gun_pos": gun_center,
			"yaw": base_yaw,
			"alive": true,
			"cd": _rng.randf_range(0.25, 1.10),
		})


func _on_shore_turret_destroyed(core_name: String, world_pos: Vector3, tidx: int) -> void:
	if tidx < 0 or tidx >= _shore_turrets.size():
		return
	var td: Dictionary = _shore_turrets[tidx]
	if not bool(td["alive"]):
		return
	td["alive"] = false
	if _vfx != null:
		_vfx.spawn_explosion(world_pos + Vector3(0.0, 3.0, 0.0), 4.6, Color(1.0, 0.56, 0.14), true)
	var tnode: Node3D = td["node"] as Node3D
	if tnode != null and is_instance_valid(tnode):
		_char_node_meshes(tnode, 0.55)
	_battle_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[world_pos + Vector3(0.0, 4.0, 0.0)],
		[155.0],
		[15.0],
		Color(0.06, 0.065, 0.075),
		Color(1.0, 0.42, 0.10),
		Vector3(0.76, 0.0, -0.44),
		8200 + tidx * 37
	))
	notice_requested.emit("%s DESTROYED!" % core_name, Color(0.36, 0.96, 0.62), 3.0)
	ticket_delta_requested.emit("empire", -6)


# ---------------------------------------------------------------------------
# 6. Two Low-Sweeping Rebel U-Wing Dropships (Ion Wash + Door-Gunner Fire!)
# ---------------------------------------------------------------------------

func _spawn_rebel_uwings() -> void:
	if not ResourceLoader.exists(UWING_GLB):
		return
	var uspec: Dictionary = ShipCatalog.get_ship("uwing")
	var rot_y_def: float = float(uspec.get("rot_y", 180.0))

	var u_defs: Array = [
		{
			"name": "RebelUWing_Blue5",
			"center": Vector3(-55.0, _water_y + 38.0, 290.0),
			"rx": 215.0,
			"rz": 165.0,
			"phase": 0.62,
			"spd": 0.34,
			"bob_amp": 4.2,
		},
		{
			"name": "RebelUWing_Blue8",
			"center": Vector3(235.0, _water_y + 42.0, 125.0),
			"rx": 205.0,
			"rz": 175.0,
			"phase": 3.45,
			"spd": -0.31,
			"bob_amp": 4.8,
		},
	]

	for ui in range(u_defs.size()):
		var ud: Dictionary = (u_defs[ui] as Dictionary).duplicate()
		var un: Node3D = ShipCatalog.instantiate_glb(UWING_GLB, 22.0, rot_y_def, true, uspec, true)
		un.name = str(ud["name"])
		if _is_mobile:
			CinemaFX._disable_shadow_recursive(un)
		_battle_root.add_child(un)

		# Blue ion thruster downwash accent glow illuminating turquoise water & sand below
		var ion_lt := OmniLight3D.new()
		ion_lt.name = "UWingIonWash_%d" % ui
		ion_lt.light_color = Color(0.32, 0.78, 1.0)
		ion_lt.light_energy = 7.5
		ion_lt.omni_range = 68.0
		ion_lt.light_volumetric_fog_energy = 0.0
		ion_lt.shadow_enabled = false
		ion_lt.position = Vector3(0.0, -2.5, 4.5)
		un.add_child(ion_lt)

		ud["node"] = un
		ud["gun_cd"] = 0.25 + float(ui) * 0.40
		ud["burst_rem"] = 0
		ud["burst_sub_cd"] = 0.0
		ud["burst_tgt"] = Vector3.ZERO
		_uwings.append(ud)
		_radar_contacts.append({"node": un, "team": "ally"})

	_update_uwings(0.016, false)


func _update_uwings(dt: float, allow_fire: bool) -> void:
	for ud in _uwings:
		var un: Node3D = ud.get("node", null) as Node3D
		if un == null or not is_instance_valid(un):
			continue
		var ph: float = float(ud["phase"]) + dt * float(ud["spd"])
		ud["phase"] = ph
		var c: Vector3 = ud["center"] as Vector3
		var rx: float = float(ud["rx"])
		var rz: float = float(ud["rz"])
		var px: float = c.x + cos(ph) * rx
		var pz: float = c.z + sin(ph) * rz
		var py: float = c.y + sin(ph * 2.0) * float(ud["bob_amp"])
		var vx: float = -sin(ph) * rx * float(ud["spd"])
		var vz: float = cos(ph) * rz * float(ud["spd"])
		var fwd := Vector3(vx, 0.0, vz).normalized()
		var pos := Vector3(px, py, pz)
		un.position = pos
		if fwd.length_squared() > 0.01:
			un.look_at(pos + fwd * 45.0, Vector3.UP)
			var bank: float = -0.34 if float(ud["spd"]) > 0.0 else 0.34
			un.rotate_object_local(Vector3.FORWARD, bank)

		if not allow_fire or _neutral_obs or _vfx == null:
			continue

		# Door-gunner burst targeting nearest Imperial AT-ACT leg, AT-ST, or Shore Turret!
		var b_rem: int = int(ud["burst_rem"])
		if b_rem > 0:
			ud["burst_sub_cd"] = float(ud["burst_sub_cd"]) - dt
			if float(ud["burst_sub_cd"]) <= 0.0:
				ud["burst_rem"] = b_rem - 1
				ud["burst_sub_cd"] = 0.11
				var tgt_p: Vector3 = ud["burst_tgt"] as Vector3
				var right_v: Vector3 = un.global_transform.basis.x
				var door_side: float = 1.0 if (tgt_p - pos).dot(right_v) >= 0.0 else -1.0
				var door_orig: Vector3 = pos + right_v * (door_side * 3.4) + Vector3(0.0, -1.2, 0.0)
				var aim_p: Vector3 = tgt_p + Vector3(_rng.randf_range(-6.5, 6.5), _rng.randf_range(-2.0, 5.0), _rng.randf_range(-6.5, 6.5))
				var bdir: Vector3 = (aim_p - door_orig).normalized()
				_vfx.fire_bolt(door_orig, bdir, 690.0, Color(1.0, 0.22, 0.14), 0.90, 0.68, "alliance", 4.0, false)
		else:
			ud["gun_cd"] = float(ud["gun_cd"]) - dt
			if float(ud["gun_cd"]) <= 0.0:
				ud["gun_cd"] = _rng.randf_range(0.95, 1.75)
				var best_p := Vector3.ZERO
				var best_d2: float = 520.0 * 520.0
				var found_t := false
				for w in _walkers:
					if not is_instance_valid(w) or not bool(w.get("alive")):
						continue
					var wp: Vector3 = w.global_position
					var d2: float = pos.distance_squared_to(wp)
					if d2 < best_d2:
						best_d2 = d2
						best_p = wp + Vector3(0.0, -10.0, 0.0)
						found_t = true
				for td in _shore_turrets:
					if not bool(td["alive"]):
						continue
					var tp: Vector3 = td["gun_pos"] as Vector3
					var d2: float = pos.distance_squared_to(tp)
					if d2 < best_d2:
						best_d2 = d2
						best_p = tp
						found_t = true
				if found_t:
					ud["burst_tgt"] = best_p
					ud["burst_rem"] = 3
					ud["burst_sub_cd"] = 0.0


# ---------------------------------------------------------------------------
# 7. Pooled 60+ FPS Explosive Sand & Turquoise Water-Column Impact Geysers
# ---------------------------------------------------------------------------

func _init_impact_geyser_pool() -> void:
	if _geyser_shader == null:
		_geyser_shader = Shader.new()
		_geyser_shader.code = IMPACT_GEYSER_SHADER
	if _ring_shader == null:
		_ring_shader = Shader.new()
		_ring_shader.code = SPLASH_RING_SHADER
	if _geyser_quad == null:
		_geyser_quad = QuadMesh.new()
		_geyser_quad.size = Vector2(1.0, 1.0)
		_geyser_quad.center_offset = Vector3(0.0, 0.5, 0.0)
	if _ring_plane == null:
		_ring_plane = PlaneMesh.new()
		_ring_plane.size = Vector2(1.0, 1.0)

	var pool_sz: int = 7 if _is_mobile else 14
	for gi in range(pool_sz):
		var g_mat := ShaderMaterial.new()
		g_mat.shader = _geyser_shader
		var g_mi := MeshInstance3D.new()
		g_mi.name = "ScarifImpactGeyser_%d" % gi
		g_mi.mesh = _geyser_quad
		g_mi.material_override = g_mat
		g_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		g_mi.visible = false
		_battle_root.add_child(g_mi)

		var r_mat := ShaderMaterial.new()
		r_mat.shader = _ring_shader
		var r_mi := MeshInstance3D.new()
		r_mi.name = "ScarifSplashRing_%d" % gi
		r_mi.mesh = _ring_plane
		r_mi.material_override = r_mat
		r_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		r_mi.visible = false
		_battle_root.add_child(r_mi)

		_geysers.append({
			"col_mi": g_mi,
			"col_mat": g_mat,
			"ring_mi": r_mi,
			"ring_mat": r_mat,
			"active": false,
			"age": 0.0,
			"dur": 2.2,
			"is_water": true,
		})


func spawn_impact_geyser(wx: float, wz: float, scale_mul: float = 1.0, with_blast_vfx: bool = true) -> void:
	if _geysers.is_empty():
		return
	var slot_idx: int = -1
	var oldest_age: float = -1.0
	for i in range(_geysers.size()):
		var g: Dictionary = _geysers[i]
		if not bool(g["active"]):
			slot_idx = i
			break
		if float(g["age"]) > oldest_age:
			oldest_age = float(g["age"])
			slot_idx = i
	if slot_idx < 0:
		return

	var gy: float = _sample_ground(wx, wz)
	var is_water: bool = gy <= _water_y + 0.55
	var base_y: float = _water_y if is_water else gy
	var g: Dictionary = _geysers[slot_idx]
	var g_mi: MeshInstance3D = g["col_mi"] as MeshInstance3D
	var g_mat: ShaderMaterial = g["col_mat"] as ShaderMaterial
	var r_mi: MeshInstance3D = g["ring_mi"] as MeshInstance3D
	var r_mat: ShaderMaterial = g["ring_mat"] as ShaderMaterial

	var h_col: float = (_rng.randf_range(24.0, 38.0) if is_water else _rng.randf_range(16.0, 26.0)) * scale_mul
	var w_col: float = (_rng.randf_range(14.0, 22.0) if is_water else _rng.randf_range(13.0, 20.0)) * scale_mul
	g_mi.position = Vector3(wx, base_y - 0.6, wz)
	g_mi.scale = Vector3(w_col, h_col, 1.0)
	g_mi.visible = true

	g_mat.set_shader_parameter("is_water", 1.0 if is_water else 0.0)
	g_mat.set_shader_parameter("seed", _rng.randf_range(0.0, 100.0))
	g_mat.set_shader_parameter("progress", 0.0)
	if is_water:
		g_mat.set_shader_parameter("base_col", Color(0.28, 0.84, 0.88))
		g_mat.set_shader_parameter("crest_col", Color(0.98, 1.0, 1.0))
		g_mat.set_shader_parameter("flash_col", Color(0.76, 0.98, 1.0))
		g_mat.set_shader_parameter("opacity", 0.88)
	else:
		g_mat.set_shader_parameter("base_col", Color(0.36, 0.30, 0.22))
		g_mat.set_shader_parameter("crest_col", Color(0.86, 0.80, 0.66))
		g_mat.set_shader_parameter("flash_col", Color(1.0, 0.56, 0.14))
		g_mat.set_shader_parameter("opacity", 0.90)

	r_mi.position = Vector3(wx, _water_y + 0.35, wz)
	var ring_d: float = w_col * 2.15
	r_mi.scale = Vector3(ring_d, 1.0, ring_d)
	r_mi.visible = is_water
	r_mat.set_shader_parameter("progress", 0.0)

	g["active"] = true
	g["age"] = 0.0
	g["dur"] = _rng.randf_range(1.9, 2.6) if is_water else _rng.randf_range(1.5, 2.2)
	g["is_water"] = is_water

	# Only spawn fiery blast VFX on dry land! Water impacts use crisp translucent turquoise/white
	# ballistic water columns + expanding foam rings (eliminating muddy brown smoke balls in water!).
	if with_blast_vfx and not is_water and _vfx != null:
		var near_p: bool = _player == null or not is_instance_valid(_player) or _player.global_position.distance_squared_to(Vector3(wx, base_y, wz)) < 680.0 * 680.0
		_vfx.spawn_explosion(Vector3(wx, base_y + 2.8, wz), 1.65 * scale_mul, Color(1.0, 0.56, 0.14), near_p)


func _update_geysers(dt: float) -> void:
	for g in _geysers:
		if not bool(g["active"]):
			continue
		var age: float = float(g["age"]) + dt
		var dur: float = maxf(0.2, float(g["dur"]))
		g["age"] = age
		var p: float = age / dur
		var g_mi: MeshInstance3D = g["col_mi"] as MeshInstance3D
		var r_mi: MeshInstance3D = g["ring_mi"] as MeshInstance3D
		if p >= 1.0:
			g["active"] = false
			g_mi.visible = false
			r_mi.visible = false
			continue
		(g["col_mat"] as ShaderMaterial).set_shader_parameter("progress", p)
		if bool(g["is_water"]):
			(g["ring_mat"] as ShaderMaterial).set_shader_parameter("progress", p)


# ---------------------------------------------------------------------------
# 8. Coastal Coral Limestone Outcrops & Washed-Up Battle Debris (MultiMesh)
# ---------------------------------------------------------------------------

func _build_coastal_coral_outcrops() -> void:
	if not ResourceLoader.exists(CORAL_GLB):
		return
	var packed := ResourceLoader.load(CORAL_GLB) as PackedScene
	if packed == null:
		return
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return
	var coral_mesh: Mesh = ExtendedTheaters._bake_scene_to_array_mesh(inst)
	inst.queue_free()
	if coral_mesh == null or coral_mesh.get_surface_count() == 0:
		return

	var target_cnt: int = 22 if _is_mobile else 44
	var xfs: Array[Transform3D] = []
	var rng_c := RandomNumberGenerator.new()
	rng_c.seed = 201699

	for _attempt in range(target_cnt * 10):
		if xfs.size() >= target_cnt:
			break
		var rib: Array = CORAL_RIBBON_SPITS[rng_c.randi() % CORAL_RIBBON_SPITS.size()] as Array
		var pa: Vector2 = rib[0] as Vector2
		var pb: Vector2 = rib[1] as Vector2
		var hw: float = float(rib[2])
		var u: float = rng_c.randf_range(0.06, 0.94)
		var seg_d: Vector2 = (pb - pa).normalized()
		var perp: Vector2 = Vector2(-seg_d.y, seg_d.x)
		# Bias toward coastal beach shoreline & shallow reef fringe
		var side_sign: float = -1.0 if (rng_c.randi() % 2 == 0) else 1.0
		var off: float = side_sign * hw * rng_c.randf_range(0.68, 1.18)
		var pt: Vector2 = pa.lerp(pb, u) + perp * off
		if not _is_clear_for_prop(pt.x, pt.y, 8.0):
			continue
		var too_close := false
		for bh in _beachheads:
			var bp: Vector3 = (bh as Dictionary)["pos"] as Vector3
			if Vector2(bp.x, bp.z).distance_to(pt) < 30.0:
				too_close = true
				break
		if too_close:
			continue
		for wk in _wrecks:
			var wp: Vector3 = (wk as Dictionary)["pos"] as Vector3
			if Vector2(wp.x, wp.z).distance_to(pt) < 32.0:
				too_close = true
				break
		if too_close:
			continue
		var wy: float = _sample_ground(pt.x, pt.y)
		if wy < _water_y - 0.8 or wy > _water_y + 2.6:
			continue
		var sc: float = rng_c.randf_range(1.15, 2.25)
		var sc_y: float = sc * rng_c.randf_range(0.75, 1.15)
		var b := Basis().rotated(Vector3.UP, rng_c.randf() * TAU).scaled(Vector3(sc, sc_y, sc))
		xfs.append(Transform3D(b, Vector3(pt.x, wy - 0.25, pt.y)))

	if xfs.is_empty():
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = coral_mesh
	mm.instance_count = xfs.size()
	for i in range(xfs.size()):
		mm.set_instance_transform(i, xfs[i])
	var mmi := MultiMeshInstance3D.new()
	mmi.name = "ScarifCoralOutcropsAAA"
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.custom_aabb = AABB(Vector3(-1800.0, -240.0, -1800.0), Vector3(3600.0, 260.0, 3600.0))
	_battle_root.add_child(mmi)


# ---------------------------------------------------------------------------
# 9. AT-ACT Coordination & Living Beachhead Firefight Simulation
# ---------------------------------------------------------------------------

func _sync_atact_bombard_targets() -> void:
	if _beachheads.is_empty() or _walkers.is_empty():
		return
	for w in _walkers:
		if not is_instance_valid(w) or not bool(w.get("alive")):
			continue
		if str(w.get("walker_kind")) != "atact":
			continue
		var wpos: Vector3 = w.global_position
		var wyaw: float = float(w.get("_yaw"))
		var best_pos: Vector3 = (_beachheads[0] as Dictionary)["pos"] as Vector3
		var best_score: float = 1.0e18
		for bh in _beachheads:
			var bp: Vector3 = (bh as Dictionary)["pos"] as Vector3
			var dx: float = bp.x - wpos.x
			var dz: float = bp.z - wpos.z
			var dist: float = sqrt(dx * dx + dz * dz)
			var rel_yaw: float = absf(wrapf(atan2(dx, dz) - wyaw, -PI, PI))
			# Strongly prefer beachheads inside AT-ACT's forward firing cone (<= 1.15 rad)
			var arc_penalty: float = 0.0 if rel_yaw <= 1.12 else 1800.0
			var sc: float = dist + arc_penalty
			if sc < best_score:
				best_score = sc
				best_pos = bp
		if w.has_method("set_ground_bombard_target"):
			w.call("set_ground_bombard_target", best_pos + Vector3(0.0, 3.2, 0.0))


func _update_beachhead_firefights(dt: float) -> void:
	if _neutral_obs or _vfx == null:
		return

	# A. Rebel Beachheads firing red anti-walker twin bursts & rifle tracers at AT-ACTs, AT-STs & Shore Turrets
	for bh in _beachheads:
		var bp: Vector3 = bh["pos"] as Vector3
		var gun_p: Vector3 = bh["gun_pos"] as Vector3
		var right_v: Vector3 = bh["right"] as Vector3

		bh["fire_cd"] = float(bh["fire_cd"]) - dt
		if float(bh["fire_cd"]) <= 0.0:
			bh["fire_cd"] = _rng.randf_range(0.72, 1.38)
			var aim_p: Vector3 = _pick_imperial_target_from(bp, 760.0)
			if aim_p != Vector3.ZERO:
				for side_m in [-0.75, 0.75]:
					var orig: Vector3 = gun_p + right_v * float(side_m)
					var spread := Vector3(_rng.randf_range(-9.0, 9.0), _rng.randf_range(-3.0, 6.0), _rng.randf_range(-9.0, 9.0))
					var bdir: Vector3 = (aim_p + spread - orig).normalized()
					_vfx.fire_bolt(orig, bdir, 675.0, Color(1.0, 0.22, 0.14), 0.94, 0.72, "alliance", 4.0, false)
				if _player == null or not is_instance_valid(_player) or _player.global_position.distance_squared_to(gun_p) < 650.0 * 650.0:
					_vfx.spawn_muzzle_flash(_battle_root, gun_p, Color(1.0, 0.26, 0.16), 0.72)

		bh["rifle_cd"] = float(bh["rifle_cd"]) - dt
		if float(bh["rifle_cd"]) <= 0.0:
			bh["rifle_cd"] = _rng.randf_range(0.32, 0.74)
			var aim_r: Vector3 = _pick_imperial_target_from(bp, 620.0)
			if aim_r != Vector3.ZERO:
				var r_orig: Vector3 = bp + right_v * _rng.randf_range(-9.5, 9.5) + Vector3(0.0, 2.4, 0.0)
				var r_spread := Vector3(_rng.randf_range(-14.0, 14.0), _rng.randf_range(-4.0, 8.0), _rng.randf_range(-14.0, 14.0))
				var rdir: Vector3 = (aim_r + r_spread - r_orig).normalized()
				_vfx.fire_bolt(r_orig, rdir, 640.0, Color(1.0, 0.24, 0.16), 0.74, 0.65, "alliance", 2.0, false)

	# B. Active Imperial Shore Turrets firing green dual-laser bursts at Rebel Beachheads, U-Wings & low fighters!
	for td in _shore_turrets:
		if not bool(td["alive"]):
			continue
		td["cd"] = float(td["cd"]) - dt
		if float(td["cd"]) > 0.0:
			continue
		td["cd"] = _rng.randf_range(0.85, 1.65)
		var gpos: Vector3 = td["gun_pos"] as Vector3
		var aim_t: Vector3 = _pick_rebel_target_from(gpos, 720.0)
		if aim_t == Vector3.ZERO:
			continue
		var to_t := aim_t - gpos
		var tyaw: float = atan2(to_t.x, to_t.z)
		var t_right := Vector3(cos(tyaw), 0.0, -sin(tyaw))
		for s_m in [-1.9, 1.9]:
			var m_orig: Vector3 = gpos + t_right * float(s_m) + Vector3(sin(tyaw), 0.0, cos(tyaw)) * 4.5
			var sp := Vector3(_rng.randf_range(-8.0, 8.0), _rng.randf_range(-2.5, 4.5), _rng.randf_range(-8.0, 8.0))
			var bdir: Vector3 = (aim_t + sp - m_orig).normalized()
			_vfx.fire_bolt(m_orig, bdir, 720.0, Color(0.20, 1.0, 0.34), 1.02, 0.78, "empire", 6.0, false)

	# C. Occasional cross-beach Imperial defender green skirmish bolts from Cargo Pads toward Rebel Beachheads
	_skirmish_cd -= dt
	if _skirmish_cd <= 0.0 and not _depots.is_empty() and not _beachheads.is_empty():
		_skirmish_cd = _rng.randf_range(0.45, 0.92)
		var d0: Dictionary = _depots[0]
		var bh0: Dictionary = _beachheads[0]
		var orig_p: Vector3 = (d0["pad_pos"] as Vector3) + Vector3(-28.0, 3.8, _rng.randf_range(-16.0, 16.0))
		var dst_p: Vector3 = (bh0["pos"] as Vector3) + Vector3(_rng.randf_range(-10.0, 10.0), 3.0, _rng.randf_range(-10.0, 10.0))
		_vfx.fire_bolt(orig_p, (dst_p - orig_p).normalized(), 650.0, Color(0.22, 1.0, 0.36), 0.76, 0.66, "empire", 2.0, false)


func _pick_imperial_target_from(origin: Vector3, max_range: float) -> Vector3:
	var best_p := Vector3.ZERO
	var best_d2: float = max_range * max_range
	for w in _walkers:
		if not is_instance_valid(w) or not bool(w.get("alive")):
			continue
		var wp: Vector3 = w.global_position
		var d2: float = origin.distance_squared_to(wp)
		if d2 < best_d2:
			best_d2 = d2
			best_p = wp + Vector3(0.0, -4.0, 0.0)
	for td in _shore_turrets:
		if not bool(td["alive"]):
			continue
		var tp: Vector3 = td["gun_pos"] as Vector3
		var d2: float = origin.distance_squared_to(tp)
		if d2 < best_d2:
			best_d2 = d2
			best_p = tp
	if best_p == Vector3.ZERO and not _depots.is_empty():
		var dp: Vector3 = (_depots[0] as Dictionary)["silo_pos"] as Vector3
		if origin.distance_squared_to(dp) < (max_range * 1.2) * (max_range * 1.2):
			best_p = dp
	return best_p


func _pick_rebel_target_from(origin: Vector3, max_range: float) -> Vector3:
	var best_p := Vector3.ZERO
	var best_d2: float = max_range * max_range
	# Priority 1: Low-skimming Rebel U-Wings
	for ud in _uwings:
		var un: Node3D = ud.get("node", null) as Node3D
		if un == null or not is_instance_valid(un):
			continue
		var d2: float = origin.distance_squared_to(un.global_position)
		if d2 < best_d2 * 0.75:
			best_d2 = d2
			best_p = un.global_position
	# Priority 2: Low-flying Rebel player fighter (< 240m AGL)
	if _p_fac != "empire" and _player != null and is_instance_valid(_player) and bool(_player.get("alive")):
		var ppos: Vector3 = _player.global_position
		if ppos.y < _water_y + 240.0:
			var d2: float = origin.distance_squared_to(ppos)
			if d2 < best_d2 * 0.80:
				best_d2 = d2
				best_p = ppos
	# Priority 3: Nearest Rebel Pathfinder Beachhead position
	for bh in _beachheads:
		var bp: Vector3 = (bh as Dictionary)["pos"] as Vector3 + Vector3(0.0, 3.0, 0.0)
		var d2: float = origin.distance_squared_to(bp)
		if d2 < best_d2:
			best_d2 = d2
			best_p = bp
	return best_p


func _trigger_ambient_battle_geyser() -> void:
	# Mix turquoise lagoon water-column splashes near AT-ACT lanes with fiery beachhead mortar impacts!
	var roll: int = _rng.randi() % 5
	if roll < 3 and not _walkers.is_empty():
		# Water column splash near one of the wading AT-ACT walkers
		var atacts: Array = []
		for w in _walkers:
			if is_instance_valid(w) and bool(w.get("alive")) and str(w.get("walker_kind")) == "atact":
				atacts.append(w)
		if not atacts.is_empty():
			var aw: Node3D = atacts[_rng.randi() % atacts.size()] as Node3D
			var wx: float = aw.global_position.x + _rng.randf_range(-58.0, 58.0)
			var wz: float = aw.global_position.z + _rng.randf_range(-58.0, 58.0)
			spawn_impact_geyser(wx, wz, _rng.randf_range(0.88, 1.30), true)
			return
	if not _beachheads.is_empty():
		var bh: Dictionary = _beachheads[_rng.randi() % _beachheads.size()] as Dictionary
		var bp: Vector3 = bh["pos"] as Vector3
		var fwd: Vector3 = bh["fwd"] as Vector3
		var right: Vector3 = bh["right"] as Vector3
		var imp: Vector3 = bp + fwd * _rng.randf_range(16.0, 46.0) + right * _rng.randf_range(-34.0, 34.0)
		spawn_impact_geyser(imp.x, imp.z, _rng.randf_range(0.85, 1.18), true)


func _char_node_meshes(root_n: Node3D, darken: float) -> void:
	var stk: Array[Node] = [root_n]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var dup := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						dup.albedo_color = dup.albedo_color.darkened(darken)
						dup.roughness = maxf(dup.roughness, 0.84)
						mi.set_surface_override_material(s, dup)
		for ch in cur.get_children():
			stk.append(ch)


func update_battle(delta: float, paused: bool) -> void:
	if paused:
		return
	var dt: float = minf(delta, 0.05)
	_elapsed += dt

	# 1. Flicker molten breach firelights on downed beach shuttle wrecks
	for wk in _wrecks:
		var lt: OmniLight3D = wk.get("light", null) as OmniLight3D
		if lt != null and is_instance_valid(lt):
			var ph: float = float(wk["phase"]) + _elapsed * 9.5
			lt.light_energy = 14.5 + sin(ph) * 3.8 + cos(ph * 2.3) * 2.2

	# 2. Periodic AT-ACT ground target re-sync as walkers patrol/turn
	_atact_sync_cd -= dt
	if _atact_sync_cd <= 0.0:
		_atact_sync_cd = 1.25
		_sync_atact_bombard_targets()

	# 3. Low-sweeping Rebel U-Wing dropships + door-gunner fire
	_update_uwings(dt, true)

	# 4. Active Rebel Beachheads vs Imperial Shore Turrets firefight tracers
	_update_beachhead_firefights(dt)

	# 5. Explosive sand & turquoise water-column impact geysers + AT-ACT wading stride splashes
	_update_geysers(dt)
	if not _neutral_obs:
		_geyser_cd -= dt
		if _geyser_cd <= 0.0:
			_geyser_cd = _rng.randf_range(0.95, 1.75) if _is_mobile else _rng.randf_range(0.55, 1.12)
			_trigger_ambient_battle_geyser()
	_walker_splash_cd -= dt
	if _walker_splash_cd <= 0.0:
		_walker_splash_cd = _rng.randf_range(1.10, 1.85) if _is_mobile else _rng.randf_range(0.58, 1.10)
		_trigger_atact_wading_splash()


func _trigger_atact_wading_splash() -> void:
	var atacts: Array = []
	for w in _walkers:
		if is_instance_valid(w) and bool(w.get("alive")) and str(w.get("walker_kind")) == "atact":
			atacts.append(w)
	if atacts.is_empty():
		return
	var aw: Node3D = atacts[_rng.randi() % atacts.size()] as Node3D
	var wp: Vector3 = aw.global_position
	var sx: float = wp.x + _rng.randf_range(-10.0, 10.0)
	var sz: float = wp.z + _rng.randf_range(-12.0, 12.0)
	if _sample_ground(sx, sz) <= _water_y + 0.35:
		spawn_impact_geyser(sx, sz, _rng.randf_range(0.42, 0.62), false)


func step_for_test(dt: float) -> void:
	# Deterministic simulation advance for live-Vulkan previews & automated QA captures.
	# Seeds hero lagoon water-column splashes & beach mortar plumes cleanly into mid-eruption!
	if not _uwing_preseeded:
		_uwing_preseeded = true
		# Seed 3 iconic Rogue One lagoon water-column splashes & 2 beachhead mortar plumes
		spawn_impact_geyser(-158.0, 232.0, 1.25, true)
		spawn_impact_geyser(172.0, 224.0, 1.18, true)
		spawn_impact_geyser(-82.0, 398.0, 1.12, true)
		spawn_impact_geyser(-138.0, 462.0, 1.05, true)
		spawn_impact_geyser(246.0, 268.0, 1.08, true)
		# Stagger their ages so they read at dramatic rising/cresting stages
		for i in range(mini(5, _geysers.size())):
			var g: Dictionary = _geysers[i]
			g["age"] = 0.20 + float(i) * 0.16

	var rem: float = maxf(0.0, dt)
	while rem > 0.0:
		var s: float = minf(rem, 0.05)
		update_battle(s, false)
		if _vfx != null and _vfx.has_method("_process"):
			_vfx.call("_process", s)
		rem -= s


func get_debug_state() -> Dictionary:
	var alive_turrets := 0
	for td in _shore_turrets:
		if bool(td["alive"]):
			alive_turrets += 1
	var active_geysers := 0
	for g in _geysers:
		if bool(g["active"]):
			active_geysers += 1
	var intact_silos := 0
	for d in _depots:
		if not bool(d["destroyed"]):
			intact_silos += 1
	return {
		"depots": _depots.size(),
		"intact_silos": intact_silos,
		"beachheads": _beachheads.size(),
		"wrecks": _wrecks.size(),
		"shore_turrets_alive": alive_turrets,
		"uwings": _uwings.size(),
		"active_geysers": active_geysers,
	}
