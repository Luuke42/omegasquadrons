class_name WaterLightningFX
extends Node3D

# High-FPS ocean physics, Gerstner swells, wingtip water-skim wake & spray plumes,
# and realistic Kamino organic forked 3D lightning with direct player strikes (v0.16.3).
# Strictly 7-bit ASCII.

const _SeaSurface := preload("res://scripts/vfx/sea_surface.gd")

const NEAR_SIZE: float = 4800.0
const NEAR_SUBDIV: int = 184
const NEAR_STEP: float = 8.0
const FAR_SIZE: float = 24000.0
const FAR_SUBDIV: int = 16
const MAX_WAKE_POINTS: int = 48
const MAX_BOLT_RIPPLES: int = 16
const MAX_CRASH_GEYSERS: int = 6
const MAX_REFL_FLASHES: int = 12
const SHIP_REFL_SLOTS: int = 2
const SHIP_REFL_TTL: float = 0.35
const BOLT_RIPPLE_DURATION: float = 2.45
const BOLT_PLUME_DURATION: float = 0.68
const CRASH_RIPPLE_DURATION: float = 5.5
const MIRROR_OVERHEAD_WAKE_ALT: float = 52.0
const SPRAY_POOL_SIZE: int = 240
const SKIM_CLEARANCE: float = 6.8
const SKIM_CLEARANCE_STORM: float = 7.4
const SKIM_CLEARANCE_CALM: float = 6.2
const BELLY_SKIM_MIN: float = -2.0
const BELLY_IMPACT_DEPTH: float = -2.2
const STRIKE_DURATION: float = 0.36
const PRECHARGE_DURATION: float = 0.75
const HULL_ARC_DURATION: float = 2.2

# Shared clock synced between CPU sample_wave_height() and GPU u_wave_time.
static var sim_time: float = 0.0
static var _swell: Array = []
static var _swell_kind: int = -1
static var _swell_from: int = 0

# Gerstner parameters MUST match the GLSL constants below identically.
# Format per wave: [dir_x, dir_z, freq_k (TAU/wavelength), amp, speed, q_horiz, phase]
# Kamino sum(amp) = 20.32m (towering 25-35m Episode II storm ocean swells; sum(q*amp*k)=0.5694 < 0.80).
const KAMINO_WAVES: Array = [
	[0.866025, 0.500000, 0.014280, 7.60, 1.08, 1.15, 0.35],
	[0.629320, 0.777146, 0.020601, 5.20, 1.34, 1.12, 1.85],
	[-0.374607, 0.927184, 0.029224, 3.40, 1.62, 1.05, 3.50],
	[0.951057, -0.309017, 0.043332, 2.15, 1.98, 0.98, 4.95],
	[-0.798636, -0.601815, 0.065450, 1.25, 2.45, 0.88, 0.90],
	[0.224951, -0.974370, 0.101342, 0.72, 3.05, 0.78, 2.70],
]

# Scarif sum(amp) = 1.80m (rolling turquoise tropical swells).
const SCARIF_WAVES: Array = [
	[0.860160, 0.510025, 0.042454, 0.82, 1.15, 0.66, 0.20],
	[-0.521985, 0.852955, 0.071399, 0.50, 1.48, 0.62, 1.70],
	[0.240150, -0.970736, 0.130900, 0.30, 1.90, 0.56, 3.30],
	[-0.898431, -0.439115, 0.241661, 0.18, 2.40, 0.50, 4.90],
]

# Narkina 5 sum(amp) = 0.18m (ultra-calm glassy hydro-electric mirror lake, zero watercolor blotches).
const NARKINA_WAVES: Array = [
	[0.920505, 0.390731, 0.028000, 0.075, 0.44, 0.18, 0.30],
	[-0.453990, 0.891007, 0.051000, 0.052, 0.58, 0.16, 1.90],
	[0.342020, -0.939693, 0.092000, 0.033, 0.74, 0.13, 3.60],
	[-0.866025, -0.500000, 0.168000, 0.020, 0.96, 0.10, 5.10],
]

