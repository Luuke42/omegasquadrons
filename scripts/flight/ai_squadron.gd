class_name AiSquadronShip
extends Node3D

# Smart 3D Dogfighting AI starfighter (Order42-inspired pursuit, evade, banking & respawns).
# Respects neutral_observer for Galaxy Explorer mode! Strictly 7-bit ASCII.

signal destroyed(unit: AiSquadronShip, by_player: bool)

var display_name: String = "Fighter"
var callsign: String = "Wingman"
var ship_id: String = "tie_fighter"
var faction: String = "empire"
var is_bot: bool = true
var hit_radius: float = 9.5
var hp: float = 65.0
var max_hp: float = 65.0
var alive: bool = true
var neutral_observer: bool = false
var velocity_world: Vector3 = Vector3.ZERO
var kills: int = 0
var deaths: int = 0
var score: int = 0

var _player_target: Node3D = null
var _enemy_pool: Array[Node3D] = []
var _vfx: SpaceVFX
var _model: Node3D = null
var _center: Vector3 = Vector3.ZERO
var _orbit_r: float = 340.0
var _angle: float = 0.0
var _speed: float = 104.0
var _cruise_speed: float = 104.0
var _max_turn_rate: float = 1.65
var _fire_cd: float = 1.2
var _laser_col: Color = Color(0.28, 1.0, 0.32)
var _state: String = "dogfight"
var _state_t: float = 0.0
var _evade_dir: Vector3 = Vector3.RIGHT
var _current_target: Node3D = null
var _bank_vis: float = 0.0
var _damage_cooldown: float = 0.0
var _target_pick_t: float = 0.0
var _last_pos: Vector3 = Vector3.ZERO
var _min_y: float = -60.0
var _wing_pivots: Array[Dictionary] = []
var _wings_fold_t: float = 0.0
var _cannon_markers: Array[Marker3D] = []
var _cannon_i: int = 0
var _extent: float = 10.0
var _crash_fx: StarshipCrashFX = null
var _crash_in_space: bool = false
var _crash_floor_y: float = -135.0
var _crash_is_water: bool = false

func _ready() -> void:
	process_priority = -8

func set_crash_fx(cfx: StarshipCrashFX, in_space: bool, floor_y: float, is_water: bool) -> void:
	_crash_fx = cfx
	_crash_in_space = in_space
	_crash_floor_y = floor_y
	_crash_is_water = is_water

func setup(p_ship_id: String, p_faction: String, center: Vector3, orbit_r: float, start_angle: float, p_vfx: SpaceVFX) -> void:
	ship_id = p_ship_id
	faction = p_faction
	_center = center
	_orbit_r = orbit_r
	_angle = start_angle
	_vfx = p_vfx
	var spec := ShipCatalog.get_ship(ship_id)
	display_name = str(spec.get("name", ship_id))
	_laser_col = spec["laser"]
	_cruise_speed = float(spec.get("speed", 118.0)) * randf_range(0.76, 0.96)
	_speed = _cruise_speed
	_max_turn_rate = float(spec.get("agility", 1.15)) * 1.45
	max_hp = clampf(float(spec.get("hull", 95.0)) * 0.72, 55.0, 145.0)
	hp = max_hp
	_extent = float(spec["extent"])
	hit_radius = maxf(9.0, _extent * 0.78)
	_model = ShipCatalog.instantiate_glb(str(spec["glb"]), _extent, float(spec.get("rot_y", 180.0)), true, spec)
	add_child(_model)
	_wing_pivots = ShipCatalog.setup_wing_pivots(_model, ship_id, false)
	var m_dict: Dictionary = ShipCatalog.attach_muzzle_markers(_model, _wing_pivots, ship_id, _extent)
	_cannon_markers.clear()
	for cm in m_dict.get("cannons", []):
		_cannon_markers.append(cm as Marker3D)
	_place_start()
	_last_pos = global_position if is_inside_tree() else position
	_fire_cd = randf_range(0.65, 1.55)
	_target_pick_t = randf_range(0.2, 1.2)
	if _vfx != null:
		_vfx.register_target(self)

func set_enemy_pool(pool: Array[Node3D]) -> void:
	_enemy_pool = pool

func set_floor_limit(min_y: float) -> void:
	_min_y = min_y

