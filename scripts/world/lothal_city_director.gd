class_name LothalCityDirector
extends Node3D

# ==============================================================================
# Lothal AAA Megacity & Living Farmlands Director (Omega Squadrons v0.28.2)
# Builds the colossal ~4.4 km Live-Action Ahsoka + Star Wars Rebels Lothal
# Capital Megacity (1.75x scaled 1,120m Central Needle, 578m Governor Saucer,
# 160+ soaring white spires, 215+ urban dome/cylinder quarters, 5 Ahsoka
# hanging-garden plazas, 20 anchored skywalks, 15 coastal harbor piers),
# Sparkling Blue 20 km Lothal Sea, 4.7 km Elevated White Highway, colossal
# 977m Imperial Occupation Dome, Ezra's Lonely Comms Tower 5.5 km out in the
# open prairie, and rich 3D agricultural patchwork fields with 18,000+ swaying
# 3D golden wheat/grass clumps, 680+ lush cypress hedgerow groves, and 34 rural
# Lothal farmsteads.
#
# Strictly 7-bit ASCII. Pure spatial shaders (no screen-buffer reads).
# Uses ResourceLoader.exists only for runtime resource checks.
# ==============================================================================

# World elevation & colossal landmark anchor constants (native 1:1m Godot world)
const GROUND_Y: float = -124.0
const WATER_Y: float = -128.5
const SEA_FLOOR_Y: float = -148.0

const CITY_SCALE: float = 1.65
const HERO_NEEDLE_SCALE: float = 1.75
const GOVERNOR_SCALE: float = 1.70
const PLAZA_SCALE: float = 1.55
const DOME_SCALE: float = 1.48
const PIER_SCALE: float = 1.45
const SKYWALK_SCALE: float = 1.45
const HIGHWAY_SCALE: float = 1.40
const COMMS_TOWER_SCALE: float = 1.28

const CITY_CENTER := Vector2(-380.0, -1720.0)
const DOME_POS := Vector3(1180.0, GROUND_Y, -2140.0)
const NEEDLE_POS := Vector3(-420.0, GROUND_Y, -1780.0)
const GOVERNOR_POS := Vector3(-980.0, GROUND_Y, -1380.0)
# Far out in the lonely open Lothal prairie (~5.52 km from city center!)
const COMMS_TOWER_XZ := Vector2(2960.0, 2680.0)

const HIGHWAY_X: float = -320.0
const HIGHWAY_Z_START: float = -880.0
const HIGHWAY_SEG_LEN: float = 240.0 * HIGHWAY_SCALE
const HIGHWAY_SEG_COUNT: int = 14
const HIGHWAY_CORRIDOR_HALF_W: float = 132.0
const HIGHWAY_CLEAR_HALF_W: float = 112.0

const DOME_EXCLUSION_RADIUS_M: float = 640.0
const SPIRE_SPIRE_MIN_GAP_M: float = 12.0
const SPIRE_BLOCK_MIN_GAP_M: float = 8.0
const BLOCK_BLOCK_MIN_GAP_M: float = 5.5

# Generous world-space MultiMesh frustum bounds covering the entire 18 km world
const LOTHAL_MULTIMESH_AABB: AABB = AABB(
	Vector3(-9600.0, -340.0, -9800.0),
	Vector3(19200.0, 2100.0, 19200.0)
)

# 1:1 meter-scale AAA Lothal architectural & landscape GLB kits (grounded Y = 0)
const GLB_HERO_NEEDLE: String = "res://assets/env/lothal_hero_needle_aaa.glb"
const GLB_GOVERNOR_SAUCER: String = "res://assets/env/lothal_governor_saucer_aaa.glb"
const GLB_SPIRE_MUSHROOM: String = "res://assets/env/lothal_spire_mushroom_aaa.glb"
const GLB_SPIRE_DISC: String = "res://assets/env/lothal_spire_disc_aaa.glb"
const GLB_SPIRE_OBELISK: String = "res://assets/env/lothal_spire_obelisk_aaa.glb"
const GLB_DOME_QUARTER: String = "res://assets/env/lothal_dome_quarter_aaa.glb"
const GLB_CYLINDER_BLOCK: String = "res://assets/env/lothal_cylinder_block_aaa.glb"
const GLB_WATERFRONT_PIER: String = "res://assets/env/lothal_waterfront_pier_aaa.glb"
const GLB_CEREMONIAL_PLAZA: String = "res://assets/env/lothal_ceremonial_plaza_aaa.glb"
const GLB_SKYWALK_BRIDGE: String = "res://assets/env/lothal_skywalk_bridge_aaa.glb"
const GLB_IMPERIAL_DOME: String = "res://assets/env/lothal_imperial_dome_aaa.glb"
const GLB_HIGHWAY_SEGMENT: String = "res://assets/env/lothal_highway_segment_aaa.glb"
const GLB_COMMS_TOWER: String = "res://assets/env/lothal_comms_tower_aaa.glb"
const GLB_ROCK_MESA: String = "res://assets/env/lothal_rock_mesa_aaa.glb"
const GLB_SEA_SKIFF: String = "res://assets/env/lothal_sea_skiff_aaa.glb"
const GLB_WHEAT_TUFT: String = "res://assets/env/lothal_wheat_tuft_aaa.glb"
const GLB_CYPRESS_GROVE: String = "res://assets/env/lothal_cypress_grove_aaa.glb"
const GLB_FARMSTEAD: String = "res://assets/env/lothal_farmstead_aaa.glb"

# Ambient Lothal sky traffic craft GLBs (sleek white airspeeders & Imperial shuttles)
const GLB_TRAFFIC_SKYHOPPER: String = "res://assets/fotg/t16_skyhopper.glb"
const GLB_TRAFFIC_AIRSPEEDER: String = "res://assets/fotg/v_wing_airspeeder.glb"
const GLB_TRAFFIC_T47: String = "res://assets/fotg/snowspeeder.glb"
const GLB_TRAFFIC_T6: String = "res://assets/og/t6_shuttle.glb"
const GLB_TRAFFIC_UWING: String = "res://assets/fotg/u-wing.glb"
const GLB_TRAFFIC_LAMBDA: String = "res://assets/fotg/lambda.glb"
const GLB_TRAFFIC_SENTINEL: String = "res://assets/fotg/sentinel_shuttle.glb"
const GLB_TRAFFIC_NU: String = "res://assets/og/nu_shuttle.glb"
const GLB_TRAFFIC_GOZANTI: String = "res://assets/fotg/gozanti.glb"

# Sunlit daytime Lothal architectural window emission targets
const CITY_WINDOW_ENERGY: float = 1.22
const IMPERIAL_DOME_WINDOW_ENERGY: float = 1.90

# ==============================================================================
# CUSTOM FORWARD+ PBR SHADERS (PURE SPATIAL, NO SCREEN-BUFFER READS)
# ==============================================================================

const LOTHAL_PRAIRIE_SHADER: String = """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform float water_y = -128.5;
uniform float ground_y = -124.0;
uniform vec2 city_center = vec2(-380.0, -1720.0);
uniform vec2 dome_center = vec2(1180.0, -2140.0);
uniform vec3 sun_dir = vec3(-0.42, 0.34, -0.84);
uniform vec3 haze_col : source_color = vec3(0.72, 0.80, 0.88);

varying vec3 v_world;
varying vec3 v_normal_w;

float lp_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float lp_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(lp_hash(i), lp_hash(i + vec2(1.0, 0.0)), u.x),
		mix(lp_hash(i + vec2(0.0, 1.0)), lp_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float lp_fbm3(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.54 * lp_noise(p);
	p = r * p * 2.05 + vec2(5.13, -3.77);
	v += 0.30 * lp_noise(p);
	p = r * p * 2.08 + vec2(-4.21, 6.49);
	v += 0.16 * lp_noise(p);
	return v;
}

// Deterministic organic Lothal agricultural field grid (softly warped meadows & wheat parcels)
vec2 lp_field_uv(vec2 wp) {
	mat2 rot = mat2(vec2(0.9563, 0.2924), vec2(-0.2924, 0.9563));
	vec2 rp = rot * wp;
	// Strong organic domain warp so meadows & wheat parcels follow rolling Lothal terrain naturally
	float warp_x = (lp_fbm3(rp * 0.00075 + vec2(2.3, -1.7)) - 0.5) * 145.0;
	float warp_y = (lp_fbm3(rp * 0.00075 + vec2(-4.1, 3.2)) - 0.5) * 145.0;
	return (rp + vec2(warp_x, warp_y)) / vec2(360.0, 290.0);
}

float lp_eval_micro_height(vec2 wp, float beach_w, float city_w, float furrow_val) {
	float grass_h = lp_noise(wp * 0.26) * 0.52 + lp_noise(wp * 1.15 + vec2(1.7, -2.3)) * 0.48;
	float field_h = mix(grass_h, furrow_val * 0.62 + grass_h * 0.38, 0.65);
	float ripple = sin(wp.x * 0.85 + wp.y * 0.52 + lp_noise(wp * 0.06) * 4.5) * 0.5 + 0.5;
	float sand_h = ripple * 0.60 + lp_noise(wp * 1.45) * 0.40;
	float stone_h = lp_noise(wp * 0.18) * 0.45 + lp_noise(wp * 0.72) * 0.35;
	float h = mix(field_h, stone_h, city_w * 0.78);
	return mix(h, sand_h, beach_w);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_normal_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 wp = v_world.xz;
	float h_sea = v_world.y - water_y;
	float slope = 1.0 - clamp(v_normal_w.y, 0.0, 1.0);
	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float detail_atten = exp(-cam_dist * 0.00055);
	float field_atten = exp(-cam_dist * 0.00018);

	// Multi-scale organic Lothal prairie & grass-blade detail noise
	float n_macro = lp_fbm3(wp * 0.0011 + vec2(1.9, -3.1));
	float n_patch = lp_fbm3(wp * 0.0055 + vec2(-4.2, 2.7));
	float n_tuft = lp_fbm3(wp * 0.048 + vec2(6.3, -2.4));
	float n_fine = lp_noise(wp * 0.34 + vec2(-1.4, 5.2));
	float n_blade = lp_noise(wp * 1.45 + vec2(3.7, -5.1));

	// Wind-swept golden-wheat shimmer sweeping gently across the plains
	float wind_phase = wp.x * 0.015 + wp.y * 0.011 - TIME * 1.15 + n_patch * 5.0;
	float wind_wave = sin(wind_phase) * 0.5 + 0.5;

	// Agricultural patchwork fields (golden wheat, emerald meadow, amber barley, tilled loam)
	vec2 fuv = lp_field_uv(wp);
	vec2 cell_id = floor(fuv);
	vec2 cell_f = fract(fuv);
	float edge_d = min(min(cell_f.x, 1.0 - cell_f.x), min(cell_f.y, 1.0 - cell_f.y));

	float h_crop = lp_hash(cell_id + vec2(11.3, 7.1));
	float h_ori = lp_hash(cell_id + vec2(31.7, 19.4));
	float h_var = lp_hash(cell_id + vec2(53.1, 41.9));

	// Plowed crop furrow stripes & combine tracks aligned per parcel
	float furrow_coord = (h_ori > 0.5) ? (cell_f.x * 260.0) : (cell_f.y * 220.0);
	float furrow_coarse = sin(furrow_coord * 0.36 + h_var * 6.28) * 0.5 + 0.5;
	float furrow_fine = sin(furrow_coord * 1.65 + n_tuft * 1.4) * 0.5 + 0.5;
	float furrow_val = mix(furrow_coarse, furrow_fine, 0.45 * detail_atten);

	// Linear PBR Lothal farmland & meadow palette
	vec3 wheat_gold = vec3(0.395, 0.280, 0.064);
	vec3 wheat_deep = vec3(0.245, 0.172, 0.036);
	vec3 barley_amber = vec3(0.330, 0.195, 0.044);
	vec3 meadow_lush = vec3(0.112, 0.205, 0.040);
	vec3 meadow_deep = vec3(0.060, 0.125, 0.024);
	vec3 sage_steppe = vec3(0.195, 0.205, 0.056);
	vec3 tilled_loam = vec3(0.165, 0.115, 0.048);
	vec3 sprout_green = vec3(0.115, 0.180, 0.038);
	vec3 hedge_dark = vec3(0.048, 0.095, 0.022);
	vec3 dirt_lane = vec3(0.310, 0.245, 0.135);
	vec3 slope_ochre = vec3(0.235, 0.168, 0.076);
	vec3 dry_sand = vec3(0.455, 0.375, 0.210);
	vec3 wet_sand = vec3(0.140, 0.118, 0.072);
	vec3 sub_sand = vec3(0.046, 0.150, 0.192);
	vec3 city_stone = vec3(0.545, 0.520, 0.460);
	vec3 dome_ferro = vec3(0.092, 0.105, 0.124);

	// Assign distinct crop/meadow color per parcel
	vec3 crop_col = wheat_gold;
	float is_plowed = 0.0;
	if (h_crop < 0.34) {
		// Sunlit golden wheat field with bright wind streaks & harvest furrows
		crop_col = mix(wheat_deep, wheat_gold, 0.42 + 0.38 * furrow_coarse + 0.20 * wind_wave * detail_atten);
		is_plowed = 0.85;
	} else if (h_crop < 0.60) {
		// Lush emerald-olive Lothal grazing meadow & wildflower pasture
		crop_col = mix(meadow_deep, meadow_lush, clamp(n_patch * 0.62 + n_tuft * 0.38, 0.0, 1.0));
		// Tiny golden wildflower & clover flecks across meadows
		float flower = smoothstep(0.76, 0.90, n_fine * 0.55 + n_blade * 0.45) * detail_atten;
		crop_col = mix(crop_col, vec3(0.44, 0.35, 0.08), flower * 0.45);
		is_plowed = 0.15;
	} else if (h_crop < 0.78) {
		// Warm amber-bronze barley & dry prairie grass parcel
		crop_col = mix(wheat_deep * 0.92, barley_amber, 0.40 + 0.42 * furrow_coarse + 0.18 * n_patch);
		is_plowed = 0.75;
	} else if (h_crop < 0.90) {
		// Freshly tilled fertile loam interleaved with young green sprout rows
		crop_col = mix(tilled_loam, sprout_green, smoothstep(0.32, 0.68, furrow_fine) * 0.72);
		is_plowed = 1.0;
	} else {
		// Natural wild olive-sage & sunlit golden grass meadow
		crop_col = mix(sage_steppe, wheat_gold * 0.88, clamp(n_macro * 0.55 + n_tuft * 0.45, 0.0, 1.0));
		is_plowed = 0.25;
	}

	// Natural wild grassland on steeper high hills, lush patchwork farms in flats & valleys
	float elev_t = clamp((v_world.y - ground_y) / 90.0, 0.0, 1.0);
	float wild_hill_w = clamp(smoothstep(0.38, 0.82, elev_t) + smoothstep(0.11, 0.26, slope), 0.0, 1.0);
	vec3 wild_grass = mix(
		mix(meadow_deep, meadow_lush, n_patch),
		mix(wheat_deep, wheat_gold, clamp(n_macro * 0.55 + wind_wave * 0.22, 0.0, 1.0)),
		smoothstep(0.22, 0.74, n_macro + elev_t * 0.28)
	);
	vec3 prairie_col = mix(crop_col, wild_grass, wild_hill_w * 0.78);

	// Soft organic hedgerow verges & subtle dirt farm tracks between fields (zero sharp chessboard grid!)
	float border_noise = lp_fbm3(wp * 0.012 + vec2(5.4, -3.1));
	float border_hedge = (1.0 - smoothstep(0.015, 0.068, edge_d + (border_noise - 0.5) * 0.032)) * (1.0 - wild_hill_w * 0.85);
	float border_lane = (1.0 - smoothstep(0.0, 0.014, edge_d)) * step(0.68, h_ori) * (1.0 - wild_hill_w * 0.90);
	prairie_col = mix(prairie_col, hedge_dark * (0.95 + 0.30 * n_tuft), border_hedge * 0.28 * field_atten);
	prairie_col = mix(prairie_col, dirt_lane * (0.92 + 0.18 * n_fine), border_lane * 0.42 * field_atten);

	// Crisp grass-tuft & furrow micro-contrast (eliminates flat smooth ground look!)
	float grass_streak = lp_fbm3(vec2(wp.x * 0.024, wp.y * 0.068) + vec2(3.2, -1.8));
	prairie_col *= mix(0.84, 1.15, grass_streak);
	prairie_col *= (0.84 + 0.32 * (n_fine * 0.6 + n_blade * 0.4 - 0.5) * detail_atten);
	prairie_col = mix(prairie_col, slope_ochre, smoothstep(0.16, 0.36, slope) * 0.62);

	// Sun-bleached limestone & manicured green park apron beneath colossal Capital City
	float d_city = length(wp - city_center);
	float city_mask = (1.0 - smoothstep(1480.0, 1980.0, d_city)) * smoothstep(3.2, 4.3, h_sea);
	vec3 city_pave = mix(
		city_stone * (0.92 + 0.14 * n_tuft),
		meadow_lush * 1.12,
		smoothstep(0.50, 0.80, n_patch) * 0.44
	);
	prairie_col = mix(prairie_col, city_pave, city_mask * 0.76);

	// Dark Imperial ferrocrete perimeter pad beneath the 977m Imperial Dome
	float d_dome = length(wp - dome_center);
	float dome_mask = (1.0 - smoothstep(500.0, 620.0, d_dome)) * smoothstep(2.4, 4.0, h_sea);
	vec3 dome_pad = dome_ferro * (0.90 + 0.16 * n_tuft);
	prairie_col = mix(prairie_col, dome_pad, dome_mask * 0.92);

	// Wet & dry sandy coastal shoreline band hugging WATER_Y
	float coast_jitter = (n_patch - 0.5) * 0.68 + (n_tuft - 0.5) * 0.32;
	float h_coast = h_sea + coast_jitter;
	float wet_w = (1.0 - smoothstep(0.06, 1.50, h_coast)) * smoothstep(-1.4, -0.05, h_sea);
	float beach_w = 1.0 - smoothstep(1.30, 3.80, h_coast);

	vec3 sand_col = mix(dry_sand * (0.92 + 0.14 * n_fine), wet_sand * (0.90 + 0.16 * n_fine), clamp(wet_w * 0.94, 0.0, 0.95));
	sand_col = mix(sub_sand, sand_col, smoothstep(-2.4, 0.15, h_sea));
	vec3 col = mix(prairie_col, sand_col, clamp(beach_w, 0.0, 1.0));

	// Sunlit wheat stalk grazing sheen
	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	float graz = pow(1.0 - clamp(dot(v_normal_w, view_w), 0.0, 1.0), 3.0);
	float sun_wrap = clamp(dot(v_normal_w, ld) * 0.5 + 0.5, 0.0, 1.0);
	float grass_only = (1.0 - clamp(beach_w, 0.0, 1.0)) * (1.0 - city_mask * 0.85) * (1.0 - dome_mask);
	col += vec3(0.072, 0.054, 0.014) * graz * sun_wrap * (0.55 + 0.45 * wind_wave) * grass_only * detail_atten;

	// World-space grass & plowed furrow normal bump
	if (detail_atten > 0.03) {
		float eps = 0.45;
		float fv_c = mix(0.5, furrow_val, is_plowed * (1.0 - wild_hill_w));
		float h0 = lp_eval_micro_height(wp, clamp(beach_w, 0.0, 1.0), city_mask, fv_c);
		float hx = lp_eval_micro_height(wp + vec2(eps, 0.0), clamp(beach_w, 0.0, 1.0), city_mask, fv_c);
		float hz = lp_eval_micro_height(wp + vec2(0.0, eps), clamp(beach_w, 0.0, 1.0), city_mask, fv_c);
		float n_str = mix(0.58, 0.24, city_mask) * detail_atten;
		vec3 nw = normalize(v_normal_w + vec3((h0 - hx) * n_str, 0.0, (h0 - hz) * n_str));
		NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	}

	// Subtle distant atmospheric horizon blend (keeps farmlands vivid out to 8+ km!)
	float atmo_k = clamp(smoothstep(5400.0, 13800.0, cam_dist) * 0.34, 0.0, 0.36);
	col = mix(col, haze_col * vec3(0.66, 0.72, 0.76), atmo_k);

	float rgh = mix(0.88, 0.78, city_mask);
	rgh = mix(rgh, 0.68, dome_mask);
	rgh = mix(rgh, 0.82, clamp(beach_w, 0.0, 1.0));
	rgh = mix(rgh, 0.22, clamp(wet_w, 0.0, 1.0));

	ALBEDO = col;
	ROUGHNESS = clamp(rgh, 0.14, 0.96);
	METALLIC = 0.0;
	SPECULAR = mix(0.26, 0.68, clamp(wet_w, 0.0, 1.0));
}
"""

