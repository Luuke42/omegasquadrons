class_name CockpitLensFX
extends CanvasLayer

# GPU shader-based 2D cockpit/camera lens overlay (order42 LensFX parity):
# - Organic teardrop/pear-shaped refractive glass raindrops biased toward outer canopy rim
# - Smooth radial high-speed wind streaks & elliptical canopy condensation mist (no box seams)
# - Electric silver-white glint on Kamino lightning flashes
# - Silky exponential horizontal anamorphic lens flares on explosions, thunder & boost
# Compatible with both Desktop Forward+ and Mobile Vulkan (no screen-copy texture).
# ZERO trick displays or combo-line overlays. Strictly 7-bit ASCII.

const COCKPIT_RAIN_SHADER := """
shader_type canvas_item;
render_mode blend_mix;

uniform float rain_amount = 0.0;
uniform float speed_factor = 0.0;
uniform float in_cockpit = 0.0;
uniform float lightning_flash = 0.0;
uniform float boost_amount = 0.0;
uniform float sim_time = 0.0;
uniform float aspect = 1.7778;
uniform vec2 flow_offset = vec2(0.0, 0.0);
uniform float radial_phase = 0.0;
uniform vec2 steer_g = vec2(0.0, 0.0);
uniform float steer_roll = 0.0;
uniform vec2 flare_pos = vec2(0.5, 0.48);
uniform vec3 flare_col = vec3(0.52, 0.88, 1.0);
uniform float flare_intensity = 0.0;
uniform float cloud_immersion = 0.0;
uniform vec3 cloud_tint = vec3(0.92, 0.86, 0.78);
uniform vec3 cloud_sun_col = vec3(1.0, 0.90, 0.66);
uniform float breakout_flash = 0.0;
uniform float sandstorm_amount = 0.0;
uniform vec3 sandstorm_col = vec3(0.96, 0.64, 0.34);
uniform float spray_amount = 0.0;
uniform float soot_amount = 0.0;
uniform float heat_shimmer = 0.0;
uniform vec3 heat_col = vec3(1.0, 0.56, 0.22);
uniform float mobile_mode = 0.0;
uniform float preview_locked_u = 0.0;

float h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

vec2 h22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = h21(i);
	float b = h21(i + vec2(1.0, 0.0));
	float c = h21(i + vec2(0.0, 1.0));
	float d = h21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm2(vec2 p) {
	float v = 0.62 * vnoise(p);
	p = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80)) * p * 2.07 + vec2(4.7, -3.1);
	v += 0.38 * vnoise(p);
	return v;
}

// Evaluate one tiled layer of organic refractive pear/teardrop water beads + soft wake trail.
// Returns vec4(shade_mask, sheen_mask, spec_mask, trail_mask)
vec4 drop_layer(vec2 uv_a, vec2 uv01, float grid_scale, float time_val, float speed_f, float seed, float rim_bias, vec2 f_off, float r_phase, vec2 s_g, float s_roll) {
	vec2 centered = uv01 - vec2(0.5);
	float dist_c = length(centered * vec2(1.0, 0.92));
	float rim_keep = mix(1.0, smoothstep(0.14, 0.44, dist_c), rim_bias);

	// Combine gravity + radial outward airflow + lateral/vertical steering G-force + tangential roll swirl
	vec2 dir_out = normalize(centered + vec2(0.0001));
	vec2 grav_v = vec2(0.0, mix(0.45, 0.06, clamp(speed_f, 0.0, 1.0)));
	vec2 air_v = dir_out * (speed_f * (0.38 + dist_c * 0.95));
	vec2 steer_v = vec2(-s_g.x * 0.95, s_g.y * 0.85);
	vec2 roll_v = vec2(-centered.y, centered.x) * (s_roll * 0.80);
	vec2 total_flow = grav_v + air_v + steer_v + roll_v;
	float flow_mag = length(total_flow);
	vec2 flow_dir = flow_mag > 0.001 ? (total_flow / flow_mag) : vec2(0.0, 1.0);

	// Monotonically integrated offsets prevent phase-reversal jitter when decelerating or releasing stick
	vec2 st = uv_a * grid_scale;
	vec2 radial_shift = dir_out * (r_phase * (0.14 + dist_c * 0.34));
	vec2 roll_shift = vec2(-centered.y, centered.x) * (s_roll * 0.32);
	vec2 gv_base = st - f_off * (0.55 * (grid_scale / 11.5)) - radial_shift - roll_shift;
	// Add gentle organic per-column wobble
	float col_id = floor(gv_base.x + seed * 17.3);
	float col_phase = h11(col_id * 3.17 + seed) * 6.2831;
	float cell_y_shift = h11(col_id * 7.91 + seed * 2.1) * 4.0;
	vec2 gv_shifted = gv_base + vec2(0.0, cell_y_shift);

	vec2 id = floor(gv_shifted);
	vec2 f = fract(gv_shifted) - vec2(0.5);

	vec2 rnd = h22(id + vec2(seed * 11.7, seed * 23.1));
	if (rnd.x < 0.28) {
		return vec4(0.0);
	}

	// Life cycle fade so drops appear and vanish softly without popping
	float life_t = fract(time_val * (0.10 + rnd.y * 0.16) + rnd.x * 5.3 + col_phase * 0.1);
	float life_fade = smoothstep(0.0, 0.14, life_t) * (1.0 - smoothstep(0.76, 1.0, life_t));

	// Drop position inside cell with soft organic wobble
	float wx = sin(time_val * 1.4 + col_phase + id.y * 2.1) * 0.08 * (1.0 - clamp(speed_f, 0.0, 1.0) * 0.5);
	vec2 dp = (rnd - vec2(0.5)) * 0.42 + vec2(wx, 0.0);
	vec2 q = f - dp;

	// Elongate directly along combined airflow + steering + roll vector
	vec2 up_dir = -flow_dir;
	vec2 side_dir = vec2(-up_dir.y, up_dir.x);
	float along = dot(q, up_dir);
	float across = dot(q, side_dir);

	// Teardrop / pear shape: 40% finer droplet radii for crisp wet Frostbite canopy glass
	float r_base = mix(0.066, 0.114, rnd.y);
	float flow_k = clamp(flow_mag * 0.72, 0.0, 1.0);
	float stretch = mix(1.16, 2.20, flow_k);
	float taper = 1.0 + clamp(along / max(0.06, r_base * stretch), -0.5, 1.0) * 0.55;
	vec2 pq = vec2(across * taper, along / stretch);
	float d = length(pq);

	// Soft dome body profile
	float body = 1.0 - smoothstep(r_base * 0.62, r_base, d);
	if (body <= 0.001 && along < -r_base) {
		return vec4(0.0);
	}

	// Internal dome normal approximation for physically plausible refraction meniscus
	vec2 n_xy = pq / max(r_base, 0.001);
	float rim_ring = smoothstep(r_base * 0.58, r_base * 0.88, d) * (1.0 - smoothstep(r_base * 0.88, r_base * 1.06, d));
	// Lower-right crisp refraction shadow crescent + upper-left bright sky meniscus
	float light_dot = dot(normalize(n_xy + vec2(0.0001)), normalize(vec2(-0.55, -0.78)));
	float dark_crescent = rim_ring * smoothstep(0.08, 0.86, -light_dot) * 0.52;
	float bright_crescent = rim_ring * smoothstep(0.08, 0.88, light_dot) * 0.82;

	// Tiny crisp specular highlight on upper-left quadrant of droplet
	vec2 sp_off = pq - vec2(-r_base * 0.28, -r_base * 0.22);
	float spec = exp(-dot(sp_off, sp_off) / max(0.00008, r_base * r_base * 0.038));

	// Soft lower internal caustic glow (sky light exiting bottom of water bead)
	vec2 ca_off = pq - vec2(r_base * 0.16, r_base * 0.30);
	float caustic = exp(-dot(ca_off, ca_off) / max(0.0003, r_base * r_base * 0.26)) * body * 0.54;

	// Soft tapered wet moisture wake trail behind the drop (zero hard sticks!)
	float trail_len = mix(0.14, 0.44, flow_k) * (0.65 + 0.55 * rnd.y);
	float trail_along = smoothstep(0.0, r_base * 0.55, along) * (1.0 - smoothstep(r_base * 0.55, trail_len, along));
	float trail_w = r_base * mix(0.32, 0.12, clamp(along / max(0.05, trail_len), 0.0, 1.0));
	float trail_x = exp(-(across * across) / max(0.00016, trail_w * trail_w));
	// Break trail softly into micro-beads
	float bead_mod = 0.45 + 0.55 * smoothstep(0.25, 0.85, sin(along * 52.0 + rnd.x * 12.0));
	float trail = trail_along * trail_x * bead_mod * (0.38 + 0.52 * flow_k);

	float mask = rim_keep * life_fade;
	// Favor crisp refraction meniscus & specular glint rims over opaque grey body fill
	float shade = (body * 0.055 + dark_crescent * 0.44) * mask;
	float sheen = (body * 0.045 + bright_crescent * 0.74 + caustic) * mask;
	float spec_o = (spec * 1.12 + bright_crescent * 0.46) * mask;
	return vec4(shade, sheen, spec_o, trail * mask * 0.44);
}

// Soft radial high-speed wind-sheared rain streaks radiating from steering-shifted vanishing point
float radial_streak_layer(vec2 uv01, float r_phase, float speed_f, vec2 s_g) {
	if (speed_f <= 0.04) {
		return 0.0;
	}
	vec2 vp_shift = vec2(s_g.x * 0.14, -s_g.y * 0.11);
	vec2 p = (uv01 - (vec2(0.5) + vp_shift)) * vec2(aspect, 1.0);
	float r = length(p);
	float ang = (atan(p.y, p.x) + 3.14159265) / 6.28318530;
	float sectors = 58.0;
	float s_id = floor(ang * sectors);
	float s_f = abs(fract(ang * sectors) - 0.5);
	float rnd = h11(s_id * 13.7 + 2.3);
	if (rnd < 0.52) {
		return 0.0;
	}
	float line_w = mix(0.045, 0.085, h11(s_id * 5.3));
	float across = 1.0 - smoothstep(line_w * 0.2, line_w, s_f);
	float radial_coord = r * (3.2 + rnd * 2.0) - r_phase * (1.8 + rnd * 0.8) + rnd * 9.0;
	float seg_id = floor(radial_coord);
	float seg_f = fract(radial_coord);
	float active = step(0.62, h21(vec2(s_id, seg_id)));
	float along = smoothstep(0.0, 0.12, seg_f) * (1.0 - smoothstep(0.45, 0.96, seg_f));
	float rim_env = smoothstep(0.24, 0.72, r) * (1.0 - smoothstep(0.95, 1.24, r));
	return across * along * active * rim_env * clamp(speed_f, 0.0, 1.2);
}

// Fine aerated saltwater sea-spray micro-droplets bursting upward & radially from lower canopy edge
// Returns vec4(shade_mask, sheen_mask, spec_sparkle, radial_tail)
vec4 sea_spray_drop_layer(vec2 uv_a, vec2 uv01, float grid_scale, float time_val, float speed_f, float seed, vec2 f_off, float r_phase, vec2 s_g, float s_roll) {
	vec2 centered = uv01 - vec2(0.5);
	float r_e = length(centered * vec2(1.06, 1.24));
	// Keep center 50% crosshair strictly crystal-clear; bias spray density toward lower canopy & flanks
	float outer_keep = smoothstep(0.31, 0.56, r_e);
	if (outer_keep <= 0.001) {
		return vec4(0.0);
	}
	float lower_w = 0.44 + 0.86 * smoothstep(0.26, 0.94, uv01.y);

	vec2 spray_origin = vec2(0.5 - s_g.x * 0.08, 0.74 + s_g.y * 0.06);
	vec2 burst_vec = uv01 - spray_origin;
	vec2 burst_dir = normalize(burst_vec + vec2(0.0001));
	vec2 steer_v = vec2(-s_g.x * 1.15, s_g.y * 0.90);
	vec2 roll_v = vec2(-centered.y, centered.x) * (s_roll * 0.85);
	vec2 total_flow = burst_dir * (0.58 + speed_f * 1.15) + steer_v + roll_v;
	float flow_mag = length(total_flow);
	vec2 flow_dir = flow_mag > 0.001 ? (total_flow / flow_mag) : vec2(0.0, -1.0);

	vec2 st = uv_a * grid_scale;
	vec2 rad_shift = burst_dir * (r_phase * (0.28 + r_e * 0.52));
	vec2 roll_shift = vec2(-centered.y, centered.x) * (s_roll * 0.28);
	vec2 gv = st - f_off * (0.48 * (grid_scale / 18.5)) - rad_shift - roll_shift;
	vec2 id = floor(gv);
	vec2 f = fract(gv) - vec2(0.5);

	vec2 rnd = h22(id + vec2(seed * 19.3, seed * 37.7));
	if (rnd.x < 0.34) {
		return vec4(0.0);
	}
	float life_t = fract(time_val * (0.22 + rnd.y * 0.34) + rnd.x * 7.9);
	float life_fade = smoothstep(0.0, 0.14, life_t) * (1.0 - smoothstep(0.70, 1.0, life_t));

	vec2 dp = (rnd - vec2(0.5)) * 0.48;
	vec2 q = f - dp;
	vec2 tail_dir = -flow_dir;
	vec2 side_dir = vec2(-tail_dir.y, tail_dir.x);
	float along = dot(q, tail_dir);
	float across = dot(q, side_dir);

	float r_base = mix(0.042, 0.086, rnd.y);
	float flow_k = clamp(flow_mag * 0.65, 0.0, 1.0);
	float stretch = mix(1.18, 2.45, flow_k);
	vec2 pq = vec2(across, along / stretch);
	float d = length(pq);

	float body = 1.0 - smoothstep(r_base * 0.56, r_base, d);
	vec2 n_xy = pq / max(r_base, 0.001);
	float rim_ring = smoothstep(r_base * 0.52, r_base * 0.86, d) * (1.0 - smoothstep(r_base * 0.86, r_base * 1.08, d));
	float l_dot = dot(normalize(n_xy + vec2(0.0001)), normalize(vec2(-0.55, -0.78)));
	float dark_m = rim_ring * smoothstep(0.08, 0.86, -l_dot) * 0.46;
	float bright_m = rim_ring * smoothstep(0.08, 0.88, l_dot) * 0.90;

	vec2 sp_off = pq - vec2(-r_base * 0.24, -r_base * 0.22);
	float spec = exp(-dot(sp_off, sp_off) / max(0.00005, r_base * r_base * 0.032));

	float t_len = mix(0.14, 0.42, flow_k) * (0.65 + 0.55 * rnd.y);
	float t_along = smoothstep(0.0, r_base * 0.48, along) * (1.0 - smoothstep(r_base * 0.48, t_len, along));
	float t_w = r_base * mix(0.28, 0.09, clamp(along / max(0.04, t_len), 0.0, 1.0));
	float t_x = exp(-(across * across) / max(0.00010, t_w * t_w));
	float tail = t_along * t_x * (0.45 + 0.55 * flow_k);

	float mask = outer_keep * lower_w * life_fade;
	return vec4((body * 0.04 + dark_m * 0.42) * mask, (body * 0.06 + bright_m * 0.78) * mask, (spec * 1.35 + bright_m * 0.52) * mask, tail * mask * 0.58);
}

void fragment() {
	vec2 uv01 = UV;
	vec2 uv_a = vec2(uv01.x * aspect, uv01.y);
	vec2 p = (uv01 - vec2(0.5)) * vec2(aspect, 1.0);
	float r_ell = length((uv01 - vec2(0.5)) * vec2(1.06, 1.24));

	vec3 accum_col = vec3(0.0);
	float accum_a = 0.0;

	// 1. Smooth elliptical cockpit canopy condensation mist (ZERO hard box borders!)
	if (rain_amount > 0.01 && in_cockpit > 0.01) {
		float edge_mist = smoothstep(0.38, 0.84, r_ell);
		float n_mist = 0.78 + 0.22 * sin(uv_a.x * 11.0 + sim_time * 0.25) * cos(uv_a.y * 9.0 - sim_time * 0.18);
		float mist_a = edge_mist * n_mist * rain_amount * in_cockpit * (0.20 + lightning_flash * 0.08);
		vec3 mist_col = mix(vec3(0.26, 0.42, 0.58), vec3(0.62, 0.78, 0.95), lightning_flash * 0.65);
		accum_col = mist_col * mist_a;
		accum_a = mist_a;
	}

	// 2. Three fine multi-scale glass raindrop layers + peripheral 3rd-person mask
	// In 1st-person cockpit mode, true 3D canopy-locked raindrops render on cockpit_interior_glass.gdshader
	// so 2D screen overlay dials down to subtle outer slipstream accent unless preview_locked is active.
	if (rain_amount > 0.01) {
		float periph_3p = smoothstep(0.42, 0.92, length((uv01 - vec2(0.5)) * vec2(1.4, 1.0)));
		float rain_area_mask = mix(periph_3p, 1.0, in_cockpit);
		float ck_2d_scale = mix(0.16, 1.0, in_cockpit) * mix(1.0, 0.24, in_cockpit * (1.0 - preview_locked_u));
		float ck_mul = ck_2d_scale * rain_area_mask;
		if (ck_mul > 0.003) {
			vec4 d1 = drop_layer(uv_a, uv01, 11.5, sim_time, speed_factor, 1.0, 0.86, flow_offset, radial_phase, steer_g, steer_roll);
			vec4 d2 = drop_layer(uv_a, uv01, 16.0, sim_time * 1.18 + 3.1, speed_factor * 1.05, 2.0, 0.72, flow_offset * 1.12, radial_phase * 1.08, steer_g, steer_roll);
			vec4 d3 = drop_layer(uv_a, uv01, 24.0, sim_time * 0.92 + 7.4, speed_factor * 0.85, 3.0, 0.58, flow_offset * 0.88, radial_phase * 0.82, steer_g, steer_roll);

			float body_3p_cut = mix(0.18, 1.0, in_cockpit);
			float shade = (d1.x * 0.88 + d2.x * 0.66 + d3.x * 0.44) * rain_amount * ck_mul * body_3p_cut;
			float sheen = (d1.y * 0.92 + d2.y * 0.72 + d3.y * 0.48) * rain_amount * ck_mul * mix(0.32, 1.0, in_cockpit);
			float spec = (d1.z * 1.08 + d2.z * 0.82 + d3.z * 0.58) * rain_amount * ck_mul;
			float trail = (d1.w * 0.84 + d2.w * 0.60 + d3.w * 0.36) * rain_amount * ck_mul * mix(0.45, 1.0, in_cockpit);

			float r_streak = radial_streak_layer(uv01, radial_phase, speed_factor, steer_g) * rain_amount * ck_mul * 0.24;

			// Composite crisp refractive meniscus + specular glint rims without grey blobs
			vec3 dark_tint = vec3(0.02, 0.05, 0.11);
			vec3 water_tint = mix(vec3(0.50, 0.72, 0.92), vec3(0.84, 0.94, 1.0), lightning_flash * 0.65);
			vec3 spec_tint = mix(vec3(0.88, 0.96, 1.0), vec3(1.0, 1.0, 1.0), lightning_flash);

			float sh_a = clamp(shade * 0.36, 0.0, 0.24);
			accum_col = mix(accum_col, dark_tint * sh_a, sh_a);
			accum_a = clamp(accum_a + sh_a * (1.0 - accum_a), 0.0, 1.0);

			float wt_a = clamp(sheen * 0.34 + trail * 0.22 + r_streak * 0.58, 0.0, 0.36);
			accum_col += water_tint * wt_a;
			accum_a = clamp(accum_a + wt_a * (1.0 - accum_a), 0.0, 1.0);

			float sp_a = clamp(spec * (0.58 + lightning_flash * 0.44), 0.0, 0.82);
			accum_col += spec_tint * sp_a;
			accum_a = clamp(accum_a + sp_a * (1.0 - accum_a), 0.0, 1.0);
		}
	}

	// 3. Smooth radial cyan-blue peripheral boost slipstream (zero box edges!)
	if (boost_amount > 0.01) {
		float b_edge = smoothstep(0.42, 0.92, r_ell);
		float b_streak = radial_streak_layer(uv01, radial_phase * 1.45, 1.15, steer_g) * 0.34;
		float b_a = (b_edge * 0.12 + b_streak * 0.18) * boost_amount;
		accum_col += vec3(0.28, 0.80, 1.0) * b_a;
		accum_a = clamp(accum_a + b_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// 3b. Interactive volumetric cloud immersion: rushing peripheral vapor wisps + sunlit breakout bloom (Proposal D)
	if (cloud_immersion > 0.01) {
		float c_edge = smoothstep(0.18, 0.86, r_ell);
		float c_streak = radial_streak_layer(uv01, radial_phase * 1.18, max(speed_factor, 0.52), steer_g);
		float wisp_a = 0.5 + 0.5 * sin(uv_a.x * 5.2 + sim_time * 1.65 - flow_offset.x * 1.4) * cos(uv_a.y * 4.4 - sim_time * 1.35 + flow_offset.y * 1.2);
		float wisp_b = 0.5 + 0.5 * sin(uv_a.x * 11.5 - sim_time * 2.4 + uv_a.y * 6.8);
		float mist_body = (c_edge * (0.28 + 0.24 * wisp_a) + (1.0 - c_edge) * 0.09 * wisp_b + c_streak * 0.30) * cloud_immersion;
		float cm_a = clamp(mist_body * mix(0.68, 0.96, in_cockpit), 0.0, 0.42);
		vec3 cm_col = mix(cloud_tint, cloud_sun_col, c_streak * 0.42 + wisp_b * 0.22);
		accum_col += cm_col * cm_a;
		accum_a = clamp(accum_a + cm_a * (1.0 - accum_a), 0.0, 1.0);
	}
	if (breakout_flash > 0.005) {
		float br_ring = smoothstep(0.08, 0.82, r_ell);
		float br_core = exp(-dot(p, p) * 2.4) * 0.36;
		float br_a = clamp((br_ring * 0.24 + br_core) * breakout_flash, 0.0, 0.40);
		accum_col += cloud_sun_col * br_a * 1.18;
		accum_a = clamp(accum_a + br_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// 3c. Geonosis Battlefront II (2017) Sandstorm outer-periphery wind-sheared dust veil & silky airborne grit streaks
	// Strictly outer-rim masked in cockpit so dashboard, struts & center gunsight stay 100% crisp and clear!
	if (sandstorm_amount > 0.01) {
		float s_edge = smoothstep(mix(0.28, 0.46, in_cockpit), 0.96, r_ell);
		vec2 g_uv = vec2(uv_a.x * 1.0 + uv_a.y * 0.16 - steer_g.x * 0.18, uv_a.y * 1.0 - uv_a.x * 0.16 + steer_g.y * 0.12);
		float band1 = 0.5 + 0.5 * sin(g_uv.x * 3.6 - sim_time * 4.8 + sin(g_uv.y * 5.0 + sim_time * 1.4) * 1.2);
		float band2 = 0.5 + 0.5 * sin(g_uv.x * 9.2 - sim_time * 9.6 - g_uv.y * 3.8);
		float streak_s = radial_streak_layer(uv01, radial_phase * 1.38, max(speed_factor, 0.72), steer_g);
		// Ultra-fine horizontal/diagonal motion-blurred sand threads (ZERO round snow-like dots!)
		vec2 grit_uv = vec2(g_uv.x * 6.5 - sim_time * 12.5, g_uv.y * 38.0 + sin(g_uv.x * 3.2) * 0.7);
		vec2 gid = floor(grit_uv);
		vec2 gf = fract(grit_uv) - vec2(0.5);
		vec2 grnd = h22(gid + vec2(17.3, 41.9));
		float g_active = step(0.84, grnd.x);
		vec2 gq = gf - (grnd - vec2(0.5)) * 0.38;
		float grit_streak = exp(-(gq.x * gq.x * 1.8 + gq.y * gq.y * 165.0) * 6.5) * g_active;
		float grit_mask = s_edge * mix(0.68, 0.58, in_cockpit);
		float sand_veil = (s_edge * (0.16 + 0.14 * band1 + 0.08 * band2) + streak_s * 0.18) * sandstorm_amount;
		float sa = clamp(sand_veil * mix(0.76, 0.52, in_cockpit), 0.0, mix(0.24, 0.14, in_cockpit));
		vec3 s_rgb = mix(sandstorm_col * 0.86, vec3(1.0, 0.82, 0.50), band2 * 0.40 + streak_s * 0.42);
		accum_col += s_rgb * sa;
		accum_a = clamp(accum_a + sa * (1.0 - accum_a), 0.0, 1.0);
		float ga = clamp(grit_streak * grit_mask * sandstorm_amount * mix(0.18, 0.22, in_cockpit), 0.0, 0.24);
		accum_col += vec3(0.98, 0.76, 0.44) * ga;
		accum_a = clamp(accum_a + ga * (1.0 - accum_a), 0.0, 1.0);
	}

	// 3d. Low-Altitude Ocean Sea-Spray: aerated lower-edge saltwater mist + glittering radial micro-droplets (Pillar 4B)
	if (spray_amount > 0.01) {
		float sp_ck = mix(0.42, 1.0, in_cockpit);
		float sp_rim = smoothstep(0.32, 0.72, r_ell);
		// Strictly biased toward lower canopy arch & side glass where wave spray whips up (zero upper-sky wash!)
		float lower_arch = smoothstep(0.40, 0.96, uv01.y);
		float side_arch = smoothstep(0.28, 0.52, abs(uv01.x - 0.5)) * smoothstep(0.26, 0.72, uv01.y);
		float mist_zone = clamp(sp_rim * (lower_arch * 0.92 + side_arch * 0.55), 0.0, 1.0);

		vec2 dir_out_s = normalize((uv01 - vec2(0.5, 0.74)) + vec2(0.0001));
		vec2 mist_uv = uv_a * 5.2 - dir_out_s * (radial_phase * 0.85) - flow_offset * 0.45 + vec2(-steer_g.x * 0.34, steer_g.y * 0.24);
		float mist_n = fbm2(mist_uv);
		float mist_fine = vnoise(uv_a * 13.0 - dir_out_s * (radial_phase * 1.45) + vec2(sim_time * 0.55, -sim_time * 0.42));
		float foam_wisp = smoothstep(0.30, 0.86, mist_n * 0.62 + mist_fine * 0.38);
		float sp_streak = radial_streak_layer(uv01, radial_phase * 1.38, max(speed_factor, 0.52), steer_g) * clamp(0.32 + 0.85 * lower_arch + 0.35 * side_arch, 0.0, 1.0);

		vec3 mist_rgb = mix(vec3(0.62, 0.86, 0.96), vec3(0.95, 0.99, 1.0), clamp(foam_wisp * 0.68 + lightning_flash * 0.40, 0.0, 1.0));
		float mist_a = clamp((mist_zone * (0.10 + 0.24 * foam_wisp) + sp_streak * sp_rim * 0.34) * spray_amount * sp_ck, 0.0, mix(0.20, 0.34, in_cockpit));
		accum_col += mist_rgb * mist_a;
		accum_a = clamp(accum_a + mist_a * (1.0 - accum_a), 0.0, 1.0);

		// Crisp glittering radial sea-spray micro-droplets bursting upward from lower canopy edge
		vec4 sd1 = sea_spray_drop_layer(uv_a, uv01, 16.0, sim_time, speed_factor, 4.1, flow_offset, radial_phase, steer_g, steer_roll);
		vec4 sd2 = mobile_mode > 0.5 ? vec4(0.0) : sea_spray_drop_layer(uv_a, uv01, 25.0, sim_time * 1.15 + 2.7, speed_factor * 1.08, 7.3, flow_offset * 1.10, radial_phase * 1.12, steer_g, steer_roll);
		float sp_shd = (sd1.x * 1.05 + sd2.x * 0.74) * spray_amount * sp_ck;
		float sp_shn = (sd1.y * 1.10 + sd2.y * 0.82) * spray_amount * sp_ck;
		float sp_glt = (sd1.z * 1.35 + sd2.z * 1.02) * spray_amount * sp_ck;
		float sp_tal = (sd1.w * 1.00 + sd2.w * 0.72) * spray_amount * sp_ck;

		float s_dk_a = clamp(sp_shd * 0.44, 0.0, 0.30);
		accum_col = accum_col * (1.0 - s_dk_a) + vec3(0.02, 0.06, 0.12) * s_dk_a;
		accum_a = clamp(accum_a + s_dk_a * (1.0 - accum_a), 0.0, 1.0);

		float s_wt_a = clamp(sp_shn * 0.44 + sp_tal * 0.34, 0.0, 0.44);
		accum_col += mix(vec3(0.72, 0.90, 0.99), vec3(0.97, 0.99, 1.0), lightning_flash * 0.5) * s_wt_a;
		accum_a = clamp(accum_a + s_wt_a * (1.0 - accum_a), 0.0, 1.0);

		float s_sp_a = clamp(sp_glt * (0.76 + lightning_flash * 0.30), 0.0, 0.88);
		accum_col += vec3(0.96, 1.0, 1.0) * s_sp_a;
		accum_a = clamp(accum_a + s_sp_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// 3e. Combat Soot / Carbon Scorch Wisps & Warm Glowing Ash Specks (strictly outer perimeter; center 50% clear!)
	if (soot_amount > 0.008) {
		float soot_rim = smoothstep(0.42, 0.86, r_ell);
		if (soot_rim > 0.002) {
			vec2 c_soot = (uv01 - vec2(0.5)) * vec2(aspect, 1.0);
			vec2 ash_dir = normalize(c_soot + vec2(0.0001));
			vec2 drift_s = ash_dir * (radial_phase * 0.28) + flow_offset * 0.24 + vec2(-steer_g.x * 0.20, steer_g.y * 0.14);
			// Seamless anisotropic multi-octave smoky tendrils (zero atan seam, zero hard folded edges!)
			vec2 s_rad_uv = vec2(dot(c_soot, ash_dir) * 2.6 - radial_phase * 0.18, dot(c_soot, vec2(-ash_dir.y, ash_dir.x)) * 5.8);
			float warp_s = fbm2(uv_a * 3.4 - drift_s * 0.85) - 0.5;
			float smoke_lo = fbm2(uv_a * 4.2 - drift_s + vec2(warp_s * 0.42, -warp_s * 0.36));
			float smoke_hi = fbm2(uv_a * 9.5 - drift_s * 1.45 + vec2(-warp_s * 0.35, warp_s * 0.28));
			float wisp_ray = vnoise(s_rad_uv * 0.65 + uv_a * 2.4 - drift_s * 0.9);
			float raw_wisp = smoke_lo * 0.48 + smoke_hi * 0.32 + wisp_ray * 0.20;
			float tendrils = pow(smoothstep(0.32, 0.88, raw_wisp), 1.35);
			float st_a = clamp(tendrils * soot_rim * soot_amount * mix(0.44, 0.72, in_cockpit), 0.0, mix(0.24, 0.38, in_cockpit));
			vec3 soot_rgb = mix(vec3(0.14, 0.075, 0.038), vec3(0.024, 0.020, 0.018), smoothstep(0.18, 0.80, tendrils));
			accum_col = accum_col * (1.0 - st_a) + soot_rgb * st_a;
			accum_a = clamp(accum_a + st_a * (1.0 - accum_a), 0.0, 1.0);

			// Tiny warm glowing ash / ember specks whipping off the outer canopy perimeter
			vec2 ash_gv = uv_a * 16.5 - ash_dir * (radial_phase * 1.15) - flow_offset * 0.65 + vec2(-steer_g.x * 0.45, steer_g.y * 0.35);
			vec2 aid = floor(ash_gv);
			vec2 af = fract(ash_gv) - vec2(0.5);
			vec2 arnd = h22(aid + vec2(31.7, 53.1));
			if (arnd.x > 0.70) {
				vec2 aq = af - (arnd - vec2(0.5)) * 0.46;
				vec2 a_side = vec2(-ash_dir.y, ash_dir.x);
				float a_al = dot(aq, ash_dir);
				float a_ac = dot(aq, a_side);
				float ember_d = length(vec2(a_ac * 1.65, a_al * 0.50));
				float ember = (1.0 - smoothstep(0.040, 0.120, ember_d));
				float ember_core = (1.0 - smoothstep(0.012, 0.046, ember_d));
				float flicker = 0.62 + 0.38 * sin(sim_time * (8.0 + arnd.y * 10.0) + arnd.x * 24.0);
				float em_a = clamp((ember * 0.85 + ember_core * 0.55) * flicker * soot_rim * soot_amount * mix(0.60, 0.98, in_cockpit), 0.0, 0.86);
				vec3 em_col = mix(vec3(1.0, 0.44, 0.08), vec3(1.0, 0.90, 0.46), clamp(arnd.y * 0.6 + ember_core * 0.65, 0.0, 1.0));
				accum_col += em_col * em_a;
				accum_a = clamp(accum_a + em_a * (1.0 - accum_a), 0.0, 1.0);
			}
		}
	}

	// 3f. Thermal Heat-Shimmer / Blast Ripples & Iridescent Rim Glint (organic convection waves; center clear!)
	if (heat_shimmer > 0.008) {
		float heat_rim = smoothstep(0.42, 0.86, r_ell);
		if (heat_rim > 0.002) {
			vec2 h_uv = uv_a * 4.6 + vec2(-steer_g.x * 0.22, sim_time * 1.85);
			float h_warp = mobile_mode > 0.5 ? vnoise(h_uv) : fbm2(h_uv);
			float h_break = fbm2(uv_a * 3.1 - vec2(sim_time * 0.45, sim_time * 0.85));
			// Broken rising refractive convection wave ribbons (zero concentric target rings!)
			float conv1 = 0.5 + 0.5 * sin(uv_a.y * 26.0 + sim_time * 7.8 + h_warp * 3.6 + uv_a.x * 4.5);
			float conv2 = 0.5 + 0.5 * sin((uv_a.y * 16.0 - uv_a.x * 7.2) + sim_time * 6.2 - h_warp * 3.1);
			float wave_patch = smoothstep(0.28, 0.84, h_break);
			float sharp_ridge = pow(clamp(conv1 * 0.58 + conv2 * 0.42, 0.0, 1.0), 3.6) * wave_patch;
			float soft_glint = smoothstep(0.42, 0.88, h_warp * 0.65 + conv1 * 0.35) * wave_patch * 0.32;

			// Warm thermal amber-copper glass glint with delicate thin-film iridescence on peaks
			float irid_ph = conv1 * 2.2 + h_warp * 2.4;
			vec3 irid_tint = vec3(
				0.96 + 0.04 * sin(irid_ph),
				0.66 + 0.22 * sin(irid_ph + 1.4),
				0.34 + 0.24 * sin(irid_ph + 3.0)
			);
			vec3 therm_rgb = mix(heat_col, mix(vec3(1.0, 0.86, 0.56), irid_tint, 0.45), clamp(sharp_ridge * 0.75, 0.0, 0.82));
			float h_a = clamp((sharp_ridge * 0.30 + soft_glint * 0.22) * heat_rim * heat_shimmer * mix(0.55, 0.92, in_cockpit), 0.0, mix(0.18, 0.30, in_cockpit));
			accum_col += therm_rgb * h_a;
			accum_a = clamp(accum_a + h_a * (1.0 - accum_a), 0.0, 1.0);
		}
	}

	// 4. Silky Panavision horizontal sapphire anamorphic lens flare + explosion pulse
	if (flare_intensity > 0.002) {
		vec2 fp = (uv01 - flare_pos) * vec2(aspect, 1.0);
		float anam_pulse = 0.90 + 0.10 * sin(sim_time * 22.0);
		float streak_wide = exp(-abs(fp.y) * 92.0) * exp(-abs(fp.x) * 1.95) * anam_pulse;
		float streak_core = exp(-abs(fp.y) * 58.0) * exp(-abs(fp.x) * 3.8);
		float core_h = exp(-dot(fp, fp) * 28.0);
		float halo = exp(-dot(fp, fp) * 7.5) * 0.22;
		vec3 sapphire = vec3(0.42, 0.78, 1.0);
		vec3 f_rgb = sapphire * (streak_wide * 0.86) + flare_col * (streak_core * 0.56 + halo) + vec3(1.0, 0.98, 0.94) * (core_h * 0.76 + streak_core * 0.26);
		float f_a = clamp((streak_wide * 0.42 + streak_core * 0.36 + core_h * 0.40 + halo * 0.26) * flare_intensity, 0.0, 0.68);
		accum_col += f_rgb * flare_intensity * 0.62;
		accum_a = clamp(accum_a + f_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// Convert accumulated premultiplied RGB safely to straight alpha for blend_mix
	vec3 out_rgb = accum_a > 0.001 ? clamp(accum_col / accum_a, vec3(0.0), vec3(1.0)) : vec3(0.0);
	COLOR = vec4(out_rgb, clamp(accum_a, 0.0, 0.86));
}
"""

