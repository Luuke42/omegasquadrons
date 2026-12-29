extends RefCounted

# Waves of the sea, calculated on the graphics card: three tiles of different size that hold the waves a wind of a
# given strength raises (JONSWAP spectrum, inverse Fourier transform in two passes of radix 4). The result are two
# texture arrays that repeat without a seam:
#   displacement  x, y, z in metres, w = how much the surface is squeezed (below 0 it folds over)
#   slope         x and z slope, their square (for the roughness of what a pixel cannot show), lasting foam
# The long swell that ships touch stays in WaterLightningFX.sample_wave_height(). Strictly 7-bit ASCII.

const Kit := preload("res://scripts/vfx/sky_volumes_fx.gd") # helpers for buffers, images and their lifetime

const SIZE: int = 256
const TILES: int = 3
const MIPS: int = 9
const LOOP_SECONDS: float = 512.0 # all waves are back at their start after this time
const FOAM_SIZE: int = 512

const GLSL_HEAD: String = """#version 450

layout(set = 0, binding = 0, std140) uniform Sea {
	vec4 TILE;   // edge length of each tile in metres
	vec4 K_FROM; // the wave numbers each tile holds
	vec4 K_TO;
	vec4 GAIN;   // factor on the height of the waves of each tile
	vec4 WIND;   // direction the waves run to (x, z), wind speed, length of the open water in metres
	vec4 CLOCK;  // second within the loop, step in seconds, lean of the crests, how much the waves keep to one direction
	vec4 FOAM;   // squeeze at which foam starts, how fast it covers, how fast it fades, 0
};

const float TAU = 6.28318530718;
const float G = 9.81;
const float LOOP = 512.0;

// deep water, with the surface tension that drives the smallest ripples
float omega(float k) {
	return sqrt(G * k * (1.0 + k * k / 136900.0));
}

// the pictures of a tile hold no waves beyond this distance from the middle of the spectrum
int reach(uint c) {
	return min(int(ceil(K_TO[c] * TILE[c] / TAU)), 127);
}
"""

const GLSL_SPECTRUM: String = """
layout(local_size_x = 8, local_size_y = 8) in;
layout(set = 0, binding = 1, rgba32f) uniform writeonly image2DArray start_img;

uvec3 pcg3(uvec3 v) {
	v = v * 1664525u + 1013904223u;
	v.x += v.y * v.z;
	v.y += v.z * v.x;
	v.z += v.x * v.y;
	v ^= v >> 16u;
	v.x += v.y * v.z;
	v.y += v.z * v.x;
	v.z += v.x * v.y;
	return v;
}

vec2 gauss(ivec2 m, int c) {
	uvec3 r = pcg3(uvec3(uint(m.x + 4096), uint(m.y + 4096), uint(c * 977 + 13)));
	vec2 u = (vec2(r.xy >> 8u) + 0.5) / 16777216.0;
	return sqrt(-2.0 * log(u.x)) * vec2(cos(TAU * u.y), sin(TAU * u.y));
}

// share of the wave energy that falls to one wave vector of a tile
float energy(vec2 kv, int c) {
	float k = length(kv);
	if (k < K_FROM[c] || k >= K_TO[c]) {
		return 0.0;
	}
	float w = omega(k);
	float u = WIND.z;
	float peak = 22.0 * pow(G * G / (u * WIND.w), 0.33333);
	float alpha = 0.076 * pow(u * u / (WIND.w * G), 0.22);
	float side = (w - peak) / ((w <= peak ? 0.07 : 0.09) * peak);
	float s = alpha * G * G / pow(w, 5.0) * exp(-1.25 * pow(peak / w, 4.0)) * pow(3.3, exp(-0.5 * side * side));
	float x = w / peak;
	float b = x < 0.95 ? 2.61 * pow(max(x, 0.56), 1.3) : x < 1.6 ? 2.28 * pow(x, -1.3) : pow(10.0, -0.4 + 0.8393 * exp(-0.567 * log(x * x)));
	b *= CLOCK.w;
	float turn = acos(clamp(dot(kv, WIND.xy) / k, -1.0, 1.0));
	float cb = cosh(b * turn);
	float spread = b / (2.0 * tanh(b * 3.14159265) * cb * cb);
	float dk = TAU / TILE[c];
	float per_k = G * (1.0 + 3.0 * k * k / 136900.0) / (2.0 * w) / k;
	float soft = exp(-pow(k / K_TO[c], 6.0));
	return s * spread * per_k * dk * dk * soft * GAIN[c] * GAIN[c];
}

void main() {
	ivec3 id = ivec3(gl_GlobalInvocationID);
	ivec2 m = ivec2(id.x < 128 ? id.x : id.x - 256, id.y < 128 ? id.y : id.y - 256);
	vec2 kv = vec2(m) * TAU / TILE[id.z];
	vec2 a = vec2(0.0);
	vec2 b = vec2(0.0);
	if (m.x != -128 && m.y != -128 && (m.x != 0 || m.y != 0)) {
		a = 0.5 * gauss(m, id.z) * sqrt(energy(kv, id.z));
		b = 0.5 * gauss(-m, id.z) * sqrt(energy(-kv, id.z));
	}
	imageStore(start_img, id, vec4(a, b.x, -b.y));
}
"""

