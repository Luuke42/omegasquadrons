class_name CockpitDustFX
extends Node3D

# Inertial Zero-G & Sunlit Cabin Floating Dust Motes inside the 3D cockpit.
# Single MultiMeshInstance3D draw call on the cockpit render layer:
# - Visible in BOTH Desktop 1st-Person and 6DOF Stereo VR (real parallax depth!)
# - Zero-G buoyant drift in Space theaters; sunlit pressurized cabin motes in atmosphere
# - Inertial sway opposite to angular velocity (yaw/pitch/roll) and boost/hit impulses
# - Strictly fades out inside the central gunsight tunnel so aiming is 100% unobstructed
# - Zero hint_screen_texture, zero shadows, strictly 7-bit ASCII.

const COCKPIT_DUST_SHADER := """
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded, shadows_disabled;

uniform vec3 dust_sun_col : source_color = vec3(1.0, 0.94, 0.82);
uniform vec3 dust_dash_col : source_color = vec3(0.45, 0.80, 1.0);
uniform vec3 dust_muzzle_col : source_color = vec3(1.0, 0.30, 0.20);
uniform float dust_muzzle_int = 0.0;
uniform float dust_ion_t = 0.0;
uniform float dust_alpha_mul = 1.0;

varying vec4 v_inst_col;

void vertex() {
	// Camera-facing billboard quad using instance scale encoded in MODEL_MATRIX columns
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	mat4 bb = VIEW_MATRIX * MODEL_MATRIX;
	bb[0] = vec4(sx, 0.0, 0.0, 0.0);
	bb[1] = vec4(0.0, sy, 0.0, 0.0);
	bb[2] = vec4(0.0, 0.0, sx, 0.0);
	MODELVIEW_MATRIX = bb;
	v_inst_col = COLOR;
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float r2 = dot(q, q);
	if (r2 > 1.0) {
		discard;
	}
	// Soft optical bokeh core with velvety Gaussian falloff (zero blocky squares)
	float core = exp(-r2 * 5.2);
	float halo = (1.0 - smoothstep(0.18, 1.0, sqrt(r2))) * 0.42;
	float shape = core * 0.78 + halo;

	float sun_mix = v_inst_col.r;
	float twinkle = 0.72 + 0.28 * sin(TIME * (1.8 + v_inst_col.g * 3.2) + v_inst_col.b * 40.0);
	vec3 base_c = mix(dust_dash_col * 0.72 + vec3(0.18, 0.22, 0.28), dust_sun_col * 1.18, sun_mix);
	base_c += dust_muzzle_col * (dust_muzzle_int * 0.55);
	base_c = mix(base_c, vec3(0.36, 0.92, 1.0) * 1.35, clamp(dust_ion_t * 0.65, 0.0, 0.65));

	float a = clamp(shape * v_inst_col.a * twinkle * dust_alpha_mul, 0.0, 0.72);
	ALBEDO = base_c * a;
	ALPHA = a;
}
"""

const MOTE_COUNT_DESKTOP: int = 38
const MOTE_COUNT_MOBILE: int = 20
const BOX_HALF := Vector3(0.62, 0.42, 0.58)
const BOX_Z_OFFSET: float = -0.36

var _mm_inst: MultiMeshInstance3D = null
var _mm: MultiMesh = null
var _mat: ShaderMaterial = null
var _count: int = 0
var _pos: PackedVector3Array = PackedVector3Array()
var _vel: PackedVector3Array = PackedVector3Array()
var _sizes: PackedFloat32Array = PackedFloat32Array()
var _seeds: PackedFloat32Array = PackedFloat32Array()
var _sun_weights: PackedFloat32Array = PackedFloat32Array()
var _eye_anchor: Vector3 = Vector3(0.0, 0.02, 0.12)
var _is_space: bool = true
var _elapsed: float = 0.0