const NEAR_OCEAN_SHADER := """
shader_type spatial;
#ifdef ENGINE_HAZE
render_mode unshaded;
#else
render_mode unshaded, fog_disabled;
#endif

uniform vec3 deep_col : source_color = vec3(0.010, 0.026, 0.040);
uniform vec3 shallow_col : source_color = vec3(0.034, 0.078, 0.100);
uniform vec3 reef_col : source_color = vec3(0.14, 0.78, 0.74);
uniform vec3 foam_col : source_color = vec3(0.68, 0.78, 0.84);
uniform vec3 haze_col : source_color = vec3(0.24, 0.34, 0.44);
uniform vec3 sun_dir = vec3(-0.34, 0.30, -0.89);
uniform float world_size = 5600.0;
uniform float near_extent = 2400.0;
uniform float is_storm = 1.0;
uniform float is_mirror_lake = 0.0;
uniform float is_mon_cala = 0.0;
uniform float u_wave_time = 0.0;
uniform float lightning_boost = 0.0;
uniform vec3 lightning_pos = vec3(0.0, 0.0, 0.0);
uniform float has_wake = 0.0;
uniform float has_bolt_ripples = 0.0;
uniform float has_crash_ripples = 0.0;
uniform float has_spot_pools = 0.0;
uniform float mobile_mode = 0.0;
uniform sampler2D scarif_bathymetry_tex : filter_linear, repeat_disable;
uniform float has_bathymetry = 0.0;
uniform vec2 bathy_center_xz = vec2(0.0, -80.0);
uniform float bathy_size = 4200.0;
uniform vec4 wake_points[48];
uniform vec4 wake_dirs[48];
uniform vec4 bolt_ripples[16];
uniform vec4 bolt_ripple_cols[16];
uniform vec4 crash_ripples[6];
uniform vec4 crash_ripple_meta[6];
uniform vec4 pier_zones[6];
uniform float pier_yaws[6];
uniform vec4 spot_pools[6];
uniform vec4 spot_cols[6];
uniform float has_refl_flashes = 0.0;
uniform vec4 refl_flash_pos[12];
uniform vec4 refl_flash_col[12];
uniform vec3 mirror_zenith_col : source_color = vec3(0.260, 0.312, 0.382);
uniform vec3 mirror_cloud_dark : source_color = vec3(0.315, 0.365, 0.435);
uniform vec3 mirror_cloud_break : source_color = vec3(0.780, 0.822, 0.872);
uniform float mirror_sky_contrast = 1.28;

varying vec3 v_world;
varying vec2 v_base_xz;
varying vec3 v_wave_n;
varying float v_crest;
varying float v_wave_h;
varying float v_edge_taper;

float oc_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float oc_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float a = oc_hash(i);
	float b = oc_hash(i + vec2(1.0, 0.0));
	float c = oc_hash(i + vec2(0.0, 1.0));
	float d = oc_hash(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float oc_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	for (int i = 0; i < 3; i++) {
		v += a * oc_noise(p);
		p = r * p * 2.03 + vec2(7.31, -4.17);
		a *= 0.48;
	}
	return v;
}

float oc_fbm2(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.62 * oc_noise(p);
	p = r * p * 2.03 + vec2(7.31, -4.17);
	v += 0.38 * oc_noise(p);
	return v;
}

float sd_octagon(vec2 p, float r) {
	const vec3 k = vec3(-0.9238795325, 0.3826834323, 0.4142135623);
	p = abs(p);
	p -= 2.0 * min(dot(vec2(k.x, k.y), p), 0.0) * vec2(k.x, k.y);
	p -= 2.0 * min(dot(vec2(-k.x, k.y), p), 0.0) * vec2(-k.x, k.y);
	p -= vec2(clamp(p.x, -k.z * r, k.z * r), r);
	return length(p) * sign(p.y);
}

vec2 eval_rain_layer(vec2 wp, float cell_sz, float t, float seed_off, out float spark) {
	vec2 p = wp / cell_sz;
	vec2 id = floor(p);
	vec2 f = fract(p);
	float h1 = oc_hash(id + vec2(seed_off, seed_off * 1.73));
	float h2 = oc_hash(id * 1.37 + vec2(seed_off * 2.1, -seed_off));
	float h3 = oc_hash(id * 0.79 + vec2(-seed_off * 1.3, seed_off * 0.6));
	vec2 ctr = vec2(0.32 + h1 * 0.36, 0.32 + h2 * 0.36);
	vec2 d = f - ctr;
	float dist = length(d);
	float lt = fract(t * (0.95 + h3 * 0.42) + h1 * 7.13 + h2 * 3.71);
	float r_cur = lt * 0.30;
	float w_ring = mix(0.028, 0.064, lt);
	float rd = (dist - r_cur) / w_ring;
	float env = smoothstep(0.0, 0.08, lt) * (1.0 - lt) * (1.0 - lt) * step(0.16, h3);
	float g = exp(-(rd * rd)) * env;
	spark = g * (1.0 - lt);
	vec2 rdir = d / max(dist, 0.001);
	return rdir * (-rd * g);
}

vec3 eval_andor_sky(vec3 dir, vec3 sdir, float t, vec3 zen_c, vec3 dark_c, vec3 break_c, vec3 hor_c, float contrast_k, out float sun_r_out) {
	float elev = clamp(dir.y, 0.0, 1.0);
	float sun_dot = max(dot(dir, sdir), 0.0);
	vec2 proj = dir.xz / (elev + 0.165);
	vec2 wind_proj = vec2(proj.x * 0.56 + proj.y * 0.24, -proj.x * 0.20 + proj.y * 1.12);
	vec2 drift_hi = vec2(t * 0.010, -t * 0.005);
	vec2 drift_lo = vec2(t * 0.018, -t * 0.009);
	float warp = oc_fbm(wind_proj * 0.28 + drift_hi * 0.65);
	vec2 uv_hi = wind_proj * 0.42 + vec2(warp * 0.92, -warp * 0.60) + drift_hi;
	float hi_deck = oc_fbm(uv_hi);
	vec2 uv_lo = wind_proj * 0.66 + vec2(hi_deck * 0.80, -warp * 0.66) + drift_lo;
	float lo_n = oc_fbm(uv_lo);
	float ridge = 1.0 - abs(2.0 * lo_n - 1.0);
	float storm_field = lo_n * 0.54 + hi_deck * 0.30 + ridge * 0.16;
	float storm_thick = smoothstep(0.30, 0.70, storm_field);
	float deep_belly = smoothstep(0.50, 0.84, storm_field);
	float silver_rift = smoothstep(0.46, 0.16, storm_field);
	float sun_break = pow(sun_dot, 4.2) * (0.28 + 0.72 * silver_rift);
	sun_r_out = sun_break;
	vec3 mid_c = mix(dark_c, break_c, 0.34);
	vec3 rift_sky = mix(mid_c * 1.15, break_c, clamp(0.28 + silver_rift * 0.68 * min(contrast_k, 1.35), 0.0, 1.0));
	vec3 belly_col = mix(dark_c, mid_c, clamp((1.0 - storm_thick) * 0.52 + ridge * 0.22, 0.0, 1.0));
	belly_col = mix(belly_col, zen_c * 0.80, deep_belly * 0.68);
	vec3 col = mix(rift_sky, belly_col, clamp(storm_thick * 0.92, 0.0, 0.96));
	float hor_veil = exp(-pow(elev / 0.048, 1.55));
	col = mix(col, hor_c, clamp(hor_veil * 0.96, 0.0, 0.98));
	return col;
}

void gerstner_accum(vec2 xz, vec2 dir, float k, float amp, float spd, float q, float ph, float t,
		inout vec3 disp, inout vec3 dpdx, inout vec3 dpdz, inout float crest) {
	float theta = k * (dir.x * xz.x + dir.y * xz.y) + spd * t + ph;
	float s = sin(theta);
	float c = cos(theta);
	float ha = q * amp;
	disp.x += dir.x * ha * c;
	disp.z += dir.y * ha * c;
	disp.y += amp * s;
	float qa_k = ha * k;
	float ak = amp * k;
	dpdx.x -= dir.x * dir.x * qa_k * s;
	dpdx.y += dir.x * ak * c;
	dpdx.z -= dir.x * dir.y * qa_k * s;
	dpdz.x -= dir.y * dir.x * qa_k * s;
	dpdz.y += dir.y * ak * c;
	dpdz.z -= dir.y * dir.y * qa_k * s;
	crest += max(s, 0.0) * (qa_k * 1.45 + ak * 0.65);
}

void vertex() {
	vec2 u = VERTEX.xz / max(near_extent, 100.0);
	vec2 warped = sign(u) * (0.17 * abs(u) + 0.83 * u * u) * near_extent;
	VERTEX.xz = warped;
	vec3 base_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 xz = base_w.xz;
	vec3 disp = vec3(0.0);
	vec3 dpdx = vec3(1.0, 0.0, 0.0);
	vec3 dpdz = vec3(0.0, 0.0, 1.0);
	float crest = 0.0;

	if (is_storm > 0.5) {
		gerstner_accum(xz, vec2(0.866025, 0.500000), 0.014280, 7.60, 1.08, 1.15, 0.35, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.629320, 0.777146), 0.020601, 5.20, 1.34, 1.12, 1.85, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.374607, 0.927184), 0.029224, 3.40, 1.62, 1.05, 3.50, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.951057, -0.309017), 0.043332, 2.15, 1.98, 0.98, 4.95, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.798636, -0.601815), 0.065450, 1.25, 2.45, 0.88, 0.90, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.224951, -0.974370), 0.101342, 0.72, 3.05, 0.78, 2.70, u_wave_time, disp, dpdx, dpdz, crest);
	} else if (is_mirror_lake > 0.5) {
		gerstner_accum(xz, vec2(0.920505, 0.390731), 0.028000, 0.075, 0.44, 0.18, 0.30, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.453990, 0.891007), 0.051000, 0.052, 0.58, 0.16, 1.90, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.342020, -0.939693), 0.092000, 0.033, 0.74, 0.13, 3.60, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.866025, -0.500000), 0.168000, 0.020, 0.96, 0.10, 5.10, u_wave_time, disp, dpdx, dpdz, crest);
	} else if (is_mon_cala > 0.5) {
		// Mon Cala: sweeping sunlit planetary ocean swells (2.8m rolling open-sea chop)
		gerstner_accum(xz, vec2(0.860160, 0.510025), 0.026500, 1.38, 1.12, 0.72, 0.20, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.521985, 0.852955), 0.048000, 0.82, 1.44, 0.66, 1.70, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.240150, -0.970736), 0.095000, 0.44, 1.85, 0.60, 3.30, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.898431, -0.439115), 0.175000, 0.24, 2.35, 0.52, 4.90, u_wave_time, disp, dpdx, dpdz, crest);
	} else {
		gerstner_accum(xz, vec2(0.860160, 0.510025), 0.042454, 0.82, 1.15, 0.66, 0.20, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.521985, 0.852955), 0.071399, 0.50, 1.48, 0.62, 1.70, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.240150, -0.970736), 0.130900, 0.30, 1.90, 0.56, 3.30, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.898431, -0.439115), 0.241661, 0.18, 2.40, 0.50, 4.90, u_wave_time, disp, dpdx, dpdz, crest);
	}

	float edge_dist = max(abs(VERTEX.x), abs(VERTEX.z));
	float edge_taper = 1.0 - smoothstep(near_extent * 0.77, near_extent * 0.992, edge_dist);
	VERTEX.x += disp.x * edge_taper;
	VERTEX.z += disp.z * edge_taper;
	VERTEX.y += disp.y * edge_taper;

	vec3 wn = normalize(cross(dpdz, dpdx));
	if (is_storm <= 0.5) {
		wn = normalize(mix(vec3(0.0, 1.0, 0.0), wn, edge_taper));
	}

	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_base_xz = base_w.xz;
	v_wave_n = wn;
	v_crest = crest * edge_taper;
	v_wave_h = disp.y * edge_taper;
	v_edge_taper = edge_taper;
}

void fragment() {
	vec2 wp = v_world.xz;
	vec2 bxz = v_base_xz;
	float cam_dist = length(CAMERA_POSITION_WORLD.xz - wp);
	float detail_atten = exp(-cam_dist * 0.00075);

	// Dual-layer scrolling micro-ripples + mirror-lake crisp wind capillaries & cold-drizzle rain micro-rings!
	vec3 micro_n = vec3(0.0);
	float rain_spark = 0.0;
	if (detail_atten > 0.05) {
		vec2 rwp = is_storm > 0.5 ? (mat2(vec2(0.866, 0.500), vec2(-0.500, 0.866)) * wp) : (is_mirror_lake > 0.5 ? vec2(wp.x * 0.82, wp.y * 1.38) : wp);
		vec2 rp1 = rwp * (is_storm > 0.5 ? 0.048 : (is_mirror_lake > 0.5 ? 0.22 : 0.072)) + vec2(u_wave_time * (is_mirror_lake > 0.5 ? 0.28 : 0.55), -u_wave_time * (is_mirror_lake > 0.5 ? 0.19 : 0.38));
		vec2 rp2 = rwp * (is_storm > 0.5 ? 0.118 : (is_mirror_lake > 0.5 ? 0.54 : 0.16)) + vec2(-u_wave_time * (is_mirror_lake > 0.5 ? 0.36 : 0.82), u_wave_time * (is_mirror_lake > 0.5 ? 0.26 : 0.64));
		float eps1 = mix(0.18, 0.42, 1.0 - detail_atten);
		float eps2 = mix(0.26, 0.58, 1.0 - detail_atten);
		float rn0;
		float rnx;
		float rnz;
		if (mobile_mode > 0.5) {
			rn0 = oc_noise(rp1) * 0.60 + oc_noise(rp2) * 0.40;
			rnx = oc_noise(rp1 + vec2(eps1, 0.0)) * 0.60 + oc_noise(rp2 + vec2(eps2, 0.0)) * 0.40;
			rnz = oc_noise(rp1 + vec2(0.0, eps1)) * 0.60 + oc_noise(rp2 + vec2(0.0, eps2)) * 0.40;
		} else {
			rn0 = oc_fbm2(rp1) * 0.62 + oc_noise(rp2) * 0.38;
			rnx = oc_fbm2(rp1 + vec2(eps1, 0.0)) * 0.62 + oc_noise(rp2 + vec2(eps2, 0.0)) * 0.38;
			rnz = oc_fbm2(rp1 + vec2(0.0, eps1)) * 0.62 + oc_noise(rp2 + vec2(0.0, eps2)) * 0.38;
		}
		float mirror_gust = is_mirror_lake > 0.5 ? (0.28 + 0.72 * smoothstep(0.30, 0.78, oc_fbm2(wp * 0.0032 + vec2(u_wave_time * 0.015, -u_wave_time * 0.010)))) : 1.0;
		float ripple_str = (is_storm > 0.5 ? 1.48 : (is_mirror_lake > 0.5 ? 0.16 * mirror_gust : 1.08)) * detail_atten * detail_atten;
		vec2 g_r = vec2(rn0 - rnx, rn0 - rnz) * ripple_str;
		if (is_storm > 0.5) {
			g_r = mat2(vec2(0.866, -0.500), vec2(0.500, 0.866)) * g_r;
		}
		micro_n = vec3(g_r.x, 0.0, g_r.y);
	}

	// 2-layer tiled procedural cold-drizzle rain-ripple micro-ring field (0.6-1.4m rings within 380m)
	if (is_mirror_lake > 0.5 && cam_dist < 385.0) {
		float rain_atten = (1.0 - smoothstep(135.0, 380.0, cam_dist)) * (1.0 - mobile_mode * 0.55);
		if (rain_atten > 0.01) {
			float sp1 = 0.0;
			float sp2 = 0.0;
			vec2 rn1 = eval_rain_layer(wp, 1.95, u_wave_time, 13.7, sp1);
			vec2 wp_rot = mat2(vec2(0.7986, 0.6018), vec2(-0.6018, 0.7986)) * wp;
			vec2 rn2 = eval_rain_layer(wp_rot, 2.45, u_wave_time + 1.37, 41.3, sp2);
			rn2 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986)) * rn2;
			vec2 r_tot = (rn1 * 0.58 + rn2 * 0.42) * 0.24 * rain_atten;
			micro_n += vec3(r_tot.x, 0.0, r_tot.y);
			rain_spark = clamp((sp1 + sp2) * 0.65 * rain_atten, 0.0, 1.0);
		}
	}

	// Dynamic wake foam rings & bead-free continuous aerodynamic Kelvin V-wakes!
	float wake_foam = 0.0;
	float wake_chop = 0.0;
	vec2 wake_jitter = vec2(0.0);
	float foam_fine = oc_noise(wp * 0.28 + vec2(-u_wave_time * 0.45, u_wave_time * 0.38));
	if (has_wake > 0.5) {
		float wake_n_t = oc_fbm2(wp * 0.16 + vec2(-u_wave_time * 0.6, u_wave_time * 0.45));
		float wake_fine2 = oc_noise(wp * 0.36 + vec2(u_wave_time * 0.42, -u_wave_time * 0.31));
		vec2 wake_slope_sum = vec2(0.0);
		float wake_slope_w = 0.0;
		for (int i = 0; i < 48; i++) {
			vec4 wk = wake_points[i];
			if (wk.w <= 0.01) {
				continue;
			}
			vec2 dvec = wp - wk.xz;
			float d2 = dot(dvec, dvec);
			if (d2 > 2400.0) {
				continue;
			}
			float d = sqrt(d2);
			float age = clamp(1.0 - wk.w, 0.0, 1.0);
			float froth = smoothstep(0.24, 0.80, wake_n_t * 0.66 + foam_fine * 0.34);
			vec4 wd = wake_dirs[i];
			if (is_mirror_lake > 0.5 && wd.z > 0.01) {
				vec2 fdir = wd.xy;
				vec2 rdir = vec2(-fdir.y, fdir.x);
				float along = dot(dvec, fdir);
				float across = dot(dvec, rdir);
				float sp = wd.z;
				// Continuous age interpolation along track eliminates stepped width beads
				float local_age = clamp(age - along * (0.0055 / max(sp, 0.5)), 0.0, 1.0);
				float local_w = clamp(1.0 - local_age, 0.0, 1.0);
				float along_len = mix(22.0, 42.0, local_age) * sp;
				float along_env = exp(-(along * along) / max(along_len * along_len, 16.0));
				float v_half = mix(1.5, 17.8, pow(local_age, 0.88)) * sp;
				float v_w = mix(0.70, 2.00, local_age) * sp;
				float arm_d = abs(abs(across) - v_half) / max(v_w, 0.45);
				float wispy = smoothstep(0.18, 0.84, wake_n_t * 0.58 + wake_fine2 * 0.42);
				float v_arm = exp(-(arm_d * arm_d)) * along_env * local_w * (0.48 + wispy * 0.70);
				float v_half2 = v_half * 0.54;
				float arm_d2 = abs(abs(across) - v_half2) / max(v_w * 1.15, 0.55);
				float v_arm2 = exp(-(arm_d2 * arm_d2)) * along_env * local_w * (0.20 + wispy * 0.38) * (1.0 - local_age * 0.35);
				float ctr_w = mix(1.8, 5.8, local_age) * sp;
				float ctr_f = exp(-(across * across) / max(ctr_w * ctr_w, 2.0)) * along_env * local_w * (0.12 + wake_fine2 * 0.28);
				float loc_foam = clamp(v_arm * 0.86 + v_arm2 * 0.42 + ctr_f * 0.30, 0.0, 0.90);
				wake_foam = max(wake_foam, loc_foam);
				wake_chop = max(wake_chop, clamp(v_arm * 0.78 + v_arm2 * 0.48 + ctr_f * 0.42, 0.0, 1.0));
				float side_sign = across >= 0.0 ? 1.0 : -1.0;
				float v_slope = -((abs(across) - v_half) / max(v_w, 0.45)) * v_arm * 0.34;
				// World-space phase prevents zebra/bead modulation across adjacent wake samples!
				float world_ph = dot(wp, fdir) * 0.28 + abs(across) * 0.42 - u_wave_time * 2.2;
				float cross_rip = sin(world_ph) * 0.09 * along_env * local_w * exp(-(across * across) / max((v_half + 4.0) * (v_half + 4.0), 8.0));
				float sw = along_env * local_w;
				wake_slope_sum += (rdir * (side_sign * v_slope + side_sign * cross_rip) + fdir * (cross_rip * 0.35)) * sw;
				wake_slope_w += sw;
			} else {
				float core_r = mix(is_mirror_lake > 0.5 ? 3.2 : 3.4, is_mirror_lake > 0.5 ? 12.5 : 9.5, age);
				float ring_r = mix(is_mirror_lake > 0.5 ? 4.0 : 3.8, is_mirror_lake > 0.5 ? 24.0 : 18.5, age);
				float ring_w = mix(1.4, 3.8, age);
				float core_f = exp(-(d * d) / (core_r * core_r)) * wk.w * (0.35 + froth * 0.88);
				float rd = (d - ring_r) / ring_w;
				float ring_f = exp(-(rd * rd)) * wk.w * (0.26 + froth * 0.92);
				wake_foam = max(wake_foam, core_f * 1.05 + ring_f * 0.86);
				wake_chop = max(wake_chop, (core_f + ring_f) * 0.75);
				if (is_mirror_lake > 0.5) {
					vec2 rad_n = dvec / max(d, 0.001);
					float sw_r = wk.w * exp(-(rd * rd));
					wake_slope_sum += rad_n * (-rd * 0.28) * sw_r;
					wake_slope_w += sw_r;
				}
			}
		}
		wake_foam = clamp(wake_foam, 0.0, 1.0);
		vec2 avg_slope = wake_slope_sum / max(wake_slope_w, 1.0);
		wake_jitter = vec2(wake_n_t - 0.5, oc_noise(wp * 0.21 + vec2(3.4, -2.2)) - 0.5) * wake_chop * 0.72 + avg_slope;
	}

	// Organic damped laser-bolt & aircraft-crash tsunami water ripples (ZERO vinyl LP bullseyes!)
	float bolt_foam = 0.0;
	vec2 bolt_n_off = vec2(0.0);
	vec3 bolt_glint = vec3(0.0);
	float b_warp_n = (has_bolt_ripples > 0.5 || has_crash_ripples > 0.5) ? oc_fbm2(wp * 0.12 + vec2(u_wave_time * 0.22, -u_wave_time * 0.16)) : 0.5;
	float b_froth = (has_bolt_ripples > 0.5 || has_crash_ripples > 0.5) ? smoothstep(0.28, 0.86, oc_fbm2(wp * 0.26 + vec2(u_wave_time * 0.38, -u_wave_time * 0.31)) * 0.62 + foam_fine * 0.38) : 0.0;
	if (has_bolt_ripples > 0.5) {
		vec2 cam_xz_b = CAMERA_POSITION_WORLD.xz;
		for (int bi = 0; bi < 16; bi++) {
			vec4 br = bolt_ripples[bi];
			if (br.w <= 0.001 || br.w >= 0.999) {
				continue;
			}
			vec2 bdvec = wp - br.xz;
			float bd2 = dot(bdvec, bdvec);
			if (bd2 > 2800.0) {
				continue;
			}
			float bd = sqrt(bd2);
			float age = br.w;
			vec4 bc = bolt_ripple_cols[bi];
			float bstr = bc.a;
			float fade_a = (1.0 - smoothstep(0.42, 1.0, age)) * bstr;
			vec2 brdir = bdvec / max(bd, 0.001);
			// Strong organic radial warp + angular wave breakup kills geometric LP-record circles
			float ang_b = atan(bdvec.y, bdvec.x);
			float ang_brk = 0.52 + 0.48 * oc_noise(vec2(ang_b * 3.6 + float(bi) * 2.13, bd * 0.09 - age * 2.0));
			float bd_org = bd + (b_warp_n - 0.5) * mix(1.8, 5.2, age) + (ang_brk - 0.72) * mix(1.2, 3.6, age);

			// 3 gently damped physical wave crests (~55% softer slope gain than before)
			float r1 = age * 40.0;
			float w1 = mix(1.35, 3.30, age);
			float d1 = (bd_org - r1) / w1;
			float g1 = exp(-(d1 * d1));
			float s1 = -d1 * g1 * 0.58;

			float a2 = max(0.0, age - 0.11);
			float r2 = a2 * 32.0;
			float w2 = mix(1.25, 2.95, a2);
			float d2 = (bd_org - r2) / w2;
			float g2 = exp(-(d2 * d2)) * step(0.11, age) * 0.72;
			float s2 = -d2 * g2 * 0.44;

			float a3 = max(0.0, age - 0.24);
			float r3 = a3 * 25.0;
			float w3 = mix(1.20, 2.65, a3);
			float d3 = (bd_org - r3) / w3;
			float g3 = exp(-(d3 * d3)) * step(0.24, age) * 0.52;
			float s3 = -d3 * g3 * 0.32;

			float slope_sum = (s1 + s2 + s3) * fade_a * ang_brk;
			float cap_mask = smoothstep(r1 + 2.0, max(0.0, r1 - 11.0), bd_org) * smoothstep(0.0, 2.5, bd_org) * (1.0 - smoothstep(0.36, 0.92, age));
			float cap_osc = sin(bd_org * 0.95 - age * 14.0) * 0.09 * cap_mask * bstr * ang_brk;
			bolt_n_off += brdir * (slope_sum * 0.62 + cap_osc * 0.28);

			// Natural silver-white splash crater foam + sparse broken crest froth
			float splash_fade = 1.0 - smoothstep(0.06, 0.58, age);
			float splash_r = mix(2.2, 7.6, clamp(age * 2.1, 0.0, 1.0));
			float center_foam = exp(-(bd * bd) / (splash_r * splash_r)) * splash_fade * (0.46 + 0.66 * b_froth) * bstr;
			float crest_lace = smoothstep(0.36, 0.86, b_froth + (1.0 - age) * 0.18) * ang_brk;
			float ring_foam = (g1 * 0.42 + g2 * 0.22 + g3 * 0.10) * fade_a * crest_lace;
			float loc_bfoam = clamp(center_foam * 1.02 + ring_foam * 0.72, 0.0, 0.90);
			bolt_foam = max(bolt_foam, loc_bfoam);

			// Brief laser steam-core flash strictly gated by physical foam (ZERO pastel saucers!)
			vec2 to_cam_xz = normalize(cam_xz_b - br.xz + vec2(0.0001));
			float glint_env = exp(-age * 11.5) * bstr;
			float core_flash = exp(-(bd * bd) / (mix(2.8, 7.2, age) * mix(2.8, 7.2, age))) * clamp(loc_bfoam * 1.45, 0.0, 1.0);
			float silver_slope = max(0.0, dot(brdir, to_cam_xz) * slope_sum) * 0.24;
			bolt_glint += bc.rgb * core_flash * glint_env * 0.95 + vec3(0.76, 0.84, 0.92) * silver_slope;
		}
	}

	// Long-life aircraft crash tsunami wave rings (5.5s, up to 95m) + lingering whitewater crater foam slick!
	if (has_crash_ripples > 0.5) {
		for (int ci = 0; ci < 6; ci++) {
			vec4 cr = crash_ripples[ci];
			vec4 cm = crash_ripple_meta[ci];
			if (cm.w < 0.5 || cr.w <= 0.001 || cr.w >= 0.999) {
				continue;
			}
			float csc = clamp(cm.x, 0.75, 2.5);
			vec2 cdvec = wp - cr.xz;
			float max_r = 108.0 * min(csc, 1.55);
			float cd2 = dot(cdvec, cdvec);
			if (cd2 > max_r * max_r) {
				continue;
			}
			float cd = sqrt(cd2);
			float cage = cr.w;
			float cfade = 1.0 - smoothstep(0.55, 1.0, cage);
			vec2 crdir = cdvec / max(cd, 0.001);
			float c_ang = atan(cdvec.y, cdvec.x);
			float c_brk = 0.56 + 0.44 * oc_noise(vec2(c_ang * 4.2 + float(ci) * 3.1, cd * 0.06 - cage * 2.5));
			float cd_org = cd + (b_warp_n - 0.5) * mix(2.8, 8.2, cage);

			float tr1 = pow(cage, 0.78) * 95.0 * clamp(csc, 0.85, 1.48);
			float tw1 = mix(2.4, 6.2, cage);
			float td1 = (cd_org - tr1) / tw1;
			float tg1 = exp(-(td1 * td1));
			float ts1 = -td1 * tg1 * 0.68;

			float ca2 = max(0.0, cage - 0.08);
			float tr2 = pow(ca2, 0.78) * 76.0 * clamp(csc, 0.85, 1.48);
			float tw2 = mix(2.1, 5.4, ca2);
			float td2 = (cd_org - tr2) / tw2;
			float tg2 = exp(-(td2 * td2)) * step(0.08, cage) * 0.72;
			float ts2 = -td2 * tg2 * 0.48;

			float ca3 = max(0.0, cage - 0.18);
			float tr3 = pow(ca3, 0.78) * 58.0 * clamp(csc, 0.85, 1.48);
			float tw3 = mix(1.9, 4.8, ca3);
			float td3 = (cd_org - tr3) / tw3;
			float tg3 = exp(-(td3 * td3)) * step(0.18, cage) * 0.50;
			float ts3 = -td3 * tg3 * 0.34;

			bolt_n_off += crdir * (ts1 + ts2 + ts3) * cfade * c_brk * 0.72;

			// Lingering turbulent whitewater crater slick + foamy tsunami leading crest
			float slick_r = mix(7.0, 23.0, pow(cage, 0.48)) * clamp(csc, 0.85, 1.75);
			float slick_fade = 1.0 - smoothstep(0.62, 1.0, cage);
			float slick = exp(-(cd_org * cd_org) / max(slick_r * slick_r, 12.0)) * slick_fade * (0.48 + 0.68 * b_froth);
			float t_crest_f = (tg1 * 0.56 + tg2 * 0.30) * cfade * smoothstep(0.30, 0.84, b_froth) * c_brk;
			bolt_foam = max(bolt_foam, clamp(slick * 1.12 + t_crest_f * 0.86, 0.0, 0.96));
		}
	}

	// True Octagonal Hydro-Intake Whitewater Aprons, 24 Sluice Boils & Intake Suction Ripples (evaluated BEFORE wave_n!)
	float mirror_intake_foam = 0.0;
	float mirror_contact_ao = 0.0;
	vec2 intake_n_off = vec2(0.0);
	if (is_mirror_lake > 0.5) {
		for (int j = 0; j < 6; j++) {
			vec4 pz = pier_zones[j];
			if (pz.w <= 0.5) {
				continue;
			}
			vec2 dv = wp - pz.xy;
			float sc_p = clamp(pz.z / 120.0, 1.0, 2.35);
			float max_d = pz.z + 44.0 * sc_p;
			if (dot(dv, dv) > max_d * max_d) {
				continue;
			}
			float pyaw = pier_yaws[j];
			float cy = cos(pyaw);
			float sy = sin(pyaw);
			// Inverse Godot Y-rotation into prison local XZ frame
			vec2 loc = vec2(dv.x * cy - dv.y * sy, dv.x * sy + dv.y * cy);
			// Align prison flat walls (at 22.5 deg + s*45 deg) to sd_octagon axis faces (0 deg + s*45 deg)
			vec2 oct_p = vec2(loc.x * 0.92387953 + loc.y * 0.38268343, -loc.x * 0.38268343 + loc.y * 0.92387953);
			float r_ap = pz.z * 0.92387953;
			float d_wall = sd_octagon(oct_p, r_ap);
			float d_wall_n = d_wall / sc_p;
			if (d_wall_n > -4.0 && d_wall_n < 36.0) {
				float ang_o = atan(oct_p.y, oct_p.x);
				float sec = mod(ang_o + 0.39269908, 0.78539816) - 0.39269908;
				float u_face = sec / 0.39269908;
				// 3 sluice boil lobes per octagonal face (24 total aligned with grated sluice bays!)
				float sl_ctr = exp(-pow(u_face / 0.21, 2.0));
				float sl_flank = exp(-pow((abs(u_face) - 0.52) / 0.16, 2.0));
				float sluice_lobe = clamp(sl_ctr * 1.12 + sl_flank * 0.94, 0.0, 1.18);

				// Inward-scrolling radial suction foam streaks & turbulent eddies (+u_wave_time moves INTO turbines!)
				float ang_u = ang_o * max(pz.z * 0.12, 8.0);
				float suct_n1 = oc_fbm2(vec2(d_wall_n * 0.20 + u_wave_time * 3.2, ang_u * 0.55));
				float suct_n2 = oc_noise(vec2(d_wall_n * 0.46 + u_wave_time * 4.6, ang_u * 1.25));
				float suct_froth = smoothstep(0.20, 0.78, suct_n1 * 0.58 + suct_n2 * 0.42);

				// Tier 1 (0-4m scaled): Dark wet contact-AO meniscus + dense boiling whitewater lapping all 8 walls & 24 sluices
				float c_ao = (1.0 - smoothstep(-1.0, 4.4, d_wall_n)) * smoothstep(-4.0, -0.4, d_wall_n) * pz.w;
				mirror_contact_ao = max(mirror_contact_ao, c_ao);
				float boil_reach = 4.6 + sluice_lobe * 4.8;
				float boil_core = smoothstep(-3.5, 0.2, d_wall_n) * (1.0 - smoothstep(0.8, boil_reach, d_wall_n)) * (0.44 + 0.62 * sluice_lobe) * (0.52 + 0.48 * suct_froth);

				// Tier 2 (2-18m scaled): Inward-scrolling radial suction foam streaks & turbulent eddies
				float streak_reach = 14.5 + sluice_lobe * 8.2;
				float streak_band = smoothstep(0.2, 2.6, d_wall_n) * (1.0 - smoothstep(4.2, streak_reach, d_wall_n)) * (0.24 + 0.84 * sluice_lobe) * smoothstep(0.26, 0.78, suct_n1 * 0.56 + suct_n2 * 0.44);
				mirror_intake_foam = max(mirror_intake_foam, clamp((boil_core * 1.14 + streak_band * 0.88) * pz.w, 0.0, 1.0));

				// Tier 3 (4-34m scaled): Permanent intake suction normal-perturbation ripples breaking reflections around all 6 bases!
				float rip_env = smoothstep(0.4, 4.2, d_wall_n) * (1.0 - smoothstep(15.0, 34.0, d_wall_n)) * (0.42 + 0.58 * sluice_lobe) * pz.w;
				if (rip_env > 0.005) {
					vec2 rad_d = dv / max(length(dv), 0.001);
					float suct_wave = sin(d_wall_n * 1.15 + u_wave_time * 3.6 + suct_n1 * 3.0) * 0.19 + (suct_n2 - 0.5) * 0.28;
					intake_n_off += rad_d * suct_wave * rip_env;
				}
			}
		}
	}

	vec3 p_disp = vec3(0.0);
	vec3 p_dpdx = vec3(1.0, 0.0, 0.0);
	vec3 p_dpdz = vec3(0.0, 0.0, 1.0);
	float p_crest = 0.0;
	vec3 far_n = vec3(0.0, 1.0, 0.0);
	float far_h = 0.0;
	float far_crest = 0.0;
	if (is_storm > 0.5) {
		gerstner_accum(bxz, vec2(0.866025, 0.500000), 0.014280, 7.60, 1.08, 1.15, 0.35, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.629320, 0.777146), 0.020601, 5.20, 1.34, 1.12, 1.85, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		far_n = normalize(cross(p_dpdz, p_dpdx));
		far_h = p_disp.y;
		far_crest = p_crest;
		gerstner_accum(bxz, vec2(-0.374607, 0.927184), 0.029224, 3.40, 1.62, 1.05, 3.50, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.951057, -0.309017), 0.043332, 2.15, 1.98, 0.98, 4.95, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.798636, -0.601815), 0.065450, 1.25, 2.45, 0.88, 0.90, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.224951, -0.974370), 0.101342, 0.72, 3.05, 0.78, 2.70, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
	} else if (is_mirror_lake > 0.5) {
		gerstner_accum(bxz, vec2(0.920505, 0.390731), 0.028000, 0.075, 0.44, 0.18, 0.30, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.453990, 0.891007), 0.051000, 0.052, 0.58, 0.16, 1.90, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.342020, -0.939693), 0.092000, 0.033, 0.74, 0.13, 3.60, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.866025, -0.500000), 0.168000, 0.020, 0.96, 0.10, 5.10, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
	} else if (is_mon_cala > 0.5) {
		gerstner_accum(bxz, vec2(0.860160, 0.510025), 0.026500, 1.38, 1.12, 0.72, 0.20, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.521985, 0.852955), 0.048000, 0.82, 1.44, 0.66, 1.70, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.240150, -0.970736), 0.095000, 0.44, 1.85, 0.60, 3.30, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.898431, -0.439115), 0.175000, 0.24, 2.35, 0.52, 4.90, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
	} else {
		gerstner_accum(bxz, vec2(0.860160, 0.510025), 0.042454, 0.82, 1.15, 0.66, 0.20, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.521985, 0.852955), 0.071399, 0.50, 1.48, 0.62, 1.70, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.240150, -0.970736), 0.130900, 0.30, 1.90, 0.56, 3.30, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.898431, -0.439115), 0.241661, 0.18, 2.40, 0.50, 4.90, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
	}

	float far_atten = exp(-max(cam_dist - 1600.0, 0.0) * 0.00032);
	vec3 near_n = normalize(cross(p_dpdz, p_dpdx));
	vec3 px_wave_n;
	if (is_storm > 0.5) {
		float dist_n_blend = smoothstep(1400.0, 2300.0, cam_dist);
		near_n = normalize(mix(near_n, normalize(v_wave_n), dist_n_blend * 0.65));
		vec3 far_n_att = normalize(mix(vec3(0.0, 1.0, 0.0), far_n, far_atten));
		px_wave_n = normalize(mix(far_n_att, near_n, v_edge_taper));
	} else {
		px_wave_n = normalize(mix(vec3(0.0, 1.0, 0.0), near_n, v_edge_taper));
	}
	vec3 wave_n = normalize(px_wave_n + micro_n + vec3(wake_jitter.x + bolt_n_off.x + intake_n_off.x, 0.0, wake_jitter.y + bolt_n_off.y + intake_n_off.y));
	float px_crest = p_crest * v_edge_taper;

	vec2 foam_uv = wp * (is_storm > 0.5 ? 0.045 : 0.058) + vec2(u_wave_time * 0.32, -u_wave_time * 0.24);
	float foam_tex = mobile_mode > 0.5 ? oc_fbm2(foam_uv) : oc_fbm(foam_uv);
	float crest_foam = 0.0;
	vec3 base = deep_col;

	if (is_storm > 0.5) {
		float h_eff = v_wave_h + far_h * far_atten * (1.0 - v_edge_taper);
		float h_norm = clamp((h_eff + 15.0) / 30.0, 0.0, 1.0);
		base = mix(deep_col * 0.38, deep_col, smoothstep(0.06, 0.44, h_norm));
		base = mix(base, shallow_col, smoothstep(0.40, 0.88, h_norm));

		// Subsurface emerald-teal backlit glow through upper third of towering storm crests.
		vec3 ld_s = normalize(sun_dir);
		vec3 vw_s = normalize(CAMERA_POSITION_WORLD - v_world);
		float sss_h = smoothstep(0.52, 0.90, h_norm);
		float sss_view = pow(clamp(dot(vw_s, -ld_s + wave_n * 0.58), 0.0, 1.0), 2.2);
		float sss_rim = pow(clamp(1.0 - max(dot(wave_n, vw_s), 0.0), 0.0, 1.0), 1.8) * 0.44;
		float sss = (sss_view * 0.92 + sss_rim) * clamp(sss_h * 0.95 + px_crest * 0.42, 0.0, 1.2) * v_edge_taper;
		base += vec3(0.03, 0.18, 0.24) * sss * (1.0 + lightning_boost * 1.45);

		// Breaking lacy Atlantic slate-white whitecap crests + subtle downwind streaks.
		float foam_micro = oc_noise(wp * 0.52 + vec2(u_wave_time * 0.62, -u_wave_time * 0.48));
		float lacy = foam_tex * 0.48 + foam_fine * 0.32 + foam_micro * 0.20;
		float crest_energy = px_crest * 0.48 + smoothstep(0.68, 0.98, h_norm) * 0.46;
		float foam_veins = smoothstep(0.46, 0.82, lacy);
		float whitecap = smoothstep(0.58, 0.88, crest_energy + lacy * 0.24) * (0.18 + 0.82 * foam_veins);
		float streaks = 0.0;
		if (v_edge_taper > 0.02 && detail_atten > 0.03) {
			vec2 wind_d = vec2(0.82, 0.57);
			vec2 wind_p = vec2(-0.57, 0.82);
			vec2 streak_uv = vec2(dot(wp, wind_d) * 0.012 - u_wave_time * 0.14, dot(wp, wind_p) * 0.068);
			float st_n = mobile_mode > 0.5 ? oc_fbm2(streak_uv) : oc_fbm(streak_uv);
			streaks = smoothstep(0.66, 0.90, st_n + h_norm * 0.18) * 0.22 * smoothstep(0.03, 0.18, detail_atten);
		}
		float near_foam = clamp(whitecap + streaks, 0.0, 1.0);
		float far_whitecap = smoothstep(0.58, 0.88, far_crest * 0.46 + smoothstep(0.68, 0.96, h_norm) * 0.38) * 0.21 * far_atten;
		crest_foam = mix(far_whitecap, near_foam, v_edge_taper);

		// Tipoca City stilt surge foam around the cloning complexes.
		float pier_foam = 0.0;
		for (int j = 0; j < 6; j++) {
			vec4 pz = pier_zones[j];
			if (pz.w <= 0.5) {
				continue;
			}
			float pd = length(wp - pz.xy);
			float inner_r = pz.z * 0.42;
			float outer_r = pz.z * 1.18;
			if (pd < outer_r * 1.15) {
				float ring_in = smoothstep(inner_r * 0.55, inner_r * 1.05, pd);
				float ring_out = 1.0 - smoothstep(inner_r * 0.92, outer_r, pd);
				float core_churn = (1.0 - smoothstep(0.0, inner_r * 0.95, pd)) * 0.65;
				float surge_band = clamp(ring_in * ring_out * 1.50 + core_churn, 0.0, 1.0);
				float turb = smoothstep(0.20, 0.74, lacy + 0.18 * sin(pd * 0.13 - u_wave_time * 2.4));
				float swell_boost = 0.52 + 0.48 * smoothstep(0.22, 0.82, h_norm);
				pier_foam = max(pier_foam, surge_band * turb * swell_boost * pz.w);
			}
		}
		crest_foam = clamp(crest_foam + pier_foam * 0.95 * v_edge_taper, 0.0, 1.0);
		base = mix(base, foam_col * 0.70, crest_foam * 0.72);
	} else if (is_mirror_lake > 0.5) {
		// Narkina 5 (Andor): Cold glassy hydro-electric mirror lake with dark contact-AO meniscus & churning octagonal hydro-intake apron!
		float wind_band = oc_fbm2(vec2(wp.x * 0.0014 + u_wave_time * 0.006, wp.y * 0.0048 - u_wave_time * 0.004));
		base = mix(deep_col, shallow_col, smoothstep(0.28, 0.78, wind_band) * 0.54);
		base *= (1.0 - mirror_contact_ao * 0.52);
		crest_foam = clamp(mirror_intake_foam, 0.0, 1.0);
		base = mix(base, foam_col * 0.96, crest_foam * 0.92);
	} else {
		vec3 water_col = deep_col;
		float shore_foam = 0.0;
		if (has_bathymetry > 0.5) {
			vec2 buv = (wp - bathy_center_xz) / max(1.0, bathy_size) + vec2(0.5);
			float bathy_rad = length(buv - vec2(0.5)) * 2.0;
			float in_map = 1.0 - smoothstep(0.68, 0.96, bathy_rad);
			float b_norm = texture(scarif_bathymetry_tex, clamp(buv, vec2(0.002), vec2(0.998))).r;
			float rel_h = b_norm * 18.0 - 9.0;
			float depth = max(0.0, -rel_h);
			float mid_shelf = (1.0 - smoothstep(2.4, 9.8, depth)) * in_map;
			float lagoon_t = (1.0 - smoothstep(0.25, 5.45, depth + (foam_tex - 0.5) * 0.45)) * in_map;
			water_col = mix(deep_col, shallow_col, mid_shelf);
			water_col = mix(water_col, vec3(0.22, 0.90, 0.82), lagoon_t * 0.88);
			water_col = mix(water_col, vec3(0.52, 0.95, 0.88), (1.0 - smoothstep(0.0, 1.35, depth)) * in_map * 0.48);
			float lacy_s = smoothstep(0.30, 0.78, foam_tex + (1.0 - smoothstep(0.0, 0.65, depth)) * 0.42);
			shore_foam = (1.0 - smoothstep(0.05, 1.45, depth + (foam_tex - 0.5) * 0.55)) * lacy_s * in_map;
		} else if (is_mon_cala > 0.5) {
			// Rich planetary Mon Cala ocean: deep abyssal sapphire trenches, sprawling submerged coral-reef turquoise shelves,
			// organic current bands, lacy breaking whitecaps & backlit emerald wave-crest subsurface glow!
			float trench_n = oc_fbm(wp * 0.00026 + vec2(1.9, -2.3));
			float reef_n = oc_fbm(wp * 0.00072 + vec2(-3.1 + trench_n * 0.65, 2.4 - trench_n * 0.45));
			float current_n = oc_fbm2(vec2(wp.x * 0.0018 + wp.y * 0.0006 - u_wave_time * 0.025, wp.y * 0.0042 - wp.x * 0.0012));
			float abyss_w = smoothstep(0.18, 0.52, trench_n);
			float shoal_w = smoothstep(0.42, 0.78, reef_n) * (0.45 + 0.55 * v_edge_taper);
			float coral_shelf = smoothstep(0.62, 0.88, reef_n * 0.72 + trench_n * 0.28);
			vec3 abyss_col = deep_col * vec3(0.42, 0.58, 0.84);
			water_col = mix(abyss_col, deep_col * 1.18, abyss_w);
			water_col = mix(water_col, shallow_col, shoal_w * 0.86);
			water_col = mix(water_col, reef_col * vec3(0.88, 1.06, 1.02), coral_shelf * 0.62);
			water_col = mix(water_col, shallow_col * 1.24, smoothstep(0.55, 0.90, current_n) * 0.22);
			// Downwind wind-driven sea-foam lanes & breaking crest whitecaps
			vec2 mc_wd = vec2(0.86, 0.51);
			vec2 mc_wp = vec2(-0.51, 0.86);
			float mc_lanes = oc_fbm2(vec2(dot(wp, mc_wd) * 0.009 - u_wave_time * 0.10, dot(wp, mc_wp) * 0.048));
			float lane_foam = smoothstep(0.66, 0.92, mc_lanes + foam_fine * 0.18) * 0.28 * detail_atten;
			shore_foam = lane_foam;
		} else {
			float shoal_n = oc_fbm2(wp * 0.00058 + vec2(2.4, -1.7));
			float shoal_w = smoothstep(0.40, 0.80, shoal_n) * v_edge_taper;
			water_col = mix(deep_col, shallow_col, shoal_w * 0.72);
			water_col = mix(water_col, reef_col, smoothstep(0.64, 0.90, shoal_n) * v_edge_taper * 0.34);
			shore_foam = 0.0;
		}
		float mc_foam_k = is_mon_cala > 0.5 ? 0.64 : (has_bathymetry > 0.5 ? 0.28 : 0.46);
		crest_foam = smoothstep(0.38, 0.80, px_crest * 0.68 + foam_tex * 0.32) * mc_foam_k * v_edge_taper;
		vec3 ld_t = normalize(sun_dir);
		vec3 vw_t = normalize(CAMERA_POSITION_WORLD - v_world);
		float sss_t = pow(clamp(dot(vw_t, -ld_t + wave_n * 0.6), 0.0, 1.0), 2.4) * clamp(px_crest * 0.95, 0.0, 1.0);
		base = water_col + vec3(0.08, 0.54, 0.58) * sss_t * (is_mon_cala > 0.5 ? 0.82 : 0.52);
		base = mix(base, foam_col, clamp(shore_foam * 0.86 + crest_foam, 0.0, 0.95));
	}

	// Blend bright churning white wingtip wake foam & laser/crash impact foam over the water surface.
	float combined_dyn_foam = clamp(max(wake_foam, bolt_foam), 0.0, 1.0);
	vec3 wake_col = mix(vec3(0.76, 0.84, 0.91), vec3(0.94, 0.97, 1.0), combined_dyn_foam);
	if (is_storm > 0.5) {
		wake_col *= (0.86 + lightning_boost * 0.45);
	}
	base = mix(base, wake_col, clamp(combined_dyn_foam * 0.92, 0.0, 0.96));

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float ndv_w = clamp(dot(wave_n, view_w), 0.0, 1.0);
	float fres = pow(1.0 - ndv_w, is_storm > 0.5 ? 3.2 : (is_mirror_lake > 0.5 ? 3.5 : 3.8));

	float spec_pow = is_storm > 0.5 ? mix(42.0, 120.0, detail_atten * v_edge_taper) : (is_mirror_lake > 0.5 ? mix(54.0, 165.0, detail_atten) : 240.0);
	float spec_gain = is_storm > 0.5 ? (1.75 + lightning_boost * 1.45) : (is_mirror_lake > 0.5 ? 0.52 : 4.4);
	float spec = pow(max(dot(wave_n, half_v), 0.0), spec_pow) * spec_gain;
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), is_storm > 0.5 ? 14.0 : (is_mirror_lake > 0.5 ? 14.0 : 22.0)) * (is_storm > 0.5 ? 0.30 : (is_mirror_lake > 0.5 ? 0.13 : 0.36));
	vec3 sun_tint = is_storm > 0.5 ? vec3(0.76, 0.88, 1.0) : (is_mirror_lake > 0.5 ? vec3(0.74, 0.80, 0.88) : vec3(1.0, 0.95, 0.80));

	// Dynamic lightning surface glint radiating outward from strike impact XZ.
	vec3 lt_glint = vec3(0.0);
	if (lightning_boost > 0.01) {
		vec3 to_lt = (lightning_pos + vec3(0.0, 220.0, 0.0)) - v_world;
		float lt_d = length(v_world.xz - lightning_pos.xz);
		vec3 lt_dir = normalize(to_lt);
		vec3 lt_half = normalize(lt_dir + view_w);
		float lt_atten = exp(-lt_d * 0.00145);
		float lt_pool = exp(-lt_d * lt_d / (210.0 * 210.0)) * 0.34;
		float lt_spec = pow(max(dot(wave_n, lt_half), 0.0), 42.0) * 2.4 * lt_atten;
		float lt_sheen = pow(max(dot(wave_n, lt_half), 0.0), 9.0) * 0.38 * lt_atten;
		lt_glint = vec3(0.62, 0.84, 1.0) * (lt_spec + lt_sheen + lt_pool) * lightning_boost;
	}

	float foam_mask = clamp(crest_foam + combined_dyn_foam, 0.0, 1.0);
	if (is_mirror_lake > 0.5) {
		// Mirror-coherent Hebrides storm sky reflection matching ANDOR_SKY_CANOPY_SHADER directly overhead!
		vec3 refl_d = reflect(-view_w, wave_n);
		refl_d.y = abs(refl_d.y);
		float sun_r = 0.0;
		vec3 sky_refl_m = eval_andor_sky(refl_d, ld, u_wave_time, mirror_zenith_col, mirror_cloud_dark, mirror_cloud_break, haze_col, mirror_sky_contrast, sun_r);

		// Shimmering flared octagonal architectural reflections + SOLID sun-occlusion mask (kills glare piercing Facility 5!)
		float prison_refl = 0.0;
		float prison_occ = 0.0;
		float prison_rib_acc = 1.0;
		float prison_deck_glint = 0.0;
		float smoke_refl = 0.0;
		vec2 sun_xz_dir = normalize(ld.xz + vec2(0.0001));
		for (int j = 0; j < 6; j++) {
			vec4 pz = pier_zones[j];
			if (pz.w <= 0.5) {
				continue;
			}
			vec2 cam_to_p = pz.xy - CAMERA_POSITION_WORLD.xz;
			float cdist = max(length(cam_to_p), 1.0);
			vec2 fwd_p = cam_to_p / cdist;
			vec2 rgt_p = vec2(-fwd_p.y, fwd_p.x);
			vec2 rel_p = wp - pz.xy;
			float along_cam = -dot(rel_p, fwd_p);
			// Physical camera-right ripple distortion
			float side_off = dot(rel_p, rgt_p) + dot(wave_n.xz, rgt_p) * 18.0;
			float stretch_len = pz.z * mix(0.85, 2.85, clamp(1.0 - ndv_w * 1.45, 0.0, 1.0));
			if (along_cam > -pz.z * 0.45 && along_cam < stretch_len) {
				float u_len = clamp(along_cam / max(stretch_len, 1.0), 0.0, 1.0);
				// Smooth rippled dark brutalist silhouette (75% softer ribs - zero digital barcode grid!)
				float half_w = pz.z * mix(0.95, 1.14, smoothstep(0.0, 0.78, u_len)) * (1.0 - smoothstep(0.84, 1.0, u_len) * 0.14);
				float col_m = (1.0 - smoothstep(half_w * 0.62, half_w * 1.04, abs(side_off))) * smoothstep(-pz.z * 0.38, pz.z * 0.14, along_cam) * (1.0 - smoothstep(0.12, 1.0, u_len));
				float occ_m = (1.0 - smoothstep(half_w * 0.78, half_w * 1.24, abs(side_off))) * smoothstep(-pz.z * 0.45, pz.z * 0.08, along_cam) * (1.0 - smoothstep(0.55, 1.0, u_len));
				if (col_m * pz.w > prison_refl) {
					prison_refl = col_m * pz.w;
					float soft_rib_x = side_off + wave_n.x * 26.0 + (foam_tex - 0.5) * 14.0;
					prison_rib_acc = 0.955 + 0.045 * cos(soft_rib_x * (6.283185 / max(pz.z * 0.28, 12.0)));
					float parapet_band = exp(-pow((u_len - 0.66) / 0.14, 2.0));
					prison_deck_glint = parapet_band * col_m * pz.w * 0.14;
				}
				prison_occ = max(prison_occ, occ_m * pz.w);
			}
			// Extended frontal reflection-lane sun occlusion so bright sun path never cuts through dark prison reflection!
			float occ_ext_len = pz.z * 3.1;
			if (along_cam > -pz.z * 0.45 && along_cam < occ_ext_len) {
				float oe_u = clamp(along_cam / max(occ_ext_len, 1.0), 0.0, 1.0);
				float oe_w = pz.z * mix(1.08, 1.32, oe_u);
				float oe_m = (1.0 - smoothstep(oe_w * 0.62, oe_w * 1.15, abs(side_off))) * smoothstep(-pz.z * 0.45, pz.z * 0.05, along_cam) * (1.0 - smoothstep(0.45, 1.0, oe_u));
				prison_occ = max(prison_occ, oe_m * pz.w);
			}
			// Direct cast sun shadow behind the 34m brutalist wall along -sun_dir.xz
			float along_sun = -dot(rel_p, sun_xz_dir);
			float across_sun = abs(dot(rel_p, vec2(-sun_xz_dir.y, sun_xz_dir.x)));
			if (along_sun > -pz.z * 0.4 && along_sun < pz.z * 2.2) {
				float su_occ = (1.0 - smoothstep(pz.z * 0.72, pz.z * 1.12, across_sun)) * (1.0 - smoothstep(pz.z * 0.9, pz.z * 2.15, along_sun));
				prison_occ = max(prison_occ, su_occ * pz.w);
			}
			// Soft reflected charcoal smoke plume streak drifting slightly downwind (+X, -Z) for smoking prisons (j < 3)
			if (j < 3) {
				vec2 sm_center = pz.xy + vec2(44.0, -32.0);
				vec2 rel_sm = wp - sm_center;
				float sm_along = -dot(rel_sm, fwd_p);
				float sm_side = dot(rel_sm, rgt_p) + dot(wave_n.xz, rgt_p) * 24.0;
				float sm_len = pz.z * 6.0;
				if (sm_along > 0.0 && sm_along < sm_len) {
					float su = sm_along / sm_len;
					float sw = pz.z * mix(0.45, 1.02, su);
					float sm_m = (1.0 - smoothstep(sw * 0.22, sw, abs(sm_side))) * (1.0 - smoothstep(0.08, 1.0, su));
					smoke_refl = max(smoke_refl, sm_m * 0.42 * pz.w);
				}
			}
		}

		float sun_occ_k = 1.0 - clamp(prison_occ, 0.0, 1.0) * 0.92;
		sky_refl_m += mirror_cloud_break * sun_r * 0.20 * sun_occ_k;
		vec3 dark_refl_col = vec3(0.055, 0.070, 0.090) * prison_rib_acc;
		dark_refl_col += vec3(0.32, 0.46, 0.58) * prison_deck_glint * 0.48;
		sky_refl_m = mix(sky_refl_m, dark_refl_col, clamp(prison_refl * 0.88 + smoke_refl * 0.46, 0.0, 0.92));

		float lane_calm = 1.0 - smoothstep(0.28, 0.82, oc_fbm2(wp * 0.0024 + vec2(3.1, -1.7)));
		float refl_w = clamp(0.18 + 0.78 * fres + lane_calm * 0.12 * (1.0 - ndv_w), 0.18, 0.94);
		float slope_m = 0.76 + 0.26 * clamp(dot(wave_n, ld), 0.0, 1.0);
		base *= slope_m;
		// Strong reflection suppression (0.92) keeps hydro-intake whitewater crisp even at grazing angles!
		base = mix(base, sky_refl_m, refl_w * (1.0 - foam_mask * 0.92));
		base += sun_tint * (spec + spec_broad) * sun_occ_k * (1.0 - foam_mask * 0.85) + bolt_glint;
		base += vec3(0.62, 0.70, 0.80) * rain_spark * 0.16 * (1.0 - foam_mask * 0.7) * sun_occ_k;

		// Subtle feathered sweeping searchlight wet-rippled lake pools (55% softer, stronger wave breakup!)
		if (has_spot_pools > 0.5) {
			for (int si = 0; si < 6; si++) {
				vec4 sp_p = spot_pools[si];
				if (sp_p.w <= 0.01) {
					continue;
				}
				vec2 sdv = wp - sp_p.xy;
				float max_sr = sp_p.z * 3.1;
				if (dot(sdv, sdv) > max_sr * max_sr) {
					continue;
				}
				vec4 sp_c = spot_cols[si];
				float cs = cos(sp_c.a);
				float sn = sin(sp_c.a);
				vec2 sloc = vec2(sdv.x * cs + sdv.y * sn, -sdv.x * sn + sdv.y * cs);
				// Wide feathered grazing ellipse broken up organically by surface ripples!
				vec2 ellip = vec2(sloc.x / max(sp_p.z * 2.15, 6.0), sloc.y / max(sp_p.z * 1.25, 6.0));
				ellip += wave_n.xz * 0.72;
				float er2 = dot(ellip, ellip);
				float pool_k = exp(-er2 * 1.25) * sp_p.w * 0.44;
				float rip_n = oc_fbm2(wp * 0.085 + vec2(u_wave_time * 0.24, -u_wave_time * 0.18));
				float rip_catch = 0.34 + 0.66 * smoothstep(0.24, 0.82, rip_n + dot(wave_n.xz, vec2(cs, sn)) * 3.4);
				base += sp_c.rgb * pool_k * (0.28 + 0.46 * fres + 0.42 * rip_catch) * (1.0 - foam_mask * 0.32);
			}
		}
	} else {
		float fres_w = is_storm > 0.5 ? 0.58 : 0.42;
		vec3 sky_refl = is_storm > 0.5
			? (haze_col * (1.0 + lightning_boost * 0.52))
			: mix(deep_col * 1.48, haze_col * 0.68, 0.50);
		float slope_lit = is_storm > 0.5 ? (0.48 + 0.64 * clamp(dot(wave_n, ld) * 0.5 + 0.5, 0.0, 1.0)) : (0.68 + 0.42 * clamp(dot(wave_n, ld), 0.0, 1.0));
		base *= slope_lit;
		base = mix(base, sky_refl, fres * fres_w * (1.0 - foam_mask * 0.55));
		base += sun_tint * (spec + spec_broad) * (1.0 - combined_dyn_foam * 0.5) + lt_glint + bolt_glint;
	}

	// Real-Time Dynamic Water Reflections for Explosions, Blaster Bolts & Low-Flying Ships (Pillar 4A)
	if (has_refl_flashes > 0.5) {
		int max_rf = mobile_mode > 0.5 ? 4 : 12;
		vec3 dyn_refl_accum = vec3(0.0);
		vec2 v_fwd_xz = v_world.xz - CAMERA_POSITION_WORLD.xz;
		float v_fwd_len = max(length(v_fwd_xz), 0.001);
		vec2 fwd_xz = v_fwd_xz / v_fwd_len;
		vec2 rgt_xz = vec2(-fwd_xz.y, fwd_xz.x);
		vec3 t_rgt = normalize(vec3(rgt_xz.x, -dot(wave_n.xz, rgt_xz) / max(wave_n.y, 0.25), rgt_xz.y));
		vec3 t_fwd = normalize(cross(wave_n, t_rgt));
		// Physical dielectric Fresnel: dark at steep incidence, vivid mirror surge at grazing angles
		float f_graz = (is_mirror_lake > 0.5 ? 0.10 : 0.06) + (is_mirror_lake > 0.5 ? 0.90 : 0.94) * pow(1.0 - ndv_w, 3.0);
		float r_var = clamp(foam_mask * 0.52 + (1.0 - detail_atten) * 0.34, 0.0, 1.0);
		// Biome-calibrated GGX roughness: razor-crisp mirror columns on Narkina V, sparkling Scarif, glossy wet Kamino swells
		float base_ax = is_mirror_lake > 0.5 ? mix(0.048, 0.095, r_var) : (is_storm > 0.5 ? mix(0.135, 0.215, r_var) : mix(0.115, 0.185, r_var));
		float base_ay = is_mirror_lake > 0.5 ? mix(0.115, 0.195, r_var) : (is_storm > 0.5 ? mix(0.170, 0.255, r_var) : mix(0.150, 0.235, r_var));
		float reach_mul = is_mirror_lake > 0.5 ? 6.8 : (is_storm > 0.5 ? 3.8 : 4.6);
		float atten_mul = is_mirror_lake > 0.5 ? 1.85 : (is_storm > 0.5 ? 1.20 : 1.45);
		// Fine capillary ripple chop slices Narkina V reflection columns into sparkling liquid ribbons
		float cap_chop = is_mirror_lake > 0.5 ? (0.72 + 0.42 * smoothstep(0.22, 0.84, oc_fbm2(wp * vec2(0.14, 0.42) + vec2(u_wave_time * 0.45, -u_wave_time * 0.32)) + dot(wave_n.xz, fwd_xz) * 4.5)) : 1.0;

		for (int ri = 0; ri < 12; ri++) {
			if (ri >= max_rf) {
				break;
			}
			vec4 rc = refl_flash_col[ri];
			if (rc.a <= 0.004) {
				continue;
			}
			vec4 rp = refl_flash_pos[ri];
			float rad = max(rp.w, 14.0);
			vec2 to_l_xz = rp.xz - v_world.xz;
			float horiz_d2 = dot(to_l_xz, to_l_xz);
			float max_r = rad * reach_mul;
			if (horiz_d2 > max_r * max_r) {
				continue;
			}
			float horiz_d = sqrt(horiz_d2);
			float h_above = max(rp.y - v_world.y, 2.2);
			vec3 to_l = vec3(to_l_xz.x, h_above, to_l_xz.y);
			float dist3 = length(to_l);
			vec3 L = to_l / max(dist3, 0.001);
			vec3 H = normalize(L + view_w);

			float ndh_raw = dot(wave_n, H);
			float h_n = max(ndh_raw, 0.0001);
			float h_x = dot(t_rgt, H);
			float h_y = dot(t_fwd, H);
			float ndl = dot(wave_n, L);
			float front_vis = smoothstep(is_storm > 0.5 ? 0.02 : -0.06, is_storm > 0.5 ? 0.28 : 0.16, ndl) * smoothstep(0.0, 0.05, ndh_raw);

			float src_w = mix(0.78, 1.24, clamp(rad / 240.0, 0.0, 1.0));
			float ax = clamp(base_ax * src_w, 0.038, 0.28);
			float ay = clamp(base_ay * src_w, 0.075, 0.34);
			float term1 = (h_x * h_x) / (ax * ax) + (h_y * h_y) / (ay * ay) + h_n * h_n;
			float ggx_core = (1.0 / max(term1 * term1, 0.0001)) * (0.40 / pow(max(ax * ay, 0.002), 0.34));

			// Tight secondary glint halo (strictly capped roughness so storm swells stay dark obsidian!)
			float ax2 = min(ax * 1.62, 0.36);
			float ay2 = min(ay * 1.72, 0.42);
			float term2 = (h_x * h_x) / (ax2 * ax2) + (h_y * h_y) / (ay2 * ay2) + h_n * h_n;
			float ggx_sheen = (1.0 / max(term2 * term2, 0.0001)) * (0.065 / pow(max(ax2 * ay2, 0.004), 0.32));

			float d_norm = dist3 / max(rad * atten_mul, 24.0);
			float win_fade = 1.0 - smoothstep(max_r * 0.58, max_r, horiz_d);
			float spec_atten = (1.0 / (1.0 + d_norm * d_norm * 1.35)) * win_fade;
			float spec_k = (ggx_core * cap_chop + ggx_sheen) * f_graz * spec_atten * front_vis * (1.0 - foam_mask * 0.68);

			// Tight localized diffuse water & whitewater illumination directly underneath blasts (zero pastel wash!)
			float glow_r = rad * (is_mirror_lake > 0.5 ? 0.26 : (is_storm > 0.5 ? 0.34 : 0.30));
			float fireball_glow = exp(-(horiz_d2 + h_above * h_above * 0.75) / max(glow_r * glow_r, 48.0));
			float wave_catch = is_storm > 0.5 ? pow(max(ndl, 0.0), 1.65) : (0.28 + 0.72 * max(ndl, 0.0));
			float glow_base = is_mirror_lake > 0.5 ? 0.055 : (is_storm > 0.5 ? 0.075 : 0.085);
			float glow_k = fireball_glow * wave_catch * mix(glow_base, 0.44, foam_mask);

			vec3 l_hdr = rc.rgb * rc.a;
			dyn_refl_accum += l_hdr * (spec_k + glow_k);
		}
		// Hue-preserving luminance soft-knee keeps crimson/green/cyan/orange reflections vivid when multiple lights overlap
		float refl_peak = max(dyn_refl_accum.r, max(dyn_refl_accum.g, dyn_refl_accum.b));
		float refl_scale = 1.0 / (1.0 + refl_peak * (is_storm > 0.5 ? 0.36 : 0.24));
		base += dyn_refl_accum * refl_scale;
	}

	float horiz_blend = smoothstep(900.0, 3200.0, cam_dist);
	float near_mist = (1.0 - exp(-cam_dist * 0.00024)) * 0.42;
	float exp_fog = is_storm > 0.5 ? clamp(mix(near_mist, 1.0, horiz_blend), 0.0, 1.0) : (is_mirror_lake > 0.5 ? smoothstep(3000.0, 11800.0, cam_dist) : (smoothstep(2400.0, 11800.0, cam_dist) * 0.72));
	float sun_mie = is_storm > 0.5 ? pow(max(dot(-view_w, ld), 0.0), 3.6) * 0.065 * (1.0 - horiz_blend * 0.75) : 0.0;
	vec3 fog_c = is_storm > 0.5
		? (mix(deep_col * 1.25, haze_col * 0.62, 0.68) * (1.0 + lightning_boost * 0.16) + sun_tint * sun_mie)
		: (is_mirror_lake > 0.5 ? haze_col : mix(deep_col * 1.38, haze_col * 0.48, 0.46));
#ifdef ENGINE_HAZE
	// The environment adds the haze; only a stormy sea carries extra spray in the air above the swell
	vec3 ocean_out = is_storm > 0.5 ? mix(base, haze_col, horiz_blend * 0.55) : base;
#else
	vec3 ocean_out = mix(base, fog_c, clamp(exp_fog, 0.0, 1.0));
#endif
	// Seamless high-altitude cloud-deck mist dissolve (zero impact on surface <= 460m; eliminates hard ocean edge!)
	float alt_cloud_k = smoothstep(460.0, 880.0, CAMERA_POSITION_WORLD.y);
	if (alt_cloud_k > 0.005) {
		float far_diss = smoothstep(1400.0, 4800.0, cam_dist);
		float edge_rim = smoothstep(3200.0, 5600.0, cam_dist);
		float veil_k = clamp(max(max(alt_cloud_k * (0.28 + 0.72 * far_diss), edge_rim * smoothstep(460.0, 620.0, CAMERA_POSITION_WORLD.y) * 0.96), smoothstep(785.0, 950.0, CAMERA_POSITION_WORLD.y) * 0.97), 0.0, 0.985);
		vec3 deck_c = mix(haze_col * 1.04, vec3(0.86, 0.93, 0.97), is_storm > 0.5 ? 0.22 : (is_mirror_lake > 0.5 ? 0.16 : 0.54));
		ocean_out = mix(ocean_out, deck_c, veil_k);
	}
	ALBEDO = ocean_out;
}
"""