func _place_start() -> void:
	var p := Vector3(
		_center.x + cos(_angle) * _orbit_r,
		_center.y + sin(_angle * 2.0) * 42.0,
		_center.z + sin(_angle) * _orbit_r * 0.85
	)
	var nxt := Vector3(
		_center.x + cos(_angle + 0.14) * _orbit_r,
		_center.y + sin((_angle + 0.14) * 2.0) * 42.0,
		_center.z + sin(_angle + 0.14) * _orbit_r * 0.85
	)
	if is_inside_tree():
		look_at_from_position(p, nxt, Vector3.UP)
	else:
		position = p

func respawn_at(pos: Vector3) -> void:
	alive = true
	hp = max_hp
	visible = true
	_state = "dogfight"
	_state_t = 0.0
	_fire_cd = randf_range(0.9, 1.8)
	_current_target = null
	var to_center := (_center - pos).normalized()
	if to_center.length_squared() < 0.01:
		to_center = Vector3.FORWARD
	look_at_from_position(pos, pos + to_center * 80.0, Vector3.UP)
	_last_pos = pos
	velocity_world = to_center * _cruise_speed

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive:
		return
	hp -= dmg
	if _damage_cooldown <= 0.0 and randf() < 0.65:
		_state = "evade"
		_state_t = randf_range(1.6, 2.8)
		_evade_dir = (global_transform.basis.x * (1.0 if randf() > 0.5 else -1.0) + Vector3.UP * randf_range(-0.4, 0.55)).normalized()
		_damage_cooldown = 1.8
	if hp <= 0.0:
		alive = false
		deaths += 1
		visible = false
		if _vfx != null:
			_vfx.spawn_explosion(global_position, 2.2, Color(1.0, 0.58, 0.16), from_player)
		if _crash_fx != null:
			_crash_fx.spawn_crash(ship_id, global_transform, velocity_world, _vfx, _crash_in_space, _crash_floor_y, _crash_is_water)
		velocity_world = Vector3.ZERO
		destroyed.emit(self, from_player)

func _pick_target() -> Node3D:
	var best: Node3D = null
	var best_d := 99999.0
	var my_pos := global_position
	for cand in _enemy_pool:
		if cand == null or not is_instance_valid(cand) or cand == self:
			continue
		if cand.get("alive") != null and not bool(cand.get("alive")):
			continue
		if str(cand.get("faction")) == faction:
			continue
		if neutral_observer and cand.is_in_group("player"):
			continue
		var d := my_pos.distance_to(cand.global_position)
		if d < best_d:
			best_d = d
			best = cand
	if not neutral_observer and _player_target != null and is_instance_valid(_player_target):
		if bool(_player_target.get("alive")) and str(_player_target.get("faction")) != faction:
			var pd := my_pos.distance_to(_player_target.global_position)
			if pd < 950.0 and pd < best_d * 1.15:
				best = _player_target
	return best

