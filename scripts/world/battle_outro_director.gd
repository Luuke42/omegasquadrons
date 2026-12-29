class_name BattleOutroDirector
extends Node3D

# Battlefront II: Starfighter Assault style 3-Act cinematic battle outro director.
# Supports ALL 32 Omega Squadrons theaters x 2 factions (64 bespoke in-engine endings).
# Preserves Geonosis's hand-crafted 3-Act Republic & CIS Victory outros 100% intact.
# Strictly 7-bit ASCII. Zero screen-read shaders. Zero FileAccess.file_exists calls.
# Autoload-safe via get_node_or_null("/root/...") for standalone --script compilation.

const THEATER_REG := preload("res://scripts/world/battle_outro_theaters.gd")

const SUPPORTED_THEATERS: Array[String] = [
	"star_forge", "naboo", "geonosis", "geonosis_rings", "kamino",
	"lucrehulk_dock", "umbara", "coruscant", "cato_neimoidia", "mustafar", "narkina_5",
	"atollon", "lothal", "eadu", "scarif", "tatooine", "death_star", "fondor",
	"hoth", "hoth_asteroids", "bespin_day", "bespin_sunset", "endor_executor",
	"mandalore", "jakku", "dathomir", "mon_cala", "vong_coruscant", "starkiller_base",
	"supremacy_dqar", "sinta_glacier", "exegol",
]
const OUTRO_DURATION: float = 9.5
const SKIP_MIN_TIME: float = 2.0
const LETTERBOX_IN_DUR: float = 0.35
const LETTERBOX_BAR_FRAC: float = 0.122
const CUT_FLASH_HALF_DUR: float = 0.07

const REP_ACT1_END: float = 3.5
const REP_ACT2_END: float = 6.8
const CIS_ACT1_END: float = 3.3
const CIS_ACT2_END: float = 6.6
const GEN_ACT1_END: float = 3.4
const GEN_ACT2_END: float = 6.6

const BANNER_REVEAL_START: float = 6.6
const BANNER_REVEAL_DUR: float = 0.85

# --- 3D & 2D Procedural Cinema Shaders (Zero hint_screen_texture) ---

const OUTRO_FIREBALL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_opaque, cull_back;

uniform float prog = 0.35;
uniform float seed_v = 1.0;
uniform vec3 core_col : source_color = vec3(1.0, 0.94, 0.72);
uniform vec3 flame_col : source_color = vec3(1.0, 0.42, 0.08);
uniform vec3 smoke_col : source_color = vec3(0.11, 0.08, 0.07);
uniform float intensity = 4.2;

varying vec3 v_local;
varying vec3 v_nrm;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(mix(h31(i + vec3(0.0, 0.0, 0.0)), h31(i + vec3(1.0, 0.0, 0.0)), f.x),
			mix(h31(i + vec3(0.0, 1.0, 0.0)), h31(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
		mix(mix(h31(i + vec3(0.0, 0.0, 1.0)), h31(i + vec3(1.0, 0.0, 1.0)), f.x),
			mix(h31(i + vec3(0.0, 1.0, 1.0)), h31(i + vec3(1.0, 1.0, 1.0)), f.x), f.y),
		f.z
	);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float a = 0.52;
	for (int k = 0; k < 4; k++) {
		v += a * vnoise(p);
		p = p * 2.07 + vec3(1.7, -2.3, 0.9);
		a *= 0.48;
	}
	return v;
}

void vertex() {
	vec3 sp = NORMAL * 2.8 + vec3(seed_v * 3.1, -prog * 2.6, seed_v * 1.9);
	float d = fbm3(sp);
	float d2 = fbm3(sp * 2.1 + vec3(4.2, -1.7, 2.9));
	float puff = (d - 0.36) * (0.48 + 0.36 * prog) + (d2 - 0.5) * 0.24;
	VERTEX += NORMAL * puff;
	v_local = NORMAL;
	v_nrm = NORMAL;
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	vec3 np = v_local * 3.8 + vec3(seed_v * 4.3, -prog * 3.8, seed_v * 2.1);
	float turb = fbm3(np);
	float fine = fbm3(np * 2.2 - vec3(1.3, prog * 2.8, 3.7));
	float shape_mask = ndv * 0.72 + (turb - 0.38) * 0.78 + (fine - 0.45) * 0.28;
	if (shape_mask < 0.24) {
		discard;
	}
	float cracks = smoothstep(0.38, 0.78, turb * 0.72 + fine * 0.28);
	float heat_decay = clamp(1.0 - prog * 0.84, 0.08, 1.0);
	float heat = clamp((ndv * 0.52 + cracks * 0.78) * heat_decay * 1.28, 0.0, 1.0);
	vec3 col = mix(smoke_col, flame_col * intensity * 0.52, smoothstep(0.24, 0.60, heat));
	col = mix(col, core_col * intensity * 0.85, smoothstep(0.68, 0.96, heat));
	float fade = smoothstep(0.0, 0.10, prog) * (1.0 - smoothstep(0.56, 0.96, prog));
	float edge_soft = smoothstep(0.24, 0.54, shape_mask);
	float alpha = clamp(fade * edge_soft * 0.95, 0.0, 0.95);
	if (alpha < 0.025) {
		discard;
	}
	ALBEDO = col;
	ALPHA = alpha;
}
"""

const OUTRO_HALO_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 halo_col : source_color = vec3(1.0, 0.58, 0.18);
uniform float gain = 2.6;
uniform float alpha_mul = 0.85;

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
	if (r >= 0.99) {
		discard;
	}
	float glow = exp(-r * r * 4.2) * (1.0 - smoothstep(0.68, 0.99, r));
	vec3 c = mix(halo_col, vec3(1.0, 0.96, 0.86), clamp(exp(-r * r * 11.0) * 0.72, 0.0, 0.8));
	ALBEDO = c * glow * gain;
	ALPHA = clamp(glow * alpha_mul, 0.0, 0.95);
}
"""

const OUTRO_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.14, 0.96, 0.42);
uniform vec3 core_col : source_color = vec3(0.92, 1.0, 0.95);
uniform float intensity = 3.8;
uniform float sim_t = 0.0;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 2.2);
	float sheath = pow(ndv, 0.95);
	float pulse = 0.86 + 0.14 * sin(UV.y * 46.0 - sim_t * 28.0);
	float end_fade = smoothstep(0.0, 0.05, UV.y) * (1.0 - smoothstep(0.95, 1.0, UV.y));
	vec3 col = mix(beam_col, core_col, clamp(core * 0.82, 0.0, 1.0));
	float e = (sheath * 0.42 + core * 0.85) * pulse * end_fade;
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e, 0.0, 0.98);
}
"""

const LIFTOFF_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(0.94, 0.99, 1.0);
uniform vec3 outer_col : source_color = vec3(0.18, 0.72, 1.0);
uniform float gain = 4.2;
uniform float sim_t = 0.0;

varying float v_along;
varying float v_ang;

void vertex() {
	v_along = clamp(0.5 - VERTEX.y, 0.0, 1.0);
	v_ang = atan(VERTEX.z, VERTEX.x);
}

void fragment() {
	float top_hot = smoothstep(0.0, 0.08, v_along);
	float tip_fade = pow(clamp(1.0 - v_along, 0.0, 1.0), 1.45);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_soft = pow(ndv, 1.35);
	float mach = 0.82 + 0.18 * sin(v_along * 28.0 - sim_t * 22.0);
	float bands = 0.88 + 0.12 * sin(v_ang * 10.0 + sim_t * 14.0 - v_along * 8.0);
	float core_w = pow(ndv, 2.3) * (1.0 - v_along * 0.72);
	vec3 col = mix(outer_col, core_col, clamp(core_w * 0.92, 0.0, 1.0));
	float e = top_hot * tip_fade * edge_soft * mach * bands;
	ALBEDO = col * e * gain;
	ALPHA = clamp(e * 0.95, 0.0, 0.96);
}
"""

const DUST_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float progress = 0.35;
uniform float sim_t = 0.0;
uniform vec3 dust_col : source_color = vec3(0.88, 0.56, 0.32);
uniform vec3 glow_col : source_color = vec3(0.62, 0.86, 1.0);
uniform float glow_amt = 0.45;

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
		mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float swirl = n2(vec2(ang * 3.8 + sim_t * 0.6, r * 7.5 - sim_t * 1.4)) * 0.65
		+ n2(vec2(ang * 8.2 - sim_t * 0.9, r * 14.0 - sim_t * 2.1)) * 0.35;
	float ring_c = mix(0.24, 0.78, clamp(progress, 0.0, 1.0));
	float ring_w = mix(0.24, 0.16, clamp(progress, 0.0, 1.0));
	float d = abs(r - ring_c) / max(0.04, ring_w);
	float ring_m = exp(-d * d * 2.1) * (0.55 + 0.65 * swirl);
	float inner_m = exp(-r * r * 5.2) * glow_amt * (0.75 + 0.25 * swirl);
	float outer_cut = 1.0 - smoothstep(0.76, 0.98, r);
	vec3 col = mix(dust_col * (0.82 + 0.32 * swirl), glow_col * 1.45, clamp(inner_m * 1.2, 0.0, 0.85));
	float a = clamp((ring_m * 0.72 + inner_m * 0.55) * outer_cut, 0.0, 0.86);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const MISSILE_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform vec3 smoke_col : source_color = vec3(0.92, 0.76, 0.58);
uniform vec3 ember_col : source_color = vec3(1.0, 0.58, 0.20);
uniform float base_alpha = 0.56;

void fragment() {
	float edge = 1.0 - abs(UV.x * 2.0 - 1.0);
	float soft_x = pow(clamp(edge, 0.0, 1.0), 1.35);
	float along = clamp(UV.y, 0.0, 1.0);
	float tail_fade = smoothstep(0.0, 0.22, along) * (1.0 - smoothstep(0.94, 1.0, along));
	float puff = 0.78 + 0.22 * sin(along * 26.0 + UV.x * 5.0);
	float head_glow = smoothstep(0.76, 0.99, along);
	vec3 col = mix(smoke_col, ember_col * 1.9, head_glow * 0.85);
	float a = clamp(soft_x * tail_fade * puff * base_alpha, 0.0, 0.88);
	if (a < 0.01) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const SMOKE_PUFF_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float sim_t = 0.0;
uniform vec3 dark_col : source_color = vec3(0.11, 0.09, 0.08);
uniform vec3 lit_col : source_color = vec3(0.46, 0.34, 0.26);
uniform vec3 ember_col : source_color = vec3(1.0, 0.44, 0.12);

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
	if (r >= 0.98) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float billow = 0.56 + 0.24 * sin(ang * 5.0 + sim_t * 1.8 + v_col.b * 10.0)
		+ 0.20 * cos(r * 7.0 - sim_t * 2.4 - ang * 3.0);
	float mask = (1.0 - smoothstep(0.18, 0.96, r)) * (0.58 + 0.42 * billow);
	vec3 soot = mix(dark_col, lit_col, clamp(billow * 0.55 + (1.0 - p.y) * 0.25, 0.0, 1.0));
	float core_h = exp(-r * r * 5.5) * v_col.r;
	vec3 col = mix(soot, ember_col * 1.85, clamp(core_h, 0.0, 0.95));
	float a = clamp(mask * v_col.a, 0.0, 0.86);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const GEO_PLANETARY_RINGS_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 ring_lit : source_color = vec3(1.0, 0.88, 0.68);
uniform vec3 ring_dust : source_color = vec3(0.80, 0.54, 0.34);
uniform float alpha_gain = 0.72;

void fragment() {
	float r = clamp(UV.y, 0.0, 1.0);
	float edge = smoothstep(0.0, 0.12, r) * (1.0 - smoothstep(0.86, 1.0, r));
	float bands = 0.52 + 0.24 * sin(r * 34.0) + 0.16 * cos(r * 86.0 + 1.1) + 0.10 * sin(r * 165.0);
	float cassini = 1.0 - 0.80 * exp(-pow((r - 0.54) / 0.042, 2.0));
	float inner_gap = 1.0 - 0.58 * exp(-pow((r - 0.27) / 0.028, 2.0));
	float arc_fade = smoothstep(0.02, 0.18, UV.x) * (1.0 - smoothstep(0.82, 0.98, UV.x));
	float dens = clamp(edge * bands * cassini * inner_gap * arc_fade, 0.0, 1.0);
	vec3 col = mix(ring_dust, ring_lit, clamp(bands * 0.90, 0.0, 1.0));
	float a = clamp(dens * alpha_gain, 0.0, 0.78);
	if (a < 0.008) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const OUTRO_SHOCKWAVE_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.35;
uniform float sim_t = 0.0;
uniform vec3 ring_col : source_color = vec3(1.0, 0.70, 0.24);
uniform vec3 core_col : source_color = vec3(1.0, 0.96, 0.86);
uniform float intensity = 4.6;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
		mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.99 || r < 0.04) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float rays = n2(vec2(ang * 9.0 + sim_t * 0.4, r * 6.0 - sim_t * 2.2)) * 0.60
		+ n2(vec2(ang * 22.0 - sim_t * 0.7, r * 14.0 - sim_t * 3.8)) * 0.40;
	float ring_r = mix(0.14, 0.88, clamp(progress, 0.0, 1.0));
	float ring_w = mix(0.15, 0.075, clamp(progress, 0.0, 1.0));
	float dr = (r - ring_r) / max(0.02, ring_w);
	float band = exp(-dr * dr * 2.8);
	float trail = smoothstep(ring_r - 0.34, ring_r, r) * (1.0 - smoothstep(ring_r, ring_r + 0.08, r)) * 0.55;
	float fade = smoothstep(0.0, 0.08, progress) * (1.0 - smoothstep(0.68, 1.0, progress));
	float outer_cut = 1.0 - smoothstep(0.84, 0.99, r);
	float e = (band * (0.72 + 0.56 * rays) + trail * (0.45 + 0.55 * rays)) * fade * outer_cut;
	vec3 col = mix(ring_col, core_col, clamp(band * 0.82, 0.0, 1.0));
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e * 0.96, 0.0, 0.96);
}
"""

const OUTRO_HYPERSPACE_STREAK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 streak_col : source_color = vec3(0.26, 0.84, 1.0);
uniform vec3 core_col : source_color = vec3(0.92, 0.98, 1.0);
uniform float sim_t = 0.0;
uniform float power_u = 0.6;

float h11(float x) {
	return fract(sin(x * 127.1 + 31.7) * 43758.5453);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_soft = pow(ndv, 1.45);
	float lane_id = floor(UV.x * 38.0);
	float lane_f = fract(UV.x * 38.0);
	float seed = h11(lane_id);
	float streak_w = exp(-pow((lane_f - 0.5) / 0.14, 2.0));
	float slide = fract(UV.y * 1.8 - sim_t * (3.6 + seed * 3.2) + seed * 11.0);
	float dash = smoothstep(0.08, 0.42, slide) * (1.0 - smoothstep(0.56, 0.94, slide));
	float along_env = smoothstep(0.0, 0.22, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 1.35);
	float e = (streak_w * dash * 0.95 + 0.10) * along_env * edge_soft * clamp(power_u, 0.0, 1.0);
	vec3 col = mix(streak_col, core_col, clamp(streak_w * dash * 0.65, 0.0, 1.0));
	ALBEDO = col * e * 2.8;
	ALPHA = clamp(e * 0.72, 0.0, 0.72);
}
"""

const OUTRO_SUPERLASER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.18, 1.0, 0.38);
uniform vec3 core_col : source_color = vec3(0.94, 1.0, 0.96);
uniform float intensity = 5.4;
uniform float sim_t = 0.0;
uniform float fill_u = 1.0;

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	if (along > fill_u) {
		discard;
	}
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 2.6);
	float sheath = pow(ndv, 0.85);
	float surge = 0.78 + 0.22 * sin(along * 52.0 - sim_t * 36.0) + 0.14 * cos(along * 118.0 - sim_t * 54.0);
	float tip = exp(-pow((fill_u - along) / 0.06, 2.0)) * 0.85;
	float end_f = smoothstep(0.0, 0.03, along) * (1.0 - smoothstep(0.97, 1.0, along));
	vec3 col = mix(beam_col, core_col, clamp(core * 0.86 + tip * 0.5, 0.0, 1.0));
	float e = (sheath * 0.45 + core * 0.95 + tip * 0.55) * surge * end_f;
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e, 0.0, 0.99);
}
"""

const OUTRO_RIFT_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 rift_col : source_color = vec3(1.0, 0.54, 0.14);
uniform vec3 core_col : source_color = vec3(1.0, 0.96, 0.88);
uniform float sim_t = 0.0;
uniform float open_u = 0.8;

void fragment() {
	float dx = abs(UV.x * 2.0 - 1.0);
	float dy = abs(UV.y * 2.0 - 1.0);
	float jag = 0.08 * sin(UV.y * 26.0 + sim_t * 3.0) + 0.04 * cos(UV.y * 62.0 - sim_t * 5.0);
	float w = max(0.02, 0.36 * clamp(open_u, 0.0, 1.0));
	float d = abs(dx + jag) / w;
	float glow = exp(-d * d * 2.4) * (1.0 - smoothstep(0.74, 1.0, dy));
	float hot = exp(-d * d * 8.5) * (1.0 - smoothstep(0.68, 0.96, dy));
	vec3 col = mix(rift_col, core_col, clamp(hot * 0.9, 0.0, 1.0));
	ALBEDO = col * (glow * 2.4 + hot * 4.2);
	ALPHA = clamp(glow * 0.95, 0.0, 0.96);
}
"""

const UI_TAPERED_BAR_SHADER := """
shader_type canvas_item;

uniform vec4 bar_core : source_color = vec4(0.85, 0.97, 1.0, 1.0);
uniform vec4 bar_edge : source_color = vec4(0.24, 0.78, 1.0, 1.0);
uniform float reveal = 1.0;

void fragment() {
	float dx = abs(UV.x * 2.0 - 1.0);
	float span = max(0.001, reveal);
	float x_norm = dx / span;
	if (x_norm >= 1.0) {
		discard;
	}
	float taper = pow(1.0 - x_norm, 1.55);
	float dy = abs(UV.y * 2.0 - 1.0);
	float core_line = 1.0 - smoothstep(0.14, 0.55, dy / max(0.25, taper));
	float glow = exp(-dy * dy * 4.5) * taper * 0.58;
	float diamond = exp(-(dx * 24.0) * (dx * 24.0) - (dy * 2.2) * (dy * 2.2)) * 0.95;
	vec3 col = mix(bar_edge.rgb, bar_core.rgb, clamp(core_line * 0.85 + diamond, 0.0, 1.0));
	float a = clamp((core_line * taper + glow + diamond) * bar_edge.a, 0.0, 1.0);
	COLOR = vec4(col, a);
}
"""

const UI_VIGNETTE_SHADER := """
shader_type canvas_item;

uniform float strength = 0.34;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p * vec2(0.88, 1.05));
	float v = smoothstep(0.55, 1.38, r) * strength;
	COLOR = vec4(0.015, 0.010, 0.008, clamp(v, 0.0, 0.62));
}
"""

const UI_TITLE_SCRIM_SHADER := """
shader_type canvas_item;

uniform float scrim_alpha = 0.54;

void fragment() {
	float dx = abs(UV.x * 2.0 - 1.0);
	float dy = abs(UV.y * 2.0 - 1.0);
	float hx = 1.0 - smoothstep(0.32, 0.98, dx);
	float hy = 1.0 - smoothstep(0.18, 0.96, dy);
	COLOR = vec4(0.015, 0.018, 0.024, clamp(hx * hy * scrim_alpha, 0.0, 0.72));
}
"""

# --- Runtime State ---

var _active: bool = false
var _skipped: bool = false
var _finished: bool = false
var _hold_end_frame: bool = false
var _in_seek_preview: bool = false
var _cam_has_prev: bool = false
var _cam_prev_act: int = -1
var _cam_step_dt: float = 0.016
var _cam_smooth_pos: Vector3 = Vector3.ZERO
var _cam_smooth_look: Vector3 = Vector3.ZERO
var _cam_smooth_fov: float = 55.0
var _cam_smooth_roll: float = 0.0
var _battle: Node3D = null
var _theater_id: String = ""
var _winner: String = "alliance"
var _player_won: bool = true
var _player_ship_id: String = "delta7b"
var _t: float = 0.0
var _act: int = 1
var _last_step_t: float = -1.0

var _banner_title: String = ""
var _banner_sub: String = ""
var _banner_kicker: String = ""

# Cached references from battle_node
var _player: Node3D = null
var _cam: Camera3D = null
var _surface_root: Node3D = null
var _realworld_terrain: Node3D = null
var _hud: Node = null
var _touch_controls: Node = null
var _lens_fx: Node = null
var _vfx: Node = null
var _atmo_transition: Node = null
var _geo_core_ship: Node3D = null
var _geo_core_origin: Vector3 = Vector3(520.0, 290.0, -1480.0)
var _geo_acc_west: Node3D = null
var _geo_acc_east: Node3D = null

# Saved player/camera state for exact restoration on stop_and_cleanup()
var _saved_player_visible: bool = true
var _saved_player_pos: Vector3 = Vector3.ZERO
var _adjusted_player_atmo: bool = false
var _saved_cam_top_level: bool = false
var _saved_cam_fov: float = 65.0
var _saved_cam_near: float = 0.1
var _saved_cam_far: float = 20000.0
var _saved_cam_xf: Transform3D = Transform3D.IDENTITY
var _saved_cam_attrs: CameraAttributes = null
var _outro_cam_attrs: CameraAttributesPractical = null

# Temporary outro scene hierarchy (100% freed on stop_and_cleanup)
var _outro_root: Node3D = null
var _ui_layer: CanvasLayer = null

# UI widgets
var _bar_top: ColorRect = null
var _bar_bottom: ColorRect = null
var _vignette_rect: ColorRect = null
var _cut_flash_rect: ColorRect = null
var _banner_holder: Control = null
var _banner_scrim_mat: ShaderMaterial = null
var _banner_kicker_lbl: Label = null
var _banner_title_lbl: Label = null
var _banner_bar_mat: ShaderMaterial = null
var _banner_sub_lbl: Label = null
var _skip_lbl: Label = null

# Shared procedural resources (created once per outro)
var _sh_fireball: Shader = null
var _sh_halo: Shader = null
var _sh_beam: Shader = null
var _sh_liftoff: Shader = null
var _sh_dust_ring: Shader = null
var _sh_missile_smoke: Shader = null
var _sh_smoke_puff: Shader = null
var _sh_geo_rings: Shader = null
var _sh_shockwave: Shader = null
var _sh_hyperspace: Shader = null
var _sh_superlaser: Shader = null
var _sh_rift: Shader = null
var _mesh_sphere_hi: SphereMesh = null
var _mesh_quad: QuadMesh = null
var _mesh_cyl: CylinderMesh = null
var _mesh_plane: PlaneMesh = null

# Choreographed Geonosis actor pools
var _actor_count: int = 0
var _rep_squad: Array[Dictionary] = []
var _rep_laat_beams: Array[Dictionary] = []
var _rep_spha_beams: Array[Dictionary] = []
var _rep_acclamators: Array[Dictionary] = []
var _rep_canyon_laats: Array[Dictionary] = []
var _rep_crater_plumes: Node3D = null

var _cis_swarm: Array[Dictionary] = []
var _cis_flee_laats: Array[Dictionary] = []
var _cis_munificents: Array[Dictionary] = []
var _cis_orbit_droids: Array[Dictionary] = []
var _cis_escort_droids: Array[Dictionary] = []
var _cis_spha_wrecks: Array[Node3D] = []
var _cis_liftoff_root: Node3D = null
var _cis_liftoff_mats: Array[ShaderMaterial] = []
var _cis_liftoff_light: OmniLight3D = null
var _cis_dust_rings: Array[Dictionary] = []
var _cis_acc_plumes: Node3D = null
var _cis_ridge_plumes: Node3D = null
var _cis_geo_rings: MeshInstance3D = null
var _cis_missiles: Array[Dictionary] = []

var _fireballs: Array[Dictionary] = []
var _bolts: Array[Dictionary] = []
var _smoke_mm: MultiMeshInstance3D = null
var _smoke_mat: ShaderMaterial = null
var _smoke_seeds: Array[Dictionary] = []
var _cine_light: OmniLight3D = null

# All-28 Generic Theater Choreography State & Actor Pools
var _gen_spec: Dictionary = {}
var _gen_archetype: String = ""
var _stage_center: Vector3 = Vector3.ZERO
var _stage_basis: Basis = Basis.IDENTITY
var _stage_is_surface: bool = false
var _stage_ground_y: float = -140.0
var _scarif_orbit_mode: bool = false
var _scarif_citadel_base: Vector3 = Vector3(0.0, -153.0, -340.0)
var _scarif_citadel_top: Vector3 = Vector3(0.0, 325.0, -340.0)
var _scarif_crash_tie: Node3D = null
var _scarif_beach_wrecks: Array[Node3D] = []

var _gen_hero_squad: Array[Dictionary] = []
var _gen_foe_squad: Array[Dictionary] = []
var _gen_primary_cap: Node3D = null
var _gen_secondary_caps: Array[Dictionary] = []
var _gen_debris: Array[Dictionary] = []
var _gen_props: Array[Dictionary] = []
var _gen_shockwaves: Array[Dictionary] = []
var _gen_superbeams: Array[Dictionary] = []
var _gen_torpedoes: Array[Dictionary] = []
var _gen_hs_cone: MeshInstance3D = null
var _gen_hs_mat: ShaderMaterial = null
var _gen_hs_flash: MeshInstance3D = null
var _gen_hs_flash_mat: ShaderMaterial = null
var _gen_rift_mesh: MeshInstance3D = null
var _gen_rift_mat: ShaderMaterial = null
var _gen_plumes: Node3D = null

# One-shot audio/flare milestone flags
var _fired_milestones: Dictionary = {}


# =============================================================================
# PUBLIC API
# =============================================================================

static func _smootherstep(u: float) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return c * c * c * (c * (c * 6.0 - 15.0) + 10.0)


static func _cine_ease(u: float, blend: float = 0.55) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return lerpf(c, _smootherstep(c), clampf(blend, 0.0, 1.0))


static func has_outro_for_theater(theater_id: String) -> bool:
	return THEATER_REG.is_supported(theater_id)


func set_hold_end_frame(hold: bool) -> void:
	_hold_end_frame = hold


func start_outro(battle_node: Node3D, theater_id: String, winner_faction: String, player_won: bool, player_ship_id: String) -> void:
	stop_and_cleanup()
	var tid: String = theater_id.strip_edges().to_lower()
	if not has_outro_for_theater(tid) or battle_node == null or not is_instance_valid(battle_node):
		return

	_battle = battle_node
	_theater_id = tid
	_winner = "empire" if winner_faction.strip_edges().to_lower() == "empire" else "alliance"
	_player_won = player_won
	_player_ship_id = player_ship_id.strip_edges().to_lower()
	_t = 0.0
	_act = 1
	_last_step_t = -1.0
	_active = true
	_skipped = false
	_finished = false
	_in_seek_preview = false
	_cam_has_prev = false
	_cam_prev_act = -1
	_cam_step_dt = 0.016
	_actor_count = 0
	_fired_milestones.clear()

	_cache_battle_refs()
	_lock_player_and_hud()
	_init_shared_resources()

	_outro_root = Node3D.new()
	_outro_root.name = "BattleOutroActors"
	add_child(_outro_root)

	if _theater_id == "geonosis":
		_gen_spec.clear()
		_gen_archetype = "geonosis_bespoke"
		_configure_geonosis_titles()
		_build_geonosis_outro()
	else:
		_gen_spec = THEATER_REG.get_spec(_theater_id, _winner)
		_gen_archetype = str(_gen_spec.get("archetype", "capital_kill"))
		_compute_theater_stage_anchor()
		_configure_generic_titles()
		_build_generic_outro()

	_build_cinematic_overlay()
	_in_seek_preview = true
	_apply_timeline(0.0, false)
	_in_seek_preview = false


func step(dt: float) -> bool:
	if not _active or _finished:
		return false
	if _skipped:
		if not _hold_end_frame:
			stop_and_cleanup()
		else:
			_finished = true
		return false
	var step_dt: float = clampf(dt, 0.0, 0.05)
	_cam_step_dt = step_dt
	var prev_t: float = _t
	_t = minf(_t + step_dt, OUTRO_DURATION)
	_in_seek_preview = false
	_apply_timeline(_t, true, prev_t)
	if _t >= OUTRO_DURATION:
		if _hold_end_frame:
			_finished = true
		else:
			stop_and_cleanup()
		return false
	return true


func seek_preview(t_sec: float) -> void:
	if not _active:
		return
	_t = clampf(t_sec, 0.0, OUTRO_DURATION)
	_last_step_t = _t
	_in_seek_preview = true
	_cam_has_prev = false
	_apply_timeline(_t, false)
	_in_seek_preview = false


func request_skip() -> bool:
	if not _active or _finished:
		return false
	if _t < SKIP_MIN_TIME:
		return false
	_skipped = true
	if _hold_end_frame:
		_finished = true
	else:
		stop_and_cleanup()
	return true


func is_active() -> bool:
	return _active and not _finished


func get_duration() -> float:
	return OUTRO_DURATION


func get_debug_state() -> Dictionary:
	return {
		"active": _active,
		"theater_id": _theater_id,
		"winner": _winner,
		"act": _act,
		"t": _t,
		"actors": _actor_count,
		"banner_title": _banner_title,
		"banner_sub": _banner_sub,
	}


func stop_and_cleanup() -> void:
	if _outro_root != null and is_instance_valid(_outro_root):
		_outro_root.queue_free()
	_outro_root = null

	if _ui_layer != null and is_instance_valid(_ui_layer):
		_ui_layer.queue_free()
	_ui_layer = null

	_bar_top = null
	_bar_bottom = null
	_vignette_rect = null
	_cut_flash_rect = null
	_banner_holder = null
	_banner_scrim_mat = null
	_banner_kicker_lbl = null
	_banner_title_lbl = null
	_banner_bar_mat = null
	_banner_sub_lbl = null
	_skip_lbl = null

	_rep_squad.clear()
	_rep_laat_beams.clear()
	_rep_spha_beams.clear()
	_rep_acclamators.clear()
	_rep_canyon_laats.clear()
	_rep_crater_plumes = null
	_cis_swarm.clear()
	_cis_flee_laats.clear()
	_cis_munificents.clear()
	_cis_orbit_droids.clear()
	_cis_escort_droids.clear()
	_cis_spha_wrecks.clear()
	_cis_liftoff_root = null
	_cis_liftoff_mats.clear()
	_cis_liftoff_light = null
	_cis_dust_rings.clear()
	_cis_acc_plumes = null
	_cis_ridge_plumes = null
	_cis_geo_rings = null
	_cis_missiles.clear()
	_fireballs.clear()
	_bolts.clear()
	_smoke_mm = null
	_smoke_mat = null
	_smoke_seeds.clear()
	_cine_light = null
	_gen_spec.clear()
	_gen_archetype = ""
	_gen_hero_squad.clear()
	_gen_foe_squad.clear()
	_gen_primary_cap = null
	_gen_secondary_caps.clear()
	_gen_debris.clear()
	_gen_props.clear()
	_gen_shockwaves.clear()
	_gen_superbeams.clear()
	_gen_torpedoes.clear()
	_gen_hs_cone = null
	_gen_hs_mat = null
	_gen_hs_flash = null
	_gen_hs_flash_mat = null
	_gen_rift_mesh = null
	_gen_rift_mat = null
	_gen_plumes = null
	_scarif_crash_tie = null
	_scarif_beach_wrecks.clear()
	_fired_milestones.clear()

	if _player != null and is_instance_valid(_player):
		if _adjusted_player_atmo:
			_player.global_position = _saved_player_pos
			if _atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.has_method("update_now"):
				_atmo_transition.call("update_now")
		_adjusted_player_atmo = false
		_player.set("suppress_cam_update", false)
		_player.set("_in_preview", false)
		_player.visible = _saved_player_visible
		if _cam != null and is_instance_valid(_cam):
			_cam.top_level = _saved_cam_top_level
			_cam.fov = _saved_cam_fov
			_cam.near = _saved_cam_near
			_cam.far = _saved_cam_far
			if not _saved_cam_top_level:
				_cam.transform = _saved_cam_xf
	# Guarantee 100% Bokeh DoF cleanup so outro CameraAttributes never leak into gameplay
	if _cam != null and is_instance_valid(_cam):
		if _outro_cam_attrs != null and _cam.attributes == _outro_cam_attrs:
			_cam.attributes = _saved_cam_attrs
	_outro_cam_attrs = null
	_saved_cam_attrs = null

	_active = false
	_finished = false
	_cam_has_prev = false
	_cam_prev_act = -1
	_actor_count = 0


