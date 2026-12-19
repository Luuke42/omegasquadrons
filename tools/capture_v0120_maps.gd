extends SceneTree

# Captures 12 crisp 1600x900 Desktop Forward+ screenshots for Godot Squadrons v0.12.0:
# EC Henry Lucrehulk Docking Spire, Flyable Lucrehulk Interior Reactor Cathedral,
# all 10 new theaters, and the expanded 25-map 3956 BBY -> 35 ABY timeline.
# Strictly 7-bit ASCII.

var _out_dir: String = ""

func _init() -> void:
	for ua in OS.get_cmdline_user_args():
		if ua.begins_with("--out="):
			_out_dir = ua.substr(6)
	if _out_dir.is_empty():
		_out_dir = ProjectSettings.globalize_path("res://tools/render_out_v0120")
	DirAccess.make_dir_recursive_absolute(_out_dir)
	call_deferred("_run")

func _wait_frames(n: int) -> void:
	for _i in range(n):
		await process_frame

func _snap(filename: String) -> void:
	await _wait_frames(8)
	var img := root.get_texture().get_image()
	if img == null:
		push_error("V0120_CAPTURE: null image for " + filename)
		return
	var fp := _out_dir.path_join(filename)
	var err := img.save_png(fp)
	if err != OK:
		push_error("V0120_CAPTURE: save failed %s (err=%d)" % [fp, err])
	else:
		print("V0120_SNAP: %s (%dx%d)" % [filename, img.get_width(), img.get_height()])

func _load_theater(st: Node, bat_scn: PackedScene, map_id: String, era: String, fac: String, ship_id: String) -> Node3D:
	st.set("selected_era", era)
	st.set("selected_faction", fac)
	st.set("selected_map_id", map_id)
	st.set("selected_ship_id", ship_id)
	var bat := bat_scn.instantiate() as Node3D
	root.add_child(bat)
	await _wait_frames(14)
	return bat

func _run() -> void:
	var ok := true
	var st := root.get_node("SquadronState")
	st.set("mobile_preview_enabled", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("arriving_from_hyperspace", false)
	st.set("default_cam_mode", 0)
	var bat_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene

	# 1. EC Henry Lucrehulk Orbital Docking Spire + Exterior Flyable Lucrehulk
	var b1 := await _load_theater(st, bat_scn, "lucrehulk_dock", "clone_wars", "alliance", "arc170")
	var pl1: Node3D = b1.get("_player")
	if pl1 != null:
		pl1.set_process(false)
		pl1.call("set_preview_camera", Vector3(-185.0, 210.0, 290.0), Vector3(85.0, 145.0, -1280.0), Vector3.UP, 66.0)
	await _snap("v0120_01_lucrehulk_dock_ec_henry.png")

	# 2. INSIDE Flyable Lucrehulk Hangar Bay looking straight into glowing Main Reactor Cathedral!
	if pl1 != null:
		pl1.call("set_preview_camera", Vector3(0.0, 122.0, -320.0), Vector3(0.0, 118.0, -720.0), Vector3.UP, 74.0)
	await _snap("v0120_02_lucrehulk_interior_reactor.png")
	b1.queue_free()
	await _wait_frames(4)

	# 3..11. Remaining 9 New Theaters
	var shots := [
		["fondor", "gcw", "alliance", "xwing", "v0120_03_fondor_shipyards.png", Vector3(-42.0, 165.0, 190.0), Vector3(0.0, 130.0, -680.0), 66.0],
		["star_forge", "old_republic", "alliance", "aurek", "v0120_04_star_forge.png", Vector3(-60.0, 140.0, 320.0), Vector3(0.0, 20.0, -2100.0), 68.0],
		["geonosis_rings", "clone_wars", "alliance", "delta7", "v0120_05_geonosis_rings.png", Vector3(-35.0, 145.0, 280.0), Vector3(45.0, 112.0, -320.0), 66.0],
		["mustafar", "clone_wars", "alliance", "eta2_mustafar", "v0120_06_mustafar.png", Vector3(40.0, 82.0, 260.0), Vector3(-110.0, -65.0, -680.0), 68.0],
		["ds2_reactor", "gcw", "alliance", "falcon", "v0120_07_ds2_reactor_core.png", Vector3(0.0, 128.0, 360.0), Vector3(0.0, 120.0, -60.0), 76.0],
		["vong_coruscant", "sequel", "alliance", "xj_wing", "v0120_08_vong_worldship.png", Vector3(-45.0, 160.0, 260.0), Vector3(0.0, 180.0, -1550.0), 68.0],
		["starkiller_base", "sequel", "alliance", "xwing_t70", "v0120_09_starkiller_base.png", Vector3(-45.0, 175.0, 340.0), Vector3(0.0, 120.0, -1960.0), 68.0],
		["supremacy_dqar", "sequel", "alliance", "xwing_t70", "v0120_10_supremacy_dqar.png", Vector3(-80.0, 220.0, 320.0), Vector3(0.0, 125.0, -1420.0), 68.0],
		["exegol", "sequel", "alliance", "xwing_t70", "v0120_11_exegol_storm.png", Vector3(-35.0, 180.0, 240.0), Vector3(0.0, 160.0, -1100.0), 68.0],
	]
	for s in shots:
		var bi := await _load_theater(st, bat_scn, str(s[0]), str(s[1]), str(s[2]), str(s[3]))
		var pli: Node3D = bi.get("_player")
		if pli != null:
			pli.set_process(false)
			pli.call("set_preview_camera", s[5] as Vector3, s[6] as Vector3, Vector3.UP, float(s[7]))
		else:
			push_error("V0120_CAPTURE: missing player on " + str(s[0]))
			ok = false
		await _snap(str(s[4]))
		bi.queue_free()
		await _wait_frames(4)

	# 12. Main Menu 25-Map Chronological Timeline (3956 BBY -> 35 ABY) featuring Lucrehulk Dock
	st.set("selected_map_id", "lucrehulk_dock")
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "arc170")
	var menu_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var menu := menu_scn.instantiate() as Node3D
	root.add_child(menu)
	await _wait_frames(16)
	if menu.has_method("_switch_tab"):
		menu.call("_switch_tab", "assault")
	await _wait_frames(8)
	await _snap("v0120_12_timeline_25_maps.png")
	menu.queue_free()
	await _wait_frames(4)

	print("V0120_CAPTURE_RESULT: %s" % ("V0120_CAPTURE_PASS" if ok else "V0120_CAPTURE_FAIL"))
	quit(0 if ok else 1)
