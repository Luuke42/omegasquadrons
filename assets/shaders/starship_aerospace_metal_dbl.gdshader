shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rough_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D metal_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D ao_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D emission_tex : source_color, hint_default_black, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brushed_metal_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform vec3 emission_tint : source_color = vec3(1.0);
uniform float emission_energy = 0.0;
uniform float suppress_blue_emission = 0.0;

uniform float has_albedo_tex = 1.0;
uniform float has_normal_tex = 0.0;
uniform float has_rough_tex = 0.0;
uniform float has_metal_tex = 0.0;
uniform float has_ao_tex = 0.0;
uniform float has_emission_tex = 0.0;
uniform vec4 rough_channel_mask = vec4(0.0, 1.0, 0.0, 0.0);
uniform vec4 metal_channel_mask = vec4(0.0, 0.0, 1.0, 0.0);
uniform vec4 ao_channel_mask = vec4(1.0, 0.0, 0.0, 0.0);
uniform float ao_strength = 1.0;

uniform float base_metallic = 0.35;
uniform float base_roughness = 0.62;
uniform float normal_scale = 1.15;

uniform float grain_scale = 0.35;
uniform float metal_strength = 1.0;
uniform float rough_profile = 1.0;
uniform float is_chrome_craft = 0.0;
uniform float is_jedi_pbr = 0.0;
uniform float damage_frac = 0.0;
uniform float mobile_mode = 0.0;

// Optional cockpit interior strut shadow & console bounce uniforms (active when cockpit_style >= 0)
uniform int cockpit_style = -1;
uniform vec3 ck_sun_dir = vec3(0.45, 0.72, 0.52);
uniform vec3 ck_sun_col : source_color = vec3(1.0, 0.95, 0.86);
uniform vec3 ck_sky_col : source_color = vec3(0.49, 0.72, 0.92);
uniform vec3 ck_dash_col : source_color = vec3(0.32, 0.88, 1.0);
uniform vec3 ck_muzzle_col : source_color = vec3(0.28, 1.0, 0.44);
uniform float ck_muzzle_int = 0.0;

// Optional cockpit exterior-shell cutout in pilot-eye metric space (active when ck_cut_active > 0.5)
uniform float ck_cut_active = 0.0;
uniform vec3 ck_basis_x = vec3(1.0, 0.0, 0.0);
uniform vec3 ck_basis_y = vec3(0.0, 1.0, 0.0);
uniform vec3 ck_basis_z = vec3(0.0, 0.0, 1.0);
uniform vec3 ck_origin = vec3(0.0);
uniform vec3 ck_cut_min = vec3(-0.70, -0.75, -0.90);
uniform vec3 ck_cut_max = vec3(0.70, 0.70, 1.40);

varying vec3 v_obj_pos;
varying vec3 v_obj_norm;
varying vec3 v_world_norm;
varying vec3 v_local_view;
varying vec3 v_ck_eye_pos;