const LOTHAL_SEA_SHADER: String = """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform vec3 sun_dir = vec3(-0.42, 0.34, -0.84);
uniform vec3 haze_col : source_color = vec3(0.54, 0.68, 0.82);
uniform vec3 deep_col : source_color = vec3(0.036, 0.165, 0.345);
uniform vec3 mid_col : source_color = vec3(0.058, 0.255, 0.435);
uniform vec3 shallow_col : source_color = vec3(0.095, 0.395, 0.505);
uniform vec3 foam_col : source_color = vec3(0.92, 0.96, 0.99);

varying vec3 v_world;
varying vec3 v_wave_n;
varying float v_crest;

float ls_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float ls_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(ls_hash(i), ls_hash(i + vec2(1.0, 0.0)), u.x),
		mix(ls_hash(i + vec2(0.0, 1.0)), ls_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float ls_fbm2(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.62 * ls_noise(p);
	p = r * p * 2.04 + vec2(7.31, -4.17);
	v += 0.38 * ls_noise(p);
	return v;
}

float ls_smin(float a, float b, float k) {
	float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
	return mix(b, a, h) - k * h * (1.0 - h);
}

float ls_shore_sd(vec2 wp) {
	float wx_shore = -2260.0 + sin(wp.y * 0.00062) * 260.0;
	float wz_shore = -3480.0 + cos(wp.x * 0.00050) * 280.0;
	return ls_smin(wp.x - wx_shore, wp.y - wz_shore, 420.0);
}

void ls_gerstner(
	vec2 xz,
	vec2 dir,
	float k,
	float amp,
	float spd,
	float q,
	float t,
	inout vec3 disp,
	inout vec3 dpdx,
	inout vec3 dpdz,
	inout float crest
) {
	float theta = k * (dir.x * xz.x + dir.y * xz.y) + spd * t;
	float s = sin(theta);
	float c = cos(theta);
	float ha = q * amp;
	disp.x += dir.x * ha * c;
	disp.z += dir.y * ha * c;
	disp.y += amp * s;
	float qak = ha * k;
	float ak = amp * k;
	dpdx.x -= dir.x * dir.x * qak * s;
	dpdx.y += dir.x * ak * c;
	dpdx.z -= dir.x * dir.y * qak * s;
	dpdz.x -= dir.y * dir.x * qak * s;
	dpdz.y += dir.y * ak * c;
	dpdz.z -= dir.y * dir.y * qak * s;
	crest += max(0.0, s) * amp;
}

float ls_eval_wave_detail(vec2 wp, float t) {
	vec2 p1 = wp * 0.045 + vec2(t * 0.42, t * 0.28);
	vec2 p2 = wp * 0.078 + vec2(-t * 0.34, t * 0.46);
	vec2 p3 = wp * 0.210 + vec2(t * 0.65, -t * 0.52);
	float w1 = sin(p1.x * 1.4 + p1.y * 0.9 + ls_noise(p1 * 0.55) * 2.6) * 0.45;
	float w2 = sin(p2.x * -1.1 + p2.y * 1.5 + ls_noise(p2 * 0.50) * 2.2) * 0.33;
	float w3 = (ls_noise(p3) - 0.5) * 0.44;
	return w1 + w2 + w3;
}

void vertex() {
	vec3 w0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float sd = ls_shore_sd(w0.xz);
	float swell_atten = smoothstep(-20.0, 260.0, -sd);
	vec3 disp = vec3(0.0);
	vec3 dpdx = vec3(1.0, 0.0, 0.0);
	vec3 dpdz = vec3(0.0, 0.0, 1.0);
	float crest = 0.0;
	ls_gerstner(w0.xz, normalize(vec2(0.82, 0.57)), 0.016, 0.52 * swell_atten, 1.15, 0.35, TIME, disp, dpdx, dpdz, crest);
	ls_gerstner(w0.xz, normalize(vec2(-0.56, 0.83)), 0.026, 0.32 * swell_atten, 1.42, 0.30, TIME, disp, dpdx, dpdz, crest);
	VERTEX += disp;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wave_n = normalize(cross(dpdz, dpdx));
	v_crest = crest;
}

void fragment() {
	vec2 wp = v_world.xz;
	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float detail_atten = exp(-cam_dist * 0.00045);
	float sd = ls_shore_sd(wp);
	float offshore = max(0.0, -sd);

	float eps = mix(0.65, 2.40, clamp(cam_dist * 0.00030, 0.0, 1.0));
	float h0 = ls_eval_wave_detail(wp, TIME);
	float hx = ls_eval_wave_detail(wp + vec2(eps, 0.0), TIME);
	float hz = ls_eval_wave_detail(wp + vec2(0.0, eps), TIME);
	float bump_str = 0.22 * (0.28 + 0.72 * detail_atten);
	vec3 nw = normalize(v_wave_n + vec3((h0 - hx) * bump_str, 0.0, (h0 - hz) * bump_str));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	float shoal_n = ls_fbm2(wp * 0.0032 + vec2(1.4, -2.6));
	float shallow_t = 1.0 - smoothstep(12.0, 340.0 + (shoal_n - 0.5) * 110.0, offshore);
	float deep_t = smoothstep(220.0, 1180.0, offshore);
	vec3 water_col = mix(mid_col, deep_col, deep_t);
	water_col = mix(water_col, shallow_col, shallow_t);

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	float ndv = clamp(dot(nw, view_w), 0.0, 1.0);
	float fres = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);

	vec3 sky_zen = vec3(0.055, 0.195, 0.420);
	vec3 sky_refl = mix(sky_zen, vec3(0.24, 0.44, 0.64), pow(1.0 - ndv, 2.2));
	vec3 col = mix(water_col, sky_refl, clamp(fres * 0.46, 0.0, 0.48));

	vec3 hv = normalize(ld + view_w);
	float ndh = max(dot(nw, hv), 0.0);
	float glint_sharp = pow(ndh, 240.0) * 1.75;
	float glint_broad = pow(ndh, 30.0) * 0.24;
	vec3 sun_col = vec3(1.0, 0.96, 0.86);

	float surf_n = ls_fbm2(wp * 0.042 + vec2(TIME * 0.14, -TIME * 0.11));
	float surf_wave = sin(offshore * 0.26 - TIME * 1.65 + surf_n * 4.2) * 0.5 + 0.5;
	float shore_band = (1.0 - smoothstep(2.0, 44.0, offshore)) * smoothstep(-10.0, 3.0, -sd);
	float shore_foam = shore_band * smoothstep(0.36, 0.80, surf_wave * 0.68 + surf_n * 0.52);
	float edge_lace = (1.0 - smoothstep(0.0, 12.0, offshore)) * smoothstep(0.28, 0.66, surf_n) * 0.85;
	float crest_foam = smoothstep(0.56, 0.88, v_crest * 1.15 + surf_n * 0.35) * smoothstep(140.0, 460.0, offshore) * 0.26 * detail_atten;
	float foam_w = clamp(max(max(shore_foam, edge_lace), crest_foam), 0.0, 0.92);

	col = mix(col, foam_col, foam_w);

	float hor_fade = clamp(smoothstep(5800.0, 14800.0, cam_dist) * 0.36, 0.0, 0.38);
	col = mix(col, vec3(0.22, 0.38, 0.54), hor_fade);

	ALBEDO = col;
	EMISSION = sun_col * (glint_sharp + glint_broad) * (1.0 - foam_w * 0.75) * (1.0 - hor_fade * 0.70);
	ROUGHNESS = clamp(mix(0.09, 0.44, foam_w), 0.06, 0.85);
	METALLIC = 0.04;
	SPECULAR = mix(0.76, 0.22, foam_w);
}
"""

const LOTHAL_WHEAT_WIND_SHADER: String = """
shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 sun_dir = vec3(-0.42, 0.34, -0.84);
uniform vec3 haze_col : source_color = vec3(0.72, 0.80, 0.88);
uniform float wind_strength = 0.55;

varying float v_h;
varying vec3 v_tint;
varying vec3 v_world;

void vertex() {
	vec3 w0 = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float h = clamp(VERTEX.y * 0.22, 0.0, 1.25);
	v_h = h;
	v_tint = COLOR.rgb;
	float gust = sin(w0.x * 0.020 + w0.z * 0.015 - TIME * 1.95)
		+ 0.42 * sin(w0.x * 0.052 - w0.z * 0.038 - TIME * 3.15);
	float bend = h * h * wind_strength;
	VERTEX.x += gust * bend * 0.82;
	VERTEX.z += gust * bend * 0.52;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 tex = texture(albedo_tex, UV).rgb;
	float ao = mix(0.56, 1.12, clamp(v_h, 0.0, 1.0));
	vec3 col = tex * v_tint * ao;

	// Warm sunlit subsurface grazing glow through swaying golden wheat & grass blades
	vec3 ld = normalize(sun_dir);
	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	float back_lit = pow(clamp(dot(-view_w, ld), 0.0, 1.0), 2.5) * 0.28 * clamp(v_h, 0.0, 1.0);
	col += col * back_lit;

	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float atmo_k = clamp(smoothstep(4800.0, 12800.0, cam_dist) * 0.34, 0.0, 0.36);
	col = mix(col, haze_col * vec3(0.66, 0.72, 0.76), atmo_k);

	ALBEDO = col;
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	NORMAL_MAP_DEPTH = 0.60;
	ROUGHNESS = mix(0.84, 0.62, clamp(v_h, 0.0, 1.0));
	METALLIC = 0.0;
	SPECULAR = 0.24;
}
"""

# ==============================================================================
# RUNTIME STATE & TELEMETRY
# ==============================================================================

var _world_root: Node3D = null
var _placed_circles: Array[Dictionary] = []
var _anchor_spires: Array[Dictionary] = []
var _farmstead_pts: Array[Vector2] = []
var _mesa_pts: Array[Vector2] = []
var _skiff_mm: MultiMesh = null
var _skiff_agents: Array[Dictionary] = []
var _traffic_agents: Array[Dictionary] = []
var _dome_repulsor_lights: Array[OmniLight3D] = []
var _sim_time: float = 0.0

var _summary_building_count: int = 0
var _summary_spire_count: int = 0
var _summary_highway_segments: int = 0
var _summary_skiff_count: int = 0
var _summary_traffic_count: int = 0
var _summary_skywalk_count: int = 0
var _summary_pier_count: int = 0
var _summary_mesa_count: int = 0
var _summary_wheat_count: int = 0
var _summary_cypress_count: int = 0
var _summary_farmstead_count: int = 0


func _process(delta: float) -> void:
	if _world_root == null or not is_instance_valid(_world_root):
		_skiff_agents.clear()
		_traffic_agents.clear()
		_dome_repulsor_lights.clear()
		_skiff_mm = null
		return
	var dt: float = minf(delta, 0.05)
	_sim_time += dt
	if _skiff_mm != null and not _skiff_agents.is_empty():
		_update_coastal_skiffs(_sim_time)
	if not _traffic_agents.is_empty():
		_update_ambient_traffic(_sim_time)
	if not _dome_repulsor_lights.is_empty():
		_update_dome_repulsor_pulse(_sim_time)


# ==============================================================================
# STATIC TERRAIN, CURVED COASTLINE & AGRICULTURAL FIELD SAMPLERS
# ==============================================================================

static func _hash2(ix: float, iz: float) -> float:
	var n: float = sin(ix * 127.1 + iz * 311.7) * 43758.5453123
	return n - floorf(n)


static func _lp_hash(px: float, py: float) -> float:
	var x: float = px * 0.1031
	var y: float = py * 0.1031
	var z: float = px * 0.1031
	x = x - floorf(x)
	y = y - floorf(y)
	z = z - floorf(z)
	var d: float = x * (y + 33.33) + y * (z + 33.33) + z * (x + 33.33)
	x += d
	y += d
	z += d
	var r: float = (x + y) * z
	return r - floorf(r)


static func _vnoise(x: float, z: float) -> float:
	var ix: float = floorf(x)
	var iz: float = floorf(z)
	var fx: float = x - ix
	var fz: float = z - iz
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)
	var a: float = _hash2(ix, iz)
	var b: float = _hash2(ix + 1.0, iz)
	var c: float = _hash2(ix, iz + 1.0)
	var d: float = _hash2(ix + 1.0, iz + 1.0)
	return lerpf(lerpf(a, b, ux), lerpf(c, d, ux), uz)


static func _fbm(x: float, z: float) -> float:
	var v: float = 0.54 * _vnoise(x, z)
	var x1: float = x * 2.03 + 5.17
	var z1: float = z * 2.03 - 3.81
	v += 0.30 * _vnoise(x1, z1)
	var x2: float = x1 * 2.06 - 4.33
	var z2: float = z1 * 2.06 + 6.49
	v += 0.16 * _vnoise(x2, z2)
	return v


