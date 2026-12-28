class_name ScarifHammerheadRam
extends Node3D

# Rogue One (2016) AAA Scarif Hammerhead Corvette -> Twin ISD Scissor-Slice ->
# Severed Bridge Tower -> Shield Gate Obliteration Cinema Overhaul (v2).
#
# Deterministic at any ram_t in [0.0, 16.5] for both live gameplay and instant
# preview scrubbing (setup_scarif_hammerhead_preview).
# Strictly 7-bit ASCII. Pure PBR and additive spatial shaders (no screen-read passes).
# Uses ResourceLoader.exists and get_node_or_null; zero text overlays.

const GLB_SEVERED_BRIDGE := "res://assets/env/scarif_isd_severed_bridge_aaa.glb"
const GLB_HULL_GASH := "res://assets/env/scarif_isd_hull_gash_aaa.glb"
const GLB_HULL_SLAB := "res://assets/env/scarif_isd_hull_slab_aaa.glb"
const GLB_GIRDER_WRECK := "res://assets/env/scarif_isd_girder_wreck_aaa.glb"
const GLB_GATE_ARC := "res://assets/env/scarif_isd_gate_arc_aaa.glb"

# Synchronized Rogue One cinema timeline milestones (seconds)
# Verified against all 5 hero cinema beats (3.2s, 6.1s, 7.4s, 10.8s, 13.6s) and Selftest #80 (6.45s, 13.60s)
const T_HH_IMPACT := 2.60
const T_FIRST_GRIND := 5.38
const T_NECK_IMPACT := 5.95
const T_BRIDGE_SEVER := 6.30
const T_PEEL_AND_DIVE := 8.80
const T_GATE_IMPACT := 11.40
const T_GATE_SHATTER := 12.60
const T_SHIELD_BROKEN := 12.80
const T_COLLAPSE_END := 16.00
const T_SEQUENCE_END := 16.50

# Audited local anchors in ISD1/ISD2 HullRoot space (extent=520.0):
# - ISD bow tip at (0, -34.4, +260), stern at Z=-260
# - ISD1 mid-aft -X wedge rim at (-108, -24, -68), inward flank normal yaw = +16 deg
# - Hammerhead (+X prow at +97.5) buried 11m into flank: (-191.2, -24.0, -44.2)
# - ISD2 Sub_Bridge center at (0, +53.2, -198.5), narrow neck shear pivot at (0, +33.0, -198.0)
const HH_BITE_LOCAL := Vector3(-108.0, -24.0, -68.0)
const HH_LOCK_POS_LOCAL := Vector3(-191.2, -24.0, -44.2)
const HH_LOCK_ROT_LOCAL_DEG := Vector3(0.0, 16.0, -3.0)
const ISD1_HULL_YAW_DEG := 6.0
const ISD2_HULL_YAW_DEG := -12.0
const ISD1_BOW_TIP_LOCAL := Vector3(0.0, -34.4, 260.0)
const ISD2_BRIDGE_PIVOT_LOCAL := Vector3(0.0, 33.0, -198.0)
const ISD2_SEV_BRIDGE_OFFSET := Vector3(0.0, 5.2, 2.0)
const ISD2_BRIDGE_NECK_LOCAL := Vector3(0.0, 38.2, -196.0)
const ISD2_NECK_WOUND_LOCAL := Vector3(0.0, 32.0, -198.0)
const ISD2_SEAM_GASH_LOCAL := Vector3(-18.0, 22.0, -190.0)
const ISD1_BOW_GASH_LOCAL := Vector3(0.0, -33.5, 244.0)
const GATE_LOCAL_CENTER := Vector3(0.0, 1410.0, -520.0)

const SPARK_COUNT := 520
const SHRAPNEL_COUNT := 64
const SMOKE_PLUME_COUNT := 64
const DECK_FLASH_COUNT := 16

const HH_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(0.86, 0.97, 1.0);
uniform vec3 outer_col : source_color = vec3(0.04, 0.42, 1.0);
uniform float gain = 1.65;
uniform float overdrive = 0.0;
uniform float sim_t = 0.0;
uniform float is_core = 0.0;

varying float v_along;
varying float v_ang;

void vertex() {
	v_along = clamp(0.5 - VERTEX.y / 52.0, 0.0, 1.0);
	v_ang = atan(VERTEX.z, VERTEX.x);
	float ripple = sin(v_along * 22.0 - sim_t * 42.0 + v_ang * 3.0) * (0.28 + 0.48 * overdrive) * (1.0 - v_along);
	VERTEX.x += NORMAL.x * ripple;
	VERTEX.z += NORMAL.z * ripple;
}

void fragment() {
	float along = v_along;
	float tip_fade = smoothstep(0.0, 0.36, along) * pow(along, 1.15);
	float base_soft = 1.0 - smoothstep(0.96, 1.0, along);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_soft = pow(ndv, mix(1.45, 1.85, is_core));
	float diamond_wave = 0.5 + 0.5 * sin(along * 34.0 - sim_t * 46.0);
	float mach = mix(0.76, 1.38, pow(diamond_wave, 2.4) * (0.45 + 0.55 * overdrive));
	float streaks = 0.84 + 0.16 * sin(v_ang * 10.0 + sim_t * 28.0 - along * 16.0);
	float hot_core = pow(ndv, 2.6) * smoothstep(0.24, 0.94, along);
	float col_mix = clamp(hot_core * mix(0.42, 0.96, is_core) + pow(diamond_wave, 4.0) * 0.32 * is_core, 0.0, 1.0);
	vec3 col = mix(outer_col, core_col, col_mix);
	float intensity = tip_fade * base_soft * edge_soft * mach * streaks;
	ALBEDO = col * intensity * gain;
	ALPHA = clamp(intensity * 0.94, 0.0, 0.95);
}
"""

const HH_HEAT_RIPPLE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float sim_t = 0.0;
uniform float overdrive = 0.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r_w = INV_VIEW_MATRIX[0].xyz;
	vec3 u_w = INV_VIEW_MATRIX[1].xyz;
	vec3 b_w = INV_VIEW_MATRIX[2].xyz;
	vec3 pos_w = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(r_w * sx, 0.0),
		vec4(u_w * sy, 0.0),
		vec4(b_w, 0.0),
		vec4(pos_w, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.96) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float shimmer = 0.72 + 0.28 * sin(r * 18.0 - sim_t * 32.0 + sin(ang * 3.0 + sim_t * 7.0) * 0.9);
	float aura = exp(-r * r * 5.2) * shimmer;
	float corona = exp(-r * r * 2.1) * 0.34;
	float e = (aura * 0.95 + corona) * (0.45 + 0.75 * overdrive) * (1.0 - smoothstep(0.68, 0.96, r));
	if (e < 0.01) {
		discard;
	}
	vec3 col = mix(vec3(0.03, 0.36, 1.0), vec3(0.58, 0.94, 1.0), clamp(aura * 0.95, 0.0, 1.0));
	ALBEDO = col * e * 1.15;
	ALPHA = clamp(e * 0.62, 0.0, 0.70);
}
"""

const GRIND_SPARK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

varying vec4 v_col;

void vertex() {
	v_col = COLOR;
}

void fragment() {
	float v = clamp(UV.y, 0.0, 1.0);
	float half_w = mix(0.16, 0.88, pow(v, 0.65));
	float u = abs(UV.x * 2.0 - 1.0) / max(0.06, half_w);
	float across = exp(-u * u * 7.8);
	float tail_env = smoothstep(0.0, 0.58, v) * (1.0 - smoothstep(0.86, 1.0, v));
	float head_dot = exp(-pow((v - 0.86) / 0.085, 2.0)) * exp(-u * u * 4.2) * 1.40;
	float e = (across * tail_env * 0.82 + head_dot) * v_col.a;
	if (e < 0.01) {
		discard;
	}
	bool is_cyan = (v_col.b > v_col.r * 1.15);
	vec3 tail_col = is_cyan ? vec3(0.06, 0.48, 1.0) : vec3(0.95, 0.24, 0.02);
	vec3 head_col = is_cyan ? vec3(0.92, 0.99, 1.0) : vec3(1.0, 0.96, 0.78);
	vec3 hot = mix(tail_col, v_col.rgb, smoothstep(0.08, 0.68, v));
	hot = mix(hot, head_col, clamp(smoothstep(0.66, 0.92, v) * across + head_dot * 0.42, 0.0, 1.0));
	ALBEDO = hot * e * 5.6;
	ALPHA = clamp(e, 0.0, 0.96);
}
"""

const SHRAPNEL_SHADER := """
shader_type spatial;
render_mode cull_disabled;

varying vec4 v_col;
varying vec3 v_loc;

void vertex() {
	v_col = COLOR;
	v_loc = VERTEX;
}

void fragment() {
	// Razor-thin molten cut edge on ONE sheared side of dark carbon-scorched metal shard (zero glowing donut rings!)
	float sheared_edge = smoothstep(0.32, 0.62, v_loc.x) * (1.0 - abs(v_loc.z) * 0.65);
	float rim = clamp(sheared_edge, 0.0, 1.0) * v_col.r;
	vec3 steel = vec3(0.14, 0.15, 0.17) * (0.65 + 0.55 * v_col.g);
	ALBEDO = steel;
	METALLIC = 0.72;
	ROUGHNESS = 0.42;
	vec3 glow_col = mix(vec3(0.95, 0.26, 0.02), vec3(1.0, 0.66, 0.14), clamp(rim * 1.1, 0.0, 1.0));
	if (v_col.b > 0.65) {
		glow_col = mix(vec3(0.06, 0.62, 1.0), vec3(0.65, 0.95, 1.0), rim);
	}
	EMISSION = glow_col * rim * 1.95 * v_col.a;
}
"""

const BREACH_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float sim_t = 0.0;

varying vec4 v_col;
varying float v_heat;
varying float v_vent;

float sm_hash21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float sm_vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(sm_hash21(i), sm_hash21(i + vec2(1.0, 0.0)), u.x),
		mix(sm_hash21(i + vec2(0.0, 1.0)), sm_hash21(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float sm_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 m = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * sm_vnoise(p);
		p = m * p * 2.02 + vec2(1.7, 9.2);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_col = COLOR;
	v_heat = COLOR.r;
	v_vent = COLOR.g;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r_w = INV_VIEW_MATRIX[0].xyz;
	vec3 u_w = INV_VIEW_MATRIX[1].xyz;
	vec3 b_w = INV_VIEW_MATRIX[2].xyz;
	vec3 pos_w = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(r_w * sx, 0.0),
		vec4(u_w * sy, 0.0),
		vec4(b_w, 0.0),
		vec4(pos_w, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.96) {
		discard;
	}
	float seed_ang = v_col.b * 6.28318 + sim_t * 0.16;
	float cs = cos(seed_ang);
	float sn = sin(seed_ang);
	vec2 pr = vec2(p.x * cs - p.y * sn, p.x * sn + p.y * cs);
	vec2 seed_off = vec2(v_col.b * 17.3, fract(v_col.b * 7.13) * 19.7);
	float n_warp = sm_fbm(pr * 2.1 + seed_off - vec2(0.0, sim_t * 0.35));
	float n_billow = sm_fbm(pr * 2.8 + vec2(n_warp * 1.15) + seed_off * 0.6);
	float rw = clamp(r + (n_warp - 0.52) * 0.42 * smoothstep(0.15, 0.78, r), 0.0, 1.0);
	float radial = pow(1.0 - smoothstep(0.06, 0.88, rw), 2.15) * (0.42 + 0.58 * n_billow);
	float core = exp(-rw * rw * 6.2) * (0.55 + 0.45 * n_billow) * v_heat;
	vec3 soot_dark = vec3(0.055, 0.050, 0.052);
	vec3 soot_lit = vec3(0.24, 0.18, 0.14);
	vec3 vent_col = vec3(0.54, 0.70, 0.84);
	vec3 base_col = mix(
		mix(soot_dark, soot_lit, clamp(n_billow * 0.78 + (0.5 - p.y * 0.5) * 0.18, 0.0, 1.0)),
		vent_col,
		clamp(v_vent, 0.0, 1.0)
	);
	vec3 fire_o = vec3(1.65, 0.44, 0.05);
	vec3 fire_w = vec3(2.35, 1.70, 0.62);
	vec3 col = mix(base_col, fire_o, smoothstep(0.18, 0.56, core));
	col = mix(col, fire_w, smoothstep(0.62, 0.98, core));
	float alpha = clamp(radial * v_col.a, 0.0, 0.52);
	if (alpha < 0.016) {
		discard;
	}
	ALBEDO = col;
	ALPHA = alpha;
}
"""

const DECK_BLAST_FLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float sim_t = 0.0;

varying vec4 v_col;

void vertex() {
	v_col = COLOR;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r_w = INV_VIEW_MATRIX[0].xyz;
	vec3 u_w = INV_VIEW_MATRIX[1].xyz;
	vec3 b_w = INV_VIEW_MATRIX[2].xyz;
	vec3 pos_w = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(r_w * sx, 0.0),
		vec4(u_w * sy, 0.0),
		vec4(b_w, 0.0),
		vec4(pos_w, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98 || v_col.a < 0.01) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float rays = 0.55 + 0.45 * pow(0.5 + 0.5 * sin(ang * 9.0 + sim_t * 6.0), 2.5);
	float streak = exp(-abs(p.y) * 9.0) * exp(-abs(p.x) * 2.2) * 0.55;
	float core = exp(-r * r * 11.0);
	float halo = exp(-r * r * 3.4) * rays * 0.55;
	float e = (core * 1.45 + halo + streak) * (1.0 - smoothstep(0.74, 0.98, r)) * v_col.a;
	if (e < 0.008) {
		discard;
	}
	vec3 white_hot = (v_col.b > v_col.r * 1.15) ? vec3(0.92, 0.99, 1.0) : vec3(1.0, 0.96, 0.78);
	vec3 col = mix(v_col.rgb, white_hot, clamp(core * 1.15, 0.0, 1.0));
	ALBEDO = col * e * 4.4;
	ALPHA = clamp(e * 0.92, 0.0, 0.95);
}
"""

const GATE_FLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float sim_t = 0.0;
uniform float flash_amp = 0.0;
uniform vec3 flash_col : source_color = vec3(0.38, 0.92, 1.0);

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r_w = INV_VIEW_MATRIX[0].xyz;
	vec3 u_w = INV_VIEW_MATRIX[1].xyz;
	vec3 b_w = INV_VIEW_MATRIX[2].xyz;
	vec3 pos_w = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(r_w * sx, 0.0),
		vec4(u_w * sy, 0.0),
		vec4(b_w, 0.0),
		vec4(pos_w, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	if (flash_amp <= 0.005) {
		discard;
	}
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float rays = 0.50 + 0.50 * pow(0.5 + 0.5 * sin(ang * 11.0 + sim_t * 5.0), 3.0);
	float anamorphic = exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 1.8) * 0.95;
	float core = exp(-r * r * 12.0);
	float halo = exp(-r * r * 3.0) * rays * 0.52;
	float e = (core * 1.65 + halo + anamorphic) * (1.0 - smoothstep(0.75, 0.98, r)) * flash_amp;
	if (e < 0.008) {
		discard;
	}
	vec3 col = mix(flash_col, vec3(1.0, 0.99, 0.94), clamp(core * 1.15 + anamorphic * 0.45, 0.0, 1.0));
	ALBEDO = col * e * 4.8;
	ALPHA = clamp(e * 0.92, 0.0, 0.96);
}
"""

const GATE_SHOCKWAVE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform float gain = 5.4;
uniform vec3 outer_col : source_color = vec3(1.0, 0.52, 0.08);
uniform vec3 core_col : source_color = vec3(1.0, 0.96, 0.76);
uniform float sim_t = 0.0;

