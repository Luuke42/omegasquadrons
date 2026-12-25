class_name MandaloreBombardment
extends Node3D

# Omega Squadrons v0.16.6 - Mandalore Live Orbital & Atmospheric Bombardment Engine.
# Features:
# - 4 looming orbital Imperial Star Destroyers high in the stormy skybox firing
#   staggered salvos of discrete emerald-green turbolaser bolts down onto the 3,800m Sundari megacity.
# - 12 (9 mobile) real, targetable, shootable, looping & respawning TIE/sa Bombers
#   (AiSquadronShip with custom_flight_controlled = true) sweeping across 3 curved
#   racetrack bombing corridors with realistic curvature-proportional banking.
# - Real gravity-accelerated falling proton/thermobaric bomb salvos triggering a
#   10-slot pre-allocated pool of animated multi-puff camera-facing billboard
#   mushroom explosions with thermal blackbody cooling & soft radial ground shockwaves.
# - Low-lying swirling pale ash mist sheets skimming around the Sundari Megacity perimeter.
# Compatible with Desktop Forward+ and Mobile Vulkan. Strictly 7-bit ASCII.

const GROUND_Y: float = -132.0
const BOMB_DETONATE_Y: float = -130.0
const BOMB_GRAVITY: float = 48.0
const EXPLOSION_POOL_SIZE: int = 10
const EXPLOSION_DURATION: float = 12.0
const SHOCKWAVE_START_T: float = 0.08
const SHOCKWAVE_END_T: float = 5.50
const OMNI_SLOT_COUNT: int = 4
const DESCENT_DURATION: float = 4.6
const SUNDARI_CENTER: Vector3 = Vector3(0.0, -130.0, -1850.0)

const BILLOW_MUSHROOM_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float seed = 0.0;
uniform float age = 0.0;
uniform float heat = 1.0;
uniform float opacity = 1.0;
uniform float rot_angle = 0.0;
uniform float mobile_mode = 0.0;
uniform float puff_kind = 0.0;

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

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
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

float fbm_billow(vec2 p, float is_mob) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	v += a * n2(p);
	p = rot * p * 2.04 + vec2(1.7, -1.3);
	a *= 0.5;
	v += a * n2(p);
	if (is_mob < 0.5) {
		p = rot * p * 2.06 + vec2(-1.2, 2.1);
		a *= 0.5;
		v += a * n2(p);
		p = rot * p * 2.03 + vec2(2.3, 0.8);
		a *= 0.5;
		v += a * n2(p);
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.86) {
		discard;
	}
	float rc = cos(rot_angle);
	float rs = sin(rot_angle);
	vec2 p_n = vec2(p.x * rc - p.y * rs, p.x * rs + p.y * rc);
	vec2 flow = vec2(seed * 2.31 + sin(age * 0.26 + seed) * 0.14, -age * 0.36 + seed * 1.17);
	float n1 = fbm_billow(p_n * 2.65 + flow, mobile_mode);
	float n2_val = fbm_billow(p_n * 4.90 + vec2(n1 * 0.85, -n1 * 0.65) - flow * 1.15 + vec2(3.7, -2.1), mobile_mode);
	// Ridged cellular fissures tearing through boiling volcanic soot crust
	float ridge = 1.0 - abs(n2_val * 2.0 - 1.0);
	float fissure = pow(max(ridge, 0.0), 3.10) * (0.38 + 0.62 * n1);
	float billow_lobe = clamp(0.56 + n1 * 0.66 + (n2_val - 0.5) * 0.42, 0.0, 1.38);

	// Strictly ascending smoothstep bounds hitting 0.0 well before r = 0.85 (zero quad edges!)
	float r_turb = r + (0.5 - n1) * 0.14 + (0.5 - n2_val) * 0.07;
	float radial_base = pow(max(1.0 - smoothstep(0.14, 0.82, r_turb), 0.0), 1.32);
	float outer_guard = 1.0 - smoothstep(0.60, 0.84, r);
	float alpha_raw = clamp(radial_base * billow_lobe * outer_guard * 1.48, 0.0, 1.0);
	float alpha_final = alpha_raw * opacity;
	if (alpha_final < 0.015) {
		discard;
	}

	// Photorealistic Night of a Thousand Tears contrast:
	// Deep dark-charcoal volcanic soot crust wraps outer billowing lobes while incandescent
	// white-orange furnace vents blaze tightly through fissures at the stem and cap underside.
	float inner_mask = 1.0 - smoothstep(0.08, 0.56, r_turb);
	float under_glow = clamp(-p.y * 0.78 + 0.28, 0.0, 1.0) * (1.0 - smoothstep(0.18, 0.72, r));
	float top_cool = clamp(p.y * 0.65 + 0.42, 0.0, 1.0);
	float vent_bias = puff_kind < 0.5 ? 1.05 : (puff_kind > 1.5 ? 0.48 : 0.86);
	float furnace_core = inner_mask * 0.58 + under_glow * (puff_kind > 1.5 ? 0.24 : 0.66) + fissure * 0.96;
	float soot_crust = (1.0 - inner_mask) * 0.62 + top_cool * 0.36;
	float t_local = clamp(heat * vent_bias * furnace_core - soot_crust, 0.0, 1.32);

	vec3 c_soot_dark = vec3(0.05, 0.04, 0.04);
	vec3 c_soot_rim = vec3(0.11, 0.092, 0.085);
	vec3 c_crimson = vec3(0.52, 0.075, 0.015);
	vec3 c_molten = vec3(1.68, 0.46, 0.05);
	vec3 c_plasma = vec3(2.85, 2.24, 1.32);

	vec3 soot = mix(c_soot_dark, c_soot_rim, clamp(n1 * 0.62 + top_cool * 0.22, 0.0, 1.0));
	vec3 col = mix(soot, c_crimson, smoothstep(0.22, 0.44, t_local));
	col = mix(col, c_molten, smoothstep(0.44, 0.68, t_local));
	col = mix(col, c_plasma, smoothstep(0.68, 0.98, t_local));

	// Keep outer charcoal soot brooding & dense (1.0x); push incandescent furnace vents into crisp HDR bloom
	float hdr_gain = 1.0 + smoothstep(0.58, 1.04, t_local) * 1.28;
	ALBEDO = col * hdr_gain;
	ALPHA = clamp(alpha_final, 0.0, 0.96);
}
"""

const SHOCKWAVE_RING_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform float seed = 0.0;
uniform float mobile_mode = 0.0;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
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

float fbm_ring(vec2 p, float px_p, float is_mob) {
	float b1 = 1.0 - smoothstep(0.14, 0.48, px_p);
	float b2 = 1.0 - smoothstep(0.14, 0.48, px_p * 2.15);
	float v = 0.55 * mix(0.5, n2(p), b1);
	v += 0.30 * mix(0.5, n2(p * 2.15 + vec2(2.4, -1.7)), b2);
	if (is_mob < 0.5) {
		float b3 = 1.0 - smoothstep(0.14, 0.48, px_p * 4.35);
		v += 0.15 * mix(0.5, n2(p * 4.35 + vec2(-1.9, 3.1)), b3);
	} else {
		v += 0.15 * 0.5;
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.96) {
		discard;
	}
	float ang = atan(p.y, p.x);
	vec2 np = vec2(cos(ang) * 3.1 + seed, sin(ang) * 3.1 - progress * 2.4) + p * 3.2;
	float px_np = max(length(dFdx(np)), length(dFdy(np)));
	float turb = fbm_ring(np, px_np, mobile_mode);
	float broken = smoothstep(0.24, 0.84, turb);
	float graze_fade = smoothstep(0.02, 0.16, abs(dot(normalize(NORMAL), normalize(VIEW))));
	float ring_center = mix(0.56, 0.74, progress);
	float ring_width = mix(0.20, 0.15, progress);
	float band = exp(-pow((r - ring_center) / ring_width, 2.0));
	float inner_skirt = smoothstep(0.20, 0.58, r) * (1.0 - smoothstep(0.62, 0.90, r)) * 0.36;
	float edge_guard = (1.0 - smoothstep(0.76, 0.95, r)) * smoothstep(0.12, 0.38, r);
	float fade_env = smoothstep(0.0, 0.10, progress) * pow(max(1.0 - clamp(progress, 0.0, 1.0), 0.0), 1.45);
	float dens = (band * (0.35 + 0.95 * broken) + inner_skirt * broken) * edge_guard * fade_env * graze_fade;
	if (dens < 0.012) {
		discard;
	}
	float heat_t = pow(max(1.0 - clamp(progress, 0.0, 1.0), 0.0), 2.1);
	vec3 dust_col = mix(vec3(0.14, 0.11, 0.09), vec3(0.32, 0.24, 0.18), broken);
	vec3 ember_edge = vec3(0.92, 0.38, 0.09);
	vec3 col = mix(dust_col, ember_edge, clamp(heat_t * band * 0.78, 0.0, 0.82));
	float gain = 1.0 + heat_t * band * 0.65;
	ALBEDO = col * gain;
	ALPHA = clamp(dens * 0.42, 0.0, 0.42);
}
"""

const ORBITAL_BOLT_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 bolt_col : source_color = vec3(0.16, 1.0, 0.34);
uniform vec3 core_col : source_color = vec3(0.94, 1.0, 0.94);
uniform float intensity = 8.4;
uniform float fade = 1.0;

varying float v_along;

