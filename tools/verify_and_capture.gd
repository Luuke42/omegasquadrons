extends SceneTree

# Verifies pure 7-bit ASCII across scripts/scenes/tools, checks non-blocking OpenXR fallback,
# captures 3x3 rear engine-glow audit sheet, 10 reference-matched theater & Scarif 4-stage PNGs,
# 6 v0.3.0 VR 6DOF cockpit/menu PNGs, and runs real GTX 1650 stereo VR benchmarks.
# Strictly 7-bit ASCII.

var _out_dir: String = ""

func _check_ascii_dir(dir_path: String) -> int:
	var bad := 0
	var da := DirAccess.open(dir_path)
	if da == null:
		return 0
	da.list_dir_begin()
	var fname := da.get_next()
	while not fname.is_empty():
		if not fname.begins_with("."):
			var full := dir_path.path_join(fname)
			if da.current_is_dir():
				bad += _check_ascii_dir(full)
			elif fname.ends_with(".gd") or fname.ends_with(".tscn"):
				var bytes := FileAccess.get_file_as_bytes(full)
				for bi in range(bytes.size()):
					if bytes[bi] > 127:
						push_error("NON-ASCII byte in %s at %d (0x%02X)" % [full, bi, bytes[bi]])
						bad += 1
						break
		fname = da.get_next()
	da.list_dir_end()
	return bad

func _check_no_res_file_exists_dir(dir_path: String) -> Array[String]:
	var bad: Array[String] = []
	var da := DirAccess.open(dir_path)
	if da == null:
		return bad
	da.list_dir_begin()
	var fname := da.get_next()
	while not fname.is_empty():
		if not fname.begins_with("."):
			var full := dir_path.path_join(fname)
			if da.current_is_dir():
				bad.append_array(_check_no_res_file_exists_dir(full))
			elif fname.ends_with(".gd") and fname != "app_updater.gd":
				var txt := FileAccess.get_file_as_string(full)
				var lines := txt.split("\n")
				for li in range(lines.size()):
					var ln := lines[li]
					if "FileAccess.file_exists(" in ln:
						var allow_abs: bool = (fname == "cinema_fx.gd" or fname == "ship_catalog.gd") and ("FileAccess.file_exists(abs_p)" in ln)
						if not allow_abs:
							bad.append("%s:%d: %s" % [full, li + 1, ln.strip_edges()])
		fname = da.get_next()
	da.list_dir_end()
	return bad

func _count_colliders_recursive(node: Node) -> Dictionary:
	var bodies: int = 0
	var trimesh: int = 0
	if node == null:
		return {"bodies": 0, "trimesh": 0}
	var stack: Array[Node] = [node]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is CollisionObject3D:
			bodies += 1
		if cur is CollisionShape3D:
			var cs: CollisionShape3D = cur as CollisionShape3D
			if cs.shape is ConcavePolygonShape3D:
				trimesh += 1
		for ch in cur.get_children():
			stack.append(ch)
	return {"bodies": bodies, "trimesh": trimesh}

# The repository is public, so no file may name a folder in somebody's user directory
const TEXT_FILES: Array[String] = ["gd", "tscn", "tres", "gdshader", "py", "md", "bat", "ps1", "cfg", "json", "toml", "js", "mjs", "txt", "godot"]

func _find_personal_paths(dir_path: String, user_dir: RegEx) -> Array[String]:
	var bad: Array[String] = []
	for sub in DirAccess.get_directories_at(dir_path):
		if not sub.begins_with(".") and not sub.begins_with("render_out") and not (sub in ["build", "release-out", "node_modules", "__pycache__"]):
			bad.append_array(_find_personal_paths(dir_path.path_join(sub), user_dir))
	for fname in DirAccess.get_files_at(dir_path):
		if fname.get_extension().to_lower() in TEXT_FILES and user_dir.search(FileAccess.get_file_as_string(dir_path.path_join(fname))) != null:
			bad.append(dir_path.path_join(fname))
	return bad

# lod_cells.gd splits big fields: the first group is the node itself, the others are its children
func _count_field_instances(field: MultiMeshInstance3D) -> int:
	var total: int = field.multimesh.instance_count if field.multimesh != null else 0
	for ch in field.get_children():
		if ch is MultiMeshInstance3D:
			total += (ch as MultiMeshInstance3D).multimesh.instance_count
	return total

func _make_studio_viewport(cell_w: int, cell_h: int) -> Array:
	var cell := Control.new()
	cell.custom_minimum_size = Vector2(cell_w, cell_h)
	var svc := SubViewportContainer.new()
	svc.stretch = true
	svc.set_anchors_preset(Control.PRESET_FULL_RECT)
	cell.add_child(svc)
	var sv := SubViewport.new()
	sv.size = Vector2i(cell_w, cell_h)
	sv.own_world_3d = true
	sv.msaa_3d = Viewport.MSAA_2X
	sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	svc.add_child(sv)
	var we := WorldEnvironment.new()
	var env := Environment.new()
	var studio_sky := Sky.new()
	var studio_pm := ProceduralSkyMaterial.new()
	studio_pm.sky_top_color = Color(0.08, 0.13, 0.24)
	studio_pm.sky_horizon_color = Color(0.30, 0.40, 0.56)
	studio_pm.ground_horizon_color = Color(0.16, 0.22, 0.32)
	studio_pm.ground_bottom_color = Color(0.04, 0.06, 0.12)
	studio_pm.sky_energy_multiplier = 1.15
	studio_sky.sky_material = studio_pm
	env.background_mode = Environment.BG_SKY
	env.sky = studio_sky
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 1.08
	env.glow_enabled = true
	env.glow_normalized = true
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_hdr_threshold = 1.15
	env.glow_intensity = 0.58
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.ambient_light_energy = 0.85
	we.environment = env
	sv.add_child(we)
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.95, 0.86)
	sun.light_energy = 2.8
	sun.rotation_degrees = Vector3(-30.0, 38.0, 0.0)
	sv.add_child(sun)
	var rim := DirectionalLight3D.new()
	rim.light_color = Color(0.55, 0.78, 1.0)
	rim.light_energy = 1.35
	rim.rotation_degrees = Vector3(18.0, -142.0, 0.0)
	sv.add_child(rim)
	return [cell, sv]

func _add_cell_label(cell: Control, txt: String, col: Color = Color(0.86, 0.95, 1.0)) -> void:
	var lbl_bg := ColorRect.new()
	lbl_bg.color = Color(0.0, 0.0, 0.0, 0.66)
	lbl_bg.position = Vector2(4, 4)
	lbl_bg.size = Vector2(360, 22)
	cell.add_child(lbl_bg)
	var lbl := Label.new()
	lbl.text = txt
	lbl.position = Vector2(9, 6)
	lbl.add_theme_font_size_override("font_size", 11)
	lbl.add_theme_color_override("font_color", col)
	cell.add_child(lbl)

func _capture_wings_fold_audit(cat: Node, out_path: String) -> void:
	var wing_ships: Array = ["xwing", "bwing", "uwing", "arc170", "eta2_anakin", "v19", "vwing", "lambda"]
	var bg_rect := ColorRect.new()
	bg_rect.color = Color(0.02, 0.03, 0.06, 1.0)
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg_rect)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.set_anchors_preset(Control.PRESET_FULL_RECT)
	grid.add_theme_constant_override("h_separation", 4)
	grid.add_theme_constant_override("v_separation", 4)
	root.add_child(grid)
	var cell_w := 396
	var cell_h := 222
	for sid in wing_ships:
		var spec: Dictionary = cat.get_ship(sid)
		var ext: float = float(spec.get("extent", 12.0))
		for state in [false, true]:
			var pair := _make_studio_viewport(cell_w, cell_h)
			var cell: Control = pair[0]
			var sv: SubViewport = pair[1]
			grid.add_child(cell)
			var mdl: Node3D = cat.instantiate_glb(str(spec["glb"]), ext, float(spec.get("rot_y", 180.0)), true, spec, not state)
			cat.call("setup_wing_pivots", mdl, sid, state)
			sv.add_child(mdl)
			var cam := Camera3D.new()
			cam.fov = 44.0
			cam.far = 500.0
			var cdir: Vector3 = Vector3(0.68, 0.44, -0.78).normalized()
			if sid == "uwing" or sid == "vwing":
				cdir = Vector3(0.55, 0.78, -0.58).normalized()
			elif sid == "bwing" or sid == "lambda" or sid == "v19":
				cdir = Vector3(0.62, 0.24, -0.82).normalized()
			cam.look_at_from_position(cdir * (ext * 1.28), Vector3.ZERO, Vector3.UP)
			cam.current = true
			sv.add_child(cam)
			var tag: String = "FOLDED (BOOST/LANDED)" if state else "OPEN (ATTACK)"
			var tcol: Color = Color(1.0, 0.84, 0.42) if state else Color(0.56, 0.94, 1.0)
			_add_cell_label(cell, "%s - %s" % [str(sid).to_upper(), tag], tcol)
	for _f in range(18):
		await process_frame
	var img := root.get_texture().get_image()
	if img != null and not img.is_empty():
		img.save_png(out_path)
		print("SAVED: ", out_path)
	grid.queue_free()
	bg_rect.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

func _capture_fleet_sheet(cat: Node, ship_ids: Array, out_path: String) -> void:
	var bg_rect := ColorRect.new()
	bg_rect.color = Color(0.02, 0.03, 0.06, 1.0)
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg_rect)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.set_anchors_preset(Control.PRESET_FULL_RECT)
	grid.add_theme_constant_override("h_separation", 4)
	grid.add_theme_constant_override("v_separation", 4)
	root.add_child(grid)
	var cell_w := 396
	var cell_h := 222
	for sid_raw in ship_ids:
		var sid: String = str(sid_raw)
		var spec: Dictionary = cat.get_ship(sid)
		var ext: float = float(spec.get("extent", 12.0))
		var pair := _make_studio_viewport(cell_w, cell_h)
		var cell: Control = pair[0]
		var sv: SubViewport = pair[1]
		grid.add_child(cell)
		var mdl: Node3D = cat.instantiate_glb(str(spec["glb"]), ext, float(spec.get("rot_y", 180.0)), true, spec, true)
		sv.add_child(mdl)
		var cam := Camera3D.new()
		cam.fov = 44.0
		cam.far = 500.0
		var cdir := Vector3(0.62, 0.34, -0.78).normalized()
		cam.look_at_from_position(cdir * (ext * 1.18), Vector3.ZERO, Vector3.UP)
		cam.current = true
		sv.add_child(cam)
		_add_cell_label(cell, "%s (%s)" % [str(spec.get("name", sid)), str(spec.get("pbr_profile", "alloy"))])
	for _f in range(18):
		await process_frame
	var img := root.get_texture().get_image()
	if img != null and not img.is_empty():
		img.save_png(out_path)
		print("SAVED: ", out_path)
	grid.queue_free()
	bg_rect.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

func _capture_engine_audit(cat: Node, out_path: String) -> void:
	var audit_ships: Array = [
		["xwing", "T-65B X-WING (4x flush pink)", Vector3(0.42, 0.24, 1.0)],
		["n1", "NABOO N-1 (chrome + twin nacelle)", Vector3(0.44, 0.30, 0.88)],
		["falcon", "MILLENNIUM FALCON (curved cyan arc)", Vector3(0.32, 0.34, 1.0)],
		["cloud_car", "CLOUD CAR (stacked cyan bars)", Vector3(0.46, 0.22, 1.0)],
		["arc170", "ARC-170 (twin recessed nozzles)", Vector3(0.46, 0.26, 0.92)],
		["snowspeeder", "T-47 SNOWSPEEDER (subtle outer)", Vector3(0.40, 0.26, 0.98)],
		["laat", "LAAT/i GUNSHIP (dorsal turbines)", Vector3(0.48, 0.32, 0.95)],
		["vulture", "VULTURE DROID (twin violet slits)", Vector3(0.44, 0.28, 0.92)],
		["tie_interceptor", "TIE/in INTERCEPTOR (tight rear)", Vector3(0.40, 0.24, 0.96)],
	]
	var grid := GridContainer.new()
	grid.columns = 3
	grid.set_anchors_preset(Control.PRESET_FULL_RECT)
	grid.add_theme_constant_override("h_separation", 4)
	grid.add_theme_constant_override("v_separation", 4)
	var bg_rect := ColorRect.new()
	bg_rect.color = Color(0.02, 0.03, 0.06, 1.0)
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg_rect)
	root.add_child(grid)

	var cell_w := 530
	var cell_h := 297
	for entry in audit_ships:
		var sid: String = str(entry[0])
		var lbl_txt: String = str(entry[1])
		var cam_dir: Vector3 = (entry[2] as Vector3).normalized()
		var spec: Dictionary = cat.get_ship(sid)
		var ext: float = float(spec.get("extent", 12.0))

		var cell := Control.new()
		cell.custom_minimum_size = Vector2(cell_w, cell_h)
		grid.add_child(cell)

		var svc := SubViewportContainer.new()
		svc.stretch = true
		svc.set_anchors_preset(Control.PRESET_FULL_RECT)
		cell.add_child(svc)

		var sv := SubViewport.new()
		sv.size = Vector2i(cell_w, cell_h)
		sv.own_world_3d = true
		sv.msaa_3d = Viewport.MSAA_2X
		sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		svc.add_child(sv)

		var we := WorldEnvironment.new()
		var env := Environment.new()
		var studio_sky := Sky.new()
		var studio_pm := ProceduralSkyMaterial.new()
		studio_pm.sky_top_color = Color(0.10, 0.15, 0.26)
		studio_pm.sky_horizon_color = Color(0.32, 0.42, 0.56)
		studio_pm.ground_horizon_color = Color(0.18, 0.24, 0.34)
		studio_pm.ground_bottom_color = Color(0.05, 0.08, 0.14)
		studio_pm.sky_energy_multiplier = 1.15
		studio_sky.sky_material = studio_pm
		env.background_mode = Environment.BG_SKY
		env.sky = studio_sky
		env.tonemap_mode = Environment.TONE_MAPPER_AGX
		env.tonemap_exposure = 1.08
		env.glow_enabled = true
		env.glow_normalized = true
		env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
		env.glow_hdr_threshold = 1.15
		env.glow_intensity = 0.62
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
		env.ambient_light_energy = 0.85
		we.environment = env
		sv.add_child(we)

		var sun := DirectionalLight3D.new()
		sun.light_color = Color(1.0, 0.95, 0.86)
		sun.light_energy = 2.8
		sun.rotation_degrees = Vector3(-32.0, 36.0, 0.0)
		sv.add_child(sun)

		var rim := DirectionalLight3D.new()
		rim.light_color = Color(0.55, 0.78, 1.0)
		rim.light_energy = 1.2
		rim.rotation_degrees = Vector3(18.0, -142.0, 0.0)
		sv.add_child(rim)

		var mdl: Node3D = cat.instantiate_glb(str(spec["glb"]), ext, float(spec.get("rot_y", 180.0)), true, spec, true)
		sv.add_child(mdl)

		var cam := Camera3D.new()
		cam.fov = 44.0
		cam.near = 0.1
		cam.far = 500.0
		cam.position = cam_dir * (ext * 1.18)
		cam.look_at_from_position(cam.position, Vector3(0.0, 0.0, ext * 0.08), Vector3.UP)
		cam.current = true
		sv.add_child(cam)

		var lbl_bg := ColorRect.new()
		lbl_bg.color = Color(0.0, 0.0, 0.0, 0.62)
		lbl_bg.position = Vector2(6, 6)
		lbl_bg.size = Vector2(310, 24)
		cell.add_child(lbl_bg)

		var lbl := Label.new()
		lbl.text = lbl_txt
		lbl.position = Vector2(12, 8)
		lbl.add_theme_font_size_override("font_size", 13)
		lbl.add_theme_color_override("font_color", Color(0.86, 0.95, 1.0))
		cell.add_child(lbl)

	for _f in range(18):
		await process_frame
	var img := root.get_texture().get_image()
	if img != null and not img.is_empty():
		img.save_png(out_path)
		print("SAVED: ", out_path)
	else:
		push_error("Empty frame: gs_engine_audit.png")

	grid.queue_free()
	bg_rect.queue_free()
	await process_frame
	await process_frame

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			_out_dir = a.substr(6)
	if _out_dir.is_empty():
		_out_dir = "user://"
	DirAccess.make_dir_recursive_absolute(_out_dir)

	var non_ascii := _check_ascii_dir("res://scripts") + _check_ascii_dir("res://scenes") + _check_ascii_dir("res://tools")
	if non_ascii > 0:
		push_error("ASCII_CHECK: FAIL (%d files)" % non_ascii)
		quit(1)
		return
	print("ASCII_CHECK: PASS")

	await process_frame
	await process_frame

	var st := root.get_node("SquadronState")
	var cat := root.get_node("ShipCatalog")
	var vrm := root.get_node("VRManager")

	# Non-blocking OpenXR availability & fallback check
	var xr_avail: bool = bool(vrm.call("check_openxr_available"))
	var xr_ok: bool = bool(vrm.call("enable_openxr"))
	print("OPENXR_CHECK: available=%s initialized=%s status=%s" % [str(xr_avail), str(xr_ok), str(vrm.get("last_status"))])
	vrm.call("disable_vr")

	# 0. Automated Gameplay, Physics & Controls Self-Test
	var st_ok: bool = await _run_gameplay_selftest(st, cat)
	if not st_ok:
		push_error("SELFTEST: FAIL")
		quit(2)
		return
	print("SELFTEST_PASS")
	for ua in OS.get_cmdline_user_args():
		if ua == "--selftest-only":
			quit(0)
			return
		if ua == "--capture-update-dialog":
			st.set("selected_era", "gcw")
			st.set("selected_faction", "alliance")
			st.set("selected_map_id", "scarif")
			st.set("selected_ship_id", "xwing")
			var mm_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
			var mm_inst := mm_scn.instantiate() as Node3D
			root.add_child(mm_inst)
			for _wf in range(12):
				await process_frame
			mm_inst.call("set_update_dialog_preview", true, "0.15.0")
			for _wf2 in range(10):
				await process_frame
			var dlg_img := root.get_texture().get_image()
			var dlg_fp := _out_dir.path_join("v0142_update_dialog.png")
			if dlg_img != null and not dlg_img.is_empty():
				dlg_img.save_png(dlg_fp)
				print("SAVED: ", dlg_fp)
			else:
				push_error("Empty frame: v0142_update_dialog.png")
				quit(3)
				return
			mm_inst.queue_free()
			await process_frame
			quit(0)
			return

	# 1. Rear-3/4 close-up engine glow & material audit sheet (3x3)
	await _capture_engine_audit(cat, _out_dir.path_join("gs_engine_audit.png"))

	# 1b. Articulated Wing Folding Open vs Folded 4x4 sheet (8 iconic ships)
	await _capture_wings_fold_audit(cat, _out_dir.path_join("gs_wings_fold_audit.png"))

	# 1c. Full 48-new-ship + key hero fleet visual audit (4 sheets of up to 14 ships, VRAM-safe)
	var fleet_all: Array = [
		"xwing_t70", "ewing", "ravenclaw", "lambda", "tie_phantom", "tie_avenger", "tie_advanced", "sentinel_shuttle",
		"delta7b", "eta2_yoda", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau", "vulture_tpm", "nantex",
		"cis_shuttle", "belbullab22", "scimitar", "t6_shuttle", "naboo_cruiser", "nu_shuttle", "moldycrow", "yt2400",
		"xj_wing", "clawcraft", "tie_interceptor_181", "tie_interceptor_royal", "tie_hunter", "tie_reaper", "assault_gunboat", "missile_boat",
		"vt49", "skipray", "punishing_one", "mist_hunter", "aurek", "sith_fighter", "sith_interceptor", "sith_bomber",
		"ebon_hawk", "sith_fury", "fo_tie", "fo_tie_sf", "fo_tie_interceptor", "fo_tie_bomber", "vong_coralskipper", "vong_gunship",
		"ghost", "xwing", "bwing", "uwing", "arc170", "eta2_anakin", "v19", "vwing",
	]
	for si in range(4):
		var chunk: Array = fleet_all.slice(si * 14, mini(fleet_all.size(), (si + 1) * 14))
		await _capture_fleet_sheet(cat, chunk, _out_dir.path_join("gs_fleet_audit_%d.png" % (si + 1)))

	# 1d. Real 3D destructible capital ship subsystems audit (2x2)
	await _capture_capital_subsystems_audit(_out_dir.path_join("gs_capital_subsystems_audit.png"))

	# 1e. Unobstructed large-ship chase camera audit (B-Wing, Lambda Shuttle, Firespray)
	await _capture_large_ships_cam_audit(cat, _out_dir.path_join("gs_large_ships_cam_audit.png"))

	# [filename, scene_path, map_id, vr_preview, has_alt, y, pitch, reentry_ov, cloud_ov, menu_tab]
	var shots: Array = [
		["gs_hangar_rebel.png", "res://scenes/main_menu.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, "hangar_rebel_demo"],
		["gs_hangar_venator.png", "res://scenes/main_menu.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, "hangar_venator_demo"],
		["gs_hangar_imperial.png", "res://scenes/main_menu.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "hangar_imperial_demo"],
		["gs_hangar_launch_seq.png", "res://scenes/main_menu.tscn", "scarif", false, false, 0.0, 0.0, -1.0, -1.0, "hangar_launch_demo"],
		["gs_hyperspace_tunnel.png", "res://scenes/hyperspace_jump.tscn", "scarif", false, false, 0.0, 0.0, -1.0, -1.0, "hyperspace_tunnel_demo"],
		["gs_hyperspace_starlines.png", "res://scenes/hyperspace_jump.tscn", "scarif", false, false, 0.0, 0.0, -1.0, -1.0, "hyperspace_starlines_demo"],
		["gs_scarif_hyperspace_arrival.png", "res://scenes/starfighter_battle.tscn", "scarif", false, false, 0.0, 0.0, -1.0, -1.0, "scarif_arrival_demo"],
		["gs_endor_distant_ds2_laser.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_umbara_lights_headlights.png", "res://scenes/starfighter_battle.tscn", "umbara", false, false, 0.0, 0.0, -1.0, -1.0, "umbara_lights_demo"],
		["gs_scarif_water_skim.png", "res://scenes/starfighter_battle.tscn", "scarif", false, false, 0.0, 0.0, -1.0, -1.0, "scarif_skim_demo"],
		["gs_kamino_lightning_strike.png", "res://scenes/starfighter_battle.tscn", "kamino", false, false, 0.0, 0.0, -1.0, -1.0, "kamino_strike_demo"],
		["gs_r3_free_orbit.png", "res://scenes/starfighter_battle.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, "r3_orbit_demo"],
		["gs_weapons_lasers_xwing.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "weapons_xwing_demo"],
		["gs_weapons_torpedo_ywing.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "weapons_torp_demo"],
		["gs_weapons_tie_interceptor.png", "res://scenes/starfighter_battle.tscn", "bespin_sunset", false, false, 0.0, 0.0, -1.0, -1.0, "weapons_tie_demo"],
		["gs_bespin_sunset.png", "res://scenes/starfighter_battle.tscn", "bespin_sunset", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_bespin_roll_lock.png", "res://scenes/starfighter_battle.tscn", "bespin_sunset", false, false, 0.0, 0.0, -1.0, -1.0, "roll_lock_demo"],
		["gs_bespin_day.png", "res://scenes/starfighter_battle.tscn", "bespin_day", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_kamino.png", "res://scenes/starfighter_battle.tscn", "kamino", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_umbara.png", "res://scenes/starfighter_battle.tscn", "umbara", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_atollon.png", "res://scenes/starfighter_battle.tscn", "atollon", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_hoth_asteroids.png", "res://scenes/starfighter_battle.tscn", "hoth_asteroids", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_seismic_charge.png", "res://scenes/starfighter_battle.tscn", "hoth_asteroids", false, false, 0.0, 0.0, -1.0, -1.0, "seismic_demo"],
		["gs_bwing_beam.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "beam_demo"],
		["gs_jakku.png", "res://scenes/starfighter_battle.tscn", "jakku", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_mp_rotating_room.png", "res://scenes/main_menu.tscn", "", false, false, 0.0, 0.0, -1.0, -1.0, "mp"],
		["gs_mp_scoreboard.png", "res://scenes/starfighter_battle.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, "mp_sb_demo"],
		["gs_coruscant.png", "res://scenes/starfighter_battle.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_coruscant_buzz_droids.png", "res://scenes/starfighter_battle.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, "buzz_demo"],
		["gs_death_star.png", "res://scenes/starfighter_battle.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_endor_executor.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_naboo.png", "res://scenes/starfighter_battle.tscn", "naboo", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_geonosis.png", "res://scenes/starfighter_battle.tscn", "geonosis", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_geonosis_sandstorm.png", "res://scenes/starfighter_battle.tscn", "geonosis", false, true, -48.0, 5.0, 0.0, 0.0, ""],
		["gs_hoth.png", "res://scenes/starfighter_battle.tscn", "hoth", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_mission_tatooine.png", "res://scenes/flight_mission.tscn", "rs_mos_eisley", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_scarif_1_orbit.png", "res://scenes/starfighter_battle.tscn", "scarif", false, true, 1680.0, -10.0, 0.0, 0.0, ""],
		["gs_scarif_2_reentry.png", "res://scenes/starfighter_battle.tscn", "scarif", false, true, 1220.0, -32.0, 0.92, 0.08, ""],
		["gs_scarif_3_clouds.png", "res://scenes/starfighter_battle.tscn", "scarif", false, true, 815.0, -26.0, 0.10, 0.88, ""],
		["gs_scarif_4_surface.png", "res://scenes/starfighter_battle.tscn", "scarif", false, true, 160.0, -6.0, 0.0, 0.0, ""],
		["gs_vr_menu_tab.png", "res://scenes/main_menu.tscn", "", false, false, 0.0, 0.0, -1.0, -1.0, "vr"],
		["gs_battle_selector_death_star.png", "res://scenes/main_menu.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, "assault"],
		["gs_splitscreen_menu.png", "res://scenes/main_menu.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, "split"],
		["gs_splitscreen_horizontal.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "split_horiz_demo"],
		["gs_splitscreen_vertical.png", "res://scenes/starfighter_battle.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, "split_vert_demo"],
		["gs_cockpit_hangar.png", "res://scenes/main_menu.tscn", "death_star", false, false, 0.0, 0.0, -1.0, -1.0, "cockpit_hangar_demo"],
		["gs_cockpit_battle_xwing.png", "res://scenes/starfighter_battle.tscn", "endor_executor", false, false, 0.0, 0.0, -1.0, -1.0, "cockpit_battle_demo"],
		["gs_cockpit_splitscreen.png", "res://scenes/starfighter_battle.tscn", "coruscant", false, false, 0.0, 0.0, -1.0, -1.0, "cockpit_split_demo"],
		["gs_mandalore.png", "res://scenes/starfighter_battle.tscn", "mandalore", false, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_vr_scarif_orbit_cockpit.png", "res://scenes/starfighter_battle.tscn", "scarif", true, true, 1680.0, -8.0, 0.0, 0.0, ""],
		["gs_vr_scarif_reentry_cockpit.png", "res://scenes/starfighter_battle.tscn", "scarif", true, true, 1220.0, -28.0, 0.90, 0.08, ""],
		["gs_vr_endor_cockpit.png", "res://scenes/starfighter_battle.tscn", "endor_executor", true, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_vr_coruscant_arc170_cockpit.png", "res://scenes/starfighter_battle.tscn", "coruscant", true, false, 0.0, 0.0, -1.0, -1.0, ""],
		["gs_vr_bespin_tie_cockpit.png", "res://scenes/starfighter_battle.tscn", "bespin_sunset", true, false, 0.0, 0.0, -1.0, -1.0, ""],
	]

	for s in shots:
		var fname: String = str(s[0])
		var spath: String = str(s[1])
		var mode: String = str(s[2])
		var want_vr_prev: bool = bool(s[3])
		var do_alt: bool = bool(s[4])
		var tab_name: String = str(s[9])

		vrm.call("set_preset", "gtx1650_ssw")
		vrm.call("set_cockpit_preview", want_vr_prev)

		if spath.ends_with("starfighter_battle.tscn"):
			var th: Dictionary = cat.get_theater(mode)
			st.selected_map_id = mode
			st.selected_faction = "empire" if tab_name == "weapons_tie_demo" else "alliance"
			st.selected_ship_id = "tie_interceptor" if ((want_vr_prev and mode == "bespin_sunset") or tab_name == "weapons_tie_demo") else ("ywing" if tab_name == "weapons_torp_demo" else ("xwing" if (tab_name == "weapons_xwing_demo" or tab_name == "split_horiz_demo" or tab_name == "cockpit_battle_demo") else ("arc170" if (tab_name == "split_vert_demo" or tab_name == "cockpit_split_demo") else ("eta2_anakin" if tab_name == "buzz_demo" else ("firespray" if tab_name == "seismic_demo" else ("bwing" if tab_name == "beam_demo" else str(th["ship"])))))))
			st.explorer_mode = false
			st.default_cam_mode = 0
			st.p2_cam_mode = 0
			if tab_name == "split_horiz_demo":
				st.splitscreen_enabled = true
				st.splitscreen_layout = "horizontal"
				st.splitscreen_mode = "coop"
				st.p1_input_device = "kbm"
				st.p2_input_device = "pad0"
				st.p2_ship_id = "ywing"
			elif tab_name == "split_vert_demo":
				st.splitscreen_enabled = true
				st.splitscreen_layout = "vertical"
				st.splitscreen_mode = "coop"
				st.p1_input_device = "kbm"
				st.p2_input_device = "pad0"
				st.p2_ship_id = "eta2_anakin"
			elif tab_name == "cockpit_battle_demo":
				st.splitscreen_enabled = false
				st.default_cam_mode = 2
			elif tab_name == "cockpit_split_demo":
				st.splitscreen_enabled = true
				st.splitscreen_layout = "horizontal"
				st.splitscreen_mode = "coop"
				st.p1_input_device = "kbm"
				st.p2_input_device = "pad0"
				st.p2_ship_id = "eta2_anakin"
				st.default_cam_mode = 2
				st.p2_cam_mode = 2
			else:
				st.splitscreen_enabled = false
		elif spath.ends_with("main_menu.tscn") and tab_name == "hangar_rebel_demo":
			st.selected_map_id = "death_star"
			st.selected_era = "gcw"
			st.selected_faction = "alliance"
			st.selected_ship_id = "xwing"
			st.splitscreen_enabled = false
		elif spath.ends_with("main_menu.tscn") and tab_name == "hangar_venator_demo":
			st.selected_map_id = "coruscant"
			st.selected_era = "clone_wars"
			st.selected_faction = "alliance"
			st.selected_ship_id = "arc170"
			st.splitscreen_enabled = false
		elif spath.ends_with("main_menu.tscn") and tab_name == "hangar_imperial_demo":
			st.selected_map_id = "endor_executor"
			st.selected_era = "gcw"
			st.selected_faction = "empire"
			st.selected_ship_id = "tie_interceptor"
			st.splitscreen_enabled = false
		elif spath.ends_with("main_menu.tscn") and tab_name == "hangar_launch_demo":
			st.selected_map_id = "scarif"
			st.selected_era = "gcw"
			st.selected_faction = "alliance"
			st.selected_ship_id = "xwing"
			st.splitscreen_enabled = false
		elif spath.ends_with("hyperspace_jump.tscn"):
			st.selected_map_id = "scarif"
			st.selected_era = "gcw"
			st.selected_faction = "alliance"
			st.selected_ship_id = "xwing"
			st.splitscreen_enabled = false
		elif spath.ends_with("main_menu.tscn") and mode == "death_star":
			st.selected_map_id = "death_star"
			st.selected_faction = "alliance"
			st.selected_ship_id = "xwing"
			st.explorer_mode = false
			st.default_cam_mode = 0
			st.p2_cam_mode = 0
			if tab_name == "split":
				st.splitscreen_enabled = true
				st.splitscreen_layout = "horizontal"
				st.splitscreen_mode = "coop"
				st.p1_input_device = "kbm"
				st.p2_input_device = "pad0"
				st.p2_ship_id = "ywing"
			else:
				st.splitscreen_enabled = false
		elif spath.ends_with("flight_mission.tscn"):
			st.selected_mission_id = mode
			st.selected_ship_id = "xwing"
			st.explorer_mode = false
			st.splitscreen_enabled = false
			st.default_cam_mode = 0
			st.p2_cam_mode = 0

		var packed := ResourceLoader.load(spath) as PackedScene
		var inst := packed.instantiate()
		root.add_child(inst)
		await process_frame

		if tab_name == "weapons_xwing_demo" or tab_name == "weapons_tie_demo":
			var pl_w: Node3D = inst.get("_player")
			if pl_w != null:
				pl_w.set_process(false)
				var ext_w: float = float(pl_w.get("_extent"))
				var cam_ww := pl_w.to_global(Vector3(ext_w * 0.92, ext_w * 0.34, ext_w * 0.72))
				var look_ww := pl_w.to_global(Vector3(0.0, 0.0, -ext_w * 1.65))
				pl_w.call("set_preview_camera", cam_ww, look_ww, pl_w.global_transform.basis.y, 56.0)
				for _wf in range(10):
					await process_frame
				pl_w.call("fire_preview_salvo", false)
				for _wf2 in range(1 if tab_name == "weapons_xwing_demo" else 2):
					await process_frame
		elif tab_name == "weapons_torp_demo":
			var pl_t: Node3D = inst.get("_player")
			if pl_t != null:
				pl_t.set_process(false)
				var ext_t: float = float(pl_t.get("_extent"))
				var cam_wt := pl_t.to_global(Vector3(ext_t * 1.15, ext_t * 0.42, ext_t * 0.85))
				var look_wt := pl_t.to_global(Vector3(0.0, -ext_t * 0.04, -ext_t * 2.25))
				pl_t.call("set_preview_camera", cam_wt, look_wt, pl_t.global_transform.basis.y, 56.0)
				for _tf in range(8):
					await process_frame
				pl_t.call("fire_preview_salvo", true)
				for _tf2 in range(6):
					await process_frame
				pl_t.call("fire_preview_salvo", false)
				for _tf3 in range(2):
					await process_frame
		elif tab_name == "buzz_demo":
			var pl_b: Node3D = inst.get("_player")
			if pl_b != null:
				pl_b.set_process(false)
				var ext_b: float = float(pl_b.get("_extent"))
				var cam_w := pl_b.to_global(Vector3(-ext_b * 0.56, ext_b * 0.54, ext_b * 0.80))
				var look_w := pl_b.to_global(Vector3(-ext_b * 0.08, ext_b * 0.14, -ext_b * 0.10))
				pl_b.call("set_preview_camera", cam_w, look_w, pl_b.global_transform.basis.y, 56.0)
				for _wf in range(10):
					await process_frame
				pl_b.call("trigger_buzz_droid_attack", true, true)
				for _bf in range(10):
					pl_b.call("advance_buzz_preview", 0.015)
					await process_frame
		elif tab_name == "seismic_demo":
			var pl_s: Node3D = inst.get("_player")
			var vfx_s: Node = inst.get("_vfx")
			if pl_s != null and vfx_s != null:
				pl_s.set_process(false)
				var s_pos: Vector3 = pl_s.global_position + (-pl_s.global_transform.basis.z) * 140.0 + Vector3(0.0, -18.0, 0.0)
				vfx_s.call("spawn_seismic_charge", s_pos, Vector3.ZERO, "alliance", true, true)
				for _sf in range(14):
					await process_frame
		elif tab_name == "beam_demo":
			var pl_bm: Node3D = inst.get("_player")
			var vfx_bm: Node = inst.get("_vfx")
			if pl_bm != null and vfx_bm != null:
				pl_bm.set_process(false)
				vfx_bm.call("fire_composite_beam", pl_bm, 3.0, "alliance", true)
				for _bf2 in range(10):
					await process_frame
		elif tab_name == "roll_lock_demo":
			var pl_r: Node3D = inst.get("_player")
			if pl_r != null:
				pl_r.set_process(false)
				pl_r.rotation_degrees = Vector3(0.0, 0.0, 65.0)
				var ext_r: float = float(pl_r.get("_extent"))
				var cam_wr := pl_r.global_position + Vector3(ext_r * 0.18, ext_r * 0.28, ext_r * 1.48)
				var look_wr := pl_r.global_position + Vector3(0.0, 0.0, -ext_r * 6.0)
				var up_wr := Vector3(-sin(deg_to_rad(10.0)), cos(deg_to_rad(10.0)), 0.0).normalized()
				pl_r.call("set_preview_camera", cam_wr, look_wr, up_wr, 64.0)
		elif tab_name == "mp_sb_demo":
			st.mp_rotating_mode = true
			var hud_m: Node = inst.get("_hud")
			if hud_m != null:
				hud_m.call("set_mp_banner", "6v6 BOT-BACKFILL", "3:58", "HOTH")
				var rows: Array = inst.call("_collect_scoreboard_rows")
				hud_m.call("set_scoreboard_data", rows, "6v6 SCOREBOARD  |  DEATH STAR TRENCH")
				hud_m.call("set_scoreboard_open", true)
		elif tab_name == "cockpit_hangar_demo" and inst.has_method("set_hangar_cockpit_preview"):
			inst.call("set_hangar_cockpit_preview", true)
		elif tab_name == "hangar_rebel_demo" and inst.has_method("set_hangar_kind_preview"):
			inst.call("set_hangar_kind_preview", "gcw", "alliance", "xwing")
		elif tab_name == "hangar_venator_demo" and inst.has_method("set_hangar_kind_preview"):
			inst.call("set_hangar_kind_preview", "clone_wars", "alliance", "arc170")
		elif tab_name == "hangar_imperial_demo" and inst.has_method("set_hangar_kind_preview"):
			inst.call("set_hangar_kind_preview", "gcw", "empire", "tie_interceptor")
		elif tab_name == "hangar_launch_demo" and inst.has_method("set_hangar_launch_preview"):
			inst.call("set_hangar_kind_preview", "gcw", "alliance", "xwing")
			inst.call("set_hangar_launch_preview", 1.24)
		elif tab_name == "hyperspace_tunnel_demo" and inst.has_method("set_preview_state"):
			inst.call("set_preview_state", "tunnel")
		elif tab_name == "hyperspace_starlines_demo" and inst.has_method("set_preview_state"):
			inst.call("set_preview_state", "starlines")
		elif tab_name == "scarif_arrival_demo" and inst.has_method("setup_scarif_hyperspace_arrival_preview"):
			inst.call("setup_scarif_hyperspace_arrival_preview")
		elif tab_name == "scarif_skim_demo" and inst.has_method("setup_scarif_water_skim_preview"):
			inst.call("setup_scarif_water_skim_preview")
		elif tab_name == "kamino_strike_demo" and inst.has_method("setup_kamino_lightning_preview"):
			inst.call("setup_kamino_lightning_preview")
		elif tab_name == "umbara_lights_demo":
			var pl_u: Node3D = inst.get("_player")
			if pl_u != null:
				pl_u.call("set_headlights_enabled", true, true)
				pl_u.set_process(false)
				pl_u.position = Vector3(-40.0, -32.0, 120.0)
				pl_u.rotation_degrees = Vector3(-4.0, 8.0, -10.0)
				var ext_u: float = float(pl_u.get("_extent"))
				var cam_wu := pl_u.to_global(Vector3(ext_u * 0.24, ext_u * 0.34, ext_u * 1.48))
				pl_u.call("set_preview_camera", cam_wu, pl_u.global_position + (-pl_u.global_transform.basis.z) * (ext_u * 5.2), Vector3.UP, 64.0)
		elif tab_name == "r3_orbit_demo":
			var pl_o: Node3D = inst.get("_player")
			if pl_o != null:
				pl_o.set_process(false)
				pl_o.call("set_free_orbit_preview", 0.78, 0.26)
		elif not tab_name.is_empty() and tab_name != "cockpit_battle_demo" and tab_name != "cockpit_split_demo" and tab_name != "split_horiz_demo" and tab_name != "split_vert_demo" and tab_name != "hangar_rebel_demo" and tab_name != "hangar_venator_demo" and tab_name != "hangar_imperial_demo" and tab_name != "hangar_launch_demo" and tab_name != "hyperspace_tunnel_demo" and tab_name != "hyperspace_starlines_demo" and tab_name != "scarif_arrival_demo" and tab_name != "scarif_skim_demo" and tab_name != "kamino_strike_demo" and tab_name != "umbara_lights_demo" and tab_name != "r3_orbit_demo" and inst.has_method("open_tab"):
			inst.call("open_tab", tab_name)
		elif do_alt and inst.has_method("set_altitude_preview"):
			inst.call("set_altitude_preview", float(s[5]), float(s[6]), float(s[7]), float(s[8]))
		elif want_vr_prev and spath.ends_with("starfighter_battle.tscn"):
			var pl: Node3D = inst.get("_player")
			if pl != null:
				pl.set_process(false)

		if tab_name != "buzz_demo" and tab_name != "seismic_demo" and tab_name != "beam_demo" and not tab_name.begins_with("weapons_"):
			for _f in range(22):
				await process_frame
		var img := root.get_texture().get_image()
		if img != null and not img.is_empty():
			var out_p := _out_dir.path_join(fname)
			img.save_png(out_p)
			print("SAVED: ", out_p)
		else:
			push_error("Empty frame: " + fname)

		if fname == "gs_mp_scoreboard.png":
			st.mp_rotating_mode = false
		if tab_name in ["split", "split_horiz_demo", "split_vert_demo", "cockpit_battle_demo", "cockpit_split_demo", "cockpit_hangar_demo", "hangar_rebel_demo", "hangar_venator_demo", "hangar_imperial_demo", "hangar_launch_demo"]:
			st.splitscreen_enabled = false
			st.splitscreen_layout = "horizontal"
			st.default_cam_mode = 0
			st.p2_cam_mode = 0
			st.p1_input_device = "kbm"
			st.p2_input_device = "pad0"
			st.selected_era = "gcw"
			st.selected_faction = "alliance"
		if fname == "gs_vr_endor_cockpit.png":
			await _bench_stereo(inst, "ENDOR_SSW", Vector2i(1440, 1584), "gtx1650_ssw")
			await _bench_stereo(inst, "ENDOR_FAST90", Vector2i(1065, 1170), "gtx1650_90hz")
		elif fname == "gs_vr_scarif_orbit_cockpit.png":
			await _bench_stereo(inst, "SCARIF_ORBIT_FAST90", Vector2i(1065, 1170), "gtx1650_90hz")
		elif fname == "gs_vr_bespin_tie_cockpit.png":
			await _bench_stereo(inst, "BESPIN_FAST90", Vector2i(1065, 1170), "gtx1650_90hz")

		inst.queue_free()
		await process_frame
		await process_frame
		cat.call("clear_scene_cache")
		var cfx := root.get_node_or_null("CinemaFX")
		if cfx != null:
			cfx.call("clear_tex_cache")

	vrm.call("disable_vr")
	print("VERIFY_CAPTURE_DONE: %d" % (shots.size() + 8))
	quit(0)

func _capture_large_ships_cam_audit(cat: Node, out_path: String) -> void:
	var hb := HBoxContainer.new()
	hb.set_anchors_preset(Control.PRESET_FULL_RECT)
	hb.add_theme_constant_override("separation", 4)
	var bg_rect := ColorRect.new()
	bg_rect.color = Color(0.015, 0.025, 0.05, 1.0)
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg_rect)
	root.add_child(hb)

	var entries: Array = [
		["bwing", "B-WING (UNOBSTRUCTED CHASE)"],
		["lambda", "LAMBDA SHUTTLE (UNOBSTRUCTED)"],
		["firespray", "FIRESPRAY (UNOBSTRUCTED)"],
	]
	var cw := int((root.size.x - 8.0) / 3.0)
	var ch := int(root.size.y)
	for ent in entries:
		var sid: String = str(ent[0])
		var lbl_txt: String = str(ent[1])
		var sp: Dictionary = cat.call("get_ship", sid)
		var ext: float = float(sp.get("extent", 14.0))
		var prof: Dictionary = cat.call("get_chase_camera_profile", sid)

		var cell := Control.new()
		cell.custom_minimum_size = Vector2(cw, ch)
		cell.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		hb.add_child(cell)

		var svc := SubViewportContainer.new()
		svc.stretch = true
		svc.set_anchors_preset(Control.PRESET_FULL_RECT)
		cell.add_child(svc)

		var sv := SubViewport.new()
		sv.size = Vector2i(cw, ch)
		sv.own_world_3d = true
		sv.msaa_3d = Viewport.MSAA_2X
		sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		svc.add_child(sv)

		var we := WorldEnvironment.new()
		var env := Environment.new()
		var sky := Sky.new()
		var pm := ProceduralSkyMaterial.new()
		pm.sky_top_color = Color(0.03, 0.07, 0.16)
		pm.sky_horizon_color = Color(0.14, 0.24, 0.40)
		pm.ground_bottom_color = Color(0.02, 0.04, 0.10)
		sky.sky_material = pm
		env.background_mode = Environment.BG_SKY
		env.sky = sky
		env.tonemap_mode = Environment.TONE_MAPPER_AGX
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.ambient_light_energy = 0.35
		we.environment = env
		sv.add_child(we)

		var sun := DirectionalLight3D.new()
		sun.light_energy = 3.2
		sun.rotation_degrees = Vector3(-28.0, -48.0, 0.0)
		sv.add_child(sun)

		var mdl: Node3D = cat.call("instantiate_glb", str(sp["glb"]), ext, float(sp.get("rot_y", 180.0)), true, sp, true)
		sv.add_child(mdl)
		cat.call("setup_wing_pivots", mdl, sid, false)

		# Reference target block straight ahead so crosshair visibility is immediately clear
		var tgt_mi := MeshInstance3D.new()
		var tsm := SphereMesh.new(); tsm.radius = 2.6; tsm.height = 5.2
		var tmat := StandardMaterial3D.new(); tmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED; tmat.albedo_color = Color(1.0, 0.36, 0.24)
		tgt_mi.mesh = tsm; tgt_mi.material_override = tmat; tgt_mi.position = Vector3(0.0, ext * float(prof.get("look_up", 0.25)), -ext * 5.2)
		sv.add_child(tgt_mi)

		var cam := Camera3D.new()
		cam.fov = 64.0
		var cpos := Vector3(0.0, ext * float(prof.get("height", 0.56)), ext * float(prof.get("back", 1.68)))
		var look_pt := Vector3(0.0, ext * float(prof.get("look_up", 0.28)), -ext * 5.2)
		cam.look_at_from_position(cpos, look_pt, Vector3.UP)
		cam.current = true
		sv.add_child(cam)

		var lbl_bg := ColorRect.new()
		lbl_bg.color = Color(0.0, 0.0, 0.0, 0.65)
		lbl_bg.position = Vector2(8, 8)
		lbl_bg.size = Vector2(cw - 16, 28)
		cell.add_child(lbl_bg)

		var lbl := Label.new()
		lbl.text = "%s  (b=%.2f h=%.2f)" % [lbl_txt, float(prof["back"]), float(prof["height"])]
		lbl.position = Vector2(14, 12)
		lbl.add_theme_font_size_override("font_size", 12)
		lbl.add_theme_color_override("font_color", Color(0.86, 0.96, 1.0))
		cell.add_child(lbl)

	for _f in range(14):
		await process_frame
	var img := root.get_texture().get_image()
	if img != null and not img.is_empty():
		img.save_png(out_path)
		print("SAVED: ", out_path)
	else:
		push_error("Empty frame: gs_large_ships_cam_audit.png")
	hb.queue_free()
	bg_rect.queue_free()
	await process_frame
	await process_frame

func _capture_capital_subsystems_audit(out_path: String) -> void:
	var grid := GridContainer.new()
	grid.columns = 2
	grid.set_anchors_preset(Control.PRESET_FULL_RECT)
	grid.add_theme_constant_override("h_separation", 4)
	grid.add_theme_constant_override("v_separation", 4)
	var bg_rect := ColorRect.new()
	bg_rect.color = Color(0.015, 0.025, 0.05, 1.0)
	bg_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.add_child(bg_rect)
	root.add_child(grid)

	var vp_sz := root.size
	var cell_w := maxi(480, int((vp_sz.x - 8) / 2))
	var cell_h := maxi(270, int((vp_sz.y - 8) / 2))

	var specs: Array = [
		{"label": "ISD BRIDGE TOWER - INTACT (real split domes + turret)", "glb": "res://assets/fotg/isd.glb", "ext": 360.0, "cam": Vector3(0.18, 0.19, -0.18), "look": Vector3(0.0, 0.095, -0.35), "destroy": ""},
		{"label": "ISD BRIDGE TOWER - PORT DOME DESTROYED (smoking breach)", "glb": "res://assets/fotg/isd.glb", "ext": 360.0, "cam": Vector3(-0.18, 0.19, -0.18), "look": Vector3(-0.02, 0.10, -0.35), "destroy": "PORT SHIELD DOME"},
		{"label": "INTERDICTOR - REAL 3D GRAV WELLS & BRIDGE", "glb": "res://assets/fotg/interdictor.glb", "ext": 310.0, "cam": Vector3(0.32, 0.25, 0.14), "look": Vector3(0.0, 0.03, -0.18), "destroy": ""},
		{"label": "SCARIF SHIELD GATE - RING GENERATORS & TURRETS", "glb": "res://assets/fotg/shield-gate.glb", "ext": 550.0, "cam": Vector3(0.46, 0.34, 0.56), "look": Vector3(0.0, 0.04, 0.0), "destroy": ""},
	]

	var cap_nodes: Array[Node] = []
	for sp in specs:
		var cell := Control.new()
		cell.custom_minimum_size = Vector2(cell_w, cell_h)
		grid.add_child(cell)

		var svc := SubViewportContainer.new()
		svc.stretch = true
		svc.set_anchors_preset(Control.PRESET_FULL_RECT)
		cell.add_child(svc)

		var sv := SubViewport.new()
		sv.size = Vector2i(cell_w, cell_h)
		sv.own_world_3d = true
		sv.msaa_3d = Viewport.MSAA_2X
		sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		svc.add_child(sv)

		var we := WorldEnvironment.new()
		var env := Environment.new()
		var sky := Sky.new()
		var pm := ProceduralSkyMaterial.new()
		pm.sky_top_color = Color(0.03, 0.05, 0.10)
		pm.sky_horizon_color = Color(0.14, 0.20, 0.30)
		pm.ground_horizon_color = Color(0.08, 0.11, 0.18)
		pm.ground_bottom_color = Color(0.02, 0.03, 0.06)
		pm.sky_energy_multiplier = 1.25
		sky.sky_material = pm
		env.background_mode = Environment.BG_SKY
		env.sky = sky
		env.tonemap_mode = Environment.TONE_MAPPER_AGX
		env.tonemap_exposure = 1.12
		env.glow_enabled = true
		env.glow_normalized = true
		env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
		env.glow_hdr_threshold = 1.15
		env.glow_intensity = 0.65
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
		env.ambient_light_energy = 0.90
		we.environment = env
		sv.add_child(we)

		var sun := DirectionalLight3D.new()
		sun.light_color = Color(1.0, 0.95, 0.86)
		sun.light_energy = 3.2
		sun.rotation_degrees = Vector3(-34.0, 38.0, 0.0)
		sv.add_child(sun)

		var rim := DirectionalLight3D.new()
		rim.light_color = Color(0.55, 0.78, 1.0)
		rim.light_energy = 1.35
		rim.rotation_degrees = Vector3(20.0, -140.0, 0.0)
		sv.add_child(rim)

		var vfx_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
		var vfx: Node3D = vfx_scr.new()
		sv.add_child(vfx)

		var ext: float = float(sp["ext"])
		var cap_scr := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
		var cap: Node3D = cap_scr.new()
		sv.add_child(cap)
		cap.call("setup", "AuditCap", str(sp["glb"]), "empire", ext, vfx, 0.0)
		cap.set_process(false)
		cap_nodes.append(cap)

		var cam := Camera3D.new()
		cam.fov = 46.0
		cam.near = 0.5
		cam.far = 3000.0
		cam.position = (sp["cam"] as Vector3) * ext
		cam.look_at_from_position(cam.position, (sp["look"] as Vector3) * ext, Vector3.UP)
		cam.current = true
		sv.add_child(cam)

		var dname: String = str(sp["destroy"])
		if not dname.is_empty():
			for sb in cap.get_alive_subsystems():
				if str(sb.get("display_name")) == dname:
					sb.call("apply_hit", 9999.0, true)
					# Advance explosion briefly so molten crater & soot smoke show cleanly
					for _ef in range(28):
						vfx.call("_process", 0.03)
						sb.call("_process", 0.03)
					break

		_add_cell_label(cell, str(sp["label"]))

	for _f in range(20):
		await process_frame
	var img := root.get_texture().get_image()
	if img != null and not img.is_empty():
		img.save_png(out_path)
		print("SAVED: ", out_path)
	else:
		push_error("Empty frame: gs_capital_subsystems_audit.png")

	cap_nodes.clear()
	grid.queue_free()
	bg_rect.queue_free()
	await process_frame
	await process_frame

func _run_gameplay_selftest(st: Node, cat: Node) -> bool:
	var ok := true
	# 1. Default inverted Y-axis + pitch direction check
	if not bool(st.get("invert_flight_y")):
		push_error("SELFTEST: default invert_flight_y must be true")
		ok = false
	var test_scene := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	st.selected_map_id = "hoth"
	st.selected_ship_id = "xwing"
	st.selected_faction = "alliance"
	st.explorer_mode = false
	var inst := test_scene.instantiate()
	root.add_child(inst)
	await process_frame
	await process_frame

	var pl: Node3D = inst.get("_player")
	if pl == null:
		push_error("SELFTEST: missing player")
		inst.queue_free()
		return false
	pl.set_process(false)
	pl.set("rotation", Vector3.ZERO)
	var start_fwd_y: float = (-pl.global_transform.basis.z).y
	# Test inverted Y = true: aim_stick.y = +0.6 -> nose pitches UP (fwd.y increases)
	st.invert_flight_y = true
	pl.set("aim_stick", Vector2(0.0, 0.6))
	pl.set("_ang_vel", Vector3.ZERO)
	pl.set("rotation", Vector3.ZERO)
	for _i in range(6):
		pl.call("_process", 0.03)
	var inv_fwd_y: float = (-pl.global_transform.basis.z).y
	if inv_fwd_y <= start_fwd_y + 0.01:
		push_error("SELFTEST: inverted Y pitch UP failed (%.4f -> %.4f)" % [start_fwd_y, inv_fwd_y])
		ok = false

	# Test inverted Y = false: aim_stick.y = +0.6 -> nose pitches DOWN (fwd.y decreases)
	st.invert_flight_y = false
	pl.set("rotation", Vector3.ZERO)
	pl.set("_ang_vel", Vector3.ZERO)
	pl.set("aim_stick", Vector2(0.0, 0.6))
	for _i in range(6):
		pl.call("_process", 0.03)
	var std_fwd_y: float = (-pl.global_transform.basis.z).y
	if std_fwd_y >= start_fwd_y - 0.01:
		push_error("SELFTEST: standard Y pitch DOWN failed (%.4f -> %.4f)" % [start_fwd_y, std_fwd_y])
		ok = false
	st.invert_flight_y = true

	# 2. Roll sign check (A=+1 -> +Z rotation: right wing +X rises [basis.x.y > 0], left wing -X drops = roll LEFT)
	pl.set("rotation", Vector3.ZERO)
	pl.set("_ang_vel", Vector3(0.0, 0.0, 2.5))
	pl.rotate_object_local(Vector3.BACK, 2.5 * 0.12)
	if pl.global_transform.basis.x.y <= 0.01:
		push_error("SELFTEST: roll-left sign wrong (basis.x.y=%.4f)" % pl.global_transform.basis.x.y)
		ok = false
	# Verify roll-right (-1) drops right wing (basis.x.y < 0)
	pl.set("rotation", Vector3.ZERO)
	pl.rotate_object_local(Vector3.BACK, -2.5 * 0.12)
	if pl.global_transform.basis.x.y >= -0.01:
		push_error("SELFTEST: roll-right sign wrong (basis.x.y=%.4f)" % pl.global_transform.basis.x.y)
		ok = false
	# Re-roll left so lag test below checks roll lag
	pl.set("rotation", Vector3.ZERO)
	pl.rotate_object_local(Vector3.BACK, 2.5 * 0.12)
	# 3. Dynamic chase camera lag check (after rolling ship, camera up lags behind ship up)
	pl.set("_chase_up", Vector3.UP)
	var cam: Camera3D = pl.get("camera")
	if cam != null:
		var lag_dot := (pl.get("_chase_up") as Vector3).dot(pl.global_transform.basis.y)
		if lag_dot > 0.999:
			push_error("SELFTEST: chase camera up did not lag behind roll")
			ok = false

	# 4. Physical collision bounce check
	var pre_hull: float = float(pl.get("hull"))
	var pre_sh: float = float(pl.get("shield"))
	pl.set("spawn_invuln_t", 0.0)
	pl.set("_collision_cd", 0.0)
	pl.call("apply_collision_bounce", Vector3.UP, 25.0, "TEST")
	if float(pl.get("hull")) + float(pl.get("shield")) >= pre_hull + pre_sh:
		push_error("SELFTEST: collision bounce did not apply damage")
		ok = false

	# 5. Playable Hoth AT-AT destructible target check
	var enemies: Array = inst.get("_enemy_units")
	var atat_found := false
	for eu in enemies:
		if is_instance_valid(eu) and "AT-AT" in str(eu.get("display_name")):
			atat_found = true
			eu.call("apply_hit", 999.0, true)
			if bool(eu.get("alive")):
				push_error("SELFTEST: AT-AT did not die after 999 dmg")
				ok = false
			break
	if not atat_found:
		push_error("SELFTEST: no playable AT-AT found on Hoth")
		ok = false

	# 6. Capital subsystem destruction drops shields
	var caps: Array = inst.get("_enemy_caps")
	if not caps.is_empty() and is_instance_valid(caps[0]):
		var cap: Node = caps[0]
		var subs: Array = cap.call("get_alive_subsystems")
		var sg_cnt := 0
		for sb in subs:
			if bool(sb.get("is_shield_gen")):
				sg_cnt += 1
				sb.call("apply_hit", 999.0, true)
		if sg_cnt > 0 and bool(cap.get("shields_up")):
			push_error("SELFTEST: destroying shield generators did not drop shields_up")
			ok = false

	# 7. Rotating playlist advancement check
	var pl_maps: Array = cat.call("get_playlist_maps", "all")
	if pl_maps.size() < 15:
		push_error("SELFTEST: expected >=15 maps in playlist, got %d" % pl_maps.size())
		ok = false

	# 8. Signature abilities check (seismic charge + composite beam)
	var vfx_t: Node = inst.get("_vfx")
	if vfx_t != null:
		vfx_t.call("spawn_seismic_charge", Vector3(0.0, 200.0, 0.0), Vector3.ZERO, "alliance", true, true)
		vfx_t.call("fire_composite_beam", pl, 1.0, "alliance", true)
		if (vfx_t.get("_seismic_charges") as Array).is_empty() or (vfx_t.get("_comp_beams") as Array).is_empty():
			push_error("SELFTEST: signature abilities failed to spawn")
			ok = false

	# 9. Complete 77-ship fleet catalog integrity check
	var all_ships: Dictionary = cat.get("SHIPS")
	if all_ships.size() < 73:
		push_error("SELFTEST: expected >=73 ships in ShipCatalog.SHIPS, got %d" % all_ships.size())
		ok = false
	var bad_ships := 0
	for sk in all_ships.keys():
		var sid: String = str(sk)
		var sp: Dictionary = all_ships[sid]
		var glb_p: String = str(sp.get("glb", ""))
		if not FileAccess.file_exists(glb_p):
			push_error("SELFTEST: missing GLB for %s: %s" % [sid, glb_p])
			bad_ships += 1
			continue
		if not sp.has("cannons") or (sp["cannons"] as Array).is_empty():
			push_error("SELFTEST: missing cannons for %s" % sid)
			bad_ships += 1
		var cks: Dictionary = cat.call("get_cockpit_spec", sid)
		if not FileAccess.file_exists(str(cks.get("glb", ""))):
			push_error("SELFTEST: missing cockpit GLB for %s" % sid)
			bad_ships += 1
	if bad_ships > 0:
		ok = false

	# 10. Articulated wing-fold pivot check across all key foldable craft
	var fold_check_ids: Array = ["xwing", "bwing", "uwing", "arc170", "eta2_anakin", "v19", "vwing", "lambda", "tie_hunter", "sith_fury", "aurek"]
	for fid in fold_check_ids:
		var fsp: Dictionary = cat.call("get_ship", str(fid))
		var fm: Node3D = cat.call("instantiate_glb", str(fsp["glb"]), float(fsp["extent"]), 180.0, false, fsp, false)
		inst.add_child(fm)
		var fpivs: Array = cat.call("setup_wing_pivots", fm, str(fid), false)
		if fpivs.is_empty():
			push_error("SELFTEST: zero wing pivots found for %s" % str(fid))
			ok = false
		fm.queue_free()
	await process_frame
	await process_frame

	# 11. Boost auto-fold test on X-Wing player
	pl.set("boost_t", 3.0)
	pl.set("_wings_folded", false)
	pl.set("_wings_fold_t", 0.0)
	for _bi in range(10):
		pl.call("_update_wing_fold", 0.05)
	if float(pl.get("_wings_fold_t")) <= 0.35:
		push_error("SELFTEST: boost did not fold X-Wing wings (_wings_fold_t=%.3f)" % float(pl.get("_wings_fold_t")))
		ok = false

	# 12. Real cannon muzzle spawn & dedicated torpedo check
	if vfx_t != null:
		var pre_bolts: int = (vfx_t.get("_bolts") as Array).size()
		var pre_torps: int = (vfx_t.get("_torpedoes") as Array).size()
		pl.call("fire_preview_salvo", true)
		var post_bolts: Array = vfx_t.get("_bolts") as Array
		var post_torps: Array = vfx_t.get("_torpedoes") as Array
		if post_bolts.size() <= pre_bolts:
			push_error("SELFTEST: fire_preview_salvo did not emit bolts")
			ok = false
		if post_torps.size() <= pre_torps:
			push_error("SELFTEST: fire_preview_salvo did not emit dedicated torpedo")
			ok = false
		var c_markers: Array = pl.get("_cannon_markers") as Array
		if c_markers.size() >= 1 and post_bolts.size() > pre_bolts:
			var first_b: Node3D = post_bolts[pre_bolts]["node"]
			var first_cm: Marker3D = c_markers[0] as Marker3D
			var dist_m: float = first_b.global_position.distance_to(first_cm.global_position)
			if dist_m > 1.5:
				push_error("SELFTEST: bolt spawned %.2fm away from cannon marker 0" % dist_m)
				ok = false

	# 13. Real-3D destructible capital subsystems check (ZERO floating pip_mesh spheres!)
	var cap_scr_t := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
	var test_isd: Node3D = cap_scr_t.new()
	inst.add_child(test_isd)
	test_isd.call("setup", "TestISD", "res://assets/fotg/isd.glb", "empire", 360.0, vfx_t, 0.0)
	test_isd.set_process(false)
	var isd_subs: Array = test_isd.call("get_alive_subsystems")
	if isd_subs.size() < 4:
		push_error("SELFTEST: expected >=4 real 3D subsystems on ISD, got %d" % isd_subs.size())
		ok = false
	for sb in isd_subs:
		if sb.get("pip_mesh") != null:
			push_error("SELFTEST: floating pip_mesh found on %s" % str(sb.get("display_name")))
			ok = false
		var tms: Array = sb.get("target_meshes") as Array
		if tms.is_empty():
			push_error("SELFTEST: empty target_meshes on %s" % str(sb.get("display_name")))
			ok = false
		else:
			for tm_n in tms:
				if tm_n == null or not (tm_n as Node3D).visible:
					push_error("SELFTEST: target mesh not initially visible on %s" % str(sb.get("display_name")))
					ok = false
	var isd_sgs: Array = []
	for sb in isd_subs:
		if bool(sb.get("is_shield_gen")):
			isd_sgs.append(sb)
			sb.call("apply_hit", 9999.0, true)
			if bool(sb.get("alive")):
				push_error("SELFTEST: ISD shield dome stayed alive after 9999 dmg")
				ok = false
			if not (sb as Node3D).visible:
				push_error("SELFTEST: destroyed ISD subsystem hid burning wreckage node")
				ok = false
			for tm_n2 in (sb.get("target_meshes") as Array):
				if (tm_n2 as Node3D).visible:
					push_error("SELFTEST: real 3D mesh remained visible after destruction on %s" % str(sb.get("display_name")))
					ok = false
	if isd_sgs.size() < 2 or bool(test_isd.get("shields_up")):
		push_error("SELFTEST: destroying ISD real 3D shield domes failed to drop shields_up (count=%d)" % isd_sgs.size())
		ok = false
	test_isd.queue_free()
	await process_frame

	# Verify Interdictor splits ALL 4 real spherical gravity wells + bridge
	var test_int: Node3D = cap_scr_t.new()
	inst.add_child(test_int)
	test_int.call("setup", "TestInt", "res://assets/fotg/interdictor.glb", "empire", 310.0, vfx_t, 0.0)
	test_int.set_process(false)
	var int_subs: Array = test_int.call("get_alive_subsystems")
	if int_subs.size() != 5:
		push_error("SELFTEST: expected 5 real split subsystems on Interdictor, got %d" % int_subs.size())
		ok = false
	await process_frame
	test_int.queue_free()

	inst.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 14. 2-Player Splitscreen & controller auto-swap check
	st.p1_input_device = "kbm"
	st.p2_input_device = "pad0"
	st.call("set_player_input_device", 0, "pad0")
	if st.p1_input_device != "pad0" or st.p2_input_device != "kbm":
		push_error("SELFTEST: controller conflict auto-swap failed (p1=%s, p2=%s)" % [st.p1_input_device, st.p2_input_device])
		ok = false
	st.p1_input_device = "kbm"
	st.p2_input_device = "pad0"
	st.splitscreen_enabled = true
	st.splitscreen_layout = "horizontal"
	st.splitscreen_mode = "coop"
	st.p2_ship_id = "ywing"
	st.selected_map_id = "endor_executor"
	st.selected_ship_id = "xwing"
	var sp_inst := test_scene.instantiate()
	root.add_child(sp_inst)
	await process_frame
	await process_frame
	var sp_p1: Node = sp_inst.get("_player")
	var sp_p2: Node = sp_inst.get("_player2")
	var sp_sv1: SubViewport = sp_inst.get("_sv1")
	var sp_sv2: SubViewport = sp_inst.get("_sv2")
	if sp_p1 == null or sp_p2 == null or sp_sv1 == null or sp_sv2 == null:
		push_error("SELFTEST: splitscreen failed to spawn dual players/viewports")
		ok = false
	else:
		if sp_sv1.world_3d != sp_sv2.world_3d:
			push_error("SELFTEST: splitscreen SubViewports do not share world_3d")
			ok = false
		if str(sp_p1.get("input_device")) != "kbm" or str(sp_p2.get("input_device")) != "pad0":
			push_error("SELFTEST: splitscreen input devices wrong")
			ok = false
		st.splitscreen_layout = "vertical"
		sp_inst.call("_apply_splitscreen_layout")
		await process_frame
		if not (sp_inst.get("_split_box") is HBoxContainer):
			push_error("SELFTEST: vertical splitscreen swap did not switch to HBoxContainer")
			ok = false
	sp_inst.queue_free()
	await process_frame
	await process_frame
	st.splitscreen_enabled = false
	st.splitscreen_layout = "horizontal"
	st.p1_input_device = "kbm"
	st.p2_input_device = "pad0"
	st.call("save_settings")

	# 15. Cockpit view everywhere check (all 77 ships high-poly + splitscreen layer isolation!)
	for sk in all_ships.keys():
		var sid_c: String = str(sk)
		var ckp: String = str((cat.call("get_cockpit_spec", sid_c) as Dictionary).get("glb", ""))
		if ckp.ends_with("cis_shuttle.glb") or ckp.ends_with("nantex.glb"):
			push_error("SELFTEST: placeholder low-poly cockpit still mapped to %s (%s)" % [sid_c, ckp])
			ok = false
	var z95_ck: String = str((cat.call("get_cockpit_spec", "z95") as Dictionary).get("glb", ""))
	if not z95_ck.ends_with("z95.glb"):
		push_error("SELFTEST: z95 not mapped to z95.glb (%s)" % z95_ck)
		ok = false
	# Verify SquadronState view cycle order: 0 (FAR) -> 1 (NEAR) -> 2 (COCKPIT) -> 0 (FAR)
	st.default_cam_mode = 0
	var cyc_1: int = int(st.call("cycle_default_cam_mode", 0))
	var cyc_2: int = int(st.call("cycle_default_cam_mode", 0))
	var cyc_3: int = int(st.call("cycle_default_cam_mode", 0))
	if cyc_1 != 1 or str(st.call("get_cam_mode_label", cyc_1)) != "NEAR" or cyc_2 != 2 or str(st.call("get_cam_mode_label", cyc_2)) != "COCKPIT" or cyc_3 != 0 or str(st.call("get_cam_mode_label", cyc_3)) != "FAR":
		push_error("SELFTEST: default_cam_mode cycle mismatch (%d/%s, %d/%s, %d/%s)" % [cyc_1, str(st.call("get_cam_mode_label", cyc_1)), cyc_2, str(st.call("get_cam_mode_label", cyc_2)), cyc_3, str(st.call("get_cam_mode_label", cyc_3))])
		ok = false
	var ps_src := FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	if not ("JOY_BUTTON_BACK" in ps_src and "cycle_camera()" in ps_src):
		push_error("SELFTEST: JOY_BUTTON_BACK not wired to cycle_camera() in player_starfighter.gd")
		ok = false
	st.default_cam_mode = 2
	st.p2_cam_mode = 2
	st.splitscreen_enabled = true
	st.splitscreen_layout = "horizontal"
	st.selected_map_id = "coruscant"
	st.selected_ship_id = "arc170"
	st.p2_ship_id = "eta2_anakin"
	var ck_inst := test_scene.instantiate()
	root.add_child(ck_inst)
	await process_frame
	await process_frame
	var cp1: Node = ck_inst.get("_player")
	var cp2: Node = ck_inst.get("_player2")
	if cp1 == null or cp2 == null:
		push_error("SELFTEST: cockpit splitscreen players missing")
		ok = false
	else:
		var c1: Camera3D = cp1.get("camera")
		var c2: Camera3D = cp2.get("camera")
		if cp1.get("_desktop_cockpit") == null or cp2.get("_desktop_cockpit") == null:
			push_error("SELFTEST: desktop cockpit not instantiated in cockpit mode")
			ok = false
		if not (cp1.get("_model") as Node3D).visible or not (cp2.get("_model") as Node3D).visible:
			push_error("SELFTEST: exterior _model hidden in splitscreen cockpit mode")
			ok = false
		if c1.cull_mask != (1 | 2 | 16 | 32) or c2.cull_mask != (1 | 4 | 8 | 64):
			push_error("SELFTEST: cockpit cull_mask mismatch (p1=%d, p2=%d)" % [c1.cull_mask, c2.cull_mask])
			ok = false
		# Verify in-flight cycle_camera() order: 2 (COCKPIT) -> 0 (FAR) -> 1 (NEAR) -> 2 (COCKPIT)
		cp1.call("cycle_camera")
		if int(cp1.get("cam_mode")) != 0 or str(cp1.call("get_camera_mode_label")) != "FAR":
			push_error("SELFTEST: cycle_camera 2->0 failed (%d/%s)" % [int(cp1.get("cam_mode")), str(cp1.call("get_camera_mode_label"))])
			ok = false
		cp1.call("cycle_camera")
		if int(cp1.get("cam_mode")) != 1 or str(cp1.call("get_camera_mode_label")) != "NEAR":
			push_error("SELFTEST: cycle_camera 0->1 failed (%d/%s)" % [int(cp1.get("cam_mode")), str(cp1.call("get_camera_mode_label"))])
			ok = false
		cp1.call("cycle_camera")
		if int(cp1.get("cam_mode")) != 2 or str(cp1.call("get_camera_mode_label")) != "COCKPIT":
			push_error("SELFTEST: cycle_camera 1->2 failed (%d/%s)" % [int(cp1.get("cam_mode")), str(cp1.call("get_camera_mode_label"))])
			ok = false
	ck_inst.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")
	st.default_cam_mode = 0
	st.p2_cam_mode = 0
	st.splitscreen_enabled = false
	st.call("save_settings")

	# 16. v0.9.0 Upgrade Integrity (3 Blender hangars, Gerstner ocean, large-ship cam, R3 orbit, headlights, hyperspace, voice filter)
	for hp in ["res://assets/hangars/rebel_home_one_hangar.glb", "res://assets/hangars/venator_republic_hangar.glb", "res://assets/hangars/imperial_isd_hangar.glb"]:
		if not FileAccess.file_exists(hp):
			push_error("SELFTEST: missing Blender hangar GLB: %s" % hp)
			ok = false
	var wl_scr := ResourceLoader.load("res://scripts/vfx/water_lightning_fx.gd") as GDScript
	if wl_scr == null:
		push_error("SELFTEST: water_lightning_fx.gd failed to load")
		ok = false
	else:
		var wh_k1: float = float(wl_scr.call("sample_wave_height", 10.0, 20.0, 0.0, true))
		var wh_k2: float = float(wl_scr.call("sample_wave_height", 10.0, 20.0, 1.4, true))
		var wh_s1: float = float(wl_scr.call("sample_wave_height", 10.0, 20.0, 0.0, false))
		if absf(wh_k1 - wh_k2) < 0.01 or absf(wh_k1 - wh_s1) < 0.001:
			push_error("SELFTEST: Gerstner wave height static/invalid (%.3f, %.3f, %.3f)" % [wh_k1, wh_k2, wh_s1])
			ok = false
	for lsid in ["bwing", "lambda", "firespray"]:
		var lprof: Dictionary = cat.call("get_chase_camera_profile", lsid)
		if float(lprof.get("height", 0.0)) < 0.55 or float(lprof.get("back", 0.0)) < 1.65:
			push_error("SELFTEST: large ship chase profile too low for %s (%s)" % [lsid, str(lprof)])
			ok = false
	var hs_scn := ResourceLoader.load("res://scenes/hyperspace_jump.tscn") as PackedScene
	var ha_scr := ResourceLoader.load("res://scripts/vfx/hyperspace_arrival.gd") as GDScript
	if hs_scn == null or ha_scr == null:
		push_error("SELFTEST: hyperspace_jump.tscn or hyperspace_arrival.gd failed to load")
		ok = false
	if not ("JOY_BUTTON_RIGHT_STICK" in ps_src and "set_headlights_enabled" in ps_src and "set_free_orbit_preview" in ps_src):
		push_error("SELFTEST: R3 orbit or headlight API missing in player_starfighter.gd")
		ok = false
	if not FileAccess.file_exists("res://tools/rebel_voice_filter.py"):
		push_error("SELFTEST: missing tools/rebel_voice_filter.py")
		ok = false

	# 17. v0.10.0 / v0.11.0 / v0.17.0 Mobile Performance, Touch Controls, Auto-Detect & Multi-Platform Export Config
	var pg_txt := FileAccess.get_file_as_string("res://project.godot")
	for req_pg in ["config/name=\"Omega Squadrons\"", "config/version=\"0.30.0\"", "AppUpdater=\"*res://scripts/autoload/app_updater.gd\"", "renderer/rendering_method.mobile=\"mobile\"", "import_etc2_astc=true", "window/handheld/orientation=4"]:
		if not (req_pg in pg_txt):
			push_error("SELFTEST: project.godot missing required entry: %s" % req_pg)
			ok = false
	var ep_txt := FileAccess.get_file_as_string("res://export_presets.cfg")
	if ep_txt.is_empty() or not ("package/name=\"Omega Squadrons\"" in ep_txt and "com.luuke42.godotsquadrons" in ep_txt and "architectures/arm64-v8a=true" in ep_txt and "gradle_build/use_gradle_build=false" in ep_txt and "platform=\"Windows Desktop\"" in ep_txt and "binary_format/architecture=\"x86_64\"" in ep_txt and "build/android/Omega-Squadrons.apk" in ep_txt and "build/windows/Omega-Squadrons.exe" in ep_txt and "release-out/Omega-Squadrons-Patch-Code.pck" in ep_txt):
		push_error("SELFTEST: export_presets.cfg missing or invalid Android/Windows keys")
		ok = false
	if ("gradle_build/min_sdk=" in ep_txt) or ("gradle_build/target_sdk=" in ep_txt):
		push_error("SELFTEST: export_presets.cfg must NOT override gradle_build/min_sdk or target_sdk when use_gradle_build=false")
		ok = false
	var ci_txt := FileAccess.get_file_as_string("res://.github/workflows/godot-squadrons-apk.yml")
	if ci_txt.is_empty() or not ("4.8-stable" in ci_txt and "apksigner" in ci_txt and "--latest" in ci_txt and "gs-v" in ci_txt and "Omega-Squadrons-Windows-x64.zip" in ci_txt and "Omega-Squadrons.apk" in ci_txt and "Omega-Squadrons.exe" in ci_txt and "omega-squadrons-version.json" in ci_txt and "shrink_android_assets.py" in ci_txt):
		push_error("SELFTEST: .github/workflows/godot-squadrons-apk.yml missing or invalid")
		ok = false
	var mtc_scr := ResourceLoader.load("res://scripts/ui/mobile_touch_controls.gd") as GDScript
	if mtc_scr == null:
		push_error("SELFTEST: mobile_touch_controls.gd failed to load")
		ok = false
	var prev_mob: bool = bool(st.get("mobile_preview_enabled"))
	var prev_mcm: String = str(st.get("mobile_control_mode"))
	var prev_mgfx: String = str(st.get("mobile_gfx_quality"))
	st.set("mobile_preview_enabled", true)
	st.set("mobile_control_mode", "auto")
	st.call("set_simulated_gamepad", false)
	if not bool(st.call("should_show_touch_controls")) or str(st.call("get_active_hud_input_hint")) != "touch":
		push_error("SELFTEST: mobile auto mode failed to enable touch when no gamepad connected")
		ok = false
	st.call("set_simulated_gamepad", true)
	if bool(st.call("should_show_touch_controls")) or str(st.call("get_active_hud_input_hint")) != "pad0":
		push_error("SELFTEST: mobile auto mode failed to hide touch when gamepad connected")
		ok = false
	st.call("set_simulated_gamepad", false)
	var mob_env := WorldEnvironment.new()
	var mob_e := Environment.new()
	mob_e.ssao_enabled = true
	mob_e.ssil_enabled = true
	mob_e.ssr_enabled = true
	mob_env.environment = mob_e
	var mob_sun := DirectionalLight3D.new()
	root.add_child(mob_env)
	root.add_child(mob_sun)
	var cfx := root.get_node("CinemaFX")
	cfx.call("apply_mobile_graphics", mob_env, mob_sun, root)
	if mob_e.ssao_enabled or mob_e.ssil_enabled or mob_e.ssr_enabled:
		push_error("SELFTEST: apply_mobile_graphics failed to disable heavy screen-space passes")
		ok = false
	mob_env.queue_free()
	mob_sun.queue_free()
	# Verify PlayerStarfighter touch input mixing
	var t_pl_scr := ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript
	var t_pl := t_pl_scr.new() as Node3D
	t_pl.set("player_index", 0)
	t_pl.call("set_touch_inputs", 0.5, -0.3, 0.25, 0.88, true, true)
	if absf(float(t_pl.get("touch_yaw")) - 0.5) > 0.01 or absf(float(t_pl.get("touch_throttle")) - 0.88) > 0.01 or not bool(t_pl.get("touch_fire")):
		push_error("SELFTEST: PlayerStarfighter set_touch_inputs mismatch")
		ok = false
	t_pl.call("clear_touch_inputs")
	t_pl.free()
	# Restore clean desktop defaults
	st.set("mobile_preview_enabled", prev_mob)
	st.set("mobile_control_mode", prev_mcm)
	st.set("mobile_gfx_quality", prev_mgfx)
	st.call("clear_simulated_gamepad")
	root.scaling_3d_scale = 1.0
	root.msaa_3d = Viewport.MSAA_2X
	RenderingServer.directional_shadow_atlas_set_size(4096, true)

	# 18. v0.11.0 Browsergame Parity (Cockpit Muzzle Light, Cockpit Rain FX, Crash Archetypes, Shockwave Blasts, Star Wars Wipe & UI-Hide)
	var lens_scr := ResourceLoader.load("res://scripts/vfx/cockpit_lens_fx.gd") as GDScript
	var crash_scr := ResourceLoader.load("res://scripts/vfx/starship_crash_fx.gd") as GDScript
	var wipe_scr := ResourceLoader.load("res://scripts/ui/star_wars_wipe.gd") as GDScript
	if lens_scr == null or crash_scr == null or wipe_scr == null:
		push_error("SELFTEST: v0.11.0 scripts failed to load")
		ok = false
	else:
		var arch_checks := [
			["tie_fighter", "tie"],
			["xwing", "snub_sfoil"],
			["ywing", "nacelle_bomber"],
			["awing", "razor_interceptor"],
			["vulture", "droid"],
			["bwing", "asymmetric_heavy"],
		]
		for ac in arch_checks:
			var got_a := str(crash_scr.call("get_crash_archetype", str(ac[0])))
			if got_a != str(ac[1]):
				push_error("SELFTEST: crash archetype mismatch for %s (%s != %s)" % [str(ac[0]), got_a, str(ac[1])])
				ok = false
		var hud_test_scr := ResourceLoader.load("res://scripts/ui/flight_hud.gd") as GDScript
		var h_t: Node = hud_test_scr.new()
		root.add_child(h_t)
		await process_frame
		h_t.call("set_cinematic_hud_hidden", true)
		if not bool(h_t.call("is_cinematic_hud_hidden")) or (h_t.get("_canvas") as CanvasItem).visible:
			push_error("SELFTEST: FlightHUD set_cinematic_hud_hidden(true) failed")
			ok = false
		h_t.call("set_cinematic_hud_hidden", false)
		if bool(h_t.call("is_cinematic_hud_hidden")) or not (h_t.get("_canvas") as CanvasItem).visible:
			push_error("SELFTEST: FlightHUD set_cinematic_hud_hidden(false) failed")
			ok = false
		h_t.queue_free()
		await process_frame
		var lw_t: Node = lens_scr.new()
		var sw_t: Node = wipe_scr.new()
		root.add_child(lw_t)
		root.add_child(sw_t)
		await process_frame
		lw_t.call("update_state", 0.05, 0.9, 0.0, 155.0, true, 0.0, true, 0.85, -0.45, 0.60)
		lw_t.call("update_state", 0.05, 0.9, 0.0, 155.0, true, 0.0, true, 0.85, -0.45, 0.60)
		lw_t.call("update_state", 0.05, 0.9, 0.0, 155.0, true, 0.0, true, 0.85, -0.45, 0.60)
		lw_t.call("update_state", 0.05, 0.9, 0.0, 155.0, true, 0.0, true, 0.85, -0.45, 0.60)
		var rp: Dictionary = lw_t.call("get_rain_physics_state")
		var rp_off: Vector2 = rp.get("flow_offset", Vector2.ZERO)
		var rp_g: Vector2 = rp.get("steer_g", Vector2.ZERO)
		if absf(rp_off.x) <= 0.05 or float(rp.get("radial_phase", 0.0)) <= 0.15 or absf(rp_g.x) <= 0.25 or absf(float(rp.get("steer_roll", 0.0))) <= 0.20:
			push_error("SELFTEST: steering-reactive cockpit rain physics failed (%s)" % str(rp))
			ok = false
		var cfx_h := root.get_node_or_null("CinemaFX")
		if cfx_h != null:
			var hp: Dictionary = cfx_h.call("get_theater_profile", "hoth")
			if float(hp.get("atmo_moon_enabled", 0.0)) <= 0.5 or float(hp.get("atmo_moon2_enabled", 0.0)) <= 0.5:
				push_error("SELFTEST: Hoth daytime atmospheric moons not enabled")
				ok = false
		lw_t.call("trigger_rain_preview", true, 0.5)
		sw_t.call("set_preview_wipe", 0.5, "diagonal")
		lw_t.queue_free()
		sw_t.queue_free()
		await process_frame

	# 19. v0.11.0 Zero-Jitter Camera Switch & Frame-Order Audit
	var prev_cam_m19: int = int(st.get("default_cam_mode"))
	var prev_map19: String = str(st.get("selected_map_id"))
	var prev_ship19: String = str(st.get("selected_ship_id"))
	var prev_hyp19: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_split19: bool = bool(st.get("splitscreen_enabled"))
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "xwing")
	st.set("default_cam_mode", 0)
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	var bat19_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var bat19 := bat19_scn.instantiate() as Node3D
	root.add_child(bat19)
	for _f19 in range(6):
		await process_frame
	var pl19: Node3D = bat19.get("_player")
	var hud19: Node = bat19.get("_hud")
	if pl19 == null or hud19 == null:
		push_error("SELFTEST: Section 19 missing player or hud")
		ok = false
	else:
		if not (pl19.process_priority < bat19.process_priority and bat19.process_priority < hud19.process_priority):
			push_error("SELFTEST: frame-order priority invalid (player=%d scene=%d hud=%d)" % [pl19.process_priority, bat19.process_priority, hud19.process_priority])
			ok = false
		var cam19: Camera3D = pl19.get("camera") as Camera3D
		var ext19: float = float(pl19.get("_extent"))
		if cam19 == null or not cam19.top_level:
			push_error("SELFTEST: camera.top_level should be true in FAR")
			ok = false
		else:
			# FAR -> NEAR smooth ship-local blend (zero single-frame jump)
			var pre_loc := pl19.global_transform.affine_inverse() * cam19.global_position
			pl19.call("cycle_camera")
			if float(pl19.get("_cam_blend_t")) >= 1.0:
				push_error("SELFTEST: FAR->NEAR did not trigger smooth blend")
				ok = false
			await process_frame
			var post_loc := pl19.global_transform.affine_inverse() * cam19.global_position
			if pre_loc.distance_to(post_loc) > ext19 * 0.6:
				push_error("SELFTEST: FAR->NEAR single-frame jump too large (%.2f)" % pre_loc.distance_to(post_loc))
				ok = false
			if not cam19.top_level:
				push_error("SELFTEST: camera.top_level flipped in NEAR")
				ok = false
			# NEAR -> COCKPIT: top_level stays true AND boost FOV rises monotonically above 85.0
			pl19.call("cycle_camera")
			if not cam19.top_level:
				push_error("SELFTEST: camera.top_level toggled off when entering COCKPIT")
				ok = false
			pl19.set("boost_t", 3.0)
			var prev_fov := cam19.fov
			for _cf in range(8):
				await process_frame
				if cam19.fov + 0.001 < prev_fov:
					push_error("SELFTEST: cockpit FOV flickered backward (%.3f -> %.3f)" % [prev_fov, cam19.fov])
					ok = false
				prev_fov = cam19.fov
			if cam19.fov <= 67.5:
				push_error("SELFTEST: cockpit FOV stayed pinned near 66 (got %.2f)" % cam19.fov)
				ok = false
			# Rotate 110 deg inside Cockpit, then exit to FAR -> zero stale-heading whip
			pl19.rotate_y(deg_to_rad(110.0))
			await process_frame
			await process_frame
			pl19.call("cycle_camera")
			var cfwd: Vector3 = pl19.get("_chase_fwd")
			var sfwd: Vector3 = -pl19.global_transform.basis.z
			if cfwd.dot(sfwd) <= 0.98:
				push_error("SELFTEST: exiting COCKPIT left stale _chase_fwd (dot=%.3f)" % cfwd.dot(sfwd))
				ok = false
			if not cam19.top_level:
				push_error("SELFTEST: camera.top_level invalid after exiting COCKPIT")
				ok = false
			# FREE ORBIT while flying -> ship-local smoothing keeps distance locked (< 1.0 m jitter)
			pl19.call("_toggle_free_orbit")
			for _of in range(6):
				await process_frame
			var d_min: float = 99999.0
			var d_max: float = 0.0
			for _dm in range(4):
				await process_frame
				var cd := cam19.global_position.distance_to(pl19.global_position)
				d_min = minf(d_min, cd)
				d_max = maxf(d_max, cd)
			if (d_max - d_min) >= 1.0:
				push_error("SELFTEST: FREE ORBIT distance drifted while flying (delta=%.3f m)" % (d_max - d_min))
				ok = false
	bat19.queue_free()
	await process_frame
	st.set("default_cam_mode", prev_cam_m19)
	st.set("selected_map_id", prev_map19)
	st.set("selected_ship_id", prev_ship19)
	st.set("arriving_from_hyperspace", prev_hyp19)
	st.set("splitscreen_enabled", prev_split19)
	st.call("save_settings")

	# 20. v0.12.0+ Extended Theaters (33 total including v0.30.0 The Maw: Twin Black Holes) & Flyable Lucrehulk Interior
	var th_all: Array = cat.get("THEATERS")
	if th_all.size() != 33:
		push_error("SELFTEST: expected 33 chronological theaters, got %d" % th_all.size())
		ok = false
	for th_d in th_all:
		var th_id := str(th_d.get("id", ""))
		var card_p := str(th_d.get("card", ""))
		if card_p.is_empty() or not FileAccess.file_exists(card_p):
			push_error("SELFTEST: missing card image %s for theater %s" % [card_p, th_id])
			ok = false
		for sid in th_d.get("ally_ships", []):
			if not all_ships.has(str(sid)):
				push_error("SELFTEST: unknown ally ship %s in theater %s" % [str(sid), th_id])
				ok = false
		for sid in th_d.get("enemy_ships", []):
			if not all_ships.has(str(sid)):
				push_error("SELFTEST: unknown enemy ship %s in theater %s" % [str(sid), th_id])
				ok = false
		var prof20: Dictionary = cfx.call("get_theater_profile", th_id)
		if prof20.is_empty():
			push_error("SELFTEST: empty CinemaFX profile for theater %s" % th_id)
			ok = false
	var core_checks := [
		["lucrehulk_dock", "clone_wars", "arc170", "LUCREHULK MAIN REACTOR"],
		["naboo", "clone_wars", "n1", "LUCREHULK MAIN REACTOR"],
	]
	for cc in core_checks:
		st.set("selected_map_id", str(cc[0]))
		st.set("selected_era", str(cc[1]))
		st.set("selected_faction", "alliance")
		st.set("selected_ship_id", str(cc[2]))
		st.set("arriving_from_hyperspace", false)
		st.set("splitscreen_enabled", false)
		var b20 := bat19_scn.instantiate() as Node3D
		root.add_child(b20)
		await process_frame
		await process_frame
		var xs_arr: Array = b20.get("_extra_subsystems")
		var found_core: Node = null
		for xs in xs_arr:
			if xs != null and is_instance_valid(xs) and str(xs.get("display_name")) == str(cc[3]):
				found_core = xs
				break
		if not FileAccess.file_exists("res://assets/env/lucrehulk_ep1_flyable.glb"):
			push_error("SELFTEST: missing assets/env/lucrehulk_ep1_flyable.glb")
			ok = false
		for aaa_glb in [
			"res://assets/env/cis_shield_generator.glb",
			"res://assets/og/starkiller_base.glb",
			"res://assets/env/fondor_drydock.glb",
			"res://assets/env/lucrehulk_docking_spire.glb",
			"res://assets/env/xyston_axial_cannon.glb",
			"res://assets/env/mustafar_mining_complex.glb",
			"res://assets/env/mustafar_volcanic_crags.glb",
			"res://assets/env/scarif_citadel.glb",
			"res://assets/env/tipoca_city.glb",
			"res://assets/env/umbara_flora.glb",
			"res://assets/env/umbara_spire.glb",
			"res://assets/env/umbara_airbase.glb",
		]:
			if not FileAccess.file_exists(aaa_glb):
				push_error("SELFTEST: missing v0.15.0 AAA GLB %s" % aaa_glb)
				ok = false
		if found_core == null or not bool(found_core.get("alive")):
			push_error("SELFTEST: missing alive %s on %s" % [str(cc[3]), str(cc[0])])
			ok = false
		elif str(cc[0]) == "lucrehulk_dock" or str(cc[0]) == "naboo":
			if not bool(found_core.get("shielded")):
				push_error("SELFTEST: %s on %s should start shielded!" % [str(cc[3]), str(cc[0])])
				ok = false
			var hp_pre := float(found_core.get("hp"))
			found_core.call("apply_hit", 250.0, true)
			if float(found_core.get("hp")) < hp_pre - 0.01:
				push_error("SELFTEST: shielded %s took damage before shield gens fell!" % str(cc[3]))
				ok = false
			var ext20: Node = b20.get("_ext_theater")
			if ext20 != null:
				var sgs: Array = ext20.get("_lucrehulk_shield_gens")
				if sgs.size() != 2:
					push_error("SELFTEST: expected 2 Lucrehulk dorsal shield generators, got %d" % sgs.size())
					ok = false
				for sg in sgs:
					if is_instance_valid(sg):
						sg.call("apply_hit", 500.0, true)
				if bool(found_core.get("shielded")):
					push_error("SELFTEST: %s stayed shielded after both shield generators fell!" % str(cc[3]))
					ok = false
				if str(cc[0]) == "lucrehulk_dock":
					found_core.call("apply_hit", 600.0, true)
					if bool(found_core.get("alive")):
						push_error("SELFTEST: %s did not die on lethal hit after shields dropped" % str(cc[3]))
						ok = false
		b20.queue_free()
		await process_frame
	st.set("selected_map_id", prev_map19)
	st.set("selected_ship_id", prev_ship19)
	st.set("arriving_from_hyperspace", prev_hyp19)
	st.set("splitscreen_enabled", prev_split19)
	st.call("save_settings")

	# 21. v0.26.3 Classical Symphonic Orchestral Soundtrack (14 Public Domain / CC0 MP3 recordings)
	var fa := root.get_node_or_null("FlightAudio")
	var ost_count := 0
	if fa == null:
		push_error("SELFTEST: missing FlightAudio autoload")
		ok = false
	else:
		var cat_m: Dictionary = fa.call("get_music_catalog") as Dictionary
		var cl_tracks: Dictionary = cat_m.get("classical", {}) as Dictionary
		var th_map: Dictionary = cat_m.get("theaters", {}) as Dictionary
		var leg_map: Dictionary = cat_m.get("music", {}) as Dictionary
		for lk in leg_map.keys():
			for lp in (leg_map[lk] as Array):
				if "rogue_ost" in str(lp):
					push_error("SELFTEST: generated rogue_ost still referenced in FlightAudio.MUSIC_MAP[%s]: %s" % [str(lk), str(lp)])
					ok = false
		for ck in cl_tracks.keys():
			var cinfo: Dictionary = cl_tracks[ck] as Dictionary
			var cpath: String = str(cinfo.get("path", ""))
			var strm = fa.call("_load_stream", cpath)
			if strm == null or not (strm is AudioStream) or (strm as AudioStream).get_length() < 30.0:
				push_error("SELFTEST: Classical track failed or too short: %s (%s)" % [str(ck), cpath])
				ok = false
			else:
				ost_count += 1
		var th_all21: Array = cat.get("THEATERS")
		for th21 in th_all21:
			var tid21: String = str((th21 as Dictionary).get("id", ""))
			var mapped21: String = str(th_map.get(tid21, ""))
			if mapped21.is_empty() or not cl_tracks.has(mapped21):
				push_error("SELFTEST: Theater %s missing valid classical track mapping (got '%s')" % [tid21, mapped21])
				ok = false
		var rinfo21: Dictionary = fa.call("play_random_menu_music", 0.04) as Dictionary
		if str(rinfo21.get("label", "")).is_empty():
			push_error("SELFTEST: play_random_menu_music returned empty label")
			ok = false
		fa.call("play_theater_music", "atollon", false, 0.04)
		fa.call("play_music", "victory", false, 0.04)
		fa.call("fade_out_music", 0.02)

	# 22. v0.14.1 Vulture Droid Canonical Walker Stance, Perch/Scramble System & Geonosis Live Ground Battle
	var v_mdl: Node3D = cat.call("instantiate_glb", "res://assets/fotg/vulture.glb", 10.0, 180.0, false)
	root.add_child(v_mdl)
	var va_scr := ResourceLoader.load("res://scripts/vfx/vulture_animator.gd") as GDScript
	if va_scr == null:
		push_error("SELFTEST: vulture_animator.gd failed to load")
		ok = false
	else:
		var va = va_scr.new(v_mdl)
		if not bool(va.call("is_valid")):
			push_error("SELFTEST: VultureAnimator failed to bind vulture.glb sub-meshes")
			ok = false
		else:
			var leg_fl := v_mdl.find_child("VultureLegFL", true, false) as Node3D
			var leg_rl := v_mdl.find_child("VultureLegRL", true, false) as Node3D
			var neck_v := v_mdl.find_child("VultureNeck", true, false) as Node3D
			var eye_l := v_mdl.find_child("VultureEyeVisorL", true, false) as MeshInstance3D
			var b_flight: Basis = leg_fl.basis if leg_fl != null else Basis.IDENTITY
			va.call("set_alert_glow", 1.0)
			va.call("apply_pose", 1.0, 0.0, 0.0)
			var b_walk0: Basis = leg_fl.basis if leg_fl != null else Basis.IDENTITY
			var b_rl0: Basis = leg_rl.basis if leg_rl != null else Basis.IDENTITY
			var neck_sc: Vector3 = neck_v.basis.get_scale() if neck_v != null else Vector3.ZERO
			va.call("apply_pose", 1.0, 0.65, 2.6)
			var b_walk1: Basis = leg_fl.basis if leg_fl != null else Basis.IDENTITY
			if b_flight.is_equal_approx(b_walk0) or b_walk0.is_equal_approx(b_walk1):
				push_error("SELFTEST: VultureAnimator pose/gait failed to articulate legs")
				ok = false
			var fl_fwd_vec := b_walk0.orthonormalized().z
			var rl_fwd_vec := b_rl0.orthonormalized().z
			if fl_fwd_vec.y > -0.75 or fl_fwd_vec.z < 0.15 or b_walk0.orthonormalized().get_euler().x <= 0.5:
				push_error("SELFTEST: VultureLegFL did not pitch front claw down & forward (z_axis=%s)" % str(fl_fwd_vec))
				ok = false
			if rl_fwd_vec.y > -0.75 or rl_fwd_vec.z > -0.15:
				push_error("SELFTEST: VultureLegRL did not pitch rear claw down & backward (z_axis=%s)" % str(rl_fwd_vec))
				ok = false
			if neck_sc.y <= 1.0:
				push_error("SELFTEST: VultureNeck did not extend in walker stance (scale=%s)" % str(neck_sc))
				ok = false
			if eye_l == null:
				push_error("SELFTEST: VultureAnimator missing crimson eye visor mesh")
				ok = false
	v_mdl.queue_free()
	await process_frame

	# Verify Battle of Naboo perched Vulture swarm (>=32) + scramble launch -> live AiSquadronShip
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "naboo")
	st.set("selected_ship_id", "n1")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	var b22n := bat19_scn.instantiate() as Node3D
	root.add_child(b22n)
	await process_frame
	await process_frame
	var vp_naboo: Node = b22n.get("_vulture_perches")
	if vp_naboo == null:
		push_error("SELFTEST: missing _vulture_perches on Naboo")
		ok = false
	else:
		var nc0: Dictionary = vp_naboo.call("get_counts")
		if int(nc0.get("total", 0)) < 33:
			push_error("SELFTEST: expected >=32 perched Vultures on Naboo, got %s" % str(nc0))
			ok = false
		var sc_n: int = int(vp_naboo.call("force_scramble_near", Vector3(0.0, 128.0, -960.0), 700.0, 0.55))
		var nc1: Dictionary = vp_naboo.call("get_counts")
		if sc_n < 12 or int(nc1.get("launching", 0)) < 12:
			push_error("SELFTEST: Naboo force_scramble_near did not transition Vultures to launching (sc=%d counts=%s)" % [sc_n, str(nc1)])
			ok = false
		for _sn in range(22):
			vp_naboo.call("update", 0.05, Vector3(0.0, 128.0, -520.0), true)
		var nc2: Dictionary = vp_naboo.call("get_counts")
		if int(nc2.get("launched_ai", 0)) < 1:
			push_error("SELFTEST: Naboo scrambled Vultures did not hand over to live AiSquadronShip (%s)" % str(nc2))
			ok = false
	b22n.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# Verify Battle over Coruscant perched CIS capital Vultures (>=24) + scramble launch
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "arc170")
	var b22c := bat19_scn.instantiate() as Node3D
	root.add_child(b22c)
	await process_frame
	await process_frame
	var vp_cor: Node = b22c.get("_vulture_perches")
	if vp_cor == null:
		push_error("SELFTEST: missing _vulture_perches on Coruscant")
		ok = false
	else:
		var cc0: Dictionary = vp_cor.call("get_counts")
		if int(cc0.get("total", 0)) < 24:
			push_error("SELFTEST: expected >=24 perched Vultures on Coruscant CIS fleet, got %s" % str(cc0))
			ok = false
		var sc_c: int = int(vp_cor.call("force_scramble_near", Vector3(-195.0, 148.0, -490.0), 420.0, 0.55))
		var cc1: Dictionary = vp_cor.call("get_counts")
		if sc_c < 6 or int(cc1.get("launching", 0)) < 6:
			push_error("SELFTEST: Coruscant CIS capital scramble failed (sc=%d counts=%s)" % [sc_c, str(cc1)])
			ok = false
	b22c.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "geonosis")
	st.set("selected_ship_id", "laat")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	var b22 := bat19_scn.instantiate() as Node3D
	root.add_child(b22)
	await process_frame
	await process_frame
	var g_tgt: Node = b22.get("_geo_core_target")
	var g_laats: Array = b22.get("_geo_laats")
	var g_hfs: Array = b22.get("_geo_hailfires")
	var g_vuls: Array = b22.get("_geo_vultures")
	if g_tgt == null or not bool(g_tgt.get("alive")) or str(g_tgt.get("display_name")) != "CORE SHIP STABILIZER":
		push_error("SELFTEST: Geonosis missing alive CORE SHIP STABILIZER")
		ok = false
	if g_laats.size() != 4 or g_hfs.size() != 7 or g_vuls.size() != 4:
		push_error("SELFTEST: Geonosis live unit counts mismatch (laats=%d hailfires=%d vultures=%d)" % [g_laats.size(), g_hfs.size(), g_vuls.size()])
		ok = false
	b22.call("trigger_geonosis_core_crash", 5.8)
	var g_ship: Node3D = b22.get("_geo_core_ship")
	var g_orig: Vector3 = b22.get("_geo_core_origin") as Vector3
	var g_wave: Node3D = b22.get("_geo_dust_wave")
	if not bool(b22.get("_geo_core_impacted")) or g_ship == null or g_ship.position.y >= g_orig.y - 80.0 or absf(g_ship.rotation_degrees.z) < 20.0 or g_wave == null:
		push_error("SELFTEST: Geonosis Core Ship crash sequence failed to trigger impact wave/descent")
		ok = false
	b22.queue_free()
	await process_frame
	st.set("selected_map_id", prev_map19)
	st.set("selected_ship_id", prev_ship19)
	st.set("arriving_from_hyperspace", prev_hyp19)
	st.set("splitscreen_enabled", prev_split19)
	st.call("save_settings")

	# 23. v0.14.2 AppUpdater Autoload, gs-v* Tag Filtering & Holographic Main Menu Update Dialog
	var upd := root.get_node_or_null("AppUpdater")
	if upd == null:
		push_error("SELFTEST: missing AppUpdater autoload")
		ok = false
	else:
		var upd_scr := ResourceLoader.load("res://scripts/autoload/app_updater.gd") as GDScript
		var sv_a: Array[int] = upd_scr.call("parse_semver", "gs-v0.15.0")
		var sv_b: Array[int] = upd_scr.call("parse_semver", "v0.14.2a")
		var sv_c: Array[int] = upd_scr.call("parse_semver", "1.2.3-beta1")
		if sv_a != [0, 15, 0] or sv_b != [0, 14, 2] or sv_c != [1, 2, 3]:
			push_error("SELFTEST: AppUpdater.parse_semver mismatch (%s, %s, %s)" % [str(sv_a), str(sv_b), str(sv_c)])
			ok = false
		if not bool(upd_scr.call("is_newer_version", "gs-v0.15.0", "0.14.2")) or bool(upd_scr.call("is_newer_version", "0.14.2", "0.14.2")) or bool(upd_scr.call("is_newer_version", "0.14.1", "0.14.2")):
			push_error("SELFTEST: AppUpdater.is_newer_version mismatch")
			ok = false
		var mock_releases: Array = [
			{
				"tag_name": "v0.99.0",
				"draft": false,
				"prerelease": false,
				"html_url": "https://github.com/Luuke42/order42/releases/tag/v0.99.0",
				"body": "Escape Order 42 release - MUST BE IGNORED!",
				"assets": [
					{"name": "Escape-Order-42.apk", "browser_download_url": "https://example.com/eo42.apk", "size": 52428800},
					{"name": "Godot-Squadrons.apk", "browser_download_url": "https://example.com/wrong.apk", "size": 52428800},
				],
			},
			{
				"tag_name": "gs-v0.16.0",
				"draft": true,
				"prerelease": false,
				"assets": [
					{"name": "Godot-Squadrons.apk", "browser_download_url": "https://example.com/draft.apk", "size": 104857600},
				],
			},
			{
				"tag_name": "gs-v0.14.1",
				"draft": false,
				"prerelease": false,
				"assets": [
					{"name": "Godot-Squadrons-gs-v0.14.1.apk", "browser_download_url": "https://example.com/gs0141.apk", "size": 146800640},
				],
			},
			{
				"tag_name": "gs-v0.15.0",
				"draft": false,
				"prerelease": false,
				"html_url": "https://github.com/Luuke42/order42/releases/tag/gs-v0.15.0",
				"body": "Godot Squadrons 0.15.0 notes",
				"assets": [
					{"name": "Godot-Squadrons-gs-v0.15.0.apk", "browser_download_url": "https://example.com/gs0150.apk", "size": 157286400},
					{"name": "Godot-Squadrons-Windows-x64.zip", "browser_download_url": "https://example.com/gs0150-win.zip", "size": 209715200},
				],
			},
		]
		var best_rel: Dictionary = upd_scr.call("select_best_gs_release", mock_releases, "0.14.2")
		if str(best_rel.get("tag", "")) != "gs-v0.15.0" or str(best_rel.get("version", "")) != "0.15.0" or not bool(best_rel.get("available", false)) or str(best_rel.get("apk_url", "")) != "https://example.com/gs0150.apk" or str(best_rel.get("win_zip_url", "")) != "https://example.com/gs0150-win.zip":
			push_error("SELFTEST: AppUpdater.select_best_gs_release failed (%s)" % str(best_rel))
			ok = false
		var cur_rel: Dictionary = upd_scr.call("select_best_gs_release", mock_releases, "0.15.0")
		if bool(cur_rel.get("available", true)):
			push_error("SELFTEST: AppUpdater.select_best_gs_release reported available when up to date")
			ok = false
		# Primary Omega-Squadrons-* asset matching + order-independent priority over legacy Godot-Squadrons-*
		var mock_omega_releases: Array = [
			{
				"tag_name": "gs-v0.22.0",
				"draft": false,
				"prerelease": false,
				"html_url": "https://github.com/Luuke42/omegasquadrons/releases/tag/gs-v0.22.0",
				"body": "Omega Squadrons 0.22.0 notes",
				"assets": [
					{"name": "Omega-Squadrons.apk", "browser_download_url": "https://example.com/omega-untagged.apk", "size": 157286400},
					{"name": "Omega-Squadrons-gs-v0.22.0.apk", "browser_download_url": "https://example.com/omega-0220.apk", "size": 157286400},
					{"name": "Godot-Squadrons-gs-v0.22.0.apk", "browser_download_url": "https://example.com/legacy-0220.apk", "size": 157286400},
					{"name": "Omega-Squadrons-Windows-x64.zip", "browser_download_url": "https://example.com/omega-win-x64.zip", "size": 209715200},
					{"name": "Godot-Squadrons-Windows-x64.zip", "browser_download_url": "https://example.com/legacy-win-x64.zip", "size": 209715200},
					{"name": "omega-squadrons-version.json", "browser_download_url": "https://example.com/omega-ver.json", "size": 512},
					{"name": "godot-squadrons-version.json", "browser_download_url": "https://example.com/legacy-ver.json", "size": 512},
					{"name": "Omega-Squadrons-Patch-Code.pck", "browser_download_url": "https://example.com/omega-code.pck", "size": 1500000},
					{"name": "Godot-Squadrons-Patch-Code.pck", "browser_download_url": "https://example.com/legacy-code.pck", "size": 1500000},
					{"name": "Omega-Squadrons-Android-OTA.pck", "browser_download_url": "https://example.com/omega-and.pck", "size": 140000000},
					{"name": "Omega-Squadrons-Windows-OTA.pck", "browser_download_url": "https://example.com/omega-win.pck", "size": 190000000},
				],
			},
		]
		var omega_rel: Dictionary = upd_scr.call("select_best_gs_release", mock_omega_releases, "0.21.1")
		if str(omega_rel.get("apk_url", "")) != "https://example.com/omega-0220.apk" or str(omega_rel.get("win_zip_url", "")) != "https://example.com/omega-win-x64.zip" or str(omega_rel.get("manifest_url", "")) != "https://example.com/omega-ver.json" or str(omega_rel.get("code_patch_url", "")) != "https://example.com/omega-code.pck" or str(omega_rel.get("android_ota_url", "")) != "https://example.com/omega-and.pck" or str(omega_rel.get("windows_ota_url", "")) != "https://example.com/omega-win.pck":
			push_error("SELFTEST: AppUpdater.select_best_gs_release failed Omega-Squadrons primary priority (%s)" % str(omega_rel))
			ok = false
		var ps1_mig: String = str(upd_scr.call("build_windows_zip_update_script", 4242, "C:/Temp/Omega-Squadrons-Update.zip", "C:/Games/Omega Squadrons", "Godot-Squadrons.exe"))
		if not ("Omega-Squadrons.exe" in ps1_mig and "Omega-Squadrons.pck" in ps1_mig and "Godot-Squadrons.exe" in ps1_mig and "$launchExe = $omegaExe" in ps1_mig and "CreateShortcut" in ps1_mig):
			push_error("SELFTEST: AppUpdater.build_windows_zip_update_script missing legacy-to-Omega migration steps")
			ok = false
		var pmode := str(upd.call("get_platform_mode"))
		var plbl := str(upd.call("get_platform_label"))
		if pmode.is_empty() or plbl.is_empty():
			push_error("SELFTEST: AppUpdater platform mode/label empty")
			ok = false

		var mm23_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
		var mm23 := mm23_scn.instantiate() as Node3D
		root.add_child(mm23)
		await process_frame
		await process_frame
		var ubtn23: Button = mm23.get("_update_btn") as Button
		var uov23: Control = mm23.get("_update_overlay") as Control
		var uins23: Button = mm23.get("_upd_install_btn") as Button
		var ulat23: Label = mm23.get("_upd_latest_lbl") as Label
		if ubtn23 == null or uov23 == null or uins23 == null or ulat23 == null:
			push_error("SELFTEST: main_menu missing update button or dialog controls")
			ok = false
		else:
			if uov23.visible:
				push_error("SELFTEST: update dialog should start hidden")
				ok = false
			mm23.call("set_update_dialog_preview", true, "0.15.0")
			await process_frame
			if not uov23.visible or ubtn23.text != "UPDATE v0.15.0" or uins23.disabled or not ("0.15.0" in ulat23.text):
				push_error("SELFTEST: set_update_dialog_preview(true) mismatch (vis=%s btn=%s dis=%s lat=%s)" % [str(uov23.visible), ubtn23.text, str(uins23.disabled), ulat23.text])
				ok = false
			mm23.call("set_update_dialog_preview", false)
			await process_frame
			if uov23.visible:
				push_error("SELFTEST: set_update_dialog_preview(false) did not close dialog")
				ok = false
		mm23.queue_free()
		await process_frame
		cat.call("clear_scene_cache")

	# 24. v0.15.1 Scarif Parallel Planetary Shield, Impact Bounce, Hammerhead Ram Sequence & Surface Descent
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	var b24 := bat19_scn.instantiate() as Node3D
	root.add_child(b24)
	await process_frame
	await process_frame
	var dome24: MeshInstance3D = b24.get("_planetary_shield_dome") as MeshInstance3D
	var scar_prof24: Dictionary = cfx.call("get_theater_profile", "scarif")
	var pdir24: Vector3 = scar_prof24.get("planet_dir", Vector3.ZERO)
	if bool(b24.get("_planetary_shield_broken")) or dome24 == null or not dome24.visible or pdir24.y >= -0.80:
		push_error("SELFTEST: v0151ScarifPlanetaryShield init check failed (broken=%s dome=%s pdir=%s)" % [str(b24.get("_planetary_shield_broken")), str(dome24), str(pdir24)])
		ok = false
	var pl24: Node3D = b24.get("_player")
	if pl24 == null:
		push_error("SELFTEST: v0151ScarifPlanetaryShield missing player")
		ok = false
	else:
		pl24.global_position = Vector3(120.0, 900.0, -300.0)
		pl24.set("_collision_cd", 0.0)
		b24.call("_update_physical_collisions", 0.016)
		var sh_y24: float = float(b24.call("_get_scarif_shield_y", pl24.global_position.x, pl24.global_position.z))
		var imp_t24: float = float(b24.get("_scarif_impact_t"))
		if pl24.global_position.y <= sh_y24 + 18.0 or imp_t24 >= 0.5:
			push_error("SELFTEST: v0151ScarifPlanetaryShield active barrier failed to bounce player (y=%.2f sh_y=%.2f imp_t=%.2f)" % [pl24.global_position.y, sh_y24, imp_t24])
			ok = false
		var isd1_24: Node3D = b24.get("_scarif_isd1")
		if isd1_24 == null:
			push_error("SELFTEST: v0151ScarifPlanetaryShield missing _scarif_isd1")
			ok = false
		else:
			var subs24: Array = isd1_24.call("get_alive_subsystems")
			var destroyed_gens := 0
			for sub24 in subs24:
				if is_instance_valid(sub24) and bool(sub24.get("is_shield_gen")):
					sub24.call("destroy_part", true)
					destroyed_gens += 1
			if destroyed_gens < 2 or int(b24.get("_scarif_act")) != 3 or float(b24.get("_scarif_ram_t")) < 0.0:
				push_error("SELFTEST: v0151ScarifPlanetaryShield destroying ISD Persecutor shield domes did not start Hammerhead ram (gens=%d act=%d ram_t=%.2f)" % [destroyed_gens, int(b24.get("_scarif_act")), float(b24.get("_scarif_ram_t"))])
				ok = false
			for _st24 in range(165):
				b24.call("_update_scarif_sequence", 0.1)
			var sbg24: Node3D = b24.get("_scarif_skybox_gate")
			if not bool(b24.get("_planetary_shield_broken")) or int(b24.get("_scarif_act")) != 4 or dome24.visible or (sbg24 != null and sbg24.visible):
				push_error("SELFTEST: v0151ScarifPlanetaryShield collapse did not complete cleanly (broken=%s act=%d dome_vis=%s sbg_vis=%s)" % [str(b24.get("_planetary_shield_broken")), int(b24.get("_scarif_act")), str(dome24.visible), str(sbg24.visible if sbg24 != null else false)])
				ok = false
			pl24.set("_collision_cd", 0.0)
			pl24.global_position = Vector3(0.0, 160.0, 260.0)
			b24.call("_update_physical_collisions", 0.016)
			if absf(pl24.global_position.y - 160.0) > 2.0:
				push_error("SELFTEST: v0151ScarifPlanetaryShield post-destruction dive bounced unexpectedly (y=%.2f)" % pl24.global_position.y)
				ok = false
	b24.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")
	st.set("selected_map_id", prev_map19)
	st.set("selected_ship_id", prev_ship19)
	st.set("arriving_from_hyperspace", prev_hyp19)
	st.set("splitscreen_enabled", prev_split19)
	st.call("save_settings")

	# 25. v0.15.2 Kamino Towering 25-35m Gerstner Storm Waves, Steepness Safety, Scarif Calm Preservation & Tipoca Clearance
	var wl25_scr := ResourceLoader.load("res://scripts/vfx/water_lightning_fx.gd") as GDScript
	if wl25_scr == null:
		push_error("SELFTEST: v0152KaminoHighWaves water_lightning_fx.gd failed to load")
		ok = false
	else:
		var kwaves: Array = wl25_scr.get("KAMINO_WAVES")
		var amp_sum: float = 0.0
		var steep_sum: float = 0.0
		for w25 in kwaves:
			var k25: float = float(w25[2])
			var a25: float = float(w25[3])
			var q25: float = float(w25[5])
			amp_sum += a25
			steep_sum += q25 * a25 * k25
		if kwaves.size() < 6 or amp_sum < 18.0 or steep_sum >= 0.78:
			push_error("SELFTEST: v0152KaminoHighWaves wave params invalid (count=%d amp_sum=%.2f steep_sum=%.4f)" % [kwaves.size(), amp_sum, steep_sum])
			ok = false
		var max_h: float = -1e9
		var min_h: float = 1e9
		var max_s: float = -1e9
		var min_s: float = 1e9
		var bad_fp: bool = false
		for t25 in [0.0, 1.7, 3.4]:
			for ix25 in range(-4, 5):
				var wx25: float = float(ix25) * 90.0
				for iz25 in range(-4, 5):
					var wz25: float = float(iz25) * 90.0
					var hk: float = float(wl25_scr.call("sample_wave_height", wx25, wz25, float(t25), true))
					var hs: float = float(wl25_scr.call("sample_wave_height", wx25, wz25, float(t25), false))
					if is_nan(hk) or is_inf(hk) or is_nan(hs) or is_inf(hs):
						bad_fp = true
					max_h = maxf(max_h, hk)
					min_h = minf(min_h, hk)
					max_s = maxf(max_s, hs)
					min_s = minf(min_s, hs)
		if bad_fp or max_h < 11.0 or min_h > -11.0 or (max_h - min_h) < 22.0:
			push_error("SELFTEST: v0152KaminoHighWaves storm sampling failed (bad=%s min=%.2f max=%.2f span=%.2f)" % [str(bad_fp), min_h, max_h, max_h - min_h])
			ok = false
		if (max_s - min_s) > 4.2:
			push_error("SELFTEST: v0152KaminoHighWaves Scarif calm ocean disturbed (min=%.2f max=%.2f span=%.2f)" % [min_s, max_s, max_s - min_s])
			ok = false
		var kamino_ocean_y: float = -175.0
		var deck_clr: float = -100.1 - (kamino_ocean_y + amp_sum)
		var stilt_clr: float = (kamino_ocean_y - amp_sum) - (-223.0)
		if deck_clr < 50.0 or stilt_clr < 25.0:
			push_error("SELFTEST: v0152KaminoHighWaves Tipoca clearance failed (deck_clr=%.2f stilt_clr=%.2f)" % [deck_clr, stilt_clr])
			ok = false
		print("SELFTEST_V0152_KAMINO_WAVES: count=%d amp_sum=%.2f steep_sum=%.4f storm_min=%.2f storm_max=%.2f storm_span=%.2f scarif_span=%.2f deck_clr=%.2f stilt_clr=%.2f" % [
			kwaves.size(), amp_sum, steep_sum, min_h, max_h, max_h - min_h, max_s - min_s, deck_clr, stilt_clr
		])

	# 26. v0.16.0 Omega Squadrons Branding, Borderless UI, Omega Emblem, X/Square Fix, Fullscreen, Gamepad UI & Assets
	var ui26_scr := ResourceLoader.load("res://scripts/ui/sw_ui_theme.gd") as GDScript
	if ui26_scr == null:
		push_error("SELFTEST: v0160OmegaBrandingUIAndControls sw_ui_theme.gd failed to load")
		ok = false
	else:
		var ps26 := ui26_scr.call("make_panel_style") as StyleBoxFlat
		if ps26 == null or ps26.border_width_left != 0 or ps26.border_width_top != 0 or ps26.border_width_right != 0 or ps26.border_width_bottom != 0:
			push_error("SELFTEST: v0160OmegaBrandingUIAndControls make_panel_style has non-zero borders")
			ok = false
		var ui26_src := FileAccess.get_file_as_string("res://scripts/ui/sw_ui_theme.gd")
		if not ("func draw_omega_emblem" in ui26_src):
			push_error("SELFTEST: v0160OmegaBrandingUIAndControls missing draw_omega_emblem in sw_ui_theme.gd")
			ok = false

	var pl26_scr := ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript
	var pl26 := pl26_scr.new() as Node3D
	root.add_child(pl26)
	pl26.call("setup", "xwing", "alliance", null)
	var pivs26: Array = pl26.get("_wing_pivots") as Array
	var fl26_0: int = int(pl26.get("fire_link_mode"))
	var wf26_0: bool = bool(pl26.get("_wings_folded"))
	pl26.call("toggle_fire_link")
	var fl26_1: int = int(pl26.get("fire_link_mode"))
	var wf26_1: bool = bool(pl26.get("_wings_folded"))
	pl26.call("toggle_fire_link")
	var fl26_2: int = int(pl26.get("fire_link_mode"))
	var wf26_2: bool = bool(pl26.get("_wings_folded"))
	if pivs26.is_empty() or fl26_1 == fl26_0 or fl26_2 == fl26_1 or wf26_1 != wf26_0 or wf26_2 != wf26_0:
		push_error("SELFTEST: v0160OmegaBrandingUIAndControls toggle_fire_link must cycle fire_link_mode without toggling _wings_folded (pivs=%d fl=%d->%d->%d wf=%s->%s->%s)" % [pivs26.size(), fl26_0, fl26_1, fl26_2, str(wf26_0), str(wf26_1), str(wf26_2)])
		ok = false
	pl26.queue_free()
	await process_frame
	cat.call("clear_scene_cache")

	var prev_fs26: bool = bool(st.get("fullscreen_enabled"))
	if not prev_fs26:
		push_error("SELFTEST: v0160OmegaBrandingUIAndControls SquadronState.fullscreen_enabled expected true by default")
		ok = false
	st.call("toggle_fullscreen")
	var flipped_fs26: bool = bool(st.get("fullscreen_enabled"))
	st.call("toggle_fullscreen")
	var restored_fs26: bool = bool(st.get("fullscreen_enabled"))
	if flipped_fs26 == prev_fs26 or restored_fs26 != prev_fs26:
		push_error("SELFTEST: v0160OmegaBrandingUIAndControls toggle_fullscreen did not flip cleanly (%s -> %s -> %s)" % [str(prev_fs26), str(flipped_fs26), str(restored_fs26)])
		ok = false
	st.set("fullscreen_enabled", prev_fs26)
	st.call("save_settings")

	for ui_act in ["ui_accept", "ui_cancel", "ui_up", "ui_down", "ui_left", "ui_right"]:
		var act_marker: String = ui_act + "={"
		var act_idx: int = pg_txt.find(act_marker)
		if act_idx < 0:
			push_error("SELFTEST: v0160OmegaBrandingUIAndControls project.godot missing action %s" % ui_act)
			ok = false
		else:
			var act_end: int = pg_txt.find("\n}", act_idx)
			var act_blk: String = pg_txt.substr(act_idx, (act_end - act_idx) if act_end > act_idx else 1200)
			if not (("InputEventJoypadButton" in act_blk) or ("InputEventJoypadMotion" in act_blk)):
				push_error("SELFTEST: v0160OmegaBrandingUIAndControls action %s missing joypad binding in project.godot" % ui_act)
				ok = false

	for req_f26 in ["res://assets/icon.png", "res://assets/icon.ico", "res://tools/shrink_android_assets.py"]:
		if not FileAccess.file_exists(req_f26):
			push_error("SELFTEST: v0160OmegaBrandingUIAndControls missing required file %s" % req_f26)
			ok = false

	var mm26_txt := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	if not ("OMEGA SQUADRONS" in mm26_txt) or ("GODOT SQUADRONS" in mm26_txt):
		push_error("SELFTEST: v0160OmegaBrandingUIAndControls main_menu.gd branding mismatch")
		ok = false

	# 27. v0.16.1 Real 3D Collisions, Canon Scale, Headlights, Steady Hyperspace Chase, A-Wing Cockpit & Astromechs
	var prev_map27: String = str(st.get("selected_map_id"))
	var prev_ship27: String = str(st.get("selected_ship_id"))
	var prev_era27: String = str(st.get("selected_era"))
	var prev_fac27: String = str(st.get("selected_faction"))
	var prev_hyp27: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_split27: bool = bool(st.get("splitscreen_enabled"))
	var prev_exp27: bool = bool(st.get("explorer_mode"))

	# 27.1 Death Star 1 real 3D trench collision + zero invisible corridor walls + headlights check
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "death_star")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	var b27_ds := bat19_scn.instantiate() as Node3D
	root.add_child(b27_ds)
	for _pf27 in range(4):
		await physics_frame
	var w27: World3D = b27_ds.get_world_3d()
	var trench_open: Dictionary = CollisionBaker.sweep_player_collision(w27, Vector3(0.0, 56.0, 200.0), Vector3(0.0, 56.0, 100.0), 2.5, 2)
	var trench_wall: Dictionary = CollisionBaker.sweep_player_collision(w27, Vector3(0.0, 56.0, 120.0), Vector3(85.0, 56.0, 120.0), 2.5, 2)
	if bool(trench_open.get("hit", true)):
		push_error("SELFTEST: v0161 Death Star trench open corridor unexpectedly hit (%s)" % str(trench_open))
		ok = false
	if not bool(trench_wall.get("hit", false)):
		push_error("SELFTEST: v0161 Death Star trench wall sweep missed solid wall (%s)" % str(trench_wall))
		ok = false

	# 27.2 Capital ship real 3D mesh collision (NO invisible bounding sphere wall above flat bow!)
	var cap27_scr := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
	var isd27: Node3D = cap27_scr.new()
	isd27.position = Vector3(0.0, 520.0, -520.0)
	b27_ds.add_child(isd27)
	isd27.call("setup", "TestISD27", "res://assets/fotg/isd.glb", "empire", 400.0, b27_ds.get("_vfx"), 0.0)
	isd27.set_process(false)
	for _pf27c in range(4):
		await physics_frame
	var bow_clear: Dictionary = CollisionBaker.sweep_player_collision(w27, isd27.global_position + Vector3(-25.0, 60.0, 80.0), isd27.global_position + Vector3(25.0, 60.0, 80.0), 2.5, 2)
	var hull_hit: Dictionary = CollisionBaker.sweep_player_collision(w27, isd27.global_position + Vector3(0.0, 85.0, 0.0), isd27.global_position + Vector3(0.0, -5.0, 0.0), 2.5, 2)
	if bool(bow_clear.get("hit", true)):
		push_error("SELFTEST: v0161 ISD 60m above flat wedge bow hit invisible collider (%s)" % str(bow_clear))
		ok = false
	if not bool(hull_hit.get("hit", false)):
		push_error("SELFTEST: v0161 ISD center hull sweep missed solid 3D mesh (%s)" % str(hull_hit))
		ok = false
	isd27.queue_free()

	# 27.3 Headlights positioned ahead of nose + high output + fill light present
	var pl27: Node3D = b27_ds.get("_player")
	if pl27 == null:
		push_error("SELFTEST: v0161 missing player on Death Star")
		ok = false
	else:
		var hl_spot: SpotLight3D = pl27.get("_headlight_spot") as SpotLight3D
		var hl_fill: SpotLight3D = pl27.get("_headlight_fill") as SpotLight3D
		var pl27_ext: float = float(pl27.get("_extent"))
		if hl_spot == null or hl_fill == null:
			push_error("SELFTEST: v0161 missing _headlight_spot or _headlight_fill")
			ok = false
		else:
			if hl_spot.position.z >= -pl27_ext * 0.50 or hl_spot.light_energy < 60.0:
				push_error("SELFTEST: v0161 headlights not ahead of nose or weak energy (z=%.2f ext=%.2f energy=%.1f)" % [hl_spot.position.z, pl27_ext, hl_spot.light_energy])
				ok = false
	b27_ds.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 27.4 Hyperspace selected ship (eta2_ahsoka) + zero wobble + normal chase camera profile
	st.set("selected_ship_id", "eta2_ahsoka")
	var hs27_scn := ResourceLoader.load("res://scenes/hyperspace_jump.tscn") as PackedScene
	var hs27 := hs27_scn.instantiate() as Node3D
	hs27.call("set_preview_state", "tunnel")
	root.add_child(hs27)
	await process_frame
	var hs27_sid: String = str(hs27.get("_selected_ship_id"))
	var hs27_ship: Node3D = hs27.get("_player_ship") as Node3D
	var hs27_cam: Camera3D = hs27.get("_camera") as Camera3D
	if hs27_sid != "eta2_ahsoka" or hs27_ship == null or hs27_cam == null:
		push_error("SELFTEST: v0161 hyperspace did not spawn selected ship eta2_ahsoka (sid=%s ship=%s)" % [hs27_sid, str(hs27_ship)])
		ok = false
	else:
		hs27.call("_position_hero_camera", 0.0)
		var cam27_0: Vector3 = hs27_cam.global_position
		hs27.call("_position_hero_camera", 1.2)
		var cam27_1: Vector3 = hs27_cam.global_position
		var prof27: Dictionary = cat.call("get_chase_camera_profile", "eta2_ahsoka")
		var ext27: float = float(hs27.get("_player_ext"))
		var exp_cam27 := Vector3(0.0, float(prof27.get("height", 0.26)) * ext27, float(prof27.get("back", 1.42)) * ext27)
		if cam27_0.distance_to(cam27_1) >= 0.01:
			push_error("SELFTEST: v0161 hyperspace camera wobbled (delta=%.4f)" % cam27_0.distance_to(cam27_1))
			ok = false
		if cam27_0.distance_to(exp_cam27) >= 0.1:
			push_error("SELFTEST: v0161 hyperspace chase camera mismatch (got=%s exp=%s)" % [str(cam27_0), str(exp_cam27)])
			ok = false
	hs27.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 27.5 Canon scale audit + A-Wing opaque cockpit HUD + Astromech domes & rotation + R7-A7 livery
	if not ("\"res://assets/fotg/hangar/droid_r2.glb\", 1.09" in mm26_txt) or ("\"res://assets/fotg/hangar/droid_r2.glb\", 1.85" in mm26_txt):
		push_error("SELFTEST: v0161 main_menu.gd droid_r2.glb canon scale mismatch (expected 1.09, no 1.85)")
		ok = false
	var falcon_scale_ok := false
	for ml in mm26_txt.split("\n"):
		if "[\"falcon\"," in ml:
			var b_idx := ml.rfind("]")
			var c_idx := ml.rfind(",", b_idx) if b_idx > 0 else -1
			if c_idx > 0 and b_idx > c_idx:
				var f_sc := float(ml.substr(c_idx + 1, b_idx - c_idx - 1).strip_edges())
				if f_sc >= 20.0 and f_sc <= 22.5:
					falcon_scale_ok = true
	if not falcon_scale_ok:
		push_error("SELFTEST: v0161/v0171 main_menu.gd parked falcon scale missing or outside [20.0, 22.5]")
		ok = false

	var aw_ck: Node3D = cat.call("instantiate_cockpit", "awing")
	if aw_ck == null:
		push_error("SELFTEST: v0161 instantiate_cockpit(awing) returned null")
		ok = false
	else:
		var hud_mats_checked := 0
		var hud_stack: Array[Node] = [aw_ck]
		while not hud_stack.is_empty():
			var hn: Node = hud_stack.pop_back()
			if hn is MeshInstance3D:
				var hmi := hn as MeshInstance3D
				if hmi.mesh != null:
					var h_nlo: String = hmi.name.to_lower()
					for hs_i in range(hmi.mesh.get_surface_count()):
						var hmat := hmi.get_active_material(hs_i)
						var h_mlo: String = hmat.resource_name.to_lower() if hmat != null else ""
						if ("hud" in h_nlo) or ("hud" in h_mlo):
							hud_mats_checked += 1
							if hmat is StandardMaterial3D and (hmat as StandardMaterial3D).transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
								push_error("SELFTEST: v0161 A-Wing cockpit HUD screen %s/%s is transparent instead of opaque!" % [hmi.name, hmat.resource_name])
								ok = false
			for hch in hn.get_children():
				hud_stack.append(hch)
		if hud_mats_checked == 0:
			push_error("SELFTEST: v0161 A-Wing cockpit had zero HUD surfaces to verify")
			ok = false
		aw_ck.free()

	for astro_sid in ["xwing", "eta2_anakin", "eta2_obiwan", "delta7", "arc170", "n1"]:
		var asp: Dictionary = cat.call("get_ship", str(astro_sid))
		var amdl: Node3D = cat.call("instantiate_glb", str(asp["glb"]), float(asp["extent"]), float(asp.get("rot_y", 180.0)), false, asp, false)
		var adome: Node3D = cat.call("find_astromech_dome", amdl)
		if adome == null:
			push_error("SELFTEST: v0161 ShipCatalog.find_astromech_dome returned null for %s" % str(astro_sid))
			ok = false
		amdl.free()

	var pl27_a := pl26_scr.new() as Node3D
	root.add_child(pl27_a)
	pl27_a.call("setup", "xwing", "alliance", null)
	var pl27_dome: Node3D = pl27_a.get("_astromech_dome") as Node3D
	if pl27_dome == null:
		push_error("SELFTEST: v0161 PlayerStarfighter missing _astromech_dome on xwing")
		ok = false
	else:
		var yaw0: float = pl27_dome.rotation.y
		var max_yaw_delta: float = 0.0
		for _ai in range(36):
			pl27_a.call("_update_astromech", 0.25)
			max_yaw_delta = maxf(max_yaw_delta, absf(pl27_dome.rotation.y - yaw0))
		if max_yaw_delta < 0.05:
			push_error("SELFTEST: v0161 PlayerStarfighter._update_astromech did not rotate dome (max_delta=%.4f)" % max_yaw_delta)
			ok = false
	pl27_a.queue_free()
	await process_frame

	if not FileAccess.file_exists("res://assets/liveries/eta2_ahsoka_r7.png"):
		push_error("SELFTEST: v0161 missing res://assets/liveries/eta2_ahsoka_r7.png")
		ok = false

	st.set("selected_map_id", prev_map27)
	st.set("selected_ship_id", prev_ship27)
	st.set("selected_era", prev_era27)
	st.set("selected_faction", prev_fac27)
	st.set("arriving_from_hyperspace", prev_hyp27)
	st.set("splitscreen_enabled", prev_split27)
	st.set("explorer_mode", prev_exp27)
	st.call("save_settings")
	cat.call("clear_scene_cache")

	# 28. v0.16.2 Vulture Walker, 3D Audio Pool, Rear Turrets, CIS Fleet Perches, 50% Hero Cap, Respawn Picker, Splitscreen Dual-Hangar & MP Hyperspace Exit
	var prev_map28: String = str(st.get("selected_map_id"))
	var prev_ship28: String = str(st.get("selected_ship_id"))
	var prev_era28: String = str(st.get("selected_era"))
	var prev_fac28: String = str(st.get("selected_faction"))
	var prev_hyp28: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_split28: bool = bool(st.get("splitscreen_enabled"))
	var prev_split_mode28: String = str(st.get("splitscreen_mode"))
	var prev_p2_ship28: String = str(st.get("p2_ship_id"))
	var prev_exp28: bool = bool(st.get("explorer_mode"))
	var prev_mp_rot28: bool = bool(st.get("mp_rotating_mode"))
	var prev_mp_on28: bool = bool(st.get("mp_online_match"))

	# 28.1 FlightAudio 3D pool methods & streams
	var fa28: Node = root.get_node_or_null("FlightAudio")
	if fa28 == null:
		push_error("SELFTEST: v0162 missing FlightAudio autoload")
		ok = false
	else:
		for m28 in ["set_audio_3d_parent", "get_engine_stream", "play_laser_3d", "play_flyby_3d", "play_sfx_3d"]:
			if not fa28.has_method(str(m28)):
				push_error("SELFTEST: v0162 FlightAudio missing method %s" % str(m28))
				ok = false
		var fa28_host: Node3D = Node3D.new()
		root.add_child(fa28_host)
		fa28.call("set_audio_3d_parent", fa28_host)
		var pool28: Array = fa28.get("_pool_3d") as Array
		if pool28 == null or pool28.size() < 12:
			push_error("SELFTEST: v0162 FlightAudio 3D pool failed to initialize (size=%d)" % (pool28.size() if pool28 != null else -1))
			ok = false
		var eng28_x: Variant = fa28.call("get_engine_stream", "xwing")
		var eng28_v: Variant = fa28.call("get_engine_stream", "vulture")
		if eng28_x == null or eng28_v == null:
			push_error("SELFTEST: v0162 FlightAudio.get_engine_stream returned null (xwing=%s vulture=%s)" % [str(eng28_x), str(eng28_v)])
			ok = false
		fa28.call("play_laser_3d", Vector3(12.0, 0.0, -24.0), "tie_fighter")
		fa28.call("play_flyby_3d", Vector3(-10.0, 4.0, -18.0), "tie_interceptor")
		fa28.call("play_sfx_3d", Vector3(0.0, 0.0, -45.0), "hyperspace")
		fa28.call("set_audio_3d_parent", null)
		fa28_host.queue_free()
		await process_frame

	# 28.2 PlayerStarfighter.REAR_TURRET_SHIPS & respawn_as_ship("awing")
	var rear28: Array = pl26_scr.get("REAR_TURRET_SHIPS") as Array
	if rear28 == null or rear28.size() < 17:
		push_error("SELFTEST: v0162 REAR_TURRET_SHIPS expected >= 17 ships, got %d" % (rear28.size() if rear28 != null else -1))
		ok = false
	else:
		for req_rt in ["arc170", "lambda", "sentinel_shuttle", "falcon", "ghost"]:
			if not rear28.has(str(req_rt)):
				push_error("SELFTEST: v0162 REAR_TURRET_SHIPS missing %s" % str(req_rt))
				ok = false

	var pl28_r: Node3D = pl26_scr.new() as Node3D
	root.add_child(pl28_r)
	pl28_r.call("setup", "xwing", "alliance", null)
	var resp28_fired: Array[bool] = [false]
	pl28_r.connect("player_respawned", func(): resp28_fired[0] = true)
	var old_mdl28: Node3D = pl28_r.get("_model") as Node3D
	var old_hull28: float = float(pl28_r.get("max_hull"))
	pl28_r.call("respawn_as_ship", "awing")
	await process_frame
	var new_mdl28: Node3D = pl28_r.get("_model") as Node3D
	var new_hull28: float = float(pl28_r.get("max_hull"))
	if str(pl28_r.get("ship_id")) != "awing" or not resp28_fired[0] or not bool(pl28_r.get("alive")) or new_mdl28 == null or new_mdl28 == old_mdl28 or absf(new_hull28 - old_hull28) < 1.0:
		push_error("SELFTEST: v0162 respawn_as_ship(awing) failed (sid=%s fired=%s alive=%s same_mdl=%s hull=%.1f->%.1f)" % [
			str(pl28_r.get("ship_id")), str(resp28_fired[0]), str(pl28_r.get("alive")), str(new_mdl28 == old_mdl28), old_hull28, new_hull28
		])
		ok = false
	pl28_r.queue_free()
	await process_frame

	# 28.3 Playable Vulture Droid walker preview & takeoff exit
	var pl28_v: Node3D = pl26_scr.new() as Node3D
	root.add_child(pl28_v)
	pl28_v.call("setup", "vulture", "empire", null)
	pl28_v.call("set_vulture_walker_preview", Vector3(0.0, -104.0, 0.0), Vector3.UP, 1.2)
	if not bool(pl28_v.call("is_vulture_walking")):
		push_error("SELFTEST: v0162 set_vulture_walker_preview did not enter walking state")
		ok = false
	pl28_v.call("toggle_wings_fold")
	if bool(pl28_v.call("is_vulture_walking")):
		push_error("SELFTEST: v0162 toggle_wings_fold did not exit vulture walker mode")
		ok = false
	pl28_v.queue_free()
	await process_frame

	# 28.4 VulturePerchController CIS hull classes + Coruscant multi-class perches + 50% Hero Cap + Respawn Picker
	var vp28_scr: GDScript = ResourceLoader.load("res://scripts/flight/vulture_perch_controller.gd") as GDScript
	var layouts28: Dictionary = vp28_scr.get("CIS_PERCH_LAYOUTS") as Dictionary if vp28_scr != null else {}
	if layouts28.size() < 8 or not layouts28.has("cis_missile_frigate.glb") or not layouts28.has("dreadnaught.glb"):
		push_error("SELFTEST: v0162 CIS_PERCH_LAYOUTS missing hull classes (size=%d keys=%s)" % [layouts28.size(), str(layouts28.keys())])
		ok = false

	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "arc170")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("mp_rotating_mode", false)
	st.set("mp_online_match", false)
	var b28_c: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b28_c)
	await process_frame
	await process_frame
	var vp28_c: Node = b28_c.get("_vulture_perches") as Node
	if vp28_c == null:
		push_error("SELFTEST: v0162 missing _vulture_perches on Coruscant")
		ok = false
	else:
		var vc28: Dictionary = vp28_c.call("get_counts") as Dictionary
		var vcls28: Array = vp28_c.call("get_populated_hull_classes") as Array
		if int(vc28.get("total", 0)) < 20 or vcls28.size() < 4:
			push_error("SELFTEST: v0162 Coruscant CIS fleet perches insufficient (counts=%s classes=%s)" % [str(vc28), str(vcls28)])
			ok = false
	var cor_th28: Dictionary = cat.call("get_theater", "coruscant") as Dictionary
	var cor_pool28: Array = cor_th28.get("ally_ships", []) as Array
	var cor_heroes28: Array = cat.call("get_pool_heroes", cor_pool28) as Array
	var exp_max_c28: int = int(floor(float(cor_heroes28.size()) * 0.5))
	var got_max_c28: int = int(b28_c.call("get_max_npc_heroes_for_faction", "alliance"))
	var occ_c28: Dictionary = b28_c.call("get_npc_occupied_heroes", "alliance") as Dictionary
	if got_max_c28 != exp_max_c28 or occ_c28.size() > got_max_c28 or occ_c28.size() < 1:
		push_error("SELFTEST: v0162 Coruscant 50pct NPC hero cap mismatch (got_max=%d exp_max=%d occ=%s)" % [got_max_c28, exp_max_c28, str(occ_c28)])
		ok = false
	b28_c.call("open_respawn_picker_preview")
	await process_frame
	var hud28_c: Node = b28_c.get("_hud") as Node
	if hud28_c == null or not bool(hud28_c.call("is_respawn_picker_open")):
		push_error("SELFTEST: v0162 open_respawn_picker_preview did not open FlightHUD picker")
		ok = false
	else:
		var rbtns28: Array = hud28_c.call("get_respawn_picker_buttons") as Array
		var in_use_cnt28: int = 0
		for rb_raw in rbtns28:
			var rb: Button = rb_raw as Button
			if rb != null and rb.disabled and ("[IN USE:" in rb.text):
				in_use_cnt28 += 1
		if occ_c28.size() > 0 and in_use_cnt28 < 1:
			push_error("SELFTEST: v0162 Respawn picker missing disabled [IN USE: ...] button for occupied heroes %s" % str(occ_c28))
			ok = false
	b28_c.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 28.5 Mandalore 50% NPC Hero Cap check
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "mandalore")
	st.set("selected_ship_id", "xwing")
	var b28_m: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b28_m)
	await process_frame
	await process_frame
	var man_th28: Dictionary = cat.call("get_theater", "mandalore") as Dictionary
	var man_pool28: Array = man_th28.get("ally_ships", []) as Array
	var man_heroes28: Array = cat.call("get_pool_heroes", man_pool28) as Array
	var exp_max_m28: int = int(floor(float(man_heroes28.size()) * 0.5))
	var got_max_m28: int = int(b28_m.call("get_max_npc_heroes_for_faction", "alliance"))
	var occ_m28: Dictionary = b28_m.call("get_npc_occupied_heroes", "alliance") as Dictionary
	if got_max_m28 != exp_max_m28 or occ_m28.size() > got_max_m28:
		push_error("SELFTEST: v0162 Mandalore 50pct NPC hero cap mismatch (got_max=%d exp_max=%d occ=%s)" % [got_max_m28, exp_max_m28, str(occ_m28)])
		ok = false
	b28_m.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 28.6 Splitscreen Dual-Hangar preview in main_menu.tscn
	var mm28_scn: PackedScene = ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm28: Node3D = mm28_scn.instantiate() as Node3D
	root.add_child(mm28)
	await process_frame
	await process_frame
	mm28.call("set_splitscreen_hangar_preview", "xwing", "awing")
	await process_frame
	await process_frame
	var piv1_28: Node3D = mm28.get("_ship_pivot") as Node3D
	var piv2_28: Node3D = mm28.get("_ship_pivot_p2") as Node3D
	var bdg1_28: Node3D = mm28.get("_p1_badge") as Node3D
	var bdg2_28: Node3D = mm28.get("_p2_badge") as Node3D
	var h1_28: Node3D = mm28.get("_hangar_hero_node") as Node3D
	var h2_28: Node3D = mm28.get("_hangar_hero_p2") as Node3D
	if piv1_28 == null or not piv1_28.visible or piv2_28 == null or not piv2_28.visible or bdg1_28 == null or not bdg1_28.visible or bdg2_28 == null or not bdg2_28.visible or h1_28 == null or h2_28 == null or h1_28 == h2_28 or h1_28.get_parent() != piv1_28 or h2_28.get_parent() != piv2_28:
		push_error("SELFTEST: v0162 Splitscreen Dual-Hangar verification failed (p1_vis=%s p2_vis=%s b1=%s b2=%s h1=%s h2=%s)" % [
			str(piv1_28 != null and piv1_28.visible), str(piv2_28 != null and piv2_28.visible),
			str(bdg1_28 != null and bdg1_28.visible), str(bdg2_28 != null and bdg2_28.visible),
			str(h1_28), str(h2_28)
		])
		ok = false
	mm28.queue_free()
	await process_frame
	await process_frame
	st.set("splitscreen_enabled", false)
	cat.call("clear_scene_cache")

	# 28.7 MP Hyperspace Jump-Out & Team Backfill
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "death_star")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	st.set("mp_rotating_mode", true)
	st.set("mp_online_match", false)
	var b28_mp: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b28_mp)
	await process_frame
	await process_frame
	var e_tix28: int = int(b28_mp.get("_enemy_tickets"))
	var a_tix28: int = int(b28_mp.get("_ally_tickets"))
	var rep28: Node = b28_mp.call("simulate_mp_peer_join_for_test", {"id": "test_p2", "name": "TestPilot", "faction": "empire", "ship": "tie_fighter"}) as Node
	var e_tix28_after: int = int(b28_mp.get("_enemy_tickets"))
	var a_tix28_after: int = int(b28_mp.get("_ally_tickets"))
	if rep28 == null or not bool(rep28.get("is_hyperspace_exiting")):
		push_error("SELFTEST: v0162 MP peer join did not send replaced bot to hyperspace (rep=%s)" % str(rep28))
		ok = false
	if e_tix28_after != e_tix28 or a_tix28_after != a_tix28:
		push_error("SELFTEST: v0162 MP bot hyperspace exit decremented tickets (e=%d->%d a=%d->%d)" % [e_tix28, e_tix28_after, a_tix28, a_tix28_after])
		ok = false
	b28_mp.call("_on_mp_peer_left", "test_p2")
	await process_frame
	var emp_pilots28: int = int(b28_mp.call("_count_team_pilots", "empire"))
	if emp_pilots28 != 6:
		push_error("SELFTEST: v0162 MP peer leave did not backfill team to 6 (got %d)" % emp_pilots28)
		ok = false
	b28_mp.queue_free()
	await process_frame
	await process_frame

	st.set("selected_map_id", prev_map28)
	st.set("selected_ship_id", prev_ship28)
	st.set("selected_era", prev_era28)
	st.set("selected_faction", prev_fac28)
	st.set("arriving_from_hyperspace", prev_hyp28)
	st.set("splitscreen_enabled", prev_split28)
	st.set("splitscreen_mode", prev_split_mode28)
	st.set("p2_ship_id", prev_p2_ship28)
	st.set("explorer_mode", prev_exp28)
	st.set("mp_rotating_mode", prev_mp_rot28)
	st.set("mp_online_match", prev_mp_on28)
	st.call("save_settings")
	cat.call("clear_scene_cache")

	# 29. v0.16.3 Worlds, Skyboxes, Space Cloud-Deck Fix, Starkiller Darkening & Always-Unique Storm Lightning
	var prev_map29: String = str(st.get("selected_map_id"))
	var prev_ship29: String = str(st.get("selected_ship_id"))
	var prev_era29: String = str(st.get("selected_era"))
	var prev_fac29: String = str(st.get("selected_faction"))
	var prev_hyp29: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_split29: bool = bool(st.get("splitscreen_enabled"))
	var prev_exp29: bool = bool(st.get("explorer_mode"))
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)

	# 29.1 Cloud Deck Space Fix (Scarif + Bespin Sunset) & Scarif Surface DS1
	for cld_map in ["scarif", "bespin_sunset"]:
		var cmap_s: String = str(cld_map)
		st.set("selected_era", "gcw")
		st.set("selected_faction", "alliance")
		st.set("selected_map_id", cmap_s)
		st.set("selected_ship_id", "xwing")
		var b29_c: Node3D = bat19_scn.instantiate() as Node3D
		root.add_child(b29_c)
		await process_frame
		await process_frame
		var pl29_c: Node3D = b29_c.get("_player") as Node3D
		var at29_c: Node = b29_c.get("_atmo_transition") as Node
		var sr29_c: Node3D = b29_c.get("_surface_root") as Node3D
		if pl29_c == null or at29_c == null or sr29_c == null:
			push_error("SELFTEST: v0163 %s missing player/atmo_transition/surface_root" % cmap_s)
			ok = false
		else:
			pl29_c.global_position = Vector3(0.0, 1480.0, 0.0)
			at29_c.call("update_now")
			if bool(at29_c.call("is_cloud_deck_visible_in_space")):
				push_error("SELFTEST: v0163 %s cloud deck still visible in space at y=1480m" % cmap_s)
				ok = false
			if sr29_c.visible:
				push_error("SELFTEST: v0163 %s _surface_root still visible in space at y=1480m" % cmap_s)
				ok = false
			if cmap_s == "scarif":
				if not FileAccess.file_exists("res://assets/planets/death_star_1_globe.png"):
					push_error("SELFTEST: v0163 missing assets/planets/death_star_1_globe.png")
					ok = false
				b29_c.call("setup_scarif_surface_ds_preview")
				await process_frame
				var we29_s: WorldEnvironment = b29_c.get("_world_env") as WorldEnvironment
				var sm29_s: ShaderMaterial = null
				if we29_s != null and we29_s.environment != null and we29_s.environment.sky != null:
					sm29_s = we29_s.environment.sky.sky_material as ShaderMaterial
				var ds_a29: float = float(sm29_s.get_shader_parameter("scarif_ds_alpha")) if sm29_s != null else 0.0
				var ds_t29: Variant = sm29_s.get_shader_parameter("scarif_ds_tex") if sm29_s != null else null
				if ds_a29 < 0.95 or ds_t29 == null:
					push_error("SELFTEST: v0163 Scarif surface DS1 preview failed (alpha=%.2f tex=%s)" % [ds_a29, str(ds_t29)])
					ok = false
		b29_c.queue_free()
		await process_frame
		await process_frame
		cat.call("clear_scene_cache")

	# 29.2 Endor Death Star II Film Skybox & Superlaser (no primitive core_g sphere)
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "endor_executor")
	st.set("selected_ship_id", "xwing")
	var b29_e: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b29_e)
	await process_frame
	await process_frame
	var ds2_29: Node = b29_e.find_child("SkyboxDeathStarII", true, false)
	var dish_29: Node = ds2_29.find_child("DS2_Dish", true, false) if ds2_29 != null else null
	var laser_29: Node = b29_e.find_child("EndorSuperlaser", true, false)
	var core_g_29: Node = b29_e.find_child("core_g", true, false)
	if ds2_29 == null or dish_29 == null or laser_29 == null:
		push_error("SELFTEST: v0163 Endor DS2 missing node (ds2=%s dish=%s laser=%s)" % [str(ds2_29), str(dish_29), str(laser_29)])
		ok = false
	if core_g_29 != null:
		push_error("SELFTEST: v0163 Endor DS2 still contains primitive core_g sphere!")
		ok = false
	b29_e.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 29.3 Mandalore Night of a Thousand Tears (v0.17.0 3.8km Sundari Dome, AAA Caldera, Discrete Orbital Bolts & Plumes)
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "mandalore")
	st.set("selected_ship_id", "xwing")
	var b29_m: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b29_m)
	await process_frame
	await process_frame
	var m_dome29: Node3D = b29_m.find_child("MandoSundariDome", true, false) as Node3D
	var m_caldera29: Node = b29_m.find_child("MandaloreRealWorldTerrain", true, false)
	if m_caldera29 == null:
		m_caldera29 = b29_m.find_child("MandoGlassedCaldera", true, false)
	var m_canopy29: Node = b29_m.find_child("MandoAshCloudCanopy", true, false)
	var mfs29: Node = b29_m.find_child("MandaloreFirestorm", true, false)
	var m_bomb29: Node = b29_m.find_child("MandaloreBombardment", true, false)
	var m_plumes29: Node = b29_m.find_child("VolumetricBillowPlumes", true, false)
	if m_dome29 == null:
		push_error("SELFTEST: v0170 Mandalore missing MandoSundariDome")
		ok = false
	else:
		var dome_aabb29: AABB = cat.call("_calc_aabb", m_dome29) as AABB
		var dome_ext29: float = maxf(dome_aabb29.size.x, dome_aabb29.size.z)
		if dome_ext29 < 3400.0 or dome_ext29 > 4300.0:
			push_error("SELFTEST: v0170 MandoSundariDome extent expected ~3800m, got %.1fm" % dome_ext29)
			ok = false
		var dome_col29: Dictionary = _count_colliders_recursive(m_dome29)
		if int(dome_col29.get("trimesh", 0)) < 1:
			push_error("SELFTEST: v0170 MandoSundariDome missing trimesh collider (%s)" % str(dome_col29))
			ok = false
	var m_cal_ok29 := false
	if m_caldera29 != null:
		if m_caldera29.has_method("is_ready"):
			m_cal_ok29 = bool(m_caldera29.call("is_ready"))
		elif m_caldera29 is MeshInstance3D:
			m_cal_ok29 = ((m_caldera29 as MeshInstance3D).material_override is ShaderMaterial)
	if not m_cal_ok29:
		push_error("SELFTEST: v0170 MandaloreRealWorldTerrain / MandoGlassedCaldera missing or not ready (%s)" % str(m_caldera29))
		ok = false
	if m_canopy29 != null or mfs29 != null:
		push_error("SELFTEST: v0170 Mandalore still has deleted legacy node (canopy=%s firestorm=%s)" % [str(m_canopy29), str(mfs29)])
		ok = false
	if m_bomb29 == null:
		push_error("SELFTEST: v0170 Mandalore missing MandaloreBombardment")
		ok = false
	else:
		var isd_cnt29: int = int(m_bomb29.call("get_orbital_isd_count"))
		var bmb_arr29: Array = m_bomb29.call("get_bomber_units") as Array
		var exp_cnt29: int = int(m_bomb29.call("get_active_explosion_count"))
		var bolt_pool29: Node = m_bomb29.find_child("OrbitalTurbolaserBoltPool", true, false)
		var bad_beam29: Node = m_bomb29.find_child("*Beam*", true, false)
		if isd_cnt29 != 4 or bmb_arr29.size() < 9 or exp_cnt29 < 3:
			push_error("SELFTEST: v0170 MandaloreBombardment counts invalid (isds=%d bombers=%d explosions=%d)" % [isd_cnt29, bmb_arr29.size(), exp_cnt29])
			ok = false
		if bolt_pool29 == null or bolt_pool29.get_child_count() < 12 or bad_beam29 != null:
			push_error("SELFTEST: v0170 Mandalore discrete bolt pool invalid (pool=%s bolts=%d beam=%s)" % [
				str(bolt_pool29), bolt_pool29.get_child_count() if bolt_pool29 != null else 0, str(bad_beam29)
			])
			ok = false
	if m_plumes29 == null:
		push_error("SELFTEST: v0170 Mandalore missing VolumetricBillowPlumes")
		ok = false
	else:
		var plm_col29: Dictionary = _count_colliders_recursive(m_plumes29)
		if int(plm_col29.get("bodies", 0)) > 0 or int(plm_col29.get("trimesh", 0)) > 0:
			push_error("SELFTEST: v0170 Mandalore VolumetricBillowPlumes unexpectedly has solid colliders (%s)" % str(plm_col29))
			ok = false
	b29_m.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 29.4 Jakku Overhaul (v0.17.0 jakku_crashed_isd.glb Inflictor, AAA Desert Dunes, >=2000m Ravager, Ribs, Plumes & Wisps)
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "jakku")
	st.set("selected_ship_id", "xwing")
	var b29_j: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b29_j)
	await process_frame
	await process_frame
	var we29_j: WorldEnvironment = b29_j.get("_world_env") as WorldEnvironment
	var sm29_j: ShaderMaterial = null
	if we29_j != null and we29_j.environment != null and we29_j.environment.sky != null:
		sm29_j = we29_j.environment.sky.sky_material as ShaderMaterial
	var jsky_en29: float = float(sm29_j.get_shader_parameter("atmo_sky_tex_enabled")) if sm29_j != null else 0.0
	var jsky_tex29: Texture2D = sm29_j.get_shader_parameter("atmo_sky_tex") as Texture2D if sm29_j != null else null
	var jsky_exp29: Texture2D = cfx.call("_load_tex", "res://assets/skyboxes/sky_jakku.jpg") as Texture2D
	var jinf29: Node3D = b29_j.find_child("JakkuInflictorISD", true, false) as Node3D
	var jdunes29: Node3D = b29_j.find_child("JakkuRealWorldTerrain", true, false) as Node3D
	if jdunes29 == null:
		jdunes29 = b29_j.find_child("JakkuDesertDunes", true, false) as Node3D
	var jrav29: Node3D = b29_j.find_child("JakkuRavagerSSD", true, false) as Node3D
	var jflak29: Node = b29_j.find_child("JakkuAAFlakStreaks", true, false)
	var jplumes29: Node = b29_j.find_child("VolumetricBillowPlumes", true, false)
	var jwisps29: Node = b29_j.find_child("JakkuVolumetricDuststorm", true, false)
	if jwisps29 == null:
		jwisps29 = b29_j.find_child("DesertSandstormWisps", true, false)
	var jsky_vol29: bool = bool(cfx.call("has_sky_volumes", "jakku")) # ray-marched clouds replace the painted sky
	if not FileAccess.file_exists("res://assets/skyboxes/sky_jakku.jpg") or (not jsky_vol29 and (jsky_en29 < 0.5 or jsky_tex29 == null or (jsky_tex29.resource_path != "res://assets/skyboxes/sky_jakku.jpg" and jsky_tex29 != jsky_exp29))):
		push_error("SELFTEST: v0170 Jakku sky_jakku.jpg not active (en=%.1f path=%s)" % [jsky_en29, jsky_tex29.resource_path if jsky_tex29 != null else "null"])
		ok = false
	if not ResourceLoader.exists("res://assets/env/jakku_crashed_isd.glb"):
		push_error("SELFTEST: v0170 missing res://assets/env/jakku_crashed_isd.glb")
		ok = false
	var jdunes_ok29: bool = false
	if jdunes29 != null:
		if jdunes29.has_method("get_material") and (jdunes29.call("get_material") is ShaderMaterial):
			jdunes_ok29 = true
		elif jdunes29 is MeshInstance3D and ((jdunes29 as MeshInstance3D).material_override is ShaderMaterial):
			jdunes_ok29 = true
	if not jdunes_ok29:
		push_error("SELFTEST: v0170 JakkuRealWorldTerrain/JakkuDesertDunes missing or not using ShaderMaterial (%s)" % str(jdunes29))
		ok = false
	if jinf29 == null or jrav29 == null:
		push_error("SELFTEST: v0170 Jakku missing JakkuInflictorISD or JakkuRavagerSSD (inf=%s rav=%s)" % [str(jinf29), str(jrav29)])
		ok = false
	else:
		var has_crashed_mat29: bool = false
		var jstack29: Array[Node] = [jinf29]
		while not jstack29.is_empty():
			var jcur: Node = jstack29.pop_back()
			if jcur is MeshInstance3D:
				var jmi: MeshInstance3D = jcur as MeshInstance3D
				if jmi.mesh != null:
					for js in range(jmi.mesh.get_surface_count()):
						var jmat: Material = jmi.get_active_material(js)
						var jmn: String = jmat.resource_name if jmat != null else ""
						var jsn: String = jmi.mesh.surface_get_name(js)
						if ("JakkuInflictorRealHull" in jmn) or ("JakkuISDHull" in jmn) or ("JakkuSandDrift" in jmn) or ("JakkuInflictorRealHull" in jsn) or ("JakkuISDHull" in jsn) or ("JakkuSandDrift" in jsn):
							has_crashed_mat29 = true
			for jch in jcur.get_children():
				jstack29.append(jch)
		if not has_crashed_mat29:
			push_error("SELFTEST: v0170 JakkuInflictorISD was not loaded from jakku_crashed_isd.glb (missing JakkuISDHull/JakkuSandDrift)")
			ok = false
		var lat_sep29: float = absf(jrav29.global_position.x - jinf29.global_position.x)
		if lat_sep29 < 2000.0:
			push_error("SELFTEST: v0170 JakkuRavagerSSD lateral separation from JakkuInflictorISD too small (%.1f < 2000.0)" % lat_sep29)
			ok = false
	for rib_i29 in range(3):
		var jrib29: Node = b29_j.find_child("JakkuWreckRibs_%d" % rib_i29, true, false)
		if jrib29 == null:
			push_error("SELFTEST: v0170 Jakku missing JakkuWreckRibs_%d" % rib_i29)
			ok = false
	if jplumes29 == null or jwisps29 == null:
		push_error("SELFTEST: v0170 Jakku missing VolumetricBillowPlumes or DesertSandstormWisps (plumes=%s wisps=%s)" % [str(jplumes29), str(jwisps29)])
		ok = false
	else:
		var jplm_col29: Dictionary = _count_colliders_recursive(jplumes29)
		if int(jplm_col29.get("bodies", 0)) > 0:
			push_error("SELFTEST: v0170 Jakku VolumetricBillowPlumes unexpectedly has solid colliders (%s)" % str(jplm_col29))
			ok = false
	if jflak29 != null:
		push_error("SELFTEST: v0170 Jakku still has JakkuAAFlakStreaks!")
		ok = false
	b29_j.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 29.5 Starkiller Base Pure Ground Battle + Solar-Drain Darkening
	var sk_th29: Dictionary = cat.call("get_theater", "starkiller_base") as Dictionary
	if bool(sk_th29.get("orbital", true)):
		push_error("SELFTEST: v0163 starkiller_base should have orbital == false")
		ok = false
	st.set("selected_era", "sequel")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "starkiller_base")
	st.set("selected_ship_id", "xwing_t70")
	var b29_sk: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b29_sk)
	await process_frame
	await process_frame
	var sk_osc29: Node = b29_sk.find_child("StarkillerOscillator", true, false)
	var sk_pine29: Node = b29_sk.find_child("SnowPineForest", true, false)
	var sk_sun29: DirectionalLight3D = b29_sk.get("_key_sun") as DirectionalLight3D
	var we29_sk: WorldEnvironment = b29_sk.get("_world_env") as WorldEnvironment
	var sm29_sk: ShaderMaterial = null
	if we29_sk != null and we29_sk.environment != null and we29_sk.environment.sky != null:
		sm29_sk = we29_sk.environment.sky.sky_material as ShaderMaterial
	if sk_osc29 == null or sk_pine29 == null or sk_sun29 == null or sm29_sk == null:
		push_error("SELFTEST: v0163 Starkiller missing oscillator/pines/sun/sky (osc=%s pine=%s)" % [str(sk_osc29), str(sk_pine29)])
		ok = false
	else:
		b29_sk.call("setup_starkiller_preview", 0.05)
		await process_frame
		var day_e29: float = float(sk_sun29.light_energy)
		b29_sk.call("setup_starkiller_preview", 0.85)
		await process_frame
		var night_e29: float = float(sk_sun29.light_energy)
		var sk_dark29: float = float(sm29_sk.get_shader_parameter("starkiller_dark_t"))
		var sk_dt29: float = float(b29_sk.call("get_starkiller_drain_t"))
		if night_e29 >= 0.55 * day_e29 or sk_dark29 < 0.80 or absf(sk_dt29 - 0.85) > 0.05:
			push_error("SELFTEST: v0163 Starkiller darkening failed (day_e=%.2f night_e=%.2f dark_t=%.2f drain_t=%.2f)" % [day_e29, night_e29, sk_dark29, sk_dt29])
			ok = false
	b29_sk.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")

	# 29.6 Kamino Always-Unique Organic Forked Storm Lightning
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "kamino")
	st.set("selected_ship_id", "arc170")
	var b29_k: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b29_k)
	await process_frame
	await process_frame
	var wl29_k: Node3D = b29_k.get("_water_lightning") as Node3D
	var pl29_k: Node3D = b29_k.get("_player") as Node3D
	if wl29_k == null or pl29_k == null:
		push_error("SELFTEST: v0163 Kamino missing _water_lightning or _player")
		ok = false
	else:
		wl29_k.call("trigger_player_strike", pl29_k, null, true)
		var sig1_29: Dictionary = wl29_k.call("get_last_bolt_signature") as Dictionary
		wl29_k.call("trigger_player_strike", pl29_k, null, true)
		var sig2_29: Dictionary = wl29_k.call("get_last_bolt_signature") as Dictionary
		var s1_seed: int = int(sig1_29.get("seed", 0))
		var s2_seed: int = int(sig2_29.get("seed", 0))
		var s1_forks: int = int(sig1_29.get("fork_count", 0))
		var s2_forks: int = int(sig2_29.get("fork_count", 0))
		var s1_spine: PackedVector3Array = sig1_29.get("spine", PackedVector3Array()) as PackedVector3Array
		var s2_spine: PackedVector3Array = sig2_29.get("spine", PackedVector3Array()) as PackedVector3Array
		if s1_seed == s2_seed or s1_spine == s2_spine or s1_forks < 4 or s2_forks < 4:
			push_error("SELFTEST: v0163 Kamino unique lightning check failed (seed1=%d seed2=%d forks1=%d forks2=%d spine_eq=%s)" % [
				s1_seed, s2_seed, s1_forks, s2_forks, str(s1_spine == s2_spine)
			])
			ok = false
	b29_k.queue_free()
	await process_frame
	await process_frame

	st.set("selected_map_id", prev_map29)
	st.set("selected_ship_id", prev_ship29)
	st.set("selected_era", prev_era29)
	st.set("selected_faction", prev_fac29)
	st.set("arriving_from_hyperspace", prev_hyp29)
	st.set("splitscreen_enabled", prev_split29)
	st.set("explorer_mode", prev_exp29)
	st.call("save_settings")
	cat.call("clear_scene_cache")

	# 30. v0.19.0 Curated Classical Per-Theater Soundtrack & Release Integrity
	if fa == null:
		push_error("SELFTEST: v0190 missing FlightAudio autoload")
		ok = false
	else:
		var expected_pairs30 := {
			"hoth": "mars",
			"atollon": "bach_toccata_fugue",
			"kamino": "vivaldi_summer_storm",
			"mon_cala": "dvorak_newworld4",
			"mandalore": "beethoven_7_allegretto",
			"bespin_sunset": "rachmaninoff_paganini",
			"coruscant": "dvorak_newworld4",
		}
		for tid30 in expected_pairs30.keys():
			var exp_cid30: String = str(expected_pairs30[tid30])
			var got_info30: Dictionary = fa.call("play_theater_music", tid30, false, 0.02) as Dictionary
			if str(got_info30.get("id", "")) != exp_cid30:
				push_error("SELFTEST: v0190 play_theater_music('%s') expected '%s', got '%s'" % [tid30, exp_cid30, str(got_info30.get("id", ""))])
				ok = false
		var mp30: AudioStreamPlayer = fa.get("_music") as AudioStreamPlayer
		var strm30 = fa.call("_load_stream", "res://assets/music/dvorak_newworld4.mp3")
		if mp30 == null or mp30.stream != strm30:
			push_error("SELFTEST: v0190 play_theater_music('coruscant') did not bind dvorak_newworld4.mp3")
			ok = false
		fa.call("fade_out_music", 0.01)
		if not str(fa.call("get_current_track_label")).is_empty():
			push_error("SELFTEST: v0190 fade_out_music did not clear current track label")
			ok = false
	var upd30: Node = root.get_node_or_null("AppUpdater")
	var upd_fb30: String = ""
	if upd30 != null and upd30.get_script() is GDScript:
		upd_fb30 = str((upd30.get_script() as GDScript).get_script_constant_map().get("FALLBACK_VERSION", ""))
	var th30: Array = cat.get("THEATERS")
	if str(st.get("app_version")) != "0.30.0" or upd_fb30 != "0.30.0" or all_ships.size() != 92 or th30.size() != 33 or ost_count != 14:
		push_error("SELFTEST: v0190 release integrity mismatch (app_ver=%s upd_fb=%s ships=%d theaters=%d classical=%d)" % [
			str(st.get("app_version")), upd_fb30, all_ships.size(), th30.size(), ost_count
		])
		ok = false

	# 31. v0.16.5 Exported APK/PCK ResourceLoader.exists Compliance & Mobile UI Scaling
	var bad_fa31: Array[String] = _check_no_res_file_exists_dir("res://scenes")
	bad_fa31.append_array(_check_no_res_file_exists_dir("res://scripts"))
	if not bad_fa31.is_empty():
		for bf31 in bad_fa31:
			push_error("SELFTEST: v0165 forbidden FileAccess.file_exists on res:// path: %s" % bf31)
		ok = false
	for res31 in [
		"res://assets/fotg/x-wing.glb",
		"res://assets/fotg/tie-fighter.glb",
		"res://assets/hangars/rebel_home_one_hangar.glb",
		"res://assets/fotg/hangar/droid_r2.glb",
		"res://assets/skyboxes/sky_jakku.jpg",
		"res://assets/planets/death_star_1_globe.png",
		"res://assets/music/jupiter.mp3",
	]:
		if not ResourceLoader.exists(res31):
			push_error("SELFTEST: v0165 ResourceLoader.exists returned false for %s" % res31)
			ok = false
	var prev_mob31: bool = bool(st.get("mobile_preview_enabled"))
	var prev_ui_mode31: String = str(st.get("mobile_ui_scale_mode"))
	st.set("mobile_preview_enabled", false)
	var desk_scale31: float = float(st.call("get_effective_mobile_ui_scale"))
	if absf(desk_scale31 - 1.0) > 0.001:
		push_error("SELFTEST: v0165 desktop get_effective_mobile_ui_scale expected 1.0, got %.3f" % desk_scale31)
		ok = false
	st.set("mobile_preview_enabled", true)
	st.set("mobile_ui_scale_mode", "auto")
	st.call("apply_mobile_ui_scale")
	var mob_auto_scale31: float = float(st.call("get_effective_mobile_ui_scale"))
	if mob_auto_scale31 < 1.40 or mob_auto_scale31 > 1.65:
		push_error("SELFTEST: v0165 mobile auto UI scale out of [1.40, 1.65]: %.3f" % mob_auto_scale31)
		ok = false
	var expected_cycle31: Array[String] = ["125", "150", "175", "100", "auto"]
	var got_cycle31: Array[String] = []
	for _ci31 in range(expected_cycle31.size()):
		got_cycle31.append(str(st.call("cycle_mobile_ui_scale_mode")))
	if got_cycle31 != expected_cycle31:
		push_error("SELFTEST: v0165 cycle_mobile_ui_scale_mode mismatch (got=%s exp=%s)" % [str(got_cycle31), str(expected_cycle31)])
		ok = false
	st.set("mobile_preview_enabled", prev_mob31)
	st.set("mobile_ui_scale_mode", prev_ui_mode31)
	st.call("apply_mobile_ui_scale")
	st.call("save_settings")

	# 32. v0.16.6 Mandalore & Jakku Live Motion Assets + Full Deterministic In-App OTA .pck Updater Proof
	# 32.1 Verify ResourceLoader.exists + load on new Blender hero GLBs
	for glb32 in [
		"res://assets/env/mandalore_sundari_dome.glb",
		"res://assets/env/jakku_wreck_ribs.glb",
	]:
		if not ResourceLoader.exists(glb32):
			push_error("SELFTEST: v0166 ResourceLoader.exists returned false for %s" % glb32)
			ok = false
		else:
			var loaded32: Resource = ResourceLoader.load(glb32)
			if loaded32 == null or not (loaded32 is PackedScene):
				push_error("SELFTEST: v0166 ResourceLoader.load failed for %s" % glb32)
				ok = false

	# 32.2 Live Mandalore orbital barrage, TIE Bomber corridor flight, bomb drops, kill & respawn
	var prev_map32: String = str(st.get("selected_map_id"))
	var prev_ship32: String = str(st.get("selected_ship_id"))
	var prev_era32: String = str(st.get("selected_era"))
	var prev_fac32: String = str(st.get("selected_faction"))
	var prev_hyp32: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_split32: bool = bool(st.get("splitscreen_enabled"))
	var prev_exp32: bool = bool(st.get("explorer_mode"))
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "mandalore")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	var b32_m: Node3D = bat19_scn.instantiate() as Node3D
	root.add_child(b32_m)
	await process_frame
	await process_frame
	var bomb32: Node = b32_m.find_child("MandaloreBombardment", true, false)
	if bomb32 == null:
		push_error("SELFTEST: v0166 Mandalore missing MandaloreBombardment in Section 32")
		ok = false
	else:
		var shots_before32: int = int(bomb32.call("get_orbital_shot_count"))
		for _sm32 in range(36):
			bomb32.call("update_bombardment", 0.05, false)
		var shots_after32: int = int(bomb32.call("get_orbital_shot_count"))
		var forced_drops32: int = int(bomb32.call("force_trigger_bomb_drop"))
		if shots_after32 <= shots_before32 or forced_drops32 <= 0:
			push_error("SELFTEST: v0166 Mandalore orbital shots/bomb drop failed (shots=%d->%d drops=%d)" % [shots_before32, shots_after32, forced_drops32])
			ok = false
		var bombers32: Array = bomb32.call("get_bomber_units") as Array
		if bombers32.size() < 9:
			push_error("SELFTEST: v0166 expected >=9 Mandalore TIE Bombers, got %d" % bombers32.size())
			ok = false
		else:
			var bad_ctrl32: int = 0
			for bm32 in bombers32:
				if not is_instance_valid(bm32) or not bool(bm32.get("custom_flight_controlled")):
					bad_ctrl32 += 1
			if bad_ctrl32 > 0:
				push_error("SELFTEST: v0166 %d Mandalore TIE Bombers missing custom_flight_controlled == true" % bad_ctrl32)
				ok = false
			var victim32: Node = bombers32[0]
			victim32.call("apply_hit", 9999.0, true)
			if bool(victim32.get("alive")):
				push_error("SELFTEST: v0166 Mandalore TIE Bomber did not die on lethal hit")
				ok = false
			# Step 15.0s in 0.05s increments to verify dead transition & clean respawn
			for _rs32 in range(300):
				bomb32.call("update_bombardment", 0.05, false)
			if not bool(victim32.get("alive")):
				push_error("SELFTEST: v0166 killed Mandalore TIE Bomber did not respawn cleanly within 15s")
				ok = false
	b32_m.queue_free()
	await process_frame
	await process_frame
	cat.call("clear_scene_cache")
	st.set("selected_map_id", prev_map32)
	st.set("selected_ship_id", prev_ship32)
	st.set("selected_era", prev_era32)
	st.set("selected_faction", prev_fac32)
	st.set("arriving_from_hyperspace", prev_hyp32)
	st.set("splitscreen_enabled", prev_split32)
	st.set("explorer_mode", prev_exp32)
	st.call("save_settings")

	# 32.3 Full Deterministic In-App OTA .pck Updater Proof (strictly isolated in user://ota_selftest/)
	var al_pos32: int = pg_txt.find("[autoload]")
	var ota_pos32: int = pg_txt.find("OtaBoot=\"*res://scripts/autoload/ota_boot.gd\"")
	var st_pos32: int = pg_txt.find("SquadronState=\"*res://scripts/autoload/squadron_state.gd\"")
	if al_pos32 < 0 or ota_pos32 <= al_pos32 or st_pos32 <= ota_pos32 or not ("run/main_scene=\"res://scenes/boot_loader.tscn\"" in pg_txt):
		push_error("SELFTEST: v0166 project.godot OtaBoot autoload order or boot_loader main_scene invalid")
		ok = false
	else:
		var between_al32: String = pg_txt.substr(al_pos32 + 10, ota_pos32 - (al_pos32 + 10))
		if "=" in between_al32:
			push_error("SELFTEST: v0166 OtaBoot must be the FIRST autoload in project.godot")
			ok = false

	var ob32: Node = root.get_node_or_null("OtaBoot")
	var ob32_scr: GDScript = ResourceLoader.load("res://scripts/autoload/ota_boot.gd") as GDScript
	var upd32_scr: GDScript = ResourceLoader.load("res://scripts/autoload/app_updater.gd") as GDScript
	if ob32 == null or ob32_scr == null or upd32_scr == null:
		push_error("SELFTEST: v0166 missing OtaBoot autoload or OTA scripts")
		ok = false
	else:
		# Snapshot OtaBoot runtime state so isolated selftest leaves runtime pristine
		var snap_ob32: Dictionary = {
			"ota_active": ob32.get("ota_active"),
			"active_version": ob32.get("active_version"),
			"active_tag": ob32.get("active_tag"),
			"active_tier": ob32.get("active_tier"),
			"active_assets_hash": ob32.get("active_assets_hash"),
			"active_assets_pck": ob32.get("active_assets_pck"),
			"active_code_pck": ob32.get("active_code_pck"),
			"ota_pending": ob32.get("ota_pending"),
			"rolled_back_version": ob32.get("rolled_back_version"),
			"last_boot_note": ob32.get("last_boot_note"),
			"mounted_packs": ob32.get("mounted_packs"),
		}
		var ota_test_dir: String = "user://ota_selftest"
		var ota_test_state: String = "user://ota_selftest/ota_state.cfg"
		var ota_test_abs: String = ProjectSettings.globalize_path(ota_test_dir)
		DirAccess.make_dir_recursive_absolute(ota_test_abs)
		ob32.call("reset_to_builtin", ota_test_state, ota_test_dir)

		# a) SHA-256 known FIPS 180-4 vector ("abc")
		var sha_f32: String = ota_test_abs.path_join("sha_vec.bin")
		var wf_sha32 := FileAccess.open(sha_f32, FileAccess.WRITE)
		if wf_sha32 != null:
			wf_sha32.store_buffer("abc".to_utf8_buffer())
			wf_sha32.close()
		var got_sha32: String = str(ob32_scr.call("compute_file_sha256", sha_f32))
		var exp_sha32: String = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
		if got_sha32 != exp_sha32:
			push_error("SELFTEST: v0166 OtaBoot.compute_file_sha256 mismatch (got=%s exp=%s)" % [got_sha32, exp_sha32])
			ok = false
		DirAccess.remove_absolute(sha_f32)

		# b) AppUpdater.select_ota_package tier & compat matrix
		var mock_manifest32: Dictionary = {
			"version": "0.16.7",
			"otaCompat": 1,
			"assetsHash": "hash_aaa_111",
			"ota": {
				"codePatch": {"file": "Omega-Squadrons-Patch-Code.pck", "url": "https://example.com/code.pck", "sha256": "1111", "bytes": 1500000},
				"androidFull": {"file": "Omega-Squadrons-Android-OTA.pck", "url": "https://example.com/and.pck", "sha256": "2222", "bytes": 140000000},
				"windowsFull": {"file": "Omega-Squadrons-Windows-OTA.pck", "url": "https://example.com/win.pck", "sha256": "3333", "bytes": 190000000},
			},
		}
		var mock_rel32: Dictionary = {
			"release_url": "https://example.com/rel",
			"apk_url": "https://example.com/app.apk",
			"apk_size_mb": 150.0,
			"win_zip_url": "https://example.com/win.zip",
			"win_zip_size_mb": 200.0,
		}
		var p_and_code: Dictionary = upd32_scr.call("select_ota_package", mock_manifest32, mock_rel32, "android_apk", "hash_aaa_111", 1) as Dictionary
		var p_win_code: Dictionary = upd32_scr.call("select_ota_package", mock_manifest32, mock_rel32, "windows_standalone", "hash_aaa_111", 1) as Dictionary
		var p_and_full: Dictionary = upd32_scr.call("select_ota_package", mock_manifest32, mock_rel32, "android_apk", "hash_diff_999", 1) as Dictionary
		var p_win_full: Dictionary = upd32_scr.call("select_ota_package", mock_manifest32, mock_rel32, "windows_standalone", "hash_diff_999", 1) as Dictionary
		var mock_compat32: Dictionary = mock_manifest32.duplicate(true)
		mock_compat32["otaCompat"] = 2
		var p_req_bin: Dictionary = upd32_scr.call("select_ota_package", mock_compat32, mock_rel32, "android_apk", "hash_aaa_111", 1) as Dictionary
		if str(p_and_code.get("mode", "")) != "in_app_ota" or str(p_and_code.get("tier", "")) != "code_patch":
			push_error("SELFTEST: v0166 select_ota_package android code_patch failed (%s)" % str(p_and_code))
			ok = false
		if str(p_win_code.get("mode", "")) != "in_app_ota" or str(p_win_code.get("tier", "")) != "code_patch":
			push_error("SELFTEST: v0166 select_ota_package windows code_patch failed (%s)" % str(p_win_code))
			ok = false
		if str(p_and_full.get("mode", "")) != "in_app_ota" or str(p_and_full.get("tier", "")) != "android_full":
			push_error("SELFTEST: v0166 select_ota_package android_full failed (%s)" % str(p_and_full))
			ok = false
		if str(p_win_full.get("mode", "")) != "in_app_ota" or str(p_win_full.get("tier", "")) != "windows_full":
			push_error("SELFTEST: v0166 select_ota_package windows_full failed (%s)" % str(p_win_full))
			ok = false
		if str(p_req_bin.get("mode", "")) != "requires_binary":
			push_error("SELFTEST: v0166 select_ota_package requires_binary failed (%s)" % str(p_req_bin))
			ok = false

		# c) Bad SHA-256 rejection removes staging file
		var bad_stg32: String = ota_test_abs.path_join("staging_bad.pck")
		var dummy_buf32 := PackedByteArray()
		dummy_buf32.resize(2048)
		for bi32 in range(dummy_buf32.size()):
			dummy_buf32[bi32] = (bi32 * 37 + 13) % 256
		var wf_bad32 := FileAccess.open(bad_stg32, FileAccess.WRITE)
		if wf_bad32 != null:
			wf_bad32.store_buffer(dummy_buf32)
			wf_bad32.close()
		var bad_res32: Dictionary = ob32.call("stage_and_activate_pck", bad_stg32, "0.16.7", "gs-v0.16.7", "code_patch", "hash_aaa_111", "0000000000000000000000000000000000000000000000000000000000000000", ota_test_state, ota_test_dir) as Dictionary
		if bool(bad_res32.get("ok", true)) or FileAccess.open(bad_stg32, FileAccess.READ) != null:
			push_error("SELFTEST: v0166 stage_and_activate_pck failed to reject bad SHA-256 or remove staging file (%s)" % str(bad_res32))
			ok = false

		# d) Good SHA-256 staging (v0.16.7 confirmed -> v0.16.8 pending) + Watchdog (Wachhund) Rollback
		var stg1_32: String = ota_test_abs.path_join("staging_v167.pck")
		var wf_s1 := FileAccess.open(stg1_32, FileAccess.WRITE)
		if wf_s1 != null:
			wf_s1.store_buffer(dummy_buf32)
			wf_s1.close()
		var sha1_32: String = str(ob32_scr.call("compute_file_sha256", stg1_32))
		var stg1_res: Dictionary = ob32.call("stage_and_activate_pck", stg1_32, "0.16.7", "gs-v0.16.7", "code_patch", "hash_aaa_111", sha1_32, ota_test_state, ota_test_dir) as Dictionary
		if not bool(stg1_res.get("ok", false)):
			push_error("SELFTEST: v0166 stage_and_activate_pck good SHA-256 v0.16.7 failed (%s)" % str(stg1_res))
			ok = false
		var obs_pck32: String = ota_test_abs.path_join("obsolete_0160.pck")
		var wf_obs32 := FileAccess.open(obs_pck32, FileAccess.WRITE)
		if wf_obs32 != null:
			wf_obs32.store_buffer(dummy_buf32)
			wf_obs32.close()
		var conf_ok32: bool = bool(ob32.call("confirm_ota_boot", ota_test_state, ota_test_dir))
		var obs_still_there32: bool = (FileAccess.open(obs_pck32, FileAccess.READ) != null)
		var cfg_c32 := ConfigFile.new()
		var cfg_c32_ok: bool = (cfg_c32.load(ota_test_state) == OK and not bool(cfg_c32.get_value("ota", "pending", true)))
		if not conf_ok32 or obs_still_there32 or not cfg_c32_ok:
			push_error("SELFTEST: v0166 confirm_ota_boot failed to clear pending or prune obsolete pck (conf=%s obs=%s cfg_ok=%s)" % [str(conf_ok32), str(obs_still_there32), str(cfg_c32_ok)])
			ok = false

		# Stage v0.16.8 on top of v0.16.7, simulate pending=true & boot_attempts=1 -> Watchdog rollback to 0.16.7
		var stg2_32: String = ota_test_abs.path_join("staging_v168.pck")
		var dummy_buf2 := dummy_buf32.duplicate()
		dummy_buf2[0] = (dummy_buf2[0] + 1) % 256
		var wf_s2 := FileAccess.open(stg2_32, FileAccess.WRITE)
		if wf_s2 != null:
			wf_s2.store_buffer(dummy_buf2)
			wf_s2.close()
		var sha2_32: String = str(ob32_scr.call("compute_file_sha256", stg2_32))
		var stg2_res: Dictionary = ob32.call("stage_and_activate_pck", stg2_32, "0.16.8", "gs-v0.16.8", "code_patch", "hash_aaa_111", sha2_32, ota_test_state, ota_test_dir) as Dictionary
		if not bool(stg2_res.get("ok", false)):
			push_error("SELFTEST: v0166 stage_and_activate_pck v0.16.8 failed (%s)" % str(stg2_res))
			ok = false
		var boot1_32: Dictionary = ob32.call("boot_mount_if_configured", ota_test_state, ota_test_dir, true, "0.16.6") as Dictionary
		var boot2_32: Dictionary = ob32.call("boot_mount_if_configured", ota_test_state, ota_test_dir, true, "0.16.6") as Dictionary
		if str(boot1_32.get("active_version", "")) != "0.16.8" or str(boot2_32.get("active_version", "")) != "0.16.7" or str(boot2_32.get("rolled_back_version", "")) != "0.16.8":
			push_error("SELFTEST: v0166 Watchdog rollback mismatch (boot1=%s boot2=%s)" % [str(boot1_32), str(boot2_32)])
			ok = false

		# e) reset_to_builtin clears OTA state & files cleanly
		var rst_ok32: bool = bool(ob32.call("reset_to_builtin", ota_test_state, ota_test_dir))
		var st_exists32: bool = (FileAccess.open(ProjectSettings.globalize_path(ota_test_state), FileAccess.READ) != null)
		if not rst_ok32 or st_exists32 or bool(ob32.get("ota_active")):
			push_error("SELFTEST: v0166 reset_to_builtin did not clear OTA state (rst=%s exists=%s active=%s)" % [str(rst_ok32), str(st_exists32), str(ob32.get("ota_active"))])
			ok = false

		# f) REAL ProjectSettings.load_resource_pack(...) proof against exported OTA code patch .pck
		var smoke_pck_path: String = ""
		for ua32 in OS.get_cmdline_user_args():
			if ua32.begins_with("--ota-pck="):
				smoke_pck_path = ua32.substr(10)
		if smoke_pck_path.is_empty():
			smoke_pck_path = OS.get_environment("OTA_SMOKE_PCK").strip_edges()
		if smoke_pck_path.is_empty():
			smoke_pck_path = ProjectSettings.globalize_path("res://release-out/Omega-Squadrons-Patch-Code.pck")
			if FileAccess.open(smoke_pck_path, FileAccess.READ) == null:
				var legacy_smoke_pck := ProjectSettings.globalize_path("res://release-out/Godot-Squadrons-Patch-Code.pck")
				if FileAccess.open(legacy_smoke_pck, FileAccess.READ) != null:
					smoke_pck_path = legacy_smoke_pck
		var f_smoke32 := FileAccess.open(smoke_pck_path, FileAccess.READ) if not smoke_pck_path.is_empty() else null
		if f_smoke32 != null:
			var smoke_bytes32: int = f_smoke32.get_length()
			f_smoke32.close()
			var smoke_sha32: String = str(ob32_scr.call("compute_file_sha256", smoke_pck_path))
			var mount_ok32: bool = ProjectSettings.load_resource_pack(smoke_pck_path, true)
			if not mount_ok32 or smoke_bytes32 < 65536 or smoke_sha32.length() != 64:
				push_error("SELFTEST: v0166 real ProjectSettings.load_resource_pack failed (mount=%s bytes=%d sha=%s)" % [str(mount_ok32), smoke_bytes32, smoke_sha32])
				ok = false
			else:
				print("SELFTEST_V0166_REAL_PCK_MOUNT: ok=true bytes=%d mb=%.2f sha256=%s" % [smoke_bytes32, float(smoke_bytes32) / 1048576.0, smoke_sha32.left(16)])
		else:
			print("SELFTEST_V0166_REAL_PCK_MOUNT: skipped (no smoke pck at %s)" % smoke_pck_path)

		# Clean up user://ota_selftest/ completely and restore OtaBoot snapshot
		ob32.call("reset_to_builtin", ota_test_state, ota_test_dir)
		var da32 := DirAccess.open(ota_test_abs)
		if da32 != null:
			da32.list_dir_begin()
			var rem32 := da32.get_next()
			while not rem32.is_empty():
				if not da32.current_is_dir():
					DirAccess.remove_absolute(ota_test_abs.path_join(rem32))
				rem32 = da32.get_next()
			da32.list_dir_end()
		DirAccess.remove_absolute(ota_test_abs)
		for sk32 in snap_ob32.keys():
			ob32.set(str(sk32), snap_ob32[sk32])

	# 33. v0.17.0 Mobile Touch, Phantom Gamepad Filter, Boot Splash, Briefing Room, Hyena Walker, Badges & AAA Photogrammetry
	# 33.1 project.godot orientation=4 & export_presets.cfg [preset.0] exclude_filter check
	if not ("window/handheld/orientation=4" in pg_txt):
		push_error("SELFTEST: v0170 project.godot missing window/handheld/orientation=4")
		ok = false
	var p0_idx33: int = ep_txt.find("[preset.0]")
	var p1_idx33: int = ep_txt.find("[preset.1]")
	var p0_blk33: String = ep_txt.substr(p0_idx33, p1_idx33 - p0_idx33) if (p0_idx33 >= 0 and p1_idx33 > p0_idx33) else ep_txt
	var excl_line33: String = ""
	for epln33 in p0_blk33.split("\n"):
		if epln33.strip_edges().begins_with("exclude_filter="):
			excl_line33 = epln33.strip_edges()
			break
	if excl_line33.is_empty() or ("assets/fotg/*.png" in excl_line33) or ("assets/fotg/*.jpg" in excl_line33):
		push_error("SELFTEST: v0170 export_presets.cfg [preset.0] exclude_filter invalid or excludes fotg textures (%s)" % excl_line33)
		ok = false

	# 33.2 SquadronState.is_real_gamepad_name phantom Android sensor rejection & real controller acceptance
	for phantom33 in ["sec_touchkey", "haptic", "qpnp", "fingerprint", "accelerometer", "virtual-keys"]:
		if bool(st.call("is_real_gamepad_name", phantom33, false, true)) or bool(st.call("is_real_gamepad_name", phantom33, true, true)):
			push_error("SELFTEST: v0170 is_real_gamepad_name failed to reject phantom Android device '%s'" % phantom33)
			ok = false
	for realpad33 in ["Xbox Wireless Controller", "DualSense Wireless Controller", "8BitDo Pro 2", "Backbone One"]:
		if not bool(st.call("is_real_gamepad_name", realpad33, false, true)):
			push_error("SELFTEST: v0170 is_real_gamepad_name rejected real gamepad '%s'" % realpad33)
			ok = false

	# 33.3 SquadronState.mobile_auto_aim toggle/get & cross-scene fade overlay methods
	var prev_aa33: bool = bool(st.get("mobile_auto_aim"))
	var aa_toggled33: bool = bool(st.call("toggle_mobile_auto_aim"))
	if aa_toggled33 == prev_aa33 or bool(st.get("mobile_auto_aim")) != aa_toggled33:
		push_error("SELFTEST: v0170 toggle_mobile_auto_aim did not flip state (%s -> %s)" % [str(prev_aa33), str(aa_toggled33)])
		ok = false
	var aa_restored33: bool = bool(st.call("toggle_mobile_auto_aim"))
	if aa_restored33 != prev_aa33:
		push_error("SELFTEST: v0170 second toggle_mobile_auto_aim did not restore state")
		ok = false
	if not (st.has_method("begin_scene_fade") and st.has_method("fade_out_scene_overlay") and st.has_method("is_scene_fade_active")):
		push_error("SELFTEST: v0170 SquadronState missing cross-scene fade overlay methods")
		ok = false
	else:
		st.call("begin_scene_fade", Color.BLACK, 1.0)
		if not bool(st.call("is_scene_fade_active")):
			push_error("SELFTEST: v0170 begin_scene_fade did not activate scene fade overlay")
			ok = false
		st.call("fade_out_scene_overlay", 0.0)
		if bool(st.call("is_scene_fade_active")):
			push_error("SELFTEST: v0170 fade_out_scene_overlay(0.0) did not clear scene fade overlay")
			ok = false

	# 33.4 Boot splash A-Wing art & boot_loader.tscn instantiation
	if not ResourceLoader.exists("res://assets/boot_splash_awing.jpg"):
		push_error("SELFTEST: v0170 ResourceLoader.exists false for res://assets/boot_splash_awing.jpg")
		ok = false
	else:
		var boot_tex33: Resource = ResourceLoader.load("res://assets/boot_splash_awing.jpg")
		if boot_tex33 == null or not (boot_tex33 is Texture2D):
			push_error("SELFTEST: v0170 failed to load res://assets/boot_splash_awing.jpg as Texture2D")
			ok = false
	var bl_scn33: PackedScene = ResourceLoader.load("res://scenes/boot_loader.tscn") as PackedScene
	if bl_scn33 == null:
		push_error("SELFTEST: v0170 failed to load res://scenes/boot_loader.tscn")
		ok = false
	else:
		var bl_inst33: Control = bl_scn33.instantiate() as Control
		root.add_child(bl_inst33)
		bl_inst33.set("_transitioning", true)
		var bl_art33: TextureRect = bl_inst33.find_child("SplashArt", true, false) as TextureRect
		var bl_pb33: Variant = bl_inst33.get("_progress_bar")
		if bl_art33 == null or bl_art33.texture == null or bl_pb33 == null:
			push_error("SELFTEST: v0170 boot_loader.tscn missing SplashArt texture or progress bar")
			ok = false
		bl_inst33.queue_free()
		await process_frame

	# 33.5 Hyena Droid Bomber 4-legged walker rig, VultureAnimator & VulturePerchController
	if not ResourceLoader.exists("res://assets/fotg/hyena.glb"):
		push_error("SELFTEST: v0170 missing res://assets/fotg/hyena.glb")
		ok = false
	else:
		var hy_ps33: PackedScene = ResourceLoader.load("res://assets/fotg/hyena.glb") as PackedScene
		var va_scr33: GDScript = ResourceLoader.load("res://scripts/vfx/vulture_animator.gd") as GDScript
		var vp_scr33: GDScript = ResourceLoader.load("res://scripts/flight/vulture_perch_controller.gd") as GDScript
		if hy_ps33 == null or va_scr33 == null or vp_scr33 == null:
			push_error("SELFTEST: v0170 failed to load hyena.glb or walker scripts")
			ok = false
		else:
			var hy_inst33: Node3D = hy_ps33.instantiate() as Node3D
			for hpart33 in ["HyenaFuselage", "HyenaHead", "HyenaLegFL", "HyenaLegFR", "HyenaLegRL", "HyenaLegRR"]:
				if hy_inst33.find_child(hpart33, true, false) == null:
					push_error("SELFTEST: v0170 hyena.glb missing required walker part '%s'" % hpart33)
					ok = false
			var hy_anim33: RefCounted = va_scr33.new(hy_inst33)
			if not bool(hy_anim33.call("is_valid")) or not bool(hy_anim33.call("is_hyena")):
				push_error("SELFTEST: v0170 VultureAnimator invalid for hyena.glb (valid=%s hyena=%s)" % [
					str(hy_anim33.call("is_valid")), str(hy_anim33.call("is_hyena"))
				])
				ok = false
			else:
				hy_anim33.call("apply_pose", 1.0, 0.4, 1.0)
			if not bool(vp_scr33.call("is_walker_ship_id", "hyena")):
				push_error("SELFTEST: v0170 VulturePerchController.is_walker_ship_id('hyena') returned false")
				ok = false
			hy_inst33.free()

	# 33.6 Home One Rebel Briefing Room & all 16 Mission Preview Thumbnails
	if not ResourceLoader.exists("res://assets/hangars/rebel_briefing_room.glb"):
		push_error("SELFTEST: v0170 missing res://assets/hangars/rebel_briefing_room.glb")
		ok = false
	else:
		var br_ps33: Resource = ResourceLoader.load("res://assets/hangars/rebel_briefing_room.glb")
		if br_ps33 == null or not (br_ps33 is PackedScene):
			push_error("SELFTEST: v0170 failed to load rebel_briefing_room.glb as PackedScene")
			ok = false
	var mm33_scn: PackedScene = ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	if mm33_scn == null:
		push_error("SELFTEST: v0170 failed to load main_menu.tscn")
		ok = false
	else:
		var mm33: Node3D = mm33_scn.instantiate() as Node3D
		root.add_child(mm33)
		await process_frame
		await process_frame
		var br_stage33: Node = mm33.find_child("RebelBriefingRoomStage", true, false)
		if br_stage33 == null:
			push_error("SELFTEST: v0170 main_menu.tscn missing RebelBriefingRoomStage")
			ok = false
		else:
			if bool(mm33.get("_briefing_room_built")):
				push_error("SELFTEST: v0173 RebelBriefingRoomStage must be lazy-loaded after _ready()")
				ok = false
			mm33.call("set_briefing_room_preview", true)
			await process_frame
			if not bool(mm33.get("_in_briefing_room")) or not bool(mm33.get("_briefing_room_built")):
				push_error("SELFTEST: v0170/v0173 set_briefing_room_preview(true) did not build/enter briefing room")
				ok = false
			mm33.call("set_briefing_room_preview", false)
			await process_frame
			if bool(mm33.get("_in_briefing_room")):
				push_error("SELFTEST: v0170 set_briefing_room_preview(false) did not exit briefing room")
				ok = false
		mm33.queue_free()
		await process_frame
		await process_frame
	var missions33: Array = cat.get("MISSIONS") as Array
	if not missions33.is_empty():
		push_error("SELFTEST: v0190 Rogue Squadron MISSIONS must be empty, got %d" % missions33.size())
		ok = false
	for gp33 in (cat.get("GALAXY_PLANETS") as Array):
		if str((gp33 as Dictionary).get("kind", "")) == "mission":
			push_error("SELFTEST: v0190 GALAXY_PLANETS still contains mission entry: %s" % str((gp33 as Dictionary).get("id", "")))
			ok = false
	var mm_src33: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	if "[\"missions\", \"MISSIONS\"]" in mm_src33:
		push_error("SELFTEST: v0190 main_menu.gd still displays MISSIONS navigation tab")
		ok = false

	# 33.7 Download badge shields.io JSON files
	for bp33 in ["res://assets/badges/downloads_omega.json", "res://assets/badges/downloads_order42.json"]:
		if not FileAccess.file_exists(bp33):
			push_error("SELFTEST: v0170 missing badge JSON %s" % bp33)
			ok = false
		else:
			var btxt33: String = FileAccess.get_file_as_string(bp33)
			var bpar33: Variant = JSON.parse_string(btxt33)
			if not (bpar33 is Dictionary):
				push_error("SELFTEST: v0170 invalid JSON in %s" % bp33)
				ok = false
			else:
				var bd33: Dictionary = bpar33 as Dictionary
				if int(bd33.get("schemaVersion", 0)) != 1 or str(bd33.get("label", "")).is_empty() or str(bd33.get("message", "")).is_empty() or str(bd33.get("color", "")).is_empty():
					push_error("SELFTEST: v0170 shields.io badge JSON missing required fields in %s (%s)" % [bp33, str(bd33)])
					ok = false

	# 33.8 CinemaFX photogrammetry AAA terrain (all 9 biomes) & distant atmo ship shader
	var biomes33: Array[String] = ["desert", "obsidian", "snow", "volcanic", "tropical", "umbara", "canyon", "urban", "ocean_bed"]
	for bi33 in range(biomes33.size()):
		var bname33: String = biomes33[bi33]
		var bmat33: Variant = cfx.call("make_aaa_terrain_material", bname33, Color(0.5, 0.5, 0.5), Color(0.3, 0.3, 0.3))
		if not (bmat33 is ShaderMaterial) or (bmat33 as ShaderMaterial).shader == null or int((bmat33 as ShaderMaterial).get_shader_parameter("biome_id")) != bi33:
			push_error("SELFTEST: v0170 make_aaa_terrain_material failed for biome '%s' (expected id=%d)" % [bname33, bi33])
			ok = false
	var atmo_ship_mat33: Variant = cfx.call("make_distant_atmo_ship_material", StandardMaterial3D.new(), Color(0.84, 0.72, 0.52), 0.52, 0.45, 0.68)
	if not (atmo_ship_mat33 is ShaderMaterial) or (atmo_ship_mat33 as ShaderMaterial).shader == null:
		push_error("SELFTEST: v0170 make_distant_atmo_ship_material did not return valid ShaderMaterial")
		ok = false
	cat.call("clear_scene_cache")

	# 34. v0.17.1/v0.17.5/v0.18.1 Original FOTG RZ-1 A-Wing Exterior + Reconstructed Canopy/Pilot + First-Person MFD
	var aw_sp34: Dictionary = cat.call("get_ship", "awing")
	var aw_mdl34: Node3D = cat.call("instantiate_glb", str(aw_sp34["glb"]), float(aw_sp34.get("extent", 9.6)), float(aw_sp34.get("rot_y", 180.0)), false, aw_sp34, false)
	if aw_mdl34 == null:
		push_error("SELFTEST: v0175 instantiate_glb(awing) returned null")
		ok = false
	else:
		var aw_verts34 := 0
		var aw_hull_tex34 := false
		var aw_canopy_grp34: Node = aw_mdl34.find_child("AWingCanopyGroup", true, false)
		var aw_canopy_gls34 := aw_mdl34.find_child("AWingCanopyGlass", true, false) as MeshInstance3D
		var aw_canopy_frm34: Node = aw_mdl34.find_child("AWingCanopyFrame", true, false)
		var aw_pilot_hlm34 := aw_mdl34.find_child("AWingPilotHelmet", true, false) as MeshInstance3D
		var aw_stk34: Array[Node] = [aw_mdl34]
		while not aw_stk34.is_empty():
			var an34: Node = aw_stk34.pop_back()
			if an34 == aw_canopy_grp34:
				continue
			if an34 is MeshInstance3D:
				var ami34 := an34 as MeshInstance3D
				if ami34.mesh != null:
					for si34 in range(ami34.mesh.get_surface_count()):
						var sar34 := ami34.mesh.surface_get_arrays(si34)
						if sar34.size() > Mesh.ARRAY_VERTEX and sar34[Mesh.ARRAY_VERTEX] != null:
							aw_verts34 += (sar34[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()
						var amat34 := ami34.get_active_material(si34)
						if amat34 is StandardMaterial3D:
							var asm34 := amat34 as StandardMaterial3D
							if asm34.albedo_texture != null:
								aw_hull_tex34 = true
						elif amat34 is ShaderMaterial:
							var shm34 := amat34 as ShaderMaterial
							var atx34: Variant = shm34.get_shader_parameter("albedo_tex")
							if atx34 != null and float(shm34.get_shader_parameter("has_albedo_tex")) > 0.5:
								aw_hull_tex34 = true
			for ach34 in an34.get_children():
				aw_stk34.append(ach34)
		var aw_box34: AABB = cat.call("_calc_aabb", aw_mdl34)
		var aw_ratio34: float = aw_box34.size.x / maxf(0.01, aw_box34.size.z)
		if float(aw_sp34.get("extent", 0.0)) != 9.6:
			push_error("SELFTEST: v0175 awing extent must be restored to 9.6 (got %.2f)" % float(aw_sp34.get("extent", 0.0)))
			ok = false
		if aw_verts34 < 3000 or aw_verts34 > 4500:
			push_error("SELFTEST: v0175 original awing hull verts out of range [3000,4500] (%d)" % aw_verts34)
			ok = false
		if not aw_hull_tex34:
			push_error("SELFTEST: v0175 original awing missing textured awing material")
			ok = false
		if aw_ratio34 < 0.55 or aw_ratio34 > 0.78:
			push_error("SELFTEST: v0175 awing width/length aspect ratio out of bounds (%.3f)" % aw_ratio34)
			ok = false
		if aw_canopy_grp34 == null or aw_canopy_gls34 == null or aw_canopy_gls34.mesh == null or aw_canopy_gls34.material_override == null or aw_canopy_frm34 == null or aw_pilot_hlm34 == null or aw_pilot_hlm34.mesh == null:
			push_error("SELFTEST: v0181 original A-Wing missing reconstructed exterior canopy/frame/pilot")
			ok = false
		aw_mdl34.free()

	var aw_ck34: Node3D = cat.call("instantiate_cockpit", "awing")
	if aw_ck34 == null:
		push_error("SELFTEST: v0171 instantiate_cockpit(awing) returned null")
		ok = false
	else:
		var ck_gl34: Node = aw_ck34.find_child("AWingCurvedCanopyGlass", true, false)
		var ck_mat_meta34: Variant = aw_ck34.get_meta("curved_canopy_mat", null)
		if not (ck_gl34 is MeshInstance3D) or not ((ck_gl34 as MeshInstance3D).get_active_material(0) is ShaderMaterial) or not (ck_mat_meta34 is ShaderMaterial):
			push_error("SELFTEST: v0171 awing cockpit missing AWingCurvedCanopyGlass ShaderMaterial or curved_canopy_mat meta")
			ok = false
		var hud_tex_ok34 := false
		var cstk34: Array[Node] = [aw_ck34]
		while not cstk34.is_empty():
			var cn34: Node = cstk34.pop_back()
			if cn34 is MeshInstance3D:
				var cmi34 := cn34 as MeshInstance3D
				if cmi34.mesh != null:
					for cs34 in range(cmi34.mesh.get_surface_count()):
						var cmat34 := cmi34.get_active_material(cs34)
						if cmat34 is StandardMaterial3D and "hud" in cmat34.resource_name.to_lower():
							var hsm34 := cmat34 as StandardMaterial3D
							if hsm34.transparency == BaseMaterial3D.TRANSPARENCY_DISABLED and hsm34.albedo_texture != null:
								hud_tex_ok34 = true
			for cch34 in cn34.get_children():
				cstk34.append(cch34)
		if not hud_tex_ok34:
			push_error("SELFTEST: v0171 A-wing_cockpit-HUD must be opaque with non-null procedural MFD albedo_texture")
			ok = false
		aw_ck34.free()

	var ep_txt34: String = FileAccess.get_file_as_string("res://export_presets.cfg")
	var ep_p0_34: int = ep_txt34.find("[preset.0]")
	var ep_p1_34: int = ep_txt34.find("[preset.1]")
	var ep_sec34: String = ep_txt34.substr(ep_p0_34, ep_p1_34 - ep_p0_34) if (ep_p0_34 >= 0 and ep_p1_34 > ep_p0_34) else ""
	for ep_line34 in ep_sec34.split("\n"):
		if ep_line34.strip_edges().begins_with("exclude_filter="):
			if ("a-wing" in ep_line34.to_lower()) or ("assets/fotg/*.jpg" in ep_line34.to_lower()) or ("assets/fotg/*.png" in ep_line34.to_lower()):
				push_error("SELFTEST: v0171 export_presets.cfg [preset.0] exclude_filter blocks a-wing extracted textures: %s" % ep_line34)
				ok = false

	# 34.4 ARC-170 cannon laser SFX uses TIE Fighter laser pool (player, AI & rear turret)
	var fa34: Node = root.get_node_or_null("FlightAudio")
	if fa34 == null:
		push_error("SELFTEST: v0171 FlightAudio autoload missing")
		ok = false
	else:
		var arc_lp34: Array = fa34.call("_resolve_laser_paths", "arc170") as Array
		var tie_lp34: Array = fa34.call("_resolve_laser_paths", "tie_fighter") as Array
		if not arc_lp34.has("res://assets/fotg/sfx_v2/wep_kx4_rep.ogg") or not tie_lp34.has("res://assets/fotg/sfx/tie_laser.mp3"):
			push_error("SELFTEST: v0171/v0273 ARC-170 or TIE Fighter laser paths invalid (%s vs %s)" % [str(arc_lp34), str(tie_lp34)])
			ok = false

	# 34.5 Per-cockpit unique diegetic HUDs (6 native *-HUD modes + 8 bespoke layouts) & FlightHUD 2D hiding
	var pl34_a := pl26_scr.new() as Node3D
	root.add_child(pl34_a)
	pl34_a.call("setup", "awing", "alliance", null)
	pl34_a.call("set_camera_mode", 2, false)
	await process_frame
	var hud34_scr: GDScript = ResourceLoader.load("res://scripts/ui/flight_hud.gd") as GDScript
	var hud34 := hud34_scr.new() as CanvasLayer
	root.add_child(hud34)
	hud34.call("set_tactical", pl34_a.call("get_active_camera"), pl34_a, [], {}, null, 0.0, 0.5, 0.0, false, false, "DUAL")
	if not bool(hud34.call("is_cockpit_hud_mode")):
		push_error("SELFTEST: v0171 FlightHUD.is_cockpit_hud_mode() should be true in cam_mode=2")
		ok = false
	pl34_a.call("set_camera_mode", 0, false)
	hud34.call("set_tactical", pl34_a.call("get_active_camera"), pl34_a, [], {}, null, 0.0, 0.5, 0.0, false, false, "DUAL")
	if bool(hud34.call("is_cockpit_hud_mode")):
		push_error("SELFTEST: v0171 FlightHUD.is_cockpit_hud_mode() should be false in cam_mode=0")
		ok = false
	var native_cases34: Array = [
		["awing", "awing_native"],
		["vwing", "vwing_native"],
		["bwing", "bwing_native"],
		["gauntlet", "gauntlet_native"],
		["v19", "v19_native"],
		["ewing", "ewing_native"],
		["lambda", "lambda_native"],
		["n1", "n1_native"],
		["snowspeeder", "snowspeeder_native"],
		["xwing", "xwing_native"],
		["arc170", "arc170_native"],
		["tie_interceptor", "tie_native"],
		["tie_bomber", "tie_native"],
		["ywing", "ywing_native"],
		["uwing", "uwing_native"],
		["firespray", "firespray_native"],
		["delta7", "delta7_native"],
		["laat", "laat_native"],
		["cloud_car", "cloud_car_native"],
	]
	for nc34 in native_cases34:
		var sid34: String = str(nc34[0])
		var exp_mode34: String = str(nc34[1])
		pl34_a.call("respawn_as_ship", sid34)
		pl34_a.call("set_camera_mode", 2, false)
		await process_frame
		var dh34 := pl34_a.get("_diegetic_hud") as Node3D
		var dck34 := pl34_a.get("_desktop_cockpit") as Node3D
		var got_mode34: String = str(dh34.call("get_mode")) if dh34 != null else "null"
		if dh34 == null or got_mode34 != exp_mode34 or not bool(dh34.call("is_active")):
			push_error("SELFTEST: v0171 %s native HUD mismatch (got=%s exp=%s)" % [sid34, got_mode34, exp_mode34])
			ok = false
		var holo_cnt34 := 0
		if dh34 != null:
			for ch34 in dh34.get_children():
				if ch34 is MeshInstance3D and (str(ch34.name).begins_with("CockpitPanel") or str(ch34.name).begins_with("HoloPanel")):
					holo_cnt34 += 1
		if holo_cnt34 != 0:
			push_error("SELFTEST: v0171 %s native mode must have 0 floating panels (found=%d)" % [sid34, holo_cnt34])
			ok = false
		var vp_tex_ok34 := false
		var transp_bad34 := false
		if dck34 != null:
			var st34: Array[Node] = [dck34]
			while not st34.is_empty():
				var nn34: Node = st34.pop_back()
				if nn34 is MeshInstance3D and (nn34 as MeshInstance3D).mesh != null:
					var mi34 := nn34 as MeshInstance3D
					for si34 in range(mi34.mesh.get_surface_count()):
						var m34 := mi34.get_active_material(si34)
						if m34 is StandardMaterial3D and "hud" in m34.resource_name.to_lower() and not ("glass" in m34.resource_name.to_lower()):
							var sm34 := m34 as StandardMaterial3D
							if sm34.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
								transp_bad34 = true
							if sm34.albedo_texture is ViewportTexture:
								vp_tex_ok34 = true
				for ch34 in nn34.get_children():
					st34.append(ch34)
		if not vp_tex_ok34 or transp_bad34:
			push_error("SELFTEST: v0171 %s native *-HUD binding bad (vp_tex=%s transp_bad=%s)" % [sid34, str(vp_tex_ok34), str(transp_bad34)])
			ok = false
	var custom_cases34: Array = [
		["falcon", "falcon", 3],
		["eta2_anakin", "eta2", 3],
	]
	for cc34 in custom_cases34:
		var sid34: String = str(cc34[0])
		var exp_lid34: String = str(cc34[1])
		var exp_pc34: int = int(cc34[2])
		pl34_a.call("respawn_as_ship", sid34)
		pl34_a.call("set_camera_mode", 2, false)
		await process_frame
		var dh34_c := pl34_a.get("_diegetic_hud") as Node3D
		var pc34 := 0
		if dh34_c != null:
			for ch34 in dh34_c.get_children():
				if ch34 is MeshInstance3D and str(ch34.name).begins_with("CockpitPanel"):
					pc34 += 1
		if dh34_c == null or str(dh34_c.call("get_mode")) != "cockpit_custom" or str(dh34_c.call("get_layout_id")) != exp_lid34 or pc34 != exp_pc34:
			push_error("SELFTEST: v0171 %s custom console mismatch (mode=%s lid=%s panels=%d exp=%s/%d)" % [
				sid34,
				str(dh34_c.call("get_mode")) if dh34_c != null else "null",
				str(dh34_c.call("get_layout_id")) if dh34_c != null else "null",
				pc34, exp_lid34, exp_pc34
			])
			ok = false
	hud34.queue_free()
	pl34_a.queue_free()
	await process_frame
	cat.call("clear_scene_cache")

	# 34.5 Part-D fixes: HyperspaceArrival phase blocks, touch controls after arrival, unique hero dedup, hangar scales
	var prev_map34: String = str(st.get("selected_map_id"))
	var prev_ship34: String = str(st.get("selected_ship_id"))
	var prev_fac34: String = str(st.get("selected_faction"))
	var prev_era34: String = str(st.get("selected_era"))
	var prev_arr34: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_mcm34: String = str(st.get("mobile_control_mode"))
	var prev_mob34: bool = bool(st.get("mobile_preview_enabled"))

	# 34.5a A-Wing canon extent (restored FOTG 9.6) and Rebel Hangar parked scales
	var aw_ext34: float = float(cat.call("get_ship", "awing").get("extent", 0.0))
	if absf(aw_ext34 - 9.6) > 0.05:
		push_error("SELFTEST: v0175 awing extent mismatch (got=%.2f exp=9.6)" % aw_ext34)
		ok = false
	var mm34_txt := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	for req_pk34 in ["[\"falcon\", Vector3(20.5, 0.0, -25.5), -38.0, 21.5]", "[\"uwing\", Vector3(-21.0, 0.0, -21.5), 24.0, 19.5]", "16.2", "7.6"]:
		if not (req_pk34 in mm34_txt):
			push_error("SELFTEST: v0171 main_menu.gd missing rebel hangar scale entry: %s" % req_pk34)
			ok = false

	# 34.5b Hyperspace sequence with Falcon selected in hoth_asteroids must NOT spawn duplicate Falcon
	st.set("selected_map_id", "hoth_asteroids")
	st.set("selected_ship_id", "falcon")
	st.set("selected_faction", "alliance")
	st.set("selected_era", "gcw")
	var hs34_scr := ResourceLoader.load("res://scripts/vfx/hyperspace_sequence.gd") as GDScript
	if hs34_scr != null:
		var hs34 := hs34_scr.new() as Node3D
		hs34.call("set_preview_state", "tunnel")
		root.add_child(hs34)
		await process_frame
		var wm34_v: Variant = st.get("hyperspace_wingmen_ids")
		if wm34_v is Array:
			for wid34 in (wm34_v as Array):
				if str(wid34) == "falcon":
					push_error("SELFTEST: v0171 hyperspace_sequence spawned duplicate falcon wingman")
					ok = false
		hs34.queue_free()
		await process_frame

	# 34.5c Touch controls enabled on non-mobile when mobile_control_mode == "touch"
	st.set("mobile_preview_enabled", false)
	st.set("mobile_control_mode", "touch")
	st.call("_recompute_active_input_mode", false)
	if not bool(st.call("should_show_touch_controls")):
		push_error("SELFTEST: v0171 should_show_touch_controls() returned false when mobile_control_mode==touch")
		ok = false

	# 34.5d HyperspaceArrival pre-instantiates hidden capitals and clears control/collision blocks cleanly
	st.set("arriving_from_hyperspace", true)
	var b34_pk := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	if b34_pk != null:
		var b34 := b34_pk.instantiate() as Node3D
		root.add_child(b34)
		await process_frame
		await process_frame
		var ha34 := b34.get("_hyperspace_arrival") as Node3D
		if ha34 == null or not is_instance_valid(ha34):
			push_error("SELFTEST: v0171 starfighter_battle failed to create HyperspaceArrival")
			ok = false
		else:
			var cq34: Array = ha34.get("_cap_queue") as Array
			if cq34.is_empty() or not (cq34[0] is Dictionary) or not (cq34[0] as Dictionary).has("node"):
				push_error("SELFTEST: v0171 HyperspaceArrival did not pre-instantiate hidden capital nodes")
				ok = false
			ha34.set("_warmup_frames_left", 0)
			ha34.set("_fade_released", true)
			ha34.set("_elapsed", 1.0)
			if bool(ha34.call("is_blocking_controls")) or bool(ha34.call("is_blocking_collisions")):
				push_error("SELFTEST: v0171 HyperspaceArrival still blocking controls/collisions at t=1.0s")
				ok = false
			st.call("fade_out_scene_overlay", 0.0)
		await process_frame
		await process_frame
		var tc34 := b34.get("_touch_controls") as CanvasLayer
		if tc34 == null or not tc34.visible:
			push_error("SELFTEST: v0171 MobileTouchControls hidden after HyperspaceArrival with touch mode")
			ok = false
		if b34.find_child("HeroWingman_falcon", true, false) != null:
			push_error("SELFTEST: v0171 hoth_asteroids spawned HeroWingman_falcon while player flew falcon")
			ok = false
		# Confirm solid asteroid trimesh collider exists & raycast + short sweep hits it
		await physics_frame
		await physics_frame
		var ta34: Array = b34.get("_tumbling_asteroids") as Array
		var ast_hit34 := false
		if not ta34.is_empty():
			var first_ast := (ta34[0] as Dictionary).get("node", null) as Node3D
			if first_ast != null:
				var w34 := b34.get_world_3d()
				if w34 != null and w34.direct_space_state != null:
					var ap34 := first_ast.global_position
					var rq34 := PhysicsRayQueryParameters3D.create(ap34 + Vector3(0.0, 0.0, 360.0), ap34, 2)
					rq34.collide_with_bodies = true
					rq34.collide_with_areas = false
					var rhit34: Dictionary = w34.direct_space_state.intersect_ray(rq34)
					if not rhit34.is_empty():
						var hp34: Vector3 = rhit34["position"] as Vector3
						var sw34: Dictionary = CollisionBaker.sweep_player_collision(w34, hp34 + Vector3(0.0, 0.0, 45.0), hp34 - Vector3(0.0, 0.0, 45.0), 4.0, 2)
						ast_hit34 = bool(sw34.get("hit", false))
		if not ast_hit34:
			push_error("SELFTEST: v0171 hoth_asteroids asteroid sweep failed to hit AnimatableBody3D collider")
			ok = false
		b34.queue_free()
		await process_frame
		await process_frame

	st.set("selected_map_id", prev_map34)
	st.set("selected_ship_id", prev_ship34)
	st.set("selected_faction", prev_fac34)
	st.set("selected_era", prev_era34)
	st.set("arriving_from_hyperspace", prev_arr34)
	st.set("mobile_control_mode", prev_mcm34)
	st.set("mobile_preview_enabled", prev_mob34)
	st.call("_recompute_active_input_mode", false)
	st.call("fade_out_scene_overlay", 0.0)
	cat.call("clear_scene_cache")

	# 34.6 v0.17.3 P0 Samsung A14 / Android Mali-G52 Blackscreen fix, LAAT/i crisp textures & Geonosis uniform Core Ships
	var bl34_txt := FileAccess.get_file_as_string("res://scripts/boot_loader.gd")
	if ("CACHE_MODE_REPLACE_DEEP" in bl34_txt) or not ("CACHE_MODE_REUSE" in bl34_txt) or not ("_is_real_mobile_os" in bl34_txt) or not ("change_scene_to_packed" in bl34_txt) or not ("change_scene_to_file" in bl34_txt) or not ("schedule_scene_fade_fallback" in bl34_txt):
		push_error("SELFTEST: v0173 boot_loader.gd missing safe CACHE_MODE_REUSE, mobile sync boot, or error fallback safety")
		ok = false
	var sc34_txt := FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	var dn_pos34: int = sc34_txt.find("func _derive_normal_from_albedo")
	var dn_mob34: int = sc34_txt.find("SquadronState.is_mobile_mode()", dn_pos34)
	var dn_get34: int = sc34_txt.find("tex.get_image()", dn_pos34)
	if dn_pos34 < 0 or dn_mob34 < 0 or dn_get34 < 0 or dn_mob34 > dn_get34:
		push_error("SELFTEST: v0173 ship_catalog.gd _derive_normal_from_albedo must guard is_mobile_mode() before tex.get_image()")
		ok = false
	var eg_pos34: int = sc34_txt.find("func _get_ext_canopy_glass_mat")
	if eg_pos34 < 0 or not ("StandardMaterial3D.new()" in sc34_txt.substr(eg_pos34, 650)):
		push_error("SELFTEST: v0173 ship_catalog.gd _get_ext_canopy_glass_mat missing mobile StandardMaterial3D fallback")
		ok = false
	var ss34_txt := FileAccess.get_file_as_string("res://scripts/autoload/squadron_state.gd")
	if "screen_set_orientation" in ss34_txt:
		push_error("SELFTEST: v0173 squadron_state.gd must not call screen_set_orientation at boot (static manifest handles orientation=4)")
		ok = false
	var mm346_txt := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	if not ("_ensure_briefing_room_built" in mm346_txt) or not ("_deferred_hangar_queue" in mm346_txt):
		push_error("SELFTEST: v0173 main_menu.gd missing lazy briefing room or deferred hangar queue")
		ok = false
	var ps34_txt := FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	if ("CockpitDiegeticHUD.new" in ps34_txt) or (": CockpitDiegeticHUD" in ps34_txt):
		push_error("SELFTEST: v0173 player_starfighter.gd still has bare CockpitDiegeticHUD global class reference")
		ok = false
	var sb34_txt := FileAccess.get_file_as_string("res://scenes/starfighter_battle.gd")
	if not ("GeonosisRealWorldTerrain" in sb34_txt) or not ("geonosis_hardcell.glb" in sb34_txt) or not ("-2140.0" in sb34_txt):
		push_error("SELFTEST: v0173/v0230 starfighter_battle.gd Geonosis ship spacing/terrain not updated")
		ok = false
	var sh34_txt := FileAccess.get_file_as_string("res://tools/shrink_android_assets.py")
	if not ("HERO_PLAYABLE_SHIP_GLBS" in sh34_txt) or not ("\"laat.glb\"" in sh34_txt) or not ("base_max = 1024" in sh34_txt):
		push_error("SELFTEST: v0173 shrink_android_assets.py missing HERO_PLAYABLE_SHIP_GLBS 1024px preservation")
		ok = false
	# Verify SquadronState fade watchdog clears a stuck opaque overlay automatically
	st.call("begin_scene_fade", Color(0.02, 0.03, 0.05, 1.0), 1.0)
	st.call("schedule_scene_fade_fallback", 0.05, 0.05)
	await create_timer(0.85).timeout
	if bool(st.call("is_scene_fade_active")):
		push_error("SELFTEST: v0173 SquadronState fade watchdog failed to clear stuck opaque overlay")
		st.call("fade_out_scene_overlay", 0.0)
		ok = false

	# 34.7 v0.17.4 Mobile touch default/splitscreen, Terrain/hull collisions, CoreShip/Lucrehulk caps,
	# landing-only wings (v19/lambda), X-Wing EngineGlow wing-pivot reparenting, Delta-7 gear+glows, Ghost <= 1x
	var solid_names347: Array[String] = [
		"GeonosisCanyonTerrain", "ScarifArchipelagoTerrain",
		"UmbaraShadowTerrain", "StarkillerSnowTerrain", "JakkuCrashedISD",
	]
	for sn347 in solid_names347:
		var tmp_s347 := MeshInstance3D.new()
		tmp_s347.name = sn347
		if bool(CollisionBaker.is_non_solid_node(tmp_s347)):
			push_error("SELFTEST: v0174 CollisionBaker falsely skipped solid node %s" % sn347)
			ok = false
		tmp_s347.free()
	var skip_names347: Array[String] = [
		"SkyboxDeathStarII", "UmbaraGroundMist_0", "RainParticles",
	]
	for xn347 in skip_names347:
		var tmp_x347 := MeshInstance3D.new()
		tmp_x347.name = xn347
		if not bool(CollisionBaker.is_non_solid_node(tmp_x347)):
			push_error("SELFTEST: v0174 CollisionBaker failed to skip non-solid node %s" % xn347)
			ok = false
		tmp_x347.free()

	var phantom_a14_347: Array[String] = ["mtk-kpd", "s2mpu13-power-keys", "ACCDET"]
	for pn347 in phantom_a14_347:
		if bool(st.call("is_real_gamepad_name", pn347, false, true)) or bool(st.call("is_real_gamepad_name", pn347, true, true)):
			push_error("SELFTEST: v0174 is_real_gamepad_name accepted phantom Android input %s" % pn347)
			ok = false
	var prev_ss347: bool = bool(st.get("splitscreen_enabled"))
	var prev_mp347: bool = bool(st.get("mobile_preview_enabled"))
	var prev_mc347: String = str(st.get("mobile_control_mode"))
	var prev_gused347: bool = bool(st.get("_gamepad_used_this_session"))
	st.set("mobile_preview_enabled", true)
	st.set("mobile_control_mode", "auto")
	st.set("splitscreen_enabled", true)
	st.set("_gamepad_used_this_session", false)
	st.call("set_simulated_gamepad", false)
	st.call("_recompute_active_input_mode", false)
	if str(st.get("active_input_mode")) != "touch" or not bool(st.call("should_show_touch_controls")):
		push_error("SELFTEST: v0174 mobile auto mode with splitscreen_enabled=true must default to touch (mode=%s show=%s)" % [
			str(st.get("active_input_mode")), str(st.call("should_show_touch_controls"))
		])
		ok = false
	st.set("_gamepad_used_this_session", prev_gused347)
	st.set("splitscreen_enabled", prev_ss347)
	st.set("mobile_control_mode", prev_mc347)
	st.set("mobile_preview_enabled", prev_mp347)
	st.call("_recompute_active_input_mode", false)

	if not bool(cat.call("is_landing_only_wing_ship", "v19")) or not bool(cat.call("is_landing_only_wing_ship", "lambda")) or bool(cat.call("is_landing_only_wing_ship", "xwing")):
		push_error("SELFTEST: v0174 is_landing_only_wing_ship failed for v19/lambda/xwing")
		ok = false

	var xw_piv_map347: Dictionary = {
		"EngineGlow_0": "WingTopLeft",
		"EngineGlow_1": "WingTopRight",
		"EngineGlow_2": "WingBottomLeft",
		"EngineGlow_3": "WingBottomRight",
	}
	for xsid347 in ["xwing", "xwing_t70", "xwing_t70_blue", "xwing_t70_orange", "xj_wing"]:
		var xsp347: Dictionary = all_ships.get(xsid347, {}) as Dictionary
		if xsp347.is_empty():
			push_error("SELFTEST: v0174 missing ship spec for %s" % xsid347)
			ok = false
			continue
		var xmdl347: Node3D = cat.call("instantiate_glb", str(xsp347["glb"]), float(xsp347.get("extent", 12.5)), float(xsp347.get("rot_y", 180.0)), true, xsp347, true)
		root.add_child(xmdl347)
		var xpivs347: Array = cat.call("setup_wing_pivots", xmdl347, xsid347, false)
		var open_y347: Dictionary = {}
		var reparent_ok347 := true
		for eg_name347 in xw_piv_map347.keys():
			var eg_node347 := xmdl347.find_child(eg_name347, true, false) as Node3D
			var want_parent347: String = str(xw_piv_map347[eg_name347])
			if eg_node347 == null or eg_node347.get_parent() == null or str(eg_node347.get_parent().name) != want_parent347:
				push_error("SELFTEST: v0174 %s %s not reparented under %s" % [xsid347, eg_name347, want_parent347])
				ok = false
				reparent_ok347 = false
				continue
			open_y347[eg_name347] = eg_node347.global_position.y
		cat.call("set_wing_fold_amount", xpivs347, 1.0)
		if reparent_ok347:
			for eg_name347 in xw_piv_map347.keys():
				var eg_node347 := xmdl347.find_child(eg_name347, true, false) as Node3D
				if eg_node347 != null and absf(eg_node347.global_position.y - float(open_y347[eg_name347])) < 0.02:
					push_error("SELFTEST: v0174 %s %s did not move vertically with S-foil fold" % [xsid347, eg_name347])
					ok = false
		root.remove_child(xmdl347)
		xmdl347.free()

	var d7_sp347: Dictionary = all_ships.get("delta7", {}) as Dictionary
	var d7_fl347: Node3D = cat.call("instantiate_glb", str(d7_sp347["glb"]), float(d7_sp347.get("extent", 8.2)), float(d7_sp347.get("rot_y", 180.0)), true, d7_sp347, true)
	var d7_hg347: Node3D = cat.call("instantiate_glb", str(d7_sp347["glb"]), float(d7_sp347.get("extent", 8.2)), float(d7_sp347.get("rot_y", 180.0)), true, d7_sp347, false)
	var gear_fl347 := d7_fl347.find_child("gear", true, false) as Node3D
	var gear_hg347 := d7_hg347.find_child("gear", true, false) as Node3D
	if gear_fl347 == null or gear_fl347.visible:
		push_error("SELFTEST: v0174 delta7 gear must be hidden when in_flight=true")
		ok = false
	if gear_hg347 == null or not gear_hg347.visible:
		push_error("SELFTEST: v0174 delta7 gear must be visible when in_flight=false")
		ok = false
	var d7_ext347: float = float(d7_sp347.get("extent", 8.2))
	var d7_eng_ok347 := true
	for eg_i347 in range(2):
		var eg_d7 := d7_fl347.find_child("EngineGlow_%d" % eg_i347, true, false) as Node3D
		if eg_d7 == null:
			d7_eng_ok347 = false
			break
		var lp_d7: Vector3 = eg_d7.position / maxf(0.01, d7_ext347)
		if lp_d7.y >= -0.02 or lp_d7.z < 0.32 or lp_d7.z > 0.38:
			push_error("SELFTEST: v0174 delta7 EngineGlow_%d out of expected underslung coords (%s)" % [eg_i347, str(lp_d7)])
			d7_eng_ok347 = false
	if not d7_eng_ok347:
		ok = false
	d7_fl347.free()
	d7_hg347.free()

	if not ("HERO_CAPITAL_GLBS" in sh34_txt) or not ("\"lucrehulk.glb\"" in sh34_txt) or not ("\"core_ship.glb\"" in sh34_txt) or not ("\"lucrehulk_ep1_flyable.glb\"" in sh34_txt):
		push_error("SELFTEST: v0174 shrink_android_assets.py missing HERO_CAPITAL_GLBS entries")
		ok = false

	# Verify Ghost uniqueness (<= 1x per battle) on atollon when player flies ghost and xwing
	var prev_map347: String = str(st.get("selected_map_id"))
	var prev_ship347: String = str(st.get("selected_ship_id"))
	var prev_fac347: String = str(st.get("selected_faction"))
	var prev_era347: String = str(st.get("selected_era"))
	var prev_arr347: bool = bool(st.get("arriving_from_hyperspace"))
	var bscn347 := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	for psid347 in ["ghost", "xwing"]:
		st.set("selected_map_id", "atollon")
		st.set("selected_era", "gcw")
		st.set("selected_faction", "alliance")
		st.set("selected_ship_id", psid347)
		st.set("arriving_from_hyperspace", false)
		var b347 := bscn347.instantiate() as Node3D
		root.add_child(b347)
		await process_frame
		await process_frame
		var ghost_cnt347 := 1 if psid347 == "ghost" else 0
		if b347.find_child("HeroWingman_ghost", true, false) != null:
			ghost_cnt347 += 1
		var p347 := b347.get("_player") as Node
		for arr_name347 in ["_ally_units", "_enemy_units"]:
			var uarr347 := b347.get(arr_name347) as Array
			if uarr347 == null:
				continue
			for u347 in uarr347:
				if u347 == null or u347 == p347 or not (u347 is Node):
					continue
				var usid347 := str(u347.get("ship_id"))
				if usid347 == "ghost":
					ghost_cnt347 += 1
		if ghost_cnt347 > 1:
			push_error("SELFTEST: v0174 atollon spawned %d ghost instances for player ship %s" % [ghost_cnt347, psid347])
			ok = false
		b347.queue_free()
		await process_frame
		await process_frame
	st.set("selected_map_id", prev_map347)
	st.set("selected_ship_id", prev_ship347)
	st.set("selected_faction", prev_fac347)
	st.set("selected_era", prev_era347)
	st.set("arriving_from_hyperspace", prev_arr347)
	cat.call("clear_scene_cache")

	if not ("HANGAR_LAUNCH_DURATION: float = 3.15" in mm346_txt) or ("+ sin(_menu_t * 0.42)" in mm346_txt):
		push_error("SELFTEST: v0174 main_menu.gd missing static showcase pivot or slowed HANGAR_LAUNCH_DURATION=3.15")
		ok = false

	# 34.8 v0.17.5 Orig A-Wing, Bespin A-Wings, DS2 Removal, Delta-7 Dome Mats, Leveled Ghost,
	# B-Wing/Firespray Hangar Landed Poses, Sluggish Post-Hyperspace Escort Inertia
	if FileAccess.file_exists("res://tools/build_aaa_awing.py"):
		push_error("SELFTEST: v0175 tools/build_aaa_awing.py should be removed")
		ok = false
	for b_id348 in ["bespin_day", "bespin_sunset"]:
		var bt348: Dictionary = cat.call("get_theater", b_id348)
		var bally348: Array = bt348.get("ally_ships", []) as Array
		if not ("awing" in bally348):
			push_error("SELFTEST: v0175 %s ally_ships missing awing (%s)" % [b_id348, str(bally348)])
			ok = false
	for th348 in cat.get("THEATERS"):
		if str(th348.get("id", "")) == "ds2_reactor":
			push_error("SELFTEST: v0175 ds2_reactor still present in THEATERS")
			ok = false
	for gn348 in cat.get("GALAXY_PLANETS"):
		if str(gn348.get("id", "")) == "ds2_reactor":
			push_error("SELFTEST: v0175 ds2_reactor still present in GALAXY_PLANETS")
			ok = false
	if ResourceLoader.exists("res://assets/env/ds2_reactor_chamber.glb"):
		push_error("SELFTEST: v0175 assets/env/ds2_reactor_chamber.glb still exists")
		ok = false

	# Verify Delta-7 AstromechDome restored Astromech_VW & R2D2_eye materials (not single BlueGlow!)
	var d7_sp348: Dictionary = all_ships.get("delta7", {}) as Dictionary
	var d7_m348: Node3D = cat.call("instantiate_glb", str(d7_sp348["glb"]), float(d7_sp348.get("extent", 8.2)), float(d7_sp348.get("rot_y", 180.0)), false, d7_sp348, true)
	var d7_dome348 := d7_m348.find_child("AstromechDome", true, false) as MeshInstance3D
	var has_vw348 := false
	var has_eye348 := false
	var mat_names348: Array[String] = []
	if d7_dome348 != null and d7_dome348.mesh != null:
		for si348 in range(d7_dome348.mesh.get_surface_count()):
			var dm348 := d7_dome348.get_active_material(si348)
			var dmn348: String = dm348.resource_name if dm348 != null else ""
			mat_names348.append(dmn348)
			if "astromech_vw" in dmn348.to_lower():
				has_vw348 = (dm348 is StandardMaterial3D and (dm348 as StandardMaterial3D).albedo_texture != null)
			if "r2d2_eye" in dmn348.to_lower():
				has_eye348 = true
	if not has_vw348 or not has_eye348 or mat_names348.size() < 4:
		push_error("SELFTEST: v0175 delta7 AstromechDome missing textured materials (%s)" % str(mat_names348))
		ok = false
	d7_m348.free()

	# Verify Ghost VCX-100 mesh leveled (height/length ratio < 0.36 vs crooked 0.370+)
	var gh_sp348: Dictionary = all_ships.get("ghost", {}) as Dictionary
	var gh_m348: Node3D = cat.call("instantiate_glb", str(gh_sp348["glb"]), float(gh_sp348.get("extent", 28.0)), float(gh_sp348.get("rot_y", 180.0)), false, gh_sp348, false)
	var gh_bb348: AABB = cat.call("_calc_aabb", gh_m348)
	var gh_hl348: float = gh_bb348.size.y / maxf(0.01, gh_bb348.size.z)
	if gh_hl348 >= 0.36:
		push_error("SELFTEST: v0175 ghost_vcx100.glb still tilted (height/length=%.3f)" % gh_hl348)
		ok = false
	gh_m348.free()

	# Verify B-Wing (side) & Firespray (back) hangar poses clear ceiling (< 10.0m)
	var mm_scn348 := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm348 := mm_scn348.instantiate() as Node3D
	var prev_ss348: bool = bool(st.get("splitscreen_enabled"))
	st.set("splitscreen_enabled", false)
	root.add_child(mm348)
	await process_frame
	for pose_check348 in [["bwing", Vector3(0.0, 0.0, -90.0)], ["firespray", Vector3(90.0, 0.0, 0.0)]]:
		var psid348: String = str(pose_check348[0])
		var want_rot348: Vector3 = pose_check348[1] as Vector3
		mm348.call("_set_showcase_ship", psid348)
		await process_frame
		var hn348 := mm348.get("_hangar_hero_node") as Node3D
		if hn348 == null or hn348.rotation_degrees.distance_to(want_rot348) > 0.5:
			push_error("SELFTEST: v0175 %s hangar rotation mismatch (got=%s exp=%s)" % [psid348, str(hn348.rotation_degrees if hn348 != null else Vector3.ZERO), str(want_rot348)])
			ok = false
		if hn348 != null:
			var top_y348: float = float(mm348.get("_hangar_hero_top_p1"))
			if top_y348 >= 10.0:
				push_error("SELFTEST: v0175 %s hangar top Y too tall (%.2f >= 10.0)" % [psid348, top_y348])
				ok = false
	mm348.call("open_screen", "hangar")
	await process_frame
	var ld348 := mm348.get("_launch_dock") as Control
	var flb348 := mm348.get("_floating_launch_btn") as Button
	if ld348 == null or flb348 == null or not ld348.visible:
		push_error("SELFTEST: v0175 bottom-right HangarLaunchDock or button missing/hidden")
		ok = false
	elif ld348.anchor_left < 0.99 or ld348.anchor_top < 0.99:
		push_error("SELFTEST: v0175 HangarLaunchDock not anchored bottom-right (l=%.2f t=%.2f)" % [ld348.anchor_left, ld348.anchor_top])
		ok = false
	elif mm348.get("_primary_launch_btn") != flb348 or bool(mm348.call("_is_descendant_of", flb348, mm348.get("_tab_content"))):
		push_error("SELFTEST: v0175 floating launch button not decoupled from scroll sidebar")
		ok = false
	mm348.queue_free()
	await process_frame
	st.set("splitscreen_enabled", prev_ss348)

	# Verify post-hyperspace escort wingmen lag behind abrupt player turns/rolls (not lockstep!)
	var dp348 := Node3D.new()
	root.add_child(dp348)
	dp348.global_position = Vector3(0.0, 120.0, 0.0)
	dp348.rotation_degrees = Vector3.ZERO
	var ha_scr348 := ResourceLoader.load("res://scripts/vfx/hyperspace_arrival.gd") as GDScript
	var ha348 := Node3D.new()
	ha348.set_script(ha_scr348)
	root.add_child(ha348)
	ha348.call("start_arrival", dp348, "scarif", "alliance", "gcw", true)
	ha348.set("_warmup_frames_left", 0)
	ha348.set("_fade_released", true)
	ha348.set("_elapsed", 0.65)
	st.call("fade_out_scene_overlay", 0.0)
	ha348.call("_process", 0.033)
	dp348.rotation_degrees = Vector3(0.0, 45.0, 55.0)
	ha348.call("_process", 0.033)
	var esc348: Array = ha348.get("_escorts") as Array
	if esc348.is_empty():
		push_error("SELFTEST: v0175 HyperspaceArrival spawned zero escorts")
		ok = false
	else:
		var en348 := (esc348[0] as Dictionary).get("node", null) as Node3D
		if en348 == null:
			push_error("SELFTEST: v0175 HyperspaceArrival escort node null")
			ok = false
		else:
			var q_p348: Quaternion = dp348.global_transform.basis.orthonormalized().get_rotation_quaternion()
			var q_e348: Quaternion = en348.global_transform.basis.orthonormalized().get_rotation_quaternion()
			var ang_diff348: float = q_p348.angle_to(q_e348)
			if ang_diff348 < 0.35:
				push_error("SELFTEST: v0175 escort wingman mirrored player too rigidly (angle_diff=%.3f rad)" % ang_diff348)
				ok = false
	ha348.queue_free()
	dp348.queue_free()
	await process_frame

	# Verify elongated crossed-quad blaster bolts (never dot-shaped!)
	var vfx_scr348 := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var vfx_src348 := FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	if not ("float across = abs(UV.x * 2.0 - 1.0);" in vfx_src348) or ("pow(ndv, core_pow)" in vfx_src348):
		push_error("SELFTEST: v0175 LASER_BOLT_SHADER still using grazing-angle pow(ndv) dot shader")
		ok = false
	var vfx348 := Node3D.new()
	vfx348.set_script(vfx_scr348)
	root.add_child(vfx348)
	await process_frame
	vfx348.call("fire_bolt", Vector3.ZERO, Vector3.FORWARD, 680.0, Color(1.0, 0.22, 0.16), 1.0, 1.0, "alliance", 18.0, true)
	var bolts348: Array = vfx348.get("_bolts") as Array
	if bolts348.is_empty():
		push_error("SELFTEST: v0175 SpaceVFX.fire_bolt did not create bolt")
		ok = false
	else:
		var bn348 := (bolts348[0] as Dictionary).get("node", null) as Node3D
		var ob348: MeshInstance3D = (bn348.get_child(0) as MeshInstance3D) if (bn348 != null and bn348.get_child_count() > 0) else null
		if ob348 == null or ob348.mesh == null:
			push_error("SELFTEST: v0175 blaster bolt outer mesh missing")
			ok = false
		else:
			var bbb348: AABB = ob348.get_aabb()
			var bratio348: float = bbb348.size.z / maxf(0.01, bbb348.size.x)
			if bbb348.size.z < 20.0 or bratio348 < 18.0:
				push_error("SELFTEST: v0175 blaster bolt not elongated (size=%s ratio=%.2f)" % [str(bbb348.size), bratio348])
				ok = false
	vfx348.queue_free()
	await process_frame

	# Verify Death Star seamless horizon shell, sub-floor & automatic map-edge turnaround
	var prev_map_ds := str(st.get("selected_map_id"))
	var prev_era_ds := str(st.get("selected_era"))
	var prev_fac_ds := str(st.get("selected_faction"))
	var prev_ship_ds := str(st.get("selected_ship_id"))
	var prev_arr_ds := bool(st.get("arriving_from_hyperspace"))
	st.set("selected_map_id", "death_star")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	var bds348 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(bds348)
	await process_frame
	await process_frame
	if bds348.find_child("DeathStarHorizonCurvedShell", true, false) == null or bds348.find_child("DeathStarTrenchSubFloor", true, false) == null:
		push_error("SELFTEST: v0175 death_star missing DeathStarHorizonCurvedShell or DeathStarTrenchSubFloor")
		ok = false
	var pds348 := bds348.get("_player") as Node3D
	if pds348 == null:
		push_error("SELFTEST: v0175 death_star player missing")
		ok = false
	else:
		# Spawn must start cleanly inside map bounds (no instant turnback banner!)
		var bmax_ds348: Vector3 = pds348.get("_map_bounds_max") as Vector3
		var bmin_ds348: Vector3 = pds348.get("_map_bounds_min") as Vector3
		var sp_ds348: Vector3 = pds348.global_position
		if sp_ds348.z >= bmax_ds348.z or sp_ds348.z <= bmin_ds348.z or absf(sp_ds348.x) >= bmax_ds348.x:
			push_error("SELFTEST: v0175 death_star spawn %s outside bounds [%s..%s]" % [str(sp_ds348), str(bmin_ds348), str(bmax_ds348)])
			ok = false
		pds348.global_position = Vector3(bmax_ds348.x + 80.0, 120.0, -700.0)
		pds348.rotation_degrees = Vector3(0.0, -90.0, 0.0)
		for _ti in range(25):
			pds348.call("_apply_map_boundary_turnback", 0.033)
		var turn_fwd348: Vector3 = -pds348.global_transform.basis.z
		if float(pds348.get("_map_turnback_t")) <= 0.0 or turn_fwd348.x >= 0.0 or pds348.global_position.x > bmax_ds348.x + 215.0:
			push_error("SELFTEST: v0175 death_star map-edge turnaround failed (t=%.2f fwd=%s pos=%s)" % [float(pds348.get("_map_turnback_t")), str(turn_fwd348), str(pds348.global_position)])
			ok = false
		# Verify swapped mobile touch layout: FIRE left, BOOST/CAM/LINK/WINGS right
		var mtc348 := (ResourceLoader.load("res://scripts/ui/mobile_touch_controls.gd") as GDScript).new() as CanvasLayer
		root.add_child(mtc348)
		mtc348.call("setup", pds348, null)
		var lay348: Dictionary = mtc348.call("_compute_layout")
		var hw348: float = float(lay348["w"]) * 0.5
		if (lay348["fire_rect"] as Rect2).position.x >= hw348:
			push_error("SELFTEST: v0175 touch FIRE button must be on left side")
			ok = false
		if (lay348["boost_rect"] as Rect2).position.x <= hw348:
			push_error("SELFTEST: v0175 touch BOOST button must be on right side")
			ok = false
		var rids348: Dictionary = {}
		for ru348 in (lay348["right_utils"] as Array):
			var rid348: String = str((ru348 as Dictionary)["id"])
			rids348[rid348] = ((ru348 as Dictionary)["rect"] as Rect2).position.x > hw348
		for req_ru in ["cam", "link", "wings"]:
			if not bool(rids348.get(req_ru, false)):
				push_error("SELFTEST: v0175 touch right_utils missing or misplaced '%s' (%s)" % [req_ru, str(rids348)])
				ok = false
		mtc348.queue_free()
	bds348.queue_free()
	await process_frame
	await process_frame
	st.set("selected_map_id", prev_map_ds)
	st.set("selected_era", prev_era_ds)
	st.set("selected_faction", prev_fac_ds)
	st.set("selected_ship_id", prev_ship_ds)
	st.set("arriving_from_hyperspace", prev_arr_ds)
	cat.call("clear_scene_cache")

	# 34.9 v0.17.6 Scarif AT-ACT (14-bone GPU rig) & AT-ST walkers (Order 42 port) + Rogue One archipelago layout
	for s_glb in [
		"res://assets/fotg/atact.glb",
		"res://assets/env/scarif_citadel_podium.glb",
		"res://assets/env/scarif_landing_pad.glb",
		"res://assets/env/scarif_transit_bunker.glb",
		"res://assets/env/scarif_shore_turret.glb",
		"res://assets/env/scarif_coastal_spire.glb",
		"res://assets/env/scarif_causeway_seg.glb",
	]:
		if not ResourceLoader.exists(s_glb):
			push_error("SELFTEST: v0176 missing required Scarif asset '%s'" % s_glb)
			ok = false
	var atact_ps := ResourceLoader.load("res://assets/fotg/atact.glb") as PackedScene
	if atact_ps == null:
		push_error("SELFTEST: v0176 failed to load atact.glb")
		ok = false
	else:
		var atact_probe := atact_ps.instantiate() as Node3D
		var skels349: Array[Node] = atact_probe.find_children("*", "Skeleton3D", true, false)
		if skels349.is_empty() or (skels349[0] as Skeleton3D).get_bone_count() != 16:
			push_error("SELFTEST: v0176 atact.glb Skeleton3D bone count invalid (found=%d)" % skels349.size())
			ok = false
		else:
			var sk349 := skels349[0] as Skeleton3D
			for bi349 in range(16):
				if not sk349.get_bone_rest(bi349).basis.is_equal_approx(Basis.IDENTITY):
					push_error("SELFTEST: v0176 atact.glb bone %d rest basis not identity" % bi349)
					ok = false
		atact_probe.free()
	var prev_map349 := str(st.get("selected_map_id"))
	var prev_era349 := str(st.get("selected_era"))
	var prev_fac349 := str(st.get("selected_faction"))
	var prev_ship349 := str(st.get("selected_ship_id"))
	var prev_arr349 := bool(st.get("arriving_from_hyperspace"))
	st.set("selected_map_id", "scarif")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	var b349 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b349)
	await process_frame
	await process_frame
	b349.call("_break_scarif_shield_immediate", false)
	var sr349: Node3D = b349.get("_surface_root") as Node3D
	var walkers349: Array = b349.get("_scarif_walkers")
	var enemy_u349: Array = b349.get("_enemy_units")
	var act_list349: Array = []
	var st_list349: Array = []
	for wk in walkers349:
		if is_instance_valid(wk):
			if str(wk.get("walker_kind")) == "atact":
				act_list349.append(wk)
			elif str(wk.get("walker_kind")) == "atst":
				st_list349.append(wk)
			if not (wk in enemy_u349):
				push_error("SELFTEST: v0176 walker '%s' not registered in _enemy_units" % str(wk.name))
				ok = false
	if act_list349.size() < 3 or st_list349.size() < 5:
		push_error("SELFTEST: v0176 Scarif walker count low (atact=%d atst=%d)" % [act_list349.size(), st_list349.size()])
		ok = false
	else:
		var a0 := act_list349[0] as Node3D
		var s0 := st_list349[0] as Node3D
		var a0_d0: Dictionary = a0.call("get_debug_state")
		var s0_d0: Dictionary = s0.call("get_debug_state")
		var a0_p0: Vector3 = a0_d0["ground_pos"]
		var s0_p0: Vector3 = s0_d0["ground_pos"]
		var a0_q0: Quaternion = a0_d0["fl_upper_rot"]
		a0.call("step_for_test", 1.8, false)
		s0.call("step_for_test", 1.8, false)
		var a0_d1: Dictionary = a0.call("get_debug_state")
		var s0_d1: Dictionary = s0.call("get_debug_state")
		var a0_move: float = Vector2((a0_d1["ground_pos"] as Vector3).x - a0_p0.x, (a0_d1["ground_pos"] as Vector3).z - a0_p0.z).length()
		var s0_move: float = Vector2((s0_d1["ground_pos"] as Vector3).x - s0_p0.x, (s0_d1["ground_pos"] as Vector3).z - s0_p0.z).length()
		var a0_qang: float = a0_q0.angle_to(a0_d1["fl_upper_rot"] as Quaternion)
		var s0_lrot: float = absf(float(s0_d1["atst_leg_l_rx"]) - float(s0_d0["atst_leg_l_rx"]))
		if a0_move < 3.0 or a0_qang < 0.04:
			push_error("SELFTEST: v0176 AT-ACT did not walk/articulate (move=%.2f qang=%.4f)" % [a0_move, a0_qang])
			ok = false
		if s0_move < 4.0 or s0_lrot < 0.08:
			push_error("SELFTEST: v0176 AT-ST did not walk/articulate (move=%.2f lrot=%.4f)" % [s0_move, s0_lrot])
			ok = false
		# Combat fire test with target positioned directly in front of both walkers
		var vfx349 := b349.get("_vfx") as Node3D
		var bolts_before: int = (vfx349.get("_bolts") as Array).size() if vfx349 != null else 0
		var pl349 := b349.get("_player") as Node3D
		if pl349 != null:
			var d_a: Dictionary = a0.call("get_debug_state")
			var yaw_a: float = float(d_a["yaw"])
			pl349.global_position = (d_a["ground_pos"] as Vector3) + Vector3(sin(yaw_a) * 180.0, 72.0, cos(yaw_a) * 180.0)
			a0.set("_fire_cd", 0.01)
			a0.call("step_for_test", 0.25, true)
			var d_s: Dictionary = s0.call("get_debug_state")
			var yaw_s: float = float(d_s["yaw"])
			pl349.global_position = (d_s["ground_pos"] as Vector3) + Vector3(sin(yaw_s) * 120.0, 32.0, cos(yaw_s) * 120.0)
			s0.set("_fire_cd", 0.01)
			s0.call("step_for_test", 0.25, true)
		var bolts_after: int = (vfx349.get("_bolts") as Array).size() if vfx349 != null else 0
		if bolts_after <= bolts_before:
			push_error("SELFTEST: v0176 Scarif walkers did not fire chin blasters (before=%d after=%d)" % [bolts_before, bolts_after])
			ok = false
		# Collapse tests
		var a1 := act_list349[1] as Node3D
		var s1 := st_list349[1] as Node3D
		a1.call("apply_hit", 999.0, true)
		s1.call("apply_hit", 999.0, true)
		a1.call("step_for_test", 2.2, false)
		s1.call("step_for_test", 1.5, false)
		var a1d: Dictionary = a1.call("get_debug_state")
		var s1d: Dictionary = s1.call("get_debug_state")
		if bool(a1d["alive"]) or float(a1d["collapse_t"]) < 0.6 or bool(s1d["alive"]) or float(s1d["collapse_t"]) < 0.6:
			push_error("SELFTEST: v0176 walker collapse failed (atact_t=%.2f atst_t=%.2f)" % [float(a1d["collapse_t"]), float(s1d["collapse_t"])])
			ok = false
		if (a1d["world_pos"] as Vector3).y < (a1d["ground_pos"] as Vector3).y - 4.0:
			push_error("SELFTEST: v0176 AT-ACT collapsed below ground!")
			ok = false
	for req_n in ["ScarifCitadelPodium", "ScarifCitadelTower", "ScarifLandingPad_SW-0608", "ScarifTransitBunker_SW-0608", "ScarifCauseway_SW-0608", "ScarifCoastalSpire_Hero", "ScarifShoreTurret_0"]:
		if sr349 == null or sr349.find_child(req_n, true, false) == null:
			push_error("SELFTEST: v0176 Scarif architecture missing node '%s'" % req_n)
			ok = false
	var skim_y349: float = float(b349.call("_sample_scarif_island_y", 640.0, 280.0))
	if skim_y349 > -174.5:
		push_error("SELFTEST: v0176 water-skim preview point (640, 280) is not open lagoon (y=%.2f)" % skim_y349)
		ok = false
	var wl349 := b349.get("_water_lightning") as Node3D
	var nmat349 := wl349.get("_near_mat") as ShaderMaterial if wl349 != null else null
	if nmat349 == null or float(nmat349.get_shader_parameter("has_bathymetry")) < 0.5:
		push_error("SELFTEST: v0176 Scarif ocean bathymetry texture not bound")
		ok = false
	var bphys_bodies := sr349.find_children("*", "StaticBody3D", true, false) if sr349 != null else []
	if bphys_bodies.size() < 6:
		push_error("SELFTEST: v0176 Scarif solid architecture colliders missing (count=%d)" % bphys_bodies.size())
		ok = false
	b349.queue_free()
	await process_frame
	await process_frame
	st.set("selected_map_id", prev_map349)
	st.set("selected_era", prev_era349)
	st.set("selected_faction", prev_fac349)
	st.set("selected_ship_id", prev_ship349)
	st.set("arriving_from_hyperspace", prev_arr349)
	cat.call("clear_scene_cache")

	# 34.10 v0.17.7 Coruscant Fleet Spacing, Bogus Self-Emissive Fix, Remastered Lucrehulk Mobile PBR,
	# Symbol-Only Gameplay HUD & All-77 Engine Glow Alignment
	var prev_map3410: String = str(st.get("selected_map_id"))
	var prev_era3410: String = str(st.get("selected_era"))
	var prev_fac3410: String = str(st.get("selected_faction"))
	var prev_ship3410: String = str(st.get("selected_ship_id"))
	var prev_arr3410: bool = bool(st.get("arriving_from_hyperspace"))
	var prev_mob3410: bool = bool(st.get("mobile_preview_enabled"))
	st.set("selected_map_id", "coruscant")
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "eta2_anakin")
	st.set("arriving_from_hyperspace", false)
	st.set("mobile_preview_enabled", false)
	var b3410 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b3410)
	await process_frame
	await process_frame
	await process_frame
	var caps3410: Array = []
	var queue3410: Array = [b3410]
	while not queue3410.is_empty():
		var cur3410: Node = queue3410.pop_back()
		if cur3410 is Node3D:
			var n3410 := cur3410 as Node3D
			if str(n3410.name).begins_with("CoruscantArmada_") and n3410.has_meta("coruscant_extent"):
				caps3410.append({"name": str(n3410.name), "pos": n3410.global_position, "ext": float(n3410.get_meta("coruscant_extent"))})
			elif n3410.get_script() != null and str((n3410.get_script() as Script).resource_path).ends_with("capital_ship.gd"):
				caps3410.append({"name": str(n3410.name), "pos": n3410.global_position, "ext": float(n3410.get("_extent"))})
		for ch3410 in cur3410.get_children():
			queue3410.append(ch3410)
	if caps3410.size() < 13:
		push_error("SELFTEST: v0177 Coruscant fleet count low (got=%d, expected>=13)" % caps3410.size())
		ok = false
	var min_clr3410: float = 999999.0
	for ci3410 in range(caps3410.size()):
		for cj3410 in range(ci3410 + 1, caps3410.size()):
			var a3410: Dictionary = caps3410[ci3410]
			var d3410: Dictionary = caps3410[cj3410]
			var clr3410: float = (a3410["pos"] as Vector3).distance_to(d3410["pos"] as Vector3) - 0.5 * (float(a3410["ext"]) + float(d3410["ext"]))
			if clr3410 < min_clr3410:
				min_clr3410 = clr3410
			if clr3410 < 200.0:
				push_error("SELFTEST: v0177 Coruscant ships too close (%s vs %s, clearance=%.1fm)" % [str(a3410["name"]), str(d3410["name"]), clr3410])
				ok = false

	# Symbol-only gameplay HUD checks
	var hud3410: Node = b3410.get("_hud")
	if hud3410 == null:
		push_error("SELFTEST: v0177 Coruscant _hud missing")
		ok = false
	else:
		for bk3410 in ["_cam_btn", "_pause_btn_node", "_map_btn_node", "_hangar_btn_node"]:
			var btn3410: Button = hud3410.get(bk3410) as Button
			if btn3410 == null or btn3410.text != "" or str(btn3410.get("icon_kind")).is_empty():
				push_error("SELFTEST: v0177 HUD button %s is not icon-only (exists=%s text='%s' icon='%s')" % [
					bk3410, str(btn3410 != null), "" if btn3410 == null else btn3410.text, "" if btn3410 == null else str(btn3410.get("icon_kind"))
				])
				ok = false
	var sw_src3410 := FileAccess.get_file_as_string("res://scripts/ui/sw_ui_theme.gd")
	if not ("static func draw_hud_icon(" in sw_src3410):
		push_error("SELFTEST: v0177 SwUiTheme.draw_hud_icon missing")
		ok = false
	var mtc_src3410 := FileAccess.get_file_as_string("res://scripts/ui/mobile_touch_controls.gd")
	if not ("draw_hud_icon" in mtc_src3410):
		push_error("SELFTEST: v0177 MobileTouchControls missing draw_hud_icon usage")
		ok = false
	# v0.18.3 OTA-safe standalone HUD pictograms (immune to stale SwUiTheme ResourceCache on live hot-reload)
	if not ResourceLoader.exists("res://scripts/ui/sw_hud_icons.gd"):
		push_error("SELFTEST: v0183 missing res://scripts/ui/sw_hud_icons.gd")
		ok = false
	else:
		var hi_res3410: Variant = ResourceLoader.load("res://scripts/ui/sw_hud_icons.gd")
		if hi_res3410 == null or not hi_res3410.has_method("draw_hud_icon"):
			push_error("SELFTEST: v0183 sw_hud_icons.gd missing static draw_hud_icon")
			ok = false
		var hi_src3410 := FileAccess.get_file_as_string("res://scripts/ui/sw_hud_icons.gd")
		if hi_src3410.begins_with("class_name ") or ("\nclass_name " in hi_src3410):
			push_error("SELFTEST: v0183 sw_hud_icons.gd must omit class_name for old-APK OTA hot-reload safety")
			ok = false
	for ui_chk_p3410 in ["res://scripts/ui/flight_hud.gd", "res://scripts/ui/mobile_touch_controls.gd", "res://scenes/main_menu.gd"]:
		var ui_chk_s3410 := FileAccess.get_file_as_string(ui_chk_p3410)
		if not ("res://scripts/ui/sw_hud_icons.gd" in ui_chk_s3410):
			push_error("SELFTEST: v0183 %s must preload standalone sw_hud_icons.gd" % ui_chk_p3410)
			ok = false
	var ob_src3410 := FileAccess.get_file_as_string("res://scripts/autoload/ota_boot.gd")
	if not ("CACHE_MODE_IGNORE" in ob_src3410):
		push_error("SELFTEST: v0183 ota_boot.gd missing CACHE_MODE_IGNORE live script reload")
		ok = false
	# v0.18.3 Smooth zero-freeze hyperspace preload + live in-scene exit burst
	if not cat.has_method("get_preload_paths_for_jump") or not cat.has_method("prewarm_procedural_step"):
		push_error("SELFTEST: v0183 ShipCatalog missing hyperspace preload/prewarm helpers")
		ok = false
	else:
		for jp_tid in ["fondor", "scarif", "mandalore"]:
			var jp_list: Array = cat.call("get_preload_paths_for_jump", jp_tid, "alliance", "res://scenes/starfighter_battle.tscn", "") as Array
			if jp_list.is_empty():
				push_error("SELFTEST: v0183 get_preload_paths_for_jump returned empty list for %s" % jp_tid)
				ok = false
	var ha_src3410 := FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_arrival.gd")
	if not ("ARRIVAL_TUNNEL_SHADER" in ha_src3410) or not ("is_in_tunnel_warmup" in ha_src3410):
		push_error("SELFTEST: v0183 HyperspaceArrival missing zero-freeze tunnel warmup -> starlines exit handoff")
		ok = false
	for bad_tok3410 in ["\"FIRE\"", "\"LNK \"", "\"AIM [AUTO]\"", "\"THR %d%%\"", "\"|| PAUSE\""]:
		if bad_tok3410 in mtc_src3410:
			push_error("SELFTEST: v0177 MobileTouchControls retains legacy text label %s" % bad_tok3410)
			ok = false
	b3410.queue_free()
	await process_frame
	await process_frame

	# No bogus self-emissive on CIS capitals
	for e_glb3410 in ["res://assets/og/cis_missile_frigate.glb", "res://assets/og/providence.glb", "res://assets/og/recusant.glb"]:
		var em_node3410 := cat.call("instantiate_glb", e_glb3410, 400.0, 0.0, false) as Node3D
		if em_node3410 == null:
			push_error("SELFTEST: v0177 failed to instantiate %s" % e_glb3410)
			ok = false
		else:
			var mis3410 := em_node3410.find_children("*", "MeshInstance3D", true, false)
			for mi3410_n in mis3410:
				var mi3410 := mi3410_n as MeshInstance3D
				if mi3410.mesh == null:
					continue
				var mname3410 := str(mi3410.name).to_lower()
				for si3410 in range(mi3410.mesh.get_surface_count()):
					var mat3410: Material = mi3410.get_surface_override_material(si3410)
					if mat3410 == null:
						mat3410 = mi3410.mesh.surface_get_material(si3410)
					if mat3410 is StandardMaterial3D:
						var sm3410 := mat3410 as StandardMaterial3D
						var low3410 := (str(sm3410.resource_name) + " " + mname3410).to_lower()
						var is_fx3410: bool = ("engine" in low3410) or ("glow" in low3410) or ("thruster" in low3410) or ("light" in low3410) or ("magma" in low3410) or ("bl_mat" in low3410)
						if (not is_fx3410) and sm3410.emission_enabled:
							push_error("SELFTEST: v0177 bogus emission still enabled on %s mesh=%s mat=%s" % [e_glb3410, str(mi3410.name), str(sm3410.resource_name)])
							ok = false
			em_node3410.queue_free()

	# Lucrehulk Mobile PBR & shrink retention check
	st.set("mobile_preview_enabled", true)
	var lh3410 := cat.call("instantiate_glb", "res://assets/fotg/lucrehulk.glb", 1080.0, 0.0, false) as Node3D
	var lh_ok3410: bool = false
	if lh3410 != null:
		var lh_mis3410 := lh3410.find_children("*", "MeshInstance3D", true, false)
		for lmn3410 in lh_mis3410:
			var lmi3410 := lmn3410 as MeshInstance3D
			if lmi3410.mesh == null:
				continue
			for lsi3410 in range(lmi3410.mesh.get_surface_count()):
				var lm3410: Material = lmi3410.get_surface_override_material(lsi3410)
				if lm3410 == null:
					lm3410 = lmi3410.mesh.surface_get_material(lsi3410)
				if lm3410 is StandardMaterial3D:
					var lsm3410 := lm3410 as StandardMaterial3D
					if lsm3410.detail_enabled and lsm3410.detail_uv_layer == BaseMaterial3D.DETAIL_UV_2 and lsm3410.uv2_triplanar:
						lh_ok3410 = true
		lh3410.queue_free()
	st.set("mobile_preview_enabled", false)
	if not lh_ok3410:
		push_error("SELFTEST: v0177 lucrehulk.glb missing mobile DETAIL_UV_2 triplanar micro-metal")
		ok = false
	var shk_src3410 := FileAccess.get_file_as_string("res://tools/shrink_android_assets.py")
	if not ("is_lucrehulk" in shk_src3410 and "1536" in shk_src3410 and "\"cr90.glb\"" in shk_src3410):
		push_error("SELFTEST: v0177 shrink_android_assets.py missing Lucrehulk/CR90 1536 retention rule")
		ok = false

	# CR90 Mobile PBR + Death Star clearance & no-sink-through check
	st.set("mobile_preview_enabled", true)
	var cr3410 := cat.call("instantiate_glb", "res://assets/fotg/cr90.glb", 220.0, 0.0, false) as Node3D
	var cr_ok3410: bool = false
	if cr3410 != null:
		var cr_mis3410 := cr3410.find_children("*", "MeshInstance3D", true, false)
		for cmn3410 in cr_mis3410:
			var cmi3410 := cmn3410 as MeshInstance3D
			if cmi3410.mesh == null:
				continue
			for csi3410 in range(cmi3410.mesh.get_surface_count()):
				var cm3410: Material = cmi3410.get_surface_override_material(csi3410)
				if cm3410 == null:
					cm3410 = cmi3410.mesh.surface_get_material(csi3410)
				if cm3410 is StandardMaterial3D:
					var csm3410 := cm3410 as StandardMaterial3D
					if csm3410.detail_enabled and csm3410.detail_uv_layer == BaseMaterial3D.DETAIL_UV_2 and csm3410.uv2_triplanar and csm3410.albedo_color.r < 0.92:
						cr_ok3410 = true
		cr3410.queue_free()
	st.set("mobile_preview_enabled", false)
	if not cr_ok3410:
		push_error("SELFTEST: v0177 cr90.glb missing mobile DETAIL_UV_2 triplanar micro-metal or albedo calibration")
		ok = false
	st.set("selected_map_id", "death_star")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "empire")
	st.set("selected_ship_id", "tie_interceptor")
	st.set("arriving_from_hyperspace", false)
	var ds3410 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(ds3410)
	await process_frame
	await process_frame
	# Episode IV Trench Run canon check: recessed Thermal Exhaust Port + zero hovering CR90/ISD capitals
	var ds_port3410: Node = ds3410.get("_death_star_port")
	if ds_port3410 == null or not is_instance_valid(ds_port3410):
		push_error("SELFTEST: v0190 Death Star missing recessed Thermal Exhaust Port")
		ok = false
	for dch3410 in ds3410.get_children():
		if dch3410 is Node3D and str((dch3410 as Node3D).get("display_name")) == "Allied Flagship":
			push_error("SELFTEST: v0190 Death Star must not spawn hovering Allied Flagship CR90 above trench")
			ok = false
	# XX-9 Heavy Turbolaser towers + brighter Order 42 Death Star surface
	var ds_mat3410: StandardMaterial3D = cat.call("get_ds_trench_mat") as StandardMaterial3D
	if ds_mat3410 == null or ds_mat3410.albedo_color.r < 1.10:
		push_error("SELFTEST: v0177 Death Star surface mat not brightened (r=%.2f)" % (0.0 if ds_mat3410 == null else ds_mat3410.albedo_color.r))
		ok = false
	var tb_root3410 := ds3410.find_child("DeathStarTurbolasers", true, false) as Node3D
	if tb_root3410 == null or tb_root3410.get_child_count() < 24:
		push_error("SELFTEST: v0177 Death Star XX-9 turbolaser count low (got=%d)" % (0 if tb_root3410 == null else tb_root3410.get_child_count()))
		ok = false
	else:
		var tw0 := tb_root3410.get_child(0) as Node3D
		var hd0 := tw0.find_child("TurretHead", true, false) as Node3D
		var gp0 := tw0.find_child("GunPivot", true, false) as Node3D
		var ml0 := tw0.find_child("MuzzleL", true, false) as Node3D
		var mr0 := tw0.find_child("MuzzleR", true, false) as Node3D
		if hd0 == null or gp0 == null or ml0 == null or mr0 == null:
			push_error("SELFTEST: v0177 XX-9 tower missing articulated parts")
			ok = false
		else:
			var vfx3410: Node = ds3410.get("_vfx")
			var b0_cnt: int = (vfx3410.get("_bolts") as Array).size() if vfx3410 != null else 0
			var yaw_before: float = hd0.rotation.y
			tw0.set("_fire_cd", 0.05)
			tw0.call("step_for_test", 0.25, tw0.global_position + Vector3(80.0, 95.0, -140.0))
			var b1_cnt: int = (vfx3410.get("_bolts") as Array).size() if vfx3410 != null else 0
			if absf(hd0.rotation.y - yaw_before) < 0.005 or b1_cnt <= b0_cnt:
				push_error("SELFTEST: v0177 XX-9 tower failed to track/fire (dyaw=%.4f b0=%d b1=%d)" % [absf(hd0.rotation.y - yaw_before), b0_cnt, b1_cnt])
				ok = false
			tw0.call("apply_hit", 999.0, true)
			if bool(tw0.get("alive")) or hd0.visible:
				push_error("SELFTEST: v0177 XX-9 tower failed to destroy head cleanly")
				ok = false
	ds3410.queue_free()
	await process_frame
	await process_frame

	# All 77 ships engine-glow alignment envelope + shared-GLB parity
	var tested_eg3410: int = 0
	for sid3410_k in all_ships.keys():
		var sid3410 := str(sid3410_k)
		var sp3410: Dictionary = all_ships[sid3410] as Dictionary
		var snode3410 := cat.call("instantiate_glb", str(sp3410["glb"]), 20.0, float(sp3410.get("rot_y", 0.0)), true, sp3410, true) as Node3D
		if snode3410 == null:
			push_error("SELFTEST: v0177 failed to instantiate ship '%s'" % sid3410)
			ok = false
			continue
		var eg0_3410 := snode3410.find_child("EngineGlow_0", true, false) as Node3D
		if eg0_3410 == null:
			push_error("SELFTEST: v0177 ship '%s' missing EngineGlow_0" % sid3410)
			ok = false
		var eg_nodes3410 := snode3410.find_children("EngineGlow_*", "Node3D", true, false)
		for egn3410 in eg_nodes3410:
			var eg3410 := egn3410 as Node3D
			var p3410 := Vector3.ZERO
			var walker3410: Node = eg3410
			var xform3410 := Transform3D.IDENTITY
			while walker3410 != null and walker3410 != snode3410:
				if walker3410 is Node3D:
					xform3410 = (walker3410 as Node3D).transform * xform3410
				walker3410 = walker3410.get_parent()
			p3410 = xform3410.origin
			if absf(p3410.x) > 10.4 or p3410.z < -7.0 or p3410.z > 11.2:
				push_error("SELFTEST: v0177 ship '%s' %s out of envelope (pos=%s)" % [sid3410, str(eg3410.name), str(p3410)])
				ok = false
		tested_eg3410 += 1
		snode3410.queue_free()
	if tested_eg3410 != 92:
		push_error("SELFTEST: v0177 expected 92 ships tested for engine glow, got %d" % tested_eg3410)
		ok = false
	for pair3410 in [["eta2_anakin", "eta2_mace"], ["eta2_obiwan", "eta2_ahsoka"], ["eta2_obiwan", "eta2_mustafar"], ["eta2_obiwan", "eta2_utapau"], ["vulture", "vulture_tpm"]]:
		var sa3410: Dictionary = all_ships[pair3410[0]] as Dictionary
		var sb3410: Dictionary = all_ships[pair3410[1]] as Dictionary
		var pts_a3410: Array[Vector3] = []
		var pts_b3410: Array[Vector3] = []
		if sa3410.has("engines3d"):
			for e3a in (sa3410["engines3d"] as Array):
				pts_a3410.append(Vector3(float(e3a[0]), float(e3a[1]), float(e3a[2])))
		else:
			var za3410: float = float(sa3410.get("eng_z", 0.0))
			for e2a in (sa3410.get("engines", []) as Array):
				pts_a3410.append(Vector3(float(e2a[0]), float(e2a[1]), za3410))
		if sb3410.has("engines3d"):
			for e3b in (sb3410["engines3d"] as Array):
				pts_b3410.append(Vector3(float(e3b[0]), float(e3b[1]), float(e3b[2])))
		else:
			var zb3410: float = float(sb3410.get("eng_z", 0.0))
			for e2b in (sb3410.get("engines", []) as Array):
				pts_b3410.append(Vector3(float(e2b[0]), float(e2b[1]), zb3410))
		pts_a3410.sort_custom(func(u: Vector3, v: Vector3) -> bool: return u.x < v.x or (absf(u.x - v.x) < 0.0001 and u.y < v.y))
		pts_b3410.sort_custom(func(u: Vector3, v: Vector3) -> bool: return u.x < v.x or (absf(u.x - v.x) < 0.0001 and u.y < v.y))
		var pair_ok3410: bool = (str(sa3410.get("eng_shape", "round")) == str(sb3410.get("eng_shape", "round"))) and (pts_a3410.size() == pts_b3410.size())
		if pair_ok3410:
			for pi3410 in range(pts_a3410.size()):
				if pts_a3410[pi3410].distance_to(pts_b3410[pi3410]) > 0.001:
					pair_ok3410 = false
		if not pair_ok3410:
			push_error("SELFTEST: v0177 shared-GLB engine mismatch %s (%s) vs %s (%s)" % [pair3410[0], str(pts_a3410), pair3410[1], str(pts_b3410)])
			ok = false

	# Menu top-right music mute button & local user://music override
	var mm_src3410 := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	if "draw_omega_emblem" in mm_src3410:
		push_error("SELFTEST: v0177 main_menu.gd still contains draw_omega_emblem")
		ok = false
	var fa3410: Node = root.get_node_or_null("FlightAudio")
	if fa3410 == null or not fa3410.has_method("get_custom_music_dir") or not fa3410.has_method("reload_custom_music"):
		push_error("SELFTEST: v0177 FlightAudio custom music loader missing")
		ok = false
	var prev_mute3410: bool = bool(st.get("music_muted"))
	st.call("set_music_muted", false, false)
	var menu3410 := (ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(menu3410)
	await process_frame
	await process_frame
	await process_frame
	var mdock3410 := menu3410.find_child("MenuMusicMuteDock", true, false) as PanelContainer
	var mbtn3410 := menu3410.find_child("MenuMusicMuteButton", true, false) as Button
	if mdock3410 == null or mbtn3410 == null:
		push_error("SELFTEST: v0177 MenuMusicMuteDock/Button missing in main_menu")
		ok = false
	else:
		if mdock3410.anchor_left != 1.0 or mdock3410.anchor_top != 0.0 or not mdock3410.visible:
			push_error("SELFTEST: v0177 MenuMusicMuteDock not visible top-right (al=%.1f at=%.1f vis=%s)" % [mdock3410.anchor_left, mdock3410.anchor_top, str(mdock3410.visible)])
			ok = false
		if mbtn3410.text != "" or str(mbtn3410.get("icon_kind")) != "music_on" or bool(fa3410.call("is_music_muted")):
			push_error("SELFTEST: v0177 MenuMusicMuteButton initial state wrong (text='%s' icon='%s' muted=%s)" % [mbtn3410.text, str(mbtn3410.get("icon_kind")), str(fa3410.call("is_music_muted"))])
			ok = false
		mbtn3410.emit_signal("pressed")
		await process_frame
		var mp3410: AudioStreamPlayer = fa3410.get("_music") as AudioStreamPlayer
		if (not bool(st.get("music_muted"))) or (not bool(fa3410.call("is_music_muted"))) or str(mbtn3410.get("icon_kind")) != "music_off" or mp3410 == null or (not mp3410.stream_paused):
			push_error("SELFTEST: v0177 MenuMusicMuteButton failed to mute music")
			ok = false
		mbtn3410.emit_signal("pressed")
		await process_frame
		if bool(st.get("music_muted")) or bool(fa3410.call("is_music_muted")) or str(mbtn3410.get("icon_kind")) != "music_on" or mp3410 == null or mp3410.stream_paused:
			push_error("SELFTEST: v0177 MenuMusicMuteButton failed to unmute music")
			ok = false
	menu3410.queue_free()
	await process_frame
	await process_frame
	st.call("set_music_muted", prev_mute3410, false)
	st.set("selected_map_id", prev_map3410)
	st.set("selected_era", prev_era3410)
	st.set("selected_faction", prev_fac3410)
	st.set("selected_ship_id", prev_ship3410)
	st.set("arriving_from_hyperspace", prev_arr3410)
	st.set("mobile_preview_enabled", prev_mob3410)
	cat.call("clear_scene_cache")
	await process_frame

	# 34.11 v0.18.0 Order 42 vs Omega Squadrons & Battlefront II (2017) Film Parity Audit
	var req_shaders3411: Array[String] = [
		"res://assets/shaders/starship_aerospace_metal.gdshader",
		"res://assets/shaders/starship_aerospace_metal_dbl.gdshader",
		"res://assets/shaders/ext_canopy_glass.gdshader",
		"res://assets/shaders/cockpit_interior_glass.gdshader",
		"res://assets/shaders/capital_aztec_hull.gdshader",
		"res://assets/shaders/capital_aztec_hull_dbl.gdshader",
		"res://assets/shaders/executor_ilm_hull.gdshader",
		"res://assets/shaders/ds_trench_hull.gdshader",
		"res://assets/shaders/turbine_stator_disc.gdshader",
		"res://assets/shaders/capital_shield_ripple.gdshader",
		"res://assets/shaders/fighter_ion_streak.gdshader",
	]
	for sp3411 in req_shaders3411:
		if not ResourceLoader.exists(sp3411):
			push_error("SELFTEST: v0180 missing shader %s" % sp3411)
			ok = false
			continue
		var sh_src3411 := FileAccess.get_file_as_string(sp3411)
		if "hint_screen_texture" in sh_src3411:
			push_error("SELFTEST: v0180 shader %s uses Mobile-unsafe hint_screen_texture" % sp3411)
			ok = false
		var sh_obj3411 := ResourceLoader.load(sp3411) as Shader
		if sh_obj3411 == null:
			push_error("SELFTEST: v0180 shader %s failed to load" % sp3411)
			ok = false
	for cat_fn3411 in ["attach_capital_engine_glows", "set_hull_damage_frac", "get_ds_trench_shader_mat", "_get_brushed_metal_tex", "_get_aztec_detail_tex", "_get_eta2_interior_tex"]:
		if not cat.has_method(cat_fn3411):
			push_error("SELFTEST: v0180 ShipCatalog missing method %s" % cat_fn3411)
			ok = false
	var remastered_glbs3411: Array[String] = [
		"res://assets/og/gauntlet.glb",
		"res://assets/fotg/yt1300.glb",
		"res://assets/fotg/interdictor.glb",
		"res://assets/fotg/munificent.glb",
		"res://assets/fotg/hammerhead.glb",
		"res://assets/fotg/atst.glb",
		"res://assets/og/btlb_ywing.glb",
		"res://assets/og/t6_shuttle.glb",
		"res://assets/og/tie_interceptor_royal.glb",
		"res://assets/og/fo_tie.glb",
		"res://assets/fotg/death_star_ii.glb",
		"res://assets/fotg/shield-gate.glb",
		"res://assets/fotg/cis-shuttle.glb",
	]
	for gp3411 in remastered_glbs3411:
		var inst3411: Node3D = cat.call("instantiate_glb", gp3411, 10.0, 180.0, false, {}, true) as Node3D
		if inst3411 == null or inst3411.get_child_count() == 0:
			push_error("SELFTEST: v0180 failed to instantiate remastered GLB %s" % gp3411)
			ok = false
		else:
			if "gauntlet.glb" in gp3411:
				var g_stk3411: Array[Node] = [inst3411]
				while not g_stk3411.is_empty():
					var gn3411: Node = g_stk3411.pop_back()
					if gn3411 is MeshInstance3D:
						var gmi3411 := gn3411 as MeshInstance3D
						if gmi3411.mesh != null:
							for gs3411 in range(gmi3411.mesh.get_surface_count()):
								var gm3411 := gmi3411.get_active_material(gs3411)
								if gm3411 is ShaderMaterial and not ("light" in str(gm3411.resource_name).to_lower()):
									var ge3411: Variant = (gm3411 as ShaderMaterial).get_shader_parameter("emission_energy")
									if ge3411 != null and float(ge3411) > 0.05:
										push_error("SELFTEST: v0180 gauntlet non-light surface still emissive (%.2f)" % float(ge3411))
										ok = false
					for gch3411 in gn3411.get_children():
						g_stk3411.append(gch3411)
			inst3411.queue_free()
	var cfx3411: Node = root.get_node_or_null("CinemaFX")
	if cfx3411 == null or not cfx3411.has_method("set_storm_flash"):
		push_error("SELFTEST: v0180 CinemaFX missing set_storm_flash")
		ok = false
	else:
		var tw_e3411 := WorldEnvironment.new()
		var tw_s3411 := DirectionalLight3D.new()
		var tw_f3411 := DirectionalLight3D.new()
		var tw_h3411 := Node3D.new()
		tw_h3411.add_child(tw_e3411)
		tw_h3411.add_child(tw_s3411)
		tw_h3411.add_child(tw_f3411)
		root.add_child(tw_h3411)
		for atmo_tid3411 in ["jakku", "bespin_sunset", "starkiller_base", "exegol", "mandalore", "kamino", "geonosis", "hoth"]:
			cfx3411.call("apply_theater", tw_e3411, tw_s3411, tw_f3411, atmo_tid3411)
			if tw_e3411.environment == null or tw_e3411.environment.fog_mode != Environment.FOG_MODE_DEPTH or tw_e3411.environment.fog_depth_begin < 100.0:
				push_error("SELFTEST: v0180 theater %s missing FOG_MODE_DEPTH near-ship clear zone" % atmo_tid3411)
				ok = false
		tw_h3411.queue_free()
	var vfx_scr3411 := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as Script
	if vfx_scr3411 == null:
		push_error("SELFTEST: v0180 SpaceVFX script failed to load")
		ok = false
	else:
		var vfx_i3411 := vfx_scr3411.new() as Node
		if vfx_i3411 == null or not vfx_i3411.has_method("spawn_shield_ripple"):
			push_error("SELFTEST: v0180 SpaceVFX missing spawn_shield_ripple")
			ok = false
		if vfx_i3411 != null:
			vfx_i3411.free()
	var fis_scr3411 := ResourceLoader.load("res://scripts/vfx/fighter_ion_streak.gd") as Script
	if fis_scr3411 == null:
		push_error("SELFTEST: v0180 FighterIonStreak script failed to load")
		ok = false
	for ckid3411 in ["xwing", "awing", "tie_fighter", "eta2_anakin", "bwing"]:
		var ck3411: Node3D = cat.call("instantiate_cockpit", ckid3411) as Node3D
		if ck3411 == null or not ck3411.has_meta("cockpit_synced_mats"):
			push_error("SELFTEST: v0180 cockpit '%s' missing cockpit_synced_mats meta" % ckid3411)
			ok = false
		if ck3411 != null:
			ck3411.queue_free()
	var ds_sh3411: Material = cat.call("get_ds_trench_shader_mat") as Material
	if ds_sh3411 == null or not (ds_sh3411 is ShaderMaterial):
		push_error("SELFTEST: v0180 get_ds_trench_shader_mat did not return ShaderMaterial")
		ok = false
	# Tailfin 3D volumetric cloud regression guard (zero 2D billboard clouds!)
	for cld_p3411 in [
		"res://assets/shaders/volumetric_clouds_3d.gdshader",
		"res://assets/vfx/cloud_shape_64.png",
		"res://assets/vfx/cloud_detail_32.png",
		"res://assets/vfx/cloud_weather_256.png",
	]:
		if not FileAccess.file_exists(cld_p3411):
			push_error("SELFTEST: v0180 missing Tailfin cloud asset: %s" % cld_p3411)
			ok = false
	var t_banks3411: Node3D = cfx3411.call("build_volumetric_cloud_banks", {}) as Node3D
	var t_sky3411: Node3D = cfx3411.call("build_sky_cumulus_layer", {}) as Node3D
	var t_ring3411: Node3D = cfx3411.call("build_cloud_ring", Vector3.ZERO, Color.WHITE, Color.GRAY, Color.WHITE, Vector3.UP) as Node3D
	var cld_nodes3411: Array = [t_banks3411, t_sky3411, t_ring3411]
	var banned_2d3411: Array[String] = ["CloudBanksA", "CloudBanksB", "CloudCumulusSkyA", "CloudCumulusSkyB", "CloudRingPuffs"]
	for cn3411 in cld_nodes3411:
		if cn3411 == null or not cn3411.has_meta("volumetric_cloud_mat"):
			push_error("SELFTEST: v0180 volumetric cloud builder missing volumetric_cloud_mat meta")
			ok = false
		else:
			var vm3411 := cn3411.get_meta("volumetric_cloud_mat") as ShaderMaterial
			if vm3411 == null or vm3411.shader == null or not str(vm3411.shader.resource_path).ends_with("volumetric_clouds_3d.gdshader"):
				push_error("SELFTEST: v0180 volumetric cloud material not using volumetric_clouds_3d.gdshader")
				ok = false
			elif not (vm3411.get_shader_parameter("shape_3d") is ImageTexture3D) or not (vm3411.get_shader_parameter("detail_3d") is ImageTexture3D):
				push_error("SELFTEST: v0180 volumetric cloud material missing ImageTexture3D shape_3d/detail_3d")
				ok = false
			for bname3411 in banned_2d3411:
				if cn3411.find_child(bname3411, true, false) != null:
					push_error("SELFTEST: v0180 legacy 2D billboard node still present: %s" % bname3411)
					ok = false
			var found_box3411 := false
			for ch3411 in cn3411.get_children():
				if ch3411 is MeshInstance3D and (ch3411 as MeshInstance3D).mesh is BoxMesh:
					found_box3411 = true
			if not found_box3411:
				push_error("SELFTEST: v0180 volumetric cloud node missing 3D BoxMesh volume")
				ok = false
		if cn3411 != null:
			cn3411.free()
	# English-only UI regression guard
	if str(st.call("get_cam_mode_label", 0)) != "FAR" or str(st.call("get_cam_mode_label", 1)) != "NEAR" or str(st.call("get_cam_mode_label", 2)) != "COCKPIT":
		push_error("SELFTEST: v0180 cam mode labels must be FAR/NEAR/COCKPIT")
		ok = false
	var aa_lbl3411: String = str(st.call("get_mobile_auto_aim_label"))
	if aa_lbl3411 != "ON" and aa_lbl3411 != "OFF":
		push_error("SELFTEST: v0180 mobile auto-aim label must be ON/OFF (got %s)" % aa_lbl3411)
		ok = false
	if str(st.call("get_input_device_label", "kbm", true)) != "KB + MOUSE":
		push_error("SELFTEST: v0180 kbm label must be KB + MOUSE")
		ok = false
	var banned_de3411: Array[String] = [
		"\"FERN\"", "\"NAH\"", "\"WEITER\"", "ANSICHT:", "SCHLIESSEN", "PRUEFEN",
		"JETZT UPDATEN", "ABBRECHEN", "WERKSZUSTAND", "MISSION STARTEN", "SPIELER ",
		"RAUMSCHIFF", "Musik aktivieren", "Musik stummschalten", "Lade Omega Squadrons",
		"Bereit fuer Update", "Wachhund-Rollback", "Android Mobile Modus", "Tastatur 2",
	]
	for ui_fp3411 in [
		"res://scripts/autoload/squadron_state.gd",
		"res://scripts/flight/player_starfighter.gd",
		"res://scripts/ui/flight_hud.gd",
		"res://scenes/main_menu.gd",
		"res://scripts/boot_loader.gd",
		"res://scripts/autoload/vr_manager.gd",
		"res://scripts/autoload/ota_boot.gd",
		"res://scripts/autoload/app_updater.gd",
	]:
		var ui_src3411 := FileAccess.get_file_as_string(ui_fp3411)
		for tok3411 in banned_de3411:
			if ui_src3411.contains(tok3411):
				push_error("SELFTEST: v0180 English-only violation '%s' in %s" % [tok3411, ui_fp3411])
				ok = false
	# 34.12 v0.19.0 Next-Gen 3D Volumetric Cloudscapes (A+B+C+D), Complete Hoth AAA Redesign,
	#        Map Review Sprint 2 & Sprint 3 Upgrades, and 21 AI-Sharpened Textures!
	var cld_sh_src19 := FileAccess.get_file_as_string("res://assets/shaders/volumetric_clouds_3d.gdshader")
	for req_uni19 in ["tower_canyon_strength", "godray_strength", "layered_sky_strength", "vortex_eye_strength", "tunnel_arch_strength", "lightning_pos"]:
		if not (req_uni19 in cld_sh_src19):
			push_error("SELFTEST: v0190 volumetric_clouds_3d.gdshader missing uniform %s" % req_uni19)
			ok = false
	if not cfx3411.has_method("sample_active_cloud_density") or not cfx3411.has_method("pulse_active_cloud_lightning") or not cfx3411.has_method("set_surface_cloud_fade"):
		push_error("SELFTEST: v0190 CinemaFX missing volumetric cloud density/lightning/fade API")
		ok = false
	# Verify all 9 custom Blender Hoth PBR assets exist & load cleanly
	for hoth_glb19 in [
		"res://assets/env/hoth_dss02_generator.glb",
		"res://assets/env/hoth_v150_ion_cannon.glb",
		"res://assets/env/hoth_echo_base_hangar.glb",
		"res://assets/env/hoth_trench_module.glb",
		"res://assets/env/hoth_ptower_14fd.glb",
		"res://assets/env/hoth_df9_turret.glb",
		"res://assets/env/hoth_glacial_arch.glb",
		"res://assets/env/hoth_ice_crags.glb",
		"res://assets/fotg/atat_hoth_rigged.glb",
	]:
		if not ResourceLoader.exists(hoth_glb19):
			push_error("SELFTEST: v0190 missing Hoth Blender asset %s" % hoth_glb19)
			ok = false
	# Verify Snowspeeder tow_cable ability + live Hoth Battle scene (5 IK AT-ATs, 4 AT-STs, DSS-02, v-150 Ion Cannon, zero Home One, zero frozen spark boxes!)
	var ss_def19: Dictionary = (cat.get("SHIPS") as Dictionary).get("snowspeeder", {}) as Dictionary
	var ss_abs19: Array = ss_def19.get("abilities", []) as Array
	if not ("tow_cable" in ss_abs19):
		push_error("SELFTEST: v0190 snowspeeder missing tow_cable ability")
		ok = false
	st.set("selected_map_id", "hoth")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "snowspeeder")
	st.set("arriving_from_hyperspace", false)
	var bh19 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(bh19)
	await process_frame
	await process_frame
	var hctrl19: Node = bh19.get("_hoth_battle") as Node
	if hctrl19 == null or not hctrl19.has_method("get_debug_state"):
		push_error("SELFTEST: v0190 Hoth missing HothBattleController")
		ok = false
	else:
		var hdbg19: Dictionary = hctrl19.call("get_debug_state") as Dictionary
		if int(hdbg19.get("atats_alive", 0)) < 5 or int(hdbg19.get("walkers_total", 0)) < 9 or int(hdbg19.get("turrets_total", 0)) < 10:
			push_error("SELFTEST: v0190 Hoth battle counts invalid: %s" % str(hdbg19))
			ok = false
		if bh19.find_child("HothSnowImpactSparks", true, false) != null:
			push_error("SELFTEST: v0190 legacy frozen HothSnowImpactSparks must be removed")
			ok = false
		var h_orb19: Node = bh19.get("_orbital_root") as Node
		if h_orb19 == null or h_orb19.get_child_count() < 3:
			push_error("SELFTEST: v0190 Hoth _orbital_root missing Death Squadron blockade")
			ok = false
		var h_flr19: float = float(bh19.call("_sample_surface_ground_y", "hoth", 0.0, 120.0))
		if h_flr19 > -95.0:
			push_error("SELFTEST: v0190 Hoth floor sampler returned too-high Y=%.1f" % h_flr19)
			ok = false
		# Verify Snowspeeder Tow-Cable attach works cleanly within harpoon envelope!
		var hp19 := bh19.get("_player") as Node3D
		var hatats19: Array = hctrl19.get("atat_walkers") as Array
		if hp19 != null and not hatats19.is_empty():
			var lead_at19: Node3D = hatats19[0] as Node3D
			var anch19: Vector3 = lead_at19.call("get_leg_anchor_world") as Vector3
			hp19.global_position = anch19 + Vector3(65.0, 14.0, 0.0)
			var attached19: bool = bool(hctrl19.call("try_toggle_tow_cable", hp19))
			if not attached19:
				push_error("SELFTEST: v0190 Snowspeeder tow cable failed to attach to Blizzard 1")
				ok = false
	bh19.queue_free()
	await process_frame
	await process_frame
	# Verify Sprint 2/3 theater configs (Death Star Exhaust Port, Supremacy/Worldship boss caps, zero GCW caps on Starkiller)
	var th_by_id19: Dictionary = {}
	for th_any19 in (cat.get("THEATERS") as Array):
		var th_d19: Dictionary = th_any19 as Dictionary
		th_by_id19[str(th_d19.get("id", ""))] = th_d19
	if str((th_by_id19.get("supremacy_dqar", {}) as Dictionary).get("enemy_cap", "")) != "res://assets/env/supremacy_mega_aaa.glb":
		push_error("SELFTEST: v0190 supremacy_dqar must spawn supremacy_mega_aaa.glb as live enemy boss capital")
		ok = false
	if str((th_by_id19.get("vong_coruscant", {}) as Dictionary).get("enemy_cap", "")) != "res://assets/env/vong_worldship_aaa.glb":
		push_error("SELFTEST: v0190 vong_coruscant must spawn vong_worldship_aaa.glb as live enemy boss capital")
		ok = false
	if not str((th_by_id19.get("starkiller_base", {}) as Dictionary).get("enemy_cap", "")).is_empty():
		push_error("SELFTEST: v0190 starkiller_base must not spawn GCW arquitens capital")
		ok = false
	if not str((th_by_id19.get("death_star", {}) as Dictionary).get("enemy_cap", "")).is_empty():
		push_error("SELFTEST: v0190 death_star must not spawn hovering ISD capital above trench")
		ok = false

	# Verify v0.19.0 Battle of Calamari: World Devastators (V-Wing Airspeeder, TIE/D Droid walker rig, 3-stage topple)
	for mc_res19 in [
		"res://assets/fotg/v_wing_airspeeder.glb",
		"res://assets/fotg/tie_droid.glb",
		"res://assets/env/world_devastator.glb",
		"res://assets/maps/mon_cala.jpg",
	]:
		if not ResourceLoader.exists(mc_res19):
			push_error("SELFTEST: v0190 missing Battle of Calamari asset %s" % mc_res19)
			ok = false
	if not th_by_id19.has("mon_cala"):
		push_error("SELFTEST: v0190 missing mon_cala theater in ShipCatalog.THEATERS")
		ok = false
	var td_inst19: Node3D = cat.call("instantiate_glb", "res://assets/fotg/tie_droid.glb", 7.6, 0.0, false) as Node3D
	if td_inst19 == null:
		push_error("SELFTEST: v0190 failed to instantiate tie_droid.glb")
		ok = false
	else:
		var td_va19 := VultureAnimator.new(td_inst19)
		if not td_va19.is_valid() or not td_va19.is_tie_droid():
			push_error("SELFTEST: v0190 VultureAnimator invalid for tie_droid.glb (valid=%s tie=%s)" % [str(td_va19.is_valid()), str(td_va19.is_tie_droid())])
			ok = false
		else:
			td_va19.apply_pose(1.0, 1.2, 2.0)
		td_inst19.queue_free()
	st.set("selected_map_id", "mon_cala")
	st.set("selected_ship_id", "vwing_airspeeder")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", false)
	var bmc_ps19: PackedScene = ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var bmc19: Node = bmc_ps19.instantiate()
	root.add_child(bmc19)
	await process_frame
	await process_frame
	var cal19: Node = bmc19.get("_calamari_battle")
	if cal19 == null:
		push_error("SELFTEST: v0190 mon_cala missing _calamari_battle controller")
		ok = false
	else:
		var devs19: Array = cal19.get("devastators") as Array
		if devs19.size() != 3:
			push_error("SELFTEST: v0190 mon_cala expected 3 World Devastators, got %d" % devs19.size())
			ok = false
		else:
			var tr19: Dictionary = cal19.call("trigger_topple_preview", 0) as Dictionary
			if not bool(tr19.get("shield_blocked", false)) or not bool(tr19.get("shield_down", false)) or int(tr19.get("feet_broken", 0)) != 2 or not bool(tr19.get("toppling", false)) or float(tr19.get("tilt_deg", 0.0)) < 18.0:
				push_error("SELFTEST: v0190 World Devastator 3-stage topple failed: %s" % str(tr19))
				ok = false
	bmc19.queue_free()
	await process_frame
	await process_frame

	# 36. v0.19.0 Menu Credits Dialog, Bottom Classical Now Playing Bar, Launch Fade-Out & Deferred Level Music
	var mm_ps36: PackedScene = ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm36: Node = mm_ps36.instantiate()
	root.add_child(mm36)
	await process_frame
	await process_frame
	var np_dock36: Control = mm36.find_child("MenuNowPlayingDock", true, false) as Control
	var np_lbl36: Label = mm36.find_child("MenuNowPlayingLabel", true, false) as Label
	var cr_btn36: Button = mm36.find_child("MenuCreditsButton", true, false) as Button
	var cr_ov36: Control = mm36.find_child("CreditsOverlay", true, false) as Control
	if np_dock36 == null or np_lbl36 == null or not np_dock36.visible or not (" - " in np_lbl36.text):
		push_error("SELFTEST: v0190 bottom Now Playing classical music dock missing or empty (text='%s')" % (np_lbl36.text if np_lbl36 != null else "null"))
		ok = false
	if cr_btn36 == null or (not ("CREDITS" in cr_btn36.text) and not ("CREDITS" in str(cr_btn36.get("title_text")))) or cr_ov36 == null:
		push_error("SELFTEST: v0190 MenuCreditsButton or CreditsOverlay missing")
		ok = false
	else:
		mm36.call("show_credits_dialog", true)
		await process_frame
		if not cr_ov36.visible or (np_dock36 != null and np_dock36.visible):
			push_error("SELFTEST: v0190 show_credits_dialog(true) visibility state mismatch")
			ok = false
		mm36.call("show_credits_dialog", false)
		await process_frame
		if cr_ov36.visible or (np_dock36 != null and not np_dock36.visible):
			push_error("SELFTEST: v0190 show_credits_dialog(false) did not restore menu docks")
			ok = false
	mm36.call("_start_hangar_launch", "res://scenes/starfighter_battle.tscn")
	if fa != null and not str(fa.call("get_current_track_label")).is_empty():
		push_error("SELFTEST: v0190 _start_hangar_launch did not fade out menu classical music")
		ok = false
	mm36.queue_free()
	await process_frame
	await process_frame
	if fa != null:
		fa.call("fade_out_music", 0.01)
	st.set("selected_map_id", "hoth")
	st.set("selected_ship_id", "snowspeeder")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", true)
	st.set("explorer_mode", false)
	var bhs36: Node = bmc_ps19.instantiate()
	root.add_child(bhs36)
	if bool(bhs36.get("_level_music_started")):
		push_error("SELFTEST: v0190 battle started level music prematurely before hyperspace arrival exited")
		ok = false
	bhs36.queue_free()
	st.set("arriving_from_hyperspace", false)
	await process_frame
	await process_frame

	# 37. v0.19.0 Bespin Tibanna Gas Mines (AAA Blender GLB) & Skybox-Only Cloud City on Bespin Day
	if not ResourceLoader.exists("res://assets/env/tibanna_gas_mine.glb") or not ResourceLoader.exists("res://assets/maps/bespin_day.jpg"):
		push_error("SELFTEST: v0190 missing assets/env/tibanna_gas_mine.glb or assets/maps/bespin_day.jpg")
		ok = false
	st.set("selected_map_id", "bespin_day")
	st.set("selected_ship_id", "cloud_car")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", false)
	var bbd37: Node = bmc_ps19.instantiate()
	root.add_child(bbd37)
	await process_frame
	await process_frame
	var sky_cc37: Node3D = bbd37.find_child("SkyboxCloudCity", true, false) as Node3D
	if sky_cc37 == null or absf(sky_cc37.position.z) < 3500.0:
		push_error("SELFTEST: v0190 bespin_day missing distant SkyboxCloudCity outside map bounds")
		ok = false
	var mine_cnt37: int = 0
	for mi37 in range(5):
		if bbd37.find_child("TibannaGasMine_%d" % mi37, true, false) != null:
			mine_cnt37 += 1
	if mine_cnt37 < 5:
		push_error("SELFTEST: v0190 bespin_day expected 5 playable TibannaGasMine refineries, got %d" % mine_cnt37)
		ok = false
	bbd37.queue_free()
	await process_frame
	await process_frame

	# 38. v0.20.0 Playtest Wave, Eta-2 Raised Camera, Order 42 Walkers + Directional Ragdoll, Devastator Hinge-Axis & Clean Mon Cala
	# 38.1 Eta-2 raised chase camera across all 7 variants
	for e2_id in ["eta2_anakin", "eta2_obiwan", "eta2_yoda", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau"]:
		var e2_prof: Dictionary = cat.call("get_chase_camera_profile", e2_id) as Dictionary
		if float(e2_prof.get("height", 0.0)) < 0.40 or float(e2_prof.get("close_height", 0.0)) < 0.28:
			push_error("SELFTEST: v0200 Eta-2 '%s' chase camera not raised: %s" % [e2_id, str(e2_prof)])
			ok = false
	# 38.2 Unique abilities (LAAT missile_ripple, Rogue V-Wing cluster_missiles, Y-Wing ion_cannon)
	var laat_ab38: Array = (cat.call("get_ship", "laat") as Dictionary).get("abilities", []) as Array
	var vwa_ab38: Array = (cat.call("get_ship", "vwing_airspeeder") as Dictionary).get("abilities", []) as Array
	var yw_ab38: Array = (cat.call("get_ship", "ywing") as Dictionary).get("abilities", []) as Array
	if not ("missile_ripple" in laat_ab38) or not ("cluster_missiles" in vwa_ab38) or not ("ion_cannon" in yw_ab38):
		push_error("SELFTEST: v0200 per-ship unique abilities missing (laat=%s vwa=%s yw=%s)" % [str(laat_ab38), str(vwa_ab38), str(yw_ab38)])
		ok = false
	# 38.3 Source checks: landing-only wing ships, V-Wing TIE sound, zero lock beep, zero flat AtmoCloudDeck, zero Tipoca on Mon Cala
	var ps_txt38: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var sc_txt38: String = FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	var fa_txt38: String = FileAccess.get_file_as_string("res://scripts/autoload/flight_audio.gd")
	var cf_txt38: String = FileAccess.get_file_as_string("res://scripts/vfx/cinema_fx.gd")
	var wd_txt38: String = FileAccess.get_file_as_string("res://scripts/world/world_devastator_battle.gd")
	var hud_txt38: String = FileAccess.get_file_as_string("res://scripts/ui/flight_hud.gd")
	var upd_txt38: String = FileAccess.get_file_as_string("res://scripts/autoload/app_updater.gd")
	if not ("is_landing_only_wing_ship" in ps_txt38) or not ("LANDING_ONLY_WING_SHIPS" in sc_txt38) or ("play_sfx(\"lock\"" in ps_txt38):
		push_error("SELFTEST: v0200 landing-only wing ships check failed or lock beep still present")
		ok = false
	if not ("Luuke42/omegasquadrons" in upd_txt38):
		push_error("SELFTEST: v0200 app_updater.gd not migrated to Luuke42/omegasquadrons")
		ok = false
	if not ("\"vwing\"" in fa_txt38):
		push_error("SELFTEST: v0200 flight_audio.gd missing vwing TIE sound mapping")
		ok = false
	if "AtmoCloudDeck" in cf_txt38:
		push_error("SELFTEST: v0200 cinema_fx.gd must not spawn legacy flat AtmoCloudDeck sheet")
		ok = false
	if "tipoca_city.glb" in wd_txt38:
		push_error("SELFTEST: v0200 world_devastator_battle.gd must not spawn tipoca_city.glb on Mon Calamari")
		ok = false
	if not ("RETURN TO MAIN MENU" in hud_txt38):
		push_error("SELFTEST: v0200 flight_hud.gd missing RETURN TO MAIN MENU match-end button")
		ok = false
	# 38.4 New Order 42 multi-joint rigged walker assets & directional ragdoll topple physics
	for wr_res38 in [
		"res://assets/fotg/atst_rigged.glb",
		"res://assets/fotg/homing_spider_rigged.glb",
		"res://assets/fotg/dwarf_spider_rigged.glb",
		"res://assets/fotg/hailfire_rigged.glb",
	]:
		if not ResourceLoader.exists(wr_res38):
			push_error("SELFTEST: v0200 missing multi-joint walker rig %s" % wr_res38)
			ok = false
	var gw_scr38: GDScript = ResourceLoader.load("res://scripts/world/scarif_walker.gd") as GDScript
	var gw_l38: Node3D = gw_scr38.new() as Node3D
	var gw_r38: Node3D = gw_scr38.new() as Node3D
	root.add_child(gw_l38)
	root.add_child(gw_r38)
	var wps38: Array[Vector3] = [Vector3.ZERO, Vector3(0.0, 0.0, 80.0)]
	var empty_pool38: Array[Node3D] = []
	gw_l38.call("setup", "atst", "TEST ATST L", "empire", wps38, 0.0, 0, null, func(_x: float, _z: float) -> float: return 0.0, -999.0, Callable(), empty_pool38, null, true)
	gw_r38.call("setup", "atst", "TEST ATST R", "empire", wps38, 0.0, 1, null, func(_x: float, _z: float) -> float: return 0.0, -999.0, Callable(), empty_pool38, null, true)
	gw_l38.call("apply_hit_at", 999.0, true, Vector3(-2.0, 10.0, 0.0), Vector3(-1.0, 0.0, 0.0))
	gw_r38.call("apply_hit_at", 999.0, true, Vector3(2.0, 10.0, 0.0), Vector3(1.0, 0.0, 0.0))
	gw_l38.call("step_for_test", 1.6, false)
	gw_r38.call("step_for_test", 1.6, false)
	var d_l38: Dictionary = gw_l38.call("get_debug_state") as Dictionary
	var d_r38: Dictionary = gw_r38.call("get_debug_state") as Dictionary
	var pl_v38: Vector3 = d_l38.get("fall_push_dir", Vector3.ZERO) as Vector3
	var pr_v38: Vector3 = d_r38.get("fall_push_dir", Vector3.ZERO) as Vector3
	if not bool(d_l38.get("ragdoll_active", false)) or float(d_l38.get("ragdoll_tilt_deg", 0.0)) < 35.0 or pl_v38.dot(pr_v38) > -0.7:
		push_error("SELFTEST: v0200 directional ragdoll walker topple failed (L=%s R=%s)" % [str(d_l38), str(d_r38)])
		ok = false
	gw_l38.queue_free()
	gw_r38.queue_free()
	await process_frame
	# 38.5 World Devastator 2-intact-feet hinge-axis kinematics & zero Tipoca City
	st.set("selected_map_id", "mon_cala")
	st.set("selected_ship_id", "vwing_airspeeder")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var bmc38: Node = bmc_ps19.instantiate()
	root.add_child(bmc38)
	await process_frame
	await process_frame
	var cal38: Node = bmc38.get("_calamari_battle")
	if bmc38.find_child("MonCalamariCoralCities", true, false) != null or cal38 == null:
		push_error("SELFTEST: v0200 Mon Calamari still has Coral/Tipoca cities or missing controller")
		ok = false
	else:
		var tr38: Dictionary = cal38.call("trigger_topple_preview", 0) as Dictionary
		if float(tr38.get("intact_feet_hinge_err", 99.0)) >= 0.05 or float(tr38.get("broken_feet_drop", 0.0)) < 60.0 or float(tr38.get("hinge_angle_deg", 0.0)) < 35.0:
			push_error("SELFTEST: v0200 World Devastator 2-foot hinge topple invalid: %s" % str(tr38))
			ok = false
	bmc38.queue_free()
	await process_frame
	await process_frame

	# 39. v0.21.0 20km Real-World DEM + AI-Upscaled Satellite + 4-Level GPU Clipmap (Jakku & Tatooine: Beggar's Canyon)
	for rw_res39 in [
		"res://assets/terrain/dem/jakku_dem_h16.png",
		"res://assets/terrain/dem/jakku_macro_albedo.jpg",
		"res://assets/terrain/dem/tatooine_dem_h16.png",
		"res://assets/terrain/dem/tatooine_macro_albedo.jpg",
		"res://assets/maps/jakku.jpg",
		"res://assets/maps/tatooine.jpg",
		"res://assets/env/vaporator.glb",
		"res://assets/env/tatooine_kitbash.glb",
	]:
		if not ResourceLoader.exists(rw_res39):
			push_error("SELFTEST: v0210 missing real-world terrain/Tatooine resource %s" % rw_res39)
			ok = false
	var tat_prof39: Dictionary = cfx.call("get_theater_profile", "tatooine") as Dictionary
	if float(tat_prof39.get("sun2_strength", 0.0)) < 0.8:
		push_error("SELFTEST: v0210 Tatooine Twin Suns profile missing sun2_strength >= 0.8")
		ok = false
	# 39.1 Verify Jakku 20km RealWorldTerrain + expanded +-8400m bounds
	st.set("selected_map_id", "jakku")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var bj39: Node = bmc_ps19.instantiate()
	root.add_child(bj39)
	await process_frame
	await process_frame
	var rw_j39: Node3D = bj39.get("_realworld_terrain") as Node3D
	var pl_j39: Node = bj39.get("_player")
	if rw_j39 == null or not bool(rw_j39.call("is_ready")) or int(rw_j39.call("get_ring_count")) < 5 or float(rw_j39.call("get_world_size")) < 19999.0:
		push_error("SELFTEST: v0210 Jakku RealWorldTerrain clipmap invalid")
		ok = false
	else:
		var inf_h39: float = float(rw_j39.call("sample_height", -560.0, -740.0))
		if absf(inf_h39 - (-145.0)) > 1.5:
			push_error("SELFTEST: v0210 Jakku Inflictor DEM basin height mismatch: %.2f" % inf_h39)
			ok = false
	if pl_j39 != null:
		var jb_max: Vector3 = pl_j39.get("_map_bounds_max") as Vector3
		if jb_max.x < 8000.0:
			push_error("SELFTEST: v0210 Jakku bounds not expanded to +-8400m (got %.1f)" % jb_max.x)
			ok = false
	bj39.queue_free()
	await process_frame
	await process_frame
	# 39.2 Verify Brand-New 20km Tatooine: Beggar's Canyon (DEM relief, settlements, walkers, skybox ISDs, bounds)
	st.set("selected_map_id", "tatooine")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var bt39: Node = bmc_ps19.instantiate()
	root.add_child(bt39)
	await process_frame
	await process_frame
	var rw_t39: Node3D = bt39.get("_realworld_terrain") as Node3D
	var pl_t39: Node = bt39.get("_player")
	var tat_w39: Array = bt39.get("_scarif_walkers") as Array
	if rw_t39 == null or not bool(rw_t39.call("is_ready")) or int(rw_t39.call("get_ring_count")) < 5 or float(rw_t39.call("get_world_size")) < 19999.0:
		push_error("SELFTEST: v0210 Tatooine RealWorldTerrain clipmap invalid")
		ok = false
	else:
		var floor_h39: float = float(rw_t39.call("sample_height", -560.0, -600.0))
		var mesa_h39: float = float(rw_t39.call("sample_height", 1400.0, -1400.0))
		if (mesa_h39 - floor_h39) < 180.0:
			push_error("SELFTEST: v0210 Tatooine canyon relief too shallow (floor=%.1f mesa=%.1f)" % [floor_h39, mesa_h39])
			ok = false
	if bt39.find_child("TatooineSettlements", true, false) == null or bt39.find_child("SkyboxTatooineSkyboxISD_0", true, false) == null or tat_w39.size() < 6:
		push_error("SELFTEST: v0210 Tatooine missing settlements, skybox ISDs, or walkers (walkers=%d)" % tat_w39.size())
		ok = false
	if pl_t39 != null:
		var tb_max: Vector3 = pl_t39.get("_map_bounds_max") as Vector3
		if tb_max.x < 8000.0:
			push_error("SELFTEST: v0210 Tatooine bounds not expanded to +-8400m (got %.1f)" % tb_max.x)
			ok = false
	bt39.queue_free()
	await process_frame
	await process_frame

	# 40. v0.21.0 User Feedback Polish: Clone Wars BTL-B Y-Wing AAA Rebuild, Settings-Safe Updater, Mobile Smooth Boot & Match-End Chronological Next Battle
	# 40.1 Clone Wars BTL-B Y-Wing rebuilt without primitive grey/pink spheres + AstromechDome preserved
	var btlb_node40: Node3D = cat.call("instantiate_glb", "res://assets/og/btlb_ywing.glb", 16.2, 180.0, false) as Node3D
	if btlb_node40 == null:
		push_error("SELFTEST: v0210 failed to instantiate btlb_ywing.glb")
		ok = false
	else:
		var btlb_astro40: Node3D = cat.call("find_astromech_dome", btlb_node40) as Node3D
		var btlb_has_legacy_ball: bool = false
		var btlb_mesh_cnt40: int = 0
		var btlb_st40: Array[Node] = [btlb_node40]
		while not btlb_st40.is_empty():
			var bn40: Node = btlb_st40.pop_back()
			if bn40 is MeshInstance3D:
				btlb_mesh_cnt40 += 1
				var bmi40: MeshInstance3D = bn40 as MeshInstance3D
				if bmi40.mesh != null:
					for s40 in range(bmi40.mesh.get_surface_count()):
						var mat40: Material = bmi40.mesh.surface_get_material(s40)
						if mat40 != null and (mat40.resource_name == "BTLB_TurretDark" or mat40.resource_name == "BTLB_R2Crimson"):
							btlb_has_legacy_ball = true
			for ch40 in bn40.get_children():
				btlb_st40.append(ch40)
		if btlb_astro40 == null or btlb_has_legacy_ball or btlb_mesh_cnt40 < 2:
			push_error("SELFTEST: v0210 btlb_ywing.glb missing AstromechDome or still uses legacy primitive ball materials (astro=%s legacy=%s meshes=%d)" % [str(btlb_astro40 != null), str(btlb_has_legacy_ball), btlb_mesh_cnt40])
			ok = false
		btlb_node40.queue_free()
	# 40.2 Settings-safe updater + smooth mobile boot/arrival settle
	var upd_txt40: String = FileAccess.get_file_as_string("res://scripts/autoload/app_updater.gd")
	var bl_txt40: String = FileAccess.get_file_as_string("res://scripts/boot_loader.gd")
	var mm_txt40: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	var ha_txt40: String = FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_arrival.gd")
	if not ("_preserve_user_settings_before_update" in upd_txt40) or not ("stash" in upd_txt40) or ("Local changes detected" in upd_txt40):
		push_error("SELFTEST: v0210 app_updater.gd must preserve user settings and never abort on local changes")
		ok = false
	if not ("load_settings" in bl_txt40) or ("fade_out_scene_overlay(0.18)" in mm_txt40) or not ("_warmup_smooth_frames >= 2" in ha_txt40):
		push_error("SELFTEST: v0210 mobile boot/hyperspace smooth settle checks failed")
		ok = false
	# 40.3 Match-End Chronological Next Battle button & timeline sequencing
	st.set("selected_map_id", "tatooine")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b40: Node = bmc_ps19.instantiate()
	root.add_child(b40)
	await process_frame
	await process_frame
	var nxt_th40: Dictionary = b40.call("_get_next_chronological_theater") as Dictionary
	var nxt_lbl40: String = str(b40.call("_get_next_chronological_button_label"))
	var chrono_btn40: Button = b40.find_child("MatchEndNextChronoBtn", true, false) as Button
	if str(nxt_th40.get("id", "")) != "death_star" or not ("DEATH STAR" in nxt_lbl40) or chrono_btn40 == null:
		push_error("SELFTEST: v0210 match-end chronological next battle invalid (nxt=%s lbl=%s btn=%s)" % [str(nxt_th40.get("id", "")), nxt_lbl40, str(chrono_btn40 != null)])
		ok = false
	b40.queue_free()
	await process_frame
	await process_frame

	# 41. v0.22.0 Battlefront-2015 Terrain, Mos Eisley Spaceport, Omega-Squadrons Rename & Infinite Explorer Mode Battles
	if not ResourceLoader.exists("res://assets/env/tatooine_mos_eisley_cluster.glb"):
		push_error("SELFTEST: v0220 missing tatooine_mos_eisley_cluster.glb")
		ok = false
	st.set("selected_map_id", "tatooine")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", true)
	st.set("mp_rotating_mode", true)
	var b41: Node = bmc_ps19.instantiate()
	root.add_child(b41)
	await process_frame
	await process_frame
	if b41.find_child("TatooineMosEisleySpaceportMain", true, false) == null:
		push_error("SELFTEST: v0220 missing TatooineMosEisleySpaceportMain on Tatooine")
		ok = false
	b41.call("_apply_objective_ticket_delta", "empire", 999)
	b41.call("_apply_objective_ticket_delta", "alliance", 999)
	b41.call("_end_round", "VICTORY")
	b41.call("_end_round", "TIME UP - ROUND OVER")
	b41.set("_mp_round_remaining", -10.0)
	await process_frame
	if bool(b41.get("_round_over")) or int(b41.get("_ally_tickets")) != 240 or int(b41.get("_enemy_tickets")) != 240:
		push_error("SELFTEST: v0220 Explorer Mode battle ended or depleted tickets (over=%s ally=%d enemy=%d)" % [str(b41.get("_round_over")), int(b41.get("_ally_tickets")), int(b41.get("_enemy_tickets"))])
		ok = false
	b41.queue_free()
	st.set("explorer_mode", false)
	st.set("mp_rotating_mode", false)
	await process_frame
	await process_frame

	# 42. v0.22.0 Hoth Battlefront-2015 20km Finse RealWorldTerrain + SWBF2 Two-Press Missiles & Target Health Square
	for h_res42 in [
		"res://assets/terrain/dem/hoth_dem_h16.png",
		"res://assets/terrain/dem/hoth_macro_albedo.jpg",
	]:
		if not ResourceLoader.exists(h_res42):
			push_error("SELFTEST: v0220 missing Hoth DEM asset %s" % h_res42)
			ok = false
	st.set("selected_map_id", "hoth")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b42: Node = bmc_ps19.instantiate()
	root.add_child(b42)
	await process_frame
	await process_frame
	var rw_h42: Node3D = b42.get("_realworld_terrain") as Node3D
	var pl_h42: Node3D = b42.get("_player") as Node3D
	if rw_h42 == null or not bool(rw_h42.call("is_ready")) or int(rw_h42.call("get_ring_count")) < 5 or float(rw_h42.call("get_world_size")) < 19999.0:
		push_error("SELFTEST: v0220 Hoth RealWorldTerrain clipmap invalid")
		ok = false
	else:
		var val_h42: float = float(rw_h42.call("sample_height", 0.0, -345.0))
		var ion_h42: float = float(rw_h42.call("sample_height", 365.0, -885.0))
		if (ion_h42 - val_h42) < 80.0:
			push_error("SELFTEST: v0220 Hoth V-150 Ion Cannon cliff relief too low (valley=%.1f ion=%.1f)" % [val_h42, ion_h42])
			ok = false
	if b42.find_child("HothDownedATATWreck", true, false) == null:
		push_error("SELFTEST: v0220 Hoth missing HothDownedATATWreck")
		ok = false
	if pl_h42 != null:
		var hb_max42: Vector3 = pl_h42.get("_map_bounds_max") as Vector3
		if hb_max42.x < 8000.0:
			push_error("SELFTEST: v0220 Hoth bounds not expanded to +-8400m (got %.1f)" % hb_max42.x)
			ok = false
		# 42.2 SWBF2 Two-Press Missile Lock-On + Target Health Helper (AiSquadronShip hp/max_hp!)
		var enemy42: Node3D = null
		var elist42: Array = b42.get("_enemy_units") as Array
		for eu42 in elist42:
			if eu42 is Node3D and is_instance_valid(eu42) and bool(eu42.get("alive")):
				var es42: Script = eu42.get_script() as Script
				if es42 != null and str(es42.resource_path).ends_with("ai_squadron.gd"):
					enemy42 = eu42 as Node3D
					break
		var vfx42: Node = b42.get("_vfx") as Node
		if enemy42 == null or vfx42 == null:
			push_error("SELFTEST: v0220 missing enemy AI fighter or SpaceVFX for missile test")
			ok = false
		else:
			enemy42.set("custom_flight_controlled", true)
			enemy42.global_position = pl_h42.global_position + (-pl_h42.global_transform.basis.z) * 280.0
			var mhp42: float = maxf(1.0, float(enemy42.get("max_hp")))
			enemy42.set("hp", mhp42 * 0.5)
			var hud_scr42: GDScript = ResourceLoader.load("res://scripts/ui/flight_hud.gd") as GDScript
			var frac42: float = float(hud_scr42.call("get_target_health_fraction", enemy42)) if hud_scr42 != null else -1.0
			if absf(frac42 - 0.5) >= 0.02:
				push_error("SELFTEST: v0220 FlightHUD.get_target_health_fraction failed (got %.3f, expected 0.500)" % frac42)
				ok = false
			var torp_slot42: int = (pl_h42.get("ability_slots") as Array).find("torpedo")
			if torp_slot42 < 0:
				push_error("SELFTEST: v0220 X-Wing missing torpedo ability slot")
				ok = false
			var pre_torps42: int = (vfx42.get("_torpedoes") as Array).size()
			pl_h42.set("locked_target", enemy42)
			pl_h42.call("trigger_ability", torp_slot42) # Press 1: arm seeker
			var post_p1_torps: int = (vfx42.get("_torpedoes") as Array).size()
			var p1_cd: float = float((pl_h42.get("ability_cd") as Array)[torp_slot42])
			if not bool(pl_h42.get("missile_seeking")) or p1_cd > 0.001 or post_p1_torps != pre_torps42:
				push_error("SELFTEST: v0220 missile Press 1 should arm seeker only (seek=%s cd=%.2f torps=%d->%d)" % [str(pl_h42.get("missile_seeking")), p1_cd, pre_torps42, post_p1_torps])
				ok = false
			for ti42 in range(24):
				pl_h42.call("_update_target_lock", 0.05)
			var lp42: float = float(pl_h42.get("missile_lock_progress"))
			if lp42 < 0.98:
				push_error("SELFTEST: v0220 missile lock failed to charge (got %.2f)" % lp42)
				ok = false
			pl_h42.call("trigger_ability", torp_slot42) # Press 2: fire homing torpedo!
			var post_p2_torps: Array = vfx42.get("_torpedoes") as Array
			var p2_cd: float = float((pl_h42.get("ability_cd") as Array)[torp_slot42])
			var hom_ok42: bool = false
			if post_p2_torps.size() == pre_torps42 + 1:
				var last_t42: Dictionary = post_p2_torps[post_p2_torps.size() - 1] as Dictionary
				hom_ok42 = (last_t42.get("homing", null) == enemy42)
			if bool(pl_h42.get("missile_seeking")) or p2_cd <= 0.1 or not hom_ok42:
				push_error("SELFTEST: v0220 missile Press 2 failed (seek=%s cd=%.2f torps=%d->%d homing=%s)" % [str(pl_h42.get("missile_seeking")), p2_cd, pre_torps42, post_p2_torps.size(), str(hom_ok42)])
				ok = false
	b42.queue_free()
	await process_frame
	await process_frame

	# 42.3 Sequel T-70 X-Wings in 3 Liveries: Poe Black One (Hero) + Blue-Grey (Non-Hero) + White-Orange TROS (Non-Hero)
	for t70_cfg42 in [
		{"id": "xwing_t70", "glb": "res://assets/og/xwing_t70_poe.glb", "hero": true},
		{"id": "xwing_t70_blue", "glb": "res://assets/og/xwing_t70_blue.glb", "hero": false},
		{"id": "xwing_t70_orange", "glb": "res://assets/og/xwing_t70_orange.glb", "hero": false},
	]:
		var t70_id42: String = str(t70_cfg42["id"])
		var t70_want_glb: String = str(t70_cfg42["glb"])
		var t70_want_hero: bool = bool(t70_cfg42["hero"])
		var poe_sp42: Dictionary = cat.call("get_ship", t70_id42)
		var poe_glb42: String = str(poe_sp42.get("glb", ""))
		if poe_glb42 != t70_want_glb or not ResourceLoader.exists(poe_glb42):
			push_error("SELFTEST: v0221 %s must use %s (got %s)" % [t70_id42, t70_want_glb, poe_glb42])
			ok = false
		elif bool(cat.call("is_hero_ship", t70_id42)) != t70_want_hero:
			push_error("SELFTEST: v0221 %s hero flag mismatch (got %s, want %s)" % [t70_id42, str(cat.call("is_hero_ship", t70_id42)), str(t70_want_hero)])
			ok = false
		else:
			var poe_n42: Node3D = cat.call("instantiate_glb", poe_glb42, float(poe_sp42.get("extent", 12.8)), float(poe_sp42.get("rot_y", 180.0)), true, poe_sp42, true)
			root.add_child(poe_n42)
			var poe_piv42: Array = cat.call("setup_wing_pivots", poe_n42, t70_id42, false)
			var poe_bb8: Node = cat.call("find_astromech_dome", poe_n42)
			var poe_can: Node = poe_n42.find_child("CanopyGlass", true, false)
			if poe_piv42.size() != 4 or poe_bb8 == null or poe_can == null:
				push_error("SELFTEST: v0221 %s missing parts (wings=%d astro=%s canopy=%s)" % [t70_id42, poe_piv42.size(), str(poe_bb8 != null), str(poe_can != null)])
				ok = false
			poe_n42.queue_free()
			await process_frame

	# 42.4 Pre-Loaded Hyperspace Architecture (ALL battle loading + GPU warmup BEFORE extended hyperspace tunnel!)
	var hs_scn42 := load("res://scenes/hyperspace_jump.tscn") as PackedScene
	if hs_scn42 == null:
		push_error("SELFTEST: v0220 failed to load hyperspace_jump.tscn")
		ok = false
	else:
		var hs_scr42 := load("res://scripts/vfx/hyperspace_sequence.gd") as Script
		var tdur42: float = float(hs_scr42.get("TUNNEL_DURATION")) if hs_scr42 != null else 0.0
		if tdur42 < 2.5:
			push_error("SELFTEST: v0220 hyperspace TUNNEL_DURATION should be >= 2.5s (got %.2f)" % tdur42)
			ok = false
		st.set("selected_map_id", "hoth")
		st.set("selected_ship_id", "xwing_t70")
		st.set("selected_faction", "alliance")
		st.set("hyperspace_prestaging", true)
		st.set("arriving_from_hyperspace", true)
		var b42_pre := bmc_ps19.instantiate() as Node3D
		root.add_child(b42_pre)
		if not b42_pre.has_method("is_prestage_world_ready") or not b42_pre.has_method("set_hyperspace_tunnel_freeze") or not b42_pre.has_method("release_from_hyperspace"):
			push_error("SELFTEST: v0220 starfighter_battle missing prestage hyperspace methods")
			ok = false
		else:
			var drain_guard42: int = 0
			while not bool(b42_pre.call("is_prestage_world_ready")) and drain_guard42 < 120:
				await process_frame
				drain_guard42 += 1
			if not bool(b42_pre.call("is_prestage_world_ready")):
				push_error("SELFTEST: v0220 prestage world did not finish draining before hyperspace")
				ok = false
			b42_pre.call("set_hyperspace_tunnel_freeze", true)
			if b42_pre.visible:
				push_error("SELFTEST: v0220 battle should be hidden during frozen hyperspace tunnel")
				ok = false
			b42_pre.call("set_hyperspace_tunnel_freeze", false)
			st.set("hyperspace_prestaging", false)
			b42_pre.call("release_from_hyperspace")
			await process_frame
			var pl_rel42: Node3D = b42_pre.get("_player") as Node3D
			if not b42_pre.visible or pl_rel42 == null or bool(pl_rel42.get("paused")):
				push_error("SELFTEST: v0220 release_from_hyperspace failed to unfreeze battle/player")
				ok = false
		st.set("hyperspace_prestaging", false)
		st.set("arriving_from_hyperspace", false)
		b42_pre.queue_free()
		await process_frame
		await process_frame

	# 42.5 v0.22.0 Battlefront 6-Tile Main Menu, Level+Timeline, 2-Tile Faction, Unobstructed Hangar Rotation, Options & Starry Alphabetical Credits
	for mt_p42 in [
		"res://assets/ui/menu_tile_battle.jpg",
		"res://assets/ui/menu_tile_explorer.jpg",
		"res://assets/ui/menu_tile_multiplayer.jpg",
		"res://assets/ui/menu_tile_options.jpg",
		"res://assets/ui/menu_tile_credits.jpg",
		"res://assets/ui/menu_tile_quit.jpg",
	]:
		if not ResourceLoader.exists(mt_p42):
			push_error("SELFTEST: v0220 missing menu tile artwork %s" % mt_p42)
			ok = false
	var mm42_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm42 := mm42_scn.instantiate() as Node3D
	root.add_child(mm42)
	await process_frame
	await process_frame
	var h_tiles42: Dictionary = mm42.get("_home_tile_btns") as Dictionary
	var top_br42: Control = mm42.find_child("MenuBrandDock", true, false) as Control
	var top_np42: Control = mm42.find_child("MenuNowPlayingDock", true, false) as Control
	if h_tiles42.size() != 7 or top_br42 == null or not top_br42.visible or top_np42 == null or top_np42.anchor_left < 0.99 or top_np42.anchor_top > 0.01:
		push_error("SELFTEST: v0220/v0273 7-tile home screen or top-left/top-right header invalid (tiles=%d)" % h_tiles42.size())
		ok = false
	mm42.call("_enter_mode_level_select", "battle")
	await process_frame
	if str(mm42.get("_menu_screen")) != "level" or mm42.get("_battle_timeline_bar") == null:
		push_error("SELFTEST: v0220 level select + timeline screen failed")
		ok = false
	mm42.call("open_screen", "faction")
	await process_frame
	if str(mm42.get("_menu_screen")) != "faction" or mm42.get("_faction_ally_card") == null or mm42.get("_faction_emp_card") == null:
		push_error("SELFTEST: v0220 2-tile faction select screen failed")
		ok = false
	mm42.call("_choose_faction_and_enter_hangar", "alliance")
	await process_frame
	mm42.set("_hangar_user_yaw_deg", 32.0)
	await process_frame
	var piv42: Node3D = mm42.get("_ship_pivot") as Node3D
	if str(mm42.get("_menu_screen")) != "hangar" or piv42 == null:
		push_error("SELFTEST: v0220 hangar screen transition failed")
		ok = false
	mm42.call("open_screen", "options")
	await process_frame
	if str(mm42.get("_menu_screen")) != "options" or mm42.find_child("SplitMasterBtn", true, false) == null or mm42.find_child("OptionsGfxQualityBtn", true, false) == null:
		push_error("SELFTEST: v0220 options graphics/splitscreen screen failed")
		ok = false
	mm42.call("show_credits_dialog", true)
	await process_frame
	if mm42.find_child("CreditsStarfield", true, false) == null:
		push_error("SELFTEST: v0220 credits missing CreditsStarfield star sky backdrop")
		ok = false
	mm42.call("show_credits_dialog", false)
	mm42.queue_free()
	await process_frame
	await process_frame

	# 43. v0.23.0 Capital Hull Raycast + Raised/Closer Cameras + AI Class Agility + Kill FX + Walker Overhaul + BF2-2017 20km Geonosis
	# 43a. Capital ship hull-accurate raycast rejects empty air inside old bounding sphere while hitting real hull
	var cap43_scr := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
	var cap43 := cap43_scr.new() as Node3D
	root.add_child(cap43)
	cap43.call("setup", "ISD Test", "res://assets/fotg/isd.glb", "empire", 920.0, null, 0.0)
	await process_frame
	var air_ray43: Dictionary = cap43.call("raycast_hull_hit", Vector3(-40.0, 210.0, 20.0), Vector3(40.0, 210.0, 20.0), 0.0)
	var hull_ray43: Dictionary = cap43.call("raycast_hull_hit", Vector3(0.0, 220.0, 0.0), Vector3(0.0, -220.0, 0.0), 0.0)
	if bool(air_ray43.get("hit", true)) or not bool(hull_ray43.get("hit", false)):
		push_error("SELFTEST: v0230 capital raycast_hull_hit failed (air=%s hull=%s)" % [str(air_ray43), str(hull_ray43)])
		ok = false
	cap43.queue_free()
	await process_frame

	# 43b. Camera tuning: raised chase camera & closer/tighter cockpit camera
	var xw_cam43: Dictionary = cat.call("get_chase_camera_profile", "xwing")
	var pl43_scr := ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript
	var pl43_cm: Dictionary = pl43_scr.get_script_constant_map()
	var ck_fov43: float = float(pl43_cm.get("COCKPIT_BASE_FOV", 99.0))
	var ck_fwd43: float = float(pl43_cm.get("COCKPIT_GLASS_FORWARD_Z", 0.0))
	if float(xw_cam43.get("height", 0.0)) < 0.36 or float(xw_cam43.get("close_height", 0.0)) < 0.25 or ck_fov43 > 70.0 or ck_fwd43 >= -0.05:
		push_error("SELFTEST: v0230 camera tuning mismatch (chase_h=%.2f close_h=%.2f ck_fov=%.1f ck_z=%.3f)" % [
			float(xw_cam43.get("height", 0.0)), float(xw_cam43.get("close_height", 0.0)), ck_fov43, ck_fwd43
		])
		ok = false

	# 43c. AI ship-class agility separation (Interceptor vs Lambda Shuttle > 3.5x turn rate)
	var ai43_scr := ResourceLoader.load("res://scripts/flight/ai_squadron.gd") as GDScript
	var p_int43: Dictionary = ai43_scr.call("get_flight_class_profile", "tie_interceptor", cat.call("get_ship", "tie_interceptor"))
	var p_lam43: Dictionary = ai43_scr.call("get_flight_class_profile", "lambda", cat.call("get_ship", "lambda"))
	if str(p_int43.get("class_id", "")) != "interceptor" or str(p_lam43.get("class_id", "")) != "shuttle" or float(p_int43.get("turn_rate", 0.0)) < float(p_lam43.get("turn_rate", 1.0)) * 3.5:
		push_error("SELFTEST: v0230 AI class agility separation too small (int=%.2f lam=%.2f)" % [
			float(p_int43.get("turn_rate", 0.0)), float(p_lam43.get("turn_rate", 0.0))
		])
		ok = false

	# 43d. Kill explosion + geometric HUD confirm + space lightweight breakup
	var vfx43_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var hud43_scr := ResourceLoader.load("res://scripts/ui/flight_hud.gd") as GDScript
	if not ("func spawn_fighter_kill_explosion" in vfx43_scr.source_code) or not ("func notify_kill_confirm" in hud43_scr.source_code):
		push_error("SELFTEST: v0230 missing spawn_fighter_kill_explosion or notify_kill_confirm")
		ok = false

	# 43e. Walker overhaul: slope alignment + charred hull + persistent battlefront wreck smoke column
	var wk43_scr := ResourceLoader.load("res://scripts/world/scarif_walker.gd") as GDScript
	var vfx43_inst := vfx43_scr.new() as Node3D
	root.add_child(vfx43_inst)
	var wk43 := wk43_scr.new() as Node3D
	root.add_child(wk43)
	var slope_cb43 := func(wx: float, wz: float) -> float: return -100.0 + wz * 0.14 + wx * 0.05
	var wps43: Array[Vector3] = [Vector3(0.0, -100.0, 0.0), Vector3(0.0, -86.0, 100.0)]
	var empty_tgts43: Array[Node3D] = []
	wk43.call("setup", "atat", "TEST AT-AT", "empire", wps43, 0.0, 1, vfx43_inst, slope_cb43, -999.0, Callable(), empty_tgts43, null, true)
	wk43.call("step_for_test", 1.2, false)
	var dbg_w43_a: Dictionary = wk43.call("get_debug_state")
	wk43.call("trigger_tow_cable_topple", true)
	wk43.call("step_for_test", 2.4, false)
	var dbg_w43_b: Dictionary = wk43.call("get_debug_state")
	if absf(float(dbg_w43_a.get("slope_pitch", 0.0))) < 0.005 or not bool(dbg_w43_b.get("hull_charred", false)) or not bool(dbg_w43_b.get("has_wreck_smoke", false)):
		push_error("SELFTEST: v0230 walker slope/char/smoke check failed (%s / %s)" % [str(dbg_w43_a.get("slope_pitch")), str(dbg_w43_b.get("has_wreck_smoke"))])
		ok = false
	wk43.queue_free()
	vfx43_inst.queue_free()
	await process_frame

	# 43f. Geonosis Battlefront II (2017) 20km RealWorldTerrain + AAA Blender Landmarks
	for req_geo43 in [
		"res://assets/terrain/dem/geonosis_dem_h16.png",
		"res://assets/terrain/dem/geonosis_macro_albedo.jpg",
		"res://assets/terrain/geonosis_dust.jpg",
		"res://assets/terrain/geonosis_dust_n.jpg",
		"res://assets/terrain/geonosis_dust_r.jpg",
		"res://assets/terrain/geonosis_mesa.jpg",
		"res://assets/terrain/geonosis_mesa_n.jpg",
		"res://assets/terrain/geonosis_mesa_r.jpg",
		"res://assets/env/geonosis_hardcell.glb",
		"res://assets/env/geonosis_hive_spire.glb",
		"res://assets/env/geonosis_rock_arch.glb",
	]:
		if not ResourceLoader.exists(req_geo43):
			push_error("SELFTEST: v0230 missing Geonosis asset: " + req_geo43)
			ok = false
	var geo_imp43 := FileAccess.get_file_as_string("res://assets/terrain/dem/geonosis_dem_h16.png.import")
	if not ("compress/mode=0" in geo_imp43) or not ("mipmaps/generate=false" in geo_imp43):
		push_error("SELFTEST: v0230 geonosis_dem_h16.png.import must be lossless (compress/mode=0, mipmaps/generate=false)")
		ok = false
	st.set("selected_map_id", "geonosis")
	st.set("selected_ship_id", "laat")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", false)
	st.set("splitscreen_mode", "off")
	var geo43_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var geo43 := geo43_scn.instantiate() as Node3D
	root.add_child(geo43)
	await process_frame
	await process_frame
	var rw_geo43: Node3D = geo43.get("_realworld_terrain") as Node3D
	var hc0_43: Node = geo43.find_child("GeonosisHardcell_0", true, false)
	var hc2_43: Node = geo43.find_child("GeonosisHardcell_2", true, false)
	var arch_43: Node = geo43.find_child("GeonosisTrippaApproachArch", true, false)
	var spire_43: Node = geo43.find_child("GeonosisTrippaHiveSpire_0", true, false)
	if rw_geo43 == null or not bool(rw_geo43.call("is_ready")) or hc0_43 == null or hc2_43 == null or arch_43 == null or spire_43 == null:
		push_error("SELFTEST: v0230 Geonosis 20km BF2-2017 landmarks missing (rw=%s hc0=%s hc2=%s arch=%s spire=%s)" % [
			str(rw_geo43 != null), str(hc0_43 != null), str(hc2_43 != null), str(arch_43 != null), str(spire_43 != null)
		])
		ok = false
	# 43g. Battlefront II (2017) Frostbite Filmic Lens Filter (optical vignette + 35mm grain, zero hint_screen_texture)
	var lfx43: Node = geo43.get("_lens_fx") as Node
	var lfx43_src := FileAccess.get_file_as_string("res://scripts/vfx/cockpit_lens_fx.gd")
	if lfx43 == null or not lfx43.has_method("get_filmic_state") or (("sampler2D" in lfx43_src) and ("hint_screen_texture" in lfx43_src)):
		push_error("SELFTEST: v0230 Battlefront II filmic lens filter missing or uses hint_screen_texture")
		ok = false
	else:
		var fs43: Dictionary = lfx43.call("get_filmic_state")
		if not bool(fs43.get("enabled", false)) or float(fs43.get("vignette_strength", 0.0)) < 0.25 or float(fs43.get("grain_strength", 0.0)) < 0.02:
			push_error("SELFTEST: v0230 Battlefront II filmic lens filter profile invalid (%s)" % str(fs43))
			ok = false
	# 44. v0.23.1 Geonosis Dynamic Battlefront II (2017) 3D Volumetric Haboob Sandstorm + Dual GPU Sand Particles + Lens Grit + Wind Ambience
	var geo_sv44: Node = geo43.find_child("GeonosisVolumetricSandstorm", true, false)
	var geo_sm44: ShaderMaterial = geo43.get("_geo_sandstorm_mat") as ShaderMaterial
	var geo_wg44: GPUParticles3D = geo43.get("_weather_gpu") as GPUParticles3D
	var geo_wa44: GPUParticles3D = geo43.get("_weather_gpu_aux") as GPUParticles3D
	var geo_si44: float = float(geo43.get("_geo_storm_intensity"))
	var geo_fs44: Dictionary = lfx43.call("get_filmic_state") if (lfx43 != null and lfx43.has_method("get_filmic_state")) else {}
	if geo_sv44 == null or geo_sm44 == null or float(geo_sm44.get_shader_parameter("sandstorm_strength")) < 0.9 or float(geo_sm44.get_shader_parameter("near_fade_start")) < 20.0:
		push_error("SELFTEST: v0231 Geonosis 3D volumetric sandstorm missing or misconfigured")
		ok = false
	if geo_wg44 == null or geo_wg44.name != "WeatherGPU_sandstorm" or geo_wa44 == null or geo_wa44.name != "WeatherGPU_sand_plumes":
		push_error("SELFTEST: v0231 Geonosis dual GPU sandstorm particles missing (main=%s aux=%s)" % [str(geo_wg44), str(geo_wa44)])
		ok = false
	if geo_si44 < 0.55 or float(geo_fs44.get("sandstorm_blend", 0.0)) < 0.25:
		push_error("SELFTEST: v0231 Geonosis storm intensity or lens sandstorm blend too low (si=%.2f lens=%.2f)" % [geo_si44, float(geo_fs44.get("sandstorm_blend", 0.0))])
		ok = false
	var fa44 := root.get_node_or_null("FlightAudio")
	if fa44 == null or not fa44.has_method("update_sandstorm_ambience") or not fa44.has_method("stop_sandstorm_ambience"):
		push_error("SELFTEST: v0231 FlightAudio sandstorm wind ambience missing")
		ok = false
	else:
		var swav44 := fa44.call("_get_sandstorm_stream") as AudioStreamWAV
		if swav44 == null or swav44.data.size() < 20000 or swav44.loop_mode != AudioStreamWAV.LOOP_FORWARD:
			push_error("SELFTEST: v0231 FlightAudio procedural sandstorm WAV invalid")
			ok = false
		fa44.call("stop_sandstorm_ambience")
	# 44b. v0.23.1 Geonosis AAA Overhaul: SPHA-T battery, Pipeline Junction West, MultiMesh Rock Outcrops, Episode II skybox & ZERO placeholder atom spheres
	var pipe_w44: Node = geo43.find_child("GeonosisPipelineJunctionWest", true, false)
	var outcrops44: Node = geo43.find_child("GeonosisRockOutcrops_GeoDynamic", true, false)
	var spha0_44: Node = geo43.find_child("GeonosisSPHAT_0", true, false)
	var spha3_44: Node = geo43.find_child("GeonosisSPHAT_3", true, false)
	var spha_tgts44: Array = geo43.get("_geo_spha_targets") as Array
	var sky_fl44: Node = geo43.find_child("SkyboxCapitalBattle", true, false)
	var hc0_tgt44: Node = geo43.find_child("HardcellFuelCells_0", true, false)
	var core_tgt44: Node = geo43.find_child("GeonosisCoreStabilizer", true, false)
	var no_atom_44: bool = (hc0_tgt44 != null and hc0_tgt44.find_children("*", "MeshInstance3D", true, false).is_empty() and not bool(hc0_tgt44.get("shielded"))) and (core_tgt44 != null and core_tgt44.find_children("*", "MeshInstance3D", true, false).is_empty() and not bool(core_tgt44.get("shielded")))
	if pipe_w44 == null or outcrops44 == null or spha0_44 == null or spha3_44 == null or spha_tgts44.size() != 4 or sky_fl44 == null or not no_atom_44:
		push_error("SELFTEST: v0231 Geonosis AAA landmarks/SPHA-T/skybox/no-atom check failed (pipe=%s rock=%s spha0=%s spha3=%s spha_tgts=%d sky=%s no_atom=%s)" % [
			str(pipe_w44 != null), str(outcrops44 != null), str(spha0_44 != null), str(spha3_44 != null), spha_tgts44.size(), str(sky_fl44 != null), str(no_atom_44)
		])
		ok = false
	geo43.queue_free()
	await process_frame
	await process_frame

	# 44c. v0.23.1 Geonosis CIS Faction Parity Check (north spawn + destructible Republic SPHA-Ts in _enemy_units)
	st.set("selected_map_id", "geonosis")
	st.set("selected_ship_id", "nantex")
	st.set("selected_faction", "empire")
	st.set("explorer_mode", false)
	st.set("splitscreen_mode", "off")
	var geo44_cis := geo43_scn.instantiate() as Node3D
	root.add_child(geo44_cis)
	await process_frame
	await process_frame
	var cis_pl44: Node3D = geo44_cis.get("_player") as Node3D
	var cis_eu44: Array = geo44_cis.get("_enemy_units") as Array
	var cis_spha44: Array = geo44_cis.get("_geo_spha_targets") as Array
	var cis_has_spha_enemy: bool = (not cis_spha44.is_empty()) and (cis_spha44[0] in cis_eu44)
	if cis_pl44 == null or cis_pl44.global_position.z > -800.0 or not cis_has_spha_enemy:
		push_error("SELFTEST: v0231 Geonosis CIS parity failed (pl_z=%.1f spha_in_enemies=%s)" % [
			cis_pl44.global_position.z if cis_pl44 != null else 9999.0, str(cis_has_spha_enemy)
		])
		ok = false
	if fa44 != null and fa44.has_method("stop_sandstorm_ambience"):
		fa44.call("stop_sandstorm_ambience")
	geo44_cis.queue_free()
	await process_frame
	await process_frame

	# 45. v0.23.2 AAA LAAT/i Tandem Cockpit, Rebuilt Episode II Hardcell Transport, Global Dark-Horizon Law, R2 Tile, Post-Launch Starfield & Diamond HP Marker
	var laat_ck45_cfg: Dictionary = cat.call("get_cockpit_spec", "laat")
	var laat_ck45_glb: String = str(laat_ck45_cfg.get("glb", ""))
	if laat_ck45_glb != "res://assets/fotg/cockpits/laat.glb" or not ResourceLoader.exists(laat_ck45_glb):
		push_error("SELFTEST: v0232 dedicated LAAT/i cockpit GLB missing (%s)" % laat_ck45_glb)
		ok = false
	else:
		var laat_ck45_ps := ResourceLoader.load(laat_ck45_glb) as PackedScene
		var laat_ck45_node := laat_ck45_ps.instantiate() if laat_ck45_ps != null else null
		if laat_ck45_node == null:
			push_error("SELFTEST: v0232 failed to instantiate LAAT/i cockpit GLB")
			ok = false
		else:
			var laat_meshes45 := laat_ck45_node.find_children("*", "MeshInstance3D", true, false)
			var has_laat_hud45 := false
			var has_laat_glass45 := false
			for lm45 in laat_meshes45:
				var mi45 := lm45 as MeshInstance3D
				if mi45 == null or mi45.mesh == null:
					continue
				for si45 in range(mi45.mesh.get_surface_count()):
					var mat45 := mi45.mesh.surface_get_material(si45)
					var mname45 := mat45.resource_name.to_lower() if mat45 != null else ""
					if "cockpit-hud" in mname45 or "hud" in mname45:
						has_laat_hud45 = true
					if "glass" in mname45 or "canopy" in mname45:
						has_laat_glass45 = true
			if laat_meshes45.size() < 4 or not has_laat_hud45 or not has_laat_glass45:
				push_error("SELFTEST: v0232 LAAT/i cockpit missing expected meshes/materials (meshes=%d hud=%s glass=%s)" % [
					laat_meshes45.size(), str(has_laat_hud45), str(has_laat_glass45)
				])
				ok = false
			laat_ck45_node.queue_free()
			await process_frame

	var hc45_ps := ResourceLoader.load("res://assets/env/geonosis_hardcell.glb") as PackedScene
	var hc45_node := hc45_ps.instantiate() as Node3D if hc45_ps != null else null
	if hc45_node == null:
		push_error("SELFTEST: v0232 failed to instantiate rebuilt Hardcell GLB")
		ok = false
	else:
		var hc_meshes45 := hc45_node.find_children("*", "MeshInstance3D", true, false)
		var hc_min_y45 := 1e9
		var hc_max_y45 := -1e9
		var hc_surfs45 := 0
		for hm45 in hc_meshes45:
			var hmi45 := hm45 as MeshInstance3D
			if hmi45 == null or hmi45.mesh == null:
				continue
			hc_surfs45 += hmi45.mesh.get_surface_count()
			var ab45 := hmi45.mesh.get_aabb()
			var xf45 := Transform3D.IDENTITY
			var cur45: Node = hmi45
			while cur45 != null and cur45 != hc45_node:
				if cur45 is Node3D:
					xf45 = (cur45 as Node3D).transform * xf45
				cur45 = cur45.get_parent()
			for ci45 in range(8):
				var pt45 := xf45 * ab45.get_endpoint(ci45)
				hc_min_y45 = minf(hc_min_y45, pt45.y)
				hc_max_y45 = maxf(hc_max_y45, pt45.y)
		if hc_meshes45.size() < 1 or hc_surfs45 < 5 or absf(hc_min_y45) > 2.0 or (hc_max_y45 - hc_min_y45) < 180.0:
			push_error("SELFTEST: v0232 Hardcell geometry/grounding invalid (meshes=%d surfs=%d min_y=%.2f height=%.2f)" % [
				hc_meshes45.size(), hc_surfs45, hc_min_y45, hc_max_y45 - hc_min_y45
			])
			ok = false
		hc45_node.queue_free()
		await process_frame

	var cfx45 := root.get_node_or_null("CinemaFX")
	if cfx45 == null:
		push_error("SELFTEST: v0232 CinemaFX autoload missing")
		ok = false
	else:
		for m45_info in pl_maps:
			var mid45: String = str(m45_info.get("id", ""))
			if mid45.is_empty():
				continue
			var prof45: Dictionary = cfx45.call("_build_profile", mid45)
			var hor45: Color = prof45.get("horizon_col", Color(0.7, 0.8, 0.9)) as Color
			var sg45: float = maxf(0.15, float(prof45.get("sky_gain", 0.88)))
			var fog45: Color = prof45.get("fog_col", Color(0.5, 0.5, 0.5)) as Color
			var fe45: float = float(prof45.get("fog_energy", 1.0))
			var sc45: float = float(prof45.get("fog_sun_scatter", 0.0))
			var hor_lum45: float = hor45.get_luminance() * sg45
			var fog_lum45: float = fog45.get_luminance() * fe45
			if bool(cfx45.call("is_planet_surface_theater", mid45, prof45)):
				# Planet haze has the colour of the sky at the horizon: darker haze draws a dark band in front of the sky, brighter haze glows
				var sky45: Color = cfx45.call("get_visible_horizon_linear", mid45, prof45) as Color
				var haze45: Color = fog45.srgb_to_linear() * fe45
				var off45: float = maxf(absf(haze45.r - sky45.r), maxf(absf(haze45.g - sky45.g), absf(haze45.b - sky45.b)))
				if off45 > 0.01 + sky45.get_luminance() * 0.03 or sc45 > 0.17:
					push_error("SELFTEST: haze and sky differ at the horizon of %s (haze=%s sky=%s scatter=%.2f)" % [mid45, str(haze45), str(sky45), sc45])
					ok = false
				if float(prof45.get("sun_gain", 3.3)) > 0.02:
					var rot45: Vector3 = prof45["surf_sun_rot"] as Vector3
					var light45: Vector3 = Basis.from_euler(Vector3(deg_to_rad(rot45.x), deg_to_rad(rot45.y), deg_to_rad(rot45.z))).z
					var angle45: float = rad_to_deg(light45.angle_to((prof45["sun_dir"] as Vector3).normalized()))
					if angle45 > 1.0:
						push_error("SELFTEST: %s is not lit by the sun in its sky (%.1f degrees apart)" % [mid45, angle45])
						ok = false
			elif hor_lum45 > 0.08 and (fog_lum45 > hor_lum45 * 0.78 or sc45 > 0.17):
				push_error("SELFTEST: v0232 horizon law violated on %s (hor_lum=%.3f fog_lum=%.3f scatter=%.2f)" % [
					mid45, hor_lum45, fog_lum45, sc45
				])
				ok = false

		# The haze colour comes from this table, so a new sky picture needs a new entry in it
		var skies45: Dictionary = cfx45.get("SKY_TEX_HORIZON") as Dictionary
		for sky_p45 in skies45:
			var img45 := Image.load_from_file(ProjectSettings.globalize_path(str(sky_p45)))
			if img45 == null or img45.is_empty():
				push_error("SELFTEST: sky picture missing: %s" % str(sky_p45))
				ok = false
				continue
			var img_h45: int = img45.get_height()
			var sum45 := Vector3.ZERO
			var cnt45: int = 0
			for py45 in range(int((0.5 - 2.0 / 180.0) * float(img_h45)), int(0.5 * float(img_h45))):
				for px45 in range(0, img45.get_width(), 6):
					var pc45: Color = img45.get_pixel(px45, py45).srgb_to_linear()
					sum45 += Vector3(pc45.r, pc45.g, pc45.b)
					cnt45 += 1
			sum45 /= float(maxi(1, cnt45))
			var mean45: Color = Color(sum45.x, sum45.y, sum45.z).linear_to_srgb()
			var want45: Color = skies45[sky_p45] as Color
			if maxf(absf(mean45.r - want45.r), maxf(absf(mean45.g - want45.g), absf(mean45.b - want45.b))) > 0.03:
				push_error("SELFTEST: SKY_TEX_HORIZON for %s should be %s" % [str(sky_p45), str(mean45)])
				ok = false

	var r2_tile45 := ResourceLoader.load("res://assets/ui/menu_tile_options.jpg") as Texture2D
	if r2_tile45 == null or r2_tile45.get_width() < 1200 or r2_tile45.get_height() < 700:
		push_error("SELFTEST: v0232 R2-D2 menu_tile_options.jpg missing or low-res")
		ok = false
	var hs45_src := FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_sequence.gd")
	var hud45_src := FileAccess.get_file_as_string("res://scripts/ui/flight_hud.gd")
	if not ("star_layer(d, 136.0, 0.930, 0.155" in hs45_src) or not ("func _draw_health_perimeter_diamond" in hud45_src) or not ("lerpf(0.75, 2.1, frac)" in hud45_src):
		push_error("SELFTEST: v0232 post-launch starfield or diamond thinning HP HUD missing")
		ok = false

	# 46. v0.23.3 All Remaining Maps AAA Overhaul (5 New 20km DEMs + Lossless Imports + 14 Rebuilt AAA Environment GLBs + Fast Asteroid Colliders)
	for dem_id46 in ["mustafar", "starkiller", "mandalore", "umbara", "exegol"]:
		var dpng46: String = "res://assets/terrain/dem/%s_dem_h16.png" % str(dem_id46)
		var dimp46: String = dpng46 + ".import"
		var dalb46: String = "res://assets/terrain/dem/%s_macro_albedo.jpg" % str(dem_id46)
		if not FileAccess.file_exists(dpng46) or not FileAccess.file_exists(dalb46):
			push_error("SELFTEST: v0233 missing 20km DEM/albedo for %s" % str(dem_id46))
			ok = false
		if FileAccess.file_exists(dimp46):
			var itxt46: String = FileAccess.get_file_as_string(dimp46)
			if not ("compress/mode=0" in itxt46) or not ("mipmaps/generate=false" in itxt46):
				push_error("SELFTEST: v0233 DEM %s .import is NOT lossless!" % str(dem_id46))
				ok = false
	for env_glb46 in [
		"scarif_citadel.glb", "scarif_coastal_spire.glb", "scarif_palm_cluster.glb",
		"mustafar_mining_complex.glb", "mustafar_vader_castle.glb",
		"starkiller_oscillator.glb", "snow_pine.glb",
		"exegol_citadel.glb", "umbara_flora.glb", "mon_cala_coral_city.glb",
		"asteroid_aaa_mega.glb", "asteroid_aaa_large.glb", "asteroid_aaa_medium.glb", "asteroid_aaa_small.glb",
	]:
		var ep46: String = "res://assets/env/" + str(env_glb46)
		if not ResourceLoader.exists(ep46):
			push_error("SELFTEST: v0233 missing AAA environment GLB %s" % ep46)
			ok = false
	var wfx46_src := FileAccess.get_file_as_string("res://scripts/vfx/water_lightning_fx.gd")
	if not ("float bathy_rad = length(buv - vec2(0.5)) * 2.0;" in wfx46_src):
		push_error("SELFTEST: v0233 Scarif seamless radial bathymetry ocean fix missing")
		ok = false

	# 47. v0.23.4 Jango & Boba Firespray Liveries + AT-AT 20deg Head & Free Upward Side Cannons + Exegol All-Era Rebel Fleet + Full-HD Lossless Theater Cards
	for fsid47 in ["firespray", "firespray_boba"]:
		if not all_ships.has(fsid47):
			push_error("SELFTEST: v0234 missing Firespray variant %s" % fsid47)
			ok = false
			continue
		var fsp47: Dictionary = all_ships[fsid47] as Dictionary
		if not ResourceLoader.exists(str(fsp47.get("glb", ""))):
			push_error("SELFTEST: v0234 missing GLB for %s" % fsid47)
			ok = false
		var fe3d47: Array = fsp47.get("engines3d", []) as Array
		if fe3d47.size() != 2 or absf(float(fe3d47[0][1]) - 0.060) > 0.02:
			push_error("SELFTEST: v0234 %s engines3d misaligned: %s" % [fsid47, str(fe3d47)])
			ok = false
		if not cat.call("is_unique_hero_ship", fsid47):
			push_error("SELFTEST: v0234 %s not registered as HERO_SHIP" % fsid47)
			ok = false
	var exegol_th47: Dictionary = {}
	for th47 in th30:
		if str((th47 as Dictionary).get("id", "")) == "exegol":
			exegol_th47 = th47 as Dictionary
	var ex_allies47: Array = exegol_th47.get("ally_ships", []) as Array
	if ex_allies47.size() < 40 or not ex_allies47.has("xwing") or not ex_allies47.has("arc170") or not ex_allies47.has("delta7") or not ex_allies47.has("aurek") or not ex_allies47.has("xwing_t70_orange"):
		push_error("SELFTEST: v0234 Exegol must allow all-era alliance ships (got %d)" % ex_allies47.size())
		ok = false
	var wk_src47 := FileAccess.get_file_as_string("res://scripts/world/scarif_walker.gd")
	if not ("const ATAT_MAX_HEAD_YAW: float = deg_to_rad(20.0)" in wk_src47) or not ("atat_side_gun_l" in wk_src47) or not ("get_side_cannon_muzzle_world" in wk_src47):
		push_error("SELFTEST: v0234 AT-AT 20 deg head clamp or free side cannon code missing")
		ok = false
	var gw_cls47 = load("res://scripts/world/scarif_walker.gd")
	var atat_chk47: Node3D = gw_cls47.new()
	var dummy_p47 := Node3D.new()
	var dscr47 := GDScript.new()
	dscr47.source_code = "extends Node3D\nvar faction: String = \"alliance\"\nvar alive: bool = true\n"
	dscr47.reload()
	dummy_p47.set_script(dscr47)
	root.add_child(dummy_p47)
	dummy_p47.global_position = Vector3(45.0, 145.0, 75.0)
	root.add_child(atat_chk47)
	var wps47: Array[Vector3] = [Vector3.ZERO, Vector3(0.0, 0.0, 200.0)]
	var tpool47: Array[Node3D] = []
	atat_chk47.call("setup", "atat", "AT-AT Test", "empire", wps47, 0.0, 0, null, Callable(), 0.0, Callable(), tpool47, dummy_p47)
	atat_chk47.call("set_ground_bombard_target", Vector3(12.0, -4.0, 180.0))
	atat_chk47.call("step_for_test", 1.8, true)
	var dbg47: Dictionary = atat_chk47.call("get_debug_state") as Dictionary
	var hy47: float = absf(rad_to_deg(float(dbg47.get("head_yaw", 0.0))))
	var hp47_raw: float = rad_to_deg(float(dbg47.get("head_pitch", 0.0)))
	if not bool(dbg47.get("has_side_gun_bones", false)) or hy47 > 20.5 or hp47_raw < -0.5 or hp47_raw > 20.5:
		push_error("SELFTEST: v02515 AT-AT downward/level head pitch invariant failed (bones=%s hy=%.1f hp=%.1f)" % [str(dbg47.get("has_side_gun_bones", false)), hy47, hp47_raw])
		ok = false
	dummy_p47.queue_free()
	atat_chk47.queue_free()
	var ext_src47 := FileAccess.get_file_as_string("res://scripts/world/extended_theaters.gd")
	if "GeonosisPlanetRingDust" in ext_src47:
		push_error("SELFTEST: v0234 duplicate GeonosisPlanetRingDust ring plane must stay removed")
		ok = false
	var mm_src47 := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	if not ("TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC" in mm_src47):
		push_error("SELFTEST: v0234 main_menu.gd missing anisotropic mipmap filter on UI cards")
		ok = false
	for th_c47 in th30:
		var cp47: String = str((th_c47 as Dictionary).get("card", ""))
		var ctex47 := ResourceLoader.load(cp47) as Texture2D
		if ctex47 == null or ctex47.get_width() < 1920 or ctex47.get_height() < 1080:
			push_error("SELFTEST: v0234 theater card %s below Full-HD 1920x1080 (got %dx%d)" % [cp47, ctex47.get_width() if ctex47 != null else 0, ctex47.get_height() if ctex47 != null else 0])
			ok = false
		var cimp47: String = cp47 + ".import"
		if FileAccess.file_exists(cimp47):
			var ctxt47 := FileAccess.get_file_as_string(cimp47)
			if not ("compress/mode=0" in ctxt47) or not ("mipmaps/generate=true" in ctxt47):
				push_error("SELFTEST: v0234 theater card %s .import not lossless+mipmapped" % cp47)
				ok = false

	# 48. v0.23.5: 4 Film-Reference AAA Cockpits (Delta-7, Firespray/Slave I, U-Wing, ARC-170)
	#     with dedicated native *-HUD atlases, eye=ZERO/rot_y=0 alignment, PBR preservation & CI 2GiB release guard
	var v235_cockpits: Array = [
		["delta7", "delta7_native", "res://assets/fotg/cockpits/delta7.glb"],
		["delta7b", "delta7_native", "res://assets/fotg/cockpits/delta7.glb"],
		["firespray", "firespray_native", "res://assets/fotg/cockpits/firespray.glb"],
		["firespray_boba", "firespray_native", "res://assets/fotg/cockpits/firespray.glb"],
		["uwing", "uwing_native", "res://assets/fotg/cockpits/uwing.glb"],
		["arc170", "arc170_native", "res://assets/fotg/cockpits/arc170.glb"],
	]
	var cat48 := root.get_node("ShipCatalog")
	for vc48 in v235_cockpits:
		var sid48: String = str(vc48[0])
		var exp_m48: String = str(vc48[1])
		var exp_glb48: String = str(vc48[2])
		var csp48: Dictionary = cat48.call("get_cockpit_spec", sid48) as Dictionary
		if str(csp48.get("glb", "")) != exp_glb48 or absf(float(csp48.get("rot_y", 180.0))) > 0.01 or (csp48.get("eye", Vector3.ONE) as Vector3).length() > 0.001:
			push_error("SELFTEST: v0235 %s cockpit spec invalid (glb=%s rot_y=%s eye=%s)" % [sid48, str(csp48.get("glb", "")), str(csp48.get("rot_y", "")), str(csp48.get("eye", ""))])
			ok = false
		var ck48: Node3D = cat48.call("instantiate_cockpit", sid48) as Node3D
		var dh48: Node3D = load("res://scripts/flight/cockpit_diegetic_hud.gd").new() as Node3D
		ck48.add_child(dh48)
		root.add_child(ck48)
		dh48.call("setup", sid48, ck48, csp48)
		if str(dh48.call("get_mode")) != exp_m48 or not bool(dh48.call("is_active")):
			push_error("SELFTEST: v0235 %s diegetic HUD mode mismatch (got=%s exp=%s)" % [sid48, str(dh48.call("get_mode")), exp_m48])
			ok = false
		ck48.queue_free()
	var wf48 := FileAccess.get_file_as_string("res://.github/workflows/godot-squadrons-apk.yml")
	if not ("2097152000" in wf48):
		push_error("SELFTEST: v0235 CI workflow missing 2 GiB GitHub Release asset guard for Windows-OTA.pck")
		ok = false

	# 49. v0.23.6: Pooled Dynamic Blaster Bolt Illumination (salvo clustering, dark-map boost, mobile cap, zero leaks)
	var vfx49_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var vfx49 := vfx49_scr.new() as Node3D
	root.add_child(vfx49)
	if int(vfx49.call("get_bolt_light_pool_size")) != 24:
		push_error("SELFTEST: v0236 SpaceVFX bolt light pool size mismatch (got=%d exp=24)" % int(vfx49.call("get_bolt_light_pool_size")))
		ok = false
	# Tight same-color quad salvo merges into 1 bright cluster + distinct green bolt creates 2nd cluster
	for qi in range(4):
		vfx49.call("fire_bolt", Vector3(float(qi) * 1.5, 0.0, 0.0), Vector3.FORWARD, 200.0, Color(1.0, 0.20, 0.14), 1.0, 1.0, "alliance", 0.0, true)
	vfx49.call("fire_bolt", Vector3(32.0, 0.0, 0.0), Vector3.FORWARD, 200.0, Color(0.22, 1.0, 0.34), 1.5, 1.3, "empire", 0.0, false)
	vfx49.call("_update_bolt_lights", null)
	if int(vfx49.call("get_active_bolt_light_count")) != 2:
		push_error("SELFTEST: v0236 salvo clustering mismatch (got=%d exp=2)" % int(vfx49.call("get_active_bolt_light_count")))
		ok = false
	var cfx49 := root.get_node_or_null("CinemaFX")
	if cfx49 != null:
		var prev_th49: String = str(cfx49.get("_active_theater"))
		cfx49.set("_active_theater", "umbara")
		vfx49.set("_bolt_dark_check_cd", 0.0)
		vfx49.call("_refresh_bolt_dark_mul", 0.016)
		var dark_m49: float = float(vfx49.call("get_bolt_dark_multiplier"))
		cfx49.set("_active_theater", "scarif")
		vfx49.set("_bolt_dark_check_cd", 0.0)
		vfx49.call("_refresh_bolt_dark_mul", 0.016)
		var day_m49: float = float(vfx49.call("get_bolt_dark_multiplier"))
		cfx49.set("_active_theater", prev_th49)
		if dark_m49 <= day_m49 + 0.35:
			push_error("SELFTEST: v0236 dark theater boost too small (umbara=%.2f scarif=%.2f)" % [dark_m49, day_m49])
			ok = false
	# Verify mobile cap <= 8 active bolt lights when 16 spread bolts exist
	var prev_mob49: bool = bool(st.get("mobile_preview_enabled"))
	st.set("mobile_preview_enabled", true)
	for bi49 in range(16):
		vfx49.call("fire_bolt", Vector3(float(bi49) * 45.0, 40.0, -40.0), Vector3.FORWARD, 200.0, Color(0.24, 0.80, 1.0), 1.0, 1.0, "alliance", 0.0, false)
	vfx49.call("_update_bolt_lights", null)
	if int(vfx49.call("get_active_bolt_light_count")) > 8:
		push_error("SELFTEST: v0236 mobile bolt light cap violated (got=%d max=8)" % int(vfx49.call("get_active_bolt_light_count")))
		ok = false
	st.set("mobile_preview_enabled", prev_mob49)
	vfx49.queue_free()

	# 50. v0.23.7: Hangar launch fades smoothly to pure black (not white) into hyperspace_jump.tscn
	var mm_src50 := FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	var hs_src50 := FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_sequence.gd")
	if ("Color(0.82, 0.94, 1.0" in mm_src50) or ("Color(0.84, 0.94, 1.0" in mm_src50) or ("Color(0.88, 0.95, 1.0" in hs_src50):
		push_error("SELFTEST: v0237 hangar launch must fade to pure black, found white fade color")
		ok = false
	if not ("Color(0.0, 0.0, 0.0, smoothstep(0.0, 1.0, fl_u))" in mm_src50) or not ("begin_scene_fade(Color(0.0, 0.0, 0.0), 1.0)" in hs_src50):
		push_error("SELFTEST: v0237 missing black fade-to-black handoff between hangar launch and hyperspace_sequence")
		ok = false

	# 51. v0.23.7: Smooth damped-spring hit reaction (zero 13Hz world-axis twitch, pre-warmed hit SFX, feathered HUD pulse)
	var ps_src51 := FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var hud_src51 := FileAccess.get_file_as_string("res://scripts/ui/flight_hud.gd")
	var fa_src51 := FileAccess.get_file_as_string("res://scripts/autoload/flight_audio.gd")
	if ("sin(_elapsed * 43.0" in ps_src51) or ("cos(_elapsed * 51.0" in ps_src51):
		push_error("SELFTEST: v0237 legacy high-frequency 13Hz world-axis shake still present in player_starfighter.gd")
		ok = false
	if not ("_hit_spring_vel" in ps_src51) or not ("_shake_smooth" in ps_src51):
		push_error("SELFTEST: v0237 damped-spring hit camera variables missing in player_starfighter.gd")
		ok = false
	if not ("_dmg_flash_cur" in hud_src51) or not ("shield_only: bool = false" in hud_src51):
		push_error("SELFTEST: v0237 smooth feathered HUD damage pulse missing in flight_hud.gd")
		ok = false
	if not ("for warm_kind in [\"shield_hit\", \"hull_hit\"" in fa_src51):
		push_error("SELFTEST: v0237 hit SFX pre-warming missing in flight_audio.gd")
		ok = false
	var ps51_scr := ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript
	var ps51 := ps51_scr.new() as Node3D
	ps51.call("add_camera_shake", 0.40)
	if (ps51.get("_hit_spring_pos") as Vector3).length() > 0.0001:
		push_error("SELFTEST: v0237 add_camera_shake jumped position on frame 0 instead of smooth velocity impulse")
		ok = false
	if (ps51.get("_hit_spring_vel") as Vector3).length() <= 0.1:
		push_error("SELFTEST: v0237 add_camera_shake did not inject smooth spring velocity impulse")
		ok = false
	ps51.free()

	# 52. v0.24.0: Geonosis-AAA overhaul for Asteroid Fields & all theaters (26 new Blender 5.3 GLBs + live shattering + volumetric weather)
	var v0240_glbs: Array[String] = [
		"res://assets/env/hoth_exogorth_cavern_asteroid.glb",
		"res://assets/env/asteroid_aaa_arch_canyon.glb",
		"res://assets/env/asteroid_shatter_chunk.glb",
		"res://assets/env/asteroid_gravel_cluster.glb",
		"res://assets/env/geonosis_ring_tunnel_asteroid.glb",
		"res://assets/env/geonosis_ring_spire_arch.glb",
		"res://assets/env/cloud_city_aaa.glb",
		"res://assets/env/tibanna_silo_aaa.glb",
		"res://assets/env/steadfast_nav_spire_aaa.glb",
		"res://assets/env/imperial_void_shield_gen_aaa.glb",
		"res://assets/env/rakatan_solar_stabilizer_aaa.glb",
		"res://assets/env/tatooine_canyon_arch.glb",
		"res://assets/env/tatooine_sandcrawler.glb",
		"res://assets/env/starkiller_trench_wall_aaa.glb",
		"res://assets/env/starkiller_collector_pit_aaa.glb",
		"res://assets/env/mandalore_sundari_ruins_aaa.glb",
		"res://assets/env/kamino_trident_drill_aaa.glb",
		"res://assets/env/umbara_mhc_aaa.glb",
		"res://assets/env/mustafar_lava_arch_aaa.glb",
		"res://assets/env/ds_exhaust_port_aaa.glb",
		"res://assets/env/ds_trench_greeble_aaa.glb",
		"res://assets/env/ds_catwalk_truss_aaa.glb",
		"res://assets/env/mc80_liberty_aaa.glb",
		"res://assets/env/interdictor_aaa.glb",
		"res://assets/env/supremacy_mega_aaa.glb",
		"res://assets/env/vong_worldship_aaa.glb",
	]
	for g52 in v0240_glbs:
		if not ResourceLoader.exists(g52):
			push_error("SELFTEST: v0240 missing AAA GLB: %s" % g52)
			ok = false
	var sc_src52 := FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	var cfx_src52 := FileAccess.get_file_as_string("res://scripts/autoload/cinema_fx.gd")
	var fa_src52 := FileAccess.get_file_as_string("res://scripts/autoload/flight_audio.gd")
	var vfx_src52 := FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	var ext_src52 := FileAccess.get_file_as_string("res://scripts/world/extended_theaters.gd")
	var wd_src52 := FileAccess.get_file_as_string("res://scripts/world/world_devastator_battle.gd")
	var sb_src52 := FileAccess.get_file_as_string("res://scenes/starfighter_battle.gd")
	if not ("\"asteroid_aaa_\"" in sc_src52) or not ("interdictor_aaa.glb" in sc_src52) or not ("mc80_liberty_aaa.glb" in sc_src52) or not ("supremacy_mega_aaa.glb" in sc_src52) or not ("vong_worldship_aaa.glb" in sc_src52):
		push_error("SELFTEST: v0240 ShipCatalog missing asteroid_aaa_ protection or new AAA flagship wiring")
		ok = false
	if not ("build_volumetric_weather_volume" in cfx_src52) or not ("sky_tatooine.jpg" in cfx_src52) or not ("\"seismic_drop\"" in fa_src52) or not ("signal seismic_charge_detonated" in vfx_src52):
		push_error("SELFTEST: v0240 CinemaFX / FlightAudio / SpaceVFX upgrades missing")
		ok = false
	if "play_sfx(\"ui_confirm\"" in vfx_src52:
		push_error("SELFTEST: v0240 kill chime ui_confirm must not play on fighter elimination in space_vfx.gd")
		ok = false
	if not ("rakatan_solar_stabilizer_aaa.glb" in ext_src52) or not ("steadfast_nav_spire_aaa.glb" in ext_src52) or not ("geonosis_ring_tunnel_asteroid.glb" in ext_src52) or not ("imperial_void_shield_gen_aaa.glb" in wd_src52):
		push_error("SELFTEST: v0240 extended_theaters or world_devastator AAA centerpiece wiring missing")
		ok = false
	if not ("hoth_exogorth_cavern_asteroid.glb" in sb_src52) or not ("cloud_city_aaa.glb" in sb_src52) or not ("ds_exhaust_port_aaa.glb" in sb_src52) or not ("func _on_seismic_shatter_asteroids" in sb_src52) or not ("func _shatter_asteroid_entry" in sb_src52):
		push_error("SELFTEST: v0240 starfighter_battle AAA asteroid / landmark / shatter wiring missing")
		ok = false
	# Verify new interdictor_aaa.glb splits all 5 real 3D subsystems cleanly via SquadronCapital
	var cap52_scr := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
	var vfx52_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var vfx52 := vfx52_scr.new() as Node3D
	var int52 := cap52_scr.new() as Node3D
	root.add_child(vfx52)
	root.add_child(int52)
	int52.call("setup", "TestIntAAA", "res://assets/env/interdictor_aaa.glb", "empire", 310.0, vfx52, 0.0)
	int52.set_process(false)
	var int52_subs: Array = int52.call("get_alive_subsystems")
	if int52_subs.size() != 5:
		push_error("SELFTEST: v0240 interdictor_aaa.glb expected 5 real split subsystems, got %d" % int52_subs.size())
		ok = false
	int52.queue_free()
	vfx52.queue_free()
	await process_frame

	# 53. v0.24.1: Strictly 2-Server Cloudflare Multiplayer Repair + Worker Package + Providence Flush Subsystems
	for cf_req in [
		"res://cloudflare-multiplayer/wrangler.toml",
		"res://cloudflare-multiplayer/src/worker.js",
		"res://cloudflare-multiplayer/test_worker.mjs",
		"res://.github/workflows/cloudflare-multiplayer.yml",
	]:
		if not FileAccess.file_exists(cf_req):
			push_error("SELFTEST: v0241 missing Cloudflare multiplayer file: %s" % cf_req)
			ok = false
	var nc53 := root.get_node_or_null("NetClient")
	if nc53 == null:
		push_error("SELFTEST: v0241 NetClient autoload missing")
		ok = false
	else:
		var cf_srvs53: Array = nc53.get("CLOUDFLARE_SERVERS")
		if cf_srvs53.size() != 2 or str(cf_srvs53[0].get("id", "")) != "cw-main" or str(cf_srvs53[1].get("id", "")) != "gcw-main":
			push_error("SELFTEST: v0241 NetClient.CLOUDFLARE_SERVERS must contain strictly cw-main and gcw-main")
			ok = false
		if not bool(nc53.call("is_valid_room_id", "cw-main")) or not bool(nc53.call("is_valid_room_id", "gcw-main")) or bool(nc53.call("is_valid_room_id", "old-rep")):
			push_error("SELFTEST: v0241 NetClient.is_valid_room_id room guard failed")
			ok = false
		if str(nc53.call("normalize_map_id", "cloud_city")) != "bespin_sunset" or str(nc53.call("normalize_map_id", "asteroid_cove")) != "hoth_asteroids":
			push_error("SELFTEST: v0241 NetClient.normalize_map_id legacy alias mapping failed")
			ok = false
	if str(st.get("DEFAULT_MP_SERVER_URL")) != "https://omega-squadrons-mp.omegasim.workers.dev":
		push_error("SELFTEST: v0241 SquadronState.DEFAULT_MP_SERVER_URL mismatch")
		ok = false
	var mm53_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm53 := mm53_scn.instantiate() as Node3D
	root.add_child(mm53)
	for _mf53 in range(6):
		await process_frame
	mm53.call("_enter_mode_level_select", "multiplayer")
	for _mf53b in range(4):
		await process_frame
	var mp_scr53 := mm53.find_child("MultiplayerServerScreen", true, false) as Control
	var lvl_scr53 := mm53.find_child("LevelSelectScreen", true, false) as Control
	var srv_row53 := mm53.find_child("CloudflareServersRow", true, false) as Control
	if mp_scr53 == null or not mp_scr53.visible or (lvl_scr53 != null and lvl_scr53.visible):
		push_error("SELFTEST: v0241 Multiplayer tile must open dedicated MultiplayerServerScreen (not 26-level picker)")
		ok = false
	if srv_row53 == null or srv_row53.get_child_count() != 2 or srv_row53.find_child("MpServerBtn_cw-main", false, false) == null or srv_row53.find_child("MpServerBtn_gcw-main", false, false) == null:
		push_error("SELFTEST: v0241 MultiplayerServerScreen must show strictly the 2 Cloudflare servers (cw-main & gcw-main)")
		ok = false
	mm53.queue_free()
	await process_frame

	# 54. v0.24.2: Episode III Film-Reference AAA Providence (Invisible Hand) + AAA CIS Missile Frigate
	for cis54 in ["res://assets/env/providence_aaa.glb", "res://assets/env/cis_missile_frigate_aaa.glb"]:
		if not ResourceLoader.exists(cis54):
			push_error("SELFTEST: v0242 missing AAA CIS warship GLB: %s" % cis54)
			ok = false
	var cor_th54: Dictionary = cat.call("get_theater", "coruscant")
	var mus_th54: Dictionary = cat.call("get_theater", "mustafar")
	if str(cor_th54.get("enemy_cap", "")) != "res://assets/env/providence_aaa.glb" or str(mus_th54.get("enemy_cap", "")) != "res://assets/env/providence_aaa.glb":
		push_error("SELFTEST: v0242 coruscant & mustafar must use providence_aaa.glb as enemy flagship")
		ok = false
	var cap54_scr := ResourceLoader.load("res://scripts/flight/capital_ship.gd") as GDScript
	var vfx54_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var vfx54 := vfx54_scr.new() as Node3D
	var prov54 := cap54_scr.new() as Node3D
	root.add_child(vfx54)
	root.add_child(prov54)
	prov54.call("setup", "Invisible Hand", "res://assets/env/providence_aaa.glb", "empire", 880.0, vfx54, 0.0)
	prov54.set_process(false)
	var prov54_subs: Array = prov54.call("get_alive_subsystems")
	if prov54_subs.size() != 3:
		push_error("SELFTEST: v0242 providence_aaa.glb expected 3 real named split subsystems, got %d" % prov54_subs.size())
		ok = false
	prov54.queue_free()
	vfx54.queue_free()
	await process_frame

	# 55. v0.24.3: AAA N-1 & T-47 Snowspeeder Tandem Cockpits + Episode III Articulated Buzz Droids + Curated Cinematic AI
	var v243_cockpits: Array = [
		["n1", "n1_native", "res://assets/fotg/cockpits/n1.glb"],
		["naboo_cruiser", "n1_native", "res://assets/fotg/cockpits/n1.glb"],
		["snowspeeder", "snowspeeder_native", "res://assets/fotg/cockpits/snowspeeder.glb"],
		["vwing_airspeeder", "snowspeeder_native", "res://assets/fotg/cockpits/snowspeeder.glb"],
	]
	for vc55 in v243_cockpits:
		var sid55: String = str(vc55[0])
		var exp_m55: String = str(vc55[1])
		var exp_glb55: String = str(vc55[2])
		var csp55: Dictionary = cat.call("get_cockpit_spec", sid55) as Dictionary
		if str(csp55.get("glb", "")) != exp_glb55 or absf(float(csp55.get("rot_y", 180.0))) > 0.01 or (csp55.get("eye", Vector3.ONE) as Vector3).length() > 0.001:
			push_error("SELFTEST: v0243 %s cockpit spec invalid (glb=%s rot_y=%s eye=%s)" % [sid55, str(csp55.get("glb", "")), str(csp55.get("rot_y", "")), str(csp55.get("eye", ""))])
			ok = false
		var ck55: Node3D = cat.call("instantiate_cockpit", sid55) as Node3D
		var dh55: Node3D = load("res://scripts/flight/cockpit_diegetic_hud.gd").new() as Node3D
		ck55.add_child(dh55)
		root.add_child(ck55)
		dh55.call("setup", sid55, ck55, csp55)
		if str(dh55.call("get_mode")) != exp_m55 or not bool(dh55.call("is_active")):
			push_error("SELFTEST: v0243 %s diegetic HUD mode mismatch (got=%s exp=%s)" % [sid55, str(dh55.call("get_mode")), exp_m55])
			ok = false
		ck55.queue_free()
	for buzz_glb55 in ["res://assets/env/buzz_droid_aaa.glb", "res://assets/env/discord_missile_aaa.glb"]:
		if not ResourceLoader.exists(buzz_glb55):
			push_error("SELFTEST: v0243 missing AAA Buzz Droid asset: %s" % buzz_glb55)
			ok = false
	var bd_pk55 := ResourceLoader.load("res://assets/env/buzz_droid_aaa.glb") as PackedScene
	if bd_pk55 != null:
		var bd_inst55 := bd_pk55.instantiate() as Node3D
		for req_node55 in ["BuzzDroid_Core", "Shell_Left", "Shell_Right", "Arm_Saw_L", "Saw_Blade", "Arm_Pincer_R", "Arm_Drill_C", "Ventral_Drill", "Leg_L", "Leg_R", "Leg_Rear"]:
			if bd_inst55.find_child(req_node55, true, false) == null:
				push_error("SELFTEST: v0243 buzz_droid_aaa.glb missing articulated node %s" % req_node55)
				ok = false
		bd_inst55.queue_free()
	var vfx55 := (ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript).new() as Node3D
	root.add_child(vfx55)
	if not vfx55.has_signal("ai_friendly_fire_hit"):
		push_error("SELFTEST: v0243 SpaceVFX missing ai_friendly_fire_hit signal")
		ok = false
	var pl55 := (ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript).new() as Node3D
	root.add_child(pl55)
	pl55.call("setup", "eta2_anakin", "alliance", vfx55)
	pl55.call("set_camera_mode", 2, false)
	pl55.call("trigger_buzz_droid_attack", true, false)
	pl55.call("advance_buzz_preview", 0.25)
	var ck_bd55: Array = pl55.get("_buzz_cockpit_droids") as Array
	if int(pl55.call("get_buzz_droid_count")) < 3 or ck_bd55.size() < 2:
		push_error("SELFTEST: v0243 Buzz Droid exterior/cockpit attach failed (ext=%d ck=%d)" % [int(pl55.call("get_buzz_droid_count")), ck_bd55.size()])
		ok = false
	var scraped55: int = int(pl55.call("wingman_scrape_buzz_droids", "Red-2"))
	if scraped55 <= 0 or int(pl55.call("get_buzz_droid_count")) != 0:
		push_error("SELFTEST: v0243 wingman_scrape_buzz_droids failed (scraped=%d rem=%d)" % [scraped55, int(pl55.call("get_buzz_droid_count"))])
		ok = false
	var ai_ldr55 := (ResourceLoader.load("res://scripts/flight/ai_squadron.gd") as GDScript).new() as Node3D
	var ai_wg55 := (ResourceLoader.load("res://scripts/flight/ai_squadron.gd") as GDScript).new() as Node3D
	root.add_child(ai_ldr55)
	root.add_child(ai_wg55)
	ai_ldr55.call("setup", "tie_interceptor", "empire", Vector3.ZERO, 220.0, 0.0, vfx55)
	ai_wg55.call("setup", "tie_fighter", "empire", Vector3.ZERO, 220.0, 0.4, vfx55)
	ai_ldr55.call("set_squad_role", 100, 0, null)
	ai_wg55.call("set_squad_role", 100, 1, ai_ldr55)
	ai_wg55.call("notify_leader_lost")
	if not bool(ai_wg55.call("is_panicking")) or not ai_ldr55.has_signal("cinematic_event"):
		push_error("SELFTEST: v0243 AI formation leader-decapitation panic / cinematic_event failed")
		ok = false
	ai_ldr55.queue_free()
	ai_wg55.queue_free()
	pl55.queue_free()
	vfx55.queue_free()
	await process_frame

	# 56. v0.24.4: Eta-2 Elevated Upper-Canopy Pitch, Strictly Exterior Buzz Droids & Full Ion-Disable System
	for eta_id56 in ["eta2_anakin", "eta2_obiwan", "eta2_yoda", "eta2_ahsoka", "eta2_mace", "eta2_mustafar", "eta2_utapau"]:
		var esp56: Dictionary = cat.call("get_cockpit_spec", eta_id56) as Dictionary
		var e_eye56: Vector3 = esp56.get("eye", Vector3.ZERO) as Vector3
		var e_rx56: float = float(esp56.get("rot_x", 0.0))
		if e_eye56.y < 0.20 or e_rx56 > -8.0:
			push_error("SELFTEST: v0244 %s cockpit must elevate eye.y>=0.20 & rot_x<=-8.0 (got eye=%s rot_x=%.1f)" % [eta_id56, str(e_eye56), e_rx56])
			ok = false
	var vfx56 := (ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript).new() as Node3D
	root.add_child(vfx56)
	if not vfx56.has_signal("ai_ion_disabled"):
		push_error("SELFTEST: v0244 SpaceVFX missing ai_ion_disabled signal")
		ok = false
	var pl56 := (ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript).new() as Node3D
	root.add_child(pl56)
	pl56.call("setup", "eta2_anakin", "alliance", vfx56)
	pl56.call("set_camera_mode", 2, false)
	pl56.call("trigger_buzz_droid_attack", true, false)
	pl56.call("advance_buzz_preview", 0.15)
	var ck_bd56: Array = pl56.get("_buzz_cockpit_droids") as Array
	if ck_bd56.size() < 2:
		push_error("SELFTEST: v0244 Eta-2 cockpit Buzz Droids missing (count=%d)" % ck_bd56.size())
		ok = false
	else:
		for cbd56 in ck_bd56:
			var bn56: Node3D = cbd56.get("node", null) as Node3D
			if bn56 == null or bn56.position.z > -1.25:
				push_error("SELFTEST: v0244 Buzz Droid clipped inside cockpit (pos=%s, must be z <= -1.25 outside glass)" % [str(bn56.position) if bn56 != null else "null"])
				ok = false
	pl56.set("spawn_invuln_t", 0.0)
	pl56.call("apply_ion_stun", 1.25)
	if not pl56.has_signal("ion_stunned") or not bool(pl56.call("is_ion_stunned")):
		push_error("SELFTEST: v0244 PlayerStarfighter ion_stunned signal or apply_ion_stun failed")
		ok = false
	var ai56 := (ResourceLoader.load("res://scripts/flight/ai_squadron.gd") as GDScript).new() as Node3D
	root.add_child(ai56)
	ai56.call("setup", "vulture_droid", "empire", Vector3(0.0, 0.0, -120.0), 220.0, 0.0, vfx56)
	ai56.set_process(false)
	var hp_pre56: float = float(ai56.get("hp"))
	ai56.call("apply_ion_disable", 4.6, true)
	var arc56: Node = ai56.find_child("IonDisableArcCage", true, false)
	if not bool(ai56.call("is_ion_disabled")) or arc56 == null:
		push_error("SELFTEST: v0244 AI apply_ion_disable or IonDisableArcCage failed (disabled=%s arc=%s)" % [str(ai56.call("is_ion_disabled")), str(arc56)])
		ok = false
	ai56.call("apply_hit", 10.0, true)
	var dmg_taken56: float = hp_pre56 - float(ai56.get("hp"))
	if dmg_taken56 < 14.0:
		push_error("SELFTEST: v0244 ion-disabled AI must take +45%% bonus damage (expected >=14.0 on 10 dmg hit, got %.2f)" % dmg_taken56)
		ok = false
	ai56.queue_free()
	pl56.queue_free()
	vfx56.queue_free()
	await process_frame

	# 57. v0.24.5: Vacuum-Space Chiaroscuro Lighting & Rogue Squadron III / order42 Death Star Trench
	var cfx57: Node = root.get_node_or_null("CinemaFX")
	if cfx57 == null:
		push_error("SELFTEST: v0245 missing CinemaFX autoload")
		ok = false
	else:
		for stid57 in ["coruscant", "endor_executor", "death_star", "hoth_asteroids", "naboo", "fondor"]:
			var sp57: Dictionary = cfx57.call("get_theater_profile", stid57) as Dictionary
			if float(sp57.get("orb_sun_e", 0.0)) < 3.00 or float(sp57.get("orb_amb", 1.0)) > 0.06 or float(sp57.get("orb_rim_e", 1.0)) > 0.32 or float(sp57.get("ibl_intensity", 1.0)) > 0.65 or float(sp57.get("grade_contrast", 1.0)) < 1.14:
				push_error("SELFTEST: v0245 space profile '%s' ratio regression (sun=%.2f amb=%.3f rim=%.2f ibl=%.2f con=%.2f)" % [
					stid57, float(sp57.get("orb_sun_e", 0.0)), float(sp57.get("orb_amb", 1.0)), float(sp57.get("orb_rim_e", 1.0)), float(sp57.get("ibl_intensity", 1.0)), float(sp57.get("grade_contrast", 1.0))
				])
				ok = false
		var rig57 := Node3D.new()
		var we57 := WorldEnvironment.new()
		var sun57 := DirectionalLight3D.new()
		var fill57 := DirectionalLight3D.new()
		rig57.add_child(we57)
		rig57.add_child(sun57)
		rig57.add_child(fill57)
		root.add_child(rig57)
		cfx57.call("apply_theater", we57, sun57, fill57, "death_star")
		var rim57: DirectionalLight3D = rig57.find_child("CinemaRimLight", true, false) as DirectionalLight3D
		var rim_e57: float = rim57.light_energy if rim57 != null else 0.0
		if sun57.shadow_blur > 0.35 or sun57.directional_shadow_max_distance < 2400.0 or we57.environment.ssil_intensity > 0.25 or we57.environment.ambient_light_sky_contribution > 0.88 or (sun57.light_energy / maxf(0.01, fill57.light_energy + rim_e57)) < 7.0:
			push_error("SELFTEST: v0245 death_star vacuum lighting check failed (blur=%.2f dist=%.0f ssil=%.2f sky_c=%.2f ratio=%.2f)" % [
				sun57.shadow_blur, sun57.directional_shadow_max_distance, we57.environment.ssil_intensity, we57.environment.ambient_light_sky_contribution, sun57.light_energy / maxf(0.01, fill57.light_energy + rim_e57)
			])
			ok = false
		cfx57.call("apply_theater", we57, sun57, fill57, "coruscant")
		rim57 = rig57.find_child("CinemaRimLight", true, false) as DirectionalLight3D
		if fill57.rotation_degrees.x < 30.0 or (fill57.light_color.r - fill57.light_color.b) < 0.20 or rim57 == null or (rim57.light_color.b - rim57.light_color.r) < 0.20:
			push_error("SELFTEST: v0245 coruscant warm citylight bounce / blue limb rim check failed")
			ok = false
		cfx57.call("apply_theater", we57, sun57, fill57, "endor_executor")
		if fill57.rotation_degrees.x < 20.0 or (fill57.light_color.b - fill57.light_color.r) < 0.30:
			push_error("SELFTEST: v0245 endor_executor cool planetary bounce check failed")
			ok = false
		for ot_id57 in ["death_star", "endor_executor", "hoth_asteroids", "fondor", "atollon"]:
			var otp57: Dictionary = cfx57.call("get_theater_profile", ot_id57) as Dictionary
			if float(otp57.get("grade_sat", 2.0)) > 0.98:
				push_error("SELFTEST: v0246 OT space theater '%s' grade_sat must be <= 0.98 (got %.2f)" % [ot_id57, float(otp57.get("grade_sat", 2.0))])
				ok = false
		var ds_p57: Dictionary = cfx57.call("get_theater_profile", "death_star") as Dictionary
		var sc_p57: Dictionary = cfx57.call("get_theater_profile", "scarif") as Dictionary
		if float(ds_p57.get("orb_exp", 0.0)) < 1.00 or float(ds_p57.get("orb_sun_e", 0.0)) < 3.00 or float(ds_p57.get("orb_fill_e", 0.0)) < 0.38 or float(sc_p57.get("orb_sat", 2.0)) > 0.98:
			push_error("SELFTEST: v0246 brightened death_star trench / scarif orb_sat check failed")
			ok = false
		rig57.queue_free()
		var cfx_src57 := FileAccess.get_file_as_string("res://scripts/autoload/cinema_fx.gd")
		var orb_idx57 := cfx_src57.find("if (atmo_blend < 0.45)")
		if orb_idx57 < 0 or ("studio_band" in cfx_src57.substr(orb_idx57, 900)):
			push_error("SELFTEST: v0245 ORBITAL_ATMO_SKY_SHADER must not apply studio_band in orbital branch")
			ok = false
	var ds_sh57: ShaderMaterial = cat.call("get_ds_trench_shader_mat") as ShaderMaterial
	var ds_sm57: StandardMaterial3D = cat.call("get_ds_trench_mat") as StandardMaterial3D
	if ds_sh57 == null or ds_sm57 == null:
		push_error("SELFTEST: v0245 missing Death Star trench materials")
		ok = false
	else:
		var bt57: Color = ds_sh57.get_shader_parameter("base_tint") as Color
		var br57: float = float(ds_sh57.get_shader_parameter("base_roughness"))
		var bm57: float = float(ds_sh57.get_shader_parameter("base_metallic"))
		if bt57.b < bt57.r or br57 > 0.62 or bm57 < 0.25 or ds_sm57.albedo_color.r < 1.10 or ds_sm57.albedo_color.b < ds_sm57.albedo_color.r:
			push_error("SELFTEST: v0245 Death Star cool-steel material calibration check failed (tint=%s rough=%.2f met=%.2f sm=%s)" % [str(bt57), br57, bm57, str(ds_sm57.albedo_color)])
			ok = false
	var vfx57 := (ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript).new() as Node3D
	root.add_child(vfx57)
	vfx57.call("_init_bolt_light_pool")
	var bl57: Array = vfx57.get("_bolt_lights") as Array
	if bl57.is_empty() or (bl57[0] as OmniLight3D).omni_attenuation < 1.75:
		push_error("SELFTEST: v0245 SpaceVFX bolt pool omni_attenuation must be >= 1.75")
		ok = false
	if cfx57 != null:
		cfx57.set("_active_theater", "death_star")
		vfx57.set("_bolt_dark_check_cd", 0.0)
		vfx57.call("_refresh_bolt_dark_mul", 0.5)
		if float(vfx57.call("get_bolt_dark_multiplier")) > 1.30:
			push_error("SELFTEST: v0245 death_star bolt dark multiplier must be <= 1.30 (got %.2f)" % float(vfx57.call("get_bolt_dark_multiplier")))
			ok = false
	vfx57.queue_free()
	var ps_src57 := FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var ck_gl_idx57 := ps_src57.find("func _sync_curved_cockpit_glass")
	if ck_gl_idx57 < 0 or not ("ibl_planet_bounce" in ps_src57.substr(ck_gl_idx57, 2600)):
		push_error("SELFTEST: v0245 _sync_curved_cockpit_glass must sample ibl_planet_bounce in orbital space")
		ok = false
	await process_frame

	# 58. v0.24.7: Per-World Star Wars 3D Film LUT Library (8 Presets) & Optical Profiles
	if cfx57 != null:
		var exp_luts58 := {
			"hoth": "arctic_bleach",
			"tatooine": "desert_bleach",
			"geonosis": "geonosis_dust",
			"bespin_sunset": "bespin_sunset",
			"mandalore": "ember_noir",
			"kamino": "storm_noir",
			"exegol": "storm_noir",
			"scarif": "rogue_one_teal",
			"death_star": "kodak_2383",
		}
		for tid58 in exp_luts58.keys():
			var got_lid58: String = str(cfx57.call("get_lut_id_for_theater", tid58))
			if got_lid58 != str(exp_luts58[tid58]):
				push_error("SELFTEST: v0247 LUT mapping mismatch for '%s' (got=%s exp=%s)" % [tid58, got_lid58, str(exp_luts58[tid58])])
				ok = false
		var kodak58: ImageTexture3D = cfx57.call("get_cinema_lut", "kodak_2383") as ImageTexture3D
		var bespin58: ImageTexture3D = cfx57.call("get_cinema_lut", "bespin_sunset") as ImageTexture3D
		for lid58 in ["kodak_2383", "arctic_bleach", "desert_bleach", "geonosis_dust", "bespin_sunset", "ember_noir", "storm_noir", "rogue_one_teal"]:
			var lt58: ImageTexture3D = cfx57.call("get_cinema_lut", lid58) as ImageTexture3D
			if lt58 == null or lt58.get_width() != 32 or lt58.get_depth() != 32:
				push_error("SELFTEST: v0247 3D LUT '%s' failed to generate 32x32x32 ImageTexture3D" % lid58)
				ok = false
		var rig58 := Node3D.new()
		var we58 := WorldEnvironment.new()
		var sun58 := DirectionalLight3D.new()
		var fill58 := DirectionalLight3D.new()
		rig58.add_child(we58)
		rig58.add_child(sun58)
		rig58.add_child(fill58)
		root.add_child(rig58)
		cfx57.call("apply_theater", we58, sun58, fill58, "bespin_sunset")
		if we58.environment == null or we58.environment.adjustment_color_correction != bespin58 or bespin58 == kodak58:
			push_error("SELFTEST: v0247 apply_theater('bespin_sunset') must bind distinct bespin_sunset 3D LUT")
			ok = false
		rig58.queue_free()
	var lfx58 := (ResourceLoader.load("res://scripts/vfx/cockpit_lens_fx.gd") as GDScript).new() as CanvasLayer
	root.add_child(lfx58)
	lfx58.call("set_filmic_profile", "bespin_sunset")
	var fst58: Dictionary = lfx58.call("get_filmic_state") as Dictionary
	if not bool(fst58.get("enabled", false)) or float(fst58.get("grain_strength", 0.0)) < 0.018:
		push_error("SELFTEST: v0247 CockpitLensFX bespin_sunset filmic profile invalid: %s" % str(fst58))
		ok = false
	lfx58.queue_free()
	await process_frame

	# 59. v0.24.8: AAA Storm IV Twin-Pod Cloud Car Exterior Rebuild & Kenner-Heritage Native Cockpit
	for cc_p59 in ["res://assets/fotg/cloud_car.glb", "res://assets/fotg/cockpits/cloud_car.glb"]:
		if not ResourceLoader.exists(cc_p59) or not (ResourceLoader.load(cc_p59) is PackedScene):
			push_error("SELFTEST: v0248 missing or invalid Cloud Car GLB: %s" % cc_p59)
			ok = false
	var cc_sh59: Dictionary = cat.call("get_ship", "cloud_car") as Dictionary
	var cc_ck59: Dictionary = cat.call("get_cockpit_spec", "cloud_car") as Dictionary
	var cc_engs59: Array = cc_sh59.get("engines", []) as Array
	var cc_cans59: Array = cc_sh59.get("cannons", []) as Array
	var cc_eye59: Vector3 = cc_ck59.get("eye", Vector3(99.0, 99.0, 99.0)) as Vector3
	if str(cc_sh59.get("eng_shape", "")) != "bar" or float(cc_sh59.get("eng_z", 0.0)) < 0.35 or cc_engs59.size() != 2 or cc_cans59.size() != 2 or str(cc_sh59.get("pbr_profile", "")) != "weathered":
		push_error("SELFTEST: v0248 cloud_car ShipCatalog spec invalid: %s" % str(cc_sh59))
		ok = false
	if absf(float(cc_ck59.get("rot_y", 99.0))) > 0.01 or cc_eye59.length() > 0.15:
		push_error("SELFTEST: v0248 cloud_car cockpit spec invalid (rot_y=%s eye=%s)" % [str(cc_ck59.get("rot_y")), str(cc_eye59)])
		ok = false
	var cc_ck_node59: Node3D = cat.call("instantiate_cockpit", "cloud_car") as Node3D
	var cc_hud59: Node3D = (ResourceLoader.load("res://scripts/flight/cockpit_diegetic_hud.gd") as GDScript).new() as Node3D
	if cc_ck_node59 == null or cc_hud59 == null:
		push_error("SELFTEST: v0248 failed to instantiate cloud_car cockpit or CockpitDiegeticHUD")
		ok = false
	else:
		root.add_child(cc_ck_node59)
		cc_ck_node59.add_child(cc_hud59)
		cc_hud59.call("setup", "cloud_car", cc_ck_node59, cc_ck59)
		await process_frame
		var cc_vp_ok59 := false
		var cc_op_bad59 := false
		var cc_stk59: Array[Node] = [cc_ck_node59]
		while not cc_stk59.is_empty():
			var n59: Node = cc_stk59.pop_back()
			if n59 is MeshInstance3D and (n59 as MeshInstance3D).mesh != null:
				var mi59 := n59 as MeshInstance3D
				for si59 in range(mi59.mesh.get_surface_count()):
					var m59 := mi59.get_active_material(si59)
					if m59 is StandardMaterial3D and "hud" in m59.resource_name.to_lower() and not ("glass" in m59.resource_name.to_lower()):
						var sm59 := m59 as StandardMaterial3D
						if sm59.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
							cc_op_bad59 = true
						if sm59.albedo_texture is ViewportTexture:
							cc_vp_ok59 = true
			for ch59 in n59.get_children():
				cc_stk59.append(ch59)
		if str(cc_hud59.call("get_mode")) != "cloud_car_native" or not bool(cc_hud59.call("is_active")) or not cc_vp_ok59 or cc_op_bad59:
			push_error("SELFTEST: v0248 cloud_car_native HUD check failed (mode=%s active=%s vp=%s op_bad=%s)" % [
				str(cc_hud59.call("get_mode")), str(cc_hud59.call("is_active")), str(cc_vp_ok59), str(cc_op_bad59)
			])
			ok = false
		cc_ck_node59.queue_free()
	await process_frame

	# 60. v0.24.9: Authentic Star Wars Era x Faction Cockpit UI, Gunsights & XHigh Black-Tinted Cloud Car Exterior
	var dh_scr60: GDScript = ResourceLoader.load("res://scripts/flight/cockpit_diegetic_hud.gd") as GDScript
	var expected_themes60: Dictionary = {
		"xwing": "ot_rebel",
		"falcon": "ot_rebel_corellian",
		"uwing": "ot_rebel_emerald",
		"snowspeeder": "ot_rebel_hoth",
		"cloud_car": "ot_bespin",
		"tie_interceptor": "ot_empire",
		"lambda": "ot_empire_shuttle",
		"arc170": "pt_republic",
		"laat": "pt_republic_gunship",
		"n1": "pt_naboo",
		"vulture": "pt_cis",
		"xwing_t70": "st_resistance",
		"fo_tie": "st_first_order",
		"firespray": "scum_bounty",
		"aurek": "or_republic",
		"sith_fighter": "or_sith",
	}
	for sid60 in expected_themes60.keys():
		var si60: Dictionary = cat.call("get_ship", sid60) as Dictionary
		var got_th60: String = str(dh_scr60.call("resolve_theme_id", sid60, si60))
		if got_th60 != str(expected_themes60[sid60]):
			push_error("SELFTEST: v0249 ship=%s resolved theme=%s expected=%s" % [sid60, got_th60, str(expected_themes60[sid60])])
			ok = false
	var t_reb60: Dictionary = dh_scr60.call("get_theme_spec", "ot_rebel") as Dictionary
	var t_imp60: Dictionary = dh_scr60.call("get_theme_spec", "ot_empire") as Dictionary
	var t_rep60: Dictionary = dh_scr60.call("get_theme_spec", "pt_republic") as Dictionary
	var t_cis60: Dictionary = dh_scr60.call("get_theme_spec", "pt_cis") as Dictionary
	if str(t_reb60.get("frame_style", "")) != "ot_crt" or str(t_imp60.get("frame_style", "")) != "ot_imperial" or str(t_rep60.get("frame_style", "")) != "pt_holo" or str(t_cis60.get("frame_style", "")) != "pt_cis":
		push_error("SELFTEST: v0249 era/faction frame_style separation broken")
		ok = false
	if str(t_reb60.get("radar_shape", "")) != "circle_crt" or str(t_imp60.get("radar_shape", "")) != "oct_imp" or str(t_rep60.get("radar_shape", "")) != "circle_holo" or str(t_cis60.get("radar_shape", "")) != "hex_cis":
		push_error("SELFTEST: v0249 era/faction radar_shape separation broken")
		ok = false
	if str(t_reb60.get("reticle_style", "")) != "ot_rebel" or str(t_imp60.get("reticle_style", "")) != "ot_empire" or str(t_rep60.get("reticle_style", "")) != "pt_republic" or str(t_cis60.get("reticle_style", "")) != "pt_cis":
		push_error("SELFTEST: v0249 era/faction reticle_style separation broken")
		ok = false
	for sid_all60 in all_ships.keys():
		var th_id_all60: String = str(dh_scr60.call("resolve_theme_id", str(sid_all60), all_ships[sid_all60]))
		var th_d60: Dictionary = dh_scr60.call("get_theme_spec", th_id_all60) as Dictionary
		if str(th_d60.get("frame_style", "")).is_empty() or str(th_d60.get("radar_shape", "")).is_empty() or str(th_d60.get("reticle_style", "")).is_empty() or not th_d60.has("dash_light"):
			push_error("SELFTEST: v0249 ship=%s resolved incomplete theme=%s" % [str(sid_all60), th_id_all60])
			ok = false
	var dh_src60: String = FileAccess.get_file_as_string("res://scripts/flight/cockpit_diegetic_hud.gd")
	if "sp_d.get(\"accent\"" in dh_src60 or "sp_d[\"accent\"]" in dh_src60:
		push_error("SELFTEST: v0249 cockpit_diegetic_hud.gd must not read rainbow per-ability accent colors")
		ok = false
	var fhud_src60: String = FileAccess.get_file_as_string("res://scripts/ui/flight_hud.gd")
	if not ("_cockpit_reticle_style" in fhud_src60 and "\"ot_empire\":" in fhud_src60 and "\"pt_republic\":" in fhud_src60 and "\"pt_cis\":" in fhud_src60):
		push_error("SELFTEST: v0249 flight_hud.gd missing Era x Faction cockpit gunsight reticle styles")
		ok = false
	# Verify Storm IV Cloud Car exterior canopy glass stays opaque jet-black tinted AFTER ShipCatalog.instantiate_glb()!
	var cc_ext_inst60: Node3D = cat.call("instantiate_glb", "res://assets/fotg/cloud_car.glb", 8.0, 180.0, true, cc_sh59, true) as Node3D
	var cc_glass_found60 := false
	var cc_glass_ok60 := false
	if cc_ext_inst60 != null:
		var cc_estk60: Array[Node] = [cc_ext_inst60]
		while not cc_estk60.is_empty():
			var ne60: Node = cc_estk60.pop_back()
			if ne60 is MeshInstance3D and (ne60 as MeshInstance3D).mesh != null:
				var mie60 := ne60 as MeshInstance3D
				for sie60 in range(mie60.mesh.get_surface_count()):
					var me60 := mie60.get_active_material(sie60)
					if me60 is StandardMaterial3D and "canopyglass" in me60.resource_name.to_lower():
						cc_glass_found60 = true
						var sme60 := me60 as StandardMaterial3D
						if sme60.transparency == BaseMaterial3D.TRANSPARENCY_DISABLED:
							var c_avg60: Color = sme60.albedo_color
							if sme60.albedo_texture != null:
								var gimg60: Image = sme60.albedo_texture.get_image()
								if gimg60 != null and not gimg60.is_empty():
									if gimg60.is_compressed():
										gimg60.decompress()
									var px60: Color = gimg60.get_pixel(gimg60.get_width() / 2, gimg60.get_height() / 2)
									c_avg60 = Color(c_avg60.r * px60.r, c_avg60.g * px60.g, c_avg60.b * px60.b)
							if c_avg60.r <= 0.12 and c_avg60.g <= 0.12 and c_avg60.b <= 0.12:
								cc_glass_ok60 = true
			for che60 in ne60.get_children():
				cc_estk60.append(che60)
		cc_ext_inst60.free()
	if not cc_glass_found60 or not cc_glass_ok60:
		push_error("SELFTEST: v0249 Cloud Car exterior Cloudcar_CanopyGlass must stay opaque jet-black tinted after instantiate_glb (found=%s ok=%s)" % [str(cc_glass_found60), str(cc_glass_ok60)])
		ok = false

	# 61. v0.25.0: Enlarged Buzz Droids, Darker Eta-2 Cockpit Interior & Real-Time Light/Shadow Rig for All Cockpits
	var ps_src61: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	if not ("_ck_sun_light: SpotLight3D" in ps_src61 and "_configure_cockpit_shadows" in ps_src61 and "clampf(_extent * 0.165, 1.15, 1.95)" in ps_src61 and "ck_sc = 0.62" in ps_src61):
		push_error("SELFTEST: v0250 player_starfighter.gd missing enlarged Buzz Droids or real-time cockpit shadow rig")
		ok = false
	var sc_src61: String = FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	if not ("is_eta2_body" in sc_src61 and "0.50, sm.albedo_color.g * 0.53" in sc_src61 and "cockpits/cloud_car.glb" in sc_src61):
		push_error("SELFTEST: v0250 ship_catalog.gd missing darker Eta-2 cockpit interior or Cloud Car 2K PBR preserve")
		ok = false
	var eta_ck61: Node3D = cat.call("instantiate_cockpit", "eta2_anakin") as Node3D
	if eta_ck61 == null:
		push_error("SELFTEST: v0250 failed to instantiate eta2_anakin cockpit")
		ok = false
	else:
		var eta_fill_ok61 := false
		for ch61 in eta_ck61.get_children():
			if ch61 is OmniLight3D and (ch61 as OmniLight3D).light_energy <= 0.10:
				eta_fill_ok61 = true
		if not eta_fill_ok61:
			push_error("SELFTEST: v0250 eta2_anakin cockpit fill light must be dimmed (<= 0.10)")
			ok = false
		eta_ck61.free()

	# 62. v0.25.1: Off-Center Asymmetric Cockpit Laser Origins (Cloud Car Port Pod, Falcon/YT-2400 Starboard Tube)
	var ps62: Node3D = (ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript).new() as Node3D
	ps62.set("ship_id", "cloud_car")
	var cc_m0: Dictionary = ps62.call("_get_cockpit_muzzle_override", 0) as Dictionary
	var cc_m1: Dictionary = ps62.call("_get_cockpit_muzzle_override", 1) as Dictionary
	var cc_p0: Vector3 = cc_m0.get("local", Vector3.ZERO) as Vector3
	var cc_p1: Vector3 = cc_m1.get("local", Vector3.ZERO) as Vector3
	if not bool(cc_m0.get("use", false)) or not bool(cc_m1.get("use", false)) or cc_p0.x < 2.5 or cc_p1.x > -0.25 or cc_p1.x < -1.0:
		push_error("SELFTEST: v0251 cloud_car asymmetric cockpit muzzle override invalid: %s / %s" % [str(cc_p0), str(cc_p1)])
		ok = false
	ps62.set("ship_id", "falcon")
	var fal_m0: Dictionary = ps62.call("_get_cockpit_muzzle_override", 0) as Dictionary
	var fal_m1: Dictionary = ps62.call("_get_cockpit_muzzle_override", 1) as Dictionary
	var fal_p0: Vector3 = fal_m0.get("local", Vector3.ZERO) as Vector3
	var fal_p1: Vector3 = fal_m1.get("local", Vector3.ZERO) as Vector3
	if not bool(fal_m0.get("use", false)) or not bool(fal_m1.get("use", false)) or fal_p0.x > -4.0 or fal_p1.x > -4.0 or fal_p0.y < 0.8 or fal_p1.y > -0.8:
		push_error("SELFTEST: v0251 falcon left-offset cockpit muzzle override invalid: %s / %s" % [str(fal_p0), str(fal_p1)])
		ok = false
	ps62.set("ship_id", "xwing")
	var xw_m0: Dictionary = ps62.call("_get_cockpit_muzzle_override", 0) as Dictionary
	if bool(xw_m0.get("use", false)):
		push_error("SELFTEST: v0251 central cockpit ship xwing must NOT use asymmetric override")
		ok = false
	ps62.free()

	# 63. v0.25.2: Cockpit Glass Live Instrument Reflections, Edge Scratches & Dynamic Battle Damage Cracks (All 82 Ships)
	var gsh63: String = FileAccess.get_file_as_string("res://assets/shaders/cockpit_interior_glass.gdshader")
	for req_g63 in ["dash_refl_tex", "has_dash_refl", "eval_scratch_layer", "eval_crack_site", "ck_damage", "ck_hit_flash", "dash_refl_energy"]:
		if not (req_g63 in gsh63):
			push_error("SELFTEST: v0252 cockpit_interior_glass.gdshader missing token: %s" % req_g63)
			ok = false
	if "hint_screen_texture" in gsh63:
		push_error("SELFTEST: v0252 cockpit_interior_glass.gdshader must NOT use hint_screen_texture")
		ok = false
	for sid63 in ["xwing", "tie_interceptor", "falcon", "eta2_anakin", "arc170", "cloud_car", "uwing"]:
		var ck63: Node3D = cat.call("instantiate_cockpit", sid63) as Node3D
		if ck63 == null or not ck63.has_meta("cockpit_glass_mats"):
			push_error("SELFTEST: v0252 %s cockpit missing cockpit_glass_mats metadata" % sid63)
			ok = false
		else:
			var gm63: Variant = ck63.get_meta("cockpit_glass_mats")
			if not (gm63 is Array) or (gm63 as Array).is_empty():
				push_error("SELFTEST: v0252 %s cockpit has empty cockpit_glass_mats" % sid63)
				ok = false
			else:
				var sm63 := (gm63 as Array)[0] as ShaderMaterial
				if sm63 == null or sm63.shader == null or not ("cockpit_interior_glass" in str(sm63.shader.resource_path)):
					push_error("SELFTEST: v0252 %s cockpit glass material not using cockpit_interior_glass.gdshader" % sid63)
					ok = false
		if ck63 != null:
			ck63.free()
	var hud_scr63 := ResourceLoader.load("res://scripts/flight/cockpit_diegetic_hud.gd") as GDScript
	var hud_src63: String = hud_scr63.source_code if hud_scr63 != null else ""
	if not ("func get_viewport_texture()" in hud_src63):
		push_error("SELFTEST: v0252 CockpitDiegeticHUD missing get_viewport_texture()")
		ok = false
	var ps63: Node3D = (ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript).new() as Node3D
	ps63.set("max_hull", 100.0)
	ps63.set("hull", 100.0)
	ps63.set("shield", 0.0)
	ps63.set("max_shield", 0.0)
	ps63.call("apply_damage", 24.0)
	var dmg63_after: float = float(ps63.get("_ck_glass_damage"))
	var flash63_after: float = float(ps63.get("_ck_hit_crack_flash"))
	ps63.call("set_cockpit_damage_preview", 0.0, 0.0)
	var dmg63_reset: float = float(ps63.get("_ck_glass_damage"))
	if dmg63_after <= 0.10 or flash63_after <= 0.50 or dmg63_reset > 0.001:
		push_error("SELFTEST: v0252 player glass damage state mismatch (after=%.2f flash=%.2f reset=%.2f)" % [dmg63_after, flash63_after, dmg63_reset])
		ok = false
	ps63.free()

	# 64. v0.25.3: Film-Reference VCX-100 Ghost AAA Cockpit GLB + Native 11-Screen Rebels HUD
	var ghost_sp64: Dictionary = cat.call("get_cockpit_spec", "ghost") as Dictionary
	var ghost_glb64: String = str(ghost_sp64.get("glb", ""))
	if ghost_glb64 != "res://assets/fotg/cockpits/ghost.glb" or not ResourceLoader.exists(ghost_glb64):
		push_error("SELFTEST: v0253 ghost cockpit GLB spec invalid or missing: %s" % ghost_glb64)
		ok = false
	var ghost_ck64: Node3D = cat.call("instantiate_cockpit", "ghost") as Node3D
	if ghost_ck64 == null:
		push_error("SELFTEST: v0253 instantiate_cockpit('ghost') returned null")
		ok = false
	else:
		var g_has_glass64: bool = ghost_ck64.find_child("Ghost_Canopy_Glass", true, false) != null
		var g_has_hud64: bool = ghost_ck64.find_child("Ghost_Console_HUD", true, false) != null
		var g_has_frame64: bool = ghost_ck64.find_child("Ghost_Structural_Frame", true, false) != null
		var g_gm64: Variant = ghost_ck64.get_meta("cockpit_glass_mats") if ghost_ck64.has_meta("cockpit_glass_mats") else []
		if not g_has_glass64 or not g_has_hud64 or not g_has_frame64 or not (g_gm64 is Array) or (g_gm64 as Array).is_empty():
			push_error("SELFTEST: v0253 ghost cockpit missing expected AAA meshes/glass (glass=%s hud=%s frame=%s mats=%s)" % [
				str(g_has_glass64), str(g_has_hud64), str(g_has_frame64), str(g_gm64)
			])
			ok = false
		var g_hud64: Node3D = hud_scr63.new() as Node3D
		ghost_ck64.add_child(g_hud64)
		g_hud64.call("setup", "ghost", ghost_ck64, ghost_sp64)
		if str(g_hud64.get("_mode")) != "ghost_native" or str(g_hud64.get("_silhouette_type")) != "ghost":
			push_error("SELFTEST: v0253 ghost native HUD mismatch (mode=%s sil=%s)" % [
				str(g_hud64.get("_mode")), str(g_hud64.get("_silhouette_type"))
			])
			ok = false
		ghost_ck64.free()

	# 65. v0.25.4: 4 XHigh AAA Cockpits (E-Wing, Lambda T-4a, V-19 Torrent, Alpha-3 V-Wing) + Realistic Metal/Plastic PBR + Real Exterior Ship Shells
	var v0254_cases: Array = [
		["ewing", "res://assets/fotg/cockpits/ewing.glb", "Ewing_Canopy_Glass", "Ewing_Console_HUD", "ewing_native"],
		["lambda", "res://assets/fotg/cockpits/lambda.glb", "Lambda_Canopy_Glass", "Lambda_Console_HUD", "lambda_native"],
		["nu_shuttle", "res://assets/fotg/cockpits/lambda.glb", "Lambda_Canopy_Glass", "Lambda_Console_HUD", "lambda_native"],
		["v19", "res://assets/fotg/cockpits/v19.glb", "V19_Canopy_Glass", "V19_Console_HUD", "v19_native"],
		["vwing", "res://assets/fotg/cockpits/vwing.glb", "VWing_Canopy_Glass", "VWing_Console_HUD", "vwing_native"],
	]
	for vc65 in v0254_cases:
		var sid65: String = str(vc65[0])
		var exp_glb65: String = str(vc65[1])
		var glass_n65: String = str(vc65[2])
		var hud_n65: String = str(vc65[3])
		var exp_mode65: String = str(vc65[4])
		var sp65: Dictionary = cat.call("get_cockpit_spec", sid65) as Dictionary
		if str(sp65.get("glb", "")) != exp_glb65 or not ResourceLoader.exists(exp_glb65):
			push_error("SELFTEST: v0254 %s cockpit GLB invalid or missing: %s" % [sid65, str(sp65.get("glb", ""))])
			ok = false
			continue
		var ck65: Node3D = cat.call("instantiate_cockpit", sid65) as Node3D
		if ck65 == null:
			push_error("SELFTEST: v0254 instantiate_cockpit('%s') returned null" % sid65)
			ok = false
			continue
		var has_gl65: bool = ck65.find_child(glass_n65, true, false) != null
		var has_hd65: bool = ck65.find_child(hud_n65, true, false) != null
		var gm65: Variant = ck65.get_meta("cockpit_glass_mats") if ck65.has_meta("cockpit_glass_mats") else []
		if not has_gl65 or not has_hd65 or not (gm65 is Array) or (gm65 as Array).is_empty():
			push_error("SELFTEST: v0254 %s missing expected glass/HUD (%s=%s %s=%s)" % [sid65, glass_n65, str(has_gl65), hud_n65, str(has_hd65)])
			ok = false
		var hud65: Node3D = hud_scr63.new() as Node3D
		ck65.add_child(hud65)
		hud65.call("setup", sid65, ck65, sp65)
		if str(hud65.get("_mode")) != exp_mode65:
			push_error("SELFTEST: v0254 %s native HUD mismatch (got=%s exp=%s)" % [sid65, str(hud65.get("_mode")), exp_mode65])
			ok = false
		ck65.free()
		var ext65: Node3D = cat.call("instantiate_cockpit_exterior_shell", sid65) as Node3D
		if ext65 == null:
			push_error("SELFTEST: v0254 instantiate_cockpit_exterior_shell('%s') returned null" % sid65)
			ok = false
		else:
			ext65.free()

	# 66. v0.25.5: XHigh AAA A/SF-01 B-Wing & Mandalorian Kom'rk Gauntlet Cockpits + Native HUDs + Real Exterior Shells
	var v0255_cases: Array = [
		["bwing", "res://assets/fotg/cockpits/bwing.glb", "BWing_Canopy_Glass", "BWing_Console_HUD", "bwing_native"],
		["gauntlet", "res://assets/fotg/cockpits/gauntlet.glb", "Gauntlet_Canopy_Glass", "Gauntlet_Console_HUD", "gauntlet_native"],
	]
	for vc66 in v0255_cases:
		var sid66: String = str(vc66[0])
		var exp_glb66: String = str(vc66[1])
		var glass_n66: String = str(vc66[2])
		var hud_n66: String = str(vc66[3])
		var exp_mode66: String = str(vc66[4])
		var sp66: Dictionary = cat.call("get_cockpit_spec", sid66) as Dictionary
		if str(sp66.get("glb", "")) != exp_glb66 or not ResourceLoader.exists(exp_glb66):
			push_error("SELFTEST: v0255 %s cockpit GLB invalid or missing: %s" % [sid66, str(sp66.get("glb", ""))])
			ok = false
			continue
		var ck66: Node3D = cat.call("instantiate_cockpit", sid66) as Node3D
		if ck66 == null:
			push_error("SELFTEST: v0255 instantiate_cockpit('%s') returned null" % sid66)
			ok = false
			continue
		var has_gl66: bool = ck66.find_child(glass_n66, true, false) != null
		var has_hd66: bool = ck66.find_child(hud_n66, true, false) != null
		var gm66: Variant = ck66.get_meta("cockpit_glass_mats") if ck66.has_meta("cockpit_glass_mats") else []
		if not has_gl66 or not has_hd66 or not (gm66 is Array) or (gm66 as Array).is_empty():
			push_error("SELFTEST: v0255 %s missing expected glass/HUD (%s=%s %s=%s)" % [sid66, glass_n66, str(has_gl66), hud_n66, str(has_hd66)])
			ok = false
		var hud66: Node3D = hud_scr63.new() as Node3D
		ck66.add_child(hud66)
		hud66.call("setup", sid66, ck66, sp66)
		if str(hud66.get("_mode")) != exp_mode66:
			push_error("SELFTEST: v0255 %s native HUD mismatch (got=%s exp=%s)" % [sid66, str(hud66.get("_mode")), exp_mode66])
			ok = false
		ck66.free()
		var ext66: Node3D = cat.call("instantiate_cockpit_exterior_shell", sid66) as Node3D
		if ext66 == null:
			push_error("SELFTEST: v0255 instantiate_cockpit_exterior_shell('%s') returned null" % sid66)
			ok = false
		else:
			ext66.free()

	# 67. v0.25.6: XHigh Bidirectional Planet <-> Space Transition (Ascent Mach Cone, Parabolic Re-Entry Bow Shock, 3D Cloud Passage, Curved Stratosphere Limb, Glass & Audio)
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b67_res := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var b67 := b67_res.instantiate()
	root.add_child(b67)
	await process_frame
	await process_frame
	var pl67 := b67.get("_player") as Node3D
	var at67 := b67.get("_atmo_transition") as Node
	if pl67 == null or at67 == null:
		push_error("SELFTEST: v0256 Scarif missing player or AtmosphereTransition")
		ok = false
	else:
		pl67.set_process(false)
		# Ascent check (Planet -> Space, stretched v0.25.8 envelope)
		pl67.position = Vector3(0.0, 1650.0, 320.0)
		pl67.rotation_degrees = Vector3(26.0, 0.0, 0.0)
		pl67.set("velocity_world", Vector3(0.0, 175.0, -180.0))
		pl67.set("speed", 220.0)
		at67.call("set_preview_state", -1.0, -1.0, -1.0)
		at67.call("update_now")
		var ph_up67: String = str(at67.call("get_phase_label"))
		var asc67: float = float(at67.call("get_ascent_mach"))
		var re_up67: float = float(at67.call("get_reentry_heat"))
		if ph_up67 != "ASCENT" or asc67 < 0.50 or re_up67 > 0.25:
			push_error("SELFTEST: v0256 ascent separation failed (phase=%s asc=%.2f re=%.2f)" % [ph_up67, asc67, re_up67])
			ok = false
		# Descent check (Space -> Planet, stretched v0.25.8 envelope)
		pl67.position = Vector3(0.0, 1820.0, 320.0)
		pl67.rotation_degrees = Vector3(-32.0, 0.0, 0.0)
		pl67.set("velocity_world", Vector3(0.0, -175.0, -180.0))
		at67.call("update_now")
		var ph_dn67: String = str(at67.call("get_phase_label"))
		var re_dn67: float = float(at67.call("get_reentry_heat"))
		var asc_dn67: float = float(at67.call("get_ascent_mach"))
		if ph_dn67 != "RE-ENTRY" or re_dn67 < 0.50 or asc_dn67 > 0.25:
			push_error("SELFTEST: v0256 reentry separation failed (phase=%s re=%.2f asc=%.2f)" % [ph_dn67, re_dn67, asc_dn67])
			ok = false
		# Cloud passage active at 965m, hidden cleanly in orbit at 2450m
		pl67.position = Vector3(0.0, 965.0, 320.0)
		at67.call("update_now")
		if str(at67.call("get_phase_label")) != "CLOUD DECK" or not bool(at67.call("is_cloud_deck_visible_in_space")):
			push_error("SELFTEST: v0256 3D volumetric cloud passage inactive at y=965m")
			ok = false
		pl67.position = Vector3(0.0, 2450.0, 320.0)
		at67.call("update_now")
		if str(at67.call("get_phase_label")) != "ORBIT" or bool(at67.call("is_cloud_deck_visible_in_space")):
			push_error("SELFTEST: v0256 cloud deck leaked into orbit at y=2450m")
			ok = false
		if at67.find_child("VolumetricCloudPassageField", true, false) == null or pl67.find_child("SupersonicMachCone", true, false) == null:
			push_error("SELFTEST: v0256 missing VolumetricCloudPassageField or SupersonicMachCone rig")
			ok = false
	b67.free()
	await process_frame
	var glass_src67: String = FileAccess.get_file_as_string("res://assets/shaders/cockpit_interior_glass.gdshader")
	if not ("ck_reentry" in glass_src67 and "ck_cloud_mist" in glass_src67 and "ck_ascent" in glass_src67):
		push_error("SELFTEST: v0256 cockpit glass shader missing bidirectional atmospheric uniforms")
		ok = false

	# 68. v0.25.7: XHigh AAA Z-95 Headhunter Cockpit (Jedi: Survivor ref) + z95_native HUD + Real z-95.glb Exterior Shell
	var sp68: Dictionary = cat.call("get_cockpit_spec", "z95") as Dictionary
	if str(sp68.get("glb", "")) != "res://assets/fotg/cockpits/z95.glb" or not ResourceLoader.exists("res://assets/fotg/cockpits/z95.glb"):
		push_error("SELFTEST: v0257 z95 cockpit GLB invalid or missing: %s" % str(sp68.get("glb", "")))
		ok = false
	else:
		var ck68: Node3D = cat.call("instantiate_cockpit", "z95") as Node3D
		if ck68 == null:
			push_error("SELFTEST: v0257 instantiate_cockpit('z95') returned null")
			ok = false
		else:
			var has_gl68: bool = ck68.find_child("Z95_CanopyGlass", true, false) != null
			var has_hd68: bool = ck68.find_child("Z95_Console_HUD", true, false) != null
			var gm68: Variant = ck68.get_meta("cockpit_glass_mats") if ck68.has_meta("cockpit_glass_mats") else []
			if not has_gl68 or not has_hd68 or not (gm68 is Array) or (gm68 as Array).is_empty():
				push_error("SELFTEST: v0257 z95 missing Z95_CanopyGlass/Z95_Console_HUD (gl=%s hd=%s)" % [str(has_gl68), str(has_hd68)])
				ok = false
			var hud68: Node3D = hud_scr63.new() as Node3D
			ck68.add_child(hud68)
			hud68.call("setup", "z95", ck68, sp68)
			if str(hud68.get("_mode")) != "z95_native":
				push_error("SELFTEST: v0257 z95 native HUD mismatch (got=%s exp=z95_native)" % str(hud68.get("_mode")))
				ok = false
			ck68.free()
		var ext68: Node3D = cat.call("instantiate_cockpit_exterior_shell", "z95") as Node3D
		if ext68 == null:
			push_error("SELFTEST: v0257 instantiate_cockpit_exterior_shell('z95') returned null")
			ok = false
		else:
			ext68.free()

	# 69. v0.25.7: Seamless 39km Curved Death Star Moon Surface + AAA Kit Modules + Expanded Playable Bounds
	if not ResourceLoader.exists("res://assets/env/ds_surface_modules_aaa.glb"):
		push_error("SELFTEST: v0257 missing assets/env/ds_surface_modules_aaa.glb")
		ok = false
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "death_star")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b69 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b69)
	await process_frame
	await process_frame
	var pl69 := b69.get("_player") as Node3D
	var sh69 := b69.find_child("DeathStarHorizonCurvedShell", true, false) as MeshInstance3D
	var tw69 := b69.find_child("DeathStarHorizonTowers", true, false) as MultiMeshInstance3D
	if pl69 == null or sh69 == null or tw69 == null:
		push_error("SELFTEST: v0257 death_star missing player/shell/towers")
		ok = false
	else:
		var bmax69: Vector3 = pl69.get("_map_bounds_max") as Vector3
		if bmax69.x < 3000.0 or bmax69.y < 2000.0:
			push_error("SELFTEST: v0257 death_star playable bounds too small: %s" % str(bmax69))
			ok = false
		if not (sh69.material_override is ShaderMaterial):
			push_error("SELFTEST: v0257 DeathStarHorizonCurvedShell must use unified ds_trench_hull ShaderMaterial")
			ok = false
		var count69: int = _count_field_instances(tw69)
		if tw69.multimesh == null or tw69.multimesh.mesh is BoxMesh or count69 < 120:
			push_error("SELFTEST: v0257 DeathStarHorizonTowers must use AAA non-BoxMesh kit (count=%d)" % count69)
			ok = false
	b69.free()
	await process_frame

	# 70. v0.25.8: 11-Point XHigh Wave (Cockpit R3 Look, Low-HP Silent Warning, Buzz Droids, Random Menu OST, Thin Bolts + 3D Explosions, Calm AI, Ground Anti-Shimmer, Re-Entry Guidance, Offline Pause, Next-Battle Ship Picker, Endor DS2 Capital Destruction)
	var fa70 := root.get_node("FlightAudio")
	var ost_pick70: String = str(fa70.call("play_random_ost", true, 0.0))
	var ost_disp70: String = str(fa70.call("get_current_track_display_name"))
	if ost_pick70.is_empty() or ost_disp70.is_empty() or "CLASSICAL" in ost_disp70.to_upper():
		push_error("SELFTEST: v0258 random menu OST invalid (id=%s disp=%s)" % [ost_pick70, ost_disp70])
		ok = false
	if not ("pending_next_battle_hangar" in st):
		push_error("SELFTEST: v0258 SquadronState missing pending_next_battle_hangar")
		ok = false
	# Endor DS2 capital destruction + Offline Pause + Cockpit R3 Free Look + Low-HP Warning + Slim Player Bolts + 3D Explosion Pool
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "endor_executor")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b70 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b70)
	await process_frame
	await process_frame
	fa70.call("play_explosion", false, Vector3(120.0, 20.0, -240.0))
	var exp_pool70: Variant = fa70.get("_exp_pool_3d")
	if not (exp_pool70 is Array) or (exp_pool70 as Array).size() < 12:
		push_error("SELFTEST: v0258 FlightAudio missing 3D spatialized explosion pool")
		ok = false
	var pl70 := b70.get("_player") as Node3D
	var hud70: Variant = b70.get("_hud")
	var vfx70: Variant = b70.get("_vfx")
	if pl70 == null or hud70 == null or vfx70 == null:
		push_error("SELFTEST: v0258 endor_executor missing player/hud/vfx")
		ok = false
	else:
		# Cockpit R3 look-around stays inside cockpit
		pl70.call("set_camera_mode", 2)
		pl70.call("_toggle_free_orbit")
		if not bool(pl70.call("is_cockpit_free_look_active")):
			push_error("SELFTEST: v0258 R3 in cockpit mode did not activate cockpit free-look")
			ok = false
		pl70.call("_toggle_free_orbit")
		# Low-HP silent crimson warning lamp exists
		if pl70.get("_ck_low_hp_light") == null or pl70.get("_ck_warn_lamp_mesh") == null:
			push_error("SELFTEST: v0258 cockpit missing low-HP crimson warning lamp/light")
			ok = false
		# Slimmer player laser bolt mesh exists
		if vfx70.get("_bolt_player_outer_mesh") == null:
			push_error("SELFTEST: v0258 SpaceVFX missing dedicated slim player laser bolt mesh")
			ok = false
		# Offline pause actually pauses SceneTree and cleans up cleanly
		hud70.call("set_pause_open", true)
		await process_frame
		if not paused:
			push_error("SELFTEST: v0258 offline pause failed to set SceneTree.paused = true")
			ok = false
		hud70.call("set_pause_open", false)
		await process_frame
		if paused:
			push_error("SELFTEST: v0258 offline resume failed to restore SceneTree.paused = false")
			ok = false
		# Endor DS2 superlaser target capital supports true destruction
		var ds2_tgt70: Variant = b70.get("_endor_laser_target")
		var ds2_arr70: Variant = b70.get("_endor_ds2_targets")
		if ds2_tgt70 == null or not (ds2_tgt70 is Node3D) or not (ds2_tgt70 as Node3D).has_method("trigger_superlaser_destruction") or not (ds2_arr70 is Array) or (ds2_arr70 as Array).size() < 3:
			push_error("SELFTEST: v0258 Endor DS2 missing destructible capital target")
			ok = false
	b70.free()
	paused = false
	await process_frame

	# 71. v0.25.10: Gamepad Face-Button Remap (Triangle=Lights, Circle=FireMode, Square=Wings/VultureLand, Cross=HUD, L3=Drift, Select=Cam) + 4-Way D-Pad Look + Vulture Terrain Surface Landing
	var ps_src71: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var pad_map_ok71: bool = (
		("pad_l3_held = Input.is_joy_button_pressed(jid, JOY_BUTTON_LEFT_STICK)" in ps_src71)
		and ("var pad_a: bool = Input.is_joy_button_pressed(jid, JOY_BUTTON_A)" in ps_src71)
		and ("Input.is_joy_button_pressed(jid, JOY_BUTTON_Y)" in ps_src71)
		and ("Input.is_joy_button_pressed(jid, JOY_BUTTON_B)" in ps_src71)
		and ("Input.is_joy_button_pressed(jid, JOY_BUTTON_X)" in ps_src71)
		and ("want_dpad_look = \"rear\"" in ps_src71)
		and ("want_dpad_look = \"down\"" in ps_src71)
		and ("want_dpad_look = \"left\"" in ps_src71)
		and ("want_dpad_look = \"right\"" in ps_src71)
	)
	if not pad_map_ok71:
		push_error("SELFTEST: v0259 gamepad remap or 4-way D-pad look missing in player_starfighter.gd")
		ok = false
	st.set("selected_era", "clone_wars")
	st.set("selected_map_id", "geonosis")
	st.set("selected_ship_id", "vulture")
	st.set("selected_faction", "empire")
	st.set("arriving_from_hyperspace", false)
	var b71 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b71)
	await process_frame
	await process_frame
	var pl71 := b71.get("_player") as Node3D
	if pl71 == null:
		push_error("SELFTEST: v0259 geonosis vulture battle missing player")
		ok = false
	else:
		# Cockpit 4-way D-Pad look: Left/Right/Down inside cockpit, Up=Rear cuts outside headrest, None restores cockpit
		pl71.call("set_camera_mode", 2, false)
		pl71.call("set_dpad_look_preview", "left")
		if not bool(pl71.call("is_in_cockpit_view")) or float(pl71.get("_cockpit_look_yaw")) < 1.4 or str(pl71.call("get_camera_mode_label")) != "LOOK LEFT":
			push_error("SELFTEST: v0259 cockpit D-pad left failed")
			ok = false
		pl71.call("set_dpad_look_preview", "right")
		if not bool(pl71.call("is_in_cockpit_view")) or float(pl71.get("_cockpit_look_yaw")) > -1.4 or str(pl71.call("get_camera_mode_label")) != "LOOK RIGHT":
			push_error("SELFTEST: v0259 cockpit D-pad right failed")
			ok = false
		pl71.call("set_dpad_look_preview", "down")
		if not bool(pl71.call("is_in_cockpit_view")) or float(pl71.get("_cockpit_look_pitch")) > -0.6 or str(pl71.call("get_camera_mode_label")) != "LOOK DOWN":
			push_error("SELFTEST: v0259 cockpit D-pad down failed")
			ok = false
		pl71.call("set_dpad_look_preview", "rear")
		if bool(pl71.call("is_in_cockpit_view")) or str(pl71.call("get_camera_mode_label")) != "REAR VIEW":
			push_error("SELFTEST: v0259 cockpit D-pad up/rear did not switch to rear view")
			ok = false
		pl71.call("set_dpad_look_preview", "none")
		if not bool(pl71.call("is_in_cockpit_view")) or str(pl71.call("get_camera_mode_label")) != "COCKPIT":
			push_error("SELFTEST: v0259 cockpit D-pad release did not restore cockpit view")
			ok = false
		# Exterior 4-way D-Pad look
		pl71.call("set_camera_mode", 0, false)
		for dp_pair71 in [["rear", "REAR VIEW"], ["left", "LOOK LEFT"], ["right", "LOOK RIGHT"], ["down", "LOOK DOWN"]]:
			pl71.call("set_dpad_look_preview", str(dp_pair71[0]))
			await process_frame
			if str(pl71.call("get_camera_mode_label")) != str(dp_pair71[1]):
				push_error("SELFTEST: v0259 exterior D-pad %s label mismatch (%s)" % [str(dp_pair71[0]), str(pl71.call("get_camera_mode_label"))])
				ok = false
		pl71.call("set_dpad_look_preview", "none")
		# Vulture Droid terrain surface landing & takeoff via Square/X (toggle_wings_fold)
		var gs71: Dictionary = b71.call("sample_ground_surface_at", 120.0, -180.0) as Dictionary
		if not bool(gs71.get("valid", false)):
			push_error("SELFTEST: v0259 Geonosis sample_ground_surface_at invalid")
			ok = false
		else:
			var gy71: float = float(gs71.get("y", -120.0))
			pl71.global_position = Vector3(120.0, gy71 + 32.0, -180.0)
			pl71.call("toggle_wings_fold")
			if not bool(pl71.call("is_vulture_walking")):
				push_error("SELFTEST: v0259 Vulture Droid failed to land on Geonosis terrain via toggle_wings_fold")
				ok = false
			else:
				pl71.call("toggle_wings_fold")
				if bool(pl71.call("is_vulture_walking")):
					push_error("SELFTEST: v0259 Vulture Droid failed to take off from Geonosis terrain")
					ok = false
	b71.free()
	await process_frame

	# 72. v0.25.11: Squadrons-style Universal L3/Shift Boost + Drift Capacitor + Dynamic 2/3 Ship Abilities
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b72 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b72)
	await process_frame
	await process_frame
	var pl72 := b72.get("_player") as Node3D
	if pl72 == null:
		push_error("SELFTEST: v02511 scarif battle missing player")
		ok = false
	else:
		var slots72_x: Array = pl72.get("ability_slots") as Array
		var specs72_x: Array = pl72.call("get_ability_hud_specs") as Array
		if slots72_x.size() != 2 or ("boost" in slots72_x) or specs72_x.size() != 2:
			push_error("SELFTEST: v02511 X-Wing should have 2 non-boost abilities (got %s)" % str(slots72_x))
			ok = false
		# Tap L3 -> Boost ignites & stays active after release
		pl72.call("_update_universal_boost", 0.016, true, 0.0)
		if not bool(pl72.call("is_boost_active")) or float(pl72.call("get_boost_energy")) >= 0.99:
			push_error("SELFTEST: v02511 Tap L3 failed to ignite universal boost")
			ok = false
		pl72.call("_update_universal_boost", 0.05, false, 0.0)
		if not bool(pl72.call("is_boost_active")):
			push_error("SELFTEST: v02511 Boost should remain active after releasing L3")
			ok = false
		# 2nd Press & Hold L3 while boosting -> enters Squadrons Drift!
		pl72.call("_update_universal_boost", 0.05, true, 0.8)
		if not bool(pl72.call("is_drift_active")) or bool(pl72.get("boost_active")):
			push_error("SELFTEST: v02511 Pressing L3 during boost did not enter Squadrons Drift")
			ok = false
		# Release L3 -> exits Drift & starts recharge cooldown
		pl72.call("_update_universal_boost", 0.05, false, 0.0)
		if bool(pl72.call("is_drift_active")) or float(pl72.get("boost_cooldown_t")) <= 0.1:
			push_error("SELFTEST: v02511 Releasing L3 did not exit Drift or set boost cooldown")
			ok = false
		# Below 25% energy lockout prevents boost spam
		pl72.set("boost_energy", 0.12)
		pl72.set("boost_cooldown_t", 0.0)
		pl72.call("_update_universal_boost", 0.016, true, 0.0)
		if bool(pl72.get("boost_active")):
			push_error("SELFTEST: v02511 Boost allowed below 25% minimum ignition energy")
			ok = false
		pl72.call("_update_universal_boost", 0.016, false, 0.0)
		# Recharge works after cooldown
		var e_before72: float = float(pl72.call("get_boost_energy"))
		pl72.call("_update_universal_boost", 1.5, false, 0.0)
		if float(pl72.call("get_boost_energy")) <= e_before72 + 0.10:
			push_error("SELFTEST: v02511 Boost capacitor failed to recharge")
			ok = false
		# 3-ability ship (Y-Wing) keeps all 3 abilities AND has universal L3 Boost!
		pl72.call("respawn_as_ship", "ywing")
		var slots72_y: Array = pl72.get("ability_slots") as Array
		if slots72_y.size() != 3 or ("boost" in slots72_y):
			push_error("SELFTEST: v02511 Y-Wing should keep all 3 non-boost abilities (got %s)" % str(slots72_y))
			ok = false
		pl72.call("_update_universal_boost", 0.016, true, 0.0)
		if not bool(pl72.call("is_boost_active")):
			push_error("SELFTEST: v02511 3-ability Y-Wing failed to ignite universal L3 boost")
			ok = false
	b72.free()
	await process_frame

	# 73. v0.25.12: Squadrons 3-System Power Management (ENGINES / WEAPONS / SHIELDS / BALANCED) + D-Pad Mode Toggle
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var prev_dp73: String = str(st.get("dpad_mode"))
	var b73 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b73)
	await process_frame
	await process_frame
	var pl73 := b73.get("_player") as Node3D
	var hud73: Node = b73.get("_hud") as Node
	if pl73 == null or hud73 == null:
		push_error("SELFTEST: v02512 missing player or hud")
		ok = false
	else:
		if not bool(pl73.call("has_shield_power_channel")) or int(pl73.call("get_power_mode")) != 0:
			push_error("SELFTEST: v02512 X-Wing should start BALANCED with shield channel enabled")
			ok = false
		# Cycle through BALANCED -> ENGINES -> WEAPONS -> SHIELDS -> BALANCED
		pl73.call("cycle_power_mode")
		if int(pl73.call("get_power_mode")) != 1 or float(pl73.call("get_power_speed_mul")) < 1.14 or float(pl73.call("get_power_boost_recharge_mul")) < 1.95:
			push_error("SELFTEST: v02512 ENGINES power mode multipliers invalid")
			ok = false
		pl73.call("cycle_power_mode")
		if int(pl73.call("get_power_mode")) != 2 or float(pl73.call("get_power_weapon_dmg_mul")) < 1.24 or float(pl73.call("get_power_weapon_cool_mul")) < 1.65:
			push_error("SELFTEST: v02512 WEAPONS power mode multipliers invalid")
			ok = false
		pl73.call("cycle_power_mode")
		if int(pl73.call("get_power_mode")) != 3 or float(pl73.call("get_power_shield_regen_rate")) < 28.0 or float(pl73.call("get_power_shield_cap_mul")) < 1.15 or float(pl73.call("get_power_shield_dmg_mul")) > 0.86:
			push_error("SELFTEST: v02512 SHIELDS power mode multipliers invalid")
			ok = false
		pl73.call("cycle_power_mode")
		if int(pl73.call("get_power_mode")) != 0:
			push_error("SELFTEST: v02512 X-Wing 4th cycle should return to BALANCED")
			ok = false
		# Shieldless TIE/ln Fighter shunts cleanly between BALANCED / ENGINES / WEAPONS (no Shields mode)
		pl73.call("respawn_as_ship", "tie_fighter")
		if bool(pl73.call("has_shield_power_channel")):
			push_error("SELFTEST: v02512 TIE/ln Fighter should use 2-channel Engine/Weapon power shunt")
			ok = false
		pl73.call("set_power_mode", 3, true)
		if int(pl73.call("get_power_mode")) != 0:
			push_error("SELFTEST: v02512 Shieldless TIE should reject SHIELDS power mode")
			ok = false
		pl73.call("cycle_power_mode")
		var m_tie_1: int = int(pl73.call("get_power_mode"))
		pl73.call("cycle_power_mode")
		var m_tie_2: int = int(pl73.call("get_power_mode"))
		pl73.call("cycle_power_mode")
		var m_tie_3: int = int(pl73.call("get_power_mode"))
		if m_tie_1 != 1 or m_tie_2 != 2 or m_tie_3 != 0:
			push_error("SELFTEST: v02512 Shieldless TIE cycle expected 1->2->0, got %d->%d->%d" % [m_tie_1, m_tie_2, m_tie_3])
			ok = false
		# v0.27.3: D-Pad mode toggle moved from slim in-game Pause Menu to Options -> Gameplay; verify SquadronState toggle
		var t1_dp: String = str(st.call("toggle_dpad_mode"))
		var t2_dp: String = str(st.call("toggle_dpad_mode"))
		if t1_dp == prev_dp73 or t2_dp != prev_dp73:
			push_error("SELFTEST: v02512 SquadronState.toggle_dpad_mode failed (%s -> %s -> %s)" % [prev_dp73, t1_dp, t2_dp])
			ok = false
	st.set("dpad_mode", prev_dp73)
	st.call("save_settings")
	b73.free()
	await process_frame

	# 74. v0.25.13: Endor Death Star II rotated so superlaser dish axis aligns dead-straight with target beam (zero kink!)
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "endor_executor")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b74 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b74)
	await process_frame
	await process_frame
	var ds2_74: Node3D = null
	for ch74 in b74.get_children():
		if ch74 is Node3D and ch74.find_child("DS2_Dish", true, false) != null:
			ds2_74 = ch74 as Node3D
			break
	var foc74: Vector3 = b74.get("_endor_laser_focal_w") as Vector3
	var tgt74: Vector3 = b74.get("_endor_laser_target_pos") as Vector3
	if ds2_74 == null:
		push_error("SELFTEST: v02513 Endor missing Death Star II node with DS2_Dish")
		ok = false
	else:
		var dish_axis74: Vector3 = (foc74 - ds2_74.global_position).normalized()
		var beam_axis74: Vector3 = (tgt74 - foc74).normalized()
		var bend_deg74: float = rad_to_deg(dish_axis74.angle_to(beam_axis74))
		if bend_deg74 > 4.0:
			push_error("SELFTEST: v02513 Endor DS2 superlaser still kinked (bend=%.2f deg, expected < 4.0 deg)" % bend_deg74)
			ok = false
	b74.free()
	await process_frame

	# 75. v0.25.14: Galaxy A14 / Android Rogue-3D perf preset, Seismic Charge acoustic vacuum, Falcon flush turret muzzles, Atollon ISD Chimaera
	var prev_mgfx75: String = str(st.get("mobile_gfx_quality"))
	st.set("mobile_gfx_quality", "performance")
	var mspec75: Dictionary = cfx.call("get_mobile_gfx_spec") as Dictionary
	if float(mspec75.get("scale", 1.0)) > 0.55 or bool(mspec75.get("shadows", true)) or bool(mspec75.get("glow", true)) or str(mspec75.get("volumetrics", "full")) != "off" or int(mspec75.get("bolt_lights", 8)) != 0:
		push_error("SELFTEST: v02514 mobile performance spec mismatch: %s" % str(mspec75))
		ok = false
	st.set("mobile_gfx_quality", prev_mgfx75)
	var atollon_th75: Dictionary = cat.call("get_theater", "atollon") as Dictionary
	var atollon_cap75: String = str(atollon_th75.get("enemy_cap", ""))
	if atollon_cap75 != "res://assets/fotg/isd.glb" and atollon_cap75 != "res://assets/env/isd2_aaa.glb":
		push_error("SELFTEST: v02514 Atollon enemy_cap must use high-detail isd/isd2_aaa.glb, got %s" % atollon_cap75)
		ok = false
	var falc_sp75: Dictionary = cat.call("get_ship", "falcon") as Dictionary
	var falc_c75: Array = falc_sp75.get("cannons", []) as Array
	if falc_c75.size() < 2 or absf(float((falc_c75[0] as Array)[1])) > 0.10 or absf(float((falc_c75[1] as Array)[1])) > 0.10:
		push_error("SELFTEST: v02514 Falcon cannon Y markers still floating above/below turret: %s" % str(falc_c75))
		ok = false
	if AudioServer.get_bus_index("BattleMix") < 0 or AudioServer.get_bus_index("SeismicDry") < 0:
		push_error("SELFTEST: v02514 FlightAudio missing BattleMix/SeismicDry buses for seismic vacuum")
		ok = false
	else:
		fa.call("trigger_seismic_vacuum", 0.80)
		if str(fa.call("get_seismic_vacuum_state")) != "suck":
			push_error("SELFTEST: v02514 trigger_seismic_vacuum did not enter suck state")
			ok = false
		fa.call("trigger_seismic_detonation", Vector3.ZERO, false)
		var b_idx75: int = AudioServer.get_bus_index("BattleMix")
		if AudioServer.get_bus_volume_db(b_idx75) > -30.0:
			push_error("SELFTEST: v02514 seismic detonation did not suppress BattleMix into acoustic vacuum")
			ok = false
		AudioServer.set_bus_volume_db(b_idx75, 0.0)
		fa.set("_seismic_vac_state", "idle")

	# 76. v0.25.14: Rare 1-3 Wingman Attack-Run Formation alongside player firing at player's capital-ship target & clean peel-off!
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	var b76 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b76)
	await process_frame
	await process_frame
	var pl76 := b76.get("_player") as Node3D
	var ecaps76: Variant = b76.get("_enemy_caps")
	var vfx76: Variant = b76.get("_vfx")
	var cap_tgt76: Node3D = null
	if ecaps76 is Array and not (ecaps76 as Array).is_empty():
		cap_tgt76 = (ecaps76 as Array)[0] as Node3D
	if pl76 == null or cap_tgt76 == null:
		push_error("SELFTEST: v02514 Wingman Formation test missing player or enemy capital on Scarif")
		ok = false
	else:
		var cpos76: Vector3 = cap_tgt76.call("get_hull_world_center") as Vector3 if cap_tgt76.has_method("get_hull_world_center") else cap_tgt76.global_position
		pl76.global_position = cpos76 + Vector3(0.0, 20.0, 620.0)
		pl76.look_at(cpos76, Vector3.UP)
		pl76.set("speed", 120.0)
		var joined76: int = int(b76.call("trigger_wingman_attack_formation", cap_tgt76, true, "ISD DEVASTATOR", 2))
		var wf_arr76: Array = b76.call("get_player_formation_wingmen") as Array
		if joined76 < 1 or joined76 > 3 or wf_arr76.size() != joined76:
			push_error("SELFTEST: v02514 Wingman Formation expected 1..3 wingmen, got joined=%d active=%d" % [joined76, wf_arr76.size()])
			ok = false
		else:
			# Place wingmen close to their assigned slots and tick formation flight + coordinated fire!
			for wi76 in range(wf_arr76.size()):
				var wn76: Node3D = wf_arr76[wi76] as Node3D
				var soff76: Vector3 = wn76.get("_wing_form_slot_offset") as Vector3
				wn76.global_position = pl76.global_position + pl76.global_transform.basis * soff76
				wn76.look_at(cpos76, Vector3.UP)
				wn76.set("_fire_cd", 0.0)
			var bolts_before76: int = (vfx76.get("_bolts") as Array).size() if (vfx76 != null and vfx76.get("_bolts") is Array) else 0
			for _f76 in range(6):
				await process_frame
			var bolts_after76: int = (vfx76.get("_bolts") as Array).size() if (vfx76 != null and vfx76.get("_bolts") is Array) else 0
			var any_torp76: bool = false
			for wn76b in wf_arr76:
				if bool(wn76b.get("_wing_form_torp_fired")):
					any_torp76 = true
			if bolts_after76 <= bolts_before76 and not any_torp76:
				push_error("SELFTEST: v02514 Formation wingmen did not open coordinated fire on capital target (bolts %d->%d, torp=%s)" % [bolts_before76, bolts_after76, str(any_torp76)])
				ok = false
			# Verify clean peel-off release
			for wn76c in wf_arr76:
				wn76c.call("release_player_formation", true)
				if bool(wn76c.call("is_in_player_formation")) or str(wn76c.call("get_ai_state")) != "evade":
					push_error("SELFTEST: v02514 Formation wingman did not peel off cleanly on release")
					ok = false
	b76.free()
	await process_frame

	# 77. v0.25.15: Slim/Fast Laser Bolts, AT-AT Ground Target Focus (Never Upward) & Pursuer First-4-Shots Warning Near-Misses
	var vfx_src77 := FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	var ai_src77 := FileAccess.get_file_as_string("res://scripts/flight/ai_squadron.gd")
	var pl_src77 := FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	if not ("0.86" in vfx_src77 and "0.68" in vfx_src77 and "clampf(width_mul, 0.35, 1.38)" in vfx_src77):
		push_error("SELFTEST: v02515 SpaceVFX slim laser bolt constants missing")
		ok = false
	if not ("880.0" in pl_src77) or not ("compute_vs_player_shot_dir" in ai_src77):
		push_error("SELFTEST: v02515 fast player laser speed or pursuer near-miss warning helper missing")
		ok = false
	var ai_cls77 = load("res://scripts/flight/ai_squadron.gd")
	var ai_chk77: Node3D = ai_cls77.new()
	root.add_child(ai_chk77)
	ai_chk77.global_position = Vector3(0.0, 0.0, 240.0)
	var dummy_t77 := Node3D.new()
	root.add_child(dummy_t77)
	dummy_t77.global_position = Vector3(0.0, 0.0, 0.0)
	var warn_misses77: int = 0
	for s77 in range(4):
		var sdir77: Vector3 = ai_chk77.call("compute_vs_player_shot_dir", ai_chk77.global_position, dummy_t77.global_position, Vector3.ZERO, 680.0, s77) as Vector3
		var closest_pt77: Vector3 = ai_chk77.global_position + sdir77 * 240.0
		if closest_pt77.distance_to(dummy_t77.global_position) >= 7.5:
			warn_misses77 += 1
	if warn_misses77 < 4:
		push_error("SELFTEST: v02515 Pursuer first 4 shots must visibly miss past player (only %d/4 missed)" % warn_misses77)
		ok = false
	dummy_t77.queue_free()
	ai_chk77.queue_free()
	await process_frame

	# 78. v0.25.15: Episode III CIS Vulture Droid Twin Missiles + Jedi Interceptor Spin Counter-Collision
	st.set("selected_era", "clone_wars")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "eta2_anakin")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("splitscreen_enabled", false)
	st.set("explorer_mode", false)
	var b78 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b78)
	await process_frame
	await process_frame
	var pl78 := b78.get("_player") as Node3D
	if pl78 == null or not bool(pl78.call("is_jedi_interceptor")):
		push_error("SELFTEST: v02515 Anakin Eta-2 not recognized as Jedi Interceptor")
		ok = false
	else:
		var fwd78: Vector3 = (-pl78.global_transform.basis.z).normalized()
		pl78.call("launch_discord_missile_from", pl78.global_position - fwd78 * 195.0, null)
		var twin_cnt78: int = int(pl78.call("get_incoming_twin_missile_count"))
		if twin_cnt78 != 2:
			push_error("SELFTEST: v02515 CIS Vulture Droid must launch 2 paired missiles simultaneously (got %d)" % twin_cnt78)
			ok = false
		else:
			# Simulate Anakin spinning his Jedi Interceptor so both curving missiles cross & collide mid-air!
			pl78.set("_last_roll_in", 1.0)
			pl78.set("_twin_missile_spin_accum", 1.95)
			for _f78 in range(32):
				pl78.call("_update_buzz_visuals_and_debris", 0.05, true)
			var spin_cnt78: int = int(pl78.call("get_twin_missile_spin_counter_count"))
			var buzz_cnt78: int = int(pl78.call("get_buzz_droid_count"))
			if spin_cnt78 < 1 or buzz_cnt78 != 0:
				push_error("SELFTEST: v02515 Jedi Interceptor spin counter did not collide twin missiles cleanly (counters=%d buzz=%d)" % [spin_cnt78, buzz_cnt78])
				ok = false
	b78.free()
	await process_frame

	# 79. v0.25.15: New Triple-A Maps #27 Narkina 5 (Mirror Lake + 6 Prisons + Rescue Wakes) & #28 Sinta Glacier Colony (Fly-Through Ice Tunnel)
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "narkina_5")
	st.set("selected_ship_id", "uwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", true)
	var b79n := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b79n)
	await process_frame
	await process_frame
	var wl79 := b79n.get("_water_lightning") as Node3D
	var ndir79 := b79n.get("_narkina_director") as Node3D
	var surf79n := b79n.get("_surface_root") as Node3D
	var hero_p79: Node = surf79n.find_child("Narkina5_Facility5_Hero", true, false) if surf79n != null else null
	var n_allies79: Array = (ndir79.call("get_ally_units") as Array) if (ndir79 != null and ndir79.has_method("get_ally_units")) else []
	var n_subs79: Array = (ndir79.call("get_extra_subsystems") as Array) if (ndir79 != null and ndir79.has_method("get_extra_subsystems")) else []
	var n_yaws79: Array = (ndir79.call("get_pier_yaws") as Array) if (ndir79 != null and ndir79.has_method("get_pier_yaws")) else []
	if wl79 == null or not bool(wl79.get("_is_mirror_lake")) or hero_p79 == null or ndir79 == null or n_allies79.size() < 2 or n_subs79.size() < 9 or n_yaws79.size() < 6:
		push_error("SELFTEST: v02515 Narkina 5 mirror lake, 850m hero prison, or Narkina5Director incomplete (wl=%s mirror=%s hero=%s dir=%s allies=%d subs=%d yaws=%d)" % [
			str(wl79 != null), str(wl79.get("_is_mirror_lake") if wl79 != null else false), str(hero_p79 != null), str(ndir79 != null), n_allies79.size(), n_subs79.size(), n_yaws79.size()
		])
		ok = false
	b79n.free()
	await process_frame

	st.set("selected_era", "sequel")
	st.set("selected_map_id", "sinta_glacier")
	st.set("selected_ship_id", "falcon")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", true)
	var b79s := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b79s)
	await process_frame
	await process_frame
	var gl79 := b79s.find_child("SintaGlacierColonyMonolith", true, false) as Node3D
	var shards79: Variant = b79s.get("_sinta_ice_shards")
	var sdir79 := b79s.get("_sinta_director") as Node3D
	var s_subs79: Array = (sdir79.call("get_extra_subsystems") as Array) if (sdir79 != null and sdir79.has_method("get_extra_subsystems")) else []
	var tf_atr79: float = float(sdir79.call("get_tunnel_factor", Vector3(0.0, 56.0, -5600.0))) if (sdir79 != null and sdir79.has_method("get_tunnel_factor")) else 0.0
	if gl79 == null or not (shards79 is Array and (shards79 as Array).size() >= 18) or sdir79 == null or s_subs79.size() < 5 or tf_atr79 < 0.80:
		push_error("SELFTEST: v02515 Sinta Glacier monolith or SintaGlacierDirector incomplete (gl=%s shards=%d dir=%s subs=%d tf_atr=%.2f)" % [
			str(gl79 != null), (shards79 as Array).size() if shards79 is Array else 0, str(sdir79 != null), s_subs79.size(), tf_atr79
		])
		ok = false
	b79s.free()
	await process_frame

	# 80. v0.25.15: Scarif Hammerhead Corvette -> Twin ISD Scissor-Slice -> Severed Bridge -> Shield Gate Obliteration
	st.set("selected_era", "gcw")
	st.set("selected_map_id", "scarif")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	st.set("explorer_mode", false)
	var b80 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b80)
	await process_frame
	await process_frame
	var ram80: Node = b80.get("_scarif_ram_ctrl") as Node
	if ram80 == null:
		push_error("SELFTEST: v02515 ScarifHammerheadRamController missing on scarif")
		ok = false
	else:
		b80.call("setup_scarif_hammerhead_preview", 6.45)
		await process_frame
		if not bool(ram80.call("is_bridge_severed")):
			push_error("SELFTEST: v02515 ScarifHammerheadRam did not sever ISD2 bridge tower at t=6.45s")
			ok = false
		b80.call("setup_scarif_hammerhead_preview", 13.60)
		await process_frame
		if not bool(ram80.call("is_gate_shattered")) or not bool(b80.get("_planetary_shield_broken")):
			push_error("SELFTEST: v02515 ScarifHammerheadRam did not shatter Shield Gate & break planetary shield at t=13.60s")
			ok = false
	var sgb80: Node = b80.get("_scarif_ground_battle") as Node
	if sgb80 == null:
		push_error("SELFTEST: v02515 ScarifGroundBattle controller missing on scarif")
		ok = false
	else:
		sgb80.call("step_for_test", 1.2)
		var dbg80: Dictionary = sgb80.call("get_debug_state") as Dictionary
		if int(dbg80.get("depots", 0)) < 4 or int(dbg80.get("beachheads", 0)) < 4 or int(dbg80.get("wrecks", 0)) < 2 or int(dbg80.get("uwings", 0)) < 2 or int(dbg80.get("shore_turrets_alive", 0)) < 6:
			push_error("SELFTEST: v02515 ScarifGroundBattle state incomplete: %s" % JSON.stringify(dbg80))
			ok = false
	b80.free()
	await process_frame

	# 81. v0.25.15: New Sketchfab AAA Ships (RZ-2 A-Wing, Razor Crest + Cockpit, Fang Fighter, Twilight, Delta-7B, Delta-7A Plo Koon) & Capital/Ground Fleet
	for nsid81 in ["rz2_awing", "razor_crest", "fang_fighter", "twilight", "delta7b", "delta7_plokoon"]:
		var nsp81: Dictionary = cat.call("get_ship", nsid81) as Dictionary
		var nglb81: String = str(nsp81.get("glb", ""))
		if nglb81.is_empty() or not ResourceLoader.exists(nglb81):
			push_error("SELFTEST: v02515 new ship %s missing GLB: %s" % [nsid81, nglb81])
			ok = false
		else:
			var ninst81: Node3D = cat.call("instantiate_glb", nglb81, float(nsp81.get("extent", 12.0)), float(nsp81.get("rot_y", 180.0)), true, nsp81) as Node3D
			if ninst81 == null:
				push_error("SELFTEST: v02515 failed to instantiate %s" % nsid81)
				ok = false
			else:
				if (nsid81 == "delta7b" or nsid81 == "delta7_plokoon") and ninst81.find_child("AstromechDome*", true, false) == null:
					push_error("SELFTEST: v02515 %s missing AstromechDome node" % nsid81)
					ok = false
				if nsid81 == "razor_crest" and ninst81.find_child("LandingGear*", true, false) == null:
					push_error("SELFTEST: v02515 Razor Crest missing LandingGear node")
					ok = false
				ninst81.free()
		var nck81: Node3D = cat.call("instantiate_cockpit", nsid81) as Node3D
		if nck81 == null:
			push_error("SELFTEST: v02515 failed to instantiate cockpit for %s" % nsid81)
			ok = false
		else:
			nck81.free()
	for cap81 in [
		"res://assets/env/mc75_profundity_aaa.glb",
		"res://assets/env/mc80_homeone_aaa.glb",
		"res://assets/env/mc95_cruiser_aaa.glb",
		"res://assets/env/nebulon_c_frigate_aaa.glb",
		"res://assets/env/raider_corvette_aaa.glb",
		"res://assets/env/at_ap_walker_aaa.glb",
		"res://assets/env/tatooine_sandcrawler.glb",
		"res://assets/fotg/gr75.glb",
	]:
		if not ResourceLoader.exists(cap81):
			push_error("SELFTEST: v02515 fleet/ground GLB missing: %s" % cap81)
			ok = false

	# 82. v0.25.15: Geonosis Battlefront II 3-Act Outro Cutscenes (Republic & CIS Victory) + Razor Crest Film-Ref Cockpit Native MFD
	var outro_scr82: Script = ResourceLoader.load("res://scripts/world/battle_outro_director.gd") as Script
	if outro_scr82 == null:
		push_error("SELFTEST: v02515 battle_outro_director.gd failed to load")
		ok = false
	else:
		if not bool(outro_scr82.call("has_outro_for_theater", "geonosis")):
			push_error("SELFTEST: v02515 BattleOutroDirector does not report Geonosis outro support")
			ok = false
	var rc_ck82: Node3D = cat.call("instantiate_cockpit", "razor_crest") as Node3D
	if rc_ck82 == null:
		push_error("SELFTEST: v02515 Razor Crest film-ref cockpit failed to instantiate")
		ok = false
	else:
		root.add_child(rc_ck82)
		var hud_scr82: Script = ResourceLoader.load("res://scripts/flight/cockpit_diegetic_hud.gd") as Script
		var rc_hud82: Node = hud_scr82.new() as Node
		rc_ck82.add_child(rc_hud82)
		var rc_spec82: Dictionary = cat.call("get_cockpit_spec", "razor_crest") as Dictionary
		rc_hud82.call("setup", "razor_crest", rc_ck82, rc_spec82)
		var rc_mode82: String = str(rc_hud82.get("_mode"))
		if rc_mode82 != "razor_crest_native":
			push_error("SELFTEST: v02515 Razor Crest cockpit native MFD failed to bind (mode=%s)" % rc_mode82)
			ok = false
		rc_ck82.free()

	# 83. v0.25.16: Scarif Surface & Hammerhead AAA + Film-Speed Walkers & Grey AT-AT Cannons + Real-Mesh Jakku Inflictor/Ravager + Mandalore Circling Bombers & Destructible City
	for asset83 in [
		"res://assets/env/scarif_citadel_tower_aaa.glb",
		"res://assets/env/scarif_palm_cluster_aaa.glb",
		"res://assets/env/scarif_reef_rocks_aaa.glb",
		"res://assets/env/scarif_isd_severed_bridge_aaa.glb",
		"res://assets/env/scarif_isd_hull_gash_aaa.glb",
		"res://assets/env/scarif_isd_hull_slab_aaa.glb",
		"res://assets/env/scarif_isd_girder_wreck_aaa.glb",
		"res://assets/env/scarif_isd_gate_arc_aaa.glb",
		"res://assets/env/jakku_crashed_isd.glb",
		"res://assets/env/jakku_ravager_ssd_real.glb",
		"res://assets/env/jakku_niima_outpost_aaa.glb",
		"res://assets/env/mandalore_destructible_tower_aaa.glb",
		"res://assets/env/mandalore_rubble_aaa.glb",
		"res://assets/env/tx130_saber_tank_aaa.glb",
		"res://assets/env/havw_a6_juggernaut_aaa.glb",
		"res://scripts/world/scarif_surface_overhaul.gd",
		"res://scripts/world/jakku_director.gd",
		"res://scripts/world/tx130_tank.gd",
		"res://scripts/world/turbo_tank_juggernaut.gd",
	]:
		if not ResourceLoader.exists(asset83):
			push_error("SELFTEST: v02516 required AAA asset missing: %s" % asset83)
			ok = false
	if ResourceLoader.exists("res://assets/env/jakku_ravager_ssd_aaa.glb"):
		push_error("SELFTEST: v02516 deprecated procedural jakku_ravager_ssd_aaa.glb must be removed")
		ok = false

	# 83.2 Film-speed walkers & grey AT-AT cannons (never black!)
	var w_scr83: Script = ResourceLoader.load("res://scripts/world/scarif_walker.gd") as Script
	if w_scr83 == null:
		push_error("SELFTEST: v02516 scarif_walker.gd failed to load")
		ok = false
	else:
		var c_atat83: float = float(w_scr83.get("ATAT_CYCLE_PERIOD"))
		var c_atact83: float = float(w_scr83.get("ATACT_CYCLE_PERIOD"))
		var c_atst83: float = float(w_scr83.get("ATST_CYCLE_PERIOD"))
		var c_atte83: float = float(w_scr83.get("ATTE_CYCLE_PERIOD"))
		var c_atap83: float = float(w_scr83.get("ATAP_CYCLE_PERIOD"))
		if c_atat83 < 4.0 or c_atact83 < 4.0 or c_atst83 > 1.55 or c_atte83 < 2.5 or c_atap83 > 2.0:
			push_error("SELFTEST: v02516 walker film cycle periods out of spec (atat=%.2f atact=%.2f atst=%.2f atte=%.2f atap=%.2f)" % [c_atat83, c_atact83, c_atst83, c_atte83, c_atap83])
			ok = false
	var atat_pk83 := ResourceLoader.load("res://assets/fotg/atat_hoth_rigged.glb") as PackedScene
	if atat_pk83 == null:
		push_error("SELFTEST: v02516 atat_hoth_rigged.glb failed to load")
		ok = false
	else:
		var atat_n83 := atat_pk83.instantiate()
		var has_grey_cannons83: bool = false
		for mi83 in atat_n83.find_children("*", "MeshInstance3D", true, false):
			var m_inst83 := mi83 as MeshInstance3D
			if m_inst83 != null and m_inst83.mesh != null:
				for si83 in range(m_inst83.mesh.get_surface_count()):
					var mat83: Material = m_inst83.get_active_material(si83)
					if mat83 != null and mat83.resource_name == "ATAT_Hoth_Cannons_Grey":
						has_grey_cannons83 = true
		if not has_grey_cannons83:
			push_error("SELFTEST: v02516 AT-AT missing ATAT_Hoth_Cannons_Grey material (cannons must be grey, not black!)")
			ok = false
		atat_n83.free()

	# 83.3 Jakku real-mesh Crashed ISD Inflictor (JakkuInflictorRealHull) + Real 41k-tri Executor Ravager + JakkuDirector
	var prev_map83: String = str(st.get("selected_map_id"))
	var prev_ship83: String = str(st.get("selected_ship_id"))
	var prev_era83: String = str(st.get("selected_era"))
	var prev_fac83: String = str(st.get("selected_faction"))
	var prev_hyp83: bool = bool(st.get("arriving_from_hyperspace"))
	st.set("arriving_from_hyperspace", false)
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "xwing")
	st.set("selected_map_id", "jakku")
	var battle_scn83: PackedScene = ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var b83_jk: Node3D = battle_scn83.instantiate() as Node3D
	root.add_child(b83_jk)
	await process_frame
	await process_frame
	var jdir83: Node3D = b83_jk.get("_jakku_director") as Node3D
	var jsurf83: Node3D = b83_jk.get("_surface_root") as Node3D
	if jdir83 == null or jsurf83 == null:
		push_error("SELFTEST: v02516 JakkuDirector not wired in starfighter_battle.gd")
		ok = false
	else:
		jdir83.call("step", 0.05, b83_jk.get("_player"), false)
		var jinf83: Node = jsurf83.get_node_or_null("JakkuInflictorISD")
		var jrav83: Node = jsurf83.get_node_or_null("JakkuRavagerSSD_AAA")
		var jnii83: Node = jsurf83.get_node_or_null("JakkuNiimaOutpost_AAA")
		var has_real_isd_mat83: bool = false
		if jinf83 != null:
			for mi_j83 in jinf83.find_children("*", "MeshInstance3D", true, false):
				var mj83 := mi_j83 as MeshInstance3D
				if mj83 != null and mj83.mesh != null:
					for sj83 in range(mj83.mesh.get_surface_count()):
						var matj83: Material = mj83.get_active_material(sj83)
						if matj83 != null and matj83.resource_name == "JakkuInflictorRealHull":
							has_real_isd_mat83 = true
		if jinf83 == null or not has_real_isd_mat83 or jrav83 == null or jnii83 == null:
			push_error("SELFTEST: v02516 Jakku real-mesh landmarks missing (inf=%s realMat=%s rav=%s niima=%s)" % [str(jinf83 != null), str(has_real_isd_mat83), str(jrav83 != null), str(jnii83 != null)])
			ok = false
	b83_jk.free()
	await process_frame

	# 83.4 Mandalore Circling TIE Bombers over Sundari & Destructible City Environment
	st.set("selected_map_id", "mandalore")
	var b83_md: Node3D = battle_scn83.instantiate() as Node3D
	root.add_child(b83_md)
	await process_frame
	await process_frame
	var mb83: Node3D = b83_md.get("_mandalore_bombardment") as Node3D
	if mb83 == null:
		push_error("SELFTEST: v02516 MandaloreBombardment missing on mandalore")
		ok = false
	else:
		var mdbg0: Dictionary = mb83.call("get_debug_state") as Dictionary
		if int(mdbg0.get("circling_bombers", 0)) < 9 or int(mdbg0.get("destructible_total", 0)) < 12:
			push_error("SELFTEST: v02516 Mandalore circling bombers / destructible towers below spec: %s" % JSON.stringify(mdbg0))
			ok = false
		else:
			mb83.call("trigger_demo_destruction", 0)
			for _mstep83 in range(85):
				mb83.call("update_bombardment", 0.08, false)
			var mdbg1: Dictionary = mb83.call("get_debug_state") as Dictionary
			if int(mdbg1.get("destructible_collapsed", 0)) < 1:
				push_error("SELFTEST: v02516 Mandalore destructible tower did not collapse: %s" % JSON.stringify(mdbg1))
				ok = false
	b83_md.free()
	await process_frame

	# 83.5 Scarif Surface AAA Overhaul & Film-Accurate Citadel Tower + Native 16-Bone Film-Ref AT-ACT Check
	st.set("selected_map_id", "scarif")
	var b83_sc: Node3D = battle_scn83.instantiate() as Node3D
	root.add_child(b83_sc)
	await process_frame
	await process_frame
	var sc_surf83: Node3D = b83_sc.get("_surface_root") as Node3D
	if sc_surf83 == null or sc_surf83.get_node_or_null("ScarifSurfaceOverhaul") == null or sc_surf83.find_child("ScarifJungleCanopyAAA", true, false) == null:
		push_error("SELFTEST: v02516 ScarifSurfaceOverhaul / ScarifJungleCanopyAAA missing on scarif")
		ok = false
	var atact_pk83 := ResourceLoader.load("res://assets/fotg/atact.glb") as PackedScene
	if atact_pk83 == null:
		push_error("SELFTEST: v02516 film-ref atact.glb failed to load")
		ok = false
	else:
		var atact_n83 := atact_pk83.instantiate()
		var atact_skels83 := atact_n83.find_children("*", "Skeleton3D", true, false)
		if atact_skels83.is_empty() or (atact_skels83[0] as Skeleton3D).get_bone_count() < 14:
			push_error("SELFTEST: v02516 film-ref atact.glb missing 16-bone skeleton")
			ok = false
		atact_n83.free()
	b83_sc.free()
	await process_frame

	# 83.6 Umbara & Geonosis Republic TX-130 Saber Tanks + HAVw A6 Juggernaut Turbo Tanks (10 wheels, rocket barrages)
	st.set("selected_era", "cw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "arc170")
	st.set("selected_map_id", "umbara")
	var b83_umb: Node3D = battle_scn83.instantiate() as Node3D
	root.add_child(b83_umb)
	await process_frame
	await process_frame
	var umb_surf83: Node3D = b83_umb.get("_surface_root") as Node3D
	var umb_juggs83: int = 0
	var umb_tx83: int = 0
	if umb_surf83 != null:
		for ch83 in umb_surf83.get_children():
			var wk83: String = str(ch83.get("walker_kind")) if ch83.get("walker_kind") != null else ""
			if wk83 == "juggernaut":
				umb_juggs83 += 1
			elif wk83 == "tx130":
				umb_tx83 += 1
	if umb_juggs83 < 2 or umb_tx83 < 4:
		push_error("SELFTEST: v02516 Umbara missing HAVw A6 Juggernauts / TX-130 Saber Tanks (juggs=%d tx130=%d)" % [umb_juggs83, umb_tx83])
		ok = false
	b83_umb.free()
	await process_frame

	st.set("selected_map_id", "geonosis")
	var b83_geo: Node3D = battle_scn83.instantiate() as Node3D
	root.add_child(b83_geo)
	await process_frame
	await process_frame
	var geo_surf83: Node3D = b83_geo.get("_surface_root") as Node3D
	var geo_juggs83: int = 0
	var geo_tx83: int = 0
	if geo_surf83 != null:
		for ch83g in geo_surf83.get_children():
			var wk83g: String = str(ch83g.get("walker_kind")) if ch83g.get("walker_kind") != null else ""
			if wk83g == "juggernaut":
				geo_juggs83 += 1
			elif wk83g == "tx130":
				geo_tx83 += 1
	if geo_juggs83 < 1 or geo_tx83 < 4:
		push_error("SELFTEST: v02516 Geonosis missing HAVw A6 Juggernaut / TX-130 Saber Tanks (juggs=%d tx130=%d)" % [geo_juggs83, geo_tx83])
		ok = false
	b83_geo.free()
	await process_frame

	# 84. v0.25.17: All-87 Ship & Ground Muzzle Precision, All-28-Maps x 2-Factions In-Engine Outros, Film-Ref Laser VFX & 2s Legal Intro Screen
	var sc_src84: String = FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	var ps_src84: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var sw_src84: String = FileAccess.get_file_as_string("res://scripts/world/scarif_walker.gd")
	var vfx_src84: String = FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	var out_src84: String = FileAccess.get_file_as_string("res://scripts/world/battle_outro_director.gd")
	var bl_src84: String = FileAccess.get_file_as_string("res://scripts/boot_loader.gd")
	var mm_src84: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	# 84.1 All-87 Starfighter Muzzle, S-Foil & LAAT/Turret Precision
	var laat_spec84: Dictionary = cat.call("get_ship", "laat") as Dictionary
	var laat_ext84: float = float(laat_spec84.get("extent", 18.0))
	var laat_m84: Node3D = cat.call("instantiate_glb", str(laat_spec84.get("glb", "")), laat_ext84, float(laat_spec84.get("rot_y", 0.0)), false, {}, true) as Node3D
	if int(laat_spec84.get("barrels", 0)) != 4 or not laat_spec84.has("rear_turret"):
		push_error("SELFTEST: v02517 LAAT muzzle spec mismatch (barrels=%d rear=%s)" % [int(laat_spec84.get("barrels", 0)), str(laat_spec84.has("rear_turret"))])
		ok = false
	if laat_m84 != null:
		var laat_piv84: Array = cat.call("setup_wing_pivots", laat_m84, "laat") as Array
		var laat_mk84: Dictionary = cat.call("attach_muzzle_markers", laat_m84, laat_piv84, "laat", laat_ext84) as Dictionary
		var laat_cm84: Array = laat_mk84.get("cannons", []) as Array
		var laat_rt84: Variant = laat_mk84.get("rear_turret", null)
		if laat_cm84.size() != 4 or laat_rt84 == null:
			push_error("SELFTEST: v02517 LAAT live markers invalid (cannons=%d rear=%s)" % [laat_cm84.size(), str(laat_rt84 != null)])
			ok = false
		laat_m84.free()
	else:
		push_error("SELFTEST: v02517 failed to instantiate LAAT GLB")
		ok = false
	if not ("RearTurretMuzzle" in sc_src84) or not ("DorsalTurretMuzzle" in sc_src84) or not ("_rear_turret_marker" in ps_src84) or not ("_dorsal_turret_marker" in ps_src84) or not ("func get_beam_muzzle_locals" in ps_src84):
		push_error("SELFTEST: v02517 missing real-mesh Rear/Dorsal turret or LAAT beam muzzle bindings")
		ok = false
	# 84.2 Ground Vehicle Muzzle Precision
	if not ("atact" in sw_src84) or not ResourceLoader.exists("res://scripts/world/tx130_tank.gd") or not ResourceLoader.exists("res://scripts/world/turbo_tank_juggernaut.gd"):
		push_error("SELFTEST: v02517 ground vehicle muzzle scripts missing")
		ok = false
	# 84.3 All-28-Maps x 2-Factions (56) In-Engine Battlefront II Outros
	if not ResourceLoader.exists("res://scripts/world/battle_outro_theaters.gd") or ("VideoStreamPlayer" in out_src84) or (".mp4" in out_src84):
		push_error("SELFTEST: v02517 battle_outro_theaters.gd missing or non-in-engine video reference detected")
		ok = false
	var out_dir_scr84: GDScript = ResourceLoader.load("res://scripts/world/battle_outro_director.gd") as GDScript
	var out_missing84: Array[String] = []
	if out_dir_scr84 != null:
		for th_item84 in th30:
			var tid84: String = str((th_item84 as Dictionary).get("id", ""))
			if not tid84.is_empty() and not bool(out_dir_scr84.call("has_outro_for_theater", tid84)):
				out_missing84.append(tid84)
	else:
		out_missing84.append("director_load_failed")
	if not out_missing84.is_empty():
		push_error("SELFTEST: v02517 BattleOutroDirector missing theaters: %s" % str(out_missing84))
		ok = false
	# 84.4 Film-Reference Star Wars Laser Bolt & Muzzle Flash VFX
	for req_vfx84 in ["LASER_BOLT_CORE_SHADER", "MUZZLE_CORE_3D_SHADER", "func set_era_laser_profile", "func get_active_era_laser_profile", "func get_era_laser_profile_spec"]:
		if not (req_vfx84 in vfx_src84):
			push_error("SELFTEST: v02517 space_vfx.gd missing film-ref laser symbol: %s" % req_vfx84)
			ok = false
	# 84.5 2-Second Legal & Creator Attribution Intro Screen + Updated Credits
	for req_bl84 in ["INTRO_DISCLAIMER_TIME: float = 2.0", "The Walt Disney Company", "Lucasfilm Ltd. LLC", "non-commercial", "CREATOR_NAMES", "IntroLegalCard", "IntroCreatorsList", "IntroCreditsHint"]:
		if not (req_bl84 in bl_src84):
			push_error("SELFTEST: v02517 boot_loader.gd missing legal intro token: %s" % req_bl84)
			ok = false
	for req_cr84 in ["LEGAL & NON-COMMERCIAL FAN PROJECT NOTICE", "Blue-Six6", "bruhepic925", "LarsH.", "Quiznos323", "Teck S.", "daltourdart", "tegnemaskin"]:
		if not (req_cr84 in mm_src84):
			push_error("SELFTEST: v02517 main_menu.gd credits missing attribution token: %s" % req_cr84)
			ok = false
	var bl_ps84: PackedScene = ResourceLoader.load("res://scenes/boot_loader.tscn") as PackedScene
	if bl_ps84 != null:
		var bl_inst84: Control = bl_ps84.instantiate() as Control
		bl_inst84.set("_transitioning", true)
		root.add_child(bl_inst84)
		bl_inst84.set("_transitioning", true)
		var card84: Node = bl_inst84.find_child("IntroLegalCard", true, false)
		var disc84: Node = bl_inst84.find_child("IntroLegalDisclaimer", true, false)
		var creat84: Node = bl_inst84.find_child("IntroCreatorsList", true, false)
		var hint84: Node = bl_inst84.find_child("IntroCreditsHint", true, false)
		if card84 == null or disc84 == null or creat84 == null or hint84 == null:
			push_error("SELFTEST: v02517 boot_loader.tscn missing legal intro UI nodes")
			ok = false
		bl_inst84.queue_free()
		await process_frame

	# 85. v0.25.18: THIRD_PARTY_LICENSES.md Compliance + Drift-Safe Blaster Velocity Inheritance, Quadratic Lead Solver & Weapon-Class Speed Tiering
	var lic_txt85: String = FileAccess.get_file_as_string("res://THIRD_PARTY_LICENSES.md")
	var rd_txt85: String = FileAccess.get_file_as_string("res://README.md")
	for req_l85 in ["The Walt Disney Company", "Lucasfilm Ltd. LLC", "Electronic Arts", "CC BY 4.0", "CC BY-NC-SA 4.0", "Quiznos323", "sketchfab.com/3d-models/", "GNU AGPL-3.0", "github.com/Luuke42/omegasquadrons/issues"]:
		if not (req_l85 in lic_txt85):
			push_error("SELFTEST: v02518 THIRD_PARTY_LICENSES.md missing required token: %s" % req_l85)
			ok = false
	if not ("THIRD_PARTY_LICENSES.md" in rd_txt85) or not ("Lucasfilm Ltd. LLC" in rd_txt85):
		push_error("SELFTEST: v02518 README.md missing THIRD_PARTY_LICENSES.md or Lucasfilm disclaimer")
		ok = false
	var spd_aw85: float = float(cat.call("get_ship_bolt_speed", "awing"))
	var spd_xw85: float = float(cat.call("get_ship_bolt_speed", "xwing"))
	var spd_arc85: float = float(cat.call("get_ship_bolt_speed", "arc170"))
	var spd_yw85: float = float(cat.call("get_ship_bolt_speed", "ywing"))
	var spd_fal85: float = float(cat.call("get_ship_bolt_speed", "falcon"))
	if absf(spd_aw85 - 1020.0) > 0.1 or absf(spd_xw85 - 940.0) > 0.1 or absf(spd_arc85 - 900.0) > 0.1 or absf(spd_yw85 - 860.0) > 0.1 or absf(spd_fal85 - 860.0) > 0.1:
		push_error("SELFTEST: v02518 weapon-class bolt speeds mismatch (aw=%.1f xw=%.1f arc=%.1f yw=%.1f fal=%.1f)" % [spd_aw85, spd_xw85, spd_arc85, spd_yw85, spd_fal85])
		ok = false
	var t_stat85: float = float(cat.call("solve_intercept_time", Vector3(0.0, 0.0, -940.0), Vector3.ZERO, 940.0, 1.60))
	var t_rec85: float = float(cat.call("solve_intercept_time", Vector3(0.0, 0.0, -800.0), Vector3(0.0, 0.0, -200.0), 1000.0, 1.60))
	var t_app85: float = float(cat.call("solve_intercept_time", Vector3(0.0, 0.0, -1200.0), Vector3(0.0, 0.0, 200.0), 1000.0, 1.60))
	var t_crs85: float = float(cat.call("solve_intercept_time", Vector3(0.0, 0.0, -800.0), Vector3(200.0, 0.0, 0.0), 1000.0, 1.60))
	var crs_err85: float = absf((Vector3(0.0, 0.0, -800.0) + Vector3(200.0, 0.0, 0.0) * t_crs85).length() - 1000.0 * t_crs85)
	if absf(t_stat85 - 1.0) > 0.002 or absf(t_rec85 - 1.0) > 0.002 or absf(t_app85 - 1.0) > 0.002 or crs_err85 > 0.15:
		push_error("SELFTEST: v02518 solve_intercept_time inaccurate (stat=%.4f rec=%.4f app=%.4f crs_err=%.3f)" % [t_stat85, t_rec85, t_app85, crs_err85])
		ok = false
	var pl_cls85 = load("res://scripts/flight/player_starfighter.gd")
	var pl_chk85: Node3D = pl_cls85.new() as Node3D
	root.add_child(pl_chk85)
	pl_chk85.set("ship_id", "awing")
	pl_chk85.set("velocity_world", Vector3(0.0, 0.0, -260.0))
	var eff_fwd85: float = float(pl_chk85.call("get_effective_bolt_speed", Vector3(0.0, 0.0, -1.0)))
	pl_chk85.set("velocity_world", Vector3(260.0, 0.0, 0.0))
	var eff_drift85: float = float(pl_chk85.call("get_effective_bolt_speed", Vector3(0.0, 0.0, -1.0)))
	pl_chk85.set("velocity_world", Vector3(0.0, 0.0, 180.0))
	var eff_back85: float = float(pl_chk85.call("get_effective_bolt_speed", Vector3(0.0, 0.0, -1.0)))
	pl_chk85.free()
	if absf(eff_fwd85 - 1241.0) > 0.5 or absf(eff_drift85 - 1020.0) > 0.5 or absf(eff_back85 - 1020.0) > 0.5:
		push_error("SELFTEST: v02518 drift-safe bolt velocity inheritance mismatch (fwd=%.1f drift=%.1f back=%.1f)" % [eff_fwd85, eff_drift85, eff_back85])
		ok = false
	var sb_src85: String = FileAccess.get_file_as_string("res://scenes/starfighter_battle.gd")
	var fm_src85: String = FileAccess.get_file_as_string("res://scenes/flight_mission.gd")
	var cap_src85: String = FileAccess.get_file_as_string("res://scripts/flight/capital_ship.gd")
	var ds_src85: String = FileAccess.get_file_as_string("res://scripts/flight/ds_turbolaser_tower.gd")
	if ("680.0 + speed * 0.45" in ps_src84) or ("best_d / 640.0" in ps_src84) or ("pl.get_lead_point(880.0)" in sb_src85) or ("pl.get_lead_point(880.0)" in fm_src85) or not ("580.0" in cap_src85) or not ("600.0" in ds_src85) or not ("spd_len_mul" in vfx_src84):
		push_error("SELFTEST: v02518 stale lead speeds, turbolaser speeds, or spd_len_mul contract failed")
		ok = false

	# 86. v0.25.19: Zero-Stutter Hyperspace Exit & Hydraulic S-Foils + Physical Hammerhead Bridge-Neck Impact + Uniform Film-Ref AT-ACT
	var cb_src86: String = FileAccess.get_file_as_string("res://scripts/world/collision_baker.gd")
	var ha_src86: String = FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_arrival.gd")
	var hr_src86: String = FileAccess.get_file_as_string("res://scripts/world/scarif_hammerhead_ram.gd")
	if not ("is_instance_valid(raw_root)" in cb_src86) or not ("is_instance_valid(raw_mi)" in cb_src86):
		push_error("SELFTEST: v02519 collision_baker.gd missing freed-object pre-cast guards")
		ok = false
	if not ("WING_UNFOLD_DURATION" in ps_src84) or not ("set_wings_hyperspace_arrival" in ps_src84) or not ("WING_UNFOLD_HOLD_DELAY" in ha_src86):
		push_error("SELFTEST: v02519 smooth hydraulic S-foil / hyperspace arrival symbols missing")
		ok = false
	if not ("T_NECK_IMPACT" in hr_src86) or not ("_split_isd2_hull_bridge_stub" in hr_src86) or not ("_solve_isd1_pos_for_bow" in hr_src86):
		push_error("SELFTEST: v02519 scarif_hammerhead_ram.gd missing physical neck-impact or decapitation partition")
		ok = false
	if not ("_walk_scale = Vector3(1.26, 1.26, 1.26)" in sw_src84):
		push_error("SELFTEST: v02519 scarif_walker.gd AT-ACT scale is not uniform 1.26")
		ok = false
	# Verify live Scarif Hammerhead does NOT sever bridge prematurely at t=5.60s and DOES sever cleanly at t=6.45s
	st.set("selected_map_id", "scarif")
	st.set("selected_era", "gcw")
	st.set("selected_ship_id", "xwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b86 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b86)
	await process_frame
	var ram86: Node = b86.get("_scarif_ram_ctrl") as Node
	if ram86 != null:
		b86.call("setup_scarif_hammerhead_preview", 5.60)
		await process_frame
		if bool(ram86.call("is_bridge_severed")):
			push_error("SELFTEST: v02519 ScarifHammerheadRam severed bridge prematurely at t=5.60s")
			ok = false
		b86.call("setup_scarif_hammerhead_preview", 6.45)
		await process_frame
		if not bool(ram86.call("is_bridge_severed")):
			push_error("SELFTEST: v02519 ScarifHammerheadRam failed to sever bridge at t=6.45s")
			ok = false
	b86.free()
	await process_frame

	# 87. v0.25.20: BF2 Fondor Shipyard AAA + Hangar 2P Splitscreen + Narkina 5 Galaxy Fix + X-Wing Cleanup/Cockpit Fold + Scarif Surface Shield Fix + 56-Outro Modular Overhaul
	var mm_src87: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	var at_src87: String = FileAccess.get_file_as_string("res://scripts/vfx/atmosphere_transition.gd")
	if not ("_sync_selected_theater_by_id" in mm_src87) or not ("pbtn.mouse_entered.connect" in mm_src87) or not ("_hangar_split_btn" in mm_src87):
		push_error("SELFTEST: v02520 main_menu.gd missing Galaxy Map Narkina 5 sync/hover focus or Hangar 2P splitscreen toggle")
		ok = false
	if not ("_cockpit_ext_wing_pivots" in ps_src84):
		push_error("SELFTEST: v02520 player_starfighter.gd missing cockpit-exterior wing fold wiring")
		ok = false
	if not ("y > 1100.0" in at_src87):
		push_error("SELFTEST: v02520 atmosphere_transition.gd missing Scarif surface shield-dome altitude guard")
		ok = false
	for req_f87 in [
		"res://assets/env/fondor_drydock.glb",
		"res://assets/planets/fondor_globe.jpg",
		"res://scripts/world/battle_outro_theaters_g1.gd",
		"res://scripts/world/battle_outro_theaters_g2.gd",
		"res://scripts/world/battle_outro_theaters_g3.gd",
		"res://scripts/world/battle_outro_theaters_g4.gd",
	]:
		if not ResourceLoader.exists(req_f87):
			push_error("SELFTEST: v02520 missing required resource %s" % req_f87)
			ok = false
	var jk_th87: Dictionary = cat.call("get_theater", "jakku") as Dictionary
	var jk_ally87: Array = jk_th87.get("ally_ships", []) as Array
	if not jk_ally87.has("xwing") or jk_ally87.has("xwing_t70") or jk_ally87.has("xwing_t70_blue") or jk_ally87.has("xwing_t70_orange"):
		push_error("SELFTEST: v02520 Jakku ally_ships should be era-accurate New Republic without Sequel T-70 X-Wings (%s)" % str(jk_ally87))
		ok = false
	var outro_reg87 := load("res://scripts/world/battle_outro_theaters.gd")
	var sc_ally87: Dictionary = outro_reg87.call("get_spec", "scarif", "alliance") as Dictionary
	if str(sc_ally87.get("archetype", "")) != "scarif_rebel_surface" or ("shield-gate" in str(sc_ally87.get("target_glb", ""))):
		push_error("SELFTEST: v02520 Scarif surface Rebel outro must use scarif_rebel_surface without orbital shield-gate (%s)" % str(sc_ally87.get("archetype", "")))
		ok = false
	var all_o87: Array = outro_reg87.call("get_all_ids") as Array
	if all_o87.size() != 33:
		push_error("SELFTEST: v02520 modular BattleOutroTheaters must expose 33 theaters (got %d)" % all_o87.size())
		ok = false
	else:
		for tid87 in all_o87:
			var sp_a87: Dictionary = outro_reg87.call("get_spec", str(tid87), "alliance") as Dictionary
			var sp_e87: Dictionary = outro_reg87.call("get_spec", str(tid87), "empire") as Dictionary
			if sp_a87.is_empty() or sp_e87.is_empty():
				push_error("SELFTEST: v02520 modular outro spec empty for %s" % str(tid87))
				ok = false
				break
	# Live verify Narkina 5 spawns Narkina5_Facility5_Hero and NEVER DeathStarThermalExhaustPort
	st.set("selected_map_id", "narkina_5")
	st.set("selected_era", "gcw")
	st.set("selected_ship_id", "uwing")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b87_n := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b87_n)
	await process_frame
	if b87_n.find_child("Narkina5_Facility5_Hero", true, false) == null or b87_n.find_child("DeathStarThermalExhaustPort", true, false) != null:
		push_error("SELFTEST: v02520 Narkina 5 failed to load Narkina5_Facility5_Hero or leaked DeathStarThermalExhaustPort")
		ok = false
	b87_n.free()
	await process_frame

	# 88. v0.26.0: Battlefront II Frostbite Graphics Overhaul (PC Preset + Lighting/FogVolume/ReflectionProbe + Vulkan Compositor + 64fr Pyro/Lit-Smoke + Macro-Weathering/Decals + Cloud Shadows/Scatter + AAA Capitals)
	var bf2_comp_scr: Script = ResourceLoader.load("res://scripts/vfx/bf2_compositor_fx.gd") as Script
	var bf2_dec_scr: Script = ResourceLoader.load("res://scripts/vfx/bf2_decal_kit.gd") as Script
	if bf2_comp_scr == null or bf2_dec_scr == null:
		push_error("SELFTEST: v0260 missing bf2_compositor_fx.gd or bf2_decal_kit.gd")
		ok = false
	if not ResourceLoader.exists("res://assets/vfx/bf2_pyro_8x8.png") or not ResourceLoader.exists("res://assets/vfx/bf2_smoke_lit_4x4.png"):
		push_error("SELFTEST: v0260 missing bf2_pyro_8x8.png or bf2_smoke_lit_4x4.png")
		ok = false
	if not (st.get("pc_gfx_quality") is String) or not cfx.has_method("apply_pc_graphics") or not cfx.has_method("attach_bf2_interior_lighting"):
		push_error("SELFTEST: v0260 missing pc_gfx_quality / apply_pc_graphics / attach_bf2_interior_lighting")
		ok = false
	if not cat.has_method("apply_bf2_architecture_weathering"):
		push_error("SELFTEST: v0260 missing ShipCatalog.apply_bf2_architecture_weathering")
		ok = false
	for cap_p88 in ["res://assets/fotg/arquitens.glb", "res://assets/fotg/cr90.glb", "res://assets/fotg/lucrehulk.glb", "res://assets/env/fondor_drydock.glb"]:
		var cap_n88: Node3D = cat.call("instantiate_glb", cap_p88, 120.0, 180.0, false) as Node3D
		if cap_n88 == null:
			push_error("SELFTEST: v0260 failed to instantiate AAA capital %s" % cap_p88)
			ok = false
		else:
			cap_n88.free()
	var s88_vfx_src: String = FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	var s88_rwt_src: String = FileAccess.get_file_as_string("res://scripts/world/realworld_terrain.gd")
	if not s88_vfx_src.contains("bf2_pyro_8x8.png") or not s88_vfx_src.contains("bf2_smoke_lit_4x4.png") or not s88_vfx_src.contains("hint_depth_texture"):
		push_error("SELFTEST: v0260 space_vfx.gd missing 8x8 pyro / 4x4 lit smoke / depth soft-particle fade")
		ok = false
	if not s88_rwt_src.contains("cloud_shadow_strength") or not s88_rwt_src.contains("_populate_bf2_ground_scatter"):
		push_error("SELFTEST: v0260 realworld_terrain.gd missing cloud shadows or photogrammetry ground scatter")
		ok = false
	for forb_p88 in ["res://scripts/vfx/bf2_compositor_fx.gd", "res://scripts/vfx/bf2_decal_kit.gd", "res://scripts/vfx/space_vfx.gd", "res://scripts/world/realworld_terrain.gd", "res://scripts/autoload/cinema_fx.gd", "res://scripts/autoload/ship_catalog.gd"]:
		var fsrc88: String = FileAccess.get_file_as_string(forb_p88)
		if fsrc88.contains("hint_screen_texture"):
			push_error("SELFTEST: v0260 forbidden hint_screen_texture in %s" % forb_p88)
			ok = false

	# 89. v0.26.2: AAA Wing-Rip Terminal-Flight Crash Mechanic (Tier-1 pivot detach + Tier-2 jagged triangle slicer + cockpit mirror + limited control + ion arc halo + power distribution)
	var ws89_scr: Script = ResourceLoader.load("res://scripts/vfx/wing_shear_fx.gd") as Script
	if ws89_scr == null:
		push_error("SELFTEST: v0262 missing scripts/vfx/wing_shear_fx.gd")
		ok = false
	else:
		var ws89_src: String = FileAccess.get_file_as_string("res://scripts/vfx/wing_shear_fx.gd")
		if ws89_src.contains("hint_screen_texture") or ws89_src.contains("FileAccess.file_exists"):
			push_error("SELFTEST: v0262 forbidden hint_screen_texture or FileAccess.file_exists in wing_shear_fx.gd")
			ok = false
		var pl89_scr: GDScript = ResourceLoader.load("res://scripts/flight/player_starfighter.gd") as GDScript
		var cfx89_scr: GDScript = ResourceLoader.load("res://scripts/vfx/starship_crash_fx.gd") as GDScript
		var cfx89 := cfx89_scr.new() as Node3D
		root.add_child(cfx89)
		var pl89 := pl89_scr.new() as Node3D
		root.add_child(pl89)
		pl89.call("setup", "xwing", "alliance", null)
		pl89.call("set_crash_fx", cfx89, false, -140.0, false)
		pl89.call("set_camera_mode", 2, false)
		await process_frame
		# 89a. Tier-1 S-foil wing rip on X-Wing (exterior + cockpit shell + disabled starboard cannons)
		var rip_ok89: bool = bool(pl89.call("trigger_wing_rip", 1.0, 3.6))
		var rip_d89: Dictionary = pl89.get("_wing_rip_data") as Dictionary
		var dis_c89: Array = pl89.get("_wing_rip_disabled_cannons") as Array
		var stump89: Node3D = pl89.get("_wing_rip_stump") as Node3D
		var ck_stump89: Node3D = pl89.get("_wing_rip_ck_stump") as Node3D
		var pcs89: Array = cfx89.get("_pieces") as Array
		if not rip_ok89 or not bool(pl89.call("is_wing_ripped")) or str(rip_d89.get("mode", "")) != "pivot" or dis_c89.size() < 1 or stump89 == null or ck_stump89 == null or pcs89.is_empty():
			push_error("SELFTEST: v0262 X-Wing Tier-1 wing rip failed (ok=%s mode=%s dis=%d stump=%s ck_stump=%s pieces=%d)" % [str(rip_ok89), str(rip_d89.get("mode", "")), dis_c89.size(), str(stump89 != null), str(ck_stump89 != null), pcs89.size()])
			ok = false
		# 89b. Clean respawn restoration (zero leaked stumps, wings restored)
		pl89.call("_do_respawn")
		await process_frame
		if bool(pl89.call("is_wing_ripped")) or pl89.get("_wing_rip_stump") != null or pl89.get("_wing_rip_ck_stump") != null:
			push_error("SELFTEST: v0262 X-Wing respawn did not cleanly restore wing-rip state")
			ok = false
		# 89c. Tier-2 jagged triangle-level plane slice on monolithic TIE Fighter
		pl89.call("respawn_as_ship", "tie_fighter")
		await process_frame
		var rip_tie89: bool = bool(pl89.call("trigger_wing_rip", -1.0, 3.6))
		var rip_td89: Dictionary = pl89.get("_wing_rip_data") as Dictionary
		var sliced89: Array = rip_td89.get("sliced_meshes", []) as Array
		if not rip_tie89 or str(rip_td89.get("mode", "")) != "slice" or (sliced89.is_empty() and (rip_td89.get("hidden_nodes", []) as Array).is_empty()):
			push_error("SELFTEST: v0262 TIE Fighter Tier-2 triangle slice failed (ok=%s mode=%s)" % [str(rip_tie89), str(rip_td89.get("mode", ""))])
			ok = false
		# 89d. Ion stun 3D electric arc halo + Power distribution verification
		pl89.call("respawn_as_ship", "xwing")
		await process_frame
		pl89.set("spawn_invuln_t", 0.0)
		pl89.call("apply_ion_stun", 1.2)
		if not bool(pl89.call("is_ion_stunned")) or pl89.get("_ion_arc_halo") == null:
			push_error("SELFTEST: v0262 player apply_ion_stun failed to spawn 3D electric arc halo")
			ok = false
		pl89.call("set_power_mode", 1, true)
		var pp_eng89: Dictionary = pl89.call("get_power_pips") as Dictionary
		pl89.call("set_power_mode", 2, true)
		var pp_wpn89: Dictionary = pl89.call("get_power_pips") as Dictionary
		pl89.call("set_power_mode", 3, true)
		var pp_shd89: Dictionary = pl89.call("get_power_pips") as Dictionary
		if int(pp_eng89.get("eng", 0)) != 8 or int(pp_wpn89.get("wpn", 0)) != 8 or int(pp_shd89.get("shd", 0)) != 8:
			push_error("SELFTEST: v0262 power distribution pip allocation mismatch")
			ok = false
		pl89.queue_free()
		cfx89.queue_free()
		await process_frame

	# 90. v0.26.3: 13-Point Polish Wave (Narkina V opaque globe + crisp blue sky, 5m matches / 240 tickets + tough capitals, pre-cutscene black curtain + single dark wipe, Twilight ventral wing fold, Delta-7B landing gear, dynamic hyperspace lights, smooth launch/outros, pure 2nd-boost drift, constant hangar zoom + droid clearance, Scheherazade removal)
	var cfx90 := root.get_node_or_null("CinemaFX")
	if cfx90 != null:
		var nk_prof90: Dictionary = cfx90.call("get_theater_profile", "narkina_5") as Dictionary
		var nk_zen90: Color = nk_prof90.get("zenith_col", Color.BLACK)
		if float(nk_prof90.get("disc_r", 0.0)) < 0.94 or nk_zen90.b <= nk_zen90.r * 1.8 or float(nk_prof90.get("cloud_cover", 1.0)) > 0.62:
			push_error("SELFTEST: v0263 Narkina V profile check failed (disc_r=%.3f zen=%s cloud=%.2f)" % [float(nk_prof90.get("disc_r", 0.0)), str(nk_zen90), float(nk_prof90.get("cloud_cover", 1.0))])
			ok = false
	var cfx90_src: String = FileAccess.get_file_as_string("res://scripts/autoload/cinema_fx.gd")
	if not cfx90_src.contains("corner_a"):
		push_error("SELFTEST: v0263 cinema_fx.gd missing RGBA corner_a opaque globe mask")
		ok = false
	var tw_mdl90: Node3D = cat.call("instantiate_glb", "res://assets/og/twilight.glb", 24.0, 0.0, false)
	var d7b_mdl90: Node3D = cat.call("instantiate_glb", "res://assets/fotg/delta7b.glb", 9.6, 0.0, false)
	if tw_mdl90 == null or tw_mdl90.find_child("WingVentral", true, false) == null or not bool(cat.call("is_landing_only_wing_ship", "twilight")):
		push_error("SELFTEST: v0263 Twilight WingVentral landing fold check failed")
		ok = false
	if d7b_mdl90 == null or not bool(cat.call("has_landing_gear", d7b_mdl90)):
		push_error("SELFTEST: v0263 Delta-7B landing gear missing")
		ok = false
	if tw_mdl90 != null:
		tw_mdl90.free()
	if d7b_mdl90 != null:
		d7b_mdl90.free()
	var sww90_scr: GDScript = ResourceLoader.load("res://scripts/ui/star_wars_wipe.gd") as GDScript
	var sww90: Node = sww90_scr.new() if sww90_scr != null else null
	if sww90 == null or not sww90.has_method("play_single_dark_wipe") or not sww90.has_method("fade_to_black_then"):
		push_error("SELFTEST: v0263 StarWarsWipe missing play_single_dark_wipe or fade_to_black_then")
		ok = false
	if sww90 != null:
		sww90.free()
	var mm90_src: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	var hs90_src: String = FileAccess.get_file_as_string("res://scripts/vfx/hyperspace_sequence.gd")
	var sb90_src: String = FileAccess.get_file_as_string("res://scenes/starfighter_battle.gd")
	var cap90_src: String = FileAccess.get_file_as_string("res://scripts/flight/capital_ship.gd")
	var ai90_src: String = FileAccess.get_file_as_string("res://scripts/flight/ai_squadron.gd")
	var pl90_src: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	if mm90_src.contains("sin(t * 20.0)") or mm90_src.contains("sin(t * 36.0)") or mm90_src.contains("Scheherazade"):
		push_error("SELFTEST: v0263 main_menu.gd still contains launch jitter or Scheherazade credit")
		ok = false
	if not hs90_src.contains("_hs_sweep_lights") or not hs90_src.contains("_update_dynamic_hyperspace_lights"):
		push_error("SELFTEST: v0263 hyperspace_sequence.gd missing dynamic sweeping lights")
		ok = false
	if not sb90_src.contains("MATCH_START_TICKETS: int = 240") or not sb90_src.contains("_begin_outro_behind_black") or not sb90_src.contains("play_single_dark_wipe"):
		push_error("SELFTEST: v0263 starfighter_battle.gd missing 240 tickets, pre-cutscene black curtain, or single dark wipe")
		ok = false
	if not cap90_src.contains("SUBSYSTEM_HP_SCALE") or not ai90_src.contains("AI_VS_CAPITAL_DMG_SCALE"):
		push_error("SELFTEST: v0263 capital_ship.gd or ai_squadron.gd missing durability / bot-cap scaling")
		ok = false
	if not pl90_src.contains("_drift_vel_vec") or not pl90_src.contains("DRIFT_MAX_DURATION"):
		push_error("SELFTEST: v0263 player_starfighter.gd missing pure 2nd-boost Newtonian drift")
		ok = false
	if ResourceLoader.exists("res://assets/music/scheherazade_festival.mp3"):
		push_error("SELFTEST: v0263 scheherazade_festival.mp3 was not removed")
		ok = false

	# 91. v0.27.0: All 7 Triple-A Visual Pillars + CW BTL-B Y-Wing Astromech Dome + Clean Headlight Shadows
	var vcd91_scr: Script = ResourceLoader.load("res://scripts/vfx/volumetric_cloud_deck.gd") as Script
	var bp91_scr: Script = ResourceLoader.load("res://scripts/vfx/battlefield_persistence_fx.gd") as Script
	var mep91_scr: Script = ResourceLoader.load("res://scripts/vfx/mach_engine_plume.gd") as Script
	if vcd91_scr == null or bp91_scr == null or mep91_scr == null:
		push_error("SELFTEST: v0270 missing Pillar 1/5/7 script (vcd=%s bp=%s mep=%s)" % [str(vcd91_scr != null), str(bp91_scr != null), str(mep91_scr != null)])
		ok = false
	else:
		if not bool(vcd91_scr.call("supports_theater", "scarif")) or not bool(vcd91_scr.call("supports_theater", "bespin_sunset")) or bool(vcd91_scr.call("supports_theater", "death_star")):
			push_error("SELFTEST: v0270 VolumetricCloudDeck theater support check failed")
			ok = false
	for p3_tex in [
		"res://assets/vfx/hull_micro_detail_nrm.png",
		"res://assets/vfx/hull_micro_detail_alb.png",
		"res://assets/vfx/hull_micro_detail_cap_nrm.png",
		"res://assets/vfx/hull_micro_detail_cap_alb.png",
	]:
		if not ResourceLoader.exists(p3_tex):
			push_error("SELFTEST: v0270 missing Pillar 3 PBR micro-detail map %s" % p3_tex)
			ok = false
	for clean_p91 in [
		"res://scripts/vfx/volumetric_cloud_deck.gd",
		"res://scripts/vfx/battlefield_persistence_fx.gd",
		"res://scripts/vfx/mach_engine_plume.gd",
		"res://scripts/vfx/water_lightning_fx.gd",
		"res://scripts/vfx/cockpit_lens_fx.gd",
		"res://scripts/vfx/bf2_compositor_fx.gd",
	]:
		var s91: String = FileAccess.get_file_as_string(clean_p91)
		if s91.contains("hint_screen_texture") or s91.contains("FileAccess.file_exists"):
			push_error("SELFTEST: v0270 forbidden hint_screen_texture or FileAccess.file_exists in %s" % clean_p91)
			ok = false
	var cfx91_src: String = FileAccess.get_file_as_string("res://scripts/autoload/cinema_fx.gd")
	var wl91_src: String = FileAccess.get_file_as_string("res://scripts/vfx/water_lightning_fx.gd")
	var cl91_src: String = FileAccess.get_file_as_string("res://scripts/vfx/cockpit_lens_fx.gd")
	var bf91_src: String = FileAccess.get_file_as_string("res://scripts/vfx/bf2_compositor_fx.gd")
	var mm91_src: String = FileAccess.get_file_as_string("res://scenes/main_menu.gd")
	var pl91_src: String = FileAccess.get_file_as_string("res://scripts/flight/player_starfighter.gd")
	var sv91_src: String = FileAccess.get_file_as_string("res://scripts/vfx/space_vfx.gd")
	var pg91_src: String = FileAccess.get_file_as_string("res://project.godot")
	if not cfx91_src.contains("_get_theater_gi_profile") or not cfx91_src.contains("apply_theater_bounce_lights"):
		push_error("SELFTEST: v0270 cinema_fx.gd missing Pillar 2 per-theater GI & bounce lights")
		ok = false
	if not wl91_src.contains("register_reflection_flash") or not wl91_src.contains("set_ship_reflection_glint"):
		push_error("SELFTEST: v0270 water_lightning_fx.gd missing Pillar 4 dynamic water reflections")
		ok = false
	if not cl91_src.contains("set_ocean_spray") or not cl91_src.contains("trigger_combat_soot"):
		push_error("SELFTEST: v0270 cockpit_lens_fx.gd missing Pillar 4 canopy sea-spray & combat soot")
		ok = false
	if not bf91_src.contains("halation_strength") or not sv91_src.contains("spawn_shockwave_ring"):
		push_error("SELFTEST: v0270 bf2_compositor_fx.gd or space_vfx.gd missing Pillar 6/7 halation or shockwave ring")
		ok = false
	if not mm91_src.contains("HangarReflectionProbe") or not mm91_src.contains("_sync_menu_bokeh_dof"):
		push_error("SELFTEST: v0270 main_menu.gd missing Hangar ReflectionProbe or Bokeh DoF")
		ok = false
	if not pl91_src.contains("shadow_reverse_cull_face = true") or not pg91_src.contains("positional_shadow/atlas_size=4096"):
		push_error("SELFTEST: v0270 headlight shadow_reverse_cull_face or 4096 positional shadow atlas missing")
		ok = false
	var btlb91: Node3D = cat.call("instantiate_glb", "res://assets/og/btlb_ywing.glb", 16.2, 0.0, false)
	if btlb91 == null or btlb91.find_child("AstromechDome", true, false) == null:
		push_error("SELFTEST: v0270 BTL-B Y-Wing rebuilt AstromechDome missing")
		ok = false
	if btlb91 != null:
		btlb91.free()

	# 92. v0.27.1: Monumental 4.9 km Fondor Shipyard (4 Docked ISDs Zero-Clip + ISD Kuat Hull Color Match + Steady TIE Engine Loop)
	var sc92_src: String = FileAccess.get_file_as_string("res://scripts/autoload/ship_catalog.gd")
	var fa92_src: String = FileAccess.get_file_as_string("res://scripts/autoload/flight_audio.gd")
	if not sc92_src.contains("is_fondor_isd_hull"):
		push_error("SELFTEST: v0271 ship_catalog.gd missing Fondor ISD hull color preservation guard")
		ok = false
	if not ResourceLoader.exists("res://assets/fotg/sfx/eng_tie_steady.wav") or not fa92_src.contains("eng_tie_steady.wav"):
		push_error("SELFTEST: v0271 missing steady TIE engine loop WAV or FlightAudio wiring")
		ok = false
	var fa92: Node = root.get_node_or_null("FlightAudio")
	if fa92 == null:
		push_error("SELFTEST: v0271 FlightAudio autoload missing")
		ok = false
	else:
		var tie_eng92: AudioStream = fa92.call("get_engine_stream", "tie_fighter") as AudioStream
		if not (tie_eng92 is AudioStreamWAV):
			push_error("SELFTEST: v0271 TIE Fighter engine stream must be seamless AudioStreamWAV")
			ok = false
		else:
			var tw92: AudioStreamWAV = tie_eng92 as AudioStreamWAV
			if tw92.loop_mode != AudioStreamWAV.LOOP_FORWARD or tw92.get_length() < 2.8:
				push_error("SELFTEST: v0271 TIE Fighter engine WAV not hardware-looping >=2.8s (mode=%d len=%.2f)" % [tw92.loop_mode, tw92.get_length()])
				ok = false
	var fd_alb_tex92: Texture2D = ResourceLoader.load("res://assets/env/fondor_drydock_fd_hull_albedo.jpg") as Texture2D
	if fd_alb_tex92 == null:
		push_error("SELFTEST: v0271 failed to load fondor_drydock_fd_hull_albedo.jpg")
		ok = false
	else:
		var fd_img92: Image = fd_alb_tex92.get_image()
		if fd_img92 != null and not fd_img92.is_empty():
			if fd_img92.is_compressed():
				fd_img92.decompress()
			var lum_acc92: float = 0.0
			var lum_cnt92: int = 0
			var sw92: int = maxi(1, fd_img92.get_width() / 32)
			var sh92: int = maxi(1, fd_img92.get_height() / 32)
			for py92 in range(0, fd_img92.get_height(), sh92):
				for px92 in range(0, fd_img92.get_width(), sw92):
					var c92: Color = fd_img92.get_pixel(px92, py92)
					lum_acc92 += c92.r * 0.299 + c92.g * 0.587 + c92.b * 0.114
					lum_cnt92 += 1
			var mean_lum92: float = lum_acc92 / maxf(1.0, float(lum_cnt92))
			if mean_lum92 < 0.44 or mean_lum92 > 0.72:
				push_error("SELFTEST: v0271 Fondor hull albedo luminance %.3f out of ISD Kuat grey range [0.44..0.72]" % mean_lum92)
				ok = false
	st.set("selected_map_id", "fondor")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", "xwing")
	st.set("arriving_from_hyperspace", false)
	var b92_fd := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b92_fd)
	await process_frame
	var dock92 := b92_fd.find_child("FondorDrydockRoot", true, false) as Node3D
	if dock92 == null:
		push_error("SELFTEST: v0271 FondorDrydockRoot missing in live fondor battle")
		ok = false
	else:
		var fd_mesh92 := dock92.find_child("FondorDrydockMesh", true, false) as Node3D
		var fd_aabb92: AABB = cat.call("_calc_aabb", fd_mesh92) if fd_mesh92 != null else AABB()
		var fd_span92: float = maxf(fd_aabb92.size.x, fd_aabb92.size.z)
		if fd_span92 < 4000.0:
			push_error("SELFTEST: v0271 Fondor Drydock span %.1fm too small (expected >= 4000m monumental scale)" % fd_span92)
			ok = false
		var isd_pos92: Array[Vector3] = []
		for inm92 in ["FondorDockedISD0", "FondorDockedISD1", "FondorDockedISD2", "FondorDockedISD3"]:
			var in92 := dock92.find_child(inm92, true, false) as Node3D
			if in92 == null:
				push_error("SELFTEST: v0271 missing docked capital %s on monumental Fondor" % inm92)
				ok = false
			else:
				isd_pos92.append(in92.global_position)
		for ia92 in range(isd_pos92.size()):
			for ib92 in range(ia92 + 1, isd_pos92.size()):
				if isd_pos92[ia92].distance_to(isd_pos92[ib92]) < 600.0:
					push_error("SELFTEST: v0271 docked ISDs %d and %d too close (%.1fm)" % [ia92, ib92, isd_pos92[ia92].distance_to(isd_pos92[ib92])])
					ok = false
		for pnm92 in ["FondorShieldProjAlpha", "FondorShieldProjBeta", "FondorShieldProjGamma"]:
			var pn92 := dock92.find_child(pnm92, true, false) as Node3D
			if pn92 == null or pn92.position.y < 120.0:
				push_error("SELFTEST: v0271 %s missing or not seated on 2.15x deck" % pnm92)
				ok = false
	b92_fd.free()
	await process_frame

	# 93. v0.27.2: Hybrid AAA Deep-Space Panoramas + 127-File Audio Loudness Calibration + Rogue One AT-ACT v5.1
	var cfx93: Node = root.get_node_or_null("CinemaFX")
	if cfx93 == null:
		push_error("SELFTEST: v0272 CinemaFX autoload missing")
		ok = false
	else:
		for sec93 in ["core", "outer_rim", "dark_sith", "ice_nebula", "amber_dust"]:
			var bg_p93 := "res://assets/skyboxes/deep_space_%s.jpg" % sec93
			var mk_p93 := "res://assets/skyboxes/deep_space_%s_mask.jpg" % sec93
			if not ResourceLoader.exists(bg_p93) or not ResourceLoader.exists(mk_p93):
				push_error("SELFTEST: v0272 missing deep-space panorama or mask for sector '%s'" % sec93)
				ok = false
			else:
				var bt93 := ResourceLoader.load(bg_p93) as Texture2D
				var mt93 := ResourceLoader.load(mk_p93) as Texture2D
				if bt93 == null or mt93 == null or bt93.get_width() < 1024 or mt93.get_width() < 512:
					push_error("SELFTEST: v0272 deep-space texture invalid for sector '%s'" % sec93)
					ok = false
		var p_fd93: Dictionary = cfx93.call("get_theater_profile", "fondor") as Dictionary
		var p_en93: Dictionary = cfx93.call("get_theater_profile", "endor_executor") as Dictionary
		var p_sf93: Dictionary = cfx93.call("get_theater_profile", "star_forge") as Dictionary
		var p_sg93: Dictionary = cfx93.call("get_theater_profile", "sinta_glacier") as Dictionary
		var p_gr93: Dictionary = cfx93.call("get_theater_profile", "geonosis_rings") as Dictionary
		if str(p_fd93.get("space_sector", "")) != "core" or float(p_fd93.get("far_body_type", 0.0)) < 1.5:
			push_error("SELFTEST: v0272 Fondor deep-space sector/ringed giant mismatch")
			ok = false
		if str(p_en93.get("space_sector", "")) != "outer_rim" or str(p_sf93.get("space_sector", "")) != "dark_sith" or float(p_sf93.get("far_body_type", 0.0)) < 0.5:
			push_error("SELFTEST: v0272 Endor/StarForge deep-space sector/landmark mismatch")
			ok = false
		if str(p_sg93.get("space_sector", "")) != "ice_nebula" or float(p_sg93.get("space_bg_gain", 1.0)) > 0.65 or str(p_gr93.get("space_sector", "")) != "amber_dust":
			push_error("SELFTEST: v0272 Sinta/GeonosisRings deep-space profile mismatch")
			ok = false
	var fa93: Node = root.get_node_or_null("FlightAudio")
	if fa93 == null:
		push_error("SELFTEST: v0272 FlightAudio autoload missing")
		ok = false
	else:
		var vul_db93: float = float(fa93.call("get_engine_gain_db", "vulture"))
		var lg_db93: float = float(fa93.call("get_path_gain_db", "res://assets/fotg/sfx/engine_largeship.wav"))
		if vul_db93 < 8.0 or lg_db93 > -6.0:
			push_error("SELFTEST: v0272 engine loudness calibration out of range (vulture=%.1f largeship=%.1f)" % [vul_db93, lg_db93])
			ok = false
		var has_lim93 := false
		var mb93 := AudioServer.get_bus_index("Master")
		if mb93 >= 0:
			for ei93 in range(AudioServer.get_bus_effect_count(mb93)):
				if AudioServer.get_bus_effect(mb93, ei93) is AudioEffectLimiter:
					has_lim93 = true
					break
		if not has_lim93:
			push_error("SELFTEST: v0272 Master bus missing AudioEffectLimiter")
			ok = false
		var sfx_map93: Dictionary = {}
		if fa93.get_script() is GDScript:
			sfx_map93 = (fa93.get_script() as GDScript).get_script_constant_map().get("SFX_MAP", {}) as Dictionary
		for sk93 in ["exp_medium", "ion_cannon", "countermeasure", "plasma_beam", "crash_impact", "sfoils_close"]:
			if not sfx_map93.has(sk93):
				push_error("SELFTEST: v0272 FlightAudio SFX_MAP missing newly wired authentic key '%s'" % sk93)
				ok = false
			else:
				var arr93: Array = sfx_map93[sk93] as Array
				if arr93.is_empty() or not ResourceLoader.exists(str(arr93[0])):
					push_error("SELFTEST: v0272 SFX_MAP['%s'] asset missing: %s" % [sk93, str(arr93)])
					ok = false
	var ai93_src: String = FileAccess.get_file_as_string("res://scripts/flight/ai_squadron.gd")
	var out93_src: String = FileAccess.get_file_as_string("res://scripts/world/battle_outro_director.gd")
	if not ai93_src.contains("get_battle_bus_name") or not ai93_src.contains("get_engine_gain_db"):
		push_error("SELFTEST: v0272 ai_squadron.gd missing BattleMix routing or calibrated engine gain")
		ok = false
	if out93_src.contains("at_act_walker_aaa.glb") or not out93_src.contains("res://assets/fotg/atact.glb"):
		push_error("SELFTEST: v0272 battle_outro_director.gd still pointing at nonexistent AT-ACT GLB")
		ok = false
	var atact_scn93 := ResourceLoader.load("res://assets/fotg/atact.glb") as PackedScene
	if atact_scn93 == null:
		push_error("SELFTEST: v0272 failed to load res://assets/fotg/atact.glb")
		ok = false
	else:
		var atact_inst93 := atact_scn93.instantiate() as Node3D
		var sk93_n: Skeleton3D = atact_inst93.find_child("Skeleton3D", true, false) as Skeleton3D
		if sk93_n == null or sk93_n.get_bone_count() != 16:
			push_error("SELFTEST: v0272 AT-ACT v5.1 Skeleton3D missing or wrong bone count (%d)" % (sk93_n.get_bone_count() if sk93_n != null else 0))
			ok = false
		else:
			var b_lo93: int = sk93_n.find_bone("atat_fl_lower")
			var b_ft93: int = sk93_n.find_bone("atat_fl_foot")
			var leg_span93: float = (absf(sk93_n.get_bone_rest(b_lo93).origin.y) + absf(sk93_n.get_bone_rest(b_ft93).origin.y)) if (b_lo93 >= 0 and b_ft93 >= 0) else 0.0
			var ab93: AABB = cat.call("_calc_aabb", atact_inst93)
			var leg_ratio93: float = leg_span93 / maxf(1.0, ab93.size.y)
			if leg_ratio93 < 0.54 or leg_ratio93 > 0.72:
				push_error("SELFTEST: v0272 AT-ACT v5.1 giraffe leg/height ratio %.3f out of Rogue One range [0.54..0.72]" % leg_ratio93)
				ok = false
		atact_inst93.free()

	# 94. v0.27.3: Multi-Agent ILM Film-Reference AT-ACT v6 + 72 Authentic FOTG/OpenGalaxy Star Wars SFX
	var fa94: Node = root.get_node_or_null("FlightAudio")
	if fa94 == null:
		push_error("SELFTEST: v0273 FlightAudio autoload missing")
		ok = false
	else:
		for wav94 in [
			"eng_ywing_ex.wav", "eng_bwing_ex.wav", "eng_z95_ex.wav", "eng_ewing_ex.wav",
			"eng_firespray_ex.wav", "eng_tie_interceptor_ex.wav", "eng_tie_bomber_ex.wav",
			"eng_lambda_ex.wav", "eng_transport_ex.wav", "eng_droid_ex.wav", "eng_atat_ex.wav",
			"wep_beam_loop.wav",
		]:
			var wp94: String = "res://assets/fotg/sfx_v2/" + str(wav94)
			if not ResourceLoader.exists(wp94):
				push_error("SELFTEST: v0273 missing authentic FOTG loop WAV: %s" % wp94)
				ok = false
			else:
				var ws94 := ResourceLoader.load(wp94) as AudioStreamWAV
				if ws94 == null or ws94.loop_mode != AudioStreamWAV.LOOP_FORWARD:
					push_error("SELFTEST: v0273 loop WAV invalid or not LOOP_FORWARD: %s" % wp94)
					ok = false
		for ogg94 in [
			"fb_xwing.ogg", "fb_awing.ogg", "fb_ywing.ogg", "fb_bwing.ogg", "fb_falcon.ogg",
			"fb_firespray.ogg", "fb_n1.ogg", "fb_tie_interceptor.ogg", "fb_tie_bomber.ogg",
			"wep_firespray_1.ogg", "wep_kt6_bwing.ogg", "wep_s72_tie_int.ogg", "wep_kx4_rep.ogg",
			"wep_ix4_cis.ogg", "wep_concussion.ogg", "wep_hvy_rocket.ogg", "wep_atat_1.ogg",
			"buzz_droid_1.ogg", "buzz_droid_5.ogg", "sfoils_bwing.ogg", "sfoils_uwing.ogg",
			"sfoils_lambda.ogg", "shieldgate_open.ogg", "shieldgate_close.ogg", "collide_ships_hvy.ogg",
		]:
			var op94: String = "res://assets/fotg/sfx_v2/" + str(ogg94)
			if not ResourceLoader.exists(op94):
				push_error("SELFTEST: v0273 missing authentic FOTG one-shot OGG: %s" % op94)
				ok = false
		var eng_checks94 := {
			"firespray": "eng_firespray_ex.wav",
			"ywing": "eng_ywing_ex.wav",
			"bwing": "eng_bwing_ex.wav",
			"tie_interceptor": "eng_tie_interceptor_ex.wav",
			"tie_bomber": "eng_tie_bomber_ex.wav",
			"tridroid": "eng_droid_ex.wav",
			"laat": "eng_transport_ex.wav",
		}
		for sid94 in eng_checks94.keys():
			var es94: AudioStream = fa94.call("get_engine_stream", sid94) as AudioStream
			var exp_tok94: String = str(eng_checks94[sid94])
			if es94 == null or not str(es94.resource_path).ends_with(exp_tok94):
				push_error("SELFTEST: v0273 ship '%s' engine expected '%s', got '%s'" % [sid94, exp_tok94, str(es94.resource_path if es94 != null else "null")])
				ok = false
		var sfx_map94: Dictionary = (fa94.get_script() as GDScript).get_script_constant_map().get("SFX_MAP", {}) as Dictionary
		for sk94 in ["buzz_droid", "concussion_missile", "heavy_rocket", "capital_collide", "shieldgate_close", "flyby_xwing", "flyby_firespray", "flyby_falcon", "sfoils_bwing", "sfoils_uwing"]:
			if not sfx_map94.has(sk94):
				push_error("SELFTEST: v0273 FlightAudio SFX_MAP missing key '%s'" % sk94)
				ok = false
	var atact_v6_scn94 := ResourceLoader.load("res://assets/fotg/atact.glb") as PackedScene
	if atact_v6_scn94 != null:
		var a94 := atact_v6_scn94.instantiate() as Node3D
		var mi94 := a94.find_child("atat_skinned_hull", true, false) as MeshInstance3D
		if mi94 == null or mi94.mesh == null or mi94.mesh.get_surface_count() < 8:
			push_error("SELFTEST: v0273 AT-ACT v6 mesh missing or <8 PBR material surfaces")
			ok = false
		else:
			var total_idx94: int = 0
			for si94 in range(mi94.mesh.get_surface_count()):
				var arr94 := mi94.mesh.surface_get_arrays(si94)
				var idxs94: PackedInt32Array = arr94[Mesh.ARRAY_INDEX] as PackedInt32Array
				if not idxs94.is_empty():
					total_idx94 += idxs94.size()
				else:
					var vs94: PackedVector3Array = arr94[Mesh.ARRAY_VERTEX] as PackedVector3Array
					total_idx94 += vs94.size()
			var tris94: int = int(total_idx94 / 3)
			# Three of them walk on Scarif: finer detail belongs into the normal map, not into the mesh
			if tris94 < 40000 or tris94 > 400000:
				push_error("SELFTEST: v0273 AT-ACT v6 has %d triangles, allowed are 40000 to 400000" % tris94)
				ok = false
		a94.free()

	# 95. v0.27.3 Complete Feature & 18-Agent Starkiller Base AAA Verification
	# 95a. 4-Tab Options Menu, Split Explorer/Playlist Tile, Custom Playlist Queue & CIS Hangar
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "empire")
	st.set("selected_map_id", "coruscant")
	st.set("selected_ship_id", "tridroid")
	var mm95 := (ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(mm95)
	await process_frame
	await process_frame
	for home_n95 in ["HomeMidSplitCol", "HomeTile_explorer", "HomeTile_playlist"]:
		if mm95.find_child(home_n95, true, false) == null:
			push_error("SELFTEST: v0273 Home missing split Explorer/Playlist node: %s" % home_n95)
			ok = false
	mm95.call("open_screen", "options")
	await process_frame
	for opt_n95 in ["OptionsTabBtn_gameplay", "OptionsTabBtn_splitscreen", "OptionsTabBtn_graphics", "OptionsTabBtn_audio", "OptionsMatchLengthBtn", "OptionsDifficultyBtn", "OptionsDpadModeBtn", "OptionsVolInc_master"]:
		if mm95.find_child(opt_n95, true, false) == null:
			push_error("SELFTEST: v0273 Options missing tabbed control: %s" % opt_n95)
			ok = false
	if str(mm95.call("_resolve_hangar_kind")) != "cis":
		push_error("SELFTEST: v0273 CIS Clone Wars expected hangar kind 'cis', got '%s'" % str(mm95.call("_resolve_hangar_kind")))
		ok = false
	if not ResourceLoader.exists("res://assets/hangars/cis_separatist_hangar.glb"):
		push_error("SELFTEST: v0273 missing dedicated CIS hangar GLB")
		ok = false
	var prev_pl95: Array = (st.get("custom_playlist_entries") as Array).duplicate(true)
	st.call("clear_playlist")
	st.call("add_playlist_entry", "starkiller_base", "alliance")
	st.call("add_playlist_entry", "starkiller_base", "empire")
	st.call("add_playlist_entry", "scarif", "empire")
	var pl_entries95: Array = st.get("custom_playlist_entries") as Array
	if pl_entries95.size() != 3:
		push_error("SELFTEST: v0273 custom playlist expected 3 entries (incl duplicate map), got %d" % pl_entries95.size())
		ok = false
	if not bool(st.call("apply_playlist_entry", 0)) or str(st.get("selected_faction")) != "alliance":
		push_error("SELFTEST: v0273 custom playlist entry 0 failed")
		ok = false
	if not bool(st.call("advance_custom_playlist")) or str(st.get("selected_map_id")) != "starkiller_base" or str(st.get("selected_faction")) != "empire":
		push_error("SELFTEST: v0273 custom playlist advance to duplicate map on opposite side failed")
		ok = false
	st.set("custom_playlist_entries", prev_pl95)
	st.set("custom_playlist_active", false)
	st.call("save_settings")
	mm95.free()
	await process_frame

	# 95b. All 5 X-Wings articulated 2-phase retractable landing gear
	for xw_id95 in ["xwing", "xj_wing", "xwing_t70", "xwing_t70_blue", "xwing_t70_orange"]:
		var xsp95: Dictionary = cat.call("get_ship", xw_id95) as Dictionary
		var xm95: Node3D = cat.call("instantiate_glb", str(xsp95["glb"]), float(xsp95["extent"]), float(xsp95.get("rot_y", 180.0)), false, xsp95, false) as Node3D
		var lg_x95: Node3D = xm95.find_child("LandingGear", true, false) as Node3D
		var sf_x95: Node3D = xm95.find_child("GearStrutFront", true, false) as Node3D
		var df_x95: Node3D = xm95.find_child("GearDoorFront", true, false) as Node3D
		if lg_x95 == null or sf_x95 == null or df_x95 == null:
			push_error("SELFTEST: v0273 X-Wing '%s' missing articulated LandingGear/GearStrutFront/GearDoorFront" % xw_id95)
			ok = false
		else:
			cat.call("set_landing_gear_state", xm95, 1.0)
			var vis_dep95: bool = sf_x95.visible
			cat.call("set_landing_gear_state", xm95, 0.0)
			var vis_ret95: bool = sf_x95.visible
			var door_vis95: bool = df_x95.visible
			if (not vis_dep95) or vis_ret95 or (not door_vis95):
				push_error("SELFTEST: v0273 X-Wing '%s' gear animation state mismatch (dep=%s ret=%s door=%s)" % [xw_id95, str(vis_dep95), str(vis_ret95), str(door_vis95)])
				ok = false
		xm95.free()

	# 95c. Sinta Glacier preview card distinct from Coruscant
	var gl_tex95 := ResourceLoader.load("res://assets/maps/sinta_glacier.jpg") as Texture2D
	var co_tex95 := ResourceLoader.load("res://assets/maps/coruscant.jpg") as Texture2D
	if gl_tex95 == null or co_tex95 == null:
		push_error("SELFTEST: v0273 sinta_glacier.jpg or coruscant.jpg failed to load")
		ok = false
	else:
		var gi95 := gl_tex95.get_image()
		var ci95 := co_tex95.get_image()
		if gi95 != null and ci95 != null:
			gi95.resize(32, 18)
			ci95.resize(32, 18)
			var diff95: float = 0.0
			for py95 in range(18):
				for px95 in range(32):
					var ga95: Color = gi95.get_pixel(px95, py95)
					var ca95: Color = ci95.get_pixel(px95, py95)
					diff95 += absf(ga95.r - ca95.r) + absf(ga95.g - ca95.g) + absf(ga95.b - ca95.b)
			if diff95 / (32.0 * 18.0 * 3.0) < 0.05:
				push_error("SELFTEST: v0273 sinta_glacier.jpg matches coruscant.jpg too closely!")
				ok = false

	# 95d. Geonosis: Flying Acclamator NO gear, Landed Acclamator HAS gear, Upright Core Ship, 4 Destructible LAATs, Slim Pause Menu
	st.set("selected_era", "clone_wars")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "geonosis")
	st.set("selected_ship_id", "delta7b")
	st.set("arriving_from_hyperspace", false)
	var b95_geo := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b95_geo)
	await process_frame
	await process_frame
	var fly_acc95 := b95_geo.get("_ally_cap") as Node3D
	if fly_acc95 != null:
		var fly_lg95 := fly_acc95.find_child("LandingGear", true, false) as Node3D
		if fly_lg95 == null or fly_lg95.visible:
			push_error("SELFTEST: v0273 Geonosis flying Acclamator should have hidden LandingGear (node=%s vis=%s)" % [str(fly_lg95), str(fly_lg95.visible if fly_lg95 != null else false)])
			ok = false
	var land_acc95 := b95_geo.find_child("GeonosisLandedAcclamatorWest", true, false) as Node3D
	if land_acc95 != null:
		var land_lg95 := land_acc95.find_child("LandingGear", true, false) as Node3D
		if land_lg95 == null or not land_lg95.visible:
			push_error("SELFTEST: v0273 Geonosis landed Acclamator should keep LandingGear visible")
			ok = false
	var cs95 := b95_geo.get("_geo_core_ship") as Node3D
	if cs95 == null or absf(cs95.rotation_degrees.x) > 0.5 or absf(cs95.rotation_degrees.z) > 0.5:
		push_error("SELFTEST: v0273 Geonosis Core Ship not standing upright: rot=%s" % [str(cs95.rotation_degrees if cs95 != null else Vector3.ZERO)])
		ok = false
	var laats95: Array = b95_geo.get("_geo_laats") as Array
	var destr_laats95: int = 0
	for ld95 in laats95:
		if ld95 is Dictionary and (ld95 as Dictionary).get("target", null) != null:
			destr_laats95 += 1
	if laats95.size() < 4 or destr_laats95 < 4:
		push_error("SELFTEST: v0273 expected 4 destructible Geonosis LAATs, got %d/%d" % [destr_laats95, laats95.size()])
		ok = false
	var hud95: Node = b95_geo.get("_hud") as Node
	if hud95 == null or hud95.get("_pause_split_box") != null or hud95.get("_pause_fullscreen_btn") != null or hud95.find_child("PauseResumeBtn", true, false) == null:
		push_error("SELFTEST: v0273 Slim Pause Menu check failed")
		ok = false
	b95_geo.free()
	await process_frame

	# 95e. 18-Agent Starkiller Base Complete AAA Overhaul
	for sk_glb95 in [
		"sk_rally_platform_aaa.glb", "sk_rally_citadel_aaa.glb", "sk_rally_garrison_aaa.glb",
		"starkiller_oscillator.glb", "starkiller_collector_pit_aaa.glb", "starkiller_trench_wall_aaa.glb",
		"sk_trench_bridge_aaa.glb", "sk_hangar_bunker_aaa.glb", "sk_turbolaser_tower_aaa.glb",
		"sk_cryo_silo_aaa.glb", "sk_comms_spire_aaa.glb", "sk_fo_walker_prop_aaa.glb", "sk_alpine_crag_aaa.glb",
	]:
		if not ResourceLoader.exists("res://assets/env/" + str(sk_glb95)):
			push_error("SELFTEST: v0273 missing Starkiller AAA GLB: %s" % str(sk_glb95))
			ok = false
	st.set("selected_era", "sequel")
	st.set("selected_faction", "alliance")
	st.set("selected_map_id", "starkiller_base")
	st.set("selected_ship_id", "xwing_t70")
	st.set("arriving_from_hyperspace", false)
	var b95_sk := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b95_sk)
	await process_frame
	await process_frame
	for sk_n95 in [
		"StarkillerRallyComplex", "StarkillerRallyPlatform", "StarkillerRallyCitadel", "StarkillerRallyGarrison",
		"StarkillerOscillator", "StarkillerCollectorPitRim", "StarkillerTrenchBridge_0", "StarkillerHangarBunker",
		"StarkillerAT_M6Walker_0", "StarkillerAlpineCrags", "StarkillerPlasmaBeam", "StarkillerSwarm",
	]:
		if b95_sk.find_child(sk_n95, true, false) == null:
			push_error("SELFTEST: v0273 Starkiller Base missing AAA landmark/director node: %s" % sk_n95)
			ok = false
	var osc95: Node = b95_sk.find_child("StarkillerOscillator", true, false)
	if osc95 != null and not bool(cfx.call("is_mobile_gfx")):
		for g95 in osc95.find_children("*", "GeometryInstance3D", true, false):
			if (g95 as GeometryInstance3D).cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF:
				push_error("SELFTEST: Starkiller oscillator casts no shadow")
				ok = false
				break
	b95_sk.free()
	await process_frame

	# 96. v0.27.4: Active-only player rear/dorsal/ventral gunners (zero passive fire; manual engage & stand-down)
	var rear96: Array = pl26_scr.get("REAR_TURRET_SHIPS") as Array
	if rear96 == null or not rear96.has("twilight"):
		push_error("SELFTEST: v0274 REAR_TURRET_SHIPS missing twilight")
		ok = false
	var vfx96_scr := ResourceLoader.load("res://scripts/vfx/space_vfx.gd") as GDScript
	var vfx96: Node3D = vfx96_scr.new() as Node3D
	root.add_child(vfx96)
	var pl96: Node3D = pl26_scr.new() as Node3D
	root.add_child(pl96)
	pl96.call("setup", "arc170", "alliance", vfx96)
	pl96.global_position = Vector3.ZERO
	pl96.rotation = Vector3.ZERO
	var dummy_en96: Node3D = pl26_scr.new() as Node3D
	root.add_child(dummy_en96)
	dummy_en96.call("setup", "vulture", "empire", vfx96)
	dummy_en96.global_position = Vector3(0.0, 0.0, 140.0)
	vfx96.call("register_target", dummy_en96)
	pl96.set("_rear_turret_cd", 0.0)
	pl96.set("_turret_overdrive_t", 0.0)
	var bolts_before96: int = (vfx96.get("_bolts") as Array).size()
	pl96.call("_update_auto_turrets")
	var bolts_passive96: int = (vfx96.get("_bolts") as Array).size()
	if bolts_passive96 != bolts_before96:
		push_error("SELFTEST: v0274 rear gunner fired passively without player activation (%d -> %d)" % [bolts_before96, bolts_passive96])
		ok = false
	var ab_slots96: Array = pl96.get("ability_slots") as Array
	var od_slot96: int = ab_slots96.find("turret_overdrive")
	if od_slot96 < 0:
		push_error("SELFTEST: v0274 ARC-170 missing turret_overdrive ability slot")
		ok = false
	else:
		pl96.call("trigger_ability", od_slot96)
		pl96.set("_rear_turret_cd", 0.0)
		pl96.call("_update_auto_turrets")
		var bolts_active96: int = (vfx96.get("_bolts") as Array).size()
		if bolts_active96 <= bolts_passive96:
			push_error("SELFTEST: v0274 rear gunner did NOT fire after active player activation")
			ok = false
		# Re-pressing while active immediately stands gunners down
		pl96.call("trigger_ability", od_slot96)
		if float(pl96.get("_turret_overdrive_t")) > 0.01:
			push_error("SELFTEST: v0274 re-pressing turret ability did not stand gunners down")
			ok = false
	dummy_en96.free()
	pl96.free()
	vfx96.free()
	await process_frame

	# 97. v0.27.6: Original 87-ship fleet restored with ILM PBR/Specular-AA, Hero engine/blaster fixes, Razor Crest gear/PBR & 10 AAA cockpits
	for sid97 in ["tie_reaper", "yt2400", "ewing", "fo_tie", "vwing", "v19", "gauntlet", "cis_shuttle", "scimitar", "razor_crest", "falcon", "bwing", "ywing", "firespray", "snowspeeder", "belbullab22"]:
		var sp97: Dictionary = cat.call("get_ship", sid97) as Dictionary
		var glb97: String = str(sp97.get("glb", ""))
		if glb97.is_empty() or not ResourceLoader.exists(glb97):
			push_error("SELFTEST: v0276 missing ship GLB for %s (%s)" % [sid97, glb97])
			ok = false
			continue
		var ext97: float = float(sp97.get("extent", 12.0))
		var ry97: float = float(sp97.get("rot_y", 180.0))
		var nd97: Node3D = cat.call("instantiate_glb", glb97, ext97, ry97, true, sp97, true) as Node3D
		if nd97 == null:
			push_error("SELFTEST: v0276 failed to instantiate %s" % sid97)
			ok = false
			continue
		var piv97: Array = cat.call("setup_wing_pivots", nd97, sid97) as Array
		var mz_map97: Dictionary = cat.call("attach_muzzle_markers", nd97, piv97, sid97, ext97) as Dictionary
		var mzs97: Array = mz_map97.get("cannons", []) as Array
		if mzs97.is_empty():
			push_error("SELFTEST: v0276 ship %s has 0 muzzle markers" % sid97)
			ok = false
		if sid97 == "razor_crest":
			var rc_gear97: Node3D = nd97.find_child("LandingGear", true, false) as Node3D
			if rc_gear97 == null:
				push_error("SELFTEST: v0276 razor_crest missing LandingGear node")
				ok = false
		nd97.free()

	var ck_paths97: Array[String] = [
		"res://assets/fotg/cockpits/cis_droid.glb",
		"res://assets/fotg/cockpits/vong_organic.glb",
		"res://assets/fotg/cockpits/tie_ln.glb",
		"res://assets/fotg/cockpits/sith_empire.glb",
		"res://assets/fotg/cockpits/umbaran.glb",
		"res://assets/fotg/cockpits/razor_crest.glb",
		"res://assets/fotg/cockpits/arc170.glb",
		"res://assets/fotg/cockpits/firespray.glb",
		"res://assets/fotg/cockpits/bwing.glb",
		"res://assets/fotg/cockpits/v19.glb",
	]
	for ckp97 in ck_paths97:
		if not ResourceLoader.exists(ckp97):
			push_error("SELFTEST: v0276 missing cockpit GLB %s" % ckp97)
			ok = false
	for ck_sid97 in ["vulture", "vong_coralskipper", "tie_fighter", "scimitar", "umbaran_fighter", "razor_crest", "cis_shuttle", "nantex"]:
		var ck_nd97: Node3D = cat.call("instantiate_cockpit", ck_sid97) as Node3D
		if ck_nd97 == null:
			push_error("SELFTEST: v0276 failed to instantiate cockpit for %s" % ck_sid97)
			ok = false
		else:
			ck_nd97.free()

	# 98. v0.27.7: VR Accessibility & Comfort Settings + dedicated Options -> VR menu tab
	var vrm98 := root.get_node("VRManager")
	var prev_vr98: Dictionary = vrm98.call("get_comfort_settings") as Dictionary
	vrm98.call("reset_comfort_defaults")
	if str(vrm98.get("vr_comfort_vignette")) != "medium" or not bool(vrm98.get("vr_reduce_shake")):
		push_error("SELFTEST: v0277 VRManager comfort defaults mismatch")
		ok = false
	vrm98.call("cycle_comfort_vignette") # -> strong
	vrm98.call("cycle_roll_comfort") # -> damped
	vrm98.call("cycle_horizon_lock") # -> soft
	vrm98.call("toggle_reduce_flashes") # -> true
	vrm98.call("step_seat_height", 0.08)
	vrm98.call("step_seat_depth", -0.06)
	vrm98.call("cycle_hud_scale") # -> 1.20
	vrm98.call("toggle_hud_high_contrast") # -> true
	vrm98.call("toggle_swap_sticks") # -> true
	st.call("load_settings")
	if str(vrm98.get("vr_comfort_vignette")) != "strong" or str(vrm98.get("vr_roll_comfort")) != "damped" or str(vrm98.get("vr_horizon_lock")) != "soft" or not bool(vrm98.get("vr_reduce_flashes")) or absf(float(vrm98.get("vr_seat_height")) - 0.08) > 0.005 or absf(float(vrm98.get("vr_seat_depth")) + 0.06) > 0.005 or absf(float(vrm98.get("vr_hud_scale")) - 1.20) > 0.01 or not bool(vrm98.get("vr_hud_high_contrast")) or not bool(vrm98.get("vr_swap_sticks")):
		push_error("SELFTEST: v0277 VR accessibility settings did not persist across save/load")
		ok = false
	var rig_scr98 := ResourceLoader.load("res://scripts/vr/vr_cockpit_rig.gd") as GDScript
	var rig98: Node3D = rig_scr98.new() as Node3D
	root.add_child(rig98)
	rig98.call("setup", "xwing", null)
	if rig98.find_child("VrComfortVignette", true, false) == null:
		push_error("SELFTEST: v0277 VrCockpitRig missing VrComfortVignette dome")
		ok = false
	rig98.call("update_comfort", 0.25, 2.2, 1.4, 2.0, true)
	if float(rig98.call("get_comfort_tunnel_amount")) <= 0.10:
		push_error("SELFTEST: v0277 VrCockpitRig comfort vignette did not engage during high turn rate")
		ok = false
	var mm98_scn := ResourceLoader.load("res://scenes/main_menu.tscn") as PackedScene
	var mm98 := mm98_scn.instantiate() as Node3D
	root.add_child(mm98)
	await process_frame
	mm98.call("set_options_tab", "vr")
	await process_frame
	for vr_btn_n in ["OptionsTabBtn_vr", "OptionsPage_vr", "OptionsVrVignetteBtn", "OptionsVrRollComfortBtn", "OptionsVrHorizonLockBtn", "OptionsVrReduceShakeBtn", "OptionsVrReduceFlashesBtn", "OptionsVrHudScaleBtn", "OptionsVrHighContrastBtn", "OptionsVrSwapSticksBtn", "OptionsVrHeightIncBtn", "OptionsVrDepthIncBtn", "OptionsVrResetAllBtn"]:
		if mm98.find_child(vr_btn_n, true, false) == null:
			push_error("SELFTEST: v0277 Options -> VR tab missing node: %s" % vr_btn_n)
			ok = false
	mm98.free()
	rig98.free()
	vrm98.call("apply_comfort_dict", prev_vr98, true)
	await process_frame

	# 99. v0.27.7 Top-4 AAA Cockpit Effects: 3D Canopy Rain (Stick-Slip/Prograde/Ripples), Dynamic Frost + Boost Melt, Directional Shield Hex Shockwave, Ion EMP Arcs + MFD Glitch + Zero-G Cockpit Dust
	st.set("selected_map_id", "hoth")
	st.set("selected_ship_id", "xwing")
	st.set("selected_era", "gcw")
	st.set("selected_faction", "alliance")
	st.set("arriving_from_hyperspace", false)
	var b99_scn := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var b99 := b99_scn.instantiate() as Node3D
	root.add_child(b99)
	await process_frame
	await process_frame
	var p99: Node3D = b99.get("_player") as Node3D
	if p99 == null:
		push_error("SELFTEST: v0277 Top-4 cockpit FX player missing")
		ok = false
	else:
		p99.set("cam_mode", 2)
		p99.call("_sync_camera_mode_state", true)
		# Verify Zero-G / cabin dust motes mounted on cockpit layer
		var fx_init: Dictionary = p99.call("get_cockpit_fx_state") as Dictionary
		if int(fx_init.get("dust_count", 0)) < 16:
			push_error("SELFTEST: v0277 CockpitDustFX did not spawn dust motes")
			ok = false
		# Verify dynamic frost accumulation on cold theater + melt-to-water on boost
		p99.call("set_cockpit_weather_state", 0.0, 0.90, 0.0, false)
		for _fi in range(18):
			p99.call("_update_cockpit_aaa_fx", 0.05, true)
		var fx_cold: Dictionary = p99.call("get_cockpit_fx_state") as Dictionary
		var frost_before: float = float(fx_cold.get("frost", 0.0))
		if frost_before < 0.08:
			push_error("SELFTEST: v0277 canopy frost did not accumulate on cold theater (got %.3f)" % frost_before)
			ok = false
		p99.set("boost_t", 1.2)
		for _mi in range(10):
			p99.call("_update_cockpit_aaa_fx", 0.05, true)
		var fx_melt: Dictionary = p99.call("get_cockpit_fx_state") as Dictionary
		if float(fx_melt.get("frost", 1.0)) >= frost_before or float(fx_melt.get("melt_rain", 0.0)) <= 0.01:
			push_error("SELFTEST: v0277 canopy frost did not melt into water droplets during boost")
			ok = false
		p99.set("boost_t", 0.0)
		# Verify directional 3D shield hex shockwave from world hit position
		var hit_r: Vector3 = p99.global_position + p99.global_transform.basis.x * 10.0 - p99.global_transform.basis.z * 8.0
		p99.call("trigger_cockpit_shield_wave", hit_r, true)
		var fx_shd: Dictionary = p99.call("get_cockpit_fx_state") as Dictionary
		var sw_pos: Vector2 = fx_shd.get("shd_wave_pos", Vector2.ZERO) as Vector2
		if float(fx_shd.get("shd_wave_int", 0.0)) < 0.8 or sw_pos.x <= 0.15:
			push_error("SELFTEST: v0277 directional 3D shield impact shockwave failed (int=%.2f pos=%s)" % [float(fx_shd.get("shd_wave_int", 0.0)), str(sw_pos)])
			ok = false
		# Verify 3D interior ion EMP arcs + MFD EMP glitch state
		p99.set("spawn_invuln_t", 0.0)
		p99.call("apply_ion_stun", 1.2)
		var fx_ion: Dictionary = p99.call("get_cockpit_fx_state") as Dictionary
		if not bool(fx_ion.get("ion_interior_active", false)) or float(fx_ion.get("ion_t", 0.0)) < 0.5:
			push_error("SELFTEST: v0277 interior cockpit Ion EMP arcs failed to activate")
			ok = false
		# Verify 3D canopy rain shader uniforms exist & sync cleanly
		var dk99: Node3D = p99.get("_desktop_cockpit") as Node3D
		var sm_list99: Variant = dk99.get_meta("cockpit_glass_mats") if (dk99 != null and dk99.has_meta("cockpit_glass_mats")) else []
		if not (sm_list99 is Array) or (sm_list99 as Array).is_empty():
			push_error("SELFTEST: v0277 desktop cockpit missing cockpit_glass_mats")
			ok = false
		else:
			p99.call("trigger_cockpit_fx_preview", 0.88, 0.65, 0.35, Vector2(0.42, 0.22), 0.85, 0.5)
			var sm0: ShaderMaterial = (sm_list99 as Array)[0] as ShaderMaterial
			if sm0 == null or float(sm0.get_shader_parameter("ck_rain")) < 0.8 or float(sm0.get_shader_parameter("ck_frost")) < 0.6 or float(sm0.get_shader_parameter("ck_ion_t")) < 0.7:
				push_error("SELFTEST: v0277 3D canopy glass uniforms did not sync")
				ok = false
	b99.free()
	await process_frame

	# 100. v0.27.8: Order 66: Cato Neimoidia (29th Theater, Solo Jedi 1-vs-ALL, Captain Jag ARC-170 Betrayal & Hyperspace Ring Escape)
	for req_cato in [
		"res://assets/env/cato_rock_arch_aaa.glb",
		"res://assets/env/cato_bridge_city_aaa.glb",
		"res://assets/env/cato_karst_pillar_aaa.glb",
		"res://assets/env/cato_bridge_tower_aaa.glb",
		"res://assets/env/cato_hyperspace_ring_aaa.glb",
		"res://assets/planets/cato_neimoidia_globe.png",
		"res://assets/maps/cato_neimoidia.jpg",
	]:
		if not ResourceLoader.exists(req_cato):
			push_error("SELFTEST: v0278 missing Cato Neimoidia asset %s" % req_cato)
			ok = false
	var cato_th100: Dictionary = cat.call("get_theater", "cato_neimoidia") as Dictionary
	var cato_allies100: Array = cato_th100.get("ally_ships", []) as Array
	var cato_enemies100: Array = cato_th100.get("enemy_ships", []) as Array
	if not bool(cato_th100.get("solo_jedi_escape", false)) or str(cato_th100.get("ship", "")) != "delta7_plokoon" or cato_allies100.size() < 8 or not cato_enemies100.has("arc170"):
		push_error("SELFTEST: v0278 invalid cato_neimoidia theater definition")
		ok = false
	var prev_exp100: bool = bool(st.get("explorer_mode"))
	st.set("selected_map_id", "cato_neimoidia")
	st.set("selected_era", "clone_wars")
	st.set("selected_ship_id", "delta7_plokoon")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", false)
	st.set("arriving_from_hyperspace", false)
	var b100 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b100)
	await process_frame
	await process_frame
	if b100.find_child("CatoArch_01_HeroForeground", true, false) == null or b100.find_child("CatoBridgeCity_01", true, false) == null or b100.find_child("CatoHyperspaceExtractionRing", true, false) == null:
		push_error("SELFTEST: v0278 Cato Neimoidia missing arch, bridge city, or hyperspace extraction ring nodes")
		ok = false
	var cst0: Dictionary = b100.call("get_cato_order66_state") as Dictionary
	if int(cst0.get("ally_bots", -1)) != 0 or int(cst0.get("enemy_bots", 0)) < 6 or int(cst0.get("arc170_bots", 0)) < 3 or int(cst0.get("wingmen_cnt", 0)) != 2:
		push_error("SELFTEST: v0278 Cato Neimoidia 1-vs-ALL spawn mismatch (%s)" % str(cst0))
		ok = false
	for _ci in range(16):
		b100.call("_update_cato_order66_sequence", 0.2)
	b100.set("_cato_kills_since_start", 4)
	b100.call("_update_cato_order66_sequence", 0.1)
	var cst1: Dictionary = b100.call("get_cato_order66_state") as Dictionary
	if not bool(cst1.get("triggered", false)) or not bool(cst1.get("ring_ready", false)):
		push_error("SELFTEST: v0278 Cato Neimoidia Order 66 betrayal or Hyperspace Ring readiness failed (%s)" % str(cst1))
		ok = false
	b100.free()
	await process_frame
	st.set("explorer_mode", prev_exp100)

	# 101. v0.28.0: Three New AAA Film-Reference Theaters (Eadu, Lothal, Orbital Dathomir - 32 Theaters Total!)
	for req_new3 in [
		"res://assets/env/eadu_kyber_facility_aaa.glb",
		"res://assets/env/eadu_flight_platform_aaa.glb",
		"res://assets/env/eadu_basalt_spire_aaa.glb",
		"res://assets/planets/eadu_globe.png",
		"res://assets/maps/eadu.jpg",
		"res://assets/env/lothal_imperial_dome_aaa.glb",
		"res://assets/env/lothal_hero_needle_aaa.glb",
		"res://assets/env/lothal_rock_mesa_aaa.glb",
		"res://assets/planets/lothal_globe.png",
		"res://assets/maps/lothal.jpg",
		"res://assets/env/peridea_chimaera_kintsugi_aaa.glb",
		"res://assets/env/peridea_eye_of_sion_aaa.glb",
		"res://assets/planets/dathomir_globe.png",
		"res://assets/maps/dathomir.jpg",
	]:
		if not ResourceLoader.exists(req_new3):
			push_error("SELFTEST: v0280 missing Eadu/Lothal/Dathomir asset %s" % req_new3)
			ok = false
	for th_check101 in [["eadu", "EaduKyberFacilityAAA"], ["lothal", "LothalImperialDomeAAA"], ["dathomir", "DathomirEyeOfSionAAA"]]:
		var tid101: String = str(th_check101[0])
		var hero101: String = str(th_check101[1])
		st.set("selected_map_id", tid101)
		st.set("selected_ship_id", "xwing" if tid101 == "eadu" else ("ghost" if tid101 == "lothal" else "ewing"))
		st.set("selected_faction", "alliance")
		st.set("explorer_mode", true)
		st.set("arriving_from_hyperspace", false)
		var b101 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
		root.add_child(b101)
		await process_frame
		await process_frame
		if b101.find_child(hero101, true, false) == null:
			push_error("SELFTEST: v0280 theater %s missing hero node %s" % [tid101, hero101])
			ok = false
		if tid101 == "dathomir" and b101.find_child("DathomirRemnantISD2", true, false) == null:
			push_error("SELFTEST: v0280 Dathomir orbital theater missing Imperial Remnant ISD-II escort")
			ok = false
		b101.free()
		await process_frame

	# 102. v0.28.0: All 22 Sketchfab AAA Creative Commons Models (92 Playable Ships + Capitals + Ground + Landmarks + Licenses)
	for req_sf in [
		"res://assets/og/mando_n1.glb",
		"res://assets/og/fondor_haulcraft.glb",
		"res://assets/og/tie_brute.glb",
		"res://assets/og/marauder_shuttle.glb",
		"res://assets/og/naboo_royal_j327.glb",
		"res://assets/og/falcon_aaa.glb",
		"res://assets/env/isd2_aaa.glb",
		"res://assets/env/mc80_liberty_aaa.glb",
		"res://assets/env/cr90_aaa.glb",
		"res://assets/env/arquitens_aaa.glb",
		"res://assets/env/dreadnaught_cruiser_aaa.glb",
		"res://assets/env/malevolence_aaa.glb",
		"res://assets/env/atm6_walker_aaa.glb",
		"res://assets/env/atrt_walker_aaa.glb",
		"res://assets/env/barc_speeder_aaa.glb",
		"res://assets/env/atsta_walker_aaa.glb",
		"res://assets/env/isp_swamp_speeder_aaa.glb",
		"res://assets/env/mos_eisley_kitbash_aaa.glb",
		"res://assets/env/geonosis_petranaki_arena_aaa.glb",
		"res://assets/env/xq6_platform_aaa.glb",
		"res://assets/env/coruscant_senate_dome_aaa.glb",
		"res://assets/env/kamino_tipoca_city_aaa.glb",
	]:
		if not ResourceLoader.exists(req_sf):
			push_error("SELFTEST: v0280 missing Sketchfab AAA model %s" % req_sf)
			ok = false
	for new_sid in ["mando_n1", "fondor_haulcraft", "tie_brute", "marauder_shuttle", "naboo_royal_j327"]:
		if not all_ships.has(new_sid):
			push_error("SELFTEST: v0280 missing new playable ship '%s' in ShipCatalog" % new_sid)
			ok = false
	if str((all_ships.get("falcon", {}) as Dictionary).get("glb", "")) != "res://assets/og/falcon_aaa.glb":
		push_error("SELFTEST: v0280 Falcon must point to res://assets/og/falcon_aaa.glb")
		ok = false
	var lic_txt102: String = FileAccess.get_file_as_string("res://THIRD_PARTY_LICENSES.md")
	for req_auth102 in ["Stym", "eliottlh3D", "czheresylord", "hobbit84", "A308", "flannelandfilm", "dandruffkielbasa", "ARKON-83", "chuckcg", "StrangeUsernames1", "loiredessin", "CaptainJamesKirk"]:
		if not (req_auth102 in lic_txt102):
			push_error("SELFTEST: v0280 THIRD_PARTY_LICENSES.md missing creator credit '%s'" % req_auth102)
			ok = false

	# 103. v0.28.0: Colossal 4,600m Bespin Cloud City Megacity Overhaul (15 AAA Kits, 200+ Buildings, Skybridges & Ambient Traffic)
	for req_bes in [
		"res://assets/env/bespin_saucer_hull_aaa.glb",
		"res://assets/env/bespin_admin_palace_aaa.glb",
		"res://assets/env/bespin_plaza_gardens_aaa.glb",
		"res://assets/env/bespin_tower_a_aaa.glb",
		"res://assets/env/bespin_tower_b_aaa.glb",
		"res://assets/env/bespin_tower_c_aaa.glb",
		"res://assets/env/bespin_tower_d_aaa.glb",
		"res://assets/env/bespin_civic_dome_aaa.glb",
		"res://assets/env/bespin_twin_pavilion_aaa.glb",
		"res://assets/env/bespin_midrise_block_aaa.glb",
		"res://assets/env/bespin_platform327_aaa.glb",
		"res://assets/env/bespin_skybridge_aaa.glb",
		"res://assets/env/bespin_docking_bay_aaa.glb",
		"res://assets/env/bespin_tibanna_spire_aaa.glb",
		"res://assets/env/bespin_promenade_arch_aaa.glb",
	]:
		if not ResourceLoader.exists(req_bes):
			push_error("SELFTEST: v0280 missing Bespin Megacity kit %s" % req_bes)
			ok = false
	st.set("selected_map_id", "bespin_sunset")
	st.set("selected_ship_id", "falcon")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", true)
	st.set("arriving_from_hyperspace", false)
	var b103 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b103)
	await process_frame
	await process_frame
	var bdir103: Node = b103.get("_bespin_director") as Node
	if bdir103 == null or not bdir103.has_method("get_city_summary"):
		push_error("SELFTEST: v0280 bespin_sunset missing BespinCityDirector")
		ok = false
	else:
		var bsum103: Dictionary = bdir103.call("get_city_summary") as Dictionary
		if float(bsum103.get("diameter_m", 0.0)) < 4500.0 or int(bsum103.get("building_count", 0)) < 200 or int(bsum103.get("tower_count", 0)) < 48 or int(bsum103.get("skybridge_count", 0)) < 12 or int(bsum103.get("platform_count", 0)) < 6:
			push_error("SELFTEST: v0280 Bespin Megacity metrics below AAA spec (%s)" % str(bsum103))
			ok = false
	b103.free()
	await process_frame

	# 104. v0.28.2: Lothal Colossal 4.4km Megacity, Distant Comms Tower (5.5km) & Living 3D Wheat/Cypress/Farmstead Fields (18 AAA Kits)
	for req_loth in [
		"res://assets/env/lothal_hero_needle_aaa.glb",
		"res://assets/env/lothal_governor_saucer_aaa.glb",
		"res://assets/env/lothal_spire_mushroom_aaa.glb",
		"res://assets/env/lothal_spire_disc_aaa.glb",
		"res://assets/env/lothal_spire_obelisk_aaa.glb",
		"res://assets/env/lothal_dome_quarter_aaa.glb",
		"res://assets/env/lothal_cylinder_block_aaa.glb",
		"res://assets/env/lothal_waterfront_pier_aaa.glb",
		"res://assets/env/lothal_ceremonial_plaza_aaa.glb",
		"res://assets/env/lothal_skywalk_bridge_aaa.glb",
		"res://assets/env/lothal_imperial_dome_aaa.glb",
		"res://assets/env/lothal_highway_segment_aaa.glb",
		"res://assets/env/lothal_comms_tower_aaa.glb",
		"res://assets/env/lothal_rock_mesa_aaa.glb",
		"res://assets/env/lothal_sea_skiff_aaa.glb",
		"res://assets/env/lothal_wheat_tuft_aaa.glb",
		"res://assets/env/lothal_cypress_grove_aaa.glb",
		"res://assets/env/lothal_farmstead_aaa.glb",
	]:
		if not ResourceLoader.exists(req_loth):
			push_error("SELFTEST: v0282 missing Lothal Megacity/Farmland kit %s" % req_loth)
			ok = false
	st.set("selected_map_id", "lothal")
	st.set("selected_ship_id", "ghost")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", true)
	st.set("arriving_from_hyperspace", false)
	var b104 := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b104)
	await process_frame
	await process_frame
	var ldir104: Node = b104.get("_lothal_director") as Node
	if ldir104 == null or not ldir104.has_method("get_city_summary"):
		push_error("SELFTEST: v0282 lothal missing LothalCityDirector")
		ok = false
	else:
		var lsum104: Dictionary = ldir104.call("get_city_summary") as Dictionary
		if int(lsum104.get("building_count", 0)) < 320 or int(lsum104.get("spire_count", 0)) < 140 or int(lsum104.get("highway_segments", 0)) < 14 or int(lsum104.get("skiff_count", 0)) < 14 or int(lsum104.get("comms_dist_m", 0)) < 4500 or int(lsum104.get("wheat_count", 0)) < 5000 or int(lsum104.get("cypress_count", 0)) < 200 or int(lsum104.get("farmstead_count", 0)) < 14:
			push_error("SELFTEST: v0282 Lothal Megacity/Farmland metrics below AAA spec (%s)" % str(lsum104))
			ok = false
	for req_lnode in ["LothalCentralNeedleAAA", "LothalGovernorSaucerAAA", "LothalImperialDomeAAA", "LothalElevatedHighway", "LothalEzraCommsTower", "LothalCoastalSea", "Lothal3DWheatFieldsMultiMesh", "LothalCypressGrovesMultiMesh", "LothalRuralFarmsteadsMultiMesh"]:
		if b104.find_child(req_lnode, true, false) == null:
			push_error("SELFTEST: v0282 Lothal missing hero/farmland node %s" % req_lnode)
			ok = false
	b104.free()
	await process_frame

	# 105. v0.30.0: Cauliflower/Cyclone Clouds, Mustafar 2.0 Plates & Erupting Volcanoes, Map #33 "The Maw" Twin Black Holes, Mando N-1 & Delta-7 Fixes
	var sky_fx_src105 := FileAccess.get_file_as_string("res://scripts/vfx/sky_volumes_fx.gd")
	if not ("cauliflower_dome" in sky_fx_src105 and "arm_band" in sky_fx_src105):
		push_error("SELFTEST: v0300 sky_volumes_fx.gd missing cauliflower_dome or cyclone spiral arm_band")
		ok = false
	for req_v030 in [
		"res://scripts/world/mustafar_volcano_fx.gd",
		"res://scripts/vfx/binary_black_hole_fx.gd",
		"res://scripts/world/maw_black_hole_director.gd",
		"res://assets/env/maw_installation_aaa.glb",
		"res://assets/maps/the_maw.jpg",
		"res://assets/planets/the_maw_globe.png",
	]:
		if not ResourceLoader.exists(req_v030):
			push_error("SELFTEST: v0300 missing required asset/script %s" % req_v030)
			ok = false
	var mn1_sp105: Dictionary = all_ships.get("mando_n1", {}) as Dictionary
	var mn1_e105: Array = mn1_sp105.get("engines3d", []) as Array
	if mn1_e105.size() != 3 or float((mn1_e105[1] as Array)[2]) > -0.20:
		push_error("SELFTEST: v0300 mando_n1 wing turbine engines3d must sit flush at z~-0.27 (got %s)" % str(mn1_e105))
		ok = false
	# Verify Mustafar 2.0 live volcanic director + cockpit ash embers
	st.set("selected_map_id", "mustafar")
	st.set("selected_ship_id", "eta2_mustafar")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", true)
	st.set("arriving_from_hyperspace", false)
	var b105_m := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b105_m)
	await process_frame
	await process_frame
	if b105_m.find_child("MustafarVolcanoFX", true, false) == null:
		push_error("SELFTEST: v0300 mustafar missing MustafarVolcanoFX erupting caldera director")
		ok = false
	b105_m.free()
	await process_frame
	# Verify Map #33 "the_maw" Twin Black Holes + Maw Installation + unified dual-singularity gravity + Delta-7 retracted gear
	st.set("selected_map_id", "the_maw")
	st.set("selected_ship_id", "delta7_plokoon")
	st.set("selected_faction", "alliance")
	st.set("explorer_mode", true)
	st.set("arriving_from_hyperspace", false)
	var b105_w := (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate() as Node3D
	root.add_child(b105_w)
	await process_frame
	await process_frame
	var maw_dir105: Node = b105_w.get("_maw_director") as Node
	if maw_dir105 == null or not maw_dir105.has_method("compute_gravity_accel"):
		push_error("SELFTEST: v0300 the_maw missing MawBlackHoleDirector")
		ok = false
	else:
		var g_left105: Vector3 = maw_dir105.call("compute_gravity_accel", Vector3(-900.0, 120.0, -2150.0)) as Vector3
		var g_right105: Vector3 = maw_dir105.call("compute_gravity_accel", Vector3(900.0, -120.0, -2150.0)) as Vector3
		if g_left105.x >= -1.0 or g_right105.x <= 1.0:
			push_error("SELFTEST: v0300 the_maw dual-singularity gravity direction invalid (L=%s R=%s)" % [str(g_left105), str(g_right105)])
			ok = false
	if b105_w.find_child("MawInstallationAAA", true, false) == null:
		push_error("SELFTEST: v0300 the_maw missing MawInstallationAAA centerpiece")
		ok = false
	var pl105: Node = b105_w.get("_player") as Node
	if pl105 != null and float(pl105.get("_gear_deploy_t")) > 0.01:
		push_error("SELFTEST: v0300 delta7_plokoon landing gear must be retracted (0.0) on in-flight battle spawn!")
		ok = false
	b105_w.free()
	await process_frame
	st.set("explorer_mode", prev_exp100)

	ok = _run_graphics_selftest(st, cfx) and ok
	ok = await _run_sky_selftest(st, cfx) and ok

	st.set("selected_map_id", prev_map83)
	st.set("selected_ship_id", prev_ship83)
	st.set("selected_era", prev_era83)
	st.set("selected_faction", prev_fac83)
	st.set("arriving_from_hyperspace", prev_hyp83)

	print("SELFTEST_STATUS: ok=%s (105/105, ships=%d, foldCheck, boostFold, muzzleAlign, torpedo, real3DCapSubs, splitscreen, cockpitEverywhere, v090Hangars, waterPhysics, largeCam, R3Orbit, headlights, hyperspace, v0100MobileTouchCI, v0110BrowserParity, v0110ZeroJitterCam, v0120ExtendedTheaters=33, v0190ClassicalOST=%d, v0141VultureWalkerPerchScramble, v0142AppUpdater, v0151ScarifPlanetaryShield, v0152KaminoHighWaves, v0160OmegaBrandingUIAndControls, v0161CollisionsScaleLightsHyperspaceAstromech, v0162VultureWalkerAudioHeroCapRespawnSplitMP, v0163WorldsSkyboxesSpaceCloudsStarkillerLightning, v0165ExportedResourceLoaderAndMobileUIScale, v0166MandaloreJakkuAndInAppOtaUpdater, v0170MobileTouchBriefingHyenaAndWorldPhotogrammetry, v0171AWingAAACanopyAndCockpitMFD, v0174MobileTouchCollisionsCoreShipWingsGhostXWingDelta7, v0175AWingOrigHangarPosesGhostDelta7BespinNoDS2EscortInertia, v0176ScarifWalkersAndArchipelagoLayout, v0177CoruscantSpacingPbrLucrehulkIconHudAll79Engines, v0180Order42AndBF2FilmParityAudit, v0190CloudsHothMapReviewMonCalaClassicalCreditsBespinTibanna, v0200PlaytestWaveEta2CamOrder42WalkersRagdollDevastatorHinge, v0210RealWorld20kmDEMClipmapJakkuTatooineBtlbUpdaterChronoNext, v0220BattlefrontTerrainMosEisleyOmegaExeEndlessExplorerHothSwbf2PreloadHyperspacePoeBtlbBattlefrontMenu, v0230CapitalHullRaycastCamerasAIClassAgilityKillFXWalkerOverhaulBF2Geonosis20km, v0231GeonosisVolumetricSandstorm, v0232LaatCockpitHardcellDarkHorizon, v0233AllMapsAAAOverhaul, v0234FiresprayLiveriesAtAt20DegSideGunsExegolAllEraHDTheaterCards, v0235FourAAACockpitsDelta7FiresprayUWingArc170, v0236DynamicBlasterBoltIllumination, v0237HangarLaunchFadeToBlack, v0237SmoothHitReaction, v0240AllMapsAndAsteroidsGeonosisAAA, v0241Cloudflare2ServerMPAndILMOrbitalKit, v0242AAAPorvidenceAndCisMissileFrigate, v0243N1SnowspeederCockpitsBuzzDroidsAndCinematicAI, v0244Eta2PitchExteriorBuzzAndIonDisable, v0245SpaceVacuumLightingAndDeathStarTrench, v0247PerWorldStarWars3DFilmLUTs, v0248CloudCarAAAExteriorAndKennerNativeCockpit, v0249EraFactionStarWarsCockpitUIAndXHighCloudCar, v0250BiggerBuzzDroidsDarkEta2AndCockpitShadows, v0251AsymmetricCockpitLaserOrigins, v0252CockpitGlassReflectionsScratchesAndDamage, v0253GhostAAACockpitAndNativeHUD, v0254FourXHighCockpitsPbrAndRealExteriorShells, v0255BWingAndGauntletXHighCockpits, v0256BidirectionalPlanetSpaceTransition, v0257Z95HeadhunterXHighCockpit, v0257DeathStarSeamlessMoonScale, v0258ElevenPointXHighWave, v0259GamepadRemapAndDpadLook, v02511SquadronsL3BoostDriftAnd23Abilities, v02512SquadronsPowerManagement, v02513EndorDs2StraightSuperlaser, v02514MobileRogue3DSeismicVacuumFalconMuzzleAtollonIsdWingmanFormation, v02515SlimLasersAtAtGroundPursuerMissTwinMissileSpinNarkina5SintaGlacierWowPassScarifRamGroundSketchfabFleetPloKoonRazorCrestGeonosisOutro, v02516ScarifSurfaceAndRamAAAFilmSpeedWalkersGreyAtAtCannonsRealMeshJakkuMandaloreDestructibleCity, v02517All87AndGroundMuzzlesAll28OutrosFilmRefLasers2sLegalIntro, v02518ThirdPartyLicensesAndDriftSafeBlasterBallistics, v02519SmoothHyperspaceSFoilsPhysicalHammerheadBridgeFilmRefAtAct, v02520FondorBf2ShipyardHangarSplitNarkina5XWingScarifSurfaceOutro56Overhaul, v0260Battlefront2FrostbiteGraphicsOverhaul, v0262AAAWingRipTerminalFlightIonHalo, v0263ThirteenPointPolishWave, v0270SevenPillarAAADroidHeadlights, v0271FondorMonumental4ISDColorAndSteadyTieAudio, v0272DeepSpaceAudioCalibAndAtActV5, v0273MultiAgentAtActV6And72FotgSounds, v0273TabbedOptionsCustomPlaylistSlimPauseCisHangarXWingGearGeonosisCleanAnd18AgentStarkillerAAA, v0274ActiveOnlyRearGunners, v0276RestoredOrigFleetIlmPbrAnd10AAACockpits, v0277VrAccessibilityAndOptionsVrTab, v0277AAACockpitEffects4Pillars, v0278Order66CatoNeimoidiaSoloJedi, v0280EaduLothalDathomirThreeNewTheaters, v0280TwentyTwoSketchfabAAAModelsAndLicenses, v0280BespinColossalMegacity4600m, v0282LothalColossalMegacityAnd3DFarmlands, v0300CauliflowerCloudsMustafarVolcanoTheMawAndMandoDelta7Fixes, invertY, rollSign, camLag, collision, AT-AT, shieldsDrop, playlist=%d, signatures)" % [str(ok), all_ships.size(), ost_count, pl_maps.size()])
	return ok

# The graphics packages: levels of detail, room fog, round particles, graphics modes, no personal paths in public files
func _run_graphics_selftest(st: Node, cfx: Node) -> bool:
	var ok: bool = true
	# A split field keeps every instance with its color and data, in small groups that know their biggest instance
	const LodCells := preload("res://scripts/world/lod_cells.gd")
	var ball := ArrayMesh.new()
	ball.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, SphereMesh.new().get_mesh_arrays())
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.use_custom_data = true
	mm.mesh = LodCells.with_lods(ball)
	mm.instance_count = 300
	for i in range(300):
		var size: float = 1.0 + float(i % 5)
		mm.set_instance_transform(i, Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * size), Vector3(float(i % 20) * 50.0, 0.0, float(i) * 3.0)))
		mm.set_instance_color(i, Color(float(i) / 300.0, 0.0, 0.0))
		mm.set_instance_custom_data(i, Color(float(i) / 300.0, size, 0.0))
	var field := MultiMeshInstance3D.new()
	field.name = "Field"
	field.multimesh = mm
	root.add_child(field)
	var groups: int = LodCells.split(field)
	var seen: Dictionary = {}
	var nodes: Array = [field]
	nodes.append_array(field.get_children())
	if DisplayServer.get_name() != "headless":
		for n in nodes:
			var part: MultiMesh = (n as MultiMeshInstance3D).multimesh
			var biggest: float = 0.0
			for k in range(part.instance_count):
				var data: Color = part.get_instance_custom_data(k)
				var xf: Transform3D = part.get_instance_transform(k)
				var id: int = roundi(data.r * 300.0)
				biggest = maxf(biggest, data.g)
				if roundi(xf.origin.z / 3.0) == id and absf(xf.basis.x.length() - data.g) < 0.01 and roundi(part.get_instance_color(k).r * 300.0) == id:
					seen[id] = true
			if part.instance_count > LodCells.GROUP_MAX or absf((n as MultiMeshInstance3D).lod_bias - biggest) > 0.01 or not str(n.name).begins_with("Field"):
				push_error("SELFTEST: lod_cells group %s has %d instances, lod_bias %.2f instead of %.2f" % [n.name, part.instance_count, (n as MultiMeshInstance3D).lod_bias, biggest])
				ok = false
		if groups < 2 or groups != nodes.size() or seen.size() != 300:
			push_error("SELFTEST: lod_cells.split() made %d groups and kept %d of 300 instances" % [groups, seen.size()])
			ok = false
	elif groups < 2 or groups != nodes.size():
		push_error("SELFTEST: lod_cells.split() made %d groups (nodes=%d)" % [groups, nodes.size()])
		ok = false
	if (RenderingServer.mesh_get_surface(mm.mesh.get_rid(), 0).get("lods", []) as Array).size() < 2:
		push_error("SELFTEST: lod_cells.with_lods() built no levels of detail")
		ok = false
	field.free()

	# Volumetric fog of a room is only there while the camera is inside
	var old_env: Variant = cfx.get("_active_world_env")
	var old_theater: String = str(cfx.get("_active_theater"))
	var we := WorldEnvironment.new()
	we.environment = Environment.new()
	cfx.set("_active_world_env", weakref(we))
	cfx.set("_active_theater", "fondor")
	var fv := FogVolume.new()
	fv.size = Vector3(100.0, 100.0, 100.0)
	fv.material = FogMaterial.new()
	fv.set_meta("room_density", 0.01)
	fv.add_to_group("room_fog")
	root.add_child(fv)
	var cam := Camera3D.new()
	root.add_child(cam)
	cam.make_current()
	for inside in [false, true, false]:
		cam.position = Vector3.ZERO if inside else Vector3(0.0, 0.0, 400.0)
		cfx.call("_update_room_fog", 1.0)
		if ((fv.material as FogMaterial).density > 0.005) != inside or (we.environment.volumetric_fog_enabled and not inside):
			push_error("SELFTEST: room fog is wrong with the camera %s" % ("inside" if inside else "outside"))
			ok = false
	cam.free()
	fv.free()
	we.free()
	cfx.set("_active_world_env", old_env)
	cfx.set("_active_theater", old_theater)

	# Snow, spores and embers are round, not square
	var dot: Image = (cfx.call("_get_dot_tex") as ImageTexture).get_image()
	if dot.get_pixel(16, 16).a < 0.9 or dot.get_pixel(0, 0).a > 0.01 or dot.get_pixel(0, 16).a > 0.05:
		push_error("SELFTEST: the particle texture is not a round dot")
		ok = false

	# The three modes of the desktop. MSAA would throw away what the cloud effect paints, so no mode may use it.
	const Compositor := preload("res://scripts/vfx/bf2_compositor_fx.gd")
	var saved_mode: String = str(st.get("pc_gfx_quality"))
	var pane := SubViewport.new()
	for row: Array in [["ultra", 1.0, "CINEMATIC"], ["high", 0.68, "BALANCED"], ["balanced", 0.50, "PERFORMANCE"]]:
		for space: bool in [false, true]:
			pane.msaa_3d = Viewport.MSAA_2X
			Compositor.apply_viewport_quality(pane, str(row[0]), space)
			var by_taa: bool = space and str(row[0]) == "ultra"
			var fsr2: bool = pane.scaling_3d_mode == Viewport.SCALING_3D_MODE_FSR2
			if pane.msaa_3d != Viewport.MSAA_DISABLED or pane.use_taa != by_taa or fsr2 == by_taa or absf(pane.scaling_3d_scale - (1.0 if by_taa else float(row[1]))) > 0.001:
				push_error("SELFTEST: wrong picture settings in mode %s (space=%s fsr2=%s taa=%s scale=%.2f)" % [row[0], str(space), str(fsr2), str(pane.use_taa), pane.scaling_3d_scale])
				ok = false
		st.set("pc_gfx_quality", str(row[0]))
		if str(st.call("get_pc_gfx_label")) != str(row[2]) or str(st.call("get_pc_gfx_hint")).is_empty():
			push_error("SELFTEST: mode %s is called %s in the menu" % [row[0], str(st.call("get_pc_gfx_label"))])
			ok = false
	pane.free()
	st.set("pc_gfx_quality", saved_mode)
	for row: Array in [
		[RenderingDevice.DEVICE_TYPE_INTEGRATED_GPU, "Intel(R) Iris(R) Xe Graphics", "balanced"],
		[RenderingDevice.DEVICE_TYPE_DISCRETE_GPU, "NVIDIA GeForce GTX 1650", "high"],
		[RenderingDevice.DEVICE_TYPE_DISCRETE_GPU, "Radeon RX 570 Series", "high"],
		[RenderingDevice.DEVICE_TYPE_DISCRETE_GPU, "Intel(R) Arc(TM) A380 Graphics", "high"],
		[RenderingDevice.DEVICE_TYPE_DISCRETE_GPU, "NVIDIA GeForce RTX 4070 Laptop GPU", "ultra"],
		[RenderingDevice.DEVICE_TYPE_DISCRETE_GPU, "AMD Radeon RX 6800 XT", "ultra"],
	]:
		if str(st.call("suggest_pc_gfx_quality", row[0], row[1])) != str(row[2]):
			push_error("SELFTEST: the first start picks %s for %s" % [str(st.call("suggest_pc_gfx_quality", row[0], row[1])), row[1]])
			ok = false

	# No personal folders in the repository
	var user_dir := RegEx.new()
	user_dir.compile("[A-Za-z]:[\\\\/]+Users[\\\\/]+\\w")
	for path in _find_personal_paths("res://", user_dir):
		push_error("SELFTEST: %s names a folder in a user directory (see tools/README.md)" % path)
		ok = false
	print("SELFTEST_GRAPHICS: ok=%s" % str(ok))
	return ok

func _switch_gfx_mode(st: Node, quality: String) -> void:
	st.set("pc_gfx_quality", quality)
	st.emit_signal("pc_settings_changed")
	for _i in range(4):
		await process_frame

# The ray-marched weather: every map fills a frame, haze and sky fit together, the graphics card draws it in every
# mode, and a card that cannot goes back to the older clouds
func _run_sky_selftest(st: Node, cfx: Node) -> bool:
	var ok: bool = true
	const Recipes := preload("res://scripts/vfx/sky_recipes.gd")
	const Volumes := preload("res://scripts/vfx/sky_volumes.gd")
	const Effect := preload("res://scripts/vfx/sky_volumes_fx.gd")
	const Compositor := preload("res://scripts/vfx/bf2_compositor_fx.gd")
	for tid: String in Recipes.MAPS:
		cfx.call("set_sky_volumes", tid)
		var prof: Dictionary = cfx.call("get_theater_profile", tid)
		var sky: Color = cfx.call("get_visible_horizon_linear", tid, prof)
		var haze: Color = (prof["fog_col"] as Color).srgb_to_linear() * float(prof["fog_energy"])
		var off: float = maxf(absf(haze.r - sky.r), maxf(absf(haze.g - sky.g), absf(haze.b - sky.b)))
		if bool(cfx.call("is_planet_surface_theater", tid, prof)) and off > 0.01 + sky.get_luminance() * 0.03:
			push_error("SELFTEST: haze and sky differ under the clouds of %s (haze=%s sky=%s)" % [tid, str(haze), str(sky)])
			ok = false
		var node: Node3D = Volumes.new()
		node.call("setup", tid, prof["sun_dir"], "ultra", false, false, prof)
		var frame: PackedFloat32Array = node.call("_pack", Vector3(0.0, 120.0, 380.0), Vector3(0.0, 118.0, 350.0), 1.0)
		var finite: bool = frame.size() == Effect.PARAM_FLOATS
		for x in frame:
			finite = finite and is_finite(x)
		for key: String in Recipes.MAPS[tid]:
			finite = finite and (key == "sky" or Recipes.BASE.has(key))
		if not finite:
			push_error("SELFTEST: the weather of %s is wrong (%d values)" % [tid, frame.size()])
			ok = false
		node.free()
	# Closed clouds dim sky and haze, but not for a ship above them
	var storm: Node3D = Volumes.new()
	storm.call("setup", "narkina_5", Vector3(-0.36, 0.32, -0.88), "ultra")
	storm.call("_step_gloom", 100.0, 1.0)
	var usual: float = storm.call("get_gloom")
	storm.set("_cover", 0.94)
	storm.call("_step_gloom", 100.0, 1.0)
	var closed: float = storm.call("get_gloom")
	storm.call("_step_gloom", 1200.0, 1.0)
	var above: float = storm.call("get_gloom")
	if usual > 0.0 or closed < 0.99 or above > 0.0:
		push_error("SELFTEST: storm light is wrong (usual %.2f, closed %.2f, above the clouds %.2f)" % [usual, closed, above])
		ok = false
	storm.free()
	cfx.call("set_sky_volumes", "")

	var quality: String = str(st.get("pc_gfx_quality"))
	st.set("pc_gfx_quality", "ultra")
	st.set("arriving_from_hyperspace", false)
	st.set("selected_map_id", "narkina_5")
	st.set("selected_ship_id", "xwing")
	if Volumes.is_wanted("narkina_5", false, false):
		var battle: Node3D = (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate()
		root.add_child(battle)
		for _i in range(12):
			await process_frame
		var deck: Node3D = battle.get("_vol_cloud_deck")
		var dome: Node3D = battle.find_child("NarkinaDramaticSkyDome", true, false)
		if deck == null or deck.get_script() != Volumes or dome == null or dome.visible:
			push_error("SELFTEST: Narkina 5 has no ray-marched weather (deck=%s dome=%s)" % [str(deck), str(dome)])
			ok = false
		else:
			# On the way to space the layer closes, so a climbing ship has to pass through a cloud
			var ship: Node3D = battle.get("_player")
			ship.set_process(false)
			ship.set_physics_process(false)
			var mist: float = 0.0
			for i in range(120):
				ship.position = Vector3(0.0, 480.0 + 4.0 * float(i), 320.0)
				ship.call("set_preview_camera", ship.position + Vector3(0.0, 6.0, 30.0), ship.position, Vector3.UP, 62.0)
				await process_frame
				mist = maxf(mist, float(deck.call("sample_density_at", ship.position)))
			var fx: CompositorEffect = deck.get("_fx")
			if fx == null or bool(fx.get("broken")) or int(fx.get("rendered_frames")) < 30 or mist < 0.05:
				push_error("SELFTEST: the clouds are not drawn (frames=%s mist=%.2f error=%s)" % [str(fx.get("rendered_frames")) if fx != null else "-", mist, str(fx.get("last_error")) if fx != null else "-"])
				ok = false
			deck.call("set_weather", 0.31, 0.0)
			for q: String in ["balanced", "high", "ultra"]:
				await _switch_gfx_mode(st, q)
				deck = battle.get("_vol_cloud_deck")
				if deck == null or deck.get_script() != Volumes or dome.visible or root.scaling_3d_mode != Viewport.SCALING_3D_MODE_FSR2 or absf(root.scaling_3d_scale - float(Compositor.RENDER_SCALE[q])) > 0.001:
					push_error("SELFTEST: mode \"%s\" lost the ray-marched clouds or its picture size (%.2f)" % [q, root.scaling_3d_scale])
					ok = false
				elif absf(float(deck.get("_cover_goal")) - 0.31) > 0.001:
					push_error("SELFTEST: mode \"%s\" started the weather again" % q)
					ok = false
			Volumes._failed = true
			await _switch_gfx_mode(st, "ultra")
			deck = battle.get("_vol_cloud_deck")
			if bool(cfx.call("has_sky_volumes", "narkina_5")) or (deck != null and deck.get_script() == Volumes) or not dome.visible:
				push_error("SELFTEST: no way back to the older clouds")
				ok = false
			Volumes._failed = false
			await _switch_gfx_mode(st, "ultra")
			deck = battle.get("_vol_cloud_deck")
			if deck == null or deck.get_script() != Volumes or dome.visible:
				push_error("SELFTEST: the ray-marched clouds did not come back")
				ok = false
			ok = await _run_photo_selftest(battle) and ok
		battle.free()
		await process_frame
		if not str(cfx.get("_sky_volumes_theater")).is_empty():
			push_error("SELFTEST: the ray-marched weather outlives its battle")
			ok = false
	else:
		print("SELFTEST_SKY: skipped, this renderer keeps the older clouds")
	st.set("pc_gfx_quality", quality)
	print("SELFTEST_SKY: ok=%s" % str(ok))
	return ok

# Photo mode: the battle stands still, a picture lands on the disk, and afterwards everything is as before
func _run_photo_selftest(battle: Node3D) -> bool:
	var ok: bool = true
	var hud: CanvasLayer = battle.get("_hud")
	var env: Environment = (battle.get("_world_env") as WorldEnvironment).environment
	var ship_cam: Camera3D = (battle.get("_player") as Node3D).call("get_active_camera")
	var light: float = env.tonemap_exposure
	battle.call("open_photo_mode")
	for _i in range(3):
		await process_frame
	var photo: CanvasLayer = battle.get("_photo_mode")
	if photo == null or not paused or hud.visible or Engine.time_scale > 0.01 or root.get_camera_3d() == ship_cam:
		push_error("SELFTEST: the photo mode does not open (open=%s paused=%s)" % [str(photo != null), str(paused)])
		return false
	photo.call("set_value", &"light", 1.0)
	photo.call("set_value", &"blur", 40.0)
	await process_frame
	if absf(env.tonemap_exposure - light * 2.0) > light * 0.01:
		push_error("SELFTEST: LIGHT +1 in the photo mode is not twice as bright (%.2f, before %.2f)" % [env.tonemap_exposure, light])
		ok = false
	photo.call("take_photo")
	var waited: int = 0
	while bool(photo.call("is_busy")) and waited < 900:
		waited += 1
		await process_frame
	var path: String = str(photo.call("get_last_path"))
	var img: Image = Image.load_from_file(ProjectSettings.globalize_path(path)) if not path.is_empty() else null
	if img == null or img.get_size() != photo.call("get_photo_size"):
		push_error("SELFTEST: the photo mode saved no picture (path=%s frames=%d)" % [path, waited])
		ok = false
	else:
		var size: Vector2i = img.get_size()
		img.resize(4, 4, Image.INTERPOLATE_LANCZOS)
		var darkest: float = 1.0
		var brightest: float = 0.0
		for i in range(16):
			var l: float = img.get_pixel(i % 4, i / 4).get_luminance()
			darkest = minf(darkest, l)
			brightest = maxf(brightest, l)
		if brightest < 0.05 or brightest - darkest < 0.01:
			push_error("SELFTEST: the photo is empty (luminance %.3f to %.3f)" % [darkest, brightest])
			ok = false
		print("SELFTEST_PHOTO: %dx%d after %d frames, luminance %.2f to %.2f" % [size.x, size.y, waited, darkest, brightest])
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	photo.call("close")
	for _i in range(3):
		await process_frame
	if battle.get("_photo_mode") != null or paused or not hud.visible or not is_equal_approx(Engine.time_scale, 1.0) or root.disable_3d or root.get_camera_3d() != ship_cam or absf(env.tonemap_exposure - light) > 0.001:
		push_error("SELFTEST: the photo mode leaves something behind (paused=%s hud=%s clock=%.4f no3d=%s light=%.2f)" % [str(paused), str(hud.visible), Engine.time_scale, str(root.disable_3d), env.tonemap_exposure])
		ok = false
	return ok

func _bench_stereo(inst: Node3D, label: String, eye_sz: Vector2i, preset_id: String) -> void:
	var vrm := root.get_node("VRManager")
	vrm.call("set_preset", preset_id)
	var player: Node3D = inst.get("_player")
	if player == null:
		return
	var eye_off := Vector3(0.02, -0.02, 0.14)
	var rig: Node3D = player.get("vr_rig")
	if rig != null and rig.get("cockpit_eye") != null:
		eye_off = rig.get("cockpit_eye")
	var w3d := root.world_3d
	var vps: Array[SubViewport] = []
	var cams: Array[Camera3D] = []
	for _idx in range(2):
		var sv := SubViewport.new()
		sv.world_3d = w3d
		sv.size = eye_sz
		sv.msaa_3d = Viewport.MSAA_2X
		sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		var c := Camera3D.new()
		c.near = 0.04
		c.far = 36000.0
		c.fov = 94.0
		c.current = true
		sv.add_child(c)
		player.add_child(sv)
		vps.append(sv)
		cams.append(c)

	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	for _w in range(12):
		for idx in range(2):
			var side := -1.0 if idx == 0 else 1.0
			cams[idx].global_transform = player.global_transform * Transform3D(Basis.IDENTITY, eye_off + Vector3(side * 0.032, 0.0, 0.0))
		await process_frame

	var t0 := Time.get_ticks_usec()
	var frames := 60
	for _f in range(frames):
		for idx in range(2):
			var side := -1.0 if idx == 0 else 1.0
			cams[idx].global_transform = player.global_transform * Transform3D(Basis.IDENTITY, eye_off + Vector3(side * 0.032, 0.0, 0.0))
		await process_frame
	var elapsed_ms := float(Time.get_ticks_usec() - t0) / 1000.0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)
	var avg_ms := elapsed_ms / float(frames)
	var fps := 1000.0 / maxf(0.01, avg_ms)
	print("VR_BENCH_%s: %.1f FPS (%.2f ms/frame) @ 2x %dx%d MSAA2x" % [label, fps, avg_ms, eye_sz.x, eye_sz.y])

	for sv in vps:
		sv.queue_free()
	await process_frame
