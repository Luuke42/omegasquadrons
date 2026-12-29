extends Control

# Cinematic 2-Second Legal & Creator Attribution Intro Screen + OTA Hot-Reload Loader for Omega Squadrons.
# Displayed for 2.0s right after the Godot boot splash while main_menu.tscn preloads in the background.
# Uses safe synchronous loading on mobile/OTA hot-reload (never deep cache replacement)
# and threaded CACHE_MODE_REUSE preloading on desktop with explicit error handling.
# Strictly 7-bit ASCII.

const TARGET_MENU_SCENE: String = "res://scenes/main_menu.tscn"
const SPLASH_ART_PATH: String = "res://assets/boot_splash_awing.jpg"
const BG_SPACE: Color = Color(0.012, 0.018, 0.036, 1.0)
const OMEGA_GOLD: Color = Color(0.95, 0.72, 0.24, 1.0)
const OMEGA_SAND: Color = Color(0.96, 0.82, 0.50, 0.95)
const HOLO_ICE: Color = Color(0.56, 0.86, 0.98, 0.96)
const TEXT_MAIN: Color = Color(0.90, 0.94, 0.98, 0.96)
const TEXT_SUB: Color = Color(0.80, 0.88, 0.95, 0.93)
const INTRO_DISCLAIMER_TIME: float = 2.0
const MIN_SPLASH_TIME: float = 0.40

const LEGAL_BADGE_TEXT: String = "NON-COMMERCIAL  |  OPEN-SOURCE FAN PROJECT  |  GNU AGPL-3.0"
const LEGAL_DISCLAIMER_TEXT: String = "Omega Squadrons is an independent, non-commercial, open-source fan project with zero monetization (no sales, ads, or donations). It is NOT affiliated with, endorsed, sponsored, or approved by The Walt Disney Company, Lucasfilm Ltd. LLC, or Electronic Arts. Star Wars and all related trademarks belong to their respective owners. Built using freely available Creative Commons, Public Domain, and community fan assets."
const CREDITS_HINT_TEXT: String = "Full asset licenses, Creative Commons attributions & legal details in CREDITS (Main Menu)."

const CREATOR_NAMES: PackedStringArray = [
	"_Vadim2020_ (Maha_Knox)",
	"A308 Digital",
	"ARKON MAREK",
	"Blue-Six6",
	"bruhepic925",
	"chuckcg",
	"Constantin Stephan",
	"Cpt.Kirk",
	"daltourdart",
	"dandruffkielbasa",
	"DanielAndersson",
	"DrEgguin",
	"Eliott LH",
	"ESA Copernicus / AWS Open Data",
	"Escape Order 42",
	"Fate of the Galaxy Community",
	"flannelandfilm",
	"ForkyForklift",
	"Godot Engine 4.8",
	"HeresyLordCZ",
	"hobbit84",
	"IGB",
	"ImADefaultCube117",
	"Just Ryk",
	"LarsH.",
	"Loire Dessin Patrimoine 3D",
	"lolqeeeeeeeeee",
	"Mind Mulch for The Masses",
	"OpenGalaxy Community",
	"Orbital Ring-Dock",
	"Pedro Valim",
	"Public Domain Orchestral Archives",
	"Quiznos323",
	"R3negadeAidan",
	"Rowen Halpern",
	"smithson17",
	"StrangeUsernames1",
	"Stym",
	"super7",
	"Teck S.",
	"tegnemaskin",
	"The Modena Chamber Orchestra",
	"ThrillDaWill",
]

var _splash_rect: TextureRect = null
var _intro_card: PanelContainer = null
var _legal_section: VBoxContainer = null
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
	"res://assets/music/jupiter.mp3",
	"res://assets/fotg/sfx/beep01_toggle.wav",
	"res://assets/fotg/sfx/beep06_positive.wav",
]

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)

	var ob := get_node_or_null("/root/OtaBoot")
	_hot_reload = (ob != null and bool(ob.get("_hot_reload_pending")))
	var act_ver: String = str(ob.get("active_version")).strip_edges() if ob != null else ""

	var st := get_node_or_null("/root/SquadronState")
	if ob != null and bool(ob.get("ota_active")) and not act_ver.is_empty() and st != null:
		st.set("app_version", act_ver)
	if st != null and st.has_method("load_settings"):
		st.call("load_settings")
	if st != null and st.has_method("apply_mobile_ui_scale"):
		st.call("apply_mobile_ui_scale")

	_build_splash_ui()

	if _subtitle_lbl != null:
		if _hot_reload and not act_ver.is_empty():
			_subtitle_lbl.text = "Activating update v%s..." % act_ver
			_subtitle_lbl.visible = true
		else:
			_subtitle_lbl.text = ""
			_subtitle_lbl.visible = false
	if _legal_section != null and _hot_reload:
		_legal_section.visible = false

	_begin_boot_sequence()

func _make_hairline(col: Color) -> ColorRect:
	var line := ColorRect.new()
	line.color = col
	line.custom_minimum_size = Vector2(0.0, 1.0)
	line.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	line.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return line

func _build_splash_ui() -> void:
	var st := get_node_or_null("/root/SquadronState")
	var vp_sz: Vector2 = get_viewport_rect().size
	var is_mob: bool = _is_real_mobile_os() or (st != null and st.has_method("is_mobile_platform") and bool(st.call("is_mobile_platform"))) or (st != null and st.has_method("is_mobile_mode") and bool(st.call("is_mobile_mode"))) or (vp_sz.y > 0.0 and vp_sz.y < 640.0)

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
	_splash_rect.modulate = Color(1.0, 1.0, 1.0, 1.0) if _hot_reload else Color(0.58, 0.66, 0.80, 0.24)

	var scrim := _BootVignetteScrim.new()
	scrim.name = "BootVignetteScrim"
	scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	scrim.set("dense_mode", not _hot_reload)
	add_child(scrim)

	var outer_margin := MarginContainer.new()
	outer_margin.name = "IntroOuterMargin"
	outer_margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	outer_margin.mouse_filter = Control.MOUSE_FILTER_IGNORE
	outer_margin.add_theme_constant_override("margin_left", 24 if is_mob else 96)
	outer_margin.add_theme_constant_override("margin_right", 24 if is_mob else 96)
	outer_margin.add_theme_constant_override("margin_top", 14 if is_mob else 40)
	outer_margin.add_theme_constant_override("margin_bottom", 14 if is_mob else 40)
	add_child(outer_margin)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	outer_margin.add_child(center)

	_intro_card = PanelContainer.new()
	_intro_card.name = "IntroLegalCard"
	_intro_card.custom_minimum_size = Vector2(680.0 if is_mob else 980.0, 0.0)
	_intro_card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var card_sb := StyleBoxFlat.new()
	card_sb.bg_color = Color(0.014, 0.020, 0.038, 0.84 if not _hot_reload else 0.72)
	card_sb.border_color = Color(0.95, 0.72, 0.24, 0.42)
	card_sb.set_border_width_all(1)
	card_sb.border_width_top = 2
	card_sb.border_width_bottom = 2
	card_sb.set_corner_radius_all(6)
	card_sb.content_margin_left = 20 if is_mob else 38
	card_sb.content_margin_right = 20 if is_mob else 38
	card_sb.content_margin_top = 14 if is_mob else 28
	card_sb.content_margin_bottom = 14 if is_mob else 24
	_intro_card.add_theme_stylebox_override("panel", card_sb)
	center.add_child(_intro_card)

	var vb := VBoxContainer.new()
	vb.alignment = BoxContainer.ALIGNMENT_CENTER
	vb.add_theme_constant_override("separation", 7 if is_mob else 13)
	vb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_intro_card.add_child(vb)

	var title_row := HBoxContainer.new()
	title_row.alignment = BoxContainer.ALIGNMENT_CENTER
	title_row.add_theme_constant_override("separation", 10 if is_mob else 14)
	title_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(title_row)

	var emblem := _OmegaEmblemBadge.new()
	emblem.custom_minimum_size = Vector2(24.0 if is_mob else 32.0, 24.0 if is_mob else 32.0)
	emblem.mouse_filter = Control.MOUSE_FILTER_IGNORE
	title_row.add_child(emblem)

	var title_lbl := Label.new()
	title_lbl.name = "IntroTitleLabel"
	title_lbl.text = "OMEGA SQUADRONS"
	title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title_lbl.add_theme_font_size_override("font_size", 22 if is_mob else 34)
	title_lbl.add_theme_color_override("font_color", OMEGA_GOLD)
	title_lbl.add_theme_color_override("font_shadow_color", Color(0.0, 0.0, 0.0, 0.85))
	title_lbl.add_theme_constant_override("shadow_offset_x", 1)
	title_lbl.add_theme_constant_override("shadow_offset_y", 2)
	title_row.add_child(title_lbl)

	var ver_str: String = str(st.call("get_display_version")) if (st != null and st.has_method("get_display_version")) else ""
	if not ver_str.is_empty():
		var ver_lbl := Label.new()
		ver_lbl.text = ver_str
		ver_lbl.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
		ver_lbl.add_theme_font_size_override("font_size", 11 if is_mob else 14)
		ver_lbl.add_theme_color_override("font_color", Color(0.96, 0.78, 0.44, 0.90))
		title_row.add_child(ver_lbl)

	_legal_section = VBoxContainer.new()
	_legal_section.name = "IntroLegalSection"
	_legal_section.alignment = BoxContainer.ALIGNMENT_CENTER
	_legal_section.add_theme_constant_override("separation", 6 if is_mob else 11)
	_legal_section.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(_legal_section)

	var badge_lbl := Label.new()
	badge_lbl.name = "IntroLegalBadge"
	badge_lbl.text = LEGAL_BADGE_TEXT
	badge_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	badge_lbl.add_theme_font_size_override("font_size", 11 if is_mob else 14)
	badge_lbl.add_theme_color_override("font_color", OMEGA_SAND)
	_legal_section.add_child(badge_lbl)

	_legal_section.add_child(_make_hairline(Color(0.95, 0.72, 0.24, 0.34)))

	var legal_lbl := Label.new()
	legal_lbl.name = "IntroLegalDisclaimer"
	legal_lbl.text = LEGAL_DISCLAIMER_TEXT
	legal_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	legal_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	legal_lbl.custom_minimum_size = Vector2(640.0 if is_mob else 900.0, 0.0)
	legal_lbl.add_theme_font_size_override("font_size", 11 if is_mob else 15)
	legal_lbl.add_theme_color_override("font_color", TEXT_MAIN)
	legal_lbl.add_theme_constant_override("line_spacing", 2 if is_mob else 4)
	_legal_section.add_child(legal_lbl)

	_legal_section.add_child(_make_hairline(Color(0.56, 0.86, 0.98, 0.22)))

	var creators_hdr := Label.new()
	creators_hdr.name = "IntroCreatorsHeading"
	creators_hdr.text = "COMMUNITY & THIRD-PARTY ASSET CREATORS"
	creators_hdr.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	creators_hdr.add_theme_font_size_override("font_size", 10 if is_mob else 13)
	creators_hdr.add_theme_color_override("font_color", OMEGA_GOLD)
	_legal_section.add_child(creators_hdr)

	var creators_lbl := Label.new()
	creators_lbl.name = "IntroCreatorsList"
	creators_lbl.text = "  *  ".join(CREATOR_NAMES)
	creators_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	creators_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	creators_lbl.custom_minimum_size = Vector2(640.0 if is_mob else 900.0, 0.0)
	creators_lbl.add_theme_font_size_override("font_size", 10 if is_mob else 13)
	creators_lbl.add_theme_color_override("font_color", TEXT_SUB)
	creators_lbl.add_theme_constant_override("line_spacing", 2 if is_mob else 4)
	_legal_section.add_child(creators_lbl)

	var pb_center := CenterContainer.new()
	pb_center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(pb_center)

	_progress_bar = ProgressBar.new()
	_progress_bar.custom_minimum_size = Vector2(280.0 if is_mob else 420.0, 5.0 if is_mob else 6.0)
	_progress_bar.min_value = 0.0
	_progress_bar.max_value = 100.0
	_progress_bar.value = 8.0
	_progress_bar.show_percentage = false
	var pb_bg := StyleBoxFlat.new()
	pb_bg.bg_color = Color(0.03, 0.05, 0.09, 0.85)
	pb_bg.border_color = Color(0.95, 0.72, 0.24, 0.34)
	pb_bg.set_border_width_all(1)
	pb_bg.set_corner_radius_all(3)
	var pb_fill := StyleBoxFlat.new()
	pb_fill.bg_color = OMEGA_GOLD
	pb_fill.set_corner_radius_all(3)
	_progress_bar.add_theme_stylebox_override("background", pb_bg)
	_progress_bar.add_theme_stylebox_override("fill", pb_fill)
	pb_center.add_child(_progress_bar)

	var credits_hint := Label.new()
	credits_hint.name = "IntroCreditsHint"
	credits_hint.text = CREDITS_HINT_TEXT
	credits_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	credits_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	credits_hint.add_theme_font_size_override("font_size", 10 if is_mob else 13)
	credits_hint.add_theme_color_override("font_color", HOLO_ICE)
	credits_hint.visible = not _hot_reload
	vb.add_child(credits_hint)

	_subtitle_lbl = Label.new()
	_subtitle_lbl.text = ""
	_subtitle_lbl.visible = false
	_subtitle_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_subtitle_lbl.add_theme_font_size_override("font_size", 12 if is_mob else 14)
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

	if not _is_automated_run() and not _hot_reload and _intro_card != null:
		_intro_card.modulate.a = 0.0
		var fade_in := create_tween()
		fade_in.set_trans(Tween.TRANS_SINE)
		fade_in.set_ease(Tween.EASE_OUT)
		fade_in.tween_property(_intro_card, "modulate:a", 1.0, 0.22)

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
		# Avoid threaded CACHE_MODE_REPLACE on Android Mali Vulkan drivers; keep intro screen visible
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

	var min_t: float = 0.0 if _is_automated_run() else (MIN_SPLASH_TIME if _hot_reload else INTRO_DISCLAIMER_TIME)
	var time_frac: float = clampf(_elapsed / maxf(min_t, 0.001), 0.0, 1.0) if min_t > 0.0 else 1.0
	var combined_target: float = minf(_target_progress, 0.08 + 0.92 * time_frac) if not _hot_reload else _target_progress
	_display_progress = lerpf(_display_progress, combined_target, 1.0 - exp(-10.0 * delta))
	if _load_done and _elapsed >= min_t:
		_display_progress = 1.0
	if _progress_bar != null:
		_progress_bar.value = clampf(_display_progress * 100.0, 0.0, 100.0)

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
	if _progress_bar != null:
		_progress_bar.value = 100.0
	var st := get_node_or_null("/root/SquadronState")
	if not _is_automated_run() and _fade_veil != null:
		var tw := create_tween()
		tw.set_trans(Tween.TRANS_SINE)
		tw.set_ease(Tween.EASE_IN_OUT)
		tw.tween_property(_fade_veil, "color", Color(BG_SPACE.r, BG_SPACE.g, BG_SPACE.b, 1.0), 0.14 if is_mob_os else 0.18)
		await tw.finished
	if not is_inside_tree():
		return
	if st != null and st.has_method("begin_scene_fade") and not _is_automated_run():
		st.call("begin_scene_fade", BG_SPACE, 1.0)
		if st.has_method("schedule_scene_fade_fallback"):
			st.call("schedule_scene_fade_fallback", 1.15 if is_mob_os else 0.90, 0.35)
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
			_subtitle_lbl.visible = true


