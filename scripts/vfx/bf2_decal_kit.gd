class_name BF2DecalKit
extends RefCounted

# Native Godot 4 PBR Decal projection kit & Frostbite landmark surface dressing
# for Omega Squadrons. Zero external asset dependencies; lazy-cached 512x512
# procedural Albedo+Alpha, Normal, and ORM maps. Strictly 7-bit ASCII.

const TEX_SIZE: int = 512
const MAX_LIVE_DECALS: int = 48

static var _style_cache: Dictionary = {}
static var _live_decals: Array[Decal] = []
static var _rng := RandomNumberGenerator.new()
static var _rng_inited: bool = false

# ---------------------------------------------------------------------------
# Mobile Performance Mode Gating
# ---------------------------------------------------------------------------
static func _should_skip_mobile() -> bool:
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var root: Window = (ml as SceneTree).root
		if root != null:
			var st: Node = root.get_node_or_null("SquadronState")
			if st != null and st.has_method("is_mobile_mode"):
				if bool(st.call("is_mobile_mode")):
					return true
	return RenderingServer.get_current_rendering_method() == "mobile"

static func _get_ship_catalog() -> Node:
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var root: Window = (ml as SceneTree).root
		if root != null:
			return root.get_node_or_null("ShipCatalog")
	return null

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
static func get_style_textures(style: String) -> Dictionary:
	var key: String = style.strip_edges().to_lower()
	if key != "scorch_blast" and key != "oil_grime_streak" and key != "bay_stripe_warning" and key != "impact_crater":
		key = "scorch_blast"
	if _style_cache.has(key):
		return _style_cache[key] as Dictionary
	var pack: Dictionary = _build_style_pack(key)
	_style_cache[key] = pack
	return pack

static func prewarm_styles(styles: Array[String] = []) -> void:
	if _should_skip_mobile():
		return
	var targets: Array[String] = styles
	if targets.is_empty():
		targets = ["scorch_blast", "oil_grime_streak", "bay_stripe_warning", "impact_crater"]
	for s in targets:
		get_style_textures(s)

static func clear_live_decals() -> void:
	for d in _live_decals:
		if d != null and is_instance_valid(d):
			d.queue_free()
	_live_decals.clear()

static func get_live_decal_count() -> int:
	_prune_live_decals()
	return _live_decals.size()

static func stamp_scorch(
	parent: Node3D,
	world_pos: Vector3,
	world_normal: Vector3,
	radius: float = 6.0,
	style: String = "scorch_blast"
) -> Decal:
	if parent == null or not is_instance_valid(parent) or _should_skip_mobile():
		return null
	if not _rng_inited:
		_rng.seed = 20171117
		_rng_inited = true
	_prune_live_decals()
	while _live_decals.size() >= MAX_LIVE_DECALS:
		var oldest: Decal = _live_decals.pop_front() as Decal
		if oldest != null and is_instance_valid(oldest):
			oldest.queue_free()

	var r: float = clampf(radius, 0.5, 160.0)
	var yaw: float = _rng.randf_range(0.0, TAU)
	var depth: float = clampf(r * 0.95, 1.5, 28.0)
	var sz := Vector3(r * 2.0, depth, r * 2.0)
	var tangent := Vector3.ZERO
	if style == "oil_grime_streak":
		sz = Vector3(r * 1.25, depth, r * 2.65)
		yaw = _rng.randf_range(-0.18, 0.18)
		tangent = Vector3.DOWN if absf(world_normal.normalized().y) < 0.85 else Vector3.BACK
	elif style == "bay_stripe_warning":
		sz = Vector3(r * 3.6, depth, r * 0.85)
		yaw = 0.0
	var b: Basis = _basis_from_normal(world_normal, tangent, yaw)
	var dec: Decal = _create_decal_node(style, sz, 0.92, 0.45, 240.0 + r * 24.0, Color.WHITE, 1.95)
	dec.name = "BF2LiveDecal_%s" % style
	parent.add_child(dec)
	if dec.is_inside_tree():
		dec.global_transform = Transform3D(b, world_pos)
	else:
		dec.transform = Transform3D(b, world_pos)
	_live_decals.append(dec)
	return dec

static func dress_landmark_decals(theater_id: String, root: Node3D, anchor_node: Node3D = null) -> Node3D:
	if root == null or not is_instance_valid(root) or _should_skip_mobile():
		return null
	var tid: String = theater_id.strip_edges().to_lower()
	var container := Node3D.new()
	container.name = "BF2LandmarkDecals_%s" % (tid if not tid.is_empty() else "generic")

	if tid == "fondor":
		var dock: Node3D = _find_fondor_anchor(root, anchor_node)
		var sc: Node = _get_ship_catalog()
		if dock != null and sc != null and sc.has_method("apply_bf2_architecture_weathering"):
			sc.call("apply_bf2_architecture_weathering", dock, 1.0, 0.014)
		var parent_n: Node3D = dock if dock != null else root
		parent_n.add_child(container)
		_dress_fondor(container)
		return container

	if tid == "hangar" or tid.begins_with("hangar"):
		var parent_h: Node3D = anchor_node if (anchor_node != null and is_instance_valid(anchor_node)) else root
		parent_h.add_child(container)
		_dress_hangar(container)
		return container

	if tid == "death_star":
		root.add_child(container)
		_dress_death_star(container)
		return container

	if tid == "scarif" or tid == "jakku" or tid == "hoth" or tid == "tatooine" or tid == "geonosis" or tid == "mandalore":
		root.add_child(container)
		_dress_surface_theater(tid, container, root, anchor_node)
		return container

	root.add_child(container)
	return container

# ---------------------------------------------------------------------------
# Theater Dressing Implementations
# ---------------------------------------------------------------------------
static func _find_fondor_anchor(root: Node3D, anchor_node: Node3D) -> Node3D:
	if anchor_node != null and is_instance_valid(anchor_node):
		return anchor_node
	for nm in ["FondorDrydockRoot", "FondorDrydock", "FondorDrydockMesh"]:
		var f: Node = root.find_child(nm, true, false)
		if f is Node3D:
			return f as Node3D
	return null

static func _add_local_decal(
	grp: Node3D,
	style: String,
	pos: Vector3,
	normal: Vector3,
	size: Vector3,
	tangent_hint: Vector3 = Vector3.ZERO,
	yaw_rad: float = 0.0,
	albedo_mix: float = 0.90,
	normal_fade: float = 0.45,
	fade_dist: float = 1200.0,
	mod_col: Color = Color.WHITE
) -> Decal:
	var dec: Decal = _create_decal_node(style, size, albedo_mix, normal_fade, fade_dist, mod_col)
	var b: Basis = _basis_from_normal(normal, tangent_hint, yaw_rad)
	dec.transform = Transform3D(b, pos)
	grp.add_child(dec)
	return dec

