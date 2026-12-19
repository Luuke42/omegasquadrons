extends SceneTree

# Generates seamless 2048x2048 Triple-A PBR texture sets (albedo, normal, roughness, emissive)
# for deathstar_hull, imperial_hull, and bespin_arch, plus seamless 1024x1024 universal
# micro_metal and micro_terrain detail maps.
# Strictly 7-bit ASCII.

const OUT_DIR := "res://assets/textures"
const PBR_SZ := 2048
const MICRO_SZ := 1024

func _parse_args() -> Dictionary:
	var out: Dictionary = {}
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--ds="):
			out["ds"] = a.substr(5)
		elif a.begins_with("--imp="):
			out["imp"] = a.substr(6)
		elif a.begins_with("--bespin="):
			out["bespin"] = a.substr(9)
		elif a == "--skip-micro":
			out["skip_micro"] = true
		elif a == "--only-micro":
			out["only_micro"] = true
	return out

func _make_seamless_rgb8(src: PackedByteArray, w: int, h: int, band: int) -> PackedByteArray:
	var half_w := w / 2
	var half_h := h / 2
	var tmp := PackedByteArray()
	tmp.resize(w * h * 3)

	# Pass 1: X-axis toroidal seam elimination (guaranteed continuous across x=0 / x=w-1 for every y)
	for x in range(w):
		var d := absf(float(x) - float(half_w))
		var t := clampf(d / float(band), 0.0, 1.0)
		var wx := 0.5 + 0.5 * cos(t * PI)
		var sx := (x + half_w) % w
		for y in range(h):
			var i0 := (y * w + x) * 3
			var i1 := (y * w + sx) * 3
			tmp[i0] = int(roundf(lerpf(float(src[i1]), float(src[i0]), wx)))
			tmp[i0 + 1] = int(roundf(lerpf(float(src[i1 + 1]), float(src[i0 + 1]), wx)))
			tmp[i0 + 2] = int(roundf(lerpf(float(src[i1 + 2]), float(src[i0 + 2]), wx)))

	# Pass 2: Y-axis toroidal seam elimination (preserves X-seamlessness because wy depends only on y)
	var out := PackedByteArray()
	out.resize(w * h * 3)
	for y in range(h):
		var d := absf(float(y) - float(half_h))
		var t := clampf(d / float(band), 0.0, 1.0)
		var wy := 0.5 + 0.5 * cos(t * PI)
		var sy := (y + half_h) % h
		var row0 := y * w * 3
		var row1 := sy * w * 3
		for x in range(w):
			var i0 := row0 + x * 3
			var i1 := row1 + x * 3
			out[i0] = int(roundf(lerpf(float(tmp[i1]), float(tmp[i0]), wy)))
			out[i0 + 1] = int(roundf(lerpf(float(tmp[i1 + 1]), float(tmp[i0 + 1]), wy)))
			out[i0 + 2] = int(roundf(lerpf(float(tmp[i1 + 2]), float(tmp[i0 + 2]), wy)))
	return out

func _sharpen_rgb8(src: PackedByteArray, w: int, h: int, amount: float) -> PackedByteArray:
	var out := PackedByteArray()
	out.resize(w * h * 3)
	for y in range(h):
		var ym := (y - 1 + h) % h
		var yp := (y + 1) % h
		var r0 := ym * w
		var r1 := y * w
		var r2 := yp * w
		for x in range(w):
			var xm := (x - 1 + w) % w
			var xp := (x + 1) % w
			var idx := (r1 + x) * 3
			var i_l := (r1 + xm) * 3
			var i_r := (r1 + xp) * 3
			var i_u := (r0 + x) * 3
			var i_d := (r2 + x) * 3
			for c in range(3):
				var v := float(src[idx + c])
				var blur := (v * 2.0 + float(src[i_l + c]) + float(src[i_r + c]) + float(src[i_u + c]) + float(src[i_d + c])) / 6.0
				var sv := clampf(v + (v - blur) * amount, 0.0, 255.0)
				out[idx + c] = int(roundf(sv))
	return out

func _compute_luma(rgb: PackedByteArray, w: int, h: int) -> PackedFloat32Array:
	var luma := PackedFloat32Array()
	var n := w * h
	luma.resize(n)
	for i in range(n):
		var k := i * 3
		luma[i] = (float(rgb[k]) * 0.299 + float(rgb[k + 1]) * 0.587 + float(rgb[k + 2]) * 0.114) / 255.0
	return luma