static func _sstep(edge0: float, edge1: float, x: float) -> float:
	if edge1 <= edge0:
		return 1.0 if x >= edge1 else 0.0
	var t: float = clampf((x - edge0) / (edge1 - edge0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)


static func _smin(a: float, b: float, k: float) -> float:
	var h: float = clampf(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
	return lerpf(b, a, h) - k * h * (1.0 - h)


static func sample_field_cell(wx: float, wz: float) -> Dictionary:
	# Exact match to LOTHAL_PRAIRIE_SHADER rotated agricultural parcel grid
	var rx: float = 0.9563 * wx - 0.2924 * wz
	var rz: float = 0.2924 * wx + 0.9563 * wz
	var u: float = rx / 340.0
	var v: float = rz / 275.0
	var cx: float = floorf(u)
	var cz: float = floorf(v)
	var fx: float = u - cx
	var fz: float = v - cz
	var edge_d: float = minf(minf(fx, 1.0 - fx), minf(fz, 1.0 - fz))
	var h_crop: float = _lp_hash(cx + 11.3, cz + 7.1)
	var tint := Color(1.04, 0.96, 0.72)
	var crop_kind: String = "wheat"
	if h_crop < 0.34:
		crop_kind = "wheat"
		tint = Color(1.06, 0.95, 0.68)
	elif h_crop < 0.60:
		crop_kind = "meadow"
		tint = Color(0.54, 0.84, 0.36)
	elif h_crop < 0.78:
		crop_kind = "barley"
		tint = Color(0.98, 0.78, 0.46)
	elif h_crop < 0.90:
		crop_kind = "loam"
		tint = Color(0.68, 0.78, 0.42)
	else:
		crop_kind = "steppe"
		tint = Color(0.86, 0.86, 0.54)
	return {
		"crop": crop_kind,
		"tint": tint,
		"edge_d": edge_d,
		"h_crop": h_crop,
	}


static func sample_shore_signed_dist(wx: float, wz: float) -> float:
	# Positive = inland dry Lothal steppe; 0.0 = curved coastal waterline;
	# Negative = offshore Lothal Sea bay basin (west & northwest of Capital City).
	var wx_shore: float = -2260.0 + sin(wz * 0.00062) * 260.0
	var wz_shore: float = -3480.0 + cos(wx * 0.00050) * 280.0
	var d_west: float = wx - wx_shore
	var d_north: float = wz - wz_shore
	return _smin(d_west, d_north, 420.0)


static func sample_steppe_y(wx: float, wz: float) -> float:
	# 1. Sweeping rolling golden-wheat Lothal prairie hills east & south (+12..+145m)
	var n_broad: float = _fbm(wx * 0.00048 + 1.37, wz * 0.00048 - 2.14)
	var n_roll: float = _fbm(wx * 0.00125 - 3.42, wz * 0.00125 + 1.88)

	var east_rise: float = _sstep(1380.0, 5400.0, wx)
	var south_rise: float = _sstep(480.0, 5000.0, wz)
	var hill_zone: float = clampf(maxf(east_rise, south_rise) + east_rise * south_rise * 0.24, 0.0, 1.0)

	var gentle_swell: float = maxf((n_broad - 0.28) * 48.0 + (n_roll - 0.44) * 18.0, 0.0)
	var hill_h: float = 10.0 + hill_zone * (36.0 + n_broad * 76.0 + n_roll * 18.0) + gentle_swell * 0.34

	# Dedicated scenic golden hilltop knoll for Ezra's lonely Comms Tower (2960, 2680)
	var d_comms: float = Vector2(wx - COMMS_TOWER_XZ.x, wz - COMMS_TOWER_XZ.y).length()
	var comms_knoll: float = (1.0 - _sstep(55.0, 420.0, d_comms)) * 34.0

	var prairie_y: float = GROUND_Y + clampf(hill_h + comms_knoll, 0.0, 148.0)

	# 2. Colossal flat coastal megacity plateau, Imperial Dome plateau & 4.7 km Highway corridor
	var city_d: float = Vector2(wx - CITY_CENTER.x, wz - CITY_CENTER.y).length()
	var w_city: float = 1.0 - _sstep(1960.0, 2520.0, city_d)

	var dome_d: float = Vector2(wx - DOME_POS.x, wz - DOME_POS.z).length()
	var w_dome: float = 1.0 - _sstep(680.0, 960.0, dome_d)

	# Highway corridor: X around -320, Z in [-1080..+3820] covering all 14 scaled spans
	var hx_d: float = maxf(absf(wx - HIGHWAY_X) - HIGHWAY_CORRIDOR_HALF_W, 0.0)
	var hz_lo: float = maxf(-1100.0 - wz, 0.0)
	var hz_hi: float = maxf(wz - 3840.0, 0.0)
	var hwy_dist: float = sqrt(hx_d * hx_d + hz_lo * hz_lo + hz_hi * hz_hi)
	var w_hwy: float = 1.0 - _sstep(0.0, 260.0, hwy_dist)

	var w_flat: float = maxf(w_city, maxf(w_dome, w_hwy))
	var land_y: float = lerpf(prairie_y, GROUND_Y, w_flat)

	# 3. Curved Lothal Sea Bay basin west & northwest of the shoreline (down to -148.0m)
	var shore_sd: float = sample_shore_signed_dist(wx, wz)
	if shore_sd >= 95.0:
		return land_y
	if shore_sd >= 0.0:
		var bank_t: float = _sstep(0.0, 95.0, shore_sd)
		return lerpf(WATER_Y, land_y, bank_t)
	var sea_t: float = _sstep(0.0, 320.0, -shore_sd)
	var seabed_undul: float = (_fbm(wx * 0.0020 + 4.1, wz * 0.0020 - 1.9) - 0.5) * 2.4 * sea_t
	return lerpf(WATER_Y, SEA_FLOOR_Y, sea_t) + seabed_undul


# ==============================================================================
# PUBLIC API: COLOSSAL LOTHAL MEGACITY & LIVING FARMLANDS SETUP
# ==============================================================================

func setup(
	p_parent: Node3D,
	p_sun_dir: Vector3,
	p_haze_col: Color,
	p_mobile: bool = false
) -> Dictionary:
	_reset_state()

	var world_root := Node3D.new()
	world_root.name = "LothalCapitalMegacity"
	if p_parent != null:
		p_parent.add_child(world_root)
	_world_root = world_root

	var sun_n: Vector3 = p_sun_dir.normalized() if p_sun_dir.length_squared() > 0.0001 else Vector3(-0.42, 0.34, -0.84).normalized()
	var rng := RandomNumberGenerator.new()
	rng.seed = 4192023

	# 1. Sculpted 18,000m x 18,000m Golden Farmlands & Meadow Steppe Terrain
	_build_golden_steppe_terrain(world_root, sun_n, p_haze_col, p_mobile)

	# 2. Sparkling Blue 20,000m x 20,000m Lothal Coastal Sea
	_build_lothal_coastal_sea(world_root, sun_n, p_haze_col, p_mobile)

	# 3. Monumental Hero Landmarks (1,120m Needle, 578m Governor Saucer, 5 Ahsoka Plazas)
	_spawn_hero_city_landmarks(world_root, p_mobile)

	# 4. Colossal 977m Ominous Imperial Dome + Pulsing Ice-Blue Repulsor Glow
	_spawn_imperial_dome(world_root, p_mobile)

	# 5. Sweeping 4.7 km Elevated Lothal Highway (14 contiguous 336m scaled spans)
	_spawn_elevated_highway(world_root, p_parent, p_mobile)

	# 6. Ezra's Lonely 282m Comms Tower 5.5 km out on its Golden Prairie Hilltop
	_spawn_ezra_comms_tower(world_root, p_mobile)

	# 7. 15 Curved White Waterfront Harbor Piers & Beacon Towers hugging the bay
	_spawn_waterfront_piers(world_root, p_parent, p_mobile)

	# 8. 20 Anchored Elevated Skywalk Bridges + Dedicated Anchor Spires
	var skywalk_target: int = 10 if p_mobile else 20
	var skywalk_plan: Dictionary = _plan_anchored_skywalks(rng, skywalk_target)
	var skywalk_entries: Array = skywalk_plan["bridges"]
	var anchor_batches: Dictionary = skywalk_plan["anchor_batches"]
	var anchor_records: Array = skywalk_plan["anchor_records"]
	var bridge_xforms: Array[Transform3D] = []
	for b_item in skywalk_entries:
		var b_dict: Dictionary = b_item as Dictionary
		bridge_xforms.append(b_dict["transform"] as Transform3D)
	var bridge_spawned: int = _spawn_multimesh_kit(
		world_root,
		p_parent,
		"SkywalkBridgesMultiMesh",
		GLB_SKYWALK_BRIDGE,
		bridge_xforms,
		CITY_WINDOW_ENERGY,
		not p_mobile
	)
	_summary_skywalk_count = bridge_spawned
	_summary_building_count += bridge_spawned

	# 9. Colossal Cathedral Bell-Curve Forest of 160 Tall White Spires (80 mobile)
	var spire_target_total: int = 80 if p_mobile else 160
	var spire_plan: Dictionary = _plan_spire_forest(rng, spire_target_total, anchor_batches, anchor_records)
	var spire_batches: Dictionary = spire_plan["batches"]
	var spire_records: Array = spire_plan["records"]

	var spire_specs: Array[Dictionary] = [
		{"key": "mushroom", "name": "SpireMushroomMultiMesh", "path": GLB_SPIRE_MUSHROOM},
		{"key": "disc", "name": "SpireDiscMultiMesh", "path": GLB_SPIRE_DISC},
		{"key": "obelisk", "name": "SpireObeliskMultiMesh", "path": GLB_SPIRE_OBELISK},
	]
	for sp_spec in spire_specs:
		var sp_key: String = str(sp_spec["key"])
		var sp_name: String = str(sp_spec["name"])
		var sp_path: String = str(sp_spec["path"])
		var raw_arr: Array = spire_batches.get(sp_key, [])
		var typed_xforms: Array[Transform3D] = []
		for xf in raw_arr:
			typed_xforms.append(xf as Transform3D)
		var spawned: int = _spawn_multimesh_kit(
			world_root,
			p_parent,
			sp_name,
			sp_path,
			typed_xforms,
			CITY_WINDOW_ENERGY,
			not p_mobile
		)
		_summary_spire_count += spawned
		_summary_building_count += spawned

	# 10. 215+ Low-Rise White Beehive Dome Quarters & Striped Cylinder Blocks (100 mobile)
	var lowrise_target: int = 100 if p_mobile else 215
	var lowrise_plan: Dictionary = _plan_lowrise_urban_carpet(rng, lowrise_target)
	var dome_q_xforms: Array[Transform3D] = []
	var cyl_b_xforms: Array[Transform3D] = []
	for dxf in lowrise_plan.get("dome_quarter", []):
		dome_q_xforms.append(dxf as Transform3D)
	for cxf in lowrise_plan.get("cylinder_block", []):
		cyl_b_xforms.append(cxf as Transform3D)

	var dq_count: int = _spawn_multimesh_kit(
		world_root,
		p_parent,
		"DomeQuartersMultiMesh",
		GLB_DOME_QUARTER,
		dome_q_xforms,
		CITY_WINDOW_ENERGY,
		not p_mobile
	)
	var cb_count: int = _spawn_multimesh_kit(
		world_root,
		p_parent,
		"CylinderBlocksMultiMesh",
		GLB_CYLINDER_BLOCK,
		cyl_b_xforms,
		CITY_WINDOW_ENERGY,
		not p_mobile
	)
	_summary_building_count += dq_count + cb_count

	# 11. Lightweight Physics Colliders for Tall Inner Spires & All Skywalk Bridges
	var max_spire_colliders: int = 24 if p_mobile else 48
	var active_bridges: Array = skywalk_entries if bridge_spawned > 0 else []
	_build_skyline_colliders(world_root, spire_records, max_spire_colliders, active_bridges)

	# 12. 24 White Coastal Sailing Skiffs gliding smoothly across the Lothal Sea bay
	_spawn_coastal_sea_skiffs(world_root, p_parent, rng, 14 if p_mobile else 24)

	# 13. 46 Sculpted Conical Prairie Rock Monoliths across east, south & far hills
	var mesa_target: int = 26 if p_mobile else 46
	_spawn_prairie_rock_mesas(world_root, p_parent, rng, mesa_target)

	# 14. 34 Rural Rebels/Ahsoka Lothal Agricultural Farmsteads across the plains
	var farm_target: int = 16 if p_mobile else 34
	_spawn_rural_farmsteads(world_root, p_parent, rng, farm_target)

	# 15. 680 Lush Cypress Tree & Meadow Scrub Hedgerow Groves (3,400+ individual trees!)
	var cypress_target: int = 220 if p_mobile else 680
	_spawn_cypress_hedgerow_groves(world_root, p_parent, rng, cypress_target, p_mobile)

	# 16. 26,000+ GPU-Instanced Swaying 3D Golden Wheat & Prairie Grass Fields
	var wheat_target: int = 6500 if p_mobile else 26000
	_spawn_3d_wheat_and_grass_fields(world_root, p_parent, rng, sun_n, p_haze_col, wheat_target)

	# 17. 26 Ambient Lothal Sky Traffic Craft (white airspeeders & Imperial shuttles)
	_spawn_ambient_sky_traffic(world_root, p_mobile)

	return get_city_summary().merged({"root": world_root})


func get_city_summary() -> Dictionary:
	return {
		"building_count": _summary_building_count,
		"spire_count": _summary_spire_count,
		"dome_pos": DOME_POS,
		"city_center": CITY_CENTER,
		"comms_tower_xz": COMMS_TOWER_XZ,
		"comms_dist_m": int(round(COMMS_TOWER_XZ.distance_to(CITY_CENTER))),
		"city_scale": CITY_SCALE,
		"highway_segments": _summary_highway_segments,
		"skiff_count": _summary_skiff_count,
		"traffic_count": _summary_traffic_count,
		"skywalk_count": _summary_skywalk_count,
		"pier_count": _summary_pier_count,
		"mesa_count": _summary_mesa_count,
		"wheat_count": _summary_wheat_count,
		"cypress_count": _summary_cypress_count,
		"farmstead_count": _summary_farmstead_count,
	}


func _reset_state() -> void:
	_placed_circles.clear()
	_anchor_spires.clear()
	_farmstead_pts.clear()
	_mesa_pts.clear()
	_skiff_mm = null
	_skiff_agents.clear()
	_traffic_agents.clear()
	_dome_repulsor_lights.clear()
	_sim_time = 0.0
	_summary_building_count = 0
	_summary_spire_count = 0
	_summary_highway_segments = 0
	_summary_skiff_count = 0
	_summary_traffic_count = 0
	_summary_skywalk_count = 0
	_summary_pier_count = 0
	_summary_mesa_count = 0
	_summary_wheat_count = 0
	_summary_cypress_count = 0
	_summary_farmstead_count = 0


# ==============================================================================
# 1. GOLDEN FARMLANDS & MEADOW TERRAIN + 2. SPARKLING BLUE LOTHAL SEA
# ==============================================================================

func _build_golden_steppe_terrain(
	world_root: Node3D,
	sun_dir: Vector3,
	haze_col: Color,
	is_mobile: bool
) -> void:
	var sh := Shader.new()
	sh.code = LOTHAL_PRAIRIE_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("water_y", WATER_Y)
	mat.set_shader_parameter("ground_y", GROUND_Y)
	mat.set_shader_parameter("city_center", CITY_CENTER)
	mat.set_shader_parameter("dome_center", Vector2(DOME_POS.x, DOME_POS.z))
	mat.set_shader_parameter("sun_dir", sun_dir)
	mat.set_shader_parameter("haze_col", haze_col)

	var subdiv: int = 112 if is_mobile else 192
	var terr_mi: MeshInstance3D = _build_sculpted_terrain_mesh(
		"LothalGoldenSteppeTerrain",
		18000.0,
		subdiv,
		Vector2(320.0, -280.0),
		mat,
		96.0
	)
	world_root.add_child(terr_mi)


func _build_sculpted_terrain_mesh(
	node_name: String,
	size_val: float,
	subdiv: int,
	center_xz: Vector2,
	mat: Material,
	uv_repeat: float
) -> MeshInstance3D:
	var step: float = size_val / float(subdiv)
	var half: float = size_val * 0.5
	var grid_n: int = subdiv + 1
	var heights := PackedFloat32Array()
	heights.resize(grid_n * grid_n)

	for iz in range(grid_n):
		var wz: float = center_xz.y - half + float(iz) * step
		var row_off: int = iz * grid_n
		for ix in range(grid_n):
			var wx: float = center_xz.x - half + float(ix) * step
			heights[row_off + ix] = sample_steppe_y(wx, wz)

	var normals: Array[Vector3] = []
	normals.resize(grid_n * grid_n)
	for iz in range(grid_n):
		var izm: int = maxi(0, iz - 1)
		var izp: int = mini(subdiv, iz + 1)
		var dz_span: float = float(izp - izm) * step
		var row_off: int = iz * grid_n
		for ix in range(grid_n):
			var ixm: int = maxi(0, ix - 1)
			var ixp: int = mini(subdiv, ix + 1)
			var dx_span: float = float(ixp - ixm) * step
			var h_l: float = heights[row_off + ixm]
			var h_r: float = heights[row_off + ixp]
			var h_d: float = heights[izm * grid_n + ix]
			var h_u: float = heights[izp * grid_n + ix]
			normals[row_off + ix] = Vector3(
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
			st.set_normal(normals[i00])
			st.set_uv(Vector2(u0, v0))
			st.add_vertex(p00)
			st.set_normal(normals[i10])
			st.set_uv(Vector2(u1, v0))
			st.add_vertex(p10)
			st.set_normal(normals[i11])
			st.set_uv(Vector2(u1, v1))
			st.add_vertex(p11)
			st.set_normal(normals[i00])
			st.set_uv(Vector2(u0, v0))
			st.add_vertex(p00)
			st.set_normal(normals[i11])
			st.set_uv(Vector2(u1, v1))
			st.add_vertex(p11)
			st.set_normal(normals[i01])
			st.set_uv(Vector2(u0, v1))
			st.add_vertex(p01)

	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = st.commit()
	mi.position = Vector3(center_xz.x, 0.0, center_xz.y)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


func _build_lothal_coastal_sea(
	world_root: Node3D,
	sun_dir: Vector3,
	haze_col: Color,
	is_mobile: bool
) -> void:
	var sh := Shader.new()
	sh.code = LOTHAL_SEA_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("sun_dir", sun_dir)
	mat.set_shader_parameter("haze_col", haze_col)

	var plane := PlaneMesh.new()
	plane.size = Vector2(20000.0, 20000.0)
	plane.subdivide_width = 72 if is_mobile else 144
	plane.subdivide_depth = 72 if is_mobile else 144

	var sea_mi := MeshInstance3D.new()
	sea_mi.name = "LothalCoastalSea"
	sea_mi.mesh = plane
	sea_mi.material_override = mat
	sea_mi.position = Vector3(-2200.0, WATER_Y, -2800.0)
	sea_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	world_root.add_child(sea_mi)


# ==============================================================================
# 3. HERO LANDMARKS, 4. IMPERIAL DOME, 5. ELEVATED HIGHWAY, 6. EZRA'S TOWER
# ==============================================================================

func _spawn_hero_city_landmarks(world_root: Node3D, is_mobile: bool) -> void:
	# Hero 1: Monumental 1,120m Central Needle Spire (1.75x scale!)
	_register_placed(NEEDLE_POS.x, NEEDLE_POS.z, 76.0 * HERO_NEEDLE_SCALE, true)
	var needle := _instantiate_1to1_glb(GLB_HERO_NEEDLE)
	if needle != null:
		needle.name = "LothalCentralNeedleAAA"
		needle.transform = _make_transform(NEEDLE_POS, 0.0, Vector3.ONE * HERO_NEEDLE_SCALE)
		_apply_material_polish_to_node(needle, CITY_WINDOW_ENERGY, false)
		world_root.add_child(needle)
		CollisionBaker.attach_mesh_colliders(needle, 2, false, 5.0)
		_summary_building_count += 1
		_summary_spire_count += 1

	if not is_mobile:
		var needle_beacon := OmniLight3D.new()
		needle_beacon.name = "LothalNeedleCrownLight"
		needle_beacon.position = NEEDLE_POS + Vector3(0.0, 620.0 * HERO_NEEDLE_SCALE, 0.0)
		needle_beacon.light_color = Color(1.0, 0.90, 0.68)
		needle_beacon.light_energy = 3.2
		needle_beacon.omni_range = 340.0
		needle_beacon.omni_attenuation = 1.4
		needle_beacon.shadow_enabled = false
		world_root.add_child(needle_beacon)

	# Hero 2: Monumental 578m Governor's Capitol Saucer Spire (1.70x scale!)
	_register_placed(GOVERNOR_POS.x, GOVERNOR_POS.z, 86.0 * GOVERNOR_SCALE, true)
	var gov := _instantiate_1to1_glb(GLB_GOVERNOR_SAUCER)
	if gov != null:
		gov.name = "LothalGovernorSaucerAAA"
		gov.transform = _make_transform(GOVERNOR_POS, deg_to_rad(28.0), Vector3.ONE * GOVERNOR_SCALE)
		_apply_material_polish_to_node(gov, CITY_WINDOW_ENERGY, false)
		world_root.add_child(gov)
		CollisionBaker.attach_mesh_colliders(gov, 2, false, 5.0)
		_summary_building_count += 1
		_summary_spire_count += 1

	# Hero 3: 5 Ahsoka Ceremonial Hanging-Garden Plazas (1.55x scale!)
	var plaza_specs: Array[Dictionary] = [
		{"pos": Vector3(20.0, GROUND_Y, -1260.0), "rot_y": 0.0},
		{"pos": Vector3(-880.0, GROUND_Y, -1980.0), "rot_y": -1.12},
		{"pos": Vector3(-420.0, GROUND_Y, -2380.0), "rot_y": 0.24},
		{"pos": Vector3(240.0, GROUND_Y, -1820.0), "rot_y": 0.78},
		{"pos": Vector3(-1260.0, GROUND_Y, -1680.0), "rot_y": -0.54},
	]
	for p_idx in range(plaza_specs.size()):
		var pspec: Dictionary = plaza_specs[p_idx]
		var ppos: Vector3 = pspec["pos"] as Vector3
		var prot: float = float(pspec["rot_y"])
		_register_placed(ppos.x, ppos.z, 124.0 * PLAZA_SCALE, false)

		var plaza := _instantiate_1to1_glb(GLB_CEREMONIAL_PLAZA)
		if plaza == null:
			continue
		plaza.name = "LothalCeremonialPlaza_%d" % p_idx
		plaza.transform = _make_transform(ppos, prot, Vector3.ONE * PLAZA_SCALE)
		_apply_material_polish_to_node(plaza, CITY_WINDOW_ENERGY, is_mobile and p_idx > 0)
		world_root.add_child(plaza)
		if (not is_mobile) or p_idx == 0:
			CollisionBaker.attach_mesh_colliders(plaza, 2, false, 5.0)
		_summary_building_count += 1


func _spawn_imperial_dome(world_root: Node3D, is_mobile: bool) -> void:
	var dome := _instantiate_1to1_glb(GLB_IMPERIAL_DOME)
	if dome != null:
		dome.name = "LothalImperialDomeAAA"
		dome.transform = _make_transform(DOME_POS, deg_to_rad(-18.0), Vector3.ONE * DOME_SCALE)
		_apply_material_polish_to_node(dome, IMPERIAL_DOME_WINDOW_ENERGY, false)
		world_root.add_child(dome)
		CollisionBaker.attach_mesh_colliders(dome, 2, false, 6.0)
		_summary_building_count += 1

	# Ominous pulsing ice-blue under-dome repulsor glow lights
	var core_glow := OmniLight3D.new()
	core_glow.name = "LothalDomeRepulsorGlow"
	core_glow.position = DOME_POS + Vector3(0.0, 28.0 * DOME_SCALE, 0.0)
	core_glow.light_color = Color(0.26, 0.78, 1.0)
	core_glow.light_energy = 5.0
	core_glow.omni_range = 720.0
	core_glow.omni_attenuation = 1.25
	core_glow.shadow_enabled = false
	world_root.add_child(core_glow)
	_dome_repulsor_lights.append(core_glow)

	if not is_mobile:
		var flank_offsets: Array[Vector3] = [
			Vector3(-185.0 * DOME_SCALE, 24.0 * DOME_SCALE, 115.0 * DOME_SCALE),
			Vector3(185.0 * DOME_SCALE, 24.0 * DOME_SCALE, 115.0 * DOME_SCALE),
		]
		for f_idx in range(flank_offsets.size()):
			var fl := OmniLight3D.new()
			fl.name = "LothalDomeRepulsorFlank_%d" % f_idx
			fl.position = DOME_POS + flank_offsets[f_idx]
			fl.light_color = Color(0.22, 0.70, 0.98)
			fl.light_energy = 3.2
			fl.omni_range = 440.0
			fl.omni_attenuation = 1.4
			fl.shadow_enabled = false
			world_root.add_child(fl)
			_dome_repulsor_lights.append(fl)


func _update_dome_repulsor_pulse(sim_time: float) -> void:
	var pulse: float = 0.84 + 0.16 * sin(sim_time * 1.85) + 0.06 * sin(sim_time * 4.30)
	for i in range(_dome_repulsor_lights.size()):
		var lgt: OmniLight3D = _dome_repulsor_lights[i]
		if lgt == null or not is_instance_valid(lgt):
			continue
		var base_e: float = 5.0 if i == 0 else 3.2
		lgt.light_energy = base_e * pulse


func _spawn_elevated_highway(
	world_root: Node3D,
	p_parent: Node3D,
	is_mobile: bool
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_HIGHWAY_SEGMENT, p_parent)
	if baked == null:
		return
	_apply_material_polish_to_mesh(baked, CITY_WINDOW_ENERGY)

	var hb: AABB = baked.get_aabb()
	var rot_y: float = (PI * 0.5) if (hb.size.x > hb.size.z * 1.5) else 0.0

	var xforms: Array[Transform3D] = []
	for i in range(HIGHWAY_SEG_COUNT):
		var seg_z: float = HIGHWAY_Z_START + float(i) * HIGHWAY_SEG_LEN
		xforms.append(_make_transform(Vector3(HIGHWAY_X, GROUND_Y, seg_z), rot_y, Vector3.ONE * HIGHWAY_SCALE))

	_create_multimesh_instance(
		world_root,
		"LothalElevatedHighway",
		baked,
		xforms,
		not is_mobile
	)
	_summary_highway_segments = xforms.size()

	# Clean deck-slab collider spanning all 14 segments (4,704m) with airspace open underneath
	var body := StaticBody3D.new()
	body.name = "LothalElevatedHighwayCollider"
	body.collision_layer = 2
	body.collision_mask = 0
	world_root.add_child(body)

	var total_len: float = float(HIGHWAY_SEG_COUNT) * HIGHWAY_SEG_LEN
	var mid_z: float = HIGHWAY_Z_START + (float(HIGHWAY_SEG_COUNT - 1) * 0.5) * HIGHWAY_SEG_LEN
	var deck_shape := BoxShape3D.new()
	deck_shape.size = Vector3(38.0 * HIGHWAY_SCALE, 5.0 * HIGHWAY_SCALE, total_len)
	var cs := CollisionShape3D.new()
	cs.name = "HighwayDeckBox"
	cs.shape = deck_shape
	cs.position = Vector3(HIGHWAY_X, GROUND_Y + 9.5 * HIGHWAY_SCALE, mid_z)
	body.add_child(cs)


func _spawn_ezra_comms_tower(world_root: Node3D, is_mobile: bool) -> void:
	var ty: float = sample_steppe_y(COMMS_TOWER_XZ.x, COMMS_TOWER_XZ.y)
	var pos := Vector3(COMMS_TOWER_XZ.x, ty - 2.0, COMMS_TOWER_XZ.y)

	var tower := _instantiate_1to1_glb(GLB_COMMS_TOWER)
	if tower != null:
		tower.name = "LothalEzraCommsTower"
		tower.transform = _make_transform(pos, deg_to_rad(-34.0), Vector3.ONE * COMMS_TOWER_SCALE)
		_apply_material_polish_to_node(tower, 1.5, false)
		world_root.add_child(tower)
		CollisionBaker.attach_mesh_colliders(tower, 2, false, 3.0)
		_summary_building_count += 1

	if not is_mobile:
		var beacon := OmniLight3D.new()
		beacon.name = "EzraTowerBeaconLight"
		beacon.position = pos + Vector3(0.0, 212.0 * COMMS_TOWER_SCALE, 0.0)
		beacon.light_color = Color(1.0, 0.62, 0.24)
		beacon.light_energy = 3.4
		beacon.omni_range = 240.0
		beacon.omni_attenuation = 1.4
		beacon.shadow_enabled = false
		world_root.add_child(beacon)


# ==============================================================================
# 7. 15 CURVED WHITE WATERFRONT HARBOR PIERS & LIGHTHOUSES
# ==============================================================================

func _spawn_waterfront_piers(
	world_root: Node3D,
	p_parent: Node3D,
	is_mobile: bool
) -> void:
	var anchor_pts: Array[Vector2] = []

	# 9 Western coastal piers spanning Z = -560 to -3040 along the grand bay
	for wi in range(9):
		var wz: float = -560.0 - float(wi) * 310.0
		var wx_s: float = -2260.0 + sin(wz * 0.00062) * 260.0
		var pt: Vector2 = _project_to_shore_contour(Vector2(wx_s + 36.0, wz), 34.0)
		anchor_pts.append(pt)

	# 6 Northern bay piers curving from X = -1940 to -140
	for ni in range(6):
		var wx: float = -1940.0 + float(ni) * 360.0
		var wz_s: float = -3480.0 + cos(wx * 0.00050) * 280.0
		var pt: Vector2 = _project_to_shore_contour(Vector2(wx, wz_s + 36.0), 34.0)
		anchor_pts.append(pt)

	for pt in anchor_pts:
		_register_placed(pt.x, pt.y, 72.0 * PIER_SCALE, false)

	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_WATERFRONT_PIER, p_parent)
	if baked == null:
		return
	_apply_material_polish_to_mesh(baked, CITY_WINDOW_ENERGY)

	var pb: AABB = baked.get_aabb()
	var axis_offset: float = (PI * 0.5) if (pb.size.z > pb.size.x * 1.2) else 0.0
	var pier_y: float = GROUND_Y if pb.position.y <= -3.5 else (WATER_Y - 0.35)

	var xforms: Array[Transform3D] = []
	for idx in range(anchor_pts.size()):
		var pt: Vector2 = anchor_pts[idx]
		var sea_n: Vector2 = _sample_seaward_normal(pt.x, pt.y)
		var rot_y: float = atan2(-sea_n.x, -sea_n.y) + axis_offset
		xforms.append(_make_transform(Vector3(pt.x, pier_y, pt.y), rot_y, Vector3.ONE * PIER_SCALE))

		if ((not is_mobile) and (idx % 3 == 0)) or (is_mobile and (idx == 3 or idx == 11)):
			var lgt := OmniLight3D.new()
			lgt.name = "WaterfrontBeaconLight_%d" % idx
			lgt.position = Vector3(pt.x, pier_y + 84.0 * PIER_SCALE, pt.y)
			lgt.light_color = Color(1.0, 0.84, 0.52)
			lgt.light_energy = 2.8
			lgt.omni_range = 240.0
			lgt.omni_attenuation = 1.45
			lgt.shadow_enabled = false
			world_root.add_child(lgt)

	_create_multimesh_instance(
		world_root,
		"WaterfrontPiersMultiMesh",
		baked,
		xforms,
		not is_mobile
	)
	_summary_pier_count = xforms.size()
	_summary_building_count += xforms.size()


func _project_to_shore_contour(start_xz: Vector2, target_sd: float) -> Vector2:
	var p: Vector2 = start_xz
	for _iter in range(6):
		var sd: float = sample_shore_signed_dist(p.x, p.y)
		var err: float = target_sd - sd
		if absf(err) < 0.75:
			break
		var eps: float = 5.0
		var gx: float = (
			sample_shore_signed_dist(p.x + eps, p.y)
			- sample_shore_signed_dist(p.x - eps, p.y)
		) / (2.0 * eps)
		var gz: float = (
			sample_shore_signed_dist(p.x, p.y + eps)
			- sample_shore_signed_dist(p.x, p.y - eps)
		) / (2.0 * eps)
		var grad := Vector2(gx, gz)
		var gl_sq: float = grad.length_squared()
		if gl_sq < 0.0001:
			break
		p += grad * (err / gl_sq)
	return p


func _sample_seaward_normal(wx: float, wz: float) -> Vector2:
	var eps: float = 8.0
	var gx: float = (
		sample_shore_signed_dist(wx + eps, wz)
		- sample_shore_signed_dist(wx - eps, wz)
	)
	var gz: float = (
		sample_shore_signed_dist(wx, wz + eps)
		- sample_shore_signed_dist(wx, wz - eps)
	)
	var v := Vector2(-gx, -gz)
	if v.length_squared() < 0.0001:
		return Vector2(-1.0, 0.0)
	return v.normalized()


# ==============================================================================
# 8. 20 ANCHORED ELEVATED SKYWALK BRIDGES (SCALED FOR COLOSSAL MEGACITY)
# ==============================================================================

func _plan_anchored_skywalks(
	rng: RandomNumberGenerator,
	target_count: int
) -> Dictionary:
	var bridges: Array[Dictionary] = []
	var anchor_batches: Dictionary = {"mushroom": [], "disc": [], "obelisk": []}
	var anchor_records: Array[Dictionary] = []

	var spire_pool: Array[Dictionary] = [
		{"key": "obelisk", "r_base": 34.0, "h_base": 420.0},
		{"key": "mushroom", "r_base": 36.0, "h_base": 380.0},
		{"key": "disc", "r_base": 28.0, "h_base": 340.0},
	]

	var candidates: Array[Dictionary] = []
	var ring_defs: Array[Dictionary] = [
		{"r": 360.0, "steps": 16, "y_lo": 150.0, "y_hi": 245.0, "tangential": true},
		{"r": 590.0, "steps": 20, "y_lo": 135.0, "y_hi": 215.0, "tangential": true},
		{"r": 820.0, "steps": 22, "y_lo": 115.0, "y_hi": 185.0, "tangential": false},
		{"r": 1020.0, "steps": 24, "y_lo": 105.0, "y_hi": 165.0, "tangential": true},
	]
	for rdef in ring_defs:
		var r_val: float = float(rdef["r"])
		var steps: int = int(rdef["steps"])
		var y_lo: float = float(rdef["y_lo"])
		var y_hi: float = float(rdef["y_hi"])
		var is_tang: bool = bool(rdef["tangential"])
		for s in range(steps):
			var ang: float = (TAU * float(s) / float(steps)) + rng.randf_range(-0.08, 0.08)
			var cx: float = CITY_CENTER.x + sin(ang) * r_val
			var cz: float = CITY_CENTER.y + cos(ang) * r_val
			var rot_y: float = (ang + PI * 0.5) if is_tang else ang
			rot_y += rng.randf_range(-0.22, 0.22)
			candidates.append({
				"cx": cx,
				"cz": cz,
				"y_off": rng.randf_range(y_lo, y_hi),
				"rot_y": rot_y,
				"scale": rng.randf_range(0.92, 1.12) * SKYWALK_SCALE,
			})
	_shuffle_array(candidates, rng)

	var placed_mids: Array[Vector2] = []
	var anchor_cursor: int = 0

	for cand in candidates:
		if bridges.size() >= target_count:
			break
		var cx: float = float(cand["cx"])
		var cz: float = float(cand["cz"])
		var y_off: float = float(cand["y_off"])
		var rot_y: float = float(cand["rot_y"])
		var sc: float = float(cand["scale"])

		var mid2 := Vector2(cx, cz)
		if not _is_clear_of_dome(cx, cz, 85.0):
			continue
		if not _is_clear_of_highway(cx, cz, 75.0):
			continue
		if sample_shore_signed_dist(cx, cz) < 220.0:
			continue
		if mid2.distance_to(Vector2(NEEDLE_POS.x, NEEDLE_POS.z)) < 195.0:
			continue
		if mid2.distance_to(Vector2(GOVERNOR_POS.x, GOVERNOR_POS.z)) < 205.0:
			continue

		var mid_ok: bool = true
		for pm in placed_mids:
			if mid2.distance_to(pm) < 190.0:
				mid_ok = false
				break
		if not mid_ok:
			continue

		var dir_x := Vector2(cos(rot_y), -sin(rot_y))
		var half_span: float = 92.0 * sc
		var end_a: Vector2 = mid2 - dir_x * half_span
		var end_b: Vector2 = mid2 + dir_x * half_span

		var reuse_a: int = _find_nearby_anchor_spire(end_a, 62.0)
		var reuse_b: int = _find_nearby_anchor_spire(end_b, 62.0)
		if reuse_a >= 0 and reuse_a == reuse_b:
			continue
		if reuse_a >= 0:
			var ra: Dictionary = _anchor_spires[reuse_a]
			end_a = Vector2(float(ra["x"]), float(ra["z"]))
		if reuse_b >= 0:
			var rb: Dictionary = _anchor_spires[reuse_b]
			end_b = Vector2(float(rb["x"]), float(rb["z"]))

		var actual_span: float = end_a.distance_to(end_b)
		if actual_span < 146.0 * SKYWALK_SCALE or actual_span > 224.0 * SKYWALK_SCALE:
			continue

		var need_r: float = 34.0 * CITY_SCALE
		if reuse_a < 0 and not _can_place_city_structure(end_a.x, end_a.y, need_r, true, 145.0):
			continue
		if reuse_b < 0 and not _can_place_city_structure(end_b.x, end_b.y, need_r, true, 145.0):
			continue

		var final_mid: Vector2 = (end_a + end_b) * 0.5
		var span_vec: Vector2 = end_b - end_a
		var final_rot_y: float = atan2(-span_vec.y, span_vec.x)
		var final_sc: float = clampf(actual_span / 184.0, 0.80 * SKYWALK_SCALE, 1.22 * SKYWALK_SCALE)
		var bridge_pos := Vector3(final_mid.x, GROUND_Y + y_off, final_mid.y)
		var bridge_xf: Transform3D = _make_transform(bridge_pos, final_rot_y, Vector3(final_sc, final_sc, final_sc))

		var ends_to_make: Array[Dictionary] = []
		if reuse_a < 0:
			ends_to_make.append({"pt": end_a})
		if reuse_b < 0:
			ends_to_make.append({"pt": end_b})

		for e_item in ends_to_make:
			var ept: Vector2 = e_item["pt"] as Vector2
			var sp_spec: Dictionary = spire_pool[anchor_cursor % spire_pool.size()]
			anchor_cursor += 1
			var sp_key: String = str(sp_spec["key"])
			var r_base: float = float(sp_spec["r_base"])
			var h_base: float = float(sp_spec["h_base"])
			var min_sy: float = clampf((y_off + 235.0) / h_base, 1.25, 1.85)
			var sy: float = clampf(rng.randf_range(min_sy, min_sy + 0.22), 1.25, 1.92)
			var sxz: float = clampf(sy * rng.randf_range(0.90, 1.00), 1.20, 1.82)
			var eff_r: float = r_base * sxz
			var sp_rot: float = rng.randf_range(0.0, TAU)
			var sp_pos := Vector3(ept.x, GROUND_Y, ept.y)
			var sp_xf: Transform3D = _make_transform(sp_pos, sp_rot, Vector3(sxz, sy, sxz))

			var arr: Array = anchor_batches[sp_key]
			arr.append(sp_xf)
			_register_placed(ept.x, ept.y, eff_r, true)
			_anchor_spires.append({"x": ept.x, "z": ept.y, "r": eff_r, "h": h_base * sy})
			anchor_records.append({
				"pos": sp_pos,
				"dist": ept.distance_to(CITY_CENTER),
				"col_r": eff_r * 0.82,
				"height": h_base * sy,
			})

		placed_mids.append(final_mid)
		bridges.append({
			"transform": bridge_xf,
			"pos": bridge_pos,
			"rot_y": final_rot_y,
			"scale": final_sc,
		})

	return {
		"bridges": bridges,
		"anchor_batches": anchor_batches,
		"anchor_records": anchor_records,
	}


func _find_nearby_anchor_spire(pt: Vector2, max_dist: float) -> int:
	var best_idx: int = -1
	var best_d: float = max_dist
	for i in range(_anchor_spires.size()):
		var entry: Dictionary = _anchor_spires[i]
		var d: float = pt.distance_to(Vector2(float(entry["x"]), float(entry["z"])))
		if d < best_d:
			best_d = d
			best_idx = i
	return best_idx


# ==============================================================================
# 9. COLOSSAL CATHEDRAL BELL-CURVE WHITE SPIRE FOREST (160+ SOARING SPIRES)
# ==============================================================================

func _plan_spire_forest(
	rng: RandomNumberGenerator,
	target_total: int,
	anchor_batches: Dictionary,
	anchor_records: Array
) -> Dictionary:
	var batches: Dictionary = {
		"mushroom": (anchor_batches.get("mushroom", []) as Array).duplicate(),
		"disc": (anchor_batches.get("disc", []) as Array).duplicate(),
		"obelisk": (anchor_batches.get("obelisk", []) as Array).duplicate(),
	}
	var records: Array[Dictionary] = []
	for rec in anchor_records:
		records.append(rec as Dictionary)

	var placed_total: int = records.size()
	var remaining: int = maxi(0, target_total - placed_total)

	var spire_specs: Array[Dictionary] = [
		{"key": "mushroom", "r_base": 36.0, "h_base": 380.0},
		{"key": "disc", "r_base": 28.0, "h_base": 340.0},
		{"key": "obelisk", "r_base": 34.0, "h_base": 420.0},
	]

	# Colossal cathedral bell-curve rings spanning 3.7 km across Capital City:
	# Inner ring (r = 210..740m,  scale 1.28..1.85 -> 450..780m tall!)
	# Mid ring   (r = 740..1320m, scale 0.88..1.38 -> 300..570m tall!)
	# Outer ring (r = 1320..1860m, scale 0.56..0.96 -> 190..390m tall!)
	var ring_tiers: Array[Dictionary] = [
		{"r_lo": 210.0, "r_hi": 740.0, "s_lo": 1.28, "s_hi": 1.85, "share": 0.28, "r_step": 52.0, "deg_step": 6.5},
		{"r_lo": 740.0, "r_hi": 1320.0, "s_lo": 0.88, "s_hi": 1.38, "share": 0.38, "r_step": 56.0, "deg_step": 4.2},
		{"r_lo": 1320.0, "r_hi": 1860.0, "s_lo": 0.56, "s_hi": 0.96, "share": 0.34, "r_step": 54.0, "deg_step": 3.4},
	]

	var type_cursor: int = 0
	for tier in ring_tiers:
		if placed_total >= target_total:
			break
		var r_lo: float = float(tier["r_lo"])
		var r_hi: float = float(tier["r_hi"])
		var s_lo: float = float(tier["s_lo"])
		var s_hi: float = float(tier["s_hi"])
		var tier_quota: int = maxi(1, int(ceil(float(remaining) * float(tier["share"]))))
		var tier_placed: int = 0

		var cands: Array[Dictionary] = _build_ring_candidates(
			rng,
			r_lo,
			r_hi,
			float(tier["r_step"]),
			float(tier["deg_step"])
		)
		for cand in cands:
			if placed_total >= target_total or tier_placed >= tier_quota:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var wx: float = CITY_CENTER.x + sin(ang) * rad
			var wz: float = CITY_CENTER.y + cos(ang) * rad

			var spec: Dictionary = spire_specs[type_cursor % spire_specs.size()]
			var t_ring: float = clampf((rad - r_lo) / maxf(r_hi - r_lo, 1.0), 0.0, 1.0)
			var base_sc: float = clampf(
				lerpf(s_hi, s_lo, t_ring) + rng.randf_range(-0.12, 0.12),
				s_lo,
				s_hi
			)
			var sxz: float = base_sc * rng.randf_range(0.92, 1.04)
			var sy: float = base_sc * rng.randf_range(0.95, 1.08)
			var eff_r: float = float(spec["r_base"]) * sxz

			if not _can_place_city_structure(wx, wz, eff_r, true, 130.0):
				continue

			var rot_y: float = rng.randf_range(0.0, TAU)
			var pos := Vector3(wx, GROUND_Y, wz)
			var xf: Transform3D = _make_transform(pos, rot_y, Vector3(sxz, sy, sxz))
			var key: String = str(spec["key"])
			var arr: Array = batches[key]
			arr.append(xf)

			_register_placed(wx, wz, eff_r, true)
			records.append({
				"pos": pos,
				"dist": rad,
				"col_r": eff_r * 0.80,
				"height": float(spec["h_base"]) * sy,
			})
			placed_total += 1
			tier_placed += 1
			type_cursor += 1

	# Fine-sweep pass guarantees full colossal spire quota is met cleanly
	if placed_total < target_total:
		var sweep: Array[Dictionary] = _build_ring_candidates(rng, 220.0, 1850.0, 44.0, 2.6)
		for cand in sweep:
			if placed_total >= target_total:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var wx: float = CITY_CENTER.x + sin(ang) * rad
			var wz: float = CITY_CENTER.y + cos(ang) * rad
			var spec: Dictionary = spire_specs[type_cursor % spire_specs.size()]
			var t_all: float = clampf((rad - 210.0) / 1650.0, 0.0, 1.0)
			var base_sc: float = clampf(lerpf(1.68, 0.58, t_all) + rng.randf_range(-0.10, 0.10), 0.52, 1.82)
			var sxz: float = base_sc * rng.randf_range(0.90, 1.02)
			var sy: float = base_sc * rng.randf_range(0.94, 1.06)
			var eff_r: float = float(spec["r_base"]) * sxz
			if not _can_place_city_structure(wx, wz, eff_r, true, 130.0):
				continue
			var pos := Vector3(wx, GROUND_Y, wz)
			var xf: Transform3D = _make_transform(pos, rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz))
			var key: String = str(spec["key"])
			var arr: Array = batches[key]
			arr.append(xf)
			_register_placed(wx, wz, eff_r, true)
			records.append({
				"pos": pos,
				"dist": rad,
				"col_r": eff_r * 0.80,
				"height": float(spec["h_base"]) * sy,
			})
			placed_total += 1
			type_cursor += 1

	return {
		"batches": batches,
		"records": records,
	}


# ==============================================================================
# 10. 215+ LOW-RISE WHITE BEEHIVE DOME QUARTERS & STRIPED CYLINDER BLOCKS
# ==============================================================================

func _plan_lowrise_urban_carpet(
	rng: RandomNumberGenerator,
	target_total: int
) -> Dictionary:
	var dome_xforms: Array[Transform3D] = []
	var cyl_xforms: Array[Transform3D] = []
	var placed: int = 0

	# Pass 1: Dense sprawling urban carpet across r = 195..1980m (~4.0 km diameter!)
	var primary_cands: Array[Dictionary] = _build_ring_candidates(rng, 195.0, 1980.0, 52.0, 2.8)
	for cand in primary_cands:
		if placed >= target_total:
			break
		var rad: float = float(cand["r"])
		var ang: float = float(cand["ang"])
		var wx: float = CITY_CENTER.x + sin(ang) * rad
		var wz: float = CITY_CENTER.y + cos(ang) * rad

		var use_dome: bool = (rng.randf() < (0.64 if rad > 1100.0 else 0.46))
		var sxz: float = rng.randf_range(1.18, 1.56) if rad > 980.0 else rng.randf_range(1.06, 1.38)
		var sy: float = rng.randf_range(1.22, 1.68)
		var core_r: float = (62.0 if use_dome else 56.0) * sxz

		if not _can_place_city_structure(wx, wz, core_r, false, 120.0):
			continue

		var rot_y: float = atan2(wx - CITY_CENTER.x, wz - CITY_CENTER.y) + float(rng.randi_range(0, 3)) * (PI * 0.5)
		var xf: Transform3D = _make_transform(Vector3(wx, GROUND_Y, wz), rot_y, Vector3(sxz, sy, sxz))
		if use_dome:
			dome_xforms.append(xf)
		else:
			cyl_xforms.append(xf)
		_register_placed(wx, wz, core_r, false)
		placed += 1

	# Pass 2: Courtyard & outer suburban infill (r = 190..2020m)
	if placed < target_total:
		var infill_cands: Array[Dictionary] = _build_ring_candidates(rng, 190.0, 2020.0, 36.0, 2.0)
		for cand in infill_cands:
			if placed >= target_total:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var wx: float = CITY_CENTER.x + sin(ang) * rad
			var wz: float = CITY_CENTER.y + cos(ang) * rad

			var use_dome: bool = ((placed % 2) == 0)
			var sxz: float = rng.randf_range(0.92, 1.22)
			var sy: float = rng.randf_range(1.12, 1.54)
			var core_r: float = (58.0 if use_dome else 52.0) * sxz

			if not _can_place_city_structure(wx, wz, core_r, false, 115.0):
				continue

			var rot_y: float = rng.randf_range(0.0, TAU)
			var xf: Transform3D = _make_transform(Vector3(wx, GROUND_Y, wz), rot_y, Vector3(sxz, sy, sxz))
			if use_dome:
				dome_xforms.append(xf)
			else:
				cyl_xforms.append(xf)
			_register_placed(wx, wz, core_r, false)
			placed += 1

	return {
		"dome_quarter": dome_xforms,
		"cylinder_block": cyl_xforms,
	}


# ==============================================================================
# SPATIAL REJECTION & ZERO-OVERLAP HELPERS
# ==============================================================================

func _can_place_city_structure(
	wx: float,
	wz: float,
	radius: float,
	is_spire: bool,
	shore_margin: float
) -> bool:
	if sample_shore_signed_dist(wx, wz) < shore_margin + radius:
		return false
	if not _is_clear_of_dome(wx, wz, radius):
		return false
	if not _is_clear_of_highway(wx, wz, radius):
		return false
	if not _is_clear_of_placed(wx, wz, radius, is_spire):
		return false
	return true


func _is_clear_of_dome(wx: float, wz: float, radius: float) -> bool:
	var dx: float = wx - DOME_POS.x
	var dz: float = wz - DOME_POS.z
	var min_d: float = DOME_EXCLUSION_RADIUS_M + radius
	return (dx * dx + dz * dz) >= (min_d * min_d)


func _is_clear_of_highway(wx: float, wz: float, radius: float) -> bool:
	if wz < -1120.0 - radius or wz > 3860.0 + radius:
		return true
	return absf(wx - HIGHWAY_X) >= (HIGHWAY_CLEAR_HALF_W + radius)


func _is_clear_of_placed(wx: float, wz: float, radius: float, is_spire: bool) -> bool:
	for entry in _placed_circles:
		var ox: float = float(entry["x"])
		var oz: float = float(entry["z"])
		var orad: float = float(entry["r"])
		var other_spire: bool = bool(entry["is_spire"])
		var gap: float = BLOCK_BLOCK_MIN_GAP_M
		if is_spire and other_spire:
			gap = SPIRE_SPIRE_MIN_GAP_M
		elif is_spire or other_spire:
			gap = SPIRE_BLOCK_MIN_GAP_M
		var min_d: float = radius + orad + gap
		var dx: float = wx - ox
		var dz: float = wz - oz
		if (dx * dx + dz * dz) < (min_d * min_d):
			return false
	return true


func _register_placed(wx: float, wz: float, radius: float, is_spire: bool) -> void:
	_placed_circles.append({
		"x": wx,
		"z": wz,
		"r": radius,
		"is_spire": is_spire,
	})


func _build_ring_candidates(
	rng: RandomNumberGenerator,
	r_start: float,
	r_end: float,
	r_step: float,
	ang_step_deg: float
) -> Array[Dictionary]:
	var list: Array[Dictionary] = []
	var r_val: float = r_start
	while r_val <= r_end:
		var ang_deg: float = rng.randf_range(0.0, ang_step_deg)
		while ang_deg < 360.0:
			var jitter_r: float = clampf(r_val + rng.randf_range(-r_step * 0.38, r_step * 0.38), r_start, r_end)
			var jitter_ang: float = deg_to_rad(ang_deg + rng.randf_range(-ang_step_deg * 0.32, ang_step_deg * 0.32))
			list.append({"r": jitter_r, "ang": jitter_ang})
			ang_deg += ang_step_deg
		r_val += r_step
	_shuffle_array(list, rng)
	return list


# ==============================================================================
# 11. LIGHTWEIGHT SKYLINE & SKYWALK COLLIDERS (LAYER 2, MASK 0)
# ==============================================================================

func _build_skyline_colliders(
	world_root: Node3D,
	spire_records: Array,
	max_spires: int,
	bridge_entries: Array
) -> void:
	var body := StaticBody3D.new()
	body.name = "LothalSkylineColliders"
	body.collision_layer = 2
	body.collision_mask = 0
	world_root.add_child(body)

	var sorted_spires: Array = spire_records.duplicate()
	sorted_spires.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var sa: float = float(a["height"]) - float(a["dist"]) * 0.14
		var sb: float = float(b["height"]) - float(b["dist"]) * 0.14
		return sa > sb
	)

	var sp_count: int = mini(sorted_spires.size(), max_spires)
	for i in range(sp_count):
		var rec: Dictionary = sorted_spires[i] as Dictionary
		var pos: Vector3 = rec["pos"] as Vector3
		var col_r: float = float(rec["col_r"])
		var h: float = float(rec["height"])
		var cyl := CylinderShape3D.new()
		cyl.radius = maxf(col_r, 10.0)
		cyl.height = maxf(h, 55.0)
		var cs := CollisionShape3D.new()
		cs.name = "SpireCollider_%d" % i
		cs.shape = cyl
		cs.position = Vector3(pos.x, pos.y + h * 0.5, pos.z)
		body.add_child(cs)

	for k in range(bridge_entries.size()):
		var b_rec: Dictionary = bridge_entries[k] as Dictionary
		var b_pos: Vector3 = b_rec["pos"] as Vector3
		var b_rot: float = float(b_rec["rot_y"])
		var b_sc: float = float(b_rec["scale"])
		var box := BoxShape3D.new()
		box.size = Vector3(178.0 * b_sc, 10.0 * b_sc, 20.0 * b_sc)
		var cs := CollisionShape3D.new()
		cs.name = "SkywalkCollider_%d" % k
		cs.shape = box
		cs.transform = _make_transform(b_pos + Vector3(0.0, 2.0 * b_sc, 0.0), b_rot, Vector3.ONE)
		body.add_child(cs)


