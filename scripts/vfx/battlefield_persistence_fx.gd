class_name BattlefieldPersistenceFX
extends Node3D

# Pillar 5: Dynamic Destruction & Battlefield Persistence FX (Omega Squadrons v0.27.0).
# - 5A. Persistent AAA Glowing Hull-Breach Craters on destroyed capital subsystems
#       (32-seg beveled crater collar + outer blast flange, 8 bent I-beam deck ribs &
#       sheared armor plates, molten fracture core shader, 24-seg pressurized supersonic
#       gas vent jet with Mach rings, rising charcoal smoke & ember plume, firelight).
# - 5B. Persistent Drifting Charred Capital Wreck Hulls on capital ship destruction
#       (2-3 monumental multi-panel warship segments with beveled terraced armor,
#       exposed Warren-truss spine girders, 24-seg broken thruster housings, molten
#       sheared bulkheads, flickering deck windows, venting gas jets, stately zero-G drift).
# - 5C. Persistent Ground Impact Burn Craters on surface starship crashes
#       (BF2DecalKit impact_crater decal + 32-seg beveled charred earth/slag impact rim,
#       vitrified debris chunks, cooling ember basin, rising thin charcoal smoke wisps).
# - 5D. Clean lifecycle, mobile Galaxy A14 / OpenXR VR safe budgets, clear_all & get_stats.
# Strictly 7-bit ASCII. Pure 3D/PBR shaders (zero screen-copy passes, VR/mobile safe).

const _BF2DecalKit := preload("res://scripts/vfx/bf2_decal_kit.gd")

const MAX_BREACHES_DESKTOP: int = 14
const MAX_BREACHES_MOBILE: int = 6
const MAX_CAPITAL_WRECKS_DESKTOP: int = 6
const MAX_CAPITAL_WRECKS_MOBILE: int = 2
const MAX_GROUND_CRATERS_DESKTOP: int = 10
const MAX_GROUND_CRATERS_MOBILE: int = 3

const BREACH_SMOKE_CAM_DIST: float = 2200.0
const WRECK_SMOKE_CAM_DIST: float = 2600.0
const CRATER_SMOKE_CAM_DIST: float = 1200.0

# ---------------------------------------------------------------------------
# Procedural Shaders (100% PBR/Volumetric, VR-Safe, Mobile-Safe)
# ---------------------------------------------------------------------------

const CHARRED_BREACH_ARMOR_SHADER: String = """
shader_type spatial;
render_mode cull_back, depth_draw_opaque;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D roughness_tex : filter_linear_mipmap, repeat_enable;
uniform float has_albedo_tex = 0.0;
uniform float has_normal_tex = 0.0;
uniform float has_roughness_tex = 0.0;
uniform vec3 base_tint : source_color = vec3(0.32, 0.34, 0.38);
uniform float uv_scale = 2.4;
uniform float heat_level = 1.0;
uniform float pulse_seed = 0.0;

varying vec3 v_obj_pos;
varying vec3 v_obj_nrm;
varying vec4 v_vcol;

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = h21(i);
	float b = h21(i + vec2(1.0, 0.0));
	float c = h21(i + vec2(0.0, 1.0));
	float d = h21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

vec4 tri_sample(sampler2D tex, vec3 p, vec3 w) {
	vec4 tx = texture(tex, p.zy);
	vec4 ty = texture(tex, p.xz);
	vec4 tz = texture(tex, p.xy);
	return tx * w.x + ty * w.y + tz * w.z;
}

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_nrm = normalize(NORMAL);
	v_vcol = COLOR;
}

void fragment() {
	vec3 w = pow(abs(normalize(v_obj_nrm + vec3(0.0001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 tp = v_obj_pos * uv_scale;

	vec3 tex_alb = vec3(0.55);
	if (has_albedo_tex > 0.5) {
		tex_alb = tri_sample(albedo_tex, tp, w).rgb;
	}
	float tex_rgh = 0.62;
	if (has_roughness_tex > 0.5) {
		tex_rgh = tri_sample(roughness_tex, tp, w).r;
	}
	if (has_normal_tex > 0.5) {
		vec3 tn = tri_sample(normal_tex, tp, w).rgb;
		NORMAL_MAP = tn;
		NORMAL_MAP_DEPTH = 0.95;
	}

	float grime = n2(v_obj_pos.xz * 7.5 + vec2(pulse_seed, v_obj_pos.y * 5.0));
	float micro = n2(v_obj_pos.xz * 19.0 - vec2(v_obj_pos.y * 12.0, pulse_seed));
	float soot = clamp(v_vcol.g + (grime - 0.45) * 0.35, 0.0, 1.0);
	float bare_steel = clamp(v_vcol.a, 0.0, 1.0);
	float ao_v = clamp(v_vcol.b, 0.18, 1.0);

	vec3 plate_col = base_tint * mix(vec3(0.65), tex_alb * 1.45, has_albedo_tex);
	vec3 soot_col = vec3(0.045, 0.042, 0.044) * (0.75 + 0.50 * micro);
	vec3 steel_col = vec3(0.46, 0.49, 0.54) * (0.82 + 0.36 * micro);
	vec3 alb = mix(plate_col, soot_col, soot * 0.84);
	alb = mix(alb, steel_col, bare_steel * 0.55);

	ALBEDO = alb * ao_v;
	METALLIC = clamp(mix(0.48, 0.14, soot) + bare_steel * 0.36, 0.08, 0.88);
	ROUGHNESS = clamp(mix(tex_rgh * 0.82, 0.90, soot) - bare_steel * 0.28, 0.26, 0.96);
	AO = ao_v;

	float edge_heat = clamp(v_vcol.r * heat_level, 0.0, 1.0);
	float crackle = 0.72 + 0.28 * sin(TIME * 3.1 + pulse_seed + grime * 6.2831);
	float hot_band = smoothstep(0.52, 0.98, edge_heat * (0.82 + 0.30 * micro));
	vec3 c_cherry = vec3(0.85, 0.10, 0.01);
	vec3 c_orange = vec3(2.15, 0.54, 0.05);
	vec3 c_white = vec3(3.10, 1.75, 0.55);
	vec3 em = mix(c_cherry, c_orange, smoothstep(0.18, 0.68, hot_band));
	em = mix(em, c_white, smoothstep(0.76, 1.00, hot_band));
	EMISSION = em * hot_band * crackle * 0.72;
}
"""

const MOLTEN_BREACH_CORE_SHADER: String = """
shader_type spatial;
render_mode cull_back, depth_draw_opaque;

uniform float cool_factor = 0.0;
uniform float seed = 0.0;
uniform float crack_scale = 5.5;
uniform float gain = 4.6;
uniform float radial_falloff = 1.0;
uniform vec3 ember_tint : source_color = vec3(1.0, 0.48, 0.09);

varying vec3 v_obj_pos;
varying vec2 v_uv;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.53);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = h21(i);
	float b = h21(i + vec2(1.0, 0.0));
	float c = h21(i + vec2(0.0, 1.0));
	float d = h21(i + vec2(1.0, 1.0));
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	for (int i = 0; i < 4; i++) {
		v += a * n2(p);
		p = p * 2.07 + vec2(3.1, -2.4);
		a *= 0.5;
	}
	return v;
}

void vertex() {
	v_obj_pos = VERTEX;
	v_uv = UV;
}

void fragment() {
	vec2 p = (v_uv * 2.0 - vec2(1.0));
	float r = length(p);
	vec2 flow = vec2(TIME * 0.055 + seed * 1.7, -TIME * 0.042 + seed * 2.3);
	vec2 q = v_uv * crack_scale;
	float f1 = fbm(q + flow);
	float f2 = fbm(q * 2.15 - flow * 1.2 + vec2(f1 * 1.35, -f1 * 1.15));
	float f3 = n2(q * 4.8 + vec2(f2 * 1.6, f1 * 1.4));

	// Sharp fractured magma veins separating cooling basaltic slag crust plates
	float ridge1 = 1.0 - abs(f1 * 2.0 - 1.0);
	float ridge2 = 1.0 - abs(f2 * 2.0 - 1.0);
	float crack_main = pow(clamp(ridge1, 0.0, 1.0), 3.4);
	float crack_fine = pow(clamp(ridge2, 0.0, 1.0), 4.2) * (0.45 + 0.55 * f3);
	float magma_pool = smoothstep(0.54, 0.86, f1 * 0.55 + f2 * 0.45) * (1.0 - smoothstep(0.15, 0.82, r) * radial_falloff);

	float rad_env = mix(1.0, 1.0 - smoothstep(0.55, 0.98, r), radial_falloff);
	float throb = 0.78 + 0.22 * sin(TIME * 2.5 + seed * 3.7 + f1 * 5.2);
	float heat_bias = clamp(1.0 - cool_factor * 0.65, 0.22, 1.0);
	float heat = clamp((crack_main * 1.15 + crack_fine * 0.92 + magma_pool * 0.85) * rad_env * throb * heat_bias, 0.0, 1.35);

	// Charred metallic slag plates catch directional & rim light between glowing magma fissures
	float crust = clamp(1.0 - smoothstep(0.22, 0.64, heat), 0.0, 1.0);
	ALBEDO = vec3(0.036, 0.030, 0.032) * (0.65 + 0.65 * f3) * crust;
	ROUGHNESS = mix(0.38, 0.82, crust);
	METALLIC = mix(0.12, 0.46, crust);

	vec3 c_deep = ember_tint * vec3(0.95, 0.28, 0.08);
	vec3 c_mid = ember_tint * vec3(1.55, 1.15, 0.42);
	vec3 c_hot = vec3(1.0, 0.96, 0.82);
	vec3 em = mix(vec3(0.0), c_deep, smoothstep(0.08, 0.34, heat));
	em = mix(em, c_mid, smoothstep(0.32, 0.72, heat));
	em = mix(em, c_hot, smoothstep(0.76, 1.18, heat));
	EMISSION = em * gain;
}
"""

const PRESSURIZED_VENT_JET_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float seed = 0.0;
uniform vec3 jet_col : source_color = vec3(0.42, 0.86, 1.0);
uniform vec3 core_col : source_color = vec3(0.96, 0.99, 1.0);
uniform float gain = 3.2;
uniform float intensity = 1.0;

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	float ang = UV.x * 6.2831853;
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres_soft = pow(ndv, 0.78);

	// Supersonic pulsing Mach shock rings along nozzle expansion column
	float flow_t = TIME * 8.4 + seed * 4.1;
	float mach_wave = 0.5 + 0.5 * sin(along * 22.0 - TIME * 5.2 + seed);
	float mach_ring = pow(mach_wave, 4.6) * (1.0 - smoothstep(0.08, 0.86, along)) * 1.45;

	// High-velocity pressurized gas turbulence filaments
	float streak1 = 0.55 + 0.45 * sin(ang * 5.0 + sin(along * 7.5 - flow_t) * 1.8);
	float streak2 = 0.55 + 0.45 * cos(ang * 9.0 - along * 14.0 + flow_t * 1.35);
	float turb = streak1 * 0.60 + streak2 * 0.40;

	// Orifice intense pressure core fading cleanly into vapor mist plume
	float nozzle_in = smoothstep(0.0, 0.06, along);
	float tip_fade = pow(1.0 - smoothstep(0.18, 1.0, along), 1.45);
	float orifice_hot = exp(-along * 7.5) * 1.55;

	// Realistic pressurized sputtering hiss burst modulation
	float surge = 0.62 + 0.38 * sin(TIME * 2.4 + seed * 2.7) * (0.65 + 0.35 * cos(TIME * 6.9 + seed));
	float e = (orifice_hot + mach_ring + turb * 0.62) * nozzle_in * tip_fade * fres_soft * surge * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(jet_col, core_col, clamp(orifice_hot * 0.65 + mach_ring * 0.45 + fres_soft * 0.25, 0.0, 0.95));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e * 0.78, 0.0, 0.90);
}
"""

const WRECK_HULL_PBR_SHADER: String = """
shader_type spatial;
render_mode cull_back, depth_draw_opaque;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D roughness_tex : filter_linear_mipmap, repeat_enable;
uniform sampler2D emissive_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform float has_albedo_tex = 0.0;
uniform float has_normal_tex = 0.0;
uniform float has_roughness_tex = 0.0;
uniform float has_emissive_tex = 0.0;
uniform vec3 hull_tint : source_color = vec3(0.44, 0.47, 0.52);
uniform float uv_scale = 1.65;
uniform float seed = 0.0;

varying vec3 v_obj_pos;
varying vec3 v_obj_nrm;
varying vec4 v_vcol;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.23);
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

vec4 tri_sample(sampler2D tex, vec3 p, vec3 w) {
	return texture(tex, p.zy) * w.x + texture(tex, p.xz) * w.y + texture(tex, p.xy) * w.z;
}

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_nrm = normalize(NORMAL);
	v_vcol = COLOR;
}

