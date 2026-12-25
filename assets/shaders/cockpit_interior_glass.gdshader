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

// Unified 3D-locked canopy eye projection (consistent across all 25 cockpit GLBs)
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
			// Taper scratch ends softly so it never looks like a blunt stick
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

	// Compact chipped blaster/shrapnel impact pit + tiny crushed-glass collar + subtle scorch
	float pit_r = mix(0.0036, 0.0058, strength);
	float pit = 1.0 - smoothstep(pit_r * 0.45, pit_r, r);
	float chip_ang = atan(q.y, q.x);
	float chip_poly = 1.0 + 0.18 * cos(chip_ang * 5.0 + seed * 3.1) + 0.11 * sin(chip_ang * 8.0 - seed * 2.4);
	float chip_rim = smoothstep(pit_r * 0.75, pit_r * 1.15, r * chip_poly) * (1.0 - smoothstep(pit_r * 1.35, pit_r * 2.35, r * chip_poly));
	float soot = exp(-r * r / max(0.00012, max_r * max_r * 0.048)) * 0.34;
	dark = max(dark, pit * 0.88 + soot);
	bright = max(bright, chip_rim * 0.92);

	// 6 sharp piecewise-linear polygonal fracture rays + crisp straight concentric chord bridges
	vec2 prev_k1 = vec2(0.0);
	vec2 first_k1 = vec2(0.0);
	for (int i = 0; i < 6; i++) {
		float fi = float(i);
		float base_a = fi * 1.0471975 + (hash12(vec2(fi + seed * 3.1, seed * 7.3)) - 0.5) * 0.54;
		float ray_len = max_r * mix(0.46, 1.04, hash12(vec2(fi * 2.7, seed + 5.1)));

		// 3 abrupt angular kinks forming razor-straight glass fracture segments (NEVER wavy sine curves)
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

		// Razor hairline widths tapering cleanly toward outer fracture tip
		float c1 = 1.0 - smoothstep(0.00035, 0.00125, d1);
		float g1 = 1.0 - smoothstep(0.00055, 0.00230, d1);
		float c2 = (1.0 - smoothstep(0.00028, 0.00105, d2)) * 0.86;
		float g2 = (1.0 - smoothstep(0.00045, 0.00195, d2)) * 0.82;
		float tip_fade = 1.0 - smoothstep(ray_len * 0.64, ray_len * 1.02, r);
		float c3 = (1.0 - smoothstep(0.00022, 0.00085, d3)) * 0.65 * tip_fade;
		float g3 = (1.0 - smoothstep(0.00038, 0.00160, d3)) * 0.62 * tip_fade;

		// Directional prism catch along the fracture bevel normal
		vec2 seg_n = normalize(vec2(-sin(a1), cos(a1)));
		float bevel_catch = 0.56 + 0.44 * abs(dot(seg_n, light_2d));

		dark = max(dark, max(c1, max(c2, c3)) * 0.52);
		bright = max(bright, max(g1, max(g2, g3)) * bevel_catch * 0.92);

		// Crisp straight secondary shard fork branching off kink p1 on alternating rays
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

		// Straight polygonal spiderweb chord connecting neighboring rays near inner ring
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

	// Subtle translucent faceted glass-shard glint inside the shattered inner zone
	float shard_zone = (1.0 - smoothstep(max_r * 0.16, max_r * 0.34, r)) * smoothstep(pit_r * 0.8, pit_r * 1.4, r);
	float wedge_id = floor((chip_ang + 3.1415926) / 1.0471975);
	float shard_glint = shard_zone * hash12(vec2(wedge_id + seed * 3.0, seed * 11.0)) * 0.24;
	bright = max(bright, shard_glint);

	float hot = (chip_rim + (1.0 - smoothstep(pit_r, max_r * 0.42, r)) * bright * 0.72) * strength;
	return vec3(bright * strength, dark * strength, hot);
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
		// Physically mirrored upside-down console reflection with smooth 9-tap soft glass blur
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
		// Pure reflected light energy so glowing instruments never darken bright daylight skies
		dash_refl_energy = samp * (0.115 * refl_w);
		dash_refl_a = clamp(refl_w * 0.028, 0.0, 0.024);
	} else {
		float gauge_bars = 0.52 + 0.48 * sin(p_ang.x * 26.0) * cos(p_ang.y * 22.0);
		float fb_w = lower_band * (0.44 + 0.56 * fres) * gauge_bars;
		dash_refl_energy = ck_dash_col * (0.06 * fb_w);
		dash_refl_a = clamp(fb_w * 0.02, 0.0, 0.02);
	}

	// 3. Whisper-Fine Edge Micro-Scratches, Subtle Buffing Arcs & Rim Dust (never messy sticks!)
	float sc_fine = eval_scratch_layer(p_ang + vec2(0.13, -0.07), 15.5, 1.7, 0.0118, 0.55);
	float sc_med = eval_scratch_layer(vec2(p_ang.x * 0.86 - p_ang.y * 0.50, p_ang.x * 0.50 + p_ang.y * 0.86), 9.0, 4.3, 0.0102, 0.65);
	float sc_specks = eval_micro_specks(p_ang, 32.0, 2.9) * 0.60 + eval_micro_specks(p_ang + vec2(0.41, 0.19), 54.0, 7.4) * 0.40;
	float scratch_v = clamp((sc_fine * 0.82 + sc_med * 0.72) * edge_zone, 0.0, 1.0);
	float speck_v = clamp(sc_specks * edge_zone, 0.0, 1.0);
	float rim_dust = smoothstep(0.64, 1.12, edge_r) * fwd_hemisphere * (0.55 + 0.45 * sin(p_ang.x * 19.0 + p_ang.y * 14.0));

	float sun_glaze = 0.26 + 0.74 * sun_above * (0.32 + 0.68 * pow(sun_align, 2.0));
	vec3 scratch_light = ck_sun_col * (0.65 * sun_glaze)
		+ ck_sky_col * 0.34
		+ ck_dash_col * (0.24 * lower_band + 0.08)
		+ ck_muzzle_col * (ck_muzzle_int * 0.68);
	vec3 scratch_col = scratch_light * (scratch_v * 0.74 + speck_v * 0.36 + rim_dust * 0.06);
	float scratch_a = clamp(scratch_v * (0.11 + 0.10 * sun_glaze) + speck_v * 0.08 + rim_dust * 0.036, 0.0, 0.22);

	// 4. Dynamic Smaller Battle Damage Chips & Polygonal Glass Cracks (strictly peripheral!)
	vec3 crack_acc = vec3(0.0);
	if (ck_damage > 0.02 && fwd_hemisphere > 0.1) {
		vec2 l2d = normalize(vec2(l_v.x * (-ck_fwd_z), l_v.y) + vec2(0.001, 0.001));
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

	// 6. Bidirectional Planet <-> Space organic FBM canopy rim VFX (ZERO periodic sine rings/spokes!)
	vec3 atmo_glass_col = vec3(0.0);
	float atmo_glass_a = 0.0;
	if ((ck_reentry > 0.01 || ck_cloud_mist > 0.01 || ck_ascent > 0.01) && fwd_hemisphere > 0.05) {
		// Organic streaming coordinates flowing back over the sloped windscreen (-y -> +y)
		vec2 stream_uv = vec2(p_ang.x * 3.1, p_ang.y * 1.45);
		float n_warp = glass_fbm(stream_uv * 1.3 + vec2(0.0, -TIME * 2.6));
		float rim_tight = smoothstep(0.42, 1.06, edge_r + (n_warp - 0.5) * 0.22) * fwd_hemisphere;
		float rim_wide = smoothstep(0.36, 1.02, edge_r + (n_warp - 0.5) * 0.28) * fwd_hemisphere;
		if (ck_reentry > 0.01) {
			// Organic turbulent fiery plasma licking irregularly around outer canopy frame & nose lip!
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
			// Soft organic sunlit cloud-deck condensation & fine wind-streaked moisture beads near frame seals
			float m_turb = glass_fbm(vec2(p_ang.x * 5.4, p_ang.y * 1.8 - TIME * 4.2));
			float m_streak = glass_n2(vec2(p_ang.x * 26.0, p_ang.y * 4.2 - TIME * 9.5));
			float mist_v = (0.42 + 0.58 * smoothstep(0.28, 0.84, m_turb * 0.65 + m_streak * 0.35)) * rim_tight;
			vec3 mist_c = mix(ck_sky_col * 0.85 + vec3(0.26, 0.30, 0.34), ck_sun_col * 0.92 + vec3(0.18), 0.44);
			atmo_glass_col += mist_c * (mist_v * ck_cloud_mist * 0.72);
			atmo_glass_a += mist_v * ck_cloud_mist * 0.20;
		}
		if (ck_ascent > 0.01) {
			// Delicate wispy supersonic Mach vapor & stratosphere rim sheen (NEVER a thick white ring!)
			float a_turb = glass_fbm(vec2(p_ang.x * 4.2, p_ang.y * 1.6 - TIME * 7.2));
			float a_streak = glass_n2(vec2(p_ang.x * 18.0, p_ang.y * 2.8 - TIME * 12.5));
			float mach_v = smoothstep(0.36, 0.88, a_turb * 0.62 + a_streak * 0.38) * rim_tight * (0.45 + 0.55 * fres);
			vec3 mach_c = mix(vec3(0.46, 0.78, 1.0), vec3(0.92, 0.97, 1.0), smoothstep(0.35, 0.85, a_turb));
			atmo_glass_col += mach_c * (mach_v * ck_ascent * 0.78);
			atmo_glass_a += mach_v * ck_ascent * 0.13;
		}
	}

	float base_a = clamp((0.020 + fres * 0.15 + (tight_glint * 0.28 + curve_streak * 0.18) * sun_above + edge_bevel * 0.30 + ck_muzzle_int * 0.09 * fwd_hemisphere) * reticle_clear, 0.010, 0.32);
	float final_a = clamp(base_a + dash_refl_a + scratch_a + crack_a + atmo_glass_a, 0.010, 0.82);

	// Premultiplied additive compensation for live instrument reflections (never darkens bright sky)
	vec3 dash_refl_albedo = clamp(dash_refl_energy / max(final_a, 0.045), vec3(0.0), vec3(2.4));

	vec3 base_glass_col = tint_col.rgb * (0.09 + 0.28 * fres + edge_bevel)
		+ sky_refl * (0.12 + 0.44 * fres)
		+ sun_refl
		+ dash_refl_albedo
		+ muzzle_refl
		+ scratch_col
		+ atmo_glass_col;

	vec3 final_col = mix(base_glass_col, vec3(0.025, 0.022, 0.020), clamp(cr_dark * 0.72, 0.0, 0.72)) + crack_col;

	ALBEDO = final_col;
	ALPHA = final_a;
}
