shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_front, fog_disabled;

// Next-Gen 3D world-space volumetric cloud raymarcher (Omega Squadrons v0.19.0):
// Built on felixpy/tailfin optics (Perlin-Worley 3D shape, curl-warped 3D detail,
// dual-rotated weather map, 3-lobe Henyey-Greenstein multi-scattering, Beer-Powder sun march,
// radiance-centroid aerial perspective) PLUS 4 film-grade Star Wars cloudscape architectures:
//   A) Towering Cumulonimbus Anvil Supercells, Cloud Canyons & Crepuscular God Rays (Bespin)
//   B) 3-Altitude Stratified Sky: Low Mist + Mid Cumulus Islands w/ Cloud Wells + High Cirrus
//   C) Eye of the Storm Maelstrom Vortex & Internal 3D Volumetric Sheet-Lightning (Kamino/Exegol)
//   D) Sculpted Fly-Through 3D Cloud Arches & Hollow Tunnels across the combat arena
// Strictly 7-bit ASCII. Forward+ and Forward Mobile Vulkan safe (zero hint_screen_texture).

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

// Proposal A: Cumulonimbus anvil towers, navigable sunlit canyon & diagonal God Rays
uniform float tower_canyon_strength = 0.0;
uniform float canyon_half_w = 460.0;
uniform float godray_strength = 0.0;

// Proposal B: 3-altitude layered sky (low mist + mid cumulus w/ cloud wells + high cirrus)
uniform float layered_sky_strength = 0.0;

// Proposal C: Eye of the Storm / Maelstrom spiral vortex amphitheater
uniform float vortex_eye_strength = 0.0;
uniform vec3 vortex_center = vec3(0.0, 260.0, -640.0);
uniform float vortex_eye_radius = 680.0;

// Proposal D: Sculpted fly-through 3D volumetric cloud arches / hollow tunnels
uniform float tunnel_arch_strength = 0.0;
uniform vec3 arch_a_pos = vec3(-260.0, 170.0, -280.0);
uniform vec3 arch_b_pos = vec3(320.0, 225.0, -780.0);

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

