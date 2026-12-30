class_name BespinCityDirector
extends Node3D

# ==============================================================================
# Bespin Cloud City Megacity Director & Urban Layout Architect (Omega Squadrons)
# Builds a 4,600m diameter Cloud City metropolis (2,640m urban concourse disc)
# using 1:1 meter-scale AAA GLB kits, GPU MultiMesh batching, lightweight hero
# physics colliders, living ambient Cloud Car / shuttle traffic, and a distant
# atmospheric skybox megacity variant for bespin_day.
# ==============================================================================

const CITY_DIAMETER_M: float = 4600.0
const SAUCER_RADIUS_M: float = 2300.0
const URBAN_CONCOURSE_RADIUS_M: float = 1320.0
const URBAN_EDGE_MARGIN_M: float = 26.0
const PALACE_CLEAR_RADIUS_M: float = 215.0

# Boulevard corridor half-widths (160m cardinal N-S / E-W, 125m diagonals)
const BOULEVARD_CARDINAL_HALF_W: float = 80.0
const BOULEVARD_DIAGONAL_HALF_W: float = 62.5
const INV_SQRT2: float = 0.7071067811865475

# Minimum horizontal clearances between placed urban structures
const TOWER_TOWER_MIN_GAP_M: float = 14.0
const TOWER_URBAN_MIN_GAP_M: float = 8.0
const URBAN_MIN_GAP_M: float = 4.0

# Generous MultiMesh frustum bounds covering entire 4,600m saucer + 2,850m stalk
const MEGACITY_MULTIMESH_AABB: AABB = AABB(
	Vector3(-2600.0, -3200.0, -2600.0),
	Vector3(5200.0, 3900.0, 5200.0)
)

# 1:1 meter-scale AAA Bespin architectural GLB kits (Blender Z=0 -> Godot Y=0)
const GLB_SAUCER_HULL: String = "res://assets/env/bespin_saucer_hull_aaa.glb"
const GLB_ADMIN_PALACE: String = "res://assets/env/bespin_admin_palace_aaa.glb"
const GLB_PLAZA_GARDENS: String = "res://assets/env/bespin_plaza_gardens_aaa.glb"
const GLB_TOWER_A: String = "res://assets/env/bespin_tower_a_aaa.glb"
const GLB_TOWER_B: String = "res://assets/env/bespin_tower_b_aaa.glb"
const GLB_TOWER_C: String = "res://assets/env/bespin_tower_c_aaa.glb"
const GLB_TOWER_D: String = "res://assets/env/bespin_tower_d_aaa.glb"
const GLB_CIVIC_DOME: String = "res://assets/env/bespin_civic_dome_aaa.glb"
const GLB_TWIN_PAVILION: String = "res://assets/env/bespin_twin_pavilion_aaa.glb"
const GLB_MIDRISE_BLOCK: String = "res://assets/env/bespin_midrise_block_aaa.glb"
const GLB_PLATFORM_327: String = "res://assets/env/bespin_platform327_aaa.glb"
const GLB_SKYBRIDGE: String = "res://assets/env/bespin_skybridge_aaa.glb"
const GLB_DOCKING_BAY: String = "res://assets/env/bespin_docking_bay_aaa.glb"
const GLB_TIBANNA_SPIRE: String = "res://assets/env/bespin_tibanna_spire_aaa.glb"
const GLB_PROMENADE_ARCH: String = "res://assets/env/bespin_promenade_arch_aaa.glb"

# Ambient traffic & parked landing-pad craft GLBs
const GLB_CLOUD_CAR: String = "res://assets/fotg/cloud_car.glb"
const GLB_GR75: String = "res://assets/fotg/gr75.glb"
const GLB_LAMBDA: String = "res://assets/fotg/lambda.glb"
const GLB_FALCON: String = "res://assets/og/falcon_aaa.glb"

# Emission lighting targets
const SUNSET_WINDOW_ENERGY: float = 4.6
const DAY_WINDOW_ENERGY: float = 2.0

# Rim platform layout (Platform 327 at 0 deg / +Z facing approaching player)
const RIM_PLATFORM_RADIUS_M: float = 1380.0
const PROMENADE_ARCH_RADIUS_M: float = 620.0

# Runtime references and state
var _city_root: Node3D = null
var _placed_circles: Array[Dictionary] = []
var _plaza_rects: Array[Dictionary] = []
var _traffic_agents: Array[Dictionary] = []
var _traffic_time: float = 0.0

# Summary metrics for selftests & telemetry
var _summary_building_count: int = 0
var _summary_tower_count: int = 0
var _summary_skybridge_count: int = 0
var _summary_platform_count: int = 0
var _summary_traffic_count: int = 0


func _process(delta: float) -> void:
	if _traffic_agents.is_empty():
		return
	if _city_root == null or not is_instance_valid(_city_root):
		_traffic_agents.clear()
		return
	_traffic_time += minf(delta, 0.05)
	_update_ambient_traffic(_traffic_time)


