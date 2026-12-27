class_name StarWarsWipe
extends CanvasLayer

# Classic Star Wars cinematic film wipe transition (diagonal / horizontal / iris)
# with soft feathered edge, single one-way dark match-end wipe, and pre-cutscene
# pure-black curtain for zero-stutter GLB/shader warmup behind black.
# Compatible with both Forward+ and Mobile Vulkan. Strictly 7-bit ASCII.

const LAYER_TOP: int = 55
const LAYER_BACKDROP: int = 18

const MODE_NONE: int = 0
const MODE_WIPE_ROUNDTRIP: int = 1
const MODE_SINGLE_DARK_WIPE: int = 2
const MODE_SINGLE_DARK_CLEAR: int = 3
const MODE_BLACK_FADE_OUT: int = 4
const MODE_BLACK_PRE_CB: int = 5
const MODE_BLACK_HOLD: int = 6
const MODE_BLACK_FADE_IN: int = 7

const STAR_WARS_WIPE_SHADER := """
shader_type canvas_item;

uniform float progress = 0.0;
uniform int wipe_style = 0; // 0 = diagonal, 1 = horizontal, 2 = iris
uniform float feather = 0.075;
uniform vec4 fill_col : source_color = vec4(0.012, 0.020, 0.045, 1.0);
uniform vec4 rim_col : source_color = vec4(0.38, 0.80, 1.0, 1.0);

void fragment() {
	float d = 0.0;
	if (wipe_style == 0) {
		d = (UV.x * 0.72 + UV.y * 0.42) / 1.14;
	} else if (wipe_style == 1) {
		d = UV.x;
	} else {
		vec2 p = UV - vec2(0.5);
		p.x *= 1.55;
		d = length(p) / 0.92;
	}
	float edge = mix(-feather * 1.5, 1.0 + feather * 1.5, clamp(progress, 0.0, 1.0));
	float mask = 1.0 - smoothstep(edge - feather, edge + feather, d);
	float rim = exp(-pow((d - edge) / (feather * 0.65), 2.0)) * smoothstep(0.02, 0.08, progress) * (1.0 - smoothstep(0.92, 0.99, progress));
	vec3 col = mix(fill_col.rgb, rim_col.rgb, rim * 0.72);
	float a = clamp(mask + rim * 0.42, 0.0, 1.0);
	COLOR = vec4(col, a);
}
"""

var _rect: ColorRect = null
var _black_rect: ColorRect = null
var _mat: ShaderMaterial = null
var _mode: int = MODE_NONE
var _playing: bool = false
var _t: float = 0.0
var _dur: float = 0.85
var _clear_dur: float = 0.0
var _fade_in_dur: float = 0.42
var _fade_start_alpha: float = 0.0
var _hold_frames_left: int = 0
var _pre_cb_frames_left: int = 0
var _mid_fired: bool = false
var _on_mid: Callable = Callable()
var _on_black: Callable = Callable()
var _style_int: int = 0
var _preview_mode: bool = false

static func _smootherstep(u: float) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return c * c * c * (c * (c * 6.0 - 15.0) + 10.0)

func _ready() -> void:
	layer = LAYER_TOP
	_rect = ColorRect.new()
	_rect.name = "StarWarsWipeRect"
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_rect.color = Color.WHITE
	var sh := Shader.new()
	sh.code = STAR_WARS_WIPE_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	_mat.set_shader_parameter("progress", 0.0)
	_mat.set_shader_parameter("wipe_style", 0)
	_rect.material = _mat
	_rect.visible = false
	add_child(_rect)

	_black_rect = ColorRect.new()
	_black_rect.name = "CutsceneBlackCurtain"
	_black_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_black_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_black_rect.color = Color(0.0, 0.0, 0.0, 0.0)
	_black_rect.visible = false
	add_child(_black_rect)

func _style_to_int(style: String) -> int:
	if style == "horizontal":
		return 1
	if style == "iris":
		return 2
	return 0

