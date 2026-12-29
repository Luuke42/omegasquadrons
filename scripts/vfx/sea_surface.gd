extends MeshInstance3D

# The surface of the sea on desktop graphics: one still mesh whose rings of triangles get coarser with distance, moved
# in the shader by the long swell of WaterLightningFX and by the waves of sea_waves.gd. It is lit like any other
# surface, so sun, shadows, haze, reflections of ships and islands come from the engine. Strictly 7-bit ASCII.

const _Waves := preload("res://scripts/vfx/sea_waves.gd")

const RING_HALF: int = 48      # triangles from the middle to the edge of the finest ring
const RINGS: int = 11          # each ring twice as wide and twice as coarse as the one inside
const CENTRE_STEP: float = 32.0

# One entry for each sea. Lengths in metres, colours as on screen.
#   wind           direction the short waves run to (x, z), speed in m/s, length of the open water
#   tile           edge lengths of the three wave tiles; they must not be multiples of each other
#   k_from, k_to   wave numbers (TAU / length) each tile holds
#   swell          the longer waves, which ships touch: [length, height above the calm sea, degrees off the wind, phase]
#   swell_lean     how far their crests are pushed together
#   top            height of the highest crests
#   gain           factor on the height of the waves of each tile
#   lean, narrow   how sharp the crests get, how much the waves keep to the direction of the wind
#   foam           squeeze of the surface at which foam starts, how fast it covers, how fast it fades
#   ripples        mean square slope of what is smaller than the smallest tile holds
#   body, glow     light that comes back out of the deep water and light that shines through a crest
const SEAS: Dictionary = {
	"kamino": {
		"wind": [-0.92, 0.38, 22.0, 300000.0], "tile": [500.0, 65.0, 8.5],
		"k_from": [0.105, 0.58, 4.45], "k_to": [0.58, 4.45, 86.0], "gain": [1.15, 1.35, 1.5],
		"lean": 1.15, "narrow": 1.3, "foam": [0.86, 2.2, 0.20], "ripples": 0.020, "gusts": 0.45, "streaks": 0.8,
		"top": 18.0, "swell_lean": 1.12, "swell": [[430.0, 5.4, 8.0, 0.4], [331.0, 4.4, -14.0, 2.1], [262.0, 3.4, 22.0, 4.4], [205.0, 2.5, -5.0, 1.2],
			[158.0, 1.7, 31.0, 5.3], [124.0, 1.15, -26.0, 3.0], [96.0, 0.80, 12.0, 0.9], [73.0, 0.50, -38.0, 2.6]],
		"body": Color(0.190, 0.280, 0.300), "glow": Color(0.18, 0.44, 0.44),
	},
	"mon_cala": {
		"wind": [-0.92, 0.39, 8.0, 80000.0], "tile": [230.0, 30.0, 4.1],
		"k_from": [0.262, 1.26, 9.6], "k_to": [1.26, 9.6, 180.0], "gain": [1.15, 1.1, 1.15],
		"lean": 1.05, "narrow": 1.2, "foam": [0.70, 2.4, 0.35], "ripples": 0.008, "gusts": 0.35, "streaks": 0.0,
		"top": 3.0, "swell_lean": 0.90, "swell": [[165.0, 0.62, 24.0, 0.4], [122.0, 0.52, -11.0, 2.1], [95.0, 0.40, 13.0, 4.4], [71.0, 0.30, -31.0, 1.2],
			[55.0, 0.21, 4.0, 5.3], [43.0, 0.15, 37.0, 3.0], [34.0, 0.10, -19.0, 0.9], [27.0, 0.07, 16.0, 2.6]],
		"body": Color(0.035, 0.185, 0.275), "glow": Color(0.13, 0.60, 0.62),
	},
	"narkina_5": {
		"wind": [-0.92, 0.39, 4.6, 4000.0], "tile": [120.0, 17.0, 2.6],
		"k_from": [0.21, 2.4, 17.0], "k_to": [2.4, 17.0, 280.0], "gain": [0.8, 0.7, 0.7],
		"lean": 1.0, "narrow": 1.0, "foam": [0.55, 2.0, 0.6], "ripples": 0.002, "gusts": 0.95, "streaks": 0.0,
		"top": 0.8, "swell_lean": 0.50, "swell": [[62.0, 0.035, 9.0, 0.4], [47.0, 0.040, -17.0, 2.1], [36.0, 0.040, 26.0, 4.4], [31.0, 0.030, -8.0, 1.2]],
		"body": Color(0.055, 0.160, 0.200), "glow": Color(0.12, 0.45, 0.46),
	},
	"scarif": {
		"wind": [-0.92, 0.38, 6.8, 60000.0], "tile": [230.0, 30.0, 4.1],
		"k_from": [0.262, 1.26, 9.6], "k_to": [1.26, 9.6, 180.0], "gain": [1.0, 1.0, 1.05],
		"lean": 1.0, "narrow": 1.2, "foam": [0.68, 2.4, 0.4], "ripples": 0.007, "gusts": 0.35, "streaks": 0.0,
		"top": 2.2, "swell_lean": 0.85, "swell": [[142.0, 0.42, 25.0, 0.4], [108.0, 0.38, -10.0, 2.1], [83.0, 0.30, 12.0, 4.4], [64.0, 0.23, -30.0, 1.2],
			[50.0, 0.17, 5.0, 5.3], [40.0, 0.12, 38.0, 3.0], [32.0, 0.09, -20.0, 0.9], [26.5, 0.06, 15.0, 2.6]],
		"body": Color(0.045, 0.245, 0.330), "glow": Color(0.16, 0.68, 0.66),
	},
}

