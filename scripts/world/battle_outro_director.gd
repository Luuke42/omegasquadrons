class_name BattleOutroDirector
extends Node3D

# Battlefront II: Starfighter Assault style 3-Act cinematic battle outro director.
# Designed for clean plug-in expansion across all 28 Omega Squadrons theaters.
# Implements full 3-Act Republic Victory and Separatist (CIS) Victory outros for Geonosis.
# Strictly 7-bit ASCII. Zero screen-read shaders. Zero FileAccess.file_exists calls.
# Autoload-safe via get_node_or_null("/root/...") for standalone --script compilation.

const SUPPORTED_THEATERS: Array[String] = ["geonosis"]
const OUTRO_DURATION: float = 9.5
const SKIP_MIN_TIME: float = 2.0
const LETTERBOX_IN_DUR: float = 0.35
const LETTERBOX_BAR_FRAC: float = 0.122
const CUT_FLASH_HALF_DUR: float = 0.07

const REP_ACT1_END: float = 3.5
const REP_ACT2_END: float = 6.8
const CIS_ACT1_END: float = 3.3
const CIS_ACT2_END: float = 6.6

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
var _geo_core_ship: Node3D = null
var _geo_core_origin: Vector3 = Vector3(520.0, 290.0, -1480.0)
var _geo_acc_west: Node3D = null
var _geo_acc_east: Node3D = null

# Saved player/camera state for exact restoration on stop_and_cleanup()
var _saved_player_visible: bool = true
var _saved_cam_top_level: bool = false
var _saved_cam_fov: float = 65.0
var _saved_cam_near: float = 0.1
var _saved_cam_far: float = 20000.0
var _saved_cam_xf: Transform3D = Transform3D.IDENTITY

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

# One-shot audio/flare milestone flags
var _fired_milestones: Dictionary = {}


# =============================================================================
# PUBLIC API
# =============================================================================

static func has_outro_for_theater(theater_id: String) -> bool:
	return theater_id.strip_edges().to_lower() in SUPPORTED_THEATERS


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
	_actor_count = 0
	_fired_milestones.clear()

	_cache_battle_refs()
	_lock_player_and_hud()
	_init_shared_resources()

	_outro_root = Node3D.new()
	_outro_root.name = "BattleOutroActors"
	add_child(_outro_root)

	if _theater_id == "geonosis":
		_configure_geonosis_titles()
		_build_geonosis_outro()

	_build_cinematic_overlay()
	_apply_timeline(0.0, false)


func step(dt: float) -> bool:
	if not _active:
		return false
	if _skipped:
		stop_and_cleanup()
		return false
	var step_dt: float = clampf(dt, 0.0, 0.1)
	var prev_t: float = _t
	_t = minf(_t + step_dt, OUTRO_DURATION)
	_apply_timeline(_t, true, prev_t)
	if _t >= OUTRO_DURATION:
		stop_and_cleanup()
		return false
	return true


func seek_preview(t_sec: float) -> void:
	if not _active:
		return
	_t = clampf(t_sec, 0.0, OUTRO_DURATION)
	_last_step_t = _t
	_apply_timeline(_t, false)


func request_skip() -> bool:
	if not _active:
		return false
	if _t < SKIP_MIN_TIME:
		return false
	_skipped = true
	stop_and_cleanup()
	return true


func is_active() -> bool:
	return _active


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
	_fired_milestones.clear()

	if _player != null and is_instance_valid(_player):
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

	_active = false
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


