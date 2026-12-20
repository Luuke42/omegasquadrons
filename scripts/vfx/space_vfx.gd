class_name SpaceVFX
extends Node3D

# Battlefront II (2017)+ blazing HDR tapered Fresnel plasma laser bolts, muzzle flashes,
# 3D proton/concussion torpedoes with pulsing starburst orb + curved wake ribbons,
# AAA 4x4 animated pyro flipbook fireball + soot smoke + thin spark streaks + tumbling glowing shards.

signal player_landed_hit()
signal explosion_spawned(pos: Vector3, scale_val: float, col: Color)

const EXPLOSION_SHOCK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform vec3 ring_col : source_color = vec3(1.0, 0.72, 0.34);

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float band = exp(-pow((r - 0.80) / 0.085, 2.0));
	float inner = exp(-pow((r - 0.68) / 0.12, 2.0)) * 0.35;
	float edge_cut = 1.0 - smoothstep(0.92, 1.0, r);
	float fade_out = pow(1.0 - clamp(progress, 0.0, 1.0), 1.65);
	float e = (band * 1.45 + inner) * edge_cut * fade_out;
	vec3 col = mix(ring_col, vec3(1.0, 0.96, 0.86), clamp(band * 0.62, 0.0, 0.88));
	ALBEDO = col * e * 2.8;
	ALPHA = clamp(e, 0.0, 0.85);
}
"""

const LASER_BOLT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform vec3 bolt_col : source_color = vec3(1.0, 0.22, 0.16);
uniform vec3 core_col : source_color = vec3(1.0, 0.98, 0.94);
uniform float gain = 4.6;
uniform float core_pow = 14.0;
uniform float sheath_pow = 3.2;

void fragment() {
	float across = abs(UV.x * 2.0 - 1.0);
	float along = clamp(UV.y, 0.0, 1.0);
	float end_taper = smoothstep(0.0, 0.10, along) * (1.0 - smoothstep(0.88, 1.0, along));
	float core = exp(-across * across * core_pow);
	float sheath = exp(-across * across * sheath_pow);
	float ripple = 0.94 + 0.06 * sin(along * 22.0 - TIME * 40.0);
	vec3 col = mix(bolt_col, core_col, core * 0.92);
	ALBEDO = col * (sheath * 0.56 + core * 1.25) * gain * end_taper * ripple;
	ALPHA = clamp((sheath * 0.82 + core * 0.55) * end_taper, 0.0, 1.0);
}
"""

const MUZZLE_FLASH_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flash_col : source_color = vec3(1.0, 0.34, 0.20);
uniform float gain = 7.2;
uniform float fade = 1.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float rot_z = atan(MODEL_MATRIX[0].y, MODEL_MATRIX[0].x);
	float c = cos(rot_z);
	float s = sin(rot_z);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * c + up_w * s, 0.0),
		vec4(-right_w * s + up_w * c, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float core = exp(-r * r * 14.0);
	float halo = exp(-r * r * 3.8) * 0.55;
	float sp_x = exp(-abs(p.y) * 26.0) * exp(-abs(p.x) * 2.8);
	float sp_y = exp(-abs(p.x) * 26.0) * exp(-abs(p.y) * 2.8);
	float edge = 1.0 - smoothstep(0.45, 0.96, r);
	float e = (core * 1.45 + halo + (sp_x + sp_y) * 0.65) * edge * fade;
	vec3 col = mix(flash_col, vec3(1.0, 0.98, 0.92), clamp(core * 1.1, 0.0, 0.95));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const TORPEDO_ORB_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;

uniform vec3 orb_col : source_color = vec3(0.28, 0.84, 1.0);
uniform vec3 core_col : source_color = vec3(0.96, 0.99, 1.0);
uniform float power = 2.8;
uniform float gain = 6.8;
uniform float pulse_amp = 0.14;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float p = 1.0 + pulse_amp * sin(TIME * 28.0 + UV.x * 12.0);
	float rim = pow(ndv, power);
	float hot = pow(ndv, power * 2.1);
	vec3 col = mix(orb_col, core_col, hot * 0.92);
	ALBEDO = col * rim * gain * p;
	ALPHA = clamp(rim, 0.0, 1.0);
}
"""

const TORPEDO_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 plume_col : source_color = vec3(0.28, 0.84, 1.0);
uniform float gain = 5.4;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float f = pow(along, 1.45) * pow(ndv, 1.25);
	float flicker = 0.88 + 0.12 * sin(TIME * 48.0 - UV.y * 18.0);
	vec3 col = mix(plume_col, vec3(1.0, 0.97, 0.92), pow(along, 2.2) * 0.65);
	ALBEDO = col * f * gain * flicker;
	ALPHA = clamp(f, 0.0, 1.0);
}
"""

const PYRO_FLIPBOOK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D pyro_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float frame_f = 0.0;
uniform float emission_gain = 4.2;
uniform float opacity = 1.0;
uniform vec3 tint_col : source_color = vec3(1.0, 0.72, 0.36);

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	float rot_z = atan(MODEL_MATRIX[0].y, MODEL_MATRIX[0].x);
	float c = cos(rot_z);
	float s = sin(rot_z);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w * c + up_w * s, 0.0),
		vec4(-right_w * s + up_w * c, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	float f0 = floor(clamp(frame_f, 0.0, 15.0));
	float f1 = min(15.0, f0 + 1.0);
	float blend_t = fract(clamp(frame_f, 0.0, 15.0));
	vec2 uv0 = (vec2(mod(f0, 4.0), floor(f0 / 4.0)) + clamp(UV, vec2(0.01), vec2(0.99))) * 0.25;
	vec2 uv1 = (vec2(mod(f1, 4.0), floor(f1 / 4.0)) + clamp(UV, vec2(0.01), vec2(0.99))) * 0.25;
	vec4 s0 = texture(pyro_tex, uv0);
	vec4 s1 = texture(pyro_tex, uv1);
	vec4 tex = mix(s0, s1, blend_t);
	float lum = dot(tex.rgb, vec3(0.35, 0.50, 0.15));
	float hot = smoothstep(0.18, 0.78, lum);
	vec3 col = mix(tex.rgb * 0.65, tex.rgb * tint_col * emission_gain, hot);
	ALBEDO = col;
	ALPHA = clamp(tex.a * opacity, 0.0, 0.96);
}
"""

const SOOT_BILLBOARD_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D puff_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 lit_col : source_color = vec3(0.30, 0.26, 0.24);
uniform vec3 dark_col : source_color = vec3(0.06, 0.05, 0.05);
uniform vec3 ember_col : source_color = vec3(1.0, 0.42, 0.10);
uniform float ember_amt = 0.28;
uniform float opacity = 0.78;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	vec4 tex = texture(puff_tex, clamp(UV, vec2(0.01), vec2(0.99)));
	if (tex.a < 0.02) discard;
	float r = length(UV * 2.0 - vec2(1.0));
	float core_heat = (1.0 - smoothstep(0.0, 0.62, r)) * ember_amt;
	vec3 col = mix(dark_col, lit_col, tex.r) + ember_col * core_heat * 2.4;
	ALBEDO = col;
	ALPHA = clamp(tex.a * opacity, 0.0, 0.90);
}
"""

