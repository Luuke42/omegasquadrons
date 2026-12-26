class_name DSTurbolaserTower
extends Node3D

# Articulated Episode IV XX-9 Heavy Turbolaser emplacement for Death Star surface & trench rims.
# Tracks nearby Rebel targets, pitches twin heavy cannons, fires emerald-green bolts directly
# from MuzzleL/MuzzleR empties, and supports destructible turret head blow-off.
# Strictly 7-bit ASCII.

const GLB_PATH: String = "res://assets/env/ds_turbolaser_xx9.glb"
const MODEL_RAW_HEIGHT: float = 32.0

signal tower_destroyed(tower_node: Node3D, by_player: bool)

var display_name: String = "XX-9 TURBOLASER"
var faction: String = "empire"
var alive: bool = true
var hp: float = 120.0
var max_hp: float = 120.0
var hit_radius: float = 12.0
var neutral_observer: bool = false
var low_alt_scatter_y: float = -99999.0
var low_alt_scatter_mult: float = 1.85
var flak_airburst_enabled: bool = false
var _powered_down: bool = false

var _vfx: SpaceVFX = null
var _targets: Array = []
var _model: Node3D = null
var _head: Node3D = null
var _gun_pivot: Node3D = null
var _muzzle_l: Node3D = null
var _muzzle_r: Node3D = null
var _collider_body: StaticBody3D = null
var _head_shape: CollisionShape3D = null
var _fire_cd: float = 1.2
var _alt_barrel: int = 0
var _idle_phase: float = 0.0
var _idle_dir: float = 1.0
var _height_scale: float = 1.0
var _test_target_valid: bool = false
var _test_target: Vector3 = Vector3.ZERO
var _rng := RandomNumberGenerator.new()

func setup(p_vfx: SpaceVFX, target_height: float, init_yaw_deg: float, enemy_pool: Array, enable_shadow: bool = false) -> void:
	_rng.randomize()
	_vfx = p_vfx
	_targets = enemy_pool
	_idle_phase = _rng.randf_range(0.0, TAU)
	_idle_dir = -1.0 if _rng.randf() < 0.5 else 1.0
	_fire_cd = _rng.randf_range(0.75, 2.35)
	_height_scale = clampf(target_height / MODEL_RAW_HEIGHT, 0.35, 3.0)
	hit_radius = clampf(target_height * 0.36, 8.0, 20.0)
	rotation_degrees.y = init_yaw_deg

	if ResourceLoader.exists(GLB_PATH):
		var res: Resource = ResourceLoader.load(GLB_PATH)
		if res is PackedScene:
			_model = (res as PackedScene).instantiate() as Node3D
			_model.name = "XX9Model"
			_model.scale = Vector3(_height_scale, _height_scale, _height_scale)
			add_child(_model)
			if not enable_shadow:
				CinemaFX._disable_shadow_recursive(_model)
			_apply_aniso_recursive(_model)
			_head = _model.find_child("TurretHead", true, false) as Node3D
			_gun_pivot = _model.find_child("GunPivot", true, false) as Node3D
			_muzzle_l = _model.find_child("MuzzleL", true, false) as Node3D
			_muzzle_r = _model.find_child("MuzzleR", true, false) as Node3D

	if _gun_pivot != null:
		_gun_pivot.rotation.x = deg_to_rad(_rng.randf_range(8.0, 28.0))

	# Lightweight StaticBody3D colliders on layer 2 (pedestal + destructible head)
	_collider_body = StaticBody3D.new()
	_collider_body.name = "XX9Collider"
	_collider_body.collision_layer = 2
	_collider_body.collision_mask = 0
	var base_cs := CollisionShape3D.new()
	var base_box := BoxShape3D.new()
	base_box.size = Vector3(8.6 * _height_scale, 23.0 * _height_scale, 8.6 * _height_scale)
	base_cs.shape = base_box
	base_cs.position = Vector3(0.0, 11.5 * _height_scale, 0.0)
	_collider_body.add_child(base_cs)

	_head_shape = CollisionShape3D.new()
	var head_box := BoxShape3D.new()
	head_box.size = Vector3(8.2 * _height_scale, 8.4 * _height_scale, 8.6 * _height_scale)
	_head_shape.shape = head_box
	_head_shape.position = Vector3(0.0, 28.0 * _height_scale, 0.0)
	_collider_body.add_child(_head_shape)
	add_child(_collider_body)

	if _vfx != null:
		_vfx.register_target(self)