// Sculpted organic navigable 3D volumetric cloud arch / cumulonimbus bridge (strongly domain-warped -> zero geometric ring!)
float eval_cloud_arch(vec3 p, vec3 center, float yaw_rad, float bore_r, float wall_thick, float depth_half, vec4 sn) {
	vec3 q = p - center;
	float cy = cos(yaw_rad);
	float sy = sin(yaw_rad);
	vec3 r = vec3(q.x * cy - q.z * sy, q.y, q.x * sy + q.z * cy);
	// Heavy organic 3D cumulonimbus billowing domain warp so arch reads as wild cloud bridge & flanking thunderheads
	r.x += (sn.g - 0.5) * 115.0 + sin(r.y * 0.015 + r.z * 0.011) * 42.0;
	r.y += (sn.b - 0.5) * 92.0 + cos(r.x * 0.013 - r.z * 0.009) * 34.0;
	r.z += (sn.a - 0.5) * 86.0;
	float along = abs(r.z) / max(depth_half, 1.0);
	if (along > 1.45) {
		return 0.0;
	}
	// Asymmetric broad-shouldered cumulonimbus bridge silhouette (wider pillars, irregular billowing anvil crown)
	float fbm_n = sn.r * 0.54 + sn.g * 0.24 + sn.b * 0.14 + sn.a * 0.08;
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
	vec2 sample_xz = p.xz;

	// Proposal C: Spiral polar domain twist for Eye of the Storm vortex walls
	float eye_r = 9999.0;
	if (vortex_eye_strength > 0.01) {
		vec2 dv = p.xz - vortex_center.xz;
		eye_r = length(dv);
		float twist = (log(max(eye_r, 95.0)) * 2.15 - TIME * 0.042) * vortex_eye_strength;
		float ct = cos(twist);
		float st = sin(twist);
		sample_xz = vortex_center.xz + vec2(dv.x * ct - dv.y * st, dv.x * st + dv.y * ct);
	}

	vec4 w = sample_weather(sample_xz);

	// 3D Perlin-Worley shape field advected with wind
	vec3 wind_off = vec3(TIME * wind_speed * 0.85, 0.0, TIME * wind_speed * 0.36);
	vec3 s_uv = (vec3(sample_xz.x, p.y, sample_xz.y) + vec3(seed_offset.x, 0.0, seed_offset.y) + wind_off) * shape_scale;
	vec4 sn = textureLod(shape_3d, s_uv, 0.0);
	float fbm_s = sn.r * 0.54 + sn.g * 0.24 + sn.b * 0.14 + sn.a * 0.08;

	// Base cumulus profile
	float base_var = (w.a - 0.68) * 0.14;
	float eff_h = clamp((h_raw - base_var) / max(0.32, w.b * 0.92 + 0.18), 0.0, 1.0);
	h_norm = clamp(h_raw, 0.0, 1.0);

	float bot_grad = smoothstep(0.0, 0.16, eff_h);
	float top_grad = 1.0 - smoothstep(0.46, 0.96, eff_h);
	float tower_boost = mix(0.78, 1.18, w.g) * (1.0 + storm_darkening * 0.22);
	float bank_cov = clamp((w.r * 0.82 + w.g * 0.28) * tower_boost, 0.0, 1.0);
	float thresh = clamp(1.0 - coverage, 0.08, 0.84);
	float shaped = smoothstep(thresh * 0.72, thresh * 0.72 + 0.44, fbm_s * (0.42 + 0.72 * bank_cov)) * bot_grad * top_grad;

	// Proposal A: Colossal Cumulonimbus Anvil Towers & Sunlit Cloud Canyon (Bespin)
	float tower_d = 0.0;
	if (tower_canyon_strength > 0.01) {
		float h_t = clamp((p.y - (base_deck_y - 40.0)) / max(260.0, box_max.y - (base_deck_y - 40.0)), 0.0, 1.0);
		// Winding central flight canyon leading from player spawn toward Cloud City
		float canyon_cx = sin(p.z * 0.00145 + 0.55) * 195.0 + cos(p.z * 0.00072) * 85.0;
		float d_canyon = abs(p.x - canyon_cx);
		// Flared anvil overhang widens cloud walls dramatically near the top (h_t = 0.68..0.94)
		float anvil_flare = smoothstep(0.62, 0.86, h_t) * (1.0 - smoothstep(0.88, 1.0, h_t));
		float eff_canyon_w = canyon_half_w * (1.0 - anvil_flare * 0.36);
		float wall_mask = smoothstep(eff_canyon_w * 0.70, eff_canyon_w * 1.48, d_canyon);
		// Tall billowing vertical thunderhead columns clustered along canyon flanks
		float col_cell = clamp(w.g * 0.85 + w.r * 0.42 + anvil_flare * 0.45, 0.0, 1.35);
		float col_v = smoothstep(0.0, 0.14, h_t) * (1.0 - smoothstep(0.76, 0.99, h_t));
		float cauli = smoothstep(0.24, 0.76, fbm_s * (0.58 + 0.64 * col_cell) + anvil_flare * 0.16);
		tower_d = cauli * col_v * wall_mask * (0.72 + 0.46 * anvil_flare) * tower_canyon_strength;
		// Carve extra dramatic canyon vista cleanly down the middle below the anvil overhang
		float canyon_clear = smoothstep(eff_canyon_w * 0.48, eff_canyon_w * 1.05, d_canyon);
		shaped *= mix(1.0, canyon_clear, tower_canyon_strength * smoothstep(base_deck_y + 10.0, base_deck_y + 120.0, p.y) * 0.88);
		h_norm = max(h_norm, h_t * tower_canyon_strength);
	}

	// Proposal B: Multi-Altitude 3-Layer Cloud World (Low Mist + Mid Cumulus Wells + High Cirrus)
	float layer_d = 0.0;
	if (layered_sky_strength > 0.01) {
		// Layer 1 (Low 0.04..0.24): delicate drifting mist ribbons & coastal wisps
		float l1_env = smoothstep(0.03, 0.10, h_raw) * (1.0 - smoothstep(0.15, 0.27, h_raw));
		float l1_d = smoothstep(0.46, 0.82, fbm_s * (0.55 + 0.55 * w.a)) * l1_env * 0.48;

		// Layer 2 (Mid 0.28..0.68): distinct sculptural 3D cumulus islands with giant vertical Cloud Wells!
		float l2_h = clamp((h_raw - 0.28) / 0.40, 0.0, 1.0);
		float l2_env = smoothstep(0.0, 0.18, l2_h) * (1.0 - smoothstep(0.48, 0.96, l2_h));
		float well_mask = smoothstep(0.36, 0.74, w.r); // Crisp open holes looking straight down to islands/glaciers!
		float l2_d = smoothstep(0.30, 0.78, fbm_s * (0.52 + 0.68 * well_mask * (0.7 + 0.5 * w.g))) * l2_env * well_mask * 1.15;

		// Layer 3 (High 0.76..0.98): windswept stretched feathery Cirrus & curved Lenticularis ribbons
		float l3_h = clamp((h_raw - 0.76) / 0.22, 0.0, 1.0);
		float l3_env = smoothstep(0.0, 0.28, l3_h) * (1.0 - smoothstep(0.55, 1.0, l3_h));
		vec3 cir_uv = vec3((p.x + TIME * wind_speed * 2.2) * shape_scale * 0.22, p.y * shape_scale * 1.35, (p.z + p.x * 0.35) * shape_scale * 0.95);
		float cir_n = textureLod(shape_3d, cir_uv, 0.0).r;
		float cir_streak = smoothstep(0.48, 0.84, cir_n * (0.58 + 0.52 * w.b));
		float l3_d = cir_streak * l3_env * 0.56;

		layer_d = max(max(l1_d, l2_d), l3_d) * layered_sky_strength;
		shaped *= (1.0 - layered_sky_strength * 0.78);
	}

	// Proposal C: Eye of the Storm / Maelstrom Supercell Eyewall (Kamino & Exegol)
	float vortex_d = 0.0;
	if (vortex_eye_strength > 0.01) {
		float h_v = clamp((p.y - box_min.y) / box_sz.y, 0.0, 1.0);
		// Funnel wall narrows slightly at top rim to frame the dramatic sunlit/starry storm eye
		float funnel_r = vortex_eye_radius * mix(1.08, 0.78, smoothstep(0.35, 0.95, h_v));
		float wall_in = smoothstep(funnel_r * 0.72, funnel_r * 1.35, eye_r);
		float eye_hole = smoothstep(funnel_r * 0.42, funnel_r * 1.02, eye_r);
		float v_env = smoothstep(0.04, 0.18, h_v) * (1.0 - smoothstep(0.84, 0.99, h_v));
		float spiral_ribs = 0.58 + 0.42 * sin(atan(p.z - vortex_center.z, p.x - vortex_center.x) * 4.0 + log(max(eye_r, 80.0)) * 5.2 - TIME * 0.14);
		vortex_d = smoothstep(0.24, 0.74, fbm_s * (0.62 + 0.52 * w.r * spiral_ribs)) * wall_in * v_env * 1.18 * vortex_eye_strength;
		// Keep central circular eye dramatically open overhead!
		shaped *= mix(1.0, eye_hole, vortex_eye_strength * smoothstep(0.28, 0.72, h_v) * 0.92);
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

	// Carve clear flight corridors around hero landmark & player spawn above lower cloud sea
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

	// Proposal D: Sculpted fly-through 3D volumetric cloud arches / hollow tunnels (added AFTER spawn carve so arches stand proud!)
	if (tunnel_arch_strength > 0.01) {
		float a1 = eval_cloud_arch(p, arch_a_pos, 0.34, 148.0, 142.0, 195.0, sn);
		float a2 = eval_cloud_arch(p, arch_b_pos, -0.46, 162.0, 152.0, 215.0, sn);
		float arch_d = max(a1, a2) * tunnel_arch_strength;
		d = max(d, arch_d);
	}

	if (d <= 0.002) {
		return 0.0;
	}

	// Curl-warped 3D detail erosion for cauliflower wisps (Tailfin)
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
	float shaft_phase = pow(max(cos_theta * 0.5 + 0.5, 0.0), 4.0) * godray_strength;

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
	float godray_acc = 0.0;

	for (int i = 0; i < 64; i++) {
		if (i >= march_steps || t >= t_end || trans < 0.020) {
			break;
		}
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

				// Proposal C: True internal 3D volumetric sheet-lightning scattering inside storm cloud walls!
				if (lightning_intensity > 0.005) {
					float d_lt = length(p - lightning_pos);
					float radial_lt = exp(-d_lt / 780.0);
					float amb_lt = 0.22 + 0.78 * radial_lt;
					lit_col += lightning_col * lightning_intensity * amb_lt * (0.65 + 1.45 * radial_lt);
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
			// Proposal A: Diagonal crepuscular God Rays streaming between towering cloud cliffs!
			if (shaft_phase > 0.015 && t < 3200.0 && (i & 1) == 0) {
				float h_gr = 0.0;
				float occ = sample_cloud_density(p + sdir * 290.0, false, h_gr);
				float sunlit = exp(-occ * 260.0);
				godray_acc += sunlit * trans * (step_len / 2600.0) * shaft_phase;
			}
			t += step_len * 1.32;
		}
	}

	float final_a = clamp(1.0 - trans, 0.0, 1.0);
	float gr_alpha = clamp(godray_acc * 0.52, 0.0, 0.28);
	if (final_a + gr_alpha < 0.004) {
		discard;
	}

	vec3 cloud_col = final_a > 0.004 ? (accum_light / final_a) : sun_tint;
	float avg_dist = hit_dist_sum / max(opac_sum, 0.004);
	float aerial = smoothstep(far_start, far_end, avg_dist);
	cloud_col = mix(cloud_col, haze_col, aerial * aerial_strength);

	vec3 gr_col = sun_tint * top_col * 1.45;
	vec3 out_rgb = mix(cloud_col, gr_col, clamp(gr_alpha / max(final_a + gr_alpha, 0.004), 0.0, 1.0));
	float out_a = clamp(max(final_a, final_a + gr_alpha * (1.0 - final_a)) * opacity, 0.0, 0.985);

	ALBEDO = out_rgb;
	ALPHA = out_a;
}