# ==============================================================================
# PUBLIC API 1: Hero Playable Cloud City Megacity
# ==============================================================================
func setup_hero_megacity(
	surface_root: Node3D,
	city_origin: Vector3,
	is_sunset: bool,
	is_mobile: bool
) -> Dictionary:
	_reset_city_state()

	var city_root := Node3D.new()
	city_root.name = "BespinCloudCityMegacity"
	city_root.position = city_origin
	if surface_root != null:
		surface_root.add_child(city_root)
	_city_root = city_root

	var rng := RandomNumberGenerator.new()
	rng.seed = 3271980

	# 1. Colossal 4,600m Saucer Hull + Stalk + Concourse Deck (Y = 0.0)
	var saucer_node := _instantiate_1to1_glb(GLB_SAUCER_HULL)
	if saucer_node != null:
		saucer_node.name = "SaucerHullMegastructure"
		saucer_node.transform = Transform3D.IDENTITY
		_apply_lighting_polish_to_node(saucer_node, is_sunset, false)
		city_root.add_child(saucer_node)
		CollisionBaker.attach_mesh_colliders(saucer_node, 2, false, 6.0)

	# 2. Central 385m Administrator's Palace Spire at (0, 0, 0)
	var palace_node := _instantiate_1to1_glb(GLB_ADMIN_PALACE)
	if palace_node != null:
		palace_node.name = "AdministratorsPalace"
		palace_node.transform = Transform3D.IDENTITY
		_apply_lighting_polish_to_node(palace_node, is_sunset, false)
		city_root.add_child(palace_node)
		CollisionBaker.attach_mesh_colliders(palace_node, 2, false, 4.0)
		_summary_building_count += 1
	_add_palace_lights(city_root, is_sunset, is_mobile)

	# 3. Inner Grand Plaza Collar (8 terraced Battlefront plaza tiles, R = 325..446m)
	var plaza_transforms: Array[Transform3D] = _plan_inner_plaza_collar()
	var plaza_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"GrandPlazaGardensMultiMesh",
		GLB_PLAZA_GARDENS,
		plaza_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += plaza_count

	# 4. 4 Monumental Promenade Triumphal Arches spanning Cardinal Boulevards at R = 620m
	var arch_transforms: Array[Transform3D] = _plan_promenade_arches()
	var arch_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"PromenadeArchesMultiMesh",
		GLB_PROMENADE_ARCH,
		arch_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += arch_count
	if arch_count > 0:
		_build_promenade_arch_colliders(city_root, arch_transforms)

	# 5. 6 Cantilevered Rim Landing Platforms (including Hero Platform 327 at +Z)
	_spawn_rim_landing_platforms(city_root, is_sunset, is_mobile)

	# 6. 14 Monumental Fly-Through Arched Skybridges over Boulevards & Diagonal Avenues
	# Plus 28 dedicated anchor towers seated directly at both ends of every skybridge (ZERO floating ends!)
	var bridge_entries: Array[Dictionary] = _plan_skybridges()
	var bridge_transforms: Array[Transform3D] = []
	var bridge_anchor_a: Array[Transform3D] = []
	var bridge_anchor_b: Array[Transform3D] = []
	for bi_idx in range(bridge_entries.size()):
		var b_entry: Dictionary = bridge_entries[bi_idx]
		var b_xform: Transform3D = b_entry["transform"]
		bridge_transforms.append(b_xform)
		var b_sc: float = float(b_entry["scale"])
		var b_rot: float = float(b_entry["rot_y"])
		for side_s in [-1.0, 1.0]:
			var end_local := Vector3(side_s * 102.0 * b_sc, 0.0, 0.0)
			var end_w: Vector3 = b_xform * end_local
			var end_pos := Vector3(end_w.x, 0.0, end_w.z)
			if end_pos.length() > (URBAN_CONCOURSE_RADIUS_M - URBAN_EDGE_MARGIN_M - 48.0):
				continue
			var a_sy: float = clampf((float((b_entry["pos"] as Vector3).y) + 92.0) / 215.0, 0.88, 1.24)
			var a_xf: Transform3D = _make_transform(end_pos, b_rot, Vector3(0.96, a_sy, 0.96))
			if (bi_idx % 2) == 0:
				bridge_anchor_b.append(a_xf)
			else:
				bridge_anchor_a.append(a_xf)
			_register_placed(end_pos.x, end_pos.z, 48.0, true)
	var bridge_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"SkybridgesMultiMesh",
		GLB_SKYBRIDGE,
		bridge_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_skybridge_count = bridge_count
	_summary_building_count += bridge_count

	# 7. 8 Boulevard-Gateway Civic Domes framing the 4 Grand Boulevard entrances
	var civic_dome_transforms: Array[Transform3D] = _plan_boulevard_gateway_domes()

	# 8. 8 Outer Industrial Rim Tibanna Gas Processing Spires (R = 920..1180m)
	var tibanna_entries: Array[Dictionary] = _plan_tibanna_spires(rng)
	var tibanna_transforms: Array[Transform3D] = []
	for t_entry in tibanna_entries:
		var t_xform: Transform3D = t_entry["transform"]
		tibanna_transforms.append(t_xform)
	var tibanna_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"TibannaSpiresMultiMesh",
		GLB_TIBANNA_SPIRE,
		tibanna_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += tibanna_count

	# 9. 12 Sunken Circular Starport Docking Bays across the 8 octants
	var docking_target: int = 8 if is_mobile else 12
	var docking_transforms: Array[Transform3D] = _plan_docking_bays(rng, docking_target)
	var docking_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"DockingBaysMultiMesh",
		GLB_DOCKING_BAY,
		docking_transforms,
		is_sunset,
		false
	)
	_summary_building_count += docking_count

	# 10. Skyscraper Skyline Crown (108 desktop / 48 mobile across Tower A..D)
	var tower_target: int = 48 if is_mobile else 108
	var tower_plan: Dictionary = _plan_skyscraper_crown(rng, tower_target)
	var tower_batches: Dictionary = tower_plan["batches"]
	var tower_records: Array = tower_plan["records"]
	var arr_a_anc: Array = tower_batches["A"]
	for axf in bridge_anchor_a:
		arr_a_anc.append(axf)
	var arr_b_anc: Array = tower_batches["B"]
	for bxf in bridge_anchor_b:
		arr_b_anc.append(bxf)

	var tower_specs: Array[Dictionary] = [
		{"key": "A", "name": "SkyscrapersTowerAMultiMesh", "path": GLB_TOWER_A},
		{"key": "B", "name": "SkyscrapersTowerBMultiMesh", "path": GLB_TOWER_B},
		{"key": "C", "name": "SkyscrapersTowerCMultiMesh", "path": GLB_TOWER_C},
		{"key": "D", "name": "SkyscrapersTowerDMultiMesh", "path": GLB_TOWER_D},
	]
	for spec in tower_specs:
		var t_key: String = str(spec["key"])
		var t_name: String = str(spec["name"])
		var t_path: String = str(spec["path"])
		var xforms_raw: Array = tower_batches.get(t_key, [])
		var xforms: Array[Transform3D] = []
		for xf in xforms_raw:
			xforms.append(xf as Transform3D)
		var spawned: int = _spawn_multimesh_kit(
			city_root,
			surface_root,
			t_name,
			t_path,
			xforms,
			is_sunset,
			not is_mobile
		)
		_summary_tower_count += spawned
		_summary_building_count += spawned

	# 11. Twin-Drum Pavilion Atrium Complexes (48 desktop / 22 mobile)
	var pavilion_target: int = 22 if is_mobile else 48
	var pavilion_transforms: Array[Transform3D] = _plan_twin_pavilions(rng, pavilion_target)
	var pavilion_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"TwinPavilionsMultiMesh",
		GLB_TWIN_PAVILION,
		pavilion_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += pavilion_count

	# 12. Dense Mid-Rise Urban Fabric Blocks (156 desktop = 1,092 sub-buildings / 64 mobile)
	var midrise_target: int = 64 if is_mobile else 156
	var midrise_transforms: Array[Transform3D] = _plan_midrise_blocks(rng, midrise_target)
	var midrise_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"MidriseBlocksMultiMesh",
		GLB_MIDRISE_BLOCK,
		midrise_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += midrise_count

	# 13. Urban Fabric Civic Domes (40 desktop / 16 mobile, plus 8 boulevard domes)
	var urban_dome_target: int = 16 if is_mobile else 40
	var extra_domes: Array[Transform3D] = _plan_urban_civic_domes(rng, urban_dome_target)
	for d_xf in extra_domes:
		civic_dome_transforms.append(d_xf)
	var dome_count: int = _spawn_multimesh_kit(
		city_root,
		surface_root,
		"CivicDomesMultiMesh",
		GLB_CIVIC_DOME,
		civic_dome_transforms,
		is_sunset,
		not is_mobile
	)
	_summary_building_count += dome_count

	# 14. Lightweight Physics Colliders for ~44 tallest inner towers, spires & bridges
	var max_tower_colliders: int = 28 if is_mobile else 44
	var active_bridges: Array[Dictionary] = []
	if bridge_count > 0:
		active_bridges = bridge_entries
	_build_hero_skyline_colliders(
		city_root,
		tower_records,
		max_tower_colliders,
		tibanna_entries,
		active_bridges
	)

	# 15. Living Ambient Cloud City Traffic (Cloud Cars + Ugnaught Cargo Shuttles)
	_spawn_ambient_traffic(city_root, is_mobile)

	return {
		"root": city_root,
		"city_origin": city_origin,
		"palace_world_pos": city_origin + Vector3(0.0, 385.0, 0.0),
		"platform_327_world_pos": city_origin + Vector3(0.0, 0.0, RIM_PLATFORM_RADIUS_M),
		"building_count": _summary_building_count,
		"tower_count": _summary_tower_count,
		"skybridge_count": _summary_skybridge_count,
		"platform_count": _summary_platform_count,
		"traffic_count": _summary_traffic_count,
		"diameter_m": CITY_DIAMETER_M,
	}


# ==============================================================================
# PUBLIC API 2: Distant Atmospheric Skybox Megacity (bespin_day)
# ==============================================================================
func setup_skybox_megacity(
	surface_root: Node3D,
	city_pos: Vector3,
	scale_factor: float,
	atmo_col: Color,
	haze_strength: float,
	desat: float,
	brightness_mul: float
) -> Node3D:
	var sky_root := Node3D.new()
	sky_root.name = "SkyboxCloudCity"
	sky_root.position = city_pos
	sky_root.scale = Vector3.ONE * maxf(scale_factor, 0.01)
	if surface_root != null:
		surface_root.add_child(sky_root)

	# 1. Saucer Hull megastructure tinted with distant atmospheric haze
	var saucer_node := _instantiate_1to1_glb(GLB_SAUCER_HULL)
	if saucer_node != null:
		saucer_node.name = "SkyboxSaucerHull"
		saucer_node.transform = Transform3D.IDENTITY
		_apply_atmo_material_to_node(saucer_node, atmo_col, haze_strength, desat, brightness_mul)
		sky_root.add_child(saucer_node)

	# 2. Central Administrator's Palace spire tinted with atmospheric haze
	var palace_node := _instantiate_1to1_glb(GLB_ADMIN_PALACE)
	if palace_node != null:
		palace_node.name = "SkyboxAdminPalace"
		palace_node.transform = Transform3D.IDENTITY
		_apply_atmo_material_to_node(palace_node, atmo_col, haze_strength, desat, brightness_mul)
		sky_root.add_child(palace_node)

	# 3. Lightweight 45-tower MultiMesh silhouette crown against the azure Bespin sky
	var rng := RandomNumberGenerator.new()
	rng.seed = 19800521

	var available_kits: Array[Dictionary] = []
	var candidate_kits: Array[Dictionary] = [
		{"key": "A", "name": "SkyboxTowerAMultiMesh", "path": GLB_TOWER_A, "min_y": 0.90, "max_y": 1.28},
		{"key": "B", "name": "SkyboxTowerBMultiMesh", "path": GLB_TOWER_B, "min_y": 0.90, "max_y": 1.22},
		{"key": "C", "name": "SkyboxTowerCMultiMesh", "path": GLB_TOWER_C, "min_y": 0.88, "max_y": 1.18},
		{"key": "D", "name": "SkyboxTowerDMultiMesh", "path": GLB_TOWER_D, "min_y": 0.88, "max_y": 1.22},
	]
	for kit in candidate_kits:
		var k_path: String = str(kit["path"])
		if ResourceLoader.exists(k_path):
			available_kits.append(kit)

	if not available_kits.is_empty():
		var kit_batches: Dictionary = {}
		for kit in available_kits:
			var k_key: String = str(kit["key"])
			kit_batches[k_key] = []

		# 4 concentric silhouette rings: 16 inner + 20 mid-in + 22 mid-out + 18 outer = 76 towers
		var ring_defs: Array[Dictionary] = [
			{"count": 16, "r_min": 310.0, "r_max": 450.0, "taper": 0.0, "phase": 0.14},
			{"count": 20, "r_min": 500.0, "r_max": 680.0, "taper": 0.30, "phase": 0.31},
			{"count": 22, "r_min": 720.0, "r_max": 930.0, "taper": 0.62, "phase": 0.08},
			{"count": 18, "r_min": 960.0, "r_max": 1160.0, "taper": 0.90, "phase": 0.22},
		]
		var tower_idx: int = 0
		for rdef in ring_defs:
			var r_count: int = int(rdef["count"])
			var r_min: float = float(rdef["r_min"])
			var r_max: float = float(rdef["r_max"])
			var taper: float = float(rdef["taper"])
			var phase: float = float(rdef["phase"])
			for i in range(r_count):
				var kit: Dictionary = available_kits[tower_idx % available_kits.size()]
				tower_idx += 1
				var angle: float = phase + (TAU * float(i) / float(r_count)) + rng.randf_range(-0.08, 0.08)
				var rad: float = lerpf(r_min, r_max, rng.randf())
				var px: float = sin(angle) * rad
				var pz: float = cos(angle) * rad
				var min_y: float = float(kit["min_y"])
				var max_y: float = float(kit["max_y"])
				var sy: float = clampf(
					lerpf(max_y, min_y, taper) + rng.randf_range(-0.08, 0.08),
					min_y,
					max_y
				)
				var sxz: float = rng.randf_range(0.95, 1.12)
				var rot_y: float = rng.randf_range(0.0, TAU)
				var xf: Transform3D = _make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz))
				var k_key: String = str(kit["key"])
				var arr: Array = kit_batches[k_key]
				arr.append(xf)

		for kit in available_kits:
			var k_key: String = str(kit["key"])
			var k_name: String = str(kit["name"])
			var k_path: String = str(kit["path"])
			var raw_xforms: Array = kit_batches[k_key]
			if raw_xforms.is_empty():
				continue
			var baked: ArrayMesh = _bake_kit_array_mesh(k_path, surface_root)
			if baked == null:
				continue
			_apply_atmo_material_to_mesh(baked, atmo_col, haze_strength, desat, brightness_mul)
			var typed_xforms: Array[Transform3D] = []
			for xf in raw_xforms:
				typed_xforms.append(xf as Transform3D)
			_create_multimesh_instance(sky_root, k_name, baked, typed_xforms, false)

	CinemaFX._disable_shadow_recursive(sky_root)
	return sky_root


