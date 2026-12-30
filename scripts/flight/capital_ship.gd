class_name SquadronCapital
extends Node3D

# Capital Ship with real 3D destructible subsystems (split GLB meshes & flush-mounted
# hull-matched Star Wars hardware), ZERO floating marker spheres, physical mesh removal
# on destruction, tight charred breach wreckage + smoke, broadsides & sinking death sequence.
# Strictly 7-bit ASCII.

signal subsystem_destroyed(cap_name: String, sub_name: String, faction: String, by_player: bool)
signal capital_destroyed(cap_name: String, faction: String, by_player: bool)
signal superlaser_annihilated(cap: Node3D)

const _BattlefieldPersistenceFX := preload("res://scripts/vfx/battlefield_persistence_fx.gd")

const BREACH_FURNACE_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float pulse_t = 0.0;
uniform float seed = 0.0;
uniform float gain = 3.8;
uniform float billboard = 1.0;

void vertex() {
	if (billboard > 0.5) {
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
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float turb = 0.5 + 0.28 * sin(ang * 5.0 + pulse_t * 3.4 + seed) + 0.22 * cos(r * 9.0 - pulse_t * 5.2 + seed * 1.7);
	float core = exp(-r * r * 6.8) * (0.72 + 0.36 * turb);
	float mantle = (1.0 - smoothstep(0.18, 0.94, r)) * (0.45 + 0.55 * turb);
	float flicker = 0.80 + 0.20 * sin(pulse_t * 7.5 + seed * 4.3);
	float e = (core * 1.35 + mantle * 0.65) * flicker;
	if (e < 0.008) {
		discard;
	}
	vec3 c_deep = vec3(0.95, 0.22, 0.03);
	vec3 c_hot = vec3(1.0, 0.72, 0.22);
	vec3 c_white = vec3(1.0, 0.96, 0.82);
	vec3 col = mix(c_deep, c_hot, smoothstep(0.18, 0.65, core + mantle * 0.4));
	col = mix(col, c_white, smoothstep(0.62, 1.05, core));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 0.92);
}
"""

const BREACH_ARC_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float intensity = 0.0;

void fragment() {
	float across = abs(UV.x * 2.0 - 1.0);
	float along = clamp(UV.y, 0.0, 1.0);
	float core = exp(-across * across * 14.0);
	float halo = exp(-across * across * 3.6);
	float ends = smoothstep(0.0, 0.08, along) * (1.0 - smoothstep(0.84, 1.0, along));
	float e = (core * 1.55 + halo * 0.65) * ends * intensity;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(vec3(0.24, 0.76, 1.0), vec3(0.94, 0.98, 1.0), clamp(core * 0.88, 0.0, 0.96));
	ALBEDO = col * e * 5.8;
	ALPHA = clamp(e, 0.0, 0.96);
}
"""

const CAP_FALLBACK_ENGINE_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 eng_col : source_color = vec3(0.40, 0.80, 1.0);
uniform float gain = 2.6;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float outer_fade = 1.0 - smoothstep(0.68, 1.0, r);
	float hub = exp(-r * r * 11.0);
	float ring_band = smoothstep(0.24, 0.34, r) * (1.0 - smoothstep(0.76, 0.88, r));
	float vanes = 0.42 + 0.58 * smoothstep(-0.25, 0.45, sin(ang * 16.0));
	float e = clamp(hub * 1.15 + ring_band * vanes * 0.82, 0.0, 1.5) * outer_fade;
	vec3 col = mix(eng_col, vec3(1.0), clamp(hub * 0.82, 0.0, 0.88));
	float pulse = 0.94 + 0.06 * sin(TIME * 24.0 + r * 8.0);
	ALBEDO = col * e * gain * pulse;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const HULL_SHIELD_OVERLAY_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 shield_col : source_color = vec3(0.22, 0.72, 1.0);
uniform float shield_strength = 1.0;
uniform float hit_flash = 0.0;
uniform float hex_scale = 0.12;
uniform float skin_offset = 0.08;
uniform vec3 hit_pos_world = vec3(0.0, 0.0, 0.0);
uniform float has_hit_pos = 0.0;
uniform float hit_wave_radius = 75.0;

varying vec3 v_surf_pos;
varying vec3 v_surf_nrm;
varying vec3 v_world_pos;

float hex_edge(vec2 p) {
	vec2 r = vec2(1.0, 1.7320508);
	vec2 h = r * 0.5;
	vec2 a = mod(p, r) - h;
	vec2 b = mod(p - h, r) - h;
	vec2 gv = dot(a, a) < dot(b, b) ? a : b;
	vec2 ap = abs(gv);
	float d = max(dot(ap, vec2(0.5, 0.8660254)), ap.x);
	return smoothstep(0.41, 0.485, d);
}

float tri_hex(vec3 p, vec3 n) {
	vec3 w = pow(abs(normalize(n + vec3(0.0001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	float hx = hex_edge(p.zy);
	float hy = hex_edge(p.xz);
	float hz = hex_edge(p.xy);
	return hx * w.x + hy * w.y + hz * w.z;
}

void vertex() {
	float sx = max(length(MODEL_MATRIX[0].xyz), 0.0001);
	float sy = max(length(MODEL_MATRIX[1].xyz), 0.0001);
	float sz = max(length(MODEL_MATRIX[2].xyz), 0.0001);
	vec3 w_norm = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
	float n_scale = max(length(w_norm), 0.0001);
	float local_push = clamp(skin_offset / n_scale, 0.00008, 0.06);
	VERTEX += NORMAL * local_push;
	v_surf_pos = VERTEX * vec3(sx, sy, sz);
	v_surf_nrm = normalize(NORMAL);
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	if (shield_strength <= 0.01 && hit_flash <= 0.01) {
		discard;
	}
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres = pow(1.0 - ndv, 3.2);
	float hex_l = tri_hex(v_surf_pos * hex_scale, v_surf_nrm);
	float scan = 0.84 + 0.16 * sin(v_surf_pos.y * 0.12 - TIME * 2.4 + v_surf_pos.z * 0.04);

	// Razor-thin translucent luminous film hugging armor contours
	float ambient_rim = fres * 0.22 * shield_strength * (0.76 + 0.64 * hex_l) * scan;

	// Dramatic hexagonal energy ripple pulsing across the 3D hull on weapon impact
	float hit_e = 0.0;
	if (hit_flash > 0.005) {
		float hit_prog = clamp(1.0 - hit_flash, 0.0, 1.0);
		float r_norm = length(v_world_pos - hit_pos_world) / max(hit_wave_radius, 1.0);
		float wave_r = mix(0.08, 1.28, pow(hit_prog, 0.72));
		float wave_band = exp(-pow((r_norm - wave_r) / 0.22, 2.0));
		float spot = exp(-r_norm * r_norm * 3.6) * hit_flash;
		float local_rip = (wave_band * 1.55 + spot * 1.35) * (0.34 + 0.88 * hex_l) * hit_flash;
		float hull_surge = hit_flash * (0.14 + 0.62 * fres + 0.56 * hex_l * (0.32 + 0.68 * fres));
		hit_e = mix(hull_surge * 1.25, hull_surge * 0.62 + local_rip * 1.38, has_hit_pos);
	}

	float total_e = ambient_rim + hit_e;
	if (total_e < 0.004) {
		discard;
	}
	vec3 hot_col = mix(shield_col, vec3(0.88, 0.98, 1.0), clamp(hex_l * 0.36 + hit_flash * 0.45 + fres * 0.24, 0.0, 0.88));
	ALBEDO = hot_col * total_e * (1.75 + hit_flash * 2.05);
	ALPHA = clamp(total_e * 1.15, 0.0, 0.90);
}
"""

const SUPERLASER_RING_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 outer_col : source_color = vec3(0.18, 1.0, 0.44);
uniform vec3 core_col : source_color = vec3(0.96, 1.0, 0.94);
uniform float progress = 0.0;
uniform float gain = 5.4;
uniform float mode = 0.0; // 0=expanding radial shockwave ring, 1=core breach flash orb

void fragment() {
	if (mode > 0.5) {
		float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
		float core = pow(ndv, 1.35);
		float rim = pow(1.0 - ndv, 2.2);
		float fade = pow(clamp(1.0 - progress, 0.0, 1.0), 1.55);
		float e = (core * 1.45 + rim * 0.85) * fade;
		if (e < 0.004) {
			discard;
		}
		vec3 col = mix(outer_col, core_col, clamp(core * 0.88 + (1.0 - progress) * 0.35, 0.0, 1.0));
		ALBEDO = col * e * gain;
		ALPHA = clamp(e * 0.95, 0.0, 0.96);
	} else {
		vec2 p = UV * 2.0 - vec2(1.0);
		float r = length(p);
		if (r >= 0.98) {
			discard;
		}
		float ang = atan(p.y, p.x);
		float ring_r = mix(0.20, 0.88, clamp(progress, 0.0, 1.0));
		float band_w = mix(0.18, 0.065, clamp(progress, 0.0, 1.0));
		float d_ring = abs(r - ring_r) / max(0.015, band_w);
		float turb = 0.78 + 0.22 * sin(ang * 11.0 + TIME * 6.5) * cos(ang * 7.0 - TIME * 4.2);
		float ring_e = exp(-d_ring * d_ring * 2.6) * turb;
		float inner_wake = smoothstep(0.0, ring_r, r) * (1.0 - smoothstep(ring_r, ring_r + band_w * 0.8, r)) * 0.28;
		float fade = pow(clamp(1.0 - progress, 0.0, 1.0), 1.25);
		float e = (ring_e + inner_wake) * fade * (1.0 - smoothstep(0.84, 0.98, r));
		if (e < 0.004) {
			discard;
		}
		vec3 col = mix(outer_col, core_col, clamp(ring_e * 0.78 + (1.0 - progress) * 0.40, 0.0, 1.0));
		ALBEDO = col * e * gain;
		ALPHA = clamp(e * 0.92, 0.0, 0.94);
	}
}
"""

static var _furnace_shader: Shader = null
static var _arc_shader: Shader = null
static var _fallback_eng_shader: Shader = null
static var _hull_shield_shader: Shader = null
static var _superlaser_ring_shader: Shader = null
static var _shared_arc_mesh: ArrayMesh = null
static var _shared_pit_disc_mesh: ArrayMesh = null
static var _shared_ring_disc_mesh: ArrayMesh = null

const CAPITAL_HARDPOINTS: Dictionary = {
	"isd.glb": [
		{"name": "PORT SHIELD DOME", "mesh_node": "Sub_ShieldGen_L", "part_kind": "geodesic_dome", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.045, 0.105, -0.352), "part_ext": 0.046, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "mesh_node": "Sub_ShieldGen_R", "part_kind": "geodesic_dome", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.045, 0.105, -0.352), "part_ext": 0.046, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "mesh_node": "Sub_Bridge", "hp": 340.0, "shield_gen": false},
		{"name": "HEAVY TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, -0.018, 0.04), "part_ext": 0.052, "y_embed": 0.14, "hp": 240.0, "shield_gen": false},
	],
	"interdictor.glb": [
		{"name": "GRAV WELL 1", "mesh_node": "Sub_GravWell_1", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.087, 0.028, -0.195), "part_ext": 0.054, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 2", "mesh_node": "Sub_GravWell_2", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.087, 0.028, -0.195), "part_ext": 0.054, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 3", "mesh_node": "Sub_GravWell_3", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.082, 0.022, -0.115), "part_ext": 0.052, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 4", "mesh_node": "Sub_GravWell_4", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.082, 0.022, -0.115), "part_ext": 0.052, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "mesh_node": "Sub_Bridge", "hp": 300.0, "shield_gen": false},
	],
	"interdictor_aaa.glb": [
		{"name": "GRAV WELL 1", "mesh_node": "Sub_GravWell_1", "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 2", "mesh_node": "Sub_GravWell_2", "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 3", "mesh_node": "Sub_GravWell_3", "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 4", "mesh_node": "Sub_GravWell_4", "hp": 200.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "mesh_node": "Sub_Bridge", "hp": 300.0, "shield_gen": false},
	],
	"executor.glb": [
		{"name": "PORT SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.42, 0.46, 0.52), "pos": Vector3(-0.011, 0.034, -0.239), "part_ext": 0.022, "y_embed": 0.35, "hp": 320.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.42, 0.46, 0.52), "pos": Vector3(0.011, 0.034, -0.239), "part_ext": 0.022, "y_embed": 0.35, "hp": 320.0, "shield_gen": true},
		{"name": "PORT TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.44, 0.48, 0.54), "pos": Vector3(-0.045, 0.010, 0.02), "part_ext": 0.022, "y_embed": 0.14, "hp": 280.0, "shield_gen": false},
		{"name": "STBD TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.44, 0.48, 0.54), "pos": Vector3(0.045, 0.010, 0.02), "part_ext": 0.022, "y_embed": 0.14, "hp": 280.0, "shield_gen": false},
	],
	"venator.glb": [
		{"name": "PORT BRIDGE", "mesh_node": "Sub_Bridge_L", "hp": 260.0, "shield_gen": true},
		{"name": "STBD BRIDGE", "mesh_node": "Sub_Bridge_R", "hp": 260.0, "shield_gen": true},
		{"name": "PORT DBY-827", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.055, 0.005, 0.02), "part_ext": 0.044, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
		{"name": "STBD DBY-827", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.055, 0.005, 0.02), "part_ext": 0.044, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"shield-gate.glb": [
		{"name": "NORTH SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.64, 0.68, 0.72), "pos": Vector3(0.0, 0.066, -0.352), "part_ext": 0.054, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "SOUTH SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.64, 0.68, 0.72), "pos": Vector3(0.0, 0.066, 0.352), "part_ext": 0.054, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "EAST GUN TOWER", "part_glb": "res://assets/og/imp_gun_turret.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.334, 0.042, 0.0), "part_ext": 0.058, "y_embed": 0.16, "rot_y": 90.0, "hp": 240.0, "shield_gen": false},
		{"name": "WEST GUN TOWER", "part_glb": "res://assets/og/imp_gun_turret.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.334, 0.042, 0.0), "part_ext": 0.058, "y_embed": 0.16, "rot_y": -90.0, "hp": 240.0, "shield_gen": false},
	],
	"lucrehulk.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.373, 0.032, 0.002), "part_ext": 0.056, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.373, 0.032, 0.002), "part_ext": 0.056, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "CORE TURRET", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.110, 0.008), "part_ext": 0.054, "y_embed": 0.16, "hp": 300.0, "shield_gen": false},
	],
	"core_ship.glb": [
		{"name": "UPPER REACTOR DOME", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.448, 0.10), "part_ext": 0.10, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "PORT TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.28, 0.194, 0.0), "part_ext": 0.062, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
		{"name": "STBD TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.28, 0.194, 0.0), "part_ext": 0.062, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"providence.glb": [
		{"name": "SENSOR SPIRE", "part_kind": "geodesic_dome", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.146, -0.355), "part_ext": 0.046, "y_embed": 0.0, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.018, -0.18), "part_ext": 0.046, "y_embed": 0.0, "hp": 240.0, "shield_gen": true},
		{"name": "BROADSIDE BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.022, 0.06), "part_ext": 0.046, "y_embed": 0.0, "hp": 240.0, "shield_gen": false},
	],
	"providence_aaa.glb": [
		{"name": "OBSERVATION SPIRE", "mesh_node": "Sub_SensorSpire", "hp": 260.0, "shield_gen": true},
		{"name": "DORSAL SHIELD GEN", "mesh_node": "Sub_ShieldGen", "hp": 260.0, "shield_gen": true},
		{"name": "BROADSIDE BATTERY", "mesh_node": "Sub_Broadside", "hp": 250.0, "shield_gen": false},
	],
	"munificent.glb": [
		{"name": "COMMS TOWER", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.130, -0.20), "part_ext": 0.052, "y_embed": 0.28, "hp": 230.0, "shield_gen": true},
		{"name": "PROW TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.142, 0.34), "part_ext": 0.054, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"victory1.glb": [
		{"name": "COMMAND BRIDGE", "mesh_node": "BRIDGE_LOD0", "hp": 300.0, "shield_gen": true},
		{"name": "DORSAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, -0.024, 0.02), "part_ext": 0.054, "y_embed": 0.14, "hp": 240.0, "shield_gen": false},
	],
	"homeone.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.068, -0.25), "part_ext": 0.044, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.059, 0.25), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.055, 0.0), "part_ext": 0.040, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"mc40.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.078, -0.25), "part_ext": 0.050, "y_embed": 0.18, "hp": 220.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.076, 0.0), "part_ext": 0.048, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"mc80_liberty_aaa.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.62, 0.58), "pos": Vector3(0.0, 0.078, 0.18), "part_ext": 0.046, "y_embed": 0.20, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.62, 0.58), "pos": Vector3(0.0, 0.068, -0.18), "part_ext": 0.044, "y_embed": 0.20, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.58, 0.54), "pos": Vector3(0.0, 0.072, 0.0), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": false},
	],
	"mc75_profundity_aaa.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.145, -0.22), "part_ext": 0.044, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.135, 0.22), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.64), "pos": Vector3(0.0, 0.142, 0.0), "part_ext": 0.040, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"mc80_homeone_aaa.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.60, 0.58), "pos": Vector3(0.0, 0.078, -0.24), "part_ext": 0.044, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.60, 0.58), "pos": Vector3(0.0, 0.068, 0.24), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.58, 0.56), "pos": Vector3(0.0, 0.072, 0.0), "part_ext": 0.040, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"mc95_cruiser_aaa.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.088, -0.24), "part_ext": 0.044, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.082, 0.22), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.086, 0.0), "part_ext": 0.040, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"nebulon_c_frigate_aaa.glb": [
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.58, 0.60, 0.64), "pos": Vector3(0.0, 0.220, 0.26), "part_ext": 0.048, "y_embed": 0.18, "hp": 200.0, "shield_gen": true},
		{"name": "AFT TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.60, 0.64), "pos": Vector3(0.0, 0.210, -0.26), "part_ext": 0.044, "y_embed": 0.18, "hp": 200.0, "shield_gen": false},
	],
	"raider_corvette_aaa.glb": [
		{"name": "BRIDGE SHIELD", "part_kind": "geodesic_dome", "tint": Color(0.54, 0.58, 0.64), "pos": Vector3(0.0, 0.082, -0.20), "part_ext": 0.046, "y_embed": 0.24, "hp": 190.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.54, 0.58, 0.64), "pos": Vector3(0.0, 0.068, 0.14), "part_ext": 0.050, "y_embed": 0.16, "hp": 190.0, "shield_gen": false},
	],
	"cr90.glb": [
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.036, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 180.0, "shield_gen": false},
		{"name": "COMMS ARRAY", "part_kind": "blister_gen", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.044, 0.22), "part_ext": 0.048, "y_embed": 0.22, "hp": 180.0, "shield_gen": true},
	],
	"nebulon-b.glb": [
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.175, 0.25), "part_ext": 0.048, "y_embed": 0.18, "hp": 200.0, "shield_gen": true},
		{"name": "AFT TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.140, -0.25), "part_ext": 0.044, "y_embed": 0.18, "hp": 200.0, "shield_gen": false},
	],
	"arquitens.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.035, -0.25), "part_ext": 0.046, "y_embed": 0.26, "hp": 210.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.044, 0.0), "part_ext": 0.056, "y_embed": 0.16, "hp": 200.0, "shield_gen": false},
		{"name": "FWD TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.041, 0.25), "part_ext": 0.054, "y_embed": 0.16, "hp": 200.0, "shield_gen": false},
	],
	"gozanti.glb": [
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.111, 0.0), "part_ext": 0.062, "y_embed": 0.18, "hp": 180.0, "shield_gen": false},
		{"name": "SHIELD NODE", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.111, -0.25), "part_ext": 0.048, "y_embed": 0.28, "hp": 180.0, "shield_gen": true},
	],
	"hammerhead.glb": [
		{"name": "SHIELD NODE", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(-0.12, 0.154, 0.0), "part_ext": 0.048, "y_embed": 0.18, "hp": 190.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.12, 0.104, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 190.0, "shield_gen": false},
	],
	"gr75.glb": [
		{"name": "SHIELD NODE", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.105, -0.25), "part_ext": 0.046, "y_embed": 0.18, "hp": 160.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.073, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 160.0, "shield_gen": false},
	],
	"acclamator.glb": [
		{"name": "COMMAND BRIDGE", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.110, -0.22), "part_ext": 0.044, "y_embed": 0.28, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.048, 0.0), "part_ext": 0.046, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"pelta_phoenix.glb": [
		{"name": "SHIELD DOME", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.130, -0.25), "part_ext": 0.050, "y_embed": 0.18, "hp": 200.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.018, 0.0), "part_ext": 0.052, "y_embed": 0.16, "hp": 190.0, "shield_gen": false},
	],
	"naboo_cruiser.glb": [
		{"name": "SHIELD CORE", "part_kind": "blister_gen", "tint": Color(0.76, 0.80, 0.86), "pos": Vector3(0.0, 0.042, 0.0), "part_ext": 0.044, "y_embed": 0.18, "hp": 180.0, "shield_gen": true},
		{"name": "AFT TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.72, 0.76, 0.82), "pos": Vector3(0.0, 0.027, -0.25), "part_ext": 0.042, "y_embed": 0.18, "hp": 170.0, "shield_gen": false},
	],
	"sith_battlecruiser.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.46, 0.48, 0.52), "pos": Vector3(-0.08, 0.095, -0.18), "part_ext": 0.046, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.46, 0.48, 0.52), "pos": Vector3(0.08, 0.095, -0.18), "part_ext": 0.046, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "DORSAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.42, 0.44, 0.48), "pos": Vector3(0.0, 0.042, 0.12), "part_ext": 0.050, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"sith_destroyer.glb": [
		{"name": "COMMAND BRIDGE", "part_kind": "geodesic_dome", "tint": Color(0.44, 0.46, 0.50), "pos": Vector3(0.0, 0.105, -0.22), "part_ext": 0.048, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "PROW BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.42, 0.44, 0.48), "pos": Vector3(0.0, 0.036, 0.18), "part_ext": 0.048, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"finalizer.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.36, 0.39, 0.44), "pos": Vector3(-0.048, 0.092, -0.26), "part_ext": 0.040, "y_embed": 0.30, "hp": 280.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.36, 0.39, 0.44), "pos": Vector3(0.048, 0.092, -0.26), "part_ext": 0.040, "y_embed": 0.30, "hp": 280.0, "shield_gen": true},
		{"name": "VENTRAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.37, 0.42), "pos": Vector3(0.0, 0.025, 0.08), "part_ext": 0.046, "y_embed": 0.14, "hp": 260.0, "shield_gen": false},
	],
	"supremacy.glb": [
		{"name": "PORT WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.36, 0.40), "pos": Vector3(-0.22, 0.038, 0.02), "part_ext": 0.032, "y_embed": 0.14, "hp": 320.0, "shield_gen": false},
		{"name": "STBD WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.36, 0.40), "pos": Vector3(0.22, 0.038, 0.02), "part_ext": 0.032, "y_embed": 0.14, "hp": 320.0, "shield_gen": false},
		{"name": "CENTRAL SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.38, 0.40, 0.45), "pos": Vector3(0.0, 0.056, -0.08), "part_ext": 0.036, "y_embed": 0.28, "hp": 360.0, "shield_gen": true},
	],
	"supremacy_mega_aaa.glb": [
		{"name": "PORT WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.28, 0.30, 0.34), "pos": Vector3(-0.22, 0.036, 0.02), "part_ext": 0.028, "y_embed": 0.16, "hp": 320.0, "shield_gen": false},
		{"name": "STBD WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.28, 0.30, 0.34), "pos": Vector3(0.22, 0.036, 0.02), "part_ext": 0.028, "y_embed": 0.16, "hp": 320.0, "shield_gen": false},
		{"name": "COMMAND BRIDGE SPIRE", "part_kind": "geodesic_dome", "tint": Color(0.30, 0.32, 0.36), "pos": Vector3(0.0, 0.068, -0.04), "part_ext": 0.032, "y_embed": 0.30, "hp": 380.0, "shield_gen": true},
	],
	"vong_dreadnought.glb": [
		{"name": "DOVIN BASAL NODE A", "part_kind": "blister_gen", "tint": Color(0.46, 0.32, 0.26), "pos": Vector3(-0.10, 0.08, -0.05), "part_ext": 0.048, "y_embed": 0.22, "hp": 260.0, "shield_gen": true},
		{"name": "DOVIN BASAL NODE B", "part_kind": "blister_gen", "tint": Color(0.46, 0.32, 0.26), "pos": Vector3(0.10, 0.08, -0.05), "part_ext": 0.048, "y_embed": 0.22, "hp": 260.0, "shield_gen": true},
		{"name": "PLASMA SPITTER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.52, 0.34, 0.24), "pos": Vector3(0.0, 0.06, 0.22), "part_ext": 0.044, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"vong_worldship.glb": [
		{"name": "WORLD SHIELD CORE A", "part_kind": "blister_gen", "tint": Color(0.48, 0.30, 0.24), "pos": Vector3(-0.16, 0.12, 0.02), "part_ext": 0.052, "y_embed": 0.22, "hp": 340.0, "shield_gen": true},
		{"name": "WORLD SHIELD CORE B", "part_kind": "blister_gen", "tint": Color(0.48, 0.30, 0.24), "pos": Vector3(0.16, 0.12, 0.02), "part_ext": 0.052, "y_embed": 0.22, "hp": 340.0, "shield_gen": true},
	],
	"vong_worldship_aaa.glb": [
		{"name": "DOVIN BASAL CORE A", "part_kind": "blister_gen", "tint": Color(0.34, 0.20, 0.42), "pos": Vector3(-0.18, 0.10, -0.04), "part_ext": 0.048, "y_embed": 0.26, "hp": 340.0, "shield_gen": true},
		{"name": "DOVIN BASAL CORE B", "part_kind": "blister_gen", "tint": Color(0.34, 0.20, 0.42), "pos": Vector3(0.18, 0.10, -0.04), "part_ext": 0.048, "y_embed": 0.26, "hp": 340.0, "shield_gen": true},
	],
	"bblucrehulk.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(-0.34, 0.036, 0.0), "part_ext": 0.054, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(0.34, 0.036, 0.0), "part_ext": 0.054, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "CORE TURRET", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(0.0, 0.11, 0.0), "part_ext": 0.052, "y_embed": 0.16, "hp": 280.0, "shield_gen": false},
	],
	"recusant.glb": [
		{"name": "SENSOR CORE", "part_kind": "geodesic_dome", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.082, -0.18), "part_ext": 0.048, "y_embed": 0.28, "hp": 220.0, "shield_gen": true},
		{"name": "PROW TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.055, 0.24), "part_ext": 0.048, "y_embed": 0.16, "hp": 210.0, "shield_gen": false},
	],
	"isd2_aaa.glb": [
		{"name": "PORT SHIELD DOME", "prefer_top_peak": true, "x_sign": -1.0, "pos": Vector3(-0.048, 0.16, -0.34), "part_ext": 0.048, "hp": 250.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "prefer_top_peak": true, "x_sign": 1.0, "pos": Vector3(0.048, 0.16, -0.34), "part_ext": 0.048, "hp": 250.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.14, -0.32), "part_ext": 0.052, "hp": 340.0, "shield_gen": false},
		{"name": "HEAVY TURBOLASER", "pos": Vector3(0.0, 0.04, 0.08), "part_ext": 0.050, "hp": 240.0, "shield_gen": false},
	],
	"peridea_chimaera_kintsugi_aaa.glb": [
		{"name": "PORT SHIELD DOME", "prefer_top_peak": true, "x_sign": -1.0, "pos": Vector3(-0.048, 0.16, -0.34), "part_ext": 0.048, "hp": 260.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "prefer_top_peak": true, "x_sign": 1.0, "pos": Vector3(0.048, 0.16, -0.34), "part_ext": 0.048, "hp": 260.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.14, -0.32), "part_ext": 0.052, "hp": 360.0, "shield_gen": false},
		{"name": "HEAVY TURBOLASER", "pos": Vector3(0.0, 0.04, 0.08), "part_ext": 0.050, "hp": 250.0, "shield_gen": false},
	],
	"venator_republic.glb": [
		{"name": "PORT BRIDGE", "prefer_top_peak": true, "x_sign": -1.0, "pos": Vector3(-0.042, 0.12, -0.32), "part_ext": 0.048, "hp": 260.0, "shield_gen": true},
		{"name": "STBD BRIDGE", "prefer_top_peak": true, "x_sign": 1.0, "pos": Vector3(0.042, 0.12, -0.32), "part_ext": 0.048, "hp": 260.0, "shield_gen": true},
		{"name": "PORT DBY-827", "pos": Vector3(-0.075, 0.03, 0.02), "part_ext": 0.044, "hp": 220.0, "shield_gen": false},
		{"name": "STBD DBY-827", "pos": Vector3(0.075, 0.03, 0.02), "part_ext": 0.044, "hp": 220.0, "shield_gen": false},
	],
	"arquitens_aaa.glb": [
		{"name": "AFT SHIELD GEN", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.06, -0.25), "part_ext": 0.048, "hp": 210.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "pos": Vector3(0.0, 0.05, 0.0), "part_ext": 0.052, "hp": 200.0, "shield_gen": false},
		{"name": "FWD TURRET", "pos": Vector3(0.0, 0.04, 0.22), "part_ext": 0.050, "hp": 200.0, "shield_gen": false},
	],
	"dreadnaught_cruiser_aaa.glb": [
		{"name": "DORSAL SHIELD GEN", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.08, -0.18), "part_ext": 0.048, "hp": 230.0, "shield_gen": true},
		{"name": "FWD BATTERY", "pos": Vector3(0.0, 0.06, 0.18), "part_ext": 0.048, "hp": 220.0, "shield_gen": false},
	],
	"cr90_aaa.glb": [
		{"name": "COMMS ARRAY", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.05, 0.18), "part_ext": 0.048, "hp": 180.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "pos": Vector3(0.0, 0.04, -0.02), "part_ext": 0.050, "hp": 180.0, "shield_gen": false},
	],
	"nebulon_b.glb": [
		{"name": "FWD SHIELD GEN", "pos": Vector3(0.0, 0.16, 0.25), "part_ext": 0.048, "hp": 200.0, "shield_gen": true},
		{"name": "AFT TURBOLASER", "pos": Vector3(0.0, 0.12, -0.25), "part_ext": 0.046, "hp": 200.0, "shield_gen": false},
	],
}

