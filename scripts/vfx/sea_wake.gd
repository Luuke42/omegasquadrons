extends RefCounted

# GPU 2D wave-equation wake simulation (512 x 512 @ 1.0 m) using RenderingDevice helpers
# from sky_volumes_fx.gd. Two ping-pong RGBA16F state images (h, v, foam) and one RGBA16F
# output image (slope_x, slope_z, h, foam) with 9 mip levels. Sleeps 14 s after the last stroke.
# Strictly 7-bit ASCII, LF endings.

const Kit := preload("res://scripts/vfx/sky_volumes_fx.gd")

const SIZE: int = 512
const MIPS: int = 9
const MAX_STROKES: int = 32
const MAX_DT: float = 0.05
const IDLE_SLEEP_S: float = 14.0
# Header = 4 vec4 (16 floats), strokes = 32 * 2 vec4 (256 floats) -> 272 floats
const UBO_FLOATS: int = 16 + MAX_STROKES * 8

const GLSL_STEP: String = """#version 450

layout(local_size_x = 8, local_size_y = 8) in;

layout(set = 0, binding = 0, std140) uniform WakeParams {
	vec4 WIN_NOW;   // xy = current integer window origin (world m), z = dt, w = stroke_count
	vec4 WIN_PREV;  // xy = previous integer window origin (world m), z = reset_flag, w = 0
	vec4 EXTRA_A;
	vec4 EXTRA_B;
	vec4 STROKES[64]; // pairs: [2*i] = (ax, az, bx, bz), [2*i+1] = (radius, pressure, foam, foam_radius)
};

layout(set = 0, binding = 1, rgba16f) uniform restrict readonly image2D prev_img;
layout(set = 0, binding = 2, rgba16f) uniform restrict writeonly image2D next_img;

vec4 read_prev(ivec2 w, ivec2 pwin, bool do_reset) {
	if (do_reset) {
		return vec4(0.0);
	}
	ivec2 d = w - pwin;
	if (d.x < 0 || d.y < 0 || d.x >= 512 || d.y >= 512) {
		return vec4(0.0);
	}
	return imageLoad(prev_img, w & 511);
}

float seg_dist_sq(vec2 p, vec2 a, vec2 b, out float seg_len) {
	vec2 ab = b - a;
	float l2 = dot(ab, ab);
	seg_len = sqrt(l2);
	float t = (l2 > 1e-6) ? clamp(dot(p - a, ab) / l2, 0.0, 1.0) : 0.0;
	vec2 diff = p - (a + ab * t);
	return dot(diff, diff);
}

void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	if (id.x >= 512 || id.y >= 512) {
		return;
	}
	ivec2 win = ivec2(floor(WIN_NOW.xy + 0.5));
	ivec2 pwin = ivec2(floor(WIN_PREV.xy + 0.5));
	bool do_reset = WIN_PREV.z > 0.5;
	float dt = clamp(WIN_NOW.z, 0.0, 0.05);
	int count = int(WIN_NOW.w);

	// Toroidal world coordinate inside current 512x512 window
	ivec2 off = (id - win) & 511;
	ivec2 w = win + off;

	vec4 c = read_prev(w, pwin, do_reset);
	if (dt <= 1e-5 && count == 0) {
		imageStore(next_img, id, c);
		return;
	}

	vec4 l = read_prev(w + ivec2(-1, 0), pwin, do_reset);
	vec4 r = read_prev(w + ivec2(1, 0), pwin, do_reset);
	vec4 u = read_prev(w + ivec2(0, -1), pwin, do_reset);
	vec4 d = read_prev(w + ivec2(0, 1), pwin, do_reset);
	vec4 tl = read_prev(w + ivec2(-1, -1), pwin, do_reset);
	vec4 tr = read_prev(w + ivec2(1, -1), pwin, do_reset);
	vec4 bl = read_prev(w + ivec2(-1, 1), pwin, do_reset);
	vec4 br = read_prev(w + ivec2(1, 1), pwin, do_reset);

	// 9-point isotropic Laplacian: (4*(l+r+u+d) + corners - 20*c) / 6
	vec2 lap = (4.0 * (l.xy + r.xy + u.xy + d.xy) + (tl.xy + tr.xy + bl.xy + br.xy) - 20.0 * c.xy) / 6.0;
	float h = c.x;
	float v = c.y;
	float foam = c.z;

	if (dt > 1e-5) {
		v += (64.0 * lap.x + 0.6 * lap.y) * dt;
		int edge_i = min(min(off.x, 511 - off.x), min(off.y, 511 - off.y));
		float damp = 0.22 + 4.0 * (1.0 - smoothstep(0.0, 40.0, float(edge_i)));
		v *= exp(-dt * damp);
		h += v * dt;
		h *= exp(-0.1 * dt);
		foam *= exp(-0.35 * dt);
		float sl = 0.5 * length(vec2(r.x - l.x, d.x - u.x));
		foam = max(foam, clamp((sl - 0.32) * 2.5, 0.0, 1.0));
	}

	vec2 wp = vec2(w) + 0.5;
	for (int i = 0; i < count; i++) {
		vec4 ab = STROKES[i * 2];
		vec4 pr = STROKES[i * 2 + 1];
		float rad = max(pr.x, 0.25);
		float seg_len = 0.0;
		float d2 = seg_dist_sq(wp, ab.xy, ab.zw, seg_len);
		float q = d2 / (rad * rad);
		if (q < 6.0) {
			float shape = 1.0 - q * (1.0 + seg_len / (seg_len + 2.0 * rad));
			v -= pr.y * exp(-q) * shape;
		}
		float fr = max(pr.w, 0.25);
		float fq = d2 / (fr * fr);
		if (fq < 1.5 && pr.z > 0.001) {
			foam = max(foam, pr.z * (1.0 - smoothstep(0.3, 1.4, fq)));
		}
	}

	h = clamp(h, -12.0, 12.0);
	v = clamp(v, -40.0, 40.0);
	foam = clamp(foam, 0.0, 1.0);
	imageStore(next_img, id, vec4(h, v, foam, 0.0));
}
"""