func _bake_normal_from_height(hf: PackedFloat32Array, w: int, h: int, strength: float, use_multiscale: bool) -> PackedByteArray:
	var out := PackedByteArray()
	out.resize(w * h * 3)
	for y in range(h):
		var ym1 := (y - 1 + h) % h
		var yp1 := (y + 1) % h
		var ym3 := (y - 3 + h) % h
		var yp3 := (y + 3) % h
		var row := y * w
		var row_m1 := ym1 * w
		var row_p1 := yp1 * w
		var row_m3 := ym3 * w
		var row_p3 := yp3 * w
		for x in range(w):
			var xm1 := (x - 1 + w) % w
			var xp1 := (x + 1) % w
			var gx := (hf[row_m1 + xp1] + 2.0 * hf[row + xp1] + hf[row_p1 + xp1]) - (hf[row_m1 + xm1] + 2.0 * hf[row + xm1] + hf[row_p1 + xm1])
			var gy := (hf[row_p1 + xm1] + 2.0 * hf[row_p1 + x] + hf[row_p1 + xp1]) - (hf[row_m1 + xm1] + 2.0 * hf[row_m1 + x] + hf[row_m1 + xp1])
			if use_multiscale:
				var xm3 := (x - 3 + w) % w
				var xp3 := (x + 3) % w
				var gx3 := (hf[row_m3 + xp3] + 2.0 * hf[row + xp3] + hf[row_p3 + xp3]) - (hf[row_m3 + xm3] + 2.0 * hf[row + xm3] + hf[row_p3 + xm3])
				var gy3 := (hf[row_p3 + xm3] + 2.0 * hf[row_p3 + x] + hf[row_p3 + xp3]) - (hf[row_m3 + xm3] + 2.0 * hf[row_m3 + x] + hf[row_m3 + xp3])
				gx = gx * 0.65 + gx3 * 0.35
				gy = gy * 0.65 + gy3 * 0.35
			# Godot OpenGL tangent-space: +X right, +Y up (flip image-space downward gy).
			var nx := -gx * strength
			var ny := gy * strength
			var nz := 1.0
			var inv_l := 1.0 / sqrt(nx * nx + ny * ny + nz * nz)
			var idx := (row + x) * 3
			out[idx] = int(roundf(clampf((nx * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
			out[idx + 1] = int(roundf(clampf((ny * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
			out[idx + 2] = int(roundf(clampf((nz * inv_l * 0.5 + 0.5) * 255.0, 0.0, 255.0)))
	return out

func _bake_roughness(luma: PackedFloat32Array, w: int, h: int, is_arch: bool) -> PackedByteArray:
	var out := PackedByteArray()
	out.resize(w * h * 3)
	for y in range(h):
		var ym := (y - 1 + h) % h
		var yp := (y + 1) % h
		var row := y * w
		for x in range(w):
			var xm := (x - 1 + w) % w
			var xp := (x + 1) % w
			var lv := luma[row + x]
			var gx := absf(luma[row + xp] - luma[row + xm])
			var gy := absf(luma[yp * w + x] - luma[ym * w + x])
			var edge := clampf((gx + gy) * 3.8, 0.0, 1.0)
			var rv: float
			if is_arch:
				rv = clampf(0.46 - (lv - 0.55) * 0.42 + edge * 0.40, 0.24, 0.86)
			else:
				rv = clampf(0.48 - (lv - 0.42) * 0.46 + edge * 0.44, 0.26, 0.88)
			var bv := int(roundf(rv * 255.0))
			var idx := (row + x) * 3
			out[idx] = bv
			out[idx + 1] = bv
			out[idx + 2] = bv
	return out

func _bake_emissive(rgb: PackedByteArray, luma: PackedFloat32Array, w: int, h: int, is_bespin: bool) -> PackedByteArray:
	var out := PackedByteArray()
	out.resize(w * h * 3)
	for y in range(h):
		var ym := (y - 4 + h) % h
		var yp := (y + 4) % h
		var row := y * w
		for x in range(w):
			var xm := (x - 4 + w) % w
			var xp := (x + 4) % w
			var idx := (row + x) * 3
			var lv := luma[row + x]
			var avg := 0.25 * (luma[ym * w + x] + luma[yp * w + x] + luma[row + xm] + luma[row + xp])
			var contrast := lv - avg
			var rf := float(rgb[idx]) / 255.0
			var gf := float(rgb[idx + 1]) / 255.0
			var bf := float(rgb[idx + 2]) / 255.0
			var emit_w := 0.0
			if is_bespin:
				if rf > 0.82 and gf > 0.70 and (rf - bf) > 0.10 and contrast > 0.08:
					emit_w = clampf((rf - 0.80) / 0.18, 0.0, 1.0)
				elif lv > 0.90 and contrast > 0.16:
					emit_w = clampf((lv - 0.88) / 0.12, 0.0, 1.0)
			else:
				if lv > 0.84 and contrast > 0.12:
					emit_w = clampf((lv - 0.84) / 0.14, 0.0, 1.0)
			if emit_w > 0.001:
				var gain := emit_w * emit_w
				out[idx] = int(roundf(clampf(rf * gain * 255.0, 0.0, 255.0)))
				out[idx + 1] = int(roundf(clampf(gf * gain * 255.0, 0.0, 255.0)))
				out[idx + 2] = int(roundf(clampf(bf * gain * 255.0, 0.0, 255.0)))
			else:
				out[idx] = 0
				out[idx + 1] = 0
				out[idx + 2] = 0
	return out

func _process_ai_set(prefix: String, src_path: String, abs_out: String, is_bespin: bool) -> bool:
	var img := Image.new()
	if img.load(src_path) != OK or img.is_empty():
		push_error("Failed to load source texture: " + src_path)
		return false
	if img.is_compressed():
		img.decompress()
	img.convert(Image.FORMAT_RGB8)
	img.resize(PBR_SZ, PBR_SZ, Image.INTERPOLATE_LANCZOS)

	var seamless := _make_seamless_rgb8(img.get_data(), PBR_SZ, PBR_SZ, 24)
	var sharp := _sharpen_rgb8(seamless, PBR_SZ, PBR_SZ, 0.30)
	var luma := _compute_luma(sharp, PBR_SZ, PBR_SZ)
	var norm := _bake_normal_from_height(luma, PBR_SZ, PBR_SZ, 3.2, true)
	var rough := _bake_roughness(luma, PBR_SZ, PBR_SZ, is_bespin)
	var emis := _bake_emissive(sharp, luma, PBR_SZ, PBR_SZ, is_bespin)

	var i_alb := Image.create_from_data(PBR_SZ, PBR_SZ, false, Image.FORMAT_RGB8, sharp)
	var i_nrm := Image.create_from_data(PBR_SZ, PBR_SZ, false, Image.FORMAT_RGB8, norm)
	var i_rgh := Image.create_from_data(PBR_SZ, PBR_SZ, false, Image.FORMAT_RGB8, rough)
	var i_emi := Image.create_from_data(PBR_SZ, PBR_SZ, false, Image.FORMAT_RGB8, emis)

	i_alb.save_jpg(abs_out.path_join(prefix + "_albedo.jpg"), 0.94)
	i_nrm.save_jpg(abs_out.path_join(prefix + "_normal.jpg"), 0.95)
	i_rgh.save_jpg(abs_out.path_join(prefix + "_roughness.jpg"), 0.92)
	i_emi.save_jpg(abs_out.path_join(prefix + "_emissive.jpg"), 0.92)
	print("BAKED_AAA_SET: ", prefix, " (2048x2048 x4)")
	return true

func _hash2(ix: int, iy: int, seed_v: int) -> float:
	var n: int = (ix * 374761393 + iy * 668265263 + seed_v * 1442695041) & 0x7fffffff
	n = ((n ^ (n >> 13)) * 1274126177) & 0x7fffffff
	n = n ^ (n >> 16)
	return float(n & 0xffff) / 65535.0

func _periodic_noise(u: float, v: float, period: int, seed_v: int) -> float:
	var fx := u * float(period)
	var fy := v * float(period)
	var ix := int(floorf(fx))
	var iy := int(floorf(fy))
	var tx := fx - float(ix)
	var ty := fy - float(iy)
	tx = tx * tx * (3.0 - 2.0 * tx)
	ty = ty * ty * (3.0 - 2.0 * ty)
	var x0 := ((ix % period) + period) % period
	var x1 := (x0 + 1) % period
	var y0 := ((iy % period) + period) % period
	var y1 := (y0 + 1) % period
	var n00 := _hash2(x0, y0, seed_v)
	var n10 := _hash2(x1, y0, seed_v)
	var n01 := _hash2(x0, y1, seed_v)
	var n11 := _hash2(x1, y1, seed_v)
	return lerpf(lerpf(n00, n10, tx), lerpf(n01, n11, tx), ty)

func _bake_micro_metal(abs_out: String) -> void:
	var hf := PackedFloat32Array()
	hf.resize(MICRO_SZ * MICRO_SZ)
	var alb := PackedByteArray()
	alb.resize(MICRO_SZ * MICRO_SZ * 3)

	for y in range(MICRO_SZ):
		var v := float(y) / float(MICRO_SZ)
		var row := y * MICRO_SZ
		for x in range(MICRO_SZ):
			var u := float(x) / float(MICRO_SZ)
			# Ultra-fine isotropic satin aerospace aluminum micro-grain (no stripes, no box seams)
			var n0 := _periodic_noise(u, v, 64, 19) * 0.40
			var n1 := _periodic_noise(u, v, 128, 47) * 0.30
			var n2 := _periodic_noise(u, v, 256, 89) * 0.20
			var fine := _hash2(x, y, 131) * 0.10
			var h_val := clampf(n0 + n1 + n2 + fine, 0.0, 1.0)
			hf[row + x] = h_val
			var a_val := clampf(0.985 + (h_val - 0.5) * 0.03, 0.97, 1.0)
			var bv := int(roundf(a_val * 255.0))
			var idx := (row + x) * 3
			alb[idx] = bv
			alb[idx + 1] = bv
			alb[idx + 2] = bv

	var norm := _bake_normal_from_height(hf, MICRO_SZ, MICRO_SZ, 0.28, false)
	Image.create_from_data(MICRO_SZ, MICRO_SZ, false, Image.FORMAT_RGB8, alb).save_jpg(abs_out.path_join("micro_metal_albedo.jpg"), 0.92)
	Image.create_from_data(MICRO_SZ, MICRO_SZ, false, Image.FORMAT_RGB8, norm).save_jpg(abs_out.path_join("micro_metal_normal.jpg"), 0.94)
	print("BAKED_MICRO_SET: micro_metal (1024x1024 x2, satin isotropic)")

func _bake_micro_terrain(abs_out: String) -> void:
	var hf := PackedFloat32Array()
	hf.resize(MICRO_SZ * MICRO_SZ)
	var alb := PackedByteArray()
	alb.resize(MICRO_SZ * MICRO_SZ * 3)
	for y in range(MICRO_SZ):
		var v := float(y) / float(MICRO_SZ)
		var row := y * MICRO_SZ
		for x in range(MICRO_SZ):
			var u := float(x) / float(MICRO_SZ)
			var n0 := _periodic_noise(u, v, 8, 11) * 0.36
			var n1 := _periodic_noise(u, v, 16, 29) * 0.28
			var n2 := _periodic_noise(u, v, 32, 53) * 0.20
			var n3 := _periodic_noise(u, v, 64, 83) * 0.12
			var grit := _hash2(x, y, 193) * 0.14
			var h_val := clampf(n0 + n1 + n2 + n3 + grit - 0.05, 0.0, 1.0)
			hf[row + x] = h_val
			# Keep albedo strictly bright [0.91..1.00] so snow and bright sand never darken
			var a_val := clampf(0.958 + (h_val - 0.5) * 0.09, 0.91, 1.0)
			var bv := int(roundf(a_val * 255.0))
			var idx := (row + x) * 3
			alb[idx] = bv
			alb[idx + 1] = bv
			alb[idx + 2] = bv

	var norm := _bake_normal_from_height(hf, MICRO_SZ, MICRO_SZ, 2.05, false)
	Image.create_from_data(MICRO_SZ, MICRO_SZ, false, Image.FORMAT_RGB8, alb).save_jpg(abs_out.path_join("micro_terrain_albedo.jpg"), 0.92)
	Image.create_from_data(MICRO_SZ, MICRO_SZ, false, Image.FORMAT_RGB8, norm).save_jpg(abs_out.path_join("micro_terrain_normal.jpg"), 0.94)
	print("BAKED_MICRO_SET: micro_terrain (1024x1024 x2)")

func _initialize() -> void:
	var args := _parse_args()
	var abs_out := ProjectSettings.globalize_path(OUT_DIR)
	DirAccess.make_dir_recursive_absolute(abs_out)

	var ok := true
	if args.has("only_micro"):
		_bake_micro_metal(abs_out)
	else:
		if args.has("ds"):
			ok = _process_ai_set("deathstar_hull", str(args["ds"]), abs_out, false) and ok
		if args.has("imp"):
			ok = _process_ai_set("imperial_hull", str(args["imp"]), abs_out, false) and ok
		if args.has("bespin"):
			ok = _process_ai_set("bespin_arch", str(args["bespin"]), abs_out, true) and ok
		if not args.has("skip_micro"):
			_bake_micro_metal(abs_out)
			_bake_micro_terrain(abs_out)
	print("PROCESS_AAA_PBR_DONE: ok=", ok)
	quit(0 if ok else 1)
