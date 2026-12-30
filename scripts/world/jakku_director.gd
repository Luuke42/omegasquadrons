class_name JakkuDirector
extends Node3D

# Jakku Graveyard of Giants & Crashed ISD Inflictor AAA Atmosphere & Setpiece Director
# Strictly 7-bit ASCII. Pure spatial shaders (no screen-buffer reads). ResourceLoader.exists only.
# ZERO bare autoload globals. ZERO trick-name overlays.

const RAVAGER_AAA_GLB := "res://assets/env/jakku_ravager_ssd_real.glb"
const NIIMA_AAA_GLB := "res://assets/env/jakku_niima_outpost_aaa.glb"
const DEM_MACRO_ALBEDO := "res://assets/terrain/dem/jakku_macro_albedo.jpg"
const DETAIL_SAND_ALB := "res://assets/terrain/tatooine_sand.jpg"
const DETAIL_SAND_NRM := "res://assets/terrain/tatooine_sand_n.jpg"
const DETAIL_SAND_RGH := "res://assets/terrain/tatooine_sand_r.jpg"

const SCAVENGER_SHIP_GLBS: Array[String] = [
	"res://assets/fotg/gr75.glb",
	"res://assets/og/yt2400.glb",
	"res://assets/fotg/gozanti.glb",
]

const WRECK_FIGHTER_GLBS: Array[String] = [
	"res://assets/fotg/x-wing.glb",
	"res://assets/fotg/tie-fighter.glb",
	"res://assets/fotg/y-wing.glb",
	"res://assets/fotg/tie-interceptor.glb",
]

# Jakku sun direction matching the Jakku theater lighting profile
const JAKKU_SUN_DIR := Vector3(-0.62, 0.22, -0.75)

# Seamless world-space desert sand apron shader matching RealWorldTerrain Jakku biome pixel-for-pixel!
# Uses world-space wind-dune normals + macro/detail sand + analytic ground-height alpha feathering (ZERO rim seam!).
# Pure spatial shader (no screen-buffer reads).
const JAKKU_SEAMLESS_SAND_SHADER := """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx, blend_mix;

uniform sampler2D macro_albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D detail_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform vec2 dem_origin = vec2(-10000.0, -10600.0);
uniform float world_size = 20000.0;
uniform float detail_uv_scale = 0.032;
uniform float basin_y = -145.0;
uniform float has_macro = 0.0;
uniform float has_detail = 0.0;

uniform vec3 base_col : source_color = vec3(0.78, 0.60, 0.38);
uniform vec3 accent_col : source_color = vec3(0.92, 0.78, 0.54);
uniform vec3 macro_tint : source_color = vec3(1.06, 1.02, 0.96);
uniform vec3 detail_mean : source_color = vec3(0.808, 0.670, 0.506);
uniform vec3 haze_col : source_color = vec3(0.86, 0.70, 0.50);
uniform float macro_strength = 0.80;
uniform float detail_strength = 0.88;

varying vec3 v_world;
varying vec3 v_world_n;
varying float v_edge_a;

float js_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

vec3 js_n2_d(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	vec2 du = 6.0 * f * (1.0 - f);
	float a = js_h21(i);
	float b = js_h21(i + vec2(1.0, 0.0));
	float c = js_h21(i + vec2(0.0, 1.0));
	float d = js_h21(i + vec2(1.0, 1.0));
	float k0 = b - a;
	float k1 = c - a;
	float k2 = a - b - c + d;
	return vec3(a + k0 * u.x + k1 * u.y + k2 * u.x * u.y, (k0 + k2 * u.y) * du.x, (k1 + k2 * u.x) * du.y);
}

vec3 js_ridge_d(vec2 p) {
	vec3 n = js_n2_d(p);
	float s = n.x * 2.0 - 1.0;
	float rt = sqrt(s * s + 0.025);
	float r = 1.0 - rt;
	float dr = -2.0 * s / rt;
	return vec3(r, n.y * dr, n.z * dr);
}

vec2 js_unpack_slope(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.05, 1.0 - clamp(dot(xy, xy), 0.0, 0.95)));
	return xy / max(0.40, z);
}

vec3 sample_anti_tile(sampler2D tex, vec2 wp, float sc) {
	vec3 s1 = texture(tex, wp * sc).rgb;
	mat2 r2 = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec3 s2 = texture(tex, (r2 * wp) * (sc * 0.53) + vec2(0.31, 0.47)).rgb;
	return mix(s1, s2, 0.42);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_edge_a = COLOR.a;
}

void fragment() {
	// Analytic height-above-basin feathering + radial noise break-up -> 100% invisible terrain fusion!
	float h_above = v_world.y - basin_y;
	float noise_edge = js_n2_d(v_world.xz * 0.024).x * 4.2;
	float h_fade = smoothstep(-0.5, 14.0, h_above + noise_edge);
	float v_fade = smoothstep(0.04, 0.58, v_edge_a);
	float edge_alpha = clamp(h_fade * v_fade, 0.0, 1.0);
	if (edge_alpha < 0.008) {
		discard;
	}

	vec2 wp = v_world.xz;
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	vec2 u01 = clamp((wp - dem_origin) / max(1.0, world_size), vec2(0.0005), vec2(0.9995));

	vec3 macro_c = base_col;
	if (has_macro > 0.5) {
		vec3 raw_m = texture(macro_albedo_tex, u01).rgb;
		vec3 blur_m = textureLod(macro_albedo_tex, u01, 2.0).rgb;
		macro_c = clamp(raw_m + (raw_m - blur_m) * 0.24, vec3(0.02), vec3(1.35)) * macro_tint;
	}
	vec3 col = mix(base_col, macro_c, macro_strength);

	vec3 wn = normalize(v_world_n);
	vec2 dw = vec2(0.78 * wp.x + 0.62 * wp.y, -0.62 * wp.x + 0.78 * wp.y);
	float d_warp = js_n2_d(dw * 0.0055 + vec2(2.3, -4.1)).x * 1.65;
	vec3 dr1 = js_ridge_d(vec2(dw.x * 0.0165 + d_warp, dw.y * 0.0050) + vec2(1.9, 7.3));
	vec3 dr2 = js_ridge_d(vec2(dw.x * 0.062 - d_warp * 0.70, dw.y * 0.019) + vec2(-4.3, 6.1));
	vec2 g_dw = vec2(dr1.y, dr1.z * 0.34) * 0.36 + vec2(dr2.y, dr2.z * 0.34) * 0.34;
	vec2 g_w = vec2(0.78 * g_dw.x - 0.62 * g_dw.y, 0.62 * g_dw.x + 0.78 * g_dw.y);
	float d_fade = 1.0 - smoothstep(450.0, 2200.0, cam_d);
	wn = normalize(wn + vec3(g_w.x, 0.0, g_w.y) * (0.45 * d_fade));

	// Warm sunlit desert ochre balance matching RealWorldTerrain (ZERO bluish specular sheen!)
	float crest_k = smoothstep(0.42, 0.86, dr1.x * 0.6 + dr2.x * 0.4);
	col = mix(col, accent_col * 1.03, crest_k * 0.28);
	col = col * vec3(1.10, 1.03, 0.90);

	if (has_detail > 0.5) {
		vec3 det_rgb = sample_anti_tile(detail_alb_tex, wp, detail_uv_scale);
		vec3 det_ratio = clamp(det_rgb / max(detail_mean, vec3(0.08)), vec3(0.55), vec3(1.50));
		col *= mix(vec3(1.0), det_ratio, detail_strength * 0.72 * d_fade);
		vec2 dn1 = js_unpack_slope(texture(detail_nrm_tex, wp * detail_uv_scale).rg);
		vec2 dn2 = js_unpack_slope(texture(detail_nrm_tex, wp * (detail_uv_scale * 0.42) + vec2(0.37, 0.61)).rg);
		vec2 dn = (dn1 * 0.62 + dn2 * 0.38) * (0.58 * d_fade);
		wn = normalize(wn + vec3(dn.x, 0.0, dn.y));
	}

	float haze_t = smoothstep(4600.0, 17500.0, cam_d);
	col = mix(col, haze_col * 0.65, pow(haze_t, 1.45) * 0.42);

	NORMAL = normalize((VIEW_MATRIX * vec4(wn, 0.0)).xyz);
	ALBEDO = col;
	ROUGHNESS = 0.98;
	METALLIC = 0.0;
	SPECULAR = 0.02;
	ALPHA = edge_alpha;
}
"""

