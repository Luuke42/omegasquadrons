class_name VolumetricCloudDeck
extends Node3D

# Pillar 1 (Omega Squadrons v0.27.0): True Real-Time 3D Raymarched Volumetric Cloud Deck
# & Tilted Volumetric Sun-Shaft God-Rays for all atmospheric Star Wars theaters.
# - Pure procedural 3D cumulus FBM + cauliflower billow shaping + edge wisp erosion.
# - Analytic ray-slab intersection with seamless below / inside / above fly-through.
# - 2-tap directional sun self-shadowing, Beer-Lambert multi-scattering, Frostbite Powder,
#   and dual-lobe Henyey-Greenstein Mie forward/back scattering (silver-lining).
# - Internal 3D lightning point-scatter for Kamino storm cumulonimbus walls.
# - World-space anchored axial-billboard volumetric sun-shaft god-rays (skipped on mobile).
# - CPU density sampler mirror for CockpitLensFX condensation & WingtipTrails humidity.
# - ZERO screen-copy textures, ZERO direct res:// filesystem checks at runtime.
# - Forward+ Desktop, Android Forward Mobile (Galaxy A14), and OpenXR VR safe.
# Strictly 7-bit ASCII.

const SUPPORTED_THEATERS := {
	"bespin_day": true,
	"bespin_sunset": true,
	"scarif": true,
	"kamino": true,
	"narkina_5": true,
	"cato_neimoidia": true,
	"geonosis": true,
	"hoth": true,
	"mandalore": true,
	"jakku": true,
	"tatooine": true,
	"mon_cala": true,
	"mon_calamari": true,
	"mustafar": true,
	"umbara": true,
	"starkiller_base": true,
	"exegol": true,
	"sullust": true,
	"kessel": true,
	"corellia": true,
	"chandrila": true,
	"thyferra": true,
}

const VOLUMETRIC_SLAB_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_front, fog_disabled;

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;

uniform float u_deck_y_min = 340.0;
uniform float u_deck_y_max = 620.0;
uniform float u_max_ray_dist = 7200.0;
uniform float u_horizon_fade_start = 4200.0;
uniform float u_aerial_start = 2400.0;
uniform float u_aerial_end = 6900.0;
uniform float u_aerial_strength = 0.56;

uniform int max_steps = 16;
uniform float u_fast_mode = 0.0;
uniform float u_opacity = 1.0;
uniform float u_coverage = 0.50;
uniform float u_density_mult = 0.022;
uniform float u_cloud_scale = 0.0022;
uniform float u_billow_strength = 0.86;
uniform float u_detail_erode = 0.48;
uniform float u_cloud_sea_mode = 0.0;
uniform float u_wispy_mode = 0.0;
uniform float u_storm_darkening = 0.0;
uniform float u_seed_phase = 0.0;

uniform vec2 u_wind_offset = vec2(0.0, 0.0);
uniform float u_time = 0.0;
uniform vec3 u_sun_dir = vec3(-0.66, 0.40, -0.64);
uniform float u_sun_gain = 1.0;
uniform float u_mie_strength = 0.85;
uniform float u_bounce_strength = 0.24;

uniform vec3 u_cloud_lit_col : source_color = vec3(1.0, 0.99, 0.95);
uniform vec3 u_cloud_mid_col : source_color = vec3(0.76, 0.84, 0.92);
uniform vec3 u_cloud_shd_col : source_color = vec3(0.32, 0.54, 0.72);
uniform vec3 u_sun_col : source_color = vec3(1.0, 0.95, 0.82);
uniform vec3 u_horizon_col : source_color = vec3(0.66, 0.88, 0.98);
uniform vec3 u_bounce_col : source_color = vec3(0.18, 0.62, 0.74);

uniform float u_lightning_strength = 0.0;
uniform vec3 u_lightning_pos = vec3(-200.0, 380.0, -780.0);
uniform vec3 u_lightning_col : source_color = vec3(0.62, 0.86, 1.0);

varying vec3 v_world;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(h21(i), h21(i + vec2(1.0, 0.0)), u.x),
		mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float n000 = h31(i + vec3(0.0, 0.0, 0.0));
	float n100 = h31(i + vec3(1.0, 0.0, 0.0));
	float n010 = h31(i + vec3(0.0, 1.0, 0.0));
	float n110 = h31(i + vec3(1.0, 1.0, 0.0));
	float n001 = h31(i + vec3(0.0, 0.0, 1.0));
	float n101 = h31(i + vec3(1.0, 0.0, 1.0));
	float n011 = h31(i + vec3(0.0, 1.0, 1.0));
	float n111 = h31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, u.x);
	float nx10 = mix(n010, n110, u.x);
	float nx01 = mix(n001, n101, u.x);
	float nx11 = mix(n011, n111, u.x);
	float nxy0 = mix(nx00, nx10, u.y);
	float nxy1 = mix(nx01, nx11, u.y);
	return mix(nxy0, nxy1, u.z);
}

// Contrast-normalized 3D noise ([0.18..0.82] -> [0.0..1.0])
float n3n(vec3 p) {
	return clamp((n3(p) - 0.18) / 0.64, 0.0, 1.0);
}

// Orthonormal 3D rotation to eliminate lattice axis alignment across 14 km skies
vec3 rot3_cloud(vec3 p) {
	return vec3(
		0.80 * p.y + 0.60 * p.z,
		-0.80 * p.x + 0.36 * p.y - 0.48 * p.z,
		-0.60 * p.x - 0.48 * p.y + 0.64 * p.z
	);
}

float remap01(float v, float lo, float hi) {
	return clamp((v - lo) / max(0.0001, hi - lo), 0.0, 1.0);
}

float eval_hg(float cos_t, float g) {
	float g2 = g * g;
	float denom = max(0.048, 1.0 + g2 - 2.0 * g * cos_t);
	return (1.0 - g2) / (pow(denom, 1.5) * 12.5663706);
}

// Dual-lobe Henyey-Greenstein Mie phase (g1 = 0.72 silver-lining, g2 = -0.25 soft backscatter)
vec2 dual_hg_phase(float cos_t) {
	float fwd = min(eval_hg(cos_t, 0.72), 4.2);
	float back = eval_hg(cos_t, -0.25);
	float single_l = (fwd * 0.64 + back * 0.36) * 2.35;
	float multi_l = mix(0.079577, eval_hg(cos_t, 0.30), 0.58) * 3.10;
	return vec2(single_l, multi_l);
}

// Synchronized 2D macro cloud-street / cumulus-island coverage field (matches RealWorldTerrain 34-deg drift!)
// Returns vec3(bank_coverage, tower_height_energy, base_undulation)
vec3 sample_weather_2d(vec2 wp_xz) {
	vec2 adv = wp_xz + u_wind_offset + vec2(u_seed_phase * 137.0, -u_seed_phase * 89.0);
	vec2 cp = vec2(adv.x * 0.829 + adv.y * 0.559, -adv.x * 0.559 + adv.y * 0.829) * 0.00046;
	vec2 p1 = cp * vec2(2.05, 1.55) + vec2(1.18, -0.74);
	vec2 p2 = vec2(cp.x * 0.60 - cp.y * 0.80, cp.x * 0.80 + cp.y * 0.60) * vec2(4.15, 3.25) + vec2(-2.40, 3.85);
	float w1 = n2(p1);
	float w2 = n2(p2);
	float bank = clamp((w1 * 0.64 + w2 * 0.36 - 0.21) / 0.58, 0.0, 1.0);
	float tower = clamp((n2(cp * vec2(1.75, 2.05) + vec2(5.2, -3.1)) * 0.62 + w2 * 0.38 - 0.21) / 0.58, 0.0, 1.0);
	float base_u = clamp((n2(cp * vec2(3.6, 3.2) + vec2(-4.1, 2.3)) - 0.20) / 0.60, 0.0, 1.0);
	return vec3(bank, tower, base_u);
}

