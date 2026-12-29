class_name LothalCityDirector
extends Node3D

# ==============================================================================
# Lothal AAA Megacity Director & Planetary Geography Architect (Omega Squadrons)
# Builds the 4.2 km Live-Action Ahsoka + Star Wars Rebels Lothal Capital City,
# Sparkling Blue Lothal Sea, Rolling Golden-Wheat Prairie, 2.4 km Elevated
# Highway, Ezra's Lonely Comms Tower, Conical Rock Monoliths, and Colossal
# Imperial Planetary Occupation Dome using 1:1 meter-scale AAA GLB kits,
# GPU MultiMeshInstance3D batching, lightweight skyline colliders, and living
# coastal skiff + aerial sky traffic.
#
# Strictly 7-bit ASCII. Pure spatial shaders (no screen-buffer reads).
# Uses ResourceLoader.exists only for runtime resource checks.
# ==============================================================================

# World elevation & landmark anchor constants (native 1:1 meter Godot world)
const GROUND_Y: float = -124.0
const WATER_Y: float = -128.5
const SEA_FLOOR_Y: float = -148.0

const CITY_CENTER := Vector2(-220.0, -940.0)
const DOME_POS := Vector3(540.0, GROUND_Y, -1180.0)
const NEEDLE_POS := Vector3(-240.0, GROUND_Y, -980.0)
const GOVERNOR_POS := Vector3(-520.0, GROUND_Y, -780.0)
const COMMS_TOWER_XZ := Vector2(920.0, 260.0)

const HIGHWAY_X: float = -190.0
const HIGHWAY_Z_START: float = -540.0
const HIGHWAY_SEG_LEN: float = 240.0
const HIGHWAY_SEG_COUNT: int = 10
const HIGHWAY_CORRIDOR_HALF_W: float = 90.0
const HIGHWAY_CLEAR_HALF_W: float = 72.0

const DOME_EXCLUSION_RADIUS_M: float = 420.0
const SPIRE_SPIRE_MIN_GAP_M: float = 8.0
const SPIRE_BLOCK_MIN_GAP_M: float = 5.0
const BLOCK_BLOCK_MIN_GAP_M: float = 3.5

