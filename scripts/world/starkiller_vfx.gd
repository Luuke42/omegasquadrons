class_name StarkillerVFX
extends Node3D

# Episode VII: The Force Awakens - Starkiller Base Superweapon & Alpine Atmosphere VFX System
# Strictly 7-bit ASCII. Zero screen-space buffer reads.
# Zero disk file-existence probes on res://. Zero bare autoload globals.
# Compatible with Desktop Forward+ and Mobile Vulkan.
#
# Public API:
#   setup(surface_root: Node3D, pit_pos: Vector3, sky_dir: Vector3, osc_pos: Vector3, rally_pos: Vector3) -> void
#   set_drain_t(drain_t: float) -> void
#   update_fx(dt: float) -> void
#   get_drain_t() -> float
#   is_initialized() -> bool

const BEAM_TOTAL_LENGTH := 6800.0
const BEAM_PIT_EMBED := 60.0
const RING_COUNT := 6
const RING_MIN_ALT := -20.0
const RING_MAX_ALT := 3400.0
const DEFAULT_SKY_DIR := Vector3(-0.28, 0.34, -0.90)
const ALPINE_WIND_DIR := Vector3(0.85, 0.0, 0.42)

# 1. Inner Incandescent Fusion Core Column Shader (38m -> 64m taper)
const SOLAR_CORE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(1.00, 0.97, 0.88);
uniform vec3 edge_col : source_color = vec3(1.00, 0.56, 0.14);
uniform float beam_height = 6800.0;
uniform float intensity = 5.4;
uniform float flow_speed = 0.72;
uniform float drain_t = 0.14;

varying vec3 v_local_pos;
varying vec3 v_world_pos;
varying float v_axial;

float hash31(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float a = 0.52;
	for (int i = 0; i < 3; i++) {
		v += a * vnoise3(p);
		p = p * 2.08 + vec3(3.1, -2.7, 4.3);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	v_local_pos = VERTEX;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_axial = clamp(VERTEX.y / max(beam_height, 1.0) + 0.5, 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float ang = atan(v_local_pos.x, v_local_pos.z + 0.0001);

	// Downward helical fusion eddies (+TIME moves from star v_axial=1 into pit v_axial=0)
	float t = TIME * flow_speed;
	float twist_a = ang + v_axial * 14.0 + t * 2.4;
	vec3 cyl_p1 = vec3(cos(twist_a) * 2.3, sin(twist_a) * 2.3, v_axial * 24.0 + t * 4.8);
	float eddy1 = fbm3(cyl_p1);

	float twist_b = ang * 2.0 - v_axial * 9.0 + t * 1.7;
	vec3 cyl_p2 = vec3(cos(twist_b) * 3.8, sin(twist_b) * 3.8, v_axial * 44.0 + t * 7.6);
	float eddy2 = vnoise3(cyl_p2);

	float turb = 0.68 + 0.32 * (eddy1 * 0.68 + eddy2 * 0.32);
	float surge = 0.80 + 0.20 * sin(v_axial * 22.0 + t * 8.2 + eddy1 * 3.5);
	float hi_surge = pow(0.5 + 0.5 * sin(v_axial * 9.5 + t * 4.6 + eddy1 * 2.2), 3.0);

	// Blinding white-gold center + volumetric golden Fresnel rim sheath
	float core_mask = pow(ndv, 2.35);
	float sheath_mask = pow(ndv, 1.15);
	float fresnel_edge = pow(1.0 - ndv, 2.1) * pow(ndv, 0.85) * (0.65 + 0.65 * eddy1);

	// Smooth pit compression flare & long atmospheric sky dissolve into dying star
	float end_fade = smoothstep(0.0, 0.015, v_axial) * smoothstep(1.0, 0.58, v_axial);
	float pit_flare = 1.0 + exp(-v_axial * 20.0) * (0.75 + 0.40 * drain_t);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world_pos);
	float cam_fade = smoothstep(22.0, 92.0, cam_d);

	float energy = (sheath_mask * 0.55 + core_mask * 1.15 + fresnel_edge * 0.42) * turb * (surge + hi_surge * 0.34) * pit_flare * end_fade * cam_fade;
	if (energy < 0.004) {
		discard;
	}

	float hot_mix = clamp(core_mask * 1.12 + hi_surge * 0.22 + (pit_flare - 1.0) * 0.30, 0.0, 1.0);
	vec3 col = mix(edge_col, core_col, hot_mix);
	ALBEDO = col * energy * intensity;
	ALPHA = clamp(sheath_mask * end_fade * cam_fade * 0.96, 0.0, 0.96);
}
"""

# 2. Mid Helical Solar Filament Sheath Shader (110m -> 185m taper)
# Uses blend_mix with HDR fiery filaments + deep charred dark-crimson plasma veins wrapping around the core
const SOLAR_HELIX_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_back, fog_disabled;

uniform vec3 filament_col : source_color = vec3(1.00, 0.30, 0.06);
uniform vec3 hot_col : source_color = vec3(1.00, 0.80, 0.36);
uniform vec3 vein_col : source_color = vec3(0.16, 0.022, 0.008);
uniform float beam_height = 6800.0;
uniform float intensity = 4.2;
uniform float flow_speed = 0.54;
uniform float spin_speed = 0.48;
uniform float displacement_amp = 8.0;
uniform float drain_t = 0.14;

varying vec3 v_local_pos;
varying vec3 v_world_pos;
varying float v_axial;

float hash31(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float a = 0.52;
	for (int i = 0; i < 3; i++) {
		v += a * vnoise3(p);
		p = p * 2.06 + vec3(-2.3, 3.7, 1.9);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	float ax = clamp(VERTEX.y / max(beam_height, 1.0) + 0.5, 0.0, 1.0);
	float ang = atan(VERTEX.x, VERTEX.z + 0.0001);
	float pinch = smoothstep(0.0, 0.06, ax) * smoothstep(1.0, 0.82, ax);
	float w1 = sin(ang * 3.0 + ax * 16.0 + TIME * spin_speed * 2.2);
	float w2 = cos(ang * 5.0 + ax * 10.0 + TIME * flow_speed * 3.1);
	vec2 rad_dir = normalize(VERTEX.xz + vec2(0.0001, 0.0));
	vec3 displaced = VERTEX;
	displaced.xz += rad_dir * ((w1 * 0.62 + w2 * 0.38) * displacement_amp * pinch);
	VERTEX = displaced;
	v_local_pos = displaced;
	v_world_pos = (MODEL_MATRIX * vec4(displaced, 1.0)).xyz;
	v_axial = ax;
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_fade = pow(ndv, 2.05);
	float core_overlap = pow(ndv, 2.65);
	float ang = atan(v_local_pos.x, v_local_pos.z + 0.0001);

	float t_flow = TIME * flow_speed;
	float t_spin = TIME * spin_speed;

	// Seamless cylindrical turbulent warp field flowing downward from dying star into Collector Pit
	float warp_ang = ang + v_axial * 11.0 + t_spin * 1.15;
	vec3 warp_p = vec3(cos(warp_ang) * 2.1, sin(warp_ang) * 2.1, v_axial * 20.0 + t_flow * 3.8);
	float warp = fbm3(warp_p);
	float warp2 = vnoise3(warp_p * 2.3 + vec3(warp * 2.4, -t_flow * 1.5, warp * 1.7));

	// Chaotic braiding solar prominence filaments spiraling downward (domain-warped, zero barber-pole look)
	float h1 = ang * 3.0 + v_axial * 28.0 + t_spin * 1.9 + warp * 5.8 + warp2 * 2.1;
	float h2 = ang * 5.0 + v_axial * 44.0 + t_spin * 2.8 - warp * 4.4 + warp2 * 2.6;
	float rope_main = pow(0.5 + 0.5 * sin(h1), 1.75) * (0.58 + 0.42 * warp2);
	float rope_fine = pow(0.5 + 0.5 * sin(h2), 2.35);

	// Dramatic dark magnetic solar plasma veins focused over the glowing core (never sharp dark outer edges!)
	float vein_ang = ang + v_axial * 16.0 + t_spin * 1.45;
	vec3 vein_p = vec3(cos(vein_ang) * 3.0, sin(vein_ang) * 3.0, v_axial * 30.0 + t_flow * 4.8);
	float vein_n = fbm3(vein_p + vec3(warp * 1.65));
	float vein_ridge = 1.0 - abs(vein_n * 2.0 - 1.0);
	float dark_vein = smoothstep(0.56, 0.84, vein_ridge) * (1.0 - rope_main * 0.55) * core_overlap;

	// Cascading superweapon intake surge pulses descending into the pit
	float surge_wave = pow(0.5 + 0.5 * sin(v_axial * 18.0 + t_flow * 6.8 + warp * 3.0), 3.0);
	float filament_field = clamp(rope_main * 0.78 + rope_fine * 0.46 + surge_wave * 0.30, 0.0, 1.35);
	float bright_crest = smoothstep(0.42, 0.98, filament_field) * (1.0 - dark_vein * 0.65);

	// Long feathery sky dissolve so conduit merges seamlessly into the dying star overhead
	float end_fade = smoothstep(0.0, 0.018, v_axial) * smoothstep(1.0, 0.52, v_axial);
	float pit_boost = 1.0 + exp(-v_axial * 18.0) * (0.60 + 0.40 * drain_t);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world_pos);
	float cam_fade = smoothstep(32.0, 125.0, cam_d);

	float vis = edge_fade * end_fade * cam_fade;
	float alpha_raw = clamp((filament_field * 0.68 + dark_vein * 0.44) * vis, 0.0, 0.84);
	if (alpha_raw < 0.008) {
		discard;
	}

	vec3 fire_col = mix(filament_col, hot_col, clamp(bright_crest * 0.88 + surge_wave * 0.25, 0.0, 1.0));
	float hdr_scale = intensity * (0.45 + 0.88 * filament_field + 0.42 * surge_wave) * pit_boost;
	vec3 lit_fire = fire_col * hdr_scale;

	// Blend dramatic dark crimson-char veins cleanly across the incandescent filaments
	vec3 final_col = mix(lit_fire, vein_col * (0.75 + 0.35 * pit_boost), clamp(dark_vein * 0.85, 0.0, 0.85));
	ALBEDO = final_col;
	ALPHA = alpha_raw;
}
"""

# 3. Outer Thermal Corona Shroud Shader (180m -> 295m taper)
const SOLAR_CORONA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 corona_col : source_color = vec3(1.00, 0.34, 0.08);
uniform vec3 scatter_col : source_color = vec3(1.00, 0.64, 0.26);
uniform float beam_height = 6800.0;
uniform float intensity = 1.20;
uniform float flow_speed = 0.38;
uniform float drain_t = 0.14;

varying vec3 v_local_pos;
varying vec3 v_world_pos;
varying float v_axial;

float hash31(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

void vertex() {
	v_local_pos = VERTEX;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_axial = clamp(VERTEX.y / max(beam_height, 1.0) + 0.5, 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	// Ultra-soft scattering falloff (zero hard cylinder edge!)
	float soft_edge = pow(ndv, 2.55);
	float ang = atan(v_local_pos.x, v_local_pos.z + 0.0001);
	float t = TIME * flow_speed;

	float twist = ang + v_axial * 6.5 + t * 0.9;
	vec3 cp = vec3(cos(twist) * 1.7, sin(twist) * 1.7, v_axial * 9.5 + t * 2.4);
	float wisp1 = vnoise3(cp);
	float wisp2 = vnoise3(cp * 2.15 + vec3(1.8, -2.4, t * 1.6));
	float wisp = 0.52 + 0.48 * (wisp1 * 0.65 + wisp2 * 0.35);

	float end_fade = smoothstep(0.0, 0.028, v_axial) * smoothstep(1.0, 0.50, v_axial);
	float pit_glow = 1.0 + exp(-v_axial * 12.0) * (0.65 + 0.50 * drain_t);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world_pos);
	float cam_fade = smoothstep(42.0, 165.0, cam_d);

	float energy = soft_edge * wisp * pit_glow * end_fade * cam_fade * intensity;
	if (energy < 0.003) {
		discard;
	}
	vec3 col = mix(corona_col, scatter_col, clamp(soft_edge * 0.72 + (pit_glow - 1.0) * 0.25, 0.0, 0.9));
	ALBEDO = col * energy;
	ALPHA = clamp(energy * 0.55, 0.0, 0.78);
}
"""

# 4. Ionized Plasma Intake Shock Ring Shader (soft volumetric ionized shockwave collar)
const SHOCK_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 ring_col : source_color = vec3(1.00, 0.34, 0.08);
uniform vec3 core_col : source_color = vec3(1.00, 0.92, 0.72);
uniform float intensity = 1.35;
uniform float ring_alpha = 1.0;
uniform float ring_phase = 0.0;

varying vec3 v_local_pos;
varying vec3 v_world_pos;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void vertex() {
	v_local_pos = VERTEX;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float ang = atan(v_local_pos.x, v_local_pos.z + 0.0001);

	// Soft wispy ionized shockwave arcs racing around ring circumference (zero hard donut rim!)
	float t = TIME * 1.4 + ring_phase * 9.3;
	vec2 np = vec2(cos(ang) * 2.4 + t * 0.45, sin(ang) * 2.4 - t * 0.38);
	float wisp = vnoise2(np) * 0.65 + vnoise2(np * 2.3 + vec2(3.1, -1.9)) * 0.35;
	float arc1 = 0.5 + 0.5 * sin(ang * 4.0 + TIME * 3.8 + ring_phase * 6.283 + wisp * 2.6);
	float arc2 = 0.5 + 0.5 * cos(ang * 9.0 - TIME * 5.6 + ring_phase * 12.5);
	float arc_mask = (0.28 + 0.72 * pow(arc1 * 0.62 + arc2 * 0.38, 1.8)) * (0.45 + 0.55 * wisp);

	// Pure soft volumetric Fresnel falloff eliminates sharp toroidal inner-hole outlines
	float band = pow(clamp(sin(UV.y * 3.14159265), 0.0, 1.0), 1.95);
	float vol_soft = pow(ndv, 1.95);
	float cam_fade = smoothstep(28.0, 110.0, length(CAMERA_POSITION_WORLD - v_world_pos));

	float e = band * vol_soft * arc_mask * ring_alpha * cam_fade * intensity;
	if (e < 0.003) {
		discard;
	}
	vec3 col = mix(ring_col, core_col, clamp(pow(band * vol_soft, 1.4) * arc_mask * 0.95, 0.0, 0.92));
	ALBEDO = col * e;
	ALPHA = clamp(e * 0.72, 0.0, 0.88);
}
"""

# 5. Collector Pit Boiling Solar-Plasma Vortex Disc Shader
const PIT_VORTEX_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 deep_col : source_color = vec3(0.32, 0.03, 0.006);
uniform vec3 plasma_col : source_color = vec3(1.00, 0.30, 0.05);
uniform vec3 hot_col : source_color = vec3(1.00, 0.94, 0.74);
uniform float intensity = 3.4;
uniform float swirl_speed = 0.55;
uniform float drain_t = 0.14;

varying vec2 v_disc_xz;

float hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float vnoise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
		mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

float fbm2(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	mat2 r = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8));
	for (int i = 0; i < 4; i++) {
		v += a * vnoise2(p);
		p = r * p * 2.04 + vec2(2.1, -1.7);
		a *= 0.5;
	}
	return v;
}