# ==============================================================================
# PUBLIC API 3: City Summary Metrics
# ==============================================================================
func get_city_summary() -> Dictionary:
	return {
		"building_count": _summary_building_count,
		"tower_count": _summary_tower_count,
		"skybridge_count": _summary_skybridge_count,
		"platform_count": _summary_platform_count,
		"traffic_count": _summary_traffic_count,
		"diameter_m": CITY_DIAMETER_M,
	}


# ==============================================================================
# URBAN MASTERPLAN & DETERMINISTIC ZERO-OVERLAP LAYOUT
# ==============================================================================
func _reset_city_state() -> void:
	_placed_circles.clear()
	_plaza_rects.clear()
	_traffic_agents.clear()
	_traffic_time = 0.0
	_summary_building_count = 0
	_summary_tower_count = 0
	_summary_skybridge_count = 0
	_summary_platform_count = 0
	_summary_traffic_count = 0


func _plan_inner_plaza_collar() -> Array[Transform3D]:
	# 8 terraced 320m x 320m Battlefront plaza tiles forming an octagonal civic
	# collar around the Administrator's Palace (R = 325m cardinal, R = 445.5m diag)
	# with zero overlap against the Palace (R = 160m) or each other (~39m streets).
	var xforms: Array[Transform3D] = []

	var cardinal_scale: float = 0.88
	var cardinal_half: float = 160.0 * cardinal_scale
	var cardinal_dist: float = 325.0
	var cardinal_specs: Array[Dictionary] = [
		{"pos": Vector3(0.0, 0.0, cardinal_dist), "rot_y": 0.0},
		{"pos": Vector3(0.0, 0.0, -cardinal_dist), "rot_y": PI},
		{"pos": Vector3(cardinal_dist, 0.0, 0.0), "rot_y": PI * 0.5},
		{"pos": Vector3(-cardinal_dist, 0.0, 0.0), "rot_y": -PI * 0.5},
	]
	for cspec in cardinal_specs:
		var pos: Vector3 = cspec["pos"]
		var rot_y: float = float(cspec["rot_y"])
		xforms.append(_make_transform(pos, rot_y, Vector3(cardinal_scale, 1.0, cardinal_scale)))
		_plaza_rects.append({"cx": pos.x, "cz": pos.z, "half": cardinal_half})

	var diag_scale: float = 0.86
	var diag_half: float = 160.0 * diag_scale
	var diag_coord: float = 318.0
	var diag_specs: Array[Dictionary] = [
		{"pos": Vector3(diag_coord, 0.0, diag_coord), "rot_y": 0.0},
		{"pos": Vector3(-diag_coord, 0.0, diag_coord), "rot_y": PI * 0.5},
		{"pos": Vector3(-diag_coord, 0.0, -diag_coord), "rot_y": PI},
		{"pos": Vector3(diag_coord, 0.0, -diag_coord), "rot_y": -PI * 0.5},
	]
	for dspec in diag_specs:
		var pos: Vector3 = dspec["pos"]
		var rot_y: float = float(dspec["rot_y"])
		xforms.append(_make_transform(pos, rot_y, Vector3(diag_scale, 1.0, diag_scale)))
		_plaza_rects.append({"cx": pos.x, "cz": pos.z, "half": diag_half})

	return xforms


func _plan_promenade_arches() -> Array[Transform3D]:
	# 4 monumental 180m x 110m triumphal arches spanning the 4 cardinal Grand
	# Boulevards at R = 620m, with 108m x 66m clear fly-through tunnels along Z.
	var xforms: Array[Transform3D] = []
	var positions: Array[Vector3] = [
		Vector3(0.0, 0.0, PROMENADE_ARCH_RADIUS_M),
		Vector3(0.0, 0.0, -PROMENADE_ARCH_RADIUS_M),
		Vector3(PROMENADE_ARCH_RADIUS_M, 0.0, 0.0),
		Vector3(-PROMENADE_ARCH_RADIUS_M, 0.0, 0.0),
	]
	for pos in positions:
		var rot_y: float = atan2(pos.x, pos.z)
		var xf: Transform3D = _make_transform(pos, rot_y, Vector3.ONE)
		xforms.append(xf)
		# Reserve left and right arch pier footprints so no buildings clip them
		var left_pier: Vector3 = xf * Vector3(-72.0, 0.0, 0.0)
		var right_pier: Vector3 = xf * Vector3(72.0, 0.0, 0.0)
		_register_placed(left_pier.x, left_pier.z, 26.0, false)
		_register_placed(right_pier.x, right_pier.z, 26.0, false)
	return xforms


func _spawn_rim_landing_platforms(
	city_root: Node3D,
	is_sunset: bool,
	is_mobile: bool
) -> void:
	var pad_exists: bool = ResourceLoader.exists(GLB_PLATFORM_327)
	var angles_deg: Array[float] = [0.0, 60.0, 120.0, 180.0, 240.0, 300.0]

	var platforms_group := Node3D.new()
	platforms_group.name = "RimLandingPlatforms"
	city_root.add_child(platforms_group)

	for idx in range(angles_deg.size()):
		var ang_rad: float = deg_to_rad(angles_deg[idx])
		var px: float = sin(ang_rad) * RIM_PLATFORM_RADIUS_M
		var pz: float = cos(ang_rad) * RIM_PLATFORM_RADIUS_M
		var pos := Vector3(px, 0.0, pz)
		# Local -Z is the 165m causeway: atan2(x, z) points causeway straight into city
		var rot_y: float = atan2(px, pz)

		# Keep concourse rim clear where the 165m arched causeway anchors into deck
		var anchor_x: float = sin(ang_rad) * 1235.0
		var anchor_z: float = cos(ang_rad) * 1235.0
		_register_placed(anchor_x, anchor_z, 42.0, false)

		if not pad_exists:
			continue

		var pad_node := _instantiate_1to1_glb(GLB_PLATFORM_327)
		if pad_node == null:
			continue
		pad_node.name = "Platform327Hero" if idx == 0 else ("RimLandingPlatform_%d" % idx)
		pad_node.transform = _make_transform(pos, rot_y, Vector3.ONE)
		_apply_lighting_polish_to_node(pad_node, is_sunset, is_mobile and idx != 0)
		platforms_group.add_child(pad_node)
		CollisionBaker.attach_mesh_colliders(pad_node, 2, false, 3.0)
		_summary_platform_count += 1
		_summary_building_count += 1

		# Warm amber landing beacon OmniLight3D (all 6 on desktop, 3 front pads on mobile)
		if (not is_mobile) or idx == 0 or idx == 1 or idx == 5:
			var beacon := OmniLight3D.new()
			beacon.name = "PadBeaconLight_%d" % idx
			beacon.position = pos + Vector3(0.0, 18.0, 0.0)
			beacon.light_color = Color(1.0, 0.64, 0.22) if is_sunset else Color(1.0, 0.80, 0.48)
			beacon.light_energy = 3.8 if is_sunset else 1.8
			beacon.omni_range = 175.0
			beacon.omni_attenuation = 1.4
			beacon.shadow_enabled = false
			platforms_group.add_child(beacon)

		# Parked decorative hero / civic ships on the cantilevered landing pads
		_spawn_parked_pad_ship(platforms_group, idx, pos, rot_y, is_mobile)


func _spawn_parked_pad_ship(
	parent: Node3D,
	pad_idx: int,
	pad_pos: Vector3,
	pad_rot_y: float,
	is_mobile: bool
) -> void:
	var ship_path: String = GLB_CLOUD_CAR
	var ship_extent: float = 14.0
	var deck_lift: float = 3.2
	var yaw_offset_deg: float = 25.0

	if pad_idx == 0:
		# Iconic Millennium Falcon docked on Hero Platform 327
		if ResourceLoader.exists(GLB_FALCON):
			ship_path = GLB_FALCON
			ship_extent = 35.0
			deck_lift = 4.6
			yaw_offset_deg = 22.0
	elif pad_idx == 2 or pad_idx == 5:
		if ResourceLoader.exists(GLB_LAMBDA):
			ship_path = GLB_LAMBDA
			ship_extent = 24.0
			deck_lift = 6.2
			yaw_offset_deg = -18.0
	elif is_mobile and pad_idx == 3:
		return

	if not ResourceLoader.exists(ship_path):
		return

	var ship_yaw_deg: float = rad_to_deg(pad_rot_y) + yaw_offset_deg
	var ship: Node3D = ShipCatalog.instantiate_glb(ship_path, ship_extent, ship_yaw_deg, true)
	if ship == null:
		return
	ship.name = "ParkedPadCraft_%d" % pad_idx
	ship.position = pad_pos + Vector3(0.0, deck_lift, 0.0)
	if is_mobile:
		CinemaFX._disable_shadow_recursive(ship)
	parent.add_child(ship)


