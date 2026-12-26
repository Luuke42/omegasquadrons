shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Sinta Glacier Cathedral Skylight Volumetric God-Ray Shaft Shader (v2 - Majestic Crepuscular Shafts)
// Strictly 7-bit ASCII. Zero screen-space buffer reads; Forward+ & Mobile Vulkan safe.

uniform vec3 beam_col : source_color = vec3(0.28, 0.92, 1.00);
uniform vec3 core_col : source_color = vec3(0.88, 0.99, 1.00);
uniform float intensity = 0.62;
uniform float fresnel_pow = 2.05;
uniform float dust_speed = 0.16;
uniform float ray_seed = 0.0;

varying vec3 v_world_pos;

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float fbm(vec2 p) {
	float a = 0.5;
	float v = 0.0;
	for (int i = 0; i < 4; i++) {
		v += a * vnoise(p);
		p = p * 2.07 + vec2(3.7, -2.9);
		a *= 0.5;
	}
	return v;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	float ndotv = abs(dot(n, v));
	// Soft volumetric cylindrical density falloff (ZERO hard cylinder outline!)
	float edge_fade = pow(clamp(ndotv, 0.0, 1.0), fresnel_pow);

	// CylinderMesh UV.y = 0 at top skylight entry -> 1 at Atrium floor impact
	float v_top = smoothstep(0.0, 0.12, UV.y);
	float v_bot = smoothstep(1.0, 0.78, UV.y);
	float vert_grad = mix(1.38, 0.44, pow(UV.y, 0.72)) * v_top * v_bot;

	// Dramatic crepuscular vertical ray bands + drifting cryo-ice dust motes
	float ang = UV.x * 6.2831853;
	float ray_bands = 0.42 + 0.58 * pow(0.5 + 0.5 * sin(ang * 7.0 + ray_seed * 2.1 + sin(ang * 3.0) * 1.4), 1.8);
	float ray_fine = 0.62 + 0.38 * fbm(vec2(UV.x * 9.0 + ray_seed, UV.y * 0.85 - TIME * dust_speed * 0.25));
	vec2 dust_uv = vec2(sin(ang) * 2.1 + cos(ang) * 1.7 + ray_seed, UV.y * 2.2 - TIME * dust_speed * 0.55);
	float dust = 0.66 + 0.34 * fbm(dust_uv * 2.6 + vec2(TIME * 0.04, -TIME * dust_speed));

	// Smooth camera proximity fade so flying straight through shafts never pops
	float cam_dist = length(CAMERA_POSITION_WORLD - v_world_pos);
	float cam_fade = smoothstep(35.0, 145.0, cam_dist);

	float alpha = edge_fade * vert_grad * ray_bands * ray_fine * dust * cam_fade * intensity;
	if (alpha < 0.002) {
		discard;
	}
	vec3 col = mix(beam_col, core_col, clamp(edge_fade * (1.0 - UV.y * 0.42) * 1.15, 0.0, 0.92));
	ALBEDO = col * alpha * 2.15;
	ALPHA = clamp(alpha, 0.0, 0.95);
}