# =============================================================================
# AUTOLOAD-SAFE ACCESSORS
# =============================================================================

func _get_ship_catalog() -> Node:
	return get_node_or_null("/root/ShipCatalog")


func _get_flight_audio() -> Node:
	return get_node_or_null("/root/FlightAudio")


func _get_cinema_fx() -> Node:
	return get_node_or_null("/root/CinemaFX")


func _get_squadron_state() -> Node:
	return get_node_or_null("/root/SquadronState")


# =============================================================================
# BATTLE NODE BINDING & RESOURCE INITIALIZATION
# =============================================================================

func _cache_battle_refs() -> void:
	_player = _battle.get("_player") as Node3D
	_surface_root = _battle.get("_surface_root") as Node3D
	_realworld_terrain = _battle.get("_realworld_terrain") as Node3D
	_hud = _battle.get("_hud") as Node
	_touch_controls = _battle.get("_touch_controls") as Node
	_lens_fx = _battle.get("_lens_fx") as Node
	_vfx = _battle.get("_vfx") as Node
	_atmo_transition = _battle.get("_atmo_transition") as Node
	_geo_core_ship = _battle.get("_geo_core_ship") as Node3D
	var origin_v: Variant = _battle.get("_geo_core_origin")
	if origin_v is Vector3:
		_geo_core_origin = origin_v as Vector3

	_geo_acc_west = null
	_geo_acc_east = null
	if _surface_root != null and is_instance_valid(_surface_root):
		_geo_acc_west = _surface_root.find_child("GeonosisLandedAcclamatorWest", true, false) as Node3D
		_geo_acc_east = _surface_root.find_child("GeonosisLandedAcclamatorEast", true, false) as Node3D

	_cam = null
	if _player != null and is_instance_valid(_player):
		if _player.has_method("get_active_camera"):
			_cam = _player.call("get_active_camera") as Camera3D
		if _cam == null:
			_cam = _player.get("camera") as Camera3D
	if _cam == null and get_viewport() != null:
		_cam = get_viewport().get_camera_3d()


func _should_enable_outro_bokeh() -> bool:
	if DisplayServer.get_name() == "headless":
		return false
	if OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("mobile"):
		return false
	var ss: Node = _get_squadron_state()
	if ss != null:
		if ss.has_method("is_mobile_mode") and bool(ss.call("is_mobile_mode")):
			return false
		var pc_q: String = str(ss.get("pc_gfx_quality")).strip_edges().to_lower()
		if pc_q != "" and pc_q != "ultra" and pc_q != "high":
			return false
	var vr: Node = get_node_or_null("/root/VRManager")
	if vr != null and vr.has_method("is_vr_or_preview") and bool(vr.call("is_vr_or_preview")):
		return false
	return true


func _lock_player_and_hud() -> void:
	_adjusted_player_atmo = false
	if _player != null and is_instance_valid(_player):
		_saved_player_visible = _player.visible
		_saved_player_pos = _player.global_position
		_player.set("suppress_cam_update", true)
		_player.set("_in_preview", true)
		_player.visible = false
		if _player.has_method("set_paused"):
			_player.call("set_paused", true)
	if _cam != null and is_instance_valid(_cam):
		_saved_cam_top_level = _cam.top_level
		_saved_cam_fov = _cam.fov
		_saved_cam_near = _cam.near
		_saved_cam_far = _cam.far
		_saved_cam_xf = _cam.transform
		_saved_cam_attrs = _cam.attributes
		_outro_cam_attrs = null
		if _should_enable_outro_bokeh():
			_outro_cam_attrs = CameraAttributesPractical.new()
			_outro_cam_attrs.dof_blur_near_enabled = false
			_outro_cam_attrs.dof_blur_far_enabled = true
			_outro_cam_attrs.dof_blur_far_distance = 160.0
			_outro_cam_attrs.dof_blur_far_transition = 95.0
			_outro_cam_attrs.dof_blur_amount = 0.045
			_cam.attributes = _outro_cam_attrs
		_cam.top_level = true
		_cam.near = 0.45
		_cam.far = 28000.0
	if _hud != null and is_instance_valid(_hud) and _hud.has_method("set_cinematic_hud_hidden"):
		_hud.call("set_cinematic_hud_hidden", true)
	if _touch_controls != null and is_instance_valid(_touch_controls) and _touch_controls.has_method("set_suppressed"):
		_touch_controls.call("set_suppressed", true)


func _init_shared_resources() -> void:
	if _sh_fireball == null:
		_sh_fireball = Shader.new(); _sh_fireball.code = OUTRO_FIREBALL_SHADER
	if _sh_halo == null:
		_sh_halo = Shader.new(); _sh_halo.code = OUTRO_HALO_SHADER
	if _sh_beam == null:
		_sh_beam = Shader.new(); _sh_beam.code = OUTRO_BEAM_SHADER
	if _sh_liftoff == null:
		_sh_liftoff = Shader.new(); _sh_liftoff.code = LIFTOFF_PLUME_SHADER
	if _sh_dust_ring == null:
		_sh_dust_ring = Shader.new(); _sh_dust_ring.code = DUST_RING_SHADER
	if _sh_missile_smoke == null:
		_sh_missile_smoke = Shader.new(); _sh_missile_smoke.code = MISSILE_SMOKE_SHADER
	if _sh_smoke_puff == null:
		_sh_smoke_puff = Shader.new(); _sh_smoke_puff.code = SMOKE_PUFF_SHADER
	if _sh_geo_rings == null:
		_sh_geo_rings = Shader.new(); _sh_geo_rings.code = GEO_PLANETARY_RINGS_SHADER
	if _sh_shockwave == null:
		_sh_shockwave = Shader.new(); _sh_shockwave.code = OUTRO_SHOCKWAVE_RING_SHADER
	if _sh_hyperspace == null:
		_sh_hyperspace = Shader.new(); _sh_hyperspace.code = OUTRO_HYPERSPACE_STREAK_SHADER
	if _sh_superlaser == null:
		_sh_superlaser = Shader.new(); _sh_superlaser.code = OUTRO_SUPERLASER_SHADER
	if _sh_rift == null:
		_sh_rift = Shader.new(); _sh_rift.code = OUTRO_RIFT_GLOW_SHADER
	if _mesh_sphere_hi == null:
		_mesh_sphere_hi = SphereMesh.new()
		_mesh_sphere_hi.radius = 1.0
		_mesh_sphere_hi.height = 2.0
		_mesh_sphere_hi.radial_segments = 32
		_mesh_sphere_hi.rings = 20
	if _mesh_quad == null:
		_mesh_quad = QuadMesh.new()
		_mesh_quad.size = Vector2(2.0, 2.0)
	if _mesh_cyl == null:
		_mesh_cyl = CylinderMesh.new()
		_mesh_cyl.top_radius = 1.0
		_mesh_cyl.bottom_radius = 1.0
		_mesh_cyl.height = 1.0
		_mesh_cyl.radial_segments = 24
	if _mesh_plane == null:
		_mesh_plane = PlaneMesh.new()
		_mesh_plane.size = Vector2(2.0, 2.0)


func _sample_geo_y(wx: float, wz: float) -> float:
	if _battle != null and is_instance_valid(_battle) and _battle.has_method("_sample_geonosis_canyon_y"):
		return float(_battle.call("_sample_geonosis_canyon_y", wx, wz))
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and _realworld_terrain.has_method("sample_height"):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	return -95.0


func _configure_geonosis_titles() -> void:
	_banner_kicker = "BATTLE OF GEONOSIS"
	if _winner == "alliance":
		_banner_title = "REPUBLIC VICTORY"
		_banner_sub = "CORE SHIP DESTROYED - THE REPUBLIC ADVANCES"
	else:
		_banner_title = "SEPARATIST VICTORY"
		_banner_sub = "REPUBLIC ASSAULT BROKEN - CORE SHIP ESCAPING"


# =============================================================================
# BATTLEFRONT II 2.35:1 CINEMATIC OVERLAY (CanvasLayer 48)
# =============================================================================

func _build_cinematic_overlay() -> void:
	_ui_layer = CanvasLayer.new()
	_ui_layer.name = "BattleOutroCinemaUI"
	_ui_layer.layer = 48
	add_child(_ui_layer)

	# 1. Soft cinema edge vignette (zero screen-texture read)
	_vignette_rect = ColorRect.new()
	_vignette_rect.name = "CinemaVignette"
	_vignette_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_vignette_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var vsh := Shader.new()
	vsh.code = UI_VIGNETTE_SHADER
	var vmat := ShaderMaterial.new()
	vmat.shader = vsh
	vmat.set_shader_parameter("strength", 0.34)
	_vignette_rect.material = vmat
	_ui_layer.add_child(_vignette_rect)

	# 2. Micro cross-dip / flash between acts (0.14s)
	_cut_flash_rect = ColorRect.new()
	_cut_flash_rect.name = "ActCutDip"
	_cut_flash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_cut_flash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_cut_flash_rect.color = Color(0.02, 0.015, 0.012, 0.0)
	_ui_layer.add_child(_cut_flash_rect)

	# 3. 2.35:1 anamorphic letterbox bars (slide in over 0.35s)
	_bar_top = ColorRect.new()
	_bar_top.name = "LetterboxTop"
	_bar_top.color = Color(0.0, 0.0, 0.0, 1.0)
	_bar_top.anchor_left = 0.0
	_bar_top.anchor_right = 1.0
	_bar_top.anchor_top = 0.0
	_bar_top.anchor_bottom = 0.0
	_bar_top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_layer.add_child(_bar_top)

	_bar_bottom = ColorRect.new()
	_bar_bottom.name = "LetterboxBottom"
	_bar_bottom.color = Color(0.0, 0.0, 0.0, 1.0)
	_bar_bottom.anchor_left = 0.0
	_bar_bottom.anchor_right = 1.0
	_bar_bottom.anchor_top = 1.0
	_bar_bottom.anchor_bottom = 1.0
	_bar_bottom.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_layer.add_child(_bar_bottom)

	# 4. Iconic Battlefront II Victory Title Reveal Block (lower-center cinema safe band)
	_banner_holder = Control.new()
	_banner_holder.name = "VictoryBannerHolder"
	_banner_holder.anchor_left = 0.08
	_banner_holder.anchor_right = 0.92
	_banner_holder.anchor_top = 0.655
	_banner_holder.anchor_bottom = 0.855
	_banner_holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_banner_holder.modulate = Color(1.0, 1.0, 1.0, 0.0)
	_ui_layer.add_child(_banner_holder)

	var scrim := ColorRect.new()
	scrim.name = "BannerScrim"
	scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var ssh := Shader.new()
	ssh.code = UI_TITLE_SCRIM_SHADER
	_banner_scrim_mat = ShaderMaterial.new()
	_banner_scrim_mat.shader = ssh
	_banner_scrim_mat.set_shader_parameter("scrim_alpha", 0.68 if _theater_id != "geonosis" else 0.56)
	scrim.material = _banner_scrim_mat
	_banner_holder.add_child(scrim)

	var vbox := VBoxContainer.new()
	vbox.name = "BannerVBox"
	vbox.set_anchors_preset(Control.PRESET_FULL_RECT)
	vbox.alignment = BoxContainer.ALIGNMENT_CENTER
	vbox.add_theme_constant_override("separation", 5)
	vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_banner_holder.add_child(vbox)

	var is_rep: bool = (_winner == "alliance")
	var kicker_col: Color = Color(0.66, 0.88, 1.0, 0.92) if is_rep else Color(1.0, 0.64, 0.44, 0.92)
	var title_col: Color = Color(0.95, 0.98, 1.0, 1.0) if is_rep else Color(1.0, 0.94, 0.88, 1.0)
	var shadow_col: Color = Color(0.06, 0.24, 0.42, 0.92) if is_rep else Color(0.42, 0.08, 0.04, 0.94)
	var sub_col: Color = Color(0.86, 0.93, 1.0, 0.95) if is_rep else Color(1.0, 0.82, 0.72, 0.95)
	var bar_core_c: Color = Color(0.88, 0.98, 1.0, 1.0) if is_rep else Color(1.0, 0.90, 0.74, 1.0)
	var bar_edge_c: Color = Color(0.26, 0.80, 1.0, 0.98) if is_rep else Color(1.0, 0.30, 0.14, 0.98)
	if _theater_id != "geonosis" and _gen_spec.has("theme"):
		var th: Dictionary = _gen_spec["theme"] as Dictionary
		kicker_col = th.get("kicker_col", kicker_col) as Color
		title_col = th.get("title_col", title_col) as Color
		shadow_col = th.get("shadow_col", shadow_col) as Color
		sub_col = th.get("sub_col", sub_col) as Color
		bar_core_c = th.get("bar_core", bar_core_c) as Color
		bar_edge_c = th.get("bar_edge", bar_edge_c) as Color

	var base_font: Font = ThemeDB.fallback_font
	var kicker_font := FontVariation.new()
	if base_font != null:
		kicker_font.base_font = base_font
	kicker_font.spacing_glyph = 5

	var title_font := FontVariation.new()
	if base_font != null:
		title_font.base_font = base_font
	title_font.spacing_glyph = 9
	title_font.variation_embolden = 0.38

	var sub_font := FontVariation.new()
	if base_font != null:
		sub_font.base_font = base_font
	sub_font.spacing_glyph = 4
	sub_font.variation_embolden = 0.14

	_banner_kicker_lbl = Label.new()
	_banner_kicker_lbl.text = _banner_kicker
	_banner_kicker_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner_kicker_lbl.add_theme_font_override("font", kicker_font)
	_banner_kicker_lbl.add_theme_font_size_override("font_size", 13)
	_banner_kicker_lbl.add_theme_color_override("font_color", kicker_col)
	_banner_kicker_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.85))
	_banner_kicker_lbl.add_theme_constant_override("shadow_offset_x", 0)
	_banner_kicker_lbl.add_theme_constant_override("shadow_offset_y", 2)
	vbox.add_child(_banner_kicker_lbl)

	_banner_title_lbl = Label.new()
	_banner_title_lbl.text = _banner_title
	_banner_title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner_title_lbl.add_theme_font_override("font", title_font)
	_banner_title_lbl.add_theme_font_size_override("font_size", 50)
	_banner_title_lbl.add_theme_color_override("font_color", title_col)
	_banner_title_lbl.add_theme_color_override("font_shadow_color", shadow_col)
	_banner_title_lbl.add_theme_constant_override("shadow_offset_x", 0)
	_banner_title_lbl.add_theme_constant_override("shadow_offset_y", 3)
	_banner_title_lbl.add_theme_constant_override("shadow_outline_size", 6)
	vbox.add_child(_banner_title_lbl)

	# Crisp thin tapered horizontal accent bar
	var bar_wrap := CenterContainer.new()
	bar_wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vbox.add_child(bar_wrap)

	var bar_rect := ColorRect.new()
	bar_rect.name = "TaperedAccentBar"
	bar_rect.custom_minimum_size = Vector2(640.0, 10.0)
	bar_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var bsh := Shader.new()
	bsh.code = UI_TAPERED_BAR_SHADER
	_banner_bar_mat = ShaderMaterial.new()
	_banner_bar_mat.shader = bsh
	_banner_bar_mat.set_shader_parameter("bar_core", bar_core_c)
	_banner_bar_mat.set_shader_parameter("bar_edge", bar_edge_c)
	_banner_bar_mat.set_shader_parameter("reveal", 0.0)
	bar_rect.material = _banner_bar_mat
	bar_wrap.add_child(bar_rect)

	_banner_sub_lbl = Label.new()
	_banner_sub_lbl.text = _banner_sub
	_banner_sub_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_banner_sub_lbl.add_theme_font_override("font", sub_font)
	_banner_sub_lbl.add_theme_font_size_override("font_size", 16)
	_banner_sub_lbl.add_theme_color_override("font_color", sub_col)
	_banner_sub_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.90))
	_banner_sub_lbl.add_theme_constant_override("shadow_offset_x", 0)
	_banner_sub_lbl.add_theme_constant_override("shadow_offset_y", 2)
	vbox.add_child(_banner_sub_lbl)

	# 5. Subtle corner skip hint inside bottom letterbox bar (visible after t >= 2.0s)
	var skip_font := FontVariation.new()
	if base_font != null:
		skip_font.base_font = base_font
	skip_font.spacing_glyph = 3
	_skip_lbl = Label.new()
	_skip_lbl.name = "SkipHintLabel"
	_skip_lbl.text = "[SPACE / CROSS] SKIP"
	_skip_lbl.anchor_left = 0.68
	_skip_lbl.anchor_right = 0.975
	_skip_lbl.anchor_top = 0.915
	_skip_lbl.anchor_bottom = 0.975
	_skip_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_skip_lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_skip_lbl.add_theme_font_override("font", skip_font)
	_skip_lbl.add_theme_font_size_override("font_size", 13)
	_skip_lbl.add_theme_color_override("font_color", Color(0.84, 0.88, 0.94, 0.0))
	_skip_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_layer.add_child(_skip_lbl)


func _update_cinematic_overlay(t: float) -> void:
	if _ui_layer == null or not is_instance_valid(_ui_layer):
		return

	# Letterbox bars smooth quintic slide-in over 0.35s (no double fade-in or outro-end fade-to-black; StarWarsWipe owns transitions!)
	var lb_u: float = clampf(t / LETTERBOX_IN_DUR, 0.0, 1.0)
	var lb_ease: float = _smootherstep(lb_u)
	var bar_f: float = LETTERBOX_BAR_FRAC * lb_ease
	if _bar_top != null:
		_bar_top.anchor_bottom = bar_f
	if _bar_bottom != null:
		_bar_bottom.anchor_top = 1.0 - bar_f

	# Subtle C2-smooth micro cross-dip strictly between Act 1->2 and Act 2->3 (never at outro start or end)
	var cut1: float = (REP_ACT1_END if _winner == "alliance" else CIS_ACT1_END) if _theater_id == "geonosis" else GEN_ACT1_END
	var cut2: float = (REP_ACT2_END if _winner == "alliance" else CIS_ACT2_END) if _theater_id == "geonosis" else GEN_ACT2_END
	var d_cut: float = minf(absf(t - cut1), absf(t - cut2))
	var dip_a: float = 0.0
	if d_cut < CUT_FLASH_HALF_DUR:
		dip_a = _smootherstep(1.0 - d_cut / CUT_FLASH_HALF_DUR) * 0.68
	if _cut_flash_rect != null:
		_cut_flash_rect.color = Color(0.025, 0.020, 0.016, dip_a)

	# Act 3 Battlefront II Victory Banner Reveal (t = 6.6..9.5s)
	var b_u: float = clampf((t - BANNER_REVEAL_START) / BANNER_REVEAL_DUR, 0.0, 1.0)
	var b_ease: float = _smootherstep(b_u)
	if _banner_holder != null:
		_banner_holder.visible = b_u > 0.002
		_banner_holder.modulate = Color(1.0, 1.0, 1.0, b_ease)
	if _banner_bar_mat != null:
		var bar_rev: float = _smootherstep((t - (BANNER_REVEAL_START + 0.10)) / 0.55)
		_banner_bar_mat.set_shader_parameter("reveal", bar_rev)

	# Subtle corner skip hint after t >= 2.0s
	if _skip_lbl != null:
		var sk_u: float = _smootherstep((t - SKIP_MIN_TIME) / 0.45)
		_skip_lbl.add_theme_color_override("font_color", Color(0.84, 0.88, 0.94, sk_u * 0.72))


# =============================================================================
# SHIP & VFX FACTORY HELPERS (100% REAL GLB ASSETS + MULTI-LAYER SHADER VFX)
# =============================================================================

func _spawn_fighter_glb(ship_id: String, scale_mul: float = 1.0, label: String = "OutroShip") -> Node3D:
	var sc := _get_ship_catalog()
	var root := Node3D.new()
	root.name = label
	_outro_root.add_child(root)
	_actor_count += 1
	if sc == null:
		return root

	var sid: String = ship_id
	var spec: Dictionary = sc.call("get_ship", sid) as Dictionary
	if spec.is_empty():
		sid = "delta7b" if _winner == "alliance" else "vulture"
		spec = sc.call("get_ship", sid) as Dictionary
	var glb_path: String = str(spec.get("glb", ""))
	var ext: float = float(spec.get("extent", 11.0)) * scale_mul
	var rot_y: float = float(spec.get("rot_y", 180.0))
	if not glb_path.is_empty() and ResourceLoader.exists(glb_path):
		var mdl: Node3D = sc.call("instantiate_glb", glb_path, ext, rot_y, true, spec, true) as Node3D
		if mdl != null:
			root.add_child(mdl)
	return root


func _spawn_capital_glb(glb_path: String, extent: float, faction: String, label: String) -> Node3D:
	var sc := _get_ship_catalog()
	var root := Node3D.new()
	root.name = label
	_outro_root.add_child(root)
	_actor_count += 1
	if sc == null or not ResourceLoader.exists(glb_path):
		return root
	var cap: Node3D = sc.call("instantiate_glb", glb_path, extent, 180.0, false) as Node3D
	if cap != null:
		root.add_child(cap)
		if sc.has_method("attach_capital_engine_glows"):
			sc.call("attach_capital_engine_glows", cap, glb_path, extent, faction)
	return root


func _spawn_fireball_actor(pos: Vector3, max_radius: float, t_start: float, dur: float, seed_v: float, act_mask: int, flame_c: Color = Color(1.0, 0.44, 0.10)) -> Dictionary:
	var holder := Node3D.new()
	holder.name = "OutroFireball"
	holder.position = pos
	holder.visible = false
	_outro_root.add_child(holder)

	var fmat := ShaderMaterial.new()
	fmat.shader = _sh_fireball
	fmat.set_shader_parameter("prog", 0.35)
	fmat.set_shader_parameter("seed_v", seed_v)
	fmat.set_shader_parameter("flame_col", flame_c)
	fmat.set_shader_parameter("intensity", 4.4)

	var core_mi := MeshInstance3D.new()
	core_mi.mesh = _mesh_sphere_hi
	core_mi.material_override = fmat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core_mi)

	var hmat := ShaderMaterial.new()
	hmat.shader = _sh_halo
	hmat.set_shader_parameter("halo_col", Color(1.0, 0.58, 0.18))
	hmat.set_shader_parameter("gain", 3.0)
	hmat.set_shader_parameter("alpha_mul", 0.85)

	var halo_mi := MeshInstance3D.new()
	halo_mi.mesh = _mesh_quad
	halo_mi.material_override = hmat
	halo_mi.scale = Vector3.ONE * 2.15
	halo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(halo_mi)

	var entry := {
		"node": holder,
		"core_mi": core_mi,
		"fmat": fmat,
		"hmat": hmat,
		"base_pos": pos,
		"max_r": max_radius,
		"t0": t_start,
		"dur": maxf(0.4, dur),
		"seed": seed_v,
		"act_mask": act_mask,
	}
	_fireballs.append(entry)
	return entry


func _spawn_beam_cylinder(beam_col: Color, core_col: Color, radius: float, intensity: float = 3.8) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _sh_beam
	mat.set_shader_parameter("beam_col", beam_col)
	mat.set_shader_parameter("core_col", core_col)
	mat.set_shader_parameter("intensity", intensity)
	var mi := MeshInstance3D.new()
	mi.mesh = _mesh_cyl
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.visible = false
	_outro_root.add_child(mi)
	return {"node": mi, "mat": mat, "radius": radius}


func _orient_cyl(mi: MeshInstance3D, p0: Vector3, p1: Vector3, radius: float) -> void:
	var dv: Vector3 = p1 - p0
	var ln: float = dv.length()
	if ln < 0.05:
		mi.visible = false
		return
	var up_n: Vector3 = dv / ln
	var ref_v: Vector3 = Vector3.RIGHT if absf(up_n.dot(Vector3.UP)) > 0.96 else Vector3.UP
	var x_v: Vector3 = up_n.cross(ref_v).normalized()
	var z_v: Vector3 = x_v.cross(up_n).normalized()
	mi.global_transform = Transform3D(Basis(x_v * radius, up_n * ln, z_v * radius), (p0 + p1) * 0.5)


func _spawn_bolt_actor(p0: Vector3, p1: Vector3, col: Color, t0: float, period: float, speed_dur: float, radius: float, bolt_len: float, act_mask: int) -> void:
	var bm := _spawn_beam_cylinder(col, Color(0.95, 0.99, 1.0), radius, 4.8)
	bm["p0"] = p0
	bm["p1"] = p1
	bm["t0"] = t0
	bm["period"] = maxf(0.35, period)
	bm["dur"] = maxf(0.18, speed_dur)
	bm["len"] = bolt_len
	bm["act_mask"] = act_mask
	_bolts.append(bm)


func _build_smoke_multimesh(max_puffs: int) -> void:
	_smoke_mat = ShaderMaterial.new()
	_smoke_mat.shader = _sh_smoke_puff
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = _mesh_quad
	mm.instance_count = max_puffs
	_smoke_mm = MultiMeshInstance3D.new()
	_smoke_mm.name = "OutroDynamicSmoke"
	_smoke_mm.multimesh = mm
	_smoke_mm.material_override = _smoke_mat
	_smoke_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_smoke_mm.custom_aabb = AABB(Vector3(-3500.0, -600.0, -3500.0), Vector3(7000.0, 2600.0, 7000.0))
	_outro_root.add_child(_smoke_mm)


func _bezier3(p0: Vector3, c1: Vector3, c2: Vector3, p1: Vector3, u: float) -> Vector3:
	var iv: float = 1.0 - u
	return iv * iv * iv * p0 + 3.0 * iv * iv * u * c1 + 3.0 * iv * u * u * c2 + u * u * u * p1


func _bezier3_tangent(p0: Vector3, c1: Vector3, c2: Vector3, p1: Vector3, u: float) -> Vector3:
	var uc: float = clampf(u, 0.0, 1.0)
	var iv: float = 1.0 - uc
	var d: Vector3 = 3.0 * iv * iv * (c1 - p0) + 6.0 * iv * uc * (c2 - c1) + 3.0 * uc * uc * (p1 - c2)
	if d.length_squared() < 0.0001:
		var fallback: Vector3 = p1 - p0
		return fallback.normalized() if fallback.length_squared() > 0.0001 else Vector3.FORWARD
	return d.normalized()


func _safe_look_at_from_position(node: Node3D, pos: Vector3, target: Vector3, up_v: Vector3 = Vector3.UP) -> void:
	if node == null or not is_instance_valid(node):
		return
	var diff: Vector3 = target - pos
	if diff.length_squared() <= 0.01:
		node.global_position = pos
		return
	var dir_n: Vector3 = diff.normalized()
	var up_n: Vector3 = up_v.normalized() if up_v.length_squared() > 0.0001 else Vector3.UP
	if absf(dir_n.dot(up_n)) > 0.985:
		up_n = Vector3.RIGHT if absf(dir_n.dot(Vector3.RIGHT)) < 0.9 else Vector3.FORWARD
	node.look_at_from_position(pos, target, up_n)


func _build_geonosis_planetary_rings() -> MeshInstance3D:
	# High-resolution 96-segment curved planetary ring band arched across the Geonosis upper sky
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 96
	var r_in: float = 3600.0
	var r_out: float = 5900.0
	var a_start: float = deg_to_rad(-125.0)
	var a_end: float = deg_to_rad(50.0)
	for i in range(segs):
		var u0: float = float(i) / float(segs)
		var u1: float = float(i + 1) / float(segs)
		var a0: float = lerpf(a_start, a_end, u0)
		var a1: float = lerpf(a_start, a_end, u1)
		var p00 := Vector3(cos(a0) * r_in, 0.0, sin(a0) * r_in)
		var p01 := Vector3(cos(a0) * r_out, 0.0, sin(a0) * r_out)
		var p10 := Vector3(cos(a1) * r_in, 0.0, sin(a1) * r_in)
		var p11 := Vector3(cos(a1) * r_out, 0.0, sin(a1) * r_out)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p00)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u0, 1.0)); st.add_vertex(p01)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u1, 1.0)); st.add_vertex(p11)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u0, 0.0)); st.add_vertex(p00)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u1, 1.0)); st.add_vertex(p11)
		st.set_normal(Vector3.UP); st.set_uv(Vector2(u1, 0.0)); st.add_vertex(p10)

	var mi := MeshInstance3D.new()
	mi.name = "GeonosisOrbitalRingsArc"
	mi.mesh = st.commit()
	var rmat := ShaderMaterial.new()
	rmat.shader = _sh_geo_rings
	rmat.set_shader_parameter("alpha_gain", 0.72)
	mi.material_override = rmat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_outro_root.add_child(mi)
	_actor_count += 1
	return mi


