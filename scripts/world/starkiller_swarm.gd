class_name StarkillerSwarm
extends Node3D

# Starkiller Base Ambient Battlefield Choreography Director (Episode VII)
# Strictly 7-bit ASCII. Uses ResourceLoader.exists for all res:// asset checks.
# Zero bare autoload globals. Zero screen-space buffer reads. Zero trick-name overlays.
#
# Formations:
#   Desktop: 18 real fo_tie GLB flyers (8 Rally Overflight + 5 Hangar Launch + 5 Oscillator CAP)
#   Mobile:   8 real fo_tie GLB flyers (4 Rally Overflight + 2 Hangar Launch + 2 Oscillator CAP)
# Live AA & Dogfight Choreography:
#   Emerald First Order AA turbolaser salvos + high-altitude flak airbursts from Rally piers,
#   Trench Wall parapets, Hangar Bunker, and Oscillator flank batteries, plus distant
#   crimson/emerald Resistance vs First Order dogfight tracer exchanges over Collector Pit & Chasm.

const FO_TIE_GLB := "res://assets/og/fo_tie.glb"
const FO_TIE_SF_GLB := "res://assets/og/fo_tie_sf.glb"
const FO_TIE_ROT_Y_DEG := 180.0
const FO_TIE_EXTENT := 9.2

const DESKTOP_RALLY_COUNT := 8
const DESKTOP_HANGAR_COUNT := 5
const DESKTOP_CAP_COUNT := 5

const MOBILE_RALLY_COUNT := 4
const MOBILE_HANGAR_COUNT := 2
const MOBILE_CAP_COUNT := 2

const COL_FO_GREEN := Color(0.24, 1.00, 0.34)
const COL_RES_RED := Color(1.00, 0.22, 0.16)
const COL_FLAK_AMBER := Color(1.00, 0.62, 0.22)
const COL_FLAK_GREEN := Color(0.32, 1.00, 0.42)
const COL_ION_RED := Color(1.00, 0.30, 0.22)

const FORMATION_RALLY := 0
const FORMATION_HANGAR := 1
const FORMATION_CAP := 2

const ION_DOT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform vec3 glow_col : source_color = vec3(1.0, 0.30, 0.22);
uniform float gain = 5.4;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 2.6);
	float hot = pow(ndv, 6.0);
	vec3 col = mix(glow_col, vec3(1.0, 0.94, 0.88), clamp(hot * 0.85, 0.0, 0.92));
	ALBEDO = col * core * gain;
	ALPHA = clamp(core, 0.0, 1.0);
}
"""

const ION_WAKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glow_col : source_color = vec3(1.0, 0.28, 0.20);
uniform float gain = 2.6;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fade = pow(along, 2.2) * pow(ndv, 1.35);
	if (fade < 0.005) {
		discard;
	}
	vec3 col = mix(glow_col, vec3(1.0, 0.88, 0.78), along * 0.35);
	ALBEDO = col * fade * gain;
	ALPHA = clamp(fade * 0.78, 0.0, 0.85);
}
"""

var _surface_root: Node3D = null
var _container: Node3D = null
var _vfx: SpaceVFX = null
var _is_mobile: bool = false
var _initialized: bool = false
var _elapsed: float = 0.0

var _rally_pos: Vector3 = Vector3.ZERO
var _hangar_pos: Vector3 = Vector3.ZERO
var _osc_pos: Vector3 = Vector3.ZERO
var _pit_pos: Vector3 = Vector3.ZERO

var _trench_north: Vector3 = Vector3(0.0, 0.0, -1.0)
var _trench_right: Vector3 = Vector3(1.0, 0.0, 0.0)
var _chasm_fwd: Vector3 = Vector3(0.45, 0.0, -0.89)
var _chasm_right: Vector3 = Vector3(0.89, 0.0, 0.45)
var _hangar_out: Vector3 = Vector3(-1.0, 0.0, 0.0)

var _ties: Array[Dictionary] = []
var _aa_batteries: Array[Dictionary] = []
var _queued_bolts: Array[Dictionary] = []
var _queued_flaks: Array[Dictionary] = []

var _aa_cd: float = 0.65
var _aa_idx: int = 0
var _dogfight_cd: float = 1.15
var _dogfight_zone_idx: int = 0

var _rng: RandomNumberGenerator = RandomNumberGenerator.new()

var _cached_tie_scene: PackedScene = null
var _ion_dot_mesh: SphereMesh = null
var _ion_dot_mat: ShaderMaterial = null
var _ion_wake_mesh: CylinderMesh = null
var _ion_wake_mat: ShaderMaterial = null


func setup(
	surface_root: Node3D,
	rally_pos: Vector3,
	hangar_pos: Vector3,
	osc_pos: Vector3,
	pit_pos: Vector3,
	vfx: SpaceVFX
) -> void:
	_clear_previous()

	_surface_root = surface_root
	_rally_pos = rally_pos
	_hangar_pos = hangar_pos
	_osc_pos = osc_pos
	_pit_pos = pit_pos
	_vfx = vfx
	_elapsed = 0.0
	_rng.seed = 20151218
	_is_mobile = _detect_mobile_mode()

	_compute_battlefield_axes()
	_ensure_shared_ion_resources()

	_container = Node3D.new()
	_container.name = "StarkillerSwarmContainer"
	if _surface_root != null and is_instance_valid(_surface_root):
		_surface_root.add_child(_container)
	else:
		add_child(_container)

	_build_rally_overflight_squadron()
	_build_hangar_launch_stream()
	_build_oscillator_cap_patrol()
	_build_aa_batteries()

	_aa_cd = 0.45 if not _is_mobile else 1.25
	_dogfight_cd = 0.95 if not _is_mobile else 2.20
	_aa_idx = 0
	_dogfight_zone_idx = 0

	# Place all formations at their true banked flight poses on frame 0
	_step_ties(0.0, 0.14, true)
	_initialized = true


