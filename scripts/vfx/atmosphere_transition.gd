class_name AtmosphereTransition
extends Node3D

# XHigh Seamless Bidirectional Orbit <-> Stratosphere (Re-Entry / Mach Ascent) <-> 3D Volumetric Cloud Passage <-> Surface controller.
# Strictly 7-bit ASCII. Zero hint_screen_texture. Zero flat rectangular cloud ceilings.

const REENTRY_PLASMA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float intensity = 0.0;
uniform vec3 core_col : source_color = vec3(1.0, 0.96, 0.80);
uniform vec3 mid_col : source_color = vec3(1.0, 0.42, 0.06);
uniform vec3 edge_col : source_color = vec3(0.88, 0.10, 0.03);
uniform float mode = 0.0; // 0=3D parabolic bow shock, 1=wingtip plasma/vapor ribbon, 2=organic ember/vapor filament, 3=3D Mach ascent cone
uniform float upper_ion = 0.0;

varying vec3 v_world;
varying vec3 v_norm_w;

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

float fbm2(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * n2(p);
		p = rot * p * 2.05 + vec2(1.9, -1.3);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_norm_w = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 vd = normalize(CAMERA_POSITION_WORLD - v_world);
	float ndv = clamp(abs(dot(normalize(v_norm_w), vd)), 0.0, 1.0);
	float fres = pow(1.0 - ndv, 1.85);
	float cam_fade = smoothstep(2.4, 7.2, length(CAMERA_POSITION_WORLD - v_world));
	float shape = 0.0;
	float heat_mix = 0.0;
	vec3 col = mid_col;

	if (mode < 0.5) {
		// 3D Parabolic Bow-Shock Plasma Shell (UV.x wraps 0..1 around nose, UV.y = 0 at stagnation tip -> 1 aft wake)
		float ang = UV.x * 6.2831853;
		vec2 flow_uv = vec2(sin(ang) * 2.4 + cos(ang) * 1.4, UV.y * 5.2 - TIME * 9.5);
		float t1 = fbm2(flow_uv);
		float t2 = fbm2(flow_uv * 2.3 + vec2(t1 * 1.1, -TIME * 5.4));
		float nose_core = pow(clamp(1.0 - UV.y, 0.0, 1.0), 2.15);
		float wake_fade = smoothstep(0.0, 0.08, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 1.55);
		float shock_rim = (0.34 + 0.92 * fres) * (0.44 + 0.92 * t1);
		float flames = smoothstep(0.16, 0.86, t1 * 0.56 + t2 * 0.44 + nose_core * 0.44);
		shape = clamp((nose_core * 0.96 + wake_fade * shock_rim * flames * 1.28), 0.0, 1.0);
		heat_mix = clamp(nose_core * 0.84 + flames * 0.36 + fres * 0.16, 0.0, 1.0);
		col = mix(edge_col, mid_col, smoothstep(0.08, 0.48, heat_mix));
		col = mix(col, core_col, smoothstep(0.58, 0.95, heat_mix));
		// Subtle ionized violet-magenta outer trailing halo at very tail of bow shock
		float ion_tail = smoothstep(0.45, 0.92, UV.y) * fres * (1.0 - heat_mix);
		col += vec3(0.55, 0.18, 0.92) * ion_tail * 0.40;
		ALBEDO = col * shape * intensity * 3.35 * cam_fade;
		ALPHA = clamp(shape * intensity * 0.78 * cam_fade, 0.0, 0.86);
	} else if (mode < 1.5) {
		// Swept wingtip fiery ionization / Mach vapor ribbon
		float turb = fbm2(vec2(UV.x * 7.5, UV.y * 5.0 - TIME * 13.5));
		float across = 1.0 - abs(UV.x * 2.0 - 1.0);
		float along = smoothstep(0.0, 0.12, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 1.95);
		shape = pow(clamp(across, 0.0, 1.0), 2.0) * along * (0.42 + turb * 1.08);
		heat_mix = clamp((1.0 - UV.y) * 0.78 + across * 0.28 + turb * 0.14, 0.0, 1.0);
		col = mix(edge_col, mid_col, smoothstep(0.08, 0.52, heat_mix));
		col = mix(col, core_col, smoothstep(0.52, 0.92, heat_mix));
		ALBEDO = col * shape * intensity * 2.85 * cam_fade;
		ALPHA = clamp(shape * intensity * 0.62 * cam_fade, 0.0, 0.72);
	} else if (mode < 2.5) {
		// Organic swirling ember / vapor slipstream puff (soft turbulent trail, ZERO rigid laser stick!)
		float turb = fbm2(vec2(UV.x * 5.2, UV.y * 3.8 - TIME * 11.5));
		float across = 1.0 - abs(UV.x * 2.0 - 1.0);
		float along = sin(clamp(UV.y, 0.0, 1.0) * 3.14159265);
		float wisp = smoothstep(0.28, 0.90, turb * 0.72 + across * 0.48);
		shape = pow(clamp(across, 0.0, 1.0), 2.8) * pow(clamp(along, 0.0, 1.0), 2.2) * wisp;
		heat_mix = clamp(along * 0.65 + turb * 0.35, 0.0, 1.0);
		col = mix(edge_col, mid_col, smoothstep(0.10, 0.55, heat_mix));
		col = mix(col, core_col, smoothstep(0.58, 0.95, heat_mix));
		ALBEDO = col * shape * intensity * 1.95 * cam_fade;
		ALPHA = clamp(shape * intensity * 0.36 * cam_fade, 0.0, 0.44);
	} else {
		// 3D Prandtl-Glauert Supersonic Mach Vapor Cone (ultra-soft feathered rim, ZERO sharp mesh oval!)
		float ang = UV.x * 6.2831853;
		vec2 m_uv = vec2(sin(ang) * 3.4, UV.y * 4.8 - TIME * 14.5);
		float m1 = fbm2(m_uv);
		float m2 = n2(m_uv * 2.8 + vec2(0.0, -TIME * 9.0));
		float cone_lip = smoothstep(0.0, 0.24, UV.y) * pow(clamp(1.0 - UV.y, 0.0, 1.0), 2.45);
		float ring_peak = exp(-pow((UV.y - 0.22) / 0.14, 2.0));
		float vapor_tex = smoothstep(0.24, 0.88, m1 * 0.62 + m2 * 0.38 + ring_peak * 0.34);
		shape = cone_lip * vapor_tex * (0.45 + 0.55 * fres);
		vec3 vapor_c = mix(vec3(0.76, 0.90, 1.0), vec3(0.96, 0.99, 1.0), clamp(ring_peak * 0.72 + fres * 0.28, 0.0, 1.0));
		vec3 ion_c = mix(vec3(0.24, 0.62, 1.0), vec3(0.74, 0.92, 1.0), clamp(ring_peak + fres * 0.35, 0.0, 1.0));
		col = mix(vapor_c, ion_c, clamp(upper_ion, 0.0, 1.0));
		ALBEDO = col * shape * intensity * 2.05 * cam_fade;
		ALPHA = clamp(shape * intensity * 0.46 * cam_fade, 0.0, 0.56);
	}
}
"""

const VOL_CLOUD_PUFF_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float cloud_opacity = 0.0;
uniform vec3 sun_dir = vec3(-0.35, 0.24, -0.90);
uniform vec3 cloud_lit : source_color = vec3(1.0, 0.96, 0.90);
uniform vec3 cloud_shd : source_color = vec3(0.32, 0.44, 0.62);
uniform vec3 sun_col : source_color = vec3(1.0, 0.94, 0.78);
uniform float sun_gain = 1.0;

varying vec4 v_custom;
varying vec3 v_world;
varying vec3 v_center_w;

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

float fbm2(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	for (int i = 0; i < 4; i++) {
		v += a * n2(p);
		p = rot * p * 2.04 + vec2(1.7, -1.2);
		a *= 0.49;
	}
	return v;
}

void vertex() {
	v_custom = INSTANCE_CUSTOM;
	v_center_w = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	// Smooth camera-facing billboard preserving instance scale & organic slow spin
	float scale_x = length(MODEL_MATRIX[0].xyz);
	float scale_y = length(MODEL_MATRIX[1].xyz);
	float rot_a = INSTANCE_CUSTOM.x * 6.2831853 + TIME * INSTANCE_CUSTOM.z;
	float ca = cos(rot_a);
	float sa = sin(rot_a);
	vec2 lp = vec2(VERTEX.x * ca - VERTEX.y * sa, VERTEX.x * sa + VERTEX.y * ca);
	vec3 cam_r = INV_VIEW_MATRIX[0].xyz;
	vec3 cam_u = INV_VIEW_MATRIX[1].xyz;
	v_world = v_center_w + cam_r * (lp.x * scale_x) + cam_u * (lp.y * scale_y);
	POSITION = PROJECTION_MATRIX * (VIEW_MATRIX * vec4(v_world, 1.0));
}

void fragment() {
	if (cloud_opacity <= 0.004) {
		discard;
	}
	vec2 p = UV * 2.0 - 1.0;
	float r = length(p);
	if (r >= 0.94) {
		discard;
	}
	// Guaranteed zero-at-boundary quintic radial envelope (ZERO straight quad polygon edges ever!)
	float rad_env = pow(clamp(1.0 - r / 0.94, 0.0, 1.0), 1.95);
	float seed = v_custom.x * 37.0;
	vec2 q = p * 2.35 + vec2(seed, -seed * 0.67) + vec2(TIME * 0.025, -TIME * 0.014);
	float f1 = fbm2(q);
	float f2 = fbm2(q * 2.25 + vec2(f1 * 0.85, -f1 * 0.65));
	float puff_f = smoothstep(0.12, 0.82, f1 * 0.62 + f2 * 0.38);
	float dens = clamp(rad_env * (0.48 + 1.05 * puff_f), 0.0, 1.0);
	dens = smoothstep(0.04, 0.78, dens);
	if (dens <= 0.004) {
		discard;
	}

	vec3 cam_to_p = normalize(v_world - CAMERA_POSITION_WORLD);
	float cam_dist = length(v_world - CAMERA_POSITION_WORLD);
	// Soft near-camera wrap & outer volume edge fade so zero puffs ever pop or clip!
	float near_fade = smoothstep(14.0, 42.0, cam_dist);
	float far_fade = 1.0 - smoothstep(195.0, 280.0, cam_dist);
	float inst_alpha = v_custom.w;

	vec3 sd = normalize(sun_dir);
	float hg_fwd = pow(max(dot(cam_to_p, sd), 0.0), 5.0) * clamp(sun_gain, 0.0, 1.4);
	float top_lit = clamp(0.52 + p.y * 0.34 + (f1 - 0.45) * 0.38, 0.0, 1.0);
	vec3 base_c = mix(cloud_shd * 1.12, cloud_lit * 1.04, top_lit);
	// Luminous silver-lining rim around wispy billow edges facing the sun
	float rim_wisp = (1.0 - smoothstep(0.28, 0.88, dens)) * smoothstep(0.05, 0.32, dens);
	base_c += sun_col * (hg_fwd * (0.34 + rim_wisp * 0.62) + rim_wisp * 0.14 * clamp(sun_gain, 0.0, 1.0));

	ALBEDO = base_c;
	ALPHA = clamp(dens * cloud_opacity * inst_alpha * near_fade * far_fade * 0.78, 0.0, 0.84);
}
"""

