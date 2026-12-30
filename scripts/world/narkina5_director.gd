class_name Narkina5Director
extends Node3D

# Narkina 5 (Andor, 5 BBY - "One Way Out") AAA Atmosphere, Reactive Mirror-Lake,
# Prison-Break Objectives, Imperial Gozanti Clamp-Kill Ambush, Live U-Wing/GR-75
# Extraction Runs & Warden Lambda Lake-to-Orbit Intercept Director (v0.26.0).
#
# Strictly 7-bit ASCII. Pure spatial shaders (no screen-read passes).
# Zero bare autoload globals (all autoload lookups via get_node_or_null("/root/...")).
# All asset existence checks use ResourceLoader.exists exclusively.

signal ticket_delta_requested(team: String, loss: int)
signal notice_requested(msg: String, col: Color, dur: float)

const LAKE_Y: float = -148.0
const COLD_MIST_ALT_Y: float = -126.0
const OVERHEAD_WAKE_ALT: float = 52.0
const BOLT_IMPACT_Y: float = -146.5
const BOLT_GRAZE_Y: float = -138.0

const GOZANTI_GLB: String = "res://assets/fotg/gozanti.glb"
const TIE_GLB: String = "res://assets/fotg/tie-fighter.glb"
const TIE_INT_GLB: String = "res://assets/fotg/tie-interceptor.glb"
const UWING_GLB: String = "res://assets/fotg/u-wing.glb"
const GR75_GLB: String = "res://assets/fotg/gr75.glb"
const LAMBDA_GLB: String = "res://assets/fotg/lambda.glb"
const REACTOR_GLB: String = "res://assets/env/imperial_void_shield_gen_aaa.glb"
const EXT_THEATERS_PATH: String = "res://scripts/world/extended_theaters.gd"
const TURBOLASER_SCR_PATH: String = "res://scripts/flight/ds_turbolaser_tower.gd"

const GOZANTI_EXTENT: float = 72.0
const TIE_EXTENT: float = 9.2
const TIE_INT_EXTENT: float = 9.6
const UWING_EXTENT: float = 21.5
const GR75_EXTENT: float = 64.0
const LAMBDA_EXTENT: float = 24.0

const WARDEN_ORBIT_TARGET: Vector3 = Vector3(520.0, 1660.0, -860.0)
const WARDEN_ESCAPE_Y: float = 1350.0
const WARDEN_ASCENT_DUR: float = 48.0

# 4 canonical ventral docking rack offsets under 72m Gozanti hull (belly bottom ~ -9.6m)
const CLAMP_SLOTS: Array[Vector3] = [
	Vector3(-5.8, -11.3, -5.2),
	Vector3(5.8, -11.3, -5.2),
	Vector3(-6.4, -11.3, 6.2),
	Vector3(6.4, -11.3, 6.2),
]

# Monumental film-scale Andor Narkina 5 facilities (~850m diameter, y_scale=0.65 -> ~80m walls above mirror lake!)
# Format: [name, pos, p_ext, p_yaw_deg, is_smoking, y_scale]
const DEFAULT_PRISON_SPECS: Array = [
	["Narkina5_Facility5_Hero", Vector3(-40.0, -148.0, -580.0), 850.0, 12.0, true, 0.65],
	["Narkina5_Facility3_West", Vector3(-1950.0, -148.0, -1850.0), 800.0, 38.0, true, 0.65],
	["Narkina5_Facility7_East", Vector3(2050.0, -148.0, -1720.0), 810.0, -24.0, true, 0.65],
	["Narkina5_Facility2_FarWest", Vector3(-3450.0, -148.0, -3350.0), 780.0, 52.0, false, 0.65],
	["Narkina5_Facility4_FarCenter", Vector3(240.0, -148.0, -3650.0), 790.0, -8.0, false, 0.65],
	["Narkina5_Facility6_FarEast", Vector3(3550.0, -148.0, -3280.0), 785.0, 29.0, false, 0.65],
]

# Crisp North-Atlantic / Scottish Highlands / Lofoten coastal blue sky + sunlit cumulus clouds palette:
# Rich cobalt-cerulean zenith, luminous clear sky blue, cool blue-slate cloud undersides,
# bright sunlit white-ivory cloud crowns, and crisp silvery-blue horizon mist (matched to lake haze_col!)
const SKY_ZENITH_COL: Color = Color(0.068, 0.278, 0.688)
const SKY_MID_BLUE_COL: Color = Color(0.215, 0.495, 0.848)
const SKY_STORM_DARK_COL: Color = Color(0.285, 0.425, 0.625)
const SKY_CLOUD_MID_COL: Color = Color(0.695, 0.780, 0.875)
const SKY_CLOUD_BREAK_COL: Color = Color(0.985, 0.988, 0.996)
const SKY_HORIZON_MIST_COL: Color = Color(0.555, 0.728, 0.892)
const LAKE_CLOUD_REFL_COL: Color = Color(0.820, 0.885, 0.955)

const ANDOR_SKY_CANOPY_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 sun_dir = vec3(-0.36, 0.32, -0.88);
uniform vec3 zenith_col : source_color = vec3(0.068, 0.278, 0.688);
uniform vec3 mid_blue_col : source_color = vec3(0.215, 0.495, 0.848);
uniform vec3 storm_dark_col : source_color = vec3(0.325, 0.455, 0.635);
uniform vec3 cloud_mid_col : source_color = vec3(0.715, 0.790, 0.880);
uniform vec3 cloud_break_col : source_color = vec3(0.980, 0.985, 0.995);
uniform vec3 horizon_mist_col : source_color = vec3(0.565, 0.735, 0.895);
uniform float u_time = 0.0;
uniform float canopy_opacity = 1.0;

varying vec3 v_world;

float sk_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float sk_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(sk_hash(i), sk_hash(i + vec2(1.0, 0.0)), u.x),
		mix(sk_hash(i + vec2(0.0, 1.0)), sk_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float sk_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.50;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 6; i++) {
		v += a * sk_noise(p);
		p = rot * p * 2.06 + vec2(5.17, -3.41);
		a *= 0.49;
	}
	return v;
}

float sk_billow(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		float n = sk_noise(p);
		v += a * (1.0 - abs(2.0 * n - 1.0));
		p = rot * p * 2.08 + vec2(-3.71, 6.23);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 cam_p = CAMERA_POSITION_WORLD;
	vec3 dir = normalize(v_world - cam_p);
	if (dir.y < -0.025) {
		discard;
	}
	// Smooth altitude fade so seamless lake-to-orbit ascents above Y=420 stay crystal clear
	float orbit_fade = 1.0 - smoothstep(380.0, 760.0, cam_p.y);
	if (orbit_fade <= 0.005) {
		discard;
	}

	vec3 sdir = normalize(sun_dir);
	float elev = clamp(dir.y, 0.0, 1.0);
	float sun_dot = max(dot(dir, sdir), 0.0);

	// 1. Crisp cold North-Atlantic / Scottish Highlands Rayleigh blue sky gradient
	vec3 sky_blue = mix(mid_blue_col, zenith_col, pow(elev, 0.54));
	float low_atmo = pow(1.0 - elev, 3.2);
	sky_blue = mix(sky_blue, horizon_mist_col, low_atmo * 0.64);
	// Realistic crisp compact solar disc + subtle multi-lobe Mie atmospheric corona
	float sun_corona = pow(sun_dot, 12.0) * 0.22 + pow(sun_dot, 88.0) * 0.58;
	float sun_disc = smoothstep(0.99945, 0.99990, sun_dot) * 2.10;
	sky_blue += vec3(1.0, 0.98, 0.93) * (sun_corona + sun_disc);

	// 2. Macro cloud envelope synchronized with lake eval_andor_sky (low storm_field = clouds, high = open blue sky)
	vec2 proj = dir.xz / (elev + 0.165);
	vec2 wind_proj = vec2(proj.x * 0.56 + proj.y * 0.24, -proj.x * 0.20 + proj.y * 1.12);
	vec2 drift_hi = vec2(u_time * 0.010, -u_time * 0.005);
	vec2 drift_lo = vec2(u_time * 0.018, -u_time * 0.009);

	float warp = sk_fbm(wind_proj * 0.28 + drift_hi * 0.65);
	vec2 uv_hi = wind_proj * 0.42 + vec2(warp * 0.92, -warp * 0.60) + drift_hi;
	float hi_deck = sk_fbm(uv_hi);
	vec2 uv_lo = wind_proj * 0.66 + vec2(hi_deck * 0.80, -warp * 0.66) + drift_lo;
	float lo_n = sk_fbm(uv_lo);
	float ridge = 1.0 - abs(2.0 * lo_n - 1.0);
	float storm_field = lo_n * 0.54 + hi_deck * 0.30 + ridge * 0.16;
	float macro_cloud = 1.0 - storm_field;

	// 3. Isotropic billowy cumulus / stratocumulus sculpting (crisp voluminous clouds + open blue sky everywhere!)
	vec2 cum_uv = dir.xz / (elev + 0.22) * 0.95 + vec2(u_time * 0.012, -u_time * 0.006);
	float cum_warp = sk_fbm(cum_uv * 0.58 + vec2(1.4, -2.1));
	vec2 puff_uv = cum_uv + vec2(cum_warp * 0.46, -cum_warp * 0.40);
	float puff_lo = sk_fbm(puff_uv * 1.18);
	float puff_billow = sk_billow(puff_uv * 2.05);
	float puff_fine = sk_fbm(puff_uv * 4.60 + vec2(2.7, -4.3));

	// Combine lake-coherent macro placement with evenly distributed billowing cumulus clusters
	float cloud_field = clamp(macro_cloud * 0.32 + puff_lo * 0.40 + puff_billow * 0.28 - (1.0 - puff_fine) * 0.06, 0.0, 1.0);

	// Directional 3D sun-side relief across cumulus puffs (gleaming white crowns vs cool coastal blue-slate undersides)
	vec2 sun_step = normalize(sdir.xz + vec2(0.0001)) * 0.12;
	float puff_sun = sk_fbm((puff_uv + sun_step) * 1.18) * 0.55 + sk_billow((puff_uv + sun_step) * 2.05) * 0.45;
	float puff_here = puff_lo * 0.55 + puff_billow * 0.45;
	float sun_facing = clamp((puff_here - puff_sun) * 5.2 + 0.54, 0.0, 1.0);

	// Delicate high-altitude wispy coastal cirrus in the clear blue sky
	float cirrus_n = sk_fbm(vec2(cum_uv.x * 1.35 + cum_warp * 0.65, cum_uv.y * 0.52) + drift_hi * 1.4);
	float cirrus = smoothstep(0.62, 0.85, cirrus_n) * smoothstep(0.08, 0.30, elev) * 0.18;
	vec3 col = mix(sky_blue, cloud_break_col, cirrus);

	// Crisp sculpted cumulus banks (~46% clouds / ~54% vivid cerulean-cobalt blue sky across all headings!)
	float cloud_cov = smoothstep(0.435, 0.595, cloud_field) * smoothstep(0.014, 0.095, elev);
	float cloud_thick = smoothstep(0.49, 0.72, cloud_field);
	float silver_rim = smoothstep(0.41, 0.52, cloud_field) * (1.0 - smoothstep(0.53, 0.66, cloud_field)) * (0.45 + 0.55 * sun_facing);
	float sun_fwd = pow(sun_dot, 6.0);

	// High-contrast sunlit cumulus shading: crisp white-ivory crowns & edges, sculpted cool blue-slate bases
	vec3 cloud_under = mix(storm_dark_col, cloud_mid_col, clamp(0.20 + sun_facing * 0.46 + puff_fine * 0.18, 0.0, 1.0));
	vec3 cloud_crown = mix(cloud_mid_col, cloud_break_col, clamp(0.48 + sun_facing * 0.50 + puff_billow * 0.18, 0.0, 1.0));
	vec3 cloud_col = mix(cloud_under, cloud_crown, clamp(0.24 + sun_facing * 0.62 + (1.0 - cloud_thick) * 0.24, 0.0, 1.0));
	cloud_col += vec3(1.0, 0.98, 0.94) * (silver_rim * 0.30 + sun_fwd * (0.20 + 0.28 * (1.0 - cloud_thick)));

	// Distance aerial softening near horizon so far clouds settle cleanly into coastal blue haze
	float dist_haze = pow(1.0 - elev, 4.4);
	cloud_col = mix(cloud_col, mix(horizon_mist_col, cloud_break_col, 0.52), dist_haze * 0.56);

	col = mix(col, cloud_col, clamp(cloud_cov * 0.96, 0.0, 0.98));

	// Seamless silvery-blue horizon mist veil matching WaterLightningFX haze_col identically (zero ruler seam!)
	float hor_veil = exp(-pow(elev / 0.048, 1.55));
	col = mix(col, horizon_mist_col, clamp(hor_veil * 0.96, 0.0, 0.98));

	// Keep alpha = 1.0 smoothly down to elev = -0.008 so lake & sky fuse cleanly!
	float alpha = smoothstep(-0.022, -0.008, dir.y) * canopy_opacity * orbit_fade;
	if (alpha <= 0.005) {
		discard;
	}
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 1.0);
}
"""

const SEARCHLIGHT_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.76, 0.88, 1.0);
uniform float intensity = 0.65;
uniform float u_time = 0.0;
uniform float u_seed = 0.0;

varying float v_t;
varying vec2 v_uv;
varying float v_ndv;

float sl_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float sl_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(sl_hash(i), sl_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(sl_hash(i + vec2(0.0, 1.0)), sl_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	v_t = clamp(UV.y, 0.0, 1.0);
	v_uv = UV;
	vec3 n_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 pos_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 vw = normalize(MAIN_CAM_INV_VIEW_MATRIX[3].xyz - pos_w);
	v_ndv = abs(dot(n_w, vw));
}

void fragment() {
	// Soft foggy volumetric Fresnel cone fade (zero sharp polygon edges, pure spatial pass!)
	float edge_soft = pow(clamp(v_ndv, 0.0, 1.0), 2.35);
	float origin_fade = smoothstep(0.0, 0.08, v_t);
	float dist_fade = pow(max(1.0 - v_t, 0.0), 1.65);
	float dust = 0.68 + 0.32 * sl_noise(vec2(v_uv.x * 6.0 + u_seed, v_t * 5.5 - u_time * 0.85));
	float mist_grain = 0.80 + 0.20 * sl_noise(vec2(v_uv.x * 16.0 - u_time * 0.35, v_t * 14.0 + u_time * 1.1));
	float e = edge_soft * origin_fade * dist_fade * dust * mist_grain * intensity;
	if (e < 0.002) {
		discard;
	}
	vec3 col = mix(beam_col, vec3(0.92, 0.96, 1.0), (1.0 - v_t) * 0.38);
	ALBEDO = col * e * 1.05;
	ALPHA = clamp(e, 0.0, 0.56);
}
"""

const RAIN_SQUALL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 squall_col : source_color = vec3(0.28, 0.34, 0.42);
uniform float opacity = 0.28;
uniform float u_time = 0.0;
uniform float u_seed = 0.0;