var display_name: String = "Star Destroyer"
var faction: String = "empire"
var hit_radius: float = 110.0
var hp: float = 6200.0
var max_hp: float = 6200.0
const SUBSYSTEM_HP_SCALE: float = 2.6
var alive: bool = true
var neutral_observer: bool = false
var scripted_cinema: bool = false
var is_ds2_target: bool = false
var auto_free_on_superlaser: bool = true
var defer_collision_bake: bool = false
var shields_up: bool = true
var shields: float = 0.0
var max_shields: float = 0.0
var hardpoints_left: int = 0
var _total_shield_gens: int = 0
var _shield_mat: ShaderMaterial = null
var _shield_mesh: MeshInstance3D = null
var _shield_hull_meshes: Array[MeshInstance3D] = []
var _shield_hit_flash: float = 0.0
var _shield_regen_cd: float = 0.0
var _shield_overlay_active: bool = false
var _emp_t: float = 0.0
var _vfx: SpaceVFX
var _broadside_cd: float = 0.35
var _subsystems: Array[Node3D] = []
var _enemy_targets: Array[Node3D] = []
var _dying: bool = false
var _death_t: float = 0.0
var _death_boom_cd: float = 0.0
var _superlaser_dying: bool = false
var _superlaser_t: float = 0.0
var _superlaser_dur: float = 2.40
var _superlaser_cascade_cd: float = 0.0
var _superlaser_cascade_step: int = 0
var _superlaser_breakup_done: bool = false
var _superlaser_spin_vel: Vector3 = Vector3.ZERO
var _superlaser_drift_vel: Vector3 = Vector3.ZERO
var _superlaser_cloud: Node3D = null
var _extent: float = 400.0
var min_sink_y: float = -99999.0
var gravity_enabled: bool = false
var planet_floor_y: float = -150.0
var planet_is_ocean: bool = false
var planet_is_abyss: bool = false
var ground_height_cb: Callable = Callable()
var _wreck_mode: bool = false
var _wreck_crashed: bool = false
var _wreck_t: float = 0.0
var _fall_vy: float = 0.0
var _wreck_pitch_vel: float = 0.0
var _wreck_roll_vel: float = 0.0
var _wreck_drift_vel: Vector3 = Vector3.ZERO
var _wreck_debris: Array[Dictionary] = []
var _hull_charred: bool = false
var _glb_path: String = ""
var _hull_root: Node3D = null
var _model_root: Node3D = null
var _breach_anchors: Array[Vector3] = []
var _breach_sites: Array[Dictionary] = []
var _subsystem_breaches: Array[Node3D] = []
var _wreck_spawned: bool = false
var _breach_t: float = 0.0
var _last_dmg_frac: float = -1.0
var _spawn_pos: Vector3 = Vector3.ZERO
var _spawn_rot: Vector3 = Vector3.ZERO
var _spawn_saved: bool = false
var _hull_local_aabb: AABB = AABB()
var _hull_slice_aabbs: Array[AABB] = []
var _hull_broad_center: Vector3 = Vector3.ZERO
var _hull_broad_radius: float = 110.0
var _hull_has_colliders: bool = false
var _hull_collider_scan_t: float = 0.0

static func _ensure_breach_resources() -> void:
	if _furnace_shader == null:
		_furnace_shader = Shader.new()
		_furnace_shader.code = BREACH_FURNACE_SHADER
	if _arc_shader == null:
		_arc_shader = Shader.new()
		_arc_shader.code = BREACH_ARC_SHADER
	if _fallback_eng_shader == null:
		_fallback_eng_shader = Shader.new()
		_fallback_eng_shader.code = CAP_FALLBACK_ENGINE_SHADER
	if _hull_shield_shader == null:
		_hull_shield_shader = Shader.new()
		_hull_shield_shader.code = HULL_SHIELD_OVERLAY_SHADER
	if _superlaser_ring_shader == null:
		_superlaser_ring_shader = Shader.new()
		_superlaser_ring_shader.code = SUPERLASER_RING_SHADER
	if _shared_arc_mesh == null:
		_shared_arc_mesh = _build_arc_spark_mesh()
	if _shared_pit_disc_mesh == null:
		_shared_pit_disc_mesh = _build_radial_disc_mesh(24)
	if _shared_ring_disc_mesh == null:
		_shared_ring_disc_mesh = _build_radial_disc_mesh(36)

static func _build_radial_disc_mesh(segs: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var center := Vector3.ZERO
	for i in range(segs):
		var a0: float = float(i) * TAU / float(segs)
		var a1: float = float(i + 1) * TAU / float(segs)
		var p0 := Vector3(cos(a0), 0.0, sin(a0))
		var p1 := Vector3(cos(a1), 0.0, sin(a1))
		st.set_normal(Vector3.UP); st.set_uv(Vector2(0.5, 0.5)); st.add_vertex(center)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(0.5 + cos(a0) * 0.5, 0.5 + sin(a0) * 0.5)); st.add_vertex(p0)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(0.5 + cos(a1) * 0.5, 0.5 + sin(a1) * 0.5)); st.add_vertex(p1)
	return st.commit()