static func _dress_fondor(grp: Node3D) -> void:
	# Coordinates in FondorDrydockRoot local space (2.15x monumental scale = ~4.9 km shipyard):
	# Base architectural coordinates are scaled by FD_SCALE = 2.15 so every stripe, streak & scorch
	# stays flush on the 1,505m tunnel floor, walls, prow & dorsal deck.
	const FD_SCALE: float = 2.15
	var rng := RandomNumberGenerator.new()
	rng.seed = 201701

	# 1. Tunnel Interior Deck: worn warning bay stripes across corridor width
	var stripe_zs: Array[float] = [475.0, 595.0, 715.0, 835.0, 955.0, 1068.0]
	for sz in stripe_zs:
		_add_local_decal(
			grp, "bay_stripe_warning",
			Vector3(0.0, -21.5, sz) * FD_SCALE, Vector3.UP,
			Vector3(34.0, 10.0, 7.6) * FD_SCALE, Vector3.BACK, 0.0,
			0.86, 0.50, 950.0 * FD_SCALE, Color(0.94, 0.90, 0.84, 0.90)
		)

	var tun_oil_specs: Array = [
		[Vector3(-14.0, -21.5, 520.0), Vector3(14.0, 10.0, 40.0), 0.06],
		[Vector3(15.0, -21.5, 640.0), Vector3(15.0, 10.0, 44.0), -0.05],
		[Vector3(-12.0, -21.5, 765.0), Vector3(16.0, 10.0, 46.0), 0.08],
		[Vector3(13.0, -21.5, 895.0), Vector3(15.0, 10.0, 44.0), -0.04],
		[Vector3(-11.0, -21.5, 1015.0), Vector3(16.0, 10.0, 48.0), 0.04],
		[Vector3(8.0, -21.5, 1095.0), Vector3(14.0, 10.0, 36.0), -0.08],
	]
	for os in tun_oil_specs:
		_add_local_decal(
			grp, "oil_grime_streak",
			(os[0] as Vector3) * FD_SCALE, Vector3.UP, (os[1] as Vector3) * FD_SCALE,
			Vector3.BACK, float(os[2]), 0.88, 0.50, 900.0 * FD_SCALE
		)

	var tun_scorch_zs: Array[float] = [445.0, 620.0, 795.0, 965.0, 1085.0]
	for idx in range(tun_scorch_zs.size()):
		var sx: float = -9.5 if (idx % 2 == 0) else 10.5
		var rad: float = rng.randf_range(16.0, 26.0)
		_add_local_decal(
			grp, "scorch_blast",
			Vector3(sx, -21.5, tun_scorch_zs[idx]) * FD_SCALE, Vector3.UP,
			Vector3(rad, 10.0, rad) * FD_SCALE, Vector3.ZERO, rng.randf_range(0.0, TAU),
			0.92, 0.50, 950.0 * FD_SCALE
		)

	# 2. Tunnel Interior Side Walls (|X| = 36 * FD_SCALE): vertical industrial coolant/oil streaks & scorch hits
	var wall_zs: Array[float] = [490.0, 610.0, 740.0, 875.0, 1005.0, 1088.0]
	for wi in range(wall_zs.size()):
		var wz: float = wall_zs[wi]
		var side_x: float = 1.0 if (wi % 2 == 0) else -1.0
		_add_local_decal(
			grp, "oil_grime_streak",
			Vector3(side_x * 36.5, 4.0, wz) * FD_SCALE, Vector3(-side_x, 0.0, 0.0),
			Vector3(16.0, 16.0, 36.0) * FD_SCALE, Vector3.DOWN, 0.0,
			0.86, 0.42, 900.0 * FD_SCALE
		)
		if wi % 2 == 1:
			_add_local_decal(
				grp, "scorch_blast",
				Vector3(-side_x * 36.5, 2.0, wz + 22.0) * FD_SCALE, Vector3(side_x, 0.0, 0.0),
				Vector3(22.0, 16.0, 22.0) * FD_SCALE, Vector3.DOWN, rng.randf_range(0.0, TAU),
				0.90, 0.42, 900.0 * FD_SCALE
			)

	# 3. Exterior Pier Prow Bulkhead, Flanks & Dorsal Flight Deck (2.15x monumental scale)
	var prow_decals: Array = [
		["oil_grime_streak", Vector3(-56.0, 8.0, 1136.0), Vector3(0.0, 0.0, 1.0), Vector3(26.0, 20.0, 48.0), Vector3.DOWN, 0.0],
		["oil_grime_streak", Vector3(58.0, 6.0, 1136.0), Vector3(0.0, 0.0, 1.0), Vector3(28.0, 20.0, 50.0), Vector3.DOWN, 0.0],
		["scorch_blast", Vector3(-52.0, -4.0, 1136.0), Vector3(0.0, 0.0, 1.0), Vector3(34.0, 18.0, 34.0), Vector3.DOWN, 0.8],
		["scorch_blast", Vector3(48.0, 18.0, 1136.0), Vector3(0.0, 0.0, 1.0), Vector3(30.0, 18.0, 30.0), Vector3.DOWN, 2.1],
		["bay_stripe_warning", Vector3(0.0, 31.0, 1136.0), Vector3(0.0, 0.0, 1.0), Vector3(56.0, 16.0, 10.5), Vector3.DOWN, 0.0],
	]
	for pd in prow_decals:
		_add_local_decal(
			grp, str(pd[0]), (pd[1] as Vector3) * FD_SCALE, pd[2] as Vector3, (pd[3] as Vector3) * FD_SCALE,
			pd[4] as Vector3, float(pd[5]), 0.88, 0.42, 1900.0 * FD_SCALE
		)

	var flank_zs: Array[float] = [520.0, 680.0, 840.0, 995.0, 1085.0]
	for fi in range(flank_zs.size()):
		var fz: float = flank_zs[fi]
		for side_f in [-1.0, 1.0]:
			_add_local_decal(
				grp, "oil_grime_streak",
				Vector3(side_f * 84.0, 4.0, fz) * FD_SCALE, Vector3(side_f, 0.0, 0.0),
				Vector3(36.0, 22.0, 56.0) * FD_SCALE, Vector3.DOWN, 0.0,
				0.82, 0.40, 2100.0 * FD_SCALE
			)
		if fi == 1 or fi == 3 or fi == 4:
			var sc_side: float = -1.0 if (fi % 2 == 0) else 1.0
			_add_local_decal(
				grp, "scorch_blast",
				Vector3(sc_side * 84.0, 10.0, fz + 32.0) * FD_SCALE, Vector3(sc_side, 0.0, 0.0),
				Vector3(46.0, 22.0, 46.0) * FD_SCALE, Vector3.DOWN, rng.randf_range(0.0, TAU),
				0.90, 0.40, 2100.0 * FD_SCALE
			)

	var dorsal_zs: Array[float] = [510.0, 690.0, 870.0, 1045.0]
	for di in range(dorsal_zs.size()):
		var dz: float = dorsal_zs[di]
		if di % 2 == 0:
			_add_local_decal(
				grp, "bay_stripe_warning",
				Vector3(0.0, 48.0, dz) * FD_SCALE, Vector3.UP,
				Vector3(56.0, 24.0, 12.0) * FD_SCALE, Vector3.BACK, 0.0,
				0.82, 0.45, 2200.0 * FD_SCALE
			)
		else:
			_add_local_decal(
				grp, "oil_grime_streak",
				Vector3(0.0, 48.0, dz) * FD_SCALE, Vector3.UP,
				Vector3(34.0, 24.0, 62.0) * FD_SCALE, Vector3.BACK, 0.0,
				0.82, 0.45, 2200.0 * FD_SCALE
			)
		_add_local_decal(
			grp, "scorch_blast",
			Vector3(36.0 if (di % 2 == 0) else -38.0, 48.0, dz + 28.0) * FD_SCALE, Vector3.UP,
			Vector3(40.0, 24.0, 40.0) * FD_SCALE, Vector3.ZERO, rng.randf_range(0.0, TAU),
			0.88, 0.45, 2200.0 * FD_SCALE
		)

static func _dress_hangar(grp: Node3D) -> void:
	# Hangar floor at Y = 0.0, hero parked starfighter P1 centered on (1.8, 0.0, 3.5) inside painted circle (r ~ 8m),
	# launch corridor along -Z toward open bay shield at Z = -40.2.
	# Every bay_stripe_warning uses X = long stripe axis, Z = narrow band width (aspect ~5:1) so chevrons stay crisp!
	# 1. Outer perimeter & launch-lane bay hazard stripes (strictly framing outside the painted circular pad!)
	_add_local_decal(grp, "bay_stripe_warning", Vector3(-9.8, 0.0, 3.5), Vector3.UP, Vector3(13.5, 2.4, 2.1), Vector3.BACK, PI * 0.5, 0.80, 0.55, 160.0)
	_add_local_decal(grp, "bay_stripe_warning", Vector3(12.8, 0.0, 3.5), Vector3.UP, Vector3(13.5, 2.4, 2.1), Vector3.BACK, PI * 0.5, 0.80, 0.55, 160.0)
	_add_local_decal(grp, "bay_stripe_warning", Vector3(1.8, 0.0, 12.6), Vector3.UP, Vector3(13.0, 2.4, 2.0), Vector3.BACK, 0.0, 0.78, 0.55, 160.0)
	# Launch corridor runway threshold stripes toward open space bay
	_add_local_decal(grp, "bay_stripe_warning", Vector3(0.0, 0.0, -10.8), Vector3.UP, Vector3(14.5, 2.4, 2.2), Vector3.BACK, 0.0, 0.80, 0.55, 160.0)
	_add_local_decal(grp, "bay_stripe_warning", Vector3(0.0, 0.0, -24.5), Vector3.UP, Vector3(16.0, 2.4, 2.4), Vector3.BACK, 0.0, 0.76, 0.55, 160.0)

	# 2. Thruster exhaust carbon scorches behind parked starfighter aft nozzles & maintenance deck
	_add_local_decal(grp, "scorch_blast", Vector3(-3.8, 0.0, 3.8), Vector3.UP, Vector3(6.2, 2.4, 5.4), Vector3.ZERO, 0.35, 0.74, 0.55, 140.0)
	_add_local_decal(grp, "scorch_blast", Vector3(1.8, 0.0, 4.2), Vector3.UP, Vector3(5.8, 2.4, 5.8), Vector3.ZERO, 1.90, 0.62, 0.55, 140.0)
	_add_local_decal(grp, "scorch_blast", Vector3(-5.8, 0.0, -7.8), Vector3.UP, Vector3(4.8, 2.4, 4.8), Vector3.ZERO, 2.75, 0.68, 0.55, 140.0)

	# 3. Industrial hydraulic oil & coolant stains across maintenance deck
	_add_local_decal(grp, "oil_grime_streak", Vector3(4.2, 0.0, 2.2), Vector3.UP, Vector3(2.8, 2.4, 5.2), Vector3.BACK, 0.42, 0.76, 0.55, 140.0)
	_add_local_decal(grp, "oil_grime_streak", Vector3(-0.8, 0.0, 7.6), Vector3.UP, Vector3(2.6, 2.4, 4.8), Vector3.BACK, -0.58, 0.72, 0.55, 140.0)
	_add_local_decal(grp, "oil_grime_streak", Vector3(-7.4, 0.0, -1.8), Vector3.UP, Vector3(3.0, 2.4, 6.2), Vector3.BACK, 0.18, 0.74, 0.55, 140.0)
	_add_local_decal(grp, "oil_grime_streak", Vector3(8.2, 0.0, -5.5), Vector3.UP, Vector3(3.2, 2.4, 6.8), Vector3.BACK, -0.26, 0.72, 0.55, 140.0)