const BATTLEFRONT_FILMIC_SHADER := """
shader_type canvas_item;
render_mode blend_mix;

// Star Wars Battlefront II (2017) Frostbite Panavision Optical Post-Filter:
// - Smooth elliptical anamorphic lens vignette with per-theater shadow tint
// - Native-pixel 24fps 35mm cinema film grain (fine organic silver-halide texture)
// - Subtle sunlit atmospheric edge halation on dusty/icy worlds
// Strictly zero screen-copy texture for 100% Desktop Forward+ & Android Mali-G52 safety!
uniform float sim_time = 0.0;
uniform float vignette_strength = 0.28;
uniform float grain_strength = 0.042;
uniform float boost_amount = 0.0;
uniform vec3 vignette_tint = vec3(0.04, 0.025, 0.015);
uniform vec3 edge_glow_col = vec3(0.95, 0.62, 0.34);
uniform float edge_glow_strength = 0.045;
uniform float grain_warmth = 0.22;

float bf_hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void fragment() {
	vec2 uv01 = UV;
	vec2 c_uv = uv01 - vec2(0.5);
	// Anamorphic 2.39:1-inspired elliptical optical falloff (clear center, cinematic dark corners)
	float r_ell = length(c_uv * vec2(1.08, 1.24));
	float vig_raw = smoothstep(0.38, 1.18, r_ell);
	float vig = pow(vig_raw, 1.48) * clamp(vignette_strength + boost_amount * 0.075, 0.0, 0.62);

	// 24fps quantized 35mm film-stock grain at native 1:1 fragment pixel resolution
	float frame_seed = floor(sim_time * 24.0);
	vec2 px = floor(FRAGCOORD.xy);
	float g1 = bf_hash12(px + vec2(frame_seed * 17.31, frame_seed * 41.17));
	float g2 = bf_hash12(px * 0.5 + vec2(frame_seed * 29.73 + 11.1, frame_seed * 13.57 + 7.4));
	// Triangular PDF centered at 0.0 for organic fine 35mm cinema grain (no harsh salt-and-pepper)
	float g_tri = (g1 + g2) - 1.0;
	float g_edge_weight = mix(0.76, 1.28, vig_raw);
	float g_amp = abs(g_tri) * grain_strength * g_edge_weight;
	vec3 grain_hi = mix(vec3(0.96, 0.95, 0.94), edge_glow_col, grain_warmth);
	vec3 grain_lo = vignette_tint * 0.65;
	vec3 grain_col = (g_tri >= 0.0) ? grain_hi : grain_lo;

	// Subtle sunlit upper-periphery Panavision dust halation (adds Frostbite atmosphere without haze washout)
	float top_arc = smoothstep(0.42, 1.12, length((uv01 - vec2(0.5, 0.68)) * vec2(1.05, 1.15))) * (1.0 - smoothstep(0.0, 0.62, uv01.y));
	float glow_a = top_arc * edge_glow_strength;

	// Premultiplied straight-alpha blend composition
	vec3 acc_rgb = vignette_tint * vig;
	float acc_a = vig;

	acc_rgb += edge_glow_col * glow_a;
	acc_a = clamp(acc_a + glow_a * (1.0 - acc_a), 0.0, 1.0);

	acc_rgb += grain_col * g_amp;
	acc_a = clamp(acc_a + g_amp * (1.0 - acc_a), 0.0, 1.0);

	vec3 out_rgb = acc_a > 0.0005 ? clamp(acc_rgb / acc_a, vec3(0.0), vec3(1.0)) : vec3(0.0);
	COLOR = vec4(out_rgb, clamp(acc_a, 0.0, 0.68));
}
"""