void fragment() {
	vec3 w = pow(abs(normalize(v_obj_nrm + vec3(0.0001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	vec3 tp = v_obj_pos * uv_scale;

	vec3 tex_alb = vec3(0.62);
	if (has_albedo_tex > 0.5) {
		tex_alb = tri_sample(albedo_tex, tp, w).rgb;
	}
	float tex_rgh = 0.58;
	if (has_roughness_tex > 0.5) {
		tex_rgh = tri_sample(roughness_tex, tp, w).r;
	}
	if (has_normal_tex > 0.5) {
		NORMAL_MAP = tri_sample(normal_tex, tp, w).rgb;
		NORMAL_MAP_DEPTH = 1.05;
	}

	// Battle-scarred scorch marbling across warship durasteel plates
	float s1 = n2(v_obj_pos.xz * 3.2 + vec2(seed, v_obj_pos.y * 2.5));
	float s2 = n2(v_obj_pos.xz * 9.8 - vec2(v_obj_pos.y * 6.4, seed * 1.9));
	float scorch = clamp(v_vcol.g * 0.85 + smoothstep(0.32, 0.78, s1 * 0.65 + s2 * 0.35) * 0.68, 0.0, 1.0);
	float ao_v = clamp(v_vcol.b, 0.20, 1.0);
	float bare_edge = clamp(v_vcol.a, 0.0, 1.0);

	vec3 clean_hull = hull_tint * mix(vec3(0.75), tex_alb * 1.48, has_albedo_tex);
	vec3 charred_hull = vec3(0.052, 0.048, 0.050) * (0.70 + 0.55 * s2);
	vec3 alb = mix(clean_hull, charred_hull, scorch * 0.78);
	alb = mix(alb, vec3(0.42, 0.45, 0.50), bare_edge * 0.42);
	ALBEDO = alb * ao_v;
	METALLIC = clamp(mix(0.56, 0.16, scorch) + bare_edge * 0.28, 0.12, 0.86);
	ROUGHNESS = clamp(mix(tex_rgh * 0.84, 0.90, scorch) - bare_edge * 0.22, 0.28, 0.95);
	AO = ao_v;

	// Flickering dying deck windows + sheared molten bulkhead edge glow
	vec3 em_out = vec3(0.0);
	float side_wall = 1.0 - abs(v_obj_nrm.y);
	if (side_wall > 0.28) {
		float deck_row = smoothstep(0.74, 0.92, abs(sin(v_obj_pos.y * 34.0 + seed)));
		float win_col = smoothstep(0.62, 0.84, sin((v_obj_pos.x + v_obj_pos.z) * 42.0));
		float sector = h21(floor(vec2((v_obj_pos.x + v_obj_pos.z) * 4.5, v_obj_pos.y * 8.0)));
		float flick = step(0.62, sector) * (0.35 + 0.65 * smoothstep(-0.2, 0.4, sin(TIME * (2.5 + sector * 9.0) + sector * 40.0)));
		float tex_win = 0.0;
		if (has_emissive_tex > 0.5) {
			tex_win = dot(tri_sample(emissive_tex, tp * 1.3, w).rgb, vec3(0.333));
		}
		float w_mask = clamp(deck_row * win_col * 0.90 + tex_win * 0.55, 0.0, 1.0) * flick * (1.0 - scorch * 0.55);
		vec3 win_c = mix(vec3(1.0, 0.56, 0.16), vec3(0.86, 0.92, 1.0), step(0.82, sector));
		em_out += win_c * w_mask * 2.4;
	}

	float shear_heat = clamp(v_vcol.r, 0.0, 1.0);
	if (shear_heat > 0.04) {
		float h_p = 0.72 + 0.28 * sin(TIME * 2.8 + seed + s2 * 6.0);
		vec3 sc_col = mix(vec3(1.3, 0.22, 0.02), vec3(3.4, 1.15, 0.18), smoothstep(0.25, 0.88, shear_heat));
		em_out += sc_col * shear_heat * h_p * 1.35;
	}
	EMISSION = em_out;
}
"""

const GROUND_CRATER_RIM_SHADER: String = """
shader_type spatial;
render_mode cull_back, depth_draw_opaque;

uniform sampler2D terrain_albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D terrain_normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform float has_terrain_albedo = 0.0;
uniform float has_terrain_normal = 0.0;
uniform float cool_factor = 0.0;
uniform float seed = 0.0;

varying vec3 v_obj_pos;
varying vec3 v_obj_nrm;
varying vec4 v_vcol;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 31.7);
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

void vertex() {
	v_obj_pos = VERTEX;
	v_obj_nrm = normalize(NORMAL);
	v_vcol = COLOR;
}

void fragment() {
	vec2 uv_t = v_obj_pos.xz * 2.2 + vec2(seed * 0.37, -seed * 0.29);
	vec3 t_alb = vec3(0.42, 0.36, 0.30);
	if (has_terrain_albedo > 0.5) {
		t_alb = texture(terrain_albedo_tex, uv_t).rgb;
	}
	if (has_terrain_normal > 0.5) {
		NORMAL_MAP = texture(terrain_normal_tex, uv_t).rgb;
		NORMAL_MAP_DEPTH = 1.15;
	}

	float n1 = n2(v_obj_pos.xz * 6.5 + vec2(seed));
	float n2v = n2(v_obj_pos.xz * 18.0 - vec2(seed * 1.4));
	float char_mask = clamp(v_vcol.g + (n1 - 0.5) * 0.24, 0.0, 1.0);
	float slag = clamp(v_vcol.a, 0.0, 1.0);
	float ao_v = clamp(v_vcol.b, 0.22, 1.0);

	vec3 rim_earth = mix(vec3(0.24, 0.19, 0.15), t_alb * 0.52, has_terrain_albedo);
	vec3 ash_char = vec3(0.045, 0.040, 0.038) * (0.72 + 0.55 * n2v);
	vec3 slag_col = vec3(0.11, 0.10, 0.11) * (0.78 + 0.45 * n2v);
	vec3 alb = mix(rim_earth, ash_char, char_mask * 0.88);
	alb = mix(alb, slag_col, slag * 0.65);

	ALBEDO = alb * ao_v;
	ROUGHNESS = clamp(mix(0.92, 0.54, slag * 0.72) + (n2v - 0.5) * 0.08, 0.42, 0.98);
	METALLIC = clamp(0.04 + slag * 0.32, 0.02, 0.42);
	AO = ao_v;

	// Glowing cooling ember cracks climbing the inner crater wall
	float crack = pow(clamp(1.0 - abs(n2v * 2.0 - 1.0), 0.0, 1.0), 3.2);
	float throb = 0.74 + 0.26 * sin(TIME * 2.2 + seed + n1 * 5.0);
	float heat = clamp(v_vcol.r * (0.45 + 0.95 * crack) * (1.0 - cool_factor * 0.62) * throb, 0.0, 1.0);
	vec3 em = mix(vec3(1.15, 0.18, 0.02), vec3(2.95, 0.88, 0.12), smoothstep(0.25, 0.85, heat));
	EMISSION = em * smoothstep(0.14, 0.85, heat) * 2.2;
}
"""

const LOCAL_SMOKE_BILLOW_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float phase = 0.0;
uniform float seed = 0.0;
uniform float opacity = 0.68;
uniform float ember_amt = 0.55;
uniform vec3 ember_col : source_color = vec3(1.0, 0.44, 0.08);
uniform vec3 lit_col : source_color = vec3(0.26, 0.24, 0.24);
uniform vec3 dark_col : source_color = vec3(0.045, 0.040, 0.044);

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

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.54;
	for (int i = 0; i < 3; i++) {
		v += a * n2(p);
		p = p * 2.08 + vec2(1.9, -2.7);
		a *= 0.5;
	}
	return v;
}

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
	float ang = seed * 3.1 + phase * 0.9;
	float cs = cos(ang);
	float sn = sin(ang);
	vec2 rp = vec2(p.x * cs - p.y * sn, p.x * sn + p.y * cs);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float turb = fbm(rp * 2.3 + vec2(seed * 1.7, -phase * 1.6));
	float puff = (1.0 - smoothstep(0.18, 0.92, r + (turb - 0.5) * 0.42)) * smoothstep(0.16, 0.78, turb);
	float alpha = clamp(puff * opacity, 0.0, 0.88);
	if (alpha < 0.012) {
		discard;
	}
	float top_lit = clamp(0.50 - p.y * 0.45 + (turb - 0.5) * 0.35, 0.0, 1.0);
	vec3 smoke_c = mix(dark_col, lit_col, top_lit);
	float under_glow = clamp((p.y + 0.65) * 0.95, 0.0, 1.0) * (1.0 - smoothstep(0.15, 0.82, r)) * ember_amt;
	float spark = smoothstep(0.76, 0.92, n2(rp * 9.5 + vec2(seed * 4.3, -phase * 3.4))) * ember_amt * 1.4;
	vec3 col = smoke_c + ember_col * (under_glow * 1.15 + spark * 2.2);
	ALBEDO = col;
	ALPHA = alpha;
}
"""

# ---------------------------------------------------------------------------
# Static Shared Cache & Active Singleton Registry
# ---------------------------------------------------------------------------

static var _active_instance: Node3D = null
static var _res_inited: bool = false

static var _sh_breach_armor: Shader = null
static var _sh_molten_core: Shader = null
static var _sh_vent_jet: Shader = null
static var _sh_wreck_hull: Shader = null
static var _sh_crater_rim: Shader = null
static var _sh_smoke_billow: Shader = null

static var _tex_hull_albedo: Texture2D = null
static var _tex_hull_normal: Texture2D = null
static var _tex_hull_roughness: Texture2D = null
static var _tex_hull_emissive: Texture2D = null
static var _tex_terrain_albedo: Texture2D = null
static var _tex_terrain_normal: Texture2D = null

# Cached procedural AAA meshes (unit-scale, zero spawn hitch!)
static var _mesh_breach_collar: ArrayMesh = null
static var _mesh_breach_ribs: ArrayMesh = null
static var _mesh_breach_core_bed: ArrayMesh = null
static var _mesh_vent_jet_outer: ArrayMesh = null
static var _mesh_vent_jet_inner: ArrayMesh = null
static var _mesh_smoke_quad: QuadMesh = null

# Cached capital wreck segment packs: each dict has {"hull": ArrayMesh, "truss": ArrayMesh, "molten": ArrayMesh, "vent_pos": Vector3, "vent_dir": Vector3}
static var _wreck_packs: Array[Dictionary] = []

# Cached ground impact crater meshes
static var _mesh_ground_rim: ArrayMesh = null
static var _mesh_ground_ember_bed: ArrayMesh = null

static var _rng := RandomNumberGenerator.new()
static var _rng_ready: bool = false

# ---------------------------------------------------------------------------
# Instance State
# ---------------------------------------------------------------------------

var _breaches: Array[Dictionary] = []
var _wrecks: Array[Dictionary] = []
var _craters: Array[Dictionary] = []
var _time_s: float = 0.0
var _spawn_seq: int = 0


func _enter_tree() -> void:
	_active_instance = self


func _exit_tree() -> void:
	clear_all()
	if _active_instance == self:
		_active_instance = null


# ---------------------------------------------------------------------------
# Mobile & Scene Helpers (ResourceLoader-only, zero direct res:// checks)
# ---------------------------------------------------------------------------

static func _is_mobile_mode() -> bool:
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var root: Window = (ml as SceneTree).root
		if root != null:
			var st: Node = root.get_node_or_null("SquadronState")
			if st != null and st.has_method("is_mobile_mode"):
				if bool(st.call("is_mobile_mode")):
					return true
	return RenderingServer.get_current_rendering_method() == "mobile"


static func _load_tex_safe(res_path: String) -> Texture2D:
	if not ResourceLoader.exists(res_path):
		return null
	var r: Resource = ResourceLoader.load(res_path)
	if r is Texture2D:
		return r as Texture2D
	return null


static func _ensure_rng() -> void:
	if not _rng_ready:
		_rng.seed = 20270515
		_rng_ready = true


static func _basis_from_normal(n_in: Vector3, yaw_rad: float = 0.0) -> Basis:
	var up_v: Vector3 = n_in.normalized() if n_in.length_squared() > 0.0001 else Vector3.UP
	var ref_z: Vector3 = Vector3.BACK if absf(up_v.y) > 0.90 else Vector3.UP
	var x_ax: Vector3 = up_v.cross(ref_z).normalized()
	if x_ax.length_squared() < 0.0001:
		x_ax = Vector3.RIGHT
	var z_ax: Vector3 = x_ax.cross(up_v).normalized()
	var b := Basis(x_ax, up_v, z_ax)
	if absf(yaw_rad) > 0.0001:
		b = Basis(up_v, yaw_rad) * b
	return b.orthonormalized()


static func _get_active_camera_pos(anchor: Node) -> Vector3:
	if anchor == null or not is_instance_valid(anchor) or not anchor.is_inside_tree():
		return Vector3(1.0e9, 1.0e9, 1.0e9)
	var vp: Viewport = anchor.get_viewport()
	if vp == null:
		return Vector3(1.0e9, 1.0e9, 1.0e9)
	var cam: Camera3D = vp.get_camera_3d()
	if cam == null or not is_instance_valid(cam):
		return Vector3(1.0e9, 1.0e9, 1.0e9)
	return cam.global_position


# ---------------------------------------------------------------------------
# Static Manager Discovery / Convenience API
# ---------------------------------------------------------------------------

static func get_or_create(host: Node) -> Node3D:
	var tree: SceneTree = null
	if host != null and is_instance_valid(host) and host.is_inside_tree():
		tree = host.get_tree()
	else:
		var ml: MainLoop = Engine.get_main_loop()
		if ml is SceneTree:
			tree = ml as SceneTree
	if _active_instance != null and is_instance_valid(_active_instance) and _active_instance.is_inside_tree():
		if tree == null or _active_instance.get_tree() == tree:
			return _active_instance
	var target_root: Node = null
	if tree != null:
		target_root = tree.current_scene
	if target_root == null and host != null and is_instance_valid(host):
		target_root = host
		while target_root.get_parent() != null and target_root.get_parent() is Node3D:
			target_root = target_root.get_parent()
	if target_root != null:
		var existing: Node = target_root.get_node_or_null("BattlefieldPersistenceFX")
		if existing is Node3D and existing.has_method("spawn_subsystem_breach"):
			_active_instance = existing as Node3D
			return _active_instance
	var inst: Node3D = new()
	inst.name = "BattlefieldPersistenceFX"
	if target_root != null:
		target_root.add_child(inst)
	_active_instance = inst
	return inst


static func spawn_subsystem_breach_static(parent_cap: Node3D, local_pos: Vector3, local_normal: Vector3, radius: float, space_vfx: Node = null) -> Node3D:
	var mgr: Node3D = get_or_create(parent_cap)
	return mgr.call("spawn_subsystem_breach", parent_cap, local_pos, local_normal, radius, space_vfx) as Node3D


static func spawn_capital_wreck_static(world_parent: Node3D, world_pos: Vector3, world_basis: Basis, extent: float, faction: String, space_vfx: Node = null) -> Node3D:
	var mgr: Node3D = get_or_create(world_parent)
	return mgr.call("spawn_capital_wreck", world_parent, world_pos, world_basis, extent, faction, space_vfx) as Node3D


static func spawn_ground_crater_static(world_parent: Node3D, world_pos: Vector3, world_normal: Vector3, radius: float, space_vfx: Node = null) -> Node3D:
	var mgr: Node3D = get_or_create(world_parent)
	return mgr.call("spawn_ground_crater", world_parent, world_pos, world_normal, radius, space_vfx) as Node3D


static func clear_all_static() -> void:
	if _active_instance != null and is_instance_valid(_active_instance):
		_active_instance.call("clear_all")


static func get_stats_static() -> Dictionary:
	if _active_instance != null and is_instance_valid(_active_instance):
		return _active_instance.call("get_stats") as Dictionary
	return {"breaches": 0, "wrecks": 0, "craters": 0}


# ---------------------------------------------------------------------------
# Lazy Shared Resource Initialization
# ---------------------------------------------------------------------------

static func _ensure_resources() -> void:
	if _res_inited:
		return
	_res_inited = true
	_ensure_rng()

	_sh_breach_armor = Shader.new(); _sh_breach_armor.code = CHARRED_BREACH_ARMOR_SHADER
	_sh_molten_core = Shader.new(); _sh_molten_core.code = MOLTEN_BREACH_CORE_SHADER
	_sh_vent_jet = Shader.new(); _sh_vent_jet.code = PRESSURIZED_VENT_JET_SHADER
	_sh_wreck_hull = Shader.new(); _sh_wreck_hull.code = WRECK_HULL_PBR_SHADER
	_sh_crater_rim = Shader.new(); _sh_crater_rim.code = GROUND_CRATER_RIM_SHADER
	_sh_smoke_billow = Shader.new(); _sh_smoke_billow.code = LOCAL_SMOKE_BILLOW_SHADER

	_tex_hull_albedo = _load_tex_safe("res://assets/textures/imperial_hull_albedo.jpg")
	_tex_hull_normal = _load_tex_safe("res://assets/textures/imperial_hull_normal.jpg")
	_tex_hull_roughness = _load_tex_safe("res://assets/textures/imperial_hull_roughness.jpg")
	_tex_hull_emissive = _load_tex_safe("res://assets/textures/imperial_hull_emissive.jpg")
	_tex_terrain_albedo = _load_tex_safe("res://assets/textures/micro_terrain_albedo.jpg")
	_tex_terrain_normal = _load_tex_safe("res://assets/textures/micro_terrain_normal.jpg")

	_mesh_smoke_quad = QuadMesh.new()
	_mesh_smoke_quad.size = Vector2(2.0, 2.0)

	_mesh_breach_collar = _build_breach_collar_mesh()
	_mesh_breach_ribs = _build_breach_ribs_and_girders_mesh()
	_mesh_breach_core_bed = _build_molten_basin_mesh(32, 0.72, -0.34, -0.14)
	_mesh_vent_jet_outer = _build_vent_jet_cone_mesh(24, 0.16, 0.68, 2.65, true)
	_mesh_vent_jet_inner = _build_vent_jet_cone_mesh(24, 0.08, 0.28, 1.95, false)

	_wreck_packs.clear()
	_wreck_packs.append(_build_wreck_bow_wedge_pack())
	_wreck_packs.append(_build_wreck_midship_deck_pack())
	_wreck_packs.append(_build_wreck_engine_stern_pack())

	_mesh_ground_rim = _build_ground_crater_rim_mesh()
	_mesh_ground_ember_bed = _build_molten_basin_mesh(32, 0.68, -0.16, -0.02)


# ---------------------------------------------------------------------------
# High-Craft Procedural AAA Geometry Helpers (Beveled Slabs, I-Beams, Trusses)
# ---------------------------------------------------------------------------

static func _add_quad_col(st: SurfaceTool, p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, col: Color) -> void:
	var n: Vector3 = (p2 - p0).cross(p1 - p0).normalized()
	if n.length_squared() < 0.0001:
		return
	var u_ax: Vector3 = (p1 - p0).normalized()
	var v_ax: Vector3 = n.cross(u_ax).normalized()
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p0.dot(u_ax), p0.dot(v_ax))); st.add_vertex(p0)
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p1.dot(u_ax), p1.dot(v_ax))); st.add_vertex(p1)
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p2.dot(u_ax), p2.dot(v_ax))); st.add_vertex(p2)
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p0.dot(u_ax), p0.dot(v_ax))); st.add_vertex(p0)
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p2.dot(u_ax), p2.dot(v_ax))); st.add_vertex(p2)
	st.set_color(col); st.set_normal(n); st.set_uv(Vector2(p3.dot(u_ax), p3.dot(v_ax))); st.add_vertex(p3)