func _tint_wreck_dark(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_color = dup.albedo_color * Color(0.32, 0.27, 0.25)
					dup.roughness = 0.92
					mi.set_surface_override_material(s, dup)
				elif mat is ShaderMaterial:
					var dup_s := mat.duplicate() as ShaderMaterial
					dup_s.set_shader_parameter("albedo_tint", Color(0.26, 0.21, 0.19))
					mi.set_surface_override_material(s, dup_s)
	for ch in node.get_children():
		_tint_wreck_dark(ch)


# =============================================================================
# GEONOSIS OUTRO BUILDERS (REPUBLIC & CIS)
# =============================================================================

func _pick_republic_trio() -> Array[String]:
	var sc := _get_ship_catalog()
	var lead: String = "delta7b"
	if _player_won and not _player_ship_id.is_empty() and sc != null:
		var ps: Dictionary = sc.call("get_ship", _player_ship_id) as Dictionary
		if not ps.is_empty() and str(ps.get("faction", "")) == "alliance":
			lead = _player_ship_id
	var candidates: Array[String] = ["delta7b", "arc170", "v19", "btlb_ywing", "eta2_obiwan"]
	var trio: Array[String] = [lead]
	for cid in candidates:
		if trio.size() >= 3:
			break
		if cid != lead:
			trio.append(cid)
	return trio


func _pick_cis_swarm_ids() -> Array[String]:
	var sc := _get_ship_catalog()
	var lead: String = "tridroid"
	if _player_won and not _player_ship_id.is_empty() and sc != null:
		var ps: Dictionary = sc.call("get_ship", _player_ship_id) as Dictionary
		if not ps.is_empty() and str(ps.get("faction", "")) == "empire":
			lead = _player_ship_id
	return [
		lead,
		"nantex",
		"nantex",
		"vulture",
		"vulture",
		"tridroid" if lead != "tridroid" else "hyena",
		"vulture",
	]


func _resolve_republic_cruiser_glb() -> String:
	if ResourceLoader.exists("res://assets/env/acclamator_aaa.glb"):
		return "res://assets/env/acclamator_aaa.glb"
	if ResourceLoader.exists("res://assets/og/acclamator.glb"):
		return "res://assets/og/acclamator.glb"
	if ResourceLoader.exists("res://assets/fotg/venator_republic.glb"):
		return "res://assets/fotg/venator_republic.glb"
	return "res://assets/fotg/venator.glb"


func _build_geonosis_outro() -> void:
	_cine_light = OmniLight3D.new()
	_cine_light.name = "OutroExplosionLight"
	_cine_light.light_color = Color(1.0, 0.56, 0.18)
	_cine_light.light_energy = 0.0
	_cine_light.omni_range = 750.0
	_cine_light.omni_attenuation = 1.4
	_outro_root.add_child(_cine_light)

	if _winner == "alliance":
		_build_geonosis_republic_actors()
	else:
		_build_geonosis_cis_actors()


func _build_geonosis_republic_actors() -> void:
	# Trigger native Core Ship crash hook on battle_node cleanly
	if _battle != null and _battle.has_method("trigger_geonosis_core_crash"):
		_battle.call("trigger_geonosis_core_crash", 0.0)
	if _hud != null and is_instance_valid(_hud) and _hud.has_method("set_cinematic_hud_hidden"):
		_hud.call("set_cinematic_hud_hidden", true)

	# 1. Act 1 AT-AP cyan mass-driver bolts streaking from South Ridge walkers into the Core Ship!
	var ataps_v: Variant = _battle.get("_geo_ataps")
	var core_aim_base: Vector3 = _geo_core_origin + Vector3(0.0, -75.0, 120.0)
	if ataps_v is Array and not (ataps_v as Array).is_empty():
		var ataps: Array = ataps_v as Array
		for ai in range(ataps.size()):
			var apd: Dictionary = ataps[ai] as Dictionary
			var muz: Vector3 = apd.get("muzzle", Vector3(175.0, -40.0, 240.0)) as Vector3
			var aim_p: Vector3 = core_aim_base + Vector3(-110.0 + float(ai) * 72.0, -35.0 + float(ai % 2) * 55.0, 40.0)
			_spawn_bolt_actor(muz, aim_p, Color(0.18, 0.86, 1.0), float(ai) * 0.24, 0.92, 0.72, 1.35, 95.0, 1)
			_spawn_bolt_actor(muz, aim_p + Vector3(25.0, 30.0, 0.0), Color(0.28, 0.92, 1.0), 0.45 + float(ai) * 0.22, 0.92, 0.68, 1.15, 85.0, 1)
	else:
		for fi in range(4):
			var mx: float = -240.0 + float(fi) * 165.0
			var muz_f := Vector3(mx, _sample_geo_y(mx, 260.0) + 16.0, 260.0)
			_spawn_bolt_actor(muz_f, core_aim_base + Vector3(mx * 0.3, -40.0, 40.0), Color(0.18, 0.86, 1.0), float(fi) * 0.22, 0.85, 0.70, 1.35, 95.0, 1)

	# 1b. Dedicated Act 1 electric-cyan SPHA-T Overcharge Beams slicing continuously into the collapsing Core Ship!
	var spha_v: Variant = _battle.get("_geo_spha_beams")
	if spha_v is Array and not (spha_v as Array).is_empty():
		for sb_v in (spha_v as Array):
			var sbd: Dictionary = sb_v as Dictionary
			var sp0: Vector3 = sbd.get("p0", Vector3(95.0, -30.0, 335.0)) as Vector3
			var soff: Vector3 = sbd.get("off", Vector3(0.0, -110.0, 260.0)) as Vector3
			var b_core := _spawn_beam_cylinder(Color(0.06, 0.72, 1.0), Color(0.84, 0.98, 1.0), 1.35, 4.2)
			var b_sh := _spawn_beam_cylinder(Color(0.02, 0.44, 1.0), Color(0.36, 0.86, 1.0), 3.4, 1.6)
			var f_hmat := ShaderMaterial.new()
			f_hmat.shader = _sh_halo
			f_hmat.set_shader_parameter("halo_col", Color(0.24, 0.84, 1.0))
			f_hmat.set_shader_parameter("gain", 3.6)
			f_hmat.set_shader_parameter("alpha_mul", 0.92)
			var f_halo := MeshInstance3D.new()
			f_halo.mesh = _mesh_quad
			f_halo.material_override = f_hmat
			f_halo.scale = Vector3.ONE * 46.0
			f_halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			f_halo.visible = false
			_outro_root.add_child(f_halo)
			_rep_spha_beams.append({
				"p0": sp0, "off": soff,
				"core": b_core, "sheath": b_sh, "flare": f_halo,
			})

	# 2. Chained volumetric equatorial fireballs on the crashing Core Ship (Act 1 + glowing afterburn Act 2/3)
	var eq_specs: Array = [
		[Vector3(-125.0, -68.0, 235.0), 76.0, 0.55, 2.0, 1.3],
		[Vector3(48.0, -96.0, 258.0), 92.0, 1.15, 2.1, 2.7],
		[Vector3(165.0, -45.0, 210.0), 82.0, 1.55, 2.0, 4.1],
		[Vector3(-42.0, -18.0, 268.0), 104.0, 1.95, 2.1, 5.9],
		[Vector3(96.0, 32.0, 230.0), 96.0, 2.20, 2.1, 7.4],
		[Vector3(-148.0, -135.0, 195.0), 124.0, 2.40, 2.4, 9.2],
		[Vector3(24.0, -152.0, 240.0), 148.0, 2.50, 2.7, 11.6],
		[Vector3(172.0, -118.0, 178.0), 132.0, 2.62, 2.5, 13.8],
	]
	for es in eq_specs:
		var fb := _spawn_fireball_actor(_geo_core_origin + (es[0] as Vector3), float(es[1]), float(es[2]), float(es[3]), float(es[4]), 7)
		fb["core_local_off"] = es[0] as Vector3

	# Persistent volumetric smoke columns rising from crashed Core Ship crater (Acts 2 & 3)
	var cfx := _get_cinema_fx()
	var impact_ground_y: float = _sample_geo_y(_geo_core_origin.x, _geo_core_origin.z)
	if cfx != null and cfx.has_method("build_volumetric_billow_plumes"):
		var crater_pts: Array = [
			Vector3(_geo_core_origin.x - 135.0, impact_ground_y + 24.0, _geo_core_origin.z + 120.0),
			Vector3(_geo_core_origin.x + 25.0, impact_ground_y + 38.0, _geo_core_origin.z + 85.0),
			Vector3(_geo_core_origin.x + 155.0, impact_ground_y + 26.0, _geo_core_origin.z + 40.0),
			Vector3(_geo_core_origin.x - 40.0, impact_ground_y + 60.0, _geo_core_origin.z - 90.0),
		]
		_rep_crater_plumes = cfx.call(
			"build_volumetric_billow_plumes",
			crater_pts,
			[760.0, 920.0, 720.0, 840.0],
			[105.0, 128.0, 96.0, 112.0],
			Color(0.14, 0.11, 0.10),
			Color(1.0, 0.50, 0.14),
			Vector3(0.86, 0.0, 0.48),
			701
		) as Node3D
		if _rep_crater_plumes != null:
			_rep_crater_plumes.visible = false
			_outro_root.add_child(_rep_crater_plumes)

	# 3. 2 distant mid-canyon LAAT/i Gunships for Act 1 parallax depth
	for ci in range(2):
		var c_laat := _spawn_fighter_glb("laat", 1.15, "OutroRepCanyonLaat_%d" % ci)
		_rep_canyon_laats.append({"node": c_laat, "idx": ci})

	# 4. Act 2 & Act 3 Hero 5-Ship Republic Victory Formation:
	#    Lead + 2 Wingmen fighters + 2 LAAT/i Gunships sweeping emerald wingtip beams!
	var trio: Array[String] = _pick_republic_trio()
	var squad_specs: Array = [
		{"id": trio[0], "role": "lead", "scale": 1.32, "off": Vector3(0.0, 2.0, 0.0), "bank": -0.22},
		{"id": trio[1], "role": "wing_l", "scale": 1.18, "off": Vector3(-20.0, 7.0, 14.0), "bank": -0.28},
		{"id": trio[2], "role": "wing_r", "scale": 1.20, "off": Vector3(20.0, -3.5, 12.0), "bank": -0.18},
		{"id": "laat", "role": "laat_l", "scale": 1.18, "off": Vector3(-34.0, -8.5, 26.0), "bank": -0.15},
		{"id": "laat", "role": "laat_r", "scale": 1.18, "off": Vector3(36.0, -7.5, 24.0), "bank": -0.14},
	]
	for s_i in range(squad_specs.size()):
		var sd: Dictionary = squad_specs[s_i]
		var ship_n := _spawn_fighter_glb(str(sd["id"]), float(sd["scale"]), "OutroRepHero_%d" % s_i)
		ship_n.visible = false
		var entry := {
			"node": ship_n,
			"id": str(sd["id"]),
			"role": str(sd["role"]),
			"off": sd["off"] as Vector3,
			"bank": float(sd["bank"]),
			"idx": s_i,
		}
		_rep_squad.append(entry)
		# Crisp saturated Attack of the Clones emerald composite wingtip beams on both LAAT/i Gunships
		if str(sd["role"]).begins_with("laat"):
			for side_s in [-1.0, 1.0]:
				var lb := _spawn_beam_cylinder(Color(0.05, 0.98, 0.24), Color(0.62, 1.0, 0.68), 0.32, 2.7)
				lb["owner_idx"] = s_i
				lb["side"] = side_s
				_rep_laat_beams.append(lb)

	# Celebratory green/blue blaster streaks fired by Republic squadron in Act 2!
	var streak_cols: Array[Color] = [
		Color(0.24, 1.0, 0.42),
		Color(0.20, 0.80, 1.0),
		Color(0.26, 0.88, 1.0),
		Color(0.24, 1.0, 0.44),
		Color(0.22, 0.84, 1.0),
		Color(0.26, 1.0, 0.46),
	]
	for bi in range(6):
		var b_ent := _spawn_beam_cylinder(streak_cols[bi], Color(0.95, 1.0, 0.98), 0.38, 5.2)
		b_ent["dynamic_squad_idx"] = bi % 3
		b_ent["side_sign"] = -1.0 if (bi % 2 == 0) else 1.0
		b_ent["phase"] = float(bi) * 0.31
		b_ent["act_mask"] = 2
		_bolts.append(b_ent)

	# 5. Act 3: 2 Fresh Republic Acclamator-I Assault Cruisers descending clearly in sunlit sky!
	var acc_glb: String = _resolve_republic_cruiser_glb()
	var acc_specs: Array = [
		{
			"p0": Vector3(-420.0, _geo_core_origin.y + 520.0, -1260.0),
			"p1": Vector3(-240.0, _geo_core_origin.y + 385.0, -980.0),
			"ext": 620.0,
			"pitch": -11.0,
			"yaw": -134.0,
			"roll": 5.5,
		},
		{
			"p0": Vector3(1140.0, _geo_core_origin.y + 620.0, -1380.0),
			"p1": Vector3(940.0, _geo_core_origin.y + 470.0, -1080.0),
			"ext": 620.0,
			"pitch": -12.0,
			"yaw": 138.0,
			"roll": -6.0,
		},
	]
	for aci in range(acc_specs.size()):
		var ad: Dictionary = acc_specs[aci]
		var cap_n := _spawn_capital_glb(acc_glb, float(ad["ext"]), "alliance", "OutroRepAcclamator_%d" % aci)
		cap_n.visible = false
		_rep_acclamators.append({
			"node": cap_n,
			"p0": ad["p0"] as Vector3,
			"p1": ad["p1"] as Vector3,
			"pitch": float(ad["pitch"]),
			"yaw": float(ad["yaw"]),
			"roll": float(ad["roll"]),
		})


func _build_geonosis_cis_actors() -> void:
	# Ensure Core Ship is restored intact (non-crashed) and SPHA-T beams are knocked offline!
	if _battle != null:
		_battle.set("_geo_core_crash_t", -1.0)
		_battle.set("_geo_core_impacted", false)
		var dw: Node3D = _battle.get("_geo_dust_wave") as Node3D
		if dw != null and is_instance_valid(dw):
			dw.visible = false
		var beams_v: Variant = _battle.get("_geo_spha_beams")
		if beams_v is Array:
			for bd_v in (beams_v as Array):
				var bd: Dictionary = bd_v as Dictionary
				for k in ["core", "sheath", "flare_c", "flare_h"]:
					var bn: Node3D = bd.get(k, null) as Node3D
					if bn != null and is_instance_valid(bn):
						bn.visible = false

	# 1. Act 1 & Act 3: Colossal multi-layered ventral blue-white liftoff thruster plumes under Core Ship
	_cis_liftoff_root = Node3D.new()
	_cis_liftoff_root.name = "CoreShipLiftoffPlume"
	_outro_root.add_child(_cis_liftoff_root)
	_actor_count += 1

	var plume_layers: Array = [
		{"r_top": 88.0, "r_bot": 26.0, "h": 420.0, "y_off": -195.0, "core": Color(0.98, 1.0, 1.0), "outer": Color(0.30, 0.86, 1.0), "gain": 6.8},
		{"r_top": 162.0, "r_bot": 72.0, "h": 500.0, "y_off": -235.0, "core": Color(0.72, 0.95, 1.0), "outer": Color(0.10, 0.60, 1.0), "gain": 3.6},
		{"r_top": 235.0, "r_bot": 152.0, "h": 310.0, "y_off": -155.0, "core": Color(1.0, 0.90, 0.72), "outer": Color(0.96, 0.64, 0.30), "gain": 1.65},
	]
	for pl in plume_layers:
		var cm := CylinderMesh.new()
		cm.top_radius = float(pl["r_top"])
		cm.bottom_radius = float(pl["r_bot"])
		cm.height = float(pl["h"])
		cm.radial_segments = 32
		cm.rings = 8
		cm.cap_top = false
		cm.cap_bottom = false
		var pmat := ShaderMaterial.new()
		pmat.shader = _sh_liftoff
		pmat.set_shader_parameter("core_col", pl["core"] as Color)
		pmat.set_shader_parameter("outer_col", pl["outer"] as Color)
		pmat.set_shader_parameter("gain", float(pl["gain"]))
		var pmi := MeshInstance3D.new()
		pmi.mesh = cm
		pmi.material_override = pmat
		pmi.position = Vector3(0.0, float(pl["y_off"]), 0.0)
		pmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_cis_liftoff_root.add_child(pmi)
		_cis_liftoff_mats.append(pmat)

	# Ventral nozzle blaze halo
	var v_hmat := ShaderMaterial.new()
	v_hmat.shader = _sh_halo
	v_hmat.set_shader_parameter("halo_col", Color(0.42, 0.86, 1.0))
	v_hmat.set_shader_parameter("gain", 4.6)
	v_hmat.set_shader_parameter("alpha_mul", 0.92)
	var v_halo := MeshInstance3D.new()
	v_halo.mesh = _mesh_quad
	v_halo.material_override = v_hmat
	v_halo.scale = Vector3.ONE * 165.0
	v_halo.position = Vector3(0.0, -18.0, 0.0)
	v_halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_cis_liftoff_root.add_child(v_halo)

	_cis_liftoff_light = OmniLight3D.new()
	_cis_liftoff_light.light_color = Color(0.46, 0.84, 1.0)
	_cis_liftoff_light.light_energy = 14.0
	_cis_liftoff_light.omni_range = 920.0
	_cis_liftoff_light.omni_attenuation = 1.15
	_cis_liftoff_light.position = Vector3(0.0, -110.0, 0.0)
	_cis_liftoff_root.add_child(_cis_liftoff_light)

	# 2 Concentric Golden Desert Dust Liftoff Rings swirling directly beneath the ascending Core Ship
	var core_floor_y: float = _sample_geo_y(_geo_core_origin.x, _geo_core_origin.z)
	for ri in range(2):
		var dmat := ShaderMaterial.new()
		dmat.shader = _sh_dust_ring
		dmat.set_shader_parameter("dust_col", Color(0.92, 0.58, 0.32))
		dmat.set_shader_parameter("glow_col", Color(0.54, 0.86, 1.0))
		dmat.set_shader_parameter("glow_amt", 0.52 if ri == 0 else 0.18)
		var dmi := MeshInstance3D.new()
		dmi.mesh = _mesh_plane
		dmi.material_override = dmat
		dmi.position = Vector3(_geo_core_origin.x, core_floor_y + 18.0 + float(ri) * 26.0, _geo_core_origin.z)
		dmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_outro_root.add_child(dmi)
		_cis_dust_rings.append({"node": dmi, "mat": dmat, "phase": float(ri) * 0.45})

	# 2. Act 1 Foreground Destroyed Republic SPHA-T Artillery Positions framing lower-left & lower-right corners!
	#    Positioned relative to the South-East worm's-eye camera at (780, y, -760) looking NW at Core Ship (520, y, -1480)
	var sc := _get_ship_catalog()
	var spha_wreck_xz: Array = [
		[Vector2(560.0, -985.0), -28.0, 14.0],
		[Vector2(885.0, -1015.0), 34.0, -15.0],
	]
	var ridge_smoke_pts: Array = []
	for swi in range(spha_wreck_xz.size()):
		var sw: Array = spha_wreck_xz[swi]
		var wxz: Vector2 = sw[0] as Vector2
		var wy: float = _sample_geo_y(wxz.x, wxz.y)
		if sc != null and ResourceLoader.exists("res://assets/fotg/spha_t.glb"):
			var wn: Node3D = sc.call("instantiate_glb", "res://assets/fotg/spha_t.glb", 88.0, float(sw[1]), false) as Node3D
			if wn != null:
				wn.name = "OutroBurningSPHAT_%d" % swi
				wn.position = Vector3(wxz.x, wy + 20.0, wxz.y)
				wn.rotation_degrees = Vector3(6.0, float(sw[1]), float(sw[2]))
				_tint_wreck_dark(wn)
				_outro_root.add_child(wn)
				_cis_spha_wrecks.append(wn)
				_actor_count += 1
		ridge_smoke_pts.append(Vector3(wxz.x, wy + 16.0, wxz.y))
		# Crisp, realistic artillery site explosions framing the corners without blocking the Core Ship!
		_spawn_fireball_actor(Vector3(wxz.x - 10.0, wy + 24.0, wxz.y + 6.0), 26.0, 0.25 + float(swi) * 0.45, 2.2, 21.0 + float(swi) * 3.1, 1, Color(1.0, 0.36, 0.08))
		_spawn_fireball_actor(Vector3(wxz.x + 14.0, wy + 32.0, wxz.y - 8.0), 32.0, 1.10 + float(swi) * 0.40, 2.3, 27.0 + float(swi) * 4.2, 1, Color(1.0, 0.46, 0.10))
		_spawn_fireball_actor(Vector3(wxz.x, wy + 26.0, wxz.y + 12.0), 28.0, 1.85 + float(swi) * 0.32, 2.2, 33.0 + float(swi) * 2.7, 1, Color(1.0, 0.32, 0.06))

	var cfx := _get_cinema_fx()
	if cfx != null and cfx.has_method("build_volumetric_billow_plumes"):
		_cis_ridge_plumes = cfx.call(
			"build_volumetric_billow_plumes",
			ridge_smoke_pts,
			[195.0, 215.0],
			[28.0, 30.0],
			Color(0.13, 0.10, 0.09),
			Color(1.0, 0.42, 0.10),
			Vector3(0.84, 0.0, 0.46),
			811
		) as Node3D
		if _cis_ridge_plumes != null:
			_outro_root.add_child(_cis_ridge_plumes)

	# 3. Act 2: Burning, Exploding Landed Acclamator West + 7-ship CIS Swarm + Hailfire Missiles + 2 Fleeing LAATs!
	#    Tight realistic hull breach explosions nestled ON the Acclamator superstructure (never blocking the camera!)
	var acc_center: Vector3 = _get_acc_west_center()
	var acc_fb_specs: Array = [
		[Vector3(-18.0, 46.0, -118.0), 22.0, 3.35, 2.5, 41.2],
		[Vector3(16.0, 56.0, 18.0), 28.0, 3.75, 2.7, 45.7],
		[Vector3(-14.0, 72.0, 118.0), 26.0, 4.10, 2.6, 49.4],
		[Vector3(24.0, 38.0, -48.0), 20.0, 4.45, 2.4, 53.1],
		[Vector3(-8.0, 62.0, -12.0), 30.0, 4.75, 2.5, 58.6],
	]
	for afs in acc_fb_specs:
		_spawn_fireball_actor(acc_center + (afs[0] as Vector3), float(afs[1]), float(afs[2]), float(afs[3]), float(afs[4]), 2, Color(1.0, 0.38, 0.08))

	if cfx != null and cfx.has_method("build_volumetric_billow_plumes"):
		var acc_smoke_pts: Array = [
			acc_center + Vector3(-18.0, 40.0, -98.0),
			acc_center + Vector3(12.0, 56.0, 32.0),
			acc_center + Vector3(-12.0, 74.0, 126.0),
		]
		_cis_acc_plumes = cfx.call(
			"build_volumetric_billow_plumes",
			acc_smoke_pts,
			[310.0, 380.0, 340.0],
			[40.0, 48.0, 44.0],
			Color(0.11, 0.09, 0.09),
			Color(1.0, 0.44, 0.12),
			Vector3(-0.78, 0.0, 0.56),
			829
		) as Node3D
		if _cis_acc_plumes != null:
			_cis_acc_plumes.visible = false
			_outro_root.add_child(_cis_acc_plumes)

	# 7-Ship Victorious CIS Swarm
	var cis_ids: Array[String] = _pick_cis_swarm_ids()
	var cis_offsets: Array = [
		[Vector3(0.0, 0.0, 0.0), 1.32, 0.24],
		[Vector3(-22.0, 8.0, 14.0), 1.18, 0.34],
		[Vector3(24.0, -5.0, 16.0), 1.18, 0.18],
		[Vector3(-42.0, -6.0, 30.0), 1.24, 0.28],
		[Vector3(44.0, 11.0, 28.0), 1.24, 0.20],
		[Vector3(-16.0, 16.0, 38.0), 1.22, 0.30],
		[Vector3(18.0, -13.0, 42.0), 1.22, 0.16],
	]
	for ci in range(cis_ids.size()):
		var co: Array = cis_offsets[ci]
		var sn := _spawn_fighter_glb(cis_ids[ci], float(co[1]), "OutroCisSwarm_%d" % ci)
		sn.visible = false
		_cis_swarm.append({
			"node": sn,
			"id": cis_ids[ci],
			"off": co[0] as Vector3,
			"bank": float(co[2]),
			"idx": ci,
		})

	# Scorching crimson CIS blaster bolts streaking over the burning Acclamator in Act 2
	for cbi in range(8):
		var cb := _spawn_beam_cylinder(Color(1.0, 0.16, 0.10), Color(1.0, 0.88, 0.78), 0.36, 5.4)
		cb["dynamic_cis_idx"] = cbi % 5
		cb["side_sign"] = -1.0 if (cbi % 2 == 0) else 1.0
		cb["phase"] = float(cbi) * 0.24
		cb["act_mask"] = 2
		_bolts.append(cb)

	# 2 Surviving Republic LAAT/i Gunships fleeing upward and smoking heavily!
	for fli in range(2):
		var fln := _spawn_fighter_glb("laat", 1.16, "OutroFleeingLaat_%d" % fli)
		fln.visible = false
		_cis_flee_laats.append({"node": fln, "idx": fli})

	# Smoke puff MultiMesh for the 2 fleeing damaged LAATs
	_build_smoke_multimesh(48)
	for spi in range(48):
		_smoke_seeds.append({
			"laat_idx": spi % 2,
			"frac": float(spi / 2) / 24.0,
			"seed": float(spi) * 1.73,
		})

	# 6 Arching Orange Hailfire Missile Salvos across the canyon straight into the burning Acclamator!
	var m_mat := ShaderMaterial.new()
	m_mat.shader = _sh_missile_smoke
	var tip_mat := StandardMaterial3D.new()
	tip_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	tip_mat.albedo_color = Color(1.0, 0.90, 0.68)
	tip_mat.emission_enabled = true
	tip_mat.emission = Color(1.0, 0.56, 0.18)
	tip_mat.emission_energy_multiplier = 6.0

	var th_mat := ShaderMaterial.new()
	th_mat.shader = _sh_halo
	th_mat.set_shader_parameter("halo_col", Color(1.0, 0.56, 0.16))
	th_mat.set_shader_parameter("gain", 3.6)
	th_mat.set_shader_parameter("alpha_mul", 0.90)

	for mi in range(6):
		var im := ImmediateMesh.new()
		var rib := MeshInstance3D.new()
		rib.name = "OutroHailfireRibbon_%d" % mi
		rib.mesh = im
		rib.material_override = m_mat
		rib.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rib.visible = false
		_outro_root.add_child(rib)

		var tip := MeshInstance3D.new()
		tip.mesh = _mesh_sphere_hi
		tip.scale = Vector3.ONE * 1.35
		tip.material_override = tip_mat
		tip.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		tip.visible = false
		_outro_root.add_child(tip)

		var halo := MeshInstance3D.new()
		halo.mesh = _mesh_quad
		halo.scale = Vector3.ONE * 5.2
		halo.material_override = th_mat
		halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		tip.add_child(halo)

		var sx: float = acc_center.x + 150.0 + float(mi) * 32.0
		var sz: float = acc_center.z - 220.0 + float(mi) * 58.0
		var sy: float = _sample_geo_y(sx, sz) + 24.0
		var p0 := Vector3(sx, sy, sz)
		var p1 := acc_center + Vector3(-55.0 + float(mi) * 22.0, 48.0 + float(mi % 3) * 18.0, -90.0 + float(mi) * 36.0)
		var c1 := p0.lerp(p1, 0.32) + Vector3(-18.0 + float(mi) * 10.0, 175.0 + float(mi % 2) * 42.0, -18.0)
		var c2 := p0.lerp(p1, 0.68) + Vector3(12.0 - float(mi) * 8.0, 125.0 + float(mi % 3) * 28.0, 12.0)
		_cis_missiles.append({
			"ribbon": rib, "im": im, "tip": tip,
			"p0": p0, "c1": c1, "c2": c2, "p1": p1,
			"phase": float(mi) * 0.16,
		})

	# 4. Act 3: 2 CIS Munificent Escort Frigates + 6 Circling Vulture/Tri-Fighter Escorts + Geonosis Rings!
	var mun_glb: String = "res://assets/fotg/munificent.glb"
	if not ResourceLoader.exists(mun_glb):
		mun_glb = "res://assets/og/recusant.glb"
	for mfi in range(2):
		var mcap := _spawn_capital_glb(mun_glb, 560.0, "empire", "OutroCisMunificent_%d" % mfi)
		mcap.visible = false
		_cis_munificents.append({"node": mcap, "side": -1.0 if mfi == 0 else 1.0})

	for odi in range(6):
		var oid: String = "vulture" if (odi % 3 != 2) else "tridroid"
		var odn := _spawn_fighter_glb(oid, 2.1, "OutroCisOrbitDroid_%d" % odi)
		odn.visible = false
		_cis_orbit_droids.append({
			"node": odn,
			"rad": 420.0 + float(odi % 3) * 85.0,
			"y_off": -75.0 + float(odi) * 46.0,
			"speed": (0.82 if odi % 2 == 0 else -0.74),
			"phase": float(odi) * 1.05,
		})

	# 4 foreground-midground climbing Vulture & Nantex victory escorts for Act 3 scale & motion!
	var esc_ids: Array[String] = ["vulture", "nantex", "tridroid", "vulture"]
	var esc_offs: Array = [
		Vector3(-58.0, 52.0, -155.0),
		Vector3(74.0, 68.0, -185.0),
		Vector3(-34.0, 96.0, -210.0),
		Vector3(52.0, 26.0, -140.0),
	]
	for ei in range(esc_ids.size()):
		var en := _spawn_fighter_glb(esc_ids[ei], 1.55, "OutroCisEscort_%d" % ei)
		en.visible = false
		_cis_escort_droids.append({"node": en, "off": esc_offs[ei] as Vector3, "idx": ei})

	_cis_geo_rings = _build_geonosis_planetary_rings()
	_cis_geo_rings.visible = false


func _get_acc_west_center() -> Vector3:
	if _geo_acc_west != null and is_instance_valid(_geo_acc_west):
		return _geo_acc_west.global_position
	var y_w: float = _sample_geo_y(-340.0, 620.0)
	return Vector3(-340.0, y_w + 56.0, 620.0)


# =============================================================================
# DETERMINISTIC TIMELINE DRIVER (WORKS IDENTICALLY FOR step() & seek_preview())
# =============================================================================

func _apply_timeline(t: float, emit_live_fx: bool, prev_t: float = -1.0) -> void:
	if _theater_id == "geonosis":
		if _winner == "alliance":
			_apply_geonosis_republic_frame(t, emit_live_fx, prev_t)
		else:
			_apply_geonosis_cis_frame(t, emit_live_fx, prev_t)
	else:
		_apply_generic_theater_frame(t, emit_live_fx, prev_t)
	_update_cinematic_overlay(t)


func _set_camera_cinematic(cam_pos: Vector3, look_pos: Vector3, fov_deg: float, roll_deg: float = 0.0, shake_amp: float = 0.0, t: float = 0.0) -> void:
	if _cam == null or not is_instance_valid(_cam):
		return
	var target_pos: Vector3 = cam_pos
	var target_look: Vector3 = look_pos
	var target_fov: float = fov_deg
	var target_roll: float = roll_deg
	if not _in_seek_preview and _cam_has_prev and _cam_prev_act == _act:
		var k_cam: float = 1.0 - exp(-_cam_step_dt * 12.5)
		_cam_smooth_pos = _cam_smooth_pos.lerp(target_pos, k_cam)
		_cam_smooth_look = _cam_smooth_look.lerp(target_look, k_cam)
		_cam_smooth_fov = lerpf(_cam_smooth_fov, target_fov, k_cam)
		_cam_smooth_roll = lerpf(_cam_smooth_roll, target_roll, k_cam)
	else:
		_cam_smooth_pos = target_pos
		_cam_smooth_look = target_look
		_cam_smooth_fov = target_fov
		_cam_smooth_roll = target_roll
		_cam_has_prev = true
		_cam_prev_act = _act

	# Silky Steadicam float for ambient motion + weighty low-frequency blast rumble ONLY on shockwaves (zero 7Hz buzz!)
	var shake_v := Vector3.ZERO
	if shake_amp > 0.001:
		var float_amp: float = minf(shake_amp, 0.42) * 0.40
		shake_v += Vector3(
			sin(t * 1.45) * 0.65 + cos(t * 2.10) * 0.35,
			cos(t * 1.25) * 0.65 + sin(t * 1.95) * 0.35,
			sin(t * 1.10) * 0.35
		) * float_amp
		var impact_amp: float = maxf(0.0, shake_amp - 0.45)
		if impact_amp > 0.001:
			shake_v += Vector3(
				sin(t * 7.8) * 0.62 + cos(t * 11.4) * 0.38,
				cos(t * 8.6) * 0.62 + sin(t * 12.2) * 0.38,
				sin(t * 6.4) * 0.40
			) * (impact_amp * 0.72)
	var p_eff: Vector3 = _cam_smooth_pos + shake_v
	var l_eff: Vector3 = _cam_smooth_look + shake_v * 0.22
	var dir_v: Vector3 = l_eff - p_eff
	if dir_v.length_squared() <= 0.01:
		dir_v = Vector3.FORWARD
	var dir_n: Vector3 = dir_v.normalized()
	var up_n: Vector3 = Vector3.UP
	if absf(dir_n.dot(up_n)) > 0.985:
		up_n = Vector3.RIGHT
	_cam.top_level = true
	_cam.fov = _cam_smooth_fov
	var base_xf := Transform3D.IDENTITY.looking_at(dir_n, up_n)
	if absf(_cam_smooth_roll) > 0.01:
		base_xf.basis = base_xf.basis.rotated(-base_xf.basis.z, deg_to_rad(_cam_smooth_roll))
	base_xf.origin = p_eff
	_cam.global_transform = base_xf

	if _outro_cam_attrs != null:
		var focal_dist: float = clampf(p_eff.distance_to(l_eff), 18.0, 2400.0)
		_outro_cam_attrs.dof_blur_far_distance = focal_dist + 42.0
		_outro_cam_attrs.dof_blur_far_transition = maxf(48.0, focal_dist * 0.48)
		_outro_cam_attrs.dof_blur_amount = 0.045

	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and _realworld_terrain.has_method("update_camera_anchor"):
		_realworld_terrain.call("update_camera_anchor", p_eff)


func _tune_geonosis_atmosphere(storm_int: float, alt_k: float) -> void:
	if _battle != null and is_instance_valid(_battle) and _battle.has_method("_apply_geonosis_sandstorm_state"):
		_battle.call("_apply_geonosis_sandstorm_state", storm_int, alt_k)


func _trigger_milestone_once(key: String, emit_live_fx: bool, prev_t: float, t: float, at_t: float) -> bool:
	if not emit_live_fx or _fired_milestones.has(key):
		return false
	if prev_t < at_t and t >= at_t:
		_fired_milestones[key] = true
		return true
	return false


func _play_sfx_safe(kind: String, vol_db: float = -2.0) -> void:
	var fa := _get_flight_audio()
	if fa != null and fa.has_method("play_sfx"):
		fa.call("play_sfx", kind, vol_db)


func _trigger_flare_safe(col: Color, strength: float, screen_uv: Vector2, dur: float) -> void:
	if _lens_fx != null and is_instance_valid(_lens_fx) and _lens_fx.has_method("trigger_flare"):
		_lens_fx.call("trigger_flare", col, strength, screen_uv, dur)


func _update_fireballs(t: float, cur_act: int, core_pos: Vector3) -> void:
	var brightest_e: float = 0.0
	var brightest_p: Vector3 = core_pos
	for fb in _fireballs:
		var n: Node3D = fb["node"] as Node3D
		var mask: int = int(fb["act_mask"])
		var bit: int = 1 << (cur_act - 1)
		if (mask & bit) == 0:
			n.visible = false
			continue
		var t0: float = float(fb["t0"])
		var dur: float = float(fb["dur"])
		var u: float = (t - t0) / dur
		if u < 0.0 or u > 1.0:
			n.visible = false
			continue
		n.visible = true
		var base_p: Vector3 = fb["base_pos"] as Vector3
		if fb.has("core_local_off"):
			base_p = core_pos + (fb["core_local_off"] as Vector3)
		n.global_position = base_p + Vector3(0.0, u * float(fb["max_r"]) * 0.45, 0.0)
		var rad: float = float(fb["max_r"]) * (0.28 + 0.72 * pow(u, 0.42))
		n.scale = Vector3.ONE * rad
		var fmat: ShaderMaterial = fb["fmat"] as ShaderMaterial
		fmat.set_shader_parameter("prog", u)
		var hmat: ShaderMaterial = fb["hmat"] as ShaderMaterial
		var h_alpha: float = sin(clampf(u, 0.0, 1.0) * PI) * (1.0 - u * 0.55)
		hmat.set_shader_parameter("alpha_mul", h_alpha * 0.88)
		if h_alpha > brightest_e:
			brightest_e = h_alpha
			brightest_p = n.global_position
	if _cine_light != null and is_instance_valid(_cine_light):
		_cine_light.global_position = brightest_p
		_cine_light.light_energy = brightest_e * 12.0


func _update_static_bolts(t: float, cur_act: int) -> void:
	var bit: int = 1 << (cur_act - 1)
	for bm in _bolts:
		if bm.has("dynamic_squad_idx") or bm.has("dynamic_cis_idx") or bm.has("gen_hero_idx") or not bm.has("t0"):
			continue
		var mi: MeshInstance3D = bm["node"] as MeshInstance3D
		if (int(bm["act_mask"]) & bit) == 0:
			mi.visible = false
			continue
		var local_t: float = t - float(bm["t0"])
		if local_t < 0.0:
			mi.visible = false
			continue
		var cyc: float = fposmod(local_t, float(bm["period"]))
		var dur: float = float(bm["dur"])
		if cyc > dur:
			mi.visible = false
			continue
		var u: float = cyc / dur
		var p0: Vector3 = bm["p0"] as Vector3
		var p1: Vector3 = bm["p1"] as Vector3
		var dir_n: Vector3 = (p1 - p0).normalized()
		var head: Vector3 = p0.lerp(p1, u)
		var tail: Vector3 = head - dir_n * float(bm["len"])
		mi.visible = true
		(bm["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(mi, tail, head, float(bm["radius"]))


# =============================================================================
# GEONOSIS SEQUENCE A: REPUBLIC VICTORY (3 ACTS, 9.5s)
# =============================================================================

func _apply_geonosis_republic_frame(t: float, emit_live_fx: bool, prev_t: float) -> void:
	if t < REP_ACT1_END:
		_act = 1
	elif t < REP_ACT2_END:
		_act = 2
	else:
		_act = 3

	# 1. Drive Lucrehulk Core Ship crash deterministically across all 3 acts!
	#    Act 1 (0..3.5s) -> crash_t 0.7..6.9s (SPHA-T beams slice -> nose-down plunge -> slam at t=2.55s -> dust shockwave!)
	var crash_t: float = lerpf(0.7, 6.9, clampf(t / REP_ACT1_END, 0.0, 1.0))
	if t > REP_ACT1_END:
		crash_t = 6.9 + (t - REP_ACT1_END) * 0.42
	if _battle != null and is_instance_valid(_battle):
		_battle.set("_geo_core_crash_t", crash_t)
		if _battle.has_method("_apply_geonosis_core_pose"):
			_battle.call("_apply_geonosis_core_pose", 0.0)
		var dw: Node3D = _battle.get("_geo_dust_wave") as Node3D
		if dw != null and is_instance_valid(dw):
			dw.visible = (crash_t >= 5.2)

	# Keep SPHA-T beams sizzling bright cyan during Act 1 early breach
	var spha_mats_v: Variant = _battle.get("_geo_spha_mats")
	if spha_mats_v is Array:
		var pw: float = 0.88 + 0.14 * sin(t * 14.0)
		var sm_arr: Array = spha_mats_v as Array
		if sm_arr.size() >= 1 and sm_arr[0] is ShaderMaterial:
			(sm_arr[0] as ShaderMaterial).set_shader_parameter("intensity", 4.2 * pw)
		if sm_arr.size() >= 2 and sm_arr[1] is ShaderMaterial:
			(sm_arr[1] as ShaderMaterial).set_shader_parameter("intensity", 1.85 * pw)

	var core_pos: Vector3 = _geo_core_ship.global_position if (_geo_core_ship != null and is_instance_valid(_geo_core_ship)) else _geo_core_origin
	if _rep_crater_plumes != null and is_instance_valid(_rep_crater_plumes):
		_rep_crater_plumes.visible = (crash_t >= 5.2)

	# Drive our dedicated Act 1 electric-cyan SPHA-T overcharge beams cleanly up to t = 2.95s!
	var show_spha_outro: bool = (_act == 1 and t <= 2.95)
	var core_rot_d: Vector3 = _geo_core_ship.rotation_degrees if (_geo_core_ship != null and is_instance_valid(_geo_core_ship)) else Vector3(4.0, -22.0, -9.0)
	var core_rel_b := Basis.from_euler(Vector3(deg_to_rad(core_rot_d.x - 4.0), deg_to_rad(core_rot_d.y + 22.0), deg_to_rad(core_rot_d.z + 9.0)))
	var spha_fade: float = clampf(1.0 - maxf(0.0, t - 2.65) / 0.30, 0.0, 1.0)
	var spha_pulse: float = (0.86 + 0.16 * sin(t * 17.0)) * spha_fade
	for rsb in _rep_spha_beams:
		var bc_d: Dictionary = rsb["core"] as Dictionary
		var bs_d: Dictionary = rsb["sheath"] as Dictionary
		var bc_n: MeshInstance3D = bc_d["node"] as MeshInstance3D
		var bs_n: MeshInstance3D = bs_d["node"] as MeshInstance3D
		var fl_n: MeshInstance3D = rsb["flare"] as MeshInstance3D
		bc_n.visible = show_spha_outro
		bs_n.visible = show_spha_outro
		fl_n.visible = show_spha_outro
		if show_spha_outro:
			var sp0: Vector3 = rsb["p0"] as Vector3
			var sp1: Vector3 = core_pos + (core_rel_b * (rsb["off"] as Vector3))
			(bc_d["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
			(bc_d["mat"] as ShaderMaterial).set_shader_parameter("intensity", 4.4 * spha_pulse)
			(bs_d["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
			(bs_d["mat"] as ShaderMaterial).set_shader_parameter("intensity", 1.8 * spha_pulse)
			_orient_cyl(bc_n, sp0, sp1, float(bc_d["radius"]))
			_orient_cyl(bs_n, sp0, sp1, float(bs_d["radius"]))
			fl_n.global_position = sp1

	# Live audio / lens flare milestones
	if _trigger_milestone_once("rep_impact", emit_live_fx, prev_t, t, 2.52):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(Color(1.0, 0.62, 0.20), 0.92, Vector2(0.56, 0.44), 1.05)
	if _trigger_milestone_once("rep_act2_flyby", emit_live_fx, prev_t, t, 4.35):
		_play_sfx_safe("exp_fighter", -6.0)
	if _trigger_milestone_once("rep_act3_reveal", emit_live_fx, prev_t, t, 6.85):
		_trigger_flare_safe(Color(0.36, 0.88, 1.0), 0.52, Vector2(0.42, 0.34), 0.95)

	# 2. Visibility toggles per Act
	for cl in _rep_canyon_laats:
		var cln: Node3D = cl["node"] as Node3D
		cln.visible = (_act == 1)
		if _act == 1:
			var ci: int = int(cl["idx"])
			var u1: float = t / REP_ACT1_END
			var p_now := Vector3(-110.0 + float(ci) * 340.0 + u1 * (165.0 if ci == 0 else -140.0), _sample_geo_y(80.0, -360.0) + 115.0 + float(ci) * 35.0, -290.0 - float(ci) * 140.0 - u1 * 120.0)
			var p_nxt := p_now + Vector3(165.0 if ci == 0 else -140.0, 8.0, -120.0).normalized() * 35.0
			_safe_look_at_from_position(cln, p_now, p_nxt, Vector3.UP)
			cln.rotate_object_local(Vector3.BACK, -0.26 if ci == 0 else 0.24)

	for acd in _rep_acclamators:
		var acn: Node3D = acd["node"] as Node3D
		acn.visible = (_act == 3)
		if _act == 3:
			var u3: float = clampf((t - REP_ACT2_END) / (OUTRO_DURATION - REP_ACT2_END), 0.0, 1.0)
			var p0: Vector3 = acd["p0"] as Vector3
			var p1: Vector3 = acd["p1"] as Vector3
			acn.global_position = p0.lerp(p1, u3)
			acn.rotation_degrees = Vector3(float(acd["pitch"]), float(acd["yaw"]), float(acd["roll"]))

	# 3. Position 5-Ship Republic Victory Formation (Acts 2 & 3)
	var show_squad: bool = (_act == 2 or _act == 3)
	var lead_pos := Vector3.ZERO
	var lead_fwd := Vector3.FORWARD
	var lead_right := Vector3.RIGHT
	var lead_up := Vector3.UP
	var acc_w: Vector3 = _get_acc_west_center()

	if _act == 2:
		var u2: float = _cine_ease((t - REP_ACT1_END) / (REP_ACT2_END - REP_ACT1_END), 0.35)
		# Sweep low and heroic right over GeonosisLandedAcclamatorWest prow heading NE toward the smoking Core Ship!
		var path_p0: Vector3 = acc_w + Vector3(-130.0, 74.0, 155.0)
		var path_p1: Vector3 = acc_w + Vector3(170.0, 124.0, -355.0)
		var c1: Vector3 = path_p0.lerp(path_p1, 0.35) + Vector3(-18.0, -10.0, 0.0)
		var c2: Vector3 = path_p0.lerp(path_p1, 0.72) + Vector3(22.0, 14.0, 0.0)
		lead_pos = _bezier3(path_p0, c1, c2, path_p1, u2)
		lead_fwd = _bezier3_tangent(path_p0, c1, c2, path_p1, u2)
		lead_right = lead_fwd.cross(Vector3.UP)
		lead_right = lead_right.normalized() if lead_right.length_squared() > 0.001 else Vector3.RIGHT
		lead_up = lead_right.cross(lead_fwd).normalized()
	elif _act == 3:
		var u3: float = _cine_ease((t - REP_ACT2_END) / (OUTRO_DURATION - REP_ACT2_END), 0.35)
		# Sweep proudly through foreground-midground sunlit sky right across the crane shot!
		var base_y3: float = _sample_geo_y(-60.0, 80.0)
		var p3_0 := Vector3(-155.0, base_y3 + 278.0, -125.0)
		var p3_1 := Vector3(165.0, base_y3 + 358.0, -415.0)
		var c3_1 := p3_0.lerp(p3_1, 0.35) + Vector3(-25.0, 18.0, 0.0)
		var c3_2 := p3_0.lerp(p3_1, 0.70) + Vector3(28.0, 26.0, 0.0)
		lead_pos = _bezier3(p3_0, c3_1, c3_2, p3_1, u3)
		lead_fwd = _bezier3_tangent(p3_0, c3_1, c3_2, p3_1, u3)
		lead_right = lead_fwd.cross(Vector3.UP)
		lead_right = lead_right.normalized() if lead_right.length_squared() > 0.001 else Vector3.RIGHT
		lead_up = lead_right.cross(lead_fwd).normalized()

	for sd in _rep_squad:
		var sn: Node3D = sd["node"] as Node3D
		sn.visible = show_squad
		if show_squad:
			var off_v: Vector3 = sd["off"] as Vector3
			var spread: float = 0.92 if _act == 2 else 1.25
			var bob_y: float = sin(t * 0.95 + float(sd["idx"]) * 1.4) * 1.05
			var sp: Vector3 = lead_pos + lead_right * (off_v.x * spread) + lead_up * (off_v.y * spread + bob_y) - lead_fwd * (off_v.z * spread)
			_safe_look_at_from_position(sn, sp, sp + lead_fwd * 120.0, lead_up)
			var bank_r: float = float(sd["bank"]) + sin(t * 0.82 + float(sd["idx"])) * 0.045
			sn.rotate_object_local(Vector3.BACK, bank_r)

	# Sweeping saturated emerald wingtip beams on both LAAT/i Gunships in Act 2
	for lb in _rep_laat_beams:
		var lmi: MeshInstance3D = lb["node"] as MeshInstance3D
		if _act != 2:
			lmi.visible = false
			continue
		var oidx: int = int(lb["owner_idx"])
		var owner_n: Node3D = (_rep_squad[oidx] as Dictionary)["node"] as Node3D
		var side_s: float = float(lb["side"])
		var ob: Basis = owner_n.global_transform.basis
		var bp0: Vector3 = owner_n.global_position + ob.x * (side_s * 9.8) - ob.y * 1.5 - ob.z * 2.5
		var sweep_x: float = sin(t * 2.8 + float(oidx) * 1.7) * 32.0
		var bp1: Vector3 = bp0 + (-ob.z * 195.0) + ob.x * (side_s * 34.0 + sweep_x) - Vector3.UP * 78.0
		lmi.visible = true
		(lb["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(lmi, bp0, bp1, float(lb["radius"]))

	# Celebratory green/blue blaster streaks from the 3 Republic fighters in Act 2
	for bm in _bolts:
		if not bm.has("dynamic_squad_idx"):
			continue
		var mi: MeshInstance3D = bm["node"] as MeshInstance3D
		if _act != 2:
			mi.visible = false
			continue
		var sidx: int = int(bm["dynamic_squad_idx"])
		var owner_n: Node3D = (_rep_squad[sidx] as Dictionary)["node"] as Node3D
		var ob: Basis = owner_n.global_transform.basis
		var cyc: float = fposmod((t - REP_ACT1_END) + float(bm["phase"]), 0.72)
		var u_b: float = cyc / 0.72
		var side_x: float = float(bm["side_sign"]) * 4.2
		var m_start: Vector3 = owner_n.global_position + ob.x * side_x - ob.z * 8.0
		var b_dir: Vector3 = (-ob.z + ob.y * 0.05 + ob.x * (float(bm["side_sign"]) * 0.02)).normalized()
		var dist_along: float = 18.0 + u_b * 260.0
		var p_tail: Vector3 = m_start + b_dir * dist_along
		var p_head: Vector3 = p_tail + b_dir * 34.0
		mi.visible = true
		(bm["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(mi, p_tail, p_head, float(bm["radius"]))

	_update_static_bolts(t, _act)
	_update_fireballs(t, _act, core_pos)

	# 4. Act-Specific Cinematic Cameras (3 distinct Battlefront II angles!)
	if _act == 1:
		# Act 1 (0.0..3.5s): South Ridge tripod flanking full AT-AP & SPHA-T artillery line with unobstructed Core Ship crash!
		_tune_geonosis_atmosphere(0.30, 0.72)
		var u1: float = _cine_ease(t / REP_ACT1_END, 0.55)
		var ridge_y: float = _sample_geo_y(68.0, 428.0)
		var cam_p := Vector3(lerpf(42.0, 74.0, u1), ridge_y + lerpf(48.0, 54.0, u1), lerpf(442.0, 404.0, u1))
		var look_p: Vector3 = core_pos + Vector3(-65.0, -45.0, 95.0)
		var fov1: float = lerpf(50.0, 44.0, u1)
		var impact_env: float = exp(-pow((t - 2.60) / 0.55, 2.0))
		var shake1: float = 0.22 + impact_env * 2.15
		_set_camera_cinematic(cam_p, look_p, fov1, -1.0 + u1 * 1.2, shake1, t)

	elif _act == 2:
		# Act 2 (3.5..6.8s): Low Heroic Port-Rear 3/4 Tracking Shot over Landed Acclamator West toward smoking Core Ship!
		_tune_geonosis_atmosphere(0.32, 0.68)
		var u2: float = _cine_ease((t - REP_ACT1_END) / (REP_ACT2_END - REP_ACT1_END), 0.55)
		# Camera rides off the WEST/PORT-REAR quarter looking NE across ALL 5 ships, Acclamator prow below, & Core Ship plume ahead!
		var side_d: float = lerpf(-58.0, -46.0, u2)
		var fwd_d: float = lerpf(-64.0, -44.0, u2)
		var up_d: float = lerpf(16.0, 12.0, u2)
		var cam_p: Vector3 = lead_pos + lead_right * side_d + lead_fwd * fwd_d + lead_up * up_d
		var look_p: Vector3 = lead_pos + lead_fwd * 28.0 + lead_right * 6.0 - lead_up * 10.0
		var fov2: float = lerpf(56.0, 52.0, u2)
		_set_camera_cinematic(cam_p, look_p, fov2, lerpf(-4.2, -2.5, u2), 0.28, t)

	else:
		# Act 3 (6.8..9.5s): High Sunlit Backlit Geonosis Crane Establishing Shot!
		_tune_geonosis_atmosphere(0.26, 0.52)
		var u3: float = _cine_ease((t - REP_ACT2_END) / (OUTRO_DURATION - REP_ACT2_END), 0.60)
		var canyon_y: float = _sample_geo_y(-45.0, 180.0)
		var cam_p := Vector3(lerpf(-25.0, -95.0, u3), canyon_y + lerpf(255.0, 355.0, u3), lerpf(145.0, 285.0, u3))
		var look_p := Vector3(lerpf(295.0, 320.0, u3), _geo_core_origin.y + lerpf(115.0, 165.0, u3), -1340.0)
		var fov3: float = lerpf(55.0, 59.0, u3)
		_set_camera_cinematic(cam_p, look_p, fov3, lerpf(-1.2, 0.4, u3), 0.12, t)


# =============================================================================
# GEONOSIS SEQUENCE B: SEPARATIST (CIS) VICTORY (3 ACTS, 9.5s)
# =============================================================================

func _apply_geonosis_cis_frame(t: float, emit_live_fx: bool, prev_t: float) -> void:
	if t < CIS_ACT1_END:
		_act = 1
	elif t < CIS_ACT2_END:
		_act = 2
	else:
		_act = 3

	# 1. Drive intact Lucrehulk Core Ship majestic upward liftoff across Acts 1 -> 3!
	#    Act 1 (0..3.3s): lifts +270m with ventral blue-white thruster blazing clearly above desert floor!
	var lift_y: float = 0.0
	if t <= CIS_ACT1_END:
		var u1_l: float = clampf(t / CIS_ACT1_END, 0.0, 1.0)
		lift_y = 48.0 + 270.0 * pow(u1_l, 1.24)
	else:
		var u_rest: float = clampf((t - CIS_ACT1_END) / (OUTRO_DURATION - CIS_ACT1_END), 0.0, 1.0)
		lift_y = 318.0 + 390.0 * u_rest

	var core_pos: Vector3 = _geo_core_origin + Vector3(sin(t * 0.7) * 6.0, lift_y, -t * 14.0)
	if _geo_core_ship != null and is_instance_valid(_geo_core_ship):
		_geo_core_ship.global_position = core_pos
		_geo_core_ship.rotation_degrees = Vector3(1.5 - clampf(t / OUTRO_DURATION, 0.0, 1.0) * 3.5, -22.0 + t * 1.4, -2.5)

	# Keep SPHA-T beams dead & dust crash wave hidden
	if _battle != null and is_instance_valid(_battle):
		var dw: Node3D = _battle.get("_geo_dust_wave") as Node3D
		if dw != null and is_instance_valid(dw):
			dw.visible = false

	# Position & animate ventral blue-white liftoff thruster plumes clearly beneath Core Ship!
	if _cis_liftoff_root != null and is_instance_valid(_cis_liftoff_root):
		_cis_liftoff_root.visible = (_act == 1 or _act == 3)
		_cis_liftoff_root.global_position = core_pos + Vector3(0.0, -265.0, 0.0)
		var pulse_l: float = 0.92 + 0.10 * sin(t * 18.0)
		_cis_liftoff_root.scale = Vector3(1.12, pulse_l, 1.12)
		for pmat in _cis_liftoff_mats:
			pmat.set_shader_parameter("sim_t", t)
		if _cis_liftoff_light != null:
			_cis_liftoff_light.light_energy = (16.0 if _act == 1 else 12.0) * pulse_l

	# Animate swirling golden liftoff dust shock-rings on the desert floor under Core Ship
	for dr in _cis_dust_rings:
		var dmi: MeshInstance3D = dr["node"] as MeshInstance3D
		dmi.visible = (_act == 1)
		if _act == 1:
			var prog: float = fposmod(t * 0.34 + float(dr["phase"]), 1.0)
			var rad: float = lerpf(210.0, 760.0, pow(prog, 0.72))
			dmi.scale = Vector3(rad, 1.0, rad)
			var dm: ShaderMaterial = dr["mat"] as ShaderMaterial
			dm.set_shader_parameter("progress", prog)
			dm.set_shader_parameter("sim_t", t)

	# Act 1 burning Republic SPHA-T ridge wrecks & smoke
	for wn in _cis_spha_wrecks:
		if is_instance_valid(wn):
			wn.visible = (_act == 1)
	if _cis_ridge_plumes != null and is_instance_valid(_cis_ridge_plumes):
		_cis_ridge_plumes.visible = (_act == 1)

	# Live audio / flare milestones
	if _trigger_milestone_once("cis_spha_boom1", emit_live_fx, prev_t, t, 0.35):
		_play_sfx_safe("exp_capital", -2.0)
		_trigger_flare_safe(Color(0.42, 0.84, 1.0), 0.72, Vector2(0.52, 0.42), 0.90)
	if _trigger_milestone_once("cis_acc_boom", emit_live_fx, prev_t, t, 3.85):
		_play_sfx_safe("exp_capital", -1.0)
		_trigger_flare_safe(Color(1.0, 0.42, 0.14), 0.84, Vector2(0.46, 0.56), 0.95)
	if _trigger_milestone_once("cis_swarm_pass", emit_live_fx, prev_t, t, 4.75):
		_play_sfx_safe("flyby_vulture", -3.0)
	if _trigger_milestone_once("cis_act3_reveal", emit_live_fx, prev_t, t, 6.75):
		_trigger_flare_safe(Color(1.0, 0.46, 0.18), 0.58, Vector2(0.50, 0.38), 1.0)

	# 2. Act 2: Burning Landed Acclamator West + 7-Ship CIS Swarm + Arching Hailfire Missiles + 2 Fleeing LAATs!
	if _cis_acc_plumes != null and is_instance_valid(_cis_acc_plumes):
		_cis_acc_plumes.visible = (_act == 2)

	var acc_w: Vector3 = _get_acc_west_center()
	var swarm_lead_p := Vector3.ZERO
	var swarm_fwd := Vector3.FORWARD
	var swarm_right := Vector3.RIGHT
	var swarm_up := Vector3.UP

	if _act == 2:
		var u2: float = _cine_ease((t - CIS_ACT1_END) / (CIS_ACT2_END - CIS_ACT1_END), 0.35)
		# Fast low canyon sweep bringing the 7-ship CIS swarm close and menacing right across the camera & burning Acclamator!
		var sp0: Vector3 = acc_w + Vector3(215.0, 122.0, -195.0)
		var sp1: Vector3 = acc_w + Vector3(-55.0, 146.0, 195.0)
		var sc1: Vector3 = sp0.lerp(sp1, 0.35) + Vector3(45.0, -12.0, 0.0)
		var sc2: Vector3 = sp0.lerp(sp1, 0.70) + Vector3(24.0, 14.0, 0.0)
		swarm_lead_p = _bezier3(sp0, sc1, sc2, sp1, u2)
		swarm_fwd = _bezier3_tangent(sp0, sc1, sc2, sp1, u2)
		swarm_right = swarm_fwd.cross(Vector3.UP)
		swarm_right = swarm_right.normalized() if swarm_right.length_squared() > 0.001 else Vector3.RIGHT
		swarm_up = swarm_right.cross(swarm_fwd).normalized()

	for cs in _cis_swarm:
		var sn: Node3D = cs["node"] as Node3D
		sn.visible = (_act == 2)
		if _act == 2:
			var off_v: Vector3 = cs["off"] as Vector3
			var weave: float = sin(t * 1.15 + float(cs["idx"]) * 1.5) * 1.65
			var p_s: Vector3 = swarm_lead_p + swarm_right * (off_v.x + weave) + swarm_up * (off_v.y + cos(t * 0.95 + float(cs["idx"])) * 1.15) - swarm_fwd * off_v.z
			_safe_look_at_from_position(sn, p_s, p_s + swarm_fwd * 120.0, swarm_up)
			sn.rotate_object_local(Vector3.BACK, float(cs["bank"]) + sin(t * 0.90 + float(cs["idx"])) * 0.055)

	# Scorching crimson CIS blaster bolts from the swarm across the burning Acclamator
	for bm in _bolts:
		if not bm.has("dynamic_cis_idx"):
			continue
		var mi: MeshInstance3D = bm["node"] as MeshInstance3D
		if _act != 2:
			mi.visible = false
			continue
		var sidx: int = int(bm["dynamic_cis_idx"])
		var owner_n: Node3D = (_cis_swarm[sidx] as Dictionary)["node"] as Node3D
		var ob: Basis = owner_n.global_transform.basis
		var cyc: float = fposmod((t - CIS_ACT1_END) + float(bm["phase"]), 0.62)
		var u_b: float = cyc / 0.62
		var sx: float = float(bm["side_sign"]) * 3.4
		var m_start: Vector3 = owner_n.global_position + ob.x * sx - ob.z * 6.5
		var b_dir: Vector3 = (-ob.z - ob.y * 0.08).normalized()
		var p_tail: Vector3 = m_start + b_dir * (14.0 + u_b * 230.0)
		var p_head: Vector3 = p_tail + b_dir * 32.0
		mi.visible = true
		(bm["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(mi, p_tail, p_head, float(bm["radius"]))

	# 2 Surviving Republic LAAT/i Gunships peeling off upward & trailing heavy dark damage smoke!
	var laat_positions: Array[Vector3] = [Vector3.ZERO, Vector3.ZERO]
	var laat_fwds: Array[Vector3] = [Vector3.FORWARD, Vector3.FORWARD]
	for fl in _cis_flee_laats:
		var fn: Node3D = fl["node"] as Node3D
		fn.visible = (_act == 2)
		if _act == 2:
			var fi: int = int(fl["idx"])
			var u2: float = clampf((t - CIS_ACT1_END) / (CIS_ACT2_END - CIS_ACT1_END), 0.0, 1.0)
			var lp0: Vector3 = acc_w + Vector3(-55.0 - float(fi) * 48.0, 102.0 + float(fi) * 26.0, 45.0 + float(fi) * 52.0)
			var lp1: Vector3 = acc_w + Vector3(-285.0 - float(fi) * 65.0, 265.0 + float(fi) * 38.0, -135.0 - float(fi) * 40.0)
			var lc1: Vector3 = lp0.lerp(lp1, 0.38) + Vector3(-35.0, 32.0, -20.0)
			var lc2: Vector3 = lp0.lerp(lp1, 0.72) + Vector3(-20.0, 52.0, -10.0)
			var p_now: Vector3 = _bezier3(lp0, lc1, lc2, lp1, u2)
			var fwd_l: Vector3 = _bezier3_tangent(lp0, lc1, lc2, lp1, u2)
			_safe_look_at_from_position(fn, p_now, p_now + fwd_l * 60.0, Vector3.UP)
			fn.rotate_object_local(Vector3.BACK, 0.42 if fi == 0 else -0.34)
			laat_positions[fi] = p_now
			laat_fwds[fi] = fwd_l

	if _smoke_mm != null and is_instance_valid(_smoke_mm):
		_smoke_mm.visible = (_act == 2)
		if _act == 2 and _smoke_mm.multimesh != null:
			_smoke_mat.set_shader_parameter("sim_t", t)
			var mm: MultiMesh = _smoke_mm.multimesh
			for si in range(_smoke_seeds.size()):
				var ss: Dictionary = _smoke_seeds[si]
				var li: int = int(ss["laat_idx"])
				var fr: float = float(ss["frac"])
				var sd_v: float = float(ss["seed"])
				var back_p: Vector3 = laat_positions[li] - laat_fwds[li] * (8.0 + fr * 118.0) + Vector3(sin(t * 2.1 + sd_v) * (2.0 + fr * 8.0), fr * 16.0, cos(t * 1.9 + sd_v) * (2.0 + fr * 8.0))
				var sz: float = lerpf(3.2, 18.5, fr)
				mm.set_instance_transform(si, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * sz), back_p))
				var heat: float = clampf(1.0 - fr * 2.8, 0.0, 1.0) * 0.75
				var alpha_p: float = sin(clampf(fr, 0.0, 1.0) * PI) * 0.78
				mm.set_instance_color(si, Color(heat, 0.0, fposmod(sd_v * 0.13, 1.0), alpha_p))

	# 6 Arching Orange Hailfire Missile Salvos across Act 2
	for md in _cis_missiles:
		var rib: MeshInstance3D = md["ribbon"] as MeshInstance3D
		var tip: MeshInstance3D = md["tip"] as MeshInstance3D
		if _act != 2:
			rib.visible = false
			tip.visible = false
			continue
		var u_m: float = fposmod((t - CIS_ACT1_END) * 0.46 + float(md["phase"]), 1.0)
		var u_tail: float = maxf(0.0, u_m - 0.54)
		var p0: Vector3 = md["p0"] as Vector3
		var c1: Vector3 = md["c1"] as Vector3
		var c2: Vector3 = md["c2"] as Vector3
		var p1: Vector3 = md["p1"] as Vector3
		var im: ImmediateMesh = md["im"] as ImmediateMesh
		im.clear_surfaces()
		if u_m - u_tail > 0.02:
			var segs: int = 16
			var pts: Array[Vector3] = []
			for k in range(segs + 1):
				pts.append(_bezier3(p0, c1, c2, p1, lerpf(u_tail, u_m, float(k) / float(segs))))
			im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
			for k in range(pts.size()):
				var fk: float = float(k) / float(segs)
				var w: float = lerpf(3.0, 0.55, fk)
				var dv: Vector3 = (pts[mini(k + 1, pts.size() - 1)] - pts[maxi(k - 1, 0)]).normalized()
				var side_v: Vector3 = dv.cross(Vector3.UP)
				if side_v.length_squared() < 0.01:
					side_v = Vector3.RIGHT
				side_v = side_v.normalized() * w
				im.surface_set_uv(Vector2(0.0, fk)); im.surface_add_vertex(pts[k] - side_v)
				im.surface_set_uv(Vector2(1.0, fk)); im.surface_add_vertex(pts[k] + side_v)
			im.surface_end()
			im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
			for k in range(pts.size()):
				var fk: float = float(k) / float(segs)
				var w: float = lerpf(2.8, 0.50, fk)
				var up_v: Vector3 = Vector3.UP * w
				im.surface_set_uv(Vector2(0.0, fk)); im.surface_add_vertex(pts[k] - up_v)
				im.surface_set_uv(Vector2(1.0, fk)); im.surface_add_vertex(pts[k] + up_v)
			im.surface_end()
		rib.visible = true
		tip.visible = true
		tip.global_position = _bezier3(p0, c1, c2, p1, u_m)

	# 3. Act 3: 2 CIS Munificent Frigates + 6 Orbital + 4 Foreground Climbing Vulture/Tri-Fighter Escorts + Geonosis Rings!
	for mf in _cis_munificents:
		var mn: Node3D = mf["node"] as Node3D
		mn.visible = (_act == 3)
		if _act == 3:
			var side_s: float = float(mf["side"])
			var u3: float = clampf((t - CIS_ACT2_END) / (OUTRO_DURATION - CIS_ACT2_END), 0.0, 1.0)
			var mp: Vector3 = core_pos + Vector3(side_s * 545.0, 125.0 + (32.0 if side_s < 0.0 else -10.0) + u3 * 85.0, 210.0 - u3 * 120.0)
			mn.global_position = mp
			mn.rotation_degrees = Vector3(22.0, -148.0 if side_s < 0.0 else 152.0, side_s * -8.5)

	for od in _cis_orbit_droids:
		var on: Node3D = od["node"] as Node3D
		on.visible = (_act == 3)
		if _act == 3:
			var ang: float = float(od["phase"]) + t * float(od["speed"])
			var r_o: float = float(od["rad"])
			var p_now: Vector3 = core_pos + Vector3(cos(ang) * r_o, float(od["y_off"]) + sin(ang * 2.0) * 32.0, sin(ang) * r_o)
			var ang_n: float = ang + 0.08 * signf(float(od["speed"]))
			var p_nxt: Vector3 = core_pos + Vector3(cos(ang_n) * r_o, float(od["y_off"]) + sin(ang_n * 2.0) * 32.0, sin(ang_n) * r_o)
			_safe_look_at_from_position(on, p_now, p_nxt, Vector3.UP)
			on.rotate_object_local(Vector3.BACK, -0.45 * signf(float(od["speed"])))

	var canyon_y3_cis: float = _sample_geo_y(60.0, -120.0)
	var u3_cis: float = _cine_ease((t - CIS_ACT2_END) / (OUTRO_DURATION - CIS_ACT2_END), 0.55)
	var cam3_cis := Vector3(lerpf(120.0, 70.0, u3_cis), canyon_y3_cis + lerpf(320.0, 385.0, u3_cis), lerpf(40.0, -75.0, u3_cis))
	for ed in _cis_escort_droids:
		var en: Node3D = ed["node"] as Node3D
		en.visible = (_act == 3)
		if _act == 3:
			var eo: Vector3 = ed["off"] as Vector3
			var eidx: int = int(ed["idx"])
			var ep_now: Vector3 = cam3_cis + eo + Vector3(sin(t * 0.92 + float(eidx)) * 14.0 + u3_cis * 55.0 * (1.0 if eidx % 2 == 0 else -1.0), u3_cis * 130.0, -u3_cis * 180.0)
			var ep_nxt: Vector3 = ep_now + (core_pos - ep_now).normalized() * 80.0 + Vector3(0.0, 38.0, 0.0)
			_safe_look_at_from_position(en, ep_now, ep_nxt, Vector3.UP)
			en.rotate_object_local(Vector3.BACK, -0.34 if eidx % 2 == 0 else 0.34)

	if _cis_geo_rings != null and is_instance_valid(_cis_geo_rings):
		_cis_geo_rings.visible = (_act == 3)
		if _act == 3:
			_cis_geo_rings.global_position = Vector3(1350.0, core_pos.y + 2150.0, -4850.0)
			_cis_geo_rings.rotation_degrees = Vector3(36.0, -18.0, -24.0)

	_update_fireballs(t, _act, core_pos)

	# 4. Act-Specific Cinematic Cameras (CIS Victory)
	if _act == 1:
		# Act 1 (0.0..3.3s): Unobstructed SE low angle showcasing colossal ascending Core Ship + blazing blue-white ventral thruster + golden dust ring!
		_tune_geonosis_atmosphere(0.26, 0.64)
		var u1: float = _cine_ease(t / CIS_ACT1_END, 0.55)
		var fl_y: float = _sample_geo_y(785.0, -755.0)
		var cam_p := Vector3(lerpf(765.0, 815.0, u1), fl_y + lerpf(46.0, 38.0, u1), lerpf(-735.0, -685.0, u1))
		var look_p: Vector3 = core_pos + Vector3(12.0, lerpf(-195.0, -135.0, u1), 20.0)
		var fov1: float = lerpf(58.0, 54.0, u1)
		_set_camera_cinematic(cam_p, look_p, fov1, lerpf(1.6, 2.8, u1), 0.44, t)

	elif _act == 2:
		# Act 2 (3.3..6.6s): Clean exterior fast sweeping cam framing tight menacing CIS swarm over burning Acclamator + arching Hailfire rockets + fleeing LAATs!
		_tune_geonosis_atmosphere(0.30, 0.62)
		var u2: float = _cine_ease((t - CIS_ACT1_END) / (CIS_ACT2_END - CIS_ACT1_END), 0.55)
		var cam_p: Vector3 = acc_w + Vector3(lerpf(185.0, 152.0, u2), lerpf(142.0, 132.0, u2), lerpf(-135.0, 52.0, u2))
		var look_p: Vector3 = swarm_lead_p.lerp(acc_w + Vector3(-25.0, 88.0, 12.0), 0.34)
		var fov2: float = lerpf(56.0, 52.0, u2)
		_set_camera_cinematic(cam_p, look_p, fov2, lerpf(2.8, 4.4, u2), 0.36, t)

	else:
		# Act 3 (6.6..9.5s): High orbital-edge dramatic slow zoom lifting Core Ship + Munificents cleanly above banner!
		_tune_geonosis_atmosphere(0.22, 0.34)
		var look_p: Vector3 = core_pos + Vector3(0.0, lerpf(-95.0, -55.0, u3_cis), 0.0)
		var fov3: float = lerpf(58.0, 49.0, u3_cis)
		_set_camera_cinematic(cam3_cis, look_p, fov3, lerpf(1.2, -0.5, u3_cis), 0.14, t)


# =============================================================================
# ALL-28 THEATERS x 2 FACTIONS (54 NEW + 2 GEONOSIS = 56 OUTROS) ENGINE
# =============================================================================

func _sw(local_p: Vector3) -> Vector3:
	return _stage_center + _stage_basis * local_p


func _sd(local_d: Vector3) -> Vector3:
	return (_stage_basis * local_d).normalized()


func _sample_safe_ground_y(wx: float, wz: float) -> float:
	if _battle != null and is_instance_valid(_battle) and _battle.has_method("_sample_surface_ground_y"):
		return float(_battle.call("_sample_surface_ground_y", _theater_id, wx, wz))
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and _realworld_terrain.has_method("sample_height"):
		var rdy: bool = true
		if _realworld_terrain.has_method("is_ready"):
			rdy = bool(_realworld_terrain.call("is_ready"))
		if rdy:
			return float(_realworld_terrain.call("sample_height", wx, wz))
	var wy: float = float(_gen_spec.get("water_y", -9999.0))
	if wy > -5000.0:
		return wy
	if _battle != null and is_instance_valid(_battle):
		var mf: Variant = _battle.get("_min_floor_y")
		if mf is float or mf is int:
			return float(mf)
	return -135.0


func _clamp_cam_y(p: Vector3, min_clear: float = -1.0) -> Vector3:
	if _stage_is_surface:
		var eff_clear: float = min_clear if min_clear >= 0.0 else float(_gen_spec.get("surface_min_cam_clear", 55.0))
		var gy: float = _sample_safe_ground_y(p.x, p.z)
		if p.y < gy + eff_clear:
			p.y = gy + eff_clear
	return p


func _spec_v3(key: String, fallback: Vector3 = Vector3.ZERO) -> Vector3:
	var v: Variant = _gen_spec.get(key, fallback)
	if v is Vector3:
		return v as Vector3
	return fallback


func _set_generic_camera(cam_p: Vector3, look_p: Vector3, fov_deg: float, roll_deg: float, shake_amp: float, t: float) -> void:
	var cam_off_key: String = "cam1_off" if _act == 1 else ("cam2_off" if _act == 2 else "cam3_off")
	var look_off_key: String = "look1_off" if _act == 1 else ("look2_off" if _act == 2 else "look3_off")
	var c_eff: Vector3 = cam_p + _stage_basis * _spec_v3(cam_off_key, Vector3.ZERO)
	var l_eff: Vector3 = look_p + _stage_basis * _spec_v3(look_off_key, Vector3.ZERO)
	if _act == 1 and _gen_spec.has("world_look_act1"):
		var wl1: Vector3 = _spec_v3("world_look_act1", l_eff)
		var w1: float = clampf(float(_gen_spec.get("world_look_act1_w", 0.35)), 0.0, 1.0)
		l_eff = l_eff.lerp(wl1, w1)
	elif (_act == 2 or _act == 3) and _gen_spec.has("world_look_target"):
		var wlt: Vector3 = _spec_v3("world_look_target", l_eff)
		var ww: float = clampf(float(_gen_spec.get("world_look_weight", 0.38)), 0.0, 1.0)
		l_eff = l_eff.lerp(wlt, ww)
	c_eff = _clamp_cam_y(c_eff)
	var fov_eff: float = clampf(fov_deg + float(_gen_spec.get("fov_bias", 0.0)), 32.0, 78.0)
	_set_camera_cinematic(c_eff, l_eff, fov_eff, roll_deg, shake_amp, t)


func _compute_theater_stage_anchor() -> void:
	var sp: Vector3 = _gen_spec.get("stage_pos", Vector3(0.0, 220.0, -320.0)) as Vector3
	var yaw_d: float = float(_gen_spec.get("stage_yaw_deg", 0.0))
	var alt_above: float = float(_gen_spec.get("alt_above_ground", 220.0))
	_stage_basis = Basis(Vector3.UP, deg_to_rad(yaw_d))
	_scarif_orbit_mode = false

	# Explicit Scarif orbital vs surface detection so outro NEVER spawns underground or orbital shield on surface!
	if _theater_id == "scarif":
		var orb_flag: Variant = _battle.get("_scarif_in_orbit")
		if orb_flag is bool:
			_scarif_orbit_mode = bool(orb_flag)
		elif _player != null and is_instance_valid(_player):
			_scarif_orbit_mode = (_player.global_position.y > 1050.0)
		else:
			var orb_r: Node3D = _battle.get("_orbital_root") as Node3D
			_scarif_orbit_mode = (orb_r != null and is_instance_valid(orb_r) and orb_r.visible)

		if _scarif_orbit_mode:
			_stage_is_surface = false
			_stage_ground_y = 2280.0
			_stage_center = Vector3(120.0, 2560.0, -220.0)
			# Only in high orbit: switch Rebel surface outro to orbital Shield Gate shatter!
			if _gen_archetype == "scarif_rebel_surface":
				_gen_archetype = "heroic_defense_break"
				_gen_spec["target_glb"] = "res://assets/fotg/shield-gate.glb"
				_gen_spec["target_ext"] = 540.0
				_gen_spec["escort_glb"] = "res://assets/env/mc75_profundity_aaa.glb"
				_gen_spec["escort_ext"] = 600.0
				_gen_spec["has_transmission_beam"] = true
			if _player != null and is_instance_valid(_player) and _player.global_position.y < 1600.0:
				_player.global_position = Vector3(0.0, 2580.0, 520.0)
				_adjusted_player_atmo = true
				if _atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.has_method("update_now"):
					_atmo_transition.call("update_now")
		else:
			_stage_is_surface = true
			_stage_ground_y = -171.0
			_stage_center = Vector3(sp.x, _stage_ground_y + alt_above, sp.z)
			# Strictly hide orbital shield dome, orbital shield gate, and orbital root on Scarif surface!
			var sh_dome: Node3D = _battle.get("_planetary_shield_dome") as Node3D
			if sh_dome != null and is_instance_valid(sh_dome):
				sh_dome.visible = false
			var sc_gate: Node3D = _battle.get("_scarif_gate") as Node3D
			if sc_gate != null and is_instance_valid(sc_gate):
				sc_gate.visible = false
			var orb_root: Node3D = _battle.get("_orbital_root") as Node3D
			if orb_root != null and is_instance_valid(orb_root):
				orb_root.visible = false
			# On Scarif Imperial surface victory, reveal the real film-accurate skybox Death Star I on the horizon!
			if _winner == "empire" and bool(_gen_spec.get("use_skybox_emitter", false)):
				var cfx_sc := _get_cinema_fx()
				var we_sc: WorldEnvironment = _battle.get("_world_env") as WorldEnvironment
				if we_sc == null:
					we_sc = _battle.find_child("WorldEnvironment", true, false) as WorldEnvironment
				if cfx_sc != null and we_sc != null and cfx_sc.has_method("set_scarif_surface_death_star"):
					cfx_sc.call("set_scarif_surface_death_star", we_sc, 1.0)
				# Gently thin volumetric sky cumulus so the looming Death Star dish & emerald beam stay crystal-clear
				if _surface_root != null and is_instance_valid(_surface_root):
					var sc_clouds: Node = _surface_root.find_child("SkyCumulusLayer", true, false)
					if sc_clouds != null:
						for ch in sc_clouds.get_children():
							if ch is MeshInstance3D:
								var cmat := (ch as MeshInstance3D).material_override as ShaderMaterial
								if cmat != null:
									cmat.set_shader_parameter("opacity", 0.34)
				if cfx_sc != null and cfx_sc.has_method("set_sky_weather"):
					cfx_sc.call("set_sky_weather", 0.15, 0.0)
			# Measure live ScarifCitadelTower spire height so transmission beam erupts dead-center on its antenna dish
			_scarif_citadel_base = Vector3(0.0, -153.0, -340.0)
			_scarif_citadel_top = Vector3(0.0, 325.0, -340.0)
			if _surface_root != null and is_instance_valid(_surface_root):
				var cit_n: Node3D = _surface_root.find_child("ScarifCitadelTower", true, false) as Node3D
				if cit_n != null and is_instance_valid(cit_n):
					var sc_cat := _get_ship_catalog()
					var cp: Vector3 = cit_n.global_position
					_scarif_citadel_base = Vector3(cp.x, -153.0, cp.z)
					if sc_cat != null and sc_cat.has_method("_calc_aabb"):
						var ca: AABB = sc_cat.call("_calc_aabb", cit_n) as AABB
						if ca.size.y > 40.0:
							_scarif_citadel_top = Vector3(cp.x, cp.y + ca.position.y + ca.size.y - 6.0, cp.z)
						else:
							_scarif_citadel_top = Vector3(cp.x, -153.0 + 478.0, cp.z)
			if _player != null and is_instance_valid(_player) and _player.global_position.y > 480.0:
				_player.global_position = Vector3(sp.x, _stage_ground_y + 210.0, sp.z + 180.0)
				_adjusted_player_atmo = true
				if _atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.has_method("update_now"):
					_atmo_transition.call("update_now")
		return

	_stage_is_surface = bool(_gen_spec.get("is_surface", false))
	if _stage_is_surface:
		var max_g: float = _sample_safe_ground_y(sp.x, sp.z)
		for probe in [Vector2(-260.0, 0.0), Vector2(260.0, 0.0), Vector2(0.0, -320.0), Vector2(0.0, 260.0)]:
			var gy_p: float = _sample_safe_ground_y(sp.x + probe.x, sp.z + probe.y)
			if gy_p > max_g:
				max_g = gy_p
		_stage_ground_y = max_g
		_stage_center = Vector3(sp.x, max_g + alt_above, sp.z)
		# Keep AtmosphereTransition cleanly in surface atmospheric regime if player ended match in upper stratosphere
		if _player != null and is_instance_valid(_player) and _player.global_position.y > 600.0:
			_player.global_position = Vector3(sp.x, max_g + 150.0, sp.z + 180.0)
			_adjusted_player_atmo = true
			if _atmo_transition != null and is_instance_valid(_atmo_transition) and _atmo_transition.has_method("update_now"):
				_atmo_transition.call("update_now")
	else:
		_stage_ground_y = sp.y - 600.0
		_stage_center = sp


func _configure_generic_titles() -> void:
	var map_k: String = str(_gen_spec.get("kicker_map", _theater_id.to_upper()))
	var fac_n: String = str(_gen_spec.get("winner_faction_name", "ALLIANCE" if _winner == "alliance" else "EMPIRE"))
	_banner_kicker = "%s  -  %s" % [map_k, fac_n]
	_banner_title = "VICTORY" if _player_won else "DEFEAT"
	_banner_sub = str(_gen_spec.get("sub", "SECTOR SECURED"))


func _pick_generic_trio(is_ally_side: bool, prefer_player: bool) -> Array[String]:
	var sc := _get_ship_catalog()
	var pool_v: Variant = _gen_spec.get("ally_ships" if is_ally_side else "enemy_ships", [])
	var pool: Array[String] = []
	if pool_v is Array:
		for item in (pool_v as Array):
			pool.append(str(item))
	if pool.is_empty():
		pool = ["xwing", "awing", "ywing"] if is_ally_side else ["tie_fighter", "tie_interceptor", "tie_bomber"]

	var lead: String = pool[0]
	if prefer_player and _player_won and not _player_ship_id.is_empty() and sc != null:
		var ps: Dictionary = sc.call("get_ship", _player_ship_id) as Dictionary
		if not ps.is_empty():
			lead = _player_ship_id

	var trio: Array[String] = [lead]
	for cid in pool:
		if trio.size() >= 3:
			break
		if cid != lead:
			trio.append(cid)
	while trio.size() < 3:
		trio.append(pool[trio.size() % pool.size()])
	return trio


func _spawn_generic_squadron(ids: Array[String], label_prefix: String, scale_base: float = 1.42) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	var offs: Array = [
		[Vector3(0.0, 2.0, 0.0), scale_base, -0.22],
		[Vector3(-24.0, 7.5, 16.0), scale_base * 0.90, -0.28],
		[Vector3(24.0, -4.5, 15.0), scale_base * 0.90, -0.18],
	]
	for i in range(mini(ids.size(), offs.size())):
		var od: Array = offs[i]
		var n := _spawn_fighter_glb(ids[i], float(od[1]), "%s_%d" % [label_prefix, i])
		n.visible = false
		out.append({
			"node": n,
			"id": ids[i],
			"off": od[0] as Vector3,
			"bank": float(od[2]),
			"idx": i,
		})
	return out


func _spawn_shockwave_ring(pos: Vector3, max_radius: float, t0: float, dur: float, col: Color, tilt_deg: Vector3, act_mask: int) -> Dictionary:
	var smat := ShaderMaterial.new()
	smat.shader = _sh_shockwave
	smat.set_shader_parameter("ring_col", col)
	smat.set_shader_parameter("core_col", Color(1.0, 0.97, 0.88))
	smat.set_shader_parameter("progress", 0.0)
	smat.set_shader_parameter("intensity", 5.2)

	var mi := MeshInstance3D.new()
	mi.name = "OutroShockwaveRing"
	mi.mesh = _mesh_plane
	mi.material_override = smat
	mi.position = pos
	mi.rotation_degrees = tilt_deg
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.visible = false
	_outro_root.add_child(mi)
	_actor_count += 1

	var entry := {
		"node": mi,
		"mat": smat,
		"base_pos": pos,
		"max_r": max_radius,
		"t0": t0,
		"dur": maxf(0.5, dur),
		"act_mask": act_mask,
	}
	_gen_shockwaves.append(entry)
	return entry


func _spawn_superlaser_beam(beam_col: Color, core_col: Color, radius: float, intensity: float = 5.4) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _sh_superlaser
	mat.set_shader_parameter("beam_col", beam_col)
	mat.set_shader_parameter("core_col", core_col)
	mat.set_shader_parameter("intensity", intensity)
	mat.set_shader_parameter("fill_u", 1.0)
	var mi := MeshInstance3D.new()
	mi.name = "OutroSuperlaserBeam"
	mi.mesh = _mesh_cyl
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.visible = false
	_outro_root.add_child(mi)
	_actor_count += 1
	return {"node": mi, "mat": mat, "radius": radius}


func _spawn_torpedo_actor(p0: Vector3, p1: Vector3, col: Color, t0: float, dur: float, act_mask: int) -> void:
	var holder := Node3D.new()
	holder.name = "OutroTorpedo"
	holder.visible = false
	_outro_root.add_child(holder)

	var orb_mat := StandardMaterial3D.new()
	orb_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	orb_mat.albedo_color = Color(1.0, 0.96, 0.88)
	orb_mat.emission_enabled = true
	orb_mat.emission = col
	orb_mat.emission_energy_multiplier = 7.0

	var orb := MeshInstance3D.new()
	orb.mesh = _mesh_sphere_hi
	orb.scale = Vector3.ONE * 2.2
	orb.material_override = orb_mat
	orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(orb)

	var hmat := ShaderMaterial.new()
	hmat.shader = _sh_halo
	hmat.set_shader_parameter("halo_col", col)
	hmat.set_shader_parameter("gain", 4.4)
	hmat.set_shader_parameter("alpha_mul", 0.94)
	var halo := MeshInstance3D.new()
	halo.mesh = _mesh_quad
	halo.scale = Vector3.ONE * 14.0
	halo.material_override = hmat
	halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(halo)

	var tail := _spawn_beam_cylinder(col, Color(1.0, 0.98, 0.92), 1.35, 4.8)
	_gen_torpedoes.append({
		"node": holder,
		"tail": tail,
		"p0": p0,
		"p1": p1,
		"t0": t0,
		"dur": maxf(0.35, dur),
		"act_mask": act_mask,
	})


func _spawn_debris_chunks(origin: Vector3, count: int, t0: float, act_mask: int) -> void:
	var sc := _get_ship_catalog()
	if sc == null:
		return
	var debris_glbs: Array[String] = [
		"res://assets/og/isd_debris_bow.glb",
		"res://assets/og/isd_debris_mid.glb",
		"res://assets/og/isd_debris_stern.glb",
		"res://assets/fotg/debris01.glb",
		"res://assets/fotg/debris02.glb",
		"res://assets/fotg/debris03.glb",
		"res://assets/fotg/debris04.glb",
	]
	var valid_glbs: Array[String] = []
	for p in debris_glbs:
		if ResourceLoader.exists(p):
			valid_glbs.append(p)
	if valid_glbs.is_empty():
		return

	for i in range(count):
		var gpath: String = valid_glbs[i % valid_glbs.size()]
		var ext: float = 26.0 + float(i % 4) * 14.0
		var dn: Node3D = sc.call("instantiate_glb", gpath, ext, float(i * 47), false) as Node3D
		if dn == null:
			continue
		dn.name = "OutroDebris_%d" % i
		dn.visible = false
		_tint_wreck_dark(dn)
		_outro_root.add_child(dn)
		_actor_count += 1
		var ang: float = (float(i) / float(maxi(1, count))) * TAU + 0.35
		var elev: float = -0.25 + float((i * 7) % 5) * 0.16
		var vel: Vector3 = _sd(Vector3(cos(ang), elev, sin(ang))) * (85.0 + float(i % 3) * 48.0)
		var spin := Vector3(0.9 + float(i % 3) * 0.5, 1.2 - float(i % 2) * 0.7, 0.8 + float(i % 4) * 0.4)
		_gen_debris.append({
			"node": dn,
			"origin": origin + _stage_basis * Vector3(cos(ang) * 28.0, elev * 24.0, sin(ang) * 28.0),
			"vel": vel,
			"spin": spin,
			"t0": t0,
			"act_mask": act_mask,
		})


func _spawn_env_props() -> void:
	var sc := _get_ship_catalog()
	if sc == null:
		return
	if bool(_gen_spec.get("has_asteroids", false)):
		var ast_a: String = "res://assets/env/asteroid_aaa_large.glb"
		var ast_b: String = "res://assets/env/asteroid_aaa_medium.glb"
		var ast_specs: Array = [
			[Vector3(-190.0, 55.0, -280.0), 110.0, Vector3(0.18, 0.24, 0.14)],
			[Vector3(210.0, -35.0, -360.0), 95.0, Vector3(-0.22, 0.16, 0.20)],
			[Vector3(-280.0, -70.0, -640.0), 140.0, Vector3(0.14, -0.20, 0.18)],
			[Vector3(260.0, 95.0, -580.0), 120.0, Vector3(-0.16, 0.22, -0.12)],
			[Vector3(45.0, 145.0, -490.0), 82.0, Vector3(0.24, -0.18, 0.15)],
		]
		for ai in range(ast_specs.size()):
			var ap: Array = ast_specs[ai]
			var gp: String = ast_a if (ai % 2 == 0 and ResourceLoader.exists(ast_a)) else ast_b
			if ResourceLoader.exists(gp):
				var an: Node3D = sc.call("instantiate_glb", gp, float(ap[1]), float(ai * 62), false) as Node3D
				if an != null:
					an.name = "OutroAsteroid_%d" % ai
					an.position = _sw(ap[0] as Vector3)
					_outro_root.add_child(an)
					_actor_count += 1
					_gen_props.append({"node": an, "spin": ap[2] as Vector3})

	if bool(_gen_spec.get("has_ice_shards", false)) and ResourceLoader.exists("res://assets/env/sinta_ice_shard_aaa.glb"):
		var ice_specs: Array = [
			[Vector3(-230.0, 75.0, -320.0), 145.0, Vector3(0.08, 0.12, 0.06)],
			[Vector3(245.0, -40.0, -390.0), 130.0, Vector3(-0.10, 0.08, 0.09)],
			[Vector3(-310.0, -85.0, -760.0), 210.0, Vector3(0.06, -0.09, 0.07)],
			[Vector3(320.0, 125.0, -710.0), 185.0, Vector3(-0.08, 0.11, -0.06)],
		]
		for ii in range(ice_specs.size()):
			var ip: Array = ice_specs[ii]
			var icen: Node3D = sc.call("instantiate_glb", "res://assets/env/sinta_ice_shard_aaa.glb", float(ip[1]), float(ii * 78), false) as Node3D
			if icen != null:
				icen.name = "OutroIceShard_%d" % ii
				icen.position = _sw(ip[0] as Vector3)
				_outro_root.add_child(icen)
				_actor_count += 1
				_gen_props.append({"node": icen, "spin": ip[2] as Vector3})


func _spawn_generic_smoke_plumes(pts: Array, heights: Array, radii: Array, ember_c: Color, seed_v: int) -> void:
	var cfx := _get_cinema_fx()
	if cfx != null and cfx.has_method("build_volumetric_billow_plumes"):
		_gen_plumes = cfx.call(
			"build_volumetric_billow_plumes",
			pts, heights, radii,
			Color(0.11, 0.10, 0.10),
			ember_c,
			_sd(Vector3(0.65, 0.18, 0.62)),
			seed_v
		) as Node3D
		if _gen_plumes != null:
			_gen_plumes.visible = false
			_outro_root.add_child(_gen_plumes)


func _spawn_dynamic_squad_bolts(squad_size: int, laser_col: Color, act_mask: int, tag_key: String) -> void:
	for bi in range(6):
		var bm := _spawn_beam_cylinder(laser_col, Color(0.96, 0.99, 1.0), 0.42, 5.2)
		bm[tag_key] = bi % maxi(1, squad_size)
		bm["side_sign"] = -1.0 if (bi % 2 == 0) else 1.0
		bm["phase"] = float(bi) * 0.28
		bm["act_mask"] = act_mask
		_bolts.append(bm)


# =============================================================================
# GENERIC OUTRO BUILDER DISPATCH (7 BESPOKE ARCHETYPES)
# =============================================================================

func _build_generic_outro() -> void:
	_cine_light = OmniLight3D.new()
	_cine_light.name = "OutroExplosionLight"
	_cine_light.light_color = _gen_spec.get("fire_col", Color(1.0, 0.52, 0.16)) as Color
	_cine_light.light_energy = 0.0
	_cine_light.omni_range = 1100.0
	_cine_light.omni_attenuation = 1.25
	_outro_root.add_child(_cine_light)

	_spawn_env_props()

	match _gen_archetype:
		"scarif_rebel_surface":
			_build_arch_scarif_rebel_surface()
		"superweapon_kill":
			_build_arch_superweapon_kill()
		"superlaser_execution":
			_build_arch_superlaser_execution()
		"capital_kill":
			_build_arch_capital_kill()
		"evacuation_escape":
			_build_arch_evacuation_escape()
		"heroic_defense_break":
			_build_arch_heroic_defense()
		"orbital_glassing":
			_build_arch_orbital_glassing()
		"blockade_lockdown":
			_build_arch_blockade_lockdown()
		_:
			_build_arch_capital_kill()


func _build_arch_scarif_rebel_surface() -> void:
	# Bespoke Rogue One Scarif Surface Rebel Victory: ZERO orbital shield gate or MC75 on the beach!
	# Frames the live 480m Scarif Citadel Tower, turquoise tropical lagoon, burning Imperial beach AT-ACTs,
	# spiraling TIE Interceptor, blazing cyan Death Star Plans Transmission Beam, and Blue Squadron flyby.
	var hero_ids: Array[String] = _pick_generic_trio(true, true)
	var sq_sc: float = float(_gen_spec.get("squad_scale", 1.52))
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroScarifBlue", sq_sc)

	var cit_b: Vector3 = _scarif_citadel_base
	var cit_t: Vector3 = _scarif_citadel_top
	var laser_c: Color = _gen_spec.get("ally_laser", Color(1.0, 0.24, 0.16)) as Color
	var foe_l: Color = _gen_spec.get("enemy_laser", Color(0.24, 1.0, 0.34)) as Color
	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.52, 0.14)) as Color
	var beam_c: Color = Color(0.24, 0.92, 1.0)

	# 1. Two smoking/burning destroyed Imperial beach AT-ACT wrecks flanking the Citadel beach approaches
	var sc := _get_ship_catalog()
	var atact_glb: String = "res://assets/fotg/atact.glb"
	if not ResourceLoader.exists(atact_glb):
		atact_glb = "res://assets/fotg/at_at.glb"
	var wreck_specs: Array = [
		[Vector3(cit_b.x - 185.0, -165.0, cit_b.z + 250.0), 44.0, 32.0, -24.0],
		[Vector3(cit_b.x + 210.0, -165.0, cit_b.z + 205.0), 44.0, -42.0, 26.0],
	]
	var smoke_pts: Array = []
	for wi in range(wreck_specs.size()):
		var ws: Array = wreck_specs[wi]
		var wp: Vector3 = ws[0] as Vector3
		var wy: float = maxf(-168.0, _sample_safe_ground_y(wp.x, wp.z))
		wp.y = wy + 12.0
		if sc != null and ResourceLoader.exists(atact_glb):
			var wn: Node3D = sc.call("instantiate_glb", atact_glb, float(ws[1]), float(ws[2]), false) as Node3D
			if wn != null:
				wn.name = "OutroScarifAtActWreck_%d" % wi
				wn.position = wp
				wn.rotation_degrees = Vector3(14.0, float(ws[2]), float(ws[3]))
				_tint_wreck_dark(wn)
				_outro_root.add_child(wn)
				_scarif_beach_wrecks.append(wn)
				_actor_count += 1
		smoke_pts.append(wp + Vector3(0.0, 14.0, 0.0))
		_spawn_fireball_actor(wp + Vector3(-8.0, 18.0, 4.0), 34.0, 0.45 + float(wi) * 0.55, 2.4, 3.2 + float(wi) * 2.4, 7, fire_c)
		_spawn_fireball_actor(wp + Vector3(12.0, 26.0, -8.0), 42.0, 1.55 + float(wi) * 0.45, 2.5, 7.1 + float(wi) * 3.1, 7, fire_c)

	# Lagoon reef crash explosion where the crippled TIE goes down in Act 2
	var reef_hit := Vector3(cit_b.x + 255.0, -158.0, cit_b.z + 75.0)
	_spawn_fireball_actor(reef_hit, 72.0, 4.85, 2.4, 14.2, 6, fire_c)
	_spawn_shockwave_ring(reef_hit + Vector3(0.0, 8.0, 0.0), 220.0, 4.92, 1.9, Color(0.56, 0.94, 1.0), Vector3(0.0, 18.0, 0.0), 6)
	smoke_pts.append(reef_hit + Vector3(0.0, 10.0, 0.0))
	_spawn_generic_smoke_plumes(smoke_pts, [290.0, 320.0, 240.0], [34.0, 38.0, 28.0], fire_c, 1901)

	# 2. Crippled TIE Interceptor spiraling past the Citadel spire into the reef in Act 2
	_scarif_crash_tie = _spawn_fighter_glb("tie_interceptor", 1.65, "OutroScarifCrippledTie")
	_scarif_crash_tie.visible = false

	# 3. Blazing Rogue One Cyan Death Star Plans Transmission Beam erupting from Citadel antenna dish!
	var tb_core := _spawn_superlaser_beam(beam_c, Color(0.95, 1.0, 1.0), 8.5, 6.2)
	tb_core["kind"] = "scarif_citadel_core"
	_gen_superbeams.append(tb_core)
	var tb_sh := _spawn_superlaser_beam(Color(0.14, 0.68, 1.0), Color(0.62, 0.96, 1.0), 22.0, 2.5)
	tb_sh["kind"] = "scarif_citadel_sheath"
	_gen_superbeams.append(tb_sh)

	var hmat := ShaderMaterial.new()
	hmat.shader = _sh_halo
	hmat.set_shader_parameter("halo_col", beam_c)
	hmat.set_shader_parameter("gain", 5.8)
	hmat.set_shader_parameter("alpha_mul", 0.96)
	var dish_flare := MeshInstance3D.new()
	dish_flare.name = "OutroScarifDishFlare"
	dish_flare.mesh = _mesh_quad
	dish_flare.material_override = hmat
	dish_flare.scale = Vector3.ONE * 115.0
	dish_flare.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	dish_flare.visible = false
	_outro_root.add_child(dish_flare)
	_gen_superbeams.append({"node": dish_flare, "mat": hmat, "kind": "scarif_dish_flare"})

	# Rising cyan transmission pulse rings around the Citadel dish
	_spawn_shockwave_ring(cit_t + Vector3(0.0, 12.0, 0.0), 260.0, 3.52, 1.85, beam_c, Vector3(0.0, 0.0, 0.0), 6)
	_spawn_shockwave_ring(cit_t + Vector3(0.0, 95.0, 0.0), 340.0, 4.35, 2.10, Color(0.55, 0.96, 1.0), Vector3(0.0, 24.0, 0.0), 6)

	# 4. Act 1 & Act 3 Blue Squadron blaster streaks + scattered Imperial flak across the beach
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 5, "gen_hero_idx")
	for fi in range(6):
		var fp0 := Vector3(cit_b.x - 190.0 + float(fi) * 78.0, -125.0 + float(fi % 2) * 35.0, cit_b.z + 240.0)
		var fp1 := Vector3(cit_b.x - 120.0 + float(fi) * 65.0, 120.0 + float(fi % 3) * 45.0, cit_b.z + 520.0)
		_spawn_bolt_actor(fp0, fp1, foe_l, float(fi) * 0.25, 0.92, 0.65, 0.72, 62.0, 1)


func _build_arch_superweapon_kill() -> void:
	var is_ally: bool = (_winner == "alliance")
	var hero_ids: Array[String] = _pick_generic_trio(is_ally, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroSW", float(_gen_spec.get("squad_scale", 1.48)))

	var sw_pos: Vector3 = _sw(Vector3(0.0, 48.0, -780.0) + _spec_v3("target_pos_off"))
	var tgt_glb: String = str(_gen_spec.get("target_glb", "res://assets/og/ds_globe.glb"))
	var tgt_ext: float = float(_gen_spec.get("target_ext", 760.0))
	if not tgt_glb.is_empty() and not bool(_gen_spec.get("use_skybox_target", false)) and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(tgt_glb, tgt_ext, "empire", "OutroSuperweaponTarget")
		_gen_primary_cap.position = sw_pos

	# Optional Executor plunging alongside Death Star II on Endor!
	if bool(_gen_spec.get("has_executor_dive", false)) and ResourceLoader.exists("res://assets/fotg/executor.glb"):
		var ex_n := _spawn_capital_glb("res://assets/fotg/executor.glb", 760.0, "empire", "OutroExecutorDive")
		_gen_secondary_caps.append({"node": ex_n, "kind": "executor_dive"})

	# Victorious escort flagship in Act 3
	var esc_glb: String = str(_gen_spec.get("escort_glb", "res://assets/fotg/cr90.glb"))
	var esc_ext: float = float(_gen_spec.get("escort_ext", 360.0))
	if not esc_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		var esc_n := _spawn_capital_glb(esc_glb, esc_ext, _winner, "OutroVictoryEscort")
		esc_n.visible = false
		_gen_secondary_caps.append({"node": esc_n, "kind": "act3_escort"})

	var torp_c: Color = _gen_spec.get("torp_col", Color(1.0, 0.84, 0.30)) as Color
	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.46, 0.12)) as Color
	var shock_c: Color = _gen_spec.get("shock_col", Color(1.0, 0.72, 0.28)) as Color
	var laser_c: Color = _gen_spec.get("ally_laser" if is_ally else "enemy_laser", Color(1.0, 0.24, 0.16)) as Color

	# Twin proton torpedoes streaking into core in Act 1
	_spawn_torpedo_actor(_sw(Vector3(-28.0, 26.0, -140.0)), sw_pos + _stage_basis * Vector3(-8.0, -12.0, 120.0), torp_c, 0.65, 1.95, 1)
	_spawn_torpedo_actor(_sw(Vector3(28.0, 22.0, -130.0)), sw_pos + _stage_basis * Vector3(10.0, -6.0, 120.0), torp_c, 0.82, 1.85, 1)

	# Chained core & mega detonation fireballs across Acts 1 -> 2 -> glowing embers in Act 3
	var fb_specs: Array = [
		[Vector3(0.0, -8.0, 125.0), 110.0, 2.55, 1.8, 1.4, 3],
		[Vector3(-95.0, 42.0, 95.0), 145.0, 3.15, 2.5, 3.1, 3],
		[Vector3(110.0, -35.0, 80.0), 155.0, 3.35, 2.6, 5.2, 3],
		[Vector3(0.0, 18.0, 40.0), 295.0, 3.45, 3.2, 7.8, 6],
		[Vector3(-155.0, 85.0, -30.0), 210.0, 3.95, 2.9, 9.6, 6],
		[Vector3(165.0, -65.0, -45.0), 225.0, 4.25, 2.8, 11.4, 6],
		[Vector3(-30.0, 120.0, 10.0), 240.0, 4.65, 3.1, 13.7, 6],
	]
	for fbs in fb_specs:
		_spawn_fireball_actor(sw_pos + _stage_basis * (fbs[0] as Vector3), float(fbs[1]), float(fbs[2]), float(fbs[3]), float(fbs[4]), int(fbs[5]), fire_c)

	# Dual tilted Praxis equatorial shockwave rings expanding explosively in Act 2!
	_spawn_shockwave_ring(sw_pos, 960.0, 3.55, 2.95, shock_c, Vector3(64.0, 14.0, -24.0), 2)
	_spawn_shockwave_ring(sw_pos, 720.0, 4.15, 2.60, Color(1.0, 0.92, 0.72), Vector3(-52.0, 32.0, 18.0), 2)

	# Spinning hull debris chunks exploding outward in Act 2 & drifting in Act 3
	_spawn_debris_chunks(sw_pos, 10, 3.55, 6)

	# Celebratory hero blaster streaks in Act 1 & Act 3
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 5, "gen_hero_idx")

	# Distant defensive enemy flak streaking past in Act 1
	var foe_l: Color = _gen_spec.get("enemy_laser" if is_ally else "ally_laser", Color(0.24, 1.0, 0.34)) as Color
	for fi in range(6):
		var fp0: Vector3 = sw_pos + _stage_basis * Vector3(-180.0 + float(fi) * 72.0, -50.0 + float(fi % 3) * 65.0, 120.0)
		var fp1: Vector3 = _sw(Vector3(-120.0 + float(fi) * 58.0, 45.0 - float(fi % 2) * 55.0, 120.0))
		_spawn_bolt_actor(fp0, fp1, foe_l, float(fi) * 0.24, 0.88, 0.62, 0.75, 68.0, 1)


func _build_arch_superlaser_execution() -> void:
	var is_ally: bool = (_winner == "alliance")
	var hero_ids: Array[String] = _pick_generic_trio(is_ally, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroSL", float(_gen_spec.get("squad_scale", 1.48)))

	var emit_glb: String = str(_gen_spec.get("emitter_glb", "res://assets/og/ds_globe.glb"))
	var emit_ext: float = float(_gen_spec.get("emitter_ext", 840.0))
	if not emit_glb.is_empty() and not bool(_gen_spec.get("use_skybox_emitter", false)) and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(emit_glb, emit_ext, "empire", "OutroSuperlaserEmitter")
		_gen_primary_cap.position = _sw(Vector3(-340.0, 150.0, -760.0) + _spec_v3("target_pos_off"))

	var vic_glb: String = str(_gen_spec.get("victim_glb", "res://assets/env/mc80_homeone_aaa.glb"))
	var vic_ext: float = float(_gen_spec.get("victim_ext", 560.0))
	if not vic_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		var vic_n := _spawn_capital_glb(vic_glb, vic_ext, "alliance", "OutroSuperlaserVictim")
		_gen_secondary_caps.append({"node": vic_n, "kind": "victim"})

	var beam_c: Color = _gen_spec.get("beam_col", Color(0.18, 1.0, 0.38)) as Color
	var core_c: Color = _gen_spec.get("core_col", Color(0.92, 1.0, 0.94)) as Color
	var shock_c: Color = _gen_spec.get("shock_col", beam_c) as Color

	# 8 converging tributary plasma beams focusing into the emitter lens during Act 1!
	for ti in range(8):
		var tb := _spawn_superlaser_beam(beam_c, core_c, 2.8, 4.4)
		tb["kind"] = "tributary"
		tb["idx"] = ti
		_gen_superbeams.append(tb)

	# Colossal main axial superlaser core + outer plasma sheath for Act 2 obliteration!
	var main_core := _spawn_superlaser_beam(beam_c, core_c, 16.5, 6.2)
	main_core["kind"] = "main_core"
	_gen_superbeams.append(main_core)
	var main_sheath := _spawn_superlaser_beam(beam_c, beam_c, 34.0, 2.6)
	main_sheath["kind"] = "main_sheath"
	_gen_superbeams.append(main_sheath)

	# Emitter ignition orb flare & impact halo
	for fl_k in ["emit_flare", "hit_flare"]:
		var hmat := ShaderMaterial.new()
		hmat.shader = _sh_halo
		hmat.set_shader_parameter("halo_col", beam_c)
		hmat.set_shader_parameter("gain", 5.2)
		hmat.set_shader_parameter("alpha_mul", 0.95)
		var fmi := MeshInstance3D.new()
		fmi.mesh = _mesh_quad
		fmi.material_override = hmat
		fmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		fmi.visible = false
		_outro_root.add_child(fmi)
		_gen_superbeams.append({"node": fmi, "mat": hmat, "kind": fl_k})

	var vic_pos: Vector3 = _sw(Vector3(240.0, -10.0, -490.0) + _spec_v3("escort_pos_off"))
	var fb_specs: Array = [
		[Vector3(0.0, 12.0, 0.0), 195.0, 4.05, 2.6, 2.2, 6],
		[Vector3(-72.0, 38.0, 25.0), 155.0, 4.30, 2.5, 4.6, 6],
		[Vector3(82.0, -28.0, -22.0), 165.0, 4.55, 2.5, 6.8, 6],
		[Vector3(18.0, 68.0, -35.0), 180.0, 4.85, 2.7, 9.1, 6],
	]
	for fbs in fb_specs:
		_spawn_fireball_actor(vic_pos + _stage_basis * (fbs[0] as Vector3), float(fbs[1]), float(fbs[2]), float(fbs[3]), float(fbs[4]), int(fbs[5]), beam_c.lerp(Color(1.0, 0.50, 0.14), 0.55))

	_spawn_shockwave_ring(vic_pos, 640.0, 4.08, 2.45, shock_c, Vector3(24.0, -18.0, 16.0), 2)
	_spawn_debris_chunks(vic_pos, 10, 4.15, 6)
	_spawn_generic_smoke_plumes(
		[vic_pos + Vector3(-40.0, 10.0, 20.0), vic_pos + Vector3(55.0, -5.0, -15.0)],
		[380.0, 340.0], [48.0, 42.0], beam_c.lerp(Color(1.0, 0.44, 0.12), 0.65), 1403
	)
	var laser_c: Color = _gen_spec.get("enemy_laser", Color(0.24, 1.0, 0.34)) as Color
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 4, "gen_hero_idx")


func _build_arch_capital_kill() -> void:
	var is_ally: bool = (_winner == "alliance")
	var hero_ids: Array[String] = _pick_generic_trio(is_ally, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroCap", float(_gen_spec.get("squad_scale", 1.46)))

	var tgt_glb: String = str(_gen_spec.get("target_glb", "res://assets/fotg/isd.glb"))
	var tgt_ext: float = float(_gen_spec.get("target_ext", 680.0))
	if not tgt_glb.is_empty() and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(tgt_glb, tgt_ext, "empire" if is_ally else "alliance", "OutroDoomedCapital")

	# Exegol chain-reaction: spawn 2 flanking Xyston Star Destroyers with ventral axial cannons!
	if bool(_gen_spec.get("has_xyston_chain", false)):
		for xi in range(2):
			var side_s: float = -1.0 if xi == 0 else 1.0
			var xn := _spawn_capital_glb(tgt_glb, tgt_ext * 0.86, "empire", "OutroXystonChain_%d" % xi)
			_gen_secondary_caps.append({"node": xn, "kind": "xyston_chain", "side": side_s})

	# Intact winning escort cruiser in Act 3
	var esc_glb: String = str(_gen_spec.get("escort_glb", "res://assets/env/mc80_homeone_aaa.glb"))
	var esc_ext: float = float(_gen_spec.get("escort_ext", 520.0))
	if not esc_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		var esc_n := _spawn_capital_glb(esc_glb, esc_ext, _winner, "OutroWinnerCruiser")
		esc_n.visible = false
		_gen_secondary_caps.append({"node": esc_n, "kind": "act3_escort"})

	var cap_base: Vector3 = _sw(Vector3(20.0, 26.0, -560.0) + _spec_v3("target_pos_off"))
	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.46, 0.12)) as Color
	var shock_c: Color = _gen_spec.get("shock_col", Color(1.0, 0.66, 0.24)) as Color
	var laser_c: Color = _gen_spec.get("ally_laser" if is_ally else "enemy_laser", Color(1.0, 0.24, 0.16)) as Color

	# Molten glowing hull-split fracture plane for Supremacy / Naboo / Coruscant / Vong / Fondor!
	if bool(_gen_spec.get("has_hull_split", false)):
		_gen_rift_mat = ShaderMaterial.new()
		_gen_rift_mat.shader = _sh_rift
		_gen_rift_mat.set_shader_parameter("rift_col", _gen_spec.get("split_col", Color(1.0, 0.56, 0.14)) as Color)
		_gen_rift_mat.set_shader_parameter("open_u", 0.0)
		_gen_rift_mesh = MeshInstance3D.new()
		_gen_rift_mesh.name = "OutroHullSplitRift"
		_gen_rift_mesh.mesh = _mesh_quad
		_gen_rift_mesh.material_override = _gen_rift_mat
		_gen_rift_mesh.scale = Vector3(110.0, 260.0, 1.0)
		_gen_rift_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_gen_rift_mesh.visible = false
		_outro_root.add_child(_gen_rift_mesh)

	# Act 1 twin strike torpedoes straight into bridge / reactor
	_spawn_torpedo_actor(_sw(Vector3(-42.0, 48.0, -140.0)), cap_base + _stage_basis * Vector3(-18.0, 32.0, 40.0), laser_c.lerp(Color(1.0, 0.9, 0.5), 0.45), 0.75, 1.75, 1)
	_spawn_torpedo_actor(_sw(Vector3(38.0, 42.0, -125.0)), cap_base + _stage_basis * Vector3(24.0, 16.0, -10.0), laser_c.lerp(Color(1.0, 0.9, 0.5), 0.45), 1.05, 1.70, 1)

	# Sequential chain fireballs across the listing / plunging hull (Acts 1, 2, 3)
	var fb_specs: Array = [
		[Vector3(-30.0, 38.0, 45.0), 74.0, 1.95, 2.0, 1.8, 3],
		[Vector3(48.0, 18.0, -18.0), 86.0, 2.55, 2.2, 3.4, 3],
		[Vector3(-12.0, 24.0, 12.0), 155.0, 3.60, 2.9, 5.7, 6],
		[Vector3(105.0, -16.0, -42.0), 135.0, 4.15, 2.7, 7.9, 6],
		[Vector3(-115.0, 46.0, -68.0), 145.0, 4.65, 2.8, 10.3, 6],
		[Vector3(15.0, -52.0, 25.0), 175.0, 5.10, 3.0, 12.6, 6],
	]
	for fbs in fb_specs:
		var fb := _spawn_fireball_actor(cap_base + _stage_basis * (fbs[0] as Vector3), float(fbs[1]), float(fbs[2]), float(fbs[3]), float(fbs[4]), int(fbs[5]), fire_c)
		fb["cap_local_off"] = fbs[0] as Vector3

	# Extra Exegol chain explosions on flanking Xyston Star Destroyers!
	if bool(_gen_spec.get("has_xyston_chain", false)):
		_spawn_fireball_actor(_sw(Vector3(-420.0, 90.0, -820.0)), 185.0, 4.10, 2.8, 17.2, 6, fire_c)
		_spawn_fireball_actor(_sw(Vector3(440.0, 75.0, -840.0)), 195.0, 4.60, 2.9, 19.8, 6, fire_c)
		_spawn_shockwave_ring(_sw(Vector3(-420.0, 90.0, -820.0)), 460.0, 4.15, 2.3, shock_c, Vector3(22.0, 18.0, -14.0), 2)
		_spawn_shockwave_ring(_sw(Vector3(440.0, 75.0, -840.0)), 480.0, 4.65, 2.3, shock_c, Vector3(-16.0, -24.0, 18.0), 2)

	_spawn_shockwave_ring(cap_base, 580.0, 3.65, 2.65, shock_c, Vector3(16.0, -20.0, 14.0), 2)
	_spawn_debris_chunks(cap_base, 9, 3.75, 6)
	_spawn_generic_smoke_plumes(
		[cap_base + _stage_basis * Vector3(-65.0, 18.0, 30.0), cap_base + _stage_basis * Vector3(55.0, 12.0, -35.0)],
		[460.0, 420.0], [54.0, 48.0], fire_c, 1507
	)
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 5, "gen_hero_idx")


func _build_arch_evacuation_escape() -> void:
	var is_ally: bool = (_winner == "alliance")
	var hero_ids: Array[String] = _pick_generic_trio(is_ally, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroEvac", float(_gen_spec.get("squad_scale", 1.46)))

	var foe_ids: Array[String] = _pick_generic_trio(not is_ally, false)
	_gen_foe_squad = _spawn_generic_squadron(foe_ids, "OutroFoePursuer", 1.32)

	# Hero escaping transport / Millennium Falcon / Phoenix Pelta!
	var esc_glb: String = str(_gen_spec.get("escape_glb", "res://assets/fotg/gr75.glb"))
	var esc_ext: float = float(_gen_spec.get("escape_ext", 165.0))
	if not esc_glb.is_empty() and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(esc_glb, esc_ext, _winner, "OutroEscapeHeroVessel")

	# Pursuing enemy capital warship looming in the background
	var pur_glb: String = str(_gen_spec.get("pursuer_glb", "res://assets/fotg/isd.glb"))
	var pur_ext: float = float(_gen_spec.get("pursuer_ext", 660.0))
	if not pur_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		var pur_n := _spawn_capital_glb(pur_glb, pur_ext, "empire", "OutroPursuingCruiser")
		_gen_secondary_caps.append({"node": pur_n, "kind": "pursuer"})

	# Hyperspace streak tunnel cone + blinding jump flash halo!
	var jump_c: Color = _gen_spec.get("jump_col", Color(0.32, 0.90, 1.0)) as Color
	_gen_hs_mat = ShaderMaterial.new()
	_gen_hs_mat.shader = _sh_hyperspace
	_gen_hs_mat.set_shader_parameter("streak_col", jump_c)
	_gen_hs_mat.set_shader_parameter("power_u", 0.0)
	var hs_cm := CylinderMesh.new()
	hs_cm.top_radius = 26.0
	hs_cm.bottom_radius = 6.0
	hs_cm.height = 175.0
	hs_cm.radial_segments = 32
	hs_cm.cap_top = false
	hs_cm.cap_bottom = false
	_gen_hs_cone = MeshInstance3D.new()
	_gen_hs_cone.name = "OutroHyperspaceStreaks"
	_gen_hs_cone.mesh = hs_cm
	_gen_hs_cone.material_override = _gen_hs_mat
	_gen_hs_cone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_gen_hs_cone.visible = false
	_outro_root.add_child(_gen_hs_cone)

	_gen_hs_flash_mat = ShaderMaterial.new()
	_gen_hs_flash_mat.shader = _sh_halo
	_gen_hs_flash_mat.set_shader_parameter("halo_col", jump_c)
	_gen_hs_flash_mat.set_shader_parameter("gain", 6.0)
	_gen_hs_flash_mat.set_shader_parameter("alpha_mul", 0.0)
	_gen_hs_flash = MeshInstance3D.new()
	_gen_hs_flash.name = "OutroHyperspaceFlash"
	_gen_hs_flash.mesh = _mesh_quad
	_gen_hs_flash.material_override = _gen_hs_flash_mat
	_gen_hs_flash.scale = Vector3.ONE * 140.0
	_gen_hs_flash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_gen_hs_flash.visible = false
	_outro_root.add_child(_gen_hs_flash)

	# Hyperspace snap shockwave ring!
	_spawn_shockwave_ring(_sw(Vector3(35.0, 118.0, -540.0)), 360.0, 5.45, 1.35, jump_c, Vector3(88.0, 0.0, 0.0), 6)

	# Hoth v-150 Planet Defender blue Ion Cannon bolts shooting skyward into the Imperial ISD!
	if bool(_gen_spec.get("has_ion_cannon", false)):
		for ii in range(3):
			var ib := _spawn_superlaser_beam(Color(0.20, 0.78, 1.0), Color(0.92, 0.99, 1.0), 6.2, 5.2)
			ib["kind"] = "hoth_ion"
			ib["idx"] = ii
			_gen_superbeams.append(ib)
		_spawn_fireball_actor(_sw(Vector3(-340.0, 145.0, -760.0)), 110.0, 1.25, 2.2, 6.2, 3, Color(0.26, 0.84, 1.0))

	# Enemy pursuit turbolaser fire missing past the escaping ship in Acts 1 & 2
	var foe_l: Color = _gen_spec.get("enemy_laser", Color(0.24, 1.0, 0.34)) as Color
	var hero_l: Color = _gen_spec.get("ally_laser", Color(1.0, 0.24, 0.16)) as Color
	for bi in range(8):
		var p0: Vector3 = _sw(Vector3(-320.0 + float(bi % 3) * 42.0, 130.0 - float(bi % 2) * 30.0, -680.0))
		var p1: Vector3 = _sw(Vector3(110.0 + float(bi % 4) * 35.0, 60.0 + float(bi % 3) * 28.0, -60.0))
		_spawn_bolt_actor(p0, p1, foe_l, float(bi) * 0.22, 0.92, 0.68, 0.85, 76.0, 3)

	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), hero_l, 6, "gen_hero_idx")


func _build_arch_heroic_defense() -> void:
	var is_ally: bool = (_winner == "alliance")
	var hero_ids: Array[String] = _pick_generic_trio(is_ally, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroDef", float(_gen_spec.get("squad_scale", 1.48)))

	var tgt_glb: String = str(_gen_spec.get("target_glb", "res://assets/fotg/isd.glb"))
	var tgt_ext: float = float(_gen_spec.get("target_ext", 620.0))
	if not tgt_glb.is_empty() and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(tgt_glb, tgt_ext, "empire", "OutroInvaderTarget")

	var esc_glb: String = str(_gen_spec.get("escort_glb", "res://assets/fotg/cr90.glb"))
	var esc_ext: float = float(_gen_spec.get("escort_ext", 420.0))
	if not esc_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		var esc_n := _spawn_capital_glb(esc_glb, esc_ext, "alliance", "OutroDefenderFlagship")
		_gen_secondary_caps.append({"node": esc_n, "kind": "defender_escort"})

	var tgt_pos: Vector3 = _sw(Vector3(35.0, 32.0, -560.0) + _spec_v3("target_pos_off"))
	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.48, 0.12)) as Color
	var shock_c: Color = _gen_spec.get("shock_col", Color(0.36, 0.90, 1.0)) as Color
	var laser_c: Color = _gen_spec.get("ally_laser", Color(1.0, 0.24, 0.16)) as Color

	# Scarif iconic cyan Death Star Plans Transmission Beam piercing straight skyward!
	if bool(_gen_spec.get("has_transmission_beam", false)):
		var tb_core := _spawn_superlaser_beam(Color(0.24, 0.90, 1.0), Color(0.92, 0.99, 1.0), 7.5, 5.4)
		tb_core["kind"] = "scarif_data_core"
		_gen_superbeams.append(tb_core)
		var tb_sh := _spawn_superlaser_beam(Color(0.14, 0.68, 1.0), Color(0.56, 0.94, 1.0), 18.0, 2.2)
		tb_sh["kind"] = "scarif_data_sheath"
		_gen_superbeams.append(tb_sh)

	_spawn_torpedo_actor(_sw(Vector3(-36.0, 32.0, -140.0)), tgt_pos + _stage_basis * Vector3(-16.0, 22.0, 35.0), shock_c, 0.72, 1.75, 1)
	_spawn_torpedo_actor(_sw(Vector3(34.0, 24.0, -125.0)), tgt_pos + _stage_basis * Vector3(22.0, 8.0, 15.0), shock_c, 0.98, 1.70, 1)

	var fb_specs: Array = [
		[Vector3(-34.0, 24.0, 38.0), 78.0, 2.05, 2.1, 2.1, 3],
		[Vector3(44.0, 14.0, -12.0), 92.0, 2.75, 2.3, 4.4, 3],
		[Vector3(0.0, 28.0, 10.0), 158.0, 3.55, 2.8, 6.7, 6],
		[Vector3(-85.0, -12.0, -25.0), 125.0, 4.25, 2.6, 8.9, 6],
		[Vector3(88.0, 42.0, -45.0), 132.0, 4.75, 2.6, 11.2, 6],
	]
	for fbs in fb_specs:
		var fb := _spawn_fireball_actor(tgt_pos + _stage_basis * (fbs[0] as Vector3), float(fbs[1]), float(fbs[2]), float(fbs[3]), float(fbs[4]), int(fbs[5]), fire_c)
		fb["cap_local_off"] = fbs[0] as Vector3

	_spawn_shockwave_ring(tgt_pos, 560.0, 3.60, 2.55, shock_c, Vector3(14.0, 16.0, -12.0), 2)
	_spawn_debris_chunks(tgt_pos, 8, 3.70, 6)
	_spawn_generic_smoke_plumes(
		[tgt_pos + _stage_basis * Vector3(-48.0, 12.0, 18.0), tgt_pos + _stage_basis * Vector3(52.0, 8.0, -24.0)],
		[440.0, 390.0], [50.0, 44.0], fire_c, 1609
	)
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 5, "gen_hero_idx")


func _build_arch_orbital_glassing() -> void:
	var hero_ids: Array[String] = _pick_generic_trio(false, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroGlass", float(_gen_spec.get("squad_scale", 1.48)))

	var vic_glb: String = str(_gen_spec.get("victor_glb", "res://assets/fotg/isd.glb"))
	var vic_ext: float = float(_gen_spec.get("victor_ext", 680.0))
	if not vic_glb.is_empty() and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(vic_glb, vic_ext, "empire", "OutroOrbitalDreadnought")

	# 2 flanking menacing warships forming the classic Imperial wedge
	if not vic_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		for wi in range(2):
			var side_s: float = -1.0 if wi == 0 else 1.0
			var wn := _spawn_capital_glb(vic_glb, vic_ext * 0.78, "empire", "OutroOrbitalFlank_%d" % wi)
			_gen_secondary_caps.append({"node": wn, "kind": "wedge_flank", "side": side_s})

	var beam_c: Color = _gen_spec.get("beam_col", Color(0.24, 1.0, 0.36)) as Color
	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.42, 0.10)) as Color
	var is_mando_glass: bool = bool(_gen_spec.get("has_glassing_beams", false))
	var b_rad: float = 5.4 if is_mando_glass else 3.4

	# 6 synchronized heavy orbital turbolaser / glassing beams striking down into the world!
	for gi in range(6):
		var gb := _spawn_superlaser_beam(beam_c, Color(1.0, 0.96, 0.90), b_rad, 5.4 if is_mando_glass else 4.6)
		gb["kind"] = "glassing_beam"
		gb["idx"] = gi
		_gen_superbeams.append(gb)

	# Ground / impact chain fireballs & shockwaves across the bombed corridor
	var impact_y_off: float = -150.0 if _stage_is_surface else -140.0
	if _stage_is_surface:
		impact_y_off = (_stage_ground_y - _stage_center.y) + 28.0
	var smoke_pts: Array = []
	for ii in range(6):
		var ix: float = -220.0 + float(ii) * 88.0
		var iz: float = -540.0 + float((ii % 2) * 110 - 55)
		var imp_p: Vector3 = _sw(Vector3(ix, impact_y_off, iz))
		_spawn_fireball_actor(imp_p, 98.0 + float(ii % 3) * 28.0, 3.55 + float(ii) * 0.32, 2.7, 2.3 + float(ii) * 2.1, 6, fire_c)
		if ii % 2 == 0:
			_spawn_shockwave_ring(imp_p + Vector3(0.0, 12.0, 0.0), 310.0, 3.65 + float(ii) * 0.32, 2.2, fire_c.lerp(beam_c, 0.35), Vector3(6.0, float(ii * 28), 0.0), 2)
			smoke_pts.append(imp_p)

	_spawn_generic_smoke_plumes(smoke_pts, [460.0, 520.0, 440.0], [56.0, 62.0, 52.0], fire_c, 1711)
	var laser_c: Color = _gen_spec.get("enemy_laser", Color(0.24, 1.0, 0.34)) as Color
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 4, "gen_hero_idx")


