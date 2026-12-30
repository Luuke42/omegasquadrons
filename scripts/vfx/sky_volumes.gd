extends Node3D

# The weather of a planet map on the desktop: ray-marched clouds with rain veils, dust, light shafts and cloud
# shadows. It answers the same calls as volumetric_cloud_deck.gd, which still serves phones and VR.
# This node works out the values of a frame, sky_volumes_fx.gd draws them, sky_recipes.gd holds the maps.
# For directors: set_weather(cover, rain), flash(place, strength, colour), wind, dust_gain. Strictly 7-bit ASCII.

const _FX := preload("res://scripts/vfx/sky_volumes_fx.gd")
const _Recipes := preload("res://scripts/vfx/sky_recipes.gd")
const _Compositor := preload("res://scripts/vfx/bf2_compositor_fx.gd")

const CLOSING_FROM: float = 640.0    # on the way to space the layer closes between these heights of the camera
const CLOSING_TO: float = 1000.0
const HEAVY_RAIN: float = 0.0007     # rain veils of set_weather(..., 1.0), share of the light per metre
const NOWHERE: float = -1.0e6        # height of the sea on maps without one
const GLOOM_COVER: float = 0.94      # from here on the clouds are closed for the light
const STEPS: Dictionary = {"ultra": 72.0, "high": 56.0, "balanced": 44.0}   # samples along the longest rays

static var _failed: bool = false     # the effect does not run on this graphics card

var wind: Vector2 = Vector2(12.0, 5.0)   # metres per second, the way the air moves (x, z)
var dust_gain: float = 1.0               # gusts of a sandstorm or blizzard

var _fx: CompositorEffect = null
var _world_env: WorldEnvironment = null
var _key_sun: DirectionalLight3D = null
var _theater: String = ""
var _r: Dictionary = {}
var _steps: float = 72.0
var _sun_dir: Vector3 = Vector3(-0.42, 0.34, -0.84).normalized()
var _sun_light: Vector3 = Vector3(2.5, 2.4, 2.2)
var _sky_light: Vector3 = Vector3(0.2, 0.3, 0.5)
var _time: float = 0.0
var _offset: Vector2 = Vector2.ZERO
var _dust_offset: Vector2 = Vector2.ZERO
var _cover: float = 0.5
var _cover_goal: float = 0.5
var _rain: float = 0.0
var _rain_goal: float = 0.0
var _directed: bool = false
var _flash: float = 0.0
var _flash_pos: Vector3 = Vector3(-200.0, 700.0, -1800.0)
var _flash_col: Color = Color(0.62, 0.80, 1.0)
var _mist: float = 0.0
var _gloom: float = 0.0
var _gloom_set: float = -1.0
var _sea_y: float = NOWHERE
var _sea_top: float = NOWHERE


# Can be asked before there is a compositor. BF2CompositorFX takes it away on phones, without Vulkan and in tests
# without a window.
static func is_wanted(theater: String, in_vr: bool, mobile: bool) -> bool:
	if _failed or in_vr or not _Recipes.has(theater):
		return false
	return not _Compositor._is_environment_blocked(mobile)


# The effect in the compositor of this map. Maps without clouds use it too: it keeps the stars sharp under TAA.
static func attach_effect(world_env: WorldEnvironment) -> CompositorEffect:
	if _failed or world_env == null or world_env.compositor == null:
		return null
	var list: Array[CompositorEffect] = world_env.compositor.compositor_effects
	for e in list:
		if e != null and e.get_script() == _FX:
			return e
	var fx: CompositorEffect = _FX.new()
	list.push_front(fx)
	world_env.compositor.compositor_effects = list
	return fx


func attach(world_env: WorldEnvironment, key_sun: DirectionalLight3D) -> void:
	_world_env = world_env
	_key_sun = key_sun
	_fx = attach_effect(world_env)
	if _fx != null:
		_fx.set("prepare", true)


