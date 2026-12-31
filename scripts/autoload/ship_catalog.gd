extends Node

# Complete Star Wars fleet catalog, GLB normalizer, PBR material tuner & HDR multi-layer engine glows.

const ENGINE_PLASMA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never;
uniform vec3 glow_col : source_color = vec3(1.0, 0.35, 0.48);
uniform float power = 3.2;
uniform float gain = 4.0;

void fragment() {
	float ndv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float f = pow(ndv, power);
	ALBEDO = glow_col * f * gain;
	ALPHA = f;
}
"""

const PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
uniform vec3 glow_col : source_color = vec3(1.0, 0.24, 0.44);
uniform float gain = 3.2;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fade = pow(along, 1.9) * pow(ndv, 1.6);
	ALBEDO = mix(glow_col, vec3(1.0, 0.94, 0.90), along * 0.45) * fade * gain;
	ALPHA = clamp(fade, 0.0, 1.0);
}
"""

const ARC_VENT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;
uniform vec3 glow_col : source_color = vec3(0.32, 0.88, 1.0);
uniform float gain = 6.5;
uniform float rib_freq = 42.0;

void fragment() {
	float edge_x = smoothstep(0.0, 0.06, UV.x) * (1.0 - smoothstep(0.94, 1.0, UV.x));
	float edge_y = sin(clamp(UV.y, 0.0, 1.0) * 3.14159265);
	float ribs = 0.78 + 0.22 * smoothstep(-0.30, 0.30, sin(UV.x * rib_freq));
	float core = pow(edge_y, 1.35) * edge_x * ribs;
	vec3 col = mix(glow_col, min(glow_col * 1.48 + vec3(0.22), vec3(1.0)), pow(edge_y, 2.6) * 0.52);
	ALBEDO = col * core * gain;
	ALPHA = clamp(core, 0.0, 1.0);
}
"""

const EXT_CANOPY_GLASS_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

varying vec3 v_world_pos;
varying vec3 v_world_norm;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize(mat3(MODEL_MATRIX) * NORMAL);
}

void fragment() {
	vec3 wn = normalize(v_world_norm);
	vec3 cam_w = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 wv = normalize(cam_w - v_world_pos);
	vec3 wnf = dot(wn, wv) >= 0.0 ? wn : -wn;
	float ndv = clamp(abs(dot(wn, wv)), 0.0, 1.0);
	vec3 wr = reflect(-wv, wnf);

	float fres = pow(1.0 - ndv, 2.4);

	float overhead_band = smoothstep(0.16, 0.78, wr.y) * (0.62 + 0.38 * smoothstep(0.22, 0.86, abs(sin(wr.x * 3.2 + wr.z * 2.1))));
	vec3 strip_col = vec3(0.78, 0.90, 1.0) * (overhead_band * (0.18 + 0.56 * fres));

	vec3 key_dir = normalize(vec3(0.45, 0.78, 0.42));
	vec3 hvec = normalize(key_dir + wv);
	float hdn = max(dot(wnf, hvec), 0.0);
	float spec_tight = pow(hdn, 140.0) * 1.10;
	float spec_broad = pow(hdn, 20.0) * 0.24;
	vec3 spec_col = vec3(1.0, 0.97, 0.92) * (spec_tight + spec_broad) * (0.42 + 0.58 * fres);

	float horizon_rim = pow(1.0 - abs(wr.y), 3.0) * 0.18 * (0.30 + 0.70 * fres);
	vec3 rim_col = vec3(0.52, 0.78, 1.0) * horizon_rim;

	ALBEDO = mix(vec3(0.06, 0.15, 0.23), vec3(0.24, 0.44, 0.62), fres * 0.65);
	EMISSION = strip_col + spec_col + rim_col + vec3(0.04, 0.10, 0.16) * fres;
	ROUGHNESS = 0.04;
	METALLIC = 0.18;
	SPECULAR = 0.90;
	CLEARCOAT = 1.0;
	CLEARCOAT_ROUGHNESS = 0.03;
	ALPHA = clamp(0.24 + fres * 0.44, 0.22, 0.72);
}
"""

const CURVED_COCKPIT_GLASS_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec4 tint_col : source_color = vec4(0.49, 0.72, 0.92, 1.0);
uniform vec3 sun_dir_local = vec3(0.42, 0.72, -0.52);
uniform vec4 sun_col : source_color = vec4(1.0, 0.95, 0.86, 1.0);
uniform vec4 sky_col : source_color = vec4(0.49, 0.72, 0.92, 1.0);
uniform vec4 dash_col : source_color = vec4(0.32, 0.88, 1.0, 1.0);
uniform vec4 muzzle_col : source_color = vec4(1.0, 0.24, 0.18, 1.0);
uniform float muzzle_int = 0.0;

varying vec3 v_pos;
varying vec3 v_norm;
varying vec3 v_view;

void vertex() {
	v_pos = VERTEX;
	v_norm = normalize(NORMAL);
	vec3 w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 w_cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 loc_vd = transpose(mat3(MODEL_MATRIX)) * (w_cam - w_pos);
	v_view = length(loc_vd) > 0.0001 ? normalize(loc_vd) : vec3(0.0, 0.0, -1.0);
}

void fragment() {
	vec3 N = normalize(v_norm);
	vec3 V = normalize(v_view);
	vec3 Nf = dot(N, V) >= 0.0 ? N : -N;
	float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
	vec3 R = reflect(-V, Nf);
	vec3 L = normalize(sun_dir_local);
	float sun_above = smoothstep(-0.30, 0.16, L.y);

	float fres = pow(1.0 - ndv, 2.55);
	vec2 eye_xy = v_pos.xy - vec2(0.0, 0.015);
	float fwd_proj = length(eye_xy / max(0.32, abs(v_pos.z + 0.08) + 0.30));
	float reticle_clear = mix(0.28, 1.0, smoothstep(0.10, 0.44, fwd_proj));

	float sky_grad = smoothstep(-0.35, 0.58, R.y);
	float curve_sweep = 0.72 + 0.28 * sin(v_pos.x * 6.4 - v_pos.z * 2.8 + R.x * 2.2);
	vec3 sky_refl = mix(sky_col.rgb * 0.22 + vec3(0.04, 0.06, 0.09), sky_col.rgb * 1.18, sky_grad) * curve_sweep;

	float sun_align = max(dot(R, L), 0.0);
	float tight_glint = pow(sun_align, 46.0) * 0.92;
	float curve_streak = pow(sun_align, 8.0) * 0.44;
	vec3 sun_refl = sun_col.rgb * (tight_glint + curve_streak) * (0.32 + 0.68 * fres) * sun_above;

	float dash_band = (1.0 - smoothstep(-0.18, 0.14, v_pos.y)) * smoothstep(0.12, 0.58, v_pos.z);
	float gauge_bars = 0.52 + 0.48 * sin(v_pos.x * 28.0) * cos(v_pos.y * 22.0 + v_pos.z * 11.0);
	vec3 dash_ghost = dash_col.rgb * (0.14 * dash_band * (0.32 + 0.68 * fres) * gauge_bars);

	float fwd_mask = smoothstep(-0.15, 0.72, v_pos.z);
	vec3 muzzle_refl = muzzle_col.rgb * (muzzle_int * (0.10 + 0.42 * fres) * fwd_mask);

	vec3 col = tint_col.rgb * (0.14 + 0.38 * fres) + sky_refl * (0.16 + 0.58 * fres) + sun_refl + dash_ghost + muzzle_refl;
	float alpha = clamp((0.032 + fres * 0.19 + (tight_glint * 0.34 + curve_streak * 0.24) * sun_above + muzzle_int * 0.08 * fwd_mask) * reticle_clear, 0.018, 0.36);
	ALBEDO = col;
	ALPHA = alpha;
}
"""

var _scene_cache: Dictionary = {}
var _pbr_tex_cache: Dictionary = {}
var _derived_norm_cache: Dictionary = {}
var _r7_a7_fallback_tex: Texture2D = null
var _brushed_metal_tex: Texture2D = null
var _aztec_detail_tex: Texture2D = null
var _eta2_interior_tex: Texture2D = null
var _ds_trench_shared_mat: StandardMaterial3D = null
var _ds_trench_shader_mat: ShaderMaterial = null
var _plasma_shader: Shader = null
var _plume_shader: Shader = null
var _arc_vent_shader: Shader = null
var _ext_canopy_glass_shader: Shader = null
var _curved_cockpit_glass_shader: Shader = null
var _metal_shader: Shader = null
var _metal_dbl_shader: Shader = null
var _aztec_shader: Shader = null
var _aztec_dbl_shader: Shader = null
var _executor_shader: Shader = null
var _ds_trench_shader: Shader = null
var _arch_weather_shader: Shader = null
var _arch_weather_dbl_shader: Shader = null
var _turbine_stator_shader: Shader = null
var _ext_canopy_glass_mat: Material = null
var _awing_mfd_tex: Texture2D = null

const HULL_MICRO_FIGHTER_NRM: String = "res://assets/vfx/hull_micro_detail_nrm.png"
const HULL_MICRO_FIGHTER_ALB: String = "res://assets/vfx/hull_micro_detail_alb.png"
const HULL_MICRO_CAP_NRM: String = "res://assets/vfx/hull_micro_detail_cap_nrm.png"
const HULL_MICRO_CAP_ALB: String = "res://assets/vfx/hull_micro_detail_cap_alb.png"
var _hull_micro_detail_cache: Dictionary = {}

# Measured stern capital engine nozzle layouts from FOTG_CAPITAL_ENGINES:
# Each entry: {"canon_m": float, "nozzles": Array[[x, y, z, r, inset]]} (inset = NAN uses r * 0.18).
const CAPITAL_ENGINE_NOZZLES: Dictionary = {
	"isd": {
		"canon_m": 360.0,
		"nozzles": [
			[0.0, -22.66, -168.8, 9.5, NAN],
			[-47.89, -22.66, -168.8, 9.5, NAN],
			[47.89, -22.66, -168.8, 9.5, NAN],
			[-24.63, -15.6, -166.2, 4.8, NAN],
			[24.63, -15.6, -166.2, 4.8, NAN],
			[-24.63, -29.72, -166.2, 4.8, NAN],
			[24.63, -29.72, -166.2, 4.8, NAN],
		],
	},
	"venator": {
		"canon_m": 350.0,
		"nozzles": [
			[-18.29, -27.46, -172.9, 6.5, NAN],
			[18.29, -27.46, -172.9, 6.5, NAN],
			[0.0, -21.2, -174.6, 1.9, NAN],
		],
	},
	"dreadnaught": {
		"canon_m": 245.0,
		"nozzles": [
			[-18.73, 3.35, -118.6, 5.0, NAN],
			[18.73, 3.35, -118.6, 5.0, NAN],
			[0.0, -15.77, -118.6, 3.15, NAN],
			[-10.81, -11.97, -118.6, 3.15, NAN],
			[10.81, -11.97, -118.6, 3.15, NAN],
		],
	},
	"homeone": {
		"canon_m": 300.0,
		"nozzles": [
			[11.08, -5.53, -145.0, 2.2, NAN],
			[-8.87, -5.53, -145.0, 2.2, NAN],
			[9.56, 4.95, -139.6, 2.4, NAN],
			[-7.35, 4.95, -139.6, 2.4, NAN],
		],
	},
	"mc75_profundity_aaa": {
		"canon_m": 300.0,
		"nozzles": [
			[-10.793, 43.595, -148.479, 2.86, NAN],
			[-3.932, 42.055, -148.479, 2.86, NAN],
			[3.932, 42.055, -148.479, 2.86, NAN],
			[10.793, 43.595, -148.479, 2.86, NAN],
		],
	},
	"mc80_homeone_aaa": {
		"canon_m": 300.0,
		"nozzles": [
			[0.0, 13.93, -140.508, 3.28, NAN],
			[-7.275, 2.959, -136.623, 1.92, NAN],
			[7.275, 2.959, -136.623, 1.92, NAN],
			[-5.715, -6.21, -126.126, 2.15, NAN],
			[5.715, -6.21, -126.126, 2.15, NAN],
			[-8.463, 11.924, -124.429, 1.46, NAN],
			[8.463, 11.924, -124.429, 1.46, NAN],
			[-13.649, -2.602, -122.196, 2.28, NAN],
			[13.649, -2.602, -122.196, 2.28, NAN],
		],
	},
	"mc95_cruiser_aaa": {
		"canon_m": 319.2,
		"nozzles": [
			[-18.498, 5.711, -147.83, 4.0, NAN],
			[-18.498, -15.118, -147.83, 4.0, NAN],
			[17.716, 5.711, -147.83, 4.0, NAN],
			[17.716, -15.118, -147.83, 4.0, NAN],
			[-36.237, -9.333, -107.466, 3.7, NAN],
			[35.455, -9.333, -107.466, 3.7, NAN],
			[-35.222, -1.602, -104.265, 3.4, NAN],
			[34.44, -1.602, -104.265, 3.4, NAN],
			[-42.484, -3.164, -102.547, 3.4, NAN],
			[41.702, -3.164, -102.547, 3.4, NAN],
		],
	},
	"nebulon_c_frigate_aaa": {
		"canon_m": 170.9,
		"nozzles": [
			[3.602, 27.158, -85.0, 1.65, NAN],
			[6.727, 32.398, -85.0, 1.65, NAN],
			[10.828, 27.112, -85.0, 1.65, NAN],
			[14.929, 32.398, -85.0, 1.65, NAN],
			[18.054, 27.158, -85.0, 1.65, NAN],
			[6.028, 14.136, -84.472, 1.25, NAN],
			[15.628, 14.136, -84.472, 1.25, NAN],
			[6.228, 10.346, -84.414, 1.20, NAN],
			[15.428, 10.346, -84.414, 1.20, NAN],
		],
	},
	"raider_corvette_aaa": {
		"canon_m": 149.5,
		"nozzles": [
			[0.0, -3.922, -64.125, 5.4, NAN],
			[-13.5, -3.884, -71.315, 1.62, NAN],
			[13.5, -3.884, -71.315, 1.62, NAN],
		],
	},
	"mc40": {
		"canon_m": 260.0,
		"nozzles": [
			[0.26, 1.2, -118.7, 3.4, NAN],
			[-8.5, -3.75, -117.1, 4.2, NAN],
			[8.5, -3.75, -117.1, 4.2, NAN],
			[-20.14, -2.8, -107.5, 2.9, NAN],
			[20.14, -2.8, -107.5, 2.9, NAN],
		],
	},
	"interdictor": {
		"canon_m": 310.0,
		"nozzles": [
			[0.0, -11.81, -154.9, 9.6, NAN],
			[-24.92, -11.78, -150.7, 5.3, NAN],
			[24.92, -11.78, -150.7, 5.3, NAN],
			[-46.6, -11.78, -150.2, 5.3, NAN],
			[46.6, -11.78, -150.2, 5.3, NAN],
		],
	},
	"arquitens": {
		"canon_m": 135.0,
		"nozzles": [
			[0.0, -2.91, -67.3, 4.3, NAN],
			[-19.82, -2.91, -67.3, 4.3, NAN],
			[19.82, -2.91, -67.3, 4.3, NAN],
		],
	},
	"nebulonb": {
		"canon_m": 175.0,
		"nozzles": [
			[-6.73, -0.67, -84.0, 2.6, NAN],
			[6.73, -0.67, -84.0, 2.6, NAN],
			[0.0, -4.79, -81.0, 2.4, NAN],
			[-8.0, 9.62, -86.0, 2.6, NAN],
			[8.0, 9.62, -86.0, 2.6, NAN],
			[-14.9, 9.62, -86.0, 2.6, NAN],
			[14.9, 9.62, -86.0, 2.6, NAN],
		],
	},
	"cr90": {
		"canon_m": 78.0,
		"nozzles": [
			[0.0, -0.6, -39.0, 1.9, -0.1],
			[-6.13, -0.6, -39.0, 1.9, -0.1],
			[6.13, -0.6, -39.0, 1.9, -0.1],
			[-3.04, 4.46, -39.0, 1.9, -0.1],
			[3.04, 4.46, -39.0, 1.9, -0.1],
			[-9.24, 4.46, -39.0, 1.9, -0.1],
			[9.24, 4.46, -39.0, 1.9, -0.1],
			[-3.04, -5.67, -39.0, 1.9, -0.1],
			[3.04, -5.67, -39.0, 1.9, -0.1],
			[-9.24, -5.67, -39.0, 1.9, -0.1],
			[9.24, -5.67, -39.0, 1.9, -0.1],
		],
	},
	"gr75": {
		"canon_m": 76.0,
		"nozzles": [
			[0.0, -4.523, -30.303, 1.005, NAN],
			[-3.697, -3.844, -28.127, 1.015, NAN],
			[3.697, -3.844, -28.127, 1.015, NAN],
			[-4.859, 0.247, -26.212, 0.800, NAN],
			[4.859, 0.247, -26.212, 0.800, NAN],
			[-3.301, 0.715, -27.390, 0.909, NAN],
			[3.301, 0.715, -27.390, 0.909, NAN],
		],
	},
	"munificent": {
		"canon_m": 260.0,
		"nozzles": [
			[-16.0, -2.0, -100.0, 6.2, NAN],
			[16.0, -2.0, -100.0, 6.2, NAN],
			[-30.0, -4.0, -96.0, 3.6, NAN],
			[30.0, -4.0, -96.0, 3.6, NAN],
		],
	},
	"gozanti": {
		"canon_m": 64.0,
		"nozzles": [
			[0.0, 0.2, -31.8, 2.3, NAN],
			[-6.2, -0.4, -31.6, 2.1, NAN],
			[6.2, -0.4, -31.6, 2.1, NAN],
		],
	},
	"executor": {
		"canon_m": 720.0,
		"nozzles": [
			[0.0, -7.0, -332.0, 4.0, NAN],
			[-15.5, -7.0, -330.0, 3.8, NAN],
			[15.5, -7.0, -330.0, 3.8, NAN],
			[-19.0, -9.8, -292.0, 3.8, NAN],
			[19.0, -9.8, -292.0, 3.8, NAN],
			[-33.5, -8.8, -292.0, 4.0, NAN],
			[33.5, -8.8, -292.0, 4.0, NAN],
			[-16.0, -14.2, -248.0, 3.6, NAN],
			[16.0, -14.2, -248.0, 3.6, NAN],
			[-31.5, -13.5, -248.0, 4.4, NAN],
			[31.5, -13.5, -248.0, 4.4, NAN],
			[-47.0, -12.8, -248.0, 3.8, NAN],
			[47.0, -12.8, -248.0, 3.8, NAN],
		],
	},
	"venator_republic": {
		"canon_m": 420.0,
		"nozzles": [
			[-23.1, -33.8, -201.0, 8.2, NAN],
			[23.1, -33.8, -201.0, 8.2, NAN],
			[-43.0, -25.7, -171.6, 6.2, NAN],
			[43.0, -25.7, -171.6, 6.2, NAN],
			[-19.2, -14.4, -165.0, 3.6, NAN],
			[19.2, -14.4, -165.0, 3.6, NAN],
			[-10.1, -29.0, -150.5, 3.6, NAN],
			[10.1, -29.0, -150.5, 3.6, NAN],
		],
	},
	"lucrehulk": {
		"canon_m": 400.0,
		"nozzles": [
			[0.0, -2.0, -199.0, 11.5, NAN],
			[-28.0, -2.0, -197.5, 9.8, NAN],
			[28.0, -2.0, -197.5, 9.8, NAN],
			[-52.0, -2.0, -194.5, 8.2, NAN],
			[52.0, -2.0, -194.5, 8.2, NAN],
		],
	},
	"sentinel_shuttle": {
		"canon_m": 38.0,
		"nozzles": [
			[-4.6, -5.3, -17.1, 1.85, NAN],
			[4.6, -5.3, -17.1, 1.85, NAN],
		],
	},
	"isd2_aaa": {
		"canon_m": 360.0,
		"nozzles": [
			[0.0, -22.02, -145.64, 9.2, NAN],
			[-26.01, -22.02, -145.64, 9.2, NAN],
			[26.01, -22.02, -145.64, 9.2, NAN],
			[-13.46, -14.68, -143.14, 4.6, NAN],
			[13.46, -14.68, -143.14, 4.6, NAN],
			[-13.46, -28.45, -143.14, 4.6, NAN],
			[13.46, -28.45, -143.14, 4.6, NAN],
		],
	},
	"mc80_liberty_aaa": {
		"canon_m": 300.0,
		"nozzles": [
			[0.0, -1.73, -148.5, 5.2, NAN],
			[-11.5, -1.73, -146.5, 3.6, NAN],
			[11.5, -1.73, -146.5, 3.6, NAN],
			[-20.5, -2.76, -144.0, 2.8, NAN],
			[20.5, -2.76, -144.0, 2.8, NAN],
		],
	},
	"cr90_aaa": {
		"canon_m": 78.0,
		"nozzles": [
			[0.0, -0.4, -37.5, 1.85, -0.1],
			[-5.8, -0.4, -37.5, 1.85, -0.1],
			[5.8, -0.4, -37.5, 1.85, -0.1],
			[-2.9, 4.2, -37.5, 1.85, -0.1],
			[2.9, 4.2, -37.5, 1.85, -0.1],
			[-8.7, 4.2, -37.5, 1.85, -0.1],
			[8.7, 4.2, -37.5, 1.85, -0.1],
			[-2.9, -5.0, -37.5, 1.85, -0.1],
			[2.9, -5.0, -37.5, 1.85, -0.1],
			[-8.7, -5.0, -37.5, 1.85, -0.1],
			[8.7, -5.0, -37.5, 1.85, -0.1],
		],
	},
	"arquitens_aaa": {
		"canon_m": 135.0,
		"nozzles": [
			[0.0, -2.04, -66.0, 4.4, NAN],
			[-17.51, -2.04, -66.0, 4.2, NAN],
			[17.51, -2.04, -66.0, 4.2, NAN],
		],
	},
	"dreadnaught_cruiser_aaa": {
		"canon_m": 245.0,
		"nozzles": [
			[-7.8, 3.8, -121.0, 3.6, NAN],
			[0.0, 3.8, -121.0, 3.6, NAN],
			[7.8, 3.8, -121.0, 3.6, NAN],
			[-7.8, -3.8, -121.0, 3.6, NAN],
			[0.0, -3.8, -121.0, 3.6, NAN],
			[7.8, -3.8, -121.0, 3.6, NAN],
		],
	},
	"malevolence_aaa": {
		"canon_m": 480.0,
		"nozzles": [
			[0.0, -4.5, -234.49, 9.5, NAN],
			[-19.5, -4.5, -232.49, 7.5, NAN],
			[19.5, -4.5, -232.49, 7.5, NAN],
			[-34.0, -6.0, -228.49, 5.5, NAN],
			[34.0, -6.0, -228.49, 5.5, NAN],
		],
	},
}

const HERO_SHIPS: Array[String] = [
	"falcon", "ghost", "eta2_anakin", "eta2_obiwan", "eta2_ahsoka",
	"eta2_mace", "eta2_yoda", "eta2_mustafar", "eta2_utapau", "delta7_plokoon",
	"firespray", "firespray_boba", "tie_advanced", "xwing_t70",
	"scimitar", "belbullab22", "moldycrow", "ravenclaw", "yt2400",
	"ebon_hawk", "punishing_one", "mist_hunter", "tie_interceptor_181",
	"tie_interceptor_royal", "gauntlet", "naboo_cruiser", "t6_shuttle",
	"mando_n1", "razor_crest", "fondor_haulcraft", "marauder_shuttle", "naboo_royal_j327"
]

const SHIPS: Dictionary = {
	"xwing": {"name": "T-65B X-Wing", "glb": "res://assets/fotg/x-wing.glb", "faction": "alliance", "speed": 124.0, "boost_speed": 228.0, "agility": 1.18, "roll_speed": 3.4, "fire_cd": 0.092, "heat_per_shot": 0.044, "barrels": 4, "hull": 140.0, "shield": 110.0, "laser": Color(1.0, 0.22, 0.16), "engine": Color(1.0, 0.18, 0.44), "extent": 12.5, "rot_y": 180.0, "eng_z": 0.506, "eng_r": 0.022, "eng_gain": 0.72, "engines": [[-0.102, 0.101], [0.102, 0.101], [-0.102, -0.101], [0.102, -0.101]], "abilities": ["repair", "boost", "torpedo"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[-0.4164, 0.1419, -0.1914], [0.4164, 0.1419, -0.1914], [-0.4164, -0.1419, -0.1914], [0.4164, -0.1419, -0.1914]]},
	"ywing": {"name": "BTL-A4 Y-Wing", "glb": "res://assets/fotg/y-wing.glb", "faction": "alliance", "speed": 104.0, "boost_speed": 188.0, "agility": 0.92, "roll_speed": 2.6, "fire_cd": 0.125, "heat_per_shot": 0.052, "barrels": 2, "hull": 210.0, "shield": 140.0, "laser": Color(1.0, 0.22, 0.16), "engine": Color(1.0, 0.46, 0.20), "extent": 16.2, "rot_y": 180.0, "eng_z": 0.290, "eng_r": 0.032, "engines": [[-0.208, -0.010], [0.208, -0.010]], "abilities": ["ion_cannon", "turret_overdrive", "torpedo"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.0253, -0.0141, -0.5000], [-0.0253, -0.0141, -0.5000]], "rear_turret": [0.0000, 0.0654, -0.2052], "dorsal_turret": [0.0000, 0.0654, -0.2052]},
	"awing": {"name": "RZ-1 A-Wing", "glb": "res://assets/fotg/a-wing.glb", "faction": "alliance", "speed": 154.0, "boost_speed": 268.0, "agility": 1.48, "roll_speed": 4.2, "fire_cd": 0.078, "heat_per_shot": 0.040, "barrels": 2, "hull": 100.0, "shield": 85.0, "laser": Color(1.0, 0.24, 0.18), "engine": Color(1.0, 0.34, 0.24), "extent": 9.6, "rot_y": 180.0, "eng_z": 0.486, "eng_r": 0.044, "engines": [[-0.157, -0.022], [0.157, -0.022]], "abilities": ["boost", "rapid_fire", "evade_jammer"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.3073, -0.0229, -0.1615], [-0.3073, -0.0229, -0.1615]]},
	"snowspeeder": {"name": "T-47 Snowspeeder", "glb": "res://assets/fotg/snowspeeder.glb", "faction": "alliance", "speed": 116.0, "boost_speed": 208.0, "agility": 1.24, "roll_speed": 3.5, "fire_cd": 0.095, "heat_per_shot": 0.040, "barrels": 2, "hull": 115.0, "shield": 55.0, "laser": Color(1.0, 0.24, 0.16), "engine": Color(1.0, 0.56, 0.22), "extent": 5.4, "rot_y": 180.0, "eng_z": 0.442, "eng_r": 0.024, "subtle_plume": true, "eng_gain": 0.68, "engines": [[-0.245, 0.016], [0.245, 0.016]], "abilities": ["tow_cable", "boost", "rapid_fire"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.2022, 0.0128, -0.5000], [-0.2022, 0.0128, -0.5000]]},
	"cloud_car": {"name": "Bespin Cloud Car", "glb": "res://assets/fotg/cloud_car.glb", "faction": "alliance", "speed": 122.0, "boost_speed": 218.0, "agility": 1.26, "roll_speed": 3.6, "fire_cd": 0.096, "heat_per_shot": 0.042, "barrels": 2, "hull": 125.0, "shield": 75.0, "laser": Color(1.0, 0.42, 0.18), "engine": Color(0.14, 0.76, 1.0), "extent": 8.0, "rot_y": 180.0, "eng_shape": "bar", "eng_z": 0.3767, "eng_w": 0.1297, "eng_h": 0.0181, "subtle_plume": true, "eng_gain": 0.58, "engines": [[0.0, -0.0775], [0.0, -0.1105]], "abilities": ["evade_jammer", "boost", "rapid_fire"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.4293, -0.0535, -0.2741], [-0.4293, -0.0535, -0.2741]]},
	"arc170": {"name": "ARC-170 Starfighter", "glb": "res://assets/fotg/arc170.glb", "faction": "alliance", "speed": 122.0, "boost_speed": 222.0, "agility": 1.08, "roll_speed": 3.1, "fire_cd": 0.102, "heat_per_shot": 0.045, "barrels": 2, "hull": 185.0, "shield": 130.0, "laser": Color(0.22, 0.74, 1.0), "engine": Color(1.0, 0.16, 0.48), "extent": 16.5, "rot_y": 180.0, "eng_z": 0.262, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.56, "engines": [[-0.092, -0.018], [0.092, -0.018]], "abilities": ["turret_overdrive", "boost", "torpedo"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[-0.4651, -0.1017, -0.2975], [0.4651, -0.1017, -0.2975]], "rear_turret": [0.0000, -0.0023, 0.2975]},
	"n1": {"name": "Naboo N-1 Starfighter", "glb": "res://assets/fotg/n-1.glb", "faction": "alliance", "speed": 146.0, "boost_speed": 264.0, "agility": 1.50, "roll_speed": 4.2, "fire_cd": 0.076, "heat_per_shot": 0.038, "barrels": 2, "hull": 120.0, "shield": 95.0, "laser": Color(0.24, 1.0, 0.42), "engine": Color(0.28, 0.84, 1.0), "extent": 11.0, "rot_y": 180.0, "eng_z": -0.188, "eng_r": 0.016, "subtle_plume": true, "eng_gain": 0.58, "engines": [[-0.250, -0.029], [0.250, -0.029]], "abilities": ["boost", "shield_overcharge", "torpedo"], "era": "clone_wars", "pbr_profile": "chrome", "cannons": [[0.0370, 0.0022, -0.4560], [-0.0370, 0.0022, -0.4560]]},
	"laat": {"name": "LAAT/i Gunship", "glb": "res://assets/fotg/laat.glb", "faction": "alliance", "speed": 106.0, "boost_speed": 196.0, "agility": 0.96, "roll_speed": 2.6, "fire_cd": 0.105, "heat_per_shot": 0.040, "barrels": 4, "hull": 265.0, "shield": 135.0, "laser": Color(0.24, 1.0, 0.36), "engine": Color(0.36, 0.88, 1.0), "extent": 17.5, "rot_y": 180.0, "eng_z": 0.415, "eng_r": 0.025, "subtle_plume": true, "eng_gain": 0.65, "engines": [[-0.084, 0.148], [0.084, 0.148]], "abilities": ["missile_ripple", "beam", "repair"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.0382, -0.1282, -0.4563], [-0.0382, -0.1282, -0.4563], [0.4318, -0.0546, 0.0803], [-0.4318, -0.0546, 0.0803]], "torpedo_ports": [[0.0757, 0.1468, -0.1611], [-0.0757, 0.1468, -0.1611]], "rear_turret": [0.0000, -0.0321, 0.4563], "rear_turret_barrels": 1, "dorsal_turret": [0.4318, -0.0546, 0.0803]},
	"eta2_anakin": {"name": "Eta-2 Anakin", "glb": "res://assets/fotg/eta2_anakin.glb", "faction": "alliance", "speed": 148.0, "hull": 115.0, "shield": 95.0, "laser": Color(0.24, 1.0, 0.42), "engine": Color(0.32, 0.86, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_z": 0.495, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines": [[-0.056, 0.046], [0.056, 0.046]], "abilities": ["force_reflex", "repair", "boost"], "barrels": 4, "era": "clone_wars", "pbr_profile": "jedi_pbr", "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]]},
	"tie_fighter": {"name": "TIE/ln Fighter", "glb": "res://assets/fotg/tie-fighter.glb", "faction": "empire", "speed": 128.0, "hull": 95.0, "shield": 45.0, "laser": Color(0.24, 1.0, 0.28), "engine": Color(0.76, 0.90, 1.0), "extent": 7.4, "rot_y": 180.0, "eng_z": 0.152, "eng_r": 0.013, "subtle_plume": true, "eng_gain": 0.55, "engines": [[-0.044, 0.004], [0.044, 0.004]], "abilities": ["boost", "rapid_fire", "evade_jammer"], "barrels": 2, "era": "gcw", "pbr_profile": "anodized", "cannons": [[0.0474, -0.0981, -0.1239], [-0.0474, -0.0981, -0.1239]]},
	"tie_interceptor": {"name": "TIE/in Interceptor", "glb": "res://assets/fotg/tie-interceptor.glb", "faction": "empire", "speed": 144.0, "hull": 95.0, "shield": 55.0, "laser": Color(0.24, 1.0, 0.28), "engine": Color(0.28, 0.78, 1.0), "extent": 9.6, "rot_y": 180.0, "eng_z": 0.348, "eng_r": 0.010, "subtle_plume": true, "eng_gain": 0.44, "engines": [[-0.042, 0.005], [0.042, 0.005]], "abilities": ["boost", "rapid_fire", "evade_jammer"], "barrels": 4, "era": "gcw", "pbr_profile": "anodized", "cannons": [[-0.314, 0.107, -0.50], [0.314, -0.107, -0.50], [0.314, 0.107, -0.50], [-0.314, -0.107, -0.50]]},
	"vulture": {"name": "Vulture Droid", "glb": "res://assets/fotg/vulture.glb", "faction": "empire", "speed": 130.0, "hull": 95.0, "shield": 40.0, "laser": Color(1.0, 0.18, 0.14), "engine": Color(0.62, 0.10, 1.0), "extent": 6.9, "rot_y": 180.0, "eng_shape": "bar", "eng_z": 0.318, "eng_w": 0.054, "eng_h": 0.016, "subtle_plume": true, "eng_gain": 0.65, "engines": [[-0.124, 0.002], [0.124, 0.002]], "abilities": ["evade_jammer", "boost", "rapid_fire"], "barrels": 2, "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.2319, 0.0416, -0.5000], [-0.2319, 0.0416, -0.5000]]},
	"tridroid": {"name": "Droid Tri-Fighter", "glb": "res://assets/fotg/tridroid.glb", "faction": "empire", "speed": 140.0, "hull": 105.0, "shield": 55.0, "laser": Color(1.0, 0.18, 0.14), "engine": Color(1.0, 0.42, 0.20), "extent": 5.8, "rot_y": 180.0, "eng_z": 0.428, "eng_r": 0.024, "engines": [[0.0, 0.021], [-0.088, -0.132], [0.088, -0.132]], "abilities": ["rapid_fire", "evade_jammer", "missile_ripple"], "barrels": 4, "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.0, -0.0811, -0.4993], [0.0, 0.2065, -0.3067], [0.2528, -0.23, -0.3067], [-0.2528, -0.23, -0.3067]]},
	"bwing": {"name": "A/SF-01 B-Wing", "glb": "res://assets/fotg/b-wing.glb", "faction": "alliance", "speed": 104.0, "hull": 195.0, "shield": 130.0, "laser": Color(1.0, 0.22, 0.16), "engine": Color(1.0, 0.36, 0.44), "extent": 16.9, "rot_y": 180.0, "eng_z": 0.196, "eng_r": 0.022, "engines": [[-0.031, 0.254], [0.031, 0.254], [-0.031, 0.180], [0.031, 0.180]], "abilities": ["beam", "ion_cannon", "shield_overcharge"], "barrels": 3, "era": "gcw", "pbr_profile": "weathered", "cannons": [[-0.0198, -0.4615, -0.1956], [0.3160, 0.1391, -0.1909], [-0.3167, 0.1403, -0.1910]]},
	"uwing": {"name": "UT-60D U-Wing", "glb": "res://assets/fotg/u-wing.glb", "faction": "alliance", "speed": 110.0, "hull": 210.0, "shield": 120.0, "laser": Color(1.0, 0.24, 0.16), "engine": Color(0.16, 0.76, 1.0), "extent": 19.5, "rot_y": 180.0, "eng_z": 0.122, "eng_r": 0.020, "eng_gain": 0.92, "engines": [[-0.093, 0.021], [0.093, 0.021], [-0.093, -0.020], [0.093, -0.020]], "abilities": ["missile_ripple", "turret_overdrive", "shield_overcharge"], "barrels": 2, "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.0224, 0.0054, -0.3418], [-0.0224, 0.0054, -0.3418]], "rear_turret": [0.0000, -0.0046, 0.0370], "dorsal_turret": [0.0000, 0.0343, -0.1530]},
	"falcon": {"name": "Millennium Falcon", "glb": "res://assets/og/falcon_aaa.glb", "faction": "alliance", "speed": 126.0, "hull": 290.0, "shield": 180.0, "laser": Color(1.0, 0.22, 0.16), "engine": Color(0.18, 0.78, 1.0), "extent": 26.0, "rot_y": 180.0, "eng_shape": "arc", "arc_radius": 0.365, "arc_center_z": 0.133, "arc_y": -0.016, "arc_half_deg": 48.0, "arc_h": 0.030, "eng_gain": 0.72, "abilities": ["turret_overdrive", "shield_overcharge", "boost"], "barrels": 4, "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.0221, 0.0929, -0.0904], [-0.0222, 0.0929, -0.0904], [0.0221, -0.0931, -0.0904], [-0.0222, -0.0931, -0.0904]], "rear_turret": [0.0000, -0.1056, 0.0821], "dorsal_turret": [0.0000, 0.0950, 0.0620]},
	"v19": {"name": "V-19 Torrent", "glb": "res://assets/fotg/v19.glb", "faction": "alliance", "speed": 124.0, "hull": 125.0, "shield": 75.0, "laser": Color(0.24, 0.76, 1.0), "engine": Color(0.30, 0.82, 1.0), "extent": 11.5, "rot_y": 180.0, "eng_z": 0.296, "eng_r": 0.026, "engines": [[-0.161, 0.175], [0.161, 0.175]], "abilities": ["missile_ripple", "boost", "evade_jammer"], "barrels": 2, "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[-0.4872, -0.0859, -0.2944], [0.4872, -0.0859, -0.2944]]},
	"vwing": {"name": "Alpha-3 V-Wing", "glb": "res://assets/fotg/v-wing.glb", "faction": "alliance", "speed": 140.0, "hull": 105.0, "shield": 75.0, "laser": Color(0.26, 0.78, 1.0), "engine": Color(0.32, 0.84, 1.0), "extent": 7.9, "rot_y": 180.0, "eng_z": 0.468, "eng_r": 0.025, "engines": [[0.0, -0.002], [0.0, 0.101]], "abilities": ["boost", "rapid_fire", "evade_jammer"], "barrels": 2, "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.1742, 0.0258, 0.0108], [-0.1742, 0.0258, 0.0108]]},
	"eta2_obiwan": {"name": "Eta-2 Obi-Wan", "glb": "res://assets/fotg/eta2_obiwan.glb", "faction": "alliance", "speed": 146.0, "hull": 115.0, "shield": 95.0, "laser": Color(0.24, 1.0, 0.42), "engine": Color(0.32, 0.86, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_z": 0.495, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines": [[-0.056, 0.046], [0.056, 0.046]], "abilities": ["force_reflex", "repair", "boost"], "barrels": 4, "era": "clone_wars", "pbr_profile": "jedi_pbr", "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]]},
	"tie_bomber": {"name": "TIE/sa Bomber", "glb": "res://assets/fotg/tie-bomber.glb", "faction": "empire", "speed": 98.0, "hull": 185.0, "shield": 55.0, "laser": Color(0.24, 1.0, 0.28), "engine": Color(0.76, 0.90, 1.0), "extent": 9.8, "rot_y": 180.0, "eng_z": 0.222, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.68, "engines": [[-0.170, 0.0], [0.170, 0.0]], "abilities": ["torpedo", "ion_cannon", "missile_ripple"], "barrels": 2, "era": "gcw", "pbr_profile": "anodized", "cannons": [[0.1702, -0.0250, -0.3512], [-0.1427, -0.0250, -0.3331]]},
	"tie_defender": {"name": "TIE/d Defender", "glb": "res://assets/fotg/tie-defender.glb", "faction": "empire", "speed": 152.0, "hull": 145.0, "shield": 115.0, "laser": Color(0.24, 1.0, 0.28), "engine": Color(0.76, 0.90, 1.0), "extent": 9.6, "rot_y": 180.0, "eng_z": 0.272, "eng_r": 0.015, "subtle_plume": true, "eng_gain": 0.60, "engines": [[-0.038, 0.010], [0.038, 0.010]], "abilities": ["shield_overcharge", "ion_cannon", "boost"], "barrels": 6, "era": "gcw", "pbr_profile": "anodized", "cannons": [[0.0937, 0.3103, -0.5000], [-0.0937, 0.3103, -0.5000], [0.3087, -0.0633, -0.5000], [-0.3087, -0.0633, -0.5000], [0.2155, -0.2252, -0.5000], [-0.2155, -0.2252, -0.5000]]},
	"gauntlet": {"name": "Mandalorian Gauntlet", "glb": "res://assets/og/gauntlet.glb", "faction": "alliance", "speed": 134.0, "boost_speed": 244.0, "agility": 1.32, "roll_speed": 3.8, "fire_cd": 0.088, "heat_per_shot": 0.042, "barrels": 2, "hull": 175.0, "shield": 115.0, "laser": Color(0.24, 0.82, 1.0), "engine": Color(0.26, 0.84, 1.0), "extent": 16.5, "rot_y": 180.0, "eng_shape": "bar", "eng_z": 0.44, "eng_w": 0.11, "eng_h": 0.022, "subtle_plume": true, "eng_gain": 0.56, "engines": [[-0.14, 0.0], [0.14, 0.0]], "abilities": ["shield_overcharge", "missile_ripple", "boost"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.0964, -0.0008, -0.4751], [-0.0964, -0.0008, -0.4751]]},
	"firespray": {"name": "Jango Fett's Firespray", "glb": "res://assets/fotg/firespray.glb", "faction": "alliance", "speed": 124.0, "boost_speed": 224.0, "agility": 1.18, "roll_speed": 3.3, "fire_cd": 0.095, "heat_per_shot": 0.042, "barrels": 2, "hull": 215.0, "shield": 135.0, "laser": Color(0.24, 1.0, 0.38), "engine": Color(0.28, 0.86, 1.0), "extent": 21.5, "rot_y": 180.0, "eng_shape": "round", "eng_r": 0.038, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.087, 0.060, 0.138], [0.087, 0.060, 0.138]], "abilities": ["seismic", "missile_ripple", "boost"], "era": "clone_wars", "pbr_profile": "weathered", "cannons": [[0.022, -0.432, -0.222], [-0.022, -0.432, -0.222]]},
	"firespray_boba": {"name": "Boba Fett's Firespray", "glb": "res://assets/fotg/firespray_boba.glb", "faction": "empire", "speed": 126.0, "boost_speed": 228.0, "agility": 1.20, "roll_speed": 3.35, "fire_cd": 0.092, "heat_per_shot": 0.042, "barrels": 2, "hull": 220.0, "shield": 140.0, "laser": Color(0.24, 1.0, 0.38), "engine": Color(0.28, 0.86, 1.0), "extent": 21.5, "rot_y": 180.0, "eng_shape": "round", "eng_r": 0.038, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.087, 0.060, 0.138], [0.087, 0.060, 0.138]], "abilities": ["seismic", "missile_ripple", "boost"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[0.022, -0.432, -0.222], [-0.022, -0.432, -0.222]]},
	"delta7": {"name": "Delta-7 Aethersprite", "glb": "res://assets/fotg/delta7.glb", "faction": "alliance", "speed": 146.0, "boost_speed": 262.0, "agility": 1.48, "roll_speed": 4.2, "fire_cd": 0.078, "heat_per_shot": 0.038, "barrels": 2, "hull": 115.0, "shield": 95.0, "laser": Color(0.24, 1.0, 0.42), "engine": Color(0.32, 0.86, 1.0), "extent": 8.2, "rot_y": 180.0, "eng_z": 0.348, "eng_r": 0.026, "subtle_plume": true, "eng_gain": 0.62, "engines": [[-0.072, -0.044], [0.072, -0.044]], "abilities": ["force_reflex", "repair", "boost"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.0806, -0.0270, -0.2801], [-0.0806, -0.0270, -0.2801]]},
	"delta7_plokoon": {"name": "Delta-7A Plo Koon", "glb": "res://assets/fotg/delta7_plokoon.glb", "faction": "alliance", "speed": 149.0, "boost_speed": 268.0, "agility": 1.56, "roll_speed": 4.35, "fire_cd": 0.075, "heat_per_shot": 0.036, "barrels": 2, "hull": 122.0, "shield": 105.0, "laser": Color(0.24, 1.0, 0.42), "engine": Color(0.32, 0.86, 1.0), "extent": 8.2, "rot_y": 180.0, "eng_r": 0.0341, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[0.0712, -0.0445, 0.3416], [-0.0712, -0.0445, 0.3416]], "abilities": ["force_reflex", "repair", "boost"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.0806, -0.0313, -0.2801], [-0.0806, -0.0313, -0.2801]]},
	"btlb_ywing": {"name": "BTL-B Republic Y-Wing", "glb": "res://assets/og/btlb_ywing.glb", "faction": "alliance", "speed": 106.0, "boost_speed": 192.0, "agility": 0.94, "roll_speed": 2.7, "fire_cd": 0.118, "heat_per_shot": 0.050, "barrels": 2, "hull": 215.0, "shield": 145.0, "laser": Color(0.24, 0.78, 1.0), "engine": Color(1.0, 0.50, 0.22), "extent": 16.2, "rot_y": 180.0, "eng_z": 0.500, "eng_r": 0.030, "engines": [[-0.1709, -0.0124], [0.1709, -0.0124]], "abilities": ["ion_cannon", "turret_overdrive", "torpedo"], "era": "clone_wars", "pbr_profile": "weathered", "cannons": [[-0.0218, -0.0071, -0.500], [0.0218, -0.0071, -0.500]], "rear_turret": [0.0000, 0.0556, -0.2575], "dorsal_turret": [0.0000, 0.0556, -0.2575]},
	"z95": {"name": "Z-95 Headhunter", "glb": "res://assets/fotg/z-95.glb", "faction": "alliance", "speed": 128.0, "boost_speed": 232.0, "agility": 1.22, "roll_speed": 3.5, "fire_cd": 0.090, "heat_per_shot": 0.042, "barrels": 2, "hull": 135.0, "shield": 95.0, "laser": Color(0.24, 0.76, 1.0), "engine": Color(1.0, 0.24, 0.46), "extent": 11.8, "rot_y": 180.0, "eng_z": 0.498, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.62, "engines": [[-0.126, 0.036], [0.126, 0.036], [-0.126, -0.058], [0.126, -0.058]], "abilities": ["rapid_fire", "boost", "torpedo"], "era": "clone_wars", "pbr_profile": "weathered", "cannons": [[0.3982, 0.0105, -0.2412], [-0.3982, 0.0105, -0.2412]]},
	"ghost": {"name": "VCX-100 Ghost", "glb": "res://assets/fotg/ghost_vcx100.glb", "faction": "alliance", "speed": 116.0, "boost_speed": 216.0, "agility": 1.02, "roll_speed": 2.7, "fire_cd": 0.096, "heat_per_shot": 0.040, "barrels": 4, "hull": 295.0, "shield": 190.0, "laser": Color(1.0, 0.26, 0.16), "engine": Color(0.26, 0.84, 1.0), "extent": 28.0, "rot_y": 180.0, "eng_r": 0.026, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[-0.060, 0.030, 0.500], [0.060, 0.030, 0.500], [-0.030, -0.036, 0.452], [0.030, -0.036, 0.452]], "abilities": ["turret_overdrive", "shield_overcharge", "boost"], "era": "gcw", "pbr_profile": "weathered", "cannons": [[-0.0169, -0.0240, -0.4815], [0.0169, -0.0240, -0.4815], [-0.0140, 0.1537, -0.0609], [0.0140, 0.1537, -0.0609]], "rear_turret": [0.0000, -0.0020, 0.4488], "dorsal_turret": [0.0000, 0.1537, -0.0609]},
	"umbaran_fighter": {"name": "Umbaran Starfighter", "glb": "res://assets/og/umbaran_fighter.glb", "faction": "empire", "speed": 144.0, "boost_speed": 258.0, "agility": 1.44, "roll_speed": 4.1, "fire_cd": 0.082, "heat_per_shot": 0.038, "barrels": 2, "hull": 120.0, "shield": 90.0, "laser": Color(0.32, 0.96, 1.0), "engine": Color(0.28, 0.92, 1.0), "extent": 10.2, "rot_y": 180.0, "eng_z": 0.320, "eng_r": 0.026, "subtle_plume": true, "eng_gain": 0.62, "engines": [[0.0, 0.282]], "abilities": ["evade_jammer", "ion_cannon", "rapid_fire"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.2271, -0.2164, -0.0950], [-0.2271, -0.2164, -0.0950]]},
	"hyena": {"name": "Hyena Droid Bomber", "glb": "res://assets/fotg/hyena.glb", "faction": "empire", "speed": 104.0, "boost_speed": 188.0, "agility": 0.96, "roll_speed": 2.8, "fire_cd": 0.115, "heat_per_shot": 0.048, "barrels": 2, "hull": 170.0, "shield": 55.0, "laser": Color(1.0, 0.20, 0.14), "engine": Color(0.68, 0.18, 1.0), "extent": 11.2, "rot_y": 180.0, "eng_z": 0.408, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.62, "engines": [[-0.104, 0.012], [0.104, 0.012]], "abilities": ["torpedo", "ion_cannon", "missile_ripple"], "era": "clone_wars", "pbr_profile": "alloy", "cannons": [[0.3354, 0.0415, -0.5000], [-0.3364, 0.0390, -0.4967]]},
	"xwing_t70": {"name": "Black One T-70 X-Wing", "glb": "res://assets/og/xwing_t70_poe.glb", "faction": "alliance", "era": "sequel", "speed": 144.8, "boost_speed": 278.0, "agility": 1.34, "roll_speed": 3.4, "fire_cd": 0.08, "heat_per_shot": 0.038, "barrels": 4, "hull": 147.2, "shield": 135.0, "laser": Color(1.00, 0.29, 0.16), "engine": Color(1.0, 0.34, 0.14), "extent": 12.8, "rot_y": 180.0, "eng_r": 0.0245, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.1361, 0.0772, 0.500], [0.1361, 0.0772, 0.500], [-0.1361, -0.0780, 0.500], [0.1361, -0.0780, 0.500]], "cannons": [[-0.4308, 0.1389, -0.0937], [0.4308, 0.1389, -0.0937], [-0.4308, -0.1397, -0.0937], [0.4308, -0.1397, -0.0937]], "pbr_profile": "weathered", "abilities": ["shield_overcharge", "boost", "torpedo"]},
	"xwing_t70_blue": {"name": "Resistance T-70 X-Wing", "glb": "res://assets/og/xwing_t70_blue.glb", "faction": "alliance", "era": "sequel", "speed": 134.0, "boost_speed": 252.0, "agility": 1.24, "roll_speed": 3.4, "fire_cd": 0.088, "heat_per_shot": 0.042, "barrels": 4, "hull": 145.0, "shield": 120.0, "laser": Color(1.00, 0.24, 0.16), "engine": Color(1.0, 0.32, 0.42), "extent": 12.8, "rot_y": 180.0, "eng_r": 0.0245, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.1361, 0.0772, 0.500], [0.1361, 0.0772, 0.500], [-0.1361, -0.0780, 0.500], [0.1361, -0.0780, 0.500]], "cannons": [[-0.4308, 0.1389, -0.0937], [0.4308, 0.1389, -0.0937], [-0.4308, -0.1397, -0.0937], [0.4308, -0.1397, -0.0937]], "pbr_profile": "weathered", "abilities": ["repair", "boost", "torpedo"]},
	"xwing_t70_orange": {"name": "Resistance Orange T-70 X-Wing", "glb": "res://assets/og/xwing_t70_orange.glb", "faction": "alliance", "era": "sequel", "speed": 136.0, "boost_speed": 256.0, "agility": 1.26, "roll_speed": 3.4, "fire_cd": 0.086, "heat_per_shot": 0.041, "barrels": 4, "hull": 146.0, "shield": 122.0, "laser": Color(1.00, 0.25, 0.16), "engine": Color(1.0, 0.36, 0.22), "extent": 12.8, "rot_y": 180.0, "eng_r": 0.0245, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.1361, 0.0772, 0.500], [0.1361, 0.0772, 0.500], [-0.1361, -0.0780, 0.500], [0.1361, -0.0780, 0.500]], "cannons": [[-0.4308, 0.1389, -0.0937], [0.4308, 0.1389, -0.0937], [-0.4308, -0.1397, -0.0937], [0.4308, -0.1397, -0.0937]], "pbr_profile": "weathered", "abilities": ["repair", "boost", "torpedo"]},
	"ewing": {"name": "E-Wing Escort", "glb": "res://assets/fotg/e-wing.glb", "faction": "alliance", "era": "gcw", "speed": 140.0, "boost_speed": 268.0, "agility": 1.32, "roll_speed": 3.4, "fire_cd": 0.082, "heat_per_shot": 0.04, "barrels": 3, "hull": 140.3, "shield": 126.0, "laser": Color(1.00, 0.28, 0.24), "engine": Color(1.0, 0.30, 0.42), "extent": 11.4, "rot_y": 180.0, "eng_r": 0.028, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[0.261, -0.082, 0.448], [-0.261, -0.082, 0.448]], "cannons": [[0.3144, -0.0675, -0.0682], [-0.3144, -0.0675, -0.0682], [0.0000, 0.1242, -0.0965]], "pbr_profile": "weathered", "abilities": ["shield_overcharge", "rapid_fire", "torpedo"]},
	"ravenclaw": {"name": "Raven's Claw", "glb": "res://assets/fotg/ravenclaw.glb", "faction": "alliance", "era": "gcw", "speed": 139.6, "boost_speed": 274.0, "agility": 1.18, "roll_speed": 3.4, "fire_cd": 0.095, "heat_per_shot": 0.038, "barrels": 2, "hull": 224.2, "shield": 185.0, "laser": Color(1.00, 0.30, 0.22), "engine": Color(0.28, 0.84, 1.0), "extent": 17.5, "rot_y": 180.0, "eng_r": 0.032, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.2029, 0.0023, 0.4714], [-0.2029, 0.0023, 0.4714]], "cannons": [[0.1520, 0.0159, -0.1238], [-0.1521, 0.0159, -0.1238]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "boost", "ion_cannon"], "rear_turret": [0.0000, 0.0607, 0.3909], "dorsal_turret": [0.0000, 0.0616, 0.2462]},
	"lambda": {"name": "Lambda T-4a Shuttle", "glb": "res://assets/fotg/lambda.glb", "faction": "empire", "era": "gcw", "speed": 98.6, "boost_speed": 198.0, "agility": 0.8, "roll_speed": 3.4, "fire_cd": 0.118, "heat_per_shot": 0.042, "barrels": 2, "hull": 235.7, "shield": 180.0, "laser": Color(0.24, 1.00, 0.36), "engine": Color(0.24, 0.82, 1.0), "extent": 20.0, "rot_y": 180.0, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.72, "engines3d": [[0.062, -0.072, 0.218], [-0.062, -0.072, 0.218]], "cannons": [[0.1458, -0.1025, -0.1367], [-0.1458, -0.1025, -0.1367]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "evade_jammer"], "rear_turret": [0.0000, 0.0440, 0.2724]},
	"tie_phantom": {"name": "TIE/ph Phantom", "glb": "res://assets/fotg/tie-phantom.glb", "faction": "empire", "era": "gcw", "speed": 154.0, "boost_speed": 290.0, "agility": 1.5, "roll_speed": 3.4, "fire_cd": 0.068, "heat_per_shot": 0.036, "barrels": 3, "hull": 128.8, "shield": 95.0, "laser": Color(0.24, 1.00, 0.36), "engine": Color(0.32, 0.84, 1.0), "extent": 11.4, "rot_y": 180.0, "eng_r": 0.014, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[-0.1076, -0.052, 0.5], [-0.0, -0.2389, 0.5], [0.1076, -0.052, 0.5]], "cannons": [[-0.2010, -0.2307, -0.5000], [0.2011, -0.2306, -0.5000], [0.0000, 0.1173, -0.5000]], "pbr_profile": "anodized", "abilities": ["cloak", "boost", "rapid_fire"]},
	"tie_avenger": {"name": "TIE/ad Avenger", "glb": "res://assets/fotg/tie-avenger.glb", "faction": "empire", "era": "gcw", "speed": 148.2, "boost_speed": 284.0, "agility": 1.48, "roll_speed": 3.15, "fire_cd": 0.072, "heat_per_shot": 0.035, "barrels": 4, "hull": 131.1, "shield": 112.0, "laser": Color(0.24, 1.00, 0.36), "engine": Color(0.76, 0.90, 1.0), "extent": 9.6, "rot_y": 180.0, "eng_r": 0.0179, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0674, 0.0053, 0.3904], [-0.0674, 0.0053, 0.3904]], "cannons": [[0.2476, 0.0738, -0.5000], [-0.2476, 0.0738, -0.5000], [0.2476, -0.0738, -0.5000], [-0.2476, -0.0738, -0.5000]], "pbr_profile": "anodized", "abilities": ["shield_overcharge", "boost", "missile_ripple"]},
	"tie_advanced": {"name": "TIE/x1 Advanced", "glb": "res://assets/fotg/tie_advanced.glb", "faction": "empire", "era": "gcw", "speed": 143.2, "boost_speed": 274.0, "agility": 1.4, "roll_speed": 3.4, "fire_cd": 0.07, "heat_per_shot": 0.034, "barrels": 2, "hull": 120.7, "shield": 60.0, "laser": Color(0.24, 1.00, 0.36), "engine": Color(0.76, 0.90, 1.0), "extent": 9.2, "rot_y": 180.0, "eng_r": 0.021, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[0.056, 0.0, 0.358], [-0.056, 0.0, 0.358]], "cannons": [[0.0457, -0.1178, -0.3379], [-0.0457, -0.1178, -0.3379]], "pbr_profile": "anodized", "abilities": ["shield_overcharge", "rapid_fire", "torpedo"]},
	"sentinel_shuttle": {"name": "Sentinel Shuttle", "glb": "res://assets/fotg/sentinel_shuttle.glb", "faction": "empire", "era": "gcw", "speed": 98.6, "boost_speed": 198.0, "agility": 0.8, "roll_speed": 3.4, "fire_cd": 0.118, "heat_per_shot": 0.042, "barrels": 2, "hull": 235.7, "shield": 180.0, "laser": Color(0.24, 1.00, 0.36), "engine": Color(0.26, 0.84, 1.0), "extent": 25.0, "rot_y": 180.0, "eng_r": 0.024, "subtle_plume": true, "eng_gain": 0.72, "engines3d": [[0.068, -0.124, 0.398], [-0.068, -0.124, 0.398]], "cannons": [[0.1800, -0.1400, -0.2438], [-0.1800, -0.1400, -0.2438]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "evade_jammer"], "rear_turret": [0.0000, -0.1123, 0.3930]},
	"delta7b": {"name": "Delta-7B Aethersprite", "glb": "res://assets/fotg/delta7b.glb", "faction": "alliance", "era": "clone_wars", "speed": 153.0, "boost_speed": 290.0, "agility": 1.78, "roll_speed": 4.55, "fire_cd": 0.072, "heat_per_shot": 0.035, "barrels": 2, "hull": 126.5, "shield": 118.0, "laser": Color(0.28, 1.00, 0.45), "engine": Color(0.32, 0.86, 1.0), "extent": 8.2, "rot_y": 180.0, "eng_r": 0.0288, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[0.0644, -0.0471, 0.3003], [-0.0644, -0.0471, 0.3003]], "cannons": [[0.0878, -0.0460, -0.2303], [-0.0878, -0.0460, -0.2303]], "pbr_profile": "alloy", "abilities": ["force_reflex", "repair", "boost"]},
	"eta2_yoda": {"name": "Eta-2 Yoda", "glb": "res://assets/fotg/eta2_yoda.glb", "faction": "alliance", "era": "clone_wars", "speed": 156.4, "boost_speed": 290.0, "agility": 2.02, "roll_speed": 5.2, "fire_cd": 0.068, "heat_per_shot": 0.032, "barrels": 2, "hull": 124.2, "shield": 132.0, "laser": Color(0.24, 1.00, 0.41), "engine": Color(0.34, 0.92, 0.68), "extent": 5.2, "rot_y": 180.0, "eng_r": 0.040, "subtle_plume": true, "eng_gain": 0.56, "engines3d": [[0.086, -0.046, 0.474], [-0.086, -0.046, 0.474]], "cannons": [[0.2092, 0.0042, -0.5], [-0.2167, -0.0027, -0.4992]], "pbr_profile": "jedi_pbr", "abilities": ["force_reflex", "repair", "boost"]},
	"eta2_ahsoka": {"name": "Eta-2 Ahsoka", "glb": "res://assets/fotg/eta2_obiwan.glb", "faction": "alliance", "era": "clone_wars", "speed": 156.4, "boost_speed": 290.0, "agility": 1.9, "roll_speed": 4.95, "fire_cd": 0.07, "heat_per_shot": 0.034, "barrels": 4, "hull": 124.2, "shield": 112.0, "laser": Color(0.28, 1.00, 0.45), "engine": Color(0.32, 0.86, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.056, 0.046, 0.495], [0.056, 0.046, 0.495]], "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]], "pbr_profile": "jedi_pbr", "abilities": ["force_reflex", "repair", "boost"], "livery_tex": "eta2_ahsoka"},
	"eta2_mace": {"name": "Eta-2 Mace Windu", "glb": "res://assets/fotg/eta2_anakin.glb", "faction": "alliance", "era": "clone_wars", "speed": 158.0, "boost_speed": 290.0, "agility": 1.92, "roll_speed": 4.95, "fire_cd": 0.068, "heat_per_shot": 0.033, "barrels": 4, "hull": 135.7, "shield": 120.0, "laser": Color(0.71, 0.31, 1.00), "engine": Color(0.68, 0.44, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.056, 0.046, 0.495], [0.056, 0.046, 0.495]], "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]], "pbr_profile": "jedi_pbr", "abilities": ["force_reflex", "repair", "boost"], "livery_tex": "eta2_mace"},
	"eta2_mustafar": {"name": "Eta-2 Mustafar Green", "glb": "res://assets/fotg/eta2_obiwan.glb", "faction": "alliance", "era": "clone_wars", "speed": 157.2, "boost_speed": 290.0, "agility": 1.88, "roll_speed": 4.88, "fire_cd": 0.069, "heat_per_shot": 0.034, "barrels": 4, "hull": 131.1, "shield": 110.0, "laser": Color(0.28, 1.00, 0.45), "engine": Color(0.32, 0.86, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.056, 0.046, 0.495], [0.056, 0.046, 0.495]], "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]], "pbr_profile": "jedi_pbr", "abilities": ["force_reflex", "repair", "boost"], "livery_tex": "eta2_mustafar"},
	"eta2_utapau": {"name": "Eta-2 Utapau Blue", "glb": "res://assets/fotg/eta2_obiwan.glb", "faction": "alliance", "era": "clone_wars", "speed": 154.0, "boost_speed": 290.0, "agility": 1.82, "roll_speed": 4.7, "fire_cd": 0.073, "heat_per_shot": 0.034, "barrels": 4, "hull": 133.4, "shield": 124.0, "laser": Color(0.28, 1.00, 0.45), "engine": Color(0.32, 0.86, 1.0), "extent": 5.8, "rot_y": 180.0, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.056, 0.046, 0.495], [0.056, 0.046, 0.495]], "cannons": [[0.0558, 0.0765, -0.5000], [-0.0558, 0.0765, -0.5000], [0.2098, 0.0435, -0.2415], [-0.2098, 0.0435, -0.2415]], "pbr_profile": "jedi_pbr", "abilities": ["force_reflex", "repair", "boost"], "livery_tex": "eta2_utapau"},
	"vulture_tpm": {"name": "Vulture Droid (TPM)", "glb": "res://assets/fotg/vulture.glb", "faction": "empire", "era": "clone_wars", "speed": 141.6, "boost_speed": 270.0, "agility": 1.46, "roll_speed": 3.4, "fire_cd": 0.074, "heat_per_shot": 0.036, "barrels": 2, "hull": 105.8, "shield": 52.0, "laser": Color(1.00, 0.27, 0.17), "engine": Color(1.0, 0.56, 0.24), "extent": 6.9, "rot_y": 180.0, "eng_shape": "bar", "eng_z": 0.318, "eng_w": 0.054, "eng_h": 0.016, "subtle_plume": true, "eng_gain": 0.65, "engines": [[-0.124, 0.002], [0.124, 0.002]], "cannons": [[0.2319, 0.0416, -0.5000], [-0.2319, 0.0416, -0.5000]], "pbr_profile": "weathered", "abilities": ["evade_jammer", "boost", "rapid_fire"], "livery_tex": "vulture_tpm"},
	"nantex": {"name": "Nantex Starfighter", "glb": "res://assets/fotg/nantex.glb", "faction": "empire", "era": "clone_wars", "speed": 153.2, "boost_speed": 290.0, "agility": 1.82, "roll_speed": 4.45, "fire_cd": 0.072, "heat_per_shot": 0.035, "barrels": 2, "hull": 105.8, "shield": 74.0, "laser": Color(1.00, 0.38, 0.16), "engine": Color(0.36, 0.96, 0.42), "extent": 9.8, "rot_y": 180.0, "eng_r": 0.0209, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0, -0.0141, 0.5001]], "cannons": [[0.0000, -0.0640, -0.5000], [0.0000, 0.0358, -0.5000]], "pbr_profile": "alloy", "abilities": ["evade_jammer", "rapid_fire", "boost"]},
	"cis_shuttle": {"name": "Sheathipede Shuttle", "glb": "res://assets/fotg/cis-shuttle.glb", "faction": "empire", "era": "clone_wars", "speed": 101.2, "boost_speed": 204.0, "agility": 0.84, "roll_speed": 3.4, "fire_cd": 0.116, "heat_per_shot": 0.042, "barrels": 2, "hull": 230.0, "shield": 175.0, "laser": Color(1.00, 0.23, 0.17), "engine": Color(0.34, 0.86, 1.0), "extent": 18.0, "rot_y": 180.0, "eng_r": 0.0196, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.1994, -0.3215, 0.4821], [0.0806, -0.3215, 0.4821], [-0.0796, -0.3215, 0.4821], [-0.1984, -0.3215, 0.4821]], "cannons": [[0.1424, -0.3254, -0.3775], [-0.1424, -0.3254, -0.3775]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "evade_jammer"], "rear_turret": [0.0000, -0.2875, 0.5000]},
	"belbullab22": {"name": "Belbullab-22 Soulless", "glb": "res://assets/fotg/belbullab22.glb", "faction": "empire", "era": "clone_wars", "speed": 152.4, "boost_speed": 290.0, "agility": 1.78, "roll_speed": 4.65, "fire_cd": 0.068, "heat_per_shot": 0.033, "barrels": 2, "hull": 112.7, "shield": 68.0, "laser": Color(1.00, 0.21, 0.16), "engine": Color(1.0, 0.48, 0.24), "extent": 7.4, "rot_y": 180.0, "eng_r": 0.026, "subtle_plume": true, "eng_gain": 0.68, "engines3d": [[0.205, 0.006, 0.486], [-0.205, 0.006, 0.486]], "cannons": [[0.096, 0.029, -0.295], [-0.096, 0.029, -0.295]], "pbr_profile": "weathered", "abilities": ["shield_overcharge", "rapid_fire", "boost"]},
	"scimitar": {"name": "Sith Infiltrator Scimitar", "glb": "res://assets/fotg/scimitar.glb", "faction": "empire", "era": "clone_wars", "speed": 117.6, "boost_speed": 230.0, "agility": 0.96, "roll_speed": 3.4, "fire_cd": 0.115, "heat_per_shot": 0.048, "barrels": 2, "hull": 178.2, "shield": 145.0, "laser": Color(1.00, 0.27, 0.20), "engine": Color(0.96, 0.28, 0.24), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.0196, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0774, 0.0036, 0.4688], [-0.0774, 0.0036, 0.4688]], "cannons": [[0.0404, -0.0036, -0.4996], [-0.0404, -0.0036, -0.4996]], "pbr_profile": "anodized", "abilities": ["cloak", "boost", "rapid_fire"]},
	"t6_shuttle": {"name": "T-6 Jedi Shuttle", "glb": "res://assets/og/t6_shuttle.glb", "faction": "alliance", "era": "clone_wars", "speed": 122.6, "boost_speed": 252.0, "agility": 1.12, "roll_speed": 2.95, "fire_cd": 0.1, "heat_per_shot": 0.038, "barrels": 2, "hull": 241.5, "shield": 190.0, "laser": Color(0.32, 0.86, 1.00), "engine": Color(0.32, 0.88, 1.0), "extent": 22.0, "rot_y": 180.0, "eng_shape": "bar", "eng_w": 0.095, "eng_h": 0.026, "subtle_plume": true, "eng_gain": 0.65, "engines3d": [[0.084, 0.001, 0.236], [-0.084, 0.001, 0.236]], "cannons": [[0.4619, 0.0405, -0.1746], [-0.4619, 0.0405, -0.1746]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "repair"], "rear_turret": [0.0000, 0.0329, 0.2495]},
	"naboo_cruiser": {"name": "J-Type Naboo Cruiser", "glb": "res://assets/og/naboo_cruiser.glb", "faction": "alliance", "era": "clone_wars", "speed": 146.4, "boost_speed": 288.0, "agility": 1.18, "roll_speed": 3.1, "fire_cd": 0.095, "heat_per_shot": 0.038, "barrels": 2, "hull": 212.7, "shield": 210.0, "laser": Color(0.28, 1.00, 0.48), "engine": Color(0.34, 0.90, 1.0), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.0129, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.146, 0.0002, 0.499], [-0.1479, 0.0001, 0.499]], "cannons": [[0.1465, -0.0002, -0.0204], [-0.1465, -0.0002, -0.0204]], "pbr_profile": "chrome", "abilities": ["shield_overcharge", "boost", "evade_jammer"]},
	"nu_shuttle": {"name": "Nu-Class Shuttle", "glb": "res://assets/og/nu_shuttle.glb", "faction": "alliance", "era": "clone_wars", "speed": 115.8, "boost_speed": 235.0, "agility": 1.02, "roll_speed": 2.65, "fire_cd": 0.098, "heat_per_shot": 0.04, "barrels": 4, "hull": 253.0, "shield": 185.0, "laser": Color(0.28, 0.66, 1.00), "engine": Color(0.32, 0.86, 1.0), "extent": 20.0, "rot_y": 180.0, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.72, "engines3d": [[0.1004, 0.0604, 0.244], [-0.1004, 0.0604, 0.244]], "cannons": [[0.0653, 0.0492, -0.2440], [-0.0653, 0.0492, -0.2440], [0.1424, 0.0245, -0.1612], [-0.1424, 0.0245, -0.1612]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "missile_ripple"], "rear_turret": [0.0000, 0.1694, 0.2654]},
	"moldycrow": {"name": "Moldy Crow HWK-290", "glb": "res://assets/og/moldycrow.glb", "faction": "alliance", "era": "gcw", "speed": 136.4, "boost_speed": 278.0, "agility": 1.32, "roll_speed": 3.55, "fire_cd": 0.088, "heat_per_shot": 0.038, "barrels": 2, "hull": 195.5, "shield": 160.0, "laser": Color(1.00, 0.35, 0.22), "engine": Color(1.0, 0.54, 0.24), "extent": 20.0, "rot_y": 180.0, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.68, "engines3d": [[0.062, -0.018, 0.468], [-0.062, -0.018, 0.468]], "cannons": [[0.2947, -0.1200, 0.2040], [-0.2947, -0.1200, 0.2040]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "evade_jammer", "boost"], "rear_turret": [0.0000, -0.0379, 0.4583], "dorsal_turret": [0.0000, 0.0221, -0.1042]},
	"yt2400": {"name": "YT-2400 Outrider", "glb": "res://assets/og/yt2400.glb", "faction": "alliance", "era": "gcw", "speed": 134.8, "boost_speed": 274.0, "agility": 1.24, "roll_speed": 3.3, "fire_cd": 0.092, "heat_per_shot": 0.038, "barrels": 2, "hull": 235.7, "shield": 190.0, "laser": Color(1.00, 0.22, 0.22), "engine": Color(0.32, 0.84, 1.0), "extent": 22.0, "rot_y": 180.0, "eng_r": 0.015, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0138, -0.0339, 0.3222], [0.0154, 0.0334, 0.3244], [-0.0138, -0.0339, 0.3222], [-0.0154, 0.0334, 0.3244]], "cannons": [[-0.1167, 0.1347, -0.1385], [-0.1167, -0.1347, -0.1385]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "shield_overcharge", "missile_ripple"], "rear_turret": [-0.1167, -0.1460, 0.0350], "dorsal_turret": [-0.1167, 0.1460, 0.0350]},
	"xj_wing": {"name": "XJ3 X-Wing", "glb": "res://assets/og/xj_wing.glb", "faction": "alliance", "era": "gcw", "speed": 149.6, "boost_speed": 290.0, "agility": 1.54, "roll_speed": 3.9, "fire_cd": 0.076, "heat_per_shot": 0.036, "barrels": 4, "hull": 161.0, "shield": 142.0, "laser": Color(1.00, 0.22, 0.22), "engine": Color(1.0, 0.26, 0.42), "extent": 12.8, "rot_y": 180.0, "eng_r": 0.0279, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[-0.1022, 0.1016, 0.5033], [0.1022, 0.1016, 0.5033], [-0.1025, -0.1016, 0.5033], [0.1025, -0.1016, 0.5033]], "cannons": [[-0.4165, 0.1419, -0.1914], [0.4165, 0.1419, -0.1914], [-0.4165, -0.1419, -0.1914], [0.4165, -0.1419, -0.1914]], "pbr_profile": "weathered", "abilities": ["shield_overcharge", "boost", "torpedo"]},
	"clawcraft": {"name": "Chiss Clawcraft", "glb": "res://assets/og/clawcraft.glb", "faction": "empire", "era": "gcw", "speed": 159.6, "boost_speed": 290.0, "agility": 1.76, "roll_speed": 4.35, "fire_cd": 0.07, "heat_per_shot": 0.034, "barrels": 4, "hull": 126.5, "shield": 115.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.36, 0.24), "extent": 9.0, "rot_y": 180.0, "eng_r": 0.0284, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[-0.0, 0.0, 0.4866]], "cannons": [[0.1115, 0.0286, -0.5000], [-0.1115, 0.0286, -0.5000], [0.1115, -0.0286, -0.5000], [-0.1115, -0.0286, -0.5000]], "pbr_profile": "alloy", "abilities": ["shield_overcharge", "rapid_fire", "evade_jammer"]},
	"tie_interceptor_181": {"name": "181st TIE Interceptor", "glb": "res://assets/og/tie_interceptor_181.glb", "faction": "empire", "era": "gcw", "speed": 163.8, "boost_speed": 290.0, "agility": 1.82, "roll_speed": 4.5, "fire_cd": 0.068, "heat_per_shot": 0.032, "barrels": 4, "hull": 117.3, "shield": 78.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(0.34, 0.80, 1.0), "extent": 9.6, "rot_y": 180.0, "eng_r": 0.0219, "subtle_plume": true, "eng_gain": 0.36, "engines3d": [[0.1056, 0.0002, 0.3749], [-0.1056, 0.0002, 0.3749]], "cannons": [[0.3530, 0.1095, -0.5000], [-0.3530, 0.1095, -0.5000], [0.3530, -0.1095, -0.5000], [-0.3530, -0.1095, -0.5000]], "pbr_profile": "anodized", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"tie_interceptor_royal": {"name": "Royal Guard TIE/in", "glb": "res://assets/og/tie_interceptor_royal.glb", "faction": "empire", "era": "gcw", "speed": 165.4, "boost_speed": 290.0, "agility": 1.84, "roll_speed": 4.55, "fire_cd": 0.066, "heat_per_shot": 0.032, "barrels": 4, "hull": 132.2, "shield": 118.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.26, 0.24), "extent": 9.6, "rot_y": 180.0, "eng_r": 0.0219, "subtle_plume": true, "eng_gain": 0.36, "engines3d": [[0.1056, 0.0002, 0.3749], [-0.1056, 0.0002, 0.3749]], "cannons": [[0.3531, 0.1098, -0.5000], [-0.3531, 0.1098, -0.5000], [0.3531, -0.1098, -0.5000], [-0.3531, -0.1098, -0.5000]], "pbr_profile": "anodized", "abilities": ["shield_overcharge", "rapid_fire", "evade_jammer"]},
	"tie_hunter": {"name": "TIE Hunter", "glb": "res://assets/og/tie_hunter.glb", "faction": "empire", "era": "gcw", "speed": 153.8, "boost_speed": 290.0, "agility": 1.66, "roll_speed": 4.15, "fire_cd": 0.074, "heat_per_shot": 0.036, "barrels": 4, "hull": 142.6, "shield": 128.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(0.32, 0.82, 1.0), "extent": 10.2, "rot_y": 180.0, "eng_r": 0.0235, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0784, 0.0, 0.4322], [-0.0784, 0.0, 0.4322]], "cannons": [[0.3690, -0.1130, -0.5000], [-0.3690, 0.1130, -0.5000], [0.3690, 0.1130, -0.5000], [-0.3690, -0.1130, -0.5000]], "pbr_profile": "anodized", "abilities": ["ion_cannon", "boost", "torpedo"]},
	"tie_reaper": {"name": "TIE Reaper", "glb": "res://assets/og/tie_reaper.glb", "faction": "empire", "era": "gcw", "speed": 120.0, "boost_speed": 242.0, "agility": 1.06, "roll_speed": 2.8, "fire_cd": 0.095, "heat_per_shot": 0.04, "barrels": 2, "hull": 241.5, "shield": 180.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.38, 0.26), "extent": 20.0, "rot_y": 180.0, "eng_r": 0.020, "subtle_plume": true, "eng_gain": 0.65, "engines3d": [[0.080, 0.0, 0.180], [-0.080, 0.0, 0.180]], "cannons": [[0.0620, -0.0290, -0.5000], [-0.0620, -0.0290, -0.5000]], "pbr_profile": "anodized", "abilities": ["turret_overdrive", "shield_overcharge", "evade_jammer"], "rear_turret": [0.0000, 0.0050, 0.1773]},
	"assault_gunboat": {"name": "Alpha XG-1 Gunboat", "glb": "res://assets/og/assault_gunboat.glb", "faction": "empire", "era": "gcw", "speed": 136.4, "boost_speed": 276.0, "agility": 1.24, "roll_speed": 3.25, "fire_cd": 0.092, "heat_per_shot": 0.04, "barrels": 4, "hull": 218.5, "shield": 175.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.44, 0.24), "extent": 14.0, "rot_y": 180.0, "eng_r": 0.0186, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0974, -0.1262, 0.3264], [-0.0973, -0.1262, 0.3264]], "cannons": [[0.0278, -0.1433, -0.3471], [-0.0278, -0.1433, -0.3471], [0.1322, -0.1233, -0.1297], [-0.1322, -0.1233, -0.1297]], "pbr_profile": "alloy", "abilities": ["missile_ripple", "ion_cannon", "shield_overcharge"]},
	"missile_boat": {"name": "Missile Boat", "glb": "res://assets/og/missile_boat.glb", "faction": "empire", "era": "gcw", "speed": 151.2, "boost_speed": 290.0, "agility": 1.38, "roll_speed": 3.6, "fire_cd": 0.096, "heat_per_shot": 0.042, "barrels": 4, "hull": 212.7, "shield": 168.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.46, 0.22), "extent": 14.0, "rot_y": 180.0, "eng_r": 0.0214, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.1051, -0.0801, 0.4321], [-0.1051, -0.0801, 0.4374]], "cannons": [[0.0163, -0.1067, -0.4663], [-0.0163, -0.1067, -0.4663], [0.1602, -0.0726, -0.2036], [-0.1602, -0.0726, -0.2036]], "pbr_profile": "alloy", "abilities": ["cluster_missiles", "missile_ripple", "boost"]},
	"vt49": {"name": "VT-49 Decimator", "glb": "res://assets/og/vt49.glb", "faction": "empire", "era": "gcw", "speed": 114.2, "boost_speed": 230.0, "agility": 0.96, "roll_speed": 2.55, "fire_cd": 0.105, "heat_per_shot": 0.042, "barrels": 2, "hull": 304.8, "shield": 230.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.40, 0.24), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.015, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.1111, 0.0208, 0.4734], [-0.111, 0.021, 0.4734]], "cannons": [[0.1384, -0.0050, -0.5000], [-0.1384, -0.0050, -0.5000]], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "missile_ripple"], "rear_turret": [0.0000, 0.0755, 0.4542], "dorsal_turret": [0.0000, 0.1131, 0.3401]},
	"skipray": {"name": "GAT-12 Skipray", "glb": "res://assets/og/skipray.glb", "faction": "empire", "era": "gcw", "speed": 127.4, "boost_speed": 260.0, "agility": 1.16, "roll_speed": 3.05, "fire_cd": 0.094, "heat_per_shot": 0.04, "barrels": 2, "hull": 247.2, "shield": 195.0, "laser": Color(0.22, 1.00, 0.36), "engine": Color(1.0, 0.42, 0.24), "extent": 18.0, "rot_y": 180.0, "eng_r": 0.0145, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.019, -0.0138, 0.4703], [-0.019, -0.0138, 0.4703], [0.019, 0.0138, 0.4703], [-0.019, 0.0138, 0.4703]], "cannons": [[0.1790, -0.0915, -0.3006], [-0.1790, -0.0915, -0.3006]], "pbr_profile": "alloy", "abilities": ["missile_ripple", "ion_cannon", "shield_overcharge"]},
	"punishing_one": {"name": "Punishing One", "glb": "res://assets/og/punishing_one.glb", "faction": "alliance", "era": "gcw", "speed": 136.4, "boost_speed": 278.0, "agility": 1.34, "roll_speed": 3.55, "fire_cd": 0.086, "heat_per_shot": 0.038, "barrels": 2, "hull": 212.7, "shield": 172.0, "laser": Color(1.00, 0.26, 0.22), "engine": Color(0.38, 0.92, 1.0), "extent": 18.0, "rot_y": 180.0, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.60, "engines3d": [[0.138, 0.008, 0.396], [-0.225, -0.022, 0.470]], "cannons": [[0.1394, -0.0041, -0.5000], [-0.1172, -0.0192, -0.4233]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "ion_cannon", "torpedo"], "rear_turret": [0.1399, 0.0939, 0.4784], "dorsal_turret": [0.1377, 0.0967, -0.2055]},
	"mist_hunter": {"name": "Mist Hunter G-1A", "glb": "res://assets/og/mist_hunter.glb", "faction": "alliance", "era": "gcw", "speed": 133.2, "boost_speed": 268.0, "agility": 1.24, "roll_speed": 3.3, "fire_cd": 0.09, "heat_per_shot": 0.04, "barrels": 2, "hull": 224.2, "shield": 175.0, "laser": Color(0.28, 1.00, 0.38), "engine": Color(0.38, 0.92, 1.0), "extent": 18.0, "rot_y": 180.0, "eng_r": 0.017, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.0938, 0.0632, 0.4702], [-0.092, 0.0632, 0.4702]], "cannons": [[0.0458, -0.1020, -0.5000], [-0.0458, -0.1020, -0.5000]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "ion_cannon", "evade_jammer"], "rear_turret": [0.0000, -0.0233, 0.3738], "dorsal_turret": [0.0000, 0.0916, -0.1381]},
	"aurek": {"name": "Aurek Strikefighter", "glb": "res://assets/og/aurek.glb", "faction": "alliance", "era": "old_republic", "speed": 150.6, "boost_speed": 290.0, "agility": 1.56, "roll_speed": 3.95, "fire_cd": 0.076, "heat_per_shot": 0.036, "barrels": 2, "hull": 143.8, "shield": 130.0, "laser": Color(0.28, 0.85, 1.00), "engine": Color(0.30, 0.84, 1.0), "extent": 11.2, "rot_y": 180.0, "eng_r": 0.0236, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.2455, -0.0144, 0.4887], [-0.2455, -0.0144, 0.4887]], "cannons": [[-0.2870, -0.0112, 0.1796], [0.2870, -0.0112, 0.1796]], "pbr_profile": "alloy", "abilities": ["shield_overcharge", "rapid_fire", "torpedo"]},
	"sith_fighter": {"name": "Sith Supremacy", "glb": "res://assets/og/sith_fighter.glb", "faction": "empire", "era": "old_republic", "speed": 156.4, "boost_speed": 290.0, "agility": 1.72, "roll_speed": 4.3, "fire_cd": 0.072, "heat_per_shot": 0.034, "barrels": 2, "hull": 120.7, "shield": 95.0, "laser": Color(1.00, 0.20, 0.22), "engine": Color(1.0, 0.26, 0.22), "extent": 8.4, "rot_y": 180.0, "eng_r": 0.0275, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.2138, 0.0295, 0.4886], [-0.2138, 0.0295, 0.4886]], "cannons": [[0.3139, -0.0557, -0.5000], [-0.3139, -0.0557, -0.5000]], "pbr_profile": "anodized", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"sith_interceptor": {"name": "Mark VI Sith Interceptor", "glb": "res://assets/og/sith_interceptor.glb", "faction": "empire", "era": "old_republic", "speed": 162.2, "boost_speed": 290.0, "agility": 1.78, "roll_speed": 4.45, "fire_cd": 0.068, "heat_per_shot": 0.033, "barrels": 2, "hull": 126.5, "shield": 112.0, "laser": Color(1.00, 0.20, 0.22), "engine": Color(1.0, 0.26, 0.22), "extent": 9.0, "rot_y": 180.0, "eng_r": 0.023, "subtle_plume": true, "eng_gain": 0.60, "engines3d": [[0.073, 0.140, 0.428], [-0.073, 0.140, 0.428]], "cannons": [[0.2252, 0.0137, -0.4284], [-0.2252, 0.0137, -0.4284]], "pbr_profile": "anodized", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"sith_bomber": {"name": "B28 Sith Bomber", "glb": "res://assets/og/sith_bomber.glb", "faction": "empire", "era": "old_republic", "speed": 118.4, "boost_speed": 242.0, "agility": 1.08, "roll_speed": 2.8, "fire_cd": 0.096, "heat_per_shot": 0.042, "barrels": 2, "hull": 218.5, "shield": 160.0, "laser": Color(1.00, 0.20, 0.22), "engine": Color(1.0, 0.30, 0.20), "extent": 11.2, "rot_y": 180.0, "eng_r": 0.024, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.043, 0.012, 0.308], [0.043, 0.012, 0.308]], "cannons": [[0.0624, -0.1334, -0.4125], [-0.0624, -0.1334, -0.4125]], "pbr_profile": "anodized", "abilities": ["torpedo", "ion_cannon", "missile_ripple"]},
	"ebon_hawk": {"name": "Ebon Hawk", "glb": "res://assets/og/ebon_hawk.glb", "faction": "alliance", "era": "old_republic", "speed": 140.6, "boost_speed": 282.0, "agility": 1.32, "roll_speed": 3.45, "fire_cd": 0.088, "heat_per_shot": 0.038, "barrels": 2, "hull": 247.2, "shield": 200.0, "laser": Color(0.35, 0.89, 1.00), "engine": Color(0.34, 0.88, 1.0), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.040, "subtle_plume": true, "eng_gain": 0.66, "engines3d": [[0.120, -0.005, 0.488], [-0.120, -0.005, 0.488]], "cannons": [[0.0426, -0.0192, -0.5000], [-0.0426, -0.0192, -0.5000]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "shield_overcharge", "boost"], "rear_turret": [0.0000, 0.1104, 0.0279], "dorsal_turret": [0.0000, 0.1104, 0.0279]},
	"sith_fury": {"name": "Sith Fury Interceptor", "glb": "res://assets/og/sith_fury.glb", "faction": "empire", "era": "old_republic", "speed": 136.4, "boost_speed": 274.0, "agility": 1.24, "roll_speed": 3.25, "fire_cd": 0.092, "heat_per_shot": 0.04, "barrels": 2, "hull": 264.5, "shield": 210.0, "laser": Color(1.00, 0.20, 0.22), "engine": Color(1.0, 0.24, 0.20), "extent": 22.0, "rot_y": 180.0, "eng_r": 0.0131, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.1758, -0.0147, 0.418], [0.1758, 0.0155, 0.418], [-0.1758, -0.0147, 0.418], [-0.1758, 0.0155, 0.418]], "cannons": [[0.1333, 0.0028, -0.5000], [-0.1333, 0.0028, -0.5000]], "pbr_profile": "anodized", "abilities": ["shield_overcharge", "missile_ripple", "rapid_fire"]},
	"fo_tie": {"name": "First Order TIE/fo", "glb": "res://assets/og/fo_tie.glb", "faction": "empire", "era": "sequel", "speed": 152.2, "boost_speed": 290.0, "agility": 1.66, "roll_speed": 4.2, "fire_cd": 0.074, "heat_per_shot": 0.035, "barrels": 2, "hull": 120.7, "shield": 88.0, "laser": Color(0.27, 1.00, 0.36), "engine": Color(1.0, 0.32, 0.26), "extent": 7.2, "rot_y": 180.0, "eng_r": 0.016, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.038, 0.0, 0.160], [0.038, 0.0, 0.160]], "cannons": [[0.0478, -0.0913, -0.1510], [-0.0478, -0.0913, -0.1510]], "pbr_profile": "anodized", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"fo_tie_sf": {"name": "First Order TIE/sf", "glb": "res://assets/og/fo_tie_sf.glb", "faction": "empire", "era": "sequel", "speed": 148.0, "boost_speed": 290.0, "agility": 1.54, "roll_speed": 3.9, "fire_cd": 0.078, "heat_per_shot": 0.037, "barrels": 2, "hull": 156.4, "shield": 132.0, "laser": Color(0.27, 1.00, 0.36), "engine": Color(1.0, 0.32, 0.26), "extent": 7.5, "rot_y": 180.0, "eng_r": 0.016, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.042, 0.010, 0.146], [0.042, 0.010, 0.146]], "cannons": [[0.0478, -0.0912, -0.1510], [-0.0478, -0.0912, -0.1510]], "pbr_profile": "anodized", "abilities": ["turret_overdrive", "shield_overcharge", "missile_ripple"], "rear_turret": [0.0000, -0.1471, 0.0000], "dorsal_turret": [0.0000, -0.1471, 0.0000]},
	"fo_tie_interceptor": {"name": "First Order TIE/ba", "glb": "res://assets/og/fo_tie_interceptor.glb", "faction": "empire", "era": "sequel", "speed": 163.8, "boost_speed": 290.0, "agility": 1.82, "roll_speed": 4.5, "fire_cd": 0.068, "heat_per_shot": 0.033, "barrels": 4, "hull": 128.8, "shield": 108.0, "laser": Color(1.00, 0.24, 0.22), "engine": Color(1.0, 0.26, 0.22), "extent": 9.6, "rot_y": 180.0, "eng_r": 0.018, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.052, 0.004, 0.318], [0.052, 0.004, 0.318]], "cannons": [[0.3458, 0.1213, -0.4876], [-0.3458, 0.1213, -0.4876], [0.3458, -0.1213, -0.4876], [-0.3458, -0.1213, -0.4876]], "pbr_profile": "anodized", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"fo_tie_bomber": {"name": "First Order TIE Bomber", "glb": "res://assets/og/fo_tie_bomber.glb", "faction": "empire", "era": "sequel", "speed": 116.8, "boost_speed": 238.0, "agility": 1.06, "roll_speed": 2.8, "fire_cd": 0.098, "heat_per_shot": 0.042, "barrels": 2, "hull": 212.7, "shield": 148.0, "laser": Color(0.27, 1.00, 0.36), "engine": Color(1.0, 0.34, 0.22), "extent": 9.8, "rot_y": 180.0, "eng_r": 0.022, "subtle_plume": true, "eng_gain": 0.64, "engines3d": [[0.135, -0.010, 0.054], [-0.135, -0.010, 0.054]], "cannons": [[0.0929, -0.0216, -0.3947], [-0.0929, -0.0216, -0.3947]], "pbr_profile": "anodized", "abilities": ["torpedo", "ion_cannon", "missile_ripple"]},
	"vong_coralskipper": {"name": "Vong Coralskipper", "glb": "res://assets/og/vong_coralskipper.glb", "faction": "empire", "era": "sequel", "speed": 153.8, "boost_speed": 290.0, "agility": 1.7, "roll_speed": 4.25, "fire_cd": 0.078, "heat_per_shot": 0.036, "barrels": 2, "hull": 144.9, "shield": 128.0, "laser": Color(1.00, 0.41, 0.19), "engine": Color(1.0, 0.46, 0.16), "extent": 10.6, "rot_y": 180.0, "eng_r": 0.0273, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.04, -0.0264, 0.4637], [-0.0, -0.0264, 0.4637], [-0.04, -0.0264, 0.4637]], "cannons": [[0.1048, -0.0441, -0.4614], [-0.1048, -0.0441, -0.4614]], "pbr_profile": "organic", "abilities": ["shield_overcharge", "rapid_fire", "evade_jammer"]},
	"vong_gunship": {"name": "Vong Yorik-Vec Gunship", "glb": "res://assets/og/vong_gunship.glb", "faction": "empire", "era": "sequel", "speed": 121.6, "boost_speed": 244.0, "agility": 1.12, "roll_speed": 2.95, "fire_cd": 0.094, "heat_per_shot": 0.04, "barrels": 2, "hull": 258.8, "shield": 195.0, "laser": Color(1.00, 0.47, 0.22), "engine": Color(1.0, 0.48, 0.18), "extent": 18.0, "rot_y": 180.0, "eng_r": 0.0185, "subtle_plume": true, "eng_gain": 0.54, "engines3d": [[0.09, -0.019, 0.4889], [0.0245, 0.0063, 0.4984], [-0.0245, 0.0063, 0.4984], [-0.09, -0.019, 0.4889]], "cannons": [[0.0673, 0.0184, -0.4998], [-0.0673, 0.0184, -0.4998]], "pbr_profile": "organic", "abilities": ["missile_ripple", "turret_overdrive", "shield_overcharge"], "rear_turret": [0.0000, 0.0135, 0.5000], "dorsal_turret": [0.0000, 0.1025, 0.0398]},
	"vwing_airspeeder": {"name": "New Republic V-Wing", "glb": "res://assets/fotg/v_wing_airspeeder.glb", "faction": "alliance", "era": "gcw", "speed": 152.0, "boost_speed": 286.0, "agility": 1.56, "roll_speed": 4.2, "fire_cd": 0.076, "heat_per_shot": 0.036, "barrels": 2, "hull": 120.0, "shield": 85.0, "laser": Color(1.0, 0.26, 0.16), "engine": Color(1.0, 0.52, 0.18), "extent": 11.1, "rot_y": 0.0, "eng_r": 0.030, "subtle_plume": false, "eng_gain": 0.72, "engines3d": [[-0.074, 0.030, 0.284], [0.074, 0.030, 0.284]], "cannons": [[-0.3197, -0.0529, -0.1515], [0.3197, -0.0529, -0.1515]], "pbr_profile": "alloy", "abilities": ["cluster_missiles", "boost", "rapid_fire"]},
	"tie_droid": {"name": "TIE/D Droid Fighter", "glb": "res://assets/fotg/tie_droid.glb", "faction": "empire", "era": "gcw", "speed": 146.0, "boost_speed": 276.0, "agility": 1.62, "roll_speed": 4.4, "fire_cd": 0.074, "heat_per_shot": 0.036, "barrels": 2, "hull": 100.0, "shield": 55.0, "laser": Color(0.24, 1.0, 0.28), "engine": Color(0.28, 0.84, 1.0), "extent": 7.6, "rot_y": 0.0, "eng_r": 0.018, "subtle_plume": true, "eng_gain": 0.56, "engines3d": [[-0.040, 0.0, 0.388], [0.040, 0.0, 0.388]], "cannons": [[-0.0350, -0.1280, 0.0069], [0.0350, -0.1280, 0.0069]], "pbr_profile": "anodized", "abilities": ["evade_jammer", "boost", "rapid_fire"]},
	"rz2_awing": {"name": "Resistance RZ-2 A-Wing", "glb": "res://assets/og/rz2_awing.glb", "faction": "alliance", "era": "sequel", "speed": 162.0, "boost_speed": 296.0, "agility": 1.84, "roll_speed": 4.65, "fire_cd": 0.068, "heat_per_shot": 0.032, "barrels": 2, "hull": 118.0, "shield": 102.0, "laser": Color(1.00, 0.24, 0.16), "engine": Color(0.32, 0.86, 1.0), "extent": 9.6, "rot_y": 180.0, "eng_r": 0.0296, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.1257, -0.0181, 0.4776], [0.1263, -0.0180, 0.4776]], "cannons": [[-0.2690, -0.0157, -0.0913], [0.2690, -0.0157, -0.0916]], "pbr_profile": "weathered", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"razor_crest": {"name": "ST-70 Razor Crest", "glb": "res://assets/og/razor_crest.glb", "faction": "alliance", "era": "gcw", "speed": 128.0, "boost_speed": 248.0, "agility": 1.16, "roll_speed": 3.15, "fire_cd": 0.090, "heat_per_shot": 0.040, "barrels": 2, "hull": 255.0, "shield": 168.0, "laser": Color(1.00, 0.26, 0.14), "engine": Color(1.0, 0.56, 0.22), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.023, "subtle_plume": true, "eng_gain": 0.66, "engines3d": [[-0.2458, 0.0795, 0.2432], [0.2458, 0.0795, 0.2432]], "cannons": [[-0.0852, -0.0297, -0.5000], [0.0852, -0.0297, -0.5000]], "pbr_profile": "chrome", "abilities": ["shield_overcharge", "missile_ripple", "boost"]},
	"fang_fighter": {"name": "Mandalorian Fang Fighter", "glb": "res://assets/og/fang_fighter.glb", "faction": "alliance", "era": "gcw", "speed": 160.0, "boost_speed": 296.0, "agility": 1.88, "roll_speed": 4.90, "fire_cd": 0.068, "heat_per_shot": 0.032, "barrels": 2, "hull": 124.0, "shield": 106.0, "laser": Color(0.24, 0.84, 1.00), "engine": Color(0.32, 0.88, 1.0), "extent": 10.6, "rot_y": 180.0, "eng_r": 0.019, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[-0.1774, 0.0, 0.4685], [0.1774, 0.0, 0.4685], [-0.0140, 0.0, 0.4927], [0.0140, 0.0, 0.4927]], "cannons": [[0.1252, -0.0180, -0.5000], [-0.1253, -0.0180, -0.5000]], "pbr_profile": "alloy", "abilities": ["boost", "rapid_fire", "evade_jammer"]},
	"twilight": {"name": "G9 Rigger Twilight", "glb": "res://assets/og/twilight.glb", "faction": "alliance", "era": "clone_wars", "speed": 116.0, "boost_speed": 224.0, "agility": 1.02, "roll_speed": 2.75, "fire_cd": 0.096, "heat_per_shot": 0.042, "barrels": 4, "hull": 285.0, "shield": 185.0, "laser": Color(0.24, 0.82, 1.00), "engine": Color(1.0, 0.56, 0.22), "extent": 24.0, "rot_y": 180.0, "eng_r": 0.038, "subtle_plume": true, "eng_gain": 0.66, "engines3d": [[-0.4415, 0.0929, 0.1755], [-0.3680, 0.1758, 0.0226]], "cannons": [[0.4419, 0.1318, -0.2535], [-0.1644, -0.2997, -0.2166], [-0.1488, 0.2961, -0.2342], [-0.1341, 0.2961, -0.2342]], "pbr_profile": "weathered", "abilities": ["turret_overdrive", "shield_overcharge", "boost"]},
	"mando_n1": {"name": "Mando's N-1 Starfighter", "glb": "res://assets/og/mando_n1.glb", "faction": "alliance", "era": "gcw", "speed": 162.0, "boost_speed": 292.0, "agility": 1.66, "roll_speed": 4.55, "fire_cd": 0.072, "heat_per_shot": 0.036, "barrels": 2, "hull": 135.0, "shield": 120.0, "laser": Color(1.00, 0.26, 0.16), "engine": Color(0.28, 0.88, 1.0), "extent": 11.0, "rot_y": 180.0, "eng_r": 0.016, "subtle_plume": true, "eng_gain": 0.62, "engines3d": [[0.0, -0.0505, -0.026], [0.2248, -0.0035, -0.270], [-0.2248, -0.0035, -0.270]], "cannons": [[0.031, -0.0074, -0.44], [-0.031, -0.0074, -0.44]], "pbr_profile": "chrome", "abilities": ["boost", "evade_jammer", "rapid_fire"]},
	"fondor_haulcraft": {"name": "Fondor Haulcraft", "glb": "res://assets/og/fondor_haulcraft.glb", "faction": "alliance", "era": "gcw", "speed": 134.0, "boost_speed": 268.0, "agility": 1.24, "roll_speed": 3.4, "fire_cd": 0.086, "heat_per_shot": 0.038, "barrels": 4, "hull": 255.0, "shield": 195.0, "laser": Color(1.00, 0.24, 0.16), "engine": Color(0.28, 0.88, 1.0), "extent": 21.5, "rot_y": 180.0, "eng_shape": "bar", "eng_w": 0.064, "eng_h": 0.020, "subtle_plume": true, "eng_gain": 0.66, "engines3d": [[0.0763, -0.0089, 0.48], [-0.0763, -0.0089, 0.48]], "cannons": [[0.3729, 0.0, -0.31], [-0.3729, 0.0, -0.31], [0.1186, -0.0223, -0.46], [-0.1186, -0.0223, -0.46]], "dorsal_turret": [0.0, 0.098, 0.085], "pbr_profile": "alloy", "abilities": ["beam", "evade_jammer", "boost"]},
	"tie_brute": {"name": "TIE/rb Heavy Brute", "glb": "res://assets/og/tie_brute.glb", "faction": "empire", "era": "gcw", "speed": 122.0, "boost_speed": 224.0, "agility": 1.06, "roll_speed": 3.0, "fire_cd": 0.092, "heat_per_shot": 0.040, "barrels": 2, "hull": 185.0, "shield": 85.0, "laser": Color(0.24, 1.00, 0.30), "engine": Color(0.76, 0.90, 1.0), "extent": 11.2, "rot_y": 180.0, "eng_r": 0.015, "subtle_plume": true, "eng_gain": 0.56, "engines3d": [[0.073, 0.0, 0.1908], [0.1369, 0.0, 0.1908]], "cannons": [[-0.1642, 0.04, -0.3123], [-0.1642, -0.04, -0.3123]], "pbr_profile": "anodized", "abilities": ["rapid_fire", "ion_cannon", "shield_overcharge"]},
	"marauder_shuttle": {"name": "Havoc Marauder", "glb": "res://assets/og/marauder_shuttle.glb", "faction": "alliance", "era": "clone_wars", "speed": 120.0, "boost_speed": 236.0, "agility": 1.08, "roll_speed": 2.95, "fire_cd": 0.094, "heat_per_shot": 0.040, "barrels": 2, "hull": 265.0, "shield": 185.0, "laser": Color(0.24, 0.80, 1.00), "engine": Color(0.28, 0.84, 1.0), "extent": 23.5, "rot_y": 180.0, "eng_r": 0.024, "subtle_plume": true, "eng_gain": 0.68, "engines3d": [[0.05, 0.0246, 0.1615], [-0.05, 0.0246, 0.1615]], "cannons": [[0.08, -0.0369, -0.3269], [-0.08, -0.0369, -0.3269]], "rear_turret": [0.0, 0.038, 0.21], "pbr_profile": "alloy", "abilities": ["turret_overdrive", "shield_overcharge", "boost"]},
	"naboo_royal_j327": {"name": "Naboo Royal J-327", "glb": "res://assets/og/naboo_royal_j327.glb", "faction": "alliance", "era": "clone_wars", "speed": 150.0, "boost_speed": 292.0, "agility": 1.24, "roll_speed": 3.25, "fire_cd": 0.092, "heat_per_shot": 0.038, "barrels": 2, "hull": 215.0, "shield": 225.0, "laser": Color(0.28, 1.00, 0.46), "engine": Color(0.32, 0.88, 1.0), "extent": 28.0, "rot_y": 180.0, "eng_r": 0.014, "subtle_plume": true, "eng_gain": 0.60, "engines3d": [[0.129, 0.0, 0.31], [-0.129, 0.0, 0.31]], "cannons": [[0.0379, -0.0083, -0.36], [-0.0379, -0.0083, -0.36]], "pbr_profile": "chrome", "abilities": ["shield_overcharge", "boost", "evade_jammer"]},
}

const COCKPITS: Dictionary = {
	"xwing": {"glb": "res://assets/fotg/cockpits/starfighter.glb", "eye": Vector3(0.02, -0.02, 0.14), "accent": Color(0.90, 0.62, 0.20)},
	"ywing": {"glb": "res://assets/fotg/cockpits/ywing.glb", "eye": Vector3(0.0, 0.02, 0.12), "accent": Color(0.90, 0.62, 0.20)},
	"awing": {"glb": "res://assets/fotg/cockpits/awing.glb", "eye": Vector3(0.0, 0.015, 0.08), "rot_y": 180.0, "accent": Color(0.90, 0.62, 0.20)},
	"bwing": {"glb": "res://assets/fotg/cockpits/bwing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.56, 0.90, 0.34)},
	"uwing": {"glb": "res://assets/fotg/cockpits/uwing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.36, 0.76, 0.42)},
	"falcon": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.06, 0.12), "accent": Color(0.42, 0.78, 0.46)},
	"snowspeeder": {"glb": "res://assets/fotg/cockpits/snowspeeder.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.86, 0.28, 0.18)},
	"cloud_car": {"glb": "res://assets/fotg/cockpits/cloud_car.glb", "eye": Vector3(0.0, 0.012, 0.082), "rot_y": 0.0, "accent": Color(0.86, 0.58, 0.22)},
	"arc170": {"glb": "res://assets/fotg/cockpits/arc170.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.42, 0.76, 0.90)},
	"n1": {"glb": "res://assets/fotg/cockpits/n1.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.46, 0.76, 0.94)},
	"laat": {"glb": "res://assets/fotg/cockpits/laat.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.56, 0.24)},
	"eta2_anakin": {"glb": "res://assets/fotg/cockpits/eta2_anakin.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_obiwan": {"glb": "res://assets/fotg/cockpits/eta2_obiwan.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"v19": {"glb": "res://assets/fotg/cockpits/v19.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.72, 0.34)},
	"vwing": {"glb": "res://assets/fotg/cockpits/vwing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.90, 0.66, 0.24)},
	"tie_fighter": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.86, 0.28, 0.18)},
	"tie_interceptor": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_defender": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.86, 0.28, 0.18)},
	"tie_bomber": {"glb": "res://assets/fotg/cockpits/tie_bomber.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"vulture": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.24, 0.16)},
	"tridroid": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.22, 0.16)},
	"gauntlet": {"glb": "res://assets/fotg/cockpits/gauntlet.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.96, 0.56, 0.18)},
	"firespray": {"glb": "res://assets/fotg/cockpits/firespray.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.30, 0.14)},
	"firespray_boba": {"glb": "res://assets/fotg/cockpits/firespray.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.30, 0.14)},
	"delta7": {"glb": "res://assets/fotg/cockpits/delta7.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.42, 0.76, 0.90)},
	"delta7_plokoon": {"glb": "res://assets/fotg/cockpits/delta7.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.28, 0.64, 1.0)},
	"btlb_ywing": {"glb": "res://assets/fotg/cockpits/ywing.glb", "eye": Vector3(0.0, 0.02, 0.12), "accent": Color(0.42, 0.76, 0.90)},
	"z95": {"glb": "res://assets/fotg/cockpits/z95.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.30, 0.78, 1.0)},
	"ghost": {"glb": "res://assets/fotg/cockpits/ghost.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.56, 0.18)},
	"umbaran_fighter": {"glb": "res://assets/fotg/cockpits/umbaran.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.24, 0.92, 1.0)},
	"hyena": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.28, 0.16)},
	"xwing_t70": {"glb": "res://assets/fotg/cockpits/starfighter.glb", "eye": Vector3(0.02, -0.02, 0.14), "accent": Color(0.88, 0.54, 0.20)},
	"xwing_t70_blue": {"glb": "res://assets/fotg/cockpits/starfighter.glb", "eye": Vector3(0.02, -0.02, 0.14), "accent": Color(0.88, 0.54, 0.20)},
	"xwing_t70_orange": {"glb": "res://assets/fotg/cockpits/starfighter.glb", "eye": Vector3(0.02, -0.02, 0.14), "accent": Color(0.88, 0.54, 0.20)},
	"ewing": {"glb": "res://assets/fotg/cockpits/ewing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.95, 0.62, 0.24)},
	"ravenclaw": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.05, 0.12), "accent": Color(0.42, 0.78, 0.46)},
	"lambda": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.24, 0.16)},
	"tie_phantom": {"glb": "res://assets/fotg/cockpits/tie_phantom.glb", "eye": Vector3(0.0, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_avenger": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_advanced": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"sentinel_shuttle": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.24, 0.16)},
	"delta7b": {"glb": "res://assets/fotg/cockpits/delta7.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_yoda": {"glb": "res://assets/fotg/cockpits/eta2_anakin.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_ahsoka": {"glb": "res://assets/fotg/cockpits/eta2_obiwan.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_mace": {"glb": "res://assets/fotg/cockpits/eta2_anakin.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_mustafar": {"glb": "res://assets/fotg/cockpits/eta2_obiwan.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"eta2_utapau": {"glb": "res://assets/fotg/cockpits/eta2_obiwan.glb", "eye": Vector3(0.0, 0.24, -0.06), "rot_x": -11.0, "accent": Color(0.42, 0.76, 0.90)},
	"vulture_tpm": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.42, 0.16)},
	"nantex": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.36, 0.16)},
	"cis_shuttle": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.36, 0.16)},
	"belbullab22": {"glb": "res://assets/fotg/cockpits/tie_phantom.glb", "eye": Vector3(0.0, 0.02, 0.12), "accent": Color(0.84, 0.36, 0.16)},
	"scimitar": {"glb": "res://assets/fotg/cockpits/sith_empire.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.94, 0.18, 0.16)},
	"t6_shuttle": {"glb": "res://assets/fotg/cockpits/uwing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.42, 0.76, 0.90)},
	"naboo_cruiser": {"glb": "res://assets/fotg/cockpits/n1.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.46, 0.76, 0.94)},
	"nu_shuttle": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.42, 0.76, 0.90)},
	"moldycrow": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.05, 0.12), "accent": Color(0.42, 0.78, 0.46)},
	"yt2400": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.06, 0.12), "accent": Color(0.42, 0.78, 0.46)},
	"xj_wing": {"glb": "res://assets/fotg/cockpits/starfighter.glb", "eye": Vector3(0.02, -0.02, 0.14), "accent": Color(0.90, 0.62, 0.20)},
	"clawcraft": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_interceptor_181": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.22, 0.18)},
	"tie_interceptor_royal": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_hunter": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"tie_reaper": {"glb": "res://assets/fotg/cockpits/tie_bomber.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.84, 0.28, 0.18)},
	"assault_gunboat": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.26, 0.18)},
	"missile_boat": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.84, 0.26, 0.18)},
	"vt49": {"glb": "res://assets/fotg/cockpits/firespray.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.74, 0.78, 0.82)},
	"skipray": {"glb": "res://assets/fotg/cockpits/firespray.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.74, 0.78, 0.82)},
	"punishing_one": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.05, 0.12), "accent": Color(0.88, 0.30, 0.14)},
	"mist_hunter": {"glb": "res://assets/fotg/cockpits/uwing.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.30, 0.14)},
	"aurek": {"glb": "res://assets/fotg/cockpits/awing.glb", "eye": Vector3(0.0, 0.015, 0.08), "rot_y": 180.0, "accent": Color(0.82, 0.66, 0.34)},
	"sith_fighter": {"glb": "res://assets/fotg/cockpits/sith_empire.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.94, 0.18, 0.16)},
	"sith_interceptor": {"glb": "res://assets/fotg/cockpits/sith_empire.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.94, 0.18, 0.16)},
	"sith_bomber": {"glb": "res://assets/fotg/cockpits/sith_empire.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.94, 0.18, 0.16)},
	"ebon_hawk": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.06, 0.12), "accent": Color(0.82, 0.66, 0.34)},
	"sith_fury": {"glb": "res://assets/fotg/cockpits/sith_empire.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.94, 0.18, 0.16)},
	"fo_tie": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.20, 0.18)},
	"fo_tie_sf": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.92, 0.20, 0.18)},
	"fo_tie_interceptor": {"glb": "res://assets/fotg/cockpits/tie_interceptor.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.90, 0.20, 0.18)},
	"fo_tie_bomber": {"glb": "res://assets/fotg/cockpits/tie_bomber.glb", "eye": Vector3(0.02, 0.02, 0.12), "accent": Color(0.90, 0.20, 0.18)},
	"vong_coralskipper": {"glb": "res://assets/fotg/cockpits/vong_organic.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.96, 0.48, 0.16)},
	"vong_gunship": {"glb": "res://assets/fotg/cockpits/vong_organic.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.96, 0.48, 0.16)},
	"vwing_airspeeder": {"glb": "res://assets/fotg/cockpits/snowspeeder.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.90, 0.62, 0.20)},
	"tie_droid": {"glb": "res://assets/fotg/cockpits/cis_droid.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.24, 0.16)},
	"rz2_awing": {"glb": "res://assets/fotg/cockpits/awing.glb", "eye": Vector3(0.0, 0.015, 0.08), "rot_y": 180.0, "accent": Color(0.32, 0.72, 1.0)},
	"razor_crest": {"glb": "res://assets/fotg/cockpits/razor_crest.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.96, 0.58, 0.22)},
	"fang_fighter": {"glb": "res://assets/fotg/cockpits/gauntlet.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.28, 0.74, 1.0)},
	"twilight": {"glb": "res://assets/fotg/cockpits/ghost.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.34, 0.80, 1.0)},
	"mando_n1": {"glb": "res://assets/fotg/cockpits/n1.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.46, 0.82, 0.98)},
	"fondor_haulcraft": {"glb": "res://assets/fotg/cockpits/falcon.glb", "eye": Vector3(0.0, 0.05, 0.12), "accent": Color(0.34, 0.82, 0.96)},
	"tie_brute": {"glb": "res://assets/fotg/cockpits/tie_ln.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.28, 0.18)},
	"marauder_shuttle": {"glb": "res://assets/fotg/cockpits/lambda.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.88, 0.42, 0.24)},
	"naboo_royal_j327": {"glb": "res://assets/fotg/cockpits/n1.glb", "eye": Vector3(0.0, 0.0, 0.0), "rot_y": 0.0, "accent": Color(0.52, 0.86, 1.0)},
}

# Chronologically ordered theaters (3956 BBY -> 35 ABY). Default start: Death Star (Episode IV, 0 BBY).
const THEATERS: Array = [
	{"id": "star_forge", "name": "Battle of the Star Forge", "era": "old_republic", "year_num": -3956.0, "year_label": "3956 BBY", "era_label": "THE OLD REPUBLIC", "timeline_label": "KOTOR: Rakatan Prime", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "SITH EMPIRE", "ally_ships": ["aurek", "ebon_hawk"], "enemy_ships": ["sith_fighter", "sith_interceptor", "sith_bomber", "sith_fury"], "ship": "aurek", "enemy_ship": "sith_fighter", "ally_cap": "res://assets/og/hammerhead.glb", "enemy_cap": "res://assets/og/sith_battlecruiser.glb", "card": "res://assets/maps/star_forge.jpg", "xy": [0.46, 0.24], "orbital": true, "music": "bald_mountain"},
	{"id": "naboo", "name": "Battle of Naboo", "era": "clone_wars", "year_num": -32.0, "year_label": "32 BBY", "era_label": "RISE OF THE SEPARATISTS", "timeline_label": "Episode I: The Phantom Menace", "ally_faction_name": "NABOO ROYAL GUARD", "enemy_faction_name": "TRADE FEDERATION", "ally_ships": ["n1", "naboo_royal_j327", "naboo_cruiser"], "enemy_ships": ["vulture_tpm", "vulture"], "ship": "n1", "enemy_ship": "vulture_tpm", "ally_cap": "res://assets/og/naboo_royal_j327.glb", "enemy_cap": "res://assets/fotg/lucrehulk.glb", "card": "res://assets/maps/naboo.jpg", "xy": [0.60, 0.72], "orbital": true, "music": "jupiter"},
	{"id": "geonosis", "name": "Battle of Geonosis", "era": "clone_wars", "year_num": -22.0, "year_label": "22 BBY", "era_label": "CLONE WARS", "timeline_label": "Episode II: Attack of the Clones", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "SEPARATIST CIS", "ally_ships": ["laat", "delta7", "delta7_plokoon", "delta7b", "v19", "twilight"], "enemy_ships": ["nantex", "vulture_tpm", "vulture", "cis_shuttle"], "ship": "laat", "enemy_ship": "nantex", "ally_cap": "res://assets/og/acclamator.glb", "enemy_cap": "res://assets/fotg/core_ship.glb", "card": "res://assets/maps/geonosis.jpg", "xy": [0.78, 0.74], "orbital": false, "music": "dvorak_scherzo"},
	{"id": "geonosis_rings", "name": "Geonosis Asteroid Ring", "era": "clone_wars", "year_num": -22.0, "year_label": "22 BBY", "era_label": "CLONE WARS", "timeline_label": "Episode II: Seismic Ring Chase", "ally_faction_name": "JEDI ORDER", "enemy_faction_name": "BOUNTY HUNTERS / CIS", "ally_ships": ["delta7", "delta7_plokoon", "delta7b", "v19", "twilight"], "enemy_ships": ["firespray", "nantex", "vulture"], "ship": "delta7", "enemy_ship": "firespray", "ally_cap": "res://assets/og/acclamator.glb", "enemy_cap": "res://assets/og/recusant.glb", "card": "res://assets/maps/geonosis_rings.jpg", "xy": [0.85, 0.76], "orbital": true, "music": "mercury"},
	{"id": "kamino", "name": "Battle of Kamino: Tipoca City", "era": "clone_wars", "year_num": -21.0, "year_label": "21 BBY", "era_label": "CLONE WARS", "timeline_label": "Clone Wars: Tipoca Defense", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "SEPARATIST CIS", "ally_ships": ["delta7b", "delta7", "delta7_plokoon", "arc170", "btlb_ywing", "twilight", "marauder_shuttle"], "enemy_ships": ["vulture", "tridroid", "hyena"], "ship": "delta7", "enemy_ship": "tridroid", "ally_cap": "res://assets/fotg/venator.glb", "enemy_cap": "res://assets/fotg/munificent.glb", "card": "res://assets/maps/kamino.jpg", "xy": [0.88, 0.62], "orbital": false, "music": "vivaldi_summer_storm"},
	{"id": "lucrehulk_dock", "name": "Lucrehulk Orbital Docking Spire", "era": "clone_wars", "year_num": -20.5, "year_label": "20 BBY", "era_label": "CLONE WARS", "timeline_label": "EC Henry Orbital Cargo Hub", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "TRADE FEDERATION / CIS", "ally_ships": ["arc170", "delta7b", "delta7_plokoon", "eta2_anakin", "vwing", "btlb_ywing", "z95", "twilight", "marauder_shuttle"], "enemy_ships": ["vulture", "tridroid", "hyena", "belbullab22"], "ship": "arc170", "enemy_ship": "vulture", "ally_cap": "res://assets/fotg/venator.glb", "enemy_cap": "res://assets/env/malevolence_aaa.glb", "card": "res://assets/maps/lucrehulk_dock.jpg", "xy": [0.66, 0.54], "orbital": true, "music": "mountain_king"},
	{"id": "umbara", "name": "Battle of Umbara: Shadow World", "era": "clone_wars", "year_num": -20.0, "year_label": "20 BBY", "era_label": "CLONE WARS", "timeline_label": "Clone Wars: Umbara Campaign", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "UMBARAN MILITIA", "ally_ships": ["z95", "delta7b", "delta7_plokoon", "btlb_ywing", "v19", "laat", "twilight", "marauder_shuttle"], "enemy_ships": ["umbaran_fighter", "vulture"], "ship": "z95", "enemy_ship": "umbaran_fighter", "ally_cap": "res://assets/fotg/venator.glb", "enemy_cap": "res://assets/fotg/lucrehulk.glb", "card": "res://assets/maps/umbara.jpg", "xy": [0.70, 0.44], "orbital": false, "music": "neptune"},
	{"id": "coruscant", "name": "Battle over Coruscant", "era": "clone_wars", "year_num": -19.0, "year_label": "19 BBY", "era_label": "CLONE WARS", "timeline_label": "Episode III: Revenge of the Sith", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "SEPARATIST CIS", "ally_ships": ["arc170", "eta2_anakin", "eta2_obiwan", "delta7b", "delta7_plokoon", "eta2_ahsoka", "eta2_mace", "vwing", "twilight", "marauder_shuttle", "naboo_royal_j327"], "enemy_ships": ["vulture", "tridroid", "belbullab22"], "ship": "arc170", "enemy_ship": "vulture", "ally_cap": "res://assets/fotg/venator.glb", "enemy_cap": "res://assets/env/providence_aaa.glb", "card": "res://assets/maps/coruscant.jpg", "xy": [0.52, 0.48], "orbital": true, "music": "dvorak_newworld4"},
	{"id": "cato_neimoidia", "name": "Order 66: Cato Neimoidia", "era": "clone_wars", "year_num": -19.0, "year_label": "19 BBY", "era_label": "ORDER 66", "timeline_label": "Episode III: Solo Jedi Escape (1 vs All)", "ally_faction_name": "JEDI ORDER (SOLO)", "enemy_faction_name": "REPUBLIC CLONE FLEET", "ally_ships": ["delta7_plokoon", "delta7", "delta7b", "eta2_anakin", "eta2_obiwan", "eta2_yoda", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau"], "enemy_ships": ["arc170", "vwing", "v19", "btlb_ywing", "laat"], "ship": "delta7_plokoon", "enemy_ship": "arc170", "ally_cap": "", "enemy_cap": "res://assets/fotg/venator.glb", "card": "res://assets/maps/cato_neimoidia.jpg", "xy": [0.58, 0.50], "orbital": false, "solo_jedi_escape": true, "music": "beethoven_7_allegretto"},
	{"id": "mustafar", "name": "Battle of Mustafar", "era": "clone_wars", "year_num": -19.0, "year_label": "19 BBY", "era_label": "CLONE WARS", "timeline_label": "Episode III: Volcanic Caldera", "ally_faction_name": "GALACTIC REPUBLIC", "enemy_faction_name": "SEPARATIST CIS", "ally_ships": ["eta2_mustafar", "eta2_anakin", "arc170", "vwing"], "enemy_ships": ["tridroid", "vulture", "belbullab22", "hyena"], "ship": "eta2_mustafar", "enemy_ship": "tridroid", "ally_cap": "res://assets/fotg/venator.glb", "enemy_cap": "res://assets/env/providence_aaa.glb", "card": "res://assets/maps/mustafar.jpg", "xy": [0.46, 0.72], "orbital": false, "music": "bald_mountain"},
	{"id": "the_maw", "name": "The Maw: Twin Black Holes", "era": "gcw", "year_num": -10.0, "year_label": "10 BBY", "era_label": "KESSEL RUN", "timeline_label": "Solo / Legends: Twin Singularity Cluster", "ally_faction_name": "SMUGGLERS & REBELS", "enemy_faction_name": "IMPERIAL MAW GARRISON", "ally_ships": ["falcon", "xwing", "awing", "ywing", "bwing", "uwing", "ghost", "mando_n1"], "enemy_ships": ["tie_interceptor", "tie_fighter", "tie_bomber", "tie_defender", "tie_brute"], "ship": "falcon", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/env/mc80_homeone_aaa.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/the_maw.jpg", "xy": [0.76, 0.42], "orbital": true, "music": "mars"},
	{"id": "narkina_5", "name": "Narkina 5: Imperial Prison Break", "era": "gcw", "year_num": -5.0, "year_label": "5 BBY", "era_label": "REBELLION RISING", "timeline_label": "Andor: One Way Out", "ally_faction_name": "REBEL CELL", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["fondor_haulcraft", "uwing", "xwing", "ywing", "awing", "ghost", "razor_crest", "marauder_shuttle"], "enemy_ships": ["tie_fighter", "tie_interceptor", "tie_reaper", "tie_brute"], "ship": "fondor_haulcraft", "enemy_ship": "tie_fighter", "ally_cap": "res://assets/fotg/gr75.glb", "enemy_cap": "res://assets/env/arquitens_aaa.glb", "card": "res://assets/maps/narkina_5.jpg", "xy": [0.68, 0.30], "orbital": false, "music": "beethoven_7_allegretto"},
	{"id": "atollon", "name": "Battle of Atollon: Thrawn's Blockade", "era": "gcw", "year_num": -2.0, "year_label": "2 BBY", "era_label": "REBEL CELL RISING", "timeline_label": "Rebels: Zero Hour", "ally_faction_name": "PHOENIX SQUADRON", "enemy_faction_name": "IMPERIAL BLOCKADE", "ally_ships": ["ghost", "fang_fighter", "awing", "xwing", "ywing", "fondor_haulcraft"], "enemy_ships": ["tie_defender", "tie_interceptor", "tie_brute", "tie_fighter"], "ship": "ghost", "enemy_ship": "tie_defender", "ally_cap": "res://assets/og/pelta_phoenix.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/atollon.jpg", "xy": [0.74, 0.24], "orbital": true, "music": "bach_toccata_fugue"},
	{"id": "lothal", "name": "Liberation of Lothal", "era": "gcw", "year_num": -1.2, "year_label": "1 BBY", "era_label": "REBEL CELL RISING", "timeline_label": "Rebels: Capital City & Imperial Dome", "ally_faction_name": "PHOENIX SQUADRON", "enemy_faction_name": "IMPERIAL GARRISON", "ally_ships": ["ghost", "awing", "xwing", "ywing", "fang_fighter", "fondor_haulcraft"], "enemy_ships": ["tie_defender", "tie_interceptor", "tie_brute", "tie_fighter"], "ship": "ghost", "enemy_ship": "tie_defender", "ally_cap": "res://assets/env/cr90_aaa.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/lothal.jpg", "xy": [0.78, 0.36], "orbital": false, "music": "jupiter"},
	{"id": "eadu", "name": "Eadu: Imperial Kyber Raid", "era": "gcw", "year_num": -0.5, "year_label": "0 BBY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Rogue One: Eadu Canyon Storm", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing"], "enemy_ships": ["tie_interceptor", "tie_brute", "tie_fighter", "tie_reaper"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "", "enemy_cap": "res://assets/env/arquitens_aaa.glb", "card": "res://assets/maps/eadu.jpg", "xy": [0.69, 0.66], "orbital": false, "music": "vivaldi_summer_storm"},
	{"id": "scarif", "name": "Battle of Scarif", "era": "gcw", "year_num": -0.3, "year_label": "0 BBY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Rogue One: A Star Wars Story", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "uwing", "ywing", "fang_fighter", "fondor_haulcraft"], "enemy_ships": ["tie_interceptor", "tie_reaper", "tie_brute", "tie_fighter"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/env/mc75_profundity_aaa.glb", "enemy_cap": "res://assets/fotg/shield-gate.glb", "card": "res://assets/maps/scarif.jpg", "xy": [0.75, 0.70], "orbital": false, "music": "jupiter"},
	{"id": "tatooine", "name": "Tatooine: Beggar's Canyon", "era": "gcw", "year_num": -0.2, "year_label": "0 BBY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode IV: Beggar's Canyon Run", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "mando_n1", "ywing", "awing", "falcon", "razor_crest", "snowspeeder"], "enemy_ships": ["tie_fighter", "tie_interceptor", "tie_brute", "tie_bomber", "tie_advanced", "firespray_boba"], "ship": "xwing", "enemy_ship": "tie_fighter", "ally_cap": "", "enemy_cap": "res://assets/env/arquitens_aaa.glb", "card": "res://assets/maps/tatooine.jpg", "xy": [0.72, 0.77], "orbital": false, "music": "dvorak_scherzo"},
	{"id": "death_star", "name": "Death Star Trench", "era": "gcw", "year_num": 0.0, "year_label": "0 BBY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode IV: A New Hope", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "ywing", "falcon"], "enemy_ships": ["tie_fighter", "tie_advanced"], "ship": "xwing", "enemy_ship": "tie_fighter", "ally_cap": "", "enemy_cap": "", "card": "res://assets/maps/death_star.jpg", "xy": [0.62, 0.23], "orbital": true, "music": "mars"},
	{"id": "fondor", "name": "Fondor Imperial Shipyards", "era": "gcw", "year_num": 1.0, "year_label": "1 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Orbital Drydock Raid", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "fondor_haulcraft", "awing", "ywing", "bwing", "uwing", "falcon"], "enemy_ships": ["tie_interceptor", "tie_brute", "tie_hunter", "tie_defender", "tie_fighter"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/env/mc80_liberty_aaa.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/fondor.jpg", "xy": [0.40, 0.45], "orbital": true, "music": "mercury"},
	{"id": "hoth", "name": "Hoth: Echo Base", "era": "gcw", "year_num": 3.0, "year_label": "3 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode V: The Empire Strikes Back", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["snowspeeder", "xwing"], "enemy_ships": ["tie_fighter", "tie_bomber"], "ship": "snowspeeder", "enemy_ship": "tie_fighter", "ally_cap": "res://assets/fotg/gr75.glb", "enemy_cap": "res://assets/fotg/isd.glb", "card": "res://assets/maps/hoth.jpg", "xy": [0.60, 0.81], "orbital": false, "music": "mars"},
	{"id": "hoth_asteroids", "name": "Hoth Asteroid Field Chase", "era": "gcw", "year_num": 3.05, "year_label": "3 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode V: Asteroid Field", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["falcon", "xwing"], "enemy_ships": ["tie_fighter", "tie_bomber"], "ship": "falcon", "enemy_ship": "tie_fighter", "ally_cap": "", "enemy_cap": "res://assets/fotg/isd.glb", "card": "res://assets/maps/hoth_asteroids.jpg", "xy": [0.44, 0.82], "orbital": true, "music": "vivaldi_summer_storm"},
	{"id": "bespin_day", "name": "Bespin: Tibanna Gas Mines", "era": "gcw", "year_num": 3.1, "year_label": "3 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode V: Tibanna Gas Platforms", "ally_faction_name": "BESPIN WING GUARD", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["cloud_car", "xwing", "awing"], "enemy_ships": ["tie_fighter", "tie_interceptor"], "ship": "cloud_car", "enemy_ship": "tie_fighter", "ally_cap": "res://assets/fotg/cr90.glb", "enemy_cap": "res://assets/fotg/isd.glb", "card": "res://assets/maps/bespin_day.jpg", "xy": [0.58, 0.75], "orbital": false, "music": "jupiter"},
	{"id": "bespin_sunset", "name": "Bespin: Cloud City", "era": "gcw", "year_num": 3.2, "year_label": "3 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode V: Cloud City (Sunset)", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "awing", "falcon", "cloud_car"], "enemy_ships": ["tie_interceptor", "tie_fighter", "firespray_boba"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/fotg/cr90.glb", "enemy_cap": "res://assets/fotg/isd.glb", "card": "res://assets/maps/cloud_city.jpg", "xy": [0.56, 0.77], "orbital": false, "music": "rachmaninoff_paganini"},
	{"id": "endor_executor", "name": "Battle of Endor: Executor", "era": "gcw", "year_num": 4.0, "year_label": "4 ABY", "era_label": "GALACTIC CIVIL WAR", "timeline_label": "Episode VI: Return of the Jedi", "ally_faction_name": "REBEL ALLIANCE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "awing", "bwing", "ywing", "falcon", "ewing"], "enemy_ships": ["tie_interceptor", "tie_interceptor_181", "tie_defender", "tie_phantom", "lambda", "tie_fighter"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/env/mc80_homeone_aaa.glb", "enemy_cap": "res://assets/fotg/executor.glb", "card": "res://assets/env/endor_executor.jpg", "xy": [0.24, 0.72], "orbital": true, "music": "dvorak_newworld4"},
	{"id": "mandalore", "name": "Mandalore: Night of a Thousand Tears", "era": "gcw", "year_num": 5.0, "year_label": "5 ABY", "era_label": "GREAT PURGE OF MANDALORE", "timeline_label": "Night of a Thousand Tears", "ally_faction_name": "MANDALORE", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["gauntlet", "fang_fighter", "mando_n1", "razor_crest", "firespray_boba", "xwing"], "enemy_ships": ["tie_bomber", "tie_interceptor", "tie_brute", "tie_fighter"], "ship": "gauntlet", "enemy_ship": "tie_bomber", "ally_cap": "res://assets/env/cr90_aaa.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/mandalore.jpg", "xy": [0.64, 0.34], "orbital": false, "music": "beethoven_7_allegretto"},
	{"id": "jakku", "name": "Battle of Jakku: Graveyard of Giants", "era": "gcw", "year_num": 5.2, "year_label": "5 ABY", "era_label": "FALL OF THE EMPIRE", "timeline_label": "Galactic Concordance", "ally_faction_name": "NEW REPUBLIC", "enemy_faction_name": "GALACTIC EMPIRE", "ally_ships": ["xwing", "awing", "bwing", "ywing", "uwing", "falcon", "razor_crest", "mando_n1"], "enemy_ships": ["tie_interceptor", "tie_fighter", "tie_bomber", "tie_brute"], "ship": "xwing", "enemy_ship": "tie_interceptor", "ally_cap": "res://assets/env/mc80_homeone_aaa.glb", "enemy_cap": "res://assets/env/isd2_aaa.glb", "card": "res://assets/maps/jakku.jpg", "xy": [0.36, 0.56], "orbital": false, "music": "saturn"},
	{"id": "dathomir", "name": "Battle of Dathomir: Thrawn's Return", "era": "gcw", "year_num": 9.0, "year_label": "9 ABY", "era_label": "NEW REPUBLIC", "timeline_label": "Ahsoka: Orbital Blockade Over Dathomir", "ally_faction_name": "NEW REPUBLIC", "enemy_faction_name": "THRAWN & IMPERIAL REMNANT", "ally_ships": ["ewing", "xwing", "awing", "bwing", "mando_n1", "ghost", "t6_shuttle"], "enemy_ships": ["tie_defender", "tie_interceptor", "tie_fighter", "tie_brute", "tie_bomber"], "ship": "ewing", "enemy_ship": "tie_defender", "ally_cap": "res://assets/env/mc80_liberty_aaa.glb", "enemy_cap": "res://assets/env/peridea_chimaera_kintsugi_aaa.glb", "card": "res://assets/maps/dathomir.jpg", "xy": [0.71, 0.31], "orbital": true, "music": "bach_toccata_fugue"},
	{"id": "mon_cala", "name": "Battle of Calamari: World Devastators", "era": "gcw", "year_num": 10.0, "year_label": "10 ABY", "era_label": "NEW REPUBLIC", "timeline_label": "Dark Empire: World Devastators", "ally_faction_name": "ROGUE SQUADRON", "enemy_faction_name": "IMPERIAL REMNANT", "ally_ships": ["vwing_airspeeder", "xwing", "awing", "ywing", "bwing", "snowspeeder"], "enemy_ships": ["tie_droid", "tie_interceptor", "tie_bomber", "tie_fighter"], "ship": "vwing_airspeeder", "enemy_ship": "tie_droid", "ally_cap": "", "enemy_cap": "", "card": "res://assets/maps/mon_cala.jpg", "xy": [0.80, 0.28], "orbital": false, "music": "dvorak_newworld4"},
	{"id": "vong_coruscant", "name": "Yuuzhan Vong: Worldship Over Coruscant", "era": "sequel", "year_num": 27.0, "year_label": "27 ABY", "era_label": "NEW JEDI ORDER", "timeline_label": "Legends: Yuuzhan Vong War", "ally_faction_name": "NEW REPUBLIC", "enemy_faction_name": "YUUZHAN VONG", "ally_ships": ["xj_wing", "ewing", "clawcraft", "xwing", "awing"], "enemy_ships": ["vong_coralskipper", "vong_gunship"], "ship": "xj_wing", "enemy_ship": "vong_coralskipper", "ally_cap": "res://assets/fotg/homeone.glb", "enemy_cap": "res://assets/env/vong_worldship_aaa.glb", "card": "res://assets/maps/vong_worldship.jpg", "xy": [0.56, 0.39], "orbital": true, "music": "saturn"},
	{"id": "starkiller_base", "name": "Assault on Starkiller Base", "era": "sequel", "year_num": 34.0, "year_label": "34 ABY", "era_label": "SEQUEL TRILOGY", "timeline_label": "Episode VII: The Force Awakens", "ally_faction_name": "THE RESISTANCE", "enemy_faction_name": "FIRST ORDER", "ally_ships": ["xwing_t70_blue", "xwing_t70", "rz2_awing", "falcon"], "enemy_ships": ["fo_tie", "fo_tie_sf", "fo_tie_interceptor", "fo_tie_bomber"], "ship": "xwing_t70_blue", "enemy_ship": "fo_tie_sf", "ally_cap": "", "enemy_cap": "", "card": "res://assets/maps/starkiller_base.jpg", "xy": [0.16, 0.34], "orbital": false, "music": "mountain_king"},
	{"id": "supremacy_dqar", "name": "Battle of D'Qar & The Supremacy", "era": "sequel", "year_num": 34.2, "year_label": "34 ABY", "era_label": "SEQUEL TRILOGY", "timeline_label": "Episode VIII: The Last Jedi", "ally_faction_name": "THE RESISTANCE", "enemy_faction_name": "FIRST ORDER", "ally_ships": ["xwing_t70_blue", "xwing_t70", "rz2_awing", "bwing", "falcon"], "enemy_ships": ["fo_tie_sf", "fo_tie_interceptor", "fo_tie_bomber", "fo_tie"], "ship": "xwing_t70_blue", "enemy_ship": "fo_tie_interceptor", "ally_cap": "res://assets/env/mc95_cruiser_aaa.glb", "enemy_cap": "res://assets/env/supremacy_mega_aaa.glb", "card": "res://assets/maps/supremacy_battle.jpg", "xy": [0.27, 0.42], "orbital": true, "music": "mars"},
	{"id": "sinta_glacier", "name": "Sinta Glacier Colony", "era": "sequel", "year_num": 34.8, "year_label": "35 ABY", "era_label": "SEQUEL TRILOGY", "timeline_label": "Episode IX: Lightspeed Skipping", "ally_faction_name": "THE RESISTANCE", "enemy_faction_name": "FIRST ORDER", "ally_ships": ["falcon", "xwing_t70_orange", "xwing_t70_blue", "rz2_awing"], "enemy_ships": ["fo_tie_sf", "fo_tie_interceptor", "fo_tie"], "ship": "falcon", "enemy_ship": "fo_tie_sf", "ally_cap": "", "enemy_cap": "res://assets/og/finalizer.glb", "card": "res://assets/maps/sinta_glacier.jpg", "xy": [0.19, 0.27], "orbital": true, "music": "mercury"},
	{"id": "exegol", "name": "Battle of Exegol: The Final Order", "era": "sequel", "year_num": 35.0, "year_label": "35 ABY", "era_label": "SEQUEL TRILOGY", "timeline_label": "Episode IX: Rise of Skywalker", "ally_faction_name": "CITIZENS FLEET", "enemy_faction_name": "SITH ETERNAL", "ally_ships": ["xwing_t70_orange", "xwing_t70_blue", "xwing_t70", "rz2_awing", "falcon", "mando_n1", "fondor_haulcraft", "marauder_shuttle", "naboo_royal_j327", "razor_crest", "fang_fighter", "twilight", "ghost", "xwing", "awing", "ywing", "bwing", "uwing", "ewing", "xj_wing", "vwing_airspeeder", "snowspeeder", "cloud_car", "ravenclaw", "moldycrow", "yt2400", "punishing_one", "mist_hunter", "arc170", "z95", "btlb_ywing", "v19", "vwing", "laat", "n1", "naboo_cruiser", "delta7", "delta7_plokoon", "delta7b", "eta2_anakin", "eta2_obiwan", "eta2_ahsoka", "eta2_mace", "eta2_yoda", "eta2_mustafar", "eta2_utapau", "gauntlet", "t6_shuttle", "nu_shuttle", "firespray", "aurek", "ebon_hawk"], "enemy_ships": ["fo_tie_interceptor", "fo_tie_sf", "fo_tie", "tie_defender", "tie_brute"], "ship": "xwing_t70_orange", "enemy_ship": "fo_tie_interceptor", "ally_cap": "res://assets/env/mc95_cruiser_aaa.glb", "enemy_cap": "res://assets/og/finalizer.glb", "card": "res://assets/maps/exegol.jpg", "xy": [0.12, 0.21], "orbital": false, "music": "bald_mountain"},
]

const MISSIONS: Array = []

const GALAXY_PLANETS: Array = [
	{"id": "coruscant", "label": "Coruscant", "kind": "theater", "era": "clone_wars", "xy": [0.51, 0.45], "card": "res://assets/maps/coruscant.jpg"},
	{"id": "endor_executor", "label": "Endor", "kind": "theater", "era": "gcw", "xy": [0.22, 0.68], "card": "res://assets/env/endor_executor.jpg"},
	{"id": "bespin_sunset", "label": "Bespin", "kind": "theater", "era": "gcw", "xy": [0.30, 0.76], "card": "res://assets/maps/cloud_city.jpg"},
	{"id": "hoth", "label": "Hoth", "kind": "theater", "era": "gcw", "xy": [0.39, 0.84], "card": "res://assets/maps/hoth.jpg"},
	{"id": "scarif", "label": "Scarif", "kind": "theater", "era": "gcw", "xy": [0.76, 0.79], "card": "res://assets/maps/scarif.jpg"},
	{"id": "tatooine", "label": "Tatooine", "kind": "theater", "era": "gcw", "xy": [0.72, 0.77], "card": "res://assets/maps/tatooine.jpg"},
	{"id": "geonosis", "label": "Geonosis", "kind": "theater", "era": "clone_wars", "xy": [0.82, 0.70], "card": "res://assets/maps/geonosis.jpg"},
	{"id": "death_star", "label": "Death Star", "kind": "theater", "era": "gcw", "xy": [0.62, 0.22], "card": "res://assets/maps/death_star.jpg"},
	{"id": "mandalore", "label": "Mandalore", "kind": "theater", "era": "gcw", "xy": [0.62, 0.34], "card": "res://assets/maps/mandalore.jpg"},
	{"id": "naboo", "label": "Naboo", "kind": "theater", "era": "clone_wars", "xy": [0.62, 0.74], "card": "res://assets/maps/naboo.jpg"},
	{"id": "kamino", "label": "Kamino", "kind": "theater", "era": "clone_wars", "xy": [0.89, 0.62], "card": "res://assets/maps/kamino.jpg"},
	{"id": "umbara", "label": "Umbara", "kind": "theater", "era": "clone_wars", "xy": [0.70, 0.44], "card": "res://assets/maps/umbara.jpg"},
	{"id": "atollon", "label": "Atollon", "kind": "theater", "era": "gcw", "xy": [0.74, 0.22], "card": "res://assets/maps/atollon.jpg"},
	{"id": "hoth_asteroids", "label": "Asteroids", "kind": "theater", "era": "gcw", "xy": [0.33, 0.85], "card": "res://assets/maps/hoth_asteroids.jpg"},
	{"id": "jakku", "label": "Jakku", "kind": "theater", "era": "gcw", "xy": [0.36, 0.56], "card": "res://assets/maps/jakku.jpg"},
	{"id": "mon_cala", "label": "Mon Cala", "kind": "theater", "era": "gcw", "xy": [0.84, 0.28], "card": "res://assets/maps/mon_cala.jpg"},
	{"id": "star_forge", "label": "Star Forge", "kind": "theater", "era": "old_republic", "xy": [0.46, 0.24], "card": "res://assets/maps/star_forge.jpg"},
	{"id": "geonosis_rings", "label": "Geo Rings", "kind": "theater", "era": "clone_wars", "xy": [0.85, 0.78], "card": "res://assets/maps/geonosis_rings.jpg"},
	{"id": "lucrehulk_dock", "label": "Lucrehulk", "kind": "theater", "era": "clone_wars", "xy": [0.66, 0.54], "card": "res://assets/maps/lucrehulk_dock.jpg"},
	{"id": "mustafar", "label": "Mustafar", "kind": "theater", "era": "clone_wars", "xy": [0.46, 0.72], "card": "res://assets/maps/mustafar.jpg"},
	{"id": "cato_neimoidia", "label": "Cato Neimoidia", "kind": "theater", "era": "clone_wars", "xy": [0.58, 0.50], "card": "res://assets/maps/cato_neimoidia.jpg"},
	{"id": "fondor", "label": "Fondor", "kind": "theater", "era": "gcw", "xy": [0.38, 0.45], "card": "res://assets/maps/fondor.jpg"},
	{"id": "vong_coruscant", "label": "Vong War", "kind": "theater", "era": "sequel", "xy": [0.56, 0.39], "card": "res://assets/maps/vong_worldship.jpg"},
	{"id": "starkiller_base", "label": "Starkiller", "kind": "theater", "era": "sequel", "xy": [0.16, 0.34], "card": "res://assets/maps/starkiller_base.jpg"},
	{"id": "supremacy_dqar", "label": "D'Qar", "kind": "theater", "era": "sequel", "xy": [0.27, 0.42], "card": "res://assets/maps/supremacy_battle.jpg"},
	{"id": "narkina_5", "label": "Narkina 5", "kind": "theater", "era": "gcw", "xy": [0.73, 0.34], "card": "res://assets/maps/narkina_5.jpg"},
	{"id": "lothal", "label": "Lothal", "kind": "theater", "era": "gcw", "xy": [0.78, 0.36], "card": "res://assets/maps/lothal.jpg"},
	{"id": "eadu", "label": "Eadu", "kind": "theater", "era": "gcw", "xy": [0.69, 0.66], "card": "res://assets/maps/eadu.jpg"},
	{"id": "dathomir", "label": "Dathomir", "kind": "theater", "era": "gcw", "xy": [0.71, 0.31], "card": "res://assets/maps/dathomir.jpg"},
	{"id": "the_maw", "label": "The Maw", "kind": "theater", "era": "gcw", "xy": [0.76, 0.42], "card": "res://assets/maps/the_maw.jpg"},
	{"id": "sinta_glacier", "label": "Sinta Glacier", "kind": "theater", "era": "sequel", "xy": [0.19, 0.27], "card": "res://assets/maps/sinta_glacier.jpg"},
	{"id": "exegol", "label": "Exegol", "kind": "theater", "era": "sequel", "xy": [0.12, 0.21], "card": "res://assets/maps/exegol.jpg"},
]


const WING_FOLD_SPECS: Dictionary = {
	"xwing": [{"node": "WingTopLeft", "axis": "z", "angle": -0.2618, "cannon": 0, "engine": 0}, {"node": "WingTopRight", "axis": "z", "angle": 0.2618, "cannon": 1, "engine": 1}, {"node": "WingBottomLeft", "axis": "z", "angle": 0.2618, "cannon": 2, "engine": 2}, {"node": "WingBottomRight", "axis": "z", "angle": -0.2618, "cannon": 3, "engine": 3}],
	"xwing_t70": [{"node": "WingTopLeft", "axis": "z", "angle": -0.2443, "cannon": 0, "engine": 0}, {"node": "WingTopRight", "axis": "z", "angle": 0.2443, "cannon": 1, "engine": 1}, {"node": "WingBottomLeft", "axis": "z", "angle": 0.2443, "cannon": 2, "engine": 2}, {"node": "WingBottomRight", "axis": "z", "angle": -0.2443, "cannon": 3, "engine": 3}],
	"xwing_t70_blue": [{"node": "WingTopLeft", "axis": "z", "angle": -0.2443, "cannon": 0, "engine": 0}, {"node": "WingTopRight", "axis": "z", "angle": 0.2443, "cannon": 1, "engine": 1}, {"node": "WingBottomLeft", "axis": "z", "angle": 0.2443, "cannon": 2, "engine": 2}, {"node": "WingBottomRight", "axis": "z", "angle": -0.2443, "cannon": 3, "engine": 3}],
	"xwing_t70_orange": [{"node": "WingTopLeft", "axis": "z", "angle": -0.2443, "cannon": 0, "engine": 0}, {"node": "WingTopRight", "axis": "z", "angle": 0.2443, "cannon": 1, "engine": 1}, {"node": "WingBottomLeft", "axis": "z", "angle": 0.2443, "cannon": 2, "engine": 2}, {"node": "WingBottomRight", "axis": "z", "angle": -0.2443, "cannon": 3, "engine": 3}],
	"xj_wing": [{"node": "WingTopLeft", "axis": "z", "angle": -0.2618, "cannon": 0, "engine": 0}, {"node": "WingTopRight", "axis": "z", "angle": 0.2618, "cannon": 1, "engine": 1}, {"node": "WingBottomLeft", "axis": "z", "angle": 0.2618, "cannon": 2, "engine": 2}, {"node": "WingBottomRight", "axis": "z", "angle": -0.2618, "cannon": 3, "engine": 3}],
	"arc170": [{"node": "WingTopLeft_A", "axis": "z", "angle": -0.4328}, {"node": "WingTopRight_A", "axis": "z", "angle": 0.4328}, {"node": "WingBottomLeft_A", "axis": "z", "angle": 0.2670}, {"node": "WingBottomRight_A", "axis": "z", "angle": -0.2670}],
	"eta2_anakin": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"eta2_obiwan": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"eta2_ahsoka": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"eta2_mace": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"eta2_mustafar": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"eta2_utapau": [{"node": "WingTopLeft", "axis": "z", "angle": 1.04}, {"node": "WingTopRight", "axis": "z", "angle": -1.04}, {"node": "WingBottomLeft", "axis": "z", "angle": -1.44}, {"node": "WingBottomRight", "axis": "z", "angle": 1.44}],
	"uwing": [{"node": "WingLeft", "axis": "y", "angle": -2.20}, {"node": "WingRight", "axis": "y", "angle": 2.20}],
	"bwing": [{"node": "WingLeft", "axis": "z", "angle": -1.54, "cannon": 2}, {"node": "WingRight", "axis": "z", "angle": 1.54, "cannon": 1}],
	"vwing": [{"node": "WingUpperLeft", "axis": "x", "angle": 1.05}, {"node": "WingUpperRight", "axis": "x", "angle": 1.05}, {"node": "WingLowerLeft", "axis": "x", "angle": -1.24}, {"node": "WingLowerRight", "axis": "x", "angle": -1.24}],
	"v19": [{"node": "WingLeft", "axis": "z", "angle": 1.92, "cannon": 0}, {"node": "WingRight", "axis": "z", "angle": -1.92, "cannon": 1}, {"node": "WingCenter", "axis": "x", "angle": 2.88}],
	"lambda": [{"node": "WingLeft", "axis": "z", "angle": 2.05}, {"node": "WingRight", "axis": "z", "angle": -2.05}],
	"nu_shuttle": [{"node": "WingLeft", "axis": "z", "angle": 1.95}, {"node": "WingRight", "axis": "z", "angle": -1.95}],
	"assault_gunboat": [{"node": "WingLeft", "axis": "z", "angle": 1.35}, {"node": "WingRight", "axis": "z", "angle": -1.35}],
	"tie_hunter": [{"node": "S-Foil_TL", "axis": "z", "angle": -0.34, "pivot": Vector3(2.72, 0.0, 0.0), "cannon": 1}, {"node": "S-Foil_TR", "axis": "z", "angle": 0.34, "pivot": Vector3(-2.72, 0.0, 0.0), "cannon": 2}, {"node": "S-Foil_BL", "axis": "z", "angle": 0.34, "pivot": Vector3(2.72, 0.0, 0.0), "cannon": 3}, {"node": "S-Foil_BR", "axis": "z", "angle": -0.34, "pivot": Vector3(-2.72, 0.0, 0.0), "cannon": 0}],
	"sith_fury": [{"node": "Wing_TL", "axis": "z", "angle": -0.26, "pivot": Vector3(3.69, 0.34, -9.64)}, {"node": "Wing_TR", "axis": "z", "angle": 0.26, "pivot": Vector3(-3.69, 0.34, -9.64)}, {"node": "Wing_BL", "axis": "z", "angle": 0.26, "pivot": Vector3(3.69, -0.34, -9.64)}, {"node": "Wing_BR", "axis": "z", "angle": -0.26, "pivot": Vector3(-3.69, -0.34, -9.64)}],
	"aurek": [{"node": "wing01", "extra": "gun01", "axis": "z", "angle": 1.15, "pivot": Vector3(0.70, -0.15, -2.98), "cannon": 0}, {"node": "wing02", "extra": "gun02", "axis": "z", "angle": -1.15, "pivot": Vector3(-0.70, -0.15, -2.98), "cannon": 1}],
	"twilight": [{"node": "WingVentral", "axis": "z", "angle": -1.5970, "cannon": 1}],
	"marauder_shuttle": [{"node": "WingLeft", "axis": "z", "angle": 1.65}, {"node": "WingRight", "axis": "z", "angle": -1.65}],
}

const LANDING_ONLY_WING_SHIPS: Array[String] = [
	"vwing", "v19", "lambda", "sentinel_shuttle", "nu_shuttle",
	"t6_shuttle", "cis_shuttle", "tie_reaper", "gauntlet",
	"assault_gunboat", "twilight", "marauder_shuttle",
	"vulture", "vulture_tpm", "hyena", "tie_droid",
]

static func is_landing_only_wing_ship(ship_id: String) -> bool:
	return ship_id in LANDING_ONLY_WING_SHIPS

func has_foldable_wings(ship_id: String) -> bool:
	return WING_FOLD_SPECS.has(ship_id)

static func is_hero_ship(ship_id: String) -> bool:
	return HERO_SHIPS.has(ship_id)

static func is_unique_hero_ship(ship_id: String) -> bool:
	return HERO_SHIPS.has(ship_id) or ship_id in ["eta2_mustafar", "eta2_utapau"]

static func get_pool_heroes(pool: Array) -> Array[String]:
	var out: Array[String] = []
	for item in pool:
		var sid: String = str(item)
		if HERO_SHIPS.has(sid) and not out.has(sid):
			out.append(sid)
	return out

static func get_pool_regulars(pool: Array) -> Array[String]:
	var out: Array[String] = []
	for item in pool:
		var sid: String = str(item)
		if not HERO_SHIPS.has(sid) and not out.has(sid):
			out.append(sid)
	return out

func get_chase_camera_profile(ship_id: String) -> Dictionary:
	if ship_id == "bwing":
		return {"back": 1.84, "height": 0.88, "look_up": 0.46, "close_back": 1.32, "close_height": 0.68}
	if ship_id in ["lambda", "sentinel_shuttle", "nu_shuttle", "t6_shuttle", "cis_shuttle", "marauder_shuttle"]:
		return {"back": 1.90, "height": 0.88, "look_up": 0.46, "close_back": 1.36, "close_height": 0.68}
	if ship_id in ["firespray", "firespray_boba"]:
		return {"back": 1.82, "height": 0.88, "look_up": 0.46, "close_back": 1.30, "close_height": 0.68}
	if ship_id.begins_with("eta2"):
		return {"back": 1.50, "height": 0.54, "look_up": 0.21, "close_back": 1.00, "close_height": 0.40}
	if ship_id in ["falcon", "ghost", "ebon_hawk", "yt2400", "moldycrow", "ravenclaw", "vt49", "sith_fury", "naboo_cruiser", "naboo_royal_j327", "fondor_haulcraft", "punishing_one", "mist_hunter", "skipray", "uwing", "v19", "laat", "vong_gunship"]:
		return {"back": 1.64, "height": 0.58, "look_up": 0.27, "close_back": 1.15, "close_height": 0.44}
	return {"back": 1.46, "height": 0.40, "look_up": 0.14, "close_back": 0.96, "close_height": 0.29}

func get_ships_for_era(era_filter: String = "all") -> Array[String]:
	var keys: Array[String] = []
	for k in SHIPS.keys():
		var sid: String = str(k)
		if era_filter == "all":
			keys.append(sid)
		else:
			var sp: Dictionary = SHIPS[sid]
			if str(sp.get("era", "gcw")) == era_filter:
				keys.append(sid)
	keys.sort_custom(func(a: String, b: String) -> bool:
		return str(SHIPS[a]["name"]) < str(SHIPS[b]["name"])
	)
	return keys

func _axis_vec(axis_str: String) -> Vector3:
	if axis_str == "x":
		return Vector3.RIGHT
	if axis_str == "y":
		return Vector3.UP
	return Vector3.BACK

func _transform_to_ancestor(node: Node3D, ancestor: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf

func setup_wing_pivots(model_root: Node3D, ship_id: String, start_folded: bool = false) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	if model_root == null or not WING_FOLD_SPECS.has(ship_id):
		return out
	var entries: Array = WING_FOLD_SPECS[ship_id]
	for ed in entries:
		var wn_name: String = str(ed["node"])
		var found := model_root.find_child(wn_name, true, false) as Node3D
		if found == null:
			continue
		var target_node: Node3D = found
		if ed.has("pivot"):
			var p_parent := found.get_parent() as Node3D
			if p_parent != null:
				var piv := Node3D.new()
				piv.name = wn_name + "_Pivot"
				piv.position = ed["pivot"] as Vector3
				p_parent.add_child(piv)
				found.owner = null
				p_parent.remove_child(found)
				piv.add_child(found)
				found.position -= piv.position
				if ed.has("extra"):
					var extra_n := model_root.find_child(str(ed["extra"]), true, false) as Node3D
					if extra_n != null and extra_n.get_parent() != null:
						extra_n.owner = null
						extra_n.get_parent().remove_child(extra_n)
						piv.add_child(extra_n)
						extra_n.position -= piv.position
				target_node = piv
		var c_slots: Array[int] = []
		if ed.has("cannons") and ed["cannons"] is Array:
			for cs_v in (ed["cannons"] as Array):
				var cs_i: int = int(cs_v)
				if cs_i >= 0 and not (cs_i in c_slots):
					c_slots.append(cs_i)
		var single_c: int = int(ed.get("cannon", -1))
		if single_c >= 0 and not (single_c in c_slots):
			c_slots.append(single_c)
		var info := {
			"node": target_node,
			"rest_basis": target_node.basis,
			"axis": _axis_vec(str(ed.get("axis", "z"))),
			"angle": float(ed.get("angle", 0.0)),
			"cannon": c_slots[0] if not c_slots.is_empty() else -1,
			"cannons": c_slots,
		}
		if ed.has("engine"):
			var eng_n := model_root.get_node_or_null("EngineGlow_%d" % int(ed["engine"])) as Node3D
			if eng_n != null and eng_n.get_parent() == model_root:
				var w_to_r := _transform_to_ancestor(target_node, model_root)
				var saved_xf := eng_n.transform
				model_root.remove_child(eng_n)
				target_node.add_child(eng_n)
				eng_n.transform = w_to_r.affine_inverse() * saved_xf
		out.append(info)
	if start_folded and not out.is_empty():
		set_wing_fold_amount(out, 1.0)
	return out

func _collect_landing_gear_nodes(model_root: Node3D) -> Array[Node3D]:
	var found: Array[Node3D] = []
	if model_root == null or not is_instance_valid(model_root):
		return found
	var stack: Array[Node] = [model_root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is Node3D:
			var nl := String(cur.name).to_lower()
			if nl == "gear" or nl == "landinggear" or nl == "landing_gear":
				found.append(cur as Node3D)
				continue
		for ch in cur.get_children():
			stack.append(ch)
	return found

func has_landing_gear(model_root: Node3D) -> bool:
	return not _collect_landing_gear_nodes(model_root).is_empty()

func _is_articulated_gear_root(gn: Node3D) -> bool:
	if gn == null or not is_instance_valid(gn):
		return false
	return gn.find_child("GearStrutFront", true, false) != null or gn.find_child("GearStrutLeft", true, false) != null

func _smooth_gear(x: float) -> float:
	var c := clampf(x, 0.0, 1.0)
	return c * c * (3.0 - 2.0 * c)

func set_landing_gear_state(model_root: Node3D, deploy_t: float) -> void:
	var gear_nodes := _collect_landing_gear_nodes(model_root)
	if gear_nodes.is_empty():
		return
	var t := clampf(deploy_t, 0.0, 1.0)
	for gn in gear_nodes:
		if _is_articulated_gear_root(gn):
			# Two-phase mechanical sequence:
			# Phase 1 (deploy_t 1.0 -> 0.32): telescoping struts pivot up/aft into wheel wells while doors stay open
			# Phase 2 (deploy_t 0.38 -> 0.00): hinged bay doors swing flush closed against ventral fuselage
			var strut_ret: float = _smooth_gear((1.0 - t) / 0.68)
			var door_close: float = _smooth_gear((0.38 - t) / 0.38)
			gn.visible = true
			var strut_specs: Array = [
				["GearStrutFront", 104.0, 0.0],
				["GearStrutLeft", 102.0, -18.0],
				["GearStrutRight", 102.0, 18.0],
			]
			for ss in strut_specs:
				var sn := gn.find_child(str(ss[0]), true, false) as Node3D
				if sn == null:
					continue
				if not sn.has_meta("gear_rest_basis"):
					sn.set_meta("gear_rest_basis", sn.basis)
				var rest_b: Basis = sn.get_meta("gear_rest_basis") as Basis
				var rx: float = deg_to_rad(float(ss[1]) * strut_ret)
				var rz: float = deg_to_rad(float(ss[2]) * strut_ret)
				var rot_b := Basis(Vector3.RIGHT, rx) * Basis(Vector3.BACK, rz)
				sn.basis = rest_b * rot_b
				sn.visible = (t > 0.30)
			var door_specs: Array = [
				["GearDoorFront", -85.0],
				["GearDoorLeft", -85.0],
				["GearDoorRight", 85.0],
			]
			for ds in door_specs:
				var dn := gn.find_child(str(ds[0]), true, false) as Node3D
				if dn == null:
					continue
				if not dn.has_meta("gear_rest_basis"):
					dn.set_meta("gear_rest_basis", dn.basis)
				var rest_db: Basis = dn.get_meta("gear_rest_basis") as Basis
				var dz: float = deg_to_rad(float(ds[1]) * door_close)
				dn.basis = rest_db * Basis(Vector3.BACK, dz)
				dn.visible = true
			for wn_name in ["GearWellFront", "GearWellLeft", "GearWellRight"]:
				var wn := gn.find_child(wn_name, true, false) as Node3D
				if wn != null:
					wn.visible = (t > 0.04)
			continue
		if not gn.has_meta("gear_rest_pos"):
			gn.set_meta("gear_rest_pos", gn.position)
			gn.set_meta("gear_rest_scale", gn.scale)
			var retract_y: float = 0.08
			if gn is MeshInstance3D and (gn as MeshInstance3D).mesh != null:
				retract_y = maxf(0.05, (gn as MeshInstance3D).mesh.get_aabb().size.y * 1.15)
			else:
				var gb := _calc_aabb(gn)
				if gb.size.y > 0.01:
					retract_y = gb.size.y * 1.15
			gn.set_meta("gear_retract_y", retract_y)
		var rest_pos: Vector3 = gn.get_meta("gear_rest_pos") as Vector3
		var rest_scale: Vector3 = gn.get_meta("gear_rest_scale") as Vector3
		var ret_y: float = float(gn.get_meta("gear_retract_y"))
		gn.position = rest_pos + Vector3(0.0, (1.0 - t) * ret_y, 0.0)
		gn.scale = rest_scale * lerpf(0.15, 1.0, t)
		gn.visible = (t > 0.02)

func set_wing_fold_amount(pivots: Array, fold_t: float) -> void:
	var t := clampf(fold_t, 0.0, 1.0)
	for wd in pivots:
		var wn: Node3D = wd["node"] as Node3D
		if wn == null or not is_instance_valid(wn):
			continue
		var rest_b: Basis = wd["rest_basis"]
		var ax: Vector3 = wd["axis"]
		var ang: float = float(wd["angle"]) * t
		wn.basis = Basis(Quaternion(ax, ang)) * rest_b

func _collect_mesh_verts_in_root(node: Node, model_root: Node3D, skip_nodes: Dictionary, out: PackedVector3Array) -> void:
	if node == null or skip_nodes.has(node.get_instance_id()):
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var to_root := _transform_to_ancestor(mi, model_root)
			for s in range(mi.mesh.get_surface_count()):
				var arr := mi.mesh.surface_get_arrays(s)
				if arr.size() > Mesh.ARRAY_VERTEX and arr[Mesh.ARRAY_VERTEX] is PackedVector3Array:
					for v in (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array):
						out.append(to_root * v)
	for ch in node.get_children():
		_collect_mesh_verts_in_root(ch, model_root, skip_nodes, out)

func _min_dist_to_verts(verts: PackedVector3Array, pt: Vector3) -> float:
	var best_sq: float = 1.0e20
	for v in verts:
		var dsq: float = v.distance_squared_to(pt)
		if dsq < best_sq:
			best_sq = dsq
	return sqrt(best_sq) if best_sq < 1.0e19 else 1.0e9

func attach_muzzle_markers(model_root: Node3D, pivots: Array, ship_id: String, extent: float) -> Dictionary:
	var cannons: Array[Marker3D] = []
	var torpedoes: Array[Marker3D] = []
	var spec: Dictionary = get_ship(ship_id)
	var raw_cannons: Array = spec.get("cannons", [[-0.18, 0.0, -0.45], [0.18, 0.0, -0.45]])

	var slot_to_wing: Dictionary = {}
	for wd in pivots:
		var wn_ref: Node3D = wd["node"] as Node3D
		if wn_ref == null:
			continue
		if wd.has("cannons") and wd["cannons"] is Array:
			for cs_v in (wd["cannons"] as Array):
				var cs_i: int = int(cs_v)
				if cs_i >= 0:
					slot_to_wing[cs_i] = wn_ref
		var cslot: int = int(wd.get("cannon", -1))
		if cslot >= 0 and not slot_to_wing.has(cslot):
			slot_to_wing[cslot] = wn_ref

	var saved_bases: Array[Basis] = []
	for wd in pivots:
		var wn: Node3D = wd["node"] as Node3D
		saved_bases.append(wn.basis)
		wn.basis = wd["rest_basis"]

	# Auto-bind safety net: if any cannon slot sits directly on a folding wing mesh (and not fixed hull),
	# automatically parent its Marker3D to that moving wing pivot so S-foils/folding wings always track!
	if not pivots.is_empty() and slot_to_wing.size() < raw_cannons.size():
		var wing_skip: Dictionary = {}
		var wing_verts: Array[Dictionary] = []
		for wd in pivots:
			var wn_a: Node3D = wd["node"] as Node3D
			if wn_a == null:
				continue
			wing_skip[wn_a.get_instance_id()] = true
			var wv := PackedVector3Array()
			_collect_mesh_verts_in_root(wn_a, model_root, {}, wv)
			if not wv.is_empty():
				wing_verts.append({"node": wn_a, "verts": wv})
		var hull_verts := PackedVector3Array()
		_collect_mesh_verts_in_root(model_root, model_root, wing_skip, hull_verts)
		var bind_thresh: float = extent * 0.035
		var margin: float = extent * 0.005
		for ci_auto in range(raw_cannons.size()):
			if slot_to_wing.has(ci_auto):
				continue
			var pt_a: Array = raw_cannons[ci_auto]
			var p_root := Vector3(float(pt_a[0]), float(pt_a[1]), float(pt_a[2])) * extent
			var hull_d: float = _min_dist_to_verts(hull_verts, p_root)
			var best_wd: float = 1.0e9
			var best_wn: Node3D = null
			for wv_d in wing_verts:
				var wd_d: float = _min_dist_to_verts(wv_d["verts"] as PackedVector3Array, p_root)
				if wd_d < best_wd:
					best_wd = wd_d
					best_wn = wv_d["node"] as Node3D
			if best_wn != null and best_wd <= bind_thresh and best_wd + margin < hull_d:
				slot_to_wing[ci_auto] = best_wn

	for ci in range(raw_cannons.size()):
		var pt: Array = raw_cannons[ci]
		var pos_in_root := Vector3(float(pt[0]), float(pt[1]), float(pt[2])) * extent
		var mk := Marker3D.new()
		mk.name = "CannonMuzzle_%d" % ci
		if slot_to_wing.has(ci):
			var wn: Node3D = slot_to_wing[ci] as Node3D
			var w_to_r := _transform_to_ancestor(wn, model_root)
			wn.add_child(mk)
			mk.position = w_to_r.affine_inverse() * pos_in_root
		else:
			model_root.add_child(mk)
			mk.position = pos_in_root
		cannons.append(mk)

	for i in range(pivots.size()):
		(pivots[i]["node"] as Node3D).basis = saved_bases[i]

	var raw_torps: Array = spec.get("torpedo_ports", [[-0.045, -0.055, -0.32], [0.045, -0.055, -0.32]])
	for ti in range(raw_torps.size()):
		var tpt: Array = raw_torps[ti]
		var tmk := Marker3D.new()
		tmk.name = "TorpedoPort_%d" % ti
		model_root.add_child(tmk)
		tmk.position = Vector3(float(tpt[0]), float(tpt[1]), float(tpt[2])) * extent
		torpedoes.append(tmk)

	var rear_mk: Marker3D = null
	if spec.has("rear_turret") and spec["rear_turret"] is Array and (spec["rear_turret"] as Array).size() >= 3:
		var rpt: Array = spec["rear_turret"] as Array
		rear_mk = Marker3D.new()
		rear_mk.name = "RearTurretMuzzle"
		model_root.add_child(rear_mk)
		rear_mk.position = Vector3(float(rpt[0]), float(rpt[1]), float(rpt[2])) * extent

	var dorsal_mk: Marker3D = null
	if spec.has("dorsal_turret") and spec["dorsal_turret"] is Array and (spec["dorsal_turret"] as Array).size() >= 3:
		var dpt: Array = spec["dorsal_turret"] as Array
		dorsal_mk = Marker3D.new()
		dorsal_mk.name = "DorsalTurretMuzzle"
		model_root.add_child(dorsal_mk)
		dorsal_mk.position = Vector3(float(dpt[0]), float(dpt[1]), float(dpt[2])) * extent

	return {"cannons": cannons, "torpedoes": torpedoes, "rear_turret": rear_mk, "dorsal_turret": dorsal_mk}

func get_ship(id: String) -> Dictionary:
	return SHIPS.get(id, SHIPS["xwing"])

func get_ship_weapon_class(ship_id: String) -> String:
	var sl: String = ship_id.to_lower()
	if sl in ["lambda", "sentinel_shuttle", "nu_shuttle", "cis_shuttle", "t6_shuttle", "marauder_shuttle", "naboo_cruiser", "naboo_royal_j327", "fondor_haulcraft", "falcon", "ghost", "ebon_hawk", "yt2400", "razor_crest", "twilight", "moldycrow", "ravenclaw", "vt49", "laat", "uwing", "tie_reaper", "vong_gunship", "ywing", "btlb_ywing", "bwing", "tie_bomber", "fo_tie_bomber", "hyena", "sith_bomber"]:
		return "heavy"
	if sl in ["arc170", "firespray", "firespray_boba", "gauntlet", "scimitar", "sith_fury", "mist_hunter", "punishing_one", "skipray", "assault_gunboat", "missile_boat", "tie_brute"]:
		return "heavy_fighter"
	if sl in ["awing", "rz2_awing", "vwing", "vwing_airspeeder", "delta7", "delta7b", "delta7_plokoon", "n1", "mando_n1", "tridroid", "nantex", "fang_fighter", "ewing", "aurek", "tie_interceptor", "tie_interceptor_181", "tie_interceptor_royal", "fo_tie_interceptor", "tie_defender", "tie_avenger", "tie_phantom", "tie_droid", "sith_interceptor", "vong_coralskipper"] or sl.begins_with("eta2"):
		return "interceptor"
	return "fighter"

func get_ship_bolt_speed(ship_id: String) -> float:
	var spec: Dictionary = get_ship(ship_id)
	if spec.has("bolt_speed"):
		return float(spec["bolt_speed"])
	match get_ship_weapon_class(ship_id):
		"interceptor":
			return 1020.0
		"heavy_fighter":
			return 900.0
		"heavy":
			return 860.0
		_:
			return 940.0

func solve_intercept_time(rel_pos: Vector3, target_vel: Vector3, proj_speed: float, max_time: float = 1.60) -> float:
	var s: float = maxf(120.0, proj_speed)
	var dist: float = rel_pos.length()
	if dist <= 0.001:
		return 0.0
	var fallback_t: float = clampf(dist / s, 0.0, max_time)
	var v_sq: float = target_vel.length_squared()
	if v_sq < 0.01:
		return fallback_t
	var a: float = v_sq - s * s
	var b: float = 2.0 * rel_pos.dot(target_vel)
	var c: float = dist * dist
	if absf(a) < 1.0e-4:
		if absf(b) < 1.0e-4:
			return fallback_t
		var t_lin: float = -c / b
		return clampf(t_lin, 0.0, max_time) if t_lin > 0.0 else fallback_t
	var disc: float = b * b - 4.0 * a * c
	if disc < 0.0:
		return fallback_t
	var sd: float = sqrt(disc)
	var inv_2a: float = 0.5 / a
	var t1: float = (-b - sd) * inv_2a
	var t2: float = (-b + sd) * inv_2a
	var best_t: float = -1.0
	if t1 > 0.0:
		best_t = t1
	if t2 > 0.0 and (best_t < 0.0 or t2 < best_t):
		best_t = t2
	return clampf(best_t, 0.0, max_time) if best_t > 0.0 else fallback_t

func get_theater(id: String) -> Dictionary:
	for t in THEATERS:
		if t["id"] == id:
			return t
	for t in THEATERS:
		if t["id"] == "death_star":
			return t
	return THEATERS[0]

func get_theater_index(id: String) -> int:
	for i in range(THEATERS.size()):
		if THEATERS[i]["id"] == id:
			return i
	for i in range(THEATERS.size()):
		if THEATERS[i]["id"] == "death_star":
			return i
	return 0

func get_playlist_maps(era_filter: String = "all") -> Array:
	var out: Array = []
	for t in THEATERS:
		if era_filter == "all" or str(t.get("era", "gcw")) == era_filter:
			out.append(t)
	if out.is_empty():
		return THEATERS.duplicate()
	return out

func get_mission(id: String) -> Dictionary:
	var ms: Array = MISSIONS
	for m in ms:
		if str(m.get("id", "")) == id:
			return m
	return ms[0] if not ms.is_empty() else {}

func find_astromech_dome(root: Node) -> Node3D:
	if root == null:
		return null
	return root.find_child("AstromechDome", true, false) as Node3D

func get_cockpit_spec(ship_id: String) -> Dictionary:
	return COCKPITS.get(ship_id, COCKPITS["xwing"])

func get_cockpit_style(ship_key: String, glb_path: String = "") -> int:
	var sk: String = ship_key.to_lower()
	var gp: String = glb_path.to_lower()
	if sk.begins_with("tie_") or sk.begins_with("fo_tie") or ("vader_tie" in sk) or ("interdictor" in sk) or ("clawcraft" in sk) or ("scimitar" in sk):
		return 2
	if ("cockpits/tie_" in gp):
		return 2
	if sk == "awing" or sk == "rz2_awing" or sk == "n1" or sk == "mando_n1" or sk == "delta7" or sk == "delta7_plokoon" or sk == "delta7b" or sk.begins_with("eta2_") or sk == "vwing" or sk == "vwing_airspeeder" or sk == "z95" or sk == "t47" or sk == "snowspeeder" or sk == "cloud_car" or sk == "ghost" or sk == "nantex" or sk.begins_with("naboo_") or sk == "aurek":
		return 0
	return 1

const COCKPIT_EXT_MOUNTS: Dictionary = {
	"ewing": {"seat": Vector3(0.0, 0.66, 0.12), "cut_min": Vector3(-0.84, -0.78, -1.92), "cut_max": Vector3(0.84, 1.05, 2.35), "hide_ck": []},
	"lambda": {"seat": Vector3(0.0, -0.52, -2.10), "cut_min": Vector3(-1.18, -0.95, -0.96), "cut_max": Vector3(1.18, 0.96, 2.15), "hide_ck": ["Lambda_Nose_Cowling"]},
	"nu_shuttle": {"seat": Vector3(0.0, 1.56, -3.72), "cut_min": Vector3(-1.38, -0.95, -1.65), "cut_max": Vector3(1.38, 1.45, 2.40), "hide_ck": ["Lambda_Nose_Cowling"]},
	"sentinel_shuttle": {"seat": Vector3(0.0, -0.95, -6.95), "cut_min": Vector3(-1.25, -0.95, -1.05), "cut_max": Vector3(1.25, 1.05, 2.20), "hide_ck": ["Lambda_Nose_Cowling"]},
	"ghost": {"seat": Vector3(0.0, 0.72, -10.65), "cut_min": Vector3(-2.15, -1.15, -2.95), "cut_max": Vector3(2.15, 1.35, 2.55), "hide_ck": ["Ghost_Exterior_Hull"]},
	"cloud_car": {"seat": Vector3(-2.55, 0.90, 1.92), "cut_min": Vector3(-0.86, -0.82, -1.02), "cut_max": Vector3(0.86, 0.88, 1.65), "hide_ck": ["CloudCar_VisibleExterior"]},
	"snowspeeder": {"seat": Vector3(0.0, 0.44, -0.28), "cut_min": Vector3(-0.74, -0.72, -1.12), "cut_max": Vector3(0.74, 0.76, 1.95), "hide_ck": ["Snowspeeder_Exterior_Hull"]},
	"n1": {"seat": Vector3(0.0, 0.36, -1.10), "cut_min": Vector3(-0.64, -0.62, -0.86), "cut_max": Vector3(0.64, 0.65, 1.35), "hide_ck": ["N1_Exterior_Hull", "N1_Astromech_Unit"]},
	"arc170": {"seat": Vector3(0.0, 0.50, -0.52), "cut_min": Vector3(-0.82, -0.78, -1.25), "cut_max": Vector3(0.82, 0.92, 3.25), "hide_ck": ["Arc170_Exterior_Hull"]},
	"uwing": {"seat": Vector3(0.0, 0.68, -2.55), "cut_min": Vector3(-1.28, -0.82, -1.95), "cut_max": Vector3(1.28, 1.25, 2.40), "hide_ck": ["Uwing_Exterior_Nose"]},
	"delta7": {"seat": Vector3(0.0, 0.50, 2.02), "cut_min": Vector3(-0.68, -0.62, -0.82), "cut_max": Vector3(0.68, 0.72, 1.50), "hide_ck": ["Delta7_Exterior_Nose_Wings", "Delta7_R4P17_Dome"]},
	"delta7_plokoon": {"seat": Vector3(0.0, 0.50, 2.02), "cut_min": Vector3(-0.68, -0.62, -0.82), "cut_max": Vector3(0.68, 0.72, 1.50), "hide_ck": ["Delta7_Exterior_Nose_Wings", "Delta7_R4P17_Dome"]},
	"delta7b": {"seat": Vector3(0.0, 0.50, 2.02), "cut_min": Vector3(-0.68, -0.62, -0.82), "cut_max": Vector3(0.68, 0.72, 1.50), "hide_ck": ["Delta7_Exterior_Nose_Wings", "Delta7_R4P17_Dome"]},
	"firespray": {"seat": Vector3(0.0, 3.35, -2.65), "cut_min": Vector3(-1.22, -1.15, -1.25), "cut_max": Vector3(1.22, 1.10, 2.25), "hide_ck": []},
	"firespray_boba": {"seat": Vector3(0.0, 3.35, -2.65), "cut_min": Vector3(-1.22, -1.15, -1.25), "cut_max": Vector3(1.22, 1.10, 2.25), "hide_ck": []},
	"laat": {"seat": Vector3(0.0, 1.06, -3.45), "cut_min": Vector3(-0.92, -0.82, -0.92), "cut_max": Vector3(0.92, 0.90, 2.55), "hide_ck": ["LAAT_Exterior_Nose"]},
	"v19": {"seat": Vector3(0.0, 2.66, -0.35), "cut_min": Vector3(-0.74, -0.68, -0.98), "cut_max": Vector3(0.74, 0.74, 1.55), "hide_ck": []},
	"vwing": {"seat": Vector3(0.0, 1.08, 1.48), "cut_min": Vector3(-0.78, -0.78, -1.18), "cut_max": Vector3(0.78, 0.85, 1.78), "hide_ck": []},
	"vwing_airspeeder": {"seat": Vector3(0.0, 0.94, -1.30), "cut_min": Vector3(-0.78, -0.76, -1.25), "cut_max": Vector3(0.78, 0.85, 1.80), "hide_ck": ["Snowspeeder_Exterior_Hull"]},
	"cis_shuttle": {"seat": Vector3(0.0, -3.55, -7.25), "cut_min": Vector3(-1.32, -0.95, -1.65), "cut_max": Vector3(1.32, 1.25, 2.25), "hide_ck": ["Lambda_Nose_Cowling"]},
	"assault_gunboat": {"seat": Vector3(0.0, -0.78, -1.55), "cut_min": Vector3(-1.20, -0.92, -1.40), "cut_max": Vector3(1.20, 0.98, 2.25), "hide_ck": ["Lambda_Nose_Cowling"]},
	"missile_boat": {"seat": Vector3(0.0, -0.42, -2.65), "cut_min": Vector3(-1.20, -0.92, -1.48), "cut_max": Vector3(1.20, 0.98, 2.25), "hide_ck": ["Lambda_Nose_Cowling"]},
	"bwing": {"seat": Vector3(0.0, 7.95, -1.25), "cut_min": Vector3(-0.92, -0.92, -1.65), "cut_max": Vector3(0.92, 0.96, 1.95), "hide_ck": []},
	"gauntlet": {"seat": Vector3(0.0, 1.05, 4.15), "cut_min": Vector3(-1.18, -0.82, -1.65), "cut_max": Vector3(1.18, 0.96, 2.20), "hide_ck": []},
	"z95": {"seat": Vector3(0.0, 0.54, 0.35), "cut_min": Vector3(-0.72, -0.78, -1.18), "cut_max": Vector3(0.72, 0.72, 1.85), "hide_ck": []},
}

func instantiate_cockpit(ship_id: String) -> Node3D:
	var root := Node3D.new()
	root.name = "VrCockpitModel"
	var spec: Dictionary = get_cockpit_spec(ship_id)
	var path: String = str(spec.get("glb", "res://assets/fotg/cockpits/starfighter.glb"))
	var accent: Color = spec.get("accent", Color(0.32, 0.88, 1.0)) as Color
	var ck_style: int = get_cockpit_style(ship_id, path)
	var eye_pos: Vector3 = spec.get("eye", Vector3(0.0, 0.02, 0.12)) as Vector3
	var synced_mats: Array[ShaderMaterial] = []
	var glass_mats: Array[ShaderMaterial] = []
	var packed: PackedScene = null
	if _scene_cache.has(path):
		packed = _scene_cache[path] as PackedScene
	elif ResourceLoader.exists(path):
		var res: Variant = ResourceLoader.load(path)
		if res is PackedScene:
			packed = res as PackedScene
			_scene_cache[path] = packed
	if packed != null:
		var ck := packed.instantiate() as Node3D
		ck.rotation_degrees.y = float(spec.get("rot_y", 180.0))
		var rot_x_deg: float = float(spec.get("rot_x", 0.0))
		if absf(rot_x_deg) > 0.01:
			ck.transform = Transform3D(Basis(Vector3.RIGHT, deg_to_rad(rot_x_deg)), Vector3.ZERO) * ck.transform
		root.add_child(ck)
		root.set_meta("cockpit_ref_node", ck)
		var ext_spec: Dictionary = get_ship(ship_id)
		var liv_id: String = str(ext_spec.get("livery_tex", ""))
		if liv_id.is_empty() and ship_id.to_lower() == "eta2_yoda":
			liv_id = "eta2_mustafar"
		if not liv_id.is_empty() and ("eta2_" in path.to_lower()):
			_apply_livery_textures(ck, liv_id)
		var ext_m: Dictionary = COCKPIT_EXT_MOUNTS.get(ship_id.to_lower(), {}) as Dictionary
		if not ext_m.is_empty():
			var hide_list: Array = ext_m.get("hide_ck", []) as Array
			if not hide_list.is_empty():
				_hide_named_nodes_recursive(ck, hide_list)
		_tune_cockpit_mats(ck, accent, path, ck_style, synced_mats, glass_mats, eye_pos)
		if "cockpits/awing.glb" in path:
			_attach_awing_cockpit_canopy(ck, root, accent, synced_mats, glass_mats)
		elif glass_mats.is_empty():
			_attach_generic_cockpit_canopy(root, eye_pos, accent, ck_style, path, synced_mats, glass_mats)
	root.set_meta("cockpit_synced_mats", synced_mats)
	root.set_meta("cockpit_glass_mats", glass_mats)
	root.set_meta("cockpit_style", ck_style)
	root.set_meta("cockpit_accent", accent)
	var is_eta2_ck: bool = ship_id.to_lower().begins_with("eta2")
	var il := OmniLight3D.new()
	il.light_color = accent.lerp(Color(1.0, 0.85, 0.68), 0.35)
	il.light_energy = 0.07 if is_eta2_ck else 0.14
	il.light_specular = 0.14
	il.omni_range = 2.0
	il.light_volumetric_fog_energy = 0.0
	il.position = eye_pos + Vector3(0.0, 0.08, -0.24)
	root.add_child(il)
	return root

var _discard_surface_mat: ShaderMaterial = null

func _get_discard_surface_mat() -> ShaderMaterial:
	if _discard_surface_mat == null:
		var sh := Shader.new()
		sh.code = "shader_type spatial;\nrender_mode unshaded, depth_draw_never;\nvoid fragment() { discard; }\n"
		_discard_surface_mat = ShaderMaterial.new()
		_discard_surface_mat.shader = sh
		_discard_surface_mat.resource_name = "cockpit_ext_hidden_surface"
	return _discard_surface_mat

func _hide_named_nodes_recursive(node: Node, names: Array) -> void:
	if node == null:
		return
	var nlow: String = node.name.to_lower()
	for raw_n in names:
		if nlow == str(raw_n).to_lower():
			if node is Node3D:
				(node as Node3D).visible = false
			return
	for ch in node.get_children():
		_hide_named_nodes_recursive(ch, names)

func instantiate_cockpit_exterior_shell(ship_id: String) -> Node3D:
	var ext_m: Dictionary = COCKPIT_EXT_MOUNTS.get(ship_id.to_lower(), {}) as Dictionary
	if ext_m.is_empty():
		return null
	var sspec: Dictionary = get_ship(ship_id)
	var ext_glb: String = str(sspec.get("glb", ""))
	if ext_glb.is_empty():
		return null
	var ext_extent: float = float(sspec.get("extent", 12.0))
	var ext_rot_y: float = float(sspec.get("rot_y", 180.0))
	var shell: Node3D = instantiate_glb(ext_glb, ext_extent, ext_rot_y, false, sspec, true)
	if shell == null:
		return null
	var seat: Vector3 = ext_m.get("seat", Vector3.ZERO) as Vector3
	var cut_min: Vector3 = ext_m.get("cut_min", Vector3(-0.75, -0.75, -0.90)) as Vector3
	var cut_max: Vector3 = ext_m.get("cut_max", Vector3(0.75, 0.75, 1.50)) as Vector3
	var wrap := Node3D.new()
	wrap.name = "CockpitExteriorShell"
	shell.position = -seat
	wrap.add_child(shell)
	_apply_cockpit_ext_cutout_recursive(shell, shell.transform, cut_min, cut_max)
	return wrap

func _apply_cockpit_ext_cutout_recursive(node: Node, cur_xf: Transform3D, cut_min: Vector3, cut_max: Vector3) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var nlow: String = mi.name.to_lower()
		var is_skip_node: bool = (("gear" in nlow) or ("canopy" in nlow) or ("glass" in nlow) or ("cockpit" in nlow) or ("pilot" in nlow) or ("helmet" in nlow) or ("visor" in nlow)) and not ("hull" in nlow)
		if is_skip_node:
			mi.visible = false
			return
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat == null:
					continue
				var mlow: String = mat.resource_name.to_lower()
				var is_ext_glass_or_pilot: bool = (
					(mat == _ext_canopy_glass_mat)
					or ("glass" in mlow) or ("canopy" in mlow) or ("window" in mlow)
					or ("clone_helmet" in mlow) or ("clone_stripe" in mlow) or ("clone_visor" in mlow)
					or ("cockpit_tub" in mlow) or ("cockpit_holo" in mlow) or ("pilot" in mlow)
				)
				if mat is ShaderMaterial and (mat as ShaderMaterial).shader == _get_shader_ext_canopy_glass():
					is_ext_glass_or_pilot = true
				if is_ext_glass_or_pilot:
					mi.set_surface_override_material(s, _get_discard_surface_mat())
				elif mat is ShaderMaterial:
					var dup_sm := mat.duplicate() as ShaderMaterial
					dup_sm.set_shader_parameter("ck_cut_active", 1.0)
					dup_sm.set_shader_parameter("ck_basis_x", cur_xf.basis.x)
					dup_sm.set_shader_parameter("ck_basis_y", cur_xf.basis.y)
					dup_sm.set_shader_parameter("ck_basis_z", cur_xf.basis.z)
					dup_sm.set_shader_parameter("ck_origin", cur_xf.origin)
					dup_sm.set_shader_parameter("ck_cut_min", cut_min)
					dup_sm.set_shader_parameter("ck_cut_max", cut_max)
					mi.set_surface_override_material(s, dup_sm)
				elif mat is StandardMaterial3D:
					var std_m := mat as StandardMaterial3D
					var sh_mat := ShaderMaterial.new()
					sh_mat.shader = _get_shader_starship_metal(true)
					sh_mat.resource_name = std_m.resource_name + "_ck_ext"
					_copy_std_pbr_to_shader(std_m, sh_mat, Color.WHITE, false, 1.0, false, false, 0.0)
					sh_mat.set_shader_parameter("metal_strength", 0.0)
					sh_mat.set_shader_parameter("is_jedi_pbr", 1.0)
					sh_mat.set_shader_parameter("cockpit_style", -1)
					sh_mat.set_shader_parameter("ck_cut_active", 1.0)
					sh_mat.set_shader_parameter("ck_basis_x", cur_xf.basis.x)
					sh_mat.set_shader_parameter("ck_basis_y", cur_xf.basis.y)
					sh_mat.set_shader_parameter("ck_basis_z", cur_xf.basis.z)
					sh_mat.set_shader_parameter("ck_origin", cur_xf.origin)
					sh_mat.set_shader_parameter("ck_cut_min", cut_min)
					sh_mat.set_shader_parameter("ck_cut_max", cut_max)
					mi.set_surface_override_material(s, sh_mat)
	for ch in node.get_children():
		var next_xf: Transform3D = (cur_xf * (ch as Node3D).transform) if ch is Node3D else cur_xf
		_apply_cockpit_ext_cutout_recursive(ch, next_xf, cut_min, cut_max)

func _get_ext_canopy_glass_mat() -> Material:
	if SquadronState.is_mobile_mode():
		var gm := StandardMaterial3D.new()
		gm.resource_name = "ext_canopy_glass_mobile"
		gm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		gm.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		gm.cull_mode = BaseMaterial3D.CULL_DISABLED
		gm.albedo_color = Color(0.05, 0.09, 0.14, 0.56)
		gm.metallic = 0.22
		gm.roughness = 0.05
		gm.clearcoat_enabled = true
		gm.clearcoat = 0.90
		gm.clearcoat_roughness = 0.04
		return gm
	if _ext_canopy_glass_mat != null:
		return _ext_canopy_glass_mat
	var sh := _get_shader_ext_canopy_glass()
	var sm := ShaderMaterial.new()
	sm.shader = sh
	sm.render_priority = 1
	_ext_canopy_glass_mat = sm
	return _ext_canopy_glass_mat

func _load_shader_res(path: String, fallback_code: String = "") -> Shader:
	if ResourceLoader.exists(path):
		var res: Variant = ResourceLoader.load(path)
		if res is Shader:
			return res as Shader
	var sh := Shader.new()
	if not fallback_code.is_empty():
		sh.code = fallback_code
	return sh

func _get_shader_ext_canopy_glass() -> Shader:
	if _ext_canopy_glass_shader == null:
		_ext_canopy_glass_shader = _load_shader_res("res://assets/shaders/ext_canopy_glass.gdshader", EXT_CANOPY_GLASS_SHADER)
	return _ext_canopy_glass_shader

func _get_shader_cockpit_interior_glass() -> Shader:
	if _curved_cockpit_glass_shader == null:
		_curved_cockpit_glass_shader = _load_shader_res("res://assets/shaders/cockpit_interior_glass.gdshader", CURVED_COCKPIT_GLASS_SHADER)
	return _curved_cockpit_glass_shader

const BF2_WEATHER_FUNCS_GLSL := """
float bf2_hash31(vec3 p) {
	p = fract(p * vec3(0.1031, 0.1030, 0.0973));
	p += dot(p, p.yxz + 33.33);
	return fract((p.x + p.y) * p.z);
}

float bf2_noise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float n000 = bf2_hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = bf2_hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = bf2_hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = bf2_hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = bf2_hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = bf2_hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = bf2_hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = bf2_hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, u.x);
	float nx10 = mix(n010, n110, u.x);
	float nx01 = mix(n001, n101, u.x);
	float nx11 = mix(n011, n111, u.x);
	return mix(mix(nx00, nx10, u.y), mix(nx01, nx11, u.y), u.z);
}

vec4 bf2_eval_weather(vec3 pos, vec3 nrm, float macro_freq, float hi_fade, float mid_fade) {
	float n_macro = bf2_noise3(pos * macro_freq);
	float n_meso = mix(0.5, bf2_noise3(pos * (macro_freq * 3.15) + vec3(17.4, -9.2, 23.1)), mid_fade);
	float blotch = clamp(n_macro * 0.64 + n_meso * 0.36, 0.0, 1.0);
	float vert_w = 1.0 - smoothstep(0.45, 0.80, abs(nrm.y));
	vec3 st_wall = vec3(pos.x * macro_freq * 5.6, pos.y * macro_freq * 1.15, pos.z * macro_freq * 5.6);
	vec3 st_deck = vec3(pos.x * macro_freq * 4.6, pos.y * macro_freq * 4.6, pos.z * macro_freq * 1.25);
	vec3 st_p = mix(st_deck, st_wall, vert_w);
	float s_raw = bf2_noise3(st_p + vec3(-5.7, 13.2, 8.9));
	float streak = smoothstep(0.50, 0.84, s_raw) * smoothstep(0.30, 0.72, blotch) * (0.28 + 0.72 * hi_fade);
	float wear = (1.0 - smoothstep(0.24, 0.54, blotch)) * (1.0 - streak * 0.78);
	float soot = smoothstep(0.52, 0.84, blotch) * 0.68 + streak * 0.62;
	return vec4(blotch, streak, wear, clamp(soot, 0.0, 1.0));
}

float bf2_spec_aa_rough(float r_in, vec3 n_view, vec3 v_view, float is_mob) {
	float ndv = clamp(abs(dot(n_view, v_view)), 0.0, 1.0);
	float graze_aa = pow(1.0 - ndv, 2.8) * 0.16;
	if (is_mob > 0.5) {
		return clamp(r_in + graze_aa, 0.22, 0.94);
	}
	vec3 dndx = dFdx(n_view);
	vec3 dndy = dFdy(n_view);
	float n_var = clamp(dot(dndx, dndx) + dot(dndy, dndy), 0.0, 1.0);
	float toksvig = clamp(sqrt(n_var) * 0.72, 0.0, 0.44);
	return clamp(sqrt(r_in * r_in + toksvig * toksvig) + graze_aa, 0.22, 0.94);
}

vec3 bf2_sample_micro_tri_alb(sampler2D alb_tex, vec3 p, vec3 n_ref, float is_mob) {
	if (is_mob > 0.5) {
		return texture(alb_tex, p.xz).rgb;
	}
	vec3 w = pow(abs(normalize(n_ref + vec3(0.00001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 ax = texture(alb_tex, p.zy).rgb;
	vec3 ay = texture(alb_tex, p.xz).rgb;
	vec3 az = texture(alb_tex, p.xy).rgb;
	return ax * w.x + ay * w.y + az * w.z;
}

vec3 bf2_sample_micro_tri_nrm(sampler2D nrm_tex, vec3 p, vec3 n_ref, float is_mob) {
	vec3 n = normalize(n_ref + vec3(0.00001));
	if (is_mob > 0.5) {
		vec2 tn = texture(nrm_tex, p.xz).xy * 2.0 - 1.0;
		return vec3(tn.x, 0.0, -tn.y);
	}
	vec3 w = pow(abs(n), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 sgn = vec3(n.x >= 0.0 ? 1.0 : -1.0, n.y >= 0.0 ? 1.0 : -1.0, n.z >= 0.0 ? 1.0 : -1.0);
	vec2 tnx = texture(nrm_tex, p.zy).xy * 2.0 - 1.0;
	vec2 tny = texture(nrm_tex, p.xz).xy * 2.0 - 1.0;
	vec2 tnz = texture(nrm_tex, p.xy).xy * 2.0 - 1.0;
	vec3 px = vec3(0.0, -tnx.y, tnx.x * sgn.x);
	vec3 py = vec3(tny.x, 0.0, -tny.y * sgn.y);
	vec3 pz = vec3(tnz.x * sgn.z, -tnz.y, 0.0);
	return px * w.x + py * w.y + pz * w.z;
}
"""

const ARCH_BF2_WEATHER_SHADER_BODY := """
uniform sampler2D albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rough_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D metal_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D ao_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D emission_tex : source_color, hint_default_black, filter_linear_mipmap_anisotropic, repeat_enable;

uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform vec3 emission_tint : source_color = vec3(1.0);
uniform float emission_energy = 0.0;

uniform float has_albedo_tex = 1.0;
uniform float has_normal_tex = 0.0;
uniform float has_rough_tex = 0.0;
uniform float has_metal_tex = 0.0;
uniform float has_ao_tex = 0.0;
uniform float has_emission_tex = 0.0;
uniform vec4 rough_channel_mask = vec4(0.0, 1.0, 0.0, 0.0);
uniform vec4 metal_channel_mask = vec4(0.0, 0.0, 1.0, 0.0);
uniform vec4 ao_channel_mask = vec4(1.0, 0.0, 0.0, 0.0);
uniform float ao_strength = 1.0;

uniform float base_metallic = 0.42;
uniform float base_roughness = 0.56;
uniform float normal_scale = 1.10;
uniform vec3 uv1_scale = vec3(1.0, 1.0, 1.0);
uniform vec3 uv1_offset = vec3(0.0, 0.0, 0.0);

uniform float bf2_weather_amt = 1.0;
uniform float bf2_world_scale = 0.011;
uniform float bf2_albedo_ground = 0.74;
uniform float mobile_mode = 0.0;
uniform sampler2D micro_det_alb_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D micro_det_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float micro_det_scale = 0.048;
uniform float micro_det_nrm_str = 0.74;
uniform float micro_det_alb_str = 0.80;

varying vec3 v_world_pos;
varying vec3 v_world_norm;
""" + BF2_WEATHER_FUNCS_GLSL + """
void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 wn = mat3(MODEL_MATRIX) * NORMAL;
	v_world_norm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec2 uv = UV * uv1_scale.xy + uv1_offset.xy;
	vec4 tex_a = has_albedo_tex > 0.5 ? texture(albedo_tex, uv) : vec4(1.0);
	vec3 col = tex_a.rgb * albedo_tint.rgb;

	float r_in = base_roughness;
	if (has_rough_tex > 0.5) {
		r_in = clamp(r_in * dot(texture(rough_tex, uv), rough_channel_mask), 0.06, 1.0);
	}
	float m_in = base_metallic;
	if (has_metal_tex > 0.5) {
		m_in = clamp(m_in * dot(texture(metal_tex, uv), metal_channel_mask), 0.0, 1.0);
	}
	float ao_val = 1.0;
	if (has_ao_tex > 0.5) {
		ao_val = mix(1.0, dot(texture(ao_tex, uv), ao_channel_mask), ao_strength);
	}

	float nm_edge = 0.0;
	if (has_normal_tex > 0.5) {
		vec3 nm = texture(normal_tex, uv).rgb;
		nm_edge = clamp(length(nm.xy * 2.0 - 1.0), 0.0, 1.0);
		NORMAL_MAP = nm;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	float r_out = r_in;
	float m_out = m_in;
	float bf2_w = clamp(bf2_weather_amt, 0.0, 1.25);
	vec3 w_norm = normalize(v_world_norm + vec3(0.0, 0.0001, 0.0));
	if (bf2_w > 0.01) {
		float cam_dist = length(v_world_pos - CAMERA_POSITION_WORLD);
		float hi_fade = 1.0 - smoothstep(160.0, 680.0, cam_dist);
		float mid_fade = 1.0 - smoothstep(750.0, 2900.0, cam_dist);
		vec4 wth = bf2_eval_weather(v_world_pos, w_norm, bf2_world_scale, hi_fade, mid_fade);
		float sector_v = mix(0.5, bf2_noise3(floor(v_world_pos * (bf2_world_scale * 2.4)) * 0.71), mid_fade);
		float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
		float max_c = max(col.r, max(col.g, col.b));
		float min_c = min(col.r, min(col.g, col.b));
		float sat = (max_c - min_c) / max(max_c, 0.0001);
		float neutral_metal = 1.0 - smoothstep(0.14, 0.34, sat);

		// Ground chalky light-grey CAD tiles to Frostbite slate-steel while preserving copper/crimson hue
		float ground_k = mix(1.0, bf2_albedo_ground, neutral_metal * smoothstep(0.14, 0.48, lum));
		vec3 bf2_tint = mix(vec3(0.90, 0.95, 1.04), vec3(0.68, 0.64, 0.60), wth.w);
		float panel_shift = (0.68 + (1.0 - wth.x) * 0.38) * (0.86 + (sector_v - 0.5) * 0.32);
		float seam_cav = pow(clamp(ao_val, 0.15, 1.0), 1.55);
		float grime_cut = 1.0 - wth.y * 0.44;
		vec3 w_col = col * ground_k * bf2_tint * panel_shift * grime_cut * mix(1.0, seam_cav, 0.52);
		// Soft highlight shoulder prevents white blowout under direct space sun
		w_col = w_col / (vec3(1.0) + max(w_col - vec3(0.40), vec3(0.0)) * (0.62 * neutral_metal));
		col = mix(col, w_col, min(bf2_w, 1.0));

		// Frostbite PBR roughness stretch: crisp bare steel bevels (0.18..0.32) vs matte soot/grime (0.72..0.88)
		float cav_mask = 1.0 - smoothstep(0.44, 0.86, ao_val);
		float bevel_wear = clamp((wth.z * 0.72 + smoothstep(0.14, 0.48, nm_edge) * 0.60 * hi_fade) * (1.0 - cav_mask) * (1.0 - wth.w * 0.72), 0.0, 1.0);
		float soot_heavy = clamp(wth.w * 0.88 + cav_mask * 0.65, 0.0, 1.0);
		float stretched_r = clamp(0.46 + (r_in - 0.52) * 1.55, 0.20, 0.86);
		stretched_r = mix(stretched_r, 0.19, bevel_wear * 0.82);
		stretched_r = mix(stretched_r, 0.87, soot_heavy * 0.80);
		r_out = mix(r_in, clamp(stretched_r, 0.18, 0.88), min(bf2_w, 1.0));

		float stretched_m = clamp(mix(max(m_in, 0.48 * neutral_metal), 0.80, bevel_wear * 0.70), 0.08, 0.92);
		stretched_m = mix(stretched_m, m_in * 0.30, soot_heavy * 0.72);
		m_out = mix(m_in, stretched_m, min(bf2_w, 1.0));
		ao_val = clamp(ao_val * mix(1.0, 1.0 - wth.y * 0.28 - wth.w * 0.18, min(bf2_w, 1.0)), 0.16, 1.0);
	}

	if (micro_det_nrm_str > 0.005 || micro_det_alb_str > 0.005) {
		float md_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
		float md_fade = 1.0 - smoothstep(150.0, 620.0, md_cdist);
		if (md_fade > 0.005) {
			vec3 md_p = v_world_pos * micro_det_scale;
			vec3 md_alb = bf2_sample_micro_tri_alb(micro_det_alb_tex, md_p, w_norm, mobile_mode);
			float md_l = dot(md_alb, vec3(0.299, 0.587, 0.114));
			float md_mod = clamp(md_l / 0.94, 0.66, 1.07);
			col *= mix(1.0, md_mod, micro_det_alb_str * md_fade);
			float md_groove = clamp((0.90 - md_l) * 4.5, 0.0, 1.0);
			float md_edge = clamp((md_l - 0.972) * 26.0, 0.0, 1.0);
			r_out = clamp(r_out + (md_groove * 0.14 - md_edge * 0.12) * md_fade, 0.16, 0.92);
			m_out = clamp(m_out + (md_edge * 0.12 - md_groove * 0.10) * md_fade, 0.08, 0.94);
			ao_val = clamp(ao_val * mix(1.0, clamp(md_l / 0.94, 0.58, 1.0), 0.75 * md_fade), 0.16, 1.0);
			if (micro_det_nrm_str > 0.005) {
				vec3 md_dw = bf2_sample_micro_tri_nrm(micro_det_nrm_tex, md_p, w_norm, mobile_mode);
				vec3 md_dv = mat3(VIEW_MATRIX) * md_dw;
				md_dv -= NORMAL * dot(md_dv, NORMAL);
				NORMAL = normalize(NORMAL + md_dv * (micro_det_nrm_str * md_fade));
			}
		}
	}

	r_out = bf2_spec_aa_rough(r_out, NORMAL, VIEW, mobile_mode);

	float ndv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);
	float sm_k = clamp(1.0 - r_out, 0.0, 1.0);
	float rim_f = pow(1.0 - ndv, 4.4) * (0.25 + 0.75 * sm_k);
	vec3 rim_em = (col * 0.055 + vec3(0.62, 0.78, 0.96) * 0.032) * rim_f * clamp(m_out, 0.2, 1.0);

	vec3 base_em = vec3(0.0);
	if (emission_energy > 0.001) {
		if (has_emission_tex > 0.5) {
			base_em = texture(emission_tex, uv).rgb * emission_tint * emission_energy;
		} else {
			base_em = emission_tint * emission_energy;
		}
	}

	ALBEDO = col;
	METALLIC = m_out;
	ROUGHNESS = r_out;
	SPECULAR = mix(0.52, 0.78, m_out);
	AO = clamp(ao_val, 0.18, 1.0);
	EMISSION = base_em + rim_em;
}
"""

func _patch_shader_with_bf2_weather(base_sh: Shader, kind: String) -> Shader:
	if base_sh == null:
		return base_sh
	var code: String = base_sh.code.replace("\r\n", "\n")
	if code.is_empty() or ("bf2_weather_amt" in code):
		return base_sh
	var ok: bool = false
	if kind == "ds_trench":
		var a1: String = "uniform float mobile_mode = 0.0;"
		var a2: String = "void vertex() {"
		var a3: String = "\tALBEDO = col;\n\tMETALLIC = base_metallic;\n\tROUGHNESS = r_out;\n\tSPECULAR = 0.58;\n\tAO = clamp(deck_ao * trench_corner_ao, 0.44, 1.0);\n\tEMISSION = win_em;"
		if (a1 in code) and (a2 in code) and (a3 in code):
			var ds_u_inj: String = (
				a1 + "\nuniform float bf2_weather_amt = 1.0;"
				+ "\nuniform sampler2D micro_det_alb_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;"
				+ "\nuniform sampler2D micro_det_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;"
				+ "\nuniform float micro_det_scale = 0.042;"
				+ "\nuniform float micro_det_nrm_str = 0.76;"
				+ "\nuniform float micro_det_alb_str = 0.82;"
			)
			code = code.replace(a1, ds_u_inj)
			code = code.replace(a2, BF2_WEATHER_FUNCS_GLSL + "\n" + a2)
			var ds_frag_inj: String = """\tfloat m_out = base_metallic;
\tfloat ao_out = deck_ao * trench_corner_ao;
\tfloat bf2_w = clamp(bf2_weather_amt, 0.0, 1.25);
\tif (bf2_w > 0.01) {
\t\tfloat bf2_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat bf2_hi_f = 1.0 - smoothstep(180.0, 740.0, bf2_cdist);
\t\tfloat bf2_mid_f = 1.0 - smoothstep(900.0, 3400.0, bf2_cdist);
\t\tvec4 wth = bf2_eval_weather(v_world_pos, w_norm, 0.0068, bf2_hi_f, bf2_mid_f);
\t\tfloat sec_n = mix(0.5, bf2_noise3(floor(v_world_pos / 26.0) * 0.73), bf2_mid_f);
\t\tvec3 bf2_tint = mix(vec3(0.92, 0.96, 1.04), vec3(0.74, 0.71, 0.68), wth.w);
\t\tfloat blotch_m = (0.74 + (1.0 - wth.x) * 0.30) * (0.90 + (sec_n - 0.5) * 0.24);
\t\tfloat cav_dark = 1.0 - groove * 0.28 - wth.y * 0.34;
\t\tvec3 w_col = col * bf2_tint * blotch_m * clamp(cav_dark, 0.38, 1.06);
\t\tw_col = w_col / (vec3(1.0) + max(w_col - vec3(0.42), vec3(0.0)) * 0.62);
\t\tcol = mix(col, w_col, min(bf2_w, 1.0));
\t\tfloat wear_hi = clamp(wth.z * (0.55 + 0.45 * r_var) * (1.0 - groove * 0.85), 0.0, 1.0);
\t\tfloat soot_lo = clamp(wth.w * 0.82 + groove * 0.55, 0.0, 1.0);
\t\tfloat r_bf2 = clamp(0.48 + (r_var - 0.5) * 0.34, 0.24, 0.84);
\t\tr_bf2 = mix(r_bf2, 0.20, wear_hi * 0.82);
\t\tr_bf2 = mix(r_bf2, 0.86, soot_lo * 0.78);
\t\tr_out = mix(r_out, clamp(r_bf2, 0.18, 0.88), min(bf2_w, 1.0));
\t\tfloat m_bf2 = clamp(mix(base_metallic, 0.70, wear_hi * 0.72), 0.16, 0.78);
\t\tm_bf2 = mix(m_bf2, 0.14, soot_lo * 0.75);
\t\tm_out = mix(base_metallic, m_bf2, min(bf2_w, 1.0));
\t\tao_out *= mix(1.0, clamp(1.0 - groove * 0.44 - wth.y * 0.20, 0.36, 1.0), min(bf2_w, 1.0));
\t}
\tif (micro_det_nrm_str > 0.005 || micro_det_alb_str > 0.005) {
\t\tfloat md_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat md_fade = 1.0 - smoothstep(140.0, 580.0, md_cdist);
\t\tif (md_fade > 0.005) {
\t\t\tvec3 md_p = v_world_pos * micro_det_scale;
\t\t\tvec3 md_alb = bf2_sample_micro_tri_alb(micro_det_alb_tex, md_p, w_norm, mobile_mode);
\t\t\tfloat md_l = dot(md_alb, vec3(0.299, 0.587, 0.114));
\t\t\tfloat md_mod = clamp(md_l / 0.94, 0.66, 1.07);
\t\t\tcol *= mix(1.0, md_mod, micro_det_alb_str * md_fade);
\t\t\tfloat md_groove = clamp((0.90 - md_l) * 4.5, 0.0, 1.0);
\t\t\tfloat md_edge = clamp((md_l - 0.972) * 26.0, 0.0, 1.0);
\t\t\tr_out = clamp(r_out + (md_groove * 0.14 - md_edge * 0.12) * md_fade, 0.16, 0.92);
\t\t\tm_out = clamp(m_out + (md_edge * 0.12 - md_groove * 0.10) * md_fade, 0.10, 0.88);
\t\t\tao_out *= mix(1.0, clamp(md_l / 0.94, 0.58, 1.0), 0.72 * md_fade);
\t\t\tif (micro_det_nrm_str > 0.005) {
\t\t\t\tvec3 md_dw = bf2_sample_micro_tri_nrm(micro_det_nrm_tex, md_p, w_norm, mobile_mode);
\t\t\t\tvec3 md_dv = mat3(VIEW_MATRIX) * md_dw;
\t\t\t\tmd_dv -= NORMAL * dot(md_dv, NORMAL);
\t\t\t\tNORMAL = normalize(NORMAL + md_dv * (micro_det_nrm_str * md_fade));
\t\t\t}
\t\t}
\t}
\tr_out = bf2_spec_aa_rough(r_out, NORMAL, VIEW, mobile_mode);
\tALBEDO = col;
\tMETALLIC = m_out;
\tROUGHNESS = r_out;
\tSPECULAR = mix(0.54, 0.76, m_out);
\tAO = clamp(ao_out, 0.24, 1.0);
\tEMISSION = win_em;"""
			code = code.replace(a3, ds_frag_inj)
			ok = true
	elif kind == "capital_aztec":
		var a1: String = "varying vec3 v_world_norm;"
		var a2: String = "\tv_obj_pos = VERTEX;"
		var a3: String = "\t// Grazing ILM warship rim (tight Fresnel so shadowed flanks retain BF2 deep-space chiaroscuro)"
		var a4: String = "\tAO = clamp(ao_val * mix(0.84, 1.0, az.g), 0.25, 1.0);"
		if (a1 in code) and (a2 in code) and (a3 in code) and (a4 in code):
			var cap_u_inj: String = (
				"uniform float bf2_weather_amt = 1.0;\n"
				+ "uniform sampler2D micro_det_alb_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform sampler2D micro_det_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform float micro_det_scale = 0.08;\n"
				+ "uniform float micro_det_nrm_str = 0.78;\n"
				+ "uniform float micro_det_alb_str = 0.85;\n"
				+ a1 + "\nvarying vec3 v_world_pos;\n" + BF2_WEATHER_FUNCS_GLSL
			)
			code = code.replace(a1, cap_u_inj)
			code = code.replace(a2, a2 + "\n\tv_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;")
			var az_inj: String = """\tfloat bf2_ao_mul = 1.0;
\tfloat bf2_w = clamp(bf2_weather_amt, 0.0, 1.25) * metal_strength;
\tif (bf2_w > 0.01) {
\t\tfloat bf2_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat bf2_hi_f = 1.0 - smoothstep(260.0, 1150.0, bf2_cdist);
\t\tfloat bf2_mid_f = 1.0 - smoothstep(1100.0, 4200.0, bf2_cdist);
\t\tvec3 bf2_p = v_obj_pos * max(aztec_scale * 0.26, 0.004);
\t\tvec4 wth = bf2_eval_weather(bf2_p, normalize(v_obj_norm + vec3(0.0, 0.0001, 0.0)), 1.0, bf2_hi_f, bf2_mid_f);
\t\tfloat lum_c = dot(col, vec3(0.2126, 0.7152, 0.0722));
\t\tfloat max_c = max(col.r, max(col.g, col.b));
\t\tfloat min_c = min(col.r, min(col.g, col.b));
\t\tfloat sat_c = (max_c - min_c) / max(max_c, 0.0001);
\t\tfloat neut_c = 1.0 - smoothstep(0.14, 0.34, sat_c);
\t\tvec3 bf2_tint = mix(vec3(0.94, 0.98, 1.04), vec3(0.78, 0.75, 0.72), wth.w);
\t\tfloat ground_c = mix(1.0, 0.84, neut_c * smoothstep(0.28, 0.68, lum_c));
\t\tfloat cav_c = mix(0.76, 1.0, az.g);
\t\tvec3 w_col = col * ground_c * bf2_tint * (0.78 + (1.0 - wth.x) * 0.28) * (1.0 - wth.y * 0.30) * cav_c;
\t\tw_col = w_col / (vec3(1.0) + max(w_col - vec3(0.48), vec3(0.0)) * (0.42 * neut_c));
\t\tcol = mix(col, w_col, min(bf2_w, 1.0));
\t\tfloat wear_c = clamp(wth.z * smoothstep(0.52, 0.88, az.r) * az.g * (1.0 - scorch_mask), 0.0, 1.0);
\t\tfloat soot_c = clamp(wth.w * 0.78 + (1.0 - az.g) * 0.65, 0.0, 1.0);
\t\tfloat r_bf2 = mix(r_out, 0.20, wear_c * 0.82);
\t\tr_bf2 = mix(r_bf2, 0.86, soot_c * 0.74);
\t\tr_out = mix(r_out, clamp(r_bf2, 0.18, 0.88), min(bf2_w, 1.0));
\t\tfloat m_bf2 = mix(m_out, 0.74, wear_c * 0.68);
\t\tm_bf2 = mix(m_bf2, 0.16, soot_c * 0.65);
\t\tm_out = mix(m_out, clamp(m_bf2, 0.14, 0.82), min(bf2_w, 1.0));
\t\tbf2_ao_mul = mix(1.0, clamp(1.0 - wth.y * 0.20 - (1.0 - az.g) * 0.22, 0.45, 1.0), min(bf2_w, 1.0));
\t}
\tif ((micro_det_nrm_str > 0.005 || micro_det_alb_str > 0.005) && metal_strength > 0.01) {
\t\tfloat md_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat md_fade = (1.0 - smoothstep(140.0, 620.0, md_cdist)) * metal_strength;
\t\tif (md_fade > 0.005) {
\t\t\tvec3 md_p = v_obj_pos * micro_det_scale;
\t\t\tvec3 md_alb = bf2_sample_micro_tri_alb(micro_det_alb_tex, md_p, v_obj_norm, mobile_mode);
\t\t\tfloat md_l = dot(md_alb, vec3(0.299, 0.587, 0.114));
\t\t\tfloat md_mod = clamp(md_l / 0.94, 0.64, 1.07);
\t\t\tcol *= mix(1.0, md_mod, micro_det_alb_str * md_fade);
\t\t\tfloat md_groove = clamp((0.90 - md_l) * 4.5, 0.0, 1.0);
\t\t\tfloat md_edge = clamp((md_l - 0.972) * 26.0, 0.0, 1.0);
\t\t\tr_out = clamp(r_out + (md_groove * 0.15 - md_edge * 0.12) * md_fade, 0.16, 0.92);
\t\t\tm_out = clamp(m_out + (md_edge * 0.14 - md_groove * 0.10) * md_fade, 0.10, 0.88);
\t\t\tbf2_ao_mul *= mix(1.0, clamp(md_l / 0.94, 0.58, 1.0), 0.78 * md_fade);
\t\t\tif (micro_det_nrm_str > 0.005) {
\t\t\t\tvec3 md_do = bf2_sample_micro_tri_nrm(micro_det_nrm_tex, md_p, v_obj_norm, mobile_mode);
\t\t\t\tvec3 md_dw = normalize(MODEL_MATRIX[0].xyz) * md_do.x + normalize(MODEL_MATRIX[1].xyz) * md_do.y + normalize(MODEL_MATRIX[2].xyz) * md_do.z;
\t\t\t\tvec3 md_dv = mat3(VIEW_MATRIX) * md_dw;
\t\t\t\tmd_dv -= NORMAL * dot(md_dv, NORMAL);
\t\t\t\tNORMAL = normalize(NORMAL + md_dv * (micro_det_nrm_str * md_fade));
\t\t\t}
\t\t}
\t}
\tr_out = bf2_spec_aa_rough(r_out, NORMAL, VIEW, mobile_mode);
"""
			code = code.replace(a3, az_inj + a3)
			code = code.replace(a4, "\tAO = clamp(ao_val * mix(0.72, 1.0, az.g) * bf2_ao_mul, 0.18, 1.0);")
			ok = true
	elif kind == "starship_metal":
		var a1: String = "varying vec3 v_ck_eye_pos;"
		var a2: String = "\tv_obj_pos = VERTEX;"
		var a3: String = "\t// Grazing Schlick Fresnel aerospace metallic rim + subtle dark-hull legibility (keeps BF2 shadow contrast crisp)"
		var a4: String = "\tALBEDO = col;\n\tMETALLIC = m_out;\n\tROUGHNESS = r_out;"
		if (a1 in code) and (a2 in code) and (a3 in code) and (a4 in code):
			var sm_u_inj: String = (
				"uniform float bf2_weather_amt = 0.72;\n"
				+ "uniform sampler2D micro_det_alb_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform sampler2D micro_det_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform float micro_det_scale = 0.45;\n"
				+ "uniform float micro_det_nrm_str = 0.58;\n"
				+ "uniform float micro_det_alb_str = 0.72;\n"
				+ a1 + "\nvarying vec3 v_world_pos;\n" + BF2_WEATHER_FUNCS_GLSL
			)
			code = code.replace(a1, sm_u_inj)
			code = code.replace(a2, a2 + "\n\tv_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;")
			var sm_inj: String = """\tfloat bf2_w = clamp(bf2_weather_amt, 0.0, 1.2) * metal_strength * (1.0 - is_chrome_craft) * (cockpit_style < 0 ? 1.0 : 0.0);
\tif (bf2_w > 0.01) {
\t\tfloat bf2_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat bf2_hi_f = 1.0 - smoothstep(38.0, 195.0, bf2_cdist);
\t\tfloat bf2_mid_f = 1.0 - smoothstep(180.0, 760.0, bf2_cdist);
\t\tvec3 bf2_p = v_obj_pos * max(grain_scale * 0.55, 0.08);
\t\tvec4 wth = bf2_eval_weather(bf2_p, normalize(v_obj_norm + vec3(0.0, 0.0001, 0.0)), 1.0, bf2_hi_f, bf2_mid_f);
\t\tfloat neut_s = 1.0 - smoothstep(0.16, 0.38, sat);
\t\tvec3 bf2_tint = mix(vec3(0.96, 0.99, 1.03), vec3(0.80, 0.77, 0.73), wth.w);
\t\tvec3 w_col = col * bf2_tint * (0.84 + (1.0 - wth.x) * 0.22) * (1.0 - wth.y * 0.24);
\t\tw_col = w_col / (vec3(1.0) + max(w_col - vec3(0.56), vec3(0.0)) * (0.30 * neut_s));
\t\tcol = mix(col, w_col, min(bf2_w, 1.0));
\t\tfloat wear_s = clamp(wth.z * (1.0 - soot_mask) * (1.0 - scorch_mask), 0.0, 1.0);
\t\tfloat soot_s = clamp(wth.w * 0.74, 0.0, 1.0);
\t\tfloat r_bf2 = mix(r_out, mix(0.32, 0.40, rough_profile), wear_s * 0.48);
\t\tr_bf2 = mix(r_bf2, 0.86, soot_s * 0.62);
\t\tr_out = mix(r_out, clamp(r_bf2, 0.26, 0.90), min(bf2_w, 1.0));
\t\tfloat m_bf2 = mix(m_out, max(m_out, 0.48), wear_s * 0.32 * neut_s);
\t\tm_bf2 = mix(m_bf2, m_out * 0.48, soot_s * 0.50);
\t\tm_out = mix(m_out, clamp(m_bf2, 0.06, 0.92), min(bf2_w, 1.0));
\t\tao_val *= mix(1.0, 1.0 - wth.y * 0.14, min(bf2_w, 1.0));
\t}
\tif ((micro_det_nrm_str > 0.005 || micro_det_alb_str > 0.005) && metal_strength > 0.01 && is_chrome_craft < 0.5) {
\t\tfloat md_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat md_fade = (1.0 - smoothstep(18.0, 72.0, md_cdist)) * metal_strength * (1.0 - chrome_mask * 0.92);
\t\tif (md_fade > 0.005) {
\t\t\tvec3 md_p = v_obj_pos * micro_det_scale;
\t\t\tvec3 md_alb = bf2_sample_micro_tri_alb(micro_det_alb_tex, md_p, v_obj_norm, mobile_mode);
\t\t\tfloat md_l = dot(md_alb, vec3(0.299, 0.587, 0.114));
\t\t\tfloat md_mod = clamp(md_l / 0.960, 0.84, 1.02);
\t\t\tcol *= mix(1.0, md_mod, micro_det_alb_str * md_fade);
\t\t\tfloat md_groove = clamp((0.91 - md_l) * 4.0, 0.0, 1.0);
\t\t\tr_out = clamp(r_out + (md_groove * 0.10) * md_fade, 0.24, 0.92);
\t\t\tao_val *= mix(1.0, clamp(md_l / 0.960, 0.78, 1.0), 0.50 * md_fade);
\t\t\tif (micro_det_nrm_str > 0.005) {
\t\t\t\tvec3 md_do = bf2_sample_micro_tri_nrm(micro_det_nrm_tex, md_p, v_obj_norm, mobile_mode);
\t\t\t\tvec3 md_dw = normalize(MODEL_MATRIX[0].xyz) * md_do.x + normalize(MODEL_MATRIX[1].xyz) * md_do.y + normalize(MODEL_MATRIX[2].xyz) * md_do.z;
\t\t\t\tvec3 md_dv = mat3(VIEW_MATRIX) * md_dw;
\t\t\t\tmd_dv -= NORMAL * dot(md_dv, NORMAL);
\t\t\t\tNORMAL = normalize(NORMAL + md_dv * (micro_det_nrm_str * md_fade));
\t\t\t}
\t\t}
\t}
"""
			code = code.replace(a3, sm_inj + a3)
			code = code.replace(a4, "\tif (is_chrome_craft < 0.5) {\n\t\tr_out = bf2_spec_aa_rough(r_out, NORMAL, VIEW, mobile_mode);\n\t}\n" + a4)
			ok = true
	elif kind == "executor":
		var a1: String = "varying vec3 v_exec_obj_norm;"
		var a2: String = "\tv_exec_obj_norm = NORMAL;"
		var a3: String = "\tfloat ndv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);"
		if (a1 in code) and (a2 in code) and (a3 in code):
			var ex_u_inj: String = (
				"uniform float bf2_weather_amt = 1.0;\n"
				+ "uniform sampler2D micro_det_alb_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform sampler2D micro_det_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;\n"
				+ "uniform float micro_det_scale = 0.085;\n"
				+ "uniform float micro_det_nrm_str = 0.72;\n"
				+ "uniform float micro_det_alb_str = 0.80;\n"
				+ a1 + "\nvarying vec3 v_world_pos;\n" + BF2_WEATHER_FUNCS_GLSL
			)
			code = code.replace(a1, ex_u_inj)
			code = code.replace(a2, a2 + "\n\tv_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;")
			var ex_inj: String = """\tfloat bf2_w = clamp(bf2_weather_amt, 0.0, 1.25);
\tif (bf2_w > 0.01) {
\t\tfloat bf2_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat bf2_hi_f = 1.0 - smoothstep(260.0, 1200.0, bf2_cdist);
\t\tfloat bf2_mid_f = 1.0 - smoothstep(1200.0, 4600.0, bf2_cdist);
\t\tvec4 wth = bf2_eval_weather(exec_p, exec_n, 0.014, bf2_hi_f, bf2_mid_f);
\t\tvec3 bf2_tint = mix(vec3(0.94, 0.98, 1.04), vec3(0.76, 0.73, 0.70), wth.w);
\t\tvec3 w_col = col * bf2_tint * (0.78 + (1.0 - wth.x) * 0.28) * (1.0 - wth.y * 0.28);
\t\tcol = mix(col, w_col, min(bf2_w, 1.0));
\t\tfloat r_bf2 = mix(r_out, 0.20, wth.z * exec_macro.y * 0.78);
\t\tr_bf2 = mix(r_bf2, 0.86, clamp(wth.w * 0.78 + (1.0 - exec_macro.y) * 0.55, 0.0, 1.0) * 0.74);
\t\tr_out = mix(r_out, clamp(r_bf2, 0.18, 0.88), min(bf2_w, 1.0));
\t\tm_out = mix(m_out, clamp(mix(m_out, 0.72, wth.z * 0.55) * (1.0 - wth.w * 0.45), 0.16, 0.78), min(bf2_w, 1.0));
\t}
\tif (micro_det_nrm_str > 0.005 || micro_det_alb_str > 0.005) {
\t\tfloat md_cdist = length(v_world_pos - CAMERA_POSITION_WORLD);
\t\tfloat md_fade = 1.0 - smoothstep(160.0, 720.0, md_cdist);
\t\tif (md_fade > 0.005) {
\t\t\tvec3 md_p = exec_p * micro_det_scale;
\t\t\tvec3 md_alb = bf2_sample_micro_tri_alb(micro_det_alb_tex, md_p, exec_n, mobile_mode);
\t\t\tfloat md_l = dot(md_alb, vec3(0.299, 0.587, 0.114));
\t\t\tfloat md_mod = clamp(md_l / 0.94, 0.66, 1.07);
\t\t\tcol *= mix(1.0, md_mod, micro_det_alb_str * md_fade);
\t\t\tfloat md_groove = clamp((0.90 - md_l) * 4.5, 0.0, 1.0);
\t\t\tfloat md_edge = clamp((md_l - 0.972) * 26.0, 0.0, 1.0);
\t\t\tr_out = clamp(r_out + (md_groove * 0.14 - md_edge * 0.11) * md_fade, 0.16, 0.92);
\t\t\tm_out = clamp(m_out + (md_edge * 0.12 - md_groove * 0.10) * md_fade, 0.10, 0.86);
\t\t\tif (micro_det_nrm_str > 0.005) {
\t\t\t\tvec3 md_do = bf2_sample_micro_tri_nrm(micro_det_nrm_tex, md_p, exec_n, mobile_mode);
\t\t\t\tvec3 md_dw = normalize(MODEL_MATRIX[0].xyz) * md_do.x + normalize(MODEL_MATRIX[1].xyz) * md_do.y + normalize(MODEL_MATRIX[2].xyz) * md_do.z;
\t\t\t\tvec3 md_dv = mat3(VIEW_MATRIX) * md_dw;
\t\t\t\tmd_dv -= NORMAL * dot(md_dv, NORMAL);
\t\t\t\tNORMAL = normalize(NORMAL + md_dv * (micro_det_nrm_str * md_fade));
\t\t\t}
\t\t}
\t}
\tr_out = bf2_spec_aa_rough(r_out, NORMAL, VIEW, mobile_mode);
"""
			code = code.replace(a3, ex_inj + a3)
			ok = true
	if not ok:
		return base_sh
	var patched := Shader.new()
	patched.code = code
	return patched

func _get_shader_arch_weathering(dbl: bool = false) -> Shader:
	if dbl:
		if _arch_weather_dbl_shader == null:
			_arch_weather_dbl_shader = Shader.new()
			_arch_weather_dbl_shader.code = "shader_type spatial;\nrender_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;\n" + ARCH_BF2_WEATHER_SHADER_BODY
		return _arch_weather_dbl_shader
	if _arch_weather_shader == null:
		_arch_weather_shader = Shader.new()
		_arch_weather_shader.code = "shader_type spatial;\nrender_mode blend_mix, depth_draw_opaque, cull_back, specular_schlick_ggx;\n" + ARCH_BF2_WEATHER_SHADER_BODY
	return _arch_weather_shader

func apply_bf2_architecture_weathering(node: Node, weather_amt: float = 1.0, world_scale: float = 0.011) -> int:
	if node == null or not is_instance_valid(node):
		return 0
	if SquadronState.is_mobile_mode():
		return 0
	var upgraded: int = 0
	var stk: Array[Node] = [node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if not (mat is StandardMaterial3D):
						continue
					var sm := mat as StandardMaterial3D
					if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
						continue
					if sm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
						continue
					var mlow: String = sm.resource_name.to_lower()
					# Skip pure emissive fixtures, glass, foliage, water, holographic screens
					var is_skip: bool = (
						("tunnelled" in mlow) or ("hangarglow" in mlow) or ("warmwindow" in mlow)
						or ("worklamp" in mlow) or ("bridgegallery" in mlow) or ("statusred" in mlow)
						or ("reactorcyan" in mlow) or ("glass" in mlow) or ("canopy" in mlow)
						or ("glow" in mlow) or ("laser" in mlow) or ("plasma" in mlow)
						or ("holo" in mlow) or ("beacon" in mlow) or ("light" in mlow)
						or ("leaf" in mlow) or ("palm" in mlow) or ("foliage" in mlow)
						or ("water" in mlow) or ("shield" in mlow)
					)
					if is_skip:
						continue
					# Skip non-textured uniform glowing lights (keep textured architectural hulls with window emission maps!)
					if sm.emission_enabled and sm.emission_texture == null and sm.albedo_texture == null:
						continue
					var is_dbl: bool = (sm.cull_mode == BaseMaterial3D.CULL_DISABLED)
					var sh_mat := ShaderMaterial.new()
					sh_mat.shader = _get_shader_arch_weathering(is_dbl)
					_copy_std_pbr_to_shader(sm, sh_mat, Color.WHITE, false, 1.05, false, true, 2.2)
					sh_mat.set_shader_parameter("uv1_scale", sm.uv1_scale)
					sh_mat.set_shader_parameter("uv1_offset", sm.uv1_offset)
					var is_colored_accent: bool = ("copper" in mlow) or ("bronze" in mlow) or ("brass" in mlow) or ("crimson" in mlow) or ("clamp" in mlow) or ("pipe" in mlow)
					var is_fondor_isd_hull: bool = ("durasteelhull" in mlow) or ("armordeck" in mlow)
					var eff_w: float = weather_amt * (0.50 if is_colored_accent else (0.72 if is_fondor_isd_hull else 1.0))
					var eff_ground: float = 0.94 if is_colored_accent else (0.88 if is_fondor_isd_hull else 0.68)
					if "darkstructure" in mlow:
						eff_w = weather_amt * 0.72
						eff_ground = 0.88
					sh_mat.set_shader_parameter("bf2_weather_amt", eff_w)
					sh_mat.set_shader_parameter("bf2_world_scale", world_scale)
					sh_mat.set_shader_parameter("bf2_albedo_ground", eff_ground)
					sh_mat.set_shader_parameter("mobile_mode", 0.0)
					_bind_micro_detail_to_shader(sh_mat, true, maxf(0.025, world_scale * 4.4), 0.72 if not is_colored_accent else 0.44, 0.78 if not is_colored_accent else 0.48)
					mi.set_surface_override_material(s, sh_mat)
					upgraded += 1
		for ch in cur.get_children():
			stk.append(ch)
	return upgraded

func _get_shader_starship_metal(dbl: bool) -> Shader:
	if dbl:
		if _metal_dbl_shader == null:
			_metal_dbl_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/starship_aerospace_metal_dbl.gdshader"), "starship_metal")
		return _metal_dbl_shader
	if _metal_shader == null:
		_metal_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/starship_aerospace_metal.gdshader"), "starship_metal")
	return _metal_shader

func _get_shader_capital_aztec(dbl: bool) -> Shader:
	if dbl:
		if _aztec_dbl_shader == null:
			_aztec_dbl_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/capital_aztec_hull_dbl.gdshader"), "capital_aztec")
		return _aztec_dbl_shader
	if _aztec_shader == null:
		_aztec_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/capital_aztec_hull.gdshader"), "capital_aztec")
	return _aztec_shader

func _get_shader_executor_hull() -> Shader:
	if _executor_shader == null:
		_executor_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/executor_ilm_hull.gdshader"), "executor")
	return _executor_shader

func _get_shader_ds_trench() -> Shader:
	if _ds_trench_shader == null:
		_ds_trench_shader = _patch_shader_with_bf2_weather(_load_shader_res("res://assets/shaders/ds_trench_hull.gdshader"), "ds_trench")
	return _ds_trench_shader

func _get_shader_turbine_stator() -> Shader:
	if _turbine_stator_shader == null:
		_turbine_stator_shader = _load_shader_res("res://assets/shaders/turbine_stator_disc.gdshader")
	return _turbine_stator_shader

func _proc_hash2(ix: int, iy: int, seed_v: int, mod_n: int = 512) -> float:
	var x: int = ((ix % mod_n) + mod_n) % mod_n
	var y: int = ((iy % mod_n) + mod_n) % mod_n
	var h: int = (x * 374761393 + y * 668265263 + seed_v * 1442695041) & 0x7fffffff
	h = ((h ^ (h >> 13)) * 1274126177) & 0x7fffffff
	return float((h ^ (h >> 16)) & 0xffff) / 65535.0

func _build_periodic_bilerp_table(period: int, seed_v: int) -> PackedFloat32Array:
	var tbl := PackedFloat32Array()
	tbl.resize(period * period)
	for j in range(period):
		var row_off: int = j * period
		for i in range(period):
			tbl[row_off + i] = _proc_hash2(i, j, seed_v, period)
	return tbl

func _get_brushed_metal_tex() -> Texture2D:
	if _brushed_metal_tex != null:
		return _brushed_metal_tex
	var N: int = 256 if SquadronState.is_mobile_mode() else 512
	var t_s1 := _build_periodic_bilerp_table(96, 17)
	var t_s2 := _build_periodic_bilerp_table(192, 43)
	var t_cl := _build_periodic_bilerp_table(64, 71)
	var t_pa := _build_periodic_bilerp_table(8, 97)
	var t_pb := _build_periodic_bilerp_table(20, 131)

	# Precompute X coordinates and smoothstep weights per pixel column
	var s1_i0 := PackedInt32Array(); var s1_i1 := PackedInt32Array(); var s1_ux := PackedFloat32Array()
	var s2_i0 := PackedInt32Array(); var s2_i1 := PackedInt32Array(); var s2_ux := PackedFloat32Array()
	var cl_i0 := PackedInt32Array(); var cl_i1 := PackedInt32Array(); var cl_ux := PackedFloat32Array()
	var pa_i0 := PackedInt32Array(); var pa_i1 := PackedInt32Array(); var pa_ux := PackedFloat32Array()
	var pb_i0 := PackedInt32Array(); var pb_i1 := PackedInt32Array(); var pb_ux := PackedFloat32Array()
	s1_i0.resize(N); s1_i1.resize(N); s1_ux.resize(N)
	s2_i0.resize(N); s2_i1.resize(N); s2_ux.resize(N)
	cl_i0.resize(N); cl_i1.resize(N); cl_ux.resize(N)
	pa_i0.resize(N); pa_i1.resize(N); pa_ux.resize(N)
	pb_i0.resize(N); pb_i1.resize(N); pb_ux.resize(N)
	var inv_n: float = 1.0 / float(N)
	for x in range(N):
		var u: float = float(x) * inv_n
		var f1: float = u * 96.0; var i0_1: int = int(floor(f1)); var tx1: float = f1 - float(i0_1)
		s1_i0[x] = i0_1 % 96; s1_i1[x] = (i0_1 + 1) % 96; s1_ux[x] = tx1 * tx1 * (3.0 - 2.0 * tx1)
		var f2: float = u * 192.0; var i0_2: int = int(floor(f2)); var tx2: float = f2 - float(i0_2)
		s2_i0[x] = i0_2 % 192; s2_i1[x] = (i0_2 + 1) % 192; s2_ux[x] = tx2 * tx2 * (3.0 - 2.0 * tx2)
		var fc: float = u * 16.0; var i0_c: int = int(floor(fc)); var txc: float = fc - float(i0_c)
		cl_i0[x] = i0_c % 64; cl_i1[x] = (i0_c + 1) % 64; cl_ux[x] = txc * txc * (3.0 - 2.0 * txc)
		var fa: float = u * 8.0; var i0_a: int = int(floor(fa)); var txa: float = fa - float(i0_a)
		pa_i0[x] = i0_a % 8; pa_i1[x] = (i0_a + 1) % 8; pa_ux[x] = txa * txa * (3.0 - 2.0 * txa)
		var fb: float = u * 20.0; var i0_b: int = int(floor(fb)); var txb: float = fb - float(i0_b)
		pb_i0[x] = i0_b % 20; pb_i1[x] = (i0_b + 1) % 20; pb_ux[x] = txb * txb * (3.0 - 2.0 * txb)

	var data := PackedByteArray()
	data.resize(N * N * 4)
	for y in range(N):
		var v: float = float(y) * inv_n
		var fy1: float = v * 10.0; var j0_1: int = int(floor(fy1)); var ty1: float = fy1 - float(j0_1)
		var uy1: float = ty1 * ty1 * (3.0 - 2.0 * ty1)
		var r1a: int = (j0_1 % 96) * 96; var r1b: int = ((j0_1 + 1) % 96) * 96

		var fy2: float = v * 20.0; var j0_2: int = int(floor(fy2)); var ty2: float = fy2 - float(j0_2)
		var uy2: float = ty2 * ty2 * (3.0 - 2.0 * ty2)
		var r2a: int = (j0_2 % 192) * 192; var r2b: int = ((j0_2 + 1) % 192) * 192

		var fyc: float = v * 64.0; var j0_c: int = int(floor(fyc)); var tyc: float = fyc - float(j0_c)
		var uyc: float = tyc * tyc * (3.0 - 2.0 * tyc)
		var rca: int = (j0_c % 64) * 64; var rcb: int = ((j0_c + 1) % 64) * 64

		var fya: float = v * 8.0; var j0_a: int = int(floor(fya)); var tya: float = fya - float(j0_a)
		var uya: float = tya * tya * (3.0 - 2.0 * tya)
		var raa: int = (j0_a % 8) * 8; var rab: int = ((j0_a + 1) % 8) * 8

		var fyb: float = v * 20.0; var j0_b: int = int(floor(fyb)); var tyb: float = fyb - float(j0_b)
		var uyb: float = tyb * tyb * (3.0 - 2.0 * tyb)
		var rba: int = (j0_b % 20) * 20; var rbb: int = ((j0_b + 1) % 20) * 20

		var row_base: int = y * N * 4
		for x in range(N):
			var ux1: float = s1_ux[x]
			var i1a: int = s1_i0[x]; var i1b: int = s1_i1[x]
			var st1: float = lerpf(lerpf(t_s1[r1a + i1a], t_s1[r1a + i1b], ux1), lerpf(t_s1[r1b + i1a], t_s1[r1b + i1b], ux1), uy1)

			var ux2: float = s2_ux[x]
			var i2a: int = s2_i0[x]; var i2b: int = s2_i1[x]
			var st2: float = lerpf(lerpf(t_s2[r2a + i2a], t_s2[r2a + i2b], ux2), lerpf(t_s2[r2b + i2a], t_s2[r2b + i2b], ux2), uy2)

			var uxc: float = cl_ux[x]
			var ica: int = cl_i0[x]; var icb: int = cl_i1[x]
			var clp: float = lerpf(lerpf(t_cl[rca + ica], t_cl[rca + icb], uxc), lerpf(t_cl[rcb + ica], t_cl[rcb + icb], uxc), uyc)

			var uxa: float = pa_ux[x]
			var iaa: int = pa_i0[x]; var iab: int = pa_i1[x]
			var pta: float = lerpf(lerpf(t_pa[raa + iaa], t_pa[raa + iab], uxa), lerpf(t_pa[rab + iaa], t_pa[rab + iab], uxa), uya)

			var uxb: float = pb_ux[x]
			var iba: int = pb_i0[x]; var ibb: int = pb_i1[x]
			var ptb: float = lerpf(lerpf(t_pb[rba + iba], t_pb[rba + ibb], uxb), lerpf(t_pb[rbb + iba], t_pb[rbb + ibb], uxb), uyb)

			var brush: float = clampf(0.5 + (st1 - 0.5) * 0.48 + (st2 - 0.5) * 0.28 + (clp - 0.5) * 0.14, 0.0, 1.0)
			var sheen: float = clampf(0.5 + (pta - 0.5) * 0.52 + (ptb - 0.5) * 0.30, 0.0, 1.0)
			var h_val: float = clampf(brush * 0.58 + sheen * 0.42, 0.0, 1.0)
			var o: int = row_base + x * 4
			data[o] = int(roundf(brush * 255.0))
			data[o + 1] = int(roundf(sheen * 255.0))
			data[o + 2] = int(roundf(h_val * 255.0))
			data[o + 3] = 255

	var img := Image.create_from_data(N, N, false, Image.FORMAT_RGBA8, data)
	img.generate_mipmaps()
	_brushed_metal_tex = ImageTexture.create_from_image(img)
	return _brushed_metal_tex

func _get_aztec_detail_tex() -> Texture2D:
	if _aztec_detail_tex != null:
		return _aztec_detail_tex
	var N: int = 256 if SquadronState.is_mobile_mode() else 512
	var n_mask: int = N - 1
	var h1_tbl := _build_periodic_bilerp_table(16, 11)
	var h2_tbl := _build_periodic_bilerp_table(32, 37)
	var h3_tbl := _build_periodic_bilerp_table(64, 73)
	var data := PackedByteArray()
	data.resize(N * N * 4)

	for y in range(N):
		var row1: int = (y >> 5) & 15
		var ly1: int = y & 31
		var row1_off: int = row1 * 16
		var r1_shift: int = (row1 & 1) * 16
		var row2: int = (y >> 4) & 31
		var ly2: int = y & 15
		var row2_off: int = row2 * 32
		var row3: int = (y >> 3) & 63
		var ly3: int = y & 7
		var row3_off: int = row3 * 64
		var row_base: int = y * N * 4
		var ly1_seam: bool = (ly1 == 0 or ly1 == 31)
		var ly1_bev: bool = (ly1 == 1 or ly1 == 30)
		var ly1_riv: bool = (ly1 == 3 or ly1 == 28)
		var ly2_bay: bool = (ly2 >= 2 and ly2 <= 13)
		var ly2_bay_edge: bool = (ly2 == 2 or ly2 == 13)
		for x in range(N):
			var x_shift1: int = (x + r1_shift) & n_mask
			var col1: int = (x_shift1 >> 5) & 15
			var h1: float = h1_tbl[row1_off + col1]
			var lx1: int = x_shift1 & 31
			var seam1: bool = lx1 == 0 or lx1 == 31 or ly1_seam

			var sub_split: bool = h1 > 0.36
			var sub_shift: int = 8 if (sub_split and h1 > 0.68) else 0
			var x_shift2: int = (x + sub_shift) & n_mask
			var col2: int = (x_shift2 >> 4) & 31
			var h2: float = h2_tbl[row2_off + col2]
			var lx2: int = x_shift2 & 15
			var seam2: bool = sub_split and (lx2 == 0 or ly2 == 0)

			var fine_split: bool = h2 > 0.64
			var col3: int = (x >> 3) & 63
			var h3: float = h3_tbl[row3_off + col3]
			var lx3: int = x & 7
			var seam3: bool = fine_split and (lx3 == 0 or ly3 == 0)

			var gh: int = (x * 374761393 + y * 668265263 + 157253759) & 0x7fffffff
			gh = ((gh ^ (gh >> 13)) * 1274126177) & 0x7fffffff
			var grain: float = (float((gh ^ (gh >> 16)) & 0xffff) / 65535.0) * 0.04 - 0.02

			var recessed_bay: bool = sub_split and h2 < 0.16 and lx2 >= 2 and lx2 <= 13 and ly2_bay
			var plate_tone: float = 0.66 + (h1 - 0.5) * 0.44 + ((h2 - 0.5) * 0.30 if sub_split else 0.0) + ((h3 - 0.5) * 0.18 if fine_split else 0.0) + grain
			if recessed_bay:
				plate_tone -= 0.24
			plate_tone = clampf(plate_tone, 0.22, 1.0)

			var cavity: float = 1.0
			if seam1:
				cavity = 0.50
			elif lx1 == 1 or lx1 == 30 or ly1_bev:
				cavity = 0.82
			elif seam2:
				cavity = 0.64
			elif sub_split and (lx2 == 1 or ly2 == 1):
				cavity = 0.88
			elif seam3:
				cavity = 0.76

			if recessed_bay and (lx2 == 2 or lx2 == 13 or ly2_bay_edge):
				cavity = minf(cavity, 0.56)
			elif (not seam1) and (lx1 == 3 or lx1 == 28) and ly1_riv and h1 > 0.48:
				cavity = minf(cavity, 0.68)

			var o: int = row_base + x * 4
			data[o] = int(roundf(plate_tone * 255.0))
			data[o + 1] = int(roundf(cavity * 255.0))
			data[o + 2] = int(roundf(clampf(0.5 + grain * 4.0, 0.0, 1.0) * 255.0))
			data[o + 3] = 255

	var img := Image.create_from_data(N, N, false, Image.FORMAT_RGBA8, data)
	img.generate_mipmaps()
	_aztec_detail_tex = ImageTexture.create_from_image(img)
	return _aztec_detail_tex

func _get_eta2_interior_tex() -> Texture2D:
	if _eta2_interior_tex != null:
		return _eta2_interior_tex
	const N: int = 512
	var cell_tbl := _build_periodic_bilerp_table(8, 41)
	var data := PackedByteArray()
	data.resize(N * N * 4)
	for y in range(N):
		var cell_y: int = (y >> 6) & 7
		var ly: int = y & 63
		var cy_off: int = cell_y * 8
		var ly_seam: bool = (ly <= 1 or ly >= 62)
		var ly_riv_a: bool = (ly == 5 or ly == 58 or ly == 32)
		var ly_riv_b: bool = (ly == 5 or ly == 58)
		var row_base: int = y * N * 4
		for x in range(N):
			var cell_x: int = (x >> 6) & 7
			var lx: int = x & 63
			var h_cell: float = cell_tbl[cy_off + cell_x]
			var seam: bool = lx <= 1 or lx >= 62 or ly_seam
			var rivet: bool = ((lx == 5 or lx == 58) and ly_riv_a) or (ly_riv_b and lx == 32)
			var bh: int = ((x >> 1) * 374761393 + (y >> 3) * 668265263 + 119743688) & 0x7fffffff
			bh = ((bh ^ (bh >> 13)) * 1274126177) & 0x7fffffff
			var brush: float = float((bh ^ (bh >> 16)) & 0xffff) / 65535.0
			var base_tone: float = 0.18 + (h_cell - 0.5) * 0.055 + (brush - 0.5) * 0.028
			var r: float = base_tone * 0.94
			var g: float = base_tone * 1.00
			var b: float = base_tone * 1.12
			if cell_x == 1 and cell_y == 1 and lx >= 12 and lx <= 52 and (ly & 7) < 4:
				r *= 0.74
				g *= 0.76
				b *= 0.78
			elif cell_x == 3 and cell_y == 2 and ly >= 26 and ly <= 34 and lx >= 14 and lx <= 48 and (lx & 7) < 4:
				r = 0.18
				g = 0.46
				b = 0.64
			if seam:
				r *= 0.55
				g *= 0.55
				b *= 0.55
			elif rivet:
				r *= 1.18
				g *= 1.18
				b *= 1.18
			var o: int = row_base + x * 4
			data[o] = int(roundf(clampf(r * 255.0, 0.0, 255.0)))
			data[o + 1] = int(roundf(clampf(g * 255.0, 0.0, 255.0)))
			data[o + 2] = int(roundf(clampf(b * 255.0, 0.0, 255.0)))
			data[o + 3] = 255
	var img := Image.create_from_data(N, N, false, Image.FORMAT_RGBA8, data)
	img.generate_mipmaps()
	_eta2_interior_tex = ImageTexture.create_from_image(img)
	return _eta2_interior_tex

func _channel_mask(ch: BaseMaterial3D.TextureChannel) -> Vector4:
	match ch:
		BaseMaterial3D.TEXTURE_CHANNEL_RED:
			return Vector4(1.0, 0.0, 0.0, 0.0)
		BaseMaterial3D.TEXTURE_CHANNEL_GREEN:
			return Vector4(0.0, 1.0, 0.0, 0.0)
		BaseMaterial3D.TEXTURE_CHANNEL_BLUE:
			return Vector4(0.0, 0.0, 1.0, 0.0)
		BaseMaterial3D.TEXTURE_CHANNEL_ALPHA:
			return Vector4(0.0, 0.0, 0.0, 1.0)
		_:
			return Vector4(0.3333, 0.3333, 0.3334, 0.0)

func _copy_std_pbr_to_shader(sm: StandardMaterial3D, sh_mat: ShaderMaterial, tint_override: Color, use_tint_override: bool, norm_scale_val: float, strip_emission: bool, allow_derive_norm: bool, derive_str: float) -> void:
	sh_mat.resource_name = sm.resource_name
	if sm.albedo_texture != null:
		sh_mat.set_shader_parameter("albedo_tex", sm.albedo_texture)
		sh_mat.set_shader_parameter("has_albedo_tex", 1.0)
	else:
		sh_mat.set_shader_parameter("has_albedo_tex", 0.0)
	sh_mat.set_shader_parameter("albedo_tint", tint_override if use_tint_override else sm.albedo_color)

	var n_tex: Texture2D = sm.normal_texture if sm.normal_enabled else null
	if n_tex == null and allow_derive_norm and sm.albedo_texture != null:
		n_tex = _derive_normal_from_albedo(sm.albedo_texture, derive_str)
	if n_tex != null:
		sh_mat.set_shader_parameter("normal_tex", n_tex)
		sh_mat.set_shader_parameter("has_normal_tex", 1.0)
		sh_mat.set_shader_parameter("normal_scale", maxf(sm.normal_scale if sm.normal_enabled else 0.0, norm_scale_val))
	else:
		sh_mat.set_shader_parameter("has_normal_tex", 0.0)
		sh_mat.set_shader_parameter("normal_scale", norm_scale_val)

	if sm.roughness_texture != null:
		sh_mat.set_shader_parameter("rough_tex", sm.roughness_texture)
		sh_mat.set_shader_parameter("has_rough_tex", 1.0)
		sh_mat.set_shader_parameter("rough_channel_mask", _channel_mask(sm.roughness_texture_channel))
		sh_mat.set_shader_parameter("base_roughness", sm.roughness if sm.roughness > 0.05 else 1.0)
	else:
		sh_mat.set_shader_parameter("has_rough_tex", 0.0)
		sh_mat.set_shader_parameter("base_roughness", clampf(sm.roughness, 0.08, 0.96))

	if sm.metallic_texture != null:
		sh_mat.set_shader_parameter("metal_tex", sm.metallic_texture)
		sh_mat.set_shader_parameter("has_metal_tex", 1.0)
		sh_mat.set_shader_parameter("metal_channel_mask", _channel_mask(sm.metallic_texture_channel))
		sh_mat.set_shader_parameter("base_metallic", sm.metallic if sm.metallic > 0.05 else 1.0)
	else:
		sh_mat.set_shader_parameter("has_metal_tex", 0.0)
		sh_mat.set_shader_parameter("base_metallic", clampf(sm.metallic, 0.0, 1.0))

	if sm.ao_enabled and sm.ao_texture != null:
		sh_mat.set_shader_parameter("ao_tex", sm.ao_texture)
		sh_mat.set_shader_parameter("has_ao_tex", 1.0)
		sh_mat.set_shader_parameter("ao_channel_mask", _channel_mask(sm.ao_texture_channel))
		sh_mat.set_shader_parameter("ao_strength", clampf(sm.ao_light_affect, 0.35, 1.0))
	else:
		sh_mat.set_shader_parameter("has_ao_tex", 0.0)

	var bogus_em: bool = strip_emission or (sm.emission_enabled and sm.albedo_texture != null and sm.emission_texture == sm.albedo_texture)
	if (not bogus_em) and sm.emission_enabled and sm.emission_texture != null:
		sh_mat.set_shader_parameter("emission_tex", sm.emission_texture)
		sh_mat.set_shader_parameter("has_emission_tex", 1.0)
		var em_t: Color = sm.emission if (sm.emission_operator == BaseMaterial3D.EMISSION_OP_MULTIPLY and (sm.emission.r + sm.emission.g + sm.emission.b) > 0.01) else Color.WHITE
		sh_mat.set_shader_parameter("emission_tint", em_t)
		sh_mat.set_shader_parameter("emission_energy", maxf(sm.emission_energy_multiplier, 1.0))
	elif (not bogus_em) and sm.emission_enabled and (sm.emission.r + sm.emission.g + sm.emission.b) > 0.02 and sm.emission_energy_multiplier > 0.01:
		sh_mat.set_shader_parameter("has_emission_tex", 0.0)
		sh_mat.set_shader_parameter("emission_tint", sm.emission)
		sh_mat.set_shader_parameter("emission_energy", sm.emission_energy_multiplier)
	else:
		sh_mat.set_shader_parameter("has_emission_tex", 0.0)
		sh_mat.set_shader_parameter("emission_energy", 0.0)

func _make_starship_metal_mat(sm: StandardMaterial3D, raw_max_d: float, prof: String, dbl: bool, tint_override: Color = Color.WHITE, use_tint_override: bool = false, ck_style: int = -1, ck_dash: Color = Color(0.32, 0.88, 1.0), suppress_blue_em: bool = false, em_boost: float = 0.0, grain_mul: float = 2.6) -> ShaderMaterial:
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = _get_shader_starship_metal(dbl)
	var is_jedi: bool = (prof == "jedi_pbr")
	var is_chrome: bool = (prof == "chrome")
	var rough_p: float = 1.0 if prof == "weathered" else (0.55 if prof == "anodized" else 0.0)
	var n_sc: float = 1.05 if prof == "weathered" else (1.02 if is_jedi else 0.96)
	var d_str: float = 0.85 if prof == "weathered" else 0.72
	_copy_std_pbr_to_shader(sm, sh_mat, tint_override, use_tint_override, n_sc, false, not is_chrome, d_str)
	sh_mat.set_shader_parameter("brushed_metal_tex", _get_brushed_metal_tex())
	sh_mat.set_shader_parameter("grain_scale", grain_mul / maxf(0.05, raw_max_d))
	sh_mat.set_shader_parameter("metal_strength", 1.0)
	sh_mat.set_shader_parameter("rough_profile", rough_p)
	sh_mat.set_shader_parameter("is_chrome_craft", 1.0 if is_chrome else 0.0)
	sh_mat.set_shader_parameter("is_jedi_pbr", 1.0 if is_jedi else 0.0)
	sh_mat.set_shader_parameter("damage_frac", 0.0)
	var is_mob_sm: bool = SquadronState.is_mobile_mode()
	sh_mat.set_shader_parameter("mobile_mode", 1.0 if is_mob_sm else 0.0)
	var bf2_sm_w: float = 0.0
	if (not is_mob_sm) and (not is_chrome) and ck_style < 0:
		bf2_sm_w = 0.48 if prof == "weathered" else (0.16 if is_jedi else (0.36 if prof == "anodized" else 0.30))
	sh_mat.set_shader_parameter("bf2_weather_amt", bf2_sm_w)
	sh_mat.set_shader_parameter("cockpit_style", ck_style)
	sh_mat.set_shader_parameter("ck_dash_col", ck_dash)
	sh_mat.set_shader_parameter("suppress_blue_emission", 1.0 if suppress_blue_em else 0.0)
	var md_scale_sm: float = (1.6 if ck_style >= 0 else 1.8) / maxf(0.05, raw_max_d)
	var md_nrm_sm: float = 0.0 if (is_chrome or is_jedi or ck_style >= 0) else (0.10 if prof == "weathered" else 0.07)
	var md_alb_sm: float = 0.0 if (is_chrome or is_jedi or ck_style >= 0) else (0.20 if prof == "weathered" else 0.14)
	_bind_micro_detail_to_shader(sh_mat, false, md_scale_sm, md_nrm_sm, md_alb_sm)
	if em_boost > 0.01 and float(sh_mat.get_shader_parameter("emission_energy")) > 0.01:
		sh_mat.set_shader_parameter("emission_energy", em_boost)
	return sh_mat

func _make_capital_aztec_mat(sm: StandardMaterial3D, raw_max_d: float, dbl: bool, tint_override: Color = Color.WHITE, use_tint_override: bool = false, strip_emission: bool = false, cap_em_max: float = 99.0) -> ShaderMaterial:
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = _get_shader_capital_aztec(dbl)
	_copy_std_pbr_to_shader(sm, sh_mat, tint_override, use_tint_override, 1.35, strip_emission, true, 2.4)
	if cap_em_max < 90.0:
		var cur_em: float = float(sh_mat.get_shader_parameter("emission_energy"))
		if cur_em > cap_em_max:
			sh_mat.set_shader_parameter("emission_energy", cap_em_max)
	sh_mat.set_shader_parameter("aztec_tex", _get_aztec_detail_tex())
	sh_mat.set_shader_parameter("aztec_scale", 18.0 / maxf(0.1, raw_max_d))
	sh_mat.set_shader_parameter("aztec_strength", 1.0)
	sh_mat.set_shader_parameter("metal_strength", 1.0)
	sh_mat.set_shader_parameter("damage_frac", 0.0)
	var is_mob_cap: bool = SquadronState.is_mobile_mode()
	sh_mat.set_shader_parameter("mobile_mode", 1.0 if is_mob_cap else 0.0)
	sh_mat.set_shader_parameter("bf2_weather_amt", 0.0 if is_mob_cap else 1.0)
	_bind_micro_detail_to_shader(sh_mat, true, 34.0 / maxf(0.1, raw_max_d), 0.78, 0.85)
	return sh_mat

func _make_executor_role_mat(role_id: int, raw_max_d: float, res_name: String) -> ShaderMaterial:
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = _get_shader_executor_hull()
	sh_mat.resource_name = res_name
	var ps: float = 1.0
	if raw_max_d > 0.01 and absf(raw_max_d - 720.0) / 720.0 > 0.12:
		ps = 720.0 / raw_max_d
	sh_mat.set_shader_parameter("exec_role", role_id)
	sh_mat.set_shader_parameter("pos_scale", ps)
	sh_mat.set_shader_parameter("damage_frac", 0.0)
	var is_mob_ex: bool = SquadronState.is_mobile_mode()
	sh_mat.set_shader_parameter("mobile_mode", 1.0 if is_mob_ex else 0.0)
	sh_mat.set_shader_parameter("bf2_weather_amt", 0.0 if is_mob_ex else 1.0)
	_bind_micro_detail_to_shader(sh_mat, true, 0.085, 0.72, 0.80)
	return sh_mat

func _is_capital_hull_glb(plow: String) -> bool:
	return (
		("isd.glb" in plow) or ("venator.glb" in plow) or ("venator_republic.glb" in plow)
		or ("homeone.glb" in plow) or ("mc40.glb" in plow) or ("interdictor.glb" in plow)
		or ("munificent.glb" in plow) or ("arquitens.glb" in plow) or ("nebulon-b.glb" in plow)
		or ("dreadnaught.glb" in plow) or ("cr90.glb" in plow) or ("cr90_hq.glb" in plow)
		or ("gr75.glb" in plow) or ("gozanti.glb" in plow) or ("lucrehulk.glb" in plow)
		or ("bblucrehulk.glb" in plow) or ("victory1.glb" in plow) or ("victory2.glb" in plow)
		or ("providence.glb" in plow) or ("providence_aaa.glb" in plow) or ("recusant.glb" in plow) or ("acclamator.glb" in plow)
		or ("pelta_phoenix.glb" in plow) or ("pelta_republic.glb" in plow) or ("finalizer.glb" in plow)
		or ("supremacy.glb" in plow) or ("shield-gate.glb" in plow) or ("death_star_ii.glb" in plow)
		or ("core_ship.glb" in plow) or ("cis_missile_frigate.glb" in plow) or ("cis_missile_frigate_aaa.glb" in plow) or ("hammerhead.glb" in plow)
		or ("sith_battlecruiser.glb" in plow) or ("sith_destroyer.glb" in plow)
		or ("immobilizer418.glb" in plow) or ("lancer.glb" in plow) or ("quasar_fire.glb" in plow)
		or ("raider_corvette.glb" in plow) or ("raider_corvette_aaa.glb" in plow) or ("centurion.glb" in plow) or ("arc_hammer.glb" in plow)
		or ("mc75_profundity_aaa.glb" in plow) or ("mc80_homeone_aaa.glb" in plow)
		or ("mc95_cruiser_aaa.glb" in plow) or ("nebulon_c_frigate_aaa.glb" in plow)
	)

func _is_walker_glb(plow: String) -> bool:
	return (
		("atat.glb" in plow) or ("atst.glb" in plow) or ("atte.glb" in plow)
		or ("atact.glb" in plow) or ("atpt.glb" in plow) or ("aat.glb" in plow)
		or ("hailfire.glb" in plow) or ("dwarf_spider.glb" in plow)
		or ("homing_spider.glb" in plow) or ("probe.glb" in plow)
	)

func set_hull_damage_frac(root_node: Node, frac: float) -> void:
	if root_node == null or not is_instance_valid(root_node):
		return
	var df: float = clampf(frac, 0.0, 1.0)
	var mats: Array[ShaderMaterial] = []
	if root_node.has_meta("_damage_hull_mats"):
		var cached_v: Variant = root_node.get_meta("_damage_hull_mats")
		if cached_v is Array:
			for it in (cached_v as Array):
				if it is ShaderMaterial:
					mats.append(it as ShaderMaterial)
	else:
		var stk: Array[Node] = [root_node]
		while not stk.is_empty():
			var cur: Node = stk.pop_back()
			if cur is MeshInstance3D:
				var mi := cur as MeshInstance3D
				if mi.mesh != null:
					for s in range(mi.mesh.get_surface_count()):
						var m: Material = mi.get_active_material(s)
						if m is ShaderMaterial:
							var sm := m as ShaderMaterial
							var is_hull_sh: bool = (sm.shader != null) and (
								sm.shader == _metal_shader or sm.shader == _metal_dbl_shader
								or sm.shader == _aztec_shader or sm.shader == _aztec_dbl_shader
								or sm.shader == _executor_shader
								or sm.get_shader_parameter("damage_frac") != null
							)
							if is_hull_sh and not mats.has(sm):
								mats.append(sm)
			for ch in cur.get_children():
				stk.append(ch)
		root_node.set_meta("_damage_hull_mats", mats)
	for sm_i in mats:
		sm_i.set_shader_parameter("damage_frac", df)

func _resolve_capital_engine_key(glb_path: String) -> String:
	var fn: String = glb_path.get_file().get_basename().to_lower()
	if fn == "nebulon-b":
		return "nebulonb"
	if fn == "cr90_hq":
		return "cr90"
	if CAPITAL_ENGINE_NOZZLES.has(fn):
		return fn
	return ""

func _resolve_capital_engine_color(cap_key: String, faction: String) -> Color:
	if cap_key == "executor":
		return Color(1.0, 0.282, 0.094)
	if cap_key == "cr90" or cap_key == "cr90_aaa":
		return Color(1.0, 0.667, 0.333)
	if cap_key == "venator" or cap_key == "venator_republic":
		return Color(0.333, 0.784, 1.0)
	if cap_key == "lucrehulk" or cap_key == "munificent" or cap_key == "malevolence_aaa":
		return Color(0.267, 0.847, 1.0)
	if cap_key == "homeone" or cap_key == "mc40" or cap_key == "nebulonb" or cap_key == "gr75" or cap_key == "mc80_homeone_aaa" or cap_key == "mc80_liberty_aaa" or cap_key == "nebulon_c_frigate_aaa":
		return Color(1.0, 0.596, 0.282)
	if cap_key == "mc75_profundity_aaa" or cap_key == "mc95_cruiser_aaa" or cap_key == "raider_corvette_aaa" or cap_key == "isd2_aaa" or cap_key == "peridea_chimaera_kintsugi_aaa" or cap_key == "arquitens_aaa":
		return Color(0.28, 0.84, 1.0)
	if cap_key == "dreadnaught" or cap_key == "dreadnaught_cruiser_aaa":
		return Color(1.0, 0.596, 0.282) if faction.to_lower() == "alliance" else Color(0.267, 0.847, 1.0)
	if faction.to_lower() == "alliance":
		return Color(1.0, 0.596, 0.282)
	return Color(0.40, 0.80, 1.0)

func attach_capital_engine_glows(cap_root: Node3D, glb_path: String, extent: float, faction: String = "") -> Node3D:
	if cap_root == null or not is_instance_valid(cap_root):
		return null
	var cap_key: String = _resolve_capital_engine_key(glb_path)
	if cap_key.is_empty():
		return null
	var spec: Dictionary = CAPITAL_ENGINE_NOZZLES[cap_key] as Dictionary
	var nozzles: Array = spec.get("nozzles", []) as Array
	if nozzles.is_empty():
		return null
	var canon_m: float = float(spec.get("canon_m", 300.0))

	var target_parent: Node3D = cap_root
	var s_to_local: float = extent / maxf(1.0, canon_m)
	var meta_owner: Node3D = null
	if cap_root.has_meta("model_node"):
		meta_owner = cap_root
	else:
		var search_q: Array[Node] = [cap_root]
		var depth_lim: int = 0
		while not search_q.is_empty() and depth_lim < 12 and meta_owner == null:
			depth_lim += 1
			var cur_n: Node = search_q.pop_front()
			for ch_n in cur_n.get_children():
				if ch_n is Node3D and (ch_n as Node3D).has_meta("model_node"):
					meta_owner = ch_n as Node3D
					break
				if ch_n is Node3D:
					search_q.append(ch_n)
	if meta_owner != null:
		var mdl_v: Variant = meta_owner.get_meta("model_node", null)
		if mdl_v is Node3D and is_instance_valid(mdl_v as Node3D):
			target_parent = mdl_v as Node3D
			var raw_sz: Vector3 = meta_owner.get_meta("raw_size", Vector3.ZERO) as Vector3
			var raw_z: float = raw_sz.z if raw_sz.z > 0.001 else float(meta_owner.get_meta("raw_max_d", canon_m))
			if raw_z > 0.001 and absf(raw_z - canon_m) / canon_m > 0.12:
				s_to_local = raw_z / canon_m
			else:
				s_to_local = 1.0

	var col: Color = _resolve_capital_engine_color(cap_key, faction)
	var is_isd_sun: bool = ("isd" in cap_key) or ("venator" in cap_key) or ("victory" in cap_key)
	var is_lite: bool = SquadronState.is_mobile_mode()
	var plume_len_mul: float = 0.0 if is_lite else (4.4 if is_isd_sun else 3.2)

	var grp := Node3D.new()
	grp.name = "CapitalEngineGlows_%s" % cap_key

	var st_disc := SurfaceTool.new()
	st_disc.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_core := SurfaceTool.new()
	st_core.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_plume := SurfaceTool.new()
	if plume_len_mul > 0.01:
		st_plume.begin(Mesh.PRIMITIVE_TRIANGLES)

	for nz_v in nozzles:
		var nz: Array = nz_v as Array
		var nx: float = float(nz[0]) * s_to_local
		var ny: float = float(nz[1]) * s_to_local
		var nr: float = float(nz[3]) * s_to_local
		var raw_ins: float = float(nz[4])
		var inset: float = (raw_ins * s_to_local) if not is_nan(raw_ins) else ((-nr * 0.14) if is_isd_sun else (nr * 0.18))
		var nz_pos: float = float(nz[2]) * s_to_local + inset

		# 1. Turbine stator glow disc (expanded & pushed cleanly to bell exit for blinding ISD/Venator engine suns!)
		var dr: float = nr * (1.36 if is_isd_sun else 1.05)
		var p00 := Vector3(nx - dr, ny - dr, nz_pos)
		var p10 := Vector3(nx + dr, ny - dr, nz_pos)
		var p11 := Vector3(nx + dr, ny + dr, nz_pos)
		var p01 := Vector3(nx - dr, ny + dr, nz_pos)
		st_disc.set_normal(Vector3(0.0, 0.0, -1.0))
		st_disc.set_uv(Vector2(0.0, 0.0)); st_disc.add_vertex(p00)
		st_disc.set_uv(Vector2(1.0, 0.0)); st_disc.add_vertex(p10)
		st_disc.set_uv(Vector2(1.0, 1.0)); st_disc.add_vertex(p11)
		st_disc.set_uv(Vector2(0.0, 0.0)); st_disc.add_vertex(p00)
		st_disc.set_uv(Vector2(1.0, 1.0)); st_disc.add_vertex(p11)
		st_disc.set_uv(Vector2(0.0, 1.0)); st_disc.add_vertex(p01)

		# 2. Blinding white-hot inner reactor sun core quad slightly aft (-Z)
		var cr: float = nr * (0.94 if is_isd_sun else 0.56)
		var cz: float = nz_pos - nr * (0.22 if is_isd_sun else 0.08)
		var c00 := Vector3(nx - cr, ny - cr, cz)
		var c10 := Vector3(nx + cr, ny - cr, cz)
		var c11 := Vector3(nx + cr, ny + cr, cz)
		var c01 := Vector3(nx - cr, ny + cr, cz)
		st_core.set_normal(Vector3(0.0, 0.0, -1.0))
		st_core.set_uv(Vector2(0.0, 0.0)); st_core.add_vertex(c00)
		st_core.set_uv(Vector2(1.0, 0.0)); st_core.add_vertex(c10)
		st_core.set_uv(Vector2(1.0, 1.0)); st_core.add_vertex(c11)
		st_core.set_uv(Vector2(0.0, 0.0)); st_core.add_vertex(c00)
		st_core.set_uv(Vector2(1.0, 1.0)); st_core.add_vertex(c11)
		st_core.set_uv(Vector2(0.0, 1.0)); st_core.add_vertex(c01)

		# 3. Tapered aft volumetric ion plume cone along -Z (Desktop only)
		if plume_len_mul > 0.01:
			var plen: float = nr * plume_len_mul
			var r_base: float = nr * (1.02 if is_isd_sun else 0.84)
			var r_tip: float = nr * (0.22 if is_isd_sun else 0.12)
			var segs: int = 12
			for si in range(segs):
				var a0: float = float(si) / float(segs) * TAU
				var a1: float = float(si + 1) / float(segs) * TAU
				var ca0: float = cos(a0); var sa0: float = sin(a0)
				var ca1: float = cos(a1); var sa1: float = sin(a1)
				var n0 := Vector3(ca0, sa0, 0.0)
				var n1 := Vector3(ca1, sa1, 0.0)
				var b0 := Vector3(nx + ca0 * r_base, ny + sa0 * r_base, nz_pos)
				var b1 := Vector3(nx + ca1 * r_base, ny + sa1 * r_base, nz_pos)
				var t0 := Vector3(nx + ca0 * r_tip, ny + sa0 * r_tip, nz_pos - plen)
				var t1 := Vector3(nx + ca1 * r_tip, ny + sa1 * r_tip, nz_pos - plen)
				st_plume.set_normal(n0); st_plume.set_uv(Vector2(0.0, 0.0)); st_plume.add_vertex(b0)
				st_plume.set_normal(n1); st_plume.set_uv(Vector2(1.0, 0.0)); st_plume.add_vertex(b1)
				st_plume.set_normal(n1); st_plume.set_uv(Vector2(1.0, 1.0)); st_plume.add_vertex(t1)
				st_plume.set_normal(n0); st_plume.set_uv(Vector2(0.0, 0.0)); st_plume.add_vertex(b0)
				st_plume.set_normal(n1); st_plume.set_uv(Vector2(1.0, 1.0)); st_plume.add_vertex(t1)
				st_plume.set_normal(n0); st_plume.set_uv(Vector2(0.0, 1.0)); st_plume.add_vertex(t0)

	var stator_sh := _get_shader_turbine_stator()
	var disc_mat := ShaderMaterial.new()
	disc_mat.shader = stator_sh
	disc_mat.set_shader_parameter("glow_col", col)
	disc_mat.set_shader_parameter("throttle", 1.0)
	disc_mat.set_shader_parameter("gain", 4.6 if is_isd_sun else 2.4)
	var disc_mi := MeshInstance3D.new()
	disc_mi.name = "TurbineStatorDiscs"
	disc_mi.mesh = st_disc.commit()
	disc_mi.material_override = disc_mat
	disc_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	grp.add_child(disc_mi)

	var core_mat := ShaderMaterial.new()
	core_mat.shader = stator_sh
	core_mat.set_shader_parameter("glow_col", col.lerp(Color.WHITE, 0.80 if is_isd_sun else 0.65))
	core_mat.set_shader_parameter("throttle", 1.0)
	core_mat.set_shader_parameter("gain", 6.8 if is_isd_sun else 3.2)
	var core_mi := MeshInstance3D.new()
	core_mi.name = "TurbineHotCores"
	core_mi.mesh = st_core.commit()
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	grp.add_child(core_mi)

	if plume_len_mul > 0.01:
		if _plume_shader == null:
			_plume_shader = Shader.new()
			_plume_shader.code = PLUME_SHADER
		var plume_mat := ShaderMaterial.new()
		plume_mat.shader = _plume_shader
		plume_mat.set_shader_parameter("glow_col", col)
		plume_mat.set_shader_parameter("gain", 3.4 if is_isd_sun else 2.05)
		var plume_mi := MeshInstance3D.new()
		plume_mi.name = "TurbinePlumes"
		plume_mi.mesh = st_plume.commit()
		plume_mi.material_override = plume_mat
		plume_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		grp.add_child(plume_mi)

	target_parent.add_child(grp)
	return grp

func _mfd_px(img: Image, x: int, y: int, col: Color) -> void:
	if x >= 0 and x < 512 and y >= 0 and y < 512:
		img.set_pixel(x, y, col)

func _mfd_line(img: Image, x0: int, y0: int, x1: int, y1: int, col: Color, thick: int = 1) -> void:
	var dx: int = absi(x1 - x0)
	var dy: int = absi(y1 - y0)
	var sx: int = 1 if x0 < x1 else -1
	var sy: int = 1 if y0 < y1 else -1
	var err: int = dx - dy
	var cx: int = x0
	var cy: int = y0
	var steps: int = dx + dy + 2
	for _i in range(steps):
		if thick <= 1:
			_mfd_px(img, cx, cy, col)
		else:
			for oy in range(-thick + 1, thick):
				for ox in range(-thick + 1, thick):
					_mfd_px(img, cx + ox, cy + oy, col)
		if cx == x1 and cy == y1:
			break
		var e2: int = err * 2
		if e2 > -dy:
			err -= dy
			cx += sx
		if e2 < dx:
			err += dx
			cy += sy

func _mfd_frame(img: Image, x0: int, y0: int, x1: int, y1: int, border: Color, corner: Color, tick: int = 10) -> void:
	img.fill_rect(Rect2i(x0, y0, x1 - x0 + 1, 2), border)
	img.fill_rect(Rect2i(x0, y1 - 1, x1 - x0 + 1, 2), border)
	img.fill_rect(Rect2i(x0, y0, 2, y1 - y0 + 1), border)
	img.fill_rect(Rect2i(x1 - 1, y0, 2, y1 - y0 + 1), border)
	# Crisp illuminated corner brackets
	img.fill_rect(Rect2i(x0, y0, tick, 3), corner)
	img.fill_rect(Rect2i(x0, y0, 3, tick), corner)
	img.fill_rect(Rect2i(x1 - tick + 1, y0, tick, 3), corner)
	img.fill_rect(Rect2i(x1 - 2, y0, 3, tick), corner)
	img.fill_rect(Rect2i(x0, y1 - 2, tick, 3), corner)
	img.fill_rect(Rect2i(x0, y1 - tick + 1, 3, tick), corner)
	img.fill_rect(Rect2i(x1 - tick + 1, y1 - 2, tick, 3), corner)
	img.fill_rect(Rect2i(x1 - 2, y1 - tick + 1, 3, tick), corner)

func _mfd_ring(img: Image, cx: int, cy: int, r: float, col: Color, a0: float = 0.0, a1: float = TAU, thick: int = 1) -> void:
	var segs: int = maxi(24, int(r * 3.0))
	var prev_x: int = cx + int(roundf(cos(a0) * r))
	var prev_y: int = cy + int(roundf(sin(a0) * r))
	for i in range(1, segs + 1):
		var a: float = lerpf(a0, a1, float(i) / float(segs))
		var nx: int = cx + int(roundf(cos(a) * r))
		var ny: int = cy + int(roundf(sin(a) * r))
		_mfd_line(img, prev_x, prev_y, nx, ny, col, thick)
		prev_x = nx
		prev_y = ny

func _get_awing_mfd_tex() -> Texture2D:
	if _awing_mfd_tex != null:
		return _awing_mfd_tex
	var img := Image.create(512, 512, false, Image.FORMAT_RGB8)
	var bg_dark := Color(0.014, 0.042, 0.068)
	var bg_scan := Color(0.008, 0.026, 0.044)
	var grid_col := Color(0.05, 0.22, 0.30)
	var frame_dim := Color(0.10, 0.44, 0.58)
	var cyan_hi := Color(0.28, 0.96, 1.0)
	var cyan_mid := Color(0.14, 0.68, 0.84)
	var green_hi := Color(0.26, 0.98, 0.56)
	var green_dim := Color(0.08, 0.40, 0.22)
	var amber_hi := Color(1.0, 0.72, 0.20)
	var red_hi := Color(1.0, 0.26, 0.18)

	img.fill(bg_dark)
	for sy in range(0, 512, 3):
		img.fill_rect(Rect2i(0, sy, 512, 1), bg_scan)

	# 1. Left Main MFD (Island 10: U=[0.016,0.424], V=[0.191,0.692] -> x=10..215, y=100..352)
	# Top-down RZ-1 A-Wing shield & hull status wireframe + shield bars
	img.fill_rect(Rect2i(10, 100, 206, 252), Color(0.012, 0.036, 0.058))
	for gx in range(30, 210, 24):
		img.fill_rect(Rect2i(gx, 106, 1, 240), grid_col)
	for gy in range(118, 346, 24):
		img.fill_rect(Rect2i(14, gy, 198, 1), grid_col)
	_mfd_frame(img, 12, 102, 214, 350, frame_dim, cyan_hi, 12)
	# Header status blocks
	img.fill_rect(Rect2i(22, 110, 44, 6), cyan_hi)
	img.fill_rect(Rect2i(72, 110, 26, 6), green_hi)
	img.fill_rect(Rect2i(152, 110, 52, 6), amber_hi)
	# Elliptical fore/aft shield status arcs around A-Wing wireframe
	var aw_cx: int = 113
	var aw_cy: int = 222
	_mfd_ring(img, aw_cx, aw_cy, 68.0, cyan_mid, 0.0, TAU, 1)
	_mfd_ring(img, aw_cx, aw_cy, 76.0, cyan_hi, -PI * 0.82, -PI * 0.18, 2)
	_mfd_ring(img, aw_cx, aw_cy, 76.0, green_hi, PI * 0.18, PI * 0.82, 2)
	# Top-down RZ-1 A-Wing arrowhead silhouette wireframe
	var nose := Vector2i(aw_cx, aw_cy - 54)
	var mid_l := Vector2i(aw_cx - 24, aw_cy - 10)
	var mid_r := Vector2i(aw_cx + 24, aw_cy - 10)
	var wing_l := Vector2i(aw_cx - 46, aw_cy + 34)
	var wing_r := Vector2i(aw_cx + 46, aw_cy + 34)
	var tail_l := Vector2i(aw_cx - 28, aw_cy + 48)
	var tail_r := Vector2i(aw_cx + 28, aw_cy + 48)
	var notch := Vector2i(aw_cx, aw_cy + 34)
	_mfd_line(img, nose.x, nose.y, mid_l.x, mid_l.y, green_hi, 2)
	_mfd_line(img, nose.x, nose.y, mid_r.x, mid_r.y, green_hi, 2)
	_mfd_line(img, mid_l.x, mid_l.y, wing_l.x, wing_l.y, green_hi, 2)
	_mfd_line(img, mid_r.x, mid_r.y, wing_r.x, wing_r.y, green_hi, 2)
	_mfd_line(img, wing_l.x, wing_l.y, tail_l.x, tail_l.y, green_hi, 2)
	_mfd_line(img, wing_r.x, wing_r.y, tail_r.x, tail_r.y, green_hi, 2)
	_mfd_line(img, tail_l.x, tail_l.y, notch.x, notch.y, green_hi, 2)
	_mfd_line(img, tail_r.x, tail_r.y, notch.x, notch.y, green_hi, 2)
	# Twin wingtip blaster pods & central canopy ellipse
	_mfd_line(img, wing_l.x - 4, wing_l.y - 26, wing_l.x - 4, wing_l.y + 8, cyan_hi, 2)
	_mfd_line(img, wing_r.x + 4, wing_r.y - 26, wing_r.x + 4, wing_r.y + 8, cyan_hi, 2)
	_mfd_ring(img, aw_cx, aw_cy + 4, 14.0, cyan_hi, 0.0, TAU, 1)
	_mfd_line(img, aw_cx, aw_cy - 54, aw_cx, aw_cy + 34, frame_dim, 1)
	# Bottom segmented SHIELD & HULL bars
	for bi in range(10):
		var bx: int = 24 + bi * 18
		img.fill_rect(Rect2i(bx, 314, 14, 9), cyan_hi if bi < 8 else grid_col)
		img.fill_rect(Rect2i(bx, 330, 14, 9), green_hi if bi < 9 else grid_col)

	# 2. Center Main Circular Targeting Radar Scope (Islands 6,8,9,12,26,27: center (296,417), r=86)
	var r_cx: int = 296
	var r_cy: int = 417
	_mfd_ring(img, r_cx, r_cy, 82.0, cyan_hi, 0.0, TAU, 2)
	_mfd_ring(img, r_cx, r_cy, 60.0, frame_dim, 0.0, TAU, 1)
	_mfd_ring(img, r_cx, r_cy, 38.0, cyan_mid, 0.0, TAU, 1)
	_mfd_ring(img, r_cx, r_cy, 16.0, green_hi, 0.0, TAU, 1)
	_mfd_line(img, r_cx - 82, r_cy, r_cx + 82, r_cy, frame_dim, 1)
	_mfd_line(img, r_cx, r_cy - 82, r_cx, r_cy + 82, frame_dim, 1)
	for ti in range(-3, 4):
		if ti == 0:
			continue
		img.fill_rect(Rect2i(r_cx + ti * 20, r_cy - 4, 2, 9), cyan_mid)
		img.fill_rect(Rect2i(r_cx - 4, r_cy + ti * 20, 9, 2), cyan_mid)
	# Radar sweep beam & tactical contacts
	_mfd_line(img, r_cx, r_cy, r_cx + 54, r_cy - 58, green_hi, 2)
	_mfd_line(img, r_cx, r_cy, r_cx + 42, r_cy - 66, green_dim, 1)
	img.fill_rect(Rect2i(r_cx + 26, r_cy - 34, 7, 7), red_hi)
	_mfd_frame(img, r_cx + 22, r_cy - 38, r_cx + 36, r_cy - 24, red_hi, amber_hi, 4)
	img.fill_rect(Rect2i(r_cx - 44, r_cy - 22, 6, 6), red_hi)
	img.fill_rect(Rect2i(r_cx + 38, r_cy + 24, 6, 6), cyan_hi)
	img.fill_rect(Rect2i(r_cx - 22, r_cy + 36, 6, 6), green_hi)

	# 3. Center Upper Wide Display (Island 7: U=[0.567,0.982], V=[0.017,0.192] -> x=292..502, y=10..96)
	img.fill_rect(Rect2i(292, 10, 210, 86), Color(0.012, 0.038, 0.062))
	_mfd_frame(img, 293, 11, 501, 95, frame_dim, cyan_hi, 10)
	img.fill_rect(Rect2i(302, 52, 190, 2), frame_dim)
	for tx in range(304, 496, 16):
		img.fill_rect(Rect2i(tx, 18, 2, 7), cyan_mid)
		img.fill_rect(Rect2i(tx, 82, 2, 6), frame_dim)
	# Dual scrolling-style telemetry waveform traces
	var w_px: int = 304
	var w_py1: int = 52
	var w_py2: int = 58
	for wx in range(304, 492, 3):
		var ph: float = float(wx - 304) * 0.085
		var wy1: int = 48 + int(roundf(sin(ph) * 14.0 + sin(ph * 2.7) * 6.0))
		var wy2: int = 56 + int(roundf(cos(ph * 1.35) * 10.0))
		if wx > 304:
			_mfd_line(img, w_px, w_py1, wx, wy1, cyan_hi, 1)
			_mfd_line(img, w_px, w_py2, wx, wy2, green_hi, 1)
		w_px = wx
		w_py1 = wy1
		w_py2 = wy2
	# Center amber gunsight bracket
	_mfd_frame(img, 384, 34, 412, 70, amber_hi, amber_hi, 6)

	# 4. Right Main Tactical Screen (Island 1: U=[0.639,0.924], V=[0.231,0.479] -> x=328..472, y=120..244)
	img.fill_rect(Rect2i(328, 120, 144, 124), Color(0.012, 0.038, 0.060))
	for gx in range(344, 466, 20):
		img.fill_rect(Rect2i(gx, 124, 1, 116), grid_col)
	for gy in range(136, 240, 20):
		img.fill_rect(Rect2i(332, gy, 136, 1), grid_col)
	_mfd_frame(img, 329, 121, 471, 243, frame_dim, cyan_hi, 10)
	_mfd_ring(img, 400, 174, 32.0, cyan_hi, 0.0, TAU, 1)
	_mfd_ring(img, 400, 174, 14.0, amber_hi, 0.0, TAU, 1)
	_mfd_line(img, 358, 174, 382, 174, cyan_hi, 1)
	_mfd_line(img, 418, 174, 442, 174, cyan_hi, 1)
	_mfd_line(img, 400, 134, 400, 156, cyan_hi, 1)
	_mfd_line(img, 400, 192, 400, 212, cyan_hi, 1)
	# Bottom waveform + 3 status indicators
	var rx_p: int = 338
	var ry_p: int = 224
	for rx in range(338, 462, 4):
		var ry: int = 224 + int(roundf(sin(float(rx) * 0.14) * 7.0))
		if rx > 338:
			_mfd_line(img, rx_p, ry_p, rx, ry, green_hi, 1)
		rx_p = rx
		ry_p = ry
	img.fill_rect(Rect2i(338, 129, 14, 5), green_hi)
	img.fill_rect(Rect2i(356, 129, 14, 5), cyan_hi)
	img.fill_rect(Rect2i(374, 129, 14, 5), amber_hi)

	# 5. Far-Right 3 Vertical Thrust & Capacitor Bars (Islands 5,4,3: y=262..375)
	var bar_xs: Array[int] = [388, 431, 474]
	var bar_fills: Array[int] = [9, 9, 7]
	var bar_cols: Array[Color] = [cyan_hi, cyan_hi, amber_hi]
	for bi in range(3):
		var bx0: int = bar_xs[bi]
		img.fill_rect(Rect2i(bx0, 262, 30, 113), Color(0.010, 0.030, 0.048))
		_mfd_frame(img, bx0, 262, bx0 + 29, 374, frame_dim, cyan_hi, 5)
		for seg in range(11):
			var sy: int = 362 - seg * 9
			var filled: bool = seg < bar_fills[bi]
			var scol: Color = bar_cols[bi] if filled else grid_col
			if filled and seg >= 8:
				scol = green_hi if bi < 2 else red_hi
			img.fill_rect(Rect2i(bx0 + 4, sy, 22, 6), scol)

	# 6. Right-Center Vertical Throttle Bar (Island 2: U=[0.278,0.371], V=[0.728,0.976] -> x=144..188, y=374..498)
	img.fill_rect(Rect2i(144, 374, 44, 124), Color(0.010, 0.032, 0.052))
	_mfd_frame(img, 144, 374, 188, 498, frame_dim, cyan_hi, 7)
	for seg in range(12):
		var sy: int = 484 - seg * 9
		var scol: Color = cyan_hi if seg < 8 else (amber_hi if seg < 10 else grid_col)
		img.fill_rect(Rect2i(151, sy, 30, 6), scol)

	# 7. Far-Left & Right-Center Lower Circular Dials (centers (68,446) and (447,446), r=52)
	for di in range(2):
		var dcx: int = 68 if di == 0 else 447
		var dcy: int = 446
		var dcol: Color = cyan_hi if di == 0 else green_hi
		_mfd_ring(img, dcx, dcy, 49.0, frame_dim, 0.0, TAU, 2)
		_mfd_ring(img, dcx, dcy, 38.0, dcol, -PI * 0.78, PI * 0.45, 2)
		_mfd_ring(img, dcx, dcy, 18.0, cyan_mid, 0.0, TAU, 1)
		for k in range(12):
			var a: float = float(k) * TAU / 12.0
			_mfd_line(img, dcx + int(cos(a) * 39.0), dcy + int(sin(a) * 39.0), dcx + int(cos(a) * 48.0), dcy + int(sin(a) * 48.0), cyan_hi, 1)
		_mfd_line(img, dcx, dcy, dcx + (24 if di == 0 else -20), dcy - 22, amber_hi, 2)

	# 8. Far-Left Small Upper Status Block (Island 11: U=[0.020,0.131], V=[0.020,0.159] -> x=11..66, y=11..80)
	img.fill_rect(Rect2i(11, 11, 55, 69), Color(0.012, 0.036, 0.056))
	_mfd_frame(img, 11, 11, 66, 80, frame_dim, cyan_hi, 6)
	img.fill_rect(Rect2i(18, 22, 40, 6), green_hi)
	img.fill_rect(Rect2i(18, 34, 30, 6), cyan_hi)
	img.fill_rect(Rect2i(18, 46, 36, 6), cyan_mid)
	img.fill_rect(Rect2i(18, 58, 22, 6), amber_hi)

	# 9. Upper-Left Coaming Visor Strip (Island 0: U=[0.464,0.547], V=[0.214,0.614] -> x=238..280, y=112..312, rotated 90 deg)
	img.fill_rect(Rect2i(238, 112, 42, 200), Color(0.012, 0.038, 0.060))
	_mfd_frame(img, 239, 113, 279, 311, frame_dim, cyan_hi, 7)
	for vi in range(12):
		var vy: int = 124 + vi * 15
		var vcol: Color = green_hi if vi < 4 else (cyan_hi if vi < 9 else amber_hi)
		img.fill_rect(Rect2i(247, vy, 24, 8), vcol)

	img.generate_mipmaps()
	_awing_mfd_tex = ImageTexture.create_from_image(img)
	return _awing_mfd_tex

func _attach_awing_cockpit_canopy(ck_node: Node3D, root: Node3D, accent: Color, synced_mats: Array[ShaderMaterial] = [], glass_mats: Array[ShaderMaterial] = []) -> void:
	var glass_sh := _get_shader_cockpit_interior_glass()
	# Blender-measured local glTF stations for assets/fotg/cockpits/awing.glb (before ck's rot_y=180.0):
	# [z_base, z_crown, half_width, sill_y, top_y, arch_exp]
	# Seats millimeter-flush inside front sculpted hoop arch (Z=+0.258..+0.282, hw=0.338, sy=-0.224, ty=+0.202)
	# from rear bulkhead arch (Z=-0.44..-0.40) forward over dashboard/coaming down to nose lip (Z=+1.205).
	var stations: Array = [
		[-0.44, -0.40, 0.340, -0.224,  0.208, 0.98],
		[-0.18, -0.15, 0.344, -0.224,  0.214, 0.97],
		[ 0.06,  0.09, 0.342, -0.224,  0.211, 0.97],
		[ 0.258, 0.282, 0.338, -0.224,  0.202, 0.98],
		[ 0.48,  0.50, 0.326, -0.236,  0.142, 0.96],
		[ 0.72,  0.74, 0.300, -0.256,  0.048, 0.94],
		[ 0.95,  0.96, 0.252, -0.286, -0.056, 0.92],
		[ 1.10,  1.10, 0.195, -0.326, -0.132, 0.90],
		[ 1.205, 1.205, 0.148, -0.336, -0.178, 0.88],
	]
	var nz: int = 18
	var nx: int = 20
	var grid_pts: Array = []
	var grid_sy: PackedFloat32Array = PackedFloat32Array()
	grid_sy.resize(nz + 1)
	for iz in range(nz + 1):
		var f: float = (float(iz) / float(nz)) * float(stations.size() - 1)
		var i0: int = mini(stations.size() - 2, int(floor(f)))
		var t: float = f - float(i0)
		var a: Array = stations[i0]
		var b: Array = stations[i0 + 1]
		var zb: float = lerpf(float(a[0]), float(b[0]), t)
		var zc: float = lerpf(float(a[1]), float(b[1]), t)
		var hw: float = lerpf(float(a[2]), float(b[2]), t)
		var sy: float = lerpf(float(a[3]), float(b[3]), t)
		var ty: float = lerpf(float(a[4]), float(b[4]), t)
		var ep: float = lerpf(float(a[5]), float(b[5]), t)
		grid_sy[iz] = sy
		var row: Array[Vector3] = []
		for ix in range(nx + 1):
			var th: float = ((float(ix) / float(nx)) * 2.0 - 1.0) * (PI * 0.5)
			var ct: float = maxf(0.0, cos(th))
			var gx: float = sin(th) * hw
			var gy: float = sy + maxf(0.004, ty - sy) * pow(ct, ep)
			var gz: float = zb + (zc - zb) * ct
			row.append(Vector3(gx, gy, gz))
		grid_pts.append(row)

	var grid_nrm: Array = []
	for iz in range(nz + 1):
		var iz0: int = maxi(0, iz - 1)
		var iz1: int = mini(nz, iz + 1)
		var nrow: Array[Vector3] = []
		for ix in range(nx + 1):
			var ix0: int = maxi(0, ix - 1)
			var ix1: int = mini(nx, ix + 1)
			var p: Vector3 = grid_pts[iz][ix]
			var tx_v: Vector3 = grid_pts[iz][ix1] - grid_pts[iz][ix0]
			var tz_v: Vector3 = grid_pts[iz1][ix] - grid_pts[iz0][ix]
			var n: Vector3 = tz_v.cross(tx_v)
			if n.length_squared() < 1e-10:
				n = Vector3(0.0, -1.0, 0.0)
			else:
				n = n.normalized()
			var inward_ref: Vector3 = Vector3(0.0, grid_sy[iz] - 0.12, p.z) - p
			if n.dot(inward_ref) < 0.0:
				n = -n
			nrow.append(n)
		grid_nrm.append(nrow)

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for iz in range(nz):
		var v0: float = float(iz) / float(nz)
		var v1: float = float(iz + 1) / float(nz)
		for ix in range(nx):
			var u0: float = float(ix) / float(nx)
			var u1: float = float(ix + 1) / float(nx)
			var pa: Vector3 = grid_pts[iz][ix]
			var pb: Vector3 = grid_pts[iz][ix + 1]
			var pc: Vector3 = grid_pts[iz + 1][ix]
			var pd: Vector3 = grid_pts[iz + 1][ix + 1]
			var na: Vector3 = grid_nrm[iz][ix]
			var nb: Vector3 = grid_nrm[iz][ix + 1]
			var nc: Vector3 = grid_nrm[iz + 1][ix]
			var nd: Vector3 = grid_nrm[iz + 1][ix + 1]
			# Inward-facing CW triangles viewed from pilot eye inside canopy
			st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
			st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
			st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
			st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
			st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
			st.set_normal(nb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)

	var glass_mi := MeshInstance3D.new()
	glass_mi.name = "AWingCurvedCanopyGlass"
	glass_mi.mesh = st.commit()
	glass_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var mat := ShaderMaterial.new()
	mat.shader = glass_sh
	mat.resource_name = "AWingCurvedCanopyGlassMat"
	mat.render_priority = 2
	mat.set_shader_parameter("cockpit_style", 0)
	mat.set_shader_parameter("ck_dash_col", accent)
	mat.set_shader_parameter("ck_eye_local", Vector3(0.0, 0.015, -0.08))
	mat.set_shader_parameter("ck_fwd_z", 1.0)
	glass_mi.material_override = mat
	ck_node.add_child(glass_mi)
	root.set_meta("curved_canopy_mat", mat)
	root.set_meta("curved_canopy_mesh", glass_mi)
	synced_mats.append(mat)
	glass_mats.append(mat)

func _attach_generic_cockpit_canopy(root: Node3D, eye_pos: Vector3, accent: Color, ck_style: int, glb_path: String, synced_mats: Array[ShaderMaterial], glass_mats: Array[ShaderMaterial]) -> void:
	# Fitted curved 3D inner canopy glass dome for classic cockpits whose GLB lacks a glass pane.
	# Radius sits strictly behind opaque cockpit struts & dashboards so depth testing masks frames cleanly!
	var plow: String = glb_path.to_lower()
	var rad: float = 1.18
	if "tie_" in plow:
		rad = 0.96
	elif "falcon" in plow:
		rad = 1.50
	elif "eta2_" in plow:
		rad = 1.44
	elif ("lambda" in plow) or ("bwing" in plow) or ("v19" in plow) or ("ewing" in plow):
		rad = 1.24
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n_az: int = 28
	var n_el: int = 16
	var az_max: float = deg_to_rad(84.0)
	var el_min: float = deg_to_rad(-44.0)
	var el_max: float = deg_to_rad(68.0)
	var grid: Array = []
	for j in range(n_el + 1):
		var fv: float = float(j) / float(n_el)
		var el: float = lerpf(el_min, el_max, fv)
		var ce: float = cos(el)
		var se: float = sin(el)
		var row: Array[Vector3] = []
		for i in range(n_az + 1):
			var fu: float = float(i) / float(n_az)
			var az: float = lerpf(-az_max, az_max, fu)
			# Ship-local: -Z forward, +X right, +Y up
			var dir := Vector3(sin(az) * ce, se, -cos(az) * ce)
			row.append(eye_pos + dir * rad)
		grid.append(row)
	for j in range(n_el):
		var r0: Array = grid[j]
		var r1: Array = grid[j + 1]
		var v0: float = float(j) / float(n_el)
		var v1: float = float(j + 1) / float(n_el)
		for i in range(n_az):
			var u0: float = float(i) / float(n_az)
			var u1: float = float(i + 1) / float(n_az)
			var pa: Vector3 = r0[i]
			var pb: Vector3 = r0[i + 1]
			var pc: Vector3 = r1[i]
			var pd: Vector3 = r1[i + 1]
			# Physically sloped fighter canopy normal (tilted ~34 deg back for authentic grazing Fresnel & sky/dash reflections)
			var slope_bias := Vector3(0.0, -0.46, 0.24) if ck_style != 2 else Vector3(0.0, -0.26, 0.14)
			var na: Vector3 = ((eye_pos - pa).normalized() + slope_bias).normalized()
			var nb: Vector3 = ((eye_pos - pb).normalized() + slope_bias).normalized()
			var nc: Vector3 = ((eye_pos - pc).normalized() + slope_bias).normalized()
			var nd: Vector3 = ((eye_pos - pd).normalized() + slope_bias).normalized()
			st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
			st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
			st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
			st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
			st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
			st.set_normal(nb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)
	st.index()
	var glass_mi := MeshInstance3D.new()
	glass_mi.name = "FittedCurvedCanopyGlass"
	glass_mi.mesh = st.commit()
	glass_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var mat := ShaderMaterial.new()
	mat.shader = _get_shader_cockpit_interior_glass()
	mat.resource_name = "FittedCurvedCanopyGlassMat"
	mat.render_priority = 2
	mat.set_shader_parameter("cockpit_style", ck_style)
	mat.set_shader_parameter("ck_dash_col", accent)
	mat.set_shader_parameter("ck_eye_local", eye_pos)
	mat.set_shader_parameter("ck_fwd_z", -1.0)
	glass_mi.material_override = mat
	root.add_child(glass_mi)
	root.set_meta("curved_canopy_mat", mat)
	root.set_meta("curved_canopy_mesh", glass_mi)
	synced_mats.append(mat)
	glass_mats.append(mat)

func _make_swept_tube_mesh(pts: Array[Vector3], rx: float, ry: float, sides: int = 16) -> ArrayMesh:
	var n_pts: int = pts.size()
	if n_pts < 2 or sides < 6:
		return ArrayMesh.new()
	var rings: Array = []
	var ring_nrms: Array = []
	var prev_n := Vector3.ZERO
	for i in range(n_pts):
		var tangent: Vector3
		if i == 0:
			tangent = pts[1] - pts[0]
		elif i == n_pts - 1:
			tangent = pts[n_pts - 1] - pts[n_pts - 2]
		else:
			tangent = pts[i + 1] - pts[i - 1]
		if tangent.length_squared() < 1e-10:
			tangent = Vector3(0.0, 0.0, 1.0)
		else:
			tangent = tangent.normalized()
		var normal: Vector3
		if i == 0:
			var up_ref := Vector3(0.0, 1.0, 0.0) if absf(tangent.y) < 0.90 else Vector3(1.0, 0.0, 0.0)
			normal = tangent.cross(up_ref).normalized()
		else:
			normal = prev_n - tangent * prev_n.dot(tangent)
			if normal.length_squared() < 1e-8:
				var up_ref2 := Vector3(0.0, 1.0, 0.0) if absf(tangent.y) < 0.90 else Vector3(1.0, 0.0, 0.0)
				normal = tangent.cross(up_ref2).normalized()
			else:
				normal = normal.normalized()
		prev_n = normal
		var binormal := tangent.cross(normal).normalized()
		var ring: Array[Vector3] = []
		var nrow: Array[Vector3] = []
		for j in range(sides + 1):
			var ang: float = (float(j) / float(sides)) * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			var off := normal * (ca * rx) + binormal * (sa * ry)
			ring.append(pts[i] + off)
			var rn := normal * (ca / maxf(0.0001, rx)) + binormal * (sa / maxf(0.0001, ry))
			nrow.append(rn.normalized() if rn.length_squared() > 1e-10 else normal)
		rings.append(ring)
		ring_nrms.append(nrow)

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(n_pts - 1):
		var v0: float = float(i) / float(n_pts - 1)
		var v1: float = float(i + 1) / float(n_pts - 1)
		for j in range(sides):
			var u0: float = float(j) / float(sides)
			var u1: float = float(j + 1) / float(sides)
			var pa: Vector3 = rings[i][j]
			var pb: Vector3 = rings[i][j + 1]
			var pc: Vector3 = rings[i + 1][j]
			var pd: Vector3 = rings[i + 1][j + 1]
			var na: Vector3 = ring_nrms[i][j]
			var nb: Vector3 = ring_nrms[i][j + 1]
			var nc: Vector3 = ring_nrms[i + 1][j]
			var nd: Vector3 = ring_nrms[i + 1][j + 1]
			# Godot CW outward winding when cross((pc-pa), (pb-pa)) points along outward normal
			var tri_n: Vector3 = (pc - pa).cross(pb - pa)
			if tri_n.dot(na) >= 0.0:
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(pb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)
				st.set_normal(pd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(pd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
			else:
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
				st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(nb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)
	st.index()
	st.generate_normals()
	return st.commit()

func _attach_awing_external_canopy(model_root: Node3D) -> void:
	if model_root == null:
		return
	if model_root.find_child("AWingCanopyGroup", true, false) != null:
		return
	var hull_mi: MeshInstance3D = null
	var stk: Array[Node] = [model_root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D and (cur as MeshInstance3D).mesh != null:
			hull_mi = cur as MeshInstance3D
			break
		for ch in cur.get_children():
			stk.append(ch)
	if hull_mi == null:
		return
	var target_parent: Node = hull_mi.get_parent() if hull_mi.get_parent() != null else model_root

	var canopy_wrap := Node3D.new()
	canopy_wrap.name = "AWingCanopyGroup"
	canopy_wrap.transform = hull_mi.transform
	target_parent.add_child(canopy_wrap)

	# Millimeter-measured sill/arch stations [z, half_width, sill_y, top_y] on original FOTG a-wing.glb hull
	var ctrl: Array = [
		[-1.34, 0.480, 0.680, 1.270],
		[-1.00, 0.530, 0.680, 1.335],
		[-0.55, 0.562, 0.682, 1.405],
		[-0.10, 0.572, 0.690, 1.468],
		[ 0.25, 0.576, 0.696, 1.448],
		[ 0.50, 0.576, 0.702, 1.418],
		[ 0.92, 0.570, 0.696, 1.355],
		[ 1.36, 0.558, 0.688, 1.258],
		[ 1.82, 0.534, 0.670, 1.115],
		[ 2.22, 0.484, 0.642, 0.955],
		[ 2.60, 0.412, 0.608, 0.785],
		[ 2.86, 0.308, 0.574, 0.646],
		[ 3.04, 0.195, 0.550, 0.560],
	]

	var nz: int = 32
	var nx: int = 28
	var grid_pts: Array = []
	var grid_sy: PackedFloat32Array = PackedFloat32Array()
	grid_sy.resize(nz + 1)
	for iz in range(nz + 1):
		var u_raw: float = float(iz) / float(nz)
		var f: float = clampf(u_raw * float(ctrl.size() - 1), 0.0, float(ctrl.size()) - 1.0001)
		var i0: int = int(floor(f))
		var t: float = f - float(i0)
		var s: float = t * t * (3.0 - 2.0 * t)
		var a: Array = ctrl[i0]
		var b: Array = ctrl[mini(ctrl.size() - 1, i0 + 1)]
		var z_v: float = lerpf(float(a[0]), float(b[0]), t)
		var hw: float = lerpf(float(a[1]), float(b[1]), s)
		var sill_y: float = lerpf(float(a[2]), float(b[2]), s)
		var top_y: float = lerpf(float(a[3]), float(b[3]), s)
		var span_y: float = maxf(0.008, top_y - sill_y)
		grid_sy[iz] = sill_y
		var row: Array[Vector3] = []
		for ix in range(nx + 1):
			var theta: float = ((float(ix) / float(nx)) * 2.0 - 1.0) * (PI * 0.5)
			var gx: float = sin(theta) * hw
			var arch: float = pow(maxf(0.0, cos(theta)), 0.80)
			var gy: float = sill_y + span_y * arch
			row.append(Vector3(gx, gy, z_v))
		grid_pts.append(row)

	var grid_nrm: Array = []
	for iz in range(nz + 1):
		var iz0: int = maxi(0, iz - 1)
		var iz1: int = mini(nz, iz + 1)
		var nrow: Array[Vector3] = []
		for ix in range(nx + 1):
			var ix0: int = maxi(0, ix - 1)
			var ix1: int = mini(nx, ix + 1)
			var p: Vector3 = grid_pts[iz][ix]
			var tx_v: Vector3 = grid_pts[iz][ix1] - grid_pts[iz][ix0]
			var tz_v: Vector3 = grid_pts[iz1][ix] - grid_pts[iz0][ix]
			var n: Vector3 = tx_v.cross(tz_v)
			if n.length_squared() < 1e-10:
				n = Vector3(0.0, 1.0, 0.0)
			else:
				n = n.normalized()
			var outward_ref: Vector3 = p - Vector3(0.0, grid_sy[iz] - 0.14, p.z)
			if n.dot(outward_ref) < 0.0:
				n = -n
			nrow.append(n)
		grid_nrm.append(nrow)

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for iz in range(nz):
		var v0: float = float(iz) / float(nz)
		var v1: float = float(iz + 1) / float(nz)
		for ix in range(nx):
			var u0: float = float(ix) / float(nx)
			var u1: float = float(ix + 1) / float(nx)
			var pa: Vector3 = grid_pts[iz][ix]
			var pb: Vector3 = grid_pts[iz][ix + 1]
			var pc: Vector3 = grid_pts[iz + 1][ix]
			var pd: Vector3 = grid_pts[iz + 1][ix + 1]
			var na: Vector3 = grid_nrm[iz][ix]
			var nb: Vector3 = grid_nrm[iz][ix + 1]
			var nc: Vector3 = grid_nrm[iz + 1][ix]
			var nd: Vector3 = grid_nrm[iz + 1][ix + 1]
			# Outward-facing Godot CW winding
			var tri_n: Vector3 = (pc - pa).cross(pb - pa)
			if tri_n.dot(na) >= 0.0:
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(pb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)
				st.set_normal(pd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(pd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
			else:
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(nc); st.set_uv(Vector2(u0, v1)); st.add_vertex(pc)
				st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(na); st.set_uv(Vector2(u0, v0)); st.add_vertex(pa)
				st.set_normal(nd); st.set_uv(Vector2(u1, v1)); st.add_vertex(pd)
				st.set_normal(nb); st.set_uv(Vector2(u1, v0)); st.add_vertex(pb)

	# 1. Curved two-piece teardrop bubble canopy glass
	var glass_mi := MeshInstance3D.new()
	glass_mi.name = "AWingCanopyGlass"
	st.index()
	st.generate_normals()
	glass_mi.mesh = st.commit()
	glass_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	glass_mi.material_override = _get_ext_canopy_glass_mat()
	canopy_wrap.add_child(glass_mi)

	# 2. Multi-part beveled brushed-durasteel canopy frame
	var frame_mat := StandardMaterial3D.new()
	frame_mat.resource_name = "awing_canopy_frame"
	frame_mat.albedo_color = Color(0.42, 0.45, 0.49)
	frame_mat.metallic = 0.76
	frame_mat.roughness = 0.28
	frame_mat.clearcoat_enabled = true
	frame_mat.clearcoat = 0.28
	frame_mat.clearcoat_roughness = 0.20

	var frame_root := Node3D.new()
	frame_root.name = "AWingCanopyFrame"
	canopy_wrap.add_child(frame_root)

	# Transverse main windshield hoop arch at z = +0.50 (28 segs)
	var hoop_pts: Array[Vector3] = []
	for i in range(29):
		var th: float = ((float(i) / 28.0) * 2.0 - 1.0) * (PI * 0.5)
		hoop_pts.append(Vector3(sin(th) * 0.584, 0.70 + 0.725 * pow(maxf(0.0, cos(th)), 0.80), 0.50))
	var hoop_mi := MeshInstance3D.new()
	hoop_mi.name = "CanopyMainHoop"
	hoop_mi.mesh = _make_swept_tube_mesh(hoop_pts, 0.044, 0.034, 16)
	hoop_mi.material_override = frame_mat
	frame_root.add_child(hoop_mi)

	# Aft canopy collar arch at z = -1.34 (24 segs)
	var aft_pts: Array[Vector3] = []
	for i in range(25):
		var th_a: float = ((float(i) / 24.0) * 2.0 - 1.0) * (PI * 0.5)
		aft_pts.append(Vector3(sin(th_a) * 0.486, 0.678 + 0.600 * pow(maxf(0.0, cos(th_a)), 0.80), -1.34))
	var aft_mi := MeshInstance3D.new()
	aft_mi.name = "CanopyAftArch"
	aft_mi.mesh = _make_swept_tube_mesh(aft_pts, 0.034, 0.028, 14)
	aft_mi.material_override = frame_mat
	frame_root.add_child(aft_mi)

	# Left & right perimeter sill rails along all 13 ctrl stations
	for side_s in [-1.0, 1.0]:
		var sill_pts: Array[Vector3] = []
		for st_row in ctrl:
			sill_pts.append(Vector3(float(side_s) * float(st_row[1]), float(st_row[2]) + 0.008, float(st_row[0])))
		var sill_mi := MeshInstance3D.new()
		sill_mi.name = "CanopySillL" if side_s < 0.0 else "CanopySillR"
		sill_mi.mesh = _make_swept_tube_mesh(sill_pts, 0.024, 0.022, 12)
		sill_mi.material_override = frame_mat
		frame_root.add_child(sill_mi)

	# Forward nose brow hoop at z = 2.86..3.04
	var brow_pts: Array[Vector3] = []
	for i in range(17):
		var th_b: float = ((float(i) / 16.0) * 2.0 - 1.0) * (PI * 0.5)
		var ctb: float = maxf(0.0, cos(th_b))
		brow_pts.append(Vector3(sin(th_b) * 0.308, 0.574 + 0.072 * pow(ctb, 0.80), lerpf(2.86, 3.04, ctb)))
	var brow_mi := MeshInstance3D.new()
	brow_mi.name = "CanopyNoseBrow"
	brow_mi.mesh = _make_swept_tube_mesh(brow_pts, 0.024, 0.020, 12)
	brow_mi.material_override = frame_mat
	frame_root.add_child(brow_mi)

	# 3. Cockpit interior liner, glare shield, holo console accents & ejection seat
	var interior_root := Node3D.new()
	interior_root.name = "AWingCockpitInterior"
	canopy_wrap.add_child(interior_root)

	var dark_mat := StandardMaterial3D.new()
	dark_mat.albedo_color = Color(0.10, 0.11, 0.13)
	dark_mat.metallic = 0.32
	dark_mat.roughness = 0.72

	var floor_mi := MeshInstance3D.new()
	floor_mi.name = "CockpitTubLiner"
	var floor_bm := BoxMesh.new()
	floor_bm.size = Vector3(0.92, 0.12, 3.10)
	floor_mi.mesh = floor_bm
	floor_mi.position = Vector3(0.0, 0.56, 0.25)
	floor_mi.material_override = dark_mat
	interior_root.add_child(floor_mi)

	var dash_mi := MeshInstance3D.new()
	dash_mi.name = "InstrumentGlareShield"
	var dash_bm := BoxMesh.new()
	dash_bm.size = Vector3(0.84, 0.18, 0.82)
	dash_mi.mesh = dash_bm
	dash_mi.position = Vector3(0.0, 0.70, 0.96)
	dash_mi.rotation_degrees = Vector3(14.0, 0.0, 0.0)
	dash_mi.material_override = dark_mat
	interior_root.add_child(dash_mi)

	# Subtle glowing cyan & amber console instrument strips
	var cyan_mat := StandardMaterial3D.new()
	cyan_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cyan_mat.albedo_color = Color(0.24, 0.90, 1.0)
	var amber_mat := StandardMaterial3D.new()
	amber_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	amber_mat.albedo_color = Color(1.0, 0.62, 0.16)
	for cons_spec in [
		[Vector3(0.0, 0.755, 0.62), Vector3(0.22, 0.065, 0.02), cyan_mat],
		[Vector3(-0.20, 0.745, 0.64), Vector3(0.11, 0.048, 0.02), amber_mat],
		[Vector3(0.20, 0.745, 0.64), Vector3(0.11, 0.048, 0.02), cyan_mat],
	]:
		var c_mi := MeshInstance3D.new()
		var c_bm := BoxMesh.new()
		c_bm.size = cons_spec[1]
		c_mi.mesh = c_bm
		c_mi.position = cons_spec[0]
		c_mi.rotation_degrees = Vector3(-18.0, 0.0, 0.0)
		c_mi.material_override = cons_spec[2]
		interior_root.add_child(c_mi)

	# Contoured ejection seat backrest, headrest & shoulder bolsters
	var seat_back := MeshInstance3D.new()
	var sb_bm := BoxMesh.new()
	sb_bm.size = Vector3(0.46, 0.56, 0.14)
	seat_back.mesh = sb_bm
	seat_back.position = Vector3(0.0, 0.94, -0.32)
	seat_back.rotation_degrees = Vector3(-10.0, 0.0, 0.0)
	seat_back.material_override = frame_mat
	interior_root.add_child(seat_back)

	var headrest_mi := MeshInstance3D.new()
	var hr_cm := CapsuleMesh.new()
	hr_cm.radius = 0.085
	hr_cm.height = 0.34
	hr_cm.radial_segments = 16
	headrest_mi.mesh = hr_cm
	headrest_mi.position = Vector3(0.0, 1.18, -0.30)
	headrest_mi.rotation_degrees = Vector3(0.0, 0.0, 90.0)
	headrest_mi.material_override = dark_mat
	interior_root.add_child(headrest_mi)

	for bolster_s in [-1.0, 1.0]:
		var bol := MeshInstance3D.new()
		var bol_cm := CapsuleMesh.new()
		bol_cm.radius = 0.055
		bol_cm.height = 0.42
		bol_cm.radial_segments = 14
		bol.mesh = bol_cm
		bol.position = Vector3(float(bolster_s) * 0.24, 0.92, -0.24)
		bol.rotation_degrees = Vector3(-10.0, 0.0, 0.0)
		bol.material_override = dark_mat
		interior_root.add_child(bol)

	# 4. Sculpted seated Rebel Green-Squadron A-Wing pilot
	var pilot_root := Node3D.new()
	pilot_root.name = "AWingPilotGroup"
	interior_root.add_child(pilot_root)

	var suit_mat := StandardMaterial3D.new()
	suit_mat.albedo_color = Color(0.18, 0.28, 0.20)
	suit_mat.metallic = 0.10
	suit_mat.roughness = 0.68

	var chest_mat := StandardMaterial3D.new()
	chest_mat.albedo_color = Color(0.76, 0.77, 0.74)
	chest_mat.metallic = 0.25
	chest_mat.roughness = 0.42

	var helmet_mat := StandardMaterial3D.new()
	helmet_mat.albedo_color = Color(0.86, 0.85, 0.82)
	helmet_mat.metallic = 0.24
	helmet_mat.roughness = 0.24
	helmet_mat.clearcoat_enabled = true
	helmet_mat.clearcoat = 0.68
	helmet_mat.clearcoat_roughness = 0.14

	var stripe_mat := StandardMaterial3D.new()
	stripe_mat.albedo_color = Color(0.58, 0.14, 0.14)
	stripe_mat.metallic = 0.18
	stripe_mat.roughness = 0.30

	var visor_mat := StandardMaterial3D.new()
	visor_mat.albedo_color = Color(0.04, 0.06, 0.10)
	visor_mat.metallic = 0.45
	visor_mat.roughness = 0.06
	visor_mat.clearcoat_enabled = true
	visor_mat.clearcoat = 0.90
	visor_mat.clearcoat_roughness = 0.04

	var torso := MeshInstance3D.new()
	var tr_cm := CapsuleMesh.new()
	tr_cm.radius = 0.19
	tr_cm.height = 0.44
	tr_cm.radial_segments = 24
	torso.mesh = tr_cm
	torso.position = Vector3(0.0, 0.78, -0.06)
	torso.scale = Vector3(1.18, 1.0, 0.82)
	torso.material_override = suit_mat
	pilot_root.add_child(torso)

	for sh_s in [-1.0, 1.0]:
		var sh_mi := MeshInstance3D.new()
		var sh_sm := SphereMesh.new()
		sh_sm.radius = 0.115
		sh_sm.height = 0.22
		sh_sm.radial_segments = 20
		sh_sm.rings = 10
		sh_mi.mesh = sh_sm
		sh_mi.position = Vector3(float(sh_s) * 0.21, 0.89, -0.05)
		sh_mi.material_override = suit_mat
		pilot_root.add_child(sh_mi)

		var strap := MeshInstance3D.new()
		var str_bm := BoxMesh.new()
		str_bm.size = Vector3(0.045, 0.30, 0.03)
		strap.mesh = str_bm
		strap.position = Vector3(float(sh_s) * 0.095, 0.83, 0.075)
		strap.rotation_degrees = Vector3(-12.0, 0.0, float(sh_s) * -8.0)
		strap.material_override = dark_mat
		pilot_root.add_child(strap)

	var chest_box := MeshInstance3D.new()
	var cb_bm := BoxMesh.new()
	cb_bm.size = Vector3(0.16, 0.14, 0.065)
	chest_box.mesh = cb_bm
	chest_box.position = Vector3(0.0, 0.82, 0.095)
	chest_box.material_override = chest_mat
	pilot_root.add_child(chest_box)

	var helmet_mi := MeshInstance3D.new()
	helmet_mi.name = "AWingPilotHelmet"
	var hl_sm := SphereMesh.new()
	hl_sm.radius = 0.162
	hl_sm.height = 0.332
	hl_sm.radial_segments = 28
	hl_sm.rings = 16
	helmet_mi.mesh = hl_sm
	helmet_mi.position = Vector3(0.0, 1.08, -0.02)
	helmet_mi.material_override = helmet_mat
	pilot_root.add_child(helmet_mi)

	# Crimson dorsal crest stripe
	var crest_mi := MeshInstance3D.new()
	var cr_sm := SphereMesh.new()
	cr_sm.radius = 0.165
	cr_sm.height = 0.336
	cr_sm.radial_segments = 24
	cr_sm.rings = 12
	crest_mi.mesh = cr_sm
	crest_mi.position = Vector3(0.0, 1.084, -0.025)
	crest_mi.scale = Vector3(0.24, 1.02, 0.98)
	crest_mi.material_override = stripe_mat
	pilot_root.add_child(crest_mi)

	# Side comms earcups
	for ear_s in [-1.0, 1.0]:
		var ear_mi := MeshInstance3D.new()
		var ear_cyl := CylinderMesh.new()
		ear_cyl.top_radius = 0.056
		ear_cyl.bottom_radius = 0.056
		ear_cyl.height = 0.048
		ear_cyl.radial_segments = 24
		ear_mi.mesh = ear_cyl
		ear_mi.position = Vector3(float(ear_s) * 0.155, 1.06, -0.03)
		ear_mi.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		ear_mi.material_override = chest_mat
		pilot_root.add_child(ear_mi)

	# Smoked glossy blast visor facing forward (+Z in hull space before model's rot_y=180)
	var visor_mi := MeshInstance3D.new()
	var vs_sm := SphereMesh.new()
	vs_sm.radius = 0.148
	vs_sm.height = 0.296
	vs_sm.radial_segments = 24
	vs_sm.rings = 12
	visor_mi.mesh = vs_sm
	visor_mi.position = Vector3(0.0, 1.085, 0.058)
	visor_mi.scale = Vector3(0.94, 0.56, 0.84)
	visor_mi.material_override = visor_mat
	pilot_root.add_child(visor_mi)

func clear_scene_cache() -> void:
	_scene_cache.clear()

func cache_preloaded_scene(path: String, packed: PackedScene) -> void:
	if path.is_empty() or packed == null:
		return
	_scene_cache[path] = packed

func cache_preloaded_texture(path: String, tex: Texture2D) -> void:
	if path.is_empty() or tex == null:
		return
	_pbr_tex_cache[path] = tex

func prewarm_procedural_step(step_idx: int) -> bool:
	if step_idx == 0:
		_get_brushed_metal_tex()
		return true
	elif step_idx == 1:
		_get_aztec_detail_tex()
		return true
	elif step_idx == 2:
		var cfx := get_node_or_null("/root/CinemaFX")
		if cfx != null and cfx.has_method("_get_cloud_volume_textures"):
			cfx.call("_get_cloud_volume_textures")
		return false
	return false

func get_preload_paths_for_jump(theater_id: String, faction: String = "alliance", target_scene: String = "res://scenes/starfighter_battle.tscn", mission_id: String = "") -> Array[String]:
	var raw: Array[String] = []
	var is_mission: bool = "flight_mission" in target_scene
	var eff_tid: String = theater_id
	var mission_d: Dictionary = {}
	if is_mission:
		var mid: String = mission_id if not mission_id.is_empty() else str(SquadronState.selected_mission_id)
		mission_d = get_mission(mid)
		if mid == "rs_jade_moon":
			eff_tid = "jade_moon"
		elif mid == "rs_balmorra":
			eff_tid = "balmorra"
		else:
			eff_tid = str(mission_d.get("theater_env", theater_id))
	var theater: Dictionary = get_theater(eff_tid)
	var tid: String = str(theater.get("id", eff_tid))
	var era: String = str(theater.get("era", SquadronState.selected_era))
	var fac: String = "empire" if faction == "empire" else "alliance"

	# 1. Player ship + cockpit GLB (+ P2 ship in splitscreen)
	var p1_sid: String = str(SquadronState.selected_ship_id)
	if not SHIPS.has(p1_sid):
		p1_sid = str(mission_d.get("ship", theater.get("ship", "xwing")))
	var p1_spec: Dictionary = get_ship(p1_sid)
	raw.append(str(p1_spec.get("glb", "")))
	raw.append(str(p1_spec.get("cockpit_glb", "")))
	if SquadronState.splitscreen_enabled:
		var p2_spec: Dictionary = get_ship(str(SquadronState.p2_ship_id))
		raw.append(str(p2_spec.get("glb", "")))
		raw.append(str(p2_spec.get("cockpit_glb", "")))

	# 2. Theater capital ships & fighter pools
	raw.append(str(theater.get("ally_cap", "")))
	raw.append(str(theater.get("enemy_cap", "")))
	for pool_k in ["ally_ships", "enemy_ships"]:
		var arr_v: Variant = theater.get(pool_k, [])
		if arr_v is Array:
			for sid_v in (arr_v as Array):
				var sp: Dictionary = get_ship(str(sid_v))
				raw.append(str(sp.get("glb", "")))
	if is_mission:
		var m_en: Variant = mission_d.get("enemy_ships", ["tie_fighter", "tie_interceptor"])
		if m_en is Array:
			for msid in (m_en as Array):
				raw.append(str(get_ship(str(msid)).get("glb", "")))

	# 3. Theater landmarks, environment structures & orbital fleets
	var theater_env_glbs: Dictionary = {
		"coruscant": [
			"res://assets/fotg/venator.glb", "res://assets/fotg/lucrehulk.glb",
			"res://assets/fotg/munificent.glb", "res://assets/og/recusant.glb",
			"res://assets/env/cis_missile_frigate_aaa.glb", "res://assets/env/dreadnaught_cruiser_aaa.glb",
			"res://assets/env/malevolence_aaa.glb", "res://assets/env/coruscant_senate_dome_aaa.glb",
			"res://assets/og/acclamator.glb",
		],
		"endor_executor": [
			"res://assets/env/death_star_ii_film.glb", "res://assets/fotg/death_star_ii.glb",
			"res://assets/fotg/isd.glb", "res://assets/fotg/mc40.glb",
			"res://assets/fotg/homeone.glb", "res://assets/fotg/executor.glb",
			"res://assets/fotg/nebulon-b.glb", "res://assets/fotg/cr90.glb",
		],
		"naboo": [
			"res://assets/env/lucrehulk_ep1_flyable.glb", "res://assets/fotg/lucrehulk.glb",
			"res://assets/fotg/vulture.glb", "res://assets/fotg/aat.glb",
			"res://assets/env/cis_shield_generator.glb",
		],
		"scarif": [
			"res://assets/env/scarif_citadel_podium.glb", "res://assets/env/scarif_citadel.glb",
			"res://assets/env/scarif_causeway_seg.glb", "res://assets/env/scarif_transit_bunker.glb",
			"res://assets/env/scarif_landing_pad.glb", "res://assets/env/scarif_coastal_spire.glb",
			"res://assets/env/scarif_shore_turret.glb", "res://assets/og/imp_gun_turret.glb",
			"res://assets/env/scarif_cargo_depot_aaa.glb", "res://assets/env/scarif_rebel_beachhead_aaa.glb",
			"res://assets/env/scarif_wrecked_shuttle_aaa.glb", "res://assets/env/scarif_coral_outcrop_aaa.glb",
			"res://assets/env/scarif_isd_severed_bridge_aaa.glb", "res://assets/env/scarif_isd_hull_gash_aaa.glb",
			"res://assets/env/scarif_isd_hull_slab_aaa.glb", "res://assets/env/scarif_isd_girder_wreck_aaa.glb",
			"res://assets/env/scarif_isd_gate_arc_aaa.glb", "res://assets/env/atsta_walker_aaa.glb",
			"res://assets/fotg/isd.glb",
			"res://assets/fotg/hammerhead.glb", "res://assets/env/mc75_profundity_aaa.glb", "res://assets/env/raider_corvette_aaa.glb",
			"res://assets/fotg/shield_gate.glb", "res://assets/fotg/u-wing.glb",
			"res://assets/fotg/x-wing.glb", "res://assets/fotg/tie_interceptor.glb",
			"res://assets/fotg/cr90.glb", "res://assets/fotg/gr75.glb",
			"res://assets/fotg/nebulon-b.glb",
		],
		"fondor": [
			"res://assets/env/fondor_drydock.glb", "res://assets/env/isd2_aaa.glb",
			"res://assets/env/mc80_liberty_aaa.glb", "res://assets/env/arquitens_aaa.glb",
			"res://assets/env/cr90_aaa.glb", "res://assets/env/xq6_platform_aaa.glb",
			"res://assets/og/golan1.glb", "res://assets/og/golan2.glb",
			"res://assets/og/golan3.glb", "res://assets/env/raider_corvette_aaa.glb",
			"res://assets/og/container_a.glb", "res://assets/og/container_i.glb",
		],
		"mandalore": [
			"res://assets/env/mandalore_sundari_dome.glb", "res://assets/env/desert_rocks.glb",
			"res://assets/env/mustafar_volcanic_crags.glb", "res://assets/env/jakku_wreck_ribs.glb",
			"res://assets/fotg/isd.glb", "res://assets/fotg/arquitens.glb",
			"res://assets/fotg/tie_bomber.glb",
		],
		"jakku": [
			"res://assets/fotg/isd.glb", "res://assets/env/jakku_wreck_ribs.glb",
			"res://assets/env/desert_rocks.glb", "res://assets/fotg/cr90.glb",
			"res://assets/fotg/nebulon-b.glb", "res://assets/env/jakku_crashed_isd.glb",
			"res://assets/fotg/atat.glb",
		],
		"tatooine": [
			"res://assets/env/vaporator.glb", "res://assets/env/mos_eisley_kitbash_aaa.glb",
			"res://assets/env/tatooine_kitbash.glb", "res://assets/env/desert_rocks.glb",
			"res://assets/fotg/atat_hoth_rigged.glb", "res://assets/fotg/atst_rigged.glb",
			"res://assets/env/arquitens_aaa.glb", "res://assets/env/isd2_aaa.glb",
		],
		"death_star": [
			"res://assets/og/ds_trench01.glb", "res://assets/fotg/isd.glb",
			"res://assets/og/turret_8.glb",
		],
		"geonosis": [
			"res://assets/fotg/hailfire_rigged.glb", "res://assets/fotg/homing_spider_rigged.glb",
			"res://assets/fotg/dwarf_spider_rigged.glb", "res://assets/env/geonosis_hardcell.glb",
			"res://assets/env/geonosis_rock_arch.glb", "res://assets/env/geonosis_hive_spire.glb",
			"res://assets/env/geonosis_pipeline_junction.glb", "res://assets/env/geonosis_rock_outcrop.glb",
			"res://assets/env/geonosis_petranaki_arena_aaa.glb", "res://assets/env/atrt_walker_aaa.glb",
			"res://assets/env/barc_speeder_aaa.glb", "res://assets/env/isp_swamp_speeder_aaa.glb",
			"res://assets/env/spha_t.glb", "res://assets/fotg/spha_t.glb", "res://assets/env/at_ap_walker_aaa.glb",
			"res://assets/og/acclamator.glb", "res://assets/fotg/core_ship.glb",
			"res://assets/fotg/laat.glb", "res://assets/fotg/atte.glb",
		],
		"geonosis_rings": [
			"res://assets/env/cis_missile_frigate_aaa.glb", "res://assets/fotg/lucrehulk.glb",
			"res://assets/fotg/munificent.glb", "res://assets/og/asteroid_mega.glb",
			"res://assets/og/asteroid_large.glb", "res://assets/og/asteroid_medium.glb",
			"res://assets/og/asteroid_small.glb",
		],
		"hoth": [
			"res://assets/fotg/atat_hoth_rigged.glb", "res://assets/fotg/atst.glb",
			"res://assets/fotg/snowspeeder.glb", "res://assets/fotg/gr75.glb",
			"res://assets/fotg/executor.glb", "res://assets/fotg/isd.glb",
			"res://assets/env/hoth_dss02_generator.glb", "res://assets/env/hoth_v150_ion_cannon.glb",
			"res://assets/env/hoth_echo_base_hangar.glb", "res://assets/env/hoth_trench_module.glb",
			"res://assets/env/hoth_ptower_14fd.glb", "res://assets/env/hoth_df9_turret.glb",
			"res://assets/env/hoth_glacial_arch.glb", "res://assets/env/hoth_ice_crags.glb",
			"res://assets/env/alpine_glarus.glb",
		],
		"hoth_asteroids": [
			"res://assets/fotg/isd.glb", "res://assets/og/asteroid_mega.glb",
			"res://assets/og/asteroid_large.glb", "res://assets/og/asteroid_medium.glb",
			"res://assets/og/asteroid_small.glb",
		],
		"bespin_day": [
			"res://assets/env/bespin_saucer_hull_aaa.glb", "res://assets/env/bespin_admin_palace_aaa.glb",
			"res://assets/env/bespin_tower_a_aaa.glb", "res://assets/env/bespin_tower_b_aaa.glb",
			"res://assets/env/bespin_tower_c_aaa.glb", "res://assets/env/bespin_tower_d_aaa.glb",
			"res://assets/env/tibanna_gas_mine.glb", "res://assets/env/arquitens_aaa.glb",
			"res://assets/fotg/cloud_car.glb",
		],
		"bespin_sunset": [
			"res://assets/env/bespin_saucer_hull_aaa.glb", "res://assets/env/bespin_admin_palace_aaa.glb",
			"res://assets/env/bespin_plaza_gardens_aaa.glb", "res://assets/env/bespin_tower_a_aaa.glb",
			"res://assets/env/bespin_tower_b_aaa.glb", "res://assets/env/bespin_tower_c_aaa.glb",
			"res://assets/env/bespin_tower_d_aaa.glb", "res://assets/env/bespin_civic_dome_aaa.glb",
			"res://assets/env/bespin_twin_pavilion_aaa.glb", "res://assets/env/bespin_midrise_block_aaa.glb",
			"res://assets/env/bespin_platform327_aaa.glb", "res://assets/env/bespin_skybridge_aaa.glb",
			"res://assets/env/bespin_docking_bay_aaa.glb", "res://assets/env/bespin_tibanna_spire_aaa.glb",
			"res://assets/env/bespin_promenade_arch_aaa.glb", "res://assets/env/arquitens_aaa.glb",
			"res://assets/fotg/cloud_car.glb",
		],
		"kamino": [
			"res://assets/env/kamino_tipoca_city_aaa.glb", "res://assets/og/recusant.glb",
			"res://assets/env/cis_missile_frigate_aaa.glb", "res://assets/fotg/venator.glb",
			"res://assets/fotg/vulture.glb",
		],
		"umbara": [
			"res://assets/env/cis_missile_frigate_aaa.glb", "res://assets/fotg/lucrehulk.glb",
			"res://assets/fotg/venator.glb", "res://assets/fotg/vulture.glb",
			"res://assets/env/atrt_walker_aaa.glb", "res://assets/env/barc_speeder_aaa.glb",
			"res://assets/env/isp_swamp_speeder_aaa.glb",
		],
		"lucrehulk_dock": [
			"res://assets/env/lucrehulk_docking_spire.glb", "res://assets/fotg/lucrehulk.glb",
			"res://assets/env/dreadnaught_cruiser_aaa.glb", "res://assets/env/cis_missile_frigate_aaa.glb",
			"res://assets/fotg/venator.glb", "res://assets/og/acclamator.glb",
			"res://assets/fotg/munificent.glb",
		],
		"mustafar": [
			"res://assets/env/mustafar_volcanic_crags.glb", "res://assets/env/mustafar_mining_complex.glb",
			"res://assets/env/dreadnaught_cruiser_aaa.glb", "res://assets/fotg/munificent.glb",
			"res://assets/fotg/lucrehulk.glb",
		],
		"star_forge": [
			"res://assets/og/starforge.glb", "res://assets/og/sith_battlecruiser.glb",
			"res://assets/og/sith_destroyer.glb", "res://assets/og/centurion.glb",
			"res://assets/og/ebon_hawk.glb",
		],
		"vong_coruscant": [
			"res://assets/og/vong_worldship.glb", "res://assets/og/vong_dreadnought.glb",
			"res://assets/og/vong_miid_roik.glb", "res://assets/og/vong_matalok.glb",
			"res://assets/og/vong_heavy_frigate.glb", "res://assets/og/vong_station.glb",
			"res://assets/env/mc80_liberty_aaa.glb", "res://assets/env/cr90_aaa.glb",
			"res://assets/env/coruscant_senate_dome_aaa.glb",
		],
		"starkiller_base": [
			"res://assets/env/starkiller_oscillator.glb", "res://assets/env/atm6_walker_aaa.glb",
			"res://assets/env/alpine_glarus.glb", "res://assets/env/snow_pine.glb",
			"res://assets/env/mustafar_volcanic_crags.glb", "res://assets/og/finalizer.glb",
			"res://assets/env/arquitens_aaa.glb",
		],
		"supremacy_dqar": [
			"res://assets/og/supremacy.glb", "res://assets/og/finalizer.glb",
			"res://assets/env/cr90_aaa.glb",
		],
		"exegol": [
			"res://assets/fotg/isd.glb", "res://assets/og/finalizer.glb",
			"res://assets/env/xyston_axial_cannon.glb", "res://assets/env/cr90_aaa.glb",
		],
		"atollon": [
			"res://assets/fotg/interdictor.glb", "res://assets/env/isd2_aaa.glb",
			"res://assets/env/arquitens_aaa.glb", "res://assets/env/cr90_aaa.glb",
			"res://assets/env/xq6_platform_aaa.glb", "res://assets/fotg/mc40.glb",
		],
		"mon_cala": [
			"res://assets/env/world_devastator.glb",
			"res://assets/fotg/v_wing_airspeeder.glb",
			"res://assets/fotg/tie_droid.glb",
			"res://assets/env/tipoca_city.glb",
			"res://assets/env/scarif_coastal_spire.glb",
			"res://assets/og/imp_shield_gen.glb",
			"res://assets/fotg/homeone.glb",
			"res://assets/fotg/isd.glb",
		],
		"narkina_5": [
			"res://assets/env/narkina5_prison_aaa.glb",
			"res://assets/env/narkina5_quarry_cliffs_aaa.glb",
			"res://assets/fotg/u-wing.glb",
			"res://assets/fotg/gr75.glb",
			"res://assets/fotg/arquitens.glb",
		],
		"sinta_glacier": [
			"res://assets/env/sinta_glacier_colony_aaa.glb",
			"res://assets/env/sinta_ice_shard_aaa.glb",
			"res://assets/og/finalizer.glb",
		],
		"cato_neimoidia": [
			"res://assets/env/cato_rock_arch_aaa.glb",
			"res://assets/env/cato_bridge_city_aaa.glb",
			"res://assets/env/cato_karst_pillar_aaa.glb",
			"res://assets/env/cato_bridge_tower_aaa.glb",
			"res://assets/env/cato_hyperspace_ring_aaa.glb",
			"res://assets/fotg/venator.glb",
			"res://assets/og/acclamator.glb",
			"res://assets/env/arquitens_aaa.glb",
		],
		"eadu": [
			"res://assets/env/eadu_kyber_facility_aaa.glb",
			"res://assets/env/eadu_flight_platform_aaa.glb",
			"res://assets/env/eadu_basalt_spire_aaa.glb",
			"res://assets/env/atsta_walker_aaa.glb",
			"res://assets/env/arquitens_aaa.glb",
			"res://assets/env/isd2_aaa.glb",
		],
		"lothal": [
			"res://assets/env/lothal_hero_needle_aaa.glb",
			"res://assets/env/lothal_governor_saucer_aaa.glb",
			"res://assets/env/lothal_spire_mushroom_aaa.glb",
			"res://assets/env/lothal_spire_disc_aaa.glb",
			"res://assets/env/lothal_spire_obelisk_aaa.glb",
			"res://assets/env/lothal_dome_quarter_aaa.glb",
			"res://assets/env/lothal_cylinder_block_aaa.glb",
			"res://assets/env/lothal_waterfront_pier_aaa.glb",
			"res://assets/env/lothal_ceremonial_plaza_aaa.glb",
			"res://assets/env/lothal_skywalk_bridge_aaa.glb",
			"res://assets/env/lothal_imperial_dome_aaa.glb",
			"res://assets/env/lothal_highway_segment_aaa.glb",
			"res://assets/env/lothal_comms_tower_aaa.glb",
			"res://assets/env/lothal_rock_mesa_aaa.glb",
			"res://assets/env/lothal_sea_skiff_aaa.glb",
			"res://assets/env/lothal_wheat_tuft_aaa.glb",
			"res://assets/env/lothal_cypress_grove_aaa.glb",
			"res://assets/env/lothal_farmstead_aaa.glb",
			"res://assets/env/atsta_walker_aaa.glb",
			"res://assets/env/isd2_aaa.glb",
			"res://assets/env/arquitens_aaa.glb",
			"res://assets/env/dreadnaught_cruiser_aaa.glb",
			"res://assets/env/xq6_platform_aaa.glb",
			"res://assets/env/cr90_aaa.glb",
		],
		"dathomir": [
			"res://assets/env/peridea_chimaera_kintsugi_aaa.glb",
			"res://assets/env/peridea_eye_of_sion_aaa.glb",
			"res://assets/env/mc80_liberty_aaa.glb",
			"res://assets/env/isd2_aaa.glb",
			"res://assets/env/arquitens_aaa.glb",
			"res://assets/env/dreadnaught_cruiser_aaa.glb",
			"res://assets/env/cr90_aaa.glb",
			"res://assets/og/nebulon_b.glb",
		],
	}
	var env_list: Variant = theater_env_glbs.get(tid, [])
	if env_list is Array:
		for ep in (env_list as Array):
			raw.append(str(ep))

	# 4. HyperspaceArrival reinforcement capital ships
	if fac == "empire":
		if era == "clone_wars":
			raw.append("res://assets/fotg/munificent.glb")
			raw.append("res://assets/fotg/arquitens.glb")
		else:
			raw.append("res://assets/fotg/isd.glb")
			raw.append("res://assets/fotg/arquitens.glb")
	elif tid == "scarif":
		raw.append("res://assets/fotg/cr90.glb")
		raw.append("res://assets/fotg/gr75.glb")
		raw.append("res://assets/fotg/nebulon-b.glb")
	elif tid == "endor_executor":
		raw.append("res://assets/fotg/mc40.glb")
		raw.append("res://assets/fotg/nebulon-b.glb")
		raw.append("res://assets/fotg/cr90.glb")
	elif tid == "coruscant":
		raw.append("res://assets/fotg/venator.glb")
		raw.append("res://assets/og/acclamator.glb")
	else:
		raw.append("res://assets/fotg/cr90.glb")
		raw.append("res://assets/fotg/nebulon-b.glb")

	# 4b. Shared capital-ship hardpoint turret GLBs used by SquadronCapital
	raw.append("res://assets/og/turret_2.glb")
	raw.append("res://assets/og/turret_4.glb")
	raw.append("res://assets/og/turret_8.glb")

	# 5. Skybox, planet globe, moon, cloud & PBR textures via CinemaFX
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.has_method("get_theater_preload_textures"):
		var t_texs: Array = cfx.call("get_theater_preload_textures", eff_tid) as Array
		for tp in t_texs:
			raw.append(str(tp))

	var out: Array[String] = []
	var seen: Dictionary = {}
	for path_s in raw:
		if path_s.is_empty() or seen.has(path_s):
			continue
		if _scene_cache.has(path_s) or _pbr_tex_cache.has(path_s):
			continue
		if ResourceLoader.exists(path_s):
			seen[path_s] = true
			out.append(path_s)
	return out

func _load_pbr_tex(path: String) -> Texture2D:
	if _pbr_tex_cache.has(path):
		return _pbr_tex_cache[path] as Texture2D
	if ResourceLoader.exists(path):
		var res = ResourceLoader.load(path)
		if res is Texture2D:
			_pbr_tex_cache[path] = res
			return res as Texture2D
	var abs_p := ProjectSettings.globalize_path(path)
	if FileAccess.file_exists(abs_p):
		var img := Image.new()
		if img.load(abs_p) == OK and not img.is_empty():
			img.generate_mipmaps()
			var it := ImageTexture.create_from_image(img)
			_pbr_tex_cache[path] = it
			return it
	return null

func _derive_normal_from_albedo(tex: Texture2D, strength: float = 2.5) -> Texture2D:
	if tex == null or SquadronState.is_mobile_mode():
		return null
	var key := tex.get_rid()
	if _derived_norm_cache.has(key):
		return _derived_norm_cache[key] as Texture2D
	var img := tex.get_image()
	if img == null or img.is_empty():
		return null
	var work := img.duplicate() as Image
	if work.is_compressed():
		if SquadronState.is_mobile_platform():
			return null
		if work.decompress() != OK:
			return null
	work.convert(Image.FORMAT_RGB8)
	var w := work.get_width()
	var h := work.get_height()
	if w > 512 or h > 512:
		var sc := 512.0 / float(maxi(w, h))
		w = maxi(8, int(roundf(float(w) * sc)))
		h = maxi(8, int(roundf(float(h) * sc)))
		work.resize(w, h, Image.INTERPOLATE_BILINEAR)
	var src := work.get_data()
	var n := w * h
	var luma := PackedFloat32Array()
	luma.resize(n)
	for i in range(n):
		var k := i * 3
		luma[i] = (float(src[k]) * 0.299 + float(src[k + 1]) * 0.587 + float(src[k + 2]) * 0.114) / 255.0
	# 3x3 Gaussian pre-filter rejects JPEG mosquito noise & grain so derived normals never look like crumpled tin-foil
	var smooth_l := PackedFloat32Array()
	smooth_l.resize(n)
	for y in range(h):
		var ym := (y - 1 + h) % h
		var yp := (y + 1) % h
		var r0 := ym * w
		var r1 := y * w
		var r2 := yp * w
		for x in range(w):
			var xm := (x - 1 + w) % w
			var xp := (x + 1) % w
			smooth_l[r1 + x] = (
				luma[r0 + xm] + 2.0 * luma[r0 + x] + luma[r0 + xp]
				+ 2.0 * luma[r1 + xm] + 4.0 * luma[r1 + x] + 2.0 * luma[r1 + xp]
				+ luma[r2 + xm] + 2.0 * luma[r2 + x] + luma[r2 + xp]
			) * 0.0625
	var out := PackedByteArray()
	out.resize(n * 3)
	for y in range(h):
		var ym := (y - 1 + h) % h
		var yp := (y + 1) % h
		var r0 := ym * w
		var r1 := y * w
		var r2 := yp * w
		for x in range(w):
			var xm := (x - 1 + w) % w
			var xp := (x + 1) % w
			var gx := (smooth_l[r0 + xp] + 2.0 * smooth_l[r1 + xp] + smooth_l[r2 + xp]) - (smooth_l[r0 + xm] + 2.0 * smooth_l[r1 + xm] + smooth_l[r2 + xm])
			var gy := (smooth_l[r2 + xm] + 2.0 * smooth_l[r2 + x] + smooth_l[r2 + xp]) - (smooth_l[r0 + xm] + 2.0 * smooth_l[r0 + x] + smooth_l[r0 + xp])
			var gmag := sqrt(gx * gx + gy * gy)
			var g_gate := clampf((gmag - 0.018) / 0.065, 0.0, 1.0)
			var nx := -gx * strength * g_gate
			var ny := gy * strength * g_gate
			var nz := 1.0
			var inv_l := 1.0 / sqrt(nx * nx + ny * ny + nz * nz)
			var idx := (r1 + x) * 3
			out[idx] = int(roundf(clampf((nx * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
			out[idx + 1] = int(roundf(clampf((ny * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
			out[idx + 2] = int(roundf(clampf((nz * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
	var nimg := Image.create_from_data(w, h, false, Image.FORMAT_RGB8, out)
	nimg.generate_mipmaps()
	var ntex := ImageTexture.create_from_image(nimg)
	_derived_norm_cache[key] = ntex
	return ntex

func _is_micro_detail_allowed() -> bool:
	if SquadronState.is_mobile_mode():
		return SquadronState.mobile_gfx_quality != "performance"
	return true

func _load_micro_detail_tex(path: String) -> Texture2D:
	if _hull_micro_detail_cache.has(path):
		return _hull_micro_detail_cache[path] as Texture2D
	if _pbr_tex_cache.has(path):
		var cached_t: Texture2D = _pbr_tex_cache[path] as Texture2D
		_hull_micro_detail_cache[path] = cached_t
		return cached_t
	if ResourceLoader.exists(path):
		var res: Variant = ResourceLoader.load(path)
		if res is Texture2D:
			var tex: Texture2D = res as Texture2D
			_hull_micro_detail_cache[path] = tex
			_pbr_tex_cache[path] = tex
			return tex
	return null

func _get_hull_micro_detail_pair(is_capital: bool) -> Dictionary:
	var nrm_p: String = HULL_MICRO_CAP_NRM if is_capital else HULL_MICRO_FIGHTER_NRM
	var alb_p: String = HULL_MICRO_CAP_ALB if is_capital else HULL_MICRO_FIGHTER_ALB
	return {
		"nrm": _load_micro_detail_tex(nrm_p),
		"alb": _load_micro_detail_tex(alb_p),
	}

func _bind_micro_detail_to_shader(sh_mat: ShaderMaterial, is_capital: bool, det_scale: float, nrm_str: float, alb_str: float) -> void:
	if sh_mat == null:
		return
	if not _is_micro_detail_allowed() or (nrm_str <= 0.001 and alb_str <= 0.001):
		sh_mat.set_shader_parameter("micro_det_nrm_str", 0.0)
		sh_mat.set_shader_parameter("micro_det_alb_str", 0.0)
		return
	var pair: Dictionary = _get_hull_micro_detail_pair(is_capital)
	var d_nrm: Texture2D = pair.get("nrm", null) as Texture2D
	var d_alb: Texture2D = pair.get("alb", null) as Texture2D
	if d_nrm == null and d_alb == null:
		sh_mat.set_shader_parameter("micro_det_nrm_str", 0.0)
		sh_mat.set_shader_parameter("micro_det_alb_str", 0.0)
		return
	if d_nrm != null:
		sh_mat.set_shader_parameter("micro_det_nrm_tex", d_nrm)
	if d_alb != null:
		sh_mat.set_shader_parameter("micro_det_alb_tex", d_alb)
	sh_mat.set_shader_parameter("micro_det_scale", det_scale)
	sh_mat.set_shader_parameter("micro_det_nrm_str", nrm_str if d_nrm != null else 0.0)
	sh_mat.set_shader_parameter("micro_det_alb_str", alb_str if d_alb != null else 0.0)

func _is_capital_scale_asset(plow: String, extent: float = 0.0) -> bool:
	if extent >= 80.0 or _is_capital_hull_glb(plow):
		return true
	return (
		("fondor_drydock" in plow) or ("mc80_" in plow) or ("mc75_" in plow) or ("mc95_" in plow)
		or ("supremacy" in plow) or ("interdictor" in plow) or ("providence" in plow)
		or ("lucrehulk" in plow) or ("shield-gate" in plow) or ("death_star" in plow)
		or ("world_devastator" in plow) or ("ds_trench" in plow) or ("ds_turbolaser" in plow)
		or ("ds_exhaust" in plow) or ("ds_catwalk" in plow) or ("scarif_isd" in plow)
		or ("cloud_city" in plow) or ("starkiller" in plow) or ("acclamator" in plow)
		or ("executor" in plow) or ("dreadnaught" in plow) or ("nebulon" in plow)
		or ("raider_corvette" in plow) or ("ds_globe" in plow)
	)

func _apply_hull_micro_detail_std(sm: StandardMaterial3D, raw_max_d: float = 1.0, is_capital: bool = false, use_uv1_direct: bool = false) -> void:
	# Only apply tiled triplanar micro-rivet detail to capital/architectural hulls.
	# Authored starfighters already carry dedicated PBR normal/ORM maps; triplanar rivets on small craft create salt-and-pepper fireflies.
	if sm == null or not is_capital or not _is_micro_detail_allowed():
		return
	if sm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
		return
	if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
		return
	if sm.has_meta("r7_a7_ceramic") or sm.has_meta("hull_micro_det_applied"):
		return
	var mlow: String = sm.resource_name.to_lower()
	if (
		("glass" in mlow) or ("canopy" in mlow) or ("window" in mlow) or ("hud" in mlow)
		or ("glow" in mlow) or ("engine" in mlow) or ("laser" in mlow) or ("plasma" in mlow)
		or ("light" in mlow) or ("lens" in mlow) or ("lamp" in mlow) or ("beacon" in mlow)
		or ("holo" in mlow) or ("shield" in mlow) or ("astromech" in mlow) or ("r2_dome" in mlow)
		or ("chrome" in mlow) or ("mirror" in mlow) or ("leather" in mlow) or ("rubber" in mlow)
		or ("leaf" in mlow) or ("palm" in mlow) or ("foliage" in mlow) or ("water" in mlow)
	):
		return
	if sm.emission_enabled and sm.emission_texture == null and sm.emission_energy_multiplier > 0.35:
		return
	var pair: Dictionary = _get_hull_micro_detail_pair(is_capital)
	var d_alb: Texture2D = pair.get("alb", null) as Texture2D
	var d_nrm: Texture2D = pair.get("nrm", null) as Texture2D
	if d_alb == null and d_nrm == null:
		return
	sm.detail_enabled = true
	sm.detail_blend_mode = BaseMaterial3D.BLEND_MODE_MUL
	sm.detail_mask = null
	if use_uv1_direct:
		sm.detail_uv_layer = BaseMaterial3D.DETAIL_UV_1
	else:
		sm.detail_uv_layer = BaseMaterial3D.DETAIL_UV_2
		sm.uv2_triplanar = true
		sm.uv2_world_triplanar = false
		sm.uv2_triplanar_sharpness = 4.0
		var tile_s: float = (28.0 if is_capital else 6.2) / maxf(0.05, raw_max_d)
		sm.uv2_scale = Vector3(tile_s, tile_s, tile_s)
	if d_alb != null:
		sm.detail_albedo = d_alb
	if d_nrm != null:
		sm.detail_normal = d_nrm
	sm.set_meta("hull_micro_det_applied", true)

func _apply_micro_detail(sm: StandardMaterial3D, is_env: bool = false, is_capital: bool = false) -> void:
	if sm == null or not _is_micro_detail_allowed():
		return
	if is_env:
		var prefix := "res://assets/textures/micro_terrain"
		var d_alb := _load_pbr_tex(prefix + "_albedo.jpg")
		var d_nrm := _load_pbr_tex(prefix + "_normal.jpg")
		if d_alb == null and d_nrm == null:
			return
		sm.detail_enabled = true
		sm.detail_blend_mode = BaseMaterial3D.BLEND_MODE_MUL
		sm.detail_uv_layer = BaseMaterial3D.DETAIL_UV_1
		sm.detail_mask = null
		if d_alb != null:
			sm.detail_albedo = d_alb
		if d_nrm != null:
			sm.detail_normal = d_nrm
		return
	_apply_hull_micro_detail_std(sm, 1.0, is_capital, true)

func make_triplanar_pbr(prefix: String, tint: Color, tri_scale: float, world_space: bool, metallic_val: float, rough_val: float, norm_scale: float, em_col: Color = Color.BLACK, em_energy: float = 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = tint
	m.metallic = metallic_val
	m.roughness = rough_val
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	m.uv1_triplanar = true
	m.uv1_world_triplanar = world_space
	m.uv1_triplanar_sharpness = 4.0
	m.uv1_scale = Vector3(tri_scale, tri_scale, tri_scale)
	var alb := _load_pbr_tex(prefix + "_albedo.jpg")
	var nrm := _load_pbr_tex(prefix + "_normal.jpg")
	var rgh := _load_pbr_tex(prefix + "_roughness.jpg")
	if alb != null:
		m.albedo_texture = alb
	if nrm != null:
		m.normal_enabled = true
		m.normal_texture = nrm
		m.normal_scale = norm_scale
	if rgh != null:
		m.roughness_texture = rgh
	if em_energy > 0.0:
		var emi := _load_pbr_tex(prefix + "_emissive.jpg")
		if emi != null:
			m.emission_enabled = true
			m.emission_texture = emi
			m.emission = em_col
			m.emission_energy_multiplier = em_energy
			m.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
	return m

func _tune_cockpit_mats(node: Node, accent: Color = Color(0.32, 0.88, 1.0), glb_path: String = "", ck_style: int = 1, synced_mats: Array[ShaderMaterial] = [], glass_mats: Array[ShaderMaterial] = [], eye_pos: Vector3 = Vector3.ZERO) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var nlow: String = mi.name.to_lower()
		var plow: String = glb_path.to_lower()
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					var mlow: String = sm.resource_name.to_lower()
					var is_canopy_glass: bool = ("glass" in mlow) or ("canopy" in mlow) or ("window" in mlow) or ("glass" in nlow) or ("canopy" in nlow)
					var is_hud: bool = ("hud" in mlow) or ("hud" in nlow)
					var is_fx_or_droid: bool = (sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED) or ("glow" in mlow) or ("astromech" in mlow) or ("r2d2_eye" in mlow) or ("r2_dome" in mlow)
					if is_canopy_glass and not is_hud:
						var gmat := ShaderMaterial.new()
						gmat.shader = _get_shader_cockpit_interior_glass()
						gmat.resource_name = sm.resource_name
						gmat.render_priority = 2
						gmat.set_shader_parameter("cockpit_style", ck_style)
						gmat.set_shader_parameter("ck_dash_col", accent)
						gmat.set_shader_parameter("ck_eye_local", eye_pos)
						gmat.set_shader_parameter("ck_fwd_z", -1.0)
						mi.set_surface_override_material(s, gmat)
						synced_mats.append(gmat)
						glass_mats.append(gmat)
					elif is_hud:
						# Opaque instrument displays (e.g. A-wing_cockpit-HUD, Y-wing_cockpit-HUD) have no backing mesh:
						# keep them solid opaque backlit tactical glass so they never punch see-through holes in the console.
						var dup := sm.duplicate() as StandardMaterial3D
						dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup.cull_mode = BaseMaterial3D.CULL_DISABLED
						dup.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
						dup.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY
						if (("a-wing" in mlow) or ("awing" in mlow)) and not ("n1.glb" in plow):
							var mfd_tex := _get_awing_mfd_tex()
							dup.albedo_texture = mfd_tex
							dup.albedo_color = Color(0.85, 0.95, 1.0, 1.0)
							dup.emission_enabled = true
							dup.emission_texture = mfd_tex
							dup.emission = Color.WHITE
							dup.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
							dup.emission_energy_multiplier = 1.15
						else:
							dup.albedo_texture = null
							dup.albedo_color = Color(0.03, 0.07, 0.11, 1.0)
							dup.emission_enabled = true
							dup.emission_texture = null
							dup.emission = accent.lerp(Color(0.06, 0.22, 0.30), 0.52)
							dup.emission_energy_multiplier = 0.48
						dup.roughness = 0.14
						dup.metallic = 0.12
						dup.clearcoat_enabled = true
						dup.clearcoat = 0.90
						dup.clearcoat_roughness = 0.05
						dup.normal_enabled = false
						dup.detail_enabled = false
						mi.set_surface_override_material(s, dup)
					elif is_fx_or_droid:
						var dup_fx := sm.duplicate() as StandardMaterial3D
						dup_fx.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_fx.cull_mode = BaseMaterial3D.CULL_DISABLED
						mi.set_surface_override_material(s, dup_fx)
					elif ("cockpits/laat.glb" in plow) or ("cockpits/delta7.glb" in plow) or ("cockpits/firespray.glb" in plow) or ("cockpits/uwing.glb" in plow) or ("cockpits/arc170.glb" in plow) or ("cockpits/n1.glb" in plow) or ("cockpits/snowspeeder.glb" in plow) or ("cockpits/cloud_car.glb" in plow) or ("cockpits/ghost.glb" in plow) or ("cockpits/ewing.glb" in plow) or ("cockpits/lambda.glb" in plow) or ("cockpits/v19.glb" in plow) or ("cockpits/vwing.glb" in plow) or ("cockpits/bwing.glb" in plow) or ("cockpits/gauntlet.glb" in plow) or ("cockpits/z95.glb" in plow) or ("cockpits/razor_crest.glb" in plow) or ("cockpits/cis_droid.glb" in plow) or ("cockpits/vong_organic.glb" in plow) or ("cockpits/tie_ln.glb" in plow) or ("cockpits/sith_empire.glb" in plow) or ("cockpits/umbaran.glb" in plow):
						# Preserve authored 2K Blender PBR materials & enhance physically distinct metal vs molded-plastic specular response
						var dup_aaa := sm.duplicate() as StandardMaterial3D
						dup_aaa.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_aaa.cull_mode = BaseMaterial3D.CULL_DISABLED
						_enhance_aaa_cockpit_pbr_mat(dup_aaa, mlow)
						mi.set_surface_override_material(s, dup_aaa)
					else:
						var is_awing_body: bool = (("a-wing" in mlow) or ("awing" in mlow)) and not ("n1.glb" in plow)
						var is_eta2_body: bool = ("eta2_" in plow)
						var is_xwing_ck: bool = ("starfighter.glb" in plow) or ("x_wing_cockpit" in mlow)
						var ck_prof: String = "anodized" if (ck_style == 2 or is_eta2_body) else ("alloy" if ("n1.glb" in plow or "delta7" in plow) else "weathered")
						var tint_c: Color = Color(1.12, 1.15, 1.22, 1.0) if is_awing_body else (Color(sm.albedo_color.r * 0.50, sm.albedo_color.g * 0.53, sm.albedo_color.b * 0.58, sm.albedo_color.a) if is_eta2_body else (Color(sm.albedo_color.r * 0.44, sm.albedo_color.g * 0.45, sm.albedo_color.b * 0.48, sm.albedo_color.a) if is_xwing_ck else sm.albedo_color))
						var ck_mat := _make_starship_metal_mat(sm, 1.6, ck_prof, true, tint_c, is_awing_body, ck_style, accent, false, 0.0, 3.6)
						if is_awing_body:
							if sm.roughness_texture == null:
								ck_mat.set_shader_parameter("base_roughness", 0.74)
							if sm.metallic_texture == null:
								ck_mat.set_shader_parameter("base_metallic", 0.48)
						elif is_xwing_ck:
							# EA Squadrons dark battle-worn X-Wing cockpit interior (kills bright cream/white plastic wash & yellow MFD bloom!)
							ck_mat.set_shader_parameter("base_roughness", 0.76)
							ck_mat.set_shader_parameter("base_metallic", 0.30)
						elif is_eta2_body:
							if sm.roughness_texture == null:
								ck_mat.set_shader_parameter("base_roughness", 0.62)
							if sm.metallic_texture == null:
								ck_mat.set_shader_parameter("base_metallic", 0.46)
						elif sm.roughness_texture == null:
							ck_mat.set_shader_parameter("base_roughness", clampf(sm.roughness, 0.52, 0.78))
						if sm.emission_texture != null and sm.emission_texture != sm.albedo_texture:
							ck_mat.set_shader_parameter("emission_tex", sm.emission_texture)
							ck_mat.set_shader_parameter("has_emission_tex", 1.0)
							ck_mat.set_shader_parameter("emission_tint", Color.WHITE)
							ck_mat.set_shader_parameter("emission_energy", 1.05 if is_xwing_ck else 1.55)
						mi.set_surface_override_material(s, ck_mat)
						synced_mats.append(ck_mat)
	for ch in node.get_children():
		_tune_cockpit_mats(ch, accent, glb_path, ck_style, synced_mats, glass_mats, eye_pos)

func _enhance_aaa_cockpit_pbr_mat(mat: StandardMaterial3D, mlow: String) -> void:
	if mat == null:
		return
	var is_lens: bool = ("led" in mlow) or ("jewel" in mlow) or ("lens" in mlow) or ("optic" in mlow) or ("lamp" in mlow) or ("indicator" in mlow) or ("acrylic" in mlow) or ("visor" in mlow) or ("r7_eye" in mlow) or ("beacon" in mlow)
	var is_leather: bool = ("leather" in mlow) or ("cushion" in mlow) or ("pad" in mlow) or ("fabric" in mlow) or ("cloth" in mlow) or ("bolster" in mlow) or ("seat_trim" in mlow) or ("headrest" in mlow)
	var is_rubber: bool = ("hose" in mlow) or ("rubber" in mlow) or ("grip" in mlow) or ("gasket" in mlow) or ("boot" in mlow) or ("seal" in mlow)
	var has_r_tex: bool = mat.roughness_texture != null
	var has_m_tex: bool = mat.metallic_texture != null
	var is_bare_metal_name: bool = ("chrome" in mlow) or ("steel" in mlow) or ("titanium" in mlow) or ("brass" in mlow) or ("copper" in mlow) or ("alloy" in mlow) or ("alum" in mlow) or ("machined" in mlow) or ("silver" in mlow) or ("nickel" in mlow) or ("bare_metal" in mlow)
	var is_bare_metal: bool = is_bare_metal_name or ((not has_m_tex) and mat.metallic >= 0.76)
	var is_plastic_name: bool = ("plastic" in mlow) or ("abs" in mlow) or ("pvc" in mlow) or ("poly" in mlow) or ("bakelite" in mlow) or ("switch" in mlow) or ("button" in mlow) or ("key" in mlow) or ("wire" in mlow) or ("cable" in mlow) or ("casing" in mlow) or ("bezel" in mlow) or ("cap" in mlow) or ("knob" in mlow) or ("toggle" in mlow)
	var is_plastic: bool = is_plastic_name or ((not has_m_tex) and mat.metallic < 0.22 and not is_bare_metal_name)
	var prev_cc: float = mat.clearcoat if mat.clearcoat_enabled else 0.0
	var prev_ccr: float = mat.clearcoat_roughness if mat.clearcoat_enabled else 0.30

	if is_lens:
		if not has_m_tex:
			mat.metallic = 0.0
		mat.metallic_specular = 0.88
		if not has_r_tex:
			mat.roughness = minf(mat.roughness, 0.10)
		mat.clearcoat_enabled = true
		mat.clearcoat = 1.0
		mat.clearcoat_roughness = 0.03
	elif is_leather:
		if not has_m_tex:
			mat.metallic = 0.0
		mat.metallic_specular = 0.42
		if not has_r_tex:
			mat.roughness = clampf(mat.roughness, 0.56, 0.82)
		if ("leather" in mlow) or ("bolster" in mlow) or ("headrest" in mlow):
			mat.clearcoat_enabled = true
			mat.clearcoat = maxf(prev_cc, 0.16)
			mat.clearcoat_roughness = 0.42
	elif is_rubber:
		if not has_m_tex:
			mat.metallic = 0.0
		mat.metallic_specular = 0.56
		if not has_r_tex:
			mat.roughness = clampf(mat.roughness, 0.36, 0.56)
		mat.clearcoat_enabled = true
		mat.clearcoat = maxf(prev_cc, 0.24)
		mat.clearcoat_roughness = 0.28
	elif is_bare_metal and not is_plastic_name:
		if not has_m_tex:
			mat.metallic = maxf(mat.metallic, 0.86)
		mat.metallic_specular = 0.92
		if has_r_tex:
			mat.roughness = clampf(mat.roughness * 0.90, 0.14, 0.95)
		else:
			var is_chrome: bool = ("chrome" in mlow) or ("mirror" in mlow) or ("polish" in mlow)
			mat.roughness = clampf(mat.roughness, 0.08, 0.16) if is_chrome else clampf(mat.roughness, 0.16, 0.34)
		if mat.clearcoat_enabled and mat.clearcoat < 0.15:
			mat.clearcoat_enabled = false
		if not (("chrome" in mlow) or ("mirror" in mlow) or ("polish" in mlow)):
			_apply_hull_micro_detail_std(mat, 2.2, false, false)
	elif is_plastic:
		# Molded aerospace plastic / Bakelite / PVC: true dielectric with crisp clearcoat specular highlight
		if not has_m_tex:
			mat.metallic = 0.0
		mat.metallic_specular = 0.68
		if has_r_tex:
			mat.roughness = clampf(mat.roughness * 0.92, 0.18, 0.95)
		else:
			mat.roughness = clampf(mat.roughness, 0.20, 0.42)
		mat.clearcoat_enabled = true
		mat.clearcoat = maxf(prev_cc, 0.72)
		mat.clearcoat_roughness = minf(prev_ccr, 0.11)
	else:
		# Painted / anodized aerospace metal panels & structural frames: metallic body + subtle satin enamel sheen
		if not has_m_tex:
			mat.metallic = clampf(mat.metallic, 0.36, 0.74)
		mat.metallic_specular = 0.80
		if has_r_tex:
			mat.roughness = clampf(mat.roughness * 0.92, 0.20, 0.95)
		else:
			mat.roughness = clampf(mat.roughness, 0.24, 0.46)
		mat.clearcoat_enabled = true
		mat.clearcoat = maxf(prev_cc, 0.26)
		mat.clearcoat_roughness = minf(prev_ccr, 0.20)
		_apply_hull_micro_detail_std(mat, 2.2, false, false)

func instantiate_glb(path: String, extent: float, rot_y_deg: float = 0.0, with_engine_glow: bool = false, engine_spec: Dictionary = {}, in_flight: bool = true) -> Node3D:
	var root := Node3D.new()
	var packed: PackedScene = null
	if _scene_cache.has(path):
		packed = _scene_cache[path] as PackedScene
	elif ResourceLoader.exists(path):
		var res: Variant = ResourceLoader.load(path)
		if res is PackedScene:
			packed = res as PackedScene
			_scene_cache[path] = packed

	if packed == null:
		return root

	var model := packed.instantiate() as Node3D
	root.add_child(model)
	var raw_aabb := _calc_aabb(root, true)
	var raw_max_d: float = maxf(0.01, maxf(raw_aabb.size.x, maxf(raw_aabb.size.y, raw_aabb.size.z)))
	root.set_meta("raw_max_d", raw_max_d)
	root.set_meta("raw_size", raw_aabb.size)
	root.set_meta("raw_center", raw_aabb.get_center())
	root.set_meta("rot_y_deg", rot_y_deg)
	root.set_meta("model_node", model)
	var pbr_prof: String = str(engine_spec.get("pbr_profile", ""))
	var liv_id: String = str(engine_spec.get("livery_tex", ""))
	if not liv_id.is_empty():
		_apply_livery_textures(model, liv_id)
	_enhance_pbr_recursive(model, path, raw_max_d, pbr_prof, liv_id, extent)
	if "a-wing.glb" in path.to_lower():
		_attach_awing_external_canopy(model)
	if absf(rot_y_deg) > 0.01:
		model.rotation_degrees.y += rot_y_deg

	var aabb := _calc_aabb(root, true)
	if aabb.size.length_squared() > 0.0001 and extent > 0.0:
		var max_d := maxf(aabb.size.x, maxf(aabb.size.y, aabb.size.z))
		if max_d > 0.0001:
			model.scale *= extent / max_d
			aabb = _calc_aabb(root, true)
	if aabb.size.length_squared() > 0.0001:
		var c := aabb.get_center()
		model.position -= c

	if with_engine_glow:
		_attach_engine_glows(root, extent, engine_spec, in_flight)
	if in_flight:
		set_landing_gear_state(root, 0.0)
	return root

func apply_albedo_skin(node: Node, tex_path: String, tint: Color = Color(1.0, 1.0, 1.0)) -> void:
	if not ResourceLoader.exists(tex_path):
		return
	var tex := ResourceLoader.load(tex_path) as Texture2D
	if tex == null:
		return
	_swap_albedo_recursive(node, tex, tint)

func _swap_albedo_recursive(node: Node, tex: Texture2D, tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_texture = tex
					dup.albedo_color = tint
					dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if not dup.normal_enabled:
						var dn := _derive_normal_from_albedo(tex, 2.6)
						if dn != null:
							dup.normal_enabled = true
							dup.normal_texture = dn
							dup.normal_scale = 1.35
					else:
						dup.normal_scale = maxf(dup.normal_scale, 1.35)
					_apply_micro_detail(dup, true)
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_swap_albedo_recursive(ch, tex, tint)

func apply_gunmetal_ds2(node: Node) -> void:
	var raw_max_d: float = float(node.get_meta("raw_max_d", 2.0))
	_ds2_mat_recursive(node, raw_max_d)

func get_ds_trench_mat() -> StandardMaterial3D:
	if _ds_trench_shared_mat == null:
		_ds_trench_shared_mat = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(1.16, 1.20, 1.26), 0.010, true, 0.28, 0.56, 1.18, Color(0.92, 0.96, 1.0), 0.62)
		_ds_trench_shared_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	return _ds_trench_shared_mat

func get_ds_trench_shader_mat() -> ShaderMaterial:
	if _ds_trench_shader_mat == null:
		_ds_trench_shader_mat = ShaderMaterial.new()
		_ds_trench_shader_mat.shader = _get_shader_ds_trench()
		_ds_trench_shader_mat.resource_name = "ds_trench_ilm_hull"
		var det_alb := _load_pbr_tex("res://assets/textures/deathstar_hull_albedo.jpg")
		if det_alb != null:
			_ds_trench_shader_mat.set_shader_parameter("detail_albedo_tex", det_alb)
			_ds_trench_shader_mat.set_shader_parameter("has_detail_tex", 1.0)
		else:
			_ds_trench_shader_mat.set_shader_parameter("has_detail_tex", 0.0)
		_ds_trench_shader_mat.set_shader_parameter("base_tint", Color(0.62, 0.66, 0.72))
		_ds_trench_shader_mat.set_shader_parameter("brightness_gain", 0.96)
		_ds_trench_shader_mat.set_shader_parameter("base_metallic", 0.44)
		_ds_trench_shader_mat.set_shader_parameter("base_roughness", 0.48)
		_ds_trench_shader_mat.set_shader_parameter("detail_tex_scale", 0.013)
		_ds_trench_shader_mat.set_shader_parameter("detail_tex_blend", 0.90)
		_ds_trench_shader_mat.set_shader_parameter("deck_y", 118.0)
		_ds_trench_shader_mat.set_shader_parameter("trench_floor_y", 0.0)
		_ds_trench_shader_mat.set_shader_parameter("trench_half_w", 52.0)
		_ds_trench_shader_mat.set_shader_parameter("allow_micro_windows", 1.0)
	var is_mob_ds: bool = SquadronState.is_mobile_mode()
	_ds_trench_shader_mat.set_shader_parameter("mobile_mode", 1.0 if is_mob_ds else 0.0)
	_ds_trench_shader_mat.set_shader_parameter("bf2_weather_amt", 0.0 if is_mob_ds else 1.0)
	_bind_micro_detail_to_shader(_ds_trench_shader_mat, true, 0.042, 0.76, 0.82)
	return _ds_trench_shader_mat

func _ds2_mat_recursive(node: Node, raw_max_d: float) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var nm: String = mi.name
			var ts: float = 8.5 / maxf(0.01, raw_max_d)
			var mat_out: StandardMaterial3D = null
			if nm == "DS2_LightsCool":
				mat_out = StandardMaterial3D.new()
				mat_out.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				mat_out.albedo_color = Color(0.84, 0.95, 1.0)
				mat_out.emission_enabled = true
				mat_out.emission = Color(0.80, 0.94, 1.0)
				mat_out.emission_energy_multiplier = 4.2
			elif nm == "DS2_LightsWarm":
				mat_out = StandardMaterial3D.new()
				mat_out.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				mat_out.albedo_color = Color(1.0, 0.80, 0.38)
				mat_out.emission_enabled = true
				mat_out.emission = Color(1.0, 0.72, 0.28)
				mat_out.emission_energy_multiplier = 4.6
			elif nm == "DS2_InnerCore":
				mat_out = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(0.24, 0.22, 0.22), ts, false, 0.42, 0.84, 1.05, Color(1.0, 0.58, 0.22), 0.55)
			elif nm == "DS2_ArmorDark" or nm == "DS2_Trench":
				mat_out = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(0.58, 0.62, 0.68), ts, false, 0.44, 0.86, 1.15, Color(1.0, 0.94, 0.82), 0.75)
			elif nm == "DS2_Skeleton":
				mat_out = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(0.42, 0.45, 0.50), ts, false, 0.46, 0.84, 1.10, Color(1.0, 0.90, 0.72), 0.45)
			elif nm == "DS2_Dish":
				mat_out = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(0.74, 0.80, 0.84), ts, false, 0.42, 0.76, 1.12, Color(0.76, 1.0, 0.84), 0.35)
			else:
				mat_out = make_triplanar_pbr("res://assets/textures/deathstar_hull", Color(0.92, 0.95, 1.0), ts, false, 0.38, 0.88, 1.12, Color(1.0, 0.94, 0.82), 1.05)
			for s in range(mi.mesh.get_surface_count()):
				mi.set_surface_override_material(s, mat_out)
	for ch in node.get_children():
		_ds2_mat_recursive(ch, raw_max_d)

func _get_r7_a7_fallback_tex() -> Texture2D:
	if _r7_a7_fallback_tex != null:
		return _r7_a7_fallback_tex
	var w := 256
	var h := 128
	var img := Image.create(w, h, false, Image.FORMAT_RGB8)
	var ceramic_white := Color(0.94, 0.96, 0.94)
	var lime_green := Color(0.42, 0.82, 0.22)
	var deep_slate := Color(0.14, 0.18, 0.20)
	var copper_trim := Color(0.68, 0.44, 0.18)
	img.fill(ceramic_white)
	for y in range(h):
		var v: float = float(y) / float(h)
		for x in range(w):
			var u: float = float(x) / float(w)
			var col := ceramic_white
			# Crown lime-green dome cap & skirt bands matching Ahsoka's R7-A7
			if v < 0.20 or (v > 0.76 and v < 0.90):
				col = lime_green
			elif v >= 0.90:
				col = deep_slate
			elif v >= 0.34 and v <= 0.68:
				var seg: float = fmod(u * 6.0, 1.0)
				if seg > 0.18 and seg < 0.82:
					col = lime_green
					if v > 0.44 and v < 0.58 and u > 0.42 and u < 0.58:
						col = deep_slate
				elif seg < 0.04 or seg > 0.96:
					col = copper_trim
			img.set_pixel(x, y, col)
	img.generate_mipmaps()
	_r7_a7_fallback_tex = ImageTexture.create_from_image(img)
	return _r7_a7_fallback_tex

func _apply_ahsoka_r7_rec(node: Node, r7_tex: Texture2D, under_dome: bool = false) -> void:
	var nlow: String = node.name.to_lower()
	var is_dome_node: bool = under_dome or ("astromechdome" in nlow) or ("astromech" in nlow) or ("r2_dome" in nlow) or ("r7" in nlow)
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				var mlow: String = mat.resource_name.to_lower() if mat != null else ""
				var is_dome_mat: bool = ("r2_dome" in mlow) or ("astromech" in mlow) or ("r7" in mlow) or (is_dome_node and not ("lens" in mlow or "optic" in mlow or "eye" in mlow or "glow" in mlow or "led" in mlow))
				if is_dome_mat:
					var dmat: StandardMaterial3D = (mat.duplicate() as StandardMaterial3D) if (mat is StandardMaterial3D) else StandardMaterial3D.new()
					if r7_tex != null:
						dmat.albedo_texture = r7_tex
						dmat.albedo_color = Color(1.0, 1.0, 1.0)
					else:
						dmat.albedo_texture = _get_r7_a7_fallback_tex()
						dmat.albedo_color = Color(1.0, 1.0, 1.0)
					dmat.metallic = 0.22
					dmat.roughness = 0.24
					dmat.clearcoat_enabled = true
					dmat.clearcoat = 0.68
					dmat.clearcoat_roughness = 0.14
					dmat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					dmat.set_meta("r7_a7_ceramic", true)
					mi.set_surface_override_material(s, dmat)
	for ch in node.get_children():
		_apply_ahsoka_r7_rec(ch, r7_tex, is_dome_node)

func _apply_jedi_r2_dome_tint_rec(node: Node, dome_tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					var mlow: String = sm.resource_name.to_lower()
					if ("r2_dome" in mlow) and not sm.has_meta("r7_a7_ceramic"):
						var dmat := sm.duplicate() as StandardMaterial3D
						dmat.albedo_color = dome_tint
						dmat.set_meta("jedi_r2_tinted", true)
						mi.set_surface_override_material(s, dmat)
	for ch in node.get_children():
		_apply_jedi_r2_dome_tint_rec(ch, dome_tint)

func _apply_livery_textures(node: Node, liv_id: String) -> void:
	var single_p := "res://assets/liveries/%s.png" % liv_id
	var hull_p := "res://assets/liveries/%s_hull.png" % liv_id
	var wing_p := "res://assets/liveries/%s_wing.png" % liv_id
	var t_single := _load_pbr_tex(single_p) if ResourceLoader.exists(single_p) else null
	var t_hull := _load_pbr_tex(hull_p) if ResourceLoader.exists(hull_p) else null
	var t_wing := _load_pbr_tex(wing_p) if ResourceLoader.exists(wing_p) else null
	_apply_livery_rec(node, t_single, t_hull, t_wing)
	if liv_id == "eta2_ahsoka":
		var r7_p := "res://assets/liveries/eta2_ahsoka_r7.png"
		var t_r7 := _load_pbr_tex(r7_p) if ResourceLoader.exists(r7_p) else null
		_apply_ahsoka_r7_rec(node, t_r7, false)
	elif liv_id == "eta2_mustafar":
		_apply_jedi_r2_dome_tint_rec(node, Color(0.24, 0.44, 0.92))
	elif liv_id == "eta2_utapau":
		_apply_jedi_r2_dome_tint_rec(node, Color(0.68, 0.37, 0.20))
	elif liv_id == "eta2_mace":
		_apply_jedi_r2_dome_tint_rec(node, Color(0.68, 0.54, 0.88))

func _apply_livery_rec(node: Node, t_single: Texture2D, t_hull: Texture2D, t_wing: Texture2D) -> void:
	var nlow: String = node.name.to_lower()
	if "astromech" in nlow or "r2_dome" in nlow:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					var mlow: String = sm.resource_name.to_lower()
					if "glass" in mlow or "canopy" in mlow or "interior" in mlow or "r2" in mlow or "astromech" in mlow or "droid" in mlow or "gunmetal" in mlow or "joint" in mlow:
						continue
					var chosen: Texture2D = null
					if "wing" in mlow and t_wing != null:
						chosen = t_wing
					elif ("body" in mlow or "hull" in mlow) and t_hull != null:
						chosen = t_hull
					elif t_single != null:
						chosen = t_single
					elif t_hull != null:
						chosen = t_hull
					if chosen != null:
						var dup := sm.duplicate() as StandardMaterial3D
						dup.albedo_texture = chosen
						dup.albedo_color = Color(1.0, 1.0, 1.0)
						dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_apply_livery_rec(ch, t_single, t_hull, t_wing)

func _is_non_vehicle_prop_glb(plow: String) -> bool:
	return (
		("assets/env/" in plow) or ("assets/hangars/" in plow) or ("/hangar/" in plow)
		or ("droid_" in plow) or ("asteroid" in plow) or ("debris" in plow)
		or ("container_" in plow) or ("turret_" in plow) or ("ord_" in plow)
		or ("mace_" in plow) or ("clone_" in plow) or ("coruscant_buildings" in plow)
		or ("spacebeacon" in plow) or ("planet_rings" in plow) or ("hyperspace-tunnel" in plow)
		or ("escape_pod" in plow) or ("imp_gun_turret" in plow) or ("imp_shield_gen" in plow)
		or ("golan" in plow) or ("starforge" in plow) or ("vong_" in plow)
		or ("ds_globe" in plow) or ("ds_hangar" in plow) or ("ds_tile" in plow) or ("ds_tower" in plow)
	)

func _enhance_pbr_recursive(node: Node, path_hint: String = "", raw_max_d: float = 1.0, pbr_prof: String = "", liv_id: String = "", target_extent: float = 0.0) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var plow: String = path_hint.to_lower()
			var is_custom_landmark: bool = (
				("cloud_city.glb" in plow) or ("cloud_city_aaa.glb" in plow) or ("bespin_platform.glb" in plow) or ("tipoca_city.glb" in plow)
				or ("umbara_" in plow) or ("scarif_citadel.glb" in plow) or ("starkiller_" in plow)
				or ("mustafar_" in plow) or ("fondor_drydock.glb" in plow) or ("lucrehulk_docking_spire.glb" in plow)
				or ("lucrehulk_ep1_flyable.glb" in plow) or ("cis_shield_generator.glb" in plow)
				or ("xyston_axial_cannon.glb" in plow) or ("death_star_ii_film.glb" in plow)
				or ("snow_pine.glb" in plow)
				or ("mandalore_sundari_" in plow) or ("jakku_wreck_ribs.glb" in plow)
				or ("jakku_crashed_isd.glb" in plow) or ("rebel_briefing_room.glb" in plow)
				or ("ds_turbolaser_xx9.glb" in plow) or ("ds_exhaust_port_aaa.glb" in plow) or ("ds_trench_greeble_aaa.glb" in plow) or ("ds_catwalk_truss_aaa.glb" in plow)
				or ("world_devastator.glb" in plow) or ("imperial_void_shield_gen_aaa.glb" in plow)
				or ("tie_droid.glb" in plow) or ("v_wing_airspeeder.glb" in plow)
				or ("xwing_t70_poe.glb" in plow) or ("xwing_t70_blue.glb" in plow) or ("xwing_t70_orange.glb" in plow)
				or ("geonosis_hardcell.glb" in plow) or ("geonosis_hive_spire.glb" in plow) or ("geonosis_rock_arch.glb" in plow)
				or ("geonosis_pipeline_junction.glb" in plow) or ("geonosis_rock_outcrop.glb" in plow) or ("spha_t.glb" in plow)
				or ("asteroid_aaa_" in plow) or ("asteroid_shatter_" in plow) or ("asteroid_gravel_" in plow)
				or ("hoth_exogorth_" in plow) or ("geonosis_ring_" in plow)
				or ("tibanna_silo_aaa.glb" in plow) or ("steadfast_nav_spire_aaa.glb" in plow) or ("rakatan_solar_stabilizer_aaa.glb" in plow)
				or ("tatooine_canyon_arch.glb" in plow) or ("tatooine_sandcrawler.glb" in plow) or ("kamino_trident_drill_aaa.glb" in plow)
				or ("mc80_liberty_aaa.glb" in plow) or ("interdictor_aaa.glb" in plow) or ("supremacy_mega_aaa.glb" in plow) or ("vong_worldship_aaa.glb" in plow)
				or ("providence_aaa.glb" in plow) or ("cis_missile_frigate_aaa.glb" in plow)
				or ("narkina5_" in plow) or ("sinta_glacier_" in plow) or ("sinta_ice_" in plow)
				or ("scarif_isd_" in plow)
				or ("scarif_cargo_depot_aaa.glb" in plow) or ("scarif_rebel_beachhead_aaa.glb" in plow)
				or ("scarif_wrecked_shuttle_aaa.glb" in plow) or ("scarif_coral_outcrop_aaa.glb" in plow)
				or ("at_ap_walker_aaa.glb" in plow)
				or ("rz2_awing.glb" in plow) or ("razor_crest.glb" in plow) or ("fang_fighter.glb" in plow)
				or ("twilight.glb" in plow) or ("delta7b.glb" in plow) or ("delta7_plokoon.glb" in plow)
				or ("mc75_profundity_aaa.glb" in plow) or ("mc80_homeone_aaa.glb" in plow)
				or ("mc95_cruiser_aaa.glb" in plow) or ("nebulon_c_frigate_aaa.glb" in plow)
				or ("raider_corvette_aaa.glb" in plow)
				or ("fotg/cloud_car.glb" in plow) or ("og/acclamator.glb" in plow)
			)
			var is_cap_hull: bool = _is_capital_hull_glb(plow)
			var is_walker: bool = _is_walker_glb(plow)
			var is_mobile: bool = SquadronState.is_mobile_mode()
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					if is_custom_landmark:
						var lm_mlow: String = sm.resource_name.to_lower()
						var is_lm_glass: bool = (("glass" in lm_mlow) or (("canopy" in lm_mlow) and not ("frame" in lm_mlow)) or ("windshield" in lm_mlow) or ("viewport" in lm_mlow)) and not ("cloudcar_canopyglass" in lm_mlow) and not sm.emission_enabled
						if is_lm_glass:
							mi.set_surface_override_material(s, _get_ext_canopy_glass_mat())
							continue
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if sm.normal_enabled:
							sm.normal_scale = clampf(sm.normal_scale, 0.85, 1.15)
						if ("fondor_drydock.glb" in plow) and not is_mobile:
							apply_bf2_architecture_weathering(mi, 1.0, 0.011)
							break
						if ("asteroid_aaa_" in plow) or ("asteroid_shatter_" in plow) or ("asteroid_gravel_" in plow):
							# Dark weathered charcoal/basalt space rock (fixes chalk-white blowout under orbital sunlight!)
							var dup_ast := sm.duplicate() as StandardMaterial3D
							dup_ast.albedo_color = Color(sm.albedo_color.r * 0.52, sm.albedo_color.g * 0.52, sm.albedo_color.b * 0.55, sm.albedo_color.a)
							dup_ast.roughness = maxf(sm.roughness, 0.90)
							dup_ast.metallic = minf(sm.metallic, 0.05)
							dup_ast.metallic_specular = 0.22
							mi.set_surface_override_material(s, dup_ast)
							continue
						if ("razor_crest.glb" in plow) and not ("glass" in lm_mlow):
							# Bright gleaming Mandalorian beskar/brushed-titanium hull
							sm.albedo_color = Color(1.08, 1.10, 1.12)
							sm.metallic = maxf(sm.metallic, 0.88)
							sm.roughness = minf(sm.roughness, 0.18)
							sm.metallic_specular = 0.95
							sm.clearcoat_enabled = true
							sm.clearcoat = 0.82
							sm.clearcoat_roughness = 0.05
						var is_non_metal_lm: bool = (
							("snow_pine" in plow) or ("rock_" in plow) or ("asteroid_" in plow)
							or ("coral_" in plow) or ("vong_" in plow) or ("exogorth" in plow)
							or ("canyon_arch" in plow) or ("geonosis_ring_" in plow)
							or ("razor_crest.glb" in plow)
						)
						if not is_non_metal_lm:
							_apply_hull_micro_detail_std(sm, raw_max_d, _is_capital_scale_asset(plow, target_extent), false)
						continue
					var mlow: String = sm.resource_name.to_lower()
					var is_glass: bool = (("glass" in mlow) or (("canopy" in mlow) and not ("frame" in mlow)) or ("window" in mlow) or (sm.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED and not ("glow" in mlow) and not ("engine" in mlow) and not ("laser" in mlow) and not ("plasma" in mlow))) and not sm.emission_enabled
					var is_fx: bool = (sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED) or ("hud" in mlow) or ("glow" in mlow) or ("engine" in mlow) or ("laser" in mlow) or ("plasma" in mlow) or ("light" in mlow) or ("magma" in mlow) or ("bl_mat" in mlow)
					var force_double: bool = ("tie-interceptor.glb" in plow) or ("tie-fighter.glb" in plow) or ("tie-bomber.glb" in plow) or ("gauntlet.glb" in plow) or ("firespray" in plow)
					if ("ds_trench0" in plow) or ("ds_subtrench0" in plow):
						mi.set_surface_override_material(s, get_ds_trench_shader_mat())
					elif "executor.glb" in plow:
						if "redengine" in mlow:
							var dup_re := sm.duplicate() as StandardMaterial3D
							dup_re.albedo_color = Color(1.0, 0.353, 0.196)
							dup_re.emission_enabled = true
							dup_re.emission = Color(1.0, 0.259, 0.110)
							dup_re.emission_energy_multiplier = 3.0
							mi.set_surface_override_material(s, dup_re)
						elif "bluelight" in mlow:
							var dup_bl := sm.duplicate() as StandardMaterial3D
							dup_bl.albedo_color = Color(0.541, 0.847, 1.0)
							dup_bl.emission_enabled = true
							dup_bl.emission = Color(0.635, 0.910, 1.0)
							dup_bl.emission_energy_multiplier = 1.95
							mi.set_surface_override_material(s, dup_bl)
						elif "warmlight" in mlow:
							var dup_wl := sm.duplicate() as StandardMaterial3D
							dup_wl.albedo_color = Color(1.0, 0.812, 0.533)
							dup_wl.emission_enabled = true
							dup_wl.emission = Color(1.0, 0.722, 0.345)
							dup_wl.emission_energy_multiplier = 1.65
							mi.set_surface_override_material(s, dup_wl)
						elif "glass" in mlow:
							var dup_eg := sm.duplicate() as StandardMaterial3D
							dup_eg.albedo_color = Color(0.141, 0.220, 0.306)
							dup_eg.emission_enabled = true
							dup_eg.emission = Color(0.431, 0.769, 0.980)
							dup_eg.emission_energy_multiplier = 0.85
							dup_eg.roughness = 0.16
							dup_eg.metallic = 0.62
							mi.set_surface_override_material(s, dup_eg)
						elif "executorarmordark" in mlow:
							mi.set_surface_override_material(s, _make_executor_role_mat(3, raw_max_d, sm.resource_name))
						elif "executorarmor" in mlow:
							mi.set_surface_override_material(s, _make_executor_role_mat(0, raw_max_d, sm.resource_name))
						elif "executorcityscape" in mlow:
							mi.set_surface_override_material(s, _make_executor_role_mat(1, raw_max_d, sm.resource_name))
						else:
							mi.set_surface_override_material(s, _make_executor_role_mat(2, raw_max_d, sm.resource_name))
					elif "falcon_aaa.glb" in plow and not is_glass and not is_fx:
						# Matte weathered Corellian YT-1300 hull (kills glossy plastic/chrome shine on Millennium Falcon!)
						var dup_fal := sm.duplicate() as StandardMaterial3D
						dup_fal.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_fal.metallic = 0.08
						dup_fal.roughness = 0.86
						dup_fal.roughness_texture = null
						dup_fal.metallic_texture = null
						dup_fal.metallic_specular = 0.24
						dup_fal.clearcoat_enabled = false
						mi.set_surface_override_material(s, dup_fal)
					elif "tibanna_gas_mine.glb" in plow and not sm.emission_enabled:
						# Backlit dark weathered industrial steel & gunmetal for Bespin Tibanna gas mines (no candy-orange plastic!)
						var dup_tib := sm.duplicate() as StandardMaterial3D
						dup_tib.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_tib.albedo_color = Color(sm.albedo_color.r * 0.44, sm.albedo_color.g * 0.46, sm.albedo_color.b * 0.52, sm.albedo_color.a)
						dup_tib.metallic = maxf(sm.metallic, 0.64)
						dup_tib.roughness = clampf(sm.roughness, 0.38, 0.54)
						dup_tib.metallic_specular = 0.72
						mi.set_surface_override_material(s, dup_tib)
					elif ("venator_republic.glb" in plow or "venator.glb" in plow) and not is_glass and not is_fx and not sm.emission_enabled:
						# Crisp Battlefront II Republic Venator metallic contrast + double-sided (ZERO holes!)
						var dup_ven := sm.duplicate() as StandardMaterial3D
						dup_ven.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_ven.cull_mode = BaseMaterial3D.CULL_DISABLED
						dup_ven.metallic = clampf(maxf(sm.metallic, 0.38), 0.32, 0.56)
						dup_ven.roughness = clampf(sm.roughness * 0.82, 0.34, 0.58)
						dup_ven.metallic_specular = 0.68
						mi.set_surface_override_material(s, dup_ven)
					elif is_glass:
						mi.set_surface_override_material(s, _get_ext_canopy_glass_mat())
					elif is_fx:
						if pbr_prof == "organic" and sm.emission_enabled:
							var dup_ofx := sm.duplicate() as StandardMaterial3D
							dup_ofx.emission_energy_multiplier = maxf(dup_ofx.emission_energy_multiplier, 3.2)
							mi.set_surface_override_material(s, dup_ofx)
					elif sm.has_meta("r7_a7_ceramic") or (("delta7.glb" in plow) and ("astromech_vw" in mlow)):
						var dup_cer := sm.duplicate() as StandardMaterial3D
						dup_cer.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						dup_cer.metallic = 0.24
						dup_cer.roughness = 0.24
						dup_cer.clearcoat_enabled = true
						dup_cer.clearcoat = 0.68
						dup_cer.clearcoat_roughness = 0.14
						mi.set_surface_override_material(s, dup_cer)
					elif is_cap_hull:
						if is_mobile and ("lucrehulk.glb" in plow) and not ("bblucrehulk" in plow):
							var dup_lh := sm.duplicate() as StandardMaterial3D
							dup_lh.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
							dup_lh.cull_mode = BaseMaterial3D.CULL_DISABLED
							dup_lh.albedo_color = Color(0.84, 0.86, 0.90)
							if dup_lh.roughness_texture != null:
								dup_lh.roughness = 1.0
							if dup_lh.metallic_texture != null:
								dup_lh.metallic = 1.0
							if dup_lh.normal_enabled:
								dup_lh.normal_scale = maxf(dup_lh.normal_scale, 1.35)
							_apply_hull_micro_detail_std(dup_lh, raw_max_d, true, false)
							mi.set_surface_override_material(s, dup_lh)
						elif is_mobile and ("cr90.glb" in plow):
							var dup_cr := sm.duplicate() as StandardMaterial3D
							dup_cr.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
							dup_cr.albedo_color = Color(0.84, 0.86, 0.89)
							if dup_cr.roughness_texture != null:
								dup_cr.roughness = 1.0
							else:
								dup_cr.roughness = clampf(dup_cr.roughness, 0.58, 0.82)
							if dup_cr.metallic_texture != null:
								dup_cr.metallic = 1.0
							if dup_cr.normal_enabled:
								dup_cr.normal_scale = maxf(dup_cr.normal_scale, 1.30)
							dup_cr.emission_energy_multiplier = minf(dup_cr.emission_energy_multiplier, 1.0)
							_apply_hull_micro_detail_std(dup_cr, raw_max_d, true, false)
							mi.set_surface_override_material(s, dup_cr)
						else:
							var is_dbl_cap: bool = ("lucrehulk.glb" in plow) or ("bblucrehulk.glb" in plow) or ("venator.glb" in plow) or ("venator_republic.glb" in plow)
							var cap_tint: Color = sm.albedo_color
							var use_cap_tint: bool = false
							var strip_cap_em: bool = false
							var cap_em_max: float = 99.0
							if ("venator.glb" in plow) or ("venator_republic.glb" in plow):
								cap_tint = Color(0.92, 0.94, 0.97)
								use_cap_tint = true
							elif "isd.glb" in plow:
								cap_tint = Color(0.74, 0.77, 0.82)
								use_cap_tint = true
							elif "supremacy.glb" in plow:
								cap_tint = Color(0.46, 0.49, 0.54)
								use_cap_tint = true
								strip_cap_em = not ("light" in mlow)
								cap_em_max = 0.85
							elif "shield-gate.glb" in plow:
								cap_tint = Color(0.68, 0.72, 0.78)
								use_cap_tint = true
							elif "bblucrehulk.glb" in plow:
								cap_tint = Color(0.82, 0.84, 0.88)
								use_cap_tint = true
								strip_cap_em = true
							elif "lucrehulk.glb" in plow:
								cap_tint = Color(0.88, 0.90, 0.94)
								use_cap_tint = true
							elif ("cr90.glb" in plow) or ("cr90_hq.glb" in plow):
								cap_tint = Color(0.88, 0.90, 0.93)
								use_cap_tint = true
								cap_em_max = 1.0
							elif "dreadnaught.glb" in plow:
								cap_tint = Color(0.80, 0.83, 0.88)
								use_cap_tint = true
							elif "cis_missile_frigate.glb" in plow:
								cap_tint = Color(0.76, 0.78, 0.82)
								use_cap_tint = true
								strip_cap_em = true
							elif ("providence.glb" in plow) or ("recusant.glb" in plow):
								strip_cap_em = true
							mi.set_surface_override_material(s, _make_capital_aztec_mat(sm, raw_max_d, is_dbl_cap, cap_tint, use_cap_tint, strip_cap_em, cap_em_max))
					elif "ds_globe.glb" in plow:
						if not sm.has_meta("aaa_enhanced"):
							sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
							sm.metallic = 0.62
							sm.roughness = 0.48
							if not sm.normal_enabled and sm.albedo_texture != null:
								var dsg := _derive_normal_from_albedo(sm.albedo_texture, 2.8)
								if dsg != null:
									sm.normal_enabled = true
									sm.normal_texture = dsg
									sm.normal_scale = 1.65
							elif sm.normal_enabled:
								sm.normal_scale = maxf(sm.normal_scale, 1.65)
							_apply_micro_detail(sm, false, true)
							sm.set_meta("aaa_enhanced", true)
					elif pbr_prof == "organic":
						var dup_org := sm.duplicate() as StandardMaterial3D
						dup_org.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if dup_org.emission_enabled and dup_org.albedo_texture != null and dup_org.emission_texture == dup_org.albedo_texture:
							dup_org.emission_enabled = false
							dup_org.emission_texture = null
							dup_org.emission_energy_multiplier = 0.0
						if not dup_org.normal_enabled and dup_org.albedo_texture != null:
							var dn_o := _derive_normal_from_albedo(dup_org.albedo_texture, 3.0)
							if dn_o != null:
								dup_org.normal_enabled = true
								dup_org.normal_texture = dn_o
								dup_org.normal_scale = 1.65
						elif dup_org.normal_enabled:
							dup_org.normal_scale = maxf(dup_org.normal_scale, 1.65)
						dup_org.metallic = 0.06
						dup_org.roughness = 1.0 if dup_org.roughness_texture != null else 0.66
						dup_org.clearcoat_enabled = true
						dup_org.clearcoat = 0.28
						dup_org.clearcoat_roughness = 0.48
						mi.set_surface_override_material(s, dup_org)
					elif "naboo_cruiser.glb" in plow:
						var is_nc_trim: bool = "mat2" in mlow
						var nc_prof: String = "anodized" if is_nc_trim else "chrome"
						var nc_tint: Color = Color(0.24, 0.30, 0.38) if is_nc_trim else Color(0.86, 0.90, 0.96)
						var nc_mat := _make_starship_metal_mat(sm, raw_max_d, nc_prof, false, nc_tint, true)
						nc_mat.set_shader_parameter("has_albedo_tex", 0.0)
						nc_mat.set_shader_parameter("emission_energy", 0.0)
						nc_mat.set_shader_parameter("base_metallic", 0.82 if is_nc_trim else 0.95)
						nc_mat.set_shader_parameter("base_roughness", 0.30 if is_nc_trim else 0.10)
						mi.set_surface_override_material(s, nc_mat)
					elif "n-1.glb" in plow:
						var is_n1_body: bool = "n-1" in mlow
						var n1_prof: String = "chrome" if is_n1_body else "alloy"
						var n1_tint: Color = Color(1.08, 1.05, 1.02) if is_n1_body else sm.albedo_color
						mi.set_surface_override_material(s, _make_starship_metal_mat(sm, raw_max_d, n1_prof, false, n1_tint, is_n1_body))
					elif ("eta2_" in plow) or ("delta7b.glb" in plow):
						if "eta2_interior" in mlow:
							var int_mat := _make_starship_metal_mat(sm, raw_max_d, "jedi_pbr", false, Color.WHITE, true)
							int_mat.set_shader_parameter("albedo_tex", _get_eta2_interior_tex())
							int_mat.set_shader_parameter("has_albedo_tex", 1.0)
							int_mat.set_shader_parameter("base_metallic", 0.70)
							int_mat.set_shader_parameter("base_roughness", 0.36)
							mi.set_surface_override_material(s, int_mat)
						elif "r2_dome" in mlow:
							mi.set_surface_override_material(s, _make_starship_metal_mat(sm, raw_max_d, "alloy", false))
						else:
							mi.set_surface_override_material(s, _make_starship_metal_mat(sm, raw_max_d, "jedi_pbr", false))
					elif not _is_non_vehicle_prop_glb(plow):
						var force_dbl2: bool = force_double or ("tie_" in plow) or ("tie-" in plow) or ("fo_tie" in plow) or ("clawcraft" in plow) or ("sith_" in plow) or ("aurek" in plow)
						var eff_prof: String = pbr_prof
						var v_tint: Color = sm.albedo_color
						var use_v_tint: bool = false
						var v_grain_mul: float = 2.6
						if "gauntlet.glb" in plow:
							eff_prof = "alloy"
							v_tint = Color(0.92, 0.94, 0.98)
							use_v_tint = true
						elif "tie_interceptor_royal.glb" in plow:
							eff_prof = "alloy"
						elif "clawcraft.glb" in plow:
							eff_prof = "anodized"
							v_tint = Color(0.76, 0.80, 0.86)
							use_v_tint = true
						elif is_walker:
							eff_prof = "anodized"
							v_grain_mul = 16.0
						elif eff_prof.is_empty():
							if ("tie-" in plow) or ("tie_" in plow) or ("fo_tie" in plow) or ("sith_" in plow) or ("scimitar" in plow) or ("vulture" in plow) or ("hyena" in plow) or ("tridroid" in plow):
								eff_prof = "anodized"
							elif ("x-wing" in plow) or ("xwing" in plow) or ("y-wing" in plow) or ("btlb_ywing" in plow) or ("a-wing" in plow) or ("b-wing" in plow) or ("u-wing" in plow) or ("yt1300" in plow) or ("ghost" in plow) or ("z-95" in plow):
								eff_prof = "weathered"
							else:
								eff_prof = "alloy"
						var suppress_blue: bool = (liv_id == "vulture_tpm")
						var em_boost: float = 2.6 if ("vulture.glb" in plow) else (2.25 if ("tridroid.glb" in plow) else 0.0)
						var v_mat := _make_starship_metal_mat(sm, raw_max_d, eff_prof, force_dbl2, v_tint, use_v_tint, -1, Color(0.32, 0.88, 1.0), suppress_blue, em_boost, v_grain_mul)
						if "gauntlet.glb" in plow and not ("light" in mlow):
							v_mat.set_shader_parameter("has_emission_tex", 0.0)
							v_mat.set_shader_parameter("emission_energy", 0.0)
							v_mat.set_shader_parameter("base_metallic", 0.46)
							v_mat.set_shader_parameter("base_roughness", 0.48)
						elif "delta7.glb" in plow and not ("delta7b" in plow) and sm.metallic_texture != null:
							v_mat.set_shader_parameter("base_metallic", 0.36)
						elif "x-wing.glb" in plow and liv_id.is_empty():
							v_mat.set_shader_parameter("albedo_tint", Color(0.88, 0.87, 0.85))
						elif "tie_interceptor_royal.glb" in plow:
							v_mat.set_shader_parameter("base_roughness", 1.0)
							v_mat.set_shader_parameter("base_metallic", 0.55)
							v_mat.set_shader_parameter("metal_strength", 0.28)
						elif "tie_advanced.glb" in plow:
							v_mat.set_shader_parameter("rough_profile", 0.78)
						elif "cloud_car.glb" in plow and sm.metallic_texture == null:
							v_mat.set_shader_parameter("base_metallic", 0.24)
						mi.set_surface_override_material(s, v_mat)
					else:
						if not sm.has_meta("aaa_enhanced"):
							sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
							if sm.emission_enabled and sm.albedo_texture != null and sm.emission_texture == sm.albedo_texture:
								sm.emission_enabled = false
								sm.emission_texture = null
								sm.emission_energy_multiplier = 0.0
							if not sm.normal_enabled and sm.albedo_texture != null:
								var dn_p := _derive_normal_from_albedo(sm.albedo_texture, 2.4)
								if dn_p != null:
									sm.normal_enabled = true
									sm.normal_texture = dn_p
									sm.normal_scale = 1.18
							elif sm.normal_enabled:
								sm.normal_scale = maxf(sm.normal_scale, 1.18)
							if sm.roughness_texture != null:
								sm.roughness = 1.0
							else:
								sm.roughness = clampf(sm.roughness, 0.42, 0.78)
							if sm.metallic_texture != null:
								sm.metallic = 1.0
							if ("assets/env/" in plow) and not ("landing_platform.glb" in plow):
								_apply_micro_detail(sm, true)
							sm.set_meta("aaa_enhanced", true)
	for ch in node.get_children():
		_enhance_pbr_recursive(ch, path_hint, raw_max_d, pbr_prof, liv_id, target_extent)

func _build_arc_ribbon(radius: float, center_z: float, y_pos: float, half_deg: float, band_h: float, segs: int = 24) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var half_rad := deg_to_rad(half_deg)
	var hh := band_h * 0.5
	for i in range(segs):
		var t0 := float(i) / float(segs)
		var t1 := float(i + 1) / float(segs)
		var a0 := lerpf(-half_rad, half_rad, t0)
		var a1 := lerpf(-half_rad, half_rad, t1)
		var x0 := sin(a0) * radius
		var z0 := center_z + cos(a0) * radius
		var x1 := sin(a1) * radius
		var z1 := center_z + cos(a1) * radius
		var p00 := Vector3(x0, y_pos - hh, z0)
		var p01 := Vector3(x0, y_pos + hh, z0)
		var p10 := Vector3(x1, y_pos - hh, z1)
		var p11 := Vector3(x1, y_pos + hh, z1)
		st.set_uv(Vector2(t0, 0.0)); st.add_vertex(p00)
		st.set_uv(Vector2(t1, 0.0)); st.add_vertex(p10)
		st.set_uv(Vector2(t1, 1.0)); st.add_vertex(p11)
		st.set_uv(Vector2(t0, 0.0)); st.add_vertex(p00)
		st.set_uv(Vector2(t1, 1.0)); st.add_vertex(p11)
		st.set_uv(Vector2(t0, 1.0)); st.add_vertex(p01)
	return st.commit()

func _attach_engine_glows(root: Node3D, extent: float, spec: Dictionary, in_flight: bool = true) -> void:
	if _plasma_shader == null:
		_plasma_shader = Shader.new()
		_plasma_shader.code = ENGINE_PLASMA_SHADER
	if _plume_shader == null:
		_plume_shader = Shader.new()
		_plume_shader.code = PLUME_SHADER
	if _arc_vent_shader == null:
		_arc_vent_shader = Shader.new()
		_arc_vent_shader.code = ARC_VENT_SHADER
	var ecol: Color = spec.get("engine", Color(1.0, 0.18, 0.44))
	var shape: String = str(spec.get("eng_shape", "round"))
	var gmul: float = float(spec.get("eng_gain", 1.0))
	if gmul <= 0.001:
		return
	var subtle_plume: bool = bool(spec.get("subtle_plume", false))

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _plasma_shader
	core_mat.set_shader_parameter("glow_col", Color(1.0, 0.94, 0.90).lerp(ecol, 0.14))
	core_mat.set_shader_parameter("power", 2.4 if in_flight else 3.2)
	core_mat.set_shader_parameter("gain", (9.2 if in_flight else 2.0) * gmul)

	var halo_mat := ShaderMaterial.new()
	halo_mat.shader = _plasma_shader
	halo_mat.set_shader_parameter("glow_col", ecol)
	halo_mat.set_shader_parameter("power", 3.1 if in_flight else 3.8)
	halo_mat.set_shader_parameter("gain", (4.8 if in_flight else 0.85) * gmul)

	var plume_mat := ShaderMaterial.new()
	plume_mat.shader = _plume_shader
	plume_mat.set_shader_parameter("glow_col", ecol)
	plume_mat.set_shader_parameter("gain", 3.2 * gmul)

	if shape == "arc":
		var arc_r := float(spec.get("arc_radius", 0.365)) * extent
		var arc_cz := float(spec.get("arc_center_z", 0.133)) * extent
		var arc_y := float(spec.get("arc_y", -0.016)) * extent
		var arc_h := float(spec.get("arc_h", 0.032)) * extent
		var arc_half := float(spec.get("arc_half_deg", 48.0))

		var am_core := ShaderMaterial.new()
		am_core.shader = _arc_vent_shader
		am_core.set_shader_parameter("glow_col", ecol)
		am_core.set_shader_parameter("gain", (6.2 if in_flight else 1.6) * gmul)
		am_core.set_shader_parameter("rib_freq", 42.0)

		var am_outer := ShaderMaterial.new()
		am_outer.shader = _arc_vent_shader
		am_outer.set_shader_parameter("glow_col", ecol)
		am_outer.set_shader_parameter("gain", (3.0 if in_flight else 0.7) * gmul)
		am_outer.set_shader_parameter("rib_freq", 24.0)

		var arc_pivot := Node3D.new()
		arc_pivot.name = "EngineGlow_0"
		root.add_child(arc_pivot)

		var core_arc := MeshInstance3D.new()
		core_arc.mesh = _build_arc_ribbon(arc_r, arc_cz, arc_y, arc_half, arc_h, 48)
		core_arc.material_override = am_core
		core_arc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		arc_pivot.add_child(core_arc)

		var outer_arc := MeshInstance3D.new()
		outer_arc.mesh = _build_arc_ribbon(arc_r + arc_h * 0.42, arc_cz, arc_y, arc_half * 1.03, arc_h * 2.15, 48)
		outer_arc.material_override = am_outer
		outer_arc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		arc_pivot.add_child(outer_arc)
		return

	var use_3d_eng: bool = spec.has("engines3d")
	var offsets: Array = spec.get("engines3d", []) if use_3d_eng else spec.get("engines", [[-0.12, 0.0], [0.12, 0.0]])
	var ez := float(spec.get("eng_z", 0.28)) * extent

	if shape == "bar":
		var bw := float(spec.get("eng_w", 0.06)) * extent
		var bh := float(spec.get("eng_h", 0.016)) * extent
		var bar_core_mat := ShaderMaterial.new()
		bar_core_mat.shader = _arc_vent_shader
		bar_core_mat.set_shader_parameter("glow_col", ecol)
		bar_core_mat.set_shader_parameter("gain", (5.2 if in_flight else 1.6) * gmul)
		bar_core_mat.set_shader_parameter("rib_freq", 28.0)

		var bar_halo_mat := ShaderMaterial.new()
		bar_halo_mat.shader = _arc_vent_shader
		bar_halo_mat.set_shader_parameter("glow_col", ecol)
		bar_halo_mat.set_shader_parameter("gain", (2.8 if in_flight else 0.7) * gmul)
		bar_halo_mat.set_shader_parameter("rib_freq", 14.0)

		for eng_idx in range(offsets.size()):
			var off: Array = offsets[eng_idx]
			var ox := float(off[0]) * extent
			var oy := float(off[1]) * extent
			var oez := (float(off[2]) * extent) if use_3d_eng else ez
			var bar_pivot := Node3D.new()
			bar_pivot.name = "EngineGlow_%d" % eng_idx
			bar_pivot.position = Vector3(ox, oy, oez)
			root.add_child(bar_pivot)

			var bcore := MeshInstance3D.new()
			var bcm := BoxMesh.new()
			bcm.size = Vector3(bw, bh, bh * 0.8)
			bcore.mesh = bcm
			bcore.material_override = bar_core_mat
			bcore.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			bcore.position = Vector3.ZERO
			bar_pivot.add_child(bcore)

			var bhalo := MeshInstance3D.new()
			var bhm := BoxMesh.new()
			bhm.size = Vector3(bw * 1.28, bh * 1.9, bh * 2.1)
			bhalo.mesh = bhm
			bhalo.material_override = bar_halo_mat
			bhalo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			bhalo.position = Vector3(0.0, 0.0, bh * 0.45)
			bar_pivot.add_child(bhalo)

			if in_flight and not subtle_plume:
				var wash := MeshInstance3D.new()
				var wm := CylinderMesh.new()
				wm.top_radius = bh * 0.16
				wm.bottom_radius = bh * 0.92
				wm.height = bw * 1.35
				wm.radial_segments = 10
				wash.mesh = wm
				wash.material_override = plume_mat
				wash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				wash.rotation_degrees = Vector3(90.0, 0.0, 0.0)
				wash.scale = Vector3(bw / maxf(0.01, bh * 2.2), 1.0, 0.85)
				wash.position = Vector3(0.0, 0.0, bw * 0.65)
				bar_pivot.add_child(wash)
		return

	var er: float = float(spec.get("eng_r", 0.028)) * extent
	var stator_mat := ShaderMaterial.new()
	stator_mat.shader = _get_shader_turbine_stator()
	stator_mat.set_shader_parameter("glow_col", ecol)
	stator_mat.set_shader_parameter("throttle", 1.0 if in_flight else 0.38)
	stator_mat.set_shader_parameter("gain", (1.95 if in_flight else 0.72) * gmul)
	var stator_qm := QuadMesh.new()
	stator_qm.size = Vector2(er * 2.15, er * 2.15)
	var rotor_eng_x: float = float(spec.get("wing_rotor_eng_x", 0.0))
	var rotor_node: Node3D = null
	var rotor_inv_xf := Transform3D.IDENTITY
	if rotor_eng_x > 0.0:
		rotor_node = root.find_child("WingRotor", true, false) as Node3D
		if rotor_node != null:
			var rxf := Transform3D.IDENTITY
			var cur: Node = rotor_node
			while cur != null and cur != root:
				if cur is Node3D:
					rxf = (cur as Node3D).transform * rxf
				cur = cur.get_parent()
			rotor_inv_xf = rxf.affine_inverse()
	for eng_idx in range(offsets.size()):
		var off: Array = offsets[eng_idx]
		var ox := float(off[0]) * extent
		var oy := float(off[1]) * extent
		var oez := (float(off[2]) * extent) if use_3d_eng else ez
		var eng_pivot := Node3D.new()
		eng_pivot.name = "EngineGlow_%d" % eng_idx
		if rotor_node != null and absf(float(off[0])) >= rotor_eng_x:
			eng_pivot.transform = rotor_inv_xf * Transform3D(Basis.IDENTITY, Vector3(ox, oy, oez))
			rotor_node.add_child(eng_pivot)
		else:
			eng_pivot.position = Vector3(ox, oy, oez)
			root.add_child(eng_pivot)

		var stator := MeshInstance3D.new()
		stator.name = "TurbineStator"
		stator.mesh = stator_qm
		stator.material_override = stator_mat
		stator.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		stator.position = Vector3(0.0, 0.0, er * 0.12)
		eng_pivot.add_child(stator)

		var core := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = er * 0.84
		sm.height = er * 1.68
		sm.radial_segments = 16
		sm.rings = 10
		core.mesh = sm
		core.material_override = core_mat
		core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		core.scale = Vector3(1.0, 1.0, 0.48)
		core.position = Vector3.ZERO
		eng_pivot.add_child(core)

		var halo := MeshInstance3D.new()
		var cm := SphereMesh.new()
		cm.radius = er * 1.28
		cm.height = er * 2.56
		cm.radial_segments = 16
		cm.rings = 10
		halo.mesh = cm
		halo.material_override = halo_mat
		halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		halo.scale = Vector3(1.0, 1.0, 1.15)
		halo.position = Vector3(0.0, 0.0, er * 0.22)
		eng_pivot.add_child(halo)

		if in_flight and not subtle_plume:
			var plume := MeshInstance3D.new()
			var pm := CylinderMesh.new()
			pm.top_radius = er * 0.05
			pm.bottom_radius = er * 0.52
			pm.height = er * 2.6
			pm.radial_segments = 12
			plume.mesh = pm
			plume.material_override = plume_mat
			plume.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			plume.rotation_degrees = Vector3(90.0, 0.0, 0.0)
			plume.position = Vector3(0.0, 0.0, er * 1.32)
			eng_pivot.add_child(plume)

func _calc_aabb(node: Node3D, exclude_articulated_gear: bool = false) -> AABB:
	var st := {"has": false, "box": AABB(), "skip_art_gear": exclude_articulated_gear}
	_accum(node, Transform3D.IDENTITY, st)
	return st["box"]

func _accum(node: Node, xf: Transform3D, st: Dictionary) -> void:
	if bool(st.get("skip_art_gear", false)) and node is Node3D:
		var nl := String(node.name).to_lower()
		if (nl == "gear" or nl == "landinggear" or nl == "landing_gear") and _is_articulated_gear_root(node as Node3D):
			return
	var cur := xf
	if node is Node3D:
		cur = xf * (node as Node3D).transform
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var b := mi.get_aabb()
			var p0 := b.position
			var s := b.size
			var pts := [p0, p0 + Vector3(s.x, 0, 0), p0 + Vector3(0, s.y, 0), p0 + Vector3(0, 0, s.z), p0 + Vector3(s.x, s.y, 0), p0 + Vector3(s.x, 0, s.z), p0 + Vector3(0, s.y, s.z), p0 + s]
			for pt in pts:
				var wp: Vector3 = cur * pt
				if not st["has"]:
					st["box"] = AABB(wp, Vector3.ZERO)
					st["has"] = true
				else:
					st["box"] = (st["box"] as AABB).expand(wp)
	for ch in node.get_children():
		_accum(ch, cur, st)