func update_swarm(dt: float, drain_t: float) -> void:
	if not _initialized or dt <= 0.0:
		return
	var step_dt: float = minf(dt, 0.10)
	var d_t: float = clampf(drain_t, 0.0, 1.0)
	_elapsed += step_dt

	_step_ties(step_dt, d_t, false)
	_step_queued_bolts(step_dt)
	_step_queued_flaks(step_dt)
	_step_aa_choreography(step_dt, d_t)
	_step_distant_dogfights(step_dt, d_t)


func get_tie_count() -> int:
	return _ties.size()


func is_mobile_mode() -> bool:
	return _is_mobile


func _clear_previous() -> void:
	if _container != null and is_instance_valid(_container):
		_container.queue_free()
	_container = null
	_ties.clear()
	_aa_batteries.clear()
	_queued_bolts.clear()
	_queued_flaks.clear()
	_initialized = false


func _get_autoload_safe(autoload_name: String) -> Node:
	var root_path: String = "/root/" + autoload_name
	if _surface_root != null and is_instance_valid(_surface_root) and _surface_root.is_inside_tree():
		var n1: Node = _surface_root.get_node_or_null(root_path)
		if n1 != null:
			return n1
	if is_inside_tree():
		var n2: Node = get_node_or_null(root_path)
		if n2 != null:
			return n2
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var st_root: Window = (ml as SceneTree).root
		if st_root != null:
			return st_root.get_node_or_null(autoload_name)
	return null


func _detect_mobile_mode() -> bool:
	var cfx: Node = _get_autoload_safe("CinemaFX")
	if cfx != null and cfx.has_method("is_mobile_gfx"):
		return bool(cfx.call("is_mobile_gfx"))
	var ss: Node = _get_autoload_safe("SquadronState")
	if ss != null and ss.has_method("is_mobile_mode"):
		return bool(ss.call("is_mobile_mode"))
	return OS.has_feature("mobile") or OS.has_feature("android") or OS.has_feature("ios")


func _compute_battlefield_axes() -> void:
	# Trench north runs along equatorial trench from Oscillator toward Collector Pit
	var tn := Vector3(_pit_pos.x - _osc_pos.x, 0.0, _pit_pos.z - _osc_pos.z)
	if tn.length_squared() > 16.0:
		_trench_north = tn.normalized()
	else:
		_trench_north = Vector3(0.0, 0.0, -1.0)
	_trench_right = _trench_north.cross(Vector3.UP).normalized()

	# Rally overflight sweeps out off the cantilevered piers across the snowy basalt chasm
	var rc := Vector3(_osc_pos.x - _rally_pos.x, 0.0, _osc_pos.z - _rally_pos.z)
	if rc.length_squared() > 25.0:
		_chasm_fwd = rc.normalized()
	else:
		_chasm_fwd = Vector3(0.45, 0.0, -0.89).normalized()
	_chasm_right = _chasm_fwd.cross(Vector3.UP).normalized()

	# Hangar launch mouth faces out of East Cliff Hangar toward the trench centerline
	var to_axis := Vector3(_osc_pos.x - _hangar_pos.x, 0.0, _osc_pos.z - _hangar_pos.z)
	var perp := to_axis - _trench_north * to_axis.dot(_trench_north)
	if perp.length_squared() > 16.0:
		_hangar_out = perp.normalized()
	else:
		_hangar_out = Vector3(-1.0, 0.0, 0.0)


func _ensure_shared_ion_resources() -> void:
	if _ion_dot_mesh == null:
		_ion_dot_mesh = SphereMesh.new()
		_ion_dot_mesh.radius = FO_TIE_EXTENT * 0.022
		_ion_dot_mesh.height = _ion_dot_mesh.radius * 2.0
		_ion_dot_mesh.radial_segments = 10
		_ion_dot_mesh.rings = 6

	if _ion_dot_mat == null:
		var dot_sh := Shader.new()
		dot_sh.code = ION_DOT_SHADER
		_ion_dot_mat = ShaderMaterial.new()
		_ion_dot_mat.shader = dot_sh
		_ion_dot_mat.set_shader_parameter("glow_col", COL_ION_RED)
		_ion_dot_mat.set_shader_parameter("gain", 5.6)

	if _ion_wake_mesh == null:
		_ion_wake_mesh = CylinderMesh.new()
		_ion_wake_mesh.top_radius = FO_TIE_EXTENT * 0.004
		_ion_wake_mesh.bottom_radius = FO_TIE_EXTENT * 0.024
		_ion_wake_mesh.height = FO_TIE_EXTENT * 0.42
		_ion_wake_mesh.radial_segments = 8
		_ion_wake_mesh.rings = 1
		_ion_wake_mesh.cap_top = false
		_ion_wake_mesh.cap_bottom = false

	if _ion_wake_mat == null:
		var wake_sh := Shader.new()
		wake_sh.code = ION_WAKE_SHADER
		_ion_wake_mat = ShaderMaterial.new()
		_ion_wake_mat.shader = wake_sh
		_ion_wake_mat.set_shader_parameter("glow_col", COL_ION_RED)
		_ion_wake_mat.set_shader_parameter("gain", 2.4)


