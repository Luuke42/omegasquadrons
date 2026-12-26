class_name SintaGlacierDirector
extends Node3D

# Sinta Glacier Colony (Episode IX, 35 ABY) Final AAA Wow-Pass Director
# Strictly 7-bit ASCII. Zero screen-space buffer reads. Zero bare autoload globals.
# Uses ResourceLoader.exists for all runtime checks. Zero trick-name overlays.

signal ticket_delta_requested(team: String, loss: int)
signal notice_requested(msg: String, col: Color, dur: float)

const STALACTITE_GLB := "res://assets/env/sinta_stalactite_aaa.glb"
const ICE_PLUG_GLB := "res://assets/env/sinta_ice_plug_aaa.glb"
const RELAY_GLB := "res://assets/env/imperial_void_shield_gen_aaa.glb"
const RAIDER_GLB := "res://assets/env/raider_corvette_aaa.glb"
const BARGE_GLBS: Array[String] = [
	"res://assets/fotg/gr75.glb",
	"res://assets/fotg/gozanti.glb",
	"res://assets/og/yt2400.glb",
	"res://assets/og/t6_shuttle.glb",
	"res://assets/fotg/sentinel_shuttle.glb",
]

const GODRAY_SH_PATH := "res://scripts/world/sinta_godray_shaft.gdshader"
const MINING_SH_PATH := "res://scripts/world/sinta_mining_beam.gdshader"
const VEIL_SH_PATH := "res://scripts/world/sinta_cryo_veil.gdshader"
const SLIP_SH_PATH := "res://scripts/world/sinta_slipstream.gdshader"

# Exact 6 Atrium Crystal Pillars in Godot World Space (matching build_sinta_glacier_10x.py 1:1)
const ATRIUM_PILLARS: Array[Dictionary] = [
	{"pos": Vector3(-360.0, 200.0, -5200.0), "r": 58.0},
	{"pos": Vector3( 380.0, 200.0, -5220.0), "r": 60.0},
	{"pos": Vector3(-480.0, 200.0, -5880.0), "r": 62.0},
	{"pos": Vector3( 460.0, 200.0, -5920.0), "r": 59.0},
	{"pos": Vector3(-260.0, 200.0, -6040.0), "r": 56.0},
	{"pos": Vector3( 280.0, 200.0, -6040.0), "r": 57.0},
]

# 6 Curated Exterior Ridge Impact Targets for Finalizer Emerald Turbolaser Barrages (far above flight bores!)
const RIDGE_BARRAGE_TARGETS: Array[Vector3] = [
	Vector3( 3320.0, 2140.0, -4520.0),
	Vector3( 1580.0, 2520.0, -4860.0),
	Vector3( 4820.0, 1540.0, -4780.0),
	Vector3( 2180.0, 1780.0, -3660.0),
	Vector3(-1420.0, 3120.0, -5200.0),
	Vector3(-3580.0, 2650.0, -5080.0),
]
const FINALIZER_PROW_POS := Vector3(7120.0, 2630.0, -2180.0)

const RADIAL_GLOW_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 glow_col : source_color = vec3(0.32, 0.94, 1.0);
uniform vec3 core_col : source_color = vec3(0.88, 0.98, 1.0);
uniform float intensity = 1.4;
uniform float shimmer_spd = 1.8;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r2 = dot(p, p);
	if (r2 >= 1.0) {
		discard;
	}
	float fall = pow(max(0.0, 1.0 - r2), 2.4);
	float core = exp(-r2 * 6.5);
	float shim = 0.86 + 0.14 * sin(TIME * shimmer_spd + p.x * 6.0 - p.y * 5.0);
	float e = (fall * 0.72 + core * 0.85) * shim * intensity;
	if (e < 0.004) {
		discard;
	}
	vec3 col = mix(glow_col, core_col, clamp(core * 0.95, 0.0, 0.95));
	ALBEDO = col * e;
	ALPHA = clamp(e, 0.0, 0.95);
}
"""

const BEACON_MM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

varying vec4 v_cust;
varying float v_dist;

void vertex() {
	v_cust = INSTANCE_CUSTOM;
	vec3 inst_pos = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 cam_pos = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	float dist = max(length(cam_pos - inst_pos), 1.0);
	v_dist = dist;
	float base_s = max(1.0, v_cust.w);
	// Distance-adaptive harbor beacons: organic industrial dock lights (never uniform white ruler dots!)
	float dist_s = clamp(dist * 0.0038, base_s, base_s * 5.2);
	float eff_s = mix(base_s, dist_s, smoothstep(320.0, 5200.0, dist));
	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	mat4 bm = mat4(
		vec4(right_w * eff_s, 0.0),
		vec4(up_w * eff_s, 0.0),
		vec4(back_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float kind = v_cust.x;
	float phase = v_cust.y;
	float rate = v_cust.z;
	float pulse = 1.0;
	vec3 base_col = vec3(1.0, 0.62, 0.18);
	if (kind < 0.35) {
		// Warm industrial amber colony beacon
		base_col = vec3(1.0, 0.64, 0.20);
		pulse = 0.84 + 0.16 * sin(TIME * rate + phase);
	} else if (kind < 0.70) {
		// Cryo-cyan docking / portal lead strobe
		base_col = vec3(0.24, 0.94, 1.0);
		if (rate > 4.0) {
			// Sequential portal runway chase wave!
			float w = 0.5 + 0.5 * sin(TIME * rate - phase);
			pulse = 0.25 + 1.55 * pow(w, 4.0);
		} else {
			pulse = 0.78 + 0.22 * sin(TIME * rate + phase);
		}
	} else {
		// Asynchronous blinking crimson tower aviation warning beacon
		base_col = vec3(1.0, 0.18, 0.12);
		float bk = sin(TIME * rate + phase);
		pulse = 0.12 + 1.35 * smoothstep(0.45, 0.88, bk);
	}
	float core = exp(-r * r * 14.0);
	float halo = exp(-r * r * 3.2) * 0.62;
	float cross_glint = (exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 3.0) + exp(-abs(p.x) * 14.0) * exp(-abs(p.y) * 3.0)) * 0.26;
	float edge = 1.0 - smoothstep(0.55, 0.98, r);
	float e = (core * 1.55 + halo + cross_glint) * edge * pulse;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(base_col, vec3(1.0, 0.96, 0.84), clamp(core * 0.68, 0.0, 0.78));
	float gain = mix(1.9, 2.8, smoothstep(800.0, 6500.0, v_dist));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e, 0.0, 0.96);
}
"""

const SEARCHLIGHT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 beam_col : source_color = vec3(0.68, 0.94, 1.0);
uniform float intensity = 0.18;
uniform float seed_p = 0.0;

void fragment() {
	float ndotv = abs(dot(normalize(NORMAL), normalize(VIEW)));
	float edge = pow(clamp(ndotv, 0.0, 1.0), 2.75);
	// CylinderMesh UV.y = 1.0 at bottom emitter -> 0.0 at far sky top!
	float v_up = 1.0 - UV.y;
	float fade_len = smoothstep(0.0, 0.06, v_up) * pow(max(0.0, 1.0 - v_up), 2.45);
	float shimmer = 0.88 + 0.12 * sin(TIME * 2.2 + seed_p + v_up * 5.0);
	float a = edge * fade_len * shimmer * intensity;
	if (a < 0.002) {
		discard;
	}
	ALBEDO = beam_col * a * 1.45;
	ALPHA = clamp(a, 0.0, 0.55);
}
"""

const HOLO_CHEVRON_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 holo_col : source_color = vec3(0.24, 0.92, 1.0);
uniform float intensity = 1.65;

varying vec3 v_world_pos;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float scan = 0.72 + 0.28 * sin(v_world_pos.y * 0.85 - TIME * 7.5);
	float pulse = 0.78 + 0.22 * sin(TIME * 4.2 + UV.x * 6.283185);
	float cam_fade = smoothstep(22.0, 80.0, length(CAMERA_POSITION_WORLD - v_world_pos));
	float e = scan * pulse * cam_fade * intensity;
	ALBEDO = holo_col * e;
	ALPHA = clamp(e * 0.68, 0.0, 0.92);
}
"""


class SintaCrystalPropTarget extends Node3D:
	signal prop_shattered(prop: Node3D, by_player: bool)
	var display_name: String = "GLACIAL CRYSTAL"
	var faction: String = "empire"
	var alive: bool = true
	var hp: float = 45.0
	var max_hp: float = 45.0
	var hit_radius: float = 28.0
	var velocity_world: Vector3 = Vector3.ZERO
	var is_stalactite: bool = true
	var falling: bool = false
	var fall_vel_y: float = 0.0
	var floor_y: float = -50.0
	var credit_player: bool = false
	var _vfx: Node3D = null
	var _hit_flash_t: float = 0.0
	var _mesh_root: Node3D = null

	func setup_prop(p_name: String, p_hp: float, p_rad: float, stalactite: bool, p_floor_y: float, p_vfx: Node3D, glb_node: Node3D) -> void:
		display_name = p_name
		hp = p_hp
		max_hp = p_hp
		hit_radius = p_rad
		is_stalactite = stalactite
		floor_y = p_floor_y
		_vfx = p_vfx
		_mesh_root = glb_node
		if glb_node != null:
			add_child(glb_node)
		if _vfx != null and _vfx.has_method("register_target"):
			_vfx.call("register_target", self)

	func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, _hit_normal: Vector3 = Vector3.ZERO) -> void:
		if not alive or falling or dmg <= 0.0:
			return
		hp -= dmg
		_hit_flash_t = 0.25
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", hit_pos, 1.6, Color(0.45, 0.96, 1.0), false)
		if hp <= 0.0:
			hp = 0.0
			credit_player = from_player
			if is_stalactite:
				falling = true
				fall_vel_y = -24.0
				if _vfx != null and _vfx.has_method("spawn_explosion"):
					_vfx.call("spawn_explosion", global_position + Vector3(0.0, 26.0, 0.0), 4.2, Color(0.36, 0.94, 1.0), true)
			else:
				shatter_now(from_player)

	func apply_hit(dmg: float, from_player: bool = false) -> void:
		apply_hit_at(dmg, from_player, global_position, Vector3.UP)

	func shatter_now(by_player: bool) -> void:
		if not alive:
			return
		alive = false
		falling = false
		visible = false
		var wp := global_position
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			var sc: float = 5.5 if is_stalactite else 8.8
			_vfx.call("spawn_explosion", wp, sc, Color(0.32, 0.95, 1.0), true)
			_vfx.call("spawn_explosion", wp + Vector3(18.0, 10.0, -14.0), sc * 0.65, Color(0.66, 0.98, 1.0), false)
			_vfx.call("spawn_explosion", wp + Vector3(-16.0, -8.0, 16.0), sc * 0.60, Color(0.24, 0.86, 1.0), false)
		prop_shattered.emit(self, by_player)


var _battle: Node3D = null
var _parent_root: Node3D = null
var _vfx: Node3D = null
var _glacier_ice_mat: ShaderMaterial = null
var _prop_ice_mat: ShaderMaterial = null
var _spawn_tie_cb: Callable = Callable()

var _elapsed: float = 0.0
var _routes: Array[Dictionary] = []
var _mining_cutters: Array[Dictionary] = []
var _searchlights: Array[Dictionary] = []
var _barges: Array[Dictionary] = []
var _slipstreams: Array[Dictionary] = []
var _junction_chevrons: Array[Dictionary] = []
var _stalactites: Array[SintaCrystalPropTarget] = []
var _ice_plugs: Array[SintaCrystalPropTarget] = []

var _relays: Array[Node3D] = []
var _relay_branch_keys: Array[String] = []
var _atrium_core: Node3D = null
var _raider_corvette: Node3D = null
var _raider_t: float = 0.0
var _raider_fire_cd: float = 1.8
var _relays_destroyed: int = 0
var _core_shield_dropped: bool = false

# Finalizer barrage & high-ridge skirmish state
var _barrage_cd: float = 0.08
var _barrage_idx: int = 0
var _barrage_stagger_q: Array[Dictionary] = []
var _finalizer_lances: Array[Dictionary] = []
var _pending_impacts: Array[Dictionary] = []
var _barrage_lights: Array[Dictionary] = []
var _ridge_tracer_cd: float = 1.6

# Episode IX gameplay trigger state
var _portal_ambush_triggered: bool = false
var _atrium_ambush_triggered: bool = false
var _prev_player_tf: float = 0.0
var _slingshot_cd: float = 0.0

var _rng := RandomNumberGenerator.new()


func _bl_to_w(bx: float, by: float, bz: float) -> Vector3:
	return Vector3(bx * 10.0, bz * 10.0 - 64.0, -5600.0 - by * 10.0)


func _eval_cubic(p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, t: float) -> Vector3:
	var u: float = 1.0 - t
	return (u * u * u) * p0 + (3.0 * u * u * t) * p1 + (3.0 * u * t * t) * p2 + (t * t * t) * p3


func _get_autoload(aname: String) -> Node:
	return get_node_or_null("/root/" + aname)


func _disable_shadows_rec(node: Node) -> void:
	if node == null:
		return
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadows_rec(ch)


func _apply_ice_mat_rec(node: Node, mat: Material) -> void:
	if node == null or mat == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				mi.set_surface_override_material(s, mat)
	for ch in node.get_children():
		_apply_ice_mat_rec(ch, mat)


