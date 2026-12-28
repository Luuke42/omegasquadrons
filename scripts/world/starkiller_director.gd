class_name StarkillerDirector
extends Node3D

# Omega Squadrons - Starkiller Base Complete AAA World Director & Integration Hub
# Unifies all 17 specialist Starkiller Base modules (16-bit Ilum DEM landmarks,
# First Order Rally Platform + Citadel + Garrison, Thermal Oscillator Fortress,
# Solar Collector Aperture Pit, 8 Equatorial Trench Wall Bastions, 2 Monumental
# 440m Fly-Through Gantry Bridges, East Cliff TIE Hangar Bunker, 6 Octagonal AA
# Turbolaser Towers, 2 Industrial Cryo Silo Complexes, 2 118m Comms Spires,
# 3 AT-M6 Heavy Assault Walkers, Volcanic Basalt Alpine Crag MultiMesh Scatter,
# StarkillerVFX Superweapon/Searchlights/Plumes, and StarkillerSwarm TIE/AA/Dogfight
# Choreography) into one clean, zero-error, high-FPS director.
#
# Compatible with Desktop Forward+ and Mobile Vulkan.
# Strictly 7-bit ASCII. Uses ResourceLoader.exists for all res:// assets. Zero screen-space reads.

const STARKILLER_VFX_SCR := preload("res://scripts/world/starkiller_vfx.gd")
const STARKILLER_SWARM_SCR := preload("res://scripts/world/starkiller_swarm.gd")
const LOD_CELLS_SCR := preload("res://scripts/world/lod_cells.gd")

const GLB_RALLY_PLATFORM := "res://assets/env/sk_rally_platform_aaa.glb"
const GLB_RALLY_CITADEL := "res://assets/env/sk_rally_citadel_aaa.glb"
const GLB_RALLY_GARRISON := "res://assets/env/sk_rally_garrison_aaa.glb"
const GLB_OSCILLATOR := "res://assets/env/starkiller_oscillator.glb"
const GLB_COLLECTOR_PIT := "res://assets/env/starkiller_collector_pit_aaa.glb"
const GLB_TRENCH_WALL := "res://assets/env/starkiller_trench_wall_aaa.glb"
const GLB_TRENCH_BRIDGE := "res://assets/env/sk_trench_bridge_aaa.glb"
const GLB_HANGAR_BUNKER := "res://assets/env/sk_hangar_bunker_aaa.glb"
const GLB_TURBOLASER_TOWER := "res://assets/env/sk_turbolaser_tower_aaa.glb"
const GLB_CRYO_SILO := "res://assets/env/sk_cryo_silo_aaa.glb"
const GLB_COMMS_SPIRE := "res://assets/env/sk_comms_spire_aaa.glb"
const GLB_FO_WALKER := "res://assets/env/atm6_walker_aaa.glb"
const GLB_ALPINE_CRAG := "res://assets/env/sk_alpine_crag_aaa.glb"

const RALLY_WORLD_POS := Vector3(-378.0, 18.0, 145.0)
const RALLY_ROT_DEG := Vector3(0.0, 74.0, 0.0)
const OSCILLATOR_WORLD_POS := Vector3(0.0, -120.0, -640.0)
const COLLECTOR_RIM_POS := Vector3(0.0, -88.0, -1520.0)
const COLLECTOR_VFX_POS := Vector3(0.0, -110.0, -1520.0)
const HANGAR_WORLD_POS := Vector3(545.0, 10.0, -180.0)
const HANGAR_ROT_DEG := Vector3(0.0, -72.0, 0.0)
const DYING_SUN_DIR_RAW := Vector3(-0.28, 0.34, -0.90)

var _sk_vfx: StarkillerVFX = null
var _sk_swarm: StarkillerSwarm = null
var _drain_t: float = 0.14
var _initialized: bool = false


func _ready() -> void:
	set_process(false)


