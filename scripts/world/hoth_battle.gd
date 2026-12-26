class_name HothBattleController
extends Node3D

# Battle of Hoth: Echo Base Orchestrator (Omega Squadrons v0.19.0).
# - Echo Base North Ridge: DSS-02 Shield Generator (destructible + blue theater dome shield),
#   Echo Base South Hangar cliff entrance, articulating v-150 Planet Defender Ion Cannon
#   firing twin electric-blue ion orbs into Death Squadron orbit (EMP-disabling ISD Tyrant).
# - Staggered Rebel snow trenches with articulating 1.4 FD P-Tower & DF.9 defensive turrets,
#   sculpted fly-through Glacial Ice Arches & Ice Crags.
# - Blizzard Force: 5 GPU-skinned IK AT-AT walkers + 4 AT-ST scout walkers marching toward
#   Echo Base with snow-stomp puffs & heavy blaster bombardment.
# - Live GR-75 Evacuation Transports launching from North Ridge craters into orbit.
# - Iconic T-47 Snowspeeder Harpoon & Tow-Cable takedown mechanic (orbit AT-AT legs 2.25 laps
#   to trigger a physics-choreographed head-first topple crash!).
# Strictly 7-bit ASCII.

signal notice_requested(msg: String, col: Color, dur: float)
signal ticket_delta_requested(team: String, delta_val: int)

const DSS02_GLB := "res://assets/env/hoth_dss02_generator.glb"
const ION_CANNON_GLB := "res://assets/env/hoth_v150_ion_cannon.glb"
const HANGAR_GLB := "res://assets/env/hoth_echo_base_hangar.glb"
const TRENCH_GLB := "res://assets/env/hoth_trench_module.glb"
const PTOWER_GLB := "res://assets/env/hoth_ptower_14fd.glb"
const DF9_GLB := "res://assets/env/hoth_df9_turret.glb"
const ARCH_GLB := "res://assets/env/hoth_glacial_arch.glb"
const CRAG_GLB := "res://assets/env/hoth_ice_crags.glb"
const GR75_GLB := "res://assets/fotg/gr75.glb"

