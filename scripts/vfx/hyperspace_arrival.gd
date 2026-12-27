class_name HyperspaceArrival
extends Node3D

signal arrival_exited_hyperspace

# Reusable cinematic hyperspace arrival controller for starfighter_battle.gd & flight_mission.gd (v0.9.0).
# Spawns fading radial starlines exit dome, smooth Rogue One -> chase camera ease, wing unfold,
# flanking escort wingmen with longitudinal Z-stretch snap, and staggered capital ship reinforcements.
# Strictly 7-bit ASCII.

const EXIT_SFX_PATH: String = "res://assets/fotg/sfx/hyperspace_exit.mp3"
const STARLINES_DURATION: float = 0.55
const CAM_EASE_DURATION: float = 1.85
const WINGMAN_HOLD_TIME: float = 4.20
const WINGMAN_TOTAL_TIME: float = 4.80
const SNAP_DURATION_FIGHTER: float = 0.34
const SNAP_DURATION_CAP: float = 0.28
const WING_UNFOLD_HOLD_DELAY: float = 0.34
const WING_UNFOLD_DURATION: float = 1.48
const ARRIVAL_WARMUP_FRAMES: int = 3
const ARRIVAL_WARMUP_MAX_FRAMES: int = 24

# Legacy ARRIVAL_TUNNEL_SHADER dome removed: lightspeed runs exclusively in hyperspace_sequence.gd
# so battle fog/clouds/skybox can NEVER bleed into the hyperspace tunnel.
const EXIT_STARLINES_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 0.0;
uniform float flow = 0.0;
uniform float pupil_radius = 0.12;

varying vec3 v_local_pos;

float h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float ray_layer(float ang_n, float rad, float sectors, float seed, float speed_mul, float width, float density) {
	float s_val = ang_n * sectors;
	float s_id = mod(floor(s_val), sectors);
	float s_frac = abs(fract(s_val) - 0.5);
	float pick = h11(s_id * 1.73 + seed * 19.1);
	if (pick < density) {
		return 0.0;
	}
	float rnd_len = 0.35 + h11(s_id * 3.17 + seed * 7.3) * 0.65;
	float w_var = width * (0.50 + h11(s_id * 5.91 + seed * 11.7) * 0.65);
	float edge = 1.0 - smoothstep(w_var * 0.15, w_var, s_frac);
	if (edge <= 0.001) {
		return 0.0;
	}
	float log_d = log(max(0.015, rad)) * (2.8 + rnd_len * 2.2) - flow * speed_mul + h11(s_id * 9.31 + seed) * 18.0;
	float d_id = floor(log_d);
	float d_f = fract(log_d);
	float dash_on = step(0.30, h21(vec2(s_id + seed * 13.0, d_id)));
	float dash_shape = smoothstep(0.0, 0.06, d_f) * (1.0 - smoothstep(0.48 + rnd_len * 0.34, 0.94, d_f));
	return edge * dash_on * dash_shape * (0.48 + pick * 0.72);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	vec3 dir = normalize(v_local_pos);
	if (dir.z > -0.02) {
		discard;
	}
	float rad = length(dir.xy) / max(0.04, -dir.z);
	float ang_n = fract((atan(dir.y, dir.x) + 3.14159265) / 6.28318530);
	float pupil_fade = smoothstep(pupil_radius * 0.35, pupil_radius * 1.45, rad);
	float l1 = ray_layer(ang_n, rad, 130.0, 1.0, 2.5, 0.18, 0.42);
	float l2 = ray_layer(ang_n, rad, 210.0, 2.0, 3.6, 0.16, 0.36);
	float l3 = ray_layer(ang_n, rad, 320.0, 3.0, 4.6, 0.18, 0.32);
	vec3 col = vec3(0.32, 0.64, 1.0) * (l3 * 1.15 + l2 * 0.58) + vec3(0.90, 0.96, 1.0) * (l1 * 1.25 + l2 * 0.98);
	float a = clamp((l1 + l2 + l3) * pupil_fade * intensity, 0.0, 1.0);
	ALBEDO = col * pupil_fade * intensity;
	ALPHA = a;
}
"""

const FLASH_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform vec3 tint_col : source_color = vec3(0.48, 0.86, 1.0);
uniform float intensity = 1.0;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float core = exp(-r * r * 11.0) * 0.85;
	float streak_x = exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 2.1) * 1.15;
	float dr = (r - 0.56) / 0.16;
	float ring = exp(-dr * dr) * 0.42;
	float edge = 1.0 - smoothstep(0.68, 1.0, r);
	vec3 col = mix(tint_col, vec3(0.96, 0.99, 1.0), clamp(core + streak_x * 0.45, 0.0, 1.0)) * (ring + core * 1.65 + streak_x * 1.45) * edge * intensity;
	ALBEDO = col;
	ALPHA = clamp((ring + core + streak_x * 0.85) * edge * intensity, 0.0, 0.92);
}
"""

const FLASH_SPHERE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back, fog_disabled;

uniform vec3 tint_col : source_color = vec3(0.45, 0.86, 1.0);
uniform float intensity = 1.0;