func _build_arch_blockade_lockdown() -> void:
	var hero_ids: Array[String] = _pick_generic_trio(false, true)
	_gen_hero_squad = _spawn_generic_squadron(hero_ids, "OutroHeroBlockade", float(_gen_spec.get("squad_scale", 1.48)))

	# Doomed allied cruiser breaking under blockade fire
	var doom_glb: String = str(_gen_spec.get("doomed_glb", "res://assets/fotg/cr90.glb"))
	var doom_ext: float = float(_gen_spec.get("doomed_ext", 480.0))
	if not doom_glb.is_empty() and not bool(_gen_spec.get("hide_primary_cap", false)):
		_gen_primary_cap = _spawn_capital_glb(doom_glb, doom_ext, "alliance", "OutroBrokenAlliedShip")

	# 2 dominating enemy battlecruisers closing the blockade vise
	var vic_glb: String = str(_gen_spec.get("victor_glb", "res://assets/fotg/isd.glb"))
	var vic_ext: float = float(_gen_spec.get("victor_ext", 720.0))
	if not vic_glb.is_empty() and not bool(_gen_spec.get("hide_escort", false)):
		for bi in range(2):
			var side_s: float = -1.0 if bi == 0 else 1.0
			var vn := _spawn_capital_glb(vic_glb, vic_ext * (1.0 if bi == 0 else 0.84), "empire", "OutroBlockadeVictor_%d" % bi)
			_gen_secondary_caps.append({"node": vn, "kind": "blockade_victor", "side": side_s})

	var fire_c: Color = _gen_spec.get("fire_col", Color(1.0, 0.42, 0.10)) as Color
	var laser_c: Color = _gen_spec.get("enemy_laser", Color(0.24, 1.0, 0.34)) as Color
	var doom_p: Vector3 = _sw(Vector3(45.0, 12.0, -490.0) + _spec_v3("target_pos_off"))

	# Optional Hoth Asteroids ISD cyan tractor capture beam!
	if bool(_gen_spec.get("has_tractor_beam", false)):
		var tr_b := _spawn_superlaser_beam(Color(0.22, 0.92, 1.0), Color(0.90, 1.0, 1.0), 14.0, 3.6)
		tr_b["kind"] = "tractor_beam"
		_gen_superbeams.append(tr_b)

	# Heavy enemy broadside salvos hammering the allied cruiser in Acts 1 & 2
	for si in range(8):
		var side_f: float = -1.0 if (si % 2 == 0) else 1.0
		var p0: Vector3 = _sw(Vector3(side_f * 360.0, 85.0 + float(si % 3) * 28.0, -680.0 + float(si % 2) * 80.0))
		var p1: Vector3 = doom_p + _stage_basis * Vector3(-45.0 + float(si) * 14.0, -18.0 + float(si % 3) * 22.0, 18.0)
		_spawn_bolt_actor(p0, p1, laser_c, float(si) * 0.19, 0.84, 0.56, 1.05, 72.0, 3)

	var fb_specs: Array = [
		[Vector3(-24.0, 26.0, 24.0), 72.0, 1.45, 2.2, 2.6, 3],
		[Vector3(38.0, -10.0, -16.0), 84.0, 2.35, 2.3, 4.9, 3],
		[Vector3(0.0, 14.0, 8.0), 165.0, 3.85, 2.9, 7.3, 6],
		[Vector3(-75.0, 34.0, -28.0), 130.0, 4.45, 2.6, 9.8, 6],
		[Vector3(78.0, -24.0, -18.0), 138.0, 4.95, 2.7, 12.1, 6],
	]
	for fbs in fb_specs:
		var fb := _spawn_fireball_actor(doom_p + _stage_basis * (fbs[0] as Vector3), float(fbs[1]), float(fbs[2]), float(fbs[3]), float(fbs[4]), int(fbs[5]), fire_c)
		fb["cap_local_off"] = fbs[0] as Vector3

	_spawn_shockwave_ring(doom_p, 520.0, 3.90, 2.50, fire_c.lerp(Color(1.0, 0.86, 0.56), 0.45), Vector3(18.0, -16.0, 14.0), 2)
	_spawn_debris_chunks(doom_p, 9, 4.00, 6)
	_spawn_generic_smoke_plumes(
		[doom_p + _stage_basis * Vector3(-38.0, 10.0, 12.0), doom_p + _stage_basis * Vector3(44.0, -6.0, -22.0)],
		[390.0, 360.0], [46.0, 42.0], fire_c, 1819
	)
	_spawn_dynamic_squad_bolts(_gen_hero_squad.size(), laser_c, 4, "gen_hero_idx")


