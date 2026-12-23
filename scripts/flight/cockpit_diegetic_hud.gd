class_name CockpitDiegeticHUD
extends Node3D

# Diegetic In-Cockpit Instrumentation System (Star Wars: Squadrons style).
# Renders live ship vitals (Health/Shield), Speed/Throttle/Boost, Weapon Heat,
# heading-relative radar, target lock, fire-link, and 3 Ability Cooldowns directly
# inside each ship's unique 3D cockpit via a single throttled (~20 Hz) SubViewport.
#
# 7 Native Physical *-HUD UV-Atlas Modes (14 cockpit GLBs, ZERO floating panels):
#   - "awing_native": awing.glb, vwing.glb (A-wing_cockpit-HUD 10-screen atlas)
#   - "n1_native":    n1.glb (A-wing_cockpit-HUD material name, Naboo 8-screen atlas)
#   - "xwing_native": starfighter.glb, arc170.glb, ewing.glb, z95.glb (16-cluster atlas)
#   - "tie_native":   tie_interceptor.glb, tie_bomber.glb, tie_phantom.glb (7-8 cluster atlas)
#   - "ywing_native": ywing.glb, uwing.glb (11-cluster atlas)
#   - "bwing_native": firespray.glb (B-wing_cockpit-HUD 14-cluster atlas)
#   - "laat_native":  laat.glb (LAAT_cockpit-HUD 8-display Republic Gunship tandem atlas)
#
# 8 Bespoke Recessed Console Layouts ("cockpit_custom", 9 non-HUD cockpit GLBs):
#   - "falcon", "bwing", "lambda", "eta2" (frameless), "delta7", "snowspeeder",
#     "cloud_car" (single vertical amber panel), "v19" (single large tilted Republic MFD)
#
# Strictly 7-bit ASCII. Zero trick-name or combo overlays.

const REDRAW_INTERVAL: float = 0.05
const RADAR_RANGE: float = 1450.0
const MAX_RADAR_BLIPS: int = 24

var _mode: String = "cockpit_custom"
var _layout_id: String = "lambda"
var _active: bool = false
var _ship_id: String = "xwing"
var _ship_label: String = "X-WING"
var _silhouette_type: String = "xwing"
var _accent: Color = Color(0.32, 0.88, 1.0)

var _vp: SubViewport = null
var _canvas: _DiegeticCanvas = null
var _redraw_accum: float = 0.0
var _anim_time: float = 0.0
var _force_redraw: bool = true
var _was_visible: bool = false

# Live telemetry state rendered by _DiegeticCanvas
var _hull_f: float = 1.0
var _shield_f: float = 1.0
var _speed_f: float = 0.62
var _heat_f: float = 0.0
var _boost_f: float = 1.0
var _overheated: bool = false
var _boosting: bool = false
var _cds: Array[float] = [0.0, 0.0, 0.0]
var _ability_specs: Array = [
	{"label": "REPAIR", "max_cd": 14.0, "active": false, "accent": Color(0.28, 0.94, 0.56)},
	{"label": "BOOST", "max_cd": 7.5, "active": false, "accent": Color(0.36, 0.88, 1.0)},
	{"label": "TORPEDO", "max_cd": 8.5, "active": false, "accent": Color(1.0, 0.56, 0.34)},
]
var _fire_link: String = "DUAL"
var _lock_progress: float = 0.0
var _alt_text: String = ""
var _buzz_count: int = 0
var _enemy_count: int = 0
var _radar_blips: Array[Dictionary] = []


func get_mode() -> String:
	return _mode


func get_layout_id() -> String:
	return _layout_id


func is_active() -> bool:
	return _active


func is_native_mode() -> bool:
	return _mode.ends_with("_native")


func setup(p_ship_id: String, cockpit_root: Node3D, cockpit_spec: Dictionary) -> void:
	_ship_id = p_ship_id
	_accent = cockpit_spec.get("accent", Color(0.32, 0.88, 1.0))
	var ship_info: Dictionary = ShipCatalog.get_ship(p_ship_id)
	_ship_label = str(ship_info.get("name", p_ship_id)).to_upper()
	_silhouette_type = _classify_silhouette(p_ship_id)

	var glb_path: String = str(cockpit_spec.get("glb", ""))
	var native_targets: Array[Dictionary] = []
	if cockpit_root != null:
		native_targets = _find_native_hud_surfaces(cockpit_root)

	if not native_targets.is_empty():
		_mode = _detect_native_mode(glb_path, native_targets)
		_layout_id = _mode
	else:
		_mode = "cockpit_custom"
		_layout_id = _resolve_custom_layout_id(glb_path)

	_create_viewport()

	if is_native_mode():
		_bind_native_hud(native_targets)
	else:
		_build_custom_console(_layout_id)

	_active = true
	_force_redraw = false
	_was_visible = is_visible_in_tree()
	_trigger_viewport_redraw()


func _detect_native_mode(glb_path: String, targets: Array[Dictionary]) -> String:
	var glb_low: String = glb_path.to_lower()
	# Check n1.glb BEFORE awing because n1.glb reuses material name A-wing_cockpit-HUD
	# with a completely different 8-cluster Art-Nouveau UV atlas.
	if "cockpits/n1.glb" in glb_low:
		return "n1_native"
	if ("cockpits/awing.glb" in glb_low) or ("cockpits/vwing.glb" in glb_low):
		return "awing_native"
	if ("cockpits/starfighter.glb" in glb_low) or ("cockpits/arc170.glb" in glb_low) or ("cockpits/ewing.glb" in glb_low) or ("cockpits/z95.glb" in glb_low):
		return "xwing_native"
	if ("cockpits/tie_interceptor.glb" in glb_low) or ("cockpits/tie_bomber.glb" in glb_low) or ("cockpits/tie_phantom.glb" in glb_low):
		return "tie_native"
	if ("cockpits/ywing.glb" in glb_low) or ("cockpits/uwing.glb" in glb_low):
		return "ywing_native"
	if "cockpits/firespray.glb" in glb_low:
		return "bwing_native"
	if "cockpits/laat.glb" in glb_low:
		return "laat_native"
	# Fallback by matched material name if another GLB carries a *-HUD surface
	for t in targets:
		var sm: StandardMaterial3D = t["mat"] as StandardMaterial3D
		if sm == null:
			continue
		var mlow: String = sm.resource_name.to_lower()
		if "laat" in mlow:
			return "laat_native"
		if "x-wing" in mlow:
			return "xwing_native"
		if "tie" in mlow:
			return "tie_native"
		if "y-wing" in mlow:
			return "ywing_native"
		if "b-wing" in mlow:
			return "bwing_native"
		if ("a-wing" in mlow) or ("awing" in mlow):
			return "awing_native"
	return "awing_native"


func _resolve_custom_layout_id(glb_path: String) -> String:
	var glb_low: String = glb_path.to_lower()
	if "cockpits/falcon.glb" in glb_low:
		return "falcon"
	if "cockpits/bwing.glb" in glb_low:
		return "bwing"
	if "cockpits/lambda.glb" in glb_low:
		return "lambda"
	if ("cockpits/eta2_anakin.glb" in glb_low) or ("cockpits/eta2_obiwan.glb" in glb_low):
		return "eta2"
	if "cockpits/delta7.glb" in glb_low:
		return "delta7"
	if "cockpits/snowspeeder.glb" in glb_low:
		return "snowspeeder"
	if "cockpits/cloud_car.glb" in glb_low:
		return "cloud_car"
	if "cockpits/v19.glb" in glb_low:
		return "v19"
	return "lambda"


func _create_viewport() -> void:
	if _vp != null and is_instance_valid(_vp):
		_vp.queue_free()
	_vp = SubViewport.new()
	_vp.name = "DiegeticHUDViewport"
	_vp.disable_3d = true
	_vp.handle_input_locally = false
	_vp.gui_disable_input = true
	_vp.msaa_2d = Viewport.MSAA_DISABLED
	_vp.render_target_clear_mode = SubViewport.CLEAR_MODE_ALWAYS
	if is_native_mode():
		_vp.size = Vector2i(512, 512)
		_vp.transparent_bg = false
	elif _layout_id == "cloud_car":
		_vp.size = Vector2i(320, 448)
		_vp.transparent_bg = true
	elif _layout_id == "v19":
		_vp.size = Vector2i(512, 352)
		_vp.transparent_bg = true
	else:
		_vp.size = Vector2i(768, 256)
		_vp.transparent_bg = true
	_vp.render_target_update_mode = SubViewport.UPDATE_ONCE

	_canvas = _DiegeticCanvas.new()
	_canvas.name = "DiegeticHUDCanvas"
	_canvas.owner_hud = self
	_canvas.position = Vector2.ZERO
	_canvas.size = Vector2(_vp.size)
	_canvas.custom_minimum_size = Vector2(_vp.size)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_vp.add_child(_canvas)
	add_child(_vp)


func _find_native_hud_surfaces(cockpit_root: Node3D) -> Array[Dictionary]:
	var found: Array[Dictionary] = []
	var stack: Array[Node] = [cockpit_root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n == self:
			continue
		if n is MeshInstance3D:
			var mi := n as MeshInstance3D
			var nlow: String = mi.name.to_lower()
			if ("canopy" in nlow) or ("glass" in nlow) or ("window" in nlow):
				pass
			elif mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := mat as StandardMaterial3D
						var mlow: String = sm.resource_name.to_lower()
						if ("glass" in mlow) or ("canopy" in mlow) or ("window" in mlow):
							continue
						# Do NOT reject TRANSPARENCY_ALPHA here; _bind_native_hud forces opaque.
						if ("hud" in mlow) or ("hud" in nlow):
							found.append({"mesh_inst": mi, "surface": s, "mat": sm})
		for ch in n.get_children():
			stack.append(ch)
	return found


func _bind_native_hud(targets: Array[Dictionary]) -> void:
	if _vp == null:
		return
	var vp_tex: ViewportTexture = _vp.get_texture()
	for t in targets:
		var mi: MeshInstance3D = t["mesh_inst"] as MeshInstance3D
		var surf_idx: int = int(t["surface"])
		var src_mat: StandardMaterial3D = t["mat"] as StandardMaterial3D
		if mi == null or not is_instance_valid(mi) or src_mat == null:
			continue
		var dup := src_mat.duplicate() as StandardMaterial3D
		dup.resource_name = src_mat.resource_name
		# Strictly opaque MFD glass (satisfies Selftest #27 & #34 across all 13 native GLBs)
		dup.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
		dup.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY
		dup.cull_mode = BaseMaterial3D.CULL_DISABLED
		dup.albedo_texture = vp_tex
		dup.albedo_color = Color(0.94, 0.98, 1.0, 1.0)
		dup.emission_enabled = true
		dup.emission_texture = vp_tex
		dup.emission = Color.WHITE
		dup.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
		dup.emission_energy_multiplier = 1.18
		dup.roughness = 0.36
		dup.metallic = 0.08
		dup.clearcoat_enabled = true
		dup.clearcoat = 0.26
		dup.clearcoat_roughness = 0.24
		dup.normal_enabled = false
		dup.detail_enabled = false
		dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
		mi.set_surface_override_material(surf_idx, dup)


func _get_custom_panel_defs(layout_id: String) -> Dictionary:
	# All panel coordinates are directly in cockpit_root local space (after rot_y=180),
	# calibrated from Blender surface probes of each non-HUD cockpit GLB.
	match layout_id:
		"falcon":
			# Left = Health/Shield (Zone 0), Center = Speed/Boost/Heat above throttles (Zone 2),
			# Right = Abilities + Radar (Zone 1).
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.160, -0.074, -0.52), "rot": Vector3(-22.0, 14.0, 0.0), "size": Vector2(0.142, 0.102), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.066, -0.51), "rot": Vector3(-18.0, 0.0, 0.0), "size": Vector2(0.152, 0.088), "u0": 2.0 / 3.0, "u1": 1.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.162, -0.074, -0.52), "rot": Vector3(-22.0, -14.0, 0.0), "size": Vector2(0.148, 0.102), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
				],
			}
		"bwing":
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.148, -0.140, -0.43), "rot": Vector3(-22.0, 22.0, 0.0), "size": Vector2(0.122, 0.086), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.122, -0.415), "rot": Vector3(-18.0, 0.0, 0.0), "size": Vector2(0.142, 0.086), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.148, -0.140, -0.43), "rot": Vector3(-22.0, -22.0, 0.0), "size": Vector2(0.122, 0.086), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"eta2":
			# ROTS Jedi Interceptor: frameless translucent holo-projection tucked low below canopy spokes
			return {
				"frameless": true,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.130, -0.172, -0.47), "rot": Vector3(-12.0, 18.0, 0.0), "size": Vector2(0.114, 0.082), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.184, -0.45), "rot": Vector3(-16.0, 0.0, 0.0), "size": Vector2(0.136, 0.080), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.130, -0.172, -0.47), "rot": Vector3(-12.0, -18.0, 0.0), "size": Vector2(0.114, 0.082), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"delta7":
			# Compact center cowling trio keeping left R4 astromech 100% unobstructed
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.128, -0.136, -0.42), "rot": Vector3(-18.0, 22.0, 0.0), "size": Vector2(0.108, 0.078), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.128, -0.405), "rot": Vector3(-20.0, 0.0, 0.0), "size": Vector2(0.128, 0.076), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.128, -0.136, -0.42), "rot": Vector3(-18.0, -22.0, 0.0), "size": Vector2(0.108, 0.078), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"snowspeeder":
			# Mounted flush against the deep flat T-47 forward bulkhead at Z=-1.25
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.270, -0.220, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.245, 0.165), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.215, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.270, 0.165), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.270, -0.220, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.245, 0.165), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"cloud_car":
			# Single tall vertical Bespin amber stack fitted onto the narrow curved center console
			return {
				"frameless": false,
				"opaque": true,
				"panels": [
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.295, -0.525), "rot": Vector3(-24.5, 0.0, 0.0), "size": Vector2(0.162, 0.224), "u0": 0.0, "u1": 1.0},
				],
			}
		"v19":
			# Single large tilted Republic CRT glass MFD replacing static baked console graphic
			return {
				"frameless": false,
				"opaque": true,
				"panels": [
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.194, -0.520), "rot": Vector3(-44.0, 0.0, 0.0), "size": Vector2(0.340, 0.228), "u0": 0.0, "u1": 1.0},
				],
			}
		_:
			# "lambda" (and default): wide flat Imperial glareshield strip
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.205, -0.220, -0.52), "rot": Vector3(-24.0, 10.0, 0.0), "size": Vector2(0.165, 0.105), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.228, -0.50), "rot": Vector3(-24.0, 0.0, 0.0), "size": Vector2(0.195, 0.105), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.205, -0.220, -0.52), "rot": Vector3(-24.0, -10.0, 0.0), "size": Vector2(0.165, 0.105), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}


func _build_custom_console(layout_id: String) -> void:
	if _vp == null:
		return
	var cfg: Dictionary = _get_custom_panel_defs(layout_id)
	var frameless: bool = bool(cfg.get("frameless", false))
	var is_opaque: bool = bool(cfg.get("opaque", false))
	var defs: Array = cfg.get("panels", [])

	var vp_tex: ViewportTexture = _vp.get_texture()
	var panel_mat := StandardMaterial3D.new()
	panel_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if is_opaque:
		panel_mat.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
		panel_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY
		panel_mat.albedo_color = Color(1.0, 1.0, 1.0, 1.0)
	else:
		panel_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		panel_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		panel_mat.albedo_color = Color(1.0, 1.0, 1.0, 0.96 if not frameless else 0.90)
	panel_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	panel_mat.albedo_texture = vp_tex
	panel_mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
	panel_mat.render_priority = 3

	var bezel_mat: StandardMaterial3D = null
	if not frameless:
		bezel_mat = StandardMaterial3D.new()
		bezel_mat.albedo_color = Color(0.055, 0.068, 0.088, 1.0)
		bezel_mat.metallic = 0.72
		bezel_mat.roughness = 0.36
		bezel_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		bezel_mat.emission_enabled = true
		bezel_mat.emission = _accent * 0.16
		bezel_mat.emission_energy_multiplier = 0.55

	for d in defs:
		var sz: Vector2 = d["size"] as Vector2
		var panel := MeshInstance3D.new()
		panel.name = str(d["name"])
		panel.mesh = _build_chamfered_quad_mesh(sz.x, sz.y, float(d["u0"]), float(d["u1"]))
		panel.material_override = panel_mat
		panel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		panel.position = d["pos"] as Vector3
		panel.rotation_degrees = d["rot"] as Vector3
		add_child(panel)

		if not frameless and bezel_mat != null:
			var bezel := MeshInstance3D.new()
			bezel.name = str(d["bezel"])
			bezel.mesh = _build_beveled_bezel_mesh(sz.x, sz.y)
			bezel.material_override = bezel_mat
			bezel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			panel.add_child(bezel)


