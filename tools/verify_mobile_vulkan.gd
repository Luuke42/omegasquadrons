extends SceneTree

# Dedicated Godot 4.8 Mobile Vulkan renderer verification & screenshot capture (v0.16.4).
# Run with: --rendering-method mobile --resolution 1280x600 --script res://tools/verify_mobile_vulkan.gd -- --mobile-preview
# Strictly 7-bit ASCII.

var _out_dir: String = ""

func _init() -> void:
	for ua in OS.get_cmdline_user_args():
		if ua.begins_with("--out="):
			_out_dir = ua.substr(6)
	if _out_dir.is_empty():
		_out_dir = ProjectSettings.globalize_path("res://tools/render_out_mobile")
	DirAccess.make_dir_recursive_absolute(_out_dir)
	call_deferred("_run")

func _wait_frames(n: int) -> void:
	for _i in range(n):
		await process_frame

func _snap(filename: String) -> void:
	await _wait_frames(6)
	var img := root.get_texture().get_image()
	if img == null:
		push_error("MOBILE_VERIFY: null image for " + filename)
		return
	var fp := _out_dir.path_join(filename)
	var err := img.save_png(fp)
	if err != OK:
		push_error("MOBILE_VERIFY: save failed %s (err=%d)" % [fp, err])
	else:
		print("MOBILE_SNAP: %s (%dx%d)" % [filename, img.get_width(), img.get_height()])

func _bench_fps(label: String, frames: int = 60) -> float:
	await _wait_frames(12)
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var t0 := Time.get_ticks_usec()
	await _wait_frames(frames)
	var ms := float(Time.get_ticks_usec() - t0) / 1000.0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)
	var avg_ms := ms / float(maxi(1, frames))
	var fps := 1000.0 / maxf(0.01, avg_ms)
	print("MOBILE_VULKAN_BENCH_%s: %.1f FPS (%.2f ms/frame) @ %s scale=%.2f" % [
		label, fps, avg_ms, str(root.size), root.scaling_3d_scale
	])
	return fps