const FAR_OCEAN_SHADER := """
shader_type spatial;
#ifdef ENGINE_HAZE
render_mode unshaded;
#else
render_mode unshaded, fog_disabled;
#endif

uniform vec3 deep_col : source_color = vec3(0.010, 0.026, 0.040);
uniform vec3 shallow_col : source_color = vec3(0.034, 0.078, 0.100);
uniform vec3 reef_col : source_color = vec3(0.14, 0.78, 0.74);
uniform vec3 foam_col : source_color = vec3(0.68, 0.78, 0.84);
uniform vec3 haze_col : source_color = vec3(0.24, 0.34, 0.44);
uniform vec3 sun_dir = vec3(-0.34, 0.30, -0.89);
uniform float world_size = 5600.0;
uniform float near_extent = 2400.0;
uniform float is_storm = 1.0;
uniform float is_mirror_lake = 0.0;
uniform float is_mon_cala = 0.0;
uniform float u_wave_time = 0.0;
uniform float lightning_boost = 0.0;
uniform vec2 near_center_xz = vec2(0.0, 0.0);
uniform float near_half_size = 2396.0;
uniform vec3 mirror_zenith_col : source_color = vec3(0.260, 0.312, 0.382);
uniform vec3 mirror_cloud_dark : source_color = vec3(0.315, 0.365, 0.435);
uniform vec3 mirror_cloud_break : source_color = vec3(0.780, 0.822, 0.872);
uniform float mirror_sky_contrast = 1.28;

varying vec3 v_world;

float fc_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float fc_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float a = fc_hash(i);
	float b = fc_hash(i + vec2(1.0, 0.0));
	float c = fc_hash(i + vec2(0.0, 1.0));
	float d = fc_hash(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fc_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	for (int i = 0; i < 3; i++) {
		v += a * fc_noise(p);
		p = r * p * 2.03 + vec2(7.31, -4.17);
		a *= 0.48;
	}
	return v;
}

vec3 eval_andor_sky_far(vec3 dir, vec3 sdir, float t, vec3 zen_c, vec3 dark_c, vec3 break_c, vec3 hor_c, float contrast_k) {
	float elev = clamp(dir.y, 0.0, 1.0);
	float sun_dot = max(dot(dir, sdir), 0.0);
	vec2 proj = dir.xz / (elev + 0.165);
	vec2 wind_proj = vec2(proj.x * 0.56 + proj.y * 0.24, -proj.x * 0.20 + proj.y * 1.12);
	vec2 drift_hi = vec2(t * 0.010, -t * 0.005);
	vec2 drift_lo = vec2(t * 0.018, -t * 0.009);
	float warp = fc_fbm(wind_proj * 0.28 + drift_hi * 0.65);
	vec2 uv_hi = wind_proj * 0.42 + vec2(warp * 0.92, -warp * 0.60) + drift_hi;
	float hi_deck = fc_fbm(uv_hi);
	vec2 uv_lo = wind_proj * 0.66 + vec2(hi_deck * 0.80, -warp * 0.66) + drift_lo;
	float lo_n = fc_fbm(uv_lo);
	float ridge = 1.0 - abs(2.0 * lo_n - 1.0);
	float storm_field = lo_n * 0.54 + hi_deck * 0.30 + ridge * 0.16;
	float storm_thick = smoothstep(0.30, 0.70, storm_field);
	float deep_belly = smoothstep(0.50, 0.84, storm_field);
	float silver_rift = smoothstep(0.46, 0.16, storm_field);
	float sun_break = pow(sun_dot, 4.2) * (0.28 + 0.72 * silver_rift);
	vec3 mid_c = mix(dark_c, break_c, 0.34);
	vec3 rift_sky = mix(mid_c * 1.15, break_c, clamp(0.28 + silver_rift * 0.68 * min(contrast_k, 1.35), 0.0, 1.0));
	vec3 belly_col = mix(dark_c, mid_c, clamp((1.0 - storm_thick) * 0.52 + ridge * 0.22, 0.0, 1.0));
	belly_col = mix(belly_col, zen_c * 0.80, deep_belly * 0.68);
	vec3 col = mix(rift_sky, belly_col, clamp(storm_thick * 0.92, 0.0, 0.96));
	col += break_c * sun_break * 0.20;
	float hor_veil = exp(-pow(elev / 0.048, 1.55));
	col = mix(col, hor_c, clamp(hor_veil * 0.96, 0.0, 0.98));
	return col;
}

void gerstner_accum(vec2 xz, vec2 dir, float k, float amp, float spd, float q, float ph, float t,
		inout vec3 disp, inout vec3 dpdx, inout vec3 dpdz, inout float crest) {
	float theta = k * (dir.x * xz.x + dir.y * xz.y) + spd * t + ph;
	float s = sin(theta);
	float c = cos(theta);
	float ha = q * amp;
	disp.x += dir.x * ha * c;
	disp.z += dir.y * ha * c;
	disp.y += amp * s;
	float qa_k = ha * k;
	float ak = amp * k;
	dpdx.x -= dir.x * dir.x * qa_k * s;
	dpdx.y += dir.x * ak * c;
	dpdx.z -= dir.x * dir.y * qa_k * s;
	dpdz.x -= dir.y * dir.x * qa_k * s;
	dpdz.y += dir.y * ak * c;
	dpdz.z -= dir.y * dir.y * qa_k * s;
	crest += max(s, 0.0) * (qa_k * 1.45 + ak * 0.65);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 rel = abs(v_world.xz - near_center_xz);
	if (max(rel.x, rel.y) < near_half_size) {
		discard;
	}
	vec2 wp = v_world.xz;
	float cam_dist = length(CAMERA_POSITION_WORLD.xz - wp);
	vec3 wave_n = vec3(0.0, 1.0, 0.0);
	vec3 base = deep_col;
	float crest_foam = 0.0;

	if (is_storm > 0.5) {
		vec3 f_disp = vec3(0.0);
		vec3 f_dpdx = vec3(1.0, 0.0, 0.0);
		vec3 f_dpdz = vec3(0.0, 0.0, 1.0);
		float f_crest = 0.0;
		gerstner_accum(wp, vec2(0.866025, 0.500000), 0.014280, 7.60, 1.08, 1.15, 0.35, u_wave_time, f_disp, f_dpdx, f_dpdz, f_crest);
		gerstner_accum(wp, vec2(0.629320, 0.777146), 0.020601, 5.20, 1.34, 1.12, 1.85, u_wave_time, f_disp, f_dpdx, f_dpdz, f_crest);
		float far_atten = exp(-max(cam_dist - 1600.0, 0.0) * 0.00032);
		vec3 far_n = normalize(cross(f_dpdz, f_dpdx));
		wave_n = normalize(mix(vec3(0.0, 1.0, 0.0), far_n, far_atten));
		float h_norm = clamp((f_disp.y * far_atten + 15.0) / 30.0, 0.0, 1.0);
		base = mix(deep_col * 0.38, deep_col, smoothstep(0.06, 0.44, h_norm));
		base = mix(base, shallow_col, smoothstep(0.40, 0.88, h_norm));
		crest_foam = smoothstep(0.58, 0.88, f_crest * 0.48 + smoothstep(0.66, 0.94, h_norm) * 0.40) * 0.24 * far_atten;
		base = mix(base, foam_col * 0.70, crest_foam * 0.72);
	} else {
		float atten = exp(-cam_dist * 0.00055);
		float s1 = sin(wp.x * 0.014 + wp.y * 0.009 + u_wave_time * 0.7);
		float s2 = cos(-wp.x * 0.011 + wp.y * 0.017 + u_wave_time * 0.9);
		float amp_f = is_mirror_lake > 0.5 ? 0.014 : 0.045;
		wave_n = normalize(vec3(s1 * amp_f * atten, 1.0, s2 * amp_f * atten));
		base = deep_col;
	}

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float ndv_f = clamp(dot(wave_n, view_w), 0.0, 1.0);
	float fres = pow(1.0 - ndv_f, is_storm > 0.5 ? 3.2 : (is_mirror_lake > 0.5 ? 3.5 : 3.8));
	float spec_pow = is_storm > 0.5 ? 42.0 : (is_mirror_lake > 0.5 ? 54.0 : 240.0);
	float spec_gain = is_storm > 0.5 ? (1.75 + lightning_boost * 1.45) : (is_mirror_lake > 0.5 ? 0.46 : 4.4);
	float spec = pow(max(dot(wave_n, half_v), 0.0), spec_pow) * spec_gain;
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), is_storm > 0.5 ? 14.0 : (is_mirror_lake > 0.5 ? 14.0 : 22.0)) * (is_storm > 0.5 ? 0.30 : (is_mirror_lake > 0.5 ? 0.11 : 0.36));
	vec3 sun_tint = is_storm > 0.5 ? vec3(0.76, 0.88, 1.0) : (is_mirror_lake > 0.5 ? vec3(0.74, 0.80, 0.88) : vec3(1.0, 0.95, 0.80));
	float fres_w = is_storm > 0.5 ? 0.58 : (is_mirror_lake > 0.5 ? 0.82 : 0.42);
	vec3 sky_refl;
	if (is_storm > 0.5) {
		sky_refl = haze_col * (1.0 + lightning_boost * 0.52);
	} else if (is_mirror_lake > 0.5) {
		vec3 refl_f = reflect(-view_w, wave_n);
		refl_f.y = abs(refl_f.y);
		sky_refl = eval_andor_sky_far(refl_f, ld, u_wave_time, mirror_zenith_col, mirror_cloud_dark, mirror_cloud_break, haze_col, mirror_sky_contrast);
	} else {
		sky_refl = mix(deep_col * 1.48, haze_col * 0.68, 0.50);
	}
	float slope_lit = is_storm > 0.5 ? (0.48 + 0.64 * clamp(dot(wave_n, ld) * 0.5 + 0.5, 0.0, 1.0)) : (0.76 + 0.26 * clamp(dot(wave_n, ld), 0.0, 1.0));
	base *= slope_lit;
	base = mix(base, sky_refl, clamp((is_mirror_lake > 0.5 ? 0.18 : 0.0) + fres * fres_w, 0.0, 0.94) * (1.0 - crest_foam * 0.55));
	base += sun_tint * (spec + spec_broad);
	if (is_storm > 0.5 && lightning_boost > 0.01) {
		float lt_sheen = pow(max(dot(wave_n, half_v), 0.0), 10.0) * 0.42 * exp(-cam_dist * 0.00045);
		base += vec3(0.62, 0.84, 1.0) * lt_sheen * lightning_boost;
	}

	float horiz_blend = smoothstep(900.0, 3200.0, cam_dist);
	float near_mist = (1.0 - exp(-cam_dist * 0.00024)) * 0.42;
	float exp_fog = is_storm > 0.5 ? clamp(mix(near_mist, 1.0, horiz_blend), 0.0, 1.0) : (is_mirror_lake > 0.5 ? smoothstep(3000.0, 11800.0, cam_dist) : (smoothstep(2400.0, 11800.0, cam_dist) * 0.72));
	float sun_mie = is_storm > 0.5 ? pow(max(dot(-view_w, ld), 0.0), 3.6) * 0.065 * (1.0 - horiz_blend * 0.75) : 0.0;
	vec3 fog_c = is_storm > 0.5
		? (mix(deep_col * 1.25, haze_col * 0.62, 0.68) * (1.0 + lightning_boost * 0.16) + sun_tint * sun_mie)
		: (is_mirror_lake > 0.5 ? haze_col : mix(deep_col * 1.38, haze_col * 0.48, 0.46));
#ifdef ENGINE_HAZE
	// The environment adds the haze; only a stormy sea carries extra spray in the air above the swell
	vec3 ocean_out = is_storm > 0.5 ? mix(base, haze_col, horiz_blend * 0.55) : base;
#else
	vec3 ocean_out = mix(base, fog_c, clamp(exp_fog, 0.0, 1.0));
#endif
	// Seamless high-altitude cloud-deck mist dissolve (zero impact on surface <= 460m; eliminates hard ocean edge!)
	float alt_cloud_k = smoothstep(460.0, 880.0, CAMERA_POSITION_WORLD.y);
	if (alt_cloud_k > 0.005) {
		float far_diss = smoothstep(1400.0, 4800.0, cam_dist);
		float edge_rim = smoothstep(3200.0, 5600.0, cam_dist);
		float veil_k = clamp(max(max(alt_cloud_k * (0.28 + 0.72 * far_diss), edge_rim * smoothstep(460.0, 620.0, CAMERA_POSITION_WORLD.y) * 0.96), smoothstep(785.0, 950.0, CAMERA_POSITION_WORLD.y) * 0.97), 0.0, 0.985);
		vec3 deck_c = mix(haze_col * 1.04, vec3(0.86, 0.93, 0.97), is_storm > 0.5 ? 0.22 : (is_mirror_lake > 0.5 ? 0.16 : 0.54));
		ocean_out = mix(ocean_out, deck_c, veil_k);
	}
	ALBEDO = ocean_out;
}
"""

const SPRAY_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

varying vec4 v_custom;
varying vec4 v_col;
varying float v_cam_dist;

float sp_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float sp_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(sp_hash(i), sp_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(sp_hash(i + vec2(0.0, 1.0)), sp_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float sp_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.55;
	for (int i = 0; i < 3; i++) {
		v += a * sp_noise(p);
		p = p * 2.12 + vec2(3.1, -2.7);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_col = COLOR;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float rot = INSTANCE_CUSTOM.y;
	float c = cos(rot);
	float s = sin(rot);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	v_cam_dist = dist;
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * c + up_w * s, 0.0),
		vec4(-right_w * s + up_w * c, 0.0),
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
	float life = clamp(v_custom.x, 0.0, 1.0);
	float seed = v_custom.z;
	float alpha_gain = v_custom.w;
	float n = sp_fbm(p * 2.3 + vec2(seed * 1.7, seed * 0.9 - life * 0.8));
	float n_fine = sp_noise(p * 5.6 + vec2(-seed * 0.6, seed * 1.3));
	float billow = n * 0.68 + n_fine * 0.32;
	float outer = exp(-r * r * 6.4) * (1.0 - smoothstep(0.36, 0.86, r));
	float radial = (1.0 - smoothstep(0.14, 0.84, r + (0.44 - billow) * 0.42)) * outer;
	float env = sin(clamp(life, 0.0, 1.0) * 3.14159265);
	float fade = mix(1.0, env, smoothstep(0.0, 0.25, life)) * (1.0 - smoothstep(0.62, 1.0, life));
	float cam_fade = smoothstep(4.5, 14.0, v_cam_dist);
	float alpha = radial * fade * (0.42 + billow * 0.72) * alpha_gain * v_col.a * cam_fade;
	if (alpha < 0.002) discard;
	float bright = 0.82 + 0.32 * smoothstep(0.35, 0.92, billow) + 0.18 * (1.0 - r);
	ALBEDO = v_col.rgb * bright;
	ALPHA = clamp(alpha, 0.0, 0.72);
}
"""

const BOLT_SPLASH_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float u_age = 0.0;
uniform float u_height = 12.0;
uniform float u_seed = 0.0;
uniform float u_strength = 1.0;
uniform vec3 u_bolt_col : source_color = vec3(0.25, 1.0, 0.35);
uniform vec3 u_sun_dir = vec3(-0.36, 0.32, -0.88);

varying float v_h;
varying vec2 v_uv;
varying float v_ndv;
varying float v_shell;
varying float v_sun_lit;
varying float v_backlit;

float bp_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float bp_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(bp_hash(i), bp_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(bp_hash(i + vec2(0.0, 1.0)), bp_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	float age = clamp(u_age, 0.0, 1.0);
	float h01 = clamp(UV.y, 0.0, 1.0);
	float is_inner = COLOR.r;
	float ang = UV.x * 6.2831853;
	// Fast ballistic upward launch peaking at age ~0.28, followed by real gravity collapse & outward fan!
	float rise = sin(pow(clamp(age * 1.18, 0.0, 1.0), 0.72) * 3.14159265);
	float crown_expand = smoothstep(0.08, 0.96, age);
	float flute_w = mix(0.18, 1.0, smoothstep(0.0, 0.42, h01));
	float flute = 1.0 + flute_w * (0.34 * sin(ang * 5.0 + u_seed * 3.1 + h01 * 4.5) + 0.24 * cos(ang * 9.0 - u_seed * 2.3 + h01 * 3.2));
	float r_scale = (is_inner > 0.5)
		? (mix(0.95, 1.38, crown_expand * h01) * flute)
		: (mix(1.0, 1.85, crown_expand * pow(h01, 0.85)) * flute);
	VERTEX.x *= r_scale;
	VERTEX.z *= r_scale;
	float shell_h = (is_inner > 0.5 ? 1.0 : 0.62) * u_height;
	float y_raw = VERTEX.y * max(0.08, rise) * shell_h * (0.82 + 0.24 * sin(ang * 3.0 + u_seed * 1.9));
	// Gravity droop pulls upper water droplets & outer collar downward after peak
	float grav_drop = max(0.0, age - 0.22) * max(0.0, age - 0.22) * shell_h * (is_inner > 0.5 ? 0.52 : 0.82) * h01;
	VERTEX.y = max(0.0, y_raw - grav_drop);
	v_h = h01;
	v_uv = UV;
	v_shell = is_inner;
	vec3 n_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 pos_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 vw = normalize(MAIN_CAM_INV_VIEW_MATRIX[3].xyz - pos_w);
	vec3 ld = normalize(u_sun_dir);
	v_ndv = abs(dot(n_w, vw));
	v_sun_lit = clamp(dot(n_w, ld) * 0.55 + 0.45, 0.0, 1.0);
	v_backlit = pow(clamp(dot(-vw, ld), 0.0, 1.0), 2.4);
}

void fragment() {
	float age = clamp(u_age, 0.0, 1.0);
	float h01 = v_h;
	// Upward ballistic jet streaks early, reversing into falling water filaments after apex
	float flow_v = mix(-age * 7.2, age * 4.4, smoothstep(0.24, 0.72, age));
	float n1 = bp_noise(vec2(v_uv.x * 18.0 + u_seed, h01 * 7.5 + flow_v));
	float n2 = bp_noise(vec2(v_uv.x * 38.0 - u_seed * 1.7, h01 * 16.0 + flow_v * 1.45));
	float n3 = bp_noise(vec2(v_uv.x * 9.0 + u_seed * 0.5, h01 * 3.0 + flow_v * 0.55));
	float streak = n1 * 0.48 + n2 * 0.34 + n3 * 0.18;

	// Upper-45% vertical filament & droplet alpha breakup kills any rigid cone silhouette!
	float upper_zone = smoothstep(0.45, 0.96, h01);
	float fil_n = bp_noise(vec2(v_uv.x * 26.0 + u_seed * 2.7, h01 * 5.2 + flow_v * 0.8));
	float drop_n = bp_noise(vec2(v_uv.x * 52.0 - u_seed * 3.1, h01 * 28.0 + flow_v * 1.6));
	float breakup = mix(1.0, smoothstep(0.32, 0.82, fil_n * 0.62 + drop_n * 0.38), upper_zone);
	float top_fade = (1.0 - smoothstep(0.38, 0.98, h01 + (0.54 - streak) * 0.52)) * breakup;
	float base_fade = smoothstep(0.0, 0.14, h01 + (streak - 0.42) * 0.10);
	float life_fade = smoothstep(0.0, 0.05, age) * (1.0 - smoothstep(0.56, 1.0, age));
	float core_w = (0.24 + 0.76 * pow(clamp(v_ndv, 0.0, 1.0), 0.88));
	float shell_w = v_shell > 0.5 ? 0.86 : 0.72;
	float alpha = top_fade * base_fade * life_fade * core_w * shell_w * smoothstep(0.24, 0.86, streak + (1.0 - h01) * 0.24) * clamp(u_strength, 0.45, 1.45);
	if (alpha < 0.012) {
		discard;
	}
	// Directional cold sky/sun shading: wet slate core + bright backlit silver-white spray rim!
	vec3 wet_slate = vec3(0.28, 0.35, 0.43);
	vec3 spray_bright = vec3(0.84, 0.90, 0.95);
	float lit_k = clamp(0.24 + v_sun_lit * 0.44 + v_backlit * 0.34 + streak * 0.28 + h01 * 0.16, 0.0, 1.0);
	vec3 col = mix(wet_slate, spray_bright, lit_k);
	// Brief laser steam-core flash strictly at lower churning base
	float flash_k = exp(-age * 11.5) * (1.0 - smoothstep(0.0, 0.34, h01)) * clamp(u_strength, 0.4, 1.4);
	col += u_bolt_col * flash_k * 0.95;
	ALBEDO = col;
	ALPHA = clamp(alpha, 0.0, 0.80);
}
"""

const CRASH_GEYSER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float u_age = 0.0;
uniform float u_height = 38.0;
uniform float u_scale = 1.0;
uniform float u_seed = 0.0;
uniform vec2 u_lean_xz = vec2(0.0, 0.0);
uniform vec3 u_sun_dir = vec3(-0.36, 0.32, -0.88);
uniform float u_is_crown = 0.0;

varying float v_h;
varying vec2 v_uv;
varying float v_ndv;
varying float v_tier;
varying float v_sun_lit;
varying float v_backlit;

float cg_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float cg_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(cg_hash(i), cg_hash(i + vec2(1.0, 0.0)), f.x),
	           mix(cg_hash(i + vec2(0.0, 1.0)), cg_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	float age = clamp(u_age, 0.0, 1.0);
	float h01 = clamp(UV.y, 0.0, 1.0);
	float tier = COLOR.r;
	float ang = UV.x * 6.2831853;
	float flute = 1.0 + mix(0.18, 0.95, smoothstep(0.0, 0.4, h01)) * (
		0.32 * sin(ang * 5.0 + u_seed * 2.9 + h01 * 4.2) +
		0.24 * cos(ang * 8.0 - u_seed * 1.7 + h01 * 5.1) +
		0.14 * sin(ang * 13.0 + u_seed * 4.3)
	);
	if (u_is_crown > 0.5) {
		float c_age = clamp(age * 2.6, 0.0, 1.0);
		float c_rise = sin(pow(c_age, 0.62) * 3.14159265);
		float crown_flute = 1.0 + mix(0.08, 0.42, smoothstep(0.0, 0.45, h01)) * (
			0.14 * sin(ang * 5.0 + u_seed * 2.9 + h01 * 3.2) +
			0.10 * cos(ang * 9.0 - u_seed * 1.7 + h01 * 4.1)
		);
		float r_exp = (1.0 + c_age * 1.95 * pow(h01, 0.78)) * u_scale * crown_flute;
		VERTEX.x *= r_exp;
		VERTEX.z *= r_exp;
		float ch = u_height * 0.36;
		VERTEX.y = max(0.0, VERTEX.y * max(0.05, c_rise) * ch - c_age * c_age * ch * 0.45 * h01);
		VERTEX.xz += u_lean_xz * h01 * (0.35 + c_age * 0.85) * 8.5 * u_scale;
	} else {
		// Multi-jet towering ballistic water column: rockets up to peak at age ~0.26 then collapses heavily under gravity!
		float launch = smoothstep(0.0, 0.22, age);
		float collapse = smoothstep(0.32, 1.0, age);
		float h_env = launch * (1.0 - collapse * 0.76);
		float tier_h = mix(0.54, 1.0, tier) * u_height;
		float spread = (1.0 + smoothstep(0.12, 0.95, age) * mix(1.45, 0.72, tier) * pow(h01, 0.85)) * u_scale * flute;
		VERTEX.x *= spread;
		VERTEX.z *= spread;
		float y_raw = VERTEX.y * max(0.06, h_env) * tier_h * (0.84 + 0.22 * sin(ang * 3.0 + u_seed * 2.3));
		float grav = max(0.0, age - 0.24) * max(0.0, age - 0.24) * tier_h * mix(0.88, 0.48, tier) * h01;
		VERTEX.y = max(0.0, y_raw - grav);
		// Lean physically along aircraft impact velocity XZ!
		VERTEX.xz += u_lean_xz * pow(h01, 1.15) * (0.45 + age * 1.15) * (u_height * 0.32);
	}
	v_h = h01;
	v_uv = UV;
	v_tier = tier;
	vec3 n_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 pos_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 vw = normalize(MAIN_CAM_INV_VIEW_MATRIX[3].xyz - pos_w);
	vec3 ld = normalize(u_sun_dir);
	v_ndv = abs(dot(n_w, vw));
	v_sun_lit = clamp(dot(n_w, ld) * 0.55 + 0.45, 0.0, 1.0);
	v_backlit = pow(clamp(dot(-vw, ld), 0.0, 1.0), 2.2);
}

void fragment() {
	float age = clamp(u_age, 0.0, 1.0);
	float h01 = v_h;
	float flow = mix(-age * 9.5, age * 7.2, smoothstep(0.22, 0.55, age));
	float n1 = cg_noise(vec2(v_uv.x * 20.0 + u_seed, h01 * 8.0 + flow));
	float n2 = cg_noise(vec2(v_uv.x * 44.0 - u_seed * 1.9, h01 * 18.0 + flow * 1.4));
	float n3 = cg_noise(vec2(v_uv.x * 10.0 + u_seed * 0.7, h01 * 3.5 + flow * 0.6));
	float streak = n1 * 0.46 + n2 * 0.34 + n3 * 0.20;

	// Upper-50% ragged vertical ballistic water-filament & droplet breakup
	float upper_z = smoothstep(0.42, 0.96, h01);
	float fil = cg_noise(vec2(v_uv.x * 28.0 + u_seed * 3.1, h01 * 6.0 + flow * 0.9));
	float drp = cg_noise(vec2(v_uv.x * 58.0 - u_seed * 2.4, h01 * 32.0 + flow * 1.7));
	float brk = mix(1.0, smoothstep(0.28, 0.80, fil * 0.60 + drp * 0.40), upper_z);

	float top_fade = (1.0 - smoothstep(0.36, 0.98, h01 + (0.55 - streak) * 0.52)) * brk;
	float base_fade = smoothstep(0.0, 0.12, h01 + (streak - 0.42) * 0.10);
	float life_fade = (u_is_crown > 0.5)
		? (smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.24, 0.46, age)))
		: (smoothstep(0.0, 0.04, age) * (1.0 - smoothstep(0.58, 1.0, age)));
	float core_w = 0.34 + 0.66 * pow(clamp(v_ndv, 0.0, 1.0), 0.72);
	float alpha = top_fade * base_fade * life_fade * core_w * smoothstep(0.16, 0.80, streak + (1.0 - h01) * 0.32) * 0.94;
	if (alpha < 0.012) {
		discard;
	}
	vec3 wet_core = vec3(0.32, 0.39, 0.46);
	vec3 silver_spray = vec3(0.90, 0.94, 0.98);
	float lit = clamp(0.28 + v_sun_lit * 0.44 + v_backlit * 0.34 + streak * 0.28 + h01 * 0.16, 0.0, 1.0);
	ALBEDO = mix(wet_core, silver_spray, lit);
	ALPHA = clamp(alpha, 0.0, 0.92);
}
"""

const LIGHTNING_BOLT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled, skip_vertex_transform;

uniform vec3 core_col : source_color = vec3(0.95, 0.99, 1.0);
uniform vec3 glow_col : source_color = vec3(0.32, 0.66, 1.0);
uniform vec3 violet_col : source_color = vec3(0.56, 0.36, 1.0);
uniform float intensity = 1.0;
uniform float is_core = 1.0;
uniform float gain = 5.2;

// THIN_LINE_VERTEX

void fragment() {
	float u = abs(UV.x * 2.0 - 1.0);
	float seg_b = max(COLOR.r, 0.05);
	float crackle = 0.88 + 0.12 * sin(UV.y * 44.0 - TIME * 56.0);
	if (is_core > 0.5) {
		float core_m = exp(-u * u * 7.8);
		float edge_m = pow(max(1.0 - u, 0.0), 1.45);
		vec3 col = mix(glow_col, core_col, clamp(core_m * 1.15, 0.0, 1.0));
		ALBEDO = col * (edge_m * 0.72 + core_m * 1.35) * gain * intensity * seg_b * crackle;
		ALPHA = clamp(edge_m * intensity * seg_b, 0.0, 1.0);
	} else {
		float halo = exp(-u * u * 3.6);
		float rim = exp(-u * u * 1.9);
		vec3 col = mix(violet_col, glow_col, clamp(pow(halo, 0.85), 0.0, 1.0));
		ALBEDO = col * (halo * 0.95 + rim * 0.28) * gain * intensity * seg_b * crackle;
		ALPHA = clamp(rim * intensity * seg_b * 0.85, 0.0, 1.0);
	}
	ALPHA *= v_thin;
}
"""