const SCREEN_VEIL_SHADER := """
shader_type canvas_item;

uniform float cloud_amt = 0.0;
uniform float reentry_amt = 0.0;
uniform float ascent_amt = 0.0;
uniform vec3 cloud_col : source_color = vec3(0.84, 0.93, 0.98);
uniform vec3 heat_col : source_color = vec3(1.0, 0.46, 0.12);
uniform vec3 ascent_col : source_color = vec3(0.62, 0.86, 1.0);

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
	float ang = atan(c.y, c.x);
	float corner = smoothstep(0.24, 0.84, dist);
	float wisp = n2(UV * 5.8 + vec2(TIME * 0.28, -TIME * 0.20)) * 0.62 + n2(UV * 12.5 - vec2(TIME * 0.42, TIME * 0.26)) * 0.38;
	float rad_rush = n2(vec2(ang * 5.0, dist * 9.0 - TIME * 4.5));
	float c_alpha = clamp(cloud_amt * (0.08 + corner * 0.26) * (0.68 + wisp * 0.46), 0.0, 0.34);
	float h_alpha = clamp(reentry_amt * corner * (0.14 + rad_rush * 0.12) * (0.72 + wisp * 0.35), 0.0, 0.24);
	float a_alpha = clamp(ascent_amt * corner * (0.09 + rad_rush * 0.09), 0.0, 0.16);
	float total_a = clamp(c_alpha + h_alpha + a_alpha, 0.0, 0.38);
	vec3 col = (cloud_col * c_alpha + heat_col * h_alpha + ascent_col * a_alpha) / max(0.001, c_alpha + h_alpha + a_alpha);
	COLOR = vec4(col, total_a);
}
"""

var orbit_y: float = 1650.0
var cloud_deck_y: float = 885.0
var surface_clear_y: float = 540.0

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
var _cloud_mm: MultiMeshInstance3D = null
var _cloud_mat: ShaderMaterial = null
var _cloud_cells: Array[Dictionary] = []

