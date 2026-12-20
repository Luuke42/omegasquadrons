extends Node3D

# Rogue One / Battlefront II Hyperspace Cinema & Threaded Scene Loader (v0.9.0).
# Renders volumetric cobalt-white swirling hyperspace tunnel, radial starlines exit burst,
# flanking allied starfighters with folded S-foils, and low-rear hero camera tracking.
# Strictly 7-bit ASCII.

const MIN_CINEMATIC_TIME: float = 1.35
const EXIT_BURST_DURATION: float = 0.52
const VORTEX_PITCH_DEG: float = 0.0
const PRELOAD_MAX_CONCURRENT: int = 1
const PRELOAD_HARVEST_BUDGET_USEC: int = 2000
const PRELOAD_ASSET_TIMEOUT_SEC: float = 0.75

const TUNNEL_SFX_PATH: String = "res://assets/fotg/sfx/hyperspace_tunnel.mp3"
const EXIT_SFX_PATH: String = "res://assets/fotg/sfx/hyperspace_exit.mp3"

const TUNNEL_OUTER_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.0;
uniform float time_override = -1.0;

varying vec3 v_local_pos;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.73);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 r = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		v += a * n2(p);
		p = r * p * 2.03 + vec2(1.7, -2.3);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	vec3 dir = normalize(v_local_pos);
	if (dir.z > 0.25) {
		discard;
	}
	float r_len = length(dir.xy);
	float ang = atan(dir.y, dir.x);
	float depth_coord = 1.0 / max(0.045, r_len);
	float log_r = log(max(0.02, r_len));
	vec2 ca = vec2(cos(ang), sin(ang));

	// True radial plasma rays (scale ca radially so zero concentric ring contours!)
	float rad_t = 1.0 - clamp(r_len, 0.0, 1.0);
	vec2 p_cloud = ca * (1.8 + rad_t * 3.4) + vec2(t * 0.24, -t * 0.18);
	vec2 p_swirl = vec2(cos(ang + r_len * 1.4), sin(ang + r_len * 1.4)) * (2.6 + log_r * 0.85 - t * 0.55);
	vec2 p_ray1 = ca * 6.5 + vec2(log_r * 0.48 - t * 2.8, log_r * 0.16);
	vec2 p_ray2 = ca * 14.5 + vec2(log_r * 0.62 - t * 4.4, -log_r * 0.22);

	float cloud = fbm(p_cloud + vec2(fbm(p_swirl) * 0.55, 0.0));
	float ray_a = fbm(p_ray1);
	float ray_b = fbm(p_ray2);

	// Soft radial light shafts alternating deep abyssal indigo & luminous cyan-white corridors
	float band_a = smoothstep(0.38, 0.84, ray_a * 0.68 + ray_b * 0.36);
	float band_b = pow(max(0.0001, smoothstep(0.50, 0.90, ray_b * 0.65 + ray_a * 0.40)), 1.9);
	float spoke_var = pow(max(0.0001, sin(ang * 7.0 + cloud * 2.6) * 0.5 + 0.5), 1.8);
	float spoke_var2 = pow(max(0.0001, sin(ang * 13.0 - ray_a * 3.2) * 0.5 + 0.5), 2.4);
	float ray_mask = smoothstep(0.09, 0.44, r_len);

	// Deep churning midnight navy ring right around the bright jagged vanishing throat
	float throat_ring = smoothstep(0.045, 0.16, r_len) * (1.0 - smoothstep(0.18, 0.50, r_len));
	float r_warp = r_len * (0.85 + 0.55 * cloud);
	float rc0 = r_warp / 0.088;
	float core_glow = exp(-rc0 * rc0);
	float core_halo = exp(-pow(max(0.0001, r_warp / 0.19), 1.55)) * (0.30 + ray_a * 0.85);

	vec3 abyss = vec3(0.003, 0.009, 0.046);
	vec3 deep_navy = vec3(0.010, 0.036, 0.180);
	vec3 royal = vec3(0.030, 0.120, 0.480);
	vec3 cobalt = vec3(0.115, 0.375, 0.900);
	vec3 cyan_ice = vec3(0.580, 0.850, 1.000);
	vec3 pure_white = vec3(1.000, 0.990, 1.000);

	vec3 col = mix(abyss, deep_navy, smoothstep(0.22, 0.78, cloud));
	col = mix(col, royal, band_a * ray_mask * (0.32 + 0.68 * spoke_var));
	col += cobalt * band_a * (0.35 * spoke_var + 0.65 * spoke_var2) * ray_mask * 0.95;
	col += cyan_ice * band_b * ray_mask * (0.30 + 1.15 * spoke_var2);
	// Soft deep indigo contrast collar right around the white vortex mouth
	col *= mix(1.0, 0.16 + 0.50 * cloud, throat_ring * 0.86);
	// Blinding stormy white-blue vanishing vortex ahead
	col += royal * core_halo * 1.15;
	col += mix(cyan_ice, pure_white, smoothstep(0.18, 0.90, core_glow)) * core_glow * 2.85;
	col *= mix(1.0, 0.42, smoothstep(0.52, 0.96, r_len));

	ALBEDO = col * intensity;
	ALPHA = clamp(intensity, 0.0, 1.0);
}
"""

const TUNNEL_RIBBON_CYL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.35;
uniform float time_override = -1.0;

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	// CylinderMesh UV.x wraps 0..1 around circumference; UV.y runs 0 (top/+Y) to 1 (bottom/-Y)
	float a = UV.x * 6.28318530;
	vec2 ca = vec2(cos(a), sin(a));
	float along = UV.y;
	float n_a = n2(ca * 7.5 + vec2(along * 6.0 + t * 2.4, t * 0.25));
	float n_b = n2(ca * 16.0 + vec2(along * 11.5 + t * 3.8, -t * 0.35));
	float streak = smoothstep(0.54, 0.90, n_a * 0.60 + n_b * 0.56);
	float razor = pow(max(0.0001, smoothstep(0.68, 0.96, n_b)), 2.1);

	float end_fade = smoothstep(0.0, 0.18, along) * (1.0 - smoothstep(0.76, 1.0, along));
	float vis = (streak * 0.18 + razor * 0.55) * end_fade;
	vec3 col = mix(vec3(0.08, 0.34, 0.92), vec3(0.72, 0.90, 1.0), razor);
	ALBEDO = col * vis * intensity * 0.75;
	ALPHA = clamp(vis * intensity * 0.38, 0.0, 0.48);
}
"""