const GLSL_FFT: String = """
layout(local_size_x = 64) in;
layout(set = 0, binding = 2, std430) buffer Work {
	uvec4 work[]; // four complex numbers for each point, as half floats
};

shared vec4 line_a[256];
shared vec4 line_b[256];

uvec4 pack_point(vec4 a, vec4 b) {
	return uvec4(packHalf2x16(a.xy), packHalf2x16(a.zw), packHalf2x16(b.xy), packHalf2x16(b.zw));
}

vec4 turn_i(vec4 v) {
	return vec4(-v.y, v.x, -v.w, v.z);
}

vec4 cmul(vec4 v, vec2 w) {
	return vec4(v.x * w.x - v.y * w.y, v.x * w.y + v.y * w.x, v.z * w.x - v.w * w.y, v.z * w.y + v.w * w.x);
}

void four(inout vec4 v[4]) {
	vec4 a = v[0] + v[2];
	vec4 b = v[0] - v[2];
	vec4 c = v[1] + v[3];
	vec4 d = turn_i(v[1] - v[3]);
	v[0] = a + c;
	v[1] = b + d;
	v[2] = a - c;
	v[3] = b - d;
}

// In: the points j, j + 64, j + 128, j + 192 of a line. Out: the same places of the transformed line.
void transform(uint j, inout vec4 a[4], inout vec4 b[4]) {
	four(a);
	four(b);
	for (uint r = 0u; r < 4u; r++) {
		line_a[j * 4u + r] = a[r];
		line_b[j * 4u + r] = b[r];
	}
	for (uint n = 4u; n < 256u; n *= 4u) {
		barrier();
		uint m = j & (n - 1u);
		float turn = TAU * float(m) / float(n * 4u);
		for (uint r = 0u; r < 4u; r++) {
			vec2 w = vec2(cos(turn * float(r)), sin(turn * float(r)));
			a[r] = cmul(line_a[j + r * 64u], w);
			b[r] = cmul(line_b[j + r * 64u], w);
		}
		four(a);
		four(b);
		if (n < 64u) {
			barrier();
			uint to = (j / n) * n * 4u + m;
			for (uint r = 0u; r < 4u; r++) {
				line_a[to + r * n] = a[r];
				line_b[to + r * n] = b[r];
			}
		}
	}
}
"""

const GLSL_ROWS: String = """
layout(set = 0, binding = 1, rgba32f) uniform readonly image2DArray start_img;

// moves the waves on to this moment and forms the eight real pictures, two in each complex number
void at_moment(ivec3 id, out vec4 a, out vec4 b) {
	ivec2 m = ivec2(id.x < 128 ? id.x : id.x - 256, id.y < 128 ? id.y : id.y - 256);
	vec2 kv = vec2(m) * TAU / TILE[id.z];
	float k = max(length(kv), 0.0001);
	vec4 s = imageLoad(start_img, id);
	float step_w = TAU / LOOP;
	float phase = floor(omega(k) / step_w + 0.5) * step_w * CLOCK.x;
	float co = cos(phase);
	float si = sin(phase);
	vec2 h = vec2(s.x * co + s.y * si, s.y * co - s.x * si) + vec2(s.z * co - s.w * si, s.w * co + s.z * si);
	vec2 ih = vec2(-h.y, h.x);
	vec2 dir = kv / k;
	vec2 dx = ih * dir.x;
	vec2 dz = ih * dir.y;
	vec2 dxz = -h * kv.x * dir.y;
	vec2 sx = ih * kv.x;
	vec2 sz = ih * kv.y;
	vec2 dxx = -h * kv.x * dir.x;
	vec2 dzz = -h * kv.y * dir.y;
	a = vec4(dx.x - dz.y, dx.y + dz.x, h.x - dxz.y, h.y + dxz.x);
	b = vec4(sx.x - sz.y, sx.y + sz.x, dxx.x - dzz.y, dxx.y + dzz.x);
}

void main() {
	uint j = gl_LocalInvocationID.x;
	uint c = gl_WorkGroupID.y;
	int far = reach(c);
	int row = int(gl_WorkGroupID.x) - far;
	if (row <= far) {
		uint z = uint(row & 255);
		vec4 a[4];
		vec4 b[4];
		for (uint r = 0u; r < 4u; r++) {
			at_moment(ivec3(j + r * 64u, z, c), a[r], b[r]);
		}
		transform(j, a, b);
		for (uint r = 0u; r < 4u; r++) {
			work[(c * 256u + j + r * 64u) * 256u + z] = pack_point(a[r], b[r]);
		}
	}
}
"""