const GLSL_OUT: String = """#version 450

layout(local_size_x = 8, local_size_y = 8) in;

layout(set = 0, binding = 0, std140) uniform WakeParams {
	vec4 WIN_NOW;
	vec4 WIN_PREV;
	vec4 EXTRA_A;
	vec4 EXTRA_B;
	vec4 STROKES[64];
};

layout(set = 0, binding = 1, rgba16f) uniform restrict readonly image2D state_img;
layout(set = 0, binding = 2, rgba16f) uniform restrict writeonly image2D out_img;

float sample_h(ivec2 w, ivec2 win) {
	ivec2 d = w - win;
	if (d.x < 0 || d.y < 0 || d.x >= 512 || d.y >= 512) {
		return 0.0;
	}
	return imageLoad(state_img, w & 511).x;
}

void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	if (id.x >= 512 || id.y >= 512) {
		return;
	}
	ivec2 win = ivec2(floor(WIN_NOW.xy + 0.5));
	ivec2 off = (id - win) & 511;
	ivec2 w = win + off;

	vec4 c = imageLoad(state_img, id);
	float sx = 0.5 * (sample_h(w + ivec2(1, 0), win) - sample_h(w + ivec2(-1, 0), win));
	float sz = 0.5 * (sample_h(w + ivec2(0, 1), win) - sample_h(w + ivec2(0, -1), win));
	imageStore(out_img, id, vec4(sx, sz, c.x, c.z));
}
"""

var broken: bool = false
var last_error: String = ""
var wake_tex: Texture2DRD = null
var active: bool = false
var win_origin: Vector2 = Vector2.ZERO

var _gpu: Kit.Gpu = null
var _ubo: RID
var _state: Array[RID] = []
var _out_mips: Array[RID] = []
var _ping: int = 0
var _prev_win: Vector2i = Vector2i.ZERO
var _has_prev: bool = false
var _idle_s: float = IDLE_SLEEP_S + 1.0
var _pending: Array[Array] = []


func has_pending() -> bool:
	return not _pending.is_empty()


# Queue one stroke segment [ax, az, bx, bz, radius, pressure, foam, foam_radius]
func add_stroke(a: Vector2, b: Vector2, radius: float, pressure: float, foam: float, foam_radius: float) -> void:
	if broken or _pending.size() >= MAX_STROKES:
		return
	_pending.append([a.x, a.y, b.x, b.y, radius, pressure, foam, foam_radius])
	_idle_s = 0.0


func step(focus_xz: Vector2, dt: float) -> void:
	if broken:
		return
	var count: int = _pending.size()
	if count == 0:
		if dt > 0.0:
			_idle_s += dt
		if _idle_s > IDLE_SLEEP_S:
			active = false
			return
	active = true
	var win_i := Vector2i(int(floorf(focus_xz.x)) - (SIZE >> 1), int(floorf(focus_xz.y)) - (SIZE >> 1))
	win_origin = Vector2(float(win_i.x), float(win_i.y))

	var ubo := PackedFloat32Array()
	ubo.resize(UBO_FLOATS)
	ubo[0] = float(win_i.x)
	ubo[1] = float(win_i.y)
	ubo[2] = clampf(dt, 0.0, MAX_DT)
	ubo[3] = float(count)
	ubo[4] = float(_prev_win.x)
	ubo[5] = float(_prev_win.y)
	ubo[6] = 0.0 if _has_prev else 1.0
	ubo[7] = 0.0
	for i in range(count):
		var s: Array = _pending[i]
		var base: int = 16 + i * 8
		for k in range(8):
			ubo[base + k] = float(s[k])
	_pending.clear()
	_prev_win = win_i
	_has_prev = true
	RenderingServer.call_on_render_thread(_step.bind(ubo))


