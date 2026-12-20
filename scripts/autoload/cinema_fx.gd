extends Node

# Battlefront II (2017)+ Vulkan 1.4 Forward+ rendering pipeline for Godot Squadrons (v0.2.0).
# Unified ORBITAL_ATMO_SKY_SHADER composites photorealistic AI-generated planet globes
# (with star occlusion, HDR Rayleigh limbs, companion moons, and Scarif hexagonal shield)
# seamlessly into a volumetric-cloud atmospheric sky via continuous atmo_blend interpolation.
# Strictly 7-bit ASCII.

const ORBITAL_ATMO_SKY_SHADER := """
shader_type sky;

// Deep space backdrop
uniform vec3 nebula_a : source_color = vec3(0.04, 0.11, 0.24);
uniform vec3 nebula_b : source_color = vec3(0.14, 0.07, 0.22);
uniform vec3 haze_tint : source_color = vec3(0.02, 0.05, 0.12);
uniform float nebula_strength = 0.62;

// Primary photorealistic AI planet
uniform sampler2D planet_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float planet_enabled = 0.0;
uniform float planet_alpha = 1.0;
uniform vec3 planet_dir = vec3(0.0, -0.52, -0.85);
uniform vec3 planet_up = vec3(0.0, 1.0, 0.0);
uniform float planet_roll = 0.0;
uniform float planet_ang_rad = 0.62;
uniform float planet_disc_r = 0.82;
uniform float planet_gain = 1.12;
uniform float planet_limb_gain = 0.68;
uniform vec3 planet_atmo_col : source_color = vec3(0.28, 0.78, 1.0);
uniform vec3 planet_sun_dir = vec3(-0.65, 0.35, 0.66);
uniform float planet_shield_strength = 0.0;
uniform vec3 space_sun_dir = vec3(-0.65, 0.35, 0.66);
uniform vec3 space_sun_col : source_color = vec3(1.0, 0.96, 0.88);
uniform float space_sun_gain = 1.0;

// Optional companion moon / second globe
uniform sampler2D moon_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float moon_enabled = 0.0;
uniform vec3 moon_dir = vec3(-0.52, 0.24, -0.82);
uniform float moon_ang_rad = 0.19;
uniform float moon_disc_r = 0.74;
uniform float moon_gain = 1.05;
uniform vec3 moon_atmo_col : source_color = vec3(0.65, 0.82, 0.96);

// Continuous Space <-> Atmosphere transition controls
uniform float atmo_blend = 0.0;
uniform float cloud_veil = 0.0;

// Atmospheric sky parameters
uniform sampler2D atmo_sky_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float atmo_sky_tex_enabled = 0.0;
uniform vec3 zenith_col : source_color = vec3(0.08, 0.34, 0.76);
uniform vec3 mid_col : source_color = vec3(0.28, 0.58, 0.88);
uniform vec3 horizon_col : source_color = vec3(0.78, 0.88, 0.96);
uniform vec3 ground_col : source_color = vec3(0.18, 0.34, 0.48);
uniform vec3 cloud_lit_col : source_color = vec3(1.0, 0.96, 0.90);
uniform vec3 cloud_shd_col : source_color = vec3(0.34, 0.46, 0.62);
uniform vec3 sun_dir = vec3(-0.35, 0.24, -0.90);
uniform vec3 sun_col : source_color = vec3(1.0, 0.92, 0.72);
uniform float sun_size = 0.028;
uniform float sun_gain = 3.2;
uniform vec3 sun2_dir = vec3(-0.22, 0.32, -0.92);
uniform vec3 sun2_col : source_color = vec3(1.0, 0.68, 0.38);
uniform float sun2_strength = 0.0;
uniform float cloud_cover = 0.52;
uniform float cloud_scale = 2.2;
uniform float cloud_sharpness = 0.30;
uniform float mie_strength = 0.58;
uniform float sky_gain = 0.88;

// Daytime atmospheric skybox moons (physical crescent/gibbous phase with Rayleigh sky veil)
uniform float atmo_moon_enabled = 0.0;
uniform vec3 atmo_moon_dir = vec3(0.30, 0.34, -0.89);
uniform float atmo_moon_ang = 0.088;
uniform vec3 atmo_moon_col : source_color = vec3(0.86, 0.92, 0.98);
uniform float atmo_moon_alpha = 0.82;
uniform float atmo_moon2_enabled = 0.0;
uniform vec3 atmo_moon2_dir = vec3(0.47, 0.25, -0.84);
uniform float atmo_moon2_ang = 0.044;
uniform vec3 atmo_moon2_col : source_color = vec3(0.80, 0.88, 0.96);
uniform float atmo_moon2_alpha = 0.68;

// Scarif surface Death Star I composite (Rogue One daytime Rayleigh veil)
uniform sampler2D scarif_ds_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float scarif_ds_alpha = 0.0;
uniform vec3 scarif_ds_dir = vec3(-0.22, 0.24, -0.94);
uniform float scarif_ds_ang = 0.38;

// Starkiller Base solar-drain darkening (0.0 daylight -> 0.5 crimson twilight -> 1.0 starry night)
uniform float starkiller_dark_t = 0.0;

float hash31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash31(i + vec3(0,0,0)), hash31(i + vec3(1,0,0)), f.x),
	               mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), f.x), f.y),
	           mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), f.x),
	               mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), f.x), f.y), f.z);
}

float star_layer(vec3 d, float scale, float thresh, float radius, float gain) {
	vec3 g = d * scale;
	vec3 cell = floor(g);
	vec3 f = fract(g) - 0.5;
	float h = hash31(cell);
	if (h < thresh) return 0.0;
	vec3 jit = vec3(hash31(cell + 1.3), hash31(cell + 5.7), hash31(cell + 9.1)) - 0.5;
	float dist = length(f - jit * 0.52);
	float spark = 1.0 - smoothstep(0.0, radius, dist);
	return pow(spark, 1.75) * gain * (0.65 + hash31(cell + 17.3) * 1.35);
}

vec2 grad2(vec2 ip) {
	float a = fract(sin(dot(ip, vec2(127.1, 311.7))) * 43758.5453123) * 6.2831853;
	return vec2(cos(a), sin(a));
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float n00 = dot(grad2(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0));
	float n10 = dot(grad2(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
	float n01 = dot(grad2(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
	float n11 = dot(grad2(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
	return mix(mix(n00, n10, u.x), mix(n01, n11, u.x), u.y) * 0.5 + 0.5;
}

float fbm2(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 6; i++) {
		v += a * n2(p);
		p = rot * p * 2.04 + vec2(1.7, -1.2);
		a *= 0.49;
	}
	return v;
}

vec4 sample_globe(vec3 d, sampler2D tex, vec3 center_dir, vec3 up_hint, float roll_rad, float ang_rad, float disc_r, float gain, vec3 atmo_c, float limb_g, vec3 l_dir, float shield_s) {
	vec3 p_dir = normalize(center_dir);
	float ang = acos(clamp(dot(d, p_dir), -1.0, 1.0));
	float r = ang / max(0.05, ang_rad);
	if (r >= 1.02) {
		return vec4(0.0);
	}
	vec3 ref_u = abs(dot(p_dir, normalize(up_hint))) > 0.94 ? vec3(0.0, 0.0, -1.0) : normalize(up_hint);
	vec3 pr = normalize(cross(p_dir, ref_u));
	vec3 pu = normalize(cross(pr, p_dir));
	if (abs(roll_rad) > 0.001) {
		float cr = cos(roll_rad);
		float sr = sin(roll_rad);
		vec3 nr = pr * cr + pu * sr;
		vec3 nu = -pr * sr + pu * cr;
		pr = nr;
		pu = nu;
	}
	vec3 perp = d - p_dir * dot(d, p_dir);
	float plen = length(perp);
	vec3 perp_n = plen > 0.0001 ? perp / plen : pr;
	vec2 p_uv = vec2(0.5, 0.5) + vec2(dot(perp_n, pr), -dot(perp_n, pu)) * (r * 0.485);
	vec3 tcol = texture(tex, clamp(p_uv, vec2(0.002), vec2(0.998))).rgb;
	float luma = dot(tcol, vec3(0.299, 0.587, 0.114));

	float solid_mask = 1.0 - smoothstep(disc_r - 0.025, disc_r + 0.025, r);
	float halo_mask = smoothstep(0.014, 0.088, luma) * (1.0 - smoothstep(0.90, 0.995, r));
	float cov = clamp(max(solid_mask, halo_mask), 0.0, 1.0) * (1.0 - smoothstep(0.96, 1.02, r));

	float limb_ring = exp(-pow((r - disc_r) / 0.036, 2.0));
	float limb_sun = smoothstep(-0.08, 0.78, dot(perp_n, normalize(l_dir)));
	vec3 col = tcol * gain + atmo_c * limb_ring * (0.04 + 0.72 * limb_sun) * limb_g;

	// Optional Scarif Rogue One planetary energy shield (delicate cyan-turquoise sheen + ultra-fine hex lattice)
	if (shield_s > 0.01 && r < disc_r * 1.035) {
		float rn = clamp(r / max(0.1, disc_r), 0.0, 1.0);
		float z_c = sqrt(max(0.04, 1.0 - rn * rn));
		vec2 hq = (p_uv - vec2(0.5)) * 68.0 / (0.50 + 0.50 * z_c);
		vec2 s = vec2(1.0, 1.7320508);
		vec2 hh = s * 0.5;
		vec2 ga = mod(hq, s) - hh;
		vec2 gb = mod(hq - hh, s) - hh;
		vec2 gv = dot(ga, ga) < dot(gb, gb) ? ga : gb;
		vec2 ag = abs(gv);
		float hd = max(dot(ag, vec2(0.5, 0.8660254)), ag.x);
		float h_line = smoothstep(0.472, 0.496, hd);
		float fres = pow(1.0 - z_c, 2.2);
		float wave = 0.78 + 0.22 * sin(TIME * 1.4 + rn * 11.0 - p_uv.x * 8.0);
		float dome_fade = 1.0 - smoothstep(disc_r * 0.95, disc_r * 1.03, r);
		float limb_sheen = exp(-pow((r - disc_r * 0.995) / 0.026, 2.0));
		float hex_vis = h_line * (0.045 + 0.28 * pow(1.0 - z_c, 1.8));
		float sheen_vis = (0.030 + fres * 0.26) * dome_fade + limb_sheen * 0.34;
		vec3 sh_col = mix(vec3(0.20, 0.86, 0.96), vec3(0.72, 0.98, 1.0), clamp(limb_sheen * 0.65 + fres * 0.35, 0.0, 1.0));
		col += sh_col * (sheen_vis + hex_vis * dome_fade) * wave * shield_s * 0.65;
	}

	return vec4(col, cov);
}

vec3 apply_atmo_moon(vec3 d, vec3 sky_c, vec3 m_dir_raw, float m_ang, vec3 m_col, float m_alpha, vec3 s_dir) {
	vec3 m_dir = normalize(m_dir_raw);
	float ang = acos(clamp(dot(d, m_dir), -1.0, 1.0));
	float r = ang / max(0.008, m_ang);
	if (r >= 1.06) {
		return sky_c;
	}
	vec3 ref_u = abs(m_dir.y) > 0.94 ? vec3(0.0, 0.0, -1.0) : vec3(0.0, 1.0, 0.0);
	vec3 mr = normalize(cross(m_dir, ref_u));
	vec3 mu = normalize(cross(mr, m_dir));
	vec3 perp = d - m_dir * dot(d, m_dir);
	float plen = length(perp);
	vec3 perp_n = plen > 0.0001 ? perp / plen : mr;
	float u_x = dot(perp_n, mr) * r;
	float u_y = dot(perp_n, mu) * r;
	float z = sqrt(max(0.0, 1.0 - min(1.0, r * r)));
	vec3 sph_n = normalize(mr * u_x + mu * u_y - m_dir * z);

	// Multi-scale procedural lunar highlands, maria & craters (zero extra samplers)
	float maria = smoothstep(0.32, 0.72, n3(sph_n * 3.8 + m_dir * 4.3));
	float craters = n3(sph_n * 11.5 + vec3(2.1, -1.4, 3.7)) * 0.55 + n3(sph_n * 24.0 - vec3(1.3, 4.2, 0.8)) * 0.45;
	float crater_rim = smoothstep(0.56, 0.82, craters) * 0.22 - smoothstep(0.20, 0.44, craters) * 0.16;
	float albedo = clamp(mix(0.64, 1.04, maria) + crater_rim, 0.48, 1.15);

	// Sun-side gibbous phase lighting so sunlit side always faces sun_dir cleanly
	vec3 s_perp = s_dir - m_dir * dot(s_dir, m_dir);
	vec3 s_side = length(s_perp) > 0.001 ? normalize(s_perp) : normalize(mr + mu * 0.5);
	vec3 m_light = normalize(s_side * 0.76 - m_dir * 0.65);
	float ndl = dot(sph_n, m_light);
	float lit = smoothstep(-0.10, 0.56, ndl);
	float limb = 0.82 + 0.18 * pow(z, 0.45);
	float disc = 1.0 - smoothstep(0.955, 1.015, r);

	// Daytime Rayleigh atmospheric veil: sunlit face stands out crisply while shadowed limb blends into sky_c
	vec3 lit_face = m_col * albedo * limb * (0.48 + 0.78 * lit);
	float elev_vis = smoothstep(-0.02, 0.12, d.y);
	float blend_k = disc * m_alpha * elev_vis * (0.14 + 0.86 * lit);
	vec3 moon_rgb = mix(sky_c, max(sky_c * 0.92, lit_face), blend_k);
	float crescent_rim = disc * pow(max(0.0, 1.0 - z), 2.2) * smoothstep(0.10, 0.75, ndl) * 0.16 * m_alpha * elev_vis;
	return moon_rgb + m_col * crescent_rim;
}

vec3 apply_scarif_death_star(vec3 d, vec3 sky_c) {
	vec3 ds_dir = normalize(scarif_ds_dir);
	float ang = acos(clamp(dot(d, ds_dir), -1.0, 1.0));
	float r = ang / max(0.02, scarif_ds_ang);
	if (r >= 1.04) {
		return sky_c;
	}
	vec3 ref_u = abs(ds_dir.y) > 0.94 ? vec3(0.0, 0.0, -1.0) : vec3(0.0, 1.0, 0.0);
	vec3 mr = normalize(cross(ds_dir, ref_u));
	vec3 mu = normalize(cross(mr, ds_dir));
	vec3 perp = d - ds_dir * dot(d, ds_dir);
	float plen = length(perp);
	vec3 perp_n = plen > 0.0001 ? perp / plen : mr;
	vec2 ds_uv = vec2(0.5, 0.5) + vec2(dot(perp_n, mr), -dot(perp_n, mu)) * (r * 0.442);
	vec4 ds_s = textureLod(scarif_ds_tex, clamp(ds_uv, vec2(0.002), vec2(0.998)), 0.0);
	float disc_a = ds_s.a * (1.0 - smoothstep(0.985, 1.025, r));
	if (disc_a <= 0.002) {
		return sky_c;
	}
	// Lower limb dissolves gracefully into clouds & Scarif horizon mist
	float horizon_vis = smoothstep(0.03, 0.24, d.y);
	// Authentic Rogue One daytime Rayleigh veil: sunlit left arc & concave dish emerge softly
	// through pale blue atmospheric scattering while shadowed right half melts into azure sky
	float ds_luma = dot(ds_s.rgb, vec3(0.299, 0.587, 0.114));
	float trans_k = mix(0.36, 0.58, smoothstep(0.12, 0.48, d.y));
	vec3 ds_lit = sky_c * 0.88 + ds_s.rgb * vec3(0.93, 0.98, 1.05) * trans_k;
	float lit_w = smoothstep(0.012, 0.20, ds_luma);
	float blend_k = clamp(disc_a * scarif_ds_alpha * horizon_vis * mix(0.28, 0.94, lit_w), 0.0, 0.96);
	return mix(sky_c, max(sky_c * 0.94, ds_lit), blend_k);
}

void sky() {
	vec3 d = normalize(EYEDIR);

	// 1. Deep space starfield & subtle nebula
	float band = pow(clamp(1.0 - abs(d.y * 0.72 + d.x * 0.45), 0.0, 1.0), 2.5);
	float neb = n3(d * 3.0) * 0.55 + n3(d * 6.8 + 3.1) * 0.45;
	float dust = smoothstep(0.34, 0.80, n3(d * 10.5 - 2.4));
	vec3 space_col = vec3(0.003, 0.005, 0.012);
	space_col += mix(nebula_a, nebula_b, n3(d * 2.1 + 7.1)) * band * neb * (1.0 - dust * 0.48) * nebula_strength;
	space_col += haze_tint * pow(clamp(1.0 - abs(d.y), 0.0, 1.0), 3.6) * 0.48;

	float s1 = star_layer(d, 136.0, 0.936, 0.148, 2.55);
	float s2 = star_layer(d, 255.0, 0.950, 0.165, 1.55);
	float s3 = star_layer(d, 62.0, 0.985, 0.095, 3.85);
	float temp = hash31(floor(d * 136.0) + 41.2);
	vec3 st_col = mix(vec3(0.70, 0.85, 1.0), vec3(1.0, 0.90, 0.72), temp);
	space_col += st_col * (s1 + s2) + vec3(0.96, 0.97, 1.0) * s3;
	vec3 space_stars_only = space_col;

	// 2. Companion moon / second AI globe (occludes stars cleanly)
	if (moon_enabled > 0.5 && planet_alpha > 0.005) {
		vec4 ms = sample_globe(d, moon_tex, moon_dir, vec3(0.0, 1.0, 0.0), 0.0, moon_ang_rad, moon_disc_r, moon_gain, moon_atmo_col, 0.48, space_sun_dir, 0.0);
		space_col = mix(space_col, ms.rgb, ms.a * planet_alpha);
	}

	// 3. Primary photorealistic AI planet globe (occludes stars cleanly)
	float p_vis_a = 0.0;
	if (planet_enabled > 0.5 && planet_alpha > 0.005) {
		vec4 ps = sample_globe(d, planet_tex, planet_dir, planet_up, planet_roll, planet_ang_rad, planet_disc_r, planet_gain, planet_atmo_col, planet_limb_gain, planet_sun_dir, planet_shield_strength);
		p_vis_a = ps.a * planet_alpha;
		space_col = mix(space_col, ps.rgb, p_vis_a);
	}

	// 3b. Crisp directional sun disc, tight luminous Mie corona, and subtle horizontal anamorphic glint
	vec3 s_dir_n = normalize(space_sun_dir);
	float sd_s = max(dot(d, s_dir_n), 0.0);
	float s_vis = (1.0 - p_vis_a) * space_sun_gain;
	if (s_vis > 0.001 && sd_s > 0.001) {
		float s_disc = smoothstep(0.9992, 0.99985, sd_s) * 14.0;
		float s_corona = pow(sd_s, 180.0) * 1.45 + pow(sd_s, 18.0) * 0.16;
		vec3 s_up_ref = abs(s_dir_n.y) > 0.95 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
		vec3 s_right = normalize(cross(s_up_ref, s_dir_n));
		vec3 s_up = normalize(cross(s_dir_n, s_right));
		float s_x = dot(d, s_right);
		float s_y = dot(d, s_up);
		float s_streak = exp(-abs(s_y) * 115.0) * exp(-abs(s_x) * 8.5) * smoothstep(0.92, 0.996, sd_s) * 1.35;
		vec3 s_flare_col = mix(space_sun_col, vec3(0.76, 0.90, 1.0), 0.35);
		space_col += (space_sun_col * (s_disc + s_corona) + s_flare_col * s_streak) * s_vis;
	}

	// 4. Full atmospheric sky (photorealistic 360 equirectangular skybox + HDR Mie sun/corona)
	vec3 atmo_col = space_col;
	if (atmo_blend > 0.005) {
		float sk_t = clamp(starkiller_dark_t, 0.0, 1.0);
		vec3 eff_zenith = zenith_col;
		vec3 eff_mid = mid_col;
		vec3 eff_horizon = horizon_col;
		vec3 eff_ground = ground_col;
		vec3 eff_sun_col = sun_col;
		float eff_sun_size = sun_size;
		float eff_sun_gain = sun_gain;
		float eff_mie = mie_strength;
		if (sk_t > 0.001) {
			float t_twi = smoothstep(0.0, 0.50, sk_t);
			float t_ngt = smoothstep(0.45, 1.0, sk_t);
			vec3 twi_zen = vec3(0.07, 0.04, 0.10);
			vec3 twi_mid = vec3(0.30, 0.09, 0.07);
			vec3 twi_hor = vec3(0.76, 0.24, 0.09);
			vec3 twi_gnd = vec3(0.14, 0.06, 0.06);
			vec3 ngt_zen = vec3(0.004, 0.006, 0.014);
			vec3 ngt_mid = vec3(0.010, 0.012, 0.024);
			vec3 ngt_hor = vec3(0.032, 0.014, 0.018);
			vec3 ngt_gnd = vec3(0.012, 0.014, 0.022);
			eff_zenith = mix(mix(zenith_col, twi_zen, t_twi), ngt_zen, t_ngt);
			eff_mid = mix(mix(mid_col, twi_mid, t_twi), ngt_mid, t_ngt);
			eff_horizon = mix(mix(horizon_col, twi_hor, t_twi), ngt_hor, t_ngt);
			eff_ground = mix(mix(ground_col, twi_gnd, t_twi), ngt_gnd, t_ngt);
			eff_sun_col = mix(mix(sun_col, vec3(1.0, 0.28, 0.09), t_twi), vec3(0.75, 0.12, 0.05), t_ngt);
			eff_sun_size = max(0.004, sun_size * (1.0 - 0.72 * sk_t));
			eff_sun_gain = sun_gain * (1.0 - smoothstep(0.35, 0.96, sk_t));
			eff_mie = mie_strength * (1.0 - smoothstep(0.50, 0.98, sk_t) * 0.88);
		}
		vec3 sd = normalize(sun_dir);
		float sun_dot = max(dot(d, sd), 0.0);
		float corona = pow(sun_dot, 8.0) * 0.55 + pow(sun_dot, 48.0) * 1.05;
		float disk = smoothstep(1.0 - eff_sun_size * 0.08, 1.0 - eff_sun_size * 0.012, sun_dot);
		vec3 sky_col;
		if (atmo_sky_tex_enabled > 0.5) {
			float u_raw = fract(atan(d.x, -d.z) / 6.2831853 + 0.5 + TIME * 0.00045);
			float v = clamp(acos(clamp(d.y, -1.0, 1.0)) / 3.14159265, 0.004, 0.996);
			sky_col = textureLod(atmo_sky_tex, vec2(u_raw, v), 0.0).rgb;
			float h_mist = exp(-pow(d.y / 0.055, 2.0));
			sky_col = mix(sky_col, eff_horizon, h_mist * 0.42);
			if (d.y < -0.02) {
				sky_col = mix(sky_col, eff_ground, smoothstep(0.0, 0.42, -d.y - 0.02));
			}
			sky_col += eff_sun_col * (corona * eff_mie * 0.72 + disk * eff_sun_gain * 0.85);
		} else {
			float up = clamp(d.y, 0.0, 1.0);
			float h_band = pow(1.0 - up, 3.2);
			float warm_dust = pow(1.0 - up, 5.5);
			sky_col = mix(eff_mid, eff_zenith, pow(up, 0.62));
			sky_col = mix(sky_col, eff_horizon, h_band);
			float warm_k = clamp(eff_sun_gain * 0.32, 0.0, 1.0);
			sky_col += mix(eff_horizon, vec3(1.0, 0.80, 0.48), warm_k) * warm_dust * (0.05 + 0.17 * warm_k);
			if (d.y < 0.0) {
				sky_col = mix(eff_horizon, eff_ground, smoothstep(0.0, 0.35, -d.y));
			}
			float aureole = pow(sun_dot, 5.0) * 0.36;
			sky_col += eff_sun_col * (corona * eff_mie + aureole * eff_mie + disk * eff_sun_gain);
			float veil = pow(1.0 - clamp(abs(d.y), 0.0, 1.0), 10.0);
			sky_col = mix(sky_col, eff_horizon + eff_sun_col * pow(sun_dot, 4.0) * 0.35, veil * 0.48);
		}

		if (sun2_strength > 0.01) {
			float s2d = max(dot(d, normalize(sun2_dir)), 0.0);
			float c2 = pow(s2d, 14.0) * 0.45 + pow(s2d, 64.0) * 0.85;
			float d2 = smoothstep(1.0 - eff_sun_size * 0.048, 1.0 - eff_sun_size * 0.008, s2d);
			sky_col += sun2_col * (c2 * 0.55 + d2 * eff_sun_gain * 0.82) * sun2_strength;
		}
		if (atmo_moon_enabled > 0.5) {
			sky_col = apply_atmo_moon(d, sky_col, atmo_moon_dir, atmo_moon_ang, atmo_moon_col, atmo_moon_alpha, sd);
		}
		if (atmo_moon2_enabled > 0.5) {
			sky_col = apply_atmo_moon(d, sky_col, atmo_moon2_dir, atmo_moon2_ang, atmo_moon2_col, atmo_moon2_alpha, sd);
		}
		if (scarif_ds_alpha > 0.005) {
			sky_col = apply_scarif_death_star(d, sky_col);
		}
		atmo_col = sky_col * sky_gain;
		if (sk_t > 0.001) {
			float star_k = smoothstep(0.45, 0.98, sk_t) * smoothstep(-0.02, 0.34, d.y);
			atmo_col = mix(atmo_col, space_stars_only, star_k);
		}
	}

	// Stratospheric blend: horizon scatters earlier, zenith holds dark indigo longer
	float atmo_h = smoothstep(0.0, 0.56, atmo_blend);
	float atmo_z = smoothstep(0.22, 0.88, atmo_blend);
	float local_atmo = mix(atmo_h, atmo_z, pow(clamp(d.y, 0.0, 1.0), 0.72));
	// Below horizon, preserve photorealistic AI globe until cloud-deck crossfade completes
	if (d.y < 0.0) {
		local_atmo = clamp(local_atmo * (1.0 - p_vis_a * 0.92), 0.0, 1.0);
	}
	vec3 final_col = mix(space_col, atmo_col, local_atmo);
	if (AT_CUBEMAP_PASS && atmo_blend < 0.35) {
		float hemi_p = clamp(dot(d, normalize(planet_dir)) * 0.5 + 0.5, 0.0, 1.0);
		float star_glint = pow(max(dot(d, s_dir_n), 0.0001), 10.0);
		vec3 p_bounce = mix(vec3(0.14, 0.19, 0.28), max(planet_atmo_col, vec3(0.45, 0.56, 0.72)) * 0.95, hemi_p);
		final_col += (p_bounce * 0.18 + vec3(1.0, 0.96, 0.88) * star_glint * 1.15) * (1.0 - atmo_blend * 2.5);
	}
	final_col = mix(final_col, cloud_lit_col * 0.90, clamp(cloud_veil * 0.52, 0.0, 0.52));
	COLOR = final_col;
}
"""

const CLOUD_SEA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, fog_disabled;
uniform sampler2D cloud_sea_tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 top_col : source_color = vec3(1.0, 0.88, 0.58);
uniform vec3 mid_col : source_color = vec3(0.86, 0.48, 0.22);
uniform vec3 shadow_col : source_color = vec3(0.30, 0.14, 0.18);
uniform vec3 sun_tint : source_color = vec3(1.0, 0.90, 0.62);
uniform vec3 haze_col : source_color = vec3(0.96, 0.62, 0.28);
uniform vec3 sun_dir = vec3(-0.48, 0.24, -0.84);
uniform float uv_scale = 4.2;
uniform float layer_opacity = 0.95;
uniform float layer_offset = 0.0;

