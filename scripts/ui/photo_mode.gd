extends CanvasLayer

# Photo mode of a battle (desktop, one player, offline). The battle stands still, a free camera flies around the ship
# and saves pictures to user://photos/. starfighter_battle.gd opens it with F9 or from the pause menu and hands over
# what the mode cannot know: how low the camera may go, and what the paused battle has to update for a new view.
# A picture is a viewport of its own that watches the still scene for a second or two, so it gets smoother than
# anything a running game can show, and it can be larger than the window. Strictly 7-bit ASCII.

signal closed()

const _Compositor := preload("res://scripts/vfx/bf2_compositor_fx.gd")

const FOLDER: String = "user://photos"
const REACH: float = 600.0                         # metres between the camera and the ship at most
const STILL: float = 0.0001                        # time scale of the mode: sea, smoke and fire stand still
const LARGEST: Vector2i = Vector2i(3840, 2160)
const FILM_HALF: float = 12.0                      # half the height of 35 mm film, for lens names like "50 mm"
const LENS_MIN: float = 12.0
const LENS_MAX: float = 200.0
const FOCUS_MIN: float = 3.0
const FOCUS_MAX: float = 3000.0
const LOOK_SPEED: float = 0.0032                   # radians per mouse pixel at a normal lens
const DEAD_ZONE: float = 0.16
const ROWS: Array = [                              # name, label, from, to, step, start
	[&"lens", "LENS", 0.0, 100.0, 1.0, 20.0],
	[&"tilt", "TILT", -90.0, 90.0, 1.0, 0.0],
	[&"light", "LIGHT", -2.0, 2.0, 0.1, 0.0],
	[&"blur", "BLUR", 0.0, 100.0, 5.0, 0.0],
	[&"focus", "FOCUS", 0.0, 100.0, 1.0, 0.0],
	[&"size", "SIZE", 1.0, 2.0, 1.0, 1.0],
]

var _ship: PlayerStarfighter = null
var _env: Environment = null
var _film: ShaderMaterial = null                   # vignette and grain of the map
var _floor_at: Callable = Callable()               # (x, z) -> lowest height of the camera
var _keep_up: Callable = Callable()                # (camera), once per frame
var _map: String = "battle"

var _cam: Camera3D = null
var _cam_before: Camera3D = null
var _blur: CameraAttributesPractical = CameraAttributesPractical.new()
var _pos: Vector3 = Vector3.ZERO
var _yaw: float = 0.0
var _pitch: float = 0.0
var _start_pose: Array = [Vector3.ZERO, 0.0, 0.0]
var _start_lens: float = 20.0
var _start_tilt: float = 0.0
var _extent: float = 12.0
var _light_before: float = 1.0
var _time_before: float = 1.0
var _last_us: int = 0
var _open: bool = false
var _looking: bool = false

var _panel: PanelContainer = null
var _panel_wanted: bool = true
var _hint: Label = null
var _message: Label = null
var _message_t: float = 0.0
var _sliders: Dictionary = {}
var _names: Dictionary = {}
var _values: Dictionary = {}
var _row: int = 0
var _repeat_t: float = 0.0

var _shot: SubViewport = null
var _preview: TextureRect = null
var _frames_left: int = 0
var _saving: int = -1
var _saved_ok: bool = false
var _last_path: String = ""


func open(ship: PlayerStarfighter, env: Environment, film: ShaderMaterial, map_id: String, floor_at: Callable, keep_up: Callable) -> void:
	_ship = ship
	_env = env
	_film = film
	_map = map_id
	_floor_at = floor_at
	_keep_up = keep_up
	layer = 60
	process_mode = Node.PROCESS_MODE_ALWAYS
	_extent = maxf(4.0, ship._extent)
	_time_before = Engine.time_scale
	Engine.time_scale = STILL
	if _env != null:
		_light_before = _env.tonemap_exposure
	_build_panel()
	_place_camera()
	_last_us = Time.get_ticks_usec()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_open = true
	_update_camera()


func close() -> void:
	if not _open:
		return
	_restore()
	closed.emit()


func is_busy() -> bool:
	return _shot != null or _saving != -1


func get_last_path() -> String:
	return _last_path


func get_value(key: StringName) -> float:
	return float((_sliders[key] as HSlider).value)