void vertex() {
	// CapsuleMesh height = 14.0 -> local Y in [-7.0..+7.0], +Y is leading bolt nose
	v_along = clamp((VERTEX.y + 7.0) / 14.0, 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float tail_taper = smoothstep(0.0, 0.36, v_along);
	float nose_soft = 1.0 - smoothstep(0.92, 1.0, v_along);
	float core = pow(ndv, 3.2) * smoothstep(0.16, 0.88, v_along);
	float sheath = pow(ndv, 1.35) * tail_taper * (0.38 + 0.62 * nose_soft);
	float pulse = 0.88 + 0.12 * sin(v_along * 18.0 - TIME * 34.0);
	vec3 col = mix(bolt_col, core_col, clamp(core * 0.92, 0.0, 0.96));
	float w = (sheath * 0.72 + core * 1.48) * pulse * fade;
	ALBEDO = col * w * intensity;
	ALPHA = clamp(sheath * fade, 0.0, 1.0);
}
"""

const SOFT_GLOW_BILLBOARD_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(1.0, 0.98, 0.90);
uniform vec3 halo_col : source_color = vec3(0.24, 1.0, 0.40);
uniform float intensity = 5.5;
uniform float fade = 1.0;
uniform float spike_gain = 0.55;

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
	if (r >= 0.88) {
		discard;
	}
	float core = exp(-r * r * 16.0);
	float halo = exp(-r * r * 4.2) * 0.58;
	float sp_x = exp(-abs(p.y) * 24.0) * exp(-abs(p.x) * 2.8);
	float sp_y = exp(-abs(p.x) * 24.0) * exp(-abs(p.y) * 2.8);
	float edge = 1.0 - smoothstep(0.46, 0.86, r);
	float e = (core * 1.45 + halo + (sp_x + sp_y) * spike_gain) * edge * fade;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, clamp(core * 1.05, 0.0, 0.95));
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const BOMB_CORE_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;

uniform vec3 orb_col : source_color = vec3(0.45, 0.86, 1.0);
uniform vec3 core_col : source_color = vec3(1.0, 0.98, 0.92);
uniform float gain = 8.4;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float rim = pow(ndv, 2.1);
	float hot = pow(ndv, 4.4);
	float pulse = 0.90 + 0.10 * sin(TIME * 32.0);
	vec3 col = mix(orb_col, core_col, hot * 0.92);
	ALBEDO = col * rim * gain * pulse;
	ALPHA = clamp(rim, 0.0, 1.0);
}
"""

const BOMB_TRAIL_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 trail_col : source_color = vec3(0.54, 0.88, 1.0);
uniform vec3 head_col : source_color = vec3(1.0, 0.96, 0.86);
uniform float gain = 5.4;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float f = pow(along, 1.55) * pow(ndv, 1.35) * smoothstep(0.0, 0.08, along) * (1.0 - smoothstep(0.94, 1.0, along));
	vec3 col = mix(trail_col, head_col, pow(along, 2.2) * 0.72);
	ALBEDO = col * f * gain;
	ALPHA = clamp(f, 0.0, 1.0);
}
"""

const ASH_MIST_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float seed = 0.0;
uniform float mist_t = 0.0;
uniform float base_opacity = 0.26;
uniform float mobile_mode = 0.0;
uniform vec3 mist_col_lit : source_color = vec3(0.58, 0.54, 0.50);
uniform vec3 mist_col_body : source_color = vec3(0.36, 0.33, 0.31);

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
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

float fbm_mist(vec2 p, float px_p, float is_mob) {
	float b1 = 1.0 - smoothstep(0.14, 0.48, px_p);
	float b2 = 1.0 - smoothstep(0.14, 0.48, px_p * 2.02);
	float v = 0.54 * mix(0.5, n2(p), b1);
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	p = rot * p * 2.02 + vec2(1.4, -0.9);
	v += 0.30 * mix(0.5, n2(p), b2);
	if (is_mob < 0.5) {
		float b3 = 1.0 - smoothstep(0.14, 0.48, px_p * 4.14);
		p = rot * p * 2.05 + vec2(-1.1, 1.8);
		v += 0.16 * mix(0.5, n2(p), b3);
	} else {
		v += 0.16 * 0.5;
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.88) {
		discard;
	}
	float px_p = max(length(dFdx(p)), length(dFdy(p)));
	vec2 drift = vec2(mist_t * 0.035 + seed * 1.9, -mist_t * 0.022 + seed * 0.7);
	float w1 = fbm_mist(p * 2.1 + drift, px_p * 2.1, mobile_mode);
	float w2 = fbm_mist(p * 3.6 - drift * 0.7 + vec2(2.8, 1.3), px_p * 3.6, mobile_mode);
	float wisp = smoothstep(0.28, 0.82, w1 * 0.68 + w2 * 0.32);
	float radial = pow(max(1.0 - smoothstep(0.14, 0.86, r), 0.0), 1.85);
	float graze_fade = smoothstep(0.02, 0.18, abs(dot(normalize(NORMAL), normalize(VIEW))));
	float alpha = radial * wisp * base_opacity * graze_fade;
	if (alpha < 0.008) {
		discard;
	}
	ALBEDO = mix(mist_col_body, mist_col_lit, clamp(w1 * 0.85, 0.0, 1.0));
	ALPHA = clamp(alpha, 0.0, 0.45);
}
"""

var _battle_scene: Node = null
var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _crash_fx: StarshipCrashFX = null
var _enemy_units: Array = []
var _radar_contacts: Array = []
var _is_mobile: bool = false
var _rng: RandomNumberGenerator = RandomNumberGenerator.new()

var _isd_root: Node3D = null
var _bolt_root: Node3D = null
var _flash_root: Node3D = null
var _bomb_root: Node3D = null
var _explosion_root: Node3D = null
var _mist_root: Node3D = null

var _billow_shader: Shader = null
var _shock_shader: Shader = null
var _orbital_bolt_shader: Shader = null
var _soft_glow_shader: Shader = null
var _bomb_core_shader: Shader = null
var _bomb_trail_shader: Shader = null
var _ash_mist_shader: Shader = null

var _shared_quad_mesh: QuadMesh = null
var _shared_plane_mesh: PlaneMesh = null
var _shared_bolt_outer_mesh: CapsuleMesh = null
var _shared_bolt_core_mesh: CapsuleMesh = null
var _shared_bomb_sphere_mesh: SphereMesh = null
var _shared_bomb_trail_mesh: CylinderMesh = null

var _orbital_isds: Array[Dictionary] = []
var _orbital_bolts: Array[Dictionary] = []
var _orbital_flashes: Array[Dictionary] = []
var _orbital_salvo_queue: Array[Dictionary] = []
var _orbital_fire_cd: float = 0.65
var _orbital_shot_count: int = 0
var _orbital_impact_count: int = 0
var _orbital_rr_idx: int = 0
var _bolt_sfx_cd: float = 0.0

var _routes: Array[Dictionary] = []
var _bomber_entries: Array[Dictionary] = []
var _bomber_units: Array = []

var _bomb_pool: Array[Dictionary] = []
var _explosion_pool: Array[Dictionary] = []
var _mist_mats: Array[ShaderMaterial] = []

var _sim_t: float = 0.0
var _boom_sfx_cd: float = 0.0
var _is_setup: bool = false
var _distant_uniform_cache: Dictionary = {}
var _distant_uniform_cached_shader: Shader = null

func setup(
	battle_scene: Node,
	surface_root: Node3D,
	vfx: SpaceVFX,
	crash_fx: StarshipCrashFX,
	enemy_units: Array,
	radar_contacts: Array,
	is_mobile: bool
) -> void:
	_clear_existing()
	_battle_scene = battle_scene
	_surface_root = surface_root
	_vfx = vfx
	_crash_fx = crash_fx
	_enemy_units = enemy_units
	_radar_contacts = radar_contacts
	_is_mobile = is_mobile
	_rng.seed = 420166
	_sim_t = 0.0
	_boom_sfx_cd = 0.0
	_bolt_sfx_cd = 0.0
	_orbital_shot_count = 0
	_orbital_impact_count = 0
	_orbital_rr_idx = 0
	_orbital_fire_cd = _rng.randf_range(0.55, 0.95)

	name = "MandaloreBombardment"
	position = Vector3.ZERO
	rotation = Vector3.ZERO
	scale = Vector3.ONE

	_init_shared_resources()

	# Use CollisionBaker non-solid token prefixes so VFX/skybox hierarchies are never collision-baked.
	_isd_root = Node3D.new()
	_isd_root.name = "SkyboxOrbitalISDs"
	add_child(_isd_root)

	_bolt_root = Node3D.new()
	_bolt_root.name = "OrbitalTurbolaserBoltPool"
	add_child(_bolt_root)

	_flash_root = Node3D.new()
	_flash_root.name = "OrbitalFlareFlashPool"
	add_child(_flash_root)

	_bomb_root = Node3D.new()
	_bomb_root.name = "FallingBombBoltPool"
	add_child(_bomb_root)

	_explosion_root = Node3D.new()
	_explosion_root.name = "MushroomExplosionPool"
	add_child(_explosion_root)

	_mist_root = Node3D.new()
	_mist_root.name = "AshMistSheets"
	add_child(_mist_root)

	_build_orbital_isds()
	_build_orbital_bolt_pool()
	_build_flight_corridors()
	_build_bomber_squadrons()
	_build_bomb_pool()
	_build_explosion_pool()
	_build_ash_mist_sheets()
	_prewarm_apocalypse()

	_is_setup = true

func _clear_existing() -> void:
	for entry in _bomber_entries:
		var b: AiSquadronShip = entry.get("unit", null) as AiSquadronShip
		if b != null and is_instance_valid(b):
			b.queue_free()
	_bomber_entries.clear()
	_bomber_units.clear()
	_orbital_isds.clear()
	_orbital_bolts.clear()
	_orbital_flashes.clear()
	_orbital_salvo_queue.clear()
	_bomb_pool.clear()
	_explosion_pool.clear()
	_mist_mats.clear()
	_routes.clear()
	for ch in get_children():
		ch.queue_free()
	_isd_root = null
	_bolt_root = null
	_flash_root = null
	_bomb_root = null
	_explosion_root = null
	_mist_root = null
	_is_setup = false

func _init_shared_resources() -> void:
	if _billow_shader == null:
		_billow_shader = Shader.new()
		_billow_shader.code = BILLOW_MUSHROOM_SHADER
	if _shock_shader == null:
		_shock_shader = Shader.new()
		_shock_shader.code = SHOCKWAVE_RING_SHADER
	if _orbital_bolt_shader == null:
		_orbital_bolt_shader = Shader.new()
		_orbital_bolt_shader.code = ORBITAL_BOLT_SHADER
	if _soft_glow_shader == null:
		_soft_glow_shader = Shader.new()
		_soft_glow_shader.code = SOFT_GLOW_BILLBOARD_SHADER
	if _bomb_core_shader == null:
		_bomb_core_shader = Shader.new()
		_bomb_core_shader.code = BOMB_CORE_SHADER
	if _bomb_trail_shader == null:
		_bomb_trail_shader = Shader.new()
		_bomb_trail_shader.code = BOMB_TRAIL_SHADER
	if _ash_mist_shader == null:
		_ash_mist_shader = Shader.new()
		_ash_mist_shader.code = ASH_MIST_SHADER

	if _shared_quad_mesh == null:
		_shared_quad_mesh = QuadMesh.new()
		_shared_quad_mesh.size = Vector2(1.0, 1.0)
	if _shared_plane_mesh == null:
		_shared_plane_mesh = PlaneMesh.new()
		_shared_plane_mesh.size = Vector2(2.0, 2.0)
	if _shared_bolt_outer_mesh == null:
		_shared_bolt_outer_mesh = CapsuleMesh.new()
		_shared_bolt_outer_mesh.radius = 1.0
		_shared_bolt_outer_mesh.height = 14.0
		_shared_bolt_outer_mesh.radial_segments = 24
		_shared_bolt_outer_mesh.rings = 8
	if _shared_bolt_core_mesh == null:
		_shared_bolt_core_mesh = CapsuleMesh.new()
		_shared_bolt_core_mesh.radius = 0.44
		_shared_bolt_core_mesh.height = 13.4
		_shared_bolt_core_mesh.radial_segments = 24
		_shared_bolt_core_mesh.rings = 6
	if _shared_bomb_sphere_mesh == null:
		_shared_bomb_sphere_mesh = SphereMesh.new()
		_shared_bomb_sphere_mesh.radius = 2.6
		_shared_bomb_sphere_mesh.height = 5.2
		_shared_bomb_sphere_mesh.radial_segments = 24
		_shared_bomb_sphere_mesh.rings = 12
	if _shared_bomb_trail_mesh == null:
		_shared_bomb_trail_mesh = CylinderMesh.new()
		_shared_bomb_trail_mesh.top_radius = 1.85
		_shared_bomb_trail_mesh.bottom_radius = 0.22
		_shared_bomb_trail_mesh.height = 32.0
		_shared_bomb_trail_mesh.radial_segments = 24
		_shared_bomb_trail_mesh.cap_top = false
		_shared_bomb_trail_mesh.cap_bottom = false

