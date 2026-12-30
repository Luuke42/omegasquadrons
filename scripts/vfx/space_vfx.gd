class_name SpaceVFX
extends Node3D

# Battlefront II (2017)+ blazing HDR tapered Fresnel plasma laser bolts, muzzle flashes,
# 3D proton/concussion torpedoes with pulsing starburst orb + curved wake ribbons,
# True 3D volumetric vertex-displaced multi-shell blackbody fireball explosions + 3D shockwave toruses + sparks & shards.

signal player_landed_hit()
signal seismic_charge_detonated(blast_pos: Vector3, blast_radius: float)
signal explosion_spawned(pos: Vector3, scale_val: float, col: Color)
signal ai_friendly_fire_hit(victim: Node3D, shooter: Node3D, fatal: bool)
signal ai_ion_disabled(victim: Node3D, by_player: bool)

const VOLUMETRIC_FIREBALL_3D_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_back;

uniform float age = 0.0;
uniform float seed = 0.0;
uniform float disp_amp = 0.34;
uniform float opacity = 0.96;
uniform float mobile_mode = 0.0;
uniform float tint_mix = 0.0;
uniform vec3 tint_col : source_color = vec3(1.0, 0.56, 0.14);

varying vec3 v_local_pos;
varying vec3 v_world_nrm;
varying float v_disp;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float n000 = h31(i);
	float n100 = h31(i + vec3(1.0, 0.0, 0.0));
	float n010 = h31(i + vec3(0.0, 1.0, 0.0));
	float n110 = h31(i + vec3(1.0, 1.0, 0.0));
	float n001 = h31(i + vec3(0.0, 0.0, 1.0));
	float n101 = h31(i + vec3(1.0, 0.0, 1.0));
	float n011 = h31(i + vec3(0.0, 1.0, 1.0));
	float n111 = h31(i + vec3(1.0, 1.0, 1.0));
	return mix(
		mix(mix(n000, n100, f.x), mix(n010, n110, f.x), f.y),
		mix(mix(n001, n101, f.x), mix(n011, n111, f.x), f.y),
		f.z
	);
}

float fbm3(vec3 p, float is_mob) {
	float v = 0.0;
	float a = 0.52;
	v += a * n3(p);
	p = p * 2.06 + vec3(1.7, -1.3, 0.9);
	a *= 0.5;
	v += a * n3(p);
	if (is_mob < 0.5) {
		p = p * 2.04 + vec3(-1.4, 2.1, -0.8);
		a *= 0.5;
		v += a * n3(p);
		p = p * 2.03 + vec3(2.2, 0.7, -1.5);
		a *= 0.5;
		v += a * n3(p);
	}
	return v;
}

void vertex() {
	vec3 dir = normalize(VERTEX);
	vec3 s_off = vec3(seed * 2.13, seed * 1.47 - age * 1.35, seed * 3.07);
	float d1 = n3(dir * 2.4 + s_off);
	float d2 = n3(dir * 4.9 - s_off * 1.25 + vec3(2.7, -1.9, 1.4));
	float billow = sin(dir.x * 5.2 + seed) * cos(dir.y * 5.2 - age * 2.4) * sin(dir.z * 5.2 + seed * 1.7) * 0.14;
	float disp = clamp(d1 * 0.62 + d2 * 0.38 + billow, 0.0, 1.15);
	float grow = (0.35 + 0.65 * smoothstep(0.0, 0.55, age)) * disp_amp;
	VERTEX += NORMAL * ((disp - 0.32) * grow);
	v_local_pos = VERTEX;
	v_disp = clamp(disp, 0.0, 1.0);
	vec3 wn = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
	v_world_nrm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
}

void fragment() {
	float t = clamp(age, 0.0, 1.0);
	vec3 flow = vec3(seed * 1.73, -t * 1.45 + seed * 0.91, seed * 2.41);
	float n1 = fbm3(v_local_pos * 1.75 + flow, mobile_mode);
	float n2 = fbm3(v_local_pos * 3.65 - flow * 1.2 + vec3(n1 * 0.85, -n1 * 0.65, n1 * 0.55), mobile_mode);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);

	// Ridged volcanic plasma fissures glowing inside deep turbulent crevices
	float crevice = clamp(1.0 - v_disp * 0.92, 0.0, 1.0);
	float ridge = 1.0 - abs(n2 * 2.0 - 1.0);
	float fissure = pow(max(ridge, 0.0), 2.35) * (0.42 + 0.58 * n1);

	// Realistic blackbody temperature evolution with high-contrast turbulent fissures:
	// Early stage shows roaring molten-orange/gold plasma veins framed by hot crimson billows
	// (avoiding flat whiteout), cooling naturally into glowing ember cracks inside frayed dark 3D smoke.
	float heat_env = pow(max(0.0, 1.0 - clamp(t * 1.18, 0.0, 1.0)), 1.42);
	// Drive white-hot core strictly through sharp volcanic fissures (eliminates flat white snowball blowout!)
	float fissure_hot = pow(clamp(fissure, 0.0, 1.0), 2.10) * pow(ndv, 1.50);
	float core_bias = pow(ndv, 1.30) * 0.24 + crevice * 0.48 + fissure * 0.72 + fissure_hot * 0.68;
	// Earlier outer billowing charcoal soot ridges framing the blazing molten plasma core (Battlefront daylight contrast!)
	float cool_crust = smoothstep(0.015, 0.42, t) * (0.42 + (1.0 - ndv) * 0.52 + v_disp * 0.56);
	float temp = clamp(heat_env * (0.36 + core_bias * 0.76) - cool_crust * 0.92, 0.0, 1.08);

	float sky_lit = clamp(normalize(v_world_nrm).y * 0.5 + 0.5, 0.0, 1.0);
	vec3 c_ash_dark = vec3(0.018, 0.014, 0.014);
	vec3 c_ash_lit = vec3(0.115, 0.092, 0.082);
	vec3 c_smoke = mix(c_ash_dark, c_ash_lit, clamp(sky_lit * 0.52 + n1 * 0.48, 0.0, 1.0));
	vec3 c_char = vec3(0.95, 0.14, 0.014);
	vec3 c_molten = vec3(2.05, 0.52, 0.036);
	vec3 c_white = vec3(2.95, 2.08, 0.92);

	vec3 c_char_t = mix(c_char, tint_col * 0.80, tint_mix);
	vec3 c_molten_t = mix(c_molten, tint_col * 1.90, tint_mix);
	vec3 c_white_t = mix(c_white, mix(tint_col * 1.55 + vec3(0.80), vec3(2.55, 2.70, 2.85), 0.54), tint_mix);

	vec3 col = mix(c_smoke, c_char_t, smoothstep(0.19, 0.34, temp));
	col = mix(col, c_molten_t, smoothstep(0.34, 0.62, temp));
	col = mix(col, c_white_t, smoothstep(0.72, 1.02, temp));
	float hdr_mul = 1.0 + smoothstep(0.54, 1.04, temp) * 0.68;

	// Soft 3D volumetric Fresnel silhouette + aggressive turbulent cellular edge breakup (zero round bubble rim in bright sky!)
	float edge_soft = pow(ndv, mix(0.92, 1.80, smoothstep(0.10, 0.82, t)));
	float turb_dens = clamp(n1 * 0.58 + n2 * 0.58 + (1.0 - v_disp) * 0.16, 0.0, 1.32);
	float rim_erode = (1.0 - ndv) * (0.44 + 0.34 * smoothstep(0.14, 0.80, t));
	float erode_lo = smoothstep(0.24, 0.94, t) * 0.86 + rim_erode;
	float erode_hi = erode_lo + 0.30;
	float dissolve = smoothstep(erode_lo, erode_hi, turb_dens);
	float life_fade = 1.0 - smoothstep(0.74, 1.0, t);
	float alpha = clamp(edge_soft * dissolve * life_fade * opacity, 0.0, 0.96);
	if (alpha < 0.015) {
		discard;
	}
	ALBEDO = col * hdr_mul;
	ALPHA = alpha;
}
"""

const VOLUMETRIC_SHOCK_TORUS_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform float progress = 0.0;
uniform float intensity = 0.58;
uniform vec3 ring_col : source_color = vec3(1.0, 0.78, 0.44);

void fragment() {
	float prog = clamp(progress, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	// Razor-thin delicate ionized shockwave ring (zero thick opaque beige torus!)
	float thin_rim = pow(1.0 - ndv, 3.6) * 0.85 + pow(ndv, 5.5) * 0.35;
	float ripple = 0.74 + 0.26 * sin(UV.x * 44.0 + prog * 22.0);
	float fade_in = smoothstep(0.0, 0.06, prog);
	float fade_out = pow(max(0.0, 1.0 - prog), 2.15);
	float e = thin_rim * ripple * fade_in * fade_out * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(ring_col, vec3(1.0, 0.96, 0.88), clamp(thin_rim * 0.72, 0.0, 0.92));
	ALBEDO = col * e * 1.35;
	ALPHA = clamp(e * 0.42, 0.0, 0.48);
}
"""

const POOLED_SHOCKWAVE_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform float progress = 0.0;
uniform float intensity = 0.68;
uniform float ring_thickness = 0.14;
uniform float seed_v = 0.0;
uniform vec3 ring_col : source_color = vec3(0.58, 0.88, 1.0);

varying vec3 v_world;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float prog = clamp(progress, 0.0, 1.0);
	float u_rad = clamp(UV.y, 0.0, 1.0);
	float ang = UV.x * 6.2831853;
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);

	// Razor-sleek delicate ionized leading edge (Battlefront II / Squadrons translucent wave)
	float lead_w = clamp(0.042 + ring_thickness * 0.075, 0.036, 0.095);
	float lead_band = exp(-pow((u_rad - 0.86) / lead_w, 2.0));
	float inner_band = exp(-pow((u_rad - 0.56) / (lead_w * 1.45), 2.0)) * 0.18;
	float edge_feather = smoothstep(0.14, 0.36, u_rad) * (1.0 - smoothstep(0.92, 1.0, u_rad));

	float rip_a = 0.5 + 0.5 * sin(ang * 18.0 + prog * 20.0 + seed_v);
	float rip_b = 0.5 + 0.5 * cos(ang * 33.0 - prog * 28.0 - seed_v * 1.7 + u_rad * 9.0);
	float ripple = 0.62 + 0.38 * (rip_a * 0.58 + rip_b * 0.42);

	float vol_shade = pow(ndv, 1.25);
	float fade_in = smoothstep(0.0, 0.06, prog);
	float fade_out = pow(max(0.0, 1.0 - prog), 1.95);
	float cam_d = length(v_world - CAMERA_POSITION_WORLD);
	float cam_safe = smoothstep(3.2, 10.5, cam_d);

	float e = (lead_band * 0.92 + inner_band) * edge_feather * ripple * vol_shade * fade_in * fade_out * cam_safe * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 hot_core = mix(vec3(0.90, 0.98, 1.0), vec3(1.0, 0.96, 0.86), clamp(ring_col.r - ring_col.b, 0.0, 1.0));
	vec3 col = mix(ring_col, hot_core, clamp(lead_band * 0.58 + pow(ndv, 2.2) * 0.14, 0.0, 0.82));
	ALBEDO = col * e * 1.15;
	ALPHA = clamp(e * 0.48, 0.0, 0.52);
}
"""

const EXP_FLASH_3D_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform vec3 flash_col : source_color = vec3(1.0, 0.78, 0.42);
uniform float fade = 1.0;
uniform float gain = 2.4;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 5.2);
	float hot = pow(ndv, 9.5);
	float e = (core * 0.55 + hot * 0.95) * clamp(fade, 0.0, 1.0);
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(flash_col, vec3(1.0, 0.94, 0.78), clamp(hot * 0.90, 0.0, 0.88));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e * 0.76, 0.0, 0.78);
}
"""

const EXPLOSION_SHOCK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform float intensity = 1.0;
uniform vec3 ring_col : source_color = vec3(1.0, 0.72, 0.34);

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float band = exp(-pow((r - 0.84) / 0.062, 2.0));
	float inner = exp(-pow((r - 0.73) / 0.105, 2.0)) * 0.32;
	float edge_cut = 1.0 - smoothstep(0.92, 1.0, r);
	float fade_out = pow(max(0.0, 1.0 - clamp(progress, 0.0, 1.0)), 1.55);
	float e = (band * 1.55 + inner) * edge_cut * fade_out * intensity;
	if (e < 0.003) {
		discard;
	}
	vec3 col = mix(ring_col, vec3(1.0, 0.96, 0.86), clamp(band * 0.65, 0.0, 0.88));
	ALBEDO = col * e * 3.0;
	ALPHA = clamp(e, 0.0, 0.88);
}
"""

const ANAMORPHIC_GLINT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glint_col : source_color = vec3(1.0, 0.92, 0.74);
uniform float gain = 4.5;
uniform float fade = 1.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(back_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float ang = atan(p.y, p.x);
	// EA Squadrons / BF2 blazing white-hot plasma starburst rays + subtle anamorphic flare
	float h_bar = exp(-abs(p.y) * 9.5) * exp(-abs(p.x) * 2.15);
	float rays_a = pow(max(0.0, cos(ang * 7.0 + 0.4)), 6.0) * exp(-r * 2.65);
	float rays_b = pow(max(0.0, sin(ang * 11.0 - 0.9)), 8.0) * exp(-r * 3.10);
	float starburst = (rays_a * 0.95 + rays_b * 0.72) * (1.0 - smoothstep(0.58, 0.98, r));
	float core = exp(-r * r * 18.0);
	float edge = (1.0 - smoothstep(0.68, 0.99, abs(p.x))) * (1.0 - smoothstep(0.62, 0.99, abs(p.y)));
	float e = (h_bar * 1.10 + starburst * 1.45 + core * 2.25) * edge * fade;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(glint_col, vec3(1.0, 0.99, 0.96), clamp(core * 0.92 + starburst * 0.55 + h_bar * 0.30, 0.0, 0.98));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 0.98);
}
"""

const SPARK_NEEDLE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float heat = 1.0;
uniform float gain = 6.2;

void fragment() {
	float across = abs(UV.x * 2.0 - 1.0);
	float along = clamp(UV.y, 0.0, 1.0);
	float head_tip = smoothstep(0.0, 0.14, along);
	float tail_fade = pow(max(0.0, 1.0 - along), 1.55);
	float cross_g = exp(-across * across * 5.8);
	float e = head_tip * tail_fade * cross_g * clamp(heat * 1.25, 0.0, 1.0);
	if (e < 0.004) {
		discard;
	}
	vec3 c_red = vec3(1.0, 0.16, 0.02);
	vec3 c_amb = vec3(1.0, 0.52, 0.06);
	vec3 c_wht = vec3(1.0, 0.96, 0.82);
	vec3 col = mix(c_red, c_amb, smoothstep(0.12, 0.55, heat));
	col = mix(col, c_wht, smoothstep(0.62, 0.98, heat) * (1.0 - along * 0.65) * exp(-across * across * 9.0));
	ALBEDO = col * e * gain;
	ALPHA = 1.0;
}
"""

const SHARD_MOLTEN_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;

uniform float molten_heat = 1.0;

varying float v_edge_k;

void vertex() {
	v_edge_k = clamp(length(VERTEX.xz) * 1.85, 0.0, 1.0);
}

void fragment() {
	float edge_m = smoothstep(0.76, 0.99, v_edge_k);
	float glow = edge_m * clamp(molten_heat, 0.0, 1.0);
	ALBEDO = vec3(0.045, 0.043, 0.046);
	METALLIC = 0.78;
	ROUGHNESS = mix(0.58, 0.34, glow);
	vec3 edge_col = mix(vec3(0.82, 0.18, 0.02), vec3(1.0, 0.50, 0.10), smoothstep(0.35, 0.95, molten_heat));
	EMISSION = edge_col * glow * (0.72 * molten_heat);
}
"""

const LASER_BOLT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, fog_disabled;

uniform vec3 bolt_col : source_color = vec3(1.0, 0.01, 0.025);
uniform vec3 core_col : source_color = vec3(1.0, 0.99, 0.96);
uniform float gain = 4.9;
uniform float core_gain = 1.95;
uniform float sheath_gain = 0.94;
uniform float core_scale = 5.8;
uniform float sheath_scale = 2.15;
uniform float halo_scale = 1.52;
uniform float expand_scale = 1.0;
uniform float ripple_amp = 0.04;
uniform float ripple_freq = 24.0;
uniform float tail_softness = 0.36;
uniform float is_core_pass = 0.0;

varying float v_dist_boost;

void vertex() {
	vec3 world_v = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float cam_d = length(world_v - CAMERA_POSITION_WORLD);
	// Keep close/cockpit bolts razor-thin (<45m), smoothly boost optical readability at combat distance (>120m)
	float far_ramp = smoothstep(45.0, 145.0, cam_d);
	float min_expand = clamp(cam_d * 0.0021 * expand_scale * far_ramp, 0.0, 1.55 * expand_scale);
	float xy_len = length(VERTEX.xy);
	if (xy_len > 0.0001 && min_expand > 0.0001) {
		vec2 rad_dir = VERTEX.xy / xy_len;
		float sx = max(length(MODEL_MATRIX[0].xyz), 0.01);
		VERTEX.xy += rad_dir * (min_expand / sx);
	}
	v_dist_boost = 1.0 + smoothstep(120.0, 480.0, cam_d) * 0.48;
}

void fragment() {
	float across = abs(UV.x * 2.0 - 1.0);
	float along = clamp(UV.y, 0.0, 1.0);
	float edge_cut = 1.0 - smoothstep(0.84, 1.0, across);
	// Asymmetric plasma lance: wispy tapered trailing tail (u=0) -> taut shaft -> crisp needle tip (u=1)
	float tail_env = pow(smoothstep(0.0, max(tail_softness, 0.12), along), 1.32);
	float head_env = 1.0 - smoothstep(0.90, 1.0, along);
	float head_boost = 1.0 + 0.30 * exp(-pow((along - 0.89) / 0.13, 2.0));
	float shimmer = 1.0 - ripple_amp + ripple_amp * (
		0.62 * sin(along * ripple_freq - TIME * 46.0) +
		0.38 * cos(along * ripple_freq * 1.73 - TIME * 72.0)
	);

	// Hyper-saturated chromatic optical sheath (blend_mix replaces desaturating bright cloud channels while emitting rich HDR color!)
	float inner_sheath = exp(-pow(across * sheath_scale, 2.0));
	float outer_halo = exp(-across * halo_scale) * (1.0 - smoothstep(0.40, 0.99, across));
	float env = tail_env * head_env * edge_cut;
	float alpha_v = clamp((inner_sheath * 0.86 + outer_halo * 0.46) * env, 0.0, 0.92);
	if (alpha_v < 0.006) {
		discard;
	}
	// Constant hyper-saturated HDR radiance across sheath (never dims to dark gray at translucent outer edge!)
	float hdr_rad = mix(2.4, 4.6, clamp(inner_sheath * 1.15, 0.0, 1.0)) * sheath_gain * (gain * 0.32) * head_boost * shimmer * v_dist_boost;
	ALBEDO = bolt_col * hdr_rad;
	ALPHA = alpha_v;
}
"""

const LASER_BOLT_CORE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform vec3 bolt_col : source_color = vec3(1.0, 0.01, 0.025);
uniform vec3 core_col : source_color = vec3(1.0, 0.99, 0.96);
uniform float gain = 4.6;
uniform float core_gain = 1.85;
uniform float core_scale = 2.85;
uniform float expand_scale = 0.18;
uniform float ripple_amp = 0.03;
uniform float ripple_freq = 24.0;
uniform float tail_softness = 0.28;

varying float v_dist_boost;

void vertex() {
	vec3 world_v = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float cam_d = length(world_v - CAMERA_POSITION_WORLD);
	float far_ramp = smoothstep(45.0, 145.0, cam_d);
	float min_expand = clamp(cam_d * 0.0019 * expand_scale * far_ramp, 0.0, 0.55 * expand_scale);
	float xy_len = length(VERTEX.xy);
	if (xy_len > 0.0001 && min_expand > 0.0001) {
		vec2 rad_dir = VERTEX.xy / xy_len;
		float sx = max(length(MODEL_MATRIX[0].xyz), 0.01);
		VERTEX.xy += rad_dir * (min_expand / sx);
	}
	v_dist_boost = 1.0 + smoothstep(120.0, 480.0, cam_d) * 0.42;
}

void fragment() {
	float across = abs(UV.x * 2.0 - 1.0);
	float along = clamp(UV.y, 0.0, 1.0);
	float edge_cut = 1.0 - smoothstep(0.78, 1.0, across);
	float core_along = smoothstep(0.06, max(tail_softness, 0.14), along) * (1.0 - smoothstep(0.92, 1.0, along));
	float head_boost = 1.0 + 0.34 * exp(-pow((along - 0.89) / 0.13, 2.0));
	float shimmer = 1.0 - ripple_amp + ripple_amp * (
		0.62 * sin(along * ripple_freq - TIME * 46.0) +
		0.38 * cos(along * ripple_freq * 1.73 - TIME * 72.0)
	);
	float filament = exp(-pow(across * core_scale, 2.0)) * core_along * head_boost * edge_cut;
	if (filament < 0.005) {
		discard;
	}
	vec3 c_mix = mix(bolt_col, core_col, clamp(filament * 1.45, 0.0, 0.99));
	ALBEDO = c_mix * filament * core_gain * gain * shimmer * v_dist_boost;
	ALPHA = 1.0;
}
"""

const MUZZLE_CORE_3D_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;

uniform vec3 orb_col : source_color = vec3(1.0, 0.015, 0.035);
uniform vec3 core_col : source_color = vec3(1.0, 0.99, 0.96);
uniform float power = 4.2;
uniform float gain = 6.8;
uniform float fade = 1.0;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float rim = pow(ndv, power);
	float hot = pow(ndv, power * 1.80);
	float e = rim * clamp(fade, 0.0, 1.0);
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(orb_col, core_col, clamp(hot * 1.35, 0.0, 0.99));
	ALBEDO = col * e * gain;
	ALPHA = 1.0;
}
"""

const MUZZLE_FLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flash_col : source_color = vec3(1.0, 0.012, 0.032);
uniform float gain = 4.6;
uniform float fade = 1.0;
uniform float glint_strength = 0.20;
uniform float glint_roll = 0.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float c = cos(glint_roll);
	float s = sin(glint_roll);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 cam_up_w = normalize(MAIN_CAM_INV_VIEW_MATRIX[1].xyz);
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(dot(fwd_w, cam_up_w)) > 0.985 ? normalize(MAIN_CAM_INV_VIEW_MATRIX[0].xyz) : cam_up_w;
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * c + up_w * s, 0.0),
		vec4(-right_w * s + up_w * c, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.99) {
		discard;
	}
	float edge = 1.0 - smoothstep(0.42, 0.98, r);
	// Exact Takodana T-70 pinpoint optical bloom: razor-tiny white-hot dot + lush deep-ruby translucent circular lens halo!
	float pinpoint = exp(-r * r * 68.0);
	float inner_flare = exp(-r * r * 12.5);
	float bloom_halo = exp(-r * 2.95) * 0.78 * edge;
	float anam_h = exp(-abs(p.y) * 30.0) * exp(-abs(p.x) * 4.0) * glint_strength;
	float star_v = exp(-abs(p.x) * 36.0) * exp(-abs(p.y) * 6.8) * (glint_strength * 0.34);
	float alpha_v = clamp((pinpoint * 1.15 + inner_flare * 0.72 + bloom_halo * 0.44 + (anam_h + star_v) * 0.45) * edge * fade, 0.0, 0.96);
	if (alpha_v < 0.005) {
		discard;
	}
	// Pure hyper-saturated ruby/emerald/cobalt lens halo surrounding razor-tiny white pinpoint!
	float white_mix = clamp(pinpoint * 1.35, 0.0, 0.98);
	vec3 base_col = mix(flash_col, vec3(1.0, 0.99, 0.96), white_mix);
	float hdr_e = mix(2.6, 8.8, white_mix) * (gain * 0.28) * (0.85 + inner_flare * 0.55);
	ALBEDO = base_col * hdr_e;
	ALPHA = alpha_v;
}
"""

const TORPEDO_ORB_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;

uniform vec3 orb_col : source_color = vec3(0.28, 0.84, 1.0);
uniform vec3 core_col : source_color = vec3(0.96, 0.99, 1.0);
uniform float power = 2.8;
uniform float gain = 6.8;
uniform float pulse_amp = 0.14;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float p = 1.0 + pulse_amp * sin(TIME * 28.0 + UV.x * 12.0);
	float rim = pow(ndv, power);
	float hot = pow(ndv, power * 2.1);
	vec3 col = mix(orb_col, core_col, hot * 0.92);
	ALBEDO = col * rim * gain * p;
	ALPHA = clamp(rim, 0.0, 1.0);
}
"""

const TORPEDO_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 plume_col : source_color = vec3(0.28, 0.84, 1.0);
uniform float gain = 5.4;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float f = pow(along, 1.45) * pow(ndv, 1.25);
	float flicker = 0.88 + 0.12 * sin(TIME * 48.0 - UV.y * 18.0);
	vec3 col = mix(plume_col, vec3(1.0, 0.97, 0.92), pow(along, 2.2) * 0.65);
	ALBEDO = col * f * gain * flicker;
	ALPHA = clamp(f, 0.0, 1.0);
}
"""

const PYRO_FLIPBOOK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D pyro_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;
uniform float frame_f = 0.0;
uniform float emission_gain = 4.6;
uniform float opacity = 1.0;
uniform float cool_t = 0.0;
uniform float tint_mix = 0.14;
uniform vec3 tint_col : source_color = vec3(1.0, 0.56, 0.14);
uniform float roll_angle = 0.0;
uniform float flip_x = 0.0;
uniform float soft_fade_dist = 8.0;
uniform float mobile_fast = 0.0;
uniform vec3 sun_dir_world = vec3(0.45, 0.78, 0.43);
uniform vec3 sun_col : source_color = vec3(1.18, 1.06, 0.90);
uniform vec3 ambient_col : source_color = vec3(0.18, 0.21, 0.26);
uniform vec3 fog_col : source_color = vec3(0.45, 0.48, 0.52);
uniform float fog_amt = 0.0;