static func _dress_death_star(grp: Node3D) -> void:
	# Meridian Trench: floor Y ~ 0..18, inner walls |X| ~ 45..58, upper deck & towers Y ~ 118..150, Z = 420..-2060.
	var rng := RandomNumberGenerator.new()
	rng.seed = 197705

	# 1. Trench Floor turbolaser & proton blast scorches
	for i in range(12):
		var fz: float = 340.0 - float(i) * 210.0 + rng.randf_range(-35.0, 35.0)
		var fx: float = rng.randf_range(-28.0, 28.0)
		var rad: float = rng.randf_range(24.0, 44.0)
		_add_local_decal(
			grp, "scorch_blast",
			Vector3(fx, 10.0, fz), Vector3.UP,
			Vector3(rad, 34.0, rad), Vector3.ZERO, rng.randf_range(0.0, TAU),
			0.92, 0.45, 2200.0
		)

	# 2. Trench Inner Canyon Walls: blast marks & vertical vent grime runs
	for j in range(10):
		var wz: float = 290.0 - float(j) * 225.0 + rng.randf_range(-30.0, 30.0)
		var side_w: float = -1.0 if (j % 2 == 0) else 1.0
		var wy: float = rng.randf_range(44.0, 92.0)
		var wrad: float = rng.randf_range(26.0, 42.0)
		_add_local_decal(
			grp, "scorch_blast",
			Vector3(side_w * 48.0, wy, wz), Vector3(-side_w, 0.0, 0.0),
			Vector3(wrad, 28.0, wrad), Vector3.DOWN, rng.randf_range(0.0, TAU),
			0.90, 0.42, 2200.0
		)
		if j % 2 == 0:
			_add_local_decal(
				grp, "oil_grime_streak",
				Vector3(-side_w * 48.0, 68.0, wz - 65.0), Vector3(side_w, 0.0, 0.0),
				Vector3(24.0, 28.0, 58.0), Vector3.DOWN, 0.0,
				0.84, 0.42, 2200.0
			)

	# 3. Upper Trench Rim Deck & Side Tower Roofs (highly visible on approach & high passes!)
	var rim_spots: Array = [
		Vector3(-76.0, 122.0, 255.0),
		Vector3(82.0, 122.0, 215.0),
		Vector3(-125.0, 128.0, 115.0),
		Vector3(108.0, 124.0, 35.0),
		Vector3(-82.0, 122.0, -75.0),
		Vector3(132.0, 130.0, -185.0),
		Vector3(-115.0, 126.0, -340.0),
		Vector3(96.0, 122.0, -520.0),
		Vector3(-108.0, 124.0, -780.0),
		Vector3(122.0, 126.0, -1080.0),
	]
	for ri in range(rim_spots.size()):
		var rp: Vector3 = rim_spots[ri] as Vector3
		var rr: float = rng.randf_range(36.0, 62.0)
		_add_local_decal(
			grp, "scorch_blast" if (ri % 3 != 2) else "oil_grime_streak",
			rp, Vector3.UP,
			Vector3(rr, 52.0, rr * (1.55 if (ri % 3 == 2) else 1.0)),
			Vector3.BACK, rng.randf_range(0.0, TAU) if (ri % 3 != 2) else rng.randf_range(-0.25, 0.25),
			0.92, 0.48, 2400.0
		)

static func _find_terrain_node(root: Node3D, anchor_node: Node3D) -> Node:
	if anchor_node != null and is_instance_valid(anchor_node) and anchor_node.has_method("sample_height"):
		return anchor_node
	var stk: Array[Node] = [root]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur.has_method("sample_height") and cur.has_method("is_ready"):
			return cur
		for ch in cur.get_children():
			stk.append(ch)
	return null

static func _sample_surface_y_and_n(
	tid: String,
	wx: float,
	wz: float,
	terrain_n: Node,
	battle_root: Node,
	fallback_y: float
) -> Array:
	if terrain_n != null and is_instance_valid(terrain_n) and bool(terrain_n.call("is_ready")):
		var wy: float = float(terrain_n.call("sample_height", wx, wz))
		var wn: Vector3 = Vector3.UP
		if terrain_n.has_method("sample_normal"):
			wn = terrain_n.call("sample_normal", wx, wz, 14.0) as Vector3
		return [wy, wn]
	if battle_root != null and is_instance_valid(battle_root):
		var cb_name: String = ""
		if tid == "scarif":
			cb_name = "_sample_scarif_island_y"
		elif tid == "hoth":
			cb_name = "_sample_hoth_snow_y"
		elif tid == "geonosis":
			cb_name = "_sample_geonosis_canyon_y"
		elif tid == "tatooine":
			cb_name = "_sample_tatooine_canyon_y"
		elif tid == "mandalore":
			cb_name = "_sample_mandalore_caldera_y"
		if not cb_name.is_empty() and battle_root.has_method(cb_name):
			var wy_b: float = float(battle_root.call(cb_name, wx, wz))
			return [wy_b, Vector3.UP]
	return [fallback_y, Vector3.UP]