var _plasma_root: Node3D = null
var _chase_bow_nodes: Array[MeshInstance3D] = []
var _chase_mach_nodes: Array[MeshInstance3D] = []
var _bow_mat: ShaderMaterial = null
var _mach_mat: ShaderMaterial = null
var _wing_reentry_mat: ShaderMaterial = null
var _wing_ascent_mat: ShaderMaterial = null
var _wing_ribbons: Array[MeshInstance3D] = []
var _streaks: Array[Dictionary] = []
var _streak_mat_cloud: ShaderMaterial = null
var _streak_mat_heat: ShaderMaterial = null
var _streak_mat_ascent: ShaderMaterial = null
var _veil_layer: CanvasLayer = null
var _veil_mat: ShaderMaterial = null

var _reentry_heat: float = 0.0
var _ascent_mach: float = 0.0
var _cloud_passage: float = 0.0
var _atmo_blend_cur: float = 1.0
var _reentry_override: float = -1.0
var _cloud_override: float = -1.0
var _ascent_override: float = -1.0
var _last_phase: String = "ORBIT"
var _base_dir: Vector3 = Vector3(0.0, -0.52, -0.85)
var _base_ang_rad: float = 0.68
var _base_shield: float = 0.0
var _shield_val: float = 0.0
var _shield_collapsed: bool = false
var _ext: float = 12.0
var _weather_fog_blend: float = 0.0
var _weather_fog_begin_mul: float = 1.0
var _weather_fog_end_mul: float = 1.0
var _weather_fog_density_add: float = 0.0
var _weather_fog_height_mul: float = 1.0
var _weather_vol_fog_mul: float = 1.0

func set_weather_fog_override(blend: float, begin_mul: float = 1.0, end_mul: float = 1.0, density_add: float = 0.0, height_mul: float = 1.0, vol_mul: float = 1.0) -> void:
	_weather_fog_blend = clampf(blend, 0.0, 1.0)
	_weather_fog_begin_mul = clampf(begin_mul, 0.25, 2.5)
	_weather_fog_end_mul = clampf(end_mul, 0.25, 2.5)
	_weather_fog_density_add = clampf(density_add, -0.45, 0.45)
	_weather_fog_height_mul = clampf(height_mul, 0.2, 3.0)
	_weather_vol_fog_mul = clampf(vol_mul, 0.2, 3.0)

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

func set_preview_state(reentry_ov: float, cloud_ov: float, ascent_ov: float = -1.0) -> void:
	_reentry_override = reentry_ov
	_cloud_override = cloud_ov
	_ascent_override = ascent_ov
	update_now()

func get_phase_label() -> String:
	return _last_phase

func get_ascent_mach() -> float:
	return _ascent_mach

func get_reentry_heat() -> float:
	return _reentry_heat

func is_cloud_deck_visible_in_space() -> bool:
	return _cloud_root != null and _cloud_root.visible

func _build_cloud_deck() -> void:
	# True 3D Volumetric Cloud-Passage Field (1 MultiMesh draw call, 56 organic sunlit FBM cumulus billows).
	# Active ONLY during atmospheric cloud-layer passage (y = 580..1210m); strictly hidden on surface & in space!
	_cloud_root = Node3D.new()
	_cloud_root.name = "AtmoCloudDeck"
	_cloud_root.visible = false
	add_child(_cloud_root)

	var sh := Shader.new()
	sh.code = VOL_CLOUD_PUFF_SHADER
	_cloud_mat = ShaderMaterial.new()
	_cloud_mat.shader = sh
	_cloud_mat.set_shader_parameter("cloud_opacity", 0.0)
	_cloud_mat.set_shader_parameter("sun_dir", _profile.get("sun_dir", Vector3(-0.35, 0.24, -0.90)))
	_cloud_mat.set_shader_parameter("cloud_lit", _profile.get("cloud_lit_col", Color(1.0, 0.96, 0.90)))
	_cloud_mat.set_shader_parameter("cloud_shd", _profile.get("cloud_shd_col", Color(0.32, 0.44, 0.62)))
	_cloud_mat.set_shader_parameter("sun_col", _profile.get("sun_col", Color(1.0, 0.94, 0.78)))
	_cloud_mat.set_shader_parameter("sun_gain", clampf(float(_profile.get("sun_gain", 2.8)) * 0.36, 0.0, 1.35))

	var qm := QuadMesh.new()
	qm.size = Vector2(2.0, 2.0)

	var is_mob: bool = SquadronState.is_mobile_mode()
	var count: int = 32 if is_mob else 56
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = qm
	mm.instance_count = count

	_cloud_cells.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = 25601 + _theater_id.hash()
	for i in range(count):
		var wx: float = rng.randf_range(-260.0, 260.0)
		var wz: float = rng.randf_range(-260.0, 260.0)
		# Concentrate billowing cloud banks densely around cloud_deck_y (700m..1075m)
		var layer_u: float = float(i) / maxf(1.0, float(count - 1))
		var wy: float = lerpf(695.0, 1075.0, layer_u) + rng.randf_range(-22.0, 22.0)
		var sx: float = rng.randf_range(58.0, 124.0)
		var sy: float = sx * rng.randf_range(0.58, 0.84)
		var seed_v: float = rng.randf()
		var spin: float = rng.randf_range(-0.045, 0.045)
		_cloud_cells.append({
			"wx": wx,
			"wy": wy,
			"wz": wz,
			"sx": sx,
			"sy": sy,
			"seed": seed_v,
			"spin": spin,
		})
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3(sx, sy, 1.0)), Vector3(wx, wy, wz)))
		mm.set_instance_custom_data(i, Color(seed_v, sx / 120.0, spin, 1.0))

	_cloud_mm = MultiMeshInstance3D.new()
	_cloud_mm.name = "VolumetricCloudPassageField"
	_cloud_mm.multimesh = mm
	_cloud_mm.material_override = _cloud_mat
	_cloud_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_cloud_mm.extra_cull_margin = 16384.0
	_cloud_root.add_child(_cloud_mm)

