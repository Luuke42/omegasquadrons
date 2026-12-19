class_name SwUiTheme
extends RefCounted

# Star Wars holographic UI palette derived from the user's reference style guide.
const BG_VOID: Color = Color(0.012, 0.022, 0.050, 0.88)
const BG_CARD: Color = Color(0.018, 0.036, 0.078, 0.84)
const BG_HOVER: Color = Color(0.070, 0.190, 0.420, 0.90)
const BG_ACTIVE: Color = Color(0.110, 0.300, 0.660, 0.92)
const BG_PRIMARY: Color = Color(0.080, 0.240, 0.560, 0.94)
const BG_DISABLED: Color = Color(0.015, 0.022, 0.042, 0.60)
const HOLO_BLUE: Color = Color(0.220, 0.560, 1.000, 1.00)
const HOLO_BLUE_DEEP: Color = Color(0.090, 0.300, 0.820, 1.00)
const HOLO_ICE: Color = Color(0.680, 0.860, 1.000, 1.00)
const HOLO_WHITE: Color = Color(0.950, 0.980, 1.000, 1.00)
const HOLO_MUTED: Color = Color(0.560, 0.690, 0.840, 1.00)
const AUREBESH_SAND: Color = Color(0.680, 0.600, 0.460, 1.00)
const ALERT_RED: Color = Color(0.920, 0.180, 0.150, 1.00)