func _resolve_tie_glb_path() -> String:
	if ResourceLoader.exists(FO_TIE_GLB):
		return FO_TIE_GLB
	if ResourceLoader.exists(FO_TIE_SF_GLB):
		return FO_TIE_SF_GLB
	return ""


func _instantiate_fo_tie(tie_name: String) -> Node3D:
	var glb_path: String = _resolve_tie_glb_path()
	if glb_path.is_empty():
		return null

	var tie_root: Node3D = null
	var sc: Node = _get_autoload_safe("ShipCatalog")
	if sc != null and sc.has_method("instantiate_glb"):
		var spec: Dictionary = {"pbr_profile": "anodized"}
		tie_root = sc.call("instantiate_glb", glb_path, FO_TIE_EXTENT, FO_TIE_ROT_Y_DEG, false, spec, true) as Node3D

	if tie_root == null:
		if _cached_tie_scene == null:
			var loaded: Resource = ResourceLoader.load(glb_path)
			if loaded is PackedScene:
				_cached_tie_scene = loaded as PackedScene
		if _cached_tie_scene == null:
			return null
		var model: Node3D = _cached_tie_scene.instantiate() as Node3D
		if model == null:
			return null
		tie_root = Node3D.new()
		tie_root.add_child(model)
		model.rotation_degrees.y += FO_TIE_ROT_Y_DEG
		var box: AABB = _calc_local_aabb(tie_root)
		var max_d: float = maxf(0.001, maxf(box.size.x, maxf(box.size.y, box.size.z)))
		model.scale *= FO_TIE_EXTENT / max_d
		box = _calc_local_aabb(tie_root)
		if box.size.length_squared() > 0.0001:
			model.position -= box.get_center()

	tie_root.name = tie_name
	_disable_shadows_rec(tie_root)
	_attach_twin_ion_thrusters(tie_root)
	if _container != null and is_instance_valid(_container):
		_container.add_child(tie_root)
	return tie_root


func _attach_twin_ion_thrusters(tie_root: Node3D) -> void:
	# Exact fo_tie twin ion nozzle coordinates from ShipCatalog: (+-0.038, 0.0, +0.160) * extent
	var eng_x: float = 0.038 * FO_TIE_EXTENT
	var eng_z: float = 0.166 * FO_TIE_EXTENT
	for side_sign in [-1.0, 1.0]:
		var dot_mi := MeshInstance3D.new()
		dot_mi.mesh = _ion_dot_mesh
		dot_mi.material_override = _ion_dot_mat
		dot_mi.position = Vector3(side_sign * eng_x, 0.0, eng_z)
		dot_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		tie_root.add_child(dot_mi)

		if not _is_mobile:
			var wake_mi := MeshInstance3D.new()
			wake_mi.mesh = _ion_wake_mesh
			wake_mi.material_override = _ion_wake_mat
			wake_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
			wake_mi.position = Vector3(side_sign * eng_x, 0.0, eng_z + FO_TIE_EXTENT * 0.21)
			wake_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			tie_root.add_child(wake_mi)


func _build_rally_overflight_squadron() -> void:
	# Iconic 33823.webp staggered echelon waves sweeping right across the First Order Rally Platform
	# and banking steeply out across the snowy dark basalt chasm!
	var desktop_slots: Array[Dictionary] = [
		# Wave A: 4-ship tight staggered echelon roaring across the Rally Platform piers
		{"u": 0.020, "side": -52.0, "alt": -8.0,  "rx": 310.0, "rz": 390.0, "spd": 0.056, "flair":  0.14},
		{"u": 0.002, "side": -14.0, "alt":  8.0,  "rx": 318.0, "rz": 396.0, "spd": 0.056, "flair":  0.10},
		{"u": 0.983, "side":  26.0, "alt": 24.0,  "rx": 326.0, "rz": 402.0, "spd": 0.056, "flair":  0.16},
		{"u": 0.964, "side":  68.0, "alt": 42.0,  "rx": 334.0, "rz": 408.0, "spd": 0.056, "flair":  0.12},
		# Wave B: 4-ship staggered echelon sweeping the chasm & climbing for the next rally pass
		{"u": 0.515, "side": -44.0, "alt":  2.0,  "rx": 286.0, "rz": 368.0, "spd": 0.056, "flair":  0.16},
		{"u": 0.497, "side":  -6.0, "alt": 18.0,  "rx": 294.0, "rz": 374.0, "spd": 0.056, "flair":  0.12},
		{"u": 0.478, "side":  34.0, "alt": 34.0,  "rx": 302.0, "rz": 380.0, "spd": 0.056, "flair":  0.18},
		{"u": 0.459, "side":  74.0, "alt": 50.0,  "rx": 310.0, "rz": 386.0, "spd": 0.056, "flair":  0.14},
	]
	var mobile_indices: Array[int] = [0, 1, 2, 5]
	var target_n: int = MOBILE_RALLY_COUNT if _is_mobile else DESKTOP_RALLY_COUNT

	for i in range(target_n):
		var slot: Dictionary = desktop_slots[mobile_indices[i]] if _is_mobile else desktop_slots[i]
		var tie_n: Node3D = _instantiate_fo_tie("RallyTIE_%d" % i)
		if tie_n == null:
			continue
		_ties.append({
			"node": tie_n,
			"form": FORMATION_RALLY,
			"u": float(slot["u"]),
			"spd": float(slot["spd"]),
			"side_off": float(slot["side"]),
			"alt_off": float(slot["alt"]),
			"alt_base": 128.0,
			"alt_amp": 78.0,
			"rx": float(slot["rx"]),
			"rz": float(slot["rz"]),
			"flair": float(slot["flair"]),
			"wobble_ph": float(i) * 1.47,
			"bank": 0.0,
		})