func setup(eye_pos: Vector3, layer_mask: int, is_space_zero_g: bool = true) -> void:
	_eye_anchor = eye_pos
	_is_space = is_space_zero_g
	var is_mob: bool = SquadronState.is_mobile_mode()
	_count = MOTE_COUNT_MOBILE if is_mob else MOTE_COUNT_DESKTOP

	_pos.resize(_count)
	_vel.resize(_count)
	_sizes.resize(_count)
	_seeds.resize(_count)
	_sun_weights.resize(_count)

	var rng := RandomNumberGenerator.new()
	rng.seed = 420277
	for i in range(_count):
		var px: float = rng.randf_range(-BOX_HALF.x, BOX_HALF.x)
		var py: float = rng.randf_range(-BOX_HALF.y, BOX_HALF.y)
		var pz: float = rng.randf_range(-BOX_HALF.z, BOX_HALF.z)
		_pos[i] = Vector3(px, py, pz)
		_vel[i] = Vector3(rng.randf_range(-0.04, 0.04), rng.randf_range(-0.03, 0.03), rng.randf_range(-0.04, 0.04))
		_sizes[i] = rng.randf_range(0.0045, 0.0115)
		_seeds[i] = rng.randf()
		_sun_weights[i] = rng.randf_range(0.32, 1.0)

	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)

	_mm = MultiMesh.new()
	_mm.transform_format = MultiMesh.TRANSFORM_3D
	_mm.use_colors = true
	_mm.mesh = qm
	_mm.instance_count = _count

	var sh := Shader.new()
	sh.code = COCKPIT_DUST_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	_mat.render_priority = 4

	_mm_inst = MultiMeshInstance3D.new()
	_mm_inst.name = "CockpitZeroGDustMultiMesh"
	_mm_inst.multimesh = _mm
	_mm_inst.material_override = _mat
	_mm_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_mm_inst.layers = layer_mask
	_mm_inst.extra_cull_margin = 2.0
	add_child(_mm_inst)
	_write_instances(Vector3.ZERO, 0.0)

func set_render_layers(layer_mask: int) -> void:
	if _mm_inst != null and is_instance_valid(_mm_inst):
		_mm_inst.layers = layer_mask

func apply_hit_impulse(dir_local: Vector3, strength: float = 0.65) -> void:
	var imp: Vector3 = dir_local.normalized() * clampf(strength, 0.1, 2.0) if dir_local.length_squared() > 0.001 else Vector3(0.0, 0.25, 0.6)
	for i in range(_count):
		var s: float = _seeds[i]
		var jitter := Vector3(sin(s * 31.4) * 0.22, cos(s * 19.7) * 0.22, sin(s * 43.1) * 0.18)
		_vel[i] += (imp + jitter) * (0.45 + 0.55 * s)