# Compact geometric vector strokes for Aurebesh characters in normalized [0..1] x [0..1] space.
# Each entry is an Array of strokes, where each stroke is an Array of Vector2 points.
const _AUREBESH_GLYPHS: Dictionary = {
	"A": [[Vector2(0.10, 0.05), Vector2(0.90, 0.25), Vector2(0.32, 0.52), Vector2(0.90, 0.95)], [Vector2(0.10, 0.05), Vector2(0.10, 0.95)]],
	"B": [[Vector2(0.14, 0.05), Vector2(0.84, 0.05), Vector2(0.84, 0.95), Vector2(0.14, 0.95), Vector2(0.14, 0.05)], [Vector2(0.14, 0.50), Vector2(0.70, 0.50)]],
	"C": [[Vector2(0.88, 0.10), Vector2(0.14, 0.30), Vector2(0.14, 0.70), Vector2(0.88, 0.90)]],
	"D": [[Vector2(0.12, 0.08), Vector2(0.88, 0.08), Vector2(0.88, 0.92)], [Vector2(0.12, 0.92), Vector2(0.88, 0.92)], [Vector2(0.38, 0.08), Vector2(0.38, 0.58)]],
	"E": [[Vector2(0.88, 0.08), Vector2(0.14, 0.08), Vector2(0.14, 0.92), Vector2(0.88, 0.92)], [Vector2(0.14, 0.50), Vector2(0.56, 0.50)], [Vector2(0.88, 0.32), Vector2(0.88, 0.68)]],
	"F": [[Vector2(0.16, 0.92), Vector2(0.16, 0.08), Vector2(0.86, 0.08)], [Vector2(0.16, 0.50), Vector2(0.72, 0.92)]],
	"G": [[Vector2(0.16, 0.08), Vector2(0.86, 0.08), Vector2(0.86, 0.92), Vector2(0.16, 0.92)], [Vector2(0.16, 0.08), Vector2(0.16, 0.42)], [Vector2(0.52, 0.42), Vector2(0.86, 0.42)]],
	"H": [[Vector2(0.16, 0.08), Vector2(0.84, 0.08)], [Vector2(0.16, 0.92), Vector2(0.84, 0.92)], [Vector2(0.50, 0.08), Vector2(0.50, 0.92)]],
	"I": [[Vector2(0.50, 0.08), Vector2(0.50, 0.92)], [Vector2(0.28, 0.08), Vector2(0.72, 0.08)], [Vector2(0.28, 0.92), Vector2(0.72, 0.92)]],
	"J": [[Vector2(0.18, 0.08), Vector2(0.86, 0.08)], [Vector2(0.86, 0.08), Vector2(0.86, 0.92), Vector2(0.18, 0.72)]],
	"K": [[Vector2(0.14, 0.08), Vector2(0.14, 0.92)], [Vector2(0.86, 0.08), Vector2(0.22, 0.50), Vector2(0.86, 0.92)]],
	"L": [[Vector2(0.18, 0.08), Vector2(0.86, 0.92)], [Vector2(0.18, 0.92), Vector2(0.86, 0.92)]],
	"M": [[Vector2(0.12, 0.92), Vector2(0.12, 0.08), Vector2(0.50, 0.42), Vector2(0.88, 0.08), Vector2(0.88, 0.92)]],
	"N": [[Vector2(0.14, 0.92), Vector2(0.14, 0.08), Vector2(0.86, 0.08), Vector2(0.86, 0.92)], [Vector2(0.14, 0.92), Vector2(0.50, 0.42)]],
	"O": [[Vector2(0.14, 0.08), Vector2(0.86, 0.08), Vector2(0.86, 0.92), Vector2(0.14, 0.92), Vector2(0.14, 0.08)]],
	"P": [[Vector2(0.16, 0.92), Vector2(0.16, 0.08), Vector2(0.86, 0.08), Vector2(0.86, 0.52), Vector2(0.16, 0.52)], [Vector2(0.52, 0.52), Vector2(0.86, 0.92)]],
	"Q": [[Vector2(0.14, 0.08), Vector2(0.86, 0.08), Vector2(0.86, 0.88)], [Vector2(0.14, 0.08), Vector2(0.50, 0.92), Vector2(0.86, 0.88)]],
	"R": [[Vector2(0.14, 0.08), Vector2(0.86, 0.08)], [Vector2(0.14, 0.08), Vector2(0.14, 0.92)], [Vector2(0.14, 0.48), Vector2(0.86, 0.92)]],
	"S": [[Vector2(0.86, 0.08), Vector2(0.14, 0.24), Vector2(0.86, 0.58), Vector2(0.14, 0.92)]],
	"T": [[Vector2(0.12, 0.08), Vector2(0.88, 0.08)], [Vector2(0.50, 0.08), Vector2(0.50, 0.92)], [Vector2(0.24, 0.62), Vector2(0.50, 0.92), Vector2(0.76, 0.62)]],
	"U": [[Vector2(0.14, 0.08), Vector2(0.50, 0.92), Vector2(0.86, 0.08)]],
	"V": [[Vector2(0.12, 0.08), Vector2(0.50, 0.92), Vector2(0.88, 0.08)], [Vector2(0.30, 0.08), Vector2(0.70, 0.08)]],
	"W": [[Vector2(0.10, 0.08), Vector2(0.28, 0.92), Vector2(0.50, 0.46), Vector2(0.72, 0.92), Vector2(0.90, 0.08)]],
	"X": [[Vector2(0.14, 0.08), Vector2(0.86, 0.92)], [Vector2(0.86, 0.08), Vector2(0.14, 0.92)], [Vector2(0.14, 0.50), Vector2(0.86, 0.50)]],
	"Y": [[Vector2(0.14, 0.08), Vector2(0.50, 0.50), Vector2(0.86, 0.08)], [Vector2(0.50, 0.50), Vector2(0.50, 0.92)]],
	"Z": [[Vector2(0.14, 0.08), Vector2(0.86, 0.08), Vector2(0.14, 0.92), Vector2(0.86, 0.92)]],
	"0": [[Vector2(0.18, 0.08), Vector2(0.82, 0.08), Vector2(0.82, 0.92), Vector2(0.18, 0.92), Vector2(0.18, 0.08)], [Vector2(0.24, 0.86), Vector2(0.76, 0.14)]],
	"1": [[Vector2(0.30, 0.24), Vector2(0.54, 0.08), Vector2(0.54, 0.92)], [Vector2(0.28, 0.92), Vector2(0.80, 0.92)]],
	"2": [[Vector2(0.18, 0.22), Vector2(0.82, 0.08), Vector2(0.82, 0.48), Vector2(0.18, 0.92), Vector2(0.84, 0.92)]],
	"3": [[Vector2(0.18, 0.08), Vector2(0.82, 0.08), Vector2(0.82, 0.92), Vector2(0.18, 0.92)], [Vector2(0.34, 0.50), Vector2(0.82, 0.50)]],
	"4": [[Vector2(0.18, 0.08), Vector2(0.18, 0.52), Vector2(0.84, 0.52)], [Vector2(0.72, 0.08), Vector2(0.72, 0.92)]],
	"5": [[Vector2(0.82, 0.08), Vector2(0.18, 0.08), Vector2(0.18, 0.46), Vector2(0.82, 0.46), Vector2(0.82, 0.92), Vector2(0.18, 0.92)]],
	"6": [[Vector2(0.82, 0.08), Vector2(0.18, 0.08), Vector2(0.18, 0.92), Vector2(0.82, 0.92), Vector2(0.82, 0.50), Vector2(0.18, 0.50)]],
	"7": [[Vector2(0.16, 0.08), Vector2(0.84, 0.08), Vector2(0.36, 0.92)]],
	"8": [[Vector2(0.18, 0.08), Vector2(0.82, 0.08), Vector2(0.82, 0.92), Vector2(0.18, 0.92), Vector2(0.18, 0.08)], [Vector2(0.18, 0.50), Vector2(0.82, 0.50)]],
	"9": [[Vector2(0.82, 0.92), Vector2(0.82, 0.08), Vector2(0.18, 0.08), Vector2(0.18, 0.50), Vector2(0.82, 0.50)]],
	"-": [[Vector2(0.20, 0.50), Vector2(0.80, 0.50)]],
	".": [[Vector2(0.45, 0.86), Vector2(0.55, 0.92)]],
	":": [[Vector2(0.48, 0.24), Vector2(0.52, 0.30)], [Vector2(0.48, 0.72), Vector2(0.52, 0.78)]],
	"|": [[Vector2(0.50, 0.06), Vector2(0.50, 0.94)]]
}