const TUNNEL_INNER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.35;
uniform float time_override = -1.0;

varying vec3 v_local_pos;

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	vec3 dir = normalize(v_local_pos);
	if (dir.z > 0.12) {
		discard;
	}
	float r_len = length(dir.xy);
	float ang = atan(dir.y, dir.x);
	vec2 ca = vec2(cos(ang), sin(ang));
	float depth_c = log(max(0.03, r_len));

	// Fast luminous racing plasma streaks passing close to ship & wingmen
	float n_a = n2(ca * 11.5 + vec2(depth_c * 2.1 - t * 5.8, t * 0.4));
	float n_b = n2(ca * 21.0 + vec2(depth_c * 2.8 - t * 8.4, -t * 0.6));
	float streak = smoothstep(0.64, 0.93, n_a * 0.62 + n_b * 0.56);
	float razor = pow(max(0.0001, smoothstep(0.74, 0.97, n_b)), 2.5);

	float mask_in = smoothstep(0.22, 0.52, r_len);
	float mask_out = 1.0 - smoothstep(0.92, 1.0, r_len);
	float vis = (streak * 0.30 + razor * 0.82) * mask_in * mask_out;

	vec3 col = mix(vec3(0.08, 0.34, 0.92), vec3(0.76, 0.92, 1.0), razor);
	ALBEDO = col * vis * intensity * 0.85;
	ALPHA = clamp(vis * intensity * 0.45, 0.0, 0.60);
}
"""

const VORTEX_CORE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float time_override = -1.0;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 55.12);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		v += a * n2(p);
		p = rot * p * 2.06 + vec2(3.1, -1.9);
		a *= 0.49;
	}
	return v;
}

void fragment() {
	float t = time_override >= 0.0 ? time_override : TIME;
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float a = atan(p.y, p.x);
	float swirl = a + r * 5.2 - t * 2.4;
	vec2 sc = vec2(cos(swirl), sin(swirl));
	float wisp = fbm(sc * (1.8 + r * 5.2) - vec2(t * 0.9, 0.0));
	float tendril = fbm(vec2(cos(a + r * 1.8), sin(a + r * 1.8)) * 6.5 - vec2(r * 4.5 - t * 2.2, 0.0));

	// Stormy jagged electric portal instead of a flat smooth circle
	float r_jagged = r * (0.72 + 0.78 * wisp);
	float rc = r_jagged / 0.14;
	float core = exp(-rc * rc) * (0.55 + 0.85 * tendril);
	float re = (r_jagged - 0.19) / 0.11;
	float eye_ring = exp(-re * re) * smoothstep(0.36, 0.86, wisp);
	float flare = smoothstep(0.48, 0.88, tendril) * (1.0 - smoothstep(0.20, 0.86, r)) * 0.62;
	float outer_fade = 1.0 - smoothstep(0.65, 1.0, r);

	vec3 col = vec3(0.12, 0.44, 0.98) * (eye_ring * 1.25 + flare * 0.95);
	col += vec3(0.72, 0.90, 1.0) * (core * 1.35 + eye_ring * 0.55);
	col += vec3(1.0, 1.0, 1.0) * pow(max(0.0001, core), 1.85) * 1.85;
	ALBEDO = col * outer_fade * intensity;
	ALPHA = clamp((core * 1.0 + eye_ring * 0.55 + flare * 0.40) * outer_fade * intensity, 0.0, 1.0);
}
"""

const STARLINES_BACKDROP_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, fog_disabled;

uniform float alpha_val = 0.0;

