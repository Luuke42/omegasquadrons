class_name AtmosphereTransition
extends Node3D

# Seamless zero-loading-screen Orbit <-> Upper Atmosphere (Re-Entry) <-> 3D Cloud Deck <-> Surface controller.
#Strictly 7-bit ASCII.

const CLOUD_DECK_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, fog_disabled;

uniform sampler2D cloud_sea_tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec3 top_col : source_color = vec3(1.0, 0.99, 0.96);
uniform vec3 shadow_col : source_color = vec3(0.32, 0.52, 0.74);
uniform vec3 sun_tint : source_color = vec3(1.0, 0.94, 0.78);
uniform vec3 sun_dir = vec3(-0.32, 0.44, -0.84);
uniform float density = 0.78;
uniform float world_size = 15000.0;
uniform float layer_seed = 0.0;
uniform vec2 clearing_center = vec2(0.0, -450.0);
uniform float clearing_radius = 620.0;
uniform float clearing_strength = 0.72;
uniform float global_alpha = 1.0;

varying vec3 v_world;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 wp = v_world.xz;
	vec2 drift = vec2(TIME * 4.2 + layer_seed * 240.0, TIME * 2.2 - layer_seed * 170.0);
	vec2 p1 = (wp + drift) * 0.00028;
	float cs = 0.848048;
	float sn = 0.529919;
	vec2 rp = vec2(p1.x * cs - p1.y * sn, p1.x * sn + p1.y * cs);
	vec2 p2 = rp * 2.15 + vec2(layer_seed * 0.31, -layer_seed * 0.23);

	vec3 t1 = texture(cloud_sea_tex, p1).rgb;
	vec3 t2 = texture(cloud_sea_tex, p2).rgb;
	float h1 = dot(t1, vec3(0.299, 0.587, 0.114));
	float h2 = dot(t2, vec3(0.299, 0.587, 0.114));
	float raw = clamp(h1 * 0.68 + h2 * 0.32, 0.0, 1.0);

	vec2 sd = normalize(sun_dir.xz + vec2(0.0001));
	float h_sun = dot(texture(cloud_sea_tex, p1 + sd * 0.022).rgb, vec3(0.299, 0.587, 0.114));
	float lit = clamp((h1 - h_sun) * 3.4 + 0.56, 0.0, 1.0);
	lit = smoothstep(0.10, 0.92, lit);

	float rad = length(wp) / max(1.0, world_size * 0.48);
	float edge_fade = 1.0 - smoothstep(0.20, 0.72, rad);

	float eye_dist = length(wp - clearing_center);
	float eye = smoothstep(clearing_radius * 0.40, clearing_radius * 1.18, eye_dist);
	float eye_mask = mix(1.0, eye, clearing_strength);

	float thresh = clamp(0.48 - density * 0.32, 0.10, 0.46);
	float mask = smoothstep(thresh, thresh + 0.26, raw) * edge_fade * eye_mask;
	float cam_y_fade = smoothstep(6.0, 34.0, abs(CAMERA_POSITION_WORLD.y - v_world.y));

	vec3 ccol = mix(shadow_col * 0.72, top_col * 1.10, clamp(lit * 0.62 + raw * 0.42, 0.0, 1.0));
	vec3 view_dir = normalize(v_world - CAMERA_POSITION_WORLD);
	float fwd_scat = pow(max(dot(view_dir, normalize(sun_dir)), 0.0), 4.2);
	ccol += sun_tint * (fwd_scat * 0.44 + smoothstep(0.62, 0.92, raw) * lit * 0.28);
	ccol = mix(ccol, top_col * 0.94, smoothstep(0.22, 0.70, rad));

	ALBEDO = ccol;
	ALPHA = clamp(mask * cam_y_fade * global_alpha * 0.96, 0.0, 0.96);
}
"""

const REENTRY_PLASMA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform float intensity = 0.0;
uniform vec3 core_col : source_color = vec3(1.0, 0.95, 0.76);
uniform vec3 mid_col : source_color = vec3(1.0, 0.44, 0.08);
uniform vec3 edge_col : source_color = vec3(0.95, 0.12, 0.04);
uniform float mode = 0.0;

varying vec3 v_world;

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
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
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float turb = n2(vec2(UV.x * 12.0, UV.y * 6.0 - TIME * 16.0)) * 0.62 + n2(vec2(UV.x * 26.0, UV.y * 14.0 - TIME * 28.0)) * 0.38;
	float shape = 0.0;
	float heat_mix = 0.0;
	if (mode < 0.5) {
		// Ultra-soft feathered nose/leading-edge plasma sheet (ZERO hard silhouette edge!)
		float u_c = 1.0 - abs(UV.x * 2.0 - 1.0);
		float v_fade = smoothstep(0.0, 0.22, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 1.65);
		float wisp = smoothstep(0.20, 0.88, turb + u_c * 0.38);
		shape = pow(clamp(u_c, 0.0, 1.0), 2.1) * v_fade * wisp;
		heat_mix = clamp(pow(clamp(1.0 - UV.y, 0.0, 1.0), 1.1) * 0.72 + u_c * 0.36, 0.0, 1.0);
	} else if (mode < 1.5) {
		// Delicate feathered wingtip fire/ionization ribbon
		float across = 1.0 - abs(UV.x * 2.0 - 1.0);
		float along = smoothstep(0.0, 0.14, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 2.2);
		shape = pow(clamp(across, 0.0, 1.0), 2.4) * along * (0.48 + turb * 0.92);
		heat_mix = clamp((1.0 - UV.y) * 0.80 + across * 0.25, 0.0, 1.0);
	} else {
		// Soft tapered airflow / spark / cloud-mist streak (zero hard rectangle!)
		float across = 1.0 - abs(UV.x * 2.0 - 1.0);
		float along = sin(clamp(UV.y, 0.0, 1.0) * 3.14159265);
		shape = pow(clamp(across, 0.0, 1.0), 2.2) * pow(clamp(along, 0.0, 1.0), 1.65);
		heat_mix = clamp(along * 0.7 + across * 0.3, 0.0, 1.0);
	}
	vec3 col = mix(edge_col, mid_col, smoothstep(0.08, 0.48, heat_mix));
	col = mix(col, core_col, smoothstep(0.48, 0.92, heat_mix));
	float cam_fade = smoothstep(2.2, 6.8, length(CAMERA_POSITION_WORLD - v_world));
	ALBEDO = col * shape * intensity * 3.6 * cam_fade;
	ALPHA = clamp(shape * intensity * 0.68 * cam_fade, 0.0, 0.78);
}
"""