varying vec3 v_right_w;
varying vec3 v_up_w;
varying vec3 v_fwd_w;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float c = cos(roll_angle);
	float s = sin(roll_angle);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 cam_up_w = normalize(MAIN_CAM_INV_VIEW_MATRIX[1].xyz);
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(dot(fwd_w, cam_up_w)) > 0.985 ? normalize(MAIN_CAM_INV_VIEW_MATRIX[0].xyz) : cam_up_w;
	vec3 base_right = normalize(cross(ref_up, fwd_w));
	vec3 base_up = cross(fwd_w, base_right);
	vec3 right_w = base_right * c + base_up * s;
	vec3 up_w = -base_right * s + base_up * c;
	v_right_w = right_w;
	v_up_w = up_w;
	v_fwd_w = fwd_w;
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	float f_clamped = clamp(frame_f, 0.0, 63.0);
	float f0 = floor(f_clamped);
	float f1 = min(63.0, f0 + 1.0);
	float blend_t = fract(f_clamped);

	vec2 cell_uv = UV;
	if (flip_x > 0.5) {
		cell_uv.x = 1.0 - cell_uv.x;
	}
	vec2 uv_a = cell_uv;
	vec2 uv_b = cell_uv;
	if (mobile_fast < 0.5) {
		// Subtle optical-flow-like radial micro-advection between adjacent 64-frame cells for silky 60fps evolution
		vec2 p_flow = cell_uv - vec2(0.5);
		uv_a = cell_uv - p_flow * (0.014 * blend_t);
		uv_b = cell_uv + p_flow * (0.014 * (1.0 - blend_t));
	}
	uv_a = clamp(uv_a, vec2(0.014), vec2(0.986));
	uv_b = clamp(uv_b, vec2(0.014), vec2(0.986));
	vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 * 0.125));
	vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 * 0.125));
	vec4 s0 = texture(pyro_tex, (tile0 + uv_a) * 0.125);
	vec4 s1 = texture(pyro_tex, (tile1 + uv_b) * 0.125);
	vec4 tex = mix(s0, s1, blend_t);

	float alpha_raw = tex.a;
	if (alpha_raw < 0.012) {
		discard;
	}

	float frag_depth = -VERTEX.z;
	float depth_fade = 1.0;
	if (mobile_fast < 0.5 && soft_fade_dist > 0.05) {
		float raw_d = texture(depth_tex, SCREEN_UV).r;
		if (raw_d > 0.000005) {
			vec4 ndc = vec4(SCREEN_UV * 2.0 - vec2(1.0), raw_d, 1.0);
			vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
			if (abs(view_pos.w) > 0.00001) {
				float scene_depth = -(view_pos.z / view_pos.w);
				depth_fade = smoothstep(0.0, soft_fade_dist, scene_depth - frag_depth);
			}
		}
	}
	float cam_fade = smoothstep(1.2, 6.0, frag_depth);
	float out_alpha = clamp(alpha_raw * opacity * depth_fade * cam_fade, 0.0, 0.98);
	if (out_alpha < 0.010) {
		discard;
	}

	// Decode linear Frostbite pyro channels:
	//   tex.r = core heat / plasma heart & deep volcanic ember veins
	//   tex.g = mid roaring turbulent flame detail
	//   tex.b = dense sculptural charcoal soot density + relief
	float heat_core = tex.r;
	float flame_mid = tex.g;
	float soot_mask = tex.b;

	float temp_base = clamp(heat_core * 0.76 + flame_mid * 0.42 - cool_t * 0.34, 0.0, 1.25);
	float ember_vein = pow(clamp(heat_core - soot_mask * 0.24, 0.0, 1.0), 1.45) * (1.0 - smoothstep(0.68, 0.96, cool_t));
	float fire_t = clamp(max(temp_base, ember_vein * 0.94), 0.0, 1.22);

	// Sun-lit vs dark-belly sculptural soot shading so cooling charcoal smoke blends naturally in daylight & space!
	vec2 p_b = UV * 2.0 - vec2(1.0);
	vec3 approx_n_w = normalize(v_right_w * (p_b.x * 0.72) + v_up_w * (-p_b.y * 0.72) + v_fwd_w * 0.68);
	vec3 sdir = normalize(sun_dir_world);
	float sun_wrap = smoothstep(-0.42, 0.85, dot(approx_n_w, sdir));
	float hemi = clamp(approx_n_w.y * 0.5 + 0.5, 0.0, 1.0);
	vec3 soot_dark = vec3(0.022, 0.020, 0.022) + ambient_col * 0.14;
	vec3 soot_lit = vec3(0.11, 0.10, 0.095) + sun_col * 0.16 + ambient_col * 0.22;
	vec3 soot_col = mix(soot_dark, soot_lit, clamp(sun_wrap * (0.42 + 0.58 * soot_mask) * 0.78 + hemi * 0.22, 0.0, 1.0));

	// Physically inspired Star Wars hydrocarbon blackbody fire ramp (tuned for AgX HDR contrast!)
	vec3 c_ember = vec3(1.15, 0.13, 0.010);
	vec3 c_flame = vec3(2.35, 0.56, 0.032);
	vec3 c_plasma = vec3(3.45, 2.38, 1.02);

	vec3 c_ember_t = mix(c_ember, tint_col * 1.05, tint_mix);
	vec3 c_flame_t = mix(c_flame, tint_col * 2.15, tint_mix);
	vec3 c_plasma_t = mix(c_plasma, mix(tint_col * 1.85 + vec3(0.95), vec3(3.05, 3.30, 3.55), 0.52), tint_mix);

	vec3 col = mix(soot_col, c_ember_t, smoothstep(0.14, 0.35, fire_t));
	col = mix(col, c_flame_t, smoothstep(0.34, 0.68, fire_t));
	col = mix(col, c_plasma_t, smoothstep(0.74, 1.06, fire_t));

	float fire_weight = smoothstep(0.16, 0.54, fire_t);
	float hdr_scale = 1.0 + smoothstep(0.46, 1.05, fire_t) * clamp(emission_gain * 0.22, 0.0, 1.25);
	col *= mix(1.0, hdr_scale, fire_weight);

	// Blend cooled distant soot slightly into daylight atmospheric haze while blazing flames punch through
	if (fog_amt > 0.001) {
		float dist_haze = smoothstep(260.0, 1550.0, frag_depth) * fog_amt * (1.0 - fire_weight * 0.85);
		col = mix(col, fog_col, clamp(dist_haze, 0.0, 0.72));
	}

	ALBEDO = col;
	ALPHA = out_alpha;
}
"""

const PYRO_BILLBOARD_SHADER := PYRO_FLIPBOOK_SHADER

const PYRO_6DIR_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D pyro_a_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D pyro_b_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D pyro_flow_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;

uniform float frame_f = 0.0;
uniform float flow_strength = 0.032;
uniform float emission_gain = 4.2;
uniform float opacity = 1.0;
uniform float cool_t = 0.0;
uniform float tint_mix = 0.14;
uniform vec3 tint_col : source_color = vec3(1.0, 0.56, 0.14);
uniform float roll_angle = 0.0;
uniform float flip_x = 0.0;
uniform float soft_fade_dist = 8.0;
uniform float mobile_fast = 0.0;
uniform vec3 sun_dir_world = vec3(0.45, 0.78, 0.43);
uniform vec3 sun_col : source_color = vec3(1.18, 1.06, 0.90);
uniform vec3 ambient_col : source_color = vec3(0.18, 0.21, 0.26);
uniform vec3 fog_col : source_color = vec3(0.45, 0.48, 0.52);
uniform float fog_amt = 0.0;

varying vec3 v_right_w;
varying vec3 v_up_w;
varying vec3 v_fwd_w;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float c = cos(roll_angle);
	float s = sin(roll_angle);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 cam_up_w = normalize(MAIN_CAM_INV_VIEW_MATRIX[1].xyz);
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(dot(fwd_w, cam_up_w)) > 0.985 ? normalize(MAIN_CAM_INV_VIEW_MATRIX[0].xyz) : cam_up_w;
	vec3 base_right = normalize(cross(ref_up, fwd_w));
	vec3 base_up = cross(fwd_w, base_right);
	vec3 right_w = base_right * c + base_up * s;
	vec3 up_w = -base_right * s + base_up * c;
	v_right_w = right_w;
	v_up_w = up_w;
	v_fwd_w = fwd_w;
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	float f_clamped = clamp(frame_f, 0.0, 63.0);
	float f0 = floor(f_clamped);
	float f1 = min(63.0, f0 + 1.0);
	float blend_t = fract(f_clamped);

	vec2 cell_uv = UV;
	if (flip_x > 0.5) {
		cell_uv.x = 1.0 - cell_uv.x;
	}
	vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 * 0.125));
	vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 * 0.125));

	vec2 uv_a = cell_uv;
	vec2 uv_b = cell_uv;
	if (mobile_fast < 0.5 && flow_strength > 0.0005) {
		vec2 f_vec = (texture(pyro_flow_tex, (tile0 + clamp(cell_uv, vec2(0.02), vec2(0.98))) * 0.125).rg * 2.0 - vec2(1.0)) * flow_strength;
		uv_a = cell_uv - f_vec * blend_t;
		uv_b = cell_uv + f_vec * (1.0 - blend_t);
	}
	uv_a = clamp(uv_a, vec2(0.016, 0.026), vec2(0.984, 0.984));
	uv_b = clamp(uv_b, vec2(0.016, 0.026), vec2(0.984, 0.984));

	vec4 a_mix = mix(texture(pyro_a_tex, (tile0 + uv_a) * 0.125), texture(pyro_a_tex, (tile1 + uv_b) * 0.125), blend_t);
	if (a_mix.a < 0.012) {
		discard;
	}
	vec4 b_mix = mix(texture(pyro_b_tex, (tile0 + uv_a) * 0.125), texture(pyro_b_tex, (tile1 + uv_b) * 0.125), blend_t);

	float frag_depth = -VERTEX.z;
	float depth_fade = 1.0;
	if (mobile_fast < 0.5 && soft_fade_dist > 0.05) {
		float raw_d = texture(depth_tex, SCREEN_UV).r;
		if (raw_d > 0.000005) {
			vec4 ndc = vec4(SCREEN_UV * 2.0 - vec2(1.0), raw_d, 1.0);
			vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
			if (abs(view_pos.w) > 0.00001) {
				float scene_depth = -(view_pos.z / view_pos.w);
				depth_fade = smoothstep(0.0, soft_fade_dist, scene_depth - frag_depth);
			}
		}
	}
	float cam_fade = smoothstep(1.2, 6.0, frag_depth);
	float out_alpha = clamp(a_mix.a * opacity * depth_fade * cam_fade, 0.0, 0.98);
	if (out_alpha < 0.010) {
		discard;
	}

	// True 6-direction sun projection into billboard local space (+X=a.r, +Y=a.g, -Z=a.b, -X=b.r, -Y=b.g, +Z=b.b)
	vec3 sdir = normalize(sun_dir_world);
	float sx_l = dot(sdir, v_right_w) * ((flip_x > 0.5) ? -1.0 : 1.0);
	float sy_l = dot(sdir, v_up_w);
	float sz_l = dot(sdir, v_fwd_w);
	vec3 wp = max(vec3(sx_l, sy_l, sz_l), vec3(0.0));
	vec3 wn = max(vec3(-sx_l, -sy_l, -sz_l), vec3(0.0));
	float l_sun = (wp.x * wp.x * a_mix.r + wn.x * wn.x * b_mix.r)
		+ (wp.y * wp.y * a_mix.g + wn.y * wn.y * b_mix.g)
		+ (wp.z * wp.z * b_mix.b + wn.z * wn.z * a_mix.b);
	float l_sky = a_mix.g * 0.62 + (a_mix.r + b_mix.r + b_mix.b + a_mix.b) * 0.095;
	float l_rim = max(0.0, -sz_l) * a_mix.b * 0.45;

	// Sculpted dark charcoal soot lit strictly by the map's sun and sky
	vec3 soot_albedo = vec3(0.16, 0.15, 0.145);
	vec3 soot_col = soot_albedo * (sun_col * (l_sun * 1.15 + l_rim) + ambient_col * (0.28 + 0.92 * l_sky)) + vec3(0.012, 0.011, 0.012);

	// Physically grounded hydrocarbon blackbody fire ramp (tuned for AgX HDR contrast, never blown out)
	float heat = clamp(b_mix.a * (1.0 - cool_t * 0.68), 0.0, 1.0);
	vec3 c_ember = vec3(1.10, 0.12, 0.010);
	vec3 c_flame = vec3(2.25, 0.54, 0.030);
	vec3 c_core = vec3(3.15, 2.05, 0.82);

	vec3 c_ember_t = mix(c_ember, tint_col * 1.05, tint_mix);
	vec3 c_flame_t = mix(c_flame, tint_col * 2.05, tint_mix);
	vec3 c_core_t = mix(c_core, mix(tint_col * 1.85 + vec3(0.85), vec3(2.95, 3.15, 3.35), 0.48), tint_mix);

	vec3 col = mix(soot_col, c_ember_t, smoothstep(0.10, 0.34, heat));
	col = mix(col, c_flame_t, smoothstep(0.32, 0.66, heat));
	col = mix(col, c_core_t, smoothstep(0.68, 0.96, heat));

	float fire_w = smoothstep(0.12, 0.50, heat);
	float hdr_scale = 1.0 + smoothstep(0.42, 0.95, heat) * clamp(emission_gain * 0.20, 0.0, 1.15);
	col *= mix(1.0, hdr_scale, fire_w);

	// Internal fiery bounce lighting onto adjacent cooling smoke billows
	col += c_ember_t * (b_mix.g * 0.40 + b_mix.b * 0.25) * (1.0 - fire_w) * (1.0 - smoothstep(0.55, 0.95, cool_t)) * 0.38;

	if (fog_amt > 0.001) {
		float dist_haze = smoothstep(260.0, 1550.0, frag_depth) * fog_amt * (1.0 - fire_w * 0.85);
		col = mix(col, fog_col, clamp(dist_haze, 0.0, 0.72));
	}

	ALBEDO = col;
	ALPHA = out_alpha;
}
"""

const SOOT_6DIR_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform sampler2D smoke_a_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D smoke_b_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D smoke_flow_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;

uniform vec3 lit_col : source_color = vec3(0.62, 0.58, 0.54);
uniform vec3 dark_col : source_color = vec3(0.10, 0.095, 0.105);
uniform vec3 ember_col : source_color = vec3(1.0, 0.42, 0.10);
uniform float ember_amt = 0.28;
uniform float opacity = 0.78;
uniform float cell_idx = 0.0;
uniform float anim_fps = 16.0;
uniform float flow_strength = 0.028;
uniform float roll_angle = 0.0;
uniform float flip_x = 0.0;
uniform float soft_fade_dist = 10.0;
uniform float mobile_fast = 0.0;
uniform vec3 sun_dir_world = vec3(0.45, 0.78, 0.43);
uniform vec3 sun_col : source_color = vec3(1.22, 1.10, 0.94);
uniform vec3 ambient_col : source_color = vec3(0.22, 0.25, 0.30);

varying vec3 v_right_w;
varying vec3 v_up_w;
varying vec3 v_fwd_w;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float c = cos(roll_angle);
	float s = sin(roll_angle);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 cam_up_w = normalize(MAIN_CAM_INV_VIEW_MATRIX[1].xyz);
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(dot(fwd_w, cam_up_w)) > 0.985 ? normalize(MAIN_CAM_INV_VIEW_MATRIX[0].xyz) : cam_up_w;
	vec3 base_right = normalize(cross(ref_up, fwd_w));
	vec3 base_up = cross(fwd_w, base_right);
	vec3 right_w = base_right * c + base_up * s;
	vec3 up_w = -base_right * s + base_up * c;
	v_right_w = right_w;
	v_up_w = up_w;
	v_fwd_w = fwd_w;
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	float f_loop = mod(cell_idx * 4.0 + TIME * anim_fps, 64.0);
	float f0 = floor(f_loop);
	float f1 = mod(f0 + 1.0, 64.0);
	float blend_t = fract(f_loop);

	vec2 cell_uv = UV;
	if (flip_x > 0.5) {
		cell_uv.x = 1.0 - cell_uv.x;
	}
	vec2 tile0 = vec2(mod(f0, 8.0), floor(f0 * 0.125));
	vec2 tile1 = vec2(mod(f1, 8.0), floor(f1 * 0.125));

	vec2 uv_a = cell_uv;
	vec2 uv_b = cell_uv;
	if (mobile_fast < 0.5 && flow_strength > 0.0005) {
		vec2 f_vec = (texture(smoke_flow_tex, (tile0 + clamp(cell_uv, vec2(0.02), vec2(0.98))) * 0.125).rg * 2.0 - vec2(1.0)) * flow_strength;
		uv_a = cell_uv - f_vec * blend_t;
		uv_b = cell_uv + f_vec * (1.0 - blend_t);
	}
	uv_a = clamp(uv_a, vec2(0.016, 0.026), vec2(0.984, 0.984));
	uv_b = clamp(uv_b, vec2(0.016, 0.026), vec2(0.984, 0.984));

	vec4 a_mix = mix(texture(smoke_a_tex, (tile0 + uv_a) * 0.125), texture(smoke_a_tex, (tile1 + uv_b) * 0.125), blend_t);
	if (a_mix.a < 0.014) {
		discard;
	}
	vec4 b_mix = mix(texture(smoke_b_tex, (tile0 + uv_a) * 0.125), texture(smoke_b_tex, (tile1 + uv_b) * 0.125), blend_t);

	float frag_depth = -VERTEX.z;
	float depth_fade = 1.0;
	if (mobile_fast < 0.5 && soft_fade_dist > 0.05) {
		float raw_d = texture(depth_tex, SCREEN_UV).r;
		if (raw_d > 0.000005) {
			vec4 ndc = vec4(SCREEN_UV * 2.0 - vec2(1.0), raw_d, 1.0);
			vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
			if (abs(view_pos.w) > 0.00001) {
				float scene_depth = -(view_pos.z / view_pos.w);
				depth_fade = smoothstep(0.0, soft_fade_dist, scene_depth - frag_depth);
			}
		}
	}
	float cam_fade = smoothstep(1.6, 7.5, frag_depth);
	float out_alpha = clamp(a_mix.a * opacity * depth_fade * cam_fade, 0.0, 0.92);
	if (out_alpha < 0.010) {
		discard;
	}

	vec3 sdir = normalize(sun_dir_world);
	float sx_l = dot(sdir, v_right_w) * ((flip_x > 0.5) ? -1.0 : 1.0);
	float sy_l = dot(sdir, v_up_w);
	float sz_l = dot(sdir, v_fwd_w);
	vec3 wp = max(vec3(sx_l, sy_l, sz_l), vec3(0.0));
	vec3 wn = max(vec3(-sx_l, -sy_l, -sz_l), vec3(0.0));
	float l_sun = (wp.x * wp.x * a_mix.r + wn.x * wn.x * b_mix.r)
		+ (wp.y * wp.y * a_mix.g + wn.y * wn.y * b_mix.g)
		+ (wp.z * wp.z * b_mix.b + wn.z * wn.z * a_mix.b);
	float l_sky = a_mix.g * 0.65 + (a_mix.r + b_mix.r + b_mix.b + a_mix.b) * 0.0875;
	float l_rim = pow(max(0.0, -sz_l), 2.0) * a_mix.b * 0.55;

	vec3 smoke_alb = mix(dark_col, lit_col, clamp(0.18 + 0.62 * l_sun + 0.20 * l_sky, 0.0, 1.0));
	vec3 col = smoke_alb * (sun_col * (l_sun * 0.95 + l_rim) + ambient_col * (0.38 + 0.78 * l_sky));

	// Underside / inner fire bounce via -Y (bottom) and +Z (front) baked channels
	float fire_bounce = (b_mix.g * 0.72 + b_mix.b * 0.28) * ember_amt;
	col += ember_col * fire_bounce * 2.20;

	ALBEDO = col;
	ALPHA = out_alpha;
}
"""

const SOOT_BILLBOARD_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform sampler2D puff_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D depth_tex : hint_depth_texture, filter_linear;
uniform vec3 lit_col : source_color = vec3(0.64, 0.60, 0.56);
uniform vec3 dark_col : source_color = vec3(0.10, 0.095, 0.105);
uniform vec3 ember_col : source_color = vec3(1.0, 0.42, 0.10);
uniform float ember_amt = 0.28;
uniform float opacity = 0.78;
uniform float cell_idx = 0.0;
uniform float roll_angle = 0.0;
uniform float flip_x = 0.0;
uniform float soft_fade_dist = 10.0;
uniform float mobile_fast = 0.0;
uniform vec3 sun_dir_world = vec3(0.45, 0.78, 0.43);
uniform vec3 sun_col : source_color = vec3(1.22, 1.10, 0.94);
uniform vec3 ambient_col : source_color = vec3(0.22, 0.25, 0.30);

varying vec3 v_right_w;
varying vec3 v_up_w;
varying vec3 v_fwd_w;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float c = cos(roll_angle);
	float s = sin(roll_angle);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 cam_up_w = normalize(MAIN_CAM_INV_VIEW_MATRIX[1].xyz);
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(dot(fwd_w, cam_up_w)) > 0.985 ? normalize(MAIN_CAM_INV_VIEW_MATRIX[0].xyz) : cam_up_w;
	vec3 base_right = normalize(cross(ref_up, fwd_w));
	vec3 base_up = cross(fwd_w, base_right);
	vec3 right_w = base_right * c + base_up * s;
	vec3 up_w = -base_right * s + base_up * c;
	v_right_w = right_w;
	v_up_w = up_w;
	v_fwd_w = fwd_w;
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	float cidx = mod(floor(max(cell_idx, 0.0)), 16.0);
	vec2 local_uv = UV;
	if (flip_x > 0.5) {
		local_uv.x = 1.0 - local_uv.x;
	}
	local_uv = clamp(local_uv, vec2(0.015), vec2(0.985));
	vec2 tile = vec2(mod(cidx, 4.0), floor(cidx * 0.25));
	vec4 tex = texture(puff_tex, (tile + local_uv) * 0.25);
	if (tex.a < 0.015) {
		discard;
	}

	float frag_depth = -VERTEX.z;
	float depth_fade = 1.0;
	if (mobile_fast < 0.5 && soft_fade_dist > 0.05) {
		float raw_d = texture(depth_tex, SCREEN_UV).r;
		if (raw_d > 0.000005) {
			vec4 ndc = vec4(SCREEN_UV * 2.0 - vec2(1.0), raw_d, 1.0);
			vec4 view_pos = INV_PROJECTION_MATRIX * ndc;
			if (abs(view_pos.w) > 0.00001) {
				float scene_depth = -(view_pos.z / view_pos.w);
				depth_fade = smoothstep(0.0, soft_fade_dist, scene_depth - frag_depth);
			}
		}
	}
	float cam_fade = smoothstep(1.6, 7.5, frag_depth);
	float out_alpha = clamp(tex.a * opacity * depth_fade * cam_fade, 0.0, 0.92);
	if (out_alpha < 0.010) {
		discard;
	}

	// Reconstruct true 3D billowing world normal from bf2_smoke_lit_4x4.png (R=nx, G=ny, B=thickness/AO)
	float nx = tex.r * 2.0 - 1.0;
	if (flip_x > 0.5) {
		nx = -nx;
	}
	float ny = tex.g * 2.0 - 1.0;
	float nz = sqrt(max(0.02, 1.0 - clamp(nx * nx + ny * ny, 0.0, 0.98)));
	float thickness = tex.b;
	vec3 n_world = normalize(v_right_w * nx + v_up_w * ny + v_fwd_w * nz);

	vec3 sdir = normalize(sun_dir_world);
	vec3 vdir = normalize(v_fwd_w);
	float ndotl = dot(n_world, sdir);

	// 6-way volumetric sun scatter: bright sunlit cumulus tops, deep shadowed undersides, soft cavity AO!
	float wrap_lit = smoothstep(-0.46, 0.86, ndotl);
	float cavity_ao = mix(1.0, 0.44, thickness);
	float back_dot = max(0.0, dot(-vdir, sdir));
	float silver_lining = pow(back_dot, 3.0) * (1.0 - thickness * 0.72) * 0.62;
	float wisp_rim = (1.0 - thickness) * (0.24 + 0.76 * wrap_lit) * 0.34;
	float hemi = clamp(n_world.y * 0.5 + 0.5, 0.0, 1.0);

	vec3 smoke_albedo = mix(dark_col, lit_col, clamp(0.18 + 0.60 * wrap_lit + 0.22 * hemi, 0.0, 1.0));
	vec3 direct_sun = sun_col * (wrap_lit * cavity_ao * 0.94 + silver_lining + wisp_rim);
	vec3 sky_amb = ambient_col * mix(0.42, 1.06, hemi * (1.0 - thickness * 0.36));
	vec3 col = smoke_albedo * (direct_sun + sky_amb);

	// Warm fiery explosion backlight & inner underside scattering through dense smoke folds
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float bottom_bias = clamp(p.y * 0.55 + 0.55, 0.0, 1.0);
	float inner_scatter = mix(0.42, 1.18, thickness) * (1.0 - smoothstep(0.04, 0.88, r));
	float fire_bounce = inner_scatter * mix(0.55, 1.32, bottom_bias) * ember_amt;
	col += ember_col * fire_bounce * 2.75;

	ALBEDO = col;
	ALPHA = out_alpha;
}
"""