void fragment() {
	float prog = clamp(progress, 0.0, 1.0);
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.99 || prog <= 0.001 || prog >= 0.999) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float ring_r = mix(0.10, 0.92, pow(prog, 0.68));
	float bw = mix(0.15, 0.048, prog);
	float d = abs(r - ring_r) / max(0.014, bw);
	float turb = 0.72 + 0.28 * sin(ang * 17.0 + prog * 18.0 - sim_t * 5.0) * cos(ang * 9.0 - prog * 11.0);
	float wisps = 0.68 + 0.32 * sin(ang * 29.0 - r * 22.0 + sim_t * 8.0);
	float ring_e = exp(-d * d * 2.4) * turb * wisps;
	float lead_edge = exp(-pow((r - (ring_r + bw * 0.55)) / max(0.012, bw * 0.36), 2.0)) * 1.15;
	float inner_glow = exp(-r * r * mix(10.0, 3.4, prog)) * pow(1.0 - prog, 2.2) * 0.24;
	float fade = pow(1.0 - prog, 1.05) * (1.0 - smoothstep(0.86, 0.99, r));
	float e = (ring_e + lead_edge * 0.75 + inner_glow) * fade;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(outer_col, core_col, clamp(lead_edge * 0.62 + ring_e * 0.35 + inner_glow * 0.55, 0.0, 1.0));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e * 0.88, 0.0, 0.92);
}
"""

const SHIELD_OVERLOAD_HEX_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float wave_prog = 0.0;
uniform float overload_amp = 0.0;
uniform float sim_t = 0.0;

varying vec2 v_planar;

void vertex() {
	v_planar = VERTEX.xz;
}

float hash21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

vec3 hex_grid_info(vec2 p) {
	vec2 s = vec2(1.0, 1.7320508);
	vec2 h = s * 0.5;
	vec2 a = mod(p, s) - h;
	vec2 b = mod(p - h, s) - h;
	vec2 gv = (dot(a, a) < dot(b, b)) ? a : b;
	vec2 id = p - gv;
	vec2 ag = abs(gv);
	float d_hex = max(dot(ag, normalize(s)), ag.x);
	return vec3(0.5 - d_hex, id.x, id.y);
}

void fragment() {
	if (overload_amp <= 0.005) {
		discard;
	}
	float r_norm = length(v_planar) / 1600.0;
	if (r_norm >= 0.98) {
		discard;
	}
	float ang = atan(v_planar.y, v_planar.x);
	vec3 hinfo = hex_grid_info(v_planar * 0.030);
	float h_edge = hinfo.x;
	float cell_rnd = hash21(hinfo.yz);
	// Crisp hairline hexagonal shield grid (zero chunky white blobs!)
	float hex_line = 1.0 - smoothstep(0.010, 0.036, h_edge);

	float front_r = mix(0.12, 0.92, pow(clamp(wave_prog, 0.0, 1.0), 0.76));
	// Shatter hex cells jaggedly behind the expanding rupture front!
	float cell_break = front_r - 0.09 + cell_rnd * 0.18;
	float alive_tile = smoothstep(cell_break - 0.02, cell_break + 0.03, r_norm);
	float d_front = abs(r_norm - front_r);
	float wave_band = exp(-pow(d_front / 0.072, 2.0));
	float outer_ripple = exp(-pow(max(0.0, r_norm - front_r) / 0.20, 2.0)) * 0.42;

	// Jagged electric lightning arcs sparking along hex edges right at the rupture wavefront!
	float jagged = sin(ang * 29.0 + r_norm * 55.0 - sim_t * 22.0 + sin(ang * 13.0 - r_norm * 32.0) * 2.2);
	float jagged2 = cos(ang * 41.0 - r_norm * 48.0 + sim_t * 19.0 + cell_rnd * 6.28);
	float spark_fork = pow(clamp(1.0 - abs(jagged), 0.0, 1.0), 10.0) * 0.85
		+ pow(clamp(1.0 - abs(jagged2), 0.0, 1.0), 12.0) * 0.65;
	float cell_flash = smoothstep(0.72, 0.98, fract(cell_rnd * 13.7 + sim_t * 0.9)) * wave_band * 0.55;

	float hex_e = hex_line * (wave_band * 1.45 + outer_ripple * 0.72) * alive_tile;
	float arc_e = spark_fork * (wave_band * 2.2 + outer_ripple * 0.45) * (0.45 + 0.55 * alive_tile);
	float tile_e = (wave_band * 0.20 + cell_flash) * alive_tile;
	float outer_fade = 1.0 - smoothstep(0.74, 0.98, r_norm);
	float total_e = (hex_e + arc_e + tile_e) * outer_fade * overload_amp;
	if (total_e < 0.012) {
		discard;
	}
	// Rich cobalt-blue -> electric cyan AgX-calibrated palette (stays vivid BLUE, only spark peaks hit white!)
	vec3 col_cobalt = vec3(0.02, 0.34, 1.0);
	vec3 col_cyan = vec3(0.14, 0.78, 1.0);
	vec3 col_arc = vec3(0.86, 0.97, 1.0);
	vec3 col = mix(col_cobalt, col_cyan, clamp(hex_e * 0.85 + cell_flash, 0.0, 1.0));
	col = mix(col, col_arc, clamp(arc_e * 0.72, 0.0, 1.0));
	ALBEDO = col * total_e * 1.55;
	ALPHA = clamp(total_e * 0.84, 0.0, 0.90);
}
"""

var _orbital_root: Node3D = null
var _isd1: Node3D = null
var _isd2: Node3D = null
var _hh: Node3D = null
var _gate: Node3D = null
var _skybox_gate: Node3D = null
var _vfx: Node = null
var _player: Node3D = null
var _lens_fx: Node = null
var _oy: float = 900.0

var _cb_hh_impact: Callable = Callable()
var _cb_isd_collision: Callable = Callable()
var _cb_bridge_sever: Callable = Callable()
var _cb_gate_crash: Callable = Callable()
var _cb_gate_shatter: Callable = Callable()
var _cb_shield_break: Callable = Callable()
var _cb_collapse_progress: Callable = Callable()

# Milestone one-shot guards (reset cleanly on start_ram or backward scrub)
var _did_hh_impact: bool = false
var _did_first_grind: bool = false
var _did_bridge_sever: bool = false
var _did_gate_crash: bool = false
var _did_gate_shatter: bool = false
var _did_shield_break: bool = false
var _boom_cd: float = 0.0
var _last_t: float = -1.0

# Cached ISD2 bridge, split hull-stub & engine mesh references (reversible neck-pivot buckling & clean decapitation)
var _isd2_bridge_meshes: Array[Node3D] = []
var _isd2_bridge_base_xfs: Array[Transform3D] = []
var _isd2_bridge_p2hr: Array[Transform3D] = []
var _isd2_bridge_hr2p: Array[Transform3D] = []
var _isd2_hull_mi: MeshInstance3D = null
var _isd2_hull_orig_mesh: Mesh = null
var _isd2_hull_decap_mesh: ArrayMesh = null
var _isd2_hull_stub_mi: MeshInstance3D = null
var _isd2_hull_decap_active: bool = false
var _isd2_engine_nodes: Array[Node3D] = []
var _isd1_engine_nodes: Array[Node3D] = []

# AAA Blender 5.3 sculpted destruction props
var _fx_root: Node3D = null
var _sev_bridge: Node3D = null
var _seam_gash: Node3D = null
var _bow_gash: Node3D = null
var _prow_gash: Node3D = null
var _neck_wound: Node3D = null
var _gate_arcs: Array[Dictionary] = []
var _debris_chunks: Array[Dictionary] = []

# Hammerhead enhanced triple-layer overdrive + heat-ripple + reverse thruster rigs
var _hh_fx_root: Node3D = null
var _hh_plume_pivs: Array[Node3D] = []
var _hh_plume_mats: Array[ShaderMaterial] = []
var _hh_ripple_mats: Array[ShaderMaterial] = []
var _hh_core_mat: StandardMaterial3D = null
var _hh_rev_pivs: Array[Node3D] = []
var _hh_rev_mat: ShaderMaterial = null
var _hh_light: OmniLight3D = null

# Pooled high-density VFX MultiMeshes, lights, shockwaves & planetary shield overload dome
var _spark_mm: MultiMeshInstance3D = null
var _spark_seeds: Array[Dictionary] = []
var _shrapnel_mm: MultiMeshInstance3D = null
var _shrapnel_seeds: Array[Dictionary] = []
var _smoke_mm: MultiMeshInstance3D = null
var _smoke_mat: ShaderMaterial = null
var _smoke_seeds: Array[Dictionary] = []
var _deck_flash_mm: MultiMeshInstance3D = null
var _deck_flash_mat: ShaderMaterial = null
var _deck_flash_seeds: Array[Dictionary] = []

var _shear_light: OmniLight3D = null
var _prow_weld_light: OmniLight3D = null
var _bridge_fire_light: OmniLight3D = null
var _gate_blast_light: OmniLight3D = null
var _gate_flash_mesh: MeshInstance3D = null
var _gate_flash_mat: ShaderMaterial = null
var _gate_shock_mesh: MeshInstance3D = null
var _gate_shock_mat: ShaderMaterial = null
var _gate_shock2_mesh: MeshInstance3D = null
var _gate_shock2_mat: ShaderMaterial = null
var _shield_overload_mesh: MeshInstance3D = null
var _shield_overload_mat: ShaderMaterial = null

# Precomputed anchor transforms & physical spline tracks for zero-seam stage continuity
var _hh_lock_local_xf: Transform3D = Transform3D.IDENTITY
var _isd1_hull_rot_xf: Transform3D = Transform3D.IDENTITY
var _isd2_hull_rot_xf: Transform3D = Transform3D.IDENTITY
var _bridge_detach_xf: Transform3D = Transform3D.IDENTITY
var _bridge_detach_hull_basis: Basis = Basis.IDENTITY
var _bridge_push_dir_w: Vector3 = Vector3.RIGHT
var _track_t: PackedFloat32Array = PackedFloat32Array()
var _track_p1: Array[Vector3] = []
var _track_r1: Array[Vector3] = []
var _track_p2: Array[Vector3] = []
var _track_r2: Array[Vector3] = []
var _piv_start_pos: Vector3 = Vector3.ZERO
var _rel_isd1_xf: Transform3D = Transform3D.IDENTITY
var _rel_isd2_xf: Transform3D = Transform3D.IDENTITY
var _hh_lock_end_xf: Transform3D = Transform3D.IDENTITY
var _last_shear_pos: Vector3 = Vector3.ZERO


static func _make_xf(pos: Vector3, rot_deg: Vector3) -> Transform3D:
	var b := Basis.from_euler(Vector3(
		deg_to_rad(rot_deg.x),
		deg_to_rad(rot_deg.y),
		deg_to_rad(rot_deg.z)
	), EULER_ORDER_YXZ)
	return Transform3D(b, pos)


static func _smoothstep01(u: float) -> float:
	var c := clampf(u, 0.0, 1.0)
	return c * c * (3.0 - 2.0 * c)


static func _eval_crunch_progress(u: float) -> float:
	# Realistic titanic mass inertia curve preserved for compatibility
	var c := clampf(u, 0.0, 1.0)
	var inertia := pow(c, 1.48)
	var crunch_dip := -0.055 * sin(clampf((c - 0.50) / 0.36, 0.0, 1.0) * PI)
	return clampf(inertia + crunch_dip * smoothstep(0.42, 0.56, c), 0.0, 1.0)


static func _eval_bridge_buckle_xf(u: float) -> Transform3D:
	# Rigid-body buckle around real conning-tower neck pivot (0, 33, -198) in ISD-2 HullRoot space.
	# Pushes starboard (+X) and tilts top starboard (-Z rot) strictly under physical ISD-1 prow impact!
	var b := clampf(u, 0.0, 1.0)
	return _make_xf(
		Vector3(b * 6.5, b * 1.4, b * 1.8),
		Vector3(b * 4.5, -b * 5.5, -b * 12.0)
	)


func _solve_isd1_pos_for_bow(isd2_xf: Transform3D, r1_deg: Vector3, bow_in_isd2: Vector3) -> Vector3:
	var isd2_hull_xf := isd2_xf * _isd2_hull_rot_xf
	var target_bow_w := isd2_hull_xf * bow_in_isd2
	var r1_hull_basis := (_make_xf(Vector3.ZERO, r1_deg) * _isd1_hull_rot_xf).basis
	return target_bow_w - (r1_hull_basis * ISD1_BOW_TIP_LOCAL)


static func _eval_track_vec3(times: PackedFloat32Array, vals: Array[Vector3], t: float) -> Vector3:
	var n := times.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1 or t <= times[0]:
		return vals[0]
	if t >= times[n - 1]:
		return vals[n - 1]
	var seg := 0
	for i in range(n - 1):
		if t >= times[i] and t <= times[i + 1]:
			seg = i
			break
	var t0 := times[seg]
	var t1 := times[seg + 1]
	var dt := maxf(0.0001, t1 - t0)
	var u := clampf((t - t0) / dt, 0.0, 1.0)
	var p0 := vals[seg]
	var p1 := vals[seg + 1]
	# C1 Catmull-Rom / finite-difference tangents with overshoot clamp for smooth titanic inertia
	var m0 := (p1 - p0) / dt
	if seg > 0:
		var dt_prev := maxf(0.0001, t0 - times[seg - 1])
		var s_prev := (p0 - vals[seg - 1]) / dt_prev
		m0 = (s_prev + m0) * 0.5
	var m1 := (p1 - p0) / dt
	if seg + 2 < n:
		var dt_next := maxf(0.0001, times[seg + 2] - t1)
		var s_next := (vals[seg + 2] - p1) / dt_next
		m1 = (m1 + s_next) * 0.5
	var u2 := u * u
	var u3 := u2 * u
	var h00 := 2.0 * u3 - 3.0 * u2 + 1.0
	var h10 := u3 - 2.0 * u2 + u
	var h01 := -2.0 * u3 + 3.0 * u2
	var h11 := u3 - u2
	return p0 * h00 + m0 * (dt * h10) + p1 * h01 + m1 * (dt * h11)


