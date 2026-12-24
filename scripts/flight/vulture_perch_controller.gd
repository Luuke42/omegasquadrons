class_name VulturePerchController
extends Node3D

# Proximity-scrambling perched Vulture Droid & Hyena Droid Bomber controller for CIS capital ship hulls
# and Episode I Lucrehulk Hangar Bays (Godot Squadrons v0.17.0).
# Supports magnetic clamping flush onto curved capital armor, idle head scanning &
# hangar patrolling, proximity alert eye-flare, smooth walker-to-starfighter takeoff
# transformation, thruster ignition plumes, and seamless handover to live AiSquadronShip.
# Strictly 7-bit ASCII.

const MAX_SCRAMBLED_AI: int = 12
const MOBILE_ANIM_CULL_DIST: float = 650.0
const ALERT_DURATION: float = 0.28
const TAKEOFF_END: float = 1.18
const MORPH_DURATION: float = 0.85
const FLYBY_DURATION: float = 6.5

# Blender raycast-verified normalized dorsal hull perch coordinates in unrotated GLB extent space.
const CIS_PERCH_LAYOUTS: Dictionary = {
	"providence.glb": [
		{"pos": Vector3(-0.0480,  0.0145, -0.1800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -72.0},
		{"pos": Vector3( 0.0480,  0.0145, -0.1800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  72.0},
		{"pos": Vector3(-0.0480,  0.0145, -0.1000), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -65.0},
		{"pos": Vector3( 0.0480,  0.0145, -0.1000), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  65.0},
		{"pos": Vector3(-0.0440,  0.0145, -0.0200), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -55.0},
		{"pos": Vector3( 0.0440,  0.0145, -0.0200), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  55.0},
		{"pos": Vector3(-0.0260,  0.0044,  0.0800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -45.0},
		{"pos": Vector3( 0.0260,  0.0044,  0.0800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  45.0},
	],
	"providence_aaa.glb": [
		{"pos": Vector3(-0.0480,  0.0360, -0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -72.0},
		{"pos": Vector3( 0.0480,  0.0360, -0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  72.0},
		{"pos": Vector3(-0.0520,  0.0420, -0.0400), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -62.0},
		{"pos": Vector3( 0.0520,  0.0420, -0.0400), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  62.0},
		{"pos": Vector3(-0.0460,  0.0380,  0.0800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -52.0},
		{"pos": Vector3( 0.0460,  0.0380,  0.0800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  52.0},
	],
	"munificent.glb": [
		{"pos": Vector3(-0.0550,  0.0557, -0.2200), "normal": Vector3(-0.130, 0.991, -0.033), "yaw": -78.0},
		{"pos": Vector3( 0.0550,  0.0557, -0.2200), "normal": Vector3( 0.103, 0.994, -0.024), "yaw":  78.0},
		{"pos": Vector3(-0.0550,  0.0308, -0.1000), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -70.0},
		{"pos": Vector3( 0.0550,  0.0308, -0.1000), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  70.0},
		{"pos": Vector3(-0.0550,  0.0429,  0.0400), "normal": Vector3(-0.200, 0.940, -0.280), "yaw": -62.0},
		{"pos": Vector3( 0.0550,  0.0429,  0.0400), "normal": Vector3( 0.200, 0.940, -0.280), "yaw":  62.0},
		{"pos": Vector3(-0.0520, -0.0003,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -52.0},
		{"pos": Vector3( 0.0520, -0.0003,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  52.0},
	],
	"recusant.glb": [
		{"pos": Vector3(-0.0240,  0.0355,  0.0200), "normal": Vector3(-0.420, 0.895, -0.140), "yaw": -75.0},
		{"pos": Vector3( 0.0240,  0.0457,  0.0200), "normal": Vector3( 0.000, 0.985, -0.170), "yaw":  75.0},
		{"pos": Vector3(-0.0260,  0.0449,  0.1400), "normal": Vector3(-0.310, 0.950,  0.036), "yaw": -62.0},
		{"pos": Vector3( 0.0260,  0.0524,  0.1400), "normal": Vector3( 0.350, 0.928,  0.124), "yaw":  62.0},
		{"pos": Vector3( 0.0000,  0.0592, -0.2400), "normal": Vector3( 0.180, 0.980, -0.080), "yaw": -22.0},
		{"pos": Vector3( 0.0240,  0.0295,  0.2400), "normal": Vector3(-0.180, 0.982,  0.055), "yaw":  48.0},
	],
	"lucrehulk.glb": [
		{"pos": Vector3(-0.2185,  0.0544,  0.2605), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -40.0},
		{"pos": Vector3( 0.2185,  0.0544,  0.2605), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  40.0},
		{"pos": Vector3(-0.3234,  0.0418,  0.1051), "normal": Vector3(-0.207, 0.977,  0.055), "yaw": -72.0},
		{"pos": Vector3( 0.3234,  0.0418,  0.1051), "normal": Vector3( 0.207, 0.977,  0.055), "yaw":  72.0},
		{"pos": Vector3(-0.3299,  0.0414, -0.0823), "normal": Vector3(-0.211, 0.976, -0.056), "yaw": -104.0},
		{"pos": Vector3( 0.3299,  0.0414, -0.0823), "normal": Vector3( 0.210, 0.976, -0.056), "yaw":  104.0},
		{"pos": Vector3(-0.2362,  0.0412, -0.2446), "normal": Vector3(-0.157, 0.975, -0.157), "yaw": -136.0},
		{"pos": Vector3( 0.2362,  0.0412, -0.2446), "normal": Vector3( 0.157, 0.975, -0.157), "yaw":  136.0},
		{"pos": Vector3(-0.1051,  0.0605, -0.3234), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -162.0},
		{"pos": Vector3( 0.1051,  0.0605, -0.3234), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  162.0},
	],
	"bblucrehulk.glb": [
		{"pos": Vector3(-0.2185,  0.0095,  0.2605), "normal": Vector3(-0.208, 0.956,  0.208), "yaw": -40.0},
		{"pos": Vector3( 0.2185,  0.0091,  0.2605), "normal": Vector3( 0.207, 0.956,  0.208), "yaw":  40.0},
		{"pos": Vector3(-0.3234,  0.0062,  0.1051), "normal": Vector3(-0.288, 0.955,  0.077), "yaw": -72.0},
		{"pos": Vector3( 0.3234,  0.0055,  0.1051), "normal": Vector3( 0.288, 0.954,  0.077), "yaw":  72.0},
		{"pos": Vector3(-0.3299,  0.0022, -0.0823), "normal": Vector3(-0.293, 0.953, -0.079), "yaw": -104.0},
		{"pos": Vector3( 0.3299,  0.0015, -0.0823), "normal": Vector3( 0.293, 0.953, -0.079), "yaw":  104.0},
		{"pos": Vector3(-0.2362, -0.0013, -0.2446), "normal": Vector3(-0.218, 0.951, -0.218), "yaw": -136.0},
		{"pos": Vector3( 0.2362, -0.0018, -0.2446), "normal": Vector3( 0.218, 0.951, -0.218), "yaw":  136.0},
		{"pos": Vector3(-0.1051,  0.0145, -0.3234), "normal": Vector3( 0.004, 1.000, -0.026), "yaw": -162.0},
		{"pos": Vector3( 0.1051,  0.0137, -0.3234), "normal": Vector3( 0.004, 1.000, -0.026), "yaw":  162.0},
	],
	"core_ship.glb": [
		{"pos": Vector3( 0.2252,  0.1811,  0.1300), "normal": Vector3( 0.578, 0.738,  0.347), "yaw":  60.0},
		{"pos": Vector3( 0.0673,  0.1811,  0.2511), "normal": Vector3( 0.175, 0.742,  0.648), "yaw":  15.0},
		{"pos": Vector3(-0.2252,  0.1811,  0.1300), "normal": Vector3(-0.578, 0.738,  0.347), "yaw": -60.0},
		{"pos": Vector3(-0.2252,  0.1811, -0.1300), "normal": Vector3(-0.578, 0.738, -0.347), "yaw": -120.0},
		{"pos": Vector3( 0.0000,  0.1814, -0.2600), "normal": Vector3( 0.000, 0.738, -0.674), "yaw": 180.0},
		{"pos": Vector3( 0.2252,  0.1811, -0.1300), "normal": Vector3( 0.578, 0.738, -0.347), "yaw": 120.0},
	],
	"cis_missile_frigate.glb": [
		{"pos": Vector3(-0.1080,  0.0166, -0.2600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -68.0},
		{"pos": Vector3( 0.1080,  0.0166, -0.2600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  68.0},
		{"pos": Vector3(-0.0480,  0.0102,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -58.0},
		{"pos": Vector3( 0.0480,  0.0102,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  58.0},
		{"pos": Vector3(-0.0620,  0.0288,  0.2800), "normal": Vector3( 0.000, 0.988, -0.155), "yaw": -48.0},
		{"pos": Vector3( 0.0620,  0.0288,  0.2800), "normal": Vector3( 0.000, 0.988, -0.155), "yaw":  48.0},
	],
	"cis_missile_frigate_aaa.glb": [
		{"pos": Vector3(-0.0620,  0.0480, -0.1800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -68.0},
		{"pos": Vector3( 0.0620,  0.0480, -0.1800), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  68.0},
		{"pos": Vector3(-0.0640,  0.0520,  0.0200), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -58.0},
		{"pos": Vector3( 0.0640,  0.0520,  0.0200), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  58.0},
		{"pos": Vector3(-0.0560,  0.0440,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw": -48.0},
		{"pos": Vector3( 0.0560,  0.0440,  0.1600), "normal": Vector3( 0.000, 1.000,  0.000), "yaw":  48.0},
	],
	"dreadnaught.glb": [
		{"pos": Vector3(-0.0380,  0.0757, -0.3400), "normal": Vector3( 0.000, 0.991, -0.131), "yaw": -72.0},
		{"pos": Vector3( 0.0380,  0.0757, -0.3400), "normal": Vector3( 0.000, 0.991, -0.131), "yaw":  72.0},
		{"pos": Vector3(-0.0440,  0.0417, -0.0200), "normal": Vector3(-0.252, 0.968, -0.015), "yaw": -60.0},
		{"pos": Vector3( 0.0440,  0.0417, -0.0200), "normal": Vector3( 0.252, 0.968, -0.015), "yaw":  60.0},
		{"pos": Vector3(-0.0280,  0.0704,  0.2600), "normal": Vector3( 0.002, 1.000,  0.028), "yaw": -44.0},
		{"pos": Vector3( 0.0280,  0.0704,  0.2600), "normal": Vector3(-0.002, 1.000,  0.028), "yaw":  44.0},
	],
}

const THRUSTER_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 flare_col : source_color = vec3(0.76, 0.22, 1.0);
uniform float intensity = 4.2;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(along, 1.55) * pow(ndv, 1.35);
	vec3 col = mix(flare_col, vec3(1.0, 0.94, 0.88), clamp(core * 0.72, 0.0, 0.85));
	ALBEDO = col * core * intensity;
	ALPHA = clamp(core, 0.0, 1.0);
}
"""

var _battle_root: Node3D = null
var _vfx: SpaceVFX = null
var _ai_ships: Array[AiSquadronShip] = []
var _enemy_units: Array[Node3D] = []
var _radar_contacts: Array = []
var _player_ref: Node3D = null
var _enemy_pool_for_cis: Array[Node3D] = []
var _in_space: bool = true
var _floor_y: float = -135.0
var _is_water: bool = false
var _crash_fx: StarshipCrashFX = null
var _on_ai_destroyed: Callable = Callable()
var _cis_radar_team: String = "enemy"

var _entries: Array[Dictionary] = []
var _populated_classes: Array[String] = []
var _lucrehulk_shields_down: bool = false
var _launched_ai_count: int = 0
var _anim_t: float = 0.0
var _sfx_cd: float = 0.0
var _rng := RandomNumberGenerator.new()
var _plume_shader: Shader = null

func _init() -> void:
	_rng.seed = 20050519

func setup(
	battle_root: Node3D,
	vfx: SpaceVFX,
	ai_ships: Array[AiSquadronShip],
	enemy_units: Array[Node3D],
	radar_contacts: Array,
	player_ref: Node3D,
	enemy_pool_for_cis: Array[Node3D],
	in_space: bool,
	floor_y: float,
	is_water: bool,
	crash_fx: StarshipCrashFX,
	on_ai_destroyed: Callable = Callable(),
	cis_radar_team: String = "enemy"
) -> void:
	_battle_root = battle_root
	_vfx = vfx
	_ai_ships = ai_ships
	_enemy_units = enemy_units
	_radar_contacts = radar_contacts
	_player_ref = player_ref
	_enemy_pool_for_cis = enemy_pool_for_cis
	_in_space = in_space
	_floor_y = floor_y
	_is_water = is_water
	_crash_fx = crash_fx
	_on_ai_destroyed = on_ai_destroyed
	_cis_radar_team = cis_radar_team

func set_lucrehulk_shields_down(down: bool) -> void:
	_lucrehulk_shields_down = down

static func _basis_align_up_yaw(local_normal: Vector3, yaw_deg: float) -> Basis:
	var up_v := local_normal.normalized()
	if up_v.length_squared() < 0.01:
		up_v = Vector3.UP
	var ref_f := Vector3.FORWARD if absf(up_v.dot(Vector3.FORWARD)) < 0.92 else Vector3.RIGHT
	var right_v := ref_f.cross(up_v).normalized()
	var z_v := right_v.cross(up_v).normalized()
	var align_b := Basis(right_v, up_v, z_v).orthonormalized()
	var yaw_b := Basis(up_v, deg_to_rad(yaw_deg)).orthonormalized()
	return (yaw_b * align_b).orthonormalized()

static func _calc_mesh_local_aabb(node: Node3D) -> AABB:
	var res := AABB()
	var has_any := false
	var stack: Array = [[node, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var cur: Node = item[0]
		var xf: Transform3D = item[1]
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma := mi.mesh.get_aabb()
				for ci in range(8):
					var pt := xf * ma.get_endpoint(ci)
					if not has_any:
						res = AABB(pt, Vector3.ZERO)
						has_any = true
					else:
						res = res.expand(pt)
		for ch in cur.get_children():
			if ch is Node3D:
				stack.append([ch, xf * (ch as Node3D).transform])
			else:
				stack.append([ch, xf])
	return res

static func is_walker_ship_id(ship_id: String) -> bool:
	return ship_id == "vulture" or ship_id == "vulture_tpm" or ship_id == "hyena"

func add_perched_hyena(
	parent_hull: Node3D,
	local_pos: Vector3,
	local_normal: Vector3,
	yaw_deg: float,
	trigger_dist: float = 420.0,
	patrol_amp: float = 0.0,
	requires_shields_down: bool = false,
	scale_ext: float = 11.0
) -> Node3D:
	return add_perched_vulture(parent_hull, local_pos, local_normal, yaw_deg, "hyena", trigger_dist, patrol_amp, requires_shields_down, scale_ext)

func add_perched_vulture(
	parent_hull: Node3D,
	local_pos: Vector3,
	local_normal: Vector3,
	yaw_deg: float,
	ship_id: String = "vulture",
	trigger_dist: float = 420.0,
	patrol_amp: float = 0.0,
	requires_shields_down: bool = false,
	scale_ext: float = 9.5
) -> Node3D:
	if parent_hull == null or not is_instance_valid(parent_hull):
		return null

	var use_sid := ship_id if is_walker_ship_id(ship_id) else "vulture"
	var spec := ShipCatalog.get_ship(use_sid)
	var glb_path := str(spec.get("glb", "res://assets/fotg/vulture.glb"))
	if not ResourceLoader.exists(glb_path):
		return null
	var holder := Node3D.new()
	holder.name = ("PerchedHyena_%d" if use_sid == "hyena" else "PerchedVulture_%d") % _entries.size()
	holder.position = local_pos
	holder.basis = _basis_align_up_yaw(local_normal, yaw_deg)
	parent_hull.add_child(holder)

	var vd := ShipCatalog.instantiate_glb(str(spec["glb"]), scale_ext, float(spec.get("rot_y", 180.0)), false, spec, false)
	CinemaFX._disable_shadow_recursive(vd)
	holder.add_child(vd)

	var anim := VultureAnimator.new(vd)
	var phase := _rng.randf_range(0.0, TAU)
	if anim.is_valid():
		anim.apply_pose(1.0, phase, 2.4 if patrol_amp > 0.01 else 0.0)
	var hb := ShipCatalog._calc_aabb(vd)
	if hb.size.length_squared() > 0.0001:
		# Seat magnetic claw feet slightly into deck/hull plate for zero air gap on curved armor.
		vd.position.y += (0.0 - hb.position.y) - 0.14

	var entry := {
		"state": "idle",
		"state_t": 0.0,
		"parent_hull": parent_hull,
		"holder": holder,
		"model": vd,
		"anim": anim,
		"ship_id": use_sid,
		"scale_ext": scale_ext,
		"trigger_dist": trigger_dist,
		"patrol_amp": patrol_amp,
		"requires_shields_down": requires_shields_down,
		"phase": phase,
		"base_model_y": vd.position.y,
		"flight_model_y": 0.0,
		"launch_up": Vector3.UP,
		"launch_fwd": Vector3.FORWARD,
		"launch_dir": Vector3.FORWARD,
		"flare_root": null,
		"flare_mats": [],
		"flyby_t": 0.0,
		"flyby_fire_cd": 0.45,
	}
	_entries.append(entry)
	return holder

func populate_cis_capital(
	cap_node: Node3D,
	glb_path: String,
	extent: float,
	ship_id: String = "vulture",
	trigger_dist: float = 440.0
) -> int:
	if cap_node == null or not is_instance_valid(cap_node):
		return 0
	var key := glb_path.get_file().to_lower()
	if not CIS_PERCH_LAYOUTS.has(key):
		return 0
	var layout: Array = CIS_PERCH_LAYOUTS[key]
	var scale_ext := clampf(extent * 0.018, 7.8, 9.5)
	var count := 0

	var hull_root: Node3D = cap_node.get("_hull_root") as Node3D
	if hull_root != null and is_instance_valid(hull_root):
		for pdef in layout:
			var np: Vector3 = pdef["pos"]
			var nn: Vector3 = pdef["normal"]
			var ydeg: float = float(pdef["yaw"])
			if add_perched_vulture(hull_root, np * extent, nn, ydeg, ship_id, trigger_dist, 0.0, false, scale_ext) != null:
				count += 1
		if count > 0 and not _populated_classes.has(key):
			_populated_classes.append(key)
		return count

	# Decorative ShipCatalog.instantiate_glb capital ship: transform exact normalized model-local
	# coordinates through child model's Transform3D (works accurately for ANY rot_y_deg!).
	if cap_node.get_child_count() > 0 and cap_node.get_child(0) is Node3D:
		var mdl := cap_node.get_child(0) as Node3D
		var raw_aabb := _calc_mesh_local_aabb(mdl)
		var raw_max_d: float = float(cap_node.get_meta("raw_max_d", maxf(0.01, maxf(raw_aabb.size.x, maxf(raw_aabb.size.y, raw_aabb.size.z)))))
		var raw_c := raw_aabb.get_center()
		var mdl_xf := mdl.transform
		var mdl_rot := mdl_xf.basis.orthonormalized()
		var extra_yaw := mdl.rotation_degrees.y
		for pdef in layout:
			var np: Vector3 = pdef["pos"]
			var nn: Vector3 = pdef["normal"]
			var ydeg: float = float(pdef["yaw"])
			var lpos := mdl_xf * (raw_c + np * raw_max_d)
			var lnorm := (mdl_rot * nn).normalized()
			if add_perched_vulture(cap_node, lpos, lnorm, ydeg + extra_yaw, ship_id, trigger_dist, 0.0, false, scale_ext) != null:
				count += 1
		if count > 0 and not _populated_classes.has(key):
			_populated_classes.append(key)
		return count

	return 0

func get_populated_hull_classes() -> Array[String]:
	var out: Array[String] = []
	for cls_name in _populated_classes:
		out.append(cls_name)
	return out

func get_counts() -> Dictionary:
	var idle_c := 0
	var launch_c := 0
	for e in _entries:
		var st := str(e["state"])
		if st == "idle":
			idle_c += 1
		elif st == "alert" or st == "takeoff" or st == "flyby":
			launch_c += 1
	return {
		"total": _entries.size(),
		"idle": idle_c,
		"launching": launch_c,
		"launched_ai": _launched_ai_count,
	}

func force_scramble_near(world_pos: Vector3, radius: float, preset_t: float = -1.0) -> int:
	var r2 := radius * radius
	var count := 0
	var player_pos := _player_ref.global_position if (_player_ref != null and is_instance_valid(_player_ref)) else world_pos
	for e in _entries:
		if str(e["state"]) != "idle":
			continue
		var holder: Node3D = e["holder"]
		if not is_instance_valid(holder):
			continue
		if holder.global_position.distance_squared_to(world_pos) > r2:
			continue
		e["state"] = "alert"
		e["state_t"] = 0.0 if preset_t >= 0.0 else -_rng.randf_range(0.04, 0.26)
		count += 1
		if preset_t >= 0.0:
			var target_t := preset_t + float(count % 4) * 0.06
			var sim_t := 0.0
			var step_dt := 0.05
			while sim_t < target_t and (str(e["state"]) == "alert" or str(e["state"]) == "takeoff"):
				var dt_s := minf(step_dt, target_t - sim_t)
				_step_entry(e, dt_s, player_pos, true)
				sim_t += dt_s
	return count

func _attach_launch_flares(e: Dictionary) -> void:
	if e["flare_root"] != null:
		return
	var vd: Node3D = e["model"]
	if not is_instance_valid(vd):
		return
	if _plume_shader == null:
		_plume_shader = Shader.new()
		_plume_shader.code = THRUSTER_PLUME_SHADER

	var sid := str(e["ship_id"])
	var col := Color(0.76, 0.22, 1.0)
	if sid == "vulture_tpm":
		col = Color(1.0, 0.56, 0.18)
	elif sid == "hyena":
		col = Color(0.68, 0.18, 1.0)
	var ext: float = float(e["scale_ext"])

	var froot := Node3D.new()
	froot.name = "VultureLaunchFlares"
	vd.add_child(froot)

	var mats: Array = []
	for sx in [-1.0, 1.0]:
		var mat := ShaderMaterial.new()
		mat.shader = _plume_shader
		mat.set_shader_parameter("flare_col", col)
		mat.set_shader_parameter("intensity", 5.8)
		mats.append(mat)

		var cone := MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = ext * 0.012
		cm.bottom_radius = ext * 0.058
		cm.height = ext * 0.64
		cm.radial_segments = 10
		cone.mesh = cm
		cone.material_override = mat
		cone.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cone.position = Vector3(float(sx) * ext * 0.145, ext * 0.005, ext * 0.56)
		cone.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		froot.add_child(cone)

		var core := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = ext * 0.052
		sm.height = ext * 0.104
		sm.radial_segments = 10
		sm.rings = 6
		var cmat := StandardMaterial3D.new()
		cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		cmat.albedo_color = col.lerp(Color.WHITE, 0.55)
		cmat.emission_enabled = true
		cmat.emission = col
		cmat.emission_energy_multiplier = 6.2
		core.mesh = sm
		core.material_override = cmat
		core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		core.position = Vector3(float(sx) * ext * 0.145, ext * 0.005, ext * 0.27)
		froot.add_child(core)

	var glow_l := OmniLight3D.new()
	glow_l.light_color = col
	glow_l.light_energy = 8.5
	glow_l.omni_range = ext * 2.8
	glow_l.light_volumetric_fog_energy = 0.0
	glow_l.shadow_enabled = false
	glow_l.position = Vector3(0.0, 0.0, ext * 0.34)
	froot.add_child(glow_l)

	e["flare_root"] = froot
	e["flare_mats"] = mats

func _begin_takeoff(e: Dictionary) -> void:
	var holder: Node3D = e["holder"]
	if not is_instance_valid(holder):
		e["state"] = "done"
		return
	var g_xf := holder.global_transform
	var cur_p := holder.get_parent()
	if _battle_root != null and is_instance_valid(_battle_root) and cur_p != _battle_root:
		if cur_p != null:
			cur_p.remove_child(holder)
		_battle_root.add_child(holder)
		holder.global_transform = g_xf

	var up_w := g_xf.basis.y.normalized()
	var fwd_w := (-g_xf.basis.z).normalized()
	if up_w.length_squared() < 0.01:
		up_w = Vector3.UP
	if fwd_w.length_squared() < 0.01:
		fwd_w = Vector3.FORWARD
	e["launch_up"] = up_w
	e["launch_fwd"] = fwd_w
	e["launch_dir"] = (up_w * 0.72 + fwd_w * 0.68).normalized()
	e["state"] = "takeoff"

	_attach_launch_flares(e)
	if _sfx_cd <= 0.0:
		_sfx_cd = 0.32
		FlightAudio.play_sfx("sfoils", -12.0)

func _handover_to_live_ai(e: Dictionary, engaged_combat: bool) -> void:
	var holder: Node3D = e["holder"]
	if not is_instance_valid(holder):
		e["state"] = "done"
		return
	var g_pos := holder.global_position
	var g_dir: Vector3 = (e["launch_dir"] as Vector3).normalized()
	if g_dir.length_squared() < 0.01:
		g_dir = (-holder.global_transform.basis.z).normalized()

	if _launched_ai_count < MAX_SCRAMBLED_AI and _battle_root != null and is_instance_valid(_battle_root):
		var ai := AiSquadronShip.new()
		_battle_root.add_child(ai)
		var sid := str(e["ship_id"])
		ai.callsign = ("Hyena-%02d" if sid == "hyena" else "Vulture-%02d") % (_launched_ai_count + 1)
		ai.neutral_observer = SquadronState.explorer_mode and not engaged_combat
		ai._player_target = _player_ref
		ai.set_floor_limit(_floor_y)
		ai.set_crash_fx(_crash_fx, _in_space, _floor_y, _is_water)
		var ctr := _player_ref.global_position if (_player_ref != null and is_instance_valid(_player_ref)) else g_pos
		ai.setup(sid, "empire", ctr, 320.0, _rng.randf_range(0.0, TAU), _vfx)
		ai.set_enemy_pool(_enemy_pool_for_cis)
		if _on_ai_destroyed.is_valid():
			ai.destroyed.connect(_on_ai_destroyed)
		var ref_up := Vector3.UP if absf(g_dir.y) < 0.94 else Vector3.RIGHT
		ai.look_at_from_position(g_pos, g_pos + g_dir * 60.0, ref_up)
		ai._last_pos = g_pos
		ai.velocity_world = g_dir * 148.0
		_ai_ships.append(ai)
		_enemy_units.append(ai)
		_radar_contacts.append({"node": ai, "team": _cis_radar_team})
		_launched_ai_count += 1
		holder.queue_free()
		e["state"] = "launched_ai"
	else:
		e["state"] = "flyby"
		e["flyby_t"] = 0.0
		e["flyby_fire_cd"] = 0.35

func _parent_hull_alive(parent_hull: Node3D) -> bool:
	if parent_hull == null or not is_instance_valid(parent_hull):
		return false
	var check_n: Node = parent_hull
	for _depth in range(2):
		if check_n == null:
			break
		if check_n.get("alive") != null and not bool(check_n.get("alive")):
			return false
		if check_n.get("_dying") != null and bool(check_n.get("_dying")):
			return false
		check_n = check_n.get_parent()
	return true

func _step_entry(e: Dictionary, dt: float, player_pos: Vector3, engaged_combat: bool) -> void:
	var st := str(e["state"])
	if st == "launched_ai" or st == "done":
		return
	var holder: Node3D = e["holder"]
	if not is_instance_valid(holder):
		e["state"] = "done"
		return
	var vd: Node3D = e["model"]
	var anim: VultureAnimator = e["anim"]
	var ph: float = float(e["phase"])

	if st == "idle":
		var dist := holder.global_position.distance_to(player_pos)
		var p_amp: float = float(e["patrol_amp"])
		if dist < MOBILE_ANIM_CULL_DIST:
			if anim != null and anim.is_valid():
				anim.apply_pose(1.0, _anim_t + ph, 2.4 if p_amp > 0.01 else 0.0)
			if p_amp > 0.01 and is_instance_valid(vd):
				vd.position.z = sin((_anim_t + ph) * 0.55) * p_amp
		var trig_d: float = float(e["trigger_dist"])
		var req_sh: bool = bool(e["requires_shields_down"])
		if dist < trig_d and (not req_sh or _lucrehulk_shields_down) and _parent_hull_alive(e["parent_hull"]):
			e["state"] = "alert"
			e["state_t"] = -_rng.randf_range(0.06, 0.42)
		return

	if st == "alert":
		var t_a: float = float(e["state_t"]) + dt
		e["state_t"] = t_a
		if t_a < 0.0:
			if anim != null and anim.is_valid():
				anim.apply_pose(1.0, _anim_t + ph, 0.0)
			return
		var u_a := clampf(t_a / ALERT_DURATION, 0.0, 1.0)
		var loc_p := holder.global_transform.affine_inverse() * player_pos
		# Model sits at rot_y=180 (-Z forward in holder space), so raw VultureHead yaw aligns with atan2(-loc_p.x, -loc_p.z).
		var aim_yaw := rad_to_deg(atan2(-loc_p.x, maxf(0.25, -loc_p.z)))
		if anim != null and anim.is_valid():
			anim.set_alert_glow(clampf(u_a * 1.4, 0.35, 1.0))
			anim.apply_pose(1.0, _anim_t + ph, 0.0, aim_yaw)
		if is_instance_valid(vd):
			vd.position.y = float(e["base_model_y"]) - sin(u_a * PI) * 0.55
		if t_a >= ALERT_DURATION:
			_begin_takeoff(e)
		return

	if st == "takeoff":
		var t_k: float = float(e["state_t"]) + dt
		e["state_t"] = t_k
		var elapsed := maxf(0.0, t_k - ALERT_DURATION)
		var u_take := clampf(elapsed / (TAKEOFF_END - ALERT_DURATION), 0.0, 1.0)
		var morph_b := clampf(1.0 - elapsed / MORPH_DURATION, 0.0, 1.0)

		if anim != null and anim.is_valid():
			anim.set_alert_glow(1.0)
			anim.apply_pose(morph_b, _anim_t + ph, 0.0, 0.0)
		if is_instance_valid(vd):
			vd.position.y = lerpf(0.0, float(e["base_model_y"]), morph_b)
			vd.position.z = lerpf(0.0, vd.position.z, morph_b)

		var cur_pos := holder.global_position
		var up_w: Vector3 = e["launch_up"]
		var fwd_w: Vector3 = e["launch_fwd"]
		var to_p := player_pos - cur_pos
		var intercept_dir := to_p.normalized() if to_p.length_squared() > 25.0 else fwd_w
		# Early phase leaps upward along hull normal so feet clear armor/hangar deck cleanly,
		# then pitches aggressively into player intercept vector.
		var leap_dir := (up_w * 0.78 + fwd_w * 0.62).normalized()
		var target_dir := leap_dir.slerp(intercept_dir, clampf(u_take * 1.15, 0.0, 1.0)).normalized()
		var cur_dir: Vector3 = (e["launch_dir"] as Vector3).slerp(target_dir, clampf(dt * 4.8, 0.0, 1.0)).normalized()
		e["launch_dir"] = cur_dir

		var spd := lerpf(24.0, 148.0, u_take * u_take)
		var nxt_pos := cur_pos + cur_dir * spd * dt
		var ref_up := up_w if absf(cur_dir.dot(up_w)) < 0.92 else (Vector3.UP if absf(cur_dir.y) < 0.92 else Vector3.RIGHT)
		holder.look_at_from_position(nxt_pos, nxt_pos + cur_dir * 40.0, ref_up)
		holder.rotate_object_local(Vector3.BACK, sin(u_take * PI) * 0.28 * (1.0 if fmod(ph, 2.0) < 1.0 else -1.0))

		if t_k >= TAKEOFF_END:
			_handover_to_live_ai(e, engaged_combat)
		return

	if st == "flyby":
		var ft: float = float(e["flyby_t"]) + dt
		e["flyby_t"] = ft
		var cur_pos := holder.global_position
		var cur_dir: Vector3 = (e["launch_dir"] as Vector3).normalized()
		var to_p := player_pos - cur_pos
		var want_dir := cur_dir
		if ft < 3.6 and to_p.length_squared() > 1600.0:
			want_dir = to_p.normalized()
		else:
			var side_sign := 1.0 if fmod(ph, 2.0) < 1.0 else -1.0
			want_dir = (cur_dir + Vector3(side_sign * 0.45, 0.35, 0.0)).normalized()
		cur_dir = cur_dir.slerp(want_dir, clampf(dt * 1.45, 0.0, 1.0)).normalized()
		e["launch_dir"] = cur_dir
		var nxt_pos := cur_pos + cur_dir * 158.0 * dt
		var ref_up := Vector3.UP if absf(cur_dir.y) < 0.94 else Vector3.RIGHT
		holder.look_at_from_position(nxt_pos, nxt_pos + cur_dir * 40.0, ref_up)
		holder.rotate_object_local(Vector3.BACK, 0.36 * (1.0 if fmod(ph, 2.0) < 1.0 else -1.0))

		var fire_cd: float = float(e["flyby_fire_cd"]) - dt
		e["flyby_fire_cd"] = fire_cd
		if fire_cd <= 0.0 and ft < 4.2 and _vfx != null and not (SquadronState.explorer_mode and not engaged_combat):
			if to_p.length() < 680.0 and cur_dir.dot(to_p.normalized()) > 0.72:
				e["flyby_fire_cd"] = 0.75
				var bolt_d := (to_p.normalized() + Vector3(_rng.randf_range(-0.04, 0.04), _rng.randf_range(-0.03, 0.03), _rng.randf_range(-0.04, 0.04))).normalized()
				_vfx.fire_bolt(nxt_pos + cur_dir * 6.0, bolt_d, 600.0, Color(1.0, 0.20, 0.14), 1.0, 1.0, "empire", 6.0, false)
		if ft >= FLYBY_DURATION:
			holder.queue_free()
			e["state"] = "done"

func update(delta: float, player_pos: Vector3, engaged_combat: bool) -> void:
	var dt := minf(delta, 0.05)
	_anim_t += dt
	if _sfx_cd > 0.0:
		_sfx_cd -= dt
	for e in _entries:
		_step_entry(e, dt, player_pos, engaged_combat)