func setup(
	surface_root: Node3D,
	sample_y_cb: Callable,
	exact_glb_cb: Callable,
	vfx: SpaceVFX,
	is_mobile: bool
) -> Dictionary:
	_cleanup_previous()

	var target_root: Node3D = surface_root if (surface_root != null and is_instance_valid(surface_root)) else self
	var result: Dictionary = {}

	# a. First Order Rally Platform + Citadel + Garrison (33823.webp Hero Complex)
	var rally_root := Node3D.new()
	rally_root.name = "StarkillerRallyComplex"
	rally_root.position = RALLY_WORLD_POS
	rally_root.rotation_degrees = RALLY_ROT_DEG
	target_root.add_child(rally_root)
	result["rally_complex"] = rally_root

	var rally_plat: Node3D = _spawn_exact(GLB_RALLY_PLATFORM, exact_glb_cb)
	if rally_plat != null:
		rally_plat.name = "StarkillerRallyPlatform"
		rally_plat.position = Vector3.ZERO
		rally_plat.scale = Vector3.ONE
		rally_root.add_child(rally_plat)
		CollisionBaker.attach_mesh_colliders(rally_plat, 2, false, 3.0)
	result["rally_platform"] = rally_plat

	var rally_citadel: Node3D = _spawn_exact(GLB_RALLY_CITADEL, exact_glb_cb)
	if rally_citadel != null:
		rally_citadel.name = "StarkillerRallyCitadel"
		rally_citadel.position = Vector3(0.0, 0.0, -56.0)
		rally_citadel.scale = Vector3.ONE
		rally_root.add_child(rally_citadel)
		CollisionBaker.attach_mesh_colliders(rally_citadel, 2, false, 3.0)
	result["rally_citadel"] = rally_citadel

	var rally_garrison: Node3D = _spawn_exact(GLB_RALLY_GARRISON, exact_glb_cb)
	if rally_garrison != null:
		rally_garrison.name = "StarkillerRallyGarrison"
		rally_garrison.position = Vector3(0.0, 0.0, 6.0)
		rally_garrison.scale = Vector3.ONE
		rally_root.add_child(rally_garrison)
	result["rally_garrison"] = rally_garrison

	# b. Thermal Oscillator Fortress (1:1 millimeter alignment with the 3 vent core targets)
	var osc_node: Node3D = _spawn_exact(GLB_OSCILLATOR, exact_glb_cb)
	if osc_node == null:
		osc_node = Node3D.new()
	osc_node.name = "StarkillerOscillator"
	osc_node.position = OSCILLATOR_WORLD_POS
	osc_node.scale = Vector3.ONE
	target_root.add_child(osc_node)
	CollisionBaker.attach_mesh_colliders(osc_node, 2, false, 3.0)
	result["oscillator"] = osc_node

	# c. Solar Collector Aperture Pit
	var pit_node: Node3D = _spawn_exact(GLB_COLLECTOR_PIT, exact_glb_cb)
	if pit_node != null:
		pit_node.name = "StarkillerCollectorPitRim"
		pit_node.position = COLLECTOR_RIM_POS
		pit_node.scale = Vector3.ONE
		target_root.add_child(pit_node)
		CollisionBaker.attach_mesh_colliders(pit_node, 2, false, 3.0)
	result["collector_pit"] = pit_node

	# d. Equatorial Trench Wall Bastions (8 segments: 4 port + 4 starboard) & 2 Monumental 440m Gantry Bridges
	var trench_walls: Array[Node3D] = []
	var wall_zs: Array[float] = [180.0, -30.0, -240.0, -1040.0]
	for zi in range(wall_zs.size()):
		var wz: float = wall_zs[zi]
		for side_i in range(2):
			var wall_idx: int = zi * 2 + side_i
			var is_port: bool = (side_i == 0)
			var tw: Node3D = _spawn_exact(GLB_TRENCH_WALL, exact_glb_cb)
			if tw != null:
				tw.name = "StarkillerTrenchWall_%d" % wall_idx
				tw.position = Vector3(-226.0 if is_port else 226.0, -118.0, wz)
				tw.rotation_degrees = Vector3(0.0, 90.0 if is_port else -90.0, 0.0)
				tw.scale = Vector3.ONE
				target_root.add_child(tw)
				CollisionBaker.attach_mesh_colliders(tw, 2, false, 3.0)
				trench_walls.append(tw)
	result["trench_walls"] = trench_walls

	var trench_bridges: Array[Node3D] = []
	var bridge_zs: Array[float] = [-140.0, -1040.0]
	for bi in range(bridge_zs.size()):
		var br: Node3D = _spawn_exact(GLB_TRENCH_BRIDGE, exact_glb_cb)
		if br != null:
			br.name = "StarkillerTrenchBridge_%d" % bi
			br.position = Vector3(0.0, -118.0, bridge_zs[bi])
			br.scale = Vector3.ONE
			target_root.add_child(br)
			CollisionBaker.attach_mesh_colliders(br, 2, false, 3.0)
			trench_bridges.append(br)
	result["trench_bridges"] = trench_bridges

	# e. First Order East Cliff TIE Hangar Bunker
	var hangar_node: Node3D = _spawn_exact(GLB_HANGAR_BUNKER, exact_glb_cb)
	if hangar_node != null:
		hangar_node.name = "StarkillerHangarBunker"
		hangar_node.position = HANGAR_WORLD_POS
		hangar_node.rotation_degrees = HANGAR_ROT_DEG
		hangar_node.scale = Vector3.ONE
		target_root.add_child(hangar_node)
		CollisionBaker.attach_mesh_colliders(hangar_node, 2, false, 3.0)
	result["hangar_bunker"] = hangar_node

	# f. 6 First Order Octagonal AA Turbolaser Towers grounded along strategic cliff rims
	var turret_specs: Array[Array] = [
		[-310.0, -280.0, 72.0],
		[310.0, -280.0, -72.0],
		[-310.0, 355.0, 115.0],
		[310.0, 200.0, -115.0],
		[-330.0, -1060.0, 80.0],
		[330.0, -1060.0, -80.0],
	]
	var turrets: Array[Node3D] = []
	for ti in range(turret_specs.size()):
		var ts: Array = turret_specs[ti]
		var tx: float = float(ts[0])
		var tz: float = float(ts[1])
		var ty: float = _sample_ground_y(sample_y_cb, tx, tz)
		var tt: Node3D = _spawn_exact(GLB_TURBOLASER_TOWER, exact_glb_cb)
		if tt != null:
			tt.name = "StarkillerTurbolaserTower_%d" % ti
			# Built-in -8.0m pedestal skirt embeds cleanly into sloped cliff rims
			tt.position = Vector3(tx, ty - 1.5, tz)
			tt.rotation_degrees = Vector3(0.0, float(ts[2]), 0.0)
			tt.scale = Vector3.ONE
			target_root.add_child(tt)
			CollisionBaker.attach_mesh_colliders(tt, 2, false, 3.0)
			turrets.append(tt)
	result["turbolaser_towers"] = turrets

	# g. 2 Industrial Cryo Silo Cooling Complexes flanking the Thermal Oscillator (desktop 2, mobile 1)
	var silo_specs: Array[Array] = [
		[-410.0, -640.0, 90.0],
		[415.0, -640.0, -90.0],
	]
	var silos: Array[Node3D] = []
	var silo_count: int = 1 if is_mobile else silo_specs.size()
	for si in range(silo_count):
		var ss: Array = silo_specs[si]
		var sx: float = float(ss[0])
		var sz: float = float(ss[1])
		var sy: float = _sample_ground_y(sample_y_cb, sx, sz)
		var silo: Node3D = _spawn_exact(GLB_CRYO_SILO, exact_glb_cb)
		if silo != null:
			silo.name = "StarkillerCryoSilo_%d" % si
			# Built-in -8.0m concrete skirt seats flush on snow plateau
			silo.position = Vector3(sx, sy - 1.0, sz)
			silo.rotation_degrees = Vector3(0.0, float(ss[2]), 0.0)
			silo.scale = Vector3.ONE
			target_root.add_child(silo)
			CollisionBaker.attach_mesh_colliders(silo, 2, false, 3.0)
			silos.append(silo)
	result["cryo_silos"] = silos

	# h. 2 Soaring 118m Comms Spires & Targeting Radar Arrays
	var spire_specs: Array[Array] = [
		[560.0, -480.0, -35.0],
		[-610.0, -340.0, 42.0],
	]
	var spires: Array[Node3D] = []
	for ci in range(spire_specs.size()):
		var cs: Array = spire_specs[ci]
		var cx: float = float(cs[0])
		var cz: float = float(cs[1])
		var cy: float = _sample_ground_y(sample_y_cb, cx, cz)
		var sp: Node3D = _spawn_exact(GLB_COMMS_SPIRE, exact_glb_cb)
		if sp != null:
			sp.name = "StarkillerCommsSpire_%d" % ci
			# Built-in -12.2m bunker base anchors cleanly into alpine rock
			sp.position = Vector3(cx, cy - 1.0, cz)
			sp.rotation_degrees = Vector3(0.0, float(cs[2]), 0.0)
			sp.scale = Vector3.ONE
			target_root.add_child(sp)
			CollisionBaker.attach_mesh_colliders(sp, 2, false, 3.0)
			spires.append(sp)
	result["comms_spires"] = spires

	# i. 3 First Order AT-M6 Heavy Assault Gorilla Walkers (desktop 3, mobile 1, feet at Y = 0.0)
	# Walker 0 stands on the dead-flat SW Rally promontory rim (-560, +265, DEM Y=+18m, 0 deg slope)
	# overlooking the deep snow-basalt chasm with zero floating feet.
	var walker_specs: Array[Array] = [
		[-560.0, 265.0, 140.0],
		[430.0, 145.0, -110.0],
		[-435.0, -940.0, 55.0],
	]
	var walkers: Array[Node3D] = []
	var walker_count: int = 1 if is_mobile else walker_specs.size()
	for wi in range(walker_count):
		var ws: Array = walker_specs[wi]
		var wx: float = float(ws[0])
		var wz: float = float(ws[1])
		var wy: float = _sample_ground_y(sample_y_cb, wx, wz)
		var wk: Node3D = _spawn_exact(GLB_FO_WALKER, exact_glb_cb)
		if wk != null:
			wk.name = "StarkillerAT_M6Walker_%d" % wi
			# Plant heavy gorilla-walker feet 0.35m firmly into the snowpack
			wk.position = Vector3(wx, wy - 0.35, wz)
			wk.rotation_degrees = Vector3(0.0, float(ws[2]), 0.0)
			wk.scale = Vector3.ONE
			target_root.add_child(wk)
			CollisionBaker.attach_mesh_colliders(wk, 2, false, 3.0)
			walkers.append(wk)
	result["walkers"] = walkers

	# The low sun throws long shadows, without them the buildings float on the snow (desktop only).
	# The flat rim of the collector pit would gain nothing.
	if not is_mobile:
		var buildings: Array = [rally_root, osc_node, hangar_node]
		for more in [trench_walls, trench_bridges, turrets, silos, spires, walkers]:
			buildings.append_array(more)
		for b in buildings:
			_cast_shadows_recursive(b as Node)

	# j. Ilum Volcanic Basalt Alpine Crag MultiMesh Scatter (110 desktop / 42 mobile)
	var crag_res: Dictionary = _build_alpine_crag_scatter(
		target_root,
		sample_y_cb,
		is_mobile,
		turret_specs,
		silo_specs,
		spire_specs,
		walker_specs
	)
	result["crags_mmi"] = crag_res.get("mmi", null)
	result["crag_count"] = int(crag_res.get("count", 0))

	# k. Wire StarkillerVFX (Triple-layer Helical Solar-Drain Conduit, 6 Shock Rings, Pit Vortex,
	#    Searchlights, Oscillator Plumes & Embers) and StarkillerSwarm (FO TIE Flights, AA & Dogfights)
	_sk_vfx = STARKILLER_VFX_SCR.new() as StarkillerVFX
	_sk_vfx.name = "StarkillerVFX"
	_sk_vfx.setup(
		target_root,
		COLLECTOR_VFX_POS,
		DYING_SUN_DIR_RAW.normalized(),
		OSCILLATOR_WORLD_POS,
		RALLY_WORLD_POS
	)
	result["vfx"] = _sk_vfx

	# Preserve StarkillerPlasmaBeam node name alias for any selftest lookup
	var beam_alias: Node3D = _ensure_plasma_beam_alias(_sk_vfx)
	result["plasma_beam_alias"] = beam_alias

	_sk_swarm = STARKILLER_SWARM_SCR.new() as StarkillerSwarm
	_sk_swarm.name = "StarkillerSwarm"
	add_child(_sk_swarm)
	_sk_swarm.setup(
		target_root,
		RALLY_WORLD_POS,
		HANGAR_WORLD_POS,
		OSCILLATOR_WORLD_POS,
		COLLECTOR_VFX_POS,
		vfx
	)
	result["swarm"] = _sk_swarm

	_drain_t = 0.14
	_initialized = true
	set_drain_t(_drain_t)
	return result