static func _xf_to_ancestor(n: Node3D, anc: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = n
	while cur != null and cur != anc:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf


func setup(ctx: Dictionary) -> void:
	_orbital_root = ctx.get("orbital_root", null) as Node3D
	_isd1 = ctx.get("isd1", null) as Node3D
	_isd2 = ctx.get("isd2", null) as Node3D
	_hh = ctx.get("hammerhead", null) as Node3D
	_gate = ctx.get("gate", null) as Node3D
	_skybox_gate = ctx.get("skybox_gate", null) as Node3D
	_vfx = ctx.get("vfx", null) as Node
	_player = ctx.get("player", null) as Node3D
	_lens_fx = ctx.get("lens_fx", null) as Node
	_oy = float(ctx.get("orbit_y_shift", 900.0))

	if ctx.has("on_hh_impact") and ctx["on_hh_impact"] is Callable:
		_cb_hh_impact = ctx["on_hh_impact"]
	if ctx.has("on_isd_collision") and ctx["on_isd_collision"] is Callable:
		_cb_isd_collision = ctx["on_isd_collision"]
	if ctx.has("on_bridge_sever") and ctx["on_bridge_sever"] is Callable:
		_cb_bridge_sever = ctx["on_bridge_sever"]
	if ctx.has("on_gate_crash") and ctx["on_gate_crash"] is Callable:
		_cb_gate_crash = ctx["on_gate_crash"]
	if ctx.has("on_gate_shatter") and ctx["on_gate_shatter"] is Callable:
		_cb_gate_shatter = ctx["on_gate_shatter"]
	if ctx.has("on_shield_break") and ctx["on_shield_break"] is Callable:
		_cb_shield_break = ctx["on_shield_break"]
	if ctx.has("on_collapse_progress") and ctx["on_collapse_progress"] is Callable:
		_cb_collapse_progress = ctx["on_collapse_progress"]

	_precompute_anchors()
	_discover_ship_subnodes()
	_build_fx_rig()
	_upgrade_hammerhead_thrusters()
	_set_all_fx_hidden()


func set_gate(gate_node: Node3D, skybox_gate_node: Node3D = null) -> void:
	_gate = gate_node
	if skybox_gate_node != null:
		_skybox_gate = skybox_gate_node


func _precompute_anchors() -> void:
	_hh_lock_local_xf = _make_xf(HH_LOCK_POS_LOCAL, HH_LOCK_ROT_LOCAL_DEG)
	_isd1_hull_rot_xf = _make_xf(Vector3.ZERO, Vector3(0.0, ISD1_HULL_YAW_DEG, 0.0))
	_isd2_hull_rot_xf = _make_xf(Vector3.ZERO, Vector3(0.0, ISD2_HULL_YAW_DEG, 0.0))

	# Physically solved 7-knot Rogue One scissor-slice trajectory (t = 2.60 .. 8.80s):
	# Guarantees ISD-1's real razor bow tip (+Z=260, Y=-34.4) physically drives:
	#   t=4.60: visibly closing from port (-142, 18, -142) - ZERO contact, bridge intact!
	#   t=5.15 (T_FIRST_GRIND): first bite into ISD-2 port superstructure (-86, 25, -172)
	#   t=5.95 (T_NECK_IMPACT): direct physical slam into bridge neck port wall (-20, 36.5, -193)
	#   t=6.30 (T_BRIDGE_SEVER): razor prow carves clean through bridge neck (+14, 38.0, -197)
	#   t=7.45: massive starboard follow-through carve (+76, 26.0, -196), shoving _sev_bridge away!
	#   t=8.80 (T_PEEL_AND_DIVE): deeply locked composite wreck (+92, -6.0, -190) ready for plunge!
	_track_t = PackedFloat32Array([
		T_HH_IMPACT, 4.60, T_FIRST_GRIND, T_NECK_IMPACT, T_BRIDGE_SEVER, 7.45, T_PEEL_AND_DIVE
	])
	_track_p2 = [
		Vector3(232.0, 1618.0 + _oy, -455.0),
		Vector3(229.0, 1615.0 + _oy, -432.0),
		Vector3(227.0, 1613.0 + _oy, -422.0),
		Vector3(225.0, 1611.0 + _oy, -412.0),
		Vector3(224.0, 1610.0 + _oy, -408.0),
		Vector3(212.0, 1592.0 + _oy, -424.0),
		Vector3(198.0, 1568.0 + _oy, -446.0),
	]
	_track_r2 = [
		Vector3(0.0, 0.0, 0.0),
		Vector3(0.0, 0.0, 0.0),
		Vector3(0.0, 0.0, 0.0),
		Vector3(1.0, -1.0, 2.0),
		Vector3(3.0, -2.5, 5.5),
		Vector3(9.5, -10.0, 15.5),
		Vector3(16.0, -18.0, 26.0),
	]
	_track_r1 = [
		Vector3(0.0, 0.0, 0.0),
		Vector3(-1.5, 50.0, -5.0),
		Vector3(-2.8, 63.0, -7.5),
		Vector3(-4.0, 69.0, -10.5),
		Vector3(-4.2, 71.5, -12.0),
		Vector3(-1.5, 76.0, -16.0),
		Vector3(11.0, 79.0, -21.0),
	]
	var bow_targets: Array[Vector3] = [
		Vector3.ZERO,
		Vector3(-138.0, 18.0, -146.0),
		Vector3(-64.0, 27.5, -178.0),
		Vector3(-20.0, 36.5, -193.0),
		Vector3(14.0, 38.0, -197.0),
		Vector3(76.0, 26.0, -196.0),
		Vector3(92.0, -6.0, -190.0),
	]
	_track_p1 = [Vector3(-240.0, 1650.0 + _oy, -520.0)]
	for ki in range(1, _track_t.size()):
		var isd2_k_xf := _make_xf(_track_p2[ki], _track_r2[ki])
		_track_p1.append(_solve_isd1_pos_for_bow(isd2_k_xf, _track_r1[ki], bow_targets[ki]))

	# Exact flush bridge-sever world transform at t = T_BRIDGE_SEVER (6.30s) matching buckled intact bridge!
	var isd2_sever_xf := _make_xf(_track_p2[4], _track_r2[4])
	var isd2_sever_hull_xf := isd2_sever_xf * _isd2_hull_rot_xf
	_bridge_detach_hull_basis = isd2_sever_hull_xf.basis
	var piv_xf := Transform3D(Basis.IDENTITY, ISD2_BRIDGE_PIVOT_LOCAL)
	var sev_off_xf := Transform3D(Basis.IDENTITY, ISD2_SEV_BRIDGE_OFFSET)
	_bridge_detach_xf = isd2_sever_hull_xf * piv_xf * _eval_bridge_buckle_xf(1.0) * sev_off_xf
	# Knock vector driven physically by ISD-1's slicing prow (+X starboard, clear dorsal lift & fwd sweep)
	_bridge_push_dir_w = (_bridge_detach_hull_basis * Vector3(0.82, 0.44, 0.36)).normalized()

	# Locked composite wreck transforms at t = T_PEEL_AND_DIVE (8.80s)
	var last_i := _track_t.size() - 1
	var isd1_lock_xf := _make_xf(_track_p1[last_i], _track_r1[last_i])
	var isd2_lock_xf := _make_xf(_track_p2[last_i], _track_r2[last_i])
	_hh_lock_end_xf = isd1_lock_xf * _isd1_hull_rot_xf * _hh_lock_local_xf

	_piv_start_pos = Vector3(138.0, 1595.0 + _oy, -535.0)
	var piv_start_xf := Transform3D(Basis.IDENTITY, _piv_start_pos)
	_rel_isd1_xf = piv_start_xf.affine_inverse() * isd1_lock_xf
	_rel_isd2_xf = piv_start_xf.affine_inverse() * isd2_lock_xf
	_last_shear_pos = _bridge_detach_xf.origin


func _split_isd2_hull_bridge_stub(hull_mi: MeshInstance3D, hull_root: Node3D) -> void:
	# Cleanly partitions ISD-2's main hull mesh at the narrow conning-tower neck (y > 33.5, z < -155
	# in HullRoot space) into a decapitated hull + companion upper bridge-underside stub.
	# Eliminates the leftover floating T-wing/rear-fin shard baked inside isd.glb's hull mesh!
	if hull_mi == null or hull_mi.mesh == null or hull_root == null:
		return
	var orig_mesh: Mesh = hull_mi.mesh
	var xf_to_hr := _xf_to_ancestor(hull_mi, hull_root)
	var decap_mesh := ArrayMesh.new()
	var stub_mesh := ArrayMesh.new()
	var stub_tri_cnt := 0

	for s in range(orig_mesh.get_surface_count()):
		var arrs: Array = orig_mesh.surface_get_arrays(s)
		if arrs.size() <= Mesh.ARRAY_VERTEX or not (arrs[Mesh.ARRAY_VERTEX] is PackedVector3Array):
			continue
		var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
		var mat: Material = hull_mi.get_active_material(s)
		if mat == null:
			mat = orig_mesh.surface_get_material(s)
		var has_idx: bool = (arrs.size() > Mesh.ARRAY_INDEX and arrs[Mesh.ARRAY_INDEX] is PackedInt32Array and (arrs[Mesh.ARRAY_INDEX] as PackedInt32Array).size() >= 3)
		if has_idx:
			var idxs: PackedInt32Array = arrs[Mesh.ARRAY_INDEX] as PackedInt32Array
			var decap_idx := PackedInt32Array()
			var stub_idx := PackedInt32Array()
			var tri_i := 0
			var ic := idxs.size()
			while tri_i + 2 < ic:
				var i0 := idxs[tri_i]
				var i1 := idxs[tri_i + 1]
				var i2 := idxs[tri_i + 2]
				var p0 := xf_to_hr * verts[i0]
				var p1 := xf_to_hr * verts[i1]
				var p2 := xf_to_hr * verts[i2]
				var avg_z := (p0.z + p1.z + p2.z) * 0.3333333
				var avg_y := (p0.y + p1.y + p2.y) * 0.3333333
				var max_y := maxf(p0.y, maxf(p1.y, p2.y))
				var is_stub := (avg_z < -155.0) and (avg_y > 33.2 or max_y > 35.5)
				if is_stub:
					stub_idx.append(i0); stub_idx.append(i1); stub_idx.append(i2)
					stub_tri_cnt += 1
				else:
					decap_idx.append(i0); decap_idx.append(i1); decap_idx.append(i2)
				tri_i += 3
			if decap_idx.size() >= 3:
				var d_arrs := arrs.duplicate()
				d_arrs[Mesh.ARRAY_INDEX] = decap_idx
				decap_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, d_arrs)
				if mat != null:
					decap_mesh.surface_set_material(decap_mesh.get_surface_count() - 1, mat)
			if stub_idx.size() >= 3:
				var s_arrs := arrs.duplicate()
				s_arrs[Mesh.ARRAY_INDEX] = stub_idx
				stub_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, s_arrs)
				if mat != null:
					stub_mesh.surface_set_material(stub_mesh.get_surface_count() - 1, mat)
		else:
			decap_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrs)
			if mat != null:
				decap_mesh.surface_set_material(decap_mesh.get_surface_count() - 1, mat)

	if stub_tri_cnt <= 0 or decap_mesh.get_surface_count() == 0:
		return

	_isd2_hull_mi = hull_mi
	_isd2_hull_orig_mesh = orig_mesh
	_isd2_hull_decap_mesh = decap_mesh
	_isd2_hull_decap_active = false

	_isd2_hull_stub_mi = MeshInstance3D.new()
	_isd2_hull_stub_mi.name = "ISD2HullBridgeStub"
	_isd2_hull_stub_mi.mesh = stub_mesh
	_isd2_hull_stub_mi.transform = hull_mi.transform
	_isd2_hull_stub_mi.cast_shadow = hull_mi.cast_shadow
	_isd2_hull_stub_mi.visible = false
	var h_parent := hull_mi.get_parent()
	if h_parent != null:
		h_parent.add_child(_isd2_hull_stub_mi)
		var p2hr := _xf_to_ancestor(h_parent as Node3D, hull_root) if (h_parent is Node3D) else Transform3D.IDENTITY
		_isd2_bridge_meshes.append(_isd2_hull_stub_mi)
		_isd2_bridge_base_xfs.append(_isd2_hull_stub_mi.transform)
		_isd2_bridge_p2hr.append(p2hr)
		_isd2_bridge_hr2p.append(p2hr.affine_inverse())


func _discover_ship_subnodes() -> void:
	_isd2_bridge_meshes.clear()
	_isd2_bridge_base_xfs.clear()
	_isd2_bridge_p2hr.clear()
	_isd2_bridge_hr2p.clear()
	_isd2_hull_mi = null
	_isd2_hull_orig_mesh = null
	_isd2_hull_decap_mesh = null
	if _isd2_hull_stub_mi != null and is_instance_valid(_isd2_hull_stub_mi):
		_isd2_hull_stub_mi.queue_free()
	_isd2_hull_stub_mi = null
	_isd2_hull_decap_active = false
	_isd2_engine_nodes.clear()
	_isd1_engine_nodes.clear()
	if _isd2 != null and is_instance_valid(_isd2):
		var isd2_hr := _isd2.get_node_or_null("HullRoot") as Node3D
		if isd2_hr == null:
			isd2_hr = _isd2
		var found_hull_mi: MeshInstance3D = null
		var stk: Array[Node] = [_isd2]
		while not stk.is_empty():
			var cur: Node = stk.pop_back()
			var nlow: String = String(cur.name).to_lower()
			if cur is Node3D:
				if ("sub_bridge" in nlow) or ("sub_shieldgen" in nlow):
					var bn := cur as Node3D
					var par := bn.get_parent() as Node3D
					var p2hr := _xf_to_ancestor(par, isd2_hr) if par != null else Transform3D.IDENTITY
					_isd2_bridge_meshes.append(bn)
					_isd2_bridge_base_xfs.append(bn.transform)
					_isd2_bridge_p2hr.append(p2hr)
					_isd2_bridge_hr2p.append(p2hr.affine_inverse())
				elif nlow == "hull" and cur is MeshInstance3D and found_hull_mi == null:
					found_hull_mi = cur as MeshInstance3D
				elif ("enginebank" in nlow) or ("engineglow" in nlow) or ("capitalengine" in nlow):
					_isd2_engine_nodes.append(cur as Node3D)
			for ch in cur.get_children():
				stk.append(ch)
		if found_hull_mi != null:
			_split_isd2_hull_bridge_stub(found_hull_mi, isd2_hr)
	if _isd1 != null and is_instance_valid(_isd1):
		var stk1: Array[Node] = [_isd1]
		while not stk1.is_empty():
			var cur1: Node = stk1.pop_back()
			var nlow1: String = String(cur1.name).to_lower()
			if cur1 is Node3D and (("enginebank" in nlow1) or ("engineglow" in nlow1) or ("capitalengine" in nlow1)):
				_isd1_engine_nodes.append(cur1 as Node3D)
			for ch1 in cur1.get_children():
				stk1.append(ch1)


func _instantiate_aaa_glb(glb_path: String, scale_val: float, node_name: String, scale_vec: Vector3 = Vector3.ZERO, hull_tint: Color = Color.WHITE) -> Node3D:
	var holder := Node3D.new()
	holder.name = node_name
	if not ResourceLoader.exists(glb_path):
		return holder
	var res: Resource = ResourceLoader.load(glb_path)
	if not (res is PackedScene):
		return holder
	var inst := (res as PackedScene).instantiate() as Node3D
	if inst == null:
		return holder
	inst.scale = scale_vec if scale_vec.length_squared() > 0.001 else (Vector3.ONE * scale_val)
	_prepare_aaa_materials(inst, hull_tint)
	holder.add_child(inst)
	return holder


func _prepare_aaa_materials(root_node: Node, hull_tint: Color = Color.WHITE) -> void:
	var stk: Array[Node] = [root_node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if sm.normal_enabled:
							sm.normal_scale = maxf(sm.normal_scale, 1.12)
						var mlow: String = sm.resource_name.to_lower()
						if "molten" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 5.8)
						elif "gatecyan" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 6.4)
						elif "bridgeviewport" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 3.4)
						elif "deckinterior" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 3.6)
						elif ("hull" in mlow) and not ("scorch" in mlow) and hull_tint != Color.WHITE:
							sm.albedo_color = sm.albedo_color * hull_tint
						mi.set_surface_override_material(s, sm)
		for ch in cur.get_children():
			stk.append(ch)


