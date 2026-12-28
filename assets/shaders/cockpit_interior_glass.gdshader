shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec4 tint_col : source_color = vec4(0.49, 0.72, 0.92, 1.0);
uniform int cockpit_style = 0; // 0=bubble_hoop, 1=trapezoid, 2=tie_octagonal
uniform vec3 ck_sun_dir = vec3(0.42, 0.72, -0.52);
uniform vec3 ck_sun_col : source_color = vec3(1.0, 0.95, 0.86);
uniform vec3 ck_sky_col : source_color = vec3(0.49, 0.72, 0.92);
uniform vec3 ck_dash_col : source_color = vec3(0.84, 0.64, 0.36);
uniform vec3 ck_muzzle_col : source_color = vec3(1.0, 0.24, 0.18);
uniform float ck_muzzle_int = 0.0;

// Unified 3D-locked canopy eye projection (consistent across all 82 cockpits & VR stereo)
uniform vec3 ck_eye_local = vec3(0.0, 0.0, 0.0);
uniform float ck_fwd_z = -1.0; // -1.0 for normal ship-local (-Z fwd), +1.0 for rot_y=180 awing child

// Live diegetic instrument SubViewport reflection texture
uniform sampler2D dash_refl_tex : source_color, hint_default_black, filter_linear, repeat_disable;
uniform float has_dash_refl = 0.0;

// Dynamic battle damage on canopy glass (0.0 = pristine with fine edge scratches, 1.0 = heavy fractures)
uniform float ck_damage = 0.0;
uniform float ck_hit_flash = 0.0;

// Dynamic Planet <-> Space atmospheric transition effects on canopy glass (mobile-safe procedural)
uniform float ck_reentry = 0.0;
uniform float ck_cloud_mist = 0.0;
uniform float ck_ascent = 0.0;

// Pillar 1: 3D Canopy-Locked Motion-Reactive Raindrops (Stick-Slip + Prograde Drift + Ripples + Laser Refraction)
uniform float ck_rain = 0.0;
uniform float ck_rain_speed = 0.0;
uniform vec2 ck_rain_flow = vec2(0.0, 0.0);
uniform float ck_rain_rad = 0.0;
uniform vec2 ck_rain_g = vec2(0.0, 0.0);
uniform float ck_rain_roll = 0.0;
uniform vec2 ck_prograde = vec2(0.0, 0.0);
uniform float ck_lightning = 0.0;
uniform float ck_shield_frac = 1.0;
uniform float ck_rain_steam = 0.0;
uniform vec3 ck_laser_glint_col : source_color = vec3(1.0, 0.24, 0.18);
uniform float ck_laser_glint_int = 0.0;

// Pillar 2: Dynamic Crystalline Rim Frost / Ice-Flowers (Hoth / Sinta Glacier / Starkiller; melts on Boost/Heat)
uniform float ck_frost = 0.0;

// Pillar 3: Directional 3D Deflector Shield Impact Shockwave (hex lattice ripple from hit direction)
uniform float ck_shd_wave_t = 0.0;
uniform float ck_shd_wave_int = 0.0;
uniform vec2 ck_shd_wave_pos = vec2(0.0, 0.0);
uniform vec3 ck_shd_wave_col : source_color = vec3(0.26, 0.88, 1.0);

// Pillar 4: 3D Canopy Ion EMP Arcs crawling inward from outer canopy struts
uniform float ck_ion_t = 0.0;

varying vec3 v_ck_pos;
varying vec3 v_ck_norm;
varying vec3 v_ck_view;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

float glass_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), f.x),
	           mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), f.x), f.y);
}

float glass_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * glass_n2(p);
		p = rot * p * 2.06 + vec2(1.7, -1.3);
		a *= 0.49;
	}
	return v;
}

float seg_dist(vec2 p, vec2 a, vec2 b) {
	vec2 pa = p - a;
	vec2 ba = b - a;
	float h = clamp(dot(pa, ba) / max(0.000001, dot(ba, ba)), 0.0, 1.0);
	return length(pa - ba * h);
}

float sample_canopy_strut_light(vec3 arm_pos, vec3 sun_dir, int ck_style) {
	vec3 ell_rad = vec3(0.48, 0.45, 0.96);
	vec3 ell_ctr = vec3(0.0, -0.05, 0.16);
	vec3 p0 = (arm_pos - ell_ctr) / ell_rad;
	float r_sq = dot(p0, p0);
	if (r_sq > 1.75) {
		return 1.0;
	}
	vec3 d0 = normalize(sun_dir / ell_rad);
	float bb = dot(p0, d0);
	float cc = r_sq - 1.0;
	float disc = max(bb * bb - cc, 0.0);
	float t_hit = max(-bb + sqrt(disc), 0.0);
	vec3 hit_u = p0 + d0 * t_hit;
	vec3 hit_l = hit_u * ell_rad + ell_ctr;
	float clear_val = 1.0;
	if (ck_style == 0) {
		float hoop_mask = smoothstep(0.024, 0.074, abs(hit_l.z - 0.14));
		float rail_x = 0.30 - 0.12 * clamp(hit_l.z, -0.20, 1.15);
		float rib_mask = smoothstep(0.022, 0.058, abs(abs(hit_l.x) - rail_x));
		float sill_mask = smoothstep(-0.14, 0.03, hit_l.y);
		clear_val = sill_mask * mix(0.22, 1.0, hoop_mask * rib_mask);
	} else if (ck_style == 1) {
		float pillar_x = 0.32 - 0.15 * clamp(hit_l.z, 0.0, 1.15);
		float pillar_mask = smoothstep(0.026, 0.068, abs(abs(hit_l.x) - pillar_x));
		float header_mask = smoothstep(0.028, 0.072, abs(hit_l.z - 0.44));
		float spine_mask = smoothstep(0.020, 0.052, abs(hit_l.x) + step(0.34, hit_l.z));
		float sill_mask = smoothstep(-0.14, 0.03, hit_l.y);
		clear_val = sill_mask * mix(0.20, 1.0, pillar_mask * header_mask * spine_mask);
	} else {
		vec2 txy = hit_l.xy / max(0.32, hit_l.z + 0.24);
		float tr = length(txy);
		float in_fwd_port = smoothstep(-0.12, 0.22, hit_u.z);
		float rim_port = 1.0 - smoothstep(0.46, 0.64, tr);
		float inner_ring = smoothstep(0.016, 0.052, abs(tr - 0.21));
		float ang_spoke = abs(sin(atan(txy.y, txy.x) * 4.0));
		float spoke_gap = smoothstep(0.14, 0.34, ang_spoke + (1.0 - smoothstep(0.03, 0.24, tr)) * 0.46);
		clear_val = in_fwd_port * rim_port * mix(0.22, 1.0, inner_ring * spoke_gap);
	}
	float tub_weight = 1.0 - smoothstep(0.88, 1.32, sqrt(r_sq));
	return mix(1.0, clear_val, tub_weight);
}