func _set_distant_param_safe(mat: ShaderMaterial, param_name: String, val: Variant) -> void:
	if mat == null or mat.shader == null:
		return
	if _distant_uniform_cached_shader != mat.shader:
		_distant_uniform_cached_shader = mat.shader
		_distant_uniform_cache.clear()
		var ulist: Array = mat.shader.get_shader_uniform_list()
		for u in ulist:
			if u is Dictionary:
				var uname: String = str((u as Dictionary).get("name", ""))
				if not uname.is_empty():
					_distant_uniform_cache[uname] = true
	if _distant_uniform_cache.has(param_name):
		mat.set_shader_parameter(param_name, val)

func _tint_orbital_isd(node: Node, hull_tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				var mlow: String = mat.resource_name.to_lower() if mat != null else ""
				var is_pure_emissive: bool = false
				var src_std: StandardMaterial3D = null
				if mat is StandardMaterial3D:
					var orig := mat as StandardMaterial3D
					is_pure_emissive = (
						orig.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED
						or (("glow" in mlow) or ("engine" in mlow))
					) and orig.albedo_texture == null
					src_std = orig.duplicate() as StandardMaterial3D
				else:
					src_std = StandardMaterial3D.new()
					src_std.albedo_color = hull_tint
					src_std.roughness = 0.92
					src_std.metallic = 0.14
				if is_pure_emissive:
					var em := StandardMaterial3D.new()
					em.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
					em.albedo_color = Color(0.46, 0.72, 0.88)
					em.emission_enabled = true
					em.emission = Color(0.28, 0.62, 0.84)
					em.emission_energy_multiplier = 1.15
					mi.set_surface_override_material(s, em)
				else:
					src_std.albedo_color = Color(
						src_std.albedo_color.r * hull_tint.r,
						src_std.albedo_color.g * hull_tint.g,
						src_std.albedo_color.b * hull_tint.b,
						src_std.albedo_color.a
					)
					var atmo_mat: ShaderMaterial = CinemaFX.make_distant_atmo_ship_material(
						src_std, Color(0.24, 0.16, 0.14), 0.56, 0.58, 0.54
					)
					_set_distant_param_safe(atmo_mat, "under_bounce_col", Color(1.0, 0.42, 0.12))
					_set_distant_param_safe(atmo_mat, "under_bounce_e", 1.15)
					_set_distant_param_safe(atmo_mat, "win_col", Color(1.0, 0.88, 0.65))
					_set_distant_param_safe(atmo_mat, "win_strength", 0.85)
					mi.set_surface_override_material(s, atmo_mat)
	for ch in node.get_children():
		_tint_orbital_isd(ch, hull_tint)

func _tint_bomber_hull(node: Node, hull_tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					var mlow := sm.resource_name.to_lower()
					if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED or sm.emission_enabled or ("glow" in mlow) or ("engine" in mlow) or ("glass" in mlow) or ("canopy" in mlow):
						continue
					sm.albedo_color = Color(
						sm.albedo_color.r * hull_tint.r,
						sm.albedo_color.g * hull_tint.g,
						sm.albedo_color.b * hull_tint.b,
						sm.albedo_color.a
					)
					sm.roughness = clampf(sm.roughness, 0.48, 0.72)
					sm.metallic = maxf(sm.metallic, 0.42)
					mi.set_surface_override_material(s, sm)
	for ch in node.get_children():
		_tint_bomber_hull(ch, hull_tint)

func _make_glow_billboard(parent: Node3D, node_name: String, local_pos: Vector3, sz: Vector2, core_col: Color, halo_col: Color, intensity: float, spike_gain: float = 0.45) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _soft_glow_shader
	mat.set_shader_parameter("core_col", core_col)
	mat.set_shader_parameter("halo_col", halo_col)
	mat.set_shader_parameter("intensity", intensity)
	mat.set_shader_parameter("fade", 1.0)
	mat.set_shader_parameter("spike_gain", spike_gain)
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = _shared_quad_mesh
	mi.scale = Vector3(sz.x, sz.y, 1.0)
	mi.position = local_pos
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)
	return {"node": mi, "mat": mat}

func _build_orbital_isds() -> void:
	# 4 asymmetric looming Imperial Star Destroyers staggered high & wide above the 3,800m Sundari megacity
	# with zero overlap so they dwarf even the colossal ruined metropolis.
	# isd.glb bow points along +Z; positive rotation_degrees.x pitches nose down toward Sundari.
	var isd_specs: Array = [
		{
			"pos": Vector3(-2680.0, 1540.0, -4080.0),
			"ext": 3050.0,
			"rot": Vector3(11.0, 24.0, -3.5),
			"tint": Color(0.76, 0.78, 0.82),
		},
		{
			"pos": Vector3(-540.0, 1980.0, -5420.0),
			"ext": 2850.0,
			"rot": Vector3(10.0, -12.0, 2.0),
			"tint": Color(0.70, 0.72, 0.76),
		},
		{
			"pos": Vector3(1920.0, 1620.0, -4420.0),
			"ext": 2950.0,
			"rot": Vector3(12.0, -32.0, 4.0),
			"tint": Color(0.74, 0.76, 0.80),
		},
		{
			"pos": Vector3(3920.0, 2040.0, -5720.0),
			"ext": 2480.0,
			"rot": Vector3(9.0, -46.0, -2.5),
			"tint": Color(0.68, 0.70, 0.74),
		},
	]
	var has_isd_glb: bool = ResourceLoader.exists("res://assets/fotg/isd.glb")
	for i in range(isd_specs.size()):
		var sp: Dictionary = isd_specs[i]
		var ipos: Vector3 = sp["pos"] as Vector3
		var iext: float = float(sp["ext"])
		var irot: Vector3 = sp["rot"] as Vector3
		var itint: Color = sp["tint"] as Color

		var holder := Node3D.new()
		holder.name = "SkyboxOrbitalISD_%d" % i
		holder.position = ipos
		holder.rotation_degrees = irot
		_isd_root.add_child(holder)

		if has_isd_glb:
			var isd_mdl := ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", iext, 0.0, false)
			isd_mdl.name = "SkyboxISDHull_%d" % i
			_tint_orbital_isd(isd_mdl, itint)
			CinemaFX._disable_shadow_recursive(isd_mdl)
			holder.add_child(isd_mdl)

		# Subtle atmospheric-toned bridge deck & stern sublight engine glows (zero neon blowout)
		_make_glow_billboard(
			holder,
			"GlowBridge_%d" % i,
			Vector3(0.0, iext * 0.088, -iext * 0.315),
			Vector2(iext * 0.048, iext * 0.015),
			Color(0.74, 0.88, 0.96),
			Color(0.22, 0.56, 0.76),
			1.35,
			0.22
		)
		for ei in range(3):
			var ex: float = float(ei - 1) * iext * 0.068
			_make_glow_billboard(
				holder,
				"GlowEngine_%d_%d" % [i, ei],
				Vector3(ex, -iext * 0.012, -iext * 0.475),
				Vector2(iext * 0.040, iext * 0.040),
				Color(0.76, 0.88, 0.96),
				Color(0.20, 0.54, 0.76),
				1.25,
				0.15
			)

		# 4 ventral turbolaser battery hardpoints along hull underside for staggered salvos
		var muzzle_locals: Array[Vector3] = [
			Vector3(-iext * 0.105, -iext * 0.048, iext * 0.06),
			Vector3(iext * 0.105, -iext * 0.048, iext * 0.06),
			Vector3(-iext * 0.055, -iext * 0.046, iext * 0.21),
			Vector3(iext * 0.055, -iext * 0.046, iext * 0.21),
		]
		_orbital_isds.append({
			"node": holder,
			"pos": ipos,
			"extent": iext,
			"muzzles": muzzle_locals,
		})

func _build_orbital_bolt_pool() -> void:
	# Pre-allocated pool of 16 desktop / 12 mobile discrete emerald-green orbital turbolaser bolts
	# (NO continuous vertical beams!) plus pooled muzzle & ground impact flash billboards.
	var pool_cnt: int = 12 if _is_mobile else 16
	var outer_mat := ShaderMaterial.new()
	outer_mat.shader = _orbital_bolt_shader
	outer_mat.set_shader_parameter("bolt_col", Color(0.16, 1.0, 0.34))
	outer_mat.set_shader_parameter("core_col", Color(0.92, 1.0, 0.94))
	outer_mat.set_shader_parameter("intensity", 8.2)
	outer_mat.set_shader_parameter("fade", 1.0)

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _orbital_bolt_shader
	core_mat.set_shader_parameter("bolt_col", Color(0.64, 1.0, 0.70))
	core_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 0.98))
	core_mat.set_shader_parameter("intensity", 12.4)
	core_mat.set_shader_parameter("fade", 1.0)

	for i in range(pool_cnt):
		var root := Node3D.new()
		root.name = "OrbitalTurbolaserBolt_%d" % i
		root.visible = false
		_bolt_root.add_child(root)

		var outer_mi := MeshInstance3D.new()
		outer_mi.name = "BoltOuter_%d" % i
		outer_mi.mesh = _shared_bolt_outer_mesh
		outer_mi.material_override = outer_mat
		outer_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(outer_mi)

		var core_mi := MeshInstance3D.new()
		core_mi.name = "BoltCore_%d" % i
		core_mi.mesh = _shared_bolt_core_mesh
		core_mi.material_override = core_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(core_mi)

		var trail_g: Dictionary = _make_glow_billboard(
			root,
			"FlareBoltHead_%d" % i,
			Vector3(0.0, 2.8, 0.0),
			Vector2(26.0, 26.0),
			Color(0.96, 1.0, 0.94),
			Color(0.20, 1.0, 0.36),
			6.4,
			0.55
		)

		_orbital_bolts.append({
			"root": root,
			"outer_mi": outer_mi,
			"core_mi": core_mi,
			"head_node": trail_g["node"],
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.DOWN,
			"bolt_len": 70.0,
			"bolt_rad": 4.4,
			"age": 0.0,
			"allow_sfx": true,
		})

	var flash_cnt: int = 6 if _is_mobile else 10
	for fi in range(flash_cnt):
		var fl_g: Dictionary = _make_glow_billboard(
			_flash_root,
			"FlareOrbitalFlash_%d" % fi,
			Vector3.ZERO,
			Vector2(80.0, 80.0),
			Color(0.98, 1.0, 0.90),
			Color(0.28, 1.0, 0.36),
			8.0,
			0.78
		)
		var fnode: Node3D = fl_g["node"] as Node3D
		fnode.visible = false
		_orbital_flashes.append({
			"node": fnode,
			"mat": fl_g["mat"],
			"active": false,
			"age": 0.0,
			"dur": 0.42,
			"sz0": 60.0,
			"sz1": 150.0,
		})