func setup(theater_id: String, sun_dir: Vector3, quality_mode: String = "ultra", _mobile_mode: bool = false, _vr_mode: bool = false, prof: Dictionary = {}) -> void:
	var again: bool = theater_id.strip_edges().to_lower() == _theater
	_theater = theater_id.strip_edges().to_lower()
	_r = _Recipes.get_recipe(_theater)
	if sun_dir.length_squared() > 0.0001:
		_sun_dir = sun_dir.normalized()
	if not again: # a new graphics mode keeps the weather of the battle
		wind = _r["wind"] as Vector2
		_cover = float(_r["cover"])
		_cover_goal = _cover
		_rain = float(_r["rain"])
		_rain_goal = _rain
	var c: Color
	if _r.has("sky"):
		c = _r["sky"] as Color
	else:
		var zenith: Color = (prof.get("zenith_col", Color(0.10, 0.30, 0.68)) as Color).srgb_to_linear()
		var middle: Color = (prof.get("mid_col", Color(0.28, 0.55, 0.88)) as Color).srgb_to_linear()
		var horizon: Color = (prof.get("horizon_col", Color(0.70, 0.84, 0.95)) as Color).srgb_to_linear()
		c = zenith * 0.45 + middle * 0.45 + horizon * 0.10
	_sky_light = _vec(c) * float(prof.get("sky_gain", 0.88)) * float(_r["sky_gain"])
	_steps = float(STEPS.get(quality_mode.strip_edges().to_lower(), 72.0))
	_gloom_set = -1.0 # a changed graphics mode comes with a new sky


# cover: 0 = clear sky, 1 = closed. rain: 0 = dry, 1 = downpour. The weather follows within a few seconds.
func set_weather(cover: float, rain: float) -> void:
	_directed = true
	_cover_goal = clampf(cover, 0.0, 1.0)
	_rain_goal = clampf(rain, 0.0, 1.0) * HEAVY_RAIN


# x: cover, y: rain, both 0 to 1 as in set_weather
func get_weather() -> Vector2:
	return Vector2(clampf(_cover, 0.0, 1.0), clampf(_rain / HEAVY_RAIN, 0.0, 1.0))


# How far the clouds have closed beyond the usual weather of the map: haze, ambient light and the sky behind the
# clouds turn dim and grey with it. Above the clouds the sky stays bright.
func get_gloom() -> float:
	return _gloom


# The calm height of a sea that mirrors these clouds, and the height of its highest crests
func set_sea(level: float, top: float) -> void:
	_sea_y = level
	_sea_top = top
	if _fx != null:
		_fx.set("prepare_sea", true)


# What the sea needs to know of this sky, one frame old: the clouds as seen from the water and their shadow (pictures),
# "at" and "span" (place and width of the shadow, see get_sea_view() in sky_volumes_fx.gd), the direction to the sun and
# its light. Empty: nothing yet.
func get_sea_view() -> Dictionary:
	if _fx == null or _failed:
		return {}
	var v: Array = _fx.call("get_sea_view") as Array
	if v.size() != 3:
		return {}
	return {"clouds": v[0], "shade": v[1], "at": v[2], "span": _FX.SHADE_SPAN, "sun": _to_sun(), "light": _sun_light}


# Lightning or an explosion that lights the clouds from inside. It fades by itself.
func flash(place: Vector3, strength: float, colour: Color = Color(0.62, 0.80, 1.0)) -> void:
	if strength >= _flash:
		_flash = clampf(strength, 0.0, 3.0)
		_flash_pos = place
		_flash_col = colour


func set_lightning_flash(strength: float, world_pos: Vector3) -> void:
	flash(world_pos, strength)


func update_deck(delta: float, cam_pos: Vector3, player_pos: Vector3, atmo_blend: float = 1.0) -> float:
	if _fx == null or _r.is_empty():
		return 0.0
	if bool(_fx.get("broken")):
		_failed = true
		return 0.0
	var dt: float = clampf(delta, 0.0, 0.25)
	_time += dt
	_offset -= wind * dt
	_dust_offset -= wind * (float((_r["dust"] as Array)[6]) * dt)
	_flash = maxf(0.0, _flash - dt * maxf(_flash * 7.0, 0.8))
	_step_weather(dt)
	var air: float = clampf(atmo_blend, 0.0, 1.0)
	_step_gloom(cam_pos.y, air)
	if air <= 0.005:
		_mist = 0.0
		_fx.call("set_frame", PackedFloat32Array())
		return 0.0
	_fx.call("set_frame", _pack(cam_pos, player_pos, air))
	_mist = clampf((_fx.call("read_probe") as Vector4).x * air, 0.0, 1.0)
	return _mist