// Whisper-fine micro-scratches & faint cleaning scuffs concentrated tightly near canopy edges
float eval_scratch_layer(vec2 p, float scale, float seed, float width_g, float density_cut) {
	vec2 gp = p * scale;
	vec2 id = floor(gp);
	vec2 f = fract(gp) - 0.5;
	float best = 0.0;
	for (int iy = -1; iy <= 1; iy++) {
		for (int ix = -1; ix <= 1; ix++) {
			vec2 off = vec2(float(ix), float(iy));
			vec2 cid = id + off;
			vec2 rnd = hash22(cid + vec2(seed * 19.3, seed * 7.1));
			if (rnd.x < density_cut) {
				continue;
			}
			float ang = rnd.y * 6.2831853;
			float half_len = mix(0.11, 0.34, hash12(cid + vec2(3.7, seed)));
			vec2 ctr = off + (hash22(cid + vec2(seed, 11.4)) - 0.5) * 0.62;
			vec2 dir = vec2(cos(ang), sin(ang));
			float d = seg_dist(f, ctr - dir * half_len, ctr + dir * half_len);
			float along = abs(dot(f - ctr, dir)) / max(0.05, half_len);
			float tip_taper = 1.0 - smoothstep(0.55, 1.05, along);
			float line_v = (1.0 - smoothstep(width_g * 0.22, width_g, d)) * tip_taper;
			float intensity = mix(0.28, 0.95, hash12(cid + vec2(27.1, seed * 2.3)));
			best = max(best, line_v * intensity);
		}
	}
	return best;
}

// Fine micro-dust & pitting flecks right along outer canopy seals
float eval_micro_specks(vec2 p, float scale, float seed) {
	vec2 gp = p * scale;
	vec2 id = floor(gp);
	vec2 f = fract(gp) - 0.5;
	vec2 rnd = hash22(id + vec2(seed * 13.7, seed * 5.9));
	if (rnd.x < 0.78) {
		return 0.0;
	}
	vec2 ctr = (rnd - 0.5) * 0.58;
	float r = length(f - ctr);
	float sz = mix(0.020, 0.055, hash12(id + vec2(seed, 41.2)));
	return (1.0 - smoothstep(sz * 0.25, sz, r)) * mix(0.35, 1.0, rnd.y);
}

// Crisp polygonal armored-transparisteel glass chip + sharp straight-segment fracture spiderweb.
// Returns vec3(bright_fracture_glint, dark_core_and_soot, hot_edge_mask)
vec3 eval_crack_site(vec2 p, vec2 center, float strength, float seed, vec2 light_2d) {
	if (strength <= 0.001) {
		return vec3(0.0);
	}
	vec2 q = p - center;
	float r = length(q);
	float max_r = mix(0.040, 0.112, strength);
	if (r > max_r * 1.28) {
		return vec3(0.0);
	}

	float bright = 0.0;
	float dark = 0.0;

	float pit_r = mix(0.0036, 0.0058, strength);
	float pit = 1.0 - smoothstep(pit_r * 0.45, pit_r, r);
	float chip_ang = atan(q.y, q.x);
	float chip_poly = 1.0 + 0.18 * cos(chip_ang * 5.0 + seed * 3.1) + 0.11 * sin(chip_ang * 8.0 - seed * 2.4);
	float chip_rim = smoothstep(pit_r * 0.75, pit_r * 1.15, r * chip_poly) * (1.0 - smoothstep(pit_r * 1.35, pit_r * 2.35, r * chip_poly));
	float soot = exp(-r * r / max(0.00012, max_r * max_r * 0.048)) * 0.34;
	dark = max(dark, pit * 0.88 + soot);
	bright = max(bright, chip_rim * 0.92);

	vec2 prev_k1 = vec2(0.0);
	vec2 first_k1 = vec2(0.0);
	for (int i = 0; i < 6; i++) {
		float fi = float(i);
		float base_a = fi * 1.0471975 + (hash12(vec2(fi + seed * 3.1, seed * 7.3)) - 0.5) * 0.54;
		float ray_len = max_r * mix(0.46, 1.04, hash12(vec2(fi * 2.7, seed + 5.1)));

		float a1 = base_a + (hash12(vec2(fi * 5.3, seed + 1.9)) - 0.5) * 0.28;
		float a2 = a1 + (hash12(vec2(fi * 8.1, seed + 6.4)) - 0.5) * 0.42;
		float a3 = a2 + (hash12(vec2(fi * 11.7, seed + 9.2)) - 0.5) * 0.38;

		vec2 p0 = vec2(cos(base_a), sin(base_a)) * (pit_r * 0.85);
		vec2 p1 = vec2(cos(a1), sin(a1)) * (ray_len * 0.30);
		vec2 p2 = p1 + vec2(cos(a2), sin(a2)) * (ray_len * 0.36);
		vec2 p3 = p2 + vec2(cos(a3), sin(a3)) * (ray_len * 0.34);

		float d1 = seg_dist(q, p0, p1);
		float d2 = seg_dist(q, p1, p2);
		float d3 = seg_dist(q, p2, p3);

		float c1 = 1.0 - smoothstep(0.00035, 0.00125, d1);
		float g1 = 1.0 - smoothstep(0.00055, 0.00230, d1);
		float c2 = (1.0 - smoothstep(0.00028, 0.00105, d2)) * 0.86;
		float g2 = (1.0 - smoothstep(0.00045, 0.00195, d2)) * 0.82;
		float tip_fade = 1.0 - smoothstep(ray_len * 0.64, ray_len * 1.02, r);
		float c3 = (1.0 - smoothstep(0.00022, 0.00085, d3)) * 0.65 * tip_fade;
		float g3 = (1.0 - smoothstep(0.00038, 0.00160, d3)) * 0.62 * tip_fade;

		vec2 seg_n = normalize(vec2(-sin(a1), cos(a1)));
		float bevel_catch = 0.56 + 0.44 * abs(dot(seg_n, light_2d));

		dark = max(dark, max(c1, max(c2, c3)) * 0.52);
		bright = max(bright, max(g1, max(g2, g3)) * bevel_catch * 0.92);

		if (i % 2 == 0) {
			float fork_sign = (i == 2) ? -1.0 : 1.0;
			float fa = a1 + fork_sign * mix(0.42, 0.72, hash12(vec2(fi * 13.1, seed)));
			vec2 pf = p1 + vec2(cos(fa), sin(fa)) * (ray_len * 0.34);
			float df = seg_dist(q, p1, pf);
			float fc = (1.0 - smoothstep(0.00022, 0.00085, df)) * 0.62;
			float fg = (1.0 - smoothstep(0.00036, 0.00155, df)) * 0.68;
			dark = max(dark, fc * 0.40);
			bright = max(bright, fg * 0.76);
		}

		if (i == 0) {
			first_k1 = p1;
		} else if (hash12(vec2(fi * 4.1, seed * 2.9)) > 0.24) {
			float dc = seg_dist(q, prev_k1, p1);
			float ch_c = (1.0 - smoothstep(0.00025, 0.00095, dc)) * 0.64;
			float ch_g = (1.0 - smoothstep(0.00040, 0.00175, dc)) * 0.74;
			dark = max(dark, ch_c * 0.38);
			bright = max(bright, ch_g * 0.80);
		}
		if (i == 5 && hash12(vec2(19.4, seed * 2.9)) > 0.28) {
			float dc_last = seg_dist(q, p1, first_k1);
			float ch_c2 = (1.0 - smoothstep(0.00025, 0.00095, dc_last)) * 0.62;
			float ch_g2 = (1.0 - smoothstep(0.00040, 0.00175, dc_last)) * 0.72;
			dark = max(dark, ch_c2 * 0.36);
			bright = max(bright, ch_g2 * 0.78);
		}
		prev_k1 = p1;
	}

	float shard_zone = (1.0 - smoothstep(max_r * 0.16, max_r * 0.34, r)) * smoothstep(pit_r * 0.8, pit_r * 1.4, r);
	float wedge_id = floor((chip_ang + 3.1415926) / 1.0471975);
	float shard_glint = shard_zone * hash12(vec2(wedge_id + seed * 3.0, seed * 11.0)) * 0.24;
	bright = max(bright, shard_glint);

	float hot = (chip_rim + (1.0 - smoothstep(pit_r, max_r * 0.42, r)) * bright * 0.72) * strength;
	return vec3(bright * strength, dark * strength, hot);
}