func _orient_bolt_slot(slot: Dictionary) -> void:
	var b_root: Node3D = slot["root"] as Node3D
	var pos: Vector3 = slot["pos"] as Vector3
	var vel: Vector3 = slot["vel"] as Vector3
	var d: Vector3 = vel.normalized()
	if d.length_squared() < 0.0001:
		d = Vector3.DOWN
	var ref_v: Vector3 = Vector3.UP if absf(d.y) < 0.94 else Vector3.RIGHT
	var rt: Vector3 = ref_v.cross(d).normalized()
	var fw: Vector3 = rt.cross(d).normalized()
	var b_len: float = float(slot["bolt_len"])
	var b_rad: float = float(slot["bolt_rad"])
	b_root.transform = Transform3D(Basis(rt, d, fw).orthonormalized(), pos)
	var len_sc: float = b_len / 14.0
	(slot["outer_mi"] as MeshInstance3D).scale = Vector3(b_rad, len_sc, b_rad)
	(slot["core_mi"] as MeshInstance3D).scale = Vector3(b_rad, len_sc, b_rad)
	var head_n: Node3D = slot["head_node"] as Node3D
	head_n.position = Vector3(0.0, b_len * 0.36, 0.0)
	var hsz: float = b_rad * 6.2
	head_n.scale = Vector3(hsz, hsz, 1.0)

func _spawn_orbital_flash(world_pos: Vector3, sz0: float, sz1: float, dur: float, core_c: Color, halo_c: Color, inten: float) -> void:
	if _orbital_flashes.is_empty():
		return
	var chosen: Dictionary = _orbital_flashes[0]
	var max_age: float = -1.0
	for fl in _orbital_flashes:
		if not bool(fl["active"]):
			chosen = fl
			break
		if float(fl["age"]) > max_age:
			max_age = float(fl["age"])
			chosen = fl
	chosen["active"] = true
	chosen["age"] = 0.0
	chosen["dur"] = maxf(0.12, dur)
	chosen["sz0"] = sz0
	chosen["sz1"] = sz1
	var fn: Node3D = chosen["node"] as Node3D
	var fm: ShaderMaterial = chosen["mat"] as ShaderMaterial
	fn.visible = true
	fn.position = world_pos
	fn.scale = Vector3(sz0, sz0, 1.0)
	fm.set_shader_parameter("core_col", core_c)
	fm.set_shader_parameter("halo_col", halo_c)
	fm.set_shader_parameter("intensity", inten)
	fm.set_shader_parameter("fade", 1.0)

func _pick_megacity_target(origin_w: Vector3) -> Vector3:
	var ang: float = _rng.randf_range(0.0, TAU)
	var rad: float = _rng.randf_range(180.0, 1780.0)
	var bias_x: float = clampf(origin_w.x * 0.32, -980.0, 980.0)
	return Vector3(
		clampf(bias_x + cos(ang) * rad * 0.85, -1820.0, 1820.0),
		GROUND_Y,
		clampf(SUNDARI_CENTER.z + sin(ang) * rad * 0.90, -3520.0, -180.0)
	)

func _queue_orbital_salvo(isd_idx: int = -1, allow_sfx: bool = true) -> void:
	if _orbital_isds.is_empty():
		return
	var chosen_isd_idx: int = isd_idx
	if chosen_isd_idx < 0 or chosen_isd_idx >= _orbital_isds.size():
		chosen_isd_idx = _orbital_rr_idx % _orbital_isds.size()
		_orbital_rr_idx += 1
	var isd_d: Dictionary = _orbital_isds[chosen_isd_idx]
	var isd_node: Node3D = isd_d["node"] as Node3D
	if isd_node == null or not is_instance_valid(isd_node):
		return
	var base_target: Vector3 = _pick_megacity_target(isd_node.position)
	var salvo_n: int = _rng.randi_range(3, 4 if _is_mobile else 5)
	var m_start: int = _rng.randi_range(0, 3)
	for si in range(salvo_n):
		var jitter_t := Vector3(_rng.randf_range(-165.0, 165.0), 0.0, _rng.randf_range(-165.0, 165.0))
		var t_pt := Vector3(
			clampf(base_target.x + jitter_t.x, -1850.0, 1850.0),
			GROUND_Y,
			clampf(base_target.z + jitter_t.z, -3560.0, -140.0)
		)
		var delay_s: float = float(si) * _rng.randf_range(0.14, 0.21)
		if si == 0:
			_launch_orbital_bolt(chosen_isd_idx, (m_start + si) % 4, t_pt, 0.0, allow_sfx)
		else:
			_orbital_salvo_queue.append({
				"delay": delay_s,
				"isd_idx": chosen_isd_idx,
				"muzzle_idx": (m_start + si) % 4,
				"target": t_pt,
				"allow_sfx": allow_sfx,
			})

func _launch_orbital_bolt(isd_idx: int, muzzle_idx: int, target_w: Vector3, pre_frac: float = 0.0, allow_sfx: bool = true) -> void:
	if _orbital_isds.is_empty() or _orbital_bolts.is_empty():
		return
	var isd_d: Dictionary = _orbital_isds[isd_idx % _orbital_isds.size()]
	var isd_node: Node3D = isd_d["node"] as Node3D
	if isd_node == null or not is_instance_valid(isd_node):
		return
	var muzzles: Array = isd_d["muzzles"] as Array
	var m_local: Vector3 = muzzles[muzzle_idx % muzzles.size()] as Vector3
	var origin_w: Vector3 = isd_node.transform * m_local

	# Pick an inactive bolt slot, or recycle the oldest active slot cleanly
	var slot: Dictionary = _orbital_bolts[0]
	var best_age: float = -1.0
	for b in _orbital_bolts:
		if not bool(b["active"]):
			slot = b
			break
		if float(b["age"]) > best_age:
			best_age = float(b["age"])
			slot = b

	var dir_v: Vector3 = (target_w - origin_w).normalized()
	var spd: float = _rng.randf_range(820.0, 1050.0)
	var b_len: float = _rng.randf_range(55.0, 85.0)
	var b_rad: float = _rng.randf_range(4.0, 5.2)
	var spawn_pos: Vector3 = origin_w.lerp(target_w, clampf(pre_frac, 0.0, 0.88))
	if spawn_pos.y < GROUND_Y + 45.0:
		spawn_pos.y = GROUND_Y + 45.0

	slot["active"] = true
	slot["pos"] = spawn_pos
	slot["vel"] = dir_v * spd
	slot["bolt_len"] = b_len
	slot["bolt_rad"] = b_rad
	slot["age"] = pre_frac * 2.0
	slot["allow_sfx"] = allow_sfx
	(slot["root"] as Node3D).visible = true
	_orient_bolt_slot(slot)

	_orbital_shot_count += 1

	if pre_frac <= 0.01:
		_spawn_orbital_flash(
			origin_w,
			64.0,
			112.0,
			0.24,
			Color(0.96, 1.0, 0.96),
			Color(0.20, 1.0, 0.36),
			7.4
		)

func _build_flight_corridors() -> void:
	# 3 expanded sweeping oval bombing corridors spanning the 3,800m Sundari megacity & broken arches
	# (radii ~1150-1720m, altitude 260-440m weaving dramatically between/above the ruined skyline!).
	_routes = [
		{
			"center": Vector3(-80.0, 305.0, -1520.0),
			"rx": 1280.0,
			"rz": 1160.0,
			"yaw_rad": deg_to_rad(10.0),
			"alt_amp": 36.0,
			"alt_phase": 0.0,
			"dir": 1.0,
			"speed": 118.0,
			"start_u": 0.21,
		},
		{
			"center": Vector3(-520.0, 380.0, -1960.0),
			"rx": 1540.0,
			"rz": 1460.0,
			"yaw_rad": deg_to_rad(22.0),
			"alt_amp": 42.0,
			"alt_phase": 1.15,
			"dir": 1.0,
			"speed": 112.0,
			"start_u": 0.16,
		},
		{
			"center": Vector3(540.0, 345.0, -1820.0),
			"rx": 1680.0,
			"rz": 1420.0,
			"yaw_rad": deg_to_rad(-24.0),
			"alt_amp": 38.0,
			"alt_phase": 2.35,
			"dir": -1.0,
			"speed": 124.0,
			"start_u": 0.33,
		},
	]
	for r in _routes:
		var rx: float = float(r["rx"])
		var rz: float = float(r["rz"])
		# Ramanujan ellipse perimeter approximation for accurate m/s speed conversion
		var h_term: float = pow((rx - rz) / maxf(1.0, rx + rz), 2.0)
		var perim: float = PI * (rx + rz) * (1.0 + (3.0 * h_term) / (10.0 + sqrt(4.0 - 3.0 * h_term)))
		r["perim"] = maxf(1200.0, perim)