func _chamfer_ring_points(w: float, h: float, ch: float) -> Array[Vector2]:
	var hw: float = w * 0.5
	var hh: float = h * 0.5
	return [
		Vector2(-hw + ch, hh),
		Vector2(hw - ch, hh),
		Vector2(hw, hh - ch),
		Vector2(hw, -hh + ch),
		Vector2(hw - ch, -hh),
		Vector2(-hw + ch, -hh),
		Vector2(-hw, -hh + ch),
		Vector2(-hw, hh - ch),
	]


func _build_chamfered_quad_mesh(w: float, h: float, u0: float, u1: float) -> ArrayMesh:
	var ch: float = minf(w, h) * 0.068
	var ring: Array[Vector2] = _chamfer_ring_points(w, h, ch)
	var hw: float = w * 0.5
	var hh: float = h * 0.5

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var uvs := PackedVector2Array()

	var center_v := Vector3(0.0, 0.0, 0.0)
	var center_uv := Vector2((u0 + u1) * 0.5, 0.5)
	var fwd_n := Vector3(0.0, 0.0, 1.0)

	for i in range(ring.size()):
		var p0: Vector2 = ring[i]
		var p1: Vector2 = ring[(i + 1) % ring.size()]
		var uv0 := Vector2(lerpf(u0, u1, (p0.x + hw) / w), (hh - p0.y) / h)
		var uv1 := Vector2(lerpf(u0, u1, (p1.x + hw) / w), (hh - p1.y) / h)
		verts.append(center_v)
		verts.append(Vector3(p0.x, p0.y, 0.0))
		verts.append(Vector3(p1.x, p1.y, 0.0))
		norms.append(fwd_n)
		norms.append(fwd_n)
		norms.append(fwd_n)
		uvs.append(center_uv)
		uvs.append(uv0)
		uvs.append(uv1)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


func _build_beveled_bezel_mesh(w: float, h: float) -> ArrayMesh:
	var ch: float = minf(w, h) * 0.068
	var rim_front: float = 0.0040
	var rim_outer: float = 0.0072
	var inner_r: Array[Vector2] = _chamfer_ring_points(w - 0.001, h - 0.001, ch)
	var mid_r: Array[Vector2] = _chamfer_ring_points(w + rim_front * 2.0, h + rim_front * 2.0, ch + rim_front * 0.72)
	var outer_r: Array[Vector2] = _chamfer_ring_points(w + rim_outer * 2.0, h + rim_outer * 2.0, ch + rim_outer * 0.72)

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()

	var z_inner: float = -0.0024
	var z_front: float = 0.0014
	var z_outer: float = -0.0032

	var count: int = inner_r.size()
	for i in range(count):
		var j: int = (i + 1) % count
		var in0 := Vector3(inner_r[i].x, inner_r[i].y, z_inner)
		var in1 := Vector3(inner_r[j].x, inner_r[j].y, z_inner)
		var md0 := Vector3(mid_r[i].x, mid_r[i].y, z_front)
		var md1 := Vector3(mid_r[j].x, mid_r[j].y, z_front)
		var ou0 := Vector3(outer_r[i].x, outer_r[i].y, z_outer)
		var ou1 := Vector3(outer_r[j].x, outer_r[j].y, z_outer)
		var quads: Array = [[in0, md0, md1, in1], [md0, ou0, ou1, md1]]
		for q in quads:
			var a: Vector3 = q[0] as Vector3
			var b: Vector3 = q[1] as Vector3
			var c: Vector3 = q[2] as Vector3
			var d: Vector3 = q[3] as Vector3
			var n: Vector3 = (c - a).cross(b - a).normalized()
			if n.length_squared() < 0.001:
				n = Vector3(0.0, 0.0, 1.0)
			verts.append(a)
			verts.append(b)
			verts.append(c)
			norms.append(n)
			norms.append(n)
			norms.append(n)
			verts.append(a)
			verts.append(c)
			verts.append(d)
			norms.append(n)
			norms.append(n)
			norms.append(n)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


func _classify_silhouette(p_ship_id: String) -> String:
	var sid: String = p_ship_id.to_lower()
	if sid in ["awing", "aurek"]:
		return "awing"
	if sid.begins_with("tie_") or sid.begins_with("fo_tie") or sid in ["clawcraft", "sith_fighter", "sith_interceptor", "sith_bomber"]:
		return "tie"
	if sid in ["xwing", "xwing_t70", "xwing_t70_blue", "xwing_t70_orange", "xj_wing", "z95", "arc170", "ewing"]:
		return "xwing"
	if sid.begins_with("eta2_") or sid in ["delta7", "delta7b", "vwing", "n1", "naboo_cruiser", "v19"]:
		return "delta"
	if sid in ["falcon", "ghost", "ebon_hawk", "yt2400", "moldycrow", "ravenclaw", "punishing_one"]:
		return "freighter"
	if sid == "laat":
		return "laat"
	if sid in ["lambda", "sentinel_shuttle", "nu_shuttle", "t6_shuttle", "cis_shuttle", "uwing", "gauntlet", "mist_hunter", "assault_gunboat", "missile_boat"]:
		return "shuttle"
	if sid in ["ywing", "btlb_ywing", "bwing", "snowspeeder", "cloud_car"]:
		return "ywing"
	if sid in ["vulture", "vulture_tpm", "tridroid", "hyena", "nantex", "belbullab22", "umbaran_fighter"]:
		return "droid"
	return "default"


func update_telemetry(
	player: Node3D,
	contacts: Array,
	hull_f: float,
	shield_f: float,
	speed_f: float,
	heat_f: float,
	overheated: bool,
	boosting: bool,
	cds: Array,
	ability_specs: Array,
	fire_link: String,
	lock_progress: float,
	alt_text: String,
	buzz_count: int
) -> void:
	if not _active:
		return
	_hull_f = clampf(hull_f, 0.0, 1.0)
	_shield_f = clampf(shield_f, 0.0, 1.0)
	_speed_f = clampf(speed_f, 0.0, 1.0)
	_heat_f = clampf(heat_f, 0.0, 1.0)
	_overheated = overheated
	_boosting = boosting
	_fire_link = fire_link.to_upper() if not fire_link.is_empty() else "DUAL"
	_lock_progress = clampf(lock_progress, 0.0, 1.0)
	_alt_text = alt_text
	_buzz_count = maxi(0, buzz_count)

	if cds.size() >= 3:
		_cds[0] = maxf(0.0, float(cds[0]))
		_cds[1] = maxf(0.0, float(cds[1]))
		_cds[2] = maxf(0.0, float(cds[2]))
	if ability_specs.size() == 3:
		_ability_specs = ability_specs

	_boost_f = 1.0
	if not _boosting:
		for si in range(3):
			var sp_d: Dictionary = _ability_specs[si] as Dictionary
			if str(sp_d.get("label", "")).to_upper() == "BOOST":
				var mcd: float = maxf(0.1, float(sp_d.get("max_cd", 7.5)))
				_boost_f = clampf(1.0 - _cds[si] / mcd, 0.0, 1.0)
				break

	_radar_blips.clear()
	_enemy_count = 0
	if player != null and is_instance_valid(player):
		var ppos: Vector3 = player.global_position
		var pfwd: Vector3 = -player.global_transform.basis.z
		var pright: Vector3 = player.global_transform.basis.x
		var lock_tgt: Variant = player.get("locked_target")
		for c in contacts:
			if not (c is Dictionary):
				continue
			var n: Node3D = c.get("node", null) as Node3D
			if n == null or not is_instance_valid(n):
				continue
			if n.get("alive") != null and not bool(n.get("alive")):
				continue
			var team: String = str(c.get("team", "enemy"))
			if team == "enemy":
				_enemy_count += 1
			if _radar_blips.size() >= MAX_RADAR_BLIPS:
				continue
			var rel: Vector3 = n.global_position - ppos
			var rx: float = rel.dot(pright) / RADAR_RANGE
			var ry: float = -rel.dot(pfwd) / RADAR_RANGE
			var mag: float = sqrt(rx * rx + ry * ry)
			if mag > 0.88:
				rx = rx / mag * 0.88
				ry = ry / mag * 0.88
			var is_lck: bool = (lock_tgt != null and n == lock_tgt)
			_radar_blips.append({"x": rx, "y": ry, "team": team, "locked": is_lck})


func _trigger_viewport_redraw() -> void:
	if _vp == null or _canvas == null or not is_instance_valid(_vp) or not is_instance_valid(_canvas):
		return
	_canvas.queue_redraw()
	_vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_vp.render_target_update_mode = SubViewport.UPDATE_ONCE


func _process(delta: float) -> void:
	if not _active or _vp == null or _canvas == null:
		return
	if not is_visible_in_tree():
		_was_visible = false
		return
	if not _was_visible:
		_was_visible = true
		_force_redraw = true
	_anim_time += delta
	_redraw_accum += delta
	if _force_redraw or _redraw_accum >= REDRAW_INTERVAL:
		_redraw_accum = 0.0
		_force_redraw = false
		_trigger_viewport_redraw()


static func _short_ability_code(lbl: String) -> String:
	var u: String = lbl.to_upper().strip_edges()
	if u == "REPAIR":
		return "REP"
	if u == "BOOST":
		return "BST"
	if u == "TORPEDO":
		return "TRP"
	if u == "RAPID" or u == "RAPID_FIRE":
		return "RPD"
	if u == "SEISMIC":
		return "SEI"
	if u == "BEAM":
		return "BEM"
	if u.length() >= 3:
		return u.left(3)
	return u if not u.is_empty() else "SYS"