const SCREEN_VEIL_SHADER := """
shader_type canvas_item;

uniform float cloud_amt = 0.0;
uniform float reentry_amt = 0.0;
uniform vec3 cloud_col : source_color = vec3(0.84, 0.93, 0.98);
uniform vec3 heat_col : source_color = vec3(1.0, 0.46, 0.14);

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 45.32);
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
	vec2 c = UV - vec2(0.5, 0.5);
	float dist = length(c * vec2(1.12, 1.0));
	float corner = smoothstep(0.24, 0.82, dist);
	float wisp = n2(UV * 6.0 + vec2(TIME * 0.25, -TIME * 0.18)) * 0.65 + n2(UV * 13.0 - vec2(TIME * 0.35, TIME * 0.22)) * 0.35;
	float c_alpha = clamp(cloud_amt * (0.06 + corner * 0.18) * (0.65 + wisp * 0.48), 0.0, 0.24);
	float h_alpha = clamp(reentry_amt * corner * (0.10 + wisp * 0.07), 0.0, 0.15);
	float total_a = clamp(c_alpha + h_alpha, 0.0, 0.28);
	vec3 col = mix(cloud_col, heat_col, clamp(h_alpha / max(0.001, total_a), 0.0, 1.0));
	COLOR = vec4(col, total_a);
}
"""

var orbit_y: float = 1650.0
var cloud_deck_y: float = 825.0
var surface_clear_y: float = 520.0

var _world_env: WorldEnvironment = null
var _key_sun: DirectionalLight3D = null
var _fill: DirectionalLight3D = null
var _rim: DirectionalLight3D = null
var _player: Node3D = null
var _surface_root: Node3D = null
var _orbital_root: Node3D = null
var _shield_dome_node: Node3D = null
var _profile: Dictionary = {}
var _sky_mat: ShaderMaterial = null
var _theater_id: String = "scarif"

var _cloud_root: Node3D = null
var _cloud_mats: Array[ShaderMaterial] = []
var _cloud_ring_std_mat: StandardMaterial3D = null
var _cloud_ring_shader_mat: ShaderMaterial = null
var _plasma_root: Node3D = null
var _nose_plasma_nodes: Array[MeshInstance3D] = []
var _plasma_mats: Array[ShaderMaterial] = []
var _streaks: Array[Dictionary] = []
var _streak_mat_cloud: ShaderMaterial = null
var _streak_mat_heat: ShaderMaterial = null
var _veil_layer: CanvasLayer = null
var _veil_mat: ShaderMaterial = null

