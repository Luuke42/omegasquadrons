class_name WingtipTrails
extends Node3D

# Dynamic 3D wingtip aerodynamic condensation ribbons for starfighters.
# Strictly disabled in orbital vacuum; in atmosphere emits only under high G turn or boost.
# Uses soft additive Gaussian cross-feather + near-camera fade so foreground wingtips never slash lens.
# Strictly 7-bit ASCII.

const MAX_POINTS: int = 34

const WINGTIP_TRAIL_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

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
	return mix(
		mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
		mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

void vertex() {
	v_world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float along = clamp(UV.y, 0.0, 1.0);
	// Helical spinning tip-vortex condensation filament twisting cleanly along wake
	float helix_off = (sin(along * 26.0 - TIME * 16.0) * 0.085 + cos(along * 15.0 - TIME * 11.0) * 0.045) * smoothstep(0.04, 0.55, along);
	float ux = clamp(UV.x + helix_off, 0.0, 1.0);
	float v_edge = clamp(abs(ux * 2.0 - 1.0), 0.0, 1.0);
	// Tight aerodynamic condensation core near wingtip expanding slightly into swirling turbulent vapor wake
	float core_w = mix(3.8, 2.25, along);
	float across_g = exp(-pow((ux - 0.5) * core_w, 2.0));
	float across_t = pow(max(0.0, 1.0 - v_edge * v_edge), 1.85);
	float turb_a = n2(vec2(ux * 3.8 + sin(along * 12.0) * 0.4, along * 11.0 - TIME * 4.6));
	float turb_b = n2(vec2(ux * 7.2 - cos(along * 18.0) * 0.35, along * 22.0 - TIME * 8.2));
	float vortex_tex = mix(0.84, 0.58 + 0.62 * (turb_a * 0.65 + turb_b * 0.35), smoothstep(0.06, 0.72, along));
	float across = across_g * (0.38 + 0.62 * across_t) * vortex_tex;

	float head_in = smoothstep(0.0, 0.06, along);
	float tail_out = pow(max(0.0, 1.0 - along), 0.85);
	float cam_d = length(v_world - CAMERA_POSITION_WORLD);
	float cam_fade = smoothstep(4.2, 13.5, cam_d);
	float a = COLOR.a * across * head_in * tail_out * cam_fade;
	if (a < 0.002) {
		discard;
	}
	// Sunlit silver-white atmospheric Mie sheen over delicate blue-ice condensation core
	vec3 silver_mie = vec3(0.95, 0.98, 1.0);
	float core_pin = exp(-pow((ux - 0.5) * 6.2, 2.0)) * (1.0 - along * 0.65);
	vec3 col = mix(COLOR.rgb, silver_mie, clamp(0.46 + across * 0.32 + core_pin * 0.22, 0.0, 0.98));
	float mie_gain = 1.05 + core_pin * 0.62 + across * 0.35;
	ALBEDO = col * mie_gain;
	ALPHA = clamp(a * 1.18, 0.0, 0.72);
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

	var sid: String = ship_id.strip_edges().to_lower()
	if sid == "xwing" or sid.begins_with("xwing_t70") or sid == "xj_wing":
		_tip_offsets = [
			Vector3(-0.44, 0.14, 0.16) * extent,
			Vector3(0.44, 0.14, 0.16) * extent,
			Vector3(-0.44, -0.14, 0.16) * extent,
			Vector3(0.44, -0.14, 0.16) * extent,
		]
	elif sid == "arc170":
		_tip_offsets = [
			Vector3(-0.48, 0.02, 0.08) * extent,
			Vector3(0.48, 0.02, 0.08) * extent,
		]
	elif sid == "uwing":
		_tip_offsets = [
			Vector3(-0.46, 0.01, 0.10) * extent,
			Vector3(0.46, 0.01, 0.10) * extent,
		]
	elif sid == "bwing":
		_tip_offsets = [
			Vector3(-0.24, 0.02, 0.08) * extent,
			Vector3(0.24, 0.02, 0.08) * extent,
			Vector3(0.0, -0.46, 0.10) * extent,
		]
	elif sid == "ywing" or sid == "btlb_ywing":
		_tip_offsets = [
			Vector3(-0.25, -0.01, 0.42) * extent,
			Vector3(0.25, -0.01, 0.42) * extent,
		]
	elif sid == "awing" or sid == "rz2_awing":
		_tip_offsets = [
			Vector3(-0.34, 0.01, 0.36) * extent,
			Vector3(0.34, 0.01, 0.36) * extent,
		]
	elif sid == "n1":
		_tip_offsets = [
			Vector3(-0.34, -0.01, 0.24) * extent,
			Vector3(0.34, -0.01, 0.24) * extent,
		]
	elif sid.begins_with("delta7"):
		_tip_offsets = [
			Vector3(-0.32, -0.02, 0.26) * extent,
			Vector3(0.32, -0.02, 0.26) * extent,
		]
	elif sid.begins_with("eta2"):
		_tip_offsets = [
			Vector3(-0.38, 0.11, 0.18) * extent,
			Vector3(0.38, 0.11, 0.18) * extent,
			Vector3(-0.38, -0.11, 0.18) * extent,
			Vector3(0.38, -0.11, 0.18) * extent,
		]
	elif sid == "razor_crest":
		_tip_offsets = [
			Vector3(-0.42, 0.12, 0.14) * extent,
			Vector3(0.42, 0.12, 0.14) * extent,
		]
	elif sid == "gauntlet":
		_tip_offsets = [
			Vector3(-0.48, 0.0, 0.12) * extent,
			Vector3(0.48, 0.0, 0.12) * extent,
		]
	elif sid == "fang_fighter":
		_tip_offsets = [
			Vector3(-0.44, 0.0, 0.14) * extent,
			Vector3(0.44, 0.0, 0.14) * extent,
		]
	elif sid == "twilight":
		_tip_offsets = [
			Vector3(0.46, 0.02, 0.10) * extent,
			Vector3(0.0, -0.42, 0.12) * extent,
		]
	elif sid == "tie_striker" or sid == "tie_reaper":
		_tip_offsets = [
			Vector3(-0.46, 0.0, 0.12) * extent,
			Vector3(0.46, 0.0, 0.12) * extent,
		]
	elif sid == "tie_interceptor" or sid == "fo_tie_silencer" or sid == "fo_tie_whisper":
		_tip_offsets = [
			Vector3(-0.34, 0.22, -0.12) * extent,
			Vector3(0.34, 0.22, -0.12) * extent,
			Vector3(-0.34, -0.22, -0.12) * extent,
			Vector3(0.34, -0.22, -0.12) * extent,
		]
	elif sid.begins_with("tie_") or sid.begins_with("fo_tie"):
		_tip_offsets = [
			Vector3(-0.29, 0.24, 0.12) * extent,
			Vector3(0.29, 0.24, 0.12) * extent,
			Vector3(-0.29, -0.24, 0.12) * extent,
			Vector3(0.29, -0.24, 0.12) * extent,
		]
	elif sid == "falcon" or sid == "ghost":
		_tip_offsets = [
			Vector3(-0.38, 0.0, 0.22) * extent,
			Vector3(0.38, 0.0, 0.22) * extent,
		]
	elif sid == "laat":
		_tip_offsets = [
			Vector3(-0.45, 0.08, 0.06) * extent,
			Vector3(0.45, 0.08, 0.06) * extent,
		]
	elif sid == "snowspeeder":
		_tip_offsets = [
			Vector3(-0.44, -0.01, 0.22) * extent,
			Vector3(0.44, -0.01, 0.22) * extent,
		]
	elif sid.begins_with("vwing"):
		_tip_offsets = [
			Vector3(-0.32, 0.22, 0.18) * extent,
			Vector3(0.32, 0.22, 0.18) * extent,
			Vector3(-0.32, -0.22, 0.18) * extent,
			Vector3(0.32, -0.22, 0.18) * extent,
		]
	elif sid == "z95":
		_tip_offsets = [
			Vector3(-0.45, 0.01, 0.12) * extent,
			Vector3(0.45, 0.01, 0.12) * extent,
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
	var turn_k: float = clampf((g_load - 0.08) * 1.55, 0.0, 1.0)
	var boost_k: float = 1.0 if boosting else 0.0
	var cloud_k: float = clampf((_cloud_humidity - 0.12) * 1.55, 0.0, 1.0)
	var base_alpha: float = 0.0
	if turn_k > 0.14 or boost_k > 0.25 or cloud_k > 0.05:
		var turn_a: float = smoothstep(0.14, 0.68, turn_k) * 0.44
		var boost_a: float = smoothstep(0.25, 0.85, boost_k) * 0.32
		var cloud_a: float = smoothstep(0.05, 0.78, cloud_k) * 0.40
		var atmo_scale: float = smoothstep(0.35, 0.82, _atmo_blend)
		base_alpha = clampf((turn_a + boost_a + cloud_a) * atmo_scale, 0.0, 0.68)

	var half_w: float = clampf(_extent * ((0.0072 if not boosting else 0.0128) + turn_k * 0.0045 + cloud_k * 0.0095), 0.055, 0.28)
	var ship_up: Vector3 = global_transform.basis.y
	var cam: Camera3D = get_viewport().get_camera_3d()
	var cam_pos: Vector3 = cam.global_position if cam != null else global_position + Vector3(0.0, 10.0, 20.0)

	_sample_cd -= delta
	var push_now: bool = _sample_cd <= 0.0
	if push_now:
		_sample_cd = 0.020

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