static func _build_arc_spark_mesh() -> ArrayMesh:
	# Multi-fork jagged hairline electrical short-circuit arc ribbons (2 crossed planes per segment)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var forks: Array = [
		[Vector3(0.0, 0.0, 0.0), Vector3(0.18, 0.34, 0.10), Vector3(-0.14, 0.72, 0.24), Vector3(0.26, 1.12, -0.08), Vector3(0.06, 1.48, 0.16)],
		[Vector3(0.0, 0.0, 0.0), Vector3(-0.26, 0.28, -0.18), Vector3(-0.54, 0.62, 0.10), Vector3(-0.32, 0.96, -0.22)],
		[Vector3(0.18, 0.34, 0.10), Vector3(0.52, 0.56, 0.34), Vector3(0.76, 0.88, 0.16)],
	]
	for fork in forks:
		var pts: Array = fork as Array
		var seg_cnt: int = pts.size() - 1
		for si in range(seg_cnt):
			var p0: Vector3 = pts[si] as Vector3
			var p1: Vector3 = pts[si + 1] as Vector3
			var d: Vector3 = (p1 - p0).normalized()
			if d.length_squared() < 0.0001:
				continue
			var ref_v: Vector3 = Vector3.UP if absf(d.y) < 0.92 else Vector3.RIGHT
			var s1: Vector3 = d.cross(ref_v).normalized()
			var s2: Vector3 = d.cross(s1).normalized()
			var w0: float = lerpf(0.085, 0.032, float(si) / float(maxi(1, seg_cnt)))
			var w1: float = lerpf(0.085, 0.025, float(si + 1) / float(maxi(1, seg_cnt)))
			var v0: float = float(si) / float(maxi(1, seg_cnt))
			var v1: float = float(si + 1) / float(maxi(1, seg_cnt))
			for side_v in [s1, s2]:
				var sv: Vector3 = side_v as Vector3
				var n: Vector3 = d.cross(sv).normalized()
				st.set_normal(n); st.set_uv(Vector2(0.0, v0)); st.add_vertex(p0 - sv * w0)
				st.set_normal(n); st.set_uv(Vector2(1.0, v0)); st.add_vertex(p0 + sv * w0)
				st.set_normal(n); st.set_uv(Vector2(1.0, v1)); st.add_vertex(p1 + sv * w1)
				st.set_normal(n); st.set_uv(Vector2(0.0, v0)); st.add_vertex(p0 - sv * w0)
				st.set_normal(n); st.set_uv(Vector2(1.0, v1)); st.add_vertex(p1 + sv * w1)
				st.set_normal(n); st.set_uv(Vector2(0.0, v1)); st.add_vertex(p1 - sv * w1)
	return st.commit()

static func _get_faction_thruster_color(glb_path: String, p_faction: String) -> Color:
	var low: String = glb_path.get_file().to_lower()
	if "executor" in low:
		return Color(1.0, 0.28, 0.09)
	if ("venator" in low) or ("acclamator" in low):
		return Color(0.33, 0.78, 1.0)
	if ("munificent" in low) or ("providence" in low) or ("recusant" in low) or ("lucrehulk" in low) or ("core_ship" in low):
		return Color(0.24, 0.86, 1.0)
	if ("homeone" in low) or ("mc40" in low) or ("cr90" in low) or ("nebulon" in low) or ("hammerhead" in low) or ("gr75" in low) or ("pelta" in low):
		return Color(1.0, 0.60, 0.26)
	if p_faction == "alliance":
		return Color(1.0, 0.60, 0.26)
	return Color(0.40, 0.80, 1.0)

func _attach_fallback_capital_engine_banks() -> void:
	if _model_root == null:
		return
	_ensure_breach_resources()
	var eng_col: Color = _get_faction_thruster_color(_glb_path, faction)
	var ab: AABB = _calc_aabb_in_ancestor(_model_root, _hull_root)
	if ab.size.length_squared() < 1.0:
		return
	var stern_z: float = ab.position.z + 0.5
	var ctr_x: float = ab.get_center().x
	var ctr_y: float = ab.position.y + ab.size.y * 0.42
	var half_w: float = ab.size.x * 0.22
	var r_main: float = clampf(_extent * 0.024, 2.2, 26.0)
	var pts: Array[Vector3] = [
		Vector3(ctr_x - half_w * 0.55, ctr_y, stern_z),
		Vector3(ctr_x, ctr_y, stern_z),
		Vector3(ctr_x + half_w * 0.55, ctr_y, stern_z),
	]
	var low: String = _glb_path.get_file().to_lower()
	if "executor" in low:
		pts = []
		for i in range(-3, 4):
			pts.append(Vector3(ctr_x + float(i) * half_w * 0.26, ctr_y, stern_z + absf(float(i)) * _extent * 0.02))
		r_main = clampf(_extent * 0.011, 2.5, 18.0)

	var disc_mat := ShaderMaterial.new()
	disc_mat.shader = _fallback_eng_shader
	disc_mat.set_shader_parameter("eng_col", eng_col)
	disc_mat.set_shader_parameter("gain", 2.8)

	var eng_root := Node3D.new()
	eng_root.name = "CapitalEngineBanks"
	_model_root.add_child(eng_root)
	var qm := QuadMesh.new()
	qm.size = Vector2(r_main * 2.0, r_main * 2.0)
	for pt in pts:
		var disc := MeshInstance3D.new()
		disc.mesh = qm
		disc.material_override = disc_mat
		disc.position = pt
		disc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		eng_root.add_child(disc)

func _compute_breach_anchors() -> void:
	_breach_anchors.clear()
	if _model_root == null or _hull_root == null:
		return
	var ab: AABB = _calc_aabb_in_ancestor(_model_root, _hull_root)
	if ab.size.length_squared() < 1.0:
		return
	var fracs: Array[Vector3] = [
		Vector3(-0.22, 0.42, 0.10),
		Vector3(0.24, 0.36, -0.14),
		Vector3(0.05, 0.45, 0.24),
		Vector3(-0.28, 0.26, -0.22),
		Vector3(0.26, 0.28, 0.06),
		Vector3(-0.12, 0.46, -0.26),
	]
	var ctr: Vector3 = ab.get_center()
	for f in fracs:
		_breach_anchors.append(Vector3(
			ctr.x + ab.size.x * f.x,
			ctr.y + ab.size.y * f.y,
			ctr.z + ab.size.z * f.z
		))

func _update_progressive_damage_sites() -> void:
	if _hull_root == null or _breach_anchors.is_empty():
		return
	var hp_frac: float = clampf(hp / maxf(1.0, max_hp), 0.0, 1.0)
	var max_sites: int = 4 if SquadronState.is_mobile_mode() else 6
	var want_sites: int = 0
	if hp_frac < 0.40:
		want_sites = mini(max_sites, _breach_anchors.size())
	elif hp_frac < 0.70:
		want_sites = mini(2, _breach_anchors.size())
	while _breach_sites.size() < want_sites:
		var idx: int = _breach_sites.size()
		_spawn_hull_breach_site(_breach_anchors[idx], idx)

func _spawn_hull_breach_site(local_pos: Vector3, idx: int) -> void:
	_ensure_breach_resources()
	var site_root := Node3D.new()
	site_root.name = "HullBattleBreach_%d" % idx
	site_root.position = local_pos
	_hull_root.add_child(site_root)

	var sc: float = clampf(_extent * 0.042, 6.0, 26.0)

	# Pulsing molten orange furnace glow at hull breach point
	var f_mat := ShaderMaterial.new()
	f_mat.shader = _furnace_shader
	f_mat.set_shader_parameter("pulse_t", 0.0)
	f_mat.set_shader_parameter("seed", float(idx) * 2.71 + 0.5)
	f_mat.set_shader_parameter("gain", 3.6)
	f_mat.set_shader_parameter("billboard", 1.0)
	var f_node := MeshInstance3D.new()
	var f_quad := QuadMesh.new()
	f_quad.size = Vector2(sc * 1.45, sc * 1.45)
	f_node.mesh = f_quad
	f_node.position = Vector3(0.0, sc * 0.14, 0.0)
	f_node.material_override = f_mat
	f_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	site_root.add_child(f_node)

	# Intermittent 120ms blue-white electrical short-circuit arc sparks
	var arc_mat := ShaderMaterial.new()
	arc_mat.shader = _arc_shader
	arc_mat.set_shader_parameter("intensity", 0.0)
	var arc_node := MeshInstance3D.new()
	arc_node.mesh = _shared_arc_mesh
	arc_node.scale = Vector3.ONE * sc * 0.85
	arc_node.material_override = arc_mat
	arc_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	arc_node.visible = false
	site_root.add_child(arc_node)

	# 3 staggered overlapping feathered volumetric smoke & ember puffs (zero bead stacks!)
	var smoke_nodes: Array[MeshInstance3D] = []
	var smoke_mats: Array[ShaderMaterial] = []
	if _vfx != null:
		_vfx._ensure_vfx_textures()
		var soot_sh: Shader = _vfx._soot_shader
		var puff_t: Texture2D = _vfx._puff_tex
		if soot_sh != null:
			for si in range(3):
				var sn := MeshInstance3D.new()
				sn.mesh = _vfx._quad_mesh
				sn.scale = Vector3.ONE * sc * 1.8
				var smat := ShaderMaterial.new()
				smat.shader = soot_sh
				if puff_t != null:
					smat.set_shader_parameter("puff_tex", puff_t)
				smat.set_shader_parameter("ember_col", Color(1.0, 0.44, 0.09))
				smat.set_shader_parameter("ember_amt", 0.45)
				smat.set_shader_parameter("opacity", 0.0)
				sn.material_override = smat
				sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				site_root.add_child(sn)
				smoke_nodes.append(sn)
				smoke_mats.append(smat)

	var wind_dir := Vector3(randf_range(-0.35, 0.35), 1.0, randf_range(-0.55, -0.15)).normalized()
	_breach_sites.append({
		"root": site_root,
		"sc": sc,
		"furnace_mat": f_mat,
		"arc_node": arc_node,
		"arc_mat": arc_mat,
		"arc_cd": randf_range(0.6, 2.4),
		"arc_t": 0.0,
		"smoke_nodes": smoke_nodes,
		"smoke_mats": smoke_mats,
		"wind_dir": wind_dir,
		"phase_off": float(idx) * 0.27,
	})

func _update_breach_sites(delta: float) -> void:
	if _breach_sites.is_empty():
		return
	_breach_t += delta
	for bs in _breach_sites:
		var sc: float = float(bs["sc"])
		var f_mat: ShaderMaterial = bs["furnace_mat"] as ShaderMaterial
		f_mat.set_shader_parameter("pulse_t", _breach_t)

		# Intermittent 120ms blue-white electrical short-circuit arc sparks
		var arc_n: MeshInstance3D = bs["arc_node"] as MeshInstance3D
		var arc_m: ShaderMaterial = bs["arc_mat"] as ShaderMaterial
		var arc_t: float = float(bs["arc_t"])
		if arc_t > 0.0:
			arc_t -= delta
			bs["arc_t"] = arc_t
			if arc_t <= 0.0:
				arc_n.visible = false
				arc_m.set_shader_parameter("intensity", 0.0)
			else:
				var arc_u: float = clampf(arc_t / 0.12, 0.0, 1.0)
				arc_n.rotation.y += delta * 18.0
				arc_m.set_shader_parameter("intensity", sin(arc_u * PI) * randf_range(0.85, 1.35))
		else:
			var arc_cd: float = float(bs["arc_cd"]) - delta
			if arc_cd <= 0.0:
				bs["arc_cd"] = randf_range(1.4, 3.6)
				bs["arc_t"] = 0.12
				arc_n.visible = true
				arc_n.rotation = Vector3(randf_range(-0.4, 0.4), randf() * TAU, randf_range(-0.4, 0.4))
				arc_n.scale = Vector3.ONE * sc * randf_range(0.75, 1.25)
				arc_m.set_shader_parameter("intensity", 1.2)
			else:
				bs["arc_cd"] = arc_cd

		# Overlapping drifting volumetric soot & ember puffs
		var snodes: Array = bs["smoke_nodes"]
		var smats: Array = bs["smoke_mats"]
		var wdir: Vector3 = bs["wind_dir"] as Vector3
		var poff: float = float(bs["phase_off"])
		var cnt: int = snodes.size()
		for si in range(cnt):
			var ph: float = fposmod(_breach_t * 0.28 + poff + float(si) / float(maxi(1, cnt)), 1.0)
			var sn: MeshInstance3D = snodes[si] as MeshInstance3D
			var sm: ShaderMaterial = smats[si] as ShaderMaterial
			var rise: float = lerpf(sc * 0.18, sc * 3.2, ph)
			var shear: float = ph * ph * sc * 1.45
			sn.position = Vector3(wdir.x * shear, rise, wdir.z * shear)
			sn.scale = Vector3.ONE * sc * lerpf(1.35, 3.35, ph)
			sm.set_shader_parameter("opacity", sin(ph * PI) * 0.72)
			sm.set_shader_parameter("ember_amt", pow(1.0 - ph, 1.65) * 0.62)

func _sync_hull_damage_shader() -> void:
	if _model_root == null or not ShipCatalog.has_method("set_hull_damage_frac"):
		return
	var frac: float = clampf(1.0 - hp / maxf(1.0, max_hp), 0.0, 1.0)
	if absf(frac - _last_dmg_frac) >= 0.015:
		_last_dmg_frac = frac
		ShipCatalog.call("set_hull_damage_frac", _model_root, frac)

func setup(p_name: String, glb: String, p_faction: String, extent: float, p_vfx: SpaceVFX, rot_y_deg: float = 0.0, custom_subsystems: Array = []) -> void:
	display_name = p_name
	faction = p_faction
	_vfx = p_vfx
	_extent = extent
	_glb_path = glb
	hit_radius = extent * 0.28
	max_hp = maxf(6200.0, extent * 16.5)
	hp = max_hp
	_last_dmg_frac = -1.0

	# Rotate HullRoot (not model) so normalized GLB coordinates match model space 1-to-1.
	_hull_root = Node3D.new()
	_hull_root.name = "HullRoot"
	_hull_root.rotation_degrees.y = rot_y_deg
	add_child(_hull_root)

	_model_root = ShipCatalog.instantiate_glb(glb, extent, 0.0, false)
	ShipCatalog.set_landing_gear_state(_model_root, 0.0)
	_hull_root.add_child(_model_root)

	if ShipCatalog.has_method("attach_capital_engine_glows"):
		ShipCatalog.call("attach_capital_engine_glows", _model_root, _glb_path, _extent, faction)
	else:
		_attach_fallback_capital_engine_banks()

	# Configure planetary gravity plunge physics automatically on atmospheric theaters
	var th_grav: Dictionary = ShipCatalog.get_theater(SquadronState.selected_map_id)
	var tid_grav: String = str(th_grav.get("id", "")).to_lower()
	var is_orb_grav: bool = bool(th_grav.get("orbital", false))
	if not is_orb_grav and (position.y < 1150.0 or tid_grav != "scarif"):
		gravity_enabled = true
		planet_is_ocean = tid_grav in ["mon_cala", "kamino", "narkina_5", "scarif"]
		planet_is_abyss = tid_grav in ["bespin_sunset", "bespin_day", "cato_neimoidia", "sinta_glacier"]
		if tid_grav == "mon_cala" or tid_grav == "kamino":
			planet_floor_y = -175.0
		elif tid_grav == "narkina_5":
			planet_floor_y = -148.0
		elif planet_is_abyss:
			planet_floor_y = -680.0
		else:
			planet_floor_y = -145.0
	else:
		gravity_enabled = false

	# Build & register subsystems BEFORE self so laser/torpedo hits on shield domes are never swallowed by hull radius
	_build_subsystems(custom_subsystems)
	if _vfx != null:
		_vfx.register_target(self)

	_total_shield_gens = get_shield_gens_alive()
	if _total_shield_gens > 0:
		max_shields = maxf(2350.0, extent * 6.8)
		shields = max_shields
		shields_up = true
	else:
		max_shields = 0.0
		shields = 0.0
		shields_up = false
	_setup_hull_shield_overlay()

	_compute_breach_anchors()
	_build_hull_hit_envelope()
	_sync_hull_damage_shader()
	if not defer_collision_bake:
		var baked_cols := CollisionBaker.attach_mesh_colliders(self, 2, true, 4.0)
		_hull_has_colliders = not baked_cols.is_empty()

func set_colliders_enabled(enabled: bool) -> void:
	CollisionBaker.set_colliders_enabled(self, enabled)

func set_enemy_targets(pool: Array[Node3D]) -> void:
	_enemy_targets = pool

func get_collision_radius() -> float:
	return _extent * 0.24

func get_hull_broadphase_radius() -> float:
	return maxf(hit_radius, _hull_broad_radius)

func get_hull_broadphase_center() -> Vector3:
	if _hull_root != null and is_instance_valid(_hull_root):
		if _hull_root.is_inside_tree():
			return _hull_root.global_transform * _hull_broad_center
		return position + _hull_root.transform * _hull_broad_center
	return global_position if is_inside_tree() else position