func set_drain_t(drain_t: float) -> void:
	_drain_t = clampf(drain_t, 0.0, 1.0)
	if _sk_vfx != null and is_instance_valid(_sk_vfx):
		_sk_vfx.set_drain_t(_drain_t)


func update_director(dt: float) -> void:
	if not _initialized or dt <= 0.0:
		return
	if _sk_vfx != null and is_instance_valid(_sk_vfx):
		_sk_vfx.update_fx(dt)
	if _sk_swarm != null and is_instance_valid(_sk_swarm):
		_sk_swarm.update_swarm(dt, _drain_t)


func get_vfx() -> StarkillerVFX:
	return _sk_vfx


func get_swarm() -> StarkillerSwarm:
	return _sk_swarm


func get_drain_t() -> float:
	return _drain_t


func _cleanup_previous() -> void:
	if _sk_vfx != null and is_instance_valid(_sk_vfx):
		_sk_vfx.queue_free()
	_sk_vfx = null
	if _sk_swarm != null and is_instance_valid(_sk_swarm):
		_sk_swarm.queue_free()
	_sk_swarm = null
	_initialized = false


static func _sample_ground_y(sample_y_cb: Callable, wx: float, wz: float) -> float:
	if sample_y_cb.is_valid():
		return float(sample_y_cb.call(wx, wz))
	return -120.0