static func make_panel_style(border_col: Color = HOLO_BLUE, bg_alpha: float = 0.88, glow_sz: int = 10, border_w: int = 1, radius: int = 3) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(BG_VOID.r, BG_VOID.g, BG_VOID.b, bg_alpha)
	sb.border_color = Color(border_col.r, border_col.g, border_col.b, 0.82)
	sb.border_width_left = border_w
	sb.border_width_right = border_w
	sb.border_width_top = border_w
	sb.border_width_bottom = border_w
	sb.corner_radius_top_left = radius
	sb.corner_radius_top_right = radius
	sb.corner_radius_bottom_left = radius
	sb.corner_radius_bottom_right = radius
	sb.shadow_color = Color(border_col.r, border_col.g, border_col.b, 0.22)
	sb.shadow_size = glow_sz
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 8
	sb.content_margin_bottom = 8
	return sb


static func make_button_style(bg_col: Color, border_col: Color, glow_sz: int = 4, border_w: int = 1, radius: int = 2) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg_col
	sb.border_color = border_col
	sb.border_width_left = border_w
	sb.border_width_right = border_w
	sb.border_width_top = border_w
	sb.border_width_bottom = border_w
	sb.corner_radius_top_left = radius
	sb.corner_radius_top_right = radius
	sb.corner_radius_bottom_left = radius
	sb.corner_radius_bottom_right = radius
	sb.shadow_color = Color(border_col.r, border_col.g, border_col.b, 0.26)
	sb.shadow_size = glow_sz
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 5
	sb.content_margin_bottom = 5
	return sb