class _BootVignetteScrim extends Control:
	var dense_mode: bool = true

	func _draw() -> void:
		var w: float = size.x
		var h: float = size.y
		if w <= 1.0 or h <= 1.0:
			return
		if dense_mode:
			draw_rect(Rect2(0.0, 0.0, w, h), Color(0.010, 0.015, 0.030, 0.62), true)
			# Subtle ambient star dust behind the legal card
			var seed_v: int = 42017
			for s in range(64):
				seed_v = int((seed_v * 1103515245 + 12345) & 0x7fffffff)
				var sx: float = float(seed_v % 10000) / 10000.0 * w
				seed_v = int((seed_v * 1103515245 + 12345) & 0x7fffffff)
				var sy: float = float(seed_v % 10000) / 10000.0 * h
				var br: float = 0.25 + float(s % 5) * 0.12
				var rad: float = 1.0 if (s % 4 != 0) else 1.6
				draw_circle(Vector2(sx, sy), rad, Color(0.84, 0.90, 1.0, br * 0.55))
		# Subtle dark bottom cinematic scrim
		var bands: int = 18
		var scrim_h: float = h * 0.38
		var y_start: float = h - scrim_h
		var step_h: float = scrim_h / float(bands)
		for i in range(bands):
			var u: float = float(i + 1) / float(bands)
			var a: float = pow(u, 1.85) * 0.78
			draw_rect(Rect2(0.0, y_start + float(i) * step_h, w, step_h + 1.0), Color(0.008, 0.012, 0.026, a), true)
		# Delicate top edge vignette for theatrical framing
		var top_h: float = h * 0.14
		var top_step: float = top_h / 8.0
		for j in range(8):
			var tu: float = 1.0 - float(j) / 8.0
			draw_rect(Rect2(0.0, float(j) * top_step, w, top_step + 1.0), Color(0.008, 0.012, 0.026, tu * tu * 0.44), true)


class _OmegaEmblemBadge extends Control:
	func _draw() -> void:
		var c := size * 0.5
		var r: float = minf(size.x, size.y) * 0.42
		SwUiTheme.draw_omega_emblem(self, c, r, Color(0.95, 0.72, 0.24, 1.0), 2.2)