const LIGHTNING_FLARE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flare_col : source_color = vec3(0.62, 0.86, 1.0);
uniform float intensity = 0.0;
uniform float gain = 6.2;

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
	float core = exp(-r * r * 16.0);
	float halo = exp(-r * r * 3.4) * 0.62;
	float edge = 1.0 - smoothstep(0.28, 0.92, r);
	float e = (core * 1.15 + halo * 0.45) * edge * intensity;
	vec3 col = mix(flare_col, vec3(1.0, 1.0, 1.0), clamp(core * 1.15, 0.0, 1.0));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

# Ocean runtime state.
var _ocean_root: Node3D = null
var _near_ocean: MeshInstance3D = null
var _far_ocean: MeshInstance3D = null
var _open_sea: MeshInstance3D = null
var _near_mat: ShaderMaterial = null
var _far_mat: ShaderMaterial = null
var _ocean_mode: String = "kamino"
var _spray_tick: int = 0
var _wake_prev_pts: Dictionary = {}
var _cached_pier_zones: Array = []
var _cached_pier_yaws: Array = []
var _cached_spot_pools: Array = []
var _cached_spot_cols: Array = []
var _cached_shore_tex: Texture2D = null
var _cached_shore_center: Vector2 = Vector2.ZERO
var _cached_shore_size: float = 4200.0
var _cached_shore_is_reef: bool = false
var _is_storm: bool = true
var _is_mirror_lake: bool = false
var _ocean_y: float = 0.0
var _ocean_active: bool = false
var _wake_points: Array[Vector4] = []
var _wake_dirs: Array[Vector4] = []
var _wake_write_idx: int = 0
var _wake_spawn_cd: float = 0.0
var _last_wake_pos: Vector3 = Vector3(1e9, 1e9, 1e9)
var _bolt_ripples: Array[Vector4] = []
var _bolt_ripple_cols: Array[Vector4] = []
var _bolt_ripple_idx: int = 0
var _bolt_plume_mesh: ArrayMesh = null
var _bolt_plume_shader: Shader = null
var _bolt_plumes: Array[Dictionary] = []
var _crash_ripples: Array[Vector4] = []
var _crash_ripple_meta: Array[Vector4] = []
var _crash_geyser_idx: int = 0
var _crash_column_mesh: ArrayMesh = null
var _crash_crown_mesh: ArrayMesh = null
var _crash_geyser_shader: Shader = null
var _crash_geysers: Array[Dictionary] = []
var _pier_yaws: Array[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
var _spot_pools: Array[Vector4] = []
var _spot_cols: Array[Vector4] = []
var _refl_flash_pos: Array[Vector4] = []
var _refl_flash_col: Array[Vector4] = []
var _refl_age: PackedFloat32Array = PackedFloat32Array()
var _refl_dur: PackedFloat32Array = PackedFloat32Array()
var _refl_intensity: PackedFloat32Array = PackedFloat32Array()
var _refl_radius: PackedFloat32Array = PackedFloat32Array()
var _refl_active: PackedByteArray = PackedByteArray()
var _refl_cursor: int = SHIP_REFL_SLOTS
var _refl_has_any: bool = false
var _refl_dirty: bool = false
var _refl_last_tick_frame: int = -1
var _ocean_sun_dir: Vector3 = Vector3(-0.36, 0.32, -0.88).normalized()
var _spray_cd: float = 0.0
var _spindrift_cd: float = 0.0
var _splash_sfx_cd: float = 0.0
var _we_drove_atmo_fx: bool = false

# Pooled billboard spray MultiMesh.
var _spray_mmi: MultiMeshInstance3D = null
var _spray_mm: MultiMesh = null
var _spray_pool: Array[Dictionary] = []
var _spray_pool_size: int = SPRAY_POOL_SIZE
var _spray_cursor: int = 0

# Kamino lightning runtime state.
var _lt_root: Node3D = null
var _flash_light: OmniLight3D = null
var _lt_active: bool = false
var _rng: RandomNumberGenerator = RandomNumberGenerator.new()
var _strike_counter: int = 0
var _last_seed: int = 0
var _last_bolt_sig: Dictionary = {}

var _core_mat: ShaderMaterial = null
var _sheath_mat: ShaderMaterial = null
var _amb_core_mat: ShaderMaterial = null
var _amb_sheath_mat: ShaderMaterial = null
var _amb2_core_mat: ShaderMaterial = null
var _amb2_sheath_mat: ShaderMaterial = null
var _arc_core_mat: ShaderMaterial = null
var _arc_sheath_mat: ShaderMaterial = null
var _cloud_flare_mat: ShaderMaterial = null
var _impact_flare_mat: ShaderMaterial = null

var _hero_bolt_root: Node3D = null
var _hero_core_im: ImmediateMesh = null
var _hero_sheath_im: ImmediateMesh = null
var _cloud_flare: MeshInstance3D = null
var _impact_flare: MeshInstance3D = null
var _hero_active: bool = false
var _hero_elapsed: float = 0.0
var _hero_env_prof: Dictionary = {}
var _hero_flash_color: Color = Color(0.68, 0.86, 1.0)
var _hero_peak_light: float = 2.2
var _hero_peak_ocean: float = 1.35
var _hero_impact_pos: Vector3 = Vector3.ZERO
var _hero_ship_anchor: Vector3 = Vector3.ZERO
var _hero_base_offset: Vector3 = Vector3.ZERO
var _cloud_flare_origin: Vector3 = Vector3.ZERO
var _impact_flare_origin: Vector3 = Vector3.ZERO
var _hero_track_player: Node3D = null

var _amb_bolt_root: Node3D = null
var _amb_core_im: ImmediateMesh = null
var _amb_sheath_im: ImmediateMesh = null
var _amb_active: bool = false
var _amb_elapsed: float = 0.0
var _amb_impact_pos: Vector3 = Vector3.ZERO
var _amb_timer: float = 3.8
var _amb_env_prof: Dictionary = {}
var _amb_flash_color: Color = Color(0.68, 0.86, 1.0)

var _amb2_bolt_root: Node3D = null
var _amb2_core_im: ImmediateMesh = null
var _amb2_sheath_im: ImmediateMesh = null
var _amb2_active: bool = false
var _amb2_elapsed: float = 0.0
var _amb2_impact_pos: Vector3 = Vector3.ZERO
var _amb2_timer: float = 5.4
var _amb2_env_prof: Dictionary = {}
var _amb2_flash_color: Color = Color(0.68, 0.86, 1.0)

var _hull_arc_root: Node3D = null
var _hull_arc_core_im: ImmediateMesh = null
var _hull_arc_sheath_im: ImmediateMesh = null
var _hull_arc_timer: float = 0.0
var _hull_arc_rebuild_cd: float = 0.0
var _hull_arc_player: Node3D = null

var _player_strike_timer: float = 18.0
var _precharge_timer: float = 0.0
var _precharge_player: Node3D = null
var _precharge_hud = null
var _preview_hold: bool = false
var _current_lt_boost: float = 0.0
var _current_lt_pos: Vector3 = Vector3.ZERO
var _cached_world_env: WorldEnvironment = null
var _kamino_haze_col: Color = Color(0.24, 0.34, 0.44)

func _find_world_env() -> WorldEnvironment:
	if _cached_world_env != null and is_instance_valid(_cached_world_env):
		return _cached_world_env
	var starts: Array[Node] = [self, _lt_root, _ocean_root]
	for st_n in starts:
		if st_n == null or not is_instance_valid(st_n):
			continue
		var cur: Node = st_n.get_parent()
		while cur != null:
			for ch in cur.get_children():
				if ch is WorldEnvironment:
					_cached_world_env = ch as WorldEnvironment
					return _cached_world_env
			cur = cur.get_parent()
	return null

func _sync_sky_storm_flash(strength: float, flash_dir: Vector3, flash_col: Color) -> void:
	var wenv: WorldEnvironment = _find_world_env()
	if wenv == null:
		return
	var s_val: float = clampf(strength, 0.0, 2.2)
	var f_dir: Vector3 = flash_dir.normalized() if flash_dir.length_squared() > 0.0001 else Vector3(0.22, 0.36, -0.90).normalized()
	if CinemaFX.has_method("set_storm_flash"):
		CinemaFX.call("set_storm_flash", wenv, f_dir, s_val, flash_col)
		return
	if wenv.environment != null and wenv.environment.sky != null:
		var sm: ShaderMaterial = wenv.environment.sky.sky_material as ShaderMaterial
		if sm != null:
			sm.set_shader_parameter("storm_flash_dir", f_dir)
			sm.set_shader_parameter("storm_flash_strength", s_val)
			sm.set_shader_parameter("storm_flash_col", Color(flash_col.r, flash_col.g, flash_col.b))

func _init() -> void:
	_rng.randomize()

func _get_audio() -> Node:
	if is_inside_tree():
		return get_node_or_null("/root/FlightAudio")
	if _lt_root != null and is_instance_valid(_lt_root) and _lt_root.is_inside_tree():
		return _lt_root.get_node_or_null("/root/FlightAudio")
	if _ocean_root != null and is_instance_valid(_ocean_root) and _ocean_root.is_inside_tree():
		return _ocean_root.get_node_or_null("/root/FlightAudio")
	return null

func _play_sfx_safe(kind: String, vol_db: float) -> void:
	var aud: Node = _get_audio()
	if aud != null and aud.has_method("play_sfx"):
		aud.call("play_sfx", kind, vol_db)

func _update_atmo_fx_safe(reentry: float, turb: float) -> void:
	var aud: Node = _get_audio()
	if aud != null and aud.has_method("update_atmosphere_fx"):
		aud.call("update_atmosphere_fx", reentry, turb)

func _ready() -> void:
	_rng.randomize()
	_init_wake_buffer()

func _exit_tree() -> void:
	set_open_sea([])

func set_open_sea(waves: Array) -> void:
	if not waves.is_empty():
		_swell = waves
		_swell_kind = 1 if _is_storm else (2 if _is_mirror_lake else 0)
		_swell_from = get_instance_id()
		if _near_ocean != null and is_instance_valid(_near_ocean):
			_near_ocean.visible = false
		if _far_ocean != null and is_instance_valid(_far_ocean):
			_far_ocean.visible = false
	else:
		if _swell_from == get_instance_id():
			_swell = []
			_swell_kind = -1
			_swell_from = 0
		if _near_ocean != null and is_instance_valid(_near_ocean):
			_near_ocean.visible = true
		if _far_ocean != null and is_instance_valid(_far_ocean):
			_far_ocean.visible = true

static func _waves_of(is_storm: bool, is_mirror_lake: bool) -> Array:
	var k: int = 1 if is_storm else (2 if is_mirror_lake else 0)
	if not _swell.is_empty() and _swell_kind == k:
		return _swell
	return KAMINO_WAVES if is_storm else (NARKINA_WAVES if is_mirror_lake else SCARIF_WAVES)

func _world_to_flat_xz(wx: float, wz: float) -> Vector2:
	var x0: float = wx
	var z0: float = wz
	for _iter in range(5):
		var d: Vector3 = _eval_gerstner_disp(x0, z0, sim_time, _is_storm, _is_mirror_lake)
		x0 = wx - d.x
		z0 = wz - d.z
	return Vector2(x0, z0)

func _emit_wake_stroke(key: String, wx: float, wz: float, r: float, p: float, foam: float, foam_r: float) -> void:
	if _open_sea == null or not is_instance_valid(_open_sea):
		return
	var cur: Vector2 = _world_to_flat_xz(wx, wz)
	var prev: Vector2 = cur
	if not key.is_empty() and _wake_prev_pts.has(key):
		var entry: Dictionary = _wake_prev_pts[key]
		if sim_time - float(entry.get("t", -99.0)) < 0.45:
			var p_v: Vector2 = entry.get("p", cur) as Vector2
			if cur.distance_squared_to(p_v) < 6400.0:
				prev = p_v
	if not key.is_empty():
		_wake_prev_pts[key] = {"p": cur, "t": sim_time}
	_open_sea.call("add_wake_stroke", prev, cur, r, p, foam, foam_r)

func _process(delta: float) -> void:
	if _ocean_active:
		_update_reflection_flashes(maxf(delta, 0.0))

func _init_refl_buffer() -> void:
	_refl_flash_pos.resize(MAX_REFL_FLASHES)
	_refl_flash_col.resize(MAX_REFL_FLASHES)
	_refl_age.resize(MAX_REFL_FLASHES)
	_refl_dur.resize(MAX_REFL_FLASHES)
	_refl_intensity.resize(MAX_REFL_FLASHES)
	_refl_radius.resize(MAX_REFL_FLASHES)
	_refl_active.resize(MAX_REFL_FLASHES)
	for ri in range(MAX_REFL_FLASHES):
		_refl_flash_pos[ri] = Vector4(0.0, 0.0, 0.0, 60.0)
		_refl_flash_col[ri] = Vector4(0.0, 0.0, 0.0, 0.0)
		_refl_age[ri] = 0.0
		_refl_dur[ri] = 0.45
		_refl_intensity[ri] = 0.0
		_refl_radius[ri] = 60.0
		_refl_active[ri] = 0
	_refl_cursor = SHIP_REFL_SLOTS
	_refl_has_any = false
	_refl_dirty = true
	_refl_last_tick_frame = -1

func _is_ocean_mobile_mode() -> bool:
	var st_n: Node = get_node_or_null("/root/SquadronState") if is_inside_tree() else null
	if st_n != null and st_n.has_method("is_mobile_mode"):
		return bool(st_n.call("is_mobile_mode"))
	return false

func _push_refl_uniforms() -> void:
	if _near_mat == null:
		return
	if _refl_has_any:
		_near_mat.set_shader_parameter("has_refl_flashes", 1.0)
		_near_mat.set_shader_parameter("refl_flash_pos", _refl_flash_pos)
		_near_mat.set_shader_parameter("refl_flash_col", _refl_flash_col)
	else:
		_near_mat.set_shader_parameter("has_refl_flashes", 0.0)
	_refl_dirty = false

func _update_reflection_flashes(delta: float) -> void:
	if not _ocean_active:
		return
	var cur_frame: int = Engine.get_process_frames()
	if cur_frame == _refl_last_tick_frame:
		return
	_refl_last_tick_frame = cur_frame
	if not _refl_has_any and not _refl_dirty:
		return
	if _refl_flash_pos.size() < MAX_REFL_FLASHES:
		_init_refl_buffer()
	var dt: float = maxf(delta, 0.0)
	var any_on: bool = false
	for ri in range(MAX_REFL_FLASHES):
		if _refl_active[ri] == 0:
			continue
		var age: float = _refl_age[ri] + dt
		var dur: float = maxf(_refl_dur[ri], 0.05)
		_refl_age[ri] = age
		if ri < SHIP_REFL_SLOTS:
			if age >= dur:
				_refl_active[ri] = 0
				_refl_flash_col[ri] = Vector4(0.0, 0.0, 0.0, 0.0)
				_refl_dirty = true
			elif age > dur * 0.55:
				var tail_u: float = clampf((age - dur * 0.55) / maxf(dur * 0.45, 0.02), 0.0, 1.0)
				var sc_cur: Vector4 = _refl_flash_col[ri]
				var next_a: float = sc_cur.w * (1.0 - tail_u * 0.35)
				_refl_flash_col[ri] = Vector4(sc_cur.x, sc_cur.y, sc_cur.z, next_a)
				if next_a > 0.004:
					any_on = true
				_refl_dirty = true
			else:
				if _refl_flash_col[ri].w > 0.004:
					any_on = true
		else:
			var u: float = age / dur
			if u >= 1.0:
				_refl_active[ri] = 0
				_refl_flash_col[ri] = Vector4(0.0, 0.0, 0.0, 0.0)
				_refl_dirty = true
			else:
				var fade: float = clampf((1.0 - u) * (1.0 - u * 0.62), 0.0, 1.0)
				var cc: Vector4 = _refl_flash_col[ri]
				_refl_flash_col[ri] = Vector4(cc.x, cc.y, cc.z, fade)
				if fade > 0.004:
					any_on = true
				_refl_dirty = true
	if _refl_has_any != any_on:
		_refl_has_any = any_on
		_refl_dirty = true
	if _refl_dirty:
		_push_refl_uniforms()

func register_reflection_flash(world_pos: Vector3, col: Color, intensity: float = 1.6, radius: float = 160.0, duration: float = 0.45) -> void:
	if not _ocean_active or intensity <= 0.005:
		return
	if _refl_flash_pos.size() < MAX_REFL_FLASHES:
		_init_refl_buffer()
	var max_slots: int = 4 if _is_ocean_mobile_mode() else MAX_REFL_FLASHES
	var span: int = maxi(1, max_slots - SHIP_REFL_SLOTS)
	var chosen: int = -1
	for off in range(span):
		var cand: int = SHIP_REFL_SLOTS + ((_refl_cursor - SHIP_REFL_SLOTS + off) % span)
		if _refl_active[cand] == 0:
			chosen = cand
			break
	if chosen < 0:
		var weakest_score: float = 1e9
		chosen = SHIP_REFL_SLOTS
		for si in range(SHIP_REFL_SLOTS, max_slots):
			var sc_val: float = _refl_flash_col[si].w * maxf(_refl_intensity[si], 0.1)
			if sc_val < weakest_score:
				weakest_score = sc_val
				chosen = si
	_refl_cursor = SHIP_REFL_SLOTS + ((chosen - SHIP_REFL_SLOTS + 1) % span)
	var rad: float = clampf(radius, 18.0, 520.0)
	var inten: float = clampf(intensity, 0.05, 5.0)
	var dur: float = maxf(duration, 0.06)
	_refl_active[chosen] = 1
	_refl_age[chosen] = 0.0
	_refl_dur[chosen] = dur
	_refl_intensity[chosen] = inten
	_refl_radius[chosen] = rad
	_refl_flash_pos[chosen] = Vector4(world_pos.x, world_pos.y, world_pos.z, rad)
	_refl_flash_col[chosen] = Vector4(col.r * inten, col.g * inten, col.b * inten, 1.0)
	_refl_has_any = true
	_refl_dirty = true
	_push_refl_uniforms()

func set_ship_reflection_glint(slot_idx: int, world_pos: Vector3, engine_col: Color, intensity: float = 1.0, radius: float = 95.0) -> void:
	if not _ocean_active:
		return
	if _refl_flash_pos.size() < MAX_REFL_FLASHES:
		_init_refl_buffer()
	var idx: int = clampi(slot_idx, 0, SHIP_REFL_SLOTS - 1)
	var alt: float = world_pos.y - _ocean_y
	if intensity <= 0.005 or alt > 180.0:
		if _refl_active[idx] != 0:
			_refl_active[idx] = 0
			_refl_flash_col[idx] = Vector4(0.0, 0.0, 0.0, 0.0)
			var any_rem: bool = false
			for ri in range(MAX_REFL_FLASHES):
				if _refl_active[ri] != 0 and _refl_flash_col[ri].w > 0.004:
					any_rem = true
					break
			_refl_has_any = any_rem
			_refl_dirty = true
			_push_refl_uniforms()
		return
	var alt_k: float = clampf(1.0 - maxf(alt - 24.0, 0.0) / 146.0, 0.0, 1.0)
	if alt_k <= 0.004:
		return
	var inten: float = clampf(intensity, 0.0, 4.0)
	var rad: float = clampf(radius, 18.0, 320.0)
	_refl_active[idx] = 1
	_refl_age[idx] = 0.0
	_refl_dur[idx] = SHIP_REFL_TTL
	_refl_intensity[idx] = inten
	_refl_radius[idx] = rad
	_refl_flash_pos[idx] = Vector4(world_pos.x, world_pos.y, world_pos.z, rad)
	_refl_flash_col[idx] = Vector4(engine_col.r * inten, engine_col.g * inten, engine_col.b * inten, alt_k)
	_refl_has_any = true
	_refl_dirty = true
	_push_refl_uniforms()

func register_bolt_ripple(world_pos: Vector3, bolt_col: Color = Color(0.25, 1.0, 0.35), strength: float = 1.0) -> void:
	add_bolt_water_impact(world_pos, bolt_col, strength)

func register_crash_impact(world_pos: Vector3, impact_vel: Vector3 = Vector3.ZERO, scale_factor: float = 1.0) -> void:
	trigger_aircraft_crash_geyser(world_pos, impact_vel, scale_factor)

func _init_wake_buffer() -> void:
	_init_refl_buffer()
	_wake_points.clear()
	_wake_dirs.clear()
	for _i in range(MAX_WAKE_POINTS):
		_wake_points.append(Vector4(0.0, 0.0, 0.0, 0.0))
		_wake_dirs.append(Vector4(0.0, -1.0, 0.0, 0.0))
	_bolt_ripples.clear()
	_bolt_ripple_cols.clear()
	for _j in range(MAX_BOLT_RIPPLES):
		_bolt_ripples.append(Vector4(0.0, 0.0, 0.0, 0.0))
		_bolt_ripple_cols.append(Vector4(0.25, 1.0, 0.35, 0.0))
	_bolt_ripple_idx = 0
	_crash_ripples.clear()
	_crash_ripple_meta.clear()
	for _c in range(MAX_CRASH_GEYSERS):
		_crash_ripples.append(Vector4(0.0, 0.0, 0.0, 0.0))
		_crash_ripple_meta.append(Vector4(1.0, 0.0, 0.0, 0.0))
	_crash_geyser_idx = 0
	_spot_pools.clear()
	_spot_cols.clear()
	for _s in range(6):
		_spot_pools.append(Vector4(0.0, 0.0, 10.0, 0.0))
		_spot_cols.append(Vector4(0.85, 0.92, 1.0, 0.0))
	for pl in _bolt_plumes:
		pl["active"] = false
		var mi: Node3D = pl.get("node", null) as Node3D
		if mi != null and is_instance_valid(mi):
			mi.visible = false
	for cg in _crash_geysers:
		cg["active"] = false
		var cn: Node3D = cg.get("col_node", null) as Node3D
		if cn != null and is_instance_valid(cn):
			cn.visible = false
		var wn: Node3D = cg.get("crown_node", null) as Node3D
		if wn != null and is_instance_valid(wn):
			wn.visible = false

static func _eval_gerstner_disp(x0: float, z0: float, t: float, is_storm: bool, is_mirror_lake: bool = false) -> Vector3:
	var waves: Array = _waves_of(is_storm, is_mirror_lake)
	var dx: float = 0.0
	var dy: float = 0.0
	var dz: float = 0.0
	for i in range(waves.size()):
		var w: Array = waves[i]
		var dir_x: float = float(w[0])
		var dir_z: float = float(w[1])
		var k: float = float(w[2])
		var amp: float = float(w[3])
		var spd: float = float(w[4])
		var q: float = float(w[5])
		var ph: float = float(w[6])
		var theta: float = k * (dir_x * x0 + dir_z * z0) + spd * t + ph
		var ha: float = q * amp
		var c: float = cos(theta)
		dx += dir_x * ha * c
		dz += dir_z * ha * c
		dy += amp * sin(theta)
	return Vector3(dx, dy, dz)

static func sample_wave_height(wx: float, wz: float, t: float, is_storm: bool, is_mirror_lake: bool = false) -> float:
	# Fixed-point inversion recovers undisplaced grid (x0, z0) matching GPU Gerstner vertices.
	var x0: float = wx
	var z0: float = wz
	for _iter in range(5):
		var d: Vector3 = _eval_gerstner_disp(x0, z0, t, is_storm, is_mirror_lake)
		x0 = wx - d.x
		z0 = wz - d.z
	return _eval_gerstner_disp(x0, z0, t, is_storm, is_mirror_lake).y

func set_pier_zones(zones: Array, yaws: Array = []) -> void:
	_cached_pier_zones = zones.duplicate()
	_cached_pier_yaws = yaws.duplicate()
	if _open_sea != null and is_instance_valid(_open_sea):
		_open_sea.call("set_pier_zones", zones, yaws)
	if _near_mat == null:
		return
	var packed: Array[Vector4] = []
	var packed_yaws: Array[float] = []
	for i in range(6):
		if i < zones.size() and zones[i] is Vector4:
			packed.append(zones[i] as Vector4)
		else:
			packed.append(Vector4(0.0, 0.0, 1.0, 0.0))
		if i < yaws.size():
			packed_yaws.append(float(yaws[i]))
		else:
			packed_yaws.append(0.0)
	_pier_yaws = packed_yaws
	_near_mat.set_shader_parameter("pier_zones", packed)
	_near_mat.set_shader_parameter("pier_yaws", packed_yaws)

func set_searchlight_pools(pools: Array, cols: Array) -> void:
	_cached_spot_pools = pools.duplicate()
	_cached_spot_cols = cols.duplicate()
	if _open_sea != null and is_instance_valid(_open_sea):
		_open_sea.call("set_searchlight_pools", pools, cols)
	if _near_mat == null:
		return
	var p_arr: Array[Vector4] = []
	var c_arr: Array[Vector4] = []
	var any_on: float = 0.0
	for i in range(6):
		if i < pools.size() and pools[i] is Vector4:
			var pv: Vector4 = pools[i] as Vector4
			p_arr.append(pv)
			if pv.w > 0.01:
				any_on = 1.0
		else:
			p_arr.append(Vector4(0.0, 0.0, 10.0, 0.0))
		if i < cols.size() and cols[i] is Vector4:
			c_arr.append(cols[i] as Vector4)
		elif i < cols.size() and cols[i] is Color:
			var cc: Color = cols[i] as Color
			c_arr.append(Vector4(cc.r, cc.g, cc.b, cc.a))
		else:
			c_arr.append(Vector4(0.84, 0.92, 1.0, 0.0))
	_spot_pools = p_arr
	_spot_cols = c_arr
	_near_mat.set_shader_parameter("has_spot_pools", any_on)
	_near_mat.set_shader_parameter("spot_pools", p_arr)
	_near_mat.set_shader_parameter("spot_cols", c_arr)

func set_mirror_sky_palette(zenith_col: Color, cloud_dark_col: Color, cloud_break_col: Color, horizon_col: Color, contrast: float = 1.32) -> void:
	if _near_mat != null:
		_near_mat.set_shader_parameter("mirror_zenith_col", zenith_col)
		_near_mat.set_shader_parameter("mirror_cloud_dark", cloud_dark_col)
		_near_mat.set_shader_parameter("mirror_cloud_break", cloud_break_col)
		_near_mat.set_shader_parameter("haze_col", horizon_col)
		_near_mat.set_shader_parameter("mirror_sky_contrast", clampf(contrast, 0.6, 2.2))
	if _far_mat != null:
		_far_mat.set_shader_parameter("mirror_zenith_col", zenith_col)
		_far_mat.set_shader_parameter("mirror_cloud_dark", cloud_dark_col)
		_far_mat.set_shader_parameter("mirror_cloud_break", cloud_break_col)
		_far_mat.set_shader_parameter("haze_col", horizon_col)
		_far_mat.set_shader_parameter("mirror_sky_contrast", clampf(contrast, 0.6, 2.2))

func add_external_wake_point(world_pos: Vector3, strength: float = 0.85, fwd_dir: Vector3 = Vector3.ZERO, spread: float = 1.0, key: String = "") -> void:
	if not _ocean_active:
		return
	var f_xz := Vector2(fwd_dir.x, fwd_dir.z)
	var has_dir: bool = f_xz.length_squared() > 0.001
	var dir_v := Vector4(0.0, -1.0, 0.0, 0.0)
	if has_dir:
		f_xz = f_xz.normalized()
		dir_v = Vector4(f_xz.x, f_xz.y, clampf(spread, 0.45, 2.2), clampf(strength, 0.15, 1.0))
	_push_wake_point(world_pos.x, _ocean_y, world_pos.z, clampf(strength, 0.1, 1.0), dir_v)
	var w_r: float = clampf(3.0 * spread, 2.2, 8.0)
	if not key.is_empty():
		_emit_wake_stroke(key, world_pos.x, world_pos.z, w_r, 0.65 + 1.4 * clampf(strength, 0.1, 1.0), minf(0.55, 0.45 * strength), w_r * 1.3)
	elif _open_sea != null and is_instance_valid(_open_sea):
		var cur_p: Vector2 = _world_to_flat_xz(world_pos.x, world_pos.z)
		var prev_p: Vector2 = cur_p - (f_xz * 8.0 if has_dir else Vector2.ZERO)
		_open_sea.call("add_wake_stroke", prev_p, cur_p, w_r, 0.65 + 1.4 * clampf(strength, 0.1, 1.0), minf(0.55, 0.45 * strength), w_r * 1.3)

func add_external_wake_spray(world_pos: Vector3, fwd_dir: Vector3, strength: float = 0.85) -> void:
	if not _ocean_active:
		return
	var wy: float = _ocean_y + sample_wave_height(world_pos.x, world_pos.z, sim_time, _is_storm, _is_mirror_lake)
	var fwd_xz := Vector3(fwd_dir.x, 0.0, fwd_dir.z)
	if fwd_xz.length_squared() < 0.001:
		fwd_xz = Vector3.FORWARD
	else:
		fwd_xz = fwd_xz.normalized()
	var right_xz := fwd_xz.cross(Vector3.UP).normalized()
	var s_k: float = clampf(strength, 0.25, 1.25)
	var mist_c := Color(0.90, 0.95, 1.0, 0.92)
	for side in [-1.0, 1.0]:
		var side_f: float = float(side)
		var p_pos: Vector3 = Vector3(world_pos.x, wy + 0.8, world_pos.z) + right_xz * (side_f * 3.8)
		var p_vel: Vector3 = -fwd_xz * _rng.randf_range(10.0, 22.0) + right_xz * (side_f * _rng.randf_range(7.0, 16.0)) + Vector3.UP * _rng.randf_range(5.5, 13.5) * s_k
		_spawn_spray_particle(
			p_pos,
			p_vel,
			_rng.randf_range(2.2, 3.8) * s_k,
			_rng.randf_range(6.5, 12.0) * s_k,
			_rng.randf_range(0.65, 1.15),
			_rng.randf_range(0.36, 0.56) * s_k,
			mist_c,
			_rng.randf_range(0.0, TAU),
			_rng.randf_range(-1.1, 1.1),
			_rng.randf_range(0.0, 99.0),
			0.0,
			0.75
		)

func _build_bolt_plume_mesh() -> ArrayMesh:
	# 2-shell 24x14 concave-flared outer splash collar (COLOR.r=0) + inner rising ballistic water spire (COLOR.r=1)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 24
	var h_segs: int = 14
	for shell_i in range(2):
		var is_inner: bool = (shell_i == 1)
		var c_tag := Color(1.0 if is_inner else 0.0, 1.0, 1.0, 1.0)
		for hi in range(h_segs):
			var v0: float = float(hi) / float(h_segs)
			var v1: float = float(hi + 1) / float(h_segs)
			var r0: float
			var r1: float
			if is_inner:
				# Inner ballistic water spire: dense base widening softly in upper turbulent plume (NO origami cone tip!)
				r0 = lerpf(1.55, 0.68, pow(v0, 0.72)) + sin(v0 * PI) * 0.42
				r1 = lerpf(1.55, 0.68, pow(v1, 0.72)) + sin(v1 * PI) * 0.42
			else:
				# Outer concave-flared splash bowl collar fanning outward as water erupts
				r0 = 1.65 + 2.85 * pow(v0, 1.48)
				r1 = 1.65 + 2.85 * pow(v1, 1.48)
			for si in range(rad_segs):
				var u0: float = float(si) / float(rad_segs)
				var u1: float = float(si + 1) / float(rad_segs)
				var a0: float = u0 * TAU
				var a1: float = u1 * TAU
				var ny: float = 0.14 if is_inner else -0.22
				var n0 := Vector3(cos(a0), ny, sin(a0)).normalized()
				var n1 := Vector3(cos(a1), ny, sin(a1)).normalized()
				var p00 := Vector3(cos(a0) * r0, v0, sin(a0) * r0)
				var p10 := Vector3(cos(a1) * r0, v0, sin(a1) * r0)
				var p01 := Vector3(cos(a0) * r1, v1, sin(a0) * r1)
				var p11 := Vector3(cos(a1) * r1, v1, sin(a1) * r1)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)
	return st.commit()