const SEISMIC_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform vec3 ring_col : source_color = vec3(0.24, 0.88, 1.0);

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float outer = exp(-pow((r - 0.86) / 0.065, 2.0)) * 2.6;
	float inner = exp(-pow((r - 0.72) / 0.095, 2.0)) * 0.85;
	float disc_fade = (1.0 - smoothstep(0.0, 0.82, r)) * 0.14;
	float edge_cut = 1.0 - smoothstep(0.95, 1.0, r);
	float fade_out = 1.0 - smoothstep(0.62, 1.0, progress);
	float e = (outer + inner + disc_fade) * edge_cut * fade_out;
	vec3 col = mix(ring_col, vec3(0.92, 0.99, 1.0), clamp(outer * 0.42, 0.0, 0.85));
	ALBEDO = col * e * 3.8;
	ALPHA = clamp(e, 0.0, 0.95);
}
"""

const COMP_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(1.0, 0.12, 0.08);
uniform vec3 core_col : source_color = vec3(1.0, 0.94, 0.90);
uniform float intensity = 6.4;
uniform float is_ribbon = 0.0;

void fragment() {
	float pulse = 0.86 + 0.14 * sin(TIME * 26.0 - UV.y * 34.0);
	float plasma_band = 0.82 + 0.18 * cos(UV.y * 52.0 - TIME * 42.0);
	float core = 0.0;
	float sheath = 0.0;
	if (is_ribbon > 0.5) {
		float across = abs(UV.x * 2.0 - 1.0);
		float edge_fade = 1.0 - smoothstep(0.75, 1.0, across);
		core = exp(-pow(across * 3.8, 2.0)) * edge_fade;
		sheath = exp(-pow(across * 1.65, 2.0)) * edge_fade;
	} else {
		float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
		// Keep forward composite beam blazingly visible even when viewed grazing-angle down -Z from behind!
		float axial_vis = max(ndv, 0.44);
		core = pow(axial_vis, 2.3);
		sheath = pow(axial_vis, 1.15);
	}
	vec3 col = mix(beam_col, core_col, clamp(core * 0.88, 0.0, 0.96));
	ALBEDO = col * (sheath * 0.72 + core * 1.18) * intensity * pulse * plasma_band;
	ALPHA = clamp(sheath, 0.0, 1.0);
}
"""

var player_neutral: bool = false
var _bolts: Array[Dictionary] = []
var _torpedoes: Array[Dictionary] = []
var _muzzle_flashes: Array[Dictionary] = []
var _active_muzzle_lights: int = 0
var _explosions: Array[Dictionary] = []
var _seismic_charges: Array[Dictionary] = []
var _comp_beams: Array[Dictionary] = []
var _targets: Array[Node3D] = []
var _seismic_shader: Shader
var _comp_beam_shader: Shader
var _bolt_shader: Shader
var _bolt_core_shader: Shader
var _muzzle_shader: Shader
var _muzzle_core_shader: Shader
var _era_laser_override: String = ""
var _torp_orb_shader: Shader
var _torp_plume_shader: Shader
var _bolt_mat_cache: Dictionary = {}
var _bolt_core_mat_cache: Dictionary = {}
var _bolt_player_mat_cache: Dictionary = {}
var _bolt_player_core_mat_cache: Dictionary = {}
var _muzzle_mat_cache: Dictionary = {}
var _torp_orb_cache: Dictionary = {}
var _torp_plume_cache: Dictionary = {}
var _torp_trail_mat: StandardMaterial3D
var _bolt_outer_mesh: ArrayMesh
var _bolt_core_mesh: ArrayMesh
var _bolt_player_outer_mesh: ArrayMesh
var _bolt_player_core_mesh: ArrayMesh
var _muzzle_sphere_mesh: SphereMesh
var _muzzle_ray_mesh: QuadMesh
var _torp_inner_mesh: SphereMesh
var _torp_halo_mesh: SphereMesh
var _torp_plume_mesh: CylinderMesh
var _spark_mesh: ArrayMesh
var _shard_mesh: ArrayMesh
var _quad_mesh: QuadMesh
var _shock_plane_mesh: PlaneMesh
var _exp_core_sphere_mesh: SphereMesh
var _exp_lobe_sphere_mesh: SphereMesh
var _exp_shock_torus_mesh: TorusMesh
var _vol_fireball_shader: Shader = null
var _vol_shock_shader: Shader = null
var _exp_flash_shader: Shader = null
var _pyro_shader: Shader
var _soot_shader: Shader
var _pyro_6dir_shader: Shader = null
var _soot_6dir_shader: Shader = null
var _shock_shader: Shader = null
var _anam_glint_shader: Shader = null
var _spark_shader: Shader = null
var _shard_shader: Shader = null
var _shield_ripple_shader: Shader = null
var _shield_ripples: Array[Dictionary] = []
var _shield_ripple_cursor: int = 0
var _shockwave_ring_mesh: ArrayMesh = null
var _shockwave_ring_shader: Shader = null
var _shockwave_rings: Array[Dictionary] = []
var _shockwave_ring_cursor: int = 0
var _bolt_lights: Array[OmniLight3D] = []
var _active_bolt_lights: int = 0
var _bolt_dark_mul: float = 1.45
var _bolt_dark_check_cd: float = 0.0
var _pyro_tex: Texture2D = null
var _puff_tex: Texture2D = null
var _pyro_a_tex: Texture2D = null
var _pyro_b_tex: Texture2D = null
var _pyro_flow_tex: Texture2D = null
var _smoke_a_tex: Texture2D = null
var _smoke_b_tex: Texture2D = null
var _smoke_flow_tex: Texture2D = null
var _use_pyro_6dir: bool = false
var _use_soot_6dir: bool = false
var _smoke_plumes: Array[Dictionary] = []
var _fighter_puffs: Array[Dictionary] = []
var _sun_dir_world: Vector3 = Vector3(0.45, 0.78, 0.43).normalized()
var _sun_col: Color = Color(1.20, 1.08, 0.92)
var _ambient_col: Color = Color(0.20, 0.23, 0.28)
var _smoke_lit_col: Color = Color(0.62, 0.58, 0.54)
var _smoke_dark_col: Color = Color(0.10, 0.095, 0.105)
var _scene_fog_col: Color = Color(0.45, 0.48, 0.52)
var _scene_fog_amt: float = 0.0
var _sun_sync_cd: float = 0.0
var _sun_synced: bool = false
const TORPEDO_TRAIL_MAX: int = 24
const SHIELD_RIPPLE_POOL_SIZE: int = 16
const SHOCKWAVE_RING_POOL_SIZE: int = 8
const BOLT_LIGHT_POOL_DESKTOP: int = 24
const BOLT_LIGHT_POOL_MOBILE: int = 8
const BOLT_LIGHT_MAX_DIST_DESKTOP: float = 480.0
const BOLT_LIGHT_MAX_DIST_MOBILE: float = 290.0
const MAX_EXPLOSIONS_DESKTOP: int = 34
const MAX_EXPLOSIONS_MOBILE: int = 16
const MAX_SMOKE_PLUMES_DESKTOP: int = 24
const MAX_SMOKE_PLUMES_MOBILE: int = 10
const MAX_FIGHTER_PUFFS_DESKTOP: int = 44
const MAX_FIGHTER_PUFFS_MOBILE: int = 16
const BF2_PYRO_ATLAS_PATH: String = "res://assets/vfx/bf2_pyro_8x8.png"
const BF2_SMOKE_LIT_ATLAS_PATH: String = "res://assets/vfx/bf2_smoke_lit_4x4.png"
const SHIELD_RIPPLE_SHADER_PATH: String = "res://assets/shaders/capital_shield_ripple.gdshader"

