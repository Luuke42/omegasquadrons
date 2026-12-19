class_name StarWarsWipe
extends CanvasLayer

# Classic Star Wars cinematic film wipe transition (diagonal / horizontal / iris)
# with soft feathered edge and subtle golden-ice rim sheen.
# Compatible with both Forward+ and Mobile Vulkan. Strictly 7-bit ASCII.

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
var _mat: ShaderMaterial = null
var _playing: bool = false
var _t: float = 0.0
var _dur: float = 0.85
var _mid_fired: bool = false
var _on_mid: Callable = Callable()
var _style_int: int = 0
var _preview_mode: bool = false

func _ready() -> void:
	layer = 35
	_rect = ColorRect.new()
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

func _style_to_int(style: String) -> int:
	if style == "horizontal":
		return 1
	if style == "iris":
		return 2
	return 0

func play_wipe(style: String = "diagonal", dur: float = 0.85, on_mid: Callable = Callable()) -> void:
	_preview_mode = false
	_style_int = _style_to_int(style)
	_dur = maxf(0.25, dur)
	_t = 0.0
	_mid_fired = false
	_on_mid = on_mid
	_playing = true
	if _mat != null:
		_mat.set_shader_parameter("wipe_style", _style_int)
		_mat.set_shader_parameter("progress", 0.0)
	if _rect != null:
		_rect.visible = true

func set_preview_wipe(progress: float, style: String = "diagonal") -> void:
	_preview_mode = true
	_playing = false
	_style_int = _style_to_int(style)
	if _mat != null:
		_mat.set_shader_parameter("wipe_style", _style_int)
		_mat.set_shader_parameter("progress", clampf(progress, 0.0, 1.0))
	if _rect != null:
		_rect.visible = (progress > 0.001)

func _process(delta: float) -> void:
	if _preview_mode or not _playing:
		return
	_t += delta
	var u := clampf(_t / _dur, 0.0, 1.0)
	var p := u * 2.0 if u <= 0.5 else (1.0 - u) * 2.0
	if _mat != null:
		_mat.set_shader_parameter("progress", p)
	if not _mid_fired and u >= 0.5:
		_mid_fired = true
		if _on_mid.is_valid():
			_on_mid.call()
	if u >= 1.0:
		_playing = false
		if _rect != null:
			_rect.visible = false