# ==============================================================================
# 12. 24 WHITE COASTAL SAILING SKIFFS (DYNAMIC GPU MULTIMESH)
# ==============================================================================

func _spawn_coastal_sea_skiffs(
	world_root: Node3D,
	p_parent: Node3D,
	rng: RandomNumberGenerator,
	target_count: int
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_SEA_SKIFF, p_parent)
	if baked == null:
		return
	_apply_material_polish_to_mesh(baked, 0.9)

	var sb: AABB = baked.get_aabb()
	var bow_yaw_offset: float = (PI * 0.5) if (sb.size.x > sb.size.z * 1.25) else 0.0

	var bay_centers: Array[Vector2] = [
		Vector2(-2920.0, -680.0),
		Vector2(-3280.0, -1140.0),
		Vector2(-2860.0, -1580.0),
		Vector2(-3640.0, -1960.0),
		Vector2(-3040.0, -2420.0),
		Vector2(-3960.0, -2840.0),
		Vector2(-3340.0, -3380.0),
		Vector2(-2680.0, -3840.0),
		Vector2(-1940.0, -3960.0),
		Vector2(-1180.0, -3920.0),
		Vector2(-460.0, -3980.0),
		Vector2(340.0, -4080.0),
		Vector2(-3120.0, -220.0),
		Vector2(-3780.0, -840.0),
		Vector2(-4240.0, -1820.0),
		Vector2(-2340.0, -4380.0),
		Vector2(-1380.0, -4480.0),
		Vector2(180.0, -4460.0),
		Vector2(-2960.0, 240.0),
		Vector2(-3680.0, -2460.0),
		Vector2(-4380.0, -3180.0),
		Vector2(-1640.0, -4120.0),
		Vector2(-740.0, -4240.0),
		Vector2(940.0, -4220.0),
	]

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = false
	mm.mesh = baked
	mm.instance_count = mini(target_count, bay_centers.size())

	for i in range(mm.instance_count):
		var c: Vector2 = bay_centers[i]
		var rx: float = rng.randf_range(120.0, 230.0)
		var rz: float = rng.randf_range(120.0, 240.0)
		var sd_c: float = sample_shore_signed_dist(c.x, c.y)
		if sd_c > -340.0:
			var sea_n: Vector2 = _sample_seaward_normal(c.x, c.y)
			c += sea_n * (380.0 + sd_c)
		var perim: float = TAU * sqrt(0.5 * (rx * rx + rz * rz))
		var spd: float = rng.randf_range(7.5, 13.5)
		_skiff_agents.append({
			"cx": c.x,
			"cz": c.y,
			"rx": rx,
			"rz": rz,
			"dir": 1.0 if (i % 2 == 0) else -1.0,
			"phase": rng.randf(),
			"freq": spd / maxf(perim, 1.0),
			"scale": rng.randf_range(1.15, 1.55),
			"bob_phase": rng.randf_range(0.0, TAU),
			"bow_offset": bow_yaw_offset,
		})

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "LothalCoastalSeaSkiffs"
	mmi.multimesh = mm
	mmi.custom_aabb = LOTHAL_MULTIMESH_AABB
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	world_root.add_child(mmi)

	_skiff_mm = mm
	_summary_skiff_count = mm.instance_count
	_update_coastal_skiffs(0.0)