func _plan_skybridges() -> Array[Dictionary]:
	# 14 monumental fly-through arched skybridges (190m span along local X, 24m wide)
	# elevated at Y = +66m..+112m so starfighters can fly UNDER and OVER them.
	var bridges: Array[Dictionary] = []
	var specs: Array[Dictionary] = [
		# 4 Cardinal Inner Boulevard Skybridges (R = 820m, Y = 74m)
		{"pos": Vector3(0.0, 74.0, 820.0), "rot_y": 0.0, "scale": 1.0},
		{"pos": Vector3(0.0, 74.0, -820.0), "rot_y": 0.0, "scale": 1.0},
		{"pos": Vector3(820.0, 74.0, 0.0), "rot_y": PI * 0.5, "scale": 1.0},
		{"pos": Vector3(-820.0, 74.0, 0.0), "rot_y": PI * 0.5, "scale": 1.0},
		# 4 Cardinal Outer High Skybridges (R = 1040m, Y = 98m)
		{"pos": Vector3(0.0, 98.0, 1040.0), "rot_y": 0.0, "scale": 1.0},
		{"pos": Vector3(0.0, 98.0, -1040.0), "rot_y": 0.0, "scale": 1.0},
		{"pos": Vector3(1040.0, 98.0, 0.0), "rot_y": PI * 0.5, "scale": 1.0},
		{"pos": Vector3(-1040.0, 98.0, 0.0), "rot_y": PI * 0.5, "scale": 1.0},
		# 4 Diagonal Avenue Mid Skybridges (R = 720m -> coord 509.1m)
		{"pos": Vector3(509.1, 66.0, 509.1), "rot_y": PI * 0.25, "scale": 0.88},
		{"pos": Vector3(-509.1, 78.0, -509.1), "rot_y": PI * 0.25, "scale": 0.88},
		{"pos": Vector3(-509.1, 70.0, 509.1), "rot_y": -PI * 0.25, "scale": 0.88},
		{"pos": Vector3(509.1, 86.0, -509.1), "rot_y": -PI * 0.25, "scale": 0.88},
		# 2 High Southern Approach Diagonal Skybridges (R = 960m -> coord 678.8m, Y = 110m)
		{"pos": Vector3(678.8, 108.0, 678.8), "rot_y": PI * 0.25, "scale": 0.90},
		{"pos": Vector3(-678.8, 112.0, 678.8), "rot_y": -PI * 0.25, "scale": 0.90},
	]
	for sp in specs:
		var pos: Vector3 = sp["pos"]
		var rot_y: float = float(sp["rot_y"])
		var sc: float = float(sp["scale"])
		var xf: Transform3D = _make_transform(pos, rot_y, Vector3(sc, sc, sc))
		bridges.append({
			"transform": xf,
			"pos": pos,
			"rot_y": rot_y,
			"scale": sc,
		})
	return bridges


func _plan_boulevard_gateway_domes() -> Array[Transform3D]:
	# 8 ribbed Battlefront civic domes symmetrically framing all 4 Grand Boulevard
	# gateways just outside the Inner Grand Plaza collar (R = 535m).
	var xforms: Array[Transform3D] = []
	var near_coord: float = 135.0
	var far_coord: float = 518.0
	var dome_r: float = 43.0

	var pts: Array[Vector3] = [
		Vector3(-near_coord, 0.0, far_coord),
		Vector3(near_coord, 0.0, far_coord),
		Vector3(-near_coord, 0.0, -far_coord),
		Vector3(near_coord, 0.0, -far_coord),
		Vector3(far_coord, 0.0, -near_coord),
		Vector3(far_coord, 0.0, near_coord),
		Vector3(-far_coord, 0.0, -near_coord),
		Vector3(-far_coord, 0.0, near_coord),
	]
	for pos in pts:
		var rot_y: float = atan2(pos.x, pos.z)
		xforms.append(_make_transform(pos, rot_y, Vector3.ONE))
		_register_placed(pos.x, pos.z, dome_r, false)
	return xforms


func _plan_tibanna_spires(rng: RandomNumberGenerator) -> Array[Dictionary]:
	# 8 colossal 220m Tibanna Gas Processing Spires distributed cleanly around
	# the outer industrial rim (R = 920..1180m), one in each of the 8 octants.
	var placed: Array[Dictionary] = []
	var base_r: float = 48.0

	for oct_idx in range(8):
		var oct_center_rad: float = deg_to_rad(22.5 + float(oct_idx) * 45.0)
		var found: bool = false
		for attempt in range(48):
			var ang_off: float = rng.randf_range(-0.24, 0.24) if attempt < 32 else (float(attempt - 32) - 8.0) * 0.03
			var rad: float = rng.randf_range(940.0, 1165.0)
			var ang: float = oct_center_rad + ang_off
			var px: float = sin(ang) * rad
			var pz: float = cos(ang) * rad
			var sxz: float = rng.randf_range(0.95, 1.06)
			var sy: float = rng.randf_range(0.94, 1.12)
			var eff_r: float = base_r * sxz
			if _can_place_structure(px, pz, eff_r, true, 6.0):
				var rot_y: float = rng.randf_range(0.0, TAU)
				var xf: Transform3D = _make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz))
				_register_placed(px, pz, eff_r, true)
				placed.append({
					"transform": xf,
					"pos": Vector3(px, 0.0, pz),
					"rot_y": rot_y,
					"radius": 42.0 * sxz,
					"height": 216.0 * sy,
				})
				found = true
				break
		if not found:
			# Deterministic sweep fallback inside the octant
			var fallback_r: float = 1055.0
			var px: float = sin(oct_center_rad) * fallback_r
			var pz: float = cos(oct_center_rad) * fallback_r
			if _can_place_structure(px, pz, base_r, false, 4.0):
				var xf: Transform3D = _make_transform(Vector3(px, 0.0, pz), oct_center_rad, Vector3.ONE)
				_register_placed(px, pz, base_r, true)
				placed.append({
					"transform": xf,
					"pos": Vector3(px, 0.0, pz),
					"rot_y": oct_center_rad,
					"radius": 42.0,
					"height": 216.0,
				})
	return placed


func _plan_docking_bays(rng: RandomNumberGenerator, target_count: int) -> Array[Transform3D]:
	# 10 sunken circular starport docking bays (156m diam) spread across all 8
	# octants so glowing starport pits punctuate the metropolis evenly.
	var xforms: Array[Transform3D] = []
	var base_r: float = 78.0

	var octant_order: Array[int] = [0, 7, 3, 4, 1, 6, 2, 5, 0, 7]
	for slot_idx in range(target_count):
		var oct_idx: int = octant_order[slot_idx % octant_order.size()]
		var oct_center_rad: float = deg_to_rad(22.5 + float(oct_idx) * 45.0)
		var r_lo: float = 690.0 if slot_idx < 8 else 960.0
		var r_hi: float = 1080.0 if slot_idx < 8 else 1175.0
		for attempt in range(90):
			var ang: float = oct_center_rad + rng.randf_range(-0.28, 0.28)
			var rad: float = rng.randf_range(r_lo, r_hi)
			var px: float = sin(ang) * rad
			var pz: float = cos(ang) * rad
			var sc: float = rng.randf_range(0.90, 1.00)
			var eff_r: float = base_r * sc
			if _can_place_structure(px, pz, eff_r, false, 8.0):
				var rot_y: float = atan2(px, pz) + rng.randf_range(-0.4, 0.4)
				xforms.append(_make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sc, 1.0, sc)))
				_register_placed(px, pz, eff_r, false)
				break
	return xforms