func _build_spark_needle_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw: float = 0.14
	var tail_w: float = 0.03
	for deg in [0.0, 90.0]:
		var ang: float = deg_to_rad(deg)
		var rx: float = cos(ang)
		var ry: float = sin(ang)
		var p_h0 := Vector3(-rx * hw, -ry * hw, 0.0)
		var p_h1 := Vector3(rx * hw, ry * hw, 0.0)
		var p_t0 := Vector3(-rx * tail_w, -ry * tail_w, 1.0)
		var p_t1 := Vector3(rx * tail_w, ry * tail_w, 1.0)
		var n := Vector3(-ry, rx, 0.0)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(p_h0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(p_h1)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(p_t1)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(p_h0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(p_t1)
		st.set_normal(n); st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(p_t0)
	return st.commit()

func _build_torn_shard_mesh() -> ArrayMesh:
	# Irregular beveled armor hull shard (torn trapezoidal plate, zero plain boxes)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var ring: Array[Vector2] = [
		Vector2(-0.42, -0.48),
		Vector2(0.36, -0.52),
		Vector2(0.54, 0.08),
		Vector2(0.22, 0.56),
		Vector2(-0.34, 0.42),
		Vector2(-0.52, -0.06),
	]
	var cnt: int = ring.size()
	var top_c := Vector3(0.0, 0.11, 0.0)
	var bot_c := Vector3(0.0, -0.11, 0.0)
	var bevel_top: float = 0.065
	var bevel_bot: float = -0.065
	for i in range(cnt):
		var a2: Vector2 = ring[i]
		var b2: Vector2 = ring[(i + 1) % cnt]
		var t_a := Vector3(a2.x * 0.78, 0.11, a2.y * 0.78)
		var t_b := Vector3(b2.x * 0.78, 0.11, b2.y * 0.78)
		var e_at := Vector3(a2.x, bevel_top, a2.y)
		var e_bt := Vector3(b2.x, bevel_top, b2.y)
		var e_ab := Vector3(a2.x, bevel_bot, a2.y)
		var e_bb := Vector3(b2.x, bevel_bot, b2.y)
		var b_a := Vector3(a2.x * 0.78, -0.11, a2.y * 0.78)
		var b_b := Vector3(b2.x * 0.78, -0.11, b2.y * 0.78)
		# Top cap & bevel
		st.add_vertex(top_c); st.add_vertex(t_a); st.add_vertex(t_b)
		st.add_vertex(t_a); st.add_vertex(e_at); st.add_vertex(e_bt)
		st.add_vertex(t_a); st.add_vertex(e_bt); st.add_vertex(t_b)
		# Torn rim
		st.add_vertex(e_at); st.add_vertex(e_ab); st.add_vertex(e_bb)
		st.add_vertex(e_at); st.add_vertex(e_bb); st.add_vertex(e_bt)
		# Bottom bevel & cap
		st.add_vertex(e_ab); st.add_vertex(b_a); st.add_vertex(b_b)
		st.add_vertex(e_ab); st.add_vertex(b_b); st.add_vertex(e_bb)
		st.add_vertex(bot_c); st.add_vertex(b_b); st.add_vertex(b_a)
	st.generate_normals()
	return st.commit()

func _build_crossed_bolt_mesh(bolt_len: float, bolt_w: float, z_start: float = 0.0, tapered: bool = false) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw := bolt_w * 0.5
	# Smooth 7-stop aerodynamic plasma lance: wispy tail (u=0) -> taut shaft -> crisp needle tip (u=1)
	var z_stops: PackedFloat32Array = PackedFloat32Array([0.0, 0.14, 0.35, 0.65, 0.88, 0.96, 1.0]) if tapered else PackedFloat32Array([0.0, 1.0])
	var w_stops: PackedFloat32Array = PackedFloat32Array([0.14, 0.54, 0.84, 0.96, 1.0, 0.62, 0.12]) if tapered else PackedFloat32Array([1.0, 1.0])
	for deg in [0.0, 60.0, 120.0]:
		var ang := deg_to_rad(deg)
		var cx := cos(ang)
		var sy := sin(ang)
		var n := Vector3(-sy, cx, 0.0)
		for si in range(z_stops.size() - 1):
			var u0: float = z_stops[si]
			var u1: float = z_stops[si + 1]
			var hw0: float = hw * w_stops[si]
			var hw1: float = hw * w_stops[si + 1]
			var z0: float = z_start - bolt_len * u0
			var z1: float = z_start - bolt_len * u1
			var p00 := Vector3(-cx * hw0, -sy * hw0, z0)
			var p10 := Vector3(cx * hw0, sy * hw0, z0)
			var p01 := Vector3(-cx * hw1, -sy * hw1, z1)
			var p11 := Vector3(cx * hw1, sy * hw1, z1)
			st.set_normal(n); st.set_uv(Vector2(0.0, u0)); st.add_vertex(p00)
			st.set_normal(n); st.set_uv(Vector2(1.0, u0)); st.add_vertex(p10)
			st.set_normal(n); st.set_uv(Vector2(1.0, u1)); st.add_vertex(p11)
			st.set_normal(n); st.set_uv(Vector2(0.0, u0)); st.add_vertex(p00)
			st.set_normal(n); st.set_uv(Vector2(1.0, u1)); st.add_vertex(p11)
			st.set_normal(n); st.set_uv(Vector2(0.0, u1)); st.add_vertex(p01)
	return st.commit()

func _ready() -> void:
	# Film-reference razor-sleek tapered plasma lances (outer bloom sheath + hair-thin incandescent filament core)
	_bolt_outer_mesh = _build_crossed_bolt_mesh(26.0, 0.86, 0.0, true)
	_bolt_core_mesh = _build_crossed_bolt_mesh(23.8, 0.26, -1.8, true)
	_bolt_player_outer_mesh = _build_crossed_bolt_mesh(26.0, 0.68, 0.0, true)
	_bolt_player_core_mesh = _build_crossed_bolt_mesh(23.8, 0.22, -1.8, true)
	_muzzle_sphere_mesh = SphereMesh.new()
	_muzzle_sphere_mesh.radius = 0.14
	_muzzle_sphere_mesh.height = 0.28
	_muzzle_sphere_mesh.radial_segments = 24
	_muzzle_sphere_mesh.rings = 12
	_muzzle_ray_mesh = QuadMesh.new()
	_muzzle_ray_mesh.size = Vector2(1.44, 1.44)
	_torp_inner_mesh = SphereMesh.new()
	_torp_inner_mesh.radius = 0.85
	_torp_inner_mesh.height = 1.70
	_torp_inner_mesh.radial_segments = 16
	_torp_inner_mesh.rings = 10
	_torp_halo_mesh = SphereMesh.new()
	_torp_halo_mesh.radius = 2.15
	_torp_halo_mesh.height = 4.30
	_torp_halo_mesh.radial_segments = 16
	_torp_halo_mesh.rings = 10
	_torp_plume_mesh = CylinderMesh.new()
	_torp_plume_mesh.top_radius = 0.04
	_torp_plume_mesh.bottom_radius = 0.56
	_torp_plume_mesh.height = 8.5
	_torp_plume_mesh.radial_segments = 16
	_torp_plume_mesh.cap_top = false
	_torp_plume_mesh.cap_bottom = false
	_spark_mesh = _build_spark_needle_mesh()
	_shard_mesh = _build_torn_shard_mesh()
	_quad_mesh = QuadMesh.new()
	_quad_mesh.size = Vector2(1.0, 1.0)
	_shock_plane_mesh = PlaneMesh.new()
	_shock_plane_mesh.size = Vector2(2.0, 2.0)
	_exp_core_sphere_mesh = SphereMesh.new()
	_exp_core_sphere_mesh.radius = 1.0
	_exp_core_sphere_mesh.height = 2.0
	_exp_core_sphere_mesh.radial_segments = 24
	_exp_core_sphere_mesh.rings = 14
	_exp_lobe_sphere_mesh = SphereMesh.new()
	_exp_lobe_sphere_mesh.radius = 1.0
	_exp_lobe_sphere_mesh.height = 2.0
	_exp_lobe_sphere_mesh.radial_segments = 16
	_exp_lobe_sphere_mesh.rings = 10
	_exp_shock_torus_mesh = TorusMesh.new()
	_exp_shock_torus_mesh.inner_radius = 0.84
	_exp_shock_torus_mesh.outer_radius = 1.0
	_exp_shock_torus_mesh.rings = 32
	_exp_shock_torus_mesh.ring_segments = 12

	_torp_trail_mat = StandardMaterial3D.new()
	_torp_trail_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_torp_trail_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_torp_trail_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_torp_trail_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_torp_trail_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_torp_trail_mat.vertex_color_use_as_albedo = true
	_torp_trail_mat.disable_fog = true

	_bolt_shader = Shader.new()
	_bolt_shader.code = LASER_BOLT_SHADER
	_bolt_core_shader = Shader.new()
	_bolt_core_shader.code = LASER_BOLT_CORE_SHADER
	_muzzle_shader = Shader.new()
	_muzzle_shader.code = MUZZLE_FLASH_SHADER
	_muzzle_core_shader = Shader.new()
	_muzzle_core_shader.code = MUZZLE_CORE_3D_SHADER
	_torp_orb_shader = Shader.new()
	_torp_orb_shader.code = TORPEDO_ORB_SHADER
	_torp_plume_shader = Shader.new()
	_torp_plume_shader.code = TORPEDO_PLUME_SHADER
	_vol_fireball_shader = Shader.new()
	_vol_fireball_shader.code = VOLUMETRIC_FIREBALL_3D_SHADER
	_vol_shock_shader = Shader.new()
	_vol_shock_shader.code = VOLUMETRIC_SHOCK_TORUS_SHADER
	_exp_flash_shader = Shader.new()
	_exp_flash_shader.code = EXP_FLASH_3D_SHADER
	_pyro_shader = Shader.new()
	_pyro_shader.code = PYRO_FLIPBOOK_SHADER
	_soot_shader = Shader.new()
	_soot_shader.code = SOOT_BILLBOARD_SHADER
	_pyro_6dir_shader = Shader.new()
	_pyro_6dir_shader.code = PYRO_6DIR_SHADER
	_soot_6dir_shader = Shader.new()
	_soot_6dir_shader.code = SOOT_6DIR_SHADER
	_shock_shader = Shader.new()
	_shock_shader.code = EXPLOSION_SHOCK_SHADER
	_anam_glint_shader = Shader.new()
	_anam_glint_shader.code = ANAMORPHIC_GLINT_SHADER
	_spark_shader = Shader.new()
	_spark_shader.code = SPARK_NEEDLE_SHADER
	_shard_shader = Shader.new()
	_shard_shader.code = SHARD_MOLTEN_SHADER
	_seismic_shader = Shader.new()
	_seismic_shader.code = SEISMIC_RING_SHADER
	_comp_beam_shader = Shader.new()
	_comp_beam_shader.code = COMP_BEAM_SHADER
	_init_shield_ripple_pool()
	_init_shockwave_ring_pool()
	_init_bolt_light_pool()
	_ensure_vfx_textures()
	call_deferred("_refresh_scene_sun_lighting", 0.0, true)

func _init_bolt_light_pool() -> void:
	for ol_old in _bolt_lights:
		if ol_old != null and is_instance_valid(ol_old):
			ol_old.queue_free()
	_bolt_lights.clear()
	_active_bolt_lights = 0
	for i in range(BOLT_LIGHT_POOL_DESKTOP):
		var ol := OmniLight3D.new()
		ol.name = "BlasterBoltLight_%d" % i
		ol.shadow_enabled = false
		ol.light_volumetric_fog_energy = 0.0
		ol.light_indirect_energy = 0.0
		ol.light_specular = 2.15
		ol.omni_attenuation = 1.75
		ol.omni_range = 48.0
		ol.light_energy = 0.0
		ol.visible = false
		add_child(ol)
		_bolt_lights.append(ol)

func get_bolt_light_pool_size() -> int:
	return _bolt_lights.size()

func get_active_bolt_light_count() -> int:
	return _active_bolt_lights

func get_bolt_dark_multiplier() -> float:
	return _bolt_dark_mul

func _refresh_bolt_dark_mul(delta: float) -> void:
	_bolt_dark_check_cd -= delta
	if _bolt_dark_check_cd > 0.0:
		return
	_bolt_dark_check_cd = 0.45
	var base_mul: float = 1.38
	var tid: String = ""
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null and cfx.get("_active_theater") != null:
		tid = str(cfx.get("_active_theater")).to_lower()
	if tid in ["umbara", "exegol", "mandalore", "mustafar", "kamino", "sullust", "starkiller"]:
		base_mul = 1.78
	elif tid == "death_star":
		base_mul = 1.18
	elif tid in ["coruscant", "endor", "endor_executor", "death_star_2", "hoth_asteroids", "yavin", "scarif_orbit", "geonosis_rings", "star_forge", "balmorra", "jade_moon", "bespin_sunset", "naboo", "fondor", "lucrehulk_dock", "atollon", "vong_coruscant", "supremacy_dqar"]:
		base_mul = 1.28
	elif tid in ["scarif", "tatooine", "hoth", "geonosis", "bespin_day", "jakku", "mon_cala", "mon_calamari", "kessel", "corellia", "chandrila", "thyferra"]:
		base_mul = 1.08
	# Also adapt dynamically to actual scene key DirectionalLight3D energy (e.g. Starkiller drain or surface->orbit shift)
	var parent_n: Node = get_parent()
	if parent_n != null:
		var max_sun_e: float = -1.0
		for ch in parent_n.get_children():
			if ch is DirectionalLight3D and (ch as DirectionalLight3D).visible:
				max_sun_e = maxf(max_sun_e, (ch as DirectionalLight3D).light_energy)
		if max_sun_e >= 0.0:
			var sun_dark_bonus: float = clampf((2.45 - max_sun_e) * 0.24, 0.0, 0.42)
			base_mul += sun_dark_bonus
	_bolt_dark_mul = clampf(base_mul, 1.0, 2.15)

func _get_squadron_state() -> Node:
	return get_node_or_null("/root/SquadronState")

func _get_cinema_fx() -> Node:
	return get_node_or_null("/root/CinemaFX")

func _get_flight_audio() -> Node:
	return get_node_or_null("/root/FlightAudio")

func _get_ship_catalog() -> Node:
	return get_node_or_null("/root/ShipCatalog")

func _is_mobile_mode_safe() -> bool:
	var ss: Node = _get_squadron_state()
	if ss != null and ss.has_method("is_mobile_mode"):
		return bool(ss.call("is_mobile_mode"))
	return false

func _is_mobile_perf_safe() -> bool:
	var ss: Node = _get_squadron_state()
	if ss != null and ss.has_method("is_mobile_mode") and bool(ss.call("is_mobile_mode")):
		return str(ss.get("mobile_gfx_quality")) == "performance"
	return false

func set_era_laser_profile(era_id: String) -> void:
	_era_laser_override = era_id.strip_edges().to_lower()

func get_active_era_laser_profile() -> String:
	var raw_era: String = _era_laser_override
	if raw_era == "":
		var ss: Node = _get_squadron_state()
		if ss != null:
			var map_id: String = str(ss.get("selected_map_id")).to_lower()
			if map_id in ["starkiller_base", "starkiller", "supremacy_dqar", "exegol", "sinta_glacier", "crait", "takodana", "dqar"]:
				return "sequel"
			raw_era = str(ss.get("selected_era")).to_lower()
	if raw_era in ["sequel", "tfa", "tlj", "tros", "resistance", "first_order"]:
		return "sequel"
	if raw_era in ["clone_wars", "prequel", "tcw", "republic", "cis"]:
		return "clone_wars"
	if raw_era in ["old_republic", "kotor", "swtor"]:
		return "old_republic"
	return "gcw"

func get_era_laser_profile_spec(era_id: String = "") -> Dictionary:
	var eid: String = era_id.strip_edges().to_lower() if era_id != "" else get_active_era_laser_profile()
	if eid == "sequel":
		# TFA / TLJ / TROS (Takodana T-70 reference): ultra-razor-slim white needle + deep ruby-crimson/lime-emerald halo
		return {
			"era": "sequel",
			"width_scale": 0.58,
			"sheath_w_boost": 1.62,
			"core_width_scale": 0.38,
			"len_scale": 1.22,
			"outer_gain": 3.55,
			"core_gain": 4.2,
			"outer_core_scale": 6.8,
			"outer_sheath_scale": 2.40,
			"outer_halo_scale": 1.85,
			"core_core_scale": 2.95,
			"core_sheath_scale": 5.5,
			"ripple_amp": 0.036,
			"ripple_freq": 26.0,
			"tail_softness": 0.38,
			"muzzle_core_scale": 0.62,
			"muzzle_halo_scale": 0.88,
			"muzzle_gain": 4.4,
			"muzzle_glint": 0.18,
			"muzzle_embers": true,
		}
	if eid == "clone_wars" or eid == "old_republic":
		# Prequel Trilogy / TCW / KOTOR: energetic high-voltage plasma lances with lively electric core shimmer
		return {
			"era": eid,
			"width_scale": 0.72,
			"sheath_w_boost": 1.56,
			"core_width_scale": 0.46,
			"len_scale": 1.10,
			"outer_gain": 3.70,
			"core_gain": 4.4,
			"outer_core_scale": 5.8,
			"outer_sheath_scale": 2.20,
			"outer_halo_scale": 1.72,
			"core_core_scale": 2.65,
			"core_sheath_scale": 4.8,
			"ripple_amp": 0.078,
			"ripple_freq": 32.0,
			"tail_softness": 0.34,
			"muzzle_core_scale": 0.72,
			"muzzle_halo_scale": 0.96,
			"muzzle_gain": 4.6,
			"muzzle_glint": 0.28,
			"muzzle_embers": false,
		}
	# Original Trilogy / Rogue One (GCW): iconic ILM optical rotoscope crisp white filament + warm scarlet / electric emerald
	return {
		"era": "gcw",
		"width_scale": 0.68,
		"sheath_w_boost": 1.58,
		"core_width_scale": 0.42,
		"len_scale": 1.04,
		"outer_gain": 3.65,
		"core_gain": 4.3,
		"outer_core_scale": 6.2,
		"outer_sheath_scale": 2.30,
		"outer_halo_scale": 1.80,
		"core_core_scale": 2.75,
		"core_sheath_scale": 5.0,
		"ripple_amp": 0.025,
		"ripple_freq": 18.0,
		"tail_softness": 0.30,
		"muzzle_core_scale": 0.68,
		"muzzle_halo_scale": 0.92,
		"muzzle_gain": 4.5,
		"muzzle_glint": 0.24,
		"muzzle_embers": false,
	}

func _grade_bolt_colors(col: Color, era_id: String, is_ion: bool) -> Dictionary:
	if is_ion:
		return {
			"sheath": Color(0.05, 0.66, 1.0),
			"core": Color(0.92, 0.99, 1.0),
			"light": Color(0.24, 0.84, 1.0),
		}
	var r: float = col.r
	var g: float = col.g
	var b: float = col.b
	# Classify chromatic laser family and enforce hyper-saturated optical bloom sheath (prevents AgX pastel washout!)
	var is_red: bool = (r > 0.72 and g < 0.36 and b < 0.32)
	var is_orange: bool = (r > 0.78 and g >= 0.36 and g < 0.72 and b < 0.34)
	var is_green: bool = (g > 0.72 and r < 0.45 and b < 0.58)
	var is_blue: bool = (b > 0.72 and r < 0.46 and g < 0.92)
	var is_purple: bool = (r > 0.48 and b > 0.72 and g < 0.45)

	var sheath_c: Color = col
	var core_c: Color = Color(1.0, 0.99, 0.96)
	var light_c: Color = col
	if is_red:
		if era_id == "sequel":
			# TFA Takodana jewel-deep ruby-crimson optical glow around razor white filament
			sheath_c = Color(1.0, 0.008, 0.024)
			core_c = Color(1.0, 0.97, 0.96)
			light_c = Color(1.0, 0.05, 0.08)
		elif era_id == "clone_wars" or era_id == "old_republic":
			# Fiery CIS / Sith scarlet-orange plasma
			sheath_c = Color(1.0, 0.068, 0.008)
			core_c = Color(1.0, 0.97, 0.88)
			light_c = Color(1.0, 0.14, 0.03)
		else:
			# Classic OT ILM warm scarlet-red optical rotoscope (cuts crisply across bright sunlit clouds!)
			sheath_c = Color(1.0, 0.022, 0.012)
			core_c = Color(1.0, 0.98, 0.94)
			light_c = Color(1.0, 0.08, 0.04)
	elif is_green:
		if era_id == "sequel":
			# Searing First Order lime-emerald
			sheath_c = Color(0.055, 1.0, 0.065)
			core_c = Color(0.95, 1.0, 0.92)
			light_c = Color(0.10, 1.0, 0.12)
		elif era_id == "clone_wars" or era_id == "old_republic":
			# Radiant LAAT / Jedi emerald-jade
			sheath_c = Color(0.020, 1.0, 0.14)
			core_c = Color(0.93, 1.0, 0.95)
			light_c = Color(0.06, 1.0, 0.22)
		else:
			# Classic Battlefront / OT TIE Fighter electric emerald-green (vivid bounce-light on grey metallic hulls!)
			sheath_c = Color(0.012, 1.0, 0.075)
			core_c = Color(0.94, 1.0, 0.94)
			light_c = Color(0.04, 1.0, 0.15)
	elif is_blue:
		if era_id == "clone_wars" or era_id == "old_republic":
			# Vivid Republic sapphire-cobalt plasma (ARC-170, TX-130, Z-95, Aurek)
			sheath_c = Color(0.014, 0.34, 1.0)
			core_c = Color(0.92, 0.98, 1.0)
			light_c = Color(0.06, 0.44, 1.0)
		else:
			sheath_c = Color(0.020, 0.48, 1.0)
			core_c = Color(0.93, 0.98, 1.0)
			light_c = Color(0.08, 0.58, 1.0)
	elif is_purple:
		sheath_c = Color(0.58, 0.09, 1.0)
		core_c = Color(0.98, 0.94, 1.0)
		light_c = Color(0.68, 0.28, 1.0)
	elif is_orange:
		sheath_c = Color(1.0, 0.26, 0.03)
		core_c = Color(1.0, 0.98, 0.88)
		light_c = Color(1.0, 0.42, 0.14)
	else:
		# Preserve any custom hue while deepening optical chromatic saturation
		var max_c: float = maxf(maxf(r, g), maxf(b, 0.001))
		sheath_c = Color(pow(clampf(r / max_c, 0.0, 1.0), 1.65), pow(clampf(g / max_c, 0.0, 1.0), 1.65), pow(clampf(b / max_c, 0.0, 1.0), 1.65))
		core_c = sheath_c.lerp(Color(1.0, 0.99, 0.97), 0.90)
		light_c = col
	return {"sheath": sheath_c, "core": core_c, "light": light_c}

func _update_bolt_lights(cam: Camera3D) -> void:
	if _bolt_lights.is_empty():
		_init_bolt_light_pool()
	if _bolts.is_empty():
		if _active_bolt_lights > 0:
			for ol in _bolt_lights:
				if ol != null and is_instance_valid(ol) and ol.visible:
					ol.visible = false
					ol.light_energy = 0.0
			_active_bolt_lights = 0
		return

	var is_mob: bool = _is_mobile_mode_safe()
	var cfx_n: Node = _get_cinema_fx()
	var mob_slots: int = BOLT_LIGHT_POOL_DESKTOP
	if is_mob:
		mob_slots = int((cfx_n.call("get_mobile_gfx_spec") as Dictionary).get("bolt_lights", BOLT_LIGHT_POOL_MOBILE)) if (cfx_n != null and cfx_n.has_method("get_mobile_gfx_spec")) else BOLT_LIGHT_POOL_MOBILE
	var max_slots: int = mini(mob_slots, _bolt_lights.size())
	if max_slots <= 0:
		if _active_bolt_lights > 0:
			for ol in _bolt_lights:
				if ol != null and is_instance_valid(ol) and ol.visible:
					ol.visible = false
					ol.light_energy = 0.0
			_active_bolt_lights = 0
		return
	var max_dist: float = BOLT_LIGHT_MAX_DIST_MOBILE if is_mob else BOLT_LIGHT_MAX_DIST_DESKTOP
	var has_cam: bool = (cam != null and is_instance_valid(cam))
	var cam_pos: Vector3 = cam.global_position if has_cam else Vector3.ZERO
	var cam_fwd: Vector3 = (-cam.global_transform.basis.z).normalized() if has_cam else Vector3.FORWARD

	var cands: Array[Dictionary] = []
	for b in _bolts:
		var holder: Node3D = b["node"] as Node3D
		if holder == null or not is_instance_valid(holder):
			continue
		var vel_v: Vector3 = b["vel"] as Vector3
		var b_dir: Vector3 = vel_v.normalized() if vel_v.length_squared() > 0.0001 else (-holder.global_transform.basis.z)
		var len_m: float = float(b.get("len_m", 36.0))
		var len_mul: float = float(b.get("len_mul", 1.0))
		var width_mul: float = float(b.get("width_mul", 1.0))
		# Bolt mesh extends along holder -Z (0 to -len_m): place light at geometric midpoint of glowing plasma streak
		var mid_pos: Vector3 = holder.global_position + b_dir * (len_m * 0.5)
		var dist: float = cam_pos.distance_to(mid_pos)
		if has_cam and dist > max_dist:
			continue
		var fwd_dot: float = 1.0
		if has_cam and dist > 0.5:
			fwd_dot = ((mid_pos - cam_pos) / dist).dot(cam_fwd)
			if fwd_dot < -0.25 and dist > 95.0:
				continue
		var life_rem: float = float(b["life"])
		var life_fade: float = clampf(life_rem / 0.28, 0.0, 1.0)
		var view_w: float = clampf(fwd_dot * 0.65 + 0.58, 0.18, 1.25)
		var heavy_w: float = 1.0 + clampf((len_mul - 1.0) * 0.48, 0.0, 1.25)
		var player_w: float = 1.48 if bool(b["is_player"]) else 1.0
		var score: float = (1000.0 / (dist + 22.0)) * view_w * heavy_w * player_w
		cands.append({
			"pos": mid_pos,
			"col": b.get("col", Color(1.0, 0.24, 0.18)) as Color,
			"len_mul": len_mul,
			"width_mul": width_mul,
			"dist": dist,
			"life_fade": life_fade,
			"score": score,
		})

	if cands.size() > 1:
		cands.sort_custom(func(a: Dictionary, b_d: Dictionary) -> bool:
			return float(a["score"]) > float(b_d["score"])
		)

	# Greedy spatial clustering merges tight dual/quad wing salvos of matching color into one richer light pool
	var clusters: Array[Dictionary] = []
	for c in cands:
		var cpos: Vector3 = c["pos"] as Vector3
		var ccol: Color = c["col"] as Color
		var clen: float = float(c["len_mul"])
		var cwid: float = float(c["width_mul"])
		var cdist: float = float(c["dist"])
		var clife: float = float(c["life_fade"])
		var merge_r: float = 18.0 * maxf(1.0, clen * 0.55)
		var merge_r2: float = merge_r * merge_r
		var merged: bool = false
		for cl in clusters:
			var cl_col: Color = cl["col"] as Color
			var col_diff: float = absf(ccol.r - cl_col.r) + absf(ccol.g - cl_col.g) + absf(ccol.b - cl_col.b)
			if col_diff > 0.45:
				continue
			var cl_pos: Vector3 = cl["pos"] as Vector3
			if cl_pos.distance_squared_to(cpos) <= merge_r2:
				var cnt_prev: int = int(cl["count"])
				var cnt_new: int = cnt_prev + 1
				cl["pos"] = (cl_pos * float(cnt_prev) + cpos) / float(cnt_new)
				cl["count"] = cnt_new
				cl["len_mul"] = maxf(float(cl["len_mul"]), clen)
				cl["width_mul"] = maxf(float(cl["width_mul"]), cwid)
				cl["dist"] = minf(float(cl["dist"]), cdist)
				cl["life_fade"] = maxf(float(cl["life_fade"]), clife)
				merged = true
				break
		if not merged and clusters.size() < max_slots:
			clusters.append({
				"pos": cpos,
				"col": ccol,
				"len_mul": clen,
				"width_mul": cwid,
				"dist": cdist,
				"life_fade": clife,
				"count": 1,
			})

	var dark_range_mul: float = lerpf(1.0, 1.26, clampf((_bolt_dark_mul - 1.0) / 0.85, 0.0, 1.0))
	var active_n: int = clusters.size()
	for idx in range(_bolt_lights.size()):
		var ol: OmniLight3D = _bolt_lights[idx]
		if ol == null or not is_instance_valid(ol):
			continue
		if idx < active_n:
			var cl: Dictionary = clusters[idx]
			var cnt_f: float = float(mini(int(cl["count"]), 4) - 1)
			var salvo_boost: float = 1.0 + cnt_f * 0.28
			var heavy_scale: float = clampf(0.84 + float(cl["len_mul"]) * 0.28 + float(cl["width_mul"]) * 0.14, 1.0, 2.40)
			var dist_fade: float = 1.0
			var near_hull_boost: float = 1.0
			if has_cam:
				var cl_d: float = float(cl["dist"])
				dist_fade = clampf(1.0 - maxf(0.0, cl_d - max_dist * 0.68) / maxf(1.0, max_dist * 0.32), 0.0, 1.0)
				# Battlefront hull-graze bounce light: bolts streaking past nearby ships cast vivid saturated glow onto metallic plating
				near_hull_boost = lerpf(1.48, 1.0, clampf((cl_d - 16.0) / 72.0, 0.0, 1.0))
			var energy_val: float = clampf(7.8 * heavy_scale * salvo_boost * _bolt_dark_mul * near_hull_boost * dist_fade * float(cl["life_fade"]), 0.0, 19.5)
			var range_val: float = clampf(38.0 * heavy_scale * (1.0 + cnt_f * 0.08) * dark_range_mul, 28.0, 74.0)
			ol.global_position = cl["pos"] as Vector3
			ol.light_color = cl["col"] as Color
			ol.omni_range = range_val
			ol.light_energy = energy_val
			ol.visible = energy_val > 0.05
		elif ol.visible:
			ol.visible = false
			ol.light_energy = 0.0
	_active_bolt_lights = active_n

func _init_shield_ripple_pool() -> void:
	if _shield_ripple_shader == null:
		if ResourceLoader.exists(SHIELD_RIPPLE_SHADER_PATH):
			var loaded_sh: Resource = ResourceLoader.load(SHIELD_RIPPLE_SHADER_PATH)
			if loaded_sh is Shader:
				_shield_ripple_shader = loaded_sh as Shader
		if _shield_ripple_shader == null:
			_shield_ripple_shader = _shock_shader
	_shield_ripples.clear()
	_shield_ripple_cursor = 0
	for i in range(SHIELD_RIPPLE_POOL_SIZE):
		var mi: MeshInstance3D = MeshInstance3D.new()
		mi.name = "CapitalShieldRipple_%d" % i
		mi.mesh = _quad_mesh
		var smat: ShaderMaterial = ShaderMaterial.new()
		smat.shader = _shield_ripple_shader
		smat.set_shader_parameter("progress", 0.0)
		smat.set_shader_parameter("shield_col", Color(0.22, 0.78, 1.0))
		mi.material_override = smat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		add_child(mi)
		_shield_ripples.append({
			"node": mi,
			"mat": smat,
			"active": false,
			"t": 0.0,
			"dur": 0.42,
			"radius": 24.0,
		})

func spawn_shield_ripple(pos: Vector3, normal: Vector3, radius: float, col: Color = Color(0.22, 0.78, 1.0)) -> void:
	if _shield_ripples.is_empty():
		_init_shield_ripple_pool()
	if _shield_ripples.is_empty():
		return
	var slot: Dictionary = _shield_ripples[_shield_ripple_cursor]
	_shield_ripple_cursor = (_shield_ripple_cursor + 1) % _shield_ripples.size()

	var n_dir: Vector3 = normal.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.UP
	var ref_up: Vector3 = Vector3.UP if absf(n_dir.y) < 0.96 else Vector3.RIGHT
	var right_v: Vector3 = ref_up.cross(n_dir).normalized()
	var up_v: Vector3 = n_dir.cross(right_v).normalized()
	var b: Basis = Basis(right_v, up_v, n_dir).orthonormalized()

	var mi: MeshInstance3D = slot["node"] as MeshInstance3D
	var smat: ShaderMaterial = slot["mat"] as ShaderMaterial
	var eff_r: float = clampf(radius, 6.0, 95.0)
	mi.global_transform = Transform3D(b, pos + n_dir * 1.15)
	var init_s: float = eff_r * 0.35 * 2.0
	mi.scale = Vector3(init_s, init_s, 1.0)
	mi.visible = true
	smat.set_shader_parameter("progress", 0.0)
	smat.set_shader_parameter("shield_col", col)

	slot["active"] = true
	slot["t"] = 0.0
	slot["dur"] = 0.42
	slot["radius"] = eff_r

func _build_shockwave_ring_mesh(radial_segs: int = 48, profile_segs: int = 12) -> ArrayMesh:
	# 48-segment sculpted volumetric annular shockwave torus-disc (smooth analytic normals)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var r_segs: int = maxi(48, radial_segs)
	var p_segs: int = maxi(8, profile_segs)
	var r_center: float = 0.90
	var r_half: float = 0.10
	var y_half: float = 0.038
	for ri in range(r_segs):
		var u0: float = float(ri) / float(r_segs)
		var u1: float = float(ri + 1) / float(r_segs)
		var th0: float = u0 * TAU
		var th1: float = u1 * TAU
		var ct0: float = cos(th0); var st0: float = sin(th0)
		var ct1: float = cos(th1); var st1: float = sin(th1)
		for pi in range(p_segs):
			var ph0: float = (float(pi) / float(p_segs)) * TAU
			var ph1: float = (float(pi + 1) / float(p_segs)) * TAU
			var cp0: float = cos(ph0); var sp0: float = sin(ph0)
			var cp1: float = cos(ph1); var sp1: float = sin(ph1)

			var rad0: float = r_center + r_half * cp0
			var rad1: float = r_center + r_half * cp1
			var y0: float = y_half * sp0
			var y1: float = y_half * sp1
			var rv0: float = clampf((rad0 - (r_center - r_half)) / maxf(0.001, r_half * 2.0), 0.0, 1.0)
			var rv1: float = clampf((rad1 - (r_center - r_half)) / maxf(0.001, r_half * 2.0), 0.0, 1.0)

			var p00 := Vector3(ct0 * rad0, y0, st0 * rad0)
			var p10 := Vector3(ct1 * rad0, y0, st1 * rad0)
			var p01 := Vector3(ct0 * rad1, y1, st0 * rad1)
			var p11 := Vector3(ct1 * rad1, y1, st1 * rad1)

			var n00 := Vector3(ct0 * cp0, sp0 * 2.1, st0 * cp0).normalized()
			var n10 := Vector3(ct1 * cp0, sp0 * 2.1, st1 * cp0).normalized()
			var n01 := Vector3(ct0 * cp1, sp1 * 2.1, st0 * cp1).normalized()
			var n11 := Vector3(ct1 * cp1, sp1 * 2.1, st1 * cp1).normalized()

			st.set_normal(n00); st.set_uv(Vector2(u0, rv0)); st.add_vertex(p00)
			st.set_normal(n10); st.set_uv(Vector2(u1, rv0)); st.add_vertex(p10)
			st.set_normal(n11); st.set_uv(Vector2(u1, rv1)); st.add_vertex(p11)

			st.set_normal(n00); st.set_uv(Vector2(u0, rv0)); st.add_vertex(p00)
			st.set_normal(n11); st.set_uv(Vector2(u1, rv1)); st.add_vertex(p11)
			st.set_normal(n01); st.set_uv(Vector2(u0, rv1)); st.add_vertex(p01)
	return st.commit()

func _init_shockwave_ring_pool() -> void:
	if _shockwave_ring_mesh == null:
		_shockwave_ring_mesh = _build_shockwave_ring_mesh(48, 12)
	if _shockwave_ring_shader == null:
		_shockwave_ring_shader = Shader.new()
		_shockwave_ring_shader.code = POOLED_SHOCKWAVE_RING_SHADER
	for old_sr in _shockwave_rings:
		var old_n: MeshInstance3D = old_sr.get("node", null) as MeshInstance3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
	_shockwave_rings.clear()
	_shockwave_ring_cursor = 0
	for i in range(SHOCKWAVE_RING_POOL_SIZE):
		var mi := MeshInstance3D.new()
		mi.name = "VolumetricShockwaveRing_%d" % i
		mi.mesh = _shockwave_ring_mesh
		var rmat := ShaderMaterial.new()
		rmat.shader = _shockwave_ring_shader
		rmat.render_priority = 3
		rmat.set_shader_parameter("progress", 0.0)
		rmat.set_shader_parameter("ring_col", Color(0.58, 0.88, 1.0))
		rmat.set_shader_parameter("ring_thickness", 0.22)
		rmat.set_shader_parameter("intensity", 0.92)
		rmat.set_shader_parameter("seed_v", float(i) * 2.17)
		mi.material_override = rmat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		add_child(mi)
		_shockwave_rings.append({
			"node": mi,
			"mat": rmat,
			"active": false,
			"t": 0.0,
			"dur": 0.55,
			"max_radius": 24.0,
			"thickness": 0.22,
		})

func spawn_shockwave_ring(
	pos: Vector3,
	normal: Vector3,
	max_radius: float,
	col: Color = Color(0.58, 0.88, 1.0),
	duration: float = 0.55,
	ring_thickness: float = 0.22
) -> void:
	if _shockwave_rings.is_empty():
		_init_shockwave_ring_pool()
	if _shockwave_rings.is_empty():
		return
	var slot: Dictionary = _shockwave_rings[_shockwave_ring_cursor]
	_shockwave_ring_cursor = (_shockwave_ring_cursor + 1) % _shockwave_rings.size()

	var n_dir: Vector3 = normal.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.UP
	var ref_v: Vector3 = Vector3.RIGHT if absf(n_dir.y) > 0.94 else Vector3.UP
	var x_v: Vector3 = n_dir.cross(ref_v).normalized()
	var z_v: Vector3 = x_v.cross(n_dir).normalized()
	var b: Basis = Basis(x_v, n_dir, z_v).orthonormalized()

	var eff_r: float = clampf(max_radius, 4.0, 320.0)
	var eff_dur: float = clampf(duration, 0.16, 2.2)
	var eff_thick: float = clampf(ring_thickness, 0.06, 0.65)
	var mi: MeshInstance3D = slot["node"] as MeshInstance3D
	var rmat: ShaderMaterial = slot["mat"] as ShaderMaterial
	mi.global_transform = Transform3D(b, pos)
	var init_r: float = eff_r * 0.10
	mi.scale = Vector3(init_r, eff_r * eff_thick * 1.15, init_r)
	mi.visible = true
	rmat.set_shader_parameter("progress", 0.0)
	rmat.set_shader_parameter("ring_col", col)
	rmat.set_shader_parameter("ring_thickness", eff_thick)
	rmat.set_shader_parameter("intensity", 0.94 if eff_r < 32.0 else 0.84)
	rmat.set_shader_parameter("seed_v", randf_range(0.0, TAU))

	slot["active"] = true
	slot["t"] = 0.0
	slot["dur"] = eff_dur
	slot["max_radius"] = eff_r
	slot["thickness"] = eff_thick

func _col_key(col: Color) -> String:
	return "%d_%d_%d" % [int(roundf(col.r * 20.0)), int(roundf(col.g * 20.0)), int(roundf(col.b * 20.0))]

func _get_bolt_mats(col: Color, is_player: bool = false, era_id: String = "", is_ion: bool = false, is_heavy: bool = false) -> Array[ShaderMaterial]:
	var eid: String = era_id if era_id != "" else get_active_era_laser_profile()
	var spec: Dictionary = get_era_laser_profile_spec(eid)
	var graded: Dictionary = _grade_bolt_colors(col, eid, is_ion)
	var sheath_col: Color = graded["sheath"] as Color
	var core_col: Color = graded["core"] as Color
	var key := "%s_%s_%d_%d" % [eid, _col_key(col), 1 if is_ion else 0, 1 if is_heavy else 0]
	var rip_amp: float = 0.135 if is_ion else float(spec["ripple_amp"])
	var rip_freq: float = 44.0 if is_ion else float(spec["ripple_freq"])
	var heavy_gain: float = 1.14 if is_heavy else 1.0
	var ion_gain: float = 1.12 if is_ion else 1.0
	var tail_soft: float = 0.24 if is_heavy else float(spec["tail_softness"])

	if is_player:
		if not _bolt_player_mat_cache.has(key):
			var pom := ShaderMaterial.new()
			pom.shader = _bolt_shader
			pom.render_priority = 0
			pom.set_shader_parameter("bolt_col", sheath_col)
			pom.set_shader_parameter("core_col", core_col)
			pom.set_shader_parameter("gain", float(spec["outer_gain"]) * heavy_gain * ion_gain)
			pom.set_shader_parameter("core_gain", 1.25)
			pom.set_shader_parameter("sheath_gain", 0.96 if is_ion else 0.92)
			pom.set_shader_parameter("core_scale", float(spec["outer_core_scale"]))
			pom.set_shader_parameter("sheath_scale", float(spec["outer_sheath_scale"]))
			pom.set_shader_parameter("halo_scale", float(spec["outer_halo_scale"]))
			pom.set_shader_parameter("expand_scale", 0.56 if is_heavy else 0.44)
			pom.set_shader_parameter("ripple_amp", rip_amp)
			pom.set_shader_parameter("ripple_freq", rip_freq)
			pom.set_shader_parameter("tail_softness", tail_soft)
			pom.set_shader_parameter("is_core_pass", 0.0)
			_bolt_player_mat_cache[key] = pom

			var pcm := ShaderMaterial.new()
			pcm.shader = _bolt_core_shader
			pcm.render_priority = 1
			pcm.set_shader_parameter("bolt_col", sheath_col.lerp(core_col, 0.38))
			pcm.set_shader_parameter("core_col", core_col)
			pcm.set_shader_parameter("gain", float(spec["core_gain"]) * heavy_gain * ion_gain)
			pcm.set_shader_parameter("core_gain", 1.85)
			pcm.set_shader_parameter("core_scale", float(spec["core_core_scale"]))
			pcm.set_shader_parameter("expand_scale", 0.24 if is_heavy else 0.16)
			pcm.set_shader_parameter("ripple_amp", rip_amp * 0.72)
			pcm.set_shader_parameter("ripple_freq", rip_freq)
			pcm.set_shader_parameter("tail_softness", maxf(0.18, tail_soft * 0.78))
			_bolt_player_core_mat_cache[key] = pcm
		return [_bolt_player_mat_cache[key] as ShaderMaterial, _bolt_player_core_mat_cache[key] as ShaderMaterial]

	if not _bolt_mat_cache.has(key):
		var om := ShaderMaterial.new()
		om.shader = _bolt_shader
		om.render_priority = 0
		om.set_shader_parameter("bolt_col", sheath_col)
		om.set_shader_parameter("core_col", core_col)
		om.set_shader_parameter("gain", float(spec["outer_gain"]) * 0.96 * heavy_gain * ion_gain)
		om.set_shader_parameter("core_gain", 1.15)
		om.set_shader_parameter("sheath_gain", 0.96 if is_ion else 0.92)
		om.set_shader_parameter("core_scale", float(spec["outer_core_scale"]) * 0.94)
		om.set_shader_parameter("sheath_scale", float(spec["outer_sheath_scale"]) * 0.94)
		om.set_shader_parameter("halo_scale", float(spec["outer_halo_scale"]) * 0.94)
		om.set_shader_parameter("expand_scale", 0.68 if is_heavy else 0.54)
		om.set_shader_parameter("ripple_amp", rip_amp)
		om.set_shader_parameter("ripple_freq", rip_freq)
		om.set_shader_parameter("tail_softness", tail_soft)
		om.set_shader_parameter("is_core_pass", 0.0)
		_bolt_mat_cache[key] = om

		var cm := ShaderMaterial.new()
		cm.shader = _bolt_core_shader
		cm.render_priority = 1
		cm.set_shader_parameter("bolt_col", sheath_col.lerp(core_col, 0.36))
		cm.set_shader_parameter("core_col", core_col)
		cm.set_shader_parameter("gain", float(spec["core_gain"]) * 0.94 * heavy_gain * ion_gain)
		cm.set_shader_parameter("core_gain", 1.75)
		cm.set_shader_parameter("core_scale", float(spec["core_core_scale"]) * 0.96)
		cm.set_shader_parameter("expand_scale", 0.28 if is_heavy else 0.20)
		cm.set_shader_parameter("ripple_amp", rip_amp * 0.72)
		cm.set_shader_parameter("ripple_freq", rip_freq)
		cm.set_shader_parameter("tail_softness", maxf(0.18, tail_soft * 0.78))
		_bolt_core_mat_cache[key] = cm
	return [_bolt_mat_cache[key] as ShaderMaterial, _bolt_core_mat_cache[key] as ShaderMaterial]

func _load_vfx_tex_safe(res_path: String) -> Texture2D:
	if ResourceLoader.exists(res_path):
		var res: Resource = ResourceLoader.load(res_path)
		if res is Texture2D:
			return res as Texture2D
	return null

func _is_space_vacuum_map() -> bool:
	var cfx := _get_cinema_fx()
	if cfx == null or cfx.get("_active_theater") == null:
		return false
	var tid: String = str(cfx.get("_active_theater")).to_lower()
	return tid in [
		"coruscant", "death_star", "death_star_2", "endor", "endor_executor",
		"fondor", "geonosis_rings", "hoth_asteroids", "lucrehulk_dock", "naboo",
		"scarif_orbit", "sinta_glacier", "star_forge", "supremacy_dqar",
		"vong_coruscant", "atollon", "dathomir",
	]

func _bind_pyro_material(mat: ShaderMaterial) -> void:
	if _use_pyro_6dir and _pyro_6dir_shader != null:
		mat.shader = _pyro_6dir_shader
		mat.set_shader_parameter("pyro_a_tex", _pyro_a_tex)
		mat.set_shader_parameter("pyro_b_tex", _pyro_b_tex)
		if _pyro_flow_tex != null:
			mat.set_shader_parameter("pyro_flow_tex", _pyro_flow_tex)
			mat.set_shader_parameter("flow_strength", 0.032)
		else:
			mat.set_shader_parameter("flow_strength", 0.0)
	else:
		mat.shader = _pyro_shader
		mat.set_shader_parameter("pyro_tex", _pyro_tex)

func _bind_soot_material(mat: ShaderMaterial) -> void:
	if _use_soot_6dir and _soot_6dir_shader != null:
		mat.shader = _soot_6dir_shader
		mat.set_shader_parameter("smoke_a_tex", _smoke_a_tex)
		mat.set_shader_parameter("smoke_b_tex", _smoke_b_tex)
		if _smoke_flow_tex != null:
			mat.set_shader_parameter("smoke_flow_tex", _smoke_flow_tex)
			mat.set_shader_parameter("flow_strength", 0.028)
		else:
			mat.set_shader_parameter("flow_strength", 0.0)
	else:
		mat.shader = _soot_shader
		mat.set_shader_parameter("puff_tex", _puff_tex)

func _ensure_vfx_textures() -> void:
	if not _use_pyro_6dir and ResourceLoader.exists("res://assets/vfx/sim_fireball_a_8x8.png") and ResourceLoader.exists("res://assets/vfx/sim_fireball_b_8x8.png"):
		_pyro_a_tex = _load_vfx_tex_safe("res://assets/vfx/sim_fireball_a_8x8.png")
		_pyro_b_tex = _load_vfx_tex_safe("res://assets/vfx/sim_fireball_b_8x8.png")
		if ResourceLoader.exists("res://assets/vfx/sim_fireball_flow_8x8.png"):
			_pyro_flow_tex = _load_vfx_tex_safe("res://assets/vfx/sim_fireball_flow_8x8.png")
		_use_pyro_6dir = (_pyro_a_tex != null and _pyro_b_tex != null)
	if not _use_soot_6dir and ResourceLoader.exists("res://assets/vfx/sim_plume_a_8x8.png") and ResourceLoader.exists("res://assets/vfx/sim_plume_b_8x8.png"):
		_smoke_a_tex = _load_vfx_tex_safe("res://assets/vfx/sim_plume_a_8x8.png")
		_smoke_b_tex = _load_vfx_tex_safe("res://assets/vfx/sim_plume_b_8x8.png")
		if ResourceLoader.exists("res://assets/vfx/sim_plume_flow_8x8.png"):
			_smoke_flow_tex = _load_vfx_tex_safe("res://assets/vfx/sim_plume_flow_8x8.png")
		_use_soot_6dir = (_smoke_a_tex != null and _smoke_b_tex != null)
	if _pyro_tex == null:
		_pyro_tex = _load_vfx_tex_safe(BF2_PYRO_ATLAS_PATH)
		if _pyro_tex == null:
			_pyro_tex = _load_vfx_tex_safe("res://assets/vfx/explosion_pyro_atlas.png")
	if _puff_tex == null:
		_puff_tex = _load_vfx_tex_safe(BF2_SMOKE_LIT_ATLAS_PATH)
		if _puff_tex == null:
			_puff_tex = _load_vfx_tex_safe("res://assets/vfx/explosion_smoke_puff.png")

func _find_scene_sun_and_env(root_n: Node, out: Dictionary, depth: int = 0) -> void:
	if root_n == null or depth > 3:
		return
	for ch in root_n.get_children():
		if ch is DirectionalLight3D:
			var dl: DirectionalLight3D = ch as DirectionalLight3D
			if dl.visible and dl.light_energy > float(out["best_e"]):
				out["best_e"] = dl.light_energy
				out["sun"] = dl
		elif ch is WorldEnvironment and out["env"] == null:
			var we: WorldEnvironment = ch as WorldEnvironment
			if we.environment != null:
				out["env"] = we.environment
		if depth < 2 and ch.get_child_count() > 0:
			_find_scene_sun_and_env(ch, out, depth + 1)

func _refresh_scene_sun_lighting(delta: float, force: bool = false) -> void:
	if not force:
		_sun_sync_cd -= delta
		if _sun_sync_cd > 0.0:
			return
	_sun_sync_cd = 0.55
	var search_root: Node = get_parent()
	if search_root == null and get_tree() != null:
		search_root = get_tree().current_scene
	if search_root == null:
		return
	var found: Dictionary = {"sun": null, "best_e": -1.0, "env": null}
	_find_scene_sun_and_env(search_root, found, 0)
	var dl: DirectionalLight3D = found["sun"] as DirectionalLight3D
	var env: Environment = found["env"] as Environment
	if dl != null and is_instance_valid(dl):
		# DirectionalLight3D shines along -Z, so +Z points TOWARD the sun!
		var to_sun: Vector3 = dl.global_transform.basis.z
		if to_sun.length_squared() > 0.0001:
			_sun_dir_world = to_sun.normalized()
		var sun_e: float = clampf(dl.light_energy, 0.35, 2.35)
		var sc: Color = dl.light_color
		_sun_col = Color(sc.r * sun_e, sc.g * sun_e, sc.b * sun_e)
	var is_day: bool = false
	var tid: String = ""
	var cfx := _get_cinema_fx()
	if cfx != null and cfx.get("_active_theater") != null:
		tid = str(cfx.get("_active_theater")).to_lower()
	if tid in ["scarif", "tatooine", "hoth", "geonosis", "bespin_day", "jakku", "mon_cala", "mon_calamari", "kessel", "corellia", "chandrila", "thyferra", "naboo", "takodana", "crait", "bespin_sunset"]:
		is_day = true
	if env != null:
		var amb_c: Color = env.ambient_light_color
		# Only the flat share of the ambient light has this colour, the rest comes from the sky
		var amb_e: float = clampf(env.ambient_light_energy * (1.0 - env.ambient_light_sky_contribution), 0.10, 1.50)
		var fog_on: bool = env.fog_enabled or env.volumetric_fog_enabled
		if fog_on:
			var fc: Color = env.volumetric_fog_albedo if env.volumetric_fog_enabled else env.fog_light_color
			if env.fog_enabled:
				fc = env.fog_light_color
			_scene_fog_col = fc
			var fc_lum: float = fc.r * 0.299 + fc.g * 0.587 + fc.b * 0.114
			if fc_lum > 0.22:
				is_day = true
			_scene_fog_amt = 0.65 if is_day else 0.18
		else:
			_scene_fog_amt = 0.38 if is_day else 0.0
		if is_day:
			_ambient_col = Color(
				clampf(amb_c.r * amb_e * 0.55 + _scene_fog_col.r * 0.32 + 0.12, 0.16, 0.55),
				clampf(amb_c.g * amb_e * 0.55 + _scene_fog_col.g * 0.32 + 0.12, 0.16, 0.55),
				clampf(amb_c.b * amb_e * 0.55 + _scene_fog_col.b * 0.32 + 0.14, 0.18, 0.60)
			)
		else:
			_ambient_col = Color(
				clampf(amb_c.r * amb_e * 0.45 + 0.07, 0.06, 0.26),
				clampf(amb_c.g * amb_e * 0.45 + 0.08, 0.07, 0.28),
				clampf(amb_c.b * amb_e * 0.48 + 0.11, 0.09, 0.34)
			)
	else:
		_scene_fog_amt = 0.35 if is_day else 0.0
		_ambient_col = Color(0.32, 0.34, 0.38) if is_day else Color(0.10, 0.12, 0.17)
	if is_day:
		_smoke_lit_col = Color(0.42, 0.39, 0.36)
		_smoke_dark_col = Color(0.14, 0.135, 0.145)
	else:
		_smoke_lit_col = Color(0.46, 0.44, 0.44)
		_smoke_dark_col = Color(0.055, 0.052, 0.060)
	_sun_synced = true

func _apply_sun_to_pyro_mat(mat: ShaderMaterial) -> void:
	mat.set_shader_parameter("sun_dir_world", _sun_dir_world)
	mat.set_shader_parameter("sun_col", _sun_col)
	mat.set_shader_parameter("ambient_col", _ambient_col)
	mat.set_shader_parameter("fog_col", _scene_fog_col)
	mat.set_shader_parameter("fog_amt", _scene_fog_amt)

func _apply_sun_to_smoke_mat(mat: ShaderMaterial) -> void:
	mat.set_shader_parameter("sun_dir_world", _sun_dir_world)
	mat.set_shader_parameter("sun_col", _sun_col)
	mat.set_shader_parameter("ambient_col", _ambient_col)
	mat.set_shader_parameter("lit_col", _smoke_lit_col)
	mat.set_shader_parameter("dark_col", _smoke_dark_col)

func register_target(t: Node3D) -> void:
	if not _targets.has(t):
		_targets.append(t)

func fire_bolt(origin: Vector3, dir: Vector3, speed: float, col: Color, length_mul: float = 1.0, width_mul: float = 1.0, faction: String = "alliance", damage: float = 14.0, is_player: bool = false, homing_target: Node3D = null, shooter_node: Node3D = null, allow_ff_bots: bool = false, is_ion: bool = false) -> void:
	var n_dir := dir.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.FORWARD
	var ref_up := Vector3.UP if absf(n_dir.y) < 0.98 else Vector3.RIGHT
	var holder := Node3D.new()
	holder.look_at_from_position(origin, origin + n_dir, ref_up)

	var era_id: String = get_active_era_laser_profile()
	var spec: Dictionary = get_era_laser_profile_spec(era_id)
	var is_heavy: bool = (width_mul >= 1.25 and not is_ion)
	var mats := _get_bolt_mats(col, is_player, era_id, is_ion, is_heavy)
	var use_outer_mesh: ArrayMesh = _bolt_player_outer_mesh if (is_player and _bolt_player_outer_mesh != null) else _bolt_outer_mesh
	var use_core_mesh: ArrayMesh = _bolt_player_core_mesh if (is_player and _bolt_player_core_mesh != null) else _bolt_core_mesh

	var eff_w: float = clampf(width_mul, 0.35, 1.38)
	var eff_l: float = clampf(length_mul, 0.45, 1.85)
	var era_w: float = float(spec["width_scale"])
	var era_core_w: float = float(spec["core_width_scale"])
	var era_l: float = float(spec["len_scale"])
	var heavy_w_boost: float = lerpf(1.0, 1.52, clampf((width_mul - 1.25) / 0.95, 0.0, 1.0)) if is_heavy else (1.12 if is_ion else 1.0)
	var heavy_l_boost: float = 1.18 if is_heavy else (1.06 if is_ion else 1.0)
	var vis_outer_w: float = eff_w * era_w * float(spec["sheath_w_boost"]) * heavy_w_boost
	var vis_core_w: float = eff_w * era_core_w * (1.28 if is_heavy else (1.08 if is_ion else 1.0))
	# Subtle optical length coupling: snappy fast interceptor bolts stretch slightly leaner; heavy bolts stay compact & punchy.
	var spd_len_mul: float = 1.0 if is_heavy else clampf(lerpf(0.92, 1.09, (speed - 760.0) / 480.0), 0.90, 1.10)
	var vis_l: float = eff_l * era_l * heavy_l_boost * spd_len_mul

	var outer := MeshInstance3D.new()
	outer.mesh = use_outer_mesh
	outer.rotation_degrees = Vector3.ZERO
	outer.scale = Vector3(vis_outer_w, vis_outer_w, vis_l)
	outer.position = Vector3.ZERO
	outer.material_override = mats[0]
	outer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(outer)

	var core := MeshInstance3D.new()
	core.mesh = use_core_mesh
	core.rotation_degrees = Vector3.ZERO
	core.scale = Vector3(vis_core_w, vis_core_w, vis_l)
	core.position = Vector3.ZERO
	core.material_override = mats[1]
	core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core)

	add_child(holder)
	var graded_l: Color = (_grade_bolt_colors(col, era_id, is_ion)["light"] as Color)
	var bolt_life: float = 3.2 if homing_target != null else 2.15
	_bolts.append({
		"node": holder,
		"vel": n_dir * speed,
		"speed": speed,
		"col": graded_l,
		"len_m": 26.0 * vis_l,
		"len_mul": vis_l,
		"width_mul": eff_w,
		"life": bolt_life,
		"max_life": bolt_life,
		"faction": faction,
		"damage": damage,
		"is_player": is_player,
		"homing": homing_target,
		"shooter": shooter_node,
		"allow_ff": allow_ff_bots,
		"is_ion": is_ion,
	})