func clear_instant() -> void:
	_preview_mode = false
	_playing = false
	_mode = MODE_NONE
	_t = 0.0
	_mid_fired = false
	_hold_frames_left = 0
	_pre_cb_frames_left = 0
	_on_mid = Callable()
	_on_black = Callable()
	layer = LAYER_TOP
	if _mat != null:
		_mat.set_shader_parameter("progress", 0.0)
	if _rect != null:
		_rect.modulate = Color(1.0, 1.0, 1.0, 1.0)
		_rect.visible = false
	if _black_rect != null:
		_black_rect.color = Color(0.0, 0.0, 0.0, 0.0)
		_black_rect.visible = false

func is_transitioning() -> bool:
	return _mode != MODE_NONE

func play_wipe(style: String = "diagonal", dur: float = 0.85, on_mid: Callable = Callable()) -> void:
	_preview_mode = false
	layer = LAYER_TOP
	_style_int = _style_to_int(style)
	_dur = maxf(0.25, dur)
	_t = 0.0
	_mid_fired = false
	_on_mid = on_mid
	_on_black = Callable()
	_mode = MODE_WIPE_ROUNDTRIP
	_playing = true
	if _black_rect != null:
		_black_rect.visible = false
		_black_rect.color.a = 0.0
	if _mat != null:
		_mat.set_shader_parameter("wipe_style", _style_int)
		_mat.set_shader_parameter("progress", 0.0)
	if _rect != null:
		_rect.modulate = Color(1.0, 1.0, 1.0, 1.0)
		_rect.visible = true

func play_single_dark_wipe(style: String = "diagonal", dur: float = 0.62, on_covered: Callable = Callable(), fade_clear_dur: float = 0.0) -> void:
	_preview_mode = false
	layer = LAYER_TOP
	_style_int = _style_to_int(style)
	_dur = maxf(0.18, dur)
	_clear_dur = maxf(0.0, fade_clear_dur)
	_t = 0.0
	_mid_fired = false
	_on_mid = on_covered
	_on_black = Callable()
	_mode = MODE_SINGLE_DARK_WIPE
	_playing = true
	if _black_rect != null:
		_black_rect.visible = false
		_black_rect.color.a = 0.0
	if _mat != null:
		_mat.set_shader_parameter("wipe_style", _style_int)
		_mat.set_shader_parameter("progress", 0.0)
	if _rect != null:
		_rect.modulate = Color(1.0, 1.0, 1.0, 1.0)
		_rect.visible = true

func fade_to_black_then(fade_out_dur: float, on_black: Callable, fade_in_dur: float = 0.42, hold_frames: int = 2) -> void:
	_preview_mode = false
	layer = LAYER_TOP
	_on_mid = Callable()
	_on_black = on_black
	_dur = maxf(0.0, fade_out_dur)
	_fade_in_dur = maxf(0.0, fade_in_dur)
	_hold_frames_left = maxi(2, hold_frames)
	_pre_cb_frames_left = 1
	_t = 0.0
	_playing = true
	if _rect != null:
		_rect.visible = false
	if _black_rect != null:
		_fade_start_alpha = _black_rect.color.a if _black_rect.visible else 0.0
		_black_rect.visible = true
		if _dur <= 0.001:
			_black_rect.color = Color(0.0, 0.0, 0.0, 1.0)
			_mode = MODE_BLACK_PRE_CB
		else:
			_black_rect.color = Color(0.0, 0.0, 0.0, _fade_start_alpha)
			_mode = MODE_BLACK_FADE_OUT
	else:
		_mode = MODE_BLACK_PRE_CB

func set_preview_wipe(progress: float, style: String = "diagonal") -> void:
	_preview_mode = true
	_playing = false
	_mode = MODE_NONE
	layer = LAYER_TOP
	_style_int = _style_to_int(style)
	if _black_rect != null:
		_black_rect.visible = false
		_black_rect.color.a = 0.0
	if _mat != null:
		_mat.set_shader_parameter("wipe_style", _style_int)
		_mat.set_shader_parameter("progress", clampf(progress, 0.0, 1.0))
	if _rect != null:
		_rect.modulate = Color(1.0, 1.0, 1.0, 1.0)
		_rect.visible = (progress > 0.001)