func _apply_aniso_recursive(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if "armor" in sm.resource_name.to_lower():
						sm.albedo_color = Color(0.80, 0.82, 0.84)
					if sm.normal_enabled:
						sm.normal_scale = maxf(sm.normal_scale, 1.15)
	for ch in node.get_children():
		_apply_aniso_recursive(ch)

func set_targets(enemy_pool: Array) -> void:
	_targets = enemy_pool

func set_powered_down(off: bool) -> void:
	_powered_down = off
	if off:
		neutral_observer = true
		if _gun_pivot != null and is_instance_valid(_gun_pivot):
			_gun_pivot.rotation.x = deg_to_rad(-8.0)

func apply_hit_at(dmg: float, from_player: bool, _hit_pos: Vector3 = Vector3.ZERO, _hit_normal: Vector3 = Vector3.UP) -> void:
	apply_hit(dmg, from_player)

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive:
		return
	hp -= dmg
	if hp <= 0.0:
		alive = false
		hp = 0.0
		if _head != null and is_instance_valid(_head):
			_head.visible = false
		if _head_shape != null and is_instance_valid(_head_shape):
			_head_shape.disabled = true
		if _vfx != null:
			var boom_pos: Vector3 = global_position + Vector3(0.0, 26.0 * _height_scale, 0.0)
			_vfx.spawn_explosion(boom_pos, clampf(2.6 * _height_scale, 1.8, 4.4), Color(1.0, 0.54, 0.16), true)
		var aud: Node = get_node_or_null("/root/FlightAudio") if is_inside_tree() else null
		if aud != null and aud.has_method("play_sfx_3d"):
			aud.call("play_sfx_3d", global_position + Vector3(0.0, 26.0 * _height_scale, 0.0), "exp_fighter", -6.0, 1400.0)
		tower_destroyed.emit(self, from_player)

func step_for_test(dt: float, force_target: Vector3) -> void:
	_test_target_valid = true
	_test_target = force_target
	_process(dt)
	_test_target_valid = false

func _pick_target_pos() -> Dictionary:
	if _test_target_valid:
		return {"ok": true, "pos": _test_target}
	if neutral_observer:
		return {"ok": false, "pos": Vector3.ZERO}
	var best_pos := Vector3.ZERO
	var best_d2: float = 1450.0 * 1450.0
	var found: bool = false
	var head_origin: Vector3 = global_position + Vector3(0.0, 28.0 * _height_scale, 0.0)
	for t_any in _targets:
		if t_any == null or not is_instance_valid(t_any):
			continue
		if not (t_any is Node3D):
			continue
		var tn := t_any as Node3D
		if tn.has_method("get") and tn.get("alive") != null and not bool(tn.get("alive")):
			continue
		var d2: float = head_origin.distance_squared_to(tn.global_position)
		if d2 < best_d2:
			best_d2 = d2
			best_pos = tn.global_position
			found = true
	return {"ok": found, "pos": best_pos}

func _fire_once(aim_pos: Vector3) -> void:
	if _vfx == null or _head == null or _gun_pivot == null or _powered_down:
		return
	var mz: Node3D = _muzzle_l if (_alt_barrel % 2 == 0) else _muzzle_r
	_alt_barrel += 1
	var orig: Vector3 = mz.global_position if (mz != null and is_instance_valid(mz)) else (_gun_pivot.global_position + (-_gun_pivot.global_transform.basis.z) * 10.0 * _height_scale)
	var fwd: Vector3 = (-_gun_pivot.global_transform.basis.z).normalized()
	var to_t: Vector3 = (aim_pos - orig).normalized()
	var dir: Vector3 = fwd if fwd.dot(to_t) < 0.72 else to_t
	var scatter_rad: float = deg_to_rad(1.6)
	if aim_pos.y < low_alt_scatter_y:
		scatter_rad *= maxf(1.0, low_alt_scatter_mult)
	if scatter_rad > 0.001 and not _test_target_valid:
		var r_ax: Vector3 = dir.cross(Vector3.UP)
		if r_ax.length_squared() < 0.001:
			r_ax = Vector3.RIGHT
		else:
			r_ax = r_ax.normalized()
		var u_ax: Vector3 = r_ax.cross(dir).normalized()
		dir = (dir + r_ax * _rng.randf_range(-scatter_rad, scatter_rad) + u_ax * _rng.randf_range(-scatter_rad, scatter_rad)).normalized()
	_vfx.fire_bolt(orig, dir, 720.0, Color(0.24, 1.0, 0.36), 1.45, 1.08, faction, 8.0, false)
	if flak_airburst_enabled and not _test_target_valid and _rng.randf() < 0.42:
		var flak_d: float = orig.distance_to(aim_pos)
		if flak_d > 70.0 and flak_d < 980.0:
			var flak_off := Vector3(_rng.randf_range(-24.0, 24.0), _rng.randf_range(-10.0, 18.0), _rng.randf_range(-24.0, 24.0))
			var flak_pos: Vector3 = aim_pos + flak_off
			flak_pos.y = maxf(flak_pos.y, low_alt_scatter_y - 12.0)
			_vfx.spawn_explosion(flak_pos, _rng.randf_range(0.75, 1.25), Color(0.96, 0.56, 0.22), false)
	var cam := get_viewport().get_camera_3d() if is_inside_tree() else null
	if cam != null and cam.global_position.distance_squared_to(orig) < 550.0 * 550.0:
		var aud: Node = get_node_or_null("/root/FlightAudio") if is_inside_tree() else null
		if aud != null and aud.has_method("play_sfx_3d"):
			aud.call("play_sfx_3d", orig, "turbolaser", -10.5, 750.0)

func _process(delta: float) -> void:
	if not alive or _powered_down or _head == null or _gun_pivot == null:
		return
	var dt: float = clampf(delta, 0.0, 0.25)
	var t_info: Dictionary = _pick_target_pos()
	if bool(t_info["ok"]):
		var aim_pos: Vector3 = t_info["pos"] as Vector3
		var local_t: Vector3 = _model.to_local(aim_pos) if _model != null else to_local(aim_pos)
		var pivot_y: float = 28.2
		var dx: float = local_t.x
		var dz: float = local_t.z
		var dy: float = local_t.y - pivot_y
		var horiz_d: float = maxf(0.5, sqrt(dx * dx + dz * dz))
		var target_yaw: float = atan2(-dx, -dz)
		var target_pitch: float = clampf(atan2(dy, horiz_d), deg_to_rad(-8.0), deg_to_rad(72.0))
		var turn_spd: float = 3.2 if _test_target_valid else 1.55
		_head.rotation.y = lerp_angle(_head.rotation.y, target_yaw, minf(1.0, dt * turn_spd))
		_gun_pivot.rotation.x = lerpf(_gun_pivot.rotation.x, target_pitch, minf(1.0, dt * turn_spd))
		_fire_cd -= dt
		if _fire_cd <= 0.0:
			var yaw_err: float = absf(angle_difference(_head.rotation.y, target_yaw))
			if yaw_err < deg_to_rad(36.0) or _test_target_valid:
				_fire_once(aim_pos)
				_fire_cd = _rng.randf_range(1.1, 2.4)
			else:
				_fire_cd = 0.25
	else:
		_idle_phase += dt * 0.42 * _idle_dir
		_head.rotation.y = sin(_idle_phase) * 0.95
		_gun_pivot.rotation.x = lerpf(_gun_pivot.rotation.x, deg_to_rad(18.0 + sin(_idle_phase * 1.4) * 8.0), minf(1.0, dt * 1.2))
		_fire_cd = maxf(0.35, _fire_cd - dt * 0.4)