func _sample_corridor(route_idx: int, u_val: float) -> Vector3:
	var r: Dictionary = _routes[route_idx % _routes.size()]
	var ctr: Vector3 = r["center"] as Vector3
	var rx: float = float(r["rx"])
	var rz: float = float(r["rz"])
	var yaw: float = float(r["yaw_rad"])
	var dir_s: float = float(r["dir"])
	var theta: float = fposmod(u_val, 1.0) * TAU * dir_s
	# Slight stadium/racetrack harmonic squaring for long dramatic straight bombing legs over Sundari
	var lx: float = cos(theta) * rx + cos(theta * 3.0) * rx * 0.055
	var lz: float = sin(theta) * rz - sin(theta * 3.0) * rz * 0.045
	var cy: float = cos(yaw)
	var sy: float = sin(yaw)
	var wx: float = ctr.x + lx * cy - lz * sy
	var wz: float = ctr.z + lx * sy + lz * cy
	var wy: float = clampf(ctr.y + sin(theta * 2.0 + float(r["alt_phase"])) * float(r["alt_amp"]), 260.0, 440.0)
	return Vector3(wx, wy, wz)

func _compute_bomber_pose(route_idx: int, u_val: float, form_offset: Vector3, descent_t: float) -> Dictionary:
	var p_now: Vector3 = _sample_corridor(route_idx, u_val)
	var p_next: Vector3 = _sample_corridor(route_idx, u_val + 0.012)
	var p_prev: Vector3 = _sample_corridor(route_idx, u_val - 0.012)

	var path_fwd: Vector3 = (p_next - p_now).normalized()
	if path_fwd.length_squared() < 0.0001:
		path_fwd = Vector3.FORWARD
	var prev_fwd: Vector3 = (p_now - p_prev).normalized()
	if prev_fwd.length_squared() < 0.0001:
		prev_fwd = path_fwd

	var flat_fwd := Vector3(path_fwd.x, 0.0, path_fwd.z)
	if flat_fwd.length_squared() < 0.0001:
		flat_fwd = Vector3.FORWARD
	else:
		flat_fwd = flat_fwd.normalized()
	var path_right: Vector3 = flat_fwd.cross(Vector3.UP).normalized()

	var pos: Vector3 = p_now + path_right * form_offset.x + Vector3.UP * form_offset.y + flat_fwd * form_offset.z
	var fwd: Vector3 = path_fwd
	if descent_t > 0.001:
		var dt_clamped: float = clampf(descent_t, 0.0, 1.0)
		var smooth_e: float = dt_clamped * dt_clamped * (3.0 - 2.0 * dt_clamped)
		pos += Vector3(0.0, 125.0 * smooth_e, 0.0) - flat_fwd * (95.0 * smooth_e)
		# Smoothly nose down while diving from high orbit back onto bombing corridor
		var dive_pitch: float = sin(dt_clamped * PI) * 0.34
		fwd = (path_fwd - Vector3(0.0, dive_pitch, 0.0)).normalized()

	var turn_signed: float = prev_fwd.cross(path_fwd).dot(Vector3.UP)
	var target_bank: float = clampf(-turn_signed * 14.5, -0.72, 0.72)
	return {
		"pos": pos,
		"fwd": fwd,
		"target_bank": target_bank,
	}

func _apply_bomber_transform(bomber: AiSquadronShip, pos: Vector3, fwd: Vector3, bank_rad: float) -> void:
	var n_fwd: Vector3 = fwd.normalized()
	if n_fwd.length_squared() < 0.0001:
		n_fwd = Vector3.FORWARD
	var ref_up: Vector3 = Vector3.UP if absf(n_fwd.y) < 0.96 else Vector3.RIGHT
	var base_right: Vector3 = n_fwd.cross(ref_up).normalized()
	var base_up: Vector3 = base_right.cross(n_fwd).normalized()
	var banked_up: Vector3 = (base_up * cos(bank_rad) + base_right * sin(bank_rad)).normalized()
	var banked_right: Vector3 = n_fwd.cross(banked_up).normalized()
	var b_basis: Basis = Basis(banked_right, banked_up, -n_fwd).orthonormalized()
	bomber.transform = Transform3D(b_basis, pos)

func _build_bomber_squadrons() -> void:
	# 12 bombers on desktop (3 formations x 4), 9 bombers on mobile (3 formations x 3).
	var per_wing: int = 3 if _is_mobile else 4
	var wing_offsets: Array[Vector3] = [
		Vector3(0.0, 0.0, 0.0),
		Vector3(-56.0, 8.0, -46.0),
		Vector3(56.0, 7.0, -46.0),
		Vector3(110.0, 15.0, -90.0),
	]
	var parent_n: Node3D = _surface_root if (_surface_root != null and is_instance_valid(_surface_root)) else self
	var player_ref: Node3D = null
	if _battle_scene != null and is_instance_valid(_battle_scene) and _battle_scene.get("_player") != null:
		player_ref = _battle_scene.get("_player") as Node3D

	var idx: int = 0
	for route_idx in range(_routes.size()):
		var r: Dictionary = _routes[route_idx]
		var base_u: float = float(r["start_u"])
		var spd: float = float(r["speed"])
		for slot_i in range(per_wing):
			var bomber := AiSquadronShip.new()
			bomber.name = "MandoTIEBomber_%d" % idx
			bomber.custom_flight_controlled = true
			bomber.callsign = "SCIMITAR-%d" % (idx + 1)
			bomber._player_target = player_ref
			parent_n.add_child(bomber)

			bomber.setup("tie_bomber", "empire", SUNDARI_CENTER + Vector3(0.0, 290.0, 0.0), 420.0, float(idx) * 0.52, _vfx)
			# Override stats AFTER setup() so exact Mandalore gameplay tuning applies cleanly
			bomber.custom_flight_controlled = true
			bomber.display_name = "TIE/sa Bomber"
			bomber.hit_radius = 12.5
			bomber.max_hp = 85.0
			bomber.hp = 85.0
			bomber.set_crash_fx(_crash_fx, false, GROUND_Y, false)
			bomber.set_spatial_engine_active(true)
			_tint_bomber_hull(bomber, Color(0.58, 0.62, 0.68))

			if _enemy_units != null and not _enemy_units.has(bomber):
				_enemy_units.append(bomber)
			if _radar_contacts != null:
				_radar_contacts.append({"node": bomber, "team": "enemy"})

			bomber.destroyed.connect(_on_bomber_destroyed)
			# Safe to connect battle_scene._on_ai_destroyed: battle_scene's _bot_respawn_queue
			# only respawns units present in _all_bots (which excludes these bombers), so kills
			# award score/tickets/killfeed with ZERO double-respawn conflict!
			if _battle_scene != null and is_instance_valid(_battle_scene) and _battle_scene.has_method("_on_ai_destroyed"):
				bomber.destroyed.connect(Callable(_battle_scene, "_on_ai_destroyed"))

			var f_off: Vector3 = wing_offsets[slot_i]
			var pose: Dictionary = _compute_bomber_pose(route_idx, base_u, f_off, 0.0)
			var start_p: Vector3 = pose["pos"] as Vector3
			var start_fwd: Vector3 = pose["fwd"] as Vector3
			var start_bank: float = float(pose["target_bank"])
			_apply_bomber_transform(bomber, start_p, start_fwd, start_bank)
			bomber.velocity_world = start_fwd * spd
			bomber._last_pos = start_p

			_bomber_entries.append({
				"unit": bomber,
				"route_idx": route_idx,
				"u": base_u,
				"speed": spd + float(slot_i % 2) * 1.5,
				"form_offset": f_off,
				"bank": start_bank,
				"state": "flying",
				"respawn_timer": 0.0,
				"descent_t": 0.0,
				"drop_cd": _rng.randf_range(0.8, 3.8) + float(slot_i) * 0.65,
				"salvo_left": 0,
				"salvo_cd": 0.0,
			})
			_bomber_units.append(bomber)
			idx += 1

func _on_bomber_destroyed(unit: AiSquadronShip, _by_player: bool) -> void:
	for entry in _bomber_entries:
		if entry["unit"] == unit:
			entry["state"] = "dead"
			entry["respawn_timer"] = _rng.randf_range(9.0, 13.0)
			entry["salvo_left"] = 0
			entry["salvo_cd"] = 0.0
			entry["descent_t"] = 0.0
			return

func _build_bomb_pool() -> void:
	var pool_cnt: int = 16 if _is_mobile else 24
	var core_mat := ShaderMaterial.new()
	core_mat.shader = _bomb_core_shader
	core_mat.set_shader_parameter("orb_col", Color(0.46, 0.86, 1.0))
	core_mat.set_shader_parameter("core_col", Color(1.0, 0.97, 0.86))
	core_mat.set_shader_parameter("gain", 8.6)

	var trail_mat := ShaderMaterial.new()
	trail_mat.shader = _bomb_trail_shader
	trail_mat.set_shader_parameter("trail_col", Color(0.56, 0.88, 1.0))
	trail_mat.set_shader_parameter("head_col", Color(1.0, 0.94, 0.78))
	trail_mat.set_shader_parameter("gain", 5.6)

	for i in range(pool_cnt):
		var root := Node3D.new()
		root.name = "FallingBombBolt_%d" % i
		root.visible = false
		_bomb_root.add_child(root)

		var orb := MeshInstance3D.new()
		orb.name = "BombCore_%d" % i
		orb.mesh = _shared_bomb_sphere_mesh
		orb.material_override = core_mat
		orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(orb)

		_make_glow_billboard(
			root,
			"FlareBombHalo_%d" % i,
			Vector3.ZERO,
			Vector2(13.5, 13.5),
			Color(1.0, 0.98, 0.88),
			Color(0.42, 0.86, 1.0),
			6.2,
			0.65
		)

		var trail := MeshInstance3D.new()
		trail.name = "TrailBombStreak_%d" % i
		trail.mesh = _shared_bomb_trail_mesh
		trail.material_override = trail_mat
		trail.rotation_degrees.x = -90.0
		trail.position = Vector3(0.0, 0.0, 12.0)
		trail.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(trail)

		_bomb_pool.append({
			"root": root,
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.ZERO,
			"age": 0.0,
		})

func _spawn_falling_bomb(start_pos: Vector3, init_vel: Vector3, pre_fall_sec: float = 0.0) -> bool:
	if _bomb_pool.is_empty():
		return false
	var slot: Dictionary = _bomb_pool[0]
	var max_age: float = -1.0
	var found_free: bool = false
	for b in _bomb_pool:
		if not bool(b["active"]):
			slot = b
			found_free = true
			break
		if float(b["age"]) > max_age:
			max_age = float(b["age"])
			slot = b
	if not found_free:
		slot["active"] = false

	var pos: Vector3 = start_pos + init_vel * pre_fall_sec + Vector3(0.0, -0.5 * BOMB_GRAVITY * pre_fall_sec * pre_fall_sec, 0.0)
	var vel: Vector3 = init_vel + Vector3(0.0, -BOMB_GRAVITY * pre_fall_sec, 0.0)
	if pos.y < BOMB_DETONATE_Y + 18.0:
		pos.y = BOMB_DETONATE_Y + 18.0

	slot["active"] = true
	slot["pos"] = pos
	slot["vel"] = vel
	slot["age"] = pre_fall_sec
	var bnode: Node3D = slot["root"] as Node3D
	bnode.visible = true
	_orient_bomb_node(bnode, pos, vel)
	return true