// Pillar 1A: 3D Canopy-Locked Teardrop Raindrops with Stick-Slip Physics & Prograde Drift Stagnation Point.
// Coordinates p_ang: (0,0)=gunsight, +X right, +Y UP.
// Returns vec4(dark_meniscus, bright_refract, spec_glint, wipe_trail)
vec4 eval_3d_drop_layer(vec2 p_ang, float grid_scale, float time_val, float speed_f, float seed, float rim_bias, vec2 f_off, float r_phase, vec2 s_g, float s_roll, vec2 prograde) {
	float center_r = length(p_ang * vec2(0.86, 1.10));
	float rim_keep = mix(1.0, smoothstep(0.15, 0.56, center_r), rim_bias);
	if (rim_keep <= 0.002) {
		return vec4(0.0);
	}

	// Aerodynamic stagnation point shifts toward prograde drift vector during turns/drifts
	vec2 rel_p = p_ang - prograde;
	float dist_p = length(rel_p);
	vec2 dir_out = rel_p / max(0.001, dist_p);

	// Gravity pulls downward (-Y in p_ang); airflow radiates outward from prograde; steering & roll sling laterally
	vec2 grav_v = vec2(0.0, -mix(0.52, 0.06, clamp(speed_f, 0.0, 1.0)));
	vec2 air_v = dir_out * (speed_f * (0.44 + dist_p * 1.18));
	vec2 steer_v = vec2(-s_g.x * 1.08, -s_g.y * 0.92);
	vec2 roll_v = vec2(p_ang.y, -p_ang.x) * (s_roll * 0.88);
	vec2 total_flow = grav_v + air_v + steer_v + roll_v;
	float flow_mag = length(total_flow);
	vec2 flow_dir = flow_mag > 0.001 ? (total_flow / flow_mag) : vec2(0.0, -1.0);

	// Monotonically integrated cell motion prevents phase-reversal jitter when decelerating
	vec2 st = p_ang * grid_scale;
	vec2 rad_shift = dir_out * (r_phase * (0.20 + dist_p * 0.42));
	vec2 roll_shift = vec2(p_ang.y, -p_ang.x) * (s_roll * 0.34);
	vec2 gv_base = st - f_off * (0.58 * (grid_scale / 8.5)) - rad_shift - roll_shift;

	float col_id = floor(gv_base.x + seed * 17.3);
	float col_phase = hash12(vec2(col_id * 3.17, seed * 9.1)) * 6.2831853;
	float cell_y_shift = hash12(vec2(col_id * 7.91, seed * 2.1)) * 4.0;
	vec2 gv = gv_base + vec2(0.0, cell_y_shift);

	vec2 id = floor(gv);
	vec2 f = fract(gv) - vec2(0.5);
	vec2 rnd = hash22(id + vec2(seed * 11.7, seed * 23.1));
	if (rnd.x < 0.30) {
		return vec4(0.0);
	}

	// Stick-slip adhesion cycle: drops cling briefly at low flow, then break loose in sudden darts!
	float slip_cycle = time_val * (0.48 + rnd.y * 0.62) + rnd.x * 6.2831853;
	float stick_step = floor(slip_cycle) + smoothstep(0.58, 0.96, fract(slip_cycle));
	float stick_w = 1.0 - smoothstep(0.48, 1.35, flow_mag);
	float slip_f = fract(mix(slip_cycle, stick_step, stick_w * 0.82));
	float life_fade = smoothstep(0.0, 0.14, slip_f) * (1.0 - smoothstep(0.76, 1.0, slip_f));

	float wobble = sin(time_val * 1.55 + col_phase + id.y * 2.3) * 0.055 * (1.0 - clamp(speed_f, 0.0, 1.0) * 0.55);
	vec2 slip_jump = flow_dir * ((slip_f - 0.5) * 0.16 * clamp(flow_mag, 0.18, 1.0));
	vec2 dp = clamp((rnd - vec2(0.5)) * 0.28 + vec2(wobble, 0.0) + slip_jump, vec2(-0.20), vec2(0.20));
	vec2 q = f - dp;

	// Align teardrop & clear wake trail behind movement vector (-flow_dir)
	vec2 trail_dir = -flow_dir;
	vec2 side_dir = vec2(-trail_dir.y, trail_dir.x);
	float along = dot(q, trail_dir);
	float across = dot(q, side_dir);

	float r_base = mix(0.062, 0.098, rnd.y);
	float flow_k = clamp(flow_mag * 0.68, 0.0, 1.0);
	float stretch = mix(1.14, 1.85, flow_k);
	float taper = 1.0 + clamp(along / max(0.06, r_base * stretch), -0.45, 0.95) * 0.52;
	vec2 pq = vec2(across * taper, along / stretch);
	float d = length(pq);

	float body = 1.0 - smoothstep(r_base * 0.58, r_base, d);
	if (body <= 0.001 && along < -r_base) {
		return vec4(0.0);
	}

	// Internal refractive water dome normal -> inverted sky refraction meniscus & crisp caustic highlight
	vec2 n_xy = pq / max(r_base, 0.001);
	float rim_ring = smoothstep(r_base * 0.54, r_base * 0.86, d) * (1.0 - smoothstep(r_base * 0.86, r_base * 1.06, d));
	float l_dot = dot(normalize(n_xy + vec2(0.0001)), normalize(vec2(-0.52, 0.78)));
	float dark_m = rim_ring * smoothstep(0.06, 0.86, -l_dot) * 0.56;
	float bright_m = rim_ring * smoothstep(0.06, 0.88, l_dot) * 0.90;

	vec2 sp_off = pq - vec2(-r_base * 0.26, r_base * 0.24);
	float spec = exp(-dot(sp_off, sp_off) / max(0.00008, r_base * r_base * 0.036));
	vec2 ca_off = pq - vec2(r_base * 0.16, -r_base * 0.28);
	float caustic = exp(-dot(ca_off, ca_off) / max(0.00028, r_base * r_base * 0.24)) * body * 0.62;

	// Tapered wet moisture wake + clear wipe path behind running droplet (stays strictly inside cell bounds!)
	float t_len = mix(0.12, 0.27, flow_k) * (0.72 + 0.38 * rnd.y);
	float t_along = smoothstep(0.0, r_base * 0.48, along) * (1.0 - smoothstep(r_base * 0.48, t_len, along));
	float t_w = r_base * mix(0.34, 0.12, clamp(along / max(0.05, t_len), 0.0, 1.0));
	float t_x = exp(-(across * across) / max(0.00016, t_w * t_w));
	float bead = 0.48 + 0.52 * smoothstep(0.25, 0.85, sin(along * 46.0 + rnd.x * 12.0));
	float trail = t_along * t_x * bead * (0.42 + 0.56 * flow_k);
	float cell_env = smoothstep(0.50, 0.40, max(abs(f.x), abs(f.y)));

	float mask = rim_keep * life_fade * cell_env;
	return vec4(
		(body * 0.06 + dark_m * 0.48) * mask,
		(body * 0.055 + bright_m * 0.80 + caustic) * mask,
		(spec * 1.24 + bright_m * 0.50) * mask,
		trail * mask * 0.58
	);
}