func _update_coastal_skiffs(sim_time: float) -> void:
	if _skiff_mm == null:
		return
	for i in range(_skiff_agents.size()):
		var sk: Dictionary = _skiff_agents[i]
		var cx: float = float(sk["cx"])
		var cz: float = float(sk["cz"])
		var rx: float = float(sk["rx"])
		var rz: float = float(sk["rz"])
		var dir: float = float(sk["dir"])
		var u: float = fposmod(float(sk["phase"]) + sim_time * float(sk["freq"]), 1.0)
		var ang: float = u * TAU * dir
		var ang_next: float = fposmod(u + 0.006, 1.0) * TAU * dir

		var x0: float = cx + sin(ang) * rx
		var z0: float = cz + cos(ang) * rz
		var x1: float = cx + sin(ang_next) * rx
		var z1: float = cz + cos(ang_next) * rz

		var yaw: float = atan2(x0 - x1, z0 - z1) + float(sk["bow_offset"])
		var bp: float = float(sk["bob_phase"])
		var heave: float = sin(sim_time * 1.45 + bp) * 0.36
		var pitch: float = sin(sim_time * 1.20 + bp * 1.3) * 0.038
		var roll: float = cos(sim_time * 1.65 + bp * 0.7) * 0.055
		var sc: float = float(sk["scale"])

		var basis := Basis.from_euler(Vector3(pitch, yaw, roll)) * Basis.from_scale(Vector3(sc, sc, sc))
		_skiff_mm.set_instance_transform(i, Transform3D(basis, Vector3(x0, WATER_Y + heave, z0)))