void vertex() {
	v_disc_xz = UV * 2.0 - vec2(1.0);
}

void fragment() {
	float r = length(v_disc_xz);
	if (r >= 0.995) {
		discard;
	}
	float ang = atan(v_disc_xz.y, v_disc_xz.x + 0.0001);
	float t = TIME * swirl_speed;

	// Logarithmic spiral vortex pulling boiling solar fire inward into the planet core
	float spiral = ang + (1.0 - r) * 6.4 - t * 1.4;
	vec2 sp1 = vec2(cos(spiral), sin(spiral)) * (2.6 + r * 4.2) + vec2(t * 0.45, -t * 0.35);
	vec2 sp2 = vec2(cos(spiral * 1.6 - t * 0.8), sin(spiral * 1.6 - t * 0.8)) * (4.8 + r * 6.0);
	float n1 = fbm2(sp1);
	float n2 = fbm2(sp2 + vec2(n1 * 1.8));

	// Boiling solar granulation & fiery vortex arms
	float ridge = 1.0 - abs((n1 * 0.62 + n2 * 0.38) * 2.0 - 1.0);
	float arms = 0.5 + 0.5 * sin(ang * 4.0 + (1.0 - r) * 14.0 - t * 2.6 + n1 * 3.8);
	float boil = clamp(pow(ridge, 1.4) * 0.68 + pow(arms, 1.8) * 0.48, 0.0, 1.25);

	// Blinding incandescent throat tight at center + rich molten solar granulation across caldera
	float throat = exp(-r * r * 18.5);
	float mid_ring = exp(-pow((r - 0.42) * 3.8, 2.0)) * (0.35 + 0.65 * boil);
	float edge_mask = smoothstep(0.995, 0.66, r);

	vec3 col = mix(deep_col, plasma_col, clamp(boil * 0.88 + mid_ring * 0.50, 0.0, 1.0));
	col = mix(col, hot_col, clamp(throat * 1.12 + pow(boil, 3.6) * 0.38, 0.0, 1.0));

	float rad_e = (0.28 + boil * 0.78 + mid_ring * 0.52 + throat * 1.55) * intensity * (0.88 + 0.12 * sin(TIME * 7.5 - r * 12.0));
	ALBEDO = col * rad_e;
	ALPHA = clamp(edge_mask * (0.76 + throat * 0.24 + drain_t * 0.12), 0.0, 0.98);
}
"""

# 6. Sweeping First Order Volumetric Searchlight Cone Shader (smooth Fresnel & wind-blown snow mist)
const SEARCHLIGHT_CONE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.76, 0.88, 1.00);
uniform vec3 core_col : source_color = vec3(0.96, 0.99, 1.00);
uniform float cone_length = 920.0;
uniform float intensity = 0.44;
uniform float fresnel_pow = 2.35;
uniform float seed_phase = 0.0;
uniform vec3 wind_vel = vec3(18.0, -3.5, 9.0);

varying vec3 v_world_pos;
varying float v_ax;

float hash31(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_ax = clamp(VERTEX.y / max(cone_length, 1.0), 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	// Smooth volumetric cone edge dissolution (ZERO harsh geometric outline!)
	float edge_fade = pow(ndv, fresnel_pow);

	// Smooth emitter start, inverse-distance sky dissipation, and intense projector nozzle flare
	float start_fade = smoothstep(0.0, 0.032, v_ax);
	float sky_fade = pow(max(0.0, 1.0 - v_ax), 1.72) * smoothstep(1.0, 0.68, v_ax);
	float nozzle_hot = exp(-v_ax * 15.0) * 0.92;
	float axial_fall = (sky_fade + nozzle_hot) * start_fade;

	// World-grounded blowing alpine blizzard snow-mist catching the sweeping spotlight shaft
	vec3 mist_p = (v_world_pos - wind_vel * TIME) * 0.011 + vec3(seed_phase);
	float m1 = vnoise3(mist_p);
	float m2 = vnoise3(mist_p * 2.35 + vec3(4.1, -2.2, 1.7));
	float snow_mist = 0.62 + 0.38 * (m1 * 0.65 + m2 * 0.35);

	// Smooth camera proximity fade so flying directly through light cones never pops
	float cam_fade = smoothstep(20.0, 88.0, length(CAMERA_POSITION_WORLD - v_world_pos));

	float alpha = edge_fade * axial_fall * snow_mist * cam_fade * intensity;
	if (alpha < 0.002) {
		discard;
	}
	float core_w = clamp(pow(ndv, 1.5) * (1.0 - v_ax * 0.55) + nozzle_hot * 0.55, 0.0, 0.95);
	vec3 col = mix(beam_col, core_col, core_w);
	ALBEDO = col * alpha * 1.85;
	ALPHA = clamp(alpha, 0.0, 0.88);
}
"""

# 7. Thermal Oscillator Rising Heat-Exhaust Plume & Collector Updraft Shader
const THERMAL_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 base_col : source_color = vec3(1.00, 0.42, 0.08);
uniform vec3 hot_col : source_color = vec3(1.00, 0.88, 0.52);
uniform float plume_height = 210.0;
uniform float intensity = 1.65;
uniform float rise_speed = 0.65;
uniform float fresnel_pow = 2.05;
uniform float seed_phase = 0.0;

varying vec3 v_local_pos;
varying vec3 v_world_pos;
varying float v_ax;

