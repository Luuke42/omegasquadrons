class_name MawBlackHoleDirector
extends Node3D

# Omega Squadrons v0.30.0 - Map #33: "The Maw - Twin Black Holes (Kessel Run)" Director.
# Manages:
#   1. Canonical twin black hole singularities flanking the central Lagrange combat corridor:
#        - Maw Alpha (Port):      (-1550, +145, -2150), rs = 175 m, warm golden-amber Doppler disk
#        - Maw Beta  (Starboard): (+1550, -135, -2150), rs = 160 m, electric ivory-cobalt Doppler disk
#   2. Unified dual-singularity tidal gravity pull (smooth zero-pull Lagrange corridor along X = 0)
#      + event-horizon proximity turbulence, HUD warnings & spaghettification kill zone
#   3. Film-reference AAA Maw Installation centerpiece (assets/env/maw_installation_aaa.glb)
#      + orbiting Akkadese Maelstrom basalt asteroid belt + dramatic warm/cool rim lighting
#   4. Desktop Vulkan BinaryBlackHoleFX compositor bridge + automatic 3D shader fallback for Mobile/Compatibility
# Strictly 7-bit ASCII.

signal gravity_warning_changed(active: bool, closest_name: String, pull_frac: float)

const BH_A_POS: Vector3 = Vector3(-1550.0, 145.0, -2150.0)
const BH_A_RS: float = 175.0
const BH_A_AXIS: Vector3 = Vector3(0.26, 0.95, 0.14)
const BH_A_SPIN: float = 1.0

const BH_B_POS: Vector3 = Vector3(1550.0, -135.0, -2150.0)
const BH_B_RS: float = 160.0
const BH_B_AXIS: Vector3 = Vector3(-0.28, 0.91, -0.28)
const BH_B_SPIN: float = -1.0

const GRAVITY_MU_A: float = 2.85e7
const GRAVITY_MU_B: float = 2.45e7
const GRAVITY_MAX_ACCEL: float = 78.0
const WARN_DIST_MULT: float = 4.2
const KILL_DIST_MULT: float = 1.20

const FALLBACK_DISK_SHADER := """
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded;

uniform vec3 tint_col : source_color = vec3(1.0, 0.58, 0.18);
uniform float spin_dir = 1.0;

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), u.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), u.x), u.y);
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float r = length(q);
	if (r < 0.24 || r > 1.0) {
		discard;
	}
	float rn = clamp((r - 0.24) / 0.76, 0.0, 1.0);
	float ang = atan(q.y, q.x) + TIME * spin_dir * (0.45 + 1.2 * (1.0 - rn)) + log(max(r, 0.05)) * 4.2 * spin_dir;
	float swirl = n2(vec2(cos(ang), sin(ang)) * (3.0 + rn * 4.5) + vec2(rn * 6.0, TIME * 0.2));
	float lanes = 0.55 + 0.45 * sin(rn * 22.0 + swirl * 4.5);
	float inner_r = smoothstep(0.24, 0.30, r);
	float outer_r = pow(1.0 - smoothstep(0.32, 1.0, r), 1.7);
	float isco = exp(-pow((rn - 0.08) / 0.10, 2.0)) * 2.1;
	// Relativistic left/right Doppler boost approximation
	float doppler = clamp(1.0 + (q.x / max(r, 0.05)) * 0.48 * spin_dir, 0.45, 1.85);
	vec3 col = mix(vec3(0.88, 0.20, 0.05), tint_col, clamp(doppler * 0.65, 0.0, 1.0));
	col = mix(col, vec3(0.96, 0.98, 1.05), clamp(isco * 0.35 + (doppler - 1.1) * 0.6, 0.0, 1.0));
	float alpha = clamp(inner_r * outer_r * (0.35 + 0.65 * swirl * lanes) * doppler + isco * 0.35, 0.0, 1.0);
	ALBEDO = col * (1.8 + isco * 1.4) * doppler;
	ALPHA = alpha;
}
"""