func _clear_silhouette_ice_shards() -> void:
	if _parent_root == null:
		return
	for ch in _parent_root.get_children():
		if ch is Node3D and str(ch.name).begins_with("SintaIceShard_"):
			var sh := ch as Node3D
			var p: Vector3 = sh.position
			if p.z > -6200.0 and p.z < 5200.0 and absf(p.x) < 11800.0 and p.y > -4600.0 and p.y < 5800.0:
				sh.position.x = (12800.0 if p.x >= 0.0 else -12800.0) + signf(p.x if absf(p.x) > 1.0 else 1.0) * 1400.0


func _build_route_splines() -> void:
	_routes.clear()

	# 0. Main Spine (Front Portal -> Central Atrium -> Rear Portal)
	var sp_pts: Array[Vector3] = []
	for i in range(45):
		var t: float = float(i) / 44.0
		var by: float = -425.0 + t * 850.0
		var s_f: float = exp(-pow((by + 205.0) / 72.0, 2.0)) * (-18.0)
		var s_r: float = exp(-pow((by - 205.0) / 72.0, 2.0)) * 18.0
		var bx: float = s_f + s_r
		var bz: float = 12.0 + sin(by * 0.012) * 1.4 * exp(-pow((absf(by) - 205.0) / 85.0, 2.0))
		sp_pts.append(_bl_to_w(bx, by, bz))
	_routes.append({"id": "spine", "pts": sp_pts, "hw": 175.0, "hh": 112.0})

	# 1. Port Curved Pure-Ice Side Branch (Atrium -> Port Cliff Exit)
	var po_pts: Array[Vector3] = []
	var p0 := Vector3(-20.0, -8.0, 12.0)
	var p1 := Vector3(-240.0, -38.0, 14.0)
	var p2 := Vector3(-510.0, -142.0, 11.5)
	var p3 := Vector3(-840.0, -355.0, 10.5)
	for i in range(36):
		var t: float = (float(i) / 35.0) * 0.80
		var bp: Vector3 = _eval_cubic(p0, p1, p2, p3, t)
		po_pts.append(_bl_to_w(bp.x, bp.y, bp.z))
	_routes.append({"id": "port", "pts": po_pts, "hw": 148.0, "hh": 98.0})

	# 2. Starboard Curved Pure-Ice Side Branch (Atrium -> Starboard Cliff Exit)
	var st_pts: Array[Vector3] = []
	var s0 := Vector3(20.0, 12.0, 12.0)
	var s1 := Vector3(250.0, -28.0, 14.5)
	var s2 := Vector3(520.0, -138.0, 12.0)
	var s3 := Vector3(845.0, -350.0, 10.5)
	for i in range(36):
		var t: float = (float(i) / 35.0) * 0.80
		var bs: Vector3 = _eval_cubic(s0, s1, s2, s3, t)
		st_pts.append(_bl_to_w(bs.x, bs.y, bs.z))
	_routes.append({"id": "starboard", "pts": st_pts, "hw": 148.0, "hh": 98.0})

	# 3. Upper Backlit Ice Gallery Overpass
	var up_pts: Array[Vector3] = []
	for i in range(29):
		var t: float = float(i) / 28.0
		var by: float = -275.0 + t * 550.0
		var arch: float = sin(t * PI)
		var arch_s: float = arch * arch * (3.0 - 2.0 * arch)
		var bz: float = 12.0 + arch_s * 26.5
		var bx: float = sin(t * PI) * 12.0 * cos(t * PI * 2.0)
		up_pts.append(_bl_to_w(bx, by, bz))
	_routes.append({"id": "upper", "pts": up_pts, "hw": 130.0, "hh": 82.0})


func _sample_route_pt(route_idx: int, frac: float) -> Dictionary:
	var r: Dictionary = _routes[route_idx]
	var pts: Array = r["pts"] as Array
	var n: int = pts.size()
	var f_idx: float = clampf(frac, 0.0, 1.0) * float(n - 1)
	var i0: int = clampi(int(floor(f_idx)), 0, n - 2)
	var i1: int = i0 + 1
	var lt: float = f_idx - float(i0)
	var a: Vector3 = pts[i0] as Vector3
	var b: Vector3 = pts[i1] as Vector3
	var p: Vector3 = a.lerp(b, lt)
	var tang: Vector3 = (b - a).normalized()
	return {"pos": p, "dir": tang}


func setup(battle_node: Node3D, parent_root: Node3D, vfx: Node3D, glacier_ice_mat: ShaderMaterial, spawn_tie_cb: Callable = Callable()) -> void:
	_battle = battle_node
	_parent_root = parent_root
	_vfx = vfx
	_glacier_ice_mat = glacier_ice_mat
	_spawn_tie_cb = spawn_tie_cb
	_rng.seed = 90359

	if _glacier_ice_mat != null:
		_prop_ice_mat = _glacier_ice_mat.duplicate() as ShaderMaterial
		_prop_ice_mat.set_shader_parameter("is_shard_mode", 1.0)
		_prop_ice_mat.set_shader_parameter("sss_strength", 1.55)

	# Keep floating SintaIceShard_* asteroids clear of the 20km glacier's front hero silhouette!
	_clear_silhouette_ice_shards()

	_build_route_splines()
	_build_skylight_godrays_and_atrium_mist()
	_build_plasma_mining_cutters()
	_build_cryo_halo_plumes_and_veils()
	_build_living_mining_colony()
	_build_finalizer_barrage_lights()
	_build_cryo_slipstreams()
	_build_tunnel_objectives()
	_build_junction_chevrons_and_apex_beacons()
	_build_destructible_crystals()


func _make_oriented_cylinder(p_top: Vector3, p_bot: Vector3, r_top: float, r_bot: float, mat: Material, segs: int = 32, rings: int = 2) -> MeshInstance3D:
	var axis: Vector3 = p_bot - p_top
	var dist: float = maxf(1.0, axis.length())
	var cm := CylinderMesh.new()
	cm.top_radius = r_top
	cm.bottom_radius = r_bot
	cm.height = dist
	cm.radial_segments = segs
	cm.rings = rings
	cm.cap_top = false
	cm.cap_bottom = false
	var mi := MeshInstance3D.new()
	mi.mesh = cm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var mid: Vector3 = (p_top + p_bot) * 0.5
	var y_ax: Vector3 = (p_top - p_bot).normalized()
	var ref: Vector3 = Vector3.RIGHT if absf(y_ax.x) < 0.85 else Vector3.FORWARD
	var x_ax: Vector3 = y_ax.cross(ref).normalized()
	var z_ax: Vector3 = x_ax.cross(y_ax).normalized()
	mi.transform = Transform3D(Basis(x_ax, y_ax, z_ax), mid)
	return mi


func _build_skylight_godrays_and_atrium_mist() -> void:
	var root := Node3D.new()
	root.name = "SintaSkylightCathedral"
	add_child(root)

	var godray_sh: Shader = ResourceLoader.load(GODRAY_SH_PATH) as Shader if ResourceLoader.exists(GODRAY_SH_PATH) else null
	var radial_sh := Shader.new()
	radial_sh.code = RADIAL_GLOW_SHADER

	var sky_specs: Array = [
		[Vector3(-260.0, 480.0, -5800.0), Vector3(-165.0, -52.0, -5680.0), 96.0, 172.0, 0.35],
		[Vector3( 280.0, 460.0, -5700.0), Vector3( 185.0, -52.0, -5595.0), 90.0, 162.0, 1.75],
		[Vector3(  40.0, 470.0, -5860.0), Vector3(  10.0, -52.0, -5720.0), 86.0, 148.0, 3.10],
	]

	for si in range(sky_specs.size()):
		var sp: Array = sky_specs[si] as Array
		var p_top: Vector3 = sp[0] as Vector3
		var p_bot: Vector3 = sp[1] as Vector3
		var rt: float = float(sp[2])
		var rb: float = float(sp[3])
		var sd: float = float(sp[4])

		# 3 nested concentric open tapered god-ray shafts per skylight!
		if godray_sh != null:
			var shell_scales: Array[float] = [0.42, 0.74, 1.06]
			var shell_ints: Array[float] = [0.44, 0.28, 0.15]
			var shell_fres: Array[float] = [1.95, 2.25, 2.55]
			for li in range(3):
				var smat := ShaderMaterial.new()
				smat.shader = godray_sh
				smat.set_shader_parameter("beam_col", Color(0.28, 0.92, 1.0))
				smat.set_shader_parameter("core_col", Color(0.88, 0.99, 1.0))
				smat.set_shader_parameter("intensity", shell_ints[li])
				smat.set_shader_parameter("fresnel_pow", shell_fres[li])
				smat.set_shader_parameter("dust_speed", 0.15 + float(li) * 0.04)
				smat.set_shader_parameter("ray_seed", sd + float(li) * 1.9)
				var shaft: MeshInstance3D = _make_oriented_cylinder(p_top + Vector3(0.0, 48.0, 0.0), p_bot, rt * shell_scales[li], rb * shell_scales[li], smat, 32, 2)
				shaft.name = "SkylightGodRay_%d_%d" % [si, li]
				root.add_child(shaft)

		# Radiant upper skylight bloom portal inside chimney throat at y = +540
		var top_mat := ShaderMaterial.new()
		top_mat.shader = radial_sh
		top_mat.set_shader_parameter("glow_col", Color(0.32, 0.94, 1.0))
		top_mat.set_shader_parameter("core_col", Color(0.92, 1.0, 1.0))
		top_mat.set_shader_parameter("intensity", 2.25)
		top_mat.set_shader_parameter("shimmer_spd", 1.2)
		var q_top := QuadMesh.new()
		q_top.size = Vector2(rt * 2.55, rt * 2.55)
		var mi_top := MeshInstance3D.new()
		mi_top.name = "SkylightBloomPortal_%d" % si
		mi_top.mesh = q_top
		mi_top.material_override = top_mat
		mi_top.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi_top.position = Vector3(p_top.x, 540.0, p_top.z)
		mi_top.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		root.add_child(mi_top)

		# Additive turquoise floor light-pool decal at y = -50.5
		var flr_mat := ShaderMaterial.new()
		flr_mat.shader = radial_sh
		flr_mat.set_shader_parameter("glow_col", Color(0.16, 0.84, 0.98))
		flr_mat.set_shader_parameter("core_col", Color(0.62, 0.96, 1.0))
		flr_mat.set_shader_parameter("intensity", 0.58)
		flr_mat.set_shader_parameter("shimmer_spd", 2.2)
		var q_flr := QuadMesh.new()
		q_flr.size = Vector2(rb * 2.35, rb * 2.35)
		var mi_flr := MeshInstance3D.new()
		mi_flr.name = "SkylightFloorPool_%d" % si
		mi_flr.mesh = q_flr
		mi_flr.material_override = flr_mat
		mi_flr.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi_flr.position = Vector3(p_bot.x, -50.5, p_bot.z)
		mi_flr.rotation_degrees = Vector3(-90.0, 0.0, 0.0)
		root.add_child(mi_flr)

	# Atrium Floor Raymarched Cryo-Mist Sea via weather volume builder (pure 3D noise wisps, ZERO hard box/deck edge!)
	var cfx: Node = _get_autoload("CinemaFX")
	if cfx != null and cfx.has_method("build_volumetric_weather_volume"):
		var floor_mist: Node3D = cfx.call(
			"build_volumetric_weather_volume",
			"SintaAtriumFloorMist",
			Vector3(0.0, 48.0, -5600.0),
			Vector3(1960.0, 320.0, 1960.0),
			{
				"top_col": Color(0.42, 0.92, 1.0),
				"mid_col": Color(0.14, 0.58, 0.76),
				"shadow_col": Color(0.06, 0.28, 0.42),
				"sun_tint": Color(0.68, 0.96, 1.0),
				"haze_col": Color(0.10, 0.44, 0.62),
				"sun_dir": Vector3(-0.22, 0.92, -0.32).normalized(),
				"opacity": 0.22,
				"coverage": 0.52,
				"density_mult": 0.0022,
				"base_deck_y": -9999.0,
				"base_deck_strength": 0.0,
				"storm_darkening": 0.0,
				"near_fade_start": 95.0,
				"near_fade_end": 260.0,
				"hero_clear_pos": Vector3(0.0, 68.0, -5600.0),
				"hero_clear_radius": 135.0,
				"hero_clear_strength": 0.64,
				"spawn_clear_pos": Vector3(0.0, 56.0, 5400.0),
				"spawn_clear_radius": 80.0,
				"weather_scale": 0.00075,
				"shape_scale": 0.0024,
				"detail_scale": 0.0072,
				"wind_speed": 18.0,
				"godray_strength": 0.48,
				"far_start": 480.0,
				"far_end": 1800.0,
				"aerial_strength": 0.24,
				"max_ray_dist": 1350.0,
				"seed_offset": Vector2(14.0, -39.0),
			}
		) as Node3D
		if floor_mist != null:
			root.add_child(floor_mist)


