class_name SwUiTheme
extends RefCounted

# Star Wars UI palette: warm Operation Skyhook borderless matte theme + legacy HOLO_* constants
# retained for backwards compatibility with untouched scripts and the flight crosshair.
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

# Warm Star Wars Operation Skyhook matte palette (zero blue borders)
const AMBER_ACCENT: Color = Color(0.90, 0.58, 0.20, 1.0)
const AMBER_SOFT: Color = Color(0.96, 0.76, 0.42, 1.0)
const BG_MATTE: Color = Color(0.032, 0.038, 0.048, 0.80)
const BG_MATTE_HOVER: Color = Color(0.110, 0.125, 0.148, 0.90)
const BG_MATTE_ACTIVE: Color = Color(0.240, 0.165, 0.070, 0.92)
const BG_MATTE_PRIMARY: Color = Color(0.760, 0.460, 0.120, 0.94)
const HUD_GREEN: Color = Color(0.38, 0.86, 0.54, 1.0)
const TEXT_SOFT: Color = Color(0.90, 0.88, 0.84, 1.0)
const TEXT_MUTED: Color = Color(0.56, 0.58, 0.62, 1.0)
const HAIRLINE_WHITE: Color = Color(1.0, 1.0, 1.0, 0.14)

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


static func make_panel_style(_border_col: Color = AMBER_ACCENT, bg_alpha: float = 0.80, _glow_sz: int = 0, _border_w: int = 0, radius: int = 2) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(BG_MATTE.r, BG_MATTE.g, BG_MATTE.b, bg_alpha)
	sb.border_color = Color(0.0, 0.0, 0.0, 0.0)
	sb.border_width_left = 0
	sb.border_width_right = 0
	sb.border_width_top = 0
	sb.border_width_bottom = 0
	sb.corner_radius_top_left = radius
	sb.corner_radius_top_right = radius
	sb.corner_radius_bottom_left = radius
	sb.corner_radius_bottom_right = radius
	sb.shadow_color = Color(0.0, 0.0, 0.0, 0.0)
	sb.shadow_size = 0
	sb.content_margin_left = 10
	sb.content_margin_right = 10
	sb.content_margin_top = 8
	sb.content_margin_bottom = 8
	return sb