// Pillar 1B: Brief 0.12s organic broken splash-bead ripples when raindrops strike glass
float eval_rain_ripples(vec2 p_ang, float time_val, float speed_f) {
	vec2 gp = p_ang * 7.6;
	vec2 id = floor(gp);
	vec2 f = fract(gp) - vec2(0.5);
	vec2 rnd = hash22(id + vec2(47.3, 19.8));
	if (rnd.x < 0.54) {
		return 0.0;
	}
	float rate = 1.65 + clamp(speed_f, 0.0, 1.3) * 1.75;
	float cyc = fract(time_val * rate + rnd.y * 13.7 + rnd.x * 5.3);
	if (cyc > 0.17) {
		return 0.0;
	}
	float t = cyc / 0.17;
	vec2 ctr = (rnd - vec2(0.5)) * 0.46;
	vec2 rq = f - ctr;
	float r = length(rq);
	float ang = atan(rq.y, rq.x);
	// Break the splash into organic uneven water spray arcs (never a geometric HUD circle!)
	float irreg = 1.0 + 0.16 * sin(ang * 3.0 + rnd.x * 19.0) + 0.10 * cos(ang * 5.0 - rnd.y * 14.0);
	float bead_break = smoothstep(0.18, 0.85, 0.5 + 0.5 * sin(ang * 6.0 + rnd.y * 23.0)) * 0.72 + 0.28;
	float ring_r = mix(0.022, 0.132, t);
	float ring_w = mix(0.015, 0.008, t);
	float ring = exp(-pow((r * irreg - ring_r) / max(0.004, ring_w), 2.0)) * bead_break;
	float center_pop = exp(-r * r / 0.00055) * (1.0 - smoothstep(0.0, 0.35, t));
	float env = smoothstep(0.0, 0.20, t) * (1.0 - smoothstep(0.40, 1.0, t));
	return (ring * 0.62 + center_pop * 0.55) * env;
}

// Pillar 2: Photorealistic Translucent Aviation Hoarfrost & Fine Rim Ice-Crystals (zero pool-caustic waves!)
// Returns vec2(frosted_glass_veil, fine_crystal_sparkle)
vec2 eval_canopy_frost(vec2 p_ang, float edge_r, float frost_amt, vec2 light_2d) {
	if (frost_amt <= 0.01) {
		return vec2(0.0);
	}
	// Strictly keep center gunsight crystal-clear even at 100% frost
	float center_guard = smoothstep(0.36, 0.66, edge_r);
	if (center_guard <= 0.001) {
		return vec2(0.0);
	}
	// Organic frost sheet creeping inward from cold outer metal canopy seals
	float ang = atan(p_ang.y, p_ang.x);
	float n_macro = glass_fbm(p_ang * 3.2 + vec2(1.4, -2.1));
	float n_fine = glass_fbm(p_ang * 11.5 - vec2(n_macro * 0.9, -n_macro * 0.7));
	float n_micro = glass_n2(p_ang * 42.0 + vec2(n_fine * 1.4, -n_fine * 1.2));
	float n_grain = glass_n2(p_ang * 92.0 + vec2(3.7, -5.1));

	float edge_creep = edge_r + (n_macro - 0.5) * 0.24 + (n_fine - 0.5) * 0.14;
	float frost_thresh = mix(1.08, 0.50, clamp(frost_amt, 0.0, 1.0));
	float zone = smoothstep(frost_thresh, frost_thresh + 0.34, edge_creep) * center_guard;
	if (zone <= 0.002) {
		return vec2(0.0);
	}

	// Translucent milky-crystalline frosted glass veil (denser right against cold canopy seals)
	float seal_dense = smoothstep(frost_thresh + 0.10, frost_thresh + 0.52, edge_creep);
	float hoar_sheet = (0.42 + 0.34 * n_fine + 0.24 * n_micro) * zone;

	// Ultra-fine hair-thin fern ice-crystal needles ONLY near the coldest rim edge (high frequency, sharp!)
	float rad_u = ang * 16.0 + (n_macro - 0.5) * 2.2;
	float needle_a = pow(clamp(1.0 - abs(glass_n2(vec2(rad_u * 2.2, edge_r * 28.0)) * 2.0 - 1.0), 0.0, 1.0), 6.0);
	float needle_b = pow(clamp(1.0 - abs(glass_n2(vec2(rad_u * 3.6 + edge_r * 14.0, edge_r * 36.0 - rad_u * 1.4)) * 2.0 - 1.0), 0.0, 1.0), 7.0);
	float rim_crystals = clamp((needle_a * 0.65 + needle_b * 0.55) * (0.35 + 0.65 * seal_dense), 0.0, 1.0) * zone;

	// Pinpoint diamond ice-crystal micro-sparkles catching sunlight
	vec2 fid = floor(p_ang * 78.0);
	vec2 frnd = hash22(fid + vec2(9.3, 27.1));
	vec2 facet_n = normalize(frnd - vec2(0.5) + vec2(0.001));
	float glint_hit = pow(max(dot(facet_n, light_2d), 0.0), 10.0) * step(0.76, frnd.x);
	float sparkle = (glint_hit * 1.30 + rim_crystals * 0.45 + n_grain * 0.12 * seal_dense) * zone;

	float body = clamp((hoar_sheet * 0.72 + rim_crystals * 0.34 + seal_dense * 0.22 * zone), 0.0, 0.92);
	return vec2(body, sparkle);
}

