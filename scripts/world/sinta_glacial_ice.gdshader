shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

// Sinta Glacier Colony AAA True Translucent Glowing Glass-Ice Shader (v6 - Final Cinema Reference)
// 5-Step Golden-Angle Refracted Optical Depth + Physical Beer-Lambert Absorption + Luminous Inner-Core Glow
// Strictly 7-bit ASCII. Zero screen-space buffer reads; 100% Forward+ & Mobile Vulkan compatible.

uniform sampler2D ice_normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D ice_depth_tex : filter_linear_mipmap_anisotropic, repeat_enable;

// Episode IX Sinta Glacier translucent emerald-aquamarine glass-ice palette (deep sea-teal shadows -> blazing seafoam peaks!)
uniform vec3 deep_ice_col : source_color = vec3(0.002, 0.030, 0.045);
uniform vec3 mid_ice_col : source_color = vec3(0.008, 0.175, 0.215);
uniform vec3 shallow_ice_col : source_color = vec3(0.038, 0.520, 0.535);
uniform vec3 sss_glow_col : source_color = vec3(0.070, 0.880, 0.820);
uniform vec3 sss_peak_col : source_color = vec3(0.720, 1.000, 0.955);
uniform vec3 frost_col : source_color = vec3(0.320, 0.700, 0.740);
uniform vec3 nebula_mist_col : source_color = vec3(0.012, 0.120, 0.160);
uniform vec3 cavern_bounce_col : source_color = vec3(0.048, 0.580, 0.650);

uniform vec3 backlight_dir = vec3(-0.68, 0.34, -0.65);
uniform vec3 sun_dir = vec3(-0.62, 0.38, -0.68);
uniform float sss_strength = 1.46;
uniform float parallax_strength = 1.45;
uniform float normal_strength = 1.48;
uniform float mist_start = 6800.0;
uniform float mist_end = 26000.0;
uniform float mist_max = 0.13;

uniform float portal_front_z = -1950.0;
uniform float portal_rear_z = -9250.0;
uniform float cavern_center_y = 56.0;
uniform float is_shard_mode = 0.0;
uniform vec3 hero_ship_pos = vec3(0.0, 56.0, 5400.0);

varying vec3 v_world_pos;
varying vec3 v_world_nrm;
varying vec4 v_vcol;

vec3 triplanar_weights_exp(vec3 n, float p) {
	vec3 w = pow(abs(n), vec3(p));
	return w / max(w.x + w.y + w.z, 0.0001);
}

vec3 sample_triplanar_rgb(sampler2D tex, vec3 wp, vec3 w, float scale) {
	vec3 cx = texture(tex, wp.zy * scale).rgb;
	vec3 cy = texture(tex, wp.xz * scale).rgb;
	vec3 cz = texture(tex, wp.xy * scale).rgb;
	return cx * w.x + cy * w.y + cz * w.z;
}

vec3 sample_triplanar_world_normal(sampler2D tex, vec3 wp, vec3 wn, vec3 w, float scale, float str) {
	vec3 tx = texture(tex, wp.zy * scale).xyz * 2.0 - 1.0;
	vec3 ty = texture(tex, wp.xz * scale).xyz * 2.0 - 1.0;
	vec3 tz = texture(tex, wp.xy * scale).xyz * 2.0 - 1.0;

	tx.xy *= str;
	ty.xy *= str;
	tz.xy *= str;

	vec3 nx = vec3(wn.x, tx.y + wn.y, tx.x + wn.z);
	vec3 ny = vec3(ty.x + wn.x, wn.y, ty.y + wn.z);
	vec3 nz = vec3(tz.x + wn.x, tz.y + wn.y, wn.z);
	return normalize(nx * w.x + ny * w.y + nz * w.z);
}

