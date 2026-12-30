shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Photorealistic Rogue One / Maldives Coral-Sand Beach & Tropical Jungle Floor Shader v2.
// Rich darkened wet-sand tidal swash (glossy low roughness) -> wind-rippled sunlit ivory-gold
// coral-sand dunes -> organic patchy beach-grass & mossy dark tropical jungle loam interior!
// ZERO hint_screen_texture. Strictly 7-bit ASCII.

uniform float water_y = -171.0;
uniform vec3 sun_dir = vec3(-0.66, 0.40, -0.64);
uniform vec3 horizon_col : source_color = vec3(0.66, 0.88, 0.98);
uniform vec2 citadel_xz = vec2(0.0, -340.0);
uniform vec4 pad_zones[4];
uniform float u_time = 0.0;
uniform sampler2D dry_sand_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D dry_sand_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wet_sand_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wet_sand_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wet_sand_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float has_scan_sand = 0.0;

vec2 s_unpack_nrm(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.04, 1.0 - clamp(dot(xy, xy), 0.0, 0.96)));
	return xy / max(0.38, z);
}

varying vec3 v_world;
varying vec3 v_normal_w;

float s_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float s_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(s_hash(i), s_hash(i + vec2(1.0, 0.0)), u.x),
		mix(s_hash(i + vec2(0.0, 1.0)), s_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float s_fbm3(vec2 p) {
	mat2 r = mat2(vec2(0.824, 0.567), vec2(-0.567, 0.824));
	float v = 0.54 * s_noise(p);
	p = r * p * 2.05 + vec2(5.13, -3.77);
	v += 0.30 * s_noise(p);
	p = r * p * 2.08 + vec2(-4.21, 6.49);
	v += 0.16 * s_noise(p);
	return v;
}

float eval_sand_micro_height(vec2 wp, float jungle_w, float wet_w) {
	float warp = s_noise(wp * 0.062);
	float ripple = sin(wp.x * 1.65 + wp.y * 0.94 + warp * 5.6) * 0.5 + 0.5;
	float grain = s_noise(wp * 2.15);
	float beach_h = (ripple * 0.62 + grain * 0.38) * (1.0 - wet_w * 0.58);
	float loam_h = s_noise(wp * 0.38) * 0.62 + s_noise(wp * 1.35) * 0.38;
	return mix(beach_h, loam_h, jungle_w);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_normal_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 wp = v_world.xz;
	float h = v_world.y - water_y;
	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float detail_atten = exp(-cam_dist * 0.0010);

	float n_mac = s_fbm3(wp * 0.011 + vec2(2.3, -4.1));
	float n_mid = s_fbm3(wp * 0.055 + vec2(-1.7, 3.4));
	float n_patch = s_fbm3(wp * 0.22 + vec2(6.1, -3.5));
	float n_fine = s_noise(wp * 0.52 + vec2(4.2, -2.8));
	float n_grit = s_noise(wp * 2.45);

	// Keep Citadel podium apron & 4 Cargo Landing Pad footprints natural dry coral sand
	float clear_sand = 0.0;
	float d_cit = length(wp - citadel_xz);
	clear_sand = max(clear_sand, 1.0 - smoothstep(160.0, 228.0, d_cit));
	for (int i = 0; i < 4; i++) {
		vec4 pz = pad_zones[i];
		if (pz.z > 1.0) {
			vec2 dp = abs(wp - pz.xy) - pz.zw;
			float box_d = max(dp.x, dp.y);
			clear_sand = max(clear_sand, 1.0 - smoothstep(4.0, 28.0, box_d));
		}
	}

	// 1. Crisp Darkened Wet Tidal Swash Band (h = 0..2.1m) -> Sunlit Ivory-Gold Dry Beach -> Jungle Loam
	float tide_wave = sin(u_time * 1.45 + n_mac * 7.5) * 0.16;
	float wet_h = h + (n_mid - 0.5) * 0.48 - tide_wave;
	float wet_band = 1.0 - smoothstep(0.08, 2.05, wet_h);
	float wet_rim = exp(-pow((wet_h - 1.55) / 0.42, 2.0)) * 0.35;
	float swash_gloss = (1.0 - smoothstep(-0.15, 1.15, wet_h)) * smoothstep(-1.4, -0.05, h);

	// High-frequency organic vegetation transition (patchy coastal tufts, NEVER smooth gradient smear!)
	float j_edge = h + (n_mac - 0.5) * 1.75 + (n_mid - 0.5) * 0.95 + (n_patch - 0.5) * 0.85;
	float fringe_w = smoothstep(2.95, 4.05, j_edge) * (1.0 - clear_sand);
	float jungle_w = smoothstep(3.85, 4.95, j_edge) * (1.0 - clear_sand);

	// 2. Photorealistic Maldives Color Palette
	vec3 sub_sand = vec3(0.42, 0.66, 0.60);
	vec3 wet_sand_lo = vec3(0.32, 0.28, 0.21);
	vec3 wet_sand_hi = vec3(0.56, 0.51, 0.41);
	vec3 dry_sand_ivory = vec3(0.89, 0.85, 0.74);
	vec3 dry_sand_gold = vec3(0.79, 0.73, 0.60);
	vec3 dry_sand_shell = vec3(0.95, 0.92, 0.84);

	float warp_r = s_noise(wp * 0.062);
	float wind_rip = sin(wp.x * 1.65 + wp.y * 0.94 + warp_r * 5.6) * 0.5 + 0.5;
	vec3 dry_sand = mix(dry_sand_gold, dry_sand_ivory, clamp(0.40 + n_mac * 0.44 + wind_rip * 0.22 * detail_atten, 0.0, 1.0));
	dry_sand = mix(dry_sand, dry_sand_shell, smoothstep(0.68, 0.94, n_grit) * 0.30 * detail_atten);
	dry_sand *= (0.92 + 0.14 * (n_fine - 0.5));

	vec3 wet_sand = mix(wet_sand_lo, wet_sand_hi, smoothstep(0.0, 1.85, max(0.0, wet_h)));
	wet_sand *= (0.88 + 0.18 * n_fine - wet_rim * 0.25);
	vec3 beach_col = mix(dry_sand, wet_sand, clamp(wet_band * 0.95, 0.0, 0.96));
	beach_col = mix(sub_sand, beach_col, smoothstep(-1.8, 0.12, h));

	// Patchy coastal sea-oat/beach-grass tufts woven organically into drifting white coral sand
	vec3 grass_dry = vec3(0.26, 0.30, 0.14);
	vec3 grass_lush = vec3(0.11, 0.21, 0.065);
	vec3 fringe_col = mix(grass_dry, grass_lush, clamp(n_patch * 0.80 + 0.20 * n_mid, 0.0, 1.0));
	float tuft_mask = smoothstep(0.32, 0.68, n_patch + (n_fine - 0.5) * 0.35);
	float eff_fringe = clamp(fringe_w * (0.35 + 0.65 * tuft_mask), 0.0, 1.0);

	// Rich dark humid tropical jungle loam, fallen brown palm-frond litter & dappled shade
	vec3 loam_dark = vec3(0.055, 0.095, 0.038);
	vec3 moss_mid = vec3(0.095, 0.165, 0.055);
	vec3 litter_warm = vec3(0.175, 0.145, 0.075);
	vec3 jungle_col = mix(loam_dark, moss_mid, clamp(n_mac * 0.68 + n_patch * 0.32, 0.0, 1.0));
	jungle_col = mix(jungle_col, litter_warm, smoothstep(0.52, 0.84, n_mid) * 0.42);

	float canopy_dapple = s_fbm3(wp * 0.092 + vec2(1.9, -3.2));
	jungle_col *= mix(0.52, 1.15, smoothstep(0.32, 0.74, canopy_dapple));

	vec3 col = mix(beach_col, fringe_col, eff_fringe);
	col = mix(col, jungle_col, jungle_w);

	// 3. PBR Roughness, Glossy Wet Swash & Quartz Sand Sparkle
	float rough_dry = mix(0.80, 0.90, n_fine);
	float rough_wet = mix(0.12, 0.32, smoothstep(0.0, 1.85, max(0.0, wet_h)));
	float rough_jungle = mix(0.86, 0.96, n_fine);
	float rgh = mix(rough_dry, rough_wet, clamp(wet_band * 0.95, 0.0, 0.96));
	rgh = mix(rgh, rough_jungle, max(eff_fringe * 0.65, jungle_w));
	rgh = mix(rgh, 0.09, swash_gloss * 0.80);

	// Optional CC0 photogrammetry sand scan high-pass & micro-normals (Paket F)
	vec2 scan_n_xz = vec2(0.0);
	float scan_n_w = 0.0;
	if (has_scan_sand > 0.5 && cam_dist < 1400.0) {
		float near_s = 1.0 - smoothstep(55.0, 180.0, cam_dist);
		float mid_s = 1.0 - smoothstep(500.0, 1400.0, cam_dist);
		float beach_m = 1.0 - clamp(jungle_w * 0.88 + eff_fringe * 0.45, 0.0, 0.92);
		vec3 dry_s = texture(dry_sand_alb_tex, wp * 0.067).rgb;
		float dry_l = dot(dry_s, vec3(0.2126, 0.7152, 0.0722));
		float dry_r = clamp(dry_l / 0.185, 0.64, 1.38);
		col *= mix(1.0, dry_r, mid_s * beach_m * 0.62);
		if (near_s > 0.01) {
			vec3 ws_alb = texture(wet_sand_alb_tex, wp * 0.50).rgb;
			float ws_l = dot(ws_alb, vec3(0.2126, 0.7152, 0.0722));
			float ws_r = clamp(ws_l / 0.125, 0.64, 1.38);
			col *= mix(1.0, ws_r, near_s * beach_m * 0.58);
			vec3 ws_pbr = texture(wet_sand_rgh_tex, wp * 0.50).rgb;
			rgh = mix(rgh, clamp(ws_pbr.r, 0.25, 0.94), near_s * (1.0 - wet_band) * beach_m * 0.55);
			vec2 sn_dry = s_unpack_nrm(texture(dry_sand_nrm_tex, wp * 0.067).rg);
			vec2 sn_wet = s_unpack_nrm(texture(wet_sand_nrm_tex, wp * 0.50).rg);
			scan_n_xz = mix(sn_dry * 0.55 + sn_wet * 0.75, sn_wet * 0.50, wet_band);
			scan_n_w = near_s * beach_m * 0.72;
		} else {
			scan_n_xz = s_unpack_nrm(texture(dry_sand_nrm_tex, wp * 0.067).rg) * 0.55;
			scan_n_w = mid_s * beach_m * 0.45;
		}
	}

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 hv = normalize(ld + view_w);
	float sparkle = smoothstep(0.84, 0.98, n_grit) * pow(max(dot(v_normal_w, hv), 0.0), 20.0) * (1.0 - wet_band) * (1.0 - eff_fringe) * detail_atten;
	col += vec3(0.26, 0.24, 0.19) * sparkle;

	// 4. Micro-Normal Perturbation for Wind-Rippled Sand & Forest Humus
	if (detail_atten > 0.04 || scan_n_w > 0.01) {
		float eps = 0.26;
		float h0 = eval_sand_micro_height(wp, jungle_w, wet_band);
		float hx = eval_sand_micro_height(wp + vec2(eps, 0.0), jungle_w, wet_band);
		float hz = eval_sand_micro_height(wp + vec2(0.0, eps), jungle_w, wet_band);
		float n_str = mix(0.36, 0.48, jungle_w) * detail_atten * (1.0 - scan_n_w * 0.55);
		vec3 nw = normalize(v_normal_w + vec3((h0 - hx) * n_str + scan_n_xz.x * scan_n_w, 0.0, (h0 - hz) * n_str + scan_n_xz.y * scan_n_w));
		NORMAL = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz);
	}

	// 5. Gentle Tropical Atmospheric Perspective Mist matching Lagoon Horizon
	float atmo_k = clamp((1.0 - exp(-max(cam_dist - 880.0, 0.0) * 0.00024)) * 0.64, 0.0, 0.68);
#ifndef ENGINE_HAZE
	col = mix(col, horizon_col * 0.96, atmo_k);
#endif

	ALBEDO = col;
	ROUGHNESS = clamp(rgh, 0.08, 0.98);
	METALLIC = 0.0;
	SPECULAR = mix(0.44, 0.78, clamp(wet_band + swash_gloss * 0.55, 0.0, 1.0)) * (1.0 - jungle_w * 0.48);
}