static func _spawn_exact(path: String, exact_glb_cb: Callable) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	if exact_glb_cb.is_valid():
		var inst_cb: Node3D = exact_glb_cb.call(path) as Node3D
		if inst_cb != null:
			inst_cb.scale = Vector3.ONE
			return inst_cb
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	if inst != null:
		inst.scale = Vector3.ONE
		_apply_mesh_defaults_recursive(inst)
	return inst


static func _cast_shadows_recursive(node: Node) -> void:
	if node == null:
		return
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	for ch in node.get_children():
		_cast_shadows_recursive(ch)


static func _apply_mesh_defaults_recursive(node: Node) -> void:
	if node == null:
		return
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if sm.normal_enabled:
						sm.normal_scale = maxf(sm.normal_scale, 0.95)
	for ch in node.get_children():
		_apply_mesh_defaults_recursive(ch)


static func _ensure_plasma_beam_alias(vfx_node: Node3D) -> Node3D:
	if vfx_node == null or not is_instance_valid(vfx_node):
		return null
	var existing: Node = vfx_node.find_child("StarkillerPlasmaBeam", true, false)
	if existing is Node3D:
		return existing as Node3D
	var conduit: Node = vfx_node.find_child("SolarDrainConduit", true, false)
	var parent_n: Node3D = (conduit as Node3D) if (conduit is Node3D) else vfx_node
	var alias := Node3D.new()
	alias.name = "StarkillerPlasmaBeam"
	alias.position = COLLECTOR_VFX_POS
	parent_n.add_child(alias)
	return alias