var _world_env: WorldEnvironment = null
var _compositor_fx: BinaryBlackHoleFX = null
var _fallback_root: Node3D = null
var _installation: Node3D = null
var _asteroids: Array[Dictionary] = []
var _sim_t: float = 0.0
var _warn_active: bool = false
var _warn_cd: float = 0.0

func setup(world_env: WorldEnvironment, quality: String = "ultra", is_mobile: bool = false) -> void:
	_world_env = world_env
	name = "MawBlackHoleDirector"

	# 1. Mount Vulkan RK4 BinaryBlackHoleFX CompositorEffect on Desktop Forward+
	_compositor_fx = BinaryBlackHoleFX.attach_to_world_env(world_env, quality, is_mobile)
	var use_3d_fallback: bool = (_compositor_fx == null)

	# 2. Build 3D Fallback Black Holes (auto-hidden when Vulkan RK4 compositor is active!)
	_fallback_root = Node3D.new()
	_fallback_root.name = "MawFallbackBlackHoles"
	_fallback_root.visible = use_3d_fallback
	add_child(_fallback_root)
	_build_fallback_bh("MawAlphaFallback", BH_A_POS, BH_A_RS, BH_A_AXIS.normalized(), BH_A_SPIN, Color(1.0, 0.56, 0.16))
	_build_fallback_bh("MawBetaFallback", BH_B_POS, BH_B_RS, BH_B_AXIS.normalized(), BH_B_SPIN, Color(0.56, 0.78, 1.0))

	# 3. Build Film-Reference AAA Maw Installation anchored in the central Lagrange pocket
	var inst_glb: String = "res://assets/env/maw_installation_aaa.glb"
	if ResourceLoader.exists(inst_glb):
		_installation = ShipCatalog.instantiate_glb(inst_glb, 560.0, 14.0, false)
		_installation.name = "MawInstallationAAA"
		_installation.position = Vector3(0.0, 18.0, -820.0)
		add_child(_installation)
		CollisionBaker.attach_mesh_colliders(_installation, 2, false, 3.0)

	# 4. Dramatic Dual-Color Accretion Rim Lights (warm golden port vs cool sapphire starboard)
	var light_a := OmniLight3D.new()
	light_a.name = "MawAlphaAccretionLight"
	light_a.light_color = Color(1.0, 0.64, 0.24)
	light_a.light_energy = 110.0
	light_a.omni_range = 3200.0
	light_a.light_volumetric_fog_energy = 0.0
	light_a.shadow_enabled = false
	light_a.position = BH_A_POS + Vector3(480.0, 40.0, 620.0)
	add_child(light_a)

	var light_b := OmniLight3D.new()
	light_b.name = "MawBetaAccretionLight"
	light_b.light_color = Color(0.52, 0.78, 1.0)
	light_b.light_energy = 95.0
	light_b.omni_range = 3200.0
	light_b.light_volumetric_fog_energy = 0.0
	light_b.shadow_enabled = false
	light_b.position = BH_B_POS + Vector3(-480.0, -30.0, 620.0)
	add_child(light_b)

	# 5. Orbiting Akkadese Maelstrom Dark Basalt Asteroid Cluster framing the Lagrange Run
	_build_maw_asteroid_field()
	_push_compositor_params()