const SURFACE_SHADER: String = """
shader_type spatial;
render_mode specular_occlusion_disabled;

uniform sampler2DArray sea_move : filter_linear_mipmap, repeat_enable;
uniform sampler2DArray sea_slope : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D foam_lace : filter_linear_mipmap_anisotropic, repeat_enable, hint_default_black;

uniform bool own_camera = false;      // split screen: every picture finds the two places below for itself
uniform vec2 centre;                  // the mesh stands here, in steps
uniform vec2 focus;                   // the camera stands here
uniform vec3 tile = vec3(410.0, 53.0, 6.9);
uniform vec4 swell[8];                // long waves: direction, wave number, height
uniform vec4 swell_now[8];            // phase, lean, change of the phase per second
uniform int swells = 0;
uniform vec2 wind = vec2(0.8, 0.6);   // the way the short waves run
uniform float ripples = 0.012;        // mean square slope of all that is smaller than the smallest tile holds
uniform float gusts = 0.35;           // how much calm and ruffled patches differ
uniform float crest_foam = 1.0;
uniform float streaks = 0.0;          // foam drawn out by a storm
uniform float sea_time = 0.0;

uniform vec3 body : source_color = vec3(0.02, 0.14, 0.24);     // light that comes back out of deep water
uniform vec3 glow : source_color = vec3(0.10, 0.52, 0.52);     // light that shines through a crest
uniform vec3 foam_col : source_color = vec3(0.86, 0.89, 0.90);
uniform vec3 sun_dir = vec3(0.0, 1.0, 0.0);
uniform vec3 sun_light = vec3(1.0);   // linear
uniform float glow_gain = 1.0;

uniform sampler2D dome : filter_linear_mipmap, repeat_disable, hint_default_black; // the clouds as seen from the water
uniform float dome_on = 0.0;
uniform sampler2D cloud_shade : filter_linear, repeat_enable, hint_default_white;  // sunlight that comes through them
uniform vec4 shade_at;                // middle of that map (x, z), its width, height of the lower side of the clouds
uniform float shade_mean = 1.0;

varying vec2 flat_xz;                 // where a point would lie without waves
varying float crest_high;             // height above the calm water
varying float crest_foamy;            // foam that the swell left here
varying float sun_open;               // share of the sun that the clouds let through

// one half of all directions unfolded to a square, see GLSL_DOME in sky_volumes_fx.gd
vec4 mirrored_clouds(vec3 d, float rough) {
	d.y = max(d.y, 0.0);
	vec2 p = d.xz / (abs(d.x) + d.y + abs(d.z));
	vec4 c = textureLod(dome, vec2(p.x + p.y, p.x - p.y) * 0.5 + 0.5, rough * 5.5);
	return vec4(c.rgb / max(1.0 - c.a, 0.02), 1.0 - c.a);
}

void vertex() {
	vec2 eye = own_camera ? CAMERA_POSITION_WORLD.xz : focus;
	vec2 p = VERTEX.xz + (own_camera ? floor(eye / 32.0 + 0.5) * 32.0 : centre);
	flat_xz = p;
	float wide = max(1.0, distance(p, eye) / 24.0);
	vec3 move = vec3(0.0);
	float foam = 0.0;
	for (int i = 0; i < swells; i++) {
		vec4 w = swell[i];
		float keep = 1.0 - smoothstep(0.24, 0.60, wide * w.z / TAU);
		float turn = w.z * dot(w.xy, p) + swell_now[i].x;
		move += vec3(w.x * swell_now[i].y * cos(turn), sin(turn), w.y * swell_now[i].y * cos(turn)) * (w.w * keep);
	}
	// foam stays where a crest broke and thins out in the seconds after
	for (int n = 0; n < 4; n++) {
		float ago = float(n * n) * 0.55;
		float squeeze = 0.0;
		for (int i = 0; i < swells; i++) {
			vec4 w = swell[i];
			squeeze += w.w * w.z * swell_now[i].y * sin(w.z * dot(w.xy, p) + swell_now[i].x - swell_now[i].z * ago);
		}
		foam = max(foam, squeeze * exp(-ago * 0.26));
	}
	crest_foamy = foam;
	vec3 lod = log2(wide * 256.0 / tile) - 2.0;
	vec2 keep = 1.0 - smoothstep(vec2(3.0), vec2(5.5), lod.xy);
	move += textureLod(sea_move, vec3(p / tile.x, 0.0), max(lod.x, 0.0)).xyz * keep.x;
	move += textureLod(sea_move, vec3(p / tile.y, 1.0), max(lod.y, 0.0)).xyz * keep.y;
	crest_high = move.y;
	VERTEX = vec3(p.x, 0.0, p.y) + move;
	NORMAL = vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec3 eye = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
	float dist = length(VERTEX);
	vec2 px = dFdx(flat_xz);
	vec2 py = dFdy(flat_xz);

	// the swell, as far as a pixel can still show it
	vec2 s = vec2(0.0);
	vec3 bend = vec3(0.0);
	float lost = ripples;
	for (int i = 0; i < swells; i++) {
		vec4 w = swell[i];
		float turn = w.z * dot(w.xy, flat_xz) + swell_now[i].x;
		float keep = 1.0 - smoothstep(0.8, 2.6, w.z * (abs(dot(w.xy, px)) + abs(dot(w.xy, py))));
		float steep = w.w * w.z;
		s += w.xy * (steep * cos(turn) * keep);
		bend += vec3(w.x * w.x, w.y * w.y, w.x * w.y) * (swell_now[i].y * steep * sin(turn) * keep);
		lost += 0.5 * steep * steep * (1.0 - keep * keep);
	}
	vec2 wide = 1.0 - bend.xy;
	float squeeze = wide.x * wide.y - bend.z * bend.z;
	s = vec2(wide.y * s.x + bend.z * s.y, wide.x * s.y + bend.z * s.x) / max(squeeze, 0.3);

	// wind waves; what the pixel averages away makes the surface rougher
	vec4 a = texture(sea_slope, vec3(flat_xz / tile.x, 0.0));
	vec4 b = texture(sea_slope, vec3(flat_xz / tile.y, 1.0));
	vec4 c = texture(sea_slope, vec3(flat_xz / tile.z, 2.0));
	vec2 along = vec2(dot(flat_xz, wind), dot(flat_xz, vec2(-wind.y, wind.x)));
	float patch_a = texture(foam_lace, along * vec2(0.00031, 0.00052) + vec2(-sea_time * 0.0016, 0.0)).b;
	float patch_b = texture(foam_lace, along * vec2(0.00013, 0.00019) + vec2(-sea_time * 0.0007, 0.31)).b;
	float gust = 1.0 + gusts * ((patch_a + patch_b) * 2.2 - 2.5);
	gust = clamp(gust, 0.15, 1.8);
	s += a.xy + (b.xy + c.xy) * gust;
	lost += max(a.z - dot(a.xy, a.xy), 0.0);
	lost += gust * gust * (max(b.z - dot(b.xy, b.xy), 0.0) + max(c.z - dot(c.xy, c.xy), 0.0));

	// from low above the water one sees mostly the sides of the waves that lean towards the eye
	vec3 n = normalize(vec3(-s.x, 1.0, -s.y));
	float up = max(dot(n, eye), 0.0);
	up /= sqrt(max(1.0 - up * up, 0.0001));
	float sigma = sqrt(0.5 * lost);
	vec2 to_eye = eye.xz / max(length(eye.xz), 0.001);
	s -= to_eye * (sigma * sigma / (up + 0.8 * sigma * exp(-0.9 * up / sigma)));
	n = normalize(vec3(-s.x, 1.0, -s.y));

	// foam: breakers on the crests of the swell and of the wind waves, small ones ride on the big ones
	float cap = smoothstep(0.10, 0.62, crest_foamy) * 0.95 + a.w * 0.75;
	float cover = clamp(cap + b.w * (0.10 + cap * 0.55), 0.0, 1.0) * crest_foam;
	// far away one sees the wide holes, close by the narrow ones
	float foot = length(px) + length(py);
	float away = smoothstep(0.8, 3.2, foot);
	vec4 mid_lace = texture(foam_lace, flat_xz / 37.0);
	float lace = mix(mid_lace.r * 0.6 + texture(foam_lace, mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * flat_xz / 13.0).g * 0.4,
			texture(foam_lace, mat2(vec2(0.6, 0.8), vec2(-0.8, 0.6)) * flat_xz / 121.0).r * 0.62 + mid_lace.g * 0.38, away);
	float blur = clamp(foot * mix(0.28, 0.075, away) - 0.05, 0.0, 1.0);
	float foam = mix(smoothstep(0.0, 0.42, lace - 1.0 + cover), cover * 0.8, blur);
	if (streaks > 0.0) {
		// a storm draws the foam out into long torn threads along the wind
		vec2 w = along + vec2(0.0, (patch_b - 0.5) * 60.0);
		float line = texture(foam_lace, w / vec2(310.0, 170.0)).a + texture(foam_lace, w / vec2(127.0, 71.0) + 0.37).a * 0.55;
		line *= mix(0.45 + 0.75 * mid_lace.g, 1.0, clamp(foot * 0.8, 0.0, 1.0)) * smoothstep(0.10, 0.75, patch_a * 0.65 + patch_b * 0.55);
		foam = max(foam, min(line * streaks, 0.85));
	}

	// bubbles below the surface scatter light, so the water around a breaker turns pale
	vec3 water = mix(body, foam_col * vec3(0.16, 0.30, 0.31), cover * cover * 0.75);
	float high = clamp(crest_high * 0.35 + 0.25, 0.0, 1.0);
	float against = pow(max(dot(-eye, normalize(vec3(sun_dir.x, 0.12, sun_dir.z))), 0.0), 3.0);
	float lean = clamp(0.5 - dot(normalize(vec3(sun_dir.x, 0.0, sun_dir.z)), n), 0.0, 1.0);
	EMISSION = glow * sun_light * (glow_gain * (1.0 - foam) * high * (0.030 * against * (0.35 + lean) + 0.006 * max(dot(n, eye), 0.0)));

	ALBEDO = mix(water, foam_col, foam);
	SPECULAR = mix(0.3536, 0.25, foam);
	ROUGHNESS = mix(clamp(pow(lost, 0.25), 0.04, 1.0), 0.95, foam);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);

	vec3 back = reflect(-eye, n);
	back = normalize(mix(back, n, ROUGHNESS * ROUGHNESS));
	RADIANCE = mirrored_clouds(back, ROUGHNESS) * dome_on;

	sun_open = 1.0;
	if (shade_at.z > 1.0) {
		vec2 q = flat_xz + sun_dir.xz * (shade_at.w / max(sun_dir.y, 0.12));
		vec2 e = abs(q - shade_at.xy) / (shade_at.z * 0.5);
		sun_open = mix(textureLod(cloud_shade, q / shade_at.z, 0.0).r, shade_mean, smoothstep(0.82, 0.98, max(e.x, e.y)));
	}
	EMISSION *= sun_open;
}

void light() {
	float nl = max(dot(NORMAL, LIGHT), 0.0);
	vec3 power = LIGHT_COLOR * ATTENUATION * (LIGHT_IS_DIRECTIONAL ? sun_open : 1.0);
	DIFFUSE_LIGHT += power * (nl / PI);
	vec3 h = normalize(VIEW + LIGHT);
	float nh = clamp(dot(NORMAL, h), 0.0, 1.0);
	float nv = max(dot(NORMAL, VIEW), 0.0001);
	float a = ROUGHNESS * ROUGHNESS;
	float a2 = a * a;
	float d = nh * nh * (a2 - 1.0) + 1.0;
	float spread = a2 / (PI * d * d) * 0.5 / max(mix(2.0 * nl * nv, nl + nv, a), 0.0001);
	float mirror = 0.02 + 0.98 * pow(1.0 - clamp(dot(LIGHT, h), 0.0, 1.0), 5.0);
	SPECULAR_LIGHT += power * (SPECULAR_AMOUNT * nl * spread * mirror);
}
"""