func _build_hull_hit_envelope() -> void:
	_hull_slice_aabbs.clear()
	_hull_local_aabb = AABB()
	if _model_root == null or _hull_root == null:
		_hull_broad_center = Vector3.ZERO
		_hull_broad_radius = hit_radius
		return
	var hull_ab: AABB = _calc_aabb_in_ancestor(_model_root, _hull_root)
	if hull_ab.size.length_squared() < 1.0:
		_hull_broad_center = Vector3.ZERO
		_hull_broad_radius = hit_radius
		return
	_hull_local_aabb = hull_ab
	_hull_broad_center = hull_ab.get_center()
	_hull_broad_radius = hull_ab.size.length() * 0.5 + 8.0

	# Partition real mesh vertices into 10 slices along the ship's longest horizontal axis
	# so tapered wedges (ISD/Venator/Executor) & rings (Lucrehulk/Shield Gate) reject empty air accurately!
	var slice_cnt: int = 10
	var axis_is_z: bool = hull_ab.size.z >= hull_ab.size.x
	var axis_min: float = hull_ab.position.z if axis_is_z else hull_ab.position.x
	var axis_span: float = maxf(1.0, hull_ab.size.z if axis_is_z else hull_ab.size.x)
	var slice_has: Array[bool] = []
	var slice_boxes: Array[AABB] = []
	slice_has.resize(slice_cnt)
	slice_boxes.resize(slice_cnt)
	for si in range(slice_cnt):
		slice_has[si] = false
		slice_boxes[si] = AABB()

	var stk: Array[Node] = [_model_root]
	var mesh_list: Array[MeshInstance3D] = []
	var total_verts: int = 0
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		var nlow: String = String(cur.name).to_lower()
		if ("engineglow" in nlow) or ("enginebank" in nlow) or ("plume" in nlow) or ("breach" in nlow):
			continue
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null and not CollisionBaker.is_non_solid_mesh(mi):
				mesh_list.append(mi)
				for s in range(mi.mesh.get_surface_count()):
					var arrs := mi.mesh.surface_get_arrays(s)
					if arrs.size() > Mesh.ARRAY_VERTEX and arrs[Mesh.ARRAY_VERTEX] is PackedVector3Array:
						total_verts += (arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()
		for ch in cur.get_children():
			stk.append(ch)

	var stride: int = maxi(1, int(ceil(float(total_verts) / 10000.0)))
	for mi in mesh_list:
		var xf := _transform_to_ancestor(mi, _hull_root)
		for s in range(mi.mesh.get_surface_count()):
			var arrs := mi.mesh.surface_get_arrays(s)
			if arrs.size() <= Mesh.ARRAY_VERTEX or not (arrs[Mesh.ARRAY_VERTEX] is PackedVector3Array):
				continue
			var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
			var vc: int = verts.size()
			var vi: int = 0
			while vi < vc:
				var p_loc: Vector3 = xf * verts[vi]
				var ax_v: float = p_loc.z if axis_is_z else p_loc.x
				var bi: int = clampi(int(floorf(((ax_v - axis_min) / axis_span) * float(slice_cnt))), 0, slice_cnt - 1)
				if not slice_has[bi]:
					slice_boxes[bi] = AABB(p_loc, Vector3.ZERO)
					slice_has[bi] = true
				else:
					slice_boxes[bi] = slice_boxes[bi].expand(p_loc)
				vi += stride

	for si in range(slice_cnt):
		if slice_has[si]:
			var sb: AABB = slice_boxes[si]
			# Ensure minimum non-degenerate thickness along thin plates
			var min_pad := Vector3(1.5, 1.5, 1.5)
			_hull_slice_aabbs.append(AABB(sb.position - min_pad, sb.size + min_pad * 2.0))
	if _hull_slice_aabbs.is_empty():
		_hull_slice_aabbs.append(hull_ab)

func _check_hull_colliders_ready() -> bool:
	if _hull_has_colliders:
		return true
	if _model_root == null or not is_instance_valid(_model_root):
		return false
	var now_s: float = float(Time.get_ticks_msec()) * 0.001
	if now_s - _hull_collider_scan_t < 0.45:
		return false
	_hull_collider_scan_t = now_s
	var stk: Array[Node] = [_model_root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is CollisionObject3D:
			var co := cur as CollisionObject3D
			if (co.collision_layer & 2) != 0:
				_hull_has_colliders = true
				return true
		for ch in cur.get_children():
			stk.append(ch)
	return false

static func _intersect_segment_aabb(p0: Vector3, p1: Vector3, ab: AABB) -> Dictionary:
	var d: Vector3 = p1 - p0
	var bmin: Vector3 = ab.position
	var bmax: Vector3 = ab.position + ab.size
	var tmin: float = 0.0
	var tmax: float = 1.0
	var hit_n := Vector3.UP
	for ax in range(3):
		var o_v: float = p0[ax]
		var d_v: float = d[ax]
		var mn: float = bmin[ax]
		var mx: float = bmax[ax]
		if absf(d_v) < 1.0e-6:
			if o_v < mn or o_v > mx:
				return {"hit": false}
		else:
			var inv_d: float = 1.0 / d_v
			var t1: float = (mn - o_v) * inv_d
			var t2: float = (mx - o_v) * inv_d
			var n_sign: float = -1.0
			if t1 > t2:
				var tmp: float = t1
				t1 = t2
				t2 = tmp
				n_sign = 1.0
			if t1 > tmin:
				tmin = t1
				hit_n = Vector3.ZERO
				hit_n[ax] = n_sign
			tmax = minf(tmax, t2)
			if tmin > tmax:
				return {"hit": false}
	if tmin < 0.0 or tmin > 1.0:
		return {"hit": false}
	return {"hit": true, "t": tmin, "pos": p0 + d * tmin, "normal": hit_n}

func _raycast_hull_physics_single(space: PhysicsDirectSpaceState3D, a: Vector3, b: Vector3) -> Dictionary:
	var q := PhysicsRayQueryParameters3D.create(a, b, 2)
	q.collide_with_areas = false
	q.collide_with_bodies = true
	q.hit_from_inside = false
	var res: Dictionary = space.intersect_ray(q)
	if res.is_empty():
		return {}
	var col_v: Variant = res.get("collider", null)
	if col_v is Node:
		var cn: Node = col_v as Node
		if cn == self or self.is_ancestor_of(cn):
			return res
	return {}

func raycast_hull_hit(p0: Vector3, p1: Vector3, extra_rad: float = 0.0) -> Dictionary:
	# Stage 1: Cheap broadphase sphere rejection around the actual hull AABB center.
	var bc: Vector3 = get_hull_broadphase_center()
	var br: float = get_hull_broadphase_radius() + maxf(0.0, extra_rad)
	var seg: Vector3 = p1 - p0
	var sl2: float = seg.length_squared()
	var c_pt: Vector3 = p0
	if sl2 > 0.0001:
		var t_seg: float = clampf((bc - p0).dot(seg) / sl2, 0.0, 1.0)
		c_pt = p0 + seg * t_seg
	if c_pt.distance_squared_to(bc) > br * br:
		return {"hit": false}

	# Stage 2: Exact 3D trimesh physics raycast against baked layer-2 hull colliders.
	# Prevents laser bolts / torpedoes from exploding in empty space around wedges, rings & decks!
	if is_inside_tree() and _check_hull_colliders_ready():
		var w3d := get_world_3d()
		if w3d != null and w3d.direct_space_state != null:
			var space := w3d.direct_space_state
			var res: Dictionary = _raycast_hull_physics_single(space, p0, p1)
			if not res.is_empty():
				return {"hit": true, "pos": res["position"], "normal": res.get("normal", Vector3.UP)}
			if extra_rad >= 2.0 and sl2 > 0.0001:
				var f_dir: Vector3 = seg.normalized()
				var ref_u: Vector3 = Vector3.UP if absf(f_dir.y) < 0.92 else Vector3.RIGHT
				var side_a: Vector3 = f_dir.cross(ref_u).normalized() * minf(extra_rad, 3.0)
				var side_b: Vector3 = f_dir.cross(side_a).normalized() * minf(extra_rad, 3.0)
				for off_v in [side_a, -side_a, side_b, -side_b]:
					var ov: Vector3 = off_v as Vector3
					var r2: Dictionary = _raycast_hull_physics_single(space, p0 + ov, p1 + ov)
					if not r2.is_empty():
						return {"hit": true, "pos": r2["position"], "normal": r2.get("normal", Vector3.UP)}
			return {"hit": false}

	# Stage 3: Tight 10-slice vertex-fitted local OBB fallback (headless tests / pre-bake frames).
	if _hull_root == null or not is_instance_valid(_hull_root) or _hull_slice_aabbs.is_empty():
		return {"hit": false}
	var h_xf: Transform3D = _hull_root.global_transform if _hull_root.is_inside_tree() else (Transform3D(Basis.IDENTITY, position) * _hull_root.transform)
	var inv_xf: Transform3D = h_xf.affine_inverse()
	var lp0: Vector3 = inv_xf * p0
	var lp1: Vector3 = inv_xf * p1
	var pad: float = clampf(extra_rad, 0.0, 3.5)
	var pad_v := Vector3(pad, pad, pad)
	var best_t: float = 2.0
	var best_lp: Vector3 = Vector3.ZERO
	var best_ln: Vector3 = Vector3.UP
	for sab in _hull_slice_aabbs:
		var test_ab := AABB(sab.position - pad_v, sab.size + pad_v * 2.0)
		var r_ab: Dictionary = _intersect_segment_aabb(lp0, lp1, test_ab)
		if bool(r_ab.get("hit", false)):
			var th: float = float(r_ab["t"])
			if th < best_t:
				best_t = th
				best_lp = r_ab["pos"] as Vector3
				best_ln = r_ab["normal"] as Vector3
	if best_t <= 1.0:
		var w_pos: Vector3 = h_xf * best_lp
		var w_nrm: Vector3 = (h_xf.basis * best_ln).normalized()
		return {"hit": true, "pos": w_pos, "normal": w_nrm}
	return {"hit": false}

func get_alive_subsystems() -> Array[Node3D]:
	var out: Array[Node3D] = []
	for s in _subsystems:
		if is_instance_valid(s) and bool(s.get("alive")):
			out.append(s)
	return out

func get_shield_gens_alive() -> int:
	var n := 0
	for s in _subsystems:
		if is_instance_valid(s) and bool(s.get("alive")) and bool(s.get("is_shield_gen")):
			n += 1
	return n

func _calc_aabb_in_ancestor(target: Node3D, ancestor: Node3D) -> AABB:
	var res := AABB()
	var has_any := false
	var stack: Array[Node] = [target]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma := mi.mesh.get_aabb()
				var xf := _transform_to_ancestor(mi, ancestor)
				for ci in range(8):
					var pt := xf * ma.get_endpoint(ci)
					if not has_any:
						res = AABB(pt, Vector3.ZERO)
						has_any = true
					else:
						res = res.expand(pt)
		for ch in cur.get_children():
			stack.append(ch)
	return res

func _transform_to_ancestor(node: Node3D, ancestor: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf

func _tint_part_recursive(node: Node, tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_color = tint
					dup.metallic = maxf(dup.metallic, 0.36)
					dup.roughness = maxf(dup.roughness, 0.56)
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_tint_part_recursive(ch, tint)

func _make_part_material(tint: Color) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = tint
	m.metallic = 0.42
	m.roughness = 0.58
	var alb := ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_albedo.jpg")
	var nrm := ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_normal.jpg")
	if alb != null:
		m.albedo_texture = alb
	if nrm != null:
		m.normal_enabled = true
		m.normal_texture = nrm
		m.normal_scale = 0.85
	m.uv1_triplanar = true
	m.uv1_scale = Vector3(1.5, 1.5, 1.5)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m

func _make_geodesic_shield_dome(ext: float, tint: Color) -> Node3D:
	# Faceted ISD-72x geodesic shield dome seated on a compact steel tripod neck.
	var root := Node3D.new()
	var hull_mat := _make_part_material(tint)
	var neck_mat := _make_part_material(tint.darkened(0.28))

	var base := MeshInstance3D.new()
	var bm := CylinderMesh.new()
	bm.top_radius = ext * 0.24
	bm.bottom_radius = ext * 0.34
	bm.height = ext * 0.26
	bm.radial_segments = 24
	base.mesh = bm
	base.position.y = -ext * 0.14
	base.material_override = neck_mat
	root.add_child(base)

	var neck := MeshInstance3D.new()
	var nm := CylinderMesh.new()
	nm.top_radius = ext * 0.18
	nm.bottom_radius = ext * 0.22
	nm.height = ext * 0.24
	nm.radial_segments = 24
	neck.mesh = nm
	neck.position.y = ext * 0.04
	neck.material_override = neck_mat
	root.add_child(neck)

	var dome := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = ext * 0.36
	sm.height = ext * 0.68
	sm.radial_segments = 24
	sm.rings = 12
	dome.mesh = sm
	dome.position.y = ext * 0.28
	dome.material_override = hull_mat
	root.add_child(dome)

	var collar := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = ext * 0.38
	cm.bottom_radius = ext * 0.38
	cm.height = ext * 0.07
	cm.radial_segments = 24
	collar.mesh = cm
	collar.position.y = ext * 0.28
	collar.material_override = neck_mat
	root.add_child(collar)

	return root

func _make_hull_blister(ext: float, tint: Color) -> Node3D:
	# Sleek low-profile Mon Calamari / Rebel / CIS dorsal shield generator blister.
	var root := Node3D.new()
	var hull_mat := _make_part_material(tint)
	var trim_mat := _make_part_material(tint.darkened(0.24))

	var skirt := MeshInstance3D.new()
	var sk := CylinderMesh.new()
	sk.top_radius = ext * 0.44
	sk.bottom_radius = ext * 0.56
	sk.height = ext * 0.18
	sk.radial_segments = 24
	skirt.mesh = sk
	skirt.scale = Vector3(0.86, 1.0, 1.24)
	skirt.position.y = -ext * 0.06
	skirt.material_override = trim_mat
	root.add_child(skirt)

	var dome := MeshInstance3D.new()
	var dm := SphereMesh.new()
	dm.radius = ext * 0.42
	dm.height = ext * 0.36
	dm.is_hemisphere = true
	dm.radial_segments = 24
	dm.rings = 12
	dome.mesh = dm
	dome.scale = Vector3(0.86, 0.72, 1.24)
	dome.position.y = ext * 0.02
	dome.material_override = hull_mat
	root.add_child(dome)

	var vane := MeshInstance3D.new()
	var vm := BoxMesh.new()
	vm.size = Vector3(ext * 0.14, ext * 0.08, ext * 0.68)
	vane.mesh = vm
	vane.position.y = ext * 0.16
	vane.material_override = trim_mat
	root.add_child(vane)

	return root

func _collect_hull_surface_vertices() -> PackedVector3Array:
	var out := PackedVector3Array()
	if _model_root == null or _hull_root == null:
		return out
	var stack: Array[Node] = [_model_root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		var nlow: String = cur.name.to_lower()
		if ("engineglow" in nlow) or ("enginebank" in nlow) or ("plume" in nlow):
			continue
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				var xf: Transform3D = _transform_to_ancestor(mi, _hull_root)
				for s in range(mi.mesh.get_surface_count()):
					var arrs: Array = mi.mesh.surface_get_arrays(s)
					if arrs.size() > Mesh.ARRAY_VERTEX and arrs[Mesh.ARRAY_VERTEX] is PackedVector3Array:
						var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
						var vc: int = verts.size()
						var step: int = maxi(1, vc / 650)
						var vi: int = 0
						while vi < vc:
							out.append(xf * verts[vi])
							vi += step
		for ch in cur.get_children():
			stack.append(ch)
	return out

func _snap_hardpoint_to_hull_surface(verts: PackedVector3Array, ab: AABB, norm_p: Vector3, prefer_top_peak: bool, x_sign: float) -> Vector3:
	if verts.is_empty() or ab.size.length_squared() < 1.0:
		return norm_p * _extent
	var ctr: Vector3 = ab.get_center()
	var sz: Vector3 = ab.size
	if prefer_top_peak:
		var max_y: float = ab.position.y + sz.y
		var y_band: float = max_y - maxf(sz.y * 0.16, 4.0)
		var best_sum := Vector3.ZERO
		var best_cnt: int = 0
		var best_top_y: float = -1e18
		var best_top_pt := ctr + Vector3(0.0, sz.y * 0.45, 0.0)
		for v in verts:
			if v.y < y_band:
				continue
			if x_sign < -0.5 and v.x > ctr.x - sz.x * 0.012:
				continue
			if x_sign > 0.5 and v.x < ctr.x + sz.x * 0.012:
				continue
			if absf(x_sign) <= 0.5 and absf(v.x - ctr.x) > sz.x * 0.10:
				continue
			if v.y > best_top_y:
				best_top_y = v.y
				best_top_pt = v
		if best_top_y > -1e17:
			var rad2: float = pow(maxf(sz.x * 0.06, 6.0), 2.0)
			for v in verts:
				if v.y >= best_top_y - maxf(sz.y * 0.06, 3.0) and v.distance_squared_to(best_top_pt) <= rad2:
					best_sum += v
					best_cnt += 1
			if best_cnt > 0:
				return best_sum / float(best_cnt)
			return best_top_pt

	# General dorsal hull snap: find highest real hull vertex near target (x, z) column
	var target: Vector3 = norm_p * _extent
	target.x = clampf(target.x, ab.position.x + sz.x * 0.08, ab.position.x + sz.x * 0.92)
	target.z = clampf(target.z, ab.position.z + sz.z * 0.08, ab.position.z + sz.z * 0.92)
	var col_r2: float = pow(maxf(_extent * 0.095, 14.0), 2.0)
	var top_y: float = -1e18
	var top_pt := target
	for v in verts:
		var dx: float = v.x - target.x
		var dz: float = v.z - target.z
		if dx * dx + dz * dz <= col_r2 and v.y > top_y:
			top_y = v.y
			top_pt = v
	if top_y > -1e17:
		return top_pt
	# Fallback: nearest actual vertex on the hull mesh (guaranteed flush on model!)
	var best_d2: float = 1e24
	var nearest_pt := ctr
	for v in verts:
		var d2: float = v.distance_squared_to(target)
		if d2 < best_d2:
			best_d2 = d2
			nearest_pt = v
	return nearest_pt

func _build_subsystems(custom_list: Array) -> void:
	var defs: Array = custom_list
	if defs.is_empty():
		var key: String = _glb_path.get_file().to_lower()
		if CAPITAL_HARDPOINTS.has(key):
			defs = CAPITAL_HARDPOINTS[key]
		else:
			defs = [
				{"name": "SHIELD GEN", "prefer_top_peak": true, "x_sign": 0.0, "pos": Vector3(0.0, 0.08, -0.22), "part_ext": 0.048, "hp": 220.0, "shield_gen": true},
				{"name": "DORSAL BATTERY", "pos": Vector3(0.0, 0.05, 0.12), "part_ext": 0.048, "hp": 220.0, "shield_gen": false},
			]

	var hull_ab: AABB = _calc_aabb_in_ancestor(_model_root, _hull_root) if _model_root != null else AABB()
	var hull_verts: PackedVector3Array = PackedVector3Array()
	var verts_loaded: bool = false

	for d in defs:
		var node := _CapitalSubsystem.new()
		node.parent_cap = self
		node.vfx = _vfx
		node.display_name = str(d.get("name", "SUBSYSTEM"))
		node.faction = faction
		node.hp = float(d.get("hp", 220.0)) * SUBSYSTEM_HP_SCALE
		node.max_hp = node.hp
		node.is_shield_gen = bool(d.get("shield_gen", false))
		node.is_critical_weakpoint = bool(d.get("critical_weakpoint", false))
		var bound_real := false

		# Mode A: Bind directly to a real split sub-mesh inside the capital ship GLB.
		if d.has("mesh_node") and _model_root != null:
			var mn: String = str(d["mesh_node"])
			var found := _model_root.find_child(mn, true, false) as Node3D
			if found != null:
				var ab := _calc_aabb_in_ancestor(found, _hull_root)
				if ab.size.length_squared() > 0.0001:
					node.position = ab.get_center()
					node.hit_radius = clampf(ab.size.length() * 0.65, 18.0, _extent * 0.13)
					node.wreck_scale = clampf(minf(ab.size.x, ab.size.z) * 0.56, 6.0, _extent * 0.065)
					node.target_meshes.append(found)
					bound_real = true

		# Mode B (Game-Wide Integrated Hardpoint): Bind flush to the ship's real hull geometry!
		# ZERO floating procedural domes, blisters, or external turrets overlaid on top of models.
		if not bound_real:
			if not verts_loaded:
				hull_verts = _collect_hull_surface_vertices()
				verts_loaded = true
			var p_ext_frac: float = float(d.get("part_ext", 0.048))
			var p_ext: float = _extent * p_ext_frac
			var norm_p: Vector3 = d.get("pos", Vector3.ZERO)
			var prefer_peak: bool = bool(d.get("prefer_top_peak", false))
			var x_sgn: float = float(d.get("x_sign", 0.0))
			if not prefer_peak and str(d.get("part_kind", "")) == "geodesic_dome":
				prefer_peak = true
				if norm_p.x < -0.005:
					x_sgn = -1.0
				elif norm_p.x > 0.005:
					x_sgn = 1.0
			node.position = _snap_hardpoint_to_hull_surface(hull_verts, hull_ab, norm_p, prefer_peak, x_sgn)
			node.hit_radius = clampf(p_ext * 0.92, 16.0, _extent * 0.11)
			node.wreck_scale = clampf(p_ext * 0.58, 5.0, _extent * 0.06)
			# Flush integrated hardpoint anchor (zero external floating mesh overlaid on model;
			# keeps target_meshes contract valid for destruction/respawn & hull breach VFX).
			var anchor := Node3D.new()
			anchor.name = "IntegratedHullHardpoint"
			node.add_child(anchor)
			node.target_meshes.append(anchor)
			bound_real = true

		_hull_root.add_child(node)
		_subsystems.append(node)
		if _vfx != null:
			_vfx.register_target(node)
	hardpoints_left = _subsystems.size()

func _get_hull_shield_color() -> Color:
	var low_p: String = _glb_path.get_file().to_lower()
	var low_n: String = display_name.to_lower()
	if ("sith_" in low_p) or ("xyston" in low_n) or ("supremacy" in low_p):
		return Color(1.0, 0.32, 0.16)
	if ("vong_" in low_p):
		return Color(0.96, 0.44, 0.18)
	if faction == "alliance":
		return Color(0.28, 0.80, 1.0)
	return Color(0.22, 0.72, 1.0)

func _is_shield_gen_mesh(node: Node) -> bool:
	for s in _subsystems:
		if not is_instance_valid(s):
			continue
		if not bool(s.get("is_shield_gen")):
			continue
		var tms: Array = s.get("target_meshes") as Array
		for tm in tms:
			if tm == node or (tm is Node and (tm as Node).is_ancestor_of(node)):
				return true
	return false

func _setup_hull_shield_overlay() -> void:
	_ensure_breach_resources()
	_shield_hull_meshes.clear()
	_shield_mesh = null
	if _model_root == null:
		return
	var stk: Array[Node] = [_model_root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		var nlow: String = cur.name.to_lower()
		if ("engineglow" in nlow) or ("enginebank" in nlow) or ("turbinestator" in nlow) or ("plume" in nlow) or ("breach" in nlow):
			continue
		if _is_shield_gen_mesh(cur):
			continue
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				var skip_fx: bool = false
				for s in range(mi.mesh.get_surface_count()):
					var m: Material = mi.get_active_material(s)
					if m is StandardMaterial3D:
						var sm: StandardMaterial3D = m as StandardMaterial3D
						if sm.blend_mode == BaseMaterial3D.BLEND_MODE_ADD or sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
							skip_fx = true
							break
				if not skip_fx:
					_shield_hull_meshes.append(mi)
		for ch in cur.get_children():
			stk.append(ch)

	_shield_mat = ShaderMaterial.new()
	_shield_mat.shader = _hull_shield_shader
	_shield_mat.set_shader_parameter("shield_col", _get_hull_shield_color())
	_shield_mat.set_shader_parameter("shield_strength", 1.0 if shields_up else 0.0)
	_shield_mat.set_shader_parameter("hit_flash", 0.0)
	_shield_mat.set_shader_parameter("hex_scale", clampf(32.0 / maxf(40.0, _extent), 0.035, 0.24))
	_shield_mat.set_shader_parameter("skin_offset", clampf(_extent * 0.00022, 0.04, 0.18))
	_shield_mat.set_shader_parameter("hit_wave_radius", clampf(_extent * 0.22, 35.0, 140.0))
	_shield_mat.set_shader_parameter("has_hit_pos", 0.0)
	_shield_overlay_active = false
	_sync_hull_shield_overlay()

func _set_hull_shield_overlay_enabled(on: bool) -> void:
	if _shield_overlay_active == on:
		return
	_shield_overlay_active = on
	var mat_ref: Material = _shield_mat if on else null
	for mi in _shield_hull_meshes:
		if mi != null and is_instance_valid(mi):
			mi.material_overlay = mat_ref

func _sync_hull_shield_overlay() -> void:
	if _shield_mat == null:
		return
	var ratio: float = 0.0
	if shields_up and _emp_t <= 0.0 and max_shields > 0.01 and not _dying:
		ratio = clampf(shields / max_shields, 0.0, 1.0)
	_shield_mat.set_shader_parameter("shield_strength", ratio)
	_shield_mat.set_shader_parameter("hit_flash", _shield_hit_flash)
	_set_hull_shield_overlay_enabled(ratio > 0.01 or _shield_hit_flash > 0.01)

func _trigger_shield_flash(hit_pos: Vector3, has_pos: bool = true, flash_val: float = 1.0) -> void:
	_shield_hit_flash = maxf(_shield_hit_flash, clampf(flash_val, 0.0, 1.0))
	if _shield_mat != null:
		_shield_mat.set_shader_parameter("hit_flash", _shield_hit_flash)
		if has_pos:
			_shield_mat.set_shader_parameter("hit_pos_world", hit_pos)
			_shield_mat.set_shader_parameter("has_hit_pos", 1.0)
		else:
			_shield_mat.set_shader_parameter("has_hit_pos", 0.0)
	_set_hull_shield_overlay_enabled(true)

func _absorb_shield_hit(dmg: float, hit_pos: Vector3, _hit_normal: Vector3 = Vector3.ZERO) -> float:
	if not shields_up or _emp_t > 0.0 or shields <= 0.01 or dmg <= 0.0:
		return dmg
	_shield_regen_cd = 6.0
	var absorbed: float = minf(shields, dmg)
	shields = maxf(0.0, shields - absorbed)
	var overflow: float = dmg - absorbed
	_trigger_shield_flash(hit_pos, true, 1.0)
	if shields <= 0.01:
		shields = 0.0
		shields_up = false
		FlightAudio.play_sfx_3d(hit_pos, "shield_break", -2.5, 1600.0)
	_sync_hull_shield_overlay()
	return overflow

func _fire_vfx_shockwave(pos: Vector3, normal: Vector3, radius: float, col: Color) -> void:
	if _vfx == null or not is_instance_valid(_vfx) or not _vfx.has_method("spawn_shockwave_ring"):
		return
	var args_meta: Array = []
	for md in _vfx.get_method_list():
		if str(md.get("name", "")) == "spawn_shockwave_ring":
			args_meta = md.get("args", []) as Array
			break
	if args_meta.is_empty():
		_vfx.call("spawn_shockwave_ring")
		return
	var call_args: Array = []
	for ai in range(args_meta.size()):
		var ad: Dictionary = args_meta[ai] as Dictionary
		var aname: String = str(ad.get("name", "")).to_lower()
		var atype: int = int(ad.get("type", TYPE_NIL))
		if ai == 0:
			call_args.append(pos)
		elif atype == TYPE_COLOR or ("col" in aname) or ("tint" in aname):
			call_args.append(col)
		elif atype == TYPE_VECTOR3 or ("norm" in aname) or ("axis" in aname) or ("dir" in aname):
			call_args.append(normal)
		elif atype == TYPE_FLOAT or atype == TYPE_INT or ("rad" in aname) or ("scale" in aname) or ("size" in aname) or ("dur" in aname):
			if "dur" in aname or "time" in aname or "life" in aname:
				call_args.append(clampf(radius * 0.012, 0.85, 2.4))
			elif "gain" in aname or "int" in aname or "str" in aname:
				call_args.append(1.4)
			elif "scale" in aname and not ("rad" in aname):
				call_args.append(clampf(radius * 0.14, 1.8, 18.0))
			else:
				call_args.append(radius)
		elif atype == TYPE_BOOL:
			call_args.append(true)
		else:
			break
	_vfx.callv("spawn_shockwave_ring", call_args)

func _estimate_subsystem_local_normal(sub: Node3D) -> Vector3:
	var low_n: String = str(sub.get("display_name")).to_lower()
	var ctr: Vector3 = _hull_local_aabb.get_center() if _hull_local_aabb.size.length_squared() > 1.0 else Vector3.ZERO
	var sz: Vector3 = _hull_local_aabb.size if _hull_local_aabb.size.length_squared() > 1.0 else Vector3(_extent * 0.4, _extent * 0.25, _extent)
	var rel: Vector3 = sub.position - ctr
	if ("ventral" in low_n) and (rel.y < -sz.y * 0.12):
		return Vector3.DOWN
	if bool(sub.get("is_shield_gen")) or ("bridge" in low_n) or ("dome" in low_n):
		return Vector3.UP
	var lat_f: float = clampf(rel.x / maxf(1.0, sz.x), -0.5, 0.5)
	var fwd_f: float = clampf(rel.z / maxf(1.0, sz.z), -0.5, 0.5)
	return Vector3(lat_f * 0.22, 1.0, fwd_f * 0.12).normalized()

func _char_capital_hull_materials() -> void:
	if _hull_charred or _model_root == null or not is_instance_valid(_model_root):
		return
	_hull_charred = true
	var stk: Array[Node] = [_model_root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		var nlow: String = cur.name.to_lower()
		if ("engineglow" in nlow) or ("enginebank" in nlow) or ("capitalenginebanks" in nlow) or ("plume" in nlow) or ("thruster" in nlow and cur is MeshInstance3D):
			if cur is Node3D:
				(cur as Node3D).visible = false
			continue
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm: StandardMaterial3D = mat as StandardMaterial3D
						if sm.blend_mode == BaseMaterial3D.BLEND_MODE_ADD:
							continue
						var dup: StandardMaterial3D = sm.duplicate() as StandardMaterial3D
						dup.albedo_color = Color(
							dup.albedo_color.r * 0.34,
							dup.albedo_color.g * 0.31,
							dup.albedo_color.b * 0.30,
							dup.albedo_color.a
						)
						dup.roughness = maxf(dup.roughness, 0.88)
						dup.metallic = minf(dup.metallic, 0.38)
						if dup.emission_enabled:
							dup.emission_energy_multiplier = minf(dup.emission_energy_multiplier * 0.28, 0.35)
						mi.set_surface_override_material(s, dup)
		for ch in cur.get_children():
			stk.append(ch)

func _spawn_real_debris_chunks(origin_w: Vector3, count: int, burst_speed: float, use_gravity: bool) -> void:
	var parent_w: Node3D = get_parent() as Node3D
	if parent_w == null or not is_instance_valid(parent_w):
		return
	var glb_pool: Array[String] = [
		"res://assets/og/debris05.glb",
		"res://assets/og/debris06.glb",
		"res://assets/og/debris07.glb",
		"res://assets/og/debris08.glb",
		"res://assets/og/tdebris01.glb",
		"res://assets/og/tdebris02.glb",
		"res://assets/og/tdebris03.glb",
	]
	var avail: Array[String] = []
	for gp in glb_pool:
		if ResourceLoader.exists(gp):
			avail.append(gp)
	if avail.is_empty():
		return
	var n_cnt: int = mini(count, 4) if SquadronState.is_mobile_mode() else count
	for ci in range(n_cnt):
		var gp: String = avail[ci % avail.size()]
		var c_ext: float = clampf(_extent * randf_range(0.065, 0.145), 14.0, 95.0)
		var piece: Node3D = ShipCatalog.instantiate_glb(gp, c_ext, randf() * 360.0, false)
		CinemaFX._disable_shadow_recursive(piece)
		var stk_p: Array[Node] = [piece]
		while not stk_p.is_empty():
			var cp: Node = stk_p.pop_back()
			if cp is MeshInstance3D:
				var mip: MeshInstance3D = cp as MeshInstance3D
				if mip.mesh != null:
					for s in range(mip.mesh.get_surface_count()):
						var mp: Material = mip.get_active_material(s)
						if mp is StandardMaterial3D:
							var dp: StandardMaterial3D = (mp as StandardMaterial3D).duplicate() as StandardMaterial3D
							dp.albedo_color = Color(dp.albedo_color.r * 0.34, dp.albedo_color.g * 0.31, dp.albedo_color.b * 0.30, dp.albedo_color.a)
							dp.roughness = maxf(dp.roughness, 0.90)
							mip.set_surface_override_material(s, dp)
			for chp in cp.get_children():
				stk_p.append(chp)
		var off := Vector3(
			randf_range(-_extent * 0.24, _extent * 0.24),
			randf_range(-_extent * 0.06, _extent * 0.12),
			randf_range(-_extent * 0.26, _extent * 0.26)
		)
		piece.position = origin_w + off
		piece.rotation = Vector3(randf() * TAU, randf() * TAU, randf() * TAU)
		parent_w.add_child(piece)
		var dir: Vector3 = Vector3(randf_range(-1.0, 1.0), randf_range(0.18, 0.92) if use_gravity else randf_range(-0.6, 0.8), randf_range(-1.0, 1.0)).normalized()
		_wreck_debris.append({
			"node": piece,
			"vel": dir * (burst_speed * randf_range(0.65, 1.35)),
			"spin": Vector3(randf_range(-1.1, 1.1), randf_range(-1.2, 1.2), randf_range(-1.1, 1.1)),
			"gravity": use_gravity,
			"settled": false,
		})

func _trigger_planetary_crash_impact(impact_y: float) -> void:
	if _wreck_crashed:
		return
	_wreck_crashed = true
	var w_pos := Vector3(global_position.x, impact_y + _extent * 0.03, global_position.z)
	var parent_w: Node3D = get_parent() as Node3D
	FlightAudio.play_sfx_3d(w_pos, "exp_capital", 3.0, 6200.0)
	if planet_is_ocean:
		# Colossal oceanic warship crash: boiling fireballs + towering turquoise-white tsunami geysers!
		if _vfx != null:
			var blast_s: float = clampf(_extent * 0.026, 7.5, 17.5)
			_vfx.spawn_explosion(w_pos, blast_s, Color(1.0, 0.62, 0.18), true)
			_vfx.spawn_explosion(w_pos + Vector3(_extent * 0.14, 18.0, _extent * 0.10), blast_s * 0.88, Color(0.74, 0.96, 1.0), false)
			_vfx.spawn_explosion(w_pos + Vector3(-_extent * 0.15, 22.0, -_extent * 0.10), blast_s * 0.85, Color(0.78, 0.96, 1.0), false)
			_vfx.spawn_explosion(w_pos + Vector3(0.0, 32.0, _extent * 0.05), blast_s * 0.72, Color(1.0, 0.48, 0.12), false)
		_fire_vfx_shockwave(w_pos + Vector3(0.0, 8.0, 0.0), Vector3.UP, clampf(_extent * 1.15, 140.0, 680.0), Color(0.76, 0.95, 1.0))
		_spawn_real_debris_chunks(w_pos + Vector3(0.0, 14.0, 0.0), 6, clampf(_extent * 0.18, 32.0, 95.0), true)
	elif planet_is_abyss:
		if _vfx != null:
			_vfx.spawn_explosion(w_pos, clampf(_extent * 0.024, 7.0, 16.0), Color(1.0, 0.56, 0.16), true)
		_fire_vfx_shockwave(w_pos, Vector3.UP, clampf(_extent * 0.90, 120.0, 520.0), Color(1.0, 0.58, 0.16))
		_spawn_real_debris_chunks(w_pos, 6, clampf(_extent * 0.16, 28.0, 85.0), true)
	else:
		# Earth-shattering ground crash: staggered hull fireballs + shockwave + glowing crater + tumbling real debris!
		if _vfx != null:
			var blast_g: float = clampf(_extent * 0.028, 8.0, 18.5)
			_vfx.spawn_explosion(w_pos, blast_g, Color(1.0, 0.64, 0.20), true)
			for bi in range(5):
				var frac_z: float = (float(bi) / 4.0 - 0.5) * _extent * 0.52
				var bp: Vector3 = w_pos + global_transform.basis * Vector3(randf_range(-_extent * 0.10, _extent * 0.10), randf_range(8.0, 32.0), frac_z)
				_vfx.spawn_explosion(bp, blast_g * randf_range(0.62, 0.95), Color(1.0, randf_range(0.42, 0.64), 0.12), bi == 2)
		_fire_vfx_shockwave(w_pos + Vector3(0.0, 10.0, 0.0), Vector3.UP, clampf(_extent * 1.10, 130.0, 640.0), Color(1.0, 0.58, 0.16))
		if parent_w != null and is_instance_valid(parent_w):
			_BattlefieldPersistenceFX.spawn_ground_crater_static(parent_w, Vector3(w_pos.x, impact_y + 1.0, w_pos.z), Vector3.UP, clampf(_extent * 0.28, 38.0, 185.0), _vfx)
		_spawn_real_debris_chunks(w_pos + Vector3(0.0, 18.0, 0.0), 8, clampf(_extent * 0.22, 36.0, 115.0), true)
	# Ensure burning breach sites remain active on the crashed real hull
	if _breach_sites.size() < 4 and not _breach_anchors.is_empty():
		for bi2 in range(mini(4, _breach_anchors.size())):
			if bi2 >= _breach_sites.size():
				_spawn_hull_breach_site(_breach_anchors[bi2], bi2)

func _spawn_persistent_capital_wreck(shock_col: Color = Color(1.0, 0.58, 0.16)) -> void:
	if _wreck_spawned:
		return
	_wreck_spawned = true
	var w_pos: Vector3 = get_hull_world_center()
	_char_capital_hull_materials()
	_spawn_real_debris_chunks(w_pos, 6, clampf(_extent * 0.10, 16.0, 56.0), gravity_enabled)
	_fire_vfx_shockwave(w_pos, Vector3.UP, clampf(_extent * 0.85, 90.0, 480.0), shock_col)

func _on_sub_destroyed(sub: Node3D, by_player: bool) -> void:
	hardpoints_left = get_alive_subsystems().size()
	var sub_is_sg: bool = bool(sub.get("is_shield_gen")) or ("shield" in str(sub.get("display_name")).to_lower())
	var sw_col: Color = Color(0.32, 0.86, 1.0) if sub_is_sg else Color(1.0, 0.52, 0.14)
	if _vfx != null:
		_vfx.spawn_explosion(sub.global_position, clampf(_extent * 0.011, 2.8, 5.8), sw_col, true)
	var anchor_parent: Node3D = _hull_root if (_hull_root != null and is_instance_valid(_hull_root)) else self
	var local_nrm: Vector3 = _estimate_subsystem_local_normal(sub)
	var breach_rad: float = clampf(float(sub.get("wreck_scale")) * 0.72, 5.2, _extent * 0.055)
	var seat_pos: Vector3 = sub.position - local_nrm * (breach_rad * 0.56)
	var breach_n: Node3D = _BattlefieldPersistenceFX.spawn_subsystem_breach_static(anchor_parent, seat_pos, local_nrm, breach_rad, _vfx)
	if breach_n != null:
		_subsystem_breaches.append(breach_n)
		if sub.has_method("set_persistence_breach"):
			sub.call("set_persistence_breach", breach_n)
	var world_nrm: Vector3 = (anchor_parent.global_transform.basis * local_nrm).normalized() if anchor_parent.is_inside_tree() else local_nrm
	_fire_vfx_shockwave(sub.global_position, world_nrm, clampf(breach_rad * 4.5, 24.0, 120.0), sw_col)
	var alive_sg: int = get_shield_gens_alive()
	if alive_sg <= 0:
		var was_up: bool = shields_up or shields > 0.01
		shields = 0.0
		shields_up = false
		_shield_hit_flash = 0.0
		if was_up:
			FlightAudio.play_sfx_3d(sub.global_position, "shield_break", -2.0, 1800.0)
	elif sub_is_sg and _total_shield_gens > 0:
		var frac_left: float = float(alive_sg) / float(_total_shield_gens)
		shields = minf(shields, max_shields * frac_left)
		_trigger_shield_flash(sub.global_position, true, 1.0)
	_sync_hull_shield_overlay()
	if bool(sub.get("is_critical_weakpoint")):
		hp = 0.0
	else:
		hp -= max_hp * 0.14
	_sync_hull_damage_shader()
	_update_progressive_damage_sites()
	subsystem_destroyed.emit(display_name, str(sub.get("display_name")), faction, by_player)
	if hp <= 0.0 and alive and not _dying:
		_start_death(by_player)

func apply_ion_emp(dur: float = 10.0) -> void:
	if not alive or _dying:
		return
	_emp_t = maxf(_emp_t, dur)
	shields = 0.0
	shields_up = false
	_shield_hit_flash = 0.0
	_sync_hull_shield_overlay()
	if _vfx != null:
		_vfx.spawn_explosion(global_position + Vector3(0.0, _extent * 0.04, 0.0), clampf(_extent * 0.012, 3.5, 7.5), Color(0.28, 0.82, 1.0), false)

func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, hit_normal: Vector3 = Vector3.ZERO) -> void:
	if not alive or _dying:
		return
	var shields_active: bool = shields_up and (get_shield_gens_alive() > 0) and (_emp_t <= 0.0) and (shields > 0.01)
	if shields_active:
		var bleed: float = _absorb_shield_hit(dmg, hit_pos, hit_normal)
		if bleed > 0.0:
			hp -= bleed * 1.15
	else:
		shields_up = false
		hp -= dmg * 1.15
	_sync_hull_damage_shader()
	_update_progressive_damage_sites()
	if hp <= 0.0:
		_start_death(from_player)

func apply_hit(dmg: float, from_player: bool) -> void:
	var fallback_n: Vector3 = Vector3.UP
	var vp: Viewport = get_viewport()
	var cam: Camera3D = vp.get_camera_3d() if vp != null else null
	if cam != null and is_instance_valid(cam):
		fallback_n = (cam.global_position - global_position).normalized()
	if fallback_n.length_squared() < 0.001:
		fallback_n = Vector3.UP
	var fallback_pos: Vector3 = global_position + fallback_n * (hit_radius * 0.72)
	apply_hit_at(dmg, from_player, fallback_pos, fallback_n)

func is_dying() -> bool:
	return _dying or _superlaser_dying

func get_hull_world_center() -> Vector3:
	return get_hull_broadphase_center()

func trigger_superlaser_destruction(impact_pos: Vector3, beam_dir: Vector3 = Vector3.ZERO) -> void:
	if not alive or _dying or _superlaser_dying:
		return
	if not _spawn_saved:
		_spawn_pos = position
		_spawn_rot = rotation
		_spawn_saved = true
	_ensure_breach_resources()
	_dying = true
	_superlaser_dying = true
	_superlaser_t = 0.0
	_superlaser_cascade_cd = 0.04
	_superlaser_cascade_step = 0
	_superlaser_breakup_done = false
	hp = 0.0
	shields = 0.0
	shields_up = false
	_shield_hit_flash = 0.0
	_sync_hull_shield_overlay()
	_sync_hull_damage_shader()
	_update_progressive_damage_sites()
	CollisionBaker.set_colliders_enabled(self, false)
	for sub in _subsystems:
		if sub != null and is_instance_valid(sub) and bool(sub.get("alive")):
			sub.set("alive", false)
			sub.set("hp", 0.0)
			var tms: Variant = sub.get("target_meshes")
			if tms is Array:
				for tm in (tms as Array):
					if tm is Node3D and is_instance_valid(tm):
						(tm as Node3D).visible = false
						CollisionBaker.set_colliders_enabled(tm as Node, false)
	hardpoints_left = 0

	var bdir: Vector3 = beam_dir.normalized() if beam_dir.length_squared() > 0.01 else Vector3(0.35, -0.22, 0.90).normalized()
	_superlaser_drift_vel = bdir * clampf(_extent * 0.065, 14.0, 38.0) + Vector3(0.0, -clampf(_extent * 0.042, 8.0, 24.0), 0.0)
	var roll_sgn: float = 1.0 if (randi() % 2 == 0) else -1.0
	_superlaser_spin_vel = Vector3(randf_range(-0.18, -0.09), randf_range(-0.08, 0.08), roll_sgn * randf_range(0.16, 0.28))

	var ctr_w: Vector3 = impact_pos if impact_pos.length_squared() > 0.01 else get_hull_world_center()
	var fx_parent: Node = get_parent() if get_parent() != null else self
	var cloud := _SuperlaserDebrisCloud.new()
	cloud.name = "SuperlaserWreckCloud_" + name
	fx_parent.add_child(cloud)
	cloud.setup_impact_flash(ctr_w, _extent, bdir, _vfx)
	_superlaser_cloud = cloud

	capital_destroyed.emit(display_name, faction, false)
	if _vfx != null:
		var blast_s: float = clampf(_extent * 0.028, 7.5, 16.5)
		_vfx.spawn_explosion(ctr_w, blast_s, Color(0.24, 1.0, 0.50), true)
		_vfx.spawn_explosion(ctr_w + Vector3(randf_range(-24.0, 24.0), randf_range(-12.0, 18.0), randf_range(-24.0, 24.0)), blast_s * 0.82, Color(1.0, 0.72, 0.24), false)
		_vfx.spawn_explosion(ctr_w + Vector3(randf_range(-28.0, 28.0), randf_range(-16.0, 14.0), randf_range(-28.0, 28.0)), blast_s * 0.68, Color(1.0, 0.44, 0.12), false)
	FlightAudio.play_sfx_3d(ctr_w, "exp_capital", 1.5, 5400.0)

func _spawn_superlaser_hull_explosion(step_idx: int) -> void:
	if _vfx == null:
		return
	var ab: AABB = _hull_local_aabb
	var ctr_l: Vector3 = ab.get_center() if ab.size.length_squared() > 1.0 else Vector3.ZERO
	var sz_l: Vector3 = ab.size if ab.size.length_squared() > 1.0 else Vector3(_extent * 0.35, _extent * 0.22, _extent * 0.90)
	var axis_z: bool = sz_l.z >= sz_l.x
	var span_frac: float = clampf(0.14 + float(step_idx) * 0.095, 0.14, 0.48)
	var h_xf: Transform3D = _hull_root.global_transform if (_hull_root != null and is_instance_valid(_hull_root) and _hull_root.is_inside_tree()) else global_transform
	var boom_s: float = clampf(_extent * 0.020, 4.8, 11.8)
	for sgn in [-1.0, 1.0]:
		var off_l := Vector3(
			randf_range(-sz_l.x * 0.24, sz_l.x * 0.24),
			randf_range(-sz_l.y * 0.22, sz_l.y * 0.32),
			randf_range(-sz_l.z * 0.24, sz_l.z * 0.24)
		)
		if axis_z:
			off_l.z = sgn * sz_l.z * span_frac + randf_range(-sz_l.z * 0.06, sz_l.z * 0.06)
		else:
			off_l.x = sgn * sz_l.x * span_frac + randf_range(-sz_l.x * 0.06, sz_l.x * 0.06)
		var wp: Vector3 = h_xf * (ctr_l + off_l)
		var col: Color = Color(0.28, 1.0, 0.52) if ((step_idx % 3 == 0) and sgn < 0.0) else Color(1.0, randf_range(0.42, 0.68), 0.14)
		_vfx.spawn_explosion(wp, boom_s * randf_range(0.75, 1.22), col, step_idx % 2 == 0 and sgn > 0.0)

func _start_death(by_player: bool) -> void:
	if _dying:
		return
	if not _spawn_saved:
		_spawn_pos = position
		_spawn_rot = rotation
		_spawn_saved = true
	_dying = true
	_wreck_mode = true
	_wreck_crashed = false
	_death_t = 0.0
	_wreck_t = 0.0
	_death_boom_cd = 0.1
	_fall_vy = -12.0 if gravity_enabled else -2.5
	var roll_dir: float = 1.0 if (randi() % 2 == 0) else -1.0
	_wreck_roll_vel = roll_dir * (randf_range(0.10, 0.16) if gravity_enabled else randf_range(0.035, 0.065))
	_wreck_pitch_vel = -randf_range(0.08, 0.14) if gravity_enabled else randf_range(-0.025, 0.025)
	var fwd_w: Vector3 = -global_transform.basis.z
	_wreck_drift_vel = Vector3(fwd_w.x, 0.0, fwd_w.z).normalized() * (clampf(_extent * 0.06, 14.0, 42.0) if gravity_enabled else clampf(_extent * 0.015, 2.5, 9.0))
	hp = 0.0
	shields = 0.0
	shields_up = false
	_shield_hit_flash = 0.0
	_sync_hull_shield_overlay()
	_sync_hull_damage_shader()
	_update_progressive_damage_sites()
	_char_capital_hull_materials()
	capital_destroyed.emit(display_name, faction, by_player)
	if _vfx != null:
		_vfx.spawn_explosion(global_position, 9.0, Color(1.0, 0.56, 0.14), true)
	FlightAudio.play_sfx_3d(global_position, "exp_capital", 1.2, 4800.0)
	_fire_vfx_shockwave(get_hull_world_center(), Vector3.UP, clampf(_extent * 0.62, 70.0, 340.0), Color(1.0, 0.62, 0.18))
	_spawn_real_debris_chunks(get_hull_world_center(), 4, clampf(_extent * 0.11, 18.0, 58.0), gravity_enabled)

func _update_wreck_debris(delta: float) -> void:
	if _wreck_debris.is_empty():
		return
	for d in _wreck_debris:
		var dn: Node3D = d.get("node", null) as Node3D
		if dn == null or not is_instance_valid(dn):
			continue
		if bool(d.get("settled", false)):
			continue
		var vel: Vector3 = d["vel"] as Vector3
		var use_g: bool = bool(d.get("gravity", false))
		if use_g:
			vel.y = maxf(-140.0, vel.y - 34.0 * delta)
		else:
			vel *= maxf(0.0, 1.0 - 0.06 * delta)
		dn.position += vel * delta
		var sp: Vector3 = d["spin"] as Vector3
		dn.rotate_x(sp.x * delta)
		dn.rotate_y(sp.y * delta)
		dn.rotate_z(sp.z * delta)
		if use_g and not planet_is_abyss:
			var gy: float = float(ground_height_cb.call(dn.position.x, dn.position.z)) if ground_height_cb.is_valid() else planet_floor_y
			if dn.position.y <= gy + 2.0:
				dn.position.y = gy + 1.2
				if planet_is_ocean:
					dn.visible = false
				d["settled"] = true
				if _vfx != null and not planet_is_ocean:
					_vfx.spawn_explosion(dn.global_position, randf_range(2.4, 4.4), Color(1.0, 0.50, 0.14), false)
		d["vel"] = vel

func _process(delta: float) -> void:
	if not _spawn_saved:
		_spawn_pos = position
		_spawn_rot = rotation
		_spawn_saved = true
	if _wreck_mode:
		_update_breach_sites(delta)
		_update_wreck_debris(delta)
	if not alive and not _wreck_mode:
		return
	if not _wreck_mode:
		_update_breach_sites(delta)
	if _shield_hit_flash > 0.0:
		_shield_hit_flash = maxf(0.0, _shield_hit_flash - delta / 0.45)
		_sync_hull_shield_overlay()
	if _dying or _wreck_mode:
		if _superlaser_dying:
			_superlaser_t += delta
			_superlaser_cascade_cd -= delta
			var prog: float = clampf(_superlaser_t / _superlaser_dur, 0.0, 1.0)
			# Ship shudders, pitches & rolls violently apart as core breach cascades bow-to-stern
			var accel_k: float = 0.65 + prog * 1.65
			rotation += _superlaser_spin_vel * accel_k * delta
			position += _superlaser_drift_vel * (0.70 + prog * 0.80) * delta
			if _superlaser_cascade_cd <= 0.0 and _superlaser_t < 2.15:
				_superlaser_cascade_cd = randf_range(0.14, 0.22)
				_spawn_superlaser_hull_explosion(_superlaser_cascade_step)
				_superlaser_cascade_step += 1
			if not _superlaser_breakup_done and _superlaser_t >= 1.55:
				_superlaser_breakup_done = true
				var ctr_b: Vector3 = get_hull_world_center()
				if _superlaser_cloud != null and is_instance_valid(_superlaser_cloud) and _superlaser_cloud.has_method("spawn_breakup_debris"):
					var h_xf_b: Transform3D = _hull_root.global_transform if (_hull_root != null and is_instance_valid(_hull_root) and _hull_root.is_inside_tree()) else global_transform
					_superlaser_cloud.call("spawn_breakup_debris", ctr_b, h_xf_b, _hull_local_aabb, _extent, _superlaser_drift_vel)
				_spawn_persistent_capital_wreck(Color(0.28, 1.0, 0.54))
				if _vfx != null:
					var final_s: float = clampf(_extent * 0.032, 8.8, 18.5)
					_vfx.spawn_explosion(ctr_b, final_s, Color(1.0, 0.86, 0.42), true)
					_vfx.spawn_explosion(ctr_b + Vector3(0.0, _extent * 0.04, 0.0), final_s * 0.82, Color(0.28, 1.0, 0.54), false)
				FlightAudio.play_sfx_3d(ctr_b, "exp_capital", 2.0, 5600.0)
			if _superlaser_t >= 1.65 and _hull_root != null and is_instance_valid(_hull_root):
				var collapse_u: float = clampf((_superlaser_t - 1.65) / maxf(0.1, _superlaser_dur - 1.65), 0.0, 1.0)
				var s_rem: float = maxf(0.01, 1.0 - collapse_u * collapse_u)
				_hull_root.scale = Vector3.ONE * s_rem
			if _superlaser_t >= _superlaser_dur:
				alive = false
				visible = false
				_wreck_mode = false
				_superlaser_dying = false
				CollisionBaker.set_colliders_enabled(self, false)
				superlaser_annihilated.emit(self)
				if auto_free_on_superlaser:
					queue_free()
			return
		if scripted_cinema:
			return
		_death_t += delta
		_wreck_t += delta
		_death_boom_cd -= delta
		if gravity_enabled:
			# Planetary gravity plunge: nose-down dive, roll onto flank, smash spectacularly into terrain/ocean!
			if alive and _death_t >= 1.5:
				alive = false
				CollisionBaker.set_colliders_enabled(self, false)
			var surf_y: float = float(ground_height_cb.call(position.x, position.z)) if ground_height_cb.is_valid() else planet_floor_y
			if not _wreck_crashed:
				_fall_vy = maxf(-155.0, _fall_vy - 26.0 * delta)
				rotation.x = clampf(rotation.x + _wreck_pitch_vel * delta, -0.58, 0.58)
				rotation.z = clampf(rotation.z + _wreck_roll_vel * delta, -0.85, 0.85)
				position += (_wreck_drift_vel + Vector3(0.0, _fall_vy, 0.0)) * delta
				if _death_boom_cd <= 0.0 and _vfx != null:
					_death_boom_cd = randf_range(0.32, 0.65)
					var off_g := Vector3(randf_range(-_extent * 0.28, _extent * 0.28), randf_range(-_extent * 0.06, _extent * 0.12), randf_range(-_extent * 0.30, _extent * 0.30))
					_vfx.spawn_explosion(global_position + off_g, randf_range(4.4, 7.8), Color(1.0, 0.50, 0.12), true)
				if position.y - _extent * 0.12 <= surf_y:
					_trigger_planetary_crash_impact(surf_y)
			else:
				# Post-impact settling: ocean sinks half-submerged; ground stays embedded tilted & smoking!
				if planet_is_ocean:
					var sink_target: float = surf_y - _extent * 0.22
					if position.y > sink_target:
						position.y = maxf(sink_target, position.y - delta * 8.5)
						rotation.z += _wreck_roll_vel * 0.25 * delta
				elif planet_is_abyss:
					position.y -= delta * 36.0
					if position.y < surf_y - 450.0:
						visible = false
				else:
					var embed_y: float = surf_y - _extent * 0.05
					if position.y > embed_y:
						position.y = maxf(embed_y, position.y - delta * 18.0)
				if _wreck_t < 18.0 and _death_boom_cd <= 0.0 and _vfx != null:
					_death_boom_cd = randf_range(1.4, 2.8)
					var off_s := Vector3(randf_range(-_extent * 0.22, _extent * 0.22), randf_range(2.0, _extent * 0.08), randf_range(-_extent * 0.24, _extent * 0.24))
					_vfx.spawn_explosion(global_position + off_s, randf_range(3.2, 5.8), Color(1.0, 0.44, 0.10), false)
		else:
			# Zero-G Space: keep the REAL charred ship hull drifting & listing majestically (ZERO blocky slabs!)
			var damp: float = exp(-_death_t * 0.18)
			rotation.z += _wreck_roll_vel * damp * delta
			rotation.x += _wreck_pitch_vel * damp * delta
			position += _wreck_drift_vel * damp * delta
			if _death_t < 5.2 and _death_boom_cd <= 0.0 and _vfx != null:
				_death_boom_cd = randf_range(0.35, 0.72)
				var off := Vector3(randf_range(-_extent * 0.28, _extent * 0.28), randf_range(-_extent * 0.08, _extent * 0.12), randf_range(-_extent * 0.30, _extent * 0.30))
				_vfx.spawn_explosion(global_position + off, randf_range(4.2, 7.6), Color(1.0, 0.50, 0.12), true)
			if alive and _death_t >= 4.2:
				_spawn_persistent_capital_wreck(Color(1.0, 0.58, 0.16))
				alive = false
				CollisionBaker.set_colliders_enabled(self, false)
		return

	if _vfx == null:
		return
	if _emp_t > 0.0:
		_emp_t = maxf(0.0, _emp_t - delta)
		shields_up = false
		if _emp_t <= 0.0:
			var alive_sg_e: int = get_shield_gens_alive()
			if alive_sg_e > 0 and _total_shield_gens > 0:
				shields_up = true
				shields = maxf(shields, max_shields * 0.35 * (float(alive_sg_e) / float(_total_shield_gens)))
			_sync_hull_shield_overlay()
		return
	# Slow shield recharge while shield generators remain standing (encourages destroying domes!)
	if _total_shield_gens > 0 and max_shields > 0.01:
		var alive_sg_r: int = get_shield_gens_alive()
		if alive_sg_r > 0:
			if _shield_regen_cd > 0.0:
				_shield_regen_cd = maxf(0.0, _shield_regen_cd - delta)
			else:
				var cap_sh: float = max_shields * (float(alive_sg_r) / float(_total_shield_gens))
				if shields < cap_sh:
					shields = minf(cap_sh, shields + max_shields * 0.042 * delta)
					shields_up = shields > 0.01
					_sync_hull_shield_overlay()
	if scripted_cinema and (not shields_up or _dying):
		return
	_broadside_cd -= delta
	if _broadside_cd <= 0.0:
		_broadside_cd = randf_range(1.05, 2.05)
		var th_d: Dictionary = ShipCatalog.get_theater(SquadronState.selected_map_id)
		var is_cw: bool = (str(th_d.get("era", "")) == "clone_wars")
		var col: Color
		if is_cw:
			col = Color(1.0, 0.22, 0.16) if faction == "empire" else Color(0.24, 0.80, 1.0)
		else:
			col = Color(0.24, 1.0, 0.36) if faction == "empire" else Color(1.0, 0.26, 0.18)
		var off := Vector3(randf_range(-_extent * 0.28, _extent * 0.28), randf_range(-_extent * 0.04, _extent * 0.08), randf_range(-_extent * 0.22, _extent * 0.22))
		var orig := global_position + off
		var dir := Vector3(randf_range(-0.6, 0.6), randf_range(-0.18, 0.25), 1.0 if faction == "empire" else -1.0).normalized()
		if not _enemy_targets.is_empty() and randf() < 0.70:
			var picked: Node3D = _enemy_targets[randi() % _enemy_targets.size()]
			if picked != null and is_instance_valid(picked) and bool(picked.get("alive")) and not (neutral_observer and picked.is_in_group("player")):
				if orig.distance_to(picked.global_position) < 2200.0:
					dir = (picked.global_position - orig).normalized()
		_vfx.fire_bolt(orig, dir, 580.0, col, 1.65, 1.28, faction, 10.0, false)


func respawn_reinforcement() -> void:
	# Explorer Mode endless-battle reinforcement: restore flagship at spawn with hyperspace flash
	if _spawn_saved:
		position = _spawn_pos
		rotation = _spawn_rot
	_dying = false
	_wreck_mode = false
	_wreck_crashed = false
	_wreck_spawned = false
	_death_t = 0.0
	_wreck_t = 0.0
	_fall_vy = 0.0
	_death_boom_cd = 0.0
	for wd in _wreck_debris:
		var wn: Node3D = wd.get("node", null) as Node3D
		if wn != null and is_instance_valid(wn):
			wn.queue_free()
	_wreck_debris.clear()
	if _hull_charred and _model_root != null and is_instance_valid(_model_root):
		_hull_charred = false
		var stk_r: Array[Node] = [_model_root]
		while not stk_r.is_empty():
			var cr: Node = stk_r.pop_back()
			if cr is Node3D:
				(cr as Node3D).visible = true
			if cr is MeshInstance3D:
				var mir: MeshInstance3D = cr as MeshInstance3D
				if mir.mesh != null:
					for s_i in range(mir.mesh.get_surface_count()):
						mir.set_surface_override_material(s_i, null)
			for chr in cr.get_children():
				stk_r.append(chr)
	_emp_t = 0.0
	_shield_hit_flash = 0.0
	_shield_regen_cd = 0.0
	hp = max_hp
	shields = max_shields
	shields_up = (_total_shield_gens > 0 and max_shields > 0.01)
	alive = true
	visible = true
	_last_dmg_frac = -1.0
	for bs in _breach_sites:
		var br: Node3D = bs.get("root", null) as Node3D
		if br != null and is_instance_valid(br):
			br.queue_free()
	_breach_sites.clear()
	for sb in _subsystem_breaches:
		if sb != null and is_instance_valid(sb):
			sb.queue_free()
	_subsystem_breaches.clear()
	hardpoints_left = 0
	for s in _subsystems:
		if s != null and is_instance_valid(s) and s.has_method("restore_part"):
			s.call("restore_part")
			hardpoints_left += 1
	CollisionBaker.set_colliders_enabled(self, true)
	_sync_hull_shield_overlay()
	_sync_hull_damage_shader()
	if _vfx != null:
		_vfx.spawn_explosion(global_position, 6.5, Color(0.36, 0.88, 1.0), false)


class _CapitalSubsystem extends Node3D:
	var parent_cap: SquadronCapital = null
	var vfx: SpaceVFX = null
	var display_name: String = "SUBSYSTEM"
	var faction: String = "empire"
	var hp: float = 572.0
	var max_hp: float = 572.0
	var hit_radius: float = 26.0
	var wreck_scale: float = 12.0
	var alive: bool = true
	var is_shield_gen: bool = false
	var is_critical_weakpoint: bool = false
	var target_meshes: Array[Node3D] = []
	var _persistence_breach: Node3D = null
	var _wreck_root: Node3D = null
	var _smoke_nodes: Array[MeshInstance3D] = []
	var _smoke_mats: Array[ShaderMaterial] = []
	var _furnace_mats: Array[ShaderMaterial] = []
	var _arc_node: MeshInstance3D = null
	var _arc_mat: ShaderMaterial = null
	var _arc_cd: float = 0.9
	var _arc_t: float = 0.0
	var _wind_dir: Vector3 = Vector3(0.22, 1.0, -0.38)
	var _wreck_t: float = 0.0

	func is_shield_generator_target() -> bool:
		if is_shield_gen:
			return true
		var low: String = display_name.to_lower()
		return ("shield" in low) or ("grav well" in low) or ("dovin basal" in low)

	func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, hit_normal: Vector3 = Vector3.ZERO) -> void:
		if not alive or dmg <= 0.0:
			return
		# Shield generators ALWAYS take full direct weapon damage even while capital shields are active!
		if is_shield_generator_target():
			hp -= dmg
			if parent_cap != null and is_instance_valid(parent_cap) and parent_cap.shields_up and parent_cap.shields > 0.01:
				parent_cap._trigger_shield_flash(hit_pos, true, 0.48)
		elif parent_cap != null and is_instance_valid(parent_cap) and parent_cap.shields_up and parent_cap.shields > 0.01 and parent_cap._emp_t <= 0.0:
			var overflow: float = parent_cap._absorb_shield_hit(dmg, hit_pos, hit_normal)
			if overflow > 0.0:
				hp -= overflow
		else:
			hp -= dmg
		if hp <= 0.0:
			destroy_part(from_player)

	func apply_hit(dmg: float, from_player: bool) -> void:
		apply_hit_at(dmg, from_player, global_position, Vector3.UP)

	func set_persistence_breach(breach_n: Node3D) -> void:
		_persistence_breach = breach_n

	func destroy_part(from_player: bool) -> void:
		if not alive:
			return
		alive = false
		hp = 0.0
		# Hide the real 3D model part itself while keeping self visible for the smoking hull breach!
		for m in target_meshes:
			if m != null and is_instance_valid(m):
				m.visible = false
				CollisionBaker.set_colliders_enabled(m, false)
		if parent_cap != null and is_instance_valid(parent_cap):
			parent_cap._on_sub_destroyed(self, from_player)
		else:
			_spawn_wreckage()

	func restore_part() -> void:
		alive = true
		hp = max_hp
		for m in target_meshes:
			if m != null and is_instance_valid(m):
				m.visible = true
				CollisionBaker.set_colliders_enabled(m, true)
		if _persistence_breach != null and is_instance_valid(_persistence_breach):
			_persistence_breach.queue_free()
		_persistence_breach = null
		if _wreck_root != null and is_instance_valid(_wreck_root):
			_wreck_root.queue_free()
		_wreck_root = null
		_smoke_nodes.clear()
		_smoke_mats.clear()
		_furnace_mats.clear()
		_arc_node = null
		_arc_mat = null

	func _build_beveled_breach_collar(sc: float) -> ArrayMesh:
		# 32-segment beveled scorched hull breach collar ring + deep recessed dark bulkhead pit
		var segs: int = 32
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		# Radial profile: (radius_mul, y_mul) from outer scorched skirt -> raised bent rim -> recessed pit
		var prof: Array = [
			[0.64, -0.26],
			[0.54, -0.18],
			[0.44, -0.09],
			[0.37, -0.11],
			[0.32, -0.24],
			[0.24, -0.34],
		]
		var rings: Array = []
		for pi in range(prof.size()):
			var rm: float = float((prof[pi] as Array)[0])
			var ym: float = float((prof[pi] as Array)[1])
			var ring_pts: Array[Vector3] = []
			for i in range(segs):
				var ang: float = float(i) * TAU / float(segs)
				var jag: float = 1.0 + 0.09 * sin(ang * 5.0 + 0.7) + 0.06 * cos(ang * 9.0 - 1.1)
				var lift: float = (0.045 * sin(ang * 7.0) + 0.03 * cos(ang * 11.0)) if (pi == 2 or pi == 3) else 0.0
				var rad: float = sc * rm * jag
				ring_pts.append(Vector3(cos(ang) * rad, sc * (ym + lift), sin(ang) * rad))
			rings.append(ring_pts)

		for pi in range(prof.size() - 1):
			var r0: Array = rings[pi] as Array
			var r1: Array = rings[pi + 1] as Array
			var v0: float = float(pi) / float(prof.size() - 1)
			var v1: float = float(pi + 1) / float(prof.size() - 1)
			for i in range(segs):
				var nxt: int = (i + 1) % segs
				var u0: float = float(i) / float(segs)
				var u1: float = float(i + 1) / float(segs)
				var p00: Vector3 = r0[i] as Vector3
				var p10: Vector3 = r0[nxt] as Vector3
				var p01: Vector3 = r1[i] as Vector3
				var p11: Vector3 = r1[nxt] as Vector3
				st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
				st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
				st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
				st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)

		# Recessed dark bulkhead floor cap inside the pit
		var pit_ring: Array = rings[prof.size() - 1] as Array
		var pit_ctr := Vector3(0.0, -sc * 0.35, 0.0)
		for i in range(segs):
			var nxt: int = (i + 1) % segs
			st.set_uv(Vector2(0.5, 0.5)); st.add_vertex(pit_ctr)
			st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(pit_ring[i] as Vector3)
			st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(pit_ring[nxt] as Vector3)

		st.generate_normals()
		return st.commit()

	func _build_jagged_armor_shard(sc: float, seed_v: float) -> ArrayMesh:
		# Beveled tapered torn hull armor shard (zero primitive boxes)
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var w_base: float = sc * (0.14 + 0.04 * sin(seed_v * 3.1))
		var w_tip: float = sc * (0.04 + 0.02 * cos(seed_v * 5.7))
		var h_len: float = sc * (0.38 + 0.14 * sin(seed_v * 2.3))
		var thick: float = sc * 0.045
		var bend_z: float = sc * (0.08 + 0.06 * sin(seed_v * 4.1))

		var b0 := Vector3(-w_base, 0.0, -thick)
		var b1 := Vector3(w_base, 0.0, -thick)
		var b2 := Vector3(w_base * 0.85, 0.0, thick)
		var b3 := Vector3(-w_base * 0.85, 0.0, thick)
		var m0 := Vector3(-w_base * 0.72, h_len * 0.55, bend_z * 0.45 - thick * 0.7)
		var m1 := Vector3(w_base * 0.62, h_len * 0.58, bend_z * 0.45 - thick * 0.7)
		var m2 := Vector3(w_base * 0.52, h_len * 0.58, bend_z * 0.45 + thick * 0.7)
		var m3 := Vector3(-w_base * 0.60, h_len * 0.55, bend_z * 0.45 + thick * 0.7)
		var tip := Vector3(w_tip * 0.4, h_len, bend_z)

		var quads: Array = [
			[b0, b1, m1, m0], [b1, b2, m2, m1], [b2, b3, m3, m2], [b3, b0, m0, m3],
		]
		for q in quads:
			var qa: Array = q as Array
			st.add_vertex(qa[0] as Vector3); st.add_vertex(qa[1] as Vector3); st.add_vertex(qa[2] as Vector3)
			st.add_vertex(qa[0] as Vector3); st.add_vertex(qa[2] as Vector3); st.add_vertex(qa[3] as Vector3)
		st.add_vertex(m0); st.add_vertex(m1); st.add_vertex(tip)
		st.add_vertex(m1); st.add_vertex(m2); st.add_vertex(tip)
		st.add_vertex(m2); st.add_vertex(m3); st.add_vertex(tip)
		st.add_vertex(m3); st.add_vertex(m0); st.add_vertex(tip)
		st.generate_normals()
		return st.commit()

	func _spawn_wreckage() -> void:
		if _wreck_root != null:
			return
		SquadronCapital._ensure_breach_resources()
		_wreck_root = Node3D.new()
		_wreck_root.name = "DestroyedBreachWreckage"
		add_child(_wreck_root)

		var sc: float = maxf(4.0, wreck_scale)
		_wind_dir = Vector3(randf_range(-0.38, 0.38), 1.0, randf_range(-0.55, -0.15)).normalized()

		# PBR charred durasteel scorched material for beveled collar & torn armor shards
		var char_mat := StandardMaterial3D.new()
		char_mat.albedo_color = Color(0.08, 0.075, 0.075)
		char_mat.metallic = 0.54
		char_mat.roughness = 0.84
		var alb: Texture2D = ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_albedo.jpg")
		var nrm: Texture2D = ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_normal.jpg")
		if alb != null:
			char_mat.albedo_texture = alb
		if nrm != null:
			char_mat.normal_enabled = true
			char_mat.normal_texture = nrm
			char_mat.normal_scale = 1.1
		char_mat.uv1_triplanar = true
		char_mat.uv1_scale = Vector3(1.8, 1.8, 1.8)

		# 32-segment beveled scorched breach collar ring + recessed dark bulkhead pit
		var collar_mi := MeshInstance3D.new()
		collar_mi.mesh = _build_beveled_breach_collar(sc)
		collar_mi.material_override = char_mat
		_wreck_root.add_child(collar_mi)

		# 6 jagged beveled tapered armor shards flared outward around breach lip
		for ri in range(6):
			var shard_mi := MeshInstance3D.new()
			shard_mi.mesh = _build_jagged_armor_shard(sc, float(ri) * 1.37 + 0.4)
			var ang: float = float(ri) * TAU / 6.0 + randf_range(-0.22, 0.22)
			shard_mi.position = Vector3(cos(ang) * sc * 0.34, -sc * 0.16, sin(ang) * sc * 0.34)
			shard_mi.rotation = Vector3(randf_range(-0.42, 0.24), -ang + PI * 0.5, randf_range(-0.38, 0.38))
			shard_mi.material_override = char_mat
			_wreck_root.add_child(shard_mi)

		# Volumetric pulsing furnace glow inside recessed pit (horizontal pit bed + soft volumetric core)
		var pit_mat := ShaderMaterial.new()
		pit_mat.shader = SquadronCapital._furnace_shader
		pit_mat.set_shader_parameter("pulse_t", 0.0)
		pit_mat.set_shader_parameter("seed", 1.3)
		pit_mat.set_shader_parameter("gain", 4.2)
		pit_mat.set_shader_parameter("billboard", 0.0)
		var pit_mi := MeshInstance3D.new()
		pit_mi.mesh = SquadronCapital._shared_pit_disc_mesh
		pit_mi.scale = Vector3.ONE * sc * 0.36
		pit_mi.position = Vector3(0.0, -sc * 0.24, 0.0)
		pit_mi.material_override = pit_mat
		pit_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_wreck_root.add_child(pit_mi)
		_furnace_mats.append(pit_mat)

		var core_mat := ShaderMaterial.new()
		core_mat.shader = SquadronCapital._furnace_shader
		core_mat.set_shader_parameter("pulse_t", 0.0)
		core_mat.set_shader_parameter("seed", 4.7)
		core_mat.set_shader_parameter("gain", 3.4)
		core_mat.set_shader_parameter("billboard", 1.0)
		var core_mi := MeshInstance3D.new()
		var core_q := QuadMesh.new()
		core_q.size = Vector2(sc * 0.85, sc * 0.85)
		core_mi.mesh = core_q
		core_mi.position = Vector3(0.0, -sc * 0.06, 0.0)
		core_mi.material_override = core_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_wreck_root.add_child(core_mi)
		_furnace_mats.append(core_mat)

		# Intermittent 120ms blue-white electrical plasma-arc bursts out of damaged conduit
		_arc_mat = ShaderMaterial.new()
		_arc_mat.shader = SquadronCapital._arc_shader
		_arc_mat.set_shader_parameter("intensity", 0.0)
		_arc_node = MeshInstance3D.new()
		_arc_node.mesh = SquadronCapital._shared_arc_mesh
		_arc_node.scale = Vector3.ONE * sc * 0.65
		_arc_node.position = Vector3(0.0, -sc * 0.14, 0.0)
		_arc_node.material_override = _arc_mat
		_arc_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_arc_node.visible = false
		_wreck_root.add_child(_arc_node)

		# 4 staggered wind-sheared rising soot-and-ember plumes (zero bead stacks or looping!)
		if vfx != null:
			vfx._ensure_vfx_textures()
			var soot_sh: Shader = vfx._soot_shader
			var puff_t: Texture2D = vfx._puff_tex
			if soot_sh != null:
				for si in range(4):
					var sn := MeshInstance3D.new()
					sn.mesh = vfx._quad_mesh
					sn.scale = Vector3.ONE * sc * 1.6
					var smat := ShaderMaterial.new()
					smat.shader = soot_sh
					if puff_t != null:
						smat.set_shader_parameter("puff_tex", puff_t)
					smat.set_shader_parameter("ember_col", Color(1.0, 0.42, 0.08))
					smat.set_shader_parameter("ember_amt", 0.56)
					smat.set_shader_parameter("opacity", 0.0)
					sn.material_override = smat
					sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					_wreck_root.add_child(sn)
					_smoke_nodes.append(sn)
					_smoke_mats.append(smat)

	func _process(delta: float) -> void:
		if alive or _wreck_root == null:
			return
		_wreck_t += delta
		for fm in _furnace_mats:
			fm.set_shader_parameter("pulse_t", _wreck_t)

		var sc: float = maxf(4.0, wreck_scale)
		if _arc_node != null and _arc_mat != null:
			if _arc_t > 0.0:
				_arc_t -= delta
				if _arc_t <= 0.0:
					_arc_node.visible = false
					_arc_mat.set_shader_parameter("intensity", 0.0)
				else:
					var au: float = clampf(_arc_t / 0.12, 0.0, 1.0)
					_arc_node.rotation.y += delta * 20.0
					_arc_mat.set_shader_parameter("intensity", sin(au * PI) * randf_range(0.85, 1.35))
			else:
				_arc_cd -= delta
				if _arc_cd <= 0.0:
					_arc_cd = randf_range(1.2, 3.2)
					_arc_t = 0.12
					_arc_node.visible = true
					_arc_node.rotation = Vector3(randf_range(-0.35, 0.35), randf() * TAU, randf_range(-0.35, 0.35))
					_arc_node.scale = Vector3.ONE * sc * randf_range(0.55, 0.95)
					_arc_mat.set_shader_parameter("intensity", 1.25)

		var scnt: int = _smoke_nodes.size()
		for si in range(scnt):
			var ph: float = fposmod(_wreck_t * 0.28 + float(si) / float(maxi(1, scnt)), 1.0)
			var rise: float = lerpf(sc * 0.10, sc * 2.95, ph)
			var shear: float = ph * ph * sc * 1.35
			_smoke_nodes[si].position = Vector3(_wind_dir.x * shear, rise, _wind_dir.z * shear)
			_smoke_nodes[si].scale = Vector3.ONE * sc * lerpf(1.20, 3.10, ph)
			_smoke_mats[si].set_shader_parameter("opacity", sin(ph * PI) * 0.76)
			_smoke_mats[si].set_shader_parameter("ember_amt", pow(1.0 - ph, 1.55) * 0.68)


class _SuperlaserDebrisCloud extends Node3D:
	const DEBRIS_GLBS: Array[String] = [
		"res://assets/og/tdebris01.glb",
		"res://assets/og/tdebris02.glb",
		"res://assets/og/tdebris03.glb",
		"res://assets/og/debris05.glb",
		"res://assets/og/debris06.glb",
		"res://assets/og/debris07.glb",
		"res://assets/og/debris08.glb",
	]
	var _vfx: SpaceVFX = null
	var _t: float = 0.0
	var _max_life: float = 14.5
	var _extent: float = 400.0
	var _flash_node: MeshInstance3D = null
	var _flash_mat: ShaderMaterial = null
	var _ring_nodes: Array[MeshInstance3D] = []
	var _ring_mats: Array[ShaderMaterial] = []
	var _light: OmniLight3D = null
	var _debris_chunks: Array[Dictionary] = []
	var _afterburn_cd: float = 0.45

	func setup_impact_flash(center_w: Vector3, ext: float, beam_dir: Vector3, p_vfx: SpaceVFX) -> void:
		SquadronCapital._ensure_breach_resources()
		position = center_w
		_extent = maxf(120.0, ext)
		_vfx = p_vfx
		_t = 0.0

		# 1. Blinding emerald-to-white core breach flash sphere (32x16 smooth sphere)
		_flash_mat = ShaderMaterial.new()
		_flash_mat.shader = SquadronCapital._superlaser_ring_shader
		_flash_mat.set_shader_parameter("mode", 1.0)
		_flash_mat.set_shader_parameter("outer_col", Color(0.18, 1.0, 0.48))
		_flash_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 0.96))
		_flash_mat.set_shader_parameter("progress", 0.0)
		_flash_mat.set_shader_parameter("gain", 6.8)
		_flash_node = MeshInstance3D.new()
		_flash_node.name = "SuperlaserCoreFlash"
		var sph := SphereMesh.new()
		sph.radius = 1.0
		sph.height = 2.0
		sph.radial_segments = 32
		sph.rings = 16
		_flash_node.mesh = sph
		_flash_node.scale = Vector3.ONE * (_extent * 0.14)
		_flash_node.material_override = _flash_mat
		_flash_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(_flash_node)

		# 2. Dual-axis expanding plasma shockwave rings (beam-orthogonal emerald + equatorial fire-emerald)
		var ring_cols: Array = [
			[Color(0.16, 1.0, 0.46), Color(0.96, 1.0, 0.96), 5.8],
			[Color(1.0, 0.62, 0.18), Color(0.92, 1.0, 0.88), 4.6],
		]
		var bd: Vector3 = beam_dir.normalized() if beam_dir.length_squared() > 0.01 else Vector3(0.3, -0.2, 0.9).normalized()
		var ref_u: Vector3 = Vector3.UP if absf(bd.y) < 0.92 else Vector3.RIGHT
		var rx: Vector3 = ref_u.cross(bd).normalized()
		var rz: Vector3 = bd.cross(rx).normalized()
		var ring_bases: Array[Basis] = [
			Basis(rx, bd, rz),
			Basis.from_euler(Vector3(0.28, 0.45, -0.22)),
		]
		for ri in range(2):
			var rc: Array = ring_cols[ri] as Array
			var rmat := ShaderMaterial.new()
			rmat.shader = SquadronCapital._superlaser_ring_shader
			rmat.set_shader_parameter("mode", 0.0)
			rmat.set_shader_parameter("outer_col", rc[0])
			rmat.set_shader_parameter("core_col", rc[1])
			rmat.set_shader_parameter("progress", 0.0)
			rmat.set_shader_parameter("gain", float(rc[2]))
			var rmi := MeshInstance3D.new()
			rmi.name = "SuperlaserShockRing_%d" % ri
			rmi.mesh = SquadronCapital._shared_ring_disc_mesh
			rmi.basis = ring_bases[ri]
			rmi.scale = Vector3.ONE * (_extent * 0.22)
			rmi.material_override = rmat
			rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(rmi)
			_ring_nodes.append(rmi)
			_ring_mats.append(rmat)

		# 3. Blinding emerald-white OmniLight illuminating surrounding ships during core breach
		_light = OmniLight3D.new()
		_light.light_color = Color(0.42, 1.0, 0.68)
		_light.light_energy = 42.0
		_light.omni_range = _extent * 3.8
		_light.light_volumetric_fog_energy = 0.0
		_light.shadow_enabled = false
		add_child(_light)

	func spawn_breakup_debris(center_w: Vector3, hull_xf: Transform3D, hull_aabb: AABB, ext: float, base_drift: Vector3) -> void:
		var avail: Array[String] = []
		for gp in DEBRIS_GLBS:
			if ResourceLoader.exists(gp):
				avail.append(gp)
		if avail.is_empty():
			return
		var sz_l: Vector3 = hull_aabb.size if hull_aabb.size.length_squared() > 1.0 else Vector3(ext * 0.36, ext * 0.22, ext * 0.90)
		var ctr_l: Vector3 = hull_aabb.get_center() if hull_aabb.size.length_squared() > 1.0 else Vector3.ZERO
		var count: int = 5 if SquadronState.is_mobile_mode() else 8
		for ci in range(count):
			var gp: String = avail[ci % avail.size()]
			var chunk_ext: float = ext * randf_range(0.14, 0.26)
			var piece: Node3D = ShipCatalog.instantiate_glb(gp, chunk_ext, randf() * 360.0, false)
			CinemaFX._disable_shadow_recursive(piece)
			var frac: float = (float(ci) / maxf(1.0, float(count - 1))) - 0.5
			var loc_off := Vector3(
				randf_range(-sz_l.x * 0.30, sz_l.x * 0.30),
				randf_range(-sz_l.y * 0.28, sz_l.y * 0.28),
				frac * sz_l.z * 0.78
			)
			var wp: Vector3 = hull_xf * (ctr_l + loc_off)
			var rel_p: Vector3 = wp - position
			piece.position = rel_p
			add_child(piece)
			var out_dir: Vector3 = (wp - center_w).normalized()
			if out_dir.length_squared() < 0.01:
				out_dir = Vector3(randf_range(-1.0, 1.0), randf_range(-0.6, 0.8), randf_range(-1.0, 1.0)).normalized()
			var vel: Vector3 = base_drift * 0.75 + out_dir * randf_range(ext * 0.08, ext * 0.22) + Vector3(randf_range(-12.0, 12.0), randf_range(-16.0, 10.0), randf_range(-12.0, 12.0))
			var spin := Vector3(randf_range(-0.65, 0.65), randf_range(-0.75, 0.75), randf_range(-0.65, 0.65))
			_debris_chunks.append({
				"node": piece,
				"vel": vel,
				"spin": spin,
				"base_scale": piece.scale,
			})
		# Re-ignite a fiery amber secondary shockwave pulse right as the hull shatters!
		if _ring_mats.size() >= 2:
			_ring_mats[1].set_shader_parameter("outer_col", Color(1.0, 0.54, 0.12))
			_ring_mats[1].set_shader_parameter("core_col", Color(1.0, 0.96, 0.78))
			_ring_mats[1].set_shader_parameter("gain", 6.2)

	func _process(delta: float) -> void:
		_t += delta
		# Animate blinding emerald-to-white core flash (0.0 .. 1.9s)
		if _flash_node != null and is_instance_valid(_flash_node) and _flash_mat != null:
			var fu: float = clampf(_t / 1.90, 0.0, 1.0)
			if fu >= 1.0:
				_flash_node.visible = false
			else:
				var f_rad: float = lerpf(_extent * 0.14, _extent * 0.82, 1.0 - pow(1.0 - fu, 2.4))
				_flash_node.scale = Vector3.ONE * f_rad
				_flash_mat.set_shader_parameter("progress", fu)

		# Animate dual-axis expanding plasma shockwave rings (0.0 .. 2.35s)
		for ri in range(_ring_nodes.size()):
			var rn: MeshInstance3D = _ring_nodes[ri]
			var rm: ShaderMaterial = _ring_mats[ri]
			var delay: float = 0.0 if ri == 0 else 0.22
			var ru: float = clampf((_t - delay) / 2.10, 0.0, 1.0)
			if _t < delay or ru >= 1.0:
				rn.visible = false
			else:
				rn.visible = true
				var r_scale: float = lerpf(_extent * 0.22, _extent * 2.45, pow(ru, 0.72))
				rn.scale = Vector3.ONE * r_scale
				rm.set_shader_parameter("progress", ru)

		if _light != null and is_instance_valid(_light):
			var lu: float = clampf(1.0 - _t / 2.25, 0.0, 1.0)
			_light.light_energy = 42.0 * lu * lu
			_light.visible = lu > 0.01

		# Tumble flaming debris chunks outward & emit lingering fireballs in the wreck field
		if not _debris_chunks.is_empty():
			var fade_k: float = clampf((_max_life - _t) / 2.5, 0.0, 1.0)
			for dc in _debris_chunks:
				var dn: Node3D = dc["node"] as Node3D
				if dn == null or not is_instance_valid(dn):
					continue
				dn.position += (dc["vel"] as Vector3) * delta
				var sp: Vector3 = dc["spin"] as Vector3
				dn.rotate_x(sp.x * delta)
				dn.rotate_y(sp.y * delta)
				dn.rotate_z(sp.z * delta)
				if fade_k < 0.99:
					dn.scale = (dc["base_scale"] as Vector3) * maxf(0.01, fade_k)
			if _t < 7.8 and _vfx != null:
				_afterburn_cd -= delta
				if _afterburn_cd <= 0.0:
					_afterburn_cd = randf_range(0.55, 1.15)
					var pick: Dictionary = _debris_chunks[randi() % _debris_chunks.size()]
					var pn: Node3D = pick["node"] as Node3D
					if pn != null and is_instance_valid(pn):
						_vfx.spawn_explosion(pn.global_position, clampf(_extent * 0.011, 2.8, 6.2), Color(1.0, 0.46, 0.12), false)

		if _t >= _max_life:
			queue_free()
