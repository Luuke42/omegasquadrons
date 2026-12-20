shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glow_col : source_color = vec3(0.35, 0.72, 1.0);
uniform float throttle = 1.0;
uniform float gain = 1.75;

void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float outer_fade = 1.0 - smoothstep(0.68, 1.0, r);
	float hub_glow = exp(-r * r * 12.0);
	float ring_band = smoothstep(0.24, 0.34, r) * (1.0 - smoothstep(0.76, 0.88, r));
	float vanes = 0.38 + 0.62 * smoothstep(-0.25, 0.45, sin(ang * 16.0));
	float intensity = clamp(hub_glow * 1.15 + ring_band * vanes * 0.85, 0.0, 1.5) * outer_fade;
	vec3 core_col = mix(glow_col, vec3(1.0), clamp(hub_glow * 0.82, 0.0, 0.88));
	float pulse = 0.94 + 0.06 * sin(TIME * 26.0 + r * 8.0);
	ALBEDO = core_col * intensity * gain * (0.65 + 0.55 * throttle) * pulse;
	ALPHA = clamp(intensity, 0.0, 1.0);
}