static var _failed: bool = false       # the waves do not run on this graphics card
static var _rings: ArrayMesh = null

var _water: Node3D = null              # WaterLightningFX, which owns the older sea and keeps the time
var _sky: Node3D = null                # sky_volumes.gd, whose clouds the water mirrors
var _waves: _Waves = null
var _mat: ShaderMaterial = null
var _kind: String = ""
var _sea: Dictionary = {}
var _table: Array = []                 # the swell as WaterLightningFX.sample_wave_height() wants it
var _values: PackedFloat32Array = PackedFloat32Array()
var _time: float = -1.0
var _pictures: bool = false            # the material has the pictures of the waves


# Phones, VR and graphics cards that cannot run the clouds keep the older sea
static func is_wanted(kind: String) -> bool:
	return not _failed and SEAS.has(kind) and CinemaFX.has_sky_volumes(kind)


func setup(water: Node3D, kind: String, level: float) -> void:
	_water = water
	_kind = kind
	_sea = SEAS[kind]
	name = "OpenSea"
	position = Vector3(0.0, level, 0.0)
	visible = false
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	custom_aabb = AABB(Vector3(-200000.0, -60.0, -200000.0), Vector3(400000.0, 120.0, 400000.0)) # the shader moves it along
	process_mode = Node.PROCESS_MODE_ALWAYS # the camera of the photo mode flies on while the game stands still
	process_priority = 1000                 # after the cameras
	if _rings == null:
		_rings = build_mesh()
	mesh = _rings
	var sh := Shader.new()
	sh.code = SURFACE_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	material_override = _mat
	_waves = _Waves.new()

	var w: Array = _sea["wind"]
	var wind := Vector2(float(w[0]), float(w[1])).normalized()
	var lean: float = float(_sea["swell_lean"])
	var rows: Array[Vector4] = []
	for s: Array in _sea["swell"]:
		var dir: Vector2 = wind.rotated(deg_to_rad(float(s[2])))
		var k: float = TAU / float(s[0])
		_table.append([dir.x, dir.y, k, float(s[1]), -sqrt(9.81 * k), lean, float(s[3])])
		rows.append(Vector4(dir.x, dir.y, k, float(s[1])))
	_mat.set_shader_parameter("swell", rows)
	_mat.set_shader_parameter("swells", rows.size())
	_mat.set_shader_parameter("wind", wind)
	var tile: Array = _sea["tile"]
	_mat.set_shader_parameter("tile", Vector3(float(tile[0]), float(tile[1]), float(tile[2])))
	for key: String in ["ripples", "gusts", "streaks", "body", "glow"]:
		_mat.set_shader_parameter(key, _sea[key])

	for key: String in ["tile", "k_from", "k_to", "gain"]:
		for v: float in _sea[key]:
			_values.append(v)
		_values.append(0.0)
	_values.append_array([wind.x, wind.y, float(w[2]), float(w[3])])
	_values.append_array([0.0, 0.0, float(_sea["lean"]), float(_sea["narrow"])])
	for v: float in _sea["foam"]:
		_values.append(v)
	_values.append(0.0)