// Pillar 3: Hexagonal Star Wars Deflector Shield Lattice Distance Field
float hex_edge(vec2 p) {
	p = abs(p);
	float c = dot(p, normalize(vec2(1.0, 1.7320508)));
	return max(c, p.x);
}

float eval_hex_grid(vec2 p) {
	vec2 r = vec2(1.0, 1.7320508);
	vec2 h = r * 0.5;
	vec2 a = mod(p, r) - h;
	vec2 b = mod(p - h, r) - h;
	vec2 gv = dot(a, a) < dot(b, b) ? a : b;
	float d = 0.5 - hex_edge(gv);
	return 1.0 - smoothstep(0.012, 0.044, d);
}

// Returns vec2(leading_shock_crest, hex_lattice_wake)
vec2 eval_shield_hex_wave(vec2 p_ang, vec2 origin, float wave_t, float wave_int) {
	if (wave_int <= 0.005 || wave_t <= 0.001 || wave_t >= 0.999) {
		return vec2(0.0);
	}
	float dist = length(p_ang - origin);
	float rad = mix(0.04, 1.85, wave_t);
	float fade = (1.0 - smoothstep(0.55, 1.0, wave_t)) * wave_int;
	// Crisp narrow holographic leading pulse + soft peripheral emphasis (center gunsight stays crisp!)
	float crest = exp(-pow((dist - rad) * 21.0, 2.0)) * fade * 0.78;
	float wake_band = smoothstep(rad - 0.52, rad - 0.02, dist) * (1.0 - smoothstep(rad, rad + 0.06, dist));
	float hex_v = eval_hex_grid(p_ang * 14.5 + origin * 2.0) * wake_band * fade;
	float cell_shimmer = wake_band * (0.14 + 0.18 * sin(dist * 28.0 - wave_t * 22.0)) * fade;
	return vec2(crest, hex_v * 0.88 + cell_shimmer * 0.24);
}

// Pillar 4: Razor-Sharp Branching 3D Canopy Ion EMP Lightning Filaments crawling inward from outer frame
float eval_ion_glass_arcs(vec2 p_ang, float edge_r, float time_val, float ion_t) {
	if (ion_t <= 0.01) {
		return 0.0;
	}
	float rim_env = smoothstep(0.28, 0.80, edge_r);
	if (rim_env <= 0.002) {
		return 0.0;
	}
	float step_t = floor(time_val * 22.0);
	float ang = atan(p_ang.y, p_ang.x);
	float best = 0.0;
	for (int i = 0; i < 6; i++) {
		float fi = float(i);
		float base_a = fi * 1.0471975 + (hash12(vec2(step_t * 0.41, fi * 7.1)) - 0.5) * 0.92;
		float da = atan(sin(ang - base_a), cos(ang - base_a));
		float kink = (glass_n2(vec2(edge_r * 16.0 + fi * 3.7, step_t * 1.9)) - 0.5) * 0.24;
		float kink2 = (glass_n2(vec2(edge_r * 38.0 - fi * 5.3, step_t * 3.1)) - 0.5) * 0.09;
		float d_bolt = abs(da + kink + kink2) * max(0.32, edge_r);
		float core = exp(-d_bolt * d_bolt * 9500.0);
		float halo = exp(-d_bolt * d_bolt * 620.0) * 0.34;
		// Secondary branching micro-fork
		float da_f = da - 0.14 * sign(kink + 0.001) + kink2 * 1.4;
		float d_fork = abs(da_f) * max(0.35, edge_r);
		float fork_v = exp(-d_fork * d_fork * 14000.0) * smoothstep(0.45, 0.78, edge_r) * 0.65;
		float pulse = step(0.24, hash12(vec2(step_t + fi * 11.3, fi * 4.7)));
		best = max(best, (core * 1.25 + halo + fork_v) * pulse);
	}
	return best * rim_env * clamp(ion_t, 0.0, 1.0);
}

void vertex() {
	v_ck_pos = VERTEX;
	v_ck_norm = normalize(NORMAL);
	vec3 w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 w_cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 loc_vd = transpose(mat3(MODEL_MATRIX)) * (w_cam - w_pos);
	v_ck_view = length(loc_vd) > 0.0001 ? normalize(loc_vd) : vec3(0.0, 0.0, -1.0);
}