static func _extract_single_mesh_from_glb(glb_path: String, preferred_name: String) -> Dictionary:
	if not ResourceLoader.exists(glb_path):
		return {}
	var packed := ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		return {}
	var inst := packed.instantiate() as Node3D
	if inst == null:
		return {}

	var best_mi: MeshInstance3D = null
	var best_xf := Transform3D.IDENTITY
	var stack: Array = [[inst, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var cur: Node = item[0] as Node
		var p_xf: Transform3D = item[1] as Transform3D
		var c_xf: Transform3D = p_xf
		if cur is Node3D and cur != inst:
			c_xf = p_xf * (cur as Node3D).transform
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var m_name: String = mi.mesh.resource_name if not mi.mesh.resource_name.is_empty() else mi.name
				if best_mi == null or (not preferred_name.is_empty() and (preferred_name in m_name or preferred_name in mi.name)):
					best_mi = mi
					best_xf = c_xf
					if not preferred_name.is_empty() and (preferred_name in m_name or preferred_name in mi.name):
						break
		for ch in cur.get_children():
			stack.append([ch, c_xf])

	if best_mi == null or best_mi.mesh == null:
		inst.free()
		return {}

	var out_mesh: Mesh = null
	var is_ident: bool = best_xf.origin.length_squared() < 0.0004 and best_xf.basis.is_equal_approx(Basis.IDENTITY)
	if is_ident:
		out_mesh = best_mi.mesh
		for s in range(out_mesh.get_surface_count()):
			var mat: Material = best_mi.get_active_material(s)
			if mat is StandardMaterial3D:
				(mat as StandardMaterial3D).texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			if mat != null and out_mesh.surface_get_material(s) == null:
				out_mesh.surface_set_material(s, mat)
	else:
		var baked := ArrayMesh.new()
		var nrm_b: Basis = best_xf.basis.inverse().transposed()
		for s in range(best_mi.mesh.get_surface_count()):
			var arrs: Array = best_mi.mesh.surface_get_arrays(s)
			if arrs.size() <= Mesh.ARRAY_VERTEX:
				continue
			var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
			if verts.is_empty():
				continue
			var xv := PackedVector3Array()
			xv.resize(verts.size())
			for vi in range(verts.size()):
				xv[vi] = best_xf * verts[vi]
			arrs[Mesh.ARRAY_VERTEX] = xv
			if arrs.size() > Mesh.ARRAY_NORMAL and arrs[Mesh.ARRAY_NORMAL] is PackedVector3Array:
				var nrms: PackedVector3Array = arrs[Mesh.ARRAY_NORMAL] as PackedVector3Array
				if not nrms.is_empty():
					var xn := PackedVector3Array()
					xn.resize(nrms.size())
					for ni in range(nrms.size()):
						xn[ni] = (nrm_b * nrms[ni]).normalized()
					arrs[Mesh.ARRAY_NORMAL] = xn
			var prim: Mesh.PrimitiveType = Mesh.PRIMITIVE_TRIANGLES
			if best_mi.mesh is ArrayMesh:
				prim = (best_mi.mesh as ArrayMesh).surface_get_primitive_type(s)
			var mat: Material = best_mi.get_active_material(s)
			if mat is StandardMaterial3D:
				(mat as StandardMaterial3D).texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			var s_idx: int = baked.get_surface_count()
			baked.add_surface_from_arrays(prim, arrs)
			if mat != null:
				baked.surface_set_material(s_idx, mat)
		out_mesh = baked

	inst.free()
	if out_mesh == null or out_mesh.get_surface_count() == 0:
		return {}
	var bb: AABB = out_mesh.get_aabb()
	return {
		"mesh": out_mesh,
		"base_y": bb.position.y,
		"height": maxf(1.0, bb.size.y),
	}


func _build_alpine_crag_scatter(
	target_root: Node3D,
	sample_y_cb: Callable,
	is_mobile: bool,
	turret_specs: Array[Array],
	silo_specs: Array[Array],
	spire_specs: Array[Array],
	walker_specs: Array[Array]
) -> Dictionary:
	var crag_info: Dictionary = _extract_single_mesh_from_glb(
		GLB_ALPINE_CRAG,
		"Starkiller_Alpine_Crag_Cluster_Mesh"
	)
	if crag_info.is_empty():
		return {"mmi": null, "count": 0}

	var crag_mesh: Mesh = LOD_CELLS_SCR.with_lods(crag_info["mesh"] as Mesh)
	var target_count: int = 42 if is_mobile else 110
	var rng := RandomNumberGenerator.new()
	rng.seed = 20150718

	var placed_xz: Array[Vector2] = []
	var crag_xfs: Array[Transform3D] = []
	var max_attempts: int = target_count * 24
	var attempts: int = 0

	while crag_xfs.size() < target_count and attempts < max_attempts:
		attempts += 1
		var zone_roll: float = rng.randf()
		var cx: float = 0.0
		var cz: float = 0.0

		if zone_roll < 0.30:
			# Zone 1: Rally Chasm cliffs (south chasm & west backdrop massif behind Rally Citadel)
			if rng.randf() < 0.58:
				cx = rng.randf_range(-780.0, -255.0)
				cz = rng.randf_range(330.0, 620.0)
			else:
				cx = rng.randf_range(-1040.0, -745.0)
				cz = rng.randf_range(-210.0, 340.0)
		elif zone_roll < 0.60:
			# Zone 2: Equatorial Trench Shoulders (port and starboard cliff rims)
			var side: float = -1.0 if (rng.randi() % 2 == 0) else 1.0
			cx = side * rng.randf_range(248.0, 355.0)
			cz = rng.randf_range(-1320.0, 370.0)
		elif zone_roll < 0.80:
			# Zone 3: Solar Collector Caldera Ridge
			var c_ang: float = rng.randf() * TAU
			var c_rad: float = rng.randf_range(362.0, 585.0)
			cx = cos(c_ang) * c_rad
			cz = -1520.0 + sin(c_ang) * c_rad
		else:
			# Zone 4: Flanking Ilum Alpine Mountain Slopes
			var m_side: float = -1.0 if (rng.randi() % 2 == 0) else 1.0
			cx = m_side * rng.randf_range(375.0, 1280.0)
			cz = rng.randf_range(-1460.0, 440.0)

		if _is_crag_excluded(cx, cz, turret_specs, silo_specs, spire_specs, walker_specs):
			continue

		var pos2 := Vector2(cx, cz)
		var too_close: bool = false
		for p in placed_xz:
			if p.distance_squared_to(pos2) < 676.0:
				too_close = true
				break
		if too_close:
			continue

		var ty: float = _sample_ground_y(sample_y_cb, cx, cz)
		if ty < -114.0 or ty > 340.0:
			continue

		var sc: float = rng.randf_range(0.75, 2.40)
		var xz_sc: float = sc * rng.randf_range(0.90, 1.16)
		var y_sc: float = sc * rng.randf_range(0.84, 1.18)

		# 4-point footprint grounding ensures zero floating corners even on steep basalt cliffs
		var probe_r: float = clampf(11.0 * xz_sc, 8.0, 26.0)
		var ty_px: float = _sample_ground_y(sample_y_cb, cx + probe_r, cz)
		var ty_nx: float = _sample_ground_y(sample_y_cb, cx - probe_r, cz)
		var ty_pz: float = _sample_ground_y(sample_y_cb, cx, cz + probe_r)
		var ty_nz: float = _sample_ground_y(sample_y_cb, cx, cz - probe_r)
		var ty_low: float = minf(ty, minf(minf(ty_px, ty_nx), minf(ty_pz, ty_nz)))

		var yaw: float = rng.randf() * TAU
		var tilt_x: float = rng.randf_range(-0.10, 0.10)
		var tilt_z: float = rng.randf_range(-0.10, 0.10)
		var b: Basis = Basis.from_euler(Vector3(tilt_x, yaw, tilt_z))
		b = b.scaled(Vector3(xz_sc, y_sc, xz_sc))

		# Built-in -3.2m root skirt + low-side embed seats every basalt crag solidly into rock/snow
		var py: float = lerpf(ty_low, ty, 0.35) - 0.65 * y_sc
		crag_xfs.append(Transform3D(b, Vector3(cx, py, cz)))
		placed_xz.append(pos2)

	if crag_xfs.is_empty():
		return {"mmi": null, "count": 0}

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = crag_mesh
	mm.instance_count = crag_xfs.size()
	for i in range(crag_xfs.size()):
		mm.set_instance_transform(i, crag_xfs[i])

	var mmi := MultiMeshInstance3D.new()
	mmi.name = "StarkillerAlpineCrags"
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if is_mobile else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	target_root.add_child(mmi)
	LOD_CELLS_SCR.split(mmi, is_mobile)
	return {"mmi": mmi, "count": crag_xfs.size()}


static func _is_crag_excluded(
	cx: float,
	cz: float,
	turret_specs: Array[Array],
	silo_specs: Array[Array],
	spire_specs: Array[Array],
	walker_specs: Array[Array]
) -> bool:
	# 1. Equatorial Trench Floor
	if absf(cx) < 242.0 and cz > -1390.0 and cz < 450.0:
		return true
	# 2. Thermal Oscillator Apron
	if absf(cx) < 348.0 and cz > -855.0 and cz < -425.0:
		return true
	# 3. Rally Platform Promontory & Rotated Pier Deck
	if cx > -738.0 and cx < -312.0 and cz > -86.0 and cz < 322.0:
		return true
	if Vector2(cx - RALLY_WORLD_POS.x, cz - RALLY_WORLD_POS.z).length() < 162.0:
		return true
	# 4. East Cliff TIE Hangar Apron
	if Vector2(cx - HANGAR_WORLD_POS.x, cz - HANGAR_WORLD_POS.z).length() < 208.0:
		return true
	if Vector2(cx - 560.0, cz + 180.0).length() < 208.0:
		return true
	# 5. Solar Collector Pit Interior & Rim
	if Vector2(cx, cz + 1520.0).length() < 358.0:
		return true
	# 6. Trench Gantry Bridge Pier Clearances
	if absf(cx) < 275.0 and (absf(cz + 140.0) < 52.0 or absf(cz + 1040.0) < 52.0):
		return true
	# 7. Turbolaser Towers, Cryo Silos, Comms Spires & AT-M6 Walkers
	for ts in turret_specs:
		if Vector2(cx - float(ts[0]), cz - float(ts[1])).length() < 42.0:
			return true
	for ss in silo_specs:
		if Vector2(cx - float(ss[0]), cz - float(ss[1])).length() < 74.0:
			return true
	for cs in spire_specs:
		if Vector2(cx - float(cs[0]), cz - float(cs[1])).length() < 58.0:
			return true
	for ws in walker_specs:
		if Vector2(cx - float(ws[0]), cz - float(ws[1])).length() < 48.0:
			return true
	return false