var _filmic_rect: ColorRect = null
var _filmic_mat: ShaderMaterial = null
var _filmic_enabled: bool = true
var _filmic_theater: String = "default"
var _vignette_strength: float = 0.28
var _grain_strength: float = 0.042
var _vignette_tint: Color = Color(0.03, 0.025, 0.025)
var _edge_glow_col: Color = Color(0.92, 0.72, 0.48)
var _edge_glow_strength: float = 0.025
var _grain_warmth: float = 0.16

var _rect: ColorRect = null
var _mat: ShaderMaterial = null
var _flares: Array[Dictionary] = []
var _rain_blend: float = 0.0
var _boost_blend: float = 0.0
var _speed: float = 0.0
var _in_cockpit: bool = false
var _lightning_flash: float = 0.0
var _sim_time: float = 0.0
var _steer_vel: Vector2 = Vector2.ZERO
var _steer_roll_s: float = 0.0
var _flow_offset: Vector2 = Vector2.ZERO
var _radial_phase: float = 0.0
var _preview_locked: bool = false
var _cloud_density: float = 0.0
var _cloud_density_raw: float = 0.0
var _cloud_tint: Color = Color(0.92, 0.86, 0.78)
var _cloud_sun_col: Color = Color(1.0, 0.90, 0.66)
var _breakout_flash: float = 0.0
var _was_in_dense_cloud: bool = false
var _sandstorm_blend: float = 0.0
var _sandstorm_raw: float = 0.0
var _sandstorm_col: Color = Color(0.96, 0.64, 0.34)
var _spray_blend: float = 0.0
var _ocean_spray_raw: float = 0.0
var _soot_amount: float = 0.0
var _ambient_soot_raw: float = 0.0
var _ambient_soot_blend: float = 0.0
var _heat_burst: float = 0.0
var _heat_burst_col: Color = Color(1.0, 0.56, 0.22)
var _ambient_heat_raw: float = 0.0
var _ambient_heat_blend: float = 0.0
var _ambient_heat_col: Color = Color(1.0, 0.48, 0.16)
var _last_weather_tick_frame: int = -1
var _weather_dirty: bool = false