func _process(_delta: float) -> void:
	if _water == null or not is_instance_valid(_water):
		return
	if not is_wanted(_kind):
		_hand_back()
		return
	_step_waves()
	if _waves.broken:
		_failed = true
		_hand_back()
		return
	if not _pictures:
		if _waves.lace_tex == null:
			return
		_mat.set_shader_parameter("sea_move", _waves.move_tex)
		_mat.set_shader_parameter("sea_slope", _waves.slope_tex)
		_mat.set_shader_parameter("foam_lace", _waves.lace_tex)
		_pictures = true
	_follow_camera()
	_follow_sky()
	if not visible:
		visible = true
		_water.call("set_open_sea", _table)


func _exit_tree() -> void:
	_hand_back()


# The older sea takes over again
func _hand_back() -> void:
	if not visible:
		return
	visible = false
	if _sky != null and is_instance_valid(_sky):
		_sky.call("set_sea", -1.0e6, -1.0e6)
	_sky = null
	if _water != null and is_instance_valid(_water):
		_water.call("set_open_sea", [])


func _step_waves() -> void:
	var now: float = float(_water.get("sim_time"))
	if now == _time and _pictures:
		return
	_values[20] = fposmod(now, _Waves.LOOP_SECONDS)
	_values[21] = clampf(now - _time, 0.0, 0.25) if _time >= 0.0 else 0.0
	_time = now
	_waves.step(_values)
	var phases: Array[Vector4] = []
	for w: Array in _table:
		phases.append(Vector4(fposmod(float(w[6]) + float(w[4]) * now, TAU), float(w[5]), float(w[4]), 0.0))
	_mat.set_shader_parameter("swell_now", phases)
	_mat.set_shader_parameter("sea_time", now)