static func _dress_surface_theater(tid: String, grp: Node3D, root: Node3D, anchor_node: Node3D) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = tid.hash() & 0x7fffffff
	var terrain_n: Node = _find_terrain_node(root, anchor_node)
	var battle_n: Node = root
	if battle_n.get_parent() != null and battle_n.get_parent().has_method("_sample_scarif_island_y"):
		battle_n = battle_n.get_parent()

	if tid == "scarif":
		var scarif_pads: Array = [
			Vector2(0.0, 480.0),
			Vector2(-760.0, 138.0),
			Vector2(762.0, 128.0),
			Vector2(612.0, -884.0),
		]
		for pad_xz in scarif_pads:
			var p2: Vector2 = pad_xz as Vector2
			_add_local_decal(
				grp, "bay_stripe_warning",
				Vector3(p2.x, -166.8, p2.y), Vector3.UP,
				Vector3(44.0, 14.0, 9.0), Vector3.BACK, 0.0,
				0.82, 0.50, 2200.0
			)
			_add_local_decal(
				grp, "scorch_blast",
				Vector3(p2.x + rng.randf_range(-16.0, 16.0), -166.8, p2.y + rng.randf_range(-14.0, 14.0)), Vector3.UP,
				Vector3(24.0, 14.0, 24.0), Vector3.ZERO, rng.randf_range(0.0, TAU),
				0.88, 0.50, 2200.0
			)
		var scarif_isles: Array = [
			Vector2(0.0, -340.0), Vector2(-78.0, -290.0), Vector2(82.0, -285.0),
			Vector2(-110.0, 492.0), Vector2(115.0, 468.0), Vector2(165.0, 415.0),
			Vector2(-255.0, 245.0), Vector2(315.0, 235.0), Vector2(415.0, -130.0),
			Vector2(305.0, 65.0), Vector2(-180.0, 498.0), Vector2(215.0, 452.0),
		]
		for sxz in scarif_isles:
			var s2: Vector2 = sxz as Vector2
			var samp: Array = _sample_surface_y_and_n(tid, s2.x, s2.y, terrain_n, battle_n, -166.5)
			var wy: float = float(samp[0])
			if wy < -169.4:
				continue
			var cr_r: float = rng.randf_range(22.0, 38.0)
			_add_local_decal(
				grp, "impact_crater",
				Vector3(s2.x, wy + 0.6, s2.y), samp[1] as Vector3,
				Vector3(cr_r, 12.0, cr_r), Vector3.ZERO, rng.randf_range(0.0, TAU),
				0.86, 0.45, 2200.0
			)
		return

	var fallback_y: float = -135.0
	var spots: Array = []
	if tid == "jakku":
		fallback_y = -135.0
		spots = [
			Vector2(-240.0, -260.0), Vector2(-360.0, -390.0), Vector2(-490.0, -540.0),
			Vector2(-140.0, -340.0), Vector2(-310.0, -180.0), Vector2(-420.0, -680.0),
			Vector2(-580.0, -610.0), Vector2(-220.0, -490.0), Vector2(-80.0, -210.0),
			Vector2(-460.0, -310.0), Vector2(-320.0, -620.0), Vector2(-620.0, -760.0),
			Vector2(-175.0, -85.0), Vector2(-530.0, -445.0),
		]
	elif tid == "hoth":
		fallback_y = -114.0
		spots = [
			Vector2(-115.0, -90.0), Vector2(85.0, -140.0), Vector2(-190.0, -240.0),
			Vector2(170.0, -265.0), Vector2(-45.0, -310.0), Vector2(40.0, -420.0),
			Vector2(-220.0, -460.0), Vector2(215.0, -490.0), Vector2(-80.0, -590.0),
			Vector2(120.0, -640.0), Vector2(-150.0, 45.0), Vector2(130.0, 20.0),
			Vector2(0.0, -195.0), Vector2(-290.0, -340.0),
		]
	elif tid == "tatooine":
		fallback_y = -153.0
		spots = [
			Vector2(-120.0, -110.0), Vector2(110.0, -165.0), Vector2(-65.0, -295.0),
			Vector2(145.0, -340.0), Vector2(-195.0, -420.0), Vector2(60.0, -485.0),
			Vector2(-110.0, -610.0), Vector2(185.0, -660.0), Vector2(-240.0, -240.0),
			Vector2(210.0, -80.0), Vector2(-35.0, -40.0), Vector2(20.0, -740.0),
		]
	elif tid == "geonosis":
		fallback_y = -135.0
		spots = [
			Vector2(-160.0, -120.0), Vector2(150.0, -145.0), Vector2(-245.0, -165.0),
			Vector2(235.0, -195.0), Vector2(-80.0, -290.0), Vector2(95.0, -340.0),
			Vector2(-190.0, -430.0), Vector2(210.0, -460.0), Vector2(-320.0, -580.0),
			Vector2(290.0, -620.0), Vector2(0.0, -520.0), Vector2(-125.0, -740.0),
			Vector2(140.0, -780.0), Vector2(-220.0, 60.0), Vector2(195.0, 90.0),
		]
	elif tid == "mandalore":
		fallback_y = -132.0
		spots = [
			Vector2(-180.0, -150.0), Vector2(165.0, -175.0), Vector2(-95.0, -320.0),
			Vector2(120.0, -365.0), Vector2(-280.0, -440.0), Vector2(265.0, -470.0),
			Vector2(0.0, -540.0), Vector2(-190.0, -680.0), Vector2(210.0, -720.0),
			Vector2(-350.0, -290.0), Vector2(340.0, -310.0), Vector2(-110.0, 75.0),
			Vector2(135.0, 45.0), Vector2(20.0, -860.0),
		]

	for si in range(spots.size()):
		var pt: Vector2 = spots[si] as Vector2
		var samp: Array = _sample_surface_y_and_n(tid, pt.x, pt.y, terrain_n, battle_n, fallback_y)
		var wy: float = float(samp[0])
		var wn: Vector3 = samp[1] as Vector3
		var cr_rad: float = rng.randf_range(28.0, 58.0)
		var dec_style: String = "impact_crater" if (si % 4 != 3) else "scorch_blast"
		var mod_tint: Color = Color(0.90, 0.94, 1.0, 0.88) if tid == "hoth" else Color(1.0, 0.98, 0.95, 0.92)
		_add_local_decal(
			grp, dec_style,
			Vector3(pt.x, wy + 1.0, pt.y), wn,
			Vector3(cr_rad, 34.0, cr_rad), Vector3.ZERO, rng.randf_range(0.0, TAU),
			0.88, 0.42, 2600.0, mod_tint
		)

# ---------------------------------------------------------------------------
# Decal Node Construction & Orthonormal Orientation
# ---------------------------------------------------------------------------
static func _create_decal_node(
	style: String,
	size: Vector3,
	albedo_mix: float = 0.90,
	normal_fade: float = 0.45,
	fade_dist: float = 1200.0,
	mod_col: Color = Color.WHITE,
	emissive_energy: float = 1.15
) -> Decal:
	var pack: Dictionary = get_style_textures(style)
	var dec := Decal.new()
	dec.size = size
	dec.texture_albedo = pack["albedo"] as Texture2D
	dec.texture_normal = pack["normal"] as Texture2D
	dec.texture_orm = pack["orm"] as Texture2D
	if pack.has("emission"):
		dec.texture_emission = pack["emission"] as Texture2D
		dec.emission_energy = maxf(0.0, emissive_energy)
	dec.albedo_mix = clampf(albedo_mix, 0.0, 1.0)
	dec.normal_fade = clampf(normal_fade, 0.0, 0.99)
	dec.upper_fade = 0.22
	dec.lower_fade = 0.28
	dec.modulate = mod_col
	dec.distance_fade_enabled = true
	dec.distance_fade_begin = maxf(60.0, fade_dist * 0.72)
	dec.distance_fade_length = maxf(40.0, fade_dist * 0.28)
	dec.cull_mask = 1048575
	return dec

static func _basis_from_normal(world_normal: Vector3, tangent_hint: Vector3 = Vector3.ZERO, yaw_rad: float = 0.0) -> Basis:
	var n: Vector3 = world_normal.normalized() if world_normal.length_squared() > 0.0001 else Vector3.UP
	var ref_z: Vector3 = tangent_hint
	if ref_z.length_squared() < 0.0001 or absf(n.dot(ref_z.normalized())) > 0.95:
		ref_z = Vector3.BACK if absf(n.y) > 0.90 else Vector3.DOWN
	var x_ax: Vector3 = n.cross(ref_z).normalized()
	if x_ax.length_squared() < 0.0001:
		x_ax = Vector3.RIGHT
	var z_ax: Vector3 = x_ax.cross(n).normalized()
	var b := Basis(x_ax, n, z_ax)
	if absf(yaw_rad) > 0.0001:
		b = Basis(n, yaw_rad) * b
	return b.orthonormalized()

static func _prune_live_decals() -> void:
	var kept: Array[Decal] = []
	for d in _live_decals:
		if d != null and is_instance_valid(d) and d.is_inside_tree():
			kept.append(d)
	_live_decals = kept

# ---------------------------------------------------------------------------
# Fast Cached 512x512 Procedural PBR Texture Generators (Albedo+Alpha, Normal, ORM)
# ---------------------------------------------------------------------------
static func _hash2i(ix: int, iy: int, seed_v: int, period: int) -> float:
	var x: int = ((ix % period) + period) % period
	var y: int = ((iy % period) + period) % period
	var h: int = (x * 374761393 + y * 668265263 + seed_v * 1442695041) & 0x7fffffff
	h = ((h ^ (h >> 13)) * 1274126177) & 0x7fffffff
	return float((h ^ (h >> 16)) & 0xffff) / 65535.0

static func _make_grid(period: int, seed_v: int) -> PackedFloat32Array:
	var g := PackedFloat32Array()
	g.resize(period * period)
	for j in range(period):
		var ro: int = j * period
		for i in range(period):
			g[ro + i] = _hash2i(i, j, seed_v, period)
	return g

static func _make_angular_ray_lut(slots: int, lobes1: int, lobes2: int, seed_v: int) -> PackedFloat32Array:
	var g1 := PackedFloat32Array(); g1.resize(lobes1)
	var g2 := PackedFloat32Array(); g2.resize(lobes2)
	for i in range(lobes1):
		g1[i] = _hash2i(i, 3, seed_v, lobes1)
	for j in range(lobes2):
		g2[j] = _hash2i(j, 7, seed_v + 53, lobes2)
	var lut := PackedFloat32Array()
	lut.resize(slots)
	for k in range(slots):
		var t: float = float(k) / float(slots)
		var f1: float = t * float(lobes1)
		var i0: int = int(floor(f1)) % lobes1
		var i1: int = (i0 + 1) % lobes1
		var u1: float = f1 - floor(f1)
		u1 = u1 * u1 * (3.0 - 2.0 * u1)
		var v1: float = g1[i0] + (g1[i1] - g1[i0]) * u1
		var f2: float = t * float(lobes2)
		var j0: int = int(floor(f2)) % lobes2
		var j1: int = (j0 + 1) % lobes2
		var u2: float = f2 - floor(f2)
		u2 = u2 * u2 * (3.0 - 2.0 * u2)
		var v2: float = g2[j0] + (g2[j1] - g2[j0]) * u2
		lut[k] = v1 * 0.62 + v2 * 0.38
	return lut