void fragment() {
	ALBEDO = vec3(0.002, 0.008, 0.028);
	ALPHA = clamp(alpha_val, 0.0, 1.0);
}
"""

const STARLINES_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 0.0;
uniform float flow = 0.0;
uniform float pupil_radius = 0.105;

varying vec3 v_local_pos;

float h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float ray_layer(float ang_n, float rad, float sectors, float seed, float speed_mul, float width, float density) {
	float s_val = ang_n * sectors;
	float s_id = mod(floor(s_val), sectors);
	float s_frac = abs(fract(s_val) - 0.5);
	float pick = h11(s_id * 1.73 + seed * 19.1);
	if (pick < density) {
		return 0.0;
	}
	float rnd_len = 0.35 + h11(s_id * 3.17 + seed * 7.3) * 0.65;
	float w_var = width * (0.50 + h11(s_id * 5.91 + seed * 11.7) * 0.65);
	float edge = 1.0 - smoothstep(w_var * 0.15, w_var, s_frac);
	if (edge <= 0.001) {
		return 0.0;
	}
	// Seamless radial dash breakup using log(rad) for authentic rushing starlines
	float log_d = log(max(0.015, rad)) * (2.8 + rnd_len * 2.2) - flow * speed_mul + h11(s_id * 9.31 + seed) * 18.0;
	float d_id = floor(log_d);
	float d_f = fract(log_d);
	float dash_on = step(0.30, h21(vec2(s_id + seed * 13.0, d_id)));
	float dash_shape = smoothstep(0.0, 0.06, d_f) * (1.0 - smoothstep(0.48 + rnd_len * 0.34, 0.94, d_f));
	return edge * dash_on * dash_shape * (0.48 + pick * 0.72);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	vec3 dir = normalize(v_local_pos);
	if (dir.z > -0.02) {
		discard;
	}
	float rad = length(dir.xy) / max(0.04, -dir.z);
	float ang_n = fract((atan(dir.y, dir.x) + 3.14159265) / 6.28318530);

	// Ragged dark central vanishing pupil matching Rogue One starlines burst
	float jitter = (h11(floor(ang_n * 180.0)) - 0.5) * 0.075;
	float p_r = pupil_radius + jitter;
	float pupil_fade = smoothstep(p_r * 0.35, p_r * 1.45, rad);
	float outer_boost = 0.62 + 0.54 * smoothstep(0.14, 0.80, rad);

	// Crisp high-density icy-white & cobalt streaks while keeping crisp midnight-black gaps
	float l1 = ray_layer(ang_n, rad, 130.0, 1.0, 2.2, 0.18, 0.42);
	float l2 = ray_layer(ang_n, rad, 210.0, 2.0, 3.3, 0.16, 0.36);
	float l3 = ray_layer(ang_n, rad, 320.0, 3.0, 4.4, 0.18, 0.32);
	float l4 = ray_layer(ang_n, rad, 450.0, 4.0, 5.6, 0.14, 0.48);

	float white_s = clamp(l1 * 1.25 + l2 * 0.98 + l4 * 0.82, 0.0, 1.55);
	float blue_s = clamp(l3 * 1.15 + l2 * 0.58, 0.0, 1.35);
	float total = clamp((white_s + blue_s) * pupil_fade * outer_boost, 0.0, 1.0);

	// Tiny pinpoint star embers emerging right inside the central dark pupil
	float inner_dots = ray_layer(ang_n, rad, 170.0, 5.0, 1.8, 0.13, 0.58) * smoothstep(0.02, p_r * 1.15, rad) * (1.0 - smoothstep(p_r * 0.90, p_r * 1.65, rad));

	vec3 col = vec3(0.32, 0.64, 1.0) * (blue_s * 1.15 + inner_dots * 0.90) + vec3(0.90, 0.96, 1.0) * (white_s * 1.38 + inner_dots * 1.15);
	float outer_haze = smoothstep(0.45, 1.35, rad) * 0.05;
	col += vec3(0.10, 0.28, 0.62) * outer_haze * pupil_fade;

	ALBEDO = col * pupil_fade * outer_boost * intensity;
	ALPHA = clamp((total * 0.95 + inner_dots * 0.75 + outer_haze) * intensity, 0.0, 1.0);
}
"""

var _camera: Camera3D = null
var _world_env: WorldEnvironment = null
var _vortex_pivot: Node3D = null
var _tunnel_outer_mat: ShaderMaterial = null
var _tunnel_cyl_mat: ShaderMaterial = null
var _tunnel_inner_mat: ShaderMaterial = null
var _vortex_core_mat: ShaderMaterial = null
var _star_backdrop_mat: ShaderMaterial = null
var _starlines_mat: ShaderMaterial = null
var _vortex_light: OmniLight3D = null
var _hull_key_light: DirectionalLight3D = null
var _hull_rim_light: DirectionalLight3D = null
var _player_ship: Node3D = null
var _selected_ship_id: String = "xwing"
var _player_ext: float = 12.5
var _wingmen: Array[Dictionary] = []
var _tunnel_audio: AudioStreamPlayer = null

var _ui_layer: CanvasLayer = null
var _status_root: Control = null
var _status_label: Label = null
var _status_bar_fill: ColorRect = null

var _target_scene: String = "res://scenes/starfighter_battle.tscn"
var _load_started: bool = false
var _scene_loaded: bool = false
var _load_done: bool = false
var _load_failed: bool = false
var _packed_target: PackedScene = null
var _load_progress: float = 0.0
var _preload_queue: Array[String] = []
var _preload_inflight: Array[String] = []
var _preload_inflight_t0: Dictionary = {}
var _preload_total: int = 1
var _preload_done: int = 0
var _prewarm_step: int = 0
var _prewarm_done: bool = false
var _swap_hold_frames: int = 0
var _handoff_t: float = 0.0

var _elapsed: float = 0.0
var _bursting: bool = false
var _burst_t: float = 0.0
var _exit_sfx_played: bool = false
var _transitioned: bool = false
var _post_load_settle_frames: int = 0

var _preview_mode: bool = false
var _preview_phase: String = ""
var _pending_preview_phase: String = ""
var _rng := RandomNumberGenerator.new()

func _ready() -> void:
	_rng.randomize()
	FlightAudio.set_hangar_ambience(false)
	FlightAudio.stop_engine()

	_build_environment()
	_build_player_ship()
	_build_camera()
	_build_tunnel_and_starlines()
	_build_wingmen()
	_build_status_ui()
	_start_tunnel_audio()

	if not _pending_preview_phase.is_empty():
		var p := _pending_preview_phase
		_pending_preview_phase = ""
		_apply_preview_state(p)
		return

	if _preview_mode:
		_apply_preview_state(_preview_phase if not _preview_phase.is_empty() else "tunnel")
		return

	_begin_threaded_load()

func set_preview_state(phase: String) -> void:
	_preview_mode = true
	_preview_phase = phase
	if not is_node_ready():
		_pending_preview_phase = phase
		return
	_apply_preview_state(phase)