var _reentry_heat: float = 0.0
var _cloud_passage: float = 0.0
var _reentry_override: float = -1.0
var _cloud_override: float = -1.0
var _last_phase: String = "ORBIT"
var _base_dir: Vector3 = Vector3(0.0, -0.52, -0.85)
var _base_ang_rad: float = 0.68
var _base_shield: float = 0.0
var _shield_val: float = 0.0
var _shield_collapsed: bool = false
var _ext: float = 12.0

func setup(p_world_env: WorldEnvironment, p_key_sun: DirectionalLight3D, p_fill: DirectionalLight3D, p_player: Node3D, p_surface_root: Node3D, p_theater_id: String, p_orbital_root: Node3D = null, p_start_in_orbit: bool = false) -> void:
	_world_env = p_world_env
	_key_sun = p_key_sun
	_fill = p_fill
	_rim = null
	if _key_sun != null and _key_sun.get_parent() != null:
		_rim = _key_sun.get_parent().get_node_or_null("CinemaRimLight") as DirectionalLight3D
	_player = p_player
	_surface_root = p_surface_root
	_orbital_root = p_orbital_root
	_theater_id = p_theater_id
	_profile = CinemaFX.get_theater_profile(p_theater_id)
	if _world_env != null and _world_env.environment != null and _world_env.environment.sky != null:
		_sky_mat = _world_env.environment.sky.sky_material as ShaderMaterial
	if _profile.has("planet_dir"):
		_base_dir = (_profile["planet_dir"] as Vector3).normalized()
	if _profile.has("planet_ang_rad"):
		_base_ang_rad = float(_profile["planet_ang_rad"])
	if _profile.has("planet_shield"):
		_base_shield = float(_profile["planet_shield"])
		_shield_val = _base_shield
	if _player != null and _player.get("_extent") != null:
		_ext = maxf(6.0, float(_player.get("_extent")))

	_build_cloud_deck()
	_build_plasma_and_streaks()
	_build_screen_veil()
	_last_phase = "ORBIT" if p_start_in_orbit else "SURFACE"
	update_now()

func register_orbital_shield_dome(node: Node3D) -> void:
	_shield_dome_node = node

func set_planetary_shield(strength: float) -> void:
	_shield_val = clampf(strength, 0.0, 1.0)
	if _sky_mat != null:
		_sky_mat.set_shader_parameter("planet_shield_strength", _shield_val)

func set_planetary_shield_collapsed(collapsed: bool) -> void:
	_shield_collapsed = collapsed
	if _shield_dome_node != null and is_instance_valid(_shield_dome_node):
		_shield_dome_node.visible = not collapsed

func set_preview_state(reentry_ov: float, cloud_ov: float) -> void:
	_reentry_override = reentry_ov
	_cloud_override = cloud_ov
	update_now()

func get_phase_label() -> String:
	return _last_phase

func is_cloud_deck_visible_in_space() -> bool:
	return _cloud_root != null and _cloud_root.visible