static func _precompute_axis_lut(n: int, freq: float, period: int) -> Array:
	var i0 := PackedInt32Array()
	var i1 := PackedInt32Array()
	var uu := PackedFloat32Array()
	i0.resize(n)
	i1.resize(n)
	uu.resize(n)
	var inv_n: float = 1.0 / float(n)
	for k in range(n):
		var f: float = float(k) * inv_n * freq
		var fl: int = int(floor(f))
		var t: float = f - float(fl)
		i0[k] = ((fl % period) + period) % period
		i1[k] = (i0[k] + 1) % period
		uu[k] = t * t * (3.0 - 2.0 * t)
	return [i0, i1, uu]

static func _height_to_normal_tex(ht: PackedFloat32Array, n: int, strength: float) -> Texture2D:
	var out := PackedByteArray()
	out.resize(n * n * 3)
	for y in range(n):
		var ym: int = maxi(0, y - 1) * n
		var y0: int = y * n
		var yp: int = mini(n - 1, y + 1) * n
		for x in range(n):
			var xm: int = maxi(0, x - 1)
			var xp: int = mini(n - 1, x + 1)
			var gx: float = (ht[ym + xp] + 2.0 * ht[y0 + xp] + ht[yp + xp]) - (ht[ym + xm] + 2.0 * ht[y0 + xm] + ht[yp + xm])
			var gy: float = (ht[yp + xm] + 2.0 * ht[yp + x] + ht[yp + xp]) - (ht[ym + xm] + 2.0 * ht[ym + x] + ht[ym + xp])
			var nx: float = -gx * strength
			var ny: float = gy * strength
			var inv_l: float = 1.0 / sqrt(nx * nx + ny * ny + 1.0)
			var o: int = (y0 + x) * 3
			var rx: float = nx * inv_l * 127.5 + 127.5
			var ry: float = ny * inv_l * 127.5 + 127.5
			var rz: float = inv_l * 127.5 + 127.5
			out[o] = 0 if rx < 0.0 else (255 if rx > 255.0 else int(rx))
			out[o + 1] = 0 if ry < 0.0 else (255 if ry > 255.0 else int(ry))
			out[o + 2] = 0 if rz < 0.0 else (255 if rz > 255.0 else int(rz))
	var nimg := Image.create_from_data(n, n, false, Image.FORMAT_RGB8, out)
	nimg.generate_mipmaps()
	return ImageTexture.create_from_image(nimg)

static func _finalize_pack(alb_bytes: PackedByteArray, orm_bytes: PackedByteArray, ht: PackedFloat32Array, n: int, norm_str: float) -> Dictionary:
	var aimg := Image.create_from_data(n, n, false, Image.FORMAT_RGBA8, alb_bytes)
	aimg.generate_mipmaps()
	var oimg := Image.create_from_data(n, n, false, Image.FORMAT_RGB8, orm_bytes)
	oimg.generate_mipmaps()
	return {
		"albedo": ImageTexture.create_from_image(aimg),
		"normal": _height_to_normal_tex(ht, n, norm_str),
		"orm": ImageTexture.create_from_image(oimg),
	}

static func _build_style_pack(style: String) -> Dictionary:
	if style == "oil_grime_streak":
		return _gen_oil_grime_streak()
	if style == "bay_stripe_warning":
		return _gen_bay_stripe_warning()
	if style == "impact_crater":
		return _gen_impact_crater()
	return _gen_scorch_blast()

static func _gen_scorch_blast() -> Dictionary:
	var n: int = TEX_SIZE
	var inv_n: float = 1.0 / float(n)
	var g1 := _make_grid(10, 101)
	var g2 := _make_grid(28, 211)
	var ray_lut := _make_angular_ray_lut(512, 20, 44, 307)
	var l1x: Array = _precompute_axis_lut(n, 10.0, 10)
	var l2x: Array = _precompute_axis_lut(n, 28.0, 28)
	var l1y: Array = _precompute_axis_lut(n, 10.0, 10)
	var l2y: Array = _precompute_axis_lut(n, 28.0, 28)
	var i1x: PackedInt32Array = l1x[0]; var j1x: PackedInt32Array = l1x[1]; var u1x: PackedFloat32Array = l1x[2]
	var i2x: PackedInt32Array = l2x[0]; var j2x: PackedInt32Array = l2x[1]; var u2x: PackedFloat32Array = l2x[2]
	var i1y: PackedInt32Array = l1y[0]; var j1y: PackedInt32Array = l1y[1]; var u1y: PackedFloat32Array = l1y[2]
	var i2y: PackedInt32Array = l2y[0]; var j2y: PackedInt32Array = l2y[1]; var u2y: PackedFloat32Array = l2y[2]

	var alb := PackedByteArray(); alb.resize(n * n * 4)
	var orm := PackedByteArray(); orm.resize(n * n * 3)
	var ht := PackedFloat32Array(); ht.resize(n * n)
	var ang_scale: float = 512.0 / TAU

	for y in range(n):
		var dy: float = (float(y) + 0.5) * inv_n * 2.0 - 1.0
		var dy2: float = dy * dy
		var r1a: int = i1y[y] * 10; var r1b: int = j1y[y] * 10; var vy1: float = u1y[y]
		var r2a: int = i2y[y] * 28; var r2b: int = j2y[y] * 28; var vy2: float = u2y[y]
		var row_i: int = y * n
		for x in range(n):
			var dx: float = (float(x) + 0.5) * inv_n * 2.0 - 1.0
			var dist: float = sqrt(dx * dx + dy2)
			var idx: int = row_i + x
			if dist >= 0.99:
				ht[idx] = 0.0
				var z4: int = idx * 4
				alb[z4] = 16; alb[z4 + 1] = 15; alb[z4 + 2] = 15; alb[z4 + 3] = 0
				var z3: int = idx * 3
				orm[z3] = 255; orm[z3 + 1] = 225; orm[z3 + 2] = 8
				continue

			var a1: float = g1[r1a + i1x[x]]; var b1: float = g1[r1a + j1x[x]]
			var c1: float = g1[r1b + i1x[x]]; var d1: float = g1[r1b + j1x[x]]
			var t1x: float = u1x[x]
			var n1: float = (a1 + (b1 - a1) * t1x) + ((c1 + (d1 - c1) * t1x) - (a1 + (b1 - a1) * t1x)) * vy1

			var a2: float = g2[r2a + i2x[x]]; var b2: float = g2[r2a + j2x[x]]
			var c2: float = g2[r2b + i2x[x]]; var d2: float = g2[r2b + j2x[x]]
			var t2x: float = u2x[x]
			var n2: float = (a2 + (b2 - a2) * t2x) + ((c2 + (d2 - c2) * t2x) - (a2 + (b2 - a2) * t2x)) * vy2

			var fbm: float = n1 * 0.62 + n2 * 0.38
			var ai: int = int((atan2(dy, dx) + PI) * ang_scale) & 511
			var rays: float = ray_lut[ai]

			var ray_w: float = 0.0 if dist < 0.14 else (1.0 if dist > 0.72 else (dist - 0.14) / 0.58)
			var wr: float = dist + (fbm - 0.5) * 0.22 - (rays - 0.46) * 0.26 * ray_w
			var edge_clip: float = 1.0 - smoothstep(0.80, 0.98, dist)
			var core: float = 1.0 - smoothstep(0.08, 0.34, wr)
			var rim_ring: float = smoothstep(0.18, 0.30, wr) * (1.0 - smoothstep(0.32, 0.50, wr))
			var outer_soot: float = (1.0 - smoothstep(0.20, 0.86, wr)) * (0.45 + 0.55 * rays)
			var alpha: float = clampf((core * 0.94 + rim_ring * 0.68 + outer_soot * 0.76) * edge_clip, 0.0, 0.94)

			# Deep carbonized black soot core, subtle warm heat-blistered umber halo, streaky charcoal rays
			var col_r: float = (0.085 + rim_ring * 0.105) * (0.72 + 0.45 * n2)
			var col_g: float = (0.080 + rim_ring * 0.072) * (0.72 + 0.45 * n2)
			var col_b: float = (0.078 + rim_ring * 0.052) * (0.72 + 0.45 * n2)
			col_r = col_r * (1.0 - core * 0.68) + 0.032 * core * 0.68
			col_g = col_g * (1.0 - core * 0.68) + 0.030 * core * 0.68
			col_b = col_b * (1.0 - core * 0.68) + 0.032 * core * 0.68

			var ao_v: float = clampf(1.0 - core * 0.70 - outer_soot * 0.34, 0.22, 1.0)
			# Matte carbon soot (0.90), subtly blistered oxide metal edge (0.46) -> ZERO chrome donut glare!
			var rgh_v: float = clampf(0.90 - rim_ring * 0.36 + (n2 - 0.5) * 0.08, 0.44, 0.96)
			var met_v: float = clampf(0.02 + rim_ring * 0.26, 0.02, 0.32)

			ht[idx] = (-core * 0.48 + rim_ring * 0.24 + (n2 - 0.5) * 0.12 * (core + rim_ring)) * edge_clip
			var o4: int = idx * 4
			alb[o4] = int(clampf(col_r * 255.0, 0.0, 255.0))
			alb[o4 + 1] = int(clampf(col_g * 255.0, 0.0, 255.0))
			alb[o4 + 2] = int(clampf(col_b * 255.0, 0.0, 255.0))
			alb[o4 + 3] = int(clampf(alpha * 255.0, 0.0, 255.0))
			var o3: int = idx * 3
			orm[o3] = int(clampf(ao_v * 255.0, 0.0, 255.0))
			orm[o3 + 1] = int(clampf(rgh_v * 255.0, 0.0, 255.0))
			orm[o3 + 2] = int(clampf(met_v * 255.0, 0.0, 255.0))

	return _finalize_pack(alb, orm, ht, n, 2.0)