const SEISMIC_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform vec3 ring_col : source_color = vec3(0.24, 0.88, 1.0);

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float outer = exp(-pow((r - 0.86) / 0.065, 2.0)) * 2.6;
	float inner = exp(-pow((r - 0.72) / 0.095, 2.0)) * 0.85;
	float disc_fade = (1.0 - smoothstep(0.0, 0.82, r)) * 0.14;
	float edge_cut = 1.0 - smoothstep(0.95, 1.0, r);
	float fade_out = 1.0 - smoothstep(0.62, 1.0, progress);
	float e = (outer + inner + disc_fade) * edge_cut * fade_out;
	vec3 col = mix(ring_col, vec3(0.92, 0.99, 1.0), clamp(outer * 0.42, 0.0, 0.85));
	ALBEDO = col * e * 3.8;
	ALPHA = clamp(e, 0.0, 0.95);
}
"""

const COMP_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.18, 1.0, 0.36);
uniform vec3 core_col : source_color = vec3(0.90, 1.0, 0.92);
uniform float intensity = 5.4;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 3.0);
	float sheath = pow(ndv, 1.35);
	float pulse = 0.86 + 0.14 * sin(TIME * 22.0 - UV.y * 28.0);
	vec3 col = mix(beam_col, core_col, core * 0.82);
	ALBEDO = col * (sheath * 0.65 + core * 0.95) * intensity * pulse;
	ALPHA = clamp(sheath, 0.0, 1.0);
}
"""

var player_neutral: bool = false
var _bolts: Array[Dictionary] = []
var _torpedoes: Array[Dictionary] = []
var _muzzle_flashes: Array[Dictionary] = []
var _active_muzzle_lights: int = 0
var _explosions: Array[Dictionary] = []
var _seismic_charges: Array[Dictionary] = []
var _comp_beams: Array[Dictionary] = []
var _targets: Array[Node3D] = []
var _seismic_shader: Shader
var _comp_beam_shader: Shader
var _bolt_shader: Shader
var _muzzle_shader: Shader
var _torp_orb_shader: Shader
var _torp_plume_shader: Shader
var _bolt_mat_cache: Dictionary = {}
var _bolt_core_mat_cache: Dictionary = {}
var _muzzle_mat_cache: Dictionary = {}
var _torp_orb_cache: Dictionary = {}
var _torp_plume_cache: Dictionary = {}
var _torp_trail_mat: StandardMaterial3D
var _bolt_outer_mesh: ArrayMesh
var _bolt_core_mesh: ArrayMesh
var _muzzle_sphere_mesh: SphereMesh
var _muzzle_ray_mesh: QuadMesh
var _torp_inner_mesh: SphereMesh
var _torp_halo_mesh: SphereMesh
var _torp_plume_mesh: CylinderMesh
var _spark_mesh: BoxMesh
var _shard_mesh: BoxMesh
var _quad_mesh: QuadMesh
var _spark_mat: StandardMaterial3D
var _shard_mat: StandardMaterial3D
var _pyro_shader: Shader
var _soot_shader: Shader
var _shock_shader: Shader = null
var _pyro_tex: Texture2D = null
var _puff_tex: Texture2D = null
const TORPEDO_TRAIL_MAX: int = 24

func _build_crossed_bolt_mesh(bolt_len: float, bolt_w: float, z_start: float = 0.0) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw := bolt_w * 0.5
	var z_end := z_start - bolt_len
	for deg in [0.0, 60.0, 120.0]:
		var ang := deg_to_rad(deg)
		var rx := cos(ang) * hw
		var ry := sin(ang) * hw
		var p00 := Vector3(-rx, -ry, z_start)
		var p10 := Vector3(rx, ry, z_start)
		var p01 := Vector3(-rx, -ry, z_end)
		var p11 := Vector3(rx, ry, z_end)
		var n := Vector3(-sin(ang), cos(ang), 0.0)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(p00)
		st.set_normal(n); st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(p10)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(p11)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(p00)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(p11)
		st.set_normal(n); st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(p01)
	return st.commit()

func _ready() -> void:
	_bolt_outer_mesh = _build_crossed_bolt_mesh(36.0, 1.22, 0.0)
	_bolt_core_mesh = _build_crossed_bolt_mesh(34.0, 0.46, -1.0)
	_muzzle_sphere_mesh = SphereMesh.new()
	_muzzle_sphere_mesh.radius = 0.42
	_muzzle_sphere_mesh.height = 0.84
	_muzzle_sphere_mesh.radial_segments = 10
	_muzzle_sphere_mesh.rings = 6
	_muzzle_ray_mesh = QuadMesh.new()
	_muzzle_ray_mesh.size = Vector2(2.6, 2.6)
	_torp_inner_mesh = SphereMesh.new()
	_torp_inner_mesh.radius = 0.85
	_torp_inner_mesh.height = 1.70
	_torp_inner_mesh.radial_segments = 14
	_torp_inner_mesh.rings = 10
	_torp_halo_mesh = SphereMesh.new()
	_torp_halo_mesh.radius = 2.15
	_torp_halo_mesh.height = 4.30
	_torp_halo_mesh.radial_segments = 14
	_torp_halo_mesh.rings = 10
	_torp_plume_mesh = CylinderMesh.new()
	_torp_plume_mesh.top_radius = 0.04
	_torp_plume_mesh.bottom_radius = 0.56
	_torp_plume_mesh.height = 8.5
	_torp_plume_mesh.radial_segments = 12
	_torp_plume_mesh.cap_top = false
	_torp_plume_mesh.cap_bottom = false
	_spark_mesh = BoxMesh.new()
	_spark_mesh.size = Vector3(0.12, 0.12, 2.8)
	_shard_mesh = BoxMesh.new()
	_shard_mesh.size = Vector3(0.65, 0.18, 0.85)
	_quad_mesh = QuadMesh.new()
	_quad_mesh.size = Vector2(1.0, 1.0)

	_torp_trail_mat = StandardMaterial3D.new()
	_torp_trail_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_torp_trail_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_torp_trail_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_torp_trail_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_torp_trail_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_torp_trail_mat.vertex_color_use_as_albedo = true
	_torp_trail_mat.disable_fog = true

	_spark_mat = StandardMaterial3D.new()
	_spark_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_spark_mat.albedo_color = Color(1.0, 0.86, 0.44)
	_spark_mat.emission_enabled = true
	_spark_mat.emission = Color(1.0, 0.72, 0.24)
	_spark_mat.emission_energy_multiplier = 6.2

	_shard_mat = StandardMaterial3D.new()
	_shard_mat.albedo_color = Color(0.10, 0.09, 0.09)
	_shard_mat.metallic = 0.72
	_shard_mat.roughness = 0.48
	_shard_mat.emission_enabled = true
	_shard_mat.emission = Color(1.0, 0.36, 0.08)
	_shard_mat.emission_energy_multiplier = 1.6

	_bolt_shader = Shader.new()
	_bolt_shader.code = LASER_BOLT_SHADER
	_muzzle_shader = Shader.new()
	_muzzle_shader.code = MUZZLE_FLASH_SHADER
	_torp_orb_shader = Shader.new()
	_torp_orb_shader.code = TORPEDO_ORB_SHADER
	_torp_plume_shader = Shader.new()
	_torp_plume_shader.code = TORPEDO_PLUME_SHADER
	_pyro_shader = Shader.new()
	_pyro_shader.code = PYRO_FLIPBOOK_SHADER
	_soot_shader = Shader.new()
	_soot_shader.code = SOOT_BILLBOARD_SHADER
	_seismic_shader = Shader.new()
	_seismic_shader.code = SEISMIC_RING_SHADER
	_comp_beam_shader = Shader.new()
	_comp_beam_shader.code = COMP_BEAM_SHADER
	_ensure_vfx_textures()