static func _add_tri_col(st: SurfaceTool, p0: Vector3, p1: Vector3, p2: Vector3, col0: Color, col1: Color, col2: Color) -> void:
	var n: Vector3 = (p2 - p0).cross(p1 - p0).normalized()
	if n.length_squared() < 0.0001:
		return
	st.set_color(col0); st.set_normal(n); st.set_uv(Vector2(p0.x, p0.z)); st.add_vertex(p0)
	st.set_color(col1); st.set_normal(n); st.set_uv(Vector2(p1.x, p1.z)); st.add_vertex(p1)
	st.set_color(col2); st.set_normal(n); st.set_uv(Vector2(p2.x, p2.z)); st.add_vertex(p2)


static func _add_beveled_slab(st: SurfaceTool, xf: Transform3D, sz: Vector3, bev: float, col: Color, edge_col: Color) -> void:
	# Chamfered multi-face armor slab (top/bottom octagonal faces + 4 bevel rims + 4 side walls).
	var hx: float = maxf(0.004, sz.x * 0.5)
	var hy: float = maxf(0.004, sz.y * 0.5)
	var hz: float = maxf(0.004, sz.z * 0.5)
	var b: float = clampf(bev, 0.002, minf(minf(hx, hy), hz) * 0.42)
	var ix: float = hx - b
	var iy: float = hy - b
	var iz: float = hz - b

	# 4 horizontal rings from bottom cap (-hy) -> lower wall (-iy) -> upper wall (+iy) -> top cap (+hy)
	var r0: Array[Vector3] = [
		xf * Vector3(-ix, -hy, -iz), xf * Vector3(ix, -hy, -iz),
		xf * Vector3(ix, -hy, iz), xf * Vector3(-ix, -hy, iz),
	]
	var r1: Array[Vector3] = [
		xf * Vector3(-hx, -iy, -hz), xf * Vector3(hx, -iy, -hz),
		xf * Vector3(hx, -iy, hz), xf * Vector3(-hx, -iy, hz),
	]
	var r2: Array[Vector3] = [
		xf * Vector3(-hx, iy, -hz), xf * Vector3(hx, iy, -hz),
		xf * Vector3(hx, iy, hz), xf * Vector3(-hx, iy, hz),
	]
	var r3: Array[Vector3] = [
		xf * Vector3(-ix, hy, -iz), xf * Vector3(ix, hy, -iz),
		xf * Vector3(ix, hy, iz), xf * Vector3(-ix, hy, iz),
	]

	# Top & bottom caps
	_add_quad_col(st, r3[0], r3[1], r3[2], r3[3], col)
	_add_quad_col(st, r0[3], r0[2], r0[1], r0[0], col)

	# Bottom bevel, vertical armor side walls, top bevel (with metallic edge highlight color)
	for i in range(4):
		var j: int = (i + 1) % 4
		_add_quad_col(st, r0[i], r0[j], r1[j], r1[i], edge_col)
		_add_quad_col(st, r1[i], r1[j], r2[j], r2[i], col)
		_add_quad_col(st, r2[i], r2[j], r3[j], r3[i], edge_col)


static func _add_extruded_profile_beam(st: SurfaceTool, pts: Array[Vector3], up_hint: Vector3, prof: Array[Vector2], cols: Array[Color]) -> void:
	# Sweeps a closed 2D cross-section profile along a 3D curved spine (for bent I-beams & ribs).
	var pcnt: int = pts.size()
	var nprof: int = prof.size()
	if pcnt < 2 or nprof < 3:
		return
	var rings: Array = []
	for si in range(pcnt):
		var tang: Vector3
		if si == 0:
			tang = (pts[1] - pts[0]).normalized()
		elif si == pcnt - 1:
			tang = (pts[pcnt - 1] - pts[pcnt - 2]).normalized()
		else:
			tang = (pts[si + 1] - pts[si - 1]).normalized()
		if tang.length_squared() < 0.0001:
			tang = Vector3.UP
		var uh: Vector3 = up_hint if absf(tang.dot(up_hint)) < 0.92 else Vector3.RIGHT
		var rx: Vector3 = tang.cross(uh).normalized()
		var ry: Vector3 = rx.cross(tang).normalized()
		var ring: Array[Vector3] = []
		for pi in range(nprof):
			var pr: Vector2 = prof[pi]
			ring.append(pts[si] + rx * pr.x + ry * pr.y)
		rings.append(ring)

	for si in range(pcnt - 1):
		var ra: Array = rings[si] as Array
		var rb: Array = rings[si + 1] as Array
		var c_seg: Color = cols[mini(si, cols.size() - 1)]
		for pi in range(nprof):
			var pj: int = (pi + 1) % nprof
			_add_quad_col(st, ra[pi] as Vector3, ra[pj] as Vector3, rb[pj] as Vector3, rb[pi] as Vector3, c_seg)

	# Cap start and sheared tip end
	var r_end: Array = rings[pcnt - 1] as Array
	var tip_c: Color = cols[cols.size() - 1]
	var end_ctr: Vector3 = pts[pcnt - 1]
	for pi in range(nprof):
		var pj: int = (pi + 1) % nprof
		_add_tri_col(st, end_ctr, r_end[pi] as Vector3, r_end[pj] as Vector3, tip_c, tip_c, tip_c)


static func _make_ibeam_profile(flange_w: float, depth: float, flange_t: float, web_t: float) -> Array[Vector2]:
	var fw: float = flange_w * 0.5
	var dh: float = depth * 0.5
	var wt: float = web_t * 0.5
	var iy: float = dh - flange_t
	return [
		Vector2(-fw, -dh), Vector2(fw, -dh), Vector2(fw, -iy),
		Vector2(wt, -iy), Vector2(wt, iy),
		Vector2(fw, iy), Vector2(fw, dh),
		Vector2(-fw, dh), Vector2(-fw, iy),
		Vector2(-wt, iy), Vector2(-wt, -iy),
		Vector2(-fw, -iy),
	]


static func _add_beveled_strut(st: SurfaceTool, p0: Vector3, p1: Vector3, thick: float, col: Color) -> void:
	var seg: Vector3 = p1 - p0
	var slen: float = seg.length()
	if slen < 0.002:
		return
	var d: Vector3 = seg / slen
	var uh: Vector3 = Vector3.UP if absf(d.y) < 0.92 else Vector3.RIGHT
	var rx: Vector3 = d.cross(uh).normalized()
	var ry: Vector3 = rx.cross(d).normalized()
	var b := Basis(rx, d, ry)
	var xf := Transform3D(b, (p0 + p1) * 0.5)
	_add_beveled_slab(st, xf, Vector3(thick, slen, thick), thick * 0.24, col, Color(col.r, col.g * 0.7, col.b, 0.85))


static func _add_warren_truss_section(st: SurfaceTool, origin: Vector3, dir_v: Vector3, right_v: Vector3, up_v: Vector3, length: float, width: float, height: float, bays: int, col: Color, tip_hot: bool = false) -> void:
	# Multi-bay structural spine truss (4 longitudinal chords + cross-frames + diagonals)
	var hw: float = width * 0.5
	var hh: float = height * 0.5
	var chord_t: float = clampf(minf(width, height) * 0.14, 0.012, 0.055)
	var brace_t: float = chord_t * 0.72
	var step_l: float = length / float(maxi(1, bays))
	var corners_0: Array[Vector3] = [
		-right_v * hw - up_v * hh,
		right_v * hw - up_v * hh,
		right_v * hw + up_v * hh,
		-right_v * hw + up_v * hh,
	]
	for bi in range(bays):
		var z0: float = float(bi) * step_l
		var z1: float = float(bi + 1) * step_l
		var is_last: bool = (bi == bays - 1)
		var c_now: Color = Color(0.88 if (tip_hot and is_last) else col.r, col.g, col.b, col.a)
		for ci in range(4):
			var a0: Vector3 = origin + dir_v * z0 + corners_0[ci]
			var a1: Vector3 = origin + dir_v * z1 + corners_0[ci]
			# Slightly fray last bay tips for realistic combat shear
			if is_last and tip_hot:
				a1 += right_v * (0.04 * width * (1.0 if (ci % 2 == 0) else -1.0)) + up_v * (0.03 * height * (1.0 if ci < 2 else -1.0))
			_add_beveled_strut(st, a0, a1, chord_t, c_now)
			var cj: int = (ci + 1) % 4
			var b0: Vector3 = origin + dir_v * z0 + corners_0[cj]
			var b1: Vector3 = origin + dir_v * z1 + corners_0[cj]
			_add_beveled_strut(st, a0, b0, brace_t, col)
			if (bi + ci) % 2 == 0:
				_add_beveled_strut(st, a0, b1, brace_t * 0.85, c_now)
			else:
				_add_beveled_strut(st, b0, a1, brace_t * 0.85, c_now)


static func _add_circular_beveled_nozzle(st: SurfaceTool, xf: Transform3D, r_outer: float, r_inner: float, length: float, segs: int, col_ext: Color, col_int: Color, sheared: bool = false) -> void:
	# >= 24-segment beveled circular thruster housing / deck conduit collar (with interior baffle lip).
	var s_cnt: int = maxi(24, segs)
	var prof: Array = [
		[r_outer * 1.12, -length * 0.50, col_ext],
		[r_outer * 1.04, -length * 0.36, col_ext],
		[r_outer * 1.00, length * 0.34, col_ext],
		[r_outer * 0.92, length * 0.50, Color(0.75 if sheared else 0.0, 0.45, 0.92, 0.85)],
		[r_inner * 1.04, length * 0.48, Color(0.60 if sheared else 0.0, 0.55, 0.82, 0.80)],
		[r_inner, length * 0.20, col_int],
		[r_inner * 0.88, -length * 0.42, col_int],
	]
	var rings: Array = []
	var ring_cols: Array[Color] = []
	for pi in range(prof.size()):
		var p_arr: Array = prof[pi] as Array
		var rad: float = float(p_arr[0])
		var yy: float = float(p_arr[1])
		ring_cols.append(p_arr[2] as Color)
		var ring: Array[Vector3] = []
		for i in range(s_cnt):
			var ang: float = float(i) * TAU / float(s_cnt)
			var y_mod: float = yy
			if sheared and yy > 0.0:
				# Sheared ragged thruster rim on damaged engine housing
				var cut_k: float = smoothstep(0.15, 0.85, sin(ang + 0.6))
				y_mod -= cut_k * length * 0.46 + 0.06 * length * sin(ang * 7.0)
			ring.append(xf * Vector3(cos(ang) * rad, y_mod, sin(ang) * rad))
		rings.append(ring)

	for pi in range(prof.size() - 1):
		var r0: Array = rings[pi] as Array
		var r1: Array = rings[pi + 1] as Array
		var c0: Color = ring_cols[pi]
		for i in range(s_cnt):
			var nxt: int = (i + 1) % s_cnt
			_add_quad_col(st, r0[i] as Vector3, r0[nxt] as Vector3, r1[nxt] as Vector3, r1[i] as Vector3, c0)

	# Recessed turbine stator disc cap inside nozzle (faces +Y out the bore)
	var back_ring: Array = rings[prof.size() - 1] as Array
	var back_ctr: Vector3 = xf * Vector3(0.0, -length * 0.44, 0.0)
	for i in range(s_cnt):
		var nxt: int = (i + 1) % s_cnt
		_add_tri_col(st, back_ctr, back_ring[i] as Vector3, back_ring[nxt] as Vector3, col_int, col_int, col_int)