func _build_plasma_mining_cutters() -> void:
	var root := Node3D.new()
	root.name = "SintaPlasmaMiningCutters"
	add_child(root)
	_mining_cutters.clear()

	var beam_sh: Shader = ResourceLoader.load(MINING_SH_PATH) as Shader if ResourceLoader.exists(MINING_SH_PATH) else null
	var radial_sh := Shader.new()
	radial_sh.code = RADIAL_GLOW_SHADER

	# 4 Atrium overhead gantry cutters + 2 Front Canyon outer cutters (center flight bore 100% open!)
	var cutter_specs: Array = [
		{"top": Vector3(-260.0, 331.0, -5460.0), "bot": Vector3(-260.0, -52.0, -5460.0), "osc": 2.8, "r_in": 2.4, "r_out": 8.4, "disc": 54.0, "phase": 0.2, "atrium": true},
		{"top": Vector3( 240.0, 331.0, -5460.0), "bot": Vector3( 240.0, -52.0, -5460.0), "osc": 2.8, "r_in": 2.4, "r_out": 8.4, "disc": 54.0, "phase": 2.1, "atrium": true},
		{"top": Vector3(-180.0, 331.0, -5780.0), "bot": Vector3(-180.0, -52.0, -5780.0), "osc": 2.8, "r_in": 2.4, "r_out": 8.4, "disc": 54.0, "phase": 3.8, "atrium": true},
		{"top": Vector3( 280.0, 331.0, -5780.0), "bot": Vector3( 280.0, -52.0, -5780.0), "osc": 2.8, "r_in": 2.4, "r_out": 8.4, "disc": 54.0, "phase": 5.2, "atrium": true},
		{"top": Vector3(-138.0, 130.0, -1840.0), "bot": Vector3(-168.0, -45.0, -1845.0), "osc": 1.4, "r_in": 1.8, "r_out": 6.2, "disc": 38.0, "phase": 1.1, "atrium": false},
		{"top": Vector3( 140.0, 126.0, -1840.0), "bot": Vector3( 170.0, -45.0, -1845.0), "osc": 1.4, "r_in": 1.8, "r_out": 6.2, "disc": 38.0, "phase": 4.4, "atrium": false},
	]

	for ci in range(cutter_specs.size()):
		var cs: Dictionary = cutter_specs[ci] as Dictionary
		var p_top: Vector3 = cs["top"] as Vector3
		var p_bot: Vector3 = cs["bot"] as Vector3
		var base_vec: Vector3 = p_bot - p_top
		var beam_len: float = base_vec.length()

		var piv := Node3D.new()
		piv.name = "MiningCutterPivot_%d" % ci
		piv.position = p_top
		var base_dir: Vector3 = base_vec.normalized()
		var y_ax: Vector3 = -base_dir
		var ref: Vector3 = Vector3.RIGHT if absf(y_ax.x) < 0.85 else Vector3.FORWARD
		var x_ax: Vector3 = y_ax.cross(ref).normalized()
		var z_ax: Vector3 = x_ax.cross(y_ax).normalized()
		piv.transform.basis = Basis(x_ax, y_ax, z_ax)
		root.add_child(piv)

		if beam_sh != null:
			# Inner blazing white-gold plasma core
			var core_mat := ShaderMaterial.new()
			core_mat.shader = beam_sh
			core_mat.set_shader_parameter("outer_col", Color(1.0, 0.62, 0.14))
			core_mat.set_shader_parameter("core_col", Color(1.0, 0.97, 0.86))
			core_mat.set_shader_parameter("intensity", 3.4)
			core_mat.set_shader_parameter("rim_power", 1.35)
			core_mat.set_shader_parameter("scroll_speed", 5.2)
			core_mat.set_shader_parameter("seed_phase", float(cs["phase"]))

			var c_in := CylinderMesh.new()
			c_in.top_radius = float(cs["r_in"])
			c_in.bottom_radius = float(cs["r_in"]) * 1.18
			c_in.height = beam_len
			c_in.radial_segments = 18
			c_in.cap_top = false
			c_in.cap_bottom = false
			var mi_in := MeshInstance3D.new()
			mi_in.mesh = c_in
			mi_in.material_override = core_mat
			mi_in.position = Vector3(0.0, -beam_len * 0.5, 0.0)
			mi_in.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			piv.add_child(mi_in)

			# Outer roaring fiery amber-orange industrial plasma sheath
			var out_mat := ShaderMaterial.new()
			out_mat.shader = beam_sh
			out_mat.set_shader_parameter("outer_col", Color(1.0, 0.34, 0.04))
			out_mat.set_shader_parameter("core_col", Color(1.0, 0.72, 0.22))
			out_mat.set_shader_parameter("intensity", 1.45)
			out_mat.set_shader_parameter("rim_power", 2.15)
			out_mat.set_shader_parameter("scroll_speed", 3.4)
			out_mat.set_shader_parameter("seed_phase", float(cs["phase"]) + 2.7)

			var c_out := CylinderMesh.new()
			c_out.top_radius = float(cs["r_out"]) * 0.75
			c_out.bottom_radius = float(cs["r_out"]) * 1.25
			c_out.height = beam_len
			c_out.radial_segments = 24
			c_out.cap_top = false
			c_out.cap_bottom = false
			var mi_out := MeshInstance3D.new()
			mi_out.mesh = c_out
			mi_out.material_override = out_mat
			mi_out.position = Vector3(0.0, -beam_len * 0.5, 0.0)
			mi_out.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			piv.add_child(mi_out)

		# Molten amber-cyan floor impact glow disc
		var imp_root := Node3D.new()
		imp_root.name = "MiningImpact_%d" % ci
		imp_root.position = Vector3(p_bot.x, p_bot.y + 1.2, p_bot.z)
		root.add_child(imp_root)

		var disc_mat := ShaderMaterial.new()
		disc_mat.shader = radial_sh
		disc_mat.set_shader_parameter("glow_col", Color(1.0, 0.44, 0.08))
		disc_mat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.72))
		disc_mat.set_shader_parameter("intensity", 2.2)
		disc_mat.set_shader_parameter("shimmer_spd", 6.5)
		var qd := QuadMesh.new()
		var dsz: float = float(cs["disc"])
		qd.size = Vector2(dsz, dsz)
		var mi_d := MeshInstance3D.new()
		mi_d.mesh = qd
		mi_d.material_override = disc_mat
		mi_d.rotation_degrees = Vector3(-90.0, 0.0, 0.0)
		mi_d.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		imp_root.add_child(mi_d)

		# Rising molten slag sparks & turquoise thermal steam GPUParticles3D
		var sparks := GPUParticles3D.new()
		sparks.name = "MiningSparks_%d" % ci
		sparks.amount = 28 if bool(cs["atrium"]) else 18
		sparks.lifetime = 1.45
		sparks.local_coords = false
		sparks.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		sparks.visibility_aabb = AABB(Vector3(-45.0, -10.0, -45.0), Vector3(90.0, 120.0, 90.0))
		var sp_pm := ParticleProcessMaterial.new()
		sp_pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
		sp_pm.emission_sphere_radius = 6.5
		sp_pm.direction = Vector3(0.0, 1.0, 0.0)
		sp_pm.spread = 38.0
		sp_pm.initial_velocity_min = 26.0
		sp_pm.initial_velocity_max = 68.0
		sp_pm.gravity = Vector3(0.0, -24.0, 0.0)
		sp_pm.scale_min = 0.65
		sp_pm.scale_max = 1.65
		sparks.process_material = sp_pm
		var sp_bm := BoxMesh.new()
		sp_bm.size = Vector3(0.65, 2.2, 0.65)
		var sp_mat := StandardMaterial3D.new()
		sp_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		sp_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		sp_mat.albedo_color = Color(1.0, 0.64, 0.18)
		sp_mat.emission_enabled = true
		sp_mat.emission = Color(1.0, 0.56, 0.12)
		sp_mat.emission_energy_multiplier = 3.2
		sp_bm.material = sp_mat
		sparks.draw_pass_1 = sp_bm
		imp_root.add_child(sparks)

		_mining_cutters.append({
			"pivot": piv,
			"base_basis": piv.transform.basis,
			"impact": imp_root,
			"top": p_top,
			"bot_y": p_bot.y + 1.2,
			"len": beam_len,
			"osc_rad": deg_to_rad(float(cs["osc"])),
			"phase": float(cs["phase"]),
		})

	# 2 shared warm amber OmniLight3Ds per Atrium gantry + 2 warm rim fills illuminating Front Canyon pods!
	var warm_lights: Array = [
		[Vector3(-10.0, 290.0, -5460.0), Color(1.0, 0.54, 0.16), 26.0, 960.0],
		[Vector3(-10.0,  22.0, -5460.0), Color(1.0, 0.50, 0.14), 30.0, 920.0],
		[Vector3( 50.0, 290.0, -5780.0), Color(1.0, 0.54, 0.16), 26.0, 960.0],
		[Vector3( 50.0,  22.0, -5780.0), Color(1.0, 0.50, 0.14), 30.0, 920.0],
		[Vector3(-138.0, 165.0, -1765.0), Color(1.0, 0.62, 0.22), 28.0, 420.0],
		[Vector3( 140.0, 162.0, -1765.0), Color(1.0, 0.62, 0.22), 28.0, 420.0],
	]
	for wl in warm_lights:
		var lt := OmniLight3D.new()
		lt.light_color = wl[1] as Color
		lt.light_energy = float(wl[2])
		lt.omni_range = float(wl[3])
		lt.light_volumetric_fog_energy = 0.0
		lt.shadow_enabled = false
		lt.position = wl[0] as Vector3
		root.add_child(lt)


func _front_shelf_z(wx: float) -> float:
	var rx: float = clampf(wx / 10000.0, -0.96, 0.96)
	var by_edge: float = -460.0 * sqrt(maxf(0.08, 1.0 - rx * rx)) * 0.88
	return -5600.0 - by_edge * 10.0


func _build_cryo_halo_plumes_and_veils() -> void:
	var root := Node3D.new()
	root.name = "SintaCryoAtmosphere"
	add_child(root)

	var cfx: Node = _get_autoload("CinemaFX")
	# 1. Luminous Cryo-Vapor Halo around the 20km glacier massif (tall box -> ZERO edge across sky corona!)
	if cfx != null and cfx.has_method("build_volumetric_weather_volume"):
		var halo: Node3D = cfx.call(
			"build_volumetric_weather_volume",
			"SintaCryoHaloVolume",
			Vector3(0.0, 600.0, -5600.0),
			Vector3(28000.0, 11800.0, 16800.0),
			{
				"top_col": Color(0.32, 0.90, 0.94),
				"mid_col": Color(0.14, 0.62, 0.72),
				"shadow_col": Color(0.08, 0.38, 0.48),
				"sun_tint": Color(0.56, 0.98, 0.96),
				"haze_col": Color(0.10, 0.46, 0.58),
				"sun_dir": Vector3(-0.56, 0.42, -0.71).normalized(),
				"opacity": 0.10,
				"coverage": 0.42,
				"density_mult": 0.00010,
				"storm_darkening": 0.0,
				"near_fade_start": 260.0,
				"near_fade_end": 880.0,
				"hero_clear_pos": Vector3(0.0, 56.0, -5600.0),
				"hero_clear_radius": 1950.0,
				"hero_clear_strength": 0.92,
				"spawn_clear_pos": Vector3(0.0, 56.0, 5400.0),
				"spawn_clear_radius": 1200.0,
				"weather_scale": 0.00008,
				"shape_scale": 0.00024,
				"detail_scale": 0.00085,
				"wind_speed": 26.0,
				"godray_strength": 0.42,
				"far_start": 2600.0,
				"far_end": 16500.0,
				"aerial_strength": 0.34,
				"max_ray_dist": 4200.0,
				"seed_offset": Vector2(41.0, -83.0),
			}
		) as Node3D
		if halo != null:
			root.add_child(halo)

	# 2. Silky Additive Equatorial Cryo-Sublimation Mist Ribbons & Portal Throat Vapor Wisps
	# (Pure blend_add glowing cryo-mist -> ZERO dark smoke smudge blobs over luminous ice!)
	var veil_sh: Shader = ResourceLoader.load(VEIL_SH_PATH) as Shader if ResourceLoader.exists(VEIL_SH_PATH) else null
	if veil_sh != null:
		# Primary Massive Left-Shoulder & Central Luminous Teal-Aquamarine Cosmic Backlight Corona
		# (Bathes left sky behind glacier in silky sea-teal light fading smoothly into dark space void on right!)
		var corona_specs: Array = [
			[Vector3(-9600.0, 2600.0, -12400.0), Vector2(32000.0, 22000.0), Vector3(0.0, 10.0, -3.0), Color(0.025, 0.24, 0.30), Color(0.18, 0.82, 0.82), 0.70, 0.7, 0.14],
			[Vector3(-3200.0, 2900.0, -13000.0), Vector2(24000.0, 16500.0), Vector3(0.0, 4.0, 3.0), Color(0.022, 0.22, 0.29), Color(0.16, 0.80, 0.80), 0.56, 2.3, 0.22],
			[Vector3(-6400.0, -2600.0, -12000.0), Vector2(26000.0, 14500.0), Vector3(0.0, 6.0, 6.0), Color(0.018, 0.18, 0.26), Color(0.12, 0.68, 0.74), 0.46, 4.1, 0.26],
			[Vector3( -400.0, -2400.0, -13400.0), Vector2(18000.0, 10400.0), Vector3(0.0, -4.0, -5.0), Color(0.014, 0.12, 0.20), Color(0.06, 0.44, 0.54), 0.22, 5.8, 0.36],
			[Vector3(-5000.0, 1200.0, -14600.0), Vector2(34000.0, 21000.0), Vector3(0.0, 0.0, 2.0), Color(0.020, 0.20, 0.28), Color(0.14, 0.68, 0.74), 0.38, 9.4, 0.20],
		]
		for vi in range(corona_specs.size()):
			var vs: Array = corona_specs[vi] as Array
			var vmat := ShaderMaterial.new()
			vmat.shader = veil_sh
			vmat.set_shader_parameter("col_outer", vs[3] as Color)
			vmat.set_shader_parameter("col_inner", vs[4] as Color)
			vmat.set_shader_parameter("opacity", float(vs[5]))
			vmat.set_shader_parameter("drift_speed", 0.008 + float(vi % 3) * 0.003)
			vmat.set_shader_parameter("veil_seed", float(vs[6]))
			vmat.set_shader_parameter("cloud_contrast", float(vs[7]))
			var qv := QuadMesh.new()
			qv.size = vs[1] as Vector2
			var mi := MeshInstance3D.new()
			mi.name = "SintaBacklightCorona_%d" % vi if vi < 2 else "CryoNebulaMist_%d" % vi
			mi.mesh = qv
			mi.material_override = vmat
			mi.position = vs[0] as Vector3
			mi.rotation_degrees = vs[2] as Vector3
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(mi)

		# 8 Overlapping Soft Luminous Cryo-Mist Ribbons softening the entire y=-64 equatorial shelf!
		var eq_ribbons: Array = [
			[Vector3(-7900.0, -72.0, -2550.0), Vector2(5600.0, 1280.0), 0.34, 11.2],
			[Vector3(-5400.0, -56.0, -1720.0), Vector2(5400.0, 1120.0), 0.30, 13.1],
			[Vector3(-2800.0, -48.0, -1320.0), Vector2(5200.0,  960.0), 0.26, 15.4],
			[Vector3( -650.0, -68.0, -1240.0), Vector2(3600.0,  780.0), 0.16, 17.8],
			[Vector3( 1950.0, -54.0, -1340.0), Vector2(4800.0,  920.0), 0.22, 19.3],
			[Vector3( 4500.0, -60.0, -1680.0), Vector2(5200.0, 1020.0), 0.20, 21.7],
			[Vector3( 7200.0, -72.0, -2420.0), Vector2(5400.0, 1160.0), 0.20, 24.5],
			[Vector3(-4200.0, 120.0, -1980.0), Vector2(7600.0, 1480.0), 0.18, 27.1],
		]
		for ri in range(eq_ribbons.size()):
			var er: Array = eq_ribbons[ri] as Array
			var rmat := ShaderMaterial.new()
			rmat.shader = veil_sh
			rmat.set_shader_parameter("col_outer", Color(0.02, 0.22, 0.30))
			rmat.set_shader_parameter("col_inner", Color(0.24, 0.86, 0.88))
			rmat.set_shader_parameter("opacity", float(er[2]))
			rmat.set_shader_parameter("drift_speed", 0.020)
			rmat.set_shader_parameter("veil_seed", float(er[3]))
			rmat.set_shader_parameter("cloud_contrast", 0.58)
			var qr := QuadMesh.new()
			qr.size = er[1] as Vector2
			var rmi := MeshInstance3D.new()
			rmi.name = "SintaEquatorialMistRibbon_%d" % ri
			rmi.mesh = qr
			rmi.material_override = rmat
			rmi.position = er[0] as Vector3
			rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(rmi)

		# 2 Luminous Additive Portal-Throat Cryo-Vapor Wisps curling softly out of Front Portal edges!
		for pwi in range(2):
			var px_w: float = -196.0 if pwi == 0 else 196.0
			var pw_mat := ShaderMaterial.new()
			pw_mat.shader = veil_sh
			pw_mat.set_shader_parameter("col_outer", Color(0.04, 0.36, 0.48))
			pw_mat.set_shader_parameter("col_inner", Color(0.42, 0.96, 1.0))
			pw_mat.set_shader_parameter("opacity", 0.34)
			pw_mat.set_shader_parameter("drift_speed", 0.085)
			pw_mat.set_shader_parameter("veil_seed", 31.0 + float(pwi) * 5.7)
			pw_mat.set_shader_parameter("cloud_contrast", 0.62)
			var qpw := QuadMesh.new()
			qpw.size = Vector2(128.0, 145.0)
			var pw_mi := MeshInstance3D.new()
			pw_mi.name = "SintaPortalCryoWisp_%d" % pwi
			pw_mi.mesh = qpw
			pw_mi.material_override = pw_mat
			pw_mi.position = Vector3(px_w, 38.0, -1835.0)
			pw_mi.rotation_degrees = Vector3(0.0, 26.0 if pwi == 0 else -26.0, 0.0)
			pw_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(pw_mi)


