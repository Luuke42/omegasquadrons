class_name WingtipTrails
extends Node3D

# Dynamic 3D wingtip aerodynamic contrail ribbons for starfighters.
# Opacity scales with turn G-load, boost state & atmospheric density.
# Strictly 7-bit ASCII.

const MAX_POINTS: int = 26

var _tip_offsets: Array[Vector3] = []
var _histories: Array[Array] = []
var _meshes: Array[MeshInstance3D] = []
var _im_meshes: Array[ImmediateMesh] = []
var _mat: StandardMaterial3D = null
var _extent: float = 12.0
var _sample_cd: float = 0.0
var _trail_color: Color = Color(0.76, 0.90, 1.0)
var _in_atmo: bool = true
var _track_model: Node3D = null

func setup(ship_id: String, extent: float, trail_col: Color = Color(0.76, 0.90, 1.0), track_model: Node3D = null) -> void:
	_extent = extent
	_trail_color = trail_col
	_track_model = track_model
	_tip_offsets.clear()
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

	_mat = StandardMaterial3D.new()
	_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_mat.vertex_color_use_as_albedo = true

	for _i in range(_tip_offsets.size()):
		var im := ImmediateMesh.new()
		var mi := MeshInstance3D.new()
		mi.top_level = true
		mi.mesh = im
		mi.material_override = _mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mi)
		_im_meshes.append(im)
		_meshes.append(mi)
		_histories.append([])

func set_atmosphere_active(active: bool) -> void:
	_in_atmo = active

func clear_trails() -> void:
	for i in range(_histories.size()):
		_histories[i].clear()
		if i < _im_meshes.size():
			_im_meshes[i].clear_surfaces()

func update_trails(delta: float, g_load: float, boosting: bool, is_visible_mode: bool) -> void:
	if not is_visible_mode:
		for i in range(_meshes.size()):
			_meshes[i].visible = false
		return
	for i in range(_meshes.size()):
		_meshes[i].visible = true

	var atmo_mul: float = 1.0 if _in_atmo else 0.55
	var turn_k: float = clampf((g_load - 0.10) * 1.4, 0.0, 1.0)
	var base_alpha: float = clampf((0.025 + turn_k * 0.34 + (0.36 if boosting else 0.0)) * atmo_mul, 0.0, 0.56)
	var half_w: float = clampf(_extent * (0.0045 if not boosting else 0.0085), 0.035, 0.13)
	var ship_up := global_transform.basis.y
	var cam := get_viewport().get_camera_3d()
	var cam_pos := cam.global_position if cam != null else global_position + Vector3(0.0, 10.0, 20.0)

	_sample_cd -= delta
	var push_now: bool = _sample_cd <= 0.0
	if push_now:
		_sample_cd = 0.025

	for ti in range(_tip_offsets.size()):
		var hist: Array = _histories[ti]
		var wpos: Vector3 = _track_model.to_global(_tip_offsets[ti]) if (_track_model != null and is_instance_valid(_track_model)) else to_global(_tip_offsets[ti])
		if push_now:
			hist.push_front({"pos": wpos, "a": base_alpha})
			while hist.size() > MAX_POINTS:
				hist.pop_back()
		elif not hist.is_empty():
			hist[0]["pos"] = wpos
			hist[0]["a"] = base_alpha

		var im := _im_meshes[ti]
		im.clear_surfaces()
		var cnt := hist.size()
		if cnt < 2:
			continue

		im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for pi in range(cnt):
			var frac: float = float(pi) / float(maxi(1, cnt - 1))
			var pt: Vector3 = hist[pi]["pos"]
			var a_src: float = float(hist[pi]["a"])
			var fade: float = (1.0 - frac) * (1.0 - frac) * a_src
			var col := Color(_trail_color.r, _trail_color.g, _trail_color.b, fade)
			var w_cur: float = half_w * (1.0 - frac * 0.65)
			var seg_dir: Vector3 = ((hist[maxi(0, pi - 1)]["pos"] as Vector3) - (hist[mini(cnt - 1, pi + 1)]["pos"] as Vector3))
			if seg_dir.length_squared() < 0.0001:
				seg_dir = -global_transform.basis.z
			else:
				seg_dir = seg_dir.normalized()
			var to_cam := (cam_pos - pt).normalized()
			var side := seg_dir.cross(to_cam)
			if side.length_squared() < 0.001:
				side = ship_up
			else:
				side = side.normalized()
			im.surface_set_color(col)
			im.surface_add_vertex(pt + side * w_cur)
			im.surface_set_color(col)
			im.surface_add_vertex(pt - side * w_cur)
		im.surface_end()