func _ready() -> void:
	layer = 16
	_filmic_rect = ColorRect.new()
	_filmic_rect.name = "FilmicLensOverlay"
	_filmic_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_filmic_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_filmic_rect.color = Color(1.0, 1.0, 1.0, 1.0)
	var fsh := Shader.new()
	fsh.code = BATTLEFRONT_FILMIC_SHADER
	_filmic_mat = ShaderMaterial.new()
	_filmic_mat.shader = fsh
	_filmic_rect.material = _filmic_mat
	_filmic_rect.visible = _filmic_enabled
	add_child(_filmic_rect)

	_rect = ColorRect.new()
	_rect.name = "CockpitRainOverlay"
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_rect.color = Color(1.0, 1.0, 1.0, 1.0)
	var sh := Shader.new()
	sh.code = COCKPIT_RAIN_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	_rect.material = _mat
	_rect.visible = false
	add_child(_rect)
	set_filmic_profile(_filmic_theater)
	_push_uniforms()

func set_filmic_profile(theater_id: String) -> void:
	var tid: String = theater_id.strip_edges().to_lower()
	_filmic_theater = tid
	var mob_grain_mul: float = 0.62 if SquadronState.is_mobile_mode() else 1.0
	if tid in ["geonosis", "tatooine", "jakku"]:
		# Battlefront II (2017) Geonosis / Desert Cinema Grade: warm umber vignette + subtle 35mm grain + bleached dust edge halation
		_vignette_strength = 0.28 if tid == "geonosis" else 0.30
		_grain_strength = (0.036 if tid == "geonosis" else 0.042) * mob_grain_mul
		_vignette_tint = Color(0.036, 0.018, 0.016) if tid == "geonosis" else Color(0.055, 0.024, 0.012)
		_edge_glow_col = Color(1.0, 0.78, 0.50) if tid == "geonosis" else Color(0.98, 0.64, 0.34)
		_edge_glow_strength = 0.024 if tid == "geonosis" else 0.042
		_grain_warmth = 0.28 if tid == "geonosis" else 0.36
	elif tid in ["hoth", "starkiller_base"]:
		# Crisp Episode V / VII arctic bleach-bypass Panavision optical framing
		_vignette_strength = 0.25
		_grain_strength = 0.036 * mob_grain_mul
		_vignette_tint = Color(0.014, 0.024, 0.044)
		_edge_glow_col = Color(0.80, 0.90, 1.0)
		_edge_glow_strength = 0.018
		_grain_warmth = 0.10
	elif tid in ["kamino", "exegol", "umbara"]:
		# Storm-noir cinema vignette + crisp silver-halide rain grain
		_vignette_strength = 0.32
		_grain_strength = 0.042 * mob_grain_mul
		_vignette_tint = Color(0.010, 0.018, 0.034)
		_edge_glow_col = Color(0.46, 0.72, 0.96)
		_edge_glow_strength = 0.022
		_grain_warmth = 0.10
	elif tid in ["mandalore", "mustafar", "sullust"]:
		# Volcanic ash-ember noir vignette + high-contrast 35mm stock
		_vignette_strength = 0.34
		_grain_strength = 0.044 * mob_grain_mul
		_vignette_tint = Color(0.034, 0.014, 0.014)
		_edge_glow_col = Color(1.0, 0.42, 0.14)
		_edge_glow_strength = 0.034
		_grain_warmth = 0.28
	elif tid == "bespin_sunset":
		# Episode V Cloud City golden-hour Panavision: deep plum-mahogany corners + warm coral sunset halation
		_vignette_strength = 0.28
		_grain_strength = 0.036 * mob_grain_mul
		_vignette_tint = Color(0.052, 0.022, 0.036)
		_edge_glow_col = Color(1.0, 0.68, 0.34)
		_edge_glow_strength = 0.032
		_grain_warmth = 0.26
	elif tid == "sinta_glacier":
		# Episode IX Sinta Glacier Colony: deep glacial sapphire-cyan corners + luminous ice-edge refraction framing
		_vignette_strength = 0.28
		_grain_strength = 0.032 * mob_grain_mul
		_vignette_tint = Color(0.008, 0.024, 0.042)
		_edge_glow_col = Color(0.30, 0.88, 1.0)
		_edge_glow_strength = 0.022
		_grain_warmth = 0.06
	elif tid == "narkina_5":
		# Andor Hebrides storm-slate Panavision cinema framing: moody cool slate vignette + fine silver film grain
		_vignette_strength = 0.30
		_grain_strength = 0.038 * mob_grain_mul
		_vignette_tint = Color(0.014, 0.020, 0.028)
		_edge_glow_col = Color(0.64, 0.76, 0.86)
		_edge_glow_strength = 0.016
		_grain_warmth = 0.08
	elif tid in ["bespin_day", "scarif", "mon_cala", "cato_neimoidia"]:
		# Rogue One / Episode III clean optical vignette + restrained 35mm film grain
		_vignette_strength = 0.26 if tid == "cato_neimoidia" else 0.24
		_grain_strength = 0.034 * mob_grain_mul if tid == "cato_neimoidia" else 0.032 * mob_grain_mul
		_vignette_tint = Color(0.018, 0.028, 0.026) if tid == "cato_neimoidia" else Color(0.016, 0.028, 0.034)
		_edge_glow_col = Color(0.92, 0.95, 0.90) if tid == "cato_neimoidia" else Color(0.86, 0.94, 0.98)
		_edge_glow_strength = 0.028 if tid == "cato_neimoidia" else 0.024
		_grain_warmth = 0.18 if tid == "cato_neimoidia" else 0.16
	elif tid in ["death_star", "endor_executor", "hoth_asteroids", "fondor", "atollon"]:
		# Original Trilogy (1977-1983) 35mm Panavision / Kodak 5247 orbital cinema film look
		_vignette_strength = 0.25
		_grain_strength = 0.036 * mob_grain_mul
		_vignette_tint = Color(0.010, 0.013, 0.020)
		_edge_glow_col = Color(0.76, 0.84, 0.94)
		_edge_glow_strength = 0.008
		_grain_warmth = 0.14
	else:
		# Deep Space theaters: clean Panavision vignette + delicate 35mm cinema grain
		_vignette_strength = 0.24
		_grain_strength = 0.030 * mob_grain_mul
		_vignette_tint = Color(0.012, 0.016, 0.028)
		_edge_glow_col = Color(0.68, 0.82, 1.0)
		_edge_glow_strength = 0.012
		_grain_warmth = 0.10
	_push_filmic_uniforms()

