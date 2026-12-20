shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, specular_schlick_ggx;

uniform vec3 base_tint : source_color = vec3(0.032, 0.050, 0.076);
uniform vec3 key_dir = vec3(0.45, 0.78, 0.42);
uniform float env_strip_gain = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_norm;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 wn = mat3(MODEL_MATRIX) * NORMAL;
	v_world_norm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec3 g_v = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	vec3 g_n = normalize(v_world_norm);
	vec3 g_nf = dot(g_n, g_v) >= 0.0 ? g_n : -g_n;
	float g_ndv = clamp(abs(dot(g_n, g_v)), 0.0, 1.0);
	vec3 g_r = reflect(-g_v, g_nf);

	// Dielectric Schlick Fresnel (transparent head-on cockpit view, smoked obsidian mirror at grazing angles)
	float g_fres = 0.06 + 0.94 * pow(1.0 - g_ndv, 3.6);

	// Curved overhead hangar/sky light-strip reflection
	float g_overhead = smoothstep(0.18, 0.78, g_r.y) * (0.65 + 0.35 * smoothstep(0.25, 0.85, abs(sin(g_r.x * 3.2 + g_r.z * 2.1))));
	vec3 g_strip = vec3(0.86, 0.93, 1.0) * (g_overhead * (0.14 + 0.56 * g_fres)) * env_strip_gain;

	// Sharp curved crown specular flare + broad aerospace clearcoat sweep
	vec3 g_h = normalize(normalize(key_dir) + g_v);
	float g_hdn = max(dot(g_nf, g_h), 0.0);
	float g_spec_tight = pow(g_hdn, 160.0) * 1.15;
	float g_spec_broad = pow(g_hdn, 22.0) * 0.24;
	vec3 g_spec = vec3(1.0, 0.98, 0.94) * (g_spec_tight + g_spec_broad) * (0.45 + 0.55 * g_fres);

	// Cool cyan-silver horizon rim reflection on side panes
	float g_hor_rim = pow(1.0 - abs(g_r.y), 3.0) * 0.16 * (0.30 + 0.70 * g_fres);
	vec3 g_rim = vec3(0.55, 0.78, 1.0) * g_hor_rim;

	ALBEDO = base_tint;
	EMISSION = g_strip + g_spec + g_rim;
	ROUGHNESS = 0.035;
	METALLIC = 0.14;
	SPECULAR = 0.95;
	CLEARCOAT = 1.0;
	CLEARCOAT_ROUGHNESS = 0.025;
	ALPHA = clamp(0.46 + g_fres * 0.48 + g_spec_tight * 0.35 + g_overhead * g_fres * 0.22, 0.44, 0.95);
}
