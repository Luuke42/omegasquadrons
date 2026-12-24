shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rough_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D metal_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D ao_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D emission_tex : source_color, hint_default_black, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D aztec_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform vec3 emission_tint : source_color = vec3(1.0);
uniform float emission_energy = 0.0;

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

uniform float base_metallic = 0.36;
uniform float base_roughness = 0.66;
uniform float normal_scale = 1.35;

uniform float aztec_scale = 0.05;
uniform float aztec_strength = 1.0;
uniform float metal_strength = 1.0;
uniform float damage_frac = 0.0;
uniform float mobile_mode = 0.0;

varying vec3 v_obj_pos;
varying vec3 v_obj_norm;
varying vec3 v_world_norm;

vec3 sample_aztec_tri(vec3 p_in, vec3 n) {
	vec3 p = vec3(p_in.x * 1.18, p_in.y * 1.05, p_in.z * 0.64);
	vec3 w = pow(abs(normalize(n + vec3(0.00001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 tx = texture(aztec_tex, p.zy).rgb;
	vec3 ty = texture(aztec_tex, p.xz).rgb;
	vec3 tz = texture(aztec_tex, p.xy).rgb;
	return tx * w.x + ty * w.y + tz * w.z;
}

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_norm = NORMAL;
	vec3 wn = mat3(MODEL_MATRIX) * NORMAL;
	v_world_norm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec4 tex_a = has_albedo_tex > 0.5 ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 col = tex_a.rgb * albedo_tint.rgb;

	float r_in = base_roughness;
	if (has_rough_tex > 0.5) {
		r_in = clamp(r_in * dot(texture(rough_tex, UV), rough_channel_mask), 0.08, 1.0);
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
	float az_fade = aztec_strength * (1.0 - smoothstep(420.0, 1450.0, view_dist));
	vec3 az = vec3(0.66, 1.0, 0.5);
	if (az_fade > 0.005 || damage_frac > 0.02) {
		if (mobile_mode > 0.5) {
			vec3 p_mob = v_obj_pos * aztec_scale * vec3(1.18, 1.05, 0.64);
			az = texture(aztec_tex, p_mob.xz).rgb;
		} else {
			az = sample_aztec_tri(v_obj_pos * aztec_scale, v_obj_norm);
		}
		if (az_fade > 0.005) {
			float az_albedo_mod = mix(1.0, (0.74 + az.r * 0.42) * mix(0.54, 1.0, az.g), az_fade * 0.86);
			col *= az_albedo_mod;
		}
	}

	float m_out = m_in;
	float r_out = r_in;
	if (metal_strength > 0.01) {
		float cap_metal = clamp(mix(0.38, 0.62, smoothstep(0.45, 0.92, az.r)) * mix(0.68, 1.0, az.g), 0.28, 0.66);
		m_out = mix(m_in, cap_metal, metal_strength);
		float cap_base_r = clamp(0.46 + (r_in - 0.70) * 1.75, 0.34, 0.72);
		float cap_rough = clamp(cap_base_r + (0.66 - az.r) * 0.22 + (1.0 - az.g) * 0.22, 0.32, 0.84);
		r_out = mix(r_in, cap_rough, metal_strength);
	}

	// Progressive hull battle scorch & incandescent slag veins
	vec3 slag_em = vec3(0.0);
	float scorch_mask = 0.0;
	if (damage_frac > 0.02) {
		float dmg_n = clamp(az.r * 0.55 + (1.0 - az.g) * 0.25 + az.b * 0.20, 0.0, 1.0);
		float sc_lo = clamp(0.74 - damage_frac * 0.46, 0.18, 0.76);
		float sc_hi = clamp(0.91 - damage_frac * 0.34, sc_lo + 0.06, 0.96);
		scorch_mask = smoothstep(sc_lo, sc_hi, dmg_n) * smoothstep(0.05, 0.35, damage_frac);
		col = mix(col, col * vec3(0.14, 0.12, 0.11), scorch_mask * 0.84);
		r_out = mix(r_out, 0.92, scorch_mask);
		m_out = mix(m_out, 0.08, scorch_mask);
		float em_lo = clamp(0.86 - damage_frac * 0.18, 0.58, 0.86);
		float em_hi = clamp(0.97 - damage_frac * 0.10, em_lo + 0.05, 0.99);
		float ember = smoothstep(em_lo, em_hi, dmg_n) * smoothstep(0.40, 0.95, damage_frac);
		slag_em = vec3(1.85, 0.52, 0.08) * ember;
	}

	if (has_normal_tex > 0.5) {
		NORMAL_MAP = texture(normal_tex, UV).rgb;
		NORMAL_MAP_DEPTH = normal_scale;
	}

	// View-space Aztec plate bevel normals (guarded for Mobile Vulkan)
	if (mobile_mode < 0.5 && az_fade > 0.005) {
		float az_h = az.g * 0.72 + az.r * 0.28;
		vec3 dp_dx = dFdx(VERTEX);
		vec3 dp_dy = dFdy(VERTEX);
		float dh_dx = clamp(dFdx(az_h), -0.09, 0.09);
		float dh_dy = clamp(dFdy(az_h), -0.09, 0.09);
		vec3 r1 = cross(dp_dy, NORMAL);
		vec3 r2 = cross(NORMAL, dp_dx);
		float det = dot(dp_dx, r1);
		if (abs(det) > 0.0000001) {
			vec3 surf_grad = sign(det) * (dh_dx * r1 + dh_dy * r2);
			NORMAL = normalize(abs(det) * NORMAL - surf_grad * (0.13 * az_fade));
		}
	}

	// Grazing ILM warship rim (tight Fresnel so shadowed flanks retain BF2 deep-space chiaroscuro)
	float ndv = clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0);
	float ilm_smooth = clamp(1.0 - r_out, 0.0, 1.0);
	float ilm_rim = pow(1.0 - ndv, 4.4) * (0.30 + 0.70 * ilm_smooth);
	float hemi_up = 0.35 + 0.65 * smoothstep(-0.45, 0.75, v_world_norm.y);
	vec3 mid_lift = max(col, vec3(0.12, 0.14, 0.18)) * (0.012 * hemi_up * (1.0 - scorch_mask * 0.85));
	vec3 rim_em = (col * (ilm_rim * 0.065) + vec3(0.68, 0.82, 0.98) * (ilm_rim * 0.04) + mid_lift) * metal_strength;

	vec3 base_em = vec3(0.0);
	if (emission_energy > 0.001) {
		if (has_emission_tex > 0.5) {
			base_em = texture(emission_tex, UV).rgb * emission_tint * emission_energy;
		} else {
			base_em = emission_tint * emission_energy;
		}
	}

	ALBEDO = col;
	METALLIC = m_out;
	ROUGHNESS = r_out;
	SPECULAR = 0.55;
	AO = clamp(ao_val * mix(0.84, 1.0, az.g), 0.25, 1.0);
	EMISSION = base_em + slag_em + rim_em;
}