func _orient_bomb_node(bnode: Node3D, pos: Vector3, vel: Vector3) -> void:
	var dir: Vector3 = vel.normalized()
	if dir.length_squared() < 0.0001:
		dir = Vector3.DOWN
	var ref_up: Vector3 = Vector3.FORWARD if absf(dir.y) > 0.94 else Vector3.UP
	var right_v: Vector3 = dir.cross(ref_up).normalized()
	var up_v: Vector3 = right_v.cross(dir).normalized()
	bnode.transform = Transform3D(Basis(right_v, up_v, -dir).orthonormalized(), pos)

func _build_explosion_pool() -> void:
	var stem_cnt: int = 3 if _is_mobile else 4
	var cap_cnt: int = 5 if _is_mobile else 8
	var crown_cnt: int = 2
	var mob_flag: float = 1.0 if _is_mobile else 0.0

	for si in range(EXPLOSION_POOL_SIZE):
		var root := Node3D.new()
		root.name = "MushroomExplosionSlot_%d" % si
		root.visible = false
		_explosion_root.add_child(root)

		var puffs: Array[Dictionary] = []

		# Stem puffs climbing from ground (0m -> 240m)
		for i in range(stem_cnt):
			var h_frac: float = float(i) / float(maxi(1, stem_cnt - 1))
			var puff_d: Dictionary = _create_explosion_puff(
				root,
				"ExplosionStemPuff_%d_%d" % [si, i],
				0,
				h_frac,
				_rng.randf_range(0.0, TAU),
				_rng.randf_range(-0.28, 0.28),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			)
			puffs.append(puff_d)

		# Toroidal cauliflower cap puffs swelling outward (18m -> 98m) & boiling upward (35m -> 265m)
		for i in range(cap_cnt):
			var az: float = float(i) * TAU / float(cap_cnt) + _rng.randf_range(-0.18, 0.18)
			var puff_d: Dictionary = _create_explosion_puff(
				root,
				"ExplosionCapPuff_%d_%d" % [si, i],
				1,
				float(i) / float(cap_cnt),
				az,
				_rng.randf_range(-0.34, 0.34),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			)
			puffs.append(puff_d)

		# Upper crown billowing dome puffs
		for i in range(crown_cnt):
			var az_c: float = float(i) * PI + _rng.randf_range(-0.4, 0.4)
			var puff_d: Dictionary = _create_explosion_puff(
				root,
				"ExplosionCrownPuff_%d_%d" % [si, i],
				2,
				float(i),
				az_c,
				_rng.randf_range(-0.22, 0.22),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			)
			puffs.append(puff_d)

		# Initial blinding white-gold flash billboard (0.0..0.85s)
		var flash_g: Dictionary = _make_glow_billboard(
			root,
			"FlareDetonationCore_%d" % si,
			Vector3(0.0, 34.0, 0.0),
			Vector2(145.0, 145.0),
			Color(1.0, 0.99, 0.92),
			Color(1.0, 0.68, 0.22),
			8.2,
			0.70
		)
		(flash_g["mat"] as ShaderMaterial).render_priority = 4

		# Expanding soft-feathered radial ground shockwave dust ring at y = -131.5m
		var ring_mat := ShaderMaterial.new()
		ring_mat.shader = _shock_shader
		ring_mat.set_shader_parameter("progress", 0.0)
		ring_mat.set_shader_parameter("seed", float(si) * 4.13 + 0.7)
		ring_mat.set_shader_parameter("mobile_mode", mob_flag)

		var ring_mi := MeshInstance3D.new()
		ring_mi.name = "ExplosionShockwaveDust_%d" % si
		ring_mi.mesh = _shared_plane_mesh
		ring_mi.material_override = ring_mat
		ring_mi.position = Vector3(0.0, 0.2 + float(si) * 0.08, 0.0)
		ring_mi.scale = Vector3(12.0, 1.0, 12.0)
		ring_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(ring_mi)

		# Pooled dynamic OmniLight3D only on first 4 slots for crisp lighting + >=75 FPS mobile
		var omni: OmniLight3D = null
		if si < OMNI_SLOT_COUNT:
			omni = OmniLight3D.new()
			omni.name = "ExplosionFlashLight_%d" % si
			omni.light_color = Color(1.0, 0.64, 0.24)
			omni.light_energy = 0.0
			omni.omni_range = 620.0
			omni.light_volumetric_fog_energy = 0.0
			omni.shadow_enabled = false
			omni.position = Vector3(0.0, 58.0, 0.0)
			root.add_child(omni)

		_explosion_pool.append({
			"idx": si,
			"root": root,
			"puffs": puffs,
			"flash_node": flash_g["node"],
			"flash_mat": flash_g["mat"],
			"ring_mi": ring_mi,
			"ring_mat": ring_mat,
			"omni": omni,
			"active": false,
			"age": 0.0,
			"scale": 1.0,
			"base_pos": Vector3.ZERO,
		})

func _create_explosion_puff(
	parent: Node3D,
	puff_name: String,
	kind: int,
	frac: float,
	azimuth: float,
	rot_spd: float,
	seed_val: float,
	mob_flag: float
) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _billow_shader
	mat.render_priority = 1 if kind == 0 else (3 if kind == 1 else 2)
	mat.set_shader_parameter("seed", seed_val)
	mat.set_shader_parameter("age", 0.0)
	mat.set_shader_parameter("heat", 1.0)
	mat.set_shader_parameter("opacity", 1.0)
	mat.set_shader_parameter("rot_angle", _rng.randf_range(0.0, TAU))
	mat.set_shader_parameter("mobile_mode", mob_flag)
	mat.set_shader_parameter("puff_kind", float(kind))

	var mi := MeshInstance3D.new()
	mi.name = puff_name
	mi.mesh = _shared_quad_mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)

	return {
		"node": mi,
		"mat": mat,
		"kind": kind,
		"frac": frac,
		"azimuth": azimuth,
		"rad_mul": _rng.randf_range(0.84, 1.16),
		"y_jitter": _rng.randf_range(-12.0, 14.0),
		"size_mul": _rng.randf_range(0.86, 1.18),
		"rot_init": _rng.randf_range(0.0, TAU),
		"rot_spd": rot_spd,
	}

func _spawn_mushroom_explosion(world_pos: Vector3, scale_mul: float = 1.0, start_age: float = 0.0, allow_sfx: bool = true) -> void:
	if _explosion_pool.is_empty():
		return
	var chosen: Dictionary = {}
	# Prefer an inactive light-equipped slot first, then any inactive slot, else oldest active slot
	for slot in _explosion_pool:
		if not bool(slot["active"]) and slot["omni"] != null:
			chosen = slot
			break
	if chosen.is_empty():
		for slot in _explosion_pool:
			if not bool(slot["active"]):
				chosen = slot
				break
	if chosen.is_empty():
		var oldest_age: float = -1.0
		for slot in _explosion_pool:
			if float(slot["age"]) > oldest_age:
				oldest_age = float(slot["age"])
				chosen = slot

	chosen["active"] = true
	chosen["age"] = clampf(start_age, 0.0, EXPLOSION_DURATION - 0.1)
	chosen["scale"] = clampf(scale_mul, 0.85, 2.25)
	chosen["base_pos"] = Vector3(world_pos.x, -131.5, world_pos.z)

	var root: Node3D = chosen["root"] as Node3D
	root.position = chosen["base_pos"] as Vector3
	root.visible = true

	_update_explosion_slot(chosen, 0.0)

	if allow_sfx and start_age <= 0.01 and _boom_sfx_cd <= 0.0 and DisplayServer.get_name() != "headless":
		FlightAudio.play_sfx_3d(world_pos, "exp_capital", -2.5, 1300.0)
		_boom_sfx_cd = 0.28

