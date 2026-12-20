shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec4 tint_col : source_color = vec4(0.49, 0.72, 0.92, 1.0);
uniform int cockpit_style = 0; // 0=bubble_hoop, 1=trapezoid, 2=tie_octagonal
uniform vec3 ck_sun_dir = vec3(0.42, 0.72, -0.52);
uniform vec3 ck_sun_col : source_color = vec3(1.0, 0.95, 0.86);
uniform vec3 ck_sky_col : source_color = vec3(0.49, 0.72, 0.92);
uniform vec3 ck_dash_col : source_color = vec3(0.32, 0.88, 1.0);
uniform vec3 ck_muzzle_col : source_color = vec3(1.0, 0.24, 0.18);
uniform float ck_muzzle_int = 0.0;

varying vec3 v_ck_pos;
varying vec3 v_ck_norm;
varying vec3 v_ck_view;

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

	float fres = pow(1.0 - ndv, 2.55);
	vec2 eye_xy = v_ck_pos.xy - vec2(0.0, 0.015);
	float fwd_proj = length(eye_xy / max(0.32, abs(v_ck_pos.z + 0.08) + 0.30));
	float reticle_clear = mix(0.28, 1.0, smoothstep(0.10, 0.44, fwd_proj));

	float sky_grad = smoothstep(-0.35, 0.58, r_v.y);
	float curve_sweep = 0.72 + 0.28 * sin(v_ck_pos.x * 6.4 - v_ck_pos.z * 2.8 + r_v.x * 2.2);
	vec3 sky_refl = mix(ck_sky_col * 0.22 + vec3(0.04, 0.06, 0.09), ck_sky_col * 1.18, sky_grad) * curve_sweep;

	float sun_align = max(dot(r_v, l_v), 0.0);
	float tight_glint = pow(sun_align, 46.0) * 0.92;
	float style_boost = cockpit_style == 0 ? 1.30 : 1.0;
	float curve_streak = pow(sun_align, 8.0) * 0.34 * style_boost;
	vec3 sun_refl = ck_sun_col * (tight_glint + curve_streak) * (0.32 + 0.68 * fres) * sun_above * (0.35 + 0.65 * strut_clear);

	// Fixed Mobile Vulkan non-reversed smoothstep for dashboard reflection band
	float dash_band = (1.0 - smoothstep(-0.18, 0.30, v_ck_pos.y)) * smoothstep(-0.20, 0.46, v_ck_pos.z);
	float gauge_bars = 0.52 + 0.48 * sin(v_ck_pos.x * 28.0) * cos(v_ck_pos.y * 22.0 + v_ck_pos.z * 11.0);
	vec3 dash_ghost = ck_dash_col * (0.14 * dash_band * (0.32 + 0.68 * fres) * gauge_bars);

	float fwd_mask = smoothstep(-0.25, 0.75, v_ck_pos.z);
	vec3 muzzle_refl = ck_muzzle_col * (ck_muzzle_int * (0.14 + 0.50 * fres) * fwd_mask);

	float edge_bevel = cockpit_style == 2 ? smoothstep(0.28, 0.47, length(v_ck_pos.xy)) * 0.26 : 0.0;

	vec3 col = tint_col.rgb * (0.14 + 0.38 * fres + edge_bevel) + sky_refl * (0.16 + 0.58 * fres) + sun_refl + dash_ghost + muzzle_refl;
	float alpha = clamp((0.032 + fres * 0.19 + (tight_glint * 0.34 + curve_streak * 0.24) * sun_above + edge_bevel * 0.42 + ck_muzzle_int * 0.12 * fwd_mask) * reticle_clear, 0.018, 0.38);
	ALBEDO = col;
	ALPHA = alpha;
}