func set_value(key: StringName, value: float) -> void:
	(_sliders[key] as HSlider).value = value


func _exit_tree() -> void:
	_restore()
	if _saving != -1:
		WorkerThreadPool.wait_for_task_completion(_saving)
		_saving = -1


func _restore() -> void:
	if not _open:
		return
	_open = false
	_end_shot()
	Engine.time_scale = _time_before
	if _env != null:
		_env.tonemap_exposure = _light_before
	if _cam_before != null and is_instance_valid(_cam_before) and _cam_before.is_inside_tree():
		_cam_before.make_current()


# --- camera

func _place_camera() -> void:
	_cam_before = _ship.get_active_camera()
	_cam = Camera3D.new()
	_cam.name = "PhotoCamera"
	_cam.near = 0.08
	_cam.far = 85000.0
	# the world and the outside of both ships, never a cockpit
	_cam.cull_mask = PlayerStarfighter.LAYER_WORLD | PlayerStarfighter.LAYER_P1_EXT | PlayerStarfighter.LAYER_P2_EXT
	add_child(_cam)
	var from: Transform3D = _cam_before.global_transform
	var fov: float = _cam_before.fov
	if _ship.cam_mode == 2: # out of the cockpit, behind the ship
		var b: Basis = _ship.global_transform.basis.orthonormalized()
		var eye: Vector3 = _ship.global_position + b.z * _extent * 2.4 + b.y * _extent * 0.55
		from = Transform3D(Basis.IDENTITY, eye).looking_at(_ship.global_position, b.y)
		fov = 56.0
	var turn: Vector3 = from.basis.orthonormalized().get_euler()
	_start_pose = [from.origin, turn.y, turn.x]
	_start_tilt = clampf(roundf(rad_to_deg(turn.z)), -90.0, 90.0)
	_start_lens = _lens_to_slider(FILM_HALF / tan(deg_to_rad(clampf(fov, 8.0, 90.0)) * 0.5))
	_reset()
	_cam.make_current()


func _reset() -> void:
	_pos = _start_pose[0]
	_yaw = _start_pose[1]
	_pitch = _start_pose[2]
	for r: Array in ROWS:
		set_value(r[0], float(r[5]))
	set_value(&"lens", _start_lens)
	set_value(&"tilt", _start_tilt)


static func _lens_to_slider(mm: float) -> float:
	return clampf(log(mm / LENS_MIN) / log(LENS_MAX / LENS_MIN) * 100.0, 0.0, 100.0)


func _lens_mm() -> float:
	return LENS_MIN * pow(LENS_MAX / LENS_MIN, get_value(&"lens") * 0.01)


func _focus_metres() -> float:
	var f: float = get_value(&"focus")
	if f < 1.0:
		return maxf(1.0, _pos.distance_to(_ship.global_position))
	return FOCUS_MIN * pow(FOCUS_MAX / FOCUS_MIN, f * 0.01)


func _update_camera() -> void:
	var off: Vector3 = _pos - _ship.global_position
	if off.length() > REACH:
		_pos = _ship.global_position + off.normalized() * REACH
	if _floor_at.is_valid():
		_pos.y = maxf(_pos.y, float(_floor_at.call(_pos.x, _pos.z)))
	_cam.global_transform = Transform3D(Basis.from_euler(Vector3(_pitch, _yaw, deg_to_rad(get_value(&"tilt")))), _pos)
	_cam.fov = rad_to_deg(2.0 * atan(FILM_HALF / _lens_mm()))
	if _env != null:
		_env.tonemap_exposure = _light_before * pow(2.0, get_value(&"light"))
	var blur: float = get_value(&"blur") * 0.01
	if blur > 0.0:
		var d: float = _focus_metres()
		var sharp: float = _extent * 1.3 if get_value(&"focus") < 1.0 else d * 0.12
		_blur.dof_blur_amount = blur * 0.13
		_blur.dof_blur_far_enabled = true
		_blur.dof_blur_far_distance = d + sharp
		_blur.dof_blur_far_transition = maxf(4.0, d * 1.6)
		_blur.dof_blur_near_enabled = d - sharp > 1.0
		_blur.dof_blur_near_distance = maxf(0.5, d - sharp)
		_blur.dof_blur_near_transition = maxf(0.3, (d - sharp) * 0.6)
	_cam.attributes = _blur if blur > 0.0 else null
	if _keep_up.is_valid():
		_keep_up.call(_cam)


