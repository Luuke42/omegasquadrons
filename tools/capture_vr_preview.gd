extends SceneTree

# Renders real GPU Vulkan 1.4 Forward+ Meta Quest 6DOF PCVR Cockpit previews
# AND benchmarks true stereo rendering (2x 1440x1584 MSAA 2x) on this PC's GTX 1650.

var _out_dir: String = ""

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			_out_dir = a.substr(6)
	if _out_dir.is_empty():
		_out_dir = "user://"
	DirAccess.make_dir_recursive_absolute(_out_dir)

	await process_frame
	await process_frame

	var configs := [
		["vr_endor_xwing_cockpit.png", "endor_executor", "xwing", "res://assets/fotg/cockpits/starfighter.glb", Color(0.32, 0.86, 1.0), Vector3(0.02, -0.02, 0.14), Vector3(-2.0, -3.5, -2.0)],
		["vr_coruscant_arc170_cockpit.png", "coruscant", "arc170", "res://assets/fotg/cockpits/arc170.glb", Color(0.32, 0.86, 1.0), Vector3(0.02, -0.02, 0.08), Vector3(-3.0, -4.0, -1.5)],
		["vr_bespin_tie_cockpit.png", "bespin_sunset", "tie_interceptor", "res://assets/fotg/cockpits/tie_interceptor.glb", Color(1.0, 0.56, 0.24), Vector3(0.02, 0.02, 0.12), Vector3(-1.0, -3.0, -2.0)],
	]

	for cfg in configs:
		var fname: String = cfg[0]
		var map_id: String = cfg[1]
		var ship_id: String = cfg[2]
		var ck_glb: String = cfg[3]
		var accent: Color = cfg[4]
		var head_off: Vector3 = cfg[5]
		var head_rot: Vector3 = cfg[6]

		var inst := _load_vr_scene(map_id, ship_id, ck_glb, accent, head_off, head_rot)
		for _f in range(20):
			await process_frame
		var img := root.get_texture().get_image()
		if img != null and not img.is_empty():
			var out_p := _out_dir.path_join(fname)
			img.save_png(out_p)
			print("SAVED: ", out_p)
		else:
			push_error("Empty VR frame: " + fname)

		if map_id == "endor_executor":
			await _capture_stereo_sbs(inst, head_off, head_rot, "vr_quest_stereo_sbs.png")
			await _bench_stereo(inst, "ENDOR", head_off, head_rot)
		elif map_id == "bespin_sunset":
			await _bench_stereo(inst, "BESPIN", head_off, head_rot)

		inst.queue_free()
		await process_frame
		await process_frame

	quit(0)

func _load_vr_scene(map_id: String, ship_id: String, ck_glb: String, accent: Color, head_off: Vector3, head_rot: Vector3) -> Node3D:
	var st := root.get_node("SquadronState")
	st.selected_map_id = map_id
	st.selected_ship_id = ship_id
	st.explorer_mode = false

	var packed := ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene
	var inst := packed.instantiate() as Node3D
	root.add_child(inst)

	# Hide flat 2D HUD for pure 6DOF VR immersion
	for ch in inst.get_children():
		if ch is CanvasLayer:
			(ch as CanvasLayer).visible = false
		elif ch is WorldEnvironment:
			var env := (ch as WorldEnvironment).environment
			if env != null:
				# VR 90 FPS Forward+ Profile: crisp AgX + HDR Bloom, drop heavy screen-space passes
				env.ssao_enabled = false
				env.ssil_enabled = false
				env.ssr_enabled = false
				env.volumetric_fog_enabled = false
				env.glow_hdr_threshold = 1.20
				env.glow_intensity = 0.56
		elif ch is DirectionalLight3D and (ch as DirectionalLight3D).shadow_enabled:
			var sun := ch as DirectionalLight3D
			sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
			sun.directional_shadow_max_distance = 1200.0
	RenderingServer.directional_shadow_atlas_set_size(2048, true)
	root.msaa_3d = Viewport.MSAA_2X

	var player: Node3D = inst.get("_player")
	if player != null:
		# Freeze player flight loop during static cockpit preview so camera stays anchored at 6DOF head pose
		player.set_process(false)
		# Hide exterior player model so camera sits cleanly inside real 3D cockpit
		var ext_m = player.get("_model")
		if ext_m is Node3D:
			(ext_m as Node3D).visible = false
		var pcam: Camera3D = player.get("camera")
		if pcam != null:
			pcam.near = 0.04
			pcam.far = 36000.0
			pcam.fov = 96.0
			pcam.position = head_off
			pcam.rotation_degrees = head_rot

		# Mount real 3D cockpit GLB directly inside the player's airframe
		if FileAccess.file_exists(ck_glb):
			var ck_packed := ResourceLoader.load(ck_glb) as PackedScene
			if ck_packed != null:
				var ck := ck_packed.instantiate() as Node3D
				ck.name = "VrCockpit"
				ck.rotation_degrees.y = 180.0
				player.add_child(ck)
				_tune_cockpit_mats(ck)
				var bb := _calc_aabb(ck)
				print("COCKPIT_AABB ", ck_glb, " min=", bb.position, " max=", bb.end, " center=", bb.get_center(), " size=", bb.size)

				# Subtle instrument glow bounce light inside cockpit
				var il := OmniLight3D.new()
				il.light_color = accent.lerp(Color(1.0, 0.85, 0.68), 0.35)
				il.light_energy = 0.90
				il.omni_range = 2.6
				il.light_volumetric_fog_energy = 0.0
				il.position = Vector3(0.0, -0.18, -0.55)
				player.add_child(il)

		# Diegetic 3D holographic targeting reticle at 1.35m stereo depth in front of pilot eyes
		var holo := _build_3d_holo_reticle(accent)
		holo.position = Vector3(0.0, 0.0, -1.35)
		player.add_child(holo)

	return inst

