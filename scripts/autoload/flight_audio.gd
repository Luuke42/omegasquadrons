extends Node

# 100% Authentic FotG, Open-Galaxy & Rogue Squadron Symphonic Audio Engine (v0.13.1).
# Features 12 custom FluidSynth/MuseScore_General symphonic orchestral cues (including
# Grand Admiral Thrawn's Baroque Pipe Organ Toccata & Star Cluster Fugue) with smooth
# dual-player crossfading, victory/defeat one-shot fanfares, and hyperspace arrival stingers.
# Strictly 7-bit ASCII.

var _music: AudioStreamPlayer
var _music_fade: AudioStreamPlayer
var _music_tween: Tween = null
var _music_should_loop: bool = true
var _stinger: AudioStreamPlayer
var _ambience: AudioStreamPlayer
var _engine: AudioStreamPlayer
var _atmo_player: AudioStreamPlayer
var _pool: Array[AudioStreamPlayer] = []
var _pool_i: int = 0
var _audio_3d_root: Node3D = null
var _pool_3d: Array[AudioStreamPlayer3D] = []
var _pool_3d_i: int = 0
var _cache: Dictionary = {}
var _cur_track: String = ""
var _cur_engine_ship: String = ""
var _rng := RandomNumberGenerator.new()

const MUSIC_BASE_DB: float = -9.5
const CUSTOM_MUSIC_DIR: String = "user://music"

var _music_muted: bool = false
var _custom_music_files: Dictionary = {}

const MUSIC_MAP: Dictionary = {
	"menu": ["res://assets/music/rogue_ost/rs_01_main_fanfare_theme.ogg"],
	"hangar": ["res://assets/music/rogue_ost/rs_02_hangar_briefing.ogg"],
	"rogue": ["res://assets/music/rogue_ost/rs_03_rogue_assault_theme.ogg"],
	"battle": ["res://assets/music/rogue_ost/rs_03_rogue_assault_theme.ogg", "res://assets/music/rogue_ost/rs_07_endor_scarif_strike.ogg"],
	"space": ["res://assets/music/rogue_ost/rs_04_orbital_fleet_clash.ogg"],
	"hoth": ["res://assets/music/rogue_ost/rs_05_hoth_snowspeeder_march.ogg"],
	"death_star": ["res://assets/music/rogue_ost/rs_06_trench_reactor_chase.ogg"],
	"chase": ["res://assets/music/rogue_ost/rs_06_trench_reactor_chase.ogg"],
	"endor": ["res://assets/music/rogue_ost/rs_07_endor_scarif_strike.ogg"],
	"scarif": ["res://assets/music/rogue_ost/rs_07_endor_scarif_strike.ogg"],
	"dark_armada": ["res://assets/music/rogue_ost/rs_08_dark_armada_sith.ogg"],
	"thrawn": ["res://assets/music/rogue_ost/rs_12_thrawn_toccata_star_cluster.ogg"],
	"victory": ["res://assets/music/rogue_ost/rs_09_victory_fanfare.ogg"],
	"defeat": ["res://assets/music/rogue_ost/rs_10_defeat_elegy.ogg"],
}

const STINGER_MAP: Dictionary = {
	"hyperspace_arrival": "res://assets/music/rogue_ost/rs_11_hyperspace_arrival_stinger.ogg",
}