# Generous world-space MultiMesh frustum bounds covering the entire 10.4 km world
const LOTHAL_MULTIMESH_AABB: AABB = AABB(
	Vector3(-5800.0, -320.0, -6000.0),
	Vector3(11800.0, 1400.0, 11800.0)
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
const CITY_WINDOW_ENERGY: float = 1.20
const IMPERIAL_DOME_WINDOW_ENERGY: float = 1.85

# ==============================================================================
# CUSTOM FORWARD+ PBR SHADERS (PURE SPATIAL, NO SCREEN-BUFFER READS)
# ==============================================================================

const LOTHAL_PRAIRIE_SHADER: String = """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform float water_y = -128.5;
uniform float ground_y = -124.0;
uniform vec2 city_center = vec2(-220.0, -940.0);
uniform vec2 dome_center = vec2(540.0, -1180.0);
uniform vec3 sun_dir = vec3(-0.42, 0.38, -0.82);
uniform vec3 haze_col : source_color = vec3(0.76, 0.74, 0.62);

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

float lp_eval_micro_height(vec2 wp, float beach_w, float city_w) {
	float grass_h = lp_noise(wp * 0.24) * 0.58 + lp_noise(wp * 0.92 + vec2(1.7, -2.3)) * 0.42;
	float ripple = sin(wp.x * 0.85 + wp.y * 0.52 + lp_noise(wp * 0.06) * 4.5) * 0.5 + 0.5;
	float sand_h = ripple * 0.60 + lp_noise(wp * 1.45) * 0.40;
	float stone_h = lp_noise(wp * 0.18) * 0.45 + lp_noise(wp * 0.72) * 0.35;
	float h = mix(grass_h, stone_h, city_w * 0.75);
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
	float detail_atten = exp(-cam_dist * 0.00080);

	// Multi-scale organic Lothal prairie noise
	float n_macro = lp_fbm3(wp * 0.0014 + vec2(1.9, -3.1));
	float n_patch = lp_fbm3(wp * 0.0062 + vec2(-4.2, 2.7));
	float n_tuft = lp_fbm3(wp * 0.042 + vec2(6.3, -2.4));
	float n_fine = lp_noise(wp * 0.28 + vec2(-1.4, 5.2));

	// Wind-swept golden-wheat shimmer sweeping gently across the steppe
	float wind_phase = wp.x * 0.016 + wp.y * 0.011 - TIME * 1.05 + n_patch * 5.0;
	float wind_wave = sin(wind_phase) * 0.5 + 0.5;

	// Ahsoka / Rebels Lothal linear PBR golden-wheat, bronze-steppe, olive valley & coastal sand palette
	vec3 wheat_bright = vec3(0.365, 0.268, 0.078);
	vec3 wheat_rich = vec3(0.228, 0.168, 0.044);
	vec3 wheat_amber = vec3(0.305, 0.192, 0.048);
	vec3 valley_olive = vec3(0.118, 0.158, 0.042);
	vec3 valley_deep = vec3(0.068, 0.105, 0.028);
	vec3 slope_ochre = vec3(0.245, 0.175, 0.082);
	vec3 dry_sand = vec3(0.460, 0.380, 0.215);
	vec3 wet_sand = vec3(0.145, 0.122, 0.075);
	vec3 sub_sand = vec3(0.048, 0.152, 0.195);
	vec3 city_stone = vec3(0.560, 0.535, 0.475);
	vec3 dome_ferro = vec3(0.095, 0.108, 0.126);

	// Golden-wheat prairie with mottled sunlight patches & lush olive-green valleys
	float elev_t = clamp((v_world.y - ground_y) / 72.0, 0.0, 1.0);
	float valley_raw = (1.0 - smoothstep(0.06, 0.54, elev_t)) * 0.52 + (1.0 - n_macro) * 0.58 - 0.16;
	float valley_w = smoothstep(0.28, 0.78, valley_raw + (n_patch - 0.5) * 0.36);

	vec3 wheat_col = mix(
		wheat_rich,
		wheat_bright,
		clamp(n_macro * 0.52 + n_patch * 0.34 + wind_wave * 0.18 * detail_atten, 0.0, 1.0)
	);
	wheat_col = mix(wheat_col, wheat_amber, smoothstep(0.48, 0.86, n_tuft) * 0.32);

	vec3 olive_col = mix(valley_deep, valley_olive, clamp(n_patch * 0.64 + n_tuft * 0.36, 0.0, 1.0));
	vec3 prairie_col = mix(wheat_col, olive_col, valley_w * 0.70);
	prairie_col = mix(prairie_col, slope_ochre, smoothstep(0.13, 0.34, slope) * 0.62);
	// Crisp windswept golden-wheat grass texture micro-contrast
	float grass_streak = lp_fbm3(vec2(wp.x * 0.018, wp.y * 0.052) + vec2(3.2, -1.8));
	prairie_col = mix(prairie_col * 0.80, prairie_col * 1.16, grass_streak);
	prairie_col *= (0.86 + 0.28 * (n_fine - 0.5) * detail_atten);

	// Sun-bleached limestone & manicured park apron beneath Capital City
	float d_city = length(wp - city_center);
	float city_mask = (1.0 - smoothstep(700.0, 1060.0, d_city)) * smoothstep(3.2, 4.3, h_sea);
	vec3 city_pave = mix(
		city_stone * (0.92 + 0.14 * n_tuft),
		olive_col * 1.16,
		smoothstep(0.54, 0.82, n_patch) * 0.38
	);
	prairie_col = mix(prairie_col, city_pave, city_mask * 0.76);

	// Dark Imperial ferrocrete perimeter pad beneath the Imperial Dome
	float d_dome = length(wp - dome_center);
	float dome_mask = (1.0 - smoothstep(338.0, 415.0, d_dome)) * smoothstep(2.4, 4.0, h_sea);
	vec3 dome_pad = dome_ferro * (0.90 + 0.16 * n_tuft);
	prairie_col = mix(prairie_col, dome_pad, dome_mask * 0.92);

	// Wet & dry sandy coastal shoreline band hugging WATER_Y
	float coast_jitter = (n_patch - 0.5) * 0.68 + (n_tuft - 0.5) * 0.32;
	float h_coast = h_sea + coast_jitter;
	float wet_w = (1.0 - smoothstep(0.06, 1.50, h_coast)) * smoothstep(-1.4, -0.05, h_sea);
	float beach_w = 1.0 - smoothstep(1.30, 3.60, h_coast);

	vec3 sand_col = mix(dry_sand * (0.92 + 0.14 * n_fine), wet_sand * (0.90 + 0.16 * n_fine), clamp(wet_w * 0.94, 0.0, 0.95));
	sand_col = mix(sub_sand, sand_col, smoothstep(-2.4, 0.15, h_sea));
	vec3 col = mix(prairie_col, sand_col, clamp(beach_w, 0.0, 1.0));

	// Subtle sunlit wheat stalk grazing sheen
	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	float graz = pow(1.0 - clamp(dot(v_normal_w, view_w), 0.0, 1.0), 3.0);
	float sun_wrap = clamp(dot(v_normal_w, ld) * 0.5 + 0.5, 0.0, 1.0);
	float grass_only = (1.0 - clamp(beach_w, 0.0, 1.0)) * (1.0 - city_mask * 0.85) * (1.0 - dome_mask);
	col += vec3(0.065, 0.048, 0.014) * graz * sun_wrap * (0.55 + 0.45 * wind_wave) * grass_only * detail_atten;

	// World-space micro-normal detail perturbation
	if (detail_atten > 0.04) {
		float eps = 0.42;
		float h0 = lp_eval_micro_height(wp, clamp(beach_w, 0.0, 1.0), city_mask);
		float hx = lp_eval_micro_height(wp + vec2(eps, 0.0), clamp(beach_w, 0.0, 1.0), city_mask);
		float hz = lp_eval_micro_height(wp + vec2(0.0, eps), clamp(beach_w, 0.0, 1.0), city_mask);
		float n_str = mix(0.42, 0.24, city_mask) * detail_atten;
		vec3 nw = normalize(v_normal_w + vec3((h0 - hx) * n_str, 0.0, (h0 - hz) * n_str));
		NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	}

	// Gentle distant atmospheric horizon blend (keeps golden steppe rich!)
	float atmo_k = clamp(smoothstep(3800.0, 9600.0, cam_dist) * 0.32, 0.0, 0.34);
	col = mix(col, haze_col * vec3(0.68, 0.72, 0.74), atmo_k);

	float rgh = mix(0.87, 0.78, city_mask);
	rgh = mix(rgh, 0.68, dome_mask);
	rgh = mix(rgh, 0.82, clamp(beach_w, 0.0, 1.0));
	rgh = mix(rgh, 0.22, clamp(wet_w, 0.0, 1.0));

	ALBEDO = col;
	ROUGHNESS = clamp(rgh, 0.14, 0.96);
	METALLIC = 0.0;
	SPECULAR = mix(0.28, 0.68, clamp(wet_w, 0.0, 1.0));
}
"""

const LOTHAL_SEA_SHADER: String = """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform vec3 sun_dir = vec3(-0.42, 0.38, -0.82);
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
	float wx_shore = -980.0 + sin(wp.y * 0.0012) * 160.0;
	float wz_shore = -1780.0 + cos(wp.x * 0.0009) * 180.0;
	return ls_smin(wp.x - wx_shore, wp.y - wz_shore, 260.0);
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
	float swell_atten = smoothstep(-20.0, 220.0, -sd);
	vec3 disp = vec3(0.0);
	vec3 dpdx = vec3(1.0, 0.0, 0.0);
	vec3 dpdz = vec3(0.0, 0.0, 1.0);
	float crest = 0.0;
	ls_gerstner(w0.xz, normalize(vec2(0.82, 0.57)), 0.018, 0.46 * swell_atten, 1.15, 0.35, TIME, disp, dpdx, dpdz, crest);
	ls_gerstner(w0.xz, normalize(vec2(-0.56, 0.83)), 0.029, 0.28 * swell_atten, 1.42, 0.30, TIME, disp, dpdx, dpdz, crest);
	VERTEX += disp;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_wave_n = normalize(cross(dpdz, dpdx));
	v_crest = crest;
}

void fragment() {
	vec2 wp = v_world.xz;
	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float detail_atten = exp(-cam_dist * 0.00055);
	float sd = ls_shore_sd(wp);
	float offshore = max(0.0, -sd);

	// Dual-scrolling wave normal perturbation + sparkling capillary ripples
	float eps = mix(0.65, 2.20, clamp(cam_dist * 0.00035, 0.0, 1.0));
	float h0 = ls_eval_wave_detail(wp, TIME);
	float hx = ls_eval_wave_detail(wp + vec2(eps, 0.0), TIME);
	float hz = ls_eval_wave_detail(wp + vec2(0.0, eps), TIME);
	float bump_str = 0.22 * (0.28 + 0.72 * detail_atten);
	vec3 nw = normalize(v_wave_n + vec3((h0 - hx) * bump_str, 0.0, (h0 - hz) * bump_str));
	NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);

	// Cerulean-sapphire deep sea -> coastal azure -> shallow turquoise shoreline
	float shoal_n = ls_fbm2(wp * 0.0038 + vec2(1.4, -2.6));
	float shallow_t = 1.0 - smoothstep(10.0, 290.0 + (shoal_n - 0.5) * 90.0, offshore);
	float deep_t = smoothstep(180.0, 920.0, offshore);
	vec3 water_col = mix(mid_col, deep_col, deep_t);
	water_col = mix(water_col, shallow_col, shallow_t);

	// Fresnel sunlit sky reflection & crisp sun specular glints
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

	// Subtle animated shoreline surf foam & occasional offshore swell sparkle
	float surf_n = ls_fbm2(wp * 0.042 + vec2(TIME * 0.14, -TIME * 0.11));
	float surf_wave = sin(offshore * 0.28 - TIME * 1.65 + surf_n * 4.2) * 0.5 + 0.5;
	float shore_band = (1.0 - smoothstep(2.0, 38.0, offshore)) * smoothstep(-10.0, 3.0, -sd);
	float shore_foam = shore_band * smoothstep(0.36, 0.80, surf_wave * 0.68 + surf_n * 0.52);
	float edge_lace = (1.0 - smoothstep(0.0, 11.0, offshore)) * smoothstep(0.28, 0.66, surf_n) * 0.85;
	float crest_foam = smoothstep(0.56, 0.88, v_crest * 1.15 + surf_n * 0.35) * smoothstep(140.0, 420.0, offshore) * 0.26 * detail_atten;
	float foam_w = clamp(max(max(shore_foam, edge_lace), crest_foam), 0.0, 0.92);

	col = mix(col, foam_col, foam_w);

	// Subtle far horizon marine mist (keeps deep sapphire Lothal Sea richly blue!)
	float hor_fade = clamp(smoothstep(4600.0, 11800.0, cam_dist) * 0.36, 0.0, 0.38);
	col = mix(col, vec3(0.22, 0.38, 0.54), hor_fade);

	ALBEDO = col;
	EMISSION = sun_col * (glint_sharp + glint_broad) * (1.0 - foam_w * 0.75) * (1.0 - hor_fade * 0.70);
	ROUGHNESS = clamp(mix(0.09, 0.44, foam_w), 0.06, 0.85);
	METALLIC = 0.04;
	SPECULAR = mix(0.76, 0.22, foam_w);
}
"""

# ==============================================================================
# RUNTIME STATE & TELEMETRY
# ==============================================================================

var _world_root: Node3D = null
var _placed_circles: Array[Dictionary] = []
var _anchor_spires: Array[Dictionary] = []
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
# STATIC TERRAIN & CURVED COASTLINE HEIGHT SAMPLER
# ==============================================================================

static func _hash2(ix: float, iz: float) -> float:
	var n: float = sin(ix * 127.1 + iz * 311.7) * 43758.5453123
	return n - floorf(n)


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


static func sample_shore_signed_dist(wx: float, wz: float) -> float:
	# Positive = inland dry Lothal steppe; 0.0 = curved coastal waterline;
	# Negative = offshore Lothal Sea bay basin (west & northwest of Capital City).
	var wx_shore: float = -980.0 + sin(wz * 0.0012) * 160.0
	var wz_shore: float = -1780.0 + cos(wx * 0.0009) * 180.0
	var d_west: float = wx - wx_shore
	var d_north: float = wz - wz_shore
	return _smin(d_west, d_north, 260.0)


static func sample_steppe_y(wx: float, wz: float) -> float:
	# 1. Lush rolling golden-wheat Lothal prairie hills east & south (+10..+115m)
	var n_broad: float = _fbm(wx * 0.00072 + 1.37, wz * 0.00072 - 2.14)
	var n_roll: float = _fbm(wx * 0.00185 - 3.42, wz * 0.00185 + 1.88)

	var east_rise: float = _sstep(620.0, 2900.0, wx)
	var south_rise: float = _sstep(220.0, 2700.0, wz)
	var hill_zone: float = clampf(maxf(east_rise, south_rise) + east_rise * south_rise * 0.22, 0.0, 1.0)

	var gentle_swell: float = maxf((n_broad - 0.30) * 42.0 + (n_roll - 0.45) * 15.0, 0.0)
	var hill_h: float = 10.0 + hill_zone * (32.0 + n_broad * 62.0 + n_roll * 14.0) + gentle_swell * 0.32

	# Dedicated scenic golden hilltop knoll for Ezra's lonely Comms Tower (920, 260)
	var d_comms: float = Vector2(wx - COMMS_TOWER_XZ.x, wz - COMMS_TOWER_XZ.y).length()
	var comms_knoll: float = (1.0 - _sstep(34.0, 260.0, d_comms)) * 22.0

	var prairie_y: float = GROUND_Y + clampf(hill_h + comms_knoll, 0.0, 115.0)

	# 2. Flat coastal city plateau, Imperial Dome plateau & Elevated Highway corridor
	var city_d: float = Vector2(wx - CITY_CENTER.x, wz - CITY_CENTER.y).length()
	var w_city: float = 1.0 - _sstep(1110.0, 1440.0, city_d)

	var dome_d: float = Vector2(wx - DOME_POS.x, wz - DOME_POS.z).length()
	var w_dome: float = 1.0 - _sstep(455.0, 645.0, dome_d)

	# Highway corridor: X in [-280..-100], Z in [-660..+1760] covering all 10 spans
	var hx_d: float = maxf(absf(wx - HIGHWAY_X) - HIGHWAY_CORRIDOR_HALF_W, 0.0)
	var hz_lo: float = maxf(-680.0 - wz, 0.0)
	var hz_hi: float = maxf(wz - 1780.0, 0.0)
	var hwy_dist: float = sqrt(hx_d * hx_d + hz_lo * hz_lo + hz_hi * hz_hi)
	var w_hwy: float = 1.0 - _sstep(0.0, 185.0, hwy_dist)

	var w_flat: float = maxf(w_city, maxf(w_dome, w_hwy))
	var land_y: float = lerpf(prairie_y, GROUND_Y, w_flat)

	# 3. Curved Lothal Sea Bay basin west & northwest of the shoreline (down to -148.0m)
	var shore_sd: float = sample_shore_signed_dist(wx, wz)
	if shore_sd >= 75.0:
		return land_y
	if shore_sd >= 0.0:
		var bank_t: float = _sstep(0.0, 75.0, shore_sd)
		return lerpf(WATER_Y, land_y, bank_t)
	var sea_t: float = _sstep(0.0, 260.0, -shore_sd)
	var seabed_undul: float = (_fbm(wx * 0.0024 + 4.1, wz * 0.0024 - 1.9) - 0.5) * 2.4 * sea_t
	return lerpf(WATER_Y, SEA_FLOOR_Y, sea_t) + seabed_undul


# ==============================================================================
# PUBLIC API: FULL 4.2 KM LOTHAL CAPITAL CITY & COASTAL STEPPE WORLD SETUP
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

	var sun_n: Vector3 = p_sun_dir.normalized() if p_sun_dir.length_squared() > 0.0001 else Vector3(-0.42, 0.38, -0.82).normalized()
	var rng := RandomNumberGenerator.new()
	rng.seed = 4192023

	# 1. Sculpted 10,400m x 10,400m Golden-Wheat Prairie Terrain
	_build_golden_steppe_terrain(world_root, sun_n, p_haze_col, p_mobile)

	# 2. Sparkling Blue 12,000m x 12,000m Lothal Coastal Sea
	_build_lothal_coastal_sea(world_root, sun_n, p_haze_col, p_mobile)

	# 3. Hero Landmarks & Exclusion Reserves (Needle, Governor Saucer, 3 Plazas)
	_spawn_hero_city_landmarks(world_root, p_mobile)

	# 4. Colossal Ominous Imperial Dome + Pulsing Ice-Blue Repulsor Glow
	_spawn_imperial_dome(world_root, p_mobile)

	# 5. Sweeping 2.4 km Elevated Lothal Highway (10 contiguous 240m spans)
	_spawn_elevated_highway(world_root, p_parent, p_mobile)

	# 6. Ezra's Lonely 220m Comms Tower on its Golden Prairie Hilltop
	_spawn_ezra_comms_tower(world_root, p_mobile)

	# 7. 9 Curved White Waterfront Harbor Piers & Beacon Towers hugging the bay
	_spawn_waterfront_piers(world_root, p_parent, p_mobile)

	# 8. 14 Anchored Elevated Skywalk Bridges + Dedicated Anchor Spires (ZERO floating ends!)
	var skywalk_target: int = 8 if p_mobile else 14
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

	# 9. Cathedral Bell-Curve Forest of 96+ Tall White Spires (104 desktop / 56 mobile)
	var spire_target_total: int = 56 if p_mobile else 104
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

	# 10. 115+ Low-Rise White Beehive Dome Quarters & Striped Cylinder Blocks (126 desktop / 64 mobile)
	var lowrise_target: int = 64 if p_mobile else 126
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
	var max_spire_colliders: int = 20 if p_mobile else 36
	var active_bridges: Array = skywalk_entries if bridge_spawned > 0 else []
	_build_skyline_colliders(world_root, spire_records, max_spire_colliders, active_bridges)

	# 12. 18 White Coastal Sailing Skiffs gliding smoothly across the Lothal Sea bay
	_spawn_coastal_sea_skiffs(world_root, p_parent, rng, 18)

	# 13. 28 Sculpted Conical Prairie Rock Monoliths across east, south & far NE hills
	var mesa_target: int = 20 if p_mobile else 28
	_spawn_prairie_rock_mesas(world_root, p_parent, rng, mesa_target)

	# 14. 22 Ambient Lothal Sky Traffic Craft (white airspeeders & Imperial shuttles)
	_spawn_ambient_sky_traffic(world_root, p_mobile)

	return {
		"root": world_root,
		"building_count": _summary_building_count,
		"spire_count": _summary_spire_count,
		"dome_pos": DOME_POS,
		"city_center": CITY_CENTER,
		"highway_segments": _summary_highway_segments,
		"skiff_count": _summary_skiff_count,
		"traffic_count": _summary_traffic_count,
		"skywalk_count": _summary_skywalk_count,
		"pier_count": _summary_pier_count,
		"mesa_count": _summary_mesa_count,
	}


func get_city_summary() -> Dictionary:
	return {
		"building_count": _summary_building_count,
		"spire_count": _summary_spire_count,
		"dome_pos": DOME_POS,
		"city_center": CITY_CENTER,
		"highway_segments": _summary_highway_segments,
		"skiff_count": _summary_skiff_count,
		"traffic_count": _summary_traffic_count,
		"skywalk_count": _summary_skywalk_count,
		"pier_count": _summary_pier_count,
		"mesa_count": _summary_mesa_count,
	}


func _reset_state() -> void:
	_placed_circles.clear()
	_anchor_spires.clear()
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


# ==============================================================================
# 1. GOLDEN-WHEAT PRAIRIE TERRAIN & 2. SPARKLING BLUE LOTHAL SEA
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

	var subdiv: int = 96 if is_mobile else 160
	var terr_mi: MeshInstance3D = _build_sculpted_terrain_mesh(
		"LothalGoldenSteppeTerrain",
		10400.0,
		subdiv,
		Vector2(180.0, -480.0),
		mat,
		64.0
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
	plane.size = Vector2(12000.0, 12000.0)
	plane.subdivide_width = 64 if is_mobile else 128
	plane.subdivide_depth = 64 if is_mobile else 128

	var sea_mi := MeshInstance3D.new()
	sea_mi.name = "LothalCoastalSea"
	sea_mi.mesh = plane
	sea_mi.material_override = mat
	sea_mi.position = Vector3(-1200.0, WATER_Y, -1600.0)
	sea_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	world_root.add_child(sea_mi)


# ==============================================================================
# 3. HERO LANDMARKS, 4. IMPERIAL DOME, 5. ELEVATED HIGHWAY, 6. EZRA'S TOWER
# ==============================================================================

func _spawn_hero_city_landmarks(world_root: Node3D, is_mobile: bool) -> void:
	# Hero 1: 640m Central Needle Spire at (-240, GROUND_Y, -980)
	_register_placed(NEEDLE_POS.x, NEEDLE_POS.z, 76.0, true)
	var needle := _instantiate_1to1_glb(GLB_HERO_NEEDLE)
	if needle != null:
		needle.name = "LothalCentralNeedleAAA"
		needle.transform = Transform3D(Basis.IDENTITY, NEEDLE_POS)
		_apply_material_polish_to_node(needle, CITY_WINDOW_ENERGY, false)
		world_root.add_child(needle)
		CollisionBaker.attach_mesh_colliders(needle, 2, false, 4.0)
		_summary_building_count += 1
		_summary_spire_count += 1

	# Pinnacle warm daylight beacon light on Central Needle
	if not is_mobile:
		var needle_beacon := OmniLight3D.new()
		needle_beacon.name = "LothalNeedleCrownLight"
		needle_beacon.position = NEEDLE_POS + Vector3(0.0, 620.0, 0.0)
		needle_beacon.light_color = Color(1.0, 0.90, 0.68)
		needle_beacon.light_energy = 2.6
		needle_beacon.omni_range = 240.0
		needle_beacon.omni_attenuation = 1.4
		needle_beacon.shadow_enabled = false
		world_root.add_child(needle_beacon)

	# Hero 2: 340m Governor's Capitol Saucer Spire at (-520, GROUND_Y, -780)
	_register_placed(GOVERNOR_POS.x, GOVERNOR_POS.z, 86.0, true)
	var gov := _instantiate_1to1_glb(GLB_GOVERNOR_SAUCER)
	if gov != null:
		gov.name = "LothalGovernorSaucerAAA"
		gov.transform = _make_transform(GOVERNOR_POS, deg_to_rad(28.0), Vector3.ONE)
		_apply_material_polish_to_node(gov, CITY_WINDOW_ENERGY, false)
		world_root.add_child(gov)
		CollisionBaker.attach_mesh_colliders(gov, 2, false, 4.0)
		_summary_building_count += 1
		_summary_spire_count += 1

	# Hero 3: 3 Ahsoka Ceremonial Hanging-Garden Plazas
	var plaza_specs: Array[Dictionary] = [
		{"pos": Vector3(-140.0, GROUND_Y, -740.0), "rot_y": 0.0},
		{"pos": Vector3(-440.0, GROUND_Y, -1060.0), "rot_y": -1.12},
		{"pos": Vector3(-260.0, GROUND_Y, -1240.0), "rot_y": 0.24},
	]
	for p_idx in range(plaza_specs.size()):
		var pspec: Dictionary = plaza_specs[p_idx]
		var ppos: Vector3 = pspec["pos"] as Vector3
		var prot: float = float(pspec["rot_y"])
		_register_placed(ppos.x, ppos.z, 124.0, false)

		var plaza := _instantiate_1to1_glb(GLB_CEREMONIAL_PLAZA)
		if plaza == null:
			continue
		plaza.name = "LothalCeremonialPlaza_%d" % p_idx
		plaza.transform = _make_transform(ppos, prot, Vector3.ONE)
		_apply_material_polish_to_node(plaza, CITY_WINDOW_ENERGY, is_mobile and p_idx > 0)
		world_root.add_child(plaza)
		if (not is_mobile) or p_idx == 0:
			CollisionBaker.attach_mesh_colliders(plaza, 2, false, 4.0)
		_summary_building_count += 1


func _spawn_imperial_dome(world_root: Node3D, is_mobile: bool) -> void:
	var dome := _instantiate_1to1_glb(GLB_IMPERIAL_DOME)
	if dome != null:
		dome.name = "LothalImperialDomeAAA"
		dome.transform = _make_transform(DOME_POS, deg_to_rad(-18.0), Vector3.ONE)
		_apply_material_polish_to_node(dome, IMPERIAL_DOME_WINDOW_ENERGY, false)
		world_root.add_child(dome)
		CollisionBaker.attach_mesh_colliders(dome, 2, false, 4.0)
		_summary_building_count += 1

	# Ominous pulsing ice-blue under-dome repulsor glow lights
	var core_glow := OmniLight3D.new()
	core_glow.name = "LothalDomeRepulsorGlow"
	core_glow.position = DOME_POS + Vector3(0.0, 26.0, 0.0)
	core_glow.light_color = Color(0.26, 0.78, 1.0)
	core_glow.light_energy = 4.2
	core_glow.omni_range = 490.0
	core_glow.omni_attenuation = 1.25
	core_glow.shadow_enabled = false
	world_root.add_child(core_glow)
	_dome_repulsor_lights.append(core_glow)

	if not is_mobile:
		var flank_offsets: Array[Vector3] = [
			Vector3(-185.0, 24.0, 115.0),
			Vector3(185.0, 24.0, 115.0),
		]
		for f_idx in range(flank_offsets.size()):
			var fl := OmniLight3D.new()
			fl.name = "LothalDomeRepulsorFlank_%d" % f_idx
			fl.position = DOME_POS + flank_offsets[f_idx]
			fl.light_color = Color(0.22, 0.70, 0.98)
			fl.light_energy = 2.6
			fl.omni_range = 310.0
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
		var base_e: float = 4.2 if i == 0 else 2.6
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

	# Verify orientation via AABB (expected 240m along local Z; auto-rotate if along X)
	var hb: AABB = baked.get_aabb()
	var rot_y: float = (PI * 0.5) if (hb.size.x > hb.size.z * 1.5) else 0.0

	var xforms: Array[Transform3D] = []
	for i in range(HIGHWAY_SEG_COUNT):
		var seg_z: float = HIGHWAY_Z_START + float(i) * HIGHWAY_SEG_LEN
		xforms.append(_make_transform(Vector3(HIGHWAY_X, GROUND_Y, seg_z), rot_y, Vector3.ONE))

	_create_multimesh_instance(
		world_root,
		"LothalElevatedHighway",
		baked,
		xforms,
		not is_mobile
	)
	_summary_highway_segments = xforms.size()

	# Clean deck-slab collider spanning all 10 segments (2,400m) with airspace open underneath
	var body := StaticBody3D.new()
	body.name = "LothalElevatedHighwayCollider"
	body.collision_layer = 2
	body.collision_mask = 0
	world_root.add_child(body)

	var total_len: float = float(HIGHWAY_SEG_COUNT) * HIGHWAY_SEG_LEN
	var mid_z: float = HIGHWAY_Z_START + (float(HIGHWAY_SEG_COUNT - 1) * 0.5) * HIGHWAY_SEG_LEN
	var deck_shape := BoxShape3D.new()
	deck_shape.size = Vector3(38.0, 5.0, total_len)
	var cs := CollisionShape3D.new()
	cs.name = "HighwayDeckBox"
	cs.shape = deck_shape
	cs.position = Vector3(HIGHWAY_X, GROUND_Y + 9.5, mid_z)
	body.add_child(cs)


func _spawn_ezra_comms_tower(world_root: Node3D, is_mobile: bool) -> void:
	var ty: float = sample_steppe_y(COMMS_TOWER_XZ.x, COMMS_TOWER_XZ.y)
	var pos := Vector3(COMMS_TOWER_XZ.x, ty, COMMS_TOWER_XZ.y)

	var tower := _instantiate_1to1_glb(GLB_COMMS_TOWER)
	if tower != null:
		tower.name = "LothalEzraCommsTower"
		tower.transform = _make_transform(pos, deg_to_rad(-34.0), Vector3.ONE)
		_apply_material_polish_to_node(tower, 1.5, false)
		world_root.add_child(tower)
		CollisionBaker.attach_mesh_colliders(tower, 2, false, 3.0)
		_summary_building_count += 1

	if not is_mobile:
		var beacon := OmniLight3D.new()
		beacon.name = "EzraTowerBeaconLight"
		beacon.position = pos + Vector3(0.0, 212.0, 0.0)
		beacon.light_color = Color(1.0, 0.62, 0.24)
		beacon.light_energy = 3.0
		beacon.omni_range = 190.0
		beacon.omni_attenuation = 1.4
		beacon.shadow_enabled = false
		world_root.add_child(beacon)


# ==============================================================================
# 7. CURVED WHITE WATERFRONT HARBOR PIERS & LIGHTHOUSES
# ==============================================================================

func _spawn_waterfront_piers(
	world_root: Node3D,
	p_parent: Node3D,
	is_mobile: bool
) -> void:
	# 9 curved white waterfront harbor piers hugging the western (5) &
	# north-western/northern (4) Lothal Sea shoreline.
	var anchor_pts: Array[Vector2] = []

	# 5 Western coastal piers along wx_shore(wz) from Z = -420 to -1460
	var west_zs: Array[float] = [-420.0, -680.0, -940.0, -1200.0, -1460.0]
	for wz in west_zs:
		var wx_s: float = -980.0 + sin(wz * 0.0012) * 160.0
		var pt: Vector2 = _project_to_shore_contour(Vector2(wx_s + 26.0, wz), 24.0)
		anchor_pts.append(pt)

	# 4 North-Western & Northern bay piers curving from X = -920 to -20
	var north_xs: Array[float] = [-920.0, -620.0, -320.0, -20.0]
	for wx in north_xs:
		var wz_s: float = -1780.0 + cos(wx * 0.0009) * 180.0
		var pt: Vector2 = _project_to_shore_contour(Vector2(wx, wz_s + 26.0), 24.0)
		anchor_pts.append(pt)

	# Always reserve pier footprints so city spires & blocks never clip harbor seawalls
	for pt in anchor_pts:
		_register_placed(pt.x, pt.y, 72.0, false)

	var baked: ArrayMesh = _bake_kit_array_mesh(GLB_WATERFRONT_PIER, p_parent)
	if baked == null:
		return
	_apply_material_polish_to_mesh(baked, CITY_WINDOW_ENERGY)

	# Auto-detect AABB orientation (240m frontage tangent to coast) & underwater footing
	var pb: AABB = baked.get_aabb()
	var axis_offset: float = (PI * 0.5) if (pb.size.z > pb.size.x * 1.2) else 0.0
	var pier_y: float = GROUND_Y if pb.position.y <= -3.5 else (WATER_Y - 0.35)

	var xforms: Array[Transform3D] = []
	for idx in range(anchor_pts.size()):
		var pt: Vector2 = anchor_pts[idx]
		var sea_n: Vector2 = _sample_seaward_normal(pt.x, pt.y)
		# Local -Z points seaward along sea_n; local X runs tangent to coastline
		var rot_y: float = atan2(-sea_n.x, -sea_n.y) + axis_offset
		xforms.append(_make_transform(Vector3(pt.x, pier_y, pt.y), rot_y, Vector3.ONE))

		# Warm golden harbor lighthouse beacons on alternating piers
		if ((not is_mobile) and (idx % 2 == 0)) or (is_mobile and (idx == 2 or idx == 6)):
			var lgt := OmniLight3D.new()
			lgt.name = "WaterfrontBeaconLight_%d" % idx
			lgt.position = Vector3(pt.x, pier_y + 84.0, pt.y)
			lgt.light_color = Color(1.0, 0.84, 0.52)
			lgt.light_energy = 2.4
			lgt.omni_range = 175.0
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
		var eps: float = 4.0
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
	var eps: float = 6.0
	var gx: float = (
		sample_shore_signed_dist(wx + eps, wz)
		- sample_shore_signed_dist(wx - eps, wz)
	)
	var gz: float = (
		sample_shore_signed_dist(wx, wz + eps)
		- sample_shore_signed_dist(wx, wz - eps)
	)
	# Gradient of shore_sd points inland; negate to point out toward the Lothal Sea
	var v := Vector2(-gx, -gz)
	if v.length_squared() < 0.0001:
		return Vector2(-1.0, 0.0)
	return v.normalized()


# ==============================================================================
# 8. 14 ANCHORED ELEVATED SKYWALK BRIDGES (WITH DEDICATED SPIRE ANCHORS)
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

	# Build curated downtown bridge candidates plus dense concentric ring fallback
	var candidates: Array[Dictionary] = []
	var ring_defs: Array[Dictionary] = [
		{"r": 215.0, "steps": 14, "y_lo": 96.0, "y_hi": 148.0, "tangential": true},
		{"r": 345.0, "steps": 18, "y_lo": 86.0, "y_hi": 138.0, "tangential": true},
		{"r": 465.0, "steps": 20, "y_lo": 76.0, "y_hi": 122.0, "tangential": false},
		{"r": 565.0, "steps": 22, "y_lo": 75.0, "y_hi": 112.0, "tangential": true},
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
				"scale": rng.randf_range(0.88, 1.08),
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

		# Keep bridge deck clear of Dome, Highway, sea edge, and other bridge midpoints
		var mid2 := Vector2(cx, cz)
		if not _is_clear_of_dome(cx, cz, 52.0):
			continue
		if not _is_clear_of_highway(cx, cz, 45.0):
			continue
		if sample_shore_signed_dist(cx, cz) < 138.0:
			continue
		if mid2.distance_to(Vector2(NEEDLE_POS.x, NEEDLE_POS.z)) < 115.0:
			continue
		if mid2.distance_to(Vector2(GOVERNOR_POS.x, GOVERNOR_POS.z)) < 118.0:
			continue

		var mid_ok: bool = true
		for pm in placed_mids:
			if mid2.distance_to(pm) < 126.0:
				mid_ok = false
				break
		if not mid_ok:
			continue

		# Compute desired anchor spire endpoints along bridge local +/-X (92m * sc)
		var dir_x := Vector2(cos(rot_y), -sin(rot_y))
		var half_span: float = 92.0 * sc
		var end_a: Vector2 = mid2 - dir_x * half_span
		var end_b: Vector2 = mid2 + dir_x * half_span

		# Check if either end can share an existing hub anchor spire cleanly
		var reuse_a: int = _find_nearby_anchor_spire(end_a, 42.0)
		var reuse_b: int = _find_nearby_anchor_spire(end_b, 42.0)
		if reuse_a >= 0 and reuse_a == reuse_b:
			continue
		if reuse_a >= 0:
			var ra: Dictionary = _anchor_spires[reuse_a]
			end_a = Vector2(float(ra["x"]), float(ra["z"]))
		if reuse_b >= 0:
			var rb: Dictionary = _anchor_spires[reuse_b]
			end_b = Vector2(float(rb["x"]), float(rb["z"]))

		var actual_span: float = end_a.distance_to(end_b)
		if actual_span < 146.0 or actual_span > 218.0:
			continue

		# Validate new anchor spire footprints before committing either end
		var need_r: float = 34.0
		if reuse_a < 0 and not _can_place_city_structure(end_a.x, end_a.y, need_r, true, 98.0):
			continue
		if reuse_b < 0 and not _can_place_city_structure(end_b.x, end_b.y, need_r, true, 98.0):
			continue

		# Recompute exact span transform connecting end_a to end_b with ZERO air gap
		var final_mid: Vector2 = (end_a + end_b) * 0.5
		var span_vec: Vector2 = end_b - end_a
		var final_rot_y: float = atan2(-span_vec.y, span_vec.x)
		var final_sc: float = clampf(actual_span / 184.0, 0.80, 1.18)
		var bridge_pos := Vector3(final_mid.x, GROUND_Y + y_off, final_mid.y)
		var bridge_xf: Transform3D = _make_transform(bridge_pos, final_rot_y, Vector3(final_sc, final_sc, final_sc))

		# Commit dedicated anchor spires at any non-reused endpoint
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
			var min_sy: float = clampf((y_off + 148.0) / h_base, 0.82, 1.20)
			var sy: float = clampf(rng.randf_range(min_sy, min_sy + 0.16), 0.82, 1.24)
			var sxz: float = clampf(sy * rng.randf_range(0.92, 1.02), 0.80, 1.18)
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
# 9. CATHEDRAL BELL-CURVE WHITE SPIRE FOREST (96+ TALL WHITE SPIRES)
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

	# Cathedral bell-curve concentric rings around CITY_CENTER:
	# Inner ring (r = 120..420m, scale 0.85..1.25 -> 320..520m tall)
	# Mid ring   (r = 420..760m, scale 0.55..0.90 -> 190..370m tall)
	# Outer ring (r = 760..1040m, scale 0.32..0.58 -> 110..240m tall)
	var ring_tiers: Array[Dictionary] = [
		{"r_lo": 120.0, "r_hi": 420.0, "s_lo": 0.85, "s_hi": 1.25, "share": 0.30, "r_step": 34.0, "deg_step": 7.5},
		{"r_lo": 420.0, "r_hi": 760.0, "s_lo": 0.55, "s_hi": 0.90, "share": 0.38, "r_step": 36.0, "deg_step": 5.0},
		{"r_lo": 760.0, "r_hi": 1040.0, "s_lo": 0.32, "s_hi": 0.58, "share": 0.32, "r_step": 34.0, "deg_step": 4.0},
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
				lerpf(s_hi, s_lo, t_ring) + rng.randf_range(-0.08, 0.08),
				s_lo,
				s_hi
			)
			var sxz: float = base_sc * rng.randf_range(0.94, 1.04)
			var sy: float = base_sc * rng.randf_range(0.95, 1.06)
			var eff_r: float = float(spec["r_base"]) * sxz

			if not _can_place_city_structure(wx, wz, eff_r, true, 90.0):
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

	# Secondary fine-sweep pass guarantees full bell-curve spire quota is met cleanly
	if placed_total < target_total:
		var sweep: Array[Dictionary] = _build_ring_candidates(rng, 140.0, 1035.0, 26.0, 3.0)
		for cand in sweep:
			if placed_total >= target_total:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var wx: float = CITY_CENTER.x + sin(ang) * rad
			var wz: float = CITY_CENTER.y + cos(ang) * rad
			var spec: Dictionary = spire_specs[type_cursor % spire_specs.size()]
			var t_all: float = clampf((rad - 120.0) / 920.0, 0.0, 1.0)
			var base_sc: float = clampf(lerpf(1.10, 0.36, t_all) + rng.randf_range(-0.06, 0.06), 0.32, 1.22)
			var sxz: float = base_sc * rng.randf_range(0.92, 1.02)
			var sy: float = base_sc * rng.randf_range(0.94, 1.05)
			var eff_r: float = float(spec["r_base"]) * sxz
			if not _can_place_city_structure(wx, wz, eff_r, true, 90.0):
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
# 10. 115+ LOW-RISE WHITE BEEHIVE DOME QUARTERS & STRIPED CYLINDER BLOCKS
# ==============================================================================

func _plan_lowrise_urban_carpet(
	rng: RandomNumberGenerator,
	target_total: int
) -> Dictionary:
	var dome_xforms: Array[Transform3D] = []
	var cyl_xforms: Array[Transform3D] = []
	var placed: int = 0

	# Pass 1: Primary dense white village & civic block carpet across r = 110..1080m
	var primary_cands: Array[Dictionary] = _build_ring_candidates(rng, 115.0, 1080.0, 32.0, 3.2)
	for cand in primary_cands:
		if placed >= target_total:
			break
		var rad: float = float(cand["r"])
		var ang: float = float(cand["ang"])
		var wx: float = CITY_CENTER.x + sin(ang) * rad
		var wz: float = CITY_CENTER.y + cos(ang) * rad

		# Outer village favors beehive dome quarters; inner-mid mixes civic drums
		var use_dome: bool = (rng.randf() < (0.64 if rad > 620.0 else 0.46))
		var sxz: float = rng.randf_range(0.72, 0.94) if rad > 560.0 else rng.randf_range(0.64, 0.84)
		var sy: float = rng.randf_range(0.84, 1.14)
		var core_r: float = (62.0 if use_dome else 56.0) * sxz

		if not _can_place_city_structure(wx, wz, core_r, false, 82.0):
			continue

		var rot_y: float = atan2(wx - CITY_CENTER.x, wz - CITY_CENTER.y) + float(rng.randi_range(0, 3)) * (PI * 0.5)
		var xf: Transform3D = _make_transform(Vector3(wx, GROUND_Y, wz), rot_y, Vector3(sxz, sy, sxz))
		if use_dome:
			dome_xforms.append(xf)
		else:
			cyl_xforms.append(xf)
		_register_placed(wx, wz, core_r, false)
		placed += 1

	# Pass 2: Compact courtyard pocket infill (r = 110..1085m) so city floor stays dense
	if placed < target_total:
		var infill_cands: Array[Dictionary] = _build_ring_candidates(rng, 110.0, 1085.0, 22.0, 2.2)
		for cand in infill_cands:
			if placed >= target_total:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var wx: float = CITY_CENTER.x + sin(ang) * rad
			var wz: float = CITY_CENTER.y + cos(ang) * rad

			var use_dome: bool = ((placed % 2) == 0)
			var sxz: float = rng.randf_range(0.56, 0.72)
			var sy: float = rng.randf_range(0.80, 1.08)
			var core_r: float = (58.0 if use_dome else 52.0) * sxz

			if not _can_place_city_structure(wx, wz, core_r, false, 80.0):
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
	# 1. Strictly on dry flat city plateau (ZERO buildings floating in sea or on slopes)
	if sample_shore_signed_dist(wx, wz) < shore_margin + radius:
		return false
	# 2. Strictly outside the Imperial Dome 420m security exclusion zone
	if not _is_clear_of_dome(wx, wz, radius):
		return false
	# 3. Strictly outside the 2.4 km Elevated Highway corridor
	if not _is_clear_of_highway(wx, wz, radius):
		return false
	# 4. Clear of all hero landmarks, plazas, waterfront piers & previously placed structures
	if not _is_clear_of_placed(wx, wz, radius, is_spire):
		return false
	return true


func _is_clear_of_dome(wx: float, wz: float, radius: float) -> bool:
	var dx: float = wx - DOME_POS.x
	var dz: float = wz - DOME_POS.z
	var min_d: float = DOME_EXCLUSION_RADIUS_M + radius
	return (dx * dx + dz * dz) >= (min_d * min_d)


func _is_clear_of_highway(wx: float, wz: float, radius: float) -> bool:
	if wz < -680.0 - radius or wz > 1780.0 + radius:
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

	# Prioritize tallest inner downtown spires for thrilling canyon dogfighting
	var sorted_spires: Array = spire_records.duplicate()
	sorted_spires.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var sa: float = float(a["height"]) - float(a["dist"]) * 0.16
		var sb: float = float(b["height"]) - float(b["dist"]) * 0.16
		return sa > sb
	)

	var sp_count: int = mini(sorted_spires.size(), max_spires)
	for i in range(sp_count):
		var rec: Dictionary = sorted_spires[i] as Dictionary
		var pos: Vector3 = rec["pos"] as Vector3
		var col_r: float = float(rec["col_r"])
		var h: float = float(rec["height"])
		var cyl := CylinderShape3D.new()
		cyl.radius = maxf(col_r, 8.0)
		cyl.height = maxf(h, 40.0)
		var cs := CollisionShape3D.new()
		cs.name = "SpireCollider_%d" % i
		cs.shape = cyl
		cs.position = Vector3(pos.x, pos.y + h * 0.5, pos.z)
		body.add_child(cs)

	# Open fly-under / fly-over deck colliders for all 14 anchored skywalk bridges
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
# 12. 18 WHITE COASTAL SAILING SKIFFS (DYNAMIC GPU MULTIMESH)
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

	# Auto-detect bow heading axis from AABB (42m length along bow axis)
	var sb: AABB = baked.get_aabb()
	var bow_yaw_offset: float = (PI * 0.5) if (sb.size.x > sb.size.z * 1.25) else 0.0

	# 18 graceful coastal sailing loops in the western & northwestern Lothal Sea bay
	var bay_centers: Array[Vector2] = [
		Vector2(-1520.0, -480.0),
		Vector2(-1840.0, -760.0),
		Vector2(-1460.0, -960.0),
		Vector2(-2160.0, -1080.0),
		Vector2(-1640.0, -1380.0),
		Vector2(-2480.0, -1520.0),
		Vector2(-1940.0, -1840.0),
		Vector2(-1420.0, -2060.0),
		Vector2(-980.0, -2140.0),
		Vector2(-520.0, -2080.0),
		Vector2(-120.0, -2120.0),
		Vector2(340.0, -2180.0),
		Vector2(-1720.0, -160.0),
		Vector2(-2280.0, -520.0),
		Vector2(-2640.0, -1120.0),
		Vector2(-1240.0, -2480.0),
		Vector2(-680.0, -2560.0),
		Vector2(180.0, -2540.0),
	]

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = false
	mm.mesh = baked
	mm.instance_count = mini(target_count, bay_centers.size())

	for i in range(mm.instance_count):
		var c: Vector2 = bay_centers[i]
		# Keep every loop safely offshore (shore_sd < -130m across the entire tack)
		var rx: float = rng.randf_range(95.0, 175.0)
		var rz: float = rng.randf_range(95.0, 185.0)
		var sd_c: float = sample_shore_signed_dist(c.x, c.y)
		if sd_c > -260.0:
			var sea_n: Vector2 = _sample_seaward_normal(c.x, c.y)
			c += sea_n * (280.0 + sd_c)
		var perim: float = TAU * sqrt(0.5 * (rx * rx + rz * rz))
		var spd: float = rng.randf_range(6.5, 11.5)
		_skiff_agents.append({
			"cx": c.x,
			"cz": c.y,
			"rx": rx,
			"rz": rz,
			"dir": 1.0 if (i % 2 == 0) else -1.0,
			"phase": rng.randf(),
			"freq": spd / maxf(perim, 1.0),
			"scale": rng.randf_range(0.88, 1.14),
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
		var heave: float = sin(sim_time * 1.45 + bp) * 0.34
		var pitch: float = sin(sim_time * 1.20 + bp * 1.3) * 0.038
		var roll: float = cos(sim_time * 1.65 + bp * 0.7) * 0.055
		var sc: float = float(sk["scale"])

		var basis := Basis.from_euler(Vector3(pitch, yaw, roll)) * Basis.from_scale(Vector3(sc, sc, sc))
		_skiff_mm.set_instance_transform(i, Transform3D(basis, Vector3(x0, WATER_Y + heave, z0)))


# ==============================================================================
# 13. 28 SCULPTED CONICAL PRAIRIE ROCK MONOLITHS (GPU MULTIMESH)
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

	# Curated vista anchor monoliths framing the golden prairie horizon
	var curated_xz: Array[Vector2] = [
		Vector2(1420.0, -760.0),
		Vector2(1680.0, -1420.0),
		Vector2(1980.0, -420.0),
		Vector2(1540.0, 220.0),
		Vector2(1260.0, 860.0),
		Vector2(540.0, 920.0),
		Vector2(-740.0, 720.0),
		Vector2(-720.0, 1460.0),
		Vector2(380.0, 1680.0),
		Vector2(1180.0, 1740.0),
		Vector2(2260.0, 740.0),
		Vector2(2480.0, -1120.0),
	]

	for cpt in curated_xz:
		if xforms.size() >= target_count:
			break
		if _can_place_rock_mesa(cpt, placed_pts):
			var my: float = sample_steppe_y(cpt.x, cpt.y) - 4.5
			var sxz: float = rng.randf_range(0.86, 1.38)
			var sy: float = rng.randf_range(0.88, 1.44)
			xforms.append(_make_transform(Vector3(cpt.x, my, cpt.y), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
			placed_pts.append(cpt)

	# Fill remaining rolling golden hill monoliths across east, south & far NE prairie
	var attempts: int = 0
	while xforms.size() < target_count and attempts < 900:
		attempts += 1
		var wx: float = rng.randf_range(-1050.0, 3650.0)
		var wz: float = rng.randf_range(-1550.0, 3150.0)
		var pt := Vector2(wx, wz)
		if not _can_place_rock_mesa(pt, placed_pts):
			continue
		var my: float = sample_steppe_y(wx, wz) - 4.5
		var sxz: float = rng.randf_range(0.74, 1.48)
		var sy: float = rng.randf_range(0.78, 1.54)
		xforms.append(_make_transform(Vector3(wx, my, wz), rng.randf_range(0.0, TAU), Vector3(sxz, sy, sxz)))
		placed_pts.append(pt)

	if xforms.is_empty():
		return

	_create_multimesh_instance(
		world_root,
		"LothalRockMesasMultiMesh",
		baked,
		xforms,
		false
	)
	_summary_mesa_count = xforms.size()


func _can_place_rock_mesa(pt: Vector2, placed_pts: Array[Vector2]) -> bool:
	# Strictly outside Capital City (> 1180m), Imperial Dome (> 560m), Comms Tower (> 280m)
	if pt.distance_to(CITY_CENTER) <= 1180.0:
		return false
	if pt.distance_to(Vector2(DOME_POS.x, DOME_POS.z)) <= 560.0:
		return false
	if pt.distance_to(COMMS_TOWER_XZ) <= 280.0:
		return false
	# Keep Elevated Highway corridor wide open for scenic approach views
	if pt.y >= -760.0 and pt.y <= 1980.0 and absf(pt.x - HIGHWAY_X) < 220.0:
		return false
	# Strictly on dry prairie land well above WATER_Y + 3.0m
	if sample_shore_signed_dist(pt.x, pt.y) <= 135.0:
		return false
	if sample_steppe_y(pt.x, pt.y) <= WATER_Y + 3.0:
		return false
	# Maintain natural scattered separation between rock monoliths
	for other in placed_pts:
		if pt.distance_to(other) < 325.0:
			return false
	return true


# ==============================================================================
# 14. 22 AMBIENT LOTHAL SKY TRAFFIC CRAFT (WHITE AIRSPEEDERS & IMPERIAL SHUTTLES)
# ==============================================================================

func _spawn_ambient_sky_traffic(world_root: Node3D, is_mobile: bool) -> void:
	var traffic_root := Node3D.new()
	traffic_root.name = "AmbientLothalSkyTraffic"
	world_root.add_child(traffic_root)

	# 6 smooth looping aerial corridors:
	# Desktop: 4 + 4 + 4 + 2 + 4 + 4 = 22 craft; Mobile: 2 per lane = 12 craft
	var lane_defs: Array[Dictionary] = [
		# Lane 0: Inner White Spire Crown Orbit (white airspeeders)
		{
			"kind": "circle",
			"cx": CITY_CENTER.x,
			"cz": CITY_CENTER.y,
			"r": 325.0,
			"y": GROUND_Y + 235.0,
			"bob": 11.0,
			"speed": 62.0,
			"dir": 1.0,
			"bank": 1.12,
			"count_d": 4,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 12.0},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 12.5},
				{"path": GLB_TRAFFIC_T47, "ext": 11.5},
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 12.0},
			],
		},
		# Lane 1: Mid Capital City Promenade Ring (white airspeeders & transports)
		{
			"kind": "circle",
			"cx": CITY_CENTER.x,
			"cz": CITY_CENTER.y,
			"r": 645.0,
			"y": GROUND_Y + 185.0,
			"bob": 9.0,
			"speed": 70.0,
			"dir": -1.0,
			"bank": 1.00,
			"count_d": 4,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_T47, "ext": 11.5},
				{"path": GLB_TRAFFIC_UWING, "ext": 22.0},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 12.5},
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 12.0},
			],
		},
		# Lane 2: Elevated Highway Express Corridor into Capital City & Bay Loop
		{
			"kind": "waypoints",
			"speed": 84.0,
			"bank": 1.24,
			"count_d": 4,
			"count_m": 2,
			"pts": [
				Vector3(HIGHWAY_X - 24.0, GROUND_Y + 56.0, 1520.0),
				Vector3(HIGHWAY_X - 24.0, GROUND_Y + 52.0, 680.0),
				Vector3(HIGHWAY_X - 24.0, GROUND_Y + 62.0, -140.0),
				Vector3(-340.0, GROUND_Y + 112.0, -680.0),
				Vector3(-960.0, GROUND_Y + 130.0, -960.0),
				Vector3(-1260.0, GROUND_Y + 120.0, -320.0),
				Vector3(-920.0, GROUND_Y + 92.0, 740.0),
				Vector3(-480.0, GROUND_Y + 68.0, 1460.0),
			],
			"roster": [
				{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 12.0},
				{"path": GLB_TRAFFIC_T6, "ext": 24.0},
				{"path": GLB_TRAFFIC_T47, "ext": 11.5},
				{"path": GLB_TRAFFIC_AIRSPEEDER, "ext": 12.5},
			],
		},
		# Lane 3: Western & Northern Waterfront Harbor Patrol (Ahsoka T-6 & U-Wing)
		{
			"kind": "ellipse",
			"cx": -880.0,
			"cz": -1280.0,
			"rx": 540.0,
			"rz": 640.0,
			"y": GROUND_Y + 132.0,
			"bob": 12.0,
			"speed": 64.0,
			"dir": 1.0,
			"bank": 0.90,
			"count_d": 2,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_T6, "ext": 24.0},
				{"path": GLB_TRAFFIC_UWING, "ext": 22.0},
			],
		},
		# Lane 4: Ominous Imperial Dome Inner Garrison Ring (Imperial Shuttles)
		{
			"kind": "circle",
			"cx": DOME_POS.x,
			"cz": DOME_POS.z,
			"r": 435.0,
			"y": GROUND_Y + 245.0,
			"bob": 10.0,
			"speed": 60.0,
			"dir": -1.0,
			"bank": 0.85,
			"count_d": 4,
			"count_m": 2,
			"roster": [
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 24.0},
				{"path": GLB_TRAFFIC_SENTINEL, "ext": 28.0},
				{"path": GLB_TRAFFIC_NU, "ext": 22.0},
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 24.0},
			],
		},
		# Lane 5: High Imperial Occupation Sector Patrol (Dome -> Ezra's Tower -> North Bay)
		{
			"kind": "waypoints",
			"speed": 72.0,
			"bank": 0.82,
			"count_d": 4,
			"count_m": 2,
			"pts": [
				Vector3(DOME_POS.x + 420.0, GROUND_Y + 345.0, DOME_POS.z - 220.0),
				Vector3(1160.0, GROUND_Y + 325.0, -340.0),
				Vector3(980.0, GROUND_Y + 310.0, 520.0),
				Vector3(140.0, GROUND_Y + 330.0, 320.0),
				Vector3(-340.0, GROUND_Y + 360.0, -420.0),
				Vector3(-480.0, GROUND_Y + 375.0, -1540.0),
				Vector3(280.0, GROUND_Y + 360.0, -1740.0),
			],
			"roster": [
				{"path": GLB_TRAFFIC_GOZANTI, "ext": 56.0},
				{"path": GLB_TRAFFIC_LAMBDA, "ext": 24.0},
				{"path": GLB_TRAFFIC_SENTINEL, "ext": 28.0},
				{"path": GLB_TRAFFIC_NU, "ext": 22.0},
			],
		},
	]

	var fallback_paths: Array[Dictionary] = [
		{"path": GLB_TRAFFIC_LAMBDA, "ext": 24.0},
		{"path": GLB_TRAFFIC_SKYHOPPER, "ext": 12.0},
		{"path": GLB_TRAFFIC_T47, "ext": 11.5},
		{"path": GLB_TRAFFIC_SENTINEL, "ext": 28.0},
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


func _instantiate_traffic_craft(path: String, target_extent: float) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var root_vp: Window = (ml as SceneTree).root
		if root_vp != null:
			var catalog: Node = root_vp.get_node_or_null("ShipCatalog")
			if catalog != null and catalog.has_method("instantiate_glb"):
				var ship_v: Variant = catalog.call("instantiate_glb", path, target_extent, 0.0, true)
				if ship_v is Node3D:
					return ship_v as Node3D
	var inst := _instantiate_1to1_glb(path)
	if inst == null:
		return null
	var holder := Node3D.new()
	holder.add_child(inst)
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