func _col_key(col: Color) -> String:
	return "%d_%d_%d" % [int(roundf(col.r * 20.0)), int(roundf(col.g * 20.0)), int(roundf(col.b * 20.0))]

func _get_bolt_mats(col: Color) -> Array[ShaderMaterial]:
	var key := _col_key(col)
	if not _bolt_mat_cache.has(key):
		var om := ShaderMaterial.new()
		om.shader = _bolt_shader
		om.set_shader_parameter("bolt_col", col)
		om.set_shader_parameter("core_col", col.lerp(Color(1.0, 0.99, 0.96), 0.72))
		om.set_shader_parameter("gain", 4.6)
		om.set_shader_parameter("core_pow", 14.0)
		om.set_shader_parameter("sheath_pow", 3.2)
		_bolt_mat_cache[key] = om

		var cm := ShaderMaterial.new()
		cm.shader = _bolt_shader
		cm.set_shader_parameter("bolt_col", col.lerp(Color(1.0, 0.98, 0.94), 0.85))
		cm.set_shader_parameter("core_col", Color(1.0, 1.0, 0.98))
		cm.set_shader_parameter("gain", 6.8)
		cm.set_shader_parameter("core_pow", 22.0)
		cm.set_shader_parameter("sheath_pow", 5.5)
		_bolt_core_mat_cache[key] = cm
	return [_bolt_mat_cache[key] as ShaderMaterial, _bolt_core_mat_cache[key] as ShaderMaterial]

func _ensure_vfx_textures() -> void:
	if _pyro_tex == null:
		_pyro_tex = CinemaFX._load_tex("res://assets/vfx/explosion_pyro_atlas.png")
	if _puff_tex == null:
		_puff_tex = CinemaFX._load_tex("res://assets/vfx/explosion_smoke_puff.png")

func register_target(t: Node3D) -> void:
	if not _targets.has(t):
		_targets.append(t)

func fire_bolt(origin: Vector3, dir: Vector3, speed: float, col: Color, length_mul: float = 1.0, width_mul: float = 1.0, faction: String = "alliance", damage: float = 14.0, is_player: bool = false, homing_target: Node3D = null) -> void:
	var n_dir := dir.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.FORWARD
	var ref_up := Vector3.UP if absf(n_dir.y) < 0.98 else Vector3.RIGHT
	var holder := Node3D.new()
	holder.look_at_from_position(origin, origin + n_dir, ref_up)

	var mats := _get_bolt_mats(col)

	var outer := MeshInstance3D.new()
	outer.mesh = _bolt_outer_mesh
	outer.rotation_degrees = Vector3.ZERO
	outer.scale = Vector3(width_mul, width_mul, length_mul)
	outer.position = Vector3.ZERO
	outer.material_override = mats[0]
	outer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(outer)

	var core := MeshInstance3D.new()
	core.mesh = _bolt_core_mesh
	core.rotation_degrees = Vector3.ZERO
	core.scale = Vector3(width_mul, width_mul, length_mul)
	core.position = Vector3.ZERO
	core.material_override = mats[1]
	core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core)

	add_child(holder)
	_bolts.append({
		"node": holder,
		"vel": n_dir * speed,
		"speed": speed,
		"life": 3.4 if homing_target != null else 2.4,
		"faction": faction,
		"damage": damage,
		"is_player": is_player,
		"homing": homing_target,
	})

func spawn_muzzle_flash(parent_node: Node3D, local_pos: Vector3, col: Color, scale_val: float = 1.0) -> void:
	var holder := Node3D.new()
	var mat := ShaderMaterial.new()
	mat.shader = _muzzle_shader
	mat.set_shader_parameter("flash_col", col)
	mat.set_shader_parameter("gain", 7.8)
	mat.set_shader_parameter("fade", 1.0)

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _torp_orb_shader
	core_mat.set_shader_parameter("orb_col", col)
	core_mat.set_shader_parameter("core_col", Color(1.0, 0.99, 0.96))
	core_mat.set_shader_parameter("power", 2.4)
	core_mat.set_shader_parameter("gain", 8.2)
	core_mat.set_shader_parameter("pulse_amp", 0.0)

	var core_mi := MeshInstance3D.new()
	core_mi.mesh = _muzzle_sphere_mesh
	core_mi.scale = Vector3.ONE * scale_val * 0.90
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(core_mi)

	var ray := MeshInstance3D.new()
	ray.mesh = _muzzle_ray_mesh
	ray.scale = Vector3.ONE * scale_val * 1.15
	ray.rotation_degrees = Vector3(0.0, 0.0, randf() * 90.0)
	ray.material_override = mat
	ray.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(ray)

	var has_light := false
	if _active_muzzle_lights < 4:
		var ol := OmniLight3D.new()
		ol.light_color = col.lerp(Color(1.0, 0.96, 0.90), 0.35)
		ol.light_energy = 2.8 * scale_val
		ol.omni_range = 14.0 * scale_val
		ol.light_volumetric_fog_energy = 0.0
		holder.add_child(ol)
		_active_muzzle_lights += 1
		has_light = true

	if parent_node != null and is_instance_valid(parent_node):
		parent_node.add_child(holder)
		holder.position = local_pos
	else:
		add_child(holder)
		holder.global_position = local_pos

	_muzzle_flashes.append({
		"node": holder,
		"mat": mat,
		"has_light": has_light,
		"t": 0.0,
		"dur": 0.068,
		"base_s": scale_val,
	})