# --- every frame

func _process(_delta: float) -> void:
	if not _open:
		return
	# the clock of the game stands still, so this one is the real one
	var now: int = Time.get_ticks_usec()
	var dt: float = clampf(float(now - _last_us) * 0.000001, 0.0, 0.1)
	_last_us = now
	_message_t = maxf(0.0, _message_t - dt)
	_message.modulate.a = clampf(_message_t * 2.0, 0.0, 1.0)
	if _saving != -1 and WorkerThreadPool.is_task_completed(_saving):
		WorkerThreadPool.wait_for_task_completion(_saving)
		_saving = -1
		_say(("SAVED  " + _last_path.get_file()) if _saved_ok else "THE PHOTO COULD NOT BE SAVED")
	if _shot != null:
		if _keep_up.is_valid():
			_keep_up.call(_cam)
		_frames_left -= 1
		if _frames_left == 0:
			RenderingServer.frame_post_draw.connect(_finish_photo, CONNECT_ONE_SHOT)
		return
	_move(dt)
	_update_camera()
	_update_labels()


func _move(dt: float) -> void:
	var way: Vector3 = Vector3(
		float(Input.is_physical_key_pressed(KEY_D)) - float(Input.is_physical_key_pressed(KEY_A)),
		float(Input.is_physical_key_pressed(KEY_E)) - float(Input.is_physical_key_pressed(KEY_Q)),
		float(Input.is_physical_key_pressed(KEY_S)) - float(Input.is_physical_key_pressed(KEY_W)))
	var look: Vector2 = Vector2.ZERO
	var tilt: float = 0.0
	var pick: int = 0
	var change: int = 0
	var fast: bool = Input.is_physical_key_pressed(KEY_SHIFT)
	for pad: int in Input.get_connected_joypads():
		way += Vector3(_axis(pad, JOY_AXIS_LEFT_X), _axis(pad, JOY_AXIS_TRIGGER_RIGHT) - _axis(pad, JOY_AXIS_TRIGGER_LEFT), _axis(pad, JOY_AXIS_LEFT_Y))
		look += Vector2(_axis(pad, JOY_AXIS_RIGHT_X), _axis(pad, JOY_AXIS_RIGHT_Y))
		tilt += float(Input.is_joy_button_pressed(pad, JOY_BUTTON_LEFT_SHOULDER)) - float(Input.is_joy_button_pressed(pad, JOY_BUTTON_RIGHT_SHOULDER))
		fast = fast or Input.is_joy_button_pressed(pad, JOY_BUTTON_LEFT_STICK)
		pick += int(Input.is_joy_button_pressed(pad, JOY_BUTTON_DPAD_DOWN)) - int(Input.is_joy_button_pressed(pad, JOY_BUTTON_DPAD_UP))
		change += int(Input.is_joy_button_pressed(pad, JOY_BUTTON_DPAD_RIGHT)) - int(Input.is_joy_button_pressed(pad, JOY_BUTTON_DPAD_LEFT))
	pick += int(Input.is_physical_key_pressed(KEY_DOWN)) - int(Input.is_physical_key_pressed(KEY_UP))
	change += int(Input.is_physical_key_pressed(KEY_RIGHT)) - int(Input.is_physical_key_pressed(KEY_LEFT))
	if way.length_squared() > 0.0001:
		_pos += _cam.global_transform.basis * way.limit_length(1.0) * (_extent * (9.0 if fast else 1.6) * dt)
	if look.length_squared() > 0.0001:
		_turn(look * (1.9 * dt / LOOK_SPEED))
	if absf(tilt) > 0.0:
		set_value(&"tilt", get_value(&"tilt") + clampf(tilt, -1.0, 1.0) * 45.0 * dt)
	_step_rows(pick, change, dt)


static func _axis(pad: int, axis: JoyAxis) -> float:
	var v: float = Input.get_joy_axis(pad, axis)
	return signf(v) * maxf(0.0, absf(v) - DEAD_ZONE) / (1.0 - DEAD_ZONE)