# In a split screen every half has a camera of its own, which the shader then asks for. With one picture the mesh is
# moved from here, so that the engine knows how each point of it went across the screen.
func _follow_camera() -> void:
	var cam: Camera3D = get_viewport().get_camera_3d()
	_mat.set_shader_parameter("own_camera", cam == null)
	if cam != null:
		var at := Vector2(cam.global_position.x, cam.global_position.z)
		_mat.set_shader_parameter("focus", at)
		_mat.set_shader_parameter("centre", (at / CENTRE_STEP).round() * CENTRE_STEP)


func _follow_sky() -> void:
	var sky: Node3D = CinemaFX.get_sky_volumes()
	if sky != _sky:
		_sky = sky
		if sky != null:
			sky.call("set_sea", position.y, position.y + float(_sea["top"]))
	var v: Dictionary = sky.call("get_sea_view") if sky != null else {}
	_mat.set_shader_parameter("dome_on", 0.0 if v.is_empty() else 1.0)
	if v.is_empty():
		_mat.set_shader_parameter("shade_at", Vector4.ZERO)
		return
	var at: Vector4 = v["at"]
	_mat.set_shader_parameter("dome", v["clouds"])
	_mat.set_shader_parameter("cloud_shade", v["shade"])
	_mat.set_shader_parameter("shade_at", Vector4(at.x, at.y, float(v["span"]), at.z - position.y))
	_mat.set_shader_parameter("shade_mean", at.w)
	_mat.set_shader_parameter("sun_dir", v["sun"])
	_mat.set_shader_parameter("sun_light", v["light"])


