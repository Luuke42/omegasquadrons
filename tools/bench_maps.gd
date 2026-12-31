extends SceneTree
# Repeatable picture + GPU benchmark for the battle maps. Changes nothing in the project.
#
#   godot --path . --windowed --resolution 1600x900 --disable-vsync --script res://tools/bench_maps.gd -- \
#       --maps=tatooine,naboo --quality=ultra --out=user://bench --tag=before
#
#   --maps     comma list, or "all" (29 entries: 28 maps + "scarif_ground")
#   --quality  ultra | high | balanced
#   --views    chase (playing, behind the ship), sun (towards the visible sun), away (opposite),
#              climb (towards the sun on the way to space, planet maps only),
#              room (inside the biggest room with fog, maps without one skip it)
#   --frames   measured frames per view (median and p90 are reported)
#   --tris     1 = also list the heaviest objects of the map
#   --steps    optional what-if steps after the views, e.g. nosky,novol,taa,noshadow (running game only). They add up,
#              so nosky has to come before nopost. storm = the heaviest weather of the ray-marched clouds,
#              photo = a picture with the photo mode of the game (last step, saved 1920 pixels wide)
#   --flight   1 = no measurement, but six short moves with every frame saved: behind the ship, cockpit, around
#              the ship, low flight, high above, very slow. With --fixed-fps 30 every version flies the same way.
#
# Prints one BENCH line per view, appends it to <out>/bench_<tag>.csv and saves <out>/<map>_<view>_<tag>.jpg.
# tools/bench_maps.py runs every map in its own process and prints the before/after table.

const ALL_MAPS: Array[String] = [
	"star_forge", "naboo", "geonosis", "geonosis_rings", "kamino", "lucrehulk_dock", "umbara",
	"coruscant", "cato_neimoidia", "mustafar", "the_maw", "narkina_5", "atollon", "scarif", "tatooine", "death_star", "fondor",
	"hoth", "hoth_asteroids", "bespin_day", "bespin_sunset", "endor_executor", "mandalore", "jakku",
	"mon_cala", "vong_coruscant", "starkiller_base", "supremacy_dqar", "sinta_glacier", "exegol",
	"eadu", "lothal", "dathomir", "scarif_ground",
]
const CSV_HEAD := "map,quality,view,gpu_med_ms,gpu_p90_ms,cpu_med_ms,frame_med_ms,draws,prims,vram_mb,width,height,aa"
# Fixed beach view for the one map that starts in orbit but is also played on the ground
const SCARIF_GROUND_POS := Vector3(320.0, -138.0, 620.0)
const SCARIF_GROUND_LOOK := Vector3(0.0, -140.0, -300.0)
const CLIMB_Y := 860.0
const FLIGHT_PARTS: Array[String] = ["chase", "cockpit", "orbit", "low", "high", "slow"]
const FLIGHT_FRAMES := 60
# Middle of the picture, saved without compression to measure flicker
const FLIGHT_CROP := Vector2i(640, 360)

var _args: Dictionary = {}
var _inst: Node = null
var _start_pos := Vector3.ZERO
var _out := "user://bench"
var _tag := "run"
var _quality := "ultra"

func _arg(key: String, fallback: String) -> String:
	return str(_args.get(key, fallback))

func _initialize() -> void:
	for a in OS.get_cmdline_user_args():
		var s := str(a)
		if s.begins_with("--") and s.find("=") > 0:
			_args[s.substr(2, s.find("=") - 2)] = s.substr(s.find("=") + 1)
	_out = _arg("out", "user://bench")
	_tag = _arg("tag", "run")
	_quality = _arg("quality", "ultra")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(_out))
	await process_frame
	await process_frame
	var vrm := root.get_node("VRManager")
	vrm.call("disable_vr")
	vrm.call("set_cockpit_preview", false)
	root.get_node("SquadronState").set("pc_gfx_quality", _quality)
	print("DEVICE|%s|%s|size=%s" % [RenderingServer.get_video_adapter_name(), str(Engine.get_version_info().get("string", "")), str(root.size)])
	var maps: Array = ALL_MAPS.duplicate() if _arg("maps", "all") == "all" else Array(_arg("maps", "all").split(",", false))
	for m in maps:
		await _run_map(str(m))
	quit(0)