func _update_explosion_slot(slot: Dictionary, dt: float) -> void:
	if not bool(slot["active"]):
		return
	var age: float = float(slot["age"]) + dt
	slot["age"] = age
	var root: Node3D = slot["root"] as Node3D
	var omni: OmniLight3D = slot["omni"] as OmniLight3D

	if age >= EXPLOSION_DURATION:
		slot["active"] = false
		root.visible = false
		if omni != null:
			omni.light_energy = 0.0
		return

	var sc: float = float(slot["scale"])
	var rise_u: float = clampf(age / 7.5, 0.0, 1.0)
	var cap_expand_u: float = clampf(age / 6.5, 0.0, 1.0)
	var drift_u: float = clampf((age - 6.0) / 6.0, 0.0, 1.0)

	# Smooth fade-in (0.0..0.18s) and smooth volcanic ash fade-out (7.2..12.0s)
	var fade_in: float = clampf(age / 0.18, 0.35, 1.0)
	var fade_out_t: float = clampf((age - 7.2) / 4.8, 0.0, 1.0)
	var fade_out: float = 1.0 - (fade_out_t * fade_out_t * (3.0 - 2.0 * fade_out_t))
	var base_op: float = fade_in * fade_out * 0.92

	# Thermal blackbody cooling curve:
	# 0.0..0.6s white-gold flash (1.0..0.92) -> 0.6..6.0s fiery orange-amber (0.92..0.28) -> 6.0..12.0s volcanic ash (0.28..0.04)
	var heat_base: float
	if age < 0.6:
		heat_base = lerpf(1.08, 0.90, age / 0.6)
	elif age < 6.0:
		var m_u: float = (age - 0.6) / 5.4
		heat_base = lerpf(0.90, 0.28, pow(m_u, 0.85))
	else:
		var c_u: float = (age - 6.0) / 6.0
		heat_base = lerpf(0.28, 0.04, pow(c_u, 0.78))

	var cap_y_center: float = lerpf(42.0, 232.0, pow(rise_u, 0.58)) * sc + drift_u * 26.0 * sc
	var cap_ring_r: float = lerpf(16.0, 74.0, pow(cap_expand_u, 0.54)) * sc + drift_u * 18.0 * sc

	var puffs: Array = slot["puffs"] as Array
	for p_var in puffs:
		var p: Dictionary = p_var as Dictionary
		var pnode: MeshInstance3D = p["node"] as MeshInstance3D
		var pmat: ShaderMaterial = p["mat"] as ShaderMaterial
		var kind: int = int(p["kind"])
		var frac: float = float(p["frac"])
		var az: float = float(p["azimuth"]) + age * 0.08
		var r_mul: float = float(p["rad_mul"])
		var y_jit: float = float(p["y_jitter"]) * sc
		var sz_mul: float = float(p["size_mul"])
		var rot_ang: float = float(p["rot_init"]) + age * float(p["rot_spd"])

		var pos_l: Vector3 = Vector3.ZERO
		var sx: float = 40.0
		var sy: float = 40.0
		var puff_heat: float = heat_base
		var puff_op: float = base_op

		if kind == 0:
			# Narrower darker turbulent rising stem trunk (0.35..0.48x cap width, tightly connected)
			var stem_top: float = cap_y_center * 0.90
			var stem_y: float = lerpf(16.0 * sc, stem_top, frac) + y_jit * 0.25
			var sway_r: float = lerpf(2.5, 9.5, frac) * sc * r_mul
			pos_l = Vector3(cos(az) * sway_r, stem_y, sin(az) * sway_r)
			var stem_w: float = lerpf(28.0, 68.0, pow(rise_u, 0.52)) * sc * sz_mul
			sx = stem_w * 0.94
			sy = stem_w * 1.28
			puff_heat = clampf(heat_base * (0.94 - frac * 0.16), 0.0, 1.10)
		elif kind == 1:
			# Wide flattened tightly-overlapping cauliflower mushroom cap (scale_x = 1.35 * scale_y)
			var r_here: float = cap_ring_r * r_mul
			var y_here: float = cap_y_center + y_jit * 0.65 + sin(az * 2.0) * 6.0 * sc
			pos_l = Vector3(cos(az) * r_here, y_here, sin(az) * r_here)
			var cap_h: float = lerpf(42.0, 122.0, pow(cap_expand_u, 0.54)) * sc * sz_mul + drift_u * 18.0 * sc
			sx = cap_h * 1.36
			sy = cap_h
			puff_heat = clampf(heat_base * 1.02, 0.0, 1.15)
		else:
			# Wide ash-mantled upper boiling crown crowning the mushroom dome (y = 0.88..1.0 * max_h)
			var cr_r: float = lerpf(8.0, 24.0, pow(cap_expand_u, 0.58)) * sc * r_mul
			var cr_y: float = cap_y_center + lerpf(16.0, 44.0, pow(rise_u, 0.58)) * sc + frac * 12.0 * sc
			pos_l = Vector3(cos(az) * cr_r, cr_y, sin(az) * cr_r)
			var cr_h: float = lerpf(46.0, 128.0, pow(cap_expand_u, 0.56)) * sc * sz_mul + drift_u * 20.0 * sc
			sx = cr_h * 1.34
			sy = cr_h
			puff_heat = clampf(heat_base * 0.84, 0.0, 1.08)
			puff_op = base_op * 0.96

		pnode.position = pos_l
		pnode.scale = Vector3(sx, sy, 1.0)
		pmat.set_shader_parameter("age", age)
		pmat.set_shader_parameter("heat", puff_heat)
		pmat.set_shader_parameter("opacity", puff_op)
		pmat.set_shader_parameter("rot_angle", rot_ang)

	# Initial detonation white-gold sunburst flash (0.0..0.85s)
	var flash_n: Node3D = slot["flash_node"] as Node3D
	var flash_m: ShaderMaterial = slot["flash_mat"] as ShaderMaterial
	if age < 0.85:
		var fu: float = clampf(age / 0.85, 0.0, 1.0)
		flash_n.visible = true
		flash_n.position = Vector3(0.0, lerpf(26.0, 72.0, fu) * sc, 0.0)
		var fsz: float = lerpf(95.0, 230.0, pow(fu, 0.45)) * sc
		flash_n.scale = Vector3(fsz, fsz, 1.0)
		flash_m.set_shader_parameter("fade", pow(1.0 - fu, 1.75))
	else:
		flash_n.visible = false

	# Ground shockwave dust ring (0.08..5.50s, r = 12m -> 235m)
	var ring_mi: MeshInstance3D = slot["ring_mi"] as MeshInstance3D
	var ring_mat: ShaderMaterial = slot["ring_mat"] as ShaderMaterial
	if age >= SHOCKWAVE_START_T and age <= SHOCKWAVE_END_T:
		var rp: float = clampf((age - SHOCKWAVE_START_T) / (SHOCKWAVE_END_T - SHOCKWAVE_START_T), 0.0, 1.0)
		ring_mi.visible = true
		var rr: float = lerpf(12.0, 235.0, pow(rp, 0.62)) * sc
		ring_mi.scale = Vector3(rr, 1.0, rr)
		ring_mat.set_shader_parameter("progress", rp)
	else:
		ring_mi.visible = false

	# Pooled dynamic OmniLight3D flashing bright warm gold (energy 65 -> 0 over 3.5s)
	if omni != null:
		if age < 3.5:
			var lu: float = clampf(age / 3.5, 0.0, 1.0)
			omni.light_energy = 65.0 * pow(1.0 - lu, 2.0) * sc
			omni.position = Vector3(0.0, lerpf(36.0, 145.0, lu) * sc, 0.0)
		else:
			omni.light_energy = 0.0