static func style_button(btn: Button, is_active: bool = false, is_primary: bool = false) -> void:
	if btn == null:
		return
	if is_primary:
		btn.add_theme_stylebox_override("normal", make_button_style(BG_PRIMARY, Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.90), 8, 1, 3))
		btn.add_theme_stylebox_override("hover", make_button_style(Color(0.14, 0.36, 0.78, 0.96), HOLO_WHITE, 11, 1, 3))
		btn.add_theme_stylebox_override("pressed", make_button_style(Color(0.06, 0.20, 0.48, 0.98), HOLO_ICE, 6, 1, 3))
		btn.add_theme_stylebox_override("focus", make_button_style(BG_PRIMARY, HOLO_ICE, 10, 1, 3))
		btn.add_theme_color_override("font_color", HOLO_WHITE)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", HOLO_ICE)
	elif is_active:
		btn.add_theme_stylebox_override("normal", make_button_style(BG_ACTIVE, Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.92), 7, 1, 2))
		btn.add_theme_stylebox_override("hover", make_button_style(Color(0.16, 0.38, 0.76, 0.95), HOLO_WHITE, 9, 1, 2))
		btn.add_theme_stylebox_override("pressed", make_button_style(Color(0.08, 0.24, 0.56, 0.98), HOLO_ICE, 5, 1, 2))
		btn.add_theme_stylebox_override("focus", make_button_style(BG_ACTIVE, HOLO_ICE, 8, 1, 2))
		btn.add_theme_color_override("font_color", HOLO_WHITE)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", HOLO_ICE)
	else:
		btn.add_theme_stylebox_override("normal", make_button_style(BG_CARD, Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.52), 2, 1, 2))
		btn.add_theme_stylebox_override("hover", make_button_style(BG_HOVER, Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.85), 6, 1, 2))
		btn.add_theme_stylebox_override("pressed", make_button_style(BG_ACTIVE, HOLO_ICE, 5, 1, 2))
		btn.add_theme_stylebox_override("focus", make_button_style(BG_HOVER, HOLO_BLUE, 5, 1, 2))
		btn.add_theme_color_override("font_color", HOLO_ICE)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", HOLO_WHITE)
	btn.add_theme_stylebox_override("disabled", make_button_style(BG_DISABLED, Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.22), 0, 1, 2))
	btn.add_theme_color_override("font_disabled_color", Color(0.45, 0.54, 0.68, 0.65))