func _wait_frames(n: int) -> void:
	for _i in range(n):
		await process_frame

func _wait_seconds(sec: float, min_frames: int) -> void:
	var t0 := Time.get_ticks_msec()
	var n := 0
	while n < min_frames or float(Time.get_ticks_msec() - t0) < sec * 1000.0:
		await process_frame
		n += 1

func _run_map(entry: String) -> void:
	var on_ground := entry == "scarif_ground"
	var tid := "scarif" if on_ground else entry
	var st := root.get_node("SquadronState")
	var th: Dictionary = root.get_node("ShipCatalog").call("get_theater", tid)
	seed(4242)
	st.set("selected_map_id", tid)
	st.set("selected_era", str(th.get("era", "gcw")))
	st.set("selected_faction", "alliance")
	st.set("selected_ship_id", str(th.get("ship", "xwing")))
	st.set("explorer_mode", false)
	st.set("splitscreen_enabled", false)
	st.set("arriving_from_hyperspace", false)
	st.set("default_cam_mode", 0)
	var t0 := Time.get_ticks_msec()
	_inst = (ResourceLoader.load("res://scenes/starfighter_battle.tscn") as PackedScene).instantiate()
	root.add_child(_inst)
	await process_frame
	print("LOADED|%s|ms=%d" % [entry, Time.get_ticks_msec() - t0])
	# The still views always start from the spawn point, so two runs show the same place
	var pl: Node3D = _inst.get("_player")
	_start_pos = pl.global_position if pl != null else Vector3.ZERO
	if on_ground:
		_inst.call("setup_scarif_ground_battle_preview", SCARIF_GROUND_POS, SCARIF_GROUND_LOOK, 0.0, 62.0)
	if _arg("flight", "0") == "1":
		await _wait_frames(180)
	else:
		await _wait_seconds(float(_arg("warm", "6")), 90)
	var hud: Variant = _inst.get("_hud")
	if hud is Node:
		(hud as Node).set("visible", false)
		await _wait_frames(2)
	if _arg("flight", "0") == "1":
		if on_ground:
			_start_pos = SCARIF_GROUND_POS + Vector3(0.0, 25.0, 0.0)
		await _fly(entry, ["low", "high", "slow"] if on_ground else FLIGHT_PARTS)
		_inst.queue_free()
		_inst = null
		await _wait_frames(4)
		return
	_print_light(entry)
	var views: PackedStringArray = PackedStringArray(["ground"]) if on_ground else _arg("views", "chase,sun,away").split(",", false)
	for v in views:
		var view := str(v)
		if view != "chase" and view != "ground":
			if not _place_camera(view):
				continue
			await _wait_seconds(1.2 if view == "room" else 0.0, 36)
			paused = true
			await _wait_frames(24)
		_save(_out.path_join("%s_%s_%s.jpg" % [entry, view, _tag]))
		await _measure(entry, view)
		paused = false
	if _arg("tris", "0") == "1":
		_print_heavy(entry)
	var steps := _arg("steps", "")
	if not steps.is_empty():
		paused = true
		for s in steps.split(",", false):
			if str(s) == "photo":
				await _photo(entry)
				continue
			_what_if(str(s))
			await _wait_frames(30)
			_save(_out.path_join("%s_step-%s_%s.jpg" % [entry, str(s), _tag]))
			await _measure(entry, "step-" + str(s))
		paused = false
	_inst.queue_free()
	_inst = null
	await _wait_frames(4)