const GLSL_COLUMNS: String = """
layout(set = 0, binding = 3, rgba16f) uniform writeonly image2DArray move_img;
layout(set = 0, binding = 4, rgba16f) uniform image2DArray slope_img;

void main() {
	uint j = gl_LocalInvocationID.x;
	uint x = gl_WorkGroupID.x;
	uint c = gl_WorkGroupID.y;
	uint i = (c * 256u + x) * 256u;
	int far = reach(c);
	vec4 a[4];
	vec4 b[4];
	for (uint r = 0u; r < 4u; r++) {
		uint z = j + r * 64u;
		uvec4 v = uvec4(0u);
		if (min(z, 256u - z) <= uint(far)) {
			v = work[i + z];
		}
		a[r] = vec4(unpackHalf2x16(v.x), unpackHalf2x16(v.y));
		b[r] = vec4(unpackHalf2x16(v.z), unpackHalf2x16(v.w));
	}
	transform(j, a, b);
	float lean = CLOCK.z;
	for (uint r = 0u; r < 4u; r++) {
		ivec3 id = ivec3(x, j + r * 64u, c);
		vec2 wide = 1.0 + lean * b[r].zw;
		float cross_d = lean * a[r].w;
		float squeeze = wide.x * wide.y - cross_d * cross_d;
		vec2 s = b[r].xy;
		s = vec2(wide.y * s.x - cross_d * s.y, wide.x * s.y - cross_d * s.x) / max(squeeze, 0.3);
		float old = imageLoad(slope_img, id).w;
		float fresh = clamp((FOAM.x - squeeze) * FOAM.y, 0.0, 1.0);
		float foam = max(old * exp(-CLOCK.y * FOAM.z), fresh);
		imageStore(move_img, id, vec4(a[r].x * lean, a[r].z, a[r].y * lean, squeeze));
		imageStore(slope_img, id, vec4(s, dot(s, s), foam));
	}
}
"""

# Averages of 2 x 2 points, four levels in one go
const GLSL_MIPS: String = """#version 450

layout(local_size_x = 16, local_size_y = 16) in;
layout(set = 0, binding = 0, rgba16f) uniform readonly image2DArray from_img;
layout(set = 0, binding = 1, rgba16f) uniform writeonly image2DArray to_a;
layout(set = 0, binding = 2, rgba16f) uniform writeonly image2DArray to_b;
layout(set = 0, binding = 3, rgba16f) uniform writeonly image2DArray to_c;
layout(set = 0, binding = 4, rgba16f) uniform writeonly image2DArray to_d;

shared vec4 part[256];

void main() {
	ivec3 id = ivec3(gl_GlobalInvocationID);
	uint x = gl_LocalInvocationID.x;
	uint y = gl_LocalInvocationID.y;
	part[y * 16u + x] = imageLoad(from_img, id);
	for (int n = 1; n <= 4; n++) {
		barrier();
		uint wide = 1u << uint(n);
		uint h = wide >> 1u;
		if (x % wide == 0u && y % wide == 0u) {
			vec4 v = 0.25 * (part[y * 16u + x] + part[y * 16u + x + h] + part[(y + h) * 16u + x] + part[(y + h) * 16u + x + h]);
			part[y * 16u + x] = v;
			ivec3 to = ivec3(id.xy >> n, id.z);
			if (n == 1) {
				imageStore(to_a, to, v);
			} else if (n == 2) {
				imageStore(to_b, to, v);
			} else if (n == 3) {
				imageStore(to_c, to, v);
			} else {
				imageStore(to_d, to, v);
			}
		}
	}
}
"""