func _build_living_mining_colony() -> void:
	var root := Node3D.new()
	root.name = "SintaLivingColony"
	add_child(root)

	# 1. 12 Sweeping Equatorial Searchlight Fans (2 per colony cluster!)
	_searchlights.clear()
	var sl_sh := Shader.new()
	sl_sh.code = SEARCHLIGHT_SHADER
	var sl_clusters: Array[float] = [-6750.0, -4600.0, -2350.0, 2350.0, 4600.0, 6750.0]
	for ci in range(sl_clusters.size()):
		var cx: float = sl_clusters[ci]
		for sub in range(2):
			var sx: float = cx + (-260.0 if sub == 0 else 260.0)
			var sz: float = _front_shelf_z(sx) + 45.0
			var piv := Node3D.new()
			piv.name = "ColonySearchlight_%d_%d" % [ci, sub]
			piv.position = Vector3(sx, -48.0, sz)
			root.add_child(piv)

			var warm: bool = ((ci + sub) % 2 == 1)
			var smat := ShaderMaterial.new()
			smat.shader = sl_sh
			smat.set_shader_parameter("beam_col", Color(1.0, 0.68, 0.26) if warm else Color(0.58, 0.94, 1.0))
			smat.set_shader_parameter("intensity", 0.18 if warm else 0.22)
			smat.set_shader_parameter("seed_p", float(ci * 2 + sub) * 1.15)

			var cm := CylinderMesh.new()
			cm.top_radius = 240.0
			cm.bottom_radius = 12.0
			cm.height = 1950.0
			cm.radial_segments = 20
			cm.cap_top = false
			cm.cap_bottom = false
			var mi := MeshInstance3D.new()
			mi.mesh = cm
			mi.material_override = smat
			mi.position = Vector3(0.0, 975.0, 0.0)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			piv.add_child(mi)

			_searchlights.append({
				"pivot": piv,
				"base_yaw": deg_to_rad(-18.0 if sx < 0.0 else 18.0),
				"base_pitch": deg_to_rad(26.0 + float(sub) * 12.0),
				"phase": float(ci * 2 + sub) * 0.92,
				"spd": 0.28 + float((ci + sub) % 3) * 0.09,
			})

	# 2. 140 Distance-Adaptive Harbor & Tower Beacons (1 single MultiMeshInstance3D!)
	var b_sh := Shader.new()
	b_sh.code = BEACON_MM_SHADER
	var b_mat := ShaderMaterial.new()
	b_mat.shader = b_sh
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	mm.mesh = qm
	mm.instance_count = 140

	var idx: int = 0
	var cluster_xs: Array[float] = [-6850.0, -4700.0, -2500.0, 2350.0, 4650.0, 6800.0]
	for ci in range(cluster_xs.size()):
		var cx: float = cluster_xs[ci]
		for _bi in range(20):
			if idx >= 120:
				break
			# Tight organic mining harbor clusters with varied elevations (ZERO uniform ruler dots!)
			var cluster_spread: float = _rng.randf_range(-420.0, 420.0) * _rng.randf_range(0.35, 1.0)
			var bx: float = cx + cluster_spread
			var rx_b: float = clampf(bx / 10000.0, -0.96, 0.96)
			var z_rim: float = -5600.0 + 4600.0 * sqrt(maxf(0.08, 1.0 - rx_b * rx_b)) * 0.975
			var bz: float = z_rim + _rng.randf_range(20.0, 240.0)
			var by: float = -62.0 + _rng.randf_range(-16.0, 128.0) * _rng.randf_range(0.25, 1.0)
			var r_pick: float = _rng.randf()
			var kind_v: float = 0.15 if r_pick < 0.68 else (0.50 if r_pick < 0.88 else 0.90)
			var rate_v: float = _rng.randf_range(1.4, 2.8) if kind_v < 0.70 else _rng.randf_range(2.6, 4.2)
			var sz_v: float = _rng.randf_range(5.5, 13.5) if kind_v < 0.70 else _rng.randf_range(7.0, 14.5)
			mm.set_instance_transform(idx, Transform3D(Basis.IDENTITY, Vector3(bx, by, bz)))
			mm.set_instance_custom_data(idx, Color(kind_v, _rng.randf_range(0.0, TAU), rate_v, sz_v))
			idx += 1

	# 20 sequential pulsing Front Portal approach-lead strobes (z = -1550..-1950!)
	for pi in range(10):
		var frac: float = float(pi) / 9.0
		var pz: float = lerpf(-1550.0, -1950.0, frac)
		var phase_seq: float = frac * 5.2
		for side_i in range(2):
			if idx >= 140:
				break
			var px: float = -168.0 if side_i == 0 else 168.0
			var py: float = -34.0 if (pi % 2 == 0) else 142.0
			mm.set_instance_transform(idx, Transform3D(Basis.IDENTITY, Vector3(px, py, pz)))
			mm.set_instance_custom_data(idx, Color(0.50, phase_seq, 6.2, 8.5))
			idx += 1

	var b_mmi := MultiMeshInstance3D.new()
	b_mmi.name = "ColonyHarborBeacons"
	b_mmi.multimesh = mm
	b_mmi.material_override = b_mat
	b_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	b_mmi.custom_aabb = AABB(Vector3(-9000.0, -400.0, -8000.0), Vector3(18000.0, 1200.0, 8000.0))
	root.add_child(b_mmi)

	# 3. 12 Animated AAA Ore-Hauler / Colony Barge Ships (reusing high-detail GLBs!)
	_barges.clear()
	var sc: Node = _get_autoload("ShipCatalog")
	if sc == null or not sc.has_method("instantiate_glb"):
		return
	var barge_specs: Array = [
		# Lane 0: 6 Equatorial Shelf Convoy Ore-Haulers
		{"lane": 0, "glb": BARGE_GLBS[0], "ext": 94.0, "t": 0.08, "spd": 0.011, "y_off": 24.0, "z_off": 320.0},
		{"lane": 0, "glb": BARGE_GLBS[1], "ext": 72.0, "t": 0.24, "spd": 0.013, "y_off": -22.0, "z_off": 480.0},
		{"lane": 0, "glb": BARGE_GLBS[0], "ext": 96.0, "t": 0.43, "spd": 0.010, "y_off": 58.0, "z_off": 390.0},
		{"lane": 0, "glb": BARGE_GLBS[4], "ext": 42.0, "t": 0.58, "spd": 0.016, "y_off": 14.0, "z_off": 290.0},
		{"lane": 0, "glb": BARGE_GLBS[1], "ext": 74.0, "t": 0.76, "spd": 0.012, "y_off": -32.0, "z_off": 520.0},
		{"lane": 0, "glb": BARGE_GLBS[2], "ext": 38.0, "t": 0.91, "spd": 0.018, "y_off": 78.0, "z_off": 340.0},
		# Lane 1: 4 Portal-to-Atrium Mining Run Barges weaving past crystal pillars!
		{"lane": 1, "glb": BARGE_GLBS[2], "ext": 36.0, "t": 0.12, "spd": 0.022, "y_off": 22.0, "x_off": -42.0},
		{"lane": 1, "glb": BARGE_GLBS[3], "ext": 34.0, "t": 0.38, "spd": 0.024, "y_off": -12.0, "x_off": 48.0},
		{"lane": 1, "glb": BARGE_GLBS[4], "ext": 38.0, "t": 0.64, "spd": 0.020, "y_off": 32.0, "x_off": -28.0},
		{"lane": 1, "glb": BARGE_GLBS[1], "ext": 56.0, "t": 0.86, "spd": 0.018, "y_off": 8.0, "x_off": 34.0},
		# Lane 2: 2 Atrium Gantry Maintenance Tugs
		{"lane": 2, "glb": BARGE_GLBS[3], "ext": 30.0, "t": 0.25, "spd": 0.085, "y_off": 245.0, "r": 310.0},
		{"lane": 2, "glb": BARGE_GLBS[2], "ext": 32.0, "t": 0.75, "spd": 0.075, "y_off": 295.0, "r": 255.0},
	]
	var thr_mat := StandardMaterial3D.new()
	thr_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	thr_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	thr_mat.albedo_color = Color(0.36, 0.88, 1.0)
	thr_mat.emission_enabled = true
	thr_mat.emission = Color(0.28, 0.86, 1.0)
	thr_mat.emission_energy_multiplier = 4.2

	for bi in range(barge_specs.size()):
		var bs: Dictionary = barge_specs[bi] as Dictionary
		var glb_p: String = str(bs["glb"])
		if not ResourceLoader.exists(glb_p):
			continue
		var bn: Node3D = sc.call("instantiate_glb", glb_p, float(bs["ext"]), 0.0, false) as Node3D
		if bn == null:
			continue
		bn.name = "ColonyBarge_%d" % bi
		_disable_shadows_rec(bn)
		# Subtle compact stern thruster core glow (tucked flush against aft engine hull)
		var thr_m := SphereMesh.new()
		thr_m.radius = clampf(float(bs["ext"]) * 0.026, 0.9, 2.4)
		thr_m.height = thr_m.radius * 2.0
		thr_m.radial_segments = 12
		thr_m.rings = 8
		var tmi := MeshInstance3D.new()
		tmi.mesh = thr_m
		tmi.material_override = thr_mat
		tmi.position = Vector3(0.0, 0.0, float(bs["ext"]) * 0.30)
		tmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bn.add_child(tmi)
		root.add_child(bn)
		var entry: Dictionary = bs.duplicate()
		entry["node"] = bn
		_barges.append(entry)
	_update_barges(0.001)