func set_filmic_enabled(enabled: bool) -> void:
	_filmic_enabled = enabled
	if _filmic_rect != null:
		_filmic_rect.visible = enabled

# Photo mode: what sits on the glass goes away until the battle moves on, the film look of the map stays
func hide_canopy() -> void:
	_rect.visible = false

func get_film_material() -> ShaderMaterial:
	return _filmic_mat if _filmic_enabled else null

func set_tunnel_framing(factor: float) -> void:
	if _filmic_theater != "sinta_glacier":
		return
	var k: float = clampf(factor, 0.0, 1.0)
	_vignette_strength = lerpf(0.28, 0.37, k)
	_edge_glow_strength = lerpf(0.022, 0.044, k)
	_push_filmic_uniforms()

func get_filmic_state() -> Dictionary:
	return {
		"enabled": _filmic_enabled,
		"theater": _filmic_theater,
		"vignette_strength": _vignette_strength,
		"grain_strength": _grain_strength,
		"edge_glow_strength": _edge_glow_strength,
		"sandstorm_blend": _sandstorm_blend,
	}

func set_sandstorm_intensity(intensity: float, tint: Color = Color(0.96, 0.64, 0.34)) -> void:
	_sandstorm_raw = clampf(intensity, 0.0, 1.0)
	_sandstorm_col = tint
	if _sandstorm_raw > _sandstorm_blend and _sim_time < 0.15:
		_sandstorm_blend = _sandstorm_raw