func _lock_player_and_hud() -> void:
	if _player != null and is_instance_valid(_player):
		_saved_player_visible = _player.visible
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
	_banner_scrim_mat.set_shader_parameter("scrim_alpha", 0.56)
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

	# Letterbox bars smooth slide-in over 0.35s
	var lb_u: float = clampf(t / LETTERBOX_IN_DUR, 0.0, 1.0)
	var lb_ease: float = 1.0 - pow(1.0 - lb_u, 3.0)
	var bar_f: float = LETTERBOX_BAR_FRAC * lb_ease
	if _bar_top != null:
		_bar_top.anchor_bottom = bar_f
	if _bar_bottom != null:
		_bar_bottom.anchor_top = 1.0 - bar_f

	# Crisp 0.14s micro cross-dip between Act 1->2 and Act 2->3
	var cut1: float = REP_ACT1_END if _winner == "alliance" else CIS_ACT1_END
	var cut2: float = REP_ACT2_END if _winner == "alliance" else CIS_ACT2_END
	var d_cut: float = minf(absf(t - cut1), absf(t - cut2))
	var dip_a: float = 0.0
	if d_cut < CUT_FLASH_HALF_DUR:
		dip_a = pow(1.0 - d_cut / CUT_FLASH_HALF_DUR, 1.35) * 0.82
	if _cut_flash_rect != null:
		_cut_flash_rect.color = Color(0.03, 0.022, 0.016, dip_a)

	# Act 3 Battlefront II Victory Banner Reveal (t = 6.6..9.5s)
	var b_u: float = clampf((t - BANNER_REVEAL_START) / BANNER_REVEAL_DUR, 0.0, 1.0)
	var b_ease: float = b_u * b_u * (3.0 - 2.0 * b_u)
	if _banner_holder != null:
		_banner_holder.visible = b_u > 0.002
		_banner_holder.modulate = Color(1.0, 1.0, 1.0, b_ease)
	if _banner_bar_mat != null:
		var bar_rev: float = clampf((t - (BANNER_REVEAL_START + 0.10)) / 0.55, 0.0, 1.0)
		bar_rev = 1.0 - pow(1.0 - bar_rev, 3.0)
		_banner_bar_mat.set_shader_parameter("reveal", bar_rev)

	# Subtle corner skip hint after t >= 2.0s
	if _skip_lbl != null:
		var sk_u: float = clampf((t - SKIP_MIN_TIME) / 0.45, 0.0, 1.0)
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
	_update_cinematic_overlay(t)