# Rings around the middle; at every seam the finer edge is folded onto the coarser one so that no gap opens
static func build_mesh() -> ArrayMesh:
	var points := PackedVector3Array()
	var index := PackedInt32Array()
	var n: int = RING_HALF * 2
	for ring in range(RINGS):
		var cell: float = float(1 << ring)
		var first: int = points.size()
		for z in range(n + 1):
			for x in range(n + 1):
				var gx: int = x - RING_HALF
				var gz: int = z - RING_HALF
				if absi(gx) == RING_HALF and (gz & 1) == 1:
					gz += 1
				if absi(gz) == RING_HALF and (gx & 1) == 1:
					gx += 1
				points.append(Vector3(float(gx) * cell, 0.0, float(gz) * cell))
		var hole: int = RING_HALF >> 1
		for z in range(n):
			for x in range(n):
				if ring > 0 and x >= RING_HALF - hole and x < RING_HALF + hole and z >= RING_HALF - hole and z < RING_HALF + hole:
					continue
				var i: int = first + z * (n + 1) + x
				if ((x + z) & 1) == 0:
					index.append_array([i, i + 1, i + n + 2, i, i + n + 2, i + n + 1])
				else:
					index.append_array([i, i + 1, i + n + 1, i + 1, i + n + 2, i + n + 1])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh
