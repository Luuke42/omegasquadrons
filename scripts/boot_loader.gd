extends Control

# Cinematic A-Wing Boot Loading Splash & OTA Hot-Reload Transition Scene for Omega Squadrons.
# Uses safe synchronous loading on mobile/OTA hot-reload (never deep cache replacement)
# and threaded CACHE_MODE_REUSE preloading on desktop with explicit error handling.
# Strictly 7-bit ASCII.

const TARGET_MENU_SCENE: String = "res://scenes/main_menu.tscn"
const SPLASH_ART_PATH: String = "res://assets/boot_splash_awing.jpg"
const BG_SPACE: Color = Color(0.014, 0.022, 0.042, 1.0)
const OMEGA_GOLD: Color = Color(0.95, 0.72, 0.24, 1.0)
const TEXT_SUB: Color = Color(0.84, 0.90, 0.96, 0.94)
const MIN_SPLASH_TIME: float = 0.40

var _splash_rect: TextureRect = null
var _subtitle_lbl: Label = null
var _progress_bar: ProgressBar = null
var _fade_veil: ColorRect = null

var _hot_reload: bool = false
var _load_started: bool = false
var _load_done: bool = false
var _load_failed: bool = false
var _packed_menu: PackedScene = null
var _display_progress: float = 0.08
var _target_progress: float = 0.12
var _elapsed: float = 0.0
var _transitioning: bool = false
var _audio_warm_idx: int = 0
var _audio_warm_paths: Array[String] = [
	"res://assets/music/rogue_ost/rs_01_main_fanfare_theme.ogg",
	"res://assets/fotg/sfx/beep01_toggle.wav",
	"res://assets/fotg/sfx/beep06_positive.wav",
]

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	_build_splash_ui()

	var ob := get_node_or_null("/root/OtaBoot")
	_hot_reload = (ob != null and bool(ob.get("_hot_reload_pending")))
	var act_ver: String = str(ob.get("active_version")).strip_edges() if ob != null else ""

	if _subtitle_lbl != null:
		if _hot_reload and not act_ver.is_empty():
			_subtitle_lbl.text = "Activating update v%s..." % act_ver
		elif _hot_reload:
			_subtitle_lbl.text = "Reloading Hangar..."
		else:
			_subtitle_lbl.text = "Loading Omega Squadrons..."

	var st := get_node_or_null("/root/SquadronState")
	if ob != null and bool(ob.get("ota_active")) and not act_ver.is_empty() and st != null:
		st.set("app_version", act_ver)

	_begin_boot_sequence()

func _build_splash_ui() -> void:
	var bg := ColorRect.new()
	bg.name = "SpaceBackdrop"
	bg.color = BG_SPACE
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	move_child(bg, 0)

	_splash_rect = get_node_or_null("SplashArt") as TextureRect
	if _splash_rect == null:
		_splash_rect = TextureRect.new()
		_splash_rect.name = "SplashArt"
		_splash_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
		add_child(_splash_rect)
	_splash_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_splash_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_splash_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	if _splash_rect.texture == null and ResourceLoader.exists(SPLASH_ART_PATH):
		var tex := ResourceLoader.load(SPLASH_ART_PATH)
		if tex is Texture2D:
			_splash_rect.texture = tex as Texture2D

	var scrim := _BootVignetteScrim.new()
	scrim.name = "BootVignetteScrim"
	scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(scrim)

	var bot_wrap := Control.new()
	bot_wrap.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	bot_wrap.offset_top = -152.0
	bot_wrap.offset_bottom = -22.0
	bot_wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bot_wrap)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bot_wrap.add_child(center)

	var vb := VBoxContainer.new()
	vb.alignment = BoxContainer.ALIGNMENT_CENTER
	vb.add_theme_constant_override("separation", 8)
	vb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	center.add_child(vb)

	var title_row := HBoxContainer.new()
	title_row.alignment = BoxContainer.ALIGNMENT_CENTER
	title_row.add_theme_constant_override("separation", 12)
	title_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(title_row)

	var emblem := _OmegaEmblemBadge.new()
	emblem.custom_minimum_size = Vector2(30.0, 30.0)
	emblem.mouse_filter = Control.MOUSE_FILTER_IGNORE
	title_row.add_child(emblem)

	var title_lbl := Label.new()
	title_lbl.text = "OMEGA SQUADRONS"
	title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title_lbl.add_theme_font_size_override("font_size", 32)
	title_lbl.add_theme_color_override("font_color", OMEGA_GOLD)
	title_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.78))
	title_lbl.add_theme_constant_override("shadow_offset_x", 1)
	title_lbl.add_theme_constant_override("shadow_offset_y", 2)
	title_row.add_child(title_lbl)

	var st := get_node_or_null("/root/SquadronState")
	var ver_str: String = str(st.call("get_display_version")) if (st != null and st.has_method("get_display_version")) else ""
	if not ver_str.is_empty():
		var ver_lbl := Label.new()
		ver_lbl.text = ver_str
		ver_lbl.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
		ver_lbl.add_theme_font_size_override("font_size", 13)
		ver_lbl.add_theme_color_override("font_color", Color(0.96, 0.78, 0.44, 0.88))
		title_row.add_child(ver_lbl)

	_progress_bar = ProgressBar.new()
	_progress_bar.custom_minimum_size = Vector2(380.0, 7.0)
	_progress_bar.min_value = 0.0
	_progress_bar.max_value = 100.0
	_progress_bar.value = 8.0
	_progress_bar.show_percentage = false
	var pb_bg := StyleBoxFlat.new()
	pb_bg.bg_color = Color(0.03, 0.05, 0.09, 0.82)
	pb_bg.border_color = Color(0.95, 0.72, 0.24, 0.34)
	pb_bg.set_border_width_all(1)
	pb_bg.set_corner_radius_all(3)
	var pb_fill := StyleBoxFlat.new()
	pb_fill.bg_color = OMEGA_GOLD
	pb_fill.set_corner_radius_all(3)
	_progress_bar.add_theme_stylebox_override("background", pb_bg)
	_progress_bar.add_theme_stylebox_override("fill", pb_fill)
	vb.add_child(_progress_bar)

	_subtitle_lbl = Label.new()
	_subtitle_lbl.text = "Loading Omega Squadrons..."
	_subtitle_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_subtitle_lbl.add_theme_font_size_override("font_size", 14)
	_subtitle_lbl.add_theme_color_override("font_color", TEXT_SUB)
	_subtitle_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.75))
	_subtitle_lbl.add_theme_constant_override("shadow_offset_x", 1)
	_subtitle_lbl.add_theme_constant_override("shadow_offset_y", 1)
	vb.add_child(_subtitle_lbl)

	_fade_veil = ColorRect.new()
	_fade_veil.name = "BootFadeVeil"
	_fade_veil.color = Color(BG_SPACE.r, BG_SPACE.g, BG_SPACE.b, 0.0)
	_fade_veil.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade_veil.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_fade_veil)

func _is_real_mobile_os() -> bool:
	return OS.has_feature("android") or OS.has_feature("ios")

func _is_automated_run() -> bool:
	if DisplayServer.get_name() == "headless":
		return true
	for a in OS.get_cmdline_args():
		if a == "--headless" or a == "--script" or a == "-s" or a == "--selftest" or a == "--selftest-only":
			return true
	return false

func _clear_runtime_caches() -> void:
	var cat := get_node_or_null("/root/ShipCatalog")
	if cat != null and cat.has_method("clear_scene_cache"):
		cat.call("clear_scene_cache")
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null:
		if cfx.has_method("clear_tex_cache"):
			cfx.call("clear_tex_cache")
		else:
			var tc: Variant = cfx.get("_tex_cache")
			if tc is Dictionary:
				(tc as Dictionary).clear()
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null:
		var fc: Variant = fa.get("_cache")
		if fc is Dictionary:
			(fc as Dictionary).clear()

func _warm_next_audio_stream() -> void:
	if _audio_warm_idx >= _audio_warm_paths.size():
		return
	var fa := get_node_or_null("/root/FlightAudio")
	var p: String = _audio_warm_paths[_audio_warm_idx]
	_audio_warm_idx += 1
	if fa == null or not ResourceLoader.exists(p):
		return
	var fc: Variant = fa.get("_cache")
	if fc is Dictionary and not (fc as Dictionary).has(p):
		var res := ResourceLoader.load(p)
		if res is AudioStream:
			(fc as Dictionary)[p] = res

func _begin_boot_sequence() -> void:
	var ob := get_node_or_null("/root/OtaBoot")
	if _hot_reload:
		if ob != null:
			ob.set("_hot_reload_pending", false)
		_clear_runtime_caches()
		await get_tree().process_frame
		await get_tree().process_frame
		if ResourceLoader.exists("res://scenes/main_menu.gd"):
			ResourceLoader.load("res://scenes/main_menu.gd", "", ResourceLoader.CACHE_MODE_REPLACE)
	else:
		await get_tree().process_frame
	if not is_inside_tree():
		return
	if not ResourceLoader.exists(TARGET_MENU_SCENE):
		_load_failed = true
		_load_done = true
		return
	var cmode: int = ResourceLoader.CACHE_MODE_REPLACE if _hot_reload else ResourceLoader.CACHE_MODE_REUSE
	if _is_real_mobile_os() or _hot_reload:
		# Avoid threaded CACHE_MODE_REPLACE on Android Mali Vulkan drivers; keep A-Wing splash visible
		# and load main_menu.tscn cleanly on the main thread when entering the hangar.
		_target_progress = 0.85
		_load_started = false
		_load_done = true
		return
	var err: Error = ResourceLoader.load_threaded_request(TARGET_MENU_SCENE, "", false, cmode)
	if err != OK:
		_load_failed = true
		_load_done = true
		return
	_load_started = true