float rq_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float rq_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(rq_hash(i), rq_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(rq_hash(i + vec2(0.0, 1.0)), rq_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	vec2 uv = UV;
	float h_edge = smoothstep(0.0, 0.28, uv.x) * (1.0 - smoothstep(0.72, 1.0, uv.x));
	float v_edge = smoothstep(0.0, 0.16, uv.y) * (1.0 - smoothstep(0.68, 1.0, uv.y));
	// Slanted vertical virga rain-shaft streaks drifting slowly across the distant lake
	float slant_x = uv.x + uv.y * 0.14;
	float s1 = rq_noise(vec2(slant_x * 14.0 + u_seed - u_time * 0.04, uv.y * 2.4 + u_time * 0.65));
	float s2 = rq_noise(vec2(slant_x * 32.0 - u_seed * 1.7, uv.y * 5.5 + u_time * 1.35));
	float shafts = smoothstep(0.26, 0.82, s1 * 0.65 + s2 * 0.35);
	float alpha = h_edge * v_edge * shafts * opacity;
	if (alpha < 0.004) {
		discard;
	}
	ALBEDO = mix(squall_col * 0.72, squall_col * 1.18, s2 * 0.45 + (1.0 - uv.y) * 0.30);
	ALPHA = clamp(alpha, 0.0, 0.55);
}
"""

const MIST_RIBBON_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 mist_col : source_color = vec3(0.546, 0.596, 0.652);
uniform float opacity = 0.24;
uniform float u_time = 0.0;
uniform float u_seed = 0.0;

float mr_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float mr_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mr_hash(i), mr_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(mr_hash(i + vec2(0.0, 1.0)), mr_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	vec2 uv = UV;
	float hx = smoothstep(0.0, 0.24, uv.x) * (1.0 - smoothstep(0.76, 1.0, uv.x));
	float vy = smoothstep(0.0, 0.22, uv.y) * (1.0 - smoothstep(0.45, 1.0, uv.y));
	float n1 = mr_noise(vec2(uv.x * 5.2 + u_seed - u_time * 0.025, uv.y * 2.2));
	float n2 = mr_noise(vec2(uv.x * 11.5 - u_seed * 1.3 - u_time * 0.04, uv.y * 4.5));
	float wisp = smoothstep(0.22, 0.84, n1 * 0.64 + n2 * 0.36);
	float alpha = hx * vy * wisp * opacity;
	if (alpha < 0.004) {
		discard;
	}
	ALBEDO = mist_col;
	ALPHA = clamp(alpha, 0.0, 0.48);
}
"""

const FLARE_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 smoke_col : source_color = vec3(0.95, 0.44, 0.14);
uniform vec3 high_col : source_color = vec3(0.42, 0.34, 0.32);
uniform float u_time = 0.0;
uniform float u_seed = 0.0;

float fs_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float fs_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(fs_hash(i), fs_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(fs_hash(i + vec2(0.0, 1.0)), fs_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	float h01 = clamp(1.0 - UV.y, 0.0, 1.0);
	// Delicate wind-sheared distress smoke wisp bending naturally downwind (0.84, 0.55, -0.54)!
	float sway = sin(h01 * 5.8 - u_time * 2.2 + u_seed) * (0.35 + h01 * 2.4);
	float wind_bend = pow(h01, 1.35) * 18.5;
	VERTEX.x += sway + wind_bend * 0.84;
	VERTEX.z += cos(h01 * 4.6 - u_time * 1.8 + u_seed * 1.3) * (0.28 + h01 * 1.6) - wind_bend * 0.54;
	VERTEX.y *= 0.78;
}

void fragment() {
	float h01 = clamp(1.0 - UV.y, 0.0, 1.0);
	float u_c = abs(UV.x * 2.0 - 1.0);
	float n1 = fs_noise(vec2(UV.x * 5.2 + u_seed, h01 * 7.2 - u_time * 0.78));
	float n2 = fs_noise(vec2(UV.x * 11.0 - u_seed, h01 * 16.0 - u_time * 1.32));
	float wisp = n1 * 0.60 + n2 * 0.40;
	float half_w = mix(0.14, 0.74, pow(h01, 0.72));
	float lat = 1.0 - smoothstep(half_w * 0.18, half_w, u_c + (0.48 - wisp) * 0.30);
	float vert = smoothstep(0.0, 0.09, h01) * (1.0 - smoothstep(0.48, 1.0, h01));
	float alpha = lat * vert * smoothstep(0.28, 0.84, wisp) * 0.46;
	if (alpha < 0.006) {
		discard;
	}
	vec3 col = mix(smoke_col, high_col, smoothstep(0.04, 0.56, h01));
	col += vec3(1.0, 0.45, 0.12) * exp(-h01 * 9.0) * 0.42;
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.48);
}
"""

const BEACON_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beacon_col : source_color = vec3(1.0, 0.62, 0.16);
uniform float intensity = 1.0;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float core = exp(-r * r * 12.0);
	float halo = exp(-r * r * 3.2) * 0.65;
	float e = (core * 1.4 + halo) * intensity;
	vec3 col = mix(beacon_col, vec3(1.0, 0.98, 0.94), clamp(core * 0.85, 0.0, 0.92));
	ALBEDO = col * e * 3.4;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const TIE_ION_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 ion_col : source_color = vec3(0.32, 1.0, 0.58);
uniform float gain = 4.2;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float core = exp(-r * r * 10.5);
	float halo = exp(-r * r * 2.8) * 0.58;
	float e = core * 1.35 + halo;
	vec3 col = mix(ion_col, vec3(0.95, 1.0, 0.98), clamp(core * 0.88, 0.0, 0.92));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""


class GozantiTarget extends Node3D:
	signal cruiser_destroyed(target_node: Node3D, by_player: bool)
	signal rack_chain_detonation(target_node: Node3D, by_player: bool)

	var display_name: String = "GOZANTI CRUISER"
	var alive: bool = true
	var faction: String = "empire"
	var hit_radius: float = 34.0
	var hp: float = 680.0
	var max_hp: float = 680.0
	var ship_name: String = "Imperial Gozanti Cruiser"
	var is_bot: bool = false
	var shields_up: bool = false
	var release_window_active: bool = false
	var rack_crit_dmg: float = 0.0
	var rack_detonated: bool = false
	var _vfx_ref: Node3D = null
	var _hit_flash_t: float = 0.0

	func setup_target(p_name: String, p_hp: float, p_vfx: Node3D) -> void:
		ship_name = p_name
		display_name = "GOZANTI CRUISER"
		hp = p_hp
		max_hp = p_hp
		_vfx_ref = p_vfx
		alive = true
		release_window_active = false
		rack_crit_dmg = 0.0
		rack_detonated = false

	func apply_hit(dmg: float, by_player: bool = false) -> void:
		apply_hit_at(dmg, by_player, global_position, Vector3.UP)

	func apply_hit_at(dmg: float, by_player: bool = false, hit_pos: Vector3 = Vector3.ZERO, _hit_nrm: Vector3 = Vector3.UP) -> void:
		if not alive or dmg <= 0.0:
			return
		var actual_dmg: float = dmg
		var imp_p: Vector3 = hit_pos if hit_pos.length_squared() > 0.01 else global_position
		var is_ventral_crit: bool = false
		if release_window_active and not rack_detonated:
			var loc_h: Vector3 = to_local(imp_p)
			if loc_h.y < -3.0:
				is_ventral_crit = true
				actual_dmg = dmg * 2.5
				rack_crit_dmg += actual_dmg
		hp = maxf(0.0, hp - actual_dmg)
		_hit_flash_t = 0.14
		if _vfx_ref != null and is_instance_valid(_vfx_ref) and _vfx_ref.has_method("spawn_explosion"):
			var imp_col: Color = Color(0.32, 0.94, 1.0) if is_ventral_crit else Color(1.0, 0.58, 0.18)
			_vfx_ref.call("spawn_explosion", imp_p, 1.15 if is_ventral_crit else 0.72, imp_col, by_player)
		if is_ventral_crit and rack_crit_dmg >= 110.0 and not rack_detonated:
			rack_detonated = true
			hp = maxf(0.0, hp - 240.0)
			rack_chain_detonation.emit(self, by_player)
		if hp <= 0.0:
			alive = false
			cruiser_destroyed.emit(self, by_player)


class HydroIntakeVentTarget extends Node3D:
	signal vent_destroyed(vent_node: Node3D, facility_idx: int, outward_normal: Vector3, by_player: bool)

	var display_name: String = "HYDRO INTAKE VENT"
	var faction: String = "empire"
	var alive: bool = true
	var hp: float = 110.0
	var max_hp: float = 110.0
	var hit_radius: float = 11.5
	var facility_idx: int = 0
	var outward_normal: Vector3 = Vector3.FORWARD
	var _vfx_ref: Node3D = null
	var _glow_mat: ShaderMaterial = null
	var _omni: OmniLight3D = null

	func setup_vent(p_fac_idx: int, p_out_n: Vector3, p_hp: float, p_vfx: Node3D, glow_mat: ShaderMaterial, omni: OmniLight3D) -> void:
		facility_idx = p_fac_idx
		outward_normal = p_out_n.normalized()
		hp = p_hp
		max_hp = p_hp
		_vfx_ref = p_vfx
		_glow_mat = glow_mat
		_omni = omni
		alive = true

	func apply_hit(dmg: float, by_player: bool = false) -> void:
		apply_hit_at(dmg, by_player, global_position, outward_normal)

	func apply_hit_at(dmg: float, by_player: bool = false, hit_pos: Vector3 = Vector3.ZERO, _hit_nrm: Vector3 = Vector3.UP) -> void:
		if not alive or dmg <= 0.0:
			return
		hp = maxf(0.0, hp - dmg)
		var imp_p: Vector3 = hit_pos if hit_pos.length_squared() > 0.01 else global_position
		if _vfx_ref != null and is_instance_valid(_vfx_ref) and _vfx_ref.has_method("spawn_explosion"):
			_vfx_ref.call("spawn_explosion", imp_p, 0.85, Color(0.36, 0.92, 1.0), by_player)
		if hp <= 0.0:
			alive = false
			if _glow_mat != null:
				_glow_mat.set_shader_parameter("intensity", 0.0)
			if _omni != null and is_instance_valid(_omni):
				_omni.light_energy = 0.0
			if _vfx_ref != null and is_instance_valid(_vfx_ref) and _vfx_ref.has_method("spawn_explosion"):
				_vfx_ref.call("spawn_explosion", global_position, 2.8, Color(0.75, 0.92, 1.0), true)
			vent_destroyed.emit(self, facility_idx, outward_normal, by_player)


class NarkinaRescueTransport extends Node3D:
	signal transport_destroyed(tr_node: Node3D, is_gr75: bool)

	var display_name: String = "REBEL RESCUE U-WING"
	var faction: String = "alliance"
	var alive: bool = true
	var hp: float = 240.0
	var max_hp: float = 240.0
	var hit_radius: float = 16.0
	var is_gr75: bool = false
	var phase: String = "APPROACH"
	var phase_t: float = 0.0
	var target_facility_idx: int = 0
	var board_pos: Vector3 = Vector3.ZERO
	var approach_start: Vector3 = Vector3.ZERO
	var skim_exit_x: float = 0.0
	var vel: Vector3 = Vector3.FORWARD * 80.0
	var wake_cd: float = 0.0
	var fire_cd: float = 1.4
	var spotlight_node: Node3D = null
	var beacon_mat: ShaderMaterial = null
	var _vfx_ref: Node3D = null

	func setup_transport(p_is_gr75: bool, p_fac_idx: int, p_vfx: Node3D) -> void:
		is_gr75 = p_is_gr75
		target_facility_idx = p_fac_idx
		_vfx_ref = p_vfx
		display_name = "BREAKOUT GR-75 TRANSPORT" if p_is_gr75 else "REBEL RESCUE U-WING"
		hp = 520.0 if p_is_gr75 else 240.0
		max_hp = hp
		hit_radius = 32.0 if p_is_gr75 else 16.0
		alive = true
		phase = "APPROACH"
		phase_t = 0.0

	func apply_hit(dmg: float, by_player: bool = false) -> void:
		apply_hit_at(dmg, by_player, global_position, Vector3.UP)

	func apply_hit_at(dmg: float, by_player: bool = false, hit_pos: Vector3 = Vector3.ZERO, _hit_nrm: Vector3 = Vector3.UP) -> void:
		if not alive or dmg <= 0.0:
			return
		hp = maxf(0.0, hp - dmg)
		var imp_p: Vector3 = hit_pos if hit_pos.length_squared() > 0.01 else global_position
		if _vfx_ref != null and is_instance_valid(_vfx_ref) and _vfx_ref.has_method("spawn_explosion"):
			_vfx_ref.call("spawn_explosion", imp_p, 0.9, Color(1.0, 0.56, 0.18), by_player)
		if hp <= 0.0:
			alive = false
			transport_destroyed.emit(self, is_gr75)


class WardenShuttleTarget extends Node3D:
	signal shuttle_destroyed(shuttle_node: Node3D, by_player: bool)

	var display_name: String = "IMPERIAL WARDEN SHUTTLE"
	var faction: String = "empire"
	var alive: bool = true
	var hp: float = 360.0
	var max_hp: float = 360.0
	var hit_radius: float = 18.0
	var ascent_t: float = 0.0
	var escaped: bool = false
	var fire_cd: float = 1.6
	var escorts: Array[Node3D] = []
	var _vfx_ref: Node3D = null

	func setup_shuttle(p_vfx: Node3D) -> void:
		_vfx_ref = p_vfx
		hp = 360.0
		max_hp = 360.0
		alive = true
		ascent_t = 0.0
		escaped = false

	func apply_hit(dmg: float, by_player: bool = false) -> void:
		apply_hit_at(dmg, by_player, global_position, Vector3.UP)

	func apply_hit_at(dmg: float, by_player: bool = false, hit_pos: Vector3 = Vector3.ZERO, _hit_nrm: Vector3 = Vector3.UP) -> void:
		if not alive or dmg <= 0.0:
			return
		hp = maxf(0.0, hp - dmg)
		var imp_p: Vector3 = hit_pos if hit_pos.length_squared() > 0.01 else global_position
		if _vfx_ref != null and is_instance_valid(_vfx_ref) and _vfx_ref.has_method("spawn_explosion"):
			_vfx_ref.call("spawn_explosion", imp_p, 1.0, Color(1.0, 0.60, 0.20), by_player)
		if hp <= 0.0:
			alive = false
			shuttle_destroyed.emit(self, by_player)


var _battle_root: Node3D = null
var _surface_root: Node3D = null
var _water_fx: Node3D = null
var _vfx: Node3D = null
var _crash_fx: Node3D = null
var _on_tie_drop_cb: Callable = Callable()

var _sim_t: float = 0.0
var _sky_dome: MeshInstance3D = null
var _sky_mat: ShaderMaterial = null
var _beacon_shader: Shader = null
var _tie_ion_shader: Shader = null
var _searchlight_shader: Shader = null
var _rain_squall_shader: Shader = null
var _mist_ribbon_shader: Shader = null
var _flare_smoke_shader: Shader = null
var _gunmetal_mat: StandardMaterial3D = null
var _dark_alloy_mat: StandardMaterial3D = null
var _orange_accent_mat: StandardMaterial3D = null
var _white_jumpsuit_mat: StandardMaterial3D = null
var _searchlight_cone_mesh: ArrayMesh = null
var _yoke_mesh: ArrayMesh = null

var _world_props_root: Node3D = null
var _facilities: Array[Dictionary] = []
var _pier_zones: Array = []
var _pier_yaws: Array = []
var _searchlights: Array[Dictionary] = []
var _squall_mats: Array[ShaderMaterial] = []
var _mist_mats: Array[ShaderMaterial] = []
var _spire_beacons: Array[Dictionary] = []
var _rescue_clusters: Array[Dictionary] = []
var _gozanti_units: Array[Dictionary] = []
var _pending_clamp_blasts: Array[Dictionary] = []
var _dropping_ties: Array[Dictionary] = []
var _rescue_transports: Array[NarkinaRescueTransport] = []
var _respawn_uwing_cd: float = 0.0
var _warden_shuttle: WardenShuttleTarget = null
var _warden_launched: bool = false
var _warden_launch_pos: Vector3 = Vector3(-40.0, -72.0, -580.0)
var _reactors_destroyed: int = 0
var _last_cold_mist_bonus: bool = false

var _ship_wake_cd: Dictionary = {}
var _bolt_prev_y: Dictionary = {}
var _bolt_graze_cd: Dictionary = {}
var _bolt_cleanup_cd: float = 0.0
var _rng: RandomNumberGenerator = RandomNumberGenerator.new()
var _is_setup: bool = false
var _preview_mode: bool = false
var _total_drops: int = 0
var _total_bolt_impacts: int = 0
var _total_ship_wakes: int = 0


func _get_root_autoload(autoload_name: String) -> Node:
	if is_inside_tree():
		return get_node_or_null("/root/" + autoload_name)
	if _battle_root != null and is_instance_valid(_battle_root) and _battle_root.is_inside_tree():
		return _battle_root.get_node_or_null("/root/" + autoload_name)
	if _surface_root != null and is_instance_valid(_surface_root) and _surface_root.is_inside_tree():
		return _surface_root.get_node_or_null("/root/" + autoload_name)
	return null


func _is_mobile_mode() -> bool:
	var st: Node = _get_root_autoload("SquadronState")
	if st != null and st.has_method("is_mobile_mode"):
		return bool(st.call("is_mobile_mode"))
	return false


func _play_sfx_safe(kind: String, vol_db: float) -> void:
	var aud: Node = _get_root_autoload("FlightAudio")
	if aud != null and aud.has_method("play_sfx"):
		aud.call("play_sfx", kind, vol_db)


func _play_sfx_3d_safe(pos: Vector3, kind: String, vol_db: float, max_dist: float = 1200.0) -> void:
	var aud: Node = _get_root_autoload("FlightAudio")
	if aud != null and aud.has_method("play_sfx_3d"):
		aud.call("play_sfx_3d", pos, kind, vol_db, max_dist)
	elif aud != null and aud.has_method("play_sfx"):
		aud.call("play_sfx", kind, vol_db)


func _sample_lake_wave_y(wx: float, wz: float) -> float:
	if _water_fx != null and is_instance_valid(_water_fx):
		var scr: Script = _water_fx.get_script() as Script
		if scr != null and scr.has_method("sample_wave_height"):
			return LAKE_Y + float(scr.call("sample_wave_height", wx, wz, _sim_t, false, true))
	return LAKE_Y


func setup(battle_root: Node3D, surface_root: Node3D, water_fx: Node3D, vfx: Node3D, on_tie_drop_cb: Callable = Callable(), crash_fx: Node3D = null, prison_specs: Array = []) -> void:
	_battle_root = battle_root
	_surface_root = surface_root if (surface_root != null and is_instance_valid(surface_root)) else self
	_water_fx = water_fx
	_vfx = vfx
	_crash_fx = crash_fx
	if _crash_fx == null and _battle_root != null and is_instance_valid(_battle_root):
		var cfx_v: Variant = _battle_root.get("_crash_fx")
		if cfx_v is Node3D and is_instance_valid(cfx_v):
			_crash_fx = cfx_v as Node3D
	if _crash_fx != null and is_instance_valid(_crash_fx) and _crash_fx.has_method("set_water_fx") and _water_fx != null:
		_crash_fx.call("set_water_fx", _water_fx)
	_on_tie_drop_cb = on_tie_drop_cb
	_rng.seed = 50525
	_sim_t = 0.0
	_preview_mode = false
	_total_drops = 0
	_total_bolt_impacts = 0
	_total_ship_wakes = 0
	_reactors_destroyed = 0
	_warden_launched = false
	_last_cold_mist_bonus = false
	_respawn_uwing_cd = 0.0
	_ship_wake_cd.clear()
	_bolt_prev_y.clear()
	_bolt_graze_cd.clear()

	_clear_existing()
	_ensure_shared_resources()

	_world_props_root = Node3D.new()
	_world_props_root.name = "Narkina5WowProps"
	_surface_root.add_child(_world_props_root)

	_discover_facilities(prison_specs)
	_build_dramatic_andor_sky()
	_sync_mirror_water_palette()
	_push_octagonal_pier_zones()
	_build_environment_atmosphere()
	_spawn_escape_rescue_clusters()
	_spawn_facility_colliders_and_defenses()
	_spawn_gozanti_cruisers()
	_setup_imperial_searchlights()
	_spawn_initial_rescue_transports()
	_is_setup = true


func _clear_existing() -> void:
	for gu in _gozanti_units:
		var root_n: Node3D = gu.get("root", null) as Node3D
		if root_n != null and is_instance_valid(root_n):
			root_n.queue_free()
	_gozanti_units.clear()
	_pending_clamp_blasts.clear()
	for dt_u in _dropping_ties:
		var tn: Node3D = dt_u.get("node", null) as Node3D
		if tn != null and is_instance_valid(tn):
			tn.queue_free()
	_dropping_ties.clear()
	for tr in _rescue_transports:
		if tr != null and is_instance_valid(tr):
			tr.queue_free()
	_rescue_transports.clear()
	if _warden_shuttle != null and is_instance_valid(_warden_shuttle):
		for esc in _warden_shuttle.escorts:
			if esc != null and is_instance_valid(esc):
				esc.queue_free()
		_warden_shuttle.queue_free()
		_warden_shuttle = null
	if _world_props_root != null and is_instance_valid(_world_props_root):
		_world_props_root.queue_free()
		_world_props_root = null
	if _sky_dome != null and is_instance_valid(_sky_dome):
		_sky_dome.queue_free()
		_sky_dome = null
	_facilities.clear()
	_pier_zones.clear()
	_pier_yaws.clear()
	_searchlights.clear()
	_squall_mats.clear()
	_mist_mats.clear()
	_spire_beacons.clear()
	_rescue_clusters.clear()


func _ensure_shared_resources() -> void:
	if _beacon_shader == null:
		_beacon_shader = Shader.new()
		_beacon_shader.code = BEACON_GLOW_SHADER
	if _tie_ion_shader == null:
		_tie_ion_shader = Shader.new()
		_tie_ion_shader.code = TIE_ION_GLOW_SHADER
	if _searchlight_shader == null:
		_searchlight_shader = Shader.new()
		_searchlight_shader.code = SEARCHLIGHT_BEAM_SHADER
	if _rain_squall_shader == null:
		_rain_squall_shader = Shader.new()
		_rain_squall_shader.code = RAIN_SQUALL_SHADER
	if _mist_ribbon_shader == null:
		_mist_ribbon_shader = Shader.new()
		_mist_ribbon_shader.code = MIST_RIBBON_SHADER
	if _flare_smoke_shader == null:
		_flare_smoke_shader = Shader.new()
		_flare_smoke_shader.code = FLARE_SMOKE_SHADER
	if _gunmetal_mat == null:
		_gunmetal_mat = StandardMaterial3D.new()
		_gunmetal_mat.albedo_color = Color(0.20, 0.23, 0.27)
		_gunmetal_mat.metallic = 0.76
		_gunmetal_mat.roughness = 0.38
	if _dark_alloy_mat == null:
		_dark_alloy_mat = StandardMaterial3D.new()
		_dark_alloy_mat.albedo_color = Color(0.11, 0.13, 0.16)
		_dark_alloy_mat.metallic = 0.65
		_dark_alloy_mat.roughness = 0.52
	if _orange_accent_mat == null:
		_orange_accent_mat = StandardMaterial3D.new()
		_orange_accent_mat.albedo_color = Color(0.92, 0.42, 0.12)
		_orange_accent_mat.roughness = 0.55
		_orange_accent_mat.metallic = 0.08
	if _white_jumpsuit_mat == null:
		_white_jumpsuit_mat = StandardMaterial3D.new()
		_white_jumpsuit_mat.albedo_color = Color(0.84, 0.87, 0.90)
		_white_jumpsuit_mat.roughness = 0.65
	if _searchlight_cone_mesh == null:
		_searchlight_cone_mesh = _build_searchlight_cone_mesh()
	if _yoke_mesh == null:
		_yoke_mesh = _build_beveled_clamp_yoke_mesh()


func _build_searchlight_cone_mesh() -> ArrayMesh:
	# Smooth 28-seg open volumetric frustum cone along -Z (length = 1.0, UV.y = 0 at emitter -> 1 at tip)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 28
	var rings: int = 6
	for ri in range(rings):
		var v0: float = float(ri) / float(rings)
		var v1: float = float(ri + 1) / float(rings)
		var r0: float = lerpf(0.06, 1.0, v0)
		var r1: float = lerpf(0.06, 1.0, v1)
		var z0: float = -v0
		var z1: float = -v1
		for si in range(segs):
			var u0: float = float(si) / float(segs)
			var u1: float = float(si + 1) / float(segs)
			var a0: float = u0 * TAU
			var a1: float = u1 * TAU
			var n0 := Vector3(cos(a0), sin(a0), 0.25).normalized()
			var n1 := Vector3(cos(a1), sin(a1), 0.25).normalized()
			var p00 := Vector3(cos(a0) * r0, sin(a0) * r0, z0)
			var p10 := Vector3(cos(a1) * r0, sin(a1) * r0, z0)
			var p01 := Vector3(cos(a0) * r1, sin(a0) * r1, z1)
			var p11 := Vector3(cos(a1) * r1, sin(a1) * r1, z1)
			st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(n1); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
			st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(n0); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)
	return st.commit()


func _add_flanged_ring(st: SurfaceTool, y_top: float, y_bot: float, r_top: float, r_bot: float, segs: int = 24) -> void:
	for i in range(segs):
		var a0: float = (float(i) / float(segs)) * TAU
		var a1: float = (float(i + 1) / float(segs)) * TAU
		var c0: float = cos(a0); var s0: float = sin(a0)
		var c1: float = cos(a1); var s1: float = sin(a1)
		var p00 := Vector3(c0 * r_bot, y_bot, s0 * r_bot)
		var p10 := Vector3(c1 * r_bot, y_bot, s1 * r_bot)
		var p01 := Vector3(c0 * r_top, y_top, s0 * r_top)
		var p11 := Vector3(c1 * r_top, y_top, s1 * r_top)
		var n0 := Vector3(c0, (r_bot - r_top) * 0.25, s0).normalized()
		var n1 := Vector3(c1, (r_bot - r_top) * 0.25, s1).normalized()
		st.set_normal(n0); st.add_vertex(p00)
		st.set_normal(n1); st.add_vertex(p10)
		st.set_normal(n1); st.add_vertex(p11)
		st.set_normal(n0); st.add_vertex(p00)
		st.set_normal(n1); st.add_vertex(p11)
		st.set_normal(n0); st.add_vertex(p01)


func _add_chamfered_strut(st: SurfaceTool, p_a: Vector3, p_b: Vector3, rad: float, sides: int = 8) -> void:
	var axis: Vector3 = p_b - p_a
	var alen: float = axis.length()
	if alen < 0.001:
		return
	var fwd: Vector3 = axis / alen
	var ref_u: Vector3 = Vector3.RIGHT if absf(fwd.y) > 0.9 else Vector3.UP
	var u: Vector3 = fwd.cross(ref_u).normalized()
	var v: Vector3 = fwd.cross(u).normalized()
	for i in range(sides):
		var a0: float = (float(i) / float(sides)) * TAU
		var a1: float = (float(i + 1) / float(sides)) * TAU
		var d0: Vector3 = u * cos(a0) + v * sin(a0)
		var d1: Vector3 = u * cos(a1) + v * sin(a1)
		var v00: Vector3 = p_a + d0 * rad
		var v10: Vector3 = p_a + d1 * rad
		var v01: Vector3 = p_b + d0 * rad
		var v11: Vector3 = p_b + d1 * rad
		st.set_normal(d0); st.add_vertex(v00)
		st.set_normal(d1); st.add_vertex(v10)
		st.set_normal(d1); st.add_vertex(v11)
		st.set_normal(d0); st.add_vertex(v00)
		st.set_normal(d1); st.add_vertex(v11)
		st.set_normal(d0); st.add_vertex(v01)


func _build_beveled_clamp_yoke_mesh() -> ArrayMesh:
	# Multi-layered AAA Gozanti hydraulic gantry yoke + 24-seg collared docking ring + twin A-frame hydraulic actuators!
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# Upper belly mounting flange (beveled 24-seg ring)
	_add_flanged_ring(st, 0.25, 0.05, 1.38, 1.55, 24)
	_add_flanged_ring(st, 0.05, -0.35, 1.55, 1.42, 24)
	# Central ribbed hydraulic sleeve
	_add_flanged_ring(st, -0.35, -1.45, 0.92, 0.86, 24)
	_add_flanged_ring(st, -0.68, -0.92, 1.08, 1.08, 24)
	_add_flanged_ring(st, -1.08, -1.28, 1.08, 1.08, 24)
	# Lower collared docking ring gripping TIE dorsal hatch (flanged bevel lip)
	_add_flanged_ring(st, -1.45, -1.72, 1.18, 1.48, 24)
	_add_flanged_ring(st, -1.72, -2.18, 1.48, 1.46, 24)
	_add_flanged_ring(st, -2.18, -2.35, 1.46, 1.24, 24)
	# 4 heavy angled hydraulic A-frame actuator struts & twin jaw pincers
	for ang_deg in [35.0, 145.0, 215.0, 325.0]:
		var ar: float = deg_to_rad(float(ang_deg))
		var dir_h := Vector3(cos(ar), 0.0, sin(ar))
		_add_chamfered_strut(st, dir_h * 1.25 + Vector3(0.0, -0.10, 0.0), dir_h * 1.32 + Vector3(0.0, -1.92, 0.0), 0.20, 10)
		_add_chamfered_strut(st, dir_h * 1.36 + Vector3(0.0, -1.86, 0.0), dir_h * 1.12 + Vector3(0.0, -2.55, 0.0), 0.18, 8)
	return st.commit()


func _discover_facilities(prison_specs: Array) -> void:
	_facilities.clear()
	_pier_zones.clear()
	_pier_yaws.clear()
	var specs_use: Array = prison_specs if not prison_specs.is_empty() else DEFAULT_PRISON_SPECS
	var fac_nums: Array = [5, 3, 7, 2, 4, 6]
	for idx in range(specs_use.size()):
		var sp: Array = specs_use[idx] as Array
		var fname: String = str(sp[0])
		var pos: Vector3 = sp[1] as Vector3
		var ext: float = float(sp[2])
		var yaw_deg: float = float(sp[3])
		var is_smoking: bool = bool(sp[4]) if sp.size() > 4 else (idx < 3)
		var y_scale: float = 0.65 if ext >= 450.0 else 1.0
		if sp.size() > 5 and float(sp[5]) > 0.1 and float(sp[5]) <= 1.5:
			y_scale = float(sp[5])
		var fac_num: int = int(fac_nums[idx]) if idx < fac_nums.size() else (idx + 1)

		# Compute exact model scale matching ShipCatalog.instantiate_glb rotated AABB fit
		var a_mod: float = fmod(absf(yaw_deg), 45.0)
		var d_ang: float = minf(a_mod, 45.0 - a_mod)
		var model_scale: float = ext / maxf(1.0, 100.0 * cos(deg_to_rad(d_ang)))
		var model_y_scale: float = model_scale * y_scale

		# Read live spawned node if already placed in _surface_root for millimeter-exact scale, y_scale & yaw!
		if _surface_root != null and is_instance_valid(_surface_root):
			var ch: Node = _surface_root.get_node_or_null(fname)
			if ch is Node3D:
				var live_node: Node3D = ch as Node3D
				pos = Vector3(live_node.position.x, LAKE_Y, live_node.position.z)
				if live_node.has_meta("rot_y_deg"):
					yaw_deg = float(live_node.get_meta("rot_y_deg"))
				var root_sx: float = absf(live_node.scale.x)
				var root_sy: float = absf(live_node.scale.y)
				if live_node.has_meta("model_node"):
					var mn: Node3D = live_node.get_meta("model_node") as Node3D
					if mn != null and is_instance_valid(mn) and mn.scale.x > 0.1:
						model_scale = mn.scale.x * maxf(0.01, root_sx)
						model_y_scale = mn.scale.y * maxf(0.01, root_sy)
						y_scale = model_y_scale / maxf(0.01, model_scale)
						ext = model_scale * 100.0 * cos(deg_to_rad(d_ang))

		var r_water_corner: float = 42.8 * model_scale
		var r_parapet_corner: float = 44.5 * model_scale
		var r_outer_top: float = 50.0 * model_scale
		var parapet_y: float = LAKE_Y + 13.8 * model_y_scale
		var inner_deck_y: float = LAKE_Y + 10.65 * model_y_scale
		var yaw_rad: float = deg_to_rad(yaw_deg)

		_pier_zones.append(Vector4(pos.x, pos.z, r_water_corner, 1.0))
		_pier_yaws.append(yaw_rad)
		_facilities.append({
			"idx": idx,
			"name": fname,
			"fac_num": fac_num,
			"pos": pos,
			"ext": ext,
			"yaw_deg": yaw_deg,
			"yaw_rad": yaw_rad,
			"y_scale": y_scale,
			"model_scale": model_scale,
			"model_y_scale": model_y_scale,
			"r_water_corner": r_water_corner,
			"r_parapet_corner": r_parapet_corner,
			"r_outer_top": r_outer_top,
			"parapet_y": parapet_y,
			"inner_deck_y": inner_deck_y,
			"is_hero": (idx < 3),
			"is_smoking": is_smoking,
			"blackout": false,
			"reactor": null,
			"vents": [] as Array[Node3D],
			"turrets": [] as Array[Node3D],
			"searchlight_indices": [] as Array[int],
		})
	if not _facilities.is_empty():
		var f0: Dictionary = _facilities[0]
		var f0p: Vector3 = f0["pos"] as Vector3
		var f0_deck: float = float(f0["inner_deck_y"])
		_warden_launch_pos = Vector3(f0p.x, f0_deck + 12.0, f0p.z)


func _push_octagonal_pier_zones() -> void:
	if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("set_pier_zones"):
		_water_fx.call("set_pier_zones", _pier_zones, _pier_yaws)


func _find_world_env() -> WorldEnvironment:
	var starts: Array[Node] = [_battle_root, _surface_root, self]
	for st_n in starts:
		if st_n == null or not is_instance_valid(st_n):
			continue
		for ch in st_n.get_children():
			if ch is WorldEnvironment:
				return ch as WorldEnvironment
		var p: Node = st_n.get_parent()
		while p != null:
			for ch2 in p.get_children():
				if ch2 is WorldEnvironment:
					return ch2 as WorldEnvironment
			p = p.get_parent()
	return null


func _build_dramatic_andor_sky() -> void:
	var sun_d := Vector3(-0.36, 0.32, -0.88).normalized()
	var cfx: Node = _get_root_autoload("CinemaFX")
	var volumes: bool = cfx != null and bool(cfx.call("has_sky_volumes", "narkina_5"))

	# 1. Unify WorldEnvironment sky & fog horizon with our crisp North-Atlantic blue sky palette
	var wenv: WorldEnvironment = _find_world_env()
	if wenv != null and wenv.environment != null:
		var env: Environment = wenv.environment
		env.fog_light_color = SKY_HORIZON_MIST_COL
		env.fog_sky_affect = 0.04
		env.volumetric_fog_albedo = SKY_HORIZON_MIST_COL
		env.volumetric_fog_sky_affect = 0.04
		if env.sky != null and env.sky.sky_material is ShaderMaterial:
			var sm: ShaderMaterial = env.sky.sky_material as ShaderMaterial
			sm.set_shader_parameter("zenith_col", SKY_ZENITH_COL)
			sm.set_shader_parameter("mid_col", SKY_MID_BLUE_COL)
			sm.set_shader_parameter("horizon_col", SKY_HORIZON_MIST_COL)
			sm.set_shader_parameter("cloud_lit_col", SKY_CLOUD_BREAK_COL)
			sm.set_shader_parameter("cloud_shd_col", SKY_STORM_DARK_COL)
			sm.set_shader_parameter("cloud_cover", 0.0 if volumes else 0.50)
			sm.set_shader_parameter("cloud_scale", 2.1)
			sm.set_shader_parameter("cloud_sharpness", 0.44)
			sm.set_shader_parameter("sun_gain", 1.65)
			sm.set_shader_parameter("mie_strength", 0.36)

	# 2. Hide legacy pale SkyCumulusLayer box so our crisp coastal blue-and-cloud canopy renders cleanly
	if _surface_root != null and is_instance_valid(_surface_root):
		var cum: Node = _surface_root.get_node_or_null("SkyCumulusLayer")
		if cum is Node3D:
			(cum as Node3D).visible = false

	# 3. Build custom layered procedural Andor coastal blue sky + sunlit clouds dome
	var sh := Shader.new()
	sh.code = ANDOR_SKY_CANOPY_SHADER
	_sky_mat = ShaderMaterial.new()
	_sky_mat.shader = sh
	_sky_mat.render_priority = -24
	_sky_mat.set_shader_parameter("sun_dir", sun_d)
	_sky_mat.set_shader_parameter("zenith_col", SKY_ZENITH_COL)
	_sky_mat.set_shader_parameter("mid_blue_col", SKY_MID_BLUE_COL)
	_sky_mat.set_shader_parameter("storm_dark_col", SKY_STORM_DARK_COL)
	_sky_mat.set_shader_parameter("cloud_mid_col", SKY_CLOUD_MID_COL)
	_sky_mat.set_shader_parameter("cloud_break_col", SKY_CLOUD_BREAK_COL)
	_sky_mat.set_shader_parameter("horizon_mist_col", SKY_HORIZON_MIST_COL)
	_sky_mat.set_shader_parameter("u_time", 0.0)
	_sky_mat.set_shader_parameter("canopy_opacity", 1.0)

	var smesh := SphereMesh.new()
	smesh.radius = 12800.0
	smesh.height = 25600.0
	smesh.radial_segments = 64
	smesh.rings = 32
	smesh.is_hemisphere = false

	_sky_dome = MeshInstance3D.new()
	_sky_dome.name = "NarkinaDramaticSkyDome"
	_sky_dome.mesh = smesh
	_sky_dome.material_override = _sky_mat
	_sky_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_sky_dome.extra_cull_margin = 26000.0
	_sky_dome.position = Vector3(0.0, LAKE_Y - 120.0, -600.0)
	_surface_root.add_child(_sky_dome)
	if cfx != null:
		cfx.call("add_painted_clouds", _sky_dome)


func _sync_mirror_water_palette() -> void:
	if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("set_mirror_sky_palette"):
		_water_fx.call(
			"set_mirror_sky_palette",
			SKY_ZENITH_COL,
			SKY_MID_BLUE_COL,
			LAKE_CLOUD_REFL_COL,
			SKY_HORIZON_MIST_COL,
			1.24
		)


func _build_environment_atmosphere() -> void:
	var is_mob: bool = _is_mobile_mode()
	# Low Shoreline Mist Ribbons hugging the distant stepped limestone quarry cliffs (4,800-6,400m)
	# (Keep the crisp blue sky free of dark slanted rain-squall quads!)
	var n_mist: int = 3 if is_mob else 6
	var mr_mesh := QuadMesh.new()
	mr_mesh.size = Vector2(2200.0, 170.0)
	var mist_ref := Vector3(0.0, LAKE_Y + 68.0, -580.0)
	for mi in range(n_mist):
		var az_m: float = deg_to_rad(-115.0 + float(mi) * (230.0 / float(maxi(1, n_mist - 1))))
		var dist_m: float = 4400.0 + float(mi % 2) * 620.0
		var mmat := ShaderMaterial.new()
		mmat.shader = _mist_ribbon_shader
		mmat.set_shader_parameter("mist_col", SKY_HORIZON_MIST_COL)
		mmat.set_shader_parameter("opacity", 0.14)
		mmat.set_shader_parameter("u_time", 0.0)
		mmat.set_shader_parameter("u_seed", float(mi) * 2.41 + 0.5)
		_mist_mats.append(mmat)
		var mr := MeshInstance3D.new()
		mr.name = "ShoreMistRibbon_%d" % mi
		mr.mesh = mr_mesh
		mr.material_override = mmat
		mr.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var mr_pos := Vector3(sin(az_m) * dist_m, LAKE_Y + 68.0, -580.0 - cos(az_m) * dist_m)
		_world_props_root.add_child(mr)
		mr.look_at_from_position(mr_pos, mist_ref, Vector3.UP)


func _build_raft_cluster_mesh() -> ArrayMesh:
	# Multi-layered beveled tubular salvage pontoon/raft assembly (24-seg flotation tubes + beveled deck planks)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for sx in [-1.55, 1.55]:
		_add_chamfered_strut(st, Vector3(float(sx), 0.25, -2.8), Vector3(float(sx), 0.25, 2.8), 0.52, 16)
	for sz in [-2.2, 0.0, 2.2]:
		_add_chamfered_strut(st, Vector3(-1.55, 0.42, float(sz)), Vector3(1.55, 0.42, float(sz)), 0.22, 12)
	# Central survival crate & rescue mast collar
	_add_flanged_ring(st, 1.05, 0.35, 0.62, 0.72, 16)
	_add_chamfered_strut(st, Vector3(0.0, 0.95, 0.0), Vector3(0.0, 2.85, 0.0), 0.09, 10)
	return st.commit()


func _spawn_escape_rescue_clusters() -> void:
	# 5 "One Way Out" bobbing escaping-inmate raft/swimmer clusters placed dynamically OUTSIDE each colossal prison!
	var raft_mesh: ArrayMesh = _build_raft_cluster_mesh()
	var swimmer_mesh := CapsuleMesh.new()
	swimmer_mesh.radius = 0.34
	swimmer_mesh.height = 1.25
	swimmer_mesh.radial_segments = 12
	swimmer_mesh.rings = 4
	var flare_q := QuadMesh.new()
	flare_q.size = Vector2(3.8, 3.8)
	var smoke_q := QuadMesh.new()
	smoke_q.size = Vector2(3.4, 24.0)
	smoke_q.subdivide_width = 4
	smoke_q.subdivide_depth = 12

	# Place clusters outside the waterline perimeter of Hero Facilities 5, 3, 7 at clear lake-facing angles!
	var rel_defs: Array = [
		[0, deg_to_rad(52.0), 115.0, 0.3],
		[0, deg_to_rad(132.0), 135.0, 1.9],
		[1, deg_to_rad(62.0), 125.0, 3.4],
		[1, deg_to_rad(118.0), 145.0, 4.8],
		[2, deg_to_rad(122.0), 120.0, 2.5],
	]
	for ci in range(rel_defs.size()):
		var rd: Array = rel_defs[ci] as Array
		var fidx: int = clampi(int(rd[0]), 0, maxi(0, _facilities.size() - 1))
		var fac: Dictionary = _facilities[fidx]
		var fpos: Vector3 = fac["pos"] as Vector3
		var r_off: float = float(fac["r_water_corner"]) + float(rd[2])
		var ang: float = float(rd[1])
		var cp := Vector3(fpos.x + cos(ang) * r_off, LAKE_Y, fpos.z + sin(ang) * r_off)
		var cph: float = float(rd[3])
		var root_c := Node3D.new()
		root_c.name = "EscapeRescueCluster_%d" % ci
		root_c.position = Vector3(cp.x, LAKE_Y + 0.5, cp.z)
		root_c.rotation_degrees.y = cph * 57.3

		var raft_mi := MeshInstance3D.new()
		raft_mi.mesh = raft_mesh
		raft_mi.material_override = _dark_alloy_mat
		raft_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root_c.add_child(raft_mi)

		for sw_i in range(4):
			var sw_a: float = float(sw_i) * 1.57 + 0.55
			var sw_r: float = 3.2 + float(sw_i % 2) * 1.6
			var sw := MeshInstance3D.new()
			sw.mesh = swimmer_mesh
			sw.material_override = _orange_accent_mat if (sw_i % 2 == 0) else _white_jumpsuit_mat
			sw.position = Vector3(cos(sw_a) * sw_r, 0.08, sin(sw_a) * sw_r)
			sw.rotation_degrees = Vector3(68.0, rad_to_deg(sw_a), 0.0)
			sw.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root_c.add_child(sw)

		# Delicate flickering orange distress flare buoy + wind-sheared thin curling orange smoke wisp!
		var fmat := ShaderMaterial.new()
		fmat.shader = _beacon_shader
		fmat.set_shader_parameter("beacon_col", Color(1.0, 0.42, 0.10))
		fmat.set_shader_parameter("intensity", 1.65)
		for ry in [0.0, 90.0]:
			var fq := MeshInstance3D.new()
			fq.mesh = flare_q
			fq.material_override = fmat
			fq.position = Vector3(0.0, 2.85, 0.0)
			fq.rotation_degrees.y = float(ry)
			fq.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root_c.add_child(fq)

		var flt := OmniLight3D.new()
		flt.light_color = Color(1.0, 0.44, 0.12)
		flt.light_energy = 7.0
		flt.omni_range = 62.0
		flt.light_volumetric_fog_energy = 0.0
		flt.shadow_enabled = false
		flt.position = Vector3(0.0, 3.2, 0.0)
		root_c.add_child(flt)

		var smk_mat := ShaderMaterial.new()
		smk_mat.shader = _flare_smoke_shader
		smk_mat.set_shader_parameter("u_time", 0.0)
		smk_mat.set_shader_parameter("u_seed", cph * 3.1 + float(ci))
		# Unrotated world-aligned smoke wrapper so downwind bend (0.84, 0.55, -0.54) matches main prison smoke!
		var smk_wrap := Node3D.new()
		smk_wrap.rotation_degrees.y = -cph * 57.3
		for sry in [0.0, 90.0]:
			var sq := MeshInstance3D.new()
			sq.mesh = smoke_q
			sq.material_override = smk_mat
			sq.position = Vector3(0.0, 12.6, 0.0)
			sq.rotation_degrees.y = float(sry)
			sq.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			smk_wrap.add_child(sq)
		root_c.add_child(smk_wrap)

		_world_props_root.add_child(root_c)
		_rescue_clusters.append({
			"root": root_c,
			"base_xz": Vector2(cp.x, cp.z),
			"phase": cph,
			"flare_mat": fmat,
			"light": flt,
			"smoke_mat": smk_mat,
		})


func _build_octagonal_wall_collider(fac: Dictionary) -> StaticBody3D:
	# Clean 8-sided StaticBody3D collision prism on layer 2 scaled to monumental 850m walls!
	var sb := StaticBody3D.new()
	sb.name = "OctagonalWallCollider_F%d" % int(fac["fac_num"])
	sb.collision_layer = 2
	sb.collision_mask = 0
	var p: Vector3 = fac["pos"] as Vector3
	var yaw_r: float = float(fac["yaw_rad"])
	var ms: float = float(fac["model_scale"])
	var mys: float = float(fac["model_y_scale"])
	var r_ap: float = 46.2 * ms * cos(PI / 8.0)
	var face_w: float = 2.0 * r_ap * tan(PI / 8.0)
	var wall_h: float = 15.2 * mys
	sb.position = Vector3(p.x, LAKE_Y + wall_h * 0.46, p.z)
	sb.rotation.y = yaw_r
	for s in range(8):
		var a_mid: float = float(s) * (TAU / 8.0) + (PI / 8.0)
		var out_n := Vector3(cos(a_mid), 0.0, sin(a_mid))
		var cs := CollisionShape3D.new()
		var bx := BoxShape3D.new()
		bx.size = Vector3(face_w, wall_h, 8.2 * ms)
		cs.shape = bx
		cs.position = out_n * (r_ap - 3.6 * ms)
		cs.rotation.y = atan2(out_n.x, out_n.z)
		sb.add_child(cs)
	return sb


func _build_intake_vent_visual(fac_idx: int, out_n: Vector3, scale_k: float) -> Dictionary:
	# Recessed beveled turbine vent housing with glowing cyan-amber sluice core slats!
	var v_root := HydroIntakeVentTarget.new()
	var frame := MeshInstance3D.new()
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	_add_flanged_ring(st, 0.85 * scale_k, -0.85 * scale_k, 4.2 * scale_k, 4.6 * scale_k, 24)
	_add_flanged_ring(st, 1.15 * scale_k, 0.85 * scale_k, 3.6 * scale_k, 4.2 * scale_k, 24)
	frame.mesh = st.commit()
	frame.rotation_degrees.x = 90.0
	frame.material_override = _gunmetal_mat
	frame.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	v_root.add_child(frame)

	var gmat := ShaderMaterial.new()
	gmat.shader = _beacon_shader
	gmat.set_shader_parameter("beacon_col", Color(0.28, 0.90, 1.0))
	gmat.set_shader_parameter("intensity", 1.35)
	var gq := QuadMesh.new()
	gq.size = Vector2(7.6 * scale_k, 5.4 * scale_k)
	var gmi := MeshInstance3D.new()
	gmi.mesh = gq
	gmi.material_override = gmat
	gmi.position = Vector3(0.0, 0.0, 0.65 * scale_k)
	gmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	v_root.add_child(gmi)

	var omni := OmniLight3D.new()
	omni.light_color = Color(0.32, 0.88, 1.0)
	omni.light_energy = 5.2
	omni.omni_range = 38.0 * scale_k
	omni.light_volumetric_fog_energy = 0.0
	omni.shadow_enabled = false
	omni.position = Vector3(0.0, 0.4 * scale_k, 2.2 * scale_k)
	v_root.add_child(omni)

	v_root.setup_vent(fac_idx, out_n, 110.0, _vfx, gmat, omni)
	v_root.hit_radius = clampf(11.5 * scale_k, 11.5, 24.0)
	return {"node": v_root}


func _spawn_facility_colliders_and_defenses() -> void:
	var is_mob: bool = _is_mobile_mode()
	var ext_scr: Script = ResourceLoader.load(EXT_THEATERS_PATH) as Script if ResourceLoader.exists(EXT_THEATERS_PATH) else null
	var tl_scr: Script = ResourceLoader.load(TURBOLASER_SCR_PATH) as Script if ResourceLoader.exists(TURBOLASER_SCR_PATH) else null

	for fac in _facilities:
		if not bool(fac["is_hero"]):
			continue
		var fidx: int = int(fac["idx"])
		var fnum: int = int(fac["fac_num"])
		var fpos: Vector3 = fac["pos"] as Vector3
		var fext: float = float(fac["ext"])
		var yaw_r: float = float(fac["yaw_rad"])
		var mys: float = float(fac["model_y_scale"])
		var r_parapet: float = float(fac["r_parapet_corner"])
		var par_y: float = float(fac["parapet_y"])
		var deck_y: float = float(fac["inner_deck_y"])
		var r_water_ap: float = float(fac["r_water_corner"]) * cos(PI / 8.0)

		# 1. Clean 8-sided prison wall collider (layer 2)
		_world_props_root.add_child(_build_octagonal_wall_collider(fac))

		# 2. Destructible Rooftop Hydro-Power Generator (ExtendedTheaters.ReactorCoreTarget)
		if ext_scr != null:
			var rct_cls: Variant = ext_scr.get("ReactorCoreTarget")
			if rct_cls != null:
				var reactor: Node3D = rct_cls.new() as Node3D
				reactor.name = "HydroReactor_F%d" % fnum
				# Mount on raised inner landing deck (offset proportionally inside central island!)
				var r_off: float = clampf(fext * 0.092, 22.0, 82.0)
				var r_ang: float = yaw_r + deg_to_rad(135.0 if fidx == 0 else (70.0 if fidx == 1 else 210.0))
				var r_glb_ext: float = clampf(fext * 0.062, 26.0, 56.0)
				reactor.position = Vector3(fpos.x + cos(r_ang) * r_off, deck_y + r_glb_ext * 0.22, fpos.z + sin(r_ang) * r_off)
				_world_props_root.add_child(reactor)
				reactor.call(
					"setup_core",
					"HYDRO REACTOR",
					"empire",
					220.0,
					clampf(r_glb_ext * 0.45, 14.5, 28.0),
					Color(0.28, 0.86, 1.0),
					_vfx,
					false,
					false,
					false,
					REACTOR_GLB,
					r_glb_ext,
					-r_glb_ext * 0.14
				)
				if reactor.has_signal("core_destroyed"):
					reactor.connect("core_destroyed", _on_hydro_reactor_destroyed.bind(fidx))
				fac["reactor"] = reactor

		# 3. 2 Lake-Facing Waterline Hydro-Intake Vent weak-points (hp = 110.0)
		var face_indices: Array = [1, 2] if fidx == 0 else ([0, 1] if fidx == 1 else [2, 3])
		var vent_scale: float = clampf(mys / 2.35, 1.0, 2.2)
		var vent_arr: Array[Node3D] = fac["vents"] as Array[Node3D]
		for f_face_v in face_indices:
			var f_face: int = int(f_face_v)
			var local_ang: float = float(f_face) * (TAU / 8.0) + (PI / 8.0)
			var lx: float = cos(local_ang)
			var lz: float = sin(local_ang)
			var wx: float = lx * cos(yaw_r) + lz * sin(yaw_r)
			var wz: float = -lx * sin(yaw_r) + lz * cos(yaw_r)
			var out_n := Vector3(wx, 0.0, wz).normalized()
			var vd: Dictionary = _build_intake_vent_visual(fidx, out_n, vent_scale)
			var vent: HydroIntakeVentTarget = vd["node"] as HydroIntakeVentTarget
			vent.name = "HydroIntakeVent_F%d_%d" % [fnum, f_face]
			var vpos: Vector3 = Vector3(fpos.x, LAKE_Y + 2.25 * mys, fpos.z) + out_n * (r_water_ap + 2.6 * vent_scale)
			_world_props_root.add_child(vent)
			vent.look_at_from_position(vpos, vpos + out_n * 20.0, Vector3.UP)
			vent.rotate_object_local(Vector3.UP, PI)
			if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("register_target"):
				_vfx.call("register_target", vent)
			vent.vent_destroyed.connect(_on_intake_vent_destroyed)
			vent_arr.append(vent)

		# 4. Parapet AA/Flak Batteries (DSTurbolaserTower: 4 on alternating corners, 2 on mobile!)
		if tl_scr != null:
			var corner_list: Array = [0, 4] if is_mob else [0, 2, 4, 6]
			var turret_h: float = clampf(fext * 0.028, 14.5, 24.0)
			var turret_arr: Array[Node3D] = fac["turrets"] as Array[Node3D]
			for ci_v in corner_list:
				var ci: int = int(ci_v)
				var ca: float = float(ci) * (TAU / 8.0)
				var clx: float = cos(ca)
				var clz: float = sin(ca)
				var cwx: float = clx * cos(yaw_r) + clz * sin(yaw_r)
				var cwz: float = -clx * sin(yaw_r) + clz * cos(yaw_r)
				var tw: Node3D = tl_scr.new() as Node3D
				tw.name = "ParapetAA_F%d_%d" % [fnum, ci]
				tw.position = Vector3(fpos.x + cwx * r_parapet, par_y, fpos.z + cwz * r_parapet)
				_world_props_root.add_child(tw)
				var out_yaw_deg: float = rad_to_deg(atan2(-cwx, -cwz))
				tw.call("setup", _vfx, turret_h, out_yaw_deg, [], false)
				tw.set("hp", 95.0)
				tw.set("max_hp", 95.0)
				tw.set("display_name", "PARAPET AA TURRET")
				tw.set("low_alt_scatter_y", COLD_MIST_ALT_Y)
				tw.set("low_alt_scatter_mult", 1.85)
				tw.set("flak_airburst_enabled", true)
				if tw.has_signal("tower_destroyed"):
					tw.connect("tower_destroyed", _on_parapet_tower_destroyed)
				turret_arr.append(tw)


func _on_parapet_tower_destroyed(_tower_node: Node3D, _by_player: bool) -> void:
	ticket_delta_requested.emit("empire", 3)


func _on_intake_vent_destroyed(vent_node: Node3D, fac_idx: int, outward_normal: Vector3, by_player: bool) -> void:
	# Horizontal steam jet shooting outward across the mirror lake (3 sequential water impacts!)
	var vp: Vector3 = vent_node.global_position
	if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("add_bolt_water_impact"):
		for step_d in [12.0, 26.0, 42.0]:
			var wp := Vector3(vp.x + outward_normal.x * float(step_d), LAKE_Y, vp.z + outward_normal.z * float(step_d))
			_water_fx.call("add_bolt_water_impact", wp, Color(0.84, 0.94, 1.0), 1.35)
	_play_sfx_3d_safe(vp, "explosion_big", -9.0, 1400.0)
	notice_requested.emit("HYDRO INTAKE VENT RUPTURED - FACILITY REACTOR DAMAGED!", Color(0.45, 0.92, 1.0), 3.2)

	# Strip 50% HP (110 dmg) off that facility's rooftop Hydro-Reactor!
	if fac_idx >= 0 and fac_idx < _facilities.size():
		var fac: Dictionary = _facilities[fac_idx]
		var reactor: Node3D = fac.get("reactor", null) as Node3D
		if reactor != null and is_instance_valid(reactor) and bool(reactor.get("alive")):
			if reactor.has_method("apply_hit"):
				reactor.call("apply_hit", 110.0, by_player)


func _on_hydro_reactor_destroyed(_core_name: String, _world_pos: Vector3, fac_idx: int) -> void:
	if fac_idx < 0 or fac_idx >= _facilities.size():
		return
	var fac: Dictionary = _facilities[fac_idx]
	if bool(fac["blackout"]):
		return
	fac["blackout"] = true
	_reactors_destroyed += 1
	var fnum: int = int(fac["fac_num"])
	var fpos: Vector3 = fac["pos"] as Vector3
	var r_out: float = float(fac["r_water_corner"])

	# Lockdown Blackout: kill facility sweeping searchlights + parapet AA turrets!
	for sl_idx in (fac["searchlight_indices"] as Array):
		var si: int = int(sl_idx)
		if si >= 0 and si < _searchlights.size():
			var sl: Dictionary = _searchlights[si]
			sl["enabled"] = false
			var sn: Node3D = sl.get("pivot", null) as Node3D
			if sn != null and is_instance_valid(sn):
				sn.visible = false
	for tw in (fac["turrets"] as Array):
		if tw != null and is_instance_valid(tw) and tw.has_method("set_powered_down"):
			tw.call("set_powered_down", true)

	# 140m pressurized hydro-steam blowout + 6 waterline intake shockwaves around perimeter!
	if _water_fx != null and is_instance_valid(_water_fx):
		if _water_fx.has_method("trigger_aircraft_crash_geyser"):
			_water_fx.call("trigger_aircraft_crash_geyser", Vector3(fpos.x, LAKE_Y, fpos.z), Vector3(0.0, 50.0, 0.0), 2.1)
		if _water_fx.has_method("add_bolt_water_impact"):
			for k in range(6):
				var ang: float = float(k) * (TAU / 6.0)
				var sp_p := Vector3(fpos.x + cos(ang) * (r_out + 12.0), LAKE_Y, fpos.z + sin(ang) * (r_out + 12.0))
				_water_fx.call("add_bolt_water_impact", sp_p, Color(0.80, 0.94, 1.0), 1.55)
	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", Vector3(fpos.x, LAKE_Y + 34.0, fpos.z), 5.2, Color(0.45, 0.90, 1.0), true)
	_play_sfx_3d_safe(Vector3(fpos.x, LAKE_Y + 30.0, fpos.z), "explosion_big", -6.0, 2200.0)

	ticket_delta_requested.emit("empire", 15)
	notice_requested.emit("FACILITY %d LOCKDOWN BLACKOUT - GR-75 BREAKOUT SURGE LAUNCHED!" % fnum, Color(0.42, 0.96, 1.0), 4.4)
	_spawn_rescue_transport(true, fac_idx)


func _build_clamp_pylon(slot_idx: int, slot_pos: Vector3) -> Dictionary:
	var pylon_root := Node3D.new()
	pylon_root.name = "VentralClampYoke_%d" % slot_idx
	pylon_root.position = Vector3(slot_pos.x, -7.8, slot_pos.z)

	# Beveled multi-layered hydraulic gantry yoke + 24-seg collared docking ring (ZERO plain boxes!)
	var yoke := MeshInstance3D.new()
	yoke.mesh = _yoke_mesh
	yoke.material_override = _gunmetal_mat
	yoke.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	pylon_root.add_child(yoke)

	# Glowing amber/cyan ventral clamp release beacon (twin crossed quads for 360-deg visibility)
	var bmat := ShaderMaterial.new()
	bmat.shader = _beacon_shader
	bmat.set_shader_parameter("beacon_col", Color(1.0, 0.64, 0.16))
	bmat.set_shader_parameter("intensity", 0.55)
	var bq := QuadMesh.new()
	bq.size = Vector2(2.8, 2.8)
	for ry in [0.0, 90.0]:
		var bq_mi := MeshInstance3D.new()
		bq_mi.mesh = bq
		bq_mi.material_override = bmat
		bq_mi.position = Vector3(0.0, -2.25, 0.0)
		bq_mi.rotation_degrees.y = float(ry)
		bq_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		pylon_root.add_child(bq_mi)

	return {"root": pylon_root, "beacon_mat": bmat}


func _attach_gozanti_thruster_glows(hull_root: Node3D) -> void:
	var nozzle_specs: Array = [
		[Vector3(0.0, 0.1, 36.35), 3.6],
		[Vector3(-6.9, -0.45, 36.15), 3.2],
		[Vector3(6.9, -0.45, 36.15), 3.2],
	]
	var gmat := ShaderMaterial.new()
	gmat.shader = _tie_ion_shader
	gmat.set_shader_parameter("ion_col", Color(0.34, 0.82, 1.0))
	gmat.set_shader_parameter("gain", 3.4)
	for ns in nozzle_specs:
		var qm := QuadMesh.new()
		var d_sz: float = float(ns[1])
		qm.size = Vector2(d_sz, d_sz)
		var disc := MeshInstance3D.new()
		disc.mesh = qm
		disc.material_override = gmat
		disc.position = ns[0] as Vector3
		disc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		hull_root.add_child(disc)


func _instantiate_ship_visual(ship_id: String, glb_path: String, extent: float, with_ion: bool) -> Node3D:
	var sc: Node = _get_root_autoload("ShipCatalog")
	var ship_n: Node3D = null
	if sc != null and sc.has_method("instantiate_glb") and ResourceLoader.exists(glb_path):
		var spec: Dictionary = {}
		if sc.has_method("get_ship"):
			var sp_v: Variant = sc.call("get_ship", ship_id)
			if sp_v is Dictionary:
				spec = sp_v as Dictionary
		ship_n = sc.call("instantiate_glb", glb_path, extent, 180.0, with_ion, spec, true) as Node3D
	if ship_n == null:
		ship_n = Node3D.new()
	var cfx: Node = _get_root_autoload("CinemaFX")
	if cfx != null and cfx.has_method("_disable_shadow_recursive"):
		cfx.call("_disable_shadow_recursive", ship_n)
	return ship_n


func _instantiate_tie_visual(with_ion: bool, is_interceptor: bool = false) -> Node3D:
	if is_interceptor and ResourceLoader.exists(TIE_INT_GLB):
		return _instantiate_ship_visual("tie_interceptor", TIE_INT_GLB, TIE_INT_EXTENT, with_ion)
	return _instantiate_ship_visual("tie_fighter", TIE_GLB, TIE_EXTENT, with_ion)


func _attach_tie_ion_glow(tie_root: Node3D) -> Node3D:
	var holder := Node3D.new()
	holder.name = "TieDropIonEngines"
	var imat := ShaderMaterial.new()
	imat.shader = _tie_ion_shader
	imat.set_shader_parameter("ion_col", Color(0.28, 1.0, 0.56))
	imat.set_shader_parameter("gain", 4.6)
	var qm := QuadMesh.new()
	qm.size = Vector2(1.45, 1.45)
	for sx in [-0.42, 0.42]:
		var disc := MeshInstance3D.new()
		disc.mesh = qm
		disc.material_override = imat
		disc.position = Vector3(sx, 0.04, 1.52)
		disc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(disc)
		var cone := MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = 0.36
		cm.bottom_radius = 0.04
		cm.height = 5.2
		cm.radial_segments = 16
		cone.mesh = cm
		cone.material_override = imat
		cone.rotation_degrees.x = 90.0
		cone.position = Vector3(sx, 0.04, 4.1)
		cone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(cone)
	tie_root.add_child(holder)
	return holder


func _spawn_gozanti_cruisers() -> void:
	var sc: Node = _get_root_autoload("ShipCatalog")
	var cfx: Node = _get_root_autoload("CinemaFX")
	# Derive patrol radii & altitudes dynamically from Facility 5 & 3 so Gozantis orbit cleanly outside colossal 850m walls!
	var f0_p: Vector3 = (_facilities[0]["pos"] as Vector3) if _facilities.size() > 0 else Vector3(-40.0, LAKE_Y, -580.0)
	var f0_r: float = float(_facilities[0]["r_outer_top"]) if _facilities.size() > 0 else 435.0
	var f0_py: float = float(_facilities[0]["parapet_y"]) if _facilities.size() > 0 else (LAKE_Y + 78.0)
	var f1_p: Vector3 = (_facilities[1]["pos"] as Vector3) if _facilities.size() > 1 else Vector3(-1950.0, LAKE_Y, -1850.0)
	var f1_r: float = float(_facilities[1]["r_outer_top"]) if _facilities.size() > 1 else 410.0
	var f1_py: float = float(_facilities[1]["parapet_y"]) if _facilities.size() > 1 else (LAKE_Y + 74.0)
	var specs: Array[Dictionary] = [
		{
			"name": "Imperial Gozanti-1 (Overwatch)",
			"center": Vector3(f0_p.x + 25.0, f0_py + 76.0, f0_p.z),
			"rx": maxf(245.0, f0_r + 145.0),
			"rz": maxf(185.0, f0_r + 105.0),
			"alt_amp": 12.0,
			"phase": 0.92,
			"ang_spd": 0.085,
			"drop_cd": 10.5,
		},
		{
			"name": "Imperial Gozanti-2 (Sector West)",
			"center": Vector3(lerpf(f0_p.x, f1_p.x, 0.55), f1_py + 88.0, lerpf(f0_p.z, f1_p.z, 0.55)),
			"rx": maxf(300.0, f1_r + 220.0),
			"rz": maxf(225.0, f1_r + 165.0),
			"alt_amp": 14.0,
			"phase": 3.85,
			"ang_spd": -0.075,
			"drop_cd": 14.5,
		},
	]
	for idx in range(specs.size()):
		var sp: Dictionary = specs[idx]
		var target := GozantiTarget.new()
		target.name = "NarkinaGozanti_%d" % (idx + 1)
		target.setup_target(str(sp["name"]), 680.0, _vfx)
		_surface_root.add_child(target)

		if sc != null and sc.has_method("instantiate_glb") and ResourceLoader.exists(GOZANTI_GLB):
			var hull: Node3D = sc.call("instantiate_glb", GOZANTI_GLB, GOZANTI_EXTENT, 180.0, false) as Node3D
			hull.name = "GozantiHull"
			if cfx != null and cfx.has_method("_disable_shadow_recursive"):
				cfx.call("_disable_shadow_recursive", hull)
			target.add_child(hull)
			_attach_gozanti_thruster_glows(hull)

		var rlight := OmniLight3D.new()
		rlight.name = "ClampReleaseLight"
		rlight.light_color = Color(1.0, 0.72, 0.26)
		rlight.light_energy = 0.0
		rlight.omni_range = 42.0
		rlight.shadow_enabled = false
		rlight.position = Vector3(0.0, -10.5, 0.0)
		target.add_child(rlight)

		var clamps: Array[Dictionary] = []
		var clamped_ties: Array[Node3D] = []
		for si in range(CLAMP_SLOTS.size()):
			var slot_p: Vector3 = CLAMP_SLOTS[si]
			var py: Dictionary = _build_clamp_pylon(si, slot_p)
			target.add_child(py["root"] as Node3D)
			clamps.append(py)
			var tie_m: Node3D = _instantiate_tie_visual(false, false)
			tie_m.name = "ClampedTIE_%d" % si
			tie_m.position = slot_p
			target.add_child(tie_m)
			clamped_ties.append(tie_m)

		if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("register_target"):
			_vfx.call("register_target", target)

		var entry: Dictionary = {
			"idx": idx,
			"root": target,
			"center": sp["center"] as Vector3,
			"rx": float(sp["rx"]),
			"rz": float(sp["rz"]),
			"alt_amp": float(sp["alt_amp"]),
			"phase": float(sp["phase"]),
			"ang_spd": float(sp["ang_spd"]),
			"clamps": clamps,
			"clamped_ties": clamped_ties,
			"slot_occupied": [true, true, true, true],
			"release_light": rlight,
			"drop_cd": float(sp["drop_cd"]),
			"pre_flash_t": 0.0,
			"pending_pair": [] as Array[int],
			"turret_cd": 2.4 + float(idx) * 1.4,
			"rearm_cd": 0.0,
			"chain_triggered": false,
			"drop_interceptors": false,
			"crashing": false,
			"crashed": false,
			"crash_t": 0.0,
			"crash_vel": Vector3.ZERO,
			"crash_splashed": false,
			"crash_exp_cd": 0.0,
			"vel": Vector3.FORWARD * 34.0,
		}
		target.cruiser_destroyed.connect(_on_gozanti_destroyed.bind(idx))
		target.rack_chain_detonation.connect(_on_gozanti_rack_chain_detonation.bind(idx))
		_gozanti_units.append(entry)
		_position_gozanti_on_orbit(entry, 0.0)


func _setup_imperial_searchlights() -> void:
	# 6 softer eerie foggy volumetric searchlights (4 on Hero Facilities 5/3/7 + 2 under Gozantis!)
	var sl_col := Color(0.76, 0.88, 1.0)
	var f0_ext: float = float(_facilities[0]["ext"]) if _facilities.size() > 0 else 850.0
	var sl_len_fac: float = clampf(f0_ext * 0.62, 240.0, 520.0)
	var sl_rad_fac: float = clampf(f0_ext * 0.056, 24.0, 48.0)
	var mount_specs: Array = [
		{"kind": "facility", "fac_idx": 0, "corner": 1, "base_yaw": 125.0, "sweep_amp": 38.0, "sweep_spd": 0.34, "pitch_deg": -22.0, "len": sl_len_fac, "rad": sl_rad_fac, "phase": 0.3},
		{"kind": "facility", "fac_idx": 0, "corner": 5, "base_yaw": -48.0, "sweep_amp": 34.0, "sweep_spd": 0.29, "pitch_deg": -21.0, "len": sl_len_fac, "rad": sl_rad_fac, "phase": 2.1},
		{"kind": "facility", "fac_idx": 1, "corner": 2, "base_yaw": 148.0, "sweep_amp": 42.0, "sweep_spd": 0.31, "pitch_deg": -22.0, "len": sl_len_fac * 0.95, "rad": sl_rad_fac * 0.95, "phase": 1.2},
		{"kind": "facility", "fac_idx": 2, "corner": 3, "base_yaw": -138.0, "sweep_amp": 40.0, "sweep_spd": 0.36, "pitch_deg": -22.0, "len": sl_len_fac * 0.95, "rad": sl_rad_fac * 0.95, "phase": 3.7},
		{"kind": "gozanti", "goz_idx": 0, "base_yaw": 0.0, "sweep_amp": 28.0, "sweep_spd": 0.48, "pitch_deg": -46.0, "len": 290.0, "rad": 32.0, "phase": 0.8},
		{"kind": "gozanti", "goz_idx": 1, "base_yaw": 0.0, "sweep_amp": 30.0, "sweep_spd": 0.44, "pitch_deg": -48.0, "len": 295.0, "rad": 32.0, "phase": 2.6},
	]
	for si in range(mount_specs.size()):
		var ms: Dictionary = mount_specs[si]
		var piv := Node3D.new()
		piv.name = "ImperialSearchlight_%d" % si
		var smat := ShaderMaterial.new()
		smat.shader = _searchlight_shader
		smat.set_shader_parameter("beam_col", sl_col)
		smat.set_shader_parameter("intensity", 0.34)
		smat.set_shader_parameter("u_time", 0.0)
		smat.set_shader_parameter("u_seed", float(si) * 2.17)

		var cone := MeshInstance3D.new()
		cone.mesh = _searchlight_cone_mesh
		cone.material_override = smat
		cone.scale = Vector3(float(ms["rad"]), float(ms["rad"]), float(ms["len"]))
		cone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cone.extra_cull_margin = 620.0
		piv.add_child(cone)

		# Subtle lamp-head glint (never oversized white spheres on parapet!)
		var lmat := ShaderMaterial.new()
		lmat.shader = _beacon_shader
		lmat.set_shader_parameter("beacon_col", Color(0.84, 0.92, 1.0))
		lmat.set_shader_parameter("intensity", 0.92)
		var lq := QuadMesh.new()
		lq.size = Vector2(3.8, 3.8)
		for ry in [0.0, 90.0]:
			var lm := MeshInstance3D.new()
			lm.mesh = lq
			lm.material_override = lmat
			lm.rotation_degrees.y = float(ry)
			lm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			piv.add_child(lm)

		var parent_n: Node3D = _world_props_root
		var kind: String = str(ms["kind"])
		if kind == "facility":
			var fidx: int = int(ms["fac_idx"])
			if fidx < _facilities.size():
				var fac: Dictionary = _facilities[fidx]
				var fpos: Vector3 = fac["pos"] as Vector3
				var yaw_r: float = float(fac["yaw_rad"])
				var r_par: float = float(fac["r_parapet_corner"])
				var ca: float = float(int(ms["corner"])) * (TAU / 8.0)
				var clx: float = cos(ca)
				var clz: float = sin(ca)
				var cwx: float = clx * cos(yaw_r) + clz * sin(yaw_r)
				var cwz: float = -clx * sin(yaw_r) + clz * cos(yaw_r)
				piv.position = Vector3(fpos.x + cwx * r_par, float(fac["parapet_y"]) + 4.5, fpos.z + cwz * r_par)
				(fac["searchlight_indices"] as Array).append(si)
		else:
			var gidx: int = int(ms["goz_idx"])
			if gidx < _gozanti_units.size():
				var gn: Node3D = _gozanti_units[gidx].get("root", null) as Node3D
				if gn != null and is_instance_valid(gn):
					parent_n = gn
					piv.position = Vector3(0.0, -6.2, -24.0)
		parent_n.add_child(piv)
		_searchlights.append({
			"pivot": piv,
			"mat": smat,
			"kind": kind,
			"fac_idx": int(ms.get("fac_idx", -1)),
			"goz_idx": int(ms.get("goz_idx", -1)),
			"base_yaw": float(ms["base_yaw"]),
			"sweep_amp": float(ms["sweep_amp"]),
			"sweep_spd": float(ms["sweep_spd"]),
			"pitch_deg": float(ms["pitch_deg"]),
			"rad": float(ms["rad"]),
			"phase": float(ms["phase"]),
			"col": sl_col,
			"enabled": true,
		})


func _update_searchlights_and_pools() -> void:
	var pools: Array[Vector4] = []
	var cols: Array[Vector4] = []
	for sl in _searchlights:
		var piv: Node3D = sl["pivot"] as Node3D
		if piv == null or not is_instance_valid(piv):
			continue
		var en: bool = bool(sl["enabled"])
		if str(sl["kind"]) == "gozanti":
			var gidx: int = int(sl["goz_idx"])
			if gidx >= 0 and gidx < _gozanti_units.size():
				var gu: Dictionary = _gozanti_units[gidx]
				if bool(gu["crashing"]) or bool(gu["crashed"]):
					en = false
		piv.visible = en
		if not en:
			continue
		var smat: ShaderMaterial = sl["mat"] as ShaderMaterial
		if smat != null:
			smat.set_shader_parameter("u_time", _sim_t)
		var ph: float = float(sl["phase"]) + _sim_t * float(sl["sweep_spd"])
		var yaw_d: float = float(sl["base_yaw"]) + sin(ph) * float(sl["sweep_amp"])
		var pit_d: float = float(sl["pitch_deg"]) + cos(ph * 0.7) * 4.5
		piv.rotation_degrees = Vector3(pit_d, yaw_d, 0.0)

		# Ray-plane intersection with mirror lake (y = LAKE_Y) -> paint gliding rippled oval pool!
		var orig: Vector3 = piv.global_position
		var bdir: Vector3 = (-piv.global_transform.basis.z).normalized()
		if bdir.y < -0.08 and orig.y > LAKE_Y + 2.0 and pools.size() < 6:
			var t_hit: float = (LAKE_Y - orig.y) / bdir.y
			if t_hit > 12.0 and t_hit < 820.0:
				var hit_p: Vector3 = orig + bdir * t_hit
				var r_pool: float = clampf(float(sl["rad"]) * (t_hit / 220.0) * 1.18, 18.0, 68.0)
				var inten: float = clampf(1.0 - (t_hit / 820.0) * 0.52, 0.28, 0.72) * 0.65
				var az_rad: float = atan2(bdir.z, bdir.x)
				var sc: Color = sl["col"] as Color
				pools.append(Vector4(hit_p.x, hit_p.z, r_pool, inten))
				cols.append(Vector4(sc.r, sc.g, sc.b, az_rad))

	# Also add warm tungsten lake pool from active low-flying/boarding rescue transport if slot free!
	for tr in _rescue_transports:
		if pools.size() >= 6:
			break
		if tr == null or not is_instance_valid(tr) or not tr.alive:
			continue
		if tr.global_position.y < LAKE_Y + 95.0 and tr.global_position.y > LAKE_Y + 4.0:
			var tfwd: Vector3 = (-tr.global_transform.basis.z).normalized()
			var t_az: float = atan2(tfwd.z, tfwd.x)
			pools.append(Vector4(tr.global_position.x, tr.global_position.z, 26.0, 0.72))
			cols.append(Vector4(1.0, 0.78, 0.44, t_az))

	if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("set_searchlight_pools"):
		_water_fx.call("set_searchlight_pools", pools, cols)


func _queue_clamp_chain_detonation(gu: Dictionary, by_player: bool) -> void:
	if bool(gu["chain_triggered"]):
		return
	var occ: Array = gu["slot_occupied"] as Array
	var occupied_slots: Array[int] = []
	for si in range(occ.size()):
		if bool(occ[si]):
			occupied_slots.append(si)
	if occupied_slots.is_empty():
		return
	gu["chain_triggered"] = true
	var root_n: GozantiTarget = gu["root"] as GozantiTarget
	var killed_cnt: int = occupied_slots.size()
	for k in range(killed_cnt):
		_pending_clamp_blasts.append({
			"gu": gu,
			"slot_i": occupied_slots[k],
			"delay": float(k) * 0.14,
			"by_player": by_player,
		})
	ticket_delta_requested.emit("empire", 10 + killed_cnt * 4)
	notice_requested.emit(
		"CLAMP-KILL CHAIN DETONATION! %d CLAMPED TIES VAPORIZED!" % killed_cnt,
		Color(1.0, 0.72, 0.22),
		3.8
	)
	if root_n != null and is_instance_valid(root_n):
		_play_sfx_3d_safe(root_n.global_position, "explosion_big", -7.0, 1800.0)


func _update_pending_clamp_blasts(dt: float) -> void:
	for i in range(_pending_clamp_blasts.size() - 1, -1, -1):
		var cb: Dictionary = _pending_clamp_blasts[i]
		var rem: float = float(cb["delay"]) - dt
		cb["delay"] = rem
		if rem > 0.0:
			continue
		var gu: Dictionary = cb["gu"] as Dictionary
		var slot_i: int = int(cb["slot_i"])
		var by_player: bool = bool(cb["by_player"])
		var root_n: Node3D = gu.get("root", null) as Node3D
		if root_n != null and is_instance_valid(root_n):
			var occ: Array = gu["slot_occupied"] as Array
			var clamped: Array = gu["clamped_ties"] as Array
			if slot_i >= 0 and slot_i < occ.size():
				occ[slot_i] = false
				var cm: Node3D = clamped[slot_i] as Node3D
				if cm != null and is_instance_valid(cm):
					cm.visible = false
				var blast_p: Vector3 = root_n.global_transform * CLAMP_SLOTS[slot_i]
				if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
					_vfx.call("spawn_explosion", blast_p, 2.2, Color(1.0, 0.62, 0.18), by_player)
				# Launch burning TIE wreck downward into the mirror lake -> towering crash geyser!
				var side_s: float = -1.0 if (slot_i % 2 == 0) else 1.0
				var gvel: Vector3 = gu.get("vel", Vector3.FORWARD * 35.0) as Vector3
				var launch_v: Vector3 = gvel * 0.7 + root_n.global_transform.basis.x * (side_s * 18.0) + Vector3(0.0, -32.0, 0.0)
				if _crash_fx != null and is_instance_valid(_crash_fx) and _crash_fx.has_method("spawn_crash"):
					var wxf := Transform3D(root_n.global_transform.basis, blast_p)
					_crash_fx.call("spawn_crash", "tie_fighter", wxf, launch_v, _vfx, false, LAKE_Y, true, 4.5)
				elif _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("trigger_aircraft_crash_geyser"):
					_water_fx.call("trigger_aircraft_crash_geyser", Vector3(blast_p.x, LAKE_Y, blast_p.z), launch_v, 1.0)
				_play_sfx_3d_safe(blast_p, "exp_fighter", -8.0, 1400.0)
		_pending_clamp_blasts.remove_at(i)


func _on_gozanti_rack_chain_detonation(_target_node: Node3D, by_player: bool, unit_idx: int) -> void:
	if unit_idx < 0 or unit_idx >= _gozanti_units.size():
		return
	_queue_clamp_chain_detonation(_gozanti_units[unit_idx], by_player)


func _on_gozanti_destroyed(target_node: Node3D, by_player: bool, unit_idx: int) -> void:
	if unit_idx < 0 or unit_idx >= _gozanti_units.size():
		return
	var gu: Dictionary = _gozanti_units[unit_idx]
	if bool(gu["crashing"]) or bool(gu["crashed"]):
		return
	_queue_clamp_chain_detonation(gu, by_player)
	gu["crashing"] = true
	gu["crash_t"] = 0.0
	gu["crash_splashed"] = false
	gu["crash_exp_cd"] = 0.0
	var fwd: Vector3 = (-target_node.global_transform.basis.z).normalized()
	gu["crash_vel"] = fwd * 44.0 + Vector3(0.0, -14.0, 0.0)
	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", target_node.global_position, 2.8, Color(1.0, 0.56, 0.16), true)
	_play_sfx_safe("explosion_big", -10.0)


func _position_gozanti_on_orbit(gu: Dictionary, dt: float) -> void:
	var root_n: Node3D = gu["root"] as Node3D
	if root_n == null or not is_instance_valid(root_n):
		return
	var ph: float = float(gu["phase"]) + dt * float(gu["ang_spd"])
	gu["phase"] = ph
	var c: Vector3 = gu["center"] as Vector3
	var rx: float = float(gu["rx"])
	var rz: float = float(gu["rz"])
	var amp: float = float(gu["alt_amp"])
	var spd: float = float(gu["ang_spd"])

	var px: float = c.x + cos(ph) * rx
	var pz: float = c.z + sin(ph) * rz
	var py: float = c.y + sin(ph * 1.5) * amp
	var vx: float = -sin(ph) * rx * spd
	var vz: float = cos(ph) * rz * spd
	var vy: float = cos(ph * 1.5) * amp * 1.5 * spd
	var vel := Vector3(vx, vy, vz)
	gu["vel"] = vel
	root_n.global_position = Vector3(px, py, pz)
	var fwd_h := Vector3(vx, 0.0, vz)
	if fwd_h.length_squared() > 0.01:
		var fwd_n: Vector3 = fwd_h.normalized()
		root_n.look_at(root_n.global_position + fwd_n * 60.0, Vector3.UP)
		var bank_sign: float = -1.0 if spd >= 0.0 else 1.0
		root_n.rotate_object_local(Vector3.FORWARD, bank_sign * 0.14)


func _select_next_drop_pair(gu: Dictionary) -> Array[int]:
	var occ: Array = gu["slot_occupied"] as Array
	if bool(occ[0]) or bool(occ[1]):
		var out_f: Array[int] = []
		if bool(occ[0]):
			out_f.append(0)
		if bool(occ[1]):
			out_f.append(1)
		return out_f
	if bool(occ[2]) or bool(occ[3]):
		var out_r: Array[int] = []
		if bool(occ[2]):
			out_r.append(2)
		if bool(occ[3]):
			out_r.append(3)
		return out_r
	return []


func _detach_tie_pair(gu: Dictionary, pair: Array[int], initial_age: float = 0.0) -> void:
	var root_n: Node3D = gu["root"] as Node3D
	if root_n == null or not is_instance_valid(root_n):
		return
	var occ: Array = gu["slot_occupied"] as Array
	var clamped: Array = gu["clamped_ties"] as Array
	var clamps: Array = gu["clamps"] as Array
	var goz_vel: Vector3 = gu["vel"] as Vector3
	var goz_fwd: Vector3 = (-root_n.global_transform.basis.z).normalized()
	var goz_right: Vector3 = root_n.global_transform.basis.x.normalized()
	var is_int: bool = bool(gu.get("drop_interceptors", false))

	for slot_i in pair:
		if slot_i < 0 or slot_i >= occ.size() or not bool(occ[slot_i]):
			continue
		occ[slot_i] = false
		var clamped_m: Node3D = clamped[slot_i] as Node3D
		if clamped_m != null and is_instance_valid(clamped_m):
			clamped_m.visible = false
		var cmat: ShaderMaterial = (clamps[slot_i] as Dictionary)["beacon_mat"] as ShaderMaterial
		if cmat != null:
			cmat.set_shader_parameter("beacon_col", Color(0.28, 0.92, 1.0))
			cmat.set_shader_parameter("intensity", 2.2)

		var start_pos: Vector3 = root_n.global_transform * CLAMP_SLOTS[slot_i]
		var side_sign: float = -1.0 if (slot_i % 2 == 0) else 1.0
		var drop_tie: Node3D = _instantiate_tie_visual(false, is_int)
		drop_tie.name = "DroppedTIE_%d_%d" % [int(gu["idx"]), _total_drops]
		var ion_node: Node3D = _attach_tie_ion_glow(drop_tie)
		ion_node.visible = (initial_age >= 0.30)
		_surface_root.add_child(drop_tie)
		drop_tie.global_position = start_pos
		drop_tie.look_at(start_pos + goz_fwd * 40.0, Vector3.UP)

		var rec: Dictionary = {
			"node": drop_tie,
			"ion": ion_node,
			"age": 0.0,
			"start_pos": start_pos,
			"fwd": goz_fwd,
			"right": goz_right,
			"vel": goz_vel + goz_right * (side_sign * 5.5) + Vector3(0.0, -7.5, 0.0),
			"side": side_sign,
			"fired_salvo": false,
			"handed_off": false,
			"wake_cd": 0.0,
			"laser_cd": 0.65 + (0.18 if side_sign > 0.0 else 0.0),
			"orbit_angle": 0.0,
		}
		_dropping_ties.append(rec)
		_total_drops += 1
		if initial_age > 0.001:
			var step_n: int = maxi(1, int(ceil(initial_age / 0.05)))
			var sub_dt: float = initial_age / float(step_n)
			for _si in range(step_n):
				_advance_dropping_tie(rec, sub_dt, true)

	_play_sfx_3d_safe(root_n.global_position, "missile_lock", -13.0, 1400.0)


func _advance_dropping_tie(rec: Dictionary, dt: float, is_preview_step: bool = false) -> bool:
	var tn: Node3D = rec["node"] as Node3D
	if tn == null or not is_instance_valid(tn):
		return false
	var age: float = float(rec["age"]) + dt
	rec["age"] = age
	var ion_n: Node3D = rec["ion"] as Node3D
	var side: float = float(rec["side"])
	var fwd: Vector3 = rec["fwd"] as Vector3
	var right: Vector3 = rec["right"] as Vector3
	var vel: Vector3 = rec["vel"] as Vector3
	var pos: Vector3 = tn.global_position

	if age < 1.40:
		if ion_n != null and is_instance_valid(ion_n):
			ion_n.visible = (age >= 0.30)
		var g_pull: float = 28.0 if age < 0.78 else 16.0
		vel.y -= g_pull * dt
		if age >= 0.30:
			vel += fwd * (68.0 * dt) + right * (side * 16.0 * dt)
		pos += vel * dt
		if pos.y < LAKE_Y + 13.5:
			pos.y = LAKE_Y + 13.5
			vel.y = maxf(vel.y, 12.0)
	elif age < 3.50:
		if ion_n != null and is_instance_valid(ion_n):
			ion_n.visible = true
		var target_y: float = LAKE_Y + 14.0 + (2.0 if side > 0.0 else 0.0)
		var y_err: float = target_y - pos.y
		vel.y = lerpf(vel.y, clampf(y_err * 3.4, -18.0, 26.0), clampf(dt * 4.8, 0.0, 1.0))
		var pull_dir: Vector3 = (fwd + right * (side * 0.34)).normalized()
		var target_hvel: Vector3 = Vector3(pull_dir.x, 0.0, pull_dir.z).normalized() * 116.0
		vel.x = lerpf(vel.x, target_hvel.x, clampf(dt * 3.4, 0.0, 1.0))
		vel.z = lerpf(vel.z, target_hvel.z, clampf(dt * 3.4, 0.0, 1.0))
		pos += vel * dt
		if pos.y < LAKE_Y + 12.0:
			pos.y = LAKE_Y + 12.0
			vel.y = maxf(vel.y, 4.0)
	else:
		if not bool(rec["handed_off"]) and not is_preview_step:
			rec["handed_off"] = true
			if _on_tie_drop_cb.is_valid():
				var handoff_fwd: Vector3 = vel.normalized() if vel.length_squared() > 1.0 else fwd
				_on_tie_drop_cb.call(pos, handoff_fwd)
				tn.queue_free()
				return false
		var ang: float = float(rec["orbit_angle"]) + dt * (0.42 * side)
		rec["orbit_angle"] = ang
		var desired_dir := Vector3(cos(ang), 0.0, sin(ang)).normalized()
		vel.x = lerpf(vel.x, desired_dir.x * 112.0, clampf(dt * 2.4, 0.0, 1.0))
		vel.z = lerpf(vel.z, desired_dir.z * 112.0, clampf(dt * 2.4, 0.0, 1.0))
		var cruise_y: float = LAKE_Y + 24.0 + sin(age * 1.4) * 10.0
		vel.y = lerpf(vel.y, (cruise_y - pos.y) * 1.6, clampf(dt * 3.0, 0.0, 1.0))
		pos += vel * dt
		if age > 28.0:
			tn.queue_free()
			return false

	rec["vel"] = vel
	tn.global_position = pos
	if vel.length_squared() > 1.0:
		var look_d: Vector3 = vel.normalized()
		tn.look_at(pos + look_d * 40.0, Vector3.UP)
		var bank_a: float = clampf(-side * 0.42 * sin(clampf((age - 0.8) / 2.2, 0.0, 1.0) * PI), -0.55, 0.55)
		tn.rotate_object_local(Vector3.FORWARD, bank_a)

	if not is_preview_step and not bool(rec["fired_salvo"]) and age >= 0.72 and _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("fire_bolt"):
		rec["fired_salvo"] = true
		var aim_d: Vector3 = (vel.normalized() + Vector3(0.0, -0.22, 0.0)).normalized()
		var r_ax: Vector3 = tn.global_transform.basis.x.normalized()
		for sx in [-0.65, 0.65]:
			_vfx.call("fire_bolt", pos + r_ax * sx + aim_d * 4.5, aim_d, 440.0, Color(0.24, 1.0, 0.30), 1.05, 0.88, "empire", 10.0, false)

	var alt: float = pos.y - LAKE_Y
	var wcd: float = float(rec["wake_cd"]) - dt
	if alt <= OVERHEAD_WAKE_ALT and wcd <= 0.0:
		wcd = 0.065 if is_preview_step else 0.08
		_emit_ship_water_wake(pos, vel, alt, 1.12, true)
	rec["wake_cd"] = wcd
	return true


func _update_gozanti_units(dt: float, player: Node3D, rescue_ships: Array) -> void:
	for gu in _gozanti_units:
		var root_n: GozantiTarget = gu["root"] as GozantiTarget
		if root_n == null or not is_instance_valid(root_n):
			continue
		if bool(gu["crashed"]):
			continue
		if bool(gu["crashing"]):
			_update_crashing_gozanti(gu, dt)
			continue

		_position_gozanti_on_orbit(gu, dt)

		var tcd: float = float(gu["turret_cd"]) - dt
		if tcd <= 0.0 and not _preview_mode:
			tcd = _rng.randf_range(2.8, 4.4)
			_fire_gozanti_dorsal_burst(root_n, player, rescue_ships)
		gu["turret_cd"] = tcd

		# Expanded 1.85s amber -> cyan clamp release window with 2.5x ventral rack crit vulnerability!
		var pending: Array = gu["pending_pair"] as Array
		var rlight: OmniLight3D = gu["release_light"] as OmniLight3D
		var clamps: Array = gu["clamps"] as Array
		if not pending.is_empty():
			root_n.release_window_active = true
			var pf: float = float(gu["pre_flash_t"]) + dt
			gu["pre_flash_t"] = pf
			var pulse: float = 0.5 + 0.5 * sin(pf * 24.0)
			var is_cyan: bool = (pf > 1.15)
			var bcol: Color = Color(0.28, 0.94, 1.0) if is_cyan else Color(1.0, 0.68, 0.16)
			for slot_i in pending:
				var cmat: ShaderMaterial = (clamps[int(slot_i)] as Dictionary)["beacon_mat"] as ShaderMaterial
				if cmat != null:
					cmat.set_shader_parameter("beacon_col", bcol)
					cmat.set_shader_parameter("intensity", 1.45 + pulse * 1.75)
			if rlight != null and is_instance_valid(rlight):
				rlight.light_color = bcol
				rlight.light_energy = 2.8 + pulse * 3.6
			if pf >= 1.85:
				root_n.release_window_active = false
				var pair_copy: Array[int] = []
				for pi in pending:
					pair_copy.append(int(pi))
				pending.clear()
				gu["pre_flash_t"] = 0.0
				_detach_tie_pair(gu, pair_copy, 0.0)
				gu["drop_cd"] = _rng.randf_range(10.0, 15.0)
		else:
			root_n.release_window_active = false
			if rlight != null and is_instance_valid(rlight):
				rlight.light_energy = maxf(0.0, rlight.light_energy - dt * 5.0)
			var occ: Array = gu["slot_occupied"] as Array
			for si in range(clamps.size()):
				var cmat2: ShaderMaterial = (clamps[si] as Dictionary)["beacon_mat"] as ShaderMaterial
				if cmat2 != null:
					if bool(occ[si]):
						cmat2.set_shader_parameter("beacon_col", Color(1.0, 0.62, 0.16))
						cmat2.set_shader_parameter("intensity", 0.55)
					else:
						cmat2.set_shader_parameter("intensity", 0.12)

			var dcd: float = float(gu["drop_cd"]) - dt
			if dcd <= 0.0:
				var next_pair: Array[int] = _select_next_drop_pair(gu)
				if not next_pair.is_empty():
					gu["pending_pair"] = next_pair
					gu["pre_flash_t"] = 0.0
					# Metallic 3D clamp-unlock audio cue alerting attentive pilots to shoot the belly rack!
					_play_sfx_3d_safe(root_n.global_position, "ui_switch", -8.0, 1200.0)
				else:
					var rcd: float = float(gu["rearm_cd"]) + dt
					gu["rearm_cd"] = rcd
					if rcd >= 26.0:
						_rearm_gozanti(gu, bool(gu.get("drop_interceptors", false)))
			else:
				gu["drop_cd"] = dcd


func _rearm_gozanti(gu: Dictionary, with_interceptors: bool = false) -> void:
	gu["rearm_cd"] = 0.0
	gu["drop_cd"] = _rng.randf_range(4.5, 8.0) if with_interceptors else _rng.randf_range(10.0, 14.0)
	gu["chain_triggered"] = false
	gu["drop_interceptors"] = with_interceptors
	var root_n: GozantiTarget = gu.get("root", null) as GozantiTarget
	if root_n != null and is_instance_valid(root_n):
		root_n.rack_crit_dmg = 0.0
		root_n.rack_detonated = false
	var occ: Array = gu["slot_occupied"] as Array
	var clamped_arr: Array = gu["clamped_ties"] as Array
	for ri in range(4):
		occ[ri] = true
		var cm: Node3D = clamped_arr[ri] as Node3D
		if cm != null and is_instance_valid(cm):
			cm.visible = true


func _fire_gozanti_dorsal_burst(root_n: Node3D, player: Node3D, rescue_ships: Array) -> void:
	if _vfx == null or not is_instance_valid(_vfx) or not _vfx.has_method("fire_bolt"):
		return
	var turret_pos: Vector3 = root_n.global_transform * Vector3(0.0, 10.2, 0.0)
	var target_pos: Vector3 = Vector3.ZERO
	var best_d2: float = 950.0 * 950.0
	if player != null and is_instance_valid(player):
		var d2p: float = turret_pos.distance_squared_to(player.global_position)
		if d2p < best_d2:
			best_d2 = d2p
			target_pos = player.global_position
	for tr in _rescue_transports:
		if tr != null and is_instance_valid(tr) and tr.alive:
			var d2t: float = turret_pos.distance_squared_to(tr.global_position)
			if d2t < best_d2:
				best_d2 = d2t
				target_pos = tr.global_position
	for rs in rescue_ships:
		var rn: Node3D = null
		if rs is Node3D:
			rn = rs as Node3D
		elif rs is Dictionary:
			rn = (rs as Dictionary).get("node", null) as Node3D
		if rn != null and is_instance_valid(rn):
			var d2r: float = turret_pos.distance_squared_to(rn.global_position)
			if d2r < best_d2:
				best_d2 = d2r
				target_pos = rn.global_position
	if target_pos == Vector3.ZERO:
		return
	# Cold-mist deck-skimming ground-effect: 1.85x dispersion against targets flying below LAKE_Y + 22m!
	var disp_mult: float = 1.85 if target_pos.y < COLD_MIST_ALT_Y else 1.0
	var lead_err := Vector3(
		_rng.randf_range(-16.0, 16.0) * disp_mult,
		_rng.randf_range(-12.0, 6.0) * disp_mult,
		_rng.randf_range(-16.0, 16.0) * disp_mult
	)
	var aim_d: Vector3 = ((target_pos + lead_err) - turret_pos).normalized()
	var r_ax: Vector3 = aim_d.cross(Vector3.UP)
	if r_ax.length_squared() < 0.001:
		r_ax = Vector3.RIGHT
	else:
		r_ax = r_ax.normalized()
	for sx in [-1.25, 1.25]:
		_vfx.call("fire_bolt", turret_pos + r_ax * sx, aim_d, 460.0, Color(0.24, 1.0, 0.30), 1.25, 1.0, "empire", 14.0, false)


func _update_crashing_gozanti(gu: Dictionary, dt: float) -> void:
	var root_n: Node3D = gu["root"] as Node3D
	if root_n == null or not is_instance_valid(root_n):
		gu["crashed"] = true
		return
	var ct: float = float(gu["crash_t"]) + dt
	gu["crash_t"] = ct
	var cvel: Vector3 = gu["crash_vel"] as Vector3
	cvel.y -= 24.0 * dt
	gu["crash_vel"] = cvel
	root_n.global_position += cvel * dt
	root_n.rotate_object_local(Vector3.FORWARD, 0.55 * dt)
	root_n.rotate_object_local(Vector3.RIGHT, -0.32 * dt)

	var ecd: float = float(gu["crash_exp_cd"]) - dt
	if ecd <= 0.0 and _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
		ecd = 0.28
		var off := Vector3(_rng.randf_range(-16.0, 16.0), _rng.randf_range(-4.0, 6.0), _rng.randf_range(-20.0, 20.0))
		_vfx.call("spawn_explosion", root_n.global_position + off, 1.35, Color(1.0, 0.52, 0.14), false)
	gu["crash_exp_cd"] = ecd

	# Spectacular Gozanti lake crash: towering 75m multi-stage crash water-geyser (scale 2.4)!
	if not bool(gu["crash_splashed"]) and root_n.global_position.y <= LAKE_Y + 6.0:
		gu["crash_splashed"] = true
		var cp := Vector3(root_n.global_position.x, LAKE_Y, root_n.global_position.z)
		if _water_fx != null and is_instance_valid(_water_fx):
			if _water_fx.has_method("trigger_aircraft_crash_geyser"):
				_water_fx.call("trigger_aircraft_crash_geyser", cp, cvel, 2.4)
			elif _water_fx.has_method("add_bolt_water_impact"):
				_water_fx.call("add_bolt_water_impact", cp, Color(1.0, 0.62, 0.22), 1.95)
		if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", cp + Vector3(0.0, 8.0, 0.0), 3.8, Color(1.0, 0.58, 0.18), true)
		_play_sfx_safe("explosion_big", -7.0)

	if root_n.global_position.y < LAKE_Y - 46.0 or ct > 8.5:
		gu["crashed"] = true
		root_n.visible = false


func _spawn_initial_rescue_transports() -> void:
	# Spawn 2 staggered live escortable U-Wing extraction transports cleanly outside the colossal prison walls!
	var f0_p: Vector3 = (_facilities[0]["pos"] as Vector3) if _facilities.size() > 0 else Vector3(-40.0, LAKE_Y, -580.0)
	var f0_r: float = float(_facilities[0]["r_outer_top"]) if _facilities.size() > 0 else 435.0
	var u1: NarkinaRescueTransport = _spawn_rescue_transport(false, 0)
	if u1 != null:
		u1.phase = "APPROACH"
		u1.phase_t = 0.0
		u1.global_position = Vector3(f0_p.x - f0_r * 0.72, LAKE_Y + 16.0, f0_p.z + f0_r + 220.0)
	var u2: NarkinaRescueTransport = _spawn_rescue_transport(false, 1)
	if u2 != null:
		u2.phase = "BOARDING"
		u2.phase_t = 3.5
		u2.global_position = u2.board_pos


func _spawn_rescue_transport(is_gr75: bool, fac_idx: int) -> NarkinaRescueTransport:
	var fidx: int = clampi(fac_idx, 0, maxi(0, _facilities.size() - 1))
	var fac: Dictionary = _facilities[fidx] if fidx < _facilities.size() else {}
	var fpos: Vector3 = (fac.get("pos", Vector3(-40.0, LAKE_Y, -580.0))) as Vector3
	var f_par_y: float = float(fac.get("parapet_y", LAKE_Y + 78.0))
	var f_rad: float = float(fac.get("r_outer_top", 435.0))
	var tr := NarkinaRescueTransport.new()
	tr.name = ("NarkinaGR75Breakout_%d" if is_gr75 else "NarkinaUWingRescue_%d") % _rescue_transports.size()
	tr.setup_transport(is_gr75, fidx, _vfx)
	tr.board_pos = Vector3(fpos.x, f_par_y + (28.0 if is_gr75 else 20.0), fpos.z)
	var side_x: float = fpos.x - (f_rad + 140.0) if (fidx == 0) else (fpos.x + (f_rad + 160.0 if fidx == 1 else -(f_rad + 160.0)))
	tr.approach_start = Vector3(side_x, LAKE_Y + 16.0, fpos.z + f_rad + 260.0)
	tr.skim_exit_x = fpos.x + (f_rad + 180.0 if fidx != 2 else -(f_rad + 180.0))
	_surface_root.add_child(tr)
	tr.global_position = tr.approach_start

	var glb_p: String = GR75_GLB if is_gr75 else UWING_GLB
	var ship_id: String = "gr75" if is_gr75 else "uwing"
	var ext: float = GR75_EXTENT if is_gr75 else UWING_EXTENT
	var vis: Node3D = _instantiate_ship_visual(ship_id, glb_p, ext, true)
	vis.name = "TransportVisual"
	tr.add_child(vis)

	# Warm tungsten downward extraction spotlight cone (softer atmospheric mist shaft!)
	var sp_piv := Node3D.new()
	sp_piv.name = "WarmExtractionSpotlight"
	sp_piv.position = Vector3(0.0, -3.5 if is_gr75 else -1.8, -4.0)
	sp_piv.rotation_degrees = Vector3(-76.0, 0.0, 0.0)
	var smat := ShaderMaterial.new()
	smat.shader = _searchlight_shader
	smat.set_shader_parameter("beam_col", Color(1.0, 0.78, 0.44))
	smat.set_shader_parameter("intensity", 0.38)
	smat.set_shader_parameter("u_time", 0.0)
	smat.set_shader_parameter("u_seed", float(_rescue_transports.size()) * 1.9 + 5.0)
	var scone := MeshInstance3D.new()
	scone.mesh = _searchlight_cone_mesh
	scone.material_override = smat
	scone.scale = Vector3(16.0 if is_gr75 else 11.0, 16.0 if is_gr75 else 11.0, 72.0 if is_gr75 else 58.0)
	scone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sp_piv.add_child(scone)
	tr.add_child(sp_piv)
	tr.spotlight_node = sp_piv

	# Pulsing cyan boarding beacon (active during BOARDING hover!)
	var bmat := ShaderMaterial.new()
	bmat.shader = _beacon_shader
	bmat.set_shader_parameter("beacon_col", Color(0.28, 0.94, 1.0))
	bmat.set_shader_parameter("intensity", 0.0)
	var bq := QuadMesh.new()
	bq.size = Vector2(9.0 if is_gr75 else 5.5, 9.0 if is_gr75 else 5.5)
	for ry in [0.0, 90.0]:
		var bmi := MeshInstance3D.new()
		bmi.mesh = bq
		bmi.material_override = bmat
		bmi.position = Vector3(0.0, 4.0, 0.0)
		bmi.rotation_degrees.y = float(ry)
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		tr.add_child(bmi)
	tr.beacon_mat = bmat

	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("register_target"):
		_vfx.call("register_target", tr)
	tr.transport_destroyed.connect(_on_rescue_transport_destroyed)
	_rescue_transports.append(tr)
	return tr


func _on_rescue_transport_destroyed(tr_node: Node3D, is_gr75: bool) -> void:
	var cp := Vector3(tr_node.global_position.x, LAKE_Y, tr_node.global_position.z)
	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", tr_node.global_position, 3.4 if is_gr75 else 2.2, Color(1.0, 0.56, 0.16), true)
	if _water_fx != null and is_instance_valid(_water_fx) and _water_fx.has_method("trigger_aircraft_crash_geyser"):
		_water_fx.call("trigger_aircraft_crash_geyser", cp, Vector3(24.0, -35.0, -24.0), 1.9 if is_gr75 else 1.2)
	_play_sfx_3d_safe(tr_node.global_position, "explosion_big", -8.0, 1800.0)
	notice_requested.emit(
		"BREAKOUT GR-75 LOST!" if is_gr75 else "REBEL RESCUE U-WING DESTROYED!",
		Color(1.0, 0.42, 0.28),
		3.6
	)
	tr_node.visible = false
	if not is_gr75:
		_respawn_uwing_cd = maxf(_respawn_uwing_cd, 14.0)


func _update_rescue_transports(dt: float, bots: Array) -> void:
	if _respawn_uwing_cd > 0.0 and not _preview_mode:
		_respawn_uwing_cd -= dt
		if _respawn_uwing_cd <= 0.0:
			var alive_uw: int = 0
			for tr_c in _rescue_transports:
				if tr_c != null and is_instance_valid(tr_c) and tr_c.alive and not tr_c.is_gr75:
					alive_uw += 1
			if alive_uw < 2:
				_spawn_rescue_transport(false, _rng.randi_range(0, 2))

	for i in range(_rescue_transports.size() - 1, -1, -1):
		var tr: NarkinaRescueTransport = _rescue_transports[i]
		if tr == null or not is_instance_valid(tr):
			_rescue_transports.remove_at(i)
			continue
		if not tr.alive:
			tr.queue_free()
			_rescue_transports.remove_at(i)
			continue

		tr.phase_t += dt
		var pos: Vector3 = tr.global_position
		var b_intensity: float = 0.0
		var spot_on: bool = true

		match tr.phase:
			"APPROACH":
				var f_r: float = float(_facilities[tr.target_facility_idx]["r_outer_top"]) if tr.target_facility_idx < _facilities.size() else 435.0
				var tgt := Vector3(tr.board_pos.x, tr.board_pos.y, tr.board_pos.z + f_r * 0.35)
				var to_t: Vector3 = tgt - pos
				var dist: float = to_t.length()
				var spd: float = 68.0 if tr.is_gr75 else 82.0
				var dir: Vector3 = to_t / maxf(dist, 0.01)
				tr.vel = tr.vel.lerp(dir * spd, clampf(dt * 2.5, 0.0, 1.0))
				pos += tr.vel * dt
				pos.y = lerpf(pos.y, LAKE_Y + 16.0 if dist > (f_r + 140.0) else tr.board_pos.y, clampf(dt * 2.4, 0.0, 1.0))
				if dist < 68.0:
					tr.phase = "BOARDING"
					tr.phase_t = 0.0
			"BOARDING":
				pos = pos.lerp(tr.board_pos + Vector3(0.0, sin(_sim_t * 1.4) * 1.6, 0.0), clampf(dt * 2.6, 0.0, 1.0))
				tr.vel = tr.vel.lerp(Vector3(0.0, 0.0, -14.0), clampf(dt * 3.0, 0.0, 1.0))
				b_intensity = 1.2 + 1.1 * (0.5 + 0.5 * sin(_sim_t * 9.0))
				# Defensive red blaster bursts while boarding prisoners!
				tr.fire_cd -= dt
				if tr.fire_cd <= 0.0 and not _preview_mode:
					tr.fire_cd = 1.45
					_fire_transport_defensive_burst(tr, bots)
				if tr.phase_t >= 9.0:
					tr.phase = "SKIM_RUN"
					tr.phase_t = 0.0
			"SKIM_RUN":
				var exit_tgt := Vector3(tr.skim_exit_x, LAKE_Y + 14.0, -1950.0)
				var to_e: Vector3 = exit_tgt - pos
				var edist: float = to_e.length()
				var sprint_spd: float = 78.0 if tr.is_gr75 else 96.0
				var edir: Vector3 = to_e / maxf(edist, 0.01)
				tr.vel = tr.vel.lerp(edir * sprint_spd, clampf(dt * 2.8, 0.0, 1.0))
				pos += tr.vel * dt
				pos.y = lerpf(pos.y, LAKE_Y + 14.0, clampf(dt * 3.2, 0.0, 1.0))
				if pos.z <= -1680.0 or tr.phase_t >= 24.0:
					tr.phase = "ASCENT_JUMP"
					tr.phase_t = 0.0
			"ASCENT_JUMP":
				spot_on = false
				var climb_d := Vector3(0.0, sin(deg_to_rad(32.0)), -cos(deg_to_rad(32.0))).normalized()
				var jump_spd: float = lerpf(98.0, 260.0, clampf(tr.phase_t / 4.2, 0.0, 1.0))
				tr.vel = tr.vel.lerp(climb_d * jump_spd, clampf(dt * 3.0, 0.0, 1.0))
				pos += tr.vel * dt
				if tr.phase_t >= 4.2:
					# Hyperspace jump flash + prisoner rescue ticket victory!
					if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
						_vfx.call("spawn_explosion", pos, 3.2, Color(0.45, 0.92, 1.0), false)
					ticket_delta_requested.emit("empire", 22 if tr.is_gr75 else 14)
					notice_requested.emit("RESCUE TRANSPORT ESCAPED - PRISONERS SAFE!", Color(0.42, 0.96, 1.0), 4.0)
					if not tr.is_gr75:
						# Re-enter fresh extraction loop for continuous One Way Out gameplay!
						tr.target_facility_idx = (tr.target_facility_idx + 1) % 3
						var nf_p: Vector3 = _facilities[tr.target_facility_idx]["pos"] as Vector3
						tr.board_pos = Vector3(nf_p.x, LAKE_Y + 44.0, nf_p.z)
						tr.global_position = Vector3(nf_p.x + _rng.randf_range(-260.0, 260.0), LAKE_Y + 16.0, nf_p.z + 520.0)
						tr.phase = "APPROACH"
						tr.phase_t = 0.0
						tr.hp = tr.max_hp
						continue
					else:
						tr.alive = false
						tr.queue_free()
						_rescue_transports.remove_at(i)
						continue

		tr.global_position = pos
		if tr.vel.length_squared() > 1.0:
			var ld: Vector3 = tr.vel.normalized()
			tr.look_at(pos + ld * 50.0, Vector3.UP)
			if tr.phase == "APPROACH" or tr.phase == "SKIM_RUN":
				tr.rotate_object_local(Vector3.FORWARD, clampf(-tr.vel.x * 0.0025, -0.28, 0.28))
		if tr.spotlight_node != null and is_instance_valid(tr.spotlight_node):
			tr.spotlight_node.visible = spot_on
		if tr.beacon_mat != null:
			tr.beacon_mat.set_shader_parameter("intensity", b_intensity)

		# Carve continuous directional Kelvin V-wakes & rooster-tail spray during APPROACH & SKIM_RUN!
		var alt: float = pos.y - LAKE_Y
		tr.wake_cd -= dt
		if alt <= OVERHEAD_WAKE_ALT and tr.vel.length_squared() > 900.0 and tr.wake_cd <= 0.0:
			tr.wake_cd = 0.075
			_emit_ship_water_wake(pos, tr.vel, alt, 1.55 if tr.is_gr75 else 1.22, alt <= 22.0)


func _fire_transport_defensive_burst(tr: NarkinaRescueTransport, bots: Array) -> void:
	if _vfx == null or not is_instance_valid(_vfx) or not _vfx.has_method("fire_bolt"):
		return
	var best_p: Vector3 = Vector3.ZERO
	var best_d2: float = 650.0 * 650.0
	for b in bots:
		if b == null or not is_instance_valid(b) or not (b is Node3D):
			continue
		var bn: Node3D = b as Node3D
		if "alive" in bn and not bool(bn.get("alive")):
			continue
		if "faction" in bn and str(bn.get("faction")) != "empire":
			continue
		var d2: float = tr.global_position.distance_squared_to(bn.global_position)
		if d2 < best_d2:
			best_d2 = d2
			best_p = bn.global_position
	if best_p == Vector3.ZERO:
		return
	var orig: Vector3 = tr.global_position + Vector3(0.0, 2.0, 0.0)
	var aim: Vector3 = (best_p - orig).normalized()
	_vfx.call("fire_bolt", orig, aim, 520.0, Color(1.0, 0.24, 0.16), 1.15, 0.95, "alliance", 12.0, false)


func _launch_warden_shuttle() -> void:
	if _warden_launched:
		return
	_warden_launched = true
	var ws := WardenShuttleTarget.new()
	ws.name = "ImperialWardenShuttle"
	ws.setup_shuttle(_vfx)
	_surface_root.add_child(ws)
	ws.global_position = _warden_launch_pos

	var hull: Node3D = _instantiate_ship_visual("lambda", LAMBDA_GLB, LAMBDA_EXTENT, true)
	hull.name = "WardenLambdaHull"
	ws.add_child(hull)

	# 2 TIE Interceptor escorts rising in tight formation on its flanks!
	for es_i in range(2):
		var esc: Node3D = _instantiate_tie_visual(true, true)
		esc.name = "WardenEscortInterceptor_%d" % es_i
		_attach_tie_ion_glow(esc)
		_surface_root.add_child(esc)
		var side_x: float = -24.0 if es_i == 0 else 24.0
		esc.global_position = _warden_launch_pos + Vector3(side_x, -8.0, 14.0)
		ws.escorts.append(esc)
		if _on_tie_drop_cb.is_valid() and not _preview_mode:
			_on_tie_drop_cb.call(esc.global_position, (WARDEN_ORBIT_TARGET - _warden_launch_pos).normalized())

	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("register_target"):
		_vfx.call("register_target", ws)
	ws.shuttle_destroyed.connect(_on_warden_shuttle_destroyed)
	_warden_shuttle = ws
	notice_requested.emit(
		"IMPERIAL WARDEN SHUTTLE LAUNCHING FROM FACILITY 5 - INTERCEPT BEFORE ORBIT!",
		Color(1.0, 0.68, 0.24),
		5.0
	)
	_play_sfx_3d_safe(_warden_launch_pos, "missile_lock", -6.0, 2400.0)


func _on_warden_shuttle_destroyed(shuttle_node: Node3D, _by_player: bool) -> void:
	var wp: Vector3 = shuttle_node.global_position
	if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", wp, 4.4, Color(1.0, 0.58, 0.16), true)
	if _crash_fx != null and is_instance_valid(_crash_fx) and _crash_fx.has_method("spawn_crash"):
		_crash_fx.call("spawn_crash", "lambda", shuttle_node.global_transform, Vector3(18.0, -28.0, -24.0), _vfx, wp.y > 400.0, LAKE_Y, true, 4.5)
	_play_sfx_safe("explosion_big", -6.0)
	ticket_delta_requested.emit("empire", 22)
	notice_requested.emit("WARDEN SHUTTLE DESTROYED - IMPERIAL COMMAND SHATTERED!", Color(0.42, 0.98, 0.72), 4.8)
	shuttle_node.visible = false
	for esc in shuttle_node.escorts:
		if esc != null and is_instance_valid(esc):
			esc.visible = false


func _update_warden_shuttle(dt: float, player: Node3D, enemy_tickets: int) -> void:
	if not _warden_launched and not _preview_mode:
		if enemy_tickets <= 65 or _reactors_destroyed >= 2:
			_launch_warden_shuttle()
	if _warden_shuttle == null or not is_instance_valid(_warden_shuttle):
		return
	if not _warden_shuttle.alive or _warden_shuttle.escaped:
		return

	_warden_shuttle.ascent_t += dt
	var u: float = clampf(_warden_shuttle.ascent_t / WARDEN_ASCENT_DUR, 0.0, 1.0)
	var ease_u: float = u * u * (3.0 - 2.0 * u)
	var prev_p: Vector3 = _warden_shuttle.global_position
	var next_p: Vector3 = _warden_launch_pos.lerp(WARDEN_ORBIT_TARGET, ease_u)
	next_p.x += sin(u * PI * 2.0) * 42.0
	_warden_shuttle.global_position = next_p
	var climb_d: Vector3 = (next_p - prev_p).normalized() if next_p.distance_squared_to(prev_p) > 0.001 else (WARDEN_ORBIT_TARGET - _warden_launch_pos).normalized()
	_warden_shuttle.look_at(next_p + climb_d * 80.0, Vector3.UP)

	var r_ax: Vector3 = _warden_shuttle.global_transform.basis.x.normalized()
	var u_ax: Vector3 = _warden_shuttle.global_transform.basis.y.normalized()
	for ei in range(_warden_shuttle.escorts.size()):
		var esc: Node3D = _warden_shuttle.escorts[ei]
		if esc == null or not is_instance_valid(esc):
			continue
		var sgn: float = -1.0 if ei == 0 else 1.0
		var ep: Vector3 = next_p + r_ax * (sgn * 26.0) - climb_d * 18.0 + u_ax * (sin(_sim_t * 1.8 + float(ei)) * 4.0)
		esc.global_position = ep
		esc.look_at(ep + climb_d * 80.0, Vector3.UP)
		esc.rotate_object_local(Vector3.FORWARD, sgn * 0.22)

	# Defensive shuttle bolts toward pursuing player
	_warden_shuttle.fire_cd -= dt
	if _warden_shuttle.fire_cd <= 0.0 and not _preview_mode and player != null and is_instance_valid(player):
		_warden_shuttle.fire_cd = 1.85
		if _warden_shuttle.global_position.distance_to(player.global_position) < 760.0 and _vfx != null and _vfx.has_method("fire_bolt"):
			var aim_p: Vector3 = (player.global_position - _warden_shuttle.global_position).normalized()
			_vfx.call("fire_bolt", _warden_shuttle.global_position, aim_p, 520.0, Color(0.24, 1.0, 0.30), 1.3, 1.0, "empire", 14.0, false)

	if next_p.y >= WARDEN_ESCAPE_Y and not _preview_mode:
		_warden_shuttle.escaped = true
		_warden_shuttle.alive = false
		_warden_shuttle.visible = false
		for esc2 in _warden_shuttle.escorts:
			if esc2 != null and is_instance_valid(esc2):
				esc2.visible = false
		notice_requested.emit("WARDEN SHUTTLE REACHED ORBIT - IMPERIAL INTERCEPTORS DEPLOYING!", Color(1.0, 0.42, 0.30), 4.6)
		for gu in _gozanti_units:
			if not bool(gu["crashing"]) and not bool(gu["crashed"]):
				_rearm_gozanti(gu, true)


func _update_atmosphere_and_story_props(dt: float) -> void:
	for sm in _squall_mats:
		sm.set_shader_parameter("u_time", _sim_t)
	for mm in _mist_mats:
		mm.set_shader_parameter("u_time", _sim_t)
	for sb in _spire_beacons:
		var ph: float = float(sb["phase"]) + _sim_t * 2.1
		var blink: float = 0.25 + 2.2 * pow(maxf(0.0, sin(ph)), 6.0)
		(sb["mat"] as ShaderMaterial).set_shader_parameter("intensity", blink)
	for rc in _rescue_clusters:
		var rn: Node3D = rc["root"] as Node3D
		if rn == null or not is_instance_valid(rn):
			continue
		var bxz: Vector2 = rc["base_xz"] as Vector2
		var ph: float = float(rc["phase"])
		var wy: float = _sample_lake_wave_y(bxz.x, bxz.y)
		rn.position = Vector3(bxz.x, wy + 0.5 + sin(_sim_t * 1.9 + ph) * 0.14, bxz.y)
		rn.rotation.x = sin(_sim_t * 1.5 + ph) * 0.05
		rn.rotation.z = cos(_sim_t * 1.3 + ph) * 0.05
		var flk: float = 0.78 + 0.22 * sin(_sim_t * 17.0 + ph * 3.1) + 0.14 * sin(_sim_t * 31.0 + ph)
		(rc["flare_mat"] as ShaderMaterial).set_shader_parameter("intensity", 1.75 * flk)
		var flt: OmniLight3D = rc["light"] as OmniLight3D
		if flt != null and is_instance_valid(flt):
			flt.light_energy = 7.2 * flk
		(rc["smoke_mat"] as ShaderMaterial).set_shader_parameter("u_time", _sim_t)


func _update_turret_targets(player: Node3D, bots: Array) -> void:
	var ally_pool: Array = []
	if player != null and is_instance_valid(player):
		ally_pool.append(player)
	for tr in _rescue_transports:
		if tr != null and is_instance_valid(tr) and tr.alive:
			ally_pool.append(tr)
	for b in bots:
		if b != null and is_instance_valid(b) and b is Node3D:
			if "faction" in b and str(b.get("faction")) == "alliance":
				ally_pool.append(b)
	for fac in _facilities:
		if bool(fac["blackout"]):
			continue
		for tw in (fac["turrets"] as Array):
			if tw != null and is_instance_valid(tw) and tw.has_method("set_targets"):
				tw.call("set_targets", ally_pool)


func _update_cold_mist_ground_effect(player: Node3D) -> void:
	if player == null or not is_instance_valid(player):
		return
	var in_mist: bool = (player.global_position.y < COLD_MIST_ALT_Y)
	if in_mist != _last_cold_mist_bonus or in_mist:
		_last_cold_mist_bonus = in_mist
		if player.has_method("set_env_cooling_bonus"):
			player.call("set_env_cooling_bonus", 1.40 if in_mist else 1.0)


func _emit_ship_water_wake(pos: Vector3, fwd_or_vel: Vector3, alt: float, base_spread: float = 1.0, with_spray: bool = false) -> void:
	if _water_fx == null or not is_instance_valid(_water_fx):
		return
	var alt_k: float = clampf(1.0 - (alt / OVERHEAD_WAKE_ALT), 0.22, 1.0)
	var f_xz := Vector3(fwd_or_vel.x, 0.0, fwd_or_vel.z)
	if f_xz.length_squared() < 0.001:
		f_xz = Vector3.FORWARD
	else:
		f_xz = f_xz.normalized()
	var wake_p := Vector3(pos.x, LAKE_Y, pos.z) - f_xz * 8.0
	var strength: float = clampf(0.42 + alt_k * 0.58, 0.42, 1.0)
	var spread: float = clampf(base_spread * (0.88 + (1.0 - alt_k) * 0.42), 0.65, 1.85)
	if _water_fx.has_method("add_external_wake_point"):
		_water_fx.call("add_external_wake_point", wake_p, strength, f_xz, spread)
		_total_ship_wakes += 1
	if with_spray and alt <= 25.0 and _water_fx.has_method("add_external_wake_spray"):
		_water_fx.call("add_external_wake_spray", wake_p, f_xz, clampf(alt_k * 1.1, 0.35, 1.15))


func _monitor_ship_wakes(dt: float, player: Node3D, bots: Array, rescue_ships: Array) -> void:
	if _water_fx == null or not is_instance_valid(_water_fx):
		return
	var crafts: Array[Dictionary] = []
	if player != null and is_instance_valid(player):
		crafts.append({"node": player, "spread": 1.15})
	for b in bots:
		if b != null and is_instance_valid(b) and b is Node3D:
			crafts.append({"node": b as Node3D, "spread": 0.95})
	for rs in rescue_ships:
		if rs is Node3D and is_instance_valid(rs):
			crafts.append({"node": rs as Node3D, "spread": 1.25})
		elif rs is Dictionary:
			var rn: Node3D = (rs as Dictionary).get("node", null) as Node3D
			if rn != null and is_instance_valid(rn):
				crafts.append({"node": rn, "spread": 1.25})

	for entry in crafts:
		var n: Node3D = entry["node"] as Node3D
		if "alive" in n and not bool(n.get("alive")):
			continue
		var pos: Vector3 = n.global_position
		var alt: float = pos.y - LAKE_Y
		if alt < -3.0 or alt > OVERHEAD_WAKE_ALT:
			continue
		var iid: int = n.get_instance_id()
		var cd: float = float(_ship_wake_cd.get(iid, 0.0)) - dt
		if cd <= 0.0:
			cd = 0.075
			var fwd: Vector3 = (-n.global_transform.basis.z).normalized()
			_emit_ship_water_wake(pos, fwd, alt, float(entry["spread"]), alt <= 24.0)
		_ship_wake_cd[iid] = cd


func _monitor_bolt_water_impacts(dt: float) -> void:
	if _vfx == null or not is_instance_valid(_vfx) or _water_fx == null or not is_instance_valid(_water_fx):
		return
	if not _water_fx.has_method("add_bolt_water_impact"):
		return
	var bolts_v: Variant = _vfx.get("_bolts")
	if not (bolts_v is Array):
		return
	var bolts: Array = bolts_v as Array
	var active_ids: Dictionary = {}

	for b_any in bolts:
		if not (b_any is Dictionary):
			continue
		var b: Dictionary = b_any as Dictionary
		var bn: Node3D = b.get("node", null) as Node3D
		if bn == null or not is_instance_valid(bn):
			continue
		var iid: int = bn.get_instance_id()
		active_ids[iid] = true
		var cur_p: Vector3 = bn.global_position
		var bvel: Vector3 = b.get("vel", Vector3.ZERO) as Vector3
		var prev_y: float = float(_bolt_prev_y.get(iid, cur_p.y - bvel.y * maxf(dt, 0.016)))
		_bolt_prev_y[iid] = cur_p.y
		var bcol: Color = b.get("col", Color(0.24, 1.0, 0.30)) as Color

		if cur_p.y <= BOLT_IMPACT_Y:
			var prev_p: Vector3 = cur_p - bvel * maxf(dt, 0.016)
			var dy: float = prev_p.y - cur_p.y
			var hit_p := Vector3(cur_p.x, LAKE_Y, cur_p.z)
			if absf(dy) > 0.001 and prev_y > BOLT_IMPACT_Y:
				var frac: float = clampf((prev_p.y - LAKE_Y) / dy, 0.0, 1.0)
				hit_p = prev_p.lerp(cur_p, frac)
				hit_p.y = LAKE_Y
			_water_fx.call("add_bolt_water_impact", hit_p, bcol, 1.05)
			_total_bolt_impacts += 1
			b["life"] = 0.0
			continue

		if cur_p.y <= BOLT_GRAZE_Y:
			var gcd: float = float(_bolt_graze_cd.get(iid, 0.0)) - dt
			if gcd <= 0.0:
				gcd = 0.16
				_water_fx.call("add_bolt_water_impact", Vector3(cur_p.x, LAKE_Y, cur_p.z), bcol, 0.62)
				_total_bolt_impacts += 1
			_bolt_graze_cd[iid] = gcd

	_bolt_cleanup_cd -= dt
	if _bolt_cleanup_cd <= 0.0:
		_bolt_cleanup_cd = 1.0
		var dead_keys: Array = []
		for k in _bolt_prev_y.keys():
			if not active_ids.has(k):
				dead_keys.append(k)
		for dk in dead_keys:
			_bolt_prev_y.erase(dk)
			_bolt_graze_cd.erase(dk)


func step(dt: float, player: Node3D, bots: Array, rescue_ships: Array, enemy_tickets: int = 100) -> void:
	if not _is_setup:
		return
	var safe_dt: float = clampf(dt, 0.0, 0.1)
	_sim_t += safe_dt
	if _sky_mat != null:
		_sky_mat.set_shader_parameter("u_time", _sim_t)
	_update_atmosphere_and_story_props(safe_dt)
	_update_gozanti_units(safe_dt, player, rescue_ships)
	_update_pending_clamp_blasts(safe_dt)
	for i in range(_dropping_ties.size() - 1, -1, -1):
		if not _advance_dropping_tie(_dropping_ties[i], safe_dt, false):
			_dropping_ties.remove_at(i)
	_update_rescue_transports(safe_dt, bots)
	_update_warden_shuttle(safe_dt, player, enemy_tickets)
	_update_turret_targets(player, bots)
	_update_cold_mist_ground_effect(player)
	_update_searchlights_and_pools()
	_monitor_ship_wakes(safe_dt, player, bots, rescue_ships)
	_monitor_bolt_water_impacts(safe_dt)


func setup_preview(t_sec: float = 1.5) -> void:
	if not _is_setup:
		return
	_preview_mode = true
	_sim_t = maxf(0.0, t_sec)
	if _sky_mat != null:
		_sky_mat.set_shader_parameter("u_time", _sim_t)

	for dt_u in _dropping_ties:
		var tn: Node3D = dt_u.get("node", null) as Node3D
		if tn != null and is_instance_valid(tn):
			tn.queue_free()
	_dropping_ties.clear()

	var f0_p: Vector3 = (_facilities[0]["pos"] as Vector3) if _facilities.size() > 0 else Vector3(-40.0, LAKE_Y, -580.0)
	var f0_r: float = float(_facilities[0]["r_outer_top"]) if _facilities.size() > 0 else 435.0
	var f0_py: float = float(_facilities[0]["parapet_y"]) if _facilities.size() > 0 else (LAKE_Y + 78.0)

	if _gozanti_units.size() >= 1:
		var g1: Dictionary = _gozanti_units[0]
		g1["phase"] = 0.86
		_position_gozanti_on_orbit(g1, 0.0)
		var g1_root: Node3D = g1["root"] as Node3D
		# Position Gozanti-1 majestically off the starboard-front flank of colossal Facility 5!
		g1_root.global_position = Vector3(f0_p.x + f0_r * 0.72, f0_py + 46.0, f0_p.z + f0_r * 0.92)
		var g1_fwd := Vector3(-0.74, 0.0, -0.67).normalized()
		g1_root.look_at(g1_root.global_position + g1_fwd * 60.0, Vector3.UP)
		g1_root.rotate_object_local(Vector3.FORWARD, -0.10)
		g1["vel"] = g1_fwd * 38.0
		var occ1: Array = g1["slot_occupied"] as Array
		var clamped1: Array = g1["clamped_ties"] as Array
		var clamps1: Array = g1["clamps"] as Array
		for si in range(4):
			occ1[si] = true
			var cm: Node3D = clamped1[si] as Node3D
			if cm != null and is_instance_valid(cm):
				cm.visible = true
		var rlight: OmniLight3D = g1["release_light"] as OmniLight3D
		if rlight != null and is_instance_valid(rlight):
			rlight.light_color = Color(0.28, 0.94, 1.0)
			rlight.light_energy = 5.5
		if t_sec >= 1.2:
			var drop_age: float = clampf(t_sec, 1.2, 2.35)
			_detach_tie_pair(g1, [0, 1], drop_age)
			for ri in [2, 3]:
				var cmat: ShaderMaterial = (clamps1[ri] as Dictionary)["beacon_mat"] as ShaderMaterial
				if cmat != null:
					cmat.set_shader_parameter("beacon_col", Color(1.0, 0.68, 0.16))
					cmat.set_shader_parameter("intensity", 2.2)

	if _gozanti_units.size() >= 2:
		var g2: Dictionary = _gozanti_units[1]
		var g2_root: Node3D = g2["root"] as Node3D
		g2_root.global_position = Vector3(f0_p.x - f0_r * 1.35, f0_py + 78.0, f0_p.z - f0_r * 0.95)
		var g2_fwd := Vector3(0.82, 0.0, 0.57).normalized()
		g2_root.look_at(g2_root.global_position + g2_fwd * 60.0, Vector3.UP)
		g2["vel"] = g2_fwd * 34.0

	# Position live rescue U-Wing 1 heroically skimming outside Facility 5 with warm tungsten spotlight!
	if _rescue_transports.size() >= 1 and is_instance_valid(_rescue_transports[0]):
		var tr0: NarkinaRescueTransport = _rescue_transports[0]
		tr0.phase = "APPROACH"
		tr0.global_position = Vector3(f0_p.x - f0_r * 0.85, LAKE_Y + 20.0, f0_p.z + f0_r + 120.0)
		var uf := Vector3(0.76, 0.0, -0.65).normalized()
		tr0.vel = uf * 84.0
		tr0.look_at(tr0.global_position + uf * 50.0, Vector3.UP)
		tr0.rotate_object_local(Vector3.FORWARD, -0.18)
		if tr0.spotlight_node != null and is_instance_valid(tr0.spotlight_node):
			tr0.spotlight_node.visible = true

	_update_atmosphere_and_story_props(0.0)
	_update_searchlights_and_pools()


func stage_warden_ascent_preview(progress: float = 0.22) -> Node3D:
	if not _warden_launched:
		_launch_warden_shuttle()
	if _warden_shuttle == null or not is_instance_valid(_warden_shuttle):
		return null
	_warden_shuttle.alive = true
	_warden_shuttle.escaped = false
	_warden_shuttle.visible = true
	_warden_shuttle.ascent_t = clampf(progress, 0.05, 0.85) * WARDEN_ASCENT_DUR
	var u: float = clampf(_warden_shuttle.ascent_t / WARDEN_ASCENT_DUR, 0.0, 1.0)
	var ease_u: float = u * u * (3.0 - 2.0 * u)
	var pos: Vector3 = _warden_launch_pos.lerp(WARDEN_ORBIT_TARGET, ease_u)
	pos.x += sin(u * PI * 2.0) * 42.0
	var nxt: Vector3 = _warden_launch_pos.lerp(WARDEN_ORBIT_TARGET, minf(1.0, ease_u + 0.02))
	var climb_d: Vector3 = (nxt - pos).normalized()
	_warden_shuttle.global_position = pos
	_warden_shuttle.look_at(pos + climb_d * 80.0, Vector3.UP)
	var r_ax: Vector3 = _warden_shuttle.global_transform.basis.x.normalized()
	for ei in range(_warden_shuttle.escorts.size()):
		var esc: Node3D = _warden_shuttle.escorts[ei]
		if esc != null and is_instance_valid(esc):
			esc.visible = true
			var sgn: float = -1.0 if ei == 0 else 1.0
			var ep: Vector3 = pos + r_ax * (sgn * 25.0) - climb_d * 18.0
			esc.global_position = ep
			esc.look_at(ep + climb_d * 80.0, Vector3.UP)
			esc.rotate_object_local(Vector3.FORWARD, sgn * 0.22)
	return _warden_shuttle


func get_gozanti_targets() -> Array[Node3D]:
	var out: Array[Node3D] = []
	for gu in _gozanti_units:
		var rn: Node3D = gu.get("root", null) as Node3D
		if rn != null and is_instance_valid(rn):
			out.append(rn)
	return out


func get_extra_subsystems() -> Array[Node3D]:
	# Gozantis, Rooftop Hydro-Reactors, Waterline Hydro-Intake Vents, and Warden Shuttle
	var out: Array[Node3D] = []
	for gu in _gozanti_units:
		var gn: Node3D = gu.get("root", null) as Node3D
		if gn != null and is_instance_valid(gn):
			out.append(gn)
	for fac in _facilities:
		var rc: Node3D = fac.get("reactor", null) as Node3D
		if rc != null and is_instance_valid(rc):
			out.append(rc)
		for vn in (fac["vents"] as Array):
			if vn != null and is_instance_valid(vn) and vn is Node3D:
				out.append(vn as Node3D)
	if _warden_shuttle != null and is_instance_valid(_warden_shuttle):
		out.append(_warden_shuttle)
	return out


func get_enemy_units() -> Array[Node3D]:
	var out: Array[Node3D] = get_extra_subsystems()
	for fac in _facilities:
		for tw in (fac["turrets"] as Array):
			if tw != null and is_instance_valid(tw) and tw is Node3D:
				out.append(tw as Node3D)
	return out


func get_ally_units() -> Array[Node3D]:
	var out: Array[Node3D] = []
	for tr in _rescue_transports:
		if tr != null and is_instance_valid(tr) and tr.alive:
			out.append(tr)
	return out


func get_radar_entries() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for en in get_extra_subsystems():
		if en != null and is_instance_valid(en):
			out.append({"node": en, "team": "enemy"})
	for al in get_ally_units():
		if al != null and is_instance_valid(al):
			out.append({"node": al, "team": "ally"})
	return out


func get_pier_zones() -> Array:
	return _pier_zones.duplicate()


func get_pier_yaws() -> Array:
	return _pier_yaws.duplicate()


func get_debug_state() -> Dictionary:
	var alive_goz: int = 0
	var clamped_cnt: int = 0
	for gu in _gozanti_units:
		var rn: GozantiTarget = gu.get("root", null) as GozantiTarget
		if rn != null and is_instance_valid(rn) and rn.alive:
			alive_goz += 1
		var occ: Array = gu.get("slot_occupied", []) as Array
		for o in occ:
			if bool(o):
				clamped_cnt += 1
	var turrets_cnt: int = 0
	var reactors_alive: int = 0
	var vents_alive: int = 0
	for fac in _facilities:
		var rc: Node3D = fac.get("reactor", null) as Node3D
		if rc != null and is_instance_valid(rc) and bool(rc.get("alive")):
			reactors_alive += 1
		for vn in (fac["vents"] as Array):
			if vn != null and is_instance_valid(vn) and bool(vn.get("alive")):
				vents_alive += 1
		for tw in (fac["turrets"] as Array):
			if tw != null and is_instance_valid(tw) and bool(tw.get("alive")):
				turrets_cnt += 1
	return {
		"setup": _is_setup,
		"sim_t": _sim_t,
		"gozanti_count": _gozanti_units.size(),
		"gozanti_alive": alive_goz,
		"clamped_ties": clamped_cnt,
		"dropping_ties": _dropping_ties.size(),
		"total_drops": _total_drops,
		"total_bolt_impacts": _total_bolt_impacts,
		"total_ship_wakes": _total_ship_wakes,
		"reactors_alive": reactors_alive,
		"reactors_destroyed": _reactors_destroyed,
		"vents_alive": vents_alive,
		"turrets_alive": turrets_cnt,
		"rescue_transports": _rescue_transports.size(),
		"searchlights": _searchlights.size(),
		"rescue_clusters": _rescue_clusters.size(),
		"warden_launched": _warden_launched,
	}