varying vec2 v_uv;
varying vec3 v_world;

void vertex() {
	v_uv = UV;
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 sd = normalize(sun_dir.xz + vec2(0.0001));
	vec2 uv1 = v_uv * uv_scale + vec2(TIME * 0.0018 + layer_offset, TIME * 0.0011 - layer_offset * 0.7);
	float cs = 0.848048;
	float sn = 0.529919;
	vec2 ruv = vec2(v_uv.x * cs - v_uv.y * sn, v_uv.x * sn + v_uv.y * cs);
	vec2 uv2 = ruv * (uv_scale * 2.14) - vec2(TIME * 0.0014 - layer_offset, TIME * 0.0016);

	vec3 c1 = texture(cloud_sea_tex, uv1).rgb;
	vec3 c2 = texture(cloud_sea_tex, uv2).rgb;
	float h1 = dot(c1, vec3(0.299, 0.587, 0.114));
	float h2 = dot(c2, vec3(0.299, 0.587, 0.114));
	float h = clamp(h1 * 0.68 + h2 * 0.32, 0.0, 1.0);

	vec3 c_sun = texture(cloud_sea_tex, uv1 + sd * 0.022).rgb;
	float h_sun = dot(c_sun, vec3(0.299, 0.587, 0.114));
	float slope = clamp((h1 - h_sun) * 3.4 + 0.56, 0.0, 1.0);

	vec3 view_w = normalize(v_world - CAMERA_POSITION_WORLD);
	float mie = pow(max(dot(view_w, normalize(sun_dir)), 0.0), 3.6);
	float sss = mie * (0.20 + smoothstep(0.55, 0.92, h) * 0.55);

	vec3 col = mix(shadow_col, mid_col, smoothstep(0.22, 0.58, h));
	col = mix(col, top_col, smoothstep(0.45, 0.88, h) * (0.35 + slope * 0.65));
	col += sun_tint * (sss * 0.48 + smoothstep(0.72, 0.96, h) * slope * 0.24);

	float edge_r = length(v_uv - 0.5);
	float dist_fade = 1.0 - smoothstep(0.14, 0.44, edge_r);
	float hazed = smoothstep(0.10, 0.42, edge_r);
	col = mix(col, haze_col, hazed * 0.78);
	ALBEDO = col;
	ALPHA = clamp(dist_fade * layer_opacity, 0.0, 0.96);
}
"""

const CLOUD_SPRITE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D cloud_tex : filter_linear_mipmap;
uniform vec3 top_col : source_color = vec3(1.0, 0.90, 0.62);
uniform vec3 mid_col : source_color = vec3(0.86, 0.48, 0.22);
uniform vec3 shadow_col : source_color = vec3(0.28, 0.14, 0.20);
uniform vec3 sun_tint : source_color = vec3(1.0, 0.92, 0.64);
uniform vec3 haze_col : source_color = vec3(0.98, 0.62, 0.26);
uniform vec3 sun_dir = vec3(-0.48, 0.24, -0.84);
uniform float opacity = 0.92;
uniform float wind_speed = 0.0;
uniform float wrap_span = 2600.0;
uniform float near_start = 55.0;
uniform float near_end = 175.0;
uniform float far_start = 750.0;
uniform float far_end = 3200.0;

varying vec3 v_world;
varying float v_flip;
varying float v_height;
varying float v_alpha_mul;

void vertex() {
	v_flip = INSTANCE_CUSTOM.x;
	v_height = INSTANCE_CUSTOM.y;
	v_alpha_mul = INSTANCE_CUSTOM.z > 0.01 ? INSTANCE_CUSTOM.z : 1.0;

	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	if (wind_speed > 0.001) {
		inst_pos.x = mod(inst_pos.x + TIME * wind_speed + wrap_span * 0.5, wrap_span) - wrap_span * 0.5;
	}

	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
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
	v_world = (bm * vec4(VERTEX * vec3(sx, sy, sz), 1.0)).xyz;
}

void fragment() {
	vec2 uv_s = vec2(v_flip > 0.5 ? (1.0 - UV.x) : UV.x, UV.y);
	vec4 tex = texture(cloud_tex, uv_s);
	if (tex.a < 0.015) discard;

	float cam_dist = length(CAMERA_POSITION_WORLD - v_world);
	float near_fade = smoothstep(near_start, near_end, cam_dist);
	float far_fade = 1.0 - smoothstep(far_end * 0.85, far_end * 1.15, cam_dist);

	float relief = pow(clamp(tex.r * 1.06 + 0.04, 0.0, 1.0), 1.18);
	float lit_t = clamp(relief * 0.72 + v_height * 0.26 + (1.0 - UV.y) * 0.20 - 0.08, 0.0, 1.0);
	vec3 col = mix(shadow_col, mid_col, smoothstep(0.10, 0.52, lit_t));
	col = mix(col, top_col, smoothstep(0.38, 0.88, lit_t));
	// Soften wispy alpha fringes into sunlit haze so no dark or bright halo line appears
	float edge_haze = 1.0 - smoothstep(0.18, 0.72, tex.a);
	col = mix(col, mix(mid_col, haze_col, 0.60), edge_haze * 0.78);
	float bot_fade = smoothstep(0.0, 0.16, 1.0 - UV.y);

	vec3 vd = normalize(v_world - CAMERA_POSITION_WORLD);
	float mie = pow(max(dot(vd, normalize(sun_dir)), 0.0), 3.2);
	col += sun_tint * mie * (0.22 + tex.b * 1.45) * 0.62;

	float aerial = smoothstep(far_start, far_end, cam_dist);
	col = mix(col, haze_col, aerial * 0.72);

	ALBEDO = col;
	float soft_a = pow(clamp(tex.a, 0.0, 1.0), 1.12);
	ALPHA = clamp(soft_a * bot_fade * opacity * v_alpha_mul * near_fade * far_fade, 0.0, 0.94);
}
"""

const STORMY_OCEAN_SHADER := """
shader_type spatial;
render_mode specular_schlick_ggx;
uniform vec3 deep_col : source_color = vec3(0.010, 0.026, 0.040);
uniform vec3 shallow_col : source_color = vec3(0.034, 0.078, 0.100);
uniform vec3 foam_col : source_color = vec3(0.58, 0.70, 0.78);
uniform vec3 haze_col : source_color = vec3(0.100, 0.160, 0.190);
uniform vec3 sun_dir = vec3(-0.34, 0.30, -0.89);
uniform float world_size = 5600.0;
uniform float lightning_boost = 0.0;

varying vec3 v_world;

vec2 st_grad(vec2 ip) {
	float a = fract(sin(dot(ip, vec2(127.1, 311.7))) * 43758.5453123) * 6.2831853;
	return vec2(cos(a), sin(a));
}

float st_gn(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float n00 = dot(st_grad(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0));
	float n10 = dot(st_grad(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
	float n01 = dot(st_grad(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
	float n11 = dot(st_grad(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
	return mix(mix(n00, n10, u.x), mix(n01, n11, u.x), u.y) * 0.5 + 0.5;
}

float storm_h(vec2 wp, float t) {
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	vec2 p = wp * 0.0095;
	vec2 warp = vec2(st_gn(p * 0.55 + vec2(t * 0.08, -t * 0.05)), st_gn(p * 0.55 + vec2(-t * 0.06, t * 0.07) + vec2(9.2, 4.7)));
	p += (warp - 0.5) * 1.4;
	float h = 0.0;
	float amp = 0.52;
	for (int i = 0; i < 4; i++) {
		h += amp * st_gn(p + vec2(t * (0.20 + float(i) * 0.09), -t * 0.14));
		p = rot * p * 2.07 + vec2(11.3, -7.1);
		amp *= 0.48;
	}
	return h;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 wp = v_world.xz;
	float t = TIME * 0.85;
	float cam_dist = length(CAMERA_POSITION_WORLD.xz - wp);
	float atten = exp(-cam_dist * 0.00085);

	float h0 = storm_h(wp, t);
	float hx = storm_h(wp + vec2(3.6, 0.0), t);
	float hz = storm_h(wp + vec2(0.0, 3.6), t);
	vec3 wave_n = normalize(vec3((h0 - hx) * 4.4 * atten, 1.0, (h0 - hz) * 4.4 * atten));
	NORMAL = normalize((VIEW_MATRIX * vec4(wave_n, 0.0)).xyz);

	float crest = clamp((h0 - 0.48) * 2.2, -1.0, 1.0);
	float foam = smoothstep(0.56, 0.78, h0) * atten;
	vec3 base = mix(deep_col, shallow_col, smoothstep(0.28, 0.68, h0));
	base = mix(base, foam_col, foam * 0.42);

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float spec = pow(max(dot(wave_n, half_v), 0.0), 110.0) * (1.7 + lightning_boost * 2.4);
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), 14.0) * (0.28 + lightning_boost * 0.35);
	float fres = pow(1.0 - max(dot(wave_n, view_w), 0.0), 3.2);
	base = mix(base, haze_col * (1.0 + lightning_boost * 0.45), fres * 0.56) + vec3(0.76, 0.88, 1.0) * (spec + spec_broad);

	float exp_fog = 1.0 - exp(-cam_dist * 0.00058);
	ALBEDO = mix(base, haze_col, clamp(exp_fog, 0.0, 0.99));
	METALLIC = 0.08;
	ROUGHNESS = 0.14 + foam * 0.52;
	SPECULAR = 0.72;
}
"""

const SMOKE_COLUMN_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 smoke_dark : source_color = vec3(0.14, 0.12, 0.10);
uniform vec3 smoke_lit : source_color = vec3(0.46, 0.36, 0.24);
uniform vec3 fire_col : source_color = vec3(1.0, 0.52, 0.14);

float sc_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float sc_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(sc_h21(i), sc_h21(i + vec2(1.0, 0.0)), f.x),
	           mix(sc_h21(i + vec2(0.0, 1.0)), sc_h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

float sc_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	for (int i = 0; i < 4; i++) {
		v += a * sc_n2(p);
		p = p * 2.05 + vec2(3.7, -2.1);
		a *= 0.48;
	}
	return v;
}

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float across = abs(UV.x * 2.0 - 1.0);
	float t = TIME * 0.16;
	float n1 = sc_fbm(vec2(UV.x * 3.8 + sin(along * 4.0) * 0.35, along * 4.5 - t));
	float n2 = sc_fbm(vec2(UV.x * 7.2 - n1 * 0.4, along * 9.0 - t * 1.45));
	float billow = n1 * 0.62 + n2 * 0.38;
	float edge_w = mix(0.32, 0.92, pow(along, 0.68));
	float side = 1.0 - smoothstep(edge_w * 0.12, edge_w, across + (billow - 0.5) * 0.52);
	float base_in = smoothstep(0.0, 0.07, along);
	float top_out = 1.0 - smoothstep(0.45, 0.98, along);
	float dens = side * base_in * top_out * (0.48 + billow * 0.72);
	if (dens < 0.025) discard;
	float heat = (1.0 - smoothstep(0.0, 0.24, along)) * (0.55 + n2 * 0.45);
	vec3 base_c = mix(smoke_dark, smoke_lit, clamp(billow * 0.85 + along * 0.35, 0.0, 1.0));
	vec3 col = mix(base_c, fire_col * 2.6, clamp(heat * (1.0 - across * 0.65), 0.0, 1.0));
	ALBEDO = col;
	ALPHA = clamp(dens * 0.72, 0.0, 0.76);
}
"""

const TROPICAL_OCEAN_SHADER := """
shader_type spatial;
render_mode specular_schlick_ggx;
uniform vec3 deep_col : source_color = vec3(0.01, 0.18, 0.34);
uniform vec3 shallow_col : source_color = vec3(0.05, 0.58, 0.64);
uniform vec3 foam_col : source_color = vec3(0.92, 0.97, 1.0);
uniform vec3 haze_col : source_color = vec3(0.62, 0.86, 0.96);
uniform vec3 sun_dir = vec3(-0.32, 0.44, -0.84);
uniform float world_size = 5600.0;

varying vec3 v_world;

vec2 tr_grad(vec2 ip) {
	float a = fract(sin(dot(ip, vec2(127.1, 311.7))) * 43758.5453123) * 6.2831853;
	return vec2(cos(a), sin(a));
}

