extends RefCounted

# Standalone vector HUD & Touch Pictogram renderer for Omega Squadrons.
# Intentionally omits class_name and is loaded directly via preload("res://scripts/ui/sw_hud_icons.gd")
# so live OTA .pck hot-reloads on older base APKs (<= v0.17.6) ALWAYS resolve crisp pictograms
# immediately without depending on stale ResourceCache entries or global_script_class_cache.cfg.
# Strictly 7-bit ASCII.

const ALERT_RED := Color(1.0, 0.25, 0.22, 1.0)


static func _draw_icon_geometry(
	c: CanvasItem,
	kind: String,
	center: Vector2,
	r: float,
	col: Color,
	state: int,
	lw: float,
	is_shadow: bool
) -> void:
	var accent_red: Color = col if is_shadow else Color(ALERT_RED.r, ALERT_RED.g, ALERT_RED.b, col.a)
	match kind:
		"cam_far":
			# Wide rear chase brackets + compact delta starfighter silhouette
			c.draw_arc(center, r * 0.98, PI * 0.72, PI * 1.28, 12, col, lw * 0.96, true)
			c.draw_arc(center, r * 0.98, -PI * 0.28, PI * 0.28, 12, col, lw * 0.96, true)
			var sf_poly := PackedVector2Array([
				center + Vector2(0.0, -r * 0.58),
				center + Vector2(r * 0.54, r * 0.44),
				center + Vector2(0.0, r * 0.20),
				center + Vector2(-r * 0.54, r * 0.44),
			])
			c.draw_colored_polygon(sf_poly, col)
		"cam_near":
			# Tight corner brackets + larger delta starfighter
			var bk: float = r * 0.92
			var bl: float = r * 0.36
			c.draw_polyline(PackedVector2Array([center + Vector2(-bk, -bk + bl), center + Vector2(-bk, -bk), center + Vector2(-bk + bl, -bk)]), col, lw, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(bk - bl, -bk), center + Vector2(bk, -bk), center + Vector2(bk, -bk + bl)]), col, lw, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-bk, bk - bl), center + Vector2(-bk, bk), center + Vector2(-bk + bl, bk)]), col, lw, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(bk - bl, bk), center + Vector2(bk, bk), center + Vector2(bk, bk - bl)]), col, lw, true)
			var sf2 := PackedVector2Array([
				center + Vector2(0.0, -r * 0.68),
				center + Vector2(r * 0.62, r * 0.54),
				center + Vector2(0.0, r * 0.26),
				center + Vector2(-r * 0.62, r * 0.54),
			])
			c.draw_colored_polygon(sf2, col)
		"cam_cockpit":
			# Curved cockpit canopy visor arch + struts + boresight dot
			c.draw_arc(center + Vector2(0.0, r * 0.32), r * 0.88, PI * 1.12, PI * 1.88, 18, col, lw * 1.05, true)
			c.draw_line(center + Vector2(-r * 0.82, r * 0.16), center + Vector2(-r * 0.54, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(r * 0.82, r * 0.16), center + Vector2(r * 0.54, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(-r * 0.58, r * 0.60), center + Vector2(r * 0.58, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(-r * 0.28, -r * 0.50), center + Vector2(-r * 0.48, r * 0.56), col, lw * 0.78, true)
			c.draw_line(center + Vector2(r * 0.28, -r * 0.50), center + Vector2(r * 0.48, r * 0.56), col, lw * 0.78, true)
			c.draw_circle(center + Vector2(0.0, r * 0.04), maxf(1.5, r * 0.17), col)
		"pause":
			var bw: float = maxf(2.8, r * 0.35)
			var bh: float = r * 1.40
			var gx: float = r * 0.26
			c.draw_rect(Rect2(center.x - gx - bw, center.y - bh * 0.5, bw, bh), col, true)
			c.draw_rect(Rect2(center.x + gx, center.y - bh * 0.5, bw, bh), col, true)
		"map":
			# Planet globe + meridian cross + tilted orbital ring
			var pr: float = r * 0.62
			c.draw_arc(center, pr, 0.0, TAU, 24, col, lw, true)
			c.draw_line(center + Vector2(0.0, -pr), center + Vector2(0.0, pr), Color(col.r, col.g, col.b, col.a * 0.68), lw * 0.76, true)
			c.draw_line(center + Vector2(-pr, 0.0), center + Vector2(pr, 0.0), Color(col.r, col.g, col.b, col.a * 0.68), lw * 0.76, true)
			var ring_pts := PackedVector2Array()
			for i in range(25):
				var a: float = (float(i) / 24.0) * TAU
				var lx: float = cos(a) * r * 1.06
				var ly: float = sin(a) * r * 0.36
				ring_pts.append(center + Vector2(lx * 0.90 - ly * 0.44, lx * 0.44 + ly * 0.90))
			c.draw_polyline(ring_pts, col, lw * 0.96, true)
		"hangar":
			# Trapezoidal hangar bay portal + docked chevron ship inside
			var portal := PackedVector2Array([
				center + Vector2(-r * 0.92, r * 0.62),
				center + Vector2(-r * 0.92, -r * 0.20),
				center + Vector2(-r * 0.56, -r * 0.66),
				center + Vector2(r * 0.56, -r * 0.66),
				center + Vector2(r * 0.92, -r * 0.20),
				center + Vector2(r * 0.92, r * 0.62),
			])
			c.draw_polyline(portal, col, lw, true)
			c.draw_line(center + Vector2(-r * 0.92, r * 0.62), center + Vector2(r * 0.92, r * 0.62), col, lw * 0.85, true)
			var ship_d := PackedVector2Array([
				center + Vector2(0.0, -r * 0.26),
				center + Vector2(r * 0.44, r * 0.34),
				center + Vector2(0.0, r * 0.14),
				center + Vector2(-r * 0.44, r * 0.34),
			])
			c.draw_colored_polygon(ship_d, col)
		"fire":
			c.draw_arc(center, r * 0.66, 0.0, TAU, 24, col, lw, true)
			c.draw_line(center + Vector2(-r * 1.04, 0.0), center + Vector2(-r * 0.36, 0.0), col, lw, true)
			c.draw_line(center + Vector2(r * 0.36, 0.0), center + Vector2(r * 1.04, 0.0), col, lw, true)
			c.draw_line(center + Vector2(0.0, -r * 1.04), center + Vector2(0.0, -r * 0.36), col, lw, true)
			c.draw_line(center + Vector2(0.0, r * 0.36), center + Vector2(0.0, r * 1.04), col, lw, true)
			c.draw_circle(center, maxf(1.8, r * 0.22), col)
		"overheat":
			var tri := PackedVector2Array([
				center + Vector2(0.0, -r * 0.86),
				center + Vector2(r * 0.88, r * 0.72),
				center + Vector2(-r * 0.88, r * 0.72),
				center + Vector2(0.0, -r * 0.86),
			])
			c.draw_polyline(tri, col, lw, true)
			c.draw_line(center + Vector2(0.0, -r * 0.24), center + Vector2(0.0, r * 0.26), col, lw * 1.15, true)
			c.draw_circle(center + Vector2(0.0, r * 0.48), maxf(1.4, r * 0.14), col)
		"torp":
			var body := PackedVector2Array([
				center + Vector2(0.0, -r * 0.90),
				center + Vector2(r * 0.44, -r * 0.22),
				center + Vector2(r * 0.40, r * 0.44),
				center + Vector2(r * 0.70, r * 0.76),
				center + Vector2(r * 0.24, r * 0.66),
				center + Vector2(0.0, r * 0.86),
				center + Vector2(-r * 0.24, r * 0.66),
				center + Vector2(-r * 0.70, r * 0.76),
				center + Vector2(-r * 0.40, r * 0.44),
				center + Vector2(-r * 0.44, -r * 0.22),
				center + Vector2(0.0, -r * 0.90),
			])
			c.draw_polyline(body, col, lw * 0.98, true)
			c.draw_circle(center + Vector2(0.0, -r * 0.20), maxf(1.6, r * 0.20), col)
		"beam":
			c.draw_rect(Rect2(center.x - r * 0.18, center.y - r * 0.90, r * 0.36, r * 1.80), col, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.78, -r * 0.12), center + Vector2(-r * 0.44, -r * 0.56), center + Vector2(-r * 0.78, -r * 0.82)]), col, lw * 0.88, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(r * 0.78, -r * 0.12), center + Vector2(r * 0.44, -r * 0.56), center + Vector2(r * 0.78, -r * 0.82)]), col, lw * 0.88, true)
			c.draw_line(center + Vector2(-r * 0.64, r * 0.64), center + Vector2(r * 0.64, r * 0.64), col, lw * 0.92, true)
		"seismic":
			c.draw_arc(center, r * 0.92, 0.0, TAU, 24, Color(col.r, col.g, col.b, col.a * 0.70), lw * 0.88, true)
			c.draw_arc(center, r * 0.56, 0.0, TAU, 20, col, lw, true)
			c.draw_line(center + Vector2(-r * 1.02, 0.0), center + Vector2(r * 1.02, 0.0), col, lw * 1.1, true)
			c.draw_circle(center, maxf(1.9, r * 0.22), col)
		"tow_cable":
			# Barbed Snowspeeder harpoon tip + coiled tow-cable loop
			c.draw_arc(center + Vector2(-r * 0.22, r * 0.24), r * 0.54, 0.25, TAU - 0.35, 20, col, lw * 0.96, true)
			c.draw_line(center + Vector2(-r * 0.16, r * 0.18), center + Vector2(r * 0.74, -r * 0.72), col, lw * 1.08, true)
			var barb := PackedVector2Array([
				center + Vector2(r * 0.86, -r * 0.84),
				center + Vector2(r * 0.34, -r * 0.74),
				center + Vector2(r * 0.58, -r * 0.56),
				center + Vector2(r * 0.74, -r * 0.34),
			])
			c.draw_colored_polygon(barb, col)
		"boost":
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.70, r * 0.12), center + Vector2(0.0, -r * 0.66), center + Vector2(r * 0.70, r * 0.12)]), col, lw * 1.18, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.70, r * 0.70), center + Vector2(0.0, -r * 0.08), center + Vector2(r * 0.70, r * 0.70)]), col, lw * 1.08, true)
		"repair":
			var cw: float = maxf(2.6, r * 0.44)
			var ch: float = r * 1.50
			c.draw_rect(Rect2(center.x - cw * 0.5, center.y - ch * 0.5, cw, ch), col, true)
			c.draw_rect(Rect2(center.x - ch * 0.5, center.y - cw * 0.5, ch, cw), col, true)
		"rapid":
			var rw: float = maxf(2.2, r * 0.27)
			c.draw_rect(Rect2(center.x - r * 0.66 - rw * 0.5, center.y - r * 0.46, rw, r * 1.12), col, true)
			c.draw_rect(Rect2(center.x - rw * 0.5, center.y - r * 0.86, rw, r * 1.40), col, true)
			c.draw_rect(Rect2(center.x + r * 0.66 - rw * 0.5, center.y - r * 0.30, rw, r * 1.08), col, true)
		"missile_ripple":
			# 3 staggered diagonal homing rockets in motion (LAAT sequential rocket barrage)
			var r_dir := Vector2(0.72, -0.69).normalized()
			var r_perp := Vector2(-r_dir.y, r_dir.x)
			var r_offs: Array[Vector2] = [
				Vector2(-r * 0.34, -r * 0.30),
				Vector2(r * 0.08, -r * 0.02),
				Vector2(-r * 0.12, r * 0.40),
			]
			for ro in r_offs:
				var rc := center + ro
				var tip := rc + r_dir * (r * 0.44)
				var tail := rc - r_dir * (r * 0.22)
				var r_poly := PackedVector2Array([
					tip,
					rc + r_dir * (r * 0.08) + r_perp * (r * 0.16),
					tail + r_perp * (r * 0.14),
					tail - r_perp * (r * 0.14),
					rc + r_dir * (r * 0.08) - r_perp * (r * 0.16),
				])
				c.draw_colored_polygon(r_poly, col)
				c.draw_line(tail, tail - r_dir * (r * 0.36), Color(col.r, col.g, col.b, col.a * 0.68), maxf(1.2, lw * 0.72), true)
		"cluster_missiles":
			# Radial fan burst of mini-rockets (Rogue Squadron V-Wing 8x burst)
			var orig := center + Vector2(0.0, r * 0.62)
			c.draw_circle(orig, maxf(1.5, r * 0.17), col)
			var fan_angs: Array[float] = [-1.05, -0.52, 0.0, 0.52, 1.05]
			var fan_lens: Array[float] = [1.14, 1.34, 1.48, 1.34, 1.14]
			for fi in range(fan_angs.size()):
				var ang: float = -PI * 0.5 + fan_angs[fi]
				var d := Vector2(cos(ang), sin(ang))
				var p := Vector2(-d.y, d.x)
				var tip := orig + d * (r * fan_lens[fi])
				var base := orig + d * (r * 0.24)
				c.draw_line(base, tip - d * (r * 0.24), Color(col.r, col.g, col.b, col.a * 0.80), maxf(1.2, lw * 0.76), true)
				var head := PackedVector2Array([
					tip,
					tip - d * (r * 0.32) + p * (r * 0.15),
					tip - d * (r * 0.32) - p * (r * 0.15),
				])
				c.draw_colored_polygon(head, col)
		"ion_cannon":
			# Crackling twin lightning/ion bolt discharge
			var bolt_a := PackedVector2Array([
				center + Vector2(r * 0.22, -r * 0.92),
				center + Vector2(-r * 0.38, -r * 0.06),
				center + Vector2(r * 0.08, -r * 0.06),
				center + Vector2(-r * 0.34, r * 0.92),
			])
			c.draw_polyline(bolt_a, col, lw * 1.16, true)
			var bolt_b := PackedVector2Array([
				center + Vector2(r * 0.66, -r * 0.56),
				center + Vector2(r * 0.26, r * 0.08),
				center + Vector2(r * 0.56, r * 0.12),
				center + Vector2(r * 0.18, r * 0.78),
			])
			c.draw_polyline(bolt_b, Color(col.r, col.g, col.b, col.a * 0.84), lw * 0.86, true)
			c.draw_arc(center + Vector2(-r * 0.10, 0.0), r * 0.78, PI * 0.74, PI * 1.24, 8, Color(col.r, col.g, col.b, col.a * 0.62), lw * 0.70, true)
		"cloak":
			# Dashed / ghosted stealth delta silhouette
			var p_top := center + Vector2(0.0, -r * 0.88)
			var p_r := center + Vector2(r * 0.76, r * 0.66)
			var p_mid := center + Vector2(0.0, r * 0.32)
			var p_l := center + Vector2(-r * 0.76, r * 0.66)
			if not is_shadow:
				c.draw_colored_polygon(PackedVector2Array([p_top, p_r, p_mid, p_l]), Color(col.r, col.g, col.b, col.a * 0.22))
			var edges: Array = [
				[p_top, p_r],
				[p_r, p_mid],
				[p_mid, p_l],
				[p_l, p_top],
			]
			for ed in edges:
				var a: Vector2 = ed[0]
				var b: Vector2 = ed[1]
				c.draw_line(a, a.lerp(b, 0.34), col, lw * 0.96, true)
				c.draw_line(a.lerp(b, 0.62), b, col, lw * 0.96, true)
			c.draw_line(center + Vector2(-r * 0.44, -r * 0.08), center + Vector2(r * 0.44, -r * 0.08), Color(col.r, col.g, col.b, col.a * 0.54), maxf(1.1, lw * 0.65), true)
			c.draw_line(center + Vector2(-r * 0.32, r * 0.16), center + Vector2(r * 0.32, r * 0.16), Color(col.r, col.g, col.b, col.a * 0.44), maxf(1.1, lw * 0.65), true)
		"force_reflex":
			# Radiant 4-point Jedi Force star + subtle Force aura pulse ring
			c.draw_arc(center, r * 0.74, 0.0, TAU, 24, Color(col.r, col.g, col.b, col.a * 0.58), lw * 0.82, true)
			var ir: float = r * 0.24
			var star_pts := PackedVector2Array([
				center + Vector2(0.0, -r * 0.96),
				center + Vector2(ir, -ir),
				center + Vector2(r * 0.96, 0.0),
				center + Vector2(ir, ir),
				center + Vector2(0.0, r * 0.96),
				center + Vector2(-ir, ir),
				center + Vector2(-r * 0.96, 0.0),
				center + Vector2(-ir, -ir),
			])
			c.draw_colored_polygon(star_pts, col)
			var dr_s: float = r * 0.52
			var dr_e: float = r * 0.72
			var diag_col := Color(col.r, col.g, col.b, col.a * 0.72)
			c.draw_line(center + Vector2(dr_s, -dr_s), center + Vector2(dr_e, -dr_e), diag_col, lw * 0.72, true)
			c.draw_line(center + Vector2(-dr_s, -dr_s), center + Vector2(-dr_e, -dr_e), diag_col, lw * 0.72, true)
			c.draw_line(center + Vector2(dr_s, dr_s), center + Vector2(dr_e, dr_e), diag_col, lw * 0.72, true)
			c.draw_line(center + Vector2(-dr_s, dr_s), center + Vector2(-dr_e, dr_e), diag_col, lw * 0.72, true)
		"turret_overdrive":
			# Twin-barrel rotating auto-turret dome + top tracking/firing arc
			var dome_c := center + Vector2(0.0, r * 0.26)
			c.draw_arc(dome_c, r * 0.44, PI, TAU, 16, col, lw * 1.05, true)
			c.draw_line(dome_c + Vector2(-r * 0.56, 0.0), dome_c + Vector2(r * 0.56, 0.0), col, lw * 1.05, true)
			c.draw_circle(dome_c + Vector2(0.0, -r * 0.14), maxf(1.4, r * 0.14), col)
			c.draw_line(dome_c + Vector2(-r * 0.16, -r * 0.38), dome_c + Vector2(-r * 0.16, -r * 1.06), col, lw * 1.05, true)
			c.draw_line(dome_c + Vector2(r * 0.16, -r * 0.38), dome_c + Vector2(r * 0.16, -r * 1.06), col, lw * 1.05, true)
			c.draw_arc(dome_c, r * 0.88, -PI * 0.86, -PI * 0.62, 10, Color(col.r, col.g, col.b, col.a * 0.82), lw * 0.84, true)
			c.draw_arc(dome_c, r * 0.88, -PI * 0.38, -PI * 0.14, 10, Color(col.r, col.g, col.b, col.a * 0.82), lw * 0.84, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.66, -r * 0.56), center + Vector2(-r * 0.82, -r * 0.34), center + Vector2(-r * 0.56, -r * 0.32)]), col, lw * 0.74, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(r * 0.66, -r * 0.56), center + Vector2(r * 0.82, -r * 0.34), center + Vector2(r * 0.56, -r * 0.32)]), col, lw * 0.74, true)
		"shield_overcharge":
			# Crisp hexagon deflector shield emblem with + boost symbol inside
			var hex_pts := PackedVector2Array()
			for hi in range(7):
				var ha: float = -PI * 0.5 + (float(hi) / 6.0) * TAU
				hex_pts.append(center + Vector2(cos(ha) * r * 0.90, sin(ha) * r * 0.92))
			c.draw_polyline(hex_pts, col, lw * 1.08, true)
			var plus_arm: float = r * 0.42
			c.draw_line(center + Vector2(-plus_arm, 0.0), center + Vector2(plus_arm, 0.0), col, lw * 1.20, true)
			c.draw_line(center + Vector2(0.0, -plus_arm), center + Vector2(0.0, plus_arm), col, lw * 1.20, true)
		"evade_jammer":
			# Radar wave jammer arcs with crisp disruption slash
			var src := center + Vector2(-r * 0.56, r * 0.54)
			c.draw_circle(src, maxf(1.6, r * 0.16), col)
			c.draw_arc(src, r * 0.44, -PI * 0.48, 0.02, 10, col, lw * 0.92, true)
			c.draw_arc(src, r * 0.82, -PI * 0.48, 0.02, 12, col, lw * 0.92, true)
			c.draw_arc(src, r * 1.18, -PI * 0.46, 0.00, 14, Color(col.r, col.g, col.b, col.a * 0.78), lw * 0.88, true)
			c.draw_line(center + Vector2(-r * 0.82, -r * 0.74), center + Vector2(r * 0.82, r * 0.74), accent_red, lw * 1.24, true)
		"link":
			# 1 / 2 / 4 pointed laser cannon barrels with thin base link bar (reads as fire-link, not letter H)
			var cnt: int = 1 if state <= 0 else (2 if state == 1 else 4)
			var xs: PackedFloat32Array = PackedFloat32Array([0.0])
			if cnt == 2:
				xs = PackedFloat32Array([-r * 0.44, r * 0.44])
			elif cnt >= 4:
				xs = PackedFloat32Array([-r * 0.75, -r * 0.25, r * 0.25, r * 0.75])
			var bw_l: float = maxf(2.0, r * (0.28 if cnt <= 2 else 0.19))
			var y_tip: float = center.y - r * 0.80
			var y_sh: float = center.y - r * 0.44
			var y_bot: float = center.y + r * 0.64
			for xo in xs:
				var barrel := PackedVector2Array([
					Vector2(center.x + xo, y_tip),
					Vector2(center.x + xo + bw_l * 0.52, y_sh),
					Vector2(center.x + xo + bw_l * 0.52, y_bot),
					Vector2(center.x + xo - bw_l * 0.52, y_bot),
					Vector2(center.x + xo - bw_l * 0.52, y_sh),
				])
				c.draw_colored_polygon(barrel, col)
			if cnt >= 2:
				var y_bar: float = center.y + r * 0.34
				c.draw_line(Vector2(center.x + xs[0], y_bar), Vector2(center.x + xs[xs.size() - 1], y_bar), col, maxf(1.4, lw * 0.78), true)
		"lights":
			var dome := PackedVector2Array([
				center + Vector2(-r * 0.16, -r * 0.54),
				center + Vector2(-r * 0.72, -r * 0.28),
				center + Vector2(-r * 0.72, r * 0.28),
				center + Vector2(-r * 0.16, r * 0.54),
				center + Vector2(-r * 0.16, -r * 0.54),
			])
			if state > 0:
				c.draw_colored_polygon(PackedVector2Array([dome[0], dome[1], dome[2], dome[3]]), col)
			else:
				c.draw_polyline(dome, col, lw * 0.92, true)
			var beam_a: float = 1.0 if state > 0 else 0.52
			var bcol := Color(col.r, col.g, col.b, col.a * beam_a)
			c.draw_line(center + Vector2(r * 0.12, -r * 0.30), center + Vector2(r * 0.90, -r * 0.52), bcol, lw * 0.92, true)
			c.draw_line(center + Vector2(r * 0.14, 0.0), center + Vector2(r * 0.96, 0.0), bcol, lw * 0.92, true)
			c.draw_line(center + Vector2(r * 0.12, r * 0.30), center + Vector2(r * 0.90, r * 0.52), bcol, lw * 0.92, true)
		"zoom":
			var lens_c := center + Vector2(-r * 0.14, -r * 0.14)
			var lr: float = r * 0.58
			c.draw_arc(lens_c, lr, 0.0, TAU, 20, col, lw, true)
			c.draw_line(lens_c + Vector2(-lr * 0.46, 0.0), lens_c + Vector2(lr * 0.46, 0.0), col, lw * 0.76, true)
			c.draw_line(lens_c + Vector2(0.0, -lr * 0.46), lens_c + Vector2(0.0, lr * 0.46), col, lw * 0.76, true)
			c.draw_line(lens_c + Vector2(lr * 0.68, lr * 0.68), center + Vector2(r * 0.86, r * 0.86), col, lw * 1.25, true)
		"orbit":
			c.draw_arc(center, r * 0.76, -PI * 0.28, PI * 1.25, 22, col, lw, true)
			var tip := center + Vector2(cos(-PI * 0.28), sin(-PI * 0.28)) * (r * 0.76)
			c.draw_polyline(PackedVector2Array([tip + Vector2(-r * 0.36, -r * 0.12), tip, tip + Vector2(-r * 0.06, -r * 0.40)]), col, lw * 0.98, true)
			c.draw_circle(center, maxf(1.7, r * 0.22), col)
		"wings":
			if state == 0:
				c.draw_line(center + Vector2(-r * 0.84, -r * 0.56), center + Vector2(r * 0.84, r * 0.56), col, lw * 1.15, true)
				c.draw_line(center + Vector2(-r * 0.84, r * 0.56), center + Vector2(r * 0.84, -r * 0.56), col, lw * 1.15, true)
				c.draw_circle(center, maxf(1.9, r * 0.26), col)
			else:
				c.draw_line(center + Vector2(-r * 0.90, -r * 0.14), center + Vector2(r * 0.90, -r * 0.14), col, lw * 1.12, true)
				c.draw_line(center + Vector2(-r * 0.90, r * 0.14), center + Vector2(r * 0.90, r * 0.14), col, lw * 1.12, true)
				c.draw_circle(center, maxf(1.9, r * 0.26), col)
		"walker":
			if state == 0:
				c.draw_rect(Rect2(center.x - r * 0.34, center.y - r * 0.62, r * 0.68, r * 0.52), col, true)
				c.draw_line(center + Vector2(-r * 0.24, -r * 0.14), center + Vector2(-r * 0.68, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(r * 0.24, -r * 0.14), center + Vector2(r * 0.68, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(-r * 0.86, r * 0.66), center + Vector2(-r * 0.44, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(r * 0.44, r * 0.66), center + Vector2(r * 0.86, r * 0.66), col, lw, true)
			else:
				c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.62, r * 0.24), center + Vector2(0.0, -r * 0.64), center + Vector2(r * 0.62, r * 0.24)]), col, lw * 1.12, true)
				c.draw_line(center + Vector2(-r * 0.52, r * 0.60), center + Vector2(r * 0.52, r * 0.60), col, lw, true)
		"throttle":
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.72, r * 0.42), center + Vector2(0.0, -r * 0.52), center + Vector2(r * 0.72, r * 0.42)]), col, lw * 1.12, true)
		"aim":
			c.draw_arc(center, r * 0.58, 0.0, TAU, 18, col, lw * 0.92, true)
			c.draw_line(center + Vector2(-r * 0.92, 0.0), center + Vector2(-r * 0.34, 0.0), col, lw * 0.88, true)
			c.draw_line(center + Vector2(r * 0.34, 0.0), center + Vector2(r * 0.92, 0.0), col, lw * 0.88, true)
			c.draw_line(center + Vector2(0.0, -r * 0.92), center + Vector2(0.0, -r * 0.34), col, lw * 0.88, true)
			c.draw_line(center + Vector2(0.0, r * 0.34), center + Vector2(0.0, r * 0.92), col, lw * 0.88, true)
			if state > 0:
				var d := PackedVector2Array([
					center + Vector2(0.0, -r * 1.06),
					center + Vector2(r * 1.06, 0.0),
					center + Vector2(0.0, r * 1.06),
					center + Vector2(-r * 1.06, 0.0),
					center + Vector2(0.0, -r * 1.06),
				])
				c.draw_polyline(d, col, lw * 0.78, true)
			c.draw_circle(center, maxf(1.3, r * 0.17), col)
		"lock":
			var ld := PackedVector2Array([
				center + Vector2(0.0, -r * 0.92),
				center + Vector2(r * 0.92, 0.0),
				center + Vector2(0.0, r * 0.92),
				center + Vector2(-r * 0.92, 0.0),
				center + Vector2(0.0, -r * 0.92),
			])
			c.draw_polyline(ld, col, lw * 1.05, true)
			c.draw_circle(center, maxf(1.5, r * 0.24), col)
		"pull_up":
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.72, -r * 0.10), center + Vector2(0.0, -r * 0.74), center + Vector2(r * 0.72, -r * 0.10)]), col, lw * 1.15, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.72, r * 0.34), center + Vector2(0.0, -r * 0.30), center + Vector2(r * 0.72, r * 0.34)]), col, lw * 1.05, true)
			c.draw_line(center + Vector2(-r * 0.92, r * 0.74), center + Vector2(r * 0.92, r * 0.74), col, lw * 1.05, true)
		"music_on":
			var spk_on := PackedVector2Array([
				center + Vector2(-r * 0.82, -r * 0.28),
				center + Vector2(-r * 0.44, -r * 0.28),
				center + Vector2(-r * 0.02, -r * 0.68),
				center + Vector2(-r * 0.02, r * 0.68),
				center + Vector2(-r * 0.44, r * 0.28),
				center + Vector2(-r * 0.82, r * 0.28),
			])
			c.draw_colored_polygon(spk_on, col)
			c.draw_arc(center + Vector2(-r * 0.02, 0.0), r * 0.38, -PI * 0.34, PI * 0.34, 12, col, lw, true)
			c.draw_arc(center + Vector2(-r * 0.02, 0.0), r * 0.74, -PI * 0.34, PI * 0.34, 14, col, lw, true)
		"music_off":
			var dim_col := Color(col.r, col.g, col.b, col.a * 0.76)
			var spk_off := PackedVector2Array([
				center + Vector2(-r * 0.82, -r * 0.28),
				center + Vector2(-r * 0.44, -r * 0.28),
				center + Vector2(-r * 0.02, -r * 0.68),
				center + Vector2(-r * 0.02, r * 0.68),
				center + Vector2(-r * 0.44, r * 0.28),
				center + Vector2(-r * 0.82, r * 0.28),
			])
			c.draw_colored_polygon(spk_off, dim_col)
			c.draw_line(center + Vector2(-r * 0.88, -r * 0.74), center + Vector2(r * 0.08, r * 0.78), Color(col.r, col.g, col.b, col.a * 0.58), lw * 1.0, true)
			c.draw_line(center + Vector2(r * 0.22, -r * 0.34), center + Vector2(r * 0.86, r * 0.34), accent_red, lw * 1.2, true)
			c.draw_line(center + Vector2(r * 0.86, -r * 0.34), center + Vector2(r * 0.22, r * 0.34), accent_red, lw * 1.2, true)
		"music_note":
			# Crisp beamed double eighth-note silhouette
			c.draw_circle(center + Vector2(-r * 0.44, r * 0.48), maxf(2.0, r * 0.28), col)
			c.draw_circle(center + Vector2(r * 0.38, r * 0.32), maxf(2.0, r * 0.28), col)
			c.draw_line(center + Vector2(-r * 0.20, r * 0.44), center + Vector2(-r * 0.20, -r * 0.62), col, lw * 0.96, true)
			c.draw_line(center + Vector2(r * 0.62, r * 0.28), center + Vector2(r * 0.62, -r * 0.78), col, lw * 0.96, true)
			var beam_poly := PackedVector2Array([
				center + Vector2(-r * 0.24, -r * 0.66),
				center + Vector2(r * 0.66, -r * 0.84),
				center + Vector2(r * 0.66, -r * 0.56),
				center + Vector2(-r * 0.24, -r * 0.38),
			])
			c.draw_colored_polygon(beam_poly, col)
		"next_track":
			# Skip-next chevron triangle + vertical bar
			var tri_n := PackedVector2Array([
				center + Vector2(-r * 0.66, -r * 0.62),
				center + Vector2(r * 0.28, 0.0),
				center + Vector2(-r * 0.66, r * 0.62),
			])
			c.draw_colored_polygon(tri_n, col)
			c.draw_rect(Rect2(center.x + r * 0.34, center.y - r * 0.60, maxf(2.0, r * 0.28), r * 1.20), col, true)
		_:
			c.draw_arc(center, r * 0.56, 0.0, TAU, 16, col, lw, true)


static func draw_hud_icon(c: CanvasItem, kind: String, center: Vector2, r: float, col: Color, state: int = 0) -> void:
	if c == null or r <= 1.0:
		return
	var lw: float = maxf(1.55, r * 0.19)
	# Subtle dark contrast drop-shadow so white/amber pictograms pop over bright hulls or Hoth snow
	if col.a > 0.25 and (col.r + col.g + col.b) > 0.6:
		var sh := Color(0.015, 0.025, 0.055, col.a * 0.52)
		_draw_icon_geometry(c, kind, center + Vector2(1.0, 1.0), r, sh, state, lw + 0.7, true)
	_draw_icon_geometry(c, kind, center, r, col, state, lw, false)
