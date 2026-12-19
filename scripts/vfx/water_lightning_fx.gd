class_name WaterLightningFX
extends Node3D

# High-FPS ocean physics, Gerstner swells, wingtip water-skim wake & spray plumes,
# and realistic Kamino forked 3D lightning with direct player strikes (v0.15.2).
# Strictly 7-bit ASCII.

const NEAR_SIZE: float = 4800.0
const NEAR_SUBDIV: int = 184
const NEAR_STEP: float = 8.0
const FAR_SIZE: float = 24000.0
const FAR_SUBDIV: int = 16
const MAX_WAKE_POINTS: int = 10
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

const NEAR_OCEAN_SHADER := """
shader_type spatial;
render_mode unshaded, fog_disabled;

uniform vec3 deep_col : source_color = vec3(0.010, 0.026, 0.040);
uniform vec3 shallow_col : source_color = vec3(0.034, 0.078, 0.100);
uniform vec3 reef_col : source_color = vec3(0.14, 0.78, 0.74);
uniform vec3 foam_col : source_color = vec3(0.70, 0.80, 0.88);
uniform vec3 haze_col : source_color = vec3(0.100, 0.160, 0.190);
uniform vec3 sun_dir = vec3(-0.34, 0.30, -0.89);
uniform float world_size = 5600.0;
uniform float is_storm = 1.0;
uniform float u_wave_time = 0.0;
uniform float lightning_boost = 0.0;
uniform vec3 lightning_pos = vec3(0.0, 0.0, 0.0);
uniform float has_wake = 0.0;
uniform float mobile_mode = 0.0;
uniform vec4 wake_points[10];
uniform vec4 pier_zones[3];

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
	vec2 u = VERTEX.xz / 2400.0;
	vec2 warped = sign(u) * (0.17 * abs(u) + 0.83 * u * u) * 2400.0;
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
	} else {
		gerstner_accum(xz, vec2(0.860160, 0.510025), 0.042454, 0.82, 1.15, 0.66, 0.20, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.521985, 0.852955), 0.071399, 0.50, 1.48, 0.62, 1.70, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.240150, -0.970736), 0.130900, 0.30, 1.90, 0.56, 3.30, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.898431, -0.439115), 0.241661, 0.18, 2.40, 0.50, 4.90, u_wave_time, disp, dpdx, dpdz, crest);
	}

	float edge_dist = max(abs(VERTEX.x), abs(VERTEX.z));
	float edge_taper = 1.0 - smoothstep(1850.0, 2380.0, edge_dist);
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

	// Dual-layer scrolling micro-ripples gated & squared-attenuated to prevent distant diamond aliasing.
	vec3 micro_n = vec3(0.0);
	if (detail_atten > 0.05) {
		vec2 rwp = is_storm > 0.5 ? (mat2(vec2(0.866, 0.500), vec2(-0.500, 0.866)) * wp) : wp;
		vec2 rp1 = rwp * (is_storm > 0.5 ? 0.048 : 0.072) + vec2(u_wave_time * 0.55, -u_wave_time * 0.38);
		vec2 rp2 = rwp * (is_storm > 0.5 ? 0.118 : 0.16) + vec2(-u_wave_time * 0.82, u_wave_time * 0.64);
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
			rn0 = oc_fbm2(rp1) * 0.66 + oc_noise(rp2) * 0.34;
			rnx = oc_fbm2(rp1 + vec2(eps1, 0.0)) * 0.66 + oc_noise(rp2 + vec2(eps2, 0.0)) * 0.34;
			rnz = oc_fbm2(rp1 + vec2(0.0, eps1)) * 0.66 + oc_noise(rp2 + vec2(0.0, eps2)) * 0.34;
		}
		float ripple_str = (is_storm > 0.5 ? 1.48 : 1.08) * detail_atten * detail_atten;
		vec2 g_r = vec2(rn0 - rnx, rn0 - rnz) * ripple_str;
		if (is_storm > 0.5) {
			g_r = mat2(vec2(0.866, -0.500), vec2(0.500, 0.866)) * g_r;
		}
		micro_n = vec3(g_r.x, 0.0, g_r.y);
	}

	// Dynamic wake foam rings & churning trails directly behind skimming wingtips.
	float wake_foam = 0.0;
	float wake_chop = 0.0;
	vec2 wake_jitter = vec2(0.0);
	float foam_fine = oc_noise(wp * 0.28 + vec2(-u_wave_time * 0.45, u_wave_time * 0.38));
	if (has_wake > 0.5) {
		float wake_n_t = oc_fbm2(wp * 0.16 + vec2(-u_wave_time * 0.6, u_wave_time * 0.45));
		for (int i = 0; i < 10; i++) {
			vec4 wk = wake_points[i];
			if (wk.w <= 0.01) {
				continue;
			}
			vec2 dvec = wp - wk.xz;
			float d = length(dvec);
			float age = clamp(1.0 - wk.w, 0.0, 1.0);
			float core_r = mix(3.4, 9.5, age);
			float ring_r = mix(3.8, 18.5, age);
			float ring_w = mix(1.6, 4.2, age);
			float froth = smoothstep(0.28, 0.82, wake_n_t * 0.72 + foam_fine * 0.38);
			float core_f = exp(-(d * d) / (core_r * core_r)) * wk.w * (0.35 + froth * 0.88);
			float rd = (d - ring_r) / ring_w;
			float ring_f = exp(-(rd * rd)) * wk.w * (0.24 + froth * 0.92);
			wake_foam = max(wake_foam, core_f * 1.05 + ring_f * 0.82);
			wake_chop = max(wake_chop, (core_f + ring_f) * 0.7);
		}
		wake_foam = clamp(wake_foam, 0.0, 1.0);
		wake_jitter = vec2(wake_n_t - 0.5, oc_noise(wp * 0.21 + vec2(3.4, -2.2)) - 0.5) * wake_chop * 0.9;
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
	vec3 wave_n = normalize(px_wave_n + micro_n + vec3(wake_jitter.x, 0.0, wake_jitter.y));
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
		base += vec3(0.04, 0.30, 0.36) * sss * (1.0 + lightning_boost * 1.45);

		// Breaking lacy whitecap crests + downwind Langmuir foam streaks.
		float foam_micro = oc_noise(wp * 0.52 + vec2(u_wave_time * 0.62, -u_wave_time * 0.48));
		float lacy = foam_tex * 0.48 + foam_fine * 0.32 + foam_micro * 0.20;
		float crest_energy = px_crest * 0.48 + smoothstep(0.68, 0.98, h_norm) * 0.46;
		float foam_veins = smoothstep(0.40, 0.78, lacy);
		float whitecap = smoothstep(0.56, 0.96, crest_energy + lacy * 0.34) * (0.22 + 0.78 * foam_veins);
		float streaks = 0.0;
		if (v_edge_taper > 0.02 && detail_atten > 0.03) {
			vec2 wind_d = vec2(0.82, 0.57);
			vec2 wind_p = vec2(-0.57, 0.82);
			vec2 streak_uv = vec2(dot(wp, wind_d) * 0.012 - u_wave_time * 0.14, dot(wp, wind_p) * 0.068);
			float st_n = mobile_mode > 0.5 ? oc_fbm2(streak_uv) : oc_fbm(streak_uv);
			streaks = smoothstep(0.64, 0.90, st_n + h_norm * 0.20) * 0.32 * smoothstep(0.03, 0.18, detail_atten);
		}
		float near_foam = clamp(whitecap + streaks, 0.0, 1.0);
		float far_whitecap = smoothstep(0.62, 0.96, far_crest * 0.52 + smoothstep(0.68, 0.96, h_norm) * 0.42) * 0.30 * far_atten;
		crest_foam = mix(far_whitecap, near_foam, v_edge_taper);

		// Tipoca City stilt surge foam around the 3 cloning complexes.
		float pier_foam = 0.0;
		for (int j = 0; j < 3; j++) {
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
		base = mix(base, foam_col, crest_foam * 0.80);
	} else {
		float r = length(wp);
		float isl = clamp(1.0 - r / (world_size * 0.235), 0.0, 1.0);
		float atoll = clamp(1.0 - abs(r - world_size * 0.30) / (world_size * 0.105), 0.0, 1.0);
		float reef = clamp(isl * 1.25 + atoll * 0.95, 0.0, 1.0);
		vec3 water_col = mix(deep_col, shallow_col, smoothstep(0.08, 0.62, reef));
		water_col = mix(water_col, reef_col, smoothstep(0.55, 0.95, reef) * 0.78);
		float shore_foam = smoothstep(0.66, 0.90, reef + foam_tex * 0.18) * (1.0 - smoothstep(0.92, 0.99, reef));
		crest_foam = smoothstep(0.42, 0.82, px_crest * 0.64 + foam_tex * 0.36) * 0.46 * v_edge_taper;
		vec3 ld_t = normalize(sun_dir);
		vec3 vw_t = normalize(CAMERA_POSITION_WORLD - v_world);
		float sss_t = pow(clamp(dot(vw_t, -ld_t + wave_n * 0.6), 0.0, 1.0), 2.8) * clamp(px_crest * 0.85, 0.0, 1.0);
		base = water_col + vec3(0.06, 0.42, 0.46) * sss_t * 0.52;
		base = mix(base, foam_col, clamp(shore_foam * 0.82 + crest_foam, 0.0, 0.95));
	}

	// Blend bright churning white wingtip wake foam over the water surface.
	vec3 wake_col = mix(vec3(0.86, 0.96, 1.0), vec3(1.0, 1.0, 1.0), wake_foam);
	if (is_storm > 0.5) {
		wake_col *= (0.86 + lightning_boost * 0.45);
	}
	base = mix(base, wake_col, clamp(wake_foam * 0.92, 0.0, 0.96));

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float fres = pow(clamp(1.0 - dot(wave_n, view_w), 0.0, 1.0), is_storm > 0.5 ? 3.2 : 3.8);

	float spec_pow = is_storm > 0.5 ? mix(42.0, 120.0, detail_atten * v_edge_taper) : 240.0;
	float spec_gain = is_storm > 0.5 ? (1.75 + lightning_boost * 1.45) : 4.4;
	float spec = pow(max(dot(wave_n, half_v), 0.0), spec_pow) * spec_gain;
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), is_storm > 0.5 ? 14.0 : 22.0) * (is_storm > 0.5 ? 0.30 : 0.36);
	vec3 sun_tint = is_storm > 0.5 ? vec3(0.76, 0.88, 1.0) : vec3(1.0, 0.95, 0.80);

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

	float fres_w = is_storm > 0.5 ? 0.58 : 0.44;
	vec3 sky_refl = haze_col * (1.0 + lightning_boost * (is_storm > 0.5 ? 0.52 : 0.0));
	float foam_mask = clamp(crest_foam + wake_foam, 0.0, 1.0);
	float slope_lit = is_storm > 0.5 ? (0.48 + 0.64 * clamp(dot(wave_n, ld) * 0.5 + 0.5, 0.0, 1.0)) : (0.68 + 0.42 * clamp(dot(wave_n, ld), 0.0, 1.0));
	base *= slope_lit;
	base = mix(base, sky_refl, fres * fres_w * (1.0 - foam_mask * 0.55));
	base += sun_tint * (spec + spec_broad) * (1.0 - wake_foam * 0.5) + lt_glint;

	float exp_fog = is_storm > 0.5 ? (1.0 - exp(-cam_dist * 0.00044)) : smoothstep(950.0, 4200.0, cam_dist);
	float sun_mie = is_storm > 0.5 ? pow(max(dot(-view_w, ld), 0.0), 3.6) * 0.065 : 0.0;
	vec3 fog_c = haze_col * (1.0 + lightning_boost * 0.18) + sun_tint * sun_mie;
	ALBEDO = mix(base, fog_c, clamp(exp_fog, 0.0, 0.99));
}
"""