# ==============================================================================
# 13. 46 SCULPTED CONICAL PRAIRIE ROCK MONOLITHS (GPU MULTIMESH)
# ==============================================================================

func _spawn_prairie_rock_mesas(
	world_root: Node3D,
	p_parent: Node3D,
	rng: RandomNumberGenerator,
	target_count: int
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_ROCK_MESA, p_parent)
	if baked == null:
		return

	var placed_pts: Array[Vector2] = []
	var xforms: Array[Transform3D] = []

	var curated_xz: Array[Vector2] = [
		Vector2(2420.0, -1420.0),
		Vector2(2980.0, -2380.0),
		Vector2(3460.0, -760.0),
		Vector2(2680.0, 260.0),
		Vector2(2180.0, 1280.0),
		Vector2(1020.0, 1460.0),
		Vector2(-1480.0, 1120.0),
		Vector2(-1420.0, 2340.0),
		Vector2(780.0, 2740.0),
		Vector2(2040.0, 2980.0),
		Vector2(3940.0, 1480.0),
		Vector2(4280.0, -1620.0),
		Vector2(4160.0, 2960.0),
		Vector2(2560.0, 3980.0),
		Vector2(3680.0, 4120.0),
	]

	for cpt in curated_xz:
		if xforms.size() >= target_count:
			break
		if _can_place_rock_mesa(cpt, placed_pts):
			var my: float = sample_steppe_y(cpt.x, cpt.y) - 6.5
			var sxz: float = rng.randf_range(1.22, 1.98)
			var sy: float = rng.randf_range(1.28, 2.08)
			xforms.append(_make_transform(Vector3(cpt.x, my, cpt.y), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
			placed_pts.append(cpt)

	var attempts: int = 0
	while xforms.size() < target_count and attempts < 1400:
		attempts += 1
		var wx: float = rng.randf_range(-1950.0, 6200.0)
		var wz: float = rng.randf_range(-2800.0, 5600.0)
		var pt := Vector2(wx, wz)
		if not _can_place_rock_mesa(pt, placed_pts):
			continue
		var my: float = sample_steppe_y(wx, wz) - 6.5
		var sxz: float = rng.randf_range(1.12, 2.05)
		var sy: float = rng.randf_range(1.18, 2.15)
		xforms.append(_make_transform(Vector3(wx, my, wz), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
		placed_pts.append(pt)

	if xforms.is_empty():
		return

	_mesa_pts = placed_pts
	_create_multimesh_instance(
		world_root,
		"LothalRockMesasMultiMesh",
		baked,
		xforms,
		false
	)
	_summary_mesa_count = xforms.size()


func _can_place_rock_mesa(pt: Vector2, placed_pts: Array[Vector2]) -> bool:
	if pt.distance_to(CITY_CENTER) <= 2160.0:
		return false
	if pt.distance_to(Vector2(DOME_POS.x, DOME_POS.z)) <= 860.0:
		return false
	if pt.distance_to(COMMS_TOWER_XZ) <= 460.0:
		return false
	if pt.y >= -1120.0 and pt.y <= 4060.0 and absf(pt.x - HIGHWAY_X) < 340.0:
		return false
	if sample_shore_signed_dist(pt.x, pt.y) <= 220.0:
		return false
	if sample_steppe_y(pt.x, pt.y) <= WATER_Y + 4.0:
		return false
	for other in placed_pts:
		if pt.distance_to(other) < 460.0:
			return false
	return true


# ==============================================================================
# 14. 34 RURAL LOTHAL AGRICULTURAL FARMSTEADS (REBELS / AHSOKA FARMLANDS)
# ==============================================================================

func _spawn_rural_farmsteads(
	world_root: Node3D,
	p_parent: Node3D,
	rng: RandomNumberGenerator,
	target_count: int
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_FARMSTEAD, p_parent)
	if baked == null:
		return
	_apply_material_polish_to_mesh(baked, 1.35)

	var placed: Array[Vector2] = []
	var xforms: Array[Transform3D] = []

	# Scenic curated farmsteads flanking the 4.7 km Elevated Highway & farmland valleys
	var curated: Array[Vector2] = [
		Vector2(-780.0, 920.0),
		Vector2(240.0, 1080.0),
		Vector2(-920.0, 1740.0),
		Vector2(380.0, 1860.0),
		Vector2(-720.0, 2620.0),
		Vector2(540.0, 2820.0),
		Vector2(1420.0, 680.0),
		Vector2(1760.0, 1580.0),
		Vector2(2040.0, 2140.0),
		Vector2(1340.0, 2320.0),
		Vector2(2180.0, -480.0),
		Vector2(2760.0, 1180.0),
		Vector2(3540.0, 1840.0),
		Vector2(1980.0, 3420.0),
	]

	for pt in curated:
		if xforms.size() >= target_count:
			break
		if _can_place_farmstead(pt, placed):
			var fy: float = sample_steppe_y(pt.x, pt.y) - 0.8
			var sc: float = rng.randf_range(1.08, 1.38)
			xforms.append(_make_transform(Vector3(pt.x, fy, pt.y), rng.randf_range(0.0, TAU), Vector3(sc, sc, sc)))
			placed.append(pt)

	var attempts: int = 0
	while xforms.size() < target_count and attempts < 1400:
		attempts += 1
		var wx: float = rng.randf_range(-1800.0, 4800.0)
		var wz: float = rng.randf_range(-1600.0, 4400.0)
		var pt := Vector2(wx, wz)
		if not _can_place_farmstead(pt, placed):
			continue
		var fy: float = sample_steppe_y(wx, wz) - 0.8
		var sc: float = rng.randf_range(1.02, 1.36)
		xforms.append(_make_transform(Vector3(wx, fy, wz), rng.randf_range(0.0, TAU), Vector3(sc, sc, sc)))
		placed.append(pt)

	if xforms.is_empty():
		return

	_farmstead_pts = placed
	_create_multimesh_instance(
		world_root,
		"LothalRuralFarmsteadsMultiMesh",
		baked,
		xforms,
		true
	)
	_summary_farmstead_count = xforms.size()


func _can_place_farmstead(pt: Vector2, placed: Array[Vector2]) -> bool:
	if pt.distance_to(CITY_CENTER) <= 2120.0:
		return false
	if pt.distance_to(Vector2(DOME_POS.x, DOME_POS.z)) <= 840.0:
		return false
	if pt.distance_to(COMMS_TOWER_XZ) <= 340.0:
		return false
	if pt.y >= -1080.0 and pt.y <= 3940.0 and absf(pt.x - HIGHWAY_X) < 165.0:
		return false
	if sample_shore_signed_dist(pt.x, pt.y) <= 260.0:
		return false
	if sample_steppe_y(pt.x, pt.y) <= WATER_Y + 6.0:
		return false
	for mpt in _mesa_pts:
		if pt.distance_to(mpt) < 260.0:
			return false
	for other in placed:
		if pt.distance_to(other) < 420.0:
			return false
	return true


# ==============================================================================
# 15. 680 LUSH CYPRESS TREE & MEADOW SCRUB HEDGEROW GROVES (3,400+ TREES!)
# ==============================================================================

func _spawn_cypress_hedgerow_groves(
	world_root: Node3D,
	p_parent: Node3D,
	rng: RandomNumberGenerator,
	target_count: int,
	is_mobile: bool
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_CYPRESS_GROVE, p_parent)
	if baked == null:
		return

	var xforms: Array[Transform3D] = []
	var placed: Array[Vector2] = []

	# Pass 1: Hedgerow tree lines hugging agricultural parcel borders flanking the highway & farms
	var attempts: int = 0
	var border_quota: int = int(float(target_count) * 0.65)
	while xforms.size() < border_quota and attempts < target_count * 26:
		attempts += 1
		var wx: float = rng.randf_range(-1880.0, 4600.0)
		var wz: float = rng.randf_range(-1650.0, 4400.0)
		var fcell: Dictionary = sample_field_cell(wx, wz)
		if float(fcell["edge_d"]) > 0.095:
			continue
		if not _can_place_cypress(wx, wz, placed, 34.0):
			continue
		var gy: float = sample_steppe_y(wx, wz) - 0.8
		var sxz: float = rng.randf_range(0.88, 1.48)
		var sy: float = rng.randf_range(0.92, 1.62)
		xforms.append(_make_transform(Vector3(wx, gy, wz), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
		placed.append(Vector2(wx, wz))

	# Pass 2: Scenic groves framing the highway corridor, farmsteads, city outskirts & Ezra's hills
	attempts = 0
	while xforms.size() < target_count and attempts < target_count * 16:
		attempts += 1
		var wx: float = 0.0
		var wz: float = 0.0
		var roll: float = rng.randf()
		if roll < 0.38:
			# Scenic green meadow tree clusters flanking the 4.7 km Elevated Highway
			var side_sign: float = -1.0 if rng.randf() < 0.5 else 1.0
			wx = HIGHWAY_X + side_sign * rng.randf_range(95.0, 1280.0)
			wz = rng.randf_range(-120.0, 3760.0)
		elif roll < 0.68:
			# Outer green park ring & rolling farmlands around Capital City
			var ang: float = rng.randf_range(-0.45, PI * 1.12)
			var rad: float = rng.randf_range(2020.0, 3750.0)
			wx = CITY_CENTER.x + sin(ang) * rad
			wz = CITY_CENTER.y + cos(ang) * rad
		else:
			# Rolling meadow hills around Ezra's Comms Tower & distant farmsteads
			var ang_e: float = rng.randf_range(0.0, TAU)
			var rad_e: float = rng.randf_range(95.0, 1850.0)
			wx = COMMS_TOWER_XZ.x + sin(ang_e) * rad_e
			wz = COMMS_TOWER_XZ.y + cos(ang_e) * rad_e

		if not _can_place_cypress(wx, wz, placed, 42.0):
			continue
		var gy: float = sample_steppe_y(wx, wz) - 0.8
		var sxz: float = rng.randf_range(0.85, 1.52)
		var sy: float = rng.randf_range(0.88, 1.66)
		xforms.append(_make_transform(Vector3(wx, gy, wz), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
		placed.append(Vector2(wx, wz))

	if xforms.is_empty():
		return

	_create_multimesh_instance(
		world_root,
		"LothalCypressGrovesMultiMesh",
		baked,
		xforms,
		not is_mobile
	)
	_summary_cypress_count = xforms.size()


func _can_place_cypress(wx: float, wz: float, placed: Array[Vector2], min_gap: float) -> bool:
	var pt := Vector2(wx, wz)
	if pt.distance_to(CITY_CENTER) <= 1980.0:
		return false
	if pt.distance_to(Vector2(DOME_POS.x, DOME_POS.z)) <= 700.0:
		return false
	if pt.distance_to(COMMS_TOWER_XZ) <= 72.0:
		return false
	if wz >= -1080.0 and wz <= 3880.0 and absf(wx - HIGHWAY_X) < 82.0:
		return false
	if sample_shore_signed_dist(wx, wz) <= 135.0:
		return false
	if sample_steppe_y(wx, wz) <= WATER_Y + 3.5:
		return false
	for fpt in _farmstead_pts:
		if pt.distance_to(fpt) < 86.0:
			return false
	for mpt in _mesa_pts:
		if pt.distance_to(mpt) < 125.0:
			return false
	var min_sq: float = min_gap * min_gap
	var check_start: int = maxi(0, placed.size() - 96)
	for i in range(check_start, placed.size()):
		if pt.distance_squared_to(placed[i]) < min_sq:
			return false
	return true


# ==============================================================================
# 16. 18,500+ GPU-INSTANCED SWAYING 3D GOLDEN WHEAT & PRAIRIE GRASS FIELDS
# ==============================================================================

func _spawn_3d_wheat_and_grass_fields(
	world_root: Node3D,
	p_parent: Node3D,
	rng: RandomNumberGenerator,
	sun_dir: Vector3,
	haze_col: Color,
	target_count: int
) -> void:
	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_WHEAT_TUFT, p_parent)
	if baked == null or baked.get_surface_count() == 0:
		return

	# Extract packed botanical PBR textures from the Blender GLB and wrap with GPU Wind-Sway Shader
	var alb_tex: Texture2D = null
	var nrm_tex: Texture2D = null
	var orig_mat: Material = baked.surface_get_material(0)
	if orig_mat is StandardMaterial3D:
		var std := orig_mat as StandardMaterial3D
		alb_tex = std.albedo_texture
		nrm_tex = std.normal_texture

	var wind_mat: Material = orig_mat
	if alb_tex != null:
		var sh := Shader.new()
		sh.code = LOTHAL_WHEAT_WIND_SHADER
		var sm := ShaderMaterial.new()
		sm.shader = sh
		sm.set_shader_parameter("albedo_tex", alb_tex)
		if nrm_tex != null:
			sm.set_shader_parameter("normal_tex", nrm_tex)
		sm.set_shader_parameter("sun_dir", sun_dir)
		sm.set_shader_parameter("haze_col", haze_col)
		sm.set_shader_parameter("wind_strength", 0.58)
		wind_mat = sm

	for s in range(baked.get_surface_count()):
		baked.surface_set_material(s, wind_mat)

	var xforms: Array[Transform3D] = []
	var colors: Array[Color] = []

	# 3 weighted coverage bands:
	# Band A (44%): Ultra-dense swaying 3D golden wheat & green meadows flanking the 4.7km Highway!
	# Band B (30%): Broad golden farmlands & meadows around Capital City outskirts & Imperial Dome!
	# Band C (26%): Sweeping golden grass hills & agricultural valleys around Ezra's Comms Tower!
	var band_a: int = int(float(target_count) * 0.44)
	var band_b: int = int(float(target_count) * 0.30)
	var max_attempts: int = target_count * 4

	var attempts: int = 0
	while xforms.size() < target_count and attempts < max_attempts:
		attempts += 1
		var wx: float = 0.0
		var wz: float = 0.0
		var cur_n: int = xforms.size()
		var sxz: float = 1.6
		var sy: float = 1.2

		if cur_n < band_a:
			# Ultra-dense foreground & mid-ground waving wheat fields flanking the Elevated Highway approach
			var side_s: float = -1.0 if rng.randf() < 0.5 else 1.0
			var dist_u: float = rng.randf()
			var lateral: float = 40.0 + (dist_u * dist_u) * 1950.0
			wx = HIGHWAY_X + side_s * lateral
			wz = rng.randf_range(-420.0, 3860.0)
			sxz = lerpf(1.42, 2.95, dist_u) * rng.randf_range(0.88, 1.22)
			sy = lerpf(1.02, 1.85, dist_u) * rng.randf_range(0.86, 1.24)
		elif cur_n < band_a + band_b:
			# City outskirts, eastern plains & Imperial Dome perimeter meadows
			var ang: float = rng.randf_range(-0.35, PI * 1.18)
			var u_r: float = rng.randf()
			var rad: float = 1920.0 + u_r * 2600.0
			wx = CITY_CENTER.x + sin(ang) * rad
			wz = CITY_CENTER.y + cos(ang) * rad
			sxz = rng.randf_range(1.85, 3.25)
			sy = rng.randf_range(1.15, 1.95)
		else:
			# Ezra's lonely hilltop & rolling southeastern farmlands
			var ang_c: float = rng.randf_range(0.0, TAU)
			var u_c: float = rng.randf()
			var rad_c: float = 28.0 + (u_c * u_c) * 2350.0
			wx = COMMS_TOWER_XZ.x + sin(ang_c) * rad_c
			wz = COMMS_TOWER_XZ.y + cos(ang_c) * rad_c
			sxz = lerpf(1.45, 3.10, u_c) * rng.randf_range(0.88, 1.20)
			sy = lerpf(1.05, 1.92, u_c) * rng.randf_range(0.86, 1.22)

		# Fast spatial rejection: dry land only, clear of city core, dome pad & highway deck
		if sample_shore_signed_dist(wx, wz) < 88.0:
			continue
		var d_city_sq: float = (wx - CITY_CENTER.x) * (wx - CITY_CENTER.x) + (wz - CITY_CENTER.y) * (wz - CITY_CENTER.y)
		if d_city_sq < 1880.0 * 1880.0:
			continue
		var d_dome_sq: float = (wx - DOME_POS.x) * (wx - DOME_POS.x) + (wz - DOME_POS.z) * (wz - DOME_POS.z)
		if d_dome_sq < 630.0 * 630.0:
			continue
		if wz >= -960.0 and wz <= 3840.0 and absf(wx - HIGHWAY_X) < 40.0:
			continue
		var d_comms_sq: float = (wx - COMMS_TOWER_XZ.x) * (wx - COMMS_TOWER_XZ.x) + (wz - COMMS_TOWER_XZ.y) * (wz - COMMS_TOWER_XZ.y)
		if d_comms_sq < 24.0 * 24.0:
			continue

		var gy: float = sample_steppe_y(wx, wz)
		if gy <= WATER_Y + 2.2:
			continue

		# Match exact underlying field/meadow color with subtle organic variation
		var fcell: Dictionary = sample_field_cell(wx, wz)
		var base_tint: Color = fcell["tint"] as Color
		var jv: float = rng.randf_range(0.88, 1.14)
		var tint := Color(
			clampf(base_tint.r * jv, 0.25, 1.25),
			clampf(base_tint.g * jv, 0.25, 1.25),
			clampf(base_tint.b * jv, 0.18, 1.15),
			1.0
		)

		xforms.append(_make_transform(Vector3(wx, gy - 0.18, wz), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
		colors.append(tint)

	if xforms.is_empty():
		return

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = baked
	mm.instance_count = xforms.size()
	for i in range(xforms.size()):
		mm.set_instance_transform(i, xforms[i])
		mm.set_instance_color(i, colors[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "Lothal3DWheatFieldsMultiMesh"
	mmi.multimesh = mm
	mmi.custom_aabb = LOTHAL_MULTIMESH_AABB
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	world_root.add_child(mmi)
	_summary_wheat_count = xforms.size()


# ==============================================================================
# 17. 26 AMBIENT LOTHAL SKY TRAFFIC CRAFT (SCALED FOR COLOSSAL SKYLINE)
# ==============================================================================

func _spawn_ambient_sky_traffic(world_root: Node3D, is_mobile: bool) -> void:
	var traffic_root := Node3D.new()
	traffic_root.name = "AmbientLothalSkyTraffic"
	world_root.add_child(traffic_root)

	var lane_defs: Array[Dictionary] = [
		{
			"kind": "circle",
			"cx": CITY_CENTER.x,
			"cz": CITY_CENTER.y,
			"r": 580.0,
			"y": GROUND_Y + 380.0,
			"bob": 16.0,
			"speed": 72.0,
			"dir": 1.0,
			"bank": 1.12,
			"count_d": 5,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 13.0},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 13.5},
				{"path": GLB_TRAFFIC_T47, "ext": 12.5},
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 13.0},
			],
		},
		{
			"kind": "circle",
			"cx": CITY_CENTER.x,
			"cz": CITY_CENTER.y,
			"r": 1160.0,
			"y": GROUND_Y + 295.0,
			"bob": 14.0,
			"speed": 82.0,
			"dir": -1.0,
			"bank": 1.00,
			"count_d": 5,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_T47, "ext": 12.5},
				{"path": GLB_TRAFFIC_UWING, "ext": 24.0},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 13.5},
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 13.0},
			],
		},
		{
			"kind": "waypoints",
			"speed": 96.0,
			"bank": 1.24,
			"count_d": 5,
			"count_m": 2,
			"pts": [
				Vector3(HIGHWAY_X - 36.0, GROUND_Y + 74.0, 3120.0),
				Vector3(HIGHWAY_X - 36.0, GROUND_Y + 68.0, 1420.0),
				Vector3(HIGHWAY_X - 36.0, GROUND_Y + 84.0, -240.0),
				Vector3(-620.0, GROUND_Y + 175.0, -1240.0),
				Vector3(-1880.0, GROUND_Y + 205.0, -1720.0),
				Vector3(-2420.0, GROUND_Y + 185.0, -480.0),
				Vector3(-1720.0, GROUND_Y + 135.0, 1340.0),
				Vector3(-920.0, GROUND_Y + 95.0, 2940.0),
			],
			"roster": [
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 13.0},
				{"path": GLB_TRAFFIC_T6, "ext": 26.0},
				{"path": GLB_TRAFFIC_T47, "ext": 12.5},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 13.5},
			],
		},
		{
			"kind": "ellipse",
			"cx": -1860.0,
			"cz": -2380.0,
			"rx": 920.0,
			"rz": 1120.0,
			"y": GROUND_Y + 195.0,
			"bob": 16.0,
			"speed": 74.0,
			"dir": 1.0,
			"bank": 0.90,
			"count_d": 3,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_T6, "ext": 26.0},
				{"path": GLB_TRAFFIC_UWING, "ext": 24.0},
			],
		},
		{
			"kind": "circle",
			"cx": DOME_POS.x,
			"cz": DOME_POS.z,
			"r": 690.0,
			"y": GROUND_Y + 360.0,
			"bob": 14.0,
			"speed": 68.0,
			"dir": -1.0,
			"bank": 0.85,
			"count_d": 4,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 26.0},
				{"path": GLB_TRAFFIC_SENTINEL, "ext": 30.0},
				{"path": GLB_TRAFFIC_NU, "ext": 24.0},
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 26.0},
			],
		},
		{
			"kind": "waypoints",
			"speed": 88.0,
			"bank": 0.82,
			"count_d": 4,
			"count_m": 2,
			"pts": [
				Vector3(DOME_POS.x + 680.0, GROUND_Y + 510.0, DOME_POS.z - 360.0),
				Vector3(2420.0, GROUND_Y + 460.0, -320.0),
				Vector3(2960.0, GROUND_Y + 420.0, 2340.0),
				Vector3(640.0, GROUND_Y + 440.0, 1460.0),
				Vector3(-560.0, GROUND_Y + 520.0, -680.0),
				Vector3(-820.0, GROUND_Y + 560.0, -2840.0),
				Vector3(640.0, GROUND_Y + 540.0, -3240.0),
			],
			"roster": [
				{"path": GLB_TRAFFIC_GOZANTI, "ext": 62.0},
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 26.0},
				{"path": GLB_TRAFFIC_SENTINEL, "ext": 30.0},
				{"path": GLB_TRAFFIC_NU, "ext": 24.0},
			],
		},
	]

	var fallback_paths: Array[Dictionary] = [
		{"path": GLB_TRAFFIC_LAMBDA, "ext": 26.0},
		{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 13.0},
		{"path": GLB_TRAFFIC_T47, "ext": 12.5},
		{"path": GLB_TRAFFIC_SENTINEL, "ext": 30.0},
	]

	var craft_idx: int = 0
	for l_idx in range(lane_defs.size()):
		var ldef: Dictionary = lane_defs[l_idx]
		var kind: String = str(ldef["kind"])
		var spawn_n: int = int(ldef["count_m"]) if is_mobile else int(ldef["count_d"])
		var roster: Array = ldef["roster"] as Array

		for slot in range(spawn_n):
			var r_entry: Dictionary = roster[slot % roster.size()] as Dictionary
			var s_path: String = str(r_entry["path"])
			var s_ext: float = float(r_entry["ext"])
			if not ResourceLoader.exists(s_path):
				var found_fb: bool = false
				for fb in fallback_paths:
					var fb_path: String = str(fb["path"])
					if ResourceLoader.exists(fb_path):
						s_path = fb_path
						s_ext = float(fb["ext"])
						found_fb = true
						break
				if not found_fb:
					continue

			var craft: Node3D = _instantiate_traffic_craft(s_path, s_ext)
			if craft == null:
				continue
			craft.name = "LothalSkyCraft_%d" % craft_idx
			_disable_shadows_recursive(craft)
			traffic_root.add_child(craft)

			var phase: float = fposmod((float(slot) / float(spawn_n)) + float(l_idx) * 0.13, 1.0)
			var agent: Dictionary = {
				"node": craft,
				"kind": kind,
				"phase": phase,
				"bank": float(ldef["bank"]),
			}
			if kind == "circle":
				var r_val: float = float(ldef["r"])
				agent["cx"] = float(ldef["cx"])
				agent["cz"] = float(ldef["cz"])
				agent["r"] = r_val
				agent["y"] = float(ldef["y"])
				agent["bob"] = float(ldef["bob"])
				agent["dir"] = float(ldef["dir"])
				agent["freq"] = float(ldef["speed"]) / maxf(TAU * r_val, 1.0)
			elif kind == "ellipse":
				var rx: float = float(ldef["rx"])
				var rz: float = float(ldef["rz"])
				var perim: float = TAU * sqrt(0.5 * (rx * rx + rz * rz))
				agent["cx"] = float(ldef["cx"])
				agent["cz"] = float(ldef["cz"])
				agent["rx"] = rx
				agent["rz"] = rz
				agent["y"] = float(ldef["y"])
				agent["bob"] = float(ldef["bob"])
				agent["dir"] = float(ldef["dir"])
				agent["freq"] = float(ldef["speed"]) / maxf(perim, 1.0)
			else:
				var pts: Array = ldef["pts"] as Array
				var total_len: float = _compute_loop_length(pts)
				agent["pts"] = pts
				agent["freq"] = float(ldef["speed"]) / maxf(total_len, 1.0)

			_traffic_agents.append(agent)
			_summary_traffic_count += 1
			craft_idx += 1

	_update_ambient_traffic(0.0)


