extends Control

# Lightweight Boot Loader & OTA Hot-Reload Transition Scene for Omega Squadrons.
# Ensures active OTA packs and caches are synchronized before entering main_menu.tscn.
# Strictly 7-bit ASCII.

const BG_SPACE: Color = Color(0.024, 0.035, 0.059, 1.0)
const OMEGA_GOLD: Color = Color(0.95, 0.72, 0.24, 1.0)
const TEXT_SUB: Color = Color(0.76, 0.84, 0.94, 0.92)

var _subtitle_lbl: Label = null

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)

	var bg := ColorRect.new()
	bg.color = BG_SPACE
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)

	var vb := VBoxContainer.new()
	vb.alignment = BoxContainer.ALIGNMENT_CENTER
	vb.add_theme_constant_override("separation", 12)
	center.add_child(vb)

	var title_lbl := Label.new()
	title_lbl.text = "OMEGA SQUADRONS"
	title_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title_lbl.add_theme_font_size_override("font_size", 34)
	title_lbl.add_theme_color_override("font_color", OMEGA_GOLD)
	vb.add_child(title_lbl)

	var ob := get_node_or_null("/root/OtaBoot")
	var hot_reload: bool = (ob != null and bool(ob.get("_hot_reload_pending")))
	var act_ver: String = str(ob.get("active_version")).strip_edges() if ob != null else ""

	_subtitle_lbl = Label.new()
	if hot_reload and not act_ver.is_empty():
		_subtitle_lbl.text = "Aktiviere Update v%s..." % act_ver
	elif hot_reload:
		_subtitle_lbl.text = "Lade Hangar neu..."
	else:
		_subtitle_lbl.text = "Lade Hangar..."
	_subtitle_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_subtitle_lbl.add_theme_font_size_override("font_size", 16)
	_subtitle_lbl.add_theme_color_override("font_color", TEXT_SUB)
	vb.add_child(_subtitle_lbl)

	var st := get_node_or_null("/root/SquadronState")
	if ob != null and bool(ob.get("ota_active")) and not act_ver.is_empty() and st != null:
		st.set("app_version", act_ver)

	_proceed_to_menu(hot_reload)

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

func _proceed_to_menu(hot_reload: bool) -> void:
	var ob := get_node_or_null("/root/OtaBoot")
	if hot_reload:
		if ob != null:
			ob.set("_hot_reload_pending", false)
		_clear_runtime_caches()
		await get_tree().process_frame
		await get_tree().process_frame
	else:
		await get_tree().process_frame
	if not is_inside_tree():
		return
	var scn := ResourceLoader.load("res://scenes/main_menu.tscn", "", ResourceLoader.CACHE_MODE_REPLACE) as PackedScene
	if scn != null:
		get_tree().change_scene_to_packed(scn)
	else:
		get_tree().change_scene_to_file("res://scenes/main_menu.tscn")