# The lace that foam leaves on water, drawn once: threads around holes of many sizes. A pixel is foam where the
# value is higher than 1 - cover, so a thin cover leaves fine threads and a full one only small holes.
#   r  threads and holes   g  the same, finer   b  soft patches   a  share of foam in long torn threads along x
const GLSL_FOAM: String = """#version 450

layout(local_size_x = 8, local_size_y = 8) in;
layout(set = 0, binding = 0, rgba8) uniform writeonly image2D out_img;

uvec3 pcg3(uvec3 v) {
	v = v * 1664525u + 1013904223u;
	v.x += v.y * v.z;
	v.y += v.z * v.x;
	v.z += v.x * v.y;
	v ^= v >> 16u;
	v.x += v.y * v.z;
	v.y += v.z * v.x;
	v.z += v.x * v.y;
	return v;
}

vec3 rnd(ivec2 c, ivec2 period, int seed) {
	ivec2 w = ((c % period) + period) % period;
	return vec3(pcg3(uvec3(uint(w.x), uint(w.y), uint(seed))) >> 8u) / 16777216.0;
}

float value(vec2 p, ivec2 period, int seed) {
	ivec2 i = ivec2(floor(p));
	vec2 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float a = mix(rnd(i, period, seed).x, rnd(i + ivec2(1, 0), period, seed).x, f.x);
	float b = mix(rnd(i + ivec2(0, 1), period, seed).x, rnd(i + ivec2(1, 1), period, seed).x, f.x);
	return mix(a, b, f.y);
}

float cloud(vec2 uv, ivec2 period, int seed) {
	float s = 0.0;
	float a = 0.5;
	for (int i = 0; i < 4; i++) {
		s += a * value(uv * vec2(period), period, seed + i);
		period *= 2;
		a *= 0.5;
	}
	return s / 0.9375;
}

// distance to the walls of a cell, 0 on the wall; round lets the corners fill up, as holes in foam have none
float wall(vec2 p, ivec2 period, int seed, float round_k) {
	ivec2 base = ivec2(floor(p));
	vec2 near = vec2(0.0);
	float best = 9.0;
	for (int y = -1; y <= 1; y++) {
		for (int x = -1; x <= 1; x++) {
			ivec2 c = base + ivec2(x, y);
			vec2 d = vec2(c) + 0.08 + 0.84 * rnd(c, period, seed).xy - p;
			if (dot(d, d) < best) {
				best = dot(d, d);
				near = d;
			}
		}
	}
	float sum = 0.0;
	for (int y = -2; y <= 2; y++) {
		for (int x = -2; x <= 2; x++) {
			ivec2 c = base + ivec2(x, y);
			vec2 d = vec2(c) + 0.08 + 0.84 * rnd(c, period, seed).xy - p;
			vec2 e = d - near;
			if (dot(e, e) > 0.0001) {
				sum += exp(-round_k * dot(0.5 * (near + d), normalize(e)));
			}
		}
	}
	return -log(sum) / round_k;
}

float lace(vec2 uv, int cells, int seed) {
	vec2 warp = vec2(cloud(uv, ivec2(cells / 2), seed + 20), cloud(uv, ivec2(cells / 2), seed + 30)) - 0.5;
	vec2 fine = vec2(cloud(uv, ivec2(cells * 2), seed + 40), cloud(uv, ivec2(cells * 2), seed + 50)) - 0.5;
	vec2 q = uv + (warp * 1.7 + fine * 0.30) / float(cells);
	float a = wall(q * float(cells), ivec2(cells), seed, 9.0);
	float b = wall(q * float(cells * 2) + 0.37, ivec2(cells * 2), seed + 1, 8.0);
	float c = wall(q * float(cells * 5) + 0.71, ivec2(cells * 5), seed + 2, 7.0);
	// thick and thin places take turns along the threads
	float body = cloud(uv, ivec2(cells), seed + 60);
	float v = min(a * 1.5 + 0.10, 0.24 + b * 1.15);
	v = min(v, 0.40 + c * 0.8) + (0.5 - body) * 0.75;
	return 1.0 - v;
}

// spreads the values so that a share of c lies above 1 - c
float even(float v, float middle, float width) {
	return clamp(0.5 + 0.5 * tanh((v - middle) / width), 0.0, 1.0);
}

void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	vec2 uv = (vec2(id) + 0.5) / 512.0;
	float a = even(lace(uv, 6, 3), 0.815, 0.26);
	float b = even(lace(uv, 14, 7), 0.79, 0.26);
	float patches = even(cloud(uv, ivec2(5), 91), 0.50, 0.15);
	// threads wander, split and join, and leave wide gaps
	vec2 q = uv + vec2(0.0, (cloud(uv, ivec2(4, 5), 65) - 0.5) * 0.11);
	float big = 1.0 - abs(cloud(q, ivec2(3, 13), 71) - 0.5) * 17.0;
	float fine = 1.0 - abs(cloud(q + 0.013, ivec2(6, 34), 81) - 0.5) * 11.0;
	float torn = cloud(uv, ivec2(9, 22), 87);
	float dense = smoothstep(0.34, 0.68, cloud(uv, ivec2(4, 6), 95));
	float streak = max(smoothstep(0.0, 0.9, big) * smoothstep(0.30, 0.56, torn), smoothstep(0.0, 1.0, fine) * smoothstep(0.40, 0.66, torn) * 0.75) * (0.12 + 0.88 * dense);
	imageStore(out_img, id, vec4(a, b, patches, streak));
}
"""