static func _gen_oil_grime_streak() -> Dictionary:
	var n: int = TEX_SIZE
	var inv_n: float = 1.0 / float(n)
	# Painterly low-to-medium column frequency (8 & 16) for bold realistic oil runs (zero comb-striping!)
	var g_col1 := _make_grid(8, 409)
	var g_col2 := _make_grid(16, 521)
	var g_fine := _make_grid(24, 613)
	var l1x: Array = _precompute_axis_lut(n, 8.0, 8)
	var l2x: Array = _precompute_axis_lut(n, 16.0, 16)
	var lfx: Array = _precompute_axis_lut(n, 24.0, 24)
	var l1y: Array = _precompute_axis_lut(n, 2.5, 8)
	var l2y: Array = _precompute_axis_lut(n, 5.0, 16)
	var lfy: Array = _precompute_axis_lut(n, 18.0, 24)
	var i1x: PackedInt32Array = l1x[0]; var j1x: PackedInt32Array = l1x[1]; var u1x: PackedFloat32Array = l1x[2]
	var i2x: PackedInt32Array = l2x[0]; var j2x: PackedInt32Array = l2x[1]; var u2x: PackedFloat32Array = l2x[2]
	var ifx: PackedInt32Array = lfx[0]; var jfx: PackedInt32Array = lfx[1]; var ufx: PackedFloat32Array = lfx[2]
	var i1y: PackedInt32Array = l1y[0]; var j1y: PackedInt32Array = l1y[1]; var u1y: PackedFloat32Array = l1y[2]
	var i2y: PackedInt32Array = l2y[0]; var j2y: PackedInt32Array = l2y[1]; var u2y: PackedFloat32Array = l2y[2]
	var ify: PackedInt32Array = lfy[0]; var jfy: PackedInt32Array = lfy[1]; var ufy: PackedFloat32Array = lfy[2]

	var alb := PackedByteArray(); alb.resize(n * n * 4)
	var orm := PackedByteArray(); orm.resize(n * n * 3)
	var ht := PackedFloat32Array(); ht.resize(n * n)

	for y in range(n):
		var v: float = (float(y) + 0.5) * inv_n
		var r1a: int = i1y[y] * 8; var r1b: int = j1y[y] * 8; var vy1: float = u1y[y]
		var r2a: int = i2y[y] * 16; var r2b: int = j2y[y] * 16; var vy2: float = u2y[y]
		var rfa: int = ify[y] * 24; var rfb: int = jfy[y] * 24; var vyf: float = ufy[y]
		var row_i: int = y * n
		var head_env: float = smoothstep(0.04, 0.20, v) * (1.0 - smoothstep(0.30, 0.92, v))
		var tail_env: float = smoothstep(0.12, 0.26, v) * (1.0 - smoothstep(0.54, 0.95, v))
		var width_taper: float = lerpf(0.36, 0.16, smoothstep(0.16, 0.90, v))
		for x in range(n):
			var u: float = (float(x) + 0.5) * inv_n
			var dx: float = absf(u - 0.5)
			var a1: float = g_col1[r1a + i1x[x]]; var b1: float = g_col1[r1a + j1x[x]]
			var c1v: float = g_col1[r1b + i1x[x]]; var d1: float = g_col1[r1b + j1x[x]]
			var t1x: float = u1x[x]
			var c1: float = (a1 + (b1 - a1) * t1x) + ((c1v + (d1 - c1v) * t1x) - (a1 + (b1 - a1) * t1x)) * vy1

			var a2: float = g_col2[r2a + i2x[x]]; var b2: float = g_col2[r2a + j2x[x]]
			var c2v: float = g_col2[r2b + i2x[x]]; var d2: float = g_col2[r2b + j2x[x]]
			var t2x: float = u2x[x]
			var c2: float = (a2 + (b2 - a2) * t2x) + ((c2v + (d2 - c2v) * t2x) - (a2 + (b2 - a2) * t2x)) * vy2

			var af: float = g_fine[rfa + ifx[x]]; var bf: float = g_fine[rfa + jfx[x]]
			var cfv: float = g_fine[rfb + ifx[x]]; var df: float = g_fine[rfb + jfx[x]]
			var tfx: float = ufx[x]
			var cf: float = (af + (bf - af) * tfx) + ((cfv + (df - cfv) * tfx) - (af + (bf - af) * tfx)) * vyf

			var lat_mask: float = 1.0 - smoothstep(width_taper * 0.30, width_taper + 0.14 * c1, dx)
			var filaments: float = smoothstep(0.30, 0.78, c1 * 0.62 + c2 * 0.38)
			var puddle: float = smoothstep(0.16, 0.58, head_env * (0.72 + 0.28 * cf)) * (1.0 - smoothstep(0.10, 0.34, dx))
			var drip: float = tail_env * lat_mask * filaments
			var density: float = clampf(puddle * 0.88 + drip * 0.90, 0.0, 1.0)
			var alpha: float = clampf(smoothstep(0.06, 0.72, density) * 0.90, 0.0, 0.90)

			# Deep dark oily soot/sepia stain (true dielectric: metallic = 0.0 so ZERO silver glare!)
			var wet_core: float = smoothstep(0.42, 0.84, density)
			var col_r: float = lerpf(0.12, 0.048, wet_core) * (0.78 + 0.36 * cf)
			var col_g: float = lerpf(0.105, 0.042, wet_core) * (0.78 + 0.36 * cf)
			var col_b: float = lerpf(0.095, 0.038, wet_core) * (0.78 + 0.36 * cf)

			var ao_v: float = clampf(1.0 - density * 0.56, 0.34, 1.0)
			var rgh_v: float = clampf(lerpf(0.86, 0.30, wet_core) + (cf - 0.5) * 0.08, 0.26, 0.92)
			var met_v: float = 0.02

			var idx: int = row_i + x
			ht[idx] = density * 0.12 + (cf - 0.5) * 0.03 * alpha
			var o4: int = idx * 4
			alb[o4] = int(clampf(col_r * 255.0, 0.0, 255.0))
			alb[o4 + 1] = int(clampf(col_g * 255.0, 0.0, 255.0))
			alb[o4 + 2] = int(clampf(col_b * 255.0, 0.0, 255.0))
			alb[o4 + 3] = int(clampf(alpha * 255.0, 0.0, 255.0))
			var o3: int = idx * 3
			orm[o3] = int(clampf(ao_v * 255.0, 0.0, 255.0))
			orm[o3 + 1] = int(clampf(rgh_v * 255.0, 0.0, 255.0))
			orm[o3 + 2] = int(clampf(met_v * 255.0, 0.0, 255.0))

	return _finalize_pack(alb, orm, ht, n, 0.9)