const ENGINE_MAP: Dictionary = {
	"xwing": "res://assets/fotg/sfx/eng_xwing.mp3",
	"ywing": "res://assets/fotg/sfx/eng_xwing.mp3",
	"awing": "res://assets/fotg/sfx/engine_awing.wav",
	"bwing": "res://assets/fotg/sfx/eng_xwing.mp3",
	"uwing": "res://assets/fotg/sfx/engine_largeship.wav",
	"falcon": "res://assets/fotg/sfx/eng_falcon.mp3",
	"arc170": "res://assets/fotg/sfx/eng_xwing.mp3",
	"n1": "res://assets/fotg/sfx/eng_n1.mp3",
	"laat": "res://assets/fotg/sfx/engine_largeship.wav",
	"snowspeeder": "res://assets/fotg/sfx/engine04_snowspeeder.wav",
	"cloud_car": "res://assets/fotg/sfx/eng_lambda.mp3",
	"eta2_anakin": "res://assets/fotg/sfx/eng_n1.mp3",
	"eta2_obiwan": "res://assets/fotg/sfx/eng_n1.mp3",
	"v19": "res://assets/fotg/sfx/eng_xwing.mp3",
	"vwing": "res://assets/fotg/sfx/engine_awing.wav",
	"tie_fighter": "res://assets/fotg/sfx/eng_tie.mp3",
	"tie_interceptor": "res://assets/fotg/sfx/eng_tie.mp3",
	"tie_bomber": "res://assets/fotg/sfx/eng_tie.mp3",
	"tie_defender": "res://assets/fotg/sfx/eng_tie.mp3",
	"vulture": "res://assets/fotg/sfx/eng_vulture.mp3",
	"tridroid": "res://assets/fotg/sfx/eng_vulture.mp3",
}

const SFX_MAP: Dictionary = {
	"afterburner": ["res://assets/fotg/sfx/afterburner.mp3"],
	"torpedo": ["res://assets/fotg/sfx/torpedo.mp3", "res://assets/og/audio/weapon03_protontorpedo.wav"],
	"lock": ["res://assets/fotg/sfx/target_lock.mp3"],
	"repair": ["res://assets/fotg/sfx/r2d2.wav", "res://assets/fotg/sfx/r5.wav"],
	"sfoils": ["res://assets/fotg/sfx/sfoils.mp3", "res://assets/fotg/sfx/wings_open.wav"],
	"shield_hit": ["res://assets/fotg/sfx/shield_hit.mp3"],
	"hull_hit": ["res://assets/fotg/sfx/impact02_unshieldedhit.wav"],
	"exp_fighter": ["res://assets/fotg/sfx/exp_fighter1.mp3", "res://assets/fotg/sfx/exp_fighter2.mp3", "res://assets/fotg/sfx/mid_explosion_01.wav"],
	"exp_capital": ["res://assets/fotg/sfx/exp_capital.mp3", "res://assets/fotg/sfx/exp_shockwave.mp3"],
	"hyperspace": ["res://assets/fotg/sfx/hyperdrive_jump.mp3"],
	"hyperspace_exit": ["res://assets/fotg/sfx/hyperspace_exit.mp3"],
	"ui_click": ["res://assets/fotg/sfx/beep01_toggle.wav", "res://assets/og/audio/shortbeep.wav"],
	"ui_confirm": ["res://assets/fotg/sfx/beep06_positive.wav"],
	"ui_switch": ["res://assets/fotg/sfx/beep03_weaponchange.wav"],
	"warn": ["res://assets/fotg/sfx/beep_warning.mp3", "res://assets/fotg/sfx/beep_alert.mp3"],
	"flyby_tie": ["res://assets/fotg/sfx/tie_flyby.mp3"],
	"flyby_vulture": ["res://assets/fotg/sfx/vulture_flyby.mp3"],
	"turbolaser": ["res://assets/fotg/sfx/turbolaser.mp3", "res://assets/og/audio/Turbolaser.wav"],
	"atat": ["res://assets/fotg/sfx/atat_laser.mp3"],
	"atat_step": ["res://assets/fotg/sfx/atat_step.mp3"],
	"atst_step": ["res://assets/fotg/sfx/atst_step.mp3"],
	"shield_break": ["res://assets/fotg/sfx/exp_shockwave.mp3"],
	"thunder": ["res://assets/fotg/sfx/thunder_strike.mp3"],
}