func _build_hangar_launch_stream() -> void:
	# Continuous scramble stream emerging from East Cliff Hangar Bunker bays, climbing into the
	# snowy overcast sky, and banking north along the equatorial trench.
	var target_n: int = MOBILE_HANGAR_COUNT if _is_mobile else DESKTOP_HANGAR_COUNT
	var bay_offsets: Array[float] = [-30.0, -14.0, 2.0, 18.0, 34.0]
	var bay_alts: Array[float] = [8.0, 14.0, 10.0, 16.0, 12.0]

	for i in range(target_n):
		var tie_n: Node3D = _instantiate_fo_tie("HangarScrambleTIE_%d" % i)
		if tie_n == null:
			continue
		var bay_idx: int = (i * 2) % bay_offsets.size() if _is_mobile else (i % bay_offsets.size())
		var bay_off: float = bay_offsets[bay_idx]
		var bay_y: float = bay_alts[bay_idx]
		var spread_out: float = float(i % 3 - 1) * 24.0

		var pts: Array[Vector3] = [
			_hangar_pos - _hangar_out * 24.0 + _trench_north * bay_off + Vector3(0.0, bay_y, 0.0),
			_hangar_pos + _hangar_out * 112.0 + _trench_north * (bay_off + 24.0) + Vector3(0.0, bay_y + 18.0, 0.0),
			_hangar_pos + _hangar_out * (232.0 + spread_out) + _trench_north * (195.0 + bay_off * 0.7) + Vector3(0.0, bay_y + 88.0, 0.0),
			_hangar_pos + _hangar_out * (252.0 + spread_out) + _trench_north * 560.0 + Vector3(0.0, bay_y + 178.0, 0.0),
			_hangar_pos + _hangar_out * (175.0 + spread_out * 0.6) + _trench_north * 1060.0 + Vector3(0.0, bay_y + 268.0, 0.0),
			_hangar_pos + _hangar_out * (72.0 + spread_out * 0.4) + _trench_north * 1580.0 + Vector3(0.0, bay_y + 375.0, 0.0),
		]
		var start_u: float = fposmod(float(i) / float(maxi(1, target_n)) + 0.08, 1.0)
		_ties.append({
			"node": tie_n,
			"form": FORMATION_HANGAR,
			"u": start_u,
			"spd": 0.062 + float(i % 2) * 0.004,
			"pts": pts,
			"wobble_ph": float(i) * 1.91 + 0.6,
			"bank": 0.0,
		})


func _build_oscillator_cap_patrol() -> void:
	# Tight perimeter figure-8 CAP orbits around the Thermal Oscillator, dynamically threading
	# under and over the Trench Gantry Bridges!
	var desktop_slots: Array[Dictionary] = [
		# Inner CAP flight (3 TIEs): crosses high over Oscillator core, dives low under Gantry Bridges!
		{"u": 0.00, "dir":  1.0, "ax": 258.0, "az": 445.0, "alt_base": 128.0, "alt_amp": 54.0, "alt_off":  0.0, "spd": 0.043},
		{"u": 0.03, "dir":  1.0, "ax": 274.0, "az": 462.0, "alt_base": 128.0, "alt_amp": 54.0, "alt_off": 14.0, "spd": 0.043},
		{"u": 0.50, "dir":  1.0, "ax": 266.0, "az": 452.0, "alt_base": 132.0, "alt_amp": 52.0, "alt_off":  8.0, "spd": 0.043},
		# Overwatch CAP pair (2 TIEs): counter-rotating high figure-8 weaving over Gantry Bridges!
		{"u": 0.25, "dir": -1.0, "ax": 308.0, "az": 515.0, "alt_base": 172.0, "alt_amp": 48.0, "alt_off":  6.0, "spd": 0.039},
		{"u": 0.75, "dir": -1.0, "ax": 322.0, "az": 528.0, "alt_base": 176.0, "alt_amp": 46.0, "alt_off": 18.0, "spd": 0.039},
	]
	var mobile_indices: Array[int] = [0, 3]
	var target_n: int = MOBILE_CAP_COUNT if _is_mobile else DESKTOP_CAP_COUNT

	for i in range(target_n):
		var slot: Dictionary = desktop_slots[mobile_indices[i]] if _is_mobile else desktop_slots[i]
		var tie_n: Node3D = _instantiate_fo_tie("OscillatorCAP_TIE_%d" % i)
		if tie_n == null:
			continue
		_ties.append({
			"node": tie_n,
			"form": FORMATION_CAP,
			"u": float(slot["u"]),
			"dir_sign": float(slot["dir"]),
			"ax": float(slot["ax"]),
			"az": float(slot["az"]),
			"alt_base": float(slot["alt_base"]),
			"alt_amp": float(slot["alt_amp"]),
			"alt_off": float(slot["alt_off"]),
			"spd": float(slot["spd"]),
			"wobble_ph": float(i) * 2.13 + 0.3,
			"bank": 0.0,
		})