func reset() -> void:
	_pending.clear()
	_has_prev = false
	_idle_s = IDLE_SLEEP_S + 1.0
	active = false


func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE and _gpu != null:
		var last: Array = [_gpu]
		_gpu = null
		if wake_tex != null:
			wake_tex.texture_rd_rid = RID()
		RenderingServer.call_on_render_thread(Callable(get_script(), &"_let_go").bind(last))


static func _let_go(last: Array) -> void:
	last.clear()


func _fail(text: String) -> bool:
	broken = true
	last_error = text
	push_error("SeaWake: " + text)
	return false


func _make_tex(rd: RenderingDevice, mips: int) -> RID:
	var f := RDTextureFormat.new()
	f.texture_type = RenderingDevice.TEXTURE_TYPE_2D
	f.format = RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT
	f.width = SIZE
	f.height = SIZE
	f.mipmaps = mips
	f.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT | RenderingDevice.TEXTURE_USAGE_CAN_COPY_TO_BIT
	return _gpu.keep(rd.texture_create(f, RDTextureView.new()))


func _setup() -> bool:
	var rd: RenderingDevice = RenderingServer.get_rendering_device()
	if rd == null:
		return _fail("no rendering device")
	_gpu = Kit.Gpu.new()
	_gpu.rd = rd
	for pair: Array in [
		[&"sea_wake_step", GLSL_STEP],
		[&"sea_wake_out", GLSL_OUT],
		[&"sea_wake_mips", Kit.GLSL_DOME_MIPS],
	]:
		var wrong: String = Kit.make_pipeline(_gpu, pair[0] as StringName, str(pair[1]))
		if not wrong.is_empty():
			return _fail(wrong)
	var zero := PackedByteArray()
	zero.resize(UBO_FLOATS * 4)
	_ubo = _gpu.keep(rd.uniform_buffer_create(zero.size(), zero))
	var s0: RID = _make_tex(rd, 1)
	var s1: RID = _make_tex(rd, 1)
	var out_tex: RID = _make_tex(rd, MIPS)
	for rid: RID in [_ubo, s0, s1, out_tex]:
		if not rid.is_valid():
			return _fail("no memory for wake textures")
	rd.texture_clear(s0, Color(0.0, 0.0, 0.0, 0.0), 0, 1, 0, 1)
	rd.texture_clear(s1, Color(0.0, 0.0, 0.0, 0.0), 0, 1, 0, 1)
	rd.texture_clear(out_tex, Color(0.0, 0.0, 0.0, 0.0), 0, MIPS, 0, 1)
	_state = [s0, s1]
	_out_mips.clear()
	for n in range(MIPS):
		_out_mips.append(_gpu.keep(rd.texture_create_shared_from_slice(RDTextureView.new(), out_tex, 0, n, 1, RenderingDevice.TEXTURE_SLICE_2D)))
	wake_tex = Texture2DRD.new()
	wake_tex.texture_rd_rid = out_tex
	return true


func _step(ubo: PackedFloat32Array) -> void:
	if broken or (_gpu == null and not _setup()):
		return
	var rd: RenderingDevice = _gpu.rd
	var bytes: PackedByteArray = ubo.to_byte_array()
	rd.buffer_update(_ubo, 0, bytes.size(), bytes)
	var u_ubo: RDUniform = Kit._buffer(0, RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER, _ubo)
	var src: RID = _state[_ping]
	var dst: RID = _state[1 - _ping]
	_ping = 1 - _ping

	Kit.run(_gpu, &"sea_wake_step", [u_ubo, Kit._image(1, src), Kit._image(2, dst)], SIZE >> 3, SIZE >> 3)
	Kit.run(_gpu, &"sea_wake_out", [u_ubo, Kit._image(1, dst), Kit._image(2, _out_mips[0])], SIZE >> 3, SIZE >> 3)
	for n: int in [0, 4]:
		var u: Array[RDUniform] = []
		for i in range(5):
			u.append(Kit._image(i, _out_mips[n + i]))
		var groups: int = maxi(1, (SIZE >> n) >> 4)
		Kit.run(_gpu, &"sea_wake_mips", u, groups, groups)