func _aa_name() -> String:
	var mode := "bilinear"
	if root.scaling_3d_mode == Viewport.SCALING_3D_MODE_FSR2:
		mode = "fsr2"
	elif root.scaling_3d_mode == Viewport.SCALING_3D_MODE_FSR:
		mode = "fsr1"
	return "%s@%.2f%s%s" % [mode, root.scaling_3d_scale, "+taa" if root.use_taa else "", "+msaa" if root.msaa_3d != Viewport.MSAA_DISABLED else ""]

func _measure(entry: String, view: String) -> void:
	var n := maxi(12, int(_arg("frames", "90")))
	var rid := root.get_viewport_rid()
	RenderingServer.viewport_set_measure_render_time(rid, true)
	await _wait_frames(10)
	var gpu: Array[float] = []
	var cpu: Array[float] = []
	var frame: Array[float] = []
	var last := Time.get_ticks_usec()
	for _i in range(n):
		await process_frame
		var now := Time.get_ticks_usec()
		frame.append(float(now - last) / 1000.0)
		last = now
		gpu.append(RenderingServer.viewport_get_measured_render_time_gpu(rid))
		cpu.append(RenderingServer.viewport_get_measured_render_time_cpu(rid) + RenderingServer.get_frame_setup_time_cpu())
	RenderingServer.viewport_set_measure_render_time(rid, false)
	gpu.sort()
	cpu.sort()
	frame.sort()
	var draws: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	var prims: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME)
	var vram := float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0
	var row := "%s,%s,%s,%.2f,%.2f,%.2f,%.2f,%d,%d,%.0f,%d,%d,%s" % [
		entry, _quality, view, gpu[n / 2], gpu[int(float(n) * 0.9)], cpu[n / 2], frame[n / 2], draws, prims, vram,
		root.size.x, root.size.y, _aa_name(),
	]
	print("BENCH|" + row)
	var path := _out.path_join("bench_%s.csv" % _tag)
	var fresh := not FileAccess.file_exists(path)
	var f := FileAccess.open(path, FileAccess.WRITE if fresh else FileAccess.READ_WRITE)
	if f != null:
		if fresh:
			f.store_line(CSV_HEAD)
		else:
			f.seek_end()
		f.store_line(row)
		f.close()

func _save(path: String) -> void:
	var img := root.get_texture().get_image()
	if img == null or img.is_empty():
		print("EMPTY|", path)
		return
	if img.get_width() > 1280:
		img.resize(1280, int(1280.0 * float(img.get_height()) / float(img.get_width())), Image.INTERPOLATE_LANCZOS)
	img.save_jpg(path, 0.92)
	print("SAVED|", path)

func _sky_sun() -> Vector3:
	var key: DirectionalLight3D = _inst.get("_key_sun")
	var we: WorldEnvironment = _inst.get("_world_env")
	var sm: ShaderMaterial = null
	if we != null and we.environment != null and we.environment.sky != null:
		sm = we.environment.sky.sky_material as ShaderMaterial
	if sm != null:
		var surface := float(sm.get_shader_parameter("atmo_blend")) > 0.5
		var sv: Variant = sm.get_shader_parameter("sun_dir" if surface else "space_sun_dir")
		if sv is Vector3 and (sv as Vector3).length() > 0.01:
			return (sv as Vector3).normalized()
	return key.global_transform.basis.z.normalized() if key != null else Vector3(0.0, 0.3, -1.0).normalized()

func _print_light(entry: String) -> void:
	var key: DirectionalLight3D = _inst.get("_key_sun")
	if key == null:
		return
	var to_light := key.global_transform.basis.z.normalized()
	var to_sun := _sky_sun()
	print("SUN|%s|light=(%.2f,%.2f,%.2f)|visible=(%.2f,%.2f,%.2f)|angle=%.1f" % [
		entry, to_light.x, to_light.y, to_light.z, to_sun.x, to_sun.y, to_sun.z,
		rad_to_deg(acos(clampf(to_light.dot(to_sun), -1.0, 1.0))),
	])