# =============================================================================
# SHARED GENERIC TIMELINE UPDATERS
# =============================================================================

func _position_formation(squad_arr: Array[Dictionary], lead_pos: Vector3, lead_fwd: Vector3, lead_up: Vector3, t: float, spread_mul: float, act_visible: bool) -> void:
	var fwd_n: Vector3 = lead_fwd.normalized() if lead_fwd.length_squared() > 0.0001 else Vector3.FORWARD
	var right_n: Vector3 = fwd_n.cross(lead_up)
	right_n = right_n.normalized() if right_n.length_squared() > 0.0001 else Vector3.RIGHT
	var up_n: Vector3 = right_n.cross(fwd_n).normalized()
	for sd in squad_arr:
		var sn: Node3D = sd["node"] as Node3D
		if sn == null or not is_instance_valid(sn):
			continue
		sn.visible = act_visible
		if not act_visible:
			continue
		var off_v: Vector3 = sd["off"] as Vector3
		var idx_f: float = float(sd["idx"])
		var bob_y: float = sin(t * 0.95 + idx_f * 1.5) * 1.15
		var bob_x: float = cos(t * 0.72 + idx_f * 1.9) * 0.85
		var sp: Vector3 = lead_pos + right_n * (off_v.x * spread_mul + bob_x) + up_n * (off_v.y * spread_mul + bob_y) - fwd_n * (off_v.z * spread_mul)
		_safe_look_at_from_position(sn, sp, sp + fwd_n * 120.0, up_n)
		sn.rotate_object_local(Vector3.BACK, float(sd["bank"]) + sin(t * 0.80 + idx_f) * 0.055)


