shader_type spatial;
#ifdef ENGINE_HAZE
render_mode unshaded;
#else
render_mode unshaded, fog_disabled;
#endif

// Photorealistic Rogue One / Maldives Laamu Atoll Bathymetric Lagoon Water Shader v2.
// Unified for NearGerstnerOcean (is_far_ocean = 0.0) and FarHorizonOcean (is_far_ocean = 1.0).
// Features:
//   - Vibrant Maldives aquamarine/turquoise inner archipelago lagoons -> emerald reef drop-offs ->
//     rich tropical cobalt-sapphire open ocean channels.
//   - Pixel-sharp animated rolling white surf shore-break waves hugging EVERY beach, sandbar,
//     Citadel 8-sided fortress podium, and elevated causeway pylon!
//   - Sunlit refracted underwater coral-sand caustics + submerged dark-jade coral reef patches.
//   - 3-layer crisp capillary wave micro-normals & sparkling tropical sun glitter.
//   - Seamless sunlit tropical sea-mist horizon fusion (ZERO dark navy wall!).
// ZERO hint_screen_texture. Strictly 7-bit ASCII.

uniform vec3 deep_col : source_color = vec3(0.014, 0.175, 0.380);
uniform vec3 mid_reef_col : source_color = vec3(0.025, 0.445, 0.595);
uniform vec3 shallow_col : source_color = vec3(0.065, 0.725, 0.720);
uniform vec3 sandbar_col : source_color = vec3(0.440, 0.910, 0.855);
uniform vec3 coral_patch_col : source_color = vec3(0.018, 0.255, 0.305);
uniform vec3 foam_col : source_color = vec3(0.965, 0.990, 1.0);
uniform vec3 haze_col : source_color = vec3(0.660, 0.880, 0.980);
uniform vec3 sky_zenith_col : source_color = vec3(0.055, 0.330, 0.800);
uniform vec3 sky_mid_col : source_color = vec3(0.240, 0.625, 0.940);
uniform vec3 sun_dir = vec3(-0.66, 0.40, -0.64);

uniform float is_far_ocean = 0.0;
uniform float world_size = 5600.0;
uniform float near_extent = 2400.0;
uniform vec2 near_center_xz = vec2(0.0, 0.0);
uniform float near_half_size = 2396.0;
uniform float u_wave_time = 0.0;
uniform float mobile_mode = 0.0;
uniform float water_y = -171.0;

// RGB8 Reef & Bathymetry Map:
//   R = normalized terrain height relative to water_y (rel_h = R * 24.0 - 12.0; 0.5 = shoreline)
//   G = shore & structure contact distance (0.0 at beaches/Citadel/causeways -> 1.0 at >= 180m)
//   B = wide Maldives atoll turquoise basin shelf (1.0 inside archipelago lagoon -> 0.0 open ocean)
uniform sampler2D scarif_reef_map_tex : filter_linear, repeat_disable;
uniform float has_reef_map = 0.0;
uniform sampler2D scarif_bathymetry_tex : filter_linear, repeat_disable;
uniform float has_bathymetry = 0.0;
uniform vec2 bathy_center_xz = vec2(0.0, -80.0);
uniform float bathy_size = 4200.0;
uniform vec2 citadel_xz = vec2(0.0, -340.0);

// Causeway segments [cx0, cz0, cx1, cz1] for crisp analytical pier whitewater foam
uniform vec4 causeway_segs[4];

// Dynamic ship wakes, laser-bolt ripples & crash tsunami rings from WaterLightningFX
uniform float has_wake = 0.0;
uniform float has_bolt_ripples = 0.0;
uniform float has_crash_ripples = 0.0;
uniform vec4 wake_points[48];
uniform vec4 wake_dirs[48];
uniform vec4 bolt_ripples[16];
uniform vec4 bolt_ripple_cols[16];
uniform vec4 crash_ripples[6];
uniform vec4 crash_ripple_meta[6];

varying vec3 v_world;
varying vec2 v_base_xz;
varying vec3 v_wave_n;
varying float v_crest;
varying float v_edge_taper;
varying float v_swell_atten;

