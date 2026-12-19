extends SceneTree

# Normalizes 15 photorealistic planet globe images into clean 1024x1024 pure-black-bordered JPEGs
# under res://assets/planets/ and prints measured solid disc radii for sky shader calibration.
# Strictly 7-bit ASCII.

const BRAIN_DIR := "C:/Users/roese/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/1624bad6-6093-48a3-95bd-f34d4973df33"
const OUT_DIR := "res://assets/planets"
const TARGET_SIZE := 1024

func _initialize() -> void:
	var out_abs := ProjectSettings.globalize_path(OUT_DIR)
	DirAccess.make_dir_recursive_absolute(out_abs)

	# [id, source_path, is_ringed, zoom_crop_frac]
	var specs: Array = [
		["coruscant", BRAIN_DIR + "/coruscant_ecumenopolis_v3_1797667123850.jpg", false, 1.0],
		["endor", BRAIN_DIR + "/endor_forest_moon_1797667075682.jpg", false, 1.0],
		["tana", BRAIN_DIR + "/tana_gas_giant_1797667072878.jpg", false, 1.0],
		["scarif", BRAIN_DIR + "/scarif_planet_final_1797667210345.jpg", false, 1.0],
		["yavin_prime", BRAIN_DIR + "/yavin_prime_v2_1797667100352.jpg", false, 1.0],
		["hoth", BRAIN_DIR + "/hoth_planet_space_photo_1797667068288.jpg", false, 1.0],
		["geonosis", BRAIN_DIR + "/geonosis_planet_final_1797667138282.jpg", true, 1.0],
		["bespin", BRAIN_DIR + "/bespin_gas_giant_planet_1797667078518.jpg", false, 1.0],
		["tatooine", BRAIN_DIR + "/tatooine_planet_v2_1797667108864.jpg", false, 1.0],
		["sullust", BRAIN_DIR + "/sullust_planet_1797667086817.jpg", false, 1.0],
		["jade_moon", BRAIN_DIR + "/jade_moon_ringed_planet_v3_1797667171042.jpg", true, 0.82],
		["balmorra", BRAIN_DIR + "/balmorra_planet_vfx_1797667088751.jpg", false, 1.0],
		["corellia", BRAIN_DIR + "/corellia_planet_vfx_final_1797667213856.jpg", false, 1.0],
		["naboo", ProjectSettings.globalize_path("res://assets/maps/naboo.jpg"), false, 1.0],
		["kamino", ProjectSettings.globalize_path("res://assets/maps/kamino.jpg"), false, 1.0],
	]

	var ok_count := 0
	for sp in specs:
		var pid: String = str(sp[0])
		var src_path: String = str(sp[1])
		var ringed: bool = bool(sp[2])
		var zoom_frac: float = float(sp[3])

		var img := Image.new()
		var err := img.load(src_path)
		if err != OK or img.is_empty():
			push_error("FAILED to load: " + src_path)
			continue

		img.convert(Image.FORMAT_RGBA8)
		var iw := img.get_width()
		var ih := img.get_height()
		var side := int(floorf(float(mini(iw, ih)) * zoom_frac))
		var x0 := int((iw - side) / 2)
		var y0 := int((ih - side) / 2)
		var sq := img.get_region(Rect2i(x0, y0, side, side))
		sq.resize(TARGET_SIZE, TARGET_SIZE, Image.INTERPOLATE_LANCZOS)

		var clean_start: float = 0.94 if ringed else 0.86
		var fade_start: float = 0.965 if ringed else 0.945
		var fade_end: float = 0.992
		var half: float = float(TARGET_SIZE) * 0.5

		# Apply smooth outer-ring black cleanup to eliminate stray edge pixels / AI stars
		for py in range(TARGET_SIZE):
			var dy := (float(py) + 0.5 - half) / half
			for px in range(TARGET_SIZE):
				var dx := (float(px) + 0.5 - half) / half
				var r_norm := sqrt(dx * dx + dy * dy)
				if r_norm >= clean_start:
					var c := sq.get_pixel(px, py)
					var luma := c.r * 0.299 + c.g * 0.587 + c.b * 0.114
					var bg_att := 1.0
					if luma < 0.08:
						var t_l := clampf((luma - 0.015) / 0.065, 0.0, 1.0)
						var t_r := clampf((r_norm - clean_start) / 0.04, 0.0, 1.0)
						bg_att = lerpf(1.0, t_l * t_l, t_r)
					var edge_att := 1.0
					if r_norm > fade_start:
						var t_e := clampf((r_norm - fade_start) / maxf(0.001, fade_end - fade_start), 0.0, 1.0)
						edge_att = 1.0 - t_e * t_e * (3.0 - 2.0 * t_e)
					var k := bg_att * edge_att
					if k < 0.999:
						sq.set_pixel(px, py, Color(c.r * k, c.g * k, c.b * k, 1.0))

		# Measure sunlit left-edge/top/bottom solid disc radius (in r_norm / 0.97 space)
		var r_top := _scan_radius(sq, 0.0, -1.0)
		var r_bot := _scan_radius(sq, 0.0, 1.0)
		var r_left := _scan_radius(sq, -1.0, 0.0)
		var disc_r := r_top
		if ringed:
			disc_r = minf(r_top, r_bot) * 0.96
		else:
			disc_r = (r_top + r_bot + r_left) / 3.0
		var r_right_max := _scan_radius(sq, 1.0, 0.0)

		var dst_path := out_abs.path_join(pid + "_globe.jpg")
		var serr := sq.save_jpg(dst_path, 0.94)
		if serr != OK:
			push_error("FAILED to save: " + dst_path)
			continue
		ok_count += 1
		print("PLANET_OK id=%s ringed=%s top=%.3f bot=%.3f left=%.3f right=%.3f disc_r=%.3f (norm097=%.3f)" % [
			pid, str(ringed), r_top, r_bot, r_left, r_right_max, disc_r, disc_r / 0.97
		])

	print("PLANET_NORMALIZE_DONE: %d/%d" % [ok_count, specs.size()])
	quit(0 if ok_count == specs.size() else 1)

func _scan_radius(img: Image, dx: float, dy: float) -> float:
	var half := float(TARGET_SIZE) * 0.5
	for i in range(int(half) - 4, 20, -1):
		var px := clampi(int(half + dx * float(i)), 0, TARGET_SIZE - 1)
		var py := clampi(int(half + dy * float(i)), 0, TARGET_SIZE - 1)
		var c := img.get_pixel(px, py)
		var luma := c.r * 0.299 + c.g * 0.587 + c.b * 0.114
		if luma > 0.14:
			return float(i) / half
	return 0.72