# held arrow keys and the directional pad: one step at once, then a steady run
func _step_rows(pick: int, change: int, dt: float) -> void:
	if pick == 0 and change == 0:
		_repeat_t = 0.0
		return
	if _repeat_t > 0.0:
		_repeat_t = maxf(0.0001, _repeat_t - dt)
		if _repeat_t > 0.0001:
			return
		_repeat_t = 0.05 if change != 0 else 0.16
	else:
		_repeat_t = 0.34
	if pick != 0:
		_row = posmod(_row + signi(pick), ROWS.size())
	elif change != 0:
		var r: Array = ROWS[_row]
		var step: float = float(r[4]) * (2.0 if (r[0] as StringName) in [&"lens", &"focus"] else 1.0)
		set_value(r[0], get_value(r[0]) + step * float(signi(change)))


func _turn(pixels: Vector2) -> void:
	var k: float = LOOK_SPEED * clampf(_cam.fov / 56.0, 0.08, 1.4)
	_yaw = wrapf(_yaw - pixels.x * k, -PI, PI)
	_pitch = clampf(_pitch - pixels.y * k, -1.5, 1.5)


func _unhandled_input(event: InputEvent) -> void:
	if not _open:
		return
	var used: bool = true
	if _shot != null: # nothing but giving up while the picture develops
		if _is_back(event):
			_end_shot()
			_say("PHOTO CANCELLED")
	elif _is_back(event):
		get_viewport().set_input_as_handled() # first, or the battle opens the mode again with the same key
		close()
		return
	elif event is InputEventMouseMotion and _looking:
		_turn((event as InputEventMouseMotion).relative)
	elif event is InputEventMouseButton:
		var b := event as InputEventMouseButton
		if b.button_index == MOUSE_BUTTON_RIGHT:
			_looking = b.pressed
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if b.pressed else Input.MOUSE_MODE_VISIBLE
		elif b.pressed and (b.button_index == MOUSE_BUTTON_WHEEL_UP or b.button_index == MOUSE_BUTTON_WHEEL_DOWN):
			set_value(&"lens", get_value(&"lens") + (4.0 if b.button_index == MOUSE_BUTTON_WHEEL_UP else -4.0))
	elif event is InputEventKey and event.is_pressed() and not event.is_echo():
		match (event as InputEventKey).physical_keycode:
			KEY_SPACE, KEY_ENTER, KEY_KP_ENTER:
				take_photo()
			KEY_H:
				_show_panel(not _panel_wanted)
			KEY_R:
				_reset()
			KEY_O:
				open_folder()
			_:
				used = false
	elif event is InputEventJoypadButton and event.is_pressed():
		match (event as InputEventJoypadButton).button_index:
			JOY_BUTTON_A:
				take_photo()
			JOY_BUTTON_Y:
				_show_panel(not _panel_wanted)
			JOY_BUTTON_X:
				_reset()
	if used:
		get_viewport().set_input_as_handled()


static func _is_back(event: InputEvent) -> bool:
	if event is InputEventKey and event.is_pressed() and not event.is_echo():
		var code: Key = (event as InputEventKey).physical_keycode
		return code == KEY_F9 or code == KEY_ESCAPE
	if event is InputEventJoypadButton and event.is_pressed():
		var button: JoyButton = (event as InputEventJoypadButton).button_index
		return button == JOY_BUTTON_B or button == JOY_BUTTON_START
	return false


# --- taking the picture

func get_photo_size() -> Vector2i:
	var size: Vector2 = Vector2(get_window().size) * get_value(&"size")
	size *= minf(1.0, minf(float(LARGEST.x) / size.x, float(LARGEST.y) / size.y))
	return Vector2i(maxi(2, int(size.x) & ~1), maxi(2, int(size.y) & ~1))