func _build_fallback_bh(label: String, pos: Vector3, rs: float, axis: Vector3, spin: float, tint: Color) -> void:
	var piv := Node3D.new()
	piv.name = label
	piv.position = pos
	_fallback_root.add_child(piv)

	# Pure pitch-black event horizon sphere
	var sph := SphereMesh.new()
	sph.radius = rs * 1.48
	sph.height = rs * 2.96
	sph.radial_segments = 36
	sph.rings = 24
	var blk := StandardMaterial3D.new()
	blk.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	blk.albedo_color = Color(0.0, 0.0, 0.0)
	var smi := MeshInstance3D.new()
	smi.mesh = sph
	smi.material_override = blk
	smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	piv.add_child(smi)

	# Tilted shader accretion disk plane
	var sh := Shader.new()
	sh.code = FALLBACK_DISK_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mat.set_shader_parameter("tint_col", tint)
	mat.set_shader_parameter("spin_dir", spin)
	var qm := QuadMesh.new()
	qm.size = Vector2(rs * 11.6, rs * 11.6)
	var dmi := MeshInstance3D.new()
	dmi.mesh = qm
	dmi.material_override = mat
	dmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var up_ref := Vector3.UP if absf(axis.y) < 0.92 else Vector3.RIGHT
	var bx := up_ref.cross(axis).normalized()
	var bz := axis.cross(bx).normalized()
	dmi.basis = Basis(bx, axis, bz) * Basis(Vector3.RIGHT, -PI * 0.5)
	piv.add_child(dmi)

func _build_maw_asteroid_field() -> void:
	var rock_candidates: Array[String] = [
		"res://assets/env/asteroid_aaa_large.glb",
		"res://assets/env/asteroid_aaa_medium.glb",
		"res://assets/env/asteroid_aaa_small.glb",
		"res://assets/env/desert_rocks.glb",
	]
	var available: Array[String] = []
	for p in rock_candidates:
		if ResourceLoader.exists(p):
			available.append(p)
	if available.is_empty():
		return

	var rng := RandomNumberGenerator.new()
	rng.seed = 33091
	var dark_tint := Color(0.24, 0.21, 0.19)
	for i in range(36):
		var glb_p: String = available[i % available.size()]
		var ang: float = (float(i) / 36.0) * TAU + rng.randf_range(-0.18, 0.18)
		var ring_r: float = rng.randf_range(420.0, 1780.0)
		var px: float = cos(ang) * ring_r * rng.randf_range(0.75, 1.35)
		var pz: float = -720.0 + sin(ang) * ring_r * 1.15
		var py: float = rng.randf_range(-340.0, 390.0)
		var pos := Vector3(px, py, pz)
		# Keep spawn corridor, Maw Installation, and both event horizons crystal clear!
		if pos.distance_to(Vector3(0.0, 120.0, 620.0)) < 360.0:
			continue
		if pos.distance_to(Vector3(0.0, 18.0, -820.0)) < 430.0:
			continue
		if pos.distance_to(BH_A_POS) < BH_A_RS * 3.8 or pos.distance_to(BH_B_POS) < BH_B_RS * 3.8:
			continue
		var ext: float = rng.randf_range(32.0, 118.0)
		var rock := ShipCatalog.instantiate_glb(glb_p, ext, rng.randf_range(0.0, 360.0), false)
		rock.name = "MawAsteroid_%02d" % i
		rock.position = pos
		rock.rotation = Vector3(rng.randf_range(0.0, TAU), rng.randf_range(0.0, TAU), rng.randf_range(0.0, TAU))
		_tint_rock_recursive(rock, dark_tint)
		add_child(rock)
		if ext >= 56.0:
			CollisionBaker.attach_mesh_colliders(rock, 2, false, 3.0)
		_asteroids.append({
			"node": rock,
			"spin": Vector3(rng.randf_range(-0.14, 0.14), rng.randf_range(-0.18, 0.18), rng.randf_range(-0.12, 0.12)),
		})