const LASER_MAP: Dictionary = {
	"xwing": ["res://assets/fotg/sfx/xwing_laser.mp3", "res://assets/og/audio/weapon02_xwinglaser.wav"],
	"ywing": ["res://assets/fotg/sfx/heavy_laser.mp3", "res://assets/og/audio/weapon02_xwinglaser.wav"],
	"awing": ["res://assets/fotg/sfx/awing_laser.mp3"],
	"falcon": ["res://assets/fotg/sfx/falcon_laser.mp3", "res://assets/fotg/sfx/yt1300_laser.mp3"],
	"n1": ["res://assets/og/audio/weapon04_n1laser.wav", "res://assets/fotg/sfx/xwing_laser.mp3"],
	"snowspeeder": ["res://assets/og/audio/weapon05_snowspeederlaser.wav", "res://assets/fotg/sfx/blaster1.mp3"],
	"tie_fighter": ["res://assets/fotg/sfx/tie_laser.mp3", "res://assets/fotg/sfx/tie_laser2.mp3", "res://assets/og/audio/weapon01_tiefighterlaser.wav"],
	"tie_interceptor": ["res://assets/fotg/sfx/tie_laser2.mp3", "res://assets/fotg/sfx/tie_laser.mp3"],
	"tie_bomber": ["res://assets/fotg/sfx/tie_laser.mp3"],
	"tie_defender": ["res://assets/fotg/sfx/tie_laser2.mp3"],
	"vulture": ["res://assets/fotg/sfx/blaster2.mp3", "res://assets/fotg/sfx/blaster1.mp3"],
	"tridroid": ["res://assets/fotg/sfx/blaster2.mp3"],
	"arc170": ["res://assets/fotg/sfx/tie_laser.mp3", "res://assets/fotg/sfx/tie_laser2.mp3", "res://assets/og/audio/weapon01_tiefighterlaser.wav"],
	"laat": ["res://assets/fotg/sfx/heavy_laser.mp3"],
	"turbolaser": ["res://assets/fotg/sfx/turbolaser.mp3", "res://assets/og/audio/Turbolaser.wav"],
	"atat": ["res://assets/fotg/sfx/atat_laser.mp3"],
	"shield_break": ["res://assets/fotg/sfx/exp_shockwave.mp3"],
	"thunder": ["res://assets/fotg/sfx/thunder_strike.mp3"],
}

func _ready() -> void:
	_rng.randomize()
	reload_custom_music()
	_music = AudioStreamPlayer.new()
	_music.volume_db = MUSIC_BASE_DB
	add_child(_music)
	_music.finished.connect(func():
		if _music_should_loop and _music.stream != null and not _music_muted:
			_music.play()
	)
	var st_init := get_node_or_null("/root/SquadronState")
	if st_init != null:
		_music_muted = bool(st_init.get("music_muted"))
		if st_init.has_signal("music_muted_changed") and not st_init.is_connected("music_muted_changed", set_music_muted):
			st_init.connect("music_muted_changed", set_music_muted)
	if _music_muted:
		_music.volume_db = -80.0
		_music.stream_paused = true

	_music_fade = AudioStreamPlayer.new()
	_music_fade.volume_db = -60.0
	add_child(_music_fade)

	_stinger = AudioStreamPlayer.new()
	_stinger.volume_db = -5.5
	add_child(_stinger)

	_ambience = AudioStreamPlayer.new()
	_ambience.volume_db = -16.5
	add_child(_ambience)
	_ambience.finished.connect(func():
		if _ambience.stream != null and _ambience.get_meta("active", false):
			_ambience.play()
	)

	_engine = AudioStreamPlayer.new()
	_engine.volume_db = -18.0
	add_child(_engine)
	_engine.finished.connect(func():
		if _engine.stream != null and _engine.get_meta("active", false):
			_engine.play()
	)

	_atmo_player = AudioStreamPlayer.new()
	_atmo_player.volume_db = -60.0
	add_child(_atmo_player)
	_atmo_player.finished.connect(func():
		if _atmo_player.stream != null and _atmo_player.get_meta("active", false):
			_atmo_player.play()
	)

	for _i in range(16):
		var p := AudioStreamPlayer.new()
		add_child(p)
		_pool.append(p)

func _load_stream(path: String) -> AudioStream:
	if path.is_empty():
		return null
	if _cache.has(path):
		return _cache[path]
	if not ResourceLoader.exists(path):
		return null
	var res = ResourceLoader.load(path)
	if res is AudioStream:
		_cache[path] = res
		return res
	return null

func _pick_stream(paths: Array) -> AudioStream:
	if paths.is_empty():
		return null
	var idx := _rng.randi_range(0, paths.size() - 1)
	for off in range(paths.size()):
		var s := _load_stream(str(paths[(idx + off) % paths.size()]))
		if s != null:
			return s
	return null