func _collect(n: Node, out: Array) -> void:
	out.append(n)
	for c in n.get_children(true):
		_collect(c, out)

func _ground_y(x: float, z: float) -> float:
	var ground: Node = _terrain()
	return float(ground.call("sample_height", x, z)) if ground != null else NAN

func _biggest_room() -> FogVolume:
	var nodes: Array = []
	_collect(_inst, nodes)
	var best: FogVolume = null
	for n in nodes:
		if n is FogVolume and str((n as Node).name).begins_with("Interior") and (n as Node3D).is_visible_in_tree():
			if best == null or (n as FogVolume).size.length() > best.size.length():
				best = n as FogVolume
	return best

func _place_camera(view: String) -> bool:
	var pl: Node3D = _inst.get("_player")
	if pl == null:
		return false
	pl.set_process(false)
	pl.set_physics_process(false)
	pl.global_position = _start_pos
	if view == "room":
		var room: FogVolume = _biggest_room()
		if room == null:
			return false
		var axis: Vector3 = Vector3.BACK if room.size.z >= room.size.x else Vector3.RIGHT
		var along: Vector3 = (room.global_transform.basis * axis).normalized()
		var from: Vector3 = room.global_position - along * maxf(room.size.x, room.size.z) * 0.3
		pl.call("set_preview_camera", from, from + along * 100.0, Vector3.UP, 62.0)
		return true
	var fwd := _sky_sun()
	fwd.y = 0.0
	fwd = fwd.normalized() if fwd.length() > 0.01 else Vector3(0.0, 0.0, -1.0)
	if view == "climb":
		var tid := str(root.get_node("SquadronState").get("selected_map_id"))
		if tid != "scarif" and bool((root.get_node("CinemaFX").call("get_theater_profile", tid) as Dictionary).get("orbital_start", true)):
			return false
		pl.global_position.y = CLIMB_Y
		pl.call("set_preview_camera", pl.global_position + fwd * 30.0, pl.global_position + fwd * 100.0 - Vector3.UP * 14.0, Vector3.UP, 62.0)
		return true
	if view == "away":
		fwd = -fwd
	var ext := float(pl.get("_extent"))
	# In front of the ship, so the ship itself is not in the picture
	var pos := _start_pos + fwd * ext * 2.4 + Vector3.UP * ext * 0.6
	var ground := _ground_y(pos.x, pos.z)
	if not is_nan(ground):
		pos.y = ground + 34.0
	pl.call("set_preview_camera", pos, pos + fwd * 100.0 + Vector3.UP * 4.0, Vector3.UP, 62.0)
	return true

func _terrain() -> Node:
	var nodes: Array = []
	_collect(_inst, nodes)
	for n in nodes:
		if (n as Node).has_method("sample_height") and (n as Node).has_method("get_ring_count"):
			return n as Node
	return null