static func _gen_bay_stripe_warning() -> Dictionary:
	var n: int = TEX_SIZE
	var inv_n: float = 1.0 / float(n)
	var g_chip1 := _make_grid(14, 701)
	var g_chip2 := _make_grid(36, 823)
	var g_scuff := _make_grid(20, 919)
	var l1x: Array = _precompute_axis_lut(n, 14.0, 14)
	var l2x: Array = _precompute_axis_lut(n, 36.0, 36)
	var lsx: Array = _precompute_axis_lut(n, 20.0, 20)
	var l1y: Array = _precompute_axis_lut(n, 14.0, 14)
	var l2y: Array = _precompute_axis_lut(n, 36.0, 36)
	var lsy: Array = _precompute_axis_lut(n, 8.0, 20)
	var i1x: PackedInt32Array = l1x[0]; var j1x: PackedInt32Array = l1x[1]; var u1x: PackedFloat32Array = l1x[2]
	var i2x: PackedInt32Array = l2x[0]; var j2x: PackedInt32Array = l2x[1]; var u2x: PackedFloat32Array = l2x[2]
	var isx: PackedInt32Array = lsx[0]; var jsx: PackedInt32Array = lsx[1]; var usx: PackedFloat32Array = lsx[2]
	var i1y: PackedInt32Array = l1y[0]; var j1y: PackedInt32Array = l1y[1]; var u1y: PackedFloat32Array = l1y[2]
	var i2y: PackedInt32Array = l2y[0]; var j2y: PackedInt32Array = l2y[1]; var u2y: PackedFloat32Array = l2y[2]
	var isy: PackedInt32Array = lsy[0]; var jsy: PackedInt32Array = lsy[1]; var usy: PackedFloat32Array = lsy[2]

	var alb := PackedByteArray(); alb.resize(n * n * 4)
	var orm := PackedByteArray(); orm.resize(n * n * 3)
	var ht := PackedFloat32Array(); ht.resize(n * n)

	for y in range(n):
		var v: float = (float(y) + 0.5) * inv_n
		var r1a: int = i1y[y] * 14; var r1b: int = j1y[y] * 14; var vy1: float = u1y[y]
		var r2a: int = i2y[y] * 36; var r2b: int = j2y[y] * 36; var vy2: float = u2y[y]
		var rsa: int = isy[y] * 20; var rsb: int = jsy[y] * 20; var vys: float = usy[y]
		var row_i: int = y * n
		var edge_v: float = smoothstep(0.04, 0.09, v) * (1.0 - smoothstep(0.91, 0.96, v))
		var in_hazard: bool = (v >= 0.24 and v <= 0.76)
		var in_rail: bool = (v >= 0.11 and v <= 0.17) or (v >= 0.83 and v <= 0.89)
		for x in range(n):
			var u: float = (float(x) + 0.5) * inv_n
			var edge_u: float = smoothstep(0.02, 0.06, u) * (1.0 - smoothstep(0.94, 0.98, u))
			var a1: float = g_chip1[r1a + i1x[x]]; var b1: float = g_chip1[r1a + j1x[x]]
			var c1: float = g_chip1[r1b + i1x[x]]; var d1: float = g_chip1[r1b + j1x[x]]
			var t1x: float = u1x[x]
			var n1: float = (a1 + (b1 - a1) * t1x) + ((c1 + (d1 - c1) * t1x) - (a1 + (b1 - a1) * t1x)) * vy1

			var a2: float = g_chip2[r2a + i2x[x]]; var b2: float = g_chip2[r2a + j2x[x]]
			var c2: float = g_chip2[r2b + i2x[x]]; var d2: float = g_chip2[r2b + j2x[x]]
			var t2x: float = u2x[x]
			var n2: float = (a2 + (b2 - a2) * t2x) + ((c2 + (d2 - c2) * t2x) - (a2 + (b2 - a2) * t2x)) * vy2

			var asv: float = g_scuff[rsa + isx[x]]; var bsv: float = g_scuff[rsa + jsx[x]]
			var csv: float = g_scuff[rsb + isx[x]]; var dsv: float = g_scuff[rsb + jsx[x]]
			var tsx: float = usx[x]
			var nsc: float = (asv + (bsv - asv) * tsx) + ((csv + (dsv - csv) * tsx) - (asv + (bsv - asv) * tsx)) * vys

			var paint_mask: float = 0.0
			var col_r: float = 0.12
			var col_g: float = 0.13
			var col_b: float = 0.14
			if in_hazard:
				# Crisp bold 45-deg industrial caution stripes sized for ~5:1 decal bar aspect
				var diag: float = fposmod(u * 8.0 + v * 1.4, 1.0)
				paint_mask = 1.0
				if diag < 0.50:
					col_r = 0.78
					col_g = 0.56
					col_b = 0.14
				else:
					col_r = 0.10
					col_g = 0.11
					col_b = 0.125
			elif in_rail:
				var seg_u: float = fposmod(u * 10.0, 1.0)
				if seg_u > 0.12 and seg_u < 0.88:
					paint_mask = 0.90
					col_r = 0.72
					col_g = 0.73
					col_b = 0.70

			var chip_n: float = n1 * 0.55 + n2 * 0.45
			var wear_cut: float = smoothstep(0.28, 0.44, chip_n) * (1.0 - smoothstep(0.72, 0.92, nsc) * 0.62)
			var grime_tint: float = 0.74 + 0.32 * nsc
			var alpha: float = clampf(paint_mask * wear_cut * edge_u * edge_v, 0.0, 0.90)
			var dirt_halo: float = smoothstep(0.45, 0.80, n1) * (1.0 - paint_mask) * edge_u * edge_v * 0.16
			if dirt_halo > alpha:
				alpha = dirt_halo
				col_r = 0.10
				col_g = 0.10
				col_b = 0.11

			col_r *= grime_tint
			col_g *= grime_tint
			col_b *= grime_tint

			var edge_chip: float = smoothstep(0.24, 0.36, chip_n) * (1.0 - smoothstep(0.36, 0.48, chip_n))
			var ao_v: float = clampf(0.88 - dirt_halo * 0.60 - (1.0 - grime_tint) * 0.24, 0.46, 1.0)
			var rgh_v: float = clampf(lerpf(0.74, 0.36, edge_chip * 0.65) + (n2 - 0.5) * 0.10, 0.30, 0.88)
			var met_v: float = lerpf(0.06, 0.42, edge_chip * 0.65)

			var idx: int = row_i + x
			ht[idx] = alpha * 0.16 + (n2 - 0.5) * 0.03 * alpha
			var o4: int = idx * 4
			alb[o4] = int(clampf(col_r * 255.0, 0.0, 255.0))
			alb[o4 + 1] = int(clampf(col_g * 255.0, 0.0, 255.0))
			alb[o4 + 2] = int(clampf(col_b * 255.0, 0.0, 255.0))
			alb[o4 + 3] = int(clampf(alpha * 255.0, 0.0, 255.0))
			var o3: int = idx * 3
			orm[o3] = int(clampf(ao_v * 255.0, 0.0, 255.0))
			orm[o3 + 1] = int(clampf(rgh_v * 255.0, 0.0, 255.0))
			orm[o3 + 2] = int(clampf(met_v * 255.0, 0.0, 255.0))

	return _finalize_pack(alb, orm, ht, n, 1.8)