func _build_bow_shock_mesh(scale_mul: float = 1.0) -> ArrayMesh:
	# Smooth sculpted 3D parabolic bow-shock plasma shell along ship forward (-Z)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 28
	var ax_segs: int = 14
	var z_tip: float = -_ext * 0.62 * scale_mul
	var z_end: float = _ext * 0.48 * scale_mul
	var r_max_x: float = _ext * 0.64 * scale_mul
	var r_max_y: float = _ext * 0.38 * scale_mul

	var rings: Array[PackedVector3Array] = []
	var norms: Array[PackedVector3Array] = []
	var uvs: Array[PackedVector2Array] = []
	for ai in range(ax_segs + 1):
		var v: float = float(ai) / float(ax_segs)
		var zz: float = lerpf(z_tip, z_end, v)
		var rad_k: float = pow(maxf(0.002, v), 0.54)
		var rx: float = r_max_x * rad_k
		var ry: float = r_max_y * rad_k
		var rp := PackedVector3Array()
		var rn := PackedVector3Array()
		var ru := PackedVector2Array()
		for ri in range(rad_segs + 1):
			var u: float = float(ri) / float(rad_segs)
			var ang: float = u * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			var vx: float = ca * rx
			var vy: float = sa * ry
			rp.append(Vector3(vx, vy, zz))
			var nrm := Vector3(ca / maxf(0.08, r_max_x), sa / maxf(0.08, r_max_y), -0.52 * (1.0 - v * 0.72)).normalized()
			rn.append(nrm)
			ru.append(Vector2(u, v))
		rings.append(rp)
		norms.append(rn)
		uvs.append(ru)

	for ai in range(ax_segs):
		for ri in range(rad_segs):
			var p00 := rings[ai][ri]
			var p10 := rings[ai + 1][ri]
			var p11 := rings[ai + 1][ri + 1]
			var p01 := rings[ai][ri + 1]
			st.set_normal(norms[ai][ri]); st.set_uv(uvs[ai][ri]); st.add_vertex(p00)
			st.set_normal(norms[ai + 1][ri]); st.set_uv(uvs[ai + 1][ri]); st.add_vertex(p10)
			st.set_normal(norms[ai + 1][ri + 1]); st.set_uv(uvs[ai + 1][ri + 1]); st.add_vertex(p11)
			st.set_normal(norms[ai][ri]); st.set_uv(uvs[ai][ri]); st.add_vertex(p00)
			st.set_normal(norms[ai + 1][ri + 1]); st.set_uv(uvs[ai + 1][ri + 1]); st.add_vertex(p11)
			st.set_normal(norms[ai][ri + 1]); st.set_uv(uvs[ai][ri + 1]); st.add_vertex(p01)
	return st.commit()

func _build_mach_cone_mesh() -> ArrayMesh:
	# Smooth sculpted 3D Prandtl-Glauert supersonic Mach vapor cone hugging wings during ascent!
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rad_segs: int = 28
	var ax_segs: int = 12
	var z_start: float = -_ext * 0.14
	var z_end: float = _ext * 0.72
	var r0_x: float = _ext * 0.20
	var r1_x: float = _ext * 0.76
	var r0_y: float = _ext * 0.14
	var r1_y: float = _ext * 0.50

	var rings: Array[PackedVector3Array] = []
	var norms: Array[PackedVector3Array] = []
	var uvs: Array[PackedVector2Array] = []
	for ai in range(ax_segs + 1):
		var v: float = float(ai) / float(ax_segs)
		var zz: float = lerpf(z_start, z_end, v)
		var rx: float = lerpf(r0_x, r1_x, pow(v, 0.82))
		var ry: float = lerpf(r0_y, r1_y, pow(v, 0.82))
		var rp := PackedVector3Array()
		var rn := PackedVector3Array()
		var ru := PackedVector2Array()
		for ri in range(rad_segs + 1):
			var u: float = float(ri) / float(rad_segs)
			var ang: float = u * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			rp.append(Vector3(ca * rx, sa * ry, zz))
			rn.append(Vector3(ca, sa * 1.4, -0.55).normalized())
			ru.append(Vector2(u, v))
		rings.append(rp)
		norms.append(rn)
		uvs.append(ru)

	for ai in range(ax_segs):
		for ri in range(rad_segs):
			st.set_normal(norms[ai][ri]); st.set_uv(uvs[ai][ri]); st.add_vertex(rings[ai][ri])
			st.set_normal(norms[ai + 1][ri]); st.set_uv(uvs[ai + 1][ri]); st.add_vertex(rings[ai + 1][ri])
			st.set_normal(norms[ai + 1][ri + 1]); st.set_uv(uvs[ai + 1][ri + 1]); st.add_vertex(rings[ai + 1][ri + 1])
			st.set_normal(norms[ai][ri]); st.set_uv(uvs[ai][ri]); st.add_vertex(rings[ai][ri])
			st.set_normal(norms[ai + 1][ri + 1]); st.set_uv(uvs[ai + 1][ri + 1]); st.add_vertex(rings[ai + 1][ri + 1])
			st.set_normal(norms[ai][ri + 1]); st.set_uv(uvs[ai][ri + 1]); st.add_vertex(rings[ai][ri + 1])
	return st.commit()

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

	# 1. Dual-layered 3D Sculpted Parabolic Bow-Shock Plasma Shell (chase cam only -> ZERO flat line in cockpit!)
	_bow_mat = ShaderMaterial.new()
	_bow_mat.shader = psh
	_bow_mat.set_shader_parameter("intensity", 0.0)
	_bow_mat.set_shader_parameter("mode", 0.0)
	_bow_mat.set_shader_parameter("core_col", Color(1.0, 0.96, 0.78))
	_bow_mat.set_shader_parameter("mid_col", Color(1.0, 0.42, 0.06))
	_bow_mat.set_shader_parameter("edge_col", Color(0.88, 0.10, 0.03))

	for smul in [1.0, 0.87]:
		var bow_mi := MeshInstance3D.new()
		bow_mi.name = "ParabolicBowShock_%.2f" % smul
		bow_mi.mesh = _build_bow_shock_mesh(smul)
		bow_mi.material_override = _bow_mat
		bow_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_plasma_root.add_child(bow_mi)
		_chase_bow_nodes.append(bow_mi)

	# 2. Sculpted 3D Prandtl-Glauert Supersonic Mach Vapor Cone (ascent chase cam!)
	_mach_mat = ShaderMaterial.new()
	_mach_mat.shader = psh
	_mach_mat.set_shader_parameter("intensity", 0.0)
	_mach_mat.set_shader_parameter("mode", 3.0)
	_mach_mat.set_shader_parameter("upper_ion", 0.0)
	var mach_mi := MeshInstance3D.new()
	mach_mi.name = "SupersonicMachCone"
	mach_mi.mesh = _build_mach_cone_mesh()
	mach_mi.material_override = _mach_mat
	mach_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_plasma_root.add_child(mach_mi)
	_chase_mach_nodes.append(mach_mi)

	# 3. 4 Wingtip ionization / Mach vapor trailing ribbons (active in both chase & peripheral cockpit!)
	_wing_reentry_mat = ShaderMaterial.new()
	_wing_reentry_mat.shader = psh
	_wing_reentry_mat.set_shader_parameter("intensity", 0.0)
	_wing_reentry_mat.set_shader_parameter("mode", 1.0)
	_wing_reentry_mat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.72))
	_wing_reentry_mat.set_shader_parameter("mid_col", Color(1.0, 0.44, 0.08))
	_wing_reentry_mat.set_shader_parameter("edge_col", Color(0.90, 0.12, 0.04))

	_wing_ascent_mat = ShaderMaterial.new()
	_wing_ascent_mat.shader = psh
	_wing_ascent_mat.set_shader_parameter("intensity", 0.0)
	_wing_ascent_mat.set_shader_parameter("mode", 1.0)
	_wing_ascent_mat.set_shader_parameter("core_col", Color(0.96, 0.99, 1.0))
	_wing_ascent_mat.set_shader_parameter("mid_col", Color(0.58, 0.86, 1.0))
	_wing_ascent_mat.set_shader_parameter("edge_col", Color(0.22, 0.52, 0.94))

	var tip_pts: Array[Vector3] = [
		Vector3(-_ext * 0.46, _ext * 0.12, _ext * 0.34),
		Vector3(_ext * 0.46, _ext * 0.12, _ext * 0.34),
		Vector3(-_ext * 0.46, -_ext * 0.12, _ext * 0.34),
		Vector3(_ext * 0.46, -_ext * 0.12, _ext * 0.34),
		# Peripheral cockpit nose-flank plasma/vapor streams outside side canopy rails!
		Vector3(-_ext * 0.28, -_ext * 0.03, -_ext * 0.12),
		Vector3(_ext * 0.28, -_ext * 0.03, -_ext * 0.12),
	]
	for tp_i in range(tip_pts.size()):
		var tp: Vector3 = tip_pts[tp_i]
		var is_flank: bool = tp_i >= 4
		var rw: float = _ext * (0.18 if is_flank else 0.26)
		var rl: float = _ext * (1.25 if is_flank else 1.85)
		var r_h := _make_ribbon(rw, rl, tp, Vector3(0.0, 0.0, 0.0), _wing_reentry_mat)
		var r_v := _make_ribbon(rw, rl, tp, Vector3(0.0, 0.0, 90.0), _wing_reentry_mat)
		_plasma_root.add_child(r_h)
		_plasma_root.add_child(r_v)
		_wing_ribbons.append(r_h)
		_wing_ribbons.append(r_v)

	# 4. 28 Organic turbulent peripheral ember / cloud-vapor / Mach slipstream filaments (kept strictly peripheral!)
	_streak_mat_cloud = ShaderMaterial.new()
	_streak_mat_cloud.shader = psh
	_streak_mat_cloud.set_shader_parameter("mode", 2.0)
	_streak_mat_cloud.set_shader_parameter("intensity", 0.0)
	var cl_lit: Color = _profile.get("cloud_lit_col", Color(0.94, 0.98, 1.0)) as Color
	_streak_mat_cloud.set_shader_parameter("core_col", cl_lit.lerp(Color.WHITE, 0.35))
	_streak_mat_cloud.set_shader_parameter("mid_col", cl_lit)
	_streak_mat_cloud.set_shader_parameter("edge_col", cl_lit * 0.68)

	_streak_mat_heat = ShaderMaterial.new()
	_streak_mat_heat.shader = psh
	_streak_mat_heat.set_shader_parameter("mode", 2.0)
	_streak_mat_heat.set_shader_parameter("intensity", 0.0)
	_streak_mat_heat.set_shader_parameter("core_col", Color(1.0, 0.95, 0.72))
	_streak_mat_heat.set_shader_parameter("mid_col", Color(1.0, 0.46, 0.08))
	_streak_mat_heat.set_shader_parameter("edge_col", Color(0.88, 0.14, 0.04))

	_streak_mat_ascent = ShaderMaterial.new()
	_streak_mat_ascent.shader = psh
	_streak_mat_ascent.set_shader_parameter("mode", 2.0)
	_streak_mat_ascent.set_shader_parameter("intensity", 0.0)
	_streak_mat_ascent.set_shader_parameter("core_col", Color(0.96, 0.99, 1.0))
	_streak_mat_ascent.set_shader_parameter("mid_col", Color(0.56, 0.84, 1.0))
	_streak_mat_ascent.set_shader_parameter("edge_col", Color(0.24, 0.52, 0.92))

	for i in range(28):
		var ang := float(i) * 2.39996
		# Keep radial clearance >= 0.64 * extent with soft wider billowing wisps (ZERO thin laser needles!)
		var rad := _ext * (0.64 + fmod(float(i) * 0.31, 0.98))
		var z0 := -_ext * 2.2 + float(i) * (_ext * 0.19)
		var sw := _ext * (0.19 + fmod(float(i) * 0.045, 0.16))
		var sl := _ext * (0.56 + fmod(float(i) * 0.24, 0.48))
		var st := _make_ribbon(sw, sl, Vector3(cos(ang) * rad, sin(ang) * rad * 0.68, z0), Vector3(0.0, 0.0, rad_to_deg(ang)), _streak_mat_cloud)
		_plasma_root.add_child(st)
		_streaks.append({"node": st, "spd": 22.0 + float(i % 5) * 6.0})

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
	_veil_mat.set_shader_parameter("ascent_amt", 0.0)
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