static func build_theme() -> Theme:
	var th := Theme.new()

	# Base panel styling
	th.set_stylebox("panel", "PanelContainer", make_panel_style(HOLO_BLUE, 0.88, 10, 1, 3))
	th.set_stylebox("panel", "Panel", make_panel_style(HOLO_BLUE, 0.84, 8, 1, 3))

	# Buttons (avoid default Godot gray boxes everywhere)
	th.set_stylebox("normal", "Button", make_button_style(BG_CARD, Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.54), 2, 1, 2))
	th.set_stylebox("hover", "Button", make_button_style(BG_HOVER, Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.85), 6, 1, 2))
	th.set_stylebox("pressed", "Button", make_button_style(BG_ACTIVE, HOLO_ICE, 5, 1, 2))
	th.set_stylebox("focus", "Button", make_button_style(BG_HOVER, HOLO_BLUE, 5, 1, 2))
	th.set_stylebox("disabled", "Button", make_button_style(BG_DISABLED, Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.22), 0, 1, 2))
	th.set_color("font_color", "Button", HOLO_ICE)
	th.set_color("font_hover_color", "Button", HOLO_WHITE)
	th.set_color("font_pressed_color", "Button", HOLO_WHITE)
	th.set_color("font_focus_color", "Button", HOLO_WHITE)
	th.set_color("font_disabled_color", "Button", Color(0.45, 0.54, 0.68, 0.65))

	# LineEdit
	var le_n := make_button_style(Color(0.010, 0.020, 0.048, 0.92), Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.62), 2, 1, 2)
	var le_f := make_button_style(Color(0.020, 0.045, 0.100, 0.96), Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.92), 6, 1, 2)
	th.set_stylebox("normal", "LineEdit", le_n)
	th.set_stylebox("focus", "LineEdit", le_f)
	th.set_stylebox("read_only", "LineEdit", make_button_style(BG_DISABLED, Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.30), 0, 1, 2))
	th.set_color("font_color", "LineEdit", HOLO_WHITE)
	th.set_color("font_placeholder_color", "LineEdit", Color(0.48, 0.62, 0.78, 0.65))
	th.set_color("caret_color", "LineEdit", HOLO_ICE)
	th.set_color("selection_color", "LineEdit", Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.42))

	# ScrollContainer & slim glowing blue ScrollBars
	var empty_sb := StyleBoxEmpty.new()
	th.set_stylebox("panel", "ScrollContainer", empty_sb)
	var sb_track := StyleBoxFlat.new()
	sb_track.bg_color = Color(0.010, 0.022, 0.052, 0.72)
	sb_track.corner_radius_top_left = 2
	sb_track.corner_radius_top_right = 2
	sb_track.corner_radius_bottom_left = 2
	sb_track.corner_radius_bottom_right = 2
	sb_track.content_margin_left = 3
	sb_track.content_margin_right = 3
	var sb_grab := StyleBoxFlat.new()
	sb_grab.bg_color = Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.68)
	sb_grab.corner_radius_top_left = 2
	sb_grab.corner_radius_top_right = 2
	sb_grab.corner_radius_bottom_left = 2
	sb_grab.corner_radius_bottom_right = 2
	var sb_grab_hi := StyleBoxFlat.new()
	sb_grab_hi.bg_color = Color(HOLO_ICE.r, HOLO_ICE.g, HOLO_ICE.b, 0.92)
	sb_grab_hi.corner_radius_top_left = 2
	sb_grab_hi.corner_radius_top_right = 2
	sb_grab_hi.corner_radius_bottom_left = 2
	sb_grab_hi.corner_radius_bottom_right = 2
	for cls_name in ["VScrollBar", "HScrollBar"]:
		th.set_stylebox("scroll", cls_name, sb_track)
		th.set_stylebox("grabber", cls_name, sb_grab)
		th.set_stylebox("grabber_highlight", cls_name, sb_grab_hi)
		th.set_stylebox("grabber_pressed", cls_name, sb_grab_hi)

	# Labels & separators
	th.set_color("font_color", "Label", HOLO_WHITE)
	var sep_sb := StyleBoxLine.new()
	sep_sb.color = Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.42)
	sep_sb.thickness = 1
	th.set_stylebox("separator", "HSeparator", sep_sb)
	var vsep_sb := StyleBoxLine.new()
	vsep_sb.color = Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.48)
	vsep_sb.thickness = 1
	vsep_sb.vertical = true
	th.set_stylebox("separator", "VSeparator", vsep_sb)

	# ProgressBar
	var pb_bg := StyleBoxFlat.new()
	pb_bg.bg_color = Color(0.020, 0.045, 0.095, 0.85)
	pb_bg.border_color = Color(HOLO_BLUE.r, HOLO_BLUE.g, HOLO_BLUE.b, 0.45)
	pb_bg.border_width_left = 1
	pb_bg.border_width_right = 1
	pb_bg.border_width_top = 1
	pb_bg.border_width_bottom = 1
	var pb_fill := StyleBoxFlat.new()
	pb_fill.bg_color = HOLO_BLUE
	th.set_stylebox("background", "ProgressBar", pb_bg)
	th.set_stylebox("fill", "ProgressBar", pb_fill)

	# CheckButton & OptionButton / PopupMenu
	th.set_stylebox("panel", "PopupMenu", make_panel_style(HOLO_BLUE, 0.94, 8, 1, 2))
	th.set_color("font_color", "PopupMenu", HOLO_ICE)
	th.set_color("font_hover_color", "PopupMenu", HOLO_WHITE)
	th.set_stylebox("hover", "PopupMenu", make_button_style(BG_HOVER, HOLO_ICE, 3, 1, 2))
	th.set_color("font_color", "CheckButton", HOLO_ICE)
	th.set_color("font_hover_color", "CheckButton", HOLO_WHITE)
	return th