func _build_cloud_deck() -> void:
	_cloud_root = Node3D.new()
	_cloud_root.name = "AtmoCloudDeck"
	add_child(_cloud_root)

	var csh := Shader.new()
	csh.code = CLOUD_DECK_SHADER
	var deck_tex: Texture2D = CinemaFX._load_tex("res://assets/vfx/cloud_sea_topdown.jpg")
	var top_c: Color = _profile.get("cloud_lit_col", Color(1.0, 0.99, 0.96))
	var shd_c: Color = _profile.get("cloud_shd_col", Color(0.32, 0.52, 0.74))
	var sun_c: Color = _profile.get("sun_col", Color(1.0, 0.95, 0.82))
	var sun_d: Vector3 = _profile.get("sun_dir", Vector3(-0.32, 0.44, -0.84))
	var cover: float = float(_profile.get("deck_density", 0.78))
	var eye_str: float = 0.88 if _theater_id == "scarif" else 0.35

	var offsets: Array[float] = [-68.0, -8.0, 48.0]
	for i in range(offsets.size()):
		var mi := MeshInstance3D.new()
		var pm := PlaneMesh.new()
		pm.size = Vector2(15000.0, 15000.0)
		pm.subdivide_width = 8
		pm.subdivide_depth = 8
		mi.mesh = pm
		mi.position = Vector3(0.0, cloud_deck_y + offsets[i], -350.0)
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var mat := ShaderMaterial.new()
		mat.shader = csh
		if deck_tex != null:
			mat.set_shader_parameter("cloud_sea_tex", deck_tex)
		mat.set_shader_parameter("top_col", top_c)
		mat.set_shader_parameter("shadow_col", shd_c.lerp(top_c, 0.14 * float(i)))
		mat.set_shader_parameter("sun_tint", sun_c)
		mat.set_shader_parameter("sun_dir", sun_d.normalized())
		mat.set_shader_parameter("density", minf(0.95, cover + 0.08 - absf(float(i - 1)) * 0.06))
		mat.set_shader_parameter("layer_seed", float(i) * 1.9 + 0.4)
		mat.set_shader_parameter("clearing_center", Vector2(-120.0, -480.0))
		mat.set_shader_parameter("clearing_radius", 235.0 + float(i) * 42.0)
		mat.set_shader_parameter("clearing_strength", eye_str)
		mat.set_shader_parameter("global_alpha", 0.0)
		mi.material_override = mat
		_cloud_root.add_child(mi)
		_cloud_mats.append(mat)

	var ring := CinemaFX.build_cloud_ring(Vector3(-80.0, cloud_deck_y - 10.0, -180.0), top_c, shd_c, sun_c, sun_d)
	_cloud_root.add_child(ring)
	if ring.has_meta("cloud_ring_shader_mat"):
		_cloud_ring_shader_mat = ring.get_meta("cloud_ring_shader_mat") as ShaderMaterial
	if ring.has_meta("std_puff_mat"):
		_cloud_ring_std_mat = ring.get_meta("std_puff_mat") as StandardMaterial3D