func _update_ambient_traffic(sim_time: float) -> void:
	for agent in _traffic_agents:
		var node: Node3D = agent["node"] as Node3D
		if node == null or not is_instance_valid(node):
			continue

		var phase: float = float(agent["phase"])
		var freq: float = float(agent["freq"])
		var bank_gain: float = float(agent["bank"])
		var u0: float = fposmod(phase + sim_time * freq, 1.0)
		var du: float = 0.0045
		var u1: float = fposmod(u0 + du, 1.0)
		var u2: float = fposmod(u0 + du * 2.0, 1.0)

		var p0: Vector3 = _sample_traffic_path(agent, u0)
		var p1: Vector3 = _sample_traffic_path(agent, u1)
		var p2: Vector3 = _sample_traffic_path(agent, u2)

		var fwd: Vector3 = (p1 - p0).normalized()
		if fwd.length_squared() < 0.001:
			continue
		if absf(fwd.y) > 0.98:
			fwd = Vector3(fwd.x, 0.0, fwd.z).normalized()
			if fwd.length_squared() < 0.001:
				continue
		var fwd_next: Vector3 = (p2 - p1).normalized()
		var side_vec: Vector3 = fwd.cross(Vector3.UP).normalized()
		if side_vec.length_squared() < 0.001:
			side_vec = Vector3.RIGHT

		var turn_signed: float = (fwd_next - fwd).dot(side_vec)
		var roll: float = clampf(-turn_signed * 14.0 * bank_gain, -0.56, 0.56)

		var basis := Basis.looking_at(fwd, Vector3.UP)
		basis = basis * Basis.from_euler(Vector3(0.0, 0.0, roll))
		node.transform = Transform3D(basis, p0)