# glslang: SPECTRUM = GLSL_HEAD + GLSL_SPECTRUM
# glslang: ROWS = GLSL_HEAD + GLSL_FFT + GLSL_ROWS
# glslang: COLUMNS = GLSL_HEAD + GLSL_FFT + GLSL_COLUMNS
# glslang: MIPS = GLSL_MIPS
# glslang: FOAM = GLSL_FOAM

const VALUES: int = 28               # floats in the block Sea
const MAKES_WAVES: int = 20          # the first of them, on which the starting picture depends (and the last of CLOCK)

var broken: bool = false             # something could not be made: the caller stays with the older sea
var last_error: String = ""
# Pictures for the material of the surface, there after the first step()
var move_tex: Texture2DArrayRD = null
var slope_tex: Texture2DArrayRD = null
var lace_tex: Texture2DRD = null

# used on the render thread only
var _gpu: Kit.Gpu = null
var _made_from: PackedFloat32Array = PackedFloat32Array()
var _values: RID
var _start: RID
var _work: RID
var _move: Array[RID] = []           # one entry for each size of the picture
var _slope: Array[RID] = []


# Moves the waves on. Takes the seven rows of the block Sea; the starting picture is made anew when the wind changes.
func step(values: PackedFloat32Array) -> void:
	if not broken and values.size() == VALUES:
		RenderingServer.call_on_render_thread(_step.bind(values))


func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE and _gpu != null:
		var last: Array = [_gpu]
		_gpu = null
		for view: Object in [move_tex, slope_tex, lace_tex]:
			if view != null:
				view.set("texture_rd_rid", RID())
		RenderingServer.call_on_render_thread(Callable(get_script(), &"_let_go").bind(last))


# The pictures are freed where the device lives
static func _let_go(last: Array) -> void:
	last.clear()


func _fail(text: String) -> bool:
	broken = true
	last_error = text
	push_error("SeaWaves: " + text)
	return false


static func _source(key: StringName) -> String:
	match key:
		&"sea_spectrum":
			return GLSL_HEAD + GLSL_SPECTRUM
		&"sea_rows":
			return GLSL_HEAD + GLSL_FFT + GLSL_ROWS
		&"sea_columns":
			return GLSL_HEAD + GLSL_FFT + GLSL_COLUMNS
		&"sea_mips":
			return GLSL_MIPS
		&"sea_foam":
			return GLSL_FOAM
		&"sea_foam_mips":
			return Kit.GLSL_DOME_MIPS.replace("rgba16f", "rgba8")
	return ""


func _picture(rd: RenderingDevice, format: int, size: int, layers: int, mips: int) -> RID:
	var f := RDTextureFormat.new()
	f.texture_type = RenderingDevice.TEXTURE_TYPE_2D_ARRAY if layers > 1 else RenderingDevice.TEXTURE_TYPE_2D
	f.format = format
	f.width = size
	f.height = size
	f.array_layers = layers
	f.mipmaps = mips
	f.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT | RenderingDevice.TEXTURE_USAGE_CAN_COPY_TO_BIT
	return _gpu.keep(rd.texture_create(f, RDTextureView.new()))