func _build_fx_rig() -> void:
	if _fx_root != null and is_instance_valid(_fx_root):
		_fx_root.queue_free()
	_fx_root = Node3D.new()
	_fx_root.name = "ScarifHammerheadRamFX"
	var parent_n: Node3D = _orbital_root if (_orbital_root != null and is_instance_valid(_orbital_root)) else self
	parent_n.add_child(_fx_root)

	# 1. Bespoke Blender 5.3 sculpted AAA destruction props (matched scale & Imperial grey to isd.glb!)
	_sev_bridge = _instantiate_aaa_glb(
		GLB_SEVERED_BRIDGE, 1.0, "SeveredISDBridgeAAA",
		Vector3(0.95, 0.86, 1.12), Color(0.75, 0.77, 0.81)
	)
	_fx_root.add_child(_sev_bridge)

	_seam_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 0.50, "ISDSeamMoltenGashAAA", Vector3.ZERO, Color(0.76, 0.78, 0.82))
	_fx_root.add_child(_seam_gash)

	_bow_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 0.28, "ISDBowMoltenGashAAA", Vector3.ZERO, Color(0.76, 0.78, 0.82))
	_fx_root.add_child(_bow_gash)

	_prow_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 0.52, "HHProwWeldGashAAA", Vector3.ZERO, Color(0.76, 0.78, 0.82))
	_fx_root.add_child(_prow_gash)

	_neck_wound = _instantiate_aaa_glb(
		GLB_HULL_GASH, 0.38, "ISD2BridgeNeckWoundAAA",
		Vector3(0.36, 0.32, 0.42), Color(0.76, 0.78, 0.82)
	)
	_fx_root.add_child(_neck_wound)

	# 2. 5 Monumental Buckled Shattered Shield Gate Armored Orbital Ring Arcs (varied scale & twist!)
	_gate_arcs.clear()
	var arc_angles := [0.18, 1.44, 2.72, 3.96, 5.22]
	var arc_scales := [1.14, 1.24, 1.08, 1.20, 1.12]
	var arc_speeds := [56.0, 72.0, 48.0, 66.0, 58.0]
	var arc_yvels := [26.0, -18.0, 14.0, -24.0, 20.0]
	var arc_spins := [
		Vector3(16.0, 8.0, 22.0),
		Vector3(-18.0, -10.0, 16.0),
		Vector3(12.0, 12.0, -24.0),
		Vector3(-14.0, 6.0, -18.0),
		Vector3(20.0, -9.0, 14.0),
	]
	for ai in range(5):
		var ang: float = float(arc_angles[ai])
		var arc := _instantiate_aaa_glb(GLB_GATE_ARC, float(arc_scales[ai]), "ShatteredGateArc_%d" % ai)
		_fx_root.add_child(arc)
		_gate_arcs.append({
			"node": arc,
			"ang": ang,
			"rad_speed": float(arc_speeds[ai]),
			"y_vel": float(arc_yvels[ai]),
			"spin": arc_spins[ai],
		})

	# 3. 14 High-Detail Beveled ISD Hull Slabs & Ruptured Turbolaser Wrecks
	# ISD bridge-shear chunks spawn strictly on/after prow-to-neck impact (6.03..6.52s) at realistic scale!
	_debris_chunks.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = 20161216
	for di in range(14):
		var is_gate_chunk: bool = (di >= 8)
		var glb_p: String = GLB_HULL_SLAB if (di % 2 == 0) else GLB_GIRDER_WRECK
		var scl: float = rng.randf_range(0.18, 0.30) if not is_gate_chunk else rng.randf_range(0.95, 1.38)
		var dn := _instantiate_aaa_glb(glb_p, scl, "ISDDebrisChunkAAA_%d" % di, Vector3.ZERO, Color(0.76, 0.78, 0.82))
		_fx_root.add_child(dn)
		var ang_d: float = float(di) * (TAU / 8.0) + 0.34
		var vel_d: Vector3
		if is_gate_chunk:
			vel_d = Vector3(
				cos(ang_d) * rng.randf_range(42.0, 74.0),
				rng.randf_range(-16.0, 40.0),
				sin(ang_d) * rng.randf_range(42.0, 74.0)
			)
		else:
			# Physically knocked starboard (+X_isd2) & fanned by ISD-1's advancing wedge prow!
			var local_v := Vector3(
				rng.randf_range(44.0, 92.0),
				rng.randf_range(10.0, 48.0),
				rng.randf_range(-28.0, 44.0)
			)
			vel_d = _bridge_detach_hull_basis * local_v
		_debris_chunks.append({
			"node": dn,
			"is_gate": is_gate_chunk,
			"ang": ang_d,
			"vel": vel_d,
			"spin_deg": Vector3(
				rng.randf_range(-62.0, 62.0),
				rng.randf_range(-72.0, 72.0),
				rng.randf_range(-58.0, 58.0)
			),
			"spawn_t": T_GATE_SHATTER if is_gate_chunk else (T_NECK_IMPACT + 0.08 + float(di) * 0.07),
		})

	# 4. Pooled High-Density VFX: 520 Molten Sparks, 64 Tumbling Shrapnel, 64 Wispy Plumes, 16 Deck Flashes
	_build_spark_pool(rng)
	_build_shrapnel_pool(rng)
	_build_smoke_pool(rng)
	_build_deck_flash_pool(rng)

	# 5. Dynamic High-Intensity Local Lights (Zero Shadow Cost, Dramatic Warm/Cool Lighting on Both ISDs!)
	_shear_light = OmniLight3D.new()
	_shear_light.name = "ISDShearMoltenLight"
	_shear_light.light_color = Color(1.0, 0.60, 0.18)
	_shear_light.light_energy = 0.0
	_shear_light.omni_range = 520.0
	_shear_light.light_volumetric_fog_energy = 0.0
	_shear_light.shadow_enabled = false
	_fx_root.add_child(_shear_light)

	_prow_weld_light = OmniLight3D.new()
	_prow_weld_light.name = "HHProwWeldLight"
	_prow_weld_light.light_color = Color(1.0, 0.68, 0.24)
	_prow_weld_light.light_energy = 0.0
	_prow_weld_light.omni_range = 260.0
	_prow_weld_light.light_volumetric_fog_energy = 0.0
	_prow_weld_light.shadow_enabled = false
	_fx_root.add_child(_prow_weld_light)

	_bridge_fire_light = OmniLight3D.new()
	_bridge_fire_light.name = "SeveredBridgeFireLight"
	_bridge_fire_light.light_color = Color(1.0, 0.56, 0.14)
	_bridge_fire_light.light_energy = 0.0
	_bridge_fire_light.omni_range = 240.0
	_bridge_fire_light.light_volumetric_fog_energy = 0.0
	_bridge_fire_light.shadow_enabled = false
	_fx_root.add_child(_bridge_fire_light)

	_gate_blast_light = OmniLight3D.new()
	_gate_blast_light.name = "GateShatterReactorLight"
	_gate_blast_light.light_color = Color(0.45, 0.94, 1.0)
	_gate_blast_light.light_energy = 0.0
	_gate_blast_light.omni_range = 860.0
	_gate_blast_light.light_volumetric_fog_energy = 0.0
	_gate_blast_light.shadow_enabled = false
	_fx_root.add_child(_gate_blast_light)

	# 6. Multi-Stage Shield Gate Detonation: Reactor Flash + Dual Expanding Shockwaves + Hex Shield Overload Dome
	_build_gate_obliteration_vfx()


func _build_gate_obliteration_vfx() -> void:
	var gate_pos := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 8.0, GATE_LOCAL_CENTER.z)

	# A. Blue-White Cascading Reactor Flash Billboard
	var fl_sh := Shader.new()
	fl_sh.code = GATE_FLASH_SHADER
	_gate_flash_mat = ShaderMaterial.new()
	_gate_flash_mat.shader = fl_sh
	_gate_flash_mat.set_shader_parameter("sim_t", 0.0)
	_gate_flash_mat.set_shader_parameter("flash_amp", 0.0)
	_gate_flash_mat.set_shader_parameter("flash_col", Color(0.38, 0.92, 1.0))

	var fl_qm := QuadMesh.new()
	fl_qm.size = Vector2(540.0, 540.0)
	_gate_flash_mesh = MeshInstance3D.new()
	_gate_flash_mesh.name = "GateReactorFlashCore"
	_gate_flash_mesh.mesh = fl_qm
	_gate_flash_mesh.position = gate_pos + Vector3(0.0, 14.0, 0.0)
	_gate_flash_mesh.material_override = _gate_flash_mat
	_gate_flash_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_fx_root.add_child(_gate_flash_mesh)

	# B. Colossal Expanding Golden-Orange Shockwave Ring (1,680m! AgX-calibrated vivid fiery gold-orange!)
	var sw_sh := Shader.new()
	sw_sh.code = GATE_SHOCKWAVE_SHADER
	_gate_shock_mat = ShaderMaterial.new()
	_gate_shock_mat.shader = sw_sh
	_gate_shock_mat.set_shader_parameter("progress", 0.0)
	_gate_shock_mat.set_shader_parameter("gain", 2.35)
	_gate_shock_mat.set_shader_parameter("outer_col", Color(1.0, 0.34, 0.02))
	_gate_shock_mat.set_shader_parameter("core_col", Color(1.0, 0.82, 0.28))

	var qm1 := QuadMesh.new()
	qm1.size = Vector2(1680.0, 1680.0)
	_gate_shock_mesh = MeshInstance3D.new()
	_gate_shock_mesh.name = "GateGoldenShockwaveRing"
	_gate_shock_mesh.mesh = qm1
	_gate_shock_mesh.rotation_degrees = Vector3(-86.0, 0.0, 6.0)
	_gate_shock_mesh.position = gate_pos
	_gate_shock_mesh.material_override = _gate_shock_mat
	_gate_shock_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_fx_root.add_child(_gate_shock_mesh)

	# C. Secondary Electric Cyan-White Deflector Plasma Shock Ring (1,480m, slightly tilted!)
	_gate_shock2_mat = ShaderMaterial.new()
	_gate_shock2_mat.shader = sw_sh
	_gate_shock2_mat.set_shader_parameter("progress", 0.0)
	_gate_shock2_mat.set_shader_parameter("gain", 1.95)
	_gate_shock2_mat.set_shader_parameter("outer_col", Color(0.04, 0.56, 1.0))
	_gate_shock2_mat.set_shader_parameter("core_col", Color(0.58, 0.95, 1.0))

	var qm2 := QuadMesh.new()
	qm2.size = Vector2(1480.0, 1480.0)
	_gate_shock2_mesh = MeshInstance3D.new()
	_gate_shock2_mesh.name = "GateCyanShockwaveRing"
	_gate_shock2_mesh.mesh = qm2
	_gate_shock2_mesh.rotation_degrees = Vector3(-96.0, 0.0, -8.0)
	_gate_shock2_mesh.position = gate_pos + Vector3(0.0, -10.0, 0.0)
	_gate_shock2_mesh.material_override = _gate_shock2_mat
	_gate_shock2_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_fx_root.add_child(_gate_shock2_mesh)

	# D. Curved 3D Blue Hexagonal Planetary Shield Overload Crackle Wave Dome (48 radial segs x 16 rings!)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n_rad := 48
	var n_rings := 16
	var r_max := 1580.0
	var curve_drop := 220.0
	for ri in range(n_rings):
		var u0: float = float(ri) / float(n_rings)
		var u1: float = float(ri + 1) / float(n_rings)
		var r0: float = lerpf(85.0, r_max, u0)
		var r1: float = lerpf(85.0, r_max, u1)
		var y0: float = -u0 * u0 * curve_drop
		var y1: float = -u1 * u1 * curve_drop
		for ai in range(n_rad):
			var a0: float = float(ai) * TAU / float(n_rad)
			var a1: float = float(ai + 1) * TAU / float(n_rad)
			var p00 := Vector3(cos(a0) * r0, y0, sin(a0) * r0)
			var p10 := Vector3(cos(a1) * r0, y0, sin(a1) * r0)
			var p11 := Vector3(cos(a1) * r1, y1, sin(a1) * r1)
			var p01 := Vector3(cos(a0) * r1, y1, sin(a0) * r1)
			st.set_normal(Vector3.UP); st.add_vertex(p00)
			st.set_normal(Vector3.UP); st.add_vertex(p10)
			st.set_normal(Vector3.UP); st.add_vertex(p11)
			st.set_normal(Vector3.UP); st.add_vertex(p00)
			st.set_normal(Vector3.UP); st.add_vertex(p11)
			st.set_normal(Vector3.UP); st.add_vertex(p01)
	var dome_mesh := st.commit()

	var sh_ov := Shader.new()
	sh_ov.code = SHIELD_OVERLOAD_HEX_SHADER
	_shield_overload_mat = ShaderMaterial.new()
	_shield_overload_mat.shader = sh_ov
	_shield_overload_mat.set_shader_parameter("wave_prog", 0.0)
	_shield_overload_mat.set_shader_parameter("overload_amp", 0.0)
	_shield_overload_mat.set_shader_parameter("sim_t", 0.0)

	_shield_overload_mesh = MeshInstance3D.new()
	_shield_overload_mesh.name = "PlanetaryShieldOverloadHexWave"
	_shield_overload_mesh.mesh = dome_mesh
	_shield_overload_mesh.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy - 18.0, GATE_LOCAL_CENTER.z)
	_shield_overload_mesh.material_override = _shield_overload_mat
	_shield_overload_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_fx_root.add_child(_shield_overload_mesh)


func _build_spark_pool(rng: RandomNumberGenerator) -> void:
	# Crossed glowing elongated spark-streak ribbon mesh (visible from all 3D angles!)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for plane_i in range(2):
		var rx: float = 1.0 if plane_i == 0 else 0.0
		var rz: float = 0.0 if plane_i == 0 else 1.0
		var n := Vector3(rz, 0.0, rx)
		var v0 := Vector3(-rx * 0.5, 0.0, -rz * 0.5)
		var v1 := Vector3(rx * 0.5, 0.0, rz * 0.5)
		var v2 := Vector3(rx * 0.5, 1.0, rz * 0.5)
		var v3 := Vector3(-rx * 0.5, 1.0, -rz * 0.5)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(v1)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_normal(n); st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(v3)
	var spark_mesh := st.commit()

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = spark_mesh
	mm.instance_count = SPARK_COUNT

	var sh := Shader.new()
	sh.code = GRIND_SPARK_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = sh

	_spark_mm = MultiMeshInstance3D.new()
	_spark_mm.name = "ISDGrindingSparksMM"
	_spark_mm.multimesh = mm
	_spark_mm.material_override = smat
	_spark_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spark_mm.custom_aabb = AABB(Vector3(-1400.0, 500.0 + _oy, -1800.0), Vector3(2800.0, 2000.0, 2600.0))
	_fx_root.add_child(_spark_mm)

	_spark_seeds.clear()
	for i in range(SPARK_COUNT):
		# Stream 0 (0..139): HH prow bite shower
		# Stream 1 (140..399): Focused molten steel grinder shower streaming off live ISD-1/ISD-2 shear seam!
		# Stream 2 (400..459): Severed bridge neck embers + sparse cyan electrical arcs
		# Stream 3 (460..519): Shield gate cyan/gold shatter spark burst
		var stream_id: int = 0 if i < 140 else (1 if i < 400 else (2 if i < 460 else 3))
		var dir := Vector3.UP
		var c_hot := Color(1.0, 0.94, 0.68) if (i % 4 == 0) else (Color(1.0, 0.64, 0.12) if (i % 4 <= 2) else Color(1.0, 0.36, 0.04))
		var spd: float = 80.0
		var len_s: float = 7.0
		var wid_s: float = 0.36
		var off_s := Vector3.ZERO
		if stream_id == 0:
			# Fan backward & outward from Hammerhead prow bite along ISD-1 port hull!
			dir = Vector3(rng.randf_range(-1.0, -0.22), rng.randf_range(-0.55, 0.85), rng.randf_range(-0.85, 0.85)).normalized()
			spd = rng.randf_range(42.0, 108.0)
			len_s = rng.randf_range(4.2, 10.5)
			wid_s = rng.randf_range(0.24, 0.50)
			off_s = Vector3(rng.randf_range(-10.0, 10.0), rng.randf_range(-8.0, 10.0), rng.randf_range(-14.0, 14.0))
		elif stream_id == 1:
			# Fine directional metallic grinder spray streaming in ISD-2 local (+X prow push, +Y/+-Z deflection)!
			var is_backspray := (i % 5 == 0)
			var dx := rng.randf_range(-0.55, -0.05) if is_backspray else rng.randf_range(0.26, 1.0)
			var dy := rng.randf_range(0.16, 0.92)
			var dz := rng.randf_range(-0.68, 0.68)
			dir = Vector3(dx, dy, dz).normalized()
			spd = rng.randf_range(66.0, 165.0)
			len_s = rng.randf_range(5.5, 15.5)
			wid_s = rng.randf_range(0.36, 0.72)
			off_s = Vector3(rng.randf_range(-10.0, 6.0), rng.randf_range(-5.0, 7.0), rng.randf_range(-12.0, 12.0))
		elif stream_id == 2:
			# Tight molten drips & sparse cyan electrical sparks off tumbling severed bridge neck!
			if i % 4 == 0:
				c_hot = Color(0.24, 0.86, 1.0)
			dir = Vector3(rng.randf_range(-0.75, 0.85), rng.randf_range(-0.85, 0.45), rng.randf_range(-0.75, 0.75)).normalized()
			spd = rng.randf_range(28.0, 76.0)
			len_s = rng.randf_range(2.8, 7.6)
			wid_s = rng.randf_range(0.18, 0.38)
			off_s = Vector3(rng.randf_range(-12.0, 12.0), rng.randf_range(-10.0, 4.0), rng.randf_range(-12.0, 12.0))
		else:
			# Radial shield gate shatter burst (electric cyan + gold-white plasma)
			var ga: float = rng.randf() * TAU
			dir = Vector3(cos(ga), rng.randf_range(-0.32, 0.72), sin(ga)).normalized()
			if i % 2 == 0:
				c_hot = Color(0.22, 0.88, 1.0)
			spd = rng.randf_range(120.0, 245.0)
			len_s = rng.randf_range(7.0, 18.0)
			wid_s = rng.randf_range(0.36, 0.82)
			off_s = Vector3(rng.randf_range(-34.0, 34.0), rng.randf_range(-10.0, 14.0), rng.randf_range(-42.0, 42.0))
		_spark_seeds.append({
			"stream": stream_id,
			"dir": dir,
			"speed": spd,
			"rate": rng.randf_range(1.15, 2.35) if stream_id == 1 else rng.randf_range(0.90, 1.85),
			"phase": rng.randf(),
			"length": len_s,
			"width": wid_s,
			"off": off_s,
			"seam_u": rng.randf(),
			"col": c_hot,
		})