func _plan_skyscraper_crown(rng: RandomNumberGenerator, target_count: int) -> Dictionary:
	# Dramatic concentric skyscraper skyline crown across Towers A..D.
	# Tallest skyscrapers cluster in the inner-mid skyline ring (R = 500..770m)
	# and taper naturally toward the outer rim (R = 770..1110m).
	var batches: Dictionary = {"A": [], "B": [], "C": [], "D": []}
	var records: Array[Dictionary] = []

	var all_specs: Array[Dictionary] = [
		{
			"key": "A", "path": GLB_TOWER_A,
			"r_base": 44.0, "h_base": 265.0, "col_r": 40.0, "shape": "cyl",
			"y_min": 0.85, "y_max": 1.28,
		},
		{
			"key": "B", "path": GLB_TOWER_B,
			"r_base": 50.0, "h_base": 215.0, "col_r": 44.0, "shape": "box",
			"y_min": 0.88, "y_max": 1.22,
		},
		{
			"key": "C", "path": GLB_TOWER_C,
			"r_base": 60.0, "h_base": 185.0, "col_r": 52.0, "shape": "cyl",
			"y_min": 0.85, "y_max": 1.18,
		},
		{
			"key": "D", "path": GLB_TOWER_D,
			"r_base": 41.0, "h_base": 160.0, "col_r": 38.0, "shape": "cyl",
			"y_min": 0.85, "y_max": 1.24,
		},
	]
	var active_specs: Array[Dictionary] = []
	for sp in all_specs:
		var sp_path: String = str(sp["path"])
		if ResourceLoader.exists(sp_path):
			active_specs.append(sp)
	if active_specs.is_empty():
		# Still run deterministic placement with specs if running headless without GLBs
		active_specs = all_specs

	# Build structured radial-ring candidate lots with balanced per-ring quotas
	# so the tallest skyline clusters in the inner-mid crown (R = 500..770m) and
	# tapers naturally all the way out to the outer skyline ring (R = 770..1110m).
	var ring_specs: Array[Dictionary] = [
		{"r": 525.0, "jitter": 28.0, "share": 0.20},
		{"r": 645.0, "jitter": 34.0, "share": 0.25},
		{"r": 765.0, "jitter": 36.0, "share": 0.22},
		{"r": 890.0, "jitter": 38.0, "share": 0.18},
		{"r": 1020.0, "jitter": 42.0, "share": 0.15},
	]
	var candidate_tiers: Array = []
	var tier_quotas: Array[int] = []
	for rspec in ring_specs:
		var r_val: float = float(rspec["r"])
		var r_jit: float = float(rspec["jitter"])
		var r_share: float = float(rspec["share"])
		var tier: Array[Dictionary] = []
		var steps: int = clampi(int(round(TAU * r_val / 56.0)), 48, 128)
		for s in range(steps):
			var base_ang: float = (TAU * float(s) / float(steps)) + rng.randf_range(-0.025, 0.025)
			var jitter_r: float = clampf(r_val + rng.randf_range(-r_jit, r_jit), 485.0, 1120.0)
			tier.append({"r": jitter_r, "ang": base_ang})
		_shuffle_array(tier, rng)
		candidate_tiers.append(tier)
		tier_quotas.append(maxi(1, int(ceil(float(target_count) * r_share))))

	# Secondary fine-sweep tier to guarantee target_count is always reached cleanly
	var fallback_tier: Array[Dictionary] = []
	var sweep_r: float = 495.0
	while sweep_r <= 1120.0:
		var deg_step: float = 4.0
		var ang_deg: float = 0.0
		while ang_deg < 360.0:
			fallback_tier.append({"r": sweep_r, "ang": deg_to_rad(ang_deg)})
			ang_deg += deg_step
		sweep_r += 28.0
	_shuffle_array(fallback_tier, rng)
	candidate_tiers.append(fallback_tier)
	tier_quotas.append(target_count)

	var placed_total: int = 0
	var type_cursor: int = 0

	for tier_idx in range(candidate_tiers.size()):
		if placed_total >= target_count:
			break
		var tier: Array = candidate_tiers[tier_idx]
		var tier_limit: int = tier_quotas[tier_idx]
		var tier_placed: int = 0
		for cand in tier:
			if placed_total >= target_count or tier_placed >= tier_limit:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var px: float = sin(ang) * rad
			var pz: float = cos(ang) * rad

			var spec: Dictionary = active_specs[type_cursor % active_specs.size()]
			var r_base: float = float(spec["r_base"])
			var sxz: float = rng.randf_range(0.92, 1.04)
			var eff_r: float = r_base * sxz

			if not _can_place_structure(px, pz, eff_r, true, 12.0):
				continue

			var t_rad: float = clampf((rad - 500.0) / 590.0, 0.0, 1.0)
			var y_min: float = float(spec["y_min"])
			var y_max: float = float(spec["y_max"])
			var sy: float = clampf(
				lerpf(y_max - 0.04, y_min + 0.03, t_rad) + rng.randf_range(-0.07, 0.07),
				y_min,
				y_max
			)
			var rot_y: float = atan2(px, pz) + rng.randf_range(-0.45, 0.45)
			var xf: Transform3D = _make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz))

			var t_key: String = str(spec["key"])
			var arr: Array = batches[t_key]
			arr.append(xf)

			_register_placed(px, pz, eff_r, true)
			records.append({
				"pos": Vector3(px, 0.0, pz),
				"dist": rad,
				"rot_y": rot_y,
				"col_r": float(spec["col_r"]) * sxz,
				"height": float(spec["h_base"]) * sy,
				"shape": str(spec["shape"]),
			})
			placed_total += 1
			tier_placed += 1
			type_cursor += 1

	return {
		"batches": batches,
		"records": records,
	}


func _plan_twin_pavilions(rng: RandomNumberGenerator, target_count: int) -> Array[Transform3D]:
	# 28+ twin-drum civic atrium pavilions (134m x 84m, 68m tall) aligned tangentially
	# along Cloud City's concentric avenues across R = 540..1210m.
	var xforms: Array[Transform3D] = []
	var base_r: float = 57.0

	var candidates: Array[Dictionary] = _build_ring_candidates(rng, 560.0, 1205.0, 42.0, 5.0)
	for cand in candidates:
		if xforms.size() >= target_count:
			break
		var rad: float = float(cand["r"])
		var ang: float = float(cand["ang"])
		var px: float = sin(ang) * rad
		var pz: float = cos(ang) * rad
		var sxz: float = rng.randf_range(0.86, 0.98)
		var sy: float = rng.randf_range(0.90, 1.12)
		var eff_r: float = base_r * sxz
		if not _can_place_structure(px, pz, eff_r, false, 8.0):
			continue
		var rot_y: float = atan2(px, pz)
		if rng.randf() < 0.25:
			rot_y += PI * 0.5
		xforms.append(_make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz)))
		_register_placed(px, pz, eff_r, false)
	return xforms


func _plan_midrise_blocks(rng: RandomNumberGenerator, target_count: int) -> Array[Transform3D]:
	# 72+ multi-building urban mid-rise clusters (126m x 116m, 56m tall) filling the
	# city blocks densely across R = 505..1240m so zero barren floor remains.
	var xforms: Array[Transform3D] = []
	var base_r: float = 56.0

	# Primary dense urban block pass
	var candidates: Array[Dictionary] = _build_ring_candidates(rng, 515.0, 1235.0, 32.0, 3.5)
	for cand in candidates:
		if xforms.size() >= target_count:
			break
		var rad: float = float(cand["r"])
		var ang: float = float(cand["ang"])
		var px: float = sin(ang) * rad
		var pz: float = cos(ang) * rad
		var sxz: float = rng.randf_range(0.84, 0.96)
		var sy: float = rng.randf_range(0.86, 1.18)
		var eff_r: float = base_r * sxz
		if not _can_place_structure(px, pz, eff_r, false, 6.0):
			continue
		var quad_turn: float = float(rng.randi_range(0, 3)) * (PI * 0.5)
		var rot_y: float = atan2(px, pz) + quad_turn
		xforms.append(_make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz)))
		_register_placed(px, pz, eff_r, false)

	# Secondary compact-block infill pass if any urban pockets remain
	if xforms.size() < target_count:
		var infill_cands: Array[Dictionary] = _build_ring_candidates(rng, 505.0, 1245.0, 24.0, 2.5)
		for cand in infill_cands:
			if xforms.size() >= target_count:
				break
			var rad: float = float(cand["r"])
			var ang: float = float(cand["ang"])
			var px: float = sin(ang) * rad
			var pz: float = cos(ang) * rad
			var sxz: float = rng.randf_range(0.76, 0.84)
			var sy: float = rng.randf_range(0.84, 1.12)
			var eff_r: float = base_r * sxz
			if not _can_place_structure(px, pz, eff_r, false, 4.0):
				continue
			var rot_y: float = atan2(px, pz) + float(rng.randi_range(0, 3)) * (PI * 0.5)
			xforms.append(_make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sxz, sy, sxz)))
			_register_placed(px, pz, eff_r, false)

	return xforms


func _plan_urban_civic_domes(rng: RandomNumberGenerator, target_count: int) -> Array[Transform3D]:
	# 24+ ribbed Battlefront civic domes (86m diam) tucked cleanly into civic squares
	# and outer promenade pockets across R = 500..1248m.
	var xforms: Array[Transform3D] = []
	var base_r: float = 43.0

	var candidates: Array[Dictionary] = _build_ring_candidates(rng, 505.0, 1248.0, 26.0, 3.0)
	for cand in candidates:
		if xforms.size() >= target_count:
			break
		var rad: float = float(cand["r"])
		var ang: float = float(cand["ang"])
		var px: float = sin(ang) * rad
		var pz: float = cos(ang) * rad
		var sc: float = rng.randf_range(0.82, 1.00)
		var eff_r: float = base_r * sc
		if not _can_place_structure(px, pz, eff_r, false, 4.0):
			continue
		var rot_y: float = rng.randf_range(0.0, TAU)
		xforms.append(_make_transform(Vector3(px, 0.0, pz), rot_y, Vector3(sc, sc, sc)))
		_register_placed(px, pz, eff_r, false)
	return xforms


func _build_ring_candidates(
	rng: RandomNumberGenerator,
	r_start: float,
	r_end: float,
	r_step: float,
	ang_step_deg: float
) -> Array[Dictionary]:
	var list: Array[Dictionary] = []
	var r_val: float = r_start
	while r_val <= r_end:
		var ang_deg: float = rng.randf_range(0.0, ang_step_deg)
		while ang_deg < 360.0:
			var jitter_r: float = clampf(r_val + rng.randf_range(-r_step * 0.35, r_step * 0.35), r_start, r_end)
			var jitter_ang: float = deg_to_rad(ang_deg + rng.randf_range(-ang_step_deg * 0.3, ang_step_deg * 0.3))
			list.append({"r": jitter_r, "ang": jitter_ang})
			ang_deg += ang_step_deg
		r_val += r_step
	_shuffle_array(list, rng)
	return list