func _fly(entry: String, parts: Array) -> void:
	var pl: Node3D = _inst.get("_player")
	if pl == null:
		return
	var folder: String = _out.path_join("%s_%s" % [entry, _tag])
	DirAccess.make_dir_recursive_absolute(folder)
	var list: FileAccess = FileAccess.open(folder.path_join("parts.txt"), FileAccess.WRITE)
	list.store_string(",".join(PackedStringArray(parts)))
	list.close()
	var raw: FileAccess = FileAccess.open(folder.path_join("center.raw"), FileAccess.WRITE)
	var ground: Node = _terrain()
	var ext: float = float(pl.get("_extent"))
	# On the ground sideways to the sun, in space towards the middle of the map
	var sun: Vector3 = _sky_sun()
	var way: Vector3 = Vector3(sun.z, 0.0, -sun.x) if ground != null else Vector3(-_start_pos.x, 0.0, -_start_pos.z)
	way = way.normalized() if way.length() > 0.01 else Vector3.FORWARD
	var number: int = 0
	var low_y: float = 0.0
	for part in parts:
		if part == "low":
			paused = true
		if part == "cockpit":
			pl.call("set_camera_mode", 2, false)
			await _wait_frames(20)
		elif part == "orbit":
			pl.call("set_camera_mode", 0, false)
			pl.call("set_touch_inputs", 0.0, 0.0, 0.0, -1.0, false)
			await _wait_frames(20)
			paused = true
		for i in range(FLIGHT_FRAMES):
			var t: float = float(i) / 30.0
			if part == "chase" or part == "cockpit":
				pl.set("spawn_invuln_t", 2.0)
				pl.call("set_touch_inputs", 0.85 * sin(t * 2.6), 0.08 + 0.30 * sin(t * 1.7), 0.0, 0.75, false)
			elif part == "orbit":
				var turn: Vector3 = (pl.global_transform.basis * Vector3.BACK).rotated(Vector3.UP, t * 2.2)
				pl.call("set_preview_camera", pl.global_position + turn * ext * 2.6 + Vector3.UP * ext * 0.5, pl.global_position, Vector3.UP, 50.0)
			else:
				var ahead: Vector3 = way.rotated(Vector3.UP, 0.007 * t if part == "slow" else 0.18 * sin(t * 2.4))
				var spot: Vector3 = _start_pos + way * float({"low": 150.0, "high": 220.0, "slow": 2.0}[part]) * t
				if part == "high":
					spot.y += 300.0
					ahead.y = -0.45
				elif ground != null:
					var here: float = float(ground.call("sample_height", spot.x, spot.z))
					var soon: float = float(ground.call("sample_height", spot.x + way.x * 60.0, spot.z + way.z * 60.0))
					low_y = maxf(here, soon) if i == 0 else maxf(here, lerpf(low_y, maxf(here, soon), 0.12))
					spot.y = low_y + 28.0
				pl.call("set_preview_camera", spot, spot + ahead * 100.0, Vector3.UP, 62.0)
			await process_frame
			var img: Image = root.get_texture().get_image()
			img.save_jpg(folder.path_join("f%03d.jpg" % number), 0.9)
			var middle: Image = img.get_region(Rect2i((img.get_size() - FLIGHT_CROP) / 2, FLIGHT_CROP))
			middle.convert(Image.FORMAT_L8)
			raw.store_buffer(middle.get_data())
			number += 1
	raw.close()
	paused = false
	print("FLOWN|%s|frames=%d" % [entry, number])