const FAR_OCEAN_SHADER := """
shader_type spatial;
render_mode unshaded, fog_disabled;

uniform vec3 deep_col : source_color = vec3(0.010, 0.026, 0.040);
uniform vec3 shallow_col : source_color = vec3(0.034, 0.078, 0.100);
uniform vec3 reef_col : source_color = vec3(0.14, 0.78, 0.74);
uniform vec3 foam_col : source_color = vec3(0.70, 0.80, 0.88);
uniform vec3 haze_col : source_color = vec3(0.100, 0.160, 0.190);
uniform vec3 sun_dir = vec3(-0.34, 0.30, -0.89);
uniform float world_size = 5600.0;
uniform float is_storm = 1.0;
uniform float u_wave_time = 0.0;
uniform float lightning_boost = 0.0;
uniform vec2 near_center_xz = vec2(0.0, 0.0);
uniform float near_half_size = 2365.0;

varying vec3 v_world;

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
		crest_foam = smoothstep(0.60, 0.95, f_crest * 0.56 + smoothstep(0.66, 0.94, h_norm) * 0.46) * 0.34 * far_atten;
		base = mix(base, foam_col, crest_foam * 0.80);
	} else {
		float atten = exp(-cam_dist * 0.00055);
		float s1 = sin(wp.x * 0.014 + wp.y * 0.009 + u_wave_time * 0.7);
		float s2 = cos(-wp.x * 0.011 + wp.y * 0.017 + u_wave_time * 0.9);
		wave_n = normalize(vec3(s1 * 0.045 * atten, 1.0, s2 * 0.045 * atten));
		float r = length(wp);
		float isl = clamp(1.0 - r / (world_size * 0.235), 0.0, 1.0);
		float atoll = clamp(1.0 - abs(r - world_size * 0.30) / (world_size * 0.105), 0.0, 1.0);
		float reef = clamp(isl * 1.25 + atoll * 0.95, 0.0, 1.0);
		vec3 water_col = mix(deep_col, shallow_col, smoothstep(0.08, 0.62, reef));
		water_col = mix(water_col, reef_col, smoothstep(0.55, 0.95, reef) * 0.78);
		float shore_foam = smoothstep(0.66, 0.90, reef) * (1.0 - smoothstep(0.92, 0.99, reef));
		base = mix(water_col, foam_col, clamp(shore_foam * 0.72, 0.0, 0.90));
	}

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float fres = pow(clamp(1.0 - dot(wave_n, view_w), 0.0, 1.0), is_storm > 0.5 ? 3.2 : 3.8);
	float spec_pow = is_storm > 0.5 ? 42.0 : 240.0;
	float spec_gain = is_storm > 0.5 ? (1.75 + lightning_boost * 1.45) : 4.4;
	float spec = pow(max(dot(wave_n, half_v), 0.0), spec_pow) * spec_gain;
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), is_storm > 0.5 ? 14.0 : 22.0) * (is_storm > 0.5 ? 0.30 : 0.36);
	vec3 sun_tint = is_storm > 0.5 ? vec3(0.76, 0.88, 1.0) : vec3(1.0, 0.95, 0.80);
	float fres_w = is_storm > 0.5 ? 0.58 : 0.44;
	vec3 sky_refl = haze_col * (1.0 + lightning_boost * (is_storm > 0.5 ? 0.52 : 0.0));
	float slope_lit = is_storm > 0.5 ? (0.48 + 0.64 * clamp(dot(wave_n, ld) * 0.5 + 0.5, 0.0, 1.0)) : (0.68 + 0.42 * clamp(dot(wave_n, ld), 0.0, 1.0));
	base *= slope_lit;
	base = mix(base, sky_refl, fres * fres_w * (1.0 - crest_foam * 0.55));
	base += sun_tint * (spec + spec_broad);
	if (is_storm > 0.5 && lightning_boost > 0.01) {
		float lt_sheen = pow(max(dot(wave_n, half_v), 0.0), 10.0) * 0.42 * exp(-cam_dist * 0.00045);
		base += vec3(0.62, 0.84, 1.0) * lt_sheen * lightning_boost;
	}

	float exp_fog = is_storm > 0.5 ? (1.0 - exp(-cam_dist * 0.00044)) : smoothstep(950.0, 4200.0, cam_dist);
	float sun_mie = is_storm > 0.5 ? pow(max(dot(-view_w, ld), 0.0), 3.6) * 0.065 : 0.0;
	vec3 fog_c = haze_col * (1.0 + lightning_boost * 0.18) + sun_tint * sun_mie;
	ALBEDO = mix(base, fog_c, clamp(exp_fog, 0.0, 0.99));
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

const LIGHTNING_BOLT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(0.95, 0.99, 1.0);
uniform vec3 glow_col : source_color = vec3(0.32, 0.66, 1.0);
uniform vec3 violet_col : source_color = vec3(0.56, 0.36, 1.0);
uniform float intensity = 1.0;
uniform float is_core = 1.0;
uniform float gain = 5.2;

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
var _near_mat: ShaderMaterial = null
var _far_mat: ShaderMaterial = null
var _ocean_mode: String = "kamino"
var _is_storm: bool = true
var _ocean_y: float = 0.0
var _ocean_active: bool = false
var _wake_points: Array[Vector4] = []
var _wake_write_idx: int = 0
var _wake_spawn_cd: float = 0.0
var _last_wake_pos: Vector3 = Vector3(1e9, 1e9, 1e9)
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
var _rng := RandomNumberGenerator.new()

var _core_mat: ShaderMaterial = null
var _sheath_mat: ShaderMaterial = null
var _amb_core_mat: ShaderMaterial = null
var _amb_sheath_mat: ShaderMaterial = null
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

func _init_wake_buffer() -> void:
	_wake_points.clear()
	for _i in range(MAX_WAKE_POINTS):
		_wake_points.append(Vector4(0.0, 0.0, 0.0, 0.0))

static func _eval_gerstner_disp(x0: float, z0: float, t: float, is_storm: bool) -> Vector3:
	var waves: Array = KAMINO_WAVES if is_storm else SCARIF_WAVES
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

static func sample_wave_height(wx: float, wz: float, t: float, is_storm: bool) -> float:
	# Fixed-point inversion recovers undisplaced grid (x0, z0) matching GPU Gerstner vertices.
	var x0: float = wx
	var z0: float = wz
	for _iter in range(5):
		var d: Vector3 = _eval_gerstner_disp(x0, z0, t, is_storm)
		x0 = wx - d.x
		z0 = wz - d.z
	return _eval_gerstner_disp(x0, z0, t, is_storm).y

func setup_ocean(parent_root: Node3D, mode: String, ocean_y: float, sun_dir: Vector3, haze_col: Color) -> void:
	if _ocean_root != null and is_instance_valid(_ocean_root):
		_ocean_root.queue_free()
		_ocean_root = null
	_ocean_mode = mode.to_lower()
	_is_storm = (_ocean_mode == "kamino")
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
	var deep_c: Color = Color(0.010, 0.026, 0.040) if _is_storm else Color(0.01, 0.16, 0.34)
	var shallow_c: Color = Color(0.034, 0.078, 0.100) if _is_storm else Color(0.04, 0.62, 0.68)
	var reef_c: Color = Color(0.14, 0.78, 0.74)
	var foam_c: Color = Color(0.70, 0.80, 0.88) if _is_storm else Color(0.94, 0.98, 1.0)
	var haz_c: Color = Color(0.24, 0.34, 0.40) if _is_storm else (
		haze_col if (haze_col.r + haze_col.g + haze_col.b) > 0.01 else Color(0.62, 0.86, 0.96)
	)
	var pier_zones: Array[Vector4] = []
	if _is_storm:
		pier_zones.append(Vector4(0.0, -900.0, 155.0, 1.0))
		pier_zones.append(Vector4(-640.0, -760.0, 115.0, 1.0))
		pier_zones.append(Vector4(660.0, -820.0, 120.0, 1.0))
	else:
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))
		pier_zones.append(Vector4(0.0, 0.0, 1.0, 0.0))

	var near_sh := Shader.new()
	near_sh.code = NEAR_OCEAN_SHADER
	_near_mat = ShaderMaterial.new()
	_near_mat.shader = near_sh
	_near_mat.set_shader_parameter("deep_col", deep_c)
	_near_mat.set_shader_parameter("shallow_col", shallow_c)
	_near_mat.set_shader_parameter("reef_col", reef_c)
	_near_mat.set_shader_parameter("foam_col", foam_c)
	_near_mat.set_shader_parameter("haze_col", haz_c)
	_near_mat.set_shader_parameter("sun_dir", sdir)
	_near_mat.set_shader_parameter("world_size", 5600.0)
	_near_mat.set_shader_parameter("is_storm", 1.0 if _is_storm else 0.0)
	_near_mat.set_shader_parameter("u_wave_time", sim_time)
	_near_mat.set_shader_parameter("lightning_boost", 0.0)
	_near_mat.set_shader_parameter("lightning_pos", Vector3(0.0, _ocean_y, 0.0))
	_near_mat.set_shader_parameter("has_wake", 0.0)
	_near_mat.set_shader_parameter("mobile_mode", 1.0 if SquadronState.is_mobile_mode() else 0.0)
	_near_mat.set_shader_parameter("wake_points", _wake_points)
	_near_mat.set_shader_parameter("pier_zones", pier_zones)

	var near_subdiv: int = 96 if SquadronState.is_mobile_mode() else NEAR_SUBDIV
	var near_pm := PlaneMesh.new()
	near_pm.size = Vector2(NEAR_SIZE, NEAR_SIZE)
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
	far_sh.code = FAR_OCEAN_SHADER
	_far_mat = ShaderMaterial.new()
	_far_mat.shader = far_sh
	_far_mat.set_shader_parameter("deep_col", deep_c)
	_far_mat.set_shader_parameter("shallow_col", shallow_c)
	_far_mat.set_shader_parameter("reef_col", reef_c)
	_far_mat.set_shader_parameter("foam_col", foam_c)
	_far_mat.set_shader_parameter("haze_col", haz_c)
	_far_mat.set_shader_parameter("sun_dir", sdir)
	_far_mat.set_shader_parameter("world_size", 5600.0)
	_far_mat.set_shader_parameter("is_storm", 1.0 if _is_storm else 0.0)
	_far_mat.set_shader_parameter("u_wave_time", sim_time)
	_far_mat.set_shader_parameter("lightning_boost", 0.0)
	_far_mat.set_shader_parameter("near_center_xz", Vector2.ZERO)
	_far_mat.set_shader_parameter("near_half_size", 2365.0)

	var far_pm := PlaneMesh.new()
	far_pm.size = Vector2(FAR_SIZE, FAR_SIZE)
	far_pm.subdivide_width = FAR_SUBDIV
	far_pm.subdivide_depth = FAR_SUBDIV
	_far_ocean = MeshInstance3D.new()
	_far_ocean.name = "FarHorizonOcean"
	_far_ocean.mesh = far_pm
	_far_ocean.material_override = _far_mat
	_far_ocean.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_far_ocean.position = Vector3(0.0, _ocean_y, 0.0)
	_ocean_root.add_child(_far_ocean)

	_setup_spray_pool(_ocean_root)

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
	_spray_pool_size = 96 if SquadronState.is_mobile_mode() else SPRAY_POOL_SIZE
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
		_far_ocean.position = Vector3(sx, _ocean_y, sz)
	if _far_mat != null:
		_far_mat.set_shader_parameter("near_center_xz", Vector2(sx, sz))

func _push_ocean_uniforms() -> void:
	if _near_mat != null:
		var wake_on: float = 0.0
		for i in range(MAX_WAKE_POINTS):
			if _wake_points[i].w > 0.01:
				wake_on = 1.0
				break
		_near_mat.set_shader_parameter("u_wave_time", sim_time)
		_near_mat.set_shader_parameter("has_wake", wake_on)
		_near_mat.set_shader_parameter("wake_points", _wake_points)
		_near_mat.set_shader_parameter("lightning_boost", _current_lt_boost)
		_near_mat.set_shader_parameter("lightning_pos", _current_lt_pos)
	if _far_mat != null:
		_far_mat.set_shader_parameter("u_wave_time", sim_time)
		_far_mat.set_shader_parameter("lightning_boost", _current_lt_boost)

func _push_wake_point(wx: float, wy: float, wz: float, strength: float = 1.0) -> void:
	_wake_points[_wake_write_idx] = Vector4(wx, wy, wz, clampf(strength, 0.0, 1.0))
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
			var wy: float = _ocean_y + sample_wave_height(pos.x, pos.z, sim_time, _is_storm)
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

	# Age active wake points smoothly down to 0.
	for i in range(MAX_WAKE_POINTS):
		var wk: Vector4 = _wake_points[i]
		if wk.w > 0.0:
			wk.w = maxf(0.0, wk.w - dt * 0.42)
			_wake_points[i] = wk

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

		var wy_l: float = _ocean_y + sample_wave_height(left_tip.x, left_tip.z, sim_time, _is_storm)
		var wy_r: float = _ocean_y + sample_wave_height(right_tip.x, right_tip.z, sim_time, _is_storm)
		var wy_b: float = _ocean_y + sample_wave_height(belly_pt.x, belly_pt.z, sim_time, _is_storm)

		var cl_l: float = left_tip.y - wy_l
		var cl_r: float = right_tip.y - wy_r
		var cl_b: float = belly_pt.y - wy_b

		if cl_b < BELLY_IMPACT_DEPTH:
			if not in_prev:
				_spawn_belly_impact_splash(Vector3(belly_pt.x, wy_b, belly_pt.z), fwd)
				_push_wake_point(belly_pt.x, wy_b, belly_pt.z, 1.0)
				if pl.has_method("apply_collision_bounce"):
					pl.call("apply_collision_bounce", Vector3.UP, 18.0, "WATER IMPACT - PULL UP!")
				if _splash_sfx_cd <= 0.0:
					_splash_sfx_cd = 0.75
					_play_sfx_safe("shield_break", -15.5)
			continue

		var left_skim: bool = (cl_l <= skim_clr and cl_b > BELLY_SKIM_MIN)
		var right_skim: bool = (cl_r <= skim_clr and cl_b > BELLY_SKIM_MIN)
		if left_skim or right_skim:
			var skim_l_k: float = clampf(1.0 - maxf(cl_l, 0.0) / skim_clr, 0.25, 1.0) if left_skim else 0.0
			var skim_r_k: float = clampf(1.0 - maxf(cl_r, 0.0) / skim_clr, 0.25, 1.0) if right_skim else 0.0
			var skim_k: float = maxf(skim_l_k, skim_r_k)
			any_skim = true
			max_skim_k = maxf(max_skim_k, skim_k)

			var contact_tip: Vector3 = Vector3(left_tip.x, wy_l, left_tip.z) if skim_l_k >= skim_r_k else Vector3(right_tip.x, wy_r, right_tip.z)
			if _wake_spawn_cd <= 0.0 or contact_tip.distance_to(_last_wake_pos) >= 6.5:
				_push_wake_point(contact_tip.x, contact_tip.y, contact_tip.z, 1.0)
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
			var wind_dir := Vector3(0.82, 0.22, 0.57)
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
		var wy: float = _ocean_y + sample_wave_height(wp.x, wp.z, sim_time, _is_storm)
		var strength: float = lerpf(1.0, 0.22, u)
		_wake_points[i] = Vector4(wp.x, wy, wp.z, strength)
	_wake_write_idx = 0
	_last_wake_pos = contact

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
# Realistic Kamino Forked 3D Lightning & Direct Player Strikes
# ---------------------------------------------------------------------------

func _make_bolt_material(is_core: bool, gain_val: float, core_c: Color, glow_c: Color, violet_c: Color) -> ShaderMaterial:
	var sh := Shader.new()
	sh.code = LIGHTNING_BOLT_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("core_col", core_c)
	mat.set_shader_parameter("glow_col", glow_c)
	mat.set_shader_parameter("violet_col", violet_c)
	mat.set_shader_parameter("is_core", 1.0 if is_core else 0.0)
	mat.set_shader_parameter("gain", gain_val)
	mat.set_shader_parameter("intensity", 0.0)
	return mat

func setup_kamino_lightning(parent_root: Node3D, flash_light: OmniLight3D) -> void:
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
	_preview_hold = false
	_precharge_timer = 0.0
	_hull_arc_timer = 0.0
	_current_lt_boost = 0.0
	_amb_timer = _rng.randf_range(3.0, 6.2)
	_player_strike_timer = _rng.randf_range(15.0, 26.0)

	var host: Node3D = parent_root if (parent_root != null and is_instance_valid(parent_root)) else self
	_lt_root = Node3D.new()
	_lt_root.name = "KaminoLightningRig"
	host.add_child(_lt_root)

	var core_c := Color(0.95, 0.99, 1.0)
	var glow_c := Color(0.32, 0.66, 1.0)
	var violet_c := Color(0.56, 0.36, 1.0)

	_core_mat = _make_bolt_material(true, 3.1, core_c, glow_c, violet_c)
	_sheath_mat = _make_bolt_material(false, 1.05, core_c, glow_c, violet_c)
	_amb_core_mat = _make_bolt_material(true, 2.8, core_c, glow_c, violet_c)
	_amb_sheath_mat = _make_bolt_material(false, 0.95, core_c, glow_c, violet_c)
	_arc_core_mat = _make_bolt_material(true, 2.8, core_c, Color(0.42, 0.82, 1.0), violet_c)
	_arc_sheath_mat = _make_bolt_material(false, 0.95, core_c, Color(0.35, 0.72, 1.0), violet_c)

	_hero_bolt_root = Node3D.new()
	_hero_bolt_root.name = "HeroLightningBolt"
	_lt_root.add_child(_hero_bolt_root)
	_hero_core_im = ImmediateMesh.new()
	_hero_sheath_im = ImmediateMesh.new()
	var h_core_mi := MeshInstance3D.new()
	h_core_mi.mesh = _hero_core_im
	h_core_mi.material_override = _core_mat
	h_core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	h_core_mi.extra_cull_margin = 2000.0
	_hero_bolt_root.add_child(h_core_mi)
	var h_sheath_mi := MeshInstance3D.new()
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
	var a_core_mi := MeshInstance3D.new()
	a_core_mi.mesh = _amb_core_im
	a_core_mi.material_override = _amb_core_mat
	a_core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a_core_mi.extra_cull_margin = 2000.0
	_amb_bolt_root.add_child(a_core_mi)
	var a_sheath_mi := MeshInstance3D.new()
	a_sheath_mi.mesh = _amb_sheath_im
	a_sheath_mi.material_override = _amb_sheath_mat
	a_sheath_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	a_sheath_mi.extra_cull_margin = 2000.0
	_amb_bolt_root.add_child(a_sheath_mi)

	_hull_arc_root = Node3D.new()
	_hull_arc_root.name = "HullElectricArcs"
	_lt_root.add_child(_hull_arc_root)
	_hull_arc_core_im = ImmediateMesh.new()
	_hull_arc_sheath_im = ImmediateMesh.new()
	var arc_c_mi := MeshInstance3D.new()
	arc_c_mi.mesh = _hull_arc_core_im
	arc_c_mi.material_override = _arc_core_mat
	arc_c_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_c_mi.extra_cull_margin = 500.0
	_hull_arc_root.add_child(arc_c_mi)
	var arc_s_mi := MeshInstance3D.new()
	arc_s_mi.mesh = _hull_arc_sheath_im
	arc_s_mi.material_override = _arc_sheath_mat
	arc_s_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_s_mi.extra_cull_margin = 500.0
	_hull_arc_root.add_child(arc_s_mi)

	var flare_sh := Shader.new()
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

	var fquad := QuadMesh.new()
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

func _subdivide_bolt(start_pt: Vector3, end_pt: Vector3, depth: int, jitter_ratio: float, rng: RandomNumberGenerator) -> Array[Vector3]:
	var pts: Array[Vector3] = [start_pt, end_pt]
	for _d in range(depth):
		var next_pts: Array[Vector3] = []
		next_pts.append(pts[0])
		for i in range(pts.size() - 1):
			var a: Vector3 = pts[i]
			var b: Vector3 = pts[i + 1]
			var seg: Vector3 = b - a
			var seg_len: float = seg.length()
			var mid: Vector3 = (a + b) * 0.5
			if seg_len > 0.01:
				var dir: Vector3 = seg / seg_len
				var ref_up: Vector3 = Vector3.FORWARD if absf(dir.y) > 0.9 else Vector3.UP
				var u: Vector3 = dir.cross(ref_up).normalized()
				var v: Vector3 = dir.cross(u).normalized()
				var disp: float = seg_len * jitter_ratio
				mid += u * rng.randf_range(-disp, disp) + v * rng.randf_range(-disp, disp)
			next_pts.append(mid)
			next_pts.append(b)
		pts = next_pts
	return pts

func _emit_bolt_ribbons(im: ImmediateMesh, pts: Array[Vector3], r_start: float, r_end: float, bright: float) -> void:
	var n: int = pts.size()
	if n < 2:
		return
	var seg_dir_init: Vector3 = (pts[n - 1] - pts[0]).normalized()
	if seg_dir_init.length_squared() < 0.01:
		seg_dir_init = Vector3.DOWN
	var ref_v: Vector3 = Vector3.FORWARD if absf(seg_dir_init.y) > 0.9 else Vector3.UP
	var basis_u: Vector3 = seg_dir_init.cross(ref_v).normalized()
	var basis_v: Vector3 = seg_dir_init.cross(basis_u).normalized()

	# 3-plane crossed star ribbons at 0, 60, and 120 deg look crisp from every camera angle.
	var col_v := Color(bright, bright, bright, 1.0)
	for plane_i in range(3):
		var ang: float = float(plane_i) * (PI / 3.0)
		var side_ref: Vector3 = basis_u * cos(ang) + basis_v * sin(ang)
		for i in range(n - 1):
			var p0: Vector3 = pts[i]
			var p1: Vector3 = pts[i + 1]
			var sd: Vector3 = (p1 - p0).normalized()
			var side: Vector3 = side_ref - sd * side_ref.dot(sd)
			if side.length_squared() < 0.001:
				side = basis_u
			else:
				side = side.normalized()
			var t0: float = float(i) / float(n - 1)
			var t1: float = float(i + 1) / float(n - 1)
			var w0: float = lerpf(r_start, r_end, t0)
			var w1: float = lerpf(r_start, r_end, t1)

			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(0.0, t0))
			im.surface_add_vertex(p0 - side * w0)
			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(1.0, t0))
			im.surface_add_vertex(p0 + side * w0)
			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(1.0, t1))
			im.surface_add_vertex(p1 + side * w1)

			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(0.0, t0))
			im.surface_add_vertex(p0 - side * w0)
			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(1.0, t1))
			im.surface_add_vertex(p1 + side * w1)
			im.surface_set_color(col_v)
			im.surface_set_uv(Vector2(0.0, t1))
			im.surface_add_vertex(p1 - side * w1)

func _build_forked_bolt(core_im: ImmediateMesh, sheath_im: ImmediateMesh, cloud_pt: Vector3, target_pt: Vector3,
		core_r: float, sheath_r: float, branch_count: int, rng: RandomNumberGenerator, add_ground_tail: bool) -> void:
	core_im.clear_surfaces()
	sheath_im.clear_surfaces()
	var main_pts: Array[Vector3] = _subdivide_bolt(cloud_pt, target_pt, 5, 0.25, rng)
	var branches: Array = []
	var max_b: int = clampi(branch_count, 3, 6)
	var n_main: int = main_pts.size()
	for b_i in range(max_b):
		var frac: float = lerpf(0.26, 0.84, (float(b_i) + rng.randf_range(0.15, 0.85)) / float(max_b))
		var idx: int = clampi(int(frac * float(n_main - 1)), 2, n_main - 3)
		var origin: Vector3 = main_pts[idx]
		var az: float = rng.randf_range(0.0, TAU)
		var horiz_len: float = rng.randf_range(65.0, 165.0) * (1.15 - frac * 0.55)
		var drop_len: float = rng.randf_range(95.0, 210.0) * (1.0 - frac * 0.35)
		var tip: Vector3 = origin + Vector3(cos(az) * horiz_len, -drop_len, sin(az) * horiz_len)
		var b_pts: Array[Vector3] = _subdivide_bolt(origin, tip, 4, 0.28, rng)
		branches.append({"pts": b_pts, "scale": rng.randf_range(0.56, 0.78), "bright": rng.randf_range(0.78, 1.0)})
		# Add delicate secondary twig fork on upper primary branches.
		if b_i % 2 == 0 and b_pts.size() > 6:
			var t_idx: int = clampi(int(float(b_pts.size()) * 0.45), 2, b_pts.size() - 3)
			var t_origin: Vector3 = b_pts[t_idx]
			var t_az: float = az + rng.randf_range(-1.1, 1.1)
			var t_tip: Vector3 = t_origin + Vector3(cos(t_az) * 48.0, -rng.randf_range(50.0, 95.0), sin(t_az) * 48.0)
			var t_pts: Array[Vector3] = _subdivide_bolt(t_origin, t_tip, 3, 0.30, rng)
			branches.append({"pts": t_pts, "scale": 0.38, "bright": 0.65})

	if add_ground_tail:
		var sea_y: float = _ocean_y + sample_wave_height(target_pt.x, target_pt.z, sim_time, _is_storm)
		if target_pt.y > sea_y + 18.0:
			var tail_end := Vector3(
				target_pt.x + rng.randf_range(-26.0, 26.0),
				sea_y,
				target_pt.z + rng.randf_range(-26.0, 26.0)
			)
			var tail_pts: Array[Vector3] = _subdivide_bolt(target_pt, tail_end, 4, 0.26, rng)
			branches.append({"pts": tail_pts, "scale": 0.56, "bright": 0.84})

	core_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_bolt_ribbons(core_im, main_pts, core_r, core_r * 0.38, 1.0)
	for br in branches:
		var sc: float = float(br["scale"])
		_emit_bolt_ribbons(core_im, br["pts"], core_r * sc, core_r * sc * 0.24, float(br["bright"]))
	core_im.surface_end()

	sheath_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_bolt_ribbons(sheath_im, main_pts, sheath_r, sheath_r * 0.45, 1.0)
	for br in branches:
		var sc2: float = float(br["scale"])
		_emit_bolt_ribbons(sheath_im, br["pts"], sheath_r * sc2 * 0.85, sheath_r * sc2 * 0.28, float(br["bright"]) * 0.88)
	sheath_im.surface_end()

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
	var xf: Transform3D = player.global_transform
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
	for _i in range(count):
		var a: Vector3 = anchors[rng.randi_range(0, anchors.size() - 1)]
		var b: Vector3 = anchors[rng.randi_range(0, anchors.size() - 1)]
		if a.distance_to(b) < 1.0:
			b = anchors[(rng.randi_range(0, anchors.size() - 1) + 2) % anchors.size()]
		var pts: Array[Vector3] = _subdivide_bolt(a, b, 3, 0.34, rng)
		arc_list.append(pts)

	_hull_arc_core_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	for pts in arc_list:
		_emit_bolt_ribbons(_hull_arc_core_im, pts, thickness, thickness * 0.65, 1.0)
	_hull_arc_core_im.surface_end()

	_hull_arc_sheath_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	for pts in arc_list:
		_emit_bolt_ribbons(_hull_arc_sheath_im, pts, thickness * 3.8, thickness * 2.4, 0.85)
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

func _spawn_ambient_strike(anchor_pos: Vector3) -> void:
	if not _lt_active:
		return
	var az: float = _rng.randf_range(0.0, TAU)
	var dist: float = _rng.randf_range(220.0, 920.0)
	var ix: float = anchor_pos.x + cos(az) * dist
	var iz: float = anchor_pos.z + sin(az) * dist
	var iy: float = _ocean_y + sample_wave_height(ix, iz, sim_time, _is_storm)
	var cloud_y: float = maxf(_ocean_y + 480.0, anchor_pos.y + 380.0)
	var cloud_pt := Vector3(ix + _rng.randf_range(-110.0, 110.0), cloud_y, iz + _rng.randf_range(-110.0, 110.0))
	var impact_pt := Vector3(ix, iy, iz)

	_amb_bolt_root.position = Vector3.ZERO
	_build_forked_bolt(_amb_core_im, _amb_sheath_im, cloud_pt, impact_pt, 0.46, 1.65, _rng.randi_range(3, 5), _rng, false)
	_amb_impact_pos = impact_pt
	_amb_elapsed = 0.0
	_amb_active = true
	_play_sfx_safe("thunder", _rng.randf_range(-12.0, -6.0))

func trigger_player_strike(player: Node3D, hud = null, preview_hold: bool = false) -> void:
	if not _lt_active or player == null or not is_instance_valid(player):
		return
	var rng := RandomNumberGenerator.new()
	if preview_hold:
		rng.seed = 7331
	else:
		rng.randomize()

	var extent: float = 12.0
	if "_extent" in player:
		extent = maxf(4.0, float(player.get("_extent")))
	var wing_side: float = 1.0 if (preview_hold or rng.randf() < 0.5) else -1.0
	var hit_pt: Vector3 = player.global_transform * Vector3(wing_side * extent * 0.45, extent * 0.06, 0.0)
	var cloud_y: float = maxf(_ocean_y + 480.0, hit_pt.y + 360.0)
	var cloud_pt := Vector3(
		hit_pt.x + wing_side * rng.randf_range(55.0, 115.0),
		cloud_y,
		hit_pt.z + rng.randf_range(-85.0, 85.0)
	)

	_hero_bolt_root.position = Vector3.ZERO
	_build_forked_bolt(_hero_core_im, _hero_sheath_im, cloud_pt, hit_pt, 0.30, 1.10, 6 if preview_hold else rng.randi_range(4, 6), rng, true)
	_cloud_flare_origin = cloud_pt
	_impact_flare_origin = hit_pt
	if _cloud_flare != null:
		_cloud_flare.global_position = cloud_pt
		_cloud_flare.visible = true
	if _impact_flare != null:
		_impact_flare.global_position = hit_pt
		_impact_flare.visible = true

	_hero_track_player = player
	_hero_ship_anchor = player.global_position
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
			_flash_light.global_position = hit_pt + Vector3(wing_side * 18.0, 42.0, 12.0)
			_flash_light.light_energy = _hero_peak_light
		_push_ocean_uniforms()
	else:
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

	# Ambient distant forked storm strikes every 3.0-6.2s.
	_amb_timer -= dt
	if _amb_timer <= 0.0:
		_amb_timer = _rng.randf_range(3.0, 6.2)
		var anchor: Vector3 = primary_player.global_position if primary_player != null else Vector3.ZERO
		_spawn_ambient_strike(anchor)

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
			delta_pos = _hero_track_player.global_position - _hero_ship_anchor
			_hero_bolt_root.position = _hero_base_offset + delta_pos
			if _cloud_flare != null:
				_cloud_flare.global_position = _cloud_flare_origin + delta_pos
			if _impact_flare != null:
				_impact_flare.global_position = _impact_flare_origin + delta_pos
		hero_disp_pos = _hero_impact_pos + delta_pos
		hero_env = _strike_envelope(_hero_elapsed)
		if _hero_elapsed >= STRIKE_DURATION:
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
		amb_env = _strike_envelope(_amb_elapsed)
		if _amb_elapsed >= STRIKE_DURATION:
			_amb_active = false
			amb_env = 0.0
			_amb_core_im.clear_surfaces()
			_amb_sheath_im.clear_surfaces()
	_amb_core_mat.set_shader_parameter("intensity", amb_env)
	_amb_sheath_mat.set_shader_parameter("intensity", amb_env)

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

	# Drive cloud flash OmniLight3D and ocean specular lightning glints.
	var target_lt_boost: float = maxf(hero_env * _hero_peak_ocean, amb_env * 1.45)
	_current_lt_boost = lerpf(_current_lt_boost, target_lt_boost, minf(1.0, dt * 26.0))
	if hero_env >= amb_env and hero_env > 0.01:
		_current_lt_pos = Vector3(hero_disp_pos.x, _ocean_y, hero_disp_pos.z)
	elif amb_env > 0.01:
		_current_lt_pos = Vector3(_amb_impact_pos.x, _ocean_y, _amb_impact_pos.z)

	if _flash_light != null and is_instance_valid(_flash_light):
		if hero_env >= amb_env and hero_env > 0.01:
			_flash_light.global_position = hero_disp_pos + Vector3(0.0, 68.0, 0.0)
			_flash_light.light_energy = hero_env * _hero_peak_light
		elif amb_env > 0.01:
			_flash_light.global_position = _amb_impact_pos + Vector3(0.0, 220.0, 0.0)
			_flash_light.light_energy = amb_env * 4.8
		elif _precharge_timer > 0.0 and _precharge_player != null and is_instance_valid(_precharge_player):
			_flash_light.global_position = _precharge_player.global_position + Vector3(0.0, 12.0, 0.0)
			_flash_light.light_energy = 0.75 * (0.4 + 0.6 * _rng.randf())
		else:
			_flash_light.light_energy = 0.0

	_push_ocean_uniforms()