void fragment() {
	vec3 n_v = normalize(v_ck_norm);
	vec3 v_v = normalize(v_ck_view);
	vec3 nf = dot(n_v, v_v) >= 0.0 ? n_v : -n_v;
	float ndv = clamp(abs(dot(n_v, v_v)), 0.0, 1.0);
	vec3 r_v = reflect(-v_v, nf);
	vec3 l_v = normalize(ck_sun_dir + vec3(0.0, 0.0001, 0.0));
	float sun_above = smoothstep(-0.30, 0.16, l_v.y);
	float strut_clear = sample_canopy_strut_light(v_ck_pos, l_v, cockpit_style);

	// Unified 3D-locked angular canopy coordinates: p_ang=(0,0) at center gunsight, +X right, +Y up
	vec3 g_rel = v_ck_pos - ck_eye_local;
	float g_len = max(0.001, length(g_rel));
	vec3 g_dir = g_rel / g_len;
	float fwd_comp = g_dir.z * ck_fwd_z;
	vec2 p_ang = vec2(g_dir.x * (-ck_fwd_z), g_dir.y) / max(0.28, fwd_comp);
	float fwd_hemisphere = smoothstep(-0.08, 0.24, fwd_comp);
	vec2 l2d = normalize(vec2(l_v.x * (-ck_fwd_z), l_v.y) + vec2(0.001, 0.001));

	float fres = pow(1.0 - ndv, 2.35);
	float center_r = length(p_ang * vec2(0.88, 1.12));
	float reticle_clear = mix(0.26, 1.0, smoothstep(0.10, 0.36, center_r));
	// Tight outer edge zone so center 65% of glass stays crystal-clear
	float edge_r = length(p_ang * vec2(0.76, 1.06));
	float edge_zone = smoothstep(0.46, 0.98, edge_r) * fwd_hemisphere;

	// 1. Subtle sky gradient & curved sun specular highlight
	float sky_grad = smoothstep(-0.35, 0.58, r_v.y);
	float curve_sweep = 0.76 + 0.24 * sin(p_ang.x * 5.8 - p_ang.y * 2.4 + r_v.x * 1.8);
	vec3 sky_refl = mix(ck_sky_col * 0.20 + vec3(0.03, 0.045, 0.065), ck_sky_col * 1.05, sky_grad) * curve_sweep;

	float sun_align = max(dot(r_v, l_v), 0.0);
	float tight_glint = pow(sun_align, 48.0) * 0.82;
	float style_boost = cockpit_style == 0 ? 1.20 : 1.0;
	float curve_streak = pow(sun_align, 8.0) * 0.25 * style_boost;
	vec3 sun_refl = ck_sun_col * (tight_glint + curve_streak) * (0.30 + 0.70 * fres) * sun_above * (0.35 + 0.65 * strut_clear);

	// 2. Real Live Instrument Dashboard Reflection on lower sloped windscreen (physically additive glass glow!)
	vec3 dash_refl_energy = vec3(0.0);
	float dash_refl_a = 0.0;
	float horiz_band = 1.0 - smoothstep(0.46, 0.82, abs(p_ang.x));
	float lower_band = smoothstep(0.32, -0.04, p_ang.y) * smoothstep(-0.56, -0.20, p_ang.y) * horiz_band * fwd_hemisphere;
	if (has_dash_refl > 0.5 && lower_band > 0.005) {
		vec2 r_uv = vec2(clamp(p_ang.x * 0.72 + 0.50, 0.03, 0.97), clamp(1.0 - (p_ang.y + 0.18) * 1.48, 0.03, 0.97));
		vec2 b1 = vec2(0.009, 0.011);
		vec2 b2 = vec2(0.020, 0.024);
		vec3 samp = texture(dash_refl_tex, r_uv).rgb * 0.20;
		samp += texture(dash_refl_tex, r_uv + vec2( b1.x,  0.0)).rgb * 0.12;
		samp += texture(dash_refl_tex, r_uv + vec2(-b1.x,  0.0)).rgb * 0.12;
		samp += texture(dash_refl_tex, r_uv + vec2( 0.0,  b1.y)).rgb * 0.12;
		samp += texture(dash_refl_tex, r_uv + vec2( 0.0, -b1.y)).rgb * 0.12;
		samp += texture(dash_refl_tex, r_uv + vec2( b2.x,  b2.y)).rgb * 0.08;
		samp += texture(dash_refl_tex, r_uv + vec2(-b2.x,  b2.y)).rgb * 0.08;
		samp += texture(dash_refl_tex, r_uv + vec2( b2.x, -b2.y)).rgb * 0.08;
		samp += texture(dash_refl_tex, r_uv + vec2(-b2.x, -b2.y)).rgb * 0.08;

		float s_peak = max(samp.r, max(samp.g, samp.b));
		float s_lum = dot(samp, vec3(0.299, 0.587, 0.114));
		float lit_mask = smoothstep(0.065, 0.26, max(s_lum, s_peak * 0.90));
		float center_fade = mix(0.40, 1.0, smoothstep(0.06, 0.22, center_r));
		float refl_w = lower_band * lit_mask * (0.58 + 0.42 * fres) * center_fade;
		dash_refl_energy = samp * (0.115 * refl_w);
		dash_refl_a = clamp(refl_w * 0.028, 0.0, 0.024);
	} else {
		float gauge_bars = 0.52 + 0.48 * sin(p_ang.x * 26.0) * cos(p_ang.y * 22.0);
		float fb_w = lower_band * (0.44 + 0.56 * fres) * gauge_bars;
		dash_refl_energy = ck_dash_col * (0.06 * fb_w);
		dash_refl_a = clamp(fb_w * 0.02, 0.0, 0.02);
	}

	// 3. Rogue One Backlit Optical Micro-Scratches, Buffing Swirls & Rim Dust (subtle in shadow, ignites in direct glare!)
	float sc_fine = eval_scratch_layer(p_ang + vec2(0.13, -0.07), 15.5, 1.7, 0.0118, 0.55);
	float sc_med = eval_scratch_layer(vec2(p_ang.x * 0.86 - p_ang.y * 0.50, p_ang.x * 0.50 + p_ang.y * 0.86), 9.0, 4.3, 0.0102, 0.65);
	float sc_specks = eval_micro_specks(p_ang, 32.0, 2.9) * 0.60 + eval_micro_specks(p_ang + vec2(0.41, 0.19), 54.0, 7.4) * 0.40;
	float scratch_v = clamp((sc_fine * 0.82 + sc_med * 0.72) * edge_zone, 0.0, 1.0);
	float speck_v = clamp(sc_specks * edge_zone, 0.0, 1.0);
	float rim_dust = smoothstep(0.60, 1.10, edge_r) * fwd_hemisphere * (0.55 + 0.45 * sin(p_ang.x * 19.0 + p_ang.y * 14.0));

	// Directional backlight bloom: direct sun grazing + weapon muzzle + laser flare + lightning
	float direct_backlit = pow(sun_align, 5.5) * sun_above * (0.35 + 0.65 * strut_clear);
	float broad_backlit = pow(sun_align, 2.0) * sun_above * (0.35 + 0.65 * strut_clear);
	float flash_backlit = clamp(ck_muzzle_int * 0.85 + ck_laser_glint_int * 0.90 + ck_lightning * 0.85, 0.0, 1.5);
	float sun_glaze = 0.10 + 0.62 * broad_backlit + 1.15 * direct_backlit + 0.55 * flash_backlit;

	vec3 scratch_light = ck_sun_col * (0.68 * (0.14 + broad_backlit * 0.85 + direct_backlit * 1.45))
		+ ck_sky_col * 0.22
		+ ck_dash_col * (0.24 * lower_band + 0.06)
		+ ck_muzzle_col * (ck_muzzle_int * 0.82)
		+ ck_laser_glint_col * (ck_laser_glint_int * 0.78)
		+ vec3(0.84, 0.94, 1.0) * (ck_lightning * 0.68);
	vec3 scratch_col = scratch_light * (scratch_v * 0.84 + speck_v * 0.44 + rim_dust * (0.05 + 0.12 * direct_backlit));
	float scratch_a = clamp(scratch_v * (0.06 + 0.16 * clamp(sun_glaze, 0.0, 1.35)) + speck_v * (0.04 + 0.09 * clamp(sun_glaze, 0.0, 1.35)) + rim_dust * (0.025 + 0.055 * direct_backlit), 0.0, 0.30);

	// 4. Dynamic Smaller Battle Damage Chips & Polygonal Glass Cracks (strictly peripheral!)
	vec3 crack_acc = vec3(0.0);
	if (ck_damage > 0.02 && fwd_hemisphere > 0.1) {
		float s0 = smoothstep(0.06, 0.22, ck_damage);
		float s1 = smoothstep(0.22, 0.40, ck_damage);
		float s2 = smoothstep(0.38, 0.58, ck_damage);
		float s3 = smoothstep(0.55, 0.75, ck_damage);
		float s4 = smoothstep(0.72, 0.90, ck_damage);
		float s5 = smoothstep(0.84, 1.00, ck_damage);
		vec3 c0 = eval_crack_site(p_ang, vec2( 0.48,  0.22), s0, 1.3, l2d);
		vec3 c1 = eval_crack_site(p_ang, vec2(-0.54, -0.06), s1, 2.9, l2d);
		vec3 c2 = eval_crack_site(p_ang, vec2(-0.46,  0.27), s2, 4.7, l2d);
		vec3 c3 = eval_crack_site(p_ang, vec2( 0.58, -0.05), s3, 6.3, l2d);
		vec3 c4 = eval_crack_site(p_ang, vec2(-0.36, -0.22), s4, 8.1, l2d);
		vec3 c5 = eval_crack_site(p_ang, vec2( 0.36, -0.20), s5, 9.7, l2d);
		crack_acc = max(max(max(c0, c1), max(c2, c3)), max(c4, c5)) * fwd_hemisphere;
	}
	float cr_bright = crack_acc.x;
	float cr_dark = crack_acc.y;
	float cr_hot = crack_acc.z * ck_hit_flash;
	vec3 cr_glint_col = mix(vec3(0.76, 0.86, 0.95), ck_sun_col * 1.10, 0.40) * (0.42 + 0.58 * sun_above)
		+ ck_dash_col * 0.24 + ck_muzzle_col * (ck_muzzle_int * 0.50);
	vec3 cr_hot_col = vec3(1.0, 0.56, 0.16) * (cr_hot * 1.30);
	vec3 crack_col = cr_glint_col * (cr_bright * 0.85) + cr_hot_col;
	float crack_a = clamp(cr_bright * 0.48 + cr_dark * 0.46 + cr_hot * 0.30, 0.0, 0.76);

	// 5. Laser muzzle flash sheen across forward glass
	vec3 muzzle_refl = ck_muzzle_col * (ck_muzzle_int * (0.14 + 0.46 * fres) * fwd_hemisphere);
	float edge_bevel = cockpit_style == 2 ? smoothstep(0.32, 0.62, center_r) * 0.14 : 0.0;

	// 6. Bidirectional Planet <-> Space organic FBM canopy rim VFX
	vec3 atmo_glass_col = vec3(0.0);
	float atmo_glass_a = 0.0;
	if ((ck_reentry > 0.01 || ck_cloud_mist > 0.01 || ck_ascent > 0.01) && fwd_hemisphere > 0.05) {
		vec2 stream_uv = vec2(p_ang.x * 3.1, p_ang.y * 1.45);
		float n_warp = glass_fbm(stream_uv * 1.3 + vec2(0.0, -TIME * 2.6));
		float rim_tight = smoothstep(0.42, 1.06, edge_r + (n_warp - 0.5) * 0.22) * fwd_hemisphere;
		float rim_wide = smoothstep(0.36, 1.02, edge_r + (n_warp - 0.5) * 0.28) * fwd_hemisphere;
		if (ck_reentry > 0.01) {
			float f1 = glass_fbm(stream_uv * 2.2 + vec2(n_warp * 1.2, -TIME * 5.2));
			float f2 = glass_fbm(stream_uv * 4.6 + vec2(-f1 * 1.1, -TIME * 8.4));
			float flame_d = smoothstep(0.26, 0.86, f1 * 0.58 + f2 * 0.42) * rim_wide;
			float hot_core = smoothstep(0.54, 0.92, f2 * 0.65 + f1 * 0.35) * rim_tight;
			float flick = 0.86 + 0.14 * sin(TIME * 21.0 + f1 * 5.0);
			vec3 pl_col = mix(vec3(0.95, 0.16, 0.03), vec3(1.0, 0.48, 0.08), smoothstep(0.10, 0.58, flame_d));
			pl_col = mix(pl_col, vec3(1.0, 0.92, 0.64), clamp(hot_core * 1.25, 0.0, 1.0));
			atmo_glass_col += pl_col * (flame_d * 1.75 + hot_core * 1.45) * flick * ck_reentry;
			atmo_glass_a += (flame_d * 0.28 + hot_core * 0.16) * ck_reentry;
		}
		if (ck_cloud_mist > 0.01) {
			float m_turb = glass_fbm(vec2(p_ang.x * 5.4, p_ang.y * 1.8 - TIME * 4.2));
			float m_streak = glass_n2(vec2(p_ang.x * 26.0, p_ang.y * 4.2 - TIME * 9.5));
			float mist_v = (0.42 + 0.58 * smoothstep(0.28, 0.84, m_turb * 0.65 + m_streak * 0.35)) * rim_tight;
			vec3 mist_c = mix(ck_sky_col * 0.85 + vec3(0.26, 0.30, 0.34), ck_sun_col * 0.92 + vec3(0.18), 0.44);
			atmo_glass_col += mist_c * (mist_v * ck_cloud_mist * 0.72);
			atmo_glass_a += mist_v * ck_cloud_mist * 0.20;
		}
		if (ck_ascent > 0.01) {
			float a_turb = glass_fbm(vec2(p_ang.x * 4.2, p_ang.y * 1.6 - TIME * 7.2));
			float a_streak = glass_n2(vec2(p_ang.x * 18.0, p_ang.y * 2.8 - TIME * 12.5));
			float mach_v = smoothstep(0.36, 0.88, a_turb * 0.62 + a_streak * 0.38) * rim_tight * (0.45 + 0.55 * fres);
			vec3 mach_c = mix(vec3(0.46, 0.78, 1.0), vec3(0.92, 0.97, 1.0), smoothstep(0.35, 0.85, a_turb));
			atmo_glass_col += mach_c * (mach_v * ck_ascent * 0.78);
			atmo_glass_a += mach_v * ck_ascent * 0.13;
		}
	}

	// 7. Pillar 1: 3D Canopy-Locked Raindrops (Stick-Slip + Prograde Drift + Ripples + Laser Refraction + Shield Catch)
	vec3 rain_col = vec3(0.0);
	float rain_dark = 0.0;
	float rain_a = 0.0;
	if ((ck_rain > 0.01 || ck_rain_steam > 0.01) && fwd_hemisphere > 0.05) {
		// Bare glass takes 1.28x stronger rain impact when deflector shields are down!
		float shd_mul = mix(1.28, 0.88, clamp(ck_shield_frac, 0.0, 1.0));
		float r_eff = clamp(ck_rain * shd_mul, 0.0, 1.25) * fwd_hemisphere;
		if (r_eff > 0.01) {
			vec4 rd1 = eval_3d_drop_layer(p_ang, 8.2, TIME, ck_rain_speed, 1.0, 0.82, ck_rain_flow, ck_rain_rad, ck_rain_g, ck_rain_roll, ck_prograde);
			vec4 rd2 = eval_3d_drop_layer(p_ang, 13.6, TIME * 1.15 + 3.7, ck_rain_speed * 1.06, 2.0, 0.68, ck_rain_flow * 1.12, ck_rain_rad * 1.08, ck_rain_g, ck_rain_roll, ck_prograde);
			float r_rip = eval_rain_ripples(p_ang, TIME, ck_rain_speed) * smoothstep(0.22, 0.65, edge_r);

			float wipe_clear = clamp((rd1.w + rd2.w) * 1.55, 0.0, 1.0);
			// Soft condensation mist around outer seals carved clear by running droplet trails!
			float cond_n = 0.76 + 0.24 * glass_n2(p_ang * 8.5 + vec2(TIME * 0.14, -TIME * 0.10));
			float cond_mist = smoothstep(0.46, 0.96, edge_r) * cond_n * (1.0 - wipe_clear * 0.78) * clamp(ck_rain, 0.0, 1.0) * 0.18;

			float d_shd = (rd1.x * 0.95 + rd2.x * 0.68) * r_eff;
			float d_ref = (rd1.y * 0.96 + rd2.y * 0.72 + r_rip * 0.55) * r_eff;
			float d_spc = (rd1.z * 1.18 + rd2.z * 0.88 + r_rip * 0.72) * r_eff;
			float d_trl = (rd1.w * 0.82 + rd2.w * 0.58) * r_eff;

			// Inverted sky + blaster muzzle + nearby laser + lightning refraction inside every droplet!
			vec3 laser_refract = ck_muzzle_col * (ck_muzzle_int * 1.05) + ck_laser_glint_col * (ck_laser_glint_int * 1.25);
			vec3 water_refract = mix(ck_sky_col * 0.95 + vec3(0.26, 0.44, 0.62), vec3(0.90, 0.96, 1.0), ck_lightning * 0.72)
				+ ck_sun_col * (0.30 * sun_above)
				+ laser_refract * 0.85;
			vec3 spec_col = mix(vec3(0.90, 0.96, 1.0), vec3(1.0), ck_lightning) + laser_refract * 0.70;

			// Subtle cyan shield-deflection rain sparkle shimmer along outer rim while shields are active
			float shd_catch = clamp(ck_shield_frac, 0.0, 1.0) * smoothstep(0.48, 0.96, edge_r) * r_rip * ck_rain * 0.52;

			rain_dark = clamp(d_shd * 0.46, 0.0, 0.34);
			rain_col += (ck_sky_col * 0.46 + vec3(0.18, 0.32, 0.46)) * cond_mist;
			rain_col += water_refract * (d_ref * 0.54 + d_trl * 0.30);
			rain_col += spec_col * (d_spc * (0.76 + ck_lightning * 0.52));
			rain_col += vec3(0.28, 0.88, 1.0) * (shd_catch * 1.35);
			rain_a = clamp(cond_mist + d_shd * 0.28 + d_ref * 0.32 + d_spc * 0.42 + d_trl * 0.20 + shd_catch * 0.24, 0.0, 0.68);
		}
		// Evaporation steam burst when close blast / afterburner heat hits wet canopy!
		if (ck_rain_steam > 0.01) {
			float stm_n = glass_fbm(p_ang * 4.5 + vec2(0.0, -TIME * 2.4));
			float stm_m = smoothstep(0.28, 0.92, edge_r) * smoothstep(0.25, 0.84, stm_n) * ck_rain_steam * fwd_hemisphere;
			rain_col += vec3(0.82, 0.88, 0.94) * (stm_m * 0.55);
			rain_a = clamp(rain_a + stm_m * 0.24, 0.0, 0.74);
		}
	}

	// 8. Pillar 2: Photorealistic Translucent Rim Frost & Fine Ice-Crystals (Hoth / Sinta Glacier / Starkiller)
	vec3 frost_col = vec3(0.0);
	float frost_a = 0.0;
	if (ck_frost > 0.01 && fwd_hemisphere > 0.05) {
		vec2 fr = eval_canopy_frost(p_ang, edge_r, ck_frost, l2d);
		vec3 ice_base = mix(vec3(0.56, 0.78, 0.94), vec3(0.88, 0.96, 1.0), fr.x);
		vec3 ice_lit = ice_base * (0.44 + 0.56 * sun_above) + ck_sun_col * (fr.y * 0.88 * (0.40 + 0.60 * sun_above))
			+ ck_dash_col * (0.20 * lower_band + 0.06) + ck_muzzle_col * (ck_muzzle_int * 0.50);
		frost_col = ice_lit * (fr.x * 0.56 + fr.y * 0.54) * fwd_hemisphere;
		frost_a = clamp((fr.x * 0.34 + fr.y * 0.22) * fwd_hemisphere, 0.0, 0.44);
	}

	// 9. Pillar 3: Directional 3D Deflector Shield Impact Shockwave (holographic hex lattice ripple from hit origin)
	vec3 shd_wave_col = vec3(0.0);
	float shd_wave_a = 0.0;
	if (ck_shd_wave_int > 0.005 && fwd_hemisphere > 0.05) {
		vec2 sw = eval_shield_hex_wave(p_ang, ck_shd_wave_pos, ck_shd_wave_t, ck_shd_wave_int);
		vec3 sw_core = mix(ck_shd_wave_col, vec3(0.90, 0.98, 1.0), clamp(sw.x * 0.58, 0.0, 0.58));
		shd_wave_col = sw_core * (sw.x * 0.92 + sw.y * 0.88) * fwd_hemisphere;
		shd_wave_a = clamp((sw.x * 0.28 + sw.y * 0.30) * fwd_hemisphere, 0.0, 0.48);
	}

	// 10. Pillar 4: 3D Canopy Ion EMP Electric Arcs crawling inward from struts
	vec3 ion_col = vec3(0.0);
	float ion_a = 0.0;
	if (ck_ion_t > 0.01 && fwd_hemisphere > 0.05) {
		float arc_v = eval_ion_glass_arcs(p_ang, edge_r, TIME, ck_ion_t) * fwd_hemisphere;
		vec3 arc_rgb = mix(vec3(0.22, 0.80, 1.0), vec3(0.94, 0.99, 1.0), clamp(arc_v * 0.75, 0.0, 1.0));
		ion_col = arc_rgb * (arc_v * 1.65);
		ion_a = clamp(arc_v * 0.56, 0.0, 0.68);
	}

	float base_a = clamp((0.020 + fres * 0.15 + (tight_glint * 0.28 + curve_streak * 0.18) * sun_above + edge_bevel * 0.30 + ck_muzzle_int * 0.09 * fwd_hemisphere) * reticle_clear, 0.010, 0.32);
	float final_a = clamp(base_a + dash_refl_a + scratch_a + crack_a + atmo_glass_a + rain_a + frost_a + shd_wave_a + ion_a, 0.010, 0.88);

	// Premultiplied additive compensation for live instrument reflections (never darkens bright sky)
	vec3 dash_refl_albedo = clamp(dash_refl_energy / max(final_a, 0.045), vec3(0.0), vec3(2.4));

	vec3 base_glass_col = tint_col.rgb * (0.09 + 0.28 * fres + edge_bevel)
		+ sky_refl * (0.12 + 0.44 * fres)
		+ sun_refl
		+ dash_refl_albedo
		+ muzzle_refl
		+ scratch_col
		+ atmo_glass_col
		+ rain_col
		+ frost_col
		+ shd_wave_col
		+ ion_col;

	float total_dark = clamp(cr_dark * 0.72 + rain_dark * 0.55, 0.0, 0.76);
	vec3 final_col = mix(base_glass_col, vec3(0.022, 0.032, 0.046), total_dark) + crack_col;

	ALBEDO = final_col;
	ALPHA = final_a;
}