func _make_ribbon(mesh_w: float, mesh_l: float, pos: Vector3, rot_deg: Vector3, mat: ShaderMaterial) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(mesh_w, mesh_l)
	pm.subdivide_width = 4
	pm.subdivide_depth = 8
	mi.mesh = pm
	mi.position = pos
	mi.rotation_degrees = rot_deg
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _build_plasma_and_streaks() -> void:
	if _player == null:
		return
	_plasma_root = Node3D.new()
	_plasma_root.name = "ReentryPlasmaRig"
	_player.add_child(_plasma_root)

	var psh := Shader.new()
	psh.code = REENTRY_PLASMA_SHADER

	# Crossed ultra-soft feathered nose/fuselage plasma sheets (NO egg-bubble edge!)
	var nose_mat := ShaderMaterial.new()
	nose_mat.shader = psh
	nose_mat.set_shader_parameter("intensity", 0.0)
	nose_mat.set_shader_parameter("mode", 0.0)
	_plasma_mats.append(nose_mat)

	var n1 := _make_ribbon(_ext * 1.18, _ext * 1.72, Vector3(0.0, _ext * 0.02, -_ext * 0.10), Vector3(0.0, 0.0, 0.0), nose_mat)
	var n2 := _make_ribbon(_ext * 1.04, _ext * 1.65, Vector3(0.0, 0.0, -_ext * 0.12), Vector3(0.0, 0.0, 32.0), nose_mat)
	var n3 := _make_ribbon(_ext * 1.04, _ext * 1.65, Vector3(0.0, 0.0, -_ext * 0.12), Vector3(0.0, 0.0, -32.0), nose_mat)
	var n4 := _make_ribbon(_ext * 0.68, _ext * 1.56, Vector3(0.0, _ext * 0.03, -_ext * 0.14), Vector3(0.0, 0.0, 90.0), nose_mat)
	for nn in [n1, n2, n3, n4]:
		_plasma_root.add_child(nn)
		_nose_plasma_nodes.append(nn)

	# 4 delicate crossed wingtip ionization flame ribbons
	var rib_mat := ShaderMaterial.new()
	rib_mat.shader = psh
	rib_mat.set_shader_parameter("intensity", 0.0)
	rib_mat.set_shader_parameter("mode", 1.0)
	_plasma_mats.append(rib_mat)

	var tip_pts: Array[Vector3] = [
		Vector3(-_ext * 0.44, _ext * 0.12, _ext * 0.28),
		Vector3(_ext * 0.44, _ext * 0.12, _ext * 0.28),
		Vector3(-_ext * 0.44, -_ext * 0.12, _ext * 0.28),
		Vector3(_ext * 0.44, -_ext * 0.12, _ext * 0.28),
	]
	for tp in tip_pts:
		_plasma_root.add_child(_make_ribbon(_ext * 0.22, _ext * 1.65, tp, Vector3(0.0, 0.0, 0.0), rib_mat))
		_plasma_root.add_child(_make_ribbon(_ext * 0.22, _ext * 1.65, tp, Vector3(0.0, 0.0, 90.0), rib_mat))

	# 26 ultra-thin feathered airflow / cloud-mist / ember streaks (zero rectangular blocks!)
	_streak_mat_cloud = ShaderMaterial.new()
	_streak_mat_cloud.shader = psh
	_streak_mat_cloud.set_shader_parameter("mode", 2.0)
	_streak_mat_cloud.set_shader_parameter("intensity", 0.0)
	_streak_mat_cloud.set_shader_parameter("core_col", Color(0.95, 0.99, 1.0))
	_streak_mat_cloud.set_shader_parameter("mid_col", Color(0.76, 0.92, 1.0))
	_streak_mat_cloud.set_shader_parameter("edge_col", Color(0.56, 0.80, 0.96))

	_streak_mat_heat = ShaderMaterial.new()
	_streak_mat_heat.shader = psh
	_streak_mat_heat.set_shader_parameter("mode", 2.0)
	_streak_mat_heat.set_shader_parameter("intensity", 0.0)
	_streak_mat_heat.set_shader_parameter("core_col", Color(1.0, 0.95, 0.72))
	_streak_mat_heat.set_shader_parameter("mid_col", Color(1.0, 0.50, 0.12))
	_streak_mat_heat.set_shader_parameter("edge_col", Color(0.90, 0.18, 0.05))

	for i in range(26):
		var ang := float(i) * 2.39996
		var rad := _ext * (0.42 + fmod(float(i) * 0.27, 0.96))
		var z0 := -_ext * 2.8 + float(i) * (_ext * 0.22)
		var sw := _ext * (0.045 + fmod(float(i) * 0.017, 0.045))
		var sl := _ext * (0.95 + fmod(float(i) * 0.37, 0.85))
		var st := _make_ribbon(sw, sl, Vector3(cos(ang) * rad, sin(ang) * rad * 0.62, z0), Vector3(0.0, 0.0, rad_to_deg(ang)), _streak_mat_cloud)
		_plasma_root.add_child(st)
		_streaks.append({"node": st, "spd": 20.0 + float(i % 5) * 6.5})

func _build_screen_veil() -> void:
	_veil_layer = CanvasLayer.new()
	_veil_layer.layer = 15
	add_child(_veil_layer)

	var rect := ColorRect.new()
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new()
	sh.code = SCREEN_VEIL_SHADER
	_veil_mat = ShaderMaterial.new()
	_veil_mat.shader = sh
	_veil_mat.set_shader_parameter("cloud_amt", 0.0)
	_veil_mat.set_shader_parameter("reentry_amt", 0.0)
	_veil_mat.set_shader_parameter("cloud_col", _profile.get("cloud_lit_col", Color(0.84, 0.93, 0.98)))
	_veil_layer.add_child(rect)
	rect.material = _veil_mat

func update_now() -> void:
	_apply_altitude(0.0, true)

func _process(delta: float) -> void:
	_apply_altitude(delta, false)