func update_dust(
	delta: float,
	ang_vel: Vector3,
	accel_kick: float,
	sun_col: Color,
	dash_col: Color,
	muzzle_col: Color,
	muzzle_int: float,
	ion_t: float,
	eye_center: Vector3,
	is_space_zero_g: bool
) -> void:
	if _mm == null or _mm_inst == null or not is_instance_valid(_mm_inst):
		return
	var dt: float = minf(maxf(delta, 0.0), 0.05)
	_elapsed += dt
	_eye_anchor = eye_center
	_is_space = is_space_zero_g

	# Inertial force inside cabin: turning right pushes loose dust left; boosting pushes dust back (+Z)
	var inertia := Vector3(
		clampf(ang_vel.y * 0.42, -1.2, 1.2),
		clampf(-ang_vel.x * 0.36 + (0.0 if _is_space else -0.055), -1.2, 1.2),
		clampf(accel_kick * 0.55, -1.0, 1.6)
	)
	var damp: float = exp(-(1.45 if _is_space else 2.25) * dt)
	var ion_k: float = clampf(ion_t, 0.0, 1.0)
	var roll_swirl: float = clampf(ang_vel.z, -2.5, 2.5)

	for i in range(_count):
		var p: Vector3 = _pos[i]
		var v: Vector3 = _vel[i]
		var sd: float = _seeds[i]
		# Gentle Brownian zero-G float + tangential roll drift
		var brownian := Vector3(
			sin(_elapsed * (0.65 + sd * 0.8) + sd * 17.3),
			cos(_elapsed * (0.55 + sd * 0.7) + sd * 29.1),
			sin(_elapsed * (0.48 + sd * 0.6) + sd * 41.7)
		) * (0.055 if _is_space else 0.032)
		var roll_v := Vector3(-p.y, p.x, 0.0) * (roll_swirl * 0.48)
		var ion_j := Vector3(sin(_elapsed * 32.0 + sd * 50.0), cos(_elapsed * 29.0 + sd * 37.0), 0.0) * (ion_k * 0.38)
		v = v * damp + (inertia + brownian + roll_v + ion_j) * dt
		if v.length_squared() > 1.44:
			v = v.normalized() * 1.2
		p += v * dt
		# Seamless periodic wrap inside cabin volume
		if p.x > BOX_HALF.x:
			p.x -= BOX_HALF.x * 2.0
		elif p.x < -BOX_HALF.x:
			p.x += BOX_HALF.x * 2.0
		if p.y > BOX_HALF.y:
			p.y -= BOX_HALF.y * 2.0
		elif p.y < -BOX_HALF.y:
			p.y += BOX_HALF.y * 2.0
		if p.z > BOX_HALF.z:
			p.z -= BOX_HALF.z * 2.0
		elif p.z < -BOX_HALF.z:
			p.z += BOX_HALF.z * 2.0
		_pos[i] = p
		_vel[i] = v

	if _mat != null:
		_mat.set_shader_parameter("dust_sun_col", Vector3(sun_col.r, sun_col.g, sun_col.b))
		_mat.set_shader_parameter("dust_dash_col", Vector3(dash_col.r, dash_col.g, dash_col.b))
		_mat.set_shader_parameter("dust_muzzle_col", Vector3(muzzle_col.r, muzzle_col.g, muzzle_col.b))
		_mat.set_shader_parameter("dust_muzzle_int", clampf(muzzle_int, 0.0, 1.5))
		_mat.set_shader_parameter("dust_ion_t", ion_k)
		_mat.set_shader_parameter("dust_alpha_mul", 0.92 if _is_space else 0.62)

	_write_instances(ang_vel, ion_k)

func _write_instances(_ang_vel: Vector3, ion_k: float) -> void:
	var box_origin: Vector3 = _eye_anchor + Vector3(0.0, 0.0, BOX_Z_OFFSET)
	for i in range(_count):
		var p: Vector3 = _pos[i]
		var world_loc: Vector3 = box_origin + p
		var rel_eye: Vector3 = world_loc - _eye_anchor
		var dist_eye: float = rel_eye.length()

		# Softly fade at cabin box boundaries and exclude near-camera / direct central gunsight bore
		var edge_x: float = 1.0 - smoothstep(BOX_HALF.x * 0.72, BOX_HALF.x, absf(p.x))
		var edge_y: float = 1.0 - smoothstep(BOX_HALF.y * 0.72, BOX_HALF.y, absf(p.y))
		var edge_z: float = 1.0 - smoothstep(BOX_HALF.z * 0.72, BOX_HALF.z, absf(p.z))
		var near_fade: float = smoothstep(0.14, 0.30, dist_eye)
		var bore_r: float = Vector2(rel_eye.x, rel_eye.y).length()
		var gunsight_clear: float = 1.0 if rel_eye.z > -0.10 else smoothstep(0.08, 0.22, bore_r)
		var alpha: float = clampf(edge_x * edge_y * edge_z * near_fade * gunsight_clear * (0.42 + 0.36 * _sun_weights[i] + ion_k * 0.20), 0.0, 0.85)

		var sz: float = _sizes[i] * (1.0 + ion_k * 0.25)
		var xf := Transform3D(Basis.IDENTITY.scaled(Vector3(sz, sz, sz)), world_loc)
		_mm.set_instance_transform(i, xf)
		_mm.set_instance_color(i, Color(_sun_weights[i], _seeds[i], fract_f(_seeds[i] * 7.31), alpha))

static func fract_f(v: float) -> float:
	return v - floorf(v)

func get_mote_count() -> int:
	return _count