const SHIELD_DOME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 shield_col : source_color = vec3(0.32, 0.72, 1.0);
uniform float opacity = 0.22;
uniform float pulse = 0.0;
void fragment() {
	float fres = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 2.4);
	float scan = 0.72 + 0.28 * sin(UV.y * 46.0 - TIME * 1.8);
	float hex_g = 0.78 + 0.22 * sin(UV.x * 72.0) * cos(UV.y * 36.0);
	float a = clamp((fres * 0.82 + 0.08 + pulse * 0.45) * scan * hex_g * opacity, 0.0, 0.72);
	ALBEDO = shield_col * (1.15 + fres * 0.85 + pulse * 1.6);
	ALPHA = a;
}
"""

var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _ground_fn: Callable = Callable()
var _player: Node3D = null
var _enemy_units: Array[Node3D] = []
var _ally_units: Array[Node3D] = []
var _radar_contacts: Array = []
var _is_mobile: bool = false
var _player_faction: String = "alliance"
var _neutral_obs: bool = false

var walkers: Array[GroundWalker] = []
var atat_walkers: Array[GroundWalker] = []
var dss02_target: ExtendedTheaters.ReactorCoreTarget = null
var dss02_pos: Vector3 = Vector3(0.0, -100.0, -860.0)
var _shield_dome: MeshInstance3D = null
var _shield_dome_mat: ShaderMaterial = null
var _shield_alive: bool = true

var _ion_cannon_root: Node3D = null
var _ion_barrel_pivot: Node3D = null
var _ion_muzzle: Node3D = null
var _ion_timer: float = 7.5
var _ion_orbs: Array[Dictionary] = []
var _orbital_tyrant: Node3D = null

var _turrets: Array[Dictionary] = []
var _gr75_ships: Array[Dictionary] = []
var _gr75_spawn_cd: float = 14.0
var _gr75_launched_count: int = 0
var _gr75_escaped_count: int = 0

# T-47 Snowspeeder Harpoon & Tow-Cable state
var _tow_target: GroundWalker = null
var _tow_last_ang: float = 0.0
var _tow_cum_rad: float = 0.0
var _tow_lap_announced: int = 0
var _tow_bad_t: float = 0.0
var _tow_mesh_mi: MeshInstance3D = null
var _tow_im: ImmediateMesh = null
var _tow_wrap_rings: Array[MeshInstance3D] = []

var _rng := RandomNumberGenerator.new()

func _sample_y(wx: float, wz: float) -> float:
	if _ground_fn.is_valid():
		return float(_ground_fn.call(wx, wz))
	return -118.0

func _seat_on_snow(node: Node3D, wx: float, wz: float, sink: float = 1.2) -> Vector3:
	var gy := _sample_y(wx, wz)
	var aabb := ShipCatalog._calc_aabb(node)
	var base_y := aabb.position.y if aabb.size.length_squared() > 0.01 else 0.0
	var pos := Vector3(wx, gy - base_y - sink, wz)
	node.position = pos
	return pos

func setup(
	surface_root: Node3D,
	vfx: SpaceVFX,
	ground_fn: Callable,
	player_ref: Node3D,
	ally_units: Array[Node3D],
	enemy_units: Array[Node3D],
	radar_contacts: Array,
	player_faction: String,
	neutral_obs: bool = false,
	orbital_tyrant: Node3D = null
) -> void:
	_surface_root = surface_root
	_vfx = vfx
	_ground_fn = ground_fn
	_player = player_ref
	_ally_units = ally_units
	_enemy_units = enemy_units
	_radar_contacts = radar_contacts
	_player_faction = player_faction
	_neutral_obs = neutral_obs
	_orbital_tyrant = orbital_tyrant
	_is_mobile = CinemaFX.is_mobile_gfx()
	_rng.seed = 19800521

	_build_echo_base_ridge()
	_build_rebel_trenches_and_turrets()
	_build_downed_atat_wreck()
	_build_glacial_formations()
	_spawn_blizzard_force()
	_setup_tow_cable_visuals()
	_launch_gr75_transport(0)

func _build_echo_base_ridge() -> void:
	# 1. DSS-02 Main Power Generator (4 glowing reactor disks + destructible objective)
	var dss_x := 0.0
	var dss_z := -875.0
	var dss_gy := _sample_y(dss_x, dss_z)
	dss02_pos = Vector3(dss_x, dss_gy + 22.0, dss_z)
	if ResourceLoader.exists(DSS02_GLB):
		var dss_n := ShipCatalog.instantiate_glb(DSS02_GLB, 148.0, 0.0, false)
		dss_n.name = "HothDSS02Generator"
		_seat_on_snow(dss_n, dss_x, dss_z, 2.2)
		_surface_root.add_child(dss_n)
		CollisionBaker.attach_mesh_colliders(dss_n, 2, false, 3.0)

	dss02_target = ExtendedTheaters.ReactorCoreTarget.new()
	dss02_target.name = "DSS02Target"
	dss02_target.position = Vector3(dss_x, dss_gy + 26.0, dss_z)
	_surface_root.add_child(dss02_target)
	dss02_target.setup_core("DSS-02 SHIELD GENERATOR", "alliance", 780.0, 42.0, Color(0.32, 0.78, 1.0), _vfx, false, true, true)
	dss02_target.core_destroyed.connect(_on_dss02_destroyed)
	if _player_faction == "empire":
		_enemy_units.append(dss02_target)
	else:
		_ally_units.append(dss02_target)
	_radar_contacts.append({"node": dss02_target, "team": "ally" if _player_faction != "empire" else "capital"})

	# Translucent pale-blue Echo Base Theater Shield Dome arching over the North Ridge
	var dome_m := SphereMesh.new()
	dome_m.radius = 680.0
	dome_m.height = 680.0
	dome_m.radial_segments = 32
	dome_m.rings = 16
	dome_m.is_hemisphere = true
	var sh := Shader.new()
	sh.code = SHIELD_DOME_SHADER
	_shield_dome_mat = ShaderMaterial.new()
	_shield_dome_mat.shader = sh
	_shield_dome_mat.set_shader_parameter("shield_col", Color(0.32, 0.72, 1.0))
	_shield_dome_mat.set_shader_parameter("opacity", 0.16)
	_shield_dome = MeshInstance3D.new()
	_shield_dome.name = "EchoBaseTheaterShield"
	_shield_dome.mesh = dome_m
	_shield_dome.material_override = _shield_dome_mat
	_shield_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_shield_dome.position = Vector3(0.0, dss_gy - 42.0, -900.0)
	_shield_dome.scale = Vector3(1.25, 0.56, 0.92)
	_surface_root.add_child(_shield_dome)

	# 2. Echo Base South Hangar Cliff Entrance recessed against the dark basalt mountainside (Battlefront Ref 3!)
	if ResourceLoader.exists(HANGAR_GLB):
		var h_n := ShipCatalog.instantiate_glb(HANGAR_GLB, 200.0, 188.0, false)
		h_n.name = "EchoBaseSouthHangar"
		var hp := _seat_on_snow(h_n, -255.0, -790.0, 5.5)
		_surface_root.add_child(h_n)
		CollisionBaker.attach_mesh_colliders(h_n, 2, false, 3.0)
		var h_glow := OmniLight3D.new()
		h_glow.light_color = Color(1.0, 0.72, 0.36)
		h_glow.light_energy = 7.5
		h_glow.omni_range = 175.0
		h_glow.position = hp + Vector3(8.0, 26.0, 42.0)
		_surface_root.add_child(h_glow)

	# 3. v-150 Planet Defender Ion Cannon perched prominently on the rocky East-North cliff shelf (Battlefront Ref 6!)
	if ResourceLoader.exists(ION_CANNON_GLB):
		_ion_cannon_root = ShipCatalog.instantiate_glb(ION_CANNON_GLB, 158.0, -30.0, false)
		_ion_cannon_root.name = "HothV150IonCannon"
		_seat_on_snow(_ion_cannon_root, 365.0, -885.0, 4.5)
		_surface_root.add_child(_ion_cannon_root)
		CollisionBaker.attach_mesh_colliders(_ion_cannon_root, 2, false, 3.0)
		_ion_barrel_pivot = _ion_cannon_root.find_child("BarrelPivot", true, false) as Node3D
		_ion_muzzle = _ion_cannon_root.find_child("Muzzle", true, false) as Node3D

func _build_rebel_trenches_and_turrets() -> void:
	# 3 staggered defensive snow trench lines across the glacial corridor
	var trench_rows: Array = [
		[-360.0, -490.0, 6.0], [-140.0, -510.0, -2.0], [110.0, -505.0, 3.0], [340.0, -485.0, -7.0],
		[-440.0, -340.0, 12.0], [-210.0, -355.0, 4.0], [20.0, -365.0, -2.0], [250.0, -350.0, -8.0], [460.0, -330.0, -14.0],
		[-280.0, -195.0, 8.0], [-40.0, -205.0, 0.0], [210.0, -190.0, -6.0],
	]
	if ResourceLoader.exists(TRENCH_GLB):
		for ti in range(trench_rows.size()):
			var ts: Array = trench_rows[ti]
			var tn := ShipCatalog.instantiate_glb(TRENCH_GLB, 118.0, float(ts[2]), false)
			tn.name = "HothTrench_%d" % ti
			tn.scale.y *= 0.44
			_seat_on_snow(tn, float(ts[0]), float(ts[1]), 3.8)
			CinemaFX._disable_shadow_recursive(tn)
			_surface_root.add_child(tn)

	# 7 Articulating 1.4 FD P-Tower Anti-Vehicle Laser Dish Turrets
	var ptower_pts: Array = [
		Vector2(-390.0, -450.0), Vector2(-180.0, -470.0), Vector2(40.0, -472.0), Vector2(265.0, -455.0),
		Vector2(-315.0, -295.0), Vector2(-15.0, -305.0), Vector2(310.0, -290.0),
	]
	if ResourceLoader.exists(PTOWER_GLB):
		for pi in range(ptower_pts.size()):
			var pp: Vector2 = ptower_pts[pi]
			var pt := ShipCatalog.instantiate_glb(PTOWER_GLB, 22.0, 0.0, false)
			pt.name = "HothPTower_%d" % pi
			_seat_on_snow(pt, pp.x, pp.y, 1.0)
			CinemaFX._disable_shadow_recursive(pt)
			_surface_root.add_child(pt)
			var head := pt.find_child("TurretHead", true, false) as Node3D
			var muz := pt.find_child("Muzzle", true, false) as Node3D
			_turrets.append({
				"kind": "ptower",
				"root": pt,
				"head": head,
				"muzzle": muz,
				"cd": _rng.randf_range(0.6, 2.2),
			})

	# 8 Articulating DF.9 Anti-Infantry / Anti-Walker Dome Turrets along the carved snow trenches (Battlefront Refs 2, 5, 6!)
	var df9_pts: Array = [
		Vector2(-465.0, -372.0), Vector2(-245.0, -352.0), Vector2(-88.0, -334.0), Vector2(142.0, -342.0),
		Vector2(305.0, -326.0), Vector2(445.0, -365.0), Vector2(-175.0, -182.0), Vector2(158.0, -176.0),
	]
	if ResourceLoader.exists(DF9_GLB):
		for di in range(df9_pts.size()):
			var dp: Vector2 = df9_pts[di]
			var df := ShipCatalog.instantiate_glb(DF9_GLB, 21.0, 0.0, false)
			df.name = "HothDF9_%d" % di
			_seat_on_snow(df, dp.x, dp.y, 1.0)
			CinemaFX._disable_shadow_recursive(df)
			_surface_root.add_child(df)
			var head := df.find_child("TurretHead", true, false) as Node3D
			var muz := df.find_child("Muzzle", true, false) as Node3D
			_turrets.append({
				"kind": "df9",
				"root": df,
				"head": head,
				"muzzle": muz,
				"cd": _rng.randf_range(0.5, 1.8),
			})

	# Batched dark metallic armored supply crates flanking trenches & turrets (Battlefront Refs 2, 5, 6)
	var crate_pts: Array = []
	for tp_v in ptower_pts:
		var tv: Vector2 = tp_v as Vector2
		crate_pts.append([tv.x + 18.0, tv.y + 8.0, 12.0, Vector3(6.2, 4.4, 3.8)])
		crate_pts.append([tv.x - 14.0, tv.y + 11.0, -28.0, Vector3(4.4, 3.2, 4.2)])
	for dp_v in df9_pts:
		var dv: Vector2 = dp_v as Vector2
		crate_pts.append([dv.x - 16.0, dv.y - 7.0, 22.0, Vector3(5.8, 3.6, 3.4)])
		crate_pts.append([dv.x + 15.0, dv.y + 6.0, -14.0, Vector3(4.0, 3.4, 3.8)])
	crate_pts.append([-305.0, -470.0, 6.0, Vector3(7.5, 4.0, 4.0)])
	crate_pts.append([120.0, -482.0, -12.0, Vector3(7.0, 3.8, 4.2)])
	crate_pts.append([-30.0, -328.0, 18.0, Vector3(6.8, 3.6, 3.8)])
	crate_pts.append([215.0, -338.0, -6.0, Vector3(6.4, 3.8, 3.6)])
	if not crate_pts.is_empty():
		var c_box := BoxMesh.new()
		c_box.size = Vector3(1.0, 1.0, 1.0)
		var c_mat := StandardMaterial3D.new()
		c_mat.albedo_color = Color(0.14, 0.16, 0.19)
		c_mat.metallic = 0.62
		c_mat.roughness = 0.46
		var c_mm := MultiMesh.new()
		c_mm.transform_format = MultiMesh.TRANSFORM_3D
		c_mm.mesh = c_box
		c_mm.instance_count = crate_pts.size()
		for ci in range(crate_pts.size()):
			var cs: Array = crate_pts[ci] as Array
			var cx_p: float = float(cs[0])
			var cz_p: float = float(cs[1])
			var cy_p: float = _sample_y(cx_p, cz_p)
			var csz: Vector3 = cs[3] as Vector3
			var cb := Basis.from_euler(Vector3(0.0, deg_to_rad(float(cs[2])), 0.0)).scaled(csz)
			c_mm.set_instance_transform(ci, Transform3D(cb, Vector3(cx_p, cy_p + csz.y * 0.42 - 0.5, cz_p)))
		var c_mmi := MultiMeshInstance3D.new()
		c_mmi.name = "HothTrenchCrates"
		c_mmi.multimesh = c_mm
		c_mmi.material_override = c_mat
		c_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(c_mmi)

	# Dark insulated power cable ribbons snaking across the snow between turrets & trenches (Battlefront Refs 2, 5, 6)
	var cable_chains: Array = [
		[Vector2(-390.0, -450.0), Vector2(-180.0, -470.0), Vector2(40.0, -472.0), Vector2(265.0, -455.0)],
		[Vector2(-465.0, -372.0), Vector2(-245.0, -352.0), Vector2(-88.0, -334.0), Vector2(142.0, -342.0), Vector2(305.0, -326.0), Vector2(445.0, -365.0)],
		[Vector2(-175.0, -182.0), Vector2(-40.0, -198.0), Vector2(158.0, -176.0)],
		[Vector2(40.0, -472.0), Vector2(142.0, -342.0), Vector2(158.0, -176.0)],
		[Vector2(-180.0, -470.0), Vector2(-88.0, -334.0), Vector2(-175.0, -182.0)],
	]
	var cab_im := ImmediateMesh.new()
	cab_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	var half_cw: float = 0.52
	for ch in cable_chains:
		var pts: Array = ch as Array
		for pi in range(pts.size() - 1):
			var a2: Vector2 = pts[pi] as Vector2
			var b2: Vector2 = pts[pi + 1] as Vector2
			var seg_len: float = a2.distance_to(b2)
			var steps: int = maxi(4, int(seg_len / 18.0))
			var dir2: Vector2 = (b2 - a2).normalized()
			var perp2: Vector2 = Vector2(-dir2.y, dir2.x) * half_cw
			for si in range(steps):
				var f0: float = float(si) / float(steps)
				var f1: float = float(si + 1) / float(steps)
				var p0: Vector2 = a2.lerp(b2, f0) + perp2 * sin(f0 * PI * 3.0) * 6.0
				var p1: Vector2 = a2.lerp(b2, f1) + perp2 * sin(f1 * PI * 3.0) * 6.0
				var y0: float = _sample_y(p0.x, p0.y) + 0.35
				var y1: float = _sample_y(p1.x, p1.y) + 0.35
				var v0l := Vector3(p0.x - perp2.x, y0, p0.y - perp2.y)
				var v0r := Vector3(p0.x + perp2.x, y0, p0.y + perp2.y)
				var v1l := Vector3(p1.x - perp2.x, y1, p1.y - perp2.y)
				var v1r := Vector3(p1.x + perp2.x, y1, p1.y + perp2.y)
				cab_im.surface_add_vertex(v0l)
				cab_im.surface_add_vertex(v1l)
				cab_im.surface_add_vertex(v1r)
				cab_im.surface_add_vertex(v0l)
				cab_im.surface_add_vertex(v1r)
				cab_im.surface_add_vertex(v0r)
	cab_im.surface_end()
	var cab_mat := StandardMaterial3D.new()
	cab_mat.albedo_color = Color(0.08, 0.09, 0.11)
	cab_mat.roughness = 0.72
	cab_mat.metallic = 0.18
	cab_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var cab_mi := MeshInstance3D.new()
	cab_mi.name = "HothPowerCables"
	cab_mi.mesh = cab_im
	cab_mi.material_override = cab_mat
	cab_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_surface_root.add_child(cab_mi)

func _build_downed_atat_wreck() -> void:
	# Smoking downed AT-AT wreck half-buried in a plowed snow furrow (Battlefront Ref 1!)
	var wx: float = -310.0
	var wz: float = 95.0
	var gy: float = _sample_y(wx, wz)
	var atat_glb: String = "res://assets/fotg/atat_hoth_rigged.glb"
	if ResourceLoader.exists(atat_glb):
		var wreck := ShipCatalog.instantiate_glb(atat_glb, 88.0, 142.0, false)
		wreck.name = "HothDownedATATWreck"
		wreck.rotation_degrees = Vector3(14.0, 142.0, -24.0)
		wreck.position = Vector3(wx, gy - 5.5, wz)
		_surface_root.add_child(wreck)
		CollisionBaker.attach_mesh_colliders(wreck, 2, false, 3.0)
	# Scattered scorched armor debris plates beside the furrow
	var deb_mat := StandardMaterial3D.new()
	deb_mat.albedo_color = Color(0.18, 0.19, 0.21)
	deb_mat.metallic = 0.58
	deb_mat.roughness = 0.56
	var deb_specs: Array = [
		[wx + 24.0, wz + 14.0, Vector3(9.5, 1.4, 5.2), Vector3(12.0, 38.0, -16.0)],
		[wx - 22.0, wz - 16.0, Vector3(7.4, 2.1, 4.6), Vector3(-18.0, -52.0, 24.0)],
		[wx + 12.0, wz - 24.0, Vector3(6.2, 1.6, 3.8), Vector3(8.0, 114.0, 14.0)],
		[wx - 14.0, wz + 26.0, Vector3(8.0, 1.2, 4.2), Vector3(-14.0, 62.0, -22.0)],
	]
	for di in range(deb_specs.size()):
		var ds: Array = deb_specs[di] as Array
		var dx: float = float(ds[0])
		var dz: float = float(ds[1])
		var bm := BoxMesh.new()
		bm.size = ds[2] as Vector3
		var dmi := MeshInstance3D.new()
		dmi.name = "HothWreckDebris_%d" % di
		dmi.mesh = bm
		dmi.material_override = deb_mat
		dmi.rotation_degrees = ds[3] as Vector3
		dmi.position = Vector3(dx, _sample_y(dx, dz) + 0.6, dz)
		dmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_surface_root.add_child(dmi)
	_surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[Vector3(wx - 4.0, gy + 12.0, wz + 2.0)],
		[220.0],
		[24.0],
		Color(0.10, 0.11, 0.14),
		Color(0.95, 0.42, 0.12),
		Vector3(0.82, 0.0, 0.48),
		1980
	))

func _build_glacial_formations() -> void:
	# 3 Monumental Navigable Fly-Through Glacial Ice Arches flanking the valley!
	if ResourceLoader.exists(ARCH_GLB):
		var arch_specs: Array = [
			[Vector2(-620.0, -160.0), 340.0, 22.0],
			[Vector2(640.0, -320.0), 360.0, -28.0],
			[Vector2(-520.0, 420.0), 320.0, 34.0],
		]
		for ai in range(arch_specs.size()):
			var sp: Array = arch_specs[ai]
			var axz: Vector2 = sp[0]
			var arch := ShipCatalog.instantiate_glb(ARCH_GLB, float(sp[1]), float(sp[2]), false)
			arch.name = "HothGlacialArch_%d" % ai
			_seat_on_snow(arch, axz.x, axz.y, 12.0)
			_surface_root.add_child(arch)
			CollisionBaker.attach_mesh_colliders(arch, 2, false, 3.0)

	# 10 High-Contrast Dark Volcanic Basalt Outcrops flanking the advance valley & cliffs (Battlefront Refs 1, 3, 4)
	if ResourceLoader.exists(CRAG_GLB):
		var crag_specs: Array = [
			[-580.0, -490.0, 145.0, 22.0], [590.0, -460.0, 165.0, -38.0],
			[-760.0, -110.0, 220.0, 56.0], [790.0, 60.0, 240.0, -48.0],
			[-390.0, -640.0, 118.0, 14.0], [270.0, -760.0, 132.0, -24.0],
			[-520.0, 160.0, 160.0, 94.0], [560.0, 220.0, 175.0, -82.0],
			[-195.0, 260.0, 48.0, 42.0], [245.0, 185.0, 52.0, -62.0],
		]
		for ci in range(crag_specs.size()):
			var cs: Array = crag_specs[ci]
			var cr := ShipCatalog.instantiate_glb(CRAG_GLB, float(cs[2]), float(cs[3]), false)
			cr.name = "HothBasaltOutcrop_%d" % ci
			ShipCatalog.apply_albedo_skin(cr, "res://assets/terrain/sullust_basalt.jpg", Color(0.28, 0.31, 0.37))
			_seat_on_snow(cr, float(cs[0]), float(cs[1]), float(cs[2]) * 0.22)
			CinemaFX._disable_shadow_recursive(cr)
			_surface_root.add_child(cr)

func _spawn_blizzard_force() -> void:
	# 5 Articulated IK AT-AT Walkers marching steadily from South Drop Zone toward Echo Base (North, -Z)!
	var atat_lanes: Array = [
		{"name": "AT-AT BLIZZARD 1 (VEERS)", "x": 0.0, "z0": 110.0, "z1": -440.0},
		{"name": "AT-AT BLIZZARD 2", "x": -185.0, "z0": 195.0, "z1": -400.0},
		{"name": "AT-AT BLIZZARD 3", "x": 195.0, "z0": 215.0, "z1": -415.0},
		{"name": "AT-AT BLIZZARD 4", "x": -375.0, "z0": 310.0, "z1": -360.0},
		{"name": "AT-AT BLIZZARD 5", "x": 385.0, "z0": 335.0, "z1": -375.0},
	]
	for wi in range(atat_lanes.size()):
		var lane: Dictionary = atat_lanes[wi]
		var lx: float = float(lane["x"])
		var wps: Array[Vector3] = [
			Vector3(lx, 0.0, float(lane["z0"])),
			Vector3(lx * 0.85, 0.0, float(lane["z1"])),
			Vector3(lx * 0.65, 0.0, -560.0),
		]
		var gw := GroundWalker.new()
		_surface_root.add_child(gw)
		gw.setup(
			"atat",
			str(lane["name"]),
			"empire",
			wps,
			PI, # Face North (-Z) toward Echo Base & DSS-02!
			wi,
			_vfx,
			_ground_fn,
			-999.0,
			Callable(),
			_ally_units,
			_player,
			_neutral_obs
		)
		gw.set_ground_bombard_target(dss02_pos)
		gw.destroyed.connect(_on_walker_destroyed)
		walkers.append(gw)
		atat_walkers.append(gw)
		if _player_faction != "empire":
			_enemy_units.append(gw)
		else:
			_ally_units.append(gw)
		_radar_contacts.append({"node": gw, "team": "capital" if _player_faction != "empire" else "ally"})

	# 4 Articulated AT-ST Scout Walkers flanking Blizzard Force
	var atst_lanes: Array = [
		[-98.0, 55.0, -340.0],
		[108.0, 75.0, -355.0],
		[-285.0, 145.0, -310.0],
		[295.0, 165.0, -325.0],
	]
	for si in range(atst_lanes.size()):
		var sl: Array = atst_lanes[si]
		var sx: float = float(sl[0])
		var swps: Array[Vector3] = [
			Vector3(sx, 0.0, float(sl[1])),
			Vector3(sx * 0.90, 0.0, float(sl[2])),
		]
		var sw := GroundWalker.new()
		_surface_root.add_child(sw)
		sw.setup(
			"atst",
			"AT-ST SCOUT %d" % (si + 1),
			"empire",
			swps,
			PI,
			10 + si,
			_vfx,
			_ground_fn,
			-999.0,
			Callable(),
			_ally_units,
			_player,
			_neutral_obs
		)
		sw.destroyed.connect(_on_walker_destroyed)
		walkers.append(sw)
		if _player_faction != "empire":
			_enemy_units.append(sw)
		else:
			_ally_units.append(sw)
		_radar_contacts.append({"node": sw, "team": "enemy" if _player_faction != "empire" else "ally"})

func _setup_tow_cable_visuals() -> void:
	_tow_im = ImmediateMesh.new()
	var cmat := StandardMaterial3D.new()
	cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cmat.albedo_color = Color(0.95, 0.96, 1.0)
	cmat.emission_enabled = true
	cmat.emission = Color(1.0, 0.78, 0.36)
	cmat.emission_energy_multiplier = 2.6
	cmat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_tow_mesh_mi = MeshInstance3D.new()
	_tow_mesh_mi.name = "SnowspeederTowCable"
	_tow_mesh_mi.mesh = _tow_im
	_tow_mesh_mi.material_override = cmat
	_tow_mesh_mi.top_level = true
	_tow_mesh_mi.visible = false
	_tow_mesh_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_tow_mesh_mi)

	# 3 luminous steel cable coils wrapping visibly around the AT-AT legs as laps complete
	var tm := TorusMesh.new()
	tm.inner_radius = 12.2
	tm.outer_radius = 13.0
	tm.rings = 24
	tm.ring_segments = 10
	for ri in range(3):
		var rmi := MeshInstance3D.new()
		rmi.name = "TowCableWrap_%d" % ri
		rmi.mesh = tm
		rmi.material_override = cmat
		rmi.top_level = true
		rmi.visible = false
		rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(rmi)
		_tow_wrap_rings.append(rmi)

func try_toggle_tow_cable(player_node: Node3D) -> bool:
	if player_node == null or not is_instance_valid(player_node):
		return false
	if _tow_target != null and is_instance_valid(_tow_target):
		_release_tow_cable("TOW CABLE RELEASED", Color(0.82, 0.90, 1.0))
		return true

	# Find closest alive AT-AT within harpoon envelope (< 145m, low altitude < 105m AGL)
	var ppos := player_node.global_position
	var agl := ppos.y - _sample_y(ppos.x, ppos.z)
	var best_at: GroundWalker = null
	var best_d := 148.0
	for at in atat_walkers:
		if not is_instance_valid(at) or not at.alive:
			continue
		var anchor := at.get_leg_anchor_world()
		var d := ppos.distance_to(anchor)
		if d < best_d:
			best_d = d
			best_at = at
	if best_at == null:
		notice_requested.emit("HARPOON: CLOSE WITHIN 145m OF AN AT-AT'S LEGS!", Color(1.0, 0.72, 0.30), 2.4)
		return false
	if agl > 115.0:
		notice_requested.emit("HARPOON: DROP ALTITUDE BELOW 100m TO ATTACH CABLE!", Color(1.0, 0.72, 0.30), 2.4)
		return false

	_tow_target = best_at
	var anchor := best_at.get_leg_anchor_world()
	_tow_last_ang = atan2(ppos.x - anchor.x, ppos.z - anchor.z)
	_tow_cum_rad = 0.0
	_tow_lap_announced = 0
	_tow_bad_t = 0.0
	if player_node.get("tow_cable_active") != null:
		player_node.set("tow_cable_active", true)
	FlightAudio.play_sfx("torpedo", -7.5)
	notice_requested.emit("HARPOON LOCKED ON %s - ORBIT LEGS TO TRIP!" % best_at.display_name, Color(1.0, 0.82, 0.32), 3.4)
	return true

func _release_tow_cable(msg: String = "", col: Color = Color(1.0, 0.72, 0.30)) -> void:
	if _tow_target != null and is_instance_valid(_tow_target) and _tow_target.alive:
		_tow_target.set_tow_cinch(0.0)
	_tow_target = null
	_tow_cum_rad = 0.0
	_tow_lap_announced = 0
	_tow_bad_t = 0.0
	if _tow_mesh_mi != null:
		_tow_mesh_mi.visible = false
	for rmi in _tow_wrap_rings:
		if is_instance_valid(rmi):
			rmi.visible = false
	if _player != null and is_instance_valid(_player) and _player.get("tow_cable_active") != null:
		_player.set("tow_cable_active", false)
	if not msg.is_empty():
		notice_requested.emit(msg, col, 2.6)

func _update_tow_cable(dt: float) -> void:
	if _tow_target == null:
		return
	if not is_instance_valid(_tow_target) or not _tow_target.alive or _player == null or not is_instance_valid(_player) or not bool(_player.get("alive")):
		_release_tow_cable()
		return

	var ppos := _player.global_position
	var anchor := _tow_target.get_leg_anchor_world()
	var hdist := Vector2(ppos.x - anchor.x, ppos.z - anchor.z).length()
	var agl := ppos.y - _sample_y(ppos.x, ppos.z)
	if hdist > 165.0 or hdist < 18.0 or agl > 125.0:
		_tow_bad_t += dt
		if _tow_bad_t > 1.4:
			FlightAudio.play_sfx("shield_hit", -8.0)
			_release_tow_cable("TOW CABLE SNAPPED - STAY WITHIN 20-160m OF LEGS!", Color(1.0, 0.36, 0.24))
			return
	else:
		_tow_bad_t = maxf(0.0, _tow_bad_t - dt * 1.6)

	var ang := atan2(ppos.x - anchor.x, ppos.z - anchor.z)
	var dang := wrapf(ang - _tow_last_ang, -PI, PI)
	_tow_last_ang = ang
	_tow_cum_rad += dang
	var laps := absf(_tow_cum_rad) / TAU
	# Visually cinch the trapped AT-AT's legs inward & rock its hull as the cable tightens!
	_tow_target.set_tow_cinch(clampf(laps / 2.25, 0.0, 1.0))

	if laps >= 1.0 and _tow_lap_announced < 1:
		_tow_lap_announced = 1
		FlightAudio.play_sfx("ui_switch", -7.0)
		notice_requested.emit("TOW CABLE: ONE MORE PASS!", Color(1.0, 0.84, 0.34), 2.4)
	elif laps >= 1.85 and _tow_lap_announced < 2:
		_tow_lap_announced = 2
		FlightAudio.play_sfx("ui_switch", -6.5)
		notice_requested.emit("CABLE TAUT - COMPLETING FINAL WRAP!", Color(0.36, 0.96, 0.62), 2.2)

	# Render taut 3D steel tow cable from Snowspeeder rear harpoon gun to AT-AT leg anchor
	if _tow_mesh_mi != null and _tow_im != null:
		var tail_p := ppos + _player.global_transform.basis.z * 2.5 - _player.global_transform.basis.y * 0.25
		var seg_dir := (anchor - tail_p)
		var cam := get_viewport().get_camera_3d()
		var to_cam := ((cam.global_position if cam != null else ppos + Vector3(0.0, 20.0, 30.0)) - (tail_p + anchor) * 0.5).normalized()
		var side := seg_dir.normalized().cross(to_cam)
		if side.length_squared() < 0.001:
			side = Vector3.UP
		else:
			side = side.normalized()
		var hw := 0.085
		_tow_im.clear_surfaces()
		_tow_im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
		for si in range(7):
			var f := float(si) / 6.0
			var sag := sin(f * PI) * 2.2
			var pt := tail_p.lerp(anchor, f) + Vector3(0.0, -sag, 0.0)
			_tow_im.surface_add_vertex(pt + side * hw)
			_tow_im.surface_add_vertex(pt - side * hw)
		_tow_im.surface_end()
		_tow_mesh_mi.visible = true

	# Show progressive cable coils wrapped around the AT-AT's legs
	for ri in range(_tow_wrap_rings.size()):
		var rmi := _tow_wrap_rings[ri]
		if not is_instance_valid(rmi):
			continue
		var need_lap := 0.35 + float(ri) * 0.65
		rmi.visible = (laps >= need_lap)
		if rmi.visible:
			rmi.global_position = anchor + Vector3(0.0, -3.5 + float(ri) * 3.4, 0.0)

	# 2.25 laps (810 deg) trips the AT-AT head-first into the glacial snow!
	if laps >= 2.25:
		var felled := _tow_target
		_release_tow_cable("CABLE DETACHED - %s GOING DOWN!" % felled.display_name, Color(0.32, 1.0, 0.58))
		felled.trigger_tow_cable_topple(true)

func _fire_ion_cannon_volley() -> void:
	var origin := Vector3(365.0, _sample_y(365.0, -885.0) + 56.0, -885.0)
	if _ion_muzzle != null and is_instance_valid(_ion_muzzle):
		origin = _ion_muzzle.global_position
	elif _ion_cannon_root != null and is_instance_valid(_ion_cannon_root):
		origin = _ion_cannon_root.global_position + Vector3(0.0, 56.0, 0.0)
	if _ion_barrel_pivot != null and is_instance_valid(_ion_barrel_pivot):
		_ion_barrel_pivot.rotation_degrees.x = _rng.randf_range(34.0, 56.0)
		_ion_barrel_pivot.rotation_degrees.y = _rng.randf_range(-28.0, 28.0)

	# Launch twin electric-blue Planet Defender Ion Orbs soaring straight into orbit!
	var dir := Vector3(_rng.randf_range(-0.14, 0.14), 0.94, _rng.randf_range(-0.34, -0.14)).normalized()
	for oi in range(2):
		var orb_m := SphereMesh.new()
		orb_m.radius = 12.5
		orb_m.height = 25.0
		orb_m.radial_segments = 16
		orb_m.rings = 10
		var omat := StandardMaterial3D.new()
		omat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		omat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		omat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		omat.albedo_color = Color(0.36, 0.84, 1.0, 0.96)
		omat.emission_enabled = true
		omat.emission = Color(0.28, 0.78, 1.0)
		omat.emission_energy_multiplier = 7.5
		var mi := MeshInstance3D.new()
		mi.name = "V150IonOrb_%d" % oi
		mi.mesh = orb_m
		mi.material_override = omat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.position = origin - dir * (float(oi) * 68.0)
		mi.scale = Vector3(0.85, 2.2, 0.85)
		_surface_root.add_child(mi)
		_ion_orbs.append({"node": mi, "vel": dir * 560.0, "age": 0.0})

	if _vfx != null:
		_vfx.spawn_explosion(origin, 3.8, Color(0.28, 0.82, 1.0), false)
	FlightAudio.play_sfx_3d(origin, "torpedo", -3.0, 1400.0)
	if _orbital_tyrant != null and is_instance_valid(_orbital_tyrant) and _orbital_tyrant.has_method("apply_ion_emp"):
		_orbital_tyrant.call("apply_ion_emp", 10.0)
	notice_requested.emit("V-150 ION CANNON FIRING - COVERING TRANSPORT ESCAPE!", Color(0.34, 0.86, 1.0), 3.4)

func _launch_gr75_transport(idx: int) -> void:
	if not ResourceLoader.exists(GR75_GLB):
		return
	var lx := -165.0 if (idx % 2 == 0) else 135.0
	var lz := -985.0 - float(idx % 2) * 55.0
	var gy := _sample_y(lx, lz)
	var tr := ShipCatalog.instantiate_glb(GR75_GLB, 108.0, 180.0, false)
	tr.name = "HothGR75Transport_%d" % idx
	tr.position = Vector3(lx, gy + 26.0, lz)
	tr.rotation_degrees = Vector3(36.0, 0.0, 0.0)
	CinemaFX._disable_shadow_recursive(tr)
	_surface_root.add_child(tr)

	# Blue ion thruster glow beacon at transport stern
	var gm := SphereMesh.new()
	gm.radius = 6.5
	gm.height = 13.0
	var gmat := StandardMaterial3D.new()
	gmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	gmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	gmat.albedo_color = Color(0.28, 0.78, 1.0, 0.95)
	gmat.emission_enabled = true
	gmat.emission = Color(0.24, 0.76, 1.0)
	gmat.emission_energy_multiplier = 6.0
	var gmi := MeshInstance3D.new()
	gmi.mesh = gm
	gmi.material_override = gmat
	gmi.position = Vector3(0.0, 0.0, 48.0)
	tr.add_child(gmi)

	_gr75_ships.append({
		"node": tr,
		"vel": Vector3(_rng.randf_range(-10.0, 10.0), 42.0, -34.0),
		"age": 0.0,
	})
	_gr75_launched_count += 1
	if idx > 0:
		notice_requested.emit("GR-75 TRANSPORT %d LIFTING OFF FROM ECHO BASE!" % _gr75_launched_count, Color(0.46, 0.88, 1.0), 3.0)

func _on_dss02_destroyed(_core_name: String, world_pos: Vector3) -> void:
	_shield_alive = false
	if _shield_dome != null and is_instance_valid(_shield_dome):
		_shield_dome.visible = false
	if _vfx != null:
		_vfx.spawn_explosion(world_pos, 9.5, Color(0.42, 0.84, 1.0), true)
		_vfx.spawn_explosion(world_pos + Vector3(24.0, 12.0, -14.0), 6.5, Color(1.0, 0.56, 0.14), true)
	notice_requested.emit("DSS-02 MAIN GENERATOR DESTROYED - ECHO BASE SHIELD DOWN!", Color(1.0, 0.34, 0.22), 5.0)
	ticket_delta_requested.emit("alliance", -38)

func _on_walker_destroyed(unit: Node3D, by_player: bool) -> void:
	var is_at := (unit is GroundWalker and (unit as GroundWalker).walker_kind == "atat")
	if is_at:
		var lbl := (unit as GroundWalker).display_name
		notice_requested.emit("%s DESTROYED!" % lbl, Color(0.32, 1.0, 0.58) if by_player else Color(1.0, 0.74, 0.28), 3.6)
		ticket_delta_requested.emit("empire", -18)
	else:
		ticket_delta_requested.emit("empire", -6)

func update_battle(delta: float, paused: bool) -> void:
	if paused:
		return
	var dt := minf(delta, 0.05)

	# 1. Update Snowspeeder Harpoon & Tow-Cable
	_update_tow_cable(dt)

	# 2. Shield dome subtle shimmer
	if _shield_alive and _shield_dome_mat != null:
		var sh_p := 0.0
		if dss02_target != null and is_instance_valid(dss02_target) and dss02_target.alive:
			sh_p = maxf(0.0, 1.0 - dss02_target.hp / maxf(1.0, dss02_target.max_hp)) * 0.45
		_shield_dome_mat.set_shader_parameter("pulse", sh_p)

	# 3. v-150 Planet Defender Ion Cannon volleys
	_ion_timer -= dt
	if _ion_timer <= 0.0:
		_ion_timer = 22.0
		_fire_ion_cannon_volley()
	for oi in range(_ion_orbs.size() - 1, -1, -1):
		var od: Dictionary = _ion_orbs[oi]
		var onode: Node3D = od["node"] as Node3D
		od["age"] = float(od["age"]) + dt
		if onode != null and is_instance_valid(onode):
			onode.position += (od["vel"] as Vector3) * dt
		if float(od["age"]) > 3.6 or (onode != null and is_instance_valid(onode) and onode.position.y > 1680.0):
			if onode != null and is_instance_valid(onode):
				onode.queue_free()
			_ion_orbs.remove_at(oi)

	# 4. Articulating 1.4 FD P-Tower & DF.9 Trench Turrets firing at Blizzard Force!
	if not _neutral_obs and _vfx != null:
		for td in _turrets:
			var troot: Node3D = td["root"] as Node3D
			if troot == null or not is_instance_valid(troot):
				continue
			td["cd"] = float(td["cd"]) - dt
			if float(td["cd"]) > 0.0:
				continue
			var is_pt := (str(td["kind"]) == "ptower")
			td["cd"] = _rng.randf_range(1.4, 2.6) if is_pt else _rng.randf_range(0.95, 1.85)
			var tgt_w: GroundWalker = null
			var best_d2 := (1150.0 * 1150.0) if is_pt else (760.0 * 760.0)
			for w in walkers:
				if not is_instance_valid(w) or not w.alive:
					continue
				if is_pt and w.walker_kind != "atat":
					continue
				var d2 := troot.global_position.distance_squared_to(w.global_position)
				if d2 < best_d2:
					best_d2 = d2
					tgt_w = w
			if tgt_w == null:
				continue
			var aim_p := tgt_w.global_position + Vector3(_rng.randf_range(-12.0, 12.0), _rng.randf_range(-6.0, 10.0), _rng.randf_range(-12.0, 12.0))
			var head: Node3D = td["head"] as Node3D
			if head != null and is_instance_valid(head):
				var to_t := aim_p - head.global_position
				head.rotation.y = atan2(-to_t.x, -to_t.z)
			var muz: Node3D = td["muzzle"] as Node3D
			var origin := muz.global_position if (muz != null and is_instance_valid(muz)) else (troot.global_position + Vector3(0.0, 8.5, 0.0))
			var bdir := (aim_p - origin).normalized()
			_vfx.fire_bolt(origin, bdir, 680.0 if is_pt else 640.0, Color(1.0, 0.24, 0.16), 1.15 if is_pt else 0.90, 0.92 if is_pt else 0.76, "alliance", 4.0 if is_pt else 2.0, false)

	# 5. GR-75 Evacuation Transports ascending into orbit
	if _gr75_launched_count < 4:
		_gr75_spawn_cd -= dt
		if _gr75_spawn_cd <= 0.0:
			_gr75_spawn_cd = 36.0
			_launch_gr75_transport(_gr75_launched_count)
	for gi in range(_gr75_ships.size() - 1, -1, -1):
		var gd: Dictionary = _gr75_ships[gi]
		var gn: Node3D = gd["node"] as Node3D
		gd["age"] = float(gd["age"]) + dt
		if gn != null and is_instance_valid(gn):
			gn.position += (gd["vel"] as Vector3) * dt
		if float(gd["age"]) > 28.0 or (gn != null and is_instance_valid(gn) and gn.position.y > 1180.0):
			if gn != null and is_instance_valid(gn):
				if _vfx != null:
					_vfx.spawn_explosion(gn.global_position, 2.8, Color(0.45, 0.88, 1.0), false)
				gn.queue_free()
			_gr75_ships.remove_at(gi)
			_gr75_escaped_count += 1
			notice_requested.emit("REBEL TRANSPORT CLEARED BLOCKADE (%d ESCAPED)!" % _gr75_escaped_count, Color(0.36, 0.94, 0.68), 3.0)
			ticket_delta_requested.emit("empire", -8)

func get_debug_state() -> Dictionary:
	var alive_atats := 0
	for a in atat_walkers:
		if is_instance_valid(a) and a.alive:
			alive_atats += 1
	return {
		"walkers_total": walkers.size(),
		"atats_alive": alive_atats,
		"turrets_total": _turrets.size(),
		"shield_alive": _shield_alive,
		"gr75_launched": _gr75_launched_count,
		"tow_attached": _tow_target != null and is_instance_valid(_tow_target),
		"tow_laps": absf(_tow_cum_rad) / TAU,
	}