func _mesh_tris(m: Mesh) -> int:
	var n := 0
	for i in range(m.get_surface_count()):
		var idx := 0
		if m is ArrayMesh:
			idx = (m as ArrayMesh).surface_get_array_index_len(i)
			if idx == 0:
				idx = (m as ArrayMesh).surface_get_array_len(i)
		else:
			var a: Array = m.surface_get_arrays(i)
			if a[Mesh.ARRAY_INDEX] != null:
				idx = (a[Mesh.ARRAY_INDEX] as PackedInt32Array).size()
			elif a[Mesh.ARRAY_VERTEX] != null:
				idx = (a[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()
		n += idx / 3
	return n

func _print_heavy(entry: String) -> void:
	var nodes: Array = []
	_collect(_inst, nodes)
	var fields: Dictionary = {}
	var total := 0
	var dirs := 0
	var fog_volumes := 0
	for n in nodes:
		if n is DirectionalLight3D and (n as DirectionalLight3D).is_visible_in_tree():
			dirs += 1
		if n is FogVolume and (n as FogVolume).is_visible_in_tree():
			fog_volumes += 1
		if not (n is GeometryInstance3D) or not (n as Node3D).is_visible_in_tree():
			continue
		var each := 0
		var cnt := 1
		if n is MultiMeshInstance3D:
			var mm: MultiMesh = (n as MultiMeshInstance3D).multimesh
			if mm != null and mm.mesh != null:
				cnt = mm.visible_instance_count if mm.visible_instance_count >= 0 else mm.instance_count
				each = _mesh_tris(mm.mesh)
		elif n is MeshInstance3D and (n as MeshInstance3D).mesh != null:
			each = _mesh_tris((n as MeshInstance3D).mesh)
		if each * cnt <= 0:
			continue
		total += each * cnt
		# The groups of a split field count as one field
		var field: Node = n
		if n is MultiMeshInstance3D and (n as Node).get_parent() is MultiMeshInstance3D:
			field = (n as Node).get_parent()
		if not fields.has(field):
			fields[field] = [0, str(field.name), str(field.get_parent().name), 0, each, (n as GeometryInstance3D).cast_shadow, 0]
		var sum: Array = fields[field]
		sum[0] += each * cnt
		sum[3] += cnt
		sum[6] += 1
	var rows: Array = fields.values()
	rows.sort_custom(func(a: Array, b: Array) -> bool: return int(a[0]) > int(b[0]))
	print("TRIS|%s|total=%d|nodes=%d|directional_lights=%d|fog_volumes=%d" % [entry, total, rows.size(), dirs, fog_volumes])
	for i in range(mini(12, rows.size())):
		var r: Array = rows[i]
		print("TRIS|%s|%d|%s|parent=%s|instances=%d|each=%d|shadow=%d|groups=%d" % [entry, r[0], r[1], r[2], r[3], r[4], r[5], r[6]])

func _photo(entry: String) -> void:
	paused = false
	_inst.call("open_photo_mode")
	await _wait_frames(3)
	var mode: CanvasLayer = _inst.get("_photo_mode")
	if mode == null:
		print("NO PHOTO|", entry)
		return
	mode.call("set_value", &"size", 2.0)
	var t0 := Time.get_ticks_msec()
	mode.call("take_photo")
	while bool(mode.call("is_busy")) and Time.get_ticks_msec() - t0 < 60000:
		await process_frame
	var path := ProjectSettings.globalize_path(str(mode.call("get_last_path")))
	print("PHOTO|%s|%s|ms=%d" % [entry, str(mode.call("get_photo_size")), Time.get_ticks_msec() - t0])
	mode.call("close")
	(_inst.get("_hud") as CanvasLayer).visible = false
	var img: Image = Image.load_from_file(path) if path.get_extension() == "png" else null
	if img == null:
		print("EMPTY|", path)
		return
	img.resize(1920, int(1920.0 * float(img.get_height()) / float(img.get_width())), Image.INTERPOLATE_LANCZOS)
	img.save_jpg(_out.path_join("%s_photo_%s.jpg" % [entry, _tag]), 0.93)
	DirAccess.remove_absolute(path)

func _what_if(step: String) -> void:
	var we: WorldEnvironment = _inst.get("_world_env")
	var env: Environment = we.environment if we != null else null
	var key: DirectionalLight3D = _inst.get("_key_sun")
	match step:
		"novol":
			env.volumetric_fog_enabled = false
		"nossil":
			env.ssil_enabled = false
		"nossr":
			env.ssr_enabled = false
		"nossao":
			env.ssao_enabled = false
		"noglow":
			env.glow_enabled = false
		"nopost":
			we.compositor = null
		"nosky":
			for e in we.compositor.compositor_effects:
				if str(e.get_script().resource_path).ends_with("sky_volumes_fx.gd"):
					e.enabled = false
		"storm":
			var sky: Node = _inst.get("_vol_cloud_deck")
			if sky != null and sky.has_method("set_weather"):
				sky.call("set_weather", 0.94, 0.86)
				sky.set("_cover", sky.get("_cover_goal"))
				sky.set("_rain", sky.get("_rain_goal"))
				paused = false
		"noshadow":
			key.shadow_enabled = false
		"taa":
			root.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
			root.scaling_3d_scale = 1.0
			root.use_taa = true
		"fsr2":
			root.use_taa = false
			root.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR2
		_:
			print("UNKNOWN STEP|", step)