// 3D Procedural Cumulus Density: Schneider-style cauliflower billow erosion + rounded turrets + flat base
float cloud_density(vec3 p, float slab_thick, vec3 w, bool do_detail, float cam_dist, out float h_norm) {
	h_norm = clamp((p.y - u_deck_y_min) / max(slab_thick, 1.0), 0.0, 1.0);
	if (h_norm <= 0.004 || h_norm >= 0.996) {
		return 0.0;
	}

	// Subtle downwind convective shear so cumulus towers lean naturally with altitude
	vec2 shear = vec2(0.829, 0.559) * (h_norm * slab_thick * 0.26);
	vec3 q = vec3(p.x + u_wind_offset.x + shear.x, p.y * 1.10, p.z + u_wind_offset.y + shear.y) * u_cloud_scale;
	q += vec3(u_seed_phase * 3.7, 0.0, -u_seed_phase * 2.9);

	// 1) Primary 3D cumulus turret domes (wavelength ~360-440m, matching vertical cloud height!)
	float n1 = n3n(q);
	vec3 q2 = rot3_cloud(q * 2.13 + vec3(1.7, -2.3, 3.1));
	float n2_v = n3n(q2);

	// Crevice-erosion field: 1.0 along sharp 3D crease sheets, 0.0 inside plump rounded cauliflower lobes!
	float crease_1 = 1.0 - abs(n1 * 2.0 - 1.0);
	float crease_2 = 1.0 - abs(n2_v * 2.0 - 1.0);
	float puff_body = n1 * 0.66 + n2_v * 0.34;
	// Carve crisp rounded cauliflower bulges into base body
	float billow_body = remap01(puff_body, (crease_1 * 0.34 + crease_2 * 0.28) * u_billow_strength * 0.52, 0.96);

	float d = 0.0;
	if (u_wispy_mode > 0.5) {
		// High-altitude sunlit wispy altocumulus / cirrus streaks (Bespin upper deck)
		vec3 qw = vec3(q.x * 0.42, q.y * 1.35, q.z * 0.85);
		float nw = n3n(qw) * 0.64 + n3n(rot3_cloud(qw * 2.25)) * 0.36;
		float w_env = smoothstep(0.0, 0.22, h_norm) * (1.0 - smoothstep(0.46, 0.98, h_norm));
		float thresh_w = clamp(0.82 - u_coverage * 0.66, 0.16, 0.72);
		d = smoothstep(thresh_w, thresh_w + 0.28, nw * 0.56 + w.x * 0.54) * w_env;
	} else {
		// Organic undulating condensation base + narrowing cauliflower domes rising to varied anvil heights
		float base_lo = 0.02 + w.z * 0.09;
		float top_cap = mix(0.42, 0.98, clamp(w.x * 0.52 + w.y * 0.58, 0.0, 1.0));
		float h_eff = clamp((h_norm - base_lo) / max(0.25, top_cap - base_lo), 0.0, 1.0);
		float base_grad = smoothstep(0.0, 0.14, h_eff);
		float top_grad = 1.0 - smoothstep(0.68, 1.0, h_eff);

		// Taper horizontal cloud radius gracefully with height so towers form rounded cauliflower summits!
		float height_taper = pow(h_eff, 1.35) * 0.36;
		float cov_field = w.x * (0.76 + 0.34 * w.y);
		float thresh = clamp(0.86 - u_coverage * 0.66, 0.14, 0.72) + height_taper;
		float raw_shape = cov_field * 0.60 + billow_body * 0.56;
		d = smoothstep(thresh, thresh + 0.24, raw_shape) * base_grad * top_grad;

		// Bespin monumental rolling cloud-sea floor + towering sunlit cumulus banks
		if (u_cloud_sea_mode > 0.5) {
			float sea_undul = (n1 - 0.5) * 0.30 + (w.x - 0.5) * 0.26 + (n2_v - 0.5) * 0.16;
			float sea_crest = 0.36 + sea_undul;
			float sea_floor = smoothstep(0.0, 0.07, h_norm) * (1.0 - smoothstep(sea_crest - 0.16, sea_crest + 0.20, h_norm));
			float sea_d = sea_floor * (0.58 + 0.56 * billow_body);
			// Towering sculpted cauliflower cloud walls rising into the golden sunset sky
			float tower_mask = smoothstep(0.26, 0.72, w.x * 0.66 + w.y * 0.48);
			float t_h = clamp((h_norm - 0.10) / 0.88, 0.0, 1.0);
			float tower_v = smoothstep(0.0, 0.20, t_h) * (1.0 - smoothstep(0.64, 1.0, t_h));
			float tower_taper = pow(t_h, 1.30) * 0.28;
			float tower_d = smoothstep(0.34 + tower_taper, 0.66 + tower_taper, billow_body * 0.66 + tower_mask * 0.50) * tower_v * tower_mask * 1.15;
			d = max(max(d * 0.80, sea_d), tower_d);
		}
	}

	// Edge-only high-frequency cauliflower tuft & wisp erosion (3rd + near 4th octave!)
	if (do_detail && d > 0.01 && d < 0.90) {
		vec3 q3 = rot3_cloud(q2 * 2.24 + vec3(-2.7, 4.1, -1.9) + vec3(u_time * 0.012, 0.0, u_time * 0.007));
		float n3_v = n3n(q3);
		float tuft_erode = 1.0 - abs(n3_v * 2.0 - 1.0);
		if (cam_dist < 2600.0) {
			vec3 q4 = rot3_cloud(q3 * 2.15 + vec3(3.3, -1.9, 2.7));
			float n4_v = n3n(q4);
			tuft_erode = tuft_erode * 0.68 + (1.0 - abs(n4_v * 2.0 - 1.0)) * 0.32;
		}
		// Stronger billowing erosion near cloud tops and edges, softer flat bases
		float top_wispy = mix(0.65, 1.18, smoothstep(0.18, 0.78, h_norm));
		float erode_w = u_detail_erode * top_wispy * (1.0 - smoothstep(0.32, 0.88, d));
		d = remap01(d, tuft_erode * erode_w, 1.0 - erode_w * 0.10);
	}

	// Smooth top & bottom envelope safety feather (ZERO hard box cut lines!)
	float slab_feather = smoothstep(0.0, 0.05, h_norm) * (1.0 - smoothstep(0.93, 1.0, h_norm));
	return clamp(d * slab_feather, 0.0, 1.0);
}

// Cheap shadow-tap density (omits 3rd/4th detail octaves for high GPU throughput)
float cloud_density_shadow(vec3 p, float slab_thick) {
	float h_s = clamp((p.y - u_deck_y_min) / max(slab_thick, 1.0), 0.0, 1.0);
	if (h_s <= 0.004 || h_s >= 0.996) {
		return 0.0;
	}
	vec3 w_s = sample_weather_2d(p.xz);
	float h_out = 0.0;
	return cloud_density(p, slab_thick, w_s, false, 9999.0, h_out);
}

#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define DIFF_X dFdx
#define DIFF_Y dFdy
#else
#define DIFF_X dFdxFine
#define DIFF_Y dFdyFine
#endif

