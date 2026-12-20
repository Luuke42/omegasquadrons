class_name FighterIonStreak
extends MeshInstance3D

# 18-knot camera-billboarded dynamic starfighter ion wake ribbon (Order 42 / BF2 parity).
# Pre-allocated PackedVector3Array knots with zero per-frame heap allocations.
# Distance-readability floor ensures distant dogfighters carve crisp wakes across space.
# Strictly 7-bit ASCII.

const KNOTS: int = 18
const STEP_SEC: float = 0.022
const STREAK_SHADER_PATH: String = "res://assets/shaders/fighter_ion_streak.gdshader"

static var _shared_shader: Shader = null

var _im: ImmediateMesh = null
var _mat: ShaderMaterial = null
var _knots: PackedVector3Array = PackedVector3Array()
var _active_count: int = 0
var _sample_acc: float = 0.0
var _enabled: bool = true
var _width_scale: float = 1.0
var _prev_side: Vector3 = Vector3.RIGHT

func setup(col: Color, opacity_val: float = 0.22, width_scale: float = 1.0) -> void:
	top_level = true
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_width_scale = clampf(width_scale, 0.55, 2.0)

	if _shared_shader == null:
		if ResourceLoader.exists(STREAK_SHADER_PATH):
			var loaded: Resource = ResourceLoader.load(STREAK_SHADER_PATH)
			if loaded is Shader:
				_shared_shader = loaded as Shader
		if _shared_shader == null:
			_shared_shader = Shader.new()
			_shared_shader.code = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 streak_col : source_color = vec3(0.38, 0.76, 1.0);
uniform float opacity = 0.20;
varying vec3 v_world_pos;
void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
void fragment() {
	float u = clamp(UV.x, 0.0, 1.0);
	float v = clamp(abs(UV.y * 2.0 - 1.0), 0.0, 1.0);
	float across = pow(max(0.0, 1.0 - v * v), 2.25);
	float head_in = smoothstep(0.0, 0.10, u);
	float tail_out = pow(max(0.0, 1.0 - u), 2.75);
	float cam_fade = smoothstep(2.5, 8.0, length(v_world_pos - CAMERA_POSITION_WORLD));
	float alpha = opacity * across * head_in * tail_out * cam_fade;
	if (alpha < 0.0015) discard;
	vec3 col = mix(streak_col, vec3(1.0), across * (1.0 - u) * 0.44);
	ALBEDO = col * (1.20 + 0.55 * across * (1.0 - u));
	ALPHA = clamp(alpha, 0.0, 0.95);
}
"""

	if _im == null:
		_im = ImmediateMesh.new()
		mesh = _im

	_mat = ShaderMaterial.new()
	_mat.shader = _shared_shader
	_mat.set_shader_parameter("streak_col", col)
	_mat.set_shader_parameter("opacity", opacity_val)
	material_override = _mat

	_knots.resize(KNOTS)
	for i in range(KNOTS):
		_knots[i] = Vector3.ZERO
	_active_count = 0
	_sample_acc = 0.0
	_enabled = true
	visible = false

func set_streak_color(col: Color) -> void:
	if _mat != null:
		_mat.set_shader_parameter("streak_col", col)

func set_opacity(op: float) -> void:
	if _mat != null:
		_mat.set_shader_parameter("opacity", clampf(op, 0.0, 1.0))

func set_streak_active(active: bool) -> void:
	if _enabled == active:
		return
	_enabled = active
	if not active:
		visible = false
		_active_count = 0
		_sample_acc = 0.0
		if _im != null:
			_im.clear_surfaces()

func reset(world_pos: Vector3) -> void:
	if _knots.size() != KNOTS:
		_knots.resize(KNOTS)
	for i in range(KNOTS):
		_knots[i] = world_pos
	_active_count = 1
	_sample_acc = 0.0
	if _im != null:
		_im.clear_surfaces()
	visible = false

func update_streak(delta: float, stern_pos: Vector3, cam_pos: Vector3) -> void:
	if not _enabled or _im == null:
		if visible:
			visible = false
		return

	if _active_count <= 0:
		reset(stern_pos)
		return

	# Guard against teleports/respawns stretching ribbons across the battlefield
	if stern_pos.distance_squared_to(_knots[0]) > 85.0 * 85.0:
		reset(stern_pos)
		return

	_sample_acc += minf(delta, 0.1)
	while _sample_acc >= STEP_SEC:
		_sample_acc -= STEP_SEC
		for i in range(KNOTS - 1, 0, -1):
			_knots[i] = _knots[i - 1]
		_knots[0] = stern_pos
		if _active_count < KNOTS:
			_active_count += 1

	# Pin head knot directly to live thruster nozzle each render frame
	_knots[0] = stern_pos
	if _active_count < 2:
		if stern_pos.distance_squared_to(_knots[1]) > 0.25:
			_active_count = 2
		else:
			visible = false
			return

	var n: int = _active_count
	var frac: float = _sample_acc / STEP_SEC
	var age_denom: float = maxf(1.0, float(n) - 1.05)
	var side: Vector3 = _prev_side

	_im.clear_surfaces()
	_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
	for k in range(n):
		var kp: Vector3 = _knots[k]
		var prev_i: int = k - 1 if k > 0 else 0
		var next_i: int = k + 1 if k < n - 1 else n - 1
		var tangent: Vector3 = _knots[prev_i] - _knots[next_i]
		var to_cam: Vector3 = cam_pos - kp
		var view_dist: float = to_cam.length()
		var c_vec: Vector3 = tangent.cross(to_cam)
		var c_len_sq: float = c_vec.length_squared()
		if c_len_sq > 0.000001:
			side = c_vec / sqrt(c_len_sq)

		var u: float = 0.0 if k == 0 else clampf((float(k) - 1.0 + frac) / age_denom, 0.0, 1.0)
		var base_half_w: float = lerpf(0.58, 0.12, u) * _width_scale
		var min_half_w: float = minf(1.15, view_dist * 0.00085)
		var half_w: float = maxf(base_half_w, min_half_w * (1.0 - u * 0.6))
		var offset: Vector3 = side * half_w

		_im.surface_set_uv(Vector2(u, 0.0))
		_im.surface_add_vertex(kp - offset)
		_im.surface_set_uv(Vector2(u, 1.0))
		_im.surface_add_vertex(kp + offset)
	_im.surface_end()

	_prev_side = side
	visible = true
