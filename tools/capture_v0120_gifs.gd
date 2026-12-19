extends SceneTree

# Captures frame bursts at 960x540 for all 6 requested animated GIFs of Godot Squadrons v0.12.0:
# 1. Hangar Launch -> Hyperspace Jump
# 2. Hyperspace Arrival at Scarif
# 3. Hyperspace Arrival at Lucrehulk Orbital Docking Spire (EC Henry)
# 4. Buzz Droids Attack + Astromech Head Pop + Shake-Off
# 5. Death Star II Superlaser Charging -> Firing -> Impact
# 6. Kamino Storm Lightning Striking Venator Star Destroyer & ARC-170
# Strictly 7-bit ASCII.

var _out_dir: String = ""

func _init() -> void:
	for ua in OS.get_cmdline_user_args():
		if ua.begins_with("--out="):
			_out_dir = ua.substr(6)
	if _out_dir.is_empty():
		_out_dir = ProjectSettings.globalize_path("res://tools/render_out_gifs")
	DirAccess.make_dir_recursive_absolute(_out_dir)
	call_deferred("_run")

func _wait_frames(n: int) -> void:
	for _i in range(n):
		await process_frame

func _save_frame(clip: String, idx: int) -> void:
	var cdir := _out_dir.path_join(clip)
	DirAccess.make_dir_recursive_absolute(cdir)
	var img := root.get_texture().get_image()
	if img != null:
		img.save_png(cdir.path_join("f_%03d.png" % idx))

func _find_ally_cap(node: Node) -> Node3D:
	for ch in node.get_children():
		if ch is Node3D and str(ch.get("display_name")) == "Allied Flagship":
			return ch as Node3D
		var sub := _find_ally_cap(ch)
		if sub != null:
			return sub
	return null