vec3 sample_brushed_tri(vec3 p_in, vec3 n) {
	vec3 p = vec3(p_in.x * 1.15, p_in.y * 1.15, p_in.z * 0.36);
	vec3 w = pow(abs(normalize(n + vec3(0.00001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 tx = texture(brushed_metal_tex, p.zy).rgb;
	vec3 ty = texture(brushed_metal_tex, p.xz).rgb;
	vec3 tz = texture(brushed_metal_tex, p.xy).rgb;
	return tx * w.x + ty * w.y + tz * w.z;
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

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_norm = NORMAL;
	vec3 wn = mat3(MODEL_MATRIX) * NORMAL;
	v_world_norm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
	if (cockpit_style >= 0) {
		vec3 w_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
		vec3 w_cam = (INV_VIEW_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
		vec3 loc_vd = transpose(mat3(MODEL_MATRIX)) * (w_cam - w_pos);
		v_local_view = length(loc_vd) > 0.0001 ? normalize(loc_vd) : vec3(0.0, 0.0, -1.0);
	} else {
		v_local_view = vec3(0.0, 0.0, -1.0);
	}
	if (ck_cut_active > 0.5) {
		v_ck_eye_pos = ck_basis_x * VERTEX.x + ck_basis_y * VERTEX.y + ck_basis_z * VERTEX.z + ck_origin;
	} else {
		v_ck_eye_pos = vec3(999.0);
	}
}

void fragment() {
	if (ck_cut_active > 0.5) {
		if (all(greaterThan(v_ck_eye_pos, ck_cut_min)) && all(lessThan(v_ck_eye_pos, ck_cut_max))) {
			discard;
		}
	}
	vec4 tex_a = has_albedo_tex > 0.5 ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 col = tex_a.rgb * albedo_tint.rgb;

	float r_in = base_roughness;
	if (has_rough_tex > 0.5) {
		r_in = clamp(r_in * dot(texture(rough_tex, UV), rough_channel_mask), 0.04, 1.0);
	}
	float m_in = base_metallic;
	if (has_metal_tex > 0.5) {
		m_in = clamp(m_in * dot(texture(metal_tex, UV), metal_channel_mask), 0.0, 1.0);
	}
	float ao_val = 1.0;
	if (has_ao_tex > 0.5) {
		ao_val = mix(1.0, dot(texture(ao_tex, UV), ao_channel_mask), ao_strength);
	}

	float view_dist = length(VERTEX);
	float brush_fade = metal_strength * (1.0 - smoothstep(45.0, 160.0, view_dist));
	vec3 brush = vec3(0.5);
	if (brush_fade > 0.005 || damage_frac > 0.02) {
		if (mobile_mode > 0.5) {
			brush = texture(brushed_metal_tex, v_obj_pos.xz * grain_scale * vec2(1.15, 0.36)).rgb;
		} else {
			brush = sample_brushed_tri(v_obj_pos * grain_scale, v_obj_norm);
		}
	}

	float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
	float max_c = max(col.r, max(col.g, col.b));
	float min_c = min(col.r, min(col.g, col.b));
	float sat = (max_c - min_c) / max(max_c, 0.0001);
	float chrome_mask = 0.0;
	float soot_mask = 0.0;
	float dark_anodized = 0.0;

	float m_out = m_in;
	float r_out = r_in;

	if (metal_strength > 0.01 && is_jedi_pbr > 0.5) {
		float clean_fade = 1.0 - smoothstep(0.68, 0.85, r_in);
		float j_delta = ((brush.r - 0.5) * 0.036 + (brush.g - 0.5) * 0.028) * brush_fade * clean_fade;
		r_out = clamp(r_in + j_delta, 0.09, 0.90);
		col *= 1.0 + (brush.r - 0.5) * 0.048 * brush_fade;
		CLEARCOAT = mix(0.22, 0.0, smoothstep(0.60, 0.82, r_out));
		CLEARCOAT_ROUGHNESS = 0.14;
	} else if (metal_strength > 0.01) {
		soot_mask = smoothstep(0.74, 0.86, r_in) * (1.0 - smoothstep(0.05, 0.24, lum));
		float bare_alloy = clamp(
			smoothstep(0.50, 0.80, m_in) +
			(1.0 - smoothstep(0.04, 0.14, sat)) * smoothstep(0.20, 0.48, lum) * (1.0 - smoothstep(0.58, 0.76, lum)) * 0.18,
			0.0,
			1.0
		) * (1.0 - soot_mask);

		// Royal Naboo mirror chrome + Royal Naboo Yellow lacquer split (N-1 / Naboo Cruiser)
		chrome_mask = is_chrome_craft * (1.0 - smoothstep(0.08, 0.19, sat)) * smoothstep(0.025, 0.085, lum);
		float naboo_yellow = is_chrome_craft * smoothstep(0.18, 0.36, sat) * smoothstep(0.020, 0.065, lum) * step(col.b * 1.25, col.r);
		if (naboo_yellow > 0.01) {
			vec3 lifted_gold = clamp(col * vec3(5.6, 4.7, 1.7), vec3(0.0), vec3(0.96, 0.68, 0.07));
			col = mix(col, lifted_gold, naboo_yellow * 0.90);
		}

		// Physically grounded ILM studio-model PBR: painted hull enamel is dielectric satin-matte,
		// while bare machined steel/titanium trim stays genuinely metallic without wet tin-foil blowout.
		float alloy_painted_m = mix(0.24, 0.10, smoothstep(0.14, 0.48, sat));
		float alloy_target_m = mix(alloy_painted_m, 0.78, bare_alloy);

		float dark_steel = (1.0 - smoothstep(0.05, 0.15, sat)) * smoothstep(0.09, 0.18, lum) * (1.0 - smoothstep(0.30, 0.44, lum)) * (1.0 - soot_mask);
		float weathered_paint_m = mix(0.16, 0.07, smoothstep(0.12, 0.46, sat));
		float weathered_target_m = mix(weathered_paint_m, 0.58, max(dark_steel * 0.72, bare_alloy));

		float target_m = mix(alloy_target_m, weathered_target_m, rough_profile);
		target_m = mix(target_m, 0.16, naboo_yellow);
		target_m = mix(target_m, 0.08, soot_mask);
		target_m = mix(target_m, 0.96, chrome_mask);
		dark_anodized = (1.0 - smoothstep(0.03, 0.13, lum)) * (1.0 - is_chrome_craft);
		target_m = mix(target_m, mix(0.42, 0.28, rough_profile), dark_anodized * (1.0 - soot_mask));
		m_out = mix(m_in, clamp(target_m, 0.06, 0.96), metal_strength);

		float alloy_r = mix(clamp(0.44 + (r_in - 0.60) * 1.15, 0.34, 0.74), 0.28, bare_alloy * 0.72);
		float weathered_r = mix(clamp(0.56 + (r_in - 0.60) * 1.10, 0.44, 0.78), 0.36, max(dark_steel * 0.72, bare_alloy * 0.58));
		float target_r = mix(alloy_r, weathered_r, rough_profile);
		target_r = mix(target_r, 0.16, naboo_yellow * 0.88);
		target_r = mix(target_r, mix(0.38, 0.50, rough_profile), dark_anodized * 0.72);
		target_r = mix(target_r, 0.84, soot_mask);
		target_r = mix(target_r, 0.075, chrome_mask);
		float grain_amp = mix(0.022, 0.042, rough_profile);
		float grain_delta = ((brush.r - 0.5) * grain_amp + (brush.g - 0.5) * (grain_amp * 0.75)) * brush_fade * (1.0 - chrome_mask * 0.90);
		r_out = mix(r_in, clamp(target_r + grain_delta, 0.070, 0.90), metal_strength);

		col *= 1.0 + (brush.r - 0.5) * mix(0.024, 0.044, rough_profile) * brush_fade;
		if (chrome_mask > 0.02) {
			float c_det = clamp(0.84 + (lum - 0.08) * 1.2, 0.76, 1.02);
			col = mix(col, vec3(0.88, 0.92, 0.97) * c_det, chrome_mask * 0.94);
			CLEARCOAT = 0.90 * chrome_mask;
			CLEARCOAT_ROUGHNESS = 0.04;
		} else if (naboo_yellow > 0.02) {
			CLEARCOAT = 0.82 * naboo_yellow;
			CLEARCOAT_ROUGHNESS = 0.09;
		}
	}

	// Progressive battle scorch & hot slag veins
	vec3 slag_em = vec3(0.0);
	float scorch_mask = 0.0;
	if (damage_frac > 0.02) {
		float dmg_n = brush.g * 0.62 + brush.r * 0.38;
		float sc_lo = clamp(0.76 - damage_frac * 0.48, 0.20, 0.78);
		float sc_hi = clamp(0.92 - damage_frac * 0.34, sc_lo + 0.06, 0.96);
		scorch_mask = smoothstep(sc_lo, sc_hi, dmg_n) * smoothstep(0.05, 0.35, damage_frac);
		col = mix(col, col * vec3(0.14, 0.12, 0.11), scorch_mask * 0.84);
		r_out = mix(r_out, 0.92, scorch_mask);
		m_out = mix(m_out, 0.08, scorch_mask);
		float em_lo = clamp(0.86 - damage_frac * 0.18, 0.60, 0.86);
		float em_hi = clamp(0.97 - damage_frac * 0.10, em_lo + 0.05, 0.99);
		float ember = smoothstep(em_lo, em_hi, dmg_n) * smoothstep(0.55, 0.96, damage_frac);
		slag_em = vec3(1.85, 0.52, 0.08) * ember;
	}

	// JPEG DCT mosquito-noise normal map gate
	if (has_normal_tex > 0.5) {
		vec3 nm = texture(normal_tex, UV).rgb;
		if (is_jedi_pbr > 0.5) {
			NORMAL_MAP = nm;
			NORMAL_MAP_DEPTH = normal_scale * 1.12;
		} else {
			vec2 nm_xy = nm.xy * 2.0 - 1.0;
			float nm_mag = length(nm_xy);
			float gate_gain = mix(0.72, 1.02, rough_profile);
			float g_lo = mix(0.036, 0.026, rough_profile);
			float g_hi = mix(0.115, 0.088, rough_profile);
			float clean_gate = smoothstep(g_lo, g_hi, nm_mag) * mix(gate_gain, 0.22, chrome_mask);
			NORMAL_MAP = nm;
			NORMAL_MAP_DEPTH = clamp(normal_scale * clean_gate, 0.0, 1.15);
		}
	}

	// Grazing Schlick Fresnel aerospace metallic rim + subtle dark-hull legibility (keeps BF2 shadow contrast crisp)
	float ndv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);
	float smooth_m = clamp(1.0 - r_out, 0.0, 1.0);
	float fres_m = pow(1.0 - ndv, 4.4) * (0.20 + 0.80 * smooth_m);
	vec3 rim_tint = mix(vec3(0.72, 0.82, 0.94), max(col, vec3(0.22, 0.25, 0.30)), 0.45);
	float rim_w = mix(mix(0.048, 0.022, rough_profile), 0.075, is_jedi_pbr);
	rim_w = mix(rim_w, 0.10, chrome_mask);
	float calm_dark = (1.0 - soot_mask * 0.85) * (1.0 - scorch_mask * 0.85);
	float hemi_up = 0.35 + 0.65 * smoothstep(-0.45, 0.75, v_world_norm.y);
	vec3 metal_midtone_lift = max(col, vec3(0.14, 0.16, 0.20)) * (0.012 * hemi_up * smoothstep(0.42, 0.92, m_out) * calm_dark);
	vec3 anodized_rim_lift = vec3(0.09, 0.12, 0.16) * (dark_anodized * (0.03 + 0.14 * fres_m) * calm_dark);

	// Optional cockpit canopy strut shadow & console bounce lighting
	// Desktop uses real-time 3D SpotLight3D canopy shadow maps; shader reinforces subtle specular/console bounce without washing out shadow troughs!
	vec3 ck_em = vec3(0.0);
	if (cockpit_style >= 0) {
		vec3 ck_sun_l = normalize(ck_sun_dir + vec3(0.0, 0.0001, 0.0));
		float ck_sun_vis = smoothstep(-0.28, 0.14, ck_sun_l.y);
		float ck_strut_clear = sample_canopy_strut_light(v_obj_pos, ck_sun_l, cockpit_style);
		float ck_tub_fade = 1.0 - smoothstep(1.10, 1.65, length(v_obj_pos * vec3(1.15, 1.25, 0.72)));
		float ck_gate = mix(0.32, 1.12, ck_strut_clear);
		ao_val *= mix(1.0, ck_gate, mix(0.45, 0.72, mobile_mode) * ck_sun_vis * ck_tub_fade);
		vec3 ck_n = normalize(v_obj_norm + vec3(0.0, 0.0001, 0.0));
		vec3 ck_v = normalize(v_local_view + vec3(0.0, 0.0, 0.0001));
		vec3 ck_h = normalize(ck_sun_l + ck_v);
		float ck_spec = pow(max(dot(ck_n, ck_h), 0.0), mix(24.0, 8.0, clamp(r_out, 0.0, 1.0)));
		float ck_top_wash = max(dot(ck_n, ck_sun_l), 0.0);
		float wash_k = mix(0.026, 0.085, mobile_mode);
		float sky_k = mix(0.014, 0.045, mobile_mode);
		ck_em += (ck_sun_col * (ck_top_wash * wash_k * ck_strut_clear * ck_sun_vis)
			+ ck_sky_col * (sky_k + sky_k * 1.4 * max(ck_n.y, 0.0)) * (0.28 + 0.72 * ck_strut_clear)) * ck_tub_fade;
		ck_em += ck_sun_col * (ck_spec * mix(0.14, 0.24, mobile_mode) * ck_strut_clear * ck_sun_vis * ck_tub_fade);
		float ck_dash_glow = (1.0 - smoothstep(-0.36, 0.18, v_obj_pos.y)) * smoothstep(-0.25, 0.68, v_obj_pos.z) * (0.45 + 0.55 * max(-ck_n.z, 0.0));
		ck_em += ck_dash_col * (0.048 * ck_dash_glow * ck_tub_fade);
		ck_em += ck_muzzle_col * (ck_muzzle_int * (0.14 * max(ck_n.z, 0.0) + 0.10 * ck_strut_clear) * ck_tub_fade);
		// Physically distinct cockpit metal vs molded plastic reflections
		float ck_bare_m = smoothstep(0.46, 0.78, m_out) * (1.0 - soot_mask);
		float ck_plastic = (1.0 - ck_bare_m) * (1.0 - soot_mask) * (1.0 - smoothstep(0.68, 0.86, r_out));
		r_out = mix(r_out, clamp(r_out * 0.68, 0.16, 0.36), ck_bare_m * 0.75);
		m_out = mix(m_out, max(m_out, 0.82), ck_bare_m * 0.65);
		CLEARCOAT = max(CLEARCOAT, 0.62 * ck_plastic);
		CLEARCOAT_ROUGHNESS = mix(CLEARCOAT_ROUGHNESS, 0.10, ck_plastic * 0.85);
		metal_midtone_lift *= 0.18;
		anodized_rim_lift *= 0.35;
	}

	vec3 base_em = vec3(0.0);
	if (emission_energy > 0.001) {
		if (has_emission_tex > 0.5) {
			vec3 em_s = texture(emission_tex, UV).rgb;
			if (suppress_blue_emission > 0.5 && em_s.b > em_s.r + 0.06) {
				em_s = vec3(0.0);
			}
			base_em = em_s * emission_tint * emission_energy;
		} else {
			base_em = emission_tint * emission_energy;
		}
	}

	ALBEDO = col;
	METALLIC = m_out;
	ROUGHNESS = r_out;
	SPECULAR = mix(0.50, 0.84, max(m_out, chrome_mask));
	AO = clamp(ao_val, 0.15, 1.0);
	EMISSION = base_em + slag_em + ck_em + (rim_tint * (fres_m * rim_w) + metal_midtone_lift + anodized_rim_lift) * metal_strength;
}