func _tune_cockpit_mats(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var nlow := mi.name.to_lower()
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					var mlow: String = dup.resource_name.to_lower()
					dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if "glass" in mlow or "canopy" in mlow or "window" in mlow or "hud" in mlow or "glass" in nlow or "canopy" in nlow:
						dup.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
						dup.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
						dup.albedo_color = Color(0.75, 0.92, 1.0, 0.08)
						dup.roughness = 0.08
						dup.metallic = 0.14
					elif dup.emission_texture != null:
						dup.emission_enabled = true
						dup.emission = Color.WHITE
						dup.emission_energy_multiplier = 2.4
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_tune_cockpit_mats(ch)

func _build_3d_holo_reticle(col: Color) -> Node3D:
	var root_h := Node3D.new()
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	mat.albedo_color = Color(col.r, col.g, col.b, 0.72)
	mat.emission_enabled = true
	mat.emission = col
	mat.emission_energy_multiplier = 2.8

	var ring := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = 0.048
	tm.outer_radius = 0.053
	tm.rings = 32
	tm.ring_segments = 8
	ring.mesh = tm
	ring.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	ring.material_override = mat
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root_h.add_child(ring)

	for i in range(4):
		var tick := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.032, 0.0045, 0.002) if i < 2 else Vector3(0.0045, 0.032, 0.002)
		tick.mesh = bm
		var off := 0.072 if (i % 2 == 0) else -0.072
		tick.position = Vector3(off, 0.0, 0.0) if i < 2 else Vector3(0.0, off, 0.0)
		tick.material_override = mat
		tick.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root_h.add_child(tick)

	# Curved side telemetry arcs (Shield left, Speed right) in real 3D stereo depth
	for side in [-1.0, 1.0]:
		for seg in range(7):
			var ang := -0.45 + float(seg) * 0.15
			var arc_bit := MeshInstance3D.new()
			var ab := BoxMesh.new()
			ab.size = Vector3(0.011, 0.034, 0.002)
			arc_bit.mesh = ab
			var r := 0.255
			arc_bit.position = Vector3(side * cos(ang) * r, sin(ang) * r, 0.0)
			arc_bit.rotation.z = side * ang
			var sm := mat.duplicate() as StandardMaterial3D
			var scol := Color(0.24, 0.94, 0.56, 0.65) if side < 0.0 else Color(0.32, 0.88, 1.0, 0.65)
			sm.albedo_color = scol
			sm.emission = Color(scol.r, scol.g, scol.b)
			sm.emission_energy_multiplier = 2.4
			arc_bit.material_override = sm
			arc_bit.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root_h.add_child(arc_bit)
	return root_h