class _DiegeticCanvas extends Control:
	var owner_hud: Node3D = null

	const BG_DARK := Color(0.014, 0.030, 0.048, 1.0)
	const BG_SCAN := Color(0.008, 0.018, 0.032, 1.0)
	const GRID_COL := Color(0.05, 0.22, 0.30, 0.58)
	const FRAME_DIM := Color(0.10, 0.44, 0.58, 0.92)
	const CYAN_HI := Color(0.28, 0.96, 1.0, 1.0)
	const CYAN_MID := Color(0.14, 0.68, 0.84, 1.0)
	const GREEN_HI := Color(0.26, 0.98, 0.56, 1.0)
	const AMBER_HI := Color(1.0, 0.72, 0.20, 1.0)
	const GOLD_HI := Color(0.98, 0.82, 0.34, 1.0)
	const RED_HI := Color(1.0, 0.24, 0.18, 1.0)
	const WHITE_HI := Color(0.94, 0.98, 1.0, 1.0)

	func _draw() -> void:
		if owner_hud == null:
			return
		var font: Font = ThemeDB.fallback_font
		match owner_hud._mode:
			"awing_native":
				_draw_awing_native(font)
			"n1_native":
				_draw_n1_native(font)
			"xwing_native":
				_draw_xwing_native(font)
			"tie_native":
				_draw_tie_native(font)
			"ywing_native":
				_draw_ywing_native(font)
			"bwing_native":
				_draw_bwing_native(font)
			"laat_native":
				_draw_laat_native(font)
			_:
				if owner_hud._layout_id == "cloud_car":
					_draw_cloud_car_vertical(font)
				elif owner_hud._layout_id == "v19":
					_draw_v19_console(font)
				else:
					_draw_custom_3panel(font)

	func _hull_color(hf: float) -> Color:
		if hf > 0.5:
			return GREEN_HI
		if hf > 0.25:
			return AMBER_HI
		return RED_HI

	func _heat_color(heat_f: float, ovht: bool, t: float) -> Color:
		if ovht:
			var p: float = 0.55 + 0.45 * sin(t * 18.0)
			return Color(1.0, 0.18 * p, 0.14 * p, 1.0)
		if heat_f > 0.65:
			return AMBER_HI
		return CYAN_HI

	func _shield_color(sf: float, t: float) -> Color:
		if sf < 0.20:
			var p: float = 0.55 + 0.45 * sin(t * 10.0)
			return Color(0.28 + 0.52 * p, 0.58, 0.78 - 0.32 * p, 1.0)
		return CYAN_HI

	func _active_alert(t: float) -> Dictionary:
		if owner_hud._buzz_count > 0:
			return {"msg": "BUZZ (%d)" % owner_hud._buzz_count, "col": RED_HI, "flash": sin(t * 14.0) > -0.25}
		if owner_hud._overheated:
			return {"msg": "OVHT!", "col": RED_HI, "flash": sin(t * 16.0) > -0.25}
		if owner_hud._hull_f < 0.25:
			return {"msg": "HULL CRIT", "col": RED_HI, "flash": sin(t * 14.0) > -0.25}
		if owner_hud._shield_f < 0.18:
			return {"msg": "SHD LOW", "col": AMBER_HI, "flash": sin(t * 12.0) > -0.20}
		if owner_hud._boosting:
			return {"msg": "BOOST", "col": CYAN_HI, "flash": true}
		return {"msg": "", "col": GREEN_HI, "flash": false}

	func _draw_bg_grid(w: float, h: float, bg: Color, scan: Color) -> void:
		draw_rect(Rect2(0.0, 0.0, w, h), bg, true)
		var sy: float = 0.0
		while sy < h:
			draw_rect(Rect2(0.0, sy, w, 1.0), scan, true)
			sy += 3.0

	func _draw_frame(x0: float, y0: float, x1: float, y1: float, border: Color, corner: Color, tick: float) -> void:
		var w: float = x1 - x0
		var h: float = y1 - y0
		draw_rect(Rect2(x0, y0, w, 1.8), border, true)
		draw_rect(Rect2(x0, y1 - 1.8, w, 1.8), border, true)
		draw_rect(Rect2(x0, y0, 1.8, h), border, true)
		draw_rect(Rect2(x1 - 1.8, y0, 1.8, h), border, true)
		draw_rect(Rect2(x0, y0, tick, 2.8), corner, true)
		draw_rect(Rect2(x0, y0, 2.8, tick), corner, true)
		draw_rect(Rect2(x1 - tick, y0, tick, 2.8), corner, true)
		draw_rect(Rect2(x1 - 2.8, y0, 2.8, tick), corner, true)
		draw_rect(Rect2(x0, y1 - 2.8, tick, 2.8), corner, true)
		draw_rect(Rect2(x0, y1 - tick, 2.8, tick), corner, true)
		draw_rect(Rect2(x1 - tick, y1 - 2.8, tick, 2.8), corner, true)
		draw_rect(Rect2(x1 - 2.8, y1 - tick, 2.8, tick), corner, true)

	func _draw_screen_box(x0: float, y0: float, x1: float, y1: float, bg: Color, border: Color, corner: Color, tick: float, grid_step: float = 0.0) -> void:
		draw_rect(Rect2(x0, y0, x1 - x0, y1 - y0), bg, true)
		if grid_step > 4.0:
			var gcol := Color(border.r, border.g, border.b, 0.22)
			var gx: float = x0 + grid_step
			while gx < x1 - 4.0:
				draw_line(Vector2(gx, y0 + 4.0), Vector2(gx, y1 - 4.0), gcol, 1.0)
				gx += grid_step
			var gy: float = y0 + grid_step
			while gy < y1 - 4.0:
				draw_line(Vector2(x0 + 4.0, gy), Vector2(x1 - 4.0, gy), gcol, 1.0)
				gy += grid_step
		_draw_frame(x0, y0, x1, y1, border, corner, tick)

	func _draw_chamfer_panel(x0: float, y0: float, w: float, h: float, ch: float, bg: Color, border: Color, corner: Color) -> void:
		var pts := PackedVector2Array([
			Vector2(x0 + ch, y0),
			Vector2(x0 + w - ch, y0),
			Vector2(x0 + w, y0 + ch),
			Vector2(x0 + w, y0 + h - ch),
			Vector2(x0 + w - ch, y0 + h),
			Vector2(x0 + ch, y0 + h),
			Vector2(x0, y0 + h - ch),
			Vector2(x0, y0 + ch),
		])
		draw_colored_polygon(pts, bg)
		var scan_c := Color(corner.r, corner.g, corner.b, 0.045)
		var sy: float = y0 + 5.0
		while sy < y0 + h - 4.0:
			draw_line(Vector2(x0 + ch * 0.5, sy), Vector2(x0 + w - ch * 0.5, sy), scan_c, 1.0)
			sy += 5.0
		var outline := PackedVector2Array(pts)
		outline.append(pts[0])
		draw_polyline(outline, border, 1.6, true)
		draw_polyline(PackedVector2Array([Vector2(x0, y0 + ch + 12.0), Vector2(x0, y0 + ch), Vector2(x0 + ch, y0), Vector2(x0 + ch + 14.0, y0)]), corner, 2.4, true)
		draw_polyline(PackedVector2Array([Vector2(x0 + w - ch - 14.0, y0), Vector2(x0 + w - ch, y0), Vector2(x0 + w, y0 + ch), Vector2(x0 + w, y0 + ch + 12.0)]), corner, 2.4, true)
		draw_polyline(PackedVector2Array([Vector2(x0, y0 + h - ch - 12.0), Vector2(x0, y0 + h - ch), Vector2(x0 + ch, y0 + h), Vector2(x0 + ch + 14.0, y0 + h)]), corner, 2.4, true)
		draw_polyline(PackedVector2Array([Vector2(x0 + w - ch - 14.0, y0 + h), Vector2(x0 + w - ch, y0 + h), Vector2(x0 + w, y0 + h - ch), Vector2(x0 + w, y0 + h - ch - 12.0)]), corner, 2.4, true)

	func _draw_ellipse_arc(center: Vector2, rx: float, ry: float, a0: float, a1: float, segs: int, col: Color, width: float) -> void:
		var pts := PackedVector2Array()
		var n: int = maxi(4, segs)
		for i in range(n + 1):
			var a: float = lerpf(a0, a1, float(i) / float(n))
			pts.append(Vector2(center.x + cos(a) * rx, center.y + sin(a) * ry))
		draw_polyline(pts, col, width, true)

	func _draw_ellipse_fill(center: Vector2, rx: float, ry: float, segs: int, col: Color) -> void:
		var pts := PackedVector2Array()
		var n: int = maxi(12, segs)
		for i in range(n):
			var a: float = TAU * float(i) / float(n)
			pts.append(Vector2(center.x + cos(a) * rx, center.y + sin(a) * ry))
		draw_colored_polygon(pts, col)

	func _draw_seg_shield_ring(center: Vector2, rx: float, ry: float, frac: float, lit_col: Color, dim_col: Color, width: float) -> void:
		var segs: int = 16
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var step: float = TAU / float(segs)
		var gap: float = step * 0.18
		for i in range(segs):
			var a0: float = -PI * 0.5 + float(i) * step + gap * 0.5
			var a1: float = -PI * 0.5 + float(i + 1) * step - gap * 0.5
			var col: Color = lit_col if i < lit_n else dim_col
			_draw_ellipse_arc(center, rx, ry, a0, a1, 4, col, width)

	func _draw_seg_hbar(x0: float, y0: float, w: float, h: float, segs: int, frac: float, lit_col: Color, dim_col: Color) -> void:
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var gap: float = maxf(2.0, w * 0.025)
		var sw: float = (w - gap * float(segs - 1)) / float(segs)
		for i in range(segs):
			draw_rect(Rect2(x0 + float(i) * (sw + gap), y0, sw, h), lit_col if i < lit_n else dim_col, true)

	func _draw_seg_vbar(x0: float, y0: float, w: float, h: float, segs: int, frac: float, lit_col: Color, dim_col: Color, hi_col: Color = Color(0, 0, 0, 0)) -> void:
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var gap: float = maxf(2.0, h * 0.03)
		var sh: float = (h - gap * float(segs - 1)) / float(segs)
		for i in range(segs):
			var sy: float = y0 + h - sh - float(i) * (sh + gap)
			var col: Color = dim_col
			if i < lit_n:
				col = hi_col if (hi_col.a > 0.1 and i >= segs - 2) else lit_col
			draw_rect(Rect2(x0, sy, w, sh), col, true)

	func _draw_wireframe_silhouette(c: Vector2, sx: float, sy: float, hull_col: Color, accent: Color, sil_type: String) -> void:
		var fill_col := Color(hull_col.r, hull_col.g, hull_col.b, 0.18)
		if sil_type == "awing":
			var body := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(18.0 * sx, -10.0 * sy),
				c + Vector2(36.0 * sx, 26.0 * sy),
				c + Vector2(22.0 * sx, 38.0 * sy),
				c + Vector2(0.0, 26.0 * sy),
				c + Vector2(-22.0 * sx, 38.0 * sy),
				c + Vector2(-36.0 * sx, 26.0 * sy),
				c + Vector2(-18.0 * sx, -10.0 * sy),
			])
			draw_colored_polygon(body, fill_col)
			var out := PackedVector2Array(body)
			out.append(body[0])
			draw_polyline(out, hull_col, 2.0, true)
			draw_line(c + Vector2(-40.0 * sx, 2.0 * sy), c + Vector2(-40.0 * sx, 30.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(40.0 * sx, 2.0 * sy), c + Vector2(40.0 * sx, 30.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(0.0, -42.0 * sy), c + Vector2(0.0, 24.0 * sy), Color(accent.r, accent.g, accent.b, 0.55), 1.1, true)
			_draw_ellipse_arc(c + Vector2(0.0, 2.0 * sy), 10.0 * sx, 13.0 * sy, 0.0, TAU, 16, accent, 1.4)
		elif sil_type == "tie":
			_draw_ellipse_fill(c, 14.0 * sx, 14.0 * sy, 18, fill_col)
			_draw_ellipse_arc(c, 14.0 * sx, 14.0 * sy, 0.0, TAU, 20, hull_col, 2.0)
			_draw_ellipse_arc(c, 6.5 * sx, 6.5 * sy, 0.0, TAU, 14, accent, 1.3)
			draw_line(c + Vector2(-34.0 * sx, 0.0), c + Vector2(-14.0 * sx, 0.0), hull_col, 2.4, true)
			draw_line(c + Vector2(14.0 * sx, 0.0), c + Vector2(34.0 * sx, 0.0), hull_col, 2.4, true)
			var lw := PackedVector2Array([
				c + Vector2(-30.0 * sx, -36.0 * sy),
				c + Vector2(-38.0 * sx, -12.0 * sy),
				c + Vector2(-38.0 * sx, 12.0 * sy),
				c + Vector2(-30.0 * sx, 36.0 * sy),
			])
			var rw := PackedVector2Array([
				c + Vector2(30.0 * sx, -36.0 * sy),
				c + Vector2(38.0 * sx, -12.0 * sy),
				c + Vector2(38.0 * sx, 12.0 * sy),
				c + Vector2(30.0 * sx, 36.0 * sy),
			])
			draw_polyline(lw, hull_col, 2.6, true)
			draw_polyline(rw, hull_col, 2.6, true)
			draw_line(c + Vector2(-34.0 * sx, -28.0 * sy), c + Vector2(-34.0 * sx, 28.0 * sy), accent, 1.2, true)
			draw_line(c + Vector2(34.0 * sx, -28.0 * sy), c + Vector2(34.0 * sx, 28.0 * sy), accent, 1.2, true)
		elif sil_type == "droid":
			var core := PackedVector2Array([
				c + Vector2(0.0, -34.0 * sy),
				c + Vector2(11.0 * sx, -6.0 * sy),
				c + Vector2(8.0 * sx, 24.0 * sy),
				c + Vector2(-8.0 * sx, 24.0 * sy),
				c + Vector2(-11.0 * sx, -6.0 * sy),
			])
			draw_colored_polygon(core, fill_col)
			var co := PackedVector2Array(core)
			co.append(core[0])
			draw_polyline(co, hull_col, 2.0, true)
			draw_line(c + Vector2(-28.0 * sx, -38.0 * sy), c + Vector2(-34.0 * sx, 34.0 * sy), hull_col, 3.0, true)
			draw_line(c + Vector2(28.0 * sx, -38.0 * sy), c + Vector2(34.0 * sx, 34.0 * sy), hull_col, 3.0, true)
			draw_line(c + Vector2(-30.0 * sx, -4.0 * sy), c + Vector2(-10.0 * sx, -4.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(10.0 * sx, -4.0 * sy), c + Vector2(30.0 * sx, -4.0 * sy), accent, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, -14.0 * sy), 5.0 * sx, 5.0 * sy, 0.0, TAU, 12, RED_HI, 1.4)
		elif sil_type == "xwing":
			var fuse := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(6.5 * sx, -10.0 * sy),
				c + Vector2(9.0 * sx, 32.0 * sy),
				c + Vector2(-9.0 * sx, 32.0 * sy),
				c + Vector2(-6.5 * sx, -10.0 * sy),
			])
			draw_colored_polygon(fuse, fill_col)
			var fo := PackedVector2Array(fuse)
			fo.append(fuse[0])
			draw_polyline(fo, hull_col, 1.9, true)
			var wings := PackedVector2Array([
				c + Vector2(-9.0 * sx, 6.0 * sy),
				c + Vector2(-42.0 * sx, 20.0 * sy),
				c + Vector2(-42.0 * sx, 28.0 * sy),
				c + Vector2(-9.0 * sx, 24.0 * sy),
			])
			var wings_r := PackedVector2Array([
				c + Vector2(9.0 * sx, 6.0 * sy),
				c + Vector2(42.0 * sx, 20.0 * sy),
				c + Vector2(42.0 * sx, 28.0 * sy),
				c + Vector2(9.0 * sx, 24.0 * sy),
			])
			draw_colored_polygon(wings, fill_col)
			draw_colored_polygon(wings_r, fill_col)
			wings.append(wings[0])
			wings_r.append(wings_r[0])
			draw_polyline(wings, hull_col, 1.8, true)
			draw_polyline(wings_r, hull_col, 1.8, true)
			draw_line(c + Vector2(-42.0 * sx, -4.0 * sy), c + Vector2(-42.0 * sx, 28.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(42.0 * sx, -4.0 * sy), c + Vector2(42.0 * sx, 28.0 * sy), accent, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 2.0 * sy), 5.0 * sx, 10.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "ywing":
			var body_y := PackedVector2Array([
				c + Vector2(0.0, -40.0 * sy),
				c + Vector2(10.0 * sx, -18.0 * sy),
				c + Vector2(8.0 * sx, 8.0 * sy),
				c + Vector2(-8.0 * sx, 8.0 * sy),
				c + Vector2(-10.0 * sx, -18.0 * sy),
			])
			draw_colored_polygon(body_y, fill_col)
			var yo := PackedVector2Array(body_y)
			yo.append(body_y[0])
			draw_polyline(yo, hull_col, 2.0, true)
			draw_line(c + Vector2(-28.0 * sx, 6.0 * sy), c + Vector2(28.0 * sx, 6.0 * sy), hull_col, 2.4, true)
			draw_rect(Rect2(c.x - 32.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), fill_col, true)
			draw_rect(Rect2(c.x - 32.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), hull_col, false, 1.8)
			draw_rect(Rect2(c.x + 22.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), fill_col, true)
			draw_rect(Rect2(c.x + 22.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), hull_col, false, 1.8)
			_draw_ellipse_arc(c + Vector2(0.0, -16.0 * sy), 5.0 * sx, 9.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "freighter":
			_draw_ellipse_fill(c + Vector2(0.0, 6.0 * sy), 30.0 * sx, 30.0 * sy, 24, fill_col)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 30.0 * sx, 30.0 * sy, 0.0, TAU, 24, hull_col, 2.0)
			draw_line(c + Vector2(-14.0 * sx, -20.0 * sy), c + Vector2(-8.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(-4.0 * sx, -24.0 * sy), c + Vector2(-3.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(4.0 * sx, -24.0 * sy), c + Vector2(3.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(14.0 * sx, -20.0 * sy), c + Vector2(8.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(26.0 * sx, -2.0 * sy), c + Vector2(38.0 * sx, -14.0 * sy), accent, 2.2, true)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 9.0 * sx, 9.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "laat":
			# Top-down Republic LAAT/i Gunship wireframe: narrow stepped nose, twin chin guns, wide swept wings + wingtip ball turrets
			var hull_l := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(7.5 * sx, -24.0 * sy),
				c + Vector2(11.0 * sx, 8.0 * sy),
				c + Vector2(9.0 * sx, 34.0 * sy),
				c + Vector2(-9.0 * sx, 34.0 * sy),
				c + Vector2(-11.0 * sx, 8.0 * sy),
				c + Vector2(-7.5 * sx, -24.0 * sy),
			])
			draw_colored_polygon(hull_l, fill_col)
			var ho_l := PackedVector2Array(hull_l)
			ho_l.append(hull_l[0])
			draw_polyline(ho_l, hull_col, 2.0, true)
			var wl_l := PackedVector2Array([
				c + Vector2(-10.0 * sx, -6.0 * sy),
				c + Vector2(-42.0 * sx, 10.0 * sy),
				c + Vector2(-40.0 * sx, 22.0 * sy),
				c + Vector2(-10.5 * sx, 16.0 * sy),
			])
			var wr_l := PackedVector2Array([
				c + Vector2(10.0 * sx, -6.0 * sy),
				c + Vector2(42.0 * sx, 10.0 * sy),
				c + Vector2(40.0 * sx, 22.0 * sy),
				c + Vector2(10.5 * sx, 16.0 * sy),
			])
			draw_colored_polygon(wl_l, fill_col)
			draw_colored_polygon(wr_l, fill_col)
			wl_l.append(wl_l[0])
			wr_l.append(wr_l[0])
			draw_polyline(wl_l, hull_col, 1.8, true)
			draw_polyline(wr_l, hull_col, 1.8, true)
			_draw_ellipse_arc(c + Vector2(-42.0 * sx, 16.0 * sy), 4.2 * sx, 4.2 * sy, 0.0, TAU, 12, accent, 1.6)
			_draw_ellipse_arc(c + Vector2(42.0 * sx, 16.0 * sy), 4.2 * sx, 4.2 * sy, 0.0, TAU, 12, accent, 1.6)
			draw_line(c + Vector2(-4.5 * sx, -38.0 * sy), c + Vector2(-4.5 * sx, -47.0 * sy), accent, 1.6, true)
			draw_line(c + Vector2(4.5 * sx, -38.0 * sy), c + Vector2(4.5 * sx, -47.0 * sy), accent, 1.6, true)
			_draw_ellipse_arc(c + Vector2(0.0, -14.0 * sy), 5.0 * sx, 11.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "delta":
			var delta_p := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(36.0 * sx, 32.0 * sy),
				c + Vector2(12.0 * sx, 24.0 * sy),
				c + Vector2(0.0, 34.0 * sy),
				c + Vector2(-12.0 * sx, 24.0 * sy),
				c + Vector2(-36.0 * sx, 32.0 * sy),
			])
			draw_colored_polygon(delta_p, fill_col)
			var do := PackedVector2Array(delta_p)
			do.append(delta_p[0])
			draw_polyline(do, hull_col, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 7.5 * sx, 12.0 * sy, 0.0, TAU, 14, accent, 1.4)
		else:
			var body_d := PackedVector2Array([
				c + Vector2(0.0, -42.0 * sy),
				c + Vector2(10.0 * sx, -8.0 * sy),
				c + Vector2(38.0 * sx, 22.0 * sy),
				c + Vector2(32.0 * sx, 32.0 * sy),
				c + Vector2(10.0 * sx, 24.0 * sy),
				c + Vector2(0.0, 34.0 * sy),
				c + Vector2(-10.0 * sx, 24.0 * sy),
				c + Vector2(-32.0 * sx, 32.0 * sy),
				c + Vector2(-38.0 * sx, 22.0 * sy),
				c + Vector2(-10.0 * sx, -8.0 * sy),
			])
			draw_colored_polygon(body_d, fill_col)
			var bdo := PackedVector2Array(body_d)
			bdo.append(body_d[0])
			draw_polyline(bdo, hull_col, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 0.0), 7.0 * sx, 12.0 * sy, 0.0, TAU, 14, accent, 1.4)

	func _draw_radar_scope(center: Vector2, rx: float, ry: float, accent: Color, sweep_col: Color = GREEN_HI) -> void:
		var t: float = owner_hud._anim_time
		_draw_ellipse_fill(center, rx, ry, 32, Color(0.008, 0.022, 0.036, 0.90))
		_draw_ellipse_arc(center, rx, ry, 0.0, TAU, 36, accent, 2.0)
		_draw_ellipse_arc(center, rx * 0.72, ry * 0.72, 0.0, TAU, 28, FRAME_DIM, 1.0)
		_draw_ellipse_arc(center, rx * 0.44, ry * 0.44, 0.0, TAU, 24, Color(accent.r, accent.g, accent.b, 0.55), 1.0)
		_draw_ellipse_arc(center, rx * 0.20, ry * 0.20, 0.0, TAU, 16, Color(sweep_col.r, sweep_col.g, sweep_col.b, 0.55), 1.0)

		draw_line(Vector2(center.x - rx, center.y), Vector2(center.x + rx, center.y), FRAME_DIM, 1.0, true)
		draw_line(Vector2(center.x, center.y - ry), Vector2(center.x, center.y + ry), FRAME_DIM, 1.0, true)

		var sweep_a: float = fmod(t * 1.85, TAU) - PI * 0.5
		for tr in range(5):
			var ta: float = sweep_a - float(tr) * 0.11
			var alpha: float = (1.0 - float(tr) / 5.0) * 0.65
			var end_p := Vector2(center.x + cos(ta) * rx * 0.96, center.y + sin(ta) * ry * 0.96)
			draw_line(center, end_p, Color(sweep_col.r, sweep_col.g, sweep_col.b, alpha), 2.0 if tr == 0 else 1.2, true)

		var dot_scale_x: float = rx / maxf(1.0, ry)
		for b in owner_hud._radar_blips:
			var bx: float = center.x + float(b["x"]) * rx * 0.92
			var by: float = center.y + float(b["y"]) * ry * 0.92
			var bp := Vector2(bx, by)
			var team: String = str(b["team"])
			var is_lck: bool = bool(b.get("locked", false))
			if team == "capital":
				var drx: float = 4.6 * dot_scale_x
				var dry: float = 4.6
				var dm := PackedVector2Array([
					bp + Vector2(0.0, -dry),
					bp + Vector2(drx, 0.0),
					bp + Vector2(0.0, dry),
					bp + Vector2(-drx, 0.0),
				])
				draw_colored_polygon(dm, Color(AMBER_HI.r, AMBER_HI.g, AMBER_HI.b, 0.88))
				dm.append(dm[0])
				draw_polyline(dm, WHITE_HI, 1.0, true)
			elif team == "enemy":
				var erx: float = 3.8 * dot_scale_x
				var ery: float = 3.8
				_draw_ellipse_fill(bp, erx * 1.45, ery * 1.45, 10, Color(RED_HI.r, RED_HI.g, RED_HI.b, 0.30))
				_draw_ellipse_fill(bp, erx, ery, 10, RED_HI)
				if is_lck:
					var brx: float = 7.8 * dot_scale_x
					var bry: float = 7.8
					var lcol: Color = RED_HI if owner_hud._lock_progress >= 1.0 else AMBER_HI
					draw_rect(Rect2(bx - brx, by - bry, brx * 2.0, bry * 2.0), lcol, false, 1.5)
			else:
				var arx: float = 3.0 * dot_scale_x
				var ary: float = 3.0
				_draw_ellipse_fill(bp, arx, ary, 10, CYAN_HI)

		var ch_x: float = 4.8 * dot_scale_x
		var ch_y: float = 5.8
		var chev := PackedVector2Array([
			center + Vector2(0.0, -ch_y),
			center + Vector2(ch_x, ch_y * 0.72),
			center + Vector2(0.0, ch_y * 0.22),
			center + Vector2(-ch_x, ch_y * 0.72),
		])
		draw_colored_polygon(chev, WHITE_HI)

	func _draw_ability_tiles(x0: float, y0: float, total_w: float, tile_h: float, font: Font, compact_font: int, gap: float = 4.0) -> void:
		var tw: float = (total_w - gap * 2.0) / 3.0
		for si in range(3):
			var tx: float = x0 + float(si) * (tw + gap)
			var sp_d: Dictionary = owner_hud._ability_specs[si] as Dictionary
			var cd_v: float = owner_hud._cds[si]
			var max_cd: float = maxf(0.1, float(sp_d.get("max_cd", 8.0)))
			var ready: bool = cd_v <= 0.05
			var act: bool = bool(sp_d.get("active", false))
			var acc: Color = sp_d.get("accent", CYAN_HI)
			var code: String = owner_hud._short_ability_code(str(sp_d.get("label", "SYS")))
			var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)

			var bg: Color = Color(0.24, 0.16, 0.05, 0.94) if act else (Color(0.03, 0.09, 0.13, 0.92) if ready else Color(0.02, 0.04, 0.06, 0.88))
			var bcol: Color = AMBER_HI if act else (acc if ready else FRAME_DIM)
			draw_rect(Rect2(tx, y0, tw, tile_h), bg, true)
			draw_rect(Rect2(tx, y0, tw, tile_h), bcol, false, 1.5 if (act or ready) else 1.0)
			if act:
				draw_rect(Rect2(tx, y0, 3.0, tile_h), AMBER_HI, true)

			draw_string(font, Vector2(tx, y0 + tile_h * 0.40), code, HORIZONTAL_ALIGNMENT_CENTER, int(tw), compact_font, WHITE_HI if (act or ready) else Color(0.60, 0.72, 0.82))
			var st_txt: String = "ACT" if act else ("RDY" if ready else "%.0fs" % ceilf(cd_v))
			var st_col: Color = AMBER_HI if act else (acc if ready else Color(0.86, 0.82, 0.68))
			draw_string(font, Vector2(tx, y0 + tile_h * 0.74), st_txt, HORIZONTAL_ALIGNMENT_CENTER, int(tw), maxi(8, compact_font - 1), st_col)

			var bw: float = tw - 6.0
			draw_rect(Rect2(tx + 3.0, y0 + tile_h - 7.0, bw, 4.0), Color(0.08, 0.18, 0.24, 0.92), true)
			var bar_col: Color = AMBER_HI if (act or not ready) else acc
			draw_rect(Rect2(tx + 3.0, y0 + tile_h - 7.0, bw * fill_f, 4.0), bar_col, true)

	func _draw_ability_rows(x0: float, y0: float, total_w: float, total_h: float, font: Font, name_sz: int, state_sz: int, use_full_name: bool = false) -> void:
		var gap: float = maxf(3.0, total_h * 0.045)
		var rh: float = (total_h - gap * 2.0) / 3.0
		for si in range(3):
			var ry: float = y0 + float(si) * (rh + gap)
			var sp_d: Dictionary = owner_hud._ability_specs[si] as Dictionary
			var cd_v: float = owner_hud._cds[si]
			var max_cd: float = maxf(0.1, float(sp_d.get("max_cd", 8.0)))
			var ready: bool = cd_v <= 0.05
			var act: bool = bool(sp_d.get("active", false))
			var acc: Color = sp_d.get("accent", CYAN_HI)
			var raw_lbl: String = str(sp_d.get("label", "SYS")).to_upper()
			var lbl: String = raw_lbl.left(8) if use_full_name else owner_hud._short_ability_code(raw_lbl)
			var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)

			var bg: Color = Color(0.24, 0.15, 0.05, 0.94) if act else (Color(0.03, 0.09, 0.13, 0.92) if ready else Color(0.02, 0.04, 0.06, 0.90))
			var bcol: Color = AMBER_HI if act else (acc if ready else FRAME_DIM)
			draw_rect(Rect2(x0, ry, total_w, rh), bg, true)
			draw_rect(Rect2(x0, ry, total_w, rh), bcol, false, 1.4 if (act or ready) else 1.0)
			if act or ready:
				draw_rect(Rect2(x0, ry, 3.0, rh), bcol, true)

			var top_y: float = ry + minf(rh * 0.48, float(name_sz) + 3.0)
			var st_txt: String = "ACT" if act else ("RDY" if ready else "%.1fs" % cd_v)
			var st_col: Color = AMBER_HI if act else (acc if ready else Color(0.95, 0.78, 0.36))
			draw_string(font, Vector2(x0 + 6.0, top_y), lbl, HORIZONTAL_ALIGNMENT_LEFT, int(total_w * 0.62), name_sz, WHITE_HI if (act or ready) else Color(0.70, 0.78, 0.84))
			draw_string(font, Vector2(x0 + 4.0, top_y), st_txt, HORIZONTAL_ALIGNMENT_RIGHT, int(total_w - 10.0), state_sz, st_col)

			var bar_h: float = clampf(rh * 0.24, 5.0, 10.0)
			var bar_y: float = ry + rh - bar_h - 4.0
			var bar_w: float = total_w - 12.0
			draw_rect(Rect2(x0 + 6.0, bar_y, bar_w, bar_h), Color(0.07, 0.16, 0.22, 0.95), true)
			var bar_col: Color = AMBER_HI if (act or not ready) else acc
			draw_rect(Rect2(x0 + 6.0, bar_y, bar_w * fill_f, bar_h), bar_col, true)

	func _draw_analog_dial_val(center: Vector2, radius: float, frac: float, col: Color, lbl: String, val_txt: String, font: Font, border_col: Color = FRAME_DIM) -> void:
		_draw_ellipse_fill(center, radius, radius, 28, Color(0.010, 0.026, 0.042, 1.0))
		_draw_ellipse_arc(center, radius, radius, 0.0, TAU, 32, border_col, 2.0)
		var a_start: float = PI * 0.75
		var a_span: float = PI * 1.50
		_draw_ellipse_arc(center, radius - 9.0, radius - 9.0, a_start, a_start + a_span, 24, Color(0.08, 0.24, 0.34, 0.65), 3.6)
		_draw_ellipse_arc(center, radius - 9.0, radius - 9.0, a_start, a_start + a_span * clampf(frac, 0.02, 1.0), 22, col, 4.4)
		for k in range(12):
			var a: float = float(k) * TAU / 12.0
			draw_line(center + Vector2(cos(a), sin(a)) * (radius - 8.0), center + Vector2(cos(a), sin(a)) * (radius - 2.0), col, 1.2, true)
		var needle_a: float = a_start + a_span * clampf(frac, 0.0, 1.0)
		var tip := center + Vector2(cos(needle_a), sin(needle_a)) * (radius - 13.0)
		draw_line(center, tip, AMBER_HI, 2.6, true)
		draw_circle(center, 4.5, col)
		var val_sz: int = clampi(int(radius * 0.34), 11, 20)
		var lbl_sz: int = clampi(int(radius * 0.20), 9, 12)
		draw_string(font, Vector2(center.x - radius * 0.8, center.y + radius * 0.34), val_txt, HORIZONTAL_ALIGNMENT_CENTER, int(radius * 1.6), val_sz, WHITE_HI)
		draw_string(font, Vector2(center.x - radius * 0.6, center.y + radius * 0.62), lbl, HORIZONTAL_ALIGNMENT_CENTER, int(radius * 1.2), lbl_sz, col)

	func _draw_lock_reticle(lc_c: Vector2, r: float, accent: Color, font: Font) -> void:
		var t: float = owner_hud._anim_time
		var locked: bool = owner_hud._lock_progress >= 1.0
		var l_pulse: float = 0.65 + 0.35 * sin(t * 16.0)
		var lcol: Color = Color(1.0, 0.20, 0.16, l_pulse) if locked else (AMBER_HI if owner_hud._lock_progress > 0.02 else accent)
		_draw_ellipse_arc(lc_c, r, r, 0.0, TAU, 24, Color(accent.r, accent.g, accent.b, 0.60), 1.3)
		draw_line(lc_c + Vector2(-r - 5.0, 0.0), lc_c + Vector2(-r * 0.56, 0.0), accent, 1.2)
		draw_line(lc_c + Vector2(r * 0.56, 0.0), lc_c + Vector2(r + 5.0, 0.0), accent, 1.2)
		draw_line(lc_c + Vector2(0.0, -r - 5.0), lc_c + Vector2(0.0, -r * 0.56), accent, 1.2)
		draw_line(lc_c + Vector2(0.0, r * 0.56), lc_c + Vector2(0.0, r + 5.0), accent, 1.2)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(lc_c, r * 0.84, r * 0.84, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, lcol, 2.8)
			var lt: String = "LOCK" if locked else "%d%%" % roundi(owner_hud._lock_progress * 100.0)
			draw_string(font, Vector2(lc_c.x - r, lc_c.y + 4.0), lt, HORIZONTAL_ALIGNMENT_CENTER, int(r * 2.0), 11 if locked else 10, lcol)
		else:
			_draw_ellipse_arc(lc_c, r * 0.36, r * 0.36, 0.0, TAU, 16, AMBER_HI, 1.2)
			draw_string(font, Vector2(lc_c.x - r, lc_c.y + 4.0), "SCAN", HORIZONTAL_ALIGNMENT_CENTER, int(r * 2.0), 9, CYAN_MID)

	# =========================================================================
	# NATIVE 1: awing_native (awing.glb, vwing.glb) - 10-screen A-wing_cockpit-HUD
	# =========================================================================
	func _draw_awing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, BG_DARK, BG_SCAN)

		# 1. Left Main MFD (10..215, 100..352): Health/Shield + Wireframe + 3 Ability Tiles
		_draw_screen_box(12.0, 102.0, 214.0, 350.0, Color(0.012, 0.034, 0.054, 1.0), FRAME_DIM, CYAN_HI, 12.0, 24.0)
		draw_string(font, Vector2(18.0, 121.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 94, 13, shd_col)
		draw_string(font, Vector2(114.0, 121.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 94, 13, hull_col)

		var aw_c := Vector2(113.0, 198.0)
		_draw_ellipse_arc(aw_c, 55.0, 55.0, 0.0, TAU, 32, Color(0.08, 0.30, 0.42, 0.70), 1.4)
		_draw_seg_shield_ring(aw_c, 62.0, 62.0, owner_hud._shield_f, shd_col, Color(0.06, 0.24, 0.32, 0.55), 5.0)
		_draw_wireframe_silhouette(aw_c, 0.88, 0.88, hull_col, CYAN_HI, owner_hud._silhouette_type)

		_draw_seg_hbar(20.0, 268.0, 186.0, 6.5, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(20.0, 279.0, 186.0, 6.5, 10, owner_hud._hull_f, hull_col, GRID_COL)
		_draw_ability_tiles(16.0, 292.0, 194.0, 52.0, font, 12, 4.0)

		# 2. Center Circular Radar Scope (center=(296,417), r=82)
		_draw_radar_scope(Vector2(296.0, 417.0), 82.0, 82.0, CYAN_HI)

		# 3. Center Upper Wide Display (292..502, 10..96): Callsign + Waveforms + Alert Flash
		_draw_screen_box(293.0, 11.0, 501.0, 95.0, Color(0.012, 0.036, 0.060, 1.0), FRAME_DIM, CYAN_HI, 10.0)
		draw_line(Vector2(302.0, 56.0), Vector2(492.0, 56.0), FRAME_DIM, 1.2)
		draw_string(font, Vector2(302.0, 32.0), owner_hud._ship_label.left(16), HORIZONTAL_ALIGNMENT_LEFT, 132, 11, AMBER_HI)
		draw_string(font, Vector2(432.0, 32.0), "TGT:%d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_RIGHT, 62, 11, CYAN_HI)
		var amp1: float = 8.0 + owner_hud._speed_f * 10.0
		var amp2: float = 6.0 + owner_hud._heat_f * 11.0
		var w1_pts := PackedVector2Array()
		var w2_pts := PackedVector2Array()
		var wx: float = 304.0
		while wx <= 492.0:
			var ph: float = (wx - 304.0) * 0.085 - t * 4.2
			w1_pts.append(Vector2(wx, clampf(56.0 + sin(ph) * amp1 + sin(ph * 2.4) * 3.5, 36.0, 80.0)))
			w2_pts.append(Vector2(wx, clampf(58.0 + cos(ph * 1.35 + t * 1.6) * amp2, 36.0, 80.0)))
			wx += 4.0
		draw_polyline(w1_pts, CYAN_HI, 1.8, true)
		draw_polyline(w2_pts, GREEN_HI if not owner_hud._overheated else RED_HI, 1.5, true)
		var al: Dictionary = _active_alert(t)
		if not str(al["msg"]).is_empty() and bool(al["flash"]):
			draw_rect(Rect2(304.0, 42.0, 186.0, 26.0), Color(0.05, 0.01, 0.01, 0.90), true)
			draw_rect(Rect2(304.0, 42.0, 186.0, 26.0), al["col"] as Color, false, 2.0)
			draw_string(font, Vector2(304.0, 60.0), str(al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 186, 13, WHITE_HI)

		# 4. Right Tactical Screen (328..472, 120..244): Fire-Link + Lock + ALT
		_draw_screen_box(329.0, 121.0, 471.0, 243.0, Color(0.012, 0.036, 0.058, 1.0), FRAME_DIM, CYAN_HI, 10.0, 20.0)
		draw_rect(Rect2(336.0, 127.0, 66.0, 18.0), Color(0.18, 0.12, 0.04, 0.92), true)
		draw_rect(Rect2(336.0, 127.0, 66.0, 18.0), AMBER_HI, false, 1.4)
		draw_string(font, Vector2(336.0, 140.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 66, 11, AMBER_HI)
		draw_rect(Rect2(414.0, 130.0, 12.0, 6.0), hull_col, true)
		draw_rect(Rect2(430.0, 130.0, 12.0, 6.0), shd_col, true)
		draw_rect(Rect2(446.0, 130.0, 12.0, 6.0), heat_col, true)
		_draw_lock_reticle(Vector2(400.0, 181.0), 27.0, CYAN_HI, font)
		var alt_disp: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_rect(Rect2(335.0, 219.0, 130.0, 18.0), Color(0.01, 0.05, 0.08, 0.90), true)
		draw_string(font, Vector2(335.0, 232.0), "ALT " + alt_disp.left(12), HORIZONTAL_ALIGNMENT_CENTER, 130, 10, CYAN_HI)

		# 5. Far-Right 3 Vertical Bar Gauges: SPD, BST, WPN (388, 431, 474; y=262..375)
		var bar_xs: Array[float] = [388.0, 431.0, 474.0]
		var bar_vals: Array[float] = [owner_hud._speed_f, 1.0 if owner_hud._boosting else owner_hud._boost_f, owner_hud._heat_f]
		var bar_lbls: Array[String] = ["SPD", "BST", "WPN"]
		var bar_cols: Array[Color] = [spd_col, WHITE_HI if owner_hud._boosting else CYAN_HI, heat_col]
		var bar_his: Array[Color] = [GREEN_HI, GREEN_HI, RED_HI if owner_hud._overheated else AMBER_HI]
		for bi in range(3):
			var bx0: float = bar_xs[bi]
			_draw_screen_box(bx0, 262.0, bx0 + 29.0, 374.0, Color(0.010, 0.028, 0.046, 1.0), FRAME_DIM, CYAN_HI, 5.0)
			draw_string(font, Vector2(bx0, 275.0), bar_lbls[bi], HORIZONTAL_ALIGNMENT_CENTER, 30, 8, WHITE_HI)
			_draw_seg_vbar(bx0 + 4.0, 281.0, 22.0, 87.0, 10, bar_vals[bi], bar_cols[bi], GRID_COL, bar_his[bi])

		# 6. Right-Center Vertical Shield Reserve Bar (144..188, 374..498)
		_draw_screen_box(144.0, 374.0, 188.0, 498.0, Color(0.010, 0.030, 0.050, 1.0), FRAME_DIM, CYAN_HI, 7.0)
		draw_string(font, Vector2(144.0, 389.0), "SHD", HORIZONTAL_ALIGNMENT_CENTER, 44, 10, shd_col)
		_draw_seg_vbar(151.0, 396.0, 30.0, 94.0, 11, owner_hud._shield_f, shd_col, GRID_COL)

		# 7. Left & Right Analog Circular Dials with bold numeric SPD% and WPN%
		_draw_analog_dial_val(Vector2(68.0, 446.0), 49.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font)
		_draw_analog_dial_val(Vector2(447.0, 446.0), 49.0, owner_hud._heat_f, heat_col, "WPN", "OVH" if owner_hud._overheated else "%d%%" % heat_pct, font)

		# 8. Far-Left Small Upper Status Block (11..66, 11..80)
		_draw_screen_box(11.0, 11.0, 66.0, 80.0, Color(0.012, 0.034, 0.054, 1.0), FRAME_DIM, CYAN_HI, 6.0)
		draw_rect(Rect2(17.0, 21.0, 42.0 * maxf(0.15, owner_hud._hull_f), 7.0), hull_col, true)
		draw_rect(Rect2(17.0, 34.0, 42.0 * maxf(0.15, owner_hud._shield_f), 7.0), shd_col, true)
		draw_rect(Rect2(17.0, 47.0, 42.0 * maxf(0.15, 1.0 - owner_hud._heat_f), 7.0), heat_col, true)
		var sys_col: Color = RED_HI if (owner_hud._buzz_count > 0 or owner_hud._overheated) else (AMBER_HI if owner_hud._boosting else GREEN_HI)
		draw_rect(Rect2(17.0, 60.0, 42.0, 7.0), sys_col, true)

		# 9. Upper-Left Coaming Visor Strip (238..280, 112..312, rotated 90 deg - pure bars)
		_draw_screen_box(239.0, 113.0, 279.0, 311.0, Color(0.012, 0.036, 0.058, 1.0), FRAME_DIM, CYAN_HI, 7.0)
		var v_lit: int = roundi(owner_hud._speed_f * 12.0)
		for vi in range(12):
			var vy: float = 290.0 - float(vi) * 15.0
			var on: bool = owner_hud._boosting or (vi < v_lit)
			var vcol: Color = GRID_COL
			if on:
				if owner_hud._boosting:
					var wave: float = 0.65 + 0.35 * sin(t * 16.0 - float(vi) * 0.55)
					vcol = Color(0.65 + 0.35 * wave, 0.96, 1.0, 1.0)
				else:
					vcol = GREEN_HI if vi < 4 else (CYAN_HI if vi < 9 else AMBER_HI)
			draw_rect(Rect2(247.0, vy, 24.0, 9.0), vcol, true)

	# =========================================================================
	# NATIVE 2: n1_native (n1.glb) - Naboo Art-Nouveau 8-cluster atlas
	# =========================================================================
	func _draw_n1_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else GOLD_HI
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var gold_dim := Color(0.55, 0.44, 0.16, 0.90)

		_draw_bg_grid(512.0, 512.0, Color(0.018, 0.024, 0.032, 1.0), Color(0.010, 0.014, 0.020, 1.0))

		# S00 Center Top Circle (172..336, 23..186): Health / Shield + N-1 Wireframe
		var s0c := Vector2(254.0, 105.0)
		_draw_ellipse_fill(s0c, 77.0, 77.0, 32, Color(0.012, 0.028, 0.038, 1.0))
		_draw_ellipse_arc(s0c, 76.0, 76.0, 0.0, TAU, 36, gold_dim, 2.2)
		_draw_seg_shield_ring(s0c, 68.0, 68.0, owner_hud._shield_f, shd_col, Color(0.08, 0.22, 0.26, 0.50), 5.5)
		_draw_wireframe_silhouette(s0c, 0.85, 0.85, hull_col, GOLD_HI, owner_hud._silhouette_type)
		draw_string(font, Vector2(184.0, 56.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 140, 12, shd_col)
		draw_string(font, Vector2(184.0, 166.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 140, 12, hull_col)

		# S05 Center Lower Screen (185..326, 202..318): 3 Spezialfaehigkeiten & Laden
		_draw_screen_box(187.0, 204.0, 324.0, 316.0, Color(0.014, 0.024, 0.034, 1.0), gold_dim, GOLD_HI, 8.0)
		draw_string(font, Vector2(191.0, 220.0), "SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 128, 10, GOLD_HI)
		_draw_ability_rows(193.0, 224.0, 125.0, 86.0, font, 11, 10, false)

		# S04 Upper-Left Circle (5..158, 28..181): SPEED Analog Dial + bold %
		_draw_analog_dial_val(Vector2(81.0, 105.0), 70.0, owner_hud._speed_f, spd_col, "BOOST" if owner_hud._boosting else "SPD", "%d%%" % spd_pct, font, gold_dim)

		# S03 Upper-Right Circle (353..506, 28..181): Tactical Radar Scope
		_draw_radar_scope(Vector2(430.0, 105.0), 70.0, 70.0, GOLD_HI, Color(0.28, 0.96, 0.72))

		# S01 Far-Left Angled Pod (4..157, 226..381): Shield & Hull Dual Bars + Altitude
		_draw_screen_box(8.0, 230.0, 153.0, 377.0, Color(0.014, 0.026, 0.036, 1.0), gold_dim, GOLD_HI, 10.0)
		draw_string(font, Vector2(18.0, 254.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 124, 14, shd_col)
		_draw_seg_hbar(18.0, 263.0, 124.0, 12.0, 8, owner_hud._shield_f, shd_col, GRID_COL)
		draw_string(font, Vector2(18.0, 302.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 124, 14, hull_col)
		_draw_seg_hbar(18.0, 311.0, 124.0, 12.0, 8, owner_hud._hull_f, hull_col, GRID_COL)
		var n1_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(18.0, 352.0), "ALT " + n1_alt.left(10), HORIZONTAL_ALIGNMENT_CENTER, 124, 11, GOLD_HI)

		# S02 Far-Right Angled Pod (352..505, 318..473): Weapon Heat + Lock + Fire-Link
		_draw_screen_box(356.0, 322.0, 501.0, 469.0, Color(0.014, 0.026, 0.036, 1.0), gold_dim, GOLD_HI, 10.0)
		draw_string(font, Vector2(364.0, 344.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_LEFT, 68, 12, GOLD_HI)
		draw_string(font, Vector2(432.0, 344.0), "OVHT" if owner_hud._overheated else "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 62, 11, heat_col)
		_draw_seg_hbar(364.0, 352.0, 128.0, 10.0, 8, owner_hud._heat_f, heat_col, GRID_COL)
		_draw_lock_reticle(Vector2(428.0, 414.0), 34.0, GOLD_HI, font)

		# S06 Lower-Left Strip (12..190, 442..500): Callsign + Alert Flash
		_draw_screen_box(14.0, 444.0, 188.0, 498.0, Color(0.014, 0.024, 0.034, 1.0), gold_dim, GOLD_HI, 7.0)
		var n1_al: Dictionary = _active_alert(t)
		if not str(n1_al["msg"]).is_empty() and bool(n1_al["flash"]):
			draw_rect(Rect2(20.0, 452.0, 162.0, 38.0), Color(0.18, 0.05, 0.04, 0.92), true)
			draw_rect(Rect2(20.0, 452.0, 162.0, 38.0), n1_al["col"] as Color, false, 1.8)
			draw_string(font, Vector2(20.0, 476.0), str(n1_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 162, 14, WHITE_HI)
		else:
			draw_string(font, Vector2(20.0, 470.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_CENTER, 162, 12, GOLD_HI)
			draw_string(font, Vector2(20.0, 489.0), "HOSTILE: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 162, 11, CYAN_HI)

		# S07 Lower-Right Strip (234..289, 336..494, rot90=True): pure visual throttle LEDs
		_draw_screen_box(236.0, 338.0, 287.0, 492.0, Color(0.012, 0.022, 0.030, 1.0), gold_dim, GOLD_HI, 6.0)
		_draw_seg_vbar(244.0, 346.0, 35.0, 138.0, 10, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)

	# =========================================================================
	# NATIVE 3: xwing_native (starfighter.glb, arc170.glb, ewing.glb, z95.glb)
	# =========================================================================
	func _draw_xwing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var x_acc: Color = owner_hud._accent

		_draw_bg_grid(512.0, 512.0, BG_DARK, BG_SCAN)

		# S00 Lower-Left Large (11..161, 342..452): Health / Shield + Wireframe + Dual Bars
		_draw_screen_box(13.0, 344.0, 159.0, 450.0, Color(0.012, 0.032, 0.052, 1.0), FRAME_DIM, x_acc, 8.0, 22.0)
		draw_string(font, Vector2(18.0, 360.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 70, 11, shd_col)
		draw_string(font, Vector2(88.0, 360.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 66, 11, hull_col)
		var xw_c := Vector2(86.0, 398.0)
		_draw_seg_shield_ring(xw_c, 33.0, 31.0, owner_hud._shield_f, shd_col, Color(0.06, 0.22, 0.30, 0.50), 4.0)
		_draw_wireframe_silhouette(xw_c, 0.50, 0.48, hull_col, x_acc, owner_hud._silhouette_type)
		_draw_seg_hbar(20.0, 431.0, 132.0, 5.5, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(20.0, 440.0, 132.0, 5.5, 10, owner_hud._hull_f, hull_col, GRID_COL)

		# S01 Lower-Center Large (183..321, 348..452): 3 Spezialfaehigkeiten & Laden (stacked rows)
		_draw_screen_box(185.0, 350.0, 319.0, 450.0, Color(0.012, 0.032, 0.052, 1.0), FRAME_DIM, x_acc, 8.0)
		_draw_ability_rows(190.0, 355.0, 124.0, 90.0, font, 11, 10, false)

		# S04 Lower-Right Tall (346..415, 342..452): SPEED Primary Panel
		_draw_screen_box(348.0, 344.0, 413.0, 450.0, Color(0.012, 0.032, 0.052, 1.0), FRAME_DIM, x_acc, 6.0)
		draw_string(font, Vector2(348.0, 360.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 65, 11, x_acc)
		draw_string(font, Vector2(348.0, 379.0), "%d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 65, 15, spd_col)
		_draw_seg_vbar(364.0, 384.0, 33.0, 46.0, 7, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)
		draw_string(font, Vector2(348.0, 444.0), "BST" if owner_hud._boosting else ("MAX" if owner_hud._speed_f > 0.90 else "THR"), HORIZONTAL_ALIGNMENT_CENTER, 65, 9, GREEN_HI if owner_hud._boosting else AMBER_HI)

		# S02 Upper-Center (131..245, 206..294): Tactical Radar Scope + Alert Flash
		_draw_screen_box(133.0, 208.0, 243.0, 292.0, Color(0.010, 0.026, 0.044, 1.0), FRAME_DIM, x_acc, 7.0)
		_draw_radar_scope(Vector2(188.0, 250.0), 39.0, 37.0, x_acc)
		var x_al: Dictionary = _active_alert(t)
		if not str(x_al["msg"]).is_empty() and bool(x_al["flash"]):
			draw_rect(Rect2(138.0, 272.0, 100.0, 16.0), Color(0.16, 0.03, 0.03, 0.92), true)
			draw_string(font, Vector2(138.0, 284.0), str(x_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 100, 10, x_al["col"] as Color)

		# S05 Upper-Left (23..109, 207..291): Shield/Hull Compact Ring Gauge
		_draw_screen_box(25.0, 209.0, 107.0, 289.0, Color(0.010, 0.028, 0.046, 1.0), FRAME_DIM, x_acc, 7.0)
		var s5c := Vector2(66.0, 249.0)
		_draw_seg_shield_ring(s5c, 33.0, 33.0, owner_hud._shield_f, shd_col, Color(0.06, 0.22, 0.30, 0.50), 4.2)
		_draw_seg_shield_ring(s5c, 24.0, 24.0, owner_hud._hull_f, hull_col, Color(0.06, 0.20, 0.16, 0.50), 3.6)
		draw_string(font, Vector2(36.0, 254.0), "%d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 60, 12, WHITE_HI)

		# S03 Upper-Right (406..501, 197..294): Speed Analog Dial
		_draw_analog_dial_val(Vector2(453.0, 245.0), 42.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font)

		# S08, S10, S09 Three Vertical Upper-Right Bar Columns: SPD, BST, WPN
		var x_cols: Array[float] = [265.0, 308.0, 355.0]
		var x_vals: Array[float] = [owner_hud._speed_f, 1.0 if owner_hud._boosting else owner_hud._boost_f, owner_hud._heat_f]
		var x_cols_c: Array[Color] = [spd_col, WHITE_HI if owner_hud._boosting else CYAN_HI, heat_col]
		var x_hi: Array[Color] = [GREEN_HI, GREEN_HI, RED_HI]
		var x_tags: Array[String] = ["S", "B", "W"]
		for ci in range(3):
			var cx: float = x_cols[ci]
			_draw_screen_box(cx + 1.0, 209.0, cx + 26.0, 292.0, Color(0.010, 0.026, 0.044, 1.0), FRAME_DIM, x_acc, 4.0)
			draw_string(font, Vector2(cx + 1.0, 221.0), x_tags[ci], HORIZONTAL_ALIGNMENT_CENTER, 25, 9, WHITE_HI)
			_draw_seg_vbar(cx + 5.0, 225.0, 17.0, 62.0, 9, x_vals[ci], x_cols_c[ci], GRID_COL, x_hi[ci])

		# S06 Mid Screen (437..497, 356..442): Fire-Link + Target Lock + ALT
		_draw_screen_box(439.0, 358.0, 495.0, 440.0, Color(0.012, 0.032, 0.052, 1.0), FRAME_DIM, AMBER_HI, 5.0)
		draw_string(font, Vector2(439.0, 373.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_CENTER, 56, 10, AMBER_HI)
		_draw_lock_reticle(Vector2(467.0, 398.0), 17.0, x_acc, font)
		var x_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORB"
		draw_string(font, Vector2(439.0, 434.0), x_alt.left(6), HORIZONTAL_ALIGNMENT_CENTER, 56, 9, CYAN_HI)

		# Outer Coaming Indicator Pads (S07, S11, S12, S13, S14, S15) - live LED status blocks
		_draw_screen_box(378.0, 97.0, 470.0, 135.0, Color(0.012, 0.030, 0.048, 1.0), FRAME_DIM, x_acc, 5.0)
		draw_string(font, Vector2(382.0, 114.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 84, 10, heat_col)
		_draw_seg_hbar(384.0, 120.0, 80.0, 9.0, 6, owner_hud._heat_f, heat_col, GRID_COL)

		_draw_screen_box(43.0, 89.0, 80.0, 140.0, Color(0.012, 0.030, 0.048, 1.0), FRAME_DIM, x_acc, 4.0)
		_draw_seg_vbar(49.0, 95.0, 25.0, 39.0, 5, owner_hud._shield_f, shd_col, GRID_COL)

		_draw_screen_box(109.0, 82.0, 152.0, 101.0, Color(0.012, 0.030, 0.048, 1.0), FRAME_DIM, hull_col, 3.0)
		draw_rect(Rect2(113.0, 86.0, 35.0 * owner_hud._hull_f, 11.0), hull_col, true)
		_draw_screen_box(109.0, 129.0, 152.0, 148.0, Color(0.012, 0.030, 0.048, 1.0), FRAME_DIM, shd_col, 3.0)
		draw_rect(Rect2(113.0, 133.0, 35.0 * owner_hud._shield_f, 11.0), shd_col, true)
		draw_rect(Rect2(378.0, 55.0, 61.0, 11.0), RED_HI if owner_hud._lock_progress >= 1.0 else (AMBER_HI if owner_hud._lock_progress > 0.02 else GREEN_HI), true)
		draw_rect(Rect2(109.0, 36.0, 43.0, 11.0), CYAN_HI if owner_hud._boosting else FRAME_DIM, true)

	# =========================================================================
	# NATIVE 4: tie_native (tie_interceptor.glb, tie_bomber.glb, tie_phantom.glb)
	# =========================================================================
	func _draw_tie_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var tie_acc: Color = owner_hud._accent
		var tie_dim := Color(tie_acc.r * 0.52, tie_acc.g * 0.45, tie_acc.b * 0.45, 0.92)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else Color(0.36, 0.92, 1.0)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, Color(0.020, 0.016, 0.020, 1.0), Color(0.010, 0.008, 0.012, 1.0))

		# S00 Lower-Left (10..184, 329..489) - aligns on split (interceptor) & merged (bomber/phantom)!
		_draw_screen_box(12.0, 331.0, 182.0, 487.0, Color(0.022, 0.016, 0.020, 1.0), tie_dim, tie_acc, 10.0, 22.0)
		draw_string(font, Vector2(20.0, 351.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 78, 12, shd_col)
		draw_string(font, Vector2(96.0, 351.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 78, 12, hull_col)
		var tc := Vector2(97.0, 405.0)
		_draw_seg_shield_ring(tc, 45.0, 45.0, owner_hud._shield_f, shd_col, Color(0.18, 0.12, 0.14, 0.55), 4.5)
		_draw_wireframe_silhouette(tc, 0.72, 0.72, hull_col, tie_acc, owner_hud._silhouette_type)
		_draw_seg_hbar(22.0, 458.0, 150.0, 8.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(22.0, 471.0, 150.0, 8.0, 10, owner_hud._hull_f, hull_col, GRID_COL)

		# S01 Lower-Right (201..375, 329..489): 3 Spezialfaehigkeiten & Laden (BIG stacked rows!)
		_draw_screen_box(203.0, 331.0, 373.0, 487.0, Color(0.022, 0.016, 0.020, 1.0), tie_dim, tie_acc, 10.0)
		draw_string(font, Vector2(211.0, 350.0), "SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 154, 12, tie_acc)
		draw_line(Vector2(211.0, 356.0), Vector2(365.0, 356.0), tie_dim, 1.0)
		_draw_ability_rows(211.0, 362.0, 154.0, 118.0, font, 12, 11, true)

		# S02 Center Main (337..501, 44..208): Imperial Tactical Radar Scope + Target Lock
		_draw_screen_box(339.0, 46.0, 499.0, 206.0, Color(0.018, 0.014, 0.018, 1.0), tie_dim, tie_acc, 9.0)
		_draw_radar_scope(Vector2(419.0, 126.0), 70.0, 70.0, tie_acc, Color(0.32, 0.96, 0.42))

		# S03 Upper-Center Wide Bar (141..375, 218..303): SPEED & Throttle Display
		_draw_screen_box(143.0, 220.0, 373.0, 301.0, Color(0.020, 0.016, 0.020, 1.0), tie_dim, tie_acc, 8.0)
		var tie_al: Dictionary = _active_alert(t)
		draw_string(font, Vector2(153.0, 245.0), "SPD %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 120, 17, spd_col)
		if not str(tie_al["msg"]).is_empty() and bool(tie_al["flash"]):
			draw_rect(Rect2(268.0, 226.0, 96.0, 22.0), Color(0.24, 0.04, 0.04, 0.92), true)
			draw_rect(Rect2(268.0, 226.0, 96.0, 22.0), tie_al["col"] as Color, false, 1.5)
			draw_string(font, Vector2(268.0, 242.0), str(tie_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 96, 11, WHITE_HI)
		else:
			draw_rect(Rect2(276.0, 226.0, 88.0, 22.0), Color(0.18, 0.10, 0.04, 0.90), true)
			draw_rect(Rect2(276.0, 226.0, 88.0, 22.0), AMBER_HI, false, 1.3)
			draw_string(font, Vector2(276.0, 242.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 88, 12, AMBER_HI)
		_draw_seg_hbar(153.0, 256.0, 210.0, 20.0, 12, owner_hud._speed_f, spd_col, Color(0.12, 0.08, 0.10, 0.90))
		draw_string(font, Vector2(153.0, 294.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 90, 10, tie_acc)
		var tie_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(246.0, 294.0), "ALT " + tie_alt.left(10), HORIZONTAL_ALIGNMENT_RIGHT, 116, 10, CYAN_HI)

		# S05 Upper-Left (131..225, 14..99): Quick Shield & Hull Numeric Readout
		_draw_screen_box(133.0, 16.0, 223.0, 97.0, Color(0.020, 0.016, 0.020, 1.0), tie_dim, tie_acc, 6.0)
		draw_string(font, Vector2(138.0, 35.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 80, 12, shd_col)
		_draw_seg_hbar(141.0, 42.0, 74.0, 9.0, 6, owner_hud._shield_f, shd_col, GRID_COL)
		draw_string(font, Vector2(138.0, 71.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 80, 12, hull_col)
		_draw_seg_hbar(141.0, 78.0, 74.0, 9.0, 6, owner_hud._hull_f, hull_col, GRID_COL)

		# S04 Upper-Right (235..328, 14..99): Weapon Heat Gauge
		_draw_screen_box(237.0, 16.0, 326.0, 97.0, Color(0.020, 0.016, 0.020, 1.0), tie_dim, tie_acc, 6.0)
		draw_string(font, Vector2(242.0, 36.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 79, 11, heat_col)
		draw_string(font, Vector2(242.0, 60.0), "OVHT!" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 79, 16, heat_col)
		_draw_seg_hbar(245.0, 72.0, 73.0, 12.0, 6, owner_hud._heat_f, heat_col, GRID_COL)

		# S07 Left Column (13..40, 62..255): Shield/Hull vertical LED strip
		_draw_screen_box(14.0, 64.0, 39.0, 253.0, Color(0.018, 0.014, 0.018, 1.0), tie_dim, tie_acc, 4.0)
		_draw_seg_vbar(18.0, 72.0, 17.0, 82.0, 8, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_vbar(18.0, 163.0, 17.0, 82.0, 8, owner_hud._hull_f, hull_col, GRID_COL)

		# S06 Right Column (62..89, 62..255): Speed/Heat vertical LED strip
		_draw_screen_box(63.0, 64.0, 88.0, 253.0, Color(0.018, 0.014, 0.018, 1.0), tie_dim, tie_acc, 4.0)
		_draw_seg_vbar(67.0, 72.0, 17.0, 82.0, 8, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)
		_draw_seg_vbar(67.0, 163.0, 17.0, 82.0, 8, owner_hud._heat_f, heat_col, GRID_COL, RED_HI)

	# =========================================================================
	# NATIVE 5: ywing_native (ywing.glb, uwing.glb) - 11-cluster atlas
	# =========================================================================
	func _draw_ywing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var y_acc: Color = owner_hud._accent
		var y_dim := Color(y_acc.r * 0.50, y_acc.g * 0.50, y_acc.b * 0.50, 0.92)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, BG_DARK, BG_SCAN)

		# S00 Huge Main Left Screen (6..235, 17..195): Health / Shield + Wireframe + Dual Bars
		_draw_screen_box(8.0, 19.0, 233.0, 193.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 11.0, 24.0)
		draw_string(font, Vector2(16.0, 38.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_LEFT, 160, 11, y_acc)
		draw_string(font, Vector2(16.0, 56.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 96, 13, shd_col)
		draw_string(font, Vector2(126.0, 56.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 96, 13, hull_col)
		var yc := Vector2(120.0, 108.0)
		_draw_seg_shield_ring(yc, 52.0, 48.0, owner_hud._shield_f, shd_col, Color(0.08, 0.22, 0.30, 0.50), 5.0)
		_draw_wireframe_silhouette(yc, 0.78, 0.74, hull_col, y_acc, owner_hud._silhouette_type)
		_draw_seg_hbar(18.0, 164.0, 204.0, 8.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(18.0, 177.0, 204.0, 8.0, 10, owner_hud._hull_f, hull_col, GRID_COL)

		# S04 Upper-Center-Right (262..378, 17..112): Tactical Radar Scope
		_draw_screen_box(264.0, 19.0, 376.0, 110.0, Color(0.010, 0.026, 0.044, 1.0), y_dim, y_acc, 7.0)
		_draw_radar_scope(Vector2(320.0, 64.0), 40.0, 39.0, y_acc)

		# S06 Lower-Center-Right (262..378, 138..196): 3 Spezialfaehigkeiten & Laden (compact tiles)
		_draw_screen_box(264.0, 140.0, 376.0, 194.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 6.0)
		_draw_ability_tiles(268.0, 145.0, 104.0, 44.0, font, 10, 3.0)

		# S02 Upper-Far-Right (396..505, 14..123): SPEED Analog Dial + bold %
		_draw_analog_dial_val(Vector2(450.0, 68.0), 49.0, owner_hud._speed_f, spd_col, "BOOST" if owner_hud._boosting else "SPD", "%d%%" % spd_pct, font, y_dim)

		# S08 Lower-Far-Right (405..500, 157..195): Weapon Heat Bar + Fire-Link
		_draw_screen_box(407.0, 159.0, 498.0, 193.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, heat_col, 5.0)
		draw_string(font, Vector2(411.0, 173.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_LEFT, 42, 9, AMBER_HI)
		draw_string(font, Vector2(450.0, 173.0), "OVH" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 44, 10, heat_col)
		_draw_seg_hbar(412.0, 178.0, 81.0, 9.0, 7, owner_hud._heat_f, heat_col, GRID_COL)

		# S01 Far-Left Angled Side Screen (24..210, 242..363): Expanded Spezialfaehigkeiten & Laden
		_draw_screen_box(26.0, 244.0, 208.0, 361.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 9.0)
		draw_string(font, Vector2(34.0, 260.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 166, 10, y_acc)
		_draw_ability_rows(34.0, 264.0, 166.0, 91.0, font, 12, 11, true)

		# S05 Far-Left Upper (32..128, 395..492): Altitude & Hostiles Counter
		_draw_screen_box(34.0, 397.0, 126.0, 490.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 7.0)
		var y_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(38.0, 420.0), "ALT", HORIZONTAL_ALIGNMENT_CENTER, 84, 10, y_acc)
		draw_string(font, Vector2(38.0, 440.0), y_alt.left(8), HORIZONTAL_ALIGNMENT_CENTER, 84, 13, WHITE_HI)
		draw_line(Vector2(42.0, 450.0), Vector2(118.0, 450.0), y_dim, 1.0)
		draw_string(font, Vector2(38.0, 469.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 84, 12, RED_HI if owner_hud._enemy_count > 0 else GREEN_HI)

		# S03 Far-Right Side Screen (363..484, 256..353): Speed / Boost / Heat Horizontal Meters
		_draw_screen_box(365.0, 258.0, 482.0, 351.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 7.0)
		draw_string(font, Vector2(372.0, 275.0), "SPD %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 102, 10, spd_col)
		_draw_seg_hbar(372.0, 280.0, 102.0, 8.0, 7, owner_hud._speed_f, spd_col, GRID_COL)
		draw_string(font, Vector2(372.0, 304.0), "BST", HORIZONTAL_ALIGNMENT_LEFT, 50, 10, CYAN_HI)
		_draw_seg_hbar(372.0, 309.0, 102.0, 8.0, 7, 1.0 if owner_hud._boosting else owner_hud._boost_f, WHITE_HI if owner_hud._boosting else GREEN_HI, GRID_COL)
		draw_string(font, Vector2(372.0, 333.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 102, 10, heat_col)
		_draw_seg_hbar(372.0, 338.0, 102.0, 8.0, 7, owner_hud._heat_f, heat_col, GRID_COL)

		# S07 (258..324, 256..353): Vertical Twin SHD / SPD bar + S09/S10 status LEDs
		_draw_screen_box(260.0, 258.0, 322.0, 351.0, Color(0.012, 0.030, 0.048, 1.0), y_dim, y_acc, 6.0)
		_draw_seg_vbar(269.0, 266.0, 18.0, 77.0, 8, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_vbar(295.0, 266.0, 18.0, 77.0, 8, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)
		draw_rect(Rect2(260.0, 386.0, 62.0, 9.0), hull_col, true)
		draw_rect(Rect2(260.0, 431.0, 62.0, 9.0), heat_col, true)

	# =========================================================================
	# NATIVE 6: bwing_native (firespray.glb) - B-wing_cockpit-HUD 14-cluster atlas
	# =========================================================================
	func _draw_bwing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var b_acc: Color = owner_hud._accent
		var b_dim := Color(b_acc.r * 0.50, b_acc.g * 0.46, b_acc.b * 0.42, 0.92)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, Color(0.016, 0.022, 0.032, 1.0), Color(0.009, 0.012, 0.018, 1.0))

		# S01 Left Large Square (9..197, 9..197): Health / Shield + Wireframe + Dual Bars
		_draw_screen_box(11.0, 11.0, 195.0, 195.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 10.0, 24.0)
		draw_string(font, Vector2(18.0, 32.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 82, 13, shd_col)
		draw_string(font, Vector2(104.0, 32.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 82, 13, hull_col)
		var bc := Vector2(103.0, 99.0)
		_draw_seg_shield_ring(bc, 54.0, 54.0, owner_hud._shield_f, shd_col, Color(0.08, 0.22, 0.30, 0.52), 5.2)
		_draw_wireframe_silhouette(bc, 0.80, 0.80, hull_col, b_acc, owner_hud._silhouette_type)
		_draw_seg_hbar(20.0, 162.0, 166.0, 9.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(20.0, 177.0, 166.0, 9.0, 10, owner_hud._hull_f, hull_col, GRID_COL)

		# S00 Center Large Scope (217..422, 13..219): Tactical Radar Scope
		_draw_screen_box(219.0, 15.0, 420.0, 217.0, Color(0.010, 0.022, 0.036, 1.0), b_dim, b_acc, 10.0)
		_draw_radar_scope(Vector2(319.0, 116.0), 86.0, 86.0, b_acc)

		# S02 Upper-Right Wide (128..342, 289..385): 3 Spezialfaehigkeiten & Laden (HUGE eye-level bar!)
		_draw_screen_box(130.0, 291.0, 340.0, 383.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 8.0)
		draw_string(font, Vector2(138.0, 307.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 194, 10, b_acc)
		_draw_ability_tiles(136.0, 312.0, 198.0, 65.0, font, 13, 5.0)

		# S05 Inner-Right Circular Dial (131..239, 395..503): SPEED Analog Dial + bold %
		_draw_analog_dial_val(Vector2(185.0, 449.0), 49.0, owner_hud._speed_f, spd_col, "BOOST" if owner_hud._boosting else "SPD", "%d%%" % spd_pct, font, b_dim)

		# S04 Outer-Right Circular Dial (253..361, 395..503): Weapon Heat Dial
		_draw_analog_dial_val(Vector2(307.0, 449.0), 49.0, owner_hud._heat_f, heat_col, "WPN", "OVH" if owner_hud._overheated else "%d%%" % heat_pct, font, b_dim)

		# S03 Far-Right Screen (381..501, 386..502): Throttle / Fire-Link / Lock / ALT
		_draw_screen_box(383.0, 388.0, 499.0, 500.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 7.0)
		draw_string(font, Vector2(390.0, 408.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 102, 12, AMBER_HI)
		_draw_lock_reticle(Vector2(441.0, 448.0), 28.0, b_acc, font)
		var b_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(388.0, 493.0), "ALT " + b_alt.left(8), HORIZONTAL_ALIGNMENT_CENTER, 106, 10, CYAN_HI)

		# S06 Far-Left Screen (14..115, 272..373): Threat Counter & Alert
		_draw_screen_box(16.0, 274.0, 113.0, 371.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 7.0)
		draw_string(font, Vector2(20.0, 297.0), "HOSTILE", HORIZONTAL_ALIGNMENT_CENTER, 89, 10, b_acc)
		draw_string(font, Vector2(20.0, 329.0), "%02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 89, 24, RED_HI if owner_hud._enemy_count > 0 else GREEN_HI)
		draw_string(font, Vector2(20.0, 358.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 89, 11, shd_col)

		# S07 & S08 Twin Vertical Right-Side Columns (445..499, 9..139 & 154..285): SPD & WPN
		_draw_screen_box(447.0, 11.0, 497.0, 137.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 6.0)
		draw_string(font, Vector2(447.0, 25.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 50, 10, WHITE_HI)
		_draw_seg_vbar(456.0, 31.0, 32.0, 98.0, 10, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)

		_draw_screen_box(447.0, 156.0, 497.0, 283.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, heat_col, 6.0)
		draw_string(font, Vector2(447.0, 170.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 50, 10, WHITE_HI)
		_draw_seg_vbar(456.0, 176.0, 32.0, 98.0, 10, owner_hud._heat_f, heat_col, GRID_COL, RED_HI)

		# S10 Top Center Strip (234..360, 235..275): Callsign / Emergency Alert Strip
		_draw_screen_box(236.0, 237.0, 358.0, 273.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 6.0)
		var b_al: Dictionary = _active_alert(t)
		if not str(b_al["msg"]).is_empty() and bool(b_al["flash"]):
			draw_string(font, Vector2(238.0, 260.0), str(b_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 118, 12, b_al["col"] as Color)
		else:
			draw_string(font, Vector2(238.0, 260.0), owner_hud._ship_label.left(14), HORIZONTAL_ALIGNMENT_CENTER, 118, 10, b_acc)

		# S09, S11, S12, S13 Outer Mini-Pads: live status LEDs
		_draw_screen_box(27.0, 415.0, 98.0, 486.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, hull_col, 6.0)
		draw_string(font, Vector2(29.0, 455.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 67, 11, hull_col)
		_draw_screen_box(19.0, 223.0, 142.0, 251.0, Color(0.012, 0.026, 0.042, 1.0), b_dim, b_acc, 4.0)
		_draw_seg_hbar(25.0, 230.0, 111.0, 14.0, 8, owner_hud._shield_f, shd_col, GRID_COL)
		draw_rect(Rect2(436.0, 310.0, 57.0, 57.0), RED_HI if owner_hud._lock_progress >= 1.0 else (AMBER_HI if owner_hud._lock_progress > 0.02 else Color(0.06, 0.18, 0.24)), true)
		draw_rect(Rect2(362.0, 310.0, 56.0, 57.0), CYAN_HI if owner_hud._boosting else Color(0.06, 0.20, 0.14), true)

	# =========================================================================
	# NATIVE 7: laat_native (laat.glb) - Republic LAAT/i Gunship 8-display atlas
	# Matches Episode II / Battlefront II tandem cockpit:
	#   - 3 rear-pilot recessed Republic MFDs (Abilities, Vitals+LAAT wireframe, Radar)
	#   - 3 forward coaming crimson/amber analog circular dials (Speed, Weapon Heat, Shield)
	#   - Cantilevered tilted green/amber status pod + lower-left sill indicator keypad
	# =========================================================================
	func _draw_laat_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var rep_amb := Color(1.0, 0.62, 0.22, 1.0)
		var rep_red := Color(1.0, 0.24, 0.16, 1.0)
		var rep_grn := Color(0.28, 0.96, 0.46, 1.0)
		var rep_dim := Color(0.56, 0.26, 0.12, 0.90)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, Color(0.016, 0.012, 0.010, 1.0), Color(0.14, 0.06, 0.03, 0.16))

		# 1. S_ABILITIES (8..248, 8..244): Left Rear Tactical MFD - Special Abilities & Cooldowns + Weapons
		_draw_screen_box(10.0, 10.0, 246.0, 242.0, Color(0.022, 0.018, 0.016, 1.0), rep_dim, rep_amb, 10.0, 26.0)
		draw_string(font, Vector2(18.0, 28.0), "REPUBLIC SYSTEMS", HORIZONTAL_ALIGNMENT_LEFT, 150, 11, rep_amb)
		draw_string(font, Vector2(170.0, 28.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_RIGHT, 68, 11, rep_grn)
		_draw_ability_rows(18.0, 36.0, 220.0, 146.0, font, 12, 11, true)
		draw_line(Vector2(18.0, 188.0), Vector2(238.0, 188.0), rep_dim, 1.2)
		draw_string(font, Vector2(18.0, 205.0), "LASER HEAT", HORIZONTAL_ALIGNMENT_LEFT, 110, 10, rep_amb)
		draw_string(font, Vector2(140.0, 205.0), "OVERHEAT!" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 98, 11, heat_col)
		_draw_seg_hbar(18.0, 212.0, 220.0, 18.0, 12, owner_hud._heat_f, heat_col, Color(0.16, 0.08, 0.06, 0.85))

		# 2. S_VITALS (260..504, 8..244): Center-Left Rear MFD - Health / Shield + LAAT/i Wireframe
		_draw_screen_box(262.0, 10.0, 502.0, 242.0, Color(0.016, 0.024, 0.032, 1.0), Color(0.14, 0.42, 0.56, 0.85), CYAN_HI, 10.0, 26.0)
		draw_string(font, Vector2(270.0, 28.0), "LAAT/i GUNSHIP", HORIZONTAL_ALIGNMENT_LEFT, 140, 11, rep_amb)
		draw_string(font, Vector2(416.0, 28.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 78, 11, shd_col)
		var lc := Vector2(382.0, 112.0)
		_draw_seg_shield_ring(lc, 62.0, 58.0, owner_hud._shield_f, shd_col, Color(0.08, 0.22, 0.30, 0.52), 5.5)
		_draw_wireframe_silhouette(lc, 0.96, 0.94, hull_col, rep_amb, "laat")
		draw_string(font, Vector2(270.0, 188.0), "SHIELD", HORIZONTAL_ALIGNMENT_LEFT, 72, 10, shd_col)
		_draw_seg_hbar(326.0, 177.0, 168.0, 13.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		draw_string(font, Vector2(270.0, 210.0), "HULL", HORIZONTAL_ALIGNMENT_LEFT, 72, 10, hull_col)
		_draw_seg_hbar(326.0, 199.0, 168.0, 13.0, 10, owner_hud._hull_f, hull_col, GRID_COL)
		draw_string(font, Vector2(270.0, 232.0), "HUL %3d%%  |  SPD %3d%%" % [hul_pct, spd_pct], HORIZONTAL_ALIGNMENT_CENTER, 224, 11, WHITE_HI)

		# 3. S_RADAR (8..200, 260..448): Center-Right Rear Tactical Scope
		_draw_screen_box(10.0, 262.0, 198.0, 446.0, Color(0.010, 0.024, 0.022, 1.0), Color(0.14, 0.48, 0.28, 0.88), rep_grn, 8.0)
		_draw_radar_scope(Vector2(104.0, 344.0), 68.0, 66.0, rep_grn, rep_grn)
		draw_string(font, Vector2(18.0, 434.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 82, 12, rep_red if owner_hud._enemy_count > 0 else rep_grn)
		var alt_s: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "SURFACE"
		draw_string(font, Vector2(96.0, 434.0), alt_s.left(10), HORIZONTAL_ALIGNMENT_RIGHT, 94, 11, rep_amb)

		# 4. Forward Sloped Coaming 3 Iconic Crimson/Amber Analog Republic Dials (matching reference photo!)
		_draw_analog_dial_val(Vector2(259.0, 305.0), 42.0, owner_hud._speed_f, rep_amb if not owner_hud._boosting else WHITE_HI, "THR", "%d%%" % spd_pct, font, rep_red)
		_draw_analog_dial_val(Vector2(359.0, 305.0), 42.0, owner_hud._heat_f, rep_red if owner_hud._heat_f > 0.55 else rep_amb, "WPN", "%d%%" % heat_pct, font, rep_red)
		_draw_analog_dial_val(Vector2(459.0, 305.0), 42.0, owner_hud._shield_f, rep_amb if owner_hud._shield_f > 0.25 else rep_red, "SHD", "%d%%" % shd_pct, font, rep_red)

		# 5. S_POD_MFD (214..382, 364..500): Cantilevered Tilted Green/Amber Status Pod (exact reference photo signature!)
		_draw_screen_box(216.0, 366.0, 380.0, 498.0, Color(0.014, 0.022, 0.014, 1.0), Color(0.18, 0.52, 0.22, 0.92), rep_grn, 7.0)
		draw_string(font, Vector2(224.0, 386.0), "THR %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 90, 12, rep_amb)
		draw_string(font, Vector2(310.0, 386.0), "BST" if owner_hud._boosting else "NOM", HORIZONTAL_ALIGNMENT_RIGHT, 62, 11, rep_red if owner_hud._boosting else rep_grn)
		_draw_seg_hbar(224.0, 394.0, 148.0, 16.0, 8, owner_hud._speed_f, rep_grn, Color(0.06, 0.16, 0.08, 0.85))
		_draw_seg_hbar(224.0, 416.0, 148.0, 14.0, 8, owner_hud._shield_f, rep_amb, Color(0.16, 0.10, 0.04, 0.85))
		_draw_seg_hbar(224.0, 436.0, 148.0, 14.0, 8, owner_hud._hull_f, rep_grn if owner_hud._hull_f > 0.35 else rep_red, Color(0.08, 0.14, 0.08, 0.85))
		var pod_msg: String = amsg if not amsg.is_empty() else ("LOCKED" if owner_hud._lock_progress >= 1.0 else "ALL SYS GO")
		var pod_col: Color = alert["col"] if not amsg.is_empty() else (rep_red if owner_hud._lock_progress >= 1.0 else rep_grn)
		draw_string(font, Vector2(222.0, 474.0), pod_msg, HORIZONTAL_ALIGNMENT_CENTER, 152, 13, pod_col)
		for li in range(5):
			var lx: float = 232.0 + float(li) * 28.0
			var lcol: Color = rep_grn if li < 3 else (rep_amb if li == 3 else (rep_red if owner_hud._enemy_count > 0 else rep_grn))
			draw_rect(Rect2(lx, 482.0, 18.0, 9.0), lcol, true)

		# 6. S_SILL_PAD (396..504, 364..500): Lower-Left Foreground Sill Illuminated Switch Matrix
		_draw_screen_box(398.0, 366.0, 502.0, 498.0, Color(0.018, 0.022, 0.028, 1.0), Color(0.28, 0.38, 0.48, 0.85), CYAN_HI, 6.0)
		var pad_cols: Array[Color] = [
			CYAN_HI if owner_hud._shield_f > 0.25 else rep_red,
			rep_grn if owner_hud._hull_f > 0.35 else rep_amb,
			rep_amb if owner_hud._cds[0] <= 0.05 else Color(0.28, 0.16, 0.08, 0.8),
			rep_grn if owner_hud._cds[1] <= 0.05 else Color(0.10, 0.22, 0.12, 0.8),
			CYAN_HI if owner_hud._cds[2] <= 0.05 else Color(0.10, 0.20, 0.28, 0.8),
			rep_red if owner_hud._overheated else rep_grn,
		]
		for pi in range(6):
			var px_b: float = 408.0 + float(pi % 2) * 44.0
			var py_b: float = 378.0 + float(pi / 2) * 38.0
			draw_rect(Rect2(px_b, py_b, 38.0, 28.0), pad_cols[pi], true)
			draw_rect(Rect2(px_b, py_b, 38.0, 28.0), WHITE_HI, false, 1.2)

	# =========================================================================
	# CUSTOM 1: cloud_car (320x448 single tall vertical Bespin amber console)
	# =========================================================================
	func _draw_cloud_car_vertical(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var amb := Color(1.0, 0.72, 0.26, 1.0)
		var amb_dim := Color(0.62, 0.40, 0.12, 0.90)
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else amb
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(320.0, 448.0, Color(0.026, 0.018, 0.010, 1.0), Color(0.016, 0.010, 0.005, 1.0))
		_draw_chamfer_panel(4.0, 4.0, 312.0, 440.0, 16.0, Color(0.024, 0.016, 0.008, 0.98), amb_dim, amb)

		# TOP: SPEED % + Throttle Bar + Boost & Heat
		draw_string(font, Vector2(18.0, 32.0), "SPEED", HORIZONTAL_ALIGNMENT_LEFT, 90, 13, amb)
		draw_string(font, Vector2(110.0, 38.0), "%3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 192, 26, spd_col)
		_draw_seg_hbar(18.0, 48.0, 284.0, 18.0, 12, owner_hud._speed_f, spd_col, Color(0.16, 0.10, 0.04, 0.90))
		draw_string(font, Vector2(18.0, 86.0), "BST", HORIZONTAL_ALIGNMENT_LEFT, 48, 12, amb)
		_draw_seg_hbar(62.0, 74.0, 240.0, 12.0, 10, 1.0 if owner_hud._boosting else owner_hud._boost_f, WHITE_HI if owner_hud._boosting else GREEN_HI, Color(0.16, 0.10, 0.04, 0.90))
		draw_string(font, Vector2(18.0, 108.0), "WPN", HORIZONTAL_ALIGNMENT_LEFT, 48, 12, heat_col)
		_draw_seg_hbar(62.0, 96.0, 192.0, 12.0, 10, owner_hud._heat_f, heat_col, Color(0.16, 0.10, 0.04, 0.90))
		draw_string(font, Vector2(256.0, 108.0), "OVH" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 46, 11, heat_col)
		draw_line(Vector2(18.0, 120.0), Vector2(302.0, 120.0), amb_dim, 1.5)

		# MIDDLE: Health / Shield Ring + Cloud Car Silhouette + SHD/HUL % & Bars
		var cc := Vector2(160.0, 206.0)
		_draw_seg_shield_ring(cc, 68.0, 68.0, owner_hud._shield_f, shd_col, Color(0.14, 0.12, 0.08, 0.55), 6.0)
		_draw_wireframe_silhouette(cc, 0.92, 0.92, hull_col, amb, owner_hud._silhouette_type)
		draw_string(font, Vector2(18.0, 152.0), "SHD", HORIZONTAL_ALIGNMENT_LEFT, 68, 11, shd_col)
		draw_string(font, Vector2(18.0, 174.0), "%d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 74, 18, shd_col)
		draw_string(font, Vector2(228.0, 152.0), "HUL", HORIZONTAL_ALIGNMENT_RIGHT, 74, 11, hull_col)
		draw_string(font, Vector2(228.0, 174.0), "%d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 74, 18, hull_col)
		_draw_seg_hbar(18.0, 286.0, 284.0, 10.0, 12, owner_hud._shield_f, shd_col, Color(0.16, 0.10, 0.04, 0.90))
		_draw_seg_hbar(18.0, 302.0, 284.0, 10.0, 12, owner_hud._hull_f, hull_col, Color(0.16, 0.10, 0.04, 0.90))
		draw_line(Vector2(18.0, 322.0), Vector2(302.0, 322.0), amb_dim, 1.5)

		# BOTTOM: 3 Spezialfaehigkeiten & Laden
		draw_string(font, Vector2(18.0, 342.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 284, 12, amb)
		_draw_ability_tiles(16.0, 350.0, 288.0, 78.0, font, 14, 6.0)

	# =========================================================================
	# CUSTOM 2: v19 (512x352 single large tilted Republic CRT glass MFD)
	# =========================================================================
	func _draw_v19_console(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI
		var rep_ora := Color(1.0, 0.56, 0.24, 1.0)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 352.0, Color(0.014, 0.030, 0.048, 1.0), Color(0.008, 0.018, 0.030, 1.0))
		_draw_chamfer_panel(4.0, 4.0, 504.0, 344.0, 18.0, Color(0.012, 0.028, 0.046, 0.98), FRAME_DIM, CYAN_HI)

		# Left Column (x=18..154): Health / Shield + Vertical Bars
		_draw_screen_box(18.0, 18.0, 154.0, 334.0, Color(0.010, 0.024, 0.040, 1.0), FRAME_DIM, rep_ora, 9.0)
		draw_string(font, Vector2(24.0, 42.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 14, shd_col)
		draw_string(font, Vector2(24.0, 62.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 14, hull_col)
		_draw_seg_vbar(36.0, 74.0, 40.0, 224.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_vbar(96.0, 74.0, 40.0, 224.0, 10, owner_hud._hull_f, hull_col, GRID_COL)
		draw_string(font, Vector2(36.0, 320.0), "SHD", HORIZONTAL_ALIGNMENT_CENTER, 40, 11, shd_col)
		draw_string(font, Vector2(96.0, 320.0), "HUL", HORIZONTAL_ALIGNMENT_CENTER, 40, 11, hull_col)

		# Center Column (x=166..346): Delta Wireframe + Radar + 3 Spezialfaehigkeiten & Laden
		_draw_screen_box(166.0, 18.0, 346.0, 226.0, Color(0.010, 0.024, 0.040, 1.0), FRAME_DIM, CYAN_HI, 10.0, 24.0)
		draw_string(font, Vector2(174.0, 38.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_CENTER, 164, 12, WHITE_HI)
		_draw_radar_scope(Vector2(256.0, 128.0), 74.0, 74.0, CYAN_HI)
		_draw_screen_box(166.0, 236.0, 346.0, 334.0, Color(0.010, 0.024, 0.040, 1.0), FRAME_DIM, CYAN_HI, 8.0)
		draw_string(font, Vector2(174.0, 254.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 164, 11, CYAN_HI)
		_draw_ability_tiles(172.0, 260.0, 168.0, 68.0, font, 12, 4.0)

		# Right Column (x=358..494): SPEED % + Throttle Bar + Boost + Weapon Heat + Fire-Link
		_draw_screen_box(358.0, 18.0, 494.0, 334.0, Color(0.010, 0.024, 0.040, 1.0), FRAME_DIM, GREEN_HI, 9.0)
		draw_string(font, Vector2(364.0, 40.0), "SPEED", HORIZONTAL_ALIGNMENT_CENTER, 124, 12, CYAN_HI)
		draw_string(font, Vector2(364.0, 64.0), "%d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 22, spd_col)
		_draw_seg_vbar(376.0, 74.0, 32.0, 164.0, 10, owner_hud._speed_f, spd_col, GRID_COL, GREEN_HI)
		_draw_seg_vbar(424.0, 74.0, 24.0, 164.0, 10, 1.0 if owner_hud._boosting else owner_hud._boost_f, WHITE_HI if owner_hud._boosting else GREEN_HI, GRID_COL)
		_draw_seg_vbar(460.0, 74.0, 22.0, 164.0, 10, owner_hud._heat_f, heat_col, GRID_COL, RED_HI)
		draw_string(font, Vector2(372.0, 256.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 40, 10, spd_col)
		draw_string(font, Vector2(416.0, 256.0), "BST", HORIZONTAL_ALIGNMENT_CENTER, 40, 10, GREEN_HI)
		draw_string(font, Vector2(456.0, 256.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 32, 10, heat_col)
		draw_rect(Rect2(370.0, 270.0, 112.0, 24.0), Color(0.18, 0.12, 0.04, 0.92), true)
		draw_rect(Rect2(370.0, 270.0, 112.0, 24.0), AMBER_HI, false, 1.5)
		draw_string(font, Vector2(370.0, 287.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 112, 13, AMBER_HI)
		draw_string(font, Vector2(364.0, 318.0), "OVHT!" if owner_hud._overheated else "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 12, heat_col)

	# =========================================================================
	# CUSTOM 3: 3-panel bespoke layouts (falcon, bwing, lambda, eta2, delta7, snowspeeder)
	# =========================================================================
	func _draw_custom_3panel(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var acc: Color = owner_hud._accent
		var acc_dim := Color(acc.r, acc.g, acc.b, 0.48)
		var glass_bg := Color(0.010, 0.024, 0.040, 0.92)
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = WHITE_HI if owner_hud._boosting else CYAN_HI

		# Aspect compensation per layout for visually circular rings
		var side_ax: float = 0.72
		var cen_ax: float = 0.58
		match owner_hud._layout_id:
			"falcon":
				side_ax = 102.0 / 142.0
				cen_ax = 88.0 / 152.0
			"bwing":
				side_ax = 86.0 / 122.0
				cen_ax = 86.0 / 142.0
			"eta2":
				side_ax = 95.0 / 132.0
				cen_ax = 92.0 / 162.0
			"delta7":
				side_ax = 78.0 / 108.0
				cen_ax = 76.0 / 128.0
			"snowspeeder":
				side_ax = 165.0 / 245.0
				cen_ax = 165.0 / 270.0
			_:
				side_ax = 105.0 / 165.0
				cen_ax = 105.0 / 195.0

		# ==================== ZONE 0: HEALTH / SHIELD (x = 0..256) ====================
		_draw_chamfer_panel(4.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		draw_rect(Rect2(24.0, 14.0, 3.5, 22.0), acc, true)
		draw_string(font, Vector2(33.0, 31.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_LEFT, 200, 12, WHITE_HI)
		draw_line(Vector2(22.0, 40.0), Vector2(234.0, 40.0), acc_dim, 1.2)

		var lc := Vector2(128.0, 118.0)
		var sh_ry: float = 64.0
		var sh_rx: float = sh_ry * side_ax
		_draw_ellipse_arc(lc, sh_rx * 0.88, sh_ry * 0.88, 0.0, TAU, 28, Color(acc.r, acc.g, acc.b, 0.26), 1.2)
		_draw_seg_shield_ring(lc, sh_rx, sh_ry, owner_hud._shield_f, shd_col, Color(0.08, 0.24, 0.34, 0.45), 5.6)
		_draw_wireframe_silhouette(lc, 1.02 * side_ax, 1.02, hull_col, acc, owner_hud._silhouette_type)

		var shd_p: int = roundi(owner_hud._shield_f * 100.0)
		var hul_p: int = roundi(owner_hud._hull_f * 100.0)
		draw_string(font, Vector2(14.0, 108.0), "SHD", HORIZONTAL_ALIGNMENT_LEFT, 60, 11, CYAN_MID)
		draw_string(font, Vector2(14.0, 128.0), "%d%%" % shd_p, HORIZONTAL_ALIGNMENT_LEFT, 68, 16, shd_col)
		draw_string(font, Vector2(178.0, 108.0), "HUL", HORIZONTAL_ALIGNMENT_RIGHT, 64, 11, Color(0.62, 0.82, 0.74))
		draw_string(font, Vector2(174.0, 128.0), "%d%%" % hul_p, HORIZONTAL_ALIGNMENT_RIGHT, 68, 16, hull_col)

		draw_string(font, Vector2(22.0, 200.0), "SHIELD", HORIZONTAL_ALIGNMENT_LEFT, 70, 10, shd_col)
		draw_string(font, Vector2(22.0, 224.0), "HULL", HORIZONTAL_ALIGNMENT_LEFT, 70, 10, hull_col)
		_draw_seg_hbar(78.0, 191.0, 156.0, 10.0, 10, owner_hud._shield_f, shd_col, GRID_COL)
		_draw_seg_hbar(78.0, 215.0, 156.0, 10.0, 10, owner_hud._hull_f, hull_col, GRID_COL)

		# ==================== ZONE 1: ABILITIES + RADAR (x = 256..512) ====================
		_draw_chamfer_panel(260.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		var rad_ry: float = 68.0
		var rad_rx: float = rad_ry * cen_ax
		_draw_radar_scope(Vector2(384.0, 92.0), rad_rx, rad_ry, acc)

		draw_string(font, Vector2(268.0, 46.0), "LINK", HORIZONTAL_ALIGNMENT_CENTER, 62, 10, acc)
		draw_rect(Rect2(270.0, 54.0, 58.0, 26.0), Color(0.18, 0.12, 0.04, 0.90), true)
		draw_rect(Rect2(270.0, 54.0, 58.0, 26.0), AMBER_HI, false, 1.6)
		draw_string(font, Vector2(270.0, 72.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 58, 12, AMBER_HI)
		draw_string(font, Vector2(268.0, 114.0), "TGT", HORIZONTAL_ALIGNMENT_CENTER, 62, 9, CYAN_MID)
		draw_string(font, Vector2(268.0, 132.0), "%02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 62, 14, RED_HI if owner_hud._enemy_count > 0 else GREEN_HI)

		var c_al: Dictionary = _active_alert(t)
		if not str(c_al["msg"]).is_empty() and bool(c_al["flash"]):
			draw_rect(Rect2(436.0, 68.0, 66.0, 28.0), Color(0.22, 0.04, 0.04, 0.92), true)
			draw_rect(Rect2(436.0, 68.0, 66.0, 28.0), c_al["col"] as Color, false, 1.6)
			draw_string(font, Vector2(436.0, 86.0), str(c_al["msg"]).left(8), HORIZONTAL_ALIGNMENT_CENTER, 66, 10, WHITE_HI)
		else:
			draw_string(font, Vector2(438.0, 58.0), "RNG", HORIZONTAL_ALIGNMENT_CENTER, 62, 9, acc)
			draw_string(font, Vector2(438.0, 76.0), "1.5K", HORIZONTAL_ALIGNMENT_CENTER, 62, 12, WHITE_HI)

		_draw_ability_tiles(270.0, 174.0, 228.0, 66.0, font, 14, 5.0)

		# ==================== ZONE 2: SPEED / BOOST / HEAT (x = 512..768) ====================
		_draw_chamfer_panel(516.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		var tc := Vector2(582.0, 72.0)
		var l_ry: float = 42.0
		var l_rx: float = l_ry * side_ax
		_draw_ellipse_arc(tc, l_rx, l_ry, 0.0, TAU, 28, acc_dim, 1.4)
		var lcol: Color = RED_HI if owner_hud._lock_progress >= 1.0 else (AMBER_HI if owner_hud._lock_progress > 0.02 else acc)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(tc, l_rx * 0.84, l_ry * 0.84, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, lcol, 3.0)
			var ltxt: String = "LOCK" if owner_hud._lock_progress >= 1.0 else "%d%%" % roundi(owner_hud._lock_progress * 100.0)
			draw_string(font, Vector2(tc.x - 36.0, tc.y + 5.0), ltxt, HORIZONTAL_ALIGNMENT_CENTER, 72, 13, lcol)
		else:
			_draw_ellipse_arc(tc, l_rx * 0.36, l_ry * 0.36, 0.0, TAU, 16, AMBER_HI, 1.3)
			draw_string(font, Vector2(tc.x - 36.0, tc.y + 4.0), "SCAN", HORIZONTAL_ALIGNMENT_CENTER, 72, 11, CYAN_MID)

		draw_rect(Rect2(636.0, 20.0, 114.0, 98.0), Color(0.01, 0.04, 0.07, 0.86), true)
		draw_rect(Rect2(636.0, 20.0, 114.0, 98.0), acc_dim, false, 1.3)
		draw_string(font, Vector2(644.0, 38.0), "SPEED", HORIZONTAL_ALIGNMENT_LEFT, 98, 11, acc)
		draw_string(font, Vector2(644.0, 68.0), "%3d%%" % roundi(owner_hud._speed_f * 100.0), HORIZONTAL_ALIGNMENT_LEFT, 98, 22, spd_col)
		draw_line(Vector2(644.0, 76.0), Vector2(742.0, 76.0), acc_dim, 1.0)
		draw_string(font, Vector2(644.0, 93.0), "ALTITUDE", HORIZONTAL_ALIGNMENT_LEFT, 98, 9, acc)
		var alt_s: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(644.0, 111.0), alt_s.left(12), HORIZONTAL_ALIGNMENT_LEFT, 98, 12, CYAN_HI)

		_draw_holo_bar(530.0, 134.0, 218.0, 26.0, "SPD", owner_hud._speed_f, spd_col, "%d%%" % roundi(owner_hud._speed_f * 100.0), font)
		var bst_lbl: String = "ACT" if owner_hud._boosting else ("%d%%" % roundi(owner_hud._boost_f * 100.0))
		var bst_col: Color = WHITE_HI if owner_hud._boosting else (GREEN_HI if owner_hud._boost_f >= 0.99 else AMBER_HI)
		_draw_holo_bar(530.0, 169.0, 218.0, 26.0, "BST", 1.0 if owner_hud._boosting else owner_hud._boost_f, bst_col, bst_lbl, font)
		var wpn_lbl: String = "OVHT" if owner_hud._overheated else ("%d%%" % roundi(owner_hud._heat_f * 100.0))
		_draw_holo_bar(530.0, 204.0, 218.0, 26.0, "WPN", owner_hud._heat_f, heat_col, wpn_lbl, font)

	func _draw_holo_bar(x0: float, y0: float, w: float, h: float, tag: String, frac: float, col: Color, val_txt: String, font: Font) -> void:
		draw_string(font, Vector2(x0, y0 + 18.0), tag, HORIZONTAL_ALIGNMENT_LEFT, 36, 12, WHITE_HI)
		var bx0: float = x0 + 38.0
		var bw: float = w - 88.0
		_draw_seg_hbar(bx0, y0 + 4.0, bw, h - 8.0, 10, frac, col, GRID_COL)
		draw_string(font, Vector2(bx0 + bw + 4.0, y0 + 18.0), val_txt, HORIZONTAL_ALIGNMENT_RIGHT, 46, 11, col)
