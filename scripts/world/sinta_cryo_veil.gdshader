shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Sinta Glacier 3D Parallax Cosmic Backlight Corona & Cryo-Mist Veil Shader (v2)
// Strictly 7-bit ASCII. Zero screen-space buffer reads; Forward+ & Mobile Vulkan safe.

uniform vec3 col_outer : source_color = vec3(0.025, 0.220, 0.300);
uniform vec3 col_inner : source_color = vec3(0.180, 0.780, 0.840);
uniform float opacity = 0.42;
uniform float drift_speed = 0.012;
uniform float veil_seed = 0.0;
uniform float cloud_contrast = 0.55;

varying vec3 v_world_pos;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.50;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		v += a * vnoise(p);
		p = rot * p * 2.04 + vec2(4.1, -3.3);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r2 = dot(p, p);
	if (r2 >= 0.99) {
		discard;
	}
	// Silky Gaussian-like elliptical envelope (ZERO visible quad border!)
	float rad_env = exp(-r2 * 2.65) * smoothstep(0.99, 0.24, r2);

	vec2 q = p * vec2(1.45, 1.10) + vec2(veil_seed * 3.7, -veil_seed * 2.3);
	vec2 drift = vec2(TIME * drift_speed, -TIME * drift_speed * 0.45);
	float warp = fbm(q * 1.05 + drift * 0.6);
	float cloud = fbm(q * 1.85 + vec2(warp * 1.05, -warp * 0.80) + drift);
	float wisps = smoothstep(0.18, 0.84, cloud);

	float cam_fade = smoothstep(320.0, 1600.0, length(CAMERA_POSITION_WORLD - v_world_pos));
	float tex_mod = mix(1.0, 0.38 + 0.86 * wisps, cloud_contrast);
	float e = rad_env * tex_mod * opacity * cam_fade;
	if (e < 0.002) {
		discard;
	}
	vec3 col = mix(col_outer, col_inner, smoothstep(0.18, 0.82, rad_env * (0.75 + 0.45 * cloud)));
	ALBEDO = col * e * 1.55;
	ALPHA = clamp(e, 0.0, 0.90);
}