func set_ocean_spray(amount: float) -> void:
	_ocean_spray_raw = clampf(amount, 0.0, 1.0)
	if _ocean_spray_raw > _spray_blend and _sim_time < 0.15:
		_spray_blend = _ocean_spray_raw
	_weather_dirty = true

func trigger_combat_soot(amount: float = 0.65, heat_burst: float = 0.55, heat_tint: Color = Color(1.0, 0.56, 0.22)) -> void:
	var a_clamped: float = clampf(amount, 0.0, 1.0)
	var h_clamped: float = clampf(heat_burst, 0.0, 1.0)
	_soot_amount = clampf(maxf(_soot_amount, a_clamped) + minf(_soot_amount, a_clamped) * 0.28, 0.0, 1.0)
	if h_clamped > 0.005:
		_heat_burst = clampf(maxf(_heat_burst, h_clamped), 0.0, 1.0)
		_heat_burst_col = heat_tint
	_weather_dirty = true
	if _mat != null:
		_push_uniforms()

func set_ambient_heat_shimmer(amount: float, tint: Color = Color(1.0, 0.48, 0.16)) -> void:
	_ambient_heat_raw = clampf(amount, 0.0, 1.0)
	_ambient_heat_col = tint
	if _ambient_heat_raw > _ambient_heat_blend and _sim_time < 0.15:
		_ambient_heat_blend = _ambient_heat_raw
	_weather_dirty = true