func _build_crash_column_mesh() -> ArrayMesh:
	# 3 nested multi-jet ballistic water column shells (28x16 segs) for towering aircraft crash geysers!
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 28
	var h_segs: int = 16
	var tiers: Array = [
		[1.0, 3.6, 1.35, 1.15],
		[0.5, 5.4, 2.75, 1.85],
		[0.0, 6.8, 10.6, 0.85],
	]
	for tspec in tiers:
		var t_tag: float = float(tspec[0])
		var rb: float = float(tspec[1])
		var rt: float = float(tspec[2])
		var bulge: float = float(tspec[3])
		var c_tag := Color(t_tag, 1.0, 1.0, 1.0)
		for hi in range(h_segs):
			var v0: float = float(hi) / float(h_segs)
			var v1: float = float(hi + 1) / float(h_segs)
			var r0: float = lerpf(rb, rt, pow(v0, 1.25 if t_tag < 0.25 else 0.72)) + sin(v0 * PI) * bulge
			var r1: float = lerpf(rb, rt, pow(v1, 1.25 if t_tag < 0.25 else 0.72)) + sin(v1 * PI) * bulge
			for si in range(rad_segs):
				var u0: float = float(si) / float(rad_segs)
				var u1: float = float(si + 1) / float(rad_segs)
				var a0: float = u0 * TAU
				var a1: float = u1 * TAU
				var ny: float = -0.18 if t_tag < 0.25 else 0.16
				var n0 := Vector3(cos(a0), ny, sin(a0)).normalized()
				var n1 := Vector3(cos(a1), ny, sin(a1)).normalized()
				var p00 := Vector3(cos(a0) * r0, v0, sin(a0) * r0)
				var p10 := Vector3(cos(a1) * r0, v0, sin(a1) * r0)
				var p01 := Vector3(cos(a0) * r1, v1, sin(a0) * r1)
				var p11 := Vector3(cos(a1) * r1, v1, sin(a1) * r1)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)
	return st.commit()

func _build_crash_crown_mesh() -> ArrayMesh:
	# Wide outward-curling toroidal spray crown erupting at aircraft splashdown (24x10 segs)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 24
	var h_segs: int = 10
	var c_tag := Color(0.0, 1.0, 1.0, 1.0)
	for hi in range(h_segs):
		var v0: float = float(hi) / float(h_segs)
		var v1: float = float(hi + 1) / float(h_segs)
		var r0: float = 4.6 + 11.8 * pow(v0, 1.12)
		var r1: float = 4.6 + 11.8 * pow(v1, 1.12)
		var y0: float = sin(v0 * PI * 0.84)
		var y1: float = sin(v1 * PI * 0.84)
		for si in range(rad_segs):
			var u0: float = float(si) / float(rad_segs)
			var u1: float = float(si + 1) / float(rad_segs)
			var a0: float = u0 * TAU
			var a1: float = u1 * TAU
			var n0 := Vector3(cos(a0), 0.35, sin(a0)).normalized()
			var n1 := Vector3(cos(a1), 0.35, sin(a1)).normalized()
			var p00 := Vector3(cos(a0) * r0, y0, sin(a0) * r0)
			var p10 := Vector3(cos(a1) * r0, y0, sin(a1) * r0)
			var p01 := Vector3(cos(a0) * r1, y1, sin(a0) * r1)
			var p11 := Vector3(cos(a1) * r1, y1, sin(a1) * r1)
			st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
			st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_color(c_tag); st.set_normal(n1); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_color(c_tag); st.set_normal(n0); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)
	return st.commit()

func _setup_bolt_plume_pool(parent: Node3D) -> void:
	_bolt_plumes.clear()
	if _bolt_plume_mesh == null:
		_bolt_plume_mesh = _build_bolt_plume_mesh()
	if _bolt_plume_shader == null:
		_bolt_plume_shader = Shader.new()
		_bolt_plume_shader.code = BOLT_SPLASH_PLUME_SHADER
	var pool_root := Node3D.new()
	pool_root.name = "BoltWaterPlumePool"
	parent.add_child(pool_root)
	for i in range(MAX_BOLT_RIPPLES):
		var mat := ShaderMaterial.new()
		mat.shader = _bolt_plume_shader
		mat.set_shader_parameter("u_age", 1.0)
		mat.set_shader_parameter("u_height", 12.0)
		mat.set_shader_parameter("u_seed", float(i) * 2.13 + 0.7)
		mat.set_shader_parameter("u_strength", 1.0)
		mat.set_shader_parameter("u_bolt_col", Color(0.25, 1.0, 0.35))
		mat.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		var mi := MeshInstance3D.new()
		mi.name = "BoltPlume_%d" % i
		mi.mesh = _bolt_plume_mesh
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.extra_cull_margin = 48.0
		mi.visible = false
		pool_root.add_child(mi)
		_bolt_plumes.append({
			"node": mi,
			"mat": mat,
			"active": false,
			"age": 0.0,
			"dur": BOLT_PLUME_DURATION,
			"height": 12.0,
			"strength": 1.0,
		})

func _setup_crash_geyser_pool(parent: Node3D) -> void:
	_crash_geysers.clear()
	if _crash_column_mesh == null:
		_crash_column_mesh = _build_crash_column_mesh()
	if _crash_crown_mesh == null:
		_crash_crown_mesh = _build_crash_crown_mesh()
	if _crash_geyser_shader == null:
		_crash_geyser_shader = Shader.new()
		_crash_geyser_shader.code = CRASH_GEYSER_SHADER
	var pool_root := Node3D.new()
	pool_root.name = "CrashWaterGeyserPool"
	parent.add_child(pool_root)
	for i in range(MAX_CRASH_GEYSERS):
		var col_mat := ShaderMaterial.new()
		col_mat.shader = _crash_geyser_shader
		col_mat.set_shader_parameter("u_age", 1.0)
		col_mat.set_shader_parameter("u_height", 38.0)
		col_mat.set_shader_parameter("u_scale", 1.0)
		col_mat.set_shader_parameter("u_seed", float(i) * 3.17 + 1.1)
		col_mat.set_shader_parameter("u_lean_xz", Vector2.ZERO)
		col_mat.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		col_mat.set_shader_parameter("u_is_crown", 0.0)
		var col_mi := MeshInstance3D.new()
		col_mi.name = "CrashGeyserColumn_%d" % i
		col_mi.mesh = _crash_column_mesh
		col_mi.material_override = col_mat
		col_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		col_mi.extra_cull_margin = 160.0
		col_mi.visible = false
		pool_root.add_child(col_mi)

		var crw_mat := ShaderMaterial.new()
		crw_mat.shader = _crash_geyser_shader
		crw_mat.set_shader_parameter("u_age", 1.0)
		crw_mat.set_shader_parameter("u_height", 38.0)
		crw_mat.set_shader_parameter("u_scale", 1.0)
		crw_mat.set_shader_parameter("u_seed", float(i) * 3.17 + 4.7)
		crw_mat.set_shader_parameter("u_lean_xz", Vector2.ZERO)
		crw_mat.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		crw_mat.set_shader_parameter("u_is_crown", 1.0)
		var crw_mi := MeshInstance3D.new()
		crw_mi.name = "CrashGeyserCrown_%d" % i
		crw_mi.mesh = _crash_crown_mesh
		crw_mi.material_override = crw_mat
		crw_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		crw_mi.extra_cull_margin = 160.0
		crw_mi.visible = false
		pool_root.add_child(crw_mi)

		_crash_geysers.append({
			"col_node": col_mi,
			"col_mat": col_mat,
			"crown_node": crw_mi,
			"crown_mat": crw_mat,
			"active": false,
			"age": 0.0,
			"dur": 4.4,
			"height": 38.0,
			"scale": 1.0,
		})

func trigger_aircraft_crash_geyser(world_pos: Vector3, impact_vel: Vector3 = Vector3.ZERO, scale_factor: float = 1.0) -> void:
	if not _ocean_active:
		return
	var sc: float = clampf(scale_factor, 0.72, 2.8)
	var idx: int = _crash_geyser_idx
	_crash_geyser_idx = (_crash_geyser_idx + 1) % MAX_CRASH_GEYSERS
	var wy: float = _ocean_y + sample_wave_height(world_pos.x, world_pos.z, sim_time, _is_storm, _is_mirror_lake)
	var lean_v := Vector2(impact_vel.x, impact_vel.z)
	if lean_v.length() > 1.0:
		lean_v = lean_v.normalized() * clampf(lean_v.length() / 75.0, 0.15, 0.92)
	else:
		lean_v = Vector2(0.28, -0.18)

	# Stage 1: Long-life damped tsunami wave ring (5.5s, expanding to 95m) + lingering whitewater crater slick
	_crash_ripples[idx] = Vector4(world_pos.x, wy, world_pos.z, 0.012)
	_crash_ripple_meta[idx] = Vector4(sc, lean_v.x, lean_v.y, 1.0)
	_emit_wake_stroke("", world_pos.x, world_pos.z, 14.0 * clampf(sc, 0.8, 1.5), 10.0 * clampf(sc, 0.8, 1.4), 1.0, 20.0 * clampf(sc, 0.8, 1.5))

	# Stage 2: Towering multi-jet ballistic water column (34-42m TIEs, 68-82m Gozantis!) + outward spray crown
	var base_h: float = _rng.randf_range(34.0, 42.0) * lerpf(1.0, 1.98, clampf((sc - 1.0) / 1.4, 0.0, 1.0))
	if sc < 1.0:
		base_h *= sc
	var dur: float = _rng.randf_range(3.8, 5.2) * lerpf(1.0, 1.15, clampf(sc - 1.0, 0.0, 1.0))
	if idx < _crash_geysers.size():
		var cg: Dictionary = _crash_geysers[idx]
		var col_n: MeshInstance3D = cg["col_node"] as MeshInstance3D
		var col_m: ShaderMaterial = cg["col_mat"] as ShaderMaterial
		var crw_n: MeshInstance3D = cg["crown_node"] as MeshInstance3D
		var crw_m: ShaderMaterial = cg["crown_mat"] as ShaderMaterial
		var ry: float = _rng.randf_range(0.0, TAU)
		var gpos := Vector3(world_pos.x, wy - 0.8, world_pos.z)
		if is_instance_valid(col_n) and col_m != null:
			col_n.global_position = gpos
			col_n.rotation.y = ry
			col_n.visible = true
			col_m.set_shader_parameter("u_age", 0.02)
			col_m.set_shader_parameter("u_height", base_h)
			col_m.set_shader_parameter("u_scale", lerpf(1.0, 1.75, clampf((sc - 1.0) / 1.4, 0.0, 1.0)))
			col_m.set_shader_parameter("u_lean_xz", lean_v)
			col_m.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		if is_instance_valid(crw_n) and crw_m != null:
			crw_n.global_position = gpos
			crw_n.rotation.y = ry + 0.45
			crw_n.visible = true
			crw_m.set_shader_parameter("u_age", 0.02)
			crw_m.set_shader_parameter("u_height", base_h)
			crw_m.set_shader_parameter("u_scale", lerpf(1.0, 1.85, clampf((sc - 1.0) / 1.4, 0.0, 1.0)))
			crw_m.set_shader_parameter("u_lean_xz", lean_v)
			crw_m.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		cg["active"] = true
		cg["age"] = 0.02
		cg["dur"] = dur
		cg["height"] = base_h
		cg["scale"] = sc

	# Stage 3: Falling WaterSprayPool mist curtain & billowing splash droplets
	var is_mob_c: bool = false
	var st_n: Node = get_node_or_null("/root/SquadronState") if is_inside_tree() else null
	if st_n != null and st_n.has_method("is_mobile_mode"):
		is_mob_c = bool(st_n.call("is_mobile_mode"))
	var n_mist: int = 12 if is_mob_c else 26
	var spray_hi := Color(0.86, 0.92, 0.96, 0.95)
	var spray_lo := Color(0.66, 0.74, 0.82, 0.88)
	for mi in range(n_mist):
		var ang: float = (float(mi) / float(n_mist)) * TAU + _rng.randf_range(-0.18, 0.18)
		var rdir := Vector3(cos(ang), 0.0, sin(ang))
		var is_col: bool = (mi % 2 == 0)
		var up_v: float = _rng.randf_range(30.0, 56.0) if is_col else _rng.randf_range(12.0, 28.0)
		var out_v: float = _rng.randf_range(4.0, 15.0) if is_col else _rng.randf_range(16.0, 36.0)
		var lean3 := Vector3(lean_v.x, 0.0, lean_v.y) * _rng.randf_range(8.0, 22.0)
		_spawn_spray_particle(
			Vector3(world_pos.x, wy + 1.2, world_pos.z) + rdir * _rng.randf_range(1.2, 6.5 * sc),
			rdir * (out_v * minf(sc, 1.8)) + Vector3.UP * (up_v * minf(sc, 1.85)) + lean3,
			_rng.randf_range(3.8, 7.2) * minf(sc, 1.8),
			_rng.randf_range(13.0, 24.0) * minf(sc, 1.85),
			_rng.randf_range(1.6, 3.1),
			_rng.randf_range(0.46, 0.70),
			spray_hi if is_col else spray_lo,
			_rng.randf_range(0.0, TAU),
			_rng.randf_range(-1.4, 1.4),
			_rng.randf_range(0.0, 99.0),
			0.0,
			1.15
		)
	register_reflection_flash(
		Vector3(world_pos.x, wy + 18.0 * minf(sc, 1.8), world_pos.z),
		Color(1.0, 0.50, 0.14),
		clampf(2.35 * minf(sc, 1.8), 1.5, 3.6),
		220.0 * minf(sc, 1.85),
		1.25
	)
	_push_ocean_uniforms()

func set_crash_geyser_preview(world_pos: Vector3, impact_vel: Vector3 = Vector3(32.0, -40.0, -24.0), scale_factor: float = 1.0, age_frac: float = 0.24) -> void:
	if not _ocean_active:
		return
	var sc: float = clampf(scale_factor, 0.72, 2.8)
	var af: float = clampf(age_frac, 0.04, 0.88)
	var idx: int = _crash_geyser_idx
	_crash_geyser_idx = (_crash_geyser_idx + 1) % MAX_CRASH_GEYSERS
	var wy: float = _ocean_y + sample_wave_height(world_pos.x, world_pos.z, sim_time, _is_storm, _is_mirror_lake)
	var lean_v := Vector2(impact_vel.x, impact_vel.z)
	if lean_v.length() > 1.0:
		lean_v = lean_v.normalized() * clampf(lean_v.length() / 75.0, 0.15, 0.92)
	else:
		lean_v = Vector2(0.32, -0.22)
	_crash_ripples[idx] = Vector4(world_pos.x, wy, world_pos.z, af * 0.82)
	_crash_ripple_meta[idx] = Vector4(sc, lean_v.x, lean_v.y, 1.0)
	var base_h: float = 39.0 * lerpf(1.0, 1.98, clampf((sc - 1.0) / 1.4, 0.0, 1.0))
	if sc < 1.0:
		base_h *= sc
	if idx < _crash_geysers.size():
		var cg: Dictionary = _crash_geysers[idx]
		var col_n: MeshInstance3D = cg["col_node"] as MeshInstance3D
		var col_m: ShaderMaterial = cg["col_mat"] as ShaderMaterial
		var crw_n: MeshInstance3D = cg["crown_node"] as MeshInstance3D
		var crw_m: ShaderMaterial = cg["crown_mat"] as ShaderMaterial
		var gpos := Vector3(world_pos.x, wy - 0.8, world_pos.z)
		if is_instance_valid(col_n) and col_m != null:
			col_n.global_position = gpos
			col_n.rotation.y = float(idx) * 1.1
			col_n.visible = true
			col_m.set_shader_parameter("u_age", af)
			col_m.set_shader_parameter("u_height", base_h)
			col_m.set_shader_parameter("u_scale", lerpf(1.0, 1.75, clampf((sc - 1.0) / 1.4, 0.0, 1.0)))
			col_m.set_shader_parameter("u_lean_xz", lean_v)
			col_m.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		if is_instance_valid(crw_n) and crw_m != null:
			crw_n.global_position = gpos
			crw_n.rotation.y = float(idx) * 1.1 + 0.5
			crw_n.visible = (af < 0.44)
			crw_m.set_shader_parameter("u_age", af)
			crw_m.set_shader_parameter("u_height", base_h)
			crw_m.set_shader_parameter("u_scale", lerpf(1.0, 1.85, clampf((sc - 1.0) / 1.4, 0.0, 1.0)))
			crw_m.set_shader_parameter("u_lean_xz", lean_v)
			crw_m.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
		cg["active"] = true
		cg["age"] = af * 4.4
		cg["dur"] = 4.4
		cg["height"] = base_h
		cg["scale"] = sc
	# Deterministic billowing spray mist around the geyser column & base
	var spray_c := Color(0.84, 0.90, 0.95, 0.88)
	for mi in range(18):
		var ang: float = (float(mi) / 18.0) * TAU + float(idx) * 0.4
		var rdir := Vector3(cos(ang), 0.0, sin(ang))
		var h_frac: float = float(mi % 5) / 4.0
		var y_off: float = 2.0 + h_frac * base_h * 0.68
		var rad: float = (3.5 + (1.0 - h_frac) * 12.0 + af * 10.0) * minf(sc, 1.6)
		var lean3 := Vector3(lean_v.x, 0.0, lean_v.y) * (h_frac * base_h * 0.28)
		_spawn_spray_particle(
			Vector3(world_pos.x, wy + y_off, world_pos.z) + rdir * rad + lean3,
			rdir * 6.0 + Vector3.UP * 4.0,
			5.2 * minf(sc, 1.5),
			16.0 * minf(sc, 1.6),
			2.2,
			0.38,
			spray_c,
			float(mi) * 0.6,
			0.3,
			float(idx * 23 + mi),
			clampf(af * 0.65, 0.12, 0.52),
			0.6
		)
	if af < 0.65:
		register_reflection_flash(
			Vector3(world_pos.x, wy + 18.0 * minf(sc, 1.8), world_pos.z),
			Color(1.0, 0.52, 0.14),
			clampf(2.25 * minf(sc, 1.8) * (1.0 - af * 0.65), 0.9, 3.4),
			220.0 * minf(sc, 1.85),
			2.5
		)
	_update_spray_pool(0.0, true)
	_push_ocean_uniforms()

func _update_crash_geysers(delta: float) -> void:
	for cg in _crash_geysers:
		if not bool(cg["active"]):
			continue
		var age: float = float(cg["age"]) + delta
		var dur: float = maxf(0.5, float(cg["dur"]))
		cg["age"] = age
		var col_n: MeshInstance3D = cg["col_node"] as MeshInstance3D
		var col_m: ShaderMaterial = cg["col_mat"] as ShaderMaterial
		var crw_n: MeshInstance3D = cg["crown_node"] as MeshInstance3D
		var crw_m: ShaderMaterial = cg["crown_mat"] as ShaderMaterial
		if age >= dur or not is_instance_valid(col_n):
			cg["active"] = false
			if is_instance_valid(col_n):
				col_n.visible = false
			if is_instance_valid(crw_n):
				crw_n.visible = false
			continue
		var u: float = clampf(age / dur, 0.0, 1.0)
		if col_m != null:
			col_m.set_shader_parameter("u_age", u)
		if crw_m != null and is_instance_valid(crw_n):
			crw_m.set_shader_parameter("u_age", u)
			crw_n.visible = (u < 0.48)

func add_bolt_water_impact(world_pos: Vector3, bolt_col: Color, strength: float = 1.0) -> void:
	if not _ocean_active:
		return
	var s_val: float = clampf(strength, 0.25, 2.0)
	var idx: int = _bolt_ripple_idx
	_bolt_ripple_idx = (_bolt_ripple_idx + 1) % MAX_BOLT_RIPPLES
	var wy: float = _ocean_y + sample_wave_height(world_pos.x, world_pos.z, sim_time, _is_storm, _is_mirror_lake)
	_bolt_ripples[idx] = Vector4(world_pos.x, wy, world_pos.z, 0.015)
	_bolt_ripple_cols[idx] = Vector4(bolt_col.r, bolt_col.g, bolt_col.b, s_val)
	_emit_wake_stroke("", world_pos.x, world_pos.z, 1.4, 7.0 * s_val, 0.9, 2.2)
	if idx < _bolt_plumes.size():
		var pl: Dictionary = _bolt_plumes[idx]
		var mi: MeshInstance3D = pl["node"] as MeshInstance3D
		var mat: ShaderMaterial = pl["mat"] as ShaderMaterial
		if is_instance_valid(mi) and mat != null:
			var h_m: float = _rng.randf_range(9.5, 14.5) * clampf(s_val, 0.72, 1.38)
			mi.global_position = Vector3(world_pos.x, wy - 0.5, world_pos.z)
			mi.rotation.y = _rng.randf_range(0.0, TAU)
			mi.visible = true
			pl["active"] = true
			pl["age"] = 0.02
			pl["dur"] = BOLT_PLUME_DURATION * _rng.randf_range(0.92, 1.12)
			pl["height"] = h_m
			pl["strength"] = s_val
			mat.set_shader_parameter("u_age", 0.03)
			mat.set_shader_parameter("u_height", h_m)
			mat.set_shader_parameter("u_strength", s_val)
			mat.set_shader_parameter("u_bolt_col", Color(bolt_col.r, bolt_col.g, bolt_col.b))
			mat.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
	# Burst of silvery-white mist & water droplets fanning outward from the vertical plume
	var spray_col := Color(0.86, 0.91, 0.96, 0.95)
	var mist_col := Color(0.72, 0.80, 0.88, 0.88)
	var n_drops: int = 7 if SquadronState.is_mobile_mode() else 12
	for di in range(n_drops):
		var ang: float = (float(di) / float(n_drops)) * TAU + _rng.randf_range(-0.22, 0.22)
		var rdir := Vector3(cos(ang), 0.0, sin(ang))
		var is_jet: bool = (di % 3 == 0)
		var up_v: float = _rng.randf_range(16.0, 28.0) if is_jet else _rng.randf_range(8.0, 17.0)
		var out_v: float = _rng.randf_range(2.2, 7.5) if is_jet else _rng.randf_range(8.0, 17.0)
		_spawn_spray_particle(
			Vector3(world_pos.x, wy + 0.6, world_pos.z) + rdir * _rng.randf_range(0.5, 2.4),
			rdir * out_v + Vector3.UP * (up_v * clampf(s_val, 0.75, 1.30)),
			_rng.randf_range(1.8, 3.2) * clampf(s_val, 0.8, 1.25),
			_rng.randf_range(5.4, 10.5) * clampf(s_val, 0.8, 1.25),
			_rng.randf_range(0.50, 0.88),
			_rng.randf_range(0.46, 0.68),
			spray_col if is_jet else mist_col,
			_rng.randf_range(0.0, TAU),
			_rng.randf_range(-1.6, 1.6),
			_rng.randf_range(0.0, 99.0),
			0.0,
			1.30
		)
	register_reflection_flash(
		Vector3(world_pos.x, wy + 5.5, world_pos.z),
		bolt_col,
		clampf(1.55 * s_val, 0.85, 2.8),
		130.0 * clampf(s_val, 0.75, 1.5),
		0.42
	)
	_push_ocean_uniforms()

func set_bolt_impact_preview(world_pos: Vector3, bolt_col: Color, age_frac: float = 0.24, strength: float = 1.0) -> void:
	if not _ocean_active:
		return
	var s_val: float = clampf(strength, 0.25, 2.0)
	var a_val: float = clampf(age_frac, 0.02, 0.92)
	var idx: int = _bolt_ripple_idx
	_bolt_ripple_idx = (_bolt_ripple_idx + 1) % MAX_BOLT_RIPPLES
	var wy: float = _ocean_y + sample_wave_height(world_pos.x, world_pos.z, sim_time, _is_storm, _is_mirror_lake)
	_bolt_ripples[idx] = Vector4(world_pos.x, wy, world_pos.z, a_val)
	_bolt_ripple_cols[idx] = Vector4(bolt_col.r, bolt_col.g, bolt_col.b, s_val)
	if idx < _bolt_plumes.size():
		var pl: Dictionary = _bolt_plumes[idx]
		var mi: MeshInstance3D = pl["node"] as MeshInstance3D
		var mat: ShaderMaterial = pl["mat"] as ShaderMaterial
		if is_instance_valid(mi) and mat != null:
			var p_age: float = clampf(a_val * 1.32, 0.08, 0.86)
			var h_m: float = 12.2 * clampf(s_val, 0.75, 1.38)
			mi.global_position = Vector3(world_pos.x, wy - 0.5, world_pos.z)
			mi.rotation.y = float(idx) * 1.15
			mi.visible = (a_val < 0.72)
			pl["active"] = mi.visible
			pl["age"] = p_age * BOLT_PLUME_DURATION
			pl["dur"] = BOLT_PLUME_DURATION
			pl["height"] = h_m
			pl["strength"] = s_val
			mat.set_shader_parameter("u_age", p_age)
			mat.set_shader_parameter("u_height", h_m)
			mat.set_shader_parameter("u_strength", s_val)
			mat.set_shader_parameter("u_bolt_col", Color(bolt_col.r, bolt_col.g, bolt_col.b))
			mat.set_shader_parameter("u_sun_dir", _ocean_sun_dir)
	# Deterministic soft spray mist hugging the active splash column base & crown (only while rising!)
	if a_val < 0.44:
		var spray_col := Color(0.80, 0.86, 0.92, 0.85)
		for di in range(8):
			var ang: float = (float(di) / 8.0) * TAU + float(idx) * 0.55
			var rdir := Vector3(cos(ang), 0.0, sin(ang))
			var lift: float = (1.1 + float(di % 3) * 2.4) * sin(clampf(a_val * 2.4, 0.15, 0.92) * PI)
			var rad: float = 1.4 + a_val * 7.2 + float(di % 2) * 1.1
			_spawn_spray_particle(
				Vector3(world_pos.x, wy + lift, world_pos.z) + rdir * rad,
				rdir * 4.2 + Vector3.UP * 4.5,
				3.2 * s_val,
				9.0 * s_val,
				0.82,
				0.30,
				spray_col,
				float(di) * 0.7,
				0.4,
				float(idx * 17 + di),
				clampf(a_val * 0.55, 0.08, 0.48),
				0.6
			)
	if a_val < 0.55:
		register_reflection_flash(
			Vector3(world_pos.x, wy + 5.5, world_pos.z),
			bolt_col,
			clampf(1.50 * s_val * (1.0 - a_val * 0.75), 0.7, 2.6),
			130.0 * clampf(s_val, 0.75, 1.5),
			2.0
		)
	_update_spray_pool(0.0, true)
	_push_ocean_uniforms()

func _update_bolt_plumes(delta: float) -> void:
	for pl in _bolt_plumes:
		if not bool(pl["active"]):
			continue
		var age: float = float(pl["age"]) + delta
		var dur: float = maxf(0.15, float(pl["dur"]))
		pl["age"] = age
		var mi: MeshInstance3D = pl["node"] as MeshInstance3D
		var mat: ShaderMaterial = pl["mat"] as ShaderMaterial
		if age >= dur or not is_instance_valid(mi):
			pl["active"] = false
			if is_instance_valid(mi):
				mi.visible = false
			continue
		var u: float = clampf(age / dur, 0.0, 1.0)
		if mat != null:
			mat.set_shader_parameter("u_age", u)

func set_scarif_bathymetry(tex: ImageTexture, center_xz: Vector2, size_val: float) -> void:
	if tex != null and not _cached_shore_is_reef:
		_cached_shore_tex = tex
		_cached_shore_center = center_xz
		_cached_shore_size = maxf(100.0, size_val)
		if _open_sea != null and is_instance_valid(_open_sea):
			_open_sea.call("set_shore", tex, center_xz, _cached_shore_size, false)
	if _near_mat != null and tex != null:
		_near_mat.set_shader_parameter("scarif_bathymetry_tex", tex)
		_near_mat.set_shader_parameter("has_bathymetry", 1.0)
		_near_mat.set_shader_parameter("bathy_center_xz", center_xz)
		_near_mat.set_shader_parameter("bathy_size", maxf(100.0, size_val))