static func make_button_style(bg_col: Color, border_col: Color = AMBER_ACCENT, glow_sz: int = 0, border_w: int = 0, radius: int = 2, left_bar_w: int = 0) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg_col
	sb.border_color = border_col
	sb.border_width_left = left_bar_w if left_bar_w > 0 else border_w
	sb.border_width_right = border_w
	sb.border_width_top = border_w
	sb.border_width_bottom = border_w
	sb.corner_radius_top_left = radius
	sb.corner_radius_top_right = radius
	sb.corner_radius_bottom_left = radius
	sb.corner_radius_bottom_right = radius
	sb.shadow_color = Color(border_col.r, border_col.g, border_col.b, 0.18) if glow_sz > 0 else Color(0.0, 0.0, 0.0, 0.0)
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
		var p_focus := make_button_style(Color(0.84, 0.52, 0.15, 0.96), AMBER_SOFT, 0, 0, 2, 2)
		p_focus.border_width_bottom = 2
		btn.add_theme_stylebox_override("normal", make_button_style(BG_MATTE_PRIMARY, Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
		btn.add_theme_stylebox_override("hover", make_button_style(Color(0.86, 0.54, 0.16, 0.96), AMBER_SOFT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("pressed", make_button_style(Color(0.62, 0.36, 0.09, 0.98), AMBER_SOFT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("focus", p_focus)
		btn.add_theme_color_override("font_color", HOLO_WHITE)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", HOLO_WHITE)
		btn.add_theme_color_override("font_focus_color", HOLO_WHITE)
	elif is_active:
		btn.add_theme_stylebox_override("normal", make_button_style(BG_MATTE_ACTIVE, AMBER_SOFT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("hover", make_button_style(Color(0.30, 0.21, 0.09, 0.94), AMBER_SOFT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("pressed", make_button_style(Color(0.20, 0.14, 0.06, 0.96), AMBER_ACCENT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("focus", make_button_style(Color(0.32, 0.22, 0.10, 0.95), HOLO_WHITE, 0, 0, 2, 2))
		btn.add_theme_color_override("font_color", HOLO_WHITE)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", AMBER_SOFT)
		btn.add_theme_color_override("font_focus_color", HOLO_WHITE)
	else:
		btn.add_theme_stylebox_override("normal", make_button_style(BG_MATTE, Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
		btn.add_theme_stylebox_override("hover", make_button_style(BG_MATTE_HOVER, AMBER_ACCENT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("pressed", make_button_style(BG_MATTE_ACTIVE, AMBER_SOFT, 0, 0, 2, 2))
		btn.add_theme_stylebox_override("focus", make_button_style(BG_MATTE_HOVER, AMBER_ACCENT, 0, 0, 2, 2))
		btn.add_theme_color_override("font_color", TEXT_SOFT)
		btn.add_theme_color_override("font_hover_color", HOLO_WHITE)
		btn.add_theme_color_override("font_pressed_color", HOLO_WHITE)
		btn.add_theme_color_override("font_focus_color", HOLO_WHITE)
	btn.add_theme_stylebox_override("disabled", make_button_style(Color(0.024, 0.028, 0.036, 0.58), Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
	btn.add_theme_color_override("font_disabled_color", Color(0.46, 0.48, 0.52, 0.65))


static func build_theme() -> Theme:
	var th := Theme.new()

	# Base borderless matte panel styling (Operation Skyhook)
	th.set_stylebox("panel", "PanelContainer", make_panel_style(AMBER_ACCENT, 0.80, 0, 0, 2))
	th.set_stylebox("panel", "Panel", make_panel_style(AMBER_ACCENT, 0.80, 0, 0, 2))

	# Buttons: borderless dark matte, 2px warm-amber left accent bar on hover/focus
	th.set_stylebox("normal", "Button", make_button_style(BG_MATTE, Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
	th.set_stylebox("hover", "Button", make_button_style(BG_MATTE_HOVER, AMBER_ACCENT, 0, 0, 2, 2))
	th.set_stylebox("pressed", "Button", make_button_style(BG_MATTE_ACTIVE, AMBER_SOFT, 0, 0, 2, 2))
	th.set_stylebox("focus", "Button", make_button_style(BG_MATTE_HOVER, AMBER_ACCENT, 0, 0, 2, 2))
	th.set_stylebox("disabled", "Button", make_button_style(Color(0.024, 0.028, 0.036, 0.58), Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
	th.set_color("font_color", "Button", TEXT_SOFT)
	th.set_color("font_hover_color", "Button", HOLO_WHITE)
	th.set_color("font_pressed_color", "Button", HOLO_WHITE)
	th.set_color("font_focus_color", "Button", HOLO_WHITE)
	th.set_color("font_disabled_color", "Button", Color(0.46, 0.48, 0.52, 0.65))

	# LineEdit: borderless dark matte, 2px left+bottom warm-amber accent on focus
	var le_n := make_button_style(Color(0.024, 0.028, 0.036, 0.90), Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0)
	var le_f := make_button_style(Color(0.068, 0.078, 0.092, 0.95), AMBER_ACCENT, 0, 0, 2, 2)
	le_f.border_width_bottom = 2
	th.set_stylebox("normal", "LineEdit", le_n)
	th.set_stylebox("focus", "LineEdit", le_f)
	th.set_stylebox("read_only", "LineEdit", make_button_style(Color(0.024, 0.028, 0.036, 0.60), Color(0.0, 0.0, 0.0, 0.0), 0, 0, 2, 0))
	th.set_color("font_color", "LineEdit", HOLO_WHITE)
	th.set_color("font_placeholder_color", "LineEdit", TEXT_MUTED)
	th.set_color("caret_color", "LineEdit", AMBER_SOFT)
	th.set_color("selection_color", "LineEdit", Color(AMBER_ACCENT.r, AMBER_ACCENT.g, AMBER_ACCENT.b, 0.36))

	# ScrollContainer & matte warm slate-amber ScrollBars (zero cobalt blue)
	var empty_sb := StyleBoxEmpty.new()
	th.set_stylebox("panel", "ScrollContainer", empty_sb)
	var sb_track := StyleBoxFlat.new()
	sb_track.bg_color = Color(0.020, 0.024, 0.030, 0.72)
	sb_track.corner_radius_top_left = 2
	sb_track.corner_radius_top_right = 2
	sb_track.corner_radius_bottom_left = 2
	sb_track.corner_radius_bottom_right = 2
	sb_track.content_margin_left = 3
	sb_track.content_margin_right = 3
	var sb_grab := StyleBoxFlat.new()
	sb_grab.bg_color = Color(0.56, 0.45, 0.30, 0.72)
	sb_grab.corner_radius_top_left = 2
	sb_grab.corner_radius_top_right = 2
	sb_grab.corner_radius_bottom_left = 2
	sb_grab.corner_radius_bottom_right = 2
	var sb_grab_hi := StyleBoxFlat.new()
	sb_grab_hi.bg_color = Color(AMBER_ACCENT.r, AMBER_ACCENT.g, AMBER_ACCENT.b, 0.92)
	sb_grab_hi.corner_radius_top_left = 2
	sb_grab_hi.corner_radius_top_right = 2
	sb_grab_hi.corner_radius_bottom_left = 2
	sb_grab_hi.corner_radius_bottom_right = 2
	for cls_name in ["VScrollBar", "HScrollBar"]:
		th.set_stylebox("scroll", cls_name, sb_track)
		th.set_stylebox("grabber", cls_name, sb_grab)
		th.set_stylebox("grabber_highlight", cls_name, sb_grab_hi)
		th.set_stylebox("grabber_pressed", cls_name, sb_grab_hi)

	# Labels & subtle translucent white hairlines
	th.set_color("font_color", "Label", HOLO_WHITE)
	var sep_sb := StyleBoxLine.new()
	sep_sb.color = HAIRLINE_WHITE
	sep_sb.thickness = 1
	th.set_stylebox("separator", "HSeparator", sep_sb)
	var vsep_sb := StyleBoxLine.new()
	vsep_sb.color = HAIRLINE_WHITE
	vsep_sb.thickness = 1
	vsep_sb.vertical = true
	th.set_stylebox("separator", "VSeparator", vsep_sb)

	# ProgressBar: borderless dark matte background, warm amber fill
	var pb_bg := StyleBoxFlat.new()
	pb_bg.bg_color = Color(0.026, 0.032, 0.042, 0.88)
	pb_bg.border_width_left = 0
	pb_bg.border_width_right = 0
	pb_bg.border_width_top = 0
	pb_bg.border_width_bottom = 0
	pb_bg.corner_radius_top_left = 2
	pb_bg.corner_radius_top_right = 2
	pb_bg.corner_radius_bottom_left = 2
	pb_bg.corner_radius_bottom_right = 2
	var pb_fill := StyleBoxFlat.new()
	pb_fill.bg_color = AMBER_ACCENT
	pb_fill.corner_radius_top_left = 2
	pb_fill.corner_radius_top_right = 2
	pb_fill.corner_radius_bottom_left = 2
	pb_fill.corner_radius_bottom_right = 2
	th.set_stylebox("background", "ProgressBar", pb_bg)
	th.set_stylebox("fill", "ProgressBar", pb_fill)

	# CheckButton & OptionButton / PopupMenu
	th.set_stylebox("panel", "PopupMenu", make_panel_style(AMBER_ACCENT, 0.94, 0, 0, 2))
	th.set_color("font_color", "PopupMenu", TEXT_SOFT)
	th.set_color("font_hover_color", "PopupMenu", HOLO_WHITE)
	th.set_stylebox("hover", "PopupMenu", make_button_style(BG_MATTE_HOVER, AMBER_ACCENT, 0, 0, 2, 2))
	th.set_color("font_color", "CheckButton", TEXT_SOFT)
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


static func draw_omega_emblem(c: CanvasItem, center: Vector2, radius: float, col: Color, lw: float = 2.0) -> void:
	if c == null or radius <= 1.0:
		return
	# Stylized Greek capital Omega opening cleanly at the bottom (Y-down screen coords: PI*0.5 = DOWN).
	var start_a: float = PI * 0.68
	var end_a: float = PI * 2.32
	var p_l: Vector2 = center + Vector2(cos(start_a) * radius, sin(start_a) * radius)
	var p_r: Vector2 = center + Vector2(cos(end_a) * radius, sin(end_a) * radius)
	var base_y: float = center.y + radius * 1.04
	var left_leg := PackedVector2Array([
		p_l,
		Vector2(center.x - radius * 0.40, base_y),
		Vector2(center.x - radius * 1.02, base_y),
	])
	var right_leg := PackedVector2Array([
		p_r,
		Vector2(center.x + radius * 0.40, base_y),
		Vector2(center.x + radius * 1.02, base_y),
	])
	var glow_outer: Color = Color(col.r, col.g, col.b, col.a * 0.16)
	var glow_inner: Color = Color(col.r, col.g, col.b, col.a * 0.34)
	var core: Color = col.lerp(HOLO_WHITE, 0.24)
	core.a = col.a

	# Soft translucent outer glow pass underneath
	c.draw_arc(center, radius, start_a, end_a, 32, glow_outer, lw + 4.0, true)
	c.draw_polyline(left_leg, glow_outer, lw + 4.0, true)
	c.draw_polyline(right_leg, glow_outer, lw + 4.0, true)
	c.draw_arc(center, radius, start_a, end_a, 32, glow_inner, lw + 1.8, true)
	c.draw_polyline(left_leg, glow_inner, lw + 1.8, true)
	c.draw_polyline(right_leg, glow_inner, lw + 1.8, true)

	# Crisp core Omega stroke
	c.draw_arc(center, radius, start_a, end_a, 32, core, lw, true)
	c.draw_polyline(left_leg, core, lw, true)
	c.draw_polyline(right_leg, core, lw, true)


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


static func draw_hud_icon(c: CanvasItem, kind: String, center: Vector2, r: float, col: Color, state: int = 0) -> void:
	if c == null or r <= 1.0:
		return
	var lw: float = maxf(1.3, r * 0.17)
	match kind:
		"cam_far":
			# Wide rear chase brackets + compact delta starfighter silhouette
			c.draw_arc(center, r * 0.98, PI * 0.72, PI * 1.28, 12, col, lw * 0.95, true)
			c.draw_arc(center, r * 0.98, -PI * 0.28, PI * 0.28, 12, col, lw * 0.95, true)
			var sf_poly := PackedVector2Array([
				center + Vector2(0.0, -r * 0.56),
				center + Vector2(r * 0.52, r * 0.44),
				center + Vector2(0.0, r * 0.20),
				center + Vector2(-r * 0.52, r * 0.44),
			])
			c.draw_colored_polygon(sf_poly, col)
		"cam_near":
			# Tight corner brackets + larger delta starfighter
			var bk: float = r * 0.92
			var bl: float = r * 0.34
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
			# Curved cockpit canopy visor arch + tiny boresight dot
			c.draw_arc(center + Vector2(0.0, r * 0.32), r * 0.88, PI * 1.12, PI * 1.88, 18, col, lw * 1.05, true)
			c.draw_line(center + Vector2(-r * 0.82, r * 0.16), center + Vector2(-r * 0.54, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(r * 0.82, r * 0.16), center + Vector2(r * 0.54, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(-r * 0.58, r * 0.60), center + Vector2(r * 0.58, r * 0.60), col, lw, true)
			c.draw_line(center + Vector2(-r * 0.28, -r * 0.50), center + Vector2(-r * 0.48, r * 0.56), col, lw * 0.72, true)
			c.draw_line(center + Vector2(r * 0.28, -r * 0.50), center + Vector2(r * 0.48, r * 0.56), col, lw * 0.72, true)
			c.draw_circle(center + Vector2(0.0, r * 0.04), maxf(1.4, r * 0.16), col)
		"pause":
			var bw: float = maxf(2.6, r * 0.34)
			var bh: float = r * 1.38
			var gx: float = r * 0.26
			c.draw_rect(Rect2(center.x - gx - bw, center.y - bh * 0.5, bw, bh), col, true)
			c.draw_rect(Rect2(center.x + gx, center.y - bh * 0.5, bw, bh), col, true)
		"map":
			# Planet globe + meridian cross + tilted orbital ring
			var pr: float = r * 0.62
			c.draw_arc(center, pr, 0.0, TAU, 24, col, lw, true)
			c.draw_line(center + Vector2(0.0, -pr), center + Vector2(0.0, pr), Color(col.r, col.g, col.b, col.a * 0.62), lw * 0.7, true)
			c.draw_line(center + Vector2(-pr, 0.0), center + Vector2(pr, 0.0), Color(col.r, col.g, col.b, col.a * 0.62), lw * 0.7, true)
			var ring_pts := PackedVector2Array()
			for i in range(25):
				var a: float = (float(i) / 24.0) * TAU
				var lx: float = cos(a) * r * 1.06
				var ly: float = sin(a) * r * 0.36
				ring_pts.append(center + Vector2(lx * 0.90 - ly * 0.44, lx * 0.44 + ly * 0.90))
			c.draw_polyline(ring_pts, col, lw * 0.95, true)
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
			c.draw_line(center + Vector2(-r * 0.92, r * 0.62), center + Vector2(r * 0.92, r * 0.62), col, lw * 0.8, true)
			var ship_d := PackedVector2Array([
				center + Vector2(0.0, -r * 0.26),
				center + Vector2(r * 0.42, r * 0.34),
				center + Vector2(0.0, r * 0.14),
				center + Vector2(-r * 0.42, r * 0.34),
			])
			c.draw_colored_polygon(ship_d, col)
		"fire":
			c.draw_arc(center, r * 0.66, 0.0, TAU, 24, col, lw, true)
			c.draw_line(center + Vector2(-r * 1.02, 0.0), center + Vector2(-r * 0.36, 0.0), col, lw, true)
			c.draw_line(center + Vector2(r * 0.36, 0.0), center + Vector2(r * 1.02, 0.0), col, lw, true)
			c.draw_line(center + Vector2(0.0, -r * 1.02), center + Vector2(0.0, -r * 0.36), col, lw, true)
			c.draw_line(center + Vector2(0.0, r * 0.36), center + Vector2(0.0, r * 1.02), col, lw, true)
			c.draw_circle(center, maxf(1.6, r * 0.20), col)
		"overheat":
			# Warning flame triangle + vertical vent bars
			var tri := PackedVector2Array([
				center + Vector2(0.0, -r * 0.86),
				center + Vector2(r * 0.88, r * 0.72),
				center + Vector2(-r * 0.88, r * 0.72),
				center + Vector2(0.0, -r * 0.86),
			])
			c.draw_polyline(tri, col, lw, true)
			c.draw_line(center + Vector2(0.0, -r * 0.24), center + Vector2(0.0, r * 0.26), col, lw * 1.15, true)
			c.draw_circle(center + Vector2(0.0, r * 0.48), maxf(1.3, r * 0.13), col)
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
			c.draw_polyline(body, col, lw * 0.95, true)
			c.draw_circle(center + Vector2(0.0, -r * 0.20), maxf(1.5, r * 0.19), col)
		"beam":
			# Focused lance beam + flanking energy chevrons
			c.draw_rect(Rect2(center.x - r * 0.18, center.y - r * 0.90, r * 0.36, r * 1.80), col, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.78, -r * 0.12), center + Vector2(-r * 0.44, -r * 0.56), center + Vector2(-r * 0.78, -r * 0.82)]), col, lw * 0.85, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(r * 0.78, -r * 0.12), center + Vector2(r * 0.44, -r * 0.56), center + Vector2(r * 0.78, -r * 0.82)]), col, lw * 0.85, true)
			c.draw_line(center + Vector2(-r * 0.64, r * 0.64), center + Vector2(r * 0.64, r * 0.64), col, lw * 0.9, true)
		"seismic":
			# Concentric shockwave rings + horizontal sonic charge line
			c.draw_arc(center, r * 0.92, 0.0, TAU, 24, Color(col.r, col.g, col.b, col.a * 0.65), lw * 0.85, true)
			c.draw_arc(center, r * 0.56, 0.0, TAU, 20, col, lw, true)
			c.draw_line(center + Vector2(-r * 1.02, 0.0), center + Vector2(r * 1.02, 0.0), col, lw * 1.1, true)
			c.draw_circle(center, maxf(1.8, r * 0.22), col)
		"boost":
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.68, r * 0.12), center + Vector2(0.0, -r * 0.66), center + Vector2(r * 0.68, r * 0.12)]), col, lw * 1.15, true)
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.68, r * 0.70), center + Vector2(0.0, -r * 0.08), center + Vector2(r * 0.68, r * 0.70)]), col, lw * 1.05, true)
		"repair":
			var cw: float = maxf(2.4, r * 0.44)
			var ch: float = r * 1.48
			c.draw_rect(Rect2(center.x - cw * 0.5, center.y - ch * 0.5, cw, ch), col, true)
			c.draw_rect(Rect2(center.x - ch * 0.5, center.y - cw * 0.5, ch, cw), col, true)
		"rapid":
			# Three staggered high-rate-of-fire bolt streaks
			var rw: float = maxf(2.0, r * 0.26)
			c.draw_rect(Rect2(center.x - r * 0.66 - rw * 0.5, center.y - r * 0.46, rw, r * 1.10), col, true)
			c.draw_rect(Rect2(center.x - rw * 0.5, center.y - r * 0.86, rw, r * 1.38), col, true)
			c.draw_rect(Rect2(center.x + r * 0.66 - rw * 0.5, center.y - r * 0.30, rw, r * 1.06), col, true)
		"link":
			# 1 = single bar, 2 = dual linked bars, 4 = quad linked bars
			var cnt: int = 1 if state <= 0 else (2 if state == 1 else 4)
			var bar_w: float = maxf(1.8, r * (0.28 if cnt <= 2 else 0.18))
			var bh_l: float = r * 1.24
			if cnt == 1:
				c.draw_rect(Rect2(center.x - bar_w * 0.5, center.y - bh_l * 0.5, bar_w, bh_l), col, true)
			elif cnt == 2:
				var dx2: float = r * 0.42
				c.draw_rect(Rect2(center.x - dx2 - bar_w * 0.5, center.y - bh_l * 0.5, bar_w, bh_l), col, true)
				c.draw_rect(Rect2(center.x + dx2 - bar_w * 0.5, center.y - bh_l * 0.5, bar_w, bh_l), col, true)
				c.draw_line(center + Vector2(-dx2, 0.0), center + Vector2(dx2, 0.0), col, maxf(1.2, lw * 0.75), true)
			else:
				var xs: Array[float] = [-r * 0.72, -r * 0.24, r * 0.24, r * 0.72]
				for xo in xs:
					c.draw_rect(Rect2(center.x + xo - bar_w * 0.5, center.y - bh_l * 0.5, bar_w, bh_l), col, true)
				c.draw_line(center + Vector2(-r * 0.72, 0.0), center + Vector2(r * 0.72, 0.0), col, maxf(1.2, lw * 0.72), true)
		"lights":
			# Headlamp dome + 3 forward beams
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
				c.draw_polyline(dome, col, lw * 0.9, true)
			var beam_a: float = 1.0 if state > 0 else 0.48
			var bcol := Color(col.r, col.g, col.b, col.a * beam_a)
			c.draw_line(center + Vector2(r * 0.12, -r * 0.30), center + Vector2(r * 0.88, -r * 0.52), bcol, lw * 0.9, true)
			c.draw_line(center + Vector2(r * 0.14, 0.0), center + Vector2(r * 0.94, 0.0), bcol, lw * 0.9, true)
			c.draw_line(center + Vector2(r * 0.12, r * 0.30), center + Vector2(r * 0.88, r * 0.52), bcol, lw * 0.9, true)
		"zoom":
			var lens_c := center + Vector2(-r * 0.14, -r * 0.14)
			var lr: float = r * 0.58
			c.draw_arc(lens_c, lr, 0.0, TAU, 20, col, lw, true)
			c.draw_line(lens_c + Vector2(-lr * 0.46, 0.0), lens_c + Vector2(lr * 0.46, 0.0), col, lw * 0.72, true)
			c.draw_line(lens_c + Vector2(0.0, -lr * 0.46), lens_c + Vector2(0.0, lr * 0.46), col, lw * 0.72, true)
			c.draw_line(lens_c + Vector2(lr * 0.68, lr * 0.68), center + Vector2(r * 0.86, r * 0.86), col, lw * 1.25, true)
		"orbit":
			# 270-deg circular orbit arc + arrowhead + center dot
			c.draw_arc(center, r * 0.76, -PI * 0.28, PI * 1.25, 22, col, lw, true)
			var tip := center + Vector2(cos(-PI * 0.28), sin(-PI * 0.28)) * (r * 0.76)
			c.draw_polyline(PackedVector2Array([tip + Vector2(-r * 0.36, -r * 0.12), tip, tip + Vector2(-r * 0.06, -r * 0.40)]), col, lw * 0.95, true)
			c.draw_circle(center, maxf(1.6, r * 0.22), col)
		"wings":
			if state == 0:
				# Open X-foil crossed wings
				c.draw_line(center + Vector2(-r * 0.84, -r * 0.56), center + Vector2(r * 0.84, r * 0.56), col, lw * 1.15, true)
				c.draw_line(center + Vector2(-r * 0.84, r * 0.56), center + Vector2(r * 0.84, -r * 0.56), col, lw * 1.15, true)
				c.draw_circle(center, maxf(1.8, r * 0.26), col)
			else:
				# Folded sleek horizontal wings
				c.draw_line(center + Vector2(-r * 0.90, -r * 0.14), center + Vector2(r * 0.90, -r * 0.14), col, lw * 1.1, true)
				c.draw_line(center + Vector2(-r * 0.90, r * 0.14), center + Vector2(r * 0.90, r * 0.14), col, lw * 1.1, true)
				c.draw_circle(center, maxf(1.8, r * 0.26), col)
		"walker":
			if state == 0:
				# Droid walker stance silhouette
				c.draw_rect(Rect2(center.x - r * 0.34, center.y - r * 0.62, r * 0.68, r * 0.52), col, true)
				c.draw_line(center + Vector2(-r * 0.24, -r * 0.14), center + Vector2(-r * 0.68, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(r * 0.24, -r * 0.14), center + Vector2(r * 0.68, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(-r * 0.86, r * 0.66), center + Vector2(-r * 0.44, r * 0.66), col, lw, true)
				c.draw_line(center + Vector2(r * 0.44, r * 0.66), center + Vector2(r * 0.86, r * 0.66), col, lw, true)
			else:
				# Takeoff upward chevron
				c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.62, r * 0.24), center + Vector2(0.0, -r * 0.64), center + Vector2(r * 0.62, r * 0.24)]), col, lw * 1.1, true)
				c.draw_line(center + Vector2(-r * 0.52, r * 0.60), center + Vector2(r * 0.52, r * 0.60), col, lw, true)
		"throttle":
			c.draw_polyline(PackedVector2Array([center + Vector2(-r * 0.72, r * 0.42), center + Vector2(0.0, -r * 0.52), center + Vector2(r * 0.72, r * 0.42)]), col, lw * 1.1, true)
		"aim":
			c.draw_arc(center, r * 0.58, 0.0, TAU, 18, col, lw * 0.9, true)
			c.draw_line(center + Vector2(-r * 0.92, 0.0), center + Vector2(-r * 0.34, 0.0), col, lw * 0.85, true)
			c.draw_line(center + Vector2(r * 0.34, 0.0), center + Vector2(r * 0.92, 0.0), col, lw * 0.85, true)
			c.draw_line(center + Vector2(0.0, -r * 0.92), center + Vector2(0.0, -r * 0.34), col, lw * 0.85, true)
			c.draw_line(center + Vector2(0.0, r * 0.34), center + Vector2(0.0, r * 0.92), col, lw * 0.85, true)
			if state > 0:
				var d := PackedVector2Array([
					center + Vector2(0.0, -r * 1.06),
					center + Vector2(r * 1.06, 0.0),
					center + Vector2(0.0, r * 1.06),
					center + Vector2(-r * 1.06, 0.0),
					center + Vector2(0.0, -r * 1.06),
				])
				c.draw_polyline(d, col, lw * 0.72, true)
			c.draw_circle(center, maxf(1.2, r * 0.16), col)
		"lock":
			var ld := PackedVector2Array([
				center + Vector2(0.0, -r * 0.92),
				center + Vector2(r * 0.92, 0.0),
				center + Vector2(0.0, r * 0.92),
				center + Vector2(-r * 0.92, 0.0),
				center + Vector2(0.0, -r * 0.92),
			])
			c.draw_polyline(ld, col, lw * 1.05, true)
			c.draw_circle(center, maxf(1.4, r * 0.24), col)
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
			var dim_col := Color(col.r, col.g, col.b, col.a * 0.72)
			var spk_off := PackedVector2Array([
				center + Vector2(-r * 0.82, -r * 0.28),
				center + Vector2(-r * 0.44, -r * 0.28),
				center + Vector2(-r * 0.02, -r * 0.68),
				center + Vector2(-r * 0.02, r * 0.68),
				center + Vector2(-r * 0.44, r * 0.28),
				center + Vector2(-r * 0.82, r * 0.28),
			])
			c.draw_colored_polygon(spk_off, dim_col)
			c.draw_line(center + Vector2(-r * 0.88, -r * 0.74), center + Vector2(r * 0.08, r * 0.78), Color(col.r, col.g, col.b, col.a * 0.55), lw * 1.0, true)
			c.draw_line(center + Vector2(r * 0.22, -r * 0.34), center + Vector2(r * 0.86, r * 0.34), ALERT_RED, lw * 1.2, true)
			c.draw_line(center + Vector2(r * 0.86, -r * 0.34), center + Vector2(r * 0.22, r * 0.34), ALERT_RED, lw * 1.2, true)
		_:
			c.draw_arc(center, r * 0.56, 0.0, TAU, 16, col, lw, true)
