shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Camera-billboarded Starfighter Ion Wake Ribbon (Order 42 / BF2 parity).
// Forward+ and Mobile Vulkan safe. Strictly 7-bit ASCII, zero reversed smoothstep.

uniform vec3 streak_col : source_color = vec3(0.38, 0.76, 1.0);
uniform float opacity = 0.20;

varying vec3 v_world_pos;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float u = clamp(UV.x, 0.0, 1.0);
	float v = clamp(abs(UV.y * 2.0 - 1.0), 0.0, 1.0);
	float across = pow(max(0.0, 1.0 - v * v), 2.25);
	float head_in = smoothstep(0.0, 0.10, u);
	float tail_out = pow(max(0.0, 1.0 - u), 2.75);
	float cam_fade = smoothstep(2.5, 8.0, length(v_world_pos - CAMERA_POSITION_WORLD));
	float alpha = opacity * across * head_in * tail_out * cam_fade;
	if (alpha < 0.0015) {
		discard;
	}
	vec3 col = mix(streak_col, vec3(1.0), across * (1.0 - u) * 0.44);
	ALBEDO = col * (1.20 + 0.55 * across * (1.0 - u));
	ALPHA = clamp(alpha, 0.0, 0.95);
}