func set_scarif_reef_map(tex: ImageTexture, center_xz: Vector2, size_val: float) -> void:
	if tex == null:
		return
	_cached_shore_tex = tex
	_cached_shore_center = center_xz
	_cached_shore_size = maxf(100.0, size_val)
	_cached_shore_is_reef = true
	if _open_sea != null and is_instance_valid(_open_sea):
		_open_sea.call("set_shore", tex, center_xz, _cached_shore_size, true)

func setup_ocean(parent_root: Node3D, mode: String, ocean_y: float, sun_dir: Vector3, haze_col: Color) -> void:
	if _ocean_root != null and is_instance_valid(_ocean_root):
		set_open_sea([])
		_ocean_root.queue_free()
		_ocean_root = null
	_open_sea = null
	_wake_prev_pts.clear()
	_cached_shore_is_reef = false
	_cached_shore_tex = null
	_ocean_mode = mode.to_lower()
	_is_storm = (_ocean_mode == "kamino")
	_is_mirror_lake = (_ocean_mode == "narkina_5")
	_ocean_y = ocean_y
	_ocean_active = true
	_init_wake_buffer()
	_last_wake_pos = Vector3(1e9, 1e9, 1e9)
	_wake_spawn_cd = 0.0
	_spindrift_cd = 0.0
	_we_drove_atmo_fx = false

	var host: Node3D = parent_root if (parent_root != null and is_instance_valid(parent_root)) else self
	_ocean_root = Node3D.new()
	_ocean_root.name = "WaterLightningOcean"
	host.add_child(_ocean_root)

	var sdir: Vector3 = sun_dir.normalized() if sun_dir.length_squared() > 0.001 else (
		Vector3(-0.34, 0.30, -0.89).normalized() if _is_storm else Vector3(-0.32, 0.44, -0.84).normalized()
	)
	_ocean_sun_dir = sdir
	var is_mon_cala: bool = (_ocean_mode == "mon_cala" or _ocean_mode == "mon_calamari")
	var deep_c: Color = Color(0.010, 0.026, 0.040) if _is_storm else (Color(0.042, 0.072, 0.102) if _is_mirror_lake else (Color(0.008, 0.12, 0.28) if is_mon_cala else Color(0.01, 0.16, 0.34)))
	var shallow_c: Color = Color(0.034, 0.078, 0.100) if _is_storm else (Color(0.088, 0.130, 0.172) if _is_mirror_lake else (Color(0.03, 0.42, 0.58) if is_mon_cala else Color(0.04, 0.62, 0.68)))
	var reef_c: Color = Color(0.14, 0.78, 0.74)
	var foam_c: Color = Color(0.68, 0.78, 0.84) if _is_storm else (Color(0.84, 0.88, 0.92) if _is_mirror_lake else Color(0.94, 0.98, 1.0))
	var haz_c: Color = (
		haze_col if (haze_col.r + haze_col.g + haze_col.b) > 0.45 else Color(0.24, 0.34, 0.44)
	) if _is_storm else (
		haze_col if (haze_col.r + haze_col.g + haze_col.b) > 0.01 else (Color(0.546, 0.596, 0.652) if _is_mirror_lake else Color(0.62, 0.86, 0.96))
	)
	if _is_storm:
		_kamino_haze_col = haz_c
	var pier_zones: Array[Vector4] = []
	if _is_storm:
		pier_zones.append(Vector4(0.0, -900.0, 155.0, 1.0))
		pier_zones.append(Vector4(-640.0, -760.0, 115.0, 1.0))
		pier_zones.append(Vector4(660.0, -820.0, 120.0, 1.0))
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))
	else:
		for _pz_i in range(6):
			pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))

	var near_sh := Shader.new()
	near_sh.code = CinemaFX.with_engine_haze(NEAR_OCEAN_SHADER)
	_near_mat = ShaderMaterial.new()
	_near_mat.shader = near_sh
	_near_mat.set_shader_parameter("deep_col", deep_c)
	_near_mat.set_shader_parameter("shallow_col", shallow_c)
	_near_mat.set_shader_parameter("reef_col", reef_c)
	_near_mat.set_shader_parameter("foam_col", foam_c)
	_near_mat.set_shader_parameter("haze_col", haz_c)
	_near_mat.set_shader_parameter("sun_dir", sdir)
	var near_half_ext: float = 4800.0 if is_mon_cala else (4400.0 if _is_mirror_lake else (NEAR_SIZE * 0.5))
	_near_mat.set_shader_parameter("world_size", 18000.0 if is_mon_cala else (9600.0 if _is_mirror_lake else 5600.0))
	_near_mat.set_shader_parameter("near_extent", near_half_ext)
	_near_mat.set_shader_parameter("is_storm", 1.0 if _is_storm else 0.0)
	_near_mat.set_shader_parameter("is_mirror_lake", 1.0 if _is_mirror_lake else 0.0)
	_near_mat.set_shader_parameter("is_mon_cala", 1.0 if is_mon_cala else 0.0)
	_near_mat.set_shader_parameter("u_wave_time", sim_time)
	_near_mat.set_shader_parameter("lightning_boost", 0.0)
	_near_mat.set_shader_parameter("lightning_pos", Vector3(0.0, _ocean_y, 0.0))
	_near_mat.set_shader_parameter("has_wake", 0.0)
	_near_mat.set_shader_parameter("has_bolt_ripples", 0.0)
	_near_mat.set_shader_parameter("has_crash_ripples", 0.0)
	_near_mat.set_shader_parameter("has_spot_pools", 0.0)
	_near_mat.set_shader_parameter("has_bathymetry", 0.0)
	_near_mat.set_shader_parameter("mobile_mode", 1.0 if SquadronState.is_mobile_mode() else 0.0)
	_near_mat.set_shader_parameter("wake_points", _wake_points)
	_near_mat.set_shader_parameter("wake_dirs", _wake_dirs)
	_near_mat.set_shader_parameter("bolt_ripples", _bolt_ripples)
	_near_mat.set_shader_parameter("bolt_ripple_cols", _bolt_ripple_cols)
	_near_mat.set_shader_parameter("crash_ripples", _crash_ripples)
	_near_mat.set_shader_parameter("crash_ripple_meta", _crash_ripple_meta)
	_near_mat.set_shader_parameter("pier_zones", pier_zones)
	_near_mat.set_shader_parameter("pier_yaws", _pier_yaws)
	_near_mat.set_shader_parameter("spot_pools", _spot_pools)
	_near_mat.set_shader_parameter("spot_cols", _spot_cols)
	_near_mat.set_shader_parameter("has_refl_flashes", 0.0)
	_near_mat.set_shader_parameter("refl_flash_pos", _refl_flash_pos)
	_near_mat.set_shader_parameter("refl_flash_col", _refl_flash_col)
	_refl_dirty = false

	var is_mob_o: bool = SquadronState.is_mobile_mode()
	var is_mob_perf_o: bool = is_mob_o and SquadronState.mobile_gfx_quality == "performance"
	var near_subdiv: int = 48 if is_mob_perf_o else (80 if is_mob_o else NEAR_SUBDIV)
	var near_pm := PlaneMesh.new()
	near_pm.size = Vector2(near_half_ext * 2.0, near_half_ext * 2.0)
	near_pm.subdivide_width = near_subdiv
	near_pm.subdivide_depth = near_subdiv
	_near_ocean = MeshInstance3D.new()
	_near_ocean.name = "NearGerstnerOcean"
	_near_ocean.mesh = near_pm
	_near_ocean.material_override = _near_mat
	_near_ocean.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_near_ocean.extra_cull_margin = 96.0
	_near_ocean.position = Vector3(0.0, _ocean_y, 0.0)
	_ocean_root.add_child(_near_ocean)

	var far_sh := Shader.new()
	far_sh.code = CinemaFX.with_engine_haze(FAR_OCEAN_SHADER)
	_far_mat = ShaderMaterial.new()
	_far_mat.shader = far_sh
	_far_mat.set_shader_parameter("deep_col", deep_c)
	_far_mat.set_shader_parameter("shallow_col", shallow_c)
	_far_mat.set_shader_parameter("reef_col", reef_c)
	_far_mat.set_shader_parameter("foam_col", foam_c)
	_far_mat.set_shader_parameter("haze_col", haz_c)
	_far_mat.set_shader_parameter("sun_dir", sdir)
	_far_mat.set_shader_parameter("world_size", 18000.0 if is_mon_cala else 5600.0)
	_far_mat.set_shader_parameter("is_storm", 1.0 if _is_storm else 0.0)
	_far_mat.set_shader_parameter("is_mirror_lake", 1.0 if _is_mirror_lake else 0.0)
	_far_mat.set_shader_parameter("u_wave_time", sim_time)
	_far_mat.set_shader_parameter("lightning_boost", 0.0)
	_far_mat.set_shader_parameter("near_center_xz", Vector2.ZERO)
	_far_mat.set_shader_parameter("near_half_size", near_half_ext - 4.0)

	var far_pm := PlaneMesh.new()
	far_pm.size = Vector2(FAR_SIZE, FAR_SIZE)
	far_pm.subdivide_width = FAR_SUBDIV
	far_pm.subdivide_depth = FAR_SUBDIV
	_far_ocean = MeshInstance3D.new()
	_far_ocean.name = "FarHorizonOcean"
	_far_ocean.mesh = far_pm
	_far_ocean.material_override = _far_mat
	_far_ocean.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_far_ocean.position = Vector3(0.0, _ocean_y - 0.12, 0.0)
	_ocean_root.add_child(_far_ocean)

	var sea_kind: String = "mon_cala" if _ocean_mode == "mon_calamari" else _ocean_mode
	if _SeaSurface.is_wanted(sea_kind):
		_open_sea = _SeaSurface.new()
		_ocean_root.add_child(_open_sea)
		_open_sea.call("setup", self, sea_kind, _ocean_y)
		if not _cached_pier_zones.is_empty():
			_open_sea.call("set_pier_zones", _cached_pier_zones, _cached_pier_yaws)
		if not _cached_spot_pools.is_empty():
			_open_sea.call("set_searchlight_pools", _cached_spot_pools, _cached_spot_cols)
		if _cached_shore_tex != null:
			_open_sea.call("set_shore", _cached_shore_tex, _cached_shore_center, _cached_shore_size, _cached_shore_is_reef)

	_setup_spray_pool(_ocean_root)
	_setup_bolt_plume_pool(_ocean_root)
	_setup_crash_geyser_pool(_ocean_root)

func _setup_spray_pool(parent: Node3D) -> void:
	var spray_sh := Shader.new()
	spray_sh.code = SPRAY_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = spray_sh

	var quad := QuadMesh.new()
	quad.size = Vector2(1.0, 1.0)

	_spray_mm = MultiMesh.new()
	_spray_mm.transform_format = MultiMesh.TRANSFORM_3D
	_spray_mm.use_colors = true
	_spray_mm.use_custom_data = true
	_spray_mm.mesh = quad
	var is_mob_sp: bool = SquadronState.is_mobile_mode()
	_spray_pool_size = 36 if (is_mob_sp and SquadronState.mobile_gfx_quality == "performance") else (72 if is_mob_sp else SPRAY_POOL_SIZE)
	_spray_mm.instance_count = _spray_pool_size
	_spray_mm.visible_instance_count = _spray_pool_size

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "WaterSprayPool"
	mmi.multimesh = _spray_mm
	mmi.material_override = smat
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.extra_cull_margin = 5000.0
	parent.add_child(mmi)
	_spray_mmi = mmi

	_spray_pool.clear()
	_spray_cursor = 0
	var zero_xf := Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * 0.001), Vector3(0.0, -9999.0, 0.0))
	for i in range(_spray_pool_size):
		_spray_pool.append({
			"active": false,
			"pos": Vector3(0.0, -9999.0, 0.0),
			"vel": Vector3.ZERO,
			"age": 0.0,
			"max_age": 1.0,
			"s0": 2.0,
			"s1": 10.0,
			"rot": 0.0,
			"rot_spd": 0.0,
			"seed": float(i) * 1.37,
			"alpha": 0.85,
			"color": Color(0.95, 0.99, 1.0, 1.0),
			"grav_scale": 1.0,
		})
		_spray_mm.set_instance_transform(i, zero_xf)
		_spray_mm.set_instance_color(i, Color(1.0, 1.0, 1.0, 0.0))
		_spray_mm.set_instance_custom_data(i, Color(1.0, 0.0, 0.0, 0.0))

func _snap_ocean_to(pos: Vector3) -> void:
	if _near_ocean == null or not is_instance_valid(_near_ocean):
		return
	var sx: float = floor(pos.x / 8.0 + 0.5) * 8.0
	var sz: float = floor(pos.z / 8.0 + 0.5) * 8.0
	_near_ocean.position = Vector3(sx, _ocean_y, sz)
	if _far_ocean != null and is_instance_valid(_far_ocean):
		_far_ocean.position = Vector3(sx, _ocean_y - 0.12, sz)
	if _far_mat != null:
		_far_mat.set_shader_parameter("near_center_xz", Vector2(sx, sz))

func _push_ocean_uniforms() -> void:
	if _is_storm:
		var target_haze: Color = Color(0.24, 0.34, 0.44)
		var wenv: WorldEnvironment = _find_world_env()
		if wenv != null and wenv.environment != null:
			var env: Environment = wenv.environment
			if env.sky != null:
				var sky_sm: ShaderMaterial = env.sky.sky_material as ShaderMaterial
				if sky_sm != null:
					var h_var: Variant = sky_sm.get_shader_parameter("horizon_col")
					if h_var is Color:
						var hc: Color = h_var as Color
						if (hc.r + hc.g + hc.b) > 0.35:
							target_haze = hc
			elif (env.fog_light_color.r + env.fog_light_color.g + env.fog_light_color.b) > 0.35:
				target_haze = env.fog_light_color
		_kamino_haze_col = target_haze
	if _near_mat != null:
		var wake_on: float = 0.0
		for i in range(MAX_WAKE_POINTS):
			if _wake_points[i].w > 0.01:
				wake_on = 1.0
				break
		var bolt_on: float = 0.0
		for bi in range(MAX_BOLT_RIPPLES):
			var bw: float = _bolt_ripples[bi].w
			if bw > 0.001 and bw < 0.999:
				bolt_on = 1.0
				break
		var crash_on: float = 0.0
		for ci in range(MAX_CRASH_GEYSERS):
			var cw: float = _crash_ripples[ci].w
			if _crash_ripple_meta[ci].w > 0.5 and cw > 0.001 and cw < 0.999:
				crash_on = 1.0
				break
		_near_mat.set_shader_parameter("u_wave_time", sim_time)
		_near_mat.set_shader_parameter("has_wake", wake_on)
		_near_mat.set_shader_parameter("has_bolt_ripples", bolt_on)
		_near_mat.set_shader_parameter("has_crash_ripples", crash_on)
		_near_mat.set_shader_parameter("wake_points", _wake_points)
		_near_mat.set_shader_parameter("wake_dirs", _wake_dirs)
		_near_mat.set_shader_parameter("bolt_ripples", _bolt_ripples)
		_near_mat.set_shader_parameter("bolt_ripple_cols", _bolt_ripple_cols)
		_near_mat.set_shader_parameter("crash_ripples", _crash_ripples)
		_near_mat.set_shader_parameter("crash_ripple_meta", _crash_ripple_meta)
		_near_mat.set_shader_parameter("lightning_boost", _current_lt_boost)
		_near_mat.set_shader_parameter("lightning_pos", _current_lt_pos)
		if _is_storm:
			_near_mat.set_shader_parameter("haze_col", _kamino_haze_col)
	if _far_mat != null:
		_far_mat.set_shader_parameter("u_wave_time", sim_time)
		_far_mat.set_shader_parameter("lightning_boost", _current_lt_boost)
		if _is_storm:
			_far_mat.set_shader_parameter("haze_col", _kamino_haze_col)

func _push_wake_point(wx: float, wy: float, wz: float, strength: float = 1.0, dir_info: Vector4 = Vector4(0.0, -1.0, 0.0, 0.0)) -> void:
	_wake_points[_wake_write_idx] = Vector4(wx, wy, wz, clampf(strength, 0.0, 1.0))
	_wake_dirs[_wake_write_idx] = dir_info
	_wake_write_idx = (_wake_write_idx + 1) % MAX_WAKE_POINTS
	_last_wake_pos = Vector3(wx, wy, wz)

func _spawn_spray_particle(pos: Vector3, vel: Vector3, s0: float, s1: float, max_age: float,
		alpha_gain: float, col: Color, rot: float, rot_spd: float, seed_val: float, initial_age: float = 0.0, grav_scale: float = 1.0) -> void:
	if _spray_pool.is_empty():
		return
	var idx: int = _spray_cursor
	_spray_cursor = (_spray_cursor + 1) % _spray_pool_size
	var p: Dictionary = _spray_pool[idx]
	p["active"] = true
	p["pos"] = pos
	p["vel"] = vel
	p["age"] = initial_age
	p["max_age"] = maxf(max_age, 0.1)
	p["s0"] = s0
	p["s1"] = s1
	p["rot"] = rot
	p["rot_spd"] = rot_spd
	p["seed"] = seed_val
	p["alpha"] = alpha_gain
	p["color"] = col
	p["grav_scale"] = grav_scale

func _update_spray_pool(delta: float, freeze_motion: bool) -> void:
	if _spray_mm == null or _spray_pool.is_empty():
		return
	_spray_tick += 1
	var zero_xf := Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * 0.001), Vector3(0.0, -9999.0, 0.0))
	var gravity: float = 20.0
	for i in range(_spray_pool_size):
		var p: Dictionary = _spray_pool[i]
		if not bool(p["active"]):
			_spray_mm.set_instance_transform(i, zero_xf)
			_spray_mm.set_instance_custom_data(i, Color(1.0, 0.0, 0.0, 0.0))
			continue
		if not freeze_motion and delta > 0.0:
			var age: float = float(p["age"]) + delta
			var max_age: float = float(p["max_age"])
			if age >= max_age:
				p["active"] = false
				_spray_mm.set_instance_transform(i, zero_xf)
				_spray_mm.set_instance_custom_data(i, Color(1.0, 0.0, 0.0, 0.0))
				continue
			var vel: Vector3 = p["vel"]
			vel.y -= gravity * float(p.get("grav_scale", 1.0)) * delta
			vel *= maxf(0.0, 1.0 - delta * 0.85)
			var pos: Vector3 = p["pos"] + vel * delta
			var wy: float
			if not p.has("wave_y") or (i & 3) == (_spray_tick & 3):
				wy = _ocean_y + sample_wave_height(pos.x, pos.z, sim_time, _is_storm, _is_mirror_lake)
				p["wave_y"] = wy
			else:
				wy = float(p["wave_y"])
			if pos.y < wy - 0.5:
				pos.y = wy - 0.5
				vel.y = absf(vel.y) * 0.18
			p["age"] = age
			p["vel"] = vel
			p["pos"] = pos
			p["rot"] = float(p["rot"]) + float(p["rot_spd"]) * delta
		var frac: float = clampf(float(p["age"]) / float(p["max_age"]), 0.0, 1.0)
		var sz: float = lerpf(float(p["s0"]), float(p["s1"]), pow(frac, 0.72))
		var b := Basis.IDENTITY.scaled(Vector3(sz, sz, sz))
		var xf := Transform3D(b, p["pos"])
		_spray_mm.set_instance_transform(i, xf)
		_spray_mm.set_instance_color(i, p["color"])
		_spray_mm.set_instance_custom_data(i, Color(frac, float(p["rot"]), float(p["seed"]), float(p["alpha"])))

func _spawn_rooster_tail_burst(contact_pos: Vector3, ship_fwd: Vector3, out_dir: Vector3, ship_spd: float, skim_k: float) -> void:
	var spray_base_col := Color(0.76, 0.88, 0.98, 1.0) if _is_storm else Color(0.95, 0.99, 1.0, 1.0)
	var mist_col := Color(0.68, 0.82, 0.94, 0.92) if _is_storm else Color(0.84, 0.97, 1.0, 0.95)
	var storm_h: float = 1.25 if _is_storm else 1.0
	var storm_sz: float = 1.24 if _is_storm else 1.0
	var count: int = (4 if _is_storm else 3) if skim_k < 0.55 else (6 if _is_storm else 5)
	for _i in range(count):
		var back_spd: float = ship_spd * _rng.randf_range(0.18, 0.42)
		var up_spd: float = _rng.randf_range(12.0, 26.0) * (0.65 + skim_k * 0.65) * storm_h
		var side_spd: float = _rng.randf_range(4.0, 14.0) * (0.7 + skim_k * 0.5)
		var jitter := Vector3(_rng.randf_range(-1.6, 1.6), _rng.randf_range(0.0, 1.2), _rng.randf_range(-1.6, 1.6))
		var vel: Vector3 = -ship_fwd * back_spd + Vector3.UP * up_spd + out_dir * side_spd + jitter * 2.2
		var is_core: bool = (_rng.randf() < 0.55)
		_spawn_spray_particle(
			contact_pos + Vector3(0.0, 0.8, 0.0) + jitter * 0.65,
			vel,
			(_rng.randf_range(1.0, 2.4) if is_core else _rng.randf_range(1.8, 3.4)) * storm_sz,
			(_rng.randf_range(3.2, 6.2) if is_core else _rng.randf_range(4.8, 8.5)) * storm_sz,
			_rng.randf_range(0.72, 1.15) if is_core else _rng.randf_range(1.05, 1.65),
			_rng.randf_range(0.46, 0.62) if is_core else _rng.randf_range(0.36, 0.50),
			spray_base_col if is_core else mist_col,
			_rng.randf_range(0.0, TAU),
			_rng.randf_range(-1.4, 1.4),
			_rng.randf_range(0.0, 99.0)
		)

func _spawn_belly_impact_splash(pos: Vector3, ship_fwd: Vector3) -> void:
	var spray_col := Color(0.80, 0.90, 0.99, 1.0) if _is_storm else Color(0.95, 0.99, 1.0, 1.0)
	for i in range(40):
		var ang: float = (float(i) / 40.0) * TAU + _rng.randf_range(-0.12, 0.12)
		var ring_dir := Vector3(cos(ang), 0.0, sin(ang))
		var vel: Vector3 = ring_dir * _rng.randf_range(16.0, 42.0) + Vector3.UP * _rng.randf_range(20.0, 48.0) - ship_fwd * _rng.randf_range(5.0, 18.0)
		_spawn_spray_particle(
			pos + ring_dir * _rng.randf_range(1.0, 6.0) + Vector3.UP * 1.0,
			vel,
			_rng.randf_range(4.0, 7.5),
			_rng.randf_range(18.0, 30.0),
			_rng.randf_range(0.95, 1.75),
			_rng.randf_range(0.72, 0.95),
			spray_col,
			_rng.randf_range(0.0, TAU),
			_rng.randf_range(-1.8, 1.8),
			_rng.randf_range(0.0, 99.0)
		)

func update_water_physics(delta: float, players: Array, _vfx: Node3D, _hud_map: Dictionary) -> void:
	if not _ocean_active:
		return
	var dt: float = maxf(delta, 0.0)
	sim_time += dt

	# Age active wake points smoothly down to 0 (mirror lake wakes linger longer for long trailing V-ribbons!).
	var wake_decay: float = 0.22 if _is_mirror_lake else 0.42
	for i in range(MAX_WAKE_POINTS):
		var wk: Vector4 = _wake_points[i]
		if wk.w > 0.0:
			wk.w = maxf(0.0, wk.w - dt * wake_decay)
			_wake_points[i] = wk

	# Age active laser bolt water-impact shockwave rings.
	for bi in range(MAX_BOLT_RIPPLES):
		var br: Vector4 = _bolt_ripples[bi]
		if br.w > 0.001 and br.w < 1.0:
			br.w += dt / BOLT_RIPPLE_DURATION
			if br.w >= 1.0:
				br.w = 0.0
			_bolt_ripples[bi] = br
	_update_bolt_plumes(dt)

	# Age long-life aircraft crash tsunami wave rings & multi-stage geyser columns.
	for ci in range(MAX_CRASH_GEYSERS):
		var cr: Vector4 = _crash_ripples[ci]
		if _crash_ripple_meta[ci].w > 0.5 and cr.w > 0.001 and cr.w < 1.0:
			cr.w += dt / CRASH_RIPPLE_DURATION
			if cr.w >= 1.0:
				cr.w = 0.0
				var cm: Vector4 = _crash_ripple_meta[ci]
				cm.w = 0.0
				_crash_ripple_meta[ci] = cm
			_crash_ripples[ci] = cr
	_update_crash_geysers(dt)

	_wake_spawn_cd = maxf(0.0, _wake_spawn_cd - dt)
	_spray_cd = maxf(0.0, _spray_cd - dt)
	_splash_sfx_cd = maxf(0.0, _splash_sfx_cd - dt)

	var anchor_set: bool = false
	var primary_pos: Vector3 = Vector3.ZERO
	var any_skim: bool = false
	var max_skim_k: float = 0.0
	var skim_clr: float = SKIM_CLEARANCE_STORM if _is_storm else SKIM_CLEARANCE_CALM

	for raw_pl in players:
		if raw_pl == null or not is_instance_valid(raw_pl) or not (raw_pl is Node3D):
			continue
		var pl: Node3D = raw_pl as Node3D
		if "alive" in pl and not bool(pl.get("alive")):
			continue
		if not anchor_set:
			_snap_ocean_to(pl.global_position)
			primary_pos = pl.global_position
			anchor_set = true
		var in_prev: bool = ("_in_preview" in pl and bool(pl.get("_in_preview")))
		var extent: float = 12.0
		if "_extent" in pl:
			extent = maxf(4.0, float(pl.get("_extent")))
		var ship_spd: float = 95.0
		if "speed" in pl:
			ship_spd = maxf(20.0, float(pl.get("speed")))

		var basis: Basis = pl.global_transform.basis
		var fwd: Vector3 = (-basis.z).normalized()
		var right: Vector3 = basis.x.normalized()
		var up: Vector3 = basis.y.normalized()

		var left_tip: Vector3 = pl.global_transform * Vector3(-extent * 0.48, 0.0, 0.0)
		var right_tip: Vector3 = pl.global_transform * Vector3(extent * 0.48, 0.0, 0.0)
		var belly_pt: Vector3 = pl.global_position - up * (extent * 0.14)

		var wy_l: float = _ocean_y + sample_wave_height(left_tip.x, left_tip.z, sim_time, _is_storm, _is_mirror_lake)
		var wy_r: float = _ocean_y + sample_wave_height(right_tip.x, right_tip.z, sim_time, _is_storm, _is_mirror_lake)
		var wy_b: float = _ocean_y + sample_wave_height(belly_pt.x, belly_pt.z, sim_time, _is_storm, _is_mirror_lake)

		var cl_l: float = left_tip.y - wy_l
		var cl_r: float = right_tip.y - wy_r
		var cl_b: float = belly_pt.y - wy_b

		if cl_b < BELLY_IMPACT_DEPTH:
			if not in_prev:
				_spawn_belly_impact_splash(Vector3(belly_pt.x, wy_b, belly_pt.z), fwd)
				_push_wake_point(belly_pt.x, wy_b, belly_pt.z, 1.0)
				_emit_wake_stroke("", belly_pt.x, belly_pt.z, 8.0, 8.0, 1.0, 12.0)
				if pl.has_method("apply_collision_bounce"):
					pl.call("apply_collision_bounce", Vector3.UP, 18.0, "WATER IMPACT - PULL UP!")
				if _splash_sfx_cd <= 0.0:
					_splash_sfx_cd = 0.75
					_play_sfx_safe("shield_break", -15.5)
			continue

		var ship_id_s: String = str(pl.get_instance_id())
		var left_skim: bool = (cl_l <= skim_clr and cl_b > BELLY_SKIM_MIN)
		var right_skim: bool = (cl_r <= skim_clr and cl_b > BELLY_SKIM_MIN)
		var downwash_alt: float = MIRROR_OVERHEAD_WAKE_ALT if _is_mirror_lake else 18.0
		if not (left_skim or right_skim) and cl_b > BELLY_SKIM_MIN and cl_b <= downwash_alt:
			var dw_k: float = clampf(1.0 - (cl_b / downwash_alt), 0.12, 1.0)
			var dw_r: float = 3.0 + 0.25 * extent
			var dw_p: float = 0.25 + 0.9 * dw_k * dw_k
			_emit_wake_stroke("dw_" + ship_id_s, pl.global_position.x, pl.global_position.z, dw_r, dw_p, minf(0.35, 0.35 * dw_k), dw_r * 1.2)
		if _is_mirror_lake and not (left_skim or right_skim) and cl_b > BELLY_SKIM_MIN and cl_b <= MIRROR_OVERHEAD_WAKE_ALT:
			# Narkina 5 overhead aerodynamic downwash V-wake & mist trail when flying low over mirror lake!
			var alt_k: float = clampf(1.0 - (cl_b / MIRROR_OVERHEAD_WAKE_ALT), 0.18, 1.0)
			var wash_pos := Vector3(pl.global_position.x, wy_b, pl.global_position.z)
			if _wake_spawn_cd <= 0.0 or wash_pos.distance_to(_last_wake_pos) >= 12.0:
				var f2 := Vector2(fwd.x, fwd.z)
				if f2.length_squared() > 0.001:
					f2 = f2.normalized()
				else:
					f2 = Vector2(0.0, -1.0)
				var sp_w: float = clampf(0.72 + extent * 0.032 + (1.0 - alt_k) * 0.35, 0.75, 1.65)
				_push_wake_point(wash_pos.x, wy_b, wash_pos.z, clampf(0.38 + alt_k * 0.62, 0.38, 1.0), Vector4(f2.x, f2.y, sp_w, alt_k))
				_wake_spawn_cd = 0.075
			if cl_b <= 24.0 and _spray_cd <= 0.0:
				_spawn_rooster_tail_burst(wash_pos - fwd * (extent * 0.35), fwd, right if (_rng.randf() > 0.5) else -right, ship_spd, alt_k * 0.62)
				_spray_cd = 0.065
		if left_skim or right_skim:
			var skim_l_k: float = clampf(1.0 - maxf(cl_l, 0.0) / skim_clr, 0.25, 1.0) if left_skim else 0.0
			var skim_r_k: float = clampf(1.0 - maxf(cl_r, 0.0) / skim_clr, 0.25, 1.0) if right_skim else 0.0
			var skim_k: float = maxf(skim_l_k, skim_r_k)
			any_skim = true
			max_skim_k = maxf(max_skim_k, skim_k)
			if left_skim:
				_emit_wake_stroke("wl_" + ship_id_s, left_tip.x, left_tip.z, 2.2, 2.9 * skim_l_k, 0.85 * skim_l_k, 3.2)
			if right_skim:
				_emit_wake_stroke("wr_" + ship_id_s, right_tip.x, right_tip.z, 2.2, 2.9 * skim_r_k, 0.85 * skim_r_k, 3.2)

			var contact_tip: Vector3 = Vector3(left_tip.x, wy_l, left_tip.z) if skim_l_k >= skim_r_k else Vector3(right_tip.x, wy_r, right_tip.z)
			if _wake_spawn_cd <= 0.0 or contact_tip.distance_to(_last_wake_pos) >= 6.5:
				var f2s := Vector2(fwd.x, fwd.z)
				var d_inf := Vector4(f2s.normalized().x, f2s.normalized().y, 1.05, 1.0) if (_is_mirror_lake and f2s.length_squared() > 0.001) else Vector4(0.0, -1.0, 0.0, 0.0)
				_push_wake_point(contact_tip.x, contact_tip.y, contact_tip.z, 1.0, d_inf)
				_wake_spawn_cd = 0.055

			if _spray_cd <= 0.0:
				if left_skim:
					_spawn_rooster_tail_burst(Vector3(left_tip.x, wy_l, left_tip.z), fwd, -right, ship_spd, skim_l_k)
				if right_skim:
					_spawn_rooster_tail_burst(Vector3(right_tip.x, wy_r, right_tip.z), fwd, right, ship_spd, skim_r_k)
				_spray_cd = 0.032

			if not in_prev:
				# Subtle hydroplane speed drag & gentle roll cushion keeping player in control.
				if "speed" in pl:
					pl.set("speed", maxf(48.0, float(pl.get("speed")) * (1.0 - 0.14 * skim_k * dt)))
				var roll_sign: float = (1.0 if skim_l_k >= skim_r_k else -1.0)
				if left_skim and right_skim:
					roll_sign = 0.0
				if absf(roll_sign) > 0.01:
					var roll_rot := Basis(fwd, roll_sign * 0.18 * skim_k * dt)
					pl.global_transform.basis = (roll_rot * pl.global_transform.basis).orthonormalized()
				if pl.has_method("add_camera_shake"):
					pl.call("add_camera_shake", 0.14)

	if _is_storm and anchor_set:
		_spindrift_cd -= dt
		if _spindrift_cd <= 0.0:
			var base_cd: float = 0.14 if SquadronState.is_mobile_mode() else 0.075
			_spindrift_cd = base_cd * (2.0 if any_skim else 1.0)
			var mist_c := Color(0.68, 0.80, 0.90, 0.90)
			var wind_dir := Vector3(-0.90, 0.22, 0.38) if (_open_sea != null and is_instance_valid(_open_sea) and _open_sea.visible) else Vector3(0.82, 0.22, 0.57)
			var spawned_crests: int = 0
			for _probe in range(6):
				var ang: float = _rng.randf_range(0.0, TAU)
				var dist: float = _rng.randf_range(68.0, 420.0)
				var px: float = primary_pos.x + cos(ang) * dist
				var pz: float = primary_pos.z + sin(ang) * dist
				var wh: float = sample_wave_height(px, pz, sim_time, true)
				if wh > 8.5:
					var puffs: int = 1 if (any_skim or SquadronState.is_mobile_mode()) else _rng.randi_range(1, 2)
					for _pf in range(puffs):
						var p_off := Vector3(_rng.randf_range(-6.0, 6.0), _rng.randf_range(0.6, 2.6), _rng.randf_range(-6.0, 6.0))
						var p_vel := wind_dir * _rng.randf_range(24.0, 32.0) + Vector3(_rng.randf_range(-3.0, 3.0), _rng.randf_range(1.2, 3.8), _rng.randf_range(-3.0, 3.0))
						_spawn_spray_particle(
							Vector3(px, _ocean_y + wh, pz) + p_off,
							p_vel,
							_rng.randf_range(4.5, 6.8),
							_rng.randf_range(13.0, 20.0),
							_rng.randf_range(1.25, 2.05),
							_rng.randf_range(0.20, 0.32),
							mist_c,
							_rng.randf_range(0.0, TAU),
							_rng.randf_range(-0.6, 0.6),
							_rng.randf_range(0.0, 99.0),
							0.0,
							0.22
						)
					spawned_crests += 1
					if spawned_crests >= 2:
						break

	if any_skim:
		_we_drove_atmo_fx = true
		_update_atmo_fx_safe(0.0, clampf(max_skim_k * 0.48, 0.0, 0.48))
	elif _we_drove_atmo_fx:
		_we_drove_atmo_fx = false
		_update_atmo_fx_safe(0.0, 0.0)

	_update_spray_pool(dt, false)
	_update_reflection_flashes(dt)
	_push_ocean_uniforms()