func take_photo() -> void:
	if not _open or is_busy():
		return
	_looking = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var window: Viewport = get_viewport()
	_shot = SubViewport.new()
	_shot.name = "PhotoViewport"
	_shot.size = get_photo_size()
	_shot.world_3d = window.find_world_3d()
	_shot.use_debanding = true
	_shot.positional_shadow_atlas_size = window.positional_shadow_atlas_size
	for i in range(4):
		_shot.set_positional_shadow_atlas_quadrant_subdiv(i, window.get_positional_shadow_atlas_quadrant_subdiv(i))
	_Compositor.apply_viewport_quality(_shot, "ultra")
	_shot.mesh_lod_threshold = 0.5
	_frames_left = 44
	if get_value(&"size") > 1.5:
		_shot.scaling_3d_scale = 0.77 # the still scene fills the gaps within a few more frames
		_frames_left = 64
	_shot.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(_shot)
	var eye := Camera3D.new()
	eye.fov = _cam.fov
	eye.near = _cam.near
	eye.far = _cam.far
	eye.cull_mask = _cam.cull_mask
	eye.attributes = _cam.attributes
	_shot.add_child(eye)
	eye.global_transform = _cam.global_transform
	eye.make_current()
	if _film != null:
		var over := CanvasLayer.new()
		var look := ColorRect.new()
		look.set_anchors_preset(Control.PRESET_FULL_RECT)
		look.material = _film
		over.add_child(look)
		_shot.add_child(over)
	# the window shows the picture while it gets better, and does not draw the scene a second time
	_preview = TextureRect.new()
	_preview.set_anchors_preset(Control.PRESET_FULL_RECT)
	_preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_preview.texture = _shot.get_texture()
	add_child(_preview)
	move_child(_preview, 0)
	window.disable_3d = true
	_panel.visible = false
	_say("DEVELOPING  %d x %d" % [_shot.size.x, _shot.size.y])
	RenderingServer.directional_soft_shadow_filter_set_quality(RenderingServer.SHADOW_QUALITY_SOFT_HIGH)
	RenderingServer.environment_set_ssao_quality(RenderingServer.ENV_SSAO_QUALITY_ULTRA, false, 0.5, 2, 50.0, 300.0)
	RenderingServer.environment_set_ssil_quality(RenderingServer.ENV_SSIL_QUALITY_ULTRA, false, 0.5, 4, 50.0, 300.0)
	RenderingServer.camera_attributes_set_dof_blur_quality(RenderingServer.DOF_BLUR_QUALITY_HIGH, true)


func _finish_photo() -> void:
	if _shot == null: # cancelled in the last frame
		return
	var img: Image = _shot.get_texture().get_image()
	_end_shot()
	if img == null or img.is_empty():
		_say("THE PHOTO COULD NOT BE TAKEN")
		return
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(FOLDER))
	var stamp: String = Time.get_datetime_string_from_system().replace(":", "-").replace("T", "_")
	_last_path = "%s/%s_%s.png" % [FOLDER, _map, stamp]
	_say("SAVING  %d x %d" % [img.get_width(), img.get_height()])
	FlightAudio.play_sfx("ui_confirm", -9.0)
	_saving = WorkerThreadPool.add_task(func() -> void:
		img.convert(Image.FORMAT_RGB8)
		_saved_ok = img.save_png(_last_path) == OK
	)


func _end_shot() -> void:
	if _shot == null:
		return
	if RenderingServer.frame_post_draw.is_connected(_finish_photo):
		RenderingServer.frame_post_draw.disconnect(_finish_photo)
	_preview.queue_free()
	_preview = null
	_shot.queue_free()
	_shot = null
	_frames_left = 0
	_show_panel(_panel_wanted)
	if is_inside_tree():
		get_viewport().disable_3d = false
		CinemaFX.apply_pc_graphics(null, null, get_viewport()) # back to the quality of the chosen mode
	RenderingServer.camera_attributes_set_dof_blur_quality(int(ProjectSettings.get_setting("rendering/camera/depth_of_field/depth_of_field_bokeh_quality", RenderingServer.DOF_BLUR_QUALITY_MEDIUM)), false)


func open_folder() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(FOLDER))
	OS.shell_show_in_file_manager(ProjectSettings.globalize_path(_last_path if not _last_path.is_empty() else FOLDER), true)


# --- panel