func set_ambient_ash_embers(amount: float) -> void:
	_ambient_soot_raw = clampf(amount, 0.0, 1.0)
	if _ambient_soot_raw > _ambient_soot_blend and _sim_time < 0.15:
		_ambient_soot_blend = _ambient_soot_raw
	_weather_dirty = true

func trigger_canopy_weather_preview(cockpit_mode: bool = true, spray: float = 0.88, soot: float = 0.65, heat: float = 0.68, heat_tint: Color = Color(1.0, 0.56, 0.22), steer_yaw: float = 0.38, steer_pitch: float = -0.16, steer_roll: float = 0.20) -> void:
	_preview_locked = true
	_in_cockpit = cockpit_mode
	_rain_blend = clampf(spray * 0.22, 0.0, 0.30)
	_spray_blend = clampf(spray, 0.0, 1.0)
	_ocean_spray_raw = _spray_blend
	_soot_amount = clampf(soot, 0.0, 1.0)
	_heat_burst = clampf(heat, 0.0, 1.0)
	_heat_burst_col = heat_tint
	_ambient_heat_blend = 0.0
	_ambient_heat_raw = 0.0
	_boost_blend = 0.12
	_speed = 165.0
	_lightning_flash = 0.18
	_steer_vel = Vector2(clampf(steer_yaw, -1.0, 1.0), clampf(steer_pitch, -1.0, 1.0))
	_steer_roll_s = clampf(steer_roll, -1.0, 1.0)
	_flow_offset = Vector2(-_steer_vel.x * 1.1, _steer_vel.y * 0.8 + 0.25)
	_radial_phase = 2.15
	_sim_time = 2.85
	if _rect != null:
		_rect.visible = true
	_push_uniforms()

func get_canopy_weather_state() -> Dictionary:
	return {
		"spray_amount": _spray_blend,
		"soot_amount": _soot_amount,
		"heat_shimmer": clampf(maxf(_ambient_heat_blend, _heat_burst), 0.0, 1.0),
		"heat_burst": _heat_burst,
		"ambient_heat": _ambient_heat_blend,
	}

func _process(delta: float) -> void:
	if _preview_locked:
		return
	var cur_f: int = Engine.get_process_frames()
	if cur_f == _last_weather_tick_frame:
		return
	if _spray_blend <= 0.005 and _ocean_spray_raw <= 0.005 and _soot_amount <= 0.004 and _ambient_soot_blend <= 0.004 and _ambient_soot_raw <= 0.004 and _heat_burst <= 0.004 and _ambient_heat_blend <= 0.004 and _ambient_heat_raw <= 0.004 and not _weather_dirty:
		return
	var dt: float = minf(maxf(delta, 0.0), 0.05)
	_sim_time += dt
	_tick_canopy_weather(dt, 0.0)
	_last_weather_tick_frame = cur_f
	_push_uniforms()

func _tick_canopy_weather(dt: float, spray_target: float) -> void:
	var sp_tgt: float = clampf(maxf(_ocean_spray_raw, spray_target), 0.0, 1.0)
	var sp_rate: float = 5.2 if sp_tgt > _spray_blend else 2.4
	_spray_blend = lerpf(_spray_blend, sp_tgt, 1.0 - exp(-sp_rate * dt))
	if _spray_blend < 0.003 and sp_tgt <= 0.001:
		_spray_blend = 0.0

	# Smooth ~4.5s combat soot decay off canopy perimeter
	if _soot_amount > 0.0:
		_soot_amount = maxf(0.0, _soot_amount - dt * (0.14 + _soot_amount * 0.20))

	# Smooth ~1.4s blast thermal shimmer decay
	if _heat_burst > 0.0:
		_heat_burst = maxf(0.0, _heat_burst - dt * (0.44 + _heat_burst * 0.65))

	var as_rate: float = 3.2 if _ambient_soot_raw > _ambient_soot_blend else 1.8
	_ambient_soot_blend = lerpf(_ambient_soot_blend, _ambient_soot_raw, 1.0 - exp(-as_rate * dt))
	if _ambient_soot_blend < 0.003 and _ambient_soot_raw <= 0.001:
		_ambient_soot_blend = 0.0
	var ah_rate: float = 3.8 if _ambient_heat_raw > _ambient_heat_blend else 2.2
	_ambient_heat_blend = lerpf(_ambient_heat_blend, _ambient_heat_raw, 1.0 - exp(-ah_rate * dt))
	if _ambient_heat_blend < 0.003 and _ambient_heat_raw <= 0.001:
		_ambient_heat_blend = 0.0
	_weather_dirty = false

func _push_filmic_uniforms() -> void:
	if _filmic_mat == null or _filmic_rect == null:
		return
	_filmic_mat.set_shader_parameter("sim_time", _sim_time)
	_filmic_mat.set_shader_parameter("vignette_strength", _vignette_strength)
	_filmic_mat.set_shader_parameter("grain_strength", _grain_strength)
	_filmic_mat.set_shader_parameter("boost_amount", _boost_blend)
	_filmic_mat.set_shader_parameter("vignette_tint", Vector3(_vignette_tint.r, _vignette_tint.g, _vignette_tint.b))
	_filmic_mat.set_shader_parameter("edge_glow_col", Vector3(_edge_glow_col.r, _edge_glow_col.g, _edge_glow_col.b))
	_filmic_mat.set_shader_parameter("edge_glow_strength", _edge_glow_strength)
	_filmic_mat.set_shader_parameter("grain_warmth", _grain_warmth)
	_filmic_rect.visible = _filmic_enabled

func trigger_flare(col: Color, intensity: float = 0.55, norm_pos: Vector2 = Vector2(0.5, 0.48), life: float = 0.36) -> void:
	if _flares.size() >= 6:
		_flares.remove_at(0)
	var sapphire: Color = Color(0.42, 0.78, 1.0)
	var blended_col: Color = col.lerp(sapphire, 0.28)
	_flares.append({
		"col": blended_col,
		"pos": Vector2(clampf(norm_pos.x, 0.05, 0.95), clampf(norm_pos.y, 0.05, 0.95)),
		"intensity": clampf(intensity, 0.0, 1.0),
		"age": 0.0,
		"life": maxf(0.10, life),
	})

func trigger_explosion_glint(intensity: float = 0.48, norm_pos: Vector2 = Vector2(0.5, 0.48), col: Color = Color(0.42, 0.78, 1.0)) -> void:
	trigger_flare(col.lerp(Color(0.42, 0.78, 1.0), 0.55), clampf(intensity, 0.0, 0.85), norm_pos, 0.46)

func set_cloud_immersion(density: float, tint: Color = Color(0.92, 0.86, 0.78), sun_col: Color = Color(1.0, 0.90, 0.66)) -> void:
	var d_clamped: float = clampf(density, 0.0, 1.0)
	if d_clamped >= 0.36:
		_was_in_dense_cloud = true
	elif _was_in_dense_cloud and d_clamped <= 0.16:
		_was_in_dense_cloud = false
		_breakout_flash = 0.92
		trigger_flare(sun_col, 0.44, Vector2(0.5, 0.42), 0.55)
	_cloud_density_raw = d_clamped
	_cloud_tint = tint
	_cloud_sun_col = sun_col

func trigger_rain_preview(cockpit_mode: bool = true, lightning: float = 0.65, steer_yaw: float = 0.55, steer_pitch: float = -0.22, steer_roll: float = 0.28) -> void:
	_preview_locked = true
	_in_cockpit = cockpit_mode
	_rain_blend = 0.95
	_boost_blend = 0.25
	_speed = 158.0
	_lightning_flash = clampf(lightning, 0.0, 1.0)
	_steer_vel = Vector2(clampf(steer_yaw, -1.0, 1.0), clampf(steer_pitch, -1.0, 1.0))
	_steer_roll_s = clampf(steer_roll, -1.0, 1.0)
	_flow_offset = Vector2(-_steer_vel.x * 1.2, _steer_vel.y * 0.9 + 0.35)
	_radial_phase = 1.85
	_sim_time = 2.4
	_flares.clear()
	trigger_flare(Color(0.52, 0.88, 1.0), 0.36, Vector2(0.54, 0.34), 2.0)
	if _rect != null:
		_rect.visible = true
	_push_uniforms()