func fire_torpedo(origin: Vector3, dir: Vector3, speed: float, col: Color, faction: String = "alliance", damage: float = 135.0, is_player: bool = false, homing_target: Node3D = null, kind: String = "proton") -> void:
	var n_dir := dir.normalized()
	if n_dir.length_squared() < 0.0001:
		n_dir = Vector3.FORWARD
	var ref_up := Vector3.UP if absf(n_dir.y) < 0.98 else Vector3.RIGHT
	var holder := Node3D.new()
	holder.look_at_from_position(origin, origin + n_dir, ref_up)

	# 3D ordnance body (proton torpedo or concussion missile)
	var ord_path := "res://assets/og/ord_rocket.glb" if kind == "concussion" else "res://assets/og/ord_torpedo.glb"
	var body := ShipCatalog.instantiate_glb(ord_path, 2.2, 180.0, false, {}, false)
	holder.add_child(body)

	var key := _col_key(col)
	if not _torp_orb_cache.has(key):
		var inner_m := ShaderMaterial.new()
		inner_m.shader = _torp_orb_shader
		inner_m.set_shader_parameter("orb_col", col)
		inner_m.set_shader_parameter("core_col", Color(1.0, 0.99, 0.96))
		inner_m.set_shader_parameter("power", 2.2)
		inner_m.set_shader_parameter("gain", 9.6)
		inner_m.set_shader_parameter("pulse_amp", 0.16)

		var halo_m := ShaderMaterial.new()
		halo_m.shader = _torp_orb_shader
		halo_m.set_shader_parameter("orb_col", col)
		halo_m.set_shader_parameter("core_col", col.lerp(Color.WHITE, 0.45))
		halo_m.set_shader_parameter("power", 2.9)
		halo_m.set_shader_parameter("gain", 4.6)
		halo_m.set_shader_parameter("pulse_amp", 0.20)
		_torp_orb_cache[key] = [inner_m, halo_m]

		var pl_m := ShaderMaterial.new()
		pl_m.shader = _torp_plume_shader
		pl_m.set_shader_parameter("plume_col", col)
		pl_m.set_shader_parameter("gain", 5.8)
		_torp_plume_cache[key] = pl_m

	var orb_mats: Array = _torp_orb_cache[key]
	var inner_orb := MeshInstance3D.new()
	inner_orb.mesh = _torp_inner_mesh
	inner_orb.material_override = orb_mats[0]
	inner_orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(inner_orb)

	var halo_orb := MeshInstance3D.new()
	halo_orb.mesh = _torp_halo_mesh
	halo_orb.material_override = orb_mats[1]
	halo_orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(halo_orb)

	# Soft UV-radial starburst flare billboard around torpedo warhead (zero hard edges!)
	var sp_mat := ShaderMaterial.new()
	sp_mat.shader = _muzzle_shader
	sp_mat.set_shader_parameter("flash_col", col)
	sp_mat.set_shader_parameter("gain", 6.8)
	sp_mat.set_shader_parameter("fade", 0.95)
	var spq := MeshInstance3D.new()
	spq.mesh = _muzzle_ray_mesh
	spq.scale = Vector3(5.2, 5.2, 1.0)
	spq.material_override = sp_mat
	spq.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(spq)

	# Uncapped tapered additive exhaust flame cone trailing behind (+Z)
	var plume := MeshInstance3D.new()
	plume.mesh = _torp_plume_mesh
	plume.rotation_degrees.x = -90.0
	plume.position.z = 5.35
	plume.material_override = _torp_plume_cache[key]
	plume.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	holder.add_child(plume)

	var ol := OmniLight3D.new()
	ol.light_color = col
	ol.light_energy = 5.5
	ol.omni_range = 38.0
	ol.light_volumetric_fog_energy = 0.0
	holder.add_child(ol)

	add_child(holder)

	# Dedicated world-space curved exhaust/ion wake ribbon
	var im := ImmediateMesh.new()
	var trail_mi := MeshInstance3D.new()
	trail_mi.top_level = true
	trail_mi.mesh = im
	trail_mi.material_override = _torp_trail_mat
	trail_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(trail_mi)

	_torpedoes.append({
		"node": holder,
		"body": body,
		"trail_mi": trail_mi,
		"trail_im": im,
		"history": [origin],
		"sample_cd": 0.0,
		"vel": n_dir * speed,
		"speed": speed,
		"col": col,
		"life": 5.5,
		"faction": faction,
		"damage": damage,
		"is_player": is_player,
		"homing": homing_target,
	})