func spawn_muzzle_flash(parent_node: Node3D, local_pos: Vector3, col: Color, scale_val: float = 1.0) -> void:
	var era_id: String = get_active_era_laser_profile()
	var spec: Dictionary = get_era_laser_profile_spec(era_id)
	var is_ion_m: bool = (col.b > 0.85 and col.g > 0.72 and col.r < 0.42)
	var graded: Dictionary = _grade_bolt_colors(col, era_id, is_ion_m)
	var flash_col: Color = graded["sheath"] as Color
	var core_col: Color = graded["core"] as Color
	var light_col: Color = graded["light"] as Color
	var eff_scale: float = clampf(scale_val, 0.35, 2.5)

	var holder := Node3D.new()
	var mat := ShaderMaterial.new()
	mat.shader = _muzzle_shader
	mat.render_priority = 1
	mat.set_shader_parameter("flash_col", flash_col)
	mat.set_shader_parameter("gain", float(spec["muzzle_gain"]))
	mat.set_shader_parameter("fade", 1.0)
	mat.set_shader_parameter("glint_strength", float(spec["muzzle_glint"]))
	mat.set_shader_parameter("glint_roll", randf_range(-0.14, 0.14))

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _muzzle_core_shader
	core_mat.render_priority = 2
	core_mat.set_shader_parameter("orb_col", flash_col)
	core_mat.set_shader_parameter("core_col", core_col)
	core_mat.set_shader_parameter("power", 4.2)
	core_mat.set_shader_parameter("gain", 6.8)
	core_mat.set_shader_parameter("fade", 1.0)

	# Tiny incandescent pinpoint core (cannon silhouette stays crisp behind the flare!)
	var core_mi := MeshInstance3D.new()
	core_mi.mesh = _muzzle_sphere_mesh
	var core_base_s: float = eff_scale * float(spec["muzzle_core_scale"])
	core_mi.scale = Vector3.ONE * core_base_s
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core_mi)

	# Lush saturated optical bloom halo billboard with whisper-delicate camera-horizontal glint
	var ray := MeshInstance3D.new()
	ray.mesh = _muzzle_ray_mesh
	var halo_base_s: float = eff_scale * float(spec["muzzle_halo_scale"])
	ray.scale = Vector3.ONE * halo_base_s
	ray.material_override = mat
	ray.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(ray)

	# Subtle Sequel-era micro plasma ember flecks right at cannon ignition (desktop only, crisp & restrained)
	var embers: Array[Dictionary] = []
	if bool(spec.get("muzzle_embers", false)) and not _is_mobile_mode_safe() and _muzzle_flashes.size() < 14:
		var ember_mat := ShaderMaterial.new()
		ember_mat.shader = _spark_shader
		ember_mat.set_shader_parameter("heat", 0.85)
		ember_mat.set_shader_parameter("gain", 4.6)
		for ei in range(2):
			var em := MeshInstance3D.new()
			em.mesh = _spark_mesh
			var e_dir := Vector3(randf_range(-0.85, 0.85), randf_range(-0.85, 0.85), randf_range(-1.0, -0.35)).normalized()
			var ref_u := Vector3.UP if absf(e_dir.y) < 0.94 else Vector3.RIGHT
			em.look_at_from_position(e_dir * (0.14 * eff_scale), e_dir * (1.2 * eff_scale), ref_u)
			var ew: float = 0.08 * eff_scale
			em.scale = Vector3(ew, ew, 0.28 * eff_scale)
			em.material_override = ember_mat
			em.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			holder.add_child(em)
			embers.append({"node": em, "vel": e_dir * randf_range(5.5, 11.5) * eff_scale, "mat": ember_mat})

	var has_light := false
	var allow_mlight: bool = not _is_mobile_perf_safe()
	if allow_mlight and _active_muzzle_lights < 4:
		var ol := OmniLight3D.new()
		ol.light_color = light_col.lerp(Color(1.0, 0.96, 0.90), 0.22)
		ol.light_energy = 2.6 * eff_scale
		ol.omni_range = 12.5 * eff_scale
		ol.light_volumetric_fog_energy = 0.0
		holder.add_child(ol)
		_active_muzzle_lights += 1
		has_light = true

	if parent_node != null and is_instance_valid(parent_node):
		parent_node.add_child(holder)
		holder.position = local_pos
	else:
		add_child(holder)
		holder.global_position = local_pos

	_muzzle_flashes.append({
		"node": holder,
		"core_mi": core_mi,
		"core_mat": core_mat,
		"core_base_s": core_base_s,
		"ray_mi": ray,
		"halo_base_s": halo_base_s,
		"mat": mat,
		"embers": embers,
		"has_light": has_light,
		"t": 0.0,
		"dur": 0.096,
		"base_s": eff_scale,
	})

func fire_torpedo(origin: Vector3, dir: Vector3, speed: float, col: Color, faction: String = "alliance", damage: float = 135.0, is_player: bool = false, homing_target: Node3D = null, kind: String = "proton") -> void:
	var n_dir := dir.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.FORWARD
	var ref_up := Vector3.UP if absf(n_dir.y) < 0.98 else Vector3.RIGHT
	var holder := Node3D.new()
	holder.look_at_from_position(origin, origin + n_dir, ref_up)

	# 3D ordnance body (proton torpedo or concussion missile)
	var ord_path := "res://assets/og/ord_rocket.glb" if kind == "concussion" else "res://assets/og/ord_torpedo.glb"
	var sc_n: Node = _get_ship_catalog()
	var body: Node3D = (sc_n.call("instantiate_glb", ord_path, 2.2, 180.0, false, {}, false) as Node3D) if (sc_n != null and sc_n.has_method("instantiate_glb")) else Node3D.new()
	holder.add_child(body)

	var key := _col_key(col)
	if not _torp_orb_cache.has(key):
		var inner_m := ShaderMaterial.new()
		inner_m.shader = _torp_orb_shader
		inner_m.set_shader_parameter("orb_col", col)
		inner_m.set_shader_parameter("core_col", Color(1.0, 0.99, 0.96))
		inner_m.set_shader_parameter("power", 2.2)
		inner_m.set_shader_parameter("gain", 9.6)
		inner_m.set_shader_parameter("pulse_amp", 0.16)

		var halo_m := ShaderMaterial.new()
		halo_m.shader = _torp_orb_shader
		halo_m.set_shader_parameter("orb_col", col)
		halo_m.set_shader_parameter("core_col", col.lerp(Color.WHITE, 0.45))
		halo_m.set_shader_parameter("power", 2.9)
		halo_m.set_shader_parameter("gain", 4.6)
		halo_m.set_shader_parameter("pulse_amp", 0.20)
		_torp_orb_cache[key] = [inner_m, halo_m]

		var pl_m := ShaderMaterial.new()
		pl_m.shader = _torp_plume_shader
		pl_m.set_shader_parameter("plume_col", col)
		pl_m.set_shader_parameter("gain", 5.8)
		_torp_plume_cache[key] = pl_m

	var orb_mats: Array = _torp_orb_cache[key]
	var inner_orb := MeshInstance3D.new()
	inner_orb.mesh = _torp_inner_mesh
	inner_orb.material_override = orb_mats[0]
	inner_orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(inner_orb)

	var halo_orb := MeshInstance3D.new()
	halo_orb.mesh = _torp_halo_mesh
	halo_orb.material_override = orb_mats[1]
	halo_orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(halo_orb)

	# Soft UV-radial starburst flare billboard around torpedo warhead (zero hard edges!)
	var sp_mat := ShaderMaterial.new()
	sp_mat.shader = _muzzle_shader
	sp_mat.set_shader_parameter("flash_col", col)
	sp_mat.set_shader_parameter("gain", 6.2)
	sp_mat.set_shader_parameter("fade", 0.95)
	sp_mat.set_shader_parameter("glint_strength", 0.65)
	var spq := MeshInstance3D.new()
	spq.mesh = _muzzle_ray_mesh
	spq.scale = Vector3(7.6, 7.6, 1.0)
	spq.material_override = sp_mat
	spq.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(spq)

	# Uncapped tapered additive exhaust flame cone trailing behind (+Z)
	var plume := MeshInstance3D.new()
	plume.mesh = _torp_plume_mesh
	plume.rotation_degrees.x = -90.0
	plume.position.z = 5.35
	plume.material_override = _torp_plume_cache[key]
	plume.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(plume)

	var ol := OmniLight3D.new()
	ol.light_color = col
	ol.light_energy = 7.5 * _bolt_dark_mul
	ol.omni_range = 52.0
	ol.omni_attenuation = 1.25
	ol.light_specular = 1.35
	ol.light_volumetric_fog_energy = 0.0
	holder.add_child(ol)

	add_child(holder)

	# Dedicated world-space curved exhaust/ion wake ribbon
	var im := ImmediateMesh.new()
	var trail_mi := MeshInstance3D.new()
	trail_mi.top_level = true
	trail_mi.mesh = im
	trail_mi.material_override = _torp_trail_mat
	trail_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(trail_mi)

	_torpedoes.append({
		"node": holder,
		"body": body,
		"trail_mi": trail_mi,
		"trail_im": im,
		"history": [origin],
		"sample_cd": 0.0,
		"vel": n_dir * speed,
		"speed": speed,
		"col": col,
		"life": 5.5,
		"faction": faction,
		"damage": damage,
		"is_player": is_player,
		"homing": homing_target,
	})

func _ensure_3d_explosion_resources() -> void:
	if _exp_core_sphere_mesh == null:
		_exp_core_sphere_mesh = SphereMesh.new()
		_exp_core_sphere_mesh.radius = 1.0
		_exp_core_sphere_mesh.height = 2.0
		_exp_core_sphere_mesh.radial_segments = 24
		_exp_core_sphere_mesh.rings = 14
	if _exp_lobe_sphere_mesh == null:
		_exp_lobe_sphere_mesh = SphereMesh.new()
		_exp_lobe_sphere_mesh.radius = 1.0
		_exp_lobe_sphere_mesh.height = 2.0
		_exp_lobe_sphere_mesh.radial_segments = 24
		_exp_lobe_sphere_mesh.rings = 14
	if _exp_shock_torus_mesh == null:
		_exp_shock_torus_mesh = TorusMesh.new()
		_exp_shock_torus_mesh.inner_radius = 0.84
		_exp_shock_torus_mesh.outer_radius = 1.0
		_exp_shock_torus_mesh.rings = 32
		_exp_shock_torus_mesh.ring_segments = 12
	if _vol_fireball_shader == null:
		_vol_fireball_shader = Shader.new()
		_vol_fireball_shader.code = VOLUMETRIC_FIREBALL_3D_SHADER
	if _vol_shock_shader == null:
		_vol_shock_shader = Shader.new()
		_vol_shock_shader.code = VOLUMETRIC_SHOCK_TORUS_SHADER
	if _exp_flash_shader == null:
		_exp_flash_shader = Shader.new()
		_exp_flash_shader.code = EXP_FLASH_3D_SHADER

func spawn_explosion(pos: Vector3, scale_val: float = 1.0, col: Color = Color(1.0, 0.56, 0.14), with_sound: bool = false) -> void:
	if with_sound:
		var is_big_exp: bool = scale_val >= 4.0
		var size_gain_db: float = -3.5 if scale_val < 1.2 else (0.0 if is_big_exp else clampf((scale_val - 1.5) * 0.65, -2.5, 1.0))
		var fa_n: Node = _get_flight_audio()
		if fa_n != null and fa_n.has_method("play_explosion"):
			fa_n.call("play_explosion", is_big_exp, pos, size_gain_db)
	_ensure_3d_explosion_resources()
	_ensure_vfx_textures()
	if not _sun_synced:
		_refresh_scene_sun_lighting(0.0, true)
	var is_mob: bool = _is_mobile_mode_safe()
	var max_exp: int = MAX_EXPLOSIONS_MOBILE if is_mob else MAX_EXPLOSIONS_DESKTOP
	while _explosions.size() >= max_exp:
		var old_e: Dictionary = _explosions[0]
		var old_n: Node3D = old_e.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		_explosions.remove_at(0)

	var root := Node3D.new()
	root.position = pos
	var is_ion_blast: bool = col.b > col.r * 1.15
	var is_green_blast: bool = col.g > col.r * 1.20 and col.g > col.b * 1.15
	var is_water_blast: bool = col.b > 0.80 and col.g > 0.80 and col.r > 0.65
	var tint_mix: float = 0.84 if (is_ion_blast or is_green_blast or is_water_blast) else 0.14
	var mob_f: float = 1.0 if is_mob else 0.0
	var fire_dur: float = clampf(1.85 + scale_val * 0.16, 1.95, 3.25)
	var total_dur: float = fire_dur * (1.28 if is_mob else 1.48)
	var soft_pyro_d: float = 0.0 if is_mob else clampf(scale_val * 2.8, 3.2, 24.0)
	var soft_smoke_d: float = 0.0 if is_mob else clampf(scale_val * 3.6, 4.5, 30.0)

	# 1. Layered Multi-Scale 64-Frame (8x8) Fluid Pyro Flipbook Bursts with Depth Soft-Fade!
	var pyro_bursts: Array[Dictionary] = []
	var core_mi: MeshInstance3D = null
	var core_mat: ShaderMaterial = null
	var lobes: Array[Dictionary] = []

	var is_vac: bool = _is_space_vacuum_map()
	if (_use_pyro_6dir or _pyro_tex != null) and _pyro_shader != null:
		# Primary dominant hero 8x8 pyro burst (cohesive blazing core -> billowing cauliflower fireball!)
		var hero_mat := ShaderMaterial.new()
		_bind_pyro_material(hero_mat)
		hero_mat.render_priority = 2
		hero_mat.set_shader_parameter("frame_f", 0.0)
		hero_mat.set_shader_parameter("emission_gain", 3.8)
		hero_mat.set_shader_parameter("opacity", 1.0)
		hero_mat.set_shader_parameter("cool_t", 0.0)
		hero_mat.set_shader_parameter("tint_mix", tint_mix)
		hero_mat.set_shader_parameter("tint_col", col)
		var hero_roll: float = randf_range(0.0, TAU)
		hero_mat.set_shader_parameter("roll_angle", hero_roll)
		hero_mat.set_shader_parameter("flip_x", 1.0 if randf() < 0.5 else 0.0)
		hero_mat.set_shader_parameter("soft_fade_dist", soft_pyro_d)
		hero_mat.set_shader_parameter("mobile_fast", mob_f)
		_apply_sun_to_pyro_mat(hero_mat)

		var hero_mi := MeshInstance3D.new()
		hero_mi.mesh = _quad_mesh
		var h_s0: float = scale_val * 6.8
		var h_s1: float = scale_val * 22.5
		hero_mi.scale = Vector3.ONE * h_s0
		hero_mi.material_override = hero_mat
		hero_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(hero_mi)
		pyro_bursts.append({
			"node": hero_mi,
			"mat": hero_mat,
			"vel": (Vector3(randf_range(-0.5, 0.5), randf_range(-0.5, 0.5), randf_range(-0.5, 0.5)) if is_vac else Vector3(randf_range(-0.4, 0.4), randf_range(1.2, 2.4), randf_range(-0.4, 0.4))) * scale_val,
			"s0": h_s0,
			"s1": h_s1,
			"delay": 0.0,
			"dur": fire_dur,
			"roll": hero_roll,
			"roll_spd": randf_range(-0.28, 0.28),
			"op_max": 0.98,
			"start_f": 0.0,
			"cool_bias": 0.0,
		})

		# Tightly fused asymmetric 3D-offset secondary 8x8 pyro lobes:
		# Mix tighter fiery tongues with slightly-cooled outer cauliflower soot/ember billows so every detonation
		# reads as ONE massive asymmetric Star Wars fireball (zero separated mini-puffs!)
		var sec_cnt: int = 2 if (is_mob or scale_val < 0.95) else (4 if scale_val >= 2.2 else 3)
		var sec_dirs: Array[Vector3] = [
			Vector3(0.84, 0.42, -0.34),
			Vector3(-0.80, 0.36, 0.48),
			Vector3(0.24, 0.92, 0.30),
			Vector3(-0.42, -0.54, -0.72),
		]
		for bi in range(sec_cnt):
			var is_outer_soot_lobe: bool = (bi >= 2)
			var b_mat := ShaderMaterial.new()
			_bind_pyro_material(b_mat)
			b_mat.render_priority = 1 if is_outer_soot_lobe else 2
			var b_start_f: float = randf_range(14.0, 24.0) if is_outer_soot_lobe else randf_range(4.0, 10.0)
			var b_cool_bias: float = randf_range(0.18, 0.32) if is_outer_soot_lobe else randf_range(0.06, 0.14)
			b_mat.set_shader_parameter("frame_f", b_start_f)
			b_mat.set_shader_parameter("emission_gain", randf_range(2.6, 3.2) if is_outer_soot_lobe else randf_range(3.2, 3.8))
			b_mat.set_shader_parameter("opacity", 0.92)
			b_mat.set_shader_parameter("cool_t", b_cool_bias)
			b_mat.set_shader_parameter("tint_mix", tint_mix)
			b_mat.set_shader_parameter("tint_col", col)
			var b_roll: float = randf_range(0.0, TAU)
			b_mat.set_shader_parameter("roll_angle", b_roll)
			b_mat.set_shader_parameter("flip_x", 1.0 if (bi % 2 == 1) else 0.0)
			b_mat.set_shader_parameter("soft_fade_dist", soft_pyro_d)
			b_mat.set_shader_parameter("mobile_fast", mob_f)
			_apply_sun_to_pyro_mat(b_mat)

			var b_mi := MeshInstance3D.new()
			b_mi.mesh = _quad_mesh
			var base_d: Vector3 = sec_dirs[bi % sec_dirs.size()]
			var j_d: Vector3 = (base_d + Vector3(randf_range(-0.28, 0.28), randf_range(-0.22, 0.28), randf_range(-0.28, 0.28))).normalized()
			var off_d: float = scale_val * (randf_range(1.25, 2.35) if is_outer_soot_lobe else randf_range(0.85, 1.75))
			var b_s0: float = scale_val * (randf_range(5.4, 7.2) if is_outer_soot_lobe else randf_range(4.8, 6.6))
			var b_s1: float = scale_val * (randf_range(15.5, 21.0) if is_outer_soot_lobe else randf_range(13.8, 18.8))
			var b_delay: float = float(bi) * randf_range(0.015, 0.028)
			b_mi.position = j_d * off_d
			b_mi.scale = Vector3.ONE * b_s0
			b_mi.material_override = b_mat
			b_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			b_mi.visible = (b_delay <= 0.001)
			root.add_child(b_mi)
			pyro_bursts.append({
				"node": b_mi,
				"mat": b_mat,
				"vel": j_d * (scale_val * randf_range(1.6, 3.8)) + (Vector3.ZERO if is_vac else Vector3(0.0, scale_val * randf_range(1.2, 3.2), 0.0)),
				"s0": b_s0,
				"s1": b_s1,
				"delay": b_delay,
				"dur": fire_dur * randf_range(0.88, 1.12),
				"roll": b_roll,
				"roll_spd": randf_range(-0.36, 0.36),
				"op_max": randf_range(0.84, 0.94),
				"start_f": b_start_f,
				"cool_bias": b_cool_bias,
			})
	else:
		# Graceful procedural fallback if pyro texture is absent
		core_mat = ShaderMaterial.new()
		core_mat.shader = _vol_fireball_shader
		core_mat.render_priority = 1
		core_mat.set_shader_parameter("age", 0.0)
		core_mat.set_shader_parameter("seed", randf_range(0.0, 64.0))
		core_mat.set_shader_parameter("disp_amp", 0.48)
		core_mat.set_shader_parameter("opacity", 0.96)
		core_mat.set_shader_parameter("mobile_mode", mob_f)
		core_mat.set_shader_parameter("tint_mix", tint_mix)
		core_mat.set_shader_parameter("tint_col", col)
		core_mi = MeshInstance3D.new()
		core_mi.mesh = _exp_core_sphere_mesh
		core_mi.scale = Vector3.ONE * (scale_val * 3.8)
		core_mi.rotation = Vector3(randf() * TAU, randf() * TAU, randf() * TAU)
		core_mi.material_override = core_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(core_mi)

	# 2. Lingering Sun-Lit & Fire-Lit Volumetric Soft-Smoke Puffs (skipped in space vacuum!)
	var smoke_puffs: Array[Dictionary] = []
	if (_use_soot_6dir or _puff_tex != null) and _soot_shader != null and not is_water_blast and not is_vac:
		var smoke_cnt: int = 2 if (is_mob or scale_val < 0.90) else (6 if scale_val >= 2.2 else 4)
		var ember_c: Color = Color(0.28, 0.82, 1.0) if is_ion_blast else (Color(0.28, 1.0, 0.48) if is_green_blast else col.lerp(Color(1.0, 0.44, 0.09), 0.65))
		for smi in range(smoke_cnt):
			var sm_mat := ShaderMaterial.new()
			_bind_soot_material(sm_mat)
			sm_mat.render_priority = 0
			sm_mat.set_shader_parameter("cell_idx", float(randi() % 16))
			var sm_roll: float = randf_range(0.0, TAU)
			sm_mat.set_shader_parameter("roll_angle", sm_roll)
			sm_mat.set_shader_parameter("flip_x", 1.0 if randf() < 0.5 else 0.0)
			sm_mat.set_shader_parameter("ember_col", ember_c)
			sm_mat.set_shader_parameter("ember_amt", 0.62)
			sm_mat.set_shader_parameter("opacity", 0.0)
			sm_mat.set_shader_parameter("soft_fade_dist", soft_smoke_d)
			sm_mat.set_shader_parameter("mobile_fast", mob_f)
			_apply_sun_to_smoke_mat(sm_mat)

			var sm_mi := MeshInstance3D.new()
			sm_mi.mesh = _quad_mesh
			var s_dir := Vector3(randf_range(-1.0, 1.0), randf_range(-0.25, 1.0), randf_range(-1.0, 1.0)).normalized()
			var sm_s0: float = scale_val * randf_range(4.2, 6.8)
			var sm_s1: float = scale_val * randf_range(13.5, 22.5)
			sm_mi.position = s_dir * (scale_val * randf_range(1.2, 4.4))
			sm_mi.scale = Vector3.ONE * sm_s0
			sm_mi.material_override = sm_mat
			sm_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(sm_mi)
			smoke_puffs.append({
				"node": sm_mi,
				"mat": sm_mat,
				"vel": s_dir * (scale_val * randf_range(2.2, 5.4)) + Vector3(0.0, scale_val * randf_range(3.2, 6.8), 0.0),
				"s0": sm_s0,
				"s1": sm_s1,
				"delay": randf_range(0.04, 0.24),
				"dur": total_dur * randf_range(0.84, 1.0),
				"roll": sm_roll,
				"roll_spd": randf_range(-0.36, 0.36),
				"op_peak": randf_range(0.58, 0.78),
				"ember_peak": randf_range(0.52, 0.84),
			})

	# 3. 3D Expanding Shockwave Torus Ring(s) (true 3D geometry visible from every angle!)
	var shock_node: MeshInstance3D = null
	var shock_mat: ShaderMaterial = null
	var shock_node_2: MeshInstance3D = null
	var shock_mat_2: ShaderMaterial = null
	if scale_val >= 0.90:
		shock_node = MeshInstance3D.new()
		shock_node.mesh = _exp_shock_torus_mesh
		var base_rot := Vector3(randf_range(-0.75, 0.75), randf() * TAU, randf_range(-0.75, 0.75))
		shock_node.rotation = base_rot
		shock_mat = ShaderMaterial.new()
		shock_mat.shader = _vol_shock_shader
		shock_mat.set_shader_parameter("progress", 0.0)
		shock_mat.set_shader_parameter("intensity", 0.56)
		shock_mat.set_shader_parameter("ring_col", col.lerp(Color(1.0, 0.88, 0.62), 0.45))
		shock_node.material_override = shock_mat
		shock_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(shock_node)

		if scale_val >= 2.6:
			shock_node_2 = MeshInstance3D.new()
			shock_node_2.mesh = _exp_shock_torus_mesh
			shock_node_2.rotation = Vector3(base_rot.x + PI * 0.48, base_rot.y + 0.65, base_rot.z)
			shock_mat_2 = ShaderMaterial.new()
			shock_mat_2.shader = _vol_shock_shader
			shock_mat_2.set_shader_parameter("progress", 0.0)
			shock_mat_2.set_shader_parameter("intensity", 0.36)
			shock_mat_2.set_shader_parameter("ring_col", col.lerp(Color(1.0, 0.92, 0.70), 0.35))
			shock_node_2.material_override = shock_mat_2
			shock_node_2.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(shock_node_2)

	# 4. Brief Incandescent Flash Sphere + Squadrons Starburst Glint (Desktop >= 0.85)
	var flash_col: Color = Color(0.74, 0.95, 1.0) if is_ion_blast else (Color(0.68, 1.0, 0.78) if is_green_blast else Color(1.0, 0.92, 0.74))
	var flash_sph_mat := ShaderMaterial.new()
	flash_sph_mat.shader = _exp_flash_shader
	flash_sph_mat.render_priority = 3
	flash_sph_mat.set_shader_parameter("flash_col", flash_col)
	flash_sph_mat.set_shader_parameter("fade", 1.0)
	flash_sph_mat.set_shader_parameter("gain", 2.9)
	var flash_sph := MeshInstance3D.new()
	flash_sph.mesh = _exp_lobe_sphere_mesh
	flash_sph.scale = Vector3.ONE * (scale_val * 2.35)
	flash_sph.material_override = flash_sph_mat
	flash_sph.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(flash_sph)

	var glint_mi: MeshInstance3D = null
	var glint_mat: ShaderMaterial = null
	if not is_mob and scale_val >= 0.85 and _anam_glint_shader != null:
		glint_mat = ShaderMaterial.new()
		glint_mat.shader = _anam_glint_shader
		glint_mat.render_priority = 4
		glint_mat.set_shader_parameter("glint_col", flash_col)
		glint_mat.set_shader_parameter("gain", 4.6)
		glint_mat.set_shader_parameter("fade", 1.0)
		glint_mi = MeshInstance3D.new()
		glint_mi.mesh = _quad_mesh
		glint_mi.scale = Vector3(scale_val * 17.5, scale_val * 12.5, 1.0)
		glint_mi.material_override = glint_mat
		glint_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(glint_mi)

	# 5. Dense Sleek Velocity-Stretched HDR Spark Needles + Squadrons Starburst Ember Shower
	var spark_mat := ShaderMaterial.new()
	spark_mat.shader = _spark_shader
	spark_mat.set_shader_parameter("heat", 1.0)
	spark_mat.set_shader_parameter("gain", 8.8)
	var spark_cnt: int = (14 if scale_val < 1.0 else (16 if is_mob else (46 if scale_val >= 2.2 else 32)))
	var sparks: Array[Dictionary] = []
	for si in range(spark_cnt):
		var sp := MeshInstance3D.new()
		sp.mesh = _spark_mesh
		var is_ember_fleck: bool = (si >= (spark_cnt >> 1))
		var s_w: float = scale_val * (randf_range(0.16, 0.36) if is_ember_fleck else randf_range(0.32, 0.72))
		var dir := Vector3(randf_range(-1.0, 1.0), randf_range(-0.62, 1.0), randf_range(-1.0, 1.0)).normalized()
		var spd: float = scale_val * (randf_range(34.0, 118.0) if is_ember_fleck else randf_range(48.0, 108.0))
		var vel: Vector3 = dir * spd
		var len_k: float = 0.064 if is_ember_fleck else 0.135
		var init_len: float = clampf(spd * len_k, (0.85 if is_ember_fleck else 2.2) * scale_val, (6.4 if is_ember_fleck else 13.8) * scale_val)
		sp.material_override = spark_mat
		sp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var ref_u: Vector3 = Vector3.UP if absf(dir.y) < 0.96 else Vector3.RIGHT
		sp.look_at_from_position(dir * scale_val * (randf_range(1.2, 4.2) if is_ember_fleck else 2.2), dir * scale_val * 16.0, ref_u)
		sp.scale = Vector3(s_w, s_w, init_len)
		root.add_child(sp)
		sparks.append({"node": sp, "vel": vel, "w": s_w, "len_k": len_k})

	# 6. Sleek Tumbling Charred Armor Shards (compact dark fragments, zero blocky orange hexagons!)
	var shard_mat := ShaderMaterial.new()
	shard_mat.shader = _shard_shader
	shard_mat.set_shader_parameter("molten_heat", 0.65)
	var shard_cnt: int = 3 if scale_val < 1.0 else (4 if is_mob else 6)
	var shards: Array[Dictionary] = []
	for di in range(shard_cnt):
		var sh := MeshInstance3D.new()
		sh.mesh = _shard_mesh
		sh.scale = Vector3(1.15, 0.42, 0.78) * scale_val * randf_range(0.38, 0.76)
		sh.material_override = shard_mat
		sh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var ddir := Vector3(randf_range(-1.0, 1.0), randf_range(-0.35, 1.0), randf_range(-1.0, 1.0)).normalized()
		sh.position = ddir * scale_val * 2.2
		sh.rotation = Vector3(randf() * TAU, randf() * TAU, randf() * TAU)
		root.add_child(sh)
		shards.append({
			"node": sh,
			"vel": ddir * scale_val * randf_range(16.0, 38.0),
			"spin": Vector3(randf_range(-6.0, 6.0), randf_range(-6.0, 6.0), randf_range(-6.0, 6.0)),
		})

	# 7. Punchier Short-Lived HDR OmniLight3D Flash Bounce onto Nearby Hulls (disabled on mobile performance!)
	var flash := OmniLight3D.new()
	flash.light_color = col.lerp(Color(1.0, 0.80, 0.44), 0.38)
	var allow_exp_lt: bool = not _is_mobile_perf_safe()
	var peak_e: float = clampf(8.6 * scale_val, 3.2, 42.0)
	flash.light_energy = peak_e if allow_exp_lt else 0.0
	flash.visible = allow_exp_lt
	flash.omni_range = clampf(54.0 * scale_val, 30.0, 260.0)
	flash.omni_attenuation = 1.45
	flash.light_specular = 1.65
	flash.light_volumetric_fog_energy = 0.0
	root.add_child(flash)

	add_child(root)
	_explosions.append({
		"node": root,
		"pyro_bursts": pyro_bursts,
		"smoke_puffs": smoke_puffs,
		"core_mi": core_mi,
		"core_mat": core_mat,
		"lobes": lobes,
		"sparks": sparks,
		"spark_mat": spark_mat,
		"shards": shards,
		"shard_mat": shard_mat,
		"shock_node": shock_node,
		"shock_mat": shock_mat,
		"shock_node_2": shock_node_2,
		"shock_mat_2": shock_mat_2,
		"flash_sph": flash_sph,
		"flash_sph_mat": flash_sph_mat,
		"glint_mi": glint_mi,
		"glint_mat": glint_mat,
		"flash": flash,
		"flash_e": peak_e,
		"base_s": scale_val,
		"t": 0.0,
		"dur": total_dur,
		"fire_dur": fire_dur,
	})
	if scale_val >= 1.6:
		var ring_nrm: Vector3 = Vector3(randf_range(-0.32, 0.32), 1.0, randf_range(-0.32, 0.32)).normalized()
		var ring_c: Color = Color(0.42, 0.90, 1.0) if is_ion_blast else (Color(0.38, 1.0, 0.56) if is_green_blast else col.lerp(Color(1.0, 0.84, 0.48), 0.45))
		var ring_rad: float = clampf(scale_val * 18.5, 22.0, 145.0)
		var ring_dur: float = clampf(0.48 + scale_val * 0.06, 0.50, 0.90)
		spawn_shockwave_ring(pos, ring_nrm, ring_rad, ring_c, ring_dur, 0.22)
	explosion_spawned.emit(pos, scale_val, col)

func spawn_smoke_plume(pos: Vector3, drift_vel: Vector3 = Vector3(0.0, 4.0, 0.0), scale_val: float = 2.0, duration: float = 6.5, ember_amt: float = 0.36, ember_col: Color = Color(1.0, 0.44, 0.10)) -> void:
	if _is_space_vacuum_map():
		return
	_ensure_vfx_textures()
	if (not _use_soot_6dir and _puff_tex == null) or _soot_shader == null:
		return
	if not _sun_synced:
		_refresh_scene_sun_lighting(0.0, true)
	var is_mob: bool = _is_mobile_mode_safe()
	var max_plumes: int = MAX_SMOKE_PLUMES_MOBILE if is_mob else MAX_SMOKE_PLUMES_DESKTOP
	while _smoke_plumes.size() >= max_plumes:
		var old_p: Dictionary = _smoke_plumes[0]
		var old_n: Node3D = old_p.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		_smoke_plumes.remove_at(0)

	var root := Node3D.new()
	root.position = pos
	var mob_f: float = 1.0 if is_mob else 0.0
	var s_val: float = maxf(0.4, scale_val)
	var soft_d: float = 0.0 if is_mob else clampf(s_val * 4.0, 5.0, 34.0)
	var puff_cnt: int = 4 if is_mob else 8
	var eff_vel: Vector3 = drift_vel if drift_vel.length_squared() > 0.01 else Vector3(0.0, 4.5, 0.0)
	var puffs: Array[Dictionary] = []
	for pi in range(puff_cnt):
		var ph0: float = float(pi) / float(puff_cnt)
		var sm_mat := ShaderMaterial.new()
		_bind_soot_material(sm_mat)
		sm_mat.render_priority = 0
		sm_mat.set_shader_parameter("cell_idx", float((pi * 3 + randi()) % 16))
		var roll_v: float = randf_range(0.0, TAU)
		sm_mat.set_shader_parameter("roll_angle", roll_v)
		sm_mat.set_shader_parameter("flip_x", 1.0 if (pi % 2 == 1) else 0.0)
		sm_mat.set_shader_parameter("ember_col", ember_col)
		sm_mat.set_shader_parameter("ember_amt", ember_amt * pow(maxf(0.0, 1.0 - ph0), 1.6))
		sm_mat.set_shader_parameter("opacity", sin(clampf(ph0, 0.05, 0.95) * PI) * 0.72)
		sm_mat.set_shader_parameter("soft_fade_dist", soft_d)
		sm_mat.set_shader_parameter("mobile_fast", mob_f)
		_apply_sun_to_smoke_mat(sm_mat)

		var mi := MeshInstance3D.new()
		mi.mesh = _quad_mesh
		var jitter := Vector3(randf_range(-1.8, 1.8), randf_range(-0.8, 0.8), randf_range(-1.8, 1.8)) * s_val
		var rise_span: float = s_val * 24.0
		var p_dir: Vector3 = eff_vel.normalized()
		mi.position = p_dir * (ph0 * rise_span) + jitter * (0.35 + ph0 * 0.85)
		var sz_now: float = s_val * lerpf(6.5, 19.5, pow(ph0, 0.72))
		mi.scale = Vector3.ONE * sz_now
		mi.material_override = sm_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(mi)
		puffs.append({
			"node": mi,
			"mat": sm_mat,
			"phase": ph0,
			"jitter": jitter,
			"roll": roll_v,
			"roll_spd": randf_range(-0.34, 0.34),
			"cycle_rate": randf_range(0.16, 0.24),
			"op_peak": randf_range(0.62, 0.80),
		})
	add_child(root)
	_smoke_plumes.append({
		"node": root,
		"puffs": puffs,
		"vel": eff_vel,
		"scale": s_val,
		"ember_base": ember_amt,
		"t": 0.0,
		"dur": maxf(1.0, duration),
	})

func spawn_fighter_smoke_puff(pos: Vector3, drift_vel: Vector3 = Vector3.ZERO, size_m: float = 1.5, duration: float = 1.35, ember_amt: float = 0.56, ember_col: Color = Color(1.0, 0.44, 0.10)) -> void:
	_ensure_vfx_textures()
	if (not _use_soot_6dir and _puff_tex == null) or _soot_shader == null:
		return
	if not _sun_synced:
		_refresh_scene_sun_lighting(0.0, true)
	var is_mob: bool = _is_mobile_mode_safe()
	var max_p: int = MAX_FIGHTER_PUFFS_MOBILE if is_mob else MAX_FIGHTER_PUFFS_DESKTOP
	while _fighter_puffs.size() >= max_p:
		var old_fp: Dictionary = _fighter_puffs[0]
		var old_n: Node3D = old_fp.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		_fighter_puffs.remove_at(0)

	var sz0: float = clampf(size_m, 0.45, 3.8)
	var sm_mat := ShaderMaterial.new()
	_bind_soot_material(sm_mat)
	sm_mat.render_priority = 0
	sm_mat.set_shader_parameter("cell_idx", float(randi() % 16))
	var r0: float = randf_range(0.0, TAU)
	sm_mat.set_shader_parameter("roll_angle", r0)
	sm_mat.set_shader_parameter("flip_x", 1.0 if (randf() > 0.5) else 0.0)
	sm_mat.set_shader_parameter("ember_col", ember_col)
	sm_mat.set_shader_parameter("ember_amt", ember_amt)
	sm_mat.set_shader_parameter("opacity", 0.0)
	sm_mat.set_shader_parameter("soft_fade_dist", 0.0 if is_mob else clampf(sz0 * 1.4, 1.4, 5.5))
	sm_mat.set_shader_parameter("mobile_fast", 1.0 if is_mob else 0.0)
	_apply_sun_to_smoke_mat(sm_mat)
	# Rich dark charcoal battle-soot tint so fighter damage trails read vividly against bright clouds & space
	sm_mat.set_shader_parameter("lit_col", Color(0.28, 0.25, 0.24))
	sm_mat.set_shader_parameter("dark_col", Color(0.05, 0.045, 0.05))

	var mi := MeshInstance3D.new()
	mi.mesh = _quad_mesh
	mi.position = pos
	mi.scale = Vector3.ONE * sz0
	mi.material_override = sm_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	_fighter_puffs.append({
		"node": mi,
		"mat": sm_mat,
		"vel": drift_vel + Vector3(randf_range(-1.6, 1.6), randf_range(-1.0, 1.8), randf_range(-1.6, 1.6)),
		"sz0": sz0,
		"sz1": sz0 * 2.55,
		"roll": r0,
		"roll_spd": randf_range(-1.2, 1.2),
		"ember0": ember_amt,
		"op_peak": randf_range(0.68, 0.84),
		"t": 0.0,
		"dur": maxf(0.45, duration),
	})


func spawn_fighter_kill_explosion(pos: Vector3, ship_extent: float = 10.0, col: Color = Color(1.0, 0.62, 0.16), by_player: bool = false) -> void:
	# Unmistakable high-visibility 3D starfighter kill detonation: punchy fireball + shockwave + crisp kill boom!
	var main_s: float = clampf(ship_extent * 0.34, 3.2, 5.4)
	spawn_explosion(pos, main_s, col, false)
	var fa_k: Node = _get_flight_audio()
	if fa_k != null and fa_k.has_method("play_explosion"):
		fa_k.call("play_explosion", false, pos, 1.5 if by_player else -0.5)
	# Crisp offset secondary fuel-tank rupture pop so kills read unmistakably at 300-900m range
	if not _is_mobile_mode_safe():
		var off := Vector3(randf_range(-3.5, 3.5), randf_range(-2.2, 3.2), randf_range(-3.5, 3.5))
		spawn_explosion(pos + off, main_s * 0.56, Color(1.0, 0.80, 0.34), false)