float hash31(vec3 p) {
	p = fract(p * vec3(443.897, 441.423, 437.195));
	p += dot(p, p.yzx + 19.19);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = hash31(i + vec3(0.0, 0.0, 0.0));
	float n100 = hash31(i + vec3(1.0, 0.0, 0.0));
	float n010 = hash31(i + vec3(0.0, 1.0, 0.0));
	float n110 = hash31(i + vec3(1.0, 1.0, 0.0));
	float n001 = hash31(i + vec3(0.0, 0.0, 1.0));
	float n101 = hash31(i + vec3(1.0, 0.0, 1.0));
	float n011 = hash31(i + vec3(0.0, 1.0, 1.0));
	float n111 = hash31(i + vec3(1.0, 1.0, 1.0));
	float nx00 = mix(n000, n100, f.x);
	float nx10 = mix(n010, n110, f.x);
	float nx01 = mix(n001, n101, f.x);
	float nx11 = mix(n011, n111, f.x);
	float nxy0 = mix(nx00, nx10, f.y);
	float nxy1 = mix(nx01, nx11, f.y);
	return mix(nxy0, nxy1, f.z);
}

void vertex() {
	v_local_pos = VERTEX;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_ax = clamp(VERTEX.y / max(plume_height, 1.0), 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_fade = pow(ndv, fresnel_pow);
	float ang = atan(v_local_pos.x, v_local_pos.z + 0.0001);

	// Rising turbulent convective heat plumes (-TIME moves UPWARD out of vent bay)
	float t = TIME * rise_speed + seed_phase * 3.1;
	vec3 cp1 = vec3(cos(ang + v_ax * 2.2) * 1.9, sin(ang + v_ax * 2.2) * 1.9, v_ax * 5.2 - t * 2.1);
	vec3 cp2 = vec3(cos(ang * 2.0 - t * 0.4) * 3.4, sin(ang * 2.0 - t * 0.4) * 3.4, v_ax * 11.0 - t * 3.8);
	float n1 = vnoise3(cp1);
	float n2 = vnoise3(cp2);
	float billow = 0.45 + 0.55 * (n1 * 0.64 + n2 * 0.36);

	// Hot vent throat at bottom fading smoothly into rising alpine thermal haze
	float base_fade = smoothstep(0.0, 0.07, v_ax);
	float top_fade = pow(max(0.0, 1.0 - v_ax), 1.55) * smoothstep(1.0, 0.62, v_ax);
	float throat = exp(-v_ax * 7.5) * 0.85;
	float cam_fade = smoothstep(16.0, 72.0, length(CAMERA_POSITION_WORLD - v_world_pos));

	float e = edge_fade * (top_fade + throat) * base_fade * billow * cam_fade * intensity;
	if (e < 0.003) {
		discard;
	}
	vec3 col = mix(base_col, hot_col, clamp(throat * 0.95 + pow(edge_fade, 1.8) * (1.0 - v_ax) * 0.55, 0.0, 0.95));
	ALBEDO = col * e;
	ALPHA = clamp(e * 0.72, 0.0, 0.90);
}
"""

# 8. Radial Emitter Lens Flare & Vent Mouth Glow Disc Shader
const RADIAL_FLARE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glow_col : source_color = vec3(1.00, 0.46, 0.12);
uniform vec3 core_col : source_color = vec3(1.00, 0.96, 0.84);
uniform float intensity = 1.8;
uniform float shimmer_speed = 2.4;
uniform float billboard_mode = 1.0;

void vertex() {
	if (billboard_mode > 0.5) {
		vec3 inst_pos = MODEL_MATRIX[3].xyz;
		float sx = length(MODEL_MATRIX[0].xyz);
		float sy = length(MODEL_MATRIX[1].xyz);
		vec3 right_w = INV_VIEW_MATRIX[0].xyz;
		vec3 up_w = INV_VIEW_MATRIX[1].xyz;
		vec3 back_w = INV_VIEW_MATRIX[2].xyz;
		mat4 bm = mat4(
			vec4(right_w * sx, 0.0),
			vec4(up_w * sy, 0.0),
			vec4(back_w, 0.0),
			vec4(inst_pos, 1.0)
		);
		MODELVIEW_MATRIX = VIEW_MATRIX * bm;
	}
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}
	float halo = pow(max(0.0, 1.0 - r2), 2.6);
	float core = exp(-r2 * 8.5);
	float streak = exp(-abs(p.y) * 14.0) * pow(max(0.0, 1.0 - abs(p.x)), 2.0) * 0.35 * billboard_mode;
	float shim = 0.88 + 0.12 * sin(TIME * shimmer_speed + p.x * 4.0 - p.y * 3.0);
	float e = (halo * 0.72 + core * 1.05 + streak) * shim * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(glow_col, core_col, clamp(core * 1.05, 0.0, 0.96));
	ALBEDO = col * e;
	ALPHA = clamp(e, 0.0, 0.95);
}
"""

# 9. GPU-Animated Incandescent Ember Sparks & Windblown Alpine Snow Spindrift MultiMesh Shader
const EMBER_SNOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 col_primary : source_color = vec3(1.00, 0.44, 0.08);
uniform vec3 col_hot : source_color = vec3(1.00, 0.94, 0.72);
uniform vec3 box_half_extents = vec3(280.0, 180.0, 220.0);
uniform vec3 drift_vel = vec3(16.0, 26.0, 8.0);
uniform float particle_size = 2.6;
uniform float intensity = 1.9;
uniform float speed_scale = 1.0;
uniform float particle_mode = 0.0;

varying float v_alpha;
varying float v_heat;

void vertex() {
	// INSTANCE_CUSTOM: xyz = normalized seed [0..1], w = phase/size factor [0..1]
	vec3 seed = INSTANCE_CUSTOM.xyz;
	float p_seed = INSTANCE_CUSTOM.w;
	float spd = (0.68 + 0.64 * p_seed) * speed_scale;
	float t = TIME * spd;

	vec3 full_box = max(box_half_extents * 2.0, vec3(1.0));
	vec3 norm_vel = drift_vel / full_box;
	vec3 uvw = fract(seed + norm_vel * t);

	vec3 local_pos = (uvw - vec3(0.5)) * full_box;
	// Organic curling turbulence for embers & windblown snow gusts
	float ph = p_seed * 6.2831853 + seed.x * 13.7 + seed.z * 9.3;
	float curl_amp = (particle_mode < 0.5) ? 18.0 : 12.0;
	local_pos.x += sin(TIME * (1.1 + p_seed * 0.9) + ph + uvw.y * 6.283) * curl_amp;
	local_pos.z += cos(TIME * (0.9 + p_seed * 0.8) + ph * 1.3 + uvw.y * 5.0) * curl_amp;
	if (particle_mode >= 0.5) {
		local_pos.y += sin(TIME * 0.85 + ph) * 8.0;
	}

	// Seamless edge-of-volume fade so particles never pop in or out
	float fy = smoothstep(0.0, 0.14, uvw.y) * smoothstep(1.0, 0.76, uvw.y);
	float fx = smoothstep(0.0, 0.12, uvw.x) * smoothstep(1.0, 0.88, uvw.x);
	float fz = smoothstep(0.0, 0.12, uvw.z) * smoothstep(1.0, 0.88, uvw.z);
	float twinkle = 0.65 + 0.35 * sin(TIME * (4.2 + p_seed * 6.5) + ph * 2.1);

	vec3 world_center = (MODEL_MATRIX * vec4(local_pos, 1.0)).xyz;
	float cam_d = length(CAMERA_POSITION_WORLD - world_center);
	float cam_fade = smoothstep(8.0, 34.0, cam_d) * smoothstep(2600.0, 1450.0, cam_d);

	v_alpha = fx * fy * fz * twinkle * cam_fade;
	v_heat = clamp(0.35 + 0.65 * fract(seed.y * 7.13 + p_seed * 2.3), 0.0, 1.0);

	// Distance-adaptive camera-facing billboard so sparks remain crisp across canyon flight ranges
	float base_s = particle_size * (0.65 + 0.75 * p_seed);
	float dist_boost = clamp(cam_d * 0.0022, base_s, base_s * 3.4);
	float eff_s = mix(base_s, dist_boost, smoothstep(180.0, 1600.0, cam_d));
	float stretch_y = (particle_mode < 0.5) ? 1.55 : 1.0;

	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	mat4 bm = mat4(
		vec4(right_w * eff_s, 0.0),
		vec4(up_w * eff_s * stretch_y, 0.0),
		vec4(back_w, 0.0),
		vec4(world_center, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	if (v_alpha < 0.005) {
		discard;
	}
	vec2 p = UV * 2.0 - vec2(1.0);
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}
	float soft = pow(max(0.0, 1.0 - r2), 2.2);
	float hot = exp(-r2 * 7.5);
	float e = (soft * 0.70 + hot * 0.95) * v_alpha * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(col_primary, col_hot, clamp(hot * 0.92 + v_heat * 0.25, 0.0, 1.0));
	ALBEDO = col * e;
	ALPHA = clamp(e, 0.0, 0.95);
}
"""

var _initialized: bool = false
var _is_mobile: bool = false
var _surface_root: Node3D = null
var _vfx_root: Node3D = null
var _owns_separate_root: bool = false

var _pit_pos: Vector3 = Vector3(0.0, -110.0, -1520.0)
var _sky_dir: Vector3 = DEFAULT_SKY_DIR.normalized()
var _osc_pos: Vector3 = Vector3(0.0, -120.0, -640.0)
var _rally_pos: Vector3 = Vector3(0.0, -78.0, 120.0)

var _drain_t: float = 0.14
var _elapsed: float = 0.0

# Cached shader materials and dynamic targets
var _core_mat: ShaderMaterial = null
var _helix_mat: ShaderMaterial = null
var _corona_mat: ShaderMaterial = null
var _vortex_mat: ShaderMaterial = null
var _pit_updraft_mat: ShaderMaterial = null
var _pit_light: OmniLight3D = null

var _ring_entries: Array[Dictionary] = []
var _searchlights: Array[Dictionary] = []
var _vent_bays: Array[Dictionary] = []

var _osc_ember_mat: ShaderMaterial = null
var _pit_ember_mat: ShaderMaterial = null
var _snow_spark_mat: ShaderMaterial = null

# Base intensities managed by set_drain_t() and modulated gently by update_fx()
var _core_base_i: float = 5.4
var _helix_base_i: float = 4.2
var _corona_base_i: float = 1.2
var _vortex_base_i: float = 3.4
var _pit_light_base_e: float = 28.0
var _ring_base_i: float = 1.8
var _ring_speed: float = 0.13
var _sl_base_i: float = 0.44


func _ready() -> void:
	# Driven explicitly via update_fx(dt) so callers control pause/timescale cleanly.
	set_process(false)


func _exit_tree() -> void:
	if _owns_separate_root and _vfx_root != null and is_instance_valid(_vfx_root):
		_vfx_root.queue_free()
	_vfx_root = null
	_owns_separate_root = false


func is_initialized() -> bool:
	return _initialized


func get_drain_t() -> float:
	return _drain_t


func setup(
	surface_root: Node3D,
	pit_pos: Vector3,
	sky_dir: Vector3,
	osc_pos: Vector3,
	rally_pos: Vector3
) -> void:
	_cleanup_previous()

	_surface_root = surface_root
	_pit_pos = pit_pos
	_sky_dir = sky_dir.normalized() if sky_dir.length_squared() > 0.0001 else DEFAULT_SKY_DIR.normalized()
	_osc_pos = osc_pos
	_rally_pos = rally_pos
	_elapsed = 0.0

	if _surface_root != null:
		if get_parent() == null:
			if name.is_empty():
				name = "StarkillerVFX"
			_surface_root.add_child(self)
			_vfx_root = self
			_owns_separate_root = false
		elif get_parent() == _surface_root:
			_vfx_root = self
			_owns_separate_root = false
		else:
			var container := Node3D.new()
			container.name = "StarkillerVFXRoot"
			_surface_root.add_child(container)
			_vfx_root = container
			_owns_separate_root = true
	else:
		_vfx_root = self
		_owns_separate_root = false

	_is_mobile = _detect_mobile_gfx()

	_build_solar_drain_conduit()
	_build_first_order_searchlights()
	_build_oscillator_thermal_plumes()
	_build_ember_and_snow_fields()

	_initialized = true
	set_drain_t(0.14)
	update_fx(0.001)


func set_drain_t(drain_t: float) -> void:
	_drain_t = clampf(drain_t, 0.0, 1.0)
	if not _initialized:
		return

	var t: float = _drain_t
	var twi_k: float = clampf(t * 2.0, 0.0, 1.0)
	var ngt_k: float = clampf((t - 0.45) / 0.55, 0.0, 1.0)

	# 1. Triple-Layer Helical Solar-Drain Plasma Conduit
	_core_base_i = lerpf(4.8, 12.8, t)
	if _core_mat != null:
		_core_mat.set_shader_parameter("intensity", _core_base_i)
		_core_mat.set_shader_parameter("core_col", Color(1.0, 0.98, 0.88).lerp(Color(1.0, 0.90, 0.70), t * 0.45))
		_core_mat.set_shader_parameter("edge_col", Color(1.0, 0.56, 0.14).lerp(Color(1.0, 0.22, 0.05), t))
		_core_mat.set_shader_parameter("flow_speed", lerpf(0.62, 1.68, t))
		_core_mat.set_shader_parameter("drain_t", t)

	_helix_base_i = lerpf(3.4, 9.4, t)
	if _helix_mat != null:
		var fil_col: Color = Color(1.0, 0.38, 0.09).lerp(Color(1.0, 0.16, 0.04), twi_k).lerp(Color(1.0, 0.07, 0.025), ngt_k)
		var hot_col: Color = Color(1.0, 0.84, 0.42).lerp(Color(1.0, 0.62, 0.22), t * 0.62)
		var vein_col: Color = Color(0.22, 0.036, 0.012).lerp(Color(0.07, 0.008, 0.004), t)
		_helix_mat.set_shader_parameter("intensity", _helix_base_i)
		_helix_mat.set_shader_parameter("filament_col", fil_col)
		_helix_mat.set_shader_parameter("hot_col", hot_col)
		_helix_mat.set_shader_parameter("vein_col", vein_col)
		_helix_mat.set_shader_parameter("flow_speed", lerpf(0.46, 1.38, t))
		_helix_mat.set_shader_parameter("spin_speed", lerpf(0.38, 1.28, t))
		_helix_mat.set_shader_parameter("displacement_amp", lerpf(6.5, 16.5, t))
		_helix_mat.set_shader_parameter("drain_t", t)

	_corona_base_i = lerpf(0.95, 2.95, t)
	if _corona_mat != null:
		_corona_mat.set_shader_parameter("intensity", _corona_base_i)
		_corona_mat.set_shader_parameter("corona_col", Color(1.0, 0.42, 0.12).lerp(Color(1.0, 0.12, 0.04), t))
		_corona_mat.set_shader_parameter("scatter_col", Color(1.0, 0.72, 0.34).lerp(Color(1.0, 0.32, 0.10), t))
		_corona_mat.set_shader_parameter("flow_speed", lerpf(0.32, 0.90, t))
		_corona_mat.set_shader_parameter("drain_t", t)

	# 2. 6 Pulsing Plasma Intake Shock Rings
	_ring_base_i = lerpf(0.85, 2.35, t)
	_ring_speed = lerpf(0.085, 0.22, t)
	var ring_c: Color = Color(1.0, 0.46, 0.12).lerp(Color(1.0, 0.12, 0.04), t)
	var ring_core_c: Color = Color(1.0, 0.92, 0.72).lerp(Color(1.0, 0.74, 0.40), t * 0.45)
	for re in _ring_entries:
		var rmat: ShaderMaterial = re["mat"] as ShaderMaterial
		if rmat != null:
			rmat.set_shader_parameter("ring_col", ring_c)
			rmat.set_shader_parameter("core_col", ring_core_c)
			rmat.set_shader_parameter("intensity", _ring_base_i)

	# 3. Collector Pit Vortex Caldera & Updraft
	_vortex_base_i = lerpf(1.85, 4.85, t)
	if _vortex_mat != null:
		_vortex_mat.set_shader_parameter("intensity", _vortex_base_i)
		_vortex_mat.set_shader_parameter("plasma_col", Color(1.0, 0.36, 0.08).lerp(Color(1.0, 0.12, 0.03), t))
		_vortex_mat.set_shader_parameter("hot_col", Color(1.0, 0.96, 0.80).lerp(Color(1.0, 0.84, 0.56), t * 0.45))
		_vortex_mat.set_shader_parameter("swirl_speed", lerpf(0.45, 1.42, t))
		_vortex_mat.set_shader_parameter("drain_t", t)

	if _pit_updraft_mat != null:
		_pit_updraft_mat.set_shader_parameter("intensity", lerpf(0.85, 2.55, t))
		_pit_updraft_mat.set_shader_parameter("base_col", Color(1.0, 0.38, 0.09).lerp(Color(1.0, 0.14, 0.04), t))
		_pit_updraft_mat.set_shader_parameter("rise_speed", lerpf(0.42, 1.18, t))

	_pit_light_base_e = lerpf(24.0, 84.0, t)
	if _pit_light != null and is_instance_valid(_pit_light):
		_pit_light.light_energy = _pit_light_base_e
		_pit_light.light_color = Color(1.0, 0.36, 0.10).lerp(Color(1.0, 0.12, 0.04), t)

	# 4. Sweeping First Order Searchlights (pale icy white -> First Order crimson warning beacons)
	var sl_day_beam := Color(0.76, 0.88, 1.00)
	var sl_twi_beam := Color(1.00, 0.38, 0.24)
	var sl_ngt_beam := Color(1.00, 0.08, 0.05)
	var sl_beam_col: Color = sl_day_beam.lerp(sl_twi_beam, twi_k).lerp(sl_ngt_beam, ngt_k)

	var sl_day_core := Color(0.96, 0.99, 1.00)
	var sl_twi_core := Color(1.00, 0.84, 0.72)
	var sl_ngt_core := Color(1.00, 0.58, 0.44)
	var sl_core_col: Color = sl_day_core.lerp(sl_twi_core, twi_k).lerp(sl_ngt_core, ngt_k)

	_sl_base_i = lerpf(0.16, 0.74, twi_k)
	_sl_base_i = lerpf(_sl_base_i, 1.22, ngt_k)

	for sl in _searchlights:
		var cmat: ShaderMaterial = sl["cone_mat"] as ShaderMaterial
		var fmat: ShaderMaterial = sl["flare_mat"] as ShaderMaterial
		var scale_i: float = float(sl["i_mult"])
		if cmat != null:
			cmat.set_shader_parameter("beam_col", sl_beam_col)
			cmat.set_shader_parameter("core_col", sl_core_col)
			cmat.set_shader_parameter("intensity", _sl_base_i * scale_i)
		if fmat != null:
			fmat.set_shader_parameter("glow_col", sl_beam_col)
			fmat.set_shader_parameter("core_col", sl_core_col)
			fmat.set_shader_parameter("intensity", lerpf(0.85, 2.15, t) * scale_i)

	# 5. Thermal Oscillator Heat-Exhaust Plumes (3 Vent Bays)
	var vent_col: Color = Color(1.0, 0.46, 0.10).lerp(Color(1.0, 0.18, 0.04), t)
	var vent_hot: Color = Color(1.0, 0.90, 0.58).lerp(Color(1.0, 0.74, 0.34), t * 0.55)
	for vb in _vent_bays:
		var pmat: ShaderMaterial = vb["plume_mat"] as ShaderMaterial
		var hmat: ShaderMaterial = vb["haze_mat"] as ShaderMaterial
		var gmat: ShaderMaterial = vb["glow_mat"] as ShaderMaterial
		var v_mult: float = float(vb["v_mult"])
		vb["plume_base_i"] = lerpf(1.35, 3.85, t) * v_mult
		vb["haze_base_i"] = lerpf(0.55, 1.55, t) * v_mult
		vb["glow_base_i"] = lerpf(1.65, 4.45, t) * v_mult
		if pmat != null:
			pmat.set_shader_parameter("base_col", vent_col)
			pmat.set_shader_parameter("hot_col", vent_hot)
			pmat.set_shader_parameter("intensity", float(vb["plume_base_i"]))
			pmat.set_shader_parameter("rise_speed", lerpf(0.58, 1.48, t))
		if hmat != null:
			hmat.set_shader_parameter("base_col", vent_col.lerp(Color(0.85, 0.24, 0.08), 0.35))
			hmat.set_shader_parameter("hot_col", vent_col)
			hmat.set_shader_parameter("intensity", float(vb["haze_base_i"]))
			hmat.set_shader_parameter("rise_speed", lerpf(0.36, 0.96, t))
		if gmat != null:
			gmat.set_shader_parameter("glow_col", vent_col)
			gmat.set_shader_parameter("core_col", vent_hot)
			gmat.set_shader_parameter("intensity", float(vb["glow_base_i"]))

	# 6. Drifting Incandescent Embers & Alpine Snow Spindrift
	var ember_col: Color = Color(1.0, 0.44, 0.10).lerp(Color(1.0, 0.18, 0.04), t)
	if _osc_ember_mat != null:
		_osc_ember_mat.set_shader_parameter("col_primary", ember_col)
		_osc_ember_mat.set_shader_parameter("intensity", lerpf(1.45, 4.10, t))
		_osc_ember_mat.set_shader_parameter("speed_scale", lerpf(0.75, 1.85, t))
	if _pit_ember_mat != null:
		_pit_ember_mat.set_shader_parameter("col_primary", ember_col)
		_pit_ember_mat.set_shader_parameter("intensity", lerpf(1.75, 4.85, t))
		_pit_ember_mat.set_shader_parameter("speed_scale", lerpf(0.85, 2.15, t))
	if _snow_spark_mat != null:
		var sn_col: Color = Color(0.84, 0.92, 1.00).lerp(Color(0.90, 0.74, 0.70), twi_k).lerp(Color(0.72, 0.48, 0.56), ngt_k)
		_snow_spark_mat.set_shader_parameter("col_primary", sn_col)
		_snow_spark_mat.set_shader_parameter("col_hot", Color(0.98, 0.99, 1.00).lerp(Color(1.00, 0.80, 0.74), ngt_k * 0.65))
		_snow_spark_mat.set_shader_parameter("intensity", lerpf(0.85, 1.45, t))


func update_fx(dt: float) -> void:
	if not _initialized or dt <= 0.0:
		return
	var step_dt: float = minf(dt, 0.1)
	_elapsed += step_dt

	# 1. Organic multi-harmonic plasma surge flicker across solar beam & collector caldera
	var surge_freq: float = 1.45 + _drain_t * 2.25
	var surge_peak: float = pow(0.5 + 0.5 * sin(_elapsed * surge_freq), 4.0)
	var flicker: float = 1.0 + 0.065 * sin(_elapsed * 5.7) + 0.045 * sin(_elapsed * 13.3 + 1.2) + surge_peak * (0.10 + 0.14 * _drain_t)

	if _core_mat != null:
		_core_mat.set_shader_parameter("intensity", _core_base_i * flicker)
	if _helix_mat != null:
		_helix_mat.set_shader_parameter("intensity", _helix_base_i * (0.94 + 0.06 * flicker + surge_peak * 0.12))
	if _corona_mat != null:
		_corona_mat.set_shader_parameter("intensity", _corona_base_i * (0.92 + 0.08 * flicker))
	if _vortex_mat != null:
		_vortex_mat.set_shader_parameter("intensity", _vortex_base_i * (0.90 + 0.10 * flicker + surge_peak * 0.14))
	if _pit_light != null and is_instance_valid(_pit_light):
		_pit_light.light_energy = _pit_light_base_e * flicker

	# 2. Animate 6 plasma intake shock rings descending along sky_dir into the Collector Pit
	var beam_basis: Basis = _basis_for_y_axis(_sky_dir)
	for re in _ring_entries:
		var rnode: MeshInstance3D = re["node"] as MeshInstance3D
		var rmat: ShaderMaterial = re["mat"] as ShaderMaterial
		if rnode == null or not is_instance_valid(rnode):
			continue
		var base_phase: float = float(re["phase"])
		var spin_dir: float = float(re["spin_dir"])
		var frac: float = fposmod(base_phase - _elapsed * _ring_speed, 1.0)
		var alt: float = lerpf(RING_MIN_ALT, RING_MAX_ALT, frac)
		var pos: Vector3 = _pit_pos + _sky_dir * alt

		# Match solar-drain beam cone taper + dramatic intake aperture compression flare near pit mouth
		var beam_frac: float = clampf((alt + BEAM_PIT_EMBED) / BEAM_TOTAL_LENGTH, 0.0, 1.0)
		var base_r: float = lerpf(110.0, 185.0, beam_frac) + 12.0
		var intake_flare: float = 1.0
		if frac < 0.16:
			intake_flare += sin((frac / 0.16) * PI) * 0.22
		var r_scale: float = (base_r * intake_flare) / 100.0
		var y_scale: float = r_scale * lerpf(1.25, 0.78, clampf(frac * 2.0, 0.0, 1.0))

		var spin_ang: float = _elapsed * (0.55 + _drain_t * 0.95) * spin_dir + base_phase * TAU
		var rot_b: Basis = beam_basis.rotated(_sky_dir, spin_ang)
		rot_b = rot_b.scaled(Vector3(r_scale, y_scale, r_scale))
		rnode.transform = Transform3D(rot_b, pos)

		if rmat != null:
			var top_fade: float = clampf((1.0 - frac) / 0.16, 0.0, 1.0)
			var pit_fade: float = clampf(frac / 0.075, 0.0, 1.0)
			var compression_boost: float = 1.0 + exp(-frac * 7.5) * 0.72
			rmat.set_shader_parameter("ring_alpha", top_fade * pit_fade)
			rmat.set_shader_parameter("intensity", _ring_base_i * compression_boost * (0.92 + 0.08 * flicker))

	# 3. Sweep First Order Rally, Oscillator & Trench Atmospheric Searchlight Cones
	var sweep_mul: float = 1.0 + _drain_t * 0.52
	var alert_depth: float = clampf((_drain_t - 0.32) / 0.68, 0.0, 1.0)
	for sl in _searchlights:
		var pivot: Node3D = sl["pivot"] as Node3D
		if pivot == null or not is_instance_valid(pivot):
			continue
		var phase: float = float(sl["phase"])
		var base_az: float = float(sl["base_az"])
		var az_amp: float = float(sl["az_amp"])
		var az_spd: float = float(sl["az_spd"]) * sweep_mul
		var base_el: float = float(sl["base_el"])
		var el_amp: float = float(sl["el_amp"])
		var el_spd: float = float(sl["el_spd"]) * sweep_mul

		var az: float = base_az + sin(_elapsed * az_spd + phase) * az_amp
		var el: float = clampf(base_el + cos(_elapsed * el_spd + phase * 1.37) * el_amp, 0.56, 1.38)
		var dir: Vector3 = Vector3(cos(el) * sin(az), sin(el), cos(el) * cos(az)).normalized()
		pivot.transform = Transform3D(_basis_for_y_axis(dir), sl["pos"] as Vector3)

		if alert_depth > 0.01:
			var cmat: ShaderMaterial = sl["cone_mat"] as ShaderMaterial
			if cmat != null:
				var alert_pulse: float = 1.0 + alert_depth * 0.22 * sin(_elapsed * 3.8 + phase * 2.0)
				cmat.set_shader_parameter("intensity", _sl_base_i * float(sl["i_mult"]) * alert_pulse)

	# 4. Staggered thermal breathing on the 3 Oscillator Vent Bays
	for vb in _vent_bays:
		var phase: float = float(vb["phase"])
		var pulse: float = 1.0 + 0.11 * sin(_elapsed * (2.3 + phase * 0.35) + phase * 2.1) + 0.05 * sin(_elapsed * 8.4 + phase)
		var pmat: ShaderMaterial = vb["plume_mat"] as ShaderMaterial
		var gmat: ShaderMaterial = vb["glow_mat"] as ShaderMaterial
		if pmat != null:
			pmat.set_shader_parameter("intensity", float(vb["plume_base_i"]) * pulse)
		if gmat != null:
			gmat.set_shader_parameter("intensity", float(vb["glow_base_i"]) * (0.90 + 0.14 * pulse))


func _cleanup_previous() -> void:
	if _vfx_root != null and is_instance_valid(_vfx_root):
		if _owns_separate_root:
			_vfx_root.queue_free()
		else:
			for ch in _vfx_root.get_children():
				ch.queue_free()
	_vfx_root = null
	_owns_separate_root = false
	_core_mat = null
	_helix_mat = null
	_corona_mat = null
	_vortex_mat = null
	_pit_updraft_mat = null
	_pit_light = null
	_ring_entries.clear()
	_searchlights.clear()
	_vent_bays.clear()
	_osc_ember_mat = null
	_pit_ember_mat = null
	_snow_spark_mat = null
	_initialized = false


func _detect_mobile_gfx() -> bool:
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var st: SceneTree = ml as SceneTree
		if st.root != null:
			var cfx: Node = st.root.get_node_or_null("CinemaFX")
			if cfx != null and cfx.has_method("is_mobile_gfx"):
				return bool(cfx.call("is_mobile_gfx"))
	var os_name: String = OS.get_name()
	return os_name == "Android" or os_name == "iOS"


static func _basis_for_y_axis(y_dir: Vector3) -> Basis:
	var y_ax: Vector3 = y_dir.normalized()
	if y_ax.length_squared() < 0.0001:
		y_ax = Vector3.UP
	var ref_v: Vector3 = Vector3.UP if absf(y_ax.y) < 0.94 else Vector3.RIGHT
	var x_ax: Vector3 = ref_v.cross(y_ax).normalized()
	var z_ax: Vector3 = x_ax.cross(y_ax).normalized()
	return Basis(x_ax, y_ax, z_ax)


static func _orient_cylinder_segment(mi: MeshInstance3D, p0: Vector3, p1: Vector3) -> void:
	var diff: Vector3 = p1 - p0
	if diff.length_squared() < 0.0001:
		return
	mi.transform = Transform3D(_basis_for_y_axis(diff.normalized()), (p0 + p1) * 0.5)


func _build_solar_drain_conduit() -> void:
	var conduit := Node3D.new()
	conduit.name = "SolarDrainConduit"
	_vfx_root.add_child(conduit)

	var p_base: Vector3 = _pit_pos - _sky_dir * BEAM_PIT_EMBED
	var p_top: Vector3 = p_base + _sky_dir * BEAM_TOTAL_LENGTH

	var core_segs: int = 28 if _is_mobile else 40
	var helix_segs: int = 32 if _is_mobile else 48
	var helix_rings: int = 16 if _is_mobile else 24

	# Layer 1: Inner Incandescent Fusion Core Column (38m -> 64m taper)
	var core_sh := Shader.new()
	core_sh.code = SOLAR_CORE_SHADER
	_core_mat = ShaderMaterial.new()
	_core_mat.shader = core_sh
	_core_mat.render_priority = 0
	_core_mat.set_shader_parameter("beam_height", BEAM_TOTAL_LENGTH)

	var core_mesh := CylinderMesh.new()
	core_mesh.bottom_radius = 38.0
	core_mesh.top_radius = 64.0
	core_mesh.height = BEAM_TOTAL_LENGTH
	core_mesh.radial_segments = core_segs
	core_mesh.rings = 16
	core_mesh.cap_top = false
	core_mesh.cap_bottom = false

	var core_mi := MeshInstance3D.new()
	core_mi.name = "SolarBeamCore"
	core_mi.mesh = core_mesh
	core_mi.material_override = _core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	conduit.add_child(core_mi)
	_orient_cylinder_segment(core_mi, p_base, p_top)

	# Layer 2: Mid Helical Solar Filament Sheath (110m -> 185m taper)
	var helix_sh := Shader.new()
	helix_sh.code = SOLAR_HELIX_SHADER
	_helix_mat = ShaderMaterial.new()
	_helix_mat.shader = helix_sh
	_helix_mat.render_priority = 1
	_helix_mat.set_shader_parameter("beam_height", BEAM_TOTAL_LENGTH)

	var helix_mesh := CylinderMesh.new()
	helix_mesh.bottom_radius = 110.0
	helix_mesh.top_radius = 185.0
	helix_mesh.height = BEAM_TOTAL_LENGTH
	helix_mesh.radial_segments = helix_segs
	helix_mesh.rings = helix_rings
	helix_mesh.cap_top = false
	helix_mesh.cap_bottom = false

	var helix_mi := MeshInstance3D.new()
	helix_mi.name = "SolarBeamHelixSheath"
	helix_mi.mesh = helix_mesh
	helix_mi.material_override = _helix_mat
	helix_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	conduit.add_child(helix_mi)
	_orient_cylinder_segment(helix_mi, p_base, p_top)

	# Layer 3: Outer Thermal Corona Atmospheric Scattering Shroud (180m -> 295m taper)
	var corona_sh := Shader.new()
	corona_sh.code = SOLAR_CORONA_SHADER
	_corona_mat = ShaderMaterial.new()
	_corona_mat.shader = corona_sh
	_corona_mat.render_priority = 2
	_corona_mat.set_shader_parameter("beam_height", BEAM_TOTAL_LENGTH)

	var corona_mesh := CylinderMesh.new()
	corona_mesh.bottom_radius = 180.0
	corona_mesh.top_radius = 295.0
	corona_mesh.height = BEAM_TOTAL_LENGTH
	corona_mesh.radial_segments = core_segs
	corona_mesh.rings = 14
	corona_mesh.cap_top = false
	corona_mesh.cap_bottom = false

	var corona_mi := MeshInstance3D.new()
	corona_mi.name = "SolarBeamCorona"
	corona_mi.mesh = corona_mesh
	corona_mi.material_override = _corona_mat
	corona_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	conduit.add_child(corona_mi)
	_orient_cylinder_segment(corona_mi, p_base, p_top)

	# 6 Animated Pulsing Plasma Intake Shock Rings descending into the Collector Pit
	var rings_root := Node3D.new()
	rings_root.name = "SolarIntakeRings"
	conduit.add_child(rings_root)

	var ring_sh := Shader.new()
	ring_sh.code = SHOCK_RING_SHADER
	var ring_mesh: ArrayMesh = _build_shock_ring_mesh(100.0, 14.0, 32 if _is_mobile else 48, 12 if _is_mobile else 16)
	for i in range(RING_COUNT):
		var rmat := ShaderMaterial.new()
		rmat.shader = ring_sh
		rmat.render_priority = 3
		rmat.set_shader_parameter("ring_phase", float(i) / float(RING_COUNT))

		var rmi := MeshInstance3D.new()
		rmi.name = "SolarIntakeRing_%d" % i
		rmi.mesh = ring_mesh
		rmi.material_override = rmat
		rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rings_root.add_child(rmi)
		_ring_entries.append({
			"node": rmi,
			"mat": rmat,
			"phase": float(i) / float(RING_COUNT),
			"spin_dir": 1.0 if (i % 2 == 0) else -1.0,
		})

	# Collector Pit Boiling Solar-Plasma Vortex Disc deep inside the caldera (pit_pos + Vector3(0, -18, 0))
	var vortex_sh := Shader.new()
	vortex_sh.code = PIT_VORTEX_SHADER
	_vortex_mat = ShaderMaterial.new()
	_vortex_mat.shader = vortex_sh
	_vortex_mat.render_priority = 0

	var vortex_mi := MeshInstance3D.new()
	vortex_mi.name = "CollectorPitVortex"
	vortex_mi.mesh = _build_vortex_disc_mesh(224.0, 32 if _is_mobile else 48, 8 if _is_mobile else 12, 16.0)
	vortex_mi.material_override = _vortex_mat
	vortex_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vortex_mi.position = _pit_pos + Vector3(0.0, -18.0, 0.0)
	conduit.add_child(vortex_mi)

	# Fiery Updraft Corona Collar rising out of the Collector Pit caldera rim
	var updraft_sh := Shader.new()
	updraft_sh.code = THERMAL_PLUME_SHADER
	_pit_updraft_mat = ShaderMaterial.new()
	_pit_updraft_mat.shader = updraft_sh
	_pit_updraft_mat.render_priority = 2
	_pit_updraft_mat.set_shader_parameter("plume_height", 165.0)
	_pit_updraft_mat.set_shader_parameter("fresnel_pow", 2.25)
	_pit_updraft_mat.set_shader_parameter("seed_phase", 7.3)

	var updraft_mi := MeshInstance3D.new()
	updraft_mi.name = "CollectorPitUpdraft"
	updraft_mi.mesh = _build_open_cone_mesh(138.0, 245.0, 165.0, 28 if _is_mobile else 40, 10)
	updraft_mi.material_override = _pit_updraft_mat
	updraft_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	updraft_mi.position = _pit_pos + Vector3(0.0, -16.0, 0.0)
	conduit.add_child(updraft_mi)

	# Focused Caldera OmniLight (tight range so distant alpine snow stays crisp blue-white)
	_pit_light = OmniLight3D.new()
	_pit_light.name = "CollectorPitOmniLight"
	_pit_light.light_color = Color(1.0, 0.34, 0.10)
	_pit_light.light_energy = 28.0
	_pit_light.omni_range = 780.0
	_pit_light.light_volumetric_fog_energy = 1.25
	_pit_light.shadow_enabled = false
	_pit_light.position = _pit_pos + Vector3(0.0, 44.0, 0.0)
	conduit.add_child(_pit_light)


func _build_first_order_searchlights() -> void:
	var sl_root := Node3D.new()
	sl_root.name = "FirstOrderSearchlights"
	_vfx_root.add_child(sl_root)

	var cone_sh := Shader.new()
	cone_sh.code = SEARCHLIGHT_CONE_SHADER
	var flare_sh := Shader.new()
	flare_sh.code = RADIAL_FLARE_SHADER

	var flare_quad := QuadMesh.new()
	flare_quad.size = Vector2(14.0, 14.0)

	var wind_vec: Vector3 = ALPINE_WIND_DIR.normalized() * 20.0 + Vector3(0.0, -3.5, 0.0)
	var segs: int = 24 if _is_mobile else 32
	var rings: int = 8 if _is_mobile else 12

	# Curated First Order searchlight battery: Rally Platform, Thermal Oscillator & Trench Bastions
	var specs: Array[Dictionary] = [
		# Rally Platform flanking ceremonial searchlights
		{
			"name": "Searchlight_Rally_0",
			"pos": _rally_pos + Vector3(-118.0, 18.0, -32.0),
			"len": 940.0, "r0": 3.4, "r1": 62.0,
			"az": 0.42, "az_amp": 0.58, "az_spd": 0.24,
			"el": 0.94, "el_amp": 0.18, "el_spd": 0.19,
			"phase": 0.3, "i_mult": 1.05, "mobile": true,
		},
		{
			"name": "Searchlight_Rally_1",
			"pos": _rally_pos + Vector3(118.0, 18.0, -32.0),
			"len": 940.0, "r0": 3.4, "r1": 62.0,
			"az": -0.42, "az_amp": 0.58, "az_spd": 0.22,
			"el": 0.96, "el_amp": 0.18, "el_spd": 0.17,
			"phase": 2.4, "i_mult": 1.05, "mobile": true,
		},
		{
			"name": "Searchlight_Rally_2",
			"pos": _rally_pos + Vector3(-156.0, 24.0, 56.0),
			"len": 880.0, "r0": 3.0, "r1": 56.0,
			"az": 0.88, "az_amp": 0.48, "az_spd": 0.19,
			"el": 1.02, "el_amp": 0.15, "el_spd": 0.23,
			"phase": 4.1, "i_mult": 0.92, "mobile": false,
		},
		{
			"name": "Searchlight_Rally_3",
			"pos": _rally_pos + Vector3(156.0, 24.0, 56.0),
			"len": 880.0, "r0": 3.0, "r1": 56.0,
			"az": -0.88, "az_amp": 0.48, "az_spd": 0.21,
			"el": 1.00, "el_amp": 0.16, "el_spd": 0.20,
			"phase": 5.3, "i_mult": 0.92, "mobile": false,
		},
		# Thermal Oscillator fortress parapet searchlights
		{
			"name": "Searchlight_Osc_0",
			"pos": _osc_pos + Vector3(-214.0, 102.0, 24.0),
			"len": 1060.0, "r0": 3.8, "r1": 74.0,
			"az": 0.52, "az_amp": 0.64, "az_spd": 0.27,
			"el": 0.88, "el_amp": 0.20, "el_spd": 0.21,
			"phase": 1.1, "i_mult": 1.15, "mobile": true,
		},
		{
			"name": "Searchlight_Osc_1",
			"pos": _osc_pos + Vector3(214.0, 102.0, 24.0),
			"len": 1060.0, "r0": 3.8, "r1": 74.0,
			"az": -0.52, "az_amp": 0.64, "az_spd": 0.25,
			"el": 0.90, "el_amp": 0.20, "el_spd": 0.18,
			"phase": 3.6, "i_mult": 1.15, "mobile": true,
		},
		{
			"name": "Searchlight_Osc_2",
			"pos": _osc_pos + Vector3(-96.0, 118.0, -34.0),
			"len": 980.0, "r0": 3.4, "r1": 64.0,
			"az": 2.68, "az_amp": 0.55, "az_spd": 0.23,
			"el": 0.98, "el_amp": 0.16, "el_spd": 0.24,
			"phase": 0.8, "i_mult": 1.00, "mobile": true,
		},
		{
			"name": "Searchlight_Osc_3",
			"pos": _osc_pos + Vector3(96.0, 118.0, -34.0),
			"len": 980.0, "r0": 3.4, "r1": 64.0,
			"az": -2.68, "az_amp": 0.55, "az_spd": 0.26,
			"el": 0.96, "el_amp": 0.17, "el_spd": 0.22,
			"phase": 4.9, "i_mult": 1.00, "mobile": true,
		},
		# Oscillator Trench Bastion cross-sweeping anti-air searchlights
		{
			"name": "Searchlight_Trench_0",
			"pos": _osc_pos + Vector3(-212.0, 82.0, 245.0),
			"len": 840.0, "r0": 3.1, "r1": 56.0,
			"az": 1.12, "az_amp": 0.62, "az_spd": 0.30,
			"el": 0.84, "el_amp": 0.22, "el_spd": 0.25,
			"phase": 1.9, "i_mult": 0.96, "mobile": true,
		},
		{
			"name": "Searchlight_Trench_1",
			"pos": _osc_pos + Vector3(212.0, 82.0, 245.0),
			"len": 840.0, "r0": 3.1, "r1": 56.0,
			"az": -1.12, "az_amp": 0.62, "az_spd": 0.28,
			"el": 0.86, "el_amp": 0.22, "el_spd": 0.23,
			"phase": 5.1, "i_mult": 0.96, "mobile": true,
		},
		{
			"name": "Searchlight_Trench_2",
			"pos": _osc_pos + Vector3(-214.0, 84.0, 515.0),
			"len": 800.0, "r0": 3.0, "r1": 54.0,
			"az": 1.24, "az_amp": 0.54, "az_spd": 0.24,
			"el": 0.90, "el_amp": 0.18, "el_spd": 0.20,
			"phase": 2.8, "i_mult": 0.88, "mobile": false,
		},
		{
			"name": "Searchlight_Trench_3",
			"pos": _osc_pos + Vector3(214.0, 84.0, 515.0),
			"len": 800.0, "r0": 3.0, "r1": 54.0,
			"az": -1.24, "az_amp": 0.54, "az_spd": 0.26,
			"el": 0.88, "el_amp": 0.18, "el_spd": 0.19,
			"phase": 0.5, "i_mult": 0.88, "mobile": false,
		},
	]

	for sp in specs:
		if _is_mobile and not bool(sp["mobile"]):
			continue
		var sl_name: String = str(sp["name"])
		var pos: Vector3 = sp["pos"] as Vector3
		var c_len: float = float(sp["len"])
		var r0: float = float(sp["r0"])
		var r1: float = float(sp["r1"])
		var phase: float = float(sp["phase"])

		var pivot := Node3D.new()
		pivot.name = sl_name
		pivot.position = pos
		sl_root.add_child(pivot)

		var cmat := ShaderMaterial.new()
		cmat.shader = cone_sh
		cmat.render_priority = 2
		cmat.set_shader_parameter("cone_length", c_len)
		cmat.set_shader_parameter("fresnel_pow", 2.35)
		cmat.set_shader_parameter("seed_phase", phase * 3.7)
		cmat.set_shader_parameter("wind_vel", wind_vec)

		var cone_mi := MeshInstance3D.new()
		cone_mi.name = "Cone"
		cone_mi.mesh = _build_open_cone_mesh(r0, r1, c_len, segs, rings)
		cone_mi.material_override = cmat
		cone_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		pivot.add_child(cone_mi)

		var fmat := ShaderMaterial.new()
		fmat.shader = flare_sh
		fmat.render_priority = 3
		fmat.set_shader_parameter("billboard_mode", 1.0)
		fmat.set_shader_parameter("shimmer_speed", 2.8 + phase * 0.4)

		var flare_mi := MeshInstance3D.new()
		flare_mi.name = "EmitterFlare"
		flare_mi.mesh = flare_quad
		flare_mi.material_override = fmat
		flare_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		flare_mi.position = Vector3(0.0, 2.5, 0.0)
		pivot.add_child(flare_mi)

		_searchlights.append({
			"pivot": pivot,
			"cone_mat": cmat,
			"flare_mat": fmat,
			"pos": pos,
			"base_az": float(sp["az"]),
			"az_amp": float(sp["az_amp"]),
			"az_spd": float(sp["az_spd"]),
			"base_el": float(sp["el"]),
			"el_amp": float(sp["el_amp"]),
			"el_spd": float(sp["el_spd"]),
			"phase": phase,
			"i_mult": float(sp["i_mult"]),
		})


func _build_oscillator_thermal_plumes() -> void:
	var plumes_root := Node3D.new()
	plumes_root.name = "OscillatorThermalPlumes"
	_vfx_root.add_child(plumes_root)

	var plume_sh := Shader.new()
	plume_sh.code = THERMAL_PLUME_SHADER
	var flare_sh := Shader.new()
	flare_sh.code = RADIAL_FLARE_SHADER

	var segs: int = 24 if _is_mobile else 32
	var rings: int = 10 if _is_mobile else 14
	var tilt_dir: Vector3 = Vector3(0.15, 0.985, 0.075).normalized()
	var tilt_basis: Basis = _basis_for_y_axis(tilt_dir)

	# 3 Thermal Oscillator Vent Bays (Port, Central Core, Starboard) aligned with Oscillator trenches
	var bay_specs: Array[Dictionary] = [
		{
			"bay_name": "OscillatorVentBay_0",
			"offset": Vector3(-152.0, 72.0, 30.0),
			"core_r0": 17.0, "core_r1": 38.0, "core_h": 185.0,
			"haze_r0": 28.0, "haze_r1": 82.0, "haze_h": 265.0,
			"glow_s": 44.0, "v_mult": 0.95, "phase": 0.4,
		},
		{
			"bay_name": "OscillatorVentBay_1",
			"offset": Vector3(0.0, 86.0, 5.0),
			"core_r0": 22.0, "core_r1": 48.0, "core_h": 238.0,
			"haze_r0": 36.0, "haze_r1": 102.0, "haze_h": 330.0,
			"glow_s": 58.0, "v_mult": 1.18, "phase": 1.9,
		},
		{
			"bay_name": "OscillatorVentBay_2",
			"offset": Vector3(152.0, 72.0, 30.0),
			"core_r0": 17.0, "core_r1": 38.0, "core_h": 185.0,
			"haze_r0": 28.0, "haze_r1": 82.0, "haze_h": 265.0,
			"glow_s": 44.0, "v_mult": 0.95, "phase": 3.4,
		},
	]

	for i in range(bay_specs.size()):
		var bs: Dictionary = bay_specs[i]
		var bay_node := Node3D.new()
		bay_node.name = str(bs["bay_name"])
		bay_node.position = _osc_pos + (bs["offset"] as Vector3)
		plumes_root.add_child(bay_node)

		var phase: float = float(bs["phase"])
		var core_h: float = float(bs["core_h"])
		var haze_h: float = float(bs["haze_h"])

		# Rising incandescent orange vent core column
		var pmat := ShaderMaterial.new()
		pmat.shader = plume_sh
		pmat.render_priority = 1
		pmat.set_shader_parameter("plume_height", core_h)
		pmat.set_shader_parameter("fresnel_pow", 1.95)
		pmat.set_shader_parameter("seed_phase", phase)

		var core_mi := MeshInstance3D.new()
		core_mi.name = "OscillatorVentCore_%d" % i
		core_mi.mesh = _build_open_cone_mesh(float(bs["core_r0"]), float(bs["core_r1"]), core_h, segs, rings)
		core_mi.material_override = pmat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		core_mi.transform = Transform3D(tilt_basis, Vector3.ZERO)
		bay_node.add_child(core_mi)

		# Wider thermal exhaust haze shroud
		var hmat := ShaderMaterial.new()
		hmat.shader = plume_sh
		hmat.render_priority = 2
		hmat.set_shader_parameter("plume_height", haze_h)
		hmat.set_shader_parameter("fresnel_pow", 2.45)
		hmat.set_shader_parameter("seed_phase", phase + 5.2)

		var haze_mi := MeshInstance3D.new()
		haze_mi.name = "OscillatorVentHaze_%d" % i
		haze_mi.mesh = _build_open_cone_mesh(float(bs["haze_r0"]), float(bs["haze_r1"]), haze_h, segs, rings)
		haze_mi.material_override = hmat
		haze_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		haze_mi.transform = Transform3D(tilt_basis, Vector3(0.0, -4.0, 0.0))
		bay_node.add_child(haze_mi)

		# Vent bay mouth incandescent throat flare
		var gmat := ShaderMaterial.new()
		gmat.shader = flare_sh
		gmat.render_priority = 2
		gmat.set_shader_parameter("billboard_mode", 1.0)
		gmat.set_shader_parameter("shimmer_speed", 3.6 + phase)

		var gquad := QuadMesh.new()
		var gs: float = float(bs["glow_s"])
		gquad.size = Vector2(gs, gs)

		var glow_mi := MeshInstance3D.new()
		glow_mi.name = "OscillatorVentGlow_%d" % i
		glow_mi.mesh = gquad
		glow_mi.material_override = gmat
		glow_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		glow_mi.position = Vector3(0.0, 10.0, 0.0)
		bay_node.add_child(glow_mi)

		_vent_bays.append({
			"node": bay_node,
			"plume_mat": pmat,
			"haze_mat": hmat,
			"glow_mat": gmat,
			"v_mult": float(bs["v_mult"]),
			"phase": phase,
			"plume_base_i": 1.5,
			"haze_base_i": 0.6,
			"glow_base_i": 1.8,
		})


func _build_ember_and_snow_fields() -> void:
	var fields_root := Node3D.new()
	fields_root.name = "AlpineEmberSnowFields"
	_vfx_root.add_child(fields_root)

	var part_sh := Shader.new()
	part_sh.code = EMBER_SNOW_SHADER
	var wind_n: Vector3 = ALPINE_WIND_DIR.normalized()

	# 1. Rising incandescent embers around the 3 Thermal Oscillator Vent Bays
	var osc_count: int = 180 if _is_mobile else 360
	var osc_ext := Vector3(280.0, 170.0, 190.0)
	_osc_ember_mat = ShaderMaterial.new()
	_osc_ember_mat.shader = part_sh
	_osc_ember_mat.render_priority = 3
	_osc_ember_mat.set_shader_parameter("col_primary", Color(1.0, 0.44, 0.08))
	_osc_ember_mat.set_shader_parameter("col_hot", Color(1.0, 0.94, 0.74))
	_osc_ember_mat.set_shader_parameter("box_half_extents", osc_ext)
	_osc_ember_mat.set_shader_parameter("drift_vel", wind_n * 22.0 + Vector3(0.0, 32.0, 0.0))
	_osc_ember_mat.set_shader_parameter("particle_size", 2.4)
	_osc_ember_mat.set_shader_parameter("particle_mode", 0.0)

	var osc_mmi: MultiMeshInstance3D = _make_gpu_particle_field(
		"OscillatorEmberField",
		_osc_pos + Vector3(0.0, 185.0, 10.0),
		osc_ext,
		osc_count,
		_osc_ember_mat,
		201501
	)
	fields_root.add_child(osc_mmi)

	# 2. Superheated solar embers & cinders churning above the Collector Pit caldera
	var pit_count: int = 200 if _is_mobile else 420
	var pit_ext := Vector3(340.0, 260.0, 340.0)
	_pit_ember_mat = ShaderMaterial.new()
	_pit_ember_mat.shader = part_sh
	_pit_ember_mat.render_priority = 3
	_pit_ember_mat.set_shader_parameter("col_primary", Color(1.0, 0.36, 0.06))
	_pit_ember_mat.set_shader_parameter("col_hot", Color(1.0, 0.96, 0.78))
	_pit_ember_mat.set_shader_parameter("box_half_extents", pit_ext)
	_pit_ember_mat.set_shader_parameter("drift_vel", wind_n * 18.0 + Vector3(0.0, 44.0, 0.0))
	_pit_ember_mat.set_shader_parameter("particle_size", 3.2)
	_pit_ember_mat.set_shader_parameter("particle_mode", 0.0)

	var pit_mmi: MultiMeshInstance3D = _make_gpu_particle_field(
		"CollectorPitEmberField",
		_pit_pos + Vector3(0.0, 190.0, 0.0),
		pit_ext,
		pit_count,
		_pit_ember_mat,
		201502
	)
	fields_root.add_child(pit_mmi)

	# 3. Windblown glittering alpine snow spindrift across the Oscillator Trench & Rally valley
	var snow_count: int = 220 if _is_mobile else 480
	var snow_ext := Vector3(540.0, 180.0, 660.0)
	var mid_valley: Vector3 = (_osc_pos + _rally_pos) * 0.5 + Vector3(0.0, 155.0, 0.0)
	_snow_spark_mat = ShaderMaterial.new()
	_snow_spark_mat.shader = part_sh
	_snow_spark_mat.render_priority = 3
	_snow_spark_mat.set_shader_parameter("col_primary", Color(0.84, 0.92, 1.00))
	_snow_spark_mat.set_shader_parameter("col_hot", Color(0.98, 0.99, 1.00))
	_snow_spark_mat.set_shader_parameter("box_half_extents", snow_ext)
	_snow_spark_mat.set_shader_parameter("drift_vel", wind_n * 44.0 + Vector3(0.0, -14.0, 0.0))
	_snow_spark_mat.set_shader_parameter("particle_size", 2.1)
	_snow_spark_mat.set_shader_parameter("particle_mode", 1.0)

	var snow_mmi: MultiMeshInstance3D = _make_gpu_particle_field(
		"AlpineSnowSparkField",
		mid_valley,
		snow_ext,
		snow_count,
		_snow_spark_mat,
		201503
	)
	fields_root.add_child(snow_mmi)


static func _make_gpu_particle_field(
	node_name: String,
	center_pos: Vector3,
	half_ext: Vector3,
	count: int,
	mat: ShaderMaterial,
	seed_val: int
) -> MultiMeshInstance3D:
	var quad := QuadMesh.new()
	quad.size = Vector2(1.0, 1.0)

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = quad
	mm.instance_count = count

	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	for i in range(count):
		mm.set_instance_transform(i, Transform3D.IDENTITY)
		mm.set_instance_custom_data(i, Color(
			rng.randf(),
			rng.randf(),
			rng.randf(),
			rng.randf()
		))

	var mmi := MultiMeshInstance3D.new()
	mmi.name = node_name
	mmi.multimesh = mm
	mmi.material_override = mat
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mmi.position = center_pos
	var pad: Vector3 = half_ext + Vector3(48.0, 48.0, 48.0)
	mmi.custom_aabb = AABB(-pad, pad * 2.0)
	return mmi


static func _build_open_cone_mesh(
	r_bot: float,
	r_top: float,
	height: float,
	radial_segs: int,
	axial_rings: int
) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var segs: int = maxi(24, radial_segs)
	var rings: int = maxi(2, axial_rings)
	var dr: float = r_top - r_bot
	var slope_len: float = sqrt(dr * dr + height * height)
	var ny_n: float = -dr / maxf(slope_len, 0.001)
	var nr_n: float = height / maxf(slope_len, 0.001)

	var ring_verts: Array[Array] = []
	for iy in range(rings + 1):
		var v_f: float = float(iy) / float(rings)
		var y: float = v_f * height
		var r: float = lerpf(r_bot, r_top, v_f)
		var row: Array = []
		for ix in range(segs + 1):
			var u_f: float = float(ix) / float(segs)
			var ang: float = u_f * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			row.append({
				"p": Vector3(ca * r, y, sa * r),
				"n": Vector3(ca * nr_n, ny_n, sa * nr_n).normalized(),
				"uv": Vector2(u_f, v_f),
			})
		ring_verts.append(row)

	for iy in range(rings):
		var r0: Array = ring_verts[iy]
		var r1: Array = ring_verts[iy + 1]
		for ix in range(segs):
			var a: Dictionary = r0[ix]
			var b: Dictionary = r0[ix + 1]
			var c: Dictionary = r1[ix + 1]
			var d: Dictionary = r1[ix]

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(b["n"] as Vector3)
			st.set_uv(b["uv"] as Vector2)
			st.add_vertex(b["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)
			st.set_normal(d["n"] as Vector3)
			st.set_uv(d["uv"] as Vector2)
			st.add_vertex(d["p"] as Vector3)

	return st.commit()


static func _build_shock_ring_mesh(
	major_radius: float,
	tube_radius: float,
	major_segs: int,
	minor_segs: int
) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var maj: int = maxi(24, major_segs)
	var mn: int = maxi(10, minor_segs)

	var grid: Array[Array] = []
	for i in range(maj + 1):
		var u_f: float = float(i) / float(maj)
		var theta: float = u_f * TAU
		var ct: float = cos(theta)
		var st_a: float = sin(theta)
		var row: Array = []
		for j in range(mn + 1):
			var v_f: float = float(j) / float(mn)
			var phi: float = v_f * TAU
			var cp: float = cos(phi)
			var sp: float = sin(phi)
			# Sculpted aerodynamic shockwave cross-section (sleek flared upper wake, crisp lower leading lip)
			var r_off: float = cp * tube_radius * 1.18 + sp * tube_radius * 0.24
			var y_off: float = sp * tube_radius * 0.72
			var rad: float = major_radius + r_off
			var pos := Vector3(ct * rad, y_off, st_a * rad)
			var nrm := Vector3(ct * cp, sp, st_a * cp).normalized()
			row.append({"p": pos, "n": nrm, "uv": Vector2(u_f, v_f)})
		grid.append(row)

	for i in range(maj):
		var row0: Array = grid[i]
		var row1: Array = grid[i + 1]
		for j in range(mn):
			var a: Dictionary = row0[j]
			var b: Dictionary = row1[j]
			var c: Dictionary = row1[j + 1]
			var d: Dictionary = row0[j + 1]

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(b["n"] as Vector3)
			st.set_uv(b["uv"] as Vector2)
			st.add_vertex(b["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)
			st.set_normal(d["n"] as Vector3)
			st.set_uv(d["uv"] as Vector2)
			st.add_vertex(d["p"] as Vector3)

	return st.commit()


static func _build_vortex_disc_mesh(
	radius: float,
	radial_segs: int,
	rings: int,
	bowl_depth: float
) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var segs: int = maxi(24, radial_segs)
	var r_cnt: int = maxi(4, rings)

	var grid: Array[Array] = []
	for ir in range(r_cnt + 1):
		var rf: float = float(ir) / float(r_cnt)
		var r: float = rf * radius
		var dip_y: float = -bowl_depth * pow(1.0 - rf, 2.0)
		var row: Array = []
		for ia in range(segs + 1):
			var af: float = float(ia) / float(segs)
			var ang: float = af * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			var pos := Vector3(ca * r, dip_y, sa * r)
			var slope: float = 2.0 * bowl_depth * (1.0 - rf) / maxf(radius, 1.0)
			var nrm := Vector3(-ca * slope, 1.0, -sa * slope).normalized()
			var uv := Vector2(0.5 + ca * rf * 0.5, 0.5 + sa * rf * 0.5)
			row.append({"p": pos, "n": nrm, "uv": uv})
		grid.append(row)

	for ir in range(r_cnt):
		var row0: Array = grid[ir]
		var row1: Array = grid[ir + 1]
		for ia in range(segs):
			var a: Dictionary = row0[ia]
			var b: Dictionary = row1[ia]
			var c: Dictionary = row1[ia + 1]
			var d: Dictionary = row0[ia + 1]

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(b["n"] as Vector3)
			st.set_uv(b["uv"] as Vector2)
			st.add_vertex(b["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)

			st.set_normal(a["n"] as Vector3)
			st.set_uv(a["uv"] as Vector2)
			st.add_vertex(a["p"] as Vector3)
			st.set_normal(c["n"] as Vector3)
			st.set_uv(c["uv"] as Vector2)
			st.add_vertex(c["p"] as Vector3)
			st.set_normal(d["n"] as Vector3)
			st.set_uv(d["uv"] as Vector2)
			st.add_vertex(d["p"] as Vector3)

	return st.commit()