func _process(delta: float) -> void:
	if not alive or delta <= 0.0:
		return
	_damage_cooldown = maxf(0.0, _damage_cooldown - delta)
	_target_pick_t -= delta
	_state_t -= delta
	if _target_pick_t <= 0.0:
		_target_pick_t = randf_range(0.9, 1.8)
		_current_target = _pick_target()

	var cur_pos := global_position
	var cur_fwd := -global_transform.basis.z
	var desired_dir := cur_fwd

	var dist_center := cur_pos.distance_to(_center)
	if dist_center > maxf(950.0, _orbit_r * 2.4):
		desired_dir = (_center - cur_pos).normalized()
		_state = "patrol"
	elif _state == "evade" and _state_t > 0.0:
		desired_dir = (cur_fwd + _evade_dir * 0.95).normalized()
	elif _current_target != null and is_instance_valid(_current_target) and bool(_current_target.get("alive")):
		_state = "dogfight"
		var tpos := _current_target.global_position
		var to_t := tpos - cur_pos
		var dist_t := to_t.length()
		if dist_t < 95.0:
			_state = "evade"
			_state_t = randf_range(1.8, 2.8)
			_evade_dir = (global_transform.basis.x * (1.0 if randf() > 0.5 else -1.0) + Vector3.UP * randf_range(0.15, 0.55)).normalized()
			desired_dir = _evade_dir
		else:
			var tvel: Vector3 = Vector3.ZERO
			if _current_target.get("velocity_world") != null:
				tvel = _current_target.get("velocity_world")
			var lead_pt := tpos + tvel * minf(dist_t / 620.0, 0.65)
			desired_dir = (lead_pt - cur_pos).normalized()
	else:
		_angle += delta * 0.34
		var patrol_pt := _center + Vector3(cos(_angle) * _orbit_r, sin(_angle * 1.7) * 55.0, sin(_angle) * _orbit_r * 0.85)
		desired_dir = (patrol_pt - cur_pos).normalized()

	# Keep above terrain/cloud floor cleanly
	if cur_pos.y < _min_y + 65.0:
		desired_dir = (desired_dir + Vector3(0.0, 0.72, 0.0)).normalized()
	elif cur_pos.y > _center.y + 380.0:
		desired_dir = (desired_dir - Vector3(0.0, 0.45, 0.0)).normalized()

	var max_ang := _max_turn_rate * delta
	var cur_ang := cur_fwd.angle_to(desired_dir)
	var new_fwd := cur_fwd
	if cur_ang > 0.001:
		var t_rot := clampf(max_ang / maxf(0.001, cur_ang), 0.0, 1.0)
		new_fwd = cur_fwd.slerp(desired_dir, t_rot).normalized()

	var turn_side := cur_fwd.cross(new_fwd).dot(Vector3.UP)
	_bank_vis = lerpf(_bank_vis, clampf(turn_side * 18.0, -0.78, 0.78), clampf(delta * 5.0, 0.0, 1.0))

	var tgt_spd := _cruise_speed * (1.14 if _state == "evade" else 1.0)
	_speed = lerpf(_speed, tgt_spd, clampf(delta * 2.2, 0.0, 1.0))
	var nxt_pos := cur_pos + new_fwd * _speed * delta
	if nxt_pos.y < _min_y + 18.0:
		nxt_pos.y = _min_y + 18.0
	var ref_up := Vector3.UP if absf(new_fwd.y) < 0.96 else Vector3.RIGHT
	look_at_from_position(nxt_pos, nxt_pos + new_fwd * 40.0, ref_up)
	if _model != null:
		_model.rotation.z = _bank_vis
	if not _wing_pivots.is_empty():
		var want_f: float = 1.0 if (_state == "evade") else 0.0
		_wings_fold_t = lerpf(_wings_fold_t, want_f, clampf(delta * 4.5, 0.0, 1.0))
		ShipCatalog.set_wing_fold_amount(_wing_pivots, _wings_fold_t)

	velocity_world = (nxt_pos - _last_pos) / maxf(0.001, delta)
	_last_pos = nxt_pos

	_fire_cd -= delta
	if _fire_cd <= 0.0 and _vfx != null and _current_target != null and is_instance_valid(_current_target) and bool(_current_target.get("alive")):
		var tpos := _current_target.global_position
		var dist_t := nxt_pos.distance_to(tpos)
		if dist_t < 760.0:
			var tvel: Vector3 = Vector3.ZERO
			if _current_target.get("velocity_world") != null:
				tvel = _current_target.get("velocity_world")
			var aim_dir := (tpos + tvel * minf(dist_t / 600.0, 0.6) - nxt_pos).normalized()
			var ang_to := new_fwd.angle_to(aim_dir)
			if ang_to < 0.34:
				_fire_cd = randf_range(0.65, 1.45)
				var spread := Vector3(randf_range(-0.04, 0.04), randf_range(-0.03, 0.03), randf_range(-0.04, 0.04))
				var bolt_d := (aim_dir + spread).normalized()
				var is_vs_player := _current_target.is_in_group("player")
				var dmg := 7.0 if is_vs_player else 14.0
				var muzzle_p := nxt_pos + new_fwd * (_extent * 0.50)
				var cm_n: Marker3D = null
				if not _cannon_markers.is_empty():
					cm_n = _cannon_markers[_cannon_i % _cannon_markers.size()]
					_cannon_i += 1
					if is_instance_valid(cm_n):
						muzzle_p = cm_n.global_position
				_vfx.fire_bolt(muzzle_p, bolt_d, 600.0, _laser_col, 1.0, 1.0, faction, dmg, false)
				var cam_a := get_viewport().get_camera_3d()
				if cam_a != null and cm_n != null and nxt_pos.distance_to(cam_a.global_position) < 450.0:
					_vfx.spawn_muzzle_flash(cm_n, Vector3.ZERO, _laser_col, clampf(_extent / 12.0, 0.65, 1.25))
			else:
				_fire_cd = 0.25
		else:
			_fire_cd = 0.35