func _build_shrapnel_pool(rng: RandomNumberGenerator) -> void:
	# Asymmetric jagged torn durasteel armor-plate splinter mesh
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var pts: Array[Vector2] = [
		Vector2(-0.85, -0.22), Vector2(-0.10, -0.44), Vector2(0.78, -0.18),
		Vector2(0.54, 0.34), Vector2(-0.18, 0.42), Vector2(-0.72, 0.16),
	]
	var h_t := 0.09
	for i in range(pts.size()):
		var j := (i + 1) % pts.size()
		var p0 := pts[i]
		var p1 := pts[j]
		# Top & bottom faces
		st.set_normal(Vector3.UP)
		st.add_vertex(Vector3(0.0, h_t, 0.0))
		st.add_vertex(Vector3(p0.x, h_t, p0.y))
		st.add_vertex(Vector3(p1.x, h_t, p1.y))
		st.set_normal(Vector3.DOWN)
		st.add_vertex(Vector3(0.0, -h_t, 0.0))
		st.add_vertex(Vector3(p1.x, -h_t, p1.y))
		st.add_vertex(Vector3(p0.x, -h_t, p0.y))
		# Side cut faces
		var edge_n := Vector3(p1.y - p0.y, 0.0, -(p1.x - p0.x)).normalized()
		st.set_normal(edge_n)
		st.add_vertex(Vector3(p0.x, -h_t, p0.y))
		st.add_vertex(Vector3(p1.x, -h_t, p1.y))
		st.add_vertex(Vector3(p1.x, h_t, p1.y))
		st.add_vertex(Vector3(p0.x, -h_t, p0.y))
		st.add_vertex(Vector3(p1.x, h_t, p1.y))
		st.add_vertex(Vector3(p0.x, h_t, p0.y))
	var shrap_mesh := st.commit()

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = shrap_mesh
	mm.instance_count = SHRAPNEL_COUNT

	var sh := Shader.new()
	sh.code = SHRAPNEL_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh

	_shrapnel_mm = MultiMeshInstance3D.new()
	_shrapnel_mm.name = "ISDMoltenShrapnelMM"
	_shrapnel_mm.multimesh = mm
	_shrapnel_mm.material_override = mat
	_shrapnel_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_shrapnel_mm.custom_aabb = AABB(Vector3(-1500.0, 400.0 + _oy, -1900.0), Vector3(3000.0, 2200.0, 2800.0))
	_fx_root.add_child(_shrapnel_mm)

	_shrapnel_seeds.clear()
	for i in range(SHRAPNEL_COUNT):
		# 0..15: HH prow bite shrapnel, 16..43: ISD scissor slice + bridge sever, 44..63: Shield Gate storm
		var grp: int = 0 if i < 16 else (1 if i < 44 else 2)
		var ang_s: float = rng.randf() * TAU
		var dir_s: Vector3
		if grp == 0:
			dir_s = Vector3(rng.randf_range(-1.0, -0.2), rng.randf_range(-0.6, 0.9), rng.randf_range(-0.9, 0.9)).normalized()
		elif grp == 1:
			dir_s = Vector3(rng.randf_range(-0.7, 1.0), rng.randf_range(0.15, 1.0), rng.randf_range(-0.8, 0.95)).normalized()
		else:
			dir_s = Vector3(cos(ang_s), rng.randf_range(-0.35, 0.65), sin(ang_s)).normalized()
		_shrapnel_seeds.append({
			"grp": grp,
			"dir": dir_s,
			"spd": rng.randf_range(66.0, 152.0) if grp == 2 else rng.randf_range(38.0, 98.0),
			"sz": Vector3(rng.randf_range(2.2, 5.2), rng.randf_range(1.2, 2.8), rng.randf_range(1.6, 4.4)),
			"spin": Vector3(rng.randf_range(-4.8, 4.8), rng.randf_range(-5.5, 5.5), rng.randf_range(-5.0, 5.0)),
			"phase": rng.randf(),
			"rate": rng.randf_range(0.32, 0.62),
			"glow": rng.randf_range(0.60, 1.0),
			"tone": rng.randf(),
			"ang": ang_s,
		})


func _build_smoke_pool(rng: RandomNumberGenerator) -> void:
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = qm
	mm.instance_count = SMOKE_PLUME_COUNT

	var sh := Shader.new()
	sh.code = BREACH_SMOKE_SHADER
	_smoke_mat = ShaderMaterial.new()
	_smoke_mat.shader = sh
	_smoke_mat.set_shader_parameter("sim_t", 0.0)

	_smoke_mm = MultiMeshInstance3D.new()
	_smoke_mm.name = "ISDBreachFireSmokeMM"
	_smoke_mm.multimesh = mm
	_smoke_mm.material_override = _smoke_mat
	_smoke_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_smoke_mm.custom_aabb = AABB(Vector3(-1500.0, 350.0 + _oy, -1900.0), Vector3(3000.0, 2200.0, 2800.0))
	_fx_root.add_child(_smoke_mm)

	_smoke_seeds.clear()
	for i in range(SMOKE_PLUME_COUNT):
		# 0..21: scissor breach fire/soot, 22..35: decapitated neck + atmo vent,
		# 36..49: tumbling severed bridge fire/vent trail, 50..57: prow bite, 58..63: gate shatter soot
		var src_id: int = 0 if i < 22 else (1 if i < 36 else (2 if i < 50 else (3 if i < 58 else 4)))
		var is_vent := (src_id == 1 and i % 2 == 0) or (src_id == 2 and i % 3 == 0)
		var drift := Vector3(rng.randf_range(-28.0, 34.0), rng.randf_range(52.0, 128.0), rng.randf_range(-28.0, 28.0))
		if src_id == 3:
			drift = Vector3(rng.randf_range(-68.0, -24.0), rng.randf_range(16.0, 48.0), rng.randf_range(-24.0, 24.0))
		elif src_id == 4:
			var ga: float = rng.randf() * TAU
			drift = Vector3(cos(ga) * rng.randf_range(80.0, 180.0), rng.randf_range(20.0, 85.0), sin(ga) * rng.randf_range(80.0, 180.0))
		_smoke_seeds.append({
			"src": src_id,
			"vent": 1.0 if is_vent else 0.0,
			"phase": rng.randf(),
			"rate": rng.randf_range(0.32, 0.62),
			"drift": drift,
			"base_sz": rng.randf_range(26.0, 48.0) if src_id <= 1 else (rng.randf_range(18.0, 34.0) if src_id <= 3 else rng.randf_range(42.0, 74.0)),
			"seed_b": rng.randf(),
			"off": Vector3(rng.randf_range(-24.0, 24.0), rng.randf_range(-8.0, 12.0), rng.randf_range(-28.0, 28.0)),
		})


func _build_deck_flash_pool(rng: RandomNumberGenerator) -> void:
	# Deterministic rippling internal deck-blast star-burst flashes along ISD-2's trench & gate!
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = qm
	mm.instance_count = DECK_FLASH_COUNT

	var sh := Shader.new()
	sh.code = DECK_BLAST_FLASH_SHADER
	_deck_flash_mat = ShaderMaterial.new()
	_deck_flash_mat.shader = sh
	_deck_flash_mat.set_shader_parameter("sim_t", 0.0)

	_deck_flash_mm = MultiMeshInstance3D.new()
	_deck_flash_mm.name = "ISDRipplingDeckBlastsMM"
	_deck_flash_mm.multimesh = mm
	_deck_flash_mm.material_override = _deck_flash_mat
	_deck_flash_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_deck_flash_mm.custom_aabb = AABB(Vector3(-1400.0, 400.0 + _oy, -1800.0), Vector3(2800.0, 2200.0, 2600.0))
	_fx_root.add_child(_deck_flash_mm)

	_deck_flash_seeds.clear()
	for i in range(DECK_FLASH_COUNT):
		# 0..3: prow weld flares, 4..9: ISD-2 scissor-cut trench internal deck blasts, 10..15: gate perimeter blasts
		var kind: int = 0 if i < 4 else (1 if i < 10 else 2)
		var local_off := Vector3(rng.randf_range(-28.0, 22.0), rng.randf_range(18.0, 36.0), rng.randf_range(-212.0, -142.0))
		if kind == 0:
			local_off = Vector3(rng.randf_range(-10.0, 10.0), rng.randf_range(-10.0, 12.0), rng.randf_range(-14.0, 14.0))
		elif kind == 2:
			var ga := float(i - 10) * (TAU / 6.0) + 0.25
			local_off = Vector3(cos(ga) * 205.0, rng.randf_range(-10.0, 22.0), sin(ga) * 205.0)
		_deck_flash_seeds.append({
			"kind": kind,
			"off": local_off,
			"phase": rng.randf(),
			"rate": rng.randf_range(0.95, 1.85),
			"sz": rng.randf_range(22.0, 42.0) if kind == 1 else (rng.randf_range(18.0, 32.0) if kind == 0 else rng.randf_range(65.0, 115.0)),
			"cyan": (kind == 2 and i % 2 == 0),
		})


func _upgrade_hammerhead_thrusters() -> void:
	if _hh == null or not is_instance_valid(_hh):
		return
	for ch in _hh.get_children():
		var nl: String = String(ch.name).to_lower()
		if ("hammerheadengine" in nl) or ("hhoverdrive" in nl):
			if ch is Node3D:
				(ch as Node3D).visible = false

	_hh_fx_root = Node3D.new()
	_hh_fx_root.name = "HHOverdriveThrusterRig"
	_hh.add_child(_hh_fx_root)
	_hh_plume_pivs.clear()
	_hh_plume_mats.clear()
	_hh_ripple_mats.clear()
	_hh_rev_pivs.clear()

	# Audited 3 Sphyrna-class stern nozzles (+X prow, -X stern, extent=195.0)
	var nozzles: Array[Vector3] = [
		Vector3(-95.5, 6.5, -19.5),
		Vector3(-95.5, 6.5, 19.5),
		Vector3(-95.5, -22.0, 0.0),
	]
	_hh_core_mat = StandardMaterial3D.new()
	_hh_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_hh_core_mat.albedo_color = Color(0.76, 0.96, 1.0)
	_hh_core_mat.emission_enabled = true
	_hh_core_mat.emission = Color(0.28, 0.84, 1.0)
	_hh_core_mat.emission_energy_multiplier = 3.2

	var p_sh := Shader.new()
	p_sh.code = HH_PLUME_SHADER

	# Outer electric cobalt-cyan overdrive plasma sheath (calibrated to stay vivid cobalt in AgX!)
	var outer_mat := ShaderMaterial.new()
	outer_mat.shader = p_sh
	outer_mat.set_shader_parameter("core_col", Color(0.24, 0.82, 1.0))
	outer_mat.set_shader_parameter("outer_col", Color(0.02, 0.28, 1.0))
	outer_mat.set_shader_parameter("gain", 1.35)
	outer_mat.set_shader_parameter("is_core", 0.0)
	_hh_plume_mats.append(outer_mat)

	# Mid cyan plasma cone
	var mid_mat := ShaderMaterial.new()
	mid_mat.shader = p_sh
	mid_mat.set_shader_parameter("core_col", Color(0.78, 0.96, 1.0))
	mid_mat.set_shader_parameter("outer_col", Color(0.08, 0.58, 1.0))
	mid_mat.set_shader_parameter("gain", 1.85)
	mid_mat.set_shader_parameter("is_core", 0.55)
	_hh_plume_mats.append(mid_mat)

	# Inner white-hot Mach shock-diamond plasma spine
	var inner_mat := ShaderMaterial.new()
	inner_mat.shader = p_sh
	inner_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 1.0))
	inner_mat.set_shader_parameter("outer_col", Color(0.42, 0.90, 1.0))
	inner_mat.set_shader_parameter("gain", 2.65)
	inner_mat.set_shader_parameter("is_core", 1.0)
	_hh_plume_mats.append(inner_mat)

	# Animated heat-ripple shimmer corona around each nozzle bell
	var rip_sh := Shader.new()
	rip_sh.code = HH_HEAT_RIPPLE_SHADER
	var rip_mat := ShaderMaterial.new()
	rip_mat.shader = rip_sh
	rip_mat.set_shader_parameter("sim_t", 0.0)
	rip_mat.set_shader_parameter("overdrive", 0.0)
	_hh_ripple_mats.append(rip_mat)

	var core_sm := SphereMesh.new()
	core_sm.radius = 7.8
	core_sm.height = 15.6
	core_sm.radial_segments = 24
	core_sm.rings = 12

	var outer_cm := CylinderMesh.new()
	outer_cm.top_radius = 2.4
	outer_cm.bottom_radius = 13.8
	outer_cm.height = 56.0
	outer_cm.radial_segments = 24
	outer_cm.cap_top = false
	outer_cm.cap_bottom = false

	var mid_cm := CylinderMesh.new()
	mid_cm.top_radius = 1.2
	mid_cm.bottom_radius = 9.4
	mid_cm.height = 48.0
	mid_cm.radial_segments = 24
	mid_cm.cap_top = false
	mid_cm.cap_bottom = false

	var inner_cm := CylinderMesh.new()
	inner_cm.top_radius = 0.5
	inner_cm.bottom_radius = 5.4
	inner_cm.height = 38.0
	inner_cm.radial_segments = 24
	inner_cm.cap_top = false
	inner_cm.cap_bottom = false

	var rip_qm := QuadMesh.new()
	rip_qm.size = Vector2(38.0, 38.0)

	for np in nozzles:
		var core := MeshInstance3D.new()
		core.mesh = core_sm
		core.scale = Vector3(0.48, 1.0, 1.0)
		core.position = np
		core.material_override = _hh_core_mat
		core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_hh_fx_root.add_child(core)

		var rip := MeshInstance3D.new()
		rip.mesh = rip_qm
		rip.position = np + Vector3(-14.0, 0.0, 0.0)
		rip.material_override = rip_mat
		rip.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_hh_fx_root.add_child(rip)

		var piv := Node3D.new()
		piv.position = np
		_hh_fx_root.add_child(piv)

		var pm_out := MeshInstance3D.new()
		pm_out.mesh = outer_cm
		pm_out.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		pm_out.position = Vector3(-28.0, 0.0, 0.0)
		pm_out.material_override = outer_mat
		pm_out.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(pm_out)

		var pm_mid := MeshInstance3D.new()
		pm_mid.mesh = mid_cm
		pm_mid.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		pm_mid.position = Vector3(-24.0, 0.0, 0.0)
		pm_mid.material_override = mid_mat
		pm_mid.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(pm_mid)

		var pm_in := MeshInstance3D.new()
		pm_in.mesh = inner_cm
		pm_in.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		pm_in.position = Vector3(-19.0, 0.0, 0.0)
		pm_in.material_override = inner_mat
		pm_in.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(pm_in)
		_hh_plume_pivs.append(piv)

	# Forward reverse-braking thruster jets on prow shoulders (ignite at t=8.8..9.8s!)
	_hh_rev_mat = ShaderMaterial.new()
	_hh_rev_mat.shader = p_sh
	_hh_rev_mat.set_shader_parameter("core_col", Color(0.92, 0.99, 1.0))
	_hh_rev_mat.set_shader_parameter("outer_col", Color(0.18, 0.72, 1.0))
	_hh_rev_mat.set_shader_parameter("gain", 0.0)
	_hh_rev_mat.set_shader_parameter("is_core", 0.65)
	var rev_cm := CylinderMesh.new()
	rev_cm.top_radius = 0.8
	rev_cm.bottom_radius = 4.8
	rev_cm.height = 26.0
	rev_cm.radial_segments = 24
	rev_cm.cap_top = false
	rev_cm.cap_bottom = false
	for rp in [Vector3(74.0, 26.0, -14.0), Vector3(74.0, 26.0, 14.0), Vector3(74.0, -26.0, 0.0)]:
		var rpiv := Node3D.new()
		rpiv.position = rp
		rpiv.visible = false
		_hh_fx_root.add_child(rpiv)
		var rm := MeshInstance3D.new()
		rm.mesh = rev_cm
		rm.rotation_degrees = Vector3(0.0, 0.0, -90.0)
		rm.position = Vector3(13.0, 0.0, 0.0)
		rm.material_override = _hh_rev_mat
		rm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rpiv.add_child(rm)
		_hh_rev_pivs.append(rpiv)

	_hh_light = OmniLight3D.new()
	_hh_light.light_color = Color(0.18, 0.76, 1.0)
	_hh_light.light_energy = 24.0
	_hh_light.omni_range = 420.0
	_hh_light.light_volumetric_fog_energy = 0.0
	_hh_light.shadow_enabled = false
	_hh_light.position = Vector3(-126.0, -4.0, 0.0)
	_hh_fx_root.add_child(_hh_light)