static func _gen_impact_crater() -> Dictionary:
	var n: int = TEX_SIZE
	var inv_n: float = 1.0 / float(n)
	var g1 := _make_grid(10, 1013)
	var g2 := _make_grid(28, 1151)
	var g3 := _make_grid(44, 1483)
	var ray_lut := _make_angular_ray_lut(512, 18, 36, 1297)
	var l1x: Array = _precompute_axis_lut(n, 10.0, 10)
	var l2x: Array = _precompute_axis_lut(n, 28.0, 28)
	var l3x: Array = _precompute_axis_lut(n, 44.0, 44)
	var l1y: Array = _precompute_axis_lut(n, 10.0, 10)
	var l2y: Array = _precompute_axis_lut(n, 28.0, 28)
	var l3y: Array = _precompute_axis_lut(n, 44.0, 44)
	var i1x: PackedInt32Array = l1x[0]; var j1x: PackedInt32Array = l1x[1]; var u1x: PackedFloat32Array = l1x[2]
	var i2x: PackedInt32Array = l2x[0]; var j2x: PackedInt32Array = l2x[1]; var u2x: PackedFloat32Array = l2x[2]
	var i3x: PackedInt32Array = l3x[0]; var j3x: PackedInt32Array = l3x[1]; var u3x: PackedFloat32Array = l3x[2]
	var i1y: PackedInt32Array = l1y[0]; var j1y: PackedInt32Array = l1y[1]; var u1y: PackedFloat32Array = l1y[2]
	var i2y: PackedInt32Array = l2y[0]; var j2y: PackedInt32Array = l2y[1]; var u2y: PackedFloat32Array = l2y[2]
	var i3y: PackedInt32Array = l3y[0]; var j3y: PackedInt32Array = l3y[1]; var u3y: PackedFloat32Array = l3y[2]

	var alb := PackedByteArray(); alb.resize(n * n * 4)
	var orm := PackedByteArray(); orm.resize(n * n * 3)
	var emi := PackedByteArray(); emi.resize(n * n * 3)
	var ht := PackedFloat32Array(); ht.resize(n * n)
	var ang_scale: float = 512.0 / TAU

	for y in range(n):
		var dy: float = (float(y) + 0.5) * inv_n * 2.0 - 1.0
		var dy2: float = dy * dy
		var r1a: int = i1y[y] * 10; var r1b: int = j1y[y] * 10; var vy1: float = u1y[y]
		var r2a: int = i2y[y] * 28; var r2b: int = j2y[y] * 28; var vy2: float = u2y[y]
		var r3a: int = i3y[y] * 44; var r3b: int = j3y[y] * 44; var vy3: float = u3y[y]
		var row_i: int = y * n
		for x in range(n):
			var dx: float = (float(x) + 0.5) * inv_n * 2.0 - 1.0
			var dist: float = sqrt(dx * dx + dy2)
			var idx: int = row_i + x
			if dist >= 0.99:
				ht[idx] = 0.0
				var z4: int = idx * 4
				alb[z4] = 28; alb[z4 + 1] = 25; alb[z4 + 2] = 22; alb[z4 + 3] = 0
				var z3: int = idx * 3
				orm[z3] = 255; orm[z3 + 1] = 238; orm[z3 + 2] = 4
				emi[z3] = 0; emi[z3 + 1] = 0; emi[z3 + 2] = 0
				continue

			var a1: float = g1[r1a + i1x[x]]; var b1: float = g1[r1a + j1x[x]]
			var c1: float = g1[r1b + i1x[x]]; var d1: float = g1[r1b + j1x[x]]
			var t1x: float = u1x[x]
			var n1: float = (a1 + (b1 - a1) * t1x) + ((c1 + (d1 - c1) * t1x) - (a1 + (b1 - a1) * t1x)) * vy1

			var a2: float = g2[r2a + i2x[x]]; var b2: float = g2[r2a + j2x[x]]
			var c2: float = g2[r2b + i2x[x]]; var d2: float = g2[r2b + j2x[x]]
			var t2x: float = u2x[x]
			var n2: float = (a2 + (b2 - a2) * t2x) + ((c2 + (d2 - c2) * t2x) - (a2 + (b2 - a2) * t2x)) * vy2

			var a3: float = g3[r3a + i3x[x]]; var b3: float = g3[r3a + j3x[x]]
			var c3: float = g3[r3b + i3x[x]]; var d3: float = g3[r3b + j3x[x]]
			var t3x: float = u3x[x]
			var n3: float = (a3 + (b3 - a3) * t3x) + ((c3 + (d3 - c3) * t3x) - (a3 + (b3 - a3) * t3x)) * vy3

			var fbm: float = n1 * 0.54 + n2 * 0.32 + n3 * 0.14
			var ai: int = int((atan2(dy, dx) + PI) * ang_scale) & 511
			var ejecta_ray: float = ray_lut[ai]

			var ray_w: float = 0.0 if dist < 0.22 else (1.0 if dist > 0.78 else (dist - 0.22) / 0.56)
			var wr: float = dist + (fbm - 0.5) * 0.20 - (ejecta_ray - 0.48) * 0.24 * ray_w
			var edge_clip: float = 1.0 - smoothstep(0.82, 0.98, dist)

			# Deep recessed pit, steep craggy inner scarp, sharp raised ejecta lip, streaky outer blast apron
			var pit: float = 1.0 - smoothstep(0.16, 0.37, wr)
			var inner_scarp: float = smoothstep(0.28, 0.38, wr) * (1.0 - smoothstep(0.39, 0.48, wr))
			var ejecta_rim: float = smoothstep(0.33, 0.44, wr) * (1.0 - smoothstep(0.46, 0.65, wr))
			var ash_throw: float = (1.0 - smoothstep(0.34, 0.92, wr)) * (0.44 + 0.56 * ejecta_ray)
			var alpha: float = clampf((pit * 0.97 + inner_scarp * 0.92 + ejecta_rim * 0.88 + ash_throw * 0.72) * edge_clip, 0.0, 0.96)

			# Ridged cracked magma-ember veins embedded in carbonized central ash floor
			var crack_a: float = pow(clampf(1.0 - absf(n2 * 2.0 - 1.0), 0.0, 1.0), 3.6)
			var crack_b: float = pow(clampf(1.0 - absf(n3 * 2.0 - 1.0), 0.0, 1.0), 4.0)
			var ember_vein: float = clampf((crack_a * 0.85 + crack_b * 0.65) * pit * (1.0 - smoothstep(0.08, 0.36, wr)), 0.0, 1.0)
			var pale_ash_ring: float = inner_scarp * smoothstep(0.45, 0.82, fbm) * 0.34

			# High-contrast carbonized crater bed vs pale shocked ash inner lip vs dark burnt ejecta rays
			var col_r: float = (0.145 + ejecta_rim * 0.135 + pale_ash_ring * 0.28) * (0.72 + 0.48 * fbm)
			var col_g: float = (0.120 + ejecta_rim * 0.105 + pale_ash_ring * 0.25) * (0.72 + 0.48 * fbm)
			var col_b: float = (0.105 + ejecta_rim * 0.082 + pale_ash_ring * 0.22) * (0.72 + 0.48 * fbm)
			col_r = col_r * (1.0 - pit * 0.86) + 0.032 * pit * 0.86 + ember_vein * 0.62
			col_g = col_g * (1.0 - pit * 0.86) + 0.028 * pit * 0.86 + ember_vein * 0.22
			col_b = col_b * (1.0 - pit * 0.86) + 0.028 * pit * 0.86 + ember_vein * 0.04

			var glass_slag: float = smoothstep(0.74, 0.92, n2) * (pit + inner_scarp * 0.5)
			var ao_v: float = clampf(1.0 - pit * 0.84 - ash_throw * 0.28 + ejecta_rim * 0.12, 0.14, 1.0)
			var rgh_v: float = clampf(0.92 - glass_slag * 0.48 + (n3 - 0.5) * 0.08, 0.36, 0.98)
			var met_v: float = clampf(0.02 + glass_slag * 0.18, 0.02, 0.24)

			# Sharper rim-lip normal relief (deep concave pit, steep escarpment wall, sharp craggy ejecta ridge)
			var ridge_bump: float = (n2 - 0.5) * 0.28 * ejecta_rim + (n3 - 0.5) * 0.18 * (pit + inner_scarp)
			ht[idx] = (-pit * 1.12 + ejecta_rim * 0.78 + inner_scarp * 0.26 + ridge_bump - ember_vein * 0.16) * edge_clip

			var o4: int = idx * 4
			alb[o4] = int(clampf(col_r * 255.0, 0.0, 255.0))
			alb[o4 + 1] = int(clampf(col_g * 255.0, 0.0, 255.0))
			alb[o4 + 2] = int(clampf(col_b * 255.0, 0.0, 255.0))
			alb[o4 + 3] = int(clampf(alpha * 255.0, 0.0, 255.0))
			var o3: int = idx * 3
			orm[o3] = int(clampf(ao_v * 255.0, 0.0, 255.0))
			orm[o3 + 1] = int(clampf(rgh_v * 255.0, 0.0, 255.0))
			orm[o3 + 2] = int(clampf(met_v * 255.0, 0.0, 255.0))

			# Central glowing ember-ash emission map (crisp fiery veins inside pit, zero outside)
			var em_hot: float = smoothstep(0.18, 0.95, ember_vein) * edge_clip
			var em_r: float = clampf(em_hot * 1.15, 0.0, 1.0)
			var em_g: float = clampf(pow(em_hot, 1.55) * 0.56, 0.0, 1.0)
			var em_b: float = clampf(pow(em_hot, 2.40) * 0.14, 0.0, 1.0)
			emi[o3] = int(em_r * 255.0)
			emi[o3 + 1] = int(em_g * 255.0)
			emi[o3 + 2] = int(em_b * 255.0)

	var pack: Dictionary = _finalize_pack(alb, orm, ht, n, 5.4)
	var eimg := Image.create_from_data(n, n, false, Image.FORMAT_RGB8, emi)
	eimg.generate_mipmaps()
	pack["emission"] = ImageTexture.create_from_image(eimg)
	return pack
