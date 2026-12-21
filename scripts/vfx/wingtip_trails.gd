class_name WingtipTrails
extends Node3D

# Dynamic 3D wingtip aerodynamic condensation ribbons for starfighters.
# Strictly disabled in orbital vacuum; in atmosphere emits only under high G turn or boost.
# Uses soft additive Gaussian cross-feather + near-camera fade so foreground wingtips never slash lens.
# Strictly 7-bit ASCII.

const MAX_POINTS: int = 26

const WINGTIP_TRAIL_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

varying vec3 v_world;

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float v_edge = clamp(abs(UV.x * 2.0 - 1.0), 0.0, 1.0);
	float across_g = exp(-pow((UV.x - 0.5) * 3.2, 2.0));
	float across_t = pow(max(0.0, 1.0 - v_edge * v_edge), 2.0);
	float across = across_g * (0.35 + 0.65 * across_t);
	float head_in = smoothstep(0.0, 0.08, clamp(UV.y, 0.0, 1.0));
	float cam_fade = smoothstep(5.5, 16.5, length(v_world - CAMERA_POSITION_WORLD));
	float a = COLOR.a * across * head_in * cam_fade;
	if (a < 0.002) {
		discard;
	}
	vec3 col = mix(COLOR.rgb, vec3(1.0), across * 0.28);
	ALBEDO = col * (0.92 + 0.36 * across);
	ALPHA = clamp(a, 0.0, 0.62);
}
"""

static var _shared_shader: Shader = null

var _tip_offsets: Array[Vector3] = []
var _hist_pos: Array[PackedVector3Array] = []
var _hist_alpha: Array[PackedFloat32Array] = []
var _hist_cnt: PackedInt32Array = PackedInt32Array()
var _meshes: Array[MeshInstance3D] = []
var _im_meshes: Array[ImmediateMesh] = []
var _mat: ShaderMaterial = null
var _extent: float = 12.0
var _sample_cd: float = 0.0
var _trail_color: Color = Color(0.76, 0.90, 1.0)
var _in_atmo: bool = false
var _atmo_blend: float = 0.0
var _cloud_humidity: float = 0.0
var _track_model: Node3D = null

func setup(ship_id: String, extent: float, trail_col: Color = Color(0.76, 0.90, 1.0), track_model: Node3D = null) -> void:
	_extent = extent
	_trail_color = trail_col
	_track_model = track_model
	_tip_offsets.clear()
	_hist_pos.clear()
	_hist_alpha.clear()
	for mi_old in _meshes:
		if mi_old != null and is_instance_valid(mi_old):
			mi_old.queue_free()
	_meshes.clear()
	_im_meshes.clear()

	if ship_id == "xwing":
		_tip_offsets = [
			Vector3(-0.46, 0.08, 0.14) * extent,
			Vector3(0.46, 0.08, 0.14) * extent,
			Vector3(-0.46, -0.08, 0.14) * extent,
			Vector3(0.46, -0.08, 0.14) * extent,
		]
	elif ship_id == "arc170":
		_tip_offsets = [
			Vector3(-0.48, 0.02, 0.08) * extent,
			Vector3(0.48, 0.02, 0.08) * extent,
		]
	elif ship_id == "n1" or ship_id == "delta7":
		_tip_offsets = [
			Vector3(-0.34, 0.0, 0.18) * extent,
			Vector3(0.34, 0.0, 0.18) * extent,
		]
	elif ship_id == "tie_fighter" or ship_id == "tie_interceptor" or ship_id == "tie_defender" or ship_id == "tie_bomber":
		_tip_offsets = [
			Vector3(-0.28, 0.24, 0.12) * extent,
			Vector3(0.28, 0.24, 0.12) * extent,
		]
	elif ship_id == "falcon" or ship_id == "ghost":
		_tip_offsets = [
			Vector3(-0.36, 0.0, 0.22) * extent,
			Vector3(0.36, 0.0, 0.22) * extent,
		]
	elif ship_id == "laat":
		_tip_offsets = [
			Vector3(-0.44, 0.08, 0.06) * extent,
			Vector3(0.44, 0.08, 0.06) * extent,
		]
	else:
		_tip_offsets = [
			Vector3(-0.42, 0.02, 0.12) * extent,
			Vector3(0.42, 0.02, 0.12) * extent,
		]

	if _shared_shader == null:
		_shared_shader = Shader.new()
		_shared_shader.code = WINGTIP_TRAIL_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = _shared_shader

	_hist_cnt.resize(_tip_offsets.size())
	for ti in range(_tip_offsets.size()):
		var im: ImmediateMesh = ImmediateMesh.new()
		var mi: MeshInstance3D = MeshInstance3D.new()
		mi.top_level = true
		mi.mesh = im
		mi.material_override = _mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		add_child(mi)
		_im_meshes.append(im)
		_meshes.append(mi)
		var p_arr: PackedVector3Array = PackedVector3Array()
		p_arr.resize(MAX_POINTS)
		var a_arr: PackedFloat32Array = PackedFloat32Array()
		a_arr.resize(MAX_POINTS)
		_hist_pos.append(p_arr)
		_hist_alpha.append(a_arr)
		_hist_cnt[ti] = 0

func set_atmosphere_active(active: bool) -> void:
	_in_atmo = active
	_atmo_blend = 1.0 if active else 0.0
	if not active:
		clear_trails()
		for i in range(_meshes.size()):
			_meshes[i].visible = false

func set_atmosphere_blend(blend: float) -> void:
	_atmo_blend = clampf(blend, 0.0, 1.0)
	_in_atmo = _atmo_blend >= 0.35
	if not _in_atmo:
		_cloud_humidity = 0.0
		clear_trails()
		for i in range(_meshes.size()):
			_meshes[i].visible = false

func set_cloud_humidity(humidity: float) -> void:
	_cloud_humidity = clampf(humidity, 0.0, 1.0)

func clear_trails() -> void:
	for i in range(_hist_cnt.size()):
		_hist_cnt[i] = 0
		if i < _im_meshes.size():
			_im_meshes[i].clear_surfaces()

func update_trails(delta: float, g_load: float, boosting: bool, is_visible_mode: bool) -> void:
	# Strictly zero aerodynamic trails in orbital vacuum (kills diagonal orbital slashes)
	if (not is_visible_mode) or (not _in_atmo) or (_atmo_blend < 0.35):
		var had_any: bool = false
		for i in range(_meshes.size()):
			if _meshes[i].visible:
				_meshes[i].visible = false
			if i < _hist_cnt.size() and _hist_cnt[i] > 0:
				had_any = true
		if had_any:
			clear_trails()
		return

	# Physics-gated atmospheric condensation: zero emission in straight level flight unless slicing through humid cloud cover
	var turn_k: float = clampf((g_load - 0.10) * 1.4, 0.0, 1.0)
	var boost_k: float = 1.0 if boosting else 0.0
	var cloud_k: float = clampf((_cloud_humidity - 0.14) * 1.45, 0.0, 1.0)
	var base_alpha: float = 0.0
	if turn_k > 0.16 or boost_k > 0.25 or cloud_k > 0.05:
		var turn_a: float = smoothstep(0.16, 0.75, turn_k) * 0.34
		var boost_a: float = smoothstep(0.25, 0.85, boost_k) * 0.26
		var cloud_a: float = smoothstep(0.05, 0.78, cloud_k) * 0.36
		var atmo_scale: float = smoothstep(0.35, 0.85, _atmo_blend)
		base_alpha = clampf((turn_a + boost_a + cloud_a) * atmo_scale, 0.0, 0.56)

	var half_w: float = clampf(_extent * ((0.0055 if not boosting else 0.0105) + cloud_k * 0.0085), 0.04, 0.22)
	var ship_up: Vector3 = global_transform.basis.y
	var cam: Camera3D = get_viewport().get_camera_3d()
	var cam_pos: Vector3 = cam.global_position if cam != null else global_position + Vector3(0.0, 10.0, 20.0)

	_sample_cd -= delta
	var push_now: bool = _sample_cd <= 0.0
	if push_now:
		_sample_cd = 0.024

	for ti in range(_tip_offsets.size()):
		var p_arr: PackedVector3Array = _hist_pos[ti]
		var a_arr: PackedFloat32Array = _hist_alpha[ti]
		var cnt: int = _hist_cnt[ti]
		var wpos: Vector3 = _track_model.to_global(_tip_offsets[ti]) if (_track_model != null and is_instance_valid(_track_model)) else to_global(_tip_offsets[ti])

		if cnt > 0 and wpos.distance_squared_to(p_arr[0]) > 90.0 * 90.0:
			cnt = 0

		if push_now:
			if cnt == 0 and base_alpha <= 0.001:
				_meshes[ti].visible = false
				continue
			var next_cnt: int = mini(cnt + 1, MAX_POINTS)
			for k in range(next_cnt - 1, 0, -1):
				p_arr[k] = p_arr[k - 1]
				a_arr[k] = a_arr[k - 1]
			p_arr[0] = wpos
			a_arr[0] = base_alpha
			cnt = next_cnt
			_hist_cnt[ti] = cnt
		elif cnt > 0:
			p_arr[0] = wpos
			a_arr[0] = base_alpha

		var im: ImmediateMesh = _im_meshes[ti]
		im.clear_surfaces()
		if cnt < 2:
			_meshes[ti].visible = false
			continue

		var max_a: float = 0.0
		for pi_check in range(cnt):
			if a_arr[pi_check] > max_a:
				max_a = a_arr[pi_check]
		if max_a <= 0.002:
			_hist_cnt[ti] = 0
			_meshes[ti].visible = false
			continue

		_meshes[ti].visible = true
		im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		var inv_denom: float = 1.0 / float(maxi(1, cnt - 1))
		for pi in range(cnt):
			var frac: float = float(pi) * inv_denom
			var pt: Vector3 = p_arr[pi]
			var a_src: float = a_arr[pi]
			var fade: float = (1.0 - frac) * (1.0 - frac) * a_src
			var col: Color = Color(_trail_color.r, _trail_color.g, _trail_color.b, fade)
			var w_cur: float = half_w * (1.0 - frac * 0.62)
			var seg_dir: Vector3 = p_arr[maxi(0, pi - 1)] - p_arr[mini(cnt - 1, pi + 1)]
			if seg_dir.length_squared() < 0.0001:
				seg_dir = -global_transform.basis.z
			else:
				seg_dir = seg_dir.normalized()
			var to_cam: Vector3 = (cam_pos - pt).normalized()
			var side: Vector3 = seg_dir.cross(to_cam)
			if side.length_squared() < 0.001:
				side = ship_up
			else:
				side = side.normalized()
			im.surface_set_color(col)
			im.surface_set_uv(Vector2(0.0, frac))
			im.surface_add_vertex(pt + side * w_cur)
			im.surface_set_color(col)
			im.surface_set_uv(Vector2(1.0, frac))
			im.surface_add_vertex(pt - side * w_cur)
		im.surface_end()