func spawn_explosion(pos: Vector3, scale_val: float = 1.0, col: Color = Color(1.0, 0.56, 0.14), with_sound: bool = false) -> void:
	if with_sound:
		FlightAudio.play_sfx("exp_capital" if scale_val >= 4.0 else "exp_fighter", -11.5)
	_ensure_vfx_textures()
	var root := Node3D.new()
	root.position = pos

	# Layer 1: 2 offset billowing dark-charcoal soot smoke quads behind the fireball
	var smoke_mats: Array[ShaderMaterial] = []
	var smoke_nodes: Array[MeshInstance3D] = []
	var smoke_offs := [
		Vector3(-2.2, 1.8, -1.5), Vector3(2.5, -1.1, -1.2),
	]
	for si in range(smoke_offs.size()):
		var sn := MeshInstance3D.new()
		sn.mesh = _quad_mesh
		sn.scale = Vector3.ONE * (15.0 * scale_val)
		sn.position = (smoke_offs[si] as Vector3) * scale_val
		var smat := ShaderMaterial.new()
		smat.shader = _soot_shader
		if _puff_tex != null:
			smat.set_shader_parameter("puff_tex", _puff_tex)
		smat.set_shader_parameter("ember_col", col)
		smat.set_shader_parameter("ember_amt", 0.34 if si == 0 else 0.22)
		smat.set_shader_parameter("opacity", 0.74)
		sn.material_override = smat
		sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(sn)
		smoke_mats.append(smat)
		smoke_nodes.append(sn)

	# Layer 2: 2 overlapping animated 4x4 turbulent pyro flipbook billboards (zero hard spheres or Saturn rings!)
	var pyro_mats: Array[ShaderMaterial] = []
	var pyro_nodes: Array[MeshInstance3D] = []
	var pyro_cfg := [
		[Vector3.ZERO, 14.5, 2.2, 4.4],
		[Vector3(1.8, 1.0, -0.7), 11.4, 4.0, 3.7],
	]
	for pc in pyro_cfg:
		var pn := MeshInstance3D.new()
		pn.mesh = _quad_mesh
		pn.scale = Vector3.ONE * (float(pc[1]) * scale_val)
		pn.position = (pc[0] as Vector3) * scale_val
		var pmat := ShaderMaterial.new()
		pmat.shader = _pyro_shader
		if _pyro_tex != null:
			pmat.set_shader_parameter("pyro_tex", _pyro_tex)
		pmat.set_shader_parameter("frame_f", float(pc[2]))
		pmat.set_shader_parameter("emission_gain", float(pc[3]))
		pmat.set_shader_parameter("opacity", 0.95)
		pmat.set_shader_parameter("tint_col", col.lerp(Color(1.0, 0.88, 0.56), 0.48))
		pn.material_override = pmat
		pn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(pn)
		pyro_mats.append(pmat)
		pyro_nodes.append(pn)

	# Layer 3: 12 thin blazing HDR debris spark streaks
	var sparks: Array[Dictionary] = []
	for si in range(12):
		var sp := MeshInstance3D.new()
		sp.mesh = _spark_mesh
		sp.scale = Vector3.ONE * scale_val * randf_range(0.55, 1.15)
		sp.material_override = _spark_mat
		sp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var dir := Vector3(randf_range(-1.0, 1.0), randf_range(-0.7, 1.0), randf_range(-1.0, 1.0)).normalized()
		sp.look_at_from_position(dir * scale_val * 3.8, dir * scale_val * 12.0, Vector3.UP)
		root.add_child(sp)
		sparks.append({"node": sp, "vel": dir * scale_val * randf_range(28.0, 58.0)})

	# Layer 4: 6 tumbling dark glowing metal hull shards
	var shards: Array[Dictionary] = []
	for di in range(6):
		var sh := MeshInstance3D.new()
		sh.mesh = _shard_mesh
		sh.scale = Vector3.ONE * scale_val * randf_range(0.65, 1.35)
		sh.material_override = _shard_mat
		sh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var ddir := Vector3(randf_range(-1.0, 1.0), randf_range(-0.5, 1.0), randf_range(-1.0, 1.0)).normalized()
		sh.position = ddir * scale_val * 2.5
		sh.rotation = Vector3(randf() * TAU, randf() * TAU, randf() * TAU)
		root.add_child(sh)
		shards.append({
			"node": sh,
			"vel": ddir * scale_val * randf_range(16.0, 34.0),
			"spin": Vector3(randf_range(-6, 6), randf_range(-6, 6), randf_range(-6, 6)),
		})

	# Layer 5: Expanding tilted additive pressure shockwave ring & brief blazing flash core
	var shock_node: MeshInstance3D = null
	var shock_mat: ShaderMaterial = null
	if scale_val >= 1.55:
		if _shock_shader == null:
			_shock_shader = Shader.new()
			_shock_shader.code = EXPLOSION_SHOCK_SHADER
		shock_node = MeshInstance3D.new()
		var spm := PlaneMesh.new()
		spm.size = Vector2(2.0, 2.0)
		shock_node.mesh = spm
		shock_node.rotation = Vector3(randf_range(-0.9, 0.9), randf() * TAU, randf_range(-0.9, 0.9))
		shock_mat = ShaderMaterial.new()
		shock_mat.shader = _shock_shader
		shock_mat.set_shader_parameter("progress", 0.0)
		shock_mat.set_shader_parameter("ring_col", col.lerp(Color(1.0, 0.82, 0.48), 0.45))
		shock_node.material_override = shock_mat
		shock_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(shock_node)

	var core_node := MeshInstance3D.new()
	core_node.mesh = _muzzle_ray_mesh
	core_node.scale = Vector3.ONE * (11.5 * scale_val)
	var core_mat := ShaderMaterial.new()
	core_mat.shader = _muzzle_shader
	core_mat.set_shader_parameter("flash_col", col.lerp(Color(1.0, 0.92, 0.68), 0.55))
	core_mat.set_shader_parameter("gain", 5.8)
	core_mat.set_shader_parameter("fade", 1.0)
	core_node.material_override = core_mat
	core_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(core_node)

	# Dynamic warm flash illuminating nearby hulls (ZERO volumetric fog blowout!)
	var flash := OmniLight3D.new()
	flash.light_color = col.lerp(Color(1.0, 0.85, 0.52), 0.35)
	flash.light_energy = 4.2 * scale_val
	flash.omni_range = 34.0 * scale_val
	flash.light_volumetric_fog_energy = 0.0
	root.add_child(flash)

	add_child(root)
	_explosions.append({
		"node": root,
		"pyro_nodes": pyro_nodes,
		"pyro_mats": pyro_mats,
		"smoke_mats": smoke_mats,
		"smoke_nodes": smoke_nodes,
		"sparks": sparks,
		"shards": shards,
		"shock_node": shock_node,
		"shock_mat": shock_mat,
		"core_node": core_node,
		"core_mat": core_mat,
		"flash": flash,
		"flash_e": 4.2 * scale_val,
		"base_s": scale_val,
		"t": 0.0,
		"dur": 1.85,
	})
	explosion_spawned.emit(pos, scale_val, col)

func spawn_seismic_charge(origin: Vector3, drop_vel: Vector3, faction: String, is_player: bool, instant_blast: bool = false) -> void:
	var root := Node3D.new()
	root.position = origin

	var can := Node3D.new()
	var body := MeshInstance3D.new()
	var cm := CylinderMesh.new(); cm.top_radius = 1.6; cm.bottom_radius = 1.6; cm.height = 3.2; cm.radial_segments = 14
	var bmat := StandardMaterial3D.new()
	bmat.albedo_color = Color(0.24, 0.28, 0.34)
	bmat.metallic = 0.85
	bmat.roughness = 0.28
	body.mesh = cm; body.material_override = bmat; can.add_child(body)
	var band := MeshInstance3D.new()
	var bdm := CylinderMesh.new(); bdm.top_radius = 1.72; bdm.bottom_radius = 1.72; bdm.height = 0.65; bdm.radial_segments = 14
	var bm := StandardMaterial3D.new()
	bm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bm.albedo_color = Color(0.32, 0.90, 1.0)
	bm.emission_enabled = true; bm.emission = Color(0.28, 0.86, 1.0); bm.emission_energy_multiplier = 5.0
	band.mesh = bdm; band.material_override = bm; can.add_child(band)
	root.add_child(can)

	var ring_mi := MeshInstance3D.new()
	var qm := PlaneMesh.new()
	qm.size = Vector2(2.0, 2.0)
	ring_mi.mesh = qm
	var rmat := ShaderMaterial.new()
	rmat.shader = _seismic_shader
	rmat.set_shader_parameter("progress", 0.0)
	ring_mi.material_override = rmat
	ring_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ring_mi.visible = false
	root.add_child(ring_mi)

	var core_mi := MeshInstance3D.new()
	var sm := SphereMesh.new(); sm.radius = 1.0; sm.height = 2.0; sm.radial_segments = 14; sm.rings = 10
	var cmat := StandardMaterial3D.new()
	cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	cmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	cmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	cmat.albedo_color = Color(0.36, 0.94, 1.0, 0.85)
	cmat.emission_enabled = true; cmat.emission = Color(0.28, 0.88, 1.0); cmat.emission_energy_multiplier = 6.2
	core_mi.mesh = sm; core_mi.material_override = cmat; core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	core_mi.visible = false
	root.add_child(core_mi)

	var flash := OmniLight3D.new()
	flash.light_color = Color(0.28, 0.90, 1.0)
	flash.light_energy = 0.0
	flash.omni_range = 320.0
	flash.light_volumetric_fog_energy = 0.0
	root.add_child(flash)

	add_child(root)
	var entry := {
		"node": root,
		"can": can,
		"ring": ring_mi,
		"ring_mat": rmat,
		"core": core_mi,
		"core_mat": cmat,
		"flash": flash,
		"vel": drop_vel,
		"faction": faction,
		"is_player": is_player,
		"t": 0.78 if instant_blast else 0.0,
		"detonated": false,
		"blast_t": 0.0,
	}
	_seismic_charges.append(entry)
	if instant_blast:
		_detonate_seismic(entry)