func trigger_water_skim_preview(player: Node3D) -> void:
	if player == null or not is_instance_valid(player) or not _ocean_active:
		return
	var local_rng := RandomNumberGenerator.new()
	local_rng.seed = 4242

	_snap_ocean_to(player.global_position)
	var extent: float = 12.0
	if "_extent" in player:
		extent = maxf(4.0, float(player.get("_extent")))
	var basis: Basis = player.global_transform.basis
	var fwd: Vector3 = (-basis.z).normalized()
	var right: Vector3 = basis.x.normalized()
	var fwd_xz := Vector3(fwd.x, 0.0, fwd.z)
	if fwd_xz.length_squared() < 0.001:
		fwd_xz = Vector3.FORWARD
	else:
		fwd_xz = fwd_xz.normalized()
	var side_xz := Vector3(fwd_xz.z, 0.0, -fwd_xz.x).normalized()

	var left_tip: Vector3 = player.global_transform * Vector3(-extent * 0.48, 0.0, 0.0)
	var right_tip: Vector3 = player.global_transform * Vector3(extent * 0.48, 0.0, 0.0)
	var wy_l: float = _ocean_y + sample_wave_height(left_tip.x, left_tip.z, sim_time, _is_storm)
	var wy_r: float = _ocean_y + sample_wave_height(right_tip.x, right_tip.z, sim_time, _is_storm)
	var use_left: bool = (left_tip.y - wy_l) <= (right_tip.y - wy_r)
	var tip_pos: Vector3 = left_tip if use_left else right_tip
	var contact_y: float = wy_l if use_left else wy_r
	var contact := Vector3(tip_pos.x, contact_y, tip_pos.z)
	var out_dir: Vector3 = (-right if use_left else right)
	var out_xz := Vector3(out_dir.x, 0.0, out_dir.z)
	if out_xz.length_squared() < 0.01:
		out_xz = side_xz if use_left else -side_xz
	else:
		out_xz = out_xz.normalized()

	# Populate all 10 wake foam slots along a sweeping ~135m churning trail behind the wingtip.
	for i in range(MAX_WAKE_POINTS):
		var u: float = float(i) / float(MAX_WAKE_POINTS - 1)
		var back_d: float = u * 135.0
		var drift_d: float = u * u * 14.0
		var wp: Vector3 = contact - fwd_xz * back_d + out_xz * drift_d
		var wy: float = _ocean_y + sample_wave_height(wp.x, wp.z, sim_time, _is_storm, _is_mirror_lake)
		var strength: float = lerpf(1.0, 0.22, u)
		_wake_points[i] = Vector4(wp.x, wy, wp.z, strength)
		_wake_dirs[i] = Vector4(fwd_xz.x, fwd_xz.z, 1.05 if _is_mirror_lake else 0.0, strength)
	_wake_write_idx = 0
	_last_wake_pos = contact
	if _open_sea != null and is_instance_valid(_open_sea):
		var prev_pt: Vector2 = _world_to_flat_xz(contact.x, contact.z)
		for wi in range(1, 16):
			var wu: float = float(wi) / 15.0
			var wpos: Vector3 = contact - fwd_xz * (wu * 120.0) + out_xz * (wu * wu * 12.0)
			var cur_pt: Vector2 = _world_to_flat_xz(wpos.x, wpos.z)
			_open_sea.call("add_wake_stroke", prev_pt, cur_pt, 2.2 + wu * 1.4, 2.9 * (1.0 - wu * 0.5), 0.92 * (1.0 - wu * 0.65), 3.4 + wu * 2.0)
			prev_pt = cur_pt
		_open_sea.call("step_wake_preview", Vector2(contact.x, contact.z), 6, 0.04)

	# Reset spray pool and build a dramatic deterministic arching rooster-tail plume.
	for i in range(_spray_pool_size):
		_spray_pool[i]["active"] = false
	_spray_cursor = 0

	var core_col := Color(0.80, 0.91, 0.99, 1.0) if _is_storm else Color(0.96, 1.0, 1.0, 1.0)
	var mist_col := Color(0.68, 0.84, 0.96, 0.92) if _is_storm else Color(0.84, 0.97, 1.0, 0.95)
	var st_h_mul: float = 1.32 if _is_storm else 1.0
	var st_sz_mul: float = 1.24 if _is_storm else 1.0
	var plume_count: int = mini(110 if _is_storm else 95, _spray_pool_size)
	for i in range(plume_count):
		var u: float = float(i) / float(plume_count - 1)
		var arc: float = sin(clampf(u * 1.15, 0.0, 1.0) * PI * 0.78)
		var back_d: float = pow(u, 1.08) * (44.0 if _is_storm else 38.0) + local_rng.randf_range(-1.0, 1.0)
		var height: float = (lerpf(0.3, 3.2, minf(1.0, u * 4.0)) * (1.0 - u * 0.25) + arc * 4.2 * local_rng.randf_range(0.5, 1.0)) * st_h_mul
		var spread_out: float = (1.4 + pow(u, 0.85) * 3.0 * local_rng.randf_range(0.25, 1.0)) * (1.15 if _is_storm else 1.0)
		var lateral_jit: float = local_rng.randf_range(-1.0, 1.0) * (0.35 + u * 0.9)
		var px: Vector3 = contact - fwd_xz * back_d + out_xz * spread_out + side_xz * lateral_jit
		var base_wy: float = _ocean_y + sample_wave_height(px.x, px.z, sim_time, _is_storm)
		px.y = base_wy + height
		var is_core: bool = (i % 3 != 0)
		var s0: float = (lerpf(0.65, 1.5, u) if is_core else lerpf(1.1, 2.2, u)) * st_sz_mul
		var s1: float = (lerpf(1.8, 3.8, u) if is_core else lerpf(2.8, 5.2, u)) * st_sz_mul
		var age_frac: float = clampf(u * 0.72, 0.04, 0.78)
		_spawn_spray_particle(
			px,
			-fwd_xz * 24.0 + Vector3.UP * (8.0 * (1.0 - u)) + out_xz * 6.0,
			s0,
			s1,
			1.2,
			local_rng.randf_range(0.48, 0.65) if is_core else local_rng.randf_range(0.38, 0.52),
			core_col if is_core else mist_col,
			local_rng.randf_range(0.0, TAU),
			local_rng.randf_range(-1.2, 1.2),
			local_rng.randf_range(0.0, 99.0),
			age_frac * 1.2
		)

	_update_spray_pool(0.0, true)
	_push_ocean_uniforms()

# ---------------------------------------------------------------------------
# Realistic Kamino Organic Forked 3D Lightning & Direct Player Strikes (v0.16.3)
# ---------------------------------------------------------------------------

func get_last_bolt_signature() -> Dictionary:
	if _last_bolt_sig.is_empty():
		return {
			"strike_id": 0,
			"seed": 0,
			"fork_count": 0,
			"spine": PackedVector3Array(),
		}
	var spine_copy: PackedVector3Array = PackedVector3Array()
	var raw_spine: Variant = _last_bolt_sig.get("spine", PackedVector3Array())
	if raw_spine is PackedVector3Array:
		spine_copy = (raw_spine as PackedVector3Array).duplicate()
	return {
		"strike_id": int(_last_bolt_sig.get("strike_id", 0)),
		"seed": int(_last_bolt_sig.get("seed", 0)),
		"fork_count": int(_last_bolt_sig.get("fork_count", 0)),
		"spine": spine_copy,
	}

func _make_unique_strike_rng() -> RandomNumberGenerator:
	_strike_counter += 1
	var ticks: int = int(Time.get_ticks_usec())
	var salt: int = int(_rng.randi())
	var s: int = int((ticks ^ (_strike_counter * 2654435761) ^ salt) & 0x7fffffff)
	if s == 0 or s == _last_seed:
		s = int(((_last_seed + 1013904223) ^ (_strike_counter * 1664525) ^ 0x5bd1e995) & 0x7fffffff)
		if s == 0 or s == _last_seed:
			s = (_last_seed + 1) & 0x7fffffff
			if s == 0:
				s = 1
	_last_seed = s
	var sr: RandomNumberGenerator = RandomNumberGenerator.new()
	sr.seed = s
	return sr

func _apply_strike_plasma_tint(core_mat: ShaderMaterial, sheath_mat: ShaderMaterial, rng: RandomNumberGenerator, apply_flares: bool = false) -> Color:
	var mode: int = rng.randi_range(0, 2)
	var core_c: Color = Color(0.95, 0.99, 1.0)
	var glow_c: Color = Color(0.32, 0.68, 1.0)
	var violet_c: Color = Color(0.52, 0.38, 1.0)
	var flash_c: Color = Color(0.68, 0.86, 1.0)
	if mode == 0:
		# Electric ice-cyan plasma channel.
		core_c = Color(0.92, 0.99, 1.0)
		glow_c = Color(0.22, 0.78, 1.0)
		violet_c = Color(0.28, 0.56, 1.0)
		flash_c = Color(0.58, 0.90, 1.0)
	elif mode == 1:
		# Pure crisp blue-white superheated channel.
		core_c = Color(0.97, 0.99, 1.0)
		glow_c = Color(0.36, 0.68, 1.0)
		violet_c = Color(0.46, 0.44, 1.0)
		flash_c = Color(0.70, 0.87, 1.0)
	else:
		# Subtle ozone-violet ionized outer sheath.
		core_c = Color(0.96, 0.96, 1.0)
		glow_c = Color(0.44, 0.60, 1.0)
		violet_c = Color(0.68, 0.34, 1.0)
		flash_c = Color(0.74, 0.78, 1.0)

	var jr: float = rng.randf_range(-0.03, 0.03)
	var jg: float = rng.randf_range(-0.03, 0.03)
	glow_c = Color(clampf(glow_c.r + jr, 0.14, 0.62), clampf(glow_c.g + jg, 0.48, 0.88), 1.0)
	violet_c = Color(clampf(violet_c.r - jr * 0.8, 0.20, 0.78), clampf(violet_c.g + jg * 0.6, 0.26, 0.64), 1.0)

	if core_mat != null:
		core_mat.set_shader_parameter("core_col", core_c)
		core_mat.set_shader_parameter("glow_col", glow_c)
		core_mat.set_shader_parameter("violet_col", violet_c)
	if sheath_mat != null:
		sheath_mat.set_shader_parameter("core_col", core_c)
		sheath_mat.set_shader_parameter("glow_col", glow_c)
		sheath_mat.set_shader_parameter("violet_col", violet_c)
	if apply_flares:
		if _cloud_flare_mat != null:
			_cloud_flare_mat.set_shader_parameter("flare_col", glow_c.lerp(Color(0.68, 0.88, 1.0), 0.45))
		if _impact_flare_mat != null:
			_impact_flare_mat.set_shader_parameter("flare_col", core_c.lerp(glow_c, 0.30))
		if _arc_core_mat != null:
			_arc_core_mat.set_shader_parameter("core_col", core_c)
			_arc_core_mat.set_shader_parameter("glow_col", glow_c.lerp(Color(0.42, 0.84, 1.0), 0.35))
			_arc_core_mat.set_shader_parameter("violet_col", violet_c)
		if _arc_sheath_mat != null:
			_arc_sheath_mat.set_shader_parameter("core_col", core_c)
			_arc_sheath_mat.set_shader_parameter("glow_col", glow_c)
			_arc_sheath_mat.set_shader_parameter("violet_col", violet_c)
	return flash_c

func _build_return_stroke_profile(rng: RandomNumberGenerator) -> Dictionary:
	var total_dur: float = rng.randf_range(0.36, 0.74)
	var peak_count: int = rng.randi_range(2, 4)
	var peak_times: PackedFloat32Array = PackedFloat32Array()
	var peak_amps: PackedFloat32Array = PackedFloat32Array()
	var peak_widths: PackedFloat32Array = PackedFloat32Array()
	var cursor: float = rng.randf_range(0.012, 0.026)
	for i in range(peak_count):
		if i == 0:
			peak_times.append(cursor)
			peak_amps.append(1.0)
			peak_widths.append(rng.randf_range(0.042, 0.076))
		else:
			var rem_slots: int = peak_count - i
			var max_step: float = maxf(0.058, (total_dur * 0.76 - cursor) / float(rem_slots))
			var min_step: float = minf(max_step * 0.62, 0.068)
			cursor += rng.randf_range(min_step, maxf(min_step + 0.012, max_step))
			cursor = minf(cursor, total_dur * 0.80)
			peak_times.append(cursor)
			var amp: float = clampf(rng.randf_range(0.56, 0.96) * pow(0.86, float(i - 1)), 0.36, 0.96)
			peak_amps.append(amp)
			peak_widths.append(rng.randf_range(0.036, 0.080))
	var tail_decay: float = rng.randf_range(0.11, 0.22)
	return {
		"duration": total_dur,
		"peak_times": peak_times,
		"peak_amps": peak_amps,
		"peak_widths": peak_widths,
		"tail_decay": tail_decay,
	}

func _eval_return_envelope(elapsed: float, prof: Dictionary) -> float:
	if prof.is_empty():
		return _strike_envelope(elapsed)
	var dur: float = maxf(float(prof.get("duration", STRIKE_DURATION)), 0.1)
	if elapsed < 0.0 or elapsed >= dur:
		return 0.0
	var p_times: PackedFloat32Array = prof.get("peak_times", PackedFloat32Array())
	var p_amps: PackedFloat32Array = prof.get("peak_amps", PackedFloat32Array())
	var p_widths: PackedFloat32Array = prof.get("peak_widths", PackedFloat32Array())
	var tail_decay: float = maxf(float(prof.get("tail_decay", 0.16)), 0.04)
	var peak_e: float = 0.0
	var last_t: float = 0.0
	var last_amp: float = 0.7
	var count: int = mini(p_times.size(), mini(p_amps.size(), p_widths.size()))
	for i in range(count):
		var pt: float = p_times[i]
		var pa: float = p_amps[i]
		var pw: float = maxf(p_widths[i], 0.015)
		var dt_p: float = elapsed - pt
		var c_val: float = 0.0
		if dt_p < 0.0:
			var rw: float = maxf(pw * 0.24, 0.008)
			c_val = pa * exp(-(dt_p * dt_p) / (rw * rw))
		else:
			c_val = pa * exp(-dt_p / pw)
		peak_e = maxf(peak_e, c_val)
		last_t = pt
		last_amp = pa
	if count > 0 and elapsed <= p_times[0]:
		var f0: float = clampf(elapsed / maxf(p_times[0], 0.001), 0.0, 1.0)
		peak_e = maxf(peak_e, lerpf(0.86, p_amps[0], f0))
	if elapsed > last_t:
		var tail_g: float = last_amp * 0.42 * exp(-(elapsed - last_t) / tail_decay)
		peak_e = maxf(peak_e, tail_g)
	var end_fade: float = clampf((dur - elapsed) / maxf(dur * 0.14, 0.03), 0.0, 1.0)
	return clampf(peak_e * end_fade, 0.0, 1.0)

func _make_bolt_material(is_core: bool, gain_val: float, core_c: Color, glow_c: Color, violet_c: Color) -> ShaderMaterial:
	var sh: Shader = Shader.new()
	sh.code = CinemaFX.with_thin_lines(LIGHTNING_BOLT_SHADER)
	var mat: ShaderMaterial = ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("min_half_px", 2.2 if is_core else 5.0)
	mat.set_shader_parameter("core_col", core_c)
	mat.set_shader_parameter("glow_col", glow_c)
	mat.set_shader_parameter("violet_col", violet_c)
	mat.set_shader_parameter("is_core", 1.0 if is_core else 0.0)
	mat.set_shader_parameter("gain", gain_val * 1.8) # one strip does the work of three crossed ones
	mat.set_shader_parameter("intensity", 0.0)
	return mat

func setup_kamino_lightning(parent_root: Node3D, flash_light: OmniLight3D) -> void:
	_rng.randomize()
	if _lt_root != null and is_instance_valid(_lt_root):
		_lt_root.queue_free()
		_lt_root = null
	_flash_light = flash_light
	if _flash_light != null and is_instance_valid(_flash_light):
		_flash_light.light_color = Color(0.68, 0.86, 1.0)
		_flash_light.light_energy = 0.0
		_flash_light.omni_range = maxf(_flash_light.omni_range, 1600.0)
	_lt_active = true
	_hero_active = false
	_amb_active = false
	_amb2_active = false
	_hero_env_prof = {}
	_amb_env_prof = {}
	_amb2_env_prof = {}
	_preview_hold = false
	_precharge_timer = 0.0
	_hull_arc_timer = 0.0
	_current_lt_boost = 0.0
	_amb_timer = _rng.randf_range(2.6, 5.4)
	_amb2_timer = _rng.randf_range(4.2, 8.2)
	_player_strike_timer = _rng.randf_range(15.0, 26.0)

	var host: Node3D = parent_root if (parent_root != null and is_instance_valid(parent_root)) else self
	_lt_root = Node3D.new()
	_lt_root.name = "KaminoLightningRig"
	host.add_child(_lt_root)

	var core_c: Color = Color(0.95, 0.99, 1.0)
	var glow_c: Color = Color(0.32, 0.66, 1.0)
	var violet_c: Color = Color(0.56, 0.36, 1.0)

	_core_mat = _make_bolt_material(true, 3.1, core_c, glow_c, violet_c)
	_sheath_mat = _make_bolt_material(false, 1.05, core_c, glow_c, violet_c)
	_amb_core_mat = _make_bolt_material(true, 2.8, core_c, glow_c, violet_c)
	_amb_sheath_mat = _make_bolt_material(false, 0.95, core_c, glow_c, violet_c)
	_amb2_core_mat = _make_bolt_material(true, 2.65, core_c, glow_c, violet_c)
	_amb2_sheath_mat = _make_bolt_material(false, 0.90, core_c, glow_c, violet_c)
	_arc_core_mat = _make_bolt_material(true, 2.8, core_c, Color(0.42, 0.82, 1.0), violet_c)
	_arc_sheath_mat = _make_bolt_material(false, 0.95, core_c, Color(0.35, 0.72, 1.0), violet_c)

	_hero_bolt_root = Node3D.new()
	_hero_bolt_root.name = "HeroLightningBolt"
	_lt_root.add_child(_hero_bolt_root)
	_hero_core_im = ImmediateMesh.new()
	_hero_sheath_im = ImmediateMesh.new()
	var h_core_mi: MeshInstance3D = MeshInstance3D.new()
	h_core_mi.mesh = _hero_core_im
	h_core_mi.material_override = _core_mat
	h_core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	h_core_mi.extra_cull_margin = 2000.0
	_hero_bolt_root.add_child(h_core_mi)
	var h_sheath_mi: MeshInstance3D = MeshInstance3D.new()
	h_sheath_mi.mesh = _hero_sheath_im
	h_sheath_mi.material_override = _sheath_mat
	h_sheath_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	h_sheath_mi.extra_cull_margin = 2000.0
	_hero_bolt_root.add_child(h_sheath_mi)

	_amb_bolt_root = Node3D.new()
	_amb_bolt_root.name = "AmbientLightningBolt"
	_lt_root.add_child(_amb_bolt_root)
	_amb_core_im = ImmediateMesh.new()
	_amb_sheath_im = ImmediateMesh.new()
	var a_core_mi: MeshInstance3D = MeshInstance3D.new()
	a_core_mi.mesh = _amb_core_im
	a_core_mi.material_override = _amb_core_mat
	a_core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a_core_mi.extra_cull_margin = 2000.0
	_amb_bolt_root.add_child(a_core_mi)
	var a_sheath_mi: MeshInstance3D = MeshInstance3D.new()
	a_sheath_mi.mesh = _amb_sheath_im
	a_sheath_mi.material_override = _amb_sheath_mat
	a_sheath_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a_sheath_mi.extra_cull_margin = 2000.0
	_amb_bolt_root.add_child(a_sheath_mi)

	_amb2_bolt_root = Node3D.new()
	_amb2_bolt_root.name = "AmbientLightningBolt2"
	_lt_root.add_child(_amb2_bolt_root)
	_amb2_core_im = ImmediateMesh.new()
	_amb2_sheath_im = ImmediateMesh.new()
	var a2_core_mi: MeshInstance3D = MeshInstance3D.new()
	a2_core_mi.mesh = _amb2_core_im
	a2_core_mi.material_override = _amb2_core_mat
	a2_core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a2_core_mi.extra_cull_margin = 2000.0
	_amb2_bolt_root.add_child(a2_core_mi)
	var a2_sheath_mi: MeshInstance3D = MeshInstance3D.new()
	a2_sheath_mi.mesh = _amb2_sheath_im
	a2_sheath_mi.material_override = _amb2_sheath_mat
	a2_sheath_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a2_sheath_mi.extra_cull_margin = 2000.0
	_amb2_bolt_root.add_child(a2_sheath_mi)

	_hull_arc_root = Node3D.new()
	_hull_arc_root.name = "HullElectricArcs"
	_lt_root.add_child(_hull_arc_root)
	_hull_arc_core_im = ImmediateMesh.new()
	_hull_arc_sheath_im = ImmediateMesh.new()
	var arc_c_mi: MeshInstance3D = MeshInstance3D.new()
	arc_c_mi.mesh = _hull_arc_core_im
	arc_c_mi.material_override = _arc_core_mat
	arc_c_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_c_mi.extra_cull_margin = 500.0
	_hull_arc_root.add_child(arc_c_mi)
	var arc_s_mi: MeshInstance3D = MeshInstance3D.new()
	arc_s_mi.mesh = _hull_arc_sheath_im
	arc_s_mi.material_override = _arc_sheath_mat
	arc_s_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_s_mi.extra_cull_margin = 500.0
	_hull_arc_root.add_child(arc_s_mi)

	var flare_sh: Shader = Shader.new()
	flare_sh.code = LIGHTNING_FLARE_SHADER
	_cloud_flare_mat = ShaderMaterial.new()
	_cloud_flare_mat.shader = flare_sh
	_cloud_flare_mat.set_shader_parameter("flare_col", Color(0.54, 0.80, 1.0))
	_cloud_flare_mat.set_shader_parameter("gain", 1.35)
	_cloud_flare_mat.set_shader_parameter("intensity", 0.0)

	_impact_flare_mat = ShaderMaterial.new()
	_impact_flare_mat.shader = flare_sh
	_impact_flare_mat.set_shader_parameter("flare_col", Color(0.76, 0.94, 1.0))
	_impact_flare_mat.set_shader_parameter("gain", 2.1)
	_impact_flare_mat.set_shader_parameter("intensity", 0.0)

	var fquad: QuadMesh = QuadMesh.new()
	fquad.size = Vector2(1.0, 1.0)
	_cloud_flare = MeshInstance3D.new()
	_cloud_flare.mesh = fquad
	_cloud_flare.material_override = _cloud_flare_mat
	_cloud_flare.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_cloud_flare.scale = Vector3.ONE * 54.0
	_lt_root.add_child(_cloud_flare)

	_impact_flare = MeshInstance3D.new()
	_impact_flare.mesh = fquad
	_impact_flare.material_override = _impact_flare_mat
	_impact_flare.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_impact_flare.scale = Vector3.ONE * 5.2
	_lt_root.add_child(_impact_flare)

func _generate_organic_bolt(start_pt: Vector3, end_pt: Vector3, macro_drift: float, depth: int, jitter_ratio: float, rng: RandomNumberGenerator) -> Array[Vector3]:
	var chord: Vector3 = end_pt - start_pt
	var chord_len: float = chord.length()
	if chord_len < 0.01:
		return [start_pt, end_pt]
	var dir: Vector3 = chord / chord_len
	var ref_up: Vector3 = Vector3.FORWARD if absf(dir.y) > 0.9 else Vector3.UP
	var u: Vector3 = dir.cross(ref_up).normalized()
	var v: Vector3 = dir.cross(u).normalized()

	# Stage A: Macro Cubic Bezier Leader for sweeping S-curve / atmospheric meander.
	var t1: float = rng.randf_range(0.26, 0.38)
	var t2: float = rng.randf_range(0.62, 0.74)
	var ang1: float = rng.randf_range(0.0, TAU)
	var ang2: float = ang1 + rng.randf_range(1.45, 4.85)
	var d1: float = macro_drift * rng.randf_range(0.38, 1.0)
	var d2: float = macro_drift * rng.randf_range(0.38, 1.0)
	var c1: Vector3 = start_pt.lerp(end_pt, t1) + (u * cos(ang1) + v * sin(ang1)) * d1
	var c2: Vector3 = start_pt.lerp(end_pt, t2) + (u * cos(ang2) + v * sin(ang2)) * d2

	var pts: Array[Vector3] = []
	var macro_samples: int = 9
	for i in range(macro_samples):
		var t: float = float(i) / float(macro_samples - 1)
		var omt: float = 1.0 - t
		var omt2: float = omt * omt
		var t2_v: float = t * t
		var bp: Vector3 = start_pt * (omt2 * omt) + c1 * (3.0 * omt2 * t) + c2 * (3.0 * omt * t2_v) + end_pt * (t2_v * t)
		pts.append(bp)

	# Stage B: Anisotropic multi-level fractal jitter with endpoint taper.
	var sub_levels: int = maxi(depth, 0)
	for lvl in range(sub_levels):
		var seg_count: int = pts.size() - 1
		var next_pts: Array[Vector3] = []
		next_pts.append(pts[0])
		var lvl_k: float = pow(0.90, float(lvl))
		for i in range(seg_count):
			var a: Vector3 = pts[i]
			var b: Vector3 = pts[i + 1]
			var seg: Vector3 = b - a
			var seg_len: float = seg.length()
			var split_t: float = rng.randf_range(0.43, 0.57)
			var mid: Vector3 = a.lerp(b, split_t)
			if seg_len > 0.01:
				var sdir: Vector3 = seg / seg_len
				var sref: Vector3 = Vector3.FORWARD if absf(sdir.y) > 0.9 else Vector3.UP
				var su: Vector3 = sdir.cross(sref).normalized()
				var sv: Vector3 = sdir.cross(su).normalized()
				var t_mid: float = (float(i) + split_t) / float(seg_count)
				var taper: float = sin(t_mid * PI) * 0.85 + 0.15
				var disp: float = seg_len * jitter_ratio * taper * lvl_k
				var kink_ang: float = rng.randf_range(0.0, TAU)
				var axis_maj: Vector3 = su * cos(kink_ang) + sv * sin(kink_ang)
				var axis_min: Vector3 = -su * sin(kink_ang) + sv * cos(kink_ang)
				mid += axis_maj * (disp * rng.randf_range(-1.15, 1.15)) + axis_min * (disp * rng.randf_range(-0.52, 0.52))
			next_pts.append(mid)
			next_pts.append(b)
		pts = next_pts

	# Subtle corner-bevel smoothing pass (0.10 / 0.80 / 0.10) preserves sharp electric kinks with organic flow.
	if pts.size() >= 3:
		var smooth_pts: Array[Vector3] = []
		smooth_pts.resize(pts.size())
		smooth_pts[0] = pts[0]
		smooth_pts[pts.size() - 1] = pts[pts.size() - 1]
		for i in range(1, pts.size() - 1):
			smooth_pts[i] = pts[i - 1] * 0.10 + pts[i] * 0.80 + pts[i + 1] * 0.10
		pts = smooth_pts
	return pts

func _emit_bolt_ribbons(im: ImmediateMesh, pts: Array[Vector3], r_start: float, r_end: float, bright: float, seed_phase: float = 0.0) -> void:
	var half_widths := PackedFloat32Array()
	for i in range(pts.size()):
		var t: float = float(i) / float(maxi(pts.size() - 1, 1))
		half_widths.append(lerpf(r_start, r_end, t) * (0.84 + 0.24 * sin(t * 19.0 + seed_phase)))
	CinemaFX.add_thin_line(im, pts, half_widths, bright)