// Distinct 3D rotations break any texture repetition across the 5 refracted optical depth strata!
vec3 rot_p1(vec3 p) {
	return vec3(p.x * 0.76 - p.z * 0.65, p.y * 0.88 + p.x * 0.47, p.x * 0.65 + p.z * 0.76);
}
vec3 rot_p2(vec3 p) {
	return vec3(p.x * 0.44 + p.y * 0.90, p.z * 0.82 - p.x * 0.57, -p.y * 0.44 + p.z * 0.57);
}
vec3 rot_p3(vec3 p) {
	return vec3(p.z * 0.71 - p.y * 0.70, p.x * 0.92 + p.z * 0.39, p.y * 0.71 + p.x * 0.39);
}

void vertex() {
	vec4 wp4 = MODEL_MATRIX * vec4(VERTEX, 1.0);
	v_world_pos = wp4.xyz;
	v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_vcol = COLOR;
}

void fragment() {
	vec3 geo_n = normalize(v_world_nrm);
	vec3 view_vec = CAMERA_POSITION_WORLD - v_world_pos;
	float cam_dist = length(view_vec);
	vec3 view_dir_w = view_vec / max(cam_dist, 0.001);

	// Baked vertex geological attributes (interior tunnels have cavern_mask >= 0.20; exterior is 0.0!)
	float thinness = clamp(v_vcol.r, 0.02, 1.0);
	float macro_ao = clamp(v_vcol.g, 0.04, 1.0);
	float cavern_mask = clamp(v_vcol.b, 0.0, 1.0);
	float frost_bias = clamp(v_vcol.a, 0.0, 1.0);
	float is_cav = smoothstep(0.08, 0.20, cavern_mask);
	float is_ext = (1.0 - smoothstep(0.08, 0.20, cavern_mask)) * (1.0 - is_shard_mode);
	vec3 tw = triplanar_weights_exp(geo_n, mix(4.2, 2.0, is_cav));

	// 1. Multi-Scale Triplanar World-Space Normal Mapping (Cleaved Wet Crystal Surface!)
	float s_macro = mix(1.0 / 720.0, 1.0 / 130.0, is_shard_mode);
	float s_med = mix(1.0 / 92.0, 1.0 / 32.0, is_shard_mode);
	float s_micro = 1.0 / 11.5;

	float med_fade = 1.0 - smoothstep(780.0, 2600.0, cam_dist);
	float micro_fade = 1.0 - smoothstep(140.0, 640.0, cam_dist);
	float geo_ndotv = clamp(dot(geo_n, view_dir_w), 0.0, 1.0);
	float cav_graze = (1.0 - geo_ndotv) * is_cav;

	vec3 wp_rot = rot_p1(v_world_pos);
	vec3 wp_rot2 = rot_p2(v_world_pos);

	vec3 n_macro = sample_triplanar_world_normal(ice_normal_tex, v_world_pos, geo_n, tw, s_macro, normal_strength * 0.85);
	vec3 n_med = sample_triplanar_world_normal(ice_normal_tex, wp_rot + vec3(37.1, -19.4, 53.7), geo_n, tw, s_med, normal_strength * (0.90 + 0.35 * cav_graze) * med_fade);
	vec3 n_micro = sample_triplanar_world_normal(ice_normal_tex, wp_rot2 + vec3(-11.3, 27.9, -8.6), geo_n, tw, s_micro, normal_strength * (0.72 + 0.40 * cav_graze) * micro_fade);

	float w_med_n = (0.38 * med_fade + 0.06) * (1.0 + 0.55 * cav_graze);
	float w_micro_n = (0.28 * micro_fade) * (1.0 + 0.65 * cav_graze);
	vec3 final_wn = normalize(n_macro * 0.46 + n_med * w_med_n + n_micro * w_micro_n + geo_n * mix(0.18, 0.08, cav_graze));
	NORMAL = normalize((VIEW_MATRIX * vec4(final_wn, 0.0)).xyz);

	// 2. Crisp Surface Micro-Fractures & Glacial Crystal Veins (anti-tiled across 3 rotated scales!)
	vec3 d_macro = sample_triplanar_rgb(ice_depth_tex, v_world_pos, tw, s_macro);
	vec3 d_macro2 = sample_triplanar_rgb(ice_depth_tex, wp_rot * 0.42 + vec3(19.0, -33.0, 71.0), tw, s_macro);
	vec3 d_med = sample_triplanar_rgb(ice_depth_tex, wp_rot + vec3(23.5, 11.2, -41.0), tw, s_med);
	vec3 d_micro = sample_triplanar_rgb(ice_depth_tex, wp_rot2 + vec3(-5.2, 9.8, 3.4), tw, s_micro);

	float macro_mod = smoothstep(0.18, 0.88, d_macro2.g * 0.65 + d_macro.g * 0.35);
	float surf_cracks = clamp(
		d_macro.r * 0.36
		+ d_med.r * (0.44 * med_fade) * (0.35 + 0.95 * macro_mod)
		+ d_micro.r * (0.36 * micro_fade) * (0.45 + 0.75 * d_med.g),
		0.0, 1.0
	);
	float surf_veins = clamp(d_macro.g * 0.48 + d_macro2.g * 0.24 + d_med.g * (0.34 * med_fade) + d_micro.g * (0.22 * micro_fade), 0.0, 1.0);
	float surf_frost_n = clamp(d_macro.b * 0.34 + d_med.b * (0.38 * med_fade + 0.08) + d_micro.b * (0.30 * micro_fade), 0.0, 1.0);
	float crisp_crack = smoothstep(0.42, 0.88, surf_cracks);

	// 3. TRUE 5-STEP ORGANIC REFRACTED OPTICAL DEPTH PARALLAX (IOR 1.31 + Beer-Lambert, ZERO Sine-Grid!)
	vec3 refr_dir = refract(-view_dir_w, final_wn, 1.0 / 1.31);
	if (length(refr_dir) < 0.001) {
		refr_dir = -view_dir_w;
	}
	float p_unit = mix(11.0, 92.0, smoothstep(60.0, 2500.0, cam_dist)) * parallax_strength;
	float sc_base = mix(1.0 / 48.0, 1.0 / 20.0, is_shard_mode);
	vec3 beer_k = vec3(1.05, 0.20, 0.10);

	// 5 optical depth strata: 0.25, 0.75, 1.65, 3.10, 5.40 - each rotated differently for 100% organic glass depth!
	vec3 p0 = v_world_pos + refr_dir * (0.25 * p_unit * 0.40);
	vec3 p1 = rot_p1(v_world_pos + refr_dir * (0.75 * p_unit * 0.40)) + vec3( 31.4, -17.2,  49.8);
	vec3 p2 = rot_p2(v_world_pos + refr_dir * (1.65 * p_unit * 0.40)) + vec3(-67.1,  43.5, -29.3);
	vec3 p3 = rot_p3(v_world_pos + refr_dir * (3.10 * p_unit * 0.40)) + vec3( 94.6, -61.8, -82.7);
	vec3 p4 = rot_p1(v_world_pos + refr_dir * (5.40 * p_unit * 0.40)) + vec3(-128.0, 88.4, 114.2);

	vec3 t0 = sample_triplanar_rgb(ice_depth_tex, p0, tw, sc_base * 1.25);
	vec3 t1 = sample_triplanar_rgb(ice_depth_tex, p1, tw, sc_base * 0.80);
	vec3 t2 = sample_triplanar_rgb(ice_depth_tex, p2, tw, sc_base * 0.48);
	vec3 t3 = sample_triplanar_rgb(ice_depth_tex, p3, tw, sc_base * 0.28);
	vec3 t4 = sample_triplanar_rgb(ice_depth_tex, p4, tw, sc_base * 0.15);

	// Crisp internal cleavage fractures & suspended translucent crystal veils drifting across 5 depths
	float f0 = smoothstep(0.40, 0.86, t0.r);
	float f1 = smoothstep(0.38, 0.85, t1.r);
	float f2 = smoothstep(0.36, 0.84, t2.r);
	float f3 = smoothstep(0.34, 0.82, t3.r);
	float f4 = smoothstep(0.32, 0.80, t4.r);

	float b0 = smoothstep(0.40, 0.90, t0.b);
	float b1 = smoothstep(0.36, 0.88, t1.g);
	float b2 = smoothstep(0.32, 0.86, t2.g);
	float b3 = smoothstep(0.28, 0.84, t3.g);
	float b4 = smoothstep(0.24, 0.82, t4.g);

	vec3 ab0 = exp(-0.25 * beer_k);
	vec3 ab1 = exp(-0.75 * beer_k);
	vec3 ab2 = exp(-1.65 * beer_k);
	vec3 ab3 = exp(-3.10 * beer_k);
	vec3 ab4 = exp(-5.40 * beer_k);

	vec3 internal_accum = vec3(0.0);
	internal_accum += (vec3(0.50, 0.98, 0.96) * f0 * 0.56 + vec3(0.14, 0.62, 0.66) * b0 * 0.22) * ab0;
	internal_accum += (vec3(0.24, 0.92, 0.90) * f1 * 0.54 + vec3(0.08, 0.52, 0.58) * b1 * 0.28) * ab1;
	internal_accum += (vec3(0.10, 0.84, 0.84) * f2 * 0.52 + vec3(0.04, 0.44, 0.52) * b2 * 0.34) * ab2;
	internal_accum += (vec3(0.05, 0.74, 0.78) * f3 * 0.48 + vec3(0.02, 0.36, 0.46) * b3 * 0.38) * ab3;
	internal_accum += (vec3(0.02, 0.62, 0.72) * f4 * 0.44 + vec3(0.01, 0.28, 0.40) * b4 * 0.42) * ab4;

	// Deep luminous interior emerald-cyan light pool seen through clear dark crystal gaps
	float core_clarity = clamp(0.20 + 0.36 * b2 + 0.34 * b3 + 0.30 * b4 + 0.22 * f3, 0.0, 1.15);
	vec3 deep_vol_glow = vec3(0.018, 0.340, 0.380) * core_clarity;

	// 4. FILM-REFERENCE TRANSLUCENT INNER-GLOW CHIAROSCURO (Exact uploaded_media_0 & 1 Drama!)
	float y_rel = v_world_pos.y + 64.0;
	float h_up = clamp(y_rel / 4500.0, 0.0, 1.0);
	float h_dn = clamp(-y_rel / 3200.0, 0.0, 1.0);
	float is_keel = smoothstep(25.0, -240.0, y_rel);

	// Upper spires, notches, left prow & inverted underside icicles blaze luminously from within!
	float spire_prof = max(smoothstep(0.10, 0.78, h_up), smoothstep(0.05, 0.66, h_dn) * 1.02);
	float left_env = 1.0 - smoothstep(-6000.0, 8600.0, v_world_pos.x);
	float left_prow = (1.0 - smoothstep(-9900.0, -3900.0, v_world_pos.x)) * (1.0 - smoothstep(180.0, 2400.0, abs(y_rel)));
	float back_depth = 1.0 - smoothstep(-6600.0, -2500.0, v_world_pos.z);
	float vol_var = 0.82 + 0.22 * sin(v_world_pos.x * 0.00078 + v_world_pos.y * 0.00056) * cos(v_world_pos.z * 0.00066 - v_world_pos.y * 0.00044);

	float analytical_thin = clamp(
		(spire_prof * (0.40 + 0.72 * back_depth) + left_prow * 0.72 + is_keel * smoothstep(0.04, 0.58, h_dn) * 0.52) * vol_var,
		0.03, 1.0
	);
	float ext_thin_blend = clamp(analytical_thin * 0.80 + thinness * 0.24, 0.03, 1.0);
	ext_thin_blend *= (0.16 + 0.98 * left_env);

	// Keep thick foreground foothills rich dark translucent sea-teal so glowing rear peaks POP in silhouette!
	float fg_valley_mask = smoothstep(-4900.0, -1850.0, v_world_pos.z) * (1.0 - smoothstep(180.0, 2150.0, y_rel)) * (1.0 - is_keel) * (1.0 - left_prow * 0.88);
	ext_thin_blend *= mix(1.0, 0.20, fg_valley_mask);

	float eff_thin = clamp(mix(thinness, ext_thin_blend, is_ext), 0.03, 1.0);
	eff_thin = mix(eff_thin, clamp(0.18 + thinness * 0.78, 0.12, 0.96), is_shard_mode);

	float ext_ao_smooth = clamp(0.20 + spire_prof * 0.56 + left_env * 0.22 + macro_ao * 0.20, 0.16, 1.0);
	float eff_ao = clamp(mix(macro_ao * mix(0.55, 1.0, is_cav), ext_ao_smooth, is_ext), 0.16, 1.0);

	// 5. BROAD WRAP-SSS + VIEW BACKSCATTER + TRANSLUCENT SILHOUETTE CREST GLOW
	float ndotv = clamp(dot(final_wn, view_dir_w), 0.0, 1.0);
	float fresnel = pow(1.0 - ndotv, 3.2);
	float rim_trans = pow(clamp(1.0 - abs(dot(geo_n, view_dir_w)), 0.0, 1.0), 1.85);

	vec3 b_dir = normalize(backlight_dir);
	vec3 s_dir = normalize(sun_dir);
	float wrap_sss = pow(clamp((dot(geo_n, b_dir) + 0.82) / 1.82, 0.0, 1.0), 1.40);
	float back_trans = pow(clamp(dot(-view_dir_w, normalize(b_dir + final_wn * 0.34)), 0.0, 1.0), 2.15);
	float sun_trans = pow(clamp(dot(-view_dir_w, normalize(s_dir + final_wn * 0.32)), 0.0, 1.0), 2.45);
	float facet_relief = clamp(dot(final_wn, normalize(vec3(-0.56, 0.54, 0.62))) * 0.44 + 0.56, 0.28, 1.15);

	// Golden optical thickness sweet spot (1.48): dark sea-teal foreground valleys vs blazing aquamarine peaks & keel!
	float thin_curve = pow(eff_thin, 1.48);
	float sss_energy = (
		thin_curve * (0.58 + 0.96 * wrap_sss + 0.82 * back_trans + 0.30 * sun_trans)
		+ pow(eff_thin, 1.25) * rim_trans * (0.52 + 0.45 * left_env * is_ext)
	) * sss_strength * mix(1.0, 0.40, is_cav);

	float crest_glow = fg_valley_mask * rim_trans * smoothstep(80.0, 1600.0, y_rel) * (0.34 + 0.62 * left_env) * is_ext;

	float crystal_mod = 0.72 + 0.46 * clamp(f1 * 0.45 + b2 * 0.35 + f2 * 0.35, 0.0, 1.0);
	vec3 sss_col = mix(mid_ice_col * 1.70, sss_glow_col, smoothstep(0.16, 0.58, eff_thin));
	sss_col = mix(sss_col, sss_peak_col, smoothstep(0.58, 0.94, eff_thin * (0.82 + 0.36 * wrap_sss + 0.24 * rim_trans)));
	vec3 backlit_radiance = sss_col * (sss_energy + crest_glow) * crystal_mod * mix(0.28, 1.14, eff_ao);

	// 6. RICH HOLLOW TRANSLUCENT CRYSTAL TUNNELS, ANIMATED CAUSTICS & HERO SHIP ICE BOUNCE
	float d_pf = length(vec3(v_world_pos.x * 0.85, (v_world_pos.y - cavern_center_y) * 1.15, (v_world_pos.z - portal_front_z) * 0.52));
	float d_pr = length(vec3(v_world_pos.x * 0.85, (v_world_pos.y - cavern_center_y) * 1.15, (v_world_pos.z - portal_rear_z) * 0.52));
	float portal_prox = exp(-d_pf * d_pf / (400.0 * 400.0)) + exp(-d_pr * d_pr / (400.0 * 400.0));

	float cav_pillar_edge = is_cav * rim_trans * (0.28 + 0.58 * thinness);
	vec3 tunnel_trans = mix(vec3(0.014, 0.165, 0.220), vec3(0.075, 0.580, 0.640), smoothstep(0.20, 0.80, thinness + cav_pillar_edge * 0.42));
	vec3 tunnel_ice_ambient = tunnel_trans * is_cav * (0.40 + 0.46 * core_clarity + 0.48 * crisp_crack + 0.42 * cav_pillar_edge) * mix(0.42, 1.08, macro_ao);
	float cav_glow_amt = cavern_mask * (0.04 + 0.26 * portal_prox) * (0.44 + 0.68 * crisp_crack + 0.44 * f0);

	vec3 caustic_rad = vec3(0.0);
	if (is_cav > 0.05) {
		vec2 ca_uv = v_world_pos.xz * 0.011 + vec2(TIME * 0.28, -TIME * 0.19) + vec2(surf_veins * 1.50, -surf_cracks * 1.20);
		float cw1 = sin(ca_uv.x * 3.15 + sin(ca_uv.y * 2.45 + TIME * 0.65));
		float cw2 = cos(ca_uv.y * 2.85 - cos(ca_uv.x * 2.55 - TIME * 0.52));
		float cw3 = sin((ca_uv.x - ca_uv.y) * 2.10 + TIME * 0.38 + surf_veins * 2.40);
		float c_interf = pow(clamp(1.0 - abs(cw1 * cw2 + cw3 * 0.32), 0.0, 1.0), 3.8);
		float atr_dist = length(v_world_pos.xz - vec2(0.0, -5600.0));
		float atr_k = 1.0 - smoothstep(420.0, 780.0, atr_dist);
		float c_gain = mix(0.18, 0.54, atr_k);
		caustic_rad = vec3(0.14, 0.84, 0.90) * c_interf * is_cav * c_gain * (0.44 + 0.56 * macro_ao);
	}

	vec3 d_ship = v_world_pos - hero_ship_pos;
	float ship_glow = exp(-dot(d_ship, d_ship) / (165.0 * 165.0)) * is_cav;
	vec3 ship_bounce_rad = vec3(0.28, 0.90, 0.96) * ship_glow * (0.44 + 0.86 * crisp_crack + 0.54 * f0 + 0.44 * surf_veins);

	vec3 cavern_radiance = tunnel_ice_ambient + cavern_bounce_col * cav_glow_amt * mix(0.34, 0.96, macro_ao) + caustic_rad + ship_bounce_rad;

	// 7. DARK REFRACTIVE GLASS-ICE ALBEDO (Low Diffuse Albedo Prevents Unshadowed Sun-Through-Walls Glare!)
	vec3 ice_albedo = mix(deep_ice_col, mid_ice_col, clamp(surf_veins * 0.45 + eff_thin * 0.42, 0.0, 1.0));
	ice_albedo = mix(ice_albedo, shallow_ice_col * 0.62, clamp(crisp_crack * 0.48 + f0 * 0.32 + rim_trans * 0.22, 0.0, 1.0));
	float refr_vis = mix(0.84, 0.22, fresnel);
	ice_albedo = mix(ice_albedo, ice_albedo * 0.24 + (internal_accum * 0.26 + deep_vol_glow * 0.20), refr_vis);
	// Inside carved underground tunnels, keep diffuse albedo subtle so unshadowed exterior sun NEVER blasts white flat triangles,
	// while high-energy local amber OmniLights STILL splash rich warm orange onto pillars & canyon walls!
	ice_albedo *= mix(0.22, 0.86, eff_ao) * facet_relief * mix(1.0, 0.36, fg_valley_mask * is_ext) * mix(1.0, 0.26, is_cav);

	float up_slope = final_wn.y;
	float frost_mask = smoothstep(0.72, 0.94, up_slope + (surf_frost_n - 0.50) * 0.24) * is_ext * clamp(0.12 + frost_bias * 0.38, 0.0, 0.38) * (1.0 - eff_thin * 0.72);
	vec3 final_albedo = mix(ice_albedo, frost_col * mix(0.22, 0.60, eff_ao), frost_mask * 0.36);

	// 8. GLASSY WET-CRYSTAL EXTERIOR FINISH vs ZERO-SUN-GLARE TUNNEL CAVITIES!
	float dist_rough_t = smoothstep(1400.0, 8500.0, cam_dist) * (1.0 - is_cav);
	float cav_floor = is_cav * smoothstep(0.38, 0.75, geo_n.y);
	float ext_rough = mix(0.052, 0.115, clamp(surf_frost_n * 0.45 + crisp_crack * 0.32, 0.0, 1.0));
	ext_rough = mix(ext_rough, 0.26, dist_rough_t);
	// Suppress specular sheet glare inside tunnels caused by unshadowed exterior DirectionalLight3D!
	float cav_rough = mix(0.48, 0.72, max(cav_graze, cav_floor));
	float ice_rough = mix(ext_rough, cav_rough, is_cav);
	float final_rough = mix(ice_rough, 0.48, frost_mask * 0.55);

	float spec_occ = mix(0.32, 1.0, eff_ao) * mix(1.0, 0.02, is_cav);
	float final_cc = mix(0.96, 0.0, is_cav) * mix(1.0, 0.40, dist_rough_t) * mix(1.0, 0.15, frost_mask);
	float final_cc_rough = mix(0.04, 0.50, is_cav);

	// 9. Crisp Micro-Crystalline Ice Diamond Sparkle Glints (exterior wet ice facets!)
	float spark_fade = (1.0 - smoothstep(140.0, 1100.0, cam_dist)) * (1.0 - frost_mask * 0.45) * (1.0 - is_cav * 0.92);
	vec3 sparkle_col = vec3(0.0);
	if (spark_fade > 0.01) {
		vec3 half_v = normalize(s_dir + view_dir_w);
		float ndoth = max(dot(final_wn, half_v), 0.0);
		float micro_glint = pow(ndoth, 68.0) * smoothstep(0.60, 0.94, d_micro.b * 0.65 + d_micro.r * 0.55);
		sparkle_col = vec3(0.64, 0.98, 0.96) * micro_glint * 1.45 * spark_fade;
	}

	// 10. CALIBRATED HIGH-CONTRAST INTERNAL EMISSION (Blazing Translucent Peaks, Deep Rich Crystal Tunnels!)
	float mist_t = smoothstep(mist_start, mist_end, cam_dist) * mist_max * (1.0 - is_cav * 0.94);
	vec3 deep_shadow_ice = vec3(0.004, 0.045, 0.062) * (0.45 + 0.55 * core_clarity + 0.45 * crisp_crack) * facet_relief * (1.0 - is_cav);
	vec3 refr_internal_emit = (internal_accum * 0.38 + deep_vol_glow * 0.22) * (0.18 + 0.72 * pow(eff_thin, 1.25) + 0.34 * is_cav) * mix(0.32, 1.08, eff_ao);
	vec3 glassy_rim = mix(vec3(0.04, 0.52, 0.58), vec3(0.42, 0.98, 0.94), eff_thin) * fresnel * (0.16 + 0.62 * thin_curve + 0.14 * is_cav * (1.0 - cav_floor * 0.75)) * mix(0.30, 1.05, eff_ao);

	vec3 ice_emission = (
		deep_shadow_ice
		+ backlit_radiance
		+ refr_internal_emit
		+ cavern_radiance
		+ glassy_rim
		+ sparkle_col
	);
	vec3 max_emit = mix(vec3(1.50, 2.40, 2.38), vec3(0.58, 0.98, 1.04), is_cav);
	ice_emission = min(ice_emission, max_emit);

	ALBEDO = mix(final_albedo, nebula_mist_col, mist_t);
	METALLIC = 0.0;
	SPECULAR = mix(0.72, 0.03, is_cav) * mix(1.0, 0.45, frost_mask) * spec_occ;
	ROUGHNESS = final_rough;
	CLEARCOAT = final_cc;
	CLEARCOAT_ROUGHNESS = final_cc_rough;
	AO = mix(0.24, 1.0, eff_ao);
	EMISSION = mix(ice_emission, nebula_mist_col * 0.28, mist_t);
}