func _detonate_seismic(sc: Dictionary) -> void:
	sc["detonated"] = true
	(sc["can"] as Node3D).visible = false
	(sc["ring"] as MeshInstance3D).visible = true
	(sc["core"] as MeshInstance3D).visible = true
	var root: Node3D = sc["node"]
	FlightAudio.play_sfx("exp_capital", -4.0)
	var fac: String = str(sc["faction"])
	var is_p: bool = bool(sc["is_player"])
	var blast_pos := root.global_position
	for t in _targets:
		if not is_instance_valid(t) or not t.has_method("apply_hit"):
			continue
		if t.get("alive") != null and not bool(t.get("alive")):
			continue
		if str(t.get("faction")) == fac:
			continue
		if blast_pos.distance_to(t.global_position) <= 220.0:
			t.call("apply_hit", 185.0, is_p)
			if is_p:
				player_landed_hit.emit()

func fire_composite_beam(origin_node: Node3D, duration: float, faction: String, is_player: bool) -> void:
	var root := Node3D.new()
	var len_m: float = 950.0
	var core_mat := ShaderMaterial.new()
	core_mat.shader = _comp_beam_shader
	core_mat.set_shader_parameter("beam_col", Color(0.20, 1.0, 0.36))
	core_mat.set_shader_parameter("core_col", Color(0.92, 1.0, 0.94))
	core_mat.set_shader_parameter("intensity", 6.2)

	var sheath_mat := ShaderMaterial.new()
	sheath_mat.shader = _comp_beam_shader
	sheath_mat.set_shader_parameter("beam_col", Color(0.14, 0.96, 0.44))
	sheath_mat.set_shader_parameter("core_col", Color(0.68, 1.0, 0.80))
	sheath_mat.set_shader_parameter("intensity", 2.8)

	var main_c := MeshInstance3D.new()
	var cm := CylinderMesh.new(); cm.top_radius = 1.05; cm.bottom_radius = 1.05; cm.height = len_m; cm.radial_segments = 16; cm.cap_top = false; cm.cap_bottom = false
	main_c.mesh = cm; main_c.rotation_degrees.x = 90.0; main_c.position.z = -len_m * 0.5 - 22.0
	main_c.material_override = core_mat; main_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(main_c)

	var outer_c := MeshInstance3D.new()
	var om := CylinderMesh.new(); om.top_radius = 2.6; om.bottom_radius = 2.6; om.height = len_m; om.radial_segments = 16; om.cap_top = false; om.cap_bottom = false
	outer_c.mesh = om; outer_c.rotation_degrees.x = 90.0; outer_c.position.z = -len_m * 0.5 - 22.0
	outer_c.material_override = sheath_mat; outer_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(outer_c)

	# 3 converging emerald wing-tip tributary beams meeting at focal flare ahead of nose
	var trib_pts: Array[Vector3] = []
	if origin_node != null and is_instance_valid(origin_node) and origin_node.has_method("get_beam_muzzle_locals"):
		var custom_pts: Array = origin_node.call("get_beam_muzzle_locals")
		for cp in custom_pts:
			trib_pts.append(cp as Vector3)
	if trib_pts.size() < 2:
		for ti in range(3):
			var a: float = float(ti) * TAU / 3.0
			trib_pts.append(Vector3(cos(a) * 3.4, sin(a) * 3.4, -3.5))
	for p0 in trib_pts:
		var p1 := Vector3(0.0, 0.0, -22.0)
		var tmi := MeshInstance3D.new()
		var tcm := CylinderMesh.new(); tcm.top_radius = 0.34; tcm.bottom_radius = 0.34; tcm.height = p0.distance_to(p1); tcm.radial_segments = 10; tcm.cap_top = false; tcm.cap_bottom = false
		tmi.mesh = tcm; tmi.material_override = core_mat; tmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var mid := (p0 + p1) * 0.5
		var d := (p1 - p0).normalized()
		var ref_v := Vector3.UP if absf(d.y) < 0.92 else Vector3.RIGHT
		var rx := ref_v.cross(d).normalized()
		var fz := rx.cross(d).normalized()
		tmi.transform = Transform3D(Basis(rx, d, fz), mid)
		root.add_child(tmi)

	var foc_sh := Shader.new()
	foc_sh.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;