func _run() -> void:
	var ok := true
	var rm := RenderingServer.get_current_rendering_method()
	print("MOBILE_VERIFY_RENDERER: %s" % rm)
	var st := root.get_node("SquadronState")
	st.set("mobile_preview_enabled", true)
	st.set("mobile_control_mode", "auto")
	st.set("mobile_gfx_quality", "balanced")
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("arriving_from_hyperspace", false)
	st.set("default_cam_mode", 0)
	st.call("set_simulated_gamepad", false)

	if not bool(st.call("is_mobile_platform")) or not bool(st.call("should_show_touch_controls")):
		push_error("MOBILE_VERIFY: expected mobile platform with touch controls visible (mob=%s show=%s mode=%s pads=%s real=%s)" % [
			str(st.call("is_mobile_platform")), str(st.call("should_show_touch_controls")), str(st.get("active_input_mode")),
			str(Input.get_connected_joypads()), str(st.call("has_real_gamepad"))
		])
		ok = false

	# 1. Mobile Hangar Menu (20:9-ish landscape phone screen)
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "xwing")
	st.set("selected_map_id", "scarif")
	var menu_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var menu := menu_scn.instantiate() as Node3D
	root.add_child(menu)
	await _wait_frames(18)
	await _snap("01_mobile_hangar.png")
	menu.queue_free()
	await _wait_frames(4)

	# 2. Scarif Battle with Holographic Multi-Touch Controls + deflected stick
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	var bat_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var bat_s := bat_scn.instantiate() as Node3D
	root.add_child(bat_s)
	await _wait_frames(18)
	var tc_s: Node = bat_s.get("_touch_controls")
	var env_s: WorldEnvironment = bat_s.get("_world_env")
	if env_s != null and env_s.environment != null:
		if env_s.environment.ssao_enabled or env_s.environment.ssil_enabled or env_s.environment.ssr_enabled:
			push_error("MOBILE_VERIFY: heavy screen-space pass still enabled on Scarif!")
			ok = false
	if tc_s != null and tc_s.has_method("simulate_touch_state"):
		if not bool(tc_s.get("visible")):
			push_error("MOBILE_VERIFY: touch controls hidden on Scarif without gamepad!")
			ok = false
		tc_s.call("simulate_touch_state", -0.35, -0.22, 0.0, 0.78, true)
	else:
		push_error("MOBILE_VERIFY: missing _touch_controls on Scarif")
		ok = false
	await _snap("02_mobile_scarif_touch.png")
	var fps_s: float = await _bench_fps("SCARIF", 60)
	if fps_s < 60.0:
		push_error("MOBILE_VERIFY: SCARIF FPS %.1f < 60.0" % fps_s)
		ok = false
	bat_s.queue_free()
	await _wait_frames(6)

	# 3. Kamino Gerstner Ocean & Storm with Touch Controls under Mobile Vulkan
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "kamino")
	st.set("selected_ship_id", "arc170")
	var bat_k := bat_scn.instantiate() as Node3D
	root.add_child(bat_k)
	await _wait_frames(18)
	var pl_k: Node3D = bat_k.get("_player")
	if pl_k != null:
		pl_k.global_position = Vector3(0.0, -148.0, 260.0)
	var tc_k: Node = bat_k.get("_touch_controls")
	if tc_k != null:
		tc_k.call("simulate_touch_state", 0.25, 0.08, 0.0, 0.62, false)
	await _snap("03_mobile_kamino_ocean_touch.png")
	var fps_k: float = await _bench_fps("KAMINO", 60)
	if fps_k < 60.0:
		push_error("MOBILE_VERIFY: KAMINO FPS %.1f < 60.0" % fps_k)
		ok = false
	bat_k.queue_free()
	await _wait_frames(6)

	# 4. Coruscant Space Battle with Simulated Gamepad -> Auto-Hide Touch HUD!
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "arc170")
	var bat_c := bat_scn.instantiate() as Node3D
	root.add_child(bat_c)
	await _wait_frames(14)
	st.call("set_simulated_gamepad", true)
	await _wait_frames(8)
	var tc_c: Node = bat_c.get("_touch_controls")
	if tc_c == null or bool(tc_c.get("visible")):
		push_error("MOBILE_VERIFY: touch controls failed to auto-hide when gamepad connected!")
		ok = false
	if str(st.call("get_active_hud_input_hint")) != "pad0":
		push_error("MOBILE_VERIFY: expected pad0 hint when gamepad connected!")
		ok = false
	await _snap("04_mobile_coruscant_gamepad_auto.png")
	var fps_c: float = await _bench_fps("CORUSCANT", 60)
	if fps_c < 60.0:
		push_error("MOBILE_VERIFY: CORUSCANT FPS %.1f < 60.0" % fps_c)
		ok = false

	# 5. Mobile Pause Settings Overlay (check no vertical clipping on 1280x600 phone!)
	st.call("set_simulated_gamepad", false)
	await _wait_frames(4)
	var hud_c: Node = bat_c.get("_hud")
	if hud_c != null:
		hud_c.call("set_pause_open", true)
	await _snap("05_mobile_pause_settings.png")
	if tc_c != null and bool(tc_c.get("visible")):
		push_error("MOBILE_VERIFY: touch controls should be suppressed while paused!")
		ok = false
	bat_c.queue_free()
	await _wait_frames(6)

	# 6. Umbara Ground Fog Blanket + Thorns + Neon Ferns + Fireballs under Mobile Vulkan
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "umbara")
	st.set("selected_ship_id", "btlb_ywing")
	var bat_u := bat_scn.instantiate() as Node3D
	root.add_child(bat_u)
	await _wait_frames(18)
	var tc_u: Node = bat_u.get("_touch_controls")
	if tc_u != null:
		tc_u.call("simulate_touch_state", -0.18, 0.04, 0.0, 0.68, false)
	await _snap("06_mobile_umbara_fog.png")
	var fps_u: float = await _bench_fps("UMBARA", 60)
	if fps_u < 60.0:
		push_error("MOBILE_VERIFY: UMBARA FPS %.1f < 60.0" % fps_u)
		ok = false
	bat_u.queue_free()
	await _wait_frames(4)

	# 7. Mandalore Firestorm under Mobile Vulkan
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "mandalore")
	st.set("selected_ship_id", "xwing")
	var bat_m: Node3D = bat_scn.instantiate() as Node3D
	root.add_child(bat_m)
	await _wait_frames(18)
	var fps_m: float = await _bench_fps("MANDALORE", 60)
	if fps_m < 60.0:
		push_error("MOBILE_VERIFY: MANDALORE FPS %.1f < 60.0" % fps_m)
		ok = false
	bat_m.queue_free()
	await _wait_frames(4)

	# 8. Starkiller Base Snow Pines & Oscillator under Mobile Vulkan
	st.set("selected_era", "sequel")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "starkiller_base")
	st.set("selected_ship_id", "xwing_t70")
	var bat_sk: Node3D = bat_scn.instantiate() as Node3D
	root.add_child(bat_sk)
	await _wait_frames(18)
	var fps_sk: float = await _bench_fps("STARKILLER", 60)
	if fps_sk < 60.0:
		push_error("MOBILE_VERIFY: STARKILLER FPS %.1f < 60.0" % fps_sk)
		ok = false
	bat_sk.queue_free()
	await _wait_frames(4)

	# 9. Jakku Graveyard Overhaul under Mobile Vulkan
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "jakku")
	st.set("selected_ship_id", "xwing")
	var bat_j: Node3D = bat_scn.instantiate() as Node3D
	root.add_child(bat_j)
	await _wait_frames(18)
	var fps_j: float = await _bench_fps("JAKKU", 60)
	if fps_j < 60.0:
		push_error("MOBILE_VERIFY: JAKKU FPS %.1f < 60.0" % fps_j)
		ok = false
	bat_j.queue_free()
	await _wait_frames(4)

	st.call("clear_simulated_gamepad")
	print("MOBILE_VERIFY_RESULT: %s" % ("MOBILE_VERIFY_PASS" if ok else "MOBILE_VERIFY_FAIL"))
	quit(0 if ok else 1)