func _capture_stereo_sbs(inst: Node3D, head_off: Vector3, head_rot: Vector3, out_name: String) -> void:
	var player: Node3D = inst.get("_player")
	if player == null:
		return
	var eye_w := 960
	var eye_h := 960
	var w3d := root.world_3d
	var vps: Array[SubViewport] = []
	var cams: Array[Camera3D] = []
	for side in [-1.0, 1.0]:
		var sv := SubViewport.new()
		sv.world_3d = w3d
		sv.size = Vector2i(eye_w, eye_h)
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
	for _f in range(10):
		for idx in range(2):
			var side := -1.0 if idx == 0 else 1.0
			var local_b := Basis.from_euler(Vector3(deg_to_rad(head_rot.x), deg_to_rad(head_rot.y), deg_to_rad(head_rot.z)))
			cams[idx].global_transform = player.global_transform * Transform3D(local_b, head_off + Vector3(side * 0.032, 0.0, 0.0))
		await process_frame

	var li := vps[0].get_texture().get_image()
	var ri := vps[1].get_texture().get_image()
	li.convert(Image.FORMAT_RGBA8)
	ri.convert(Image.FORMAT_RGBA8)
	var out_img := Image.create(eye_w * 2, eye_h, false, Image.FORMAT_RGBA8)
	out_img.blit_rect(li, Rect2i(0, 0, eye_w, eye_h), Vector2i(0, 0))
	out_img.blit_rect(ri, Rect2i(0, 0, eye_w, eye_h), Vector2i(eye_w, 0))
	# Subtle Meta Quest rounded lens bezel mask & center IPD bridge
	var mask_col := Color(0.02, 0.02, 0.03, 1.0)
	var r_lim := 0.96
	for y in range(eye_h):
		var ny := (float(y) / float(eye_h) - 0.5) * 2.0
		for x in range(eye_w):
			var nx := (float(x) / float(eye_w) - 0.5) * 2.0
			var d4 := pow(absf(nx), 3.6) + pow(absf(ny), 3.6)
			if d4 > pow(r_lim, 3.6):
				out_img.set_pixel(x, y, mask_col)
				out_img.set_pixel(x + eye_w, y, mask_col)
	var out_p := _out_dir.path_join(out_name)
	out_img.save_png(out_p)
	print("SAVED: ", out_p)
	for sv in vps:
		sv.queue_free()
	await process_frame

func _bench_stereo(inst: Node3D, label: String, head_off: Vector3, head_rot: Vector3) -> void:
	var player: Node3D = inst.get("_player")
	if player == null:
		return
	var w3d := root.world_3d
	var vps: Array[SubViewport] = []
	var cams: Array[Camera3D] = []
	for side in [-1.0, 1.0]:
		var sv := SubViewport.new()
		sv.world_3d = w3d
		sv.size = Vector2i(1440, 1584)
		sv.msaa_3d = Viewport.MSAA_2X
		sv.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		var c := Camera3D.new()
		c.near = 0.04
		c.far = 36000.0
		c.fov = 96.0
		c.current = true
		sv.add_child(c)
		player.add_child(sv)
		vps.append(sv)
		cams.append(c)
	var local_b := Basis.from_euler(Vector3(deg_to_rad(head_rot.x), deg_to_rad(head_rot.y), deg_to_rad(head_rot.z)))
	for _w in range(15):
		for idx in range(2):
			var side := -1.0 if idx == 0 else 1.0
			cams[idx].global_transform = player.global_transform * Transform3D(local_b, head_off + Vector3(side * 0.032, 0.0, 0.0))
		await process_frame
	var t0 := Time.get_ticks_usec()
	var frames := 60
	for _f in range(frames):
		for idx in range(2):
			var side := -1.0 if idx == 0 else 1.0
			cams[idx].global_transform = player.global_transform * Transform3D(local_b, head_off + Vector3(side * 0.032, 0.0, 0.0))
		await process_frame
	var elapsed_ms := float(Time.get_ticks_usec() - t0) / 1000.0
	var avg_ms := elapsed_ms / float(frames)
	var fps := 1000.0 / maxf(0.01, avg_ms)
	print("VR_BENCH_%s_STEREO: %.1f FPS (%.2f ms/frame) @ 2x 1440x1584 MSAA2x" % [label, fps, avg_ms])
	for sv in vps:
		sv.queue_free()
	await process_frame

func _calc_aabb(node: Node3D) -> AABB:
	var st := {"has": false, "box": AABB()}
	_accum(node, Transform3D.IDENTITY, st)
	return st["box"]

func _accum(node: Node, xf: Transform3D, st: Dictionary) -> void:
	var cur := xf
	if node is Node3D:
		cur = xf * (node as Node3D).transform
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var b := mi.get_aabb()
			var p0 := b.position
			var s := b.size
			var pts := [p0, p0 + Vector3(s.x, 0, 0), p0 + Vector3(0, s.y, 0), p0 + Vector3(0, 0, s.z), p0 + Vector3(s.x, s.y, 0), p0 + Vector3(s.x, 0, s.z), p0 + Vector3(0, s.y, s.z), p0 + s]
			for pt in pts:
				var wp: Vector3 = cur * pt
				if not st["has"]:
					st["box"] = AABB(wp, Vector3.ZERO)
					st["has"] = true
				else:
					st["box"] = (st["box"] as AABB).expand(wp)
	for ch in node.get_children():
		_accum(ch, cur, st)
