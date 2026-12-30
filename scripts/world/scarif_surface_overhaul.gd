class_name ScarifSurfaceOverhaul
extends Node3D

# Photorealistic Rogue One / Maldives Laamu Atoll Scarif Surface Overhaul Director.
# Self-contained drop-in upgrade applied via:
#   ScarifSurfaceOverhaul.apply_to_scene(battle_root, surface_root, water_fx)
#
# Upgrades:
#   1. Bathymetric tropical coral-shoal lagoon water (scarif_lagoon_water.gdshader)
#      with high-res 256x256 RGB8 height + shore/structure SDF + reef-shelf map,
#      animated rolling white surf waves, underwater caustics, and seamless horizon mist.
#   2. Wet/dry coral-sand & lush dappled tropical jungle floor shader (scarif_island_sand.gdshader).
#   3. Film-reference dark brutalist Imperial Citadel Data Vault Tower (scarif_citadel_tower_aaa.glb)
#      + pulsing crimson aviation beacons + dark weathered durasteel polish on podium/causeways/pads.
#   4. Dense batched MultiMesh Maldives palm & fern jungle canopies (scarif_palm_cluster_aaa.glb)
#      + weathered coastal volcanic/coral limestone reef outcrops (scarif_reef_rocks_aaa.glb).
#   5. Feather-soft tropical coastal sea-mist horizon fusion veil.
#
# Strictly 7-bit ASCII. ZERO FileAccess.file_exists, ZERO hint_screen_texture, ZERO bare autoloads.

const LOD_CELLS_SCR := preload("res://scripts/world/lod_cells.gd")
const WATER_SHADER_PATH := "res://scripts/world/scarif_lagoon_water.gdshader"
const SAND_SHADER_PATH := "res://scripts/world/scarif_island_sand.gdshader"
const CITADEL_AAA_GLB := "res://assets/env/scarif_citadel_tower_aaa.glb"
const PALM_AAA_GLB := "res://assets/env/scarif_palm_cluster_aaa.glb"
const REEF_ROCKS_AAA_GLB := "res://assets/env/scarif_reef_rocks_aaa.glb"

const DEFAULT_WATER_Y: float = -171.0
const DEFAULT_CITADEL_XZ := Vector2(0.0, -340.0)
const DEFAULT_TERRAIN_CENTER := Vector2(0.0, -80.0)
const DEFAULT_TERRAIN_SIZE: float = 4200.0
const DEFAULT_SUN_DIR := Vector3(-0.66, 0.40, -0.64)
const DEFAULT_HORIZON_COL := Color(0.66, 0.88, 0.98)

const SCARIF_RIBBONS_REF: Array = [
	[-230.0, 515.0, 0.0, 488.0, 62.0, 6.2],
	[0.0, 488.0, 210.0, 455.0, 64.0, 6.4],
	[210.0, 455.0, 390.0, 275.0, 46.0, 6.8],
	[390.0, 275.0, 305.0, 65.0, 42.0, 6.3],
	[305.0, 65.0, 520.0, -55.0, 44.0, 6.7],
	[-150.0, 145.0, 115.0, 118.0, 38.0, 5.6],
	[-330.0, 260.0, -210.0, 225.0, 34.0, 5.1],
	[145.0, 255.0, 275.0, 285.0, 30.0, 4.9],
	[-990.0, 245.0, -760.0, 138.0, 66.0, 7.0],
	[-760.0, 138.0, -560.0, 235.0, 48.0, 6.7],
	[-560.0, 235.0, -450.0, 455.0, 46.0, 6.8],
	[-760.0, 138.0, -860.0, -150.0, 44.0, 6.6],
	[-725.0, -460.0, -520.0, -390.0, 62.0, 6.8],
	[520.0, -55.0, 762.0, 128.0, 64.0, 7.0],
	[762.0, 128.0, 1005.0, -65.0, 50.0, 7.2],
	[1005.0, -65.0, 915.0, -370.0, 46.0, 7.0],
	[762.0, 128.0, 885.0, 435.0, 44.0, 6.8],
	[505.0, -800.0, 675.0, -920.0, 64.0, 7.0],
	[675.0, -920.0, 1055.0, -765.0, 46.0, 7.2],
	[-500.0, -870.0, -115.0, -965.0, 52.0, 7.2],
	[-115.0, -965.0, 285.0, -895.0, 48.0, 7.0],
	[-1130.0, -640.0, -800.0, -775.0, 52.0, 7.4],
	[-450.0, 455.0, -315.0, 518.0, 42.0, 6.5],
	[-315.0, 518.0, -210.0, 515.0, 44.0, 6.2],
	[390.0, 275.0, 540.0, 525.0, 44.0, 6.6],
	[540.0, 525.0, 665.0, 775.0, 48.0, 7.0],
	[-1440.0, -110.0, -1210.0, 320.0, 56.0, 7.4],
	[665.0, 775.0, 1185.0, 610.0, 52.0, 7.2],
]

const SCARIF_PADS_REF: Array = [
	{"id": "SW-0608", "cx0": 0.0, "cz0": -185.0, "cx1": 0.0, "cz1": 404.0, "px": 0.0, "pz": 480.0, "pw": 92.0, "pd": 78.0},
	{"id": "SW-0614", "cx0": -118.0, "cz0": -278.0, "cx1": -700.0, "cz1": 100.0, "px": -760.0, "pz": 138.0, "pw": 92.0, "pd": 78.0},
	{"id": "SE-0602", "cx0": 118.0, "cz0": -278.0, "cx1": 702.0, "cz1": 90.0, "px": 762.0, "pz": 128.0, "pw": 92.0, "pd": 78.0},
	{"id": "NE-0519", "cx0": 98.0, "cz0": -432.0, "cx1": 558.0, "cz1": -836.0, "px": 612.0, "pz": -884.0, "pw": 92.0, "pd": 78.0},
]

const SHORE_TURRETS_REF: Array = [
	Vector2(165.0, 415.0),
	Vector2(-260.0, 245.0),
	Vector2(-580.0, -255.0),
	Vector2(420.0, -130.0),
	Vector2(-390.0, 475.0),
	Vector2(380.0, 495.0),
]

const WALKER_CORRIDORS_REF: Array = [
	[Vector2(-205.0, 215.0), Vector2(-175.0, 45.0), 46.0],
	[Vector2(215.0, 195.0), Vector2(180.0, 25.0), 46.0],
	[Vector2(355.0, -180.0), Vector2(475.0, -310.0), 46.0],
	[Vector2(-95.0, 140.0), Vector2(90.0, 120.0), 26.0],
	[Vector2(110.0, 468.0), Vector2(225.0, 405.0), 26.0],
	[Vector2(-620.0, 148.0), Vector2(-505.0, 225.0), 26.0],
	[Vector2(565.0, 95.0), Vector2(685.0, 155.0), 26.0],
	[Vector2(-570.0, -390.0), Vector2(-465.0, -345.0), 26.0],
]

const BEACHHEAD_CLEAR_PTS: Array = [
	Vector2(-165.0, 488.0),
	Vector2(-132.0, 148.0),
	Vector2(282.0, 292.0),
	Vector2(342.0, 48.0),
	Vector2(-102.0, 492.0),
	Vector2(348.0, 182.0),
]

