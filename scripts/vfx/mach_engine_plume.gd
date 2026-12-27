class_name MachEnginePlume
extends Node3D

# Pillar 7: 3D Volumetric Tapered Mach-Diamond Plasma Engine Plumes.
# Multi-layered sculpted 3D geometry (>= 24 radial segments, smooth analytic normals):
#   - Nested incandescent inner Mach-diamond plasma core cone
#   - Outer Fresnel ionized plasma sheath cone
#   - Sculpted nozzle throat core dome for zero dead-aft hollow collapse
# Supports dynamic Throttle, Boost elongation & standing Mach shock diamonds,
# Pure Drift electric blue-white overdrive flare, Engine Power overcharge,
# Ion-Stun erratic sputter/extinguish, and live S-foil nozzle tracking.
# Strictly 7-bit ASCII. Zero screen-texture reads. Zero res:// file_exists calls.

const MACH_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform vec3 engine_col : source_color = vec3(1.0, 0.18, 0.44);
uniform float throttle = 0.65;
uniform float boost_amt = 0.0;
uniform float drift_flare = 0.0;
uniform float ion_stun = 0.0;
uniform float overcharge = 0.0;
uniform float is_outer = 0.0;
uniform float gain_scale = 1.0;
uniform float seed_phase = 0.0;

varying float v_along;
varying float v_theta;

void vertex() {
	float along = clamp(UV.y, 0.0, 1.0);
	v_along = along;
	v_theta = UV.x * 6.2831853;
	// Subtle high-frequency supersonic shear flutter along tail & erratic ion-stun shudder
	float flutter_env = smoothstep(0.10, 0.85, along) * (1.0 - smoothstep(0.88, 1.0, along));
	float dyn_amp = (0.018 + boost_amt * 0.030 + overcharge * 0.014 + ion_stun * 0.055);
	float wave_a = sin(along * 24.0 - TIME * 42.0 + seed_phase);
	float wave_b = cos(v_theta * 3.0 + along * 14.0 - TIME * 29.0 - seed_phase);
	float rad_mod = 1.0 + (wave_a * 0.65 + wave_b * 0.35) * dyn_amp * flutter_env;
	VERTEX.xy *= rad_mod;
}