func _process(raw_delta: float) -> void:
	if _preview_mode or _mode == MODE_NONE:
		return
	var delta: float = minf(raw_delta, 0.05)

	if _mode == MODE_WIPE_ROUNDTRIP:
		_t += delta
		var u: float = clampf(_t / _dur, 0.0, 1.0)
		var p: float = _smootherstep(u * 2.0) if u <= 0.5 else _smootherstep((1.0 - u) * 2.0)
		if _mat != null:
			_mat.set_shader_parameter("progress", p)
		if not _mid_fired and u >= 0.5:
			_mid_fired = true
			if _on_mid.is_valid():
				_on_mid.call()
		if u >= 1.0:
			_playing = false
			_mode = MODE_NONE
			if _rect != null:
				_rect.visible = false
		return

	if _mode == MODE_SINGLE_DARK_WIPE:
		_t += delta
		var u_s: float = clampf(_t / _dur, 0.0, 1.0)
		var p_s: float = _smootherstep(u_s)
		if _mat != null:
			_mat.set_shader_parameter("progress", p_s)
		if u_s >= 1.0:
			if _mat != null:
				_mat.set_shader_parameter("progress", 1.0)
			if not _mid_fired:
				_mid_fired = true
				var cb := _on_mid
				_on_mid = Callable()
				if _clear_dur <= 0.001:
					# Drop wipe backdrop cleanly behind FlightHUD (layer 20) so Round Summary renders on top of dark fill!
					layer = LAYER_BACKDROP
				if cb.is_valid():
					cb.call()
			if _clear_dur > 0.001:
				_t = 0.0
				_mode = MODE_SINGLE_DARK_CLEAR
			else:
				_playing = false
				_mode = MODE_NONE
		return

	if _mode == MODE_SINGLE_DARK_CLEAR:
		_t += delta
		var u_c: float = clampf(_t / _clear_dur, 0.0, 1.0)
		var a_left: float = 1.0 - _smootherstep(u_c)
		if _rect != null:
			_rect.modulate = Color(1.0, 1.0, 1.0, a_left)
		if u_c >= 1.0:
			_playing = false
			_mode = MODE_NONE
			if _rect != null:
				_rect.visible = false
				_rect.modulate = Color(1.0, 1.0, 1.0, 1.0)
		return

	if _mode == MODE_BLACK_FADE_OUT:
		_t += delta
		var u_bo: float = clampf(_t / _dur, 0.0, 1.0)
		var a_bo: float = lerpf(_fade_start_alpha, 1.0, _smootherstep(u_bo))
		if _black_rect != null:
			_black_rect.color = Color(0.0, 0.0, 0.0, a_bo)
		if u_bo >= 1.0:
			if _black_rect != null:
				_black_rect.color = Color(0.0, 0.0, 0.0, 1.0)
			_mode = MODE_BLACK_PRE_CB
		return

	if _mode == MODE_BLACK_PRE_CB:
		# Present at least 1 pure-black frame on GPU before invoking heavy cutscene/GLB setup callback!
		if _pre_cb_frames_left > 0:
			_pre_cb_frames_left -= 1
			return
		var bcb := _on_black
		_on_black = Callable()
		_mode = MODE_BLACK_HOLD
		if bcb.is_valid():
			bcb.call()
		return

	if _mode == MODE_BLACK_HOLD:
		if _hold_frames_left > 0:
			_hold_frames_left -= 1
			return
		_t = 0.0
		if _fade_in_dur <= 0.001:
			_playing = false
			_mode = MODE_NONE
			if _black_rect != null:
				_black_rect.color = Color(0.0, 0.0, 0.0, 0.0)
				_black_rect.visible = false
		else:
			_mode = MODE_BLACK_FADE_IN
		return

	if _mode == MODE_BLACK_FADE_IN:
		_t += delta
		var u_bi: float = clampf(_t / _fade_in_dur, 0.0, 1.0)
		var a_bi: float = 1.0 - _smootherstep(u_bi)
		if _black_rect != null:
			_black_rect.color = Color(0.0, 0.0, 0.0, a_bi)
		if u_bi >= 1.0:
			_playing = false
			_mode = MODE_NONE
			if _black_rect != null:
				_black_rect.color = Color(0.0, 0.0, 0.0, 0.0)
				_black_rect.visible = false