func _process(delta: float) -> void:
	_elapsed += minf(delta, 0.05)
	if _transitioning:
		return

	if _load_started and not _load_done:
		_warm_next_audio_stream()
		var prog := []
		var st: ResourceLoader.ThreadLoadStatus = ResourceLoader.load_threaded_get_status(TARGET_MENU_SCENE, prog)
		if not prog.is_empty():
			_target_progress = maxf(_target_progress, clampf(0.15 + float(prog[0]) * 0.85, 0.15, 0.98))
		if st == ResourceLoader.THREAD_LOAD_LOADED:
			var res := ResourceLoader.load_threaded_get(TARGET_MENU_SCENE)
			if res is PackedScene:
				_packed_menu = res as PackedScene
			else:
				_load_failed = true
			_target_progress = 1.0
			_load_done = true
		elif st == ResourceLoader.THREAD_LOAD_FAILED or st == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			_load_failed = true
			_load_done = true

	_display_progress = lerpf(_display_progress, _target_progress, 1.0 - exp(-10.0 * delta))
	if _load_done:
		_display_progress = minf(1.0, _display_progress + delta * 1.4)
	if _progress_bar != null:
		_progress_bar.value = clampf(_display_progress * 100.0, 0.0, 100.0)

	var min_t: float = 0.0 if _is_automated_run() else MIN_SPLASH_TIME
	if _load_done and _elapsed >= min_t:
		_enter_main_menu()

func _enter_main_menu() -> void:
	if _transitioning:
		return
	_transitioning = true
	var is_mob_os: bool = _is_real_mobile_os()
	var cmode: int = ResourceLoader.CACHE_MODE_REPLACE if _hot_reload else ResourceLoader.CACHE_MODE_REUSE
	if not is_mob_os:
		while _audio_warm_idx < _audio_warm_paths.size():
			_warm_next_audio_stream()
	if _subtitle_lbl != null:
		_subtitle_lbl.text = "Launching Hangar..."
	if _progress_bar != null:
		_progress_bar.value = 100.0
	var st := get_node_or_null("/root/SquadronState")
	if is_mob_os:
		# Never cover Android screen with an opaque black curtain before scene switch succeeds.
		if st != null and st.has_method("fade_out_scene_overlay"):
			st.call("fade_out_scene_overlay", 0.0)
		await get_tree().process_frame
		if not is_inside_tree():
			return
	else:
		if not _is_automated_run() and _fade_veil != null:
			var tw := create_tween()
			tw.set_trans(Tween.TRANS_SINE)
			tw.set_ease(Tween.EASE_IN_OUT)
			tw.tween_property(_fade_veil, "color", Color(BG_SPACE.r, BG_SPACE.g, BG_SPACE.b, 1.0), 0.14)
			await tw.finished
		if not is_inside_tree():
			return
		if st != null and st.has_method("begin_scene_fade") and not _is_automated_run():
			st.call("begin_scene_fade", BG_SPACE, 1.0)
			if st.has_method("schedule_scene_fade_fallback"):
				st.call("schedule_scene_fade_fallback", 0.90, 0.35)
			elif st.has_method("fade_out_scene_overlay"):
				st.call_deferred("fade_out_scene_overlay", 0.35)
	if _packed_menu == null:
		_packed_menu = ResourceLoader.load(TARGET_MENU_SCENE, "", cmode) as PackedScene
	var ch_err: Error = ERR_CANT_CREATE
	if _packed_menu != null:
		ch_err = get_tree().change_scene_to_packed(_packed_menu)
	if ch_err != OK:
		ch_err = get_tree().change_scene_to_file(TARGET_MENU_SCENE)
	if ch_err != OK:
		_transitioning = false
		if _fade_veil != null:
			_fade_veil.color.a = 0.0
		if st != null and st.has_method("fade_out_scene_overlay"):
			st.call("fade_out_scene_overlay", 0.0)
		if _subtitle_lbl != null:
			_subtitle_lbl.text = "Hangar load error (Err %d) - please restart the app" % int(ch_err)


class _BootVignetteScrim extends Control:
	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		if w <= 1.0 or h <= 1.0:
			return
		# Subtle dark bottom cinematic scrim for high-contrast title & progress bar
		var bands: int = 18
		var scrim_h: float = h * 0.38
		var y_start: float = h - scrim_h
		var step_h: float = scrim_h / float(bands)
		for i in range(bands):
			var u: float = float(i + 1) / float(bands)
			var a: float = pow(u, 1.85) * 0.84
			draw_rect(Rect2(0.0, y_start + float(i) * step_h, w, step_h + 1.0), Color(0.010, 0.016, 0.032, a), true)
		# Delicate top edge vignette for theatrical framing
		var top_h: float = h * 0.12
		var top_step: float = top_h / 8.0
		for j in range(8):
			var tu: float = 1.0 - float(j) / 8.0
			draw_rect(Rect2(0.0, float(j) * top_step, w, top_step + 1.0), Color(0.010, 0.016, 0.032, tu * tu * 0.36), true)


class _OmegaEmblemBadge extends Control:
	func _draw() -> void:
		var c := size * 0.5
		var r: float = minf(size.x, size.y) * 0.42
		SwUiTheme.draw_omega_emblem(self, c, r, Color(0.95, 0.72, 0.24, 1.0), 2.2)