# ---------------------------------------------------------------------------
# 5A Mesh Builders: AAA Subsystem Hull Breach Crater
# ---------------------------------------------------------------------------

static func _build_breach_collar_mesh() -> ArrayMesh:
	# 32-segment beveled recessed blast crater ring + outer scorched durasteel blast flange
	# + 8 blast-uplifted chamfered armor surround plates + 24-seg ruptured vent manifold collar.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	# Profile: [radius, y, heat_r, soot_g, ao_b, bare_steel_a]
	var prof: Array = [
		[1.20, -0.140, 0.00, 0.88, 0.78, 0.06],
		[1.10, -0.025, 0.00, 0.76, 0.88, 0.22],
		[1.00,  0.045, 0.04, 0.70, 0.96, 0.38],
		[0.92,  0.135, 0.18, 0.66, 1.00, 0.62],
		[0.86,  0.185, 0.76, 0.45, 1.00, 0.88],
		[0.79,  0.095, 0.88, 0.50, 0.82, 0.82],
		[0.72, -0.075, 0.56, 0.78, 0.58, 0.40],
		[0.63, -0.240, 0.38, 0.88, 0.40, 0.22],
		[0.48, -0.355, 0.48, 0.94, 0.28, 0.14],
		[0.32, -0.420, 0.65, 0.96, 0.22, 0.10],
	]
	var rings: Array = []
	var cols: Array[Color] = []
	for pi in range(prof.size()):
		var p: Array = prof[pi] as Array
		var rm: float = float(p[0])
		var ym: float = float(p[1])
		cols.append(Color(float(p[2]), float(p[3]), float(p[4]), float(p[5])))
		var ring: Array[Vector3] = []
		for i in range(segs):
			var ang: float = float(i) * TAU / float(segs)
			var jag_r: float = 1.0 + 0.085 * sin(ang * 5.0 + 0.4) + 0.055 * cos(ang * 9.0 - 1.2) + 0.035 * sin(ang * 13.0)
			var rim_w: float = 1.0 if (pi >= 3 and pi <= 5) else (0.45 if (pi == 2 or pi == 6) else 0.12)
			var teeth_y: float = (0.065 * sin(ang * 7.0 + 0.8) + 0.042 * cos(ang * 11.0 - 0.5) + 0.025 * sin(ang * 15.0)) * rim_w
			var rad: float = rm * (1.0 + (jag_r - 1.0) * (0.45 + 0.55 * rim_w))
			ring.append(Vector3(cos(ang) * rad, ym + teeth_y, sin(ang) * rad))
		rings.append(ring)

	for pi in range(prof.size() - 1):
		var r0: Array = rings[pi] as Array
		var r1: Array = rings[pi + 1] as Array
		var c0: Color = cols[pi]
		var c1: Color = cols[pi + 1]
		for i in range(segs):
			var nxt: int = (i + 1) % segs
			var p00: Vector3 = r0[i] as Vector3
			var p10: Vector3 = r0[nxt] as Vector3
			var p01: Vector3 = r1[i] as Vector3
			var p11: Vector3 = r1[nxt] as Vector3
			_add_tri_col(st, p00, p10, p11, c0, c0, c1)
			_add_tri_col(st, p00, p11, p01, c0, c1, c1)

	# Deep recessed bulkhead floor perimeter cap
	var pit_r: Array = rings[prof.size() - 1] as Array
	var pit_ctr := Vector3(0.0, -0.44, 0.0)
	var pit_c := Color(0.75, 0.96, 0.20, 0.10)
	for i in range(segs):
		var nxt: int = (i + 1) % segs
		_add_tri_col(st, pit_ctr, pit_r[i] as Vector3, pit_r[nxt] as Vector3, pit_c, pit_c, pit_c)

	# 8 blast-buckled beveled outer durasteel flange armor plates framing the crater
	for fi in range(8):
		var ang: float = float(fi) * TAU / 8.0 + 0.18
		var dist: float = 0.96 + 0.04 * sin(float(fi) * 2.3)
		var tilt_out: float = 0.14 + 0.10 * absf(sin(float(fi) * 1.9))
		var b := Basis(Vector3.UP, -ang + PI * 0.5) * Basis(Vector3.RIGHT, -tilt_out)
		var pos := Vector3(cos(ang) * dist, -0.01 + 0.025 * cos(float(fi) * 2.1), sin(ang) * dist)
		var sz := Vector3(0.42 + 0.06 * sin(float(fi) * 3.1), 0.070, 0.30)
		_add_beveled_slab(st, Transform3D(b, pos), sz, 0.020, Color(0.02, 0.78, 0.86, 0.28), Color(0.14, 0.60, 0.94, 0.72))

	# 24-segment ruptured pressurized plasma/coolant manifold nozzle inside the pit
	var vent_b := Basis.from_euler(Vector3(0.14, 0.45, -0.10))
	_add_circular_beveled_nozzle(
		st, Transform3D(vent_b, Vector3(0.10, -0.20, -0.08)),
		0.22, 0.15, 0.34, 24,
		Color(0.24, 0.62, 0.82, 0.72), Color(0.55, 0.88, 0.38, 0.35), true
	)

	st.generate_normals()
	return st.commit()


static func _build_breach_ribs_and_girders_mesh() -> ArrayMesh:
	# 8 bent/twisted interior structural I-beam girders jutting organically from crater walls,
	# 6 curled jagged outer armor petal plates, and 4 fractured sub-deck cross-beams spanning pit.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	# 8 bent exposed structural I-beam deck ribs jutting upward & inward/outward
	var ibeam_prof: Array[Vector2] = _make_ibeam_profile(0.095, 0.115, 0.022, 0.026)
	for ri in range(8):
		var ang: float = float(ri) * TAU / 8.0 + 0.24 * sin(float(ri) * 2.1)
		var rad_dir := Vector3(cos(ang), 0.0, sin(ang))
		var tan_dir := Vector3(-sin(ang), 0.0, cos(ang))
		var twist: float = 0.22 * sin(float(ri) * 3.7)
		var curl_out: float = (0.32 if (ri % 2 == 0) else -0.22) + 0.08 * cos(float(ri) * 2.9)
		var h_top: float = 0.34 + 0.16 * absf(sin(float(ri) * 1.7 + 0.4))
		var p0: Vector3 = rad_dir * 0.74 + Vector3(0.0, -0.28, 0.0)
		var p1: Vector3 = rad_dir * (0.72 + curl_out * 0.18) + tan_dir * (twist * 0.25) + Vector3(0.0, -0.02, 0.0)
		var p2: Vector3 = rad_dir * (0.68 + curl_out * 0.55) + tan_dir * (twist * 0.65) + Vector3(0.0, h_top * 0.58, 0.0)
		var p3: Vector3 = rad_dir * (0.64 + curl_out * 0.95) + tan_dir * twist + Vector3(0.0, h_top, 0.0)
		var seg_cols: Array[Color] = [
			Color(0.14, 0.84, 0.45, 0.52),
			Color(0.18, 0.74, 0.72, 0.76),
			Color(0.36, 0.60, 0.86, 0.88),
			Color(0.84, 0.35, 0.96, 0.95),
		]
		_add_extruded_profile_beam(st, [p0, p1, p2, p3], rad_dir, ibeam_prof, seg_cols)

	# 6 curled sheared outer armor deck petals peeled back around crater lip
	for pi in range(6):
		var ang: float = float(pi) * TAU / 6.0 + 0.52
		var dir_o := Vector3(cos(ang), 0.0, sin(ang))
		var tan_o := Vector3(-sin(ang), 0.0, cos(ang))
		var lift: float = 0.26 + 0.10 * sin(float(pi) * 2.4)
		var flare: float = 0.20 + 0.08 * cos(float(pi) * 3.1)
		var w_b: float = 0.24 + 0.04 * sin(float(pi) * 1.8)
		var w_t: float = 0.10 + 0.03 * cos(float(pi) * 2.6)
		var th: float = 0.044
		var base_c: Vector3 = dir_o * 0.82 + Vector3(0.0, 0.04, 0.0)
		var mid_c: Vector3 = dir_o * (0.85 + flare * 0.45) + Vector3(0.0, lift * 0.56, 0.0)
		var tip_c: Vector3 = dir_o * (0.88 + flare) + tan_o * (0.05 * sin(float(pi) * 4.2)) + Vector3(0.0, lift, 0.0)
		var b_in: Vector3 = -dir_o * th
		var c_base := Color(0.04, 0.78, 0.82, 0.36)
		var c_mid := Color(0.16, 0.66, 0.92, 0.70)
		var c_tip := Color(0.82, 0.38, 0.98, 0.92)
		var b0: Vector3 = base_c - tan_o * w_b
		var b1: Vector3 = base_c + tan_o * w_b
		var m0: Vector3 = mid_c - tan_o * (w_b * 0.74)
		var m1: Vector3 = mid_c + tan_o * (w_b * 0.74)
		var t0: Vector3 = tip_c - tan_o * w_t
		var t1: Vector3 = tip_c + tan_o * w_t
		# Outer & inner armored faces + beveled side thickness + sheared hot top lip
		_add_quad_col(st, b0, b1, m1, m0, c_base)
		_add_quad_col(st, m0, m1, t1, t0, c_mid)
		_add_quad_col(st, b1 + b_in, b0 + b_in, m0 + b_in, m1 + b_in, c_mid)
		_add_quad_col(st, m1 + b_in, m0 + b_in, t0 + b_in * 0.7, t1 + b_in * 0.7, c_tip)
		_add_quad_col(st, b0 + b_in, b0, m0, m0 + b_in, c_mid)
		_add_quad_col(st, m0 + b_in, m0, t0, t0 + b_in * 0.7, c_tip)
		_add_quad_col(st, b1, b1 + b_in, m1 + b_in, m1, c_mid)
		_add_quad_col(st, m1, m1 + b_in, t1 + b_in * 0.7, t1, c_tip)
		_add_quad_col(st, t0, t1, t1 + b_in * 0.7, t0 + b_in * 0.7, c_tip)

	# 4 fractured sub-deck cross-girders spanning partially over the glowing magma pit (silhouette depth!)
	var cross_specs: Array = [
		[Vector3(-0.66, -0.10, -0.18), Vector3(0.42, -0.16, 0.14)],
		[Vector3(-0.32, -0.14, 0.58), Vector3(0.56, -0.06, -0.34)],
		[Vector3(0.62, -0.12, 0.24), Vector3(-0.18, -0.22, -0.44)],
		[Vector3(-0.54, -0.04, 0.30), Vector3(0.08, -0.09, 0.12)],
	]
	for cs in cross_specs:
		var ca: Vector3 = cs[0] as Vector3
		var cb: Vector3 = cs[1] as Vector3
		_add_beveled_strut(st, ca, cb, 0.062, Color(0.52, 0.76, 0.56, 0.82))

	st.generate_normals()
	return st.commit()


static func _build_molten_basin_mesh(segs: int, max_r: float, y_center: float, y_edge: float) -> ArrayMesh:
	# Multi-ring sculpted concave buckled molten crust basin (32 segments, displaced fractured slabs).
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var s_cnt: int = maxi(24, segs)
	var rings_n: int = 5
	var rings: Array = []
	var uvs: Array = []
	for ri in range(rings_n + 1):
		var frac: float = float(ri) / float(rings_n)
		var rad: float = max_r * frac
		var base_y: float = lerpf(y_center, y_edge, frac * frac)
		var r_pts: Array[Vector3] = []
		var r_uvs: Array[Vector2] = []
		for i in range(s_cnt):
			var ang: float = float(i) * TAU / float(s_cnt)
			var cx: float = cos(ang)
			var sz: float = sin(ang)
			var buckle: float = (0.032 * sin(ang * 5.0 + frac * 4.2) + 0.022 * cos(ang * 9.0 - frac * 6.0)) * (1.0 - frac * 0.4)
			r_pts.append(Vector3(cx * rad, base_y + buckle, sz * rad))
			r_uvs.append(Vector2(0.5 + cx * frac * 0.5, 0.5 + sz * frac * 0.5))
		rings.append(r_pts)
		uvs.append(r_uvs)

	for ri in range(rings_n):
		var r0: Array = rings[ri] as Array
		var r1: Array = rings[ri + 1] as Array
		var u0: Array = uvs[ri] as Array
		var u1: Array = uvs[ri + 1] as Array
		for i in range(s_cnt):
			var nxt: int = (i + 1) % s_cnt
			st.set_uv(u0[i] as Vector2); st.add_vertex(r0[i] as Vector3)
			st.set_uv(u1[i] as Vector2); st.add_vertex(r1[i] as Vector3)
			st.set_uv(u1[nxt] as Vector2); st.add_vertex(r1[nxt] as Vector3)
			st.set_uv(u0[i] as Vector2); st.add_vertex(r0[i] as Vector3)
			st.set_uv(u1[nxt] as Vector2); st.add_vertex(r1[nxt] as Vector3)
			st.set_uv(u0[nxt] as Vector2); st.add_vertex(r0[nxt] as Vector3)

	st.generate_normals()
	return st.commit()


