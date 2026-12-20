shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_front, fog_disabled;

// True 3D world-space volumetric cloud raymarcher ported from felixpy/tailfin optics & noise
// (Perlin-Worley 3D shape, curl-warped 3D detail, dual-rotated weather map,
//  3-lobe Henyey-Greenstein multi-scattering, Beer-Powder sun march, radiance-centroid haze).
// Strictly 7-bit ASCII. Forward+ and Forward Mobile Vulkan safe (zero hint_screen_texture).

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler3D shape_3d : repeat_enable, filter_linear;
uniform sampler3D detail_3d : repeat_enable, filter_linear;
uniform sampler2D weather_tex : repeat_enable, filter_linear;

uniform vec3 box_min = vec3(-4800.0, -400.0, -5500.0);
uniform vec3 box_max = vec3(4800.0, 320.0, 4100.0);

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
uniform float far_end = 4600.0;
uniform float aerial_strength = 0.78;
uniform float max_ray_dist = 5400.0;
uniform int march_steps = 40;
uniform int sun_steps = 4;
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

vec2 cloud_phase_lobes(float cos_t) {
	// Exact Tailfin 3-lobe primary phase + 2nd-order broad isotropic lobe
	float forward = min(eval_hg(cos_t, 0.83), 4.85);
	float single_l = (forward * 0.38 + eval_hg(cos_t, 0.44) * 0.36 + eval_hg(cos_t, -0.33) * 0.26) * 2.15;
	float second_l = mix(0.079577, eval_hg(cos_t, 0.30), 0.61) * 3.10;
	return vec2(single_l, second_l);
}

vec2 eval_domain_warp(vec2 xz) {
	float wx = sin(dot(xz, vec2(0.00045, 0.00027))) * 95.0
		+ cos(dot(xz, vec2(-0.00036, 0.00054)) + 1.37) * 58.0;
	float wz = cos(dot(xz, vec2(0.00028, -0.00048)) + 0.83) * 98.0
		+ sin(dot(xz, vec2(-0.00052, -0.00033)) + 2.19) * 54.0;
	return vec2(wx, wz);
}

vec4 sample_weather(vec2 world_xz) {
	vec2 pos_w = world_xz + seed_offset + vec2(TIME * wind_speed, TIME * wind_speed * 0.42);
	pos_w += eval_domain_warp(pos_w);
	vec2 uv_a = pos_w * weather_scale;
	vec4 w_a = textureLod(weather_tex, uv_a, 0.0);

	// 37-degree golden-ratio rotation breaks periodicity cleanly (Tailfin)
	float cs = 0.7986355;
	float sn = 0.6018150;
	vec2 rpos = vec2(pos_w.x * cs - pos_w.y * sn, pos_w.x * sn + pos_w.y * cs);
	vec2 uv_b = rpos * (weather_scale * 0.618034) + vec2(0.31, 0.73);
	vec4 w_b = textureLod(weather_tex, uv_b, 0.0);

	float cell_mod = sin(dot(pos_w, vec2(0.00052, -0.00036)) + 0.9) * 0.55
		+ cos(dot(pos_w, vec2(-0.00041, -0.00060)) + 2.3) * 0.45;
	float cov_gain = mix(0.76, 1.24, w_b.r) + cell_mod * 0.08;
	float cov = clamp(w_a.r * cov_gain, 0.0, 1.0);
	float tower = clamp(w_a.g * mix(0.74, 1.28, w_b.g), 0.0, 1.0);
	float top_h = clamp(w_a.b * mix(0.80, 1.20, w_b.b) + cell_mod * 0.07, 0.22, 1.0);
	float fine_m = mix(w_a.a, w_b.a, 0.24);
	return vec4(cov, tower, top_h, fine_m);
}