func _build_ash_mist_sheets() -> void:
	# 3D Raymarched Ember-Lit Fusion Ash-Storm Volume around Sundari ruins (replaces flat horizontal PlaneMesh sheets!)
	var ash_vol := CinemaFX.build_volumetric_weather_volume(
		"MandaloreVolumetricAshStorm",
		Vector3(0.0, -32.0, -1450.0),
		Vector3(9200.0, 290.0, 9200.0),
		{
			"top_col": Color(0.56, 0.36, 0.26),
			"mid_col": Color(0.32, 0.18, 0.14),
			"shadow_col": Color(0.09, 0.07, 0.08),
			"sun_tint": Color(1.0, 0.48, 0.16),
			"haze_col": Color(0.42, 0.18, 0.09),
			"sun_dir": Vector3(-0.35, 0.22, -0.91),
			"opacity": 0.56,
			"coverage": 0.64,
			"density_mult": 0.0026,
			"storm_darkening": 0.28,
			"sandstorm_strength": 1.0,
			"near_fade_start": 95.0,
			"near_fade_end": 260.0,
			"hero_clear_pos": Vector3(0.0, 40.0, -1600.0),
			"hero_clear_radius": 320.0,
			"hero_clear_strength": 0.35,
			"spawn_clear_pos": Vector3(0.0, 95.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 36.0,
			"godray_strength": 0.26,
			"seed_offset": Vector2(73.0, -19.0),
		}
	)
	_mist_root.add_child(ash_vol)

func _prewarm_apocalypse() -> void:
	# 1. Start 4 staggered live mushroom explosions across the 3,800m Sundari megacity flanks & interior
	#    while keeping the front breach canyon, Hero Meridian Arch, and all 4 orbital ISDs crystal clear!
	_spawn_mushroom_explosion(Vector3(-880.0, -131.5, -1080.0), 1.55, 1.6, false)
	_spawn_mushroom_explosion(Vector3(960.0, -131.5, -1240.0), 1.68, 3.8, false)
	_spawn_mushroom_explosion(Vector3(-760.0, -131.5, -2420.0), 1.85, 6.4, false)
	_spawn_mushroom_explosion(Vector3(640.0, -131.5, -2180.0), 1.62, 2.4, false)

	# 2. Pre-launch 8 discrete emerald-green turbolaser bolts staggered in mid-flight across the stormy sky
	#    from all 4 orbital Star Destroyers (NO continuous vertical beams!)
	var pre_bolts: Array = [
		[0, 0, Vector3(-1120.0, GROUND_Y, -1480.0), 0.22],
		[0, 2, Vector3(-940.0, GROUND_Y, -1620.0), 0.58],
		[1, 1, Vector3(-280.0, GROUND_Y, -2140.0), 0.34],
		[1, 3, Vector3(140.0, GROUND_Y, -2380.0), 0.72],
		[2, 0, Vector3(720.0, GROUND_Y, -1540.0), 0.28],
		[2, 2, Vector3(960.0, GROUND_Y, -1760.0), 0.64],
		[3, 1, Vector3(1480.0, GROUND_Y, -2420.0), 0.42],
		[3, 3, Vector3(1180.0, GROUND_Y, -2060.0), 0.78],
	]
	for pb in pre_bolts:
		_launch_orbital_bolt(int(pb[0]), int(pb[1]), pb[2] as Vector3, float(pb[3]), false)

	# 3. Start 3 bombers mid-drop with 3 bombs visibly falling down toward the 3,800m megacity
	var per_wing: int = 3 if _is_mobile else 4
	var pre_falls: Array[float] = [0.65, 1.45, 2.25]
	for wi in range(3):
		var b_idx: int = wi * per_wing
		if b_idx < _bomber_entries.size():
			var entry: Dictionary = _bomber_entries[b_idx]
			var bomber: AiSquadronShip = entry["unit"] as AiSquadronShip
			if bomber != null and is_instance_valid(bomber) and bomber.alive:
				var drop_origin: Vector3 = bomber.position - Vector3(0.0, 5.5, 0.0)
				var drop_vel: Vector3 = bomber.velocity_world * 0.58 + Vector3(0.0, -28.0, 0.0)
				_spawn_falling_bomb(drop_origin, drop_vel, pre_falls[wi])
				entry["salvo_left"] = 1
				entry["salvo_cd"] = 0.42 + float(wi) * 0.25

func update_bombardment(delta: float, paused: bool = false) -> void:
	if not _is_setup or paused:
		return
	var dt: float = clampf(delta, 0.0, 0.05)
	_sim_t += dt
	_boom_sfx_cd = maxf(0.0, _boom_sfx_cd - dt)
	_bolt_sfx_cd = maxf(0.0, _bolt_sfx_cd - dt)

	# 1. Orbital Imperial Star Destroyer staggered discrete emerald turbolaser bolt salvos (3-5 bolts/salvo)
	_orbital_fire_cd -= dt
	if _orbital_fire_cd <= 0.0:
		_orbital_fire_cd = _rng.randf_range(0.75, 1.25) if _is_mobile else _rng.randf_range(0.58, 1.05)
		_queue_orbital_salvo(-1, true)

	var qi: int = _orbital_salvo_queue.size() - 1
	while qi >= 0:
		var qitem: Dictionary = _orbital_salvo_queue[qi]
		qitem["delay"] = float(qitem["delay"]) - dt
		if float(qitem["delay"]) <= 0.0:
			_launch_orbital_bolt(
				int(qitem["isd_idx"]),
				int(qitem["muzzle_idx"]),
				qitem["target"] as Vector3,
				0.0,
				bool(qitem["allow_sfx"])
			)
			_orbital_salvo_queue.remove_at(qi)
		qi -= 1

	for bolt in _orbital_bolts:
		if not bool(bolt["active"]):
			continue
		var vel: Vector3 = bolt["vel"] as Vector3
		var pos: Vector3 = (bolt["pos"] as Vector3) + vel * dt
		bolt["pos"] = pos
		bolt["age"] = float(bolt["age"]) + dt
		if pos.y <= GROUND_Y or float(bolt["age"]) > 9.0:
			bolt["active"] = false
			(bolt["root"] as Node3D).visible = false
			var imp_p := Vector3(pos.x, GROUND_Y + 6.0, pos.z)
			_orbital_impact_count += 1
			_spawn_orbital_flash(
				imp_p,
				78.0,
				172.0,
				0.48,
				Color(1.0, 0.96, 0.72),
				Color(0.34, 1.0, 0.34),
				8.6
			)
			if _vfx != null and is_instance_valid(_vfx):
				_vfx.spawn_explosion(imp_p, _rng.randf_range(2.2, 3.4), Color(0.54, 1.0, 0.36), false)
			var mush_mod: int = 5 if _is_mobile else 4
			if (_orbital_impact_count % mush_mod) == 0:
				_spawn_mushroom_explosion(Vector3(pos.x, GROUND_Y + 0.5, pos.z), _rng.randf_range(1.32, 1.85), 0.0, bool(bolt["allow_sfx"]))
			if bool(bolt["allow_sfx"]) and _bolt_sfx_cd <= 0.0 and DisplayServer.get_name() != "headless":
				FlightAudio.play_sfx_3d(imp_p, "turbolaser", -7.5, 1650.0)
				_bolt_sfx_cd = 0.22
		else:
			_orient_bolt_slot(bolt)

	for fl in _orbital_flashes:
		if not bool(fl["active"]):
			continue
		fl["age"] = float(fl["age"]) + dt
		var dur: float = maxf(0.05, float(fl["dur"]))
		var u: float = float(fl["age"]) / dur
		if u >= 1.0:
			fl["active"] = false
			(fl["node"] as Node3D).visible = false
		else:
			var env: float = pow(1.0 - u, 1.65)
			var sz: float = lerpf(float(fl["sz0"]), float(fl["sz1"]), pow(u, 0.45))
			(fl["node"] as Node3D).scale = Vector3(sz, sz, 1.0)
			(fl["mat"] as ShaderMaterial).set_shader_parameter("fade", env)

	# 2. Looping & respawning TIE/sa Bomber squadrons + bomb salvo drops
	for entry in _bomber_entries:
		var bomber: AiSquadronShip = entry["unit"] as AiSquadronShip
		if bomber == null or not is_instance_valid(bomber):
			continue
		var state: String = str(entry["state"])

		# Detect destruction cleanly even if killed externally before signal
		if state != "dead" and not bomber.alive:
			state = "dead"
			entry["state"] = "dead"
			entry["respawn_timer"] = _rng.randf_range(9.0, 13.0)
			entry["salvo_left"] = 0

		if state == "dead":
			entry["respawn_timer"] = float(entry["respawn_timer"]) - dt
			if float(entry["respawn_timer"]) <= 0.0:
				var r_idx: int = int(entry["route_idx"])
				var r_data: Dictionary = _routes[r_idx]
				var entry_u: float = fposmod(float(r_data["start_u"]) - 0.14 + _rng.randf_range(-0.04, 0.04), 1.0)
				entry["u"] = entry_u
				entry["descent_t"] = 1.0
				entry["state"] = "descending"
				entry["salvo_left"] = 0
				entry["drop_cd"] = _rng.randf_range(2.2, 4.4)
				var f_off: Vector3 = entry["form_offset"] as Vector3
				var entry_pose: Dictionary = _compute_bomber_pose(r_idx, entry_u, f_off, 1.0)
				var entry_pos: Vector3 = entry_pose["pos"] as Vector3
				var entry_fwd: Vector3 = entry_pose["fwd"] as Vector3
				bomber.respawn_at(entry_pos)
				bomber.hp = bomber.max_hp
				_apply_bomber_transform(bomber, entry_pos, entry_fwd, 0.0)
				bomber.velocity_world = entry_fwd * float(entry["speed"])
				bomber._last_pos = entry_pos
				entry["bank"] = 0.0
			continue

		# Advance bomber along its smooth closed curved corridor
		var route_idx: int = int(entry["route_idx"])
		var route_d: Dictionary = _routes[route_idx]
		var spd: float = float(entry["speed"])
		var perim: float = float(route_d["perim"])
		var cur_u: float = fposmod(float(entry["u"]) + (spd * dt) / perim, 1.0)
		entry["u"] = cur_u

		var descent_t: float = float(entry["descent_t"])
		if state == "descending":
			descent_t = maxf(0.0, descent_t - dt / DESCENT_DURATION)
			entry["descent_t"] = descent_t
			if descent_t <= 0.001:
				entry["state"] = "flying"
				state = "flying"

		var pose: Dictionary = _compute_bomber_pose(route_idx, cur_u, entry["form_offset"] as Vector3, descent_t)
		var nxt_pos: Vector3 = pose["pos"] as Vector3
		var nxt_fwd: Vector3 = pose["fwd"] as Vector3
		var tgt_bank: float = float(pose["target_bank"])
		var sm_bank: float = lerpf(float(entry["bank"]), tgt_bank, clampf(dt * 4.5, 0.0, 1.0))
		entry["bank"] = sm_bank
		_apply_bomber_transform(bomber, nxt_pos, nxt_fwd, sm_bank)
		if dt > 0.0001:
			bomber.velocity_world = nxt_fwd * spd

		# Active drop corridor check: alive bombers flying over Sundari release 2-bomb salvos
		if state == "flying" and bomber.alive:
			var salvo_left: int = int(entry["salvo_left"])
			if salvo_left > 0:
				entry["salvo_cd"] = float(entry["salvo_cd"]) - dt
				if float(entry["salvo_cd"]) <= 0.0:
					_drop_bomb_from_bomber(bomber)
					entry["salvo_left"] = salvo_left - 1
					entry["salvo_cd"] = 0.38
			else:
				entry["drop_cd"] = float(entry["drop_cd"]) - dt
				if float(entry["drop_cd"]) <= 0.0 and _is_in_drop_corridor(nxt_pos):
					_drop_bomb_from_bomber(bomber)
					entry["salvo_left"] = 1
					entry["salvo_cd"] = 0.38
					entry["drop_cd"] = _rng.randf_range(5.2, 8.2)

	# 3. Gravity-accelerated falling bombs -> mushroom explosion detonation at y <= -130.0
	for b in _bomb_pool:
		if not bool(b["active"]):
			continue
		var vel: Vector3 = b["vel"] as Vector3
		vel.y -= BOMB_GRAVITY * dt
		var pos: Vector3 = (b["pos"] as Vector3) + vel * dt
		b["vel"] = vel
		b["pos"] = pos
		b["age"] = float(b["age"]) + dt
		var bnode: Node3D = b["root"] as Node3D
		if pos.y <= BOMB_DETONATE_Y:
			b["active"] = false
			bnode.visible = false
			_spawn_mushroom_explosion(Vector3(pos.x, GROUND_Y + 0.5, pos.z), _rng.randf_range(1.42, 1.92), 0.0, true)
		else:
			_orient_bomb_node(bnode, pos, vel)

	# 4. Update all active pooled multi-puff mushroom explosions
	for slot in _explosion_pool:
		if bool(slot["active"]):
			_update_explosion_slot(slot, dt)

	# 5. Update low-lying swirling ash mist sheets
	for mmat in _mist_mats:
		if mmat != null:
			mmat.set_shader_parameter("mist_t", _sim_t)

func _is_in_drop_corridor(pos: Vector3) -> bool:
	var dx: float = pos.x - SUNDARI_CENTER.x
	var dz: float = pos.z - SUNDARI_CENTER.z
	return (dx * dx + dz * dz) <= (1820.0 * 1820.0) and pos.z > -3620.0 and pos.z < -80.0

func _drop_bomb_from_bomber(bomber: AiSquadronShip) -> bool:
	var origin: Vector3 = bomber.position - Vector3(0.0, 5.5, 0.0)
	var drift: Vector3 = bomber.velocity_world * 0.60 + Vector3(_rng.randf_range(-5.5, 5.5), -26.0, _rng.randf_range(-5.5, 5.5))
	return _spawn_falling_bomb(origin, drift, 0.0)

func get_bomber_units() -> Array:
	return _bomber_units

func get_active_explosion_count() -> int:
	var cnt: int = 0
	for slot in _explosion_pool:
		if bool(slot["active"]):
			cnt += 1
	return cnt

func get_orbital_isd_count() -> int:
	return _orbital_isds.size()

func get_orbital_shot_count() -> int:
	return _orbital_shot_count

func force_trigger_bomb_drop() -> int:
	if not _is_setup:
		return 0
	var best_bomber: AiSquadronShip = null
	var best_dist: float = 999999.0
	for entry in _bomber_entries:
		var b: AiSquadronShip = entry["unit"] as AiSquadronShip
		if b == null or not is_instance_valid(b) or not b.alive:
			continue
		var d: float = Vector2(b.position.x - SUNDARI_CENTER.x, b.position.z - SUNDARI_CENTER.z).length()
		if d < best_dist:
			best_dist = d
			best_bomber = b
	if best_bomber != null:
		var dropped: int = 0
		if _drop_bomb_from_bomber(best_bomber):
			dropped += 1
		var second_origin: Vector3 = best_bomber.position - Vector3(0.0, 8.0, 0.0)
		var second_vel: Vector3 = best_bomber.velocity_world * 0.56 + Vector3(_rng.randf_range(-8.0, 8.0), -34.0, _rng.randf_range(-8.0, 8.0))
		if _spawn_falling_bomb(second_origin, second_vel, 0.0):
			dropped += 1
		return maxi(1, dropped)
	# No alive bomber airborne -> spawn a fresh mushroom explosion directly in the Sundari megacity
	var fx: float = _rng.randf_range(-860.0, 860.0)
	var fz: float = SUNDARI_CENTER.z + _rng.randf_range(-780.0, 740.0)
	_spawn_mushroom_explosion(Vector3(fx, GROUND_Y + 0.5, fz), _rng.randf_range(1.45, 1.92), 0.0, true)
	return 1