func _eval_barge_lane(bs: Dictionary, t_raw: float) -> Vector3:
	var lane: int = int(bs["lane"])
	var t: float = fposmod(t_raw, 1.0)
	if lane == 0:
		# Sweeping front equatorial shelf convoy arc across the 20km horizon!
		var ang: float = t * TAU
		var x: float = sin(ang) * 7850.0
		var z_base: float = _front_shelf_z(x) + float(bs.get("z_off", 360.0)) + (420.0 if cos(ang) < 0.0 else 0.0)
		var y: float = -48.0 + float(bs.get("y_off", 20.0)) + sin(ang * 3.0) * 32.0
		return Vector3(x, y, z_base)
	elif lane == 1:
		# Portal-to-Atrium Mining Run (smooth closed figure-loop deeper along Spine & Atrium!)
		var u: float = sin(t * TAU)
		var side_sign: float = 1.0 if cos(t * TAU) >= 0.0 else -1.0
		var z: float = lerpf(-2250.0, -6150.0, 0.5 + 0.5 * u)
		var in_atr: float = exp(-pow((z + 5600.0) / 520.0, 2.0))
		var x: float = float(bs.get("x_off", 30.0)) * side_sign + side_sign * in_atr * 145.0
		var y: float = 54.0 + float(bs.get("y_off", 10.0)) + in_atr * 34.0
		return Vector3(x, y, z)
	else:
		# Atrium Gantry Maintenance Tugs orbiting smoothly below overhead gantries!
		var ang: float = t * TAU
		var r: float = float(bs.get("r", 280.0))
		var x: float = cos(ang) * r
		var z: float = -5600.0 + sin(ang) * (r * 0.85)
		var y: float = float(bs.get("y_off", 265.0)) + sin(ang * 2.0) * 18.0
		return Vector3(x, y, z)


func _update_barges(dt: float) -> void:
	for bs in _barges:
		var bn: Node3D = bs.get("node", null) as Node3D
		if bn == null or not is_instance_valid(bn):
			continue
		var nt: float = fposmod(float(bs["t"]) + float(bs["spd"]) * dt, 1.0)
		bs["t"] = nt
		var p0: Vector3 = _eval_barge_lane(bs, nt)
		var p1: Vector3 = _eval_barge_lane(bs, nt + 0.004)
		bn.position = p0
		var fwd: Vector3 = p1 - p0
		if fwd.length_squared() > 0.01:
			bn.look_at(p0 + fwd.normalized() * 60.0, Vector3.UP)


func _build_finalizer_barrage_lights() -> void:
	_barrage_lights.clear()
	_finalizer_lances.clear()
	for i in range(3):
		var lt := OmniLight3D.new()
		lt.name = "FinalizerImpactFlash_%d" % i
		lt.light_color = Color(0.24, 1.0, 0.38)
		lt.light_energy = 0.0
		lt.omni_range = 2400.0
		lt.light_volumetric_fog_energy = 0.0
		lt.shadow_enabled = false
		add_child(lt)
		_barrage_lights.append({"light": lt, "t": 0.0})

	# 6 Pooled Long-Range Dreadnought Heavy Emerald Turbolaser Lances (clearly visible across 13km wide establishing shot!)
	var core_mat := StandardMaterial3D.new()
	core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	core_mat.albedo_color = Color(0.82, 1.0, 0.86)
	core_mat.emission_enabled = true
	core_mat.emission = Color(0.75, 1.0, 0.82)
	core_mat.emission_energy_multiplier = 4.8

	var glow_mat := StandardMaterial3D.new()
	glow_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	glow_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	glow_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	glow_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	glow_mat.albedo_color = Color(0.18, 1.0, 0.34, 0.62)
	glow_mat.emission_enabled = true
	glow_mat.emission = Color(0.18, 1.0, 0.34)
	glow_mat.emission_energy_multiplier = 3.6

	var c_in := CylinderMesh.new()
	c_in.top_radius = 6.5
	c_in.bottom_radius = 6.5
	c_in.height = 560.0
	c_in.radial_segments = 10
	var c_out := CylinderMesh.new()
	c_out.top_radius = 18.0
	c_out.bottom_radius = 18.0
	c_out.height = 640.0
	c_out.radial_segments = 12

	for li in range(6):
		var holder := Node3D.new()
		holder.name = "FinalizerTurboLance_%d" % li
		holder.visible = false
		var mi_in := MeshInstance3D.new()
		mi_in.mesh = c_in
		mi_in.material_override = core_mat
		mi_in.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		mi_in.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(mi_in)
		var mi_out := MeshInstance3D.new()
		mi_out.mesh = c_out
		mi_out.material_override = glow_mat
		mi_out.rotation_degrees = Vector3(90.0, 0.0, 0.0)
		mi_out.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(mi_out)
		add_child(holder)
		_finalizer_lances.append({"node": holder, "active": false, "pos": Vector3.ZERO, "vel": Vector3.ZERO, "life": 0.0})


func _build_cryo_slipstreams() -> void:
	var root := Node3D.new()
	root.name = "SintaCryoSlipstreams"
	add_child(root)
	_slipstreams.clear()

	var slip_sh: Shader = ResourceLoader.load(SLIP_SH_PATH) as Shader if ResourceLoader.exists(SLIP_SH_PATH) else null

	# 14 Pressurized Cryo-Vent Slipstream Boost Drafts:
	# 3 Spine + 3 Port + 3 Starboard + 2 Upper Gallery + 3 Vertical Atrium Skylight Chimneys!
	var vent_defs: Array = []
	for f_sp in [0.22, 0.42, 0.78]:
		var s0: Dictionary = _sample_route_pt(0, f_sp - 0.028)
		var s1: Dictionary = _sample_route_pt(0, f_sp + 0.028)
		vent_defs.append({"a": s0["pos"], "b": s1["pos"], "r": 46.0, "one_way": false})
	for f_po in [0.22, 0.46, 0.68]:
		var p0: Dictionary = _sample_route_pt(1, f_po - 0.036)
		var p1: Dictionary = _sample_route_pt(1, f_po + 0.036)
		vent_defs.append({"a": p0["pos"], "b": p1["pos"], "r": 42.0, "one_way": false})
	for f_st in [0.22, 0.46, 0.68]:
		var t0: Dictionary = _sample_route_pt(2, f_st - 0.036)
		var t1: Dictionary = _sample_route_pt(2, f_st + 0.036)
		vent_defs.append({"a": t0["pos"], "b": t1["pos"], "r": 42.0, "one_way": false})
	for f_up in [0.28, 0.72]:
		var u0: Dictionary = _sample_route_pt(3, f_up - 0.055)
		var u1: Dictionary = _sample_route_pt(3, f_up + 0.055)
		vent_defs.append({"a": u0["pos"], "b": u1["pos"], "r": 38.0, "one_way": false})
	# 3 Updraft Slipstreams shooting straight UP the 3 Skylight Chimneys!
	vent_defs.append({"a": Vector3(-210.0, 200.0, -5740.0), "b": Vector3(-280.0, 740.0, -5835.0), "r": 54.0, "one_way": true})
	vent_defs.append({"a": Vector3( 235.0, 200.0, -5650.0), "b": Vector3( 305.0, 720.0, -5735.0), "r": 52.0, "one_way": true})
	vent_defs.append({"a": Vector3(  26.0, 200.0, -5790.0), "b": Vector3(  52.0, 730.0, -5905.0), "r": 50.0, "one_way": true})

	for vi in range(vent_defs.size()):
		var vd: Dictionary = vent_defs[vi] as Dictionary
		var pa: Vector3 = vd["a"] as Vector3
		var pb: Vector3 = vd["b"] as Vector3
		var rad: float = float(vd["r"])
		if slip_sh != null:
			var smat := ShaderMaterial.new()
			smat.shader = slip_sh
			smat.set_shader_parameter("mist_col", Color(0.22, 0.86, 1.0))
			smat.set_shader_parameter("streak_col", Color(0.84, 0.98, 1.0))
			smat.set_shader_parameter("flow_speed", 2.8 if bool(vd["one_way"]) else 2.4)
			smat.set_shader_parameter("intensity", 0.56 if bool(vd["one_way"]) else 0.64)
			smat.set_shader_parameter("seed_phase", float(vi) * 1.37)
			var cyl: MeshInstance3D = _make_oriented_cylinder(pb, pa, rad, rad * 0.92, smat, 24, 2)
			cyl.name = "CryoSlipstream_%d" % vi
			root.add_child(cyl)
		_slipstreams.append({
			"a": pa,
			"b": pb,
			"dir": (pb - pa).normalized(),
			"r": rad,
			"one_way": bool(vd["one_way"]),
		})


func _build_tunnel_objectives() -> void:
	var root := Node3D.new()
	root.name = "SintaObjectives"
	add_child(root)
	_relays.clear()
	_relay_branch_keys.clear()

	if not ResourceLoader.exists("res://scripts/world/extended_theaters.gd"):
		return
	var et_scr: GDScript = ResourceLoader.load("res://scripts/world/extended_theaters.gd") as GDScript
	if et_scr == null:
		return

	# 1. 3 First Order Jamming Relays tucked inside Port Branch, Starboard Branch & Upper Backlit Gallery!
	var port_mid: Dictionary = _sample_route_pt(1, 0.42)
	var stbd_mid: Dictionary = _sample_route_pt(2, 0.42)
	var upper_mid: Dictionary = _sample_route_pt(3, 0.24)

	var relay_specs: Array = [
		{"name": "FO JAMMING RELAY - PORT", "pos": (port_mid["pos"] as Vector3) + Vector3(0.0, -24.0, 0.0), "branch": "port"},
		{"name": "FO JAMMING RELAY - STARBOARD", "pos": (stbd_mid["pos"] as Vector3) + Vector3(0.0, -24.0, 0.0), "branch": "starboard"},
		{"name": "FO JAMMING RELAY - UPPER GALLERY", "pos": (upper_mid["pos"] as Vector3) + Vector3(0.0, -22.0, 0.0), "branch": "upper"},
	]
	for ri in range(relay_specs.size()):
		var rs: Dictionary = relay_specs[ri] as Dictionary
		var relay: Node3D = et_scr.ReactorCoreTarget.new() as Node3D
		relay.name = "SintaJammingRelay_%d" % ri
		relay.position = rs["pos"] as Vector3
		root.add_child(relay)
		relay.call("setup_core", str(rs["name"]), "empire", 160.0, 28.0, Color(0.28, 0.92, 1.0), _vfx, false, false, false, RELAY_GLB, 52.0, 0.0)
		relay.set("is_shield_gen", true)
		relay.set("shield_gen", true)
		_disable_shadows_rec(relay)
		if relay.has_signal("core_destroyed"):
			relay.connect("core_destroyed", Callable(self, "_on_relay_destroyed"))
		_relays.append(relay)
		_relay_branch_keys.append(str(rs["branch"]))

	# 2. Shielded Central Atrium Cryo-Core suspended beneath the rear Atrium gantry!
	_atrium_core = et_scr.ReactorCoreTarget.new() as Node3D
	_atrium_core.name = "SintaAtriumCryoCore"
	_atrium_core.position = Vector3(50.0, 224.0, -5780.0)
	root.add_child(_atrium_core)
	_atrium_core.call("setup_core", "ATRIUM CRYO-CORE", "empire", 260.0, 38.0, Color(0.20, 0.94, 1.0), _vfx, true, false, false, RELAY_GLB, 74.0, 0.0)
	_disable_shadows_rec(_atrium_core)
	# Heavy structural durasteel gantry mooring struts + cyan reactor core illumination
	var strut_mat := StandardMaterial3D.new()
	strut_mat.albedo_color = Color(0.18, 0.22, 0.28)
	strut_mat.metallic = 0.78
	strut_mat.roughness = 0.38
	for sx in [-22.0, 22.0]:
		var s_mesh := CylinderMesh.new()
		s_mesh.top_radius = 4.2
		s_mesh.bottom_radius = 5.0
		s_mesh.height = 175.0
		s_mesh.radial_segments = 16
		var smi := MeshInstance3D.new()
		smi.mesh = s_mesh
		smi.material_override = strut_mat
		smi.position = Vector3(sx, 102.0, 0.0)
		smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_atrium_core.add_child(smi)
	var core_glow_lt := OmniLight3D.new()
	core_glow_lt.light_color = Color(0.22, 0.94, 1.0)
	core_glow_lt.light_energy = 18.0
	core_glow_lt.omni_range = 320.0
	core_glow_lt.light_volumetric_fog_energy = 0.0
	core_glow_lt.shadow_enabled = false
	core_glow_lt.position = Vector3(0.0, 12.0, 38.0)
	_atrium_core.add_child(core_glow_lt)
	if _atrium_core.has_signal("core_destroyed"):
		_atrium_core.connect("core_destroyed", Callable(self, "_on_atrium_core_destroyed"))
	if _atrium_core.has_signal("shielded_hit_blocked"):
		_atrium_core.connect("shielded_hit_blocked", func(_m: String):
			notice_requested.emit("CRYO-CORE SHIELDED - DESTROY AT LEAST 2 TUNNEL JAMMING RELAYS!", Color(1.0, 0.72, 0.24), 3.4)
		)

	# 3. Patrolling Exterior First Order Raider Corvette sweeping the Equatorial Colony Docks!
	_raider_corvette = et_scr.ReactorCoreTarget.new() as Node3D
	_raider_corvette.name = "SintaRaiderCorvette"
	_raider_corvette.position = Vector3(1450.0, 155.0, -980.0)
	root.add_child(_raider_corvette)
	_raider_corvette.call("setup_core", "FO RAIDER CORVETTE", "empire", 420.0, 52.0, Color(0.28, 1.0, 0.42), _vfx, false, false, false, RAIDER_GLB, 168.0, 0.0)
	_disable_shadows_rec(_raider_corvette)
	if _raider_corvette.has_signal("core_destroyed"):
		_raider_corvette.connect("core_destroyed", Callable(self, "_on_raider_destroyed"))