func spawn_seismic_charge(origin: Vector3, drop_vel: Vector3, faction: String, is_player: bool, instant_blast: bool = false) -> void:
	var root := Node3D.new()
	root.position = origin

	var can := Node3D.new()
	var body := MeshInstance3D.new()
	var cm := CylinderMesh.new(); cm.top_radius = 1.6; cm.bottom_radius = 1.6; cm.height = 3.2; cm.radial_segments = 14
	var bmat := StandardMaterial3D.new()
	bmat.albedo_color = Color(0.24, 0.28, 0.34)
	bmat.metallic = 0.85
	bmat.roughness = 0.28
	body.mesh = cm; body.material_override = bmat; can.add_child(body)
	var band := MeshInstance3D.new()
	var bdm := CylinderMesh.new(); bdm.top_radius = 1.72; bdm.bottom_radius = 1.72; bdm.height = 0.65; bdm.radial_segments = 14
	var bm := StandardMaterial3D.new()
	bm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bm.albedo_color = Color(0.32, 0.90, 1.0)
	bm.emission_enabled = true; bm.emission = Color(0.28, 0.86, 1.0); bm.emission_energy_multiplier = 5.0
	band.mesh = bdm; band.material_override = bm; can.add_child(band)
	root.add_child(can)

	var ring_mi := MeshInstance3D.new()
	var qm := PlaneMesh.new()
	qm.size = Vector2(2.0, 2.0)
	ring_mi.mesh = qm
	var rmat := ShaderMaterial.new()
	rmat.shader = _seismic_shader
	rmat.set_shader_parameter("progress", 0.0)
	ring_mi.material_override = rmat
	ring_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ring_mi.visible = false
	root.add_child(ring_mi)

	var core_mi := MeshInstance3D.new()
	var sm := SphereMesh.new(); sm.radius = 1.0; sm.height = 2.0; sm.radial_segments = 14; sm.rings = 10
	# Glows from the middle and fades towards the rim. In one flat colour the ball looked like a paper disc.
	var cmat := ShaderMaterial.new()
	cmat.shader = _comp_beam_shader
	cmat.set_shader_parameter("beam_col", Color(0.28, 0.88, 1.0))
	cmat.set_shader_parameter("core_col", Color(0.88, 0.99, 1.0))
	core_mi.mesh = sm; core_mi.material_override = cmat; core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	core_mi.visible = false
	root.add_child(core_mi)

	var flash := OmniLight3D.new()
	flash.light_color = Color(0.28, 0.90, 1.0)
	flash.light_energy = 0.0
	flash.omni_range = 320.0
	flash.light_volumetric_fog_energy = 0.0
	root.add_child(flash)

	add_child(root)
	var entry := {
		"node": root,
		"can": can,
		"ring": ring_mi,
		"ring_mat": rmat,
		"core": core_mi,
		"core_mat": cmat,
		"flash": flash,
		"vel": drop_vel,
		"faction": faction,
		"is_player": is_player,
		"t": 0.78 if instant_blast else 0.0,
		"detonated": false,
		"blast_t": 0.0,
	}
	_seismic_charges.append(entry)
	if instant_blast:
		_detonate_seismic(entry)
	else:
		# Episode II acoustic vacuum: suck all surrounding music/engines/SFX into silence before detonation!
		var fa_s: Node = _get_flight_audio()
		if fa_s != null and fa_s.has_method("trigger_seismic_vacuum"):
			fa_s.call("trigger_seismic_vacuum", 0.82)

func _detonate_seismic(sc: Dictionary) -> void:
	sc["detonated"] = true
	(sc["can"] as Node3D).visible = false
	(sc["ring"] as MeshInstance3D).visible = true
	(sc["core"] as MeshInstance3D).visible = true
	var root: Node3D = sc["node"]
	var blast_pos := root.global_position
	var fa_d: Node = _get_flight_audio()
	if fa_d != null:
		var use_3d_s: bool = fa_d.get("_audio_3d_root") != null
		if fa_d.has_method("trigger_seismic_detonation"):
			fa_d.call("trigger_seismic_detonation", blast_pos, use_3d_s)
		elif use_3d_s and fa_d.has_method("play_sfx_3d"):
			fa_d.call("play_sfx_3d", blast_pos, "seismic_blast", -3.0, 2400.0)
		elif fa_d.has_method("play_sfx"):
			fa_d.call("play_sfx", "seismic_blast", -3.5)
	var fac: String = str(sc["faction"])
	var is_p: bool = bool(sc["is_player"])
	spawn_shockwave_ring(blast_pos, Vector3.UP, 265.0, Color(0.32, 0.92, 1.0), 1.35, 0.16)
	seismic_charge_detonated.emit(blast_pos, 260.0)
	for t in _targets:
		if not is_instance_valid(t) or not t.has_method("apply_hit"):
			continue
		if t.get("alive") != null and not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == fac:
			continue
		if blast_pos.distance_to(t.global_position) <= 220.0:
			t.call("apply_hit", 185.0, is_p)
			if is_p:
				player_landed_hit.emit()

func fire_composite_beam(origin_node: Node3D, duration: float, faction: String, is_player: bool) -> void:
	var root := Node3D.new()
	var len_m: float = 950.0
	var focal_z: float = -18.5
	var origin_sid: String = ""
	if origin_node != null and is_instance_valid(origin_node) and origin_node.get("ship_id") != null:
		origin_sid = str(origin_node.get("ship_id")).to_lower()
	# Prototype B-Wing composite laser is vivid Rebels RED; LAAT gunship composite turrets remain emerald green.
	var is_bwing_beam: bool = ("bwing" in origin_sid) or (origin_sid != "laat" and faction == "alliance")
	var beam_primary: Color = Color(1.0, 0.10, 0.06) if is_bwing_beam else Color(0.20, 1.0, 0.36)
	var beam_core: Color = Color(1.0, 0.94, 0.90) if is_bwing_beam else Color(0.92, 1.0, 0.94)
	var beam_sheath: Color = Color(1.0, 0.16, 0.08) if is_bwing_beam else Color(0.14, 0.96, 0.44)
	var beam_sheath_core: Color = Color(1.0, 0.62, 0.48) if is_bwing_beam else Color(0.68, 1.0, 0.80)
	var beam_glint: Color = Color(1.0, 0.28, 0.18) if is_bwing_beam else Color(0.32, 1.0, 0.52)

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _comp_beam_shader
	core_mat.set_shader_parameter("beam_col", beam_primary)
	core_mat.set_shader_parameter("core_col", beam_core)
	core_mat.set_shader_parameter("intensity", 7.4)
	core_mat.set_shader_parameter("is_ribbon", 0.0)

	var sheath_mat := ShaderMaterial.new()
	sheath_mat.shader = _comp_beam_shader
	sheath_mat.set_shader_parameter("beam_col", beam_sheath)
	sheath_mat.set_shader_parameter("core_col", beam_sheath_core)
	sheath_mat.set_shader_parameter("intensity", 3.4)
	sheath_mat.set_shader_parameter("is_ribbon", 0.0)

	var ribbon_mat := ShaderMaterial.new()
	ribbon_mat.shader = _comp_beam_shader
	ribbon_mat.set_shader_parameter("beam_col", beam_primary)
	ribbon_mat.set_shader_parameter("core_col", beam_core)
	ribbon_mat.set_shader_parameter("intensity", 6.8)
	ribbon_mat.set_shader_parameter("is_ribbon", 1.0)

	var fwd_beam_root := Node3D.new()
	fwd_beam_root.name = "ForwardCompositeLaser"
	fwd_beam_root.position = Vector3(0.0, 0.0, focal_z)
	root.add_child(fwd_beam_root)

	var main_c := MeshInstance3D.new()
	var cm := CylinderMesh.new(); cm.top_radius = 1.25; cm.bottom_radius = 1.25; cm.height = len_m; cm.radial_segments = 16; cm.cap_top = false; cm.cap_bottom = false
	main_c.mesh = cm; main_c.rotation_degrees.x = 90.0; main_c.position.z = -len_m * 0.5
	main_c.material_override = core_mat; main_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	fwd_beam_root.add_child(main_c)

	var outer_c := MeshInstance3D.new()
	var om := CylinderMesh.new(); om.top_radius = 3.2; om.bottom_radius = 3.2; om.height = len_m; om.radial_segments = 16; om.cap_top = false; om.cap_bottom = false
	outer_c.mesh = om; outer_c.rotation_degrees.x = 90.0; outer_c.position.z = -len_m * 0.5
	outer_c.material_override = sheath_mat; outer_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	fwd_beam_root.add_child(outer_c)

	# Crossed full-length volumetric laser ribbons guarantee the straight-ahead composite beam
	# blazes vividly down-range even when viewed directly from behind or inside the cockpit!
	for rdeg in [0.0, 60.0, 120.0]:
		var rmi := MeshInstance3D.new()
		var rqm := PlaneMesh.new()
		rqm.size = Vector2(5.4, len_m)
		rmi.mesh = rqm
		rmi.position = Vector3(0.0, 0.0, -len_m * 0.5)
		rmi.rotation_degrees = Vector3(0.0, 0.0, float(rdeg))
		rmi.material_override = ribbon_mat
		rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		fwd_beam_root.add_child(rmi)

	# Converging wing-tip tributary beams meeting at focal flare ahead of nose
	var trib_pts: Array[Vector3] = []
	if origin_node != null and is_instance_valid(origin_node) and origin_node.has_method("get_beam_muzzle_locals"):
		var custom_pts: Array = origin_node.call("get_beam_muzzle_locals")
		for cp in custom_pts:
			trib_pts.append(cp as Vector3)
	if trib_pts.size() < 2:
		for ti in range(4):
			var a: float = float(ti) * TAU / 4.0
			trib_pts.append(Vector3(cos(a) * 3.8, sin(a) * 3.8, -3.5))
	for p0 in trib_pts:
		var p1 := Vector3(0.0, 0.0, focal_z)
		var tmi := MeshInstance3D.new()
		var tcm := CylinderMesh.new(); tcm.top_radius = 0.36; tcm.bottom_radius = 0.36; tcm.height = p0.distance_to(p1); tcm.radial_segments = 10; tcm.cap_top = false; tcm.cap_bottom = false
		tmi.mesh = tcm; tmi.material_override = core_mat; tmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var mid := (p0 + p1) * 0.5
		var d := (p1 - p0).normalized()
		var ref_v := Vector3.UP if absf(d.y) < 0.92 else Vector3.RIGHT
		var rx := ref_v.cross(d).normalized()
		var fz := rx.cross(d).normalized()
		tmi.transform = Transform3D(Basis(rx, d, fz), mid)
		root.add_child(tmi)

	var foc_sh := Shader.new()
	foc_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;