static func draw_aurebesh(c: CanvasItem, origin: Vector2, text: String, glyph_h: float, col: Color, lw: float = 1.6) -> float:
	if c == null or text.is_empty():
		return 0.0
	var upper: String = text.to_upper()
	var x: float = origin.x
	var w: float = glyph_h * 0.86
	var advance: float = glyph_h * 1.12
	var glow_col: Color = Color(col.r, col.g, col.b, col.a * 0.24)
	for i in range(upper.length()):
		var ch: String = upper.substr(i, 1)
		if ch == " ":
			x += glyph_h * 0.56
			continue
		if not _AUREBESH_GLYPHS.has(ch):
			x += glyph_h * 0.42
			continue
		var strokes: Array = _AUREBESH_GLYPHS[ch]
		for si in range(strokes.size()):
			var raw_pts: Array = strokes[si]
			if raw_pts.size() < 2:
				continue
			var pts := PackedVector2Array()
			for pi in range(raw_pts.size()):
				var nv: Vector2 = raw_pts[pi]
				pts.append(Vector2(x + nv.x * w, origin.y + nv.y * glyph_h))
			c.draw_polyline(pts, glow_col, lw + 2.0, true)
			c.draw_polyline(pts, col, lw, true)
		x += advance
	return x - origin.x


static func draw_glow_ring(c: CanvasItem, center: Vector2, radius: float, col: Color, lw: float = 1.8, segs: int = 64) -> void:
	if c == null or radius <= 0.5:
		return
	var c1: Color = Color(col.r, col.g, col.b, col.a * 0.14)
	var c2: Color = Color(col.r, col.g, col.b, col.a * 0.30)
	var c3: Color = Color(col.r, col.g, col.b, col.a * 0.62)
	var core: Color = col.lerp(HOLO_WHITE, 0.35)
	core.a = col.a
	c.draw_arc(center, radius, 0.0, TAU, segs, c1, lw + 7.5, true)
	c.draw_arc(center, radius, 0.0, TAU, segs, c2, lw + 3.6, true)
	c.draw_arc(center, radius, 0.0, TAU, segs, c3, lw + 1.2, true)
	c.draw_arc(center, radius, 0.0, TAU, segs, core, maxf(1.0, lw * 0.85), true)


static func draw_scanline_disc(
	c: CanvasItem,
	center: Vector2,
	radius: float,
	col_hi: Color,
	col_lo: Color,
	stripe_pitch: float = 5.0,
	inner_hole_frac: float = 0.24,
	fill_frac: float = 1.0
) -> void:
	if c == null or radius <= 1.0:
		return
	var pitch: float = maxf(2.0, stripe_pitch)
	var hole_r: float = radius * clampf(inner_hole_frac, 0.0, 0.85)
	var mid_r: float = radius * 0.62
	var bar_h: float = pitch * 0.56
	var clamped_fill: float = clampf(fill_frac, 0.0, 1.0)
	var y_top_limit: float = center.y + radius - 2.0 * radius * clamped_fill

	# Soft ambient blue glow behind the scanline disc
	c.draw_circle(center, radius * 1.06, Color(col_lo.r, col_lo.g, col_lo.b, col_lo.a * 0.14))

	var y: float = -radius + pitch * 0.35
	while y < radius:
		var wy: float = center.y + y
		if wy >= y_top_limit:
			var r_sq: float = radius * radius - y * y
			if r_sq > 0.0:
				var half_x: float = sqrt(r_sq)
				var is_mid: bool = absf(y) < mid_r
				var stripe_col: Color = col_hi if not is_mid else col_hi.lerp(col_lo, 0.45)
				if absf(y) < hole_r:
					var h_sq: float = hole_r * hole_r - y * y
					var hole_x: float = sqrt(maxf(0.0, h_sq))
					if half_x > hole_x + 0.5:
						c.draw_line(Vector2(center.x - half_x, wy), Vector2(center.x - hole_x, wy), stripe_col, bar_h, false)
						c.draw_line(Vector2(center.x + hole_x, wy), Vector2(center.x + half_x, wy), stripe_col, bar_h, false)
				elif is_mid:
					var m_sq: float = mid_r * mid_r - y * y
					var mid_x: float = sqrt(maxf(0.0, m_sq))
					if half_x > mid_x + 0.5:
						c.draw_line(Vector2(center.x - half_x, wy), Vector2(center.x - mid_x, wy), col_hi, bar_h, false)
						c.draw_line(Vector2(center.x + mid_x, wy), Vector2(center.x + half_x, wy), col_hi, bar_h, false)
					c.draw_line(Vector2(center.x - mid_x, wy), Vector2(center.x + mid_x, wy), col_lo, bar_h * 0.90, false)
				else:
					c.draw_line(Vector2(center.x - half_x, wy), Vector2(center.x + half_x, wy), col_hi, bar_h, false)
		y += pitch

	# Faint concentric aperture accent
	if hole_r > 1.5:
		c.draw_arc(center, hole_r, 0.0, TAU, 32, Color(col_lo.r, col_lo.g, col_lo.b, col_lo.a * 0.35), 1.0, true)