static func _build_vent_jet_cone_mesh(segs: int, r_base: float, r_top: float, height: float, with_fins: bool) -> ArrayMesh:
	# 24-segment curved supersonic vent plume shell + optional internal volume fins.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var s_cnt: int = maxi(24, segs)
	var rows: int = 8
	var rings: Array = []
	for ri in range(rows + 1):
		var v: float = float(ri) / float(rows)
		# Mild supersonic bell expansion curve (pinches slightly at first Mach node then fans out)
		var pinch: float = 1.0 - 0.14 * sin(v * PI * 3.0) * (1.0 - v)
		var rad: float = lerpf(r_base, r_top, pow(v, 0.78)) * pinch
		var yy: float = v * height
		var ring: Array[Vector3] = []
		for i in range(s_cnt):
			var ang: float = float(i) * TAU / float(s_cnt)
			ring.append(Vector3(cos(ang) * rad, yy, sin(ang) * rad))
		rings.append(ring)

	for ri in range(rows):
		var r0: Array = rings[ri] as Array
		var r1: Array = rings[ri + 1] as Array
		var v0: float = float(ri) / float(rows)
		var v1: float = float(ri + 1) / float(rows)
		for i in range(s_cnt):
			var nxt: int = (i + 1) % s_cnt
			var u0: float = float(i) / float(s_cnt)
			var u1: float = float(i + 1) / float(s_cnt)
			st.set_uv(Vector2(u0, v0)); st.add_vertex(r0[i] as Vector3)
			st.set_uv(Vector2(u1, v0)); st.add_vertex(r0[nxt] as Vector3)
			st.set_uv(Vector2(u1, v1)); st.add_vertex(r1[nxt] as Vector3)
			st.set_uv(Vector2(u0, v0)); st.add_vertex(r0[i] as Vector3)
			st.set_uv(Vector2(u1, v1)); st.add_vertex(r1[nxt] as Vector3)
			st.set_uv(Vector2(u0, v1)); st.add_vertex(r1[i] as Vector3)

	if with_fins:
		# 3 internal radial volume blades so plume retains crisp density from all angles
		for fi in range(3):
			var ang: float = float(fi) * PI / 3.0
			var ax := Vector3(cos(ang), 0.0, sin(ang))
			for ri in range(rows):
				var v0: float = float(ri) / float(rows)
				var v1: float = float(ri + 1) / float(rows)
				var rad0: float = lerpf(r_base, r_top, pow(v0, 0.78)) * 0.78
				var rad1: float = lerpf(r_base, r_top, pow(v1, 0.78)) * 0.78
				var p00: Vector3 = -ax * rad0 + Vector3(0.0, v0 * height, 0.0)
				var p10: Vector3 = ax * rad0 + Vector3(0.0, v0 * height, 0.0)
				var p01: Vector3 = -ax * rad1 + Vector3(0.0, v1 * height, 0.0)
				var p11: Vector3 = ax * rad1 + Vector3(0.0, v1 * height, 0.0)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(p00)
				st.set_uv(Vector2(0.5, v0)); st.add_vertex(p10)
				st.set_uv(Vector2(0.5, v1)); st.add_vertex(p11)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(p00)
				st.set_uv(Vector2(0.5, v1)); st.add_vertex(p11)
				st.set_uv(Vector2(0.0, v1)); st.add_vertex(p01)

	st.generate_normals()
	return st.commit()


# ---------------------------------------------------------------------------
# 5B Mesh Builders: Monumental Sculpted Multi-Panel Capital Wreck Hulls
# ---------------------------------------------------------------------------

static func _add_jagged_molten_wall(st: SurfaceTool, center: Vector3, right_v: Vector3, up_v: Vector3, out_n: Vector3, w: float, h: float, cols_n: int = 8, rows_n: int = 5) -> void:
	# Displaced jagged torn bulkhead cross-section wall for glowing molten capital breakup faces.
	var grid: Array = []
	for ry in range(rows_n + 1):
		var v: float = float(ry) / float(rows_n)
		var row: Array[Vector3] = []
		for cx in range(cols_n + 1):
			var u: float = float(cx) / float(cols_n)
			var px: float = (u - 0.5) * w
			var py: float = (v - 0.5) * h
			var jag: float = (0.08 * sin(u * 14.0 + v * 7.0) + 0.05 * cos(v * 11.0 - u * 9.0)) * minf(w, h)
			row.append(center + right_v * px + up_v * py + out_n * jag)
		grid.append(row)
	for ry in range(rows_n):
		var r0: Array = grid[ry] as Array
		var r1: Array = grid[ry + 1] as Array
		var v0: float = float(ry) / float(rows_n)
		var v1: float = float(ry + 1) / float(rows_n)
		for cx in range(cols_n):
			var u0: float = float(cx) / float(cols_n)
			var u1: float = float(cx + 1) / float(cols_n)
			var p00: Vector3 = r0[cx] as Vector3
			var p10: Vector3 = r0[cx + 1] as Vector3
			var p01: Vector3 = r1[cx] as Vector3
			var p11: Vector3 = r1[cx + 1] as Vector3
			st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)
			st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)


static func _build_wreck_bow_wedge_pack() -> Dictionary:
	# Segment 0: Iconic sheared Star Destroyer / Warship triangular prow wedge with
	# terraced dorsal armor decks, recessed brim trench, ripped-open molten aft bulkhead,
	# and protruding exposed Warren-truss spine girders + bent hull ribs!
	var st_hull := SurfaceTool.new(); st_hull.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_truss := SurfaceTool.new(); st_truss.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_molt := SurfaceTool.new(); st_molt.begin(Mesh.PRIMITIVE_TRIANGLES)

	var c_arm := Color(0.0, 0.34, 0.92, 0.20)
	var c_edge := Color(0.08, 0.42, 0.98, 0.72)
	var c_hot_edge := Color(0.76, 0.56, 0.92, 0.85)
	var c_truss := Color(0.18, 0.62, 0.74, 0.82)

	# 4 stepped converging beveled wedge hull armor decks (aft Z = -0.45 -> pointed bow Z = +0.58)
	var tiers: Array = [
		[Vector3(0.0, -0.05, 0.02), Vector3(0.78, 0.14, 0.82), 0.028, 0.0, 0.0],
		[Vector3(0.0,  0.07, -0.08), Vector3(0.54, 0.11, 0.62), 0.024, 0.0, 0.0],
		[Vector3(0.0,  0.16, -0.18), Vector3(0.32, 0.09, 0.40), 0.020, 0.0, 0.0],
		[Vector3(0.0, -0.14, -0.06), Vector3(0.60, 0.10, 0.68), 0.022, 0.0, 0.0],
	]
	for ti in range(tiers.size()):
		var t: Array = tiers[ti] as Array
		var pos: Vector3 = t[0] as Vector3
		var sz: Vector3 = t[1] as Vector3
		var bev: float = float(t[2])
		# Tapered starboard & port angled prow plates forming crisp arrowhead wedge silhouette
		for sgn in [-1.0, 1.0]:
			var ang_y: float = sgn * 0.34
			var b := Basis(Vector3.UP, ang_y) * Basis(Vector3.FORWARD, -sgn * 0.09)
			var p_side := pos + Vector3(sgn * sz.x * 0.24, 0.0, 0.06)
			_add_beveled_slab(st_hull, Transform3D(b, p_side), Vector3(sz.x * 0.54, sz.y, sz.z * 0.96), bev, c_arm, c_edge)
		# Central keel spine armor slab
		_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, pos + Vector3(0.0, 0.015, 0.04)), Vector3(sz.x * 0.38, sz.y * 1.08, sz.z), bev, c_arm, c_edge)

	# Forward dorsal sensor trench greeble modules & blast-torn side armor flaps
	for gi in range(5):
		var gz: float = -0.26 + float(gi) * 0.14
		var gw: float = lerpf(0.24, 0.08, float(gi) / 4.0)
		_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, Vector3(0.0, 0.205 - float(gi) * 0.022, gz)), Vector3(gw, 0.048, 0.10), 0.012, Color(0.0, 0.45, 0.90, 0.35), c_edge)

	# Peeled sheared aft rim armor plates framing the molten cross-section break
	for pi in range(6):
		var fx: float = lerpf(-0.42, 0.42, float(pi) / 5.0)
		var fy: float = 0.12 if (pi % 2 == 0) else -0.10
		var b_p := Basis.from_euler(Vector3(0.22 if fy > 0.0 else -0.26, fx * 0.35, sin(float(pi) * 2.1) * 0.18))
		_add_beveled_slab(st_hull, Transform3D(b_p, Vector3(fx, fy, -0.44)), Vector3(0.18, 0.042, 0.24), 0.010, Color(0.42, 0.62, 0.85, 0.55), c_hot_edge)

	# Exposed multi-bay interior Warren-truss spine girders protruding from torn aft bulkhead!
	_add_warren_truss_section(st_truss, Vector3(0.0, 0.02, -0.40), Vector3(0.0, 0.0, -1.0), Vector3.RIGHT, Vector3.UP, 0.52, 0.22, 0.16, 4, c_truss, true)
	_add_warren_truss_section(st_truss, Vector3(-0.28, -0.04, -0.38), Vector3(-0.14, 0.05, -0.98).normalized(), Vector3.RIGHT, Vector3.UP, 0.38, 0.12, 0.10, 3, c_truss, true)
	_add_warren_truss_section(st_truss, Vector3(0.29, -0.02, -0.36), Vector3(0.16, -0.06, -0.98).normalized(), Vector3.RIGHT, Vector3.UP, 0.34, 0.12, 0.10, 3, c_truss, true)

	# Bent exposed I-beams jutting out of the sheared aft decks
	var ib_p: Array[Vector2] = _make_ibeam_profile(0.046, 0.056, 0.011, 0.012)
	for bi in range(4):
		var bx: float = lerpf(-0.36, 0.36, float(bi) / 3.0)
		var by: float = 0.08 if (bi % 2 == 0) else -0.09
		var pts: Array[Vector3] = [
			Vector3(bx, by, -0.36),
			Vector3(bx * 1.06, by + 0.02, -0.54),
			Vector3(bx * 1.18, by + (0.09 if by > 0.0 else -0.08), -0.74),
		]
		_add_extruded_profile_beam(st_truss, pts, Vector3.UP, ib_p, [c_truss, Color(0.55, 0.45, 0.85, 0.90), Color(0.95, 0.24, 1.0, 0.98)])

	# Molten sheared aft bulkhead wall
	_add_jagged_molten_wall(st_molt, Vector3(0.0, 0.0, -0.42), Vector3.LEFT, Vector3.UP, Vector3.FORWARD, 0.84, 0.30, 9, 5)

	st_hull.generate_normals()
	st_truss.generate_normals()
	st_molt.generate_normals()
	return {
		"hull": st_hull.commit(),
		"truss": st_truss.commit(),
		"molten": st_molt.commit(),
		"vent_pos": Vector3(-0.14, 0.06, -0.44),
		"vent_dir": Vector3(-0.22, 0.35, -0.91).normalized(),
	}


static func _build_wreck_midship_deck_pack() -> Dictionary:
	# Segment 1: Fractured midship armored deck & superstructure block with
	# ripped-open reactor bay, 24-segment shattered turret/conduit ring,
	# protruding bilateral trusses, and glowing dual sheared bulkhead walls!
	var st_hull := SurfaceTool.new(); st_hull.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_truss := SurfaceTool.new(); st_truss.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_molt := SurfaceTool.new(); st_molt.begin(Mesh.PRIMITIVE_TRIANGLES)

	var c_arm := Color(0.0, 0.38, 0.92, 0.22)
	var c_edge := Color(0.10, 0.44, 0.98, 0.74)
	var c_hot := Color(0.80, 0.50, 0.94, 0.88)
	var c_truss := Color(0.22, 0.64, 0.74, 0.84)

	# Heavy main armored hull deck slab + port/starboard sloped flank armor wings
	_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, Vector3(0.0, -0.04, 0.0)), Vector3(0.92, 0.22, 0.66), 0.032, c_arm, c_edge)
	for sgn in [-1.0, 1.0]:
		var fb := Basis(Vector3.FORWARD, -sgn * 0.16)
		_add_beveled_slab(st_hull, Transform3D(fb, Vector3(sgn * 0.52, -0.02, 0.02)), Vector3(0.32, 0.15, 0.58), 0.024, c_arm, c_edge)
		# Dorsal stepped trench gunwale armor decks
		_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, Vector3(sgn * 0.24, 0.12, -0.04)), Vector3(0.26, 0.10, 0.52), 0.020, c_arm, c_edge)

	# Ruptured command terrace / sensor bunker block + 24-segment shattered circular deck ring
	_add_beveled_slab(st_hull, Transform3D(Basis(Vector3.UP, 0.06), Vector3(-0.08, 0.22, -0.06)), Vector3(0.42, 0.12, 0.34), 0.022, Color(0.04, 0.42, 0.92, 0.30), c_edge)
	_add_circular_beveled_nozzle(
		st_hull, Transform3D(Basis.from_euler(Vector3(0.10, 0.3, -0.08)), Vector3(0.16, 0.17, 0.08)),
		0.17, 0.115, 0.14, 24,
		c_arm, Color(0.45, 0.80, 0.48, 0.45), true
	)

	# Ventral hangar bay framing ribs
	for hi in range(3):
		var hz: float = -0.20 + float(hi) * 0.20
		_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, Vector3(0.0, -0.18, hz)), Vector3(0.68, 0.06, 0.09), 0.014, Color(0.0, 0.55, 0.80, 0.35), c_edge)

	# Exposed protruding spine trusses on both forward & aft torn faces
	_add_warren_truss_section(st_truss, Vector3(0.06, 0.02, 0.30), Vector3(0.08, 0.04, 0.99).normalized(), Vector3.RIGHT, Vector3.UP, 0.46, 0.20, 0.14, 4, c_truss, true)
	_add_warren_truss_section(st_truss, Vector3(-0.18, -0.04, -0.30), Vector3(-0.10, -0.05, -0.99).normalized(), Vector3.RIGHT, Vector3.UP, 0.44, 0.18, 0.14, 4, c_truss, true)

	# Sheared bent armor deck girders along broken edges
	var ib_p: Array[Vector2] = _make_ibeam_profile(0.048, 0.058, 0.011, 0.013)
	for bi in range(4):
		var sgn_z: float = 1.0 if bi < 2 else -1.0
		var bx: float = -0.30 if (bi % 2 == 0) else 0.32
		_add_extruded_profile_beam(st_truss, [
			Vector3(bx, 0.04, sgn_z * 0.26),
			Vector3(bx * 1.08, 0.08, sgn_z * 0.46),
			Vector3(bx * 1.18, 0.16, sgn_z * 0.64),
		], Vector3.UP, ib_p, [c_truss, c_hot, Color(0.98, 0.20, 1.0, 0.98)])

	# Glowing molten ripped-open reactor bulkhead faces (fore & aft)
	_add_jagged_molten_wall(st_molt, Vector3(0.0, 0.0, 0.33), Vector3.RIGHT, Vector3.UP, Vector3.BACK, 0.86, 0.28, 9, 5)
	_add_jagged_molten_wall(st_molt, Vector3(0.0, -0.02, -0.33), Vector3.LEFT, Vector3.UP, Vector3.FORWARD, 0.82, 0.26, 9, 5)

	st_hull.generate_normals()
	st_truss.generate_normals()
	st_molt.generate_normals()
	return {
		"hull": st_hull.commit(),
		"truss": st_truss.commit(),
		"molten": st_molt.commit(),
		"vent_pos": Vector3(0.16, 0.22, 0.08),
		"vent_dir": Vector3(0.18, 0.96, 0.20).normalized(),
	}