func _apply_preview_state(phase: String) -> void:
	_preview_mode = true
	_preview_phase = phase
	_load_started = false
	_bursting = false
	if _status_root != null:
		_status_root.visible = false
	if _wingmen.is_empty():
		_spawn_wingmen_now(true)

	var is_starlines: bool = (phase == "starlines")
	if is_starlines:
		_tunnel_outer_mat.set_shader_parameter("intensity", 0.0)
		_tunnel_cyl_mat.set_shader_parameter("intensity", 0.0)
		_tunnel_inner_mat.set_shader_parameter("intensity", 0.0)
		_vortex_core_mat.set_shader_parameter("intensity", 0.0)
		_star_backdrop_mat.set_shader_parameter("alpha_val", 0.98)
		_starlines_mat.set_shader_parameter("intensity", 1.25)
		_starlines_mat.set_shader_parameter("flow", 1.45)
		_starlines_mat.set_shader_parameter("pupil_radius", 0.115)
		if _vortex_light != null:
			_vortex_light.light_energy = 1.4
			_vortex_light.light_color = Color(0.72, 0.86, 1.0)
		if _hull_key_light != null:
			_hull_key_light.light_color = Color(0.62, 0.80, 1.0)
			_hull_key_light.light_energy = 1.35
		if _camera != null:
			_camera.fov = 66.0
		_place_wingmen_at(1.8)
	else:
		_tunnel_outer_mat.set_shader_parameter("intensity", 1.0)
		_tunnel_outer_mat.set_shader_parameter("time_override", 1.35)
		_tunnel_cyl_mat.set_shader_parameter("intensity", 0.36)
		_tunnel_cyl_mat.set_shader_parameter("time_override", 1.35)
		_tunnel_inner_mat.set_shader_parameter("intensity", 0.42)
		_tunnel_inner_mat.set_shader_parameter("time_override", 1.35)
		_vortex_core_mat.set_shader_parameter("intensity", 0.92)
		_vortex_core_mat.set_shader_parameter("time_override", 1.35)
		_star_backdrop_mat.set_shader_parameter("alpha_val", 0.0)
		_starlines_mat.set_shader_parameter("intensity", 0.0)
		if _vortex_light != null:
			_vortex_light.light_energy = 1.85
			_vortex_light.light_color = Color(0.55, 0.82, 1.0)
		if _hull_key_light != null:
			_hull_key_light.light_color = Color(0.54, 0.78, 1.0)
			_hull_key_light.light_energy = 1.25
		if _camera != null:
			_camera.fov = 64.0
		_place_wingmen_at(0.0)
	_position_hero_camera(0.0)

func _build_environment() -> void:
	_world_env = WorldEnvironment.new()
	_world_env.name = "HyperspaceEnv"
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.003, 0.008, 0.032)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.14, 0.36, 0.90)
	env.ambient_light_energy = 0.34
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 0.92
	env.glow_enabled = true
	env.glow_normalized = true
	env.glow_intensity = 0.52
	env.glow_strength = 0.92
	env.glow_bloom = 0.06
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_hdr_threshold = 1.15
	env.glow_hdr_scale = 1.6
	_world_env.environment = env
	add_child(_world_env)

	_hull_key_light = DirectionalLight3D.new()
	_hull_key_light.name = "HyperspaceKeyLight"
	_hull_key_light.light_color = Color(0.54, 0.78, 1.0)
	_hull_key_light.light_energy = 1.25
	_hull_key_light.rotation_degrees = Vector3(-28.0, -24.0, 0.0)
	add_child(_hull_key_light)

	_hull_rim_light = DirectionalLight3D.new()
	_hull_rim_light.name = "HyperspaceRimLight"
	_hull_rim_light.light_color = Color(0.16, 0.48, 1.0)
	_hull_rim_light.light_energy = 0.85
	_hull_rim_light.rotation_degrees = Vector3(14.0, 152.0, 0.0)
	add_child(_hull_rim_light)

	_vortex_light = OmniLight3D.new()
	_vortex_light.name = "VortexBounceLight"
	_vortex_light.light_color = Color(0.55, 0.82, 1.0)
	_vortex_light.light_energy = 1.85
	_vortex_light.omni_range = 120.0
	_vortex_light.light_volumetric_fog_energy = 0.0
	_vortex_light.position = Vector3(0.0, 6.0, -34.0)
	add_child(_vortex_light)

func _build_player_ship() -> void:
	var sid: String = str(SquadronState.selected_ship_id)
	if not ShipCatalog.SHIPS.has(sid):
		sid = "xwing"
	_selected_ship_id = sid
	var spec: Dictionary = ShipCatalog.get_ship(sid)
	_player_ext = maxf(4.8, float(spec.get("extent", 12.5)))
	_player_ship = ShipCatalog.instantiate_glb(
		str(spec.get("glb", "res://assets/fotg/x-wing.glb")),
		_player_ext,
		float(spec.get("rot_y", 180.0)),
		true,
		spec,
		true
	)
	_player_ship.name = "HyperspacePlayerShip"
	add_child(_player_ship)
	ShipCatalog.setup_wing_pivots(_player_ship, sid, not ShipCatalog.is_landing_only_wing_ship(sid))

	var eng_fill := OmniLight3D.new()
	var ecol: Color = spec.get("engine", Color(0.32, 0.80, 1.0))
	eng_fill.light_color = ecol.lerp(Color(0.30, 0.68, 1.0), 0.55)
	eng_fill.light_energy = 1.25
	eng_fill.omni_range = _player_ext * 1.4
	eng_fill.light_volumetric_fog_energy = 0.0
	eng_fill.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.45)) * _player_ext + _player_ext * 0.25)
	_player_ship.add_child(eng_fill)

func _build_camera() -> void:
	_camera = Camera3D.new()
	_camera.name = "HyperspaceCamera"
	_camera.fov = 64.0
	_camera.near = 0.08
	_camera.far = 1200.0
	_camera.current = true
	add_child(_camera)
	_position_hero_camera(0.0)

func _position_hero_camera(_t: float) -> void:
	if _camera == null:
		return
	var prof: Dictionary = ShipCatalog.get_chase_camera_profile(_selected_ship_id)
	var back_d: float = float(prof.get("back", 1.42)) * _player_ext
	var h_off: float = float(prof.get("height", 0.26)) * _player_ext
	var look_up: float = float(prof.get("look_up", 0.08)) * _player_ext
	var cam_pos := Vector3(0.0, h_off, back_d)
	var look_pt := Vector3(0.0, look_up, -_player_ext * 3.2)
	_camera.look_at_from_position(cam_pos, look_pt, Vector3.UP)

