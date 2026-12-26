shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Sinta Glacier Industrial Plasma Mining Cutter Beam Shader (ILM Orange-and-Teal Contrast!)
// Strictly 7-bit ASCII. Zero screen-space buffer reads; Forward+ & Mobile Vulkan safe.

uniform vec3 outer_col : source_color = vec3(1.00, 0.40, 0.06);
uniform vec3 core_col : source_color = vec3(1.00, 0.92, 0.68);
uniform float intensity = 2.4;
uniform float rim_power = 1.85;
uniform float scroll_speed = 3.8;
uniform float seed_phase = 0.0;

varying vec3 v_world_pos;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.5);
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

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float ndotv = abs(dot(normalize(NORMAL), normalize(VIEW)));
	float core_mask = pow(clamp(ndotv, 0.0, 1.0), rim_power);

	// Fast downward plasma jet turbulence + thermal plasma surge rings
	float t = TIME * scroll_speed + seed_phase;
	float n1 = vnoise(vec2(UV.x * 6.0 + sin(t * 0.4), UV.y * 9.5 - t));
	float n2 = vnoise(vec2(UV.x * 12.0 - t * 0.35, UV.y * 22.0 - t * 1.9));
	float pulse_ring = 0.78 + 0.22 * sin(UV.y * 28.0 - t * 3.4 + n1 * 3.0);
	float flicker = 0.90 + 0.10 * sin(TIME * 37.0 + seed_phase * 5.0) * cos(TIME * 19.0 - seed_phase);

	// Intense emitter nozzle flare (top UV.y ~ 0) and molten ice impact flare (bottom UV.y ~ 1)
	float end_fade = smoothstep(0.0, 0.03, UV.y) * smoothstep(1.0, 0.96, UV.y);
	float hotspot = 1.0 + exp(-UV.y * 16.0) * 0.65 + exp(-(1.0 - UV.y) * 14.0) * 0.85;

	float cam_fade = smoothstep(8.0, 32.0, length(CAMERA_POSITION_WORLD - v_world_pos));
	float turb = 0.64 + 0.36 * (n1 * 0.65 + n2 * 0.35);
	float energy = core_mask * pulse_ring * turb * flicker * end_fade * hotspot * cam_fade;
	if (energy < 0.004) {
		discard;
	}

	vec3 col = mix(outer_col, core_col, clamp(pow(core_mask, 1.35) * 0.95 + (hotspot - 1.0) * 0.35, 0.0, 1.0));
	ALBEDO = col * energy * intensity;
	ALPHA = clamp(energy * 0.95, 0.0, 1.0);
}