func is_broken() -> bool:
	return _failed


func sample_density_at(_world_pos: Vector3) -> float:
	return _mist


func get_wind_offset() -> Vector2:
	return _offset


func get_deck_bounds() -> Vector2:
	return Vector2(float(_r["base"]), float(_r["base"]) + float(_r["height"]))


func get_cloud_tint() -> Color:
	var v: Vector3 = _sky_light + _sun_light * 0.35
	var peak: float = maxf(0.05, maxf(v.x, maxf(v.y, v.z)))
	return Color(v.x / peak, v.y / peak, v.z / peak).linear_to_srgb()


func get_sun_tint() -> Color:
	var peak: float = maxf(0.05, maxf(_sun_light.x, maxf(_sun_light.y, _sun_light.z)))
	return Color(_sun_light.x / peak, _sun_light.y / peak, _sun_light.z / peak).linear_to_srgb()


# 0 tells the terrain that its painted cloud shadows are not needed: these clouds throw their own
func get_cover_scale() -> float:
	return 0.0


func _exit_tree() -> void:
	if _fx != null:
		_fx.call("set_frame", PackedFloat32Array())


func _step_weather(dt: float) -> void:
	var cycle: Array = _r["cycle"] as Array
	if not _directed and cycle.size() == 3:
		# starts in sunshine; the downpour fills about a quarter of the time
		var u: float = 0.5 - 0.5 * cos(TAU * (_time / float(cycle[0]) + 0.12))
		var storm: float = smoothstep(0.30, 0.88, u)
		_cover_goal = lerpf(float(_r["cover"]), float(cycle[1]), storm)
		_rain_goal = float(cycle[2]) * smoothstep(0.62, 1.0, storm)
	var k: float = 1.0 - exp(-dt * 0.35)
	_cover = lerpf(_cover, _cover_goal, k)
	_rain = lerpf(_rain, _rain_goal, k)


func _step_gloom(cam_y: float, air: float) -> void:
	var usual: float = float(_r["cover"])
	var closed: float = clampf((_cover - usual) / maxf(GLOOM_COVER - usual, 0.2), 0.0, 1.0)
	var room: float = clampf((1.0 - usual) / 0.58, 0.0, 1.0) # a map with dark skies has little left to lose
	_gloom = smoothstep(0.25, 1.0, closed) * room * air * (1.0 - smoothstep(CLOSING_FROM, CLOSING_TO, cam_y))
	if absf(_gloom - _gloom_set) < 0.002:
		return
	if _world_env == null or _world_env.environment == null or _world_env.environment.sky == null:
		return
	var sm: ShaderMaterial = _world_env.environment.sky.sky_material as ShaderMaterial
	if sm != null:
		sm.set_shader_parameter("gloom", _gloom)
		_gloom_set = _gloom


static func _vec(c: Color) -> Vector3:
	return Vector3(c.r, c.g, c.b)


# Starkiller drinks its sun: the sky turns to night while the map runs
func _daylight() -> float:
	if _theater != "starkiller_base" or _world_env == null or _world_env.environment == null or _world_env.environment.sky == null:
		return 1.0
	var sm: ShaderMaterial = _world_env.environment.sky.sky_material as ShaderMaterial
	if sm == null:
		return 1.0
	var t: Variant = sm.get_shader_parameter("starkiller_dark_t")
	return lerpf(1.0, 0.03, clampf(float(t), 0.0, 1.0)) if t != null else 1.0


func _to_sun() -> Vector3:
	return Vector3(_sun_dir.x, maxf(_sun_dir.y, 0.05), _sun_dir.z).normalized()


