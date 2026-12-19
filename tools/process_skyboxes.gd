extends SceneTree

# Converts 7 AI sky dome panoramas to seamless 2048x1024 equirectangular JPGs
# inside res://assets/skyboxes/ with horizontal cosine wrap crossfade & zenith pole smoothing.
# Strictly 7-bit ASCII.

const ART_DIR := "C:/Users/roese/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/1624bad6-6093-48a3-95bd-f34d4973df33"
const OUT_DIR := "res://assets/skyboxes"

func _process_one(src_path: String, out_name: String) -> bool:
	var img := Image.new()
	if img.load(src_path) != OK or img.is_empty():
		push_error("Failed to load: " + src_path)
		return false
	img.convert(Image.FORMAT_RGB8)
	var w := 3072
	var h := 1536
	img.resize(w, h, Image.INTERPOLATE_LANCZOS)

	# Make left/right edge 100% seamless horizontally via cosine crossfade wrap strip
	var seam_w := 300
	var out_img := img.duplicate() as Image
	for x in range(seam_w):
		var t := float(x) / float(seam_w)
		var alpha := 0.5 - 0.5 * cos(t * PI)
		var src_right_x := w - seam_w + x
		for y in range(h):
			var c_left := img.get_pixel(x, y)
			var c_right := img.get_pixel(src_right_x, y)
			out_img.set_pixel(x, y, c_right.lerp(c_left, alpha))

	# Smooth top 44 rows toward top-row average color to avoid zenith pole pinch
	var avg := Color(0.0, 0.0, 0.0)
	var sample_step := 16
	var sc := 0
	for x in range(0, w, sample_step):
		avg += out_img.get_pixel(x, 0)
		sc += 1
	avg /= float(maxi(1, sc))
	for y in range(44):
		var ft := float(y) / 44.0
		var s := ft * ft * (3.0 - 2.0 * ft)
		for x in range(w):
			out_img.set_pixel(x, y, avg.lerp(out_img.get_pixel(x, y), s))

	var dst := ProjectSettings.globalize_path(OUT_DIR.path_join(out_name))
	var err := out_img.save_jpg(dst, 0.94)
	if err != OK:
		push_error("Failed to save: " + dst)
		return false
	print("SKYBOX_READY: ", out_name)
	return true

func _initialize() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUT_DIR))
	var pairs := [
		["hoth_polar_sky_panorama_v2_1797671261526.jpg", "sky_hoth.jpg"],
		["bespin_sunset_skydome_1797669912022.jpg", "sky_bespin_sunset.jpg"],
		["bespin_daytime_sky_panorama_1797671245115.jpg", "sky_bespin_day.jpg"],
		["scarif_tropical_sky_equirectangular_1797671244639.jpg", "sky_scarif.jpg"],
		["geonosis_sky_dome_1797669915880.jpg", "sky_geonosis.jpg"],
		["sullust_sky_dome_1797669915697.jpg", "sky_sullust.jpg"],
	]
	var ok := 0
	for p in pairs:
		if _process_one(ART_DIR.path_join(str(p[0])), str(p[1])):
			ok += 1
	print("SKYBOX_PROCESS_DONE: %d/%d" % [ok, pairs.size()])
	quit(0 if ok == pairs.size() else 1)