float tr_gn(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float n00 = dot(tr_grad(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0));
	float n10 = dot(tr_grad(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
	float n01 = dot(tr_grad(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
	float n11 = dot(tr_grad(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
	return mix(mix(n00, n10, u.x), mix(n01, n11, u.x), u.y) * 0.5 + 0.5;
}

float wave_h(vec2 wp) {
	float t = TIME * 0.42;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	vec2 p = wp * 0.011;
	vec2 warp = vec2(tr_gn(p * 0.6 + vec2(t * 0.12, -t * 0.09)), tr_gn(p * 0.6 + vec2(-t * 0.08, t * 0.11) + vec2(5.1, 8.3)));
	p += (warp - 0.5) * 1.1;
	float h = 0.0;
	float amp = 0.52;
	for (int i = 0; i < 4; i++) {
		h += amp * tr_gn(p + vec2(t * (0.22 + float(i) * 0.08), -t * 0.16));
		p = rot * p * 2.09 + vec2(7.3, -4.9);
		amp *= 0.46;
	}
	return h;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 wp = v_world.xz;
	float cam_dist = length(CAMERA_POSITION_WORLD.xz - wp);
	float atten = exp(-cam_dist * 0.00095);

	float r = length(wp);
	float isl = clamp(1.0 - r / (world_size * 0.235), 0.0, 1.0);
	float atoll = clamp(1.0 - abs(r - world_size * 0.30) / (world_size * 0.105), 0.0, 1.0);
	float reef = clamp(isl * 1.25 + atoll * 0.95, 0.0, 1.0);

	float h0 = wave_h(wp);
	float hx = wave_h(wp + vec2(3.2, 0.0));
	float hz = wave_h(wp + vec2(0.0, 3.2));
	vec3 wave_n = normalize(vec3((h0 - hx) * 2.8 * atten, 1.0, (h0 - hz) * 2.8 * atten));
	NORMAL = normalize((VIEW_MATRIX * vec4(wave_n, 0.0)).xyz);

	float foam_n = tr_gn(wp * 0.025 + vec2(TIME * 0.14, -TIME * 0.11));
	float foam = smoothstep(0.66, 0.90, reef + foam_n * 0.16) * (1.0 - smoothstep(0.92, 0.99, reef));

	vec3 base = mix(deep_col, shallow_col, smoothstep(0.12, 0.72, reef));
	base = mix(base, foam_col, foam * 0.85);

	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world);
	vec3 ld = normalize(sun_dir);
	vec3 half_v = normalize(ld + view_w);
	float spec = pow(max(dot(wave_n, half_v), 0.0), 160.0) * 3.8;
	float spec_broad = pow(max(dot(wave_n, half_v), 0.0), 18.0) * 0.32;
	float fres = pow(1.0 - max(dot(wave_n, view_w), 0.0), 3.6);
	base = mix(base, haze_col, fres * 0.45) + vec3(1.0, 0.94, 0.78) * (spec + spec_broad);

	float far_fade = smoothstep(900.0, 3800.0, cam_dist);
	ALBEDO = mix(base, haze_col, far_fade * 0.96);
	METALLIC = 0.12;
	ROUGHNESS = 0.08 + foam * 0.65;
	SPECULAR = 0.82;
}
"""

const SKY_CONTRAIL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 smoke_col : source_color = vec3(0.82, 0.68, 0.56);
uniform vec3 ember_col : source_color = vec3(1.0, 0.52, 0.18);
uniform vec3 haze_col : source_color = vec3(0.88, 0.76, 0.62);

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	// Flip UV.y so 0.0 is the falling bottom tip (hot wreck) and 1.0 is the trailing upper smoke plume
	float along = 1.0 - clamp(UV.y, 0.0, 1.0);
	float across = abs(UV.x * 2.0 - 1.0);
	float wob_lo = n2(vec2(along * 9.0 - TIME * 0.08, 2.7));
	float wob_hi = n2(vec2(along * 26.0 - TIME * 0.14, 7.1));
	float wob_x = n2(vec2(UV.x * 6.5, along * 14.0 + 3.4));
	float wob = wob_lo * 0.55 + wob_hi * 0.45;
	// Narrow bright ember head expanding smoothly into billowing wispy smoke behind it
	float width_fac = mix(0.12, 0.96, pow(along, 0.62));
	float side_in = across + (wob - 0.5) * 0.44 + (wob_x - 0.5) * 0.22;
	float side = 1.0 - smoothstep(width_fac * 0.08, width_fac, side_in);
	float head_in = smoothstep(0.0, 0.025, along);
	float tail_out = 1.0 - smoothstep(0.36, 1.0, along);
	float smoke_m = side * head_in * tail_out * (0.30 + wob * 0.58) * (0.62 + wob_x * 0.52);
	float ember = (1.0 - smoothstep(0.0, 0.085, along)) * (1.0 - smoothstep(0.0, 0.22, across));
	float core_streak = (1.0 - smoothstep(0.0, 0.28, along)) * (1.0 - smoothstep(0.0, 0.14, across)) * (0.35 + wob_hi * 0.65);
	float alpha = clamp(smoke_m * 0.62, 0.0, 0.58);
	if (alpha < 0.01 && ember < 0.02) discard;
	vec3 col = mix(smoke_col, haze_col, clamp(along * 0.72 + 0.12, 0.0, 1.0));
	col += ember_col * (ember * 3.8 + core_streak * 0.55);
	col += vec3(1.0, 0.92, 0.78) * (ember * ember * 2.2);
	ALBEDO = col;
	ALPHA = clamp(max(alpha, ember * 0.92), 0.0, 0.92);
}
"""

const SKYBOX_CAP_ATMO_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled, fog_disabled;

uniform sampler2D base_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float has_base_tex = 0.0;
uniform vec3 base_col : source_color = vec3(0.72, 0.75, 0.80);
uniform sampler2D hull_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D hull_norm : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float tri_scale = 0.0045;
uniform vec3 sun_dir = vec3(-0.48, 0.24, -0.84);
uniform vec3 sun_col : source_color = vec3(1.0, 0.90, 0.68);
uniform vec3 haze_low_col : source_color = vec3(1.0, 0.78, 0.50);
uniform vec3 haze_high_col : source_color = vec3(0.86, 0.64, 0.58);
uniform float atmo_density = 0.00028;
uniform float min_fade = 0.38;
uniform float max_fade = 0.80;
uniform float mie_gain = 0.44;
uniform float detail_blend = 0.28;

varying vec3 v_world_pos;
varying vec3 v_world_norm;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_norm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 wn = normalize(v_world_norm);
	vec3 tw = pow(abs(wn), vec3(4.0));
	tw /= max(0.0001, tw.x + tw.y + tw.z);
	vec2 uvx = v_world_pos.zy * tri_scale;
	vec2 uvy = v_world_pos.xz * tri_scale;
	vec2 uvz = v_world_pos.xy * tri_scale;
	vec3 h_alb = texture(hull_tex, uvx).rgb * tw.x + texture(hull_tex, uvy).rgb * tw.y + texture(hull_tex, uvz).rgb * tw.z;
	vec3 h_nrm = texture(hull_norm, uvx).rgb * tw.x + texture(hull_norm, uvy).rgb * tw.y + texture(hull_norm, uvz).rgb * tw.z;
	float panel_bump = (h_nrm.x - 0.5) * 0.45 + (h_nrm.y - 0.5) * 0.45;

	vec3 alb = base_col;
	if (has_base_tex > 0.5) {
		alb = texture(base_tex, UV).rgb * base_col;
	}
	alb = mix(alb, h_alb, detail_blend);
	float alb_luma = dot(alb, vec3(0.299, 0.587, 0.114));
	alb = mix(vec3(alb_luma), alb, 0.68);

	vec3 l_dir = normalize(sun_dir);
	vec3 to_cam = CAMERA_POSITION_WORLD - v_world_pos;
	float dist = length(to_cam);
	vec3 view_dir = to_cam / max(0.001, dist);
	vec3 ray_dir = -view_dir;

	float ndotl = smoothstep(-0.35, 0.85, dot(wn, l_dir) + panel_bump * 0.40);
	float sky_up = clamp(wn.y * 0.5 + 0.5, 0.0, 1.0);
	vec3 sky_bounce = mix(haze_low_col * 0.40, haze_high_col * 0.50, sky_up);
	float rim = pow(max(0.0001, clamp(1.0 - abs(dot(wn, view_dir)), 0.0, 1.0)), 2.2) * smoothstep(-0.2, 0.9, dot(ray_dir, l_dir));
	vec3 lit_ship = alb * (sky_bounce * 0.30 + sun_col * (0.04 + 1.08 * ndotl)) + sun_col * rim * 0.18;

	float elev = clamp((ray_dir.y - 0.12) / 0.38, 0.0, 1.0);
	vec3 sky_haze = mix(haze_low_col, haze_high_col, elev);
	float sun_align = clamp(dot(ray_dir, l_dir), 0.0, 1.0);
	sky_haze += sun_col * pow(sun_align, 4.0) * mie_gain;

	float raw_fade = 1.0 - exp(-max(0.0, dist - 1000.0) * atmo_density);
	float fade = clamp(max(raw_fade, min_fade), 0.0, max_fade);
	ALBEDO = mix(lit_ship, sky_haze * 0.94, fade);
}
"""

const MISSILE_SMOKE_RIBBON_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

float m_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float m_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(m_h21(i), m_h21(i + vec2(1.0, 0.0)), f.x),
	           mix(m_h21(i + vec2(0.0, 1.0)), m_h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float across = abs(UV.x * 2.0 - 1.0);
	float n_lo = m_n2(vec2(along * 9.0 - TIME * 0.10, 3.1));
	float n_hi = m_n2(vec2(along * 24.0 - TIME * 0.18, UV.x * 6.0 + 7.7));
	float billow = n_lo * 0.56 + n_hi * 0.44;
	float edge = 1.0 - smoothstep(0.06, 0.88, across + (billow - 0.5) * 0.58);
	float erode = smoothstep(0.18, 0.68, billow + (1.0 - along) * 0.28);
	float head_in = smoothstep(0.0, 0.08, along);
	float tail_out = 1.0 - smoothstep(0.42, 1.0, along);
	float smoke_a = edge * erode * head_in * tail_out * 0.34;
	float hot_tip = (1.0 - smoothstep(0.0, 0.06, along)) * (1.0 - smoothstep(0.0, 0.34, across));
	if (smoke_a < 0.01 && hot_tip < 0.02) discard;
	vec3 smoke_c = mix(vec3(0.76, 0.62, 0.46), vec3(0.48, 0.34, 0.22), along * 0.68);
	vec3 tip_c = vec3(1.0, 0.78, 0.42) * 2.2;
	ALBEDO = smoke_c + tip_c * hot_tip;
	ALPHA = clamp(max(smoke_a, hot_tip * 0.72), 0.0, 0.68);
}
"""

const SMOKE_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D puff_tex : source_color, filter_linear_mipmap, repeat_disable;

void vertex() {
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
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
	vec4 tex = texture(puff_tex, clamp(UV, vec2(0.01), vec2(0.99)));
	if (tex.a < 0.02) discard;
	ALBEDO = COLOR.rgb * tex.rgb;
	ALPHA = clamp(COLOR.a * tex.a, 0.0, 0.92);
}
"""

const VOLUMETRIC_BILLOW_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 dark_col : source_color = vec3(0.10, 0.095, 0.09);
uniform vec3 ember_col : source_color = vec3(1.0, 0.44, 0.10);
uniform vec3 wind_dir = vec3(0.94, 0.0, 0.33);
uniform float mobile_mode = 0.0;

varying float v_t;
varying float v_seed;
varying float v_alpha_w;
varying vec3 v_world;

void vertex() {
	v_t = INSTANCE_CUSTOM.x;
	v_seed = INSTANCE_CUSTOM.y * 37.0;
	float rot_init = INSTANCE_CUSTOM.z * 6.2831853;
	v_alpha_w = INSTANCE_CUSTOM.w;

	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);

	vec3 w_n = normalize(length(wind_dir) > 0.001 ? wind_dir : vec3(1.0, 0.0, 0.35));
	vec3 w_up = abs(w_n.y) > 0.95 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 w_perp = normalize(cross(w_up, w_n));
	float sway_amp = (0.08 + v_t * 0.26) * sx;
	float sway_lat = sin(TIME * 0.62 + v_seed * 1.43 + v_t * 3.6) * sway_amp;
	float sway_dw = cos(TIME * 0.44 + v_seed * 2.17 - v_t * 2.8) * sway_amp * 0.78;
	float rise_bob = sin(TIME * 0.88 + v_seed * 2.91 + v_t * 4.2) * sx * (0.04 + v_t * 0.07);
	inst_pos += w_n * sway_dw + w_perp * sway_lat + vec3(0.0, rise_bob, 0.0);

	float rot_dir = fract(v_seed * 0.37) > 0.5 ? 1.0 : -1.0;
	float rot_a = rot_init + TIME * (0.14 + v_t * 0.12) * rot_dir;

	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);

	float c = cos(rot_a);
	float s = sin(rot_a);
	vec3 r_rot = (right_w * c + up_w * s) * sx;
	vec3 u_rot = (-right_w * s + up_w * c) * sy;
	mat4 bm = mat4(
		vec4(r_rot, 0.0),
		vec4(u_rot, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
	v_world = inst_pos + r_rot * VERTEX.x + u_rot * VERTEX.y;
}

float vb_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float vb_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(vb_h21(i), vb_h21(i + vec2(1.0, 0.0)), f.x),
		mix(vb_h21(i + vec2(0.0, 1.0)), vb_h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

float vb_fbm(vec2 p, float is_mob) {
	float v = 0.0;
	float a = 0.54;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	v += a * vb_n2(p);
	p = rot * p * 2.04 + vec2(1.7, -1.3);
	a *= 0.50;
	v += a * vb_n2(p);
	if (is_mob < 0.5) {
		p = rot * p * 2.06 + vec2(-1.2, 2.1);
		a *= 0.50;
		v += a * vb_n2(p);
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.995) {
		discard;
	}
	vec2 flow = vec2(v_seed * 1.13 + TIME * 0.11, -TIME * 0.36 + v_seed * 0.79);
	float n1 = vb_fbm(p * 2.35 + flow, mobile_mode);
	float n2 = vb_fbm(p * 4.55 - flow * 1.28 + vec2(3.17, -2.41), mobile_mode);

	float radial = pow(1.0 - smoothstep(0.14, 1.0, r), 1.6);
	float outer_guard = 1.0 - smoothstep(0.66, 1.0, r);
	float billow = clamp(0.34 + n1 * 0.74 + n2 * 0.28, 0.0, 1.32);
	float cam_fade = smoothstep(14.0, 56.0, length(CAMERA_POSITION_WORLD - v_world));
	float top_feather = 1.0 - smoothstep(0.68, 1.0, v_t) * 0.52;
	float base_feather = 0.68 + 0.32 * smoothstep(0.0, 0.08, v_t);
	float alpha_final = clamp(radial * billow * outer_guard * 1.30, 0.0, 1.0) * v_alpha_w * top_feather * base_feather * cam_fade;
	if (alpha_final < 0.012) {
		discard;
	}

	float lobe_lit = clamp((-p.y * 0.32 + 0.44) + n1 * 0.42 + (n2 - 0.5) * 0.24, 0.0, 1.0);
	vec3 smoke_lo = dark_col * 0.56;
	vec3 smoke_hi = mix(dark_col * 1.52 + vec3(0.05, 0.045, 0.04), dark_col * 1.18 + vec3(0.03, 0.028, 0.028), v_t);
	vec3 col = mix(smoke_lo, smoke_hi, lobe_lit);

	float ember_h = 1.0 - smoothstep(0.0, 0.22, v_t);
	float ember_core = pow(clamp(1.0 - r * 0.92, 0.0, 1.0), 1.45) * (0.48 + 0.72 * n2) * clamp(-p.y * 0.35 + 0.65, 0.2, 1.0);
	float ember_k = clamp(ember_h * ember_core * 0.92, 0.0, 0.88);
	col = mix(col, ember_col * 2.15, ember_k);

	ALBEDO = col;
	ALPHA = clamp(alpha_final * 0.84, 0.0, 0.84);
}
"""

const AAA_TERRAIN_SHADER := """
shader_type spatial;
render_mode diffuse_burley, specular_schlick_ggx;

uniform int biome_id = 0;
uniform vec3 base_col : source_color = vec3(0.80, 0.64, 0.42);
uniform vec3 cliff_col : source_color = vec3(0.46, 0.34, 0.22);
uniform vec3 accent_col : source_color = vec3(0.0, 0.0, 0.0);
uniform vec3 ambient_col : source_color = vec3(0.24, 0.28, 0.34);
uniform vec3 haze_col : source_color = vec3(0.84, 0.76, 0.62);
uniform float detail_scale = 0.008;
uniform float haze_strength = 0.28;
uniform float haze_start = 950.0;
uniform float haze_end = 4200.0;
uniform float waterline_y = -165.0;
uniform float use_local_y = 0.0;
uniform float mobile_mode = 0.0;

varying vec3 v_world;
varying vec3 v_world_n;
varying float v_local_y;

float at_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float at_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(at_h21(i), at_h21(i + vec2(1.0, 0.0)), f.x),
		mix(at_h21(i + vec2(0.0, 1.0)), at_h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

float at_height(vec2 wp, float wy, float sc, int bid) {
	mat2 r1 = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	mat2 r2 = mat2(vec2(0.54, -0.84), vec2(0.84, 0.54));
	mat2 r3 = mat2(vec2(-0.72, 0.69), vec2(-0.69, -0.72));

	vec2 p1 = (r1 * wp) * sc + vec2(2.31, -4.17);
	float n1 = at_n2(p1);
	vec2 p2 = (r2 * wp) * (sc * 2.85) + vec2(n1 * 0.72 - 5.13, -n1 * 0.58 + 3.71);
	float n2 = at_n2(p2);
	float h = n1 * 0.56 + n2 * 0.30;

	if (bid == 0) {
		// Desert: sharp wind-carved asymmetric barchan sand ripples + cross-wind trains
		vec2 w_uv = (r1 * wp) * (sc * 6.8);
		float warp = (n1 - 0.5) * 2.2 + (n2 - 0.5) * 0.65;
		float ph1 = fract(w_uv.x * 1.15 + w_uv.y * 0.22 + warp);
		float rip1 = smoothstep(0.0, 0.74, ph1) * (1.0 - smoothstep(0.74, 1.0, ph1));
		float ph2 = fract(w_uv.x * 2.75 - w_uv.y * 0.65 + warp * 1.6);
		float rip2 = smoothstep(0.0, 0.70, ph2) * (1.0 - smoothstep(0.70, 1.0, ph2));
		h = h * 0.42 + rip1 * 0.42 + rip2 * 0.16;
	} else if (bid == 1 || bid == 3) {
		// Obsidian / Volcanic: fractured ridged basalt crags + micro vitrified facets
		vec2 p3 = (r3 * wp) * (sc * 7.8) + vec2(n2 * 0.55, n1 * 0.45);
		float n3 = at_n2(p3);
		float ridge = 1.0 - abs(n2 * 2.0 - 1.0);
		h = n1 * 0.44 + n2 * 0.24 + ridge * 0.20 + n3 * 0.12;
	} else if (bid == 2) {
		// Snow: wind-scoured sastrugi snowdrifts + carved ice strata
		vec2 s_uv = (r1 * wp) * (sc * 3.8);
		float ph = fract(s_uv.x * 0.85 + s_uv.y * 0.30 + (n1 - 0.5) * 1.85);
		float drift = smoothstep(0.0, 0.66, ph) * (1.0 - smoothstep(0.66, 1.0, ph));
		float n3 = at_n2((r3 * wp) * (sc * 9.5) + vec2(n1 * 0.8, -n2 * 0.6));
		h = n1 * 0.46 + drift * 0.36 + n3 * 0.18;
	} else if (bid == 6) {
		// Canyon: stepped horizontal sedimentary sandstone benches + rocky talus
		float strata_p = wy * (sc * 15.0) + n1 * 2.4 + n2 * 0.65;
		float ledge = fract(strata_p);
		float step_h = smoothstep(0.0, 0.28, ledge) * (1.0 - smoothstep(0.72, 1.0, ledge));
		float n3 = at_n2((r3 * wp) * (sc * 7.2) + vec2(n1 * 0.6, n2 * 0.5));
		h = n1 * 0.40 + n2 * 0.22 + step_h * 0.24 + n3 * 0.14;
	} else if (bid == 7) {
		// Urban: multi-scale orthogonal megastructure deck plates & recessed trench channels
		vec2 g1 = wp * (sc * 4.5);
		vec2 f1 = abs(fract(g1) - 0.5) * 2.0;
		float seam1 = 1.0 - smoothstep(0.84, 0.96, max(f1.x, f1.y));
		vec2 g2 = wp * (sc * 13.5);
		vec2 f2 = abs(fract(g2) - 0.5) * 2.0;
		float seam2 = 1.0 - smoothstep(0.86, 0.97, max(f2.x, f2.y));
		float plate_h = at_h21(floor(g1)) * 0.36;
		float sub_h = at_h21(floor(g2)) * 0.22;
		h = seam1 * (0.42 + plate_h) + seam2 * (0.14 + sub_h) * seam1;
	} else {
		// Tropical (4), Umbara (5), Ocean Bed / Swamp (8): organic multi-scale eroded terrain
		vec2 p3 = (r3 * wp) * (sc * 7.4) + vec2(n2 * 0.62, -n1 * 0.48);
		float n3 = at_n2(p3);
		float crag = 1.0 - abs(n2 * 2.0 - 1.0);
		h = n1 * 0.46 + n2 * 0.26 + crag * 0.12 + n3 * 0.16;
	}
	return h;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_local_y = VERTEX.y;
}

void fragment() {
	vec2 wp = v_world.xz;
	float wy = mix(v_world.y, v_local_y, use_local_y);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	float norm_atten = exp(-cam_d * 0.00048);
	float sc = max(0.0005, detail_scale);
	float base_eps = clamp(0.006 / sc, 0.25, 1.5);
	float eps = clamp(base_eps + cam_d * 0.0012, base_eps, base_eps * 5.0);

	float h0 = at_height(wp, wy, sc, biome_id);
	float hx = at_height(wp + vec2(eps, 0.0), wy, sc, biome_id);
	float hz = at_height(wp + vec2(0.0, eps), wy, sc, biome_id);

	vec3 base_wn = normalize(v_world_n);
	float slope = clamp(1.0 - abs(base_wn.y), 0.0, 1.0);

	// Steep-cliff horizontal strata perturbation so vertical faces stay sharp without UV stretching
	float strata_v0 = at_n2(vec2(wy * sc * 18.0 + h0 * 1.4, (wp.x + wp.y) * sc * 0.85));
	float strata_v1 = strata_v0;
	if (slope > 0.16) {
		strata_v1 = at_n2(vec2((wy + eps) * sc * 18.0 + h0 * 1.4, (wp.x + wp.y) * sc * 0.85));
	}
	float bump_gain = (biome_id == 0) ? 2.55 : ((biome_id == 2) ? 1.85 : ((biome_id == 7) ? 2.80 : 2.35));
	vec3 grad_xz = vec3((h0 - hx) * bump_gain, 0.0, (h0 - hz) * bump_gain);
	vec3 up_tan = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
	float up_len = length(up_tan);
	vec3 cliff_bump = (up_len > 0.01 ? (up_tan / up_len) : vec3(0.0)) * ((strata_v0 - strata_v1) * 2.1 * smoothstep(0.18, 0.55, slope));
	vec3 tangent_n = grad_xz - base_wn * dot(grad_xz, base_wn) + cliff_bump;
	vec3 world_n = normalize(base_wn + tangent_n * norm_atten);
	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

	mat2 rot_m = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	float macro = at_n2((rot_m * wp) * (sc * 0.42) + vec2(3.7, -6.1));
	float micro = at_n2((rot_m * wp) * (sc * 14.0) + vec2(h0 * 1.5, -macro * 1.3));
	float crevice_ao = mix(0.68, 1.06, smoothstep(0.14, 0.72, h0));
	float cliff_blend = smoothstep(0.20, 0.56, slope + (macro - 0.5) * 0.16);

	vec3 alb = mix(base_col, cliff_col, cliff_blend);
	vec3 em = vec3(0.0);
	float rough = 0.82;
	float metal = 0.04;
	float spec = 0.45;
	float accent_lum = dot(accent_col, vec3(0.299, 0.587, 0.114));

	if (biome_id == 0) {
		// Desert: asymmetric wind-carved barchan ripples + sunlit crests + cooler slip-faces + scree slopes
		vec2 w_uv = (rot_m * wp) * (sc * 6.8);
		float warp = (macro - 0.5) * 2.4 + (h0 - 0.5) * 0.6;
		float ph = fract(w_uv.x * 1.15 + w_uv.y * 0.22 + warp);
		float crest = smoothstep(0.42, 0.74, ph) * (1.0 - smoothstep(0.74, 0.94, ph));
		float slip_face = smoothstep(0.72, 0.96, ph);
		vec3 sand_crest = base_col * vec3(1.13, 1.09, 1.02);
		vec3 sand_shadow = base_col * vec3(0.72, 0.68, 0.70);
		vec3 sand = mix(base_col * (0.90 + 0.18 * macro), sand_crest, crest * 0.72);
		sand = mix(sand, sand_shadow, slip_face * 0.52);
		float streak = at_n2(vec2(w_uv.x * 0.55, w_uv.y * 3.8 + macro * 1.6));
		sand *= (0.92 + 0.14 * streak + (micro - 0.5) * 0.10);
		float scree_m = smoothstep(0.24, 0.58, slope + (macro - 0.5) * 0.22);
		vec3 scree = cliff_col * (0.76 + 0.42 * h0) * (0.88 + 0.24 * micro);
		alb = mix(sand, scree, scree_m);
		float sparkle = smoothstep(0.84, 0.97, micro * (0.65 + 0.35 * crest)) * (1.0 - scree_m) * norm_atten;
		rough = mix(0.80, 0.92, scree_m) - sparkle * 0.34;
		metal = 0.03;
		spec = 0.48 + sparkle * 0.35;
	} else if (biome_id == 1) {
		// Obsidian: glossy vitrified beskar-obsidian flats + fractured basalt scree + molten fissures
		float glass_patch = smoothstep(0.42, 0.78, h0 * 0.56 + macro * 0.44) * (1.0 - smoothstep(0.16, 0.48, slope));
		vec3 obs_flat = mix(base_col * 0.58, base_col * 1.28, clamp(h0 * 0.76 + micro * 0.28, 0.0, 1.0));
		obs_flat = mix(obs_flat, base_col * vec3(1.38, 1.44, 1.54), glass_patch * 0.36);
		vec3 basalt_scree = cliff_col * (0.68 + 0.48 * strata_v0) * (0.84 + 0.30 * micro);
		alb = mix(obs_flat, basalt_scree, cliff_blend);
		rough = mix(mix(0.46, 0.30, glass_patch), 0.82, cliff_blend);
		metal = mix(mix(0.14, 0.24, glass_patch), 0.06, cliff_blend);
		spec = mix(0.70, 0.42, cliff_blend);
		if (accent_lum > 0.005) {
			vec2 fw = (rot_m * wp) * (sc * 1.06) + vec2(at_n2(wp * (sc * 2.4)) - 0.5, at_n2(wp * (sc * 2.4) + vec2(7.3, -4.2)) - 0.5) * 0.72;
			float r1 = 1.0 - abs(at_n2(fw) * 2.0 - 1.0);
			float r2 = (mobile_mode < 0.5) ? (1.0 - abs(at_n2(fw * 2.35 + vec2(4.7, -3.1)) * 2.0 - 1.0)) : r1;
			float patch_m = smoothstep(0.44, 0.78, at_n2(wp * (sc * 0.34) + vec2(11.2, 5.8)));
			float flat_k = 1.0 - smoothstep(0.24, 0.58, slope);
			float seam_raw = pow(max(0.0001, clamp(r1 * 0.66 + r2 * 0.34, 0.0, 1.0)), 14.0) * (0.28 + 0.72 * patch_m) * (0.25 + 0.75 * flat_k);
			float seam_mask = smoothstep(0.20, 0.84, seam_raw);
			float pulse = 0.86 + 0.14 * sin(TIME * 1.6 + macro * 9.0);
			alb = mix(alb, accent_col * 0.22, seam_mask * 0.72);
			em = accent_col * seam_mask * 2.35 * pulse;
		}
	} else if (biome_id == 2) {
		// Snow: glinting ice strata + wind-scoured snowdrifts + blue shadow valleys + dark granite crags
		float valley = 1.0 - smoothstep(0.22, 0.74, h0);
		vec3 snow_shadow = base_col * vec3(0.70, 0.82, 1.04);
		vec3 snow_lit = base_col * vec3(1.05, 1.06, 1.08);
		vec3 snow_c = mix(snow_lit, snow_shadow, valley * 0.55);
		snow_c *= (0.94 + 0.12 * macro);
		float ice_band = smoothstep(0.58, 0.86, strata_v0 * 0.55 + macro * 0.45);
		if (accent_lum > 0.005) {
			snow_c = mix(snow_c, accent_col * 1.04, ice_band * 0.24);
		}
		float rock_m = smoothstep(0.18, 0.48, slope + (macro - 0.5) * 0.18);
		vec3 granite = cliff_col * (0.68 + 0.52 * strata_v0) * (0.86 + 0.26 * micro);
		float frost = smoothstep(0.56, 0.86, strata_v0) * (1.0 - smoothstep(0.42, 0.76, slope));
		granite = mix(granite, base_col * 0.92, frost * 0.45);
		alb = mix(snow_c, granite, rock_m);
		float sparkle = smoothstep(0.86, 0.98, micro * (0.70 + 0.30 * (1.0 - valley))) * (1.0 - rock_m) * norm_atten;
		rough = mix(mix(0.46, 0.28, ice_band), 0.84, rock_m) - sparkle * 0.18;
		metal = mix(0.05, 0.08, rock_m);
		spec = mix(0.62 + sparkle * 0.36, 0.42, rock_m);
	} else if (biome_id == 3) {
		// Volcanic: charred columnar basalt crust + glowing branching magma rivers/cracks in valleys
		vec3 crust = mix(base_col * 0.62, base_col * 1.24, clamp(h0 * 0.78 + micro * 0.24, 0.0, 1.0));
		vec3 ridge = cliff_col * (0.72 + 0.46 * strata_v0) * (0.86 + 0.28 * micro);
		alb = mix(crust, ridge, cliff_blend);
		rough = mix(0.76, 0.88, cliff_blend);
		metal = mix(0.10, 0.06, cliff_blend);
		spec = 0.48;
		if (accent_lum > 0.005) {
			vec2 mw = (rot_m * wp) * (sc * 0.92) + vec2(at_n2(wp * (sc * 2.1)) - 0.5, at_n2(wp * (sc * 2.1) + vec2(5.4, -8.1)) - 0.5) * 0.85;
			float v1 = 1.0 - abs(at_n2(mw) * 2.0 - 1.0);
			float v2 = (mobile_mode < 0.5) ? (1.0 - abs(at_n2(mw * 2.25 + vec2(-3.8, 6.2)) * 2.0 - 1.0)) : v1;
			float valley_m = 1.0 - smoothstep(0.14, 0.44, slope);
			float river = pow(max(0.0001, clamp(v1 * 0.72 + v2 * 0.28, 0.0, 1.0)), 8.5) * valley_m;
			float crack = pow(max(0.0001, clamp(v2, 0.0, 1.0)), 14.0) * (0.45 + 0.55 * valley_m);
			float magma = smoothstep(0.22, 0.80, max(river, crack * 0.85));
			float core = smoothstep(0.62, 0.96, max(river, crack));
			float pulse = 0.88 + 0.12 * sin(TIME * 1.8 + macro * 8.0);
			vec3 hot_col = mix(accent_col, vec3(1.0, 0.86, 0.44), core * 0.55);
			alb = mix(alb, accent_col * 0.25, magma * 0.85);
			em = hot_col * magma * 2.85 * pulse;
			rough = mix(rough, 0.34, magma * 0.65);
		}
	} else if (biome_id == 4) {
		// Tropical: wet coral sand flats near waterline + mossy coastal jungle + weathered limestone cliffs
		float above_w = wy - waterline_y;
		float has_water = smoothstep(-5000.0, -4000.0, waterline_y);
		float beach_k = (1.0 - smoothstep(4.0, 14.5, above_w + (macro - 0.5) * 4.5)) * has_water;
		float wet_k = (1.0 - smoothstep(-1.5, 4.2, above_w + (macro - 0.5) * 1.8)) * has_water;
		vec3 sand_c = (accent_lum > 0.005 ? accent_col : vec3(0.90, 0.83, 0.62)) * (0.90 + 0.16 * h0 + (micro - 0.5) * 0.08);
		sand_c = mix(sand_c, sand_c * vec3(0.64, 0.60, 0.54), wet_k * 0.72);
		vec3 moss_lo = base_col * vec3(0.76, 0.84, 0.72);
		vec3 moss_hi = base_col * vec3(1.18, 1.16, 0.92);
		vec3 foliage_floor = mix(moss_lo, moss_hi, clamp(macro * 0.58 + h0 * 0.42, 0.0, 1.0)) * (0.90 + 0.20 * micro);
		vec3 land = mix(foliage_floor, sand_c, beach_k);
		float lime_m = smoothstep(0.22, 0.54, slope + (macro - 0.5) * 0.14);
		float lime_band = 0.74 + 0.42 * strata_v0;
		vec3 limestone = cliff_col * lime_band * (0.88 + 0.24 * micro);
		alb = mix(land, limestone, lime_m);
		rough = mix(mix(0.84, mix(0.78, 0.24, wet_k), beach_k), 0.86, lime_m);
		metal = 0.03;
		spec = mix(0.42, 0.68, wet_k * (1.0 - lime_m));
	} else if (biome_id == 5) {
		// Umbara: dark wet volcanic slate ground + subtle recessed teal-violet bioluminescent veins/spores
		float wet_p = smoothstep(0.36, 0.76, macro * 0.58 + (1.0 - h0) * 0.42) * (1.0 - cliff_blend);
		vec3 slate = mix(base_col * 0.68, base_col * 1.32, clamp(h0 * 0.72 + micro * 0.28, 0.0, 1.0));
		vec3 ridge = cliff_col * (0.72 + 0.48 * strata_v0) * (0.86 + 0.26 * micro);
		alb = mix(slate, ridge, cliff_blend);
		rough = mix(mix(0.68, 0.36, wet_p), 0.82, cliff_blend);
		metal = mix(0.10, 0.06, cliff_blend);
		spec = mix(0.62, 0.42, cliff_blend);
		if (accent_lum > 0.005) {
			vec2 uw = (rot_m * wp) * (sc * 1.45) + vec2(macro - 0.5, h0 - 0.5) * 0.90;
			float vein = 1.0 - abs(at_n2(uw) * 2.0 - 1.0);
			float recess = 1.0 - smoothstep(0.28, 0.62, h0);
			float vein_m = pow(max(0.0001, clamp(vein, 0.0, 1.0)), 10.0) * recess * (1.0 - cliff_blend * 0.65);
			float spore_n = at_n2((rot_m * wp) * (sc * 16.0) + vec2(3.1, -5.7));
			float spore_m = smoothstep(0.84, 0.96, spore_n) * recess * smoothstep(0.45, 0.80, macro);
			float bio = smoothstep(0.16, 0.78, vein_m * 1.35 + spore_m * 0.75);
			float pulse = 0.82 + 0.18 * sin(TIME * 1.2 + macro * 7.0);
			vec3 bio_col = mix(accent_col, accent_col * vec3(0.74, 0.56, 1.35), smoothstep(0.35, 0.75, macro) * 0.45);
			em = bio_col * bio * 1.45 * pulse;
		}
	} else if (biome_id == 6) {
		// Canyon: layered horizontal sedimentary sandstone strata (red/ochre/terracotta) + scree + mesa flats
		float strata_coord = wy * (sc * 14.0) + macro * 2.8 + h0 * 0.65;
		float band_a = sin(strata_coord * 3.14159265) * 0.5 + 0.5;
		float band_b = at_n2(vec2(strata_coord * 1.35, macro * 2.0));
		vec3 terra = (accent_lum > 0.005) ? accent_col : mix(base_col, cliff_col, 0.55) * vec3(1.16, 0.82, 0.68);
		vec3 rock_strata = mix(cliff_col * 0.78, cliff_col * 1.18, band_a);
		rock_strata = mix(rock_strata, terra, smoothstep(0.46, 0.82, band_b) * 0.58);
		rock_strata *= (0.88 + 0.24 * micro);
		vec3 mesa_flat = base_col * (0.86 + 0.24 * h0 + (micro - 0.5) * 0.12);
		float scree_m = smoothstep(0.16, 0.46, slope + (macro - 0.5) * 0.14);
		alb = mix(mesa_flat, rock_strata, scree_m);
		rough = mix(0.84, 0.90, scree_m);
		metal = 0.03;
		spec = 0.42;
	} else if (biome_id == 7) {
		// Urban: multi-scale megastructure steel/concrete deck plates + trench grids + pinhole windows
		vec2 g1 = wp * (sc * 4.5);
		vec2 f1 = abs(fract(g1) - 0.5) * 2.0;
		float edge1 = smoothstep(0.84, 0.96, max(f1.x, f1.y));
		vec2 g2 = wp * (sc * 13.5);
		vec2 f2 = abs(fract(g2) - 0.5) * 2.0;
		float edge2 = smoothstep(0.86, 0.97, max(f2.x, f2.y));
		float plate_id = at_h21(floor(g1));
		float sub_id = at_h21(floor(g2));
		vec3 deck = base_col * (0.74 + 0.36 * plate_id + 0.16 * sub_id) * (1.0 - edge1 * 0.48 - edge2 * 0.22);
		vec3 trench = cliff_col * (0.64 + 0.38 * strata_v0) * (1.0 - edge2 * 0.35);
		float trench_m = clamp(cliff_blend + edge1 * 0.45, 0.0, 1.0);
		alb = mix(deck, trench, trench_m);
		rough = mix(0.46 + plate_id * 0.24, 0.72, trench_m);
		metal = mix(0.32 + plate_id * 0.22, 0.24, trench_m);
		spec = 0.56;
		if (accent_lum > 0.005) {
			vec2 wg = wp * (sc * 36.0);
			vec2 wf = abs(fract(wg) - 0.5) * 2.0;
			float win_dot = (1.0 - smoothstep(0.24, 0.48, wf.x)) * (1.0 - smoothstep(0.24, 0.48, wf.y));
			float win_id = at_h21(floor(wg));
			float win_on = smoothstep(0.88, 0.96, win_id) * smoothstep(0.38, 0.72, plate_id);
			vec3 win_col = mix(accent_col, vec3(0.46, 0.86, 1.0), smoothstep(0.92, 0.98, win_id) * 0.55);
			em = win_col * win_dot * win_on * 1.85;
		}
	} else {
		// Ocean Bed / Swamp / fallback: dark rocky mineral floor with stratified cliff variation
		float pool_m = smoothstep(0.44, 0.78, macro * 0.55 + (1.0 - h0) * 0.45) * (1.0 - cliff_blend);
		vec3 floor_c = mix(base_col * 0.76, base_col * 1.18, clamp(h0 * 0.74 + micro * 0.26, 0.0, 1.0));
		if (accent_lum > 0.005) {
			floor_c = mix(floor_c, accent_col, pool_m * 0.42);
		}
		vec3 rock_c = cliff_col * (0.72 + 0.46 * strata_v0) * (0.86 + 0.26 * micro);
		alb = mix(floor_c, rock_c, cliff_blend);
		rough = mix(mix(0.78, 0.34, pool_m), 0.86, cliff_blend);
		metal = 0.06;
		spec = mix(0.44, 0.64, pool_m);
	}

	// Crevice AO + subtle sky-ambient lift in deepest shadow folds
	alb = mix(alb * crevice_ao, alb * crevice_ao + ambient_col * 0.06, 1.0 - crevice_ao * 0.5);

	// Smooth long-range aerial perspective haze (near detail stays crisp, horizon integrates cleanly)
	float aerial = smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d) * clamp(haze_strength, 0.0, 0.65);
	ALBEDO = mix(alb, haze_col, aerial);
	EMISSION = em * (1.0 - aerial * 0.65);
	ROUGHNESS = clamp(mix(rough, 0.94, aerial * 0.65), 0.16, 0.96);
	METALLIC = clamp(metal * (1.0 - aerial * 0.55), 0.0, 0.75);
	SPECULAR = clamp(spec * (1.0 - aerial * 0.50), 0.0, 0.95);
}
"""

const DISTANT_ATMO_SHIP_SHADER := """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float has_albedo_tex = 0.0;
uniform vec3 albedo_col : source_color = vec3(0.32, 0.35, 0.40);

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float has_normal_tex = 0.0;
uniform float normal_scale = 0.85;

uniform sampler2D emission_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float has_emission_tex = 0.0;
uniform vec3 emission_col : source_color = vec3(0.86, 0.92, 1.0);
uniform float emission_energy = 1.15;

uniform vec3 atmo_col : source_color = vec3(0.18, 0.16, 0.18);
uniform float haze_strength = 0.52;
uniform float desat = 0.45;
uniform float brightness_mul = 0.68;

varying vec3 v_world;
varying vec3 v_world_n;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 alb = albedo_col;
	if (has_albedo_tex > 0.5) {
		alb *= texture(albedo_tex, UV).rgb;
	}
	float luma = dot(alb, vec3(0.299, 0.587, 0.114));
	alb = mix(vec3(luma), alb, clamp(1.0 - desat, 0.0, 1.0));
	alb *= max(0.0, brightness_mul);

	if (has_normal_tex > 0.5) {
		NORMAL_MAP = texture(normal_tex, UV).rgb;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	vec3 wn = normalize(v_world_n);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	float dist_fade = smoothstep(320.0, 2600.0, cam_d);
	float haze_k = clamp(haze_strength * mix(0.32, 1.0, dist_fade), 0.0, 0.90);

	// Soft underside atmospheric bounce (subtle fiery warmth over volcanic/burning worlds, cool mist over bright/storm skies)
	float underside = smoothstep(0.0, 0.85, clamp(-wn.y, 0.0, 1.0));
	float warm_world = smoothstep(-0.02, 0.08, atmo_col.r - atmo_col.b);
	vec3 under_col = mix(
		atmo_col * vec3(0.92, 1.02, 1.12),
		atmo_col * vec3(1.28, 0.84, 0.56) + vec3(0.032, 0.012, 0.004),
		warm_world
	);
	vec3 haze_tint = mix(atmo_col, under_col, underside * 0.46);

	// Multiplied crisp pinhole window emissions (never floods the hull)
	vec3 win_em = vec3(0.0);
	if (has_emission_tex > 0.5) {
		vec3 em_s = texture(emission_tex, UV).rgb;
		float em_l = dot(em_s, vec3(0.299, 0.587, 0.114));
		float pinhole = smoothstep(0.08, 0.34, em_l);
		win_em = em_s * emission_col * emission_energy * pinhole * (1.0 - haze_k * 0.55);
	}

	ALBEDO = mix(alb, haze_tint, haze_k * 0.36) * (1.0 - haze_k * 0.58);
	EMISSION = haze_tint * (haze_k * 0.56) + win_em;
	METALLIC = 0.04;
	ROUGHNESS = 0.94;
	SPECULAR = 0.0;
}
"""

static var _vol_billow_plume_shader: Shader = null
static var _aaa_terrain_shader: Shader = null
static var _distant_atmo_ship_shader: Shader = null

var _unified_sky_shader: Shader
var _cloud_sea_shader: Shader
var _cloud_sprite_shader: Shader
var _smoke_plume_shader: Shader
var _contrail_shader: Shader
var _ocean_shader: Shader
var _storm_ocean_shader: Shader
var _smoke_column_shader: Shader
var _skybox_cap_atmo_shader: Shader
var _missile_ribbon_shader: Shader
var _puff_tex: ImageTexture = null
var _tex_cache: Dictionary = {}
var _profiles: Dictionary = {}

func _get_puff_tex() -> ImageTexture:
	if _puff_tex != null:
		return _puff_tex
	var sz := 128
	var img := Image.create(sz, sz, false, Image.FORMAT_RGBA8)
	for y in range(sz):
		var fy := (float(y) / float(sz - 1)) * 2.0 - 1.0
		for x in range(sz):
			var fx := (float(x) / float(sz - 1)) * 2.0 - 1.0
			var r := sqrt(fx * fx + fy * fy)
			if r >= 0.98:
				img.set_pixel(x, y, Color(1.0, 1.0, 1.0, 0.0))
				continue
			var n := _fbm(fx * 2.2 + 3.7, fy * 2.2 - 1.9)
			var n2 := _fbm(fx * 4.6 - 1.3, fy * 4.6 + 5.1)
			var base_a := clampf(1.0 - r * 1.05, 0.0, 1.0)
			var rad_f := 1.0 - clampf((r - 0.12) / 0.84, 0.0, 1.0)
			rad_f = rad_f * rad_f * (3.0 - 2.0 * rad_f)
			var dens := clampf((base_a * 1.05 + (n * 0.70 + n2 * 0.30 - 0.34) * 0.92) * rad_f, 0.0, 1.0)
			var alpha := clampf((dens - 0.08) / 0.48, 0.0, 1.0)
			alpha = alpha * alpha * (3.0 - 2.0 * alpha) * rad_f
			var shade := clampf((-fy * 0.46 + 0.60) + (n - 0.5) * 0.34, 0.24, 1.0)
			img.set_pixel(x, y, Color(shade, shade, shade, alpha))
	img.generate_mipmaps()
	_puff_tex = ImageTexture.create_from_image(img)
	return _puff_tex

func _ready() -> void:
	_unified_sky_shader = Shader.new()
	_unified_sky_shader.code = ORBITAL_ATMO_SKY_SHADER
	_cloud_sea_shader = Shader.new()
	_cloud_sea_shader.code = CLOUD_SEA_SHADER
	_cloud_sprite_shader = Shader.new()
	_cloud_sprite_shader.code = CLOUD_SPRITE_SHADER
	_smoke_plume_shader = Shader.new()
	_smoke_plume_shader.code = SMOKE_PLUME_SHADER
	_contrail_shader = Shader.new()
	_contrail_shader.code = SKY_CONTRAIL_SHADER
	_ocean_shader = Shader.new()
	_ocean_shader.code = TROPICAL_OCEAN_SHADER
	_storm_ocean_shader = Shader.new()
	_storm_ocean_shader.code = STORMY_OCEAN_SHADER
	_smoke_column_shader = Shader.new()
	_smoke_column_shader.code = SMOKE_COLUMN_SHADER
	_skybox_cap_atmo_shader = Shader.new()
	_skybox_cap_atmo_shader.code = SKYBOX_CAP_ATMO_SHADER
	_missile_ribbon_shader = Shader.new()
	_missile_ribbon_shader.code = MISSILE_SMOKE_RIBBON_SHADER
	var vp := get_viewport()
	vp.msaa_3d = Viewport.MSAA_2X
	vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA
	RenderingServer.directional_shadow_atlas_set_size(4096, true)

func get_theater_profile(theater: String) -> Dictionary:
	if _profiles.has(theater):
		return _profiles[theater]
	var p := _build_profile(theater)
	_profiles[theater] = p
	return p

func _build_profile(theater: String) -> Dictionary:
	# Base defaults shared by all theaters
	var d: Dictionary = {
		"tex": "res://assets/planets/coruscant_globe.jpg",
		"disc_r": 0.84,
		"planet_dir": Vector3(0.24, -0.40, -0.88).normalized(),
		"planet_ang_rad": 0.62,
		"planet_roll": 0.0,
		"planet_gain": 1.12,
		"planet_limb_gain": 0.65,
		"planet_atmo_col": Color(0.28, 0.78, 1.0),
		"planet_sun_dir": Vector3(-0.65, 0.35, 0.66).normalized(),
		"planet_shield": 0.0,
		"moon_tex": "",
		"moon_dir": Vector3(-0.52, 0.24, -0.82).normalized(),
		"moon_ang_rad": 0.19,
		"moon_disc_r": 0.74,
		"moon_gain": 1.06,
		"moon_atmo_col": Color(0.66, 0.84, 0.96),
		"orbital_start": true,
		"nebula_a": Color(0.05, 0.14, 0.30),
		"nebula_b": Color(0.16, 0.08, 0.24),
		"haze_tint": Color(0.02, 0.06, 0.12),
		"nebula_strength": 0.58,
		"zenith_col": Color(0.06, 0.32, 0.78),
		"mid_col": Color(0.24, 0.58, 0.90),
		"horizon_col": Color(0.76, 0.88, 0.98),
		"ground_col": Color(0.12, 0.36, 0.48),
		"cloud_lit_col": Color(1.0, 0.99, 0.96),
		"cloud_shd_col": Color(0.42, 0.62, 0.80),
		"sun_dir": Vector3(-0.32, 0.44, -0.84),
		"sun_col": Color(1.0, 0.95, 0.82),
		"sun_size": 0.028,
		"sun_gain": 3.3,
		"sun2_dir": Vector3(-0.22, 0.31, -0.92),
		"sun2_col": Color(1.0, 0.64, 0.34),
		"sun2_strength": 0.0,
		"atmo_moon_enabled": 0.0,
		"atmo_moon_dir": Vector3(0.30, 0.34, -0.89).normalized(),
		"atmo_moon_ang": 0.088,
		"atmo_moon_col": Color(0.86, 0.92, 0.98),
		"atmo_moon_alpha": 0.82,
		"atmo_moon2_enabled": 0.0,
		"atmo_moon2_dir": Vector3(0.47, 0.25, -0.84).normalized(),
		"atmo_moon2_ang": 0.044,
		"atmo_moon2_col": Color(0.80, 0.88, 0.96),
		"atmo_moon2_alpha": 0.68,
		"cloud_cover": 0.52,
		"cloud_scale": 2.1,
		"cloud_sharpness": 0.30,
		"deck_density": 0.78,
		"mie_strength": 0.54,
		"sky_gain": 0.88,
		"orb_amb": 0.08,
		"surf_amb": 0.28,
		"orb_exp": 0.99,
		"surf_exp": 0.90,
		"orb_sun_col": Color(1.0, 0.93, 0.82),
		"surf_sun_col": Color(1.0, 0.94, 0.84),
		"orb_sun_e": 4.25,
		"surf_sun_e": 2.80,
		"orb_sun_rot": Vector3(-20.0, -52.0, 0.0),
		"surf_sun_rot": Vector3(-30.0, -44.0, 0.0),
		"orb_fill_col": Color(0.36, 0.74, 1.0),
		"surf_fill_col": Color(0.36, 0.78, 0.96),
		"orb_fill_e": 0.14,
		"surf_fill_e": 0.44,
		"fog_col": Color(0.76, 0.90, 0.98),
		"fog_density": 0.00018,
		"fog_aerial": 0.80,
		"fog_sun_scatter": 0.42,
		"fog_energy": 1.16,
		"fog_height": -55.0,
		"fog_height_density": 0.0024,
		"fog_sky_affect": 0.05,
		"vol_fog_density": 0.00042,
		"vol_fog_albedo": Color(0.76, 0.90, 0.98),
		"vol_fog_aniso": 0.50,
	}

	match theater:
		"hangar":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.32, -0.18, -0.93).normalized()
			d["planet_ang_rad"] = 0.44
			d["planet_gain"] = 1.18
			d["planet_limb_gain"] = 0.48
			d["planet_atmo_col"] = Color(0.34, 0.74, 1.0)
			d["nebula_a"] = Color(0.05, 0.13, 0.28)
			d["nebula_b"] = Color(0.22, 0.10, 0.07)
			d["haze_tint"] = Color(0.16, 0.09, 0.06)
			d["nebula_strength"] = 0.52
			d["orb_amb"] = 0.32
			d["orb_exp"] = 1.04
			d["orb_sun_col"] = Color(1.0, 0.90, 0.78)
			d["orb_sun_e"] = 2.95
			d["orb_sun_rot"] = Vector3(-20.0, -48.0, 0.0)
			d["orb_fill_col"] = Color(0.38, 0.74, 1.0)
			d["orb_fill_e"] = 0.56
		"coruscant":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.08, -0.74, -0.66).normalized()
			d["planet_ang_rad"] = 1.24
			d["planet_roll"] = -0.22
			d["planet_gain"] = 1.25
			d["planet_limb_gain"] = 0.78
			d["planet_atmo_col"] = Color(0.32, 0.74, 1.0)
			d["nebula_a"] = Color(0.06, 0.15, 0.32)
			d["nebula_b"] = Color(0.26, 0.12, 0.09)
			d["haze_tint"] = Color(0.20, 0.12, 0.07)
			d["orb_amb"] = 0.055
			d["orb_exp"] = 0.96
			d["orb_sun_col"] = Color(1.0, 0.90, 0.78)
			d["orb_sun_e"] = 3.65
			d["orb_sun_rot"] = Vector3(-28.0, -44.0, 0.0)
			d["orb_fill_col"] = Color(0.42, 0.74, 1.0)
			d["orb_fill_e"] = 0.11
		"endor_executor":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.30, -0.60, -0.74).normalized()
			d["planet_ang_rad"] = 1.04
			d["planet_gain"] = 1.22
			d["planet_limb_gain"] = 0.92
			d["planet_atmo_col"] = Color(0.24, 0.74, 1.0)
			d["moon_tex"] = ""
			d["nebula_a"] = Color(0.05, 0.16, 0.32)
			d["nebula_b"] = Color(0.05, 0.22, 0.15)
			d["nebula_strength"] = 0.58
			d["orb_amb"] = 0.050
			d["orb_exp"] = 0.96
			d["orb_sun_col"] = Color(1.0, 0.95, 0.86)
			d["orb_sun_e"] = 3.95
			d["orb_sun_rot"] = Vector3(-14.0, 58.0, 0.0)
			d["orb_fill_col"] = Color(0.32, 0.68, 0.98)
			d["orb_fill_e"] = 0.10
		"death_star":
			d["tex"] = "res://assets/planets/yavin_prime_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.42, 0.22, -0.88).normalized()
			d["planet_ang_rad"] = 0.34
			d["planet_gain"] = 0.84
			d["planet_atmo_col"] = Color(0.95, 0.58, 0.26)
			d["moon_tex"] = "res://assets/planets/endor_globe.jpg"
			d["moon_dir"] = Vector3(-0.44, 0.18, -0.88).normalized()
			d["moon_ang_rad"] = 0.13
			d["moon_disc_r"] = 0.82
			d["moon_atmo_col"] = Color(0.32, 0.80, 0.92)
			d["nebula_a"] = Color(0.06, 0.12, 0.26)
			d["nebula_b"] = Color(0.22, 0.10, 0.12)
			d["nebula_strength"] = 0.54
			d["orb_amb"] = 0.09
			d["orb_exp"] = 0.98
			d["orb_sun_col"] = Color(0.99, 0.99, 1.0)
			d["orb_sun_e"] = 4.10
			d["orb_sun_rot"] = Vector3(-26.0, 62.0, 0.0)
			d["orb_fill_col"] = Color(0.66, 0.74, 0.86)
			d["orb_fill_e"] = 0.16
		"naboo":
			d["tex"] = "res://assets/planets/naboo_globe.jpg"
			d["disc_r"] = 0.92
			d["planet_dir"] = Vector3(-0.18, -0.34, -0.92).normalized()
			d["planet_ang_rad"] = 0.56
			d["planet_atmo_col"] = Color(0.32, 0.78, 1.0)
			d["nebula_a"] = Color(0.05, 0.16, 0.32)
			d["nebula_b"] = Color(0.14, 0.22, 0.18)
			d["orb_amb"] = 0.055
			d["orb_exp"] = 0.97
			d["orb_sun_col"] = Color(1.0, 0.94, 0.82)
			d["orb_sun_e"] = 3.65
			d["orb_sun_rot"] = Vector3(-18.0, -56.0, 0.0)
			d["orb_fill_col"] = Color(0.34, 0.76, 0.98)
			d["orb_fill_e"] = 0.10
		"scarif":
			d["tex"] = "res://assets/planets/scarif_globe.jpg"
			d["disc_r"] = 0.85
			d["planet_dir"] = Vector3(0.0, -0.86, -0.51).normalized()
			d["planet_ang_rad"] = 1.08
			d["planet_gain"] = 1.18
			d["planet_limb_gain"] = 0.82
			d["planet_atmo_col"] = Color(0.20, 0.84, 1.0)
			d["planet_shield"] = 1.0
			d["nebula_a"] = Color(0.04, 0.16, 0.32)
			d["nebula_b"] = Color(0.08, 0.18, 0.24)
			d["zenith_col"] = Color(0.05, 0.34, 0.84)
			d["mid_col"] = Color(0.22, 0.62, 0.94)
			d["horizon_col"] = Color(0.72, 0.90, 0.98)
			d["ground_col"] = Color(0.06, 0.42, 0.54)
			d["cloud_lit_col"] = Color(1.0, 1.0, 0.98)
			d["cloud_shd_col"] = Color(0.42, 0.66, 0.84)
			d["sun_dir"] = Vector3(-0.66, 0.40, -0.64)
			d["sun_col"] = Color(1.0, 0.95, 0.82)
			d["sun_size"] = 0.026
			d["sun_gain"] = 3.4
			d["cloud_cover"] = 0.50
			d["cloud_scale"] = 2.0
			d["cloud_sharpness"] = 0.28
			d["deck_density"] = 0.78
			d["mie_strength"] = 0.48
			d["fog_col"] = Color(0.74, 0.90, 0.98)
			d["fog_density"] = 0.00016
			d["fog_aerial"] = 0.84
			d["fog_sun_scatter"] = 0.38
			d["fog_energy"] = 1.18
			d["fog_height"] = -72.0
			d["fog_height_density"] = 0.0018
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00028
			d["vol_fog_albedo"] = Color(0.74, 0.92, 1.0)
			d["orb_amb"] = 0.08
			d["surf_amb"] = 0.28
			d["orb_exp"] = 1.00
			d["surf_exp"] = 0.90
			d["orb_sun_col"] = Color(1.0, 0.95, 0.86)
			d["surf_sun_col"] = Color(1.0, 0.95, 0.84)
			d["orb_sun_e"] = 4.30
			d["surf_sun_e"] = 2.85
			d["orb_sun_rot"] = Vector3(-24.0, -56.0, 0.0)
			d["surf_sun_rot"] = Vector3(-32.0, -42.0, 0.0)
			d["orb_fill_col"] = Color(0.28, 0.82, 1.0)
			d["surf_fill_col"] = Color(0.32, 0.80, 0.96)
			d["orb_fill_e"] = 0.14
			d["surf_fill_e"] = 0.44
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.32, 0.36, -0.87).normalized()
			d["atmo_moon_ang"] = 0.068
			d["atmo_moon_col"] = Color(0.88, 0.96, 1.0)
			d["atmo_moon_alpha"] = 0.66
		"bespin_sunset":
			d["tex"] = "res://assets/planets/bespin_globe.jpg"
			d["disc_r"] = 0.77
			d["planet_dir"] = Vector3(-0.18, -0.32, -0.93).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(1.0, 0.64, 0.30)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.14, 0.22, 0.44)
			d["mid_col"] = Color(0.74, 0.36, 0.26)
			d["horizon_col"] = Color(1.0, 0.66, 0.28)
			d["ground_col"] = Color(0.58, 0.28, 0.14)
			d["cloud_lit_col"] = Color(1.0, 0.88, 0.56)
			d["cloud_shd_col"] = Color(0.32, 0.16, 0.22)
			d["sun_dir"] = Vector3(-0.48, 0.24, -0.84)
			d["sun_col"] = Color(1.0, 0.86, 0.50)
			d["sun_size"] = 0.038
			d["sun_gain"] = 3.6
			d["cloud_cover"] = 0.58
			d["cloud_scale"] = 1.9
			d["cloud_sharpness"] = 0.40
			d["mie_strength"] = 0.74
			d["sky_gain"] = 0.88
			d["surf_amb"] = 0.38
			d["surf_exp"] = 0.92
			d["fog_col"] = Color(0.98, 0.76, 0.48)
			d["fog_density"] = 0.00020
			d["fog_aerial"] = 0.84
			d["fog_sun_scatter"] = 0.56
			d["fog_energy"] = 1.20
			d["fog_height"] = -42.0
			d["fog_height_density"] = 0.0030
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00068
			d["vol_fog_albedo"] = Color(1.0, 0.74, 0.40)
			d["vol_fog_aniso"] = 0.72
			d["surf_sun_col"] = Color(1.0, 0.82, 0.48)
			d["surf_sun_e"] = 3.20
			d["surf_sun_rot"] = Vector3(-22.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(1.0, 0.76, 0.50)
			d["surf_fill_e"] = 0.82
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.34, 0.32, -0.88).normalized()
			d["atmo_moon_ang"] = 0.062
			d["atmo_moon_col"] = Color(1.0, 0.80, 0.62)
			d["atmo_moon_alpha"] = 0.64
		"bespin_day":
			d["tex"] = "res://assets/planets/bespin_globe.jpg"
			d["disc_r"] = 0.77
			d["planet_dir"] = Vector3(-0.18, -0.32, -0.93).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(1.0, 0.74, 0.42)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.26, 0.56, 0.84)
			d["mid_col"] = Color(0.84, 0.78, 0.62)
			d["horizon_col"] = Color(1.0, 0.90, 0.66)
			d["ground_col"] = Color(0.72, 0.56, 0.36)
			d["cloud_lit_col"] = Color(1.0, 0.97, 0.86)
			d["cloud_shd_col"] = Color(0.58, 0.46, 0.38)
			d["sun_dir"] = Vector3(-0.36, 0.34, -0.87)
			d["sun_col"] = Color(1.0, 0.95, 0.78)
			d["sun_size"] = 0.042
			d["sun_gain"] = 3.7
			d["cloud_cover"] = 0.56
			d["cloud_scale"] = 1.9
			d["cloud_sharpness"] = 0.38
			d["mie_strength"] = 0.72
			d["sky_gain"] = 0.90
			d["surf_amb"] = 0.40
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.94, 0.92, 0.88)
			d["fog_density"] = 0.00018
			d["fog_aerial"] = 0.84
			d["fog_sun_scatter"] = 0.42
			d["fog_energy"] = 1.18
			d["fog_height"] = -45.0
			d["fog_height_density"] = 0.0028
			d["fog_sky_affect"] = 0.05
			d["vol_fog_density"] = 0.00060
			d["vol_fog_albedo"] = Color(1.0, 0.88, 0.64)
			d["vol_fog_aniso"] = 0.72
			d["surf_sun_col"] = Color(1.0, 0.94, 0.76)
			d["surf_sun_e"] = 3.15
			d["surf_sun_rot"] = Vector3(-24.0, -28.0, 0.0)
			d["surf_fill_col"] = Color(0.94, 0.92, 0.86)
			d["surf_fill_e"] = 0.82
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.34, 0.32, -0.88).normalized()
			d["atmo_moon_ang"] = 0.062
			d["atmo_moon_col"] = Color(0.96, 0.90, 0.82)
			d["atmo_moon_alpha"] = 0.64
		"hoth":
			d["tex"] = "res://assets/planets/hoth_globe.jpg"
			d["disc_r"] = 0.77
			d["planet_dir"] = Vector3(0.08, -0.36, -0.93).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.54, 0.84, 1.0)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.06, 0.30, 0.74)
			d["mid_col"] = Color(0.32, 0.58, 0.88)
			d["horizon_col"] = Color(0.86, 0.93, 0.99)
			d["ground_col"] = Color(0.60, 0.72, 0.86)
			d["cloud_lit_col"] = Color(1.0, 0.99, 0.98)
			d["cloud_shd_col"] = Color(0.46, 0.60, 0.80)
			d["sun_dir"] = Vector3(-0.42, 0.28, -0.86)
			d["sun_col"] = Color(1.0, 0.98, 0.94)
			d["sun_size"] = 0.012
			d["sun_gain"] = 1.15
			d["cloud_cover"] = 0.54
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.24
			d["mie_strength"] = 0.34
			d["sky_gain"] = 0.94
			d["surf_amb"] = 0.32
			d["surf_exp"] = 0.88
			d["fog_col"] = Color(0.84, 0.90, 0.96)
			d["fog_density"] = 0.00017
			d["fog_aerial"] = 0.82
			d["fog_sun_scatter"] = 0.34
			d["fog_energy"] = 1.16
			d["fog_height"] = -55.0
			d["fog_height_density"] = 0.0024
			d["fog_sky_affect"] = 0.05
			d["vol_fog_density"] = 0.00038
			d["vol_fog_albedo"] = Color(0.84, 0.90, 0.96)
			d["vol_fog_aniso"] = 0.50
			d["surf_sun_col"] = Color(0.98, 0.99, 1.0)
			d["surf_sun_e"] = 3.10
			d["surf_sun_rot"] = Vector3(-20.0, -48.0, 0.0)
			d["surf_fill_col"] = Color(0.56, 0.78, 1.0)
			d["surf_fill_e"] = 0.46
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.24, 0.29, -0.926).normalized()
			d["atmo_moon_ang"] = 0.095
			d["atmo_moon_col"] = Color(0.90, 0.95, 1.0)
			d["atmo_moon_alpha"] = 0.88
			d["atmo_moon2_enabled"] = 1.0
			d["atmo_moon2_dir"] = Vector3(0.41, 0.21, -0.888).normalized()
			d["atmo_moon2_ang"] = 0.046
			d["atmo_moon2_col"] = Color(0.84, 0.91, 0.99)
			d["atmo_moon2_alpha"] = 0.74
		"geonosis":
			d["tex"] = "res://assets/planets/geonosis_globe.jpg"
			d["disc_r"] = 0.50
			d["planet_dir"] = Vector3(0.08, -0.32, -0.94).normalized()
			d["planet_ang_rad"] = 0.76
			d["planet_gain"] = 1.18
			d["planet_limb_gain"] = 0.28
			d["planet_atmo_col"] = Color(0.95, 0.54, 0.24)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.56, 0.42, 0.18)
			d["mid_col"] = Color(0.84, 0.66, 0.30)
			d["horizon_col"] = Color(0.98, 0.84, 0.46)
			d["ground_col"] = Color(0.52, 0.32, 0.16)
			d["cloud_lit_col"] = Color(1.0, 0.90, 0.56)
			d["cloud_shd_col"] = Color(0.54, 0.38, 0.18)
			d["sun_dir"] = Vector3(-0.28, 0.26, -0.92)
			d["sun_col"] = Color(1.0, 0.92, 0.60)
			d["sun_size"] = 0.042
			d["sun_gain"] = 3.8
			d["cloud_cover"] = 0.64
			d["cloud_scale"] = 1.9
			d["cloud_sharpness"] = 0.34
			d["mie_strength"] = 0.86
			d["sky_gain"] = 1.04
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.92
			d["fog_col"] = Color(0.92, 0.74, 0.44)
			d["fog_density"] = 0.00032
			d["fog_aerial"] = 0.72
			d["fog_sun_scatter"] = 0.50
			d["fog_energy"] = 1.14
			d["fog_height"] = -25.0
			d["fog_height_density"] = 0.0034
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00085
			d["vol_fog_albedo"] = Color(0.95, 0.78, 0.44)
			d["vol_fog_aniso"] = 0.72
			d["surf_sun_col"] = Color(1.0, 0.88, 0.56)
			d["surf_sun_e"] = 3.20
			d["surf_sun_rot"] = Vector3(-18.0, 38.0, 0.0)
			d["surf_fill_col"] = Color(0.86, 0.68, 0.40)
			d["surf_fill_e"] = 0.44
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.30, 0.32, -0.90).normalized()
			d["atmo_moon_ang"] = 0.078
			d["atmo_moon_col"] = Color(0.98, 0.84, 0.62)
			d["atmo_moon_alpha"] = 0.64
		"tatooine":
			d["tex"] = "res://assets/planets/tatooine_globe.jpg"
			d["disc_r"] = 0.83
			d["planet_dir"] = Vector3(0.12, -0.36, -0.92).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.95, 0.72, 0.38)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.06, 0.26, 0.72)
			d["mid_col"] = Color(0.30, 0.56, 0.86)
			d["horizon_col"] = Color(0.98, 0.84, 0.58)
			d["ground_col"] = Color(0.72, 0.52, 0.28)
			d["cloud_lit_col"] = Color(1.0, 0.94, 0.78)
			d["cloud_shd_col"] = Color(0.58, 0.56, 0.58)
			d["sun_dir"] = Vector3(-0.34, 0.24, -0.91)
			d["sun_col"] = Color(1.0, 0.96, 0.82)
			d["sun_size"] = 0.026
			d["sun_gain"] = 3.8
			d["sun2_dir"] = Vector3(-0.25, 0.30, -0.92)
			d["sun2_col"] = Color(1.0, 0.66, 0.36)
			d["sun2_strength"] = 1.0
			d["cloud_cover"] = 0.0
			d["cloud_scale"] = 2.6
			d["cloud_sharpness"] = 0.34
			d["mie_strength"] = 0.74
			d["sky_gain"] = 0.96
			d["surf_amb"] = 0.26
			d["surf_exp"] = 0.88
			d["fog_col"] = Color(0.96, 0.86, 0.64)
			d["fog_density"] = 0.00017
			d["fog_aerial"] = 0.78
			d["fog_sun_scatter"] = 0.46
			d["fog_energy"] = 1.14
			d["fog_height"] = -60.0
			d["fog_height_density"] = 0.0022
			d["fog_sky_affect"] = 0.04
			d["vol_fog_density"] = 0.00050
			d["vol_fog_albedo"] = Color(1.0, 0.80, 0.52)
			d["surf_sun_col"] = Color(1.0, 0.88, 0.66)
			d["surf_sun_e"] = 2.85
			d["surf_sun_rot"] = Vector3(-26.0, -52.0, 0.0)
			d["surf_fill_col"] = Color(0.50, 0.74, 1.0)
			d["surf_fill_e"] = 0.44
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.34, 0.30, -0.89).normalized()
			d["atmo_moon_ang"] = 0.072
			d["atmo_moon_col"] = Color(0.96, 0.90, 0.80)
			d["atmo_moon_alpha"] = 0.76
			d["atmo_moon2_enabled"] = 1.0
			d["atmo_moon2_dir"] = Vector3(0.48, 0.22, -0.85).normalized()
			d["atmo_moon2_ang"] = 0.038
			d["atmo_moon2_col"] = Color(0.92, 0.86, 0.76)
			d["atmo_moon2_alpha"] = 0.64
		"sullust":
			d["tex"] = "res://assets/planets/sullust_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.12, -0.34, -0.93).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(1.0, 0.42, 0.14)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.08, 0.04, 0.05)
			d["mid_col"] = Color(0.32, 0.10, 0.06)
			d["horizon_col"] = Color(0.86, 0.34, 0.10)
			d["ground_col"] = Color(0.30, 0.06, 0.02)
			d["cloud_lit_col"] = Color(1.0, 0.54, 0.20)
			d["cloud_shd_col"] = Color(0.14, 0.07, 0.07)
			d["sun_dir"] = Vector3(-0.30, 0.18, -0.94)
			d["sun_col"] = Color(1.0, 0.52, 0.18)
			d["cloud_cover"] = 0.72
			d["cloud_scale"] = 2.2
			d["mie_strength"] = 0.90
			d["surf_amb"] = 0.20
			d["surf_exp"] = 0.94
			d["fog_col"] = Color(0.68, 0.24, 0.08)
			d["fog_density"] = 0.00028
			d["fog_aerial"] = 0.74
			d["fog_sun_scatter"] = 0.48
			d["fog_energy"] = 1.02
			d["fog_height"] = -55.0
			d["fog_height_density"] = 0.0038
			d["fog_sky_affect"] = 0.08
			d["vol_fog_density"] = 0.0010
			d["vol_fog_albedo"] = Color(0.95, 0.38, 0.14)
			d["vol_fog_aniso"] = 0.74
			d["surf_sun_col"] = Color(1.0, 0.58, 0.28)
			d["surf_sun_e"] = 2.85
			d["surf_sun_rot"] = Vector3(-18.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.92, 0.32, 0.10)
			d["surf_fill_e"] = 0.44
		"kessel":
			d["tex"] = "res://assets/planets/tatooine_globe.jpg"
			d["disc_r"] = 0.83
			d["planet_dir"] = Vector3(-0.18, -0.34, -0.92).normalized()
			d["planet_ang_rad"] = 0.60
			d["planet_atmo_col"] = Color(0.95, 0.70, 0.36)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.24, 0.14, 0.12)
			d["mid_col"] = Color(0.56, 0.36, 0.18)
			d["horizon_col"] = Color(0.92, 0.68, 0.34)
			d["ground_col"] = Color(0.36, 0.20, 0.09)
			d["cloud_lit_col"] = Color(1.0, 0.82, 0.48)
			d["cloud_shd_col"] = Color(0.30, 0.18, 0.12)
			d["cloud_cover"] = 0.56
			d["mie_strength"] = 0.85
			d["surf_amb"] = 0.25
			d["surf_exp"] = 0.92
			d["fog_col"] = Color(0.84, 0.58, 0.28)
			d["fog_density"] = 0.00026
			d["fog_aerial"] = 0.74
			d["fog_sun_scatter"] = 0.48
			d["fog_energy"] = 1.12
			d["fog_height"] = -50.0
			d["fog_height_density"] = 0.0032
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00090
			d["vol_fog_albedo"] = Color(0.94, 0.68, 0.38)
			d["vol_fog_aniso"] = 0.74
			d["surf_sun_col"] = Color(1.0, 0.82, 0.52)
			d["surf_sun_e"] = 2.75
			d["surf_sun_rot"] = Vector3(-22.0, 38.0, 0.0)
			d["surf_fill_col"] = Color(0.84, 0.62, 0.36)
			d["surf_fill_e"] = 0.40
		"mon_calamari":
			d["tex"] = "res://assets/planets/kamino_globe.jpg"
			d["disc_r"] = 0.92
			d["orbital_start"] = false
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.68, 0.88, 0.98)
			d["fog_density"] = 0.00018
			d["fog_aerial"] = 0.82
			d["fog_height"] = -65.0
			d["fog_height_density"] = 0.0022
			d["fog_sky_affect"] = 0.06
		"corellia":
			d["tex"] = "res://assets/planets/corellia_globe.jpg"
			d["disc_r"] = 0.83
			d["orbital_start"] = false
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.76, 0.88, 0.96)
			d["fog_density"] = 0.00017
			d["fog_aerial"] = 0.80
			d["fog_height"] = -60.0
			d["fog_height_density"] = 0.0022
			d["fog_sky_affect"] = 0.05
		"chandrila", "thyferra":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["orbital_start"] = false
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.74, 0.90, 0.94)
			d["fog_density"] = 0.00017
			d["fog_aerial"] = 0.80
			d["fog_height"] = -60.0
			d["fog_height_density"] = 0.0022
			d["fog_sky_affect"] = 0.05
		"jade_moon":
			d["tex"] = "res://assets/planets/jade_moon_globe.jpg"
			d["disc_r"] = 0.50
			d["planet_dir"] = Vector3(0.20, -0.34, -0.92).normalized()
			d["planet_ang_rad"] = 0.74
			d["planet_gain"] = 1.18
			d["planet_limb_gain"] = 0.22
			d["planet_atmo_col"] = Color(0.32, 0.92, 0.74)
			d["nebula_a"] = Color(0.04, 0.16, 0.24)
			d["nebula_b"] = Color(0.08, 0.24, 0.18)
			d["orb_amb"] = 0.075
			d["orb_exp"] = 0.99
			d["orb_sun_col"] = Color(0.96, 1.0, 0.92)
			d["orb_sun_e"] = 4.15
			d["orb_fill_e"] = 0.14
		"mandalore":
			d["tex"] = "res://assets/planets/mandalore_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.08, -0.34, -0.94).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(0.95, 0.44, 0.16)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.04, 0.05, 0.07)
			d["mid_col"] = Color(0.12, 0.13, 0.16)
			d["horizon_col"] = Color(0.30, 0.17, 0.11)
			d["ground_col"] = Color(0.07, 0.06, 0.06)
			d["cloud_lit_col"] = Color(0.52, 0.36, 0.24)
			d["cloud_shd_col"] = Color(0.06, 0.07, 0.09)
			d["sun_dir"] = Vector3(-0.38, 0.22, -0.90)
			d["sun_col"] = Color(1.0, 0.76, 0.38)
			d["sun_size"] = 0.010
			d["sun_gain"] = 0.10
			d["cloud_cover"] = 0.72
			d["cloud_scale"] = 2.0
			d["mie_strength"] = 0.12
			d["sky_gain"] = 1.02
			d["surf_amb"] = 0.20
			d["surf_exp"] = 0.94
			d["fog_col"] = Color(0.16, 0.13, 0.14)
			d["fog_density"] = 0.00022
			d["fog_aerial"] = 0.62
			d["fog_sun_scatter"] = 0.12
			d["fog_energy"] = 0.82
			d["fog_height"] = -92.0
			d["fog_height_density"] = 0.0020
			d["fog_sky_affect"] = 0.04
			d["vol_fog_density"] = 0.0
			d["vol_fog_albedo"] = Color(0.22, 0.18, 0.16)
			d["vol_fog_aniso"] = 0.45
			d["vol_fog_sky_affect"] = 0.0
			d["surf_sun_col"] = Color(1.0, 0.80, 0.46)
			d["surf_sun_e"] = 2.95
			d["surf_sun_rot"] = Vector3(-24.0, -36.0, 0.0)
			d["surf_fill_col"] = Color(0.34, 0.44, 0.58)
			d["surf_fill_e"] = 0.40
			d["atmo_moon_enabled"] = 0.0
		"balmorra":
			d["tex"] = "res://assets/planets/balmorra_globe.jpg"
			d["disc_r"] = 0.75
			d["planet_dir"] = Vector3(0.22, -0.38, -0.90).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_gain"] = 1.16
			d["planet_atmo_col"] = Color(0.88, 0.64, 0.34)
			d["nebula_a"] = Color(0.08, 0.12, 0.22)
			d["nebula_b"] = Color(0.22, 0.12, 0.08)
			d["orb_amb"] = 0.075
			d["orb_exp"] = 0.99
			d["orb_sun_col"] = Color(1.0, 0.88, 0.72)
			d["orb_sun_e"] = 4.15
			d["orb_fill_e"] = 0.14
		"kamino":
			d["tex"] = "res://assets/planets/kamino_globe.jpg"
			d["disc_r"] = 0.86
			d["planet_dir"] = Vector3(0.06, -0.34, -0.94).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(0.32, 0.62, 0.92)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.018, 0.036, 0.052)
			d["mid_col"] = Color(0.048, 0.088, 0.115)
			d["horizon_col"] = Color(0.115, 0.180, 0.214)
			d["ground_col"] = Color(0.015, 0.035, 0.050)
			d["cloud_lit_col"] = Color(0.24, 0.34, 0.40)
			d["cloud_shd_col"] = Color(0.025, 0.045, 0.065)
			d["sun_dir"] = Vector3(-0.34, 0.30, -0.89)
			d["sun_col"] = Color(0.76, 0.88, 1.0)
			d["sun_size"] = 0.016
			d["sun_gain"] = 0.16
			d["cloud_cover"] = 0.84
			d["cloud_scale"] = 2.0
			d["cloud_sharpness"] = 0.32
			d["mie_strength"] = 0.32
			d["sky_gain"] = 0.82
			d["surf_amb"] = 0.22
			d["surf_exp"] = 1.00
			d["fog_col"] = Color(0.100, 0.160, 0.190)
			d["fog_density"] = 0.00046
			d["fog_aerial"] = 0.84
			d["fog_sun_scatter"] = 0.28
			d["fog_energy"] = 1.08
			d["fog_height"] = -32.0
			d["fog_height_density"] = 0.0044
			d["fog_sky_affect"] = 0.22
			d["vol_fog_density"] = 0.00095
			d["vol_fog_albedo"] = Color(0.14, 0.22, 0.28)
			d["vol_fog_aniso"] = 0.58
			d["surf_sun_col"] = Color(0.72, 0.84, 1.0)
			d["surf_sun_e"] = 1.55
			d["surf_sun_rot"] = Vector3(-28.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.22, 0.42, 0.50)
			d["surf_fill_e"] = 0.38
		"umbara":
			d["tex"] = "res://assets/planets/umbara_globe.jpg"
			d["disc_r"] = 0.84
			d["planet_dir"] = Vector3(-0.08, -0.32, -0.94).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.46, 0.28, 0.92)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.010, 0.014, 0.038)
			d["mid_col"] = Color(0.018, 0.026, 0.068)
			d["horizon_col"] = Color(0.032, 0.046, 0.105)
			d["ground_col"] = Color(0.022, 0.032, 0.078)
			d["cloud_lit_col"] = Color(0.18, 0.22, 0.36)
			d["cloud_shd_col"] = Color(0.02, 0.03, 0.07)
			d["sun_dir"] = Vector3(-0.22, 0.28, -0.93)
			d["sun_col"] = Color(0.52, 0.66, 0.96)
			d["sun_size"] = 0.012
			d["sun_gain"] = 0.12
			d["cloud_cover"] = 0.88
			d["cloud_scale"] = 2.1
			d["cloud_sharpness"] = 0.26
			d["mie_strength"] = 0.20
			d["sky_gain"] = 0.60
			d["surf_amb"] = 0.15
			d["surf_exp"] = 1.02
			d["fog_col"] = Color(0.032, 0.046, 0.105)
			d["fog_density"] = 0.00048
			d["fog_aerial"] = 0.82
			d["fog_sun_scatter"] = 0.14
			d["fog_energy"] = 0.78
			d["fog_height"] = -48.0
			d["fog_height_density"] = 0.0048
			d["fog_sky_affect"] = 0.24
			d["vol_fog_density"] = 0.0012
			d["vol_fog_albedo"] = Color(0.11, 0.16, 0.32)
			d["vol_fog_aniso"] = 0.65
			d["surf_sun_col"] = Color(0.54, 0.66, 0.96)
			d["surf_sun_e"] = 0.62
			d["surf_sun_rot"] = Vector3(-34.0, 28.0, 0.0)
			d["surf_fill_col"] = Color(0.20, 0.56, 0.94)
			d["surf_fill_e"] = 0.22
		"atollon":
			d["tex"] = "res://assets/planets/atollon_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(-0.24, -0.44, -0.86).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_gain"] = 1.16
			d["planet_limb_gain"] = 0.72
			d["planet_atmo_col"] = Color(0.95, 0.54, 0.30)
			d["nebula_a"] = Color(0.06, 0.11, 0.24)
			d["nebula_b"] = Color(0.24, 0.10, 0.08)
			d["orb_amb"] = 0.075
			d["orb_exp"] = 0.98
			d["orb_sun_col"] = Color(1.0, 0.92, 0.80)
			d["orb_sun_e"] = 4.15
			d["orb_sun_rot"] = Vector3(-22.0, -58.0, 0.0)
			d["orb_fill_col"] = Color(0.42, 0.66, 0.98)
			d["orb_fill_e"] = 0.14
		"hoth_asteroids":
			d["tex"] = "res://assets/planets/hoth_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(0.44, -0.22, -0.87).normalized()
			d["planet_ang_rad"] = 0.42
			d["planet_gain"] = 1.08
			d["planet_limb_gain"] = 0.74
			d["planet_atmo_col"] = Color(0.48, 0.82, 1.0)
			d["nebula_a"] = Color(0.06, 0.16, 0.34)
			d["nebula_b"] = Color(0.10, 0.14, 0.28)
			d["nebula_strength"] = 0.72
			d["orb_amb"] = 0.08
			d["orb_exp"] = 0.98
			d["orb_sun_col"] = Color(0.94, 0.97, 1.0)
			d["orb_sun_e"] = 4.20
			d["orb_sun_rot"] = Vector3(-18.0, -64.0, 0.0)
			d["orb_fill_col"] = Color(0.36, 0.72, 1.0)
			d["orb_fill_e"] = 0.15
		"jakku":
			d["tex"] = "res://assets/planets/jakku_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.16, -0.34, -0.92).normalized()
			d["planet_ang_rad"] = 0.60
			d["planet_atmo_col"] = Color(0.98, 0.78, 0.46)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.16, 0.42, 0.78)
			d["mid_col"] = Color(0.52, 0.68, 0.82)
			d["horizon_col"] = Color(0.95, 0.84, 0.62)
			d["ground_col"] = Color(0.72, 0.56, 0.36)
			d["cloud_lit_col"] = Color(1.0, 0.96, 0.84)
			d["cloud_shd_col"] = Color(0.54, 0.50, 0.44)
			d["sun_dir"] = Vector3(-0.62, 0.22, -0.75).normalized()
			d["sun_col"] = Color(1.0, 0.90, 0.68)
			d["sun_size"] = 0.012
			d["sun_gain"] = 1.35
			d["cloud_cover"] = 0.24
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.26
			d["mie_strength"] = 0.34
			d["sky_gain"] = 0.98
			d["surf_amb"] = 0.26
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.94, 0.80, 0.56)
			d["fog_density"] = 0.00016
			d["fog_aerial"] = 0.68
			d["fog_sun_scatter"] = 0.38
			d["fog_energy"] = 1.10
			d["fog_height"] = -95.0
			d["fog_height_density"] = 0.0016
			d["fog_sky_affect"] = 0.04
			d["vol_fog_density"] = 0.0
			d["vol_fog_albedo"] = Color(0.96, 0.84, 0.60)
			d["vol_fog_aniso"] = 0.58
			d["vol_fog_sky_affect"] = 0.0
			d["surf_sun_col"] = Color(1.0, 0.88, 0.64)
			d["surf_sun_e"] = 2.70
			d["surf_sun_rot"] = Vector3(-16.0, -48.0, 0.0)
			d["surf_fill_col"] = Color(0.46, 0.64, 0.88)
			d["surf_fill_e"] = 0.34
			d["atmo_moon_enabled"] = 0.0
		"lucrehulk_dock":
			d["tex"] = "res://assets/planets/naboo_globe.jpg"
			d["disc_r"] = 0.84
			d["planet_dir"] = Vector3(0.06, -0.68, -0.73).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(0.32, 0.78, 1.0)
			d["nebula_a"] = Color(0.02, 0.07, 0.16)
			d["nebula_b"] = Color(0.06, 0.05, 0.14)
			d["orb_amb"] = 0.055
			d["orb_exp"] = 0.97
			d["orb_sun_col"] = Color(1.0, 0.96, 0.86)
			d["orb_sun_e"] = 3.65
			d["orb_sun_rot"] = Vector3(-16.0, -54.0, 0.0)
			d["orb_fill_col"] = Color(0.34, 0.68, 1.0)
			d["orb_fill_e"] = 0.10
		"fondor":
			d["tex"] = "res://assets/planets/corellia_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.34, -0.38, -0.86).normalized()
			d["planet_ang_rad"] = 0.56
			d["planet_atmo_col"] = Color(0.42, 0.74, 0.98)
			d["nebula_a"] = Color(0.05, 0.08, 0.16)
			d["nebula_b"] = Color(0.14, 0.08, 0.12)
			d["orb_amb"] = 0.085
			d["orb_exp"] = 0.98
			d["orb_sun_col"] = Color(1.0, 0.92, 0.78)
			d["orb_sun_e"] = 4.25
			d["orb_sun_rot"] = Vector3(-18.0, 48.0, 0.0)
			d["orb_fill_col"] = Color(0.38, 0.68, 1.0)
			d["orb_fill_e"] = 0.16
		"star_forge":
			d["tex"] = "res://assets/planets/tatooine_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(-0.42, -0.34, -0.84).normalized()
			d["planet_ang_rad"] = 0.48
			d["planet_atmo_col"] = Color(1.0, 0.54, 0.20)
			d["nebula_a"] = Color(0.14, 0.04, 0.06)
			d["nebula_b"] = Color(0.22, 0.09, 0.04)
			d["orb_amb"] = 0.09
			d["orb_exp"] = 0.99
			d["orb_sun_col"] = Color(1.0, 0.76, 0.44)
			d["orb_sun_e"] = 4.35
			d["orb_sun_rot"] = Vector3(-12.0, -36.0, 0.0)
			d["orb_fill_col"] = Color(1.0, 0.44, 0.18)
			d["orb_fill_e"] = 0.22
		"geonosis_rings":
			d["tex"] = "res://assets/planets/geonosis_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.28, -0.44, -0.85).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.98, 0.68, 0.34)
			d["nebula_a"] = Color(0.10, 0.06, 0.04)
			d["nebula_b"] = Color(0.16, 0.09, 0.04)
			d["orb_amb"] = 0.085
			d["orb_exp"] = 0.99
			d["orb_sun_col"] = Color(1.0, 0.88, 0.62)
			d["orb_sun_e"] = 4.25
			d["orb_sun_rot"] = Vector3(-20.0, 58.0, 0.0)
			d["orb_fill_col"] = Color(0.96, 0.62, 0.30)
			d["orb_fill_e"] = 0.18
		"mustafar":
			d["tex"] = "res://assets/planets/sullust_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.22, -0.34, -0.91).normalized()
			d["planet_ang_rad"] = 0.56
			d["planet_atmo_col"] = Color(1.0, 0.36, 0.10)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.05, 0.015, 0.015)
			d["mid_col"] = Color(0.20, 0.05, 0.02)
			d["horizon_col"] = Color(0.62, 0.18, 0.04)
			d["ground_col"] = Color(0.10, 0.03, 0.015)
			d["cloud_lit_col"] = Color(0.95, 0.42, 0.14)
			d["cloud_shd_col"] = Color(0.07, 0.02, 0.02)
			d["sun_dir"] = Vector3(-0.32, 0.24, -0.92)
			d["sun_col"] = Color(1.0, 0.56, 0.22)
			d["sun_size"] = 0.032
			d["sun_gain"] = 2.8
			d["cloud_cover"] = 0.62
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.32
			d["mie_strength"] = 0.62
			d["sky_gain"] = 0.72
			d["surf_amb"] = 0.19
			d["surf_exp"] = 0.94
			d["fog_col"] = Color(0.28, 0.08, 0.03)
			d["fog_density"] = 0.00025
			d["fog_aerial"] = 0.74
			d["fog_sun_scatter"] = 0.50
			d["fog_energy"] = 1.00
			d["fog_height"] = -52.0
			d["fog_height_density"] = 0.0042
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.0
			d["surf_sun_col"] = Color(1.0, 0.62, 0.28)
			d["surf_sun_e"] = 2.9
			d["surf_sun_rot"] = Vector3(-24.0, -38.0, 0.0)
			d["surf_fill_col"] = Color(1.0, 0.30, 0.06)
			d["surf_fill_e"] = 0.85
		"ds2_reactor":
			d["tex"] = ""
			d["disc_r"] = 0.80
			d["planet_enabled"] = 0.0
			d["nebula_a"] = Color(0.006, 0.014, 0.036)
			d["nebula_b"] = Color(0.012, 0.032, 0.068)
			d["nebula_strength"] = 0.14
			d["orb_amb"] = 0.18
			d["orb_exp"] = 1.00
			d["orb_sun_col"] = Color(0.62, 0.84, 1.0)
			d["orb_sun_e"] = 2.6
			d["orb_sun_rot"] = Vector3(-26.0, 32.0, 0.0)
			d["orb_fill_col"] = Color(0.24, 0.56, 0.92)
			d["orb_fill_e"] = 0.52
		"vong_coruscant":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.18, -0.46, -0.87).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(1.0, 0.42, 0.16)
			d["nebula_a"] = Color(0.12, 0.03, 0.03)
			d["nebula_b"] = Color(0.18, 0.08, 0.04)
			d["orb_amb"] = 0.085
			d["orb_exp"] = 0.99
			d["orb_sun_col"] = Color(1.0, 0.82, 0.58)
			d["orb_sun_e"] = 4.20
			d["orb_sun_rot"] = Vector3(-16.0, -48.0, 0.0)
			d["orb_fill_col"] = Color(0.95, 0.38, 0.14)
			d["orb_fill_e"] = 0.19
		"starkiller_base":
			d["tex"] = ""
			d["disc_r"] = 0.82
			d["orbital_start"] = false
			d["planet_enabled"] = 0.0
			d["planet_atmo_col"] = Color(1.0, 0.22, 0.16)
			d["nebula_a"] = Color(0.06, 0.03, 0.08)
			d["nebula_b"] = Color(0.16, 0.04, 0.06)
			d["nebula_strength"] = 0.48
			d["zenith_col"] = Color(0.12, 0.34, 0.68)
			d["mid_col"] = Color(0.36, 0.58, 0.82)
			d["horizon_col"] = Color(0.84, 0.90, 0.96)
			d["ground_col"] = Color(0.56, 0.66, 0.78)
			d["cloud_lit_col"] = Color(0.96, 0.98, 1.0)
			d["cloud_shd_col"] = Color(0.42, 0.54, 0.72)
			d["sun_dir"] = Vector3(-0.28, 0.34, -0.90)
			d["sun_col"] = Color(1.0, 0.95, 0.88)
			d["sun_size"] = 0.032
			d["sun_gain"] = 3.6
			d["cloud_cover"] = 0.34
			d["cloud_scale"] = 2.2
			d["cloud_sharpness"] = 0.26
			d["mie_strength"] = 0.52
			d["sky_gain"] = 0.94
			d["surf_amb"] = 0.30
			d["surf_exp"] = 0.90
			d["fog_col"] = Color(0.76, 0.84, 0.92)
			d["fog_density"] = 0.00020
			d["fog_aerial"] = 0.80
			d["fog_sun_scatter"] = 0.38
			d["fog_energy"] = 1.14
			d["fog_height"] = -52.0
			d["fog_height_density"] = 0.0024
			d["fog_sky_affect"] = 0.05
			d["vol_fog_density"] = 0.00036
			d["vol_fog_albedo"] = Color(0.78, 0.86, 0.95)
			d["vol_fog_aniso"] = 0.50
			d["surf_sun_col"] = Color(0.98, 0.97, 1.0)
			d["surf_sun_e"] = 3.15
			d["surf_sun_rot"] = Vector3(-22.0, -40.0, 0.0)
			d["surf_fill_col"] = Color(0.52, 0.74, 0.98)
			d["surf_fill_e"] = 0.46
			d["orb_amb"] = 0.09
			d["orb_exp"] = 1.02
			d["orb_sun_col"] = Color(1.0, 0.90, 0.84)
			d["orb_sun_e"] = 4.30
			d["orb_sun_rot"] = Vector3(-18.0, -62.0, 0.0)
			d["orb_fill_col"] = Color(1.0, 0.24, 0.18)
			d["orb_fill_e"] = 0.22
		"supremacy_dqar":
			d["tex"] = "res://assets/planets/tana_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.34, -0.44, -0.83).normalized()
			d["planet_ang_rad"] = 0.58
			d["planet_atmo_col"] = Color(0.38, 0.82, 0.64)
			d["nebula_a"] = Color(0.03, 0.06, 0.14)
			d["nebula_b"] = Color(0.10, 0.04, 0.14)
			d["orb_amb"] = 0.075
			d["orb_exp"] = 0.98
			d["orb_sun_col"] = Color(0.96, 0.97, 1.0)
			d["orb_sun_e"] = 4.25
			d["orb_sun_rot"] = Vector3(-16.0, 56.0, 0.0)
			d["orb_fill_col"] = Color(0.36, 0.68, 0.98)
			d["orb_fill_e"] = 0.15
		"exegol":
			d["tex"] = "res://assets/planets/kamino_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.0, -0.56, -0.82).normalized()
			d["planet_ang_rad"] = 0.58
			d["planet_atmo_col"] = Color(0.24, 0.56, 1.0)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.008, 0.015, 0.042)
			d["mid_col"] = Color(0.024, 0.048, 0.11)
			d["horizon_col"] = Color(0.075, 0.135, 0.26)
			d["ground_col"] = Color(0.012, 0.024, 0.052)
			d["cloud_lit_col"] = Color(0.22, 0.42, 0.72)
			d["cloud_shd_col"] = Color(0.015, 0.026, 0.062)
			d["sun_dir"] = Vector3(0.0, 0.48, -0.88)
			d["sun_col"] = Color(0.42, 0.68, 1.0)
			d["sun_size"] = 0.018
			d["sun_gain"] = 1.6
			d["cloud_cover"] = 0.84
			d["cloud_scale"] = 2.1
			d["cloud_sharpness"] = 0.36
			d["mie_strength"] = 0.46
			d["sky_gain"] = 0.48
			d["surf_amb"] = 0.15
			d["surf_exp"] = 0.98
			d["fog_col"] = Color(0.038, 0.068, 0.155)
			d["fog_density"] = 0.00034
			d["fog_aerial"] = 0.78
			d["fog_sun_scatter"] = 0.32
			d["fog_energy"] = 0.88
			d["fog_height"] = -45.0
			d["fog_height_density"] = 0.0040
			d["fog_sky_affect"] = 0.14
			d["vol_fog_density"] = 0.0
			d["surf_sun_col"] = Color(0.56, 0.78, 1.0)
			d["surf_sun_e"] = 2.05
			d["surf_sun_rot"] = Vector3(-30.0, 22.0, 0.0)
			d["surf_fill_col"] = Color(0.22, 0.48, 0.95)
			d["surf_fill_e"] = 0.60
		"hangar_rebel", "hangar":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.46, -0.18, -0.87).normalized()
			d["planet_ang_rad"] = 0.34
			d["planet_gain"] = 0.92
			d["planet_atmo_col"] = Color(0.28, 0.66, 1.0)
			d["nebula_a"] = Color(0.03, 0.08, 0.18)
			d["nebula_b"] = Color(0.07, 0.05, 0.14)
			d["orb_amb"] = 0.24
			d["orb_exp"] = 1.04
			d["orb_sun_e"] = 2.6
			d["orb_fill_e"] = 0.42
		"hangar_venator":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.32, -0.22, -0.92).normalized()
			d["planet_ang_rad"] = 0.46
			d["planet_gain"] = 1.02
			d["planet_atmo_col"] = Color(0.42, 0.64, 0.98)
			d["orb_amb"] = 0.24
			d["orb_exp"] = 1.04
			d["orb_sun_e"] = 2.6
			d["orb_fill_e"] = 0.42
		"hangar_imperial":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.42, -0.20, -0.88).normalized()
			d["planet_ang_rad"] = 0.30
			d["planet_gain"] = 0.85
			d["planet_atmo_col"] = Color(0.24, 0.56, 0.92)
			d["nebula_a"] = Color(0.02, 0.06, 0.14)
			d["nebula_b"] = Color(0.05, 0.07, 0.16)
			d["orb_amb"] = 0.22
			d["orb_exp"] = 1.04
			d["orb_sun_e"] = 2.5
			d["orb_fill_e"] = 0.40
		_:
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
	return d

func is_mobile_gfx() -> bool:
	return SquadronState.is_mobile_mode()

func get_mobile_gfx_spec() -> Dictionary:
	match SquadronState.mobile_gfx_quality:
		"performance":
			return {"scale": 0.70, "min_scale": 0.58, "msaa": Viewport.MSAA_DISABLED, "shadow_size": 512, "shadow_splits": DirectionalLight3D.SHADOW_ORTHOGONAL, "shadow_dist": 420.0, "shadow_blur": 0.4}
		"high":
			return {"scale": 0.90, "min_scale": 0.74, "msaa": Viewport.MSAA_2X, "shadow_size": 1024, "shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS, "shadow_dist": 950.0, "shadow_blur": 0.7}
		_:
			return {"scale": 0.80, "min_scale": 0.64, "msaa": Viewport.MSAA_DISABLED, "shadow_size": 1024, "shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS, "shadow_dist": 680.0, "shadow_blur": 0.55}

func apply_mobile_graphics(world_env: WorldEnvironment, key_sun: DirectionalLight3D, vp: Viewport = null) -> void:
	if not is_mobile_gfx() or VRManager.is_vr_or_preview():
		return
	var spec: Dictionary = get_mobile_gfx_spec()
	var target_vp: Viewport = vp if vp != null else get_viewport()
	if target_vp != null:
		target_vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
		target_vp.scaling_3d_scale = float(spec["scale"])
		target_vp.msaa_3d = int(spec["msaa"])
		target_vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA
	RenderingServer.directional_shadow_atlas_set_size(int(spec["shadow_size"]), true)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		env.ssao_enabled = false
		env.ssil_enabled = false
		env.ssr_enabled = false
		env.glow_enabled = true
		env.set_glow_level(4, 0.0)
		env.set_glow_level(5, 0.0)
	if key_sun != null:
		key_sun.directional_shadow_mode = int(spec["shadow_splits"])
		key_sun.directional_shadow_max_distance = float(spec["shadow_dist"])
		key_sun.shadow_blur = float(spec["shadow_blur"])

func apply_theater(world_env: WorldEnvironment, key_sun: DirectionalLight3D, fill_light: DirectionalLight3D, theater: String) -> void:
	var p := get_theater_profile(theater)
	var orb_start: bool = bool(p.get("orbital_start", true))
	var atmo_b: float = 0.0 if orb_start else 1.0
	var is_mob: bool = is_mobile_gfx()

	var env := Environment.new()
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = float(p["orb_exp"] if orb_start else p["surf_exp"])
	env.adjustment_enabled = true
	env.adjustment_contrast = 1.12
	env.adjustment_saturation = 1.16
	env.adjustment_brightness = 1.02

	env.glow_enabled = true
	env.glow_normalized = true
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_hdr_threshold = 1.45
	env.glow_intensity = 0.42
	env.glow_strength = 0.85
	env.glow_bloom = 0.08
	env.set_glow_level(0, 0.0)
	env.set_glow_level(1, 0.55)
	env.set_glow_level(2, 1.0)
	env.set_glow_level(3, 0.85)
	env.set_glow_level(4, 0.0 if is_mob else 0.55)
	env.set_glow_level(5, 0.0 if is_mob else 0.30)

	env.ssao_enabled = not is_mob
	env.ssao_radius = 1.4
	env.ssao_intensity = 1.6
	env.ssil_enabled = not is_mob
	env.ssil_intensity = 0.78
	env.ssr_enabled = not is_mob
	env.ssr_max_steps = 48
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ambient_light_energy = float(p["orb_amb"] if orb_start else p["surf_amb"])

	if orb_start:
		env.fog_enabled = false
		if not is_mob:
			env.volumetric_fog_enabled = theater.begins_with("hangar")
			if theater.begins_with("hangar"):
				env.volumetric_fog_density = 0.0022
				env.volumetric_fog_albedo = Color(0.68, 0.80, 0.96)
				env.volumetric_fog_anisotropy = 0.65
				env.volumetric_fog_length = 80.0
				env.volumetric_fog_sky_affect = 0.08
	else:
		env.fog_enabled = true
		env.fog_light_color = p["fog_col"]
		env.fog_light_energy = float(p.get("fog_energy", 1.30))
		env.fog_sun_scatter = float(p.get("fog_sun_scatter", 0.45))
		env.fog_density = float(p["fog_density"])
		env.fog_aerial_perspective = float(p["fog_aerial"])
		env.fog_height = float(p["fog_height"])
		env.fog_height_density = float(p["fog_height_density"])
		env.fog_sky_affect = float(p.get("fog_sky_affect", 0.08))
		if not is_mob:
			var vf_d: float = float(p["vol_fog_density"])
			env.volumetric_fog_enabled = vf_d > 0.00001
			if env.volumetric_fog_enabled:
				env.volumetric_fog_density = vf_d
				env.volumetric_fog_albedo = p["vol_fog_albedo"]
				env.volumetric_fog_anisotropy = float(p["vol_fog_aniso"])
				env.volumetric_fog_length = 1550.0
				env.volumetric_fog_sky_affect = float(p.get("vol_fog_sky_affect", 0.10))

	key_sun.shadow_enabled = true
	if is_mob:
		var mspec: Dictionary = get_mobile_gfx_spec()
		key_sun.directional_shadow_mode = int(mspec["shadow_splits"])
		key_sun.directional_shadow_max_distance = float(mspec["shadow_dist"])
		key_sun.shadow_blur = float(mspec["shadow_blur"])
		key_sun.shadow_normal_bias = 1.6
	else:
		key_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
		if orb_start and not theater.begins_with("hangar"):
			key_sun.directional_shadow_max_distance = 2400.0
			key_sun.shadow_blur = 0.65
			key_sun.shadow_normal_bias = 1.2
		else:
			key_sun.directional_shadow_max_distance = 1600.0
			key_sun.shadow_blur = 1.1
			key_sun.shadow_normal_bias = 1.4
	var sun_rot: Vector3 = p["orb_sun_rot"] if orb_start else p["surf_sun_rot"]
	var space_sun_v: Vector3 = (Basis.from_euler(Vector3(deg_to_rad(sun_rot.x), deg_to_rad(sun_rot.y), deg_to_rad(sun_rot.z))) * Vector3(0.0, 0.0, 1.0)).normalized()
	key_sun.light_color = p["orb_sun_col"] if orb_start else p["surf_sun_col"]
	key_sun.light_energy = float(p["orb_sun_e"] if orb_start else p["surf_sun_e"])
	key_sun.rotation_degrees = sun_rot

	fill_light.shadow_enabled = false
	fill_light.light_color = p["orb_fill_col"] if orb_start else p["surf_fill_col"]
	fill_light.light_energy = float(p["orb_fill_e"] if orb_start else p["surf_fill_e"])
	fill_light.rotation_degrees = Vector3(24.0, 128.0, 0.0) if orb_start else Vector3(16.0, 134.0, 0.0)

	var sky := Sky.new()
	var sm := ShaderMaterial.new()
	sm.shader = _unified_sky_shader
	sm.set_shader_parameter("nebula_a", p["nebula_a"])
	sm.set_shader_parameter("nebula_b", p["nebula_b"])
	sm.set_shader_parameter("haze_tint", p["haze_tint"])
	sm.set_shader_parameter("nebula_strength", float(p["nebula_strength"]))

	var ptex := _load_tex(str(p["tex"]))
	if ptex != null:
		sm.set_shader_parameter("planet_tex", ptex)
		sm.set_shader_parameter("planet_enabled", 1.0)
	else:
		sm.set_shader_parameter("planet_enabled", 0.0)
	sm.set_shader_parameter("planet_alpha", 1.0 if orb_start else 0.0)
	sm.set_shader_parameter("planet_dir", p["planet_dir"])
	sm.set_shader_parameter("planet_roll", float(p["planet_roll"]))
	sm.set_shader_parameter("planet_ang_rad", float(p["planet_ang_rad"]))
	sm.set_shader_parameter("planet_disc_r", float(p["disc_r"]))
	sm.set_shader_parameter("planet_gain", float(p["planet_gain"]))
	sm.set_shader_parameter("planet_limb_gain", float(p["planet_limb_gain"]))
	sm.set_shader_parameter("planet_atmo_col", p["planet_atmo_col"])
	sm.set_shader_parameter("planet_sun_dir", space_sun_v)
	sm.set_shader_parameter("space_sun_dir", space_sun_v)
	sm.set_shader_parameter("space_sun_col", p["orb_sun_col"])
	sm.set_shader_parameter("space_sun_gain", 0.0 if theater == "hangar" else 1.0)
	sm.set_shader_parameter("planet_shield_strength", float(p["planet_shield"]))

	var m_path: String = str(p.get("moon_tex", ""))
	if not m_path.is_empty():
		var mtex := _load_tex(m_path)
		if mtex != null:
			sm.set_shader_parameter("moon_tex", mtex)
			sm.set_shader_parameter("moon_enabled", 1.0)
			sm.set_shader_parameter("moon_dir", p["moon_dir"])
			sm.set_shader_parameter("moon_ang_rad", float(p["moon_ang_rad"]))
			sm.set_shader_parameter("moon_disc_r", float(p["moon_disc_r"]))
			sm.set_shader_parameter("moon_gain", float(p["moon_gain"]))
			sm.set_shader_parameter("moon_atmo_col", p["moon_atmo_col"])
	else:
		sm.set_shader_parameter("moon_enabled", 0.0)

	var sky_map := {
		"hoth": "res://assets/skyboxes/sky_hoth.jpg",
		"bespin_sunset": "res://assets/skyboxes/sky_bespin_sunset.jpg",
		"bespin_day": "res://assets/skyboxes/sky_bespin_day.jpg",
		"scarif": "res://assets/skyboxes/sky_scarif.jpg",
		"chandrila": "res://assets/skyboxes/sky_scarif.jpg",
		"corellia": "res://assets/skyboxes/sky_scarif.jpg",
		"thyferra": "res://assets/skyboxes/sky_scarif.jpg",
		"mon_calamari": "res://assets/skyboxes/sky_scarif.jpg",
		"geonosis": "res://assets/skyboxes/sky_geonosis.jpg",
		"kessel": "res://assets/skyboxes/sky_geonosis.jpg",
		"sullust": "res://assets/skyboxes/sky_sullust.jpg",
		"mandalore": "res://assets/skyboxes/sky_mandalore.jpg",
		"jakku": "res://assets/skyboxes/sky_jakku.jpg",
	}
	var stex_path: String = str(sky_map.get(theater, ""))
	var stex: Texture2D = _load_tex(stex_path) if not stex_path.is_empty() else null
	if stex != null:
		sm.set_shader_parameter("atmo_sky_tex", stex)
		sm.set_shader_parameter("atmo_sky_tex_enabled", 1.0)
	else:
		sm.set_shader_parameter("atmo_sky_tex_enabled", 0.0)

	sm.set_shader_parameter("atmo_blend", atmo_b)
	sm.set_shader_parameter("cloud_veil", 0.0)
	sm.set_shader_parameter("zenith_col", p["zenith_col"])
	sm.set_shader_parameter("mid_col", p["mid_col"])
	sm.set_shader_parameter("horizon_col", p["horizon_col"])
	sm.set_shader_parameter("ground_col", p["ground_col"])
	sm.set_shader_parameter("cloud_lit_col", p["cloud_lit_col"])
	sm.set_shader_parameter("cloud_shd_col", p["cloud_shd_col"])
	sm.set_shader_parameter("sun_dir", p["sun_dir"])
	sm.set_shader_parameter("sun_col", p["sun_col"])
	sm.set_shader_parameter("sun_size", float(p["sun_size"]))
	sm.set_shader_parameter("sun_gain", float(p["sun_gain"]))
	sm.set_shader_parameter("sun2_dir", p["sun2_dir"])
	sm.set_shader_parameter("sun2_col", p["sun2_col"])
	sm.set_shader_parameter("sun2_strength", float(p["sun2_strength"]))
	sm.set_shader_parameter("cloud_cover", float(p["cloud_cover"]))
	sm.set_shader_parameter("cloud_scale", float(p["cloud_scale"]))
	sm.set_shader_parameter("cloud_sharpness", float(p["cloud_sharpness"]))
	sm.set_shader_parameter("mie_strength", float(p["mie_strength"]))
	sm.set_shader_parameter("sky_gain", float(p["sky_gain"]))
	sm.set_shader_parameter("atmo_moon_enabled", float(p["atmo_moon_enabled"]))
	sm.set_shader_parameter("atmo_moon_dir", p["atmo_moon_dir"])
	sm.set_shader_parameter("atmo_moon_ang", float(p["atmo_moon_ang"]))
	sm.set_shader_parameter("atmo_moon_col", p["atmo_moon_col"])
	sm.set_shader_parameter("atmo_moon_alpha", float(p["atmo_moon_alpha"]))
	sm.set_shader_parameter("atmo_moon2_enabled", float(p["atmo_moon2_enabled"]))
	sm.set_shader_parameter("atmo_moon2_dir", p["atmo_moon2_dir"])
	sm.set_shader_parameter("atmo_moon2_ang", float(p["atmo_moon2_ang"]))
	sm.set_shader_parameter("atmo_moon2_col", p["atmo_moon2_col"])
	sm.set_shader_parameter("atmo_moon2_alpha", float(p["atmo_moon2_alpha"]))

	if theater == "scarif":
		var ds_tex: Texture2D = _load_tex("res://assets/planets/death_star_1_globe.png")
		if ds_tex != null:
			sm.set_shader_parameter("scarif_ds_tex", ds_tex)
	sm.set_shader_parameter("scarif_ds_alpha", 0.0)
	sm.set_shader_parameter("scarif_ds_dir", Vector3(-0.22, 0.24, -0.94).normalized())
	sm.set_shader_parameter("scarif_ds_ang", 0.38)
	sm.set_shader_parameter("starkiller_dark_t", 0.0)

	sky.sky_material = sm
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	world_env.environment = env

func set_scarif_surface_death_star(world_env: WorldEnvironment, alpha: float) -> void:
	if world_env == null or world_env.environment == null or world_env.environment.sky == null:
		return
	var sm: ShaderMaterial = world_env.environment.sky.sky_material as ShaderMaterial
	if sm == null:
		return
	var a: float = clampf(alpha, 0.0, 1.0)
	if a > 0.005:
		var existing_tex: Variant = sm.get_shader_parameter("scarif_ds_tex")
		if existing_tex == null:
			var ds_tex: Texture2D = _load_tex("res://assets/planets/death_star_1_globe.png")
			if ds_tex != null:
				sm.set_shader_parameter("scarif_ds_tex", ds_tex)
	sm.set_shader_parameter("scarif_ds_alpha", a)

func apply_starkiller_drain(world_env: WorldEnvironment, key_sun: DirectionalLight3D, fill_light: DirectionalLight3D, drain_t: float) -> void:
	var t: float = clampf(drain_t, 0.0, 1.0)
	var twi_k: float = clampf(t * 2.0, 0.0, 1.0)
	var ngt_k: float = clampf((t - 0.48) / 0.52, 0.0, 1.0)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		if env.sky != null:
			var sm: ShaderMaterial = env.sky.sky_material as ShaderMaterial
			if sm != null:
				sm.set_shader_parameter("starkiller_dark_t", t)
		env.ambient_light_energy = lerpf(0.30, 0.08, t)
		var fog_day: Color = Color(0.76, 0.84, 0.92)
		var fog_twi: Color = Color(0.46, 0.18, 0.12)
		var fog_ngt: Color = Color(0.05, 0.05, 0.10)
		var cur_fog: Color = fog_day.lerp(fog_twi, twi_k).lerp(fog_ngt, ngt_k)
		env.fog_light_color = cur_fog
		env.fog_light_energy = lerpf(1.14, 0.42, t)
		if env.volumetric_fog_enabled:
			env.volumetric_fog_albedo = cur_fog
		env.tonemap_exposure = lerpf(0.90, 1.04, ngt_k)
	if key_sun != null:
		var sun_day: Color = Color(0.98, 0.97, 1.0)
		var sun_twi: Color = Color(1.0, 0.34, 0.14)
		var sun_ngt: Color = Color(0.34, 0.24, 0.46)
		key_sun.light_color = sun_day.lerp(sun_twi, twi_k).lerp(sun_ngt, ngt_k)
		key_sun.light_energy = lerpf(3.2, 0.22, t)
	if fill_light != null:
		var fill_day: Color = Color(0.52, 0.74, 0.98)
		var fill_twi: Color = Color(0.78, 0.26, 0.16)
		var fill_ngt: Color = Color(0.26, 0.14, 0.28)
		fill_light.light_color = fill_day.lerp(fill_twi, twi_k).lerp(fill_ngt, ngt_k)
		fill_light.light_energy = lerpf(0.52, 0.14, t)

func _disable_shadow_recursive(node: Node) -> void:
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadow_recursive(ch)

func _add_sky_cap_glows(cap_node: Node3D, extent: float, glow_col: Color, offsets: Array) -> void:
	var gmat := StandardMaterial3D.new()
	gmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	gmat.albedo_color = glow_col
	gmat.emission_enabled = true
	gmat.emission = glow_col
	gmat.emission_energy_multiplier = 4.6
	for ov in offsets:
		var o: Vector3 = ov
		var mi := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = extent * 0.036
		sm.height = extent * 0.072
		sm.radial_segments = 10
		sm.rings = 6
		mi.mesh = sm
		mi.position = o * extent
		mi.material_override = gmat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cap_node.add_child(mi)

func _apply_skybox_aerial_perspective(node: Node, sdir: Vector3, scol: Color, haze_low: Color, haze_high: Color, atmo_d: float, min_f: float, max_f: float, mie_g: float) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var h_alb := _load_tex("res://assets/textures/imperial_hull_albedo.jpg")
			var h_nrm := _load_tex("res://assets/textures/imperial_hull_normal.jpg")
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				var b_tex: Texture2D = null
				var b_col := Color(0.76, 0.79, 0.84)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					var mlow := sm.resource_name.to_lower()
					if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED or ("glow" in mlow) or ("engine" in mlow):
						continue
					b_tex = sm.albedo_texture
					b_col = sm.albedo_color
				var sh_mat := ShaderMaterial.new()
				sh_mat.shader = _skybox_cap_atmo_shader
				if b_tex != null:
					sh_mat.set_shader_parameter("base_tex", b_tex)
					sh_mat.set_shader_parameter("has_base_tex", 1.0)
				else:
					sh_mat.set_shader_parameter("has_base_tex", 0.0)
				sh_mat.set_shader_parameter("base_col", b_col)
				if h_alb != null:
					sh_mat.set_shader_parameter("hull_tex", h_alb)
				if h_nrm != null:
					sh_mat.set_shader_parameter("hull_norm", h_nrm)
				sh_mat.set_shader_parameter("tri_scale", 0.0045)
				sh_mat.set_shader_parameter("sun_dir", sdir.normalized())
				sh_mat.set_shader_parameter("sun_col", scol)
				sh_mat.set_shader_parameter("haze_low_col", haze_low)
				sh_mat.set_shader_parameter("haze_high_col", haze_high)
				sh_mat.set_shader_parameter("atmo_density", atmo_d)
				sh_mat.set_shader_parameter("min_fade", min_f)
				sh_mat.set_shader_parameter("max_fade", max_f)
				sh_mat.set_shader_parameter("mie_gain", mie_g)
				sh_mat.set_shader_parameter("detail_blend", 0.58)
				mi.set_surface_override_material(s, sh_mat)
	for ch in node.get_children():
		_apply_skybox_aerial_perspective(ch, sdir, scol, haze_low, haze_high, atmo_d, min_f, max_f, mie_g)

func build_skybox_battle(theater_id: String, era: String, _sun_d: Vector3, haze_col: Color) -> Node3D:
	var root := Node3D.new()
	root.name = "SkyboxCapitalBattle"
	var rng := RandomNumberGenerator.new()
	rng.seed = 77 + theater_id.hash()

	var p := get_theater_profile(theater_id)
	var sun_dir_v: Vector3 = (p.get("sun_dir", _sun_d) as Vector3).normalized()
	var sun_col_v: Color = p.get("sun_col", Color(1.0, 0.92, 0.72))
	var haze_low: Color = p.get("horizon_col", haze_col)
	var haze_high: Color = p.get("mid_col", haze_col)
	var atmo_d: float = 0.00026
	var min_f: float = 0.42
	var max_f: float = 0.76
	var mie_g: float = 0.34
	match theater_id:
		"bespin_sunset":
			haze_low = Color(1.0, 0.78, 0.50)
			haze_high = Color(0.86, 0.64, 0.58)
			atmo_d = 0.00024
			min_f = 0.34
			max_f = 0.74
			mie_g = 0.40
		"bespin_day":
			haze_low = Color(0.96, 0.93, 0.86)
			haze_high = Color(0.68, 0.82, 0.94)
			atmo_d = 0.00024
			min_f = 0.35
			max_f = 0.74
			mie_g = 0.30
		"hoth":
			haze_low = Color(0.88, 0.94, 1.0)
			haze_high = Color(0.56, 0.76, 0.95)
			atmo_d = 0.00014
			min_f = 0.24
			max_f = 0.56
			mie_g = 0.16
		"scarif":
			haze_low = Color(0.76, 0.92, 1.0)
			haze_high = Color(0.38, 0.70, 0.94)
			atmo_d = 0.00014
			min_f = 0.24
			max_f = 0.56
			mie_g = 0.16
		"geonosis":
			haze_low = Color(0.94, 0.78, 0.46)
			haze_high = Color(0.84, 0.66, 0.36)
			atmo_d = 0.00018
			min_f = 0.28
			max_f = 0.62
			mie_g = 0.24
		"tatooine":
			haze_low = Color(0.98, 0.86, 0.64)
			haze_high = Color(0.56, 0.76, 0.94)
			atmo_d = 0.00023
			min_f = 0.34
			max_f = 0.74
			mie_g = 0.32

	var is_cw := (era == "clone_wars" or theater_id == "geonosis")
	var cap_specs: Array = []
	if is_cw:
		cap_specs = [
			["res://assets/fotg/venator.glb", 1750.0, Vector3(1720.0, 1520.0, -4000.0), Vector3(-6.0, -104.0, 8.0)],
			["res://assets/og/providence.glb", 1620.0, Vector3(-1680.0, 1560.0, -4100.0), Vector3(5.0, 106.0, -8.0)],
			["res://assets/fotg/lucrehulk.glb", 1650.0, Vector3(0.0, 1820.0, -5650.0), Vector3(-8.0, 18.0, 0.0)],
		]
	elif theater_id == "scarif":
		cap_specs = [
			["res://assets/fotg/isd.glb", 1680.0, Vector3(-1560.0, 1280.0, -3950.0), Vector3(-6.0, 104.0, -6.0)],
			["res://assets/fotg/shield-gate.glb", 1320.0, Vector3(420.0, 1780.0, -5150.0), Vector3(4.0, -12.0, 0.0)],
			["res://assets/fotg/isd.glb", 1220.0, Vector3(1680.0, 1340.0, -4450.0), Vector3(5.0, -102.0, 6.0)],
			["res://assets/fotg/nebulon-b.glb", 540.0, Vector3(-420.0, 1460.0, -4500.0), Vector3(2.0, 96.0, -4.0)],
		]
	else:
		cap_specs = [
			["res://assets/fotg/isd.glb", 1720.0, Vector3(-1680.0, 1240.0, -3900.0), Vector3(-6.0, 102.0, -8.0)],
			["res://assets/fotg/homeone.glb", 1580.0, Vector3(1560.0, 1300.0, -3950.0), Vector3(5.0, -104.0, 7.0)],
			["res://assets/fotg/isd.glb", 1220.0, Vector3(-120.0, 1800.0, -5650.0), Vector3(-8.0, -104.0, 6.0)],
		]

	for cs in cap_specs:
		var m := ShipCatalog.instantiate_glb(str(cs[0]), float(cs[1]), 180.0)
		if theater_id == "scarif" and "shield-gate.glb" in str(cs[0]):
			m.name = "SkyboxScarifShieldGate"
		m.position = cs[2]
		m.rotation_degrees = cs[3]
		_disable_shadow_recursive(m)
		_apply_skybox_aerial_perspective(m, sun_dir_v, sun_col_v, haze_low, haze_high, atmo_d, min_f, max_f, mie_g)
		root.add_child(m)

	# 26 colossal capital turbolaser broadsides between the fleets (1 MultiMesh draw call!)
	var b_mm := MultiMesh.new()
	b_mm.transform_format = MultiMesh.TRANSFORM_3D
	b_mm.use_colors = true
	var b_bm := BoxMesh.new()
	b_bm.size = Vector3(5.5, 5.5, 190.0)
	b_mm.mesh = b_bm
	var b_cnt := 26
	b_mm.instance_count = b_cnt
	var col_a := Color(0.28, 0.80, 1.0) if is_cw else Color(0.28, 1.0, 0.36)
	var col_b := Color(1.0, 0.24, 0.16)
	for i in range(b_cnt):
		var go_right := (i % 2 == 0)
		var start_p := Vector3(rng.randf_range(-1100.0, 1100.0), rng.randf_range(1160.0, 1640.0), rng.randf_range(-4700.0, -3650.0))
		var dir := Vector3(1.0 if go_right else -1.0, rng.randf_range(-0.14, 0.14), rng.randf_range(-0.22, 0.22)).normalized()
		var bb := Basis().looking_at(dir, Vector3.UP)
		b_mm.set_instance_transform(i, Transform3D(bb, start_p))
		b_mm.set_instance_color(i, (col_a if go_right else col_b) * 4.2)

	var b_mat := StandardMaterial3D.new()
	b_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	b_mat.vertex_color_use_as_albedo = true
	var b_mmi := MultiMeshInstance3D.new()
	b_mmi.name = "SkyTurbolasers"
	b_mmi.multimesh = b_mm
	b_mmi.material_override = b_mat
	b_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	b_mmi.custom_aabb = AABB(Vector3(-4500.0, -500.0, -5500.0), Vector3(9000.0, 3500.0, 6500.0))
	root.add_child(b_mmi)

	# Rising dark battle smoke & soft ember plumes from the distant damaged capital ships (no hard spheres!)
	var smoke_pts: Array = [
		Vector3(-220.0, 1770.0, -5570.0),
		Vector3(40.0, 1760.0, -5610.0),
	] if not is_cw else [
		Vector3(-140.0, 1770.0, -5600.0),
		Vector3(240.0, 1810.0, -5670.0),
	]
	root.add_child(build_smoke_plumes(
		smoke_pts,
		haze_high.lerp(Color(0.36, 0.32, 0.34), 0.42), haze_low.lerp(Color(0.80, 0.74, 0.68), 0.55), Color(1.0, 0.58, 0.24)
	))
	return root

func build_orbital_planet(_radius: float, _base_a: Color, _base_b: Color, _atmo: Color, _city_lights: float, _sun_dir: Vector3, _cloud_cover: float = 0.56) -> Node3D:
	# Kept for backward compatibility; all orbital planets now render directly inside ORBITAL_ATMO_SKY_SHADER.
	return Node3D.new()

func build_cloud_sea(size_val: float, top_c: Color, mid_c: Color, shadow_c: Color, sun_t: Color, sun_d: Vector3 = Vector3(-0.48, 0.24, -0.84)) -> MeshInstance3D:
	var sea_tex := _load_tex("res://assets/vfx/cloud_sea_topdown.jpg")
	var mi := MeshInstance3D.new()
	mi.name = "CloudSea"
	var pm := PlaneMesh.new()
	pm.size = Vector2(size_val, size_val)
	pm.subdivide_width = 4
	pm.subdivide_depth = 4
	mi.mesh = pm
	var sm := ShaderMaterial.new()
	sm.shader = _cloud_sea_shader
	if sea_tex != null:
		sm.set_shader_parameter("cloud_sea_tex", sea_tex)
	sm.set_shader_parameter("top_col", top_c)
	sm.set_shader_parameter("mid_col", mid_c)
	sm.set_shader_parameter("shadow_col", shadow_c)
	sm.set_shader_parameter("sun_tint", sun_t)
	sm.set_shader_parameter("haze_col", mid_c.lerp(sun_t, 0.45))
	sm.set_shader_parameter("sun_dir", sun_d.normalized())
	sm.set_shader_parameter("uv_scale", 4.2)
	sm.set_shader_parameter("layer_opacity", 0.96)
	sm.set_shader_parameter("layer_offset", 0.0)
	mi.material_override = sm
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var is_mob: bool = is_mobile_gfx()
	if not is_compact:
		var lower := MeshInstance3D.new()
		lower.name = "CloudSeaLower"
		var pm2 := PlaneMesh.new()
		pm2.size = Vector2(size_val * 1.18, size_val * 1.18)
		pm2.subdivide_width = 4
		pm2.subdivide_depth = 4
		lower.mesh = pm2
		lower.position = Vector3(0.0, -85.0, 0.0)
		var sm2 := ShaderMaterial.new()
		sm2.shader = _cloud_sea_shader
		if sea_tex != null:
			sm2.set_shader_parameter("cloud_sea_tex", sea_tex)
		sm2.set_shader_parameter("top_col", mid_c.lerp(top_c, 0.35))
		sm2.set_shader_parameter("mid_col", shadow_c.lerp(mid_c, 0.65))
		sm2.set_shader_parameter("shadow_col", shadow_c.darkened(0.18))
		sm2.set_shader_parameter("sun_tint", sun_t * 0.72)
		sm2.set_shader_parameter("haze_col", mid_c.lerp(sun_t, 0.45))
		sm2.set_shader_parameter("sun_dir", sun_d.normalized())
		sm2.set_shader_parameter("uv_scale", 2.9)
		sm2.set_shader_parameter("layer_opacity", 0.92)
		sm2.set_shader_parameter("layer_offset", 0.37)
		lower.material_override = sm2
		lower.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.add_child(lower)
	return mi

func _build_sprite_multimesh(node_name: String, tex_path: String, items: Array, params: Dictionary) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	mm.mesh = qm
	mm.instance_count = items.size()
	for i in range(items.size()):
		var it: Dictionary = items[i]
		mm.set_instance_transform(i, it["xf"] as Transform3D)
		mm.set_instance_custom_data(i, it["cust"] as Color)

	var mat := ShaderMaterial.new()
	mat.shader = _cloud_sprite_shader
	var tex := _load_tex(tex_path)
	if tex != null:
		mat.set_shader_parameter("cloud_tex", tex)
	for k in params.keys():
		mat.set_shader_parameter(str(k), params[k])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = node_name
	mmi.multimesh = mm
	mmi.material_override = mat
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.custom_aabb = AABB(Vector3(-5000.0, -1500.0, -5000.0), Vector3(10000.0, 3000.0, 10000.0))
	return mmi

func build_volumetric_cloud_banks(palette: Dictionary, seed_val: int = 7) -> Node3D:
	var root := Node3D.new()
	root.name = "VolumetricCloudBanks"
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val

	var top_c: Color = palette.get("top", Color(1.0, 0.90, 0.62))
	var mid_c: Color = palette.get("mid", Color(0.86, 0.48, 0.24))
	var shd_c: Color = palette.get("shadow", Color(0.28, 0.14, 0.20))
	var sun_t: Color = palette.get("sun_tint", Color(1.0, 0.90, 0.58))
	var haze_c: Color = palette.get("haze", Color(0.98, 0.62, 0.26))
	var sdir: Vector3 = (palette.get("sun_dir", Vector3(-0.48, 0.24, -0.84)) as Vector3).normalized()

	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var is_mob: bool = is_mobile_gfx()
	var sc_mul: float = 0.82 if is_compact else 1.0
	var ref_cam := Vector3(0.0, 125.0, 420.0)
	var items_a: Array = []
	var items_b: Array = []

	# Towering flanking cumulus canyon walls left & right
	var wall_cnt: int = 6 if is_compact else 20
	for _i in range(wall_cnt):
		for side_sign in [-1.0, 1.0]:
			var sgn: float = float(side_sign)
			var pos := Vector3(
				sgn * rng.randf_range(340.0, 1240.0),
				rng.randf_range(-175.0, 95.0),
				rng.randf_range(-1680.0, 160.0)
			)
			var h_frac := clampf((pos.y + 190.0) / 310.0, 0.0, 1.0)
			var w := rng.randf_range(380.0, 680.0) * sc_mul
			var h := w * rng.randf_range(0.68, 0.95)
			var flip := 1.0 if rng.randf() > 0.5 else 0.0
			var it := {"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.84, 1.0), 0.0)}
			if rng.randf() < 0.52:
				items_a.append(it)
			else:
				items_b.append(it)

	# Dense low billowing cumulus pillows wrapping Cloud City spire & foreground cloud abyss
	var low_cnt: int = 10 if is_compact else 34
	for _i in range(low_cnt):
		var pos := Vector3(
			rng.randf_range(-780.0, 780.0),
			rng.randf_range(-205.0, -32.0),
			rng.randf_range(-1420.0, 260.0)
		)
		if absf(pos.x) < 180.0 and pos.z > 210.0 and pos.y > -75.0:
			continue
		var h_frac := clampf((pos.y + 210.0) / 220.0, 0.0, 1.0)
		var w := rng.randf_range(420.0, 760.0) * sc_mul
		var h := w * rng.randf_range(0.54, 0.78)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		var it := {"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.86, 1.0), 0.0)}
		if rng.randf() < 0.38:
			items_a.append(it)
		else:
			items_b.append(it)

	# Majestic sunlit cumulus ridge rising behind Cloud City toward the sunset/sun
	var ridge_cnt: int = 8 if is_compact else 26
	for _i in range(ridge_cnt):
		var pos := Vector3(
			rng.randf_range(-1850.0, 1850.0),
			rng.randf_range(-120.0, 155.0),
			rng.randf_range(-2200.0, -1380.0)
		)
		var h_frac := clampf((pos.y + 120.0) / 280.0, 0.0, 1.0)
		var w := rng.randf_range(620.0, 1080.0) * sc_mul
		var h := w * rng.randf_range(0.62, 0.88)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		var it := {"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.82, 0.98), 0.0)}
		if rng.randf() < 0.55:
			items_a.append(it)
		else:
			items_b.append(it)

	items_a.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))
	items_b.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var shared_params := {
		"top_col": top_c,
		"mid_col": mid_c,
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": haze_c,
		"sun_dir": sdir,
		"opacity": 0.92,
		"wind_speed": 0.0,
		"near_start": 65.0,
		"near_end": 185.0,
		"far_start": 900.0,
		"far_end": 3400.0,
	}
	if items_a.size() > 0:
		root.add_child(_build_sprite_multimesh("CloudBanksA", "res://assets/vfx/cloud_cumulus_a.png", items_a, shared_params))
	if items_b.size() > 0:
		root.add_child(_build_sprite_multimesh("CloudBanksB", "res://assets/vfx/cloud_cumulus_b.png", items_b, shared_params))
	return root

func build_sky_cumulus_layer(palette: Dictionary, seed_val: int = 31) -> Node3D:
	var root := Node3D.new()
	root.name = "SkyCumulusLayer"
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val

	var top_c: Color = palette.get("top", Color(1.0, 1.0, 0.99))
	var mid_c: Color = palette.get("mid", Color(0.84, 0.92, 0.98))
	var shd_c: Color = palette.get("shadow", Color(0.42, 0.58, 0.76))
	var sun_t: Color = palette.get("sun_tint", Color(1.0, 0.96, 0.84))
	var haze_c: Color = palette.get("haze", Color(0.76, 0.90, 0.98))
	var sdir: Vector3 = (palette.get("sun_dir", Vector3(-0.32, 0.44, -0.84)) as Vector3).normalized()

	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var is_mob: bool = is_mobile_gfx()
	var cnt: int = 22 if is_compact else 40
	var ref_cam := Vector3(0.0, 125.0, 420.0)
	var items_a: Array = []
	var items_b: Array = []
	for i in range(cnt):
		var ang := float(i) * (TAU / float(cnt)) + rng.randf_range(-0.10, 0.10)
		var rad := rng.randf_range(1450.0, 2850.0)
		var py := rng.randf_range(240.0, 620.0)
		var pos := Vector3(sin(ang) * rad, py, -cos(ang) * rad)
		var h_frac := clampf((py - 240.0) / 380.0, 0.0, 1.0)
		var w := rng.randf_range(460.0, 920.0)
		var h := w * rng.randf_range(0.52, 0.78)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		var it := {"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.84, 0.98), 0.0)}
		if rng.randf() < 0.50:
			items_a.append(it)
		else:
			items_b.append(it)

	items_a.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))
	items_b.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var params := {
		"top_col": top_c,
		"mid_col": mid_c,
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": haze_c,
		"sun_dir": sdir,
		"opacity": 0.88,
		"wind_speed": 0.0,
		"near_start": 180.0,
		"near_end": 420.0,
		"far_start": 1500.0,
		"far_end": 4400.0,
	}
	if items_a.size() > 0:
		root.add_child(_build_sprite_multimesh("CloudCumulusSkyA", "res://assets/vfx/cloud_cumulus_a.png", items_a, params))
	if items_b.size() > 0:
		root.add_child(_build_sprite_multimesh("CloudCumulusSkyB", "res://assets/vfx/cloud_cumulus_b.png", items_b, params))
	return root

func build_sandstorm(sun_dir: Vector3, haze_col: Color, seed_val: int = 99, wisp_count: int = -1) -> Node3D:
	var root := Node3D.new()
	root.name = "DesertSandstormWisps" if wisp_count > 0 else "GeonosisSandstorm"
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val

	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var ref_cam := Vector3(0.0, -35.0, 260.0)
	var sdir := sun_dir.normalized()

	var is_subtle: bool = wisp_count > 0
	var b_cnt: int = maxi(1, int(ceil(float(wisp_count) * 0.5))) if is_subtle else (55 if is_compact else 85)
	var g_cnt: int = maxi(0, wisp_count - b_cnt) if is_subtle else (35 if is_compact else 55)

	var billows: Array = []
	for _i in range(b_cnt):
		var pos := Vector3(
			rng.randf_range(-1350.0, 1350.0),
			rng.randf_range(-130.0, -96.0) if is_subtle else rng.randf_range(-118.0, 18.0),
			rng.randf_range(-1350.0, 220.0)
		)
		var h_frac := clampf((pos.y + 130.0) / 48.0, 0.0, 1.0) if is_subtle else clampf((pos.y + 118.0) / 136.0, 0.0, 1.0)
		var w := rng.randf_range(260.0, 440.0) if is_subtle else rng.randf_range(340.0, 620.0)
		var h := rng.randf_range(34.0, 68.0) if is_subtle else rng.randf_range(95.0, 185.0)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		billows.append({"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.75, 1.0), 0.0)})
	billows.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var gusts: Array = []
	for _i in range(g_cnt):
		var pos := Vector3(
			rng.randf_range(-1100.0, 1100.0),
			rng.randf_range(-132.0, -104.0) if is_subtle else rng.randf_range(-115.0, -15.0),
			rng.randf_range(-950.0, 180.0)
		)
		var h_frac := clampf((pos.y + 132.0) / 36.0, 0.0, 1.0) if is_subtle else clampf((pos.y + 115.0) / 100.0, 0.0, 1.0)
		var w := rng.randf_range(160.0, 280.0) if is_subtle else rng.randf_range(180.0, 320.0)
		var h := rng.randf_range(22.0, 44.0) if is_subtle else rng.randf_range(42.0, 90.0)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		gusts.append({"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, rng.randf_range(0.70, 1.0), 0.0)})
	gusts.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var top_c := Color(0.98, 0.86, 0.58) if is_subtle else Color(0.96, 0.82, 0.48)
	var mid_c := Color(0.86, 0.68, 0.40) if is_subtle else Color(0.80, 0.54, 0.28)
	var shd_c := Color(0.64, 0.46, 0.24) if is_subtle else Color(0.56, 0.34, 0.16)
	var b_op: float = 0.14 if is_subtle else 0.32
	var g_op: float = 0.11 if is_subtle else 0.24

	if billows.size() > 0:
		root.add_child(_build_sprite_multimesh("SandstormMistVeils", "res://assets/vfx/cloud_wisp_bank.png", billows, {
			"top_col": top_c,
			"mid_col": mid_c,
			"shadow_col": shd_c,
			"sun_tint": Color(1.0, 0.92, 0.58),
			"haze_col": haze_col,
			"sun_dir": sdir,
			"opacity": b_op,
			"wind_speed": 18.0 if is_subtle else 24.0,
			"wrap_span": 2800.0 if is_subtle else 3000.0,
			"near_start": 55.0 if is_subtle else 45.0,
			"near_end": 165.0 if is_subtle else 155.0,
			"far_start": 700.0,
			"far_end": 2800.0,
		}))
	if gusts.size() > 0:
		root.add_child(_build_sprite_multimesh("SandstormGusts", "res://assets/vfx/cloud_wisp_bank.png", gusts, {
			"top_col": top_c,
			"mid_col": mid_c,
			"shadow_col": shd_c,
			"sun_tint": Color(1.0, 0.92, 0.58),
			"haze_col": haze_col,
			"sun_dir": sdir,
			"opacity": g_op,
			"wind_speed": 46.0 if is_subtle else 72.0,
			"wrap_span": 2200.0,
			"near_start": 38.0 if is_subtle else 28.0,
			"near_end": 115.0 if is_subtle else 95.0,
			"far_start": 560.0,
			"far_end": 2200.0,
		}))
	return root

func build_cloud_ring(center: Vector3, top_c: Color, shd_c: Color, sun_t: Color, sun_d: Vector3) -> Node3D:
	var root := Node3D.new()
	root.name = "CloudDeckRing"
	var rng := RandomNumberGenerator.new()
	rng.seed = 2027
	var items: Array = []
	var cnt: int = 24 if VRManager.is_vr_or_preview() else 38
	var ref_cam := center + Vector3(0.0, 30.0, 500.0)
	for i in range(cnt):
		var ang := float(i) * 2.39996 + rng.randf_range(-0.18, 0.18)
		var rad := rng.randf_range(210.0, 720.0)
		var py := rng.randf_range(-60.0, 65.0)
		var pos := center + Vector3(cos(ang) * rad, py, sin(ang) * rad)
		var h_frac := clampf((py + 60.0) / 125.0, 0.0, 1.0)
		var w := rng.randf_range(260.0, 440.0)
		var h := w * rng.randf_range(0.68, 0.88)
		var flip := 1.0 if rng.randf() > 0.5 else 0.0
		items.append({"dist2": pos.distance_squared_to(ref_cam), "xf": Transform3D(Basis().scaled(Vector3(w, h, 1.0)), pos), "cust": Color(flip, h_frac, 0.94, 0.0)})
	items.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var mmi := _build_sprite_multimesh("CloudRingPuffs", "res://assets/vfx/cloud_cumulus_a.png", items, {
		"top_col": top_c,
		"mid_col": shd_c.lerp(top_c, 0.58),
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": top_c.lerp(shd_c, 0.35),
		"sun_dir": sun_d.normalized(),
		"opacity": 0.0,
		"wind_speed": 0.0,
		"near_start": 48.0,
		"near_end": 145.0,
		"far_start": 800.0,
		"far_end": 3000.0,
	})
	root.add_child(mmi)
	root.set_meta("cloud_ring_shader_mat", mmi.material_override)
	return root

func build_curving_missile_trails(curves: Array) -> Node3D:
	var root := Node3D.new()
	root.name = "CurvingMissileTrails"
	if curves.is_empty():
		return root
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 28
	var tip_pts: Array[Vector3] = []

	for ci in range(curves.size()):
		var cd: Dictionary = curves[ci]
		var p0: Vector3 = cd["start"]
		var p1: Vector3 = cd["ctrl1"]
		var p2: Vector3 = cd["ctrl2"]
		var p3: Vector3 = cd["end"]
		var w0: float = float(cd.get("w0", 0.85))
		var w1: float = float(cd.get("w1", 5.4))
		var wob: float = float(cd.get("wobble", 14.0))
		var phase: float = float(ci) * 1.73
		tip_pts.append(p3)

		var pts: Array[Vector3] = []
		for i in range(segs + 1):
			var t: float = float(i) / float(segs)
			var mt: float = 1.0 - t
			var bp: Vector3 = p0 * (mt * mt * mt) + p1 * (3.0 * mt * mt * t) + p2 * (3.0 * mt * t * t) + p3 * (t * t * t)
			var ramp: float = sin(t * PI)
			var osc := Vector3(
				sin(t * 11.5 + phase) * wob * ramp,
				cos(t * 9.2 + phase * 1.3) * wob * 0.55 * ramp,
				sin(t * 8.4 - phase * 0.7) * wob * 0.45 * ramp
			)
			pts.append(bp + osc)

		for i in range(segs):
			var t0: float = float(i) / float(segs)
			var t1: float = float(i + 1) / float(segs)
			var a: Vector3 = pts[i]
			var b: Vector3 = pts[i + 1]
			var tang: Vector3 = (b - a).normalized()
			var ref_v: Vector3 = Vector3.UP if absf(tang.y) < 0.90 else Vector3.RIGHT
			var s_a: Vector3 = tang.cross(ref_v).normalized()
			var s_b: Vector3 = tang.cross(s_a).normalized()
			# UV.y = 0 at active missile tip (end), UV.y = 1 at trailing launch smoke (start)
			var u0: float = 1.0 - t0
			var u1: float = 1.0 - t1
			var hw0: float = lerpf(w1, w0, t0) * 0.5
			var hw1: float = lerpf(w1, w0, t1) * 0.5

			for side in [s_a, s_b]:
				var sv: Vector3 = side
				var q00: Vector3 = a - sv * hw0
				var q10: Vector3 = a + sv * hw0
				var q01: Vector3 = b - sv * hw1
				var q11: Vector3 = b + sv * hw1
				st.set_uv(Vector2(0.0, u0)); st.add_vertex(q00)
				st.set_uv(Vector2(1.0, u0)); st.add_vertex(q10)
				st.set_uv(Vector2(1.0, u1)); st.add_vertex(q11)
				st.set_uv(Vector2(0.0, u0)); st.add_vertex(q00)
				st.set_uv(Vector2(1.0, u1)); st.add_vertex(q11)
				st.set_uv(Vector2(0.0, u1)); st.add_vertex(q01)

	var rib_mi := MeshInstance3D.new()
	rib_mi.mesh = st.commit()
	var rmat := ShaderMaterial.new()
	rmat.shader = _missile_ribbon_shader
	rib_mi.material_override = rmat
	rib_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	rib_mi.custom_aabb = AABB(Vector3(-2500.0, -400.0, -2500.0), Vector3(5000.0, 1400.0, 5000.0))
	root.add_child(rib_mi)

	# 2-draw-call blinding electric cyan-white rocket motor flares at every missile tip
	var core_mm := MultiMesh.new()
	core_mm.transform_format = MultiMesh.TRANSFORM_3D
	var csm := SphereMesh.new(); csm.radius = 1.8; csm.height = 3.6; csm.radial_segments = 10; csm.rings = 6
	core_mm.mesh = csm
	core_mm.instance_count = tip_pts.size()
	var halo_mm := MultiMesh.new()
	halo_mm.transform_format = MultiMesh.TRANSFORM_3D
	var hsm := SphereMesh.new(); hsm.radius = 4.4; hsm.height = 8.8; hsm.radial_segments = 10; hsm.rings = 6
	halo_mm.mesh = hsm
	halo_mm.instance_count = tip_pts.size()
	for i in range(tip_pts.size()):
		var xf := Transform3D(Basis.IDENTITY, tip_pts[i])
		core_mm.set_instance_transform(i, xf)
		halo_mm.set_instance_transform(i, xf)

	var cmat := StandardMaterial3D.new()
	cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cmat.albedo_color = Color(0.78, 0.96, 1.0)
	cmat.emission_enabled = true
	cmat.emission = Color(0.78, 0.96, 1.0)
	cmat.emission_energy_multiplier = 8.5
	var c_mmi := MultiMeshInstance3D.new()
	c_mmi.multimesh = core_mm
	c_mmi.material_override = cmat
	c_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(c_mmi)

	var hmat := StandardMaterial3D.new()
	hmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	hmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	hmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	hmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	hmat.albedo_color = Color(0.28, 0.80, 1.0, 0.48)
	hmat.emission_enabled = true
	hmat.emission = Color(0.28, 0.80, 1.0)
	hmat.emission_energy_multiplier = 4.5
	var h_mmi := MultiMeshInstance3D.new()
	h_mmi.multimesh = halo_mm
	h_mmi.material_override = hmat
	h_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(h_mmi)
	return root

func build_smoke_plumes(origins: Array, smoke_dark: Color, smoke_lit: Color, fire_col: Color, plume_height: float = 220.0, scale_mul: float = 1.0) -> Node3D:
	var root := Node3D.new()
	root.name = "BattlefieldSmokePlumes"
	var rng := RandomNumberGenerator.new()
	rng.seed = 42

	# Continuous billowing volumetric vertical smoke columns (2 crossed curved ribbons per origin)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var v_segs: int = 16
	var col_mat := ShaderMaterial.new()
	col_mat.shader = _smoke_column_shader
	col_mat.set_shader_parameter("smoke_dark", smoke_dark)
	col_mat.set_shader_parameter("smoke_lit", smoke_lit)
	col_mat.set_shader_parameter("fire_col", fire_col)

	for ov in origins:
		var o: Vector3 = ov
		var drift_x: float = rng.randf_range(38.0, 74.0) * scale_mul
		var drift_z: float = rng.randf_range(-24.0, 28.0) * scale_mul
		var ang_base: float = rng.randf() * PI
		for plane_i in range(2):
			var pa: float = ang_base + float(plane_i) * (PI * 0.5)
			var side := Vector3(cos(pa), 0.0, sin(pa))
			for si in range(v_segs):
				var t0: float = float(si) / float(v_segs)
				var t1: float = float(si + 1) / float(v_segs)
				var c0 := o + Vector3(drift_x * pow(t0, 1.35) + sin(t0 * 5.0 + pa) * 14.0 * scale_mul, t0 * plume_height, drift_z * pow(t0, 1.35))
				var c1 := o + Vector3(drift_x * pow(t1, 1.35) + sin(t1 * 5.0 + pa) * 14.0 * scale_mul, t1 * plume_height, drift_z * pow(t1, 1.35))
				var hw0: float = lerpf(24.0, 96.0, pow(t0, 0.72)) * scale_mul
				var hw1: float = lerpf(24.0, 96.0, pow(t1, 0.72)) * scale_mul
				st.set_uv(Vector2(0.0, t0)); st.add_vertex(c0 - side * hw0)
				st.set_uv(Vector2(1.0, t0)); st.add_vertex(c0 + side * hw0)
				st.set_uv(Vector2(1.0, t1)); st.add_vertex(c1 + side * hw1)
				st.set_uv(Vector2(0.0, t0)); st.add_vertex(c0 - side * hw0)
				st.set_uv(Vector2(1.0, t1)); st.add_vertex(c1 + side * hw1)
				st.set_uv(Vector2(0.0, t1)); st.add_vertex(c1 - side * hw1)

	var col_mi := MeshInstance3D.new()
	col_mi.mesh = st.commit()
	col_mi.material_override = col_mat
	col_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	col_mi.custom_aabb = AABB(Vector3(-4000.0, -1200.0, -4000.0), Vector3(8000.0, 2600.0, 8000.0))
	root.add_child(col_mi)

	# Soft overlapping fiery base core puffs anchoring each smoke column visually in 3D
	var xf_list: Array[Transform3D] = []
	var col_list: Array[Color] = []
	for ov in origins:
		var o: Vector3 = ov
		for s in range(3):
			var frac := float(s) / 2.0
			var pos := o + Vector3(frac * 14.0 * scale_mul, frac * 34.0 * scale_mul, frac * 8.0 * scale_mul)
			var sc := lerpf(56.0, 86.0, frac) * scale_mul
			xf_list.append(Transform3D(Basis().scaled(Vector3(sc, sc, sc)), pos))
			var c := fire_col.lerp(smoke_dark, frac * 0.85)
			c.a = (1.0 - frac * 0.42) * 0.56
			col_list.append(c)

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	mm.mesh = qm
	mm.instance_count = xf_list.size()
	for i in range(xf_list.size()):
		mm.set_instance_transform(i, xf_list[i])
		mm.set_instance_color(i, col_list[i])

	var smat := ShaderMaterial.new()
	smat.shader = _smoke_plume_shader
	var pt := _get_puff_tex()
	if pt != null:
		smat.set_shader_parameter("puff_tex", pt)

	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.material_override = smat
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.custom_aabb = AABB(Vector3(-4000.0, -1200.0, -4000.0), Vector3(8000.0, 2400.0, 8000.0))
	root.add_child(mmi)
	return root

static func build_volumetric_billow_plumes(
	positions: Array,
	heights: Array,
	radii: Array,
	dark_col: Color,
	ember_col: Color,
	wind_dir: Vector3 = Vector3(1.0, 0.0, 0.35),
	seed_val: int = 42
) -> Node3D:
	var root := Node3D.new()
	root.name = "VolumetricBillowPlumes"
	if positions.is_empty():
		return root

	var is_mob: bool = OS.has_feature("android") or OS.has_feature("ios")
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var sq: Node = (ml as SceneTree).root.get_node_or_null("SquadronState")
		if sq != null and sq.has_method("is_mobile_mode"):
			is_mob = bool(sq.call("is_mobile_mode"))

	if _vol_billow_plume_shader == null:
		_vol_billow_plume_shader = Shader.new()
		_vol_billow_plume_shader.code = VOLUMETRIC_BILLOW_PLUME_SHADER

	var wdir: Vector3 = wind_dir.normalized() if wind_dir.length_squared() > 0.0001 else Vector3(1.0, 0.0, 0.35).normalized()
	var w_up: Vector3 = Vector3.FORWARD if absf(wdir.y) > 0.95 else Vector3.UP
	var w_perp: Vector3 = w_up.cross(wdir).normalized()

	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var puff_cnt: int = 10 if is_mob else 13
	var ref_cam := Vector3(0.0, 125.0, 420.0)
	var items: Array = []
	var has_bounds: bool = false
	var bounds := AABB()

	for ci in range(positions.size()):
		var base_pos: Vector3 = positions[ci] as Vector3
		var col_h: float = float(heights[ci]) if ci < heights.size() else (float(heights[heights.size() - 1]) if not heights.is_empty() else 240.0)
		var base_r: float = float(radii[ci]) if ci < radii.size() else (float(radii[radii.size() - 1]) if not radii.is_empty() else 26.0)
		col_h = maxf(24.0, col_h)
		base_r = maxf(6.0, base_r)
		var col_phase: float = rng.randf_range(0.0, TAU)
		var step_h: float = col_h / float(puff_cnt)
		var min_d0: float = maxf(base_r * 1.95, step_h * 1.48)
		var min_d1: float = maxf(base_r * 4.65, step_h * 3.55)

		for pi in range(puff_cnt):
			var t: float = float(pi) / float(maxi(1, puff_cnt - 1))
			var y_off: float = lerpf(min_d0 * 0.24, col_h, pow(t, 0.92))
			var drift_dist: float = col_h * 0.62 * pow(t, 1.52)
			var meander: float = sin(t * 5.2 + col_phase) * base_r * (0.28 + t * 0.56)
			var jitter_v := Vector3(
				rng.randf_range(-0.14, 0.14),
				rng.randf_range(-0.08, 0.10),
				rng.randf_range(-0.14, 0.14)
			) * lerpf(base_r, base_r * 2.1, t)
			var p_pos: Vector3 = base_pos + Vector3(0.0, y_off, 0.0) + wdir * drift_dist + w_perp * meander + jitter_v

			var diam: float = lerpf(min_d0, min_d1, pow(t, 0.72)) * rng.randf_range(0.88, 1.16)
			var sx: float = diam * rng.randf_range(0.94, 1.18)
			var sy: float = diam * rng.randf_range(0.88, 1.08)
			var p_seed: float = rng.randf_range(0.02, 0.98)
			var p_rot: float = rng.randf_range(0.0, 1.0)
			var p_alpha: float = lerpf(0.92, 0.58, pow(t, 1.25)) * rng.randf_range(0.88, 1.0)
			var puff_box := AABB(p_pos - Vector3(sx, sy, sx) * 0.85, Vector3(sx, sy, sx) * 1.70)
			if not has_bounds:
				bounds = puff_box
				has_bounds = true
			else:
				bounds = bounds.merge(puff_box)

			items.append({
				"dist2": p_pos.distance_squared_to(ref_cam),
				"xf": Transform3D(Basis().scaled(Vector3(sx, sy, 1.0)), p_pos),
				"cust": Color(t, p_seed, p_rot, clampf(p_alpha, 0.0, 1.0)),
			})

	items.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["dist2"]) > float(b["dist2"]))

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	mm.mesh = qm
	mm.instance_count = items.size()
	for i in range(items.size()):
		var it: Dictionary = items[i]
		mm.set_instance_transform(i, it["xf"] as Transform3D)
		mm.set_instance_custom_data(i, it["cust"] as Color)

	var mat := ShaderMaterial.new()
	mat.shader = _vol_billow_plume_shader
	mat.set_shader_parameter("dark_col", dark_col)
	mat.set_shader_parameter("ember_col", ember_col)
	mat.set_shader_parameter("wind_dir", wdir)
	mat.set_shader_parameter("mobile_mode", 1.0 if is_mob else 0.0)

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "VolumetricPlumePuffs"
	mmi.multimesh = mm
	mmi.material_override = mat
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.custom_aabb = bounds.grow(180.0) if has_bounds else AABB(Vector3(-4000.0, -1200.0, -4000.0), Vector3(8000.0, 2600.0, 8000.0))
	root.add_child(mmi)
	return root

func build_weather_particles(kind: String) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.name = "WeatherGPU_" + kind
	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var is_mob: bool = is_mobile_gfx()
	p.local_coords = false
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	p.visibility_aabb = AABB(Vector3(-400.0, -200.0, -400.0), Vector3(800.0, 400.0, 800.0))

	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(175.0, 85.0, 175.0)
	pm.spread = 22.0

	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_DISABLED

	if kind == "rain":
		p.amount = 180 if is_mob else (420 if is_compact else 650)
		p.lifetime = 1.15
		pm.direction = Vector3(-0.22, -1.0, 0.0).normalized()
		pm.initial_velocity_min = 120.0
		pm.initial_velocity_max = 165.0
		pm.gravity = Vector3(-14.0, -45.0, 0.0)
		var bm := BoxMesh.new()
		bm.size = Vector3(0.08, 4.8, 0.08)
		p.draw_pass_1 = bm
		mat.albedo_color = Color(0.72, 0.86, 1.0, 0.36)
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	elif kind == "snow":
		p.amount = 130 if is_mob else (280 if is_compact else 420)
		p.lifetime = 4.2
		pm.direction = Vector3(0.45, -0.55, 0.2).normalized()
		pm.initial_velocity_min = 12.0
		pm.initial_velocity_max = 28.0
		pm.gravity = Vector3(8.0, -6.5, 4.0)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 3.2
		var sm := QuadMesh.new()
		sm.size = Vector2(0.48, 0.48)
		p.draw_pass_1 = sm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.albedo_color = Color(0.92, 0.96, 1.0, 0.62)
	elif kind == "spores":
		p.amount = 90 if is_mob else (200 if is_compact else 320)
		p.lifetime = 5.5
		pm.direction = Vector3(0.1, 1.0, -0.05).normalized()
		pm.initial_velocity_min = 3.5
		pm.initial_velocity_max = 11.0
		pm.gravity = Vector3(1.5, 2.2, 0.5)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 4.0
		var spm := QuadMesh.new()
		spm.size = Vector2(0.85, 0.85)
		p.draw_pass_1 = spm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(0.32, 0.92, 1.0, 0.68)
		mat.emission_enabled = true
		mat.emission = Color(0.28, 0.88, 1.0)
		mat.emission_energy_multiplier = 2.8
	else:
		p.amount = 85 if is_mob else (180 if is_compact else 260)
		p.lifetime = 3.8
		pm.direction = Vector3(0.65, 0.35, 0.15).normalized()
		pm.initial_velocity_min = 14.0
		pm.initial_velocity_max = 36.0
		pm.gravity = Vector3(6.0, 3.8, 0.0)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 3.6
		var em := QuadMesh.new()
		em.size = Vector2(0.55, 0.55)
		p.draw_pass_1 = em
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(1.0, 0.64, 0.22, 0.72)
		mat.emission_enabled = true
		mat.emission = Color(1.0, 0.54, 0.16)
		mat.emission_energy_multiplier = 3.2

	p.process_material = pm
	p.material_override = mat
	return p

static func make_aaa_terrain_material(
	biome: String,
	base_col: Color,
	cliff_col: Color,
	accent_col: Color = Color(0.0, 0.0, 0.0),
	detail_scale: float = 0.008
) -> ShaderMaterial:
	if _aaa_terrain_shader == null:
		_aaa_terrain_shader = Shader.new()
		_aaa_terrain_shader.code = AAA_TERRAIN_SHADER

	var is_mob: bool = OS.has_feature("android") or OS.has_feature("ios")
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var sq: Node = (ml as SceneTree).root.get_node_or_null("SquadronState")
		if sq != null and sq.has_method("is_mobile_mode"):
			is_mob = bool(sq.call("is_mobile_mode"))

	var b: String = biome.strip_edges().to_lower()
	var biome_id: int = 8
	var eff_accent: Color = accent_col
	var has_accent: bool = (accent_col.r + accent_col.g + accent_col.b) > 0.004
	var eff_ambient: Color = Color(0.24, 0.28, 0.34)
	var eff_haze: Color = Color(0.76, 0.84, 0.92)
	var eff_haze_s: float = 0.28
	var eff_water_y: float = -165.0

	match b:
		"desert", "sand", "jakku", "tatooine":
			biome_id = 0
			if not has_accent:
				eff_accent = Color(0.96, 0.84, 0.58)
			eff_ambient = Color(0.34, 0.38, 0.46)
			eff_haze = Color(0.94, 0.80, 0.56)
			eff_haze_s = 0.30
		"obsidian", "mandalore", "glassed":
			biome_id = 1
			if not has_accent:
				eff_accent = Color(1.0, 0.32, 0.04)
			eff_ambient = Color(0.14, 0.15, 0.19)
			eff_haze = Color(0.16, 0.13, 0.14)
			eff_haze_s = 0.34
		"snow", "ice", "hoth", "starkiller":
			biome_id = 2
			if not has_accent:
				eff_accent = Color(0.62, 0.82, 1.0)
			eff_ambient = Color(0.36, 0.48, 0.68)
			eff_haze = Color(0.84, 0.90, 0.96)
			eff_haze_s = 0.28
		"volcanic", "lava", "basalt", "mustafar", "sullust":
			biome_id = 3
			if not has_accent:
				eff_accent = Color(1.0, 0.32, 0.04)
			eff_ambient = Color(0.26, 0.10, 0.06)
			eff_haze = Color(0.30, 0.10, 0.04)
			eff_haze_s = 0.34
		"tropical", "scarif", "island", "jungle", "meadow":
			biome_id = 4
			if not has_accent:
				eff_accent = Color(0.90, 0.83, 0.62)
			eff_ambient = Color(0.26, 0.44, 0.54)
			eff_haze = Color(0.74, 0.90, 0.98)
			eff_haze_s = 0.26
			eff_water_y = -171.0
		"umbara", "shadow", "biolum":
			biome_id = 5
			if not has_accent:
				eff_accent = Color(0.16, 0.72, 0.96)
			eff_ambient = Color(0.06, 0.10, 0.22)
			eff_haze = Color(0.036, 0.052, 0.115)
			eff_haze_s = 0.38
		"canyon", "sandstone", "geonosis", "mesa", "kessel":
			biome_id = 6
			if not has_accent:
				eff_accent = Color(0.78, 0.36, 0.18)
			eff_ambient = Color(0.42, 0.30, 0.20)
			eff_haze = Color(0.92, 0.74, 0.44)
			eff_haze_s = 0.34
		"urban", "city", "coruscant", "deck", "metal":
			biome_id = 7
			if not has_accent:
				eff_accent = Color(1.0, 0.84, 0.56)
			eff_ambient = Color(0.22, 0.26, 0.34)
			eff_haze = Color(0.24, 0.26, 0.32)
			eff_haze_s = 0.30
		_:
			# "ocean_bed", "swamp", and mineral floor fallback
			biome_id = 8
			if not has_accent:
				eff_accent = Color(0.14, 0.28, 0.24)
			eff_ambient = Color(0.10, 0.18, 0.22)
			eff_haze = Color(0.12, 0.18, 0.22)
			eff_haze_s = 0.34

	var mat := ShaderMaterial.new()
	mat.shader = _aaa_terrain_shader
	mat.set_shader_parameter("biome_id", biome_id)
	mat.set_shader_parameter("base_col", Color(base_col.r, base_col.g, base_col.b))
	mat.set_shader_parameter("cliff_col", Color(cliff_col.r, cliff_col.g, cliff_col.b))
	mat.set_shader_parameter("accent_col", Color(eff_accent.r, eff_accent.g, eff_accent.b))
	mat.set_shader_parameter("ambient_col", eff_ambient)
	mat.set_shader_parameter("haze_col", eff_haze)
	mat.set_shader_parameter("detail_scale", clampf(detail_scale, 0.0005, 0.15))
	mat.set_shader_parameter("haze_strength", eff_haze_s)
	mat.set_shader_parameter("haze_start", 950.0)
	mat.set_shader_parameter("haze_end", 4200.0)
	mat.set_shader_parameter("waterline_y", eff_water_y)
	mat.set_shader_parameter("use_local_y", 0.0)
	mat.set_shader_parameter("mobile_mode", 1.0 if is_mob else 0.0)
	return mat

static func make_distant_atmo_ship_material(
	orig: StandardMaterial3D,
	atmo_col: Color,
	haze_strength: float = 0.52,
	desat: float = 0.45,
	brightness_mul: float = 0.68
) -> ShaderMaterial:
	if _distant_atmo_ship_shader == null:
		_distant_atmo_ship_shader = Shader.new()
		_distant_atmo_ship_shader.code = DISTANT_ATMO_SHIP_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = _distant_atmo_ship_shader
	if orig != null:
		mat.set_shader_parameter("albedo_col", Color(orig.albedo_color.r, orig.albedo_color.g, orig.albedo_color.b))
		if orig.albedo_texture != null:
			mat.set_shader_parameter("albedo_tex", orig.albedo_texture)
			mat.set_shader_parameter("has_albedo_tex", 1.0)
		else:
			mat.set_shader_parameter("has_albedo_tex", 0.0)
		if orig.normal_enabled and orig.normal_texture != null:
			mat.set_shader_parameter("normal_tex", orig.normal_texture)
			mat.set_shader_parameter("has_normal_tex", 1.0)
			mat.set_shader_parameter("normal_scale", clampf(orig.normal_scale, 0.25, 1.35))
		else:
			mat.set_shader_parameter("has_normal_tex", 0.0)
		if orig.emission_enabled and orig.emission_texture != null:
			mat.set_shader_parameter("emission_tex", orig.emission_texture)
			mat.set_shader_parameter("has_emission_tex", 1.0)
			var ec: Color = orig.emission
			if (ec.r + ec.g + ec.b) <= 0.05:
				ec = Color(0.86, 0.92, 1.0)
			mat.set_shader_parameter("emission_col", Color(ec.r, ec.g, ec.b))
			mat.set_shader_parameter("emission_energy", clampf(orig.emission_energy_multiplier, 0.45, 2.2))
		else:
			mat.set_shader_parameter("has_emission_tex", 0.0)
	else:
		mat.set_shader_parameter("albedo_col", Color(0.32, 0.35, 0.40))
		mat.set_shader_parameter("has_albedo_tex", 0.0)
		mat.set_shader_parameter("has_normal_tex", 0.0)
		mat.set_shader_parameter("has_emission_tex", 0.0)
	mat.set_shader_parameter("atmo_col", Color(atmo_col.r, atmo_col.g, atmo_col.b))
	mat.set_shader_parameter("haze_strength", clampf(haze_strength, 0.0, 0.95))
	mat.set_shader_parameter("desat", clampf(desat, 0.0, 1.0))
	mat.set_shader_parameter("brightness_mul", maxf(0.05, brightness_mul))
	return mat

func build_textured_terrain(tex_prefix: String, tint_low: Color, tint_high: Color, size_val: float, amp: float, subdiv: int = 96, ocean_y: float = -9999.0, uv_repeat: float = 18.0) -> Node3D:
	if is_mobile_gfx():
		subdiv = mini(subdiv, 56)
	var root := Node3D.new()
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var step := size_val / float(subdiv)
	var half := size_val * 0.5
	var heights := PackedFloat32Array()
	heights.resize((subdiv + 1) * (subdiv + 1))

	for iz in range(subdiv + 1):
		for ix in range(subdiv + 1):
			var wx := -half + float(ix) * step
			var wz := -half + float(iz) * step
			var h := _fbm(wx * 0.0018, wz * 0.0018) * amp * 1.4 - amp * 0.55
			h += (_fbm(wx * 0.0075 + 4.1, wz * 0.0075 - 2.3) - 0.5) * amp * 0.42
			if ocean_y > -9000.0:
				var r := Vector2(wx, wz).length()
				var ang_i := atan2(wz, wx)
				var warp := sin(ang_i * 3.0 + 0.6) * 240.0 + cos(ang_i * 5.0 - 0.9) * 150.0 + (_fbm(wx * 0.0012, wz * 0.0012) - 0.5) * 420.0
				var r_w := r + warp
				var island := clampf(1.0 - r_w / (size_val * 0.22), 0.0, 1.0)
				var atoll := clampf(1.0 - absf(r_w - size_val * 0.30) / (size_val * 0.090), 0.0, 1.0)
				h = -22.0 + (island * 0.95 + atoll * 0.72) * (28.0 + _fbm(wx * 0.004, wz * 0.004) * 32.0)
			else:
				var edge := clampf((Vector2(wx, wz).length() - size_val * 0.25) / (size_val * 0.25), 0.0, 1.0)
				h += edge * edge * amp * 1.65
			heights[iz * (subdiv + 1) + ix] = h

	var normals: Array[Vector3] = []
	normals.resize((subdiv + 1) * (subdiv + 1))
	for iz in range(subdiv + 1):
		var izm := maxi(0, iz - 1)
		var izp := mini(subdiv, iz + 1)
		var dz_span := float(izp - izm) * step
		for ix in range(subdiv + 1):
			var ixm := maxi(0, ix - 1)
			var ixp := mini(subdiv, ix + 1)
			var dx_span := float(ixp - ixm) * step
			var h_l := heights[iz * (subdiv + 1) + ixm]
			var h_r := heights[iz * (subdiv + 1) + ixp]
			var h_d := heights[izm * (subdiv + 1) + ix]
			var h_u := heights[izp * (subdiv + 1) + ix]
			normals[iz * (subdiv + 1) + ix] = Vector3((h_l - h_r) / maxf(0.01, dx_span), 1.0, (h_d - h_u) / maxf(0.01, dz_span)).normalized()

	var uv_off := Vector2(0.37, 0.29)
	var uv_rep_eff: float = uv_repeat + 0.5
	for iz in range(subdiv):
		for ix in range(subdiv):
			var i00 := iz * (subdiv + 1) + ix
			var i10 := i00 + 1
			var i01 := i00 + (subdiv + 1)
			var i11 := i01 + 1
			var x0 := -half + float(ix) * step
			var z0 := -half + float(iz) * step
			var p00 := Vector3(x0, heights[i00], z0)
			var p10 := Vector3(x0 + step, heights[i10], z0)
			var p01 := Vector3(x0, heights[i01], z0 + step)
			var p11 := Vector3(x0 + step, heights[i11], z0 + step)
			var uv00 := Vector2(float(ix) / subdiv, float(iz) / subdiv) * uv_rep_eff + uv_off
			var uv10 := Vector2(float(ix + 1) / subdiv, float(iz) / subdiv) * uv_rep_eff + uv_off
			var uv01 := Vector2(float(ix) / subdiv, float(iz + 1) / subdiv) * uv_rep_eff + uv_off
			var uv11 := Vector2(float(ix + 1) / subdiv, float(iz + 1) / subdiv) * uv_rep_eff + uv_off
			var c00 := tint_low.lerp(tint_high, clampf((p00.y + 20.0) / 90.0, 0.0, 1.0))
			var c10 := tint_low.lerp(tint_high, clampf((p10.y + 20.0) / 90.0, 0.0, 1.0))
			var c01 := tint_low.lerp(tint_high, clampf((p01.y + 20.0) / 90.0, 0.0, 1.0))
			var c11 := tint_low.lerp(tint_high, clampf((p11.y + 20.0) / 90.0, 0.0, 1.0))
			if "hoth_snow" in tex_prefix:
				var basalt := Color(0.28, 0.33, 0.42)
				c00 = c00.lerp(basalt, clampf((0.76 - absf(normals[i00].y)) / 0.20, 0.0, 1.0) * 0.85)
				c10 = c10.lerp(basalt, clampf((0.76 - absf(normals[i10].y)) / 0.20, 0.0, 1.0) * 0.85)
				c01 = c01.lerp(basalt, clampf((0.76 - absf(normals[i01].y)) / 0.20, 0.0, 1.0) * 0.85)
				c11 = c11.lerp(basalt, clampf((0.76 - absf(normals[i11].y)) / 0.20, 0.0, 1.0) * 0.85)
			elif ocean_y > -9000.0:
				var beach := Color(1.42, 1.36, 1.16)
				var jungle_lo := Color(0.14, 0.54, 0.20)
				var jungle_hi := Color(0.28, 0.72, 0.28)
				c00 = beach if p00.y < ocean_y + 11.5 else jungle_lo.lerp(jungle_hi, clampf((p00.y - ocean_y) / 36.0, 0.0, 1.0))
				c10 = beach if p10.y < ocean_y + 11.5 else jungle_lo.lerp(jungle_hi, clampf((p10.y - ocean_y) / 36.0, 0.0, 1.0))
				c01 = beach if p01.y < ocean_y + 11.5 else jungle_lo.lerp(jungle_hi, clampf((p01.y - ocean_y) / 36.0, 0.0, 1.0))
				c11 = beach if p11.y < ocean_y + 11.5 else jungle_lo.lerp(jungle_hi, clampf((p11.y - ocean_y) / 36.0, 0.0, 1.0))
			st.set_normal(normals[i00]); st.set_color(c00); st.set_uv(uv00); st.add_vertex(p00)
			st.set_normal(normals[i10]); st.set_color(c10); st.set_uv(uv10); st.add_vertex(p10)
			st.set_normal(normals[i11]); st.set_color(c11); st.set_uv(uv11); st.add_vertex(p11)
			st.set_normal(normals[i00]); st.set_color(c00); st.set_uv(uv00); st.add_vertex(p00)
			st.set_normal(normals[i11]); st.set_color(c11); st.set_uv(uv11); st.add_vertex(p11)
			st.set_normal(normals[i01]); st.set_color(c01); st.set_uv(uv01); st.add_vertex(p01)

	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var pref_low: String = tex_prefix.to_lower()
	var t_biome: String = "ocean_bed"
	var t_base: Color = tint_low.lerp(tint_high, 0.50)
	var t_cliff: Color = tint_low * Color(0.75, 0.75, 0.75)
	var t_accent: Color = Color(0.0, 0.0, 0.0)
	var t_scale: float = 0.0085
	if "hoth_snow" in pref_low:
		t_biome = "snow"
		t_base = tint_low.lerp(tint_high, 0.68)
		t_cliff = Color(0.24, 0.29, 0.38)
		t_accent = Color(0.62, 0.82, 1.0)
		t_scale = 0.0075
	elif "tatooine_sandstone" in pref_low:
		t_biome = "canyon"
		t_base = tint_low.lerp(tint_high, 0.52)
		t_cliff = tint_low * Color(0.84, 0.76, 0.72)
		t_accent = Color(0.78, 0.36, 0.16)
		t_scale = 0.0090
	elif "tatooine_sand" in pref_low:
		t_biome = "desert"
		t_base = tint_low.lerp(tint_high, 0.56)
		t_cliff = tint_low * Color(0.68, 0.62, 0.56)
		t_accent = tint_high
		t_scale = 0.0085
	elif "sullust_basalt" in pref_low:
		if tint_high.b > tint_high.r * 1.4:
			t_biome = "umbara"
			t_base = tint_low.lerp(tint_high, 0.55)
			t_cliff = Color(0.035, 0.045, 0.095)
			t_accent = Color(0.16, 0.72, 0.96)
			t_scale = 0.0085
		else:
			t_biome = "volcanic"
			t_base = tint_low
			t_cliff = tint_high * Color(0.76, 0.66, 0.62)
			t_accent = Color(1.0, 0.32, 0.04)
			t_scale = 0.0085
	elif ocean_y > -9000.0 or ("tython_meadow" in pref_low):
		t_biome = "tropical"
		t_base = Color(0.14, 0.38, 0.16) if ocean_y > -9000.0 else tint_low.lerp(tint_high, 0.36)
		t_cliff = Color(0.46, 0.44, 0.36)
		t_accent = Color(0.90, 0.83, 0.62)
		t_scale = 0.0085
	var aaa_mat: ShaderMaterial = make_aaa_terrain_material(t_biome, t_base, t_cliff, t_accent, t_scale)
	if t_biome == "tropical":
		aaa_mat.set_shader_parameter("waterline_y", ocean_y)
		aaa_mat.set_shader_parameter("use_local_y", 1.0)
	# Use surface override so mi.material_override remains null (preserving ocean-child cleanup in Scarif/Mon Cal
	# and allowing callers to override with mi.material_override cleanly).
	mi.set_surface_override_material(0, aaa_mat)
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mi)

	if ocean_y > -9000.0:
		var sea := MeshInstance3D.new()
		var pm := PlaneMesh.new()
		pm.size = Vector2(size_val * 5.0, size_val * 5.0)
		pm.subdivide_width = 32
		pm.subdivide_depth = 32
		sea.mesh = pm
		sea.position.y = ocean_y
		var om := ShaderMaterial.new()
		om.shader = _ocean_shader
		om.set_shader_parameter("world_size", size_val)
		om.set_shader_parameter("sun_dir", Vector3(-0.32, 0.44, -0.84).normalized())
		sea.material_override = om
		sea.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(sea)
	return root

func clear_tex_cache() -> void:
	_tex_cache.clear()

func _load_tex(p: String) -> Texture2D:
	if _tex_cache.has(p):
		return _tex_cache[p] as Texture2D
	if ResourceLoader.exists(p):
		var res = ResourceLoader.load(p)
		if res is Texture2D:
			_tex_cache[p] = res
			return res as Texture2D
	var abs_p := ProjectSettings.globalize_path(p)
	if FileAccess.file_exists(abs_p):
		var img := Image.new()
		if img.load(abs_p) == OK and not img.is_empty():
			img.generate_mipmaps()
			var it := ImageTexture.create_from_image(img)
			_tex_cache[p] = it
			return it
	return null

func _h2(ix: int, iz: int) -> float:
	var n := sin(float(ix) * 127.1 + float(iz) * 311.7) * 43758.5453123
	return n - floorf(n)

func _n2(x: float, z: float) -> float:
	var ix := int(floorf(x))
	var iz := int(floorf(z))
	var fx := x - float(ix)
	var fz := z - float(iz)
	var ux := fx * fx * (3.0 - 2.0 * fx)
	var uz := fz * fz * (3.0 - 2.0 * fz)
	return lerpf(lerpf(_h2(ix, iz), _h2(ix + 1, iz), ux), lerpf(_h2(ix, iz + 1), _h2(ix + 1, iz + 1), ux), uz)

func _fbm(x: float, z: float) -> float:
	var v := 0.0
	var a := 0.5
	var f := 1.0
	for _o in range(4):
		v += a * _n2(x * f, z * f)
		f *= 2.04
		a *= 0.48
	return v