func _build_chevron_mesh() -> ArrayMesh:
	# Clean upright 3D holographic double-chevron gate arrows (vertical X-Y + horizontal X-Z cross-ribs, readable from ALL angles!)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ci in range(2):
		var z_off: float = float(ci) * 20.0 - 10.0
		var w: float = 28.0
		var thick: float = 6.2
		# Vertical upright chevron pointing forward (-Z) with two tilted wings along +/-Y!
		var tip := Vector3(0.0, 0.0, z_off - 16.0)
		var tip_in := Vector3(0.0, 0.0, z_off - 16.0 + thick * 1.55)
		var u_out := Vector3(0.0, w * 0.85, z_off + 10.0)
		var u_in := Vector3(0.0, w * 0.85 - thick * 1.15, z_off + 10.0 + thick * 0.75)
		var d_out := Vector3(0.0, -w * 0.85, z_off + 10.0)
		var d_in := Vector3(0.0, -w * 0.85 + thick * 1.15, z_off + 10.0 + thick * 0.75)
		var l_out := Vector3(-w, 0.0, z_off + 10.0)
		var l_in := Vector3(-w + thick * 1.15, 0.0, z_off + 10.0 + thick * 0.75)
		var r_out := Vector3(w, 0.0, z_off + 10.0)
		var r_in := Vector3(w - thick * 1.15, 0.0, z_off + 10.0 + thick * 0.75)
		var quads: Array = [
			[tip, l_out, l_in, tip_in],
			[tip, tip_in, r_in, r_out],
			[tip, u_out, u_in, tip_in],
			[tip, tip_in, d_in, d_out],
		]
		for q in quads:
			var v0: Vector3 = q[0] as Vector3
			var v1: Vector3 = q[1] as Vector3
			var v2: Vector3 = q[2] as Vector3
			var v3: Vector3 = q[3] as Vector3
			st.set_uv(Vector2(float(ci) * 0.5, 0.0))
			st.add_vertex(v0)
			st.set_uv(Vector2(float(ci) * 0.5 + 0.5, 0.0))
			st.add_vertex(v1)
			st.set_uv(Vector2(float(ci) * 0.5 + 0.5, 1.0))
			st.add_vertex(v2)
			st.set_uv(Vector2(float(ci) * 0.5, 0.0))
			st.add_vertex(v0)
			st.set_uv(Vector2(float(ci) * 0.5 + 0.5, 1.0))
			st.add_vertex(v2)
			st.set_uv(Vector2(float(ci) * 0.5, 1.0))
			st.add_vertex(v3)
	st.generate_normals()
	return st.commit()


func _build_junction_chevrons_and_apex_beacons() -> void:
	var root := Node3D.new()
	root.name = "SintaDiegeticWayfinding"
	add_child(root)
	_junction_chevrons.clear()

	# 1. 5-Way Holographic Junction Chevrons (shift cyan <-> amber based on active relays!)
	var chev_mesh: ArrayMesh = _build_chevron_mesh()
	var chev_sh := Shader.new()
	chev_sh.code = HOLO_CHEVRON_SHADER
	var chev_specs: Array = [
		{"pos": Vector3(-535.0, 74.0, -5520.0), "aim": Vector3(-1150.0, 74.0, -5340.0), "key": "port"},
		{"pos": Vector3( 535.0, 74.0, -5500.0), "aim": Vector3( 1150.0, 74.0, -5330.0), "key": "starboard"},
		{"pos": Vector3(   0.0, 215.0, -4920.0), "aim": Vector3(    0.0, 265.0, -4300.0), "key": "upper"},
		{"pos": Vector3(   0.0, 92.0, -6190.0), "aim": Vector3(    0.0,  92.0, -6800.0), "key": "rear"},
		{"pos": Vector3(   0.0, 92.0, -4960.0), "aim": Vector3(    0.0,  92.0, -5580.0), "key": "atrium"},
	]
	for ci in range(chev_specs.size()):
		var cs: Dictionary = chev_specs[ci] as Dictionary
		var cmat := ShaderMaterial.new()
		cmat.shader = chev_sh
		cmat.set_shader_parameter("holo_col", Color(1.0, 0.62, 0.16))
		cmat.set_shader_parameter("intensity", 1.75)
		var mi := MeshInstance3D.new()
		mi.name = "JunctionChevron_%d" % ci
		mi.mesh = chev_mesh
		mi.material_override = cmat
		mi.position = cs["pos"] as Vector3
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(mi)
		mi.look_at(cs["aim"] as Vector3, Vector3.UP)
		_junction_chevrons.append({
			"node": mi,
			"mat": cmat,
			"key": str(cs["key"]),
			"base_y": (cs["pos"] as Vector3).y,
			"phase": float(ci) * 1.1,
		})

	# 2. 24 Recessed Curved-Branch Apex Beacons (1 MultiMeshInstance3D: 12 Port + 12 Starboard!)
	var b_sh := Shader.new()
	b_sh.code = BEACON_MM_SHADER
	var b_mat := ShaderMaterial.new()
	b_mat.shader = b_sh
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	mm.mesh = qm
	mm.instance_count = 24

	var bi: int = 0
	for route_i in [1, 2]:
		var side_sign: float = -1.0 if route_i == 1 else 1.0
		for k in range(12):
			var frac: float = lerpf(0.14, 0.86, float(k) / 11.0)
			var smp: Dictionary = _sample_route_pt(route_i, frac)
			var cp: Vector3 = smp["pos"] as Vector3
			var dir: Vector3 = smp["dir"] as Vector3
			var right_v: Vector3 = dir.cross(Vector3.UP).normalized()
			# Outer curve wall apex marker
			var wall_p: Vector3 = cp + right_v * (side_sign * 116.0) + Vector3(0.0, 12.0 if (k % 2 == 0) else -18.0, 0.0)
			mm.set_instance_transform(bi, Transform3D(Basis.IDENTITY, wall_p))
			var col_k: float = 0.15 if (k % 2 == 0) else 0.50
			mm.set_instance_custom_data(bi, Color(col_k, float(k) * 0.65, 5.2, 7.5))
			bi += 1

	var ap_mmi := MultiMeshInstance3D.new()
	ap_mmi.name = "CurvedBranchApexBeacons"
	ap_mmi.multimesh = mm
	ap_mmi.material_override = b_mat
	ap_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ap_mmi.custom_aabb = AABB(Vector3(-7000.0, -200.0, -6500.0), Vector3(14000.0, 600.0, 4500.0))
	root.add_child(ap_mmi)


func _build_destructible_crystals() -> void:
	var root := Node3D.new()
	root.name = "SintaDestructibleCrystals"
	add_child(root)
	_stalactites.clear()
	_ice_plugs.clear()

	var sc: Node = _get_autoload("ShipCatalog")
	if sc == null or not sc.has_method("instantiate_glb"):
		return

	# 1. 6 Sculpted Hanging Crystal Stalactites (118m fangs buried 38m deep into arched tunnel ceilings -> ZERO floating gap!)
	if ResourceLoader.exists(STALACTITE_GLB):
		var st_specs: Array = [
			{"route": 0, "frac": 0.25, "x_off": -56.0, "y_off": 134.0},
			{"route": 0, "frac": 0.74, "x_off":  62.0, "y_off": 134.0},
			{"route": 1, "frac": 0.30, "x_off": -24.0, "y_off": 122.0},
			{"route": 1, "frac": 0.58, "x_off":  30.0, "y_off": 120.0},
			{"route": 2, "frac": 0.32, "x_off":  26.0, "y_off": 122.0},
			{"route": 2, "frac": 0.60, "x_off": -30.0, "y_off": 120.0},
		]
		for si in range(st_specs.size()):
			var ss: Dictionary = st_specs[si] as Dictionary
			var smp: Dictionary = _sample_route_pt(int(ss["route"]), float(ss["frac"]))
			var cp: Vector3 = smp["pos"] as Vector3
			var dir: Vector3 = smp["dir"] as Vector3
			var right_v: Vector3 = dir.cross(Vector3.UP).normalized()
			var wpos: Vector3 = cp + right_v * float(ss["x_off"]) + Vector3(0.0, float(ss["y_off"]), 0.0)
			var mesh_n: Node3D = sc.call("instantiate_glb", STALACTITE_GLB, 118.0, float(si) * 62.0, false) as Node3D
			if mesh_n == null:
				continue
			_apply_ice_mat_rec(mesh_n, _prop_ice_mat if _prop_ice_mat != null else _glacier_ice_mat)
			_disable_shadows_rec(mesh_n)
			var prop := SintaCrystalPropTarget.new()
			prop.name = "HangingStalactite_%d" % si
			prop.position = wpos
			root.add_child(prop)
			prop.setup_prop("ICE STALACTITE", 45.0, 28.0, true, cp.y - 84.0, _vfx, mesh_n)
			prop.prop_shattered.connect(Callable(self, "_on_crystal_prop_shattered"))
			_stalactites.append(prop)

	# 2. 3 Sculpted Shatterable Crystal Ice-Plug Barriers (~60% bore coverage -> thread the gap OR blast straight through!)
	if ResourceLoader.exists(ICE_PLUG_GLB):
		var pl_specs: Array = [
			{"route": 0, "frac": 0.34, "side": -52.0, "ext": 162.0},
			{"route": 1, "frac": 0.50, "side": -38.0, "ext": 146.0},
			{"route": 2, "frac": 0.52, "side":  38.0, "ext": 146.0},
		]
		for pi in range(pl_specs.size()):
			var ps: Dictionary = pl_specs[pi] as Dictionary
			var smp: Dictionary = _sample_route_pt(int(ps["route"]), float(ps["frac"]))
			var cp: Vector3 = smp["pos"] as Vector3
			var dir: Vector3 = smp["dir"] as Vector3
			var right_v: Vector3 = dir.cross(Vector3.UP).normalized()
			var wpos: Vector3 = cp + right_v * float(ps["side"])
			var mesh_n: Node3D = sc.call("instantiate_glb", ICE_PLUG_GLB, float(ps["ext"]), 0.0, false) as Node3D
			if mesh_n == null:
				continue
			_apply_ice_mat_rec(mesh_n, _prop_ice_mat if _prop_ice_mat != null else _glacier_ice_mat)
			_disable_shadows_rec(mesh_n)
			var prop := SintaCrystalPropTarget.new()
			prop.name = "IcePlugBarrier_%d" % pi
			prop.position = wpos
			root.add_child(prop)
			prop.look_at(wpos + dir * 60.0, Vector3.UP)
			prop.setup_prop("ICE-PLUG BARRIER", 75.0, 48.0, false, cp.y - 80.0, _vfx, mesh_n)
			prop.prop_shattered.connect(Callable(self, "_on_crystal_prop_shattered"))
			_ice_plugs.append(prop)


func _on_relay_destroyed(_core_name: String, _wp: Vector3) -> void:
	_relays_destroyed += 1
	ticket_delta_requested.emit("empire", 10)
	var fa: Node = _get_autoload("FlightAudio")
	if fa != null and fa.has_method("play_sfx"):
		fa.call("play_sfx", "shield_break", -6.0)
	if _relays_destroyed >= 2 and not _core_shield_dropped:
		_core_shield_dropped = true
		if _atrium_core != null and is_instance_valid(_atrium_core) and _atrium_core.has_method("set_shielded"):
			_atrium_core.call("set_shielded", false)
		notice_requested.emit("ATRIUM CRYO-CORE SHIELD COLLAPSED - DESTROY THE CORE!", Color(0.28, 0.96, 1.0), 4.6)
	else:
		notice_requested.emit("FIRST ORDER JAMMING RELAY DESTROYED (%d/3)" % _relays_destroyed, Color(0.32, 0.95, 1.0), 3.4)


func _on_atrium_core_destroyed(_core_name: String, wp: Vector3) -> void:
	ticket_delta_requested.emit("empire", 25)
	if _vfx != null and _vfx.has_method("spawn_explosion"):
		_vfx.call("spawn_explosion", wp, 14.5, Color(0.24, 0.96, 1.0), true)
		_vfx.call("spawn_explosion", wp + Vector3(45.0, 22.0, -30.0), 9.5, Color(0.72, 0.98, 1.0), false)
		_vfx.call("spawn_explosion", wp + Vector3(-45.0, -24.0, 32.0), 9.5, Color(0.18, 0.84, 1.0), false)
	if _vfx != null and _vfx.has_method("spawn_shield_ripple"):
		_vfx.call("spawn_shield_ripple", wp, Vector3.UP, 240.0, Color(0.30, 0.96, 1.0))
	var fa: Node = _get_autoload("FlightAudio")
	if fa != null and fa.has_method("play_sfx"):
		fa.call("play_sfx", "exp_capital", -4.0)
	notice_requested.emit("ATRIUM CRYO-CORE DESTROYED! FIRST ORDER GRID COLLAPSING!", Color(0.32, 1.0, 0.72), 5.0)


func _on_raider_destroyed(_core_name: String, _wp: Vector3) -> void:
	ticket_delta_requested.emit("empire", 18)
	notice_requested.emit("FIRST ORDER RAIDER CORVETTE DESTROYED!", Color(0.36, 1.0, 0.56), 4.2)


func _on_crystal_prop_shattered(prop: Node3D, by_player: bool) -> void:
	if not (prop is SintaCrystalPropTarget):
		return
	var cp := prop as SintaCrystalPropTarget
	if not cp.is_stalactite and by_player:
		notice_requested.emit("ICE-PLUG BARRIER SHATTERED - TUNNEL CLEAR!", Color(0.34, 0.96, 1.0), 2.8)


func _dist_to_route(world_pos: Vector3, route: Dictionary) -> Dictionary:
	var pts: Array = route["pts"] as Array
	var best_d2: float = 1.0e18
	var best_pt: Vector3 = world_pos
	var best_dir: Vector3 = Vector3.FORWARD
	for i in range(pts.size() - 1):
		var a: Vector3 = pts[i] as Vector3
		var b: Vector3 = pts[i + 1] as Vector3
		var ab: Vector3 = b - a
		var ab2: float = maxf(0.001, ab.length_squared())
		var t: float = clampf((world_pos - a).dot(ab) / ab2, 0.0, 1.0)
		var q: Vector3 = a + ab * t
		var d2: float = world_pos.distance_squared_to(q)
		if d2 < best_d2:
			best_d2 = d2
			best_pt = q
			best_dir = ab.normalized()
	return {"pt": best_pt, "dir": best_dir, "dist": sqrt(best_d2)}


func get_tunnel_factor(world_pos: Vector3) -> float:
	# 1. Central Cathedral Ice Atrium ellipsoid
	var dx_a: float = world_pos.x / 740.0
	var dz_a: float = (world_pos.z + 5600.0) / 680.0
	var r_a: float = sqrt(dx_a * dx_a + dz_a * dz_a)
	var tf: float = 0.0
	if r_a < 1.15 and world_pos.y > -72.0 and world_pos.y < 525.0:
		var y_k: float = clampf(minf((world_pos.y + 72.0) / 45.0, (525.0 - world_pos.y) / 65.0), 0.0, 1.0)
		tf = maxf(tf, clampf((1.15 - r_a) / 0.25, 0.0, 1.0) * y_k)

	# 2. All 4 Pure-Ice Tunnel Tubes (Spine, Port, Starboard, Upper Gallery)
	for r in _routes:
		var info: Dictionary = _dist_to_route(world_pos, r)
		var pt: Vector3 = info["pt"] as Vector3
		var hw: float = float(r["hw"])
		var hh: float = float(r["hh"])
		var dv: Vector3 = world_pos - pt
		var rn: float = sqrt(pow(dv.x / hw, 2.0) + pow(dv.y / hh, 2.0) + pow(dv.z / hw, 2.0))
		if rn < 1.25:
			tf = maxf(tf, clampf((1.25 - rn) / 0.35, 0.0, 1.0))

	return clampf(tf, 0.0, 1.0)


func sample_corridor_steer(pos: Vector3, fwd: Vector3) -> Vector3:
	# Inside wide-open Atrium dome, only gently keep below vault ceiling & above floor!
	var dx_a: float = pos.x / 660.0
	var dz_a: float = (pos.z + 5600.0) / 600.0
	if (dx_a * dx_a + dz_a * dz_a) < 1.0 and pos.y > -60.0 and pos.y < 495.0:
		var atr_s := Vector3.ZERO
		if pos.y < 22.0:
			atr_s.y += clampf((22.0 - pos.y) / 40.0, 0.0, 0.75)
		elif pos.y > 410.0:
			atr_s.y -= clampf((pos.y - 410.0) / 55.0, 0.0, 0.75)
		return atr_s

	var best_rn: float = 999.0
	var best_pt: Vector3 = pos
	var best_dir: Vector3 = fwd
	var best_hw: float = 150.0
	var best_hh: float = 96.0
	for r in _routes:
		var info: Dictionary = _dist_to_route(pos, r)
		var pt: Vector3 = info["pt"] as Vector3
		var hw: float = float(r["hw"])
		var hh: float = float(r["hh"])
		var dv: Vector3 = pos - pt
		var rn: float = sqrt(pow(dv.x / hw, 2.0) + pow(dv.y / hh, 2.0) + pow(dv.z / hw, 2.0))
		if rn < best_rn:
			best_rn = rn
			best_pt = pt
			best_dir = info["dir"] as Vector3
			best_hw = hw
			best_hh = hh

	if best_rn > 1.20:
		return Vector3.ZERO

	# Align tangent along whichever direction the fighter is already flying through the bore
	var tang: Vector3 = best_dir if best_dir.dot(fwd) >= 0.0 else (-best_dir)
	var to_c: Vector3 = best_pt - pos
	var off_horiz: Vector3 = Vector3(to_c.x, 0.0, to_c.z)
	var off_y: float = to_c.y
	var steer := Vector3.ZERO
	var h_ratio: float = off_horiz.length() / maxf(1.0, best_hw)
	if h_ratio > 0.44:
		steer += off_horiz.normalized() * clampf((h_ratio - 0.44) * 1.85, 0.0, 1.15)
	var y_ratio: float = absf(off_y) / maxf(1.0, best_hh)
	if y_ratio > 0.42:
		steer.y += signf(off_y) * clampf((y_ratio - 0.42) * 2.15, 0.0, 1.25)
	# Gentle tangent alignment prevents steep ceiling/wall dives around blind bends
	steer += tang * 0.24
	return steer


func is_near_atrium_pillar(pos: Vector3, radius_margin: float = 120.0) -> bool:
	if pos.y < -65.0 or pos.y > 515.0:
		return false
	for pd in ATRIUM_PILLARS:
		var pp: Vector3 = pd["pos"] as Vector3
		var dx: float = pos.x - pp.x
		var dz: float = pos.z - pp.z
		var rr: float = float(pd["r"]) + radius_margin
		if (dx * dx + dz * dz) <= rr * rr:
			return true
	return false


func get_extra_subsystems() -> Array[Node3D]:
	var out: Array[Node3D] = []
	for r in _relays:
		if r != null and is_instance_valid(r) and bool(r.get("alive")):
			out.append(r)
	if _atrium_core != null and is_instance_valid(_atrium_core) and bool(_atrium_core.get("alive")):
		out.append(_atrium_core)
	if _raider_corvette != null and is_instance_valid(_raider_corvette) and bool(_raider_corvette.get("alive")):
		out.append(_raider_corvette)
	return out


func get_radar_entries() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for r in _relays:
		if r != null and is_instance_valid(r) and bool(r.get("alive")):
			out.append({"node": r, "team": "enemy", "label": str(r.get("display_name"))})
	if _atrium_core != null and is_instance_valid(_atrium_core) and bool(_atrium_core.get("alive")):
		out.append({"node": _atrium_core, "team": "capital", "label": "ATRIUM CRYO-CORE"})
	if _raider_corvette != null and is_instance_valid(_raider_corvette) and bool(_raider_corvette.get("alive")):
		out.append({"node": _raider_corvette, "team": "capital", "label": "FO RAIDER CORVETTE"})
	return out


func _step_mining_cutters() -> void:
	for mc in _mining_cutters:
		var piv: Node3D = mc["pivot"] as Node3D
		var imp: Node3D = mc["impact"] as Node3D
		if piv == null or not is_instance_valid(piv):
			continue
		var ph: float = float(mc["phase"])
		var osc: float = float(mc["osc_rad"])
		var ax: float = sin(_elapsed * 0.72 + ph) * osc
		var az: float = cos(_elapsed * 0.54 + ph * 1.3) * osc * 0.65
		var base_b: Basis = mc["base_basis"] as Basis
		piv.transform.basis = (base_b * Basis.from_euler(Vector3(ax, 0.0, az))).orthonormalized()
		if imp != null and is_instance_valid(imp):
			var tip_dir: Vector3 = -piv.transform.basis.y.normalized()
			var p_top: Vector3 = mc["top"] as Vector3
			var bot_y: float = float(mc["bot_y"])
			var t_hit: float = (bot_y - p_top.y) / minf(-0.1, tip_dir.y)
			imp.position = p_top + tip_dir * clampf(t_hit, 40.0, float(mc["len"]) * 1.25)


func _step_searchlights() -> void:
	for sl in _searchlights:
		var piv: Node3D = sl["pivot"] as Node3D
		if piv == null or not is_instance_valid(piv):
			continue
		var ph: float = float(sl["phase"])
		var sp: float = float(sl["spd"])
		var yaw: float = float(sl["base_yaw"]) + sin(_elapsed * sp + ph) * 0.58
		var pitch: float = float(sl["base_pitch"]) + cos(_elapsed * sp * 0.72 + ph) * 0.22
		piv.rotation = Vector3(pitch, yaw, 0.0)


func _step_finalizer_barrages(dt: float) -> void:
	# Decay transient emerald impact lights
	for bl in _barrage_lights:
		var lt: OmniLight3D = bl["light"] as OmniLight3D
		var t_left: float = float(bl["t"])
		if t_left > 0.0:
			t_left = maxf(0.0, t_left - dt)
			bl["t"] = t_left
			if lt != null and is_instance_valid(lt):
				lt.light_energy = (t_left / 0.55) * 95.0
		elif lt != null and is_instance_valid(lt) and lt.light_energy > 0.0:
			lt.light_energy = 0.0

	# Process scheduled ridge impact steam bursts
	var keep: Array[Dictionary] = []
	for imp in _pending_impacts:
		var rem: float = float(imp["t"]) - dt
		if rem <= 0.0:
			var pos: Vector3 = imp["pos"] as Vector3
			if _vfx != null and _vfx.has_method("spawn_explosion"):
				_vfx.call("spawn_explosion", pos, 6.2, Color(0.24, 0.98, 0.88), false)
			if _vfx != null and _vfx.has_method("spawn_shield_ripple"):
				_vfx.call("spawn_shield_ripple", pos, Vector3(0.3, 0.8, 0.5).normalized(), 260.0, Color(0.26, 1.0, 0.64))
			# Flash first available pooled emerald OmniLight
			for bl in _barrage_lights:
				if float(bl["t"]) <= 0.08:
					var lt: OmniLight3D = bl["light"] as OmniLight3D
					if lt != null and is_instance_valid(lt):
						lt.position = pos + Vector3(0.0, 45.0, 140.0)
						lt.light_energy = 95.0
						bl["t"] = 0.55
					break
		else:
			imp["t"] = rem
			keep.append(imp)
	_pending_impacts = keep

	# Advance active dreadnought heavy emerald turbolaser lances across space!
	for fl in _finalizer_lances:
		if not bool(fl["active"]):
			continue
		var fl_life: float = float(fl["life"]) - dt
		var fn: Node3D = fl["node"] as Node3D
		if fl_life <= 0.0:
			fl["active"] = false
			if fn != null and is_instance_valid(fn):
				fn.visible = false
		else:
			fl["life"] = fl_life
			var np: Vector3 = (fl["pos"] as Vector3) + (fl["vel"] as Vector3) * dt
			fl["pos"] = np
			if fn != null and is_instance_valid(fn):
				fn.position = np

	# Process staggered bolt launch queue (cascading Finalizer heavy battery salvo!)
	var keep_q: Array[Dictionary] = []
	for bq in _barrage_stagger_q:
		var rem_q: float = float(bq["delay"]) - dt
		if rem_q <= 0.0:
			var orig: Vector3 = bq["orig"] as Vector3
			var tgt: Vector3 = bq["tgt"] as Vector3
			var bspd: float = float(bq["spd"])
			var dir: Vector3 = (tgt - orig).normalized()
			var dist: float = orig.distance_to(tgt)
			var flight_t: float = maxf(0.18, dist / bspd)
			if _vfx != null and _vfx.has_method("fire_bolt"):
				_vfx.call("fire_bolt", orig, dir, bspd, Color(0.22, 1.0, 0.34), 1.85, 1.38, "empire", 0.0, false)
			for fl in _finalizer_lances:
				if not bool(fl["active"]):
					fl["active"] = true
					fl["pos"] = orig + dir * 260.0
					fl["vel"] = dir * bspd
					fl["life"] = flight_t
					var fn: Node3D = fl["node"] as Node3D
					if fn != null and is_instance_valid(fn):
						fn.visible = true
						fn.look_at_from_position(fl["pos"] as Vector3, tgt, Vector3.UP)
					break
			_pending_impacts.append({"pos": tgt, "t": flight_t})
		else:
			bq["delay"] = rem_q
			keep_q.append(bq)
	_barrage_stagger_q = keep_q

	# Fire staggered 3-bolt emerald heavy turbolaser salvos every 2.4 - 3.8 s!
	_barrage_cd -= dt
	if _barrage_cd <= 0.0 and _vfx != null and _vfx.has_method("fire_bolt"):
		_barrage_cd = _rng.randf_range(2.4, 3.8)
		var base_tgt: Vector3 = RIDGE_BARRAGE_TARGETS[_barrage_idx % RIDGE_BARRAGE_TARGETS.size()]
		_barrage_idx += 1
		var bolt_spd: float = 3200.0
		for bi in range(3):
			var orig: Vector3 = FINALIZER_PROW_POS + Vector3(float(bi - 1) * 115.0, float(bi) * -32.0, float(bi) * -85.0)
			var tgt: Vector3 = base_tgt + Vector3(_rng.randf_range(-210.0, 210.0), _rng.randf_range(-85.0, 85.0), _rng.randf_range(-130.0, 130.0))
			_barrage_stagger_q.append({"orig": orig, "tgt": tgt, "spd": bolt_spd, "delay": float(bi) * 0.16})

	# Occasional distant high-saddle fighter dogfight tracer exchanges for battle scale
	_ridge_tracer_cd -= dt
	if _ridge_tracer_cd <= 0.0 and _vfx != null and _vfx.has_method("fire_bolt"):
		_ridge_tracer_cd = _rng.randf_range(1.4, 2.6)
		var is_green: bool = _rng.randf() < 0.55
		var ro := Vector3(_rng.randf_range(-4200.0, 4200.0), _rng.randf_range(2200.0, 3900.0), _rng.randf_range(-5200.0, -2400.0))
		var rd := Vector3(_rng.randf_range(-1.0, 1.0), _rng.randf_range(-0.35, 0.35), _rng.randf_range(-0.6, 0.6)).normalized()
		var col: Color = Color(0.26, 1.0, 0.34) if is_green else Color(1.0, 0.24, 0.16)
		_vfx.call("fire_bolt", ro, rd, 1200.0, col, 2.2, 1.4, "empire" if is_green else "alliance", 0.0, false)