func _build_aa_batteries() -> void:
	_aa_batteries.clear()
	# Rally Platform piers (3 batteries)
	_aa_batteries.append({"pos": _rally_pos + _chasm_fwd * 58.0 - _chasm_right * 68.0 + Vector3(0.0, 18.0, 0.0), "aim": (_chasm_fwd * 0.55 - _chasm_right * 0.25 + Vector3(0.0, 0.80, 0.0)).normalized()})
	_aa_batteries.append({"pos": _rally_pos + _chasm_fwd * 72.0 + Vector3(0.0, 20.0, 0.0), "aim": (_chasm_fwd * 0.50 + Vector3(0.0, 0.86, 0.0)).normalized()})
	_aa_batteries.append({"pos": _rally_pos + _chasm_fwd * 58.0 + _chasm_right * 68.0 + Vector3(0.0, 18.0, 0.0), "aim": (_chasm_fwd * 0.55 + _chasm_right * 0.25 + Vector3(0.0, 0.80, 0.0)).normalized()})

	# Trench Wall parapets (4 batteries)
	_aa_batteries.append({"pos": _osc_pos - _trench_north * 310.0 - _trench_right * 205.0 + Vector3(0.0, 96.0, 0.0), "aim": (_trench_right * 0.36 + _trench_north * 0.18 + Vector3(0.0, 0.91, 0.0)).normalized()})
	_aa_batteries.append({"pos": _osc_pos - _trench_north * 280.0 + _trench_right * 205.0 + Vector3(0.0, 96.0, 0.0), "aim": (-_trench_right * 0.36 + _trench_north * 0.18 + Vector3(0.0, 0.91, 0.0)).normalized()})
	_aa_batteries.append({"pos": _osc_pos + _trench_north * 290.0 - _trench_right * 205.0 + Vector3(0.0, 98.0, 0.0), "aim": (_trench_right * 0.32 - _trench_north * 0.16 + Vector3(0.0, 0.93, 0.0)).normalized()})
	_aa_batteries.append({"pos": _osc_pos + _trench_north * 320.0 + _trench_right * 205.0 + Vector3(0.0, 98.0, 0.0), "aim": (-_trench_right * 0.32 - _trench_north * 0.16 + Vector3(0.0, 0.93, 0.0)).normalized()})

	# East Cliff Hangar Bunker roof flank batteries (2 batteries)
	_aa_batteries.append({"pos": _hangar_pos + _trench_north * 48.0 + _hangar_out * 18.0 + Vector3(0.0, 44.0, 0.0), "aim": (_hangar_out * 0.45 + _trench_north * 0.22 + Vector3(0.0, 0.86, 0.0)).normalized()})
	_aa_batteries.append({"pos": _hangar_pos - _trench_north * 48.0 + _hangar_out * 18.0 + Vector3(0.0, 44.0, 0.0), "aim": (_hangar_out * 0.45 - _trench_north * 0.22 + Vector3(0.0, 0.86, 0.0)).normalized()})

	# Thermal Oscillator flank & dorsal batteries (3 batteries)
	_aa_batteries.append({"pos": _osc_pos - _trench_right * 218.0 + Vector3(0.0, 118.0, 0.0), "aim": (-_trench_right * 0.28 + _trench_north * 0.12 + Vector3(0.0, 0.95, 0.0)).normalized()})
	_aa_batteries.append({"pos": _osc_pos + _trench_right * 218.0 + Vector3(0.0, 118.0, 0.0), "aim": (_trench_right * 0.28 + _trench_north * 0.12 + Vector3(0.0, 0.95, 0.0)).normalized()})
	_aa_batteries.append({"pos": _osc_pos + _trench_north * 52.0 + Vector3(0.0, 128.0, 0.0), "aim": (_trench_north * 0.32 + Vector3(0.0, 0.94, 0.0)).normalized()})