func _sizes(rd: RenderingDevice, picture: RID, layers: int) -> Array[RID]:
	var list: Array[RID] = []
	var kind: int = RenderingDevice.TEXTURE_SLICE_2D_ARRAY if layers > 1 else RenderingDevice.TEXTURE_SLICE_2D
	for n in range(MIPS):
		list.append(_gpu.keep(rd.texture_create_shared_from_slice(RDTextureView.new(), picture, 0, n, 1, kind)))
	return list


func _setup() -> bool:
	var rd: RenderingDevice = RenderingServer.get_rendering_device()
	if rd == null:
		return _fail("no rendering device")
	_gpu = Kit.Gpu.new()
	_gpu.rd = rd
	for key: StringName in [&"sea_spectrum", &"sea_rows", &"sea_columns", &"sea_mips", &"sea_foam", &"sea_foam_mips"]:
		var wrong: String = Kit.make_pipeline(_gpu, key, _source(key))
		if not wrong.is_empty():
			return _fail(wrong)
	var zero := PackedByteArray()
	zero.resize(VALUES * 4)
	_values = _gpu.keep(rd.uniform_buffer_create(zero.size(), zero))
	_work = _gpu.keep(rd.storage_buffer_create(SIZE * SIZE * TILES * 16))
	_start = _picture(rd, RenderingDevice.DATA_FORMAT_R32G32B32A32_SFLOAT, SIZE, TILES, 1)
	var move: RID = _picture(rd, RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT, SIZE, TILES, MIPS)
	var slope: RID = _picture(rd, RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT, SIZE, TILES, MIPS)
	var lace: RID = _picture(rd, RenderingDevice.DATA_FORMAT_R8G8B8A8_UNORM, FOAM_SIZE, 1, MIPS)
	for rid: RID in [_values, _work, _start, move, slope, lace]:
		if not rid.is_valid():
			return _fail("no memory for the waves")
	_move = _sizes(rd, move, TILES)
	_slope = _sizes(rd, slope, TILES)
	rd.texture_clear(slope, Color(0.0, 0.0, 0.0, 0.0), 0, MIPS, 0, TILES) # its last channel remembers the foam

	var foam: Array[RID] = _sizes(rd, lace, 1)
	var u: Array[RDUniform] = [Kit._image(0, foam[0])]
	Kit.run(_gpu, &"sea_foam", u, FOAM_SIZE >> 3, FOAM_SIZE >> 3)
	_halve(&"sea_foam_mips", foam, FOAM_SIZE, 1)

	move_tex = Texture2DArrayRD.new()
	move_tex.texture_rd_rid = move
	slope_tex = Texture2DArrayRD.new()
	slope_tex.texture_rd_rid = slope
	lace_tex = Texture2DRD.new()
	lace_tex.texture_rd_rid = lace
	return true


# All smaller sizes of a picture, four in one go
func _halve(key: StringName, sizes: Array[RID], wide: int, layers: int) -> void:
	for n: int in [0, 4]:
		var u: Array[RDUniform] = []
		for i in range(5):
			u.append(Kit._image(i, sizes[n + i]))
		var groups: int = maxi(1, (wide >> n) >> 4)
		Kit.run(_gpu, key, u, groups, groups, layers)


func _step(values: PackedFloat32Array) -> void:
	if broken or (_gpu == null and not _setup()):
		return
	var rd: RenderingDevice = _gpu.rd
	var bytes: PackedByteArray = values.to_byte_array()
	rd.buffer_update(_values, 0, bytes.size(), bytes)
	var sea: RDUniform = Kit._buffer(0, RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER, _values)
	var wind: PackedFloat32Array = values.slice(0, MAKES_WAVES)
	wind.append(values[23])
	if wind != _made_from:
		_made_from = wind
		var a: Array[RDUniform] = [sea, Kit._image(1, _start)]
		Kit.run(_gpu, &"sea_spectrum", a, SIZE >> 3, SIZE >> 3, TILES)
	var work: RDUniform = Kit._buffer(2, RenderingDevice.UNIFORM_TYPE_STORAGE_BUFFER, _work)
	var b: Array[RDUniform] = [sea, Kit._image(1, _start), work]
	Kit.run(_gpu, &"sea_rows", b, SIZE, TILES)
	var c: Array[RDUniform] = [sea, work, Kit._image(3, _move[0]), Kit._image(4, _slope[0])]
	Kit.run(_gpu, &"sea_columns", c, SIZE, TILES)
	_halve(&"sea_mips", _move, SIZE, TILES)
	_halve(&"sea_mips", _slope, SIZE, TILES)