func _build_forked_bolt(core_im: ImmediateMesh, sheath_im: ImmediateMesh, cloud_pt: Vector3, target_pt: Vector3,
		core_r: float, sheath_r: float, branch_count: int, rng: RandomNumberGenerator, add_ground_tail: bool, is_hero: bool = true) -> Dictionary:
	core_im.clear_surfaces()
	sheath_im.clear_surfaces()
	var is_mob: bool = SquadronState.is_mobile_mode()
	var bolt_span: float = maxf(cloud_pt.distance_to(target_pt), 1.0)
	var main_drift: float = clampf(bolt_span * rng.randf_range(0.08, 0.18), 26.0, 88.0)
	var main_depth: int = (2 if is_mob else 3) if is_hero else 2
	var main_pts: Array[Vector3] = _generate_organic_bolt(cloud_pt, target_pt, main_drift, main_depth, rng.randf_range(0.26, 0.35), rng)
	var spine_packed: PackedVector3Array = PackedVector3Array()
	spine_packed.resize(main_pts.size())
	for pi in range(main_pts.size()):
		spine_packed[pi] = main_pts[pi]

	var branches: Array = []
	var max_b: int = clampi(branch_count, 3, 9)
	var n_main: int = main_pts.size()
	var base_az: float = rng.randf_range(0.0, TAU)
	var primary_depth: int = (1 if is_mob else 2) if is_hero else 1
	var tertiary_emitted: int = 0

	# Tier 1: Primary forks (4..9 on hero) spanning upper cloud base all the way down to lower striker trunk (0.14..0.93).
	for b_i in range(max_b):
		var slot_u: float = (float(b_i) + rng.randf_range(0.12, 0.88)) / float(max_b)
		var frac: float = clampf(lerpf(0.14, 0.93, slot_u), 0.14, 0.93)
		var idx: int = clampi(roundi(frac * float(n_main - 1)), 1, n_main - 2)
		var origin: Vector3 = main_pts[idx]
		var az: float = base_az + float(b_i) * rng.randf_range(1.15, 2.35) + rng.randf_range(-0.48, 0.48)
		var off_vert: float = deg_to_rad(rng.randf_range(26.0, 68.0))
		var b_dir: Vector3 = Vector3(cos(az) * sin(off_vert), -cos(off_vert), sin(az) * sin(off_vert)).normalized()
		var b_len: float = rng.randf_range(110.0, 250.0) * lerpf(1.12, 0.42, (frac - 0.14) / 0.79)
		var tip: Vector3 = origin + b_dir * b_len
		tip.y = maxf(tip.y, _ocean_y - 6.0)
		var b_drift: float = b_len * rng.randf_range(0.12, 0.24)
		var b_pts: Array[Vector3] = _generate_organic_bolt(origin, tip, b_drift, primary_depth, rng.randf_range(0.26, 0.35), rng)
		var p_scale: float = clampf(rng.randf_range(0.52, 0.78) * lerpf(1.05, 0.86, frac), 0.50, 0.78)
		var p_bright: float = rng.randf_range(0.80, 0.98)
		branches.append({
			"pts": b_pts,
			"scale": p_scale,
			"bright": p_bright,
			"phase": rng.randf_range(0.0, TAU),
		})

		# Tier 2: Secondary sub-forks (1..3 off upper/mid/lower primary branches).
		var is_upper_mid: bool = (frac <= 0.86 or b_i < mini(2, max_b))
		if is_upper_mid and b_pts.size() > 5:
			var sub_count: int = rng.randi_range(1, 2 if is_mob else 3) if is_hero else rng.randi_range(1, 2)
			for s_i in range(sub_count):
				var s_slot: float = (float(s_i) + rng.randf_range(0.15, 0.85)) / float(sub_count)
				var s_frac: float = clampf(lerpf(0.22, 0.76, s_slot), 0.20, 0.80)
				var s_idx: int = clampi(roundi(s_frac * float(b_pts.size() - 1)), 1, b_pts.size() - 2)
				var s_origin: Vector3 = b_pts[s_idx]
				var s_az: float = az + rng.randf_range(-1.18, 1.18)
				var s_off: float = deg_to_rad(rng.randf_range(26.0, 74.0))
				var s_dir: Vector3 = Vector3(cos(s_az) * sin(s_off), -cos(s_off), sin(s_az) * sin(s_off)).normalized()
				var s_len: float = b_len * rng.randf_range(0.34, 0.58)
				var s_tip: Vector3 = s_origin + s_dir * s_len
				s_tip.y = maxf(s_tip.y, _ocean_y - 4.0)
				var s_pts: Array[Vector3] = _generate_organic_bolt(s_origin, s_tip, s_len * rng.randf_range(0.12, 0.24), 1, rng.randf_range(0.26, 0.34), rng)
				branches.append({
					"pts": s_pts,
					"scale": rng.randf_range(0.30, 0.46),
					"bright": rng.randf_range(0.62, 0.82),
					"phase": rng.randf_range(0.0, TAU),
				})

				# Tier 3: Hairline tertiary plasma twigs off secondary forks.
				if is_hero and s_pts.size() > 4 and (rng.randf() < 0.72 or tertiary_emitted < 2):
					var twig_count: int = 1 if (is_mob or rng.randf() < 0.65) else 2
					for _tw in range(twig_count):
						var tw_idx: int = clampi(roundi(rng.randf_range(0.24, 0.74) * float(s_pts.size() - 1)), 1, s_pts.size() - 2)
						var tw_origin: Vector3 = s_pts[tw_idx]
						var tw_az: float = s_az + rng.randf_range(-1.35, 1.35)
						var tw_off: float = deg_to_rad(rng.randf_range(30.0, 82.0))
						var tw_dir: Vector3 = Vector3(cos(tw_az) * sin(tw_off), -cos(tw_off), sin(tw_az) * sin(tw_off)).normalized()
						var tw_len: float = s_len * rng.randf_range(0.34, 0.62)
						var tw_tip: Vector3 = tw_origin + tw_dir * tw_len
						tw_tip.y = maxf(tw_tip.y, _ocean_y - 2.0)
						var tw_pts: Array[Vector3] = _generate_organic_bolt(tw_origin, tw_tip, tw_len * rng.randf_range(0.12, 0.24), 1, rng.randf_range(0.26, 0.35), rng)
						branches.append({
							"pts": tw_pts,
							"scale": rng.randf_range(0.16, 0.28),
							"bright": rng.randf_range(0.42, 0.64),
							"phase": rng.randf_range(0.0, TAU),
						})
						tertiary_emitted += 1

	# Cloud-anvil horizontal/upward spider crawlers spreading across storm ceiling.
	var crawler_count: int = rng.randi_range(2, 3) if is_hero else rng.randi_range(1, 2)
	var crawler_depth: int = (1 if is_mob else 2) if is_hero else 1
	for c_i in range(crawler_count):
		var c_idx: int = rng.randi_range(0, mini(4, n_main - 2))
		var c_origin: Vector3 = main_pts[c_idx]
		var c_az: float = base_az + float(c_i) * (TAU / float(crawler_count)) + rng.randf_range(-0.55, 0.55)
		var c_horiz: float = rng.randf_range(145.0, 295.0)
		var c_rise: float = rng.randf_range(-10.0, 62.0)
		var c_tip: Vector3 = c_origin + Vector3(cos(c_az) * c_horiz, c_rise, sin(c_az) * c_horiz)
		var c_pts: Array[Vector3] = _generate_organic_bolt(c_origin, c_tip, c_horiz * rng.randf_range(0.14, 0.26), crawler_depth, rng.randf_range(0.24, 0.32), rng)
		branches.append({
			"pts": c_pts,
			"scale": rng.randf_range(0.42, 0.66),
			"bright": rng.randf_range(0.68, 0.92),
			"phase": rng.randf_range(0.0, TAU),
		})
		if is_hero and c_pts.size() > 5:
			var ct_idx: int = clampi(roundi(rng.randf_range(0.32, 0.68) * float(c_pts.size() - 1)), 1, c_pts.size() - 2)
			var ct_origin: Vector3 = c_pts[ct_idx]
			var ct_az: float = c_az + rng.randf_range(-1.15, 1.15)
			var ct_horiz: float = rng.randf_range(55.0, 125.0)
			var ct_tip: Vector3 = ct_origin + Vector3(cos(ct_az) * ct_horiz, rng.randf_range(-18.0, 32.0), sin(ct_az) * ct_horiz)
			var ct_pts: Array[Vector3] = _generate_organic_bolt(ct_origin, ct_tip, ct_horiz * 0.18, 1, 0.28, rng)
			branches.append({
				"pts": ct_pts,
				"scale": rng.randf_range(0.20, 0.34),
				"bright": rng.randf_range(0.46, 0.68),
				"phase": rng.randf_range(0.0, TAU),
			})

	if add_ground_tail:
		var sea_y: float = _ocean_y + sample_wave_height(target_pt.x, target_pt.z, sim_time, _is_storm)
		if target_pt.y > sea_y + 18.0:
			var tail_end: Vector3 = Vector3(
				target_pt.x + rng.randf_range(-32.0, 32.0),
				sea_y,
				target_pt.z + rng.randf_range(-32.0, 32.0)
			)
			var tail_len: float = maxf(target_pt.distance_to(tail_end), 1.0)
			var tail_pts: Array[Vector3] = _generate_organic_bolt(target_pt, tail_end, clampf(tail_len * 0.16, 10.0, 28.0), 1 if is_mob else 2, 0.26, rng)
			branches.append({
				"pts": tail_pts,
				"scale": 0.56,
				"bright": 0.84,
				"phase": rng.randf_range(0.0, TAU),
			})

	var main_phase: float = rng.randf_range(0.0, TAU)
	core_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_bolt_ribbons(core_im, main_pts, core_r, core_r * 0.38, 1.0, main_phase)
	for bi in range(branches.size()):
		var br: Dictionary = branches[bi]
		var sc: float = float(br["scale"])
		_emit_bolt_ribbons(core_im, br["pts"], core_r * sc, core_r * sc * 0.22, float(br["bright"]), float(br["phase"]))
	core_im.surface_end()

	sheath_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_bolt_ribbons(sheath_im, main_pts, sheath_r, sheath_r * 0.45, 1.0, main_phase)
	for bi in range(branches.size()):
		var br2: Dictionary = branches[bi]
		var sc2: float = float(br2["scale"])
		_emit_bolt_ribbons(sheath_im, br2["pts"], sheath_r * sc2 * 0.86, sheath_r * sc2 * 0.26, float(br2["bright"]) * 0.88, float(br2["phase"]))
	sheath_im.surface_end()

	return {
		"spine": spine_packed,
		"fork_count": branches.size(),
	}

func _rebuild_hull_arcs(player: Node3D, count: int, thickness: float, rng: RandomNumberGenerator) -> void:
	if _hull_arc_core_im == null or _hull_arc_sheath_im == null:
		return
	_hull_arc_core_im.clear_surfaces()
	_hull_arc_sheath_im.clear_surfaces()
	if player == null or not is_instance_valid(player):
		return
	var extent: float = 12.0
	if "_extent" in player:
		extent = maxf(4.0, float(player.get("_extent")))
	var xf: Transform3D = player.global_transform if player.is_inside_tree() else player.transform
	var anchors: Array[Vector3] = [
		xf * Vector3(-extent * 0.46, 0.0, 0.0),
		xf * Vector3(extent * 0.46, 0.0, 0.0),
		xf * Vector3(0.0, extent * 0.14, -extent * 0.44),
		xf * Vector3(0.0, extent * 0.10, extent * 0.36),
		xf * Vector3(-extent * 0.22, extent * 0.12, -extent * 0.16),
		xf * Vector3(extent * 0.22, extent * 0.12, -extent * 0.16),
		xf * Vector3(0.0, -extent * 0.12, 0.0),
	]
	var arc_list: Array = []
	var arc_phases: PackedFloat32Array = PackedFloat32Array()
	for _i in range(count):
		var a: Vector3 = anchors[rng.randi_range(0, anchors.size() - 1)]
		var b: Vector3 = anchors[rng.randi_range(0, anchors.size() - 1)]
		if a.distance_to(b) < 1.0:
			b = anchors[(rng.randi_range(0, anchors.size() - 1) + 2) % anchors.size()]
		var span: float = maxf(a.distance_to(b), 1.0)
		var pts: Array[Vector3] = _generate_organic_bolt(a, b, span * 0.18, 1, 0.30, rng)
		arc_list.append(pts)
		arc_phases.append(rng.randf_range(0.0, TAU))

	_hull_arc_core_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	for ai in range(arc_list.size()):
		_emit_bolt_ribbons(_hull_arc_core_im, arc_list[ai], thickness, thickness * 0.65, 1.0, arc_phases[ai])
	_hull_arc_core_im.surface_end()

	_hull_arc_sheath_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	for ai in range(arc_list.size()):
		_emit_bolt_ribbons(_hull_arc_sheath_im, arc_list[ai], thickness * 3.8, thickness * 2.4, 0.85, arc_phases[ai])
	_hull_arc_sheath_im.surface_end()

func _strike_envelope(elapsed: float) -> float:
	if elapsed < 0.0 or elapsed >= STRIKE_DURATION:
		return 0.0
	var u: float = elapsed / STRIKE_DURATION
	if u < 0.16:
		return 1.0
	elif u < 0.28:
		return lerpf(1.0, 0.18, (u - 0.16) / 0.12)
	elif u < 0.44:
		return lerpf(0.18, 0.94, (u - 0.28) / 0.16)
	elif u < 0.56:
		return lerpf(0.94, 0.22, (u - 0.44) / 0.12)
	elif u < 0.72:
		return lerpf(0.22, 0.70, (u - 0.56) / 0.16)
	else:
		return lerpf(0.70, 0.0, (u - 0.72) / 0.28)

func _lookup_hud(hud_map: Dictionary, pl: Node3D):
	if hud_map.is_empty():
		return null
	if hud_map.has(pl):
		return hud_map[pl]
	var iid: int = pl.get_instance_id()
	if hud_map.has(iid):
		return hud_map[iid]
	if hud_map.has(pl.name):
		return hud_map[pl.name]
	if hud_map.has("hud"):
		return hud_map["hud"]
	if hud_map.has("player"):
		return hud_map["player"]
	return null

func _spawn_ambient_strike_slot(slot_idx: int, anchor_pos: Vector3) -> void:
	if not _lt_active:
		return
	var sr: RandomNumberGenerator = _make_unique_strike_rng()
	var strike_id: int = _strike_counter
	var strike_seed: int = _last_seed
	var az: float = sr.randf_range(0.0, TAU)
	# Keep the two storm cells spatially separated across Kamino's horizon.
	if slot_idx == 1 and _amb_active:
		var prev_az: float = atan2(_amb_impact_pos.z - anchor_pos.z, _amb_impact_pos.x - anchor_pos.x)
		az = prev_az + sr.randf_range(1.4, 4.9)
	elif slot_idx == 0 and _amb2_active:
		var prev_az2: float = atan2(_amb2_impact_pos.z - anchor_pos.z, _amb2_impact_pos.x - anchor_pos.x)
		az = prev_az2 + sr.randf_range(1.4, 4.9)

	var dist: float = sr.randf_range(220.0, 900.0) if slot_idx == 0 else sr.randf_range(340.0, 1120.0)
	var ix: float = anchor_pos.x + cos(az) * dist
	var iz: float = anchor_pos.z + sin(az) * dist
	var iy: float = _ocean_y + sample_wave_height(ix, iz, sim_time, _is_storm)
	var cloud_y: float = maxf(_ocean_y + 480.0, anchor_pos.y + sr.randf_range(360.0, 440.0))
	var cloud_pt: Vector3 = Vector3(ix + sr.randf_range(-135.0, 135.0), cloud_y, iz + sr.randf_range(-135.0, 135.0))
	var impact_pt: Vector3 = Vector3(ix, iy, iz)

	var prof: Dictionary = _build_return_stroke_profile(sr)
	var prim_forks: int = sr.randi_range(3, 6)
	var bolt_res: Dictionary = {}
	if slot_idx == 0:
		_amb_bolt_root.position = Vector3.ZERO
		_amb_flash_color = _apply_strike_plasma_tint(_amb_core_mat, _amb_sheath_mat, sr, false)
		bolt_res = _build_forked_bolt(_amb_core_im, _amb_sheath_im, cloud_pt, impact_pt, 0.46, 1.65, prim_forks, sr, false, false)
		_amb_impact_pos = impact_pt
		_amb_elapsed = 0.0
		_amb_env_prof = prof
		_amb_active = true
		var init_e: float = _eval_return_envelope(0.0, _amb_env_prof)
		_amb_core_mat.set_shader_parameter("intensity", init_e)
		_amb_sheath_mat.set_shader_parameter("intensity", init_e)
		_play_sfx_safe("thunder", sr.randf_range(-12.0, -6.0))
	else:
		_amb2_bolt_root.position = Vector3.ZERO
		_amb2_flash_color = _apply_strike_plasma_tint(_amb2_core_mat, _amb2_sheath_mat, sr, false)
		bolt_res = _build_forked_bolt(_amb2_core_im, _amb2_sheath_im, cloud_pt, impact_pt, 0.50, 1.80, prim_forks, sr, false, false)
		_amb2_impact_pos = impact_pt
		_amb2_elapsed = 0.0
		_amb2_env_prof = prof
		_amb2_active = true
		var init_e2: float = _eval_return_envelope(0.0, _amb2_env_prof)
		_amb2_core_mat.set_shader_parameter("intensity", init_e2)
		_amb2_sheath_mat.set_shader_parameter("intensity", init_e2)
		_play_sfx_safe("thunder", sr.randf_range(-14.5, -8.5))

	_last_bolt_sig = {
		"strike_id": strike_id,
		"seed": strike_seed,
		"fork_count": int(bolt_res.get("fork_count", 0)),
		"spine": bolt_res.get("spine", PackedVector3Array()),
	}

func _spawn_ambient_strike(anchor_pos: Vector3) -> void:
	_spawn_ambient_strike_slot(0, anchor_pos)

func trigger_player_strike(player: Node3D, hud = null, preview_hold: bool = false) -> void:
	if not _lt_active or player == null or not is_instance_valid(player):
		return
	var rng: RandomNumberGenerator = _make_unique_strike_rng()
	var strike_id: int = _strike_counter
	var strike_seed: int = _last_seed

	var extent: float = 12.0
	if "_extent" in player:
		extent = maxf(4.0, float(player.get("_extent")))
	var wing_side: float = 1.0 if (preview_hold or rng.randf() < 0.5) else -1.0
	var pl_xf: Transform3D = player.global_transform if player.is_inside_tree() else player.transform
	var pl_pos: Vector3 = pl_xf.origin
	var hit_pt: Vector3 = pl_xf * Vector3(wing_side * extent * 0.45, extent * 0.06, 0.0)
	var cloud_y: float = maxf(_ocean_y + 480.0, hit_pt.y + rng.randf_range(345.0, 415.0))
	var cloud_z_off: float = rng.randf_range(-105.0, 18.0) if preview_hold else rng.randf_range(-105.0, 105.0)
	var cloud_pt: Vector3 = Vector3(
		hit_pt.x + wing_side * rng.randf_range(40.0, 128.0) + rng.randf_range(-28.0, 28.0),
		cloud_y,
		hit_pt.z + cloud_z_off
	)

	_hero_bolt_root.position = Vector3.ZERO
	_hero_flash_color = _apply_strike_plasma_tint(_core_mat, _sheath_mat, rng, true)
	_hero_env_prof = _build_return_stroke_profile(rng)
	var prim_forks: int = rng.randi_range(4, 9)
	var bolt_res: Dictionary = _build_forked_bolt(_hero_core_im, _hero_sheath_im, cloud_pt, hit_pt, 0.30, 1.12, prim_forks, rng, true, true)
	_last_bolt_sig = {
		"strike_id": strike_id,
		"seed": strike_seed,
		"fork_count": int(bolt_res.get("fork_count", 0)),
		"spine": bolt_res.get("spine", PackedVector3Array()),
	}

	_cloud_flare_origin = cloud_pt
	_impact_flare_origin = hit_pt
	if _cloud_flare != null:
		if _cloud_flare.is_inside_tree():
			_cloud_flare.global_position = cloud_pt
		else:
			_cloud_flare.position = cloud_pt
		_cloud_flare.visible = true
	if _impact_flare != null:
		if _impact_flare.is_inside_tree():
			_impact_flare.global_position = hit_pt
		else:
			_impact_flare.position = hit_pt
		_impact_flare.visible = true

	_hero_track_player = player
	_hero_ship_anchor = pl_pos
	_hero_base_offset = Vector3.ZERO
	_hero_impact_pos = hit_pt
	_hero_elapsed = 0.0
	_hero_active = true
	_preview_hold = preview_hold

	_hull_arc_player = player
	_hull_arc_timer = HULL_ARC_DURATION
	_hull_arc_rebuild_cd = 0.0
	_rebuild_hull_arcs(player, 9 if preview_hold else 7, 0.14, rng)

	if preview_hold:
		_core_mat.set_shader_parameter("intensity", 1.0)
		_sheath_mat.set_shader_parameter("intensity", 1.0)
		_arc_core_mat.set_shader_parameter("intensity", 1.0)
		_arc_sheath_mat.set_shader_parameter("intensity", 1.0)
		_cloud_flare_mat.set_shader_parameter("intensity", 1.0)
		_impact_flare_mat.set_shader_parameter("intensity", 1.0)
		_current_lt_boost = _hero_peak_ocean
		_current_lt_pos = Vector3(hit_pt.x, _ocean_y, hit_pt.z)
		if _flash_light != null and is_instance_valid(_flash_light):
			var fl_pos: Vector3 = hit_pt + Vector3(wing_side * 18.0, 42.0, 12.0)
			if _flash_light.is_inside_tree():
				_flash_light.global_position = fl_pos
			else:
				_flash_light.position = fl_pos
			_flash_light.light_color = _hero_flash_color
			_flash_light.light_energy = _hero_peak_light
		var prev_dir: Vector3 = (cloud_pt - pl_pos).normalized()
		_sync_sky_storm_flash(1.35, prev_dir, _hero_flash_color)
		_push_ocean_uniforms()
	else:
		var init_env: float = _eval_return_envelope(0.0, _hero_env_prof)
		_core_mat.set_shader_parameter("intensity", init_env)
		_sheath_mat.set_shader_parameter("intensity", init_env)
		_cloud_flare_mat.set_shader_parameter("intensity", init_env)
		_impact_flare_mat.set_shader_parameter("intensity", init_env)
		if player.has_method("add_camera_shake"):
			player.call("add_camera_shake", 0.68)
		# Fair shield surge: drains ~25% shield or ~8% hull if unshielded (never instant-kills).
		var cur_shield: float = float(player.get("shield")) if ("shield" in player) else 0.0
		var max_sh: float = float(player.get("max_shield")) if ("max_shield" in player) else 100.0
		var cur_hull: float = float(player.get("hull")) if ("hull" in player) else 100.0
		var max_h: float = float(player.get("max_hull")) if ("max_hull" in player) else 100.0
		if "_shield_regen_delay" in player:
			player.set("_shield_regen_delay", 3.2)
		if cur_shield > 0.0 and "shield" in player:
			player.set("shield", maxf(0.0, cur_shield - max_sh * 0.25))
		elif "hull" in player and cur_hull > 1.0:
			player.set("hull", maxf(1.0, cur_hull - max_h * 0.08))
		_play_sfx_safe("thunder", -2.5)

	if hud != null and is_instance_valid(hud):
		if hud.has_method("show_notice"):
			hud.call("show_notice", "LIGHTNING STRIKE - SHIELD SURGE", Color(0.55, 0.90, 1.0), 2.4)
		if hud.has_method("trigger_emp_static"):
			hud.call("trigger_emp_static", 1.1)

func update_kamino_lightning(delta: float, players: Array, hud_map: Dictionary) -> void:
	if not _lt_active:
		return
	var dt: float = maxf(delta, 0.0)
	if _preview_hold:
		_push_ocean_uniforms()
		return

	var primary_player: Node3D = null
	var primary_in_preview: bool = false
	for raw_pl in players:
		if raw_pl == null or not is_instance_valid(raw_pl) or not (raw_pl is Node3D):
			continue
		var pl: Node3D = raw_pl as Node3D
		if "alive" in pl and not bool(pl.get("alive")):
			continue
		primary_player = pl
		primary_in_preview = ("_in_preview" in pl and bool(pl.get("_in_preview")))
		break

	var anchor: Vector3 = Vector3.ZERO
	if primary_player != null:
		anchor = primary_player.global_position if primary_player.is_inside_tree() else primary_player.position

	# Two independent distant storm cells crackling organically across the horizon.
	_amb_timer -= dt
	if _amb_timer <= 0.0:
		_amb_timer = _rng.randf_range(2.8, 6.2)
		_spawn_ambient_strike_slot(0, anchor)

	_amb2_timer -= dt
	if _amb2_timer <= 0.0:
		_amb2_timer = _rng.randf_range(3.6, 7.8)
		_spawn_ambient_strike_slot(1, anchor)

	# Direct player lightning strike cycle every 15-26s with 0.75s St. Elmo's Fire pre-charge.
	if primary_player != null and not primary_in_preview:
		if _precharge_timer > 0.0:
			_precharge_timer -= dt
			_hull_arc_rebuild_cd -= dt
			if _hull_arc_rebuild_cd <= 0.0:
				_hull_arc_rebuild_cd = 0.05
				_rebuild_hull_arcs(_precharge_player, 4, 0.14, _rng)
			var pc_env: float = clampf(1.0 - _precharge_timer / PRECHARGE_DURATION, 0.2, 1.0) * (0.55 + 0.45 * _rng.randf())
			_arc_core_mat.set_shader_parameter("intensity", pc_env * 0.72)
			_arc_sheath_mat.set_shader_parameter("intensity", pc_env * 0.55)
			if _precharge_timer <= 0.0:
				trigger_player_strike(_precharge_player, _precharge_hud, false)
				_precharge_player = null
				_precharge_hud = null
		else:
			_player_strike_timer -= dt
			if _player_strike_timer <= 0.0:
				_player_strike_timer = _rng.randf_range(15.0, 26.0)
				_precharge_timer = PRECHARGE_DURATION
				_precharge_player = primary_player
				_precharge_hud = _lookup_hud(hud_map, primary_player)
				_hull_arc_rebuild_cd = 0.0

	var hero_env: float = 0.0
	var hero_disp_pos: Vector3 = _hero_impact_pos
	if _hero_active:
		_hero_elapsed += dt
		var delta_pos: Vector3 = Vector3.ZERO
		if _hero_track_player != null and is_instance_valid(_hero_track_player):
			var tp_pos: Vector3 = _hero_track_player.global_position if _hero_track_player.is_inside_tree() else _hero_track_player.position
			delta_pos = tp_pos - _hero_ship_anchor
			_hero_bolt_root.position = _hero_base_offset + delta_pos
			if _cloud_flare != null:
				if _cloud_flare.is_inside_tree():
					_cloud_flare.global_position = _cloud_flare_origin + delta_pos
				else:
					_cloud_flare.position = _cloud_flare_origin + delta_pos
			if _impact_flare != null:
				if _impact_flare.is_inside_tree():
					_impact_flare.global_position = _impact_flare_origin + delta_pos
				else:
					_impact_flare.position = _impact_flare_origin + delta_pos
		hero_disp_pos = _hero_impact_pos + delta_pos
		var hero_dur: float = maxf(float(_hero_env_prof.get("duration", STRIKE_DURATION)), 0.1)
		hero_env = _eval_return_envelope(_hero_elapsed, _hero_env_prof)
		if _hero_elapsed >= hero_dur:
			_hero_active = false
			hero_env = 0.0
			_hero_core_im.clear_surfaces()
			_hero_sheath_im.clear_surfaces()
	_core_mat.set_shader_parameter("intensity", hero_env)
	_sheath_mat.set_shader_parameter("intensity", hero_env)
	_cloud_flare_mat.set_shader_parameter("intensity", hero_env)
	_impact_flare_mat.set_shader_parameter("intensity", hero_env)
	if _cloud_flare != null:
		_cloud_flare.visible = (hero_env > 0.01)
	if _impact_flare != null:
		_impact_flare.visible = (hero_env > 0.01)

	var amb_env: float = 0.0
	if _amb_active:
		_amb_elapsed += dt
		var amb_dur: float = maxf(float(_amb_env_prof.get("duration", STRIKE_DURATION)), 0.1)
		amb_env = _eval_return_envelope(_amb_elapsed, _amb_env_prof)
		if _amb_elapsed >= amb_dur:
			_amb_active = false
			amb_env = 0.0
			_amb_core_im.clear_surfaces()
			_amb_sheath_im.clear_surfaces()
	_amb_core_mat.set_shader_parameter("intensity", amb_env)
	_amb_sheath_mat.set_shader_parameter("intensity", amb_env)

	var amb2_env: float = 0.0
	if _amb2_active:
		_amb2_elapsed += dt
		var amb2_dur: float = maxf(float(_amb2_env_prof.get("duration", STRIKE_DURATION)), 0.1)
		amb2_env = _eval_return_envelope(_amb2_elapsed, _amb2_env_prof)
		if _amb2_elapsed >= amb2_dur:
			_amb2_active = false
			amb2_env = 0.0
			_amb2_core_im.clear_surfaces()
			_amb2_sheath_im.clear_surfaces()
	_amb2_core_mat.set_shader_parameter("intensity", amb2_env)
	_amb2_sheath_mat.set_shader_parameter("intensity", amb2_env)

	if _hull_arc_timer > 0.0:
		_hull_arc_timer -= dt
		if _hull_arc_player != null and is_instance_valid(_hull_arc_player):
			_hull_arc_rebuild_cd -= dt
			if _hull_arc_rebuild_cd <= 0.0:
				_hull_arc_rebuild_cd = 0.055
				_rebuild_hull_arcs(_hull_arc_player, 6, 0.21, _rng)
		var arc_fade: float = clampf(_hull_arc_timer / 0.8, 0.0, 1.0) * (0.62 + 0.38 * _rng.randf())
		_arc_core_mat.set_shader_parameter("intensity", arc_fade)
		_arc_sheath_mat.set_shader_parameter("intensity", arc_fade)
		if _hull_arc_timer <= 0.0:
			_hull_arc_core_im.clear_surfaces()
			_hull_arc_sheath_im.clear_surfaces()
	elif _precharge_timer <= 0.0:
		_arc_core_mat.set_shader_parameter("intensity", 0.0)
		_arc_sheath_mat.set_shader_parameter("intensity", 0.0)

	# Drive cloud flash OmniLight3D and ocean specular lightning glints from strongest active cell.
	var target_lt_boost: float = maxf(hero_env * _hero_peak_ocean, maxf(amb_env * 1.45, amb2_env * 1.25))
	_current_lt_boost = lerpf(_current_lt_boost, target_lt_boost, minf(1.0, dt * 26.0))
	var dom_amb_env: float = maxf(amb_env, amb2_env)
	var dom_amb_pos: Vector3 = _amb_impact_pos if amb_env >= amb2_env else _amb2_impact_pos
	var dom_amb_col: Color = _amb_flash_color if amb_env >= amb2_env else _amb2_flash_color
	if hero_env >= dom_amb_env and hero_env > 0.01:
		_current_lt_pos = Vector3(hero_disp_pos.x, _ocean_y, hero_disp_pos.z)
	elif dom_amb_env > 0.01:
		_current_lt_pos = Vector3(dom_amb_pos.x, _ocean_y, dom_amb_pos.z)

	if _flash_light != null and is_instance_valid(_flash_light):
		if hero_env >= dom_amb_env and hero_env > 0.01:
			var hp_fl: Vector3 = hero_disp_pos + Vector3(0.0, 68.0, 0.0)
			if _flash_light.is_inside_tree():
				_flash_light.global_position = hp_fl
			else:
				_flash_light.position = hp_fl
			_flash_light.light_color = _hero_flash_color
			_flash_light.light_energy = hero_env * _hero_peak_light
		elif dom_amb_env > 0.01:
			var ap_fl: Vector3 = dom_amb_pos + Vector3(0.0, 220.0, 0.0)
			if _flash_light.is_inside_tree():
				_flash_light.global_position = ap_fl
			else:
				_flash_light.position = ap_fl
			_flash_light.light_color = dom_amb_col
			_flash_light.light_energy = dom_amb_env * 4.8
		elif _precharge_timer > 0.0 and _precharge_player != null and is_instance_valid(_precharge_player):
			var pc_p: Vector3 = _precharge_player.global_position if _precharge_player.is_inside_tree() else _precharge_player.position
			var pc_fl: Vector3 = pc_p + Vector3(0.0, 12.0, 0.0)
			if _flash_light.is_inside_tree():
				_flash_light.global_position = pc_fl
			else:
				_flash_light.position = pc_fl
			_flash_light.light_color = Color(0.66, 0.88, 1.0)
			_flash_light.light_energy = 0.75 * (0.4 + 0.6 * _rng.randf())
		else:
			_flash_light.light_energy = 0.0

	# Sync CinemaFX storm cloud sheet-lightning in lockstep with active Kamino bolts.
	var sky_flash_e: float = clampf(maxf(hero_env * 1.45, dom_amb_env * 1.25), 0.0, 2.0)
	var sky_flash_col: Color = _hero_flash_color if (hero_env >= dom_amb_env and hero_env > 0.01) else dom_amb_col
	var sky_flash_src: Vector3 = (hero_disp_pos + Vector3(0.0, 380.0, 0.0)) if (hero_env >= dom_amb_env and hero_env > 0.01) else (dom_amb_pos + Vector3(0.0, 420.0, 0.0))
	var sky_flash_dir: Vector3 = (sky_flash_src - anchor).normalized()
	_sync_sky_storm_flash(sky_flash_e, sky_flash_dir, sky_flash_col)

	_push_ocean_uniforms()
