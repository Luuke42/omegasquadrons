shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

// Capital Deflector Shield Impact Ripple (BF2 / Order 42 parity)
// Hex lattice + dual expanding plasma ring, Forward+ and Mobile Vulkan safe.
// Strictly 7-bit ASCII, zero reversed smoothstep.

uniform float progress = 0.0;
uniform vec3 shield_col : source_color = vec3(0.22, 0.78, 1.0);
uniform float hex_scale = 11.0;
uniform float gain = 3.8;

float hex_edge(vec2 p) {
	vec2 r = vec2(1.0, 1.7320508);
	vec2 h = r * 0.5;
	vec2 a = mod(p, r) - h;
	vec2 b = mod(p - h, r) - h;
	vec2 gv = dot(a, a) < dot(b, b) ? a : b;
	vec2 ap = abs(gv);
	float d = max(dot(ap, normalize(vec2(1.0, 1.7320508))), ap.x);
	return smoothstep(0.40, 0.49, d);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.99) {
		discard;
	}
	float prog = clamp(progress, 0.0, 1.0);
	float ring_r = mix(0.22, 0.88, prog);
	float ring_2_r = max(0.06, ring_r - 0.17);

	float ring_core = exp(-pow((r - ring_r) / 0.082, 2.0));
	float ring_trail = exp(-pow((r - ring_2_r) / 0.115, 2.0)) * 0.52;
	float inner_fill = (1.0 - smoothstep(0.0, max(0.06, ring_r), r)) * 0.36;
	float hit_flash = exp(-r * r * 14.0) * pow(max(0.0, 1.0 - prog), 3.2) * 1.15;

	float hex_line = hex_edge(p * hex_scale);
	float hex_mod = 0.35 + 0.65 * hex_line;
	float edge_cut = 1.0 - smoothstep(0.84, 0.99, r);
	float fade = pow(max(0.0, 1.0 - prog), 1.6);

	float energy = ((ring_core * 1.48 + ring_trail + inner_fill) * hex_mod + hit_flash) * edge_cut * fade;
	if (energy < 0.004) {
		discard;
	}

	vec3 hot_col = vec3(0.86, 0.98, 1.0);
	vec3 col = mix(shield_col, hot_col, clamp(ring_core * 0.72 + hit_flash * 0.55 + hex_line * 0.22, 0.0, 0.94));
	ALBEDO = col * energy * gain;
	ALPHA = clamp(energy, 0.0, 0.94);
}