func _build_tunnel_and_starlines() -> void:
	var prof: Dictionary = ShipCatalog.get_chase_camera_profile(_selected_ship_id)
	var back_d: float = float(prof.get("back", 1.42)) * _player_ext
	var h_off: float = float(prof.get("height", 0.26)) * _player_ext
	_vortex_pivot = Node3D.new()
	_vortex_pivot.name = "VortexPivot"
	_vortex_pivot.position = Vector3(0.0, h_off, back_d)
	_vortex_pivot.rotation_degrees = Vector3(VORTEX_PITCH_DEG, 0.0, 0.0)
	add_child(_vortex_pivot)

	# 1. Enclosing volumetric abyssal indigo & cobalt tunnel dome (unrotated sphere for exact radial rays)
	var outer_sh := Shader.new()
	outer_sh.code = TUNNEL_OUTER_SHADER
	_tunnel_outer_mat = ShaderMaterial.new()
	_tunnel_outer_mat.shader = outer_sh
	_tunnel_outer_mat.set_shader_parameter("intensity", 1.0)
	_tunnel_outer_mat.render_priority = -5

	var dome_mesh := SphereMesh.new()
	dome_mesh.radius = 220.0
	dome_mesh.height = 440.0
	dome_mesh.radial_segments = 64
	dome_mesh.rings = 32

	var outer_dome := MeshInstance3D.new()
	outer_dome.name = "TunnelDomeBackdrop"
	outer_dome.mesh = dome_mesh
	outer_dome.material_override = _tunnel_outer_mat
	outer_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(outer_dome)

	# 1b. Outer parallax cylinder tunnel (radius 36m) using seamless cylindrical UV
	var cyl_sh := Shader.new()
	cyl_sh.code = TUNNEL_RIBBON_CYL_SHADER
	var outer_cyl_mat := ShaderMaterial.new()
	outer_cyl_mat.shader = cyl_sh
	outer_cyl_mat.set_shader_parameter("intensity", 0.90)
	outer_cyl_mat.set_shader_parameter("speed", 1.15)
	outer_cyl_mat.render_priority = -4

	var outer_mesh := CylinderMesh.new()
	outer_mesh.top_radius = 36.0
	outer_mesh.bottom_radius = 36.0
	outer_mesh.height = 360.0
	outer_mesh.radial_segments = 48
	outer_mesh.rings = 8
	outer_mesh.cap_top = false
	outer_mesh.cap_bottom = false

	var outer_mi := MeshInstance3D.new()
	outer_mi.name = "TunnelOuterCylinder"
	outer_mi.mesh = outer_mesh
	outer_mi.material_override = outer_cyl_mat
	outer_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	outer_mi.position = Vector3(0.0, 0.0, -140.0)
	outer_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(outer_mi)

	# 2. Inner additive rushing plasma vortex dome (unrotated sphere for exact radial streaks)
	var inner_sh := Shader.new()
	inner_sh.code = TUNNEL_INNER_SHADER
	_tunnel_inner_mat = ShaderMaterial.new()
	_tunnel_inner_mat.shader = inner_sh
	_tunnel_inner_mat.set_shader_parameter("intensity", 0.92)
	_tunnel_inner_mat.render_priority = -3

	var inner_mesh := SphereMesh.new()
	inner_mesh.radius = 195.0
	inner_mesh.height = 390.0
	inner_mesh.radial_segments = 48
	inner_mesh.rings = 24

	var inner_mi := MeshInstance3D.new()
	inner_mi.name = "TunnelInnerVortex"
	inner_mi.mesh = inner_mesh
	inner_mi.material_override = _tunnel_inner_mat
	inner_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(inner_mi)

	# 2b. Tight inner parallax ribbon cylinder (radius 24m) flanking wingmen
	_tunnel_cyl_mat = outer_cyl_mat
	var inner_cyl_mesh := CylinderMesh.new()
	inner_cyl_mesh.top_radius = 24.0
	inner_cyl_mesh.bottom_radius = 24.0
	inner_cyl_mesh.height = 280.0
	inner_cyl_mesh.radial_segments = 40
	inner_cyl_mesh.rings = 6
	inner_cyl_mesh.cap_top = false
	inner_cyl_mesh.cap_bottom = false

	var inner_cyl_mi := MeshInstance3D.new()
	inner_cyl_mi.name = "TunnelInnerCylinder"
	inner_cyl_mi.mesh = inner_cyl_mesh
	inner_cyl_mi.material_override = outer_cyl_mat
	inner_cyl_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	inner_cyl_mi.position = Vector3(0.0, 0.0, -110.0)
	inner_cyl_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(inner_cyl_mi)

	# 3. Blinding pure-white swirling central vanishing portal disc
	var core_sh := Shader.new()
	core_sh.code = VORTEX_CORE_SHADER
	_vortex_core_mat = ShaderMaterial.new()
	_vortex_core_mat.shader = core_sh
	_vortex_core_mat.set_shader_parameter("intensity", 1.08)
	_vortex_core_mat.render_priority = -2

	var core_quad := QuadMesh.new()
	core_quad.size = Vector2(98.0, 98.0)

	var core_mi := MeshInstance3D.new()
	core_mi.name = "TunnelVortexCore"
	core_mi.mesh = core_quad
	core_mi.material_override = _vortex_core_mat
	core_mi.position = Vector3(0.0, 0.0, -210.0)
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(core_mi)

	# 4. Dark space backdrop sphere for high-contrast starlines exit burst
	var bg_sh := Shader.new()
	bg_sh.code = STARLINES_BACKDROP_SHADER
	_star_backdrop_mat = ShaderMaterial.new()
	_star_backdrop_mat.shader = bg_sh
	_star_backdrop_mat.set_shader_parameter("alpha_val", 0.0)
	_star_backdrop_mat.render_priority = -1

	var bg_sphere := SphereMesh.new()
	bg_sphere.radius = 205.0
	bg_sphere.height = 410.0
	bg_sphere.radial_segments = 32
	bg_sphere.rings = 16

	var bg_mi := MeshInstance3D.new()
	bg_mi.name = "StarlinesBackdrop"
	bg_mi.mesh = bg_sphere
	bg_mi.material_override = _star_backdrop_mat
	bg_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(bg_mi)

	# 5. Radial starlines explosion sphere around vortex axis
	var st_sh := Shader.new()
	st_sh.code = STARLINES_SHADER
	_starlines_mat = ShaderMaterial.new()
	_starlines_mat.shader = st_sh
	_starlines_mat.set_shader_parameter("intensity", 0.0)
	_starlines_mat.set_shader_parameter("flow", 0.0)
	_starlines_mat.render_priority = 0

	var st_sphere := SphereMesh.new()
	st_sphere.radius = 185.0
	st_sphere.height = 370.0
	st_sphere.radial_segments = 48
	st_sphere.rings = 24

	var st_mi := MeshInstance3D.new()
	st_mi.name = "StarlinesBurstDome"
	st_mi.mesh = st_sphere
	st_mi.material_override = _starlines_mat
	st_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(st_mi)