func _set_hh_thrust(mult: float, sim_t: float, rev_gain: float = 0.0) -> void:
	var m := clampf(mult, 0.4, 4.6)
	var od := clampf((m - 1.8) / 2.4, 0.0, 1.0)
	if _hh_core_mat != null:
		_hh_core_mat.emission_energy_multiplier = lerpf(2.2, 5.2, od)
	var base_gains := [0.78, 1.12, 1.65]
	for i in range(_hh_plume_mats.size()):
		var pm: ShaderMaterial = _hh_plume_mats[i]
		if pm != null:
			var bg: float = float(base_gains[i]) if i < base_gains.size() else 1.2
			pm.set_shader_parameter("gain", bg * lerpf(0.65, 1.65, clampf(m / 4.2, 0.0, 1.0)))
			pm.set_shader_parameter("overdrive", od)
			pm.set_shader_parameter("sim_t", sim_t)
	for rm in _hh_ripple_mats:
		if rm != null:
			rm.set_shader_parameter("sim_t", sim_t)
			rm.set_shader_parameter("overdrive", od)
	var p_len := lerpf(0.88, 2.45, clampf((m - 0.8) / 3.4, 0.0, 1.0))
	var p_rad := 1.0 + (p_len - 1.0) * 0.22
	for piv in _hh_plume_pivs:
		if is_instance_valid(piv):
			piv.scale = Vector3(p_len, p_rad, p_rad)
	if _hh_light != null and is_instance_valid(_hh_light):
		_hh_light.light_energy = 16.0 * m
	if _hh_rev_mat != null:
		_hh_rev_mat.set_shader_parameter("gain", rev_gain * 2.6)
		_hh_rev_mat.set_shader_parameter("sim_t", sim_t)
	for rpiv in _hh_rev_pivs:
		if is_instance_valid(rpiv):
			rpiv.visible = (rev_gain > 0.02)
			rpiv.scale = Vector3(0.6 + rev_gain * 0.95, 1.0, 1.0)


func _set_all_fx_hidden() -> void:
	for n in [
		_sev_bridge, _seam_gash, _bow_gash, _prow_gash, _neck_wound,
		_gate_flash_mesh, _gate_shock_mesh, _gate_shock2_mesh, _shield_overload_mesh
	]:
		if n != null and is_instance_valid(n):
			n.visible = false
	for ga in _gate_arcs:
		var gn: Node3D = ga["node"] as Node3D
		if gn != null and is_instance_valid(gn):
			gn.visible = false
	for dc in _debris_chunks:
		var dn: Node3D = dc["node"] as Node3D
		if dn != null and is_instance_valid(dn):
			dn.visible = false
	for mm in [_spark_mm, _shrapnel_mm, _smoke_mm, _deck_flash_mm]:
		if mm != null and is_instance_valid(mm):
			mm.visible = false
	for lt in [_shear_light, _prow_weld_light, _bridge_fire_light, _gate_blast_light]:
		if lt != null and is_instance_valid(lt):
			lt.light_energy = 0.0


func start_ram() -> void:
	_did_hh_impact = false
	_did_first_grind = false
	_did_bridge_sever = false
	_did_gate_crash = false
	_did_gate_shatter = false
	_did_shield_break = false
	_boom_cd = 0.0
	_last_t = -1.0

	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.set("scripted_cinema", true)
		_isd1.set("alive", true)
		_isd1.visible = true
		_isd1.set("shields_up", false)
		for en in _isd1_engine_nodes:
			if is_instance_valid(en):
				en.visible = false
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.set("scripted_cinema", true)
		_isd2.set("alive", true)
		_isd2.visible = true
	if _gate != null and is_instance_valid(_gate):
		_gate.set("scripted_cinema", true)


func _eval_ship_xforms(t: float) -> Dictionary:
	var p1_0 := Vector3(-240.0, 1650.0 + _oy, -520.0)
	var r1_0 := Vector3.ZERO
	var p2_0 := Vector3(245.0, 1625.0 + _oy, -520.0)
	var p2_pre := Vector3(232.0, 1618.0 + _oy, -455.0)

	if t < T_HH_IMPACT:
		var u := clampf(t / T_HH_IMPACT, 0.0, 1.0)
		var e := u * u * (2.25 - 1.25 * u)
		var isd1_xf := _make_xf(p1_0, r1_0)
		var isd2_xf := _make_xf(p2_0.lerp(p2_pre, u), Vector3.ZERO)
		var hh_lock_xf := isd1_xf * _isd1_hull_rot_xf * _hh_lock_local_xf
		var hh_start_xf := _make_xf(Vector3(-620.0, 1645.0 + _oy, -520.0), Vector3.ZERO)
		var p_hh := hh_start_xf.origin.lerp(hh_lock_xf.origin, e)
		var q_hh := hh_start_xf.basis.get_rotation_quaternion().slerp(
			hh_lock_xf.basis.get_rotation_quaternion(), _smoothstep01(u)
		)
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": Transform3D(Basis(q_hh), p_hh)}

	if t < T_PEEL_AND_DIVE:
		var p1 := _eval_track_vec3(_track_t, _track_p1, t)
		var r1 := _eval_track_vec3(_track_t, _track_r1, t)
		var p2 := _eval_track_vec3(_track_t, _track_p2, t)
		var r2 := _eval_track_vec3(_track_t, _track_r2, t)
		var isd1_xf := _make_xf(p1, r1)
		var isd2_xf := _make_xf(p2, r2)
		# High-frequency full-burn engine & hull-grind tremor on the straining Hammerhead!
		var vib_amp := 0.34 if t < T_BRIDGE_SEVER else 0.22
		var vib_pos := Vector3(
			sin(t * 58.0) * vib_amp * 0.5,
			sin(t * 73.0 + 1.1) * vib_amp,
			cos(t * 64.0 + 0.7) * vib_amp * 0.65
		)
		var vib_rot := Vector3(sin(t * 49.0) * 0.30, 0.0, cos(t * 53.0) * 0.44)
		var hh_xf := isd1_xf * _isd1_hull_rot_xf * _hh_lock_local_xf * _make_xf(vib_pos, vib_rot)
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": hh_xf}

	if t < T_GATE_SHATTER:
		var u := clampf((t - T_PEEL_AND_DIVE) / (T_GATE_SHATTER - T_PEEL_AND_DIVE), 0.0, 1.0)
		var dive_e := pow(u, 1.35)
		var piv_pos := _piv_start_pos.lerp(Vector3(-8.0, 1392.0 + _oy, -520.0), dive_e)
		var piv_rot := Vector3(lerpf(0.0, 44.0, dive_e), lerpf(0.0, -14.0, dive_e), lerpf(0.0, -16.0, dive_e))
		var piv_xf := _make_xf(piv_pos, piv_rot)
		var isd1_xf := piv_xf * _rel_isd1_xf
		var isd2_xf := piv_xf * _rel_isd2_xf

		# Hammerhead: crisp reverse backup along -X stern (u=0..0.24), then heroic port-up peel-off!
		var rev_dir := -(_hh_lock_end_xf.basis * Vector3.RIGHT).normalized()
		var p_rev_end := _hh_lock_end_xf.origin + rev_dir * 72.0 + Vector3(0.0, 24.0, 0.0)
		var q_start := _hh_lock_end_xf.basis.get_rotation_quaternion()
		var q_mid := q_start.slerp(_make_xf(Vector3.ZERO, Vector3(-6.0, 108.0, -18.0)).basis.get_rotation_quaternion(), 0.35)
		var p_hh: Vector3
		var q_hh: Quaternion
		if u < 0.24:
			var ru := _smoothstep01(u / 0.24)
			p_hh = _hh_lock_end_xf.origin.lerp(p_rev_end, ru)
			q_hh = q_start.slerp(q_mid, ru)
		else:
			var pu := _smoothstep01((u - 0.24) / 0.76)
			p_hh = p_rev_end.lerp(Vector3(-395.0, 1810.0 + _oy, -270.0), pu)
			var q_peel := _make_xf(Vector3.ZERO, Vector3(14.0, 152.0, 26.0)).basis.get_rotation_quaternion()
			q_hh = q_mid.slerp(q_peel, pu)
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": Transform3D(Basis(q_hh), p_hh)}

	# Stage 3D (12.6..16.5s): Smooth atmospheric plunge deep into Scarif cloud deck!
	var u_sink := clampf((t - T_GATE_SHATTER) / (T_SEQUENCE_END - T_GATE_SHATTER), 0.0, 1.0)
	var piv_pos_d := Vector3(-8.0, 1392.0 + _oy, -520.0).lerp(Vector3(-85.0, 480.0 + _oy, -460.0), u_sink)
	var piv_rot_d := Vector3(lerpf(44.0, 62.0, u_sink), lerpf(-14.0, -24.0, u_sink), lerpf(-16.0, -28.0, u_sink))
	var piv_xf_d := _make_xf(piv_pos_d, piv_rot_d)
	var p_hh_d := Vector3(-395.0 - u_sink * 140.0, 1810.0 + _oy + u_sink * 55.0, -270.0 + u_sink * 90.0)
	return {
		"isd1": piv_xf_d * _rel_isd1_xf,
		"isd2": piv_xf_d * _rel_isd2_xf,
		"hh": _make_xf(p_hh_d, Vector3(14.0, 152.0, 26.0)),
	}