# ==============================================================================
# SPATIAL REJECTION HELPERS
# ==============================================================================
func _can_place_structure(
	x: float,
	z: float,
	radius: float,
	is_tower: bool,
	plaza_pad: float
) -> bool:
	var dist_sq: float = x * x + z * z
	var min_r: float = PALACE_CLEAR_RADIUS_M + radius
	var max_r: float = URBAN_CONCOURSE_RADIUS_M - URBAN_EDGE_MARGIN_M - radius
	if dist_sq < (min_r * min_r) or dist_sq > (max_r * max_r):
		return false
	if not _is_clear_of_boulevards(x, z, radius):
		return false
	if not _is_clear_of_plazas(x, z, radius, plaza_pad):
		return false
	if not _is_clear_of_placed(x, z, radius, is_tower):
		return false
	return true


func _is_clear_of_boulevards(x: float, z: float, radius: float) -> bool:
	# N-S Grand Boulevard (X = 0, width 160m)
	if absf(x) < BOULEVARD_CARDINAL_HALF_W + radius:
		return false
	# E-W Grand Boulevard (Z = 0, width 160m)
	if absf(z) < BOULEVARD_CARDINAL_HALF_W + radius:
		return false
	# NE-SW Diagonal Avenue (X - Z = 0, width 125m)
	if absf(x - z) * INV_SQRT2 < BOULEVARD_DIAGONAL_HALF_W + radius:
		return false
	# NW-SE Diagonal Avenue (X + Z = 0, width 125m)
	if absf(x + z) * INV_SQRT2 < BOULEVARD_DIAGONAL_HALF_W + radius:
		return false
	return true


func _is_clear_of_plazas(x: float, z: float, radius: float, extra_pad: float) -> bool:
	var pad: float = radius + extra_pad
	var pad_sq: float = pad * pad
	for rect in _plaza_rects:
		var cx: float = float(rect["cx"])
		var cz: float = float(rect["cz"])
		var half: float = float(rect["half"])
		var clamped_x: float = clampf(x, cx - half, cx + half)
		var clamped_z: float = clampf(z, cz - half, cz + half)
		var dx: float = x - clamped_x
		var dz: float = z - clamped_z
		if (dx * dx + dz * dz) < pad_sq:
			return false
	return true


func _is_clear_of_placed(x: float, z: float, radius: float, is_tower: bool) -> bool:
	for entry in _placed_circles:
		var ox: float = float(entry["x"])
		var oz: float = float(entry["z"])
		var orad: float = float(entry["r"])
		var other_tower: bool = bool(entry["is_tower"])
		var gap: float = URBAN_MIN_GAP_M
		if is_tower and other_tower:
			gap = TOWER_TOWER_MIN_GAP_M
		elif is_tower or other_tower:
			gap = TOWER_URBAN_MIN_GAP_M
		var min_dist: float = radius + orad + gap
		var dx: float = x - ox
		var dz: float = z - oz
		if (dx * dx + dz * dz) < (min_dist * min_dist):
			return false
	return true


func _register_placed(x: float, z: float, radius: float, is_tower: bool) -> void:
	_placed_circles.append({
		"x": x,
		"z": z,
		"r": radius,
		"is_tower": is_tower,
	})


# ==============================================================================
# SMART PHYSICS COLLIDERS (LAYER 2, MASK 0)
# ==============================================================================
func _build_promenade_arch_colliders(
	city_root: Node3D,
	arch_transforms: Array[Transform3D]
) -> void:
	# Left pier, right pier, and top lintel BoxShape3Ds preserve the full
	# 108m wide x 66m tall clear fly-through opening down each cardinal boulevard.
	var body := StaticBody3D.new()
	body.name = "PromenadeArchColliders"
	body.collision_layer = 2
	body.collision_mask = 0
	city_root.add_child(body)

	var pier_shape := BoxShape3D.new()
	pier_shape.size = Vector3(36.0, 110.0, 34.0)
	var lintel_shape := BoxShape3D.new()
	lintel_shape.size = Vector3(180.0, 44.0, 34.0)

	for idx in range(arch_transforms.size()):
		var xf: Transform3D = arch_transforms[idx]

		var left_cs := CollisionShape3D.new()
		left_cs.name = "ArchPierL_%d" % idx
		left_cs.shape = pier_shape
		left_cs.transform = xf * Transform3D(Basis.IDENTITY, Vector3(-72.0, 55.0, 0.0))
		body.add_child(left_cs)

		var right_cs := CollisionShape3D.new()
		right_cs.name = "ArchPierR_%d" % idx
		right_cs.shape = pier_shape
		right_cs.transform = xf * Transform3D(Basis.IDENTITY, Vector3(72.0, 55.0, 0.0))
		body.add_child(right_cs)

		var top_cs := CollisionShape3D.new()
		top_cs.name = "ArchLintel_%d" % idx
		top_cs.shape = lintel_shape
		top_cs.transform = xf * Transform3D(Basis.IDENTITY, Vector3(0.0, 88.0, 0.0))
		body.add_child(top_cs)


func _build_hero_skyline_colliders(
	city_root: Node3D,
	tower_records: Array,
	max_towers: int,
	tibanna_entries: Array[Dictionary],
	bridge_entries: Array[Dictionary]
) -> void:
	var body := StaticBody3D.new()
	body.name = "BespinHeroSkylineColliders"
	body.collision_layer = 2
	body.collision_mask = 0
	city_root.add_child(body)

	# Prioritize tallest inner skyscrapers for crisp dogfighting canyon collision
	var sorted_towers: Array = tower_records.duplicate()
	sorted_towers.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var score_a: float = float(a["height"]) - float(a["dist"]) * 0.14
		var score_b: float = float(b["height"]) - float(b["dist"]) * 0.14
		return score_a > score_b
	)

	var count: int = mini(sorted_towers.size(), max_towers)
	for i in range(count):
		var rec: Dictionary = sorted_towers[i]
		var pos: Vector3 = rec["pos"]
		var col_r: float = float(rec["col_r"])
		var h: float = float(rec["height"])
		var rot_y: float = float(rec["rot_y"])
		var shape_kind: String = str(rec["shape"])

		var cs := CollisionShape3D.new()
		cs.name = "TowerCollider_%d" % i
		if shape_kind == "box":
			var box := BoxShape3D.new()
			var side: float = col_r * 2.0
			box.size = Vector3(side, h, side)
			cs.shape = box
			cs.transform = _make_transform(Vector3(pos.x, h * 0.5, pos.z), rot_y, Vector3.ONE)
		else:
			var cyl := CylinderShape3D.new()
			cyl.radius = col_r
			cyl.height = h
			cs.shape = cyl
			cs.position = Vector3(pos.x, h * 0.5, pos.z)
		body.add_child(cs)

	# Solid cylinder colliders for all 8 outer-rim Tibanna Gas Spires
	for j in range(tibanna_entries.size()):
		var t_rec: Dictionary = tibanna_entries[j]
		var t_pos: Vector3 = t_rec["pos"]
		var t_r: float = float(t_rec["radius"])
		var t_h: float = float(t_rec["height"])
		var cyl := CylinderShape3D.new()
		cyl.radius = t_r
		cyl.height = t_h
		var cs := CollisionShape3D.new()
		cs.name = "TibannaSpireCollider_%d" % j
		cs.shape = cyl
		cs.position = Vector3(t_pos.x, t_h * 0.5, t_pos.z)
		body.add_child(cs)

	# Deck-span colliders for all 14 arched Skybridges (airspace underneath & above stays open)
	for k in range(bridge_entries.size()):
		var b_rec: Dictionary = bridge_entries[k]
		var b_pos: Vector3 = b_rec["pos"]
		var b_rot_y: float = float(b_rec["rot_y"])
		var b_sc: float = float(b_rec["scale"])
		var box := BoxShape3D.new()
		box.size = Vector3(186.0 * b_sc, 12.0 * b_sc, 24.0 * b_sc)
		var cs := CollisionShape3D.new()
		cs.name = "SkybridgeCollider_%d" % k
		cs.shape = box
		cs.transform = _make_transform(
			b_pos + Vector3(0.0, 4.0 * b_sc, 0.0),
			b_rot_y,
			Vector3.ONE
		)
		body.add_child(cs)


# ==============================================================================
# LIGHTING POLISH & MULTIMESH BATCHING
# ==============================================================================
func _add_palace_lights(city_root: Node3D, is_sunset: bool, is_mobile: bool) -> void:
	var lights_root := Node3D.new()
	lights_root.name = "PalaceWarmLights"
	city_root.add_child(lights_root)

	var warm_col: Color = Color(1.0, 0.72, 0.34) if is_sunset else Color(1.0, 0.90, 0.74)
	var plaza_energy: float = 3.4 if is_sunset else 1.5
	var offsets: Array[Vector3] = [
		Vector3(175.0, 44.0, 175.0),
		Vector3(-175.0, 44.0, 175.0),
	]
	if not is_mobile:
		offsets.append(Vector3(175.0, 44.0, -175.0))
		offsets.append(Vector3(-175.0, 44.0, -175.0))

	for idx in range(offsets.size()):
		var light := OmniLight3D.new()
		light.name = "PalacePlazaLight_%d" % idx
		light.position = offsets[idx]
		light.light_color = warm_col
		light.light_energy = plaza_energy
		light.omni_range = 340.0
		light.omni_attenuation = 1.35
		light.shadow_enabled = false
		lights_root.add_child(light)

	if not is_mobile:
		var crown_beacon := OmniLight3D.new()
		crown_beacon.name = "PalaceSpireCrownLight"
		crown_beacon.position = Vector3(0.0, 392.0, 0.0)
		crown_beacon.light_color = Color(1.0, 0.78, 0.42) if is_sunset else Color(1.0, 0.92, 0.80)
		crown_beacon.light_energy = 4.2 if is_sunset else 2.0
		crown_beacon.omni_range = 240.0
		crown_beacon.omni_attenuation = 1.4
		crown_beacon.shadow_enabled = false
		lights_root.add_child(crown_beacon)