func _update_generic_shockwaves(t: float, cur_act: int) -> void:
	var bit: int = 1 << (cur_act - 1)
	for sw in _gen_shockwaves:
		var mi: MeshInstance3D = sw["node"] as MeshInstance3D
		if (int(sw["act_mask"]) & bit) == 0:
			mi.visible = false
			continue
		var u: float = (t - float(sw["t0"])) / float(sw["dur"])
		if u < 0.0 or u > 1.0:
			mi.visible = false
			continue
		mi.visible = true
		var rad: float = float(sw["max_r"]) * (0.12 + 0.88 * pow(u, 0.52))
		mi.scale = Vector3(rad, 1.0, rad)
		var mat: ShaderMaterial = sw["mat"] as ShaderMaterial
		mat.set_shader_parameter("progress", u)
		mat.set_shader_parameter("sim_t", t)


func _update_generic_debris(t: float, cur_act: int) -> void:
	var bit: int = 1 << (cur_act - 1)
	for db in _gen_debris:
		var dn: Node3D = db["node"] as Node3D
		if (int(db["act_mask"]) & bit) == 0:
			dn.visible = false
			continue
		var dt_d: float = t - float(db["t0"])
		if dt_d < 0.0:
			dn.visible = false
			continue
		dn.visible = true
		dn.global_position = (db["origin"] as Vector3) + (db["vel"] as Vector3) * dt_d
		var sp: Vector3 = db["spin"] as Vector3
		dn.rotation = sp * dt_d