const HORIZON_VEIL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 horizon_col : source_color = vec3(0.66, 0.88, 0.98);
uniform vec3 sun_glow_col : source_color = vec3(1.0, 0.96, 0.86);
uniform vec3 sun_dir = vec3(-0.66, 0.40, -0.64);
uniform float opacity = 0.54;
uniform float u_time = 0.0;

varying vec3 v_world;

float hv_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float hv_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hv_hash(i), hv_hash(i + vec2(1.0, 0.0)), f.x),
		mix(hv_hash(i + vec2(0.0, 1.0)), hv_hash(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	// Hide cleanly when ascending to Scarif orbit so orbital view stays unobstructed
	float alt_fade = 1.0 - smoothstep(320.0, 620.0, CAMERA_POSITION_WORLD.y);
	if (alt_fade < 0.01) {
		discard;
	}
	float y = clamp(1.0 - UV.y, 0.0, 1.0);
	// Soft horizon mist Gaussian bell peaking smoothly near sea-level horizon with ZERO visible top cut!
	float band = exp(-pow((y - 0.18) / 0.24, 2.0)) * smoothstep(0.0, 0.08, y) * (1.0 - smoothstep(0.72, 0.98, y));
	float drift = hv_noise(vec2(UV.x * 14.0 + u_time * 0.012, y * 3.8));
	float wisp = 0.78 + 0.22 * drift;
	vec3 view_dir = normalize(v_world - CAMERA_POSITION_WORLD);
	vec3 ld = normalize(sun_dir);
	float sun_mie = pow(max(dot(view_dir, ld), 0.0), 4.5) * 0.30;
	vec3 col = horizon_col + sun_glow_col * sun_mie;
	float a = clamp(band * wisp * opacity * alt_fade, 0.0, 0.55);
	if (a < 0.008) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const BEACON_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glow_col : source_color = vec3(1.0, 0.18, 0.08);
uniform float pulse = 1.0;

void vertex() {
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 fwd_w = normalize(cam_pos - inst_pos);
	vec3 ref_up = abs(fwd_w.y) > 0.98 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 d = UV * 2.0 - vec2(1.0);
	float r = length(d);
	if (r > 1.0) {
		discard;
	}
	float core = exp(-r * r * 14.0);
	float halo = exp(-r * r * 3.8) * 0.55;
	float intensity = (core + halo) * pulse;
	ALBEDO = glow_col * (1.8 * intensity);
	ALPHA = clamp(intensity, 0.0, 1.0);
}
"""

static var _cached_reef_map_tex: ImageTexture = null
static var _cached_palm_mesh: ArrayMesh = null
static var _cached_rock_mesh: ArrayMesh = null

var _sand_mat: ShaderMaterial = null
var _veil_mat: ShaderMaterial = null
var _beacon_mats: Array[ShaderMaterial] = []
var _elapsed: float = 0.0
var _stats: Dictionary = {}


static func apply_to_scene(battle_root: Node3D, surface_root: Node3D, water_fx: Node3D) -> ScarifSurfaceOverhaul:
	if surface_root == null or not is_instance_valid(surface_root):
		return null
	var existing: Node = surface_root.get_node_or_null("ScarifSurfaceOverhaul")
	if existing != null and is_instance_valid(existing):
		existing.queue_free()
	var director := ScarifSurfaceOverhaul.new()
	director.name = "ScarifSurfaceOverhaul"
	surface_root.add_child(director)
	director._execute_overhaul(battle_root, surface_root, water_fx)
	return director


func get_overhaul_stats() -> Dictionary:
	return _stats.duplicate(true)


func _is_mobile_gfx() -> bool:
	var cfx: Node = get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("is_mobile_gfx"):
		return bool(cfx.call("is_mobile_gfx"))
	var sq: Node = get_node_or_null("/root/SquadronState")
	if sq != null and sq.has_method("is_mobile_mode"):
		return bool(sq.call("is_mobile_mode"))
	return OS.has_feature("android") or OS.has_feature("ios")


func _get_scarif_sun_dir() -> Vector3:
	var cfx: Node = get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("get_theater_profile"):
		var prof_v: Variant = cfx.call("get_theater_profile", "scarif")
		if prof_v is Dictionary:
			var s_v: Variant = (prof_v as Dictionary).get("sun_dir", DEFAULT_SUN_DIR)
			if s_v is Vector3 and (s_v as Vector3).length_squared() > 0.001:
				return (s_v as Vector3).normalized()
	return DEFAULT_SUN_DIR.normalized()


func _get_scarif_horizon_col() -> Color:
	var cfx: Node = get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("get_theater_profile"):
		var prof_v: Variant = cfx.call("get_theater_profile", "scarif")
		if prof_v is Dictionary:
			var h_v: Variant = (prof_v as Dictionary).get("horizon_col", DEFAULT_HORIZON_COL)
			if h_v is Color:
				return h_v as Color
	return DEFAULT_HORIZON_COL


# On desktop sea and beach leave the haze to the environment, so both fade into the same horizon.
func _load_haze_shader(path: String) -> Shader:
	var src := ResourceLoader.load(path) as Shader
	if src == null or _is_mobile_gfx():
		return src
	var sh := Shader.new()
	sh.code = CinemaFX.with_engine_haze(src.code)
	return sh


func _sample_island_y(battle_root: Node3D, wx: float, wz: float, water_y: float) -> float:
	if battle_root != null and is_instance_valid(battle_root) and battle_root.has_method("_sample_scarif_island_y"):
		return float(battle_root.call("_sample_scarif_island_y", wx, wz))
	return water_y - 4.0


func _execute_overhaul(battle_root: Node3D, surface_root: Node3D, water_fx: Node3D) -> void:
	var is_mob: bool = _is_mobile_gfx()
	var water_y: float = DEFAULT_WATER_Y
	var citadel_xz: Vector2 = DEFAULT_CITADEL_XZ
	var terrain_center: Vector2 = DEFAULT_TERRAIN_CENTER
	var terrain_size: float = DEFAULT_TERRAIN_SIZE
	var sun_dir: Vector3 = _get_scarif_sun_dir()
	var horizon_col: Color = _get_scarif_horizon_col()

	if battle_root != null and is_instance_valid(battle_root):
		var wy_v: Variant = battle_root.get("SCARIF_WATER_Y")
		if wy_v is float or wy_v is int:
			water_y = float(wy_v)
		var cx_v: Variant = battle_root.get("SCARIF_CITADEL_XZ")
		if cx_v is Vector2:
			citadel_xz = cx_v as Vector2
		var tc_v: Variant = battle_root.get("SCARIF_TERRAIN_CENTER")
		if tc_v is Vector2:
			terrain_center = tc_v as Vector2
		var ts_v: Variant = battle_root.get("SCARIF_TERRAIN_SIZE")
		if ts_v is float or ts_v is int:
			terrain_size = float(ts_v)

	# 1. Bake or reuse high-res 256x256 RGB8 Reef + Shore/Structure SDF Bathymetry Texture
	var reef_tex: ImageTexture = _build_reef_map_texture(battle_root, water_fx, water_y, citadel_xz, terrain_center, terrain_size)

	# 2. Upgrade Lagoon Ocean (NearGerstnerOcean + FarHorizonOcean)
	var water_ok: bool = _upgrade_lagoon_ocean(water_fx, reef_tex, water_y, citadel_xz, terrain_center, terrain_size, sun_dir, horizon_col, is_mob)

	# 3. Upgrade Archipelago Island Terrain (Wet/Dry Coral Sand & Dappled Jungle Floor)
	var terrain_ok: bool = _upgrade_island_terrain(surface_root, water_y, citadel_xz, sun_dir, horizon_col)

	# 4. Upgrade Citadel Tower -> Film-Reference Dark Brutalist AAA GLB + Dark Imperial Architecture Polish
	var arch_stats: Dictionary = _upgrade_scarif_architecture(surface_root, water_y, citadel_xz, horizon_col, is_mob)

	# 5. Populate Dense Multi-Layer Maldives Tropical Palm Jungle Canopies + Coastal Reef Rocks
	var palm_count: int = _build_dense_tropical_jungle(battle_root, surface_root, water_y, citadel_xz, is_mob)
	var rock_count: int = _build_coastal_reef_rocks(battle_root, surface_root, water_y, citadel_xz, is_mob)

	# 6. Feather-soft mist veil at the horizon (phones only, desktop has real haze there)
	if is_mob:
		_build_tropical_horizon_veil(surface_root, water_y, sun_dir, horizon_col)

	_stats = {
		"water_upgraded": water_ok,
		"terrain_upgraded": terrain_ok,
		"citadel_aaa_replaced": bool(arch_stats.get("citadel_replaced", false)),
		"arch_nodes_polished": int(arch_stats.get("polished_nodes", 0)),
		"palm_clusters": palm_count,
		"reef_rock_clusters": rock_count,
		"mobile_mode": is_mob,
	}


# ---------------------------------------------------------------------------
# 1. High-Res 256x256 RGB8 Bathymetry + Coastal/Structure Distance Field Map
# ---------------------------------------------------------------------------

func _build_reef_map_texture(
	battle_root: Node3D,
	water_fx: Node3D,
	water_y: float,
	citadel_xz: Vector2,
	terrain_center: Vector2,
	terrain_size: float
) -> ImageTexture:
	if _cached_reef_map_tex != null:
		return _cached_reef_map_tex

	var res: int = 256
	var half: float = terrain_size * 0.5
	var cell_m: float = terrain_size / float(res - 1)
	var rel_h := PackedFloat32Array()
	rel_h.resize(res * res)

	# Try fast upsampling from WaterLightningFX's already-baked 181x181 bathymetry image first
	var src_img: Image = null
	if water_fx != null and is_instance_valid(water_fx):
		var near_m: Variant = water_fx.get("_near_mat")
		if near_m is ShaderMaterial:
			var btex: Variant = (near_m as ShaderMaterial).get_shader_parameter("scarif_bathymetry_tex")
			if btex is Texture2D:
				src_img = (btex as Texture2D).get_image()

	if src_img != null and not src_img.is_empty():
		var sw: int = src_img.get_width()
		var sh: int = src_img.get_height()
		for iz in range(res):
			var fy: float = (float(iz) / float(res - 1)) * float(sh - 1)
			var y0: int = clampi(int(floorf(fy)), 0, sh - 1)
			var y1: int = clampi(y0 + 1, 0, sh - 1)
			var ty: float = fy - float(y0)
			var row_o: int = iz * res
			for ix in range(res):
				var fx: float = (float(ix) / float(res - 1)) * float(sw - 1)
				var x0: int = clampi(int(floorf(fx)), 0, sw - 1)
				var x1: int = clampi(x0 + 1, 0, sw - 1)
				var tx: float = fx - float(x0)
				var r00: float = src_img.get_pixel(x0, y0).r
				var r10: float = src_img.get_pixel(x1, y0).r
				var r01: float = src_img.get_pixel(x0, y1).r
				var r11: float = src_img.get_pixel(x1, y1).r
				var r_val: float = lerpf(lerpf(r00, r10, tx), lerpf(r01, r11, tx), ty)
				rel_h[row_o + ix] = r_val * 18.0 - 9.0
	else:
		# Direct sample fallback at 128x128 upsampled to 256x256
		var lo_n: int = 128
		var lo_h := PackedFloat32Array()
		lo_h.resize(lo_n * lo_n)
		for iz in range(lo_n):
			var wz: float = terrain_center.y - half + (float(iz) / float(lo_n - 1)) * terrain_size
			for ix in range(lo_n):
				var wx: float = terrain_center.x - half + (float(ix) / float(lo_n - 1)) * terrain_size
				lo_h[iz * lo_n + ix] = _sample_island_y(battle_root, wx, wz, water_y) - water_y
		for iz in range(res):
			var fy: float = (float(iz) / float(res - 1)) * float(lo_n - 1)
			var y0: int = clampi(int(floorf(fy)), 0, lo_n - 1)
			var y1: int = clampi(y0 + 1, 0, lo_n - 1)
			var ty: float = fy - float(y0)
			for ix in range(res):
				var fx: float = (float(ix) / float(res - 1)) * float(lo_n - 1)
				var x0: int = clampi(int(floorf(fx)), 0, lo_n - 1)
				var x1: int = clampi(x0 + 1, 0, lo_n - 1)
				var tx: float = fx - float(x0)
				rel_h[iz * res + ix] = lerpf(
					lerpf(lo_h[y0 * lo_n + x0], lo_h[y0 * lo_n + x1], tx),
					lerpf(lo_h[y1 * lo_n + x0], lo_h[y1 * lo_n + x1], tx),
					ty
				)

	# Build 2D Chamfer Distance Transform (in meters) from ALL island shorelines, Citadel Podium & Causeway piers!
	var dist_m := PackedFloat32Array()
	dist_m.resize(res * res)
	var big_d: float = 9999.0
	for iz in range(res):
		var wz: float = terrain_center.y - half + float(iz) * cell_m
		var row_o: int = iz * res
		for ix in range(res):
			var wx: float = terrain_center.x - half + float(ix) * cell_m
			var is_solid: bool = rel_h[row_o + ix] >= -0.08
			if not is_solid:
				# Stamp Citadel Podium fortress wall (r ~ 152m)
				var d_cit: float = Vector2(wx - citadel_xz.x, wz - citadel_xz.y).length()
				if d_cit <= 154.0:
					is_solid = true
			if not is_solid:
				# Stamp 4 Causeway pylon piers & Landing Pad seawalls for breaking whitewater around piers
				for pad_d in SCARIF_PADS_REF:
					var px: float = float(pad_d["px"])
					var pz: float = float(pad_d["pz"])
					if absf(wx - px) <= float(pad_d["pw"]) * 0.54 and absf(wz - pz) <= float(pad_d["pd"]) * 0.54:
						is_solid = true
						break
					var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
					var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
					var dv := p1 - p0
					var l2: float = maxf(1.0, dv.length_squared())
					var t: float = clampf((Vector2(wx, wz) - p0).dot(dv) / l2, 0.0, 1.0)
					if Vector2(wx, wz).distance_to(p0 + dv * t) <= 9.5:
						is_solid = true
						break
			dist_m[row_o + ix] = 0.0 if is_solid else big_d

	var diag_m: float = cell_m * 1.41421356
	# Forward Chamfer sweep
	for iz in range(res):
		var row_o: int = iz * res
		var prev_o: int = (iz - 1) * res
		for ix in range(res):
			var d: float = dist_m[row_o + ix]
			if d <= 0.0:
				continue
			if ix > 0:
				d = minf(d, dist_m[row_o + ix - 1] + cell_m)
			if iz > 0:
				d = minf(d, dist_m[prev_o + ix] + cell_m)
				if ix > 0:
					d = minf(d, dist_m[prev_o + ix - 1] + diag_m)
				if ix < res - 1:
					d = minf(d, dist_m[prev_o + ix + 1] + diag_m)
			dist_m[row_o + ix] = d

	# Backward Chamfer sweep
	for iz in range(res - 1, -1, -1):
		var row_o: int = iz * res
		var next_o: int = (iz + 1) * res
		for ix in range(res - 1, -1, -1):
			var d: float = dist_m[row_o + ix]
			if d <= 0.0:
				continue
			if ix < res - 1:
				d = minf(d, dist_m[row_o + ix + 1] + cell_m)
			if iz < res - 1:
				d = minf(d, dist_m[next_o + ix] + cell_m)
				if ix > 0:
					d = minf(d, dist_m[next_o + ix - 1] + diag_m)
				if ix < res - 1:
					d = minf(d, dist_m[next_o + ix + 1] + diag_m)
			dist_m[row_o + ix] = d

	var rgb := PackedByteArray()
	rgb.resize(res * res * 3)
	for iz in range(res):
		var wz_c: float = terrain_center.y - half + float(iz) * cell_m
		var row_c: int = iz * res
		for ix in range(res):
			var wx_c: float = terrain_center.x - half + float(ix) * cell_m
			var idx: int = row_c + ix
			var rh: float = rel_h[idx]
			var dm: float = dist_m[idx]
			# Inner Scarif archipelago lagoon (within ~1180m of atoll center) stays vibrant shallow
			# Maldives turquoise/emerald (depth 1.2..5.8m), transitioning cleanly to deep cobalt outside!
			var atoll_r: float = Vector2(wx_c - 0.0, wz_c + 120.0).length()
			var inner_atoll: float = 1.0 - smoothstep(920.0, 1520.0, atoll_r)
			var eff_rh: float = rh
			if eff_rh < -0.25:
				var outer_depth: float = lerpf(1.4, 12.0, smoothstep(18.0, 220.0, dm))
				var inner_depth: float = lerpf(0.85, 5.4, smoothstep(14.0, 260.0, dm))
				var target_d: float = lerpf(outer_depth, inner_depth, inner_atoll)
				eff_rh = -lerpf(-eff_rh, target_d, smoothstep(12.0, 85.0, dm) * 0.78)
			var r_b: int = clampi(int(roundf(((eff_rh + 12.0) / 24.0) * 255.0)), 0, 255)
			var g_b: int = clampi(int(roundf((dm / 180.0) * 255.0)), 0, 255)
			var shelf: float = clampf(maxf(1.0 - smoothstep(24.0, 240.0, dm), inner_atoll * 0.85), 0.0, 1.0)
			var b_b: int = clampi(int(roundf(shelf * 255.0)), 0, 255)
			var o: int = idx * 3
			rgb[o] = r_b
			rgb[o + 1] = g_b
			rgb[o + 2] = b_b

	var out_img := Image.create_from_data(res, res, false, Image.FORMAT_RGB8, rgb)
	_cached_reef_map_tex = ImageTexture.create_from_image(out_img)
	return _cached_reef_map_tex


# ---------------------------------------------------------------------------
# 2. Lagoon Water Upgrade (Preserves 100% of WaterLightningFX Runtime Sync!)
# ---------------------------------------------------------------------------

func _upgrade_lagoon_ocean(
	water_fx: Node3D,
	reef_tex: ImageTexture,
	water_y: float,
	citadel_xz: Vector2,
	terrain_center: Vector2,
	terrain_size: float,
	sun_dir: Vector3,
	horizon_col: Color,
	is_mob: bool
) -> bool:
	if water_fx == null or not is_instance_valid(water_fx):
		return false
	if not ResourceLoader.exists(WATER_SHADER_PATH):
		return false
	var w_sh := _load_haze_shader(WATER_SHADER_PATH)
	if w_sh == null:
		return false

	var near_mat_v: Variant = water_fx.get("_near_mat")
	var far_mat_v: Variant = water_fx.get("_far_mat")
	var ok := false

	var cw_arr: Array[Vector4] = []
	for pd in SCARIF_PADS_REF:
		cw_arr.append(Vector4(float(pd["cx0"]), float(pd["cz0"]), float(pd["cx1"]), float(pd["cz1"])))

	if near_mat_v is ShaderMaterial:
		var nm := near_mat_v as ShaderMaterial
		nm.shader = w_sh
		nm.set_shader_parameter("is_far_ocean", 0.0)
		nm.set_shader_parameter("deep_col", Color(0.014, 0.175, 0.380))
		nm.set_shader_parameter("mid_reef_col", Color(0.025, 0.445, 0.595))
		nm.set_shader_parameter("shallow_col", Color(0.065, 0.725, 0.720))
		nm.set_shader_parameter("sandbar_col", Color(0.440, 0.910, 0.855))
		nm.set_shader_parameter("coral_patch_col", Color(0.018, 0.255, 0.305))
		nm.set_shader_parameter("foam_col", Color(0.965, 0.990, 1.0))
		nm.set_shader_parameter("haze_col", horizon_col)
		nm.set_shader_parameter("sky_zenith_col", Color(0.055, 0.330, 0.800))
		nm.set_shader_parameter("sky_mid_col", Color(0.240, 0.625, 0.940))
		nm.set_shader_parameter("sun_dir", sun_dir)
		nm.set_shader_parameter("water_y", water_y)
		nm.set_shader_parameter("citadel_xz", citadel_xz)
		nm.set_shader_parameter("causeway_segs", cw_arr)
		nm.set_shader_parameter("near_extent", 2400.0)
		nm.set_shader_parameter("bathy_center_xz", terrain_center)
		nm.set_shader_parameter("bathy_size", terrain_size)
		nm.set_shader_parameter("mobile_mode", 1.0 if is_mob else 0.0)
		if reef_tex != null:
			nm.set_shader_parameter("scarif_reef_map_tex", reef_tex)
			nm.set_shader_parameter("has_reef_map", 1.0)
		ok = true

	if far_mat_v is ShaderMaterial:
		var fm := far_mat_v as ShaderMaterial
		fm.shader = w_sh
		fm.set_shader_parameter("is_far_ocean", 1.0)
		fm.set_shader_parameter("deep_col", Color(0.014, 0.175, 0.380))
		fm.set_shader_parameter("mid_reef_col", Color(0.025, 0.445, 0.595))
		fm.set_shader_parameter("shallow_col", Color(0.065, 0.725, 0.720))
		fm.set_shader_parameter("sandbar_col", Color(0.440, 0.910, 0.855))
		fm.set_shader_parameter("coral_patch_col", Color(0.018, 0.255, 0.305))
		fm.set_shader_parameter("foam_col", Color(0.965, 0.990, 1.0))
		fm.set_shader_parameter("haze_col", horizon_col)
		fm.set_shader_parameter("sky_zenith_col", Color(0.055, 0.330, 0.800))
		fm.set_shader_parameter("sky_mid_col", Color(0.240, 0.625, 0.940))
		fm.set_shader_parameter("sun_dir", sun_dir)
		fm.set_shader_parameter("water_y", water_y)
		fm.set_shader_parameter("citadel_xz", citadel_xz)
		fm.set_shader_parameter("causeway_segs", cw_arr)
		fm.set_shader_parameter("near_half_size", 2396.0)
		fm.set_shader_parameter("bathy_center_xz", terrain_center)
		fm.set_shader_parameter("bathy_size", terrain_size)
		fm.set_shader_parameter("mobile_mode", 1.0 if is_mob else 0.0)
		if reef_tex != null:
			fm.set_shader_parameter("scarif_reef_map_tex", reef_tex)
			fm.set_shader_parameter("has_reef_map", 1.0)

	if reef_tex != null and water_fx.has_method("set_scarif_reef_map"):
		water_fx.call("set_scarif_reef_map", reef_tex, terrain_center, terrain_size)

	return ok


# ---------------------------------------------------------------------------
# 3. Island Terrain Shader Upgrade (Wet/Dry Coral Sand + Dappled Jungle Floor)
# ---------------------------------------------------------------------------

func _upgrade_island_terrain(
	surface_root: Node3D,
	water_y: float,
	citadel_xz: Vector2,
	sun_dir: Vector3,
	horizon_col: Color
) -> bool:
	var terr := surface_root.get_node_or_null("ScarifArchipelagoTerrain") as MeshInstance3D
	if terr == null or not ResourceLoader.exists(SAND_SHADER_PATH):
		return false
	var s_sh := _load_haze_shader(SAND_SHADER_PATH)
	if s_sh == null:
		return false
	var smat := ShaderMaterial.new()
	smat.shader = s_sh
	smat.set_shader_parameter("water_y", water_y)
	smat.set_shader_parameter("sun_dir", sun_dir)
	smat.set_shader_parameter("horizon_col", horizon_col)
	smat.set_shader_parameter("citadel_xz", citadel_xz)
	var pad_arr: Array[Vector4] = []
	for pd in SCARIF_PADS_REF:
		pad_arr.append(Vector4(float(pd["px"]), float(pd["pz"]), float(pd["pw"]) * 0.56, float(pd["pd"]) * 0.56))
	smat.set_shader_parameter("pad_zones", pad_arr)
	smat.set_shader_parameter("u_time", 0.0)
	var sc_dry_a: String = "res://assets/terrain/scan_coast_sand_01_alb.jpg"
	var sc_wet_a: String = "res://assets/terrain/scan_damp_beach_sand_alb.jpg"
	if ResourceLoader.exists(sc_dry_a) and ResourceLoader.exists(sc_wet_a):
		smat.set_shader_parameter("dry_sand_alb_tex", ResourceLoader.load(sc_dry_a))
		if ResourceLoader.exists("res://assets/terrain/scan_coast_sand_01_n.jpg"):
			smat.set_shader_parameter("dry_sand_nrm_tex", ResourceLoader.load("res://assets/terrain/scan_coast_sand_01_n.jpg"))
		smat.set_shader_parameter("wet_sand_alb_tex", ResourceLoader.load(sc_wet_a))
		if ResourceLoader.exists("res://assets/terrain/scan_damp_beach_sand_n.jpg"):
			smat.set_shader_parameter("wet_sand_nrm_tex", ResourceLoader.load("res://assets/terrain/scan_damp_beach_sand_n.jpg"))
		if ResourceLoader.exists("res://assets/terrain/scan_damp_beach_sand_r.jpg"):
			smat.set_shader_parameter("wet_sand_rgh_tex", ResourceLoader.load("res://assets/terrain/scan_damp_beach_sand_r.jpg"))
		smat.set_shader_parameter("has_scan_sand", 1.0)
	terr.material_override = smat
	_sand_mat = smat
	return true


# ---------------------------------------------------------------------------
# 4. Hero Dark Brutalist Citadel AAA Tower + Imperial Architecture PBR Polish
# ---------------------------------------------------------------------------

func _calc_node_aabb(node: Node3D) -> AABB:
	var has_b := false
	var acc := AABB()
	var stk: Array = [[node, Transform3D.IDENTITY]]
	while not stk.is_empty():
		var item: Array = stk.pop_back()
		var cur: Node = item[0] as Node
		var xf: Transform3D = item[1] as Transform3D
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma: AABB = xf * mi.mesh.get_aabb()
				if not has_b:
					acc = ma
					has_b = true
				else:
					acc = acc.merge(ma)
		for ch in cur.get_children():
			if ch is Node3D:
				stk.append([ch, xf * (ch as Node3D).transform])
	return acc


func _polish_film_citadel_pbr(node: Node) -> void:
	var stk: Array[Node] = [node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if sm.normal_enabled:
							sm.normal_scale = maxf(sm.normal_scale, 1.05)
						mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stk.append(ch)


func _instantiate_citadel_film_glb(glb_path: String, target_height: float) -> Node3D:
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		return null
	var root_n := Node3D.new()
	var sub := packed.instantiate() as Node3D
	if sub == null:
		return null
	root_n.add_child(sub)
	var aabb := _calc_node_aabb(sub)
	var max_d: float = maxf(0.01, maxf(aabb.size.x, maxf(aabb.size.y, aabb.size.z)))
	var sc: float = target_height / max_d
	sub.scale = Vector3(sc, sc, sc)
	sub.position = Vector3.ZERO
	_polish_film_citadel_pbr(sub)
	root_n.set_meta("model_node", sub)
	return root_n


func _instantiate_scaled_glb(glb_path: String, target_max_dim: float, yaw_deg: float) -> Node3D:
	var ship_cat: Node = get_node_or_null("/root/ShipCatalog")
	if ship_cat != null and ship_cat.has_method("instantiate_glb"):
		var inst_v: Variant = ship_cat.call("instantiate_glb", glb_path, target_max_dim, yaw_deg, false)
		if inst_v is Node3D:
			return inst_v as Node3D
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		return null
	var root_n := Node3D.new()
	var sub := packed.instantiate() as Node3D
	if sub == null:
		return null
	root_n.add_child(sub)
	var aabb := _calc_node_aabb(sub)
	var max_d: float = maxf(0.01, maxf(aabb.size.x, maxf(aabb.size.y, aabb.size.z)))
	var sc: float = target_max_dim / max_d
	sub.scale = Vector3(sc, sc, sc)
	root_n.rotation.y = deg_to_rad(yaw_deg)
	return root_n


func _apply_dark_brutalist_pbr(node: Node3D, tint: Color, metal_floor: float, rough_bias: float, enable_shadow: bool) -> void:
	var stk: Array[Node] = [node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if enable_shadow:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						if sm.emission_enabled and sm.emission_energy_multiplier > 0.65:
							continue
						var c: Color = sm.albedo_color
						sm.albedo_color = Color(
							clampf(c.r * tint.r, 0.08, 1.0),
							clampf(c.g * tint.g, 0.09, 1.0),
							clampf(c.b * tint.b, 0.10, 1.0),
							c.a
						)
						sm.metallic = maxf(sm.metallic, metal_floor)
						sm.roughness = clampf(sm.roughness + rough_bias, 0.28, 0.88)
						mi.set_surface_override_material(s, sm)
					elif mat is ShaderMaterial:
						# Handle spires that received _apply_distant_atmo_ship ShaderMaterial!
						var base_m := mi.mesh.surface_get_material(s)
						if base_m is StandardMaterial3D:
							var sm2 := (base_m as StandardMaterial3D).duplicate() as StandardMaterial3D
							var c2: Color = sm2.albedo_color
							sm2.albedo_color = Color(
								clampf(c2.r * tint.r, 0.14, 0.90),
								clampf(c2.g * tint.g, 0.16, 0.92),
								clampf(c2.b * tint.b, 0.18, 0.95),
								c2.a
							)
							sm2.metallic = maxf(sm2.metallic, metal_floor)
							sm2.roughness = clampf(sm2.roughness + rough_bias, 0.34, 0.84)
							mi.set_surface_override_material(s, sm2)
						else:
							var fb := StandardMaterial3D.new()
							fb.albedo_color = Color(0.24, 0.28, 0.34)
							fb.metallic = metal_floor
							fb.roughness = 0.52
							mi.set_surface_override_material(s, fb)
		for ch in cur.get_children():
			stk.append(ch)


func _apply_misty_horizon_spire_pbr(node: Node3D, horizon_col: Color, mist_w: float) -> void:
	var stk: Array[Node] = [node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var sm := StandardMaterial3D.new()
					# Moody misty dark-slate distant Imperial silhouette (never bright chalk-white!)
					var dark_gunmetal := Color(0.16, 0.21, 0.27)
					var soft_mist := Color(horizon_col.r * 0.66, horizon_col.g * 0.72, horizon_col.b * 0.76)
					sm.albedo_color = dark_gunmetal.lerp(soft_mist, clampf(mist_w * 0.72, 0.0, 0.65))
					sm.metallic = 0.22
					sm.roughness = 0.74
					sm.emission_enabled = true
					sm.emission = horizon_col * 0.28
					sm.emission_energy_multiplier = mist_w * 0.14
					mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stk.append(ch)


func _attach_citadel_beacons(cit_node: Node3D) -> void:
	_beacon_mats.clear()
	var sh := Shader.new()
	sh.code = BEACON_GLOW_SHADER
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	var host: Node3D = cit_node
	if cit_node.has_meta("model_node"):
		var mn: Variant = cit_node.get_meta("model_node")
		if mn is Node3D and is_instance_valid(mn):
			host = mn as Node3D
	# Two crimson aviation warning beacons at exact glTF spire tips (Blender X,Y,Z -> glTF X,Z,-Y)
	var pts: Array[Vector3] = [
		Vector3(-11.0, 480.2, -6.5),
		Vector3(-4.8, 456.2, -14.5),
	]
	for bi in range(pts.size()):
		var bmat := ShaderMaterial.new()
		bmat.shader = sh
		bmat.set_shader_parameter("glow_col", Color(1.0, 0.18, 0.08))
		bmat.set_shader_parameter("pulse", 1.0)
		var bmi := MeshInstance3D.new()
		bmi.name = "CitadelAviationBeacon_%d" % bi
		bmi.mesh = qm
		bmi.material_override = bmat
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bmi.position = pts[bi]
		var bsz: float = 11.5 if bi == 0 else 8.5
		bmi.scale = Vector3(bsz, bsz, 1.0)
		host.add_child(bmi)
		_beacon_mats.append(bmat)


func _upgrade_scarif_architecture(
	surface_root: Node3D,
	water_y: float,
	citadel_xz: Vector2,
	horizon_col: Color,
	is_mob: bool
) -> Dictionary:
	var arch_root: Node = surface_root.get_node_or_null("ScarifArchitecture")
	var out := {"citadel_replaced": false, "polished_nodes": 0}
	if arch_root == null:
		return out

	# 1. Replace stock ScarifCitadelTower with film-accurate Rogue One scarif_citadel_tower_aaa.glb!
	#    GLB spans Y=-10.0m (underwater seawall) .. Y=0.0m (lagoon waterline) .. Y=+480.0m (summit spire),
	#    with exact world-azimuth armored causeway portal bays matching SW-0608, SW-0614, SE-0602, NE-0519.
	if ResourceLoader.exists(CITADEL_AAA_GLB):
		var old_cit: Node = arch_root.get_node_or_null("ScarifCitadelTower")
		if old_cit != null:
			old_cit.name = "ScarifCitadelTower_Old"
			old_cit.visible = false
			old_cit.queue_free()
		var new_cit: Node3D = _instantiate_citadel_film_glb(CITADEL_AAA_GLB, 490.0)
		if new_cit != null:
			new_cit.name = "ScarifCitadelTower"
			new_cit.position = Vector3(citadel_xz.x, water_y, citadel_xz.y)
			if is_mob:
				_set_shadows_recursive(new_cit, false)
			else:
				_set_shadows_recursive(new_cit, true)
			_attach_citadel_beacons(new_cit)
			arch_root.add_child(new_cit)
			out["citadel_replaced"] = true

	# 2. Apply dark weathered Imperial brutalist durasteel PBR polish across podium, causeways, bunkers & spires!
	var polished: int = 0
	for ch in arch_root.get_children():
		if not (ch is Node3D):
			continue
		var n := ch as Node3D
		var nm: String = n.name
		if nm == "ScarifCitadelPodium":
			if bool(out["citadel_replaced"]):
				# Film Citadel GLB integrates its own colossal stepped coastal bastion base & causeway portals!
				n.visible = false
			else:
				_apply_dark_brutalist_pbr(n, Color(0.42, 0.46, 0.52), 0.30, -0.06, not is_mob)
			polished += 1
		elif nm.begins_with("ScarifCauseway_"):
			_apply_dark_brutalist_pbr(n, Color(0.46, 0.50, 0.56), 0.28, -0.04, false)
			polished += 1
		elif nm.begins_with("ScarifTransitBunker_") or nm.begins_with("ScarifShoreTurret_"):
			_apply_dark_brutalist_pbr(n, Color(0.44, 0.48, 0.54), 0.32, -0.05, not is_mob)
			polished += 1
		elif nm.begins_with("ScarifLandingPad_"):
			_apply_dark_brutalist_pbr(n, Color(0.76, 0.80, 0.86), 0.22, -0.04, not is_mob)
			polished += 1
		elif nm == "ScarifCoastalSpire_Hero":
			_apply_dark_brutalist_pbr(n, Color(0.38, 0.44, 0.52), 0.36, -0.04, false)
			polished += 1
		elif nm.begins_with("ScarifHorizonSpire_"):
			_apply_misty_horizon_spire_pbr(n, horizon_col, 0.68)
			polished += 1

	out["polished_nodes"] = polished
	return out


func _set_shadows_recursive(root_n: Node, enabled: bool) -> void:
	var mode: GeometryInstance3D.ShadowCastingSetting = (
		GeometryInstance3D.SHADOW_CASTING_SETTING_ON if enabled else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	var stk: Array[Node] = [root_n]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			(cur as MeshInstance3D).cast_shadow = mode
		for ch in cur.get_children():
			stk.append(ch)


# ---------------------------------------------------------------------------
# 5. Dense Multi-Layer Maldives Tropical Jungle Canopies & Coastal Reef Rocks
# ---------------------------------------------------------------------------

func _bake_scene_to_array_mesh(root_n: Node3D) -> ArrayMesh:
	var out_m := ArrayMesh.new()
	var stk: Array = [[root_n, Transform3D.IDENTITY]]
	while not stk.is_empty():
		var item: Array = stk.pop_back()
		var cur: Node = item[0] as Node
		var xf: Transform3D = item[1] as Transform3D
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var st := SurfaceTool.new()
					st.create_from(mi.mesh, s)
					var arr: Array = st.commit_to_arrays()
					if arr.size() > Mesh.ARRAY_VERTEX and arr[Mesh.ARRAY_VERTEX] is PackedVector3Array:
						var verts: PackedVector3Array = arr[Mesh.ARRAY_VERTEX] as PackedVector3Array
						for vi in range(verts.size()):
							verts[vi] = xf * verts[vi]
						arr[Mesh.ARRAY_VERTEX] = verts
					if arr.size() > Mesh.ARRAY_NORMAL and arr[Mesh.ARRAY_NORMAL] is PackedVector3Array:
						var nrms: PackedVector3Array = arr[Mesh.ARRAY_NORMAL] as PackedVector3Array
						var n_b: Basis = xf.basis.inverse().transposed()
						for ni in range(nrms.size()):
							nrms[ni] = (n_b * nrms[ni]).normalized()
						arr[Mesh.ARRAY_NORMAL] = nrms
					var surf_idx: int = out_m.get_surface_count()
					out_m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
					var mat: Material = mi.get_active_material(s)
					if mat != null:
						out_m.surface_set_material(surf_idx, mat)
		for ch in cur.get_children():
			if ch is Node3D:
				stk.append([ch, xf * (ch as Node3D).transform])
	return out_m


func _load_baked_mesh(glb_path: String) -> ArrayMesh:
	if not ResourceLoader.exists(glb_path):
		return null
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return null
	var baked: ArrayMesh = _bake_scene_to_array_mesh(inst)
	inst.queue_free()
	return baked if (baked != null and baked.get_surface_count() > 0) else null


func _is_clear_for_foliage_or_rock(wx: float, wz: float, citadel_xz: Vector2, extra_margin: float = 0.0) -> bool:
	var pt := Vector2(wx, wz)
	if pt.distance_to(citadel_xz) < 216.0 + extra_margin:
		return false
	if pt.distance_to(Vector2(-640.0, -430.0)) < 88.0 + extra_margin:
		return false
	for pad_d in SCARIF_PADS_REF:
		var px: float = float(pad_d["px"])
		var pz: float = float(pad_d["pz"])
		if absf(wx - px) < float(pad_d["pw"]) * 0.72 + extra_margin and absf(wz - pz) < float(pad_d["pd"]) * 0.72 + extra_margin:
			return false
		var p0 := Vector2(float(pad_d["cx0"]), float(pad_d["cz0"]))
		var p1 := Vector2(float(pad_d["cx1"]), float(pad_d["cz1"]))
		var dv := p1 - p0
		var t: float = clampf((pt - p0).dot(dv) / maxf(1.0, dv.length_squared()), 0.0, 1.0)
		if pt.distance_to(p0 + dv * t) < 35.0 + extra_margin:
			return false
	for tp in SHORE_TURRETS_REF:
		if pt.distance_to(tp as Vector2) < 32.0 + extra_margin:
			return false
	for wc in WALKER_CORRIDORS_REF:
		var pa: Vector2 = wc[0] as Vector2
		var pb: Vector2 = wc[1] as Vector2
		var dv2 := pb - pa
		var t2: float = clampf((pt - pa).dot(dv2) / maxf(1.0, dv2.length_squared()), 0.0, 1.0)
		if pt.distance_to(pa + dv2 * t2) < float(wc[2]) + extra_margin:
			return false
	for bh in BEACHHEAD_CLEAR_PTS:
		if pt.distance_to(bh as Vector2) < 28.0 + extra_margin:
			return false
	return true


func _build_dense_tropical_jungle(
	battle_root: Node3D,
	surface_root: Node3D,
	water_y: float,
	citadel_xz: Vector2,
	is_mob: bool
) -> int:
	if _cached_palm_mesh == null:
		_cached_palm_mesh = _load_baked_mesh(PALM_AAA_GLB)
		if _cached_palm_mesh != null:
			# Warm tropical chlorophyll balance on understory ferns & fronds so foliage reads rich Maldives emerald!
			for s_i in range(_cached_palm_mesh.get_surface_count()):
				var pmat: Material = _cached_palm_mesh.surface_get_material(s_i)
				if pmat is StandardMaterial3D:
					var pm := (pmat as StandardMaterial3D).duplicate() as StandardMaterial3D
					if s_i == 2:
						pm.albedo_color = Color(0.92, 1.06, 0.64)
						pm.roughness = 0.64
					elif s_i == 1:
						pm.albedo_color = Color(0.98, 1.04, 0.80)
					if s_i > 0 and not is_mob:
						# Sunlight shines through thin leaves, so palms in front of the sun glow green instead of turning black
						pm.backlight_enabled = true
						pm.backlight = Color(0.50, 0.60, 0.25)
						pm.metallic_specular = 0.22
					_cached_palm_mesh.surface_set_material(s_i, pm)
			# The ferns under the crowns may get thinner in the distance, nobody sees them from there
			_cached_palm_mesh = LOD_CELLS_SCR.with_lods(_cached_palm_mesh, 0.5) as ArrayMesh
	if _cached_palm_mesh == null:
		return 0

	# Replace old sparse neon-lime palm groves cleanly
	var old_palms: Node = surface_root.get_node_or_null("ScarifPalmGrovesAAA")
	if old_palms != null:
		old_palms.visible = false
		old_palms.queue_free()

	var rng := RandomNumberGenerator.new()
	rng.seed = 20161216
	var xfs: Array[Transform3D] = []
	var clusters_per_rib: int = 16 if is_mob else 42

	for r in SCARIF_RIBBONS_REF:
		var ax: float = float(r[0])
		var az: float = float(r[1])
		var abx: float = float(r[2]) - ax
		var abz: float = float(r[3]) - az
		var hw: float = float(r[4])
		var seg_l: float = maxf(1.0, sqrt(abx * abx + abz * abz))
		var nx: float = -abz / seg_l
		var nz: float = abx / seg_l
		for k in range(clusters_per_rib):
			var u: float = (float(k) + rng.randf_range(0.08, 0.92)) / float(clusters_per_rib)
			# Concentrate densely across island interiors while leaving natural white coral beaches along edges!
			var perp_r: float = (rng.randf() + rng.randf() - 1.0) * hw * 0.96
			var wx: float = ax + abx * u + nx * perp_r + rng.randf_range(-10.0, 10.0)
			var wz: float = az + abz * u + nz * perp_r + rng.randf_range(-10.0, 10.0)
			if not _is_clear_for_foliage_or_rock(wx, wz, citadel_xz, 2.0):
				continue
			var wy: float = _sample_island_y(battle_root, wx, wz, water_y)
			if wy < water_y + 2.35:
				continue
			var sc_h: float = rng.randf_range(1.08, 1.72)
			var sc_w: float = sc_h * rng.randf_range(0.92, 1.16)
			var tilt_x: float = rng.randf_range(-0.06, 0.06)
			var tilt_z: float = rng.randf_range(-0.06, 0.06)
			var b := Basis().rotated(Vector3.UP, rng.randf() * TAU).rotated(Vector3.RIGHT, tilt_x).rotated(Vector3.FORWARD, tilt_z).scaled(Vector3(sc_w, sc_h, sc_w))
			xfs.append(Transform3D(b, Vector3(wx, wy - 0.35, wz)))

	if xfs.is_empty():
		return 0

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = _cached_palm_mesh
	mm.instance_count = xfs.size()
	for i in range(xfs.size()):
		mm.set_instance_transform(i, xfs[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "ScarifJungleCanopyAAA"
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mmi)
	LOD_CELLS_SCR.split(mmi, is_mob)
	return xfs.size()


func _build_coastal_reef_rocks(
	battle_root: Node3D,
	surface_root: Node3D,
	water_y: float,
	citadel_xz: Vector2,
	is_mob: bool
) -> int:
	if _cached_rock_mesh == null:
		_cached_rock_mesh = _load_baked_mesh(REEF_ROCKS_AAA_GLB)
		if _cached_rock_mesh != null:
			for s_i in range(_cached_rock_mesh.get_surface_count()):
				var rmat: Material = _cached_rock_mesh.surface_get_material(s_i)
				if rmat is StandardMaterial3D:
					var rm := (rmat as StandardMaterial3D).duplicate() as StandardMaterial3D
					rm.albedo_color = Color(0.68, 0.64, 0.56)
					rm.normal_scale = 1.65
					rm.metallic_specular = 0.30
					_cached_rock_mesh.surface_set_material(s_i, rm)
			_cached_rock_mesh = LOD_CELLS_SCR.with_lods(_cached_rock_mesh) as ArrayMesh
	if _cached_rock_mesh == null:
		return 0

	var rng := RandomNumberGenerator.new()
	rng.seed = 201691
	var target_cnt: int = 52 if is_mob else 135
	var xfs: Array[Transform3D] = []

	for _att in range(target_cnt * 12):
		if xfs.size() >= target_cnt:
			break
		var r: Array = SCARIF_RIBBONS_REF[rng.randi() % SCARIF_RIBBONS_REF.size()] as Array
		var ax: float = float(r[0])
		var az: float = float(r[1])
		var abx: float = float(r[2]) - ax
		var abz: float = float(r[3]) - az
		var hw: float = float(r[4])
		var seg_l: float = maxf(1.0, sqrt(abx * abx + abz * abz))
		var nx: float = -abz / seg_l
		var nz: float = abx / seg_l
		var u: float = rng.randf_range(0.04, 0.96)
		var side_s: float = -1.0 if (rng.randi() % 2 == 0) else 1.0
		var off: float = side_s * hw * rng.randf_range(0.74, 1.32)
		var wx: float = ax + abx * u + nx * off + rng.randf_range(-12.0, 12.0)
		var wz: float = az + abz * u + nz * off + rng.randf_range(-12.0, 12.0)
		if not _is_clear_for_foliage_or_rock(wx, wz, citadel_xz, 6.0):
			continue
		var wy: float = _sample_island_y(battle_root, wx, wz, water_y)
		# Place right along sandy tidal beaches & shallow turquoise reef ledges!
		if wy < water_y - 1.15 or wy > water_y + 2.30:
			continue
		var sc: float = rng.randf_range(0.95, 2.05)
		var sc_y: float = sc * rng.randf_range(0.72, 1.12)
		var b := Basis().rotated(Vector3.UP, rng.randf() * TAU).scaled(Vector3(sc, sc_y, sc))
		xfs.append(Transform3D(b, Vector3(wx, wy - 0.35, wz)))

	if xfs.is_empty():
		return 0

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = _cached_rock_mesh
	mm.instance_count = xfs.size()
	for i in range(xfs.size()):
		mm.set_instance_transform(i, xfs[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "ScarifReefRocksAAA"
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mmi)
	LOD_CELLS_SCR.split(mmi, is_mob)
	return xfs.size()


# ---------------------------------------------------------------------------
# 6. Feather-Soft Tropical Coastal Sea-Mist Horizon Veil
# ---------------------------------------------------------------------------

func _build_tropical_horizon_veil(
	surface_root: Node3D,
	water_y: float,
	sun_dir: Vector3,
	horizon_col: Color
) -> void:
	var cyl := CylinderMesh.new()
	cyl.top_radius = 4600.0
	cyl.bottom_radius = 4600.0
	cyl.height = 980.0
	cyl.radial_segments = 64
	cyl.rings = 4
	cyl.cap_top = false
	cyl.cap_bottom = false

	var sh := Shader.new()
	sh.code = HORIZON_VEIL_SHADER
	var vmat := ShaderMaterial.new()
	vmat.shader = sh
	vmat.set_shader_parameter("horizon_col", horizon_col)
	vmat.set_shader_parameter("sun_glow_col", Color(1.0, 0.96, 0.86))
	vmat.set_shader_parameter("sun_dir", sun_dir)
	vmat.set_shader_parameter("opacity", 0.34)
	vmat.set_shader_parameter("u_time", 0.0)

	var mi := MeshInstance3D.new()
	mi.name = "ScarifTropicalHorizonVeil"
	mi.mesh = cyl
	mi.material_override = vmat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.position = Vector3(0.0, water_y + 340.0, -160.0)
	add_child(mi)
	_veil_mat = vmat


func _process(delta: float) -> void:
	var dt: float = minf(delta, 0.05)
	_elapsed += dt
	if _sand_mat != null:
		_sand_mat.set_shader_parameter("u_time", _elapsed)
	if _veil_mat != null:
		_veil_mat.set_shader_parameter("u_time", _elapsed)
	for bi in range(_beacon_mats.size()):
		var ph: float = _elapsed * 2.6 + float(bi) * 1.45
		var pulse: float = 0.35 + 0.65 * pow(0.5 + 0.5 * sin(ph), 2.2)
		_beacon_mats[bi].set_shader_parameter("pulse", pulse)