static func _build_wreck_engine_stern_pack() -> Dictionary:
	# Segment 2: Broken aft stern bulkhead & 3-bank 24-segment circular thruster engine housing
	# with beveled armored cowlings, shattered open engine bell, exposed spine truss, and molten prow break!
	var st_hull := SurfaceTool.new(); st_hull.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_truss := SurfaceTool.new(); st_truss.begin(Mesh.PRIMITIVE_TRIANGLES)
	var st_molt := SurfaceTool.new(); st_molt.begin(Mesh.PRIMITIVE_TRIANGLES)

	var c_arm := Color(0.0, 0.40, 0.92, 0.24)
	var c_edge := Color(0.10, 0.46, 0.98, 0.76)
	var c_truss := Color(0.20, 0.66, 0.74, 0.84)

	# Heavy beveled stern engine bulkhead housing + dorsal/ventral cowling armor slabs
	_add_beveled_slab(st_hull, Transform3D(Basis.IDENTITY, Vector3(0.0, 0.0, -0.04)), Vector3(0.96, 0.30, 0.48), 0.036, c_arm, c_edge)
	_add_beveled_slab(st_hull, Transform3D(Basis(Vector3.RIGHT, 0.14), Vector3(0.0, 0.19, 0.04)), Vector3(0.76, 0.09, 0.44), 0.022, c_arm, c_edge)
	_add_beveled_slab(st_hull, Transform3D(Basis(Vector3.RIGHT, -0.14), Vector3(0.0, -0.19, 0.04)), Vector3(0.76, 0.09, 0.44), 0.022, c_arm, c_edge)

	# Side armored engine stabilizer fins
	for sgn in [-1.0, 1.0]:
		var sb := Basis(Vector3.UP, -sgn * 0.18)
		_add_beveled_slab(st_hull, Transform3D(sb, Vector3(sgn * 0.56, 0.0, -0.08)), Vector3(0.24, 0.24, 0.46), 0.024, c_arm, c_edge)

	# 3 monumental 24-segment circular beveled capital thruster bells pointing aft (-Z)
	# (Center & port intact-charred, starboard violently sheared open!)
	var nozzle_b := Basis(Vector3.RIGHT, -PI * 0.5)
	_add_circular_beveled_nozzle(st_hull, Transform3D(nozzle_b, Vector3(0.0, 0.0, -0.34)), 0.19, 0.135, 0.32, 24, c_arm, Color(0.45, 0.85, 0.32, 0.42), false)
	_add_circular_beveled_nozzle(st_hull, Transform3D(nozzle_b, Vector3(-0.34, -0.02, -0.30)), 0.15, 0.105, 0.28, 24, c_arm, Color(0.28, 0.88, 0.36, 0.38), false)
	_add_circular_beveled_nozzle(st_hull, Transform3D(nozzle_b, Vector3(0.34, 0.01, -0.28)), 0.155, 0.108, 0.28, 24, c_arm, Color(0.72, 0.72, 0.45, 0.65), true)

	# Exposed protruding forward reactor spine truss & torn cooling pipes
	_add_warren_truss_section(st_truss, Vector3(0.0, 0.02, 0.18), Vector3(-0.06, 0.04, 0.99).normalized(), Vector3.RIGHT, Vector3.UP, 0.56, 0.24, 0.18, 4, c_truss, true)
	_add_warren_truss_section(st_truss, Vector3(0.32, -0.04, 0.16), Vector3(0.14, -0.08, 0.98).normalized(), Vector3.RIGHT, Vector3.UP, 0.36, 0.12, 0.10, 3, c_truss, true)

	# Glowing molten forward sheared bulkhead wall
	_add_jagged_molten_wall(st_molt, Vector3(0.0, 0.0, 0.21), Vector3.RIGHT, Vector3.UP, Vector3.BACK, 0.90, 0.30, 9, 5)

	st_hull.generate_normals()
	st_truss.generate_normals()
	st_molt.generate_normals()
	return {
		"hull": st_hull.commit(),
		"truss": st_truss.commit(),
		"molten": st_molt.commit(),
		"vent_pos": Vector3(0.34, 0.01, -0.34),
		"vent_dir": Vector3(0.26, 0.14, -0.95).normalized(),
	}


# ---------------------------------------------------------------------------
# 5C Mesh Builders: Sculpted Ground Impact Burn Crater Rim & Slag Debris
# ---------------------------------------------------------------------------

static func _build_ground_crater_rim_mesh() -> ArrayMesh:
	# 32-segment beveled displaced earthen/slag crater berm + vitrified rock & starship debris chunks.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	# Profile: [radius, y, heat_r, char_g, ao_b, slag_a]
	var prof: Array = [
		[1.36, -0.065, 0.00, 0.35, 0.96, 0.05],
		[1.18,  0.032, 0.00, 0.58, 0.98, 0.14],
		[1.00,  0.145, 0.05, 0.72, 1.00, 0.28],
		[0.88,  0.205, 0.18, 0.78, 1.00, 0.46],
		[0.78,  0.140, 0.42, 0.86, 0.88, 0.62],
		[0.66, -0.025, 0.68, 0.92, 0.65, 0.78],
		[0.52, -0.135, 0.85, 0.95, 0.45, 0.86],
		[0.34, -0.175, 0.95, 0.96, 0.32, 0.92],
	]
	var rings: Array = []
	var cols: Array[Color] = []
	for pi in range(prof.size()):
		var p: Array = prof[pi] as Array
		var rm: float = float(p[0])
		var ym: float = float(p[1])
		cols.append(Color(float(p[2]), float(p[3]), float(p[4]), float(p[5])))
		var ring: Array[Vector3] = []
		for i in range(segs):
			var ang: float = float(i) * TAU / float(segs)
			var jag_r: float = 1.0 + 0.09 * sin(ang * 4.0 + 0.5) + 0.06 * cos(ang * 7.0 - 1.1) + 0.035 * sin(ang * 13.0)
			var crest_w: float = 1.0 if (pi >= 2 and pi <= 4) else (0.35 if pi == 1 or pi == 5 else 0.08)
			var h_jit: float = (0.065 * sin(ang * 6.0 + 0.3) + 0.042 * cos(ang * 10.0 - 0.9)) * crest_w
			var rad: float = rm * (1.0 + (jag_r - 1.0) * (0.40 + 0.60 * crest_w))
			ring.append(Vector3(cos(ang) * rad, ym + h_jit, sin(ang) * rad))
		rings.append(ring)

	for pi in range(prof.size() - 1):
		var r0: Array = rings[pi] as Array
		var r1: Array = rings[pi + 1] as Array
		var c0: Color = cols[pi]
		var c1: Color = cols[pi + 1]
		for i in range(segs):
			var nxt: int = (i + 1) % segs
			_add_tri_col(st, r0[i] as Vector3, r0[nxt] as Vector3, r1[nxt] as Vector3, c0, c0, c1)
			_add_tri_col(st, r0[i] as Vector3, r1[nxt] as Vector3, r1[i] as Vector3, c0, c1, c1)

	# 8 beveled vitrified ejecta slag clods & sheared charred fuselage debris slabs along rim & bowl
	for ci in range(8):
		var ang: float = float(ci) * TAU / 8.0 + 0.32 * sin(float(ci) * 2.7)
		var is_plate: bool = (ci % 3 == 0)
		var rad: float = 0.62 if is_plate else (0.86 + 0.16 * sin(float(ci) * 1.9))
		var yy: float = -0.02 if is_plate else (0.12 + 0.04 * cos(float(ci) * 2.4))
		var b := Basis.from_euler(Vector3(
			0.35 * sin(float(ci) * 3.1) + (0.45 if is_plate else 0.0),
			ang + 0.6,
			0.28 * cos(float(ci) * 2.3)
		))
		var sz := Vector3(0.28, 0.055, 0.22) if is_plate else Vector3(0.18 + 0.06 * sin(float(ci) * 2.0), 0.13, 0.16)
		var c_body := Color(0.32 if is_plate else 0.12, 0.88, 0.78, 0.90)
		var c_rim := Color(0.68 if is_plate else 0.24, 0.72, 0.92, 0.95)
		_add_beveled_slab(st, Transform3D(b, Vector3(cos(ang) * rad, yy, sin(ang) * rad)), sz, 0.022, c_body, c_rim)

	st.generate_normals()
	return st.commit()


# ---------------------------------------------------------------------------
# Material Factories
# ---------------------------------------------------------------------------