func _step_raider_corvette(dt: float, player: Node3D, all_bots: Array) -> void:
	if _raider_corvette == null or not is_instance_valid(_raider_corvette) or not bool(_raider_corvette.get("alive")):
		return
	_raider_t += dt * 0.048
	var p0 := Vector3(sin(_raider_t) * 4800.0, 165.0 + sin(_raider_t * 2.4) * 85.0, -1080.0 + cos(_raider_t * 2.0) * 380.0)
	var p1 := Vector3(sin(_raider_t + 0.02) * 4800.0, 165.0 + sin((_raider_t + 0.02) * 2.4) * 85.0, -1080.0 + cos((_raider_t + 0.02) * 2.0) * 380.0)
	var old_p: Vector3 = _raider_corvette.position
	_raider_corvette.position = p0
	if dt > 0.0001:
		_raider_corvette.set("velocity_world", (p0 - old_p) / dt)
	var fwd: Vector3 = (p1 - p0).normalized()
	if fwd.length_squared() > 0.01:
		_raider_corvette.look_at(p0 + fwd * 80.0, Vector3.UP)

	# Fire emerald defense bolts at nearby Resistance fighters!
	_raider_fire_cd -= dt
	if _raider_fire_cd <= 0.0 and _vfx != null and _vfx.has_method("fire_bolt"):
		_raider_fire_cd = 1.65
		var best_t: Node3D = null
		var best_d: float = 1650.0
		if player != null and is_instance_valid(player) and bool(player.get("alive")):
			var dp: float = p0.distance_to(player.global_position)
			if dp < best_d:
				best_d = dp
				best_t = player
		for b in all_bots:
			if b == null or not is_instance_valid(b) or not bool(b.get("alive")):
				continue
			if str(b.get("faction")) == "empire":
				continue
			var db: float = p0.distance_to((b as Node3D).global_position)
			if db < best_d:
				best_d = db
				best_t = b as Node3D
		if best_t != null:
			var aim_d: Vector3 = (best_t.global_position - p0).normalized()
			var right_v: Vector3 = fwd.cross(Vector3.UP).normalized()
			for s_x in [-14.0, 14.0]:
				_vfx.call("fire_bolt", p0 + right_v * s_x + Vector3(0.0, 8.0, 0.0), aim_d, 760.0, Color(0.24, 1.0, 0.34), 1.8, 1.3, "empire", 8.0, false)


func _step_junction_chevrons() -> void:
	var branch_active: Dictionary = {"port": false, "starboard": false, "upper": false}
	for i in range(_relays.size()):
		var r: Node3D = _relays[i]
		if r != null and is_instance_valid(r) and bool(r.get("alive")):
			branch_active[_relay_branch_keys[i]] = true
	var core_vul: bool = _core_shield_dropped and _atrium_core != null and is_instance_valid(_atrium_core) and bool(_atrium_core.get("alive"))

	for jc in _junction_chevrons:
		var mi: MeshInstance3D = jc["node"] as MeshInstance3D
		var mat: ShaderMaterial = jc["mat"] as ShaderMaterial
		if mi == null or not is_instance_valid(mi) or mat == null:
			continue
		var ph: float = float(jc["phase"])
		mi.position.y = float(jc["base_y"]) + sin(_elapsed * 2.2 + ph) * 3.8
		var key: String = str(jc["key"])
		var hot: bool = bool(branch_active.get(key, false)) or (key == "atrium" and core_vul)
		var tgt_col: Color = Color(1.0, 0.64, 0.16) if hot else Color(0.22, 0.92, 1.0)
		mat.set_shader_parameter("holo_col", tgt_col)


func _step_stalactites_and_plugs(dt: float, player: Node3D, all_bots: Array) -> void:
	for st in _stalactites:
		if st == null or not is_instance_valid(st) or not st.alive:
			continue
		if st.falling:
			st.fall_vel_y -= 145.0 * dt
			st.position.y += st.fall_vel_y * dt
			st.rotate_x(0.65 * dt)
			st.rotate_z(0.42 * dt)
			# Crush any enemy TIE caught within 85m of the falling 65m crystal fang!
			var smashed_any: bool = false
			for b in all_bots:
				if b == null or not is_instance_valid(b) or not bool(b.get("alive")):
					continue
				if str(b.get("faction")) != "empire":
					continue
				if (b as Node3D).global_position.distance_to(st.global_position) <= 85.0:
					if b.has_method("apply_hit"):
						b.call("apply_hit", 999.0, st.credit_player)
					smashed_any = true
			if smashed_any and st.credit_player:
				notice_requested.emit("CRYSTAL STALACTITE DROP - PURSUER CRUSHED!", Color(0.36, 0.98, 1.0), 3.4)
			if st.position.y <= st.floor_y:
				st.position.y = st.floor_y
				# Final impact crush check within 85m radius
				for b in all_bots:
					if b == null or not is_instance_valid(b) or not bool(b.get("alive")):
						continue
					if str(b.get("faction")) != "empire":
						continue
					if (b as Node3D).global_position.distance_to(st.global_position) <= 85.0:
						if b.has_method("apply_hit"):
							b.call("apply_hit", 999.0, st.credit_player)
				st.shatter_now(st.credit_player)
		elif player != null and is_instance_valid(player) and bool(player.get("alive")):
			# Glancing ice scrape if player brushes a hanging stalactite
			var d_st: float = player.global_position.distance_to(st.global_position)
			if d_st < 24.0 and player.has_method("apply_glancing_ice_scrape"):
				var push_n: Vector3 = (player.global_position - st.global_position).normalized()
				player.call("apply_glancing_ice_scrape", push_n, 4.0)

	if player != null and is_instance_valid(player) and bool(player.get("alive")):
		for plg in _ice_plugs:
			if plg == null or not is_instance_valid(plg) or not plg.alive:
				continue
			var d_pl: float = player.global_position.distance_to(plg.global_position)
			if d_pl < 42.0 and player.has_method("apply_glancing_ice_scrape"):
				var push_n: Vector3 = (player.global_position - plg.global_position).normalized()
				player.call("apply_glancing_ice_scrape", push_n, 6.0)


func _step_player_cryo_gameplay(dt: float, player: Node3D, all_bots: Array) -> void:
	if player == null or not is_instance_valid(player):
		return
	var ppos: Vector3 = player.global_position

	# 1. Real-time hero ship subsurface ice bounce uniform
	if _glacier_ice_mat != null:
		_glacier_ice_mat.set_shader_parameter("hero_ship_pos", ppos)
	if _prop_ice_mat != null:
		_prop_ice_mat.set_shader_parameter("hero_ship_pos", ppos)

	if not bool(player.get("alive")):
		return

	# 2. Tunnel ambient cryo-cooling bonus (supercools lasers & boost regen inside pure-ice tunnels!)
	var cur_tf: float = get_tunnel_factor(ppos)
	if player.has_method("set_env_cooling_bonus"):
		player.call("set_env_cooling_bonus", lerpf(1.0, 1.48, cur_tf))

	# 3. 14 Pressurized Cryo-Vent Slipstream Boost Drafts
	var pfwd: Vector3 = (-player.global_transform.basis.z).normalized()
	for sl in _slipstreams:
		var pa: Vector3 = sl["a"] as Vector3
		var pb: Vector3 = sl["b"] as Vector3
		var ab: Vector3 = pb - pa
		var ab2: float = maxf(0.001, ab.length_squared())
		var t: float = (ppos - pa).dot(ab) / ab2
		if t < -0.05 or t > 1.05:
			continue
		var closest: Vector3 = pa + ab * clampf(t, 0.0, 1.0)
		var rad: float = float(sl["r"]) * 1.38
		var dist: float = ppos.distance_to(closest)
		if dist <= rad and player.has_method("apply_cryo_slipstream"):
			var vdir: Vector3 = sl["dir"] as Vector3
			if not bool(sl["one_way"]) and vdir.dot(pfwd) < 0.0:
				vdir = -vdir
			var k: float = clampf(1.0 - (dist / rad) * 0.45, 0.55, 1.0)
			player.call("apply_cryo_slipstream", dt, vdir, k)
			break

	# 4. Episode IX "Lightspeed-Skip" Tunnel Exit Slingshot!
	if _slingshot_cd > 0.0:
		_slingshot_cd = maxf(0.0, _slingshot_cd - dt)
	var is_boosting: bool = bool(player.get("boost_active")) or float(player.get("boost_t")) > 0.05
	if _prev_player_tf > 0.55 and cur_tf < 0.25 and is_boosting and _slingshot_cd <= 0.0:
		_slingshot_cd = 3.5
		if player.has_method("trigger_sinta_skip_slingshot"):
			player.call("trigger_sinta_skip_slingshot", pfwd)
		notice_requested.emit("TUNNEL EXIT SLINGSHOT - MISSILE LOCKS BROKEN!", Color(0.34, 0.96, 1.0), 3.0)
	_prev_player_tf = cur_tf

	# 5. TIE Tunnel-Chase Enablement & Atrium Pillar-Bait Tight Ray!
	var player_near_pillar: bool = is_near_atrium_pillar(ppos, 120.0)
	for b in all_bots:
		if b == null or not is_instance_valid(b) or not bool(b.get("alive")):
			continue
		if str(b.get("faction")) != "empire":
			continue
		var bpos: Vector3 = (b as Node3D).global_position
		var b_tf: float = get_tunnel_factor(bpos)
		var chase_in_glacier: bool = (b_tf > 0.06) or (cur_tf > 0.12 and bpos.distance_to(ppos) < 3800.0)
		b.set("tunnel_leash_bypass", chase_in_glacier)
		b.set("corridor_steer_fn", Callable(self, "sample_corridor_steer") if chase_in_glacier else Callable())
		b.set("pillar_bait_tight_ray", player_near_pillar and bpos.distance_to(ppos) < 680.0)

	# 6. Front Portal Emergence Ambush (3-ship FO TIE V-formation bursting OUT of Front Portal throat!)
	var sq: Node = _get_autoload("SquadronState")
	var explorer: bool = (sq != null and bool(sq.get("explorer_mode")))
	if not explorer and _spawn_tie_cb.is_valid():
		if not _portal_ambush_triggered and ppos.distance_to(Vector3(0.0, 56.0, -1950.0)) < 1700.0:
			_portal_ambush_triggered = true
			var spawns_p: Array[Vector3] = [
				Vector3(  0.0, 62.0, -2060.0),
				Vector3(-58.0, 82.0, -2160.0),
				Vector3( 58.0, 44.0, -2160.0),
			]
			for sp_p in spawns_p:
				_spawn_tie_cb.call(sp_p, Vector3(0.0, 0.0, 1.0))
			notice_requested.emit("FIRST ORDER TIE SQUADRON BURSTING FROM FRONT PORTAL!", Color(1.0, 0.56, 0.24), 3.8)

		# 7. Atrium Branch Ambush (2 FO TIE Interceptors emerging from Port & Starboard mouths through god-rays!)
		if not _atrium_ambush_triggered and ppos.z > -6300.0 and ppos.z < -4900.0 and absf(ppos.x) < 740.0:
			_atrium_ambush_triggered = true
			_spawn_tie_cb.call(Vector3(-565.0, 96.0, -5520.0), Vector3(1.0, 0.0, -0.1).normalized())
			_spawn_tie_cb.call(Vector3( 565.0, 114.0, -5500.0), Vector3(-1.0, 0.0, -0.1).normalized())
			notice_requested.emit("HOSTILE INTERCEPTORS EMERGING FROM ATRIUM SIDE BRANCHES!", Color(1.0, 0.52, 0.24), 3.8)


func step(delta: float, player: Node3D, all_bots: Array, _enemy_units: Array, paused: bool) -> void:
	if paused:
		return
	var dt: float = minf(delta, 0.05)
	_elapsed += dt
	_step_mining_cutters()
	_step_searchlights()
	_update_barges(dt)
	_step_finalizer_barrages(dt)
	_step_raider_corvette(dt, player, all_bots)
	_step_junction_chevrons()
	_step_stalactites_and_plugs(dt, player, all_bots)
	_step_player_cryo_gameplay(dt, player, all_bots)