func _tint_rock_recursive(node: Node, tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_color = dup.albedo_color * tint
					dup.roughness = maxf(dup.roughness, 0.82)
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_tint_rock_recursive(ch, tint)

func is_compositor_active() -> bool:
	return _compositor_fx != null and is_instance_valid(_compositor_fx)

func compute_gravity_accel(world_pos: Vector3) -> Vector3:
	var to_a: Vector3 = BH_A_POS - world_pos
	var d_a: float = maxf(to_a.length(), BH_A_RS * 1.05)
	var to_b: Vector3 = BH_B_POS - world_pos
	var d_b: float = maxf(to_b.length(), BH_B_RS * 1.05)

	# Smooth inverse-square dual-singularity pull with gentle Lagrange pocket attenuation
	# so combat straight down X = 0 stays responsive while straying near either hole pulls hard!
	var accel_a: Vector3 = (to_a / d_a) * (GRAVITY_MU_A / (d_a * d_a + 140000.0))
	var accel_b: Vector3 = (to_b / d_b) * (GRAVITY_MU_B / (d_b * d_b + 140000.0))
	var net: Vector3 = accel_a + accel_b
	var mag: float = net.length()
	if mag > GRAVITY_MAX_ACCEL:
		net = net * (GRAVITY_MAX_ACCEL / mag)
	return net

func query_horizon_hazard(world_pos: Vector3) -> Dictionary:
	var d_a: float = world_pos.distance_to(BH_A_POS)
	var d_b: float = world_pos.distance_to(BH_B_POS)
	var ra: float = d_a / BH_A_RS
	var rb: float = d_b / BH_B_RS
	var use_a: bool = ra <= rb
	var r_min: float = ra if use_a else rb
	var closest_name: String = "MAW ALPHA" if use_a else "MAW BETA"
	var pull_frac: float = clampf(1.0 - (r_min - KILL_DIST_MULT) / maxf(WARN_DIST_MULT - KILL_DIST_MULT, 0.1), 0.0, 1.0)
	return {
		"closest_name": closest_name,
		"r_norm": r_min,
		"pull_frac": pull_frac,
		"in_warning": r_min < WARN_DIST_MULT,
		"killed": r_min < KILL_DIST_MULT,
		"accel": compute_gravity_accel(world_pos),
	}

func apply_ship_gravity(ship: Node3D, dt: float) -> Dictionary:
	if ship == null or not is_instance_valid(ship):
		return {}
	var haz: Dictionary = query_horizon_hazard(ship.global_position)
	var acc: Vector3 = haz.get("accel", Vector3.ZERO) as Vector3
	# Gently curve ship trajectory toward the stronger gravity well without fighting player controls at X = 0
	var pull_k: float = 0.36 + 0.85 * float(haz.get("pull_frac", 0.0))
	ship.global_position += acc * (dt * pull_k)
	var want_warn: bool = bool(haz.get("in_warning", false))
	if want_warn != _warn_active or (want_warn and _warn_cd <= 0.0):
		_warn_active = want_warn
		_warn_cd = 0.35
		gravity_warning_changed.emit(want_warn, str(haz.get("closest_name", "SINGULARITY")), float(haz.get("pull_frac", 0.0)))
	return haz

func _push_compositor_params() -> void:
	if _compositor_fx != null and is_instance_valid(_compositor_fx):
		_compositor_fx.set_binary_params(
			BH_A_POS, BH_A_RS, BH_A_AXIS.normalized(), BH_A_SPIN,
			BH_B_POS, BH_B_RS, BH_B_AXIS.normalized(), BH_B_SPIN,
			_sim_t, 1.0
		)

func _process(delta: float) -> void:
	var dt := clampf(delta, 0.0, 0.05)
	_sim_t += dt
	if _warn_cd > 0.0:
		_warn_cd = maxf(0.0, _warn_cd - dt)
	_push_compositor_params()

	# Slowly tumble drifting Akkadese Maelstrom asteroids
	for a in _asteroids:
		var n: Node3D = a["node"] as Node3D
		if n != null and is_instance_valid(n):
			var sp: Vector3 = a["spin"] as Vector3
			n.rotation += sp * dt

func _exit_tree() -> void:
	if _world_env != null and is_instance_valid(_world_env):
		BinaryBlackHoleFX.detach_from_world_env(_world_env)
	_compositor_fx = null