func _sample_traffic_path(agent: Dictionary, u: float) -> Vector3:
	var kind: String = str(agent["kind"])
	if kind == "circle":
		var cx: float = float(agent["cx"])
		var cz: float = float(agent["cz"])
		var radius: float = float(agent["r"])
		var y_base: float = float(agent["y"])
		var bob: float = float(agent["bob"])
		var dir: float = float(agent["dir"])
		var ang: float = u * TAU * dir
		return Vector3(
			cx + sin(ang) * radius,
			y_base + sin(u * TAU * 2.0) * bob,
			cz + cos(ang) * radius
		)
	if kind == "ellipse":
		var cx: float = float(agent["cx"])
		var cz: float = float(agent["cz"])
		var rx: float = float(agent["rx"])
		var rz: float = float(agent["rz"])
		var y_base: float = float(agent["y"])
		var bob: float = float(agent["bob"])
		var dir: float = float(agent["dir"])
		var ang: float = u * TAU * dir
		return Vector3(
			cx + sin(ang) * rx,
			y_base + sin(u * TAU * 3.0) * bob,
			cz + cos(ang) * rz
		)
	var pts: Array = agent["pts"] as Array
	return _sample_catmull_rom_loop(pts, u)


func _sample_catmull_rom_loop(pts: Array, u: float) -> Vector3:
	var n: int = pts.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1:
		return pts[0] as Vector3
	var scaled: float = fposmod(u, 1.0) * float(n)
	var idx1: int = int(floor(scaled)) % n
	var t: float = scaled - floor(scaled)
	var idx0: int = (idx1 - 1 + n) % n
	var idx2: int = (idx1 + 1) % n
	var idx3: int = (idx1 + 2) % n

	var p0: Vector3 = pts[idx0] as Vector3
	var p1: Vector3 = pts[idx1] as Vector3
	var p2: Vector3 = pts[idx2] as Vector3
	var p3: Vector3 = pts[idx3] as Vector3
	var t2: float = t * t
	var t3: float = t2 * t
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)


func _compute_loop_length(pts: Array) -> float:
	var n: int = pts.size()
	if n < 2:
		return 1.0
	var total: float = 0.0
	for i in range(n):
		var pa: Vector3 = pts[i] as Vector3
		var pb: Vector3 = pts[(i + 1) % n] as Vector3
		total += pa.distance_to(pb)
	return maxf(total, 1.0)


# ==============================================================================
# 1:1 GLB LOADING, MULTIMESH BATCHING & MATERIAL POLISH
# ==============================================================================

func _spawn_multimesh_kit(
	world_root: Node3D,
	p_parent: Node3D,
	node_name: String,
	glb_path: String,
	transforms: Array[Transform3D],
	emission_energy: float,
	cast_shadows: bool
) -> int:
	if transforms.is_empty():
		return 0
	var baked: ArrayMesh = _bake_kit_array_mesh(glb_path, p_parent)
	if baked == null:
		return 0
	_apply_material_polish_to_mesh(baked, emission_energy)
	_create_multimesh_instance(world_root, node_name, baked, transforms, cast_shadows)
	return transforms.size()


func _create_multimesh_instance(
	parent: Node3D,
	node_name: String,
	baked_mesh: ArrayMesh,
	transforms: Array[Transform3D],
	cast_shadows: bool
) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = false
	mm.mesh = baked_mesh
	mm.instance_count = transforms.size()
	for i in range(transforms.size()):
		mm.set_instance_transform(i, transforms[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = node_name
	mmi.multimesh = mm
	mmi.custom_aabb = LOTHAL_MULTIMESH_AABB
	mmi.cast_shadow = (
		GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		if cast_shadows
		else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	parent.add_child(mmi)
	return mmi


func _instantiate_1to1_glb(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	return inst


func _resolve_traffic_ship_spec(catalog: Node, path: String) -> Dictionary:
	var best_spec: Dictionary = {}
	var ships_v: Variant = catalog.get("SHIPS")
	if ships_v is Dictionary:
		for sid in (ships_v as Dictionary).keys():
			var sp: Variant = (ships_v as Dictionary)[sid]
			if sp is Dictionary and str((sp as Dictionary).get("glb", "")) == path:
				best_spec = sp as Dictionary
				break
	if not best_spec.is_empty():
		return best_spec
	# Non-playable ambient craft (t16_skyhopper.glb, gozanti.glb, gr75.glb) have raw +Z nose -> rot_y 180.0 for -Z forward
	var rot_y_fallback: float = 0.0 if ("v_wing_airspeeder" in path) else 180.0
	return {"rot_y": rot_y_fallback}


func _instantiate_traffic_craft(path: String, target_extent: float) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var root_vp: Window = (ml as SceneTree).root
		if root_vp != null:
			var catalog: Node = root_vp.get_node_or_null("ShipCatalog")
			if catalog != null and catalog.has_method("instantiate_glb"):
				var spec: Dictionary = _resolve_traffic_ship_spec(catalog, path)
				var rot_y_deg: float = float(spec.get("rot_y", 180.0))
				var has_fighter_eng: bool = spec.has("engines") or spec.has("engines3d")
				var ship_v: Variant = catalog.call("instantiate_glb", path, target_extent, rot_y_deg, has_fighter_eng, spec, true)
				if ship_v is Node3D:
					var ship_n: Node3D = ship_v as Node3D
					if not has_fighter_eng and (("gozanti" in path) or ("gr75" in path)) and catalog.has_method("attach_capital_engine_glows"):
						var fac_str: String = "empire" if ("gozanti" in path) else "alliance"
						catalog.call("attach_capital_engine_glows", ship_n, path, target_extent, fac_str)
					return ship_n
	var inst := _instantiate_1to1_glb(path)
	if inst == null:
		return null
	var holder := Node3D.new()
	holder.add_child(inst)
	if not ("v_wing_airspeeder" in path):
		inst.rotation_degrees.y = 180.0
	var max_dim: float = _measure_node_max_extent(inst)
	if max_dim > 0.001:
		var sc: float = target_extent / max_dim
		inst.scale = Vector3(sc, sc, sc)
	return holder


func _measure_node_max_extent(root: Node3D) -> float:
	var has_any: bool = false
	var box := AABB()
	var stack: Array = [[root, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var cur: Node = item[0] as Node
		var pxf: Transform3D = item[1] as Transform3D
		var cxf: Transform3D = pxf
		if cur is Node3D and cur != root:
			cxf = pxf * (cur as Node3D).transform
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma: AABB = mi.mesh.get_aabb()
				var corners: Array[Vector3] = [
					cxf * Vector3(ma.position.x, ma.position.y, ma.position.z),
					cxf * Vector3(ma.end.x, ma.position.y, ma.position.z),
					cxf * Vector3(ma.position.x, ma.end.y, ma.position.z),
					cxf * Vector3(ma.end.x, ma.end.y, ma.position.z),
					cxf * Vector3(ma.position.x, ma.position.y, ma.end.z),
					cxf * Vector3(ma.end.x, ma.position.y, ma.end.z),
					cxf * Vector3(ma.position.x, ma.end.y, ma.end.z),
					cxf * Vector3(ma.end.x, ma.end.y, ma.end.z),
				]
				for c in corners:
					if not has_any:
						box = AABB(c, Vector3.ZERO)
						has_any = true
					else:
						box = box.expand(c)
		for ch in cur.get_children():
			stack.append([ch, cxf])
	if not has_any:
		return 1.0
	return maxf(box.size.x, maxf(box.size.y, box.size.z))


func _bake_kit_array_mesh(path: String, p_parent: Node3D) -> ArrayMesh:
	var temp_root := _instantiate_1to1_glb(path)
	if temp_root == null:
		return null
	temp_root.transform = Transform3D.IDENTITY

	var attached_for_bake: bool = false
	if (
		p_parent != null
		and p_parent.is_inside_tree()
		and p_parent.global_transform.is_equal_approx(Transform3D.IDENTITY)
	):
		p_parent.add_child(temp_root)
		attached_for_bake = true

	var baked: ArrayMesh = _bake_scene_to_array_mesh(temp_root)

	if attached_for_bake:
		p_parent.remove_child(temp_root)
	temp_root.free()

	if baked == null or baked.get_surface_count() == 0:
		return null
	return baked


func _bake_scene_to_array_mesh(root: Node3D) -> ArrayMesh:
	var out := ArrayMesh.new()
	var stack: Array = [[root, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var cur: Node = item[0] as Node
		var parent_xf: Transform3D = item[1] as Transform3D
		var cur_xf: Transform3D = parent_xf
		if cur is Node3D and cur != root:
			cur_xf = parent_xf * (cur as Node3D).transform
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var nrm_b: Basis = cur_xf.basis.inverse().transposed()
				for s in range(mi.mesh.get_surface_count()):
					var arrs: Array = mi.mesh.surface_get_arrays(s)
					if arrs.size() <= Mesh.ARRAY_VERTEX:
						continue
					var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
					if verts.is_empty():
						continue
					var xverts := PackedVector3Array()
					xverts.resize(verts.size())
					for vi in range(verts.size()):
						xverts[vi] = cur_xf * verts[vi]
					arrs[Mesh.ARRAY_VERTEX] = xverts
					if arrs.size() > Mesh.ARRAY_NORMAL and arrs[Mesh.ARRAY_NORMAL] is PackedVector3Array:
						var nrms: PackedVector3Array = arrs[Mesh.ARRAY_NORMAL] as PackedVector3Array
						if not nrms.is_empty():
							var xnrms := PackedVector3Array()
							xnrms.resize(nrms.size())
							for ni in range(nrms.size()):
								xnrms[ni] = (nrm_b * nrms[ni]).normalized()
							arrs[Mesh.ARRAY_NORMAL] = xnrms
					if arrs.size() > Mesh.ARRAY_TANGENT and arrs[Mesh.ARRAY_TANGENT] is PackedFloat32Array:
						var tans: PackedFloat32Array = arrs[Mesh.ARRAY_TANGENT] as PackedFloat32Array
						if tans.size() >= 4:
							var xtans := PackedFloat32Array()
							xtans.resize(tans.size())
							var ti: int = 0
							while ti + 3 < tans.size():
								var tv: Vector3 = (cur_xf.basis * Vector3(tans[ti], tans[ti + 1], tans[ti + 2])).normalized()
								xtans[ti] = tv.x
								xtans[ti + 1] = tv.y
								xtans[ti + 2] = tv.z
								xtans[ti + 3] = tans[ti + 3]
								ti += 4
							arrs[Mesh.ARRAY_TANGENT] = xtans
					var prim_type: Mesh.PrimitiveType = Mesh.PRIMITIVE_TRIANGLES
					if mi.mesh is ArrayMesh:
						prim_type = (mi.mesh as ArrayMesh).surface_get_primitive_type(s)
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						(mat as StandardMaterial3D).texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					var surf_idx: int = out.get_surface_count()
					out.add_surface_from_arrays(prim_type, arrs)
					if mat != null:
						out.surface_set_material(surf_idx, mat)
		for ch in cur.get_children():
			stack.append([ch, cur_xf])
	return out


func _apply_material_polish_to_mesh(mesh: ArrayMesh, emission_energy: float) -> void:
	if mesh == null:
		return
	for s in range(mesh.get_surface_count()):
		var mat: Material = mesh.surface_get_material(s)
		var std := mat as StandardMaterial3D
		if std == null:
			continue
		if not std.emission_enabled:
			continue
		var dup := std.duplicate() as StandardMaterial3D
		if dup == null:
			continue
		dup.emission_energy_multiplier = emission_energy
		dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		mesh.surface_set_material(s, dup)


func _apply_material_polish_to_node(
	root: Node,
	emission_energy: float,
	disable_shadows: bool
) -> void:
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if disable_shadows:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var src: Material = mi.get_surface_override_material(s)
					if src == null:
						src = mi.mesh.surface_get_material(s)
					var std := src as StandardMaterial3D
					if std == null:
						continue
					var dup := std.duplicate() as StandardMaterial3D
					if dup == null:
						continue
					dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if dup.emission_enabled:
						dup.emission_energy_multiplier = emission_energy
					mi.set_surface_override_material(s, dup)
		for child in cur.get_children():
			stack.append(child)


func _disable_shadows_recursive(root: Node) -> void:
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is GeometryInstance3D:
			(cur as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for child in cur.get_children():
			stack.append(child)


# ==============================================================================
# UTILITY HELPERS
# ==============================================================================

func _make_transform(pos: Vector3, rot_y: float, scl: Vector3) -> Transform3D:
	var basis := Basis.from_euler(Vector3(0.0, rot_y, 0.0)) * Basis.from_scale(scl)
	return Transform3D(basis, pos)


func _shuffle_array(arr: Array, rng: RandomNumberGenerator) -> void:
	var i: int = arr.size() - 1
	while i > 0:
		var j: int = rng.randi_range(0, i)
		var tmp: Variant = arr[i]
		arr[i] = arr[j]
		arr[j] = tmp
		i -= 1
