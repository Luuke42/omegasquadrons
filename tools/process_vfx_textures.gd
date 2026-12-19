extends SceneTree

# Processes 4 AI cloud/sandstorm VFX images into clean alpha-matted PNG sprites
# and a seamlessly tileable 1024x1024 top-down cloud sea JPG under res://assets/vfx/.
# Strictly 7-bit ASCII.

func _smoothstep(edge0: float, edge1: float, x: float) -> float:
	var t: float = clampf((x - edge0) / maxf(0.00001, edge1 - edge0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)

func _load_img(path: String) -> Image:
	var img := Image.new()
	var err: Error = img.load(path)
	if err != OK or img.is_empty():
		push_error("Failed to load image: " + path)
		return null
	return img

func _process_sprite(in_path: String, out_path: String, rx_scale: float, ry_scale: float) -> bool:
	var src := _load_img(in_path)
	if src == null:
		return false
	src.convert(Image.FORMAT_RGBA8)
	src.resize(512, 512, Image.INTERPOLATE_LANCZOS)
	var dst := Image.create(512, 512, false, Image.FORMAT_RGBA8)
	for y in range(512):
		var fy: float = (float(y) / 511.0) * 2.0 - 1.0
		for x in range(512):
			var fx: float = (float(x) / 511.0) * 2.0 - 1.0
			var c: Color = src.get_pixel(x, y)
			var edge: float = clampf(1.0 - maxf(absf(fx), absf(fy)), 0.0, 1.0)
			var box_f: float = _smoothstep(0.02, 0.20, edge)
			var dist_e: float = sqrt(fx * fx * rx_scale + fy * fy * ry_scale)
			var rad_f: float = 1.0 - _smoothstep(0.72, 0.99, dist_e)
			var lum: float = maxf(c.r, maxf(c.g, c.b))
			var a: float = _smoothstep(0.05, 0.34, lum) * box_f * rad_f
			var shade: float = clampf(0.28 + lum * 0.72 - fy * 0.14, 0.0, 1.0)
			var rim: float = clampf((1.0 - a) * _smoothstep(0.04, 0.25, lum), 0.0, 1.0)
			dst.set_pixel(x, y, Color(shade, lum, rim, a))
	var err: Error = dst.save_png(out_path)
	if err != OK:
		push_error("Failed to save PNG: " + out_path)
		return false
	print("SPRITE_OK: ", out_path)
	return true

func _make_tileable_xy(img: Image, fade_px: int) -> Image:
	var w: int = img.get_width()
	var h: int = img.get_height()
	# Step 1: seamless wrap along X via 160px cosine crossfade on a half-shifted copy
	var tmp := Image.create(w, h, false, Image.FORMAT_RGB8)
	var half_x: int = w / 2
	for y in range(h):
		for x in range(w):
			var sx: int = (x + half_x) % w
			var c_a: Color = img.get_pixel(x, y)
			var c_b: Color = img.get_pixel(sx, y)
			var dist_edge: int = mini(x, w - 1 - x)
			if dist_edge < fade_px:
				var u: float = float(dist_edge) / float(fade_px)
				var t: float = 0.5 - 0.5 * cos(u * PI)
				tmp.set_pixel(x, y, c_b.lerp(c_a, t))
			else:
				tmp.set_pixel(x, y, c_a)
	# Step 2: seamless wrap along Y via 160px cosine crossfade on a half-shifted copy
	var out_img := Image.create(w, h, false, Image.FORMAT_RGB8)
	var half_y: int = h / 2
	for y in range(h):
		var sy: int = (y + half_y) % h
		var dist_edge: int = mini(y, h - 1 - y)
		var use_blend: bool = dist_edge < fade_px
		var t: float = 1.0
		if use_blend:
			var u: float = float(dist_edge) / float(fade_px)
			t = 0.5 - 0.5 * cos(u * PI)
		for x in range(w):
			var c_a: Color = tmp.get_pixel(x, y)
			if use_blend:
				var c_b: Color = tmp.get_pixel(x, sy)
				out_img.set_pixel(x, y, c_b.lerp(c_a, t))
			else:
				out_img.set_pixel(x, y, c_a)
	return out_img

func _process_cloud_sea(in_path: String, out_path: String) -> bool:
	var src := _load_img(in_path)
	if src == null:
		return false
	src.convert(Image.FORMAT_RGB8)
	src.resize(1024, 1024, Image.INTERPOLATE_LANCZOS)
	var tiled := _make_tileable_xy(src, 160)
	var err: Error = tiled.save_jpg(out_path, 0.92)
	if err != OK:
		push_error("Failed to save JPG: " + out_path)
		return false
	print("SEA_OK: ", out_path)
	return true

func _initialize() -> void:
	var in_a: String = ""
	var in_b: String = ""
	var in_w: String = ""
	var in_sea: String = ""
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--in_a="):
			in_a = arg.substr(7)
		elif arg.begins_with("--in_b="):
			in_b = arg.substr(7)
		elif arg.begins_with("--in_w="):
			in_w = arg.substr(7)
		elif arg.begins_with("--in_sea="):
			in_sea = arg.substr(9)

	var out_dir: String = ProjectSettings.globalize_path("res://assets/vfx")
	DirAccess.make_dir_recursive_absolute(out_dir)

	var ok_cnt: int = 0
	if _process_sprite(in_a, out_dir.path_join("cloud_cumulus_a.png"), 1.0, 1.0):
		ok_cnt += 1
	if _process_sprite(in_b, out_dir.path_join("cloud_cumulus_b.png"), 1.0, 1.0):
		ok_cnt += 1
	if _process_sprite(in_w, out_dir.path_join("cloud_wisp_bank.png"), 0.85, 1.15):
		ok_cnt += 1
	if _process_cloud_sea(in_sea, out_dir.path_join("cloud_sea_topdown.jpg")):
		ok_cnt += 1

	print("VFX_PROCESS_DONE: %d/4" % ok_cnt)
	quit(0 if ok_cnt == 4 else 1)