void fragment() {
	if (u_opacity <= 0.004) {
		discard;
	}

	vec3 ro = CAMERA_POSITION_WORLD;
	vec3 rd = normalize(v_world - ro);

	// Analytic ray-slab intersection against [u_deck_y_min, u_deck_y_max]
	float t_slab_near = 0.0;
	float t_slab_far = u_max_ray_dist;
	if (abs(rd.y) < 0.00005) {
		if (ro.y < u_deck_y_min || ro.y > u_deck_y_max) {
			t_slab_far = 0.0;
		}
	} else {
		float ty0 = (u_deck_y_min - ro.y) / rd.y;
		float ty1 = (u_deck_y_max - ro.y) / rd.y;
		t_slab_near = min(ty0, ty1);
		t_slab_far = max(ty0, ty1);
	}

	// Reconstruct linear scene depth from Reverse-Z hardware depth buffer (no screen-copy texture!)
	float raw_d = textureLod(depth_tex, SCREEN_UV, 0.0).r;
	float scene_dist = u_max_ray_dist;
	if (raw_d > 0.000005) {
		vec4 ndc = vec4(SCREEN_UV * 2.0 - 1.0, raw_d, 1.0);
		vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
		if (abs(view_pos.w) > 0.00001) {
			view_pos.xyz /= view_pos.w;
			scene_dist = min(length(view_pos.xyz), u_max_ray_dist);
		}
	}

	float t_start = max(t_slab_near, 2.0);
	float t_end = min(t_slab_far, min(scene_dist, u_max_ray_dist));

	float slab_thick = max(u_deck_y_max - u_deck_y_min, 16.0);
	vec3 sdir = normalize(u_sun_dir);
	float cos_theta = dot(rd, sdir);
	vec2 phase = dual_hg_phase(cos_theta);

	// The start of the ray is scattered to hide the steps. Each 2x2 block of pixels covers four different depths and
	// shares the result at the end: as smooth as four times the steps, and without a pattern of dots.
	vec2 quad_odd = step(0.5, fract(FRAGCOORD.xy * 0.5));
	float ign = fract(52.9829189 * fract(dot(floor(FRAGCOORD.xy * 0.5), vec2(0.06711056, 0.00583715))));
	ign = fract(ign + quad_odd.x * 0.5 + quad_odd.y * 0.25);

	int step_cap = clamp(max_steps, 4, 24);
	float n_steps = float(step_cap);
	float span = t_end - t_start;
	// Adaptive step size: tight inside cloud banks, 2.1x empty-space skip across clear sky!
	float fine_dt = clamp(span / (n_steps * 1.35), 24.0, 145.0);
	if (t_start < 120.0 && span > 900.0) {
		fine_dt = clamp(span / (n_steps * 1.85), 18.0, 95.0);
	}
	float t = t_start + fine_dt * (0.04 + ign * 0.92);
	float det_dist_cap = (u_fast_mode > 0.5) ? 1400.0 : 4600.0;

	vec3 accum_light = vec3(0.0);
	float trans = 1.0;
	float hit_dist_sum = 0.0;
	float opac_sum = 0.0;
	int active_steps = 0;
	bool in_empty = true;
	float prev_stride = 0.0;
	int max_iters = step_cap * 2 + 10;

	for (int i = 0; i < 58; i++) {
		if (i >= max_iters || active_steps >= step_cap || t >= t_end || trans < 0.028) {
			break;
		}
		float dist_grow = 1.0 + smoothstep(1400.0, 5600.0, t) * 0.95;
		float cur_dt = min(min(fine_dt * dist_grow, slab_thick * 0.42), max(12.0, t_end - t));
		vec3 p = ro + rd * t;

		// Cheap 2D weather gate skips empty open sky without evaluating 3D noise!
		vec3 w_cur = sample_weather_2d(p.xz);
		float min_cov_gate = (u_cloud_sea_mode > 0.5) ? -1.0 : clamp(0.46 - u_coverage * 0.62, 0.02, 0.42);
		float d_raw = 0.0;
		float h_norm = 0.5;
		if (w_cur.x > min_cov_gate) {
			bool use_det = (u_fast_mode < 0.5) && (t < det_dist_cap) && (trans > 0.12);
			d_raw = cloud_density(p, slab_thick, w_cur, use_det, t, h_norm);
		}

		if (d_raw > 0.010) {
			// Snap back half an empty-air stride on first cloud entry for razor-crisp edges
			if (in_empty && prev_stride > cur_dt * 1.25) {
				in_empty = false;
				t = max(t_start, t - prev_stride * 0.52);
				prev_stride = 0.0;
				continue;
			}
			in_empty = false;
			active_steps += 1;

			// Soft horizon distance fade & soft geometry intersection feather
			float hor_fade = 1.0 - smoothstep(u_horizon_fade_start, u_max_ray_dist * 0.985, t);
			float near_soft = smoothstep(2.0, 26.0, t);
			float geom_soft = (scene_dist < u_max_ray_dist - 10.0) ? clamp((scene_dist - t) / max(18.0, cur_dt * 0.9), 0.0, 1.0) : 1.0;
			float dens = d_raw * hor_fade * near_soft * geom_soft * u_density_mult;

			if (dens > 0.00008) {
				// 2-tap directional sun self-shadowing (1-tap on mobile/VR fast path)
				float l_step1 = slab_thick * 0.13;
				float l_step2 = slab_thick * 0.40;
				float d_s1 = cloud_density_shadow(p + sdir * l_step1, slab_thick);
				float d_s2 = (u_fast_mode > 0.5) ? (d_s1 * 0.72) : cloud_density_shadow(p + sdir * l_step2, slab_thick);

				// Vertical height-column AO keeps cloud undersides richly sculpted & deep
				float col_occ = (1.0 - smoothstep(0.06, 0.84, h_norm)) * (0.42 + 0.78 * w_cur.x) * (0.58 + 0.62 * u_storm_darkening);
				float tau_sun = (d_s1 * 0.64 + d_s2 * 0.36) * (slab_thick * u_density_mult * 0.92) + d_raw * 0.48 + col_occ * 0.88;

				// Beer-Lambert + Frostbite Powder Effect + Dual-Lobe Henyey-Greenstein Mie Phase
				float beer = exp(-tau_sun * 1.75);
				float multi2 = exp(-tau_sun * 0.48);
				float multi3 = exp(-tau_sun * 0.15);
				float powder = 1.0 - exp(-tau_sun * 2.55);
				float fwd_mask = smoothstep(0.24, 0.90, cos_theta);
				float beer_pow = mix(beer * (0.38 + 1.38 * powder), beer * 1.24, fwd_mask);

				float sky_open = smoothstep(0.05, 0.82, h_norm);
				float sun_energy = (phase.x * beer_pow * (0.44 + 0.56 * sky_open)
					+ phase.y * multi2 * 0.52 * (0.40 + 0.60 * sky_open)
					+ 0.22 * multi3 * sky_open) * u_sun_gain;

				// Blazing Mie forward-scatter silver-lining rim around sunlit cauliflower edges!
				float edge_thin = (1.0 - smoothstep(0.16, 0.72, d_raw)) * smoothstep(0.02, 0.28, d_raw);
				float silver_rim = pow(max(cos_theta, 0.0), 6.0) * (beer * 0.65 + multi2 * 0.35) * (0.35 + 1.05 * edge_thin) * u_mie_strength * u_sun_gain;

				float storm_att = 1.0 - u_storm_darkening * (0.72 - 0.32 * sky_open);
				vec3 direct_col = u_sun_col * u_cloud_lit_col * (sun_energy * 1.04 + silver_rim * 1.42) * storm_att;

				// Height-blended sky zenith/horizon ambient fill + planetary under-bounce
				vec3 amb_low = mix(u_cloud_shd_col, u_cloud_mid_col, smoothstep(0.05, 0.50, h_norm));
				vec3 amb_col = mix(amb_low, u_cloud_lit_col * 0.84, smoothstep(0.42, 0.92, h_norm)) * (0.50 + 0.50 * sky_open);
				vec3 under_bounce = u_bounce_col * pow(1.0 - h_norm, 1.7) * u_bounce_strength * (0.65 + 0.35 * (1.0 - u_storm_darkening));
				vec3 lit_col = direct_col + amb_col + under_bounce;

				// Localized internal 3D lightning point-flash scattering (Kamino / storm cumulonimbus!)
				if (u_lightning_strength > 0.005) {
					float d_lt = length(p - u_lightning_pos);
					float core_lt = exp(-d_lt / 220.0);
					float halo_lt = exp(-d_lt / 560.0);
					float scatter_lt = halo_lt * (0.35 + 1.15 * d_raw);
					lit_col += u_lightning_col * u_lightning_strength * (scatter_lt * 1.05 + core_lt * 2.40);
				}

				// Gentle HDR highlight protection (preserves luminous white crowns & crisp silver rims!)
				lit_col = lit_col / (vec3(1.0) + lit_col * 0.11);

				float step_trans = exp(-dens * cur_dt);
				float step_alpha = 1.0 - step_trans;
				float w_acc = trans * step_alpha;
				accum_light += lit_col * w_acc;
				hit_dist_sum += t * w_acc;
				opac_sum += w_acc;
				trans *= step_trans;
			}
			t += cur_dt;
			prev_stride = cur_dt;
		} else {
			// 2.1x empty-space stride across clear sky (1.0x right after exiting a cloud edge)
			float empty_stride = in_empty ? (cur_dt * 2.15) : cur_dt;
			t += empty_stride;
			prev_stride = empty_stride;
			in_empty = true;
		}
	}

	float final_a = clamp(opac_sum / 0.965, 0.0, 1.0);

	vec3 cloud_rgb = accum_light / max(opac_sum, 0.004);
	float avg_dist = hit_dist_sum / max(opac_sum, 0.004);
	float aerial = smoothstep(u_aerial_start, u_aerial_end, avg_dist);
	cloud_rgb = mix(cloud_rgb, u_horizon_col, aerial * u_aerial_strength);

	final_a = clamp(final_a * u_opacity, 0.0, 0.98);

	// Blocks that straddle the edge of an object in front do not share, otherwise the object gets a bright fringe
	vec4 px = vec4(cloud_rgb * final_a, final_a);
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

const GODRAY_SHAFT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 u_sun_dir = vec3(-0.66, 0.40, -0.64);
uniform vec3 u_ray_col : source_color = vec3(1.0, 0.95, 0.82);
uniform float u_strength = 0.75;
uniform float u_opacity = 1.0;
uniform float u_time = 0.0;
uniform vec2 u_wind_offset = vec2(0.0, 0.0);

varying vec2 v_uv;
varying vec3 v_world;
varying float v_seed;
varying float v_axial_fade;
varying float v_dist_fade;

float gr_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float gr_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(gr_h21(i), gr_h21(i + vec2(1.0, 0.0)), u.x),
		mix(gr_h21(i + vec2(0.0, 1.0)), gr_h21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

void vertex() {
	v_uv = UV;
	v_seed = INSTANCE_CUSTOM.x;
	float width_sc = INSTANCE_CUSTOM.y > 0.01 ? INSTANCE_CUSTOM.y : 260.0;
	float len_sc = INSTANCE_CUSTOM.z > 0.01 ? INSTANCE_CUSTOM.z : 1050.0;
	float inst_alpha = INSTANCE_CUSTOM.w > 0.01 ? INSTANCE_CUSTOM.w : 1.0;

	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 axis_y = normalize(u_sun_dir);
	vec3 cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 view_to_cam = to_cam / dist;

	// Axial billboard: lock shaft axis strictly along sun_dir, rotate ribbon around sun_dir toward camera
	vec3 side = cross(axis_y, view_to_cam);
	float side_len = length(side);
	if (side_len < 0.001) {
		vec3 fb = abs(axis_y.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
		side = normalize(cross(axis_y, fb));
	} else {
		side /= side_len;
	}

	// Natural atmospheric fan widening from cloud-break origin (UV.y=1) down toward terrain/ocean (UV.y=0)
	float taper = mix(1.48, 0.52, UV.y);
	float local_x = (UV.x - 0.5) * width_sc * taper;
	float local_y = (UV.y - 0.5) * len_sc;
	vec3 world_p = inst_pos + side * local_x + axis_y * local_y;

	v_world = world_p;
	// Fade out smoothly when camera looks directly down/up the shaft axis
	v_axial_fade = (1.0 - smoothstep(0.74, 0.96, abs(dot(view_to_cam, axis_y)))) * inst_alpha;
	// Smooth radial near & far fade so beams never pop near camera or tile boundary
	float hdist = length(inst_pos.xz - cam_pos.xz);
	v_dist_fade = smoothstep(160.0, 460.0, hdist) * (1.0 - smoothstep(1550.0, 2650.0, hdist));

	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(world_p, 1.0);
}

void fragment() {
	if (u_opacity * u_strength <= 0.004) {
		discard;
	}

	// Soft bell-curve horizontal cross-section (ZERO polygon edges!)
	float edge_x = clamp(sin(v_uv.x * 3.14159265), 0.0, 1.0);
	float core_x = pow(edge_x, 2.0);

	// Soft vertical fade at cloud-gap entry (top) and ocean/terrain diffusion (bottom)
	float top_fade = smoothstep(1.0, 0.76, v_uv.y);
	float bot_fade = smoothstep(0.0, 0.24, v_uv.y);
	float v_mask = top_fade * bot_fade;

	// Animated crepuscular sub-shaft striations drifting slowly with cloud breaks
	float drift = (u_wind_offset.x * 0.0010 + u_time * 0.015) + v_seed * 7.31;
	float s1 = gr_n2(vec2(v_uv.x * 5.2 + drift, v_uv.y * 0.45 + v_seed * 3.1));
	float s2 = gr_n2(vec2(v_uv.x * 11.5 - drift * 0.60, v_uv.y * 0.90 - v_seed * 5.7));
	float striations = smoothstep(0.22, 0.80, s1 * 0.65 + s2 * 0.35);
	float sub_ribs = 0.55 + 0.45 * sin((v_uv.x * 14.0 + v_seed * 6.28) + s1 * 2.2);

	// Forward-scatter Mie glow boost when looking toward the sunlit direction
	vec3 vd = normalize(v_world - CAMERA_POSITION_WORLD);
	float sun_dot = max(dot(vd, normalize(u_sun_dir)), 0.0);
	float mie_k = 0.48 + 0.95 * pow(sun_dot, 2.2);

	// Soft atmospheric shimmer modulation so shafts breathe organically
	float breath = 0.80 + 0.20 * sin(u_time * 0.36 + v_seed * 6.28318);
	// Pure additive SRC_ALPHA weight (do NOT pre-multiply ALBEDO by intensity!)
	float intensity = core_x * v_mask * (0.28 + 0.72 * striations) * sub_ribs * mie_k * breath * v_axial_fade * v_dist_fade * u_strength * u_opacity * 0.28;
	if (intensity < 0.003) {
		discard;
	}

	// Luminous sunlit gold-white near cloud break, softer hazy veil descending toward water
	vec3 col = mix(u_ray_col * 0.85, u_ray_col * 1.25, v_uv.y);
	ALBEDO = col;
	ALPHA = clamp(intensity, 0.0, 0.36);
}
"""

static var _slab_shader: Shader = null
static var _godray_shader: Shader = null

var _theater_id: String = ""
var _quality_mode: String = "ultra"
var _mobile_mode: bool = false
var _vr_mode: bool = false
var _active: bool = false

var _deck_y_min: float = 340.0
var _deck_y_max: float = 620.0
var _upper_y_min: float = 0.0
var _upper_y_max: float = 0.0
var _has_upper_deck: bool = false

var _coverage: float = 0.50
var _density_mult: float = 0.022
var _cloud_scale: float = 0.0022
var _billow_strength: float = 0.86
var _cloud_sea_mode: float = 0.0
var _seed_phase: float = 0.0
var _sun_dir: Vector3 = Vector3(-0.66, 0.40, -0.64).normalized()
var _wind_vel: Vector2 = Vector2(13.0, 6.0)
var _wind_offset: Vector2 = Vector2.ZERO
var _sim_time: float = 0.0
var _atmo_blend: float = 1.0
var _base_opacity: float = 0.96
var _godray_strength: float = 0.75

var _cloud_lit_col: Color = Color(1.0, 0.99, 0.95)
var _cloud_mid_col: Color = Color(0.76, 0.84, 0.92)
var _sun_col: Color = Color(1.0, 0.95, 0.82)
var _lightning_col: Color = Color(0.62, 0.86, 1.0)
var _lightning_strength: float = 0.0
var _lightning_pos: Vector3 = Vector3(-200.0, 380.0, -780.0)

var _primary_mesh: MeshInstance3D = null
var _primary_mat: ShaderMaterial = null
var _upper_mesh: MeshInstance3D = null
var _upper_mat: ShaderMaterial = null
var _godray_mmi: MultiMeshInstance3D = null
var _godray_mat: ShaderMaterial = null
var _godray_seeds: Array[Dictionary] = []
var _godray_tile_span: float = 3400.0


static func supports_theater(theater_id: String) -> bool:
	var tid: String = theater_id.strip_edges().to_lower()
	return SUPPORTED_THEATERS.has(tid)


func setup(
	theater_id: String,
	sun_dir: Vector3,
	quality_mode: String = "ultra",
	mobile_mode: bool = false,
	vr_mode: bool = false,
	prof: Dictionary = {}
) -> void:
	_clear_nodes()
	_theater_id = theater_id.strip_edges().to_lower()
	_quality_mode = quality_mode.strip_edges().to_lower()
	_mobile_mode = mobile_mode
	_vr_mode = vr_mode
	_sim_time = 0.0
	_wind_offset = Vector2.ZERO
	_lightning_strength = 0.0
	_atmo_blend = 1.0
	_active = false

	if not supports_theater(_theater_id):
		visible = false
		return

	if sun_dir.length_squared() > 0.0001:
		_sun_dir = sun_dir.normalized()
	else:
		_sun_dir = Vector3(-0.42, 0.34, -0.84).normalized()
	if _sun_dir.y < 0.08:
		_sun_dir = Vector3(_sun_dir.x, 0.14, _sun_dir.z).normalized()

	var cfg: Dictionary = _build_theater_config(_theater_id, prof)
	_deck_y_min = float(cfg["deck_y_min"])
	_deck_y_max = float(cfg["deck_y_max"])
	_upper_y_min = float(cfg["upper_y_min"])
	_upper_y_max = float(cfg["upper_y_max"])
	_has_upper_deck = (_upper_y_max > _upper_y_min + 10.0) and (not _mobile_mode) and (not _vr_mode)

	_coverage = float(cfg["coverage"])
	_density_mult = float(cfg["density_mult"])
	_cloud_scale = float(cfg["cloud_scale"])
	_billow_strength = float(cfg["billow_strength"])
	_cloud_sea_mode = float(cfg["cloud_sea_mode"])
	_seed_phase = float(cfg["seed_phase"])
	_wind_vel = cfg["wind_vel"] as Vector2
	_base_opacity = float(cfg["opacity"])
	_godray_strength = float(cfg["godray_strength"])
	_cloud_lit_col = cfg["cloud_lit_col"] as Color
	_cloud_mid_col = cfg["cloud_mid_col"] as Color
	_sun_col = cfg["sun_col"] as Color
	_lightning_col = cfg["lightning_col"] as Color

	var steps: int = _resolve_step_count(_quality_mode, _mobile_mode, _vr_mode)
	var fast_mode: float = 1.0 if (_mobile_mode or _vr_mode or _quality_mode == "low") else 0.0
	var max_dist: float = 4400.0 if _mobile_mode else (5600.0 if _vr_mode else 7200.0)
	var box_xz: float = maxf(max_dist * 2.0 + 400.0, 14400.0 if not _mobile_mode else 9400.0)

	if _slab_shader == null:
		_slab_shader = Shader.new()
		_slab_shader.code = VOLUMETRIC_SLAB_SHADER

	_primary_mat = _create_slab_material(cfg, _deck_y_min, _deck_y_max, steps, fast_mode, max_dist, false)
	_primary_mat.render_priority = -3
	_primary_mesh = _create_slab_box("VolumetricCloudSlab", box_xz, _deck_y_min, _deck_y_max, _primary_mat)
	add_child(_primary_mesh)

	if _has_upper_deck:
		var upper_steps: int = clampi(int(roundf(float(steps) * 0.65)), 6, 12)
		_upper_mat = _create_slab_material(cfg, _upper_y_min, _upper_y_max, upper_steps, fast_mode, max_dist, true)
		_upper_mat.render_priority = -4
		_upper_mesh = _create_slab_box("VolumetricUpperDeck", box_xz + 600.0, _upper_y_min, _upper_y_max, _upper_mat)
		add_child(_upper_mesh)

	# Tilted volumetric sun-shaft god-rays (strictly skipped on Mobile Performance mode for Galaxy A14 FPS!)
	if (not _mobile_mode) and _godray_strength > 0.05 and _quality_mode != "low":
		_build_godrays(cfg)

	_active = true
	visible = true
	update_deck(0.0, Vector3.ZERO, Vector3.ZERO, 1.0)


func update_deck(delta: float, cam_pos: Vector3, player_pos: Vector3, atmo_blend: float = 1.0) -> float:
	if not _active:
		return 0.0

	var dt: float = clampf(delta, 0.0, 0.25)
	_sim_time += dt
	_wind_offset += _wind_vel * dt
	_atmo_blend = clampf(atmo_blend, 0.0, 1.0)

	if _atmo_blend <= 0.005:
		if visible:
			visible = false
		return 0.0
	if not visible:
		visible = true

	var eff_op: float = _base_opacity * _atmo_blend

	if _primary_mesh != null and is_instance_valid(_primary_mesh):
		var cy: float = (_deck_y_min + _deck_y_max) * 0.5
		_primary_mesh.global_position = Vector3(cam_pos.x, cy, cam_pos.z)
	if _primary_mat != null:
		_primary_mat.set_shader_parameter("u_wind_offset", _wind_offset)
		_primary_mat.set_shader_parameter("u_time", _sim_time)
		_primary_mat.set_shader_parameter("u_opacity", eff_op)

	if _upper_mesh != null and is_instance_valid(_upper_mesh):
		var uy: float = (_upper_y_min + _upper_y_max) * 0.5
		_upper_mesh.global_position = Vector3(cam_pos.x, uy, cam_pos.z)
	if _upper_mat != null:
		_upper_mat.set_shader_parameter("u_wind_offset", _wind_offset * 1.45)
		_upper_mat.set_shader_parameter("u_time", _sim_time)
		_upper_mat.set_shader_parameter("u_opacity", eff_op * 0.72)

	if _godray_mmi != null and is_instance_valid(_godray_mmi) and _godray_mat != null:
		_update_godray_transforms(cam_pos)
		_godray_mat.set_shader_parameter("u_time", _sim_time)
		_godray_mat.set_shader_parameter("u_wind_offset", _wind_offset)
		_godray_mat.set_shader_parameter("u_opacity", _atmo_blend)

	return clampf(sample_density_at(player_pos) * _atmo_blend, 0.0, 1.0)


func sample_density_at(world_pos: Vector3) -> float:
	if not _active:
		return 0.0
	var d_best: float = _sample_slab_cpu(
		world_pos,
		_deck_y_min,
		_deck_y_max,
		_wind_offset,
		_coverage,
		_cloud_sea_mode,
		false
	)
	if _has_upper_deck:
		var d_up: float = _sample_slab_cpu(
			world_pos,
			_upper_y_min,
			_upper_y_max,
			_wind_offset * 1.45,
			clampf(_coverage * 0.72, 0.22, 0.70),
			0.0,
			true
		)
		d_best = maxf(d_best, d_up * 0.70)
	return clampf(d_best, 0.0, 1.0)


func set_lightning_flash(strength: float, world_pos: Vector3) -> void:
	_lightning_strength = clampf(strength, 0.0, 3.0)
	_lightning_pos = world_pos
	if _primary_mat != null:
		_primary_mat.set_shader_parameter("u_lightning_strength", _lightning_strength)
		_primary_mat.set_shader_parameter("u_lightning_pos", _lightning_pos)
	if _upper_mat != null:
		_upper_mat.set_shader_parameter("u_lightning_strength", _lightning_strength * 0.65)
		_upper_mat.set_shader_parameter("u_lightning_pos", _lightning_pos)


func get_wind_offset() -> Vector2:
	return _wind_offset


func get_deck_bounds() -> Vector2:
	return Vector2(_deck_y_min, _deck_y_max)


func get_cloud_tint() -> Color:
	return _cloud_mid_col


func get_sun_tint() -> Color:
	return _sun_col


func get_cover_scale() -> float:
	return clampf(_coverage / 0.50, 0.35, 1.75)


func _clear_nodes() -> void:
	if _primary_mesh != null and is_instance_valid(_primary_mesh):
		_primary_mesh.queue_free()
	if _upper_mesh != null and is_instance_valid(_upper_mesh):
		_upper_mesh.queue_free()
	if _godray_mmi != null and is_instance_valid(_godray_mmi):
		_godray_mmi.queue_free()
	_primary_mesh = null
	_primary_mat = null
	_upper_mesh = null
	_upper_mat = null
	_godray_mmi = null
	_godray_mat = null
	_godray_seeds.clear()


static func _resolve_step_count(qmode: String, mobile_mode: bool, vr_mode: bool) -> int:
	if mobile_mode or vr_mode or qmode == "low":
		return 6
	if qmode == "balanced" or qmode == "medium":
		return 10
	return 16


func _create_slab_box(node_name: String, box_xz: float, y_min: float, y_max: float, mat: ShaderMaterial) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = node_name
	var bm := BoxMesh.new()
	# Pad box height by +-16m so camera near-plane never clips the slab face during fly-through entry/exit
	bm.size = Vector3(box_xz, (y_max - y_min) + 32.0, box_xz)
	mi.mesh = bm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.extra_cull_margin = 16384.0
	mi.position = Vector3(0.0, (y_min + y_max) * 0.5, 0.0)
	return mi


func _create_slab_material(
	cfg: Dictionary,
	y_min: float,
	y_max: float,
	steps: int,
	fast_mode: float,
	max_dist: float,
	is_upper: bool
) -> ShaderMaterial:
	var mat := ShaderMaterial.new()
	mat.shader = _slab_shader
	mat.set_shader_parameter("u_deck_y_min", y_min)
	mat.set_shader_parameter("u_deck_y_max", y_max)
	mat.set_shader_parameter("u_max_ray_dist", max_dist)
	mat.set_shader_parameter("u_horizon_fade_start", max_dist * 0.62)
	mat.set_shader_parameter("u_aerial_start", max_dist * 0.28)
	mat.set_shader_parameter("u_aerial_end", max_dist * 0.94)
	mat.set_shader_parameter("u_aerial_strength", float(cfg["aerial_strength"]))

	mat.set_shader_parameter("max_steps", steps)
	mat.set_shader_parameter("u_fast_mode", fast_mode)
	mat.set_shader_parameter("u_opacity", float(cfg["opacity"]) * (0.72 if is_upper else 1.0))
	mat.set_shader_parameter("u_coverage", clampf(float(cfg["coverage"]) * 0.72, 0.24, 0.68) if is_upper else float(cfg["coverage"]))
	mat.set_shader_parameter("u_density_mult", float(cfg["density_mult"]) * (0.64 if is_upper else 1.0))
	mat.set_shader_parameter("u_cloud_scale", float(cfg["cloud_scale"]) * (0.78 if is_upper else 1.0))
	mat.set_shader_parameter("u_billow_strength", float(cfg["billow_strength"]))
	mat.set_shader_parameter("u_detail_erode", float(cfg["detail_erode"]))
	mat.set_shader_parameter("u_cloud_sea_mode", 0.0 if is_upper else float(cfg["cloud_sea_mode"]))
	mat.set_shader_parameter("u_wispy_mode", 1.0 if is_upper else 0.0)
	mat.set_shader_parameter("u_storm_darkening", float(cfg["storm_darkening"]) * (0.55 if is_upper else 1.0))
	mat.set_shader_parameter("u_seed_phase", float(cfg["seed_phase"]) + (17.3 if is_upper else 0.0))

	mat.set_shader_parameter("u_wind_offset", _wind_offset)
	mat.set_shader_parameter("u_time", _sim_time)
	mat.set_shader_parameter("u_sun_dir", _sun_dir)
	mat.set_shader_parameter("u_sun_gain", float(cfg["sun_gain"]))
	mat.set_shader_parameter("u_mie_strength", float(cfg["mie_strength"]) * (1.18 if is_upper else 1.0))
	mat.set_shader_parameter("u_bounce_strength", float(cfg["bounce_strength"]) * (0.45 if is_upper else 1.0))

	var lit_c: Color = cfg["cloud_lit_col"] as Color
	var mid_c: Color = cfg["cloud_mid_col"] as Color
	var shd_c: Color = cfg["cloud_shd_col"] as Color
	var sun_c: Color = cfg["sun_col"] as Color
	var hor_c: Color = cfg["horizon_col"] as Color
	var bnc_c: Color = cfg["bounce_col"] as Color
	var ltn_c: Color = cfg["lightning_col"] as Color

	mat.set_shader_parameter("u_cloud_lit_col", Color(lit_c.r, lit_c.g, lit_c.b))
	mat.set_shader_parameter("u_cloud_mid_col", Color(mid_c.r, mid_c.g, mid_c.b))
	mat.set_shader_parameter("u_cloud_shd_col", Color(shd_c.r, shd_c.g, shd_c.b))
	mat.set_shader_parameter("u_sun_col", Color(sun_c.r, sun_c.g, sun_c.b))
	mat.set_shader_parameter("u_horizon_col", Color(hor_c.r, hor_c.g, hor_c.b))
	mat.set_shader_parameter("u_bounce_col", Color(bnc_c.r, bnc_c.g, bnc_c.b))

	mat.set_shader_parameter("u_lightning_strength", _lightning_strength)
	mat.set_shader_parameter("u_lightning_pos", _lightning_pos)
	mat.set_shader_parameter("u_lightning_col", Color(ltn_c.r, ltn_c.g, ltn_c.b))
	return mat


func _build_godrays(cfg: Dictionary) -> void:
	if _godray_shader == null:
		_godray_shader = Shader.new()
		_godray_shader.code = GODRAY_SHAFT_SHADER

	var beam_count: int = 6 if _vr_mode else (8 if _quality_mode == "balanced" else 11)
	var rng := RandomNumberGenerator.new()
	rng.seed = int(roundf(float(cfg["seed_phase"]) * 911.0)) + 2701

	_godray_seeds.clear()
	var shaft_top_y: float = _deck_y_min + 35.0
	if _cloud_sea_mode > 0.5 and _has_upper_deck:
		shaft_top_y = _upper_y_min + 25.0
	elif _cloud_sea_mode > 0.5:
		shaft_top_y = _deck_y_max + 220.0
	var shaft_bot_y: float = float(cfg["godray_floor_y"])
	var vert_drop: float = maxf(260.0, shaft_top_y - shaft_bot_y)
	var sin_elev: float = maxf(0.20, _sun_dir.y)
	var base_len: float = clampf(vert_drop / sin_elev, 420.0, 2100.0)
	var mid_y: float = (shaft_top_y + shaft_bot_y) * 0.5

	for i in range(beam_count):
		var ang: float = (float(i) / float(beam_count)) * TAU + rng.randf_range(-0.24, 0.24)
		var rad: float = rng.randf_range(440.0, 1480.0)
		var ox: float = cos(ang) * rad
		var oz: float = sin(ang) * rad
		var w_sc: float = rng.randf_range(165.0, 320.0)
		var l_sc: float = base_len * rng.randf_range(0.86, 1.16)
		var a_sc: float = rng.randf_range(0.72, 1.08)
		_godray_seeds.append({
			"ox": ox,
			"oy": mid_y + rng.randf_range(-35.0, 35.0),
			"oz": oz,
			"seed": rng.randf(),
			"width": w_sc,
			"length": l_sc,
			"alpha": a_sc,
		})

	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = false
	mm.use_custom_data = true
	mm.mesh = qm
	mm.instance_count = beam_count
	for i in range(beam_count):
		var sd: Dictionary = _godray_seeds[i]
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, Vector3(float(sd["ox"]), float(sd["oy"]), float(sd["oz"]))))
		mm.set_instance_custom_data(i, Color(float(sd["seed"]), float(sd["width"]), float(sd["length"]), float(sd["alpha"])))

	_godray_mat = ShaderMaterial.new()
	_godray_mat.shader = _godray_shader
	_godray_mat.render_priority = -1
	var rcol: Color = cfg["godray_col"] as Color
	_godray_mat.set_shader_parameter("u_sun_dir", _sun_dir)
	_godray_mat.set_shader_parameter("u_ray_col", Color(rcol.r, rcol.g, rcol.b))
	_godray_mat.set_shader_parameter("u_strength", _godray_strength)
	_godray_mat.set_shader_parameter("u_opacity", 1.0)
	_godray_mat.set_shader_parameter("u_time", _sim_time)
	_godray_mat.set_shader_parameter("u_wind_offset", _wind_offset)

	_godray_mmi = MultiMeshInstance3D.new()
	_godray_mmi.name = "VolumetricSunShafts"
	_godray_mmi.multimesh = mm
	_godray_mmi.material_override = _godray_mat
	_godray_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_godray_mmi.extra_cull_margin = 16384.0
	add_child(_godray_mmi)


func _update_godray_transforms(cam_pos: Vector3) -> void:
	if _godray_mmi == null or _godray_mmi.multimesh == null:
		return
	var mm: MultiMesh = _godray_mmi.multimesh
	var span: float = _godray_tile_span
	var half: float = span * 0.5
	var drift_xz: Vector2 = -_wind_offset * 0.55
	for i in range(_godray_seeds.size()):
		var sd: Dictionary = _godray_seeds[i]
		var wx: float = float(sd["ox"]) + drift_xz.x
		var wz: float = float(sd["oz"]) + drift_xz.y
		# World-space tile wrap around camera XZ so shafts preserve true 3D parallax endlessly
		var rx: float = wrapf(wx - cam_pos.x + half, 0.0, span) - half + cam_pos.x
		var rz: float = wrapf(wz - cam_pos.z + half, 0.0, span) - half + cam_pos.z
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY, Vector3(rx, float(sd["oy"]), rz)))


func _build_theater_config(tid: String, prof: Dictionary) -> Dictionary:
	var cfg: Dictionary = {
		"deck_y_min": 340.0,
		"deck_y_max": 620.0,
		"upper_y_min": 0.0,
		"upper_y_max": 0.0,
		"coverage": 0.52,
		"density_mult": 0.022,
		"cloud_scale": 0.0023,
		"billow_strength": 0.86,
		"detail_erode": 0.46,
		"cloud_sea_mode": 0.0,
		"storm_darkening": 0.0,
		"opacity": 0.96,
		"aerial_strength": 0.50,
		"sun_gain": 1.05,
		"mie_strength": 0.86,
		"bounce_strength": 0.24,
		"godray_strength": 0.78,
		"godray_floor_y": -145.0,
		"seed_phase": 1.0,
		"wind_vel": Vector2(13.0, 6.0),
		"cloud_lit_col": Color(1.0, 0.99, 0.96),
		"cloud_mid_col": Color(0.76, 0.84, 0.92),
		"cloud_shd_col": Color(0.36, 0.54, 0.74),
		"sun_col": Color(1.0, 0.95, 0.84),
		"horizon_col": Color(0.70, 0.86, 0.96),
		"bounce_col": Color(0.28, 0.52, 0.70),
		"godray_col": Color(1.0, 0.95, 0.84),
		"lightning_col": Color(0.62, 0.86, 1.0),
	}

	match tid:
		"bespin_day":
			cfg["deck_y_min"] = -180.0
			cfg["deck_y_max"] = 180.0
			cfg["upper_y_min"] = 520.0
			cfg["upper_y_max"] = 760.0
			cfg["coverage"] = 0.72
			cfg["density_mult"] = 0.020
			cfg["cloud_scale"] = 0.0021
			cfg["billow_strength"] = 0.88
			cfg["detail_erode"] = 0.44
			cfg["cloud_sea_mode"] = 1.0
			cfg["aerial_strength"] = 0.56
			cfg["sun_gain"] = 1.12
			cfg["mie_strength"] = 0.96
			cfg["bounce_strength"] = 0.24
			cfg["godray_strength"] = 0.74
			cfg["godray_floor_y"] = -140.0
			cfg["seed_phase"] = 3.1
			cfg["wind_vel"] = Vector2(12.0, 5.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.98, 0.93)
			cfg["cloud_mid_col"] = Color(0.84, 0.86, 0.92)
			cfg["cloud_shd_col"] = Color(0.46, 0.54, 0.68)
			cfg["sun_col"] = Color(1.0, 0.94, 0.80)
			cfg["horizon_col"] = Color(0.88, 0.88, 0.90)
			cfg["bounce_col"] = Color(0.66, 0.72, 0.84)
			cfg["godray_col"] = Color(1.0, 0.94, 0.80)
		"bespin_sunset":
			cfg["deck_y_min"] = -160.0
			cfg["deck_y_max"] = 200.0
			cfg["upper_y_min"] = 560.0
			cfg["upper_y_max"] = 820.0
			cfg["coverage"] = 0.70
			cfg["density_mult"] = 0.022
			cfg["cloud_scale"] = 0.0021
			cfg["billow_strength"] = 0.92
			cfg["detail_erode"] = 0.46
			cfg["cloud_sea_mode"] = 1.0
			cfg["aerial_strength"] = 0.58
			cfg["sun_gain"] = 1.18
			cfg["mie_strength"] = 1.32
			cfg["bounce_strength"] = 0.34
			cfg["godray_strength"] = 0.96
			cfg["godray_floor_y"] = -150.0
			cfg["seed_phase"] = 7.4
			cfg["wind_vel"] = Vector2(14.0, 6.0)
			cfg["cloud_lit_col"] = Color(1.0, 0.80, 0.46)
			cfg["cloud_mid_col"] = Color(0.86, 0.40, 0.34)
			cfg["cloud_shd_col"] = Color(0.22, 0.11, 0.26)
			cfg["sun_col"] = Color(1.0, 0.78, 0.38)
			cfg["horizon_col"] = Color(0.94, 0.54, 0.26)
			cfg["bounce_col"] = Color(0.82, 0.30, 0.32)
			cfg["godray_col"] = Color(1.0, 0.76, 0.38)
		"scarif":
			cfg["deck_y_min"] = 340.0
			cfg["deck_y_max"] = 620.0
			cfg["coverage"] = 0.56
			cfg["density_mult"] = 0.024
			cfg["cloud_scale"] = 0.0024
			cfg["billow_strength"] = 0.92
			cfg["detail_erode"] = 0.48
			cfg["aerial_strength"] = 0.46
			cfg["sun_gain"] = 1.18
			cfg["mie_strength"] = 0.96
			cfg["bounce_strength"] = 0.26
			cfg["godray_strength"] = 1.05
			cfg["godray_floor_y"] = -165.0
			cfg["seed_phase"] = 11.2
			cfg["wind_vel"] = Vector2(13.0, 6.0)
			cfg["cloud_lit_col"] = Color(1.0, 0.99, 0.96)
			cfg["cloud_mid_col"] = Color(0.76, 0.88, 0.96)
			cfg["cloud_shd_col"] = Color(0.28, 0.50, 0.70)
			cfg["sun_col"] = Color(1.0, 0.96, 0.86)
			cfg["horizon_col"] = Color(0.64, 0.86, 0.96)
			cfg["bounce_col"] = Color(0.14, 0.66, 0.76)
			cfg["godray_col"] = Color(1.0, 0.96, 0.84)
		"kamino":
			cfg["deck_y_min"] = 240.0
			cfg["deck_y_max"] = 580.0
			cfg["coverage"] = 0.78
			cfg["density_mult"] = 0.025
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.94
			cfg["detail_erode"] = 0.42
			cfg["storm_darkening"] = 0.72
			cfg["aerial_strength"] = 0.56
			cfg["sun_gain"] = 0.42
			cfg["mie_strength"] = 0.42
			cfg["bounce_strength"] = 0.16
			cfg["godray_strength"] = 0.36
			cfg["godray_floor_y"] = -170.0
			cfg["seed_phase"] = 19.6
			cfg["wind_vel"] = Vector2(24.0, 10.0)
			cfg["cloud_lit_col"] = Color(0.38, 0.48, 0.62)
			cfg["cloud_mid_col"] = Color(0.14, 0.21, 0.31)
			cfg["cloud_shd_col"] = Color(0.035, 0.062, 0.105)
			cfg["sun_col"] = Color(0.68, 0.82, 0.96)
			cfg["horizon_col"] = Color(0.18, 0.27, 0.37)
			cfg["bounce_col"] = Color(0.08, 0.18, 0.28)
			cfg["godray_col"] = Color(0.56, 0.76, 0.92)
			cfg["lightning_col"] = Color(0.62, 0.86, 1.0)
		"cato_neimoidia":
			cfg["deck_y_min"] = 430.0
			cfg["deck_y_max"] = 760.0
			cfg["coverage"] = 0.54
			cfg["density_mult"] = 0.024
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.94
			cfg["detail_erode"] = 0.46
			cfg["aerial_strength"] = 0.50
			cfg["sun_gain"] = 1.24
			cfg["mie_strength"] = 0.92
			cfg["bounce_strength"] = 0.26
			cfg["godray_strength"] = 0.96
			cfg["godray_floor_y"] = -220.0
			cfg["seed_phase"] = 66.3
			cfg["wind_vel"] = Vector2(16.0, 7.0)
			cfg["cloud_lit_col"] = Color(1.00, 0.98, 0.94)
			cfg["cloud_mid_col"] = Color(0.76, 0.83, 0.84)
			cfg["cloud_shd_col"] = Color(0.36, 0.46, 0.50)
			cfg["sun_col"] = Color(1.0, 0.95, 0.84)
			cfg["horizon_col"] = Color(0.84, 0.89, 0.88)
			cfg["bounce_col"] = Color(0.28, 0.44, 0.38)
			cfg["godray_col"] = Color(1.00, 0.97, 0.88)
		"narkina_5":
			cfg["deck_y_min"] = 380.0
			cfg["deck_y_max"] = 680.0
			cfg["coverage"] = 0.46
			cfg["density_mult"] = 0.023
			cfg["cloud_scale"] = 0.0023
			cfg["billow_strength"] = 0.90
			cfg["detail_erode"] = 0.48
			cfg["aerial_strength"] = 0.46
			cfg["sun_gain"] = 1.12
			cfg["mie_strength"] = 0.82
			cfg["bounce_strength"] = 0.22
			cfg["godray_strength"] = 0.82
			cfg["godray_floor_y"] = -148.0
			cfg["seed_phase"] = 23.8
			cfg["wind_vel"] = Vector2(13.0, 6.0)
			cfg["cloud_lit_col"] = Color(0.99, 0.99, 1.0)
			cfg["cloud_mid_col"] = Color(0.74, 0.84, 0.95)
			cfg["cloud_shd_col"] = Color(0.30, 0.45, 0.66)
			cfg["sun_col"] = Color(1.0, 0.97, 0.92)
			cfg["horizon_col"] = Color(0.60, 0.78, 0.94)
			cfg["bounce_col"] = Color(0.18, 0.38, 0.60)
			cfg["godray_col"] = Color(0.96, 0.98, 1.0)
		"geonosis":
			cfg["deck_y_min"] = 360.0
			cfg["deck_y_max"] = 640.0
			cfg["coverage"] = 0.50
			cfg["density_mult"] = 0.018
			cfg["cloud_scale"] = 0.0021
			cfg["billow_strength"] = 0.72
			cfg["detail_erode"] = 0.44
			cfg["aerial_strength"] = 0.58
			cfg["sun_gain"] = 1.10
			cfg["mie_strength"] = 0.94
			cfg["bounce_strength"] = 0.30
			cfg["godray_strength"] = 0.86
			cfg["godray_floor_y"] = -120.0
			cfg["seed_phase"] = 31.4
			cfg["wind_vel"] = Vector2(14.0, 6.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.88, 0.64)
			cfg["cloud_mid_col"] = Color(0.80, 0.56, 0.34)
			cfg["cloud_shd_col"] = Color(0.42, 0.26, 0.16)
			cfg["sun_col"] = Color(1.0, 0.88, 0.62)
			cfg["horizon_col"] = Color(0.96, 0.78, 0.50)
			cfg["bounce_col"] = Color(0.72, 0.38, 0.20)
			cfg["godray_col"] = Color(1.0, 0.84, 0.52)
		"hoth":
			cfg["deck_y_min"] = 340.0
			cfg["deck_y_max"] = 620.0
			cfg["coverage"] = 0.54
			cfg["density_mult"] = 0.020
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.78
			cfg["detail_erode"] = 0.44
			cfg["aerial_strength"] = 0.52
			cfg["sun_gain"] = 1.06
			cfg["mie_strength"] = 0.72
			cfg["bounce_strength"] = 0.32
			cfg["godray_strength"] = 0.64
			cfg["godray_floor_y"] = -120.0
			cfg["seed_phase"] = 37.9
			cfg["wind_vel"] = Vector2(15.0, 7.0)
			cfg["cloud_lit_col"] = Color(0.98, 0.99, 1.0)
			cfg["cloud_mid_col"] = Color(0.76, 0.86, 0.96)
			cfg["cloud_shd_col"] = Color(0.38, 0.54, 0.78)
			cfg["sun_col"] = Color(1.0, 0.98, 0.94)
			cfg["horizon_col"] = Color(0.82, 0.90, 0.98)
			cfg["bounce_col"] = Color(0.72, 0.84, 0.96)
			cfg["godray_col"] = Color(0.94, 0.97, 1.0)
		"mandalore":
			cfg["deck_y_min"] = 310.0
			cfg["deck_y_max"] = 600.0
			cfg["coverage"] = 0.68
			cfg["density_mult"] = 0.022
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.88
			cfg["detail_erode"] = 0.42
			cfg["storm_darkening"] = 0.44
			cfg["aerial_strength"] = 0.58
			cfg["sun_gain"] = 0.86
			cfg["mie_strength"] = 0.84
			cfg["bounce_strength"] = 0.48
			cfg["godray_strength"] = 0.68
			cfg["godray_floor_y"] = -140.0
			cfg["seed_phase"] = 43.2
			cfg["wind_vel"] = Vector2(16.0, 7.5)
			cfg["cloud_lit_col"] = Color(0.94, 0.52, 0.24)
			cfg["cloud_mid_col"] = Color(0.36, 0.22, 0.22)
			cfg["cloud_shd_col"] = Color(0.11, 0.10, 0.15)
			cfg["sun_col"] = Color(1.0, 0.64, 0.30)
			cfg["horizon_col"] = Color(0.78, 0.38, 0.16)
			cfg["bounce_col"] = Color(0.96, 0.38, 0.12)
			cfg["godray_col"] = Color(1.0, 0.58, 0.24)
			cfg["lightning_col"] = Color(1.0, 0.62, 0.26)
		"jakku":
			cfg["deck_y_min"] = 420.0
			cfg["deck_y_max"] = 680.0
			cfg["coverage"] = 0.34
			cfg["density_mult"] = 0.018
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.74
			cfg["detail_erode"] = 0.48
			cfg["aerial_strength"] = 0.54
			cfg["sun_gain"] = 1.08
			cfg["mie_strength"] = 0.78
			cfg["bounce_strength"] = 0.24
			cfg["godray_strength"] = 0.62
			cfg["godray_floor_y"] = -145.0
			cfg["seed_phase"] = 51.7
			cfg["wind_vel"] = Vector2(14.0, 6.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.97, 0.90)
			cfg["cloud_mid_col"] = Color(0.84, 0.80, 0.74)
			cfg["cloud_shd_col"] = Color(0.50, 0.52, 0.58)
			cfg["sun_col"] = Color(1.0, 0.92, 0.76)
			cfg["horizon_col"] = Color(0.90, 0.81, 0.64)
			cfg["bounce_col"] = Color(0.78, 0.58, 0.36)
			cfg["godray_col"] = Color(1.0, 0.90, 0.72)
		"tatooine":
			cfg["deck_y_min"] = 440.0
			cfg["deck_y_max"] = 700.0
			cfg["coverage"] = 0.30
			cfg["density_mult"] = 0.017
			cfg["cloud_scale"] = 0.0021
			cfg["billow_strength"] = 0.70
			cfg["detail_erode"] = 0.48
			cfg["aerial_strength"] = 0.52
			cfg["sun_gain"] = 1.12
			cfg["mie_strength"] = 0.82
			cfg["bounce_strength"] = 0.22
			cfg["godray_strength"] = 0.58
			cfg["godray_floor_y"] = -145.0
			cfg["seed_phase"] = 59.3
			cfg["wind_vel"] = Vector2(14.0, 6.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.98, 0.92)
			cfg["cloud_mid_col"] = Color(0.86, 0.84, 0.80)
			cfg["cloud_shd_col"] = Color(0.52, 0.58, 0.70)
			cfg["sun_col"] = Color(1.0, 0.95, 0.82)
			cfg["horizon_col"] = Color(0.92, 0.84, 0.72)
			cfg["bounce_col"] = Color(0.82, 0.60, 0.34)
			cfg["godray_col"] = Color(1.0, 0.92, 0.74)
		"mon_cala", "mon_calamari":
			cfg["deck_y_min"] = 340.0
			cfg["deck_y_max"] = 630.0
			cfg["coverage"] = 0.56
			cfg["density_mult"] = 0.023
			cfg["cloud_scale"] = 0.0023
			cfg["billow_strength"] = 0.90
			cfg["detail_erode"] = 0.46
			cfg["aerial_strength"] = 0.50
			cfg["sun_gain"] = 1.10
			cfg["mie_strength"] = 0.88
			cfg["bounce_strength"] = 0.28
			cfg["godray_strength"] = 0.92
			cfg["godray_floor_y"] = -170.0
			cfg["seed_phase"] = 67.1
			cfg["wind_vel"] = Vector2(13.0, 6.0)
			cfg["cloud_lit_col"] = Color(1.0, 0.97, 0.92)
			cfg["cloud_mid_col"] = Color(0.72, 0.84, 0.94)
			cfg["cloud_shd_col"] = Color(0.32, 0.46, 0.64)
			cfg["sun_col"] = Color(1.0, 0.93, 0.78)
			cfg["horizon_col"] = Color(0.68, 0.86, 0.96)
			cfg["bounce_col"] = Color(0.14, 0.52, 0.72)
			cfg["godray_col"] = Color(1.0, 0.94, 0.82)
		"mustafar":
			cfg["deck_y_min"] = 290.0
			cfg["deck_y_max"] = 580.0
			cfg["coverage"] = 0.66
			cfg["density_mult"] = 0.023
			cfg["cloud_scale"] = 0.0023
			cfg["billow_strength"] = 0.90
			cfg["detail_erode"] = 0.42
			cfg["storm_darkening"] = 0.50
			cfg["aerial_strength"] = 0.60
			cfg["sun_gain"] = 0.88
			cfg["mie_strength"] = 0.86
			cfg["bounce_strength"] = 0.56
			cfg["godray_strength"] = 0.60
			cfg["godray_floor_y"] = -120.0
			cfg["seed_phase"] = 73.5
			cfg["wind_vel"] = Vector2(18.0, 9.0)
			cfg["cloud_lit_col"] = Color(0.98, 0.48, 0.16)
			cfg["cloud_mid_col"] = Color(0.34, 0.13, 0.07)
			cfg["cloud_shd_col"] = Color(0.08, 0.028, 0.024)
			cfg["sun_col"] = Color(1.0, 0.58, 0.22)
			cfg["horizon_col"] = Color(0.76, 0.30, 0.09)
			cfg["bounce_col"] = Color(1.0, 0.34, 0.06)
			cfg["godray_col"] = Color(1.0, 0.50, 0.16)
			cfg["lightning_col"] = Color(1.0, 0.56, 0.18)
		"umbara":
			cfg["deck_y_min"] = 260.0
			cfg["deck_y_max"] = 560.0
			cfg["coverage"] = 0.76
			cfg["density_mult"] = 0.023
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.86
			cfg["detail_erode"] = 0.42
			cfg["storm_darkening"] = 0.72
			cfg["aerial_strength"] = 0.60
			cfg["sun_gain"] = 0.46
			cfg["mie_strength"] = 0.48
			cfg["bounce_strength"] = 0.42
			cfg["godray_strength"] = 0.40
			cfg["godray_floor_y"] = -130.0
			cfg["seed_phase"] = 81.9
			cfg["wind_vel"] = Vector2(11.0, 5.5)
			cfg["cloud_lit_col"] = Color(0.24, 0.38, 0.62)
			cfg["cloud_mid_col"] = Color(0.09, 0.16, 0.32)
			cfg["cloud_shd_col"] = Color(0.022, 0.036, 0.088)
			cfg["sun_col"] = Color(0.56, 0.78, 1.0)
			cfg["horizon_col"] = Color(0.058, 0.095, 0.195)
			cfg["bounce_col"] = Color(0.14, 0.56, 0.88)
			cfg["godray_col"] = Color(0.32, 0.68, 0.98)
			cfg["lightning_col"] = Color(0.38, 0.76, 1.0)
		"starkiller_base":
			cfg["deck_y_min"] = 340.0
			cfg["deck_y_max"] = 640.0
			cfg["coverage"] = 0.60
			cfg["density_mult"] = 0.021
			cfg["cloud_scale"] = 0.0023
			cfg["billow_strength"] = 0.84
			cfg["detail_erode"] = 0.44
			cfg["storm_darkening"] = 0.22
			cfg["aerial_strength"] = 0.54
			cfg["sun_gain"] = 0.98
			cfg["mie_strength"] = 0.72
			cfg["bounce_strength"] = 0.26
			cfg["godray_strength"] = 0.58
			cfg["godray_floor_y"] = -110.0
			cfg["seed_phase"] = 89.4
			cfg["wind_vel"] = Vector2(15.0, 7.0)
			cfg["cloud_lit_col"] = Color(0.86, 0.92, 0.98)
			cfg["cloud_mid_col"] = Color(0.46, 0.58, 0.74)
			cfg["cloud_shd_col"] = Color(0.13, 0.21, 0.35)
			cfg["sun_col"] = Color(0.96, 0.97, 1.0)
			cfg["horizon_col"] = Color(0.60, 0.74, 0.90)
			cfg["bounce_col"] = Color(0.38, 0.52, 0.72)
			cfg["godray_col"] = Color(0.88, 0.94, 1.0)
		"exegol":
			cfg["deck_y_min"] = 250.0
			cfg["deck_y_max"] = 590.0
			cfg["coverage"] = 0.80
			cfg["density_mult"] = 0.024
			cfg["cloud_scale"] = 0.0022
			cfg["billow_strength"] = 0.92
			cfg["detail_erode"] = 0.40
			cfg["storm_darkening"] = 0.74
			cfg["aerial_strength"] = 0.58
			cfg["sun_gain"] = 0.32
			cfg["mie_strength"] = 0.38
			cfg["bounce_strength"] = 0.18
			cfg["godray_strength"] = 0.26
			cfg["godray_floor_y"] = -140.0
			cfg["seed_phase"] = 97.2
			cfg["wind_vel"] = Vector2(22.0, 11.0)
			cfg["cloud_lit_col"] = Color(0.30, 0.40, 0.54)
			cfg["cloud_mid_col"] = Color(0.13, 0.19, 0.29)
			cfg["cloud_shd_col"] = Color(0.04, 0.065, 0.11)
			cfg["sun_col"] = Color(0.76, 0.86, 1.0)
			cfg["horizon_col"] = Color(0.18, 0.27, 0.40)
			cfg["bounce_col"] = Color(0.14, 0.24, 0.42)
			cfg["godray_col"] = Color(0.56, 0.74, 0.98)
			cfg["lightning_col"] = Color(0.60, 0.82, 1.0)
		"sullust":
			cfg["deck_y_min"] = 300.0
			cfg["deck_y_max"] = 590.0
			cfg["coverage"] = 0.68
			cfg["density_mult"] = 0.022
			cfg["storm_darkening"] = 0.46
			cfg["bounce_strength"] = 0.48
			cfg["godray_strength"] = 0.56
			cfg["seed_phase"] = 103.5
			cfg["wind_vel"] = Vector2(18.0, 8.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.54, 0.20)
			cfg["cloud_mid_col"] = Color(0.42, 0.17, 0.10)
			cfg["cloud_shd_col"] = Color(0.11, 0.055, 0.055)
			cfg["sun_col"] = Color(1.0, 0.52, 0.18)
			cfg["horizon_col"] = Color(0.80, 0.32, 0.10)
			cfg["bounce_col"] = Color(0.96, 0.32, 0.08)
			cfg["godray_col"] = Color(1.0, 0.54, 0.20)
		"kessel":
			cfg["deck_y_min"] = 340.0
			cfg["deck_y_max"] = 620.0
			cfg["coverage"] = 0.56
			cfg["density_mult"] = 0.020
			cfg["godray_strength"] = 0.78
			cfg["seed_phase"] = 111.1
			cfg["wind_vel"] = Vector2(14.0, 6.5)
			cfg["cloud_lit_col"] = Color(1.0, 0.82, 0.48)
			cfg["cloud_mid_col"] = Color(0.68, 0.46, 0.26)
			cfg["cloud_shd_col"] = Color(0.28, 0.17, 0.11)
			cfg["sun_col"] = Color(1.0, 0.84, 0.50)
			cfg["horizon_col"] = Color(0.88, 0.64, 0.32)
			cfg["bounce_col"] = Color(0.76, 0.48, 0.22)
			cfg["godray_col"] = Color(1.0, 0.80, 0.46)
		"corellia", "chandrila", "thyferra":
			cfg["deck_y_min"] = 360.0
			cfg["deck_y_max"] = 650.0
			cfg["coverage"] = 0.50
			cfg["density_mult"] = 0.022
			cfg["godray_strength"] = 0.80
			cfg["seed_phase"] = 121.4
			cfg["wind_vel"] = Vector2(13.0, 6.0)
			cfg["cloud_lit_col"] = Color(1.0, 0.99, 0.96)
			cfg["cloud_mid_col"] = Color(0.76, 0.86, 0.94)
			cfg["cloud_shd_col"] = Color(0.36, 0.54, 0.74)
			cfg["sun_col"] = Color(1.0, 0.95, 0.84)
			cfg["horizon_col"] = Color(0.74, 0.88, 0.96)
			cfg["bounce_col"] = Color(0.26, 0.52, 0.64)
			cfg["godray_col"] = Color(1.0, 0.95, 0.84)

	# Harmonize gently with optional CinemaFX theater profile colors if provided
	if not prof.is_empty():
		if prof.has("cloud_lit_col") and prof["cloud_lit_col"] is Color:
			var pl: Color = prof["cloud_lit_col"] as Color
			cfg["cloud_lit_col"] = (cfg["cloud_lit_col"] as Color).lerp(pl, 0.35)
		if prof.has("cloud_shd_col") and prof["cloud_shd_col"] is Color:
			var ps: Color = prof["cloud_shd_col"] as Color
			cfg["cloud_shd_col"] = (cfg["cloud_shd_col"] as Color).lerp(ps, 0.35)
		if prof.has("horizon_col") and prof["horizon_col"] is Color:
			var ph: Color = prof["horizon_col"] as Color
			cfg["horizon_col"] = (cfg["horizon_col"] as Color).lerp(ph, 0.40)
		if prof.has("sun_col") and prof["sun_col"] is Color:
			var psu: Color = prof["sun_col"] as Color
			cfg["sun_col"] = (cfg["sun_col"] as Color).lerp(psu, 0.35)
	return cfg


# CPU mirror of the primary 3D cumulus envelope for cockpit mist & wingtip humidity
func _sample_slab_cpu(
	p: Vector3,
	y_min: float,
	y_max: float,
	wind_off: Vector2,
	cov: float,
	sea_mode: float,
	is_wispy: bool
) -> float:
	var thick: float = maxf(y_max - y_min, 1.0)
	var h_norm: float = (p.y - y_min) / thick
	if h_norm <= 0.004 or h_norm >= 0.996:
		return 0.0

	var adv_x: float = p.x + wind_off.x + _seed_phase * 137.0
	var adv_z: float = p.z + wind_off.y - _seed_phase * 89.0
	var cpx: float = (adv_x * 0.829 + adv_z * 0.559) * 0.00046
	var cpz: float = (-adv_x * 0.559 + adv_z * 0.829) * 0.00046
	var w1: float = _cpu_n2(cpx * 2.05 + 1.18, cpz * 1.55 - 0.74)
	var w2: float = _cpu_n2((cpx * 0.60 - cpz * 0.80) * 4.15 - 2.40, (cpx * 0.80 + cpz * 0.60) * 3.25 + 3.85)
	var wx: float = clampf((w1 * 0.64 + w2 * 0.36 - 0.21) / 0.58, 0.0, 1.0)
	var wy: float = clampf((_cpu_n2(cpx * 1.75 + 5.2, cpz * 2.05 - 3.1) * 0.62 + w2 * 0.38 - 0.21) / 0.58, 0.0, 1.0)
	var wz: float = clampf((_cpu_n2(cpx * 3.6 - 4.1, cpz * 3.2 + 2.3) - 0.20) / 0.60, 0.0, 1.0)

	var shear_x: float = 0.829 * h_norm * thick * 0.26
	var shear_z: float = 0.559 * h_norm * thick * 0.26
	var sc: float = _cloud_scale * (0.78 if is_wispy else 1.0)
	var qx: float = (p.x + wind_off.x + shear_x) * sc + _seed_phase * 3.7
	var qy: float = p.y * 1.10 * sc
	var qz: float = (p.z + wind_off.y + shear_z) * sc - _seed_phase * 2.9
	var n1: float = clampf((_cpu_n3(qx, qy, qz) - 0.18) / 0.64, 0.0, 1.0)
	var crease_1: float = 1.0 - absf(n1 * 2.0 - 1.0)
	var billow_body: float = clampf((n1 - crease_1 * _billow_strength * 0.24) / maxf(0.01, 0.96 - crease_1 * _billow_strength * 0.24), 0.0, 1.0)

	var d: float = 0.0
	if is_wispy:
		var w_env: float = _smoothstep(0.0, 0.22, h_norm) * (1.0 - _smoothstep(0.46, 0.98, h_norm))
		var thresh_w: float = clampf(0.82 - cov * 0.66, 0.16, 0.72)
		d = _smoothstep(thresh_w, thresh_w + 0.28, n1 * 0.56 + wx * 0.54) * w_env
	else:
		var base_lo: float = 0.02 + wz * 0.09
		var top_cap: float = lerpf(0.42, 0.98, clampf(wx * 0.52 + wy * 0.58, 0.0, 1.0))
		var h_eff: float = clampf((h_norm - base_lo) / maxf(0.25, top_cap - base_lo), 0.0, 1.0)
		var base_grad: float = _smoothstep(0.0, 0.14, h_eff)
		var top_grad: float = 1.0 - _smoothstep(0.68, 1.0, h_eff)
		var height_taper: float = pow(h_eff, 1.35) * 0.36
		var cov_field: float = wx * (0.76 + 0.34 * wy)
		var thresh: float = clampf(0.86 - cov * 0.66, 0.14, 0.72) + height_taper
		d = _smoothstep(thresh, thresh + 0.24, cov_field * 0.60 + billow_body * 0.56) * base_grad * top_grad

		if sea_mode > 0.5:
			var sea_crest: float = 0.36 + (n1 - 0.5) * 0.30 + (wx - 0.5) * 0.26
			var sea_floor: float = _smoothstep(0.0, 0.07, h_norm) * (1.0 - _smoothstep(sea_crest - 0.16, sea_crest + 0.20, h_norm))
			var sea_d: float = sea_floor * (0.58 + 0.56 * billow_body)
			var t_mask: float = _smoothstep(0.26, 0.72, wx * 0.66 + wy * 0.48)
			var t_h: float = clampf((h_norm - 0.10) / 0.88, 0.0, 1.0)
			var t_v: float = _smoothstep(0.0, 0.20, t_h) * (1.0 - _smoothstep(0.64, 1.0, t_h))
			var t_taper: float = pow(t_h, 1.30) * 0.28
			var t_d: float = _smoothstep(0.34 + t_taper, 0.66 + t_taper, billow_body * 0.66 + t_mask * 0.50) * t_v * t_mask * 1.15
			d = maxf(maxf(d * 0.80, sea_d), t_d)

	var feather: float = _smoothstep(0.0, 0.05, h_norm) * (1.0 - _smoothstep(0.93, 1.0, h_norm))
	return clampf(d * feather, 0.0, 1.0)


static func _smoothstep(e0: float, e1: float, x: float) -> float:
	var t: float = clampf((x - e0) / maxf(0.0001, e1 - e0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)


static func _fract(v: float) -> float:
	return v - floorf(v)


static func _cpu_h21(px: float, py: float) -> float:
	var x: float = _fract(px * 127.1)
	var y: float = _fract(py * 311.7)
	var d: float = x * (x + 34.23) + y * (y + 34.23)
	x += d
	y += d
	return _fract(x * y)


static func _cpu_n2(px: float, py: float) -> float:
	var ix: float = floorf(px)
	var iy: float = floorf(py)
	var fx: float = px - ix
	var fy: float = py - iy
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uy: float = fy * fy * (3.0 - 2.0 * fy)
	var a: float = _cpu_h21(ix, iy)
	var b: float = _cpu_h21(ix + 1.0, iy)
	var c: float = _cpu_h21(ix, iy + 1.0)
	var d: float = _cpu_h21(ix + 1.0, iy + 1.0)
	return lerpf(lerpf(a, b, ux), lerpf(c, d, ux), uy)


static func _cpu_h31(px: float, py: float, pz: float) -> float:
	var x: float = _fract(px * 0.1031)
	var y: float = _fract(py * 0.1031)
	var z: float = _fract(pz * 0.1031)
	var d: float = x * (y + 33.33) + y * (z + 33.33) + z * (x + 33.33)
	x += d
	y += d
	z += d
	return _fract((x + y) * z)


static func _cpu_n3(px: float, py: float, pz: float) -> float:
	var ix: float = floorf(px)
	var iy: float = floorf(py)
	var iz: float = floorf(pz)
	var fx: float = px - ix
	var fy: float = py - iy
	var fz: float = pz - iz
	var ux: float = fx * fx * (3.0 - 2.0 * fx)
	var uy: float = fy * fy * (3.0 - 2.0 * fy)
	var uz: float = fz * fz * (3.0 - 2.0 * fz)
	var n000: float = _cpu_h31(ix, iy, iz)
	var n100: float = _cpu_h31(ix + 1.0, iy, iz)
	var n010: float = _cpu_h31(ix, iy + 1.0, iz)
	var n110: float = _cpu_h31(ix + 1.0, iy + 1.0, iz)
	var n001: float = _cpu_h31(ix, iy, iz + 1.0)
	var n101: float = _cpu_h31(ix + 1.0, iy, iz + 1.0)
	var n011: float = _cpu_h31(ix, iy + 1.0, iz + 1.0)
	var n111: float = _cpu_h31(ix + 1.0, iy + 1.0, iz + 1.0)
	var nx00: float = lerpf(n000, n100, ux)
	var nx10: float = lerpf(n010, n110, ux)
	var nx01: float = lerpf(n001, n101, ux)
	var nx11: float = lerpf(n011, n111, ux)
	return lerpf(lerpf(nx00, nx10, uy), lerpf(nx01, nx11, uy), uz)