func _pick_wingmen_ids() -> Array[String]:
	var tid: String = str(SquadronState.selected_map_id)
	var fac: String = str(SquadronState.selected_faction)
	var era: String = str(ShipCatalog.get_theater(tid).get("era", SquadronState.selected_era))
	var excl_unique: Dictionary = {}
	var p1_sid: String = _selected_ship_id if not _selected_ship_id.is_empty() else str(SquadronState.selected_ship_id)
	if ShipCatalog.is_unique_hero_ship(p1_sid):
		excl_unique[p1_sid] = true
	if SquadronState.splitscreen_enabled:
		var p2_sid: String = str(SquadronState.p2_ship_id)
		if ShipCatalog.is_unique_hero_ship(p2_sid):
			excl_unique[p2_sid] = true
	var fallback_regs: Array[String] = []
	if fac == "empire":
		fallback_regs.assign(["vulture", "tridroid", "hyena"] if era == "clone_wars" else ["tie_fighter", "tie_interceptor", "tie_bomber"])
	else:
		fallback_regs.assign(["arc170", "vwing", "btlb_ywing"] if era == "clone_wars" else ["xwing", "awing", "ywing"])
	var pool: Array[String] = []
	if tid == "scarif" and fac != "empire":
		pool = ["xwing", "uwing", "ywing"]
	elif tid == "endor_executor" and fac != "empire":
		pool = ["xwing", "awing", "bwing"]
	elif tid == "coruscant" and fac != "empire":
		pool = ["arc170", "vwing", "btlb_ywing"]
	else:
		var theater: Dictionary = ShipCatalog.get_theater(tid)
		var raw_key: String = "enemy_ships" if fac == "empire" else "ally_ships"
		var raw_pool: Array = theater.get(raw_key, [])
		for r in raw_pool:
			var rid: String = str(r)
			if ShipCatalog.SHIPS.has(rid):
				pool.append(rid)
		if pool.is_empty():
			var all_era: Array[String] = ShipCatalog.get_ships_for_era(era)
			for eid in all_era:
				var ef: String = str(ShipCatalog.get_ship(eid).get("faction", "alliance"))
				if (fac == "empire" and ef == "empire") or (fac != "empire" and ef != "empire"):
					pool.append(eid)
	if pool.is_empty():
		pool.assign(fallback_regs)
	var filtered: Array[String] = []
	var reg_pool: Array[String] = []
	var seen_unique: Dictionary = {}
	for pid in pool:
		if ShipCatalog.is_unique_hero_ship(pid):
			continue
		if not (pid in filtered):
			filtered.append(pid)
			reg_pool.append(pid)
	if reg_pool.is_empty():
		reg_pool.assign(fallback_regs)
	var count: int = 3 if (tid in ["scarif", "endor_executor", "coruscant"] or _preview_mode) else _rng.randi_range(2, 3)
	var ids: Array[String] = []
	var used_unique: Dictionary = {}
	for i in range(filtered.size()):
		if ids.size() >= count:
			break
		var wid_c: String = filtered[i]
		if ShipCatalog.is_unique_hero_ship(wid_c):
			if used_unique.has(wid_c):
				continue
			used_unique[wid_c] = true
		ids.append(wid_c)
	var fill_i: int = 0
	while ids.size() < count and not reg_pool.is_empty():
		ids.append(reg_pool[fill_i % reg_pool.size()])
		fill_i += 1
	return ids

func _build_wingmen() -> void:
	var tid: String = str(SquadronState.selected_map_id)
	var always_spawn: bool = _preview_mode or (tid in ["scarif", "endor_executor", "coruscant"])
	var spawn_them: bool = always_spawn or (_rng.randf() < 0.65)
	_spawn_wingmen_now(spawn_them)

func _spawn_wingmen_now(do_spawn: bool) -> void:
	for wm in _wingmen:
		var old_n: Node3D = wm.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
	_wingmen.clear()
	var saved_ids: Array[String] = []
	if not do_spawn:
		if "hyperspace_wingmen_ids" in SquadronState:
			SquadronState.set("hyperspace_wingmen_ids", saved_ids)
		return

	var ids: Array[String] = _pick_wingmen_ids()
	var scale_f: float = maxf(0.8, _player_ext / 12.5)
	var slots: Array[Vector3] = [
		Vector3(-19.0 * scale_f, 1.4 * scale_f, -26.0 * scale_f),
		Vector3(21.0 * scale_f, 3.0 * scale_f, -34.0 * scale_f),
		Vector3(-10.5 * scale_f, 8.2 * scale_f, -52.0 * scale_f),
	]
	for i in range(mini(ids.size(), slots.size())):
		var wid: String = ids[i]
		var wspec: Dictionary = ShipCatalog.get_ship(wid)
		var wext: float = maxf(4.8, float(wspec.get("extent", 12.0)))
		var wnode: Node3D = ShipCatalog.instantiate_glb(
			str(wspec.get("glb", "res://assets/fotg/x-wing.glb")),
			wext,
			float(wspec.get("rot_y", 180.0)),
			true,
			wspec,
			true
		)
		wnode.name = "HyperspaceWingman_%d" % i
		add_child(wnode)
		ShipCatalog.setup_wing_pivots(wnode, wid, not ShipCatalog.is_landing_only_wing_ship(wid))
		wnode.position = slots[i]
		_wingmen.append({
			"node": wnode,
			"base": slots[i],
			"phase": float(i) * 2.1 + 0.4,
		})
		saved_ids.append(wid)

	if "hyperspace_wingmen_ids" in SquadronState:
		SquadronState.set("hyperspace_wingmen_ids", saved_ids)

