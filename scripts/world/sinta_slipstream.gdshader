shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Sinta Glacier Pressurized Cryo-Vent Slipstream Boost Guide Shader
// Strictly 7-bit ASCII. Zero screen-space buffer reads; Forward+ & Mobile Vulkan safe.

uniform vec3 mist_col : source_color = vec3(0.22, 0.86, 1.00);
uniform vec3 streak_col : source_color = vec3(0.84, 0.98, 1.00);
uniform float flow_speed = 2.6;
uniform float intensity = 0.68;
uniform float seed_phase = 0.0;

varying vec3 v_world_pos;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float ndotv = abs(dot(normalize(NORMAL), normalize(VIEW)));
	// Rim-emphasized translucent wind tunnel tube so center sightline stays crystal clear
	float rim_env = pow(clamp(1.0 - ndotv, 0.0, 1.0), 1.35) * 0.78 + pow(ndotv, 1.8) * 0.22;

	// Soft entry & exit fade along cylinder length (UV.y: 0 -> 1 along flow direction)
	float end_fade = smoothstep(0.0, 0.16, UV.y) * smoothstep(1.0, 0.84, UV.y);

	// Dual counter-rotating cryo-vapor helices + forward-rushing aerodynamic boost chevron rings
	float t = TIME * flow_speed + seed_phase;
	float h1 = pow(0.5 + 0.5 * sin(UV.x * 18.84955 + UV.y * 18.0 - t * 4.5), 4.0);
	float h2 = pow(0.5 + 0.5 * sin(-UV.x * 12.56637 + UV.y * 14.0 - t * 3.8 + 1.9), 5.0);
	float chev = pow(0.5 + 0.5 * sin(UV.y * 26.0 - t * 6.5 + abs(fract(UV.x * 4.0) - 0.5) * 4.2), 6.0);
	float band = (h1 * 0.58 + h2 * 0.42 + chev * 0.85);

	float cam_fade = smoothstep(16.0, 68.0, length(CAMERA_POSITION_WORLD - v_world_pos));
	float alpha = rim_env * end_fade * (0.14 + band * 0.86) * cam_fade * intensity;
	if (alpha < 0.003) {
		discard;
	}
	vec3 col = mix(mist_col, streak_col, clamp(chev * 0.75 + h1 * 0.35, 0.0, 0.95));
	ALBEDO = col * alpha * 1.85;
	ALPHA = clamp(alpha, 0.0, 0.88);
}