func _build_panel() -> void:
	_panel = PanelContainer.new()
	_panel.theme = SwUiTheme.build_theme()
	_panel.add_theme_stylebox_override("panel", SwUiTheme.make_panel_style(SwUiTheme.AMBER_ACCENT, 0.82, 0, 0, 2))
	_panel.custom_minimum_size = Vector2(372.0, 0.0)
	_panel.anchor_left = 1.0
	_panel.anchor_right = 1.0
	_panel.anchor_top = 0.5
	_panel.anchor_bottom = 0.5
	_panel.offset_left = -24.0
	_panel.offset_right = -24.0
	_panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	add_child(_panel)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 7)
	_panel.add_child(box)
	box.add_child(_make_label("P H O T O   M O D E", 15, SwUiTheme.AMBER_SOFT))
	for r: Array in ROWS:
		var key: StringName = r[0]
		var line := HBoxContainer.new()
		line.add_theme_constant_override("separation", 8)
		box.add_child(line)
		var title: Label = _make_label(str(r[1]), 12, SwUiTheme.TEXT_SOFT)
		title.custom_minimum_size = Vector2(62.0, 0.0)
		line.add_child(title)
		var bar := HSlider.new()
		bar.min_value = float(r[2])
		bar.max_value = float(r[3])
		bar.step = 0.1 if key == &"tilt" else float(r[4]) # shoulder buttons turn it by a fraction per frame
		bar.value = float(r[5])
		bar.focus_mode = Control.FOCUS_NONE
		bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		line.add_child(bar)
		var shown: Label = _make_label("", 12, SwUiTheme.HOLO_WHITE)
		shown.custom_minimum_size = Vector2(96.0, 0.0)
		shown.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		line.add_child(shown)
		_sliders[key] = bar
		_names[key] = title
		_values[key] = shown
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	box.add_child(row)
	row.add_child(_make_button("TAKE PHOTO", true, take_photo))
	row.add_child(_make_button("RESET", false, _reset))
	row.add_child(_make_button("FOLDER", false, open_folder))
	row.add_child(_make_button("BACK", false, close))
	_hint = _make_label("", 11, SwUiTheme.TEXT_MUTED)
	box.add_child(_hint)
	_message = _make_label("", 14, SwUiTheme.HOLO_WHITE)
	add_child(_message)
	_message.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM, Control.PRESET_MODE_MINSIZE, 36)
	_message.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_message.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_message.add_theme_color_override("font_outline_color", Color(0.0, 0.0, 0.0, 0.8))
	_message.add_theme_constant_override("outline_size", 6)
	_message.modulate.a = 0.0


func _show_panel(on: bool) -> void:
	_panel_wanted = on
	_panel.visible = on


static func _make_label(text: String, font_size: int, colour: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", font_size)
	l.add_theme_color_override("font_color", colour)
	return l


static func _make_button(text: String, primary: bool, action: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = Control.FOCUS_NONE
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.add_theme_font_size_override("font_size", 11)
	SwUiTheme.style_button(b, false, primary)
	b.pressed.connect(action)
	return b


func _update_labels() -> void:
	var size: Vector2i = get_photo_size()
	var near_ship: bool = get_value(&"focus") < 1.0
	(_values[&"lens"] as Label).text = "%d mm" % roundi(_lens_mm())
	(_values[&"tilt"] as Label).text = "%+d deg" % roundi(get_value(&"tilt"))
	(_values[&"light"] as Label).text = "%+.1f" % get_value(&"light")
	(_values[&"blur"] as Label).text = "OFF" if get_value(&"blur") < 1.0 else "%d %%" % roundi(get_value(&"blur"))
	(_values[&"focus"] as Label).text = "SHIP" if near_ship else "%d m" % roundi(_focus_metres())
	(_values[&"size"] as Label).text = "%d x %d" % [size.x, size.y]
	for i in range(ROWS.size()):
		var c: Color = SwUiTheme.AMBER_SOFT if i == _row else SwUiTheme.TEXT_SOFT
		(_names[ROWS[i][0]] as Label).add_theme_color_override("font_color", c)
	if SquadronState.active_input_mode == "gamepad":
		_hint.text = "STICKS  move, look     LT RT  down, up\nLB RB  tilt     L3  fast     D-PAD  values\nA  photo     X  reset     Y  hide     B  back"
	else:
		_hint.text = "RIGHT MOUSE  look     WHEEL  lens\nW A S D  move     Q E  down, up     SHIFT  fast\nSPACE  photo     R  reset     H  hide     F9  back"


func _say(text: String) -> void:
	_message.text = text
	_message_t = 3.5