func apply_pose(t_raw: float, spawn_fx: bool = true, dt: float = 0.016) -> void:
	var t := clampf(t_raw, 0.0, T_SEQUENCE_END)
	# Deterministic backward scrubbing support for previews
	if t < _last_t - 0.05:
		_did_hh_impact = (t >= T_HH_IMPACT)
		_did_first_grind = (t >= T_FIRST_GRIND)
		_did_bridge_sever = (t >= T_BRIDGE_SEVER)
		_did_gate_crash = (t >= T_GATE_IMPACT)
		_did_gate_shatter = (t >= T_GATE_SHATTER)
		_did_shield_break = (t >= T_SHIELD_BROKEN)
	_last_t = t

	var xfs := _eval_ship_xforms(t)
	var isd1_xf: Transform3D = xfs["isd1"]
	var isd2_xf: Transform3D = xfs["isd2"]
	var hh_xf: Transform3D = xfs["hh"]

	var isd1_hull_xf := isd1_xf * _isd1_hull_rot_xf
	var isd2_hull_xf := isd2_xf * _isd2_hull_rot_xf
	var bite_world := isd1_hull_xf * HH_BITE_LOCAL
	var bow_world := isd1_hull_xf * ISD1_BOW_TIP_LOCAL
	var bow_in_isd2 := isd2_hull_xf.affine_inverse() * bow_world
	# Active contact point stays strictly inside ISD-2's real superstructure/neck envelope (never floating in open air!)
	var entry_in_isd2 := Vector3(-44.0, 23.0, -188.0)
	var live_cut_in_isd2 := Vector3(
		clampf(bow_in_isd2.x, -44.0, 44.0),
		clampf(bow_in_isd2.y, 20.0, 36.0),
		clampf(bow_in_isd2.z, -204.0, -180.0)
	)
	var entry_world := isd2_hull_xf * entry_in_isd2
	var contact_world := isd2_hull_xf * live_cut_in_isd2
	var neck_xf := isd2_hull_xf * _make_xf(ISD2_NECK_WOUND_LOCAL, Vector3(0.0, 90.0, 0.0))
	_last_shear_pos = contact_world

	# 1. Apply exact transforms to ISD1, ISD2, Hammerhead
	var submerged := (t >= T_SEQUENCE_END - 0.05)
	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.transform = isd1_xf
		_isd1.visible = not submerged
		if t >= T_GATE_SHATTER:
			_isd1.set("alive", false)
			if _isd1.has_method("set_colliders_enabled"):
				_isd1.call("set_colliders_enabled", isd1_xf.origin.y > (1180.0 + _oy))
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.transform = isd2_xf
		_isd2.visible = not submerged
		if t >= T_GATE_SHATTER:
			_isd2.set("alive", false)
			if _isd2.has_method("set_colliders_enabled"):
				_isd2.call("set_colliders_enabled", isd2_xf.origin.y > (1180.0 + _oy))
	if _hh != null and is_instance_valid(_hh):
		_hh.transform = hh_xf
		_hh.visible = true

	# 2. Hammerhead 440% Full-Burn Overdrive Thrust + Reverse Braking Jets
	var hh_thrust: float = 1.6
	var rev_gain: float = 0.0
	if t < T_HH_IMPACT:
		hh_thrust = lerpf(1.6, 4.1, clampf(t / T_HH_IMPACT * 1.3, 0.0, 1.0))
	elif t < T_PEEL_AND_DIVE:
		hh_thrust = 4.35 + 0.25 * sin(t * 22.0)
	elif t < T_GATE_SHATTER:
		var u_peel := clampf((t - T_PEEL_AND_DIVE) / (T_GATE_SHATTER - T_PEEL_AND_DIVE), 0.0, 1.0)
		if u_peel < 0.28:
			hh_thrust = lerpf(2.2, 0.7, u_peel / 0.28)
			rev_gain = sin(clampf(u_peel / 0.28, 0.0, 1.0) * PI)
		else:
			hh_thrust = lerpf(1.6, 2.8, (u_peel - 0.28) / 0.72)
	else:
		hh_thrust = 1.6
	_set_hh_thrust(hh_thrust, t, rev_gain)

	# 3. Prow-Bite Molten Multi-Deck Hull Breach on ISD-1 Port Flank (active t >= 2.60s)
	var show_prow_weld := (t >= T_HH_IMPACT and not submerged)
	if _prow_gash != null and is_instance_valid(_prow_gash):
		_prow_gash.visible = show_prow_weld
		if show_prow_weld:
			var pw_grow := _smoothstep01((t - T_HH_IMPACT) / 0.45)
			_prow_gash.transform = (isd1_hull_xf * _make_xf(HH_BITE_LOCAL, Vector3(0.0, 16.0, 90.0))).scaled_local(
				Vector3(0.75 + 0.25 * pw_grow, 0.80 + 0.20 * pw_grow, 0.75 + 0.25 * pw_grow)
			)
	if _prow_weld_light != null and is_instance_valid(_prow_weld_light):
		var weld_e := 34.0 * (0.86 + 0.14 * sin(t * 28.0)) if (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 1.2) else (10.0 if show_prow_weld else 0.0)
		_prow_weld_light.light_energy = weld_e
		_prow_weld_light.position = bite_world + Vector3(-22.0, 12.0, 6.0)

	# 4. Molten Hull Breaches strictly embedded inside ISD-2's real superstructure BEHIND ISD-1's advancing prow!
	var show_seam := (t >= T_FIRST_GRIND and not submerged)
	if _seam_gash != null and is_instance_valid(_seam_gash):
		var show_hull_scar := show_seam and (bow_in_isd2.x > -46.0)
		_seam_gash.visible = show_hull_scar
		if show_hull_scar:
			# Embed flush inside ISD-2's real terraced citadel wall (x in [-42..+42], y=21) strictly behind bow X!
			var cut_x_end := clampf(bow_in_isd2.x, -38.0, 40.0)
			var cut_len := maxf(10.0, cut_x_end - (-42.0))
			var cut_span := clampf(cut_len / 86.0, 0.14, 0.96)
			var mid_local := Vector3((-42.0 + cut_x_end) * 0.5, 21.5, -193.0)
			var live_seam_xf := isd2_hull_xf * _make_xf(mid_local, Vector3(0.0, 88.0, 4.0))
			_seam_gash.transform = live_seam_xf.scaled_local(Vector3(0.54, 0.44, cut_span))
	if _bow_gash != null and is_instance_valid(_bow_gash):
		_bow_gash.visible = show_seam
		if show_seam:
			var bg_grow := _smoothstep01((t - T_FIRST_GRIND) / 0.70)
			_bow_gash.transform = (isd1_hull_xf * _make_xf(ISD1_BOW_GASH_LOCAL, Vector3(0.0, 0.0, -8.0))).scaled_local(
				Vector3.ONE * (0.45 + 0.55 * bg_grow)
			)
	if _shear_light != null and is_instance_valid(_shear_light):
		if show_seam:
			var pulse := 0.84 + 0.16 * sin(t * 32.0)
			var decay := 1.0 - clampf((t - T_GATE_SHATTER) / 3.5, 0.0, 0.72)
			var ramp_in := _smoothstep01((t - T_FIRST_GRIND) / 0.35)
			_shear_light.light_energy = 54.0 * pulse * decay * ramp_in
			_shear_light.position = contact_world + Vector3(0.0, 26.0, 14.0)
		else:
			_shear_light.light_energy = 0.0

	# 5. PHYSICAL CONTACT BRIDGE-TOWER BUCKLE (5.95..6.30s ONLY!) -> CLEAN DECAPITATION (t >= 6.30s, ZERO duplicate!)
	var severed := (t >= T_BRIDGE_SEVER)
	var buckle_u := _smoothstep01((t - T_NECK_IMPACT) / (T_BRIDGE_SEVER - T_NECK_IMPACT)) if (not severed and t > T_NECK_IMPACT) else 0.0
	var need_decap_split := severed or (buckle_u > 0.001)
	if _isd2_hull_mi != null and is_instance_valid(_isd2_hull_mi) and _isd2_hull_decap_mesh != null:
		if need_decap_split and not _isd2_hull_decap_active:
			_isd2_hull_mi.mesh = _isd2_hull_decap_mesh
			_isd2_hull_decap_active = true
		elif (not need_decap_split) and _isd2_hull_decap_active and _isd2_hull_orig_mesh != null:
			_isd2_hull_mi.mesh = _isd2_hull_orig_mesh
			_isd2_hull_decap_active = false

	var piv_xf := Transform3D(Basis.IDENTITY, ISD2_BRIDGE_PIVOT_LOCAL)
	var piv_inv := piv_xf.affine_inverse()
	var buckle_xf := _eval_bridge_buckle_xf(buckle_u)
	for bi in range(_isd2_bridge_meshes.size()):
		var bm: Node3D = _isd2_bridge_meshes[bi]
		if is_instance_valid(bm):
			if bm == _isd2_hull_stub_mi:
				bm.visible = (need_decap_split and not severed)
			else:
				bm.visible = not severed
			if bi < _isd2_bridge_base_xfs.size():
				if buckle_u > 0.001 and bi < _isd2_bridge_p2hr.size():
					bm.transform = _isd2_bridge_hr2p[bi] * piv_xf * buckle_xf * piv_inv * _isd2_bridge_p2hr[bi] * _isd2_bridge_base_xfs[bi]
				else:
					bm.transform = _isd2_bridge_base_xfs[bi]

	for en2 in _isd2_engine_nodes:
		if is_instance_valid(en2):
			en2.visible = (t < T_BRIDGE_SEVER + 0.65)
	if _neck_wound != null and is_instance_valid(_neck_wound):
		_neck_wound.visible = (severed and not submerged)
		if severed:
			_neck_wound.transform = neck_xf

	var sev_bridge_pos := _bridge_detach_xf.origin
	if _sev_bridge != null and is_instance_valid(_sev_bridge):
		_sev_bridge.visible = severed
		if severed:
			var b_age := maxf(0.0, t - T_BRIDGE_SEVER)
			# C1-smooth physical knock-off driven by ISD-1's advancing wedge prow (zero jump at t=6.30s!)
			var tau_push := 0.42
			var s_push := 28.0 * b_age + (84.0 - 28.0) * (b_age - tau_push * (1.0 - exp(-b_age / tau_push)))
			sev_bridge_pos = _bridge_detach_xf.origin + _bridge_push_dir_w * s_push + Vector3(0.0, -1.4 * b_age * b_age, 0.0)
			var b_rot := 0.45 * b_age + 0.55 * (b_age - 0.35 * (1.0 - exp(-b_age / 0.35)))
			var base_q := _bridge_detach_xf.basis.get_rotation_quaternion()
			var tumble_q := _make_xf(Vector3.ZERO, Vector3(20.0 * b_rot, -14.0 * b_rot, -48.0 * b_rot)).basis.get_rotation_quaternion()
			_sev_bridge.transform = Transform3D(Basis(tumble_q * base_q), sev_bridge_pos)
	if _bridge_fire_light != null and is_instance_valid(_bridge_fire_light):
		if severed and t < T_GATE_SHATTER + 1.5:
			_bridge_fire_light.light_energy = 28.0 * (0.85 + 0.15 * sin(t * 26.0))
			_bridge_fire_light.position = sev_bridge_pos + Vector3(0.0, -10.0, 12.0)
		else:
			_bridge_fire_light.light_energy = 0.0

	# 6. Catastrophic Shield Gate Obliteration into 5 Buckled Armored Arcs + Multi-Stage Shockwave + Hex Overload
	var gate_shat := (t >= T_GATE_SHATTER)
	if _gate != null and is_instance_valid(_gate):
		_gate.visible = not gate_shat
		if gate_shat:
			_gate.set("alive", false)
			if _gate.has_method("set_colliders_enabled"):
				_gate.call("set_colliders_enabled", false)
	if _skybox_gate != null and is_instance_valid(_skybox_gate):
		_skybox_gate.visible = not gate_shat

	for ga in _gate_arcs:
		var gn: Node3D = ga["node"] as Node3D
		if gn == null or not is_instance_valid(gn):
			continue
		gn.visible = gate_shat
		if gate_shat:
			var g_age := maxf(0.0, t - T_GATE_SHATTER)
			var ang: float = float(ga["ang"])
			var rad: float = 215.0 + float(ga["rad_speed"]) * g_age
			var gpos := Vector3(
				sin(ang) * rad,
				GATE_LOCAL_CENTER.y + _oy + float(ga["y_vel"]) * g_age - 8.5 * g_age * g_age,
				GATE_LOCAL_CENTER.z + cos(ang) * rad
			)
			var sp_v: Vector3 = ga["spin"] as Vector3
			gn.transform = _make_xf(gpos, Vector3(sp_v.x * g_age, rad_to_deg(ang) + sp_v.y * g_age, sp_v.z * g_age))

	# Multi-stage reactor flash (blinding spike at t=12.6..13.2s, crisply clearing by 13.6s so shattered arcs pop!)
	if _gate_flash_mesh != null and is_instance_valid(_gate_flash_mesh):
		var fl_active := (t >= T_GATE_SHATTER - 0.15 and t < T_GATE_SHATTER + 1.35)
		_gate_flash_mesh.visible = fl_active
		if fl_active and _gate_flash_mat != null:
			var fl_age := clampf((t - (T_GATE_SHATTER - 0.15)) / 1.50, 0.0, 1.0)
			var fl_env := pow(maxf(0.0, sin(pow(fl_age, 0.36) * PI)), 2.2)
			var fl_scl := lerpf(0.60, 1.35, fl_age)
			_gate_flash_mesh.scale = Vector3.ONE * fl_scl
			_gate_flash_mat.set_shader_parameter("sim_t", t)
			_gate_flash_mat.set_shader_parameter("flash_amp", fl_env * 0.72)
			_gate_flash_mat.set_shader_parameter("flash_col", Color(0.32, 0.88, 1.0).lerp(Color(1.0, 0.58, 0.14), clampf(fl_age * 1.4, 0.0, 1.0)))

	if _gate_shock_mesh != null and is_instance_valid(_gate_shock_mesh):
		var sw_prog := clampf((t - T_GATE_SHATTER) / 3.0, 0.0, 1.0)
		_gate_shock_mesh.visible = (gate_shat and sw_prog < 0.99)
		if _gate_shock_mesh.visible and _gate_shock_mat != null:
			_gate_shock_mat.set_shader_parameter("progress", sw_prog)
			_gate_shock_mat.set_shader_parameter("sim_t", t)

	if _gate_shock2_mesh != null and is_instance_valid(_gate_shock2_mesh):
		var sw2_prog := clampf((t - (T_GATE_SHATTER - 0.12)) / 2.6, 0.0, 1.0)
		_gate_shock2_mesh.visible = (t >= T_GATE_SHATTER - 0.12 and sw2_prog < 0.99)
		if _gate_shock2_mesh.visible and _gate_shock2_mat != null:
			_gate_shock2_mat.set_shader_parameter("progress", sw2_prog)
			_gate_shock2_mat.set_shader_parameter("sim_t", t)

	# Visible blue hexagonal planetary shield overload crackle wave propagating across Scarif!
	if _shield_overload_mesh != null and is_instance_valid(_shield_overload_mesh):
		var ov_active := (t >= T_GATE_IMPACT and t < T_COLLAPSE_END)
		_shield_overload_mesh.visible = ov_active
		if ov_active and _shield_overload_mat != null:
			var wave_p: float
			var amp: float
			if t < T_GATE_SHATTER:
				var pre_u := clampf((t - T_GATE_IMPACT) / (T_GATE_SHATTER - T_GATE_IMPACT), 0.0, 1.0)
				wave_p = pre_u * 0.16
				amp = lerpf(0.45, 1.15, pre_u)
			else:
				var post_u := clampf((t - T_GATE_SHATTER) / (T_COLLAPSE_END - T_GATE_SHATTER), 0.0, 1.0)
				wave_p = lerpf(0.16, 1.0, post_u)
				amp = 1.35 * pow(1.0 - post_u, 0.72)
			_shield_overload_mat.set_shader_parameter("wave_prog", wave_p)
			_shield_overload_mat.set_shader_parameter("overload_amp", amp)
			_shield_overload_mat.set_shader_parameter("sim_t", t)

	if _gate_blast_light != null and is_instance_valid(_gate_blast_light):
		if gate_shat:
			var b_prog := clampf((t - T_GATE_SHATTER) / 2.6, 0.0, 1.0)
			# Transitions from electric blue-white reactor flash -> golden-orange detonation glow!
			_gate_blast_light.light_color = Color(0.46, 0.94, 1.0).lerp(Color(1.0, 0.62, 0.18), clampf(b_prog * 2.4, 0.0, 1.0))
			_gate_blast_light.light_energy = 85.0 * pow(1.0 - b_prog, 1.45)
			_gate_blast_light.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 45.0, GATE_LOCAL_CENTER.z)
		elif t >= T_GATE_IMPACT:
			var imp_p := clampf((t - T_GATE_IMPACT) / (T_GATE_SHATTER - T_GATE_IMPACT), 0.0, 1.0)
			_gate_blast_light.light_color = Color(0.35, 0.92, 1.0)
			_gate_blast_light.light_energy = 32.0 * (0.45 + 0.55 * imp_p)
			_gate_blast_light.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 30.0, GATE_LOCAL_CENTER.z)
		else:
			_gate_blast_light.light_energy = 0.0

	# 7. High-Detail Beveled ISD Hull Slabs & Ruptured Turbolaser Wrecks
	for dc in _debris_chunks:
		var dn: Node3D = dc["node"] as Node3D
		if dn == null or not is_instance_valid(dn):
			continue
		var st_d: float = float(dc["spawn_t"])
		var active_d := (t >= st_d)
		dn.visible = active_d
		if active_d:
			var d_age := maxf(0.0, t - st_d)
			var is_g: bool = bool(dc["is_gate"])
			var base_p: Vector3
			if is_g:
				var ag: float = float(dc["ang"])
				base_p = Vector3(sin(ag) * 195.0, GATE_LOCAL_CENTER.y + _oy + 14.0, GATE_LOCAL_CENTER.z + cos(ag) * 195.0)
			else:
				base_p = _bridge_detach_xf.origin
			var vel_v: Vector3 = dc["vel"] as Vector3
			var sp_deg: Vector3 = dc["spin_deg"] as Vector3
			var pos_d := base_p + vel_v * d_age + Vector3(0.0, -4.0 * d_age * d_age, 0.0)
			dn.transform = _make_xf(pos_d, sp_deg * d_age)

	# 8. Update All Deterministic High-Density VFX Pools (strictly bound to real live prow contact!)
	var gate_w := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy, GATE_LOCAL_CENTER.z)
	_update_spark_pool(t, bite_world, entry_world, contact_world, neck_xf.origin, sev_bridge_pos, gate_w, isd1_hull_xf, isd2_hull_xf)
	_update_shrapnel_pool(t, bite_world, contact_world, gate_w, isd2_hull_xf)
	_update_smoke_pool(t, bite_world, entry_world, contact_world, neck_xf.origin, sev_bridge_pos, gate_w)
	_update_deck_flash_pool(t, bite_world, entry_world, contact_world, isd2_hull_xf, gate_w)

	# 9. Planetary Shield Collapse Callback (12.6..16.0s -> collapse_t 0.0..1.0)
	if gate_shat and _cb_collapse_progress.is_valid():
		var col_u := clampf((t - T_GATE_SHATTER) / (T_COLLAPSE_END - T_GATE_SHATTER), 0.0, 1.0)
		_cb_collapse_progress.call(col_u)

	# 10. One-Shot Cinematic Milestones & Crisp Offset Secondary Deck Explosions (NEVER smothering hero action!)
	if spawn_fx:
		_trigger_milestones_and_booms(t, dt, bite_world, contact_world, neck_xf.origin, isd1_xf.origin, isd2_xf.origin)


func _update_spark_pool(
	t: float, bite_w: Vector3, entry_w: Vector3, contact_w: Vector3, neck_w: Vector3,
	bridge_w: Vector3, gate_w: Vector3, isd1_hull_xf: Transform3D, isd2_hull_xf: Transform3D
) -> void:
	if _spark_mm == null or _spark_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_SEQUENCE_END - 0.1)
	_spark_mm.visible = any_active
	if not any_active:
		return
	var mm := _spark_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)
	var grind_ramp := _smoothstep01((t - T_FIRST_GRIND) / 0.28)
	var neck_boost := 1.0 + 0.55 * sin(clampf((t - T_NECK_IMPACT) / 0.65, 0.0, 1.0) * PI) if (t >= T_NECK_IMPACT and t <= T_NECK_IMPACT + 0.65) else 1.0

	for i in range(_spark_seeds.size()):
		var sd: Dictionary = _spark_seeds[i]
		var st_id: int = int(sd["stream"])
		var active := false
		var orig := Vector3.ZERO
		var dir: Vector3 = sd["dir"] as Vector3
		var alpha_mult := 1.0
		if st_id == 0:
			active = (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 0.4)
			orig = bite_w + (isd1_hull_xf.basis * (sd["off"] as Vector3) * 0.45)
			dir = (isd1_hull_xf.basis * dir).normalized()
		elif st_id == 1:
			active = (t >= T_FIRST_GRIND and t < T_GATE_SHATTER + 1.8)
			# Concentrate 70% right at the live slicing prow contact tip, 30% trailing back along the cut!
			var su: float = float(sd["seam_u"])
			var base_c := contact_w if (su > 0.30) else entry_w.lerp(contact_w, su / 0.30)
			if t >= T_NECK_IMPACT and t < T_BRIDGE_SEVER + 0.45 and (i % 3 == 0):
				base_c = neck_w.lerp(contact_w, 0.35)
			orig = base_c + (isd2_hull_xf.basis * (sd["off"] as Vector3) * 0.55)
			dir = (isd2_hull_xf.basis * dir).normalized()
			alpha_mult = grind_ramp * minf(1.2, neck_boost)
		elif st_id == 2:
			active = (t >= T_BRIDGE_SEVER and t < T_GATE_SHATTER + 1.6)
			orig = bridge_w + (sd["off"] as Vector3) * 0.55
			alpha_mult = _smoothstep01((t - T_BRIDGE_SEVER) / 0.14)
		else:
			active = (t >= T_GATE_IMPACT and t < T_COLLAPSE_END)
			var off_g: Vector3 = sd["off"] as Vector3
			orig = gate_w + Vector3(off_g.x * 4.5, off_g.y * 1.4, off_g.z * 4.5)

		if not active or alpha_mult < 0.02:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var age: float = fposmod(t * float(sd["rate"]) + float(sd["phase"]), 1.0)
		var spd: float = float(sd["speed"]) * (0.95 if st_id != 1 else (0.78 + 0.28 * neck_boost))
		var p := orig + dir * (spd * age) + Vector3(0.0, -28.0 * age * age, 0.0)
		var vel := (dir * spd + Vector3(0.0, -56.0 * age, 0.0)).normalized()
		if vel.length_squared() < 0.001:
			vel = Vector3.UP
		var ref_v := Vector3.RIGHT if absf(vel.y) > 0.92 else Vector3.UP
		var x_ax := vel.cross(ref_v).normalized()
		var z_ax := x_ax.cross(vel).normalized()
		var len_s := float(sd["length"]) * (1.05 - 0.55 * age)
		var wid_s := float(sd["width"]) * (1.0 - 0.45 * age)
		var b := Basis(x_ax * wid_s, vel * len_s, z_ax * wid_s)
		mm.set_instance_transform(i, Transform3D(b, p))
		var fade := pow(sin(clampf(age, 0.0, 1.0) * PI), 0.85) * alpha_mult
		var col: Color = sd["col"] as Color
		mm.set_instance_color(i, Color(col.r, col.g, col.b, clampf(fade, 0.0, 1.0)))