# The 40 rows of GLSL_HEAD in sky_volumes_fx.gd; rows 8, 20 to 23 and the end of row 26 are filled in there
func _pack(cam: Vector3, ship: Vector3, air: float) -> PackedFloat32Array:
	if _key_sun != null and is_instance_valid(_key_sun):
		_sun_dir = _key_sun.global_transform.basis.z.normalized()
		_sun_light = _vec(_key_sun.light_color.srgb_to_linear()) * _key_sun.light_energy
	var to_sun: Vector3 = _to_sun()
	var sun: Vector3 = _sun_light * float(_r["sun"]) * (1.0 - _gloom * 0.62)
	var sky: Vector3 = _sky_light * _daylight()
	if _gloom > 0.0: # a closed layer lets no blue through, below it everything is lit by grey cloud
		sky = sky.lerp(Vector3(0.94, 1.0, 1.06) * sky.dot(Vector3(0.2126, 0.7152, 0.0722)), _gloom * 0.75)

	var close: float = smoothstep(CLOSING_FROM, CLOSING_TO, cam.y)
	var base: float = float(_r["base"])
	var height: float = lerpf(float(_r["height"]), (float(_r["closed_top"]) - base) / 0.58, close)
	var cover: float = lerpf(_cover, 1.35, close)
	var ground: Vector3 = _vec((_r["ground"] as Color).srgb_to_linear())
	var below: Vector3 = ground * (sun * (to_sun.y * 0.55 * (1.0 - 0.6 * minf(cover, 1.0))) + sky * 0.5) + _vec(_r["glow"] as Color)

	var high: Array = _r["high"] as Array
	var dust: Array = _r["dust"] as Array
	var lane: Array = _r["lane"] as Array
	var eye: Array = _r["eye"] as Array
	var front: Array = _r["front"] as Array
	var side: Vector2 = (front[0] as Vector2).normalized()
	var clear: Array = _r["clear"] as Array
	var nowhere: Array = [0.0, -9999.0, 0.0, 1.0]
	var ball_a: Array = clear[0] if clear.size() > 0 else nowhere
	var ball_b: Array = clear[1] if clear.size() > 1 else nowhere
	var dust_col: Vector3 = _vec((_r["dust_col"] as Color).srgb_to_linear())
	var shade: Vector3 = Vector3.ONE.lerp(_vec(_r["shade"] as Color), air)
	var tint: Color = _r["tint"] as Color
	var lean: Vector2 = -wind.normalized() if wind.length_squared() > 0.01 else Vector2(1.0, 0.0)
	var flash_col: Vector3 = _vec(_flash_col.srgb_to_linear()) * 7.0

	return PackedFloat32Array([
		_time, float(_r["haze"]), float(_r["range"]), 0.0,
		to_sun.x, to_sun.y, to_sun.z, _flash,
		sun.x, sun.y, sun.z, 1.0 - clampf(cover * 1.1 - 0.05, 0.0, 0.92),
		sky.x, sky.y, sky.z, float(_r["beams"]) * air * (1.0 - _gloom * 0.78),
		below.x, below.y, below.z, 1.0 / float(_r["beam_len"]),
		base, height, cover, lerpf(float(_r["tall"]), 0.0, close),
		float(_r["thick"]) * air, 1.0 / float(_r["billow"]), 1.0 / float(_r["detail"]), float(_r["erode"]),
		_offset.x, _offset.y, float(_r["lean"]), 1.0 / float(_r["field"]),
		0.0, 0.0, 0.0, 0.0,
		float(high[0]), float(high[1]), float(high[2]) * air, 1.0 / float(high[3]),
		float(dust[0]), float(dust[1]), float(dust[2]) * dust_gain * air, 1.0 / float(dust[3]),
		dust_col.x, dust_col.y, dust_col.z, float(dust[4]),
		_dust_offset.x, _dust_offset.y, float(dust[5]), _rain * air,
		float(lane[0]) * (1.0 - close), float(lane[1]), float(_r["rise"]), float(_r["floor"]),
		float(eye[0]), float(eye[1]), float(eye[2]), float(eye[3]) * (1.0 - close),
		float(ball_a[0]), float(ball_a[1]), float(ball_a[2]), lerpf(float(ball_a[3]), 1.0, close),
		float(ball_b[0]), float(ball_b[1]), float(ball_b[2]), lerpf(float(ball_b[3]), 1.0, close),
		_flash_pos.x, _flash_pos.y, _flash_pos.z, tint.r,
		flash_col.x, flash_col.y, flash_col.z, tint.g,
		_steps, 10.0, 90.0, 0.008,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		shade.x, shade.y, shade.z, tint.b,
		ship.x, ship.y, ship.z, _sea_y,
		cam.x, cam.y, cam.z, 0.0,
		side.x, side.y, float(front[1]), 1.0 / maxf(float(front[2]), 1.0),
		float(front[3]) * (1.0 - close), _sea_top, lean.x, lean.y,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
		0.0, 0.0, 0.0, 0.0,
	])