void fragment() {
	float along = clamp(v_along, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);

	// Ion-stun erratic sputter -> collapse to dying embers -> extinguished when fully disabled
	float sput_a = sin(TIME * 41.0 + seed_phase * 3.1 + along * 11.0);
	float sput_b = cos(TIME * 27.0 - seed_phase * 2.3 - along * 17.0);
	float sput_n = clamp(0.5 + 0.5 * (sput_a * 0.62 + sput_b * 0.38), 0.0, 1.0);
	float sput_gate = smoothstep(mix(0.0, 0.72, ion_stun), mix(0.05, 0.96, ion_stun), sput_n);
	float ion_alive = mix(1.0, sput_gate * max(0.0, 1.0 - ion_stun * 0.92), smoothstep(0.02, 0.25, ion_stun));
	if (ion_alive < 0.008) {
		discard;
	}

	// Nozzle throat dome layer (is_outer > 1.5) ensures crisp blazing core even from dead-aft 0 deg
	if (is_outer > 1.5) {
		float dome_ndv = pow(ndv, 1.35);
		float dome_rad = pow(max(0.0, 1.0 - along), 0.85);
		float hot_e = dome_ndv * dome_rad * mix(0.62, 1.65, clamp(throttle * 0.55 + boost_amt * 0.85 + overcharge * 0.35, 0.0, 1.4));
		vec3 drift_c = vec3(0.42, 0.92, 1.0);
		vec3 base_c = mix(engine_col, drift_c, clamp(drift_flare * 0.82, 0.0, 0.90));
		vec3 white_c = mix(vec3(1.0, 0.98, 0.94), vec3(0.92, 0.99, 1.0), clamp(drift_flare, 0.0, 1.0));
		vec3 col = mix(base_c, white_c, clamp(0.68 + dome_ndv * 0.28, 0.0, 0.98));
		if (ion_stun > 0.05) {
			col = mix(col, vec3(0.32, 0.78, 1.0), clamp(ion_stun * 0.55, 0.0, 0.65));
		}
		float final_e = hot_e * ion_alive * gain_scale;
		if (final_e < 0.005) {
			discard;
		}
		ALBEDO = col * final_e * 3.8;
		ALPHA = clamp(final_e * 0.88, 0.0, 0.94);
	} else {
		// View-angle Fresnel volumetric soft edge (zero hard polygon silhouettes from any angle!)
		float fresnel_pow = mix(1.42, 1.68, clamp(is_outer, 0.0, 1.0));
		float fresnel_vol = pow(ndv, fresnel_pow);

		// Repeating standing Mach shock diamonds along supersonic jet axis
		float active_drive = clamp(throttle * 0.55 + boost_amt * 0.95 + overcharge * 0.38 + drift_flare * 0.55, 0.0, 1.6);
		float diamond_freq = mix(20.0, 29.0, clamp(boost_amt * 0.85 + overcharge * 0.25, 0.0, 1.0));
		float flow_speed = mix(12.0, 32.0, clamp(active_drive * 0.75, 0.0, 1.2));
		// Standing shock-cell wave (slow shimmering nodes) + fast supersonic plasma flow modulation
		float stand_cos = 0.5 + 0.5 * cos(along * diamond_freq - TIME * (flow_speed * 0.16) + seed_phase);
		float flow_cos = 0.5 + 0.5 * cos(along * (diamond_freq * 1.85) - TIME * flow_speed + seed_phase * 1.4);
		float mach_diamonds = pow(stand_cos, 3.0) * (0.74 + 0.26 * flow_cos);

		// Axial striations and envelope (smooth nozzle entry -> standing shock zone -> feathered tail)
		float entry_in = smoothstep(0.0, mix(0.035, 0.065, is_outer), along);
		float tip_fade = pow(max(0.0, 1.0 - along), mix(1.22, 1.68, is_outer));
		float diamond_zone = smoothstep(0.04, 0.14, along) * pow(max(0.0, 1.0 - along), 0.58);
		float striation = 0.88 + 0.12 * sin(v_theta * 7.0 + along * 9.0 - TIME * 19.0 + seed_phase);

		float diamond_gain = mix(0.55, 2.35, clamp(boost_amt * 0.95 + overcharge * 0.40 + drift_flare * 0.65, 0.0, 1.35));
		float base_body = mix(0.46, 0.86, clamp(throttle * 0.65 + boost_amt * 0.45, 0.0, 1.0));
		float core_profile = base_body + mach_diamonds * diamond_zone * diamond_gain * mix(1.30, 0.52, is_outer);

		// Thermal color ramp: blazing white-hot nozzle throat & Mach shock nodes -> canonical faction hue -> feathered tail
		vec3 drift_col = vec3(0.38, 0.90, 1.0);
		vec3 faction_c = mix(engine_col, drift_col, clamp(drift_flare * 0.84, 0.0, 0.92));
		// Slightly deepen hue in outer ionized sheath so AgX retains vibrant Star Wars engine identity
		float f_mx = max(faction_c.r, max(faction_c.g, max(faction_c.b, 0.001)));
		vec3 rich_sheath = pow(clamp(faction_c / f_mx, vec3(0.0), vec3(1.0)), vec3(1.28)) * f_mx;
		vec3 hot_white = mix(vec3(1.0, 0.97, 0.92), vec3(0.92, 0.99, 1.0), clamp(drift_flare * 0.9 + (1.0 - faction_c.r) * 0.45, 0.0, 1.0));

		float throat_heat = pow(max(0.0, 1.0 - smoothstep(0.0, 0.28, along)), 1.55);
		float node_heat = mach_diamonds * diamond_zone * clamp(0.45 + boost_amt * 0.75 + overcharge * 0.30, 0.0, 1.25);
		float white_mix = clamp((throat_heat * 0.86 + node_heat * 0.78) * pow(ndv, 1.15) * mix(1.0, 0.30, is_outer), 0.0, 0.96);

		vec3 body_col = mix(faction_c, rich_sheath, clamp(is_outer * 0.85 + along * 0.35, 0.0, 1.0));
		vec3 col = mix(body_col, hot_white, white_mix);
		if (ion_stun > 0.05) {
			vec3 sput_col = mix(vec3(0.28, 0.78, 1.0), vec3(1.0, 0.48, 0.14), sput_n);
			col = mix(col, sput_col, clamp(ion_stun * 0.65, 0.0, 0.72));
		}

		float layer_gain = mix(3.25, 1.65, is_outer);
		float drive_boost = mix(0.68, 1.68, clamp(throttle * 0.42 + boost_amt * 0.82 + drift_flare * 0.58 + overcharge * 0.30, 0.0, 1.35));
		float energy = entry_in * tip_fade * fresnel_vol * core_profile * striation * ion_alive;
		if (energy < 0.004) {
			discard;
		}
		ALBEDO = col * energy * layer_gain * drive_boost * gain_scale;
		ALPHA = clamp(energy * mix(0.92, 0.62, is_outer), 0.0, 0.95);
	}
}
"""

static var _shared_shader: Shader = null
static var _mesh_core_hi: ArrayMesh = null
static var _mesh_sheath_hi: ArrayMesh = null
static var _mesh_throat_hi: ArrayMesh = null
static var _mesh_core_mob: ArrayMesh = null
static var _mesh_sheath_mob: ArrayMesh = null
static var _mesh_throat_mob: ArrayMesh = null

var _nozzle_pivots: Array[Node3D] = []
var _track_nodes: Array[Node3D] = []
var _nozzle_base_scales: Array[Vector3] = []
var _core_mats: Array[ShaderMaterial] = []
var _sheath_mats: Array[ShaderMaterial] = []
var _throat_mats: Array[ShaderMaterial] = []
var _all_meshes: Array[MeshInstance3D] = []

var _engine_col: Color = Color(1.0, 0.18, 0.44)
var _extent: float = 12.5
var _mobile_mode: bool = false
var _subtle_plume: bool = false
var _gain_scale: float = 1.0
var _visual_layers: int = 1

# Smoothly filtered dynamic flight state
var _cur_throttle: float = 0.65
var _cur_boost: float = 0.0
var _cur_drift: float = 0.0
var _cur_ion: float = 0.0
var _cur_overcharge: float = 0.0


static func _eval_profile_radius(u: float, mode: int) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	if mode == 2:
		# Sculpted hemispherical nozzle throat dome (z = 0..0.24)
		return maxf(0.015, sin((1.0 - c) * PI * 0.5) * 0.86)
	if mode == 1:
		# Outer ionized Fresnel sheath: gentle under-expanded bell then soft feather taper
		var bell: float = 1.0 + 0.16 * sin(minf(c * 3.4, PI))
		var taper: float = pow(maxf(0.0, 1.0 - c), 0.72)
		return maxf(0.04, 1.02 * bell * taper)
	# Inner incandescent Mach-diamond core cone with subtle supersonic Prandtl-Meyer cell undulation
	var bulge: float = 1.0 + 0.09 * sin(minf(c * 4.5, PI))
	var cells: float = 1.0 + 0.045 * cos(c * 24.0) * (1.0 - c)
	var taper_c: float = pow(maxf(0.0, 1.0 - c), 0.88)
	return maxf(0.02, 0.70 * bulge * cells * taper_c)


static func _build_volumetric_plume_mesh(radial_segs: int, rings: int, mode: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = maxi(24, radial_segs)
	var r_cnt: int = maxi(6, rings)
	var z_max: float = 0.22 if mode == 2 else 1.0
	var du: float = 1.0 / float(r_cnt)

	for ri in range(r_cnt):
		var u0: float = float(ri) * du
		var u1: float = float(ri + 1) * du
		var z0: float = u0 * z_max
		var z1: float = u1 * z_max
		var rad0: float = _eval_profile_radius(u0, mode)
		var rad1: float = _eval_profile_radius(u1, mode)

		var eps: float = 0.01
		var dr0: float = (_eval_profile_radius(minf(1.0, u0 + eps), mode) - _eval_profile_radius(maxf(0.0, u0 - eps), mode)) / maxf(0.001, (minf(1.0, u0 + eps) - maxf(0.0, u0 - eps)) * z_max)
		var dr1: float = (_eval_profile_radius(minf(1.0, u1 + eps), mode) - _eval_profile_radius(maxf(0.0, u1 - eps), mode)) / maxf(0.001, (minf(1.0, u1 + eps) - maxf(0.0, u1 - eps)) * z_max)

		for si in range(segs):
			var f0: float = float(si) / float(segs)
			var f1: float = float(si + 1) / float(segs)
			var t0: float = f0 * TAU
			var t1: float = f1 * TAU
			var c0: float = cos(t0)
			var s0: float = sin(t0)
			var c1: float = cos(t1)
			var s1: float = sin(t1)

			var p00 := Vector3(c0 * rad0, s0 * rad0, z0)
			var p10 := Vector3(c1 * rad0, s1 * rad0, z0)
			var p01 := Vector3(c0 * rad1, s0 * rad1, z1)
			var p11 := Vector3(c1 * rad1, s1 * rad1, z1)

			var n00 := Vector3(c0, s0, -dr0).normalized()
			var n10 := Vector3(c1, s1, -dr0).normalized()
			var n01 := Vector3(c0, s0, -dr1).normalized()
			var n11 := Vector3(c1, s1, -dr1).normalized()

			# Godot clockwise front-face winding pointing outward
			st.set_normal(n00); st.set_uv(Vector2(f0, u0)); st.add_vertex(p00)
			st.set_normal(n01); st.set_uv(Vector2(f0, u1)); st.add_vertex(p01)
			st.set_normal(n11); st.set_uv(Vector2(f1, u1)); st.add_vertex(p11)

			st.set_normal(n00); st.set_uv(Vector2(f0, u0)); st.add_vertex(p00)
			st.set_normal(n11); st.set_uv(Vector2(f1, u1)); st.add_vertex(p11)
			st.set_normal(n10); st.set_uv(Vector2(f1, u0)); st.add_vertex(p10)

	return st.commit()


static func _ensure_shared_resources(mobile_mode: bool) -> void:
	if _shared_shader == null:
		_shared_shader = Shader.new()
		_shared_shader.code = MACH_PLUME_SHADER
	if mobile_mode:
		if _mesh_core_mob == null:
			_mesh_core_mob = _build_volumetric_plume_mesh(24, 10, 0)
		if _mesh_sheath_mob == null:
			_mesh_sheath_mob = _build_volumetric_plume_mesh(24, 10, 1)
		if _mesh_throat_mob == null:
			_mesh_throat_mob = _build_volumetric_plume_mesh(24, 6, 2)
	else:
		if _mesh_core_hi == null:
			_mesh_core_hi = _build_volumetric_plume_mesh(28, 16, 0)
		if _mesh_sheath_hi == null:
			_mesh_sheath_hi = _build_volumetric_plume_mesh(28, 16, 1)
		if _mesh_throat_hi == null:
			_mesh_throat_hi = _build_volumetric_plume_mesh(24, 8, 2)


func _clear_plumes() -> void:
	for pv in _nozzle_pivots:
		if pv != null and is_instance_valid(pv):
			pv.queue_free()
	_nozzle_pivots.clear()
	_track_nodes.clear()
	_nozzle_base_scales.clear()
	_core_mats.clear()
	_sheath_mats.clear()
	_throat_mats.clear()
	_all_meshes.clear()


func setup_from_nozzles(
	nozzle_positions: Array[Vector3],
	engine_col: Color,
	extent: float,
	mobile_mode: bool = false
) -> void:
	_clear_plumes()
	_engine_col = engine_col
	_extent = maxf(2.0, extent)
	_mobile_mode = mobile_mode
	_subtle_plume = false
	_gain_scale = 1.0
	_ensure_shared_resources(mobile_mode)

	var positions: Array[Vector3] = nozzle_positions
	if positions.is_empty():
		positions = [Vector3(0.0, 0.0, _extent * 0.42)]

	var n_cnt: int = positions.size()
	var count_mul: float = 0.88 if n_cnt >= 4 else (0.96 if n_cnt >= 2 else 1.12)
	var default_r: float = clampf(_extent * 0.028 * count_mul, 0.14, 1.05)
	var default_len: float = clampf(default_r * 9.2, _extent * 0.16, _extent * 0.36)
	var scales: Array[Vector3] = []
	for _i in range(n_cnt):
		scales.append(Vector3(default_r, default_r, default_len))

	_build_nozzle_assemblies(positions, scales, [])


func setup_from_ship_model(
	model_root: Node3D,
	spec: Dictionary,
	extent: float,
	mobile_mode: bool = false
) -> void:
	_clear_plumes()
	_extent = maxf(2.0, extent)
	_mobile_mode = mobile_mode
	var gmul: float = float(spec.get("eng_gain", 1.0))
	if gmul <= 0.001:
		return
	var ecol: Color = spec.get("engine", Color(1.0, 0.18, 0.44)) as Color
	_engine_col = ecol
	_subtle_plume = bool(spec.get("subtle_plume", false))
	_gain_scale = clampf(gmul, 0.35, 1.35) * (0.68 if _subtle_plume else 1.0)
	_ensure_shared_resources(mobile_mode)

	var shape: String = str(spec.get("eng_shape", "round"))
	var positions: Array[Vector3] = []
	var scales: Array[Vector3] = []
	var track_list: Array[Node3D] = []

	if shape == "arc":
		# Iconic Millennium Falcon curved blue sublight stern array: 5 fan-aligned volumetric Mach jets
		var arc_r: float = float(spec.get("arc_radius", 0.365)) * _extent
		var arc_cz: float = float(spec.get("arc_center_z", 0.133)) * _extent
		var arc_y: float = float(spec.get("arc_y", -0.016)) * _extent
		var arc_h: float = float(spec.get("arc_h", 0.032)) * _extent
		var arc_half: float = deg_to_rad(float(spec.get("arc_half_deg", 48.0))) * 0.78
		var jet_cnt: int = 3 if mobile_mode else 5
		var jr_x: float = clampf(arc_r * arc_half / float(jet_cnt) * 0.85, 0.32, 1.65)
		var jr_y: float = clampf(arc_h * 0.82, 0.18, 0.92)
		var j_len: float = clampf(_extent * 0.24, 2.2, 7.5)
		for ji in range(jet_cnt):
			var f: float = (float(ji) / float(maxi(1, jet_cnt - 1))) * 2.0 - 1.0
			var ang: float = f * arc_half
			positions.append(Vector3(sin(ang) * arc_r, arc_y, arc_cz + cos(ang) * arc_r))
			scales.append(Vector3(jr_x, jr_y, j_len))
			track_list.append(null)
	else:
		var use_3d: bool = spec.has("engines3d")
		var offsets: Array = spec.get("engines3d", []) if use_3d else spec.get("engines", [[-0.12, 0.0], [0.12, 0.0]])
		var ez: float = float(spec.get("eng_z", 0.32)) * _extent
		var er: float = float(spec.get("eng_r", 0.028)) * _extent
		var bw: float = float(spec.get("eng_w", 0.06)) * _extent
		var bh: float = float(spec.get("eng_h", 0.016)) * _extent

		var base_rx: float = clampf((bw * 0.56) if shape == "bar" else (er * 1.12), 0.10, 1.45)
		var base_ry: float = clampf((bh * 0.92) if shape == "bar" else (er * 1.12), 0.09, 1.45)
		var base_len: float = clampf(maxf(base_rx, base_ry) * (7.2 if _subtle_plume else 9.6), _extent * 0.14, _extent * 0.36)

		for ei in range(offsets.size()):
			var off: Array = offsets[ei] as Array
			var ox: float = float(off[0]) * _extent
			var oy: float = float(off[1]) * _extent
			var oez: float = (float(off[2]) * _extent) if use_3d else ez
			var fallback_pos := Vector3(ox, oy, oez)
			var eng_node: Node3D = null
			if model_root != null and is_instance_valid(model_root):
				eng_node = model_root.find_child("EngineGlow_%d" % ei, true, false) as Node3D
				if eng_node != null:
					_hide_legacy_cylinder_plume(eng_node)
					fallback_pos = _node_local_pos_in_root(eng_node, model_root)
			positions.append(fallback_pos)
			scales.append(Vector3(base_rx, base_ry, base_len))
			track_list.append(eng_node)

	if positions.is_empty():
		setup_from_nozzles([Vector3(0.0, 0.0, _extent * 0.42)], ecol, _extent, mobile_mode)
		return

	_build_nozzle_assemblies(positions, scales, track_list)


static func _hide_legacy_cylinder_plume(eng_node: Node3D) -> void:
	for ch in eng_node.get_children():
		if ch is MeshInstance3D:
			var mi := ch as MeshInstance3D
			if mi.mesh is CylinderMesh:
				mi.visible = false


static func _node_local_pos_in_root(node: Node3D, root: Node3D) -> Vector3:
	if node == root:
		return Vector3.ZERO
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != root:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf.origin


func _build_nozzle_assemblies(
	positions: Array[Vector3],
	scales: Array[Vector3],
	track_list: Array[Node3D]
) -> void:
	var core_mesh: ArrayMesh = _mesh_core_mob if _mobile_mode else _mesh_core_hi
	var sheath_mesh: ArrayMesh = _mesh_sheath_mob if _mobile_mode else _mesh_sheath_hi
	var throat_mesh: ArrayMesh = _mesh_throat_mob if _mobile_mode else _mesh_throat_hi

	for i in range(positions.size()):
		var piv := Node3D.new()
		piv.name = "MachNozzle_%d" % i
		piv.position = positions[i]
		add_child(piv)

		var seed_ph: float = float(i) * 1.73 + 0.41
		var c_mat := ShaderMaterial.new()
		c_mat.shader = _shared_shader
		c_mat.render_priority = 2
		c_mat.set_shader_parameter("engine_col", _engine_col)
		c_mat.set_shader_parameter("throttle", _cur_throttle)
		c_mat.set_shader_parameter("boost_amt", _cur_boost)
		c_mat.set_shader_parameter("drift_flare", _cur_drift)
		c_mat.set_shader_parameter("ion_stun", _cur_ion)
		c_mat.set_shader_parameter("overcharge", _cur_overcharge)
		c_mat.set_shader_parameter("is_outer", 0.0)
		c_mat.set_shader_parameter("gain_scale", _gain_scale)
		c_mat.set_shader_parameter("seed_phase", seed_ph)

		var core_mi := MeshInstance3D.new()
		core_mi.name = "MachCore"
		core_mi.mesh = core_mesh
		core_mi.material_override = c_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		core_mi.layers = _visual_layers
		piv.add_child(core_mi)
		_all_meshes.append(core_mi)

		var s_mat := ShaderMaterial.new()
		s_mat.shader = _shared_shader
		s_mat.render_priority = 1
		s_mat.set_shader_parameter("engine_col", _engine_col)
		s_mat.set_shader_parameter("throttle", _cur_throttle)
		s_mat.set_shader_parameter("boost_amt", _cur_boost)
		s_mat.set_shader_parameter("drift_flare", _cur_drift)
		s_mat.set_shader_parameter("ion_stun", _cur_ion)
		s_mat.set_shader_parameter("overcharge", _cur_overcharge)
		s_mat.set_shader_parameter("is_outer", 1.0)
		s_mat.set_shader_parameter("gain_scale", _gain_scale)
		s_mat.set_shader_parameter("seed_phase", seed_ph + 0.65)

		var sheath_mi := MeshInstance3D.new()
		sheath_mi.name = "MachSheath"
		sheath_mi.mesh = sheath_mesh
		sheath_mi.material_override = s_mat
		sheath_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		sheath_mi.layers = _visual_layers
		piv.add_child(sheath_mi)
		_all_meshes.append(sheath_mi)

		var t_mat: ShaderMaterial = null
		if not _mobile_mode:
			t_mat = ShaderMaterial.new()
			t_mat.shader = _shared_shader
			t_mat.render_priority = 3
			t_mat.set_shader_parameter("engine_col", _engine_col)
			t_mat.set_shader_parameter("throttle", _cur_throttle)
			t_mat.set_shader_parameter("boost_amt", _cur_boost)
			t_mat.set_shader_parameter("drift_flare", _cur_drift)
			t_mat.set_shader_parameter("ion_stun", _cur_ion)
			t_mat.set_shader_parameter("overcharge", _cur_overcharge)
			t_mat.set_shader_parameter("is_outer", 2.0)
			t_mat.set_shader_parameter("gain_scale", _gain_scale)
			t_mat.set_shader_parameter("seed_phase", seed_ph)

			var throat_mi := MeshInstance3D.new()
			throat_mi.name = "MachThroat"
			throat_mi.mesh = throat_mesh
			throat_mi.material_override = t_mat
			throat_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			throat_mi.layers = _visual_layers
			piv.add_child(throat_mi)
			_all_meshes.append(throat_mi)

		var sc: Vector3 = scales[i] if i < scales.size() else Vector3(0.3, 0.3, 2.8)
		piv.scale = sc
		_nozzle_pivots.append(piv)
		_nozzle_base_scales.append(sc)
		_track_nodes.append(track_list[i] if i < track_list.size() else null)
		_core_mats.append(c_mat)
		_sheath_mats.append(s_mat)
		_throat_mats.append(t_mat)


func set_visual_layers(layer_mask: int) -> void:
	_visual_layers = layer_mask
	for mi in _all_meshes:
		if mi != null and is_instance_valid(mi):
			mi.layers = layer_mask


func get_nozzle_count() -> int:
	return _nozzle_pivots.size()


func update_plume(
	delta: float,
	throttle: float,
	boost_amt: float,
	drift_amt: float,
	ion_stunned: bool,
	engine_power_overcharge: bool
) -> void:
	if _nozzle_pivots.is_empty():
		return

	var dt: float = clampf(delta, 0.0, 0.1)
	var k_fast: float = 1.0 - exp(-dt * 12.0) if dt > 0.0001 else 1.0
	var k_ion: float = 1.0 - exp(-dt * 8.5) if dt > 0.0001 else 1.0

	var tgt_thr: float = clampf(throttle, 0.0, 1.2)
	var tgt_bst: float = clampf(boost_amt, 0.0, 1.0)
	var tgt_drf: float = clampf(drift_amt, 0.0, 1.0)
	var tgt_ion: float = 1.0 if ion_stunned else 0.0
	var tgt_ovr: float = 1.0 if engine_power_overcharge else 0.0

	_cur_throttle = lerpf(_cur_throttle, tgt_thr, k_fast)
	_cur_boost = lerpf(_cur_boost, tgt_bst, k_fast)
	_cur_drift = lerpf(_cur_drift, tgt_drf, k_fast)
	_cur_ion = lerpf(_cur_ion, tgt_ion, k_ion)
	_cur_overcharge = lerpf(_cur_overcharge, tgt_ovr, k_fast)

	# Supersonic nozzle plume elongation & radial expansion curves
	var len_mul: float = lerpf(0.56, 1.28, clampf(_cur_throttle, 0.0, 1.0))
	len_mul += _cur_boost * 1.48
	len_mul += _cur_overcharge * 0.24
	len_mul += _cur_drift * 0.42
	len_mul *= maxf(0.14, 1.0 - _cur_ion * 0.82)

	var rad_mul: float = lerpf(0.82, 1.06, clampf(_cur_throttle, 0.0, 1.0))
	rad_mul += _cur_boost * 0.26
	rad_mul += _cur_drift * 0.24
	rad_mul += _cur_overcharge * 0.08
	rad_mul *= maxf(0.32, 1.0 - _cur_ion * 0.62)

	var parent_n: Node3D = get_parent() as Node3D
	var cnt: int = _nozzle_pivots.size()
	for i in range(cnt):
		var piv: Node3D = _nozzle_pivots[i]
		if piv == null or not is_instance_valid(piv):
			continue
		# Track live S-foil engine nozzle positions seamlessly
		var trk: Node3D = _track_nodes[i] if i < _track_nodes.size() else null
		if trk != null and is_instance_valid(trk) and parent_n != null and is_instance_valid(parent_n):
			piv.position = _node_local_pos_in_root(trk, parent_n)
		var base_sc: Vector3 = _nozzle_base_scales[i]
		piv.scale = Vector3(base_sc.x * rad_mul, base_sc.y * rad_mul, base_sc.z * len_mul)

		var cm: ShaderMaterial = _core_mats[i]
		if cm != null:
			cm.set_shader_parameter("throttle", _cur_throttle)
			cm.set_shader_parameter("boost_amt", _cur_boost)
			cm.set_shader_parameter("drift_flare", _cur_drift)
			cm.set_shader_parameter("ion_stun", _cur_ion)
			cm.set_shader_parameter("overcharge", _cur_overcharge)
		var sm: ShaderMaterial = _sheath_mats[i]
		if sm != null:
			sm.set_shader_parameter("throttle", _cur_throttle)
			sm.set_shader_parameter("boost_amt", _cur_boost)
			sm.set_shader_parameter("drift_flare", _cur_drift)
			sm.set_shader_parameter("ion_stun", _cur_ion)
			sm.set_shader_parameter("overcharge", _cur_overcharge)
		var tm: ShaderMaterial = _throat_mats[i]
		if tm != null:
			tm.set_shader_parameter("throttle", _cur_throttle)
			tm.set_shader_parameter("boost_amt", _cur_boost)
			tm.set_shader_parameter("drift_flare", _cur_drift)
			tm.set_shader_parameter("ion_stun", _cur_ion)
			tm.set_shader_parameter("overcharge", _cur_overcharge)