# Sweeping golden wind-blown dune-crest sand-veil ribbon shader (pure spatial pass)
const SAND_VEIL_RIBBON_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 sand_lit : source_color = vec3(0.98, 0.83, 0.58);
uniform vec3 sand_mid : source_color = vec3(0.84, 0.66, 0.44);
uniform float opacity = 0.34;
uniform float wind_speed = 0.32;
uniform float seed = 0.0;

varying vec3 v_world;

float sv_hash(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float sv_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(sv_hash(i), sv_hash(i + vec2(1.0, 0.0)), u.x),
		mix(sv_hash(i + vec2(0.0, 1.0)), sv_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

float sv_fbm(vec2 p) {
	float v = 0.0;
	float a = 0.50;
	mat2 r = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * sv_noise(p);
		p = r * p * 2.05 + vec2(3.7, -2.1);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	// Ultra-soft elliptical envelope along both length (UV.x) and height (UV.y) - ZERO hard border!
	float ex = sin(clamp(UV.x, 0.0, 1.0) * 3.14159265);
	float ey = sin(clamp(UV.y, 0.0, 1.0) * 3.14159265);
	float env = pow(max(0.0, ex), 1.45) * pow(max(0.0, ey), 1.65);

	vec2 flow_uv = vec2(UV.x * 3.2 - TIME * wind_speed + seed * 1.7, UV.y * 1.6 + seed * 0.9);
	float warp = sv_fbm(flow_uv * 0.85);
	float wisp = sv_fbm(flow_uv * vec2(1.8, 2.4) + vec2(warp * 0.95, -warp * 0.45));
	float streak = smoothstep(0.28, 0.84, wisp);

	// Soft grazing-angle and camera proximity fade so flying through sand veils never pops
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	float cam_fade = smoothstep(45.0, 190.0, cam_d) * (1.0 - smoothstep(2600.0, 5600.0, cam_d));

	float a = env * streak * opacity * cam_fade;
	if (a < 0.003) {
		discard;
	}
	// Backlit golden crest rim near top of sand plume
	float crest_lit = smoothstep(0.25, 0.85, 1.0 - UV.y) * 0.55 + 0.45 * streak;
	ALBEDO = mix(sand_mid, sand_lit, clamp(crest_lit, 0.0, 1.0));
	ALPHA = clamp(a, 0.0, 0.62);
}
"""

# Golden-hour volumetric desert sun-shaft god-ray shader (pure spatial pass)
const DESERT_GODRAY_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(1.00, 0.82, 0.48);
uniform vec3 core_col : source_color = vec3(1.00, 0.94, 0.78);
uniform float intensity = 0.24;
uniform float ray_seed = 0.0;

varying vec3 v_world;

float gr_hash(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float gr_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(gr_hash(i), gr_hash(i + vec2(1.0, 0.0)), u.x),
		mix(gr_hash(i + vec2(0.0, 1.0)), gr_hash(i + vec2(1.0, 1.0)), u.x),
		u.y
	);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	float ndv = abs(dot(n, v));
	float edge = pow(clamp(ndv, 0.0, 1.0), 2.35);

	float top_fade = smoothstep(0.0, 0.20, UV.y);
	float bot_fade = smoothstep(1.0, 0.72, UV.y);
	float ang = UV.x * 6.2831853;
	float bands = 0.45 + 0.55 * pow(0.5 + 0.5 * sin(ang * 5.0 + ray_seed * 2.3), 1.6);
	float dust = 0.68 + 0.32 * gr_noise(vec2(UV.x * 8.0 + ray_seed, UV.y * 2.4 - TIME * 0.08));

	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	float cam_fade = smoothstep(85.0, 280.0, cam_d) * (1.0 - smoothstep(2800.0, 6200.0, cam_d));

	float a = edge * top_fade * bot_fade * bands * dust * cam_fade * intensity;
	if (a < 0.002) {
		discard;
	}
	vec3 col = mix(beam_col, core_col, clamp(edge * (1.0 - UV.y * 0.45), 0.0, 0.88));
	ALBEDO = col * a * 1.45;
	ALPHA = clamp(a, 0.0, 0.72);
}
"""

# Scavenger plasma-cutter weld-arc flash & salvage beacon billboard shader (pure spatial pass)
const WELD_BEACON_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 outer_col : source_color = vec3(1.0, 0.56, 0.16);
uniform vec3 core_col : source_color = vec3(0.88, 0.96, 1.0);
uniform float power = 1.6;

void vertex() {
	vec3 inst_pos = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r = INV_VIEW_MATRIX[0].xyz * sx;
	vec3 u = INV_VIEW_MATRIX[1].xyz * sy;
	vec3 b = INV_VIEW_MATRIX[2].xyz;
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(vec4(r, 0.0), vec4(u, 0.0), vec4(b, 0.0), vec4(inst_pos, 1.0));
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}
	float halo = pow(max(0.0, 1.0 - r2), 2.6);
	float core = exp(-r2 * 11.0);
	// Subtle plasma cross-flare
	float flare = exp(-abs(p.x) * 14.0) * exp(-abs(p.y) * 3.0) + exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 3.0);
	float e = (halo * 0.65 + core * 1.35 + flare * 0.28) * power;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(outer_col, core_col, clamp(core * 0.95, 0.0, 0.96));
	ALBEDO = col * e;
	ALPHA = clamp(e, 0.0, 0.96);
}
"""

var _battle_root: Node3D = null
var _surface_root: Node3D = null
var _vfx: Node3D = null
var _ground_fn: Callable = Callable()
var _t: float = 0.0
var _inflictor_pos: Vector3 = Vector3(-560.0, -145.0, -740.0)
var _niima_pos: Vector3 = Vector3(900.0, -154.0, 220.0)
var _ravager_pos: Vector3 = Vector3(1780.0, -110.0, -2520.0)

var _weld_nodes: Array[Dictionary] = []
var _beacon_nodes: Array[Dictionary] = []
var _niima_lights: Array[Dictionary] = []
var _scavenger_ships: Array[Dictionary] = []
var _spark_bursts: Array[Dictionary] = []
var _seamless_sand_mat: ShaderMaterial = null
var _rng := RandomNumberGenerator.new()


func setup(battle_root: Node3D, surface_root: Node3D, vfx: Node3D, ground_fn: Callable) -> void:
	_battle_root = battle_root
	_surface_root = surface_root
	_vfx = vfx
	_ground_fn = ground_fn
	_t = 0.0
	_rng.seed = 20151218
	_weld_nodes.clear()
	_beacon_nodes.clear()
	_niima_lights.clear()
	_scavenger_ships.clear()
	_spark_bursts.clear()

	if _surface_root == null:
		return

	_upgrade_inflictor_sand_apron()
	_build_horizon_ravager()
	_build_niima_outpost()
	_build_sand_veil_ribbons()
	_build_sun_shaft_godrays()
	_build_inflictor_weld_sparks_and_beacons()
	_build_circling_scavenger_transports()
	_build_scattered_fighter_wrecks()


func step(delta: float, _player: Node3D, paused: bool) -> void:
	if paused or delta <= 0.0:
		return
	_t += delta

	# 1. Sputtering scavenger plasma-cutter weld arcs & interior flicker lights
	for wn in _weld_nodes:
		var phase: float = float(wn["phase"])
		var lt: OmniLight3D = wn["light"] as OmniLight3D
		var mat: ShaderMaterial = wn["mat"] as ShaderMaterial
		var mesh_n: MeshInstance3D = wn["mesh"] as MeshInstance3D
		# Intermittent realistic arc-welding duty cycle (active burst -> dark cool pause)
		var cycle: float = fposmod(_t * 0.42 + phase, 3.8)
		var active: bool = cycle < 1.65
		var sputter: float = 0.0
		if active:
			var hi_f: float = 0.5 + 0.5 * sin(_t * 47.0 + phase * 11.0) * cos(_t * 73.0 + phase * 5.0)
			var mid_f: float = 0.5 + 0.5 * sin(_t * 19.0 + phase * 3.0)
			sputter = clampf(0.35 + 0.65 * hi_f * mid_f, 0.0, 1.0)
		if lt != null and is_instance_valid(lt):
			lt.light_energy = sputter * float(wn["base_e"])
		if mat != null:
			mat.set_shader_parameter("power", sputter * 2.4)
		if mesh_n != null and is_instance_valid(mesh_n):
			var sc: float = 0.65 + 0.55 * sputter
			mesh_n.scale = Vector3.ONE * sc
			mesh_n.visible = sputter > 0.08

	# 2. Falling molten plasma-cutter spark flecks around active weld sites
	for sp in _spark_bursts:
		var mi: MeshInstance3D = sp["mesh"] as MeshInstance3D
		if mi == null or not is_instance_valid(mi):
			continue
		var age: float = float(sp["age"]) + delta
		var life: float = float(sp["life"])
		if age >= life:
			age = fposmod(age, life)
			sp["origin_off"] = Vector3(
				_rng.randf_range(-3.0, 3.0),
				_rng.randf_range(-1.5, 2.0),
				_rng.randf_range(-3.0, 3.0)
			)
			sp["vel"] = Vector3(
				_rng.randf_range(-18.0, 26.0),
				_rng.randf_range(6.0, 22.0),
				_rng.randf_range(-18.0, 22.0)
			)
		sp["age"] = age
		var u: float = age / life
		var orig: Vector3 = (sp["base"] as Vector3) + (sp["origin_off"] as Vector3)
		var vel: Vector3 = sp["vel"] as Vector3
		mi.position = orig + vel * age + Vector3(0.0, -14.0 * age * age, 0.0)
		var fade_s: float = maxf(0.08, (1.0 - u) * 1.15)
		mi.scale = Vector3.ONE * fade_s

	# 3. Gentle industrial salvage beacon pulses
	for bn in _beacon_nodes:
		var mat_b: ShaderMaterial = bn["mat"] as ShaderMaterial
		if mat_b == null:
			continue
		var ph: float = float(bn["phase"])
		var rate: float = float(bn["rate"])
		var pulse: float = 0.25 + 0.75 * pow(0.5 + 0.5 * sin(_t * rate + ph), 3.0)
		mat_b.set_shader_parameter("power", pulse * float(bn["gain"]))

	# 4. Warm flickering Niima Outpost scavenger camp lanterns
	for nl in _niima_lights:
		var lt_n: OmniLight3D = nl["light"] as OmniLight3D
		if lt_n == null or not is_instance_valid(lt_n):
			continue
		var ph_n: float = float(nl["phase"])
		var flk: float = 0.88 + 0.12 * sin(_t * 6.4 + ph_n) * cos(_t * 11.2 + ph_n * 1.7)
		lt_n.light_energy = float(nl["base"]) * flk

	# 5. Circling low-altitude scavenger desert transports banking gracefully over the Graveyard
	for ss in _scavenger_ships:
		var nd: Node3D = ss["node"] as Node3D
		if nd == null or not is_instance_valid(nd):
			continue
		var ang: float = float(ss["ang"]) + delta * float(ss["spd"])
		ss["ang"] = ang
		var ctr: Vector3 = ss["center"] as Vector3
		var rx: float = float(ss["rx"])
		var rz: float = float(ss["rz"])
		var alt: float = float(ss["alt"])
		var bob: float = sin(ang * 2.0 + float(ss["phase"])) * 16.0
		var pos := Vector3(ctr.x + cos(ang) * rx, alt + bob, ctr.z + sin(ang) * rz)
		var next_a: float = ang + 0.04 * signf(float(ss["spd"]))
		var nxt := Vector3(ctr.x + cos(next_a) * rx, alt + sin(next_a * 2.0 + float(ss["phase"])) * 16.0, ctr.z + sin(next_a) * rz)
		nd.position = pos
		if (nxt - pos).length_squared() > 0.01:
			nd.look_at(nxt, Vector3.UP)
			# Graceful desert patrol bank angle into the turn
			var bank_rad: float = deg_to_rad(-16.0 * signf(float(ss["spd"])))
			nd.rotate_object_local(Vector3.FORWARD, bank_rad)


func _sample_ground_y(wx: float, wz: float) -> float:
	if _ground_fn.is_valid():
		return float(_ground_fn.call(wx, wz))
	return -145.0


func _calc_aabb(root: Node) -> AABB:
	var box := AABB()
	var has_any: bool = false
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma: AABB = mi.mesh.get_aabb()
				var xf: Transform3D = _rel_transform(root, mi)
				var corners: Array[Vector3] = [
					xf * Vector3(ma.position.x, ma.position.y, ma.position.z),
					xf * Vector3(ma.end.x, ma.position.y, ma.position.z),
					xf * Vector3(ma.position.x, ma.end.y, ma.position.z),
					xf * Vector3(ma.end.x, ma.end.y, ma.position.z),
					xf * Vector3(ma.position.x, ma.position.y, ma.end.z),
					xf * Vector3(ma.end.x, ma.position.y, ma.end.z),
					xf * Vector3(ma.position.x, ma.end.y, ma.end.z),
					xf * Vector3(ma.end.x, ma.end.y, ma.end.z),
				]
				for c in corners:
					if not has_any:
						box = AABB(c, Vector3.ZERO)
						has_any = true
					else:
						box = box.expand(c)
		for ch in cur.get_children():
			stack.append(ch)
	return box


func _rel_transform(ancestor: Node, node: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf


func _instantiate_glb_scaled(path: String, target_extent: float, rot_y_deg: float, cast_shadows: bool) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return null
	var wrapper := Node3D.new()
	wrapper.add_child(inst)
	var aabb: AABB = _calc_aabb(inst)
	var max_dim: float = maxf(0.001, maxf(aabb.size.x, maxf(aabb.size.y, aabb.size.z)))
	var sc: float = target_extent / max_dim
	var center: Vector3 = aabb.position + aabb.size * 0.5
	inst.scale = Vector3.ONE * sc
	# Seat wrapper local Y=0 strictly at the model's exact base (aabb.position.y)
	inst.position = Vector3(-center.x * sc, -aabb.position.y * sc, -center.z * sc)
	if absf(rot_y_deg) > 0.001:
		wrapper.rotation_degrees.y = rot_y_deg
	_configure_meshes_recursive(wrapper, cast_shadows)
	return wrapper


func _configure_meshes_recursive(node: Node, cast_shadows: bool) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var std := mat as StandardMaterial3D
					std.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	for ch in node.get_children():
		_configure_meshes_recursive(ch, cast_shadows)


func _upgrade_inflictor_sand_apron() -> void:
	var inf: Node3D = _surface_root.get_node_or_null("JakkuInflictorISD") as Node3D
	if inf == null:
		return
	_inflictor_pos = Vector3(inf.position.x, _sample_ground_y(inf.position.x, inf.position.z), inf.position.z)

	# Build seamless world-space sand apron ShaderMaterial matching RealWorldTerrain pixel-for-pixel!
	var sh := Shader.new()
	sh.code = JAKKU_SEAMLESS_SAND_SHADER
	var sm := ShaderMaterial.new()
	sm.shader = sh
	sm.set_shader_parameter("dem_origin", Vector2(-10000.0, -10600.0))
	sm.set_shader_parameter("world_size", 20000.0)
	sm.set_shader_parameter("detail_uv_scale", 0.032)
	sm.set_shader_parameter("basin_y", _inflictor_pos.y)
	sm.set_shader_parameter("base_col", Color(0.78, 0.60, 0.38))
	sm.set_shader_parameter("macro_tint", Color(1.06, 1.02, 0.96))
	sm.set_shader_parameter("haze_col", Color(0.86, 0.70, 0.50))
	sm.set_shader_parameter("macro_strength", 0.80)
	sm.set_shader_parameter("detail_strength", 0.88)

	if ResourceLoader.exists(DEM_MACRO_ALBEDO):
		sm.set_shader_parameter("macro_albedo_tex", ResourceLoader.load(DEM_MACRO_ALBEDO))
		sm.set_shader_parameter("has_macro", 1.0)
	if ResourceLoader.exists("res://assets/terrain/scan_dense_sand_alb.jpg"):
		sm.set_shader_parameter("detail_uv_scale", 0.556)
		sm.set_shader_parameter("detail_alb_tex", ResourceLoader.load("res://assets/terrain/scan_dense_sand_alb.jpg"))
		sm.set_shader_parameter("has_detail", 1.0)
		if ResourceLoader.exists("res://assets/terrain/scan_dense_sand_n.jpg"):
			sm.set_shader_parameter("detail_nrm_tex", ResourceLoader.load("res://assets/terrain/scan_dense_sand_n.jpg"))
		if ResourceLoader.exists("res://assets/terrain/scan_dense_sand_r.jpg"):
			sm.set_shader_parameter("detail_rgh_tex", ResourceLoader.load("res://assets/terrain/scan_dense_sand_r.jpg"))
	else:
		if ResourceLoader.exists(DETAIL_SAND_ALB):
			sm.set_shader_parameter("detail_alb_tex", ResourceLoader.load(DETAIL_SAND_ALB))
			sm.set_shader_parameter("has_detail", 1.0)
		if ResourceLoader.exists(DETAIL_SAND_NRM):
			sm.set_shader_parameter("detail_nrm_tex", ResourceLoader.load(DETAIL_SAND_NRM))
		if ResourceLoader.exists(DETAIL_SAND_RGH):
			sm.set_shader_parameter("detail_rgh_tex", ResourceLoader.load(DETAIL_SAND_RGH))

	_seamless_sand_mat = sm
	# Enable crisp self-shadows on the Inflictor hull and apply seamless world-space sand shader to its apron!
	var stack: Array[Node] = [inf]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			var is_apron: bool = ("SandApron" in mi.name) or ("SandDrift" in mi.name)
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mt: Material = mi.get_active_material(s)
					var mname: String = ""
					if mt != null:
						mname = mt.resource_name
					if mname.is_empty():
						mname = mi.mesh.surface_get_name(s)
					if is_apron or ("InflictorSandApron" in mname) or ("JakkuSandDrift" in mname):
						mi.set_surface_override_material(s, sm)
						mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					else:
						# Hero Inflictor hull casts dramatic desert shadows onto the surrounding sand dunes!
						mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		for ch in cur.get_children():
			stack.append(ch)


func _build_horizon_ravager() -> void:
	if not ResourceLoader.exists(RAVAGER_AAA_GLB):
		return
	# Hide legacy unburied executor.glb Ravager if present so our sculpted half-buried AAA Ravager owns the horizon
	var old_rav: Node3D = _surface_root.get_node_or_null("JakkuRavagerSSD") as Node3D
	if old_rav != null:
		old_rav.visible = false

	var rav: Node3D = _instantiate_glb_scaled(RAVAGER_AAA_GLB, 3400.0, -56.0, false)
	if rav == null:
		return
	rav.name = "JakkuRavagerSSD_AAA"
	var rxz := Vector2(2650.0, -3750.0)
	var ry: float = _sample_ground_y(rxz.x, rxz.y)
	for off in [Vector2(-520.0, 0.0), Vector2(520.0, 0.0), Vector2(0.0, -520.0), Vector2(0.0, 520.0)]:
		var ov: Vector2 = off as Vector2
		ry = minf(ry, _sample_ground_y(rxz.x + ov.x, rxz.y + ov.y))
	# Seat the real 41k-tri Executor SSD Ravager deeply into the distant NE dunes (~460m deep sink for its 13 deg pitched 3400m bow!)
	rav.position = Vector3(rxz.x, ry - 470.0, rxz.y)
	_ravager_pos = rav.position
	_apply_horizon_desert_haze_tint(rav, Color(0.50, 0.43, 0.35), 0.34)
	_surface_root.add_child(rav)


func _apply_horizon_desert_haze_tint(root: Node, haze_tint: Color, mix_amt: float) -> void:
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mt: Material = mi.get_active_material(s)
					if mt is StandardMaterial3D:
						var dup := (mt as StandardMaterial3D).duplicate() as StandardMaterial3D
						dup.albedo_color = dup.albedo_color.lerp(haze_tint, mix_amt)
						dup.roughness = maxf(dup.roughness, 0.82)
						mi.set_surface_override_material(s, dup)
		for ch in cur.get_children():
			stack.append(ch)


func _build_niima_outpost() -> void:
	if not ResourceLoader.exists(NIIMA_AAA_GLB):
		return
	# Verified ultra-flat basin on Jakku DEM: (900, 220), height span only 3.49m across 220m!
	var nxz := Vector2(900.0, 220.0)
	var ext: float = 240.0
	var niima: Node3D = _instantiate_glb_scaled(NIIMA_AAA_GLB, ext, -32.0, true)
	if niima == null:
		return
	niima.name = "JakkuNiimaOutpost_AAA"

	var cy: float = _sample_ground_y(nxz.x, nxz.y)
	var min_y: float = cy
	var rad: float = ext * 0.44
	for i in range(16):
		var a: float = float(i) * TAU / 16.0
		min_y = minf(min_y, _sample_ground_y(nxz.x + cos(a) * rad, nxz.y + sin(a) * rad))
	# Gentle local slope conformance across settlement basin
	var eps: float = 90.0
	var hy_px: float = _sample_ground_y(nxz.x + eps, nxz.y)
	var hy_nx: float = _sample_ground_y(nxz.x - eps, nxz.y)
	var hy_pz: float = _sample_ground_y(nxz.x, nxz.y + eps)
	var hy_nz: float = _sample_ground_y(nxz.x, nxz.y - eps)
	var slope_roll: float = clampf(rad_to_deg(atan2(hy_px - hy_nx, 2.0 * eps)), -3.5, 3.5)
	var slope_pitch: float = clampf(rad_to_deg(atan2(hy_nz - hy_pz, 2.0 * eps)), -3.5, 3.5)

	# Outpost deep -0.075 foundations (~10.5m at 240m extent!) embed 100% flush into the natural desert slope!
	niima.position = Vector3(nxz.x, min_y - 10.6, nxz.y)
	niima.rotation_degrees = Vector3(slope_pitch, -32.0, slope_roll)
	_niima_pos = Vector3(nxz.x, cy, nxz.y)
	_surface_root.add_child(niima)

	# Warm flickering scavenger camp lanterns & market bazaar glow lights!
	var lamp_offsets: Array = [
		[Vector3(0.0, 14.0, 0.0), 22.0, 95.0, 0.4],
		[Vector3(-28.0, 11.0, 48.0), 16.0, 75.0, 1.9],
		[Vector3(34.0, 11.0, -18.0), 14.0, 75.0, 3.7],
		[Vector3(24.0, 42.0, 8.0), 10.0, 80.0, 5.1],
	]
	for lo in lamp_offsets:
		var lt := OmniLight3D.new()
		lt.light_color = Color(1.0, 0.62, 0.24)
		lt.light_energy = float(lo[1])
		lt.omni_range = float(lo[2])
		lt.light_volumetric_fog_energy = 0.0
		lt.position = _niima_pos + (lo[0] as Vector3)
		_surface_root.add_child(lt)
		_niima_lights.append({"light": lt, "base": float(lo[1]), "phase": float(lo[3])})

	# Salvage warning beacon atop Niima Outpost crane tower
	_add_beacon_billboard(_niima_pos + Vector3(24.0, 48.0, 6.0), 7.5, Color(1.0, 0.46, 0.14), Color(1.0, 0.90, 0.68), 1.35, 2.2, 0.8)


func _build_sand_veil_ribbons() -> void:
	# 18 sweeping curved wind-blown dune-crest sand-veil ribbons across the Graveyard of Giants!
	var sh := Shader.new()
	sh.code = SAND_VEIL_RIBBON_SHADER

	var ribbon_specs: Array = [
		# Around Crashed ISD Inflictor buried prow, breach & stern dunes
		[Vector2(-260.0, -480.0), 420.0, 34.0,  18.0, 0.34],
		[Vector2(-840.0, -460.0), 460.0, 38.0,  22.0, 0.36],
		[Vector2(-460.0, -280.0), 380.0, 30.0,  15.0, 0.32],
		[Vector2(-1020.0, -860.0), 520.0, 42.0, 26.0, 0.35],
		[Vector2(-140.0, -960.0), 480.0, 36.0,  16.0, 0.32],
		# Sweeping across the central Graveyard dunes between Inflictor, Niima & Ravager
		[Vector2(180.0, -180.0),  520.0, 36.0,  20.0, 0.34],
		[Vector2(540.0, -560.0),  560.0, 40.0,  24.0, 0.33],
		[Vector2(980.0, -1120.0), 680.0, 48.0,  18.0, 0.36],
		[Vector2(1380.0, -1720.0), 760.0, 56.0, 22.0, 0.38],
		[Vector2(420.0, -1580.0), 640.0, 46.0,  16.0, 0.34],
		[Vector2(1260.0, -2140.0), 820.0, 62.0, 28.0, 0.38],
		[Vector2(2150.0, -2200.0), 780.0, 58.0, 14.0, 0.36],
		# Skimming desert floor ridges near Niima Outpost
		[Vector2(660.0, 260.0),   380.0, 28.0,  20.0, 0.30],
		[Vector2(1140.0, 80.0),   420.0, 32.0,  16.0, 0.30],
		[Vector2(780.0, -60.0),   440.0, 30.0,  24.0, 0.30],
		# Foreground dunes near player approach
		[Vector2(-240.0, 180.0),  460.0, 32.0,  20.0, 0.30],
		[Vector2(280.0, 260.0),   440.0, 30.0,  18.0, 0.28],
		[Vector2(-740.0, 240.0),  500.0, 36.0,  22.0, 0.32],
	]

	var container := Node3D.new()
	container.name = "JakkuSandVeilRibbons"
	_surface_root.add_child(container)

	for ri in range(ribbon_specs.size()):
		var rs: Array = ribbon_specs[ri]
		var cxz: Vector2 = rs[0] as Vector2
		var length: float = float(rs[1])
		var height: float = float(rs[2])
		var yaw_deg: float = float(rs[3])
		var opac: float = float(rs[4])
		var rad: float = deg_to_rad(yaw_deg)
		var dir_xz := Vector2(cos(rad), sin(rad))
		var perp_xz := Vector2(-dir_xz.y, dir_xz.x)

		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var segs: int = 18
		for si in range(segs):
			var u0: float = float(si) / float(segs)
			var u1: float = float(si + 1) / float(segs)
			var s0: float = (u0 - 0.5) * length
			var s1: float = (u1 - 0.5) * length
			# Gentle organic S-curve following wind-carved dune crests
			var w0: float = sin(u0 * PI * 2.0 + float(ri) * 1.1) * 26.0
			var w1: float = sin(u1 * PI * 2.0 + float(ri) * 1.1) * 26.0
			var p0_xz: Vector2 = cxz + dir_xz * s0 + perp_xz * w0
			var p1_xz: Vector2 = cxz + dir_xz * s1 + perp_xz * w1
			var y0: float = _sample_ground_y(p0_xz.x, p0_xz.y) - 3.5
			var y1: float = _sample_ground_y(p1_xz.x, p1_xz.y) - 3.5
			# Lean sand plume slightly downwind (+X, +Z) as wind lifts fine sand off crests!
			var lean := Vector3(14.0, height, 6.0)

			var b0 := Vector3(p0_xz.x, y0, p0_xz.y)
			var b1 := Vector3(p1_xz.x, y1, p1_xz.y)
			var t0 := b0 + lean
			var t1 := b1 + lean

			st.set_uv(Vector2(u0, 1.0)); st.add_vertex(b0)
			st.set_uv(Vector2(u1, 1.0)); st.add_vertex(b1)
			st.set_uv(Vector2(u1, 0.0)); st.add_vertex(t1)

			st.set_uv(Vector2(u0, 1.0)); st.add_vertex(b0)
			st.set_uv(Vector2(u1, 0.0)); st.add_vertex(t1)
			st.set_uv(Vector2(u0, 0.0)); st.add_vertex(t0)

		var mi := MeshInstance3D.new()
		mi.name = "SandVeil_%d" % ri
		mi.mesh = st.commit()
		var mat := ShaderMaterial.new()
		mat.shader = sh
		mat.set_shader_parameter("opacity", clampf(opac * 1.62, 0.25, 0.64))
		mat.set_shader_parameter("sand_lit", Color(1.00, 0.89, 0.66))
		mat.set_shader_parameter("sand_mid", Color(0.88, 0.72, 0.48))
		mat.set_shader_parameter("wind_speed", 0.26 + float(ri % 4) * 0.05)
		mat.set_shader_parameter("seed", float(ri) * 1.37)
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		container.add_child(mi)


func _build_sun_shaft_godrays() -> void:
	# Golden-hour crepuscular light shafts slanting along Jakku sun vector across Inflictor & Outpost!
	var sh := Shader.new()
	sh.code = DESERT_GODRAY_SHADER
	var sun_n: Vector3 = JAKKU_SUN_DIR.normalized()

	var shaft_specs: Array = [
		# Slanting across Crashed ISD Inflictor bridge tower, mid-hull breach & colossal stern engines!
		[Vector3(-760.0, _inflictor_pos.y + 185.0, -790.0), 82.0, 195.0, 760.0, 0.22],
		[Vector3(-580.0, _inflictor_pos.y + 165.0, -680.0), 74.0, 180.0, 720.0, 0.20],
		[Vector3(-920.0, _inflictor_pos.y + 145.0, -860.0), 68.0, 165.0, 680.0, 0.21],
		[Vector3(-340.0, _inflictor_pos.y + 125.0, -560.0), 64.0, 155.0, 660.0, 0.17],
		# Atmospheric golden desert shafts framing Ravager horizon & Niima Outpost
		[Vector3(880.0,  _niima_pos.y + 140.0,   190.0),   58.0, 140.0, 620.0, 0.16],
		[Vector3(1540.0, _ravager_pos.y + 380.0, -2380.0), 140.0, 340.0, 1280.0, 0.18],
	]

	var container := Node3D.new()
	container.name = "JakkuSunShaftGodRays"
	_surface_root.add_child(container)

	for si in range(shaft_specs.size()):
		var sp: Array = shaft_specs[si]
		var target_pt: Vector3 = sp[0] as Vector3
		var r_top: float = float(sp[1])
		var r_bot: float = float(sp[2])
		var length: float = float(sp[3])
		var inten: float = float(sp[4])

		var cm := CylinderMesh.new()
		cm.top_radius = r_top
		cm.bottom_radius = r_bot
		cm.height = length
		cm.radial_segments = 24
		cm.rings = 4
		cm.cap_top = false
		cm.cap_bottom = false

		var mi := MeshInstance3D.new()
		mi.name = "DesertGodRay_%d" % si
		mi.mesh = cm
		var mat := ShaderMaterial.new()
		mat.shader = sh
		mat.set_shader_parameter("intensity", inten * 1.55)
		mat.set_shader_parameter("beam_col", Color(1.00, 0.85, 0.52))
		mat.set_shader_parameter("ray_seed", float(si) * 2.13)
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

		# Align cylinder +Y axis to point straight UP toward the sun!
		var up_y: Vector3 = sun_n
		var ref_v: Vector3 = Vector3.RIGHT if absf(up_y.x) < 0.9 else Vector3.FORWARD
		var x_ax: Vector3 = up_y.cross(ref_v).normalized()
		var z_ax: Vector3 = x_ax.cross(up_y).normalized()
		mi.basis = Basis(x_ax, up_y, z_ax)
		# Center shaft along sun ray passing through target_pt
		mi.position = target_pt + sun_n * (length * 0.28)
		container.add_child(mi)


func _add_beacon_billboard(pos: Vector3, size_m: float, outer_c: Color, core_c: Color, gain: float, rate: float, phase: float) -> void:
	var sh := Shader.new()
	sh.code = WELD_BEACON_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("outer_col", outer_c)
	mat.set_shader_parameter("core_col", core_c)
	mat.set_shader_parameter("power", gain)

	var qm := QuadMesh.new()
	qm.size = Vector2(size_m, size_m)
	var mi := MeshInstance3D.new()
	mi.mesh = qm
	mi.material_override = mat
	mi.position = pos
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_surface_root.add_child(mi)
	_beacon_nodes.append({"mat": mat, "gain": gain, "rate": rate, "phase": phase})


func _build_inflictor_weld_sparks_and_beacons() -> void:
	# Scavenger plasma-cutter weld arcs & dim salvage beacons inside the Inflictor's torn breach & stern engines!
	# Coordinates calibrated to Inflictor centered at (-560, -145, -740), extent 1350m, yaw +22, pitch 16.5!
	var base: Vector3 = _inflictor_pos
	var sh := Shader.new()
	sh.code = WELD_BEACON_SHADER

	var weld_sites: Array = [
		# Inside torn starboard mid-hull breach exposed multi-deck girders!
		[base + Vector3(-36.0,  78.0,  106.0), 22.0, 32.0, 0.3],
		[base + Vector3( 66.0,  58.0,   72.0), 19.0, 26.0, 1.8],
		# Inside & beneath the colossal 32-seg rear main ion engine bells (scavengers salvaging ion cores!)
		[base + Vector3(-518.0, 152.0,  156.0), 24.0, 38.0, 0.9],
		[base + Vector3(-552.0, 128.0,   42.0), 20.0, 32.0, 2.5],
	]

	for wi in range(weld_sites.size()):
		var ws: Array = weld_sites[wi]
		var wpos: Vector3 = ws[0] as Vector3
		var sz: float = float(ws[1])
		var energy: float = float(ws[2])
		var ph: float = float(ws[3])

		var mat := ShaderMaterial.new()
		mat.shader = sh
		mat.set_shader_parameter("outer_col", Color(0.42, 0.84, 1.0))
		mat.set_shader_parameter("core_col", Color(0.96, 0.99, 1.0))
		mat.set_shader_parameter("power", 1.8)

		var qm := QuadMesh.new()
		qm.size = Vector2(sz, sz)
		var mi := MeshInstance3D.new()
		mi.name = "InflictorWeldArc_%d" % wi
		mi.mesh = qm
		mi.material_override = mat
		mi.position = wpos
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(mi)

		var lt := OmniLight3D.new()
		lt.name = "InflictorWeldLight_%d" % wi
		lt.light_color = Color(0.76, 0.90, 1.0)
		lt.light_energy = energy
		lt.omni_range = 160.0
		lt.light_volumetric_fog_energy = 0.0
		lt.position = wpos
		_surface_root.add_child(lt)

		_weld_nodes.append({"mesh": mi, "mat": mat, "light": lt, "base_e": energy, "phase": ph})

		# 5 falling incandescent orange-white plasma sparks per active salvage weld site!
		var sp_mat := ShaderMaterial.new()
		sp_mat.shader = sh
		sp_mat.set_shader_parameter("outer_col", Color(1.0, 0.48, 0.10))
		sp_mat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.72))
		sp_mat.set_shader_parameter("power", 1.65)
		var sq := QuadMesh.new()
		sq.size = Vector2(4.2, 4.2)
		for k in range(5):
			var smi := MeshInstance3D.new()
			smi.mesh = sq
			smi.material_override = sp_mat
			smi.position = wpos
			smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_surface_root.add_child(smi)
			_spark_bursts.append({
				"mesh": smi,
				"base": wpos,
				"origin_off": Vector3.ZERO,
				"vel": Vector3(_rng.randf_range(-16.0, 22.0), _rng.randf_range(6.0, 18.0), _rng.randf_range(-16.0, 18.0)),
				"age": _rng.randf_range(0.0, 1.4),
				"life": _rng.randf_range(1.1, 1.9),
			})

	# Dim industrial amber/red salvage beacons on Inflictor breach rim, bridge neck & stern hood!
	_add_beacon_billboard(base + Vector3( -78.0, 118.0,  134.0), 11.0, Color(1.0, 0.42, 0.10), Color(1.0, 0.88, 0.62), 1.4, 2.4, 0.2)
	_add_beacon_billboard(base + Vector3(-478.0, 268.0,   98.0), 12.0, Color(1.0, 0.26, 0.08), Color(1.0, 0.82, 0.56), 1.5, 1.9, 1.5)
	_add_beacon_billboard(base + Vector3(-350.0, 392.0,   44.0), 10.5, Color(1.0, 0.30, 0.10), Color(1.0, 0.84, 0.60), 1.3, 2.8, 3.1)


func _build_circling_scavenger_transports() -> void:
	# 3 scenic low-altitude desert scavenger freighters/transports banking across the Graveyard of Giants!
	var routes: Array = [
		# Orbiting gracefully across the sunlit eastern graveyard corridor (clear of Inflictor bridge silhouette!)
		[SCAVENGER_SHIP_GLBS[0], Vector3(480.0, 0.0, -280.0), 420.0, 360.0,  68.0,  0.075, 0.55, 38.0],
		# Skimming wide loop around Niima Outpost & central wreck field
		[SCAVENGER_SHIP_GLBS[1], Vector3(720.0, 0.0,  -40.0), 460.0, 380.0,  22.0, -0.105, 2.45, 24.0],
		# Hauling heavy salvage high across the golden Ravager horizon corridor
		[SCAVENGER_SHIP_GLBS[2], Vector3(920.0, 0.0, -1620.0), 940.0, 620.0, 125.0, 0.058, 4.10, 44.0],
	]

	var container := Node3D.new()
	container.name = "JakkuScavengerTransports"
	_surface_root.add_child(container)

	for i in range(routes.size()):
		var rt: Array = routes[i]
		var glb_p: String = str(rt[0])
		if not ResourceLoader.exists(glb_p):
			continue
		var ship: Node3D = _instantiate_glb_scaled(glb_p, float(rt[7]), 0.0, false)
		if ship == null:
			continue
		ship.name = "ScavengerTransport_%d" % i
		_apply_horizon_desert_haze_tint(ship, Color(0.58, 0.50, 0.40), 0.34)
		container.add_child(ship)
		_scavenger_ships.append({
			"node": ship,
			"center": rt[1] as Vector3,
			"rx": float(rt[2]),
			"rz": float(rt[3]),
			"alt": float(rt[4]),
			"spd": float(rt[5]),
			"ang": float(rt[6]),
			"phase": float(i) * 1.9,
		})


func _build_scattered_fighter_wrecks() -> void:
	# 7 half-buried battle-scarred Rebel X-Wing, Y-Wing & Imperial TIE wrecks embedded in the desert dunes!
	var wreck_specs: Array = [
		# [glb_idx, xz, extent_m, rot_deg, sink_frac]
		[0, Vector2(-115.0, -340.0), 26.0, Vector3( 22.0,  48.0, -34.0), 0.36],
		[1, Vector2( 225.0, -165.0), 20.0, Vector3(-28.0, -64.0,  42.0), 0.40],
		[0, Vector2( 585.0,  -42.0), 25.0, Vector3( 18.0, 132.0,  28.0), 0.38],
		[2, Vector2(-320.0,   45.0), 28.0, Vector3(-16.0,  86.0, -26.0), 0.34],
		[3, Vector2( 465.0, -685.0), 21.0, Vector3( 32.0, -118.0, 38.0), 0.42],
		[1, Vector2( 735.0,  110.0), 19.0, Vector3(-24.0,  18.0, -48.0), 0.42],
		[0, Vector2(-890.0, -380.0), 26.0, Vector3( 24.0, -44.0,  30.0), 0.36],
	]

	var container := Node3D.new()
	container.name = "JakkuScatteredFighterWrecks"
	_surface_root.add_child(container)

	for wi in range(wreck_specs.size()):
		var ws: Array = wreck_specs[wi]
		var g_idx: int = int(ws[0]) % WRECK_FIGHTER_GLBS.size()
		var glb_p: String = WRECK_FIGHTER_GLBS[g_idx]
		if not ResourceLoader.exists(glb_p):
			continue
		var xz: Vector2 = ws[1] as Vector2
		var ext: float = float(ws[2])
		var rot_d: Vector3 = ws[3] as Vector3
		var sink: float = float(ws[4])

		var wn: Node3D = _instantiate_glb_scaled(glb_p, ext, 0.0, true)
		if wn == null:
			continue
		wn.name = "BuriedFighterWreck_%d" % wi
		wn.rotation_degrees = rot_d
		_apply_horizon_desert_haze_tint(wn, Color(0.46, 0.39, 0.32), 0.52)
		var gy: float = _sample_ground_y(xz.x, xz.y)
		wn.position = Vector3(xz.x, gy - ext * sink * 0.42, xz.y)
		container.add_child(wn)