func _play_stream(stream: AudioStream, vol_db: float, pitch: float = 1.0) -> void:
	if stream == null or _pool.is_empty():
		return
	var p: AudioStreamPlayer = _pool[_pool_i]
	_pool_i = (_pool_i + 1) % _pool.size()
	p.stream = stream
	p.volume_db = vol_db
	p.pitch_scale = pitch
	p.play()

func _build_pool_3d() -> void:
	_pool_3d.clear()
	_pool_3d_i = 0
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root):
		return
	for ch in _audio_3d_root.get_children():
		ch.queue_free()
	for i in range(12):
		var p3d: AudioStreamPlayer3D = AudioStreamPlayer3D.new()
		p3d.name = "Sfx3D_%d" % i
		p3d.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
		p3d.unit_size = 38.0
		p3d.max_distance = 480.0
		p3d.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_IDLE_STEP
		_audio_3d_root.add_child(p3d)
		_pool_3d.append(p3d)

func set_audio_3d_parent(parent_node: Node3D) -> void:
	if _audio_3d_root != null and not is_instance_valid(_audio_3d_root):
		_audio_3d_root = null
		_pool_3d.clear()
		_pool_3d_i = 0
	if parent_node == null or not is_instance_valid(parent_node):
		if _audio_3d_root != null and is_instance_valid(_audio_3d_root):
			for p3d in _pool_3d:
				if p3d != null and is_instance_valid(p3d) and p3d.playing:
					p3d.stop()
			if _audio_3d_root.get_parent() != null:
				_audio_3d_root.get_parent().remove_child(_audio_3d_root)
			_audio_3d_root.queue_free()
		_audio_3d_root = null
		_pool_3d.clear()
		_pool_3d_i = 0
		return
	if _audio_3d_root == null:
		_audio_3d_root = Node3D.new()
		_audio_3d_root.name = "FlightAudio3DPool"
		parent_node.add_child(_audio_3d_root)
		_build_pool_3d()
		return
	if _audio_3d_root.get_parent() != parent_node:
		for p3d in _pool_3d:
			if p3d != null and is_instance_valid(p3d) and p3d.playing:
				p3d.stop()
		if _audio_3d_root.get_parent() != null:
			_audio_3d_root.get_parent().remove_child(_audio_3d_root)
		parent_node.add_child(_audio_3d_root)
	var need_rebuild: bool = _pool_3d.size() != 12
	if not need_rebuild:
		for p3d in _pool_3d:
			if p3d == null or not is_instance_valid(p3d):
				need_rebuild = true
				break
	if need_rebuild:
		_build_pool_3d()

func _play_stream_3d(world_pos: Vector3, stream: AudioStream, vol_db: float, pitch: float = 1.0, unit_sz: float = 38.0, max_dist: float = 480.0) -> void:
	if stream == null:
		return
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	if _pool_3d.is_empty():
		return
	var p3d: AudioStreamPlayer3D = _pool_3d[_pool_3d_i]
	_pool_3d_i = (_pool_3d_i + 1) % _pool_3d.size()
	if p3d == null or not is_instance_valid(p3d) or not p3d.is_inside_tree():
		return
	p3d.global_position = world_pos
	p3d.stream = stream
	p3d.volume_db = vol_db
	p3d.pitch_scale = clampf(pitch, 0.25, 3.0)
	p3d.unit_size = unit_sz
	p3d.max_distance = max_dist
	p3d.play()

func get_music_catalog() -> Dictionary:
	return {
		"music": MUSIC_MAP,
		"stingers": STINGER_MAP,
	}

func get_custom_music_dir() -> String:
	return ProjectSettings.globalize_path(CUSTOM_MUSIC_DIR)

func reload_custom_music() -> void:
	_custom_music_files.clear()
	var da := DirAccess.open(CUSTOM_MUSIC_DIR)
	if da == null:
		return
	da.list_dir_begin()
	var fname := da.get_next()
	while not fname.is_empty():
		if not fname.begins_with(".") and not da.current_is_dir():
			var low := fname.to_lower()
			if low.ends_with(".ogg") or low.ends_with(".mp3") or low.ends_with(".wav"):
				_custom_music_files[low] = CUSTOM_MUSIC_DIR.path_join(fname)
		fname = da.get_next()
	da.list_dir_end()