func _place_wingmen_at(burst_push: float) -> void:
	for wm in _wingmen:
		var wn: Node3D = wm.get("node", null) as Node3D
		if wn == null or not is_instance_valid(wn):
			continue
		var bp: Vector3 = wm["base"] as Vector3
		wn.position = bp + Vector3(0.0, 0.0, -burst_push * 18.0)
		wn.rotation_degrees = Vector3.ZERO

func _build_status_ui() -> void:
	_ui_layer = CanvasLayer.new()
	_ui_layer.layer = 20
	add_child(_ui_layer)

	_status_root = Control.new()
	_status_root.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_status_root.offset_left = -268.0
	_status_root.offset_top = -54.0
	_status_root.offset_right = -28.0
	_status_root.offset_bottom = -20.0
	_status_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_layer.add_child(_status_root)

	var theater: Dictionary = ShipCatalog.get_theater(str(SquadronState.selected_map_id))
	var t_label: String = str(theater.get("name", "HYPERSPACE")).to_upper()
	if t_label.length() > 26:
		t_label = "HYPERSPACE..."

	_status_label = Label.new()
	_status_label.text = t_label
	_status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_status_label.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_status_label.offset_bottom = 20.0
	_status_label.add_theme_font_size_override("font_size", 12)
	_status_label.add_theme_color_override("font_color", Color(0.68, 0.88, 1.0, 0.82))
	_status_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(_status_label)

	var track := ColorRect.new()
	track.color = Color(0.08, 0.22, 0.52, 0.45)
	track.position = Vector2(0.0, 24.0)
	track.size = Vector2(240.0, 2.0)
	track.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(track)

	_status_bar_fill = ColorRect.new()
	_status_bar_fill.color = Color(0.45, 0.82, 1.0, 0.92)
	_status_bar_fill.position = Vector2(0.0, 24.0)
	_status_bar_fill.size = Vector2(8.0, 2.0)
	_status_bar_fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(_status_bar_fill)

func _start_tunnel_audio() -> void:
	if not ResourceLoader.exists(TUNNEL_SFX_PATH):
		return
	var res := ResourceLoader.load(TUNNEL_SFX_PATH)
	if not (res is AudioStream):
		return
	_tunnel_audio = AudioStreamPlayer.new()
	_tunnel_audio.stream = res as AudioStream
	_tunnel_audio.volume_db = -11.5
	add_child(_tunnel_audio)
	_tunnel_audio.finished.connect(func():
		if _tunnel_audio != null and _tunnel_audio.stream != null and not _transitioned:
			_tunnel_audio.play()
	)
	_tunnel_audio.play()

func _begin_threaded_load() -> void:
	var raw_tgt = SquadronState.get("pending_target_scene")
	var tgt: String = str(raw_tgt).strip_edges() if raw_tgt != null else ""
	if tgt.is_empty():
		tgt = "res://scenes/starfighter_battle.tscn"
	_target_scene = tgt
	_scene_loaded = false
	_load_done = false
	_load_failed = false
	_preload_queue.clear()
	_preload_inflight.clear()
	_preload_inflight_t0.clear()
	_preload_done = 0
	_prewarm_step = 0
	_prewarm_done = false
	_swap_hold_frames = 0
	_handoff_t = 0.0
	if not ResourceLoader.exists(_target_scene):
		_load_failed = true
		_load_done = true
		return
	var err: Error = ResourceLoader.load_threaded_request(_target_scene)
	if err != OK:
		_load_failed = true
		_load_done = true
		return
	if ShipCatalog.has_method("get_preload_paths_for_jump"):
		var raw_paths: Variant = ShipCatalog.call(
			"get_preload_paths_for_jump",
			str(SquadronState.selected_map_id),
			str(SquadronState.selected_faction),
			_target_scene,
			str(SquadronState.selected_mission_id)
		)
		if raw_paths is Array:
			for rp in (raw_paths as Array):
				var ps := str(rp)
				if not ps.is_empty() and ps != _target_scene:
					_preload_queue.append(ps)
	_preload_total = _preload_queue.size() + 1
	_pump_preload_requests()
	_load_started = true

func _pump_preload_requests() -> void:
	while _preload_inflight.size() < PRELOAD_MAX_CONCURRENT and not _preload_queue.is_empty():
		var next_p: String = _preload_queue.pop_front()
		if ResourceLoader.load_threaded_request(next_p) == OK:
			_preload_inflight.append(next_p)
			_preload_inflight_t0[next_p] = _elapsed
		else:
			_preload_done += 1