uniform vec3 glow_col : source_color = vec3(1.0, 0.14, 0.08);
uniform vec3 hot_col : source_color = vec3(1.0, 0.94, 0.90);
uniform float gain = 5.0;
void fragment() {
	float ndv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float f = pow(ndv, 2.2);
	float fil = 0.72 + 0.28 * sin(UV.x * 24.0 + TIME * 16.0) * cos(UV.y * 18.0 - TIME * 12.0);
	ALBEDO = mix(glow_col, hot_col, f * 0.68) * f * fil * gain;
	ALPHA = clamp(f * fil, 0.0, 1.0);
}
"""
	var foc_core_mat := ShaderMaterial.new()
	foc_core_mat.shader = foc_sh
	foc_core_mat.set_shader_parameter("glow_col", beam_primary)
	foc_core_mat.set_shader_parameter("hot_col", beam_core)
	foc_core_mat.set_shader_parameter("gain", 6.0)
	var foc := MeshInstance3D.new()
	var fsm := SphereMesh.new(); fsm.radius = 2.4; fsm.height = 4.8; fsm.radial_segments = 24; fsm.rings = 12
	foc.mesh = fsm; foc.position.z = focal_z; foc.material_override = foc_core_mat; foc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(foc)

	var foc_halo_mat := ShaderMaterial.new()
	foc_halo_mat.shader = foc_sh
	foc_halo_mat.set_shader_parameter("glow_col", beam_sheath)
	foc_halo_mat.set_shader_parameter("hot_col", beam_sheath_core)
	foc_halo_mat.set_shader_parameter("gain", 2.4)
	var foc_h := MeshInstance3D.new()
	var fhm := SphereMesh.new(); fhm.radius = 5.6; fhm.height = 11.2; fhm.radial_segments = 24; fhm.rings = 12
	foc_h.mesh = fhm; foc_h.position.z = focal_z; foc_h.material_override = foc_halo_mat; foc_h.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(foc_h)

	var foc_glint_mat := ShaderMaterial.new()
	foc_glint_mat.shader = _anam_glint_shader
	foc_glint_mat.set_shader_parameter("glint_col", beam_glint)
	foc_glint_mat.set_shader_parameter("gain", 4.8)
	foc_glint_mat.set_shader_parameter("fade", 1.0)
	var foc_glint := MeshInstance3D.new()
	foc_glint.mesh = _quad_mesh
	foc_glint.position.z = focal_z
	foc_glint.scale = Vector3(28.0, 4.2, 1.0)
	foc_glint.material_override = foc_glint_mat
	foc_glint.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(foc_glint)

	var fl := OmniLight3D.new()
	fl.light_color = beam_primary
	fl.light_energy = 9.0
	fl.omni_range = 92.0
	fl.light_volumetric_fog_energy = 0.0
	fl.position.z = focal_z
	root.add_child(fl)

	add_child(root)
	_comp_beams.append({
		"node": root,
		"fwd_beam_root": fwd_beam_root,
		"origin_node": origin_node,
		"core_mat": core_mat,
		"sheath_mat": sheath_mat,
		"ribbon_mat": ribbon_mat,
		"foc_glint_mat": foc_glint_mat,
		"beam_col": beam_primary,
		"light": fl,
		"t": 0.0,
		"dur": duration,
		"len": len_m,
		"faction": faction,
		"is_player": is_player,
		"hit_cd": 0.0,
	})

static func _closest_point_on_seg(p0: Vector3, p1: Vector3, pt: Vector3) -> Vector3:
	var ab: Vector3 = p1 - p0
	var len_sq: float = ab.length_squared()
	if len_sq <= 0.000001:
		return p1
	var u: float = clampf((pt - p0).dot(ab) / len_sq, 0.0, 1.0)
	return p0 + ab * u

static func _is_shield_gen_target(t: Node3D) -> bool:
	if t.get("is_shield_gen") == true or t.get("shield_gen") == true:
		return true
	var dn_v: Variant = t.get("display_name")
	if dn_v != null:
		var low: String = str(dn_v).to_lower()
		if ("shield" in low) or ("grav well" in low) or ("dovin basal" in low):
			return true
	return false

func _bolt_aimed_at_cap_shield_gen(cap: Node3D, cur_pos: Vector3, fwd_dir: Vector3, homing_t: Node3D, max_reach: float) -> bool:
	if not cap.has_method("get_alive_subsystems"):
		return false
	var subs: Array = cap.call("get_alive_subsystems") as Array
	for s_any in subs:
		if not (s_any is Node3D):
			continue
		var sub: Node3D = s_any as Node3D
		if not is_instance_valid(sub) or sub.get("alive") != true:
			continue
		var is_sg: bool = _is_shield_gen_target(sub)
		if not is_sg and sub != homing_t:
			continue
		var to_s: Vector3 = sub.global_position - cur_pos
		var proj: float = to_s.dot(fwd_dir)
		if proj < -2.0 or proj > max_reach:
			continue
		var closest_ray: Vector3 = cur_pos + fwd_dir * maxf(0.0, proj)
		var s_rad: float = float(sub.get("hit_radius")) if sub.get("hit_radius") != null else 18.0
		if closest_ray.distance_to(sub.global_position) <= s_rad * 1.25:
			return true
	return false

func _find_best_projectile_hit(p0: Vector3, p1: Vector3, fwd_dir: Vector3, proj_fac: String, is_p: bool, dmg_val: float, extra_rad: float, homing_t: Node3D, shooter_node: Node3D = null, allow_ff_bots: bool = false, bolt_age: float = 0.0) -> Dictionary:
	var best_t: Node3D = null
	var best_prio: int = 99
	var best_d2: float = 1.0e20
	var best_pt: Vector3 = p1
	var best_nrm: Vector3 = -fwd_dir
	var best_ff: bool = false
	for t in _targets:
		if not is_instance_valid(t) or not t.has_method("apply_hit"):
			continue
		if t.get("alive") != null and not bool(t.get("alive")):
			continue
		var is_ff: bool = false
		if str(t.get("faction")) == proj_fac:
			var can_ff: bool = (
				allow_ff_bots
				and not is_p
				and bolt_age >= 0.14
				and t != shooter_node
				and t.get("is_bot") == true
				and not t.is_in_group("player")
				and t.get("parent_cap") == null
				and not t.has_method("raycast_hull_hit")
			)
			if not can_ff:
				continue
			is_ff = true
		if not is_p and player_neutral and t.is_in_group("player"):
			continue
		if not is_p and t.is_in_group("player") and dmg_val <= 0.0:
			continue
		var base_rad: float = float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0
		if is_ff:
			base_rad *= 0.78
		var c_pt: Vector3 = p1
		var hit_nrm: Vector3 = -fwd_dir
		var d2: float = 0.0
		if t.has_method("raycast_hull_hit"):
			# Hull-accurate 3D mesh/slice raycast for Capital Ships (never explodes in empty air!)
			var hr: Dictionary = t.call("raycast_hull_hit", p0, p1, extra_rad) as Dictionary
			if not bool(hr.get("hit", false)):
				continue
			c_pt = hr.get("pos", p1) as Vector3
			hit_nrm = hr.get("normal", -fwd_dir) as Vector3
			d2 = p0.distance_squared_to(c_pt)
		else:
			var rad: float = base_rad + extra_rad
			c_pt = _closest_point_on_seg(p0, p1, t.global_position)
			d2 = c_pt.distance_squared_to(t.global_position)
			if d2 > rad * rad:
				continue
		var prio: int = 2
		if _is_shield_gen_target(t):
			prio = 0
		elif t.get("parent_cap") != null or base_rad < 65.0:
			prio = 1
		if prio == 2 and t.has_method("get_alive_subsystems"):
			if _bolt_aimed_at_cap_shield_gen(t, c_pt, fwd_dir, homing_t, base_rad * 2.4):
				continue
		if prio < best_prio or (prio == best_prio and d2 < best_d2):
			best_prio = prio
			best_d2 = d2
			best_t = t
			best_pt = c_pt
			best_nrm = hit_nrm
			best_ff = is_ff
	return {"target": best_t, "hit_pos": best_pt, "hit_normal": best_nrm, "friendly_fire": best_ff}

func _process(delta: float) -> void:
	_refresh_bolt_dark_mul(delta)
	_refresh_scene_sun_lighting(delta, false)
	for i in range(_bolts.size() - 1, -1, -1):
		var b: Dictionary = _bolts[i]
		b["life"] = float(b["life"]) - delta
		var n: Node3D = b["node"]
		var ht: Node3D = b.get("homing", null)
		if ht != null and is_instance_valid(ht) and ht.get("alive") == true:
			var spd := float(b.get("speed", 460.0))
			var cur_dir := (b["vel"] as Vector3).normalized()
			var tgt_dir := (ht.global_position - n.global_position).normalized()
			var new_dir := cur_dir.slerp(tgt_dir, clampf(delta * 5.2, 0.0, 1.0)).normalized()
			b["vel"] = new_dir * spd
			n.look_at_from_position(n.global_position, n.global_position + new_dir, Vector3.UP)
		var prev_pos: Vector3 = n.global_position
		n.global_position += (b["vel"] as Vector3) * delta
		var hit := false
		var is_p := bool(b["is_player"])
		var b_fac := str(b["faction"])
		var b_vel: Vector3 = b["vel"] as Vector3
		var b_dir: Vector3 = b_vel.normalized() if b_vel.length_squared() > 0.0001 else Vector3.FORWARD
		var b_age: float = float(b["max_life"]) - float(b["life"])
		var b_shooter: Node3D = b.get("shooter", null) as Node3D
		var b_allow_ff: bool = bool(b.get("allow_ff", false))
		var b_is_ion: bool = bool(b.get("is_ion", false))
		var hit_info: Dictionary = _find_best_projectile_hit(prev_pos, n.global_position, b_dir, b_fac, is_p, float(b["damage"]), 0.0, ht, b_shooter, b_allow_ff, b_age)
		var t: Node3D = hit_info["target"] as Node3D
		var hit_is_ff: bool = bool(hit_info.get("friendly_fire", false))
		if t != null:
			var imp_pos: Vector3 = hit_info["hit_pos"] as Vector3
			var hit_n: Vector3 = hit_info.get("hit_normal", -b_dir) as Vector3
			var hit_shielded: bool = (not _is_shield_gen_target(t)) and (t.get("shields_up") == true or t.get("shielded") == true)
			if is_p:
				if t.has_method("apply_hit_at"):
					t.call("apply_hit_at", float(b["damage"]), true, imp_pos, hit_n)
				else:
					t.call("apply_hit", float(b["damage"]), true)
				if b_is_ion and t.has_method("apply_ion_disable") and bool(t.get("alive")):
					var was_dis: bool = bool(t.call("is_ion_disabled")) if t.has_method("is_ion_disabled") else false
					t.call("apply_ion_disable", 4.8, true)
					if not was_dis:
						ai_ion_disabled.emit(t, true)
				player_landed_hit.emit()
				var exp_col := Color(0.24, 0.88, 1.0) if (hit_shielded or b_is_ion) else Color(1.0, 0.62, 0.18)
				spawn_explosion(imp_pos, 0.82 if b_is_ion else 0.65, exp_col, true)
				hit = true
			elif float(b["damage"]) > 0.0:
				if hit_is_ff:
					var ff_dmg: float = maxf(24.0, float(b["damage"]) * 1.85)
					t.call("apply_hit", ff_dmg, false)
					spawn_explosion(imp_pos, 0.68, Color(1.0, 0.54, 0.16), false)
					ai_friendly_fire_hit.emit(t, b_shooter, not bool(t.get("alive")))
					hit = true
				elif t.is_in_group("player"):
					if t.has_method("apply_hit_at"):
						t.call("apply_hit_at", float(b["damage"]), false, imp_pos, hit_n)
					else:
						t.call("apply_hit", float(b["damage"]), false)
					if b_is_ion and t.has_method("apply_ion_stun"):
						t.call("apply_ion_stun", 1.35)
					hit = true
				else:
					if b_is_ion and t.has_method("apply_ion_disable") and bool(t.get("alive")):
						var was_dis2: bool = bool(t.call("is_ion_disabled")) if t.has_method("is_ion_disabled") else false
						t.call("apply_ion_disable", 3.8, false)
						spawn_explosion(imp_pos, 0.72, Color(0.24, 0.88, 1.0), false)
						if not was_dis2:
							ai_ion_disabled.emit(t, false)
					if float(t.get("hit_radius")) < 60.0 and randf() < 0.20 and not b_is_ion:
						spawn_explosion(imp_pos, 0.48, Color(1.0, 0.66, 0.22), false)
					else:
						var bot_dmg_mul: float = 0.72 if float(b["damage"]) >= 20.0 else 0.32
						if t.has_method("apply_hit_at"):
							t.call("apply_hit_at", float(b["damage"]) * bot_dmg_mul, false, imp_pos, hit_n)
						else:
							t.call("apply_hit", float(b["damage"]) * bot_dmg_mul, false)
					hit = true
		if hit or float(b["life"]) <= 0.0:
			n.queue_free()
			_bolts.remove_at(i)

	# Update muzzle flashes (attached to moving cannon tips; clamp step so shader/frame hiccups never eat a shot flash!)
	var mf_dt: float = minf(delta, 0.033)
	for i in range(_muzzle_flashes.size() - 1, -1, -1):
		var mf: Dictionary = _muzzle_flashes[i]
		mf["t"] = float(mf["t"]) + mf_dt
		var u := clampf(float(mf["t"]) / float(mf["dur"]), 0.0, 1.0)
		var mnode: Node3D = mf["node"]
		if not is_instance_valid(mnode) or u >= 1.0:
			if bool(mf["has_light"]):
				_active_muzzle_lights = maxi(0, _active_muzzle_lights - 1)
			if is_instance_valid(mnode):
				mnode.queue_free()
			_muzzle_flashes.remove_at(i)
			continue
		# Brief blazing ignition plateau (u < 0.18) then snappy optical decay so every shot pops clearly at 60fps & 24fps!
		var decay_u: float = clampf((u - 0.18) / 0.82, 0.0, 1.0)
		var fade_v: float = pow(1.0 - decay_u, 1.75)
		(mf["mat"] as ShaderMaterial).set_shader_parameter("fade", fade_v)
		var cmat: ShaderMaterial = mf.get("core_mat", null) as ShaderMaterial
		if cmat != null:
			cmat.set_shader_parameter("fade", pow(1.0 - decay_u, 2.15))
		var cmi: MeshInstance3D = mf.get("core_mi", null) as MeshInstance3D
		if cmi != null and is_instance_valid(cmi):
			cmi.scale = Vector3.ONE * float(mf.get("core_base_s", 0.8)) * lerpf(1.05, 0.30, decay_u)
		var rmi: MeshInstance3D = mf.get("ray_mi", null) as MeshInstance3D
		if rmi != null and is_instance_valid(rmi):
			rmi.scale = Vector3.ONE * float(mf.get("halo_base_s", 0.9)) * lerpf(0.92, 1.22, pow(u, 0.45))
		var emb_arr: Array = mf.get("embers", []) as Array
		for emb_any in emb_arr:
			var emb: Dictionary = emb_any as Dictionary
			var en: MeshInstance3D = emb.get("node", null) as MeshInstance3D
			if en != null and is_instance_valid(en):
				en.position += (emb["vel"] as Vector3) * mf_dt
			var emat: ShaderMaterial = emb.get("mat", null) as ShaderMaterial
			if emat != null:
				emat.set_shader_parameter("heat", clampf((1.0 - u) * 0.92, 0.0, 1.0))

	# Update dedicated 3D proton / concussion torpedoes & curved exhaust wake ribbons
	var cam := get_viewport().get_camera_3d()
	_update_bolt_lights(cam)
	var cam_pos := cam.global_position if cam != null else Vector3(0.0, 120.0, 500.0)
	for i in range(_torpedoes.size() - 1, -1, -1):
		var tp: Dictionary = _torpedoes[i]
		tp["life"] = float(tp["life"]) - delta
		var tn: Node3D = tp["node"]
		var t_mi: MeshInstance3D = tp["trail_mi"]
		var t_im: ImmediateMesh = tp["trail_im"]
		var tb: Node3D = tp["body"]
		var ht: Node3D = tp.get("homing", null)
		if ht != null and is_instance_valid(ht) and ht.get("alive") == true:
			var tspd := float(tp["speed"])
			var cur_dir := (tp["vel"] as Vector3).normalized()
			var tgt_dir := (ht.global_position - tn.global_position).normalized()
			var new_dir := cur_dir.slerp(tgt_dir, clampf(delta * 4.8, 0.0, 1.0)).normalized()
			tp["vel"] = new_dir * tspd
			var ref_u := Vector3.UP if absf(new_dir.y) < 0.98 else Vector3.RIGHT
			tn.look_at_from_position(tn.global_position, tn.global_position + new_dir, ref_u)
		var prev_tp: Vector3 = tn.global_position
		tn.global_position += (tp["vel"] as Vector3) * delta
		if tb != null and is_instance_valid(tb):
			tb.rotate_z(delta * 6.0)

		var hist: Array = tp["history"]
		var tail_pt := tn.global_position + tn.global_transform.basis.z * 1.15
		tp["sample_cd"] = float(tp["sample_cd"]) - delta
		if float(tp["sample_cd"]) <= 0.0:
			tp["sample_cd"] = 0.022
			hist.push_front(tail_pt)
			while hist.size() > TORPEDO_TRAIL_MAX:
				hist.pop_back()
		elif not hist.is_empty():
			hist[0] = tail_pt

		t_im.clear_surfaces()
		var hcnt := hist.size()
		if hcnt >= 2:
			var tcol: Color = tp["col"]
			t_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
			for hi in range(hcnt):
				var frac := float(hi) / float(maxi(1, hcnt - 1))
				var pt: Vector3 = hist[hi]
				var hw := lerpf(1.35, 0.12, frac)
				var a := pow(1.0 - frac, 1.28) * 0.94
				var col_s := tcol.lerp(Color(1.0, 0.99, 0.96), (1.0 - frac) * 0.62)
				col_s.a = a
				var p_prev: Vector3 = hist[maxi(0, hi - 1)]
				var p_next: Vector3 = hist[mini(hcnt - 1, hi + 1)]
				var seg := p_prev - p_next
				if seg.length_squared() < 0.0001:
					seg = -tn.global_transform.basis.z
				else:
					seg = seg.normalized()
				var to_c := (cam_pos - pt).normalized()
				var side := seg.cross(to_c)
				if side.length_squared() < 0.001:
					side = Vector3.UP
				else:
					side = side.normalized()
				t_im.surface_set_color(col_s)
				t_im.surface_add_vertex(pt + side * hw)
				t_im.surface_set_color(col_s)
				t_im.surface_add_vertex(pt - side * hw)
			t_im.surface_end()

		var t_hit := false
		var t_fac := str(tp["faction"])
		var t_isp := bool(tp["is_player"])
		var t_dmg := float(tp["damage"])
		var hit_pos := tn.global_position
		var t_vel_v: Vector3 = tp["vel"] as Vector3
		var t_fwd: Vector3 = t_vel_v.normalized() if t_vel_v.length_squared() > 0.0001 else Vector3.FORWARD
		var t_info: Dictionary = _find_best_projectile_hit(prev_tp, hit_pos, t_fwd, t_fac, t_isp, t_dmg, 4.0, ht)
		var t_hit_node: Node3D = t_info["target"] as Node3D
		if t_hit_node != null:
			hit_pos = t_info["hit_pos"] as Vector3
			var t_hit_n: Vector3 = t_info.get("hit_normal", -t_fwd) as Vector3
			if t_hit_node.has_method("apply_hit_at"):
				t_hit_node.call("apply_hit_at", t_dmg, t_isp, hit_pos, t_hit_n)
			else:
				t_hit_node.call("apply_hit", t_dmg, t_isp)
			if t_isp:
				player_landed_hit.emit()
			t_hit = true
		if t_hit:
			var tcol2: Color = tp["col"]
			spawn_explosion(hit_pos, 1.9, tcol2.lerp(Color(1.0, 0.72, 0.28), 0.55), t_isp)
			for st_n in _targets:
				if not is_instance_valid(st_n) or not st_n.has_method("apply_hit"):
					continue
				if st_n.get("alive") != null and not bool(st_n.get("alive")):
					continue
				if str(st_n.get("faction")) == t_fac:
					continue
				if hit_pos.distance_to(st_n.global_position) <= 38.0:
					if st_n.has_method("apply_hit_at"):
						var blast_n: Vector3 = hit_pos - st_n.global_position
						blast_n = blast_n.normalized() if blast_n.length_squared() > 0.0001 else Vector3.UP
						st_n.call("apply_hit_at", t_dmg * 0.45, t_isp, st_n.global_position, blast_n)
					else:
						st_n.call("apply_hit", t_dmg * 0.45, t_isp)
		if t_hit or float(tp["life"]) <= 0.0:
			tn.queue_free()
			t_mi.queue_free()
			_torpedoes.remove_at(i)

	# Update pooled capital deflector shield impact ripples (zero per-frame allocations)
	for ri in range(_shield_ripples.size()):
		var sr_slot: Dictionary = _shield_ripples[ri]
		if not bool(sr_slot["active"]):
			continue
		var st_r: float = float(sr_slot["t"]) + delta
		sr_slot["t"] = st_r
		var dur_r: float = float(sr_slot["dur"])
		var u_r: float = clampf(st_r / maxf(0.05, dur_r), 0.0, 1.0)
		var sr_mi: MeshInstance3D = sr_slot["node"] as MeshInstance3D
		if u_r >= 1.0:
			sr_slot["active"] = false
			sr_mi.visible = false
			continue
		var base_r: float = float(sr_slot["radius"])
		var cur_s: float = base_r * lerpf(0.35, 1.45, pow(u_r, 0.68)) * 2.0
		sr_mi.scale = Vector3(cur_s, cur_s, 1.0)
		(sr_slot["mat"] as ShaderMaterial).set_shader_parameter("progress", u_r)

	# Update pooled 3D volumetric expanding shockwave rings (zero per-frame allocations)
	for swi in range(_shockwave_rings.size()):
		var sw_slot: Dictionary = _shockwave_rings[swi]
		if not bool(sw_slot["active"]):
			continue
		var sw_t: float = float(sw_slot["t"]) + delta
		sw_slot["t"] = sw_t
		var sw_dur: float = float(sw_slot["dur"])
		var sw_u: float = clampf(sw_t / maxf(0.05, sw_dur), 0.0, 1.0)
		var sw_mi: MeshInstance3D = sw_slot["node"] as MeshInstance3D
		if sw_u >= 1.0:
			sw_slot["active"] = false
			sw_mi.visible = false
			continue
		var sw_max_r: float = float(sw_slot["max_radius"])
		var sw_thick: float = float(sw_slot["thickness"])
		var sw_ease: float = 1.0 - pow(1.0 - sw_u, 2.55)
		var sw_r: float = sw_max_r * lerpf(0.10, 1.0, sw_ease)
		var sw_h: float = sw_max_r * sw_thick * lerpf(1.15, 0.30, sw_u)
		sw_mi.scale = Vector3(sw_r, sw_h, sw_r)
		(sw_slot["mat"] as ShaderMaterial).set_shader_parameter("progress", sw_u)

	for i in range(_explosions.size() - 1, -1, -1):
		var e: Dictionary = _explosions[i]
		var t_now: float = float(e["t"]) + delta
		e["t"] = t_now
		var dur_e: float = float(e["dur"])
		var u: float = clampf(t_now / dur_e, 0.0, 1.0)
		var bs: float = float(e["base_s"])

		# 1. Layered 64-Frame (8x8) Fluid Pyro Flipbook Bursts (with smooth roll, expansion & blackbody cooling!)
		var pyro_arr: Array = e.get("pyro_bursts", []) as Array
		var pyro_drag: float = exp(-delta * 1.05)
		for pb_any in pyro_arr:
			var pb: Dictionary = pb_any as Dictionary
			var p_del: float = float(pb["delay"])
			var p_node: MeshInstance3D = pb["node"] as MeshInstance3D
			var p_mat: ShaderMaterial = pb["mat"] as ShaderMaterial
			if t_now < p_del:
				p_node.visible = false
				continue
			var p_dur: float = maxf(0.35, float(pb["dur"]))
			var p_u: float = clampf((t_now - p_del) / p_dur, 0.0, 1.0)
			p_node.visible = p_u < 1.0
			if p_u < 1.0:
				var p_vel: Vector3 = (pb["vel"] as Vector3) * pyro_drag
				pb["vel"] = p_vel
				p_node.position += p_vel * delta
				var p_s: float = lerpf(float(pb["s0"]), float(pb["s1"]), pow(p_u, 0.46))
				p_node.scale = Vector3.ONE * p_s
				var p_roll: float = float(pb["roll"]) + float(pb["roll_spd"]) * delta
				pb["roll"] = p_roll
				var f_start: float = float(pb.get("start_f", 0.0))
				var c_bias: float = float(pb.get("cool_bias", 0.0))
				# Non-linear curve: snappy plasma ignition (0-12), lush rolling fireball (12-38), lingering soot & embers (38-63)
				var f_now: float = lerpf(f_start, 63.0, pow(p_u, 0.80))
				var op_now: float = float(pb["op_max"]) * (1.0 - smoothstep(0.84, 1.0, p_u))
				p_mat.set_shader_parameter("frame_f", f_now)
				p_mat.set_shader_parameter("cool_t", clampf(c_bias + pow(p_u, 1.12) * (1.0 - c_bias * 0.4), 0.0, 1.0))
				p_mat.set_shader_parameter("opacity", op_now)
				p_mat.set_shader_parameter("roll_angle", p_roll)

		# Fallback 3D procedural sphere path (only active if pyro atlas missing)
		var core_mi: MeshInstance3D = e.get("core_mi", null) as MeshInstance3D
		var core_mat: ShaderMaterial = e.get("core_mat", null) as ShaderMaterial
		if core_mi != null and core_mat != null:
			var core_u: float = clampf(t_now / (dur_e * 0.92), 0.0, 1.0)
			core_mi.visible = core_u < 1.0
			if core_u < 1.0:
				var core_r: float = bs * lerpf(3.4, 11.8, pow(core_u, 0.48))
				core_mi.scale = Vector3.ONE * core_r
				core_mi.position.y += bs * 1.45 * delta
				core_mat.set_shader_parameter("age", core_u)
				core_mat.set_shader_parameter("disp_amp", lerpf(0.38, 0.68, core_u))

		# 2. Lingering Sun-Lit & Fire-Lit Volumetric Soft-Smoke Trails
		var smoke_arr: Array = e.get("smoke_puffs", []) as Array
		var smoke_drag: float = exp(-delta * 0.72)
		for sm_any in smoke_arr:
			var sm: Dictionary = sm_any as Dictionary
			var sm_del: float = float(sm["delay"])
			var sm_node: MeshInstance3D = sm["node"] as MeshInstance3D
			var sm_mat: ShaderMaterial = sm["mat"] as ShaderMaterial
			if t_now < sm_del:
				sm_node.visible = false
				continue
			var sm_dur: float = maxf(0.5, float(sm["dur"]) - sm_del)
			var sm_u: float = clampf((t_now - sm_del) / sm_dur, 0.0, 1.0)
			sm_node.visible = sm_u < 1.0
			if sm_u < 1.0:
				var sm_vel: Vector3 = (sm["vel"] as Vector3) * smoke_drag
				sm["vel"] = sm_vel
				sm_node.position += sm_vel * delta
				var sm_s: float = lerpf(float(sm["s0"]), float(sm["s1"]), pow(sm_u, 0.56))
				sm_node.scale = Vector3.ONE * sm_s
				var sm_roll: float = float(sm["roll"]) + float(sm["roll_spd"]) * delta
				sm["roll"] = sm_roll
				var fade_in: float = smoothstep(0.0, 0.16, sm_u)
				var fade_out: float = 1.0 - smoothstep(0.56, 1.0, sm_u)
				var sm_op: float = float(sm["op_peak"]) * fade_in * fade_out
				var sm_emb: float = float(sm["ember_peak"]) * pow(maxf(0.0, 1.0 - clampf(sm_u * 2.15, 0.0, 1.0)), 1.55)
				sm_mat.set_shader_parameter("opacity", sm_op)
				sm_mat.set_shader_parameter("ember_amt", sm_emb)
				sm_mat.set_shader_parameter("roll_angle", sm_roll)

		# 3. 3D Velocity-Stretched HDR Spark Needles with radial drag, slight gravity & blackbody cooling
		var drag_k: float = exp(-delta * 1.48)
		var sp_heat: float = pow(maxf(0.0, 1.0 - clampf(t_now / 1.45, 0.0, 1.0)), 1.32)
		var sp_mat: ShaderMaterial = e.get("spark_mat", null) as ShaderMaterial
		if sp_mat != null:
			sp_mat.set_shader_parameter("heat", sp_heat)
		for sp_d in e["sparks"]:
			var spn: MeshInstance3D = sp_d["node"] as MeshInstance3D
			var vel_s: Vector3 = (sp_d["vel"] as Vector3) * drag_k + Vector3(0.0, -9.5 * delta, 0.0)
			sp_d["vel"] = vel_s
			spn.position += vel_s * delta
			var spd_now: float = vel_s.length()
			if spd_now > 0.25:
				var w_s: float = float(sp_d["w"])
				var lk: float = float(sp_d.get("len_k", 0.090))
				var len_s: float = clampf(spd_now * lk, 0.35 * bs, 9.2 * bs)
				spn.scale = Vector3(w_s, w_s, len_s)
			spn.visible = sp_heat > 0.01

		# 4. 3D Tumbling Beveled Armor Shards with molten orange edge cooling & slight gravity arc
		var sh_mat_m: ShaderMaterial = e.get("shard_mat", null) as ShaderMaterial
		if sh_mat_m != null:
			sh_mat_m.set_shader_parameter("molten_heat", pow(maxf(0.0, 1.0 - t_now / 1.8), 1.4))
		for sh_d in e["shards"]:
			var shn: MeshInstance3D = sh_d["node"] as MeshInstance3D
			var spv: Vector3 = sh_d["spin"] as Vector3
			var sh_v: Vector3 = (sh_d["vel"] as Vector3) * exp(-delta * 0.35) + Vector3(0.0, -7.5 * delta, 0.0)
			sh_d["vel"] = sh_v
			shn.position += sh_v * delta
			shn.rotate_x(spv.x * delta)
			shn.rotate_y(spv.y * delta)
			shn.rotate_z(spv.z * delta)

		# 5. 3D Expanding Shockwave Torus Ring(s)
		var sh_n: MeshInstance3D = e.get("shock_node", null) as MeshInstance3D
		var sh_m: ShaderMaterial = e.get("shock_mat", null) as ShaderMaterial
		if sh_n != null and sh_m != null:
			var su: float = clampf(t_now / 0.56, 0.0, 1.0)
			sh_n.visible = (su < 1.0)
			var sr: float = lerpf(1.8, 19.5, pow(su, 0.54)) * bs
			var sthick: float = lerpf(1.4, 0.45, su) * bs
			sh_n.scale = Vector3(sr, sthick, sr)
			sh_m.set_shader_parameter("progress", su)
		var sh_n2: MeshInstance3D = e.get("shock_node_2", null) as MeshInstance3D
		var sh_m2: ShaderMaterial = e.get("shock_mat_2", null) as ShaderMaterial
		if sh_n2 != null and sh_m2 != null:
			var su2: float = clampf(t_now / 0.62, 0.0, 1.0)
			sh_n2.visible = (su2 < 1.0)
			var sr2: float = lerpf(1.5, 17.2, pow(su2, 0.54)) * bs
			var sthick2: float = lerpf(1.2, 0.38, su2) * bs
			sh_n2.scale = Vector3(sr2, sthick2, sr2)
			sh_m2.set_shader_parameter("progress", su2)

		# 6. Brief Incandescent Flash Sphere + Anamorphic Glint
		var fs_n: MeshInstance3D = e.get("flash_sph", null) as MeshInstance3D
		var fs_m: ShaderMaterial = e.get("flash_sph_mat", null) as ShaderMaterial
		if fs_n != null and fs_m != null:
			var fu: float = clampf(t_now / 0.075, 0.0, 1.0)
			fs_n.visible = (fu < 1.0)
			if fu < 1.0:
				fs_n.scale = Vector3.ONE * bs * lerpf(1.6, 3.4, pow(fu, 0.6))
				fs_m.set_shader_parameter("fade", pow(1.0 - fu, 2.6))
		var gl_n: MeshInstance3D = e.get("glint_mi", null) as MeshInstance3D
		var gl_m: ShaderMaterial = e.get("glint_mat", null) as ShaderMaterial
		if gl_n != null and gl_m != null:
			var gu: float = clampf(t_now / 0.16, 0.0, 1.0)
			gl_n.visible = (gu < 1.0)
			if gu < 1.0:
				gl_n.scale = Vector3(bs * lerpf(14.0, 26.0, gu), bs * lerpf(2.8, 1.1, gu), 1.0)
				gl_m.set_shader_parameter("fade", pow(1.0 - gu, 2.2))

		var fl: OmniLight3D = e["flash"] as OmniLight3D
		if fl.visible:
			fl.light_energy = float(e["flash_e"]) * pow(maxf(0.0, 1.0 - clampf(t_now / 0.92, 0.0, 1.0)), 2.35)
		if u >= 1.0:
			(e["node"] as Node3D).queue_free()
			_explosions.remove_at(i)

	# Update lingering sun-lit volumetric smoke plumes spawned via spawn_smoke_plume()
	for i in range(_smoke_plumes.size() - 1, -1, -1):
		var pl: Dictionary = _smoke_plumes[i]
		var pt: float = float(pl["t"]) + delta
		pl["t"] = pt
		var pdur: float = float(pl["dur"])
		var pu: float = clampf(pt / pdur, 0.0, 1.0)
		var env_fade: float = 1.0 - smoothstep(0.76, 1.0, pu)
		var s_val: float = float(pl["scale"])
		var p_vel: Vector3 = pl["vel"] as Vector3
		var p_dir: Vector3 = p_vel.normalized() if p_vel.length_squared() > 0.001 else Vector3.UP
		var rise_span: float = s_val * 24.0
		var emb_base: float = float(pl["ember_base"]) * (1.0 - smoothstep(0.55, 0.95, pu))
		for pf_any in (pl["puffs"] as Array):
			var pf: Dictionary = pf_any as Dictionary
			var ph: float = fposmod(float(pf["phase"]) + delta * float(pf["cycle_rate"]), 1.0)
			pf["phase"] = ph
			var r_ang: float = float(pf["roll"]) + float(pf["roll_spd"]) * delta
			pf["roll"] = r_ang
			var pnode: MeshInstance3D = pf["node"] as MeshInstance3D
			var pmat: ShaderMaterial = pf["mat"] as ShaderMaterial
			var jit: Vector3 = pf["jitter"] as Vector3
			pnode.position = p_dir * (ph * rise_span) + jit * (0.35 + ph * 0.95)
			var sz_p: float = s_val * lerpf(6.5, 20.5, pow(ph, 0.70))
			pnode.scale = Vector3.ONE * sz_p
			var ph_fade: float = smoothstep(0.0, 0.16, ph) * (1.0 - smoothstep(0.62, 1.0, ph))
			pmat.set_shader_parameter("opacity", float(pf["op_peak"]) * ph_fade * env_fade)
			pmat.set_shader_parameter("ember_amt", emb_base * pow(maxf(0.0, 1.0 - ph), 1.65))
			pmat.set_shader_parameter("roll_angle", r_ang)
		if pu >= 1.0:
			(pl["node"] as Node3D).queue_free()
			_smoke_plumes.remove_at(i)

	# Update sleek fighter-scale dark soot & ember damage trail puffs
	for i in range(_fighter_puffs.size() - 1, -1, -1):
		var fp: Dictionary = _fighter_puffs[i]
		var fnode: MeshInstance3D = fp["node"] as MeshInstance3D
		if fnode == null or not is_instance_valid(fnode):
			_fighter_puffs.remove_at(i)
			continue
		var ft: float = float(fp["t"]) + delta
		fp["t"] = ft
		var fu: float = clampf(ft / float(fp["dur"]), 0.0, 1.0)
		var fvel: Vector3 = (fp["vel"] as Vector3) * exp(-1.25 * delta)
		fp["vel"] = fvel
		fnode.position += fvel * delta
		var fsz: float = lerpf(float(fp["sz0"]), float(fp["sz1"]), pow(fu, 0.68))
		fnode.scale = Vector3.ONE * fsz
		var fr: float = float(fp["roll"]) + float(fp["roll_spd"]) * delta
		fp["roll"] = fr
		var fmat: ShaderMaterial = fp["mat"] as ShaderMaterial
		var fade_a: float = smoothstep(0.0, 0.10, fu) * (1.0 - smoothstep(0.48, 1.0, fu))
		fmat.set_shader_parameter("opacity", float(fp["op_peak"]) * fade_a)
		fmat.set_shader_parameter("ember_amt", float(fp["ember0"]) * pow(maxf(0.0, 1.0 - fu), 2.1))
		fmat.set_shader_parameter("roll_angle", fr)
		if fu >= 1.0:
			fnode.queue_free()
			_fighter_puffs.remove_at(i)

	for i in range(_seismic_charges.size() - 1, -1, -1):
		var sc: Dictionary = _seismic_charges[i]
		var root_s: Node3D = sc["node"]
		if not bool(sc["detonated"]):
			sc["t"] = float(sc["t"]) + delta
			var st_c: float = float(sc["t"])
			root_s.global_position += (sc["vel"] as Vector3) * delta
			(sc["can"] as Node3D).rotate_x(delta * 5.2)
			(sc["can"] as Node3D).rotate_z(delta * 3.8)
			# Iconic Episode II brief implosion pinch before razor-bright ring blast
			if st_c >= 0.68:
				var pinch_u: float = clampf((st_c - 0.68) / 0.17, 0.0, 1.0)
				var core_p: MeshInstance3D = sc["core"]
				core_p.visible = true
				core_p.scale = Vector3.ONE * lerpf(9.5, 1.8, pinch_u)
				(sc["core_mat"] as ShaderMaterial).set_shader_parameter("intensity", lerpf(1.7, 5.9, pinch_u))
				(sc["flash"] as OmniLight3D).light_energy = lerpf(3.0, 12.0, pinch_u)
			if st_c >= 0.85:
				_detonate_seismic(sc)
		else:
			sc["blast_t"] = float(sc["blast_t"]) + delta
			var u := clampf(float(sc["blast_t"]) / 1.45, 0.0, 1.0)
			var r_now := lerpf(8.0, 275.0, pow(u, 0.64))
			var ring_n: MeshInstance3D = sc["ring"]
			ring_n.scale = Vector3(r_now, 1.0, r_now)
			(sc["ring_mat"] as ShaderMaterial).set_shader_parameter("progress", u)
			var core_n: MeshInstance3D = sc["core"]
			core_n.scale = Vector3.ONE * lerpf(18.0, 2.0, u)
			(sc["core_mat"] as ShaderMaterial).set_shader_parameter("intensity", (1.0 - u) * 5.5)
			(sc["flash"] as OmniLight3D).light_energy = 22.0 * pow(1.0 - u, 1.75)
			if u >= 1.0:
				root_s.queue_free()
				_seismic_charges.remove_at(i)

	for i in range(_comp_beams.size() - 1, -1, -1):
		var cb: Dictionary = _comp_beams[i]
		cb["t"] = float(cb["t"]) + delta
		var onode: Node3D = cb["origin_node"]
		var root_b: Node3D = cb["node"]
		if onode == null or not is_instance_valid(onode) or float(cb["t"]) >= float(cb["dur"]):
			root_b.queue_free()
			_comp_beams.remove_at(i)
			continue
		root_b.global_transform = onode.global_transform
		var u := clampf(float(cb["t"]) / float(cb["dur"]), 0.0, 1.0)
		var env_f := clampf(sin(u * PI) * 1.4, 0.0, 1.0)
		# Rapidly shoot forward laser straight out from convergence point (0..0.14s charge-and-lance extension!)
		var shoot_u: float = clampf((u - 0.05) / 0.12, 0.0, 1.0)
		var fwd_root: Node3D = cb.get("fwd_beam_root", null) as Node3D
		if fwd_root != null and is_instance_valid(fwd_root):
			fwd_root.visible = shoot_u > 0.01
			fwd_root.scale = Vector3(1.0, 1.0, maxf(0.02, shoot_u))
		(cb["core_mat"] as ShaderMaterial).set_shader_parameter("intensity", 7.4 * env_f)
		(cb["sheath_mat"] as ShaderMaterial).set_shader_parameter("intensity", 3.4 * env_f)
		var rmat: ShaderMaterial = cb.get("ribbon_mat", null) as ShaderMaterial
		if rmat != null:
			rmat.set_shader_parameter("intensity", 6.8 * env_f)
		var fgm: ShaderMaterial = cb.get("foc_glint_mat", null) as ShaderMaterial
		if fgm != null:
			fgm.set_shader_parameter("fade", env_f)
		(cb["light"] as OmniLight3D).light_energy = 9.0 * env_f
		var b_col: Color = cb.get("beam_col", Color(1.0, 0.14, 0.08)) as Color
		cb["hit_cd"] = float(cb["hit_cd"]) - delta
		if float(cb["hit_cd"]) <= 0.0 and shoot_u > 0.35:
			cb["hit_cd"] = 0.12
			var ray_o := onode.global_position
			var ray_d := -onode.global_transform.basis.z
			var b_len := float(cb["len"]) * shoot_u
			var b_fac := str(cb["faction"])
			var is_pb := bool(cb["is_player"])
			for t in _targets:
				if not is_instance_valid(t) or not t.has_method("apply_hit"):
					continue
				if t.get("alive") != null and not bool(t.get("alive")):
					continue
				if str(t.get("faction")) == b_fac:
					continue
				var rel := t.global_position - ray_o
				var proj := rel.dot(ray_d)
				if proj < 0.0 or proj > b_len:
					continue
				var closest := ray_o + ray_d * proj
				var rad := (float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0) + 14.0
				if closest.distance_to(t.global_position) <= rad:
					if t.has_method("apply_hit_at"):
						t.call("apply_hit_at", 28.0, is_pb, closest, -ray_d)
					else:
						t.call("apply_hit", 28.0, is_pb)
					if is_pb:
						player_landed_hit.emit()
					if randf() < 0.65:
						spawn_explosion(closest, 1.25, b_col, false)