func _spawn_multimesh_kit(
	city_root: Node3D,
	surface_root: Node3D,
	node_name: String,
	glb_path: String,
	transforms: Array[Transform3D],
	is_sunset: bool,
	cast_shadows: bool
) -> int:
	if transforms.is_empty():
		return 0
	var baked: ArrayMesh = _bake_kit_array_mesh(glb_path, surface_root)
	if baked == null:
		return 0
	_apply_lighting_polish_to_mesh(baked, is_sunset)
	_create_multimesh_instance(city_root, node_name, baked, transforms, cast_shadows)
	return transforms.size()


func _create_multimesh_instance(
	parent: Node3D,
	node_name: String,
	baked_mesh: ArrayMesh,
	transforms: Array[Transform3D],
	cast_shadows: bool
) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = false
	mm.mesh = baked_mesh
	mm.instance_count = transforms.size()
	for i in range(transforms.size()):
		mm.set_instance_transform(i, transforms[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = node_name
	mmi.multimesh = mm
	mmi.custom_aabb = MEGACITY_MULTIMESH_AABB
	mmi.cast_shadow = (
		GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		if cast_shadows
		else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	)
	parent.add_child(mmi)
	return mmi


func _instantiate_1to1_glb(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	return inst


func _bake_kit_array_mesh(path: String, surface_root: Node3D) -> ArrayMesh:
	var temp_root := _instantiate_1to1_glb(path)
	if temp_root == null:
		return null
	temp_root.transform = Transform3D.IDENTITY

	# Temporarily attach to an identity-transform tree root when available so
	# baking works regardless of whether the baker queries local or global xforms.
	var attached_for_bake: bool = false
	if (
		surface_root != null
		and surface_root.is_inside_tree()
		and surface_root.global_transform.is_equal_approx(Transform3D.IDENTITY)
	):
		surface_root.add_child(temp_root)
		attached_for_bake = true

	var baked: ArrayMesh = ExtendedTheaters._bake_scene_to_array_mesh(temp_root)

	if attached_for_bake:
		surface_root.remove_child(temp_root)
	temp_root.free()

	if baked == null or baked.get_surface_count() == 0:
		return null
	return baked


func _apply_lighting_polish_to_mesh(mesh: ArrayMesh, is_sunset: bool) -> void:
	if mesh == null:
		return
	var target_energy: float = SUNSET_WINDOW_ENERGY if is_sunset else DAY_WINDOW_ENERGY
	for s in range(mesh.get_surface_count()):
		var mat: Material = mesh.surface_get_material(s)
		var std := mat as StandardMaterial3D
		if std == null or not std.emission_enabled:
			continue
		var dup := std.duplicate() as StandardMaterial3D
		if dup == null:
			continue
		dup.emission_energy_multiplier = target_energy
		if is_sunset and dup.emission.r >= dup.emission.b * 0.85:
			dup.emission = dup.emission.lerp(Color(1.0, 0.72, 0.30), 0.35)
		mesh.surface_set_material(s, dup)


func _apply_lighting_polish_to_node(
	root: Node,
	is_sunset: bool,
	disable_shadows: bool
) -> void:
	var target_energy: float = SUNSET_WINDOW_ENERGY if is_sunset else DAY_WINDOW_ENERGY
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if disable_shadows:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var src: Material = mi.get_surface_override_material(s)
					if src == null:
						src = mi.mesh.surface_get_material(s)
					var std := src as StandardMaterial3D
					if std == null or not std.emission_enabled:
						continue
					var dup := std.duplicate() as StandardMaterial3D
					if dup == null:
						continue
					dup.emission_energy_multiplier = target_energy
					if is_sunset and dup.emission.r >= dup.emission.b * 0.85:
						dup.emission = dup.emission.lerp(Color(1.0, 0.72, 0.30), 0.35)
					mi.set_surface_override_material(s, dup)
		for child in cur.get_children():
			stack.append(child)


func _apply_atmo_material_to_mesh(
	mesh: ArrayMesh,
	atmo_col: Color,
	haze_strength: float,
	desat: float,
	brightness_mul: float
) -> void:
	if mesh == null:
		return
	var fallback_std := StandardMaterial3D.new()
	fallback_std.albedo_color = Color(0.86, 0.82, 0.76)
	for s in range(mesh.get_surface_count()):
		var mat: Material = mesh.surface_get_material(s)
		var std := mat as StandardMaterial3D
		if std == null:
			std = fallback_std
		var shader_mat: ShaderMaterial = CinemaFX.make_distant_atmo_ship_material(
			std,
			atmo_col,
			haze_strength,
			desat,
			brightness_mul
		)
		if shader_mat != null:
			mesh.surface_set_material(s, shader_mat)


func _apply_atmo_material_to_node(
	root: Node,
	atmo_col: Color,
	haze_strength: float,
	desat: float,
	brightness_mul: float
) -> void:
	var fallback_std := StandardMaterial3D.new()
	fallback_std.albedo_color = Color(0.86, 0.82, 0.76)
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var src: Material = mi.get_surface_override_material(s)
					if src == null:
						src = mi.mesh.surface_get_material(s)
					var std := src as StandardMaterial3D
					if std == null:
						std = fallback_std
					var shader_mat: ShaderMaterial = CinemaFX.make_distant_atmo_ship_material(
						std,
						atmo_col,
						haze_strength,
						desat,
						brightness_mul
					)
					if shader_mat != null:
						mi.set_surface_override_material(s, shader_mat)
		for child in cur.get_children():
			stack.append(child)


# ==============================================================================
# LIVING AMBIENT CLOUD CITY TRAFFIC (CLOUD CARS & UGNAUGHT CARGO SHUTTLES)
# ==============================================================================
func _spawn_ambient_traffic(city_root: Node3D, is_mobile: bool) -> void:
	var traffic_root := Node3D.new()
	traffic_root.name = "AmbientCloudCityTraffic"
	city_root.add_child(traffic_root)

	# 6 multi-altitude circular & boulevard canyon aerial traffic loops (Y = 48..260m)
	# Desktop: 24 Twin-Pod Cloud Cars (4 per loop); Mobile: 12 Cloud Cars (2 per loop)
	var cars_per_loop: int = 2 if is_mobile else 4
	if ResourceLoader.exists(GLB_CLOUD_CAR):
		var loop_defs: Array[Dictionary] = [
			# Loop 0: Palace High Patrol Ring (clears Palace R=160m & inner skyline R>480m)
			{"kind": "circle", "r": 228.0, "y": 195.0, "bob": 9.0, "speed": 52.0, "dir": 1.0, "bank": 1.15},
			# Loop 1: Grand Plaza Mid Patrol Ring
			{"kind": "circle", "r": 355.0, "y": 118.0, "bob": 7.0, "speed": 58.0, "dir": -1.0, "bank": 1.05},
			# Loop 2: Plaza Low Promenade Patrol Ring
			{"kind": "circle", "r": 442.0, "y": 64.0, "bob": 5.0, "speed": 54.0, "dir": 1.0, "bank": 1.00},
			# Loop 3: High Skyline Overflight Ring (above tapered outer skyline)
			{"kind": "circle", "r": 890.0, "y": 258.0, "bob": 10.0, "speed": 74.0, "dir": -1.0, "bank": 0.90},
			# Loop 4: South-East Boulevard & Triumphal Arch Canyon Circuit
			{
				"kind": "waypoints",
				"speed": 78.0,
				"bank": 1.30,
				"pts": _make_boulevard_circuit_points(1.0, 1.0, 48.0),
			},
			# Loop 5: North-West Boulevard & Triumphal Arch Canyon Circuit
			{
				"kind": "waypoints",
				"speed": 76.0,
				"bank": 1.30,
				"pts": _make_boulevard_circuit_points(-1.0, -1.0, 52.0),
			},
		]

		var car_idx: int = 0
		for l_idx in range(loop_defs.size()):
			var ldef: Dictionary = loop_defs[l_idx]
			var kind: String = str(ldef["kind"])
			var cc_spec: Dictionary = ShipCatalog.get_ship("cloud_car")
			var cc_rot: float = float(cc_spec.get("rot_y", 180.0))
			for slot in range(cars_per_loop):
				var car: Node3D = ShipCatalog.instantiate_glb(GLB_CLOUD_CAR, 14.0, cc_rot, true, cc_spec, true)
				if car == null:
					continue
				car.name = "AmbientCloudCar_%d" % car_idx
				CinemaFX._disable_shadow_recursive(car)
				traffic_root.add_child(car)

				var phase: float = (float(slot) / float(cars_per_loop)) + float(l_idx) * 0.11
				var agent: Dictionary = {
					"node": car,
					"kind": kind,
					"phase": fmod(phase, 1.0),
					"bank": float(ldef["bank"]),
				}
				if kind == "circle":
					var radius: float = float(ldef["r"])
					var spd: float = float(ldef["speed"])
					agent["r"] = radius
					agent["y"] = float(ldef["y"])
					agent["bob"] = float(ldef["bob"])
					agent["dir"] = float(ldef["dir"])
					agent["freq"] = spd / maxf(TAU * radius, 1.0)
				else:
					var pts: Array = ldef["pts"]
					var total_len: float = _compute_loop_length(pts)
					agent["pts"] = pts
					agent["freq"] = float(ldef["speed"]) / maxf(total_len, 1.0)
				_traffic_agents.append(agent)
				_summary_traffic_count += 1
				car_idx += 1

	# 4 Ugnaught Cargo Shuttles cruising perimeter landing-pad approaches (2 on mobile)
	var shuttle_count: int = 2 if is_mobile else 4
	var shuttle_specs: Array[Dictionary] = [
		{"path": GLB_GR75, "extent": 46.0, "rx": 1520.0, "rz": 1760.0, "y": 54.0, "bob": 22.0, "speed": 46.0, "dir": 1.0},
		{"path": GLB_LAMBDA, "extent": 24.0, "rx": 1720.0, "rz": 1500.0, "y": 92.0, "bob": 28.0, "speed": 58.0, "dir": -1.0},
		{"path": GLB_GR75, "extent": 46.0, "rx": 1640.0, "rz": 1640.0, "y": 134.0, "bob": 24.0, "speed": 44.0, "dir": -1.0},
		{"path": GLB_LAMBDA, "extent": 24.0, "rx": 1540.0, "rz": 1580.0, "y": 42.0, "bob": 18.0, "speed": 62.0, "dir": 1.0},
	]
	for s_idx in range(shuttle_count):
		var sspec: Dictionary = shuttle_specs[s_idx]
		var s_path: String = str(sspec["path"])
		var s_ext: float = float(sspec["extent"])
		if not ResourceLoader.exists(s_path):
			if ResourceLoader.exists(GLB_LAMBDA):
				s_path = GLB_LAMBDA
				s_ext = 24.0
			elif ResourceLoader.exists(GLB_GR75):
				s_path = GLB_GR75
				s_ext = 46.0
			elif ResourceLoader.exists(GLB_CLOUD_CAR):
				s_path = GLB_CLOUD_CAR
				s_ext = 14.0
			else:
				continue

		var sh_spec: Dictionary = {}
		if s_path == GLB_LAMBDA:
			sh_spec = ShipCatalog.get_ship("lambda")
		elif s_path == GLB_CLOUD_CAR:
			sh_spec = ShipCatalog.get_ship("cloud_car")
		var sh_rot: float = float(sh_spec.get("rot_y", 180.0))
		var sh_has_eng: bool = sh_spec.has("engines") or sh_spec.has("engines3d")
		var shuttle: Node3D = ShipCatalog.instantiate_glb(s_path, s_ext, sh_rot, sh_has_eng, sh_spec, true)
		if shuttle == null:
			continue
		if not sh_has_eng and s_path == GLB_GR75:
			ShipCatalog.attach_capital_engine_glows(shuttle, s_path, s_ext, "alliance")
		shuttle.name = "UgnaughtCargoShuttle_%d" % s_idx
		CinemaFX._disable_shadow_recursive(shuttle)
		traffic_root.add_child(shuttle)

		var rx: float = float(sspec["rx"])
		var rz: float = float(sspec["rz"])
		var perim: float = TAU * sqrt(0.5 * (rx * rx + rz * rz))
		_traffic_agents.append({
			"node": shuttle,
			"kind": "ellipse",
			"rx": rx,
			"rz": rz,
			"y": float(sspec["y"]),
			"bob": float(sspec["bob"]),
			"dir": float(sspec["dir"]),
			"phase": float(s_idx) * 0.25 + 0.08,
			"freq": float(sspec["speed"]) / maxf(perim, 1.0),
			"bank": 0.65,
		})
		_summary_traffic_count += 1

	# Snap all spawned traffic onto their initial positions cleanly on frame 0
	_update_ambient_traffic(0.0)


func _make_boulevard_circuit_points(
	sign_x: float,
	sign_z: float,
	canyon_y: float
) -> Array[Vector3]:
	# Smooth closed circuit flying down a cardinal Grand Boulevard right through
	# the 108m x 66m Promenade Arch opening, arcing cleanly around the Palace at
	# R = 260m, exiting the perpendicular Grand Boulevard, and sweeping back
	# outside the city rim well clear of the Rim Landing Platforms.
	var lane: float = 24.0
	var pts: Array[Vector3] = [
		Vector3(sign_x * lane, canyon_y + 18.0, sign_z * 1240.0),
		Vector3(sign_x * lane, canyon_y, sign_z * 880.0),
		Vector3(sign_x * lane, canyon_y, sign_z * 620.0),
		Vector3(sign_x * lane, canyon_y + 8.0, sign_z * 285.0),
		Vector3(sign_x * 195.0, canyon_y + 18.0, sign_z * 195.0),
		Vector3(sign_x * 285.0, canyon_y + 8.0, sign_z * lane),
		Vector3(sign_x * 620.0, canyon_y, sign_z * lane),
		Vector3(sign_x * 880.0, canyon_y, sign_z * lane),
		Vector3(sign_x * 1240.0, canyon_y + 18.0, sign_z * lane),
		Vector3(sign_x * 1360.0, canyon_y + 52.0, sign_z * 540.0),
		Vector3(sign_x * 1020.0, canyon_y + 68.0, sign_z * 1020.0),
		Vector3(sign_x * 540.0, canyon_y + 52.0, sign_z * 1360.0),
	]
	return pts


func _update_ambient_traffic(sim_time: float) -> void:
	for agent in _traffic_agents:
		var node: Node3D = agent["node"] as Node3D
		if node == null or not is_instance_valid(node):
			continue

		var phase: float = float(agent["phase"])
		var freq: float = float(agent["freq"])
		var bank_gain: float = float(agent["bank"])
		var u0: float = fposmod(phase + sim_time * freq, 1.0)
		var du: float = 0.0045
		var u1: float = fposmod(u0 + du, 1.0)
		var u2: float = fposmod(u0 + du * 2.0, 1.0)

		var p0: Vector3 = _sample_traffic_path(agent, u0)
		var p1: Vector3 = _sample_traffic_path(agent, u1)
		var p2: Vector3 = _sample_traffic_path(agent, u2)

		var fwd: Vector3 = (p1 - p0).normalized()
		if fwd.length_squared() < 0.001:
			continue
		if absf(fwd.y) > 0.98:
			fwd = Vector3(fwd.x, 0.0, fwd.z).normalized()
			if fwd.length_squared() < 0.001:
				continue
		var fwd_next: Vector3 = (p2 - p1).normalized()
		var side_vec: Vector3 = fwd.cross(Vector3.UP).normalized()
		if side_vec.length_squared() < 0.001:
			side_vec = Vector3.RIGHT

		# Estimate signed lateral turn curvature for smooth banking into turns
		var turn_signed: float = (fwd_next - fwd).dot(side_vec)
		var roll: float = clampf(-turn_signed * 14.0 * bank_gain, -0.58, 0.58)

		var basis := Basis.looking_at(fwd, Vector3.UP)
		basis = basis * Basis.from_euler(Vector3(0.0, 0.0, roll))
		node.transform = Transform3D(basis, p0)


func _sample_traffic_path(agent: Dictionary, u: float) -> Vector3:
	var kind: String = str(agent["kind"])
	if kind == "circle":
		var radius: float = float(agent["r"])
		var y_base: float = float(agent["y"])
		var bob: float = float(agent["bob"])
		var dir: float = float(agent["dir"])
		var ang: float = u * TAU * dir
		return Vector3(
			sin(ang) * radius,
			y_base + sin(u * TAU * 2.0) * bob,
			cos(ang) * radius
		)
	if kind == "ellipse":
		var rx: float = float(agent["rx"])
		var rz: float = float(agent["rz"])
		var y_base: float = float(agent["y"])
		var bob: float = float(agent["bob"])
		var dir: float = float(agent["dir"])
		var ang: float = u * TAU * dir
		return Vector3(
			sin(ang) * rx,
			y_base + sin(u * TAU * 3.0) * bob,
			cos(ang) * rz
		)
	var pts: Array = agent["pts"]
	return _sample_catmull_rom_loop(pts, u)


func _sample_catmull_rom_loop(pts: Array, u: float) -> Vector3:
	var n: int = pts.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1:
		return pts[0] as Vector3
	var scaled: float = fposmod(u, 1.0) * float(n)
	var idx1: int = int(floor(scaled)) % n
	var t: float = scaled - floor(scaled)
	var idx0: int = (idx1 - 1 + n) % n
	var idx2: int = (idx1 + 1) % n
	var idx3: int = (idx1 + 2) % n

	var p0: Vector3 = pts[idx0] as Vector3
	var p1: Vector3 = pts[idx1] as Vector3
	var p2: Vector3 = pts[idx2] as Vector3
	var p3: Vector3 = pts[idx3] as Vector3
	var t2: float = t * t
	var t3: float = t2 * t
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)


func _compute_loop_length(pts: Array) -> float:
	var n: int = pts.size()
	if n < 2:
		return 1.0
	var total: float = 0.0
	for i in range(n):
		var pa: Vector3 = pts[i] as Vector3
		var pb: Vector3 = pts[(i + 1) % n] as Vector3
		total += pa.distance_to(pb)
	return maxf(total, 1.0)


# ==============================================================================
# UTILITY HELPERS
# ==============================================================================
func _make_transform(pos: Vector3, rot_y: float, scl: Vector3) -> Transform3D:
	var basis := Basis.from_euler(Vector3(0.0, rot_y, 0.0)) * Basis.from_scale(scl)
	return Transform3D(basis, pos)


func _shuffle_array(arr: Array, rng: RandomNumberGenerator) -> void:
	var i: int = arr.size() - 1
	while i > 0:
		var j: int = rng.randi_range(0, i)
		var tmp: Variant = arr[i]
		arr[i] = arr[j]
		arr[j] = tmp
		i -= 1