func _update_generic_torpedoes(t: float, cur_act: int) -> void:
	var bit: int = 1 << (cur_act - 1)
	for td in _gen_torpedoes:
		var tn: Node3D = td["node"] as Node3D
		var tl: Dictionary = td["tail"] as Dictionary
		var tmi: MeshInstance3D = tl["node"] as MeshInstance3D
		if (int(td["act_mask"]) & bit) == 0:
			tn.visible = false
			tmi.visible = false
			continue
		var u: float = (t - float(td["t0"])) / float(td["dur"])
		if u < 0.0 or u > 1.0:
			tn.visible = false
			tmi.visible = false
			continue
		var p0: Vector3 = td["p0"] as Vector3
		var p1: Vector3 = td["p1"] as Vector3
		var pos_now: Vector3 = p0.lerp(p1, u)
		var dir_n: Vector3 = (p1 - p0).normalized()
		tn.visible = true
		tn.global_position = pos_now
		tmi.visible = true
		(tl["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(tmi, pos_now - dir_n * 54.0, pos_now, float(tl["radius"]))


func _update_generic_props(t: float) -> void:
	for pr in _gen_props:
		var pn: Node3D = pr["node"] as Node3D
		if pn != null and is_instance_valid(pn):
			var sp: Vector3 = pr["spin"] as Vector3
			pn.rotation = sp * t


func _update_generic_hero_bolts(t: float, cur_act: int) -> void:
	var bit: int = 1 << (cur_act - 1)
	for bm in _bolts:
		if not bm.has("gen_hero_idx"):
			continue
		var mi: MeshInstance3D = bm["node"] as MeshInstance3D
		if (int(bm["act_mask"]) & bit) == 0 or _gen_hero_squad.is_empty():
			mi.visible = false
			continue
		var sidx: int = int(bm["gen_hero_idx"]) % _gen_hero_squad.size()
		var owner_n: Node3D = (_gen_hero_squad[sidx] as Dictionary)["node"] as Node3D
		if owner_n == null or not is_instance_valid(owner_n) or not owner_n.visible:
			mi.visible = false
			continue
		var ob: Basis = owner_n.global_transform.basis
		var cyc: float = fposmod(t + float(bm["phase"]), 0.68)
		var u_b: float = cyc / 0.68
		var side_x: float = float(bm["side_sign"]) * 4.4
		var m_start: Vector3 = owner_n.global_position + ob.x * side_x - ob.z * 8.0
		var b_dir: Vector3 = (-ob.z + ob.y * 0.03).normalized()
		var p_tail: Vector3 = m_start + b_dir * (16.0 + u_b * 265.0)
		var p_head: Vector3 = p_tail + b_dir * 38.0
		mi.visible = true
		(bm["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
		_orient_cyl(mi, p_tail, p_head, float(bm["radius"]))


func _update_generic_fireballs(t: float, cur_act: int, cap_pos: Vector3, cap_rot_basis: Basis = Basis.IDENTITY) -> void:
	var brightest_e: float = 0.0
	var brightest_p: Vector3 = cap_pos
	var bit: int = 1 << (cur_act - 1)
	for fb in _fireballs:
		var n: Node3D = fb["node"] as Node3D
		if (int(fb["act_mask"]) & bit) == 0:
			n.visible = false
			continue
		var u: float = (t - float(fb["t0"])) / float(fb["dur"])
		if u < 0.0 or u > 1.0:
			n.visible = false
			continue
		n.visible = true
		var base_p: Vector3 = fb["base_pos"] as Vector3
		if fb.has("cap_local_off"):
			base_p = cap_pos + cap_rot_basis * (_stage_basis * (fb["cap_local_off"] as Vector3))
		n.global_position = base_p + Vector3(0.0, u * float(fb["max_r"]) * 0.36, 0.0)
		var rad: float = float(fb["max_r"]) * (0.28 + 0.72 * pow(u, 0.44))
		n.scale = Vector3.ONE * rad
		(fb["fmat"] as ShaderMaterial).set_shader_parameter("prog", u)
		var h_alpha: float = sin(clampf(u, 0.0, 1.0) * PI) * (1.0 - u * 0.50)
		(fb["hmat"] as ShaderMaterial).set_shader_parameter("alpha_mul", h_alpha * 0.90)
		if h_alpha > brightest_e:
			brightest_e = h_alpha
			brightest_p = n.global_position
	if _cine_light != null and is_instance_valid(_cine_light):
		_cine_light.global_position = brightest_p
		_cine_light.light_energy = brightest_e * 15.0


# =============================================================================
# GENERIC TIMELINE DISPATCH + 7 ARCHETYPE 3-ACT DIRECTORS
# =============================================================================

func _apply_generic_theater_frame(t: float, emit_live_fx: bool, prev_t: float) -> void:
	if t < GEN_ACT1_END:
		_act = 1
	elif t < GEN_ACT2_END:
		_act = 2
	else:
		_act = 3

	_update_generic_props(t)

	match _gen_archetype:
		"scarif_rebel_surface":
			_frame_arch_scarif_rebel_surface(t, emit_live_fx, prev_t)
		"superweapon_kill":
			_frame_arch_superweapon_kill(t, emit_live_fx, prev_t)
		"superlaser_execution":
			_frame_arch_superlaser_execution(t, emit_live_fx, prev_t)
		"capital_kill":
			_frame_arch_capital_kill(t, emit_live_fx, prev_t)
		"evacuation_escape":
			_frame_arch_evacuation_escape(t, emit_live_fx, prev_t)
		"heroic_defense_break":
			_frame_arch_heroic_defense(t, emit_live_fx, prev_t)
		"orbital_glassing":
			_frame_arch_orbital_glassing(t, emit_live_fx, prev_t)
		"blockade_lockdown":
			_frame_arch_blockade_lockdown(t, emit_live_fx, prev_t)
		_:
			_frame_arch_capital_kill(t, emit_live_fx, prev_t)


func _frame_arch_scarif_rebel_surface(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var cit_b: Vector3 = _scarif_citadel_base
	var cit_t: Vector3 = _scarif_citadel_top
	var beam_c: Color = Color(0.24, 0.92, 1.0)

	# Keep Scarif orbital shield & orbital root strictly hidden on surface!
	if _battle != null and is_instance_valid(_battle):
		var sh_d: Node3D = _battle.get("_planetary_shield_dome") as Node3D
		if sh_d != null and is_instance_valid(sh_d):
			sh_d.visible = false
		var sc_g: Node3D = _battle.get("_scarif_gate") as Node3D
		if sc_g != null and is_instance_valid(sc_g):
			sc_g.visible = false

	# Drive the blazing cyan Rogue One Death Star Plans transmission spire in Acts 2 & 3!
	var beam_on: bool = (t >= 3.45)
	var tr_u: float = clampf((t - 3.45) / 0.65, 0.0, 1.0)
	var pulse_w: float = 0.88 + 0.16 * sin(t * 16.0)
	for sb in _gen_superbeams:
		var kind: String = str(sb["kind"])
		var mi: MeshInstance3D = sb["node"] as MeshInstance3D
		if kind == "scarif_citadel_core" or kind == "scarif_citadel_sheath":
			mi.visible = beam_on
			if beam_on:
				var p_bot: Vector3 = cit_t + Vector3(0.0, -4.0, 0.0)
				var p_top: Vector3 = cit_t + Vector3(0.0, 1850.0, 0.0)
				var mat: ShaderMaterial = sb["mat"] as ShaderMaterial
				mat.set_shader_parameter("sim_t", t)
				mat.set_shader_parameter("fill_u", tr_u)
				mat.set_shader_parameter("intensity", (6.2 if kind == "scarif_citadel_core" else 2.5) * pulse_w)
				_orient_cyl(mi, p_bot, p_top, float(sb["radius"]) * (0.90 + 0.14 * sin(t * 22.0)))
		elif kind == "scarif_dish_flare":
			mi.visible = beam_on
			if beam_on:
				mi.global_position = cit_t + Vector3(0.0, 6.0, 0.0)
				mi.scale = Vector3.ONE * lerpf(55.0, 138.0, tr_u) * pulse_w
				(sb["mat"] as ShaderMaterial).set_shader_parameter("alpha_mul", tr_u * 0.95)

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = true

	# Crippled TIE Interceptor spiraling past the Citadel into the turquoise lagoon reef in Act 2
	if _scarif_crash_tie != null and is_instance_valid(_scarif_crash_tie):
		var show_tie: bool = (_act == 2 and t >= 3.55 and t <= 4.92)
		_scarif_crash_tie.visible = show_tie
		if show_tie:
			var ut: float = clampf((t - 3.55) / 1.35, 0.0, 1.0)
			var tp0 := Vector3(cit_b.x - 140.0, 210.0, cit_b.z + 185.0)
			var tp1 := Vector3(cit_b.x + 255.0, -158.0, cit_b.z + 75.0)
			var tc1 := tp0.lerp(tp1, 0.38) + Vector3(55.0, 48.0, 35.0)
			var tc2 := tp0.lerp(tp1, 0.72) + Vector3(72.0, -45.0, -18.0)
			var tp_now: Vector3 = _bezier3(tp0, tc1, tc2, tp1, ut)
			var tp_fwd: Vector3 = _bezier3_tangent(tp0, tc1, tc2, tp1, ut)
			_safe_look_at_from_position(_scarif_crash_tie, tp_now, tp_now + tp_fwd * 40.0, Vector3.UP)
			_scarif_crash_tie.rotate_object_local(Vector3.BACK, ut * 11.5)

	if _trigger_milestone_once("scarif_tx_ignite", emit_live_fx, prev_t, t, 3.50):
		_play_sfx_safe("exp_fighter", -2.0)
		_trigger_flare_safe(beam_c, 0.92, Vector2(0.50, 0.36), 1.15)
	if _trigger_milestone_once("scarif_reef_crash", emit_live_fx, prev_t, t, 4.86):
		_play_sfx_safe("exp_capital", -2.0)
		_trigger_flare_safe(Color(1.0, 0.54, 0.16), 0.72, Vector2(0.68, 0.62), 0.85)

	if _act == 1:
		# Act 1 (0.0..3.4s): Low tropical beach strike past burning AT-ACTs toward the towering Citadel
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.38)
		var p0 := Vector3(cit_b.x - 245.0, -95.0, cit_b.z + 520.0)
		var p1 := Vector3(cit_b.x + 185.0, -28.0, cit_b.z + 95.0)
		var c1 := p0.lerp(p1, 0.35) + Vector3(-42.0, -22.0, 0.0)
		var c2 := p0.lerp(p1, 0.72) + Vector3(36.0, 28.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u1)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 0.94, true)
		var cam_p: Vector3 = lead_p - lead_f * 66.0 + Vector3(-28.0, 22.0, 18.0)
		var look_p: Vector3 = lead_p.lerp(Vector3(cit_b.x, 45.0, cit_b.z), 0.44)
		_set_generic_camera(cam_p, look_p, lerpf(56.0, 50.0, u1), lerpf(-3.2, -1.0, u1), 0.28, t)
	elif _act == 2:
		# Act 2 (3.4..6.6s): Heroic upward crane framing the full 480m Citadel Tower & blazing cyan transmission beam!
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.55)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p := Vector3(cit_b.x + lerpf(-285.0, -215.0, u2), lerpf(-72.0, 88.0, u2), cit_b.z + lerpf(510.0, 575.0, u2))
		var look_p := Vector3(cit_b.x + 12.0, lerpf(75.0, 235.0, u2), cit_b.z)
		var sh: float = 0.24 + exp(-pow((t - 3.58) / 0.45, 2.0)) * 1.45 + exp(-pow((t - 4.88) / 0.38, 2.0)) * 1.10
		_set_generic_camera(cam_p, look_p, lerpf(56.0, 52.0, u2), lerpf(1.6, -0.8, u2), sh, t)
	else:
		# Act 3 (6.6..9.5s): Sunlit turquoise lagoon flyby with Blue Squadron sweeping past the Citadel & cyan beam!
		var u3: float = _cine_ease((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.45)
		var p0 := Vector3(cit_b.x - 210.0, -45.0, cit_b.z + 490.0)
		var p1 := Vector3(cit_b.x + 245.0, 68.0, cit_b.z + 250.0)
		var c1 := p0.lerp(p1, 0.35) + Vector3(-24.0, 18.0, 15.0)
		var c2 := p0.lerp(p1, 0.72) + Vector3(28.0, 32.0, -12.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.08, true)
		var cam_p := Vector3(cit_b.x + lerpf(185.0, 265.0, u3), lerpf(-58.0, -24.0, u3), cit_b.z + lerpf(620.0, 690.0, u3))
		var look_p: Vector3 = Vector3(cit_b.x, 95.0, cit_b.z).lerp(lead_p, 0.42)
		_set_generic_camera(cam_p, look_p, lerpf(54.0, 58.0, u3), lerpf(-1.2, 0.6, u3), 0.14, t)

	_update_generic_shockwaves(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_static_bolts(t, _act)
	_update_generic_fireballs(t, _act, cit_b)


func _frame_arch_superweapon_kill(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var sw_pos: Vector3 = _sw(Vector3(0.0, 48.0, -780.0) + _spec_v3("target_pos_off"))
	var shock_c: Color = _gen_spec.get("shock_col", Color(1.0, 0.72, 0.28)) as Color
	var yaw_bias: float = float(_gen_spec.get("cap_yaw_bias", 0.0))

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		# Superweapon visibly shatters and disappears inside the Act 2 Praxis blast wave!
		_gen_primary_cap.visible = (t < 4.45)
		_gen_primary_cap.global_position = sw_pos
		var wobble: float = maxf(0.0, (t - 2.6) * 2.4)
		_gen_primary_cap.rotation_degrees = Vector3(sin(t * 9.0) * wobble, float(_gen_spec.get("stage_yaw_deg", 0.0)) + yaw_bias + t * 2.2, cos(t * 7.0) * wobble)

	for sc_d in _gen_secondary_caps:
		var sn: Node3D = sc_d["node"] as Node3D
		var kind: String = str(sc_d["kind"])
		if kind == "executor_dive":
			sn.visible = (_act == 1 or _act == 2)
			var u_ex: float = clampf(t / GEN_ACT2_END, 0.0, 1.0)
			sn.global_position = _sw(Vector3(lerpf(-420.0, -160.0, u_ex), lerpf(160.0, -65.0, u_ex * u_ex), lerpf(-440.0, -760.0, u_ex)))
			sn.rotation_degrees = Vector3(lerpf(-10.0, -48.0, u_ex), float(_gen_spec.get("stage_yaw_deg", 0.0)) - 34.0, lerpf(8.0, 32.0, u_ex))
		elif kind == "act3_escort":
			sn.visible = (_act == 3)
			var u3: float = clampf((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.0, 1.0)
			sn.global_position = _sw(Vector3(lerpf(-320.0, -240.0, u3), lerpf(42.0, 68.0, u3), lerpf(-580.0, -480.0, u3)) + _spec_v3("escort_pos_off"))
			sn.rotation_degrees = Vector3(4.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 146.0, -4.0)

	# Milestones
	if _trigger_milestone_once("sw_blast", emit_live_fx, prev_t, t, 3.55):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(shock_c, 0.96, Vector2(0.50, 0.44), 1.15)
	if _trigger_milestone_once("sw_act3", emit_live_fx, prev_t, t, 6.75):
		_trigger_flare_safe(Color(0.42, 0.88, 1.0), 0.56, Vector2(0.46, 0.38), 0.95)

	# Hero squadron flight curves across all 3 Acts
	var lead_p := _sw(Vector3.ZERO)
	var lead_f := _sd(Vector3.FORWARD)
	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.38)
		var p0: Vector3 = _sw(Vector3(-45.0, 34.0, 180.0))
		var p1: Vector3 = _sw(Vector3(18.0, 26.0, -440.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-28.0, -14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(22.0, 18.0, 0.0)
		lead_p = _bezier3(p0, c1, c2, p1, u1)
		lead_f = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 0.92, true)
		var cam_p: Vector3 = _clamp_cam_y(lead_p - lead_f * 68.0 + _stage_basis * Vector3(-22.0, 18.0, 0.0))
		var look_p: Vector3 = lead_p.lerp(sw_pos, 0.48)
		_set_generic_camera(cam_p, look_p, lerpf(56.0, 48.0, u1), lerpf(-3.5, 2.2, u1), 0.26 + exp(-pow((t - 2.65) / 0.42, 2.0)) * 1.4, t)
	elif _act == 2:
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.45)
		var p0: Vector3 = _sw(Vector3(-35.0, 22.0, -490.0))
		var p1: Vector3 = _sw(Vector3(85.0, 86.0, 95.0))
		var c1: Vector3 = p0.lerp(p1, 0.36) + _stage_basis * Vector3(32.0, 22.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(58.0, 38.0, 0.0)
		lead_p = _bezier3(p0, c1, c2, p1, u2)
		lead_f = _bezier3_tangent(p0, c1, c2, p1, u2)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.08, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(125.0, 195.0, u2), lerpf(72.0, 120.0, u2), lerpf(40.0, 225.0, u2))))
		var look_p: Vector3 = sw_pos.lerp(lead_p, 0.34)
		var shock_sh: float = 0.35 + exp(-pow((t - 3.72) / 0.65, 2.0)) * 2.45
		_set_generic_camera(cam_p, look_p, lerpf(58.0, 64.0, u2), lerpf(2.8, -1.6, u2), shock_sh, t)
	else:
		var u3: float = _cine_ease((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.45)
		var p0: Vector3 = _sw(Vector3(-125.0, 52.0, 35.0))
		var p1: Vector3 = _sw(Vector3(120.0, 108.0, -210.0))
		var c1: Vector3 = p0.lerp(p1, 0.34) + _stage_basis * Vector3(-18.0, 16.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.70) + _stage_basis * Vector3(22.0, 24.0, 0.0)
		lead_p = _bezier3(p0, c1, c2, p1, u3)
		lead_f = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.05, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(-25.0, -75.0, u3), lerpf(38.0, 72.0, u3), lerpf(155.0, 225.0, u3))))
		var look_p: Vector3 = lead_p.lerp(_sw(Vector3(24.0, 78.0, -440.0)), 0.48)
		_set_generic_camera(cam_p, look_p, lerpf(54.0, 58.0, u3), lerpf(-1.4, 0.6, u3), 0.14, t)

	_update_generic_torpedoes(t, _act)
	_update_generic_shockwaves(t, _act)
	_update_generic_debris(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_static_bolts(t, _act)
	_update_generic_fireballs(t, _act, sw_pos)


func _frame_arch_superlaser_execution(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var is_far_h: bool = bool(_gen_spec.get("emitter_far_horizon", false))
	var is_high_o: bool = bool(_gen_spec.get("emitter_high_orbit", false))
	var use_sky_e: bool = bool(_gen_spec.get("use_skybox_emitter", false))
	var t_off: Vector3 = _spec_v3("target_pos_off")
	var e_off: Vector3 = _spec_v3("escort_pos_off")
	var emit_pos: Vector3 = _sw((Vector3(-740.0, 420.0, -1480.0) if is_far_h else (Vector3(-420.0, 290.0, -920.0) if (is_high_o or use_sky_e) else Vector3(-340.0, 150.0, -760.0))) + t_off)
	var focus_pos: Vector3 = emit_pos + _stage_basis * (Vector3(245.0, -95.0, 290.0) if is_far_h else (Vector3(165.0, -52.0, 130.0) if (is_high_o or use_sky_e) else Vector3(170.0, -28.0, 125.0)))
	var vic_pos: Vector3 = _sw(Vector3(240.0, -10.0, -490.0) + e_off)
	var beam_c: Color = _gen_spec.get("beam_col", Color(0.18, 1.0, 0.38)) as Color

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = true
		_gen_primary_cap.global_position = emit_pos
		var emit_yaw: float = float(_gen_spec.get("stage_yaw_deg", 0.0)) + float(_gen_spec.get("cap_yaw_bias", 0.0)) + (24.0 if is_far_h else 156.0)
		_gen_primary_cap.rotation_degrees = Vector3(8.0, emit_yaw, -4.0)

	for sc_d in _gen_secondary_caps:
		var vn: Node3D = sc_d["node"] as Node3D
		if str(sc_d["kind"]) == "victim":
			vn.visible = (t < 4.95)
			var hit_u: float = clampf((t - 4.00) / 0.95, 0.0, 1.0)
			vn.global_position = vic_pos + Vector3(0.0, -hit_u * 26.0, 0.0)
			vn.rotation_degrees = Vector3(-hit_u * 22.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) - 142.0, hit_u * 28.0)

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = (t >= 4.25)

	# Drive tributary convergence beams (Act 1 & Act 2) + colossal axial superlaser beam (Act 2)!
	var u_fire: float = clampf((t - 3.55) / 0.50, 0.0, 1.0)
	var fire_alive: bool = (_act == 2 and t >= 3.55 and t <= 6.25)
	var fire_fade: float = clampf(1.0 - maxf(0.0, t - 5.55) / 0.70, 0.0, 1.0)
	for sb in _gen_superbeams:
		var kind: String = str(sb["kind"])
		var mi: MeshInstance3D = sb["node"] as MeshInstance3D
		var mat: ShaderMaterial = sb["mat"] as ShaderMaterial
		if kind == "tributary":
			var show_t: bool = ((_act == 1 and t >= 0.45) or fire_alive)
			mi.visible = show_t
			if show_t:
				var idx: int = int(sb["idx"])
				var ang: float = (float(idx) / 8.0) * TAU + t * 0.35
				var rim_p: Vector3 = emit_pos + _stage_basis * Vector3(cos(ang) * 92.0 + 48.0, sin(ang) * 92.0 - 14.0, 72.0)
				var ch_u: float = clampf((t - 0.45) / 1.4, 0.0, 1.0) if _act == 1 else fire_fade
				mat.set_shader_parameter("sim_t", t)
				mat.set_shader_parameter("fill_u", ch_u if _act == 1 else 1.0)
				mat.set_shader_parameter("intensity", 4.6 * (0.55 + 0.45 * ch_u) * (fire_fade if _act == 2 else 1.0))
				_orient_cyl(mi, rim_p, focus_pos, float(sb["radius"]))
		elif kind == "main_core" or kind == "main_sheath":
			mi.visible = fire_alive
			if fire_alive:
				mat.set_shader_parameter("sim_t", t)
				mat.set_shader_parameter("fill_u", u_fire)
				mat.set_shader_parameter("intensity", (6.5 if kind == "main_core" else 2.8) * fire_fade)
				_orient_cyl(mi, focus_pos, vic_pos, float(sb["radius"]) * (0.85 + 0.35 * sin(t * 22.0) * 0.25))
		elif kind == "emit_flare":
			var show_ef: bool = ((_act == 1 and t >= 1.2) or fire_alive)
			mi.visible = show_ef
			if show_ef:
				mi.global_position = focus_pos
				var ef_u: float = clampf((t - 1.2) / 1.8, 0.0, 1.0) if _act == 1 else fire_fade
				mi.scale = Vector3.ONE * lerpf(24.0, 125.0, ef_u)
				mat.set_shader_parameter("alpha_mul", ef_u * 0.96)
		elif kind == "hit_flare":
			var show_hf: bool = (fire_alive and t >= 4.00)
			mi.visible = show_hf
			if show_hf:
				mi.global_position = vic_pos
				mi.scale = Vector3.ONE * lerpf(160.0, 95.0, clampf((t - 4.0) / 1.8, 0.0, 1.0))
				mat.set_shader_parameter("alpha_mul", fire_fade * 0.96)

	if _trigger_milestone_once("sl_fire", emit_live_fx, prev_t, t, 3.60):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(beam_c, 0.95, Vector2(0.42, 0.42), 1.10)
	if _trigger_milestone_once("sl_impact", emit_live_fx, prev_t, t, 4.08):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(beam_c, 0.92, Vector2(0.64, 0.48), 1.00)

	# Escorts / Act 3 triumphant ace flyby
	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.35)
		var p0: Vector3 = _sw(Vector3(-90.0, 68.0, -340.0))
		var p1: Vector3 = _sw(Vector3(145.0, 110.0, -560.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-22.0, -12.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.70) + _stage_basis * Vector3(18.0, 16.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u1)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.05, true)
		var cam_u1: float = _cine_ease(t / GEN_ACT1_END, 0.55)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(65.0, 20.0, cam_u1), lerpf(42.0, 74.0, cam_u1), lerpf(-220.0, -310.0, cam_u1))))
		_set_generic_camera(cam_p, focus_pos.lerp(emit_pos, 0.42), lerpf(54.0, 44.0, cam_u1), lerpf(-1.5, 2.0, cam_u1), 0.24 + cam_u1 * 0.45, t)
	elif _act == 2:
		var u2: float = clampf((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.0, 1.0)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(95.0, 185.0, u2), lerpf(85.0, 118.0, u2), lerpf(75.0, 165.0, u2))))
		var look_p: Vector3 = focus_pos.lerp(vic_pos, lerpf(0.45, 0.78, u2))
		var sh: float = 0.30 + exp(-pow((t - 4.12) / 0.58, 2.0)) * 2.35
		_set_generic_camera(cam_p, look_p, lerpf(58.0, 52.0, u2), lerpf(1.8, -1.2, u2), sh, t)
	else:
		var u3: float = clampf((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.0, 1.0)
		var p0: Vector3 = _sw(Vector3(-160.0, 48.0, -65.0))
		var p1: Vector3 = _sw(Vector3(175.0, 112.0, -365.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-18.0, 14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(24.0, 26.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.15, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(35.0, -35.0, u3), lerpf(42.0, 76.0, u3), lerpf(165.0, 235.0, u3))))
		var look_p: Vector3 = emit_pos.lerp(vic_pos, 0.45) + Vector3(0.0, 24.0, 0.0)
		_set_generic_camera(cam_p, look_p, lerpf(56.0, 60.0, u3), lerpf(1.4, -0.6, u3), 0.14, t)

	_update_generic_shockwaves(t, _act)
	_update_generic_debris(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_generic_fireballs(t, _act, vic_pos)


func _frame_arch_capital_kill(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var cap_base: Vector3 = _sw(Vector3(20.0, 26.0, -560.0) + _spec_v3("target_pos_off"))
	var plunge_u: float = clampf((t - 2.40) / (OUTRO_DURATION - 2.40), 0.0, 1.0)
	var plunge_drop: float = (180.0 if bool(_gen_spec.get("plunge_to_ground", false)) else 95.0) * plunge_u * plunge_u
	var cap_pos: Vector3 = cap_base + Vector3(0.0, -plunge_drop, -plunge_u * 65.0)
	if _stage_is_surface:
		var floor_y: float = _sample_safe_ground_y(cap_pos.x, cap_pos.z) + float(_gen_spec.get("plunge_floor_clear", 34.0))
		cap_pos.y = maxf(cap_pos.y, floor_y)
	var cap_pitch: float = -34.0 * plunge_u
	var cap_roll: float = 24.0 * plunge_u
	var cap_rot_b := Basis.from_euler(Vector3(deg_to_rad(cap_pitch), 0.0, deg_to_rad(cap_roll)))

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = true
		_gen_primary_cap.global_position = cap_pos
		_gen_primary_cap.rotation_degrees = Vector3(cap_pitch, float(_gen_spec.get("stage_yaw_deg", 0.0)) + float(_gen_spec.get("cap_yaw_bias", 0.0)) + 152.0, cap_roll)

	if _gen_rift_mesh != null and is_instance_valid(_gen_rift_mesh):
		var show_r: bool = (_act == 2 or _act == 3)
		_gen_rift_mesh.visible = show_r
		if show_r:
			var r_u: float = clampf((t - 3.55) / 1.45, 0.0, 1.0)
			_gen_rift_mesh.global_position = cap_pos + _stage_basis * Vector3(0.0, 20.0, 55.0)
			_gen_rift_mesh.rotation_degrees = Vector3(cap_pitch * 0.5, float(_gen_spec.get("stage_yaw_deg", 0.0)) - 14.0, 18.0 + cap_roll * 0.4)
			_gen_rift_mat.set_shader_parameter("sim_t", t)
			_gen_rift_mat.set_shader_parameter("open_u", r_u)

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = (t >= 3.45)

	for sc_d in _gen_secondary_caps:
		var sn: Node3D = sc_d["node"] as Node3D
		var kind: String = str(sc_d["kind"])
		if kind == "xyston_chain":
			sn.visible = true
			var side_s: float = float(sc_d["side"])
			var xu: float = clampf((t - (4.1 if side_s < 0.0 else 4.6)) / 4.2, 0.0, 1.0)
			sn.global_position = _sw(Vector3(side_s * 430.0, 82.0 - xu * xu * 140.0, -830.0))
			sn.rotation_degrees = Vector3(-28.0 * xu, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 180.0 + side_s * -18.0, side_s * 22.0 * xu)
		elif kind == "act3_escort":
			sn.visible = (_act == 3)
			var u3: float = clampf((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.0, 1.0)
			sn.global_position = _sw(Vector3(lerpf(-380.0, -280.0, u3), lerpf(78.0, 108.0, u3), lerpf(-440.0, -340.0, u3)) + _spec_v3("escort_pos_off"))
			sn.rotation_degrees = Vector3(3.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 148.0, -4.0)

	if _trigger_milestone_once("cap_boom", emit_live_fx, prev_t, t, 3.62):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(_gen_spec.get("fire_col", Color(1.0, 0.48, 0.14)) as Color, 0.90, Vector2(0.52, 0.46), 1.05)

	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.38)
		var p0: Vector3 = _sw(Vector3(-125.0, 72.0, 85.0))
		var p1: Vector3 = _sw(Vector3(145.0, 96.0, -520.0))
		var c1: Vector3 = p0.lerp(p1, 0.36) + _stage_basis * Vector3(-34.0, -22.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(24.0, 14.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u1)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 0.94, true)
		var cam_p: Vector3 = _clamp_cam_y(lead_p - lead_f * 64.0 + _stage_basis * Vector3(-28.0, 20.0, 0.0))
		_set_generic_camera(cam_p, lead_p.lerp(cap_pos, 0.46), lerpf(56.0, 50.0, u1), lerpf(-3.8, -1.6, u1), 0.28, t)
	elif _act == 2:
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.55)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(210.0, 285.0, u2), lerpf(-18.0, 42.0, u2), lerpf(-65.0, 85.0, u2))))
		var sh: float = 0.30 + exp(-pow((t - 3.72) / 0.62, 2.0)) * 2.15
		_set_generic_camera(cam_p, cap_pos + Vector3(0.0, 16.0, 0.0), lerpf(56.0, 50.0, u2), lerpf(2.2, -1.0, u2), sh, t)
	else:
		var u3: float = _cine_ease((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.45)
		var p0: Vector3 = _sw(Vector3(-125.0, 56.0, 30.0))
		var p1: Vector3 = _sw(Vector3(125.0, 118.0, -210.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-18.0, 16.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(22.0, 24.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.05, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(-20.0, -75.0, u3), lerpf(38.0, 74.0, u3), lerpf(150.0, 225.0, u3))))
		_set_generic_camera(cam_p, cap_pos.lerp(lead_p, 0.56) + Vector3(0.0, 18.0, 0.0), lerpf(55.0, 59.0, u3), lerpf(-1.4, 0.6, u3), 0.14, t)

	_update_generic_torpedoes(t, _act)
	_update_generic_shockwaves(t, _act)
	_update_generic_debris(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_generic_fireballs(t, _act, cap_pos, cap_rot_b)


func _frame_arch_evacuation_escape(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var jump_c: Color = _gen_spec.get("jump_col", Color(0.32, 0.90, 1.0)) as Color
	# Escape hero ship climbs & accelerates toward hyperspace snap at t = 5.45s!
	var esc_p0: Vector3 = _sw(Vector3(-45.0, -24.0, 45.0))
	var esc_p1: Vector3 = _sw(Vector3(35.0, 118.0, -540.0))
	var u_esc: float = clampf(t / 5.45, 0.0, 1.0)
	var jump_u: float = clampf((t - 5.45) / 0.45, 0.0, 1.0)
	var esc_dir: Vector3 = (esc_p1 - esc_p0).normalized()
	var esc_pos: Vector3 = esc_p0.lerp(esc_p1, pow(u_esc, 1.15)) + esc_dir * (jump_u * jump_u * 2600.0)

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = (t < 5.90)
		_safe_look_at_from_position(_gen_primary_cap, esc_pos, esc_pos + esc_dir * 120.0, Vector3.UP)
		if jump_u > 0.01:
			_gen_primary_cap.scale = Vector3(1.0, 1.0, 1.0 + jump_u * 5.5)
		else:
			_gen_primary_cap.scale = Vector3.ONE

	# Pursuer capital warship looming behind left
	for sc_d in _gen_secondary_caps:
		var pn: Node3D = sc_d["node"] as Node3D
		if str(sc_d["kind"]) == "pursuer":
			pn.visible = true
			pn.global_position = _sw(Vector3(-360.0 + t * 14.0, 148.0, -760.0 + t * 22.0))
			pn.rotation_degrees = Vector3(4.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 26.0, -6.0)

	# Hyperspace streak tunnel cone + blinding jump flash!
	if _gen_hs_cone != null and is_instance_valid(_gen_hs_cone):
		var show_hs: bool = (_act == 2 and t >= 4.95 and t <= 6.15)
		_gen_hs_cone.visible = show_hs
		if show_hs:
			var hs_p: float = clampf((t - 4.95) / 0.50, 0.0, 1.0) * (1.0 - clampf((t - 5.65) / 0.50, 0.0, 1.0))
			_gen_hs_mat.set_shader_parameter("sim_t", t)
			_gen_hs_mat.set_shader_parameter("power_u", hs_p)
			_orient_cyl(_gen_hs_cone, esc_pos - esc_dir * 35.0, esc_pos + esc_dir * 140.0, 1.0)
	if _gen_hs_flash != null and is_instance_valid(_gen_hs_flash):
		var fl_env: float = exp(-pow((t - 5.52) / 0.28, 2.0))
		_gen_hs_flash.visible = (fl_env > 0.03)
		if _gen_hs_flash.visible:
			_gen_hs_flash.global_position = esc_p1
			_gen_hs_flash.scale = Vector3.ONE * lerpf(60.0, 260.0, fl_env)
			_gen_hs_flash_mat.set_shader_parameter("alpha_mul", fl_env * 0.98)

	# Hoth Ion Cannon blue orbital shots
	for sb in _gen_superbeams:
		if str(sb["kind"]) == "hoth_ion":
			var mi: MeshInstance3D = sb["node"] as MeshInstance3D
			var idx: int = int(sb["idx"])
			var cyc: float = fposmod(t + float(idx) * 0.85, 2.4)
			var show_i: bool = ((_act == 1 or _act == 2) and cyc < 1.1)
			mi.visible = show_i
			if show_i:
				var p_g: Vector3 = _sw(Vector3(-180.0 + float(idx) * 165.0, -165.0, -480.0))
				var p_s: Vector3 = _sw(Vector3(-340.0 + float(idx) * 95.0, 240.0, -780.0))
				var u_i: float = cyc / 1.1
				(sb["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("fill_u", minf(1.0, u_i * 1.4))
				_orient_cyl(mi, p_g.lerp(p_s, maxf(0.0, u_i - 0.45)), p_g.lerp(p_s, u_i), float(sb["radius"]))

	if _trigger_milestone_once("evac_jump", emit_live_fx, prev_t, t, 5.48):
		_play_sfx_safe("exp_fighter", -2.0)
		_trigger_flare_safe(jump_c, 0.94, Vector2(0.54, 0.42), 1.05)

	# Escort squadron + pursuing TIEs
	if _act == 1:
		var u1: float = clampf(t / GEN_ACT1_END, 0.0, 1.0)
		var lead_p: Vector3 = esc_pos + _stage_basis * Vector3(58.0, 18.0, 38.0)
		_position_formation(_gen_hero_squad, lead_p, esc_dir, Vector3.UP, t, 0.95, true)
		var foe_p: Vector3 = esc_pos - esc_dir * 165.0 + _stage_basis * Vector3(-42.0, 36.0, 0.0)
		_position_formation(_gen_foe_squad, foe_p, esc_dir, Vector3.UP, t, 1.05, true)
		var cam_p: Vector3 = _clamp_cam_y(esc_pos + _stage_basis * Vector3(115.0, 26.0, 130.0))
		_set_generic_camera(cam_p, esc_pos + esc_dir * 25.0, lerpf(55.0, 50.0, u1), lerpf(-2.4, 1.5, u1), 0.24, t)
	elif _act == 2:
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.35)
		var p0: Vector3 = _sw(Vector3(-85.0, 42.0, -180.0))
		var p1: Vector3 = _sw(Vector3(120.0, 96.0, -490.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-24.0, 14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(22.0, 20.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u2)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u2)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.05, true)
		_position_formation(_gen_foe_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.55)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(120.0, 75.0, cam_u2), lerpf(48.0, 82.0, cam_u2), lerpf(-40.0, -120.0, cam_u2))))
		var look_p: Vector3 = esc_p1.lerp(lead_p, 0.32)
		var sh: float = 0.22 + exp(-pow((t - 5.52) / 0.35, 2.0)) * 1.65
		_set_generic_camera(cam_p, look_p, lerpf(56.0, 62.0, cam_u2), lerpf(2.2, -1.5, cam_u2), sh, t)
	else:
		var u3: float = clampf((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.0, 1.0)
		var p0: Vector3 = _sw(Vector3(-165.0, 38.0, -70.0))
		var p1: Vector3 = _sw(Vector3(175.0, 124.0, -355.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-24.0, 16.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.70) + _stage_basis * Vector3(26.0, 28.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.18, true)
		_position_formation(_gen_foe_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(-20.0, -85.0, u3), lerpf(38.0, 78.0, u3), lerpf(155.0, 230.0, u3))))
		_set_generic_camera(cam_p, esc_p1.lerp(lead_p, 0.42), lerpf(54.0, 58.0, u3), lerpf(-1.2, 0.8, u3), 0.14, t)

	_update_generic_shockwaves(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_static_bolts(t, _act)
	_update_generic_fireballs(t, _act, _sw(Vector3(-340.0, 145.0, -760.0)))


func _frame_arch_heroic_defense(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var tgt_base: Vector3 = _sw(Vector3(35.0, 32.0, -560.0) + _spec_v3("target_pos_off"))
	var dmg_u: float = clampf((t - 2.60) / (OUTRO_DURATION - 2.60), 0.0, 1.0)
	var drop_y: float = (160.0 if bool(_gen_spec.get("plunge_to_ground", false)) else 72.0) * dmg_u * dmg_u
	var tgt_pos: Vector3 = tgt_base + Vector3(dmg_u * 42.0, -drop_y, -dmg_u * 55.0)
	if _stage_is_surface:
		var floor_y: float = _sample_safe_ground_y(tgt_pos.x, tgt_pos.z) + float(_gen_spec.get("plunge_floor_clear", 34.0))
		tgt_pos.y = maxf(tgt_pos.y, floor_y)
	var t_pitch: float = -24.0 * dmg_u
	var t_roll: float = 28.0 * dmg_u
	var t_rot_b := Basis.from_euler(Vector3(deg_to_rad(t_pitch), 0.0, deg_to_rad(t_roll)))

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = true
		_gen_primary_cap.global_position = tgt_pos
		_gen_primary_cap.rotation_degrees = Vector3(t_pitch, float(_gen_spec.get("stage_yaw_deg", 0.0)) + float(_gen_spec.get("cap_yaw_bias", 0.0)) + 156.0, t_roll)

	for sc_d in _gen_secondary_caps:
		var en: Node3D = sc_d["node"] as Node3D
		if str(sc_d["kind"]) == "defender_escort":
			en.visible = (_act == 2 or _act == 3)
			var u23: float = clampf((t - GEN_ACT1_END) / (OUTRO_DURATION - GEN_ACT1_END), 0.0, 1.0)
			en.global_position = _sw(Vector3(lerpf(-420.0, -280.0, u23), lerpf(98.0, 132.0, u23), lerpf(-480.0, -360.0, u23)) + _spec_v3("escort_pos_off"))
			en.rotation_degrees = Vector3(3.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 144.0, -4.0)

	# Scarif cyan Death Star plans data transmission spire shooting continuously skyward!
	for sb in _gen_superbeams:
		var kind: String = str(sb["kind"])
		if kind == "scarif_data_core" or kind == "scarif_data_sheath":
			var mi: MeshInstance3D = sb["node"] as MeshInstance3D
			var show_tr: bool = (t >= 3.45)
			mi.visible = show_tr
			if show_tr:
				var tr_u: float = clampf((t - 3.45) / 0.75, 0.0, 1.0)
				var p_bot: Vector3 = tgt_base + Vector3(0.0, -220.0, 0.0)
				var p_top: Vector3 = tgt_base + Vector3(-180.0, 920.0, 40.0)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("fill_u", tr_u)
				_orient_cyl(mi, p_bot, p_top, float(sb["radius"]))

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = (t >= 3.45)

	if _trigger_milestone_once("def_boom", emit_live_fx, prev_t, t, 3.60):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(_gen_spec.get("shock_col", Color(0.36, 0.90, 1.0)) as Color, 0.88, Vector2(0.54, 0.44), 1.00)

	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.38)
		var p0: Vector3 = _sw(Vector3(-115.0, 58.0, 95.0))
		var p1: Vector3 = _sw(Vector3(125.0, 84.0, -460.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-28.0, -14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.70) + _stage_basis * Vector3(24.0, 16.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u1)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 0.92, true)
		var cam_p: Vector3 = _clamp_cam_y(lead_p - lead_f * 62.0 + _stage_basis * Vector3(-24.0, 18.0, 0.0))
		_set_generic_camera(cam_p, lead_p.lerp(tgt_pos, 0.48), lerpf(56.0, 50.0, u1), lerpf(-3.2, -1.2, u1), 0.26, t)
	elif _act == 2:
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.55)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(195.0, 265.0, u2), lerpf(18.0, 68.0, u2), lerpf(-45.0, 95.0, u2))))
		var sh: float = 0.28 + exp(-pow((t - 3.66) / 0.58, 2.0)) * 2.0
		_set_generic_camera(cam_p, tgt_pos + Vector3(0.0, 32.0, 0.0), lerpf(56.0, 51.0, u2), lerpf(2.0, -0.8, u2), sh, t)
	else:
		var u3: float = _cine_ease((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.45)
		var p0: Vector3 = _sw(Vector3(-125.0, 58.0, 30.0))
		var p1: Vector3 = _sw(Vector3(125.0, 122.0, -210.0))
		var c1: Vector3 = p0.lerp(p1, 0.34) + _stage_basis * Vector3(-18.0, 16.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(22.0, 24.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.05, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(-25.0, -78.0, u3), lerpf(40.0, 76.0, u3), lerpf(155.0, 225.0, u3))))
		_set_generic_camera(cam_p, tgt_pos.lerp(lead_p, 0.56) + Vector3(0.0, 16.0, 0.0), lerpf(55.0, 59.0, u3), lerpf(-1.2, 0.6, u3), 0.14, t)

	_update_generic_torpedoes(t, _act)
	_update_generic_shockwaves(t, _act)
	_update_generic_debris(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_generic_fireballs(t, _act, tgt_pos, t_rot_b)


func _frame_arch_orbital_glassing(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var adv_u: float = clampf(t / OUTRO_DURATION, 0.0, 1.0)
	var cap_pos: Vector3 = _sw(Vector3(0.0, lerpf(245.0, 185.0, adv_u), lerpf(-760.0, -580.0, adv_u)) + _spec_v3("target_pos_off"))
	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = true
		_gen_primary_cap.global_position = cap_pos
		_gen_primary_cap.rotation_degrees = Vector3(10.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + float(_gen_spec.get("cap_yaw_bias", 0.0)) + 168.0, -2.0)

	for sc_d in _gen_secondary_caps:
		var wn: Node3D = sc_d["node"] as Node3D
		if str(sc_d["kind"]) == "wedge_flank":
			var side_s: float = float(sc_d["side"])
			wn.visible = true
			wn.global_position = cap_pos + _stage_basis * Vector3(side_s * 440.0, 55.0 + (18.0 if side_s < 0.0 else -12.0), -210.0)
			wn.rotation_degrees = Vector3(9.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 180.0 + side_s * -16.0, side_s * -4.0)

	# 6 synchronized orbital bombardment / glassing beams striking down during Act 2 (& smoldering Act 3)!
	var impact_y_off: float = (_stage_ground_y - _stage_center.y) + 28.0 if _stage_is_surface else -140.0
	for sb in _gen_superbeams:
		if str(sb["kind"]) == "glassing_beam":
			var mi: MeshInstance3D = sb["node"] as MeshInstance3D
			var idx: int = int(sb["idx"])
			var t_beam0: float = 3.45 + float(idx) * 0.24
			var show_b: bool = (_act == 2 and t >= t_beam0 and t <= t_beam0 + 2.15)
			mi.visible = show_b
			if show_b:
				var u_b: float = clampf((t - t_beam0) / 0.32, 0.0, 1.0)
				var fade_b: float = clampf(1.0 - maxf(0.0, t - (t_beam0 + 1.55)) / 0.60, 0.0, 1.0)
				var sx: float = -240.0 + float(idx) * 96.0
				var p0: Vector3 = cap_pos + _stage_basis * Vector3(sx * 0.72, -40.0, -20.0)
				var p1: Vector3 = _sw(Vector3(-220.0 + float(idx) * 88.0, impact_y_off, -540.0 + float((idx % 2) * 110 - 55)))
				(sb["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("fill_u", u_b)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("intensity", 5.2 * fade_b)
				_orient_cyl(mi, p0, p1, float(sb["radius"]))

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = (t >= 3.70)

	if _trigger_milestone_once("glass_hit", emit_live_fx, prev_t, t, 3.65):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(_gen_spec.get("fire_col", Color(1.0, 0.40, 0.10)) as Color, 0.88, Vector2(0.50, 0.56), 1.00)

	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.55)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(140.0, 85.0, u1), lerpf(-55.0, -25.0, u1), lerpf(40.0, -35.0, u1))))
		_set_generic_camera(cam_p, cap_pos + Vector3(0.0, -18.0, 0.0), lerpf(58.0, 48.0, u1), lerpf(2.0, -1.2, u1), 0.24, t)
	elif _act == 2:
		var u2: float = _cine_ease((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.55)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(-235.0, -165.0, u2), lerpf(28.0, 62.0, u2), lerpf(35.0, 125.0, u2))))
		var look_p: Vector3 = _sw(Vector3(0.0, lerpf(65.0, impact_y_off + 90.0, u2), -560.0))
		var sh: float = 0.34 + exp(-pow((t - 4.10) / 0.85, 2.0)) * 1.95
		_set_generic_camera(cam_p, look_p, lerpf(60.0, 54.0, u2), lerpf(-2.4, 1.4, u2), sh, t)
	else:
		var u3: float = _cine_ease((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.45)
		var p0: Vector3 = _sw(Vector3(-165.0, 32.0, -65.0))
		var p1: Vector3 = _sw(Vector3(175.0, 96.0, -345.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-20.0, 14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.70) + _stage_basis * Vector3(24.0, 22.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.15, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(40.0, -35.0, u3), lerpf(28.0, 64.0, u3), lerpf(165.0, 235.0, u3))))
		_set_generic_camera(cam_p, cap_pos.lerp(lead_p, 0.42), lerpf(56.0, 60.0, u3), lerpf(1.4, -0.5, u3), 0.16, t)

	_update_generic_shockwaves(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_generic_fireballs(t, _act, _sw(Vector3(0.0, impact_y_off, -540.0)))


func _frame_arch_blockade_lockdown(t: float, emit_live_fx: bool, prev_t: float) -> void:
	var doom_base: Vector3 = _sw(Vector3(45.0, 12.0, -490.0) + _spec_v3("target_pos_off"))
	var dmg_u: float = clampf((t - 2.20) / (OUTRO_DURATION - 2.20), 0.0, 1.0)
	var doom_pos: Vector3 = doom_base + Vector3(0.0, -dmg_u * 65.0, 0.0)
	var d_rot_b := Basis.from_euler(Vector3(deg_to_rad(-22.0 * dmg_u), 0.0, deg_to_rad(32.0 * dmg_u)))

	if _gen_primary_cap != null and is_instance_valid(_gen_primary_cap):
		_gen_primary_cap.visible = (t < 5.65 or bool(_gen_spec.get("has_tractor_beam", false)))
		_gen_primary_cap.global_position = doom_pos
		_gen_primary_cap.rotation_degrees = Vector3(-22.0 * dmg_u, float(_gen_spec.get("stage_yaw_deg", 0.0)) + float(_gen_spec.get("cap_yaw_bias", 0.0)) + 132.0, 32.0 * dmg_u)

	var left_vic_pos: Vector3 = _sw(Vector3(-340.0, 96.0, -680.0) + _spec_v3("escort_pos_off"))
	for sc_d in _gen_secondary_caps:
		var vn: Node3D = sc_d["node"] as Node3D
		if str(sc_d["kind"]) == "blockade_victor":
			var side_s: float = float(sc_d["side"])
			vn.visible = true
			var vp: Vector3 = _sw(Vector3(side_s * 365.0, 96.0 + (22.0 if side_s < 0.0 else -16.0), -695.0 + t * 18.0) + _spec_v3("escort_pos_off"))
			if side_s < 0.0:
				left_vic_pos = vp
			vn.global_position = vp
			vn.rotation_degrees = Vector3(5.0, float(_gen_spec.get("stage_yaw_deg", 0.0)) + 180.0 + side_s * -24.0, side_s * -5.0)

	# Optional Hoth Asteroids ISD tractor beam locking onto disabled Rebel corvette!
	for sb in _gen_superbeams:
		if str(sb["kind"]) == "tractor_beam":
			var mi: MeshInstance3D = sb["node"] as MeshInstance3D
			var show_tr: bool = (_act == 2 or _act == 3)
			mi.visible = show_tr
			if show_tr:
				(sb["mat"] as ShaderMaterial).set_shader_parameter("sim_t", t)
				(sb["mat"] as ShaderMaterial).set_shader_parameter("fill_u", clampf((t - GEN_ACT1_END) / 0.55, 0.0, 1.0))
				_orient_cyl(mi, left_vic_pos + Vector3(0.0, -32.0, 0.0), doom_pos, float(sb["radius"]))

	if _gen_plumes != null and is_instance_valid(_gen_plumes):
		_gen_plumes.visible = (t >= 3.55)

	if _trigger_milestone_once("blk_boom", emit_live_fx, prev_t, t, 3.88):
		_play_sfx_safe("exp_capital", 0.0)
		_trigger_flare_safe(_gen_spec.get("fire_col", Color(1.0, 0.42, 0.10)) as Color, 0.90, Vector2(0.54, 0.46), 1.00)

	if _act == 1:
		var u1: float = _cine_ease(t / GEN_ACT1_END, 0.35)
		var p0: Vector3 = _sw(Vector3(-125.0, 62.0, -140.0))
		var p1: Vector3 = _sw(Vector3(165.0, 88.0, -440.0))
		var c1: Vector3 = p0.lerp(p1, 0.36) + _stage_basis * Vector3(-24.0, -12.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(22.0, 16.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u1)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u1)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.0, true)
		var cam_u1: float = _cine_ease(t / GEN_ACT1_END, 0.55)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(185.0, 110.0, cam_u1), lerpf(42.0, 74.0, cam_u1), lerpf(-85.0, -165.0, cam_u1))))
		_set_generic_camera(cam_p, doom_pos.lerp(left_vic_pos, 0.25), lerpf(56.0, 48.0, cam_u1), lerpf(2.2, -1.4, cam_u1), 0.26, t)
	elif _act == 2:
		var u2: float = clampf((t - GEN_ACT1_END) / (GEN_ACT2_END - GEN_ACT1_END), 0.0, 1.0)
		_position_formation(_gen_hero_squad, Vector3.ZERO, Vector3.FORWARD, Vector3.UP, t, 1.0, false)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(225.0, 295.0, u2), lerpf(16.0, 68.0, u2), lerpf(-25.0, 115.0, u2))))
		var sh: float = 0.28 + exp(-pow((t - 3.92) / 0.60, 2.0)) * 2.15
		_set_generic_camera(cam_p, doom_pos + Vector3(0.0, 18.0, 0.0), lerpf(58.0, 52.0, u2), lerpf(-2.0, 1.4, u2), sh, t)
	else:
		var u3: float = clampf((t - GEN_ACT2_END) / (OUTRO_DURATION - GEN_ACT2_END), 0.0, 1.0)
		var p0: Vector3 = _sw(Vector3(-175.0, 46.0, -65.0))
		var p1: Vector3 = _sw(Vector3(175.0, 118.0, -355.0))
		var c1: Vector3 = p0.lerp(p1, 0.35) + _stage_basis * Vector3(-22.0, 14.0, 0.0)
		var c2: Vector3 = p0.lerp(p1, 0.72) + _stage_basis * Vector3(24.0, 24.0, 0.0)
		var lead_p: Vector3 = _bezier3(p0, c1, c2, p1, u3)
		var lead_f: Vector3 = _bezier3_tangent(p0, c1, c2, p1, u3)
		_position_formation(_gen_hero_squad, lead_p, lead_f, Vector3.UP, t, 1.16, true)
		var cam_p: Vector3 = _clamp_cam_y(_sw(Vector3(lerpf(35.0, -45.0, u3), lerpf(36.0, 74.0, u3), lerpf(165.0, 240.0, u3))))
		_set_generic_camera(cam_p, left_vic_pos.lerp(doom_pos, 0.45) + Vector3(0.0, 16.0, 0.0), lerpf(56.0, 60.0, u3), lerpf(1.4, -0.6, u3), 0.14, t)

	_update_generic_shockwaves(t, _act)
	_update_generic_debris(t, _act)
	_update_generic_hero_bolts(t, _act)
	_update_static_bolts(t, _act)
	_update_generic_fireballs(t, _act, doom_pos, d_rot_b)