static func draw_glow_triangle(c: CanvasItem, center: Vector2, sz: float, dir_right: bool, col: Color, filled: bool = false) -> void:
	if c == null or sz <= 1.0:
		return
	var sgn: float = 1.0 if dir_right else -1.0
	var p0: Vector2 = center + Vector2(sgn * sz * 0.62, 0.0)
	var p1: Vector2 = center + Vector2(-sgn * sz * 0.46, -sz * 0.56)
	var p2: Vector2 = center + Vector2(-sgn * sz * 0.46, sz * 0.56)
	var poly := PackedVector2Array([p0, p1, p2])
	var loop := PackedVector2Array([p0, p1, p2, p0])
	if filled:
		c.draw_polyline(loop, Color(col.r, col.g, col.b, col.a * 0.25), 5.5, true)
		c.draw_polyline(loop, Color(col.r, col.g, col.b, col.a * 0.55), 2.8, true)
		c.draw_colored_polygon(poly, col)
		c.draw_polyline(loop, col.lerp(HOLO_WHITE, 0.35), 1.1, true)
	else:
		c.draw_polyline(loop, Color(col.r, col.g, col.b, col.a * 0.18), 6.2, true)
		c.draw_polyline(loop, Color(col.r, col.g, col.b, col.a * 0.42), 3.4, true)
		var core: Color = col.lerp(HOLO_WHITE, 0.45)
		core.a = col.a
		c.draw_polyline(loop, core, 1.7, true)


static func draw_glow_tick(c: CanvasItem, x: float, y0: float, y1: float, col: Color, lw: float = 1.8) -> void:
	if c == null:
		return
	var a := Vector2(x, y0)
	var b := Vector2(x, y1)
	c.draw_line(a, b, Color(col.r, col.g, col.b, col.a * 0.18), lw + 5.5, true)
	c.draw_line(a, b, Color(col.r, col.g, col.b, col.a * 0.45), lw + 2.2, true)
	var core: Color = col.lerp(HOLO_WHITE, 0.45)
	core.a = col.a
	c.draw_line(a, b, core, maxf(1.0, lw * 0.9), true)


static func draw_crimson_glyph(c: CanvasItem, center: Vector2, sz: float) -> void:
	if c == null or sz <= 1.0:
		return
	# Small surgical crimson Star Wars trapezoid/cap warning glyph from the reference bottom bar
	var hw: float = sz * 0.68
	var top_hw: float = sz * 0.28
	var hh: float = sz * 0.38
	var bar_y: float = center.y - hh
	var base_pts := PackedVector2Array([
		Vector2(center.x - hw, center.y + hh),
		Vector2(center.x - top_hw, center.y - hh * 0.15),
		Vector2(center.x + top_hw, center.y - hh * 0.15),
		Vector2(center.x + hw, center.y + hh),
		Vector2(center.x - hw, center.y + hh)
	])
	var glow_col: Color = Color(ALERT_RED.r, ALERT_RED.g, ALERT_RED.b, 0.30)
	c.draw_line(Vector2(center.x - hw * 0.92, bar_y), Vector2(center.x + hw * 0.92, bar_y), glow_col, 4.2, true)
	c.draw_polyline(base_pts, glow_col, 4.2, true)
	c.draw_line(Vector2(center.x - hw * 0.92, bar_y), Vector2(center.x + hw * 0.92, bar_y), ALERT_RED, 1.8, true)
	c.draw_polyline(base_pts, ALERT_RED, 1.7, true)