func _wrap_rel(v: float, span: float) -> float:
	var half: float = span * 0.5
	return fposmod(v + half, span) - half

func _apply_altitude(delta: float, instant: bool) -> void:
	if _player == null or not is_instance_valid(_player):
		return
	var ppos: Vector3 = _player.global_position
	var y: float = ppos.y
	var vel: Vector3 = Vector3.ZERO
	if _player.get("velocity_world") != null:
		vel = _player.get("velocity_world")
	var spd: float = float(_player.get("speed")) if _player.get("speed") != null else 110.0
	var nose_y: float = -_player.global_transform.basis.z.y

	# Smooth altitude atmosphere curve (1.0 on surface <= 480m -> 0.0 in orbit >= 1460m)
	var raw_atmo: float = clampf(1.0 - (y - 480.0) / 980.0, 0.0, 1.0)
	var atmo_blend: float = _smoothstep(0.0, 1.0, raw_atmo)
	_atmo_blend_cur = atmo_blend
	var orbit_prog: float = clampf((1680.0 - y) / 860.0, 0.0, 1.0)

	# 1. Dense 3D Volumetric Cloud-Passage Envelope peaking cleanly across y = 840..985m (masks surface<->globe handoff!)
	var d_cloud: float = (y - cloud_deck_y) / 142.0
	var cloud_bell: float = exp(-d_cloud * d_cloud)
	# Broad plateau around the exact 930..985m handoff zone so neither surface nor orbital root ever pops in clear air!
	var handoff_mask: float = exp(-pow((y - 958.0) / 72.0, 2.0)) * 0.94
	var tgt_cloud: float = clampf(maxf(cloud_bell, handoff_mask), 0.0, 1.0)
	if _cloud_override >= 0.0:
		tgt_cloud = clampf(_cloud_override, 0.0, 1.0)

	# 2. Bidirectional Vertical Motion Separation:
	#    - DESCENT (Space -> Planet, vel.y < 0 or pitched down): Fiery atmospheric Re-Entry Bow Shock (940m..1580m)
	#    - ASCENT  (Planet -> Space, vel.y > 0 or pitched up):   Supersonic Mach Vapor Cone & Stratosphere Ionization (660m..1460m)
	var band_re: float = exp(-pow((y - 1210.0) / 245.0, 2.0))
	var climb_signal: float = clampf((vel.y / 105.0) * 0.72 + maxf(0.0, nose_y) * 0.55, 0.0, 1.0)
	var dive_signal: float = clampf((-vel.y / 105.0) * 0.78 + maxf(0.0, -nose_y) * 0.52, 0.0, 1.0)
	var spd_k: float = clampf(spd / 195.0, 0.25, 1.25)

	# Suppress fiery re-entry plasma while actively climbing UP into space!
	var tgt_reentry: float = clampf(band_re * dive_signal * spd_k * 1.42 * (1.0 - climb_signal * 0.88), 0.0, 1.0)
	if _reentry_override >= 0.0:
		tgt_reentry = clampf(_reentry_override, 0.0, 1.0)

	var band_asc: float = exp(-pow((y - 1040.0) / 285.0, 2.0))
	var tgt_ascent: float = clampf(band_asc * climb_signal * spd_k * 1.38 * (1.0 - dive_signal * 0.85), 0.0, 1.0)
	if _ascent_override >= 0.0:
		tgt_ascent = clampf(_ascent_override, 0.0, 1.0)

	if instant or delta <= 0.0:
		_reentry_heat = tgt_reentry
		_ascent_mach = tgt_ascent
		_cloud_passage = tgt_cloud
	else:
		_reentry_heat = lerpf(_reentry_heat, tgt_reentry, clampf(delta * 4.4, 0.0, 1.0))
		_ascent_mach = lerpf(_ascent_mach, tgt_ascent, clampf(delta * 4.6, 0.0, 1.0))
		_cloud_passage = lerpf(_cloud_passage, tgt_cloud, clampf(delta * 5.2, 0.0, 1.0))

	# 3. Physically Stratified Sky, Curved Atmospheric Horizon Limb & Cloud-Top Sea Horizon Mask
	var shield_alt_fade: float = _smoothstep(1160.0, 1480.0, y)
	var strat_limb: float = _smoothstep(580.0, 960.0, y) * (1.0 - _smoothstep(1380.0, 1660.0, y))
	# Cloud-top horizon sea fills the horizon band from y=600..1120m -> completely eliminates flat ocean edge cutoff!
	var cloud_horiz: float = _smoothstep(560.0, 790.0, y) * (1.0 - _smoothstep(990.0, 1180.0, y))
	if _cloud_override >= 0.0:
		cloud_horiz = maxf(cloud_horiz, _cloud_override * 0.85)

	if _sky_mat != null:
		_sky_mat.set_shader_parameter("atmo_blend", atmo_blend)
		var p_ang: float = lerpf(_base_ang_rad, 1.56, _smoothstep(0.0, 1.0, orbit_prog))
		var nadir: Vector3 = Vector3(0.0, -0.992, -0.125).normalized()
		var p_dir: Vector3 = _base_dir.slerp(nadir, orbit_prog * 0.92).normalized()
		var p_alpha: float = _smoothstep(860.0, 1085.0, y)
		_sky_mat.set_shader_parameter("planet_ang_rad", p_ang)
		_sky_mat.set_shader_parameter("planet_dir", p_dir)
		_sky_mat.set_shader_parameter("planet_alpha", p_alpha)
		_sky_mat.set_shader_parameter("cloud_veil", clampf(_cloud_passage * 0.72, 0.0, 0.78))
		_sky_mat.set_shader_parameter("strat_limb_amt", strat_limb)
		_sky_mat.set_shader_parameter("cloud_horizon_veil", cloud_horiz)
		_sky_mat.set_shader_parameter("reentry_sky_glow", _reentry_heat)
		_sky_mat.set_shader_parameter("planet_shield_strength", _shield_val * shield_alt_fade)
		var orb_ibl: float = float(_profile.get("ibl_intensity", 0.58))
		_sky_mat.set_shader_parameter("ibl_intensity", lerpf(orb_ibl, 0.35, atmo_blend))

	# 4. Seamless Surface <-> Orbital Handoff Masked Inside Peak Cloud Deck (ZERO Pop-In & strictly hidden in space!)
	var has_orbital_scene: bool = (_orbital_root != null and is_instance_valid(_orbital_root) and _orbital_root.get_child_count() > 0)
	if _surface_root != null and is_instance_valid(_surface_root):
		_surface_root.visible = (y < 1030.0) if (_theater_id == "geonosis") else (y < 972.0)
	if CinemaFX.has_method("set_surface_cloud_fade"):
		CinemaFX.set_surface_cloud_fade(_smoothstep(970.0, 660.0, y))
	if _orbital_root != null and is_instance_valid(_orbital_root):
		_orbital_root.visible = has_orbital_scene and (y > 960.0)
	if _shield_dome_node != null and is_instance_valid(_shield_dome_node):
		_shield_dome_node.visible = (not _shield_collapsed and y > 960.0)

	# 5. Update 3D Volumetric Cloud-Passage Field (world-space wrapping billows strictly inside y = 560..1210m!)
	var cloud_field_vis: bool = (y > 560.0 and y < 1210.0) and (_cloud_passage > 0.02 or cloud_horiz > 0.08)
	if _cloud_root != null:
		_cloud_root.visible = cloud_field_vis
	if cloud_field_vis and _cloud_mm != null and _cloud_mm.multimesh != null and _cloud_mat != null:
		var vol_op: float = clampf(maxf(_cloud_passage, cloud_horiz * 0.62) * 1.12, 0.0, 1.0)
		_cloud_mat.set_shader_parameter("cloud_opacity", vol_op)
		var mm := _cloud_mm.multimesh
		var wrap_span: float = 520.0
		for i in range(_cloud_cells.size()):
			var c: Dictionary = _cloud_cells[i]
			var cx: float = ppos.x + _wrap_rel(float(c["wx"]) - ppos.x, wrap_span)
			var cz: float = ppos.z + _wrap_rel(float(c["wz"]) - ppos.z, wrap_span)
			var cy: float = float(c["wy"])
			var sx: float = float(c["sx"])
			var sy: float = float(c["sy"])
			# Vertical bell weight per billow so upper/lower deck boundaries feather smoothly
			var dy_norm: float = absf(cy - cloud_deck_y) / 215.0
			var y_w: float = clampf(1.0 - dy_norm * dy_norm * 0.55, 0.25, 1.0)
			mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3(sx, sy, 1.0)), Vector3(cx, cy, cz)))
			mm.set_instance_custom_data(i, Color(float(c["seed"]), sx / 120.0, float(c["spin"]), y_w))

	# 6. Bidirectional 3D Flight VFX: Sculpted Bow-Shock Plasma (DOWN) vs Supersonic Mach Vapor Cone (UP)
	if _plasma_root != null:
		var fx_on: bool = (_reentry_heat > 0.015 or _ascent_mach > 0.015 or _cloud_passage > 0.02)
		_plasma_root.visible = fx_on
		var cam_m: int = int(_player.get("cam_mode")) if _player.get("cam_mode") != null else 0
		var is_ck_cam: bool = VRManager.is_vr_or_preview() or (cam_m == 2)
		for bn in _chase_bow_nodes:
			bn.visible = (not is_ck_cam) and (_reentry_heat > 0.015)
		for mn in _chase_mach_nodes:
			mn.visible = (not is_ck_cam) and (_ascent_mach > 0.015)
		if _bow_mat != null:
			_bow_mat.set_shader_parameter("intensity", _reentry_heat)
		if _mach_mat != null:
			_mach_mat.set_shader_parameter("intensity", _ascent_mach)
			_mach_mat.set_shader_parameter("upper_ion", _smoothstep(940.0, 1340.0, y))

		var use_ascent_wing: bool = _ascent_mach > _reentry_heat
		var wing_int: float = _ascent_mach if use_ascent_wing else _reentry_heat
		if _wing_reentry_mat != null:
			_wing_reentry_mat.set_shader_parameter("intensity", _reentry_heat)
		if _wing_ascent_mat != null:
			_wing_ascent_mat.set_shader_parameter("intensity", _ascent_mach)
		for wr in _wing_ribbons:
			wr.visible = wing_int > 0.015
			wr.material_override = _wing_ascent_mat if use_ascent_wing else _wing_reentry_mat

		if _streak_mat_cloud != null:
			_streak_mat_cloud.set_shader_parameter("intensity", clampf(_cloud_passage * 0.48, 0.0, 0.48))
		if _streak_mat_heat != null:
			_streak_mat_heat.set_shader_parameter("intensity", clampf(_reentry_heat * 0.56, 0.0, 0.56))
		if _streak_mat_ascent != null:
			_streak_mat_ascent.set_shader_parameter("intensity", clampf(_ascent_mach * 0.46, 0.0, 0.46))

		var active_smat: ShaderMaterial = _streak_mat_cloud
		if _reentry_heat >= _ascent_mach and _reentry_heat > _cloud_passage * 0.72:
			active_smat = _streak_mat_heat
		elif _ascent_mach > _reentry_heat and _ascent_mach > _cloud_passage * 0.72:
			active_smat = _streak_mat_ascent
		for s in _streaks:
			var sn: MeshInstance3D = s["node"]
			sn.material_override = active_smat
			if not instant and delta > 0.0:
				sn.position.z += float(s["spd"]) * (1.0 + _reentry_heat * 1.45 + _ascent_mach * 1.35 + _cloud_passage * 0.95) * delta * 3.8
				if sn.position.z > _ext * 1.9:
					sn.position.z = -_ext * 2.6

	# 7. Soft bidirectional edge mist, fiery thermal rim & Mach ascent veil
	if _veil_layer != null:
		_veil_layer.visible = (not VRManager.vr_active) and (_cloud_passage > 0.005 or _reentry_heat > 0.005 or _ascent_mach > 0.005)
	if _veil_mat != null:
		_veil_mat.set_shader_parameter("cloud_amt", _cloud_passage)
		_veil_mat.set_shader_parameter("reentry_amt", _reentry_heat)
		_veil_mat.set_shader_parameter("ascent_amt", _ascent_mach)

	# 8. Smooth environment lighting, exposure, sky-matched cloud fog & aerial perspective
	if _world_env != null and _world_env.environment != null:
		var env := _world_env.environment
		var surf_amb: float = float(_profile.get("surf_amb", 0.30))
		var orb_amb: float = float(_profile.get("orb_amb", 0.036))
		env.ambient_light_energy = lerpf(orb_amb, surf_amb, atmo_blend) + _cloud_passage * 0.08
		env.ambient_light_sky_contribution = lerpf(0.82, 1.0, atmo_blend)
		var surf_exp: float = float(_profile.get("surf_exp", 0.90))
		var orb_exp: float = float(_profile.get("orb_exp", 0.94))
		env.tonemap_exposure = lerpf(orb_exp, surf_exp, atmo_blend)
		var surf_sat: float = float(_profile.get("grade_sat", 1.08))
		var orb_sat: float = float(_profile.get("orb_sat", surf_sat))
		env.adjustment_saturation = lerpf(orb_sat, surf_sat, atmo_blend)
		if not SquadronState.is_mobile_mode():
			env.ssil_intensity = lerpf(0.28, 0.78, atmo_blend)
			env.ssao_intensity = lerpf(1.78, 1.60, atmo_blend)

		var fog_on: bool = atmo_blend > 0.12 or _cloud_passage > 0.04
		env.fog_enabled = fog_on
		if fog_on:
			env.fog_mode = Environment.FOG_MODE_DEPTH
			var f_col: Color = _profile.get("fog_col", Color(0.76, 0.92, 1.0)) as Color
			var cl_col: Color = _profile.get("cloud_lit_col", Color(0.94, 0.98, 1.0)) as Color
			env.fog_light_color = f_col.lerp(cl_col, clampf(_cloud_passage * 0.62 + cloud_horiz * 0.28, 0.0, 0.85))
			env.fog_light_energy = float(_profile.get("fog_energy", 1.12))
			env.fog_sun_scatter = float(_profile.get("fog_sun_scatter", 0.42))
			var fog_t: float = _smoothstep(0.12, 0.86, atmo_blend)
			var wf_k: float = _weather_fog_blend * fog_t
			var tgt_begin: float = float(_profile.get("fog_begin", 115.0)) * lerpf(1.0, _weather_fog_begin_mul, wf_k)
			var tgt_end: float = float(_profile.get("fog_end", 3200.0)) * lerpf(1.0, _weather_fog_end_mul, wf_k)
			var tgt_max: float = float(_profile.get("fog_depth_max", 0.80)) + _weather_fog_density_add * wf_k
			# Pull fog softly closer right inside peak cloud deck so distant ocean/terrain dissolves cleanly into clouds!
			var deck_close: float = _cloud_passage * _cloud_passage
			env.fog_depth_begin = lerpf(lerpf(1600.0, tgt_begin, fog_t), 42.0, deck_close * 0.82)
			env.fog_depth_end = lerpf(lerpf(9000.0, tgt_end, fog_t), 460.0, deck_close * 0.88)
			env.fog_depth_curve = float(_profile.get("fog_curve", 1.15))
			env.fog_density = clampf(lerpf(0.0, tgt_max, fog_t) + _cloud_passage * 0.34, 0.0, 0.96)
			env.fog_sky_affect = clampf(lerpf(0.0, float(_profile.get("fog_sky_affect", 0.08)), atmo_blend) + _cloud_passage * 0.14, 0.0, 0.32)
			env.fog_aerial_perspective = float(_profile.get("fog_aerial", 0.36))
			env.fog_height = float(_profile.get("fog_height", -55.0))
			env.fog_height_density = float(_profile.get("fog_height_density", 0.0014)) * lerpf(1.0, _weather_fog_height_mul, wf_k) * _smoothstep(0.25, 0.95, atmo_blend)

		if not SquadronState.is_mobile_mode():
			var vf_base: float = float(_profile.get("vol_fog_density", 0.00022))
			var vf_on: bool = (atmo_blend > 0.24 or _cloud_passage > 0.08) and vf_base > 0.00001 and not VRManager.should_disable_volumetric_fog()
			env.volumetric_fog_enabled = vf_on
			if vf_on:
				var vwf_k: float = _weather_fog_blend * _smoothstep(0.24, 0.95, atmo_blend)
				env.volumetric_fog_density = vf_base * lerpf(1.0, _weather_vol_fog_mul, vwf_k) * _smoothstep(0.24, 0.95, atmo_blend) + _cloud_passage * 0.00026
				var v_albedo: Color = _profile.get("vol_fog_albedo", Color(0.76, 0.92, 1.0)) as Color
				var cl_lit2: Color = _profile.get("cloud_lit_col", Color(0.94, 0.98, 1.0)) as Color
				env.volumetric_fog_albedo = v_albedo.lerp(cl_lit2, _cloud_passage * 0.55)
				env.volumetric_fog_anisotropy = float(_profile.get("vol_fog_aniso", 0.52))
				env.volumetric_fog_detail_spread = 3.2
				env.volumetric_fog_length = 2400.0
				env.volumetric_fog_sky_affect = float(_profile.get("vol_fog_sky_affect", 0.08)) + _cloud_passage * 0.12

	if _key_sun != null:
		var o_col: Color = _profile.get("orb_sun_col", Color(1.0, 0.94, 0.84)) as Color
		var s_col: Color = _profile.get("surf_sun_col", Color(1.0, 0.94, 0.82)) as Color
		_key_sun.light_color = o_col.lerp(s_col, atmo_blend)
		var base_se: float = lerpf(float(_profile.get("orb_sun_e", 2.95)), float(_profile.get("surf_sun_e", 2.55)), atmo_blend)
		_key_sun.light_energy = base_se * (1.0 - _cloud_passage * 0.32)
		var o_rot: Vector3 = _profile.get("orb_sun_rot", Vector3(-24.0, -48.0, 0.0)) as Vector3
		var s_rot: Vector3 = _profile.get("surf_sun_rot", Vector3(-32.0, -42.0, 0.0)) as Vector3
		_key_sun.rotation_degrees = o_rot.lerp(s_rot, atmo_blend)
		if not SquadronState.is_mobile_mode():
			_key_sun.shadow_blur = lerpf(0.34, 1.10, atmo_blend)
			_key_sun.directional_shadow_max_distance = lerpf(2400.0, 1600.0, atmo_blend)
			_key_sun.shadow_normal_bias = lerpf(0.95, 1.40, atmo_blend)

	if _fill != null:
		var of_col: Color = _profile.get("orb_fill_col", Color(0.32, 0.78, 1.0)) as Color
		var sf_col: Color = _profile.get("surf_fill_col", Color(0.38, 0.80, 0.96)) as Color
		_fill.light_color = of_col.lerp(sf_col, atmo_blend).lerp(Color(1.0, 0.46, 0.14), _reentry_heat * 0.55)
		_fill.light_energy = lerpf(float(_profile.get("orb_fill_e", 0.26)), float(_profile.get("surf_fill_e", 0.32)), atmo_blend) + _reentry_heat * 0.52 + _cloud_passage * 0.24
		var of_rot: Vector3 = _profile.get("orb_fill_rot", Vector3(24.0, 128.0, 0.0)) as Vector3
		var sf_rot: Vector3 = _profile.get("surf_fill_rot", Vector3(16.0, 134.0, 0.0)) as Vector3
		_fill.rotation_degrees = of_rot.lerp(sf_rot, atmo_blend)

	if _rim == null and _key_sun != null and _key_sun.get_parent() != null:
		_rim = _key_sun.get_parent().get_node_or_null("CinemaRimLight") as DirectionalLight3D
	if _rim != null and is_instance_valid(_rim):
		var or_col: Color = _profile.get("orb_rim_col", Color(0.76, 0.88, 1.0)) as Color
		var sr_col: Color = _profile.get("surf_rim_col", Color(0.84, 0.90, 1.0)) as Color
		_rim.light_color = or_col.lerp(sr_col, atmo_blend).lerp(Color(1.0, 0.52, 0.16), _reentry_heat * 0.65)
		_rim.light_energy = lerpf(float(_profile.get("orb_rim_e", 0.24)), float(_profile.get("surf_rim_e", 0.44)), atmo_blend) + _reentry_heat * 0.45 + _ascent_mach * 0.28
		var o_sr: Vector3 = _profile.get("orb_sun_rot", Vector3(-24.0, -48.0, 0.0)) as Vector3
		var s_sr: Vector3 = _profile.get("surf_sun_rot", Vector3(-32.0, -42.0, 0.0)) as Vector3
		var o_rim_def := Vector3(-18.0, wrapf(o_sr.y + 150.0, -180.0, 180.0), 0.0)
		var s_rim_def := Vector3(-18.0, wrapf(s_sr.y + 150.0, -180.0, 180.0), 0.0)
		var or_rot: Vector3 = _profile.get("orb_rim_rot", o_rim_def) as Vector3
		var sr_rot: Vector3 = _profile.get("surf_rim_rot", s_rim_def) as Vector3
		_rim.rotation_degrees = or_rot.lerp(sr_rot, atmo_blend)

	# 9. Bidirectional player ship feel (cockpit glass plasma/mist/Mach, cabin glow, bank mode, buffet, FOV) & audio!
	var slip: float = clampf(_reentry_heat * 0.72 + _ascent_mach * 0.42 + _cloud_passage * 0.25, 0.0, 1.0)
	if _player.has_method("set_atmosphere_feel"):
		_player.call("set_atmosphere_feel", _reentry_heat, _cloud_passage, slip, _ascent_mach, atmo_blend)
	if not instant:
		FlightAudio.update_atmosphere_fx(_reentry_heat, _cloud_passage, _ascent_mach, atmo_blend)

	if y >= 1380.0:
		_last_phase = "ORBIT"
	elif y >= 1020.0:
		if _ascent_mach > _reentry_heat + 0.04 or (vel.y > 18.0 and _reentry_override < 0.1):
			_last_phase = "ASCENT"
		else:
			_last_phase = "RE-ENTRY"
	elif y >= 680.0:
		_last_phase = "CLOUD DECK"
	else:
		_last_phase = "SURFACE"