func get_rain_physics_state() -> Dictionary:
	return {
		"flow_offset": _flow_offset,
		"radial_phase": _radial_phase,
		"steer_g": _steer_vel,
		"steer_roll": _steer_roll_s,
	}

func get_active_flare_glint() -> Dictionary:
	var best_i: float = 0.0
	var best_c: Color = Color(0.52, 0.88, 1.0)
	for f in _flares:
		var age: float = float(f["age"])
		var life: float = maxf(0.05, float(f["life"]))
		var k: float = clampf(1.0 - age / life, 0.0, 1.0)
		var eff: float = float(f["intensity"]) * k * k
		if eff > best_i:
			best_i = eff
			best_c = f["col"]
	return {"intensity": best_i, "color": best_c}

func _push_uniforms() -> void:
	if _mat == null or _rect == null:
		return
	var vp := get_viewport()
	var sz: Vector2 = vp.get_visible_rect().size if vp != null else Vector2(1600.0, 900.0)
	var asp: float = sz.x / maxf(1.0, sz.y)
	var spd_f: float = clampf((_speed - 25.0) / 145.0, 0.0, 1.25) + _boost_blend * 0.28

	var best_f_inten: float = 0.0
	var best_f_pos: Vector2 = Vector2(0.5, 0.48)
	var best_f_col: Color = Color(0.52, 0.88, 1.0)
	for f in _flares:
		var age: float = float(f["age"])
		var life: float = maxf(0.05, float(f["life"]))
		var k: float = clampf(1.0 - age / life, 0.0, 1.0)
		var eff: float = float(f["intensity"]) * k * k
		if eff > best_f_inten:
			best_f_inten = eff
			best_f_pos = f["pos"]
			best_f_col = f["col"]

	_mat.set_shader_parameter("rain_amount", _rain_blend)
	_mat.set_shader_parameter("speed_factor", minf(spd_f, 1.25))
	_mat.set_shader_parameter("in_cockpit", 1.0 if _in_cockpit else 0.0)
	var vr_flash_mul: float = 1.0
	var vrm_lens: Node = get_node_or_null("/root/VRManager") if is_inside_tree() else null
	if vrm_lens != null and bool(vrm_lens.call("is_vr_or_preview")) and bool(vrm_lens.get("vr_reduce_flashes")):
		vr_flash_mul = 0.28
	_mat.set_shader_parameter("lightning_flash", _lightning_flash * vr_flash_mul)
	_mat.set_shader_parameter("boost_amount", _boost_blend)
	_mat.set_shader_parameter("sim_time", _sim_time)
	_mat.set_shader_parameter("aspect", asp)
	_mat.set_shader_parameter("flow_offset", _flow_offset)
	_mat.set_shader_parameter("radial_phase", _radial_phase)
	_mat.set_shader_parameter("steer_g", _steer_vel)
	_mat.set_shader_parameter("steer_roll", _steer_roll_s)
	_mat.set_shader_parameter("flare_pos", best_f_pos)
	_mat.set_shader_parameter("flare_col", Vector3(best_f_col.r, best_f_col.g, best_f_col.b))
	_mat.set_shader_parameter("flare_intensity", best_f_inten * vr_flash_mul)
	_mat.set_shader_parameter("cloud_immersion", _cloud_density)
	_mat.set_shader_parameter("cloud_tint", Vector3(_cloud_tint.r, _cloud_tint.g, _cloud_tint.b))
	_mat.set_shader_parameter("cloud_sun_col", Vector3(_cloud_sun_col.r, _cloud_sun_col.g, _cloud_sun_col.b))
	_mat.set_shader_parameter("breakout_flash", _breakout_flash * vr_flash_mul)
	_mat.set_shader_parameter("sandstorm_amount", _sandstorm_blend)
	_mat.set_shader_parameter("sandstorm_col", Vector3(_sandstorm_col.r, _sandstorm_col.g, _sandstorm_col.b))
	var eff_heat: float = clampf(maxf(_ambient_heat_blend, _heat_burst), 0.0, 1.0)
	var heat_blend_k: float = clampf(_heat_burst / maxf(_heat_burst + _ambient_heat_blend, 0.001), 0.0, 1.0)
	var eff_heat_col: Color = _ambient_heat_col.lerp(_heat_burst_col, heat_blend_k)
	var eff_soot: float = clampf(maxf(_soot_amount, _ambient_soot_blend), 0.0, 1.0)
	_mat.set_shader_parameter("spray_amount", _spray_blend)
	_mat.set_shader_parameter("soot_amount", eff_soot)
	_mat.set_shader_parameter("heat_shimmer", eff_heat)
	_mat.set_shader_parameter("heat_col", Vector3(eff_heat_col.r, eff_heat_col.g, eff_heat_col.b))
	var is_mob_lens: bool = false
	var st_node: Node = get_node_or_null("/root/SquadronState") if is_inside_tree() else null
	if st_node != null and st_node.has_method("is_mobile_mode"):
		is_mob_lens = bool(st_node.call("is_mobile_mode"))
	_mat.set_shader_parameter("mobile_mode", 1.0 if is_mob_lens else 0.0)
	_mat.set_shader_parameter("preview_locked_u", 1.0 if _preview_locked else 0.0)

	_rect.visible = (_rain_blend > 0.01) or (_boost_blend > 0.01) or (best_f_inten > 0.004) or (_cloud_density > 0.01) or (_breakout_flash > 0.005) or (_sandstorm_blend > 0.01) or (_spray_blend > 0.01) or (eff_soot > 0.008) or (eff_heat > 0.008)
	_push_filmic_uniforms()

func update_state(delta: float, rain_target: float, spray_target: float, speed_val: float, in_cockpit: bool, lightning_flash: float = 0.0, boosting: bool = false, steer_yaw: float = 0.0, steer_pitch: float = 0.0, steer_roll: float = 0.0) -> void:
	if _preview_locked:
		_push_uniforms()
		return
	var dt: float = minf(delta, 0.05)
	_sim_time += dt
	_speed = speed_val
	_in_cockpit = in_cockpit
	_lightning_flash = clampf(lightning_flash, 0.0, 1.0)
	var tgt: float = clampf(maxf(rain_target, spray_target * 0.45), 0.0, 1.0)
	var r_rate: float = 3.6 if tgt > _rain_blend else 2.2
	_rain_blend = lerpf(_rain_blend, tgt, 1.0 - exp(-r_rate * dt))
	_tick_canopy_weather(dt, spray_target)
	_last_weather_tick_frame = Engine.get_process_frames()
	var b_tgt: float = 1.0 if boosting else 0.0
	_boost_blend = lerpf(_boost_blend, b_tgt, 1.0 - exp(-6.0 * dt))
	var c_rate: float = 5.4 if _cloud_density_raw > _cloud_density else 3.2
	_cloud_density = lerpf(_cloud_density, _cloud_density_raw, 1.0 - exp(-c_rate * dt))
	var sd_rate: float = 3.8 if _sandstorm_raw > _sandstorm_blend else 2.4
	_sandstorm_blend = lerpf(_sandstorm_blend, _sandstorm_raw, 1.0 - exp(-sd_rate * dt))
	if _breakout_flash > 0.0:
		_breakout_flash = maxf(0.0, _breakout_flash - dt * 1.85)

	var s_k: float = 1.0 - exp(-8.5 * dt)
	_steer_vel.x = lerpf(_steer_vel.x, clampf(steer_yaw, -1.0, 1.0), s_k)
	_steer_vel.y = lerpf(_steer_vel.y, clampf(steer_pitch, -1.0, 1.0), s_k)
	_steer_roll_s = lerpf(_steer_roll_s, clampf(steer_roll, -1.0, 1.0), s_k)

	var spd_f: float = clampf((_speed - 25.0) / 145.0, 0.0, 1.25) + (0.28 if boosting else 0.0)
	_radial_phase += dt * (0.28 + spd_f * 1.45)
	_flow_offset.x += (-_steer_vel.x * 1.45 - _steer_roll_s * 0.55) * dt * (0.55 + minf(spd_f, 1.25) * 0.75)
	_flow_offset.y += (0.24 * (1.0 - minf(spd_f, 1.0) * 0.55) + _steer_vel.y * 1.25) * dt

	for fi in range(_flares.size() - 1, -1, -1):
		_flares[fi]["age"] = float(_flares[fi]["age"]) + dt
		if float(_flares[fi]["age"]) >= float(_flares[fi]["life"]):
			_flares.remove_at(fi)

	_push_uniforms()