float w_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float w_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(w_hash(i), w_hash(i + vec2(1.0, 0.0)), u.x),
		mix(w_hash(i + vec2(0.0, 1.0)), w_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float w_fbm2(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.62 * w_noise(p);
	p = r * p * 2.04 + vec2(7.31, -4.17);
	v += 0.38 * w_noise(p);
	return v;
}

float w_fbm3(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.52 * w_noise(p);
	p = r * p * 2.04 + vec2(7.31, -4.17);
	v += 0.31 * w_noise(p);
	p = r * p * 2.07 + vec2(-3.91, 5.63);
	v += 0.17 * w_noise(p);
	return v;
}

float sd_oct(vec2 p, float r) {
	const vec3 k = vec3(-0.9238795325, 0.3826834323, 0.4142135623);
	p = abs(p);
	p -= 2.0 * min(dot(vec2(k.x, k.y), p), 0.0) * vec2(k.x, k.y);
	p -= 2.0 * min(dot(vec2(-k.x, k.y), p), 0.0) * vec2(-k.x, k.y);
	p -= vec2(clamp(p.x, -k.z * r, k.z * r), r);
	return length(p) * sign(p.y);
}

float sd_seg(vec2 p, vec2 a, vec2 b) {
	vec2 pa = p - a;
	vec2 ba = b - a;
	float h = clamp(dot(pa, ba) / max(1.0, dot(ba, ba)), 0.0, 1.0);
	return length(pa - ba * h);
}

float eval_caustics(vec2 wp, float t) {
	vec2 p1 = wp * 0.155 + vec2(t * 0.25, -t * 0.20);
	vec2 p2 = mat2(vec2(0.766, 0.642), vec2(-0.642, 0.766)) * wp * 0.195 + vec2(-t * 0.22, t * 0.28);
	float c1 = abs(sin(p1.x + sin(p1.y * 1.15 + t * 0.65)) * cos(p1.y + cos(p1.x * 1.12 - t * 0.58)));
	float c2 = abs(sin(p2.x - cos(p2.y * 1.22 - t * 0.72)) * cos(p2.y + sin(p2.x * 1.08 + t * 0.52)));
	float ridge1 = pow(clamp(1.0 - c1 * 1.38, 0.0, 1.0), 3.0);
	float ridge2 = pow(clamp(1.0 - c2 * 1.38, 0.0, 1.0), 3.0);
	return clamp((ridge1 + ridge2) * 0.76, 0.0, 1.0);
}

vec3 eval_tropical_sky(vec3 dir, vec3 ld, float t) {
	float elev = clamp(dir.y, 0.0, 1.0);
	vec3 sky_c = mix(sky_mid_col, sky_zenith_col, pow(elev, 0.68));
	float hor_t = exp(-pow(elev / 0.20, 1.30));
	sky_c = mix(sky_c, haze_col, clamp(hor_t * 0.94, 0.0, 0.96));
	vec2 cproj = dir.xz / (elev + 0.22);
	float cn = w_fbm2(cproj * 0.36 + vec2(t * 0.008, -t * 0.005));
	float cmask = smoothstep(0.46, 0.80, cn) * smoothstep(0.03, 0.24, elev) * (1.0 - smoothstep(0.65, 0.98, elev));
	vec3 cloud_c = mix(vec3(0.78, 0.90, 0.97), vec3(1.0, 0.99, 0.95), clamp(0.45 + 0.55 * max(dot(dir, ld), 0.0), 0.0, 1.0));
	sky_c = mix(sky_c, cloud_c, cmask * 0.54);
	float sd = max(dot(dir, ld), 0.0);
	sky_c += vec3(1.0, 0.95, 0.82) * pow(sd, 9.0) * 0.26;
	return sky_c;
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
	if (is_far_ocean > 0.5) {
		v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_base_xz = v_world.xz;
		v_wave_n = vec3(0.0, 1.0, 0.0);
		v_crest = 0.0;
		v_edge_taper = 0.0;
		v_swell_atten = 0.0;
	} else {
		vec2 u = VERTEX.xz / max(near_extent, 100.0);
		vec2 warped = sign(u) * (0.17 * abs(u) + 0.83 * u * u) * near_extent;
		VERTEX.xz = warped;
		vec3 base_w = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		vec2 xz = base_w.xz;

		float swell_atten = 1.0;
		if (has_reef_map > 0.5) {
			vec2 buv_v = (xz - bathy_center_xz) / max(1.0, bathy_size) + vec2(0.5);
			float in_v = 1.0 - smoothstep(0.45, 0.495, max(abs(buv_v.x - 0.5), abs(buv_v.y - 0.5)));
			float b_r = texture(scarif_reef_map_tex, clamp(buv_v, vec2(0.002), vec2(0.998))).r;
			float v_depth = max(0.0, -(b_r * 24.0 - 12.0));
			swell_atten = mix(1.0, mix(0.14, 0.72, smoothstep(0.4, 7.5, v_depth)), in_v);
		}

		vec3 disp = vec3(0.0);
		vec3 dpdx = vec3(1.0, 0.0, 0.0);
		vec3 dpdz = vec3(0.0, 0.0, 1.0);
		float crest = 0.0;
		gerstner_accum(xz, vec2(0.860160, 0.510025), 0.042454, 0.82 * swell_atten, 1.15, 0.66, 0.20, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.521985, 0.852955), 0.071399, 0.50 * swell_atten, 1.48, 0.62, 1.70, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(0.240150, -0.970736), 0.130900, 0.30 * swell_atten, 1.90, 0.56, 3.30, u_wave_time, disp, dpdx, dpdz, crest);
		gerstner_accum(xz, vec2(-0.898431, -0.439115), 0.241661, 0.18 * swell_atten, 2.40, 0.50, 4.90, u_wave_time, disp, dpdx, dpdz, crest);

		float edge_dist = max(abs(VERTEX.x), abs(VERTEX.z));
		float edge_taper = 1.0 - smoothstep(near_extent * 0.77, near_extent * 0.992, edge_dist);
		VERTEX.x += disp.x * edge_taper;
		VERTEX.z += disp.z * edge_taper;
		VERTEX.y += disp.y * edge_taper;

		vec3 wn = normalize(cross(dpdz, dpdx));
		wn = normalize(mix(vec3(0.0, 1.0, 0.0), wn, edge_taper));

		v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		v_base_xz = base_w.xz;
		v_wave_n = wn;
		v_crest = crest * edge_taper;
		v_edge_taper = edge_taper;
		v_swell_atten = swell_atten;
	}
}