func _smoothstep(e0: float, e1: float, x: float) -> float:
	if e0 > e1:
		return 1.0 - _smoothstep(e1, e0, x)
	var t := clampf((x - e0) / maxf(0.0001, e1 - e0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)

func _apply_altitude(delta: float, instant: bool) -> void:
	if _player == null or not is_instance_valid(_player):
		return
	var y: float = _player.global_position.y
	var vel: Vector3 = Vector3.ZERO
	if _player.get("velocity_world") != null:
		vel = _player.get("velocity_world")
	var spd: float = float(_player.get("speed")) if _player.get("speed") != null else 110.0

	var raw_atmo: float = clampf(1.0 - (y - 460.0) / 840.0, 0.0, 1.0)
	var atmo_blend: float = _smoothstep(0.0, 1.0, raw_atmo)
	var orbit_prog: float = clampf((1680.0 - y) / 960.0, 0.0, 1.0)

	# Bell curve for cloud deck passage peaking right at 825m
	var d_cloud: float = (y - cloud_deck_y) / 150.0
	var cloud_bell: float = exp(-d_cloud * d_cloud)
	var tgt_cloud: float = clampf(cloud_bell * 1.0, 0.0, 1.0)
	if _cloud_override >= 0.0:
		tgt_cloud = clampf(_cloud_override, 0.0, 1.0)

	# Re-entry ionization heat band in upper atmosphere (640m..1560m)
	var band_re: float = exp(-pow((y - 1160.0) / 260.0, 2.0))
	var dive_factor: float = clampf((-vel.y / 110.0) * 0.75 + (spd / 220.0) * 0.35, 0.0, 1.0)
	var tgt_reentry: float = clampf(band_re * dive_factor * 1.35, 0.0, 1.0)
	if _reentry_override >= 0.0:
		tgt_reentry = clampf(_reentry_override, 0.0, 1.0)

	if instant or delta <= 0.0:
		_reentry_heat = tgt_reentry
		_cloud_passage = tgt_cloud
	else:
		_reentry_heat = lerpf(_reentry_heat, tgt_reentry, clampf(delta * 4.2, 0.0, 1.0))
		_cloud_passage = lerpf(_cloud_passage, tgt_cloud, clampf(delta * 5.0, 0.0, 1.0))

	# Fade planetary shield cleanly as you dive below the orbital Shield Gate
	var shield_alt_fade: float = _smoothstep(1180.0, 1480.0, y)
	if _sky_mat != null:
		_sky_mat.set_shader_parameter("atmo_blend", atmo_blend)
		var p_ang: float = lerpf(_base_ang_rad, 1.52, orbit_prog)
		var nadir: Vector3 = Vector3(0.0, -0.99, -0.14).normalized()
		var p_dir: Vector3 = _base_dir.slerp(nadir, orbit_prog * 0.90).normalized()
		var p_alpha: float = _smoothstep(740.0, 1040.0, y)
		_sky_mat.set_shader_parameter("planet_ang_rad", p_ang)
		_sky_mat.set_shader_parameter("planet_dir", p_dir)
		_sky_mat.set_shader_parameter("planet_alpha", p_alpha)
		_sky_mat.set_shader_parameter("cloud_veil", _cloud_passage * 0.24)
		_sky_mat.set_shader_parameter("planet_shield_strength", _shield_val * shield_alt_fade)
		_sky_mat.set_shader_parameter("ibl_intensity", lerpf(1.0, 0.35, atmo_blend))

	if _surface_root != null and is_instance_valid(_surface_root):
		_surface_root.visible = (y < 940.0)
	if CinemaFX.has_method("set_surface_cloud_fade"):
		CinemaFX.set_surface_cloud_fade(_smoothstep(935.0, 680.0, y))
	if _orbital_root != null and is_instance_valid(_orbital_root):
		_orbital_root.visible = (y > 1040.0)
	if _shield_dome_node != null and is_instance_valid(_shield_dome_node):
		_shield_dome_node.visible = (not _shield_collapsed and y > 1040.0)

	# 3D Cloud Deck visibility & smooth opacity (100% hidden at y >= 1090m and during low surface flight!)
	if _cloud_root != null:
		var deck_vis: bool = (y > 410.0 and y < 1090.0) or _cloud_override > 0.05
		_cloud_root.visible = deck_vis
		var deck_a: float = 0.0
		if deck_vis:
			if y >= cloud_deck_y:
				deck_a = _smoothstep(1080.0, 850.0, y) * 0.96
			else:
				deck_a = _smoothstep(420.0, 680.0, y) * 0.95
			if _cloud_override >= 0.0:
				deck_a = maxf(deck_a, _cloud_override * 0.92)
		for cm: ShaderMaterial in _cloud_mats:
			cm.set_shader_parameter("global_alpha", deck_a)
		if _cloud_ring_shader_mat != null:
			_cloud_ring_shader_mat.set_shader_parameter("opacity", clampf(deck_a * 0.90, 0.0, 0.90))
		if _cloud_ring_std_mat != null:
			_cloud_ring_std_mat.albedo_color = Color(1.0, 1.0, 1.0, clampf(deck_a * 0.88, 0.0, 0.88))

	# Re-entry plasma ribbons & rushing airflow streaks
	if _plasma_root != null:
		var fx_on := (_reentry_heat > 0.015 or _cloud_passage > 0.02)
		_plasma_root.visible = fx_on
		var hide_nose := VRManager.is_vr_or_preview()
		for nn in _nose_plasma_nodes:
			nn.visible = not hide_nose
		for pm in _plasma_mats:
			pm.set_shader_parameter("intensity", _reentry_heat)
		var use_heat := _reentry_heat > _cloud_passage * 0.85
		if _streak_mat_cloud != null:
			_streak_mat_cloud.set_shader_parameter("intensity", clampf(_cloud_passage * 0.34, 0.0, 0.34))
		if _streak_mat_heat != null:
			_streak_mat_heat.set_shader_parameter("intensity", clampf(_reentry_heat * 0.42, 0.0, 0.42))
		for s in _streaks:
			var sn: MeshInstance3D = s["node"]
			sn.material_override = _streak_mat_heat if use_heat else _streak_mat_cloud
			if not instant and delta > 0.0:
				sn.position.z += float(s["spd"]) * (1.0 + _reentry_heat * 1.4 + _cloud_passage * 0.9) * delta * 3.8
				if sn.position.z > _ext * 1.8:
					sn.position.z = -_ext * 2.8

	# Soft edge mist & thermal veil (hidden in live OpenXR stereo HMD!)
	if _veil_layer != null:
		_veil_layer.visible = not VRManager.vr_active
	if _veil_mat != null:
		_veil_mat.set_shader_parameter("cloud_amt", _cloud_passage)
		_veil_mat.set_shader_parameter("reentry_amt", _reentry_heat)

	# Interpolate environment lighting, exposure & aerial fog
	if _world_env != null and _world_env.environment != null:
		var env := _world_env.environment
		var surf_amb: float = float(_profile.get("surf_amb", 0.30))
		var orb_amb: float = float(_profile.get("orb_amb", 0.24))
		env.ambient_light_energy = lerpf(orb_amb, surf_amb, atmo_blend)
		var surf_exp: float = float(_profile.get("surf_exp", 0.90))
		var orb_exp: float = float(_profile.get("orb_exp", 1.02))
		env.tonemap_exposure = lerpf(orb_exp, surf_exp, atmo_blend)

		var fog_on: bool = atmo_blend > 0.14 or _cloud_passage > 0.05
		env.fog_enabled = fog_on
		if fog_on:
			env.fog_mode = Environment.FOG_MODE_DEPTH
			var f_col: Color = _profile.get("fog_col", Color(0.76, 0.92, 1.0)) as Color
			env.fog_light_color = f_col.lerp(Color(0.94, 0.98, 1.0), _cloud_passage * 0.25)
			env.fog_light_energy = float(_profile.get("fog_energy", 1.12))
			env.fog_sun_scatter = float(_profile.get("fog_sun_scatter", 0.42))
			var fog_t: float = _smoothstep(0.14, 0.88, atmo_blend)
			var tgt_begin: float = float(_profile.get("fog_begin", 115.0))
			var tgt_end: float = float(_profile.get("fog_end", 3200.0))
			var tgt_max: float = float(_profile.get("fog_depth_max", 0.80))
			env.fog_depth_begin = lerpf(1600.0, tgt_begin, fog_t)
			env.fog_depth_end = lerpf(9000.0, tgt_end, fog_t)
			env.fog_depth_curve = float(_profile.get("fog_curve", 1.15))
			env.fog_density = clampf(lerpf(0.0, tgt_max, fog_t) + _cloud_passage * 0.14, 0.0, 0.95)
			env.fog_sky_affect = lerpf(0.0, float(_profile.get("fog_sky_affect", 0.08)), atmo_blend) + _cloud_passage * 0.06
			env.fog_aerial_perspective = float(_profile.get("fog_aerial", 0.36))
			env.fog_height = float(_profile.get("fog_height", -55.0))
			env.fog_height_density = float(_profile.get("fog_height_density", 0.0014)) * _smoothstep(0.25, 0.95, atmo_blend)

		if not SquadronState.is_mobile_mode():
			var vf_base: float = float(_profile.get("vol_fog_density", 0.00022))
			var vf_on: bool = (atmo_blend > 0.28 or _cloud_passage > 0.08) and vf_base > 0.00001 and not VRManager.should_disable_volumetric_fog()
			env.volumetric_fog_enabled = vf_on
			if vf_on:
				env.volumetric_fog_density = vf_base * _smoothstep(0.28, 0.95, atmo_blend) + _cloud_passage * 0.00012
				env.volumetric_fog_albedo = _profile.get("vol_fog_albedo", Color(0.76, 0.92, 1.0)) as Color
				env.volumetric_fog_anisotropy = float(_profile.get("vol_fog_aniso", 0.52))
				env.volumetric_fog_detail_spread = 3.2
				env.volumetric_fog_length = 2400.0
				env.volumetric_fog_sky_affect = 0.08 + _cloud_passage * 0.08

	if _key_sun != null:
		var o_col: Color = _profile.get("orb_sun_col", Color(1.0, 0.94, 0.84)) as Color
		var s_col: Color = _profile.get("surf_sun_col", Color(1.0, 0.94, 0.82)) as Color
		_key_sun.light_color = o_col.lerp(s_col, atmo_blend)
		_key_sun.light_energy = lerpf(float(_profile.get("orb_sun_e", 2.95)), float(_profile.get("surf_sun_e", 2.55)), atmo_blend)
		var o_rot: Vector3 = _profile.get("orb_sun_rot", Vector3(-24.0, -48.0, 0.0)) as Vector3
		var s_rot: Vector3 = _profile.get("surf_sun_rot", Vector3(-32.0, -42.0, 0.0)) as Vector3
		_key_sun.rotation_degrees = o_rot.lerp(s_rot, atmo_blend)

	if _fill != null:
		var of_col: Color = _profile.get("orb_fill_col", Color(0.32, 0.78, 1.0)) as Color
		var sf_col: Color = _profile.get("surf_fill_col", Color(0.38, 0.80, 0.96)) as Color
		_fill.light_color = of_col.lerp(sf_col, atmo_blend)
		_fill.light_energy = lerpf(float(_profile.get("orb_fill_e", 0.26)), float(_profile.get("surf_fill_e", 0.32)), atmo_blend)
		var of_rot: Vector3 = _profile.get("orb_fill_rot", Vector3(24.0, 128.0, 0.0)) as Vector3
		var sf_rot: Vector3 = _profile.get("surf_fill_rot", Vector3(16.0, 134.0, 0.0)) as Vector3
		_fill.rotation_degrees = of_rot.lerp(sf_rot, atmo_blend)

	if _rim == null and _key_sun != null and _key_sun.get_parent() != null:
		_rim = _key_sun.get_parent().get_node_or_null("CinemaRimLight") as DirectionalLight3D
	if _rim != null and is_instance_valid(_rim):
		var or_col: Color = _profile.get("orb_rim_col", Color(0.76, 0.88, 1.0)) as Color
		var sr_col: Color = _profile.get("surf_rim_col", Color(0.84, 0.90, 1.0)) as Color
		_rim.light_color = or_col.lerp(sr_col, atmo_blend)
		_rim.light_energy = lerpf(float(_profile.get("orb_rim_e", 0.54)), float(_profile.get("surf_rim_e", 0.44)), atmo_blend)
		var o_sr: Vector3 = _profile.get("orb_sun_rot", Vector3(-24.0, -48.0, 0.0)) as Vector3
		var s_sr: Vector3 = _profile.get("surf_sun_rot", Vector3(-32.0, -42.0, 0.0)) as Vector3
		var o_rim_def := Vector3(-18.0, wrapf(o_sr.y + 150.0, -180.0, 180.0), 0.0)
		var s_rim_def := Vector3(-18.0, wrapf(s_sr.y + 150.0, -180.0, 180.0), 0.0)
		var or_rot: Vector3 = _profile.get("orb_rim_rot", o_rim_def) as Vector3
		var sr_rot: Vector3 = _profile.get("surf_rim_rot", s_rim_def) as Vector3
		_rim.rotation_degrees = or_rot.lerp(sr_rot, atmo_blend)

	var slip: float = clampf(_reentry_heat * 0.72 + _cloud_passage * 0.25, 0.0, 1.0)
	if _player.has_method("set_atmosphere_feel"):
		_player.call("set_atmosphere_feel", _reentry_heat, _cloud_passage, slip)
	if not instant:
		FlightAudio.update_atmosphere_fx(_reentry_heat, _cloud_passage)

	if y >= 1340.0:
		_last_phase = "ORBIT"
	elif y >= 980.0:
		_last_phase = "RE-ENTRY"
	elif y >= 680.0:
		_last_phase = "CLOUD DECK"
	else:
		_last_phase = "SURFACE"