func _update_shrapnel_pool(t: float, bite_w: Vector3, contact_w: Vector3, gate_w: Vector3, isd2_hull_xf: Transform3D) -> void:
	if _shrapnel_mm == null or _shrapnel_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_SEQUENCE_END - 0.1)
	_shrapnel_mm.visible = any_active
	if not any_active:
		return
	var mm := _shrapnel_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)

	for i in range(_shrapnel_seeds.size()):
		var sd: Dictionary = _shrapnel_seeds[i]
		var grp: int = int(sd["grp"])
		var active := false
		var orig := Vector3.ZERO
		var dir_s: Vector3 = sd["dir"] as Vector3
		var age := 0.0
		if grp == 0:
			active = (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 0.5)
			orig = bite_w
			age = fposmod((t - T_HH_IMPACT) * float(sd["rate"]) + float(sd["phase"]), 1.0) * 2.2
		elif grp == 1:
			active = (t >= T_FIRST_GRIND and t < T_GATE_SHATTER + 1.8)
			orig = contact_w
			dir_s = (isd2_hull_xf.basis * Vector3(absf(dir_s.x) * 0.9 + 0.25, maxf(0.12, dir_s.y), dir_s.z * 0.7)).normalized()
			age = fposmod((t - T_FIRST_GRIND) * float(sd["rate"]) + float(sd["phase"]), 1.0) * 2.2
		else:
			active = (t >= T_GATE_SHATTER and t < T_COLLAPSE_END)
			var ag: float = float(sd["ang"])
			orig = gate_w + Vector3(cos(ag) * 195.0, 10.0, sin(ag) * 195.0)
			age = maxf(0.0, t - T_GATE_SHATTER)

		if not active:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var spd: float = float(sd["spd"])
		var pos := orig + dir_s * (spd * age) + Vector3(0.0, -9.5 * age * age, 0.0)
		var sp_v: Vector3 = sd["spin"] as Vector3
		var sz_v: Vector3 = (sd["sz"] as Vector3) * (0.72 if grp == 1 else 1.0)
		var rot_b := Basis.from_euler(sp_v * (age + float(sd["phase"]) * 4.0))
		mm.set_instance_transform(i, Transform3D(rot_b.scaled(sz_v), pos))
		var fade := 1.0 if grp == 2 else sin(clampf(age / 2.2, 0.0, 1.0) * PI)
		var cyan_flag := 0.85 if (grp == 2 and i % 2 == 0) else 0.0
		mm.set_instance_color(i, Color(float(sd["glow"]), float(sd["tone"]), cyan_flag, clampf(fade, 0.0, 1.0)))


func _update_smoke_pool(
	t: float, bite_w: Vector3, entry_w: Vector3, contact_w: Vector3,
	neck_w: Vector3, bridge_w: Vector3, gate_w: Vector3
) -> void:
	if _smoke_mm == null or _smoke_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_SEQUENCE_END - 0.05)
	_smoke_mm.visible = any_active
	if not any_active:
		return
	if _smoke_mat != null:
		_smoke_mat.set_shader_parameter("sim_t", t)
	var mm := _smoke_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)
	var grind_ramp := _smoothstep01((t - T_FIRST_GRIND) / 0.35)
	var sever_ramp := _smoothstep01((t - T_BRIDGE_SEVER) / 0.25)

	for i in range(_smoke_seeds.size()):
		var sd: Dictionary = _smoke_seeds[i]
		var src_id: int = int(sd["src"])
		var active := false
		var orig := Vector3.ZERO
		var env_a := 1.0
		if src_id == 0:
			active = (t >= T_FIRST_GRIND)
			var u_cut := float(sd["seed_b"])
			orig = entry_w.lerp(contact_w, u_cut) + (sd["off"] as Vector3) * 0.48
			env_a = grind_ramp
		elif src_id == 1:
			active = (t >= T_BRIDGE_SEVER)
			orig = neck_w + (sd["off"] as Vector3) * 0.36
			env_a = sever_ramp
		elif src_id == 2:
			active = (t >= T_BRIDGE_SEVER)
			orig = bridge_w + (sd["off"] as Vector3) * 0.30
			env_a = sever_ramp
		elif src_id == 3:
			active = (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 0.8)
			orig = bite_w + (sd["off"] as Vector3) * 0.30
		else:
			active = (t >= T_GATE_SHATTER)
			var off_g: Vector3 = sd["off"] as Vector3
			orig = gate_w + Vector3(off_g.x * 5.2, off_g.y * 1.4, off_g.z * 5.2)

		if not active or env_a < 0.02:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var ph: float = fposmod(t * float(sd["rate"]) + float(sd["phase"]), 1.0)
		var drift: Vector3 = sd["drift"] as Vector3
		var pos := orig + drift * ph * 0.78
		var sz: float = float(sd["base_sz"]) * lerpf(0.58, 1.85, ph)
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * sz), pos))
		var vent_f: float = float(sd["vent"])
		var heat: float = pow(1.0 - ph, 1.95) * (0.12 if vent_f > 0.5 else (0.88 if src_id <= 1 else 0.68))
		var alpha: float = sin(ph * PI) * (0.42 if vent_f > 0.5 else 0.48) * env_a
		mm.set_instance_color(i, Color(heat, vent_f, float(sd["seed_b"]), alpha))


func _update_deck_flash_pool(
	t: float, bite_w: Vector3, entry_w: Vector3, contact_w: Vector3,
	isd2_hull_xf: Transform3D, gate_w: Vector3
) -> void:
	if _deck_flash_mm == null or _deck_flash_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_COLLAPSE_END)
	_deck_flash_mm.visible = any_active
	if not any_active:
		return
	if _deck_flash_mat != null:
		_deck_flash_mat.set_shader_parameter("sim_t", t)
	var mm := _deck_flash_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)

	for i in range(_deck_flash_seeds.size()):
		var sd: Dictionary = _deck_flash_seeds[i]
		var kind: int = int(sd["kind"])
		var active := false
		var pos := Vector3.ZERO
		if kind == 0:
			active = (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE)
			pos = bite_w + (sd["off"] as Vector3)
		elif kind == 1:
			active = (t >= T_FIRST_GRIND and t < T_GATE_SHATTER + 1.2)
			# Flash strictly along the ALREADY-CUT deck trench behind ISD-1's prow!
			var u_cut := float(sd["phase"])
			pos = entry_w.lerp(contact_w, u_cut) + isd2_hull_xf.basis * Vector3(0.0, 4.0, (u_cut - 0.5) * 14.0)
		else:
			active = (t >= T_GATE_IMPACT and t < T_COLLAPSE_END)
			pos = gate_w + (sd["off"] as Vector3)

		if not active:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var ph: float = fposmod(t * float(sd["rate"]) + float(sd["phase"]), 1.0)
		var pulse := pow(sin(ph * PI), 2.2)
		var sz := float(sd["sz"]) * lerpf(0.48, 1.12, ph)
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * sz), pos))
		var is_cy: bool = bool(sd["cyan"])
		var col := Color(0.28, 0.90, 1.0, pulse * 0.92) if is_cy else Color(1.0, 0.62, 0.14, pulse * 0.82)
		mm.set_instance_color(i, col)


func _play_sfx(sfx_key: String, db: float = 0.0) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_sfx"):
		fa.call("play_sfx", sfx_key, db)


func _trigger_milestones_and_booms(t: float, dt: float, bite_w: Vector3, contact_w: Vector3, neck_w: Vector3, p1: Vector3, p2: Vector3) -> void:
	# Tight, crisp secondary deck explosions strictly at/behind real physical prow impact
	# so sculpted molten hull tears, prow-to-neck contact & severed bridge are NEVER obscured!
	if t >= T_HH_IMPACT and not _did_hh_impact:
		_did_hh_impact = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", bite_w + Vector3(18.0, 8.0, -52.0), 1.6, Color(1.0, 0.60, 0.14), true)
		_play_sfx("capital_collide", -3.0)
		_play_sfx("exp_capital", -4.5)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.72)
		if _cb_hh_impact.is_valid():
			_cb_hh_impact.call()

	if t >= T_FIRST_GRIND and not _did_first_grind:
		_did_first_grind = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", contact_w + Vector3(-10.0, 8.0, -12.0), 1.6, Color(1.0, 0.56, 0.12), true)
		_play_sfx("capital_collide", -2.2)
		_play_sfx("exp_subsys", -3.5)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.80)
		if _cb_isd_collision.is_valid():
			_cb_isd_collision.call()

	if t >= T_BRIDGE_SEVER and not _did_bridge_sever:
		_did_bridge_sever = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", neck_w + Vector3(8.0, 6.0, -14.0), 1.7, Color(1.0, 0.52, 0.10), true)
		_play_sfx("capital_collide", -2.0)
		_play_sfx("exp_capital", -2.4)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.92)
		if _cb_bridge_sever.is_valid():
			_cb_bridge_sever.call()

	if t >= T_GATE_IMPACT and not _did_gate_crash:
		_did_gate_crash = true
		var gate_w := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy, GATE_LOCAL_CENTER.z)
		_play_sfx("shieldgate_close", -3.5)
		_play_sfx("shield_break", -3.0)
		_play_sfx("exp_capital", -1.8)
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", gate_w + Vector3(-135.0, 12.0, -68.0), 2.8, Color(0.32, 0.92, 1.0), true)
			_vfx.call("spawn_explosion", gate_w + Vector3(145.0, 12.0, -58.0), 2.6, Color(1.0, 0.54, 0.12), true)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 1.0)
		if _lens_fx != null and _lens_fx.has_method("trigger_flare"):
			_lens_fx.call("trigger_flare", Color(0.36, 0.92, 1.0), 0.95, Vector2(0.50, 0.54), 1.10)
		if _cb_gate_crash.is_valid():
			_cb_gate_crash.call(gate_w)

	if t >= T_GATE_SHATTER and not _did_gate_shatter:
		_did_gate_shatter = true
		var gate_w2 := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy, GATE_LOCAL_CENTER.z)
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", gate_w2 + Vector3(-215.0, 8.0, 32.0), 3.0, Color(1.0, 0.52, 0.10), true)
			_vfx.call("spawn_explosion", gate_w2 + Vector3(220.0, 6.0, -28.0), 2.8, Color(1.0, 0.48, 0.10), true)
		_play_sfx("exp_capital", -1.5)
		if _lens_fx != null and _lens_fx.has_method("trigger_flare"):
			_lens_fx.call("trigger_flare", Color(1.0, 0.74, 0.28), 0.95, Vector2(0.50, 0.52), 1.15)
		if _cb_gate_shatter.is_valid():
			_cb_gate_shatter.call()

	if t >= T_SHIELD_BROKEN and not _did_shield_break:
		_did_shield_break = true
		if _cb_shield_break.is_valid():
			_cb_shield_break.call()

	# Crisp secondary chain explosions localized along the active torn seam & plunging flanks
	if t >= T_FIRST_GRIND and t < T_SEQUENCE_END - 0.8 and _vfx != null and _vfx.has_method("spawn_explosion"):
		_boom_cd -= dt
		if _boom_cd <= 0.0:
			_boom_cd = 0.65 if t < T_PEEL_AND_DIVE else 0.64
			var ctr := contact_w if t < T_PEEL_AND_DIVE else p1.lerp(p2, 0.5)
			var off := Vector3(randf_range(-26.0, 18.0), randf_range(-8.0, 14.0), randf_range(-34.0, -10.0))
			_vfx.call("spawn_explosion", ctr + off, randf_range(1.2, 1.9), Color(1.0, 0.52, 0.10), true)


func break_shield_immediate(with_gate_debris: bool = false) -> void:
	_set_all_fx_hidden()
	if _gate != null and is_instance_valid(_gate):
		_gate.visible = false
		_gate.set("alive", false)
		if _gate.has_method("set_colliders_enabled"):
			_gate.call("set_colliders_enabled", false)
	if _skybox_gate != null and is_instance_valid(_skybox_gate):
		_skybox_gate.visible = false
	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.set("alive", false)
		_isd1.visible = false
		if _isd1.has_method("set_colliders_enabled"):
			_isd1.call("set_colliders_enabled", false)
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.set("alive", false)
		_isd2.visible = false
		if _isd2.has_method("set_colliders_enabled"):
			_isd2.call("set_colliders_enabled", false)
	if with_gate_debris:
		apply_pose(14.5, false, 0.016)
		if _isd1 != null and is_instance_valid(_isd1):
			_isd1.visible = false
		if _isd2 != null and is_instance_valid(_isd2):
			_isd2.visible = false


func get_recommended_preview_camera(ram_t: float) -> Dictionary:
	# 5 bespoke Rogue One ILM cinema hero angles (ZERO text overlay notices!)
	if ram_t < 4.5:
		# Shot 1 (t=3.2s): Hero Hammerhead overdrive thrusters + bow contact sparks biting ISD-1 port flank!
		return {
			"cam_pos": Vector3(-555.0, 1706.0 + _oy, -245.0),
			"look_pos": Vector3(-285.0, 1628.0 + _oy, -555.0),
			"fov": 48.0,
			"player_pos": Vector3(-465.0, 1690.0 + _oy, -310.0),
			"player_rot": Vector3(-8.0, -24.0, -14.0),
			"notice": "",
			"notice_col": Color(1.0, 0.86, 0.36),
		}
	if ram_t < 6.7:
		# Shot 2 (t=4.5..6.6s): Hero starboard-dorsal 3/4 view reading Hammerhead overdrive on left,
		# ISD-1's razor prow slamming straight into ISD-2's bridge neck, ZERO distant escort clutter!
		return {
			"cam_pos": Vector3(282.0, 1812.0 + _oy, -58.0),
			"look_pos": Vector3(124.0, 1648.0 + _oy, -578.0),
			"fov": 50.0,
			"player_pos": Vector3(255.0, 1788.0 + _oy, -125.0),
			"player_rot": Vector3(-14.0, -16.0, -12.0),
			"notice": "",
			"notice_col": Color(1.0, 0.76, 0.28),
		}
	if ram_t < 9.2:
		# Shot 3 (t=6.7..9.1s): Smooth ILM dolly push-in as ISD-1 slices through & severed bridge tumbles right!
		return {
			"cam_pos": Vector3(352.0, 1784.0 + _oy, -162.0),
			"look_pos": Vector3(215.0, 1654.0 + _oy, -582.0),
			"fov": 47.0,
			"player_pos": Vector3(320.0, 1758.0 + _oy, -222.0),
			"player_rot": Vector3(-12.0, -18.0, -10.0),
			"notice": "",
			"notice_col": Color(1.0, 0.80, 0.32),
		}
	if ram_t < 12.4:
		# Shot 4 (t=10.8s): Sweeping orbital plunge of both crippled burning ISDs nose-first toward Shield Gate over Scarif!
		return {
			"cam_pos": Vector3(62.0, 1815.0 + _oy, 275.0),
			"look_pos": Vector3(32.0, 1475.0 + _oy, -520.0),
			"fov": 56.0,
			"player_pos": Vector3(82.0, 1785.0 + _oy, 210.0),
			"player_rot": Vector3(-18.0, 8.0, -14.0),
			"notice": "",
			"notice_col": Color(1.0, 0.72, 0.26),
		}
	# Shot 5 (t=13.6s): Catastrophic Shield Gate obliteration + buckled burning arcs + shockwave + hex shield overload!
	return {
		"cam_pos": Vector3(32.0, 1885.0 + _oy, 445.0),
		"look_pos": Vector3(0.0, 1385.0 + _oy, -520.0),
		"fov": 62.0,
		"player_pos": Vector3(48.0, 1840.0 + _oy, 375.0),
		"player_rot": Vector3(-18.0, 6.0, -12.0),
		"notice": "",
		"notice_col": Color(0.38, 0.96, 1.0),
	}


func get_shear_world_pos() -> Vector3:
	return _last_shear_pos


func is_bridge_severed() -> bool:
	return _did_bridge_sever


func is_gate_shattered() -> bool:
	return _did_gate_shatter