float sample_cloud_density(vec3 p, bool with_detail, out float h_norm) {
	vec3 box_sz = max(box_max - box_min, vec3(1.0));
	vec3 box_ctr = (box_min + box_max) * 0.5;
	vec2 rel_xz = abs(p.xz - box_ctr.xz) / max(box_sz.xz * 0.5, vec2(1.0));
	float box_edge = max(rel_xz.x, rel_xz.y);
	if (box_edge >= 0.995) {
		h_norm = 0.0;
		return 0.0;
	}
	float edge_fade = 1.0 - smoothstep(0.74, 0.99, box_edge);

	float h_raw = clamp((p.y - box_min.y) / box_sz.y, 0.0, 1.0);
	vec4 w = sample_weather(p.xz);

	// Undulating cloud base and varied dome peak height (Tailfin)
	float base_var = (w.a - 0.68) * 0.14;
	float eff_h = clamp((h_raw - base_var) / max(0.32, w.b * 0.92 + 0.18), 0.0, 1.0);
	h_norm = clamp(h_raw, 0.0, 1.0);

	// 3D Perlin-Worley shape field advected with wind
	vec3 wind_off = vec3(TIME * wind_speed * 0.85, 0.0, TIME * wind_speed * 0.36);
	vec3 s_uv = (p + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off) * shape_scale;
	vec4 sn = textureLod(shape_3d, s_uv, 0.0);
	float fbm_s = sn.r * 0.54 + sn.g * 0.24 + sn.b * 0.14 + sn.a * 0.08;

	// Rounded cumulus vertical profile (flatter condensed base, bulbous domed top)
	float bot_grad = smoothstep(0.0, 0.16, eff_h);
	float top_grad = 1.0 - smoothstep(0.46, 0.96, eff_h);
	float tower_boost = mix(0.78, 1.18, w.g) * (1.0 + storm_darkening * 0.22);
	float bank_cov = clamp((w.r * 0.82 + w.g * 0.28) * tower_boost, 0.0, 1.0);
	float thresh = clamp(1.0 - coverage, 0.08, 0.84);
	float shaped = smoothstep(thresh * 0.72, thresh * 0.72 + 0.44, fbm_s * (0.42 + 0.72 * bank_cov)) * bot_grad * top_grad;

	// Continuous billowing 3D cloud-sea floor (Bespin / Taloraan / Exegol)
	float sea_d = 0.0;
	if (base_deck_strength > 0.01) {
		float sea_wave = (sn.r - 0.5) * 115.0 + (sn.g - 0.5) * 62.0 + (w.r - 0.5) * 86.0;
		float sea_top = base_deck_y + sea_wave;
		float sea_h = 1.0 - smoothstep(sea_top - 64.0, sea_top + 64.0, p.y);
		float sea_floor_fade = smoothstep(box_min.y + 4.0, box_min.y + 48.0, p.y);
		sea_d = sea_h * (0.85 + 0.55 * sn.r) * sea_floor_fade * base_deck_strength;
		h_norm = max(h_norm, clamp((p.y - (base_deck_y - 120.0)) / 320.0, 0.0, 1.0));
	}

	float d = max(shaped, sea_d * 1.12);

	// Carve clear flight corridors around Cloud City & player spawn above the lower cloud sea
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

	if (d <= 0.002) {
		return 0.0;
	}

	// Curl-warped 3D detail erosion for cauliflower wisps (exact Tailfin method)
	if (with_detail) {
		vec3 d_uv = (p + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off * 1.45) * detail_scale;
		vec4 det0 = textureLod(detail_3d, d_uv, 0.0);
		vec3 curl_vec = (det0.gba - vec3(0.5)) * 0.14;
		float det_w = textureLod(detail_3d, d_uv + curl_vec, 0.0).r;
		float erode = mix(0.28, 0.12, smoothstep(0.35, 0.85, d));
		d = smoothstep(det_w * erode, 1.0 - det_w * 0.08, d);
	}

	return clamp(d * edge_fade, 0.0, 1.0) * density_mult;
}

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
	float t_start = max(hit.x, 4.0);
	float t_end = min(hit.y, min(scene_dist, max_ray_dist));
	if (t_end <= t_start + 1.0) {
		discard;
	}

	vec3 sdir = normalize(sun_dir);
	float cos_theta = dot(rd, sdir);
	vec2 phase = cloud_phase_lobes(cos_theta);

	// Interleaved gradient noise jitter (zero horizontal banding slices)
	float ign = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));

	float span = t_end - t_start;
	float n_steps = float(max(march_steps, 8));
	float base_step = span / n_steps;
	float t = t_start + base_step * (0.15 + ign * 0.72);

	vec3 accum_light = vec3(0.0);
	float trans = 1.0;
	float hit_dist_sum = 0.0;
	float opac_sum = 0.0;

	for (int i = 0; i < 64; i++) {
		if (i >= march_steps || t >= t_end || trans < 0.020) {
			break;
		}
		// Gently expand step length farther from camera to stay crisp close up
		float frac = float(i) / n_steps;
		float step_len = base_step * mix(0.62, 1.38, frac);
		vec3 p = ro + rd * t;

		float h_norm = 0.0;
		float d_coarse = sample_cloud_density(p, false, h_norm);
		if (d_coarse > 0.00018) {
			bool use_det = (t < 2900.0);
			float dens = use_det ? sample_cloud_density(p, true, h_norm) : d_coarse;
			if (dens > 0.00012) {
				// Tailfin multi-octave Beer-Powder sun march
				float tau_sun = 0.0;
				float s_dist = 26.0;
				float s_step = 42.0;
				for (int s = 0; s < 4; s++) {
					if (s >= sun_steps) {
						break;
					}
					float h_tmp = 0.0;
					float ds = sample_cloud_density(p + sdir * (s_dist + s_step * 0.5), false, h_tmp);
					tau_sun += ds * s_step;
					s_dist += s_step;
					s_step *= 1.62;
				}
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

				if (lightning_intensity > 0.005) {
					lit_col += lightning_col * lightning_intensity * (0.35 + 0.65 * (1.0 - h_norm));
				}

				float step_trans = exp(-dens * step_len);
				float step_alpha = 1.0 - step_trans;
				float w = trans * step_alpha;
				accum_light += lit_col * w;
				hit_dist_sum += t * w;
				opac_sum += w;
				trans *= step_trans;
			}
			t += step_len;
		} else {
			t += step_len * 1.32;
		}
	}

	float final_a = clamp(1.0 - trans, 0.0, 1.0);
	if (final_a < 0.004) {
		discard;
	}

	vec3 cloud_col = accum_light / max(final_a, 0.004);
	// Radiance-centroid aerial perspective (Tailfin)
	float avg_dist = hit_dist_sum / max(opac_sum, 0.004);
	float aerial = smoothstep(far_start, far_end, avg_dist);
	cloud_col = mix(cloud_col, haze_col, aerial * aerial_strength);

	ALBEDO = cloud_col;
	ALPHA = clamp(final_a * opacity, 0.0, 0.985);
}
