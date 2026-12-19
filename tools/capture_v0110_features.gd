extends SceneTree

# Focused v0.11.0 browser-game parity verification & screenshot capture (Desktop Forward+ 1600x900).
# Strictly 7-bit ASCII.

var _out_dir: String = ""

func _init() -> void:
	for ua in OS.get_cmdline_user_args():
		if ua.begins_with("--out="):
			_out_dir = ua.substr(6)
	if _out_dir.is_empty():
		_out_dir = ProjectSettings.globalize_path("res://tools/render_out_v0110")
	DirAccess.make_dir_recursive_absolute(_out_dir)
	call_deferred("_run")

func _wait_frames(n: int) -> void:
	for _i in range(n):
		await process_frame

func _snap(filename: String) -> void:
	await _wait_frames(6)
	var img := root.get_texture().get_image()
	if img == null:
		push_error("V0110_CAPTURE: null image for " + filename)
		return
	var fp := _out_dir.path_join(filename)
	var err := img.save_png(fp)
	if err != OK:
		push_error("V0110_CAPTURE: failed save %s (err=%d)" % [fp, err])
	else:
		print("V0110_SNAP: %s (%dx%d)" % [filename, img.get_width(), img.get_height()])

func _run() -> void:
	var ok := true
	var st := root.get_node("SquadronState")
	st.set("mobile_preview_enabled", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("arriving_from_hyperspace", false)
	st.set("default_cam_mode", 0)
	var bat_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene

	# 1. X-Wing Cockpit Firing with Red Muzzle Flash Illumination
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "xwing")
	var bat1 := bat_scn.instantiate() as Node3D
	root.add_child(bat1)
	await _wait_frames(18)
	var pl1: Node3D = bat1.get("_player")
	var vfx1: Node3D = bat1.get("_vfx")
	if pl1 != null:
		pl1.set_process(false)
		pl1.call("set_cockpit_fire_preview", Color(1.0, 0.22, 0.14))
		if vfx1 != null:
			var fwd1 := -pl1.global_transform.basis.z
			var rt1 := pl1.global_transform.basis.x
			vfx1.call("fire_bolt", pl1.global_position + fwd1 * 8.0 - rt1 * 3.8, fwd1, 45.0, Color(1.0, 0.22, 0.14), 1.6, 1.3, "alliance", 0.0, false)
			vfx1.call("fire_bolt", pl1.global_position + fwd1 * 8.0 + rt1 * 3.8, fwd1, 45.0, Color(1.0, 0.22, 0.14), 1.6, 1.3, "alliance", 0.0, false)
	await _snap("v0110_01_cockpit_muzzle_light.png")
	bat1.queue_free()
	await _wait_frames(6)

	# 2. Kamino Cockpit Raindrops + Radial Water Streaks + Lightning Glint
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "kamino")
	st.set("selected_ship_id", "arc170")
	var bat2 := bat_scn.instantiate() as Node3D
	root.add_child(bat2)
	await _wait_frames(18)
	var pl2: Node3D = bat2.get("_player")
	var lens2: Node = bat2.get("_lens_fx")
	if pl2 != null:
		pl2.set_process(false)
		pl2.global_position = Vector3(0.0, -142.0, 220.0)
		pl2.call("set_cockpit_fire_preview", Color(0.28, 0.88, 1.0))
	if lens2 != null:
		lens2.call("trigger_rain_preview", true, 0.72)
	else:
		push_error("V0110_CAPTURE: missing _lens_fx on Kamino")
		ok = false
	await _snap("v0110_02_kamino_cockpit_rain.png")
	bat2.queue_free()
	await _wait_frames(6)

	# 3. Ship Crash Animations (TIE corkscrew + X-Wing snap-roll) + Upgraded Shockwave Ring Explosion
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "endor_executor")
	st.set("selected_ship_id", "xwing")
	var bat3 := bat_scn.instantiate() as Node3D
	root.add_child(bat3)
	await _wait_frames(18)
	var pl3: Node3D = bat3.get("_player")
	var cfx3: Node3D = bat3.get("_crash_fx")
	var vfx3: Node3D = bat3.get("_vfx")
	if pl3 != null and cfx3 != null and vfx3 != null:
		var fwd3 := -pl3.global_transform.basis.z
		var rt3 := pl3.global_transform.basis.x
		var p_tie := pl3.global_position + fwd3 * 68.0 - rt3 * 18.0 + Vector3(0.0, 6.0, 0.0)
		var p_xw := pl3.global_position + fwd3 * 88.0 + rt3 * 22.0 + Vector3(0.0, -4.0, 0.0)
		var p_exp := pl3.global_position + fwd3 * 105.0 + Vector3(0.0, 12.0, 0.0)
		cfx3.call("spawn_crash", "tie_fighter", Transform3D(Basis.IDENTITY, p_tie), Vector3(-16.0, -10.0, -32.0), vfx3, true, -135.0, false, 6.0)
		cfx3.call("spawn_crash", "xwing", Transform3D(Basis.IDENTITY, p_xw), Vector3(14.0, -12.0, -28.0), vfx3, true, -135.0, false, 6.0)
		vfx3.call("spawn_explosion", p_exp, 3.2, Color(1.0, 0.56, 0.14), false)
		await _wait_frames(14)
	else:
		push_error("V0110_CAPTURE: missing _crash_fx or _vfx")
		ok = false
	await _snap("v0110_03_ship_crashes_explosion.png")
	bat3.queue_free()
	await _wait_frames(6)

	# 4. Star Wars Diagonal Film Wipe + Clean Cinematic UI Hiding
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	var bat4 := bat_scn.instantiate() as Node3D
	root.add_child(bat4)
	await _wait_frames(18)
	var hud4: Node = bat4.get("_hud")
	var wipe4: Node = bat4.get("_sw_wipe")
	if hud4 != null and wipe4 != null:
		hud4.call("set_cinematic_hud_hidden", true)
		wipe4.call("set_preview_wipe", 0.50, "diagonal")
	else:
		push_error("V0110_CAPTURE: missing _hud or _sw_wipe")
		ok = false
	await _snap("v0110_04_star_wars_wipe_ui_hide.png")
	bat4.queue_free()
	await _wait_frames(4)

	print("V0110_CAPTURE_RESULT: %s" % ("V0110_CAPTURE_PASS" if ok else "V0110_CAPTURE_FAIL"))
	quit(0 if ok else 1)