func _load_custom_stream(track: String, fallback_paths: Array) -> AudioStream:
	if _custom_music_files.is_empty():
		return null
	var candidates: Array[String] = []
	var tk := track.to_lower()
	for ext in [".ogg", ".mp3", ".wav"]:
		candidates.append(tk + ext)
	for p_any in fallback_paths:
		var fn := str(p_any).get_file().to_lower()
		if not fn.is_empty():
			candidates.append(fn)
			var stem := fn.get_basename()
			for ext in [".ogg", ".mp3", ".wav"]:
				candidates.append(stem + ext)
	var chosen_key: String = ""
	for c in candidates:
		if _custom_music_files.has(c):
			chosen_key = c
			break
	if chosen_key.is_empty():
		return null
	var full: String = str(_custom_music_files[chosen_key])
	if _cache.has(full):
		return _cache[full] as AudioStream
	var strm: AudioStream = null
	if chosen_key.ends_with(".ogg"):
		strm = AudioStreamOggVorbis.load_from_file(full)
	elif chosen_key.ends_with(".mp3"):
		strm = AudioStreamMP3.load_from_file(full)
	elif chosen_key.ends_with(".wav"):
		strm = AudioStreamWAV.load_from_file(full)
	if strm != null:
		_cache[full] = strm
	return strm

func is_music_muted() -> bool:
	return _music_muted

func set_music_muted(muted: bool) -> void:
	_music_muted = muted
	if _music_tween != null and _music_tween.is_running():
		_music_tween.kill()
	if _music_muted:
		_music_fade.stop()
		_music_fade.volume_db = -80.0
		_stinger.stop()
		_stinger.volume_db = -80.0
		_music.volume_db = -80.0
		_music.stream_paused = true
	else:
		_music.volume_db = MUSIC_BASE_DB
		_music.stream_paused = false
		if _music.stream != null and not _music.playing:
			_music.play()