func _eval_catmull_rom(pts: Array[Vector3], s_in: float) -> Vector3:
	var n: int = pts.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1:
		return pts[0]
	var s: float = clampf(s_in, 0.0, 1.0)
	var seg_f: float = s * float(n - 1)
	var idx: int = mini(int(floor(seg_f)), n - 2)
	var t: float = seg_f - float(idx)
	var t2: float = t * t
	var t3: float = t2 * t
	var p0: Vector3 = pts[maxi(idx - 1, 0)]
	var p1: Vector3 = pts[idx]
	var p2: Vector3 = pts[mini(idx + 1, n - 1)]
	var p3: Vector3 = pts[mini(idx + 2, n - 1)]
	return 0.5 * (
		(2.0 * p1)
		+ (-p0 + p2) * t
		+ (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
		+ (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)


func _eval_tie_pos(tie: Dictionary, u_in: float) -> Vector3:
	var form: int = int(tie["form"])
	var wph: float = float(tie["wobble_ph"])
	if form == FORMATION_RALLY:
		var u: float = fposmod(u_in, 1.0)
		var ang: float = u * TAU
		var rx: float = float(tie["rx"])
		var rz: float = float(tie["rz"])
		var fwd_d: float = rz * sin(ang) + (rz * 0.22) * sin(2.0 * ang) + 55.0
		var side_d: float = rx * (1.0 - cos(ang)) - 22.0 + float(tie["side_off"]) + sin(ang * 2.0 + wph) * 8.0
		var alt_d: float = float(tie["alt_base"]) - float(tie["alt_amp"]) * cos(ang) - 22.0 * sin(ang) + float(tie["alt_off"]) + cos(ang * 3.0 + wph) * 4.5
		return _rally_pos + _chasm_fwd * fwd_d + _chasm_right * side_d + Vector3(0.0, alt_d, 0.0)
	elif form == FORMATION_HANGAR:
		var s: float = clampf(u_in, 0.0, 1.0)
		# Smooth acceleration warp as TIE clears hangar bay and climbs into storm clouds
		var s_warp: float = s * (0.72 + 0.28 * s)
		var pts: Array[Vector3] = tie["pts"] as Array[Vector3]
		var base_p: Vector3 = _eval_catmull_rom(pts, s_warp)
		var sway_env: float = sin(s * PI)
		var sway: float = sin(s * TAU * 1.5 + wph) * 9.0 * sway_env
		return base_p + _hangar_out * sway
	else:
		var u: float = fposmod(u_in, 1.0)
		var ang: float = u * TAU * float(tie["dir_sign"])
		var x_loc: float = sin(2.0 * ang) * float(tie["ax"]) + sin(ang * 3.0 + wph) * 7.0
		var z_loc: float = sin(ang) * float(tie["az"])
		var y_loc: float = float(tie["alt_base"]) + float(tie["alt_amp"]) * cos(2.0 * ang) + float(tie["alt_off"]) + sin(ang * 2.0 + wph) * 4.0
		return _osc_pos + _trench_right * x_loc + _trench_north * z_loc + Vector3(0.0, y_loc, 0.0)


func _step_ties(dt: float, drain_t: float, snap_bank: bool) -> void:
	var spd_mul: float = lerpf(1.0, 1.24, drain_t)
	var eps: float = 0.0028

	for tie in _ties:
		var nd: Node3D = tie["node"] as Node3D
		if nd == null or not is_instance_valid(nd):
			continue
		var form: int = int(tie["form"])
		var omega: float = float(tie["spd"]) * spd_mul
		var prev_u: float = float(tie["u"])
		var next_u: float = prev_u + omega * dt
		var wrapped: bool = false
		if next_u >= 1.0:
			next_u = fposmod(next_u, 1.0)
			wrapped = true
		tie["u"] = next_u

		var p_curr: Vector3 = _eval_tie_pos(tie, next_u)
		var p_prev: Vector3
		var p_next: Vector3
		var vel: Vector3
		var acc: Vector3 = Vector3.ZERO
		var dt_eps: float = eps / maxf(omega, 0.0005)

		if form == FORMATION_HANGAR:
			if next_u <= eps:
				p_next = _eval_tie_pos(tie, next_u + eps)
				vel = (p_next - p_curr) / dt_eps
			elif next_u >= 1.0 - eps:
				p_prev = _eval_tie_pos(tie, next_u - eps)
				vel = (p_curr - p_prev) / dt_eps
			else:
				p_prev = _eval_tie_pos(tie, next_u - eps)
				p_next = _eval_tie_pos(tie, next_u + eps)
				vel = (p_next - p_prev) / (2.0 * dt_eps)
				acc = (p_next - 2.0 * p_curr + p_prev) / (dt_eps * dt_eps)
			# Smooth bay exit & storm-cloud fade scale
			var vis_sc: float = 1.0
			if next_u < 0.04:
				vis_sc = smoothstep(0.0, 0.04, next_u)
			elif next_u > 0.92:
				vis_sc = 1.0 - smoothstep(0.92, 1.0, next_u)
			nd.visible = vis_sc > 0.02
			if wrapped:
				tie["bank"] = 0.0
		else:
			p_prev = _eval_tie_pos(tie, next_u - eps)
			p_next = _eval_tie_pos(tie, next_u + eps)
			vel = (p_next - p_prev) / (2.0 * dt_eps)
			acc = (p_next - 2.0 * p_curr + p_prev) / (dt_eps * dt_eps)
			nd.visible = true

		var fwd: Vector3 = vel.normalized() if vel.length_squared() > 0.0001 else Vector3.FORWARD
		var ref_up: Vector3 = Vector3.UP if absf(fwd.y) < 0.96 else Vector3.RIGHT
		var level_right: Vector3 = fwd.cross(ref_up).normalized()
		var level_up: Vector3 = level_right.cross(fwd).normalized()

		# Analytical centripetal lateral acceleration -> realistic aerodynamic coordinated bank!
		var lat_acc: float = acc.dot(level_right)
		var g_ref: float = 34.0 if form == FORMATION_RALLY else (38.0 if form == FORMATION_CAP else 42.0)
		var target_bank: float = atan2(lat_acc, g_ref)
		if form == FORMATION_RALLY:
			# Subtle extra wing-dip flair over the Rally Platform piers just like 33823.webp
			var rally_pass_k: float = maxf(0.0, cos(next_u * TAU))
			target_bank += float(tie.get("flair", 0.12)) * rally_pass_k
		target_bank = clampf(target_bank, -deg_to_rad(66.0), deg_to_rad(66.0))

		var cur_bank: float = float(tie["bank"])
		if snap_bank or (form == FORMATION_HANGAR and wrapped):
			cur_bank = target_bank
		else:
			var damp: float = 1.0 - exp(-dt * 6.5)
			cur_bank = lerpf(cur_bank, target_bank, damp)
		tie["bank"] = cur_bank

		var cb: float = cos(cur_bank)
		var sb: float = sin(cur_bank)
		var banked_up: Vector3 = (level_up * cb + level_right * sb).normalized()
		var banked_right: Vector3 = fwd.cross(banked_up).normalized()
		var rot_basis := Basis(banked_right, banked_up, -fwd).orthonormalized()

		if form == FORMATION_HANGAR:
			var s_sc: float = 1.0
			if next_u < 0.04:
				s_sc = maxf(0.05, smoothstep(0.0, 0.04, next_u))
			elif next_u > 0.92:
				s_sc = maxf(0.05, 1.0 - smoothstep(0.92, 1.0, next_u))
			rot_basis = rot_basis.scaled(Vector3.ONE * s_sc)

		nd.transform = Transform3D(rot_basis, p_curr)


func _step_aa_choreography(dt: float, drain_t: float) -> void:
	if _vfx == null or not is_instance_valid(_vfx) or _aa_batteries.is_empty():
		return
	var tempo_mul: float = lerpf(1.0, 1.55, drain_t)
	_aa_cd -= dt * tempo_mul
	if _aa_cd > 0.0:
		return

	_aa_cd = _rng.randf_range(2.25, 3.45) if _is_mobile else _rng.randf_range(0.92, 1.62)
	var bat: Dictionary = _aa_batteries[_aa_idx % _aa_batteries.size()]
	_aa_idx += 1

	var origin: Vector3 = bat["pos"] as Vector3
	var base_aim: Vector3 = bat["aim"] as Vector3
	var spread_x: float = _rng.randf_range(-0.34, 0.34)
	var spread_z: float = _rng.randf_range(-0.34, 0.34)
	var dir: Vector3 = (base_aim + Vector3(spread_x, _rng.randf_range(-0.08, 0.16), spread_z)).normalized()
	if dir.y < 0.34:
		dir.y = 0.34
		dir = dir.normalized()

	var salvo_shots: int = 2 if _is_mobile else 3
	var bolt_spd: float = _rng.randf_range(940.0, 1180.0)
	var burst_dist: float = _rng.randf_range(440.0, 860.0)
	var max_q: int = 10 if _is_mobile else 28

	for si in range(salvo_shots):
		if _queued_bolts.size() >= max_q:
			break
		var jitter := Vector3(_rng.randf_range(-0.032, 0.032), _rng.randf_range(-0.024, 0.024), _rng.randf_range(-0.032, 0.032))
		var shot_dir: Vector3 = (dir + jitter).normalized()
		var barrel_off: Vector3 = _trench_right * (float(si % 2) * 5.0 - 2.5)
		var shot_orig: Vector3 = origin + barrel_off
		var shot_delay: float = float(si) * 0.11
		var spawn_flak: bool = (si == salvo_shots - 1) or (not _is_mobile and si == 0 and _rng.randf() < 0.45)
		var shot_dist: float = burst_dist + _rng.randf_range(-65.0, 95.0)
		_queued_bolts.append({
			"delay": shot_delay,
			"orig": shot_orig,
			"dir": shot_dir,
			"spd": bolt_spd,
			"col": COL_FO_GREEN,
			"len_mul": 1.65,
			"w_mul": 1.32,
			"fac": "empire",
			"flak": spawn_flak,
			"flak_pos": shot_orig + shot_dir * shot_dist,
			"flak_t": clampf(shot_dist / bolt_spd, 0.32, 1.05),
			"flak_scale": _rng.randf_range(1.25, 1.65) if _is_mobile else _rng.randf_range(1.65, 2.35),
			"flak_col": COL_FLAK_AMBER if (_rng.randf() < 0.65) else COL_FLAK_GREEN,
		})


func _step_distant_dogfights(dt: float, drain_t: float) -> void:
	if _vfx == null or not is_instance_valid(_vfx):
		return
	var tempo_mul: float = lerpf(1.0, 1.60, drain_t)
	_dogfight_cd -= dt * tempo_mul
	if _dogfight_cd > 0.0:
		return

	_dogfight_cd = _rng.randf_range(3.10, 4.70) if _is_mobile else _rng.randf_range(1.30, 2.25)
	var use_pit_zone: bool = (_dogfight_zone_idx % 2 == 0)
	_dogfight_zone_idx += 1

	var center: Vector3
	if use_pit_zone:
		# High over Collector Pit perimeter (clear of central plasma drain conduit!)
		var ang: float = _rng.randf_range(0.0, TAU)
		var rad: float = _rng.randf_range(240.0, 620.0)
		center = _pit_pos + Vector3(cos(ang) * rad, _rng.randf_range(290.0, 560.0), sin(ang) * rad)
	else:
		# High over Rally Chasm & alpine approach valley
		center = (
			_rally_pos
			+ _chasm_fwd * _rng.randf_range(180.0, 640.0)
			+ _chasm_right * _rng.randf_range(-280.0, 440.0)
			+ Vector3(0.0, _rng.randf_range(185.0, 395.0), 0.0)
		)

	var lead_is_res: bool = _rng.randf() < 0.52
	var lead_col: Color = COL_RES_RED if lead_is_res else COL_FO_GREEN
	var lead_fac: String = "alliance" if lead_is_res else "empire"
	var reply_col: Color = COL_FO_GREEN if lead_is_res else COL_RES_RED
	var reply_fac: String = "empire" if lead_is_res else "alliance"

	var fire_dir: Vector3 = Vector3(_rng.randf_range(-1.0, 1.0), _rng.randf_range(-0.28, 0.28), _rng.randf_range(-1.0, 1.0)).normalized()
	if fire_dir.length_squared() < 0.01:
		fire_dir = Vector3.FORWARD
	var perp: Vector3 = fire_dir.cross(Vector3.UP).normalized()
	if perp.length_squared() < 0.01:
		perp = Vector3.RIGHT

	var volley_n: int = 2 if _is_mobile else 3
	var spd: float = _rng.randf_range(980.0, 1220.0)
	var max_q: int = 12 if _is_mobile else 32

	# First fighter burst (twin-cannon offset)
	for vi in range(volley_n):
		if _queued_bolts.size() >= max_q:
			break
		var side_m: float = 4.2 if (vi % 2 == 0) else -4.2
		var orig: Vector3 = center + perp * side_m + fire_dir * float(vi) * 14.0
		var b_dir: Vector3 = (fire_dir + Vector3(_rng.randf_range(-0.04, 0.04), _rng.randf_range(-0.03, 0.03), _rng.randf_range(-0.04, 0.04))).normalized()
		var do_pop: bool = (vi == volley_n - 1) and (_rng.randf() < (0.10 if _is_mobile else 0.22))
		var pop_d: float = _rng.randf_range(340.0, 560.0)
		_queued_bolts.append({
			"delay": float(vi) * 0.09,
			"orig": orig,
			"dir": b_dir,
			"spd": spd,
			"col": lead_col,
			"len_mul": 1.55,
			"w_mul": 1.22,
			"fac": lead_fac,
			"flak": do_pop,
			"flak_pos": orig + b_dir * pop_d,
			"flak_t": clampf(pop_d / spd, 0.28, 0.65),
			"flak_scale": 1.65 if _is_mobile else _rng.randf_range(2.10, 2.85),
			"flak_col": COL_FLAK_AMBER,
		})

	# Answering opposing faction burst on a crossing vector
	var reply_origin: Vector3 = center + fire_dir * _rng.randf_range(240.0, 420.0) + perp * _rng.randf_range(-110.0, 110.0) + Vector3(0.0, _rng.randf_range(-40.0, 45.0), 0.0)
	var reply_dir: Vector3 = (center - reply_origin + perp * _rng.randf_range(-65.0, 65.0)).normalized()
	var reply_n: int = 1 if _is_mobile else 2
	for ri in range(reply_n):
		if _queued_bolts.size() >= max_q:
			break
		_queued_bolts.append({
			"delay": 0.26 + float(ri) * 0.11,
			"orig": reply_origin + perp * (float(ri) * 7.0 - 3.5),
			"dir": reply_dir,
			"spd": spd * 0.96,
			"col": reply_col,
			"len_mul": 1.50,
			"w_mul": 1.18,
			"fac": reply_fac,
			"flak": false,
		})


func _step_queued_bolts(dt: float) -> void:
	if _queued_bolts.is_empty():
		return
	var keep: Array[Dictionary] = []
	var max_flak_q: int = 6 if _is_mobile else 18
	for item in _queued_bolts:
		var rem: float = float(item["delay"]) - dt
		if rem <= 0.0:
			_emit_laser_bolt(
				item["orig"] as Vector3,
				item["dir"] as Vector3,
				float(item["spd"]),
				item["col"] as Color,
				float(item["len_mul"]),
				float(item["w_mul"]),
				str(item["fac"])
			)
			if bool(item.get("flak", false)) and _queued_flaks.size() < max_flak_q:
				_queued_flaks.append({
					"t": float(item.get("flak_t", 0.55)),
					"pos": item.get("flak_pos", Vector3.ZERO) as Vector3,
					"scale": float(item.get("flak_scale", 1.8)),
					"col": item.get("flak_col", COL_FLAK_AMBER) as Color,
				})
		else:
			item["delay"] = rem
			keep.append(item)
	_queued_bolts = keep


func _step_queued_flaks(dt: float) -> void:
	if _queued_flaks.is_empty():
		return
	var keep: Array[Dictionary] = []
	for flk in _queued_flaks:
		var rem: float = float(flk["t"]) - dt
		if rem <= 0.0:
			_emit_flak_airburst(flk["pos"] as Vector3, float(flk["scale"]), flk["col"] as Color)
		else:
			flk["t"] = rem
			keep.append(flk)
	_queued_flaks = keep


func _emit_laser_bolt(
	origin: Vector3,
	dir: Vector3,
	speed: float,
	col: Color,
	length_mul: float,
	width_mul: float,
	faction: String
) -> void:
	if _vfx == null or not is_instance_valid(_vfx):
		return
	if _vfx.has_method("fire_bolt"):
		_vfx.call("fire_bolt", origin, dir, speed, col, length_mul, width_mul, faction, 0.0, false)
	elif _vfx.has_method("spawn_laser_bolt"):
		_vfx.call("spawn_laser_bolt", origin, dir, speed, col, length_mul, width_mul, faction, 0.0, false)


func _emit_flak_airburst(pos: Vector3, scale_val: float, col: Color) -> void:
	if _vfx == null or not is_instance_valid(_vfx):
		return
	if _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", pos, scale_val, col, false)
	if not _is_mobile and _vfx.has_method("spawn_fighter_smoke_puff") and _rng.randf() < 0.42:
		var drift := Vector3(_rng.randf_range(-10.0, 14.0), _rng.randf_range(3.0, 9.0), _rng.randf_range(-10.0, 10.0))
		_vfx.call("spawn_fighter_smoke_puff", pos, drift, scale_val * 2.4, 2.2, 0.35, col)


func _disable_shadows_rec(node: Node) -> void:
	if node == null:
		return
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadows_rec(ch)


func _calc_local_aabb(root: Node) -> AABB:
	var box := AABB()
	var has_any: bool = false
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma: AABB = mi.mesh.get_aabb()
				var xf: Transform3D = _rel_transform(root, mi)
				for corner in [
					xf * Vector3(ma.position.x, ma.position.y, ma.position.z),
					xf * Vector3(ma.end.x, ma.position.y, ma.position.z),
					xf * Vector3(ma.position.x, ma.end.y, ma.position.z),
					xf * Vector3(ma.end.x, ma.end.y, ma.position.z),
					xf * Vector3(ma.position.x, ma.position.y, ma.end.z),
					xf * Vector3(ma.end.x, ma.position.y, ma.end.z),
					xf * Vector3(ma.position.x, ma.end.y, ma.end.z),
					xf * Vector3(ma.end.x, ma.end.y, ma.end.z),
				]:
					if not has_any:
						box = AABB(corner, Vector3.ZERO)
						has_any = true
					else:
						box = box.expand(corner)
		for ch in cur.get_children():
			stack.append(ch)
	return box


func _rel_transform(ancestor: Node, node: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf
