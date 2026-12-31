extends Node

# Battlefront II (2017)+ Vulkan 1.4 Forward+ rendering pipeline for Godot Squadrons (v0.2.0).
# Unified ORBITAL_ATMO_SKY_SHADER composites photorealistic AI-generated planet globes
# (with star occlusion, HDR Rayleigh limbs, companion moons, and Scarif hexagonal shield)
# seamlessly into a volumetric-cloud atmospheric sky via continuous atmo_blend interpolation.
# Strictly 7-bit ASCII.

const ORBITAL_ATMO_SKY_SHADER := """
shader_type sky;

// Deep space backdrop (hybrid baked equirectangular panorama + live vector starfield)
uniform vec3 nebula_a : source_color = vec3(0.04, 0.11, 0.24);
uniform vec3 nebula_b : source_color = vec3(0.14, 0.07, 0.22);
uniform vec3 haze_tint : source_color = vec3(0.02, 0.05, 0.12);
uniform float nebula_strength = 0.62;
uniform sampler2D space_bg_tex : source_color, filter_linear, repeat_enable;
uniform sampler2D space_mask_tex : filter_linear, repeat_enable;
uniform float space_bg_enabled = 0.0;
uniform float space_bg_gain = 1.0;
uniform float space_sky_rot_y = 0.0;
uniform float space_sky_tilt_x = 0.0;

// 360-degree celestial landmarks on planet-opposing hemisphere (0=none, 1=cratered moon, 2=ringed gas giant)
uniform float far_body_type = 0.0;
uniform vec3 far_body_dir = vec3(0.45, 0.22, 0.86);
uniform float far_body_ang = 0.075;
uniform vec3 far_body_col : source_color = vec3(0.76, 0.72, 0.66);
uniform vec3 far_body_ring_col : source_color = vec3(0.84, 0.78, 0.68);
uniform float far_body_ring_tilt = 0.42;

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
uniform float planet_cloud_amt = 0.36;
uniform float planet_night_city = 0.0;
uniform vec3 space_sun_dir = vec3(-0.65, 0.35, 0.66);
uniform vec3 space_sun_col : source_color = vec3(1.0, 0.96, 0.88);
uniform float space_sun_gain = 1.0;

// Orbital + Hangar Studio AT_CUBEMAP_PASS IBL controls
uniform vec3 ibl_planet_bounce : source_color = vec3(0.42, 0.56, 0.78);
uniform vec3 ibl_under_col : source_color = vec3(0.08, 0.10, 0.14);
uniform float ibl_intensity = 1.0;
uniform float ibl_studio_mode = 0.0;

// Intra-cloud storm sheet-lightning pulse
uniform vec3 storm_flash_col : source_color = vec3(0.42, 0.68, 1.0);
uniform vec3 storm_flash_dir = vec3(0.25, 0.32, -0.91);
uniform float storm_flash_strength = 0.0;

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
uniform float strat_limb_amt = 0.0;
uniform float cloud_horizon_veil = 0.0;
uniform float reentry_sky_glow = 0.0;

// Atmospheric sky parameters
uniform sampler2D atmo_sky_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float atmo_sky_tex_enabled = 0.0;
uniform float atmo_sky_tex_lod = 0.0;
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
uniform float mobile_fast_sky = 0.0;
// Closed storm clouds in front of this sky (sky_volumes.gd), 0 to 1
uniform float gloom = 0.0;

// The sun on film: a small disc that burns out in the tone curve and a tight halo. Phones keep the wide soft disc.
float sun_disc(float cos_to_sun, float size, float wide, float full) {
	if (mobile_fast_sky > 0.5) {
		return smoothstep(1.0 - size * wide, 1.0 - size * full, cos_to_sun);
	}
	float r = sqrt(max(2.0 - 2.0 * cos_to_sun, 0.0)) / (0.088 * sqrt(size));
	return (1.0 - smoothstep(0.84, 1.04, r)) * 7.0 + 0.55 * exp(-0.75 * max(r - 1.0, 0.0));
}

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

vec3 rotate_sky_dir(vec3 d, float rot_y, float tilt_x) {
	float cy = cos(rot_y);
	float sy = sin(rot_y);
	vec3 r1 = vec3(d.x * cy + d.z * sy, d.y, -d.x * sy + d.z * cy);
	float cx = cos(tilt_x);
	float sx = sin(tilt_x);
	return vec3(r1.x, r1.y * cx - r1.z * sx, r1.y * sx + r1.z * cx);
}

vec2 dir_to_equirect_uv(vec3 d) {
	float u = fract(atan(d.x, -d.z) * 0.159154943 + 0.5);
	float v = clamp(acos(clamp(d.y, -1.0, 1.0)) * 0.318309886, 0.001, 0.999);
	return vec2(u, v);
}

vec3 star_layer(vec3 d, float scale, float thresh, float radius, float gain, float density_boost, float cluster_mode) {
	vec3 g = d * scale;
	vec3 cell = floor(g);
	vec3 f = fract(g) - 0.5;
	float h = hash31(cell);
	// Density coupling: organically enrich stars along galactic band & inside open/globular clusters
	float p_eff = clamp((1.0 - thresh) * (1.0 + max(0.0, density_boost)), 0.001, 0.88);
	float dyn_thresh = 1.0 - p_eff;
	if (h < dyn_thresh) return vec3(0.0);

	vec3 jit = vec3(hash31(cell + 1.3), hash31(cell + 5.7), hash31(cell + 9.1)) - 0.5;
	vec3 delta = f - jit * 0.58;
	float dist = length(delta);

	// True astronomical power-law magnitude hierarchy:
	// Many delicate faint micro-stars, crisp mid-magnitude stars, rare luminous navigational beacons
	float u_mag = hash31(cell + 17.3);
	float mag_pow = pow(u_mag, 3.2);
	float mag = (0.20 + mag_pow * 3.85) * gain;
	float r_safe = max(radius * mix(0.66, 1.24, sqrt(mag_pow)), 0.012);

	// Pixel-safe angular footprint clamp (~1.3 px at 900p/70 deg FOV) + flux conservation prevents sub-pixel star flicker!
	float px_cell = scale * 0.00136;
	float r_eff = max(r_safe, px_cell * 0.72);
	float flux_aa = clamp((r_safe * r_safe) / max(r_eff * r_eff, 0.0001), 0.16, 1.0);

	// Tight Gaussian pinpoint core + delicate optical Airy halo
	float core = exp(-(dist * dist) / (r_eff * r_eff * 0.145)) * flux_aa;
	float airy_r = r_eff * mix(0.54, 0.92, mag_pow);
	float airy = mix(0.14, 0.36, mag_pow) * exp(-dist / max(0.008, airy_r)) * (1.0 - smoothstep(r_eff * 1.4, r_eff * 3.2, dist)) * sqrt(flux_aa);

	// Rare 4-point optical diffraction spikes strictly on top navigational hero stars (desktop only)
	float spike = 0.0;
	if (mobile_fast_sky < 0.5 && cluster_mode < 0.5 && u_mag > 0.925 && gain > 2.2) {
		vec3 ref_u = abs(d.y) > 0.94 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
		vec3 st_r = normalize(cross(ref_u, d));
		vec3 st_u = normalize(cross(d, st_r));
		float adx = abs(dot(delta, st_r));
		float ady = abs(dot(delta, st_u));
		float rad_z = abs(dot(delta, d));
		float sp_z = 1.0 - smoothstep(r_safe * 0.65, r_safe * 2.0, rad_z);
		float sp_m = smoothstep(0.925, 0.99, u_mag) * sp_z * (1.0 - smoothstep(0.26, 0.48, max(adx, ady)));
		spike = (exp(-adx * 30.0) * exp(-ady * 5.2) + exp(-ady * 30.0) * exp(-adx * 5.2)) * sp_m * 0.48;
	}

	// Planckian O/B/A/F/G/K/M spectral tinting with color-preserving Airy halos for AgX tonemapping
	float tk = hash31(cell + 23.1);
	if (cluster_mode > 0.5) {
		tk *= 0.40;
	}
	vec3 h_ob = vec3(0.45, 0.72, 1.00);
	vec3 h_af = vec3(0.92, 0.95, 1.00);
	vec3 h_g = vec3(1.00, 0.88, 0.56);
	vec3 h_km = vec3(1.00, 0.56, 0.24);
	vec3 halo_col = mix(h_ob, h_af, smoothstep(0.06, 0.34, tk));
	halo_col = mix(halo_col, h_g, smoothstep(0.48, 0.74, tk));
	halo_col = mix(halo_col, h_km, smoothstep(0.76, 0.95, tk));
	vec3 core_col = mix(vec3(1.0), halo_col, 0.38);

	return (core_col * core + halo_col * (airy + spike)) * mag;
}

float eval_far_ring_density(float r_rad) {
	if (r_rad < 1.24 || r_rad > 2.44) {
		return 0.0;
	}
	float inner_c = smoothstep(1.24, 1.34, r_rad) * (1.0 - smoothstep(1.48, 1.54, r_rad)) * 0.28;
	float b_ring = smoothstep(1.48, 1.55, r_rad) * (1.0 - smoothstep(1.91, 1.96, r_rad)) * 0.88;
	float a_ring = smoothstep(2.01, 2.06, r_rad) * (1.0 - smoothstep(2.36, 2.43, r_rad)) * 0.66;
	float encke = 1.0 - 0.85 * exp(-pow((r_rad - 2.27) / 0.016, 2.0));
	float ringlets = 0.78 + 0.14 * sin(r_rad * 76.0) + 0.08 * sin(r_rad * 168.0 + 1.2);
	return clamp((inner_c + b_ring + a_ring * encke) * ringlets, 0.0, 0.92);
}

vec3 apply_far_body(vec3 d, vec3 space_c, vec3 s_dir_n) {
	if (far_body_type < 0.5) {
		return space_c;
	}
	vec3 fb_dir = normalize(far_body_dir);
	float cos_a = clamp(dot(d, fb_dir), -1.0, 1.0);
	float ang = acos(cos_a);
	float fb_ang = max(0.015, far_body_ang);
	float is_ringed = step(1.5, far_body_type);
	float max_ang = fb_ang * mix(1.18, 2.75, is_ringed);
	if (ang >= max_ang) {
		return space_c;
	}

	float sin_fb = sin(fb_ang);
	float dist_c = 1.0 / max(0.015, sin_fb);
	vec3 c_pos = fb_dir * dist_c;

	vec3 ref_u = abs(fb_dir.y) > 0.94 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 vr = normalize(cross(fb_dir, ref_u));
	vec3 vu = normalize(cross(vr, fb_dir));
	float ct = cos(far_body_ring_tilt);
	float st = sin(far_body_ring_tilt);
	vec3 rolled_u = normalize(vu * ct + vr * st);
	vec3 p_axis = normalize(rolled_u * 0.920 - fb_dir * 0.391);
	vec3 p_x = normalize(cross(p_axis, fb_dir));
	vec3 p_z = normalize(cross(p_x, p_axis));

	float b_sph = dot(d, c_pos);
	float c_sph = dist_c * dist_c - 1.0;
	float disc_sph = b_sph * b_sph - c_sph;
	float r_norm = sin(ang) / max(0.015, sin_fb);
	float sph_a = 1.0 - smoothstep(0.978, 1.016, r_norm);
	float t_sph = (disc_sph > 0.0) ? (b_sph - sqrt(disc_sph)) : 1e6;

	vec3 sph_col = vec3(0.0);
	vec3 limb_add = vec3(0.0);
	if (sph_a > 0.002 || (is_ringed > 0.5 && r_norm < 1.14)) {
		float t_eff = (disc_sph > 0.0) ? t_sph : b_sph;
		vec3 hit_p = normalize(d * t_eff - c_pos);
		float ndl = dot(hit_p, s_dir_n);
		float ndv = clamp(dot(hit_p, -d), 0.0, 1.0);

		if (is_ringed < 0.5) {
			float alb = 0.86;
			if (mobile_fast_sky < 0.5) {
				float maria = smoothstep(0.30, 0.74, n3(hit_p * 3.6 + fb_dir * 5.2));
				float cr1 = n3(hit_p * 11.0 + vec3(1.7, -2.3, 4.1));
				float cr2 = n3(hit_p * 24.0 - vec3(3.1, 1.4, -2.2));
				float cr_val = cr1 * 0.60 + cr2 * 0.40;
				float cr_rel = smoothstep(0.56, 0.84, cr_val) * 0.24 - smoothstep(0.18, 0.42, cr_val) * 0.20;
				alb = clamp(mix(0.56, 1.06, maria) + cr_rel, 0.42, 1.18);
			} else {
				float maria_m = smoothstep(0.32, 0.72, n3(hit_p * 3.8 + fb_dir * 4.1));
				alb = mix(0.62, 1.04, maria_m);
			}
			float lit = smoothstep(-0.04, 0.16, ndl) * (0.28 + 0.72 * pow(max(ndl, 0.0), 0.72));
			float limb_dark = 0.78 + 0.22 * pow(ndv, 0.40);
			sph_col = far_body_col * alb * limb_dark * (lit * 1.15 + 0.002);
		} else {
			float lat = dot(hit_p, p_axis);
			float lon_x = dot(hit_p, p_x);
			float lon_z = dot(hit_p, p_z);
			float turb = 0.0;
			if (mobile_fast_sky < 0.5) {
				turb = (n3(vec3(lon_x * 3.2, lat * 12.0, lon_z * 3.2) + fb_dir * 2.7) - 0.5) * 0.09;
			} else {
				turb = sin(lon_x * 9.0 + lat * 18.0) * 0.025;
			}
			float b_lat = lat + turb;
			float b1 = 0.5 + 0.5 * sin(b_lat * 20.0 + 0.6);
			float b2 = 0.5 + 0.5 * sin(b_lat * 44.0 - 1.3);
			float eq_zone = exp(-pow(b_lat / 0.26, 2.0));
			float pole_dark = 1.0 - smoothstep(0.58, 0.96, abs(lat)) * 0.34;
			vec3 belt_dark = far_body_col * vec3(0.66, 0.62, 0.58);
			vec3 zone_lit = mix(far_body_col * 1.24, vec3(0.96, 0.94, 0.90), 0.28);
			vec3 gas_alb = mix(belt_dark, zone_lit, clamp(b1 * 0.58 + b2 * 0.24 + eq_zone * 0.28, 0.0, 1.0)) * pole_dark;

			float ring_shd = 0.0;
			float s_den = dot(s_dir_n, p_axis);
			if (abs(s_den) > 0.002) {
				float s_t = -dot(hit_p, p_axis) / s_den;
				if (s_t > 0.0) {
					float sr_rad = length(hit_p + s_dir_n * s_t);
					ring_shd = eval_far_ring_density(sr_rad);
				}
			}

			float lit = smoothstep(-0.08, 0.22, ndl) * pow(max(ndl + 0.04, 0.0), 0.78) * (1.0 - ring_shd * 0.80);
			float twilight = exp(-pow((ndl - 0.01) / 0.14, 2.0)) * (1.0 - ring_shd * 0.75);
			float limb_d = 0.62 + 0.38 * pow(ndv, 0.48);
			vec3 ray_col = mix(far_body_col, vec3(0.42, 0.74, 1.0), 0.55);
			float limb_in = pow(1.0 - ndv, 3.8) * smoothstep(-0.14, 0.55, ndl) * (1.0 - ring_shd * 0.65);
			sph_col = gas_alb * limb_d * (lit * 1.12 + 0.002) + far_body_col * vec3(1.1, 0.68, 0.38) * twilight * 0.14 + ray_col * limb_in * 0.42;

			float exo = (1.0 - sph_a) * exp(-pow(max(r_norm - 1.0, 0.0) / 0.036, 2.0)) * (1.0 - smoothstep(1.0, 1.12, r_norm));
			limb_add = ray_col * exo * smoothstep(-0.16, 0.50, ndl) * 0.38;
		}
	}

	vec3 ring_col = vec3(0.0);
	float ring_a = 0.0;
	bool ring_in_front = true;
	if (is_ringed > 0.5) {
		float r_den = dot(d, p_axis);
		if (abs(r_den) > 0.001) {
			float t_ring = dot(c_pos, p_axis) / r_den;
			if (t_ring > 0.0) {
				vec3 r_pos = d * t_ring - c_pos;
				float r_rad = length(r_pos);
				float rd = eval_far_ring_density(r_rad);
				if (rd > 0.004) {
					ring_in_front = (t_ring < t_sph);
					float s_proj = dot(r_pos, s_dir_n);
					float p_shd = 0.0;
					if (s_proj < 0.0) {
						float perp_d = length(r_pos - s_dir_n * s_proj);
						p_shd = 1.0 - smoothstep(0.97, 1.03, perp_d);
					}
					float rad_t = clamp((r_rad - 1.24) / 1.20, 0.0, 1.0);
					vec3 r_tint = mix(far_body_ring_col * vec3(0.84, 0.80, 0.76), far_body_ring_col * 1.12, smoothstep(0.18, 0.65, rad_t));
					float phase_scatter = 0.68 + 0.32 * max(dot(d, s_dir_n) * 0.5 + 0.5, 0.0);
					ring_col = r_tint * phase_scatter * (1.0 - p_shd * 0.96) * 0.96;
					ring_a = clamp(rd * 0.86, 0.0, 0.86);
				}
			}
		}
	}

	vec3 out_c = space_c;
	if (ring_in_front) {
		out_c = mix(out_c, sph_col, sph_a) + limb_add;
		out_c = mix(out_c, ring_col, ring_a);
	} else {
		out_c = mix(out_c, ring_col, ring_a);
		out_c = mix(out_c, sph_col, sph_a) + limb_add;
	}
	return out_c;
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
	int octs = (mobile_fast_sky > 0.5) ? 2 : 6;
	for (int i = 0; i < octs; i++) {
		v += a * n2(p);
		p = rot * p * 2.04 + vec2(1.7, -1.2);
		a *= 0.49;
	}
	return (mobile_fast_sky > 0.5) ? (v * 1.28) : v;
}

vec4 sample_globe(vec3 d, sampler2D tex, vec3 center_dir, vec3 up_hint, float roll_rad, float ang_rad, float disc_r, float gain, vec3 atmo_c, float limb_g, vec3 l_dir, float shield_s, float cloud_amt, float night_city) {
	vec3 p_dir = normalize(center_dir);
	float ang = acos(clamp(dot(d, p_dir), -1.0, 1.0));
	float r = ang / max(0.05, ang_rad);
	if (r >= 1.12) {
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
	float u_x = dot(perp_n, pr) * r;
	float u_y = dot(perp_n, pu) * r;
	vec2 p_uv = vec2(0.5, 0.5) + vec2(u_x, -u_y) * 0.485;
	vec4 tsamp = texture(tex, clamp(p_uv, vec2(0.002), vec2(0.998)));
	float corner_a = texture(tex, vec2(0.01, 0.01)).a;
	float is_rgba_cutout = step(corner_a, 0.5);
	float alpha_mask = smoothstep(0.45, 0.92, tsamp.a);
	float rim_trim = mix(1.0, 1.0 - smoothstep(disc_r - 0.008, disc_r + 0.006, r), is_rgba_cutout);
	vec3 tcol = mix(tsamp.rgb, tsamp.rgb * tsamp.a * rim_trim, is_rgba_cutout);
	float luma = dot(tcol, vec3(0.299, 0.587, 0.114));

	float solid_mask = 1.0 - smoothstep(disc_r - 0.025, disc_r + 0.025, r);
	if (is_rgba_cutout > 0.5) {
		// RGBA cutout globes (e.g. narkina_5_globe.png): alpha silhouette + cutout fringe trim
		// guarantees 100% star occlusion across pitch-black night crescents with zero outer bright outline.
		solid_mask = alpha_mask * rim_trim;
	}
	float halo_mask = smoothstep(0.014, 0.088, luma) * (1.0 - smoothstep(0.90, 1.02, r)) * mix(1.0, alpha_mask * rim_trim, is_rgba_cutout);

	// Spherical normal reconstruction on visible hemisphere
	float disc_safe = max(0.08, disc_r);
	float rn = clamp(r / disc_safe, 0.0, 1.0);
	float z_c = sqrt(max(0.0001, 1.0 - rn * rn));
	vec3 sph_n = normalize(pr * (u_x / disc_safe) + pu * (u_y / disc_safe) - p_dir * z_c);
	vec3 ld_n = normalize(l_dir);
	float ndl = dot(sph_n, ld_n);
	float day_term = smoothstep(-0.14, 0.24, ndl);

	vec3 col = tcol * gain;

	// Subtle Atmospheric Rayleigh aerial scatter veil (adds orbital depth over landmasses without washing out cities)
	if (solid_mask > 0.005 && night_city < 0.15) {
		float atm_depth = clamp(0.10 + 0.44 * pow(max(0.0, 1.0 - z_c), 1.85), 0.0, 0.58);
		float day_veil = smoothstep(-0.08, 0.42, ndl);
		float luma_c = dot(col, vec3(0.299, 0.587, 0.114));
		vec3 desat_col = mix(col, vec3(luma_c), 0.14 * day_veil);
		vec3 rayleigh_veil = mix(atmo_c * 0.72, vec3(0.76, 0.90, 1.0), 0.30) * gain;
		col = mix(desat_col, max(desat_col, rayleigh_veil), atm_depth * (0.20 + 0.22 * cloud_amt) * day_veil);
	}

	// Multi-layer swirling orbital cloud deck with sun-offset shadows (attenuated over ecumenopolis city grids; skipped on mobile fast sky!)
	float cl_val = 0.0;
	if (mobile_fast_sky < 0.5 && cloud_amt > 0.01 && solid_mask > 0.005) {
		vec2 sun_proj = vec2(dot(ld_n, pr), -dot(ld_n, pu));
		vec2 p_rel = p_uv - vec2(0.5);
		float sw_ang = length(p_rel) * 2.4;
		vec2 p_warp = vec2(
			p_rel.x * cos(sw_ang * 0.35) - p_rel.y * sin(sw_ang * 0.35),
			p_rel.x * sin(sw_ang * 0.35) + p_rel.y * cos(sw_ang * 0.35)
		);
		vec2 cl_uv1 = p_warp * 7.2 + vec2(TIME * 0.0020, -TIME * 0.0006);
		vec2 cl_uv2 = p_rel * 13.5 + vec2(-TIME * 0.0014, TIME * 0.0011);
		float w_n = fbm2(cl_uv1 * 0.55 + vec2(2.3, -1.7));
		float c_band = smoothstep(0.44, 0.76, fbm2(cl_uv1 + vec2(w_n * 0.68, -w_n * 0.44)));
		float c_wisp = smoothstep(0.50, 0.80, fbm2(cl_uv2 + vec2(-w_n * 0.42, w_n * 0.38)));
		cl_val = clamp((c_band * 0.70 + c_wisp * 0.42) * solid_mask * cloud_amt, 0.0, 0.88);
		float cl_sh = smoothstep(0.46, 0.78, fbm2(cl_uv1 - sun_proj * 0.075 + vec2(w_n * 0.68, -w_n * 0.44))) * solid_mask * cloud_amt;
		float tex_lit = smoothstep(0.04, 0.28, luma);
		float city_atten = mix(1.0, 0.40, clamp(night_city, 0.0, 1.0));
		col *= (1.0 - cl_sh * 0.24 * day_term * city_atten);
		vec3 cl_col = mix(atmo_c * 0.46, vec3(0.96, 0.98, 1.0), 0.40 + 0.60 * day_term) * gain;
		col = mix(col, cl_col, clamp(cl_val * 0.32 * (0.35 + 0.65 * tex_lit) * day_term * city_atten, 0.0, 0.58));
	}

	// Fine arterial city-light grid on ecumenopolis night hemisphere (Coruscant / Fondor, zero blocky squares)
	if (mobile_fast_sky < 0.5 && night_city > 0.15 && solid_mask > 0.01) {
		float night_k = (1.0 - smoothstep(-0.18, 0.16, ndl)) * solid_mask * night_city;
		if (night_k > 0.005) {
			vec2 c_uv = (p_uv - vec2(0.5)) * 46.0 / (0.62 + 0.38 * z_c);
			vec2 c_rot = mat2(vec2(0.866, 0.5), vec2(-0.5, 0.866)) * c_uv;
			float grid_a = pow(max(0.0, 1.0 - abs(fract(c_uv.x) - 0.5) * 8.0), 2.0) + pow(max(0.0, 1.0 - abs(fract(c_uv.y) - 0.5) * 8.0), 2.0);
			float grid_b = pow(max(0.0, 1.0 - abs(fract(c_rot.x * 1.7) - 0.5) * 9.0), 2.0) + pow(max(0.0, 1.0 - abs(fract(c_rot.y * 1.7) - 0.5) * 9.0), 2.0);
			float hub_mask = smoothstep(0.02, 0.24, luma) * (0.45 + 0.55 * n2(c_uv * 0.22));
			float web = clamp((grid_a * 0.55 + grid_b * 0.45) * hub_mask, 0.0, 1.0);
			col += vec3(1.00, 0.68, 0.30) * web * night_k * 0.42;
		}
	}

	// Specular ocean sun-glint (auto-masked on ocean worlds; land stays matte)
	if (cloud_amt > 0.05 && solid_mask > 0.01) {
		float ocean_ratio = tcol.b / max(0.02, tcol.r);
		float ocean_mask = smoothstep(1.12, 1.32, ocean_ratio) * smoothstep(0.04, 0.20, tcol.b) * solid_mask;
		if (ocean_mask > 0.005) {
			vec3 hv = normalize(ld_n - d);
			float ocean_glint = pow(max(dot(sph_n, hv), 0.0), 56.0) * ocean_mask * (1.0 - cl_val) * day_term * 0.68;
			col += mix(space_sun_col, vec3(1.0, 0.96, 0.88), 0.5) * ocean_glint;
		}
	}

	// Physically thin 1.5%..2% planetary atmosphere limb + warm twilight terminator (zero thick neon halos!)
	vec3 atmo_nat = mix(vec3(dot(atmo_c, vec3(0.299, 0.587, 0.114))), atmo_c, 0.78);
	float limb_in = pow(max(0.0, 1.0 - z_c), 6.2) * solid_mask;
	float limb_out = (1.0 - solid_mask) * exp(-pow(max(r - disc_r, 0.0) / 0.016, 2.0)) * (1.0 - smoothstep(disc_r, disc_r + 0.040, r));
	float sunset = exp(-pow((ndl - 0.01) / 0.14, 2.0)) * solid_mask * smoothstep(0.008, 0.08, luma);
	float atmo_lit = 0.05 + 0.85 * smoothstep(-0.14, 0.62, ndl);
	col += (atmo_nat * (limb_in * 0.30 + limb_out * 0.76) * atmo_lit + vec3(1.0, 0.44, 0.14) * sunset * (0.10 + limb_in * 0.28)) * limb_g;

	float exo_cov = limb_out * clamp(limb_g, 0.0, 1.0) * 0.46;
	float outer_fade = 1.0 - smoothstep(max(0.98, disc_r + 0.025), 1.12, r);
	float cov = clamp(max(max(solid_mask, halo_mask), exo_cov), 0.0, 1.0) * outer_fade;

	// Optional Scarif Rogue One planetary energy shield (delicate cyan-turquoise sheen + ultra-fine hex lattice)
	if (shield_s > 0.01 && r < disc_r * 1.035) {
		float sh_zc = max(0.04, z_c);
		vec2 hq = (p_uv - vec2(0.5)) * 68.0 / (0.50 + 0.50 * sh_zc);
		vec2 s = vec2(1.0, 1.7320508);
		vec2 hh = s * 0.5;
		vec2 ga = mod(hq, s) - hh;
		vec2 gb = mod(hq - hh, s) - hh;
		vec2 gv = dot(ga, ga) < dot(gb, gb) ? ga : gb;
		vec2 ag = abs(gv);
		float hd = max(dot(ag, vec2(0.5, 0.8660254)), ag.x);
		float h_line = smoothstep(0.472, 0.496, hd);
		float fres = pow(1.0 - sh_zc, 2.2);
		float wave = 0.78 + 0.22 * sin(TIME * 1.4 + rn * 11.0 - p_uv.x * 8.0);
		float dome_fade = 1.0 - smoothstep(disc_r * 0.95, disc_r * 1.03, r);
		float limb_sheen = exp(-pow((r - disc_r * 0.995) / 0.026, 2.0));
		float hex_vis = h_line * (0.045 + 0.28 * pow(1.0 - sh_zc, 1.8));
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

	// Multi-scale procedural lunar highlands, maria & craters (simplified on mobile fast sky)
	float albedo = 0.86;
	if (mobile_fast_sky < 0.5) {
		float maria = smoothstep(0.32, 0.72, n3(sph_n * 3.8 + m_dir * 4.3));
		float craters = n3(sph_n * 11.5 + vec3(2.1, -1.4, 3.7)) * 0.55 + n3(sph_n * 24.0 - vec3(1.3, 4.2, 0.8)) * 0.45;
		float crater_rim = smoothstep(0.56, 0.82, craters) * 0.22 - smoothstep(0.20, 0.44, craters) * 0.16;
		albedo = clamp(mix(0.64, 1.04, maria) + crater_rim, 0.48, 1.15);
	}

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
	float horizon_vis = smoothstep(0.015, 0.18, d.y);
	// Authentic Rogue One daytime Rayleigh veil: crisp steel hull, concave dish, & equatorial trench
	// clearly legible through sunlit azure scattering (remember ds_s is linear via source_color!)
	float ds_luma = dot(ds_s.rgb, vec3(0.299, 0.587, 0.114));
	float ds_gamma = pow(clamp(ds_luma, 0.0, 1.0), 0.46);
	vec3 ds_steel = pow(clamp(ds_s.rgb, vec3(0.0), vec3(1.0)), vec3(0.58));
	// Enhance local tonal relief between sunlit armor plates and the concave superlaser dish / trench
	float relief = smoothstep(0.06, 0.72, ds_gamma);
	float elev_clear = smoothstep(0.06, 0.36, d.y);
	// Atmospheric in-scattering veil: cool azure-slate haze over shadowed hemisphere, crisp steel over sunlit dish
	vec3 atmo_veil = sky_c * mix(0.52, 0.28, elev_clear) * vec3(0.86, 0.94, 1.08);
	vec3 ds_lit = atmo_veil + ds_steel * vec3(0.88, 0.95, 1.04) * mix(0.66, 1.08, elev_clear);
	float blend_k = clamp(disc_a * scarif_ds_alpha * horizon_vis * mix(0.62, 0.96, relief), 0.0, 0.96);
	return mix(sky_c, ds_lit, blend_k);
}

void sky() {
	vec3 d = normalize(EYEDIR);

	// 1. Deep space hybrid baked astronomical panorama + razor-sharp vector starfield (skip on pure daylight!)
	vec3 space_col = vec3(0.0018, 0.0026, 0.0055);
	vec3 space_stars_only = space_col;
	float p_vis_a = 0.0;
	vec3 s_dir_n = normalize(space_sun_dir);
	if (atmo_blend < 0.995 || starkiller_dark_t > 0.01 || planet_alpha > 0.005) {
		vec3 d_sky = rotate_sky_dir(d, space_sky_rot_y, space_sky_tilt_x);
		float bg_ibl_scale = AT_CUBEMAP_PASS ? 0.32 : 1.0;
		float star_ibl_scale = AT_CUBEMAP_PASS ? 0.42 : 1.0;
		float gal_dens = 0.0;
		float dust_occ = 0.0;
		float cluster_dens = 0.0;

		if (space_bg_enabled > 0.5) {
			vec2 eq_uv = dir_to_equirect_uv(d_sky);
			vec3 bg_raw = textureLod(space_bg_tex, eq_uv, 0.0).rgb * space_bg_gain * bg_ibl_scale;
			vec3 bg_tex = mix(vec3(dot(bg_raw, vec3(0.299, 0.587, 0.114))), bg_raw, 0.78) * 0.78;
			space_col = bg_tex;
			if (mobile_fast_sky > 0.5) {
				// Mobile fast path: single texture lookup + lightweight 2-layer vector starfield (zero 3D noise!)
				float bg_lum = dot(bg_tex, vec3(0.299, 0.587, 0.114));
				gal_dens = smoothstep(0.005, 0.065, bg_lum);
				vec3 ms1 = star_layer(d_sky, 134.0, 0.946, 0.138, 2.75, gal_dens * 1.8, 0.0);
				vec3 ms2 = star_layer(d_sky, 60.0, 0.986, 0.092, 4.10, gal_dens * 0.7, 0.0);
				space_col += (ms1 + ms2) * star_ibl_scale;
			} else {
				// Desktop Vulkan path: full R=galactic density, G=dark dust occlusion, B=open/globular clusters
				vec3 m_val = textureLod(space_mask_tex, eq_uv, 0.0).rgb;
				gal_dens = m_val.r;
				dust_occ = m_val.g;
				cluster_dens = m_val.b;
				float bg_star_vis = 1.0 - dust_occ * 0.88;
				float hero_star_vis = 1.0 - dust_occ * 0.62;
				vec3 s_hero = star_layer(d_sky, 58.0, 0.986, 0.088, 4.55, gal_dens * 0.9, 0.0) * hero_star_vis;
				vec3 s_mid = star_layer(d_sky, 132.0, 0.948, 0.125, 2.55, gal_dens * 2.3, 0.0) * bg_star_vis;
				vec3 s_dust = star_layer(d_sky, 268.0, 0.962, 0.148, 1.48, gal_dens * 3.4, 0.0) * bg_star_vis;
				vec3 s_cl = vec3(0.0);
				if (cluster_dens > 0.04) {
					s_cl = star_layer(d_sky, 336.0, 0.948, 0.155, 2.15, cluster_dens * 6.5, 1.0) * cluster_dens * bg_star_vis;
				}
				space_col += (s_hero + s_mid + s_dust + s_cl) * star_ibl_scale;
			}
		} else {
			float band = pow(clamp(1.0 - abs(d_sky.y * 0.72 + d_sky.x * 0.45), 0.0, 1.0), 2.5);
			if (mobile_fast_sky > 0.5) {
				float neb_m = n3(d_sky * 3.2);
				space_col += mix(nebula_a, nebula_b, neb_m) * band * neb_m * nebula_strength * bg_ibl_scale;
				space_col += haze_tint * pow(clamp(1.0 - abs(d_sky.y), 0.0, 1.0), 3.6) * 0.42 * bg_ibl_scale;
				space_col += star_layer(d_sky, 136.0, 0.938, 0.145, 2.75, band * 1.4, 0.0) * star_ibl_scale;
			} else {
				float neb = n3(d_sky * 3.0) * 0.55 + n3(d_sky * 6.8 + 3.1) * 0.45;
				float dust = smoothstep(0.34, 0.80, n3(d_sky * 10.5 - 2.4));
				space_col += mix(nebula_a, nebula_b, n3(d_sky * 2.1 + 7.1)) * band * neb * (1.0 - dust * 0.48) * nebula_strength * bg_ibl_scale;
				space_col += haze_tint * pow(clamp(1.0 - abs(d_sky.y), 0.0, 1.0), 3.6) * 0.48 * bg_ibl_scale;
				vec3 s1 = star_layer(d_sky, 132.0, 0.946, 0.130, 2.55, band * 1.8, 0.0);
				vec3 s2 = star_layer(d_sky, 260.0, 0.958, 0.150, 1.50, band * 2.4, 0.0);
				vec3 s3 = star_layer(d_sky, 58.0, 0.986, 0.090, 4.30, band * 0.8, 0.0);
				space_col += (s1 + s2 + s3) * (1.0 - dust * 0.65 * band) * star_ibl_scale;
			}
		}
		space_stars_only = space_col;

		// 1b. 360-degree distant celestial landmark on planet-opposing hemisphere (occludes stars cleanly)
		if (far_body_type > 0.5 && planet_alpha > 0.005) {
			space_col = mix(space_col, apply_far_body(d, space_col, s_dir_n), planet_alpha);
		}

		// 2. Companion moon / second AI globe (occludes stars cleanly)
		if (moon_enabled > 0.5 && planet_alpha > 0.005) {
			vec4 ms = sample_globe(d, moon_tex, moon_dir, vec3(0.0, 1.0, 0.0), 0.0, moon_ang_rad, moon_disc_r, moon_gain, moon_atmo_col, 0.48, space_sun_dir, 0.0, 0.0, 0.0);
			space_col = mix(space_col, ms.rgb, ms.a * planet_alpha);
		}

		// 3. Primary photorealistic AI planet globe (occludes stars cleanly)
		if (planet_enabled > 0.5 && planet_alpha > 0.005) {
			vec4 ps = sample_globe(d, planet_tex, planet_dir, planet_up, planet_roll, planet_ang_rad, planet_disc_r, planet_gain, planet_atmo_col, planet_limb_gain, planet_sun_dir, planet_shield_strength, planet_cloud_amt, planet_night_city);
			p_vis_a = ps.a * planet_alpha;
			space_col = mix(space_col, ps.rgb, p_vis_a);
		}

		// 3b. Crisp directional sun disc, tight luminous Mie corona, and subtle horizontal anamorphic glint
		float sd_s = max(dot(d, s_dir_n), 0.0);
		float s_vis = (1.0 - p_vis_a) * space_sun_gain;
		if (s_vis > 0.001 && sd_s > 0.001) {
			float s_disc = smoothstep(0.99945, 0.99990, sd_s) * 16.0;
			float s_corona = pow(sd_s, 220.0) * 1.35 + pow(sd_s, 24.0) * 0.14;
			vec3 s_up_ref = abs(s_dir_n.y) > 0.95 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
			vec3 s_right = normalize(cross(s_up_ref, s_dir_n));
			vec3 s_up = normalize(cross(s_dir_n, s_right));
			float s_x = dot(d, s_right);
			float s_y = dot(d, s_up);
			float s_streak = exp(-abs(s_y) * 125.0) * exp(-abs(s_x) * 9.5) * smoothstep(0.94, 0.997, sd_s) * 0.85;
			vec3 s_flare_col = mix(space_sun_col, vec3(0.76, 0.90, 1.0), 0.35);
			space_col += (space_sun_col * (s_disc + s_corona) + s_flare_col * s_streak) * s_vis;
		}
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
		vec3 eff_cloud_lit = cloud_lit_col;
		vec3 eff_cloud_shd = cloud_shd_col;
		if (sk_t > 0.001) {
			float t_twi = smoothstep(0.0, 0.52, sk_t);
			float t_ngt = smoothstep(0.46, 1.0, sk_t);
			vec3 twi_zen = vec3(0.032, 0.065, 0.145);
			vec3 twi_mid = vec3(0.11, 0.20, 0.34);
			vec3 twi_hor = vec3(0.32, 0.44, 0.58);
			vec3 twi_gnd = vec3(0.06, 0.10, 0.16);
			vec3 ngt_zen = vec3(0.004, 0.007, 0.018);
			vec3 ngt_mid = vec3(0.010, 0.016, 0.034);
			vec3 ngt_hor = vec3(0.024, 0.034, 0.056);
			vec3 ngt_gnd = vec3(0.010, 0.014, 0.024);
			eff_zenith = mix(mix(zenith_col, twi_zen, t_twi), ngt_zen, t_ngt);
			eff_mid = mix(mix(mid_col, twi_mid, t_twi), ngt_mid, t_ngt);
			eff_horizon = mix(mix(horizon_col, twi_hor, t_twi), ngt_hor, t_ngt);
			eff_ground = mix(mix(ground_col, twi_gnd, t_twi), ngt_gnd, t_ngt);
			eff_cloud_lit = mix(mix(cloud_lit_col, vec3(0.46, 0.58, 0.72), t_twi), vec3(0.05, 0.08, 0.14), t_ngt);
			eff_cloud_shd = mix(mix(cloud_shd_col, vec3(0.08, 0.13, 0.22), t_twi), vec3(0.012, 0.018, 0.034), t_ngt);
			eff_sun_col = mix(mix(sun_col, vec3(0.95, 0.90, 0.84), t_twi), vec3(0.65, 0.42, 0.38), t_ngt);
			eff_sun_size = max(0.004, sun_size * (1.0 - 0.72 * sk_t));
			eff_sun_gain = sun_gain * (1.0 - smoothstep(0.35, 0.96, sk_t));
			eff_mie = mie_strength * (1.0 - smoothstep(0.50, 0.98, sk_t) * 0.88);
		}
		float sun_left = 1.0 - gloom;
		eff_mie *= sun_left;
		vec3 sd = normalize(sun_dir);
		float sun_dot = max(dot(d, sd), 0.0);
		float corona = pow(sun_dot, 8.0) * 0.55 + pow(sun_dot, 48.0) * 1.05;
		float disk = sun_disc(sun_dot, eff_sun_size, 0.08, 0.012) * sun_left;
		vec3 sky_col;
		if (atmo_sky_tex_enabled > 0.5) {
			float u_raw = fract(atan(d.x, -d.z) / 6.2831853 + 0.5 + TIME * 0.00045);
			float v = clamp(acos(clamp(d.y, -1.0, 1.0)) / 3.14159265, 0.004, 0.996);
			sky_col = textureLod(atmo_sky_tex, vec2(u_raw, v), atmo_sky_tex_lod).rgb;
			float h_mist = exp(-pow(d.y / 0.055, 2.0));
			sky_col = mix(sky_col, eff_horizon, h_mist * 0.42);
			if (d.y < -0.02) {
				sky_col = mix(sky_col, eff_ground, smoothstep(0.0, 0.42, -d.y - 0.02));
			}
			if (eff_sun_gain > 0.02) {
				sky_col += eff_sun_col * (corona * eff_mie * 0.72 + disk * eff_sun_gain * 0.85);
			}
			if (storm_flash_strength > 0.005) {
				float sf_t = pow(max(dot(d, normalize(storm_flash_dir)), 0.0), 5.0) * smoothstep(0.02, 0.35, d.y);
				sky_col += storm_flash_col * sf_t * storm_flash_strength * 0.55;
			}
		} else {
			float up = clamp(d.y, 0.0, 1.0);
			float h_band = pow(1.0 - up, 3.2);
			float warm_dust = pow(1.0 - up, 5.5);
			sky_col = mix(eff_mid, eff_zenith, pow(up, 0.62));
			sky_col = mix(sky_col, eff_horizon, h_band);
			float warm_k = clamp(eff_sun_gain * 0.32, 0.0, 1.0);
			sky_col += mix(eff_horizon, vec3(1.0, 0.80, 0.48), warm_k) * warm_dust * (0.04 + 0.16 * warm_k);
			if (d.y < 0.0) {
				sky_col = mix(eff_horizon, eff_ground, smoothstep(0.0, 0.35, -d.y));
			}
			// Skip sun disc + aureole completely when eff_sun_gain <= 0.02 (Exegol has NO sun orb!)
			if (eff_sun_gain > 0.02) {
				float aureole = pow(sun_dot, 5.0) * 0.36;
				sky_col += eff_sun_col * (corona * eff_mie + aureole * eff_mie + disk * eff_sun_gain);
			}
			// 2-layer perspective procedural cloud canopy + intra-cloud storm sheet-lightning
			if (cloud_cover > 0.02 && d.y > 0.015) {
				vec2 c_uv = d.xz / (d.y + 0.16) * (0.28 * cloud_scale) + vec2(TIME * 0.008, TIME * 0.004);
				float c1 = fbm2(c_uv);
				float c2 = fbm2(c_uv * 2.35 + vec2(c1 * 1.1, -c1 * 0.8) + vec2(TIME * 0.012, -TIME * 0.007));
				float c_lo = clamp(1.0 - cloud_cover, 0.02, 0.92);
				float c_hi = min(0.99, c_lo + mix(0.42, 0.16, clamp(cloud_sharpness, 0.0, 1.0)));
				float dens = smoothstep(c_lo, c_hi, c1 * 0.68 + c2 * 0.32);
				float h_fade = smoothstep(0.015, 0.18, d.y);
				float sun_fwd = (eff_sun_gain > 0.02) ? (pow(sun_dot, 5.0) * (1.0 - dens * 0.55) * clamp(eff_sun_gain, 0.0, 1.0)) : 0.0;
				float belly_shd = smoothstep(0.25, 0.85, c2);
				float lit_w = clamp(0.25 + (1.0 - c2) * 0.55 - belly_shd * 0.16 + sun_fwd * 0.45, 0.0, 1.0);
				vec3 c_col = mix(eff_cloud_shd, eff_cloud_lit, lit_w);
				c_col += eff_sun_col * sun_fwd * 0.38;
				if (storm_flash_strength > 0.005) {
					float sf = pow(max(dot(d, normalize(storm_flash_dir)), 0.0), 6.0) * smoothstep(0.18, 0.80, dens);
					c_col += storm_flash_col * sf * storm_flash_strength * (0.65 + 0.70 * (1.0 - c2));
				}
				sky_col = mix(sky_col, c_col, dens * h_fade * 0.92);
			}
			float veil = pow(1.0 - clamp(abs(d.y), 0.0, 1.0), 10.0);
			vec3 veil_sun = (eff_sun_gain > 0.02) ? (eff_sun_col * pow(sun_dot, 4.0) * 0.35 * sun_left) : vec3(0.0);
			sky_col = mix(sky_col, eff_horizon + veil_sun, veil * 0.48);
		}

		if (sun2_strength > 0.01) {
			float s2d = max(dot(d, normalize(sun2_dir)), 0.0);
			float c2 = pow(s2d, 14.0) * 0.45 + pow(s2d, 64.0) * 0.85;
			float d2 = sun_disc(s2d, eff_sun_size * 0.7, 0.069, 0.0114);
			sky_col += sun2_col * (c2 * 0.55 + d2 * eff_sun_gain * 0.82) * sun2_strength * sun_left;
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
		if (gloom > 0.002) { // the same sums as dim_by_gloom()
			atmo_col = mix(atmo_col, vec3(0.90, 1.0, 1.10) * dot(atmo_col, vec3(0.2126, 0.7152, 0.0722)), gloom * 0.8) * (1.0 - 0.62 * gloom);
		}
		if (sk_t > 0.001) {
			float star_k = smoothstep(0.45, 0.98, sk_t) * smoothstep(-0.02, 0.34, d.y);
			atmo_col = mix(atmo_col, space_stars_only, star_k);
		}
	}

	// Stratospheric blend: horizon holds lush daylight while zenith darkens early into cobalt-indigo & stars
	float atmo_h = smoothstep(0.0, 0.48, atmo_blend);
	float atmo_z = smoothstep(0.28, 0.94, atmo_blend);
	float up_pow = pow(clamp(d.y, 0.0, 1.0), 0.58);
	float local_atmo = mix(atmo_h, atmo_z, up_pow);
	// Upper stratosphere cobalt deepening & progressive zenith-down star emergence
	if (strat_limb_amt > 0.005 && d.y > 0.02) {
		float upper_k = smoothstep(0.08, 0.72, d.y) * strat_limb_amt;
		atmo_col = mix(atmo_col, atmo_col * vec3(0.46, 0.62, 1.16), upper_k * 0.52);
		float star_emerge = smoothstep(0.14, 0.76, d.y) * strat_limb_amt * (1.0 - smoothstep(0.52, 0.96, atmo_blend));
		atmo_col += space_stars_only * (star_emerge * 1.15);
	}
	// Below horizon, preserve photorealistic AI globe until cloud-deck crossfade completes
	if (d.y < 0.0) {
		local_atmo = clamp(local_atmo * (1.0 - p_vis_a * 0.94), 0.0, 1.0);
	}
	vec3 final_col = mix(space_col, atmo_col, local_atmo);

	// Curved glowing Rayleigh atmospheric limb band hugging the receding/approaching planet horizon!
	if (strat_limb_amt > 0.005) {
		float limb_y = mix(-0.34, -0.015, clamp(atmo_blend, 0.0, 1.0));
		float dy_limb = d.y - limb_y;
		float limb_core = exp(-pow(dy_limb / 0.048, 2.0));
		float limb_halo = exp(-pow(max(dy_limb, 0.0) / 0.19, 2.0)) * smoothstep(-0.08, 0.02, dy_limb);
		float sun_limb_fwd = pow(max(dot(d, normalize(sun_dir)), 0.0), 4.0);
		vec3 limb_col = mix(planet_atmo_col, horizon_col * 1.15, 0.42) + sun_col * (sun_limb_fwd * 0.42 * clamp(sun_gain * 0.35, 0.0, 1.0));
		float limb_vis = (1.0 - p_vis_a * 0.65) * strat_limb_amt;
		final_col += limb_col * (limb_core * 0.46 + limb_halo * 0.24) * limb_vis;
	}

	// Sunlit procedural volumetric cloud-top horizon sea (eliminates hard flat ocean/terrain mesh edge!)
	if (cloud_horizon_veil > 0.005) {
		float ch_band = exp(-pow((d.y + 0.055) / 0.165, 2.0));
		float ch_below = smoothstep(0.06, -0.24, d.y) * smoothstep(-0.62, -0.18, d.y);
		float ch_mask = clamp(max(ch_band * 0.92, ch_below * 0.72), 0.0, 1.0);
		if (ch_mask > 0.005) {
			vec2 ch_uv = d.xz / (abs(d.y) + 0.22) * 0.62 + vec2(TIME * 0.014, -TIME * 0.009);
			float cn1 = fbm2(ch_uv);
			float cn2 = fbm2(ch_uv * 2.4 + vec2(cn1 * 0.9, -cn1 * 0.7));
			float c_billow = smoothstep(0.26, 0.84, cn1 * 0.65 + cn2 * 0.35);
			float sun_fwd_c = pow(max(dot(d, normalize(sun_dir)), 0.0), 5.0) * clamp(sun_gain * 0.36, 0.0, 1.0);
			vec3 ch_col = mix(cloud_shd_col * 1.08, cloud_lit_col * 1.04, clamp(0.38 + c_billow * 0.56 + sun_fwd_c * 0.35, 0.0, 1.0));
			ch_col += sun_col * (sun_fwd_c * 0.32 * (0.4 + 0.6 * c_billow));
			final_col = mix(final_col, ch_col, clamp(ch_mask * cloud_horizon_veil * (0.62 + 0.38 * c_billow), 0.0, 0.94));
		}
	}

	// Subtle directional re-entry plasma sky scatter during hypersonic descent
	if (reentry_sky_glow > 0.005) {
		float re_band = exp(-pow((d.y + 0.12) / 0.36, 2.0));
		vec3 re_col = mix(vec3(1.0, 0.36, 0.08), vec3(1.0, 0.78, 0.36), clamp(re_band, 0.0, 1.0));
		final_col += re_col * (re_band * reentry_sky_glow * 0.16);
	}
	if (AT_CUBEMAP_PASS) {
		if (ibl_studio_mode > 0.5) {
			// Hangar HDR studio softboxes (3 overhead light-strips + cool cyan side fill + warm floor bounce)
			float ov_strip = smoothstep(0.55, 0.90, d.y) * (0.35 + 0.65 * smoothstep(0.35, 0.85, abs(sin(d.x * 5.2))));
			float ov_cross = smoothstep(0.28, 0.62, d.y) * smoothstep(0.50, 0.92, abs(sin(d.z * 4.4))) * 0.45;
			vec3 studio_ov = vec3(0.96, 0.98, 1.0) * (ov_strip * 2.55 + ov_cross);
			float side_band = exp(-abs(d.y) * 3.2);
			vec3 side_fill = mix(vec3(0.34, 0.56, 0.82), vec3(0.76, 0.84, 0.94), smoothstep(-0.6, 0.6, d.x)) * side_band * 0.72;
			float floor_k = smoothstep(0.05, 0.72, -d.y);
			vec3 floor_bounce = max(ibl_under_col, vec3(0.22, 0.20, 0.18)) * floor_k * 0.65;
			vec3 key_spec = space_sun_col * pow(max(dot(d, s_dir_n), 0.0), 20.0) * 1.65;
			final_col += (vec3(0.18, 0.21, 0.26) + studio_ov + side_fill + floor_bounce + key_spec) * ibl_intensity;
		} else if (atmo_blend < 0.45) {
			// True vacuum-space chiaroscuro IBL: deep space floor + directional planet albedo bounce + crisp solar spec glint
			float orb_w = (1.0 - smoothstep(0.0, 0.45, atmo_blend)) * ibl_intensity;
			vec3 p_dir_n = normalize(planet_dir);
			float hemi_p = max(dot(d, p_dir_n), 0.0);
			float sd_key = max(dot(d, s_dir_n), 0.0);
			float sd_rim = max(dot(d, normalize(-s_dir_n + vec3(0.0, 0.25, 0.0))), 0.0);
			vec3 galactic_fill = vec3(0.012, 0.016, 0.026);
			vec3 p_col = mix(planet_atmo_col * 0.55, ibl_planet_bounce, 0.78);
			vec3 planet_lobe = p_col * pow(hemi_p, 2.2) * 0.24;
			vec3 under_lobe = ibl_under_col * smoothstep(0.15, 0.88, -d.y) * 0.16;
			vec3 sun_lobe = space_sun_col * (pow(sd_key, 12.0) * 0.28 + pow(sd_key, 48.0) * 2.25);
			vec3 rim_lobe = vec3(0.42, 0.56, 0.78) * pow(sd_rim, 7.0) * 0.14;
			final_col += (galactic_fill + planet_lobe + under_lobe + sun_lobe + rim_lobe) * orb_w;
		} else {
			float atmo_w = smoothstep(0.45, 0.85, atmo_blend) * max(0.35, ibl_intensity);
			vec3 sd_atmo = normalize(sun_dir);
			float sd_hi = max(dot(d, sd_atmo), 0.0);
			float eq_strip = exp(-abs(d.y) * 3.4);
			vec3 storm_floor = vec3(0.08, 0.11, 0.16) + ibl_under_col * smoothstep(0.0, 0.75, -d.y) * 0.45;
			vec3 storm_glint = mix(horizon_col, cloud_lit_col, 0.5) * eq_strip * 0.24;
			if (storm_flash_strength > 0.005) {
				storm_glint += storm_flash_col * pow(max(dot(d, normalize(storm_flash_dir)), 0.0), 4.0) * storm_flash_strength * 0.95;
			}
			vec3 sun_hi = (sun_gain > 0.02) ? (sun_col * pow(sd_hi, 18.0) * 0.85) : vec3(0.0);
			final_col += (storm_floor + storm_glint + sun_hi) * atmo_w;
		}
	}
	if (cloud_veil > 0.005) {
		float cv_sun = pow(max(dot(d, normalize(sun_dir)), 0.0), 4.0) * clamp(sun_gain * 0.34, 0.0, 1.0);
		float cv_wisp = n3(d * 4.6 + vec3(TIME * 0.08, -TIME * 0.12, TIME * 0.05));
		vec3 cv_col = mix(cloud_shd_col * 1.15, cloud_lit_col * 1.05, clamp(0.45 + cv_wisp * 0.45 + cv_sun * 0.40, 0.0, 1.0));
		cv_col += sun_col * (cv_sun * 0.28);
		final_col = mix(final_col, cv_col, clamp(cloud_veil * (0.72 + 0.28 * cv_wisp), 0.0, 0.88));
	}
	COLOR = final_col;
}
"""

const CLOUD_SEA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, fog_disabled;
uniform sampler2D cloud_sea_tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 top_col : source_color = vec3(1.0, 0.80, 0.44);
uniform vec3 mid_col : source_color = vec3(0.78, 0.40, 0.20);
uniform vec3 shadow_col : source_color = vec3(0.16, 0.09, 0.18);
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

	float h_deep = pow(h, 1.14);
	vec3 col = mix(shadow_col * 0.84, mid_col, smoothstep(0.18, 0.56, h_deep));
	col = mix(col, top_col, smoothstep(0.46, 0.88, h_deep) * (0.32 + slope * 0.68));
	col += sun_tint * (sss * 0.46 + smoothstep(0.74, 0.96, h) * slope * 0.24);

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

const VOLUMETRIC_CLOUD_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_front, fog_disabled;

// High-FPS 3D World-Space Volumetric Cloud Raymarcher (Omega Squadrons v0.19.1):
// IGN ray-start dithering, 18-step Desktop / 12-step Mobile adaptive march with 2x empty-space skip
// and entry snap-back, early ray termination (trans < 0.045), single-pass macro density with edge-only
// 3rd detail octave, single-tap directional-derivative sun lighting + analytical vertical AO, and
// dual-lobe Henyey-Greenstein silver lining. Forward+ and Forward Mobile Vulkan safe.

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler3D shape_3d : repeat_enable, filter_linear;
uniform sampler3D detail_3d : repeat_enable, filter_linear;
uniform sampler2D weather_tex : repeat_enable, filter_linear;

uniform vec3 box_min = vec3(-4800.0, -400.0, -5500.0);
uniform vec3 box_max = vec3(4800.0, 960.0, 4100.0);

uniform vec3 top_col : source_color = vec3(1.0, 0.84, 0.48);
uniform vec3 mid_col : source_color = vec3(0.78, 0.40, 0.20);
uniform vec3 shadow_col : source_color = vec3(0.16, 0.09, 0.18);
uniform vec3 sun_tint : source_color = vec3(1.0, 0.88, 0.56);
uniform vec3 haze_col : source_color = vec3(0.92, 0.56, 0.26);
uniform vec3 sun_dir = vec3(-0.48, 0.24, -0.84);

uniform float opacity = 1.0;
uniform float coverage = 0.62;
uniform float density_mult = 0.016;
uniform float base_deck_y = -155.0;
uniform float base_deck_strength = 1.0;
uniform float storm_darkening = 0.0;
uniform float lightning_intensity = 0.0;
uniform vec3 lightning_col : source_color = vec3(0.58, 0.78, 1.0);
uniform vec3 lightning_pos = vec3(-220.0, 420.0, -780.0);

uniform float tower_canyon_strength = 0.0;
uniform float canyon_half_w = 460.0;
uniform float godray_strength = 0.0;
uniform float layered_sky_strength = 0.0;

uniform float vortex_eye_strength = 0.0;
uniform vec3 vortex_center = vec3(0.0, 260.0, -640.0);
uniform float vortex_eye_radius = 680.0;

uniform float tunnel_arch_strength = 0.0;
uniform vec3 arch_a_pos = vec3(-260.0, 170.0, -280.0);
uniform vec3 arch_b_pos = vec3(320.0, 225.0, -780.0);

uniform float sandstorm_strength = 0.0;
uniform float near_fade_start = 4.0;
uniform float near_fade_end = 4.0;

uniform vec3 hero_clear_pos = vec3(0.0, 120.0, -1480.0);
uniform float hero_clear_radius = 520.0;
uniform float hero_clear_strength = 0.72;
uniform vec3 spawn_clear_pos = vec3(0.0, 120.0, 380.0);
uniform float spawn_clear_radius = 340.0;

uniform float weather_scale = 0.00018;
uniform float shape_scale = 0.00058;
uniform float detail_scale = 0.0024;
uniform float wind_speed = 9.0;

uniform float far_start = 1100.0;
uniform float far_end = 4400.0;
uniform float aerial_strength = 0.78;
uniform float max_ray_dist = 4400.0;
uniform int march_steps = 18;
uniform int max_steps = 18;
uniform int sun_steps = 1;
uniform vec2 seed_offset = vec2(0.0, 0.0);

varying vec3 v_world;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float eval_hg(float cos_t, float g) {
	float g2 = g * g;
	float denom = max(0.045, 1.0 + g2 - 2.0 * g * cos_t);
	return (1.0 - g2) / (pow(denom, 1.5) * 12.5663706);
}

// Dual-lobe Henyey-Greenstein silver lining + smooth multi-scattering lobe
vec2 cloud_phase_lobes(float cos_t) {
	float fwd = min(eval_hg(cos_t, 0.80), 4.75);
	float back = eval_hg(cos_t, -0.32);
	float single_l = (fwd * 0.62 + back * 0.38) * 2.15;
	float multi_l = mix(0.079577, eval_hg(cos_t, 0.30), 0.60) * 3.05;
	return vec2(single_l, multi_l);
}

// Single-tap domain-warped weather lookup (50% fewer texture fetches + 66% less trig)
vec4 sample_weather_fast(vec2 world_xz) {
	vec2 pos_w = world_xz + seed_offset + vec2(TIME * wind_speed, TIME * wind_speed * 0.42);
	pos_w += vec2(
		sin(dot(pos_w, vec2(0.00043, 0.00025))) * 108.0,
		cos(dot(pos_w, vec2(0.00027, -0.00046)) + 0.83) * 108.0
	);
	vec4 w = textureLod(weather_tex, pos_w * weather_scale, 0.0);
	float top_h = clamp(w.b, 0.24, 1.0);
	return vec4(w.r, w.g, top_h, w.a);
}

// Sculpted organic 3D volumetric cloud arch (proximity-culled before entry!)
float eval_cloud_arch(vec3 p, vec3 center, float yaw_rad, float bore_r, float wall_thick, float depth_half, vec4 sn) {
	vec3 q = p - center;
	if (abs(q.x) > 460.0 || abs(q.y) > 360.0 || abs(q.z) > 460.0) {
		return 0.0;
	}
	float cy = cos(yaw_rad);
	float sy = sin(yaw_rad);
	vec3 r = vec3(q.x * cy - q.z * sy, q.y, q.x * sy + q.z * cy);
	r.x += (sn.g - 0.5) * 112.0 + sin(r.y * 0.015 + r.z * 0.011) * 38.0;
	r.y += (sn.b - 0.5) * 88.0 + cos(r.x * 0.013 - r.z * 0.009) * 32.0;
	r.z += (sn.a - 0.5) * 82.0;
	float along = abs(r.z) / max(depth_half, 1.0);
	if (along > 1.45) {
		return 0.0;
	}
	float fbm_n = sn.r * 0.64 + sn.g * 0.24 + sn.b * 0.12;
	vec2 squashed = vec2(r.x * 0.84, max(r.y + bore_r * 0.14, -bore_r * 0.52) * 1.12);
	float rad_xy = length(squashed);
	float mid_r = bore_r + wall_thick * (0.48 + (sn.r - 0.5) * 0.34);
	float eff_thick = wall_thick * (0.58 + 0.56 * sn.g);
	float shell_d = abs(rad_xy - mid_r) / max(eff_thick, 1.0);
	float bore_clear = smoothstep(bore_r * 0.66, bore_r * 1.08, rad_xy);
	float crown_bias = smoothstep(-bore_r * 0.72, bore_r * 0.22, r.y);
	float shell = (1.0 - smoothstep(0.22, 1.08, shell_d)) * (1.0 - smoothstep(0.35, 1.32, along)) * bore_clear * (0.42 + 0.58 * crown_bias);
	return clamp(shell * smoothstep(0.24, 0.78, fbm_n + 0.20), 0.0, 1.0);
}

// Single-pass macro cloud density (returns unscaled 0..1 base density + weather/edge/height outputs)
float sample_cloud_macro(vec3 p, vec3 box_sz, vec3 box_ctr, vec3 wind_off, out float h_norm, out float edge_fade, out vec4 w_out) {
	vec2 rel_xz = abs(p.xz - box_ctr.xz) / max(box_sz.xz * 0.5, vec2(1.0));
	float box_edge = max(rel_xz.x, rel_xz.y);
	if (box_edge >= 0.995) {
		h_norm = 0.0;
		edge_fade = 0.0;
		w_out = vec4(0.0);
		return 0.0;
	}
	edge_fade = 1.0 - smoothstep(0.74, 0.99, box_edge);
	float h_raw = clamp((p.y - box_min.y) / box_sz.y, 0.0, 1.0);
	h_norm = h_raw;

	vec2 sample_xz = p.xz;
	float eye_r = 9999.0;
	float log_eye_r = 0.0;
	vec2 dv_eye = vec2(1.0, 0.0);
	if (vortex_eye_strength > 0.01) {
		dv_eye = p.xz - vortex_center.xz;
		eye_r = length(dv_eye);
		log_eye_r = log(max(eye_r, 90.0));
		float twist = (log_eye_r * 2.15 - TIME * 0.042) * vortex_eye_strength;
		float ct = cos(twist);
		float st = sin(twist);
		sample_xz = vortex_center.xz + vec2(dv_eye.x * ct - dv_eye.y * st, dv_eye.x * st + dv_eye.y * ct);
	}

	vec4 w = sample_weather_fast(sample_xz);
	w_out = w;

	// Fast 2-octave macro shape from pre-baked 3D Perlin-Worley texture (1 single 3D fetch)
	vec3 s_uv = (vec3(sample_xz.x, p.y, sample_xz.y) + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off) * shape_scale;
	vec4 sn = textureLod(shape_3d, s_uv, 0.0);
	float fbm_s = sn.r * 0.66 + sn.g * 0.34;

	float base_var = (w.a - 0.68) * 0.14;
	float eff_h = clamp((h_raw - base_var) / max(0.32, w.b * 0.92 + 0.18), 0.0, 1.0);
	float bot_grad = smoothstep(0.0, 0.16, eff_h);
	float top_grad = 1.0 - smoothstep(0.46, 0.96, eff_h);
	float tower_boost = mix(0.78, 1.18, w.g) * (1.0 + storm_darkening * 0.22);
	float bank_cov = clamp((w.r * 0.82 + w.g * 0.28) * tower_boost, 0.0, 1.0);
	float thresh = clamp(1.0 - coverage, 0.08, 0.84);
	float shaped = smoothstep(thresh * 0.72, thresh * 0.72 + 0.44, fbm_s * (0.42 + 0.72 * bank_cov)) * bot_grad * top_grad;

	// Proposal A: Bespin Cumulonimbus Anvil Towers & Sunlit Cloud Canyon
	float tower_d = 0.0;
	if (tower_canyon_strength > 0.01) {
		float h_t = clamp((p.y - (base_deck_y - 40.0)) / max(260.0, box_max.y - (base_deck_y - 40.0)), 0.0, 1.0);
		float canyon_cx = sin(p.z * 0.00145 + 0.55) * 195.0 + cos(p.z * 0.00072) * 85.0;
		float d_canyon = abs(p.x - canyon_cx);
		float anvil_flare = smoothstep(0.62, 0.86, h_t) * (1.0 - smoothstep(0.88, 1.0, h_t));
		float eff_canyon_w = canyon_half_w * (1.0 - anvil_flare * 0.36);
		float wall_mask = smoothstep(eff_canyon_w * 0.70, eff_canyon_w * 1.48, d_canyon);
		float col_cell = clamp(w.g * 0.85 + w.r * 0.42 + anvil_flare * 0.45, 0.0, 1.35);
		float col_v = smoothstep(0.0, 0.14, h_t) * (1.0 - smoothstep(0.76, 0.99, h_t));
		float cauli = smoothstep(0.24, 0.76, fbm_s * (0.58 + 0.64 * col_cell) + anvil_flare * 0.16);
		tower_d = cauli * col_v * wall_mask * (0.72 + 0.46 * anvil_flare) * tower_canyon_strength;
		float canyon_clear = smoothstep(eff_canyon_w * 0.48, eff_canyon_w * 1.05, d_canyon);
		shaped *= mix(1.0, canyon_clear, tower_canyon_strength * smoothstep(base_deck_y + 10.0, base_deck_y + 120.0, p.y) * 0.88);
		h_norm = max(h_norm, h_t * tower_canyon_strength);
	}

	// Proposal B: Height-gated 3-Layer Stratified Sky (Scarif, Mon Cala, Jakku, Starkiller)
	float layer_d = 0.0;
	if (layered_sky_strength > 0.01) {
		float l1_d = 0.0;
		if (h_raw < 0.28) {
			float l1_env = smoothstep(0.03, 0.10, h_raw) * (1.0 - smoothstep(0.15, 0.27, h_raw));
			l1_d = smoothstep(0.46, 0.82, fbm_s * (0.55 + 0.55 * w.a)) * l1_env * 0.48;
		}
		float l2_d = 0.0;
		if (h_raw > 0.26 && h_raw < 0.70) {
			float l2_h = clamp((h_raw - 0.28) / 0.40, 0.0, 1.0);
			float l2_env = smoothstep(0.0, 0.18, l2_h) * (1.0 - smoothstep(0.48, 0.96, l2_h));
			float well_mask = smoothstep(0.36, 0.74, w.r);
			l2_d = smoothstep(0.30, 0.78, fbm_s * (0.52 + 0.68 * well_mask * (0.7 + 0.5 * w.g))) * l2_env * well_mask * 1.15;
		}
		float l3_d = 0.0;
		if (h_raw > 0.75) {
			float l3_h = clamp((h_raw - 0.76) / 0.22, 0.0, 1.0);
			float l3_env = smoothstep(0.0, 0.28, l3_h) * (1.0 - smoothstep(0.55, 1.0, l3_h));
			if (l3_env > 0.005) {
				vec3 cir_uv = vec3((p.x + TIME * wind_speed * 2.2) * shape_scale * 0.22, p.y * shape_scale * 1.35, (p.z + p.x * 0.35) * shape_scale * 0.95);
				float cir_n = textureLod(shape_3d, cir_uv, 0.0).r;
				l3_d = smoothstep(0.48, 0.84, cir_n * (0.58 + 0.52 * w.b)) * l3_env * 0.56;
			}
		}
		layer_d = max(max(l1_d, l2_d), l3_d) * layered_sky_strength;
		shaped *= (1.0 - layered_sky_strength * 0.78);
	}

	// Proposal C: Exegol & Kamino Maelstrom Vortex Eyewall (zero atan() via Chebyshev quad-angle!)
	float vortex_d = 0.0;
	if (vortex_eye_strength > 0.01) {
		float funnel_r = vortex_eye_radius * mix(1.08, 0.78, smoothstep(0.35, 0.95, h_raw));
		float wall_in = smoothstep(funnel_r * 0.72, funnel_r * 1.35, eye_r);
		float eye_hole = smoothstep(funnel_r * 0.42, funnel_r * 1.02, eye_r);
		float v_env = smoothstep(0.04, 0.18, h_raw) * (1.0 - smoothstep(0.84, 0.99, h_raw));
		vec2 u_v = dv_eye / max(eye_r, 1.0);
		vec2 u2 = vec2(u_v.x * u_v.x - u_v.y * u_v.y, 2.0 * u_v.x * u_v.y);
		vec2 u4 = vec2(u2.x * u2.x - u2.y * u2.y, 2.0 * u2.x * u2.y);
		float phi = log_eye_r * 5.2 - TIME * 0.14;
		float spiral_ribs = 0.58 + 0.42 * (u4.y * cos(phi) + u4.x * sin(phi));
		vortex_d = smoothstep(0.24, 0.74, fbm_s * (0.62 + 0.52 * w.r * spiral_ribs)) * wall_in * v_env * 1.18 * vortex_eye_strength;
		shaped *= mix(1.0, eye_hole, vortex_eye_strength * smoothstep(0.28, 0.72, h_raw) * 0.92);
	}

	// Continuous billowing 3D cloud-sea floor (Bespin / Exegol)
	float sea_d = 0.0;
	if (base_deck_strength > 0.01) {
		float sea_wave = (sn.r - 0.5) * 115.0 + (sn.g - 0.5) * 62.0 + (w.r - 0.5) * 86.0;
		float sea_top = base_deck_y + sea_wave;
		float sea_h = 1.0 - smoothstep(sea_top - 64.0, sea_top + 64.0, p.y);
		float sea_floor_fade = smoothstep(box_min.y + 4.0, box_min.y + 48.0, p.y);
		sea_d = sea_h * (0.85 + 0.55 * sn.r) * sea_floor_fade * base_deck_strength;
		h_norm = max(h_norm, clamp((p.y - (base_deck_y - 120.0)) / 320.0, 0.0, 1.0));
	}

	float d = max(max(shaped, max(tower_d, max(layer_d, vortex_d))), sea_d * 1.12);

	// Carve clear flight corridors around hero landmark & player spawn
	float carve_h = (base_deck_strength > 0.01) ? smoothstep(base_deck_y - 10.0, base_deck_y + 72.0, p.y) : 1.0;
	if (hero_clear_strength > 0.01 && hero_clear_radius > 1.0) {
		float hd = length(p.xz - hero_clear_pos.xz);
		float hm = smoothstep(hero_clear_radius * 0.46, hero_clear_radius * 1.15, hd);
		d *= mix(1.0, mix(1.0, hm, hero_clear_strength), carve_h);
	}
	if (spawn_clear_radius > 1.0) {
		float sd = length(p.xz - spawn_clear_pos.xz);
		float sm = smoothstep(spawn_clear_radius * 0.42, spawn_clear_radius * 1.12, sd);
		d *= mix(1.0, sm, carve_h * 0.90);
	}

	// Proposal D: Sculpted fly-through 3D volumetric cloud arches (proximity-culled!)
	if (tunnel_arch_strength > 0.01) {
		float a1 = eval_cloud_arch(p, arch_a_pos, 0.34, 148.0, 142.0, 195.0, sn);
		float a2 = eval_cloud_arch(p, arch_b_pos, -0.46, 162.0, 152.0, 215.0, sn);
		d = max(d, max(a1, a2) * tunnel_arch_strength);
	}

	// Battlefront II (2017) Geonosis 3D Volumetric Rolling Haboob Sandstorm:
	// Anisotropic wind-sheared dust walls & low canyon gusts sweeping diagonally across Trippa Flats
	if (sandstorm_strength > 0.01) {
		// Diagonal gale wind shear leans dust walls forward with height
		vec2 gale_xz = vec2(p.x * 0.86 + p.z * 0.51, -p.x * 0.51 + p.z * 0.86);
		float shear_x = h_raw * 185.0 + (sn.g - 0.5) * 90.0;
		vec3 sand_uv = vec3(
			(gale_xz.x - TIME * wind_speed * 1.45 - shear_x) * shape_scale * 0.52,
			(p.y * 1.55 + sin(gale_xz.y * 0.0028 + TIME * 0.32) * 28.0) * shape_scale * 1.35,
			(gale_xz.y - TIME * wind_speed * 0.24) * shape_scale * 1.22
		);
		vec4 s_n = textureLod(shape_3d, sand_uv, 0.0);
		float s_fbm = s_n.r * 0.62 + s_n.g * 0.28 + s_n.b * 0.10;
		// Rolling haboob surge fronts moving across the battlefield with sunlit gaps between gusts
		float front_wave = 0.5 + 0.5 * sin(gale_xz.x * 0.00175 - TIME * 0.24 + w.r * 3.8);
		float haboob_front = smoothstep(0.24, 0.84, w.r * 0.64 + front_wave * 0.52);
		// Dense canyon-floor haboob wall tapering softly over upper 28% (zero hard box roof or horizon comb!)
		float floor_wall = smoothstep(0.0, 0.05, h_raw) * (1.0 - smoothstep(0.22, 0.70, h_raw));
		float gust_tower = smoothstep(0.02, 0.14, h_raw) * (1.0 - smoothstep(0.42, 0.86, h_raw)) * haboob_front;
		float veil_hi = smoothstep(0.28, 0.62, h_raw) * (1.0 - smoothstep(0.68, 0.94, h_raw)) * 0.22;
		float top_feather = 1.0 - smoothstep(0.72, 0.96, h_raw);
		float sand_env = clamp((floor_wall * 0.86 + gust_tower * 0.74 + veil_hi) * top_feather, 0.0, 1.25);
		float sand_thresh = clamp(0.84 - coverage * 0.72, 0.06, 0.68);
		float sand_d = smoothstep(sand_thresh, sand_thresh + 0.44, s_fbm * (0.48 + 0.72 * haboob_front) + floor_wall * 0.20) * sand_env;
		h_norm = clamp(h_raw * 0.85 + 0.15 * haboob_front, 0.0, 1.0);
		d = mix(d, max(d * (1.0 - sandstorm_strength), sand_d), sandstorm_strength);
	}

	return clamp(d, 0.0, 1.0);
}

// Fast 1-tap directional-derivative sun occlusion (1 single shape_3d lookup, zero weather/detail/trig!)
float sample_sun_tap_fast(vec3 p_s, vec4 w_cur, vec3 wind_off, vec3 box_sz) {
	float h_s = clamp((p_s.y - box_min.y) / box_sz.y, 0.0, 1.0);
	if (h_s >= 0.99 || h_s <= 0.01) {
		return 0.0;
	}
	vec3 s_uv = (p_s + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off) * shape_scale;
	if (sandstorm_strength > 0.01) {
		// Match wind-sheared haboob domain so sunlit golden dust crests cast crisp burnt-umber self-shadows!
		vec2 gale_s = vec2(p_s.x * 0.86 + p_s.z * 0.51, -p_s.x * 0.51 + p_s.z * 0.86);
		s_uv = vec3(
			(gale_s.x - TIME * wind_speed * 1.45 - h_s * 185.0) * shape_scale * 0.52,
			p_s.y * 1.55 * shape_scale * 1.35,
			(gale_s.y - TIME * wind_speed * 0.24) * shape_scale * 1.22
		);
	}
	vec4 sn = textureLod(shape_3d, s_uv, 0.0);
	float fbm_s = sn.r * 0.66 + sn.g * 0.34;
	float env_s = mix(
		smoothstep(0.0, 0.16, h_s) * (1.0 - smoothstep(0.55, 0.98, h_s)),
		(1.0 - smoothstep(0.16, 0.84, h_s)) * (1.0 - smoothstep(0.72, 0.96, h_s)),
		sandstorm_strength
	);
	float thresh = clamp(1.0 - coverage, 0.08, 0.84);
	float d_s = smoothstep(thresh * 0.70, thresh * 0.70 + 0.44, fbm_s * (0.46 + 0.68 * w_cur.r)) * env_s;
	if (base_deck_strength > 0.01) {
		float sea_h = 1.0 - smoothstep(base_deck_y - 55.0, base_deck_y + 72.0, p_s.y);
		d_s = max(d_s, sea_h * base_deck_strength * 0.92);
	}
	return d_s * density_mult;
}

#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define DIFF_X dFdx
#define DIFF_Y dFdy
#else
#define DIFF_X dFdxFine
#define DIFF_Y dFdyFine
#endif

vec2 intersect_aabb(vec3 ro, vec3 rd, vec3 bmin, vec3 bmax) {
	vec3 inv_d = 1.0 / (rd + vec3(1e-6 * sign(rd.x + 1e-8), 1e-6 * sign(rd.y + 1e-8), 1e-6 * sign(rd.z + 1e-8)));
	vec3 t0 = (bmin - ro) * inv_d;
	vec3 t1 = (bmax - ro) * inv_d;
	vec3 tmin_v = min(t0, t1);
	vec3 tmax_v = max(t0, t1);
	float t_near = max(max(tmin_v.x, tmin_v.y), tmin_v.z);
	float t_far = min(min(tmax_v.x, tmax_v.y), tmax_v.z);
	return vec2(t_near, t_far);
}

void fragment() {
	if (opacity <= 0.005) {
		discard;
	}

	vec3 ro = CAMERA_POSITION_WORLD;
	vec3 rd = normalize(v_world - ro);

	float raw_d = texture(depth_tex, SCREEN_UV).r;
	float scene_dist = max_ray_dist;
	if (raw_d > 0.000005) {
		vec4 ndc = vec4(SCREEN_UV * 2.0 - 1.0, raw_d, 1.0);
		vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
		if (abs(view_pos.w) > 0.00001) {
			view_pos.xyz /= view_pos.w;
			scene_dist = min(length(view_pos.xyz), max_ray_dist);
		}
	}

	vec2 hit = intersect_aabb(ro, rd, box_min, box_max);
	float t_start = max(hit.x, max(4.0, near_fade_start));
	float t_end = min(hit.y, min(scene_dist, max_ray_dist));

	vec3 box_sz = max(box_max - box_min, vec3(1.0));
	vec3 box_ctr = (box_min + box_max) * 0.5;
	vec3 wind_off = vec3(TIME * wind_speed * 0.85, 0.0, TIME * wind_speed * 0.36);

	vec3 sdir = normalize(sun_dir);
	float cos_theta = dot(rd, sdir);
	vec2 phase = cloud_phase_lobes(cos_theta);
	float shaft_phase = pow(max(cos_theta * 0.5 + 0.5, 0.0), 4.0) * godray_strength;

	// The start of the ray is scattered to hide the steps. Each 2x2 block of pixels covers four different depths and
	// shares the result at the end: as smooth as four times the steps, and without a pattern of dots.
	vec2 quad_odd = step(0.5, fract(FRAGCOORD.xy * 0.5));
	float ign = fract(52.9829189 * fract(dot(floor(FRAGCOORD.xy * 0.5), vec2(0.06711056, 0.00583715))));
	ign = fract(ign + quad_odd.x * 0.5 + quad_odd.y * 0.25);

	int step_cap = clamp(max_steps > 0 ? max_steps : march_steps, 8, 24);
	float n_steps = float(step_cap);
	float span = t_end - t_start;
	float base_step = span / n_steps;
	float t = t_start + base_step * (0.12 + ign * 0.84);
	float det_max_dist = (step_cap <= 12) ? 1400.0 : 2100.0;

	vec3 accum_light = vec3(0.0);
	float trans = 1.0;
	float hit_dist_sum = 0.0;
	float opac_sum = 0.0;
	float godray_acc = 0.0;
	bool in_empty = true;
	float prev_stride = 0.0;

	for (int i = 0; i < 24; i++) {
		if (i >= step_cap || t >= t_end || trans < 0.045) {
			break;
		}
		float frac = float(i) / n_steps;
		float fine_step = base_step * mix(0.56, 1.46, frac);
		vec3 p = ro + rd * t;

		float h_norm = 0.0;
		float edge_fade = 1.0;
		vec4 w_cur = vec4(0.5);
		float d_macro = sample_cloud_macro(p, box_sz, box_ctr, wind_off, h_norm, edge_fade, w_cur);

		if (d_macro > 0.012) {
			// Snap back half a coarse stride once when crossing from empty air into a cloud wall
			if (in_empty && prev_stride > fine_step * 1.15) {
				in_empty = false;
				t = max(t_start, t - prev_stride * 0.5);
				prev_stride = 0.0;
				continue;
			}
			in_empty = false;

			// 3rd detail octave evaluated ONLY on near cloud silhouette edges (0.02 < d_macro < 0.50)
			if (d_macro > 0.02 && d_macro < 0.50 && t < det_max_dist && trans > 0.14) {
				vec3 d_uv = (p + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off * 1.45) * detail_scale;
				vec4 det0 = textureLod(detail_3d, d_uv, 0.0);
				float det_w = det0.r * 0.68 + det0.g * 0.32;
				float erode = mix(0.28, 0.11, smoothstep(0.24, 0.50, d_macro));
				d_macro = smoothstep(det_w * erode, 1.0 - det_w * 0.08, d_macro);
			}

			float near_k = (near_fade_end > near_fade_start + 0.5) ? smoothstep(near_fade_start, near_fade_end, t) : 1.0;
			// Soft depth-termination feather near t_end eliminates horizon ridge comb/IGN stipple artifacts
			float depth_soft = (sandstorm_strength > 0.01) ? clamp((t_end - t) / max(1.0, fine_step * 1.45), 0.0, 1.0) : 1.0;
			float dens = d_macro * edge_fade * near_k * depth_soft * density_mult;
			if (dens > 0.00010) {
				// Fast 1-tap directional derivative sun light sample + analytical height-column AO
				float l_step = mix(68.0, 148.0, frac);
				float d_sun = sample_sun_tap_fast(p + sdir * l_step, w_cur, wind_off, box_sz);
				float col_occ = (1.0 - smoothstep(0.16, 0.92, h_norm)) * (0.42 + 0.78 * w_cur.r) * (0.60 + 0.55 * storm_darkening);
				float tau_sun = d_sun * (l_step * 1.55) + dens * 36.0 + col_occ * 1.12;

				float beam = exp(-tau_sun * 1.15);
				float multi2 = exp(-tau_sun * 0.36);
				float multi3 = exp(-tau_sun * 0.12);
				float powder = mix(0.72, 1.0, 1.0 - exp(-dens * 185.0));

				float sky_open = smoothstep(0.06, 0.90, h_norm);
				float sun_energy = phase.x * beam * powder * (0.48 + 0.52 * sky_open)
					+ phase.y * multi2 * (0.46 + 0.54 * sky_open)
					+ 0.28 * multi3 * sky_open;

				float storm_att = 1.0 - storm_darkening * (0.62 - 0.34 * sky_open);
				vec3 direct_col = sun_tint * top_col * sun_energy * storm_att * 1.18;
				vec3 amb_col = mix(shadow_col, mid_col, smoothstep(0.06, 0.66, h_norm)) * (0.50 + 0.50 * sky_open);
				amb_col += top_col * smoothstep(0.50, 0.96, h_norm) * 0.28 * (1.0 - storm_darkening * 0.55);
				vec3 ground_bounce = mid_col * (1.0 - h_norm) * 0.16 * (1.0 - storm_darkening * 0.65);
				vec3 lit_col = direct_col + amb_col + ground_bounce;
				if (sandstorm_strength > 0.01) {
					float mie_sand = pow(max(cos_theta * 0.5 + 0.5, 0.0), 3.0);
					lit_col += sun_tint * mie_sand * (0.18 + 0.32 * sky_open) * sandstorm_strength;
				}

				// Internal 3D volumetric sheet-lightning scattering (Exegol & Kamino storm vortices)
				if (lightning_intensity > 0.005) {
					float d_lt = length(p - lightning_pos);
					float radial_lt = exp(-d_lt / 780.0);
					float amb_lt = 0.22 + 0.78 * radial_lt;
					lit_col += lightning_col * lightning_intensity * amb_lt * (0.65 + 1.45 * radial_lt);
				}

				float step_trans = exp(-dens * fine_step);
				float step_alpha = 1.0 - step_trans;
				float w_acc = trans * step_alpha;
				accum_light += lit_col * w_acc;
				hit_dist_sum += t * w_acc;
				opac_sum += w_acc;
				trans *= step_trans;
			}
			t += fine_step;
			prev_stride = fine_step;
		} else {
			// Cheap diagonal crepuscular God Rays (1 fast sun tap on every 4th empty step)
			if (shaft_phase > 0.025 && t < 2400.0 && (i & 3) == 0) {
				float occ = sample_sun_tap_fast(p + sdir * 260.0, w_cur, wind_off, box_sz);
				float sunlit = exp(-occ * 240.0);
				godray_acc += sunlit * trans * (fine_step / 1450.0) * shaft_phase;
			}
			// Take 1 fine step right after snapping/exiting a cloud edge (prevents snap-back oscillation),
			// then resume full 2x coarse empty-space skipping across open air.
			float empty_stride = in_empty ? (fine_step * 2.0) : fine_step;
			t += empty_stride;
			prev_stride = empty_stride;
			in_empty = true;
		}
	}

	float final_a = clamp(opac_sum / 0.955, 0.0, 1.0);
	float gr_alpha = clamp(godray_acc * 0.50, 0.0, 0.26);

	vec3 cloud_col = opac_sum > 0.004 ? (accum_light / opac_sum) : sun_tint;
	float avg_dist = hit_dist_sum / max(opac_sum, 0.004);
	float aerial = smoothstep(far_start, far_end, avg_dist);
	cloud_col = mix(cloud_col, haze_col, aerial * aerial_strength);

	vec3 gr_col = sun_tint * top_col * 1.45;
	vec3 out_rgb = mix(cloud_col, gr_col, clamp(gr_alpha / max(final_a + gr_alpha, 0.004), 0.0, 1.0));
	float out_a = clamp(max(final_a, final_a + gr_alpha * (1.0 - final_a)) * opacity, 0.0, 0.985);

	// Blocks that straddle the edge of an object in front do not share, otherwise the object gets a bright fringe
	vec4 px = vec4(out_rgb * out_a, out_a);
	vec2 near = step(abs(vec2(DIFF_X(scene_dist), DIFF_Y(scene_dist))), vec2(4.0 + scene_dist * 0.10));
	px += DIFF_X(px) * (0.5 - quad_odd.x) * near.x;
	px += DIFF_Y(px) * (0.5 - quad_odd.y) * near.y;
	if (px.a < 0.004) {
		discard;
	}
	ALBEDO = px.rgb / px.a;
	ALPHA = px.a;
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
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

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

	float ndl_raw = dot(wn, l_dir) + panel_bump * 0.42;
	float ndl = smoothstep(-0.32, 0.82, ndl_raw);
	float sky_up = clamp(wn.y * 0.5 + 0.5, 0.0, 1.0);
	vec3 cool_shd = mix(vec3(0.26, 0.34, 0.46), haze_high_col * 0.62, 0.50);
	vec3 dir_light = mix(cool_shd * 0.32, sun_col * 1.12, ndl);
	vec3 sky_bounce = mix(haze_low_col * 0.18, haze_high_col * 0.24, sky_up);
	float panel_crevice = mix(0.82, 1.10, smoothstep(0.18, 0.82, dot(h_alb, vec3(0.333))));
	float ndv = clamp(abs(dot(wn, view_dir)), 0.0, 1.0);
	float rim = pow(max(0.0001, 1.0 - ndv), 3.0) * 0.35 * smoothstep(-0.20, 0.50, ndl_raw);
	vec3 lit_ship = alb * panel_crevice * (dir_light + sky_bounce) + sun_col * rim;

	float elev = clamp((ray_dir.y - 0.12) / 0.38, 0.0, 1.0);
	vec3 sky_haze = mix(haze_low_col, haze_high_col, elev);
	float sun_align = clamp(dot(ray_dir, l_dir), 0.0, 1.0);
	sky_haze += sun_col * pow(sun_align, 4.0) * mie_gain;

	float raw_fade = 1.0 - exp(-max(0.0, dist - 1000.0) * atmo_density);
	float haze_k = clamp(max(raw_fade, min_fade), 0.0, min(max_fade, 0.90));
	ALBEDO = mix(lit_ship, sky_haze * 0.94, haze_k);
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
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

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
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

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
	vec2 flow = vec2(v_seed * 1.13 + TIME * 0.14, -TIME * 0.42 + v_seed * 0.79);
	float n1 = vb_fbm(p * 2.15 + flow, mobile_mode);
	float n2 = vb_fbm(p * 4.35 - flow * 1.28 + vec2(3.17, -2.41), mobile_mode);

	// fBM edge breakup + soft non-reversed radial falloff (kills stacked-bead look & quad border edges)
	float r_turb = (n1 * 0.62 + n2 * 0.38 - 0.5) * 0.48;
	float d_norm = clamp(r + r_turb, 0.0, 1.0);
	float radial = pow(1.0 - smoothstep(0.10, 0.96, d_norm), 1.55);
	float outer_guard = pow(1.0 - smoothstep(0.56, 0.95, r), 1.35);
	float billow = clamp(0.40 + n1 * 0.72 + n2 * 0.32, 0.0, 1.38);
	float cam_fade = smoothstep(14.0, 56.0, length(CAMERA_POSITION_WORLD - v_world));
	float top_feather = 1.0 - smoothstep(0.64, 1.0, v_t) * 0.56;
	float base_feather = 0.70 + 0.30 * smoothstep(0.0, 0.09, v_t);
	float alpha_final = clamp(radial * billow * outer_guard * 1.24, 0.0, 1.0) * v_alpha_w * top_feather * base_feather * cam_fade;
	if (alpha_final < 0.012) {
		discard;
	}

	float lobe_lit = clamp((-p.y * 0.36 - p.x * 0.16 + 0.46) + n1 * 0.44 + (n2 - 0.5) * 0.28, 0.0, 1.0);
	float rim_lobe = smoothstep(0.54, 0.92, lobe_lit) * smoothstep(0.18, 0.78, r);
	vec3 smoke_lo = dark_col * 0.52;
	vec3 smoke_hi = mix(dark_col * 1.62 + vec3(0.055, 0.055, 0.058), dark_col * 1.28 + vec3(0.042, 0.046, 0.052), v_t);
	vec3 col = mix(smoke_lo, smoke_hi, lobe_lit) + vec3(0.06, 0.068, 0.078) * rim_lobe * (0.35 + 0.65 * v_t);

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
uniform sampler2D photo_primary_alb : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D photo_primary_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D photo_primary_rgh : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D photo_rock_alb : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D photo_rock_nrm : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D photo_rock_rgh : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float use_photo_tex = 0.0;
uniform float photo_uv_scale = 0.012;
uniform float photo_blend = 0.60;
uniform float hoth_tracks = 0.0;

varying vec3 v_world;
varying vec3 v_world_n;
varying float v_local_y;

vec3 sample_photo_anti_tile(sampler2D tex, vec2 wp, float sc_uv, float mac, float is_mob) {
	vec2 uv1 = wp * sc_uv;
	vec3 s1 = texture(tex, uv1).rgb;
	if (is_mob > 0.5) {
		return s1;
	}
	mat2 rot_at = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 uv2 = (rot_at * wp) * (sc_uv * 0.37) + vec2(0.31, 0.47);
	vec3 s2 = texture(tex, uv2).rgb;
	float w = clamp(0.45 + (mac - 0.5) * 0.24, 0.30, 0.62);
	return mix(s1, s2, w);
}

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
		// Organic multi-scale wind-swept barchan dunes (zero sawtooth zebra striping)
		float ridge1 = 1.0 - abs(at_n2((r1 * wp) * (sc * 0.65) + vec2(n1 * 1.1, -n2 * 0.8)) * 2.0 - 1.0);
		ridge1 = pow(max(0.0001, ridge1), 1.35);
		float drift2 = at_n2((r2 * wp) * (sc * 2.2) + vec2(n1 * 1.4, n2 * 0.9));
		vec2 w_uv = (r1 * wp) * (sc * 4.5);
		float fine_rip = sin(w_uv.x * 0.85 + (n1 - 0.5) * 2.0 + (n2 - 0.5) * 0.7) * 0.5 + 0.5;
		h = n1 * 0.34 + ridge1 * 0.44 + drift2 * 0.16 + fine_rip * 0.06;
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
	float fine_fade = 1.0 - smoothstep(220.0, 980.0, cam_d);
	float bump_fade = 1.0 - smoothstep(320.0, 1400.0, cam_d);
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
	float bump_gain = (biome_id == 0) ? 1.18 : ((biome_id == 2) ? 1.85 : ((biome_id == 7) ? 2.80 : 2.35));
	vec3 grad_xz = vec3((h0 - hx) * bump_gain, 0.0, (h0 - hz) * bump_gain);
	vec3 up_tan = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
	float up_len = length(up_tan);
	vec3 cliff_bump = (up_len > 0.01 ? (up_tan / up_len) : vec3(0.0)) * ((strata_v0 - strata_v1) * 2.1 * smoothstep(0.18, 0.55, slope));
	vec3 tangent_n = grad_xz - base_wn * dot(grad_xz, base_wn) + cliff_bump;
	vec3 world_n = normalize(base_wn + tangent_n * norm_atten * (0.35 + 0.65 * bump_fade));

	mat2 rot_m = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	float macro = at_n2((rot_m * wp) * (sc * 0.42) + vec2(3.7, -6.1));
	float micro = at_n2((rot_m * wp) * (sc * 14.0) + vec2(h0 * 1.5, -macro * 1.3));
	float crevice_ao = mix(0.68, 1.06, smoothstep(0.14, 0.72, h0));
	float cliff_blend = smoothstep(0.20, 0.56, slope + (macro - 0.5) * 0.16);

	// 2-octave rotated photogrammetry PBR sampling with orbital distance AA
	vec3 photo_alb_p = vec3(0.5);
	vec3 photo_alb_r = vec3(0.5);
	float photo_rgh_p = 0.65;
	float photo_rgh_r = 0.78;
	vec2 photo_n_xy = vec2(0.0);
	if (use_photo_tex > 0.5) {
		photo_alb_p = sample_photo_anti_tile(photo_primary_alb, wp, photo_uv_scale, macro, mobile_mode);
		photo_alb_r = sample_photo_anti_tile(photo_rock_alb, wp, photo_uv_scale * 0.82, macro, mobile_mode);
		if (bump_fade > 0.01) {
			vec3 pn_p = sample_photo_anti_tile(photo_primary_nrm, wp, photo_uv_scale, macro, mobile_mode);
			vec3 pn_r = sample_photo_anti_tile(photo_rock_nrm, wp, photo_uv_scale * 0.82, macro, mobile_mode);
			vec2 n_mix = mix(pn_p.xy, pn_r.xy, cliff_blend) * 2.0 - 1.0;
			photo_n_xy = n_mix * (0.48 * bump_fade * photo_blend);
			vec3 p_tan = vec3(photo_n_xy.x, 0.0, photo_n_xy.y);
			p_tan = p_tan - base_wn * dot(p_tan, base_wn);
			world_n = normalize(world_n + p_tan);
		}
		if (fine_fade > 0.01) {
			photo_rgh_p = sample_photo_anti_tile(photo_primary_rgh, wp, photo_uv_scale, macro, mobile_mode).r;
			photo_rgh_r = sample_photo_anti_tile(photo_rock_rgh, wp, photo_uv_scale * 0.82, macro, mobile_mode).r;
		}
	}
	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

	vec3 alb = mix(base_col, cliff_col, cliff_blend);
	vec3 em = vec3(0.0);
	float rough = 0.82;
	float metal = 0.04;
	float spec = 0.45;
	float accent_lum = dot(accent_col, vec3(0.299, 0.587, 0.114));
	float photo_rock_w = cliff_blend;

	if (biome_id == 0) {
		// Organic wind-swept golden-ochre to dusty terracotta dunes (ZERO zebra stripes)
		float dune_lit = smoothstep(0.24, 0.78, h0 * 0.65 + macro * 0.35);
		vec3 sand_lit = base_col * vec3(1.06, 1.01, 0.94);
		vec3 sand_hollow = base_col * vec3(0.84, 0.78, 0.76);
		vec3 sand = mix(sand_hollow, sand_lit, dune_lit);
		vec2 w_uv = (rot_m * wp) * (sc * 2.6);
		float streak = at_n2(vec2(w_uv.x * 0.45, w_uv.y * 2.4 + macro * 1.4));
		sand *= (0.93 + 0.14 * streak + (micro - 0.5) * 0.06);
		float scree_m = smoothstep(0.24, 0.58, slope + (macro - 0.5) * 0.22);
		photo_rock_w = scree_m;
		vec3 scree = cliff_col * (0.78 + 0.38 * h0) * (0.90 + 0.20 * micro);
		alb = mix(sand, scree, scree_m);
		float sparkle = smoothstep(0.86, 0.98, micro * (0.65 + 0.35 * dune_lit)) * (1.0 - scree_m) * norm_atten * fine_fade;
		rough = mix(0.82, 0.92, scree_m) - sparkle * 0.32;
		metal = 0.03;
		spec = 0.48 + sparkle * 0.34;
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
		// Snow: glinting glacial blue ice scatter + wind-scoured snowdrifts + Hoth AT-AT march tracks + granite crags
		float valley = 1.0 - smoothstep(0.22, 0.74, h0);
		vec3 snow_shadow = base_col * vec3(0.70, 0.82, 1.04);
		vec3 snow_lit = base_col * vec3(1.05, 1.06, 1.08);
		vec3 snow_c = mix(snow_lit, snow_shadow, valley * 0.55);
		snow_c *= (0.94 + 0.12 * macro);
		float ice_band = smoothstep(0.58, 0.86, strata_v0 * 0.55 + macro * 0.45);
		float ridge_ice = smoothstep(0.62, 0.90, h0) * (1.0 - smoothstep(0.18, 0.48, slope));
		vec3 glacial_ice = vec3(0.38, 0.72, 0.96);
		if (accent_lum > 0.005) {
			snow_c = mix(snow_c, mix(accent_col * 1.04, glacial_ice, 0.42), ice_band * 0.26);
		}
		snow_c = mix(snow_c, glacial_ice * 1.12, ridge_ice * 0.16);
		float rock_m = smoothstep(0.18, 0.48, slope + (macro - 0.5) * 0.18);
		photo_rock_w = rock_m;
		vec3 granite = cliff_col * (0.68 + 0.52 * strata_v0) * (0.86 + 0.26 * micro);
		float frost = smoothstep(0.56, 0.86, strata_v0) * (1.0 - smoothstep(0.42, 0.76, slope));
		granite = mix(granite, base_col * 0.92, frost * 0.45);
		alb = mix(snow_c, granite, rock_m);
		// Hoth AT-AT parallel twin walker march lanes aligned to the 4 Imperial walkers
		float track_k = 0.0;
		if (hoth_tracks > 0.5 && rock_m < 0.35 && wp.y < -110.0 && wp.y > -1650.0) {
			float d_lane = min(min(abs(wp.x + 235.0), abs(wp.x - 235.0)), min(abs(wp.x + 115.0), abs(wp.x - 145.0)));
			float twin = 1.0 - smoothstep(1.8, 4.6, abs(d_lane - 6.8));
			float stride = smoothstep(0.28, 0.82, sin(wp.y * 0.19 + step(6.8, d_lane) * 3.14159));
			float z_env = smoothstep(-1650.0, -1380.0, wp.y) * (1.0 - smoothstep(-150.0, -110.0, wp.y));
			float lane_env = (1.0 - smoothstep(10.0, 14.0, d_lane)) * z_env;
			track_k = twin * (0.42 + 0.58 * stride) * z_env * (1.0 - rock_m) * (1.0 - smoothstep(120.0, 950.0, cam_d));
			alb = mix(alb, alb * vec3(0.72, 0.78, 0.88), track_k * 0.78);
			alb = mix(alb, alb * 0.94, lane_env * 0.15);
		}
		float sparkle = smoothstep(0.86, 0.98, micro * (0.70 + 0.30 * (1.0 - valley))) * (1.0 - rock_m) * norm_atten * fine_fade;
		rough = mix(mix(0.46, 0.26, max(ice_band, ridge_ice * 0.8)), 0.84, rock_m) - sparkle * 0.18 - track_k * 0.12;
		metal = mix(0.05, 0.08, rock_m);
		spec = mix(0.62 + sparkle * 0.36 + track_k * 0.16, 0.42, rock_m);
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
		// Tropical: turquoise submerged coral reef, glossy mirror-wet shoreline, lifted coral white-gold sand & lush jungle canopy
		float above_w = wy - waterline_y;
		float has_water = smoothstep(-5000.0, -4000.0, waterline_y);
		float sub_k = (1.0 - smoothstep(-0.35, 0.35, above_w)) * has_water;
		float beach_k = (1.0 - smoothstep(2.2, 5.2, above_w + (macro - 0.5) * 1.25)) * has_water;
		float wet_k = (1.0 - smoothstep(-0.15, 4.5, above_w + (macro - 0.5) * 0.75)) * has_water;
		float wet_core = (1.0 - smoothstep(-0.10, 1.85, above_w + (macro - 0.5) * 0.45)) * has_water;
		vec3 sand_base = (accent_lum > 0.005 ? accent_col : vec3(0.95, 0.92, 0.81)) * (0.94 + 0.10 * h0 + (micro - 0.5) * 0.06);
		float ripple_n = sin(dot(wp, vec2(0.76, 0.65)) * 1.4 + macro * 5.2) * 0.025;
		vec3 sand_c = clamp(sand_base * (1.0 + ripple_n), vec3(0.0), vec3(1.05));
		// Wet shoreline sand: darkened 0.62x with mirror-wet specular sheen along tide edge
		sand_c = mix(sand_c, sand_c * vec3(0.62, 0.59, 0.54), clamp(wet_k * 0.45 + wet_core * 0.48, 0.0, 0.88));
		sand_c = mix(sand_c, vec3(0.28, 0.70, 0.66) * (0.88 + 0.20 * micro), sub_k * 0.85);
		vec3 moss_lo = base_col * vec3(0.68, 0.82, 0.62);
		vec3 moss_hi = base_col * vec3(1.22, 1.24, 0.86);
		vec3 foliage_floor = mix(moss_lo, moss_hi, clamp(macro * 0.58 + h0 * 0.42, 0.0, 1.0)) * (0.88 + 0.22 * micro);
		vec3 land = mix(foliage_floor, sand_c, beach_k);
		float lime_m = smoothstep(0.28, 0.58, slope + (macro - 0.5) * 0.12) * (1.0 - sub_k);
		photo_rock_w = clamp(max(beach_k, lime_m), 0.0, 1.0);
		float lime_band = 0.76 + 0.38 * strata_v0;
		vec3 limestone = cliff_col * lime_band * (0.90 + 0.20 * micro);
		alb = mix(land, limestone, lime_m);
		float sand_rgh = mix(0.78, 0.14, clamp(wet_k * 0.52 + wet_core * 0.55, 0.0, 1.0));
		rough = mix(mix(0.86, sand_rgh, beach_k), 0.86, lime_m);
		metal = mix(0.02, 0.08, wet_core * (1.0 - lime_m));
		spec = mix(0.42, 0.92, clamp(wet_k * 0.55 + wet_core * 0.50, 0.0, 1.0) * (1.0 - lime_m));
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

	// Blend photogrammetry PBR albedo & roughness with orbital distance fade
	if (use_photo_tex > 0.5) {
		vec3 p_alb = mix(photo_alb_p, photo_alb_r, clamp(photo_rock_w, 0.0, 1.0));
		float p_lum = dot(p_alb, vec3(0.299, 0.587, 0.114));
		vec3 p_det = mix(vec3(p_lum), p_alb, 0.45);
		float pb_w = photo_blend * (0.36 + 0.64 * fine_fade);
		alb = mix(alb, clamp(alb * (0.44 + p_det * 1.16), vec3(0.0), vec3(1.35)), pb_w);
		if (fine_fade > 0.01) {
			float p_rgh = mix(photo_rgh_p, photo_rgh_r, clamp(photo_rock_w, 0.0, 1.0));
			float preserve_wet = smoothstep(0.14, 0.38, rough);
			rough = mix(rough, clamp(rough * (0.64 + p_rgh * 0.70), 0.12, 0.96), photo_blend * fine_fade * preserve_wet);
		}
	}

	// Crevice AO + subtle sky-ambient lift in deepest shadow folds
	alb = mix(alb * crevice_ao, alb * crevice_ao + ambient_col * 0.06, 1.0 - crevice_ao * 0.5);

	// Phones have no natural haze, so distance is painted into the ground there. On desktop the scene fog does it.
	float aerial = (mobile_mode > 0.5)
		? smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d) * clamp(haze_strength * 0.72, 0.0, 0.52)
		: 0.0;
	ALBEDO = mix(alb, haze_col * 0.40, aerial);
	EMISSION = em * (1.0 - aerial * 0.65);
	ROUGHNESS = clamp(mix(rough, 0.95, aerial * 0.70), 0.12, 0.96);
	METALLIC = clamp(metal * (1.0 - aerial * 0.60), 0.0, 0.75);
	SPECULAR = clamp(spec * (1.0 - aerial * 0.60), 0.0, 0.95);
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
uniform vec3 under_bounce_col : source_color = vec3(0.0, 0.0, 0.0);
uniform float under_bounce_e = 0.0;
uniform float min_atmo_floor = 0.22;
uniform vec3 win_col : source_color = vec3(1.0, 0.88, 0.68);
uniform float win_strength = 0.42;

varying vec3 v_world;
varying vec3 v_world_n;
varying vec3 v_rel_pos;

float da_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

void vertex() {
	vec3 w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world = w_pos;
	v_world_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_rel_pos = w_pos - MODEL_MATRIX[3].xyz;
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

	// Soft underside atmospheric bounce + explicit theater firelight/lightning belly bounce
	float underside = smoothstep(0.0, 0.85, max(-wn.y, 0.0));
	float warm_world = smoothstep(-0.02, 0.08, atmo_col.r - atmo_col.b);
	vec3 under_col = mix(
		atmo_col * vec3(0.92, 1.02, 1.12),
		atmo_col * vec3(1.28, 0.84, 0.56) + vec3(0.032, 0.012, 0.004),
		warm_world
	);
	vec3 haze_tint = mix(atmo_col, under_col, underside * 0.46);
	vec3 custom_under = under_bounce_col * under_bounce_e * smoothstep(0.05, 0.85, max(-wn.y, 0.0)) * (1.0 - haze_k * 0.42);

	// Multiplied crisp pinhole window emissions from texture (never floods the hull)
	vec3 win_em = vec3(0.0);
	if (has_emission_tex > 0.5) {
		vec3 em_s = texture(emission_tex, UV).rgb;
		float em_l = dot(em_s, vec3(0.299, 0.587, 0.114));
		float pinhole = smoothstep(0.08, 0.34, em_l);
		win_em = em_s * emission_col * emission_energy * pinhole * (1.0 - haze_k * 0.55);
	}

	// Procedural vertical-face micro-window deck strips (strictly stepped/vertical walls abs(wn.y) < 0.45)
	vec3 proc_win = vec3(0.0);
	if (win_strength > 0.01 && abs(wn.y) < 0.45) {
		float vert_m = 1.0 - smoothstep(0.28, 0.45, abs(wn.y));
		vec2 wp_w = (abs(wn.x) > abs(wn.z)) ? v_rel_pos.zy : v_rel_pos.xy;
		vec2 wg = vec2(wp_w.x * 0.24, wp_w.y * 0.16);
		vec2 cid = floor(wg);
		vec2 cf = abs(fract(wg) - 0.5) * 2.0;
		float block_id = da_h21(floor(cid * vec2(0.18, 0.35)));
		float pane_id = da_h21(cid + vec2(17.3, 41.7));
		float pane_box = (1.0 - smoothstep(0.22, 0.44, cf.x)) * (1.0 - smoothstep(0.14, 0.34, cf.y));
		float lit_win = smoothstep(0.72, 0.92, block_id) * smoothstep(0.76, 0.95, pane_id);
		float w_fade = 1.0 - smoothstep(2600.0, 5200.0, cam_d);
		proc_win = win_col * pane_box * lit_win * vert_m * win_strength * w_fade * (1.0 - haze_k * 0.48);
	}

	// Minimum atmospheric scattering floor so distant capitals (e.g. Kamino) never render darker than storm clouds
	float floor_k = max(haze_k * 0.56, min_atmo_floor * (0.55 + 0.45 * dist_fade));
	ALBEDO = mix(alb, haze_tint, haze_k * 0.36) * (1.0 - haze_k * 0.54);
	EMISSION = haze_tint * floor_k + custom_under + win_em + proc_win;
	METALLIC = 0.04;
	ROUGHNESS = 0.94;
	SPECULAR = 0.0;
}
"""

const PANAVISION_VIGNETTE_SHADER := """
shader_type canvas_item;
render_mode blend_mix;

uniform float vig_strength = 0.24;
uniform float max_alpha = 0.18;
uniform float grain_strength = 0.008;
uniform float mobile_mode = 0.0;

float pv_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

void fragment() {
	vec2 c = UV - vec2(0.5);
	vec2 ac = vec2(c.x * 0.92, c.y * 1.18);
	float vig = clamp(dot(ac, ac) * vig_strength, 0.0, max_alpha);
	float alpha = vig;
	vec3 col = vec3(0.0);
	if (mobile_mode < 0.5 && grain_strength > 0.0005) {
		float g = pv_h21(floor(FRAGCOORD.xy) + vec2(fract(TIME * 24.0) * 173.0, fract(TIME * 17.0) * 91.0)) - 0.5;
		float ga = abs(g) * grain_strength;
		alpha = clamp(vig + ga, 0.0, max_alpha + 0.02);
		col = mix(vec3(0.0), vec3(g > 0.0 ? 1.0 : 0.0), clamp(ga / max(0.0001, alpha), 0.0, 0.35));
	}
	COLOR = vec4(col, alpha);
}
"""

const PLUME_6DIR_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform sampler2D plume_a_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D plume_b_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D plume_flow_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;

uniform vec3 dark_col : source_color = vec3(0.10, 0.095, 0.09);
uniform vec3 ember_col : source_color = vec3(1.0, 0.44, 0.10);
uniform vec3 sun_dir_world = vec3(-0.45, 0.36, -0.82);
uniform vec3 sun_col : source_color = vec3(1.15, 1.04, 0.88);
uniform vec3 ambient_col : source_color = vec3(0.24, 0.28, 0.34);
uniform vec3 wind_dir = vec3(0.94, 0.0, 0.33);
uniform float anim_fps = 14.0;
uniform float flow_strength = 0.030;
uniform float soft_fade_dist = 18.0;
uniform float mobile_mode = 0.0;

varying float v_t;
varying float v_seed;
varying float v_alpha_w;
varying float v_flip_x;
varying vec3 v_world;
varying vec3 v_right_w;
varying vec3 v_up_w;
varying vec3 v_fwd_w;

void vertex() {
	// INSTANCE_CUSTOM: x = normalized height along plume [0..1], y = random seed [0..1],
	// z = initial roll [0..1], w = base alpha weight
	v_t = INSTANCE_CUSTOM.x;
	v_seed = INSTANCE_CUSTOM.y * 64.0;
	v_flip_x = (fract(INSTANCE_CUSTOM.y * 13.7) > 0.5) ? 1.0 : 0.0;
	float rot_init = INSTANCE_CUSTOM.z * 6.2831853;
	v_alpha_w = INSTANCE_CUSTOM.w;

	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);

	// Continuous wind sway & turbulent buoyancy drift (stronger high up, anchored tightly at base!)
	vec3 w_n = normalize(length(wind_dir) > 0.001 ? wind_dir : vec3(1.0, 0.0, 0.35));
	vec3 w_up = abs(w_n.y) > 0.95 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 w_perp = normalize(cross(w_up, w_n));
	float sway_amp = (0.04 + v_t * 0.24) * sx;
	float sway_lat = sin(TIME * 0.55 + v_seed * 0.73 + v_t * 3.2) * sway_amp;
	float sway_dw = cos(TIME * 0.40 + v_seed * 1.19 - v_t * 2.5) * sway_amp * 0.72;
	float rise_bob = sin(TIME * 0.78 + v_seed * 1.61 + v_t * 3.8) * sx * (0.03 + v_t * 0.06);
	inst_pos += w_n * sway_dw + w_perp * sway_lat + vec3(0.0, rise_bob, 0.0);

	// Gentle swirl rotation (kept subtle so +Y top lighting stays aligned with sky)
	float rot_dir = (fract(v_seed * 0.37) > 0.5) ? 1.0 : -1.0;
	float rot_a = (rot_init - 3.1415926) * 0.22 + sin(TIME * 0.22 + v_seed) * 0.18 * rot_dir;

	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 base_right = normalize(cross(ref_up, fwd_w));
	vec3 base_up = cross(fwd_w, base_right);

	float c = cos(rot_a);
	float s = sin(rot_a);
	vec3 right_w = base_right * c + base_up * s;
	vec3 up_w = -base_right * s + base_up * c;
	v_right_w = right_w;
	v_up_w = up_w;
	v_fwd_w = fwd_w;

	vec3 r_sc = right_w * sx;
	vec3 u_sc = up_w * sy;
	mat4 bm = mat4(
		vec4(r_sc, 0.0),
		vec4(u_sc, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
	v_world = inst_pos + r_sc * VERTEX.x + u_sc * VERTEX.y;
}

void fragment() {
	// Per-puff asynchronous speed & phase eliminates visible repetition from 100 m and 1500 m
	float speed_mul = 0.84 + 0.32 * fract(v_seed * 0.19);
	float f_loop = mod(v_seed + v_t * 21.0 + TIME * anim_fps * speed_mul, 64.0);
	float f0 = floor(f_loop);
	float f1 = mod(f0 + 1.0, 64.0);
	float blend_t = fract(f_loop);

	vec2 cell_uv = UV;
	if (v_flip_x > 0.5) {
		cell_uv.x = 1.0 - cell_uv.x;
	}
	vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 * 0.125));
	vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 * 0.125));

	vec2 uv_a = cell_uv;
	vec2 uv_b = cell_uv;
	if (mobile_mode < 0.5 && flow_strength > 0.0005) {
		vec2 f_vec = (texture(plume_flow_tex, (tile0 + clamp(cell_uv, vec2(0.02), vec2(0.98))) * 0.125).rg * 2.0 - vec2(1.0)) * flow_strength;
		uv_a = cell_uv - f_vec * blend_t;
		uv_b = cell_uv + f_vec * (1.0 - blend_t);
	}
	uv_a = clamp(uv_a, vec2(0.016, 0.026), vec2(0.984, 0.984));
	uv_b = clamp(uv_b, vec2(0.016, 0.026), vec2(0.984, 0.984));

	vec4 a_mix = mix(texture(plume_a_tex, (tile0 + uv_a) * 0.125), texture(plume_a_tex, (tile1 + uv_b) * 0.125), blend_t);
	if (a_mix.a < 0.014) {
		discard;
	}
	vec4 b_mix = mix(texture(plume_b_tex, (tile0 + uv_a) * 0.125), texture(plume_b_tex, (tile1 + uv_b) * 0.125), blend_t);

	// Soft scene-depth fade removes hard edges where plume touches ground, sea, or wreckage
	float frag_depth = -VERTEX.z;
	float depth_fade = 1.0;
	if (mobile_mode < 0.5 && soft_fade_dist > 0.1) {
		float raw_d = texture(depth_tex, SCREEN_UV).r;
		if (raw_d > 0.000005) {
			vec4 ndc = vec4(SCREEN_UV * 2.0 - vec2(1.0), raw_d, 1.0);
			vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
			if (abs(view_pos.w) > 0.00001) {
				float scene_depth = -(view_pos.z / view_pos.w);
				depth_fade = smoothstep(0.0, soft_fade_dist, scene_depth - frag_depth);
			}
		}
	}

	float cam_fade = smoothstep(10.0, 44.0, frag_depth);
	// Dense near base, gradually thinning & dispersing near top of column (Plan I4)
	float top_thin = 1.0 - smoothstep(0.56, 1.0, v_t) * 0.62;
	float base_anchor = 0.78 + 0.22 * smoothstep(0.0, 0.08, v_t);
	float alpha_final = clamp(a_mix.a * v_alpha_w * top_thin * base_anchor * depth_fade * cam_fade, 0.0, 0.88);
	if (alpha_final < 0.010) {
		discard;
	}

	// True 6-direction sun & sky lighting
	vec3 sdir = normalize(sun_dir_world);
	float sx_l = dot(sdir, v_right_w) * ((v_flip_x > 0.5) ? -1.0 : 1.0);
	float sy_l = dot(sdir, v_up_w);
	float sz_l = dot(sdir, v_fwd_w);
	vec3 wp = max(vec3(sx_l, sy_l, sz_l), vec3(0.0));
	vec3 wn = max(vec3(-sx_l, -sy_l, -sz_l), vec3(0.0));
	float l_sun = (wp.x * wp.x * a_mix.r + wn.x * wn.x * b_mix.r)
		+ (wp.y * wp.y * a_mix.g + wn.y * wn.y * b_mix.g)
		+ (wp.z * wp.z * b_mix.b + wn.z * wn.z * a_mix.b);
	float l_sky = a_mix.g * 0.64 + (a_mix.r + b_mix.r + b_mix.b + a_mix.b) * 0.09;
	float l_rim = pow(max(0.0, -sz_l), 2.5) * a_mix.b * 0.42;

	// Higher smoke catches slightly more sky light; lower smoke stays dense charcoal (never pink/pale pillar!)
	vec3 dark_neutral = mix(vec3(dot(dark_col, vec3(0.2126, 0.7152, 0.0722))), dark_col, 0.55);
	vec3 base_albedo = mix(dark_neutral * 0.86, dark_neutral * 1.38 + vec3(0.032, 0.034, 0.038), v_t * 0.62);
	vec3 col = base_albedo * (sun_col * (l_sun * 1.12 + l_rim) + ambient_col * (0.36 + 0.82 * l_sky));

	// Tightly anchored ground fire / wreck ember illuminating dense lower undersides ONLY (zero soft orange sphere halo!)
	float ember_h = 1.0 - smoothstep(0.0, 0.22, v_t);
	float dense_mask = smoothstep(0.20, 0.68, a_mix.a);
	float under_glow = b_mix.g * ember_h * dense_mask * 1.45;
	float core_heat = b_mix.a * (1.0 - smoothstep(0.0, 0.16, v_t)) * dense_mask * 1.35;
	col += ember_col * (under_glow + core_heat);

	ALBEDO = col;
	ALPHA = alpha_final;
}
"""

static var _vol_billow_plume_shader: Shader = null
static var _vol_billow_plume_6dir_shader: Shader = null
static var _sim_plume_a_tex: Texture2D = null
static var _sim_plume_b_tex: Texture2D = null
static var _sim_plume_flow_tex: Texture2D = null
static var _aaa_terrain_shader: Shader = null
static var _distant_atmo_ship_shader: Shader = null
static var _panavision_shader: Shader = null
static var _kodak_lut: ImageTexture3D = null
static var _film_luts: Dictionary = {}
static var _cloud_vol_shader: Shader = null
static var _cloud_shape_3d: ImageTexture3D = null
static var _cloud_detail_3d: ImageTexture3D = null
static var _cloud_weather_2d: Texture2D = null
static var _static_tex_cache: Dictionary = {}
static var _current_theater_id: String = ""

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
var _dot_tex: ImageTexture = null
var _rain_mat: ShaderMaterial = null
var _rain_cam_pos: Vector3 = Vector3.ZERO
var _rain_cam_vel: Vector3 = Vector3.ZERO
var _sand_streak_tex: ImageTexture = null
var _sand_streak_mesh: ArrayMesh = null
var _tex_cache: Dictionary = {}
var _profiles: Dictionary = {}
var _active_world_env: WeakRef = null
var _active_theater: String = ""
var _storm_pulse_t: float = 0.0
var _ext_storm_flash_hold: float = 0.0
var _active_cloud_fields: Array[Dictionary] = []
var _active_cloud_mats: Array[ShaderMaterial] = []
var _all_volumetric_boxes: Array[Dictionary] = []
const _SkyRecipes := preload("res://scripts/vfx/sky_recipes.gd")
const _BF2Compositor := preload("res://scripts/vfx/bf2_compositor_fx.gd")
var _sky_volumes_theater: String = ""    # the map whose weather sky_volumes.gd draws, see set_sky_volumes()
var _sky_volumes: WeakRef = null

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

# Soft round dot for snow, spores and embers. A quad without a texture is drawn as a hard square.
func _get_dot_tex() -> ImageTexture:
	if _dot_tex != null:
		return _dot_tex
	var sz := 32
	var img := Image.create(sz, sz, false, Image.FORMAT_RGBA8)
	for y in range(sz):
		for x in range(sz):
			var r: float = Vector2(float(x) + 0.5 - 16.0, float(y) + 0.5 - 16.0).length() / 16.0
			img.set_pixel(x, y, Color(1.0, 1.0, 1.0, 1.0 - smoothstep(0.20, 1.0, r)))
	img.generate_mipmaps()
	_dot_tex = ImageTexture.create_from_image(img)
	return _dot_tex

func _get_sand_streak_tex() -> ImageTexture:
	if _sand_streak_tex != null:
		return _sand_streak_tex
	var w: int = 32
	var h: int = 128
	var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
	for y in range(h):
		var fy: float = (float(y) / float(h - 1)) * 2.0 - 1.0
		var along: float = exp(-fy * fy * 3.8) * (1.0 - smoothstep(0.72, 1.0, absf(fy)))
		for x in range(w):
			var fx: float = (float(x) / float(w - 1)) * 2.0 - 1.0
			var across: float = exp(-fx * fx * 5.2) * (1.0 - smoothstep(0.68, 1.0, absf(fx)))
			var grain: float = 0.72 + 0.28 * _fbm(fx * 2.5 + 1.3, fy * 6.0 - 2.7)
			var a: float = clampf(along * across * grain, 0.0, 1.0)
			var lum: float = clampf(0.74 + 0.26 * (1.0 - absf(fx)) * (1.0 - absf(fy) * 0.4), 0.0, 1.0)
			img.set_pixel(x, y, Color(lum, lum * 0.94, lum * 0.84, a))
	img.generate_mipmaps()
	_sand_streak_tex = ImageTexture.create_from_image(img)
	return _sand_streak_tex

func _get_sand_streak_mesh() -> ArrayMesh:
	if _sand_streak_mesh != null:
		return _sand_streak_mesh
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw: float = 0.24
	var hh: float = 1.48
	# Two perpendicular quads along local +Y (particle velocity axis when align_y=true) so streaks stay 3D from every angle
	for plane_i in range(2):
		var ax: Vector3 = Vector3(hw, 0.0, 0.0) if plane_i == 0 else Vector3(0.0, 0.0, hw)
		var ay: Vector3 = Vector3(0.0, hh, 0.0)
		var nrm: Vector3 = Vector3(0.0, 0.0, 1.0) if plane_i == 0 else Vector3(1.0, 0.0, 0.0)
		var v0 := -ax - ay
		var v1 := ax - ay
		var v2 := ax + ay
		var v3 := -ax + ay
		st.set_normal(nrm)
		st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(v1)
		st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(v3)
	_sand_streak_mesh = st.commit()
	return _sand_streak_mesh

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
	var vp: Viewport = get_viewport()
	if is_mobile_gfx():
		apply_mobile_graphics(null, null, vp)
	else:
		apply_pc_graphics(null, null, vp)

func _process(delta: float) -> void:
	_update_room_fog(delta)
	_update_rain(delta)
	if _ext_storm_flash_hold > 0.0:
		_ext_storm_flash_hold = maxf(0.0, _ext_storm_flash_hold - delta)
		return
	if _active_theater != "exegol" or _active_world_env == null:
		return
	var we_obj: Object = _active_world_env.get_ref()
	if not (we_obj is WorldEnvironment):
		return
	var we: WorldEnvironment = we_obj as WorldEnvironment
	if not is_instance_valid(we):
		return
	_storm_pulse_t += delta
	var cyc: float = fmod(_storm_pulse_t, 3.1)
	var pulse: float = 0.0
	if cyc < 0.14:
		pulse = sin((cyc / 0.14) * PI) * 1.15
	elif cyc > 0.24 and cyc < 0.44:
		pulse = sin(((cyc - 0.24) / 0.20) * PI) * 1.45
	var idx: int = int(floorf(_storm_pulse_t / 3.1))
	var az: float = fmod(float(idx) * 2.39996, TAU)
	var fdir := Vector3(sin(az) * 0.72, 0.36 + 0.18 * sin(float(idx) * 1.7), -absf(cos(az)) * 0.78 - 0.18).normalized()
	_write_storm_flash_params(we, fdir, pulse, Color(0.42, 0.68, 1.0))

func _write_storm_flash_params(world_env: WorldEnvironment, dir: Vector3, strength: float, col: Color) -> void:
	if world_env == null or world_env.environment == null or world_env.environment.sky == null:
		return
	var sm: ShaderMaterial = world_env.environment.sky.sky_material as ShaderMaterial
	if sm == null:
		return
	var d_norm: Vector3 = dir.normalized() if dir.length_squared() > 0.0001 else Vector3(0.25, 0.32, -0.91).normalized()
	sm.set_shader_parameter("storm_flash_dir", d_norm)
	sm.set_shader_parameter("storm_flash_strength", clampf(strength, 0.0, 3.0))
	sm.set_shader_parameter("storm_flash_col", Color(col.r, col.g, col.b))
	# Propagate 3D volumetric sheet-lightning into active storm cloud volumes (Proposal C)
	var lt_pos := Vector3(d_norm.x * 1150.0, clampf(d_norm.y * 920.0 + 160.0, 120.0, 820.0), d_norm.z * 1150.0 - 460.0)
	pulse_active_cloud_lightning(lt_pos, clampf(strength, 0.0, 2.5), col)

# The ray-marched weather of a planet map (scripts/vfx/sky_volumes.gd, desktop). The battle scene names the map before
# apply_theater, because sky and haze take their colours from it, and hands over the node later. While it runs, the
# painted clouds of the sky, the cloud boxes and the cloud sea stay away, and lightning lights the new clouds.
func set_sky_volumes(theater: String, node: Node3D = null) -> void:
	var changed: bool = theater.is_empty() != _sky_volumes_theater.is_empty()
	_sky_volumes_theater = theater
	_sky_volumes = weakref(node) if node != null else null
	if changed and is_inside_tree():
		get_tree().set_group(&"painted_clouds", "visible", theater.is_empty())

func has_sky_volumes(theater: String) -> bool:
	return not theater.is_empty() and theater == _sky_volumes_theater

func get_sky_volumes() -> Node3D:
	return _sky_volumes.get_ref() as Node3D if _sky_volumes != null else null

# For directors: 0 = clear and dry, 1 = closed and pouring. The older clouds cannot do it.
func set_sky_weather(cover: float, rain: float) -> void:
	var sky_vol: Node3D = get_sky_volumes()
	if sky_vol != null:
		sky_vol.call("set_weather", cover, rain)

# For everything that only stands in for real clouds
func add_painted_clouds(node: Node3D) -> void:
	node.add_to_group(&"painted_clouds")
	if not _sky_volumes_theater.is_empty():
		node.visible = false

func pulse_active_cloud_lightning(world_pos: Vector3, intensity: float, col: Color = Color(0.58, 0.78, 1.0)) -> void:
	var inten: float = clampf(intensity, 0.0, 2.5)
	var sky_vol: Node3D = get_sky_volumes()
	if sky_vol != null:
		sky_vol.call("flash", world_pos, inten, col)
	for cm in _active_cloud_mats:
		if cm != null and is_instance_valid(cm):
			cm.set_shader_parameter("lightning_pos", world_pos)
			cm.set_shader_parameter("lightning_intensity", inten)
			cm.set_shader_parameter("lightning_col", Color(col.r, col.g, col.b))

func clear_active_cloud_fields() -> void:
	_active_cloud_fields.clear()
	_active_cloud_mats.clear()
	_all_volumetric_boxes.clear()

func get_active_cloud_tint() -> Color:
	var sky_vol: Node3D = get_sky_volumes()
	if sky_vol != null:
		return sky_vol.call("get_cloud_tint") as Color
	if _active_cloud_fields.is_empty():
		return Color(0.86, 0.90, 0.96)
	return _active_cloud_fields[0].get("mid_col", Color(0.86, 0.90, 0.96)) as Color

func get_active_cloud_sun_col() -> Color:
	var sky_vol: Node3D = get_sky_volumes()
	if sky_vol != null:
		return sky_vol.call("get_sun_tint") as Color
	if _active_cloud_fields.is_empty():
		return Color(1.0, 0.94, 0.80)
	return _active_cloud_fields[0].get("sun_tint", Color(1.0, 0.94, 0.80)) as Color

static func _eval_arch_cpu(p: Vector3, center: Vector3, yaw_rad: float, bore_r: float, wall_thick: float, depth_half: float) -> float:
	var q: Vector3 = p - center
	var cy: float = cos(yaw_rad)
	var sy: float = sin(yaw_rad)
	var rx: float = q.x * cy - q.z * sy
	var rz: float = q.x * sy + q.z * cy
	var along: float = absf(rz) / maxf(depth_half, 1.0)
	if along > 1.35:
		return 0.0
	var rad_xy: float = Vector2(rx, maxf(q.y + bore_r * 0.12, -bore_r * 0.45)).length()
	var mid_r: float = bore_r + wall_thick * 0.52
	var shell_d: float = absf(rad_xy - mid_r) / maxf(wall_thick * 0.56, 1.0)
	var bore_clear: float = _smoothstep_scalar(bore_r * 0.72, bore_r * 1.06, rad_xy)
	var crown_bias: float = _smoothstep_scalar(-bore_r * 0.65, bore_r * 0.25, q.y)
	var shell: float = (1.0 - _smoothstep_scalar(0.32, 1.08, shell_d)) * (1.0 - _smoothstep_scalar(0.42, 1.28, along)) * bore_clear * (0.45 + 0.55 * crown_bias)
	return clampf(shell, 0.0, 1.0)

func sample_active_cloud_density(world_pos: Vector3) -> float:
	if _active_cloud_fields.is_empty():
		return 0.0
	var best_d: float = 0.0
	var t_sec: float = float(Time.get_ticks_msec()) * 0.001
	for f_any in _active_cloud_fields:
		var f: Dictionary = f_any as Dictionary
		var fnode: Node3D = f.get("node") as Node3D
		if fnode != null and (not is_instance_valid(fnode) or not fnode.is_visible_in_tree()):
			continue
		var bmin: Vector3 = f.get("box_min", Vector3.ZERO) as Vector3
		var bmax: Vector3 = f.get("box_max", Vector3.ZERO) as Vector3
		if world_pos.x < bmin.x or world_pos.x > bmax.x or world_pos.y < bmin.y or world_pos.y > bmax.y or world_pos.z < bmin.z or world_pos.z > bmax.z:
			continue
		var box_sz: Vector3 = (bmax - bmin).max(Vector3.ONE)
		var h_raw: float = clampf((world_pos.y - bmin.y) / box_sz.y, 0.0, 1.0)
		var wind_s: float = float(f.get("wind_speed", 9.0))
		var seed_off: Vector2 = f.get("seed_offset", Vector2.ZERO) as Vector2
		var n_w: float = _fbm((world_pos.x + seed_off.x + t_sec * wind_s) * 0.0014, (world_pos.z + seed_off.y + t_sec * wind_s * 0.42) * 0.0014)
		var d: float = 0.0

		var tc_str: float = float(f.get("tower_canyon_strength", 0.0))
		var base_y: float = float(f.get("base_deck_y", -155.0))
		var base_str: float = float(f.get("base_deck_strength", 0.0))
		if tc_str > 0.01:
			var h_t: float = clampf((world_pos.y - (base_y - 40.0)) / maxf(260.0, bmax.y - (base_y - 40.0)), 0.0, 1.0)
			var canyon_cx: float = sin(world_pos.z * 0.00145 + 0.55) * 195.0 + cos(world_pos.z * 0.00072) * 85.0
			var d_canyon: float = absf(world_pos.x - canyon_cx)
			var anvil_flare: float = _smoothstep_scalar(0.62, 0.86, h_t) * (1.0 - _smoothstep_scalar(0.88, 1.0, h_t))
			var eff_w: float = float(f.get("canyon_half_w", 460.0)) * (1.0 - anvil_flare * 0.36)
			var wall_m: float = _smoothstep_scalar(eff_w * 0.70, eff_w * 1.48, d_canyon)
			var col_v: float = _smoothstep_scalar(0.0, 0.14, h_t) * (1.0 - _smoothstep_scalar(0.76, 0.99, h_t))
			d = maxf(d, wall_m * col_v * (0.55 + 0.55 * n_w) * tc_str)

		var lay_str: float = float(f.get("layered_sky_strength", 0.0))
		if lay_str > 0.01:
			var l1_env: float = _smoothstep_scalar(0.03, 0.10, h_raw) * (1.0 - _smoothstep_scalar(0.15, 0.27, h_raw))
			var l2_h: float = clampf((h_raw - 0.28) / 0.40, 0.0, 1.0)
			var l2_env: float = _smoothstep_scalar(0.0, 0.18, l2_h) * (1.0 - _smoothstep_scalar(0.48, 0.96, l2_h))
			var well_m: float = _smoothstep_scalar(0.38, 0.72, n_w)
			var l3_h: float = clampf((h_raw - 0.76) / 0.22, 0.0, 1.0)
			var l3_env: float = _smoothstep_scalar(0.0, 0.28, l3_h) * (1.0 - _smoothstep_scalar(0.55, 1.0, l3_h))
			d = maxf(d, maxf(l1_env * 0.42 * n_w, maxf(l2_env * well_m * 0.95, l3_env * 0.40 * n_w)) * lay_str)

		var vor_str: float = float(f.get("vortex_eye_strength", 0.0))
		if vor_str > 0.01:
			var vc: Vector3 = f.get("vortex_center", Vector3(0.0, 260.0, -640.0)) as Vector3
			var eye_r: float = Vector2(world_pos.x - vc.x, world_pos.z - vc.z).length()
			var funnel_r: float = float(f.get("vortex_eye_radius", 680.0)) * lerpf(1.08, 0.78, _smoothstep_scalar(0.35, 0.95, h_raw))
			var wall_in: float = _smoothstep_scalar(funnel_r * 0.72, funnel_r * 1.35, eye_r)
			var v_env: float = _smoothstep_scalar(0.04, 0.18, h_raw) * (1.0 - _smoothstep_scalar(0.84, 0.99, h_raw))
			d = maxf(d, wall_in * v_env * (0.60 + 0.45 * n_w) * vor_str)

		if base_str > 0.01:
			var sea_top: float = base_y + (n_w - 0.5) * 95.0
			var sea_h: float = 1.0 - _smoothstep_scalar(sea_top - 64.0, sea_top + 64.0, world_pos.y)
			d = maxf(d, sea_h * base_str)

		var arch_str: float = float(f.get("tunnel_arch_strength", 0.0))
		if arch_str > 0.01:
			var aa: Vector3 = f.get("arch_a_pos", Vector3(-260.0, 170.0, -280.0)) as Vector3
			var ab: Vector3 = f.get("arch_b_pos", Vector3(320.0, 225.0, -780.0)) as Vector3
			var a1: float = _eval_arch_cpu(world_pos, aa, 0.34, 138.0, 128.0, 175.0)
			var a2: float = _eval_arch_cpu(world_pos, ab, -0.46, 152.0, 138.0, 195.0)
			# Also add gentle rushing humidity right inside the hollow arch bore for exhilarating fly-through feel!
			var bore1: float = clampf(1.0 - world_pos.distance_to(aa) / 175.0, 0.0, 1.0) * 0.36
			var bore2: float = clampf(1.0 - world_pos.distance_to(ab) / 195.0, 0.0, 1.0) * 0.36
			d = maxf(d, maxf(maxf(a1, a2), maxf(bore1, bore2)) * arch_str)

		if d > best_d:
			best_d = d
	return clampf(best_d, 0.0, 1.0)

func set_storm_flash(world_env: WorldEnvironment, dir: Vector3, strength: float, col: Color = Color(0.42, 0.68, 1.0)) -> void:
	_ext_storm_flash_hold = 0.65 if strength > 0.01 else 0.15
	_write_storm_flash_params(world_env, dir, strength, col)

static func _smoothstep_scalar(e0: float, e1: float, x: float) -> float:
	var t: float = clampf((x - e0) / maxf(0.0001, e1 - e0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)

static func get_lut_id_for_theater(theater: String) -> String:
	var tid: String = theater.strip_edges().to_lower()
	match tid:
		"hoth", "starkiller_base", "narkina_5":
			return "arctic_bleach"
		"tatooine", "jakku", "kessel":
			return "desert_bleach"
		"geonosis", "geonosis_rings":
			return "geonosis_dust"
		"bespin_sunset":
			return "bespin_sunset"
		"mandalore", "mustafar", "sullust", "dathomir":
			return "ember_noir"
		"kamino", "exegol", "umbara", "sinta_glacier", "eadu":
			return "storm_noir"
		"scarif", "mon_cala", "mon_calamari", "bespin_day", "corellia":
			return "rogue_one_teal"
		_:
			return "kodak_2383"

static func get_cinema_lut(lut_id: String = "kodak_2383") -> ImageTexture3D:
	var key: String = lut_id if not lut_id.is_empty() else "kodak_2383"
	if _film_luts.has(key):
		return _film_luts[key] as ImageTexture3D
	# Per-world Star Wars 35mm / ARRI DI Color Grading 3D LUT specs (zero runtime GPU overhead!)
	var toe_p: float = 1.06
	var sc_mix: float = 0.16
	var bleach_mix: float = 0.0
	var shd_r: float = 0.95
	var shd_g: float = 0.985
	var shd_b: float = 1.045
	var hi_r: float = 1.025
	var hi_g: float = 1.005
	var hi_b: float = 0.965
	var lift: float = 0.0
	match key:
		"arctic_bleach":
			toe_p = 1.07; sc_mix = 0.20; bleach_mix = 0.14
			shd_r = 0.90; shd_g = 0.97; shd_b = 1.08
			hi_r = 1.01; hi_g = 1.01; hi_b = 1.02
		"desert_bleach":
			toe_p = 1.02; sc_mix = 0.14; bleach_mix = 0.10; lift = 0.012
			shd_r = 0.98; shd_g = 0.95; shd_b = 0.92
			hi_r = 1.045; hi_g = 1.01; hi_b = 0.935
		"geonosis_dust":
			toe_p = 1.06; sc_mix = 0.18; bleach_mix = 0.06; lift = 0.004
			shd_r = 1.03; shd_g = 0.92; shd_b = 0.88
			hi_r = 1.05; hi_g = 0.99; hi_b = 0.91
		"bespin_sunset":
			toe_p = 1.10; sc_mix = 0.24; bleach_mix = 0.04
			shd_r = 0.96; shd_g = 0.86; shd_b = 1.05
			hi_r = 1.07; hi_g = 0.96; hi_b = 0.86
		"ember_noir":
			toe_p = 1.11; sc_mix = 0.24; bleach_mix = 0.16
			shd_r = 0.92; shd_g = 0.94; shd_b = 1.02
			hi_r = 1.08; hi_g = 0.96; hi_b = 0.85
		"storm_noir":
			toe_p = 1.10; sc_mix = 0.22; bleach_mix = 0.18
			shd_r = 0.88; shd_g = 0.96; shd_b = 1.08
			hi_r = 0.97; hi_g = 1.01; hi_b = 1.06
		"rogue_one_teal":
			toe_p = 1.06; sc_mix = 0.18; bleach_mix = 0.08
			shd_r = 0.91; shd_g = 0.99; shd_b = 1.05
			hi_r = 1.04; hi_g = 1.00; hi_b = 0.94
	var sz: int = 32
	var inv: float = 1.0 / float(sz - 1)
	var slices: Array[Image] = []
	slices.resize(sz)
	for iz in range(sz):
		var b_in: float = float(iz) * inv
		var b_toe: float = pow(b_in, toe_p)
		var b_sc: float = b_in * b_in * (3.0 - 2.0 * b_in)
		var b_base: float = clampf(lerpf(b_toe, b_sc, sc_mix) * (1.0 - lift) + lift, 0.0, 1.0)
		var buf := PackedByteArray()
		buf.resize(sz * sz * 3)
		var ptr: int = 0
		for iy in range(sz):
			var g_in: float = float(iy) * inv
			var g_toe: float = pow(g_in, toe_p)
			var g_sc: float = g_in * g_in * (3.0 - 2.0 * g_in)
			var g_base: float = clampf(lerpf(g_toe, g_sc, sc_mix) * (1.0 - lift) + lift, 0.0, 1.0)
			for ix in range(sz):
				var r_in: float = float(ix) * inv
				var r_toe: float = pow(r_in, toe_p)
				var r_sc: float = r_in * r_in * (3.0 - 2.0 * r_in)
				var r_base: float = clampf(lerpf(r_toe, r_sc, sc_mix) * (1.0 - lift) + lift, 0.0, 1.0)
				var luma: float = clampf(r_base * 0.2126 + g_base * 0.7152 + b_base * 0.0722, 0.0, 1.0)
				var r_bl: float = lerpf(r_base, luma, bleach_mix)
				var g_bl: float = lerpf(g_base, luma, bleach_mix)
				var b_bl: float = lerpf(b_base, luma, bleach_mix)
				var sp_t: float = _smoothstep_scalar(0.06, 0.78, luma)
				var r_out: float = clampf(r_bl * lerpf(shd_r, hi_r, sp_t), 0.0, 1.0)
				var g_out: float = clampf(g_bl * lerpf(shd_g, hi_g, sp_t), 0.0, 1.0)
				var b_out: float = clampf(b_bl * lerpf(shd_b, hi_b, sp_t), 0.0, 1.0)
				buf[ptr] = int(roundf(r_out * 255.0))
				buf[ptr + 1] = int(roundf(g_out * 255.0))
				buf[ptr + 2] = int(roundf(b_out * 255.0))
				ptr += 3
		slices[iz] = Image.create_from_data(sz, sz, false, Image.FORMAT_RGB8, buf)
	var tex3d := ImageTexture3D.new()
	var err: Error = tex3d.create(Image.FORMAT_RGB8, sz, sz, sz, false, slices)
	if err == OK:
		_film_luts[key] = tex3d
		if key == "kodak_2383":
			_kodak_lut = tex3d
		return tex3d
	return null

static func _get_kodak_2383_lut() -> ImageTexture3D:
	return get_cinema_lut("kodak_2383")

static func _unpack_atlas_to_tex3d(res_path: String, slice_sz: int, cols: int, rows: int) -> ImageTexture3D:
	if not ResourceLoader.exists(res_path):
		return null
	var res := ResourceLoader.load(res_path)
	var src_img: Image = null
	if res is Texture2D:
		src_img = (res as Texture2D).get_image()
	elif res is Image:
		src_img = res as Image
	if src_img == null:
		return null
	var img: Image = src_img.duplicate() as Image
	if img.is_compressed():
		img.decompress()
	if img.get_format() != Image.FORMAT_RGBA8:
		img.convert(Image.FORMAT_RGBA8)
	if img.get_width() < slice_sz * cols or img.get_height() < slice_sz * rows:
		return null
	var slices: Array[Image] = []
	var depth: int = cols * rows
	slices.resize(depth)
	for z in range(depth):
		var gx: int = z % cols
		var gy: int = z / cols
		slices[z] = img.get_region(Rect2i(gx * slice_sz, gy * slice_sz, slice_sz, slice_sz))
	var tex3d := ImageTexture3D.new()
	var err: Error = tex3d.create(Image.FORMAT_RGBA8, slice_sz, slice_sz, depth, false, slices)
	if err != OK:
		return null
	return tex3d

func _get_cloud_volume_textures() -> Dictionary:
	if _cloud_vol_shader == null:
		if ResourceLoader.exists("res://assets/shaders/volumetric_clouds_3d.gdshader"):
			_cloud_vol_shader = ResourceLoader.load("res://assets/shaders/volumetric_clouds_3d.gdshader") as Shader
		if _cloud_vol_shader == null:
			_cloud_vol_shader = Shader.new()
		_cloud_vol_shader.code = VOLUMETRIC_CLOUD_SHADER
	if _cloud_shape_3d == null:
		_cloud_shape_3d = _unpack_atlas_to_tex3d("res://assets/vfx/cloud_shape_64.png", 64, 8, 8)
	if _cloud_detail_3d == null:
		_cloud_detail_3d = _unpack_atlas_to_tex3d("res://assets/vfx/cloud_detail_32.png", 32, 8, 4)
	if _cloud_weather_2d == null:
		_cloud_weather_2d = _load_tex("res://assets/vfx/cloud_weather_256.png")
	return {
		"shader": _cloud_vol_shader,
		"shape_3d": _cloud_shape_3d,
		"detail_3d": _cloud_detail_3d,
		"weather_tex": _cloud_weather_2d,
	}

func set_surface_cloud_fade(fade: float) -> void:
	var fk: float = clampf(fade, 0.0, 1.0)
	for i in range(_active_cloud_fields.size()):
		var f: Dictionary = _active_cloud_fields[i]
		var mat: ShaderMaterial = f.get("mat") as ShaderMaterial
		if mat != null and is_instance_valid(mat):
			mat.set_shader_parameter("opacity", float(f.get("base_opacity", 1.0)) * fk)

func _create_volumetric_cloud_box(node_name: String, box_center: Vector3, box_size: Vector3, params: Dictionary, register_active: bool = true) -> MeshInstance3D:
	var assets: Dictionary = _get_cloud_volume_textures()
	var sh: Shader = assets.get("shader") as Shader
	var mi := MeshInstance3D.new()
	mi.name = node_name
	var bm := BoxMesh.new()
	bm.size = box_size
	mi.mesh = bm
	mi.position = box_center
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.extra_cull_margin = 16384.0
	var mat := ShaderMaterial.new()
	if sh != null:
		mat.shader = sh
	mat.render_priority = -2
	var shape_t: ImageTexture3D = assets.get("shape_3d") as ImageTexture3D
	var detail_t: ImageTexture3D = assets.get("detail_3d") as ImageTexture3D
	var weather_t: Texture2D = assets.get("weather_tex") as Texture2D
	if shape_t != null:
		mat.set_shader_parameter("shape_3d", shape_t)
	if detail_t != null:
		mat.set_shader_parameter("detail_3d", detail_t)
	if weather_t != null:
		mat.set_shader_parameter("weather_tex", weather_t)
	var bmin := box_center - box_size * 0.5
	var bmax := box_center + box_size * 0.5
	mat.set_shader_parameter("box_min", bmin)
	mat.set_shader_parameter("box_max", bmax)
	var is_mob: bool = is_mobile_gfx()
	var mspec_v: Dictionary = get_mobile_gfx_spec() if is_mob else {}
	var is_vr_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var def_march: int = int(mspec_v.get("cloud_steps", 8)) if is_mob else (14 if is_vr_compact else 18)
	var def_sun: int = 1
	var eff_steps: int = mini(def_march, int(params.get("max_steps", params.get("march_steps", def_march)))) if is_mob else int(params.get("max_steps", params.get("march_steps", def_march)))
	mat.set_shader_parameter("max_steps", eff_steps)
	mat.set_shader_parameter("march_steps", eff_steps)
	mat.set_shader_parameter("sun_steps", int(params.get("sun_steps", def_sun)))
	var max_dist_cap: float = 2200.0 if is_mob else 4400.0
	for k in params.keys():
		var ks := str(k)
		if ks == "march_steps" or ks == "max_steps" or ks == "sun_steps":
			continue
		if ks == "max_ray_dist":
			mat.set_shader_parameter(ks, minf(float(params[k]), max_dist_cap))
			continue
		if is_mob and ks == "godray_strength" and str(mspec_v.get("volumetrics", "off")) != "full":
			mat.set_shader_parameter(ks, 0.0)
			continue
		mat.set_shader_parameter(ks, params[k])
	mi.material_override = mat
	var vol_mode: String = str(mspec_v.get("volumetrics", "full")) if is_mob else "full"
	var box_index: int = _all_volumetric_boxes.size()
	if is_mob:
		if vol_mode == "off":
			mi.visible = false
		elif vol_mode == "lite" and box_index > 0:
			# On mobile Balanced, run at most 1 volumetric volume per theater (never double-raymarch!)
			mi.visible = false
	_all_volumetric_boxes.append({
		"node": weakref(mi),
		"mat": mat,
		"base_steps": int(params.get("max_steps", params.get("march_steps", 12))),
		"base_godray": float(params.get("godray_strength", 0.0)),
		"idx": box_index,
	})
	add_painted_clouds(mi)
	if register_active:
		_active_cloud_mats.append(mat)
		_active_cloud_fields.append({
			"node": mi,
			"mat": mat,
			"base_opacity": float(params.get("opacity", 1.0)),
			"box_min": bmin,
			"box_max": bmax,
			"top_col": params.get("top_col", Color(1.0, 0.94, 0.84)),
			"mid_col": params.get("mid_col", Color(0.84, 0.86, 0.90)),
			"sun_tint": params.get("sun_tint", Color(1.0, 0.92, 0.74)),
			"base_deck_y": float(params.get("base_deck_y", -155.0)),
			"base_deck_strength": float(params.get("base_deck_strength", 0.0)),
			"tower_canyon_strength": float(params.get("tower_canyon_strength", 0.0)),
			"canyon_half_w": float(params.get("canyon_half_w", 460.0)),
			"layered_sky_strength": float(params.get("layered_sky_strength", 0.0)),
			"vortex_eye_strength": float(params.get("vortex_eye_strength", 0.0)),
			"vortex_center": params.get("vortex_center", Vector3(0.0, 260.0, -640.0)),
			"vortex_eye_radius": float(params.get("vortex_eye_radius", 680.0)),
			"tunnel_arch_strength": float(params.get("tunnel_arch_strength", 0.0)),
			"arch_a_pos": params.get("arch_a_pos", Vector3(-260.0, 170.0, -280.0)),
			"arch_b_pos": params.get("arch_b_pos", Vector3(320.0, 225.0, -780.0)),
			"wind_speed": float(params.get("wind_speed", 9.0)),
			"seed_offset": params.get("seed_offset", Vector2.ZERO),
		})
	return mi

func ensure_panavision_vignette(parent: Node) -> CanvasLayer:
	if parent == null or not is_instance_valid(parent):
		return null
	var existing: Node = parent.get_node_or_null("PanavisionVignetteLayer")
	if existing is CanvasLayer:
		var cl_ex: CanvasLayer = existing as CanvasLayer
		var has_filmic_ex: bool = parent.find_child("FilmicLensOverlay", true, false) != null
		cl_ex.visible = (not VRManager.vr_active) and (not has_filmic_ex)
		var cr_ex: ColorRect = cl_ex.get_node_or_null("PanavisionVignetteRect") as ColorRect
		if cr_ex != null and cr_ex.material is ShaderMaterial:
			(cr_ex.material as ShaderMaterial).set_shader_parameter("mobile_mode", 1.0 if is_mobile_gfx() else 0.0)
		return cl_ex
	if _panavision_shader == null:
		_panavision_shader = Shader.new()
		_panavision_shader.code = PANAVISION_VIGNETTE_SHADER
	var cl := CanvasLayer.new()
	cl.name = "PanavisionVignetteLayer"
	cl.layer = -1
	var has_filmic_new: bool = parent.find_child("FilmicLensOverlay", true, false) != null
	cl.visible = (not VRManager.vr_active) and (not has_filmic_new)
	var rect := ColorRect.new()
	rect.name = "PanavisionVignetteRect"
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var mat := ShaderMaterial.new()
	mat.shader = _panavision_shader
	mat.set_shader_parameter("vig_strength", 0.24)
	mat.set_shader_parameter("max_alpha", 0.18)
	mat.set_shader_parameter("grain_strength", 0.008)
	mat.set_shader_parameter("mobile_mode", 1.0 if is_mobile_gfx() else 0.0)
	rect.material = mat
	cl.add_child(rect)
	parent.add_child(cl)
	return cl

static func _load_terrain_tex_static(p: String) -> Texture2D:
	if _static_tex_cache.has(p):
		return _static_tex_cache[p] as Texture2D
	if ResourceLoader.exists(p):
		var res: Resource = ResourceLoader.load(p)
		if res is Texture2D:
			_static_tex_cache[p] = res
			return res as Texture2D
	return null

# ---------------------------------------------------------------------------
# Natural daylight on planet maps: one sun, one sky, one haze.
#   - The key light shines from the sun that is visible in the sky.
#   - Shade is filled by the sky panorama plus the light the ground throws back.
#     The invisible helper suns (fill, rim, bounce) stay only where something
#     really glows: lava, burning cities, lightning.
#   - Haze has the colour of the sky right at the horizon, so distant terrain
#     melts into the sky instead of ending in a dark band.
# ---------------------------------------------------------------------------
const THEATER_SKY_TEX: Dictionary = {
	"hoth": "res://assets/skyboxes/sky_hoth.jpg",
	"bespin_sunset": "res://assets/skyboxes/sky_bespin_sunset.jpg",
	"bespin_day": "res://assets/skyboxes/sky_bespin_day.jpg",
	"scarif": "res://assets/skyboxes/sky_scarif.jpg",
	"chandrila": "res://assets/skyboxes/sky_scarif.jpg",
	"corellia": "res://assets/skyboxes/sky_scarif.jpg",
	"thyferra": "res://assets/skyboxes/sky_scarif.jpg",
	"mon_cala": "res://assets/skyboxes/sky_scarif.jpg",
	"mon_calamari": "res://assets/skyboxes/sky_scarif.jpg",
	"geonosis": "res://assets/skyboxes/sky_geonosis.jpg",
	"tatooine": "res://assets/skyboxes/sky_tatooine.jpg",
	"kessel": "res://assets/skyboxes/sky_geonosis.jpg",
	"sullust": "res://assets/skyboxes/sky_sullust.jpg",
	"mandalore": "res://assets/skyboxes/sky_mandalore.jpg",
	"jakku": "res://assets/skyboxes/sky_jakku.jpg",
}

# Mean colour (sRGB) of the lowest two degrees above the horizon in each panorama.
const SKY_TEX_HORIZON: Dictionary = {
	"res://assets/skyboxes/sky_hoth.jpg": Color(0.24, 0.43, 0.63),
	"res://assets/skyboxes/sky_bespin_sunset.jpg": Color(0.79, 0.57, 0.42),
	"res://assets/skyboxes/sky_bespin_day.jpg": Color(0.91, 0.79, 0.66),
	"res://assets/skyboxes/sky_scarif.jpg": Color(0.43, 0.75, 0.85),
	"res://assets/skyboxes/sky_geonosis.jpg": Color(0.85, 0.61, 0.38),
	"res://assets/skyboxes/sky_tatooine.jpg": Color(0.66, 0.56, 0.50),
	"res://assets/skyboxes/sky_sullust.jpg": Color(0.34, 0.22, 0.21),
	"res://assets/skyboxes/sky_mandalore.jpg": Color(0.14, 0.09, 0.10),
	"res://assets/skyboxes/sky_jakku.jpg": Color(0.98, 0.88, 0.71),
}

# key: factor on the sun energy (most visible suns stand lower than the old light did)
# haze_km: distance after which haze has replaced 63 percent of the scenery
# fill / rim / bounce: share of the helper lights that stays
# sky: share of the ambient light taken from the sky without its clouds; the rest is amb_col * amb_e (ground bounce)
# top, top_e: under a closed cloud layer the light comes from the whole layer. The engine does not see it, so amb_col
#             stands for what arrives from all sides and top for what comes down from above, in place of the fill light
const NATURAL_LIGHT: Dictionary = {
	"tatooine": {"key": 1.35, "haze_km": 7.0, "sky": 0.80, "amb_col": Color(0.80, 0.62, 0.44), "amb_e": 1.45},
	"jakku": {"key": 1.15, "haze_km": 8.0, "sky": 0.60, "amb_col": Color(0.80, 0.62, 0.44), "amb_e": 1.35},
	"geonosis": {"key": 1.05, "haze_km": 8.0, "sky": 0.85, "amb_col": Color(0.76, 0.50, 0.34), "amb_e": 1.10},
	"kessel": {"key": 1.0, "haze_km": 7.0, "sky": 0.80, "amb_col": Color(0.78, 0.60, 0.42), "amb_e": 1.10},
	"hoth": {"key": 1.15, "haze_km": 8.0, "sky": 0.72, "amb_col": Color(0.88, 0.90, 0.93), "amb_e": 0.80},
	"starkiller_base": {"key": 1.05, "haze_km": 8.0, "sky": 0.80, "amb_col": Color(0.84, 0.88, 0.93), "amb_e": 0.70},
	"scarif": {"key": 1.15, "haze_km": 10.0, "sky": 0.80, "amb_col": Color(0.90, 0.86, 0.72), "amb_e": 1.10},
	"mon_cala": {"key": 1.25, "haze_km": 10.0, "sky": 0.60, "amb_col": Color(0.57, 0.60, 0.62), "amb_e": 1.0},
	"mon_calamari": {"key": 1.25, "haze_km": 10.0, "sky": 0.60, "amb_col": Color(0.57, 0.60, 0.62), "amb_e": 1.0},
	"narkina_5": {"key": 1.20, "haze_km": 10.0, "sky": 0.60, "amb_col": Color(0.53, 0.555, 0.575), "amb_e": 1.0},
	"bespin_day": {"key": 1.10, "haze_km": 45.0, "sky": 0.75, "amb_col": Color(0.94, 0.93, 0.92), "amb_e": 1.0},
	"bespin_sunset": {"key": 1.20, "haze_km": 32.0, "bounce": 0.6, "sky": 0.75, "amb_col": Color(0.80, 0.60, 0.52), "amb_e": 0.8},
	"cato_neimoidia": {"key": 1.15, "haze_km": 16.0, "sky": 0.75, "amb_col": Color(0.86, 0.88, 0.84), "amb_e": 1.0},
	"mandalore": {"key": 1.35, "haze_km": 7.0, "rim": 0.3, "sky": 0.0, "amb_col": Color(1.0, 0.75, 0.60), "amb_e": 0.16, "top": Color(0.96, 0.74, 0.60), "top_e": 0.22},
	"mustafar": {"key": 1.30, "haze_km": 6.0, "fill": 0.9, "bounce": 1.0, "sky": 0.30, "amb_col": Color(1.0, 0.508, 0.237), "amb_e": 0.11},
	"sullust": {"key": 1.10, "haze_km": 6.0, "fill": 0.9, "bounce": 1.0, "sky": 0.30, "amb_col": Color(1.0, 0.508, 0.237), "amb_e": 0.11},
	"kamino": {"key": 1.35, "haze_km": 5.0, "rim": 0.4, "sky": 0.0, "amb_col": Color(0.72, 0.82, 0.90), "amb_e": 0.13, "top": Color(0.74, 0.84, 0.92), "top_e": 0.13},
	"eadu": {"key": 1.35, "haze_km": 5.5, "rim": 0.4, "sky": 0.0, "amb_col": Color(0.68, 0.78, 0.86), "amb_e": 0.12, "top": Color(0.70, 0.80, 0.88), "top_e": 0.12},
	"lothal": {"key": 1.15, "haze_km": 14.0, "sky": 0.78, "amb_col": Color(0.86, 0.78, 0.58), "amb_e": 1.15},
	"umbara": {"key": 1.50, "haze_km": 5.0, "rim": 0.5, "bounce": 0.15, "sky": 0.0, "amb_col": Color(0.62, 0.80, 0.90), "amb_e": 0.05, "top": Color(0.62, 0.80, 0.92), "top_e": 0.045},
	"exegol": {"key": 1.0, "haze_km": 6.0, "rim": 0.6, "bounce": 0.15, "sky": 0.0, "amb_col": Color(0.74, 0.82, 0.92), "amb_e": 0.05, "top": Color(0.74, 0.82, 0.92), "top_e": 0.05},
}
const NATURAL_LIGHT_DEFAULT: Dictionary = {"key": 1.0, "haze_km": 8.0}

# Painted clouds neither move nor have the light of the ray-marched ones, so most maps show their sky colours instead
func get_sky_panorama(theater: String) -> String:
	if has_sky_volumes(theater) and not _SkyRecipes.keeps_panorama(theater):
		return ""
	return str(THEATER_SKY_TEX.get(theater, ""))

func is_planet_surface_theater(theater: String, d: Dictionary) -> bool:
	return theater == "scarif" or not bool(d.get("orbital_start", true))

func _linear_luminance(c: Color) -> float:
	return c.r * 0.2126 + c.g * 0.7152 + c.b * 0.0722

func _mix_rgb(a: Color, b: Color, k: float) -> Color:
	return Color(lerpf(a.r, b.r, k), lerpf(a.g, b.g, k), lerpf(a.b, b.b, k))

# Same sums as the procedural branch of the sky shader, one degree above the horizon (all colours linear).
func _procedural_horizon_linear(zenith: Color, mid: Color, horizon: Color, sun_gain: float) -> Color:
	var warm_k: float = clampf(sun_gain * 0.32, 0.0, 1.0)
	var sky_c: Color = _mix_rgb(_mix_rgb(mid, zenith, 0.081), horizon, 0.945)
	var dust: Color = _mix_rgb(horizon, Color(1.0, 0.80, 0.48), warm_k)
	var dust_k: float = 0.907 * (0.04 + 0.16 * warm_k)
	sky_c = Color(sky_c.r + dust.r * dust_k, sky_c.g + dust.g * dust_k, sky_c.b + dust.b * dust_k)
	return _mix_rgb(sky_c, horizon, 0.402)

# Linear colour of the sky one degree above the horizon, exactly as the sky shader draws it.
func get_visible_horizon_linear(theater: String, d: Dictionary) -> Color:
	var horizon: Color = (d.get("horizon_col", Color(0.76, 0.88, 0.98)) as Color).srgb_to_linear()
	var gain: float = maxf(0.05, float(d.get("sky_gain", 0.88)))
	var tex_path: String = get_sky_panorama(theater)
	var c: Color
	if SKY_TEX_HORIZON.has(tex_path):
		c = _mix_rgb((SKY_TEX_HORIZON[tex_path] as Color).srgb_to_linear(), horizon, 0.38)
	else:
		var zenith: Color = (d.get("zenith_col", Color(0.06, 0.32, 0.78)) as Color).srgb_to_linear()
		var mid: Color = (d.get("mid_col", Color(0.24, 0.58, 0.90)) as Color).srgb_to_linear()
		c = _procedural_horizon_linear(zenith, mid, horizon, float(d.get("sun_gain", 3.3)))
	return Color(c.r * gain, c.g * gain, c.b * gain)

# Splits a linear colour into the sRGB fog colour plus the fog energy that the environment expects.
func _set_haze_color(d: Dictionary, linear_c: Color) -> void:
	var peak: float = maxf(1.0, maxf(linear_c.r, maxf(linear_c.g, linear_c.b)))
	d["fog_col"] = Color(linear_c.r / peak, linear_c.g / peak, linear_c.b / peak).linear_to_srgb()
	d["fog_energy"] = peak

# What closed storm clouds leave of the light at the horizon (linear). The sky shader does the same sums.
func dim_by_gloom(c: Color, gloom: float) -> Color:
	var l: float = _linear_luminance(c)
	var dim: float = 1.0 - 0.62 * gloom
	var g: Color = _mix_rgb(c, Color(0.90 * l, l, 1.10 * l), gloom * 0.8)
	return Color(g.r * dim, g.g * dim, g.b * dim)

# 0 = the usual weather of the map, 1 = the ray-marched clouds have closed and it pours
func get_sky_gloom() -> float:
	var sky_vol: Node3D = get_sky_volumes()
	return float(sky_vol.call("get_gloom")) if sky_vol != null else 0.0

# Shaders with a haze formula of their own skip it behind #ifdef ENGINE_HAZE. Desktop defines the switch, so sea, land
# and sky share the haze of the environment. Phones keep the cheaper formula in the shader.
func with_engine_haze(shader_code: String) -> String:
	return shader_code if is_mobile_gfx() else "#define ENGINE_HAZE\n" + shader_code

func _apply_natural_light(theater: String, d: Dictionary) -> void:
	if not is_planet_surface_theater(theater, d):
		return
	var n: Dictionary = NATURAL_LIGHT.get(theater, NATURAL_LIGHT_DEFAULT) as Dictionary
	var sun_gain: float = float(d.get("sun_gain", 3.3))
	# No sun is visible above Exegol (sun_gain 0), so its storm light keeps the direction of its profile.
	if sun_gain > 0.02:
		var sd: Vector3 = (d["sun_dir"] as Vector3).normalized()
		d["surf_sun_rot"] = Vector3(rad_to_deg(-asin(clampf(sd.y, -1.0, 1.0))), rad_to_deg(atan2(sd.x, sd.z)), 0.0)
	d["surf_sun_e"] = float(d.get("surf_sun_e", 2.55)) * float(n.get("key", 1.0))
	if is_mobile_gfx():
		return

	d["surf_fill_e"] = float(d.get("surf_fill_e", 0.32)) * float(n.get("fill", 0.0))
	d["surf_rim_e"] = float(d.get("surf_rim_e", 0.44)) * float(n.get("rim", 0.0))
	d["surf_bounce_mul"] = float(n.get("bounce", 0.0))
	if n.has("top"):
		d["surf_fill_col"] = n["top"]
		d["surf_fill_e"] = float(n["top_e"])
		d["surf_fill_rot"] = Vector3(-90.0, 0.0, 0.0)
		d["surf_fill_shine"] = 0.0 # a whole sky of cloud leaves no highlight
	d["surf_amb_sky"] = float(n.get("sky", 1.0))
	if n.has("amb_col"):
		d["surf_amb_col"] = n["amb_col"]
		d["surf_amb"] = float(n.get("amb_e", 1.0))
	d["surf_contrast"] = 1.0
	d["surf_agx_contrast"] = 1.35

	# Depth fog is smoothstep(begin, end, distance) ^ curve * density. With end = 2.75 * H and curve 0.35 it follows
	# natural haze (1 - exp(-distance / H)) to within three percent and leaves the first 100 m around the ship clear.
	_set_haze_color(d, get_visible_horizon_linear(theater, d))
	d["fog_begin"] = 110.0
	d["fog_end"] = float(n.get("haze_km", 8.0)) * 2750.0
	d["fog_curve"] = 0.35
	d["fog_depth_max"] = 0.94
	d["fog_aerial"] = 0.0
	d["fog_height_density"] = 0.0
	d["fog_sky_affect"] = 0.0
	# Around the sun the haze glows exactly as much as the sky behind it.
	var scatter: float = 0.0
	if sun_gain > 0.02:
		var textured: bool = SKY_TEX_HORIZON.has(get_sky_panorama(theater))
		var glow: float = float(d.get("mie_strength", 0.54)) * float(d.get("sky_gain", 0.88)) * (0.396 if textured else 0.85)
		glow *= _linear_luminance((d["sun_col"] as Color).srgb_to_linear())
		var sun_l: float = float(d["surf_sun_e"]) * 1.08 * PI * _linear_luminance((d["surf_sun_col"] as Color).srgb_to_linear())
		scatter = clampf(glow / maxf(0.01, sun_l), 0.0, 0.16)
	d["fog_sun_scatter"] = scatter

func get_theater_profile(theater: String) -> Dictionary:
	# Phones keep their own light and haze, and ray-marched weather changes the sky: the cache must not mix the versions.
	var cache_key: String = theater + ("|mobile" if is_mobile_gfx() else ("|volumes" if has_sky_volumes(theater) else ""))
	if _profiles.has(cache_key):
		return _profiles[cache_key]
	var p := _build_profile(theater)
	_profiles[cache_key] = p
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
		"planet_cloud_amt": 0.36,
		"planet_night_city": 0.0,
		"ibl_planet_bounce": Color(0.42, 0.56, 0.78),
		"ibl_under_col": Color(0.08, 0.10, 0.14),
		"ibl_intensity": 1.0,
		"ibl_studio_mode": 0.0,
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
		"orb_amb": 0.036,
		"surf_amb": 0.28,
		"orb_exp": 0.94,
		"surf_exp": 0.90,
		"orb_sun_col": Color(0.99, 0.97, 0.92),
		"surf_sun_col": Color(1.0, 0.94, 0.84),
		"orb_sun_e": 3.20,
		"surf_sun_e": 2.55,
		"orb_sun_rot": Vector3(-24.0, -84.0, 0.0),
		"surf_sun_rot": Vector3(-30.0, -44.0, 0.0),
		"orb_fill_col": Color(0.32, 0.60, 0.86),
		"surf_fill_col": Color(0.36, 0.68, 0.88),
		"orb_fill_e": 0.36,
		"surf_fill_e": 0.32,
		"orb_fill_rot": Vector3(34.0, 160.0, 0.0),
		"surf_fill_rot": Vector3(16.0, 134.0, 0.0),
		"orb_rim_col": Color(0.62, 0.82, 1.0),
		"surf_rim_col": Color(0.84, 0.90, 1.0),
		"orb_rim_e": 0.22,
		"surf_rim_e": 0.44,
		"grade_bright": 0.99,
		"grade_contrast": 1.09,
		"grade_sat": 1.08,
		"glow_hdr_threshold": 1.68,
		"glow_intensity": 0.36,
		"glow_strength": 0.82,
		"glow_bloom": 0.05,
		"starkiller_drain_t": 0.0,
		"fog_col": Color(0.76, 0.90, 0.98),
		"fog_density": 0.00018,
		"fog_begin": 115.0,
		"fog_end": 3200.0,
		"fog_curve": 1.15,
		"fog_depth_max": 0.80,
		"fog_aerial": 0.38,
		"fog_sun_scatter": 0.42,
		"fog_energy": 1.12,
		"fog_height": -55.0,
		"fog_height_density": 0.0014,
		"fog_sky_affect": 0.06,
		"vol_fog_density": 0.00020,
		"vol_fog_albedo": Color(0.76, 0.90, 0.98),
		"vol_fog_aniso": 0.52,
	}

	match theater:
		"hangar":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.32, -0.18, -0.93).normalized()
			d["planet_ang_rad"] = 0.44
			d["planet_gain"] = 1.12
			d["planet_limb_gain"] = 0.48
			d["planet_atmo_col"] = Color(0.34, 0.74, 1.0)
			d["planet_night_city"] = 0.70
			d["ibl_studio_mode"] = 1.0
			d["ibl_intensity"] = 1.05
			d["ibl_under_col"] = Color(0.26, 0.24, 0.22)
			d["nebula_a"] = Color(0.05, 0.13, 0.28)
			d["nebula_b"] = Color(0.22, 0.10, 0.07)
			d["haze_tint"] = Color(0.16, 0.09, 0.06)
			d["nebula_strength"] = 0.52
			d["orb_amb"] = 0.30
			d["orb_exp"] = 1.02
			d["orb_sun_col"] = Color(1.0, 0.92, 0.82)
			d["orb_sun_e"] = 2.75
			d["orb_sun_rot"] = Vector3(-20.0, -48.0, 0.0)
			d["orb_fill_col"] = Color(0.42, 0.72, 0.98)
			d["orb_fill_e"] = 0.48
			d["orb_rim_col"] = Color(0.86, 0.92, 1.0)
			d["orb_rim_e"] = 0.48
		"coruscant":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.08, -0.74, -0.66).normalized()
			d["planet_ang_rad"] = 1.24
			d["planet_roll"] = -0.22
			d["planet_gain"] = 1.22
			d["planet_limb_gain"] = 0.52
			d["planet_atmo_col"] = Color(0.30, 0.74, 1.0)
			d["planet_cloud_amt"] = 0.18
			d["planet_night_city"] = 0.94
			d["ibl_planet_bounce"] = Color(1.0, 0.56, 0.22)
			d["ibl_under_col"] = Color(0.72, 0.38, 0.14)
			d["ibl_intensity"] = 0.62
			d["nebula_a"] = Color(0.04, 0.11, 0.26)
			d["nebula_b"] = Color(0.22, 0.09, 0.06)
			d["haze_tint"] = Color(0.14, 0.08, 0.05)
			d["nebula_strength"] = 0.48
			d["orb_amb"] = 0.044
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.10
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.96, 0.90)
			d["orb_sun_e"] = 3.25
			d["orb_sun_rot"] = Vector3(-28.0, -78.0, 0.0)
			d["orb_fill_col"] = Color(1.0, 0.62, 0.28)
			d["orb_fill_e"] = 0.64
			d["orb_fill_rot"] = Vector3(51.0, 170.0, 0.0)
			d["orb_rim_col"] = Color(0.46, 0.78, 1.0)
			d["orb_rim_e"] = 0.28
			d["orb_rim_rot"] = Vector3(-12.0, 108.0, 0.0)
		"endor_executor":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.30, -0.60, -0.74).normalized()
			d["planet_ang_rad"] = 1.04
			d["planet_gain"] = 1.18
			d["planet_limb_gain"] = 0.54
			d["planet_atmo_col"] = Color(0.24, 0.76, 1.0)
			d["planet_cloud_amt"] = 0.42
			d["ibl_planet_bounce"] = Color(0.24, 0.68, 0.86)
			d["ibl_under_col"] = Color(0.10, 0.32, 0.42)
			d["ibl_intensity"] = 0.58
			d["moon_tex"] = ""
			d["nebula_a"] = Color(0.03, 0.11, 0.24)
			d["nebula_b"] = Color(0.04, 0.16, 0.12)
			d["nebula_strength"] = 0.46
			d["orb_amb"] = 0.038
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 0.96
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(0.98, 0.97, 0.93)
			d["orb_sun_e"] = 3.10
			d["orb_sun_rot"] = Vector3(-22.0, -104.0, 0.0)
			d["orb_fill_col"] = Color(0.24, 0.70, 0.88)
			d["orb_fill_e"] = 0.50
			d["orb_fill_rot"] = Vector3(37.0, 158.0, 0.0)
			d["orb_rim_col"] = Color(0.56, 0.84, 1.0)
			d["orb_rim_e"] = 0.22
			d["orb_rim_rot"] = Vector3(-10.0, 74.0, 0.0)
		"death_star":
			d["tex"] = "res://assets/planets/yavin_prime_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.42, 0.22, -0.88).normalized()
			d["planet_ang_rad"] = 0.34
			d["planet_gain"] = 0.78
			d["planet_limb_gain"] = 0.58
			d["planet_cloud_amt"] = 0.10
			d["planet_atmo_col"] = Color(0.95, 0.58, 0.26)
			d["ibl_planet_bounce"] = Color(0.46, 0.52, 0.62)
			d["ibl_under_col"] = Color(0.18, 0.22, 0.28)
			d["ibl_intensity"] = 0.64
			d["moon_tex"] = "res://assets/planets/endor_globe.jpg"
			d["moon_dir"] = Vector3(-0.44, 0.18, -0.88).normalized()
			d["moon_ang_rad"] = 0.13
			d["moon_disc_r"] = 0.82
			d["moon_atmo_col"] = Color(0.32, 0.80, 0.92)
			d["nebula_a"] = Color(0.03, 0.06, 0.14)
			d["nebula_b"] = Color(0.10, 0.05, 0.07)
			d["nebula_strength"] = 0.28
			d["orb_amb"] = 0.058
			d["orb_exp"] = 1.04
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.14
			d["grade_sat"] = 0.94
			d["glow_hdr_threshold"] = 1.44
			d["glow_intensity"] = 0.48
			d["glow_strength"] = 0.92
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(0.96, 0.98, 1.0)
			d["orb_sun_e"] = 3.20
			d["orb_sun_rot"] = Vector3(-43.0, 116.0, 0.0)
			d["orb_fill_col"] = Color(0.46, 0.54, 0.66)
			d["orb_fill_e"] = 0.42
			d["orb_fill_rot"] = Vector3(24.0, -64.0, 0.0)
			d["orb_rim_col"] = Color(0.76, 0.84, 0.96)
			d["orb_rim_e"] = 0.18
			d["orb_rim_rot"] = Vector3(-16.0, -68.0, 0.0)
		"naboo":
			d["tex"] = "res://assets/planets/naboo_globe.jpg"
			d["disc_r"] = 0.92
			d["planet_dir"] = Vector3(-0.14, -0.44, -0.88).normalized()
			d["planet_ang_rad"] = 0.94
			d["planet_cloud_amt"] = 0.44
			d["planet_atmo_col"] = Color(0.32, 0.78, 1.0)
			d["ibl_planet_bounce"] = Color(0.30, 0.74, 0.72)
			d["ibl_under_col"] = Color(0.14, 0.40, 0.42)
			d["ibl_intensity"] = 0.60
			d["nebula_a"] = Color(0.03, 0.11, 0.24)
			d["nebula_b"] = Color(0.09, 0.16, 0.14)
			d["nebula_strength"] = 0.46
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.09
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.45
			d["glow_strength"] = 0.89
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.96, 0.88)
			d["orb_sun_e"] = 3.20
			d["orb_sun_rot"] = Vector3(-24.0, -82.0, 0.0)
			d["orb_fill_col"] = Color(0.28, 0.72, 0.68)
			d["orb_fill_e"] = 0.40
			d["orb_fill_rot"] = Vector3(26.0, -171.0, 0.0)
			d["orb_rim_col"] = Color(0.96, 0.88, 0.68)
			d["orb_rim_e"] = 0.22
			d["orb_rim_rot"] = Vector3(-12.0, 96.0, 0.0)
		"scarif":
			d["tex"] = "res://assets/planets/scarif_globe.jpg"
			d["disc_r"] = 0.85
			d["planet_dir"] = Vector3(0.0, -0.86, -0.51).normalized()
			d["planet_ang_rad"] = 1.08
			d["planet_gain"] = 0.98
			d["planet_limb_gain"] = 0.62
			d["planet_cloud_amt"] = 0.44
			d["planet_atmo_col"] = Color(0.20, 0.84, 1.0)
			d["planet_shield"] = 1.0
			d["ibl_planet_bounce"] = Color(0.24, 0.78, 0.88)
			d["ibl_under_col"] = Color(0.12, 0.46, 0.56)
			d["ibl_intensity"] = 0.60
			d["nebula_a"] = Color(0.03, 0.12, 0.24)
			d["nebula_b"] = Color(0.06, 0.14, 0.20)
			d["zenith_col"] = Color(0.03, 0.28, 0.80)
			d["mid_col"] = Color(0.18, 0.58, 0.94)
			d["horizon_col"] = Color(0.66, 0.88, 0.98)
			d["ground_col"] = Color(0.03, 0.26, 0.42)
			d["cloud_lit_col"] = Color(1.0, 0.99, 0.95)
			d["cloud_shd_col"] = Color(0.36, 0.62, 0.84)
			d["sun_dir"] = Vector3(-0.66, 0.40, -0.64)
			d["sun_col"] = Color(1.0, 0.95, 0.82)
			d["sun_size"] = 0.022
			d["sun_gain"] = 2.8
			d["cloud_cover"] = 0.46
			d["cloud_scale"] = 2.0
			d["cloud_sharpness"] = 0.34
			d["deck_density"] = 0.74
			d["mie_strength"] = 0.38
			d["fog_col"] = Color(0.30, 0.58, 0.76)
			d["fog_density"] = 0.00009
			d["fog_begin"] = 340.0
			d["fog_end"] = 7200.0
			d["fog_depth_max"] = 0.54
			d["fog_aerial"] = 0.30
			d["fog_sun_scatter"] = 0.14
			d["fog_energy"] = 0.82
			d["fog_height"] = -140.0
			d["fog_height_density"] = 0.0005
			d["fog_sky_affect"] = 0.04
			d["vol_fog_density"] = 0.00004
			d["vol_fog_albedo"] = Color(0.40, 0.70, 0.86)
			d["orb_amb"] = 0.036
			d["surf_amb"] = 0.22
			d["orb_exp"] = 0.94
			d["surf_exp"] = 0.95
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.06
			d["orb_sat"] = 0.96
			d["glow_hdr_threshold"] = 1.48
			d["glow_intensity"] = 0.45
			d["glow_strength"] = 0.88
			d["glow_bloom"] = 0.06
			d["orb_sun_col"] = Color(0.99, 0.97, 0.92)
			d["surf_sun_col"] = Color(1.0, 0.96, 0.86)
			d["orb_sun_e"] = 3.25
			d["surf_sun_e"] = 3.15
			d["orb_sun_rot"] = Vector3(-26.0, -86.0, 0.0)
			d["surf_sun_rot"] = Vector3(-32.0, -42.0, 0.0)
			d["orb_fill_col"] = Color(0.22, 0.78, 0.92)
			d["surf_fill_col"] = Color(0.30, 0.70, 0.86)
			d["orb_fill_e"] = 0.44
			d["surf_fill_e"] = 0.34
			d["orb_fill_rot"] = Vector3(59.0, 180.0, 0.0)
			d["orb_rim_col"] = Color(0.48, 0.88, 1.0)
			d["surf_rim_col"] = Color(0.66, 0.92, 1.0)
			d["orb_rim_e"] = 0.24
			d["surf_rim_e"] = 0.46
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
			d["planet_cloud_amt"] = 0.22
			d["planet_atmo_col"] = Color(1.0, 0.64, 0.30)
			d["ibl_under_col"] = Color(0.76, 0.40, 0.20)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.11, 0.16, 0.36)
			d["mid_col"] = Color(0.68, 0.32, 0.24)
			d["horizon_col"] = Color(0.96, 0.58, 0.26)
			d["ground_col"] = Color(0.42, 0.18, 0.14)
			d["cloud_lit_col"] = Color(1.0, 0.80, 0.44)
			d["cloud_shd_col"] = Color(0.16, 0.09, 0.18)
			d["sun_dir"] = Vector3(-0.48, 0.24, -0.84)
			d["sun_col"] = Color(1.0, 0.82, 0.46)
			d["sun_size"] = 0.020
			d["sun_gain"] = 2.5
			d["cloud_cover"] = 0.58
			d["cloud_scale"] = 1.9
			d["cloud_sharpness"] = 0.42
			d["mie_strength"] = 0.58
			d["sky_gain"] = 0.88
			d["surf_amb"] = 0.16
			d["surf_exp"] = 0.90
			d["grade_bright"] = 0.97
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 1.04
			d["glow_hdr_threshold"] = 1.44
			d["glow_intensity"] = 0.46
			d["glow_bloom"] = 0.065
			d["fog_col"] = Color(0.72, 0.42, 0.24)
			d["fog_density"] = 0.00012
			d["fog_begin"] = 950.0
			d["fog_end"] = 9500.0
			d["fog_depth_max"] = 0.56
			d["fog_aerial"] = 0.72
			d["fog_sun_scatter"] = 0.12
			d["fog_energy"] = 0.72
			d["fog_height"] = -42.0
			d["fog_height_density"] = 0.0008
			d["fog_sky_affect"] = 0.04
			d["vol_fog_density"] = 0.00009
			d["vol_fog_albedo"] = Color(0.76, 0.44, 0.24)
			d["vol_fog_aniso"] = 0.42
			d["surf_sun_col"] = Color(1.0, 0.76, 0.44)
			d["surf_sun_e"] = 2.55
			d["surf_sun_rot"] = Vector3(-22.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.36, 0.32, 0.56)
			d["surf_fill_e"] = 0.32
			d["surf_rim_col"] = Color(1.0, 0.74, 0.38)
			d["surf_rim_e"] = 0.56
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
			d["planet_atmo_col"] = Color(0.84, 0.90, 0.98)
			d["ibl_under_col"] = Color(0.76, 0.74, 0.72)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.20, 0.48, 0.84)
			d["mid_col"] = Color(0.58, 0.74, 0.88)
			d["horizon_col"] = Color(0.95, 0.88, 0.82)
			d["ground_col"] = Color(0.72, 0.70, 0.72)
			d["cloud_lit_col"] = Color(1.0, 0.98, 0.95)
			d["cloud_shd_col"] = Color(0.52, 0.58, 0.68)
			d["sun_dir"] = Vector3(-0.36, 0.34, -0.87)
			d["sun_col"] = Color(1.0, 0.95, 0.86)
			d["sun_size"] = 0.020
			d["sun_gain"] = 2.6
			d["cloud_cover"] = 0.56
			d["cloud_scale"] = 1.9
			d["cloud_sharpness"] = 0.40
			d["mie_strength"] = 0.46
			d["sky_gain"] = 0.92
			d["surf_amb"] = 0.24
			d["surf_exp"] = 0.94
			d["grade_contrast"] = 1.14
			d["grade_sat"] = 0.98
			d["fog_col"] = Color(0.80, 0.86, 0.94)
			d["fog_density"] = 0.00010
			d["fog_begin"] = 360.0
			d["fog_end"] = 5400.0
			d["fog_depth_max"] = 0.36
			d["fog_aerial"] = 0.30
			d["fog_sun_scatter"] = 0.28
			d["fog_energy"] = 1.00
			d["fog_height"] = -95.0
			d["fog_height_density"] = 0.0008
			d["fog_sky_affect"] = 0.03
			d["vol_fog_density"] = 0.00010
			d["vol_fog_albedo"] = Color(0.88, 0.90, 0.94)
			d["vol_fog_aniso"] = 0.58
			d["surf_sun_col"] = Color(1.0, 0.94, 0.84)
			d["surf_sun_e"] = 2.65
			d["surf_sun_rot"] = Vector3(-24.0, -28.0, 0.0)
			d["surf_fill_col"] = Color(0.50, 0.64, 0.84)
			d["surf_fill_e"] = 0.38
			d["surf_rim_col"] = Color(1.0, 0.92, 0.78)
			d["surf_rim_e"] = 0.46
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
			d["ibl_under_col"] = Color(0.54, 0.68, 0.84)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.10, 0.38, 0.78)
			d["mid_col"] = Color(0.36, 0.64, 0.92)
			d["horizon_col"] = Color(0.84, 0.92, 0.99)
			d["ground_col"] = Color(0.62, 0.74, 0.88)
			d["cloud_lit_col"] = Color(1.0, 0.99, 0.98)
			d["cloud_shd_col"] = Color(0.42, 0.58, 0.80)
			d["sun_dir"] = Vector3(-0.42, 0.28, -0.86)
			d["sun_col"] = Color(1.0, 0.98, 0.95)
			d["sun_size"] = 0.018
			d["sun_gain"] = 2.2
			d["cloud_cover"] = 0.56
			d["cloud_scale"] = 2.8
			d["cloud_sharpness"] = 0.28
			d["mie_strength"] = 0.32
			d["sky_gain"] = 0.96
			d["surf_amb"] = 0.16
			d["surf_exp"] = 0.91
			d["grade_bright"] = 0.98
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 0.95
			d["fog_col"] = Color(0.80, 0.88, 0.97)
			d["fog_density"] = 0.000048
			d["fog_begin"] = 1100.0
			d["fog_end"] = 15500.0
			d["fog_depth_max"] = 0.62
			d["fog_aerial"] = 0.30
			d["fog_sun_scatter"] = 0.30
			d["fog_energy"] = 1.05
			d["fog_height"] = -70.0
			d["fog_height_density"] = 0.00045
			d["fog_sky_affect"] = 0.03
			d["vol_fog_density"] = 0.000045
			d["vol_fog_albedo"] = Color(0.82, 0.89, 0.97)
			d["vol_fog_aniso"] = 0.45
			d["surf_sun_col"] = Color(1.0, 0.98, 0.95)
			d["surf_sun_e"] = 3.15
			d["surf_sun_rot"] = Vector3(-22.0, -48.0, 0.0)
			d["surf_fill_col"] = Color(0.34, 0.58, 0.94)
			d["surf_fill_e"] = 0.36
			d["surf_rim_col"] = Color(0.82, 0.92, 1.0)
			d["surf_rim_e"] = 0.44
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.54, 0.36, -0.76).normalized()
			d["atmo_moon_ang"] = 0.095
			d["atmo_moon_col"] = Color(0.90, 0.95, 1.0)
			d["atmo_moon_alpha"] = 0.88
			d["atmo_moon2_enabled"] = 1.0
			d["atmo_moon2_dir"] = Vector3(0.66, 0.26, -0.70).normalized()
			d["atmo_moon2_ang"] = 0.046
			d["atmo_moon2_col"] = Color(0.84, 0.91, 0.99)
			d["atmo_moon2_alpha"] = 0.74
		"geonosis":
			d["tex"] = "res://assets/planets/geonosis_globe.jpg"
			d["disc_r"] = 0.50
			d["planet_dir"] = Vector3(0.08, -0.32, -0.94).normalized()
			d["planet_ang_rad"] = 0.76
			d["planet_gain"] = 1.14
			d["planet_limb_gain"] = 0.28
			d["planet_cloud_amt"] = 0.14
			d["planet_atmo_col"] = Color(0.95, 0.54, 0.24)
			d["ibl_under_col"] = Color(0.54, 0.28, 0.16)
			d["orbital_start"] = false
			# Episode II Film-Match Geonosis: bright golden-amber sunlit sky vs darker burnt-terracotta mesas!
			d["zenith_col"] = Color(0.56, 0.40, 0.24)
			d["mid_col"] = Color(0.86, 0.66, 0.40)
			d["horizon_col"] = Color(1.00, 0.84, 0.54)
			d["ground_col"] = Color(0.36, 0.19, 0.11)
			d["cloud_lit_col"] = Color(1.0, 0.90, 0.66)
			d["cloud_shd_col"] = Color(0.50, 0.34, 0.21)
			d["sun_dir"] = Vector3(-0.35, 0.26, -0.90).normalized()
			d["sun_col"] = Color(1.0, 0.90, 0.66)
			d["sun_size"] = 0.026
			d["sun_gain"] = 3.2
			d["cloud_cover"] = 0.50
			d["cloud_scale"] = 2.0
			d["cloud_sharpness"] = 0.34
			d["mie_strength"] = 0.72
			d["sky_gain"] = 1.06
			d["surf_amb"] = 0.16
			d["surf_exp"] = 0.95
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 0.99
			d["fog_col"] = Color(0.62, 0.40, 0.24)
			d["fog_density"] = 0.00012
			d["fog_begin"] = 360.0
			d["fog_end"] = 5200.0
			d["fog_curve"] = 1.28
			d["fog_depth_max"] = 0.64
			d["fog_aerial"] = 0.34
			d["fog_sun_scatter"] = 0.12
			d["fog_energy"] = 0.78
			d["fog_height"] = -65.0
			d["fog_height_density"] = 0.0014
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00022
			d["vol_fog_albedo"] = Color(0.66, 0.44, 0.26)
			d["vol_fog_aniso"] = 0.46
			d["vol_fog_sky_affect"] = 0.06
			d["surf_sun_col"] = Color(1.0, 0.86, 0.62)
			d["surf_sun_e"] = 2.95
			d["surf_sun_rot"] = Vector3(-16.0, -158.0, 0.0)
			d["surf_fill_col"] = Color(0.42, 0.34, 0.34)
			d["surf_fill_e"] = 0.20
			d["surf_rim_col"] = Color(1.0, 0.74, 0.44)
			d["surf_rim_e"] = 0.44
			d["atmo_moon_enabled"] = 1.0
			d["atmo_moon_dir"] = Vector3(0.58, 0.46, -0.67).normalized()
			d["atmo_moon_ang"] = 0.068
			d["atmo_moon_col"] = Color(0.98, 0.86, 0.68)
			d["atmo_moon_alpha"] = 0.36
		"tatooine":
			d["tex"] = "res://assets/planets/tatooine_globe.jpg"
			d["disc_r"] = 0.83
			d["planet_dir"] = Vector3(0.12, -0.36, -0.92).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.95, 0.72, 0.38)
			d["ibl_under_col"] = Color(0.60, 0.42, 0.24)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.08, 0.30, 0.68)
			d["mid_col"] = Color(0.36, 0.64, 0.90)
			d["horizon_col"] = Color(0.92, 0.85, 0.74)
			d["ground_col"] = Color(0.58, 0.40, 0.24)
			d["cloud_lit_col"] = Color(1.0, 0.99, 0.96)
			d["cloud_shd_col"] = Color(0.54, 0.62, 0.74)
			d["sun_dir"] = Vector3(-0.56, 0.17, -0.81).normalized()
			d["sun_col"] = Color(1.0, 0.96, 0.86)
			d["sun_size"] = 0.022
			d["sun_gain"] = 3.5
			d["sun2_dir"] = Vector3(-0.45, 0.24, -0.86).normalized()
			d["sun2_col"] = Color(1.0, 0.56, 0.22)
			d["sun2_strength"] = 1.12
			d["cloud_cover"] = 0.22
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.36
			d["mie_strength"] = 0.56
			d["sky_gain"] = 0.98
			d["surf_amb"] = 0.13
			d["surf_exp"] = 0.95
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.14
			d["grade_sat"] = 0.97
			d["fog_col"] = Color(0.88, 0.76, 0.62)
			d["fog_density"] = 0.000024
			d["fog_begin"] = 1400.0
			d["fog_end"] = 16500.0
			d["fog_depth_max"] = 0.50
			d["fog_aerial"] = 0.28
			d["fog_sun_scatter"] = 0.30
			d["fog_energy"] = 1.02
			d["fog_height"] = -155.0
			d["fog_height_density"] = 0.0002
			d["fog_sky_affect"] = 0.03
			d["vol_fog_density"] = 0.00003
			d["vol_fog_albedo"] = Color(0.94, 0.80, 0.60)
			d["vol_fog_aniso"] = 0.58
			d["vol_fog_sky_affect"] = 0.03
			d["surf_sun_col"] = Color(1.0, 0.91, 0.74)
			d["surf_sun_e"] = 3.65
			d["surf_sun_rot"] = Vector3(-26.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.46, 0.68, 0.94)
			d["surf_fill_e"] = 0.24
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
			d["fog_density"] = 0.00024
			d["fog_begin"] = 135.0
			d["fog_end"] = 2700.0
			d["fog_depth_max"] = 0.80
			d["fog_aerial"] = 0.38
			d["fog_sun_scatter"] = 0.44
			d["fog_energy"] = 0.96
			d["fog_height"] = -55.0
			d["fog_height_density"] = 0.0016
			d["fog_sky_affect"] = 0.08
			d["vol_fog_density"] = 0.00032
			d["vol_fog_albedo"] = Color(0.95, 0.38, 0.14)
			d["vol_fog_aniso"] = 0.68
			d["surf_sun_col"] = Color(1.0, 0.58, 0.28)
			d["surf_sun_e"] = 2.45
			d["surf_sun_rot"] = Vector3(-18.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.92, 0.32, 0.10)
			d["surf_fill_e"] = 0.42
			d["surf_fill_rot"] = Vector3(40.0, -25.0, 0.0)
			d["ibl_under_col"] = Color(0.92, 0.26, 0.08)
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
		"mon_cala", "mon_calamari":
			d["tex"] = "res://assets/planets/kamino_globe.jpg"
			d["disc_r"] = 0.88
			d["planet_dir"] = Vector3(0.10, -0.34, -0.93).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_atmo_col"] = Color(0.24, 0.78, 0.96)
			d["ibl_under_col"] = Color(0.08, 0.34, 0.48)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.08, 0.34, 0.72)
			d["mid_col"] = Color(0.28, 0.58, 0.88)
			d["horizon_col"] = Color(0.70, 0.88, 0.96)
			d["ground_col"] = Color(0.06, 0.24, 0.42)
			d["cloud_lit_col"] = Color(1.0, 0.97, 0.92)
			d["cloud_shd_col"] = Color(0.36, 0.48, 0.64)
			d["sun_dir"] = Vector3(-0.34, 0.36, -0.87)
			d["sun_col"] = Color(1.0, 0.93, 0.78)
			d["sun_size"] = 0.026
			d["sun_gain"] = 3.0
			d["cloud_cover"] = 0.56
			d["cloud_scale"] = 2.1
			d["mie_strength"] = 0.56
			d["sky_gain"] = 0.90
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.92
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.09
			d["grade_sat"] = 1.06
			d["fog_col"] = Color(0.42, 0.64, 0.78)
			d["fog_density"] = 0.00014
			d["fog_begin"] = 240.0
			d["fog_end"] = 4800.0
			d["fog_depth_max"] = 0.62
			d["fog_aerial"] = 0.34
			d["fog_sun_scatter"] = 0.28
			d["fog_height"] = -65.0
			d["fog_height_density"] = 0.0020
			d["fog_sky_affect"] = 0.06
			d["surf_sun_col"] = Color(1.0, 0.94, 0.82)
			d["surf_sun_e"] = 2.75
			d["surf_sun_rot"] = Vector3(-34.0, -32.0, 0.0)
			d["surf_fill_col"] = Color(0.32, 0.68, 0.88)
			d["surf_fill_e"] = 0.44
			d["surf_rim_col"] = Color(0.82, 0.92, 1.0)
			d["surf_rim_e"] = 0.40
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
			d["ibl_planet_bounce"] = Color(0.28, 0.78, 0.64)
			d["ibl_under_col"] = Color(0.10, 0.32, 0.28)
			d["ibl_intensity"] = 0.58
			d["nebula_a"] = Color(0.03, 0.12, 0.18)
			d["nebula_b"] = Color(0.06, 0.18, 0.14)
			d["orb_amb"] = 0.034
			d["orb_exp"] = 0.94
			d["grade_contrast"] = 1.16
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.45
			d["glow_strength"] = 0.89
			d["orb_sun_col"] = Color(0.96, 1.0, 0.94)
			d["orb_sun_e"] = 3.25
			d["orb_sun_rot"] = Vector3(-24.0, -88.0, 0.0)
			d["orb_fill_col"] = Color(0.28, 0.74, 0.60)
			d["orb_fill_e"] = 0.34
			d["orb_fill_rot"] = Vector3(20.0, 168.0, 0.0)
			d["orb_rim_col"] = Color(0.56, 0.90, 0.80)
			d["orb_rim_e"] = 0.22
		"mandalore":
			d["tex"] = "res://assets/planets/mandalore_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.08, -0.34, -0.94).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(0.95, 0.44, 0.16)
			d["ibl_under_col"] = Color(0.92, 0.36, 0.10)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.08, 0.09, 0.13)
			d["mid_col"] = Color(0.24, 0.18, 0.18)
			d["horizon_col"] = Color(0.84, 0.40, 0.16)
			d["ground_col"] = Color(0.14, 0.10, 0.08)
			d["cloud_lit_col"] = Color(0.96, 0.50, 0.22)
			d["cloud_shd_col"] = Color(0.14, 0.14, 0.18)
			d["sun_dir"] = Vector3(-0.38, 0.22, -0.90)
			d["sun_col"] = Color(1.0, 0.66, 0.32)
			d["sun_size"] = 0.014
			d["sun_gain"] = 0.42
			d["cloud_cover"] = 0.70
			d["cloud_scale"] = 2.0
			d["mie_strength"] = 0.28
			d["sky_gain"] = 1.08
			d["surf_amb"] = 0.24
			d["surf_exp"] = 0.98
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 1.02
			d["glow_hdr_threshold"] = 1.42
			d["glow_intensity"] = 0.50
			d["glow_bloom"] = 0.070
			d["fog_col"] = Color(0.50, 0.24, 0.12)
			d["fog_density"] = 0.00016
			d["fog_begin"] = 240.0
			d["fog_end"] = 4800.0
			d["fog_depth_max"] = 0.68
			d["fog_aerial"] = 0.28
			d["fog_sun_scatter"] = 0.14
			d["fog_energy"] = 0.78
			d["fog_height"] = -105.0
			d["fog_height_density"] = 0.0009
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00016
			d["vol_fog_albedo"] = Color(0.56, 0.28, 0.14)
			d["vol_fog_aniso"] = 0.52
			d["vol_fog_sky_affect"] = 0.06
			d["surf_sun_col"] = Color(1.0, 0.72, 0.44)
			d["surf_sun_e"] = 2.75
			d["surf_sun_rot"] = Vector3(-24.0, -36.0, 0.0)
			d["surf_fill_col"] = Color(1.0, 0.46, 0.14)
			d["surf_fill_e"] = 0.94
			d["surf_fill_rot"] = Vector3(42.0, -25.0, 0.0)
			d["surf_rim_col"] = Color(0.62, 0.74, 0.92)
			d["surf_rim_e"] = 0.58
			d["atmo_moon_enabled"] = 0.0
		"balmorra":
			d["tex"] = "res://assets/planets/balmorra_globe.jpg"
			d["disc_r"] = 0.75
			d["planet_dir"] = Vector3(0.22, -0.38, -0.90).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_gain"] = 1.16
			d["planet_atmo_col"] = Color(0.88, 0.64, 0.34)
			d["ibl_planet_bounce"] = Color(0.82, 0.56, 0.28)
			d["ibl_under_col"] = Color(0.34, 0.22, 0.12)
			d["ibl_intensity"] = 0.58
			d["nebula_a"] = Color(0.05, 0.08, 0.16)
			d["nebula_b"] = Color(0.16, 0.09, 0.06)
			d["orb_amb"] = 0.034
			d["orb_exp"] = 0.94
			d["grade_contrast"] = 1.16
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.45
			d["glow_strength"] = 0.89
			d["orb_sun_col"] = Color(1.0, 0.92, 0.80)
			d["orb_sun_e"] = 3.25
			d["orb_sun_rot"] = Vector3(-24.0, -86.0, 0.0)
			d["orb_fill_col"] = Color(0.84, 0.56, 0.28)
			d["orb_fill_e"] = 0.34
			d["orb_fill_rot"] = Vector3(22.0, 166.0, 0.0)
			d["orb_rim_col"] = Color(0.96, 0.78, 0.54)
			d["orb_rim_e"] = 0.22
		"kamino":
			d["tex"] = "res://assets/planets/kamino_globe.jpg"
			d["disc_r"] = 0.86
			d["planet_dir"] = Vector3(0.06, -0.34, -0.94).normalized()
			d["planet_ang_rad"] = 0.64
			d["planet_atmo_col"] = Color(0.32, 0.62, 0.92)
			d["ibl_under_col"] = Color(0.14, 0.24, 0.34)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.06, 0.10, 0.16)
			d["mid_col"] = Color(0.14, 0.22, 0.30)
			d["horizon_col"] = Color(0.24, 0.34, 0.44)
			d["ground_col"] = Color(0.14, 0.22, 0.30)
			d["cloud_lit_col"] = Color(0.36, 0.46, 0.56)
			d["cloud_shd_col"] = Color(0.11, 0.16, 0.22)
			d["sun_dir"] = Vector3(-0.34, 0.30, -0.89)
			d["sun_col"] = Color(0.76, 0.88, 1.0)
			d["sun_size"] = 0.016
			d["sun_gain"] = 0.25
			d["cloud_cover"] = 0.88
			d["cloud_scale"] = 2.2
			d["cloud_sharpness"] = 0.48
			d["mie_strength"] = 0.28
			d["sky_gain"] = 0.88
			d["surf_amb"] = 0.16
			d["surf_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 0.92
			d["glow_hdr_threshold"] = 1.42
			d["glow_intensity"] = 0.48
			d["fog_col"] = Color(0.24, 0.34, 0.44)
			d["fog_density"] = 0.00030
			d["fog_begin"] = 140.0
			d["fog_end"] = 2500.0
			d["fog_depth_max"] = 0.88
			d["fog_aerial"] = 0.48
			d["fog_sun_scatter"] = 0.24
			d["fog_energy"] = 1.04
			d["fog_height"] = -32.0
			d["fog_height_density"] = 0.0014
			d["fog_sky_affect"] = 0.18
			d["vol_fog_density"] = 0.00024
			d["vol_fog_albedo"] = Color(0.24, 0.34, 0.44)
			d["vol_fog_aniso"] = 0.54
			d["surf_sun_col"] = Color(0.68, 0.80, 0.92)
			d["surf_sun_e"] = 1.65
			d["surf_sun_rot"] = Vector3(-28.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.24, 0.36, 0.48)
			d["surf_fill_e"] = 0.30
			d["surf_rim_col"] = Color(0.56, 0.82, 1.0)
			d["surf_rim_e"] = 0.52
		"umbara":
			d["tex"] = "res://assets/planets/umbara_globe.jpg"
			d["disc_r"] = 0.84
			d["planet_dir"] = Vector3(-0.08, -0.32, -0.94).normalized()
			d["planet_ang_rad"] = 0.62
			d["planet_atmo_col"] = Color(0.46, 0.28, 0.92)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.012, 0.020, 0.056)
			d["mid_col"] = Color(0.026, 0.042, 0.105)
			d["horizon_col"] = Color(0.058, 0.095, 0.195)
			d["ground_col"] = Color(0.020, 0.032, 0.072)
			d["cloud_lit_col"] = Color(0.22, 0.34, 0.56)
			d["cloud_shd_col"] = Color(0.025, 0.040, 0.095)
			d["sun_dir"] = Vector3(-0.22, 0.28, -0.93)
			d["sun_col"] = Color(0.56, 0.78, 1.0)
			d["sun_size"] = 0.014
			d["sun_gain"] = 0.22
			d["cloud_cover"] = 0.84
			d["cloud_scale"] = 2.1
			d["cloud_sharpness"] = 0.28
			d["mie_strength"] = 0.26
			d["sky_gain"] = 0.78
			d["surf_amb"] = 0.22
			d["surf_exp"] = 1.04
			d["fog_col"] = Color(0.052, 0.088, 0.185)
			d["fog_density"] = 0.00032
			d["fog_aerial"] = 0.68
			d["fog_sun_scatter"] = 0.18
			d["fog_energy"] = 0.85
			d["fog_height"] = -62.0
			d["fog_height_density"] = 0.0028
			d["fog_sky_affect"] = 0.18
			d["vol_fog_density"] = 0.00065
			d["vol_fog_albedo"] = Color(0.12, 0.22, 0.42)
			d["vol_fog_aniso"] = 0.62
			d["surf_sun_col"] = Color(0.58, 0.78, 1.0)
			d["surf_sun_e"] = 1.15
			d["surf_sun_rot"] = Vector3(-34.0, 28.0, 0.0)
			d["surf_fill_col"] = Color(0.18, 0.68, 0.98)
			d["surf_fill_e"] = 0.34
			d["surf_rim_col"] = Color(0.26, 0.84, 1.0)
			d["surf_rim_e"] = 0.48
		"atollon":
			d["tex"] = "res://assets/planets/atollon_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(-0.24, -0.44, -0.86).normalized()
			d["planet_ang_rad"] = 0.70
			d["planet_gain"] = 1.12
			d["planet_limb_gain"] = 0.44
			d["planet_atmo_col"] = Color(0.95, 0.54, 0.30)
			d["ibl_planet_bounce"] = Color(0.90, 0.48, 0.26)
			d["ibl_under_col"] = Color(0.42, 0.18, 0.10)
			d["ibl_intensity"] = 0.58
			d["nebula_a"] = Color(0.04, 0.08, 0.18)
			d["nebula_b"] = Color(0.18, 0.08, 0.06)
			d["nebula_strength"] = 0.46
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 0.97
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.45
			d["glow_strength"] = 0.89
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.94, 0.84)
			d["orb_sun_e"] = 3.20
			d["orb_sun_rot"] = Vector3(-24.0, -88.0, 0.0)
			d["orb_fill_col"] = Color(0.88, 0.46, 0.24)
			d["orb_fill_e"] = 0.38
			d["orb_fill_rot"] = Vector3(26.0, -164.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.74, 0.46)
			d["orb_rim_e"] = 0.22
			d["orb_rim_rot"] = Vector3(-12.0, 90.0, 0.0)
		"hoth_asteroids":
			d["tex"] = "res://assets/planets/hoth_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(0.44, -0.22, -0.87).normalized()
			d["planet_ang_rad"] = 0.46
			d["planet_gain"] = 1.08
			d["planet_limb_gain"] = 0.72
			d["planet_atmo_col"] = Color(0.44, 0.80, 1.0)
			d["ibl_planet_bounce"] = Color(0.40, 0.68, 0.96)
			d["ibl_under_col"] = Color(0.08, 0.16, 0.30)
			d["ibl_intensity"] = 0.56
			d["nebula_a"] = Color(0.03, 0.10, 0.22)
			d["nebula_b"] = Color(0.06, 0.09, 0.18)
			d["nebula_strength"] = 0.58
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 0.95
			d["glow_hdr_threshold"] = 1.44
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(0.95, 0.98, 1.0)
			d["orb_sun_e"] = 4.10
			d["orb_sun_rot"] = Vector3(-24.0, -96.0, 0.0)
			d["orb_fill_col"] = Color(0.32, 0.62, 0.96)
			d["orb_fill_e"] = 0.36
			d["orb_fill_rot"] = Vector3(13.0, 153.0, 0.0)
			d["orb_rim_col"] = Color(0.68, 0.86, 1.0)
			d["orb_rim_e"] = 0.20
			d["orb_rim_rot"] = Vector3(-12.0, 82.0, 0.0)
		"jakku":
			d["tex"] = "res://assets/planets/jakku_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.16, -0.34, -0.92).normalized()
			d["planet_ang_rad"] = 0.60
			d["planet_atmo_col"] = Color(0.98, 0.78, 0.46)
			d["ibl_under_col"] = Color(0.54, 0.40, 0.24)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.12, 0.38, 0.76)
			d["mid_col"] = Color(0.46, 0.68, 0.86)
			d["horizon_col"] = Color(0.92, 0.83, 0.66)
			d["ground_col"] = Color(0.68, 0.52, 0.34)
			d["cloud_lit_col"] = Color(1.0, 0.98, 0.92)
			d["cloud_shd_col"] = Color(0.54, 0.56, 0.60)
			d["sun_dir"] = Vector3(-0.62, 0.22, -0.75).normalized()
			d["sun_col"] = Color(1.0, 0.92, 0.76)
			d["sun_size"] = 0.022
			d["sun_gain"] = 2.6
			d["cloud_cover"] = 0.24
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.32
			d["mie_strength"] = 0.32
			d["sky_gain"] = 0.98
			d["surf_amb"] = 0.13
			d["surf_exp"] = 0.96
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.14
			d["grade_sat"] = 0.98
			d["fog_col"] = Color(0.86, 0.73, 0.56)
			d["fog_density"] = 0.000026
			d["fog_begin"] = 1400.0
			d["fog_end"] = 16500.0
			d["fog_depth_max"] = 0.52
			d["fog_aerial"] = 0.26
			d["fog_sun_scatter"] = 0.28
			d["fog_energy"] = 1.00
			d["fog_height"] = -140.0
			d["fog_height_density"] = 0.0002
			d["fog_sky_affect"] = 0.03
			d["vol_fog_density"] = 0.00003
			d["vol_fog_albedo"] = Color(0.88, 0.74, 0.56)
			d["vol_fog_aniso"] = 0.56
			d["vol_fog_sky_affect"] = 0.03
			d["surf_sun_col"] = Color(1.0, 0.91, 0.74)
			d["surf_sun_e"] = 3.25
			d["surf_sun_rot"] = Vector3(-16.0, -54.0, 0.0)
			d["surf_fill_col"] = Color(0.48, 0.62, 0.80)
			d["surf_fill_e"] = 0.20
			d["surf_rim_col"] = Color(1.0, 0.78, 0.48)
			d["surf_rim_e"] = 0.44
			d["atmo_moon_enabled"] = 0.0
		"lucrehulk_dock":
			d["tex"] = "res://assets/planets/corellia_globe.jpg"
			d["disc_r"] = 0.84
			d["planet_dir"] = Vector3(0.06, -0.68, -0.73).normalized()
			d["planet_ang_rad"] = 0.72
			d["planet_atmo_col"] = Color(0.38, 0.72, 0.98)
			d["ibl_planet_bounce"] = Color(0.34, 0.64, 0.84)
			d["ibl_under_col"] = Color(0.14, 0.26, 0.36)
			d["ibl_intensity"] = 0.58
			d["nebula_a"] = Color(0.02, 0.06, 0.14)
			d["nebula_b"] = Color(0.06, 0.05, 0.12)
			d["orb_amb"] = 0.034
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 1.06
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.96, 0.88)
			d["orb_sun_e"] = 4.50
			d["orb_sun_rot"] = Vector3(-24.0, -84.0, 0.0)
			d["orb_fill_col"] = Color(0.30, 0.64, 0.86)
			d["orb_fill_e"] = 0.36
			d["orb_fill_rot"] = Vector3(43.0, 175.0, 0.0)
			d["orb_rim_col"] = Color(0.96, 0.80, 0.52)
			d["orb_rim_e"] = 0.24
			d["orb_rim_rot"] = Vector3(-12.0, 96.0, 0.0)
		"fondor":
			d["tex"] = "res://assets/planets/fondor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.36, -0.58, -0.73).normalized()
			d["planet_ang_rad"] = 0.78
			d["planet_gain"] = 1.24
			d["planet_limb_gain"] = 0.56
			d["planet_atmo_col"] = Color(0.32, 0.78, 1.0)
			d["planet_night_city"] = 0.88
			d["ibl_planet_bounce"] = Color(0.36, 0.56, 0.84)
			d["ibl_under_col"] = Color(0.18, 0.24, 0.36)
			d["ibl_intensity"] = 0.60
			d["nebula_a"] = Color(0.03, 0.05, 0.14)
			d["nebula_b"] = Color(0.12, 0.07, 0.14)
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.96
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 0.97
			d["glow_hdr_threshold"] = 1.42
			d["glow_intensity"] = 0.48
			d["glow_strength"] = 0.92
			d["glow_bloom"] = 0.070
			d["orb_sun_col"] = Color(1.0, 0.96, 0.90)
			d["orb_sun_e"] = 4.75
			d["orb_sun_rot"] = Vector3(-26.0, 62.0, 0.0)
			d["orb_fill_col"] = Color(0.30, 0.58, 0.88)
			d["orb_fill_e"] = 0.40
			d["orb_fill_rot"] = Vector3(32.0, -142.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.72, 0.38)
			d["orb_rim_e"] = 0.26
			d["orb_rim_rot"] = Vector3(-14.0, -118.0, 0.0)
		"star_forge":
			d["tex"] = "res://assets/planets/scarif_globe.jpg"
			d["disc_r"] = 0.78
			d["planet_dir"] = Vector3(-0.42, -0.34, -0.84).normalized()
			d["planet_ang_rad"] = 0.52
			d["planet_atmo_col"] = Color(0.28, 0.88, 0.56)
			d["ibl_planet_bounce"] = Color(1.0, 0.54, 0.20)
			d["ibl_under_col"] = Color(0.86, 0.34, 0.10)
			d["ibl_intensity"] = 0.62
			d["nebula_a"] = Color(0.11, 0.03, 0.05)
			d["nebula_b"] = Color(0.20, 0.08, 0.03)
			d["orb_amb"] = 0.038
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.17
			d["grade_sat"] = 1.09
			d["glow_hdr_threshold"] = 1.44
			d["glow_intensity"] = 0.48
			d["glow_strength"] = 0.92
			d["glow_bloom"] = 0.07
			d["orb_sun_col"] = Color(1.0, 0.82, 0.52)
			d["orb_sun_e"] = 4.70
			d["orb_sun_rot"] = Vector3(-18.0, -76.0, 0.0)
			d["orb_fill_col"] = Color(1.0, 0.44, 0.14)
			d["orb_fill_e"] = 0.44
			d["orb_fill_rot"] = Vector3(20.0, -153.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.64, 0.24)
			d["orb_rim_e"] = 0.30
			d["orb_rim_rot"] = Vector3(-12.0, 102.0, 0.0)
		"geonosis_rings":
			d["tex"] = "res://assets/planets/geonosis_globe.jpg"
			d["disc_r"] = 0.50
			d["planet_dir"] = Vector3(-0.28, -0.44, -0.85).normalized()
			d["planet_ang_rad"] = 0.72
			d["planet_limb_gain"] = 0.28
			d["planet_cloud_amt"] = 0.08
			d["planet_atmo_col"] = Color(0.98, 0.64, 0.30)
			d["ibl_planet_bounce"] = Color(0.92, 0.54, 0.26)
			d["ibl_under_col"] = Color(0.56, 0.28, 0.12)
			d["ibl_intensity"] = 0.58
			d["nebula_a"] = Color(0.08, 0.05, 0.03)
			d["nebula_b"] = Color(0.14, 0.08, 0.03)
			d["nebula_strength"] = 0.56
			d["orb_amb"] = 0.035
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.17
			d["grade_sat"] = 1.07
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.90, 0.70)
			d["orb_sun_e"] = 4.50
			d["orb_sun_rot"] = Vector3(-24.0, 94.0, 0.0)
			d["orb_fill_col"] = Color(0.94, 0.52, 0.22)
			d["orb_fill_e"] = 0.38
			d["orb_fill_rot"] = Vector3(26.0, -162.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.76, 0.44)
			d["orb_rim_e"] = 0.24
			d["orb_rim_rot"] = Vector3(-12.0, -86.0, 0.0)
		"mustafar":
			d["tex"] = "res://assets/planets/sullust_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.22, -0.34, -0.91).normalized()
			d["planet_ang_rad"] = 0.56
			d["planet_atmo_col"] = Color(1.0, 0.36, 0.10)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.08, 0.025, 0.025)
			d["mid_col"] = Color(0.32, 0.095, 0.032)
			d["horizon_col"] = Color(0.84, 0.34, 0.09)
			d["ground_col"] = Color(0.14, 0.045, 0.02)
			d["cloud_lit_col"] = Color(1.0, 0.48, 0.16)
			d["cloud_shd_col"] = Color(0.10, 0.035, 0.030)
			d["sun_dir"] = Vector3(-0.32, 0.24, -0.92)
			d["sun_col"] = Color(1.0, 0.58, 0.22)
			d["sun_size"] = 0.030
			d["sun_gain"] = 3.0
			d["cloud_cover"] = 0.64
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.34
			d["mie_strength"] = 0.52
			d["sky_gain"] = 0.94
			d["surf_amb"] = 0.22
			d["surf_exp"] = 0.98
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.12
			d["fog_col"] = Color(0.42, 0.14, 0.045)
			d["fog_density"] = 0.00018
			d["fog_aerial"] = 0.44
			d["fog_sun_scatter"] = 0.14
			d["fog_energy"] = 0.82
			d["fog_height"] = -88.0
			d["fog_height_density"] = 0.0014
			d["fog_sky_affect"] = 0.06
			d["vol_fog_density"] = 0.00012
			d["vol_fog_albedo"] = Color(0.48, 0.16, 0.05)
			d["surf_sun_col"] = Color(1.0, 0.66, 0.32)
			d["surf_sun_e"] = 2.85
			d["surf_sun_rot"] = Vector3(-24.0, -38.0, 0.0)
			d["surf_fill_col"] = Color(1.0, 0.36, 0.08)
			d["surf_fill_e"] = 0.95
			d["surf_fill_rot"] = Vector3(44.0, -20.0, 0.0)
			d["ibl_under_col"] = Color(1.0, 0.32, 0.07)
			d["fog_begin"] = 220.0
			d["fog_end"] = 5200.0
		"vong_coruscant":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.18, -0.46, -0.87).normalized()
			d["planet_ang_rad"] = 0.74
			d["planet_atmo_col"] = Color(1.0, 0.42, 0.16)
			d["planet_night_city"] = 0.82
			d["ibl_planet_bounce"] = Color(0.95, 0.40, 0.16)
			d["ibl_under_col"] = Color(0.84, 0.28, 0.10)
			d["ibl_intensity"] = 0.60
			d["nebula_a"] = Color(0.10, 0.02, 0.03)
			d["nebula_b"] = Color(0.16, 0.06, 0.03)
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.17
			d["grade_sat"] = 1.09
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(1.0, 0.86, 0.64)
			d["orb_sun_e"] = 4.50
			d["orb_sun_rot"] = Vector3(-22.0, -80.0, 0.0)
			d["orb_fill_col"] = Color(0.98, 0.38, 0.14)
			d["orb_fill_e"] = 0.46
			d["orb_fill_rot"] = Vector3(27.0, 168.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.52, 0.22)
			d["orb_rim_e"] = 0.26
			d["orb_rim_rot"] = Vector3(-12.0, 100.0, 0.0)
		"starkiller_base":
			d["tex"] = ""
			d["disc_r"] = 0.82
			d["orbital_start"] = false
			d["planet_enabled"] = 0.0
			d["planet_atmo_col"] = Color(0.56, 0.76, 0.96)
			d["ibl_under_col"] = Color(0.38, 0.50, 0.66)
			d["nebula_a"] = Color(0.02, 0.05, 0.14)
			d["nebula_b"] = Color(0.04, 0.09, 0.22)
			d["haze_tint"] = Color(0.03, 0.07, 0.16)
			d["nebula_strength"] = 0.48
			# TFA Starkiller Base crisp cold alpine daylight (33823.webp): icy steel-blue zenith,
			# silver-blue alpine horizon haze, cool wintry sunlight, zero muddy grey or pink wash.
			d["zenith_col"] = Color(0.11, 0.25, 0.48)
			d["mid_col"] = Color(0.32, 0.48, 0.68)
			d["horizon_col"] = Color(0.76, 0.86, 0.96)
			d["ground_col"] = Color(0.26, 0.36, 0.50)
			d["cloud_lit_col"] = Color(0.95, 0.98, 1.0)
			d["cloud_shd_col"] = Color(0.26, 0.38, 0.54)
			d["sun_dir"] = Vector3(-0.28, 0.30, -0.91).normalized()
			d["sun_col"] = Color(0.94, 0.97, 1.0)
			d["sun_size"] = 0.019
			d["sun_gain"] = 2.05
			d["sun2_dir"] = Vector3(-0.28, 0.30, -0.91).normalized()
			d["sun2_col"] = Color(1.0, 0.42, 0.18)
			d["sun2_strength"] = 0.0
			d["cloud_cover"] = 0.60
			d["cloud_scale"] = 2.6
			d["cloud_sharpness"] = 0.48
			d["mie_strength"] = 0.30
			d["sky_gain"] = 1.04
			d["surf_amb"] = 0.20
			d["surf_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 1.08
			d["glow_hdr_threshold"] = 1.48
			d["glow_intensity"] = 0.42
			d["glow_strength"] = 0.86
			d["glow_bloom"] = 0.055
			d["starkiller_drain_t"] = 0.08
			d["fog_col"] = Color(0.58, 0.70, 0.84)
			d["fog_density"] = 0.00014
			d["fog_begin"] = 340.0
			d["fog_end"] = 6800.0
			d["fog_curve"] = 1.12
			d["fog_depth_max"] = 0.68
			d["fog_aerial"] = 0.34
			d["fog_sun_scatter"] = 0.15
			d["fog_energy"] = 0.90
			d["fog_height"] = -52.0
			d["fog_height_density"] = 0.0013
			d["fog_sky_affect"] = 0.05
			d["vol_fog_density"] = 0.00018
			d["vol_fog_albedo"] = Color(0.64, 0.76, 0.90)
			d["vol_fog_aniso"] = 0.68
			d["vol_fog_sky_affect"] = 0.04
			d["surf_sun_col"] = Color(0.92, 0.96, 1.0)
			d["surf_sun_e"] = 3.15
			d["surf_sun_rot"] = Vector3(-19.0, -28.0, 0.0)
			d["surf_fill_col"] = Color(0.36, 0.56, 0.84)
			d["surf_fill_e"] = 0.36
			d["surf_fill_rot"] = Vector3(18.0, 142.0, 0.0)
			d["surf_rim_col"] = Color(0.76, 0.88, 1.0)
			d["surf_rim_e"] = 0.34
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["orb_sun_col"] = Color(0.96, 0.97, 1.0)
			d["orb_sun_e"] = 3.25
			d["orb_sun_rot"] = Vector3(-22.0, -84.0, 0.0)
			d["orb_fill_col"] = Color(0.32, 0.52, 0.80)
			d["orb_fill_e"] = 0.30
			d["orb_rim_col"] = Color(0.70, 0.86, 1.0)
			d["orb_rim_e"] = 0.22
		"supremacy_dqar":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.34, -0.44, -0.83).normalized()
			d["planet_ang_rad"] = 0.82
			d["planet_limb_gain"] = 0.46
			d["planet_atmo_col"] = Color(0.38, 0.82, 0.64)
			d["ibl_planet_bounce"] = Color(0.30, 0.64, 0.54)
			d["ibl_under_col"] = Color(0.10, 0.22, 0.20)
			d["ibl_intensity"] = 0.56
			d["nebula_a"] = Color(0.02, 0.05, 0.12)
			d["nebula_b"] = Color(0.08, 0.03, 0.11)
			d["orb_amb"] = 0.034
			d["orb_exp"] = 0.94
			d["grade_bright"] = 0.99
			d["grade_contrast"] = 1.16
			d["grade_sat"] = 1.06
			d["glow_hdr_threshold"] = 1.46
			d["glow_intensity"] = 0.46
			d["glow_strength"] = 0.90
			d["glow_bloom"] = 0.065
			d["orb_sun_col"] = Color(0.96, 0.98, 1.0)
			d["orb_sun_e"] = 3.20
			d["orb_sun_rot"] = Vector3(-22.0, 92.0, 0.0)
			d["orb_fill_col"] = Color(0.28, 0.64, 0.56)
			d["orb_fill_e"] = 0.34
			d["orb_fill_rot"] = Vector3(26.0, -158.0, 0.0)
			d["orb_rim_col"] = Color(0.68, 0.84, 1.0)
			d["orb_rim_e"] = 0.22
			d["orb_rim_rot"] = Vector3(-12.0, -88.0, 0.0)
		"narkina_5":
			d["tex"] = "res://assets/planets/narkina_5_globe.png"
			d["disc_r"] = 0.962
			d["planet_dir"] = Vector3(0.08, -0.34, -0.94).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_atmo_col"] = Color(0.36, 0.68, 0.98)
			d["ibl_planet_bounce"] = Color(0.40, 0.62, 0.88)
			d["ibl_under_col"] = Color(0.18, 0.34, 0.54)
			d["ibl_intensity"] = 0.72
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.07, 0.29, 0.72)
			d["mid_col"] = Color(0.22, 0.50, 0.86)
			d["horizon_col"] = Color(0.60, 0.78, 0.94)
			d["ground_col"] = Color(0.14, 0.26, 0.42)
			d["cloud_lit_col"] = Color(0.99, 0.99, 1.00)
			d["cloud_shd_col"] = Color(0.32, 0.46, 0.66)
			d["sun_dir"] = Vector3(-0.36, 0.32, -0.88).normalized()
			d["sun_col"] = Color(1.0, 0.97, 0.92)
			d["sun_size"] = 0.020
			d["sun_gain"] = 1.75
			d["cloud_cover"] = 0.48
			d["cloud_scale"] = 2.1
			d["cloud_sharpness"] = 0.46
			d["mie_strength"] = 0.34
			d["sky_gain"] = 1.00
			d["surf_amb"] = 0.28
			d["surf_exp"] = 0.96
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.13
			d["grade_sat"] = 1.06
			d["glow_hdr_threshold"] = 1.44
			d["glow_intensity"] = 0.44
			d["fog_col"] = Color(0.54, 0.72, 0.89)
			d["fog_density"] = 0.00015
			d["fog_begin"] = 440.0
			d["fog_end"] = 7400.0
			d["fog_depth_max"] = 0.74
			d["fog_aerial"] = 0.35
			d["fog_sun_scatter"] = 0.14
			d["fog_energy"] = 0.88
			d["fog_height"] = -118.0
			d["fog_height_density"] = 0.00050
			d["fog_sky_affect"] = 0.07
			d["vol_fog_density"] = 0.00006
			d["vol_fog_albedo"] = Color(0.58, 0.76, 0.92)
			d["surf_sun_col"] = Color(0.99, 0.97, 0.94)
			d["surf_sun_e"] = 2.75
			d["surf_sun_rot"] = Vector3(-28.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.32, 0.56, 0.88)
			d["surf_fill_e"] = 0.66
			d["surf_fill_rot"] = Vector3(32.0, 146.0, 0.0)
			d["orb_amb"] = 0.036
			d["orb_exp"] = 0.94
			d["orb_sun_col"] = Color(0.96, 0.98, 1.0)
			d["orb_sun_e"] = 4.30
			d["orb_sun_rot"] = Vector3(-24.0, -78.0, 0.0)
		"cato_neimoidia":
			d["tex"] = "res://assets/planets/cato_neimoidia_globe.png"
			d["disc_r"] = 0.860
			d["planet_dir"] = Vector3(-0.12, -0.32, -0.94).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_atmo_col"] = Color(0.56, 0.82, 0.86)
			d["ibl_planet_bounce"] = Color(0.68, 0.78, 0.80)
			d["ibl_under_col"] = Color(0.52, 0.64, 0.68)
			d["ibl_intensity"] = 0.78
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.24, 0.42, 0.62)
			d["mid_col"] = Color(0.58, 0.68, 0.74)
			d["horizon_col"] = Color(0.90, 0.90, 0.85)
			d["ground_col"] = Color(0.84, 0.85, 0.82)
			d["cloud_lit_col"] = Color(1.00, 0.98, 0.93)
			d["cloud_shd_col"] = Color(0.50, 0.56, 0.60)
			d["sun_dir"] = Vector3(-0.34, 0.36, -0.87).normalized()
			d["sun_col"] = Color(1.00, 0.96, 0.86)
			d["sun_size"] = 0.026
			d["sun_gain"] = 1.90
			d["cloud_cover"] = 0.62
			d["cloud_scale"] = 2.0
			d["cloud_sharpness"] = 0.42
			d["mie_strength"] = 0.46
			d["sky_gain"] = 1.04
			d["surf_amb"] = 0.25
			d["surf_exp"] = 0.95
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.08
			d["glow_hdr_threshold"] = 1.40
			d["glow_intensity"] = 0.44
			d["fog_col"] = Color(0.87, 0.88, 0.84)
			d["fog_density"] = 0.00011
			d["fog_begin"] = 680.0
			d["fog_end"] = 12800.0
			d["fog_depth_max"] = 0.82
			d["fog_aerial"] = 0.44
			d["fog_sun_scatter"] = 0.28
			d["fog_energy"] = 0.96
			d["fog_height"] = -320.0
			d["fog_height_density"] = 0.00075
			d["fog_sky_affect"] = 0.14
			d["vol_fog_density"] = 0.00006
			d["vol_fog_albedo"] = Color(0.90, 0.90, 0.86)
			d["surf_sun_col"] = Color(1.00, 0.96, 0.86)
			d["surf_sun_e"] = 2.95
			d["surf_sun_rot"] = Vector3(-36.0, -30.0, 0.0)
			d["surf_fill_col"] = Color(0.84, 0.88, 0.86)
			d["surf_fill_e"] = 0.70
			d["surf_fill_rot"] = Vector3(52.0, 145.0, 0.0)
			d["orb_amb"] = 0.040
			d["orb_exp"] = 0.95
			d["orb_sun_col"] = Color(0.98, 0.98, 1.0)
			d["orb_sun_e"] = 4.20
			d["orb_sun_rot"] = Vector3(-22.0, -68.0, 0.0)
		"eadu":
			d["tex"] = "res://assets/planets/eadu_globe.png"
			d["disc_r"] = 0.860
			d["planet_dir"] = Vector3(-0.14, -0.34, -0.93).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_atmo_col"] = Color(0.24, 0.48, 0.60)
			d["ibl_planet_bounce"] = Color(0.24, 0.42, 0.52)
			d["ibl_under_col"] = Color(0.14, 0.24, 0.30)
			d["ibl_intensity"] = 0.72
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.05, 0.09, 0.14)
			d["mid_col"] = Color(0.11, 0.18, 0.24)
			d["horizon_col"] = Color(0.22, 0.32, 0.38)
			d["ground_col"] = Color(0.08, 0.11, 0.14)
			d["cloud_lit_col"] = Color(0.32, 0.44, 0.52)
			d["cloud_shd_col"] = Color(0.06, 0.09, 0.13)
			d["sun_dir"] = Vector3(-0.30, 0.26, -0.91).normalized()
			d["sun_col"] = Color(0.62, 0.80, 0.96)
			d["sun_size"] = 0.022
			d["sun_gain"] = 1.25
			d["cloud_cover"] = 0.86
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.38
			d["mie_strength"] = 0.42
			d["sky_gain"] = 0.86
			d["surf_amb"] = 0.22
			d["surf_exp"] = 0.98
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 1.06
			d["glow_hdr_threshold"] = 1.12
			d["glow_intensity"] = 0.62
			d["fog_col"] = Color(0.16, 0.24, 0.30)
			d["fog_density"] = 0.00018
			d["fog_begin"] = 360.0
			d["fog_end"] = 7800.0
			d["fog_depth_max"] = 0.88
			d["fog_aerial"] = 0.46
			d["fog_sun_scatter"] = 0.22
			d["fog_energy"] = 0.82
			d["fog_height"] = -140.0
			d["fog_height_density"] = 0.0014
			d["fog_sky_affect"] = 0.22
			d["vol_fog_density"] = 0.00012
			d["vol_fog_albedo"] = Color(0.24, 0.34, 0.42)
			d["surf_sun_col"] = Color(0.68, 0.84, 0.98)
			d["surf_sun_e"] = 2.15
			d["surf_sun_rot"] = Vector3(-34.0, -28.0, 0.0)
			d["surf_fill_col"] = Color(0.28, 0.46, 0.56)
			d["surf_fill_e"] = 0.78
			d["surf_fill_rot"] = Vector3(48.0, 148.0, 0.0)
			d["orb_amb"] = 0.045
			d["orb_exp"] = 0.96
			d["orb_sun_col"] = Color(0.84, 0.92, 1.0)
			d["orb_sun_e"] = 4.10
			d["orb_sun_rot"] = Vector3(-22.0, -64.0, 0.0)
		"lothal":
			d["tex"] = "res://assets/planets/lothal_globe.png"
			d["disc_r"] = 0.860
			d["planet_dir"] = Vector3(-0.10, -0.30, -0.95).normalized()
			d["planet_ang_rad"] = 0.66
			d["planet_atmo_col"] = Color(0.74, 0.86, 0.96)
			d["ibl_planet_bounce"] = Color(0.84, 0.78, 0.60)
			d["ibl_under_col"] = Color(0.68, 0.60, 0.40)
			d["ibl_intensity"] = 0.82
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.11, 0.34, 0.72)
			d["mid_col"] = Color(0.36, 0.60, 0.86)
			d["horizon_col"] = Color(0.76, 0.82, 0.88)
			d["ground_col"] = Color(0.56, 0.46, 0.24)
			d["cloud_lit_col"] = Color(0.98, 0.99, 1.00)
			d["cloud_shd_col"] = Color(0.42, 0.52, 0.66)
			d["sun_dir"] = Vector3(-0.42, 0.34, -0.84).normalized()
			d["sun_col"] = Color(1.00, 0.95, 0.84)
			d["sun_size"] = 0.025
			d["sun_gain"] = 2.05
			d["cloud_cover"] = 0.48
			d["cloud_scale"] = 1.85
			d["cloud_sharpness"] = 0.52
			d["mie_strength"] = 0.36
			d["sky_gain"] = 1.04
			d["surf_amb"] = 0.24
			d["surf_exp"] = 0.92
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.12
			d["glow_hdr_threshold"] = 1.42
			d["glow_intensity"] = 0.42
			d["fog_col"] = Color(0.72, 0.80, 0.88)
			d["fog_density"] = 0.000055
			d["fog_begin"] = 1480.0
			d["fog_end"] = 16800.0
			d["fog_depth_max"] = 0.56
			d["fog_aerial"] = 0.28
			d["fog_sun_scatter"] = 0.24
			d["fog_energy"] = 0.96
			d["fog_height"] = -260.0
			d["fog_height_density"] = 0.00038
			d["fog_sky_affect"] = 0.08
			d["vol_fog_density"] = 0.00003
			d["vol_fog_albedo"] = Color(0.84, 0.90, 0.96)
			d["surf_sun_col"] = Color(1.00, 0.95, 0.84)
			d["surf_sun_e"] = 3.20
			d["surf_sun_rot"] = Vector3(-30.0, -34.0, 0.0)
			d["surf_fill_col"] = Color(0.64, 0.78, 0.96)
			d["surf_fill_e"] = 0.72
			d["surf_fill_rot"] = Vector3(52.0, 144.0, 0.0)
			d["orb_amb"] = 0.042
			d["orb_exp"] = 0.95
			d["orb_sun_col"] = Color(1.0, 0.96, 0.90)
			d["orb_sun_e"] = 3.20
			d["orb_sun_rot"] = Vector3(-24.0, -68.0, 0.0)
		"dathomir":
			d["tex"] = "res://assets/planets/dathomir_globe.png"
			d["disc_r"] = 0.8336
			d["orbital_start"] = true
			d["planet_dir"] = Vector3(0.06, -0.42, -0.90).normalized()
			d["planet_ang_rad"] = 0.78
			d["planet_gain"] = 1.28
			d["planet_limb_gain"] = 0.52
			d["planet_atmo_col"] = Color(0.94, 0.20, 0.14)
			d["ibl_planet_bounce"] = Color(0.88, 0.24, 0.18)
			d["ibl_under_col"] = Color(0.62, 0.14, 0.12)
			d["ibl_intensity"] = 0.66
			d["nebula_a"] = Color(0.11, 0.02, 0.05)
			d["nebula_b"] = Color(0.03, 0.08, 0.07)
			d["haze_tint"] = Color(0.08, 0.02, 0.03)
			d["nebula_strength"] = 0.74
			d["orb_amb"] = 0.042
			d["orb_exp"] = 0.96
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 1.10
			d["glow_hdr_threshold"] = 1.34
			d["glow_intensity"] = 0.52
			d["glow_strength"] = 0.92
			d["glow_bloom"] = 0.072
			d["orb_sun_col"] = Color(1.0, 0.88, 0.78)
			d["orb_sun_e"] = 4.65
			d["orb_sun_rot"] = Vector3(-20.0, -64.0, 0.0)
			d["orb_fill_col"] = Color(0.94, 0.24, 0.18)
			d["orb_fill_e"] = 0.58
			d["orb_fill_rot"] = Vector3(36.0, 174.0, 0.0)
			d["orb_rim_col"] = Color(0.26, 0.92, 0.66)
			d["orb_rim_e"] = 0.24
			d["orb_rim_rot"] = Vector3(-12.0, 118.0, 0.0)
		"the_maw":
			d["tex"] = "res://assets/planets/the_maw_globe.png"
			d["disc_r"] = 0.84
			d["planet_enabled"] = 0.0
			d["orbital_start"] = true
			d["ibl_planet_bounce"] = Color(0.95, 0.56, 0.22)
			d["ibl_under_col"] = Color(0.22, 0.42, 0.78)
			d["ibl_intensity"] = 0.72
			d["nebula_a"] = Color(0.16, 0.07, 0.025)
			d["nebula_b"] = Color(0.035, 0.085, 0.18)
			d["haze_tint"] = Color(0.09, 0.045, 0.02)
			d["nebula_strength"] = 1.05
			d["orb_amb"] = 0.046
			d["orb_exp"] = 0.96
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.18
			d["grade_sat"] = 1.12
			d["glow_hdr_threshold"] = 1.32
			d["glow_intensity"] = 0.56
			d["glow_strength"] = 0.96
			d["glow_bloom"] = 0.080
			d["orb_sun_col"] = Color(1.0, 0.86, 0.66)
			d["orb_sun_e"] = 4.40
			d["orb_sun_rot"] = Vector3(-18.0, -52.0, 0.0)
			d["orb_fill_col"] = Color(0.36, 0.66, 1.0)
			d["orb_fill_e"] = 0.62
			d["orb_fill_rot"] = Vector3(14.0, 62.0, 0.0)
			d["orb_rim_col"] = Color(1.0, 0.54, 0.18)
			d["orb_rim_e"] = 0.34
			d["orb_rim_rot"] = Vector3(-10.0, -125.0, 0.0)
		"sinta_glacier":
			d["tex"] = ""
			d["planet_enabled"] = 0.0
			d["orbital_start"] = true
			d["nebula_a"] = Color(0.032, 0.145, 0.225)
			d["nebula_b"] = Color(0.088, 0.345, 0.440)
			d["haze_tint"] = Color(0.024, 0.118, 0.175)
			d["nebula_strength"] = 1.62
			d["ibl_planet_bounce"] = Color(0.16, 0.62, 0.78)
			d["ibl_under_col"] = Color(0.08, 0.36, 0.48)
			d["ibl_intensity"] = 0.74
			d["orb_amb"] = 0.085
			d["orb_exp"] = 0.96
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.15
			d["grade_sat"] = 1.08
			d["glow_hdr_threshold"] = 1.08
			d["glow_intensity"] = 0.68
			d["glow_strength"] = 1.06
			d["glow_bloom"] = 0.14
			d["orb_sun_col"] = Color(0.76, 0.95, 1.0)
			d["orb_sun_e"] = 3.65
			d["orb_sun_rot"] = Vector3(-22.0, -52.0, 0.0)
			d["orb_fill_col"] = Color(0.16, 0.72, 0.88)
			d["orb_fill_e"] = 0.88
			d["orb_fill_rot"] = Vector3(18.0, 148.0, 0.0)
			d["orb_rim_col"] = Color(0.32, 0.94, 1.0)
			d["orb_rim_e"] = 0.62
			d["orb_rim_rot"] = Vector3(-14.0, 174.0, 0.0)
		"exegol":
			d["tex"] = "res://assets/planets/umbara_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.0, -0.56, -0.82).normalized()
			d["planet_ang_rad"] = 0.58
			d["planet_atmo_col"] = Color(0.36, 0.50, 0.76)
			d["ibl_under_col"] = Color(0.14, 0.20, 0.30)
			d["orbital_start"] = false
			d["zenith_col"] = Color(0.05, 0.075, 0.13)
			d["mid_col"] = Color(0.11, 0.16, 0.25)
			d["horizon_col"] = Color(0.24, 0.34, 0.48)
			d["ground_col"] = Color(0.05, 0.07, 0.11)
			d["cloud_lit_col"] = Color(0.32, 0.42, 0.56)
			d["cloud_shd_col"] = Color(0.06, 0.085, 0.14)
			d["sun_dir"] = Vector3(0.0, 0.48, -0.88)
			d["sun_col"] = Color(0.76, 0.86, 1.0)
			d["sun_size"] = 0.010
			d["sun_gain"] = 0.0
			d["cloud_cover"] = 0.84
			d["cloud_scale"] = 2.4
			d["cloud_sharpness"] = 0.58
			d["mie_strength"] = 0.08
			d["sky_gain"] = 1.05
			d["surf_amb"] = 0.26
			d["surf_exp"] = 1.02
			d["grade_bright"] = 1.00
			d["grade_contrast"] = 1.17
			d["grade_sat"] = 0.88
			d["glow_hdr_threshold"] = 1.40
			d["glow_intensity"] = 0.50
			d["fog_col"] = Color(0.16, 0.23, 0.34)
			d["fog_density"] = 0.00014
			d["fog_begin"] = 340.0
			d["fog_end"] = 5200.0
			d["fog_depth_max"] = 0.54
			d["fog_aerial"] = 0.32
			d["fog_sun_scatter"] = 0.12
			d["fog_energy"] = 0.92
			d["fog_height"] = -110.0
			d["fog_height_density"] = 0.0006
			d["fog_sky_affect"] = 0.10
			d["vol_fog_density"] = 0.00012
			d["vol_fog_albedo"] = Color(0.18, 0.25, 0.36)
			d["vol_fog_aniso"] = 0.52
			d["surf_sun_col"] = Color(0.78, 0.86, 1.0)
			d["surf_sun_e"] = 2.35
			d["surf_sun_rot"] = Vector3(-32.0, 22.0, 0.0)
			d["surf_fill_col"] = Color(0.32, 0.46, 0.68)
			d["surf_fill_e"] = 0.48
			d["surf_rim_col"] = Color(0.68, 0.86, 1.0)
			d["surf_rim_e"] = 0.92
		"hangar_rebel":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(0.46, -0.18, -0.87).normalized()
			d["planet_ang_rad"] = 0.34
			d["planet_gain"] = 0.92
			d["planet_atmo_col"] = Color(0.28, 0.66, 1.0)
			d["ibl_studio_mode"] = 1.0
			d["ibl_intensity"] = 1.05
			d["ibl_under_col"] = Color(0.24, 0.22, 0.20)
			d["nebula_a"] = Color(0.03, 0.08, 0.18)
			d["nebula_b"] = Color(0.07, 0.05, 0.14)
			d["orb_amb"] = 0.26
			d["orb_exp"] = 1.02
			d["orb_sun_e"] = 2.6
			d["orb_fill_e"] = 0.42
			d["orb_rim_col"] = Color(0.86, 0.92, 1.0)
			d["orb_rim_e"] = 0.48
		"hangar_venator":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(0.32, -0.22, -0.92).normalized()
			d["planet_ang_rad"] = 0.46
			d["planet_gain"] = 1.02
			d["planet_atmo_col"] = Color(0.42, 0.64, 0.98)
			d["planet_night_city"] = 0.70
			d["ibl_studio_mode"] = 1.0
			d["ibl_intensity"] = 1.05
			d["ibl_under_col"] = Color(0.26, 0.24, 0.22)
			d["orb_amb"] = 0.26
			d["orb_exp"] = 1.02
			d["orb_sun_e"] = 2.6
			d["orb_fill_e"] = 0.42
			d["orb_rim_col"] = Color(0.88, 0.94, 1.0)
			d["orb_rim_e"] = 0.48
		"hangar_imperial":
			d["tex"] = "res://assets/planets/endor_globe.jpg"
			d["disc_r"] = 0.82
			d["planet_dir"] = Vector3(-0.42, -0.20, -0.88).normalized()
			d["planet_ang_rad"] = 0.30
			d["planet_gain"] = 0.85
			d["planet_atmo_col"] = Color(0.24, 0.56, 0.92)
			d["ibl_studio_mode"] = 1.0
			d["ibl_intensity"] = 1.05
			d["ibl_under_col"] = Color(0.18, 0.22, 0.28)
			d["nebula_a"] = Color(0.02, 0.06, 0.14)
			d["nebula_b"] = Color(0.05, 0.07, 0.16)
			d["orb_amb"] = 0.24
			d["orb_exp"] = 1.02
			d["orb_sun_e"] = 2.5
			d["orb_fill_e"] = 0.40
			d["orb_rim_col"] = Color(0.74, 0.86, 1.0)
			d["orb_rim_e"] = 0.50
		"hangar_cis":
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80
			d["planet_dir"] = Vector3(-0.36, -0.20, -0.91).normalized()
			d["planet_ang_rad"] = 0.44
			d["planet_gain"] = 0.96
			d["planet_atmo_col"] = Color(0.26, 0.68, 1.0)
			d["planet_night_city"] = 0.72
			d["ibl_studio_mode"] = 1.0
			d["ibl_intensity"] = 1.04
			d["ibl_under_col"] = Color(0.16, 0.24, 0.34)
			d["nebula_a"] = Color(0.02, 0.08, 0.18)
			d["nebula_b"] = Color(0.05, 0.06, 0.16)
			d["orb_amb"] = 0.25
			d["orb_exp"] = 1.02
			d["orb_sun_e"] = 2.55
			d["orb_fill_e"] = 0.44
			d["orb_rim_col"] = Color(0.46, 0.86, 1.0)
			d["orb_rim_e"] = 0.54
		_:
			d["tex"] = "res://assets/planets/coruscant_globe.jpg"
			d["disc_r"] = 0.80

	_apply_space_sector_profile(theater, d)

	# Global horizon law (v0.23.2): ground and fog never outshine the sky band right above the horizon.
	# It still rules space and phones; planet maps on desktop get haze in the colour of that band instead
	# (see _apply_natural_light).
	var hor_c: Color = d.get("horizon_col", Color(0.78, 0.88, 0.96)) as Color
	var sg_v: float = maxf(0.15, float(d.get("sky_gain", 0.88)))
	var hor_lum: float = maxf(0.02, hor_c.get_luminance() * sg_v)
	var fog_c: Color = d.get("fog_col", Color(0.65, 0.72, 0.80)) as Color
	var fog_e: float = float(d.get("fog_energy", 1.0))
	var fog_c_lum: float = fog_c.get_luminance()
	var max_fog_lum: float = hor_lum * 0.72
	if fog_c_lum * fog_e > max_fog_lum and fog_c_lum > 0.005:
		d["fog_energy"] = clampf(max_fog_lum / fog_c_lum, 0.22, 0.94)
	d["fog_sun_scatter"] = minf(float(d.get("fog_sun_scatter", 0.20)), 0.16)
	var gnd_c: Color = d.get("ground_col", Color(0.18, 0.24, 0.30)) as Color
	var gnd_lum: float = gnd_c.get_luminance() * sg_v
	if gnd_lum > hor_lum * 0.56 and gnd_lum > 0.01:
		var g_sc: float = (hor_lum * 0.56) / gnd_lum
		d["ground_col"] = Color(gnd_c.r * g_sc, gnd_c.g * g_sc, gnd_c.b * g_sc)
	if has_sky_volumes(theater):
		d.merge(_SkyRecipes.get_recipe(theater)["profile"] as Dictionary, true)
	_apply_natural_light(theater, d)
	return d

func _apply_space_sector_profile(theater: String, d: Dictionary) -> void:
	# Assign sector-specific baked deep-space panorama, unique sky orientation, and
	# tasteful planet-opposing celestial landmarks across all 28+ Star Wars theaters.
	var sector := "outer_rim"
	var rot_y := 0.0
	var tilt_x := 0.0
	var bg_gain := 1.05

	match theater:
		"coruscant":
			sector = "core"; rot_y = 0.25; tilt_x = 0.14; bg_gain = 0.80
		"fondor":
			sector = "core"; rot_y = 1.05; tilt_x = -0.18; bg_gain = 0.82
		"corellia":
			sector = "core"; rot_y = 2.15; tilt_x = 0.22; bg_gain = 0.78
		"hangar":
			sector = "core"; rot_y = 0.65; tilt_x = 0.08; bg_gain = 0.72
		"hangar_rebel":
			sector = "core"; rot_y = 1.80; tilt_x = -0.12; bg_gain = 0.72
		"hangar_venator":
			sector = "core"; rot_y = -0.75; tilt_x = 0.16; bg_gain = 0.72
		"hangar_imperial":
			sector = "core"; rot_y = 2.65; tilt_x = -0.10; bg_gain = 0.68
		"hangar_cis":
			sector = "core"; rot_y = -1.35; tilt_x = 0.12; bg_gain = 0.72
		"endor_executor":
			sector = "outer_rim"; rot_y = 0.06; tilt_x = 0.04; bg_gain = 0.92
		"death_star":
			sector = "outer_rim"; rot_y = -0.32; tilt_x = 0.10; bg_gain = 0.88
		"hoth_asteroids":
			sector = "outer_rim"; rot_y = 0.55; tilt_x = -0.14; bg_gain = 0.88
		"hoth":
			sector = "outer_rim"; rot_y = 0.95; tilt_x = 0.18; bg_gain = 0.84
		"atollon":
			sector = "outer_rim"; rot_y = -0.58; tilt_x = -0.10; bg_gain = 0.86
		"scarif":
			sector = "outer_rim"; rot_y = 0.42; tilt_x = 0.18; bg_gain = 0.86
		"tatooine":
			sector = "outer_rim"; rot_y = 1.45; tilt_x = -0.16; bg_gain = 0.84
		"jakku":
			sector = "outer_rim"; rot_y = 2.05; tilt_x = 0.14; bg_gain = 0.84
		"narkina_5":
			sector = "outer_rim"; rot_y = -1.15; tilt_x = 0.10; bg_gain = 0.84
		"cato_neimoidia":
			sector = "outer_rim"; rot_y = 0.82; tilt_x = -0.14; bg_gain = 0.85
		"lothal":
			sector = "outer_rim"; rot_y = 1.28; tilt_x = 0.12; bg_gain = 0.86
		"eadu":
			sector = "dark_sith"; rot_y = -0.64; tilt_x = 0.14; bg_gain = 0.84
		"dathomir":
			sector = "dark_sith"; rot_y = -2.18; tilt_x = 0.18; bg_gain = 0.92
		"bespin_day":
			sector = "outer_rim"; rot_y = 1.75; tilt_x = -0.22; bg_gain = 0.82
		"bespin_sunset":
			sector = "outer_rim"; rot_y = 1.95; tilt_x = -0.18; bg_gain = 0.82
		"naboo":
			sector = "outer_rim"; rot_y = -1.65; tilt_x = 0.15; bg_gain = 0.84
		"kamino":
			sector = "outer_rim"; rot_y = 2.45; tilt_x = -0.20; bg_gain = 0.82
		"geonosis":
			sector = "outer_rim"; rot_y = -2.10; tilt_x = 0.12; bg_gain = 0.84
		"mon_cala", "mon_calamari":
			sector = "outer_rim"; rot_y = 2.85; tilt_x = 0.08; bg_gain = 0.84
		"lucrehulk_dock":
			sector = "outer_rim"; rot_y = -0.46; tilt_x = 0.16; bg_gain = 0.88
		"exegol":
			sector = "dark_sith"; rot_y = 0.18; tilt_x = 0.10; bg_gain = 0.90
		"mustafar":
			sector = "dark_sith"; rot_y = 0.95; tilt_x = -0.14; bg_gain = 0.88
		"umbara":
			sector = "dark_sith"; rot_y = -0.82; tilt_x = 0.20; bg_gain = 0.86
		"vong_coruscant":
			sector = "dark_sith"; rot_y = 1.65; tilt_x = -0.12; bg_gain = 0.88
		"star_forge":
			sector = "dark_sith"; rot_y = -1.35; tilt_x = 0.16; bg_gain = 0.92
		"starkiller_base":
			sector = "dark_sith"; rot_y = 2.30; tilt_x = -0.18; bg_gain = 0.84
		"supremacy_dqar":
			sector = "dark_sith"; rot_y = -0.45; tilt_x = 0.14; bg_gain = 0.90
		"mandalore":
			sector = "dark_sith"; rot_y = 2.85; tilt_x = 0.12; bg_gain = 0.84
		"sullust":
			sector = "dark_sith"; rot_y = -2.20; tilt_x = -0.16; bg_gain = 0.86
		"sinta_glacier":
			sector = "ice_nebula"; rot_y = 0.15; tilt_x = 0.08; bg_gain = 0.52
		"geonosis_rings":
			sector = "amber_dust"; rot_y = 0.32; tilt_x = -0.12; bg_gain = 0.84
		"the_maw":
			sector = "amber_dust"; rot_y = -1.48; tilt_x = 0.16; bg_gain = 0.92
		_:
			sector = "outer_rim"; rot_y = 0.35; tilt_x = 0.08; bg_gain = 0.84

	d["space_sector"] = sector
	d["space_bg_tex"] = "res://assets/skyboxes/deep_space_%s.jpg" % sector
	d["space_mask_tex"] = "res://assets/skyboxes/deep_space_%s_mask.jpg" % sector
	d["space_bg_gain"] = bg_gain
	d["space_sky_rot_y"] = rot_y
	d["space_sky_tilt_x"] = tilt_x

	# 360-degree distant celestial landmarks on planet-opposing hemisphere (selected orbital theaters)
	d["far_body_type"] = 0.0
	d["far_body_dir"] = Vector3(0.42, 0.24, 0.87).normalized()
	d["far_body_ang"] = 0.072
	d["far_body_col"] = Color(0.76, 0.72, 0.66)
	d["far_body_ring_col"] = Color(0.84, 0.78, 0.68)
	d["far_body_ring_tilt"] = 0.42

	match theater:
		"fondor":
			d["far_body_type"] = 2.0
			d["far_body_dir"] = Vector3(-0.30, 0.22, 0.93).normalized()
			d["far_body_ang"] = 0.078
			d["far_body_col"] = Color(0.76, 0.72, 0.64)
			d["far_body_ring_col"] = Color(0.88, 0.81, 0.68)
			d["far_body_ring_tilt"] = 0.44
		"coruscant":
			d["far_body_type"] = 1.0
			d["far_body_dir"] = Vector3(0.40, 0.26, 0.88).normalized()
			d["far_body_ang"] = 0.066
			d["far_body_col"] = Color(0.82, 0.85, 0.90)
		"hoth_asteroids":
			d["far_body_type"] = 2.0
			d["far_body_dir"] = Vector3(-0.48, 0.24, 0.84).normalized()
			d["far_body_ang"] = 0.074
			d["far_body_col"] = Color(0.64, 0.78, 0.92)
			d["far_body_ring_col"] = Color(0.78, 0.88, 0.98)
			d["far_body_ring_tilt"] = -0.38
		"atollon":
			d["far_body_type"] = 1.0
			d["far_body_dir"] = Vector3(0.42, 0.28, 0.86).normalized()
			d["far_body_ang"] = 0.062
			d["far_body_col"] = Color(0.86, 0.74, 0.58)
		"supremacy_dqar":
			d["far_body_type"] = 1.0
			d["far_body_dir"] = Vector3(-0.38, 0.26, 0.89).normalized()
			d["far_body_ang"] = 0.066
			d["far_body_col"] = Color(0.76, 0.82, 0.88)
		"scarif":
			d["far_body_type"] = 1.0
			d["far_body_dir"] = Vector3(-0.46, 0.24, 0.85).normalized()
			d["far_body_ang"] = 0.060
			d["far_body_col"] = Color(0.76, 0.88, 0.92)
		"star_forge":
			d["far_body_type"] = 1.0
			d["far_body_dir"] = Vector3(0.48, 0.24, 0.84).normalized()
			d["far_body_ang"] = 0.084
			d["far_body_col"] = Color(0.88, 0.54, 0.34)
		"lucrehulk_dock":
			d["far_body_type"] = 2.0
			d["far_body_dir"] = Vector3(0.36, 0.26, 0.90).normalized()
			d["far_body_ang"] = 0.076
			d["far_body_col"] = Color(0.72, 0.78, 0.84)
			d["far_body_ring_col"] = Color(0.88, 0.82, 0.68)
			d["far_body_ring_tilt"] = 0.34

	# Safety check: keep distant landmark cleanly in planet-opposing hemisphere
	if float(d["far_body_type"]) > 0.5:
		var p_dir: Vector3 = (d.get("planet_dir", Vector3(0.0, -0.4, -0.9)) as Vector3).normalized()
		var fb_d: Vector3 = (d["far_body_dir"] as Vector3).normalized()
		if fb_d.dot(p_dir) > -0.25:
			d["far_body_dir"] = (-p_dir + Vector3(0.32, 0.28, 0.0)).normalized()

func is_mobile_gfx() -> bool:
	return SquadronState.is_mobile_mode()

func get_mobile_gfx_spec() -> Dictionary:
	match SquadronState.mobile_gfx_quality:
		"performance":
			# Rogue Squadron 3D ultra-fluid preset for Galaxy A14 / budget Mali & Adreno GPUs:
			# Crisp ~50% 3D resolution (native 1080p HUD), zero shadow/bloom/FXAA/raymarch overhead!
			return {
				"scale": 0.50, "min_scale": 0.36, "msaa": Viewport.MSAA_DISABLED, "fxaa": false,
				"shadows": false, "shadow_size": 512, "shadow_splits": DirectionalLight3D.SHADOW_ORTHOGONAL,
				"shadow_dist": 360.0, "shadow_blur": 0.0, "glow": false, "lut": false,
				"volumetrics": "off", "cloud_steps": 6, "bolt_lights": 0, "max_tex": 512,
			}
		"high":
			return {
				"scale": 0.78, "min_scale": 0.60, "msaa": Viewport.MSAA_DISABLED, "fxaa": true,
				"shadows": true, "shadow_size": 1024, "shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS,
				"shadow_dist": 760.0, "shadow_blur": 0.55, "glow": true, "lut": true,
				"volumetrics": "full", "cloud_steps": 10, "bolt_lights": 6, "max_tex": 1024,
			}
		_:
			return {
				"scale": 0.62, "min_scale": 0.48, "msaa": Viewport.MSAA_DISABLED, "fxaa": false,
				"shadows": true, "shadow_size": 512, "shadow_splits": DirectionalLight3D.SHADOW_ORTHOGONAL,
				"shadow_dist": 480.0, "shadow_blur": 0.35, "glow": false, "lut": true,
				"volumetrics": "lite", "cloud_steps": 6, "bolt_lights": 2, "max_tex": 768,
			}

func apply_mobile_graphics(world_env: WorldEnvironment, key_sun: DirectionalLight3D, vp: Viewport = null) -> void:
	if not is_mobile_gfx() or VRManager.is_vr_or_preview():
		return
	var spec: Dictionary = get_mobile_gfx_spec()
	var target_vp: Viewport = vp if vp != null else get_viewport()
	if target_vp != null:
		target_vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
		target_vp.scaling_3d_scale = float(spec["scale"])
		target_vp.msaa_3d = int(spec["msaa"])
		target_vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA if bool(spec.get("fxaa", false)) else Viewport.SCREEN_SPACE_AA_DISABLED
	RenderingServer.directional_shadow_atlas_set_size(int(spec["shadow_size"]), false)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		env.ssao_enabled = false
		env.ssil_enabled = false
		env.ssr_enabled = false
		env.volumetric_fog_enabled = false
		var want_glow: bool = bool(spec.get("glow", false))
		env.glow_enabled = want_glow
		if want_glow:
			env.set_glow_level(1, 0.45)
			env.set_glow_level(2, 0.85)
			env.set_glow_level(3, 0.0)
			env.set_glow_level(4, 0.0)
			env.set_glow_level(5, 0.0)
		var want_lut: bool = bool(spec.get("lut", false))
		env.adjustment_enabled = want_lut
		env.tonemap_mode = Environment.TONE_MAPPER_AGX if want_lut else Environment.TONE_MAPPER_FILMIC
		if env.sky != null and env.sky.sky_material is ShaderMaterial:
			(env.sky.sky_material as ShaderMaterial).set_shader_parameter("mobile_fast_sky", 1.0)
	if key_sun != null:
		var want_sh: bool = bool(spec.get("shadows", false))
		key_sun.shadow_enabled = want_sh
		if want_sh:
			key_sun.directional_shadow_mode = int(spec["shadow_splits"])
			key_sun.directional_shadow_max_distance = float(spec["shadow_dist"])
			key_sun.shadow_blur = float(spec["shadow_blur"])
	# Live-toggle 3D raymarched volumetric cloud/sandstorm/weather boxes when mobile preset changes
	var vol_mode: String = str(spec.get("volumetrics", "off"))
	var c_steps: int = int(spec.get("cloud_steps", 6))
	for vb in _all_volumetric_boxes:
		var wr: WeakRef = vb.get("node") as WeakRef
		if wr == null:
			continue
		var vn: Object = wr.get_ref()
		if not (vn is MeshInstance3D) or not is_instance_valid(vn):
			continue
		var vmi: MeshInstance3D = vn as MeshInstance3D
		var b_idx: int = int(vb.get("idx", 0))
		if vol_mode == "off":
			vmi.visible = false
		elif vol_mode == "lite":
			vmi.visible = (b_idx == 0)
			var vm: ShaderMaterial = vb.get("mat") as ShaderMaterial
			if vm != null:
				vm.set_shader_parameter("max_steps", c_steps)
				vm.set_shader_parameter("march_steps", c_steps)
				vm.set_shader_parameter("godray_strength", 0.0)
		else:
			vmi.visible = true
			var vm2: ShaderMaterial = vb.get("mat") as ShaderMaterial
			if vm2 != null:
				vm2.set_shader_parameter("max_steps", mini(c_steps, int(vb.get("base_steps", 10))))
				vm2.set_shader_parameter("march_steps", mini(c_steps, int(vb.get("base_steps", 10))))
				vm2.set_shader_parameter("godray_strength", float(vb.get("base_godray", 0.0)))

# The three desktop modes. Smoothing and picture size are in bf2_compositor_fx.gd, apply_viewport_quality().
func get_pc_gfx_spec() -> Dictionary:
	match SquadronState.pc_gfx_quality:
		"balanced": # PERFORMANCE
			return {
				"shadow_size": 2048,
				"shadow_filter": RenderingServer.SHADOW_QUALITY_SOFT_LOW,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS,
				"ssao": true,
				"ssao_quality": RenderingServer.ENV_SSAO_QUALITY_VERY_LOW,
				"ssil": false,
				"ssil_quality": RenderingServer.ENV_SSIL_QUALITY_LOW,
				"ssr": false,
				"ssr_steps": 24,
				"vol_fog": false,
				"space_depth_fog": false,
				"godray_shadows": false,
				"high_tier": false,
			}
		"high": # BALANCED
			return {
				"shadow_size": 4096,
				"shadow_filter": RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS,
				"ssao": true,
				"ssao_quality": RenderingServer.ENV_SSAO_QUALITY_MEDIUM,
				"ssil": true,
				"ssil_quality": RenderingServer.ENV_SSIL_QUALITY_LOW,
				"ssr": true,
				"ssr_steps": 32,
				"vol_fog": true,
				"space_depth_fog": true,
				"godray_shadows": false,
				"high_tier": true,
			}
		_: # CINEMATIC
			return {
				"shadow_size": 4096,
				"shadow_filter": RenderingServer.SHADOW_QUALITY_SOFT_MEDIUM,
				"shadow_splits": DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS,
				"ssao": true,
				"ssao_quality": RenderingServer.ENV_SSAO_QUALITY_HIGH,
				"ssil": true,
				"ssil_quality": RenderingServer.ENV_SSIL_QUALITY_HIGH,
				"ssr": true,
				"ssr_steps": 48,
				"vol_fog": true,
				"space_depth_fog": true,
				"godray_shadows": true,
				"high_tier": true,
			}

# Below this density the volumetric fog hides less than a sixth of the view after 2.4 km. That is what the
# distance haze already does, so clear-weather maps save the whole pass.
const MIN_VISIBLE_VOL_FOG: float = 0.00007

func has_visible_volumetric_fog(p: Dictionary) -> bool:
	return float(p.get("vol_fog_density", 0.0)) >= MIN_VISIBLE_VOL_FOG

func _is_space_vol_landmark(theater: String) -> bool:
	return theater.begins_with("hangar") or theater in ["fondor", "death_star", "lucrehulk_dock", "sinta_glacier", "naboo"]

func is_space_battle(theater: String) -> bool:
	return not theater.begins_with("hangar") and not is_planet_surface_theater(theater, get_theater_profile(theater))

const ROOM_FOG_FADE_S: float = 0.8

# On space maps volumetric fog belongs to rooms (tunnels, hangars). It fades in once the camera is inside, so nobody
# sees a glowing box from outside, and the whole pass is off while the camera is in open space.
func _update_room_fog(delta: float) -> void:
	if _active_world_env == null or _active_theater.begins_with("hangar") or not _is_space_vol_landmark(_active_theater):
		return
	var we: WorldEnvironment = _active_world_env.get_ref() as WorldEnvironment
	if we == null or we.environment == null:
		return
	var allowed: bool = SquadronState.pc_gfx_quality != "balanced" and not is_mobile_gfx() and not VRManager.is_vr_or_preview()
	var cam: Camera3D = get_viewport().get_camera_3d()
	var in_use: bool = false
	for n in get_tree().get_nodes_in_group("room_fog"):
		var fv: FogVolume = n as FogVolume
		var goal: float = 1.0
		if cam != null:
			var p: Vector3 = (fv.global_transform.affine_inverse() * cam.global_position).abs() - fv.size * 0.5
			goal = 1.0 if maxf(p.x, maxf(p.y, p.z)) < 0.0 else 0.0
		# (split screen has no camera in the main viewport, there the fog of every room stays on)
		var k: float = move_toward(float(fv.get_meta("fade", 0.0)), goal, delta / ROOM_FOG_FADE_S)
		fv.set_meta("fade", k)
		(fv.material as FogMaterial).density = float(fv.get_meta("room_density")) * k
		in_use = in_use or k > 0.0
	we.environment.volumetric_fog_enabled = in_use and allowed

# Pillar 2: Per-theater Frostbite GTAO/SSAO + Multi-Bounce Colored SSIL calibration
func _get_theater_gi_profile(theater_id: String, is_space_theater: bool) -> Dictionary:
	var tid: String = theater_id.strip_edges().to_lower()
	match tid:
		"death_star":
			return {"ssao_r": 2.6, "ssao_i": 2.35, "ssao_p": 1.45, "ssao_d": 0.78, "ssao_h": 0.035, "ssao_sh": 0.96, "ssil_r": 7.5, "ssil_i": 0.24, "bounce_col": Color(0.28, 0.36, 0.48), "bounce_e": 0.24}
		"fondor", "lucrehulk_dock":
			return {"ssao_r": 2.8, "ssao_i": 2.30, "ssao_p": 1.38, "ssao_d": 0.74, "ssao_h": 0.04, "ssao_sh": 0.95, "ssil_r": 8.5, "ssil_i": 0.72, "bounce_col": Color(0.32, 0.62, 0.94), "bounce_e": 0.36}
		"sinta_glacier":
			return {"ssao_r": 2.5, "ssao_i": 2.10, "ssao_p": 1.32, "ssao_d": 0.72, "ssao_h": 0.04, "ssao_sh": 0.94, "ssil_r": 9.0, "ssil_i": 0.88, "bounce_col": Color(0.24, 0.78, 0.98), "bounce_e": 0.44}
		"coruscant", "endor_executor", "supremacy_dqar", "atollon", "vong_coruscant", "dathomir", "the_maw":
			return {"ssao_r": 2.4, "ssao_i": 2.15, "ssao_p": 1.35, "ssao_d": 0.72, "ssao_h": 0.04, "ssao_sh": 0.95, "ssil_r": 8.0, "ssil_i": 0.66, "bounce_col": Color(0.92, 0.52, 0.22) if tid == "the_maw" else (Color(0.84, 0.22, 0.18) if tid == "dathomir" else (Color(0.74, 0.62, 0.46) if tid == "coruscant" else Color(0.34, 0.54, 0.82))), "bounce_e": 0.38 if tid == "the_maw" else (0.36 if tid == "dathomir" else 0.30)}
		"bespin_sunset", "bespin_day":
			return {"ssao_r": 2.2, "ssao_i": 1.95, "ssao_p": 1.28, "ssao_d": 0.68, "ssao_h": 0.045, "ssao_sh": 0.94, "ssil_r": 9.2, "ssil_i": 1.15, "bounce_col": Color(1.0, 0.56, 0.28) if tid == "bespin_sunset" else Color(0.96, 0.88, 0.72), "bounce_e": 0.54}
		"geonosis", "tatooine", "jakku", "lothal":
			return {"ssao_r": 2.4, "ssao_i": 2.10, "ssao_p": 1.35, "ssao_d": 0.70, "ssao_h": 0.045, "ssao_sh": 0.95, "ssil_r": 8.8, "ssil_i": 1.12, "bounce_col": Color(0.96, 0.62, 0.34) if tid == "geonosis" else Color(0.95, 0.80, 0.56), "bounce_e": 0.48}
		"scarif", "narkina_5", "mon_cala", "kamino", "eadu":
			return {"ssao_r": 2.3, "ssao_i": 2.05, "ssao_p": 1.32, "ssao_d": 0.70, "ssao_h": 0.045, "ssao_sh": 0.95, "ssil_r": 8.6, "ssil_i": 1.05, "bounce_col": Color(0.24, 0.82, 0.88) if tid == "scarif" else (Color(0.38, 0.66, 0.94) if tid == "narkina_5" else Color(0.32, 0.52, 0.76)), "bounce_e": 0.46}
		"cato_neimoidia":
			return {"ssao_r": 2.4, "ssao_i": 2.08, "ssao_p": 1.32, "ssao_d": 0.72, "ssao_h": 0.045, "ssao_sh": 0.95, "ssil_r": 9.0, "ssil_i": 1.14, "bounce_col": Color(0.76, 0.88, 0.86), "bounce_e": 0.52}
		"hoth", "starkiller_base":
			return {"ssao_r": 2.3, "ssao_i": 2.00, "ssao_p": 1.30, "ssao_d": 0.70, "ssao_h": 0.045, "ssao_sh": 0.95, "ssil_r": 8.8, "ssil_i": 1.18, "bounce_col": Color(0.72, 0.86, 1.0), "bounce_e": 0.52}
		"mustafar":
			return {"ssao_r": 2.5, "ssao_i": 2.25, "ssao_p": 1.40, "ssao_d": 0.74, "ssao_h": 0.04, "ssao_sh": 0.95, "ssil_r": 8.6, "ssil_i": 1.10, "bounce_col": Color(1.0, 0.36, 0.10), "bounce_e": 0.56}
		_:
			if tid.begins_with("hangar"):
				return {"ssao_r": 2.1, "ssao_i": 2.20, "ssao_p": 1.35, "ssao_d": 0.75, "ssao_h": 0.04, "ssao_sh": 0.96, "ssil_r": 8.2, "ssil_i": 1.08, "bounce_col": Color(0.46, 0.72, 0.96), "bounce_e": 0.38}
			return {"ssao_r": 2.3, "ssao_i": 2.10, "ssao_p": 1.34, "ssao_d": 0.70, "ssao_h": 0.04, "ssao_sh": 0.95, "ssil_r": 8.0, "ssil_i": 0.62 if is_space_theater else 1.00, "bounce_col": Color(0.36, 0.56, 0.84), "bounce_e": 0.34}

func _apply_theater_gi_to_env(env: Environment, theater_id: String, is_space_theater: bool, spec: Dictionary, high_tier: bool) -> void:
	if env == null:
		return
	var is_vr: bool = VRManager.is_vr_or_preview()
	var is_ultra: bool = (SquadronState.pc_gfx_quality == "ultra") and (not is_vr)
	var gp: Dictionary = _get_theater_gi_profile(theater_id, is_space_theater)
	env.ssao_enabled = (not is_vr) and bool(spec.get("ssao", true))
	if env.ssao_enabled:
		if high_tier:
			env.ssao_radius = float(gp.get("ssao_r", 2.3))
			env.ssao_intensity = float(gp.get("ssao_i", 2.15))
			env.ssao_power = float(gp.get("ssao_p", 1.35))
			env.ssao_detail = float(gp.get("ssao_d", 0.72)) if is_ultra else minf(0.62, float(gp.get("ssao_d", 0.70)))
			env.ssao_horizon = float(gp.get("ssao_h", 0.04))
			env.ssao_sharpness = float(gp.get("ssao_sh", 0.95))
		else:
			env.ssao_radius = 1.6
			env.ssao_intensity = 1.50
			env.ssao_power = 1.25
			env.ssao_detail = 0.42
			env.ssao_horizon = 0.06
			env.ssao_sharpness = 0.92
	env.ssil_enabled = (not is_vr) and bool(spec.get("ssil", true)) and (is_ultra or theater_id != "death_star")
	if env.ssil_enabled:
		var base_r: float = float(gp.get("ssil_r", 8.2))
		env.ssil_radius = base_r if is_ultra else minf(6.5, base_r * 0.80)
		env.ssil_intensity = float(gp.get("ssil_i", 0.95)) * (1.0 if is_ultra else 0.82)
		env.ssil_sharpness = 0.94
		env.ssil_normal_rejection = 0.92

func apply_theater_bounce_lights(env_parent: Node3D, theater_id: String, quality_mode: String = "ultra") -> DirectionalLight3D:
	if env_parent == null or not is_instance_valid(env_parent) or is_mobile_gfx() or VRManager.is_vr_or_preview():
		return null
	var existing: Node = env_parent.get_node_or_null("TheaterPlanetaryBounceLight")
	var bl: DirectionalLight3D = existing as DirectionalLight3D
	if bl == null:
		bl = DirectionalLight3D.new()
		bl.name = "TheaterPlanetaryBounceLight"
		bl.shadow_enabled = false
		bl.light_volumetric_fog_energy = 0.0
		env_parent.add_child(bl)
	var p: Dictionary = get_theater_profile(theater_id)
	var is_space: bool = bool(p.get("orbital_start", true)) and (not theater_id.begins_with("hangar"))
	var gp: Dictionary = _get_theater_gi_profile(theater_id, is_space)
	bl.light_color = gp.get("bounce_col", Color(0.36, 0.56, 0.84)) as Color
	var part: float = 1.0 if quality_mode == "ultra" else (0.0 if quality_mode == "balanced" else 0.78)
	var orbit_e: float = float(gp.get("bounce_e", 0.36)) * part
	var surface_e: float = orbit_e * float(p.get("surf_bounce_mul", 1.0))
	bl.set_meta("orbit_energy", orbit_e)
	bl.set_meta("surface_energy", surface_e)
	set_helper_light_energy(bl, orbit_e if bool(p.get("orbital_start", true)) else surface_e)
	# Upward planetary albedo bounce illuminating ship undersides & capital bellies
	bl.rotation_degrees = Vector3(68.0, 142.0, 0.0)
	return bl

func _compute_space_haze_color(p: Dictionary) -> Color:
	var neb_a: Color = p.get("nebula_a", Color(0.03, 0.06, 0.14)) as Color
	var neb_b: Color = p.get("nebula_b", Color(0.08, 0.06, 0.14)) as Color
	var h_tint: Color = p.get("haze_tint", Color(0.02, 0.05, 0.12)) as Color
	var p_atmo: Color = p.get("planet_atmo_col", Color(0.28, 0.62, 0.92)) as Color
	var space_haze: Color = neb_a.lerp(neb_b, 0.35).lerp(h_tint, 0.30).lerp(Color(p_atmo.r * 0.24, p_atmo.g * 0.24, p_atmo.b * 0.24), 0.28)
	var sh_lum: float = space_haze.get_luminance()
	if sh_lum > 0.135:
		var sc: float = 0.135 / sh_lum
		space_haze = Color(space_haze.r * sc, space_haze.g * sc, space_haze.b * sc)
	elif sh_lum < 0.035:
		space_haze = space_haze.lerp(Color(0.05, 0.08, 0.14), 0.55)
	return space_haze

func _wants_balanced_ssr(theater: String) -> bool:
	var t: String = theater.strip_edges().to_lower()
	return t.begins_with("hangar") or t in ["scarif", "mon_cala", "mon_calamari", "kamino", "narkina_5", "hoth", "starkiller_base", "sinta_glacier"]

func apply_pc_graphics(world_env: WorldEnvironment, key_sun: DirectionalLight3D, vp: Viewport = null) -> void:
	if is_mobile_gfx() or VRManager.is_vr_or_preview():
		return
	var spec: Dictionary = get_pc_gfx_spec()
	var target_vp: Viewport = vp if vp != null else get_viewport()
	if target_vp != null:
		if _BF2Compositor._is_environment_blocked(false): # no Vulkan: no FSR 2 and no TAA
			target_vp.msaa_3d = Viewport.MSAA_2X
			target_vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA
		else:
			_BF2Compositor.apply_viewport_quality(target_vp, SquadronState.pc_gfx_quality, not _active_theater.is_empty() and is_space_battle(_active_theater))
	RenderingServer.directional_shadow_atlas_set_size(int(spec["shadow_size"]), true)
	RenderingServer.directional_soft_shadow_filter_set_quality(int(spec["shadow_filter"]))
	RenderingServer.environment_set_ssao_quality(int(spec["ssao_quality"]), true, 0.5, 2, 50.0, 300.0)
	RenderingServer.environment_set_ssil_quality(int(spec["ssil_quality"]), true, 0.5, 4, 50.0, 300.0)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		var high_tier: bool = bool(spec.get("high_tier", true))
		var p: Dictionary = get_theater_profile(_active_theater) if not _active_theater.is_empty() else {}
		var orb_start: bool = bool(p.get("orbital_start", true))
		var is_space_theater: bool = orb_start and (not _active_theater.begins_with("hangar"))
		_apply_theater_gi_to_env(env, _active_theater, is_space_theater, spec, high_tier)
		env.ssr_enabled = bool(spec.get("ssr", true)) and (SquadronState.pc_gfx_quality != "high" or _active_theater.is_empty() or _wants_balanced_ssr(_active_theater))
		env.ssr_max_steps = int(spec.get("ssr_steps", 48))
		var want_vf: bool = bool(spec.get("vol_fog", true)) and (SquadronState.pc_gfx_quality != "high" or not has_sky_volumes(_active_theater))
		if not want_vf:
			env.volumetric_fog_enabled = false
		elif not _active_theater.is_empty():
			if orb_start:
				env.volumetric_fog_enabled = _active_theater.begins_with("hangar")
			else:
				env.volumetric_fog_enabled = has_visible_volumetric_fog(p)
		if is_space_theater:
			env.fog_enabled = bool(spec.get("space_depth_fog", true))
	if key_sun != null:
		key_sun.shadow_enabled = true
		key_sun.directional_shadow_mode = int(spec["shadow_splits"])
		key_sun.directional_shadow_blend_splits = true

func attach_bf2_interior_lighting(parent: Node3D, local_center: Vector3, box_size: Vector3, cfg: Dictionary = {}) -> Node3D:
	if is_mobile_gfx() or parent == null:
		return null
	var node_name: String = str(cfg.get("node_name", "BF2InteriorLighting"))
	var existing: Node = parent.get_node_or_null(node_name)
	if existing is Node3D and is_instance_valid(existing):
		return existing as Node3D

	var root := Node3D.new()
	root.name = node_name
	root.position = local_center
	parent.add_child(root)

	# 1. Box-projected interior ReflectionProbe blocks outer bright skybox from leaking through steel walls
	var probe := ReflectionProbe.new()
	probe.name = "InteriorReflectionProbe"
	probe.box_projection = true
	probe.interior = true
	probe.ambient_mode = ReflectionProbe.AMBIENT_COLOR
	probe.ambient_color = cfg.get("ambient_color", Color(0.06, 0.08, 0.11)) as Color
	probe.ambient_color_energy = float(cfg.get("ambient_energy", 0.74))
	probe.intensity = float(cfg.get("probe_intensity", 0.88))
	probe.size = box_size
	probe.blend_distance = float(cfg.get("blend_distance", 12.0))
	probe.max_distance = float(cfg.get("max_distance", 450.0))
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	probe.enable_shadows = bool(cfg.get("probe_shadows", false))
	root.add_child(probe)

	# 2. Local FogVolume for confined Frostbite interior atmosphere (Desktop Ultra/High non-VR)
	var pc_spec: Dictionary = get_pc_gfx_spec()
	var is_vr: bool = VRManager.is_vr_or_preview()
	var room_density: float = float(cfg.get("fog_density", 0.0085))
	if (not is_vr) and bool(pc_spec.get("vol_fog", true)) and room_density > 0.0:
		var fv := FogVolume.new()
		fv.name = "InteriorFogVolume"
		fv.add_to_group("room_fog")
		fv.set_meta("room_density", room_density)
		fv.shape = RenderingServer.FOG_VOLUME_SHAPE_BOX
		fv.size = box_size * float(cfg.get("fog_scale", 0.96))
		var fmat := FogMaterial.new()
		fmat.density = room_density
		fmat.albedo = cfg.get("fog_albedo", Color(0.58, 0.72, 0.88)) as Color
		fmat.emission = cfg.get("fog_emission", Color(0.0, 0.0, 0.0)) as Color
		fmat.height_falloff = float(cfg.get("fog_height_falloff", 0.0))
		fmat.edge_fade = float(cfg.get("fog_edge_fade", 0.35))
		fv.material = fmat
		root.add_child(fv)

	# 3. Optional volumetric god-ray SpotLight3Ds pouring through viewport bays & skylight chimneys
	var allow_spot_sh: bool = (not is_vr) and bool(pc_spec.get("godray_shadows", false))
	var godrays: Array = cfg.get("godrays", []) as Array
	for gi in range(godrays.size()):
		if not (godrays[gi] is Dictionary):
			continue
		var gr: Dictionary = godrays[gi] as Dictionary
		var sp := SpotLight3D.new()
		sp.name = str(gr.get("name", "BF2GodraySpot_%d" % gi))
		var sp_pos: Vector3 = gr.get("pos", Vector3.ZERO) as Vector3
		if gr.has("target"):
			var tgt: Vector3 = gr["target"] as Vector3
			var dir_v: Vector3 = tgt - sp_pos
			if dir_v.length_squared() > 0.0001:
				dir_v = dir_v.normalized()
				var up_v: Vector3 = Vector3.FORWARD if absf(dir_v.dot(Vector3.UP)) > 0.96 else Vector3.UP
				sp.transform = Transform3D(Basis.looking_at(dir_v, up_v), sp_pos)
			else:
				sp.position = sp_pos
		else:
			sp.position = sp_pos
			if gr.has("rot_deg"):
				sp.rotation_degrees = gr["rot_deg"] as Vector3
		sp.light_color = gr.get("color", Color(0.76, 0.88, 1.0)) as Color
		sp.light_energy = float(gr.get("energy", 12.0))
		sp.light_volumetric_fog_energy = float(gr.get("vol_energy", 7.2))
		sp.spot_range = float(gr.get("range", 150.0))
		sp.spot_angle = float(gr.get("angle", 30.0))
		sp.spot_attenuation = float(gr.get("attenuation", 1.15))
		sp.spot_angle_attenuation = float(gr.get("angle_attenuation", 1.20))
		sp.shadow_enabled = allow_spot_sh and bool(gr.get("shadows", true))
		if sp.shadow_enabled:
			sp.shadow_reverse_cull_face = true
			sp.shadow_bias = 0.08
			sp.shadow_normal_bias = 1.8
			sp.shadow_blur = 1.8
		root.add_child(sp)

	# 4. Optional warm/cool interior accent OmniLight3Ds (e.g. copper reactor coils)
	var accents: Array = cfg.get("accents", []) as Array
	for ai in range(accents.size()):
		if not (accents[ai] is Dictionary):
			continue
		var ac: Dictionary = accents[ai] as Dictionary
		var ol := OmniLight3D.new()
		ol.name = str(ac.get("name", "BF2AccentOmni_%d" % ai))
		ol.position = ac.get("pos", Vector3.ZERO) as Vector3
		ol.light_color = ac.get("color", Color(1.0, 0.52, 0.18)) as Color
		ol.light_energy = float(ac.get("energy", 10.0))
		ol.omni_range = float(ac.get("range", 105.0))
		ol.light_volumetric_fog_energy = float(ac.get("vol_energy", 1.8))
		ol.shadow_enabled = false
		root.add_child(ol)

	return root

func _attach_sinta_glacier_interior_if_needed(world_env: WorldEnvironment, theater: String, is_mob: bool) -> void:
	if world_env == null:
		return
	var parent_n: Node = world_env.get_parent()
	if not (parent_n is Node3D):
		return
	var p3d: Node3D = parent_n as Node3D
	var existing: Node = p3d.get_node_or_null("BF2InteriorLighting_SintaGlacier")
	if theater != "sinta_glacier" or is_mob:
		if existing != null and is_instance_valid(existing):
			existing.queue_free()
		return
	if existing != null and is_instance_valid(existing):
		return
	attach_bf2_interior_lighting(p3d, Vector3(0.0, 110.0, -5600.0), Vector3(1100.0, 480.0, 7800.0), {
		"node_name": "BF2InteriorLighting_SintaGlacier",
		"ambient_color": Color(0.08, 0.24, 0.30),
		"ambient_energy": 0.85,
		"probe_intensity": 0.90,
		"blend_distance": 32.0,
		"max_distance": 1200.0,
		"fog_density": 0.0065,
		"fog_albedo": Color(0.45, 0.88, 1.0),
		"fog_emission": Color(0.06, 0.18, 0.24),
		"fog_edge_fade": 0.10,
		"godrays": [
			{
				"name": "SintaAtriumSkylightSpot0",
				"pos": Vector3(-220.0, 350.0, -140.0),
				"target": Vector3(-120.0, -160.0, 20.0),
				"color": Color(0.56, 0.94, 1.0),
				"energy": 18.0,
				"vol_energy": 8.0,
				"range": 720.0,
				"angle": 34.0,
				"shadows": false,
			},
			{
				"name": "SintaAtriumSkylightSpot1",
				"pos": Vector3(240.0, 340.0, -60.0),
				"target": Vector3(140.0, -160.0, 60.0),
				"color": Color(0.48, 0.92, 1.0),
				"energy": 16.0,
				"vol_energy": 7.5,
				"range": 720.0,
				"angle": 32.0,
				"shadows": false,
			},
		],
	})

# Low suns throw long shadows: ridges and wrecks need them out to a few kilometres.
func get_surface_shadow_distance() -> float:
	if VRManager.is_vr_or_preview():
		return 1600.0
	return 2400.0 if SquadronState.pc_gfx_quality == "balanced" else 4000.0

# The three near cascades end at fixed distances, so a longer range does not cost sharpness around the ship.
func set_sun_shadow_range(sun: DirectionalLight3D, max_distance: float) -> void:
	sun.directional_shadow_max_distance = max_distance
	sun.directional_shadow_split_1 = 66.0 / max_distance
	sun.directional_shadow_split_2 = 280.0 / max_distance
	sun.directional_shadow_split_3 = 1000.0 / max_distance

const AGX_CONTRAST_DEFAULT: float = 1.25

func set_agx_contrast(env: Environment, value: float) -> void:
	if "tonemap_agx_contrast" in env:
		env.set("tonemap_agx_contrast", value)

# A directional light costs GPU time on every pixel even at energy zero, so an unused one is switched off.
func set_helper_light_energy(light: DirectionalLight3D, energy: float) -> void:
	light.light_energy = energy
	light.visible = energy > 0.004

func apply_theater(world_env: WorldEnvironment, key_sun: DirectionalLight3D, fill_light: DirectionalLight3D, theater: String) -> void:
	# Quality and VR switches run this again in the middle of a battle, and its cloud boxes stay registered then
	var again: bool = world_env != null and theater == _active_theater and _active_world_env != null and _active_world_env.get_ref() == world_env
	_current_theater_id = theater
	_active_theater = theater
	_active_world_env = weakref(world_env) if world_env != null else null
	_storm_pulse_t = 0.0
	_ext_storm_flash_hold = 0.0
	if not again:
		clear_active_cloud_fields()
	var p: Dictionary = get_theater_profile(theater)
	var orb_start: bool = bool(p.get("orbital_start", true))
	var atmo_b: float = 0.0 if orb_start else 1.0
	var is_mob: bool = is_mobile_gfx()

	var env := Environment.new()
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = float(p["orb_exp"] if orb_start else p["surf_exp"])
	env.adjustment_enabled = true
	env.adjustment_brightness = float(p.get("grade_bright", 0.99))
	env.adjustment_contrast = float(p.get("grade_contrast", 1.09))
	if not orb_start and p.has("surf_contrast"):
		# Contrast comes from the film curve here, a linear stretch would crush the shade to black.
		env.adjustment_contrast = float(p["surf_contrast"])
		set_agx_contrast(env, float(p.get("surf_agx_contrast", AGX_CONTRAST_DEFAULT)))
	env.adjustment_saturation = float(p.get("orb_sat", p.get("grade_sat", 1.08)) if orb_start else p.get("grade_sat", 1.08))
	var lut_id: String = str(p.get("lut_id", get_lut_id_for_theater(theater)))
	var lut: ImageTexture3D = get_cinema_lut(lut_id)
	if lut != null:
		env.adjustment_color_correction = lut

	env.glow_enabled = true
	env.glow_normalized = true
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_hdr_threshold = float(p.get("glow_hdr_threshold", 1.68))
	env.glow_intensity = float(p.get("glow_intensity", 0.36))
	env.glow_strength = float(p.get("glow_strength", 0.82))
	env.glow_bloom = float(p.get("glow_bloom", 0.05))
	env.set_glow_level(0, 0.0)
	env.set_glow_level(1, 0.50)
	env.set_glow_level(2, 0.95)
	env.set_glow_level(3, 0.72)
	env.set_glow_level(4, 0.0 if is_mob else 0.40)
	env.set_glow_level(5, 0.0 if is_mob else 0.18)

	var is_space_theater: bool = orb_start and (not theater.begins_with("hangar"))
	var is_vr: bool = VRManager.is_vr_or_preview()
	var pc_spec: Dictionary = get_pc_gfx_spec()
	var pc_high_tier: bool = (not is_mob) and bool(pc_spec.get("high_tier", true))
	if not is_mob and not is_vr:
		RenderingServer.directional_shadow_atlas_set_size(int(pc_spec["shadow_size"]), true)

	if is_mob:
		env.ssao_enabled = false
		env.ssil_enabled = false
	else:
		_apply_theater_gi_to_env(env, theater, is_space_theater, pc_spec, pc_high_tier)
	env.ssr_enabled = (not is_mob) and bool(pc_spec.get("ssr", true))
	env.ssr_max_steps = int(pc_spec.get("ssr_steps", 48))
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_color = Color(0.015, 0.022, 0.036) if is_space_theater else (p.get("surf_amb_col", Color(0.10, 0.12, 0.16)) as Color)
	env.ambient_light_sky_contribution = 0.82 if is_space_theater else float(p.get("surf_amb_sky", 1.0))
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ambient_light_energy = float(p["orb_amb"] if orb_start else p["surf_amb"])

	if orb_start:
		var space_haze: Color = _compute_space_haze_color(p)
		if is_space_theater and (not is_mob) and bool(pc_spec.get("space_depth_fog", true)):
			# Battlefront II space battle tactical depth haze: 0% sky impact, crisp far capital ship scale!
			env.fog_enabled = true
			env.fog_mode = Environment.FOG_MODE_DEPTH
			env.fog_light_color = space_haze
			env.fog_light_energy = 0.85
			env.fog_sun_scatter = 0.08
			env.fog_depth_begin = 680.0
			env.fog_depth_end = 5200.0
			env.fog_depth_curve = 1.25
			env.fog_density = 0.34 if theater in ["fondor", "death_star", "sinta_glacier"] else 0.24
			env.fog_aerial_perspective = 0.12
			env.fog_height = -10000.0
			env.fog_height_density = 0.0
			env.fog_sky_affect = 0.0
		else:
			env.fog_enabled = false
		if (not is_mob) and (not is_vr) and bool(pc_spec.get("vol_fog", true)):
			if theater.begins_with("hangar"):
				env.volumetric_fog_enabled = true
				env.volumetric_fog_density = 0.0022
				env.volumetric_fog_albedo = Color(0.68, 0.80, 0.96)
				env.volumetric_fog_anisotropy = 0.65
				env.volumetric_fog_length = 80.0
				env.volumetric_fog_sky_affect = 0.08
			elif _is_space_vol_landmark(theater):
				# Exact zero global density keeps outer space 100% pitch-black crisp while
				# sky_affect = 1.0 lets local interior FogVolumes haze over open tunnel exits
				# and side viewports seamlessly (zero hard black skybox hexagon cutout!).
				# _update_room_fog() switches the pass on while the camera is in a room.
				env.volumetric_fog_enabled = false
				env.volumetric_fog_density = 0.0
				env.volumetric_fog_albedo = space_haze.lerp(Color(0.50, 0.66, 0.84), 0.45)
				env.volumetric_fog_anisotropy = 0.72
				env.volumetric_fog_length = 950.0
				env.volumetric_fog_detail_spread = 2.0
				env.volumetric_fog_sky_affect = 1.0
				env.volumetric_fog_ambient_inject = 0.0
			else:
				env.volumetric_fog_enabled = false
		else:
			env.volumetric_fog_enabled = false
	else:
		# FOG_MODE_DEPTH with fog_depth_begin >= 115m guarantees 0.0% fog washout on player fighter (12-28m)
		env.fog_enabled = true
		env.fog_mode = Environment.FOG_MODE_DEPTH
		env.fog_light_color = p["fog_col"] as Color
		env.fog_light_energy = float(p.get("fog_energy", 1.12))
		env.fog_sun_scatter = float(p.get("fog_sun_scatter", 0.42))
		env.fog_depth_begin = float(p.get("fog_begin", 115.0))
		env.fog_depth_end = float(p.get("fog_end", 3200.0))
		env.fog_depth_curve = float(p.get("fog_curve", 1.15))
		env.fog_density = float(p.get("fog_depth_max", 0.80))
		env.fog_aerial_perspective = float(p.get("fog_aerial", 0.36))
		env.fog_height = float(p.get("fog_height", -55.0))
		env.fog_height_density = float(p.get("fog_height_density", 0.0014))
		env.fog_sky_affect = float(p.get("fog_sky_affect", 0.08))
		if (not is_mob) and (not is_vr) and bool(pc_spec.get("vol_fog", true)):
			var vf_d: float = maxf(float(p.get("vol_fog_density", 0.0)), 0.00018)
			env.volumetric_fog_enabled = has_visible_volumetric_fog(p)
			env.volumetric_fog_density = vf_d
			env.volumetric_fog_albedo = p.get("vol_fog_albedo", p["fog_col"]) as Color
			env.volumetric_fog_anisotropy = maxf(float(p.get("vol_fog_aniso", 0.68)), 0.68)
			env.volumetric_fog_detail_spread = 3.0
			env.volumetric_fog_length = 2400.0
			env.volumetric_fog_sky_affect = minf(float(p.get("vol_fog_sky_affect", 0.05)), 0.05)
		else:
			env.volumetric_fog_enabled = false

	key_sun.shadow_enabled = true
	if is_mob:
		var mspec: Dictionary = get_mobile_gfx_spec()
		key_sun.directional_shadow_mode = int(mspec["shadow_splits"])
		key_sun.directional_shadow_max_distance = float(mspec["shadow_dist"])
		key_sun.shadow_blur = float(mspec["shadow_blur"])
		key_sun.shadow_normal_bias = 1.6
	else:
		key_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
		key_sun.directional_shadow_blend_splits = true
		if is_space_theater:
			key_sun.directional_shadow_max_distance = 2600.0 if theater == "death_star" else 2400.0
			key_sun.directional_shadow_split_1 = 0.032
			key_sun.directional_shadow_split_2 = 0.14
			key_sun.directional_shadow_split_3 = 0.42
			key_sun.shadow_blur = 0.24
			key_sun.shadow_bias = 0.022
			key_sun.shadow_normal_bias = 0.48 if theater == "death_star" else 0.52
			key_sun.light_volumetric_fog_energy = 0.45
		else:
			set_sun_shadow_range(key_sun, get_surface_shadow_distance())
			key_sun.shadow_blur = 0.72
			key_sun.shadow_bias = 0.026
			key_sun.shadow_normal_bias = 0.68
			key_sun.light_volumetric_fog_energy = 1.15
	var sun_rot: Vector3 = (p["orb_sun_rot"] if orb_start else p["surf_sun_rot"]) as Vector3
	var space_sun_v: Vector3 = (Basis.from_euler(Vector3(deg_to_rad(sun_rot.x), deg_to_rad(sun_rot.y), deg_to_rad(sun_rot.z))) * Vector3(0.0, 0.0, 1.0)).normalized()
	key_sun.light_color = (p["orb_sun_col"] if orb_start else p["surf_sun_col"]) as Color
	key_sun.light_energy = float(p["orb_sun_e"] if orb_start else p["surf_sun_e"]) * (1.0 if is_mob else 1.08)
	key_sun.rotation_degrees = sun_rot

	fill_light.shadow_enabled = false
	fill_light.light_volumetric_fog_energy = 0.0
	fill_light.light_specular = 1.0 if orb_start else float(p.get("surf_fill_shine", 1.0))
	fill_light.light_color = (p["orb_fill_col"] if orb_start else p["surf_fill_col"]) as Color
	var fill_contrast_mul: float = 1.0 if is_mob else (0.72 if orb_start else 0.82)
	set_helper_light_energy(fill_light, float(p["orb_fill_e"] if orb_start else p["surf_fill_e"]) * fill_contrast_mul)
	var fill_rot_def: Vector3 = Vector3(24.0, 128.0, 0.0) if orb_start else Vector3(16.0, 134.0, 0.0)
	var fill_rot: Vector3 = (p.get("orb_fill_rot", fill_rot_def) if orb_start else p.get("surf_fill_rot", fill_rot_def)) as Vector3
	fill_light.rotation_degrees = fill_rot

	# 3rd CinemaRimLight sibling (shadows disabled, ~150 deg opposed to key_sun for crisp BF2 silhouettes)
	var sun_parent: Node = key_sun.get_parent()
	if sun_parent != null:
		var rim_light: DirectionalLight3D = sun_parent.get_node_or_null("CinemaRimLight") as DirectionalLight3D
		if rim_light == null:
			rim_light = DirectionalLight3D.new()
			rim_light.name = "CinemaRimLight"
			sun_parent.add_child(rim_light)
		rim_light.shadow_enabled = false
		rim_light.light_bake_mode = Light3D.BAKE_DISABLED
		rim_light.light_volumetric_fog_energy = 0.0
		rim_light.light_specular = 1.0 if is_space_theater else 0.85
		rim_light.light_color = (p.get("orb_rim_col", Color(0.62, 0.82, 1.0)) if orb_start else p.get("surf_rim_col", Color(0.84, 0.90, 1.0))) as Color
		var rim_contrast_mul: float = 1.0 if is_mob else (0.78 if is_space_theater else 1.0)
		set_helper_light_energy(rim_light, float(p.get("orb_rim_e", 0.22) if orb_start else p.get("surf_rim_e", 0.44)) * rim_contrast_mul)
		var rim_rot_def := Vector3(-18.0, wrapf(sun_rot.y + 150.0, -180.0, 180.0), 0.0)
		var rim_rot: Vector3 = (p.get("orb_rim_rot", rim_rot_def) if orb_start else p.get("surf_rim_rot", rim_rot_def)) as Vector3
		rim_light.rotation_degrees = rim_rot

	var sky := Sky.new()
	var sm := ShaderMaterial.new()
	sm.shader = _unified_sky_shader
	sm.set_shader_parameter("mobile_fast_sky", 1.0 if is_mob else 0.0)
	sm.set_shader_parameter("nebula_a", p["nebula_a"])
	sm.set_shader_parameter("nebula_b", p["nebula_b"])
	sm.set_shader_parameter("haze_tint", p["haze_tint"])
	sm.set_shader_parameter("nebula_strength", float(p["nebula_strength"]))

	var bg_path: String = str(p.get("space_bg_tex", ""))
	var mask_path: String = str(p.get("space_mask_tex", ""))
	var bg_tex: Texture2D = _load_tex(bg_path) if not bg_path.is_empty() else null
	var mask_tex: Texture2D = _load_tex(mask_path) if (not is_mob and not mask_path.is_empty()) else null
	if bg_tex != null:
		sm.set_shader_parameter("space_bg_tex", bg_tex)
		if mask_tex != null:
			sm.set_shader_parameter("space_mask_tex", mask_tex)
		sm.set_shader_parameter("space_bg_enabled", 1.0)
	else:
		sm.set_shader_parameter("space_bg_enabled", 0.0)
	sm.set_shader_parameter("space_bg_gain", float(p.get("space_bg_gain", 1.05)))
	sm.set_shader_parameter("space_sky_rot_y", float(p.get("space_sky_rot_y", 0.0)))
	sm.set_shader_parameter("space_sky_tilt_x", float(p.get("space_sky_tilt_x", 0.0)))

	sm.set_shader_parameter("far_body_type", float(p.get("far_body_type", 0.0)))
	sm.set_shader_parameter("far_body_dir", p.get("far_body_dir", Vector3(0.42, 0.24, 0.87)))
	sm.set_shader_parameter("far_body_ang", float(p.get("far_body_ang", 0.072)))
	sm.set_shader_parameter("far_body_col", p.get("far_body_col", Color(0.76, 0.72, 0.66)))
	sm.set_shader_parameter("far_body_ring_col", p.get("far_body_ring_col", Color(0.84, 0.78, 0.68)))
	sm.set_shader_parameter("far_body_ring_tilt", float(p.get("far_body_ring_tilt", 0.42)))

	var ptex: Texture2D = _load_tex(str(p["tex"]))
	if ptex != null and float(p.get("planet_enabled", 1.0)) > 0.5:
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
	sm.set_shader_parameter("planet_cloud_amt", float(p.get("planet_cloud_amt", 0.36)))
	sm.set_shader_parameter("planet_night_city", float(p.get("planet_night_city", 0.0)))
	sm.set_shader_parameter("space_sun_dir", space_sun_v)
	sm.set_shader_parameter("space_sun_col", p["orb_sun_col"])
	sm.set_shader_parameter("space_sun_gain", 0.0 if theater.begins_with("hangar") else 1.0)
	sm.set_shader_parameter("planet_shield_strength", float(p["planet_shield"]))

	# Orbital + Hangar Studio AT_CUBEMAP_PASS IBL uniforms
	var is_hangar: bool = theater.begins_with("hangar")
	sm.set_shader_parameter("ibl_planet_bounce", p.get("ibl_planet_bounce", Color(0.42, 0.56, 0.78)))
	sm.set_shader_parameter("ibl_under_col", p.get("ibl_under_col", Color(0.08, 0.10, 0.14)))
	sm.set_shader_parameter("ibl_intensity", float(p.get("ibl_intensity", 1.0 if orb_start else 0.45)))
	sm.set_shader_parameter("ibl_studio_mode", 1.0 if is_hangar else float(p.get("ibl_studio_mode", 0.0)))
	sm.set_shader_parameter("storm_flash_col", Color(0.42, 0.68, 1.0))
	sm.set_shader_parameter("storm_flash_dir", Vector3(0.25, 0.32, -0.91).normalized())
	sm.set_shader_parameter("storm_flash_strength", 0.0)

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

	var stex_path: String = get_sky_panorama(theater)
	var stex: Texture2D = _load_tex(stex_path) if not stex_path.is_empty() else null
	if stex != null:
		sm.set_shader_parameter("atmo_sky_tex", stex)
		sm.set_shader_parameter("atmo_sky_tex_enabled", 1.0)
		sm.set_shader_parameter("atmo_sky_tex_lod", 5.5 if (has_sky_volumes(theater) and not is_mobile_gfx()) else 0.0)
	else:
		sm.set_shader_parameter("atmo_sky_tex_enabled", 0.0)
		sm.set_shader_parameter("atmo_sky_tex_lod", 0.0)

	sm.set_shader_parameter("atmo_blend", atmo_b)
	sm.set_shader_parameter("cloud_veil", 0.0)
	sm.set_shader_parameter("strat_limb_amt", 0.0)
	sm.set_shader_parameter("cloud_horizon_veil", 0.0)
	sm.set_shader_parameter("reentry_sky_glow", 0.0)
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
	sm.set_shader_parameter("cloud_cover", 0.0 if has_sky_volumes(theater) else float(p["cloud_cover"]))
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
	sm.set_shader_parameter("starkiller_dark_t", float(p.get("starkiller_drain_t", 0.0)))

	sky.sky_material = sm
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	world_env.environment = env
	_attach_sinta_glacier_interior_if_needed(world_env, theater, is_mob)
	if world_env.get_parent() != null and not is_hangar:
		ensure_panavision_vignette(world_env.get_parent())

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

# Haze over Starkiller follows the sky band at the horizon from daylight through dusk into the polar night.
# The dusk and night colours are the linear constants of the sky shader (twi_* and ngt_*).
func _apply_starkiller_haze(env: Environment, t: float, sky_gain: float, sun_gain: float, mie: float, key_energy: float) -> void:
	var p: Dictionary = get_theater_profile("starkiller_base")
	var t_twi: float = _smoothstep_scalar(0.0, 0.52, t)
	var t_ngt: float = _smoothstep_scalar(0.46, 1.0, t)
	var zenith: Color = _mix_rgb(_mix_rgb((p["zenith_col"] as Color).srgb_to_linear(), Color(0.032, 0.065, 0.145), t_twi), Color(0.004, 0.007, 0.018), t_ngt)
	var mid: Color = _mix_rgb(_mix_rgb((p["mid_col"] as Color).srgb_to_linear(), Color(0.11, 0.20, 0.34), t_twi), Color(0.010, 0.016, 0.034), t_ngt)
	var horizon: Color = _mix_rgb(_mix_rgb((p["horizon_col"] as Color).srgb_to_linear(), Color(0.32, 0.44, 0.58), t_twi), Color(0.024, 0.034, 0.056), t_ngt)
	var band: Color = _procedural_horizon_linear(zenith, mid, horizon, sun_gain * (1.0 - _smoothstep_scalar(0.35, 0.96, t)))
	var haze: Dictionary = {}
	_set_haze_color(haze, Color(band.r * sky_gain, band.g * sky_gain, band.b * sky_gain))
	env.fog_light_color = haze["fog_col"] as Color
	env.fog_light_energy = float(haze["fog_energy"])
	env.fog_depth_begin = float(p["fog_begin"])
	env.fog_depth_end = float(p["fog_end"])
	env.fog_depth_curve = float(p["fog_curve"])
	env.fog_density = float(p["fog_depth_max"])
	env.fog_aerial_perspective = 0.0
	env.fog_height_density = 0.0
	var glow: float = mie * (1.0 - _smoothstep_scalar(0.50, 0.98, t) * 0.88) * sky_gain * 0.85
	env.fog_sun_scatter = clampf(glow / maxf(0.01, key_energy * PI), 0.0, 0.16)

func apply_starkiller_drain(world_env: WorldEnvironment, key_sun: DirectionalLight3D, fill_light: DirectionalLight3D, drain_t: float) -> void:
	# Three-act TFA Starkiller Base solar-drain progression:
	# 1) 0.00..0.30: Crisp cold alpine daylight (icy steel-blue sky, silver-blue haze, crisp snow contrast)
	# 2) 0.35..0.70: Dying-star crimson-amber twilight (burning low sun, deep polar indigo zenith, glowing vol fog)
	# 3) 0.70..1.00: Starry polar night (full starfield in sapphire-black zenith, cobalt-silver moonlight ridges)
	var t: float = clampf(drain_t, 0.0, 1.0)
	var twi_k: float = _smoothstep_scalar(0.28, 0.54, t)
	var ngt_k: float = _smoothstep_scalar(0.62, 0.92, t)
	var twi_peak: float = _smoothstep_scalar(0.28, 0.52, t) * (1.0 - _smoothstep_scalar(0.62, 0.88, t))
	var day_boost_k: float = _smoothstep_scalar(0.06, 0.28, t) * (1.0 - _smoothstep_scalar(0.30, 0.52, t))
	var drain_sun_dir: Vector3 = Vector3(-0.28, 0.30, -0.91).normalized()
	var natural: bool = not is_mobile_gfx()
	var light_plan: Dictionary = NATURAL_LIGHT["starkiller_base"] as Dictionary
	var cur_key_e: float = lerpf(lerpf(3.15, 1.85, twi_k), 0.44, ngt_k) * float(light_plan.get("key", 1.0))
	var cur_sky_gain: float = lerpf(lerpf(1.04, 0.96, twi_k), 0.94, ngt_k) + day_boost_k * 0.18
	var cur_sun_gain: float = lerpf(lerpf(2.05, 1.25, twi_k), 0.35, ngt_k)
	var cur_mie: float = lerpf(lerpf(0.30, 0.44, twi_k), 0.12, ngt_k)
	if world_env != null and world_env.environment != null:
		var env: Environment = world_env.environment
		if env.sky != null:
			var sm: ShaderMaterial = env.sky.sky_material as ShaderMaterial
			if sm != null:
				sm.set_shader_parameter("starkiller_dark_t", t)
				sm.set_shader_parameter("sky_gain", cur_sky_gain)
				sm.set_shader_parameter("sun_dir", drain_sun_dir)
				var sky_sun_col: Color = Color(0.94, 0.97, 1.0).lerp(Color(1.0, 0.42, 0.22), twi_k).lerp(Color(0.56, 0.68, 0.90), ngt_k)
				sm.set_shader_parameter("sun_col", sky_sun_col)
				sm.set_shader_parameter("sun_gain", cur_sun_gain)
				sm.set_shader_parameter("mie_strength", cur_mie)
				sm.set_shader_parameter("cloud_cover", 0.0 if has_sky_volumes("starkiller_base") else lerpf(lerpf(0.60, 0.52, twi_k), 0.34, ngt_k))
				sm.set_shader_parameter("sun2_dir", drain_sun_dir)
				sm.set_shader_parameter("sun2_col", Color(1.0, 0.42, 0.18).lerp(Color(0.96, 0.22, 0.10), ngt_k))
				sm.set_shader_parameter("sun2_strength", twi_peak * 0.95)
				sm.set_shader_parameter("space_bg_gain", lerpf(0.84, 0.50, ngt_k))
		env.ambient_light_energy = lerpf(lerpf(0.20, 0.14, twi_k), 0.09, ngt_k)
		var fog_day: Color = Color(0.58, 0.70, 0.84)
		var fog_twi: Color = Color(0.24, 0.28, 0.42)
		var fog_ngt: Color = Color(0.04, 0.07, 0.14)
		var cur_fog: Color = fog_day.lerp(fog_twi, twi_k).lerp(fog_ngt, ngt_k)
		env.fog_light_color = cur_fog
		env.fog_light_energy = lerpf(lerpf(0.90, 0.68, twi_k), 0.34, ngt_k)
		env.fog_sun_scatter = lerpf(0.15, 0.08, ngt_k) + twi_peak * 0.24
		env.fog_depth_begin = 340.0
		env.fog_depth_end = lerpf(6800.0, 5600.0, ngt_k)
		env.fog_density = lerpf(0.68, 0.74, ngt_k)
		env.fog_aerial_perspective = lerpf(lerpf(0.34, 0.26, twi_k), 0.16, ngt_k)
		env.fog_height = -52.0
		env.fog_height_density = lerpf(lerpf(0.0013, 0.0017, twi_k), 0.0014, ngt_k)
		if natural:
			_apply_starkiller_haze(env, t, cur_sky_gain, cur_sun_gain, cur_mie, cur_key_e)
			# Snow throws back what the dying sun still sends.
			env.ambient_light_energy = float(light_plan.get("amb_e", 0.7)) * lerpf(lerpf(1.0, 0.55, twi_k), 0.12, ngt_k)
		if env.volumetric_fog_enabled:
			var vol_day: Color = Color(0.64, 0.76, 0.90)
			var vol_twi: Color = Color(0.58, 0.36, 0.32)
			var vol_ngt: Color = Color(0.22, 0.32, 0.54)
			env.volumetric_fog_albedo = vol_day.lerp(vol_twi, twi_k).lerp(vol_ngt, ngt_k)
			env.volumetric_fog_density = lerpf(0.00018, 0.00028, ngt_k) + twi_peak * 0.00016
			env.volumetric_fog_anisotropy = lerpf(0.68, 0.74, ngt_k) + twi_peak * 0.09
		env.tonemap_exposure = lerpf(lerpf(0.94, 0.98, twi_k), 1.06, ngt_k)
		if env.adjustment_enabled:
			if not natural:
				env.adjustment_contrast = lerpf(lerpf(1.16, 1.18, twi_k), 1.14, ngt_k)
			env.adjustment_saturation = lerpf(lerpf(1.08, 1.06, twi_k), 1.08, ngt_k)
		if env.glow_enabled:
			env.glow_intensity = lerpf(lerpf(0.42, 0.50, twi_k), 0.56, ngt_k)
	if key_sun != null:
		var sun_day: Color = Color(0.92, 0.96, 1.0)
		var sun_twi: Color = Color(1.0, 0.42, 0.22)
		var sun_ngt: Color = Color(0.46, 0.64, 0.94)
		key_sun.light_color = sun_day.lerp(sun_twi, twi_k).lerp(sun_ngt, ngt_k)
		key_sun.light_energy = cur_key_e
		key_sun.light_volumetric_fog_energy = lerpf(1.05, 0.55, ngt_k) + twi_peak * 0.85
		var sp: Node = key_sun.get_parent()
		if sp != null:
			var rim: DirectionalLight3D = sp.get_node_or_null("CinemaRimLight") as DirectionalLight3D
			if rim != null:
				var rim_day: Color = Color(0.76, 0.88, 1.0)
				var rim_twi: Color = Color(0.98, 0.46, 0.24)
				var rim_ngt: Color = Color(0.36, 0.58, 0.92)
				rim.light_color = rim_day.lerp(rim_twi, twi_k).lerp(rim_ngt, ngt_k)
				# By day the sky alone fills the shade, the helper lights only fade in with the polar night.
				set_helper_light_energy(rim, lerpf(lerpf(0.34, 0.38, twi_k), 0.22, ngt_k) * (ngt_k if natural else 1.0))
	if fill_light != null:
		var fill_day: Color = Color(0.36, 0.56, 0.84)
		var fill_twi: Color = Color(0.18, 0.32, 0.58)
		var fill_ngt: Color = Color(0.14, 0.24, 0.44)
		fill_light.light_color = fill_day.lerp(fill_twi, twi_k).lerp(fill_ngt, ngt_k)
		set_helper_light_energy(fill_light, lerpf(lerpf(0.30, 0.26, twi_k), 0.16, ngt_k) * (ngt_k if natural else 1.0))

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
						# Attenuate distant skybox engine glows into atmospheric haze instead of raw neon bulbs
						var eng_m := sm.duplicate() as StandardMaterial3D
						eng_m.albedo_color = sm.albedo_color.lerp(haze_high, clampf(min_f * 0.75, 0.25, 0.72))
						eng_m.emission_energy_multiplier = minf(sm.emission_energy_multiplier, 0.45)
						mi.set_surface_override_material(s, eng_m)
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
	var atmo_d: float = 0.00024
	var min_f: float = 0.34
	var max_f: float = 0.62
	var mie_g: float = 0.30
	match theater_id:
		"bespin_sunset":
			haze_low = Color(0.92, 0.58, 0.32)
			haze_high = Color(0.72, 0.44, 0.44)
			atmo_d = 0.00022
			min_f = 0.30
			max_f = 0.62
			mie_g = 0.34
		"bespin_day":
			haze_low = Color(0.96, 0.93, 0.86)
			haze_high = Color(0.68, 0.82, 0.94)
			atmo_d = 0.00022
			min_f = 0.32
			max_f = 0.62
			mie_g = 0.28
		"hoth":
			haze_low = Color(0.84, 0.91, 0.98)
			haze_high = Color(0.54, 0.74, 0.94)
			atmo_d = 0.00014
			min_f = 0.22
			max_f = 0.54
			mie_g = 0.16
		"scarif", "mon_cala":
			haze_low = Color(0.76, 0.92, 1.0)
			haze_high = Color(0.38, 0.70, 0.94)
			atmo_d = 0.00014
			min_f = 0.22
			max_f = 0.54
			mie_g = 0.16
		"narkina_5":
			haze_low = Color(0.68, 0.82, 0.94)
			haze_high = Color(0.34, 0.58, 0.86)
			atmo_d = 0.00015
			min_f = 0.24
			max_f = 0.56
			mie_g = 0.18
		"cato_neimoidia":
			haze_low = Color(0.84, 0.90, 0.92)
			haze_high = Color(0.46, 0.68, 0.82)
			atmo_d = 0.00019
			min_f = 0.30
			max_f = 0.66
			mie_g = 0.28
		"eadu":
			haze_low = Color(0.18, 0.28, 0.36)
			haze_high = Color(0.08, 0.14, 0.20)
			atmo_d = 0.00024
			min_f = 0.38
			max_f = 0.74
			mie_g = 0.22
		"lothal":
			haze_low = Color(0.94, 0.86, 0.68)
			haze_high = Color(0.54, 0.74, 0.92)
			atmo_d = 0.00016
			min_f = 0.26
			max_f = 0.58
			mie_g = 0.28
		"geonosis":
			haze_low = Color(0.92, 0.66, 0.42)
			haze_high = Color(0.76, 0.54, 0.38)
			atmo_d = 0.00028
			min_f = 0.56
			max_f = 0.84
			mie_g = 0.44
		"tatooine":
			haze_low = Color(0.94, 0.80, 0.58)
			haze_high = Color(0.56, 0.76, 0.94)
			atmo_d = 0.00020
			min_f = 0.30
			max_f = 0.62
			mie_g = 0.28

	var is_cw := (era == "clone_wars" or theater_id == "geonosis")
	var cap_specs: Array = []
	if theater_id == "geonosis":
		# Strictly canon Episode II (22 BBY) First Battle of Geonosis high-atmosphere fleet:
		# Descending Republic Acclamators vs high orbital CIS Lucrehulk ring carrier (ZERO anachronistic Venators/Providences!)
		# Staggered heights & >= 18 deg clear of sun_dir (-0.35,0.26,-0.90) and atmo_moon_dir (0.58,0.46,-0.67).
		cap_specs = [
			["res://assets/og/acclamator.glb", 1280.0, Vector3(-2850.0, 2120.0, -4450.0), Vector3(-12.0, 124.0, -9.0)],
			["res://assets/og/acclamator.glb", 1120.0, Vector3(2650.0, 1780.0, -4850.0), Vector3(-14.0, -118.0, 11.0)],
			["res://assets/fotg/lucrehulk.glb", 1950.0, Vector3(260.0, 2680.0, -6850.0), Vector3(12.0, 38.0, -4.0)],
		]
	elif theater_id == "cato_neimoidia":
		# Strictly canon Episode III (19 BBY) Order 66 Republic orbital blockade over Cato Neimoidia:
		# Republic Venators & Acclamator sealing the airspace against fleeing Jedi starfighters.
		cap_specs = [
			["res://assets/fotg/venator.glb", 1680.0, Vector3(-2150.0, 1780.0, -4350.0), Vector3(-8.0, 122.0, -6.0)],
			["res://assets/fotg/venator.glb", 1560.0, Vector3(2280.0, 1920.0, -4650.0), Vector3(-7.0, -114.0, 7.0)],
			["res://assets/og/acclamator.glb", 1140.0, Vector3(120.0, 2240.0, -5950.0), Vector3(-10.0, 14.0, 0.0)],
		]
	elif theater_id == "lothal":
		# Rebels Imperial orbital blockade over Lothal Capital City (ISD-II, Dreadnaught Heavy Cruiser, XQ6 Orbital Platform)
		cap_specs = [
			["res://assets/env/isd2_aaa.glb", 1540.0, Vector3(-1880.0, 1720.0, -4250.0), Vector3(-6.0, 118.0, -5.0)],
			["res://assets/env/dreadnaught_cruiser_aaa.glb", 920.0, Vector3(1920.0, 1540.0, -4550.0), Vector3(-5.0, -112.0, 4.0)],
			["res://assets/env/xq6_platform_aaa.glb", 880.0, Vector3(160.0, 2180.0, -5800.0), Vector3(8.0, 24.0, 0.0)],
		]
	elif theater_id == "eadu":
		# Rogue One dark storm-cloud Imperial picket patrol above Eadu canyon
		cap_specs = [
			["res://assets/env/isd2_aaa.glb", 1420.0, Vector3(-1750.0, 1850.0, -4600.0), Vector3(-7.0, 112.0, -4.0)],
			["res://assets/env/arquitens_aaa.glb", 620.0, Vector3(1560.0, 1520.0, -4200.0), Vector3(-5.0, -120.0, 6.0)],
		]
	elif is_cw:
		cap_specs = [
			["res://assets/fotg/venator.glb", 1750.0, Vector3(1720.0, 1520.0, -4000.0), Vector3(-6.0, -104.0, 8.0)],
			["res://assets/env/providence_aaa.glb", 1620.0, Vector3(-1680.0, 1560.0, -4100.0), Vector3(5.0, 106.0, -8.0)],
			["res://assets/fotg/lucrehulk.glb", 1650.0, Vector3(0.0, 1820.0, -5650.0), Vector3(-8.0, 18.0, 0.0)],
		]
	elif theater_id == "hoth":
		# Episode V Imperial Death Squadron blockade in high orbit (zero Rebel Home One!)
		cap_specs = [
			["res://assets/fotg/executor.glb", 2650.0, Vector3(-1240.0, 1540.0, -4950.0), Vector3(-4.0, 96.0, -5.0)],
			["res://assets/fotg/isd.glb", 1480.0, Vector3(1320.0, 1340.0, -4250.0), Vector3(4.0, -108.0, 5.0)],
			["res://assets/fotg/isd.glb", 1220.0, Vector3(-180.0, 1860.0, -5650.0), Vector3(-6.0, -98.0, 4.0)],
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
		ShipCatalog.set_landing_gear_state(m, 0.0)
		if theater_id == "scarif" and "shield-gate.glb" in str(cs[0]):
			m.name = "SkyboxScarifShieldGate"
		m.position = cs[2]
		m.rotation_degrees = cs[3]
		_disable_shadow_recursive(m)
		_apply_skybox_aerial_perspective(m, sun_dir_v, sun_col_v, haze_low, haze_high, atmo_d, min_f, max_f, mie_g)
		root.add_child(m)

	# Frozen static SkyTurbolasers sticks & legacy crossed-plane sky smoke retired globally (v0.24.0):
	# live broadside bolts & volumetric billow plumes replace them cleanly without static sky artifacts.
	return root

func build_orbital_planet(_radius: float, _base_a: Color, _base_b: Color, _atmo: Color, _city_lights: float, _sun_dir: Vector3, _cloud_cover: float = 0.56) -> Node3D:
	# Kept for backward compatibility; all orbital planets now render directly inside ORBITAL_ATMO_SKY_SHADER.
	return Node3D.new()

func build_cloud_sea(size_val: float, top_c: Color, mid_c: Color, shadow_c: Color, sun_t: Color, sun_d: Vector3 = Vector3(-0.48, 0.24, -0.84)) -> MeshInstance3D:
	var eff_top: Color = top_c
	var eff_mid: Color = mid_c
	var eff_shd: Color = shadow_c
	# Soften Bespin Sunset horizon fallback cloud sea into sunlit apricot-gold & mauve mist (never harsh dark lava!)
	if _current_theater_id == "bespin_sunset" or (top_c.r > 0.95 and mid_c.r > 0.80 and shadow_c.r > 0.24 and shadow_c.r < 0.36 and shadow_c.b < 0.22):
		eff_top = Color(1.0, 0.88, 0.64)
		eff_mid = Color(0.88, 0.60, 0.38)
		eff_shd = Color(0.42, 0.27, 0.36)
	var sea_tex: Texture2D = _load_tex("res://assets/vfx/cloud_sea_topdown.jpg")
	var mi := MeshInstance3D.new()
	mi.name = "CloudSea"
	var pm := PlaneMesh.new()
	pm.size = Vector2(size_val, size_val)
	pm.subdivide_width = 4
	pm.subdivide_depth = 4
	mi.mesh = pm
	var sm := ShaderMaterial.new()
	sm.shader = _cloud_sea_shader
	sm.render_priority = -12
	if sea_tex != null:
		sm.set_shader_parameter("cloud_sea_tex", sea_tex)
	sm.set_shader_parameter("top_col", eff_top)
	sm.set_shader_parameter("mid_col", eff_mid)
	sm.set_shader_parameter("shadow_col", eff_shd)
	sm.set_shader_parameter("sun_tint", sun_t)
	sm.set_shader_parameter("haze_col", eff_mid.lerp(sun_t, 0.42))
	sm.set_shader_parameter("sun_dir", sun_d.normalized())
	sm.set_shader_parameter("uv_scale", 4.2)
	sm.set_shader_parameter("layer_opacity", 0.96)
	sm.set_shader_parameter("layer_offset", 0.0)
	mi.material_override = sm
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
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
		sm2.render_priority = -13
		if sea_tex != null:
			sm2.set_shader_parameter("cloud_sea_tex", sea_tex)
		sm2.set_shader_parameter("top_col", eff_mid.lerp(eff_top, 0.35))
		sm2.set_shader_parameter("mid_col", eff_shd.lerp(eff_mid, 0.62))
		sm2.set_shader_parameter("shadow_col", eff_shd.darkened(0.20))
		sm2.set_shader_parameter("sun_tint", sun_t * 0.72)
		sm2.set_shader_parameter("haze_col", eff_mid.lerp(sun_t, 0.42))
		sm2.set_shader_parameter("sun_dir", sun_d.normalized())
		sm2.set_shader_parameter("uv_scale", 2.9)
		sm2.set_shader_parameter("layer_opacity", 0.92)
		sm2.set_shader_parameter("layer_offset", 0.37)
		lower.material_override = sm2
		lower.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.add_child(lower)
	add_painted_clouds(mi)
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

	var top_c: Color = palette.get("top", Color(1.0, 0.84, 0.48))
	var mid_c: Color = palette.get("mid", Color(0.78, 0.40, 0.20))
	var shd_c: Color = palette.get("shadow", Color(0.16, 0.09, 0.18))
	var sun_t: Color = palette.get("sun_tint", Color(1.0, 0.88, 0.56))
	var haze_c: Color = palette.get("haze", Color(0.92, 0.56, 0.26))
	var sdir: Vector3 = (palette.get("sun_dir", Vector3(-0.48, 0.24, -0.84)) as Vector3).normalized()

	var box_center := palette.get("box_center", Vector3(0.0, -40.0, -700.0)) as Vector3
	var box_size := palette.get("box_size", Vector3(9600.0, 720.0, 9600.0)) as Vector3
	var params := {
		"top_col": top_c,
		"mid_col": mid_c,
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": haze_c,
		"sun_dir": sdir,
		"opacity": float(palette.get("opacity", 1.0)),
		"coverage": float(palette.get("coverage", 0.68)),
		"density_mult": float(palette.get("density_mult", 0.024)),
		"base_deck_y": float(palette.get("base_deck_y", -120.0)),
		"base_deck_strength": float(palette.get("base_deck_strength", 1.0)),
		"storm_darkening": float(palette.get("storm_darkening", 0.0)),
		"lightning_intensity": float(palette.get("lightning_intensity", 0.0)),
		"lightning_col": palette.get("lightning_col", Color(0.58, 0.78, 1.0)),
		"lightning_pos": palette.get("lightning_pos", Vector3(-220.0, 420.0, -780.0)),
		"tower_canyon_strength": float(palette.get("tower_canyon_strength", 0.0)),
		"canyon_half_w": float(palette.get("canyon_half_w", 460.0)),
		"godray_strength": float(palette.get("godray_strength", 0.0)),
		"layered_sky_strength": float(palette.get("layered_sky_strength", 0.0)),
		"vortex_eye_strength": float(palette.get("vortex_eye_strength", 0.0)),
		"vortex_center": palette.get("vortex_center", Vector3(0.0, 260.0, -640.0)),
		"vortex_eye_radius": float(palette.get("vortex_eye_radius", 680.0)),
		"tunnel_arch_strength": float(palette.get("tunnel_arch_strength", 0.0)),
		"arch_a_pos": palette.get("arch_a_pos", Vector3(-260.0, 170.0, -280.0)),
		"arch_b_pos": palette.get("arch_b_pos", Vector3(320.0, 225.0, -780.0)),
		"hero_clear_pos": palette.get("hero_clear_pos", Vector3(0.0, 120.0, -1480.0)),
		"hero_clear_radius": float(palette.get("hero_clear_radius", 520.0)),
		"hero_clear_strength": float(palette.get("hero_clear_strength", 0.72)),
		"spawn_clear_pos": palette.get("spawn_clear_pos", Vector3(0.0, 120.0, 380.0)),
		"spawn_clear_radius": float(palette.get("spawn_clear_radius", 340.0)),
		"weather_scale": float(palette.get("weather_scale", 0.00018)),
		"shape_scale": float(palette.get("shape_scale", 0.00058)),
		"detail_scale": float(palette.get("detail_scale", 0.0024)),
		"wind_speed": float(palette.get("wind_speed", 9.0)),
		"far_start": float(palette.get("far_start", 1100.0)),
		"far_end": float(palette.get("far_end", 4200.0)),
		"aerial_strength": float(palette.get("aerial_strength", 0.78)),
		"max_ray_dist": float(palette.get("max_ray_dist", 4400.0)),
		"seed_offset": Vector2(rng.randf_range(-400.0, 400.0), rng.randf_range(-400.0, 400.0)),
	}
	var vol_box := _create_volumetric_cloud_box("VolumetricCloudVolume", box_center, box_size, params)
	root.add_child(vol_box)
	root.set_meta("volumetric_cloud_mat", vol_box.material_override)
	return root

func build_sky_cumulus_layer(palette: Dictionary, seed_val: int = 31) -> Node3D:
	var root := Node3D.new()
	root.name = "SkyCumulusLayer"
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val

	var top_c: Color = palette.get("top", Color(0.32, 0.42, 0.52))
	var mid_c: Color = palette.get("mid", Color(0.18, 0.26, 0.34))
	var shd_c: Color = palette.get("shadow", Color(0.06, 0.10, 0.15))
	var sun_t: Color = palette.get("sun_tint", Color(0.56, 0.74, 0.86))
	var haze_c: Color = palette.get("haze", Color(0.24, 0.34, 0.44))
	var sdir: Vector3 = (palette.get("sun_dir", Vector3(-0.34, 0.30, -0.89)) as Vector3).normalized()

	var box_center := palette.get("box_center", Vector3(0.0, 490.0, -500.0)) as Vector3
	var box_size := palette.get("box_size", Vector3(9200.0, 680.0, 9200.0)) as Vector3
	var params := {
		"top_col": top_c,
		"mid_col": mid_c,
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": haze_c,
		"sun_dir": sdir,
		"opacity": float(palette.get("opacity", 0.92)),
		"coverage": float(palette.get("coverage", 0.74)),
		"density_mult": float(palette.get("density_mult", 0.017)),
		"base_deck_y": float(palette.get("base_deck_y", -9999.0)),
		"base_deck_strength": float(palette.get("base_deck_strength", 0.0)),
		"storm_darkening": float(palette.get("storm_darkening", 0.58)),
		"lightning_intensity": float(palette.get("lightning_intensity", 0.0)),
		"lightning_col": palette.get("lightning_col", Color(0.58, 0.78, 1.0)),
		"lightning_pos": palette.get("lightning_pos", Vector3(-220.0, 420.0, -780.0)),
		"tower_canyon_strength": float(palette.get("tower_canyon_strength", 0.0)),
		"canyon_half_w": float(palette.get("canyon_half_w", 460.0)),
		"godray_strength": float(palette.get("godray_strength", 0.0)),
		"layered_sky_strength": float(palette.get("layered_sky_strength", 0.0)),
		"vortex_eye_strength": float(palette.get("vortex_eye_strength", 0.0)),
		"vortex_center": palette.get("vortex_center", Vector3(0.0, 260.0, -640.0)),
		"vortex_eye_radius": float(palette.get("vortex_eye_radius", 680.0)),
		"tunnel_arch_strength": float(palette.get("tunnel_arch_strength", 0.0)),
		"arch_a_pos": palette.get("arch_a_pos", Vector3(-260.0, 170.0, -280.0)),
		"arch_b_pos": palette.get("arch_b_pos", Vector3(320.0, 225.0, -780.0)),
		"hero_clear_pos": palette.get("hero_clear_pos", Vector3(0.0, 120.0, -900.0)),
		"hero_clear_radius": float(palette.get("hero_clear_radius", 420.0)),
		"hero_clear_strength": float(palette.get("hero_clear_strength", 0.0)),
		"spawn_clear_pos": palette.get("spawn_clear_pos", Vector3(0.0, 120.0, 380.0)),
		"spawn_clear_radius": float(palette.get("spawn_clear_radius", 0.0)),
		"weather_scale": float(palette.get("weather_scale", 0.00016)),
		"shape_scale": float(palette.get("shape_scale", 0.00046)),
		"detail_scale": float(palette.get("detail_scale", 0.0020)),
		"wind_speed": float(palette.get("wind_speed", 14.0)),
		"far_start": float(palette.get("far_start", 1300.0)),
		"far_end": float(palette.get("far_end", 4200.0)),
		"aerial_strength": float(palette.get("aerial_strength", 0.72)),
		"max_ray_dist": float(palette.get("max_ray_dist", 4400.0)),
		"seed_offset": Vector2(rng.randf_range(-500.0, 500.0), rng.randf_range(-500.0, 500.0)),
	}
	var vol_box := _create_volumetric_cloud_box("VolumetricSkyCanopy", box_center, box_size, params)
	root.add_child(vol_box)
	root.set_meta("volumetric_cloud_mat", vol_box.material_override)
	return root

func build_geonosis_sandstorm_volume(sun_dir: Vector3, haze_col: Color) -> Node3D:
	# Battlefront II (2017) Trippa Hive 3D Volumetric Rolling Haboob Sandstorm (v0.23.1):
	# World-space 3D raymarched dust walls & wind-sheared canyon gusts (ZERO flat rotating billboards!).
	var root := Node3D.new()
	root.name = "GeonosisVolumetricSandstorm"
	var is_mob: bool = is_mobile_gfx()
	var box_center := Vector3(0.0, -24.0, -760.0)
	var box_size := Vector3(13600.0, 320.0, 13600.0)
	var vol_box := _create_volumetric_cloud_box("GeonosisSandstormVolume", box_center, box_size, {
		"top_col": Color(0.84, 0.58, 0.34),
		"mid_col": Color(0.56, 0.34, 0.20),
		"shadow_col": Color(0.20, 0.10, 0.07),
		"sun_tint": Color(0.96, 0.76, 0.46),
		"haze_col": Color(0.62, 0.39, 0.23),
		"sun_dir": sun_dir.normalized(),
		"opacity": 0.66,
		"coverage": 0.72,
		"density_mult": 0.0032,
		"base_deck_y": -9999.0,
		"base_deck_strength": 0.0,
		"storm_darkening": 0.16,
		"sandstorm_strength": 1.0,
		"near_fade_start": 88.0,
		"near_fade_end": 235.0,
		"hero_clear_pos": Vector3(520.0, 120.0, -1480.0),
		"hero_clear_radius": 240.0,
		"hero_clear_strength": 0.32,
		"spawn_clear_pos": Vector3(0.0, 80.0, 460.0),
		"spawn_clear_radius": 210.0,
		"weather_scale": 0.00024,
		"shape_scale": 0.00094,
		"detail_scale": 0.0034,
		"wind_speed": 58.0,
		"godray_strength": 0.42,
		"far_start": 650.0,
		"far_end": 3200.0,
		"aerial_strength": 0.74,
		"max_ray_dist": 1350.0 if is_mob else 1950.0,
		"max_steps": 12 if is_mob else 24,
		"seed_offset": Vector2(41.0, -83.0),
	}, false)
	if vol_box.material_override is ShaderMaterial:
		(vol_box.material_override as ShaderMaterial).render_priority = -1
	root.add_child(vol_box)
	root.set_meta("sandstorm_mat", vol_box.material_override)
	return root

func build_volumetric_weather_volume(volume_name: String, box_center: Vector3, box_size: Vector3, cfg: Dictionary) -> Node3D:
	# Reusable Geonosis-grade 3D raymarched volumetric weather/dust/nebula/fog volume (v0.24.0):
	# Powers Hoth spindrift blizzard, Tatooine/Jakku dust, Mandalore ash-storm, Umbara biolume valley fog,
	# Mustafar pyroclastic ash, Exegol lightning squalls, and Hoth/Geonosis 3D asteroid-belt dust!
	var root := Node3D.new()
	root.name = volume_name
	var is_mob: bool = is_mobile_gfx()
	var params: Dictionary = {
		"top_col": cfg.get("top_col", Color(0.82, 0.86, 0.94)),
		"mid_col": cfg.get("mid_col", Color(0.50, 0.56, 0.68)),
		"shadow_col": cfg.get("shadow_col", Color(0.18, 0.22, 0.32)),
		"sun_tint": cfg.get("sun_tint", Color(0.95, 0.96, 1.0)),
		"haze_col": cfg.get("haze_col", Color(0.45, 0.52, 0.64)),
		"sun_dir": (cfg.get("sun_dir", Vector3(-0.42, 0.28, -0.86)) as Vector3).normalized(),
		"opacity": float(cfg.get("opacity", 0.52)),
		"coverage": float(cfg.get("coverage", 0.62)),
		"density_mult": float(cfg.get("density_mult", 0.0024)),
		"base_deck_y": float(cfg.get("base_deck_y", -9999.0)),
		"base_deck_strength": float(cfg.get("base_deck_strength", 0.0)),
		"storm_darkening": float(cfg.get("storm_darkening", 0.14)),
		"sandstorm_strength": float(cfg.get("sandstorm_strength", 1.0)),
		"near_fade_start": float(cfg.get("near_fade_start", 85.0)),
		"near_fade_end": float(cfg.get("near_fade_end", 240.0)),
		"hero_clear_pos": cfg.get("hero_clear_pos", Vector3(0.0, -9999.0, 0.0)),
		"hero_clear_radius": float(cfg.get("hero_clear_radius", 180.0)),
		"hero_clear_strength": float(cfg.get("hero_clear_strength", 0.25)),
		"spawn_clear_pos": cfg.get("spawn_clear_pos", Vector3(0.0, 90.0, 440.0)),
		"spawn_clear_radius": float(cfg.get("spawn_clear_radius", 190.0)),
		"weather_scale": float(cfg.get("weather_scale", 0.00026)),
		"shape_scale": float(cfg.get("shape_scale", 0.00096)),
		"detail_scale": float(cfg.get("detail_scale", 0.0032)),
		"wind_speed": float(cfg.get("wind_speed", 34.0)),
		"godray_strength": float(cfg.get("godray_strength", 0.34)),
		"far_start": float(cfg.get("far_start", 700.0)),
		"far_end": float(cfg.get("far_end", 3600.0)),
		"aerial_strength": float(cfg.get("aerial_strength", 0.65)),
		"max_ray_dist": float(cfg.get("max_ray_dist", 1300.0 if is_mob else 2050.0)),
		"max_steps": int(cfg.get("max_steps", 11 if is_mob else 20)),
		"seed_offset": cfg.get("seed_offset", Vector2(23.0, -57.0)),
	}
	var vol_box := _create_volumetric_cloud_box(volume_name + "Box", box_center, box_size, params, false)
	if vol_box.material_override is ShaderMaterial:
		(vol_box.material_override as ShaderMaterial).render_priority = int(cfg.get("render_priority", -1))
	root.add_child(vol_box)
	root.set_meta("weather_mat", vol_box.material_override)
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
	var vol_box := _create_volumetric_cloud_box("CloudDeckVolume", center, Vector3(5200.0, 260.0, 5200.0), {
		"top_col": top_c,
		"mid_col": shd_c.lerp(top_c, 0.58),
		"shadow_col": shd_c,
		"sun_tint": sun_t,
		"haze_col": top_c.lerp(shd_c, 0.35),
		"sun_dir": sun_d.normalized(),
		"opacity": 0.0,
		"coverage": 0.66,
		"density_mult": 0.015,
		"base_deck_y": -9999.0,
		"base_deck_strength": 0.0,
		"storm_darkening": 0.12,
		"hero_clear_pos": Vector3(-120.0, center.y, -480.0),
		"hero_clear_radius": 280.0,
		"hero_clear_strength": 0.55,
		"spawn_clear_radius": 0.0,
		"weather_scale": 0.00022,
		"shape_scale": 0.00068,
		"detail_scale": 0.0026,
		"wind_speed": 10.0,
		"far_start": 950.0,
		"far_end": 3400.0,
		"aerial_strength": 0.68,
		"max_ray_dist": 4200.0,
		"seed_offset": Vector2(137.0, -211.0),
	}, false)
	root.add_child(vol_box)
	root.set_meta("cloud_ring_shader_mat", vol_box.material_override)
	root.set_meta("volumetric_cloud_mat", vol_box.material_override)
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
	var is_mob_perf: bool = is_mob and SquadronState.mobile_gfx_quality == "performance"
	var puff_cnt: int = 6 if is_mob_perf else (10 if is_mob else 18)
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
		var min_d0: float = maxf(base_r * 2.55, step_h * 2.10)
		var min_d1: float = maxf(base_r * 5.20, step_h * 4.20)

		for pi in range(puff_cnt):
			var t: float = float(pi) / float(maxi(1, puff_cnt - 1))
			var y_off: float = lerpf(min_d0 * 0.22, col_h, pow(t, 0.90))
			var shear_warp: float = sin(t * 7.2 + col_phase * 1.4) * base_r * (0.20 + t * 0.42)
			var drift_dist: float = col_h * 0.64 * pow(t, 1.48) + shear_warp
			var meander: float = sin(t * 5.2 + col_phase) * base_r * (0.28 + t * 0.56)
			var jitter_v := Vector3(
				rng.randf_range(-0.12, 0.12),
				rng.randf_range(-0.05, 0.06),
				rng.randf_range(-0.12, 0.12)
			) * lerpf(base_r, base_r * 1.9, t)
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

	var use_6dir: bool = false
	if _sim_plume_a_tex == null and ResourceLoader.exists("res://assets/vfx/sim_plume_a_8x8.png") and ResourceLoader.exists("res://assets/vfx/sim_plume_b_8x8.png"):
		_sim_plume_a_tex = ResourceLoader.load("res://assets/vfx/sim_plume_a_8x8.png") as Texture2D
		_sim_plume_b_tex = ResourceLoader.load("res://assets/vfx/sim_plume_b_8x8.png") as Texture2D
		if ResourceLoader.exists("res://assets/vfx/sim_plume_flow_8x8.png"):
			_sim_plume_flow_tex = ResourceLoader.load("res://assets/vfx/sim_plume_flow_8x8.png") as Texture2D
	if _sim_plume_a_tex != null and _sim_plume_b_tex != null:
		if _vol_billow_plume_6dir_shader == null:
			_vol_billow_plume_6dir_shader = Shader.new()
			_vol_billow_plume_6dir_shader.code = PLUME_6DIR_SHADER
		use_6dir = true

	var mat := ShaderMaterial.new()
	if use_6dir:
		mat.shader = _vol_billow_plume_6dir_shader
		mat.set_shader_parameter("plume_a_tex", _sim_plume_a_tex)
		mat.set_shader_parameter("plume_b_tex", _sim_plume_b_tex)
		if _sim_plume_flow_tex != null:
			mat.set_shader_parameter("plume_flow_tex", _sim_plume_flow_tex)
			mat.set_shader_parameter("flow_strength", 0.030)
		else:
			mat.set_shader_parameter("flow_strength", 0.0)
		var sun_dir_w := Vector3(-0.45, 0.36, -0.82).normalized()
		var sun_c := Color(1.15, 1.04, 0.88)
		var amb_c := Color(0.24, 0.28, 0.34)
		if ml is SceneTree:
			var cs: Node = (ml as SceneTree).current_scene
			if cs != null:
				var best_e: float = -1.0
				for ch in cs.get_children():
					if ch is DirectionalLight3D and (ch as DirectionalLight3D).visible:
						var dl: DirectionalLight3D = ch as DirectionalLight3D
						if dl.light_energy > best_e:
							best_e = dl.light_energy
							var sd: Vector3 = dl.global_transform.basis.z
							if sd.length_squared() > 0.0001:
								sun_dir_w = sd.normalized()
							var se: float = clampf(dl.light_energy, 0.35, 2.2)
							sun_c = Color(dl.light_color.r * se, dl.light_color.g * se, dl.light_color.b * se)
					elif ch is WorldEnvironment and (ch as WorldEnvironment).environment != null:
						var we_env: Environment = (ch as WorldEnvironment).environment
						var fc: Color = we_env.fog_light_color if we_env.fog_enabled else we_env.ambient_light_color
						amb_c = Color(clampf(fc.r * 0.45 + 0.10, 0.08, 0.52), clampf(fc.g * 0.45 + 0.10, 0.08, 0.52), clampf(fc.b * 0.48 + 0.12, 0.10, 0.56))
		mat.set_shader_parameter("sun_dir_world", sun_dir_w)
		mat.set_shader_parameter("sun_col", sun_c)
		mat.set_shader_parameter("ambient_col", amb_c)
	else:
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

# Vertex part for thin glowing lines such as lightning. The mesh only stores the centre line, with its direction in
# NORMAL and half the width in UV2.x. The line turns to the camera, so it looks the same from every side, and it is
# never drawn thinner than a few pixels. Otherwise a distant bolt breaks up into dots.
const THIN_LINE_VERTEX := """
uniform float min_half_px = 2.2;
varying float v_thin;

void vertex() {
	vec3 p = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 to_cam = CAMERA_POSITION_WORLD - p;
	vec3 side = cross((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz, to_cam);
	float real_half = UV2.x * length(MODEL_MATRIX[0].xyz);
	float pixel = 2.0 * length(to_cam) / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
	float half_width = max(real_half, pixel * min_half_px);
	v_thin = sqrt(real_half / half_width);
	p += side / max(length(side), 0.0001) * (UV.x * 2.0 - 1.0) * half_width;
	VERTEX = (VIEW_MATRIX * vec4(p, 1.0)).xyz;
	NORMAL = vec3(0.0, 0.0, 1.0);
}
"""

# The render mode of the shader needs skip_vertex_transform.
func with_thin_lines(code: String) -> String:
	return code.replace("// THIN_LINE_VERTEX", THIN_LINE_VERTEX)

func add_thin_line(im: ImmediateMesh, pts: Array, half_widths: PackedFloat32Array, bright: float) -> void:
	var last: int = pts.size() - 1
	if last < 1:
		return
	im.surface_set_color(Color(bright, bright, bright))
	for i in range(last):
		for corner in [[i, 0.0], [i, 1.0], [i + 1, 1.0], [i, 0.0], [i + 1, 1.0], [i + 1, 0.0]]:
			var k: int = int(corner[0])
			im.surface_set_normal(((pts[mini(k + 1, last)] as Vector3) - (pts[maxi(k - 1, 0)] as Vector3)).normalized())
			im.surface_set_uv(Vector2(float(corner[1]), float(k) / float(last)))
			im.surface_set_uv2(Vector2(half_widths[k], 0.0))
			im.surface_add_vertex(pts[k] as Vector3)

# A drop is a soft streak that turns to the camera. It is as long as the drop moves past the camera during one exposure,
# so the rain slants towards the viewer in fast flight. Far away it gets fainter instead of thinner than a pixel.
const RAIN_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled, skip_vertex_transform;

uniform vec4 tint : source_color = vec4(0.74, 0.88, 1.0, 0.34);
uniform vec3 camera_velocity = vec3(0.0);
uniform float fall_speed = 160.0;
uniform float exposure_s = 0.036;
uniform float drop_width = 0.045;
uniform float rain_alpha = 1.0;

varying float v_alpha;

void vertex() {
	vec3 streak = (normalize(MODEL_MATRIX[1].xyz) * fall_speed - camera_velocity) * exposure_s;
	vec3 p = MODEL_MATRIX[3].xyz + streak * (UV.y - 0.5);
	vec3 to_cam = CAMERA_POSITION_WORLD - p;
	float dist = length(to_cam);
	vec3 side = cross(streak, to_cam);
	float pixel = 2.0 * dist / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y);
	float width = max(drop_width, pixel * 1.8);
	p += side / max(length(side), 0.0001) * (UV.x - 0.5) * width;
	v_alpha = pow(drop_width / width, 0.6) * smoothstep(2.5, 9.0, dist) * (1.0 - smoothstep(110.0, 170.0, dist));
	VERTEX = (VIEW_MATRIX * vec4(p, 1.0)).xyz;
	NORMAL = vec3(0.0, 0.0, 1.0);
}

void fragment() {
	float across = UV.x * 2.0 - 1.0;
	float ends = smoothstep(0.0, 0.3, UV.y) * (1.0 - smoothstep(0.7, 1.0, UV.y));
	ALBEDO = tint.rgb;
	ALPHA = tint.a * rain_alpha * v_alpha * ends * (1.0 - across * across);
}
"""

func _get_rain_mat() -> ShaderMaterial:
	if _rain_mat == null:
		var sh := Shader.new()
		sh.code = RAIN_SHADER
		_rain_mat = ShaderMaterial.new()
		_rain_mat.shader = sh
	return _rain_mat

func _update_rain(delta: float) -> void:
	if _rain_mat == null or delta <= 0.0:
		return
	var vel: Vector3 = Vector3.ZERO
	# (split screen has no camera in the main viewport, there the rain falls without slant)
	var cam: Camera3D = get_viewport().get_camera_3d()
	if cam != null:
		vel = (cam.global_position - _rain_cam_pos) / delta
		_rain_cam_pos = cam.global_position
	if vel.length() > 900.0: # a cut to another camera is no movement
		vel = Vector3.ZERO
	_rain_cam_vel = _rain_cam_vel.lerp(vel, 1.0 - exp(-10.0 * delta))
	_rain_mat.set_shader_parameter("camera_velocity", _rain_cam_vel)
	var r_alpha: float = 1.0
	var sky_vol: Node3D = get_sky_volumes()
	if sky_vol != null:
		var w_v: Variant = sky_vol.call("get_weather")
		if w_v is Vector2:
			var rw: float = clampf((w_v as Vector2).y, 0.0, 1.0)
			if _sky_volumes_theater == "narkina_5" or _sky_volumes_theater == "scarif":
				r_alpha = smoothstep(0.02, 0.45, rw)
			elif _sky_volumes_theater == "kamino":
				r_alpha = lerpf(0.68, 1.15, rw)
	_rain_mat.set_shader_parameter("rain_alpha", r_alpha)

func build_weather_particles(kind: String) -> GPUParticles3D:
	var p := GPUParticles3D.new()
	p.name = "WeatherGPU_" + kind
	var is_compact: bool = VRManager.is_vr_or_preview() and VRManager.vr_preset != "ultra_pcvr"
	var is_mob: bool = is_mobile_gfx()
	var is_mob_perf: bool = is_mob and SquadronState.mobile_gfx_quality == "performance"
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
		p.amount = 95 if is_mob_perf else (180 if is_mob else (480 if is_compact else 1500))
		p.lifetime = 0.95
		pm.direction = Vector3(-0.26, -1.0, 0.08).normalized()
		pm.initial_velocity_min = 135.0
		pm.initial_velocity_max = 185.0
		pm.gravity = Vector3(-18.0, -48.0, 4.0)
		pm.particle_flag_align_y = true
		p.draw_pass_1 = QuadMesh.new()
		p.process_material = pm
		p.material_override = _get_rain_mat()
		return p
	elif kind == "cryo_crystals":
		# Zero-G shimmering diamond-dust ice motes (Sinta Glacier Colony canyons & pure-ice tunnels)
		p.amount = 160 if is_mob_perf else (240 if is_mob else (360 if is_compact else 560))
		p.lifetime = 3.8
		p.preprocess = 1.6
		pm.emission_box_extents = Vector3(210.0, 110.0, 210.0)
		pm.direction = Vector3(0.08, 0.04, 0.98).normalized()
		pm.spread = 48.0
		pm.initial_velocity_min = 4.0
		pm.initial_velocity_max = 18.0
		pm.gravity = Vector3.ZERO
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 3.2
		pm.scale_min = 0.35
		pm.scale_max = 1.15
		var cqm := QuadMesh.new()
		cqm.size = Vector2(0.42, 0.42)
		p.draw_pass_1 = cqm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(0.62, 0.96, 1.0, 0.62)
		mat.albedo_texture = _get_puff_tex()
	elif kind == "space_dust":
		# Cold blue-slate asteroid belt ice/rock motes drifting past cockpit (Hoth Asteroid Field)
		p.amount = 140 if is_mob else (260 if is_compact else 420)
		p.lifetime = 4.6
		p.preprocess = 2.0
		pm.emission_box_extents = Vector3(220.0, 120.0, 220.0)
		pm.direction = Vector3(0.24, -0.06, 0.96).normalized()
		pm.spread = 35.0
		pm.initial_velocity_min = 8.0
		pm.initial_velocity_max = 26.0
		pm.gravity = Vector3.ZERO
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 2.4
		pm.scale_min = 0.45
		pm.scale_max = 1.45
		var dqm := QuadMesh.new()
		dqm.size = Vector2(0.72, 0.72)
		p.draw_pass_1 = dqm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(0.68, 0.84, 1.0, 0.46)
		mat.albedo_texture = _get_puff_tex()
	elif kind == "ring_dust":
		# Sunlit golden-ochre planetary ring ice/chondrite sparks (Geonosis Asteroid Ring)
		p.amount = 150 if is_mob else (280 if is_compact else 460)
		p.lifetime = 4.2
		p.preprocess = 2.0
		pm.emission_box_extents = Vector3(230.0, 95.0, 230.0)
		pm.direction = Vector3(-0.35, -0.04, 0.93).normalized()
		pm.spread = 32.0
		pm.initial_velocity_min = 10.0
		pm.initial_velocity_max = 30.0
		pm.gravity = Vector3.ZERO
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 2.8
		pm.scale_min = 0.50
		pm.scale_max = 1.55
		var rqm := QuadMesh.new()
		rqm.size = Vector2(0.82, 0.82)
		p.draw_pass_1 = rqm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(1.0, 0.76, 0.42, 0.50)
		mat.albedo_texture = _get_puff_tex()
	elif kind == "sea_spray":
		# Mist torn off the waves (Kamino / Mon Cala). Every shred has its own size and angle and fades in and out.
		p.amount = 60 if is_mob else (110 if is_compact else 170)
		p.lifetime = 2.4
		p.preprocess = 1.2
		pm.emission_box_extents = Vector3(175.0, 30.0, 175.0)
		pm.direction = Vector3(-0.78, 0.14, 0.58).normalized()
		pm.spread = 28.0
		pm.initial_velocity_min = 26.0
		pm.initial_velocity_max = 54.0
		pm.gravity = Vector3(-12.0, -3.5, 8.0)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 6.5
		pm.scale_min = 0.6
		pm.scale_max = 2.8
		pm.angle_min = -28.0
		pm.angle_max = 28.0
		var spray_grad := Gradient.new()
		spray_grad.offsets = PackedFloat32Array([0.0, 0.30, 0.55, 1.0])
		spray_grad.colors = PackedColorArray([
			Color(0.72, 0.82, 0.90, 0.0),
			Color(0.72, 0.82, 0.90, 0.11),
			Color(0.72, 0.82, 0.90, 0.08),
			Color(0.72, 0.82, 0.90, 0.0),
		])
		var spray_ramp := GradientTexture1D.new()
		spray_ramp.gradient = spray_grad
		pm.color_ramp = spray_ramp
		var sqm := QuadMesh.new()
		sqm.size = Vector2(13.0, 4.2)
		p.draw_pass_1 = sqm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
		mat.billboard_keep_scale = true
		mat.vertex_color_use_as_albedo = true
		mat.albedo_texture = _get_puff_tex()
		mat.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_ALPHA
		mat.distance_fade_min_distance = 8.0
		mat.distance_fade_max_distance = 45.0
	elif kind == "snow":
		p.amount = 130 if is_mob else (280 if is_compact else 420)
		p.lifetime = 4.2
		pm.direction = Vector3(0.45, -0.55, 0.2).normalized()
		pm.initial_velocity_min = 12.0
		pm.initial_velocity_max = 28.0
		pm.gravity = Vector3(8.0, -6.5, 4.0)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 3.2
		pm.scale_min = 0.55
		pm.scale_max = 1.25
		var sm := QuadMesh.new()
		sm.size = Vector2(0.48, 0.48)
		p.draw_pass_1 = sm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.billboard_keep_scale = true
		mat.albedo_color = Color(0.92, 0.96, 1.0, 0.72)
		mat.albedo_texture = _get_dot_tex()
	elif kind == "sandstorm":
		# Turbulent wind-whipped golden sand ribbons & grit wisps (ZERO tan-rain sticks!)
		p.amount = 180 if is_mob else (340 if is_compact else 520)
		p.lifetime = 1.85
		p.preprocess = 1.2
		pm.emission_box_extents = Vector3(175.0, 62.0, 175.0)
		pm.direction = Vector3(0.88, -0.06, 0.46).normalized()
		pm.spread = 28.0
		pm.initial_velocity_min = 34.0
		pm.initial_velocity_max = 68.0
		pm.gravity = Vector3(16.0, -2.2, 8.5)
		pm.particle_flag_align_y = true
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 15.5
		pm.turbulence_noise_scale = 2.8
		pm.scale_min = 0.55
		pm.scale_max = 1.25
		var grad_s := Gradient.new()
		grad_s.offsets = PackedFloat32Array([0.0, 0.18, 0.72, 1.0])
		grad_s.colors = PackedColorArray([
			Color(0.96, 0.68, 0.36, 0.0),
			Color(0.96, 0.66, 0.34, 0.34),
			Color(0.86, 0.52, 0.26, 0.26),
			Color(0.76, 0.42, 0.20, 0.0),
		])
		var ramp_s := GradientTexture1D.new()
		ramp_s.gradient = grad_s
		pm.color_ramp = ramp_s
		p.draw_pass_1 = _get_sand_streak_mesh()
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		mat.vertex_color_use_as_albedo = true
		mat.albedo_color = Color(0.98, 0.72, 0.42, 1.0)
		mat.albedo_texture = _get_sand_streak_tex()
	elif kind == "sand_plumes":
		# Subtle low-altitude rushing terracotta dust wisps (never slams opaque quads into cockpit)
		p.amount = 28 if is_mob else (48 if is_compact else 74)
		p.lifetime = 2.6
		p.preprocess = 1.6
		pm.emission_box_extents = Vector3(165.0, 44.0, 165.0)
		pm.direction = Vector3(0.88, 0.03, 0.46).normalized()
		pm.spread = 26.0
		pm.initial_velocity_min = 28.0
		pm.initial_velocity_max = 58.0
		pm.gravity = Vector3(10.0, 0.8, 5.5)
		pm.turbulence_enabled = true
		pm.turbulence_noise_strength = 7.5
		pm.scale_min = 0.65
		pm.scale_max = 1.35
		var grad_p := Gradient.new()
		grad_p.offsets = PackedFloat32Array([0.0, 0.24, 0.68, 1.0])
		grad_p.colors = PackedColorArray([
			Color(0.94, 0.64, 0.34, 0.0),
			Color(0.94, 0.64, 0.34, 0.16),
			Color(0.82, 0.48, 0.24, 0.12),
			Color(0.74, 0.40, 0.20, 0.0),
		])
		var ramp_p := GradientTexture1D.new()
		ramp_p.gradient = grad_p
		pm.color_ramp = ramp_p
		var qm := QuadMesh.new()
		qm.size = Vector2(13.0, 6.5)
		p.draw_pass_1 = qm
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.vertex_color_use_as_albedo = true
		mat.albedo_color = Color(1.0, 0.86, 0.68, 1.0)
		mat.albedo_texture = _get_puff_tex()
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
		mat.albedo_texture = _get_dot_tex()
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
		pm.scale_min = 0.45
		pm.scale_max = 1.20
		var em := QuadMesh.new()
		em.size = Vector2(0.55, 0.55)
		p.draw_pass_1 = em
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		mat.billboard_keep_scale = true
		mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		mat.albedo_color = Color(1.0, 0.64, 0.22, 0.85)
		mat.albedo_texture = _get_dot_tex()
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
	var photo_prim_prefix: String = ""
	var photo_rock_prefix: String = ""
	var photo_uv_sc: float = 0.012
	var photo_bl: float = 0.58
	var enable_hoth_tracks: float = 0.0

	match b:
		"desert", "sand", "jakku", "tatooine":
			biome_id = 0
			if not has_accent:
				eff_accent = Color(0.96, 0.84, 0.58)
			eff_ambient = Color(0.34, 0.38, 0.46)
			eff_haze = Color(0.84, 0.68, 0.50)
			eff_haze_s = 0.28
			photo_prim_prefix = "res://assets/terrain/tatooine_sand"
			photo_rock_prefix = "res://assets/terrain/tatooine_sandstone"
			photo_uv_sc = 0.011
			photo_bl = 0.56
		"obsidian", "mandalore", "glassed":
			biome_id = 1
			if not has_accent:
				eff_accent = Color(1.0, 0.32, 0.04)
			eff_ambient = Color(0.14, 0.15, 0.19)
			eff_haze = Color(0.46, 0.28, 0.20)
			eff_haze_s = 0.32
			photo_prim_prefix = "res://assets/terrain/sullust_basalt"
			photo_rock_prefix = "res://assets/terrain/tython_granite"
			photo_uv_sc = 0.013
			photo_bl = 0.60
		"snow", "ice", "hoth", "starkiller":
			biome_id = 2
			if not has_accent:
				eff_accent = Color(0.62, 0.82, 1.0)
			eff_ambient = Color(0.36, 0.48, 0.68)
			eff_haze = Color(0.76, 0.84, 0.94)
			eff_haze_s = 0.26
			photo_prim_prefix = "res://assets/terrain/hoth_snow"
			photo_rock_prefix = "res://assets/terrain/tython_granite"
			photo_uv_sc = 0.010
			photo_bl = 0.62
			if b == "hoth" or (b == "snow" and _current_theater_id == "hoth"):
				enable_hoth_tracks = 1.0
		"volcanic", "lava", "basalt", "mustafar", "sullust":
			biome_id = 3
			if not has_accent:
				eff_accent = Color(1.0, 0.32, 0.04)
			eff_ambient = Color(0.26, 0.10, 0.06)
			eff_haze = Color(0.30, 0.10, 0.04)
			eff_haze_s = 0.34
			photo_prim_prefix = "res://assets/terrain/sullust_basalt"
			photo_rock_prefix = "res://assets/terrain/sullust_basalt"
			photo_uv_sc = 0.013
			photo_bl = 0.64
		"tropical", "scarif", "island", "jungle", "meadow":
			biome_id = 4
			if not has_accent:
				eff_accent = Color(0.95, 0.92, 0.81)
			eff_ambient = Color(0.26, 0.44, 0.54)
			eff_haze = Color(0.74, 0.90, 0.98)
			eff_haze_s = 0.26
			eff_water_y = -171.0
			photo_prim_prefix = "res://assets/terrain/tython_meadow" if b == "meadow" else "res://assets/terrain/tython_forest"
			photo_rock_prefix = "res://assets/terrain/tatooine_sand"
			photo_uv_sc = 0.014
			photo_bl = 0.62
		"umbara", "shadow", "biolum":
			biome_id = 5
			if not has_accent:
				eff_accent = Color(0.16, 0.72, 0.96)
			eff_ambient = Color(0.06, 0.10, 0.22)
			eff_haze = Color(0.036, 0.052, 0.115)
			eff_haze_s = 0.38
			photo_prim_prefix = "res://assets/terrain/sullust_basalt"
			photo_rock_prefix = "res://assets/terrain/tython_granite"
			photo_uv_sc = 0.013
			photo_bl = 0.55
		"canyon", "sandstone", "geonosis", "mesa", "kessel":
			biome_id = 6
			if not has_accent:
				eff_accent = Color(0.78, 0.36, 0.18)
			eff_ambient = Color(0.42, 0.30, 0.20)
			eff_haze = Color(0.80, 0.48, 0.28)
			eff_haze_s = 0.32
			photo_prim_prefix = "res://assets/terrain/tatooine_sandstone"
			photo_rock_prefix = "res://assets/terrain/tatooine_sand"
			photo_uv_sc = 0.012
			photo_bl = 0.65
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
			photo_prim_prefix = "res://assets/terrain/tython_granite"
			photo_rock_prefix = "res://assets/terrain/sullust_basalt"
			photo_uv_sc = 0.012
			photo_bl = 0.52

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
	mat.set_shader_parameter("hoth_tracks", enable_hoth_tracks)

	var use_photo: float = 0.0
	if not photo_prim_prefix.is_empty():
		var p_alb: Texture2D = _load_terrain_tex_static(photo_prim_prefix + ".jpg")
		var p_nrm: Texture2D = _load_terrain_tex_static(photo_prim_prefix + "_n.jpg")
		var p_rgh: Texture2D = _load_terrain_tex_static(photo_prim_prefix + "_r.jpg")
		var r_alb: Texture2D = _load_terrain_tex_static(photo_rock_prefix + ".jpg") if not photo_rock_prefix.is_empty() else p_alb
		var r_nrm: Texture2D = _load_terrain_tex_static(photo_rock_prefix + "_n.jpg") if not photo_rock_prefix.is_empty() else p_nrm
		var r_rgh: Texture2D = _load_terrain_tex_static(photo_rock_prefix + "_r.jpg") if not photo_rock_prefix.is_empty() else p_rgh
		if p_alb != null:
			mat.set_shader_parameter("photo_primary_alb", p_alb)
			if p_nrm != null:
				mat.set_shader_parameter("photo_primary_nrm", p_nrm)
			if p_rgh != null:
				mat.set_shader_parameter("photo_primary_rgh", p_rgh)
			mat.set_shader_parameter("photo_rock_alb", r_alb if r_alb != null else p_alb)
			if r_nrm != null:
				mat.set_shader_parameter("photo_rock_nrm", r_nrm)
			elif p_nrm != null:
				mat.set_shader_parameter("photo_rock_nrm", p_nrm)
			if r_rgh != null:
				mat.set_shader_parameter("photo_rock_rgh", r_rgh)
			elif p_rgh != null:
				mat.set_shader_parameter("photo_rock_rgh", p_rgh)
			use_photo = 1.0
	mat.set_shader_parameter("use_photo_tex", use_photo)
	mat.set_shader_parameter("photo_uv_scale", photo_uv_sc)
	mat.set_shader_parameter("photo_blend", photo_bl)
	return mat

static func make_distant_atmo_ship_material(
	orig: StandardMaterial3D,
	atmo_col: Color,
	haze_strength: float = 0.52,
	desat: float = 0.45,
	brightness_mul: float = 0.68,
	under_bounce_col: Color = Color(0.0, 0.0, 0.0),
	under_bounce_e: float = 0.0,
	win_col: Color = Color(1.0, 0.88, 0.68),
	win_strength: float = 0.42,
	min_atmo_floor: float = 0.22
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
	mat.set_shader_parameter("under_bounce_col", Color(under_bounce_col.r, under_bounce_col.g, under_bounce_col.b))
	mat.set_shader_parameter("under_bounce_e", maxf(0.0, under_bounce_e))
	mat.set_shader_parameter("min_atmo_floor", clampf(min_atmo_floor, 0.0, 0.65))
	mat.set_shader_parameter("win_col", Color(win_col.r, win_col.g, win_col.b))
	mat.set_shader_parameter("win_strength", clampf(win_strength, 0.0, 2.5))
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
	_static_tex_cache.clear()

func cache_preloaded_texture(p: String, tex: Texture2D) -> void:
	if p.is_empty() or tex == null:
		return
	_tex_cache[p] = tex
	_static_tex_cache[p] = tex

func get_theater_preload_textures(theater: String) -> Array[String]:
	var raw: Array[String] = []
	var p: Dictionary = get_theater_profile(theater)
	var p_tex: String = str(p.get("tex", ""))
	if not p_tex.is_empty():
		raw.append(p_tex)
	var m_tex: String = str(p.get("moon_tex", ""))
	if not m_tex.is_empty():
		raw.append(m_tex)
	var sp_bg: String = str(p.get("space_bg_tex", ""))
	if not sp_bg.is_empty():
		raw.append(sp_bg)
	var sp_mask: String = str(p.get("space_mask_tex", ""))
	if not sp_mask.is_empty():
		raw.append(sp_mask)
	var sky_map := {
		"hoth": "res://assets/skyboxes/sky_hoth.jpg",
		"bespin_sunset": "res://assets/skyboxes/sky_bespin_sunset.jpg",
		"bespin_day": "res://assets/skyboxes/sky_bespin_day.jpg",
		"scarif": "res://assets/skyboxes/sky_scarif.jpg",
		"chandrila": "res://assets/skyboxes/sky_scarif.jpg",
		"corellia": "res://assets/skyboxes/sky_scarif.jpg",
		"thyferra": "res://assets/skyboxes/sky_scarif.jpg",
		"mon_cala": "res://assets/skyboxes/sky_scarif.jpg",
		"mon_calamari": "res://assets/skyboxes/sky_scarif.jpg",
		"geonosis": "res://assets/skyboxes/sky_geonosis.jpg",
		"tatooine": "res://assets/skyboxes/sky_tatooine.jpg",
		"kessel": "res://assets/skyboxes/sky_geonosis.jpg",
		"sullust": "res://assets/skyboxes/sky_sullust.jpg",
		"mandalore": "res://assets/skyboxes/sky_mandalore.jpg",
		"jakku": "res://assets/skyboxes/sky_jakku.jpg",
	}
	var s_tex: String = str(sky_map.get(theater, ""))
	if not s_tex.is_empty():
		raw.append(s_tex)
	if theater == "scarif":
		raw.append("res://assets/planets/death_star_1_globe.png")
	if theater in ["bespin_sunset", "bespin_day", "scarif", "hoth", "kamino", "exegol", "mandalore", "geonosis", "umbara", "jakku", "starkiller_base", "mustafar", "sullust", "tatooine", "naboo", "narkina_5", "cato_neimoidia", "eadu", "lothal"]:
		raw.append("res://assets/vfx/cloud_shape_64.png")
		raw.append("res://assets/vfx/cloud_detail_32.png")
		raw.append("res://assets/vfx/cloud_weather_256.png")
	raw.append("res://assets/textures/micro_metal_albedo.jpg")
	raw.append("res://assets/textures/micro_metal_normal.jpg")
	raw.append("res://assets/textures/micro_terrain_albedo.jpg")
	raw.append("res://assets/textures/micro_terrain_normal.jpg")
	if theater == "jakku":
		raw.append("res://assets/terrain/dem/jakku_dem_h16.png")
		raw.append("res://assets/terrain/dem/jakku_macro_albedo.jpg")
	elif theater == "tatooine":
		raw.append("res://assets/terrain/dem/tatooine_dem_h16.png")
		raw.append("res://assets/terrain/dem/tatooine_macro_albedo.jpg")
	elif theater == "hoth":
		raw.append("res://assets/terrain/dem/hoth_dem_h16.png")
		raw.append("res://assets/terrain/dem/hoth_macro_albedo.jpg")
	if theater in ["death_star", "fondor", "endor_executor", "starkiller_base", "supremacy_dqar", "scarif", "jakku", "tatooine"]:
		raw.append("res://assets/textures/imperial_hull_albedo.jpg")
		raw.append("res://assets/textures/deathstar_hull_albedo.jpg")
	var out: Array[String] = []
	var seen: Dictionary = {}
	for tp in raw:
		if tp.is_empty() or seen.has(tp) or _tex_cache.has(tp):
			continue
		if ResourceLoader.exists(tp):
			seen[tp] = true
			out.append(tp)
	return out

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