func _poll_threaded_load() -> void:
	if _load_done or not _load_started:
		return
	var scene_frac: float = 1.0 if _scene_loaded else 0.0
	if not _scene_loaded:
		var prog := []
		var st: ResourceLoader.ThreadLoadStatus = ResourceLoader.load_threaded_get_status(_target_scene, prog)
		if not prog.is_empty():
			scene_frac = clampf(float(prog[0]), 0.0, 1.0)
		if st == ResourceLoader.THREAD_LOAD_LOADED:
			var res := ResourceLoader.load_threaded_get(_target_scene)
			if res is PackedScene:
				_packed_target = res as PackedScene
			else:
				_load_failed = true
			_scene_loaded = true
			scene_frac = 1.0
		elif st == ResourceLoader.THREAD_LOAD_FAILED or st == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			_load_failed = true
			_scene_loaded = true
			scene_frac = 1.0

	# Harvest strictly 1 completed background resource per frame (single-stream avoids Godot 4 GLB thread lock)
	var harvested: int = 0
	var inflight_frac: float = 0.0
	var i: int = _preload_inflight.size() - 1
	while i >= 0:
		var p: String = _preload_inflight[i]
		var aprog := []
		var ast: ResourceLoader.ThreadLoadStatus = ResourceLoader.load_threaded_get_status(p, aprog)
		var age_s: float = _elapsed - float(_preload_inflight_t0.get(p, _elapsed))
		if ast == ResourceLoader.THREAD_LOAD_LOADED:
			if harvested < 1:
				var ares: Resource = ResourceLoader.load_threaded_get(p)
				if ares is PackedScene:
					ShipCatalog.cache_preloaded_scene(p, ares as PackedScene)
				elif ares is Texture2D:
					ShipCatalog.cache_preloaded_texture(p, ares as Texture2D)
					if CinemaFX.has_method("cache_preloaded_texture"):
						CinemaFX.cache_preloaded_texture(p, ares as Texture2D)
				_preload_inflight.remove_at(i)
				_preload_inflight_t0.erase(p)
				_preload_done += 1
				harvested += 1
			else:
				inflight_frac += 0.95
		elif ast == ResourceLoader.THREAD_LOAD_FAILED or ast == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE or age_s >= PRELOAD_ASSET_TIMEOUT_SEC:
			_preload_inflight.remove_at(i)
			_preload_inflight_t0.erase(p)
			_preload_done += 1
		elif not aprog.is_empty():
			inflight_frac += clampf(float(aprog[0]), 0.0, 0.95)
		i -= 1

	_pump_preload_requests()
	var assets_done: bool = _preload_queue.is_empty() and _preload_inflight.is_empty()
	if assets_done and not _prewarm_done and harvested == 0:
		if ShipCatalog.has_method("prewarm_procedural_step"):
			var more: bool = bool(ShipCatalog.call("prewarm_procedural_step", _prewarm_step))
			_prewarm_step += 1
			if not more:
				_prewarm_done = true
		else:
			_prewarm_done = true
	var prewarm_units: float = clampf(float(_prewarm_step) / 3.0, 0.0, 1.0)
	var completed_units: float = float(_preload_done) + scene_frac + inflight_frac + prewarm_units
	_load_progress = clampf(completed_units / float(maxi(1, _preload_total + 1)), 0.0, 1.0)
	if _scene_loaded and ((assets_done and _prewarm_done) or _elapsed >= 3.2):
		if not _prewarm_done and ShipCatalog.has_method("prewarm_procedural_step"):
			while ShipCatalog.call("prewarm_procedural_step", _prewarm_step):
				_prewarm_step += 1
			_prewarm_done = true
		_load_progress = 1.0
		_load_done = true

func _process(raw_delta: float) -> void:
	var delta: float = minf(raw_delta, 0.033)
	_elapsed += delta
	if _preview_mode:
		if _preview_phase == "starlines":
			_starlines_mat.set_shader_parameter("flow", 1.45)
		else:
			_place_wingmen_at(0.0)
		return

	if _transitioned:
		return

	_poll_threaded_load()
	_position_hero_camera(_elapsed)

	if _vortex_light != null and not _bursting:
		_vortex_light.light_energy = 1.75 + sin(_elapsed * 5.2) * 0.25

	if _status_bar_fill != null:
		var time_frac := clampf(_elapsed / MIN_CINEMATIC_TIME, 0.0, 1.0)
		var bar_frac := minf(time_frac, _load_progress if (_load_started and not _load_failed) else time_frac)
		if _bursting:
			bar_frac = 1.0
		_status_bar_fill.size.x = lerpf(_status_bar_fill.size.x, maxf(8.0, 240.0 * bar_frac), clampf(delta * 8.0, 0.0, 1.0))

	if not _bursting:
		_place_wingmen_at(0.0)
		if _elapsed >= MIN_CINEMATIC_TIME and _load_done:
			if raw_delta < 0.055:
				_post_load_settle_frames += 1
			else:
				_post_load_settle_frames = 0
			if _post_load_settle_frames >= 2 or _elapsed >= MIN_CINEMATIC_TIME + 0.50:
				_bursting = true
				_burst_t = 0.0
				_handoff_t = 0.0
	else:
		# Smooth mid-tunnel cobalt veil handoff BEFORE exit starlines begin:
		# HyperspaceArrival inside the battle scene finishes GPU warmup & collision baking
		# inside the live blue tunnel, then executes the 60 FPS starlines exit burst directly
		# into gameplay with ZERO freeze at the end of the lightjump!
		_burst_t += delta
		_handoff_t += delta
		var hp := clampf(_handoff_t / 0.24, 0.0, 1.0)
		_place_wingmen_at(0.0)
		if _vortex_light != null:
			_vortex_light.light_energy = lerpf(1.85, 2.35, hp)
		if _tunnel_audio != null:
			_tunnel_audio.volume_db = lerpf(-11.5, -18.0, hp)
		if SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(Color(0.04, 0.14, 0.42), smoothstep(0.0, 1.0, hp))
		if hp >= 1.0:
			if SquadronState.has_method("begin_scene_fade"):
				SquadronState.begin_scene_fade(Color(0.04, 0.14, 0.42), 1.0)
			_swap_hold_frames += 1
			if _swap_hold_frames >= 2:
				_finish_transition()

func _finish_transition() -> void:
	if _transitioned:
		return
	_transitioned = true
	if _tunnel_audio != null:
		_tunnel_audio.stop()
	if "arriving_from_hyperspace" in SquadronState:
		SquadronState.set("arriving_from_hyperspace", true)
	if _packed_target != null:
		if SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(Color(0.04, 0.14, 0.42), 1.0)
		get_tree().change_scene_to_packed(_packed_target)
	elif ResourceLoader.exists(_target_scene):
		if SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(Color(0.04, 0.14, 0.42), 1.0)
		SquadronState.go_to(_target_scene)
	else:
		if SquadronState.has_method("fade_out_scene_overlay"):
			SquadronState.fade_out_scene_overlay(0.35)
		SquadronState.go_to("res://scenes/main_menu.tscn")