void fragment() {
	float ndv = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float core = pow(ndv, 2.8);
	ALBEDO = tint_col * core * 2.2 * intensity;
	ALPHA = clamp(core * intensity, 0.0, 0.85);
}
"""

var _player: Node3D = null
var _player_ext: float = 12.5
var _theater_id: String = ""
var _faction: String = "alliance"
var _era: String = "gcw"
var _is_orbital: bool = true
var _active: bool = false
var _preview_mode: bool = false
var _elapsed: float = 0.0
var _use_cam_ease: bool = false
var _warmup_frames_left: int = 0
var _warmup_smooth_frames: int = 0
var _warmup_total_frames: int = 0
var _fade_released: bool = false
var _world_ready: bool = true
var _exit_sfx_fired: bool = false
var _prestage_held: bool = false

var _origin_pos: Vector3 = Vector3.ZERO
var _flat_fwd: Vector3 = Vector3.FORWARD
var _flat_right: Vector3 = Vector3.RIGHT
var _spawn_basis: Basis = Basis.IDENTITY

var _star_dome: MeshInstance3D = null
var _star_mat: ShaderMaterial = null
var _entry_light: OmniLight3D = null
var _reversion_sweep_light: OmniLight3D = null
var _ring_shader: Shader = null
var _sphere_shader: Shader = null
var _flash_mat_base: StandardMaterial3D = null

var _escorts: Array[Dictionary] = []
var _cap_queue: Array[Dictionary] = []
var _cap_prep_pending: Array[Dictionary] = []
var _caps_live: Array[Dictionary] = []
var _flashes: Array[Dictionary] = []
var _warmup_star_flow: float = 0.20

static func _smootherstep(u: float) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return c * c * c * (c * (c * 6.0 - 15.0) + 10.0)

func _ready() -> void:
	# Strictly after PlayerStarfighter (-10), strictly before battle scene (5) and FlightHUD (10)
	process_priority = -5

func start_arrival(player: Node3D, theater_id: String, faction: String, era: String, is_orbital: bool, pre_warmed: bool = false) -> void:
	_clear_all()
	if player == null or not is_instance_valid(player):
		return
	_player = player
	_theater_id = theater_id
	_faction = "empire" if faction == "empire" else "alliance"
	_era = era if not era.is_empty() else str(ShipCatalog.get_theater(theater_id).get("era", "gcw"))
	_is_orbital = is_orbital or theater_id == "scarif" or player.global_position.y > 1000.0
	_preview_mode = false
	_active = true
	_elapsed = 0.0
	_init_shared_materials()
	_capture_player_frame()

	# Lock player wings cleanly folded during prestage/warmup & initial starlines burst, then glide open
	# via quintic smootherstep S-curve (V-19 Torrent & Lambda Shuttle fold wings ONLY when landing/parked).
	var p_sid_arr := str(_player.get("ship_id"))
	var p_fold_arr: float = 0.0 if ShipCatalog.is_landing_only_wing_ship(p_sid_arr) else 1.0
	if p_fold_arr > 0.5 and _player.has_method("set_wings_hyperspace_arrival"):
		_player.call("set_wings_hyperspace_arrival", WING_UNFOLD_HOLD_DELAY, true)
	else:
		_set_player_wings_fold_state(p_fold_arr, false, p_fold_arr > 0.5)

	_use_cam_ease = _can_ease_camera()
	_warmup_frames_left = 0 if pre_warmed else ARRIVAL_WARMUP_FRAMES
	_warmup_smooth_frames = 0
	_warmup_total_frames = 0
	_warmup_star_flow = 0.25
	_fade_released = pre_warmed
	_exit_sfx_fired = false
	_prestage_held = pre_warmed
	if not pre_warmed and SquadronState.has_method("schedule_scene_fade_fallback"):
		SquadronState.schedule_scene_fade_fallback(0.75, 0.28)
	_lock_hero_camera_frame0()
	_build_exit_dome_and_light()
	_spawn_escort_wingmen(false)
	_queue_capital_reinforcements()

func prepare_next_capital_prestage() -> bool:
	if _cap_prep_pending.is_empty():
		return true
	var next_sp_p: Dictionary = _cap_prep_pending.pop_front()
	var next_prep_p: Dictionary = _prepare_capital_ship_hidden(next_sp_p)
	if not next_prep_p.is_empty():
		_cap_queue.append(next_prep_p)
	return _cap_prep_pending.is_empty()

func is_all_capitals_prepped() -> bool:
	return _cap_prep_pending.is_empty()

func set_prestage_hold(held: bool) -> void:
	_prestage_held = held
	if held:
		_sync_prestage_pose()
		return
	# Instant zero-hitch release right when hyperspace tunnel exits into the already-warmed world!
	_warmup_frames_left = 0
	_elapsed = 0.0
	_fade_released = true
	if SquadronState.has_method("fade_out_scene_overlay"):
		SquadronState.fade_out_scene_overlay(0.0)
	_sync_prestage_pose()
	if _player != null and is_instance_valid(_player) and _player.has_method("set_wings_hyperspace_arrival"):
		_player.call("set_wings_hyperspace_arrival", WING_UNFOLD_HOLD_DELAY, true)
	if _star_mat != null:
		_star_mat.set_shader_parameter("intensity", 1.22)
		_star_mat.set_shader_parameter("flow", _warmup_star_flow)
	if _entry_light != null and is_instance_valid(_entry_light):
		_entry_light.position = Vector3(0.0, _player_ext * 0.65, -_player_ext * 2.6)
		_entry_light.light_color = Color(0.90, 0.97, 1.0)
		_entry_light.light_energy = 8.8
	if _reversion_sweep_light != null and is_instance_valid(_reversion_sweep_light):
		_reversion_sweep_light.position = Vector3(-_player_ext * 0.55, _player_ext * 0.95, -_player_ext * 4.6)
		_reversion_sweep_light.light_energy = 0.0
	if not _exit_sfx_fired:
		_exit_sfx_fired = true
		_play_exit_sfx(-5.5)
		arrival_exited_hyperspace.emit()

func _sync_prestage_pose() -> void:
	if _player == null or not is_instance_valid(_player):
		return
	_capture_player_frame()
	_lock_hero_camera_frame0()
	var wp_pos := _player.global_position
	var wp_basis := _player.global_transform.basis.orthonormalized()
	var wp_fwd := -wp_basis.z
	var wp_right := wp_basis.x
	var wp_up := wp_basis.y
	var wp_spd_v: Variant = _player.get("speed")
	var wp_spd: float = maxf(90.0, float(wp_spd_v)) if wp_spd_v != null else 125.0
	if _player.has_method("set_wings_hyperspace_arrival"):
		_player.call("set_wings_hyperspace_arrival", WING_UNFOLD_HOLD_DELAY, true)
	for i in range(_escorts.size()):
		var ed: Dictionary = _escorts[i]
		var wn: Node3D = ed.get("node", null) as Node3D
		if wn == null or not is_instance_valid(wn):
			continue
		var off: Vector3 = ed["offset"] as Vector3
		var wp_wn: Vector3 = wp_pos + wp_right * off.x + wp_up * off.y + wp_fwd * (-off.z)
		wn.global_position = wp_wn
		wn.global_transform.basis = wp_basis
		wn.scale = Vector3(1.0, 1.0, 6.5)
		ed["cur_pos"] = wp_wn
		ed["cur_basis"] = wp_basis
		ed["form_basis"] = wp_basis
		ed["cur_vel"] = wp_fwd * wp_spd
		_escorts[i] = ed

func set_world_ready(is_ready: bool) -> void:
	_world_ready = is_ready

func is_in_tunnel_warmup() -> bool:
	return _active and (_prestage_held or _warmup_frames_left > 0)

func is_blocking_controls() -> bool:
	return _active and (_prestage_held or _warmup_frames_left > 0 or _elapsed < STARLINES_DURATION)

func is_blocking_collisions() -> bool:
	return _active and (_prestage_held or _warmup_frames_left > 0 or _elapsed < 0.75)

func _exit_tree() -> void:
	if _active and not _fade_released and SquadronState.has_method("fade_out_scene_overlay"):
		_fade_released = true
		SquadronState.fade_out_scene_overlay(0.0)

func _lock_hero_camera_frame0() -> void:
	if not _use_cam_ease or _player == null or not is_instance_valid(_player):
		return
	var cam := _player.get("camera") as Camera3D
	if cam == null or not _can_ease_camera():
		return
	var hero: Dictionary = _compute_hero_cam()
	var up_v: Vector3 = _player.global_transform.basis.y.normalized()
	if up_v.length_squared() < 0.001:
		up_v = Vector3.UP
	var hero_pos: Vector3 = hero["pos"] as Vector3
	var hero_look: Vector3 = hero["look"] as Vector3
	var look_dir: Vector3 = hero_look - hero_pos
	if look_dir.length_squared() > 0.001:
		var hero_xf := Transform3D.IDENTITY.looking_at(look_dir, up_v)
		hero_xf.origin = hero_pos
		cam.global_transform = hero_xf
		cam.fov = float(hero["fov"])

func setup_preview_snapshot(player: Node3D, theater_id: String, faction: String, era: String) -> void:
	_clear_all()
	if player == null or not is_instance_valid(player):
		return
	_player = player
	_theater_id = theater_id
	_faction = "empire" if faction == "empire" else "alliance"
	_era = era if not era.is_empty() else str(ShipCatalog.get_theater(theater_id).get("era", "gcw"))
	_is_orbital = true
	_preview_mode = true
	_active = false
	_elapsed = 0.0
	_warmup_frames_left = 0
	_fade_released = true
	if SquadronState.has_method("fade_out_scene_overlay"):
		SquadronState.fade_out_scene_overlay(0.0)
	_init_shared_materials()
	_capture_player_frame()

	# Slightly opening S-foils right after hyperspace exit (keep landing-only wings deployed)
	var p_sid_prv := str(_player.get("ship_id"))
	_set_player_wings_fold_state(0.0 if ShipCatalog.is_landing_only_wing_ship(p_sid_prv) else 0.55, false, false)

	# Lock player camera into exact Rogue One low-rear hero framing (matching f_2_40 / f_3_59)
	if _player.has_method("set_preview_camera"):
		var hero: Dictionary = _compute_hero_cam()
		_player.call("set_preview_camera", hero["pos"] as Vector3, hero["look"] as Vector3, _player.global_transform.basis.y.normalized(), float(hero["fov"]))

	_spawn_escort_wingmen(true)
	_spawn_preview_capitals()

func _init_shared_materials() -> void:
	if _ring_shader == null:
		_ring_shader = Shader.new()
		_ring_shader.code = FLASH_RING_SHADER
	if _sphere_shader == null:
		_sphere_shader = Shader.new()
		_sphere_shader.code = FLASH_SPHERE_SHADER
	if _flash_mat_base == null:
		_flash_mat_base = StandardMaterial3D.new()
		_flash_mat_base.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_flash_mat_base.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_flash_mat_base.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		_flash_mat_base.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		_flash_mat_base.albedo_color = Color(0.58, 0.90, 1.0, 0.85)
		_flash_mat_base.emission_enabled = true
		_flash_mat_base.emission = Color(0.45, 0.82, 1.0)
		_flash_mat_base.emission_energy_multiplier = 4.2

func _capture_player_frame() -> void:
	_origin_pos = _player.global_position
	_spawn_basis = _player.global_transform.basis.orthonormalized()
	var ext_v = _player.get("_extent")
	_player_ext = maxf(4.8, float(ext_v)) if ext_v != null else 12.5
	var raw_fwd := -_spawn_basis.z
	_flat_fwd = Vector3(raw_fwd.x, 0.0, raw_fwd.z)
	if _flat_fwd.length_squared() < 0.01:
		_flat_fwd = Vector3.FORWARD
	_flat_fwd = _flat_fwd.normalized()
	_flat_right = _flat_fwd.cross(Vector3.UP).normalized()

func _can_ease_camera() -> bool:
	if _player == null or not is_instance_valid(_player):
		return false
	if VRManager.vr_active:
		return false
	var rig = _player.get("vr_rig")
	if rig != null:
		return false
	var cm = _player.get("cam_mode")
	if cm != null and int(cm) == 2:
		return false
	var cam = _player.get("camera")
	return cam is Camera3D

func _set_player_wings_fold_state(fold_amount: float, keep_folded: bool, play_open_sfx: bool = false) -> void:
	if _player == null or not is_instance_valid(_player):
		return
	if _player.has_method("set_wings_folded_instant"):
		_player.call("set_wings_folded_instant", fold_amount > 0.5)
	var pivots = _player.get("_wing_pivots")
	if pivots is Array and not (pivots as Array).is_empty():
		ShipCatalog.set_wing_fold_amount(pivots as Array, fold_amount)
		_player.set("_wings_fold_t", fold_amount)
		_player.set("_wings_folded", keep_folded)
		_player.set("_wings_want_prev", true if play_open_sfx else keep_folded)

func _compute_hero_cam() -> Dictionary:
	var p_pos := _player.global_position
	var b := _player.global_transform.basis.orthonormalized()
	var fwd := -b.z
	var up := b.y
	var raw_sid = _player.get("ship_id")
	var sid: String = str(raw_sid) if (raw_sid != null and not str(raw_sid).is_empty()) else str(SquadronState.selected_ship_id)
	if not ShipCatalog.SHIPS.has(sid):
		sid = "xwing"
	var prof: Dictionary = ShipCatalog.get_chase_camera_profile(sid)
	var back_d: float = float(prof.get("back", 1.42)) * _player_ext
	var h_off: float = float(prof.get("height", 0.26)) * _player_ext
	var look_up: float = float(prof.get("look_up", 0.08)) * _player_ext
	var cam_pos := p_pos - fwd * back_d + up * h_off
	var look_pt := p_pos + fwd * (_player_ext * 3.2) + up * look_up
	return {"pos": cam_pos, "look": look_pt, "fov": 64.0}

func _build_exit_dome_and_light() -> void:
	var sh := Shader.new()
	sh.code = EXIT_STARLINES_SHADER
	_star_mat = ShaderMaterial.new()
	_star_mat.shader = sh
	_star_mat.set_shader_parameter("intensity", 0.0)
	_star_mat.set_shader_parameter("flow", _warmup_star_flow)
	_star_mat.set_shader_parameter("pupil_radius", 0.09)
	_star_mat.render_priority = 5

	var sm := SphereMesh.new()
	sm.radius = 120.0
	sm.height = 240.0
	sm.radial_segments = 40
	sm.rings = 20

	_star_dome = MeshInstance3D.new()
	_star_dome.name = "ArrivalStarlinesDome"
	_star_dome.mesh = sm
	_star_dome.material_override = _star_mat
	_star_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_player.add_child(_star_dome)

	_entry_light = OmniLight3D.new()
	_entry_light.name = "ArrivalFlashLight"
	_entry_light.light_color = Color(0.90, 0.97, 1.0)
	_entry_light.light_energy = 0.0
	_entry_light.omni_range = maxf(95.0, _player_ext * 6.5)
	_entry_light.omni_attenuation = 1.25
	_entry_light.shadow_enabled = false
	_entry_light.light_volumetric_fog_energy = 0.0
	_entry_light.position = Vector3(0.0, _player_ext * 0.65, -_player_ext * 2.6)
	_player.add_child(_entry_light)

	var is_mob_perf: bool = SquadronState.is_mobile_mode() and SquadronState.mobile_gfx_quality == "performance"
	if not is_mob_perf:
		_reversion_sweep_light = OmniLight3D.new()
		_reversion_sweep_light.name = "ArrivalSquadronSweepLight"
		_reversion_sweep_light.light_color = Color(0.38, 0.84, 1.0)
		_reversion_sweep_light.light_energy = 0.0
		_reversion_sweep_light.omni_range = maxf(125.0, _player_ext * 9.5)
		_reversion_sweep_light.omni_attenuation = 1.15
		_reversion_sweep_light.shadow_enabled = false
		_reversion_sweep_light.light_volumetric_fog_energy = 0.0
		_reversion_sweep_light.position = Vector3(-_player_ext * 0.55, _player_ext * 0.95, -_player_ext * 4.6)
		_player.add_child(_reversion_sweep_light)

func _play_exit_sfx(vol_db: float) -> void:
	if ResourceLoader.exists(EXIT_SFX_PATH):
		FlightAudio.play_sfx("hyperspace_exit", vol_db)

func _pick_escort_ids(is_preview: bool) -> Array[String]:
	var excl_unique: Dictionary = {}
	var p1_sid: String = str(SquadronState.selected_ship_id)
	if ShipCatalog.is_unique_hero_ship(p1_sid):
		excl_unique[p1_sid] = true
	if SquadronState.splitscreen_enabled:
		var p2_sid: String = str(SquadronState.p2_ship_id)
		if ShipCatalog.is_unique_hero_ship(p2_sid):
			excl_unique[p2_sid] = true
	var fallback_regs: Array[String] = []
	if _faction == "empire":
		fallback_regs.assign(["vulture", "tridroid", "hyena"] if _era == "clone_wars" else ["tie_fighter", "tie_interceptor", "tie_bomber"])
	else:
		fallback_regs.assign(["arc170", "vwing", "btlb_ywing"] if _era == "clone_wars" else ["xwing", "awing", "ywing"])
	var candidates: Array[String] = []
	var raw_saved = SquadronState.get("hyperspace_wingmen_ids")
	if raw_saved is Array and not is_preview:
		for s in (raw_saved as Array):
			var sid: String = str(s)
			if ShipCatalog.SHIPS.has(sid):
				candidates.append(sid)
	if candidates.is_empty():
		if _theater_id == "scarif" and _faction != "empire":
			candidates.assign(["uwing", "xwing", "ywing", "xwing"] if is_preview else ["xwing", "uwing", "ywing"])
		elif _theater_id == "endor_executor" and _faction != "empire":
			candidates.assign(["xwing", "awing", "bwing"])
		elif _theater_id == "coruscant" and _faction != "empire":
			candidates.assign(["arc170", "vwing", "btlb_ywing"])
		else:
			var theater: Dictionary = ShipCatalog.get_theater(_theater_id)
			var key: String = "enemy_ships" if _faction == "empire" else "ally_ships"
			var pool: Array = theater.get(key, [])
			for r in pool:
				var rid: String = str(r)
				if ShipCatalog.SHIPS.has(rid):
					candidates.append(rid)
			if candidates.is_empty():
				for eid in ShipCatalog.get_ships_for_era(_era):
					var ef: String = str(ShipCatalog.get_ship(eid).get("faction", "alliance"))
					if (_faction == "empire" and ef == "empire") or (_faction != "empire" and ef != "empire"):
						candidates.append(eid)
			if candidates.is_empty():
				candidates.assign(fallback_regs)
	var filtered: Array[String] = []
	var reg_pool: Array[String] = []
	var seen_unique: Dictionary = {}
	for cid in candidates:
		if ShipCatalog.is_unique_hero_ship(cid):
			continue
		filtered.append(cid)
		reg_pool.append(cid)
	if reg_pool.is_empty():
		reg_pool.assign(fallback_regs)
	var want_cnt: int = 4 if is_preview else clampi(candidates.size(), 2, 3)
	var out: Array[String] = []
	var used_unique: Dictionary = {}
	for i in range(filtered.size()):
		if out.size() >= want_cnt:
			break
		var fid: String = filtered[i]
		if ShipCatalog.is_unique_hero_ship(fid):
			if used_unique.has(fid):
				continue
			used_unique[fid] = true
		out.append(fid)
	var fill_i: int = 0
	while out.size() < want_cnt and not reg_pool.is_empty():
		var rid_f: String = reg_pool[fill_i % reg_pool.size()]
		out.append(rid_f)
		fill_i += 1
	return out

func _spawn_escort_wingmen(is_preview: bool) -> void:
	var ids: Array[String] = _pick_escort_ids(is_preview)
	var sc: float = maxf(0.85, _player_ext / 12.5)
	var slots: Array[Vector3] = [
		Vector3(-24.0 * sc, 3.2 * sc, -52.0 * sc),
		Vector3(-34.0 * sc, -6.5 * sc, -76.0 * sc),
		Vector3(24.0 * sc, 4.8 * sc, -58.0 * sc),
		Vector3(-14.0 * sc, -9.5 * sc, -48.0 * sc),
	]
	if _theater_id == "scarif" and is_preview:
		# Left-mid U-Wing/X-Wings flanking past Scarif planet limb like f_2_40 / f_3_59
		slots = [
			Vector3(-34.0 * sc, 8.5 * sc, -68.0 * sc),
			Vector3(-22.0 * sc, -3.5 * sc, -62.0 * sc),
			Vector3(-42.0 * sc, -9.5 * sc, -84.0 * sc),
			Vector3(26.0 * sc, 2.0 * sc, -64.0 * sc),
		]
	for i in range(mini(ids.size(), slots.size())):
		var wid: String = ids[i]
		var wspec: Dictionary = ShipCatalog.get_ship(wid)
		var wext: float = maxf(4.8, float(wspec.get("extent", 12.0)))
		var wnode: Node3D = ShipCatalog.instantiate_glb(
			str(wspec.get("glb", "res://assets/fotg/x-wing.glb")),
			wext,
			float(wspec.get("rot_y", 180.0)),
			true,
			wspec,
			true
		)
		wnode.name = "ArrivalWingman_%d" % i
		add_child(wnode)
		var land_only_w: bool = ShipCatalog.is_landing_only_wing_ship(wid)
		var pivots: Array[Dictionary] = ShipCatalog.setup_wing_pivots(wnode, wid, not land_only_w)
		if is_preview and not land_only_w:
			ShipCatalog.set_wing_fold_amount(pivots, 0.55)
		var off: Vector3 = slots[i]
		wnode.global_position = _origin_pos + _flat_right * off.x + Vector3.UP * off.y - _flat_fwd * off.z
		wnode.global_transform.basis = _spawn_basis
		wnode.scale = Vector3(1.0, 1.0, 1.0 if is_preview else 6.5)

		var streak_n: MeshInstance3D = _spawn_entry_flash_sphere(wnode.global_position + _flat_fwd * (-wext * 0.4), wext * 0.14, is_preview)
		if is_preview:
			streak_n.scale = Vector3(0.32, 0.32, 2.4)
			streak_n.global_transform.basis = _spawn_basis * Basis().scaled(Vector3(0.32, 0.32, 2.4))
			streak_n.global_position = wnode.global_position - _flat_fwd * (wext * 0.85)

		var p_spd_init_v: Variant = _player.get("speed") if (_player != null and is_instance_valid(_player)) else 125.0
		var p_spd_init: float = maxf(90.0, float(p_spd_init_v)) if p_spd_init_v != null else 125.0
		_escorts.append({
			"node": wnode,
			"pivots": pivots,
			"offset": off,
			"ext": wext,
			"peel_dir": -1.0 if off.x < 0.0 else 1.0,
			"snap_t": 0.0,
			"boost_offset": 0.0,
			"landing_only": land_only_w,
			"cur_pos": wnode.global_position,
			"cur_vel": _flat_fwd * p_spd_init,
			"cur_basis": _spawn_basis,
			"form_basis": _spawn_basis,
			"pos_lag": 1.65 + float(i % 4) * 0.22,
			"rot_lag": 1.35 + float(i % 4) * 0.18,
			"sway_phase": float(i) * 1.73 + 0.4,
			"peel_delay": float(i) * 0.22,
			"peeling": false,
			"peel_fwd": _flat_fwd,
			"peel_right": _flat_right,
			"peel_up": Vector3.UP,
		})

func _resolve_cap_glb(filename: String) -> String:
	var p_fotg := "res://assets/fotg/" + filename
	if ResourceLoader.exists(p_fotg):
		return p_fotg
	var p_og := "res://assets/og/" + filename
	if ResourceLoader.exists(p_og):
		return p_og
	return ""

func _get_capital_specs() -> Array[Dictionary]:
	var specs: Array[Dictionary] = []
	if _faction == "empire":
		if _era == "clone_wars":
			specs = [
				{"glb": "munificent.glb", "extent": 360.0, "offset": Vector3(-340.0, 48.0, 560.0), "yaw": 20.0, "delay": 0.55, "eng_col": Color(0.24, 0.86, 1.0)},
				{"glb": "arquitens.glb", "extent": 220.0, "offset": Vector3(310.0, 22.0, 490.0), "yaw": -24.0, "delay": 1.25, "eng_col": Color(0.24, 0.86, 1.0)},
			]
		else:
			specs = [
				{"glb": "isd.glb", "extent": 520.0, "offset": Vector3(-360.0, 62.0, 660.0), "yaw": 20.0, "delay": 0.55, "eng_col": Color(0.40, 0.80, 1.0)},
				{"glb": "arquitens.glb", "extent": 220.0, "offset": Vector3(330.0, 18.0, 500.0), "yaw": -24.0, "delay": 1.30, "eng_col": Color(0.40, 0.80, 1.0)},
			]
	elif _theater_id == "scarif":
		# Framed around Scarif Shield Gate & ISDs matching f_2_40.png & f_3_59.png
		specs = [
			{"glb": "cr90.glb", "extent": 190.0, "offset": Vector3(330.0, 24.0, 520.0), "yaw": -26.0, "delay": 0.55, "eng_col": Color(1.0, 0.60, 0.26)},
			{"glb": "gr75.glb", "extent": 110.0, "offset": Vector3(-270.0, 92.0, 540.0), "yaw": 26.0, "delay": 1.05, "eng_col": Color(1.0, 0.60, 0.26)},
			{"glb": "nebulon-b.glb", "extent": 280.0, "offset": Vector3(320.0, -108.0, 460.0), "yaw": -28.0, "delay": 1.75, "eng_col": Color(1.0, 0.60, 0.26)},
		]
	elif _theater_id == "endor_executor":
		specs = [
			{"glb": "mc40.glb", "extent": 320.0, "offset": Vector3(-380.0, 42.0, 600.0), "yaw": 22.0, "delay": 0.55, "eng_col": Color(1.0, 0.60, 0.26)},
			{"glb": "nebulon-b.glb", "extent": 290.0, "offset": Vector3(350.0, -18.0, 560.0), "yaw": -24.0, "delay": 1.15, "eng_col": Color(1.0, 0.60, 0.26)},
			{"glb": "cr90.glb", "extent": 180.0, "offset": Vector3(240.0, 88.0, 470.0), "yaw": -20.0, "delay": 1.85, "eng_col": Color(1.0, 0.60, 0.26)},
		]
	elif _theater_id == "coruscant":
		specs = [
			{"glb": "venator.glb", "extent": 540.0, "offset": Vector3(-420.0, 56.0, 740.0), "yaw": 22.0, "delay": 0.55, "eng_col": Color(0.33, 0.78, 1.0)},
			{"glb": "acclamator.glb", "extent": 340.0, "offset": Vector3(390.0, -12.0, 620.0), "yaw": -24.0, "delay": 1.35, "eng_col": Color(0.33, 0.78, 1.0)},
		]
	else:
		specs = [
			{"glb": "cr90.glb", "extent": 190.0, "offset": Vector3(310.0, 40.0, 520.0), "yaw": -24.0, "delay": 0.60, "eng_col": Color(1.0, 0.60, 0.26)},
			{"glb": "nebulon-b.glb", "extent": 270.0, "offset": Vector3(-340.0, 24.0, 640.0), "yaw": 20.0, "delay": 1.40, "eng_col": Color(1.0, 0.60, 0.26)},
		]

	if not _is_orbital:
		for sp in specs:
			sp["extent"] = float(sp["extent"]) * 0.72
			var off: Vector3 = sp["offset"] as Vector3
			sp["offset"] = Vector3(off.x * 1.05, off.y + 150.0, off.z * 1.15)
	return specs

func _queue_capital_reinforcements() -> void:
	_cap_queue.clear()
	_cap_prep_pending.clear()
	var specs: Array[Dictionary] = _get_capital_specs()
	for i in range(specs.size()):
		if i == 0:
			var prep: Dictionary = _prepare_capital_ship_hidden(specs[i])
			if not prep.is_empty():
				_cap_queue.append(prep)
		else:
			_cap_prep_pending.append(specs[i])

func _prepare_capital_ship_hidden(sp: Dictionary) -> Dictionary:
	var glb_path: String = _resolve_cap_glb(str(sp["glb"]))
	if glb_path.is_empty():
		return {}
	var ext: float = float(sp["extent"])
	var off: Vector3 = sp["offset"] as Vector3
	var yaw_deg: float = float(sp["yaw"])
	var eng_col: Color = sp.get("eng_col", Color(0.40, 0.80, 1.0)) as Color
	# Mount normalized GLB (bow=+Z, stern=-Z) inside a 180-deg rotated child so shared
	# ShipCatalog.attach_capital_engine_glows coordinates match capital_ship.gd 1-to-1!
	var cap := Node3D.new()
	cap.name = "ArrivalCap_%s" % str(sp["glb"]).get_basename()
	add_child(cap)
	var mdl: Node3D = ShipCatalog.instantiate_glb(glb_path, ext, 0.0, false)
	mdl.rotation_degrees.y = 180.0
	cap.add_child(mdl)
	cap.global_position = _origin_pos + _flat_right * off.x + Vector3.UP * off.y + _flat_fwd * off.z
	var yaw_basis := Basis(Vector3.UP, atan2(-_flat_fwd.x, -_flat_fwd.z) + deg_to_rad(yaw_deg))
	cap.global_transform.basis = yaw_basis
	_attach_capital_engine_glow(mdl, glb_path, ext, eng_col)
	var prev_defer_ha: bool = CollisionBaker.defer_active
	CollisionBaker.defer_active = false
	CollisionBaker.attach_mesh_colliders(cap, 2, true, 4.0)
	CollisionBaker.set_colliders_enabled(cap, false)
	CollisionBaker.defer_active = prev_defer_ha
	cap.visible = false
	var stern_pos := cap.global_position + yaw_basis.z * (ext * 0.42)
	return {
		"node": cap,
		"yaw_basis": yaw_basis,
		"stern_pos": stern_pos,
		"ext": ext,
		"delay": float(sp["delay"]),
		"col_baked": true,
	}

func _reveal_capital_ship(prep: Dictionary) -> void:
	var cap: Node3D = prep.get("node", null) as Node3D
	if cap == null or not is_instance_valid(cap):
		return
	var yaw_basis: Basis = prep["yaw_basis"] as Basis
	var stern_pos: Vector3 = prep["stern_pos"] as Vector3
	var ext: float = float(prep["ext"])
	cap.visible = true
	cap.scale = Vector3(1.0, 1.0, 6.5)
	var ring := _spawn_entry_flash_ring(stern_pos, yaw_basis, ext * 0.56, false)
	_spawn_entry_flash_sphere(stern_pos, ext * 0.24, false)
	_play_exit_sfx(-8.0)
	_caps_live.append({
		"node": cap,
		"snap_t": 0.0,
		"drift_dir": -yaw_basis.z.normalized(),
		"drift_spd": 5.5,
		"ring": ring,
		"col_baked": bool(prep.get("col_baked", false)),
		"col_enabled": false,
	})

func _spawn_preview_capitals() -> void:
	var specs: Array[Dictionary] = _get_capital_specs()
	for sp in specs:
		_spawn_capital_ship(sp, true)

func _spawn_capital_ship(sp: Dictionary, is_preview: bool) -> void:
	var glb_path: String = _resolve_cap_glb(str(sp["glb"]))
	if glb_path.is_empty():
		return
	var ext: float = float(sp["extent"])
	var off: Vector3 = sp["offset"] as Vector3
	var yaw_deg: float = float(sp["yaw"])
	var eng_col: Color = sp.get("eng_col", Color(0.45, 0.84, 1.0)) as Color

	# Capital GLBs in this repo have bow=+Z, stern=-Z; rotating child model 180 aligns bow to -Z
	# while keeping model-space stern engine attachments identical to capital_ship.gd.
	var cap := Node3D.new()
	cap.name = "ArrivalCap_%s" % str(sp["glb"]).get_basename()
	add_child(cap)
	var mdl: Node3D = ShipCatalog.instantiate_glb(glb_path, ext, 0.0, false)
	mdl.rotation_degrees.y = 180.0
	cap.add_child(mdl)
	cap.global_position = _origin_pos + _flat_right * off.x + Vector3.UP * off.y + _flat_fwd * off.z
	var yaw_basis := Basis(Vector3.UP, atan2(-_flat_fwd.x, -_flat_fwd.z) + deg_to_rad(yaw_deg))
	cap.global_transform.basis = yaw_basis

	_attach_capital_engine_glow(mdl, glb_path, ext, eng_col)

	var stern_pos := cap.global_position + yaw_basis.z * (ext * 0.42)
	var ring := _spawn_entry_flash_ring(stern_pos, yaw_basis, ext * 0.56, is_preview)
	if not is_preview:
		_spawn_entry_flash_sphere(stern_pos, ext * 0.24, false)
		_play_exit_sfx(-8.0)

	cap.scale = Vector3(1.0, 1.0, 1.0 if is_preview else 6.5)

	_caps_live.append({
		"node": cap,
		"snap_t": 1.0 if is_preview else 0.0,
		"drift_dir": -yaw_basis.z.normalized(),
		"drift_spd": 5.5,
		"ring": ring,
	})

func _attach_capital_engine_glow(cap_mdl: Node3D, glb_path: String, ext: float, col: Color) -> void:
	if ShipCatalog.has_method("attach_capital_engine_glows"):
		ShipCatalog.call("attach_capital_engine_glows", cap_mdl, glb_path, ext, _faction)
		return
	var glb_name: String = glb_path.get_file().to_lower()
	var eff_col: Color = col
	if "executor" in glb_name:
		eff_col = Color(1.0, 0.28, 0.09)
	elif ("venator" in glb_name) or ("acclamator" in glb_name):
		eff_col = Color(0.33, 0.78, 1.0)
	elif ("munificent" in glb_name) or ("providence" in glb_name) or ("recusant" in glb_name) or ("lucrehulk" in glb_name):
		eff_col = Color(0.24, 0.86, 1.0)
	elif ("homeone" in glb_name) or ("mc40" in glb_name) or ("cr90" in glb_name) or ("nebulon" in glb_name) or ("gr75" in glb_name):
		eff_col = Color(1.0, 0.60, 0.26)
	elif _faction == "empire":
		eff_col = Color(0.40, 0.80, 1.0)

	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.albedo_color = eff_col.lerp(Color.WHITE, 0.28)
	mat.emission_enabled = true
	mat.emission = eff_col
	mat.emission_energy_multiplier = 4.2

	# Model space has bow=+Z, stern=-Z
	var pts: Array[Vector3] = []
	var r: float = ext * 0.022
	if glb_name == "cr90.glb":
		r = ext * 0.020
		for row in range(2):
			for col_i in range(4):
				pts.append(Vector3((float(col_i) - 1.5) * ext * 0.044, (float(row) - 0.5) * ext * 0.040, -ext * 0.465))
		for col_j in range(3):
			pts.append(Vector3((float(col_j) - 1.0) * ext * 0.052, ext * 0.055, -ext * 0.465))
	elif glb_name == "gr75.glb":
		r = ext * 0.028
		pts = [Vector3(-ext * 0.07, 0.0, -ext * 0.45), Vector3(ext * 0.07, 0.0, -ext * 0.45)]
	elif glb_name == "nebulon-b.glb":
		r = ext * 0.024
		pts = [Vector3(-ext * 0.04, ext * 0.02, -ext * 0.46), Vector3(ext * 0.04, ext * 0.02, -ext * 0.46), Vector3(0.0, -ext * 0.04, -ext * 0.46)]
	else:
		r = ext * 0.024
		pts = [Vector3(-ext * 0.08, 0.0, -ext * 0.46), Vector3(0.0, 0.0, -ext * 0.46), Vector3(ext * 0.08, 0.0, -ext * 0.46)]

	var sm := SphereMesh.new()
	sm.radius = r
	sm.height = r * 2.0
	sm.radial_segments = 24
	sm.rings = 12
	for pt in pts:
		var mi := MeshInstance3D.new()
		mi.mesh = sm
		mi.material_override = mat
		mi.position = pt
		mi.scale = Vector3(1.0, 1.0, 0.45)
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		cap_mdl.add_child(mi)

func _spawn_entry_flash_sphere(world_pos: Vector3, radius: float, persistent: bool) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = radius
	sm.height = radius * 2.0
	sm.radial_segments = 16
	sm.rings = 10
	var smat := ShaderMaterial.new()
	smat.shader = _sphere_shader
	smat.set_shader_parameter("tint_col", Color(0.45, 0.86, 1.0))
	smat.set_shader_parameter("intensity", 0.28 if persistent else 1.25)
	mi.mesh = sm
	mi.material_override = smat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	mi.global_position = world_pos
	if not persistent:
		_flashes.append({
			"node": mi,
			"smat": smat,
			"t": 0.0,
			"dur": 0.38,
			"kind": "sphere",
			"base_s": 0.55,
			"end_s": 2.4,
		})
	return mi

func _spawn_entry_flash_ring(world_pos: Vector3, basis_dir: Basis, size_m: float, persistent: bool) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var qm := QuadMesh.new()
	qm.size = Vector2(size_m, size_m)
	var mat := ShaderMaterial.new()
	mat.shader = _ring_shader
	mat.set_shader_parameter("intensity", 0.34 if persistent else 1.65)
	mat.set_shader_parameter("tint_col", Color(0.45, 0.84, 1.0))
	mi.mesh = qm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	mi.global_position = world_pos
	mi.global_transform.basis = basis_dir
	if not persistent:
		_flashes.append({
			"node": mi,
			"smat": mat,
			"t": 0.0,
			"dur": 0.55,
			"kind": "ring",
			"base_s": 0.45,
			"end_s": 2.85,
		})
	return mi

func _process(raw_delta: float) -> void:
	if _preview_mode or not _active:
		return
	if _prestage_held:
		_sync_prestage_pose()
		return
	if _warmup_frames_left > 0:
		_warmup_total_frames += 1
		var smooth_thresh: float = 0.068 if (OS.has_feature("android") or OS.has_feature("ios")) else 0.045
		if raw_delta < smooth_thresh and _world_ready and _cap_prep_pending.is_empty():
			_warmup_smooth_frames += 1
		else:
			_warmup_smooth_frames = 0
		if not _cap_prep_pending.is_empty():
			var next_sp_w: Dictionary = _cap_prep_pending.pop_front()
			var next_prep_w: Dictionary = _prepare_capital_ship_hidden(next_sp_w)
			if not next_prep_w.is_empty():
				_cap_queue.append(next_prep_w)
		if _player != null and is_instance_valid(_player):
			_capture_player_frame()
			_lock_hero_camera_frame0()
			if _player.has_method("set_wings_hyperspace_arrival"):
				_player.call("set_wings_hyperspace_arrival", WING_UNFOLD_HOLD_DELAY, true)
			var wp_pos := _player.global_position
			var wp_basis := _player.global_transform.basis.orthonormalized()
			var wp_fwd := -wp_basis.z
			var wp_right := wp_basis.x
			var wp_up := wp_basis.y
			var wp_spd_w_v: Variant = _player.get("speed")
			var wp_spd_w: float = maxf(90.0, float(wp_spd_w_v)) if wp_spd_w_v != null else 125.0
			for i in range(_escorts.size()):
				var ed: Dictionary = _escorts[i]
				var wn: Node3D = ed.get("node", null) as Node3D
				if wn == null or not is_instance_valid(wn):
					continue
				var off: Vector3 = ed["offset"] as Vector3
				var wp_wn: Vector3 = wp_pos + wp_right * off.x + wp_up * off.y + wp_fwd * (-off.z)
				wn.global_position = wp_wn
				wn.global_transform.basis = wp_basis
				wn.scale = Vector3(1.0, 1.0, 6.5)
				ed["cur_pos"] = wp_wn
				ed["cur_basis"] = wp_basis
				ed["form_basis"] = wp_basis
				ed["cur_vel"] = wp_fwd * wp_spd_w
				_escorts[i] = ed
		if (_world_ready and _cap_prep_pending.is_empty() and _warmup_total_frames >= ARRIVAL_WARMUP_FRAMES and _warmup_smooth_frames >= 2) or _warmup_total_frames >= ARRIVAL_WARMUP_MAX_FRAMES:
			_warmup_frames_left = 0
			_fade_released = true
			if SquadronState.has_method("fade_out_scene_overlay"):
				SquadronState.fade_out_scene_overlay(0.28)
			if _star_mat != null:
				_star_mat.set_shader_parameter("intensity", 1.22)
				_star_mat.set_shader_parameter("flow", _warmup_star_flow)
			if _entry_light != null and is_instance_valid(_entry_light):
				_entry_light.position = Vector3(0.0, _player_ext * 0.65, -_player_ext * 2.6)
				_entry_light.light_color = Color(0.90, 0.97, 1.0)
				_entry_light.light_energy = 8.8
			if _reversion_sweep_light != null and is_instance_valid(_reversion_sweep_light):
				_reversion_sweep_light.position = Vector3(-_player_ext * 0.55, _player_ext * 0.95, -_player_ext * 4.6)
				_reversion_sweep_light.light_energy = 0.0
			if not _exit_sfx_fired:
				_exit_sfx_fired = true
				_play_exit_sfx(-5.5)
				arrival_exited_hyperspace.emit()
		return
	var delta: float = minf(raw_delta, 0.033)
	_elapsed += delta
	if not _cap_prep_pending.is_empty():
		var next_sp: Dictionary = _cap_prep_pending.pop_front()
		var next_prep: Dictionary = _prepare_capital_ship_hidden(next_sp)
		if not next_prep.is_empty():
			_cap_queue.append(next_prep)

	# Clean additive radial starlines dissolving directly into the live 3D battle world over 0.55s
	if _star_dome != null and is_instance_valid(_star_dome):
		if _elapsed < STARLINES_DURATION:
			var sp := clampf(_elapsed / STARLINES_DURATION, 0.0, 1.0)
			var fall_k := 1.0 - smoothstep(0.14, 1.0, sp)
			_star_mat.set_shader_parameter("intensity", fall_k * 1.22)
			_star_mat.set_shader_parameter("flow", _warmup_star_flow + sp * 3.2)
			_star_mat.set_shader_parameter("pupil_radius", lerpf(0.08, 0.19, sp))
		else:
			_star_dome.queue_free()
			_star_dome = null

	# Crisp traveling reversion flash light pulse sweeping front-to-back over the arriving squadron!
	if _entry_light != null and is_instance_valid(_entry_light):
		if _elapsed < 0.78:
			var lp: float = clampf(_elapsed / 0.78, 0.0, 1.0)
			var lp_e: float = _smootherstep(lp)
			_entry_light.position = Vector3(
				sin(lp * PI) * _player_ext * 0.28,
				lerpf(_player_ext * 0.65, _player_ext * 0.14, lp_e),
				lerpf(-_player_ext * 2.6, _player_ext * 4.0, lp_e)
			)
			var col_hi: Color = Color(0.92, 0.98, 1.0).lerp(Color(0.36, 0.84, 1.0), clampf(lp * 1.45, 0.0, 1.0))
			_entry_light.light_color = col_hi.lerp(Color(0.16, 0.52, 1.0), clampf((lp - 0.55) / 0.45, 0.0, 1.0))
			_entry_light.light_energy = 8.8 * (0.48 + 0.52 * sin(lp * PI)) * pow(1.0 - lp, 1.35)
		else:
			_entry_light.queue_free()
			_entry_light = null

	if _reversion_sweep_light != null and is_instance_valid(_reversion_sweep_light):
		if _elapsed < 0.98:
			var sw_u: float = clampf((_elapsed - 0.12) / 0.86, 0.0, 1.0)
			if sw_u > 0.0:
				var sw_e: float = _smootherstep(sw_u)
				_reversion_sweep_light.position = Vector3(
					lerpf(-_player_ext * 0.65, _player_ext * 0.65, sw_e),
					lerpf(_player_ext * 0.95, _player_ext * 0.25, sw_e),
					lerpf(-_player_ext * 4.6, _player_ext * 3.4, sw_e)
				)
				_reversion_sweep_light.light_color = Color(0.56, 0.90, 1.0).lerp(Color(0.20, 0.60, 1.0), sw_e)
				_reversion_sweep_light.light_energy = 6.2 * sin(sw_u * PI) * (1.0 - sw_u * 0.35)
			else:
				_reversion_sweep_light.light_energy = 0.0
		else:
			_reversion_sweep_light.queue_free()
			_reversion_sweep_light = null

	# Smoothly ease camera from Rogue One low-rear framing into PlayerStarfighter chase camera
	if _use_cam_ease and _player != null and is_instance_valid(_player):
		if bool(_player.get("cam_user_switched")):
			_use_cam_ease = false
		elif _elapsed < CAM_EASE_DURATION:
			var cam := _player.get("camera") as Camera3D
			if cam != null and _can_ease_camera():
				var hero: Dictionary = _compute_hero_cam()
				var hero_xf := Transform3D.IDENTITY.looking_at((hero["look"] as Vector3) - (hero["pos"] as Vector3), _player.global_transform.basis.y.normalized())
				hero_xf.origin = hero["pos"] as Vector3
				var chase_xf := cam.global_transform
				var chase_fov: float = cam.fov
				var ce: float = clampf(_elapsed / CAM_EASE_DURATION, 0.0, 1.0)
				var e: float = ce * ce * ce * (ce * (ce * 6.0 - 15.0) + 10.0)
				cam.global_transform = hero_xf.interpolate_with(chase_xf, e)
				cam.fov = lerpf(float(hero["fov"]), chase_fov, e)
		else:
			_use_cam_ease = false

	# Update allied escort wingmen (Z-stretch snap -> sluggish inertial follow -> staggered independent peel-off)
	if _player != null and is_instance_valid(_player):
		var p_pos := _player.global_position
		var p_basis := _player.global_transform.basis.orthonormalized()
		var p_fwd := -p_basis.z
		var p_spd_v = _player.get("speed")
		var p_spd: float = maxf(90.0, float(p_spd_v)) if p_spd_v != null else 125.0
		var up_blend: Vector3 = Vector3.UP.lerp(p_basis.y, 0.25)
		if up_blend.length_squared() < 0.001:
			up_blend = p_basis.y
		else:
			up_blend = up_blend.normalized()
		if absf(p_fwd.dot(up_blend)) > 0.94:
			up_blend = p_basis.y
		var level_target_basis := Basis.looking_at(p_fwd, up_blend).orthonormalized()
		for i in range(_escorts.size() - 1, -1, -1):
			var ed: Dictionary = _escorts[i]
			var wn: Node3D = ed["node"] as Node3D
			if wn == null or not is_instance_valid(wn):
				_escorts.remove_at(i)
				continue
			var st: float = float(ed["snap_t"]) + delta
			ed["snap_t"] = st
			var snap_p := clampf(st / SNAP_DURATION_FIGHTER, 0.0, 1.0)
			var z_scale := lerpf(6.5, 1.0, 1.0 - pow(1.0 - snap_p, 5.0))

			var off: Vector3 = ed["offset"] as Vector3
			var sway_ph: float = float(ed.get("sway_phase", 0.0))
			var pos_lag: float = float(ed.get("pos_lag", 1.85))
			var rot_lag: float = float(ed.get("rot_lag", 1.50))
			var peel_delay: float = float(ed.get("peel_delay", 0.0))
			var hold_end: float = WINGMAN_HOLD_TIME + peel_delay
			var total_end: float = WINGMAN_TOTAL_TIME + peel_delay + 0.45

			var cur_pos: Vector3 = ed.get("cur_pos", wn.global_position) as Vector3
			var cur_vel: Vector3 = ed.get("cur_vel", p_fwd * p_spd) as Vector3
			var cur_basis: Basis = (ed.get("cur_basis", p_basis) as Basis).orthonormalized()
			var form_basis: Basis = (ed.get("form_basis", level_target_basis) as Basis).orthonormalized()
			form_basis = form_basis.slerp(level_target_basis, 1.0 - exp(-delta * 1.45)).orthonormalized()

			var peel_f := 0.0
			if _elapsed <= hold_end:
				var sway_env: float = _smootherstep(_elapsed / 0.95)
				var sway_x: float = sin(_elapsed * 0.88 + sway_ph) * 2.1 * sway_env
				var sway_y: float = cos(_elapsed * 0.72 + sway_ph * 1.3) * 1.2 * sway_env
				var sway_z: float = sin(_elapsed * 0.62 + sway_ph * 0.7) * 1.7 * sway_env
				var target_pos: Vector3 = p_pos + form_basis.x * (off.x + sway_x) + form_basis.y * (off.y + sway_y) + (-form_basis.z) * (-off.z + sway_z)
				if snap_p < 1.0:
					cur_pos = cur_pos.lerp(target_pos, 1.0 - exp(-delta * 12.0))
					cur_vel = p_fwd * p_spd
				else:
					var err: Vector3 = target_pos - cur_pos
					var corr: Vector3 = err * pos_lag
					var max_corr: float = p_spd * 0.75
					if corr.length() > max_corr:
						corr = corr.normalized() * max_corr
					var desired_vel: Vector3 = p_fwd * p_spd + corr
					cur_vel = cur_vel.lerp(desired_vel, 1.0 - exp(-delta * (pos_lag * 1.35)))
					cur_pos += cur_vel * delta
				var vel_dir: Vector3 = cur_vel.normalized() if cur_vel.length_squared() > 1.0 else p_fwd
				var lat_err: float = (target_pos - cur_pos).dot(form_basis.x)
				var bank_rad: float = clampf(-lat_err * 0.016 + sin(_elapsed * 0.85 + sway_ph) * 0.045 * sway_env, -0.52, 0.52)
				var ref_up: Vector3 = Vector3.UP if absf(vel_dir.dot(Vector3.UP)) < 0.94 else form_basis.y
				var des_basis: Basis = Basis.looking_at(vel_dir, ref_up).orthonormalized() * Basis(Vector3.BACK, bank_rad)
				cur_basis = cur_basis.slerp(des_basis, 1.0 - exp(-delta * rot_lag)).orthonormalized()
			else:
				if not bool(ed.get("peeling", false)):
					ed["peeling"] = true
					ed["peel_fwd"] = (-cur_basis.z).normalized()
					ed["peel_right"] = cur_basis.x.normalized()
					ed["peel_up"] = cur_basis.y.normalized()
				peel_f = clampf((_elapsed - hold_end) / maxf(0.35, total_end - hold_end), 0.0, 1.0)
				var peel_e: float = _smootherstep(peel_f)
				var pfwd: Vector3 = ed["peel_fwd"] as Vector3
				var pright: Vector3 = ed["peel_right"] as Vector3
				var pup: Vector3 = ed["peel_up"] as Vector3
				var pdir: float = float(ed["peel_dir"])
				var peel_spd: float = p_spd * (1.0 + peel_e * 2.75)
				var peel_vel: Vector3 = pfwd * peel_spd + pright * (pdir * peel_e * 172.0) + pup * (peel_e * 54.0)
				cur_vel = cur_vel.lerp(peel_vel, 1.0 - exp(-delta * 4.2))
				cur_pos += cur_vel * delta
				var p_vdir: Vector3 = cur_vel.normalized() if cur_vel.length_squared() > 1.0 else pfwd
				var p_up: Vector3 = pup if absf(p_vdir.dot(pup)) < 0.94 else Vector3.UP
				var peel_basis: Basis = Basis.looking_at(p_vdir, p_up).orthonormalized() * Basis(Vector3.BACK, pdir * peel_e * 0.68)
				cur_basis = cur_basis.slerp(peel_basis, 1.0 - exp(-delta * 3.6)).orthonormalized()

			ed["cur_pos"] = cur_pos
			ed["cur_vel"] = cur_vel
			ed["cur_basis"] = cur_basis
			ed["form_basis"] = form_basis

			wn.global_position = cur_pos
			wn.global_transform.basis = cur_basis
			var fade_s := 1.0 - _smootherstep((peel_f - 0.66) / 0.34)
			wn.scale = Vector3(fade_s, fade_s, z_scale * fade_s)

			var pivots: Array = ed["pivots"] as Array
			if not pivots.is_empty() and not bool(ed.get("landing_only", false)):
				var w_start: float = WING_UNFOLD_HOLD_DELAY + float(i) * 0.06
				var u_w: float = clampf((_elapsed - w_start) / WING_UNFOLD_DURATION, 0.0, 1.0)
				var s_w: float = u_w * u_w * u_w * (u_w * (u_w * 6.0 - 15.0) + 10.0)
				ShipCatalog.set_wing_fold_amount(pivots, 1.0 - s_w)

			_escorts[i] = ed
			if _elapsed >= total_end:
				wn.queue_free()
				_escorts.remove_at(i)

	# Staggered capital ship hyperspace snap-ins (pre-instantiated hidden during opaque fade)
	for i in range(_cap_queue.size() - 1, -1, -1):
		var sp: Dictionary = _cap_queue[i]
		if _elapsed >= float(sp["delay"]):
			if sp.has("node"):
				_reveal_capital_ship(sp)
			else:
				_spawn_capital_ship(sp, false)
			_cap_queue.remove_at(i)

	# Animate live capital ship snap-in scale & slow forward drift
	for i in range(_caps_live.size()):
		var cd: Dictionary = _caps_live[i]
		var cn: Node3D = cd["node"] as Node3D
		if cn == null or not is_instance_valid(cn):
			continue
		var st_c: float = minf(1.0, float(cd["snap_t"]) + delta / SNAP_DURATION_CAP)
		cd["snap_t"] = st_c
		var z_sc := lerpf(6.5, 1.0, 1.0 - pow(1.0 - st_c, 5.0))
		cn.scale = Vector3(1.0, 1.0, z_sc)
		if st_c >= 1.0 and not bool(cd.get("col_enabled", false)):
			if bool(cd.get("col_baked", false)):
				CollisionBaker.set_colliders_enabled(cn, true)
			cd["col_enabled"] = true
		cn.global_position += (cd["drift_dir"] as Vector3) * float(cd["drift_spd"]) * _smootherstep(st_c) * delta
		_caps_live[i] = cd

	# Update additive entry flashes & shockwave rings
	for i in range(_flashes.size() - 1, -1, -1):
		var fl: Dictionary = _flashes[i]
		var fn: Node3D = fl["node"] as Node3D
		var ft: float = float(fl["t"]) + delta
		fl["t"] = ft
		var dur: float = float(fl["dur"])
		if fn == null or not is_instance_valid(fn) or ft >= dur:
			if fn != null and is_instance_valid(fn):
				fn.queue_free()
			_flashes.remove_at(i)
			continue
		var p := clampf(ft / dur, 0.0, 1.0)
		var sc := lerpf(float(fl["base_s"]), float(fl["end_s"]), 1.0 - pow(1.0 - p, 2.0))
		fn.scale = Vector3(sc, sc, sc)
		if str(fl["kind"]) == "ring":
			var smat := fl["smat"] as ShaderMaterial
			smat.set_shader_parameter("intensity", (1.0 - p) * (1.0 - p) * 1.65)
		elif fl.has("smat"):
			var smat_s := fl["smat"] as ShaderMaterial
			smat_s.set_shader_parameter("intensity", (1.0 - p) * (1.0 - p) * 1.25)
		else:
			var mat := fl["mat"] as StandardMaterial3D
			mat.albedo_color = Color(0.58, 0.90, 1.0, (1.0 - p) * (1.0 - p) * 0.92)
		_flashes[i] = fl

func _clear_all() -> void:
	if _star_dome != null and is_instance_valid(_star_dome):
		_star_dome.queue_free()
	_star_dome = null
	if _entry_light != null and is_instance_valid(_entry_light):
		_entry_light.queue_free()
	_entry_light = null
	if _reversion_sweep_light != null and is_instance_valid(_reversion_sweep_light):
		_reversion_sweep_light.queue_free()
	_reversion_sweep_light = null
	for ed in _escorts:
		var wn: Node3D = ed.get("node", null) as Node3D
		if wn != null and is_instance_valid(wn):
			wn.queue_free()
	_escorts.clear()
	for cd in _caps_live:
		var cn: Node3D = cd.get("node", null) as Node3D
		if cn != null and is_instance_valid(cn):
			cn.queue_free()
	_caps_live.clear()
	for fl in _flashes:
		var fn: Node3D = fl.get("node", null) as Node3D
		if fn != null and is_instance_valid(fn):
			fn.queue_free()
	_flashes.clear()
	for qd in _cap_queue:
		var qn: Node3D = qd.get("node", null) as Node3D
		if qn != null and is_instance_valid(qn):
			qn.queue_free()
	_cap_queue.clear()
	_cap_prep_pending.clear()