func _run() -> void:
	var st := root.get_node("SquadronState")
	st.set("mobile_preview_enabled", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("default_cam_mode", 0)
	var bat_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var menu_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var hyp_scn := ResourceLoader.load("res://scenes/hyperspace_jump.tscn") as PackedScene

	# 1. Hangar Launch -> Hyperspace Tunnel (36 frames)
	print("GIF_CLIP: 01_hangar_launch_hyperspace")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	var menu := menu_scn.instantiate() as Node3D
	root.add_child(menu)
	await _wait_frames(12)
	var ui_p := menu.get("_ui_panel") as Control
	if ui_p != null:
		ui_p.visible = false
	menu.set_process(false)
	menu.call("_start_hangar_launch", "res://scenes/starfighter_battle.tscn")
	menu.set("_launch_preview_mode", true)
	for i in range(26):
		var t_val := lerpf(0.0, 2.08, float(i) / 25.0)
		menu.call("_apply_launch_frame", t_val)
		await _wait_frames(2)
		_save_frame("01_hangar_launch_hyperspace", i)
	menu.queue_free()
	await _wait_frames(4)
	var hyp := hyp_scn.instantiate() as Node3D
	root.add_child(hyp)
	hyp.set_process(true)
	await _wait_frames(2)
	for i in range(10):
		await _wait_frames(3)
		_save_frame("01_hangar_launch_hyperspace", 26 + i)
	hyp.queue_free()
	await _wait_frames(4)

	# 2. Hyperspace Arrival at Scarif (38 frames)
	print("GIF_CLIP: 02_hyperspace_arrival_scarif")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", true)
	var b_sc := bat_scn.instantiate() as Node3D
	root.add_child(b_sc)
	await _wait_frames(1)
	for i in range(38):
		await _wait_frames(2)
		_save_frame("02_hyperspace_arrival_scarif", i)
	b_sc.queue_free()
	await _wait_frames(4)

	# 3. Hyperspace Arrival at Lucrehulk Docking Spire (38 frames)
	print("GIF_CLIP: 03_hyperspace_arrival_lucrehulk")
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "lucrehulk_dock")
	st.set("selected_ship_id", "arc170")
	st.set("arriving_from_hyperspace", true)
	var b_lh := bat_scn.instantiate() as Node3D
	root.add_child(b_lh)
	await _wait_frames(1)
	for i in range(38):
		await _wait_frames(2)
		_save_frame("03_hyperspace_arrival_lucrehulk", i)
	b_lh.queue_free()
	await _wait_frames(4)

	# 4. Buzz Droids Attack + Astromech Head Pop + Boost/Wing-Fold Shake-Off (40 frames)
	print("GIF_CLIP: 04_buzz_droids_attack")
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "eta2_anakin")
	st.set("arriving_from_hyperspace", false)
	var b_bz := bat_scn.instantiate() as Node3D
	root.add_child(b_bz)
	await _wait_frames(12)
	var pl_bz: Node3D = b_bz.get("_player")
	if pl_bz != null:
		pl_bz.set_process(false)
		var ext_b: float = float(pl_bz.get("_extent"))
		var cam_w := pl_bz.to_global(Vector3(-ext_b * 0.62, ext_b * 0.56, ext_b * 0.88))
		var look_w := pl_bz.to_global(Vector3(-ext_b * 0.05, ext_b * 0.12, -ext_b * 0.12))
		pl_bz.call("set_preview_camera", cam_w, look_w, pl_bz.global_transform.basis.y, 58.0)
		pl_bz.call("trigger_buzz_droid_attack", false, false)
		for i in range(40):
			if i == 14:
				pl_bz.call("trigger_buzz_droid_attack", true, true)
			elif i == 26:
				pl_bz.call("shake_off_buzz_droids", "boost")
				pl_bz.call("set_wings_folded_instant", true)
			pl_bz.call("advance_buzz_preview", 0.09)
			await _wait_frames(2)
			_save_frame("04_buzz_droids_attack", i)
	b_bz.queue_free()
	await _wait_frames(4)

	# 5. Death Star II Superlaser Charge -> Beam -> Cruiser Impact (38 frames)
	print("GIF_CLIP: 05_death_star_superlaser")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "endor_executor")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	var b_ds := bat_scn.instantiate() as Node3D
	root.add_child(b_ds)
	await _wait_frames(12)
	var pl_ds: Node3D = b_ds.get("_player")
	var vfx_ds: Node3D = b_ds.get("_vfx")
	if pl_ds != null:
		pl_ds.set_process(false)
		pl_ds.call("set_preview_camera", Vector3(-180.0, 210.0, 340.0), Vector3(120.0, 300.0, -1450.0), Vector3.UP, 66.0)
	for i in range(38):
		var ph := lerpf(0.0, 8.2, float(i) / 37.0)
		b_ds.set("_endor_laser_t", ph)
		b_ds.call("_update_endor_superlaser", 0.01)
		if vfx_ds != null and ph >= 2.2 and ph <= 5.8 and i % 4 == 0:
			vfx_ds.call("spawn_explosion", Vector3(-440.0 + randf_range(-45.0, 45.0), 134.0 + randf_range(-18.0, 22.0), -820.0 + randf_range(-35.0, 35.0)), 6.2, Color(1.0, 0.56, 0.14), true)
		await _wait_frames(2)
		_save_frame("05_death_star_superlaser", i)
	b_ds.queue_free()
	await _wait_frames(4)

	# 6. Kamino Storm Lightning Striking Venator Star Destroyer & ARC-170 (36 frames)
	print("GIF_CLIP: 06_kamino_lightning_strike")
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "kamino")
	st.set("selected_ship_id", "arc170")
	st.set("arriving_from_hyperspace", false)
	var b_km := bat_scn.instantiate() as Node3D
	root.add_child(b_km)
	await _wait_frames(14)
	var pl_km: Node3D = b_km.get("_player")
	var wl_km: Node3D = b_km.get("_water_lightning")
	var hud_km: Node = b_km.get("_hud")
	var ven := _find_ally_cap(b_km)
	if pl_km != null:
		pl_km.set_process(false)
		pl_km.global_position = Vector3(-110.0, -92.0, 120.0)
		pl_km.call("set_preview_camera", Vector3(-140.0, -68.0, 285.0), Vector3(-190.0, -20.0, -140.0), Vector3.UP, 68.0)
	for i in range(36):
		if wl_km != null:
			if i == 6 and ven != null:
				wl_km.call("trigger_player_strike", ven, null, false)
			elif i == 19 and pl_km != null:
				wl_km.call("trigger_player_strike", pl_km, hud_km, false)
		await _wait_frames(2)
		_save_frame("06_kamino_lightning_strike", i)
	b_km.queue_free()
	await _wait_frames(4)

	print("V0120_GIFS_RESULT: V0120_GIFS_PASS")
	quit(0)