void fragment() {
	if (is_far_ocean > 0.5) {
		vec2 rel = abs(v_world.xz - near_center_xz);
		if (max(rel.x, rel.y) < near_half_size) {
			discard;
		}
	}

	vec2 wp = v_world.xz;
	vec2 bxz = v_base_xz;
	float cam_dist = length(CAMERA_POSITION_WORLD.xz - wp);
	float detail_atten = exp(-cam_dist * 0.00062);
	float close_atten = exp(-cam_dist * 0.0024);
	vec3 ld = normalize(sun_dir);
	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);

	// 1. Sample Bathymetry, Shore Distance & Wide Maldives Atoll Basin Shelf
	vec2 buv = (wp - bathy_center_xz) / max(1.0, bathy_size) + vec2(0.5);
	float in_map = 1.0 - smoothstep(0.44, 0.496, max(abs(buv.x - 0.5), abs(buv.y - 0.5)));
	float depth = 16.0;
	float shore_m = 180.0;
	float basin_k = 0.0;

	if (has_reef_map > 0.5 && in_map > 0.001) {
		vec3 rmap = texture(scarif_reef_map_tex, clamp(buv, vec2(0.002), vec2(0.998))).rgb;
		float rel_h = rmap.r * 24.0 - 12.0;
		depth = mix(16.0, max(0.0, -rel_h), in_map);
		shore_m = mix(180.0, rmap.g * 180.0, in_map);
		basin_k = rmap.b * in_map;
	} else if (has_bathymetry > 0.5 && in_map > 0.001) {
		float b_norm = texture(scarif_bathymetry_tex, clamp(buv, vec2(0.002), vec2(0.998))).r;
		float rel_h = b_norm * 18.0 - 9.0;
		depth = mix(16.0, max(0.0, -rel_h), in_map);
		shore_m = mix(180.0, depth * 12.0, in_map);
		basin_k = (1.0 - smoothstep(1.5, 9.5, depth)) * in_map;
	}

	// Exact analytical Citadel 8-sided fortress podium wall & spaced causeway pylon piers!
	float d_struct = 999.0;
	float d_cit_oct = sd_oct(wp - citadel_xz, 156.0);
	d_struct = min(d_struct, max(0.0, d_cit_oct));
	for (int ci = 0; ci < 4; ci++) {
		vec4 cs = causeway_segs[ci];
		vec2 ab = cs.zw - cs.xy;
		float ab_l = length(ab);
		if (ab_l > 10.0) {
			float proj = clamp(dot(wp - cs.xy, ab) / max(1.0, ab_l * ab_l), 0.0, 1.0);
			float along_m = proj * ab_l;
			// Spaced concrete pylon piers every 48m along each causeway (no continuous seawall bands!)
			float pier_m = floor(along_m / 48.0 + 0.5) * 48.0;
			vec2 pier_pt = cs.xy + (ab / ab_l) * clamp(pier_m, 12.0, ab_l - 12.0);
			float d_pier = length(wp - pier_pt) - 5.5;
			d_struct = min(d_struct, max(0.0, d_pier));
		}
	}
	if (d_cit_oct < 65.0) {
		depth = min(depth, max(0.0, d_cit_oct * 0.085));
		basin_k = max(basin_k, 1.0 - smoothstep(0.0, 95.0, max(0.0, d_cit_oct)));
	}

	// 2. 3-Layer Crisp Tropical Wave & Capillary Normals (kills waxy blur close-up!)
	vec3 wave_n = vec3(0.0, 1.0, 0.0);
	float px_crest = 0.0;
	float foam_tex = 0.5;
	float foam_fine = 0.5;

	if (is_far_ocean > 0.5) {
		float far_att = exp(-cam_dist * 0.00046);
		float s1 = sin(wp.x * 0.018 + wp.y * 0.011 + u_wave_time * 0.85);
		float s2 = cos(-wp.x * 0.013 + wp.y * 0.021 + u_wave_time * 1.05);
		float fn1 = w_noise(wp * 0.009 + vec2(u_wave_time * 0.08, -u_wave_time * 0.06)) - 0.5;
		wave_n = normalize(vec3((s1 * 0.048 + fn1 * 0.085) * far_att, 1.0, (s2 * 0.048 - fn1 * 0.075) * far_att));
		foam_tex = w_noise(wp * 0.024 + vec2(u_wave_time * 0.16, -u_wave_time * 0.12));
	} else {
		vec3 p_disp = vec3(0.0);
		vec3 p_dpdx = vec3(1.0, 0.0, 0.0);
		vec3 p_dpdz = vec3(0.0, 0.0, 1.0);
		float p_crest = 0.0;
		float sa = v_swell_atten;
		gerstner_accum(bxz, vec2(0.860160, 0.510025), 0.042454, 0.82 * sa, 1.15, 0.66, 0.20, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.521985, 0.852955), 0.071399, 0.50 * sa, 1.48, 0.62, 1.70, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(0.240150, -0.970736), 0.130900, 0.30 * sa, 1.90, 0.56, 3.30, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		gerstner_accum(bxz, vec2(-0.898431, -0.439115), 0.241661, 0.18 * sa, 2.40, 0.50, 4.90, u_wave_time, p_disp, p_dpdx, p_dpdz, p_crest);
		vec3 near_n = normalize(cross(p_dpdz, p_dpdx));
		vec3 px_wave_n = normalize(mix(vec3(0.0, 1.0, 0.0), near_n, v_edge_taper));
		px_crest = p_crest * v_edge_taper;

		vec3 micro_n = vec3(0.0);
		if (detail_atten > 0.025) {
			vec2 rp1 = wp * 0.125 + vec2(u_wave_time * 0.65, -u_wave_time * 0.45);
			vec2 rp2 = mat2(vec2(0.79, 0.61), vec2(-0.61, 0.79)) * wp * 0.31 + vec2(-u_wave_time * 0.98, u_wave_time * 0.76);
			float e1 = mix(0.10, 0.34, 1.0 - detail_atten);
			float e2 = mix(0.14, 0.44, 1.0 - detail_atten);
			float rn0 = (mobile_mode > 0.5 ? w_noise(rp1) : w_fbm2(rp1)) * 0.52 + w_noise(rp2) * 0.48;
			float rnx = (mobile_mode > 0.5 ? w_noise(rp1 + vec2(e1, 0.0)) : w_fbm2(rp1 + vec2(e1, 0.0))) * 0.52 + w_noise(rp2 + vec2(e2, 0.0)) * 0.48;
			float rnz = (mobile_mode > 0.5 ? w_noise(rp1 + vec2(0.0, e1)) : w_fbm2(rp1 + vec2(0.0, e1))) * 0.52 + w_noise(rp2 + vec2(0.0, e2)) * 0.48;
			float rstr = 1.05 * detail_atten * (0.50 + 0.50 * detail_atten);
			micro_n = vec3((rn0 - rnx) * rstr, 0.0, (rn0 - rnz) * rstr);

			// 3rd razor-sharp close-up wind capillary ripple layer for crisp sparkling beach-skim water!
			if (mobile_mode < 0.5 && close_atten > 0.04) {
				vec2 rp3 = mat2(vec2(0.45, -0.89), vec2(0.89, 0.45)) * wp * 0.78 + vec2(u_wave_time * 1.35, u_wave_time * 0.88);
				float c0 = w_noise(rp3);
				float cx = w_noise(rp3 + vec2(0.12, 0.0));
				float cz = w_noise(rp3 + vec2(0.0, 0.12));
				micro_n += vec3((c0 - cx) * 0.62, 0.0, (c0 - cz) * 0.62) * close_atten;
			}
		}
		foam_tex = mobile_mode > 0.5 ? w_fbm2(wp * 0.075 + vec2(u_wave_time * 0.28, -u_wave_time * 0.22)) : w_fbm3(wp * 0.075 + vec2(u_wave_time * 0.28, -u_wave_time * 0.22));
		foam_fine = w_noise(wp * 0.42 + vec2(-u_wave_time * 0.48, u_wave_time * 0.39));
		wave_n = normalize(px_wave_n + micro_n);
	}

	// 3. Dynamic Ship Wakes & Laser/Crash Water Ripples
	float dyn_foam = 0.0;
	vec2 dyn_n_off = vec2(0.0);
	vec3 bolt_glint = vec3(0.0);
	if (is_far_ocean < 0.5 && has_wake > 0.5) {
		float wn_t = w_fbm2(wp * 0.16 + vec2(-u_wave_time * 0.6, u_wave_time * 0.45));
		for (int i = 0; i < 48; i++) {
			vec4 wk = wake_points[i];
			if (wk.w <= 0.01) { continue; }
			vec2 dv = wp - wk.xz;
			float d2 = dot(dv, dv);
			if (d2 > 2200.0) { continue; }
			float d = sqrt(d2);
			float age = clamp(1.0 - wk.w, 0.0, 1.0);
			float froth = smoothstep(0.24, 0.80, wn_t * 0.64 + foam_fine * 0.36);
			float core_r = mix(3.4, 9.5, age);
			float ring_r = mix(3.8, 18.5, age);
			float ring_w = mix(1.4, 3.8, age);
			float core_f = exp(-(d * d) / (core_r * core_r)) * wk.w * (0.35 + froth * 0.88);
			float rd = (d - ring_r) / ring_w;
			float ring_f = exp(-(rd * rd)) * wk.w * (0.26 + froth * 0.92);
			dyn_foam = max(dyn_foam, clamp(core_f * 1.05 + ring_f * 0.86, 0.0, 1.0));
			dyn_n_off += (dv / max(d, 0.001)) * (-rd * ring_f * 0.25);
		}
	}
	if (is_far_ocean < 0.5 && has_bolt_ripples > 0.5) {
		for (int bi = 0; bi < 16; bi++) {
			vec4 br = bolt_ripples[bi];
			if (br.w <= 0.001 || br.w >= 0.999) { continue; }
			vec2 dv = wp - br.xz;
			float d2 = dot(dv, dv);
			if (d2 > 2600.0) { continue; }
			float d = sqrt(d2);
			float age = br.w;
			vec4 bc = bolt_ripple_cols[bi];
			float fade_a = (1.0 - smoothstep(0.45, 1.0, age)) * bc.a;
			float r1 = age * 38.0;
			float d1 = (d - r1) / mix(1.4, 3.4, age);
			float g1 = exp(-(d1 * d1));
			dyn_n_off += (dv / max(d, 0.001)) * (-d1 * g1 * 0.48 * fade_a);
			float sf = exp(-(d * d) / (mix(2.4, 7.8, age) * mix(2.4, 7.8, age))) * (1.0 - smoothstep(0.08, 0.62, age)) * (0.5 + 0.5 * foam_fine);
			dyn_foam = max(dyn_foam, clamp(sf + g1 * 0.45 * fade_a * foam_tex, 0.0, 0.92));
			bolt_glint += bc.rgb * sf * exp(-age * 10.5) * 0.85;
		}
	}
	if (is_far_ocean < 0.5 && has_crash_ripples > 0.5) {
		for (int ci = 0; ci < 6; ci++) {
			vec4 cr = crash_ripples[ci];
			vec4 cm = crash_ripple_meta[ci];
			if (cm.w < 0.5 || cr.w <= 0.001 || cr.w >= 0.999) { continue; }
			vec2 dv = wp - cr.xz;
			float d2 = dot(dv, dv);
			if (d2 > 11000.0) { continue; }
			float d = sqrt(d2);
			float cage = cr.w;
			float cfade = 1.0 - smoothstep(0.55, 1.0, cage);
			float tr1 = pow(cage, 0.78) * 92.0 * clamp(cm.x, 0.85, 1.48);
			float td1 = (d - tr1) / mix(2.4, 6.2, cage);
			float tg1 = exp(-(td1 * td1));
			dyn_n_off += (dv / max(d, 0.001)) * (-td1 * tg1 * 0.60 * cfade);
			float slick_r = mix(7.0, 22.0, pow(cage, 0.48));
			float slick = exp(-(d * d) / (slick_r * slick_r)) * (1.0 - smoothstep(0.60, 1.0, cage)) * (0.48 + 0.62 * foam_tex);
			dyn_foam = max(dyn_foam, clamp(slick + tg1 * 0.55 * cfade * foam_tex, 0.0, 0.95));
		}
	}
	wave_n = normalize(wave_n + vec3(dyn_n_off.x, 0.0, dyn_n_off.y));

	// 4. Photorealistic Maldives / Laamu Atoll Bathymetric Water Absorption!
	//    Entire inner archipelago basin glows luminous tropical turquoise/emerald-jade with
	//    organic submerged coral-head patches, dropping cleanly to deep cobalt outside the atoll!
	float reef_warp = w_fbm2(wp * 0.0038 + vec2(3.7, -2.9));
	float reef_detail = w_fbm2(wp * 0.017 + vec2(reef_warp * 1.4, -reef_warp * 1.1));
	float eff_depth = max(0.0, depth + (reef_warp - 0.5) * 1.85 * (0.35 + 0.65 * basin_k) + (reef_detail - 0.5) * 0.65 * basin_k);

	float open_var = w_fbm2(wp * 0.00075 + vec2(1.4, -2.2));
	vec3 water_col = mix(deep_col * 0.88, deep_col * 1.16, open_var);

	// Wide Maldives atoll shelf: rich contrast between vibrant emerald-turquoise coral reefs & deeper sapphire channels!
	float atoll_t = clamp(max(1.0 - smoothstep(3.8, 11.8, eff_depth), basin_k * (0.48 + 0.42 * reef_warp)), 0.0, 1.0) * in_map;
	water_col = mix(water_col, mid_reef_col, smoothstep(0.08, 0.80, atoll_t));

	// Luminous vibrant Caribbean/Maldives shallow turquoise reef lagoon around every island & sandbar!
	float shoal_boost = basin_k * smoothstep(0.42, 0.86, reef_warp) * 0.46;
	float turq_t = clamp(max(1.0 - smoothstep(0.85, 6.4, eff_depth), shoal_boost), 0.0, 1.0) * in_map;
	water_col = mix(water_col, shallow_col, clamp(turq_t * 0.94, 0.0, 0.96));

	// Organic dark-jade submerged coral heads & seagrass reef patches breaking up shallow flats
	float coral_n = w_fbm3(wp * 0.0115 + vec2(reef_warp * 1.7, -reef_warp * 1.3));
	float coral_band = smoothstep(0.55, 2.2, eff_depth) * (1.0 - smoothstep(5.2, 9.8, eff_depth)) * in_map;
	float coral_mask = smoothstep(0.52, 0.76, coral_n) * coral_band;
	water_col = mix(water_col, coral_patch_col, coral_mask * 0.62);

	// Crystalline ankle-deep translucent pale-aqua coral-sand wash (0.0..2.2m around every beach & spit!)
	float wash_t = (1.0 - smoothstep(0.0, 2.20, eff_depth)) * in_map;
	water_col = mix(water_col, sandbar_col, wash_t * 0.84);

	// Animated sunlit underwater refracted caustic network across shallow coral sandbars & reef flats!
	if (is_far_ocean < 0.5 && detail_atten > 0.035 && (wash_t > 0.01 || turq_t > 0.12)) {
		float caust = eval_caustics(wp + wave_n.xz * 2.2, u_wave_time);
		float caust_env = (wash_t * 0.92 + turq_t * 0.42 * (1.0 - coral_mask * 0.7)) * detail_atten;
		water_col += vec3(0.36, 0.62, 0.54) * caust * caust_env * 0.60;
	}

	// Subsurface emerald-turquoise backlit scatter through wave crests
	float sss_v = pow(clamp(dot(view_w, -ld + wave_n * 0.55), 0.0, 1.0), 2.6);
	float sss_k = clamp(px_crest * 0.72 + turq_t * 0.34, 0.0, 1.0);
	water_col += vec3(0.05, 0.42, 0.44) * sss_v * sss_k * 0.46;

	// 5. ORGANIC ANIMATED ROLLING WHITE SURF SHORE-BREAK FOAM WAVES!
	//    Natural broken lacy foam crests hugging beaches, sandbars, Citadel Podium & spaced piers!
	float surf_foam = 0.0;
	if (in_map > 0.005) {
		float lacy = smoothstep(0.28, 0.78, foam_tex * 0.56 + foam_fine * 0.44);
		float wave_breakup = smoothstep(0.24, 0.74, w_fbm2(wp * 0.038 + vec2(-u_wave_time * 0.12, u_wave_time * 0.09)));
		float beach_d = max(0.0, depth * 7.2 + (foam_tex - 0.5) * 3.8 + (reef_detail - 0.5) * 2.6);
		float s_coord = min(beach_d, max(0.0, d_struct + (foam_tex - 0.5) * 2.8));

		if (s_coord < 28.0) {
			// A. Crisp frothy shoreline swash ribbon directly kissing wet beach sand & Citadel/pier bases
			float swash_osc = sin(u_wave_time * 1.55 + reef_warp * 8.0) * 0.85;
			float swash = (1.0 - smoothstep(0.25, 3.2 + swash_osc, s_coord)) * (0.55 + 0.45 * lacy);

			// B. Organic broken curling white surf wave crests marching shoreward (NO continuous synthetic stripes!)
			float surf_zone = smoothstep(1.4, 4.6, s_coord) * (1.0 - smoothstep(9.5, 22.0, s_coord));
			float ph1 = s_coord * 0.68 + u_wave_time * 1.95 + (reef_warp - 0.5) * 6.5;
			float ph2 = s_coord * 0.48 + u_wave_time * 1.48 - (reef_detail - 0.5) * 5.2 + 2.1;
			float brk1 = pow(max(0.0, sin(ph1)), 5.5) * (0.18 + 0.82 * lacy) * (0.35 + 0.65 * wave_breakup);
			float brk2 = pow(max(0.0, sin(ph2)), 6.0) * (0.15 + 0.85 * lacy) * (0.30 + 0.70 * (1.0 - wave_breakup)) * 0.64;

			// C. Soft lacy sea-foam bubble apron trailing behind breaking crests
			float apron = (1.0 - smoothstep(0.4, 9.0, s_coord)) * smoothstep(0.46, 0.84, foam_tex * 0.64 + foam_fine * 0.36) * 0.46;

			surf_foam = clamp((swash * 1.05 + (brk1 + brk2) * surf_zone * 0.96 + apron) * in_map, 0.0, 1.0);
		}
	}

	float crest_foam = smoothstep(0.48, 0.86, px_crest * 0.64 + foam_tex * 0.36) * 0.22 * v_edge_taper;
	float total_foam = clamp(max(max(surf_foam, crest_foam), dyn_foam), 0.0, 1.0);

	// 6. Physical Fresnel Tropical Sky Reflection & Crisp Sparkling Sun Glitter!
	float ndv = clamp(dot(wave_n, view_w), 0.0, 1.0);
	float fres = 0.025 + 0.975 * pow(1.0 - ndv, 4.3);
	vec3 refl_d = reflect(-view_w, wave_n);
	refl_d.y = abs(refl_d.y);
	vec3 sky_refl = eval_tropical_sky(refl_d, ld, u_wave_time);

	float slope_lit = 0.80 + 0.26 * clamp(dot(wave_n, ld), 0.0, 1.0);
	vec3 base = water_col * slope_lit;

	vec3 foam_lit = foam_col * (0.92 + 0.12 * clamp(dot(wave_n, ld), 0.0, 1.0));
	base = mix(base, foam_lit, clamp(total_foam * 0.94, 0.0, 0.97));

	float refl_w = clamp(fres * mix(0.62, 0.38, wash_t) * (1.0 - total_foam * 0.86), 0.0, 0.78);
	base = mix(base, sky_refl, refl_w);

	// Crisp tropical sun diamond sparkle (tightened exponent kills waxy glare!)
	vec3 half_v = normalize(ld + view_w);
	float ndh = max(dot(wave_n, half_v), 0.0);
	float glitter_sharp = pow(ndh, mix(180.0, 560.0, detail_atten)) * mix(1.6, 5.8, detail_atten);
	float glitter_mid = pow(ndh, 110.0) * 0.52;
	float glitter_broad = pow(ndh, 28.0) * 0.14;
	vec3 sun_tint = vec3(1.0, 0.96, 0.85);
	base += sun_tint * (glitter_sharp + glitter_mid + glitter_broad) * (1.0 - total_foam * 0.82) + bolt_glint;

	// 7. SEAMLESS TROPICAL SEA-MIST HORIZON FUSION (ZERO hard dark-navy horizon cut!)
	float dist_mist = 1.0 - exp(-max(cam_dist - 820.0, 0.0) * 0.00027);
	float horiz_ramp = smoothstep(1450.0, 7600.0, cam_dist);
	float mist_k = clamp(max(dist_mist * 0.84, horiz_ramp * 0.985), 0.0, 0.988);
	float sun_mie = pow(max(dot(-view_w, ld), 0.0), 4.0) * 0.14 * mist_k;
	vec3 mist_target = haze_col + vec3(1.0, 0.96, 0.86) * sun_mie;
#ifdef ENGINE_HAZE
	vec3 ocean_out = base;
#else
	vec3 ocean_out = mix(base, mist_target, mist_k);
#endif

	// High-altitude cloud-deck dissolve (exact parity with WaterLightningFX during orbital dive!)
	float alt_cloud_k = smoothstep(460.0, 880.0, CAMERA_POSITION_WORLD.y);
	if (alt_cloud_k > 0.005) {
		float far_diss = smoothstep(1400.0, 4800.0, cam_dist);
		float edge_rim = smoothstep(3200.0, 5600.0, cam_dist);
		float veil_k = clamp(
			max(
				max(alt_cloud_k * (0.28 + 0.72 * far_diss), edge_rim * smoothstep(460.0, 620.0, CAMERA_POSITION_WORLD.y) * 0.96),
				smoothstep(785.0, 950.0, CAMERA_POSITION_WORLD.y) * 0.97
			),
			0.0,
			0.985
		);
		vec3 deck_c = mix(haze_col * 1.02, vec3(0.88, 0.94, 0.98), 0.52);
		ocean_out = mix(ocean_out, deck_c, veil_k);
	}

	ALBEDO = ocean_out;
}