static func _make_breach_armor_mat(tint: Color, seed_v: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = _sh_breach_armor
	m.set_shader_parameter("base_tint", tint)
	m.set_shader_parameter("uv_scale", 3.6)
	m.set_shader_parameter("heat_level", 1.0)
	m.set_shader_parameter("pulse_seed", seed_v)
	if _tex_hull_albedo != null:
		m.set_shader_parameter("albedo_tex", _tex_hull_albedo)
		m.set_shader_parameter("has_albedo_tex", 1.0)
	if _tex_hull_normal != null:
		m.set_shader_parameter("normal_tex", _tex_hull_normal)
		m.set_shader_parameter("has_normal_tex", 1.0)
	if _tex_hull_roughness != null:
		m.set_shader_parameter("roughness_tex", _tex_hull_roughness)
		m.set_shader_parameter("has_roughness_tex", 1.0)
	return m


static func _make_molten_core_mat(seed_v: float, crack_sc: float, gain_v: float, rad_falloff: float, ember_col: Color) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = _sh_molten_core
	m.set_shader_parameter("cool_factor", 0.0)
	m.set_shader_parameter("seed", seed_v)
	m.set_shader_parameter("crack_scale", crack_sc)
	m.set_shader_parameter("gain", gain_v)
	m.set_shader_parameter("radial_falloff", rad_falloff)
	m.set_shader_parameter("ember_tint", ember_col)
	return m


static func _make_vent_jet_mat(seed_v: float, jet_col: Color, gain_v: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = _sh_vent_jet
	m.set_shader_parameter("seed", seed_v)
	m.set_shader_parameter("jet_col", jet_col)
	m.set_shader_parameter("core_col", Color(0.96, 0.99, 1.0))
	m.set_shader_parameter("gain", gain_v)
	m.set_shader_parameter("intensity", 1.0)
	return m


static func _make_wreck_hull_mat(faction: String, seed_v: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = _sh_wreck_hull
	var f_low: String = faction.to_lower()
	var tint := Color(0.46, 0.50, 0.56)
	if f_low == "alliance" or f_low == "rebel" or f_low == "republic":
		tint = Color(0.54, 0.52, 0.48)
	elif f_low == "cis" or f_low == "separatist":
		tint = Color(0.40, 0.46, 0.54)
	elif f_low == "sith" or f_low == "first_order":
		tint = Color(0.32, 0.34, 0.38)
	m.set_shader_parameter("hull_tint", tint)
	m.set_shader_parameter("uv_scale", 1.8)
	m.set_shader_parameter("seed", seed_v)
	if _tex_hull_albedo != null:
		m.set_shader_parameter("albedo_tex", _tex_hull_albedo)
		m.set_shader_parameter("has_albedo_tex", 1.0)
	if _tex_hull_normal != null:
		m.set_shader_parameter("normal_tex", _tex_hull_normal)
		m.set_shader_parameter("has_normal_tex", 1.0)
	if _tex_hull_roughness != null:
		m.set_shader_parameter("roughness_tex", _tex_hull_roughness)
		m.set_shader_parameter("has_roughness_tex", 1.0)
	if _tex_hull_emissive != null:
		m.set_shader_parameter("emissive_tex", _tex_hull_emissive)
		m.set_shader_parameter("has_emissive_tex", 1.0)
	return m


static func _make_ground_rim_mat(seed_v: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = _sh_crater_rim
	m.set_shader_parameter("cool_factor", 0.0)
	m.set_shader_parameter("seed", seed_v)
	if _tex_terrain_albedo != null:
		m.set_shader_parameter("terrain_albedo_tex", _tex_terrain_albedo)
		m.set_shader_parameter("has_terrain_albedo", 1.0)
	if _tex_terrain_normal != null:
		m.set_shader_parameter("terrain_normal_tex", _tex_terrain_normal)
		m.set_shader_parameter("has_terrain_normal", 1.0)
	return m


static func _build_local_smoke_puffs(parent_n: Node3D, count: int, base_scale: float, ember_col: Color, seed_v: float) -> Array[Dictionary]:
	var puffs: Array[Dictionary] = []
	for si in range(count):
		var smat := ShaderMaterial.new()
		smat.shader = _sh_smoke_billow
		smat.set_shader_parameter("phase", float(si) / float(maxi(1, count)))
		smat.set_shader_parameter("seed", seed_v + float(si) * 2.31)
		smat.set_shader_parameter("opacity", 0.65)
		smat.set_shader_parameter("ember_amt", 0.58)
		smat.set_shader_parameter("ember_col", ember_col)
		var mi := MeshInstance3D.new()
		mi.name = "SmokeBillow_%d" % si
		mi.mesh = _mesh_smoke_quad
		mi.scale = Vector3.ONE * base_scale
		mi.material_override = smat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parent_n.add_child(mi)
		puffs.append({
			"node": mi,
			"mat": smat,
			"offset": float(si) / float(maxi(1, count)),
			"drift_x": _rng.randf_range(-0.35, 0.35),
			"drift_z": _rng.randf_range(-0.35, 0.35),
		})
	return puffs


# ---------------------------------------------------------------------------
# 5A. Persistent AAA Glowing Hull-Breach Craters
# ---------------------------------------------------------------------------

func spawn_subsystem_breach(
	parent_cap: Node3D,
	local_pos: Vector3,
	local_normal: Vector3,
	radius: float,
	space_vfx: Node = null
) -> Node3D:
	if parent_cap == null or not is_instance_valid(parent_cap):
		return null
	_ensure_resources()
	_prune_invalid()

	var is_mob: bool = _is_mobile_mode()
	var cap_limit: int = MAX_BREACHES_MOBILE if is_mob else MAX_BREACHES_DESKTOP
	while _breaches.size() >= cap_limit:
		var old_b: Dictionary = _breaches.pop_front()
		var old_n: Node3D = old_b.get("root", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()

	_spawn_seq += 1
	var r: float = clampf(radius, 2.5, 95.0)
	var seed_v: float = float(_spawn_seq) * 3.17 + _rng.randf_range(0.0, 10.0)
	var yaw_r: float = _rng.randf_range(0.0, TAU)
	var b_orient: Basis = _basis_from_normal(local_normal, yaw_r)

	var root := Node3D.new()
	root.name = "PersistentHullBreach_%d" % _spawn_seq
	root.transform = Transform3D(b_orient, local_pos)
	parent_cap.add_child(root)

	var scaled_grp := Node3D.new()
	scaled_grp.name = "BreachGeometry"
	scaled_grp.scale = Vector3.ONE * r
	root.add_child(scaled_grp)

	# 1) 32-segment beveled recessed blast crater ring + outer scorched blast flange
	var armor_mat := _make_breach_armor_mat(Color(0.24, 0.27, 0.31), seed_v)
	var collar_mi := MeshInstance3D.new()
	collar_mi.name = "BeveledCraterCollar"
	collar_mi.mesh = _mesh_breach_collar
	collar_mi.material_override = armor_mat
	collar_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if is_mob else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	scaled_grp.add_child(collar_mi)

	# 2) 8 bent/twisted interior structural I-beam deck ribs & curled sheared armor petals
	var ribs_mi := MeshInstance3D.new()
	ribs_mi.name = "ShearedRibsAndGirders"
	ribs_mi.mesh = _mesh_breach_ribs
	ribs_mi.material_override = armor_mat
	ribs_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if is_mob else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	scaled_grp.add_child(ribs_mi)

	# 3) Molten incandescent fracture core basin (cooling-ember crust + blazing magma cracks)
	var core_mat := _make_molten_core_mat(seed_v, 5.2, 5.4, 1.0, Color(1.0, 0.46, 0.08))
	var core_mi := MeshInstance3D.new()
	core_mi.name = "MoltenFractureCore"
	core_mi.mesh = _mesh_breach_core_bed
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	scaled_grp.add_child(core_mi)

	# 4) Pressurized venting atmosphere / plasma gas jet (dual 24-seg Mach-ring cones!)
	var vent_root := Node3D.new()
	vent_root.name = "PressurizedGasVentJet"
	vent_root.position = Vector3(0.10, -0.10, -0.08)
	vent_root.rotation = Vector3(0.14, 0.45, -0.10)
	scaled_grp.add_child(vent_root)

	var jet_outer_mat := _make_vent_jet_mat(seed_v, Color(0.38, 0.86, 1.0), 2.8)
	var jet_outer := MeshInstance3D.new()
	jet_outer.name = "VentJetPlumeOuter"
	jet_outer.mesh = _mesh_vent_jet_outer
	jet_outer.material_override = jet_outer_mat
	jet_outer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vent_root.add_child(jet_outer)

	var jet_inner_mat := _make_vent_jet_mat(seed_v + 1.9, Color(0.76, 0.96, 1.0), 4.2)
	var jet_inner := MeshInstance3D.new()
	jet_inner.name = "VentJetCoreInner"
	jet_inner.mesh = _mesh_vent_jet_inner
	jet_inner.material_override = jet_inner_mat
	jet_inner.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vent_root.add_child(jet_inner)

	# 5) Local rising charcoal smoke & ember plume (plus periodic SpaceVFX puffs when near camera)
	var smoke_grp := Node3D.new()
	smoke_grp.name = "LocalSmokePlume"
	root.add_child(smoke_grp)
	var puff_cnt: int = 2 if is_mob else 5
	var local_puffs: Array[Dictionary] = _build_local_smoke_puffs(smoke_grp, puff_cnt, r * 0.68, Color(1.0, 0.42, 0.08), seed_v)

	# Subtle flickering warm fire OmniLight3D on Desktop (zero mobile overhead!)
	var fire_light: OmniLight3D = null
	if not is_mob:
		fire_light = OmniLight3D.new()
		fire_light.name = "BreachFireLight"
		fire_light.position = Vector3(0.0, r * 0.38, 0.0)
		fire_light.light_color = Color(1.0, 0.48, 0.14)
		fire_light.light_energy = clampf(r * 0.55, 4.5, 22.0)
		fire_light.omni_range = clampf(r * 4.5, 18.0, 150.0)
		fire_light.omni_attenuation = 1.65
		fire_light.light_volumetric_fog_energy = 0.0
		fire_light.shadow_enabled = false
		root.add_child(fire_light)

	_breaches.append({
		"root": root,
		"radius": r,
		"age": 0.0,
		"seed": seed_v,
		"space_vfx": space_vfx,
		"smoke_cd": 0.25,
		"armor_mat": armor_mat,
		"core_mat": core_mat,
		"jet_outer_mat": jet_outer_mat,
		"jet_inner_mat": jet_inner_mat,
		"local_puffs": local_puffs,
		"light": fire_light,
		"base_energy": fire_light.light_energy if fire_light != null else 0.0,
	})
	return root


# ---------------------------------------------------------------------------
# 5B. Persistent Drifting Charred Capital Wreck Hulls
# ---------------------------------------------------------------------------

func spawn_capital_wreck(
	world_parent: Node3D,
	world_pos: Vector3,
	world_basis: Basis,
	extent: float,
	faction: String,
	space_vfx: Node = null
) -> Node3D:
	if world_parent == null or not is_instance_valid(world_parent):
		return null
	_ensure_resources()
	_prune_invalid()

	var is_mob: bool = _is_mobile_mode()
	var cap_limit: int = MAX_CAPITAL_WRECKS_MOBILE if is_mob else MAX_CAPITAL_WRECKS_DESKTOP
	while _wrecks.size() >= cap_limit:
		var old_w: Dictionary = _wrecks.pop_front()
		var old_n: Node3D = old_w.get("root", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()

	_spawn_seq += 1
	var ext: float = clampf(extent, 60.0, 2400.0)
	var b_norm: Basis = world_basis.orthonormalized()
	var cluster := Node3D.new()
	cluster.name = "PersistentCapitalWreck_%d" % _spawn_seq
	world_parent.add_child(cluster)
	if cluster.is_inside_tree():
		cluster.global_transform = Transform3D(b_norm, world_pos)
	else:
		cluster.transform = Transform3D(b_norm, world_pos)

	# Mobile spawns 2 monumental segments (bow + stern); Desktop spawns all 3 (bow + midship + stern)
	var seg_indices: Array[int] = [0, 1, 2]
	if is_mob:
		seg_indices = [0, 2]
	var seg_offsets: Array[Vector3] = [
		Vector3(-0.04, 0.03, 0.22),
		Vector3(0.05, -0.02, 0.0),
		Vector3(-0.02, -0.03, -0.23),
	]
	var seg_scales: Array[float] = [0.34, 0.30, 0.28]
	var seg_drift_dirs: Array[Vector3] = [
		Vector3(-0.32, 0.26, 0.91).normalized(),
		Vector3(0.76, -0.52, -0.38).normalized(),
		Vector3(-0.42, -0.30, -0.85).normalized(),
	]

	var seg_records: Array[Dictionary] = []
	for si in seg_indices:
		var pack: Dictionary = _wreck_packs[si % _wreck_packs.size()]
		var s_seed: float = float(_spawn_seq) * 5.13 + float(si) * 7.41
		var seg_sz: float = ext * seg_scales[si] * _rng.randf_range(0.92, 1.12)

		var seg_node := Node3D.new()
		seg_node.name = "WreckSegment_%d" % si
		seg_node.position = seg_offsets[si] * ext
		seg_node.rotation = Vector3(
			_rng.randf_range(-0.14, 0.14),
			_rng.randf_range(-0.16, 0.16),
			_rng.randf_range(-0.18, 0.18)
		)
		cluster.add_child(seg_node)

		var geom := Node3D.new()
		geom.name = "WreckHullGeometry"
		geom.scale = Vector3.ONE * seg_sz
		seg_node.add_child(geom)

		# 1) Multi-layered charred armored warship hull with flickering deck windows
		var hull_mat := _make_wreck_hull_mat(faction, s_seed)
		var hull_mi := MeshInstance3D.new()
		hull_mi.name = "CharredArmorHull"
		hull_mi.mesh = pack["hull"] as ArrayMesh
		hull_mi.material_override = hull_mat
		hull_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		geom.add_child(hull_mi)

		# 2) Exposed structural Warren-truss girders & bent I-beams
		var truss_mat := _make_breach_armor_mat(Color(0.28, 0.30, 0.34), s_seed + 1.1)
		var truss_mi := MeshInstance3D.new()
		truss_mi.name = "ExposedSpineTrusses"
		truss_mi.mesh = pack["truss"] as ArrayMesh
		truss_mi.material_override = truss_mat
		truss_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		geom.add_child(truss_mi)

		# 3) Glowing molten sheared bulkhead cross-section wall
		var molten_mat := _make_molten_core_mat(s_seed + 2.3, 4.4, 5.2, 0.0, Color(1.0, 0.44, 0.08))
		var molten_mi := MeshInstance3D.new()
		molten_mi.name = "MoltenShearedBulkhead"
		molten_mi.mesh = pack["molten"] as ArrayMesh
		molten_mi.material_override = molten_mat
		molten_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		geom.add_child(molten_mi)

		# 4) Escaping pressurized gas jet shooting from ruptured interior conduit
		var vp_local: Vector3 = pack["vent_pos"] as Vector3
		var vd_local: Vector3 = pack["vent_dir"] as Vector3
		var vent_n := Node3D.new()
		vent_n.name = "WreckGasVent"
		vent_n.transform = Transform3D(_basis_from_normal(vd_local, s_seed), vp_local)
		vent_n.scale = Vector3.ONE * 0.24
		geom.add_child(vent_n)
		var vj_mat := _make_vent_jet_mat(s_seed + 3.7, Color(0.46, 0.88, 1.0), 2.5)
		var vj_mi := MeshInstance3D.new()
		vj_mi.mesh = _mesh_vent_jet_outer
		vj_mi.material_override = vj_mat
		vj_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		vent_n.add_child(vj_mi)

		# 5) Local drifting charcoal smoke & ember billows around molten bulkhead
		var smk_root := Node3D.new()
		smk_root.name = "WreckSmokeCloud"
		smk_root.position = vp_local * seg_sz * 0.65
		seg_node.add_child(smk_root)
		var smk_cnt: int = 2 if is_mob else 4
		var local_puffs: Array[Dictionary] = _build_local_smoke_puffs(smk_root, smk_cnt, seg_sz * 0.26, Color(1.0, 0.40, 0.08), s_seed)

		# Subtle warm reactor-bulkhead OmniLight3D on midship/bow wreck on Desktop
		var w_light: OmniLight3D = null
		if not is_mob and (si == 0 or si == 1):
			w_light = OmniLight3D.new()
			w_light.name = "WreckMoltenLight"
			w_light.position = vp_local * seg_sz * 1.1
			w_light.light_color = Color(1.0, 0.44, 0.12)
			w_light.light_energy = clampf(seg_sz * 0.18, 8.0, 32.0)
			w_light.omni_range = clampf(seg_sz * 2.2, 40.0, 260.0)
			w_light.omni_attenuation = 1.5
			w_light.light_volumetric_fog_energy = 0.0
			w_light.shadow_enabled = false
			seg_node.add_child(w_light)

		# Stately zero-G battleship drift (0.6..2.2 m/s) & slow majestic roll (0.02..0.06 rad/s)
		var drift_spd: float = _rng.randf_range(0.65, 2.15)
		var drift_vel: Vector3 = seg_drift_dirs[si] * drift_spd
		var spin_vec := Vector3(
			_rng.randf_range(0.02, 0.055) * (1.0 if _rng.randf() > 0.5 else -1.0),
			_rng.randf_range(0.02, 0.050) * (1.0 if _rng.randf() > 0.5 else -1.0),
			_rng.randf_range(0.025, 0.058) * (1.0 if _rng.randf() > 0.5 else -1.0)
		)

		seg_records.append({
			"node": seg_node,
			"size": seg_sz,
			"drift": drift_vel,
			"spin": spin_vec,
			"seed": s_seed,
			"molten_mat": molten_mat,
			"truss_mat": truss_mat,
			"vent_mat": vj_mat,
			"local_puffs": local_puffs,
			"light": w_light,
			"base_energy": w_light.light_energy if w_light != null else 0.0,
		})

	_wrecks.append({
		"root": cluster,
		"segments": seg_records,
		"extent": ext,
		"age": 0.0,
		"space_vfx": space_vfx,
		"smoke_cd": 0.6,
	})
	return cluster


# ---------------------------------------------------------------------------
# 5C. Persistent Ground Impact Burn Craters
# ---------------------------------------------------------------------------

func spawn_ground_crater(
	world_parent: Node3D,
	world_pos: Vector3,
	world_normal: Vector3,
	radius: float,
	space_vfx: Node = null
) -> Node3D:
	if world_parent == null or not is_instance_valid(world_parent):
		return null
	_ensure_resources()
	_prune_invalid()

	var is_mob: bool = _is_mobile_mode()
	var cap_limit: int = MAX_GROUND_CRATERS_MOBILE if is_mob else MAX_GROUND_CRATERS_DESKTOP
	while _craters.size() >= cap_limit:
		var old_c: Dictionary = _craters.pop_front()
		var old_n: Node3D = old_c.get("root", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		var old_dec: Decal = old_c.get("decal", null) as Decal
		if old_dec != null and is_instance_valid(old_dec):
			old_dec.queue_free()

	_spawn_seq += 1
	var r: float = clampf(radius, 2.5, 48.0)
	var seed_v: float = float(_spawn_seq) * 4.71 + _rng.randf_range(0.0, 12.0)
	var nrm: Vector3 = world_normal.normalized() if world_normal.length_squared() > 0.0001 else Vector3.UP

	# 1) Stamp crisp BF2DecalKit impact_crater scorch decal on terrain (Desktop)
	var dec: Decal = _BF2DecalKit.stamp_scorch(world_parent, world_pos + nrm * 0.25, nrm, r * 1.48, "impact_crater")

	# 2) Sculpted 32-segment beveled charred earth/slag impact rim + cooling ember pit
	var root := Node3D.new()
	root.name = "PersistentGroundCrater_%d" % _spawn_seq
	var yaw_r: float = _rng.randf_range(0.0, TAU)
	var cr_xf := Transform3D(_basis_from_normal(nrm, yaw_r), world_pos)
	world_parent.add_child(root)
	if root.is_inside_tree():
		root.global_transform = cr_xf
	else:
		root.transform = cr_xf

	var geom := Node3D.new()
	geom.name = "CraterGeometry"
	geom.scale = Vector3(r, r * 0.58, r)
	root.add_child(geom)

	var rim_mat := _make_ground_rim_mat(seed_v)
	var rim_mi := MeshInstance3D.new()
	rim_mi.name = "BeveledCraterRim"
	rim_mi.mesh = _mesh_ground_rim
	rim_mi.material_override = rim_mat
	rim_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if is_mob else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	geom.add_child(rim_mi)

	var ember_mat := _make_molten_core_mat(seed_v + 1.5, 6.4, 3.8, 1.0, Color(1.0, 0.38, 0.06))
	var ember_mi := MeshInstance3D.new()
	ember_mi.name = "CoolingEmberBed"
	ember_mi.mesh = _mesh_ground_ember_bed
	ember_mi.material_override = ember_mat
	ember_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	geom.add_child(ember_mi)

	# 3) Periodic rising thin charcoal smoke wisps
	var smk_root := Node3D.new()
	smk_root.name = "CraterSmokeWisps"
	root.add_child(smk_root)
	var wisp_cnt: int = 2 if is_mob else 4
	var local_puffs: Array[Dictionary] = _build_local_smoke_puffs(smk_root, wisp_cnt, r * 0.52, Color(1.0, 0.38, 0.06), seed_v)

	# Subtle glowing ember OmniLight3D on Desktop
	var c_light: OmniLight3D = null
	if not is_mob:
		c_light = OmniLight3D.new()
		c_light.name = "CraterEmberLight"
		c_light.position = Vector3(0.0, r * 0.32, 0.0)
		c_light.light_color = Color(1.0, 0.40, 0.10)
		c_light.light_energy = clampf(r * 0.42, 2.5, 11.0)
		c_light.omni_range = clampf(r * 2.8, 10.0, 56.0)
		c_light.omni_attenuation = 1.75
		c_light.light_volumetric_fog_energy = 0.0
		c_light.shadow_enabled = false
		root.add_child(c_light)

	_craters.append({
		"root": root,
		"decal": dec,
		"radius": r,
		"age": 0.0,
		"seed": seed_v,
		"space_vfx": space_vfx,
		"smoke_cd": 0.45,
		"rim_mat": rim_mat,
		"ember_mat": ember_mat,
		"local_puffs": local_puffs,
		"light": c_light,
		"base_energy": c_light.light_energy if c_light != null else 0.0,
	})
	return root


# ---------------------------------------------------------------------------
# 5D. Clean Lifecycle, Real-Time Simulation & Verification Stats
# ---------------------------------------------------------------------------

func clear_all() -> void:
	for b in _breaches:
		var rn_v: Variant = b.get("root", null)
		if is_instance_valid(rn_v):
			(rn_v as Node3D).queue_free()
	_breaches.clear()

	for w in _wrecks:
		var wn_v: Variant = w.get("root", null)
		if is_instance_valid(wn_v):
			(wn_v as Node3D).queue_free()
	_wrecks.clear()

	for c in _craters:
		var cn_v: Variant = c.get("root", null)
		if is_instance_valid(cn_v):
			(cn_v as Node3D).queue_free()
		var dec_v: Variant = c.get("decal", null)
		if is_instance_valid(dec_v):
			(dec_v as Decal).queue_free()
	_craters.clear()


func _prune_invalid() -> void:
	for i in range(_breaches.size() - 1, -1, -1):
		if not is_instance_valid(_breaches[i].get("root", null)):
			_breaches.remove_at(i)
	for i in range(_wrecks.size() - 1, -1, -1):
		if not is_instance_valid(_wrecks[i].get("root", null)):
			_wrecks.remove_at(i)
	for i in range(_craters.size() - 1, -1, -1):
		if not is_instance_valid(_craters[i].get("root", null)):
			_craters.remove_at(i)


func get_stats() -> Dictionary:
	_prune_invalid()
	return {
		"breaches": _breaches.size(),
		"wrecks": _wrecks.size(),
		"craters": _craters.size(),
	}


func _animate_local_puffs(puffs: Array[Dictionary], age: float, r: float, rise_mult: float, rate: float, peak_op: float, cool_k: float) -> void:
	for pd in puffs:
		var mi_v: Variant = pd.get("node", null)
		if not is_instance_valid(mi_v):
			continue
		var mi: MeshInstance3D = mi_v as MeshInstance3D
		var sm: ShaderMaterial = pd["mat"] as ShaderMaterial
		var ph: float = fposmod(age * rate + float(pd["offset"]), 1.0)
		var rise: float = lerpf(r * 0.14, r * rise_mult, ph)
		var drift_k: float = ph * ph * r * 1.15
		mi.position = Vector3(float(pd["drift_x"]) * drift_k, rise, float(pd["drift_z"]) * drift_k)
		mi.scale = Vector3.ONE * r * lerpf(0.58, 1.85, pow(ph, 0.78))
		sm.set_shader_parameter("phase", ph)
		sm.set_shader_parameter("opacity", sin(ph * PI) * peak_op)
		sm.set_shader_parameter("ember_amt", pow(1.0 - ph, 1.5) * lerpf(0.68, 0.24, cool_k))


func _process(delta: float) -> void:
	if _breaches.is_empty() and _wrecks.is_empty() and _craters.is_empty():
		return
	_time_s += delta
	var is_mob: bool = _is_mobile_mode()
	var cam_pos: Vector3 = _get_active_camera_pos(self)

	# --- 5A. Update Persistent Subsystem Hull Breaches ---
	for i in range(_breaches.size() - 1, -1, -1):
		var b: Dictionary = _breaches[i]
		var rn_v: Variant = b.get("root", null)
		if not is_instance_valid(rn_v):
			_breaches.remove_at(i)
			continue
		var rn: Node3D = rn_v as Node3D
		var age: float = float(b["age"]) + delta
		b["age"] = age
		var r: float = float(b["radius"])
		var sd: float = float(b["seed"])
		var cool_k: float = clampf(age / 140.0, 0.0, 0.55)

		var cmat: ShaderMaterial = b.get("core_mat", null) as ShaderMaterial
		if cmat != null:
			cmat.set_shader_parameter("cool_factor", cool_k)
		var amat: ShaderMaterial = b.get("armor_mat", null) as ShaderMaterial
		if amat != null:
			amat.set_shader_parameter("heat_level", lerpf(1.0, 0.52, cool_k))

		var local_puffs: Array[Dictionary] = b["local_puffs"] as Array[Dictionary]
		_animate_local_puffs(local_puffs, age, r, 3.2, 0.30, 0.68, cool_k)

		var fl_v: Variant = b.get("light", null)
		if is_instance_valid(fl_v):
			var fl: OmniLight3D = fl_v as OmniLight3D
			var flick: float = 0.80 + 0.14 * sin(_time_s * 11.4 + sd) + 0.08 * cos(_time_s * 23.7 + sd * 2.1)
			fl.light_energy = float(b["base_energy"]) * flick * lerpf(1.0, 0.62, cool_k)

		var svfx_v: Variant = b.get("space_vfx", null)
		if is_instance_valid(svfx_v) and rn.is_inside_tree():
			var svfx: Node = svfx_v as Node
			var scd: float = float(b["smoke_cd"]) - delta
			if scd <= 0.0:
				scd = (1.15 if is_mob else 0.42) + _rng.randf_range(0.0, 0.25)
				var wp: Vector3 = rn.global_position
				if wp.distance_squared_to(cam_pos) < BREACH_SMOKE_CAM_DIST * BREACH_SMOKE_CAM_DIST:
					var w_nrm: Vector3 = rn.global_transform.basis.y.normalized()
					if svfx.has_method("spawn_fighter_smoke_puff"):
						svfx.call("spawn_fighter_smoke_puff", wp + w_nrm * (r * 0.32), w_nrm * clampf(r * 0.48, 3.0, 14.0), clampf(r * 0.24, 1.4, 3.6), 2.2, 0.52, Color(1.0, 0.44, 0.08))
					elif svfx.has_method("spawn_smoke_plume"):
						svfx.call("spawn_smoke_plume", wp + w_nrm * (r * 0.28), w_nrm * 6.0, clampf(r * 0.14, 1.0, 3.0), 4.5, 0.45, Color(1.0, 0.44, 0.08))
			b["smoke_cd"] = scd

	# --- 5B. Update Persistent Drifting Capital Wrecks ---
	for i in range(_wrecks.size() - 1, -1, -1):
		var w: Dictionary = _wrecks[i]
		var wn_v: Variant = w.get("root", null)
		if not is_instance_valid(wn_v):
			_wrecks.remove_at(i)
			continue
		var wn: Node3D = wn_v as Node3D
		var age: float = float(w["age"]) + delta
		w["age"] = age
		var cool_k: float = clampf(age / 240.0, 0.0, 0.48)
		var segs: Array[Dictionary] = w["segments"] as Array[Dictionary]
		for seg in segs:
			var sn_v: Variant = seg.get("node", null)
			if not is_instance_valid(sn_v):
				continue
			var sn: Node3D = sn_v as Node3D
			# Stately zero-G drift & slow realistic capital ship tumble
			sn.position += (seg["drift"] as Vector3) * delta
			var sp: Vector3 = seg["spin"] as Vector3
			sn.rotate_object_local(Vector3.RIGHT, sp.x * delta)
			sn.rotate_object_local(Vector3.UP, sp.y * delta)
			sn.rotate_object_local(Vector3.BACK, sp.z * delta)

			var mmat: ShaderMaterial = seg.get("molten_mat", null) as ShaderMaterial
			if mmat != null:
				mmat.set_shader_parameter("cool_factor", cool_k)
			var tmat: ShaderMaterial = seg.get("truss_mat", null) as ShaderMaterial
			if tmat != null:
				tmat.set_shader_parameter("heat_level", lerpf(1.0, 0.58, cool_k))

			var lp: Array[Dictionary] = seg["local_puffs"] as Array[Dictionary]
			_animate_local_puffs(lp, age, float(seg["size"]) * 0.30, 2.4, 0.20, 0.58, cool_k)

			var wl_v: Variant = seg.get("light", null)
			if is_instance_valid(wl_v):
				var wl: OmniLight3D = wl_v as OmniLight3D
				var w_sd: float = float(seg["seed"])
				var w_fl: float = 0.84 + 0.16 * sin(_time_s * 7.2 + w_sd)
				wl.light_energy = float(seg["base_energy"]) * w_fl * lerpf(1.0, 0.65, cool_k)

		var svfx_wv: Variant = w.get("space_vfx", null)
		if is_instance_valid(svfx_wv) and wn.is_inside_tree() and not segs.is_empty():
			var svfx_w: Node = svfx_wv as Node
			var wcd: float = float(w["smoke_cd"]) - delta
			if wcd <= 0.0:
				wcd = (2.6 if is_mob else 1.25) + _rng.randf_range(0.0, 0.65)
				var pick: Dictionary = segs[int(floor(_time_s)) % segs.size()]
				var pnode_v: Variant = pick.get("node", null)
				if is_instance_valid(pnode_v):
					var pnode: Node3D = pnode_v as Node3D
					if pnode.is_inside_tree():
						var pwp: Vector3 = pnode.global_position
						if pwp.distance_squared_to(cam_pos) < WRECK_SMOKE_CAM_DIST * WRECK_SMOKE_CAM_DIST:
							if svfx_w.has_method("spawn_smoke_plume"):
								var p_sc: float = clampf(float(pick["size"]) * 0.025, 1.4, 3.8)
								svfx_w.call("spawn_smoke_plume", pwp, Vector3(_rng.randf_range(-1.5, 1.5), 3.2, _rng.randf_range(-1.5, 1.5)), p_sc, 5.2, 0.44, Color(1.0, 0.42, 0.08))
							elif svfx_w.has_method("spawn_fighter_smoke_puff"):
								svfx_w.call("spawn_fighter_smoke_puff", pwp, Vector3(0.0, 3.0, 0.0), 3.2, 2.4, 0.48, Color(1.0, 0.42, 0.08))
			w["smoke_cd"] = wcd

	# --- 5C. Update Persistent Ground Impact Burn Craters ---
	for i in range(_craters.size() - 1, -1, -1):
		var c: Dictionary = _craters[i]
		var cn_v: Variant = c.get("root", null)
		if not is_instance_valid(cn_v):
			_craters.remove_at(i)
			continue
		var cn: Node3D = cn_v as Node3D
		var age: float = float(c["age"]) + delta
		c["age"] = age
		var r: float = float(c["radius"])
		var sd: float = float(c["seed"])
		var cool_k: float = clampf(age / 95.0, 0.0, 0.68)

		var rmat: ShaderMaterial = c.get("rim_mat", null) as ShaderMaterial
		if rmat != null:
			rmat.set_shader_parameter("cool_factor", cool_k)
		var emat: ShaderMaterial = c.get("ember_mat", null) as ShaderMaterial
		if emat != null:
			emat.set_shader_parameter("cool_factor", cool_k)

		var lp: Array[Dictionary] = c["local_puffs"] as Array[Dictionary]
		_animate_local_puffs(lp, age, r, 3.6, 0.24, lerpf(0.62, 0.34, cool_k), cool_k)

		var cl_v: Variant = c.get("light", null)
		if is_instance_valid(cl_v):
			var cl: OmniLight3D = cl_v as OmniLight3D
			var c_fl: float = 0.82 + 0.18 * sin(_time_s * 9.5 + sd)
			cl.light_energy = float(c["base_energy"]) * c_fl * lerpf(1.0, 0.36, cool_k)

		var svfx_cv: Variant = c.get("space_vfx", null)
		if is_instance_valid(svfx_cv) and cn.is_inside_tree():
			var svfx_c: Node = svfx_cv as Node
			var ccd: float = float(c["smoke_cd"]) - delta
			if ccd <= 0.0:
				ccd = (1.65 if is_mob else 0.62) + _rng.randf_range(0.0, 0.35)
				var cwp: Vector3 = cn.global_position
				if cwp.distance_squared_to(cam_pos) < CRATER_SMOKE_CAM_DIST * CRATER_SMOKE_CAM_DIST:
					var c_up: Vector3 = cn.global_transform.basis.y.normalized()
					if svfx_c.has_method("spawn_fighter_smoke_puff"):
						svfx_c.call("spawn_fighter_smoke_puff", cwp + c_up * (r * 0.22), c_up * clampf(r * 0.42, 2.5, 7.5), clampf(r * 0.24, 1.1, 3.2), 2.6, lerpf(0.50, 0.18, cool_k), Color(1.0, 0.38, 0.06))
			c["smoke_cd"] = ccd
