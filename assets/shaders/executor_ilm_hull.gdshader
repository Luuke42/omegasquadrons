shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

// 0=armor, 1=cityscape, 2=trench, 3=trim
uniform int exec_role = 0;
uniform float pos_scale = 1.0;
uniform float damage_frac = 0.0;
uniform float mobile_mode = 0.0;

varying vec3 v_exec_obj_pos;
varying vec3 v_exec_obj_norm;

float exec_hash21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

vec3 exec_plate_sample(vec2 uv, vec2 cell_scale, float jitter_amp) {
	vec2 q = uv / cell_scale;
	vec2 cid = floor(q);
	vec2 f = fract(q);
	float h0 = exec_hash21(cid);
	float split_u = step(0.45, h0);
	vec2 sub_cid = cid + vec2(split_u * step(0.5 + (h0 - 0.5) * 0.25, f.x), (1.0 - split_u) * step(0.5, f.y)) * 0.37;
	float tone = exec_hash21(sub_cid);
	vec2 edge = min(f, 1.0 - f);
	float seam = 1.0 - smoothstep(0.015, 0.055, min(edge.x, edge.y));
	float ridge = 1.0 - smoothstep(0.0, 0.14, min(edge.x, edge.y));
	return vec3(0.5 + (tone - 0.5) * jitter_amp, clamp(1.0 - seam, 0.0, 1.0), ridge);
}

vec3 exec_tri_sample(vec3 p, vec3 n, vec2 cell_scale, float jitter_amp) {
	vec3 w = pow(abs(n), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 sx = exec_plate_sample(p.zy, cell_scale, jitter_amp);
	vec3 sy = exec_plate_sample(p.xz, cell_scale, jitter_amp);
	vec3 sz = exec_plate_sample(p.xy, cell_scale, jitter_amp);
	return sx * w.x + sy * w.y + sz * w.z;
}

void vertex() {
	v_exec_obj_pos = VERTEX * pos_scale;
	v_exec_obj_norm = NORMAL;
}

void fragment() {
	vec3 base_col = vec3(0.667, 0.706, 0.761);
	float base_m = 0.30;
	float base_r = 0.48;
	if (exec_role == 1) {
		base_col = vec3(0.447, 0.494, 0.557);
		base_m = 0.32;
		base_r = 0.54;
	} else if (exec_role == 2) {
		base_col = vec3(0.243, 0.278, 0.337);
		base_m = 0.40;
		base_r = 0.58;
	} else if (exec_role == 3) {
		base_col = vec3(0.353, 0.396, 0.455);
		base_m = 0.42;
		base_r = 0.48;
	}

	vec3 exec_p = v_exec_obj_pos;
	vec3 exec_n = normalize(v_exec_obj_norm + vec3(0.00001));
	float exec_fw = mobile_mode > 0.5 ? max(0.08, length(VERTEX) * 0.0018) : length(fwidth(exec_p));

	vec3 exec_macro = exec_tri_sample(exec_p, exec_n, vec2(12.5, 31.0), 0.24);
	float exec_med_aa = 1.0 - smoothstep(0.55, 2.8, exec_fw);
	vec3 exec_med = exec_med_aa > 0.01 ? exec_tri_sample(exec_p + vec3(4.1, 1.7, 7.3), exec_n, vec2(3.6, 8.8), 0.28) : vec3(0.5, 1.0, 0.0);

	float exec_fine_aa = 0.0;
	vec3 exec_fine = vec3(0.5, 1.0, 0.0);
	float exec_micro_aa = 0.0;
	vec3 exec_micro = vec3(0.5, 1.0, 0.0);
	if (mobile_mode < 0.5) {
		exec_fine_aa = 1.0 - smoothstep(0.16, 0.85, exec_fw);
		if (exec_fine_aa > 0.01) {
			exec_fine = exec_tri_sample(exec_p * vec3(1.0, 1.35, 1.0) + vec3(9.2, 2.3, 5.1), exec_n, vec2(1.15, 2.4), 0.22);
		}
		exec_micro_aa = 1.0 - smoothstep(0.05, 0.30, exec_fw);
		if (exec_micro_aa > 0.01) {
			exec_micro = exec_tri_sample(exec_p + vec3(1.9, 5.7, 3.3), exec_n, vec2(0.32, 0.72), 0.24);
		}
	}

	float macro_tone = 0.88 + exec_macro.x * 0.24;
	float med_tone = mix(1.0, 0.86 + exec_med.x * 0.28, exec_med_aa * 0.88);
	float fine_tone = mix(1.0, 0.90 + exec_fine.x * 0.20, exec_fine_aa * 0.65);
	float micro_tone = mix(1.0, 0.90 + exec_micro.x * 0.20, exec_micro_aa * 0.75);
	float seam_dark = mix(0.80, 1.0, exec_macro.y)
		* mix(1.0, mix(0.84, 1.0, exec_med.y), exec_med_aa)
		* mix(1.0, mix(0.90, 1.0, exec_fine.y), exec_fine_aa)
		* mix(1.0, mix(0.88, 1.0, exec_micro.y), exec_micro_aa);
	vec3 col = base_col * (macro_tone * med_tone * fine_tone * micro_tone * seam_dark);

	float wall_mask = 1.0 - smoothstep(0.45, 0.72, abs(exec_n.y));
	if (exec_role == 0 || exec_role == 3) {
		float streak_h = exec_hash21(vec2(floor(exec_p.x * 0.42), floor(exec_p.z * 0.05)));
		float strip_k = mix(0.96, 1.04, streak_h);
		float ridge_accent = exec_role == 0 ? (0.94 + 0.06 * smoothstep(0.0, 5.5, abs(exec_p.x))) * (0.94 + 0.06 * smoothstep(2.0, 9.0, exec_p.y)) : 0.96;
		col *= strip_k * ridge_accent;
	} else if (exec_role == 1) {
		float deck_bands = mix(1.0, 0.80 + 0.30 * step(0.44, fract(exec_p.y * 1.65)), wall_mask * (1.0 - smoothstep(0.6, 3.2, exec_fw)));
		float city_basin_ao = mix(0.76, 1.0, smoothstep(-3.0, 12.0, exec_p.y));
		col *= deck_bands * city_basin_ao;
	} else {
		float rib = mix(1.0, 0.76 + 0.26 * step(0.54, fract((exec_p.z + exec_p.x) * 0.48)), wall_mask * exec_med_aa);
		col *= rib;
	}

	float panel_var = clamp((exec_macro.x - 0.5) * 0.85 + (exec_med.x - 0.5) * 0.65 * exec_med_aa, -0.35, 0.35);
	float m_out = clamp(base_m + panel_var * 0.18, 0.24, 0.56);
	float r_out = clamp(base_r - panel_var * 0.18 + (1.0 - exec_macro.y) * 0.16, 0.32, 0.78);

	// Cityscape vertical lit control windows & trench equatorial hangar slits
	vec3 win_em = vec3(0.0);
	if (exec_role == 1) {
		float win_aa = 1.0 - smoothstep(0.85, 3.6, exec_fw);
		if (wall_mask > 0.05 && win_aa > 0.01) {
			float u_coord = abs(exec_n.x) > abs(exec_n.z) ? exec_p.z : exec_p.x;
			vec2 w_cell = floor(vec2(u_coord * 1.45, exec_p.y * 2.25));
			vec2 w_frac = fract(vec2(u_coord * 1.45, exec_p.y * 2.25));
			float w_seed = exec_hash21(w_cell + vec2(floor(exec_p.x * 0.18), floor(exec_p.z * 0.11)));
			float w_box = step(0.22, w_frac.x) * step(w_frac.x, 0.78) * step(0.30, w_frac.y) * step(w_frac.y, 0.70);
			float w_on = step(0.85, w_seed) * w_box * wall_mask * win_aa;
			vec3 win_col = mix(vec3(0.76, 0.90, 1.0), vec3(1.0, 0.84, 0.60), step(0.93, w_seed));
			win_em = win_col * (w_on * 0.88);
		}
	} else if (exec_role == 2) {
		float tr_aa = 1.0 - smoothstep(0.95, 4.0, exec_fw);
		if (wall_mask > 0.1 && tr_aa > 0.01 && exec_p.y > -6.4 && exec_p.y < -0.9) {
			vec2 t_cell = floor(vec2(exec_p.z * 0.56, exec_p.y * 1.25));
			vec2 t_frac = fract(vec2(exec_p.z * 0.56, exec_p.y * 1.25));
			float t_seed = exec_hash21(t_cell);
			float slit = step(0.18, t_frac.x) * step(t_frac.x, 0.82) * step(0.36, t_frac.y) * step(t_frac.y, 0.64);
			float slit_on = step(0.90, t_seed) * slit * wall_mask * tr_aa;
			vec3 t_col = mix(vec3(0.68, 0.90, 1.0), vec3(1.0, 0.82, 0.56), step(0.96, t_seed));
			win_em = t_col * (slit_on * 0.82);
		}
	}

	// Progressive hull scorch & slag veins
	vec3 slag_em = vec3(0.0);
	if (damage_frac > 0.02) {
		float dmg_n = clamp(exec_macro.x * 0.55 + exec_med.x * 0.45, 0.0, 1.0);
		float sc_lo = clamp(0.74 - damage_frac * 0.46, 0.18, 0.76);
		float sc_hi = clamp(0.91 - damage_frac * 0.34, sc_lo + 0.06, 0.96);
		float scorch = smoothstep(sc_lo, sc_hi, dmg_n) * smoothstep(0.05, 0.35, damage_frac);
		col = mix(col, col * vec3(0.14, 0.12, 0.11), scorch * 0.84);
		r_out = mix(r_out, 0.92, scorch);
		m_out = mix(m_out, 0.08, scorch);
		float em_lo = clamp(0.86 - damage_frac * 0.18, 0.58, 0.86);
		float em_hi = clamp(0.97 - damage_frac * 0.10, em_lo + 0.05, 0.99);
		float ember = smoothstep(em_lo, em_hi, dmg_n) * smoothstep(0.40, 0.95, damage_frac);
		slag_em = vec3(1.85, 0.52, 0.08) * ember;
	}

	// View-space bevel normals (guarded for Mobile Vulkan)
	if (mobile_mode < 0.5) {
		float bevel_h = exec_macro.z * 0.48 + exec_med.z * 0.28 * exec_med_aa + exec_fine.z * 0.16 * exec_fine_aa + exec_micro.z * 0.10 * exec_micro_aa;
		vec3 dp_dx = dFdx(VERTEX);
		vec3 dp_dy = dFdy(VERTEX);
		float dh_dx = clamp(dFdx(bevel_h), -0.09, 0.09);
		float dh_dy = clamp(dFdy(bevel_h), -0.09, 0.09);
		vec3 r1 = cross(dp_dy, NORMAL);
		vec3 r2 = cross(NORMAL, dp_dx);
		float det = dot(dp_dx, r1);
		if (abs(det) > 0.0000001) {
			vec3 grad = sign(det) * (dh_dx * r1 + dh_dy * r2);
			NORMAL = normalize(abs(det) * NORMAL - grad * (0.24 + 0.12 * exec_med_aa + 0.08 * exec_fine_aa));
		}
	}

	float ndv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);
	float ex_smooth = clamp(1.0 - r_out, 0.0, 1.0);
	float ex_rim = pow(1.0 - ndv, 4.4) * (0.28 + 0.72 * ex_smooth);
	vec3 rim_em = col * (ex_rim * 0.065) + vec3(0.68, 0.82, 0.98) * (ex_rim * 0.04);

	ALBEDO = col;
	METALLIC = m_out;
	ROUGHNESS = r_out;
	SPECULAR = 0.55;
	EMISSION = win_em + slag_em + rim_em;
}