func play_music(track: String, loop_track: bool = true, fade_sec: float = 0.85) -> void:
	if _cur_track == track and _music_should_loop == loop_track and (_music.playing or (_music_muted and _music.stream != null)):
		return
	var list: Array = MUSIC_MAP.get(track, MUSIC_MAP["space"])
	var s: AudioStream = _load_custom_stream(track, list)
	if s == null:
		for p in list:
			s = _load_stream(str(p))
			if s != null:
				break
	if s == null:
		return
	if s is AudioStreamOggVorbis:
		(s as AudioStreamOggVorbis).loop = loop_track
	elif s is AudioStreamMP3:
		(s as AudioStreamMP3).loop = loop_track
	if _music_tween != null and _music_tween.is_running():
		_music_tween.kill()
	_cur_track = track
	_music_should_loop = loop_track
	if _music_muted:
		_music_fade.stop()
		_music.stream = s
		_music.volume_db = -80.0
		_music.play()
		_music.stream_paused = true
		return

	var do_fade: bool = fade_sec > 0.05 and _music.playing and _music.stream != null
	if do_fade:
		var old_stream := _music.stream
		var old_pos := _music.get_playback_position()
		var old_vol := _music.volume_db
		_music_fade.stream = old_stream
		_music_fade.volume_db = old_vol
		_music_fade.play(old_pos)
		_music.stream = s
		_music.volume_db = -42.0
		_music.play()
		_music_tween = create_tween().set_parallel(true)
		_music_tween.tween_property(_music, "volume_db", MUSIC_BASE_DB, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
		_music_tween.tween_property(_music_fade, "volume_db", -56.0, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
		_music_tween.chain().tween_callback(func():
			_music_fade.stop()
		)
	else:
		_music_fade.stop()
		_music.stream = s
		_music.volume_db = MUSIC_BASE_DB
		_music.play()

func play_stinger(kind: String, vol_db: float = -5.5) -> void:
	if _music_muted:
		return
	var p: String = str(STINGER_MAP.get(kind, ""))
	if p.is_empty():
		return
	var s := _load_stream(p)
	if s == null:
		return
	if s is AudioStreamOggVorbis:
		(s as AudioStreamOggVorbis).loop = false
	_stinger.stream = s
	_stinger.volume_db = vol_db
	_stinger.play()

func set_hangar_ambience(on: bool) -> void:
	_ambience.set_meta("active", on)
	if on:
		var s := _load_stream("res://assets/fotg/sfx/hangar.mp3")
		if s != null and (not _ambience.playing or _ambience.stream != s):
			_ambience.stream = s
			_ambience.play()
	else:
		_ambience.stop()

func _resolve_engine_path(ship_id: String) -> String:
	var p: String = str(ENGINE_MAP.get(ship_id, ""))
	if not p.is_empty():
		return p
	var sl: String = ship_id.to_lower()
	if "tie" in sl or "fo_tie" in sl or "clawcraft" in sl or "sith_fighter" in sl or "sith_interceptor" in sl:
		return "res://assets/fotg/sfx/eng_tie.mp3"
	if "eta2" in sl or "delta7" in sl or "naboo" in sl or "aurek" in sl:
		return "res://assets/fotg/sfx/eng_n1.mp3"
	if "vulture" in sl or "hyena" in sl or "nantex" in sl or "belbullab" in sl or "vong" in sl:
		return "res://assets/fotg/sfx/eng_vulture.mp3"
	if "lambda" in sl or "shuttle" in sl or "gunboat" in sl or "skipray" in sl or "reaper" in sl:
		return "res://assets/fotg/sfx/eng_lambda.mp3"
	if "falcon" in sl or "yt2400" in sl or "ebon_hawk" in sl or "moldycrow" in sl or "ravenclaw" in sl or "vt49" in sl or "punishing" in sl or "mist_hunter" in sl or "scimitar" in sl:
		return "res://assets/fotg/sfx/eng_falcon.mp3"
	if "ewing" in sl or "xj_wing" in sl or "xwing" in sl:
		return "res://assets/fotg/sfx/eng_xwing.mp3"
	return "res://assets/fotg/sfx/eng_xwing.mp3"

func get_engine_stream(ship_id: String) -> AudioStream:
	var p: String = _resolve_engine_path(ship_id)
	var s: AudioStream = _load_stream(p)
	if s == null:
		s = _load_stream("res://assets/fotg/sfx/eng_xwing.mp3")
	return s

func start_engine(ship_id: String) -> void:
	var s: AudioStream = get_engine_stream(ship_id)
	_engine.set_meta("active", true)
	if s != null and (_cur_engine_ship != ship_id or not _engine.playing):
		_cur_engine_ship = ship_id
		_engine.stream = s
		_engine.pitch_scale = 0.92
		_engine.volume_db = -17.0
		_engine.play()

func update_engine(speed_frac: float, boosting: bool) -> void:
	if not _engine.get_meta("active", false):
		return
	var f := clampf(speed_frac, 0.0, 1.4)
	var tgt_pitch := lerpf(0.78, 1.24, clampf(f, 0.0, 1.0)) + (0.14 if boosting else 0.0)
	var tgt_vol := lerpf(-22.0, -13.5, clampf(f, 0.0, 1.0)) + (2.5 if boosting else 0.0)
	_engine.pitch_scale = lerpf(_engine.pitch_scale, tgt_pitch, 0.14)
	_engine.volume_db = lerpf(_engine.volume_db, tgt_vol, 0.14)

func stop_engine() -> void:
	_engine.set_meta("active", false)
	_cur_engine_ship = ""
	_engine.stop()

func update_atmosphere_fx(reentry: float, cloud_turb: float) -> void:
	var intensity := clampf(maxf(reentry, cloud_turb * 0.85), 0.0, 1.0)
	if intensity < 0.02:
		if _atmo_player.get_meta("active", false):
			_atmo_player.volume_db = lerpf(_atmo_player.volume_db, -60.0, 0.14)
			if _atmo_player.volume_db <= -55.0:
				stop_atmosphere_fx()
		return
	var s := _load_stream("res://assets/fotg/sfx/hyperspace_tunnel.mp3")
	if s == null:
		return
	if not _atmo_player.get_meta("active", false) or _atmo_player.stream != s or not _atmo_player.playing:
		_atmo_player.set_meta("active", true)
		_atmo_player.stream = s
		_atmo_player.volume_db = -48.0
		_atmo_player.play()
	var tgt_vol := lerpf(-42.0, -10.0, intensity)
	var tgt_pitch := lerpf(0.72, 1.24, clampf(reentry * 0.85 + cloud_turb * 0.35, 0.0, 1.0))
	_atmo_player.volume_db = lerpf(_atmo_player.volume_db, tgt_vol, 0.12)
	_atmo_player.pitch_scale = lerpf(_atmo_player.pitch_scale, tgt_pitch, 0.12)

func stop_atmosphere_fx() -> void:
	if _atmo_player == null:
		return
	_atmo_player.set_meta("active", false)
	_atmo_player.stop()

func play_sfx(kind: String, vol_db: float = -8.5) -> void:
	var paths: Array = SFX_MAP.get(kind, [])
	var s := _pick_stream(paths)
	if s != null:
		_play_stream(s, vol_db, _rng.randf_range(0.95, 1.05))

func _resolve_laser_paths(ship_or_color) -> Array:
	if ship_or_color is String:
		var sid: String = str(ship_or_color)
		if LASER_MAP.has(sid):
			return LASER_MAP[sid]
		var sl: String = sid.to_lower()
		if "tie" in sl or "fo_tie" in sl or "clawcraft" in sl or "lambda" in sl or "sentinel" in sl or "gunboat" in sl or "skipray" in sl:
			return LASER_MAP["tie_fighter"]
		if "vulture" in sl or "hyena" in sl or "nantex" in sl or "belbullab" in sl or "cis_" in sl or "sith_" in sl or "vong" in sl:
			return LASER_MAP["vulture"]
		if "falcon" in sl or "yt2400" in sl or "ebon_hawk" in sl or "moldycrow" in sl or "ravenclaw" in sl or "punishing" in sl or "mist_hunter" in sl:
			return LASER_MAP["falcon"]
		if "naboo" in sl or "eta2" in sl or "delta7" in sl or "aurek" in sl:
			return LASER_MAP["n1"]
		return LASER_MAP["xwing"]
	if ship_or_color is Color:
		var c: Color = ship_or_color
		if c.g > c.r and c.g > c.b:
			return LASER_MAP["tie_fighter"]
		return LASER_MAP["xwing"]
	return LASER_MAP["xwing"]

func play_laser(ship_or_color, vol_db: float = -10.0) -> void:
	var paths: Array = _resolve_laser_paths(ship_or_color)
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream(s, vol_db, _rng.randf_range(0.94, 1.06))

func play_laser_3d(world_pos: Vector3, ship_or_color, vol_db: float = -4.0) -> void:
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var paths: Array = _resolve_laser_paths(ship_or_color)
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, _rng.randf_range(0.93, 1.07), 38.0, 480.0)

func play_flyby_3d(world_pos: Vector3, ship_id: String, vol_db: float = -2.0, pitch: float = 1.0) -> void:
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var sl: String = ship_id.to_lower()
	var kind: String = "afterburner"
	var use_pitch: float = pitch * 1.15
	if "tie" in sl or "fo_tie" in sl or "imperial" in sl or "sith" in sl or "lambda" in sl or "sentinel" in sl or "gunboat" in sl or "skipray" in sl or "clawcraft" in sl or "reaper" in sl or "scimitar" in sl:
		kind = "flyby_tie"
		use_pitch = pitch
	elif "vulture" in sl or "hyena" in sl or "nantex" in sl or "belbullab" in sl or "cis" in sl or "vong" in sl or "tridroid" in sl:
		kind = "flyby_vulture"
		use_pitch = pitch
	var paths: Array = SFX_MAP.get(kind, [])
	var s: AudioStream = _pick_stream(paths)
	if s == null and kind != "afterburner":
		s = _pick_stream(SFX_MAP.get("afterburner", []))
		use_pitch = pitch * 1.15
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, use_pitch, 45.0, 420.0)

func play_sfx_3d(world_pos: Vector3, kind: String, vol_db: float = -4.0, max_dist: float = 560.0) -> void:
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var paths: Array = SFX_MAP.get(kind, [])
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, _rng.randf_range(0.95, 1.05), 38.0, max_dist)