func _set_camera_cinematic(cam_pos: Vector3, look_pos: Vector3, fov_deg: float, roll_deg: float = 0.0, shake_amp: float = 0.0, t: float = 0.0) -> void:
	if _cam == null or not is_instance_valid(_cam):
		return
	var shake_v := Vector3.ZERO
	if shake_amp > 0.001:
		shake_v = Vector3(
			sin(t * 27.3) * 0.65 + cos(t * 43.1) * 0.35,
			cos(t * 31.7) * 0.65 + sin(t * 51.4) * 0.35,
			sin(t * 19.9) * 0.45
		) * shake_amp
	var p_eff: Vector3 = cam_pos + shake_v
	var l_eff: Vector3 = look_pos + shake_v * 0.25
	var dir_v: Vector3 = l_eff - p_eff
	if dir_v.length_squared() < 0.001:
		dir_v = Vector3.FORWARD
	_cam.top_level = true
	_cam.fov = fov_deg
	var base_xf := Transform3D.IDENTITY.looking_at(dir_v.normalized(), Vector3.UP)
	if absf(roll_deg) > 0.01:
		base_xf.basis = base_xf.basis.rotated(-base_xf.basis.z, deg_to_rad(roll_deg))
	base_xf.origin = p_eff
	_cam.global_transform = base_xf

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
		if bm.has("dynamic_squad_idx") or bm.has("dynamic_cis_idx"):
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
			cln.look_at_from_position(p_now, p_nxt, Vector3.UP)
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
		var u2: float = clampf((t - REP_ACT1_END) / (REP_ACT2_END - REP_ACT1_END), 0.0, 1.0)
		# Sweep low and heroic right over GeonosisLandedAcclamatorWest prow heading NE toward the smoking Core Ship!
		var path_p0: Vector3 = acc_w + Vector3(-130.0, 74.0, 155.0)
		var path_p1: Vector3 = acc_w + Vector3(170.0, 124.0, -355.0)
		var c1: Vector3 = path_p0.lerp(path_p1, 0.35) + Vector3(-18.0, -10.0, 0.0)
		var c2: Vector3 = path_p0.lerp(path_p1, 0.72) + Vector3(22.0, 14.0, 0.0)
		lead_pos = _bezier3(path_p0, c1, c2, path_p1, u2)
		var ahead_p: Vector3 = _bezier3(path_p0, c1, c2, path_p1, minf(1.0, u2 + 0.03))
		lead_fwd = (ahead_p - lead_pos).normalized()
		lead_right = lead_fwd.cross(Vector3.UP).normalized()
		lead_up = lead_right.cross(lead_fwd).normalized()
	elif _act == 3:
		var u3: float = clampf((t - REP_ACT2_END) / (OUTRO_DURATION - REP_ACT2_END), 0.0, 1.0)
		# Sweep proudly through foreground-midground sunlit sky right across the crane shot!
		var base_y3: float = _sample_geo_y(-60.0, 80.0)
		var p3_0 := Vector3(-155.0, base_y3 + 278.0, -125.0)
		var p3_1 := Vector3(165.0, base_y3 + 358.0, -415.0)
		var c3_1 := p3_0.lerp(p3_1, 0.35) + Vector3(-25.0, 18.0, 0.0)
		var c3_2 := p3_0.lerp(p3_1, 0.70) + Vector3(28.0, 26.0, 0.0)
		lead_pos = _bezier3(p3_0, c3_1, c3_2, p3_1, u3)
		var ahead3: Vector3 = _bezier3(p3_0, c3_1, c3_2, p3_1, minf(1.0, u3 + 0.04))
		lead_fwd = (ahead3 - lead_pos).normalized()
		lead_right = lead_fwd.cross(Vector3.UP).normalized()
		lead_up = lead_right.cross(lead_fwd).normalized()

	for sd in _rep_squad:
		var sn: Node3D = sd["node"] as Node3D
		sn.visible = show_squad
		if show_squad:
			var off_v: Vector3 = sd["off"] as Vector3
			var spread: float = 0.92 if _act == 2 else 1.25
			var bob_y: float = sin(t * 2.4 + float(sd["idx"]) * 1.4) * 1.4
			var sp: Vector3 = lead_pos + lead_right * (off_v.x * spread) + lead_up * (off_v.y * spread + bob_y) - lead_fwd * (off_v.z * spread)
			sn.look_at_from_position(sp, sp + lead_fwd * 120.0, lead_up)
			var bank_r: float = float(sd["bank"]) + sin(t * 1.6 + float(sd["idx"])) * 0.06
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
		var u1: float = clampf(t / REP_ACT1_END, 0.0, 1.0)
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
		var u2: float = clampf((t - REP_ACT1_END) / (REP_ACT2_END - REP_ACT1_END), 0.0, 1.0)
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
		var u3: float = clampf((t - REP_ACT2_END) / (OUTRO_DURATION - REP_ACT2_END), 0.0, 1.0)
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
		var u2: float = clampf((t - CIS_ACT1_END) / (CIS_ACT2_END - CIS_ACT1_END), 0.0, 1.0)
		# Fast low canyon sweep bringing the 7-ship CIS swarm close and menacing right across the camera & burning Acclamator!
		var sp0: Vector3 = acc_w + Vector3(215.0, 122.0, -195.0)
		var sp1: Vector3 = acc_w + Vector3(-55.0, 146.0, 195.0)
		var sc1: Vector3 = sp0.lerp(sp1, 0.35) + Vector3(45.0, -12.0, 0.0)
		var sc2: Vector3 = sp0.lerp(sp1, 0.70) + Vector3(24.0, 14.0, 0.0)
		swarm_lead_p = _bezier3(sp0, sc1, sc2, sp1, u2)
		var sp_nxt: Vector3 = _bezier3(sp0, sc1, sc2, sp1, minf(1.0, u2 + 0.03))
		swarm_fwd = (sp_nxt - swarm_lead_p).normalized()
		swarm_right = swarm_fwd.cross(Vector3.UP).normalized()
		swarm_up = swarm_right.cross(swarm_fwd).normalized()

	for cs in _cis_swarm:
		var sn: Node3D = cs["node"] as Node3D
		sn.visible = (_act == 2)
		if _act == 2:
			var off_v: Vector3 = cs["off"] as Vector3
			var weave: float = sin(t * 3.2 + float(cs["idx"]) * 1.5) * 2.2
			var p_s: Vector3 = swarm_lead_p + swarm_right * (off_v.x + weave) + swarm_up * (off_v.y + cos(t * 2.6 + float(cs["idx"])) * 1.6) - swarm_fwd * off_v.z
			sn.look_at_from_position(p_s, p_s + swarm_fwd * 120.0, swarm_up)
			sn.rotate_object_local(Vector3.BACK, float(cs["bank"]) + sin(t * 2.1 + float(cs["idx"])) * 0.08)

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
			var p_nxt: Vector3 = _bezier3(lp0, lc1, lc2, lp1, minf(1.0, u2 + 0.04))
			var fwd_l: Vector3 = (p_nxt - p_now).normalized()
			fn.look_at_from_position(p_now, p_nxt, Vector3.UP)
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
			on.look_at_from_position(p_now, p_nxt, Vector3.UP)
			on.rotate_object_local(Vector3.BACK, -0.45 * signf(float(od["speed"])))

	var canyon_y3_cis: float = _sample_geo_y(60.0, -120.0)
	var u3_cis: float = clampf((t - CIS_ACT2_END) / (OUTRO_DURATION - CIS_ACT2_END), 0.0, 1.0)
	var cam3_cis := Vector3(lerpf(120.0, 70.0, u3_cis), canyon_y3_cis + lerpf(320.0, 385.0, u3_cis), lerpf(40.0, -75.0, u3_cis))
	for ed in _cis_escort_droids:
		var en: Node3D = ed["node"] as Node3D
		en.visible = (_act == 3)
		if _act == 3:
			var eo: Vector3 = ed["off"] as Vector3
			var eidx: int = int(ed["idx"])
			var ep_now: Vector3 = cam3_cis + eo + Vector3(sin(t * 1.4 + float(eidx)) * 18.0 + u3_cis * 55.0 * (1.0 if eidx % 2 == 0 else -1.0), u3_cis * 130.0, -u3_cis * 180.0)
			var ep_nxt: Vector3 = ep_now + (core_pos - ep_now).normalized() * 80.0 + Vector3(0.0, 38.0, 0.0)
			en.look_at_from_position(ep_now, ep_nxt, Vector3.UP)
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
		var u1: float = clampf(t / CIS_ACT1_END, 0.0, 1.0)
		var fl_y: float = _sample_geo_y(785.0, -755.0)
		var cam_p := Vector3(lerpf(765.0, 815.0, u1), fl_y + lerpf(46.0, 38.0, u1), lerpf(-735.0, -685.0, u1))
		var look_p: Vector3 = core_pos + Vector3(12.0, lerpf(-195.0, -135.0, u1), 20.0)
		var fov1: float = lerpf(58.0, 54.0, u1)
		_set_camera_cinematic(cam_p, look_p, fov1, lerpf(1.6, 2.8, u1), 0.44, t)

	elif _act == 2:
		# Act 2 (3.3..6.6s): Clean exterior fast sweeping cam framing tight menacing CIS swarm over burning Acclamator + arching Hailfire rockets + fleeing LAATs!
		_tune_geonosis_atmosphere(0.30, 0.62)
		var u2: float = clampf((t - CIS_ACT1_END) / (CIS_ACT2_END - CIS_ACT1_END), 0.0, 1.0)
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