uniform vec3 glow_col : source_color = vec3(0.24, 1.0, 0.44);
uniform float gain = 4.2;
void fragment() {
	float ndv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float f = pow(ndv, 2.8);
	ALBEDO = mix(glow_col, vec3(0.94, 1.0, 0.95), f * 0.6) * f * gain;
	ALPHA = f;
}
"""
	var foc_core_mat := ShaderMaterial.new()
	foc_core_mat.shader = foc_sh
	foc_core_mat.set_shader_parameter("glow_col", Color(0.26, 1.0, 0.46))
	foc_core_mat.set_shader_parameter("gain", 5.2)
	var foc := MeshInstance3D.new()
	var fsm := SphereMesh.new(); fsm.radius = 2.2; fsm.height = 4.4; fsm.radial_segments = 16; fsm.rings = 10
	foc.mesh = fsm; foc.position.z = -22.0; foc.material_override = foc_core_mat; foc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(foc)

	var foc_halo_mat := ShaderMaterial.new()
	foc_halo_mat.shader = foc_sh
	foc_halo_mat.set_shader_parameter("glow_col", Color(0.14, 0.96, 0.38))
	foc_halo_mat.set_shader_parameter("gain", 2.0)
	var foc_h := MeshInstance3D.new()
	var fhm := SphereMesh.new(); fhm.radius = 5.2; fhm.height = 10.4; fhm.radial_segments = 16; fhm.rings = 10
	foc_h.mesh = fhm; foc_h.position.z = -22.0; foc_h.material_override = foc_halo_mat; foc_h.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(foc_h)

	var fl := OmniLight3D.new()
	fl.light_color = Color(0.24, 1.0, 0.42)
	fl.light_energy = 8.0
	fl.omni_range = 85.0
	fl.light_volumetric_fog_energy = 0.0
	fl.position.z = -22.0
	root.add_child(fl)

	add_child(root)
	_comp_beams.append({
		"node": root,
		"origin_node": origin_node,
		"core_mat": core_mat,
		"sheath_mat": sheath_mat,
		"light": fl,
		"t": 0.0,
		"dur": duration,
		"len": len_m,
		"faction": faction,
		"is_player": is_player,
		"hit_cd": 0.0,
	})

func _process(delta: float) -> void:
	for i in range(_bolts.size() - 1, -1, -1):
		var b: Dictionary = _bolts[i]
		b["life"] = float(b["life"]) - delta
		var n: Node3D = b["node"]
		var ht: Node3D = b.get("homing", null)
		if ht != null and is_instance_valid(ht) and bool(ht.get("alive")):
			var spd := float(b.get("speed", 460.0))
			var cur_dir := (b["vel"] as Vector3).normalized()
			var tgt_dir := (ht.global_position - n.global_position).normalized()
			var new_dir := cur_dir.slerp(tgt_dir, clampf(delta * 5.2, 0.0, 1.0)).normalized()
			b["vel"] = new_dir * spd
			n.look_at_from_position(n.global_position, n.global_position + new_dir, Vector3.UP)
		n.global_position += (b["vel"] as Vector3) * delta
		var hit := false
		var is_p := bool(b["is_player"])
		var b_fac := str(b["faction"])
		for t in _targets:
			if not is_instance_valid(t) or not t.has_method("apply_hit"):
				continue
			if t.get("alive") != null and not bool(t.get("alive")):
				continue
			if str(t.get("faction")) == b_fac:
				continue
			if not is_p and player_neutral and t.is_in_group("player"):
				continue
			if not is_p and t.is_in_group("player") and float(b["damage"]) <= 0.0:
				continue
			var rad := float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0
			if n.global_position.distance_to(t.global_position) <= rad:
				if is_p:
					t.call("apply_hit", float(b["damage"]), true)
					player_landed_hit.emit()
					spawn_explosion(n.global_position, 0.65, Color(1.0, 0.62, 0.18), true)
					hit = true
					break
				elif float(b["damage"]) > 0.0:
					if t.is_in_group("player"):
						t.call("apply_hit", float(b["damage"]), false)
						hit = true
						break
					if float(t.get("hit_radius")) < 60.0 and randf() < 0.25:
						spawn_explosion(n.global_position, 0.48, Color(1.0, 0.66, 0.22), false)
					else:
						t.call("apply_hit", float(b["damage"]) * 0.25, false)
					hit = true
					break
		if hit or float(b["life"]) <= 0.0:
			n.queue_free()
			_bolts.remove_at(i)

	# Update muzzle flashes (attached to moving cannon tips)
	for i in range(_muzzle_flashes.size() - 1, -1, -1):
		var mf: Dictionary = _muzzle_flashes[i]
		mf["t"] = float(mf["t"]) + delta
		var u := clampf(float(mf["t"]) / float(mf["dur"]), 0.0, 1.0)
		var mnode: Node3D = mf["node"]
		if not is_instance_valid(mnode) or u >= 1.0:
			if bool(mf["has_light"]):
				_active_muzzle_lights = maxi(0, _active_muzzle_lights - 1)
			if is_instance_valid(mnode):
				mnode.queue_free()
			_muzzle_flashes.remove_at(i)
			continue
		var fade_v: float = pow(1.0 - u, 1.8)
		(mf["mat"] as ShaderMaterial).set_shader_parameter("fade", fade_v)
		mnode.scale = Vector3.ONE * lerpf(0.75, 1.38, u)

	# Update dedicated 3D proton / concussion torpedoes & curved exhaust wake ribbons
	var cam := get_viewport().get_camera_3d()
	var cam_pos := cam.global_position if cam != null else Vector3(0.0, 120.0, 500.0)
	for i in range(_torpedoes.size() - 1, -1, -1):
		var tp: Dictionary = _torpedoes[i]
		tp["life"] = float(tp["life"]) - delta
		var tn: Node3D = tp["node"]
		var t_mi: MeshInstance3D = tp["trail_mi"]
		var t_im: ImmediateMesh = tp["trail_im"]
		var tb: Node3D = tp["body"]
		var ht: Node3D = tp.get("homing", null)
		if ht != null and is_instance_valid(ht) and bool(ht.get("alive")):
			var tspd := float(tp["speed"])
			var cur_dir := (tp["vel"] as Vector3).normalized()
			var tgt_dir := (ht.global_position - tn.global_position).normalized()
			var new_dir := cur_dir.slerp(tgt_dir, clampf(delta * 4.8, 0.0, 1.0)).normalized()
			tp["vel"] = new_dir * tspd
			var ref_u := Vector3.UP if absf(new_dir.y) < 0.98 else Vector3.RIGHT
			tn.look_at_from_position(tn.global_position, tn.global_position + new_dir, ref_u)
		tn.global_position += (tp["vel"] as Vector3) * delta
		if tb != null and is_instance_valid(tb):
			tb.rotate_z(delta * 6.0)

		var hist: Array = tp["history"]
		var tail_pt := tn.global_position + tn.global_transform.basis.z * 1.15
		tp["sample_cd"] = float(tp["sample_cd"]) - delta
		if float(tp["sample_cd"]) <= 0.0:
			tp["sample_cd"] = 0.022
			hist.push_front(tail_pt)
			while hist.size() > TORPEDO_TRAIL_MAX:
				hist.pop_back()
		elif not hist.is_empty():
			hist[0] = tail_pt

		t_im.clear_surfaces()
		var hcnt := hist.size()
		if hcnt >= 2:
			var tcol: Color = tp["col"]
			t_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
			for hi in range(hcnt):
				var frac := float(hi) / float(maxi(1, hcnt - 1))
				var pt: Vector3 = hist[hi]
				var hw := lerpf(1.35, 0.12, frac)
				var a := pow(1.0 - frac, 1.28) * 0.94
				var col_s := tcol.lerp(Color(1.0, 0.99, 0.96), (1.0 - frac) * 0.62)
				col_s.a = a
				var p_prev: Vector3 = hist[maxi(0, hi - 1)]
				var p_next: Vector3 = hist[mini(hcnt - 1, hi + 1)]
				var seg := p_prev - p_next
				if seg.length_squared() < 0.0001:
					seg = -tn.global_transform.basis.z
				else:
					seg = seg.normalized()
				var to_c := (cam_pos - pt).normalized()
				var side := seg.cross(to_c)
				if side.length_squared() < 0.001:
					side = Vector3.UP
				else:
					side = side.normalized()
				t_im.surface_set_color(col_s)
				t_im.surface_add_vertex(pt + side * hw)
				t_im.surface_set_color(col_s)
				t_im.surface_add_vertex(pt - side * hw)
			t_im.surface_end()

		var t_hit := false
		var t_fac := str(tp["faction"])
		var t_isp := bool(tp["is_player"])
		var t_dmg := float(tp["damage"])
		var hit_pos := tn.global_position
		for t in _targets:
			if not is_instance_valid(t) or not t.has_method("apply_hit"):
				continue
			if t.get("alive") != null and not bool(t.get("alive")):
				continue
			if str(t.get("faction")) == t_fac:
				continue
			if not t_isp and player_neutral and t.is_in_group("player"):
				continue
			var rad := (float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0) + 4.0
			if hit_pos.distance_to(t.global_position) <= rad:
				t.call("apply_hit", t_dmg, t_isp)
				if t_isp:
					player_landed_hit.emit()
				t_hit = true
				break
		if t_hit:
			var tcol2: Color = tp["col"]
			spawn_explosion(hit_pos, 1.9, tcol2.lerp(Color(1.0, 0.72, 0.28), 0.55), t_isp)
			for st_n in _targets:
				if not is_instance_valid(st_n) or not st_n.has_method("apply_hit"):
					continue
				if st_n.get("alive") != null and not bool(st_n.get("alive")):
					continue
				if str(st_n.get("faction")) == t_fac:
					continue
				if hit_pos.distance_to(st_n.global_position) <= 38.0:
					st_n.call("apply_hit", t_dmg * 0.45, t_isp)
		if t_hit or float(tp["life"]) <= 0.0:
			tn.queue_free()
			t_mi.queue_free()
			_torpedoes.remove_at(i)

	for i in range(_explosions.size() - 1, -1, -1):
		var e: Dictionary = _explosions[i]
		e["t"] = float(e["t"]) + delta
		var u := clampf(float(e["t"]) / float(e["dur"]), 0.0, 1.0)
		var bs := float(e["base_s"])
		var pnodes: Array = e["pyro_nodes"]
		var pmats: Array = e["pyro_mats"]
		for pi in range(pnodes.size()):
			var pn: MeshInstance3D = pnodes[pi]
			var pm: ShaderMaterial = pmats[pi]
			pn.scale = Vector3.ONE * bs * (11.5 + float(2 - pi) * 1.6) * (0.85 + u * 1.15)
			pm.set_shader_parameter("frame_f", clampf(2.0 + float(pi) * 1.2 + u * 12.0, 0.0, 15.0))
			pm.set_shader_parameter("opacity", clampf((1.0 - u * 0.72), 0.0, 0.96))
			pm.set_shader_parameter("emission_gain", lerpf(4.4, 0.8, u))
		for sn in e["smoke_nodes"]:
			(sn as MeshInstance3D).scale = Vector3.ONE * bs * (13.0 + u * 16.0)
		for smat in e["smoke_mats"]:
			(smat as ShaderMaterial).set_shader_parameter("opacity", clampf(0.74 * (1.0 - u * 0.65), 0.0, 0.82))
			(smat as ShaderMaterial).set_shader_parameter("ember_amt", 0.34 * pow(1.0 - u, 1.8))
		for sp_d in e["sparks"]:
			var spn: MeshInstance3D = sp_d["node"]
			spn.position += (sp_d["vel"] as Vector3) * delta
		for sh_d in e["shards"]:
			var shn: MeshInstance3D = sh_d["node"]
			var spv: Vector3 = sh_d["spin"]
			shn.position += (sh_d["vel"] as Vector3) * delta
			shn.rotate_x(spv.x * delta)
			shn.rotate_y(spv.y * delta)
			shn.rotate_z(spv.z * delta)
		var sh_n: MeshInstance3D = e.get("shock_node", null)
		var sh_m: ShaderMaterial = e.get("shock_mat", null)
		if sh_n != null and sh_m != null:
			var su := clampf(float(e["t"]) / 0.58, 0.0, 1.0)
			sh_n.visible = (su < 1.0)
			var sr := lerpf(1.2, 18.5, pow(su, 0.62)) * bs
			sh_n.scale = Vector3(sr, 1.0, sr)
			sh_m.set_shader_parameter("progress", su)
		var cr_n: MeshInstance3D = e.get("core_node", null)
		var cr_m: ShaderMaterial = e.get("core_mat", null)
		if cr_n != null and cr_m != null:
			var cu := clampf(float(e["t"]) / 0.24, 0.0, 1.0)
			cr_n.visible = (cu < 1.0)
			cr_n.scale = Vector3.ONE * bs * lerpf(10.5, 22.0, cu)
			cr_m.set_shader_parameter("fade", pow(1.0 - cu, 2.1))
		var fl: OmniLight3D = e["flash"]
		fl.light_energy = float(e["flash_e"]) * pow(1.0 - u, 2.0)
		if u >= 1.0:
			(e["node"] as Node3D).queue_free()
			_explosions.remove_at(i)

	for i in range(_seismic_charges.size() - 1, -1, -1):
		var sc: Dictionary = _seismic_charges[i]
		var root_s: Node3D = sc["node"]
		if not bool(sc["detonated"]):
			sc["t"] = float(sc["t"]) + delta
			root_s.global_position += (sc["vel"] as Vector3) * delta
			(sc["can"] as Node3D).rotate_x(delta * 5.2)
			(sc["can"] as Node3D).rotate_z(delta * 3.8)
			if float(sc["t"]) >= 0.78:
				_detonate_seismic(sc)
		else:
			sc["blast_t"] = float(sc["blast_t"]) + delta
			var u := clampf(float(sc["blast_t"]) / 1.35, 0.0, 1.0)
			var r_now := lerpf(6.0, 235.0, pow(u, 0.68))
			var ring_n: MeshInstance3D = sc["ring"]
			ring_n.scale = Vector3(r_now, 1.0, r_now)
			(sc["ring_mat"] as ShaderMaterial).set_shader_parameter("progress", u)
			var core_n: MeshInstance3D = sc["core"]
			core_n.scale = Vector3.ONE * lerpf(16.0, 2.0, u)
			(sc["core_mat"] as StandardMaterial3D).albedo_color.a = (1.0 - u) * 0.85
			(sc["flash"] as OmniLight3D).light_energy = 18.0 * pow(1.0 - u, 1.8)
			if u >= 1.0:
				root_s.queue_free()
				_seismic_charges.remove_at(i)

	for i in range(_comp_beams.size() - 1, -1, -1):
		var cb: Dictionary = _comp_beams[i]
		cb["t"] = float(cb["t"]) + delta
		var onode: Node3D = cb["origin_node"]
		var root_b: Node3D = cb["node"]
		if onode == null or not is_instance_valid(onode) or float(cb["t"]) >= float(cb["dur"]):
			root_b.queue_free()
			_comp_beams.remove_at(i)
			continue
		root_b.global_transform = onode.global_transform
		var u := clampf(float(cb["t"]) / float(cb["dur"]), 0.0, 1.0)
		var env_f := clampf(sin(u * PI) * 1.4, 0.0, 1.0)
		(cb["core_mat"] as ShaderMaterial).set_shader_parameter("intensity", 6.2 * env_f)
		(cb["sheath_mat"] as ShaderMaterial).set_shader_parameter("intensity", 2.8 * env_f)
		(cb["light"] as OmniLight3D).light_energy = 8.0 * env_f
		cb["hit_cd"] = float(cb["hit_cd"]) - delta
		if float(cb["hit_cd"]) <= 0.0:
			cb["hit_cd"] = 0.14
			var ray_o := onode.global_position
			var ray_d := -onode.global_transform.basis.z
			var b_len := float(cb["len"])
			var b_fac := str(cb["faction"])
			var is_pb := bool(cb["is_player"])
			for t in _targets:
				if not is_instance_valid(t) or not t.has_method("apply_hit"):
					continue
				if t.get("alive") != null and not bool(t.get("alive")):
					continue
				if str(t.get("faction")) == b_fac:
					continue
				var rel := t.global_position - ray_o
				var proj := rel.dot(ray_d)
				if proj < 0.0 or proj > b_len:
					continue
				var closest := ray_o + ray_d * proj
				var rad := (float(t.get("hit_radius")) if t.get("hit_radius") != null else 10.0) + 12.0
				if closest.distance_to(t.global_position) <= rad:
					t.call("apply_hit", 24.0, is_pb)
					if is_pb:
						player_landed_hit.emit()
					if randf() < 0.55:
						spawn_explosion(closest, 1.15, Color(0.24, 1.0, 0.44), false)
