class_name ExtendedTheaters
extends Node3D

# Godot Squadrons v0.12.0 - Extended Theaters & Flyable Capital Interiors (AAA Polish Pass):
# - Triplanar PBR panel-lined hull materials (deathstar_hull / imperial_hull / micro_terrain).
# - Unobstructed sightlines straight through Flyable Lucrehulk & DS2 Reactor Core cathedrals.
# - Procedural turbulent solar plasma granulation & corona on Star Forge's Rakatan star.
# - Translucent striated golden-amber dust ring shader on Geonosis Asteroid Ring.
# - World-space anti-faceted Mustafar lava caldera (dark basalt crust + glowing crimson-orange rivers)
#   with clustered jagged volcanic crags.
# - Midnight-indigo Exegol cloud sea + volumetric banks + jagged recursive branching Force Lightning.
# Compatible with Desktop Forward+ and Mobile Vulkan. Strictly 7-bit ASCII.

signal reactor_destroyed_notice(title: String, col: Color)

const MUSTAFAR_LAVA_SHADER := """
shader_type spatial;
render_mode cull_back, specular_schlick_ggx;

uniform float time_scale = 0.05;
varying vec3 v_wpos;

void vertex() {
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
		mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	mat2 r = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8));
	for (int i = 0; i < 5; i++) {
		v += a * n2(p);
		p = r * p * 2.04 + vec2(1.7, -1.1);
		a *= 0.5;
	}
	return v;
}

void fragment() {
	// Seamless world-space XZ sampling -> ZERO triangle/UV faceting!
	vec2 wp = v_wpos.xz * 0.0028;
	vec2 warp = vec2(fbm(wp * 1.4 + vec2(0.0, TIME * time_scale * 0.5)), fbm(wp * 1.4 + vec2(5.2, 1.3 - TIME * time_scale * 0.35)));
	float f1 = fbm(wp * 1.85 + warp * 0.95 + vec2(TIME * time_scale * 0.25, -TIME * time_scale * 0.55));
	float f2 = fbm(wp * 4.2 - warp * 0.65 + vec2(-TIME * time_scale * 0.15, TIME * time_scale * 0.32));
	float vein = abs(f1 * 0.72 + f2 * 0.28 - 0.50);
	// ~78% dark scorched basalt crust, ~22% narrow glowing incandescent orange-crimson magma rivers
	float river = 1.0 - smoothstep(0.024, 0.082, vein);
	float hot_core = 1.0 - smoothstep(0.0, 0.022, vein);
	float ember_crack = (1.0 - smoothstep(0.08, 0.15, vein)) * 0.22;
	float rock_tex = fbm(wp * 14.0);
	vec3 basalt = vec3(0.028, 0.022, 0.022) + vec3(0.032, 0.022, 0.018) * rock_tex;
	vec3 magma_edge = vec3(0.82, 0.11, 0.012);
	vec3 magma_mid = vec3(1.0, 0.36, 0.035);
	vec3 magma_hot = vec3(1.0, 0.74, 0.18);
	vec3 lava_col = mix(magma_edge, magma_mid, river);
	lava_col = mix(lava_col, magma_hot, hot_core);
	// Moderate calibrated emission so ACES preserves rich red-orange instead of blowing to white
	float e_mul = river * 2.15 + hot_core * 0.95 + ember_crack * 0.55;
	ALBEDO = mix(basalt, vec3(0.18, 0.04, 0.015), river * 0.55);
	ROUGHNESS = mix(0.92, 0.36, river);
	METALLIC = 0.08;
	EMISSION = lava_col * e_mul;
}
"""

const SOLAR_STAR_SHADER := """
shader_type spatial;
render_mode unshaded, cull_back, fog_disabled;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(mix(h31(i), h31(i + vec3(1,0,0)), f.x), mix(h31(i + vec3(0,1,0)), h31(i + vec3(1,1,0)), f.x), f.y),
		mix(mix(h31(i + vec3(0,0,1)), h31(i + vec3(1,0,1)), f.x), mix(h31(i + vec3(0,1,1)), h31(i + vec3(1,1,1)), f.x), f.y),
		f.z
	);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 4; i++) {
		v += a * n3(p);
		p = p * 2.06 + vec3(1.9, -1.3, 0.7);
		a *= 0.5;
	}
	return v;
}

void fragment() {
	vec3 n = normalize(NORMAL);
	vec3 v = normalize(VIEW);
	float ndv = clamp(dot(n, v), 0.0, 1.0);
	float gran = fbm3(n * 5.2 + vec3(TIME * 0.08, -TIME * 0.05, TIME * 0.04));
	float spots = smoothstep(0.32, 0.78, fbm3(n * 2.8 - vec3(TIME * 0.03, TIME * 0.06, 0.0)));
	float limb = pow(ndv, 0.62);
	float rim_flare = pow(1.0 - ndv, 3.2);
	vec3 deep_red = vec3(0.75, 0.16, 0.02);
	vec3 orange_p = vec3(1.0, 0.48, 0.08);
	vec3 white_hot = vec3(1.0, 0.92, 0.62);
	vec3 col = mix(deep_red, orange_p, gran * 0.8 + spots * 0.25);
	col = mix(col, white_hot, clamp(pow(gran, 1.8) * limb + rim_flare * 0.25, 0.0, 1.0));
	ALBEDO = col * (0.85 + limb * 1.45 + rim_flare * 1.15);
}
"""

const SOLAR_CORONA_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_front, fog_disabled;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float halo = pow(clamp(1.0 - ndv, 0.0, 1.0), 2.4) * 1.4;
	float edge = smoothstep(0.0, 0.45, ndv);
	ALBEDO = vec3(1.0, 0.42, 0.10) * halo * edge * 1.9;
	ALPHA = clamp(halo * edge * 0.68, 0.0, 0.80);
}
"""

const PLANET_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float band = smoothstep(0.42, 0.48, r) * (1.0 - smoothstep(0.92, 0.99, r));
	float stria1 = 0.5 + 0.5 * sin(r * 118.0);
	float stria2 = 0.5 + 0.5 * sin(r * 46.0 + 1.4);
	float gap = smoothstep(0.04, 0.12, abs(r - 0.72));
	float dens = band * gap * (0.28 + 0.42 * stria1 + 0.30 * stria2);
	vec3 col = mix(vec3(0.48, 0.32, 0.18), vec3(0.88, 0.66, 0.40), stria2);
	ALBEDO = col;
	ALPHA = clamp(dens * 0.46, 0.0, 0.52);
}
"""

const PLASMA_BEAM_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 beam_col : source_color = vec3(1.0, 0.56, 0.16);
uniform vec3 core_col : source_color = vec3(1.0, 0.94, 0.78);
uniform float intensity = 3.8;
uniform float pulse_speed = 7.0;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float core = pow(ndv, 3.0);
	float sheath = pow(ndv, 1.35);
	float pulse = 0.85 + 0.15 * sin(TIME * pulse_speed - UV.y * 16.0);
	ALBEDO = mix(beam_col, core_col, core * 0.78) * (sheath * 0.65 + core * 0.85) * intensity * pulse;
	ALPHA = clamp(sheath, 0.0, 0.92);
}
"""

const FORCE_BOLT_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 bolt_col : source_color = vec3(0.36, 0.78, 1.0);
uniform float intensity = 3.6;

void fragment() {
	ALBEDO = bolt_col * intensity;
	ALPHA = 0.92;
}
"""

class ReactorCoreTarget extends Node3D:
	signal core_destroyed(core_name: String, world_pos: Vector3)
	var display_name: String = "MAIN REACTOR"
	var faction: String = "empire"
	var alive: bool = true
	var hp: float = 420.0
	var max_hp: float = 420.0
	var hit_radius: float = 34.0
	var shield_gen: bool = false
	var is_shield_gen: bool = false
	var velocity_world: Vector3 = Vector3.ZERO
	var _rings: Array[Node3D] = []
	var _core_mat: StandardMaterial3D = null
	var _omni: OmniLight3D = null
	var _vfx: SpaceVFX = null
	var _pulse_t: float = 0.0
	var _base_col: Color = Color(0.28, 0.82, 1.0)
	var _base_energy: float = 12.0

	func setup_core(p_name: String, p_faction: String, p_hp: float, radius: float, col: Color, p_vfx: SpaceVFX) -> void:
		display_name = p_name
		faction = p_faction
		hp = p_hp
		max_hp = p_hp
		hit_radius = radius
		_base_col = col
		_vfx = p_vfx

		var sm := SphereMesh.new()
		sm.radius = radius * 0.56
		sm.height = radius * 1.12
		sm.radial_segments = 24
		sm.rings = 16
		_core_mat = StandardMaterial3D.new()
		_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_core_mat.albedo_color = col.lerp(Color.WHITE, 0.45)
		_core_mat.emission_enabled = true
		_core_mat.emission = col
		_core_mat.emission_energy_multiplier = 4.2
		var core_mi := MeshInstance3D.new()
		core_mi.mesh = sm
		core_mi.material_override = _core_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(core_mi)

		var r_mat := StandardMaterial3D.new()
		r_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		r_mat.albedo_color = col
		r_mat.emission_enabled = true
		r_mat.emission = col
		r_mat.emission_energy_multiplier = 2.8
		for ri in range(3):
			var tm := TorusMesh.new()
			tm.inner_radius = radius * (0.76 + float(ri) * 0.14)
			tm.outer_radius = tm.inner_radius + radius * 0.055
			tm.rings = 28
			tm.ring_segments = 10
			var rmi := MeshInstance3D.new()
			rmi.mesh = tm
			rmi.material_override = r_mat
			rmi.rotation_degrees = Vector3(float(ri) * 52.0, float(ri) * 38.0, 0.0)
			rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(rmi)
			_rings.append(rmi)

		_omni = OmniLight3D.new()
		_omni.light_color = col
		_omni.light_energy = _base_energy
		_omni.omni_range = radius * 12.0
		_omni.light_volumetric_fog_energy = 0.0
		_omni.shadow_enabled = false
		add_child(_omni)
		if _vfx != null:
			_vfx.register_target(self)

	func apply_hit(dmg: float, _from_player: bool = false) -> void:
		if not alive or dmg <= 0.0:
			return
		hp -= dmg
		if _core_mat != null:
			_core_mat.emission_energy_multiplier = 6.5
		if hp <= 0.0:
			alive = false
			hp = 0.0
			visible = false
			var wp := global_position
			if _vfx != null:
				_vfx.spawn_explosion(wp, 9.5, Color(1.0, 0.62, 0.18), true)
				_vfx.spawn_explosion(wp + Vector3(24.0, 12.0, -18.0), 7.2, _base_col, true)
				_vfx.spawn_explosion(wp + Vector3(-22.0, -10.0, 22.0), 6.8, Color(1.0, 0.44, 0.12), true)
			core_destroyed.emit(display_name, wp)

	func _process(delta: float) -> void:
		if not alive:
			return
		var dt := minf(delta, 0.05)
		_pulse_t += dt
		for i in range(_rings.size()):
			var spd := 0.55 + float(i) * 0.28
			_rings[i].rotate_y(spd * dt * (1.0 if i % 2 == 0 else -1.0))
			_rings[i].rotate_x(spd * 0.42 * dt)
		var pw := 0.88 + 0.18 * sin(_pulse_t * 4.8)
		if _core_mat != null:
			_core_mat.emission_energy_multiplier = lerpf(_core_mat.emission_energy_multiplier, 4.2 * pw, 1.0 - exp(-8.0 * dt))
		if _omni != null:
			_omni.light_energy = _base_energy * pw

var _tid: String = ""
var _anim_t: float = 0.0
var _seismic_cd: float = 3.2
var _lightning_cd: float = 1.4
var _welding_lights: Array[OmniLight3D] = []
var _exegol_bolts: Array[Node3D] = []
var _exegol_light: OmniLight3D = null
var _star_forge_beam: MeshInstance3D = null
var _starkiller_beam: MeshInstance3D = null
var _reactor_chase_t: float = -1.0
var _reactor_core_pos: Vector3 = Vector3.ZERO

static func _make_pbr_mat(col: Color, met: float = 0.72, rough: float = 0.38, emit_col: Color = Color(0, 0, 0), emit_e: float = 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.metallic = met
	m.roughness = rough
	if emit_e > 0.001:
		m.emission_enabled = true
		m.emission = emit_col
		m.emission_energy_multiplier = emit_e
	return m

static func _make_hull_mat(base_prefix: String, tint: Color, uv_scale: float, use_emit: bool, met: float, rough: float, emit_tint: Color = Color(0, 0, 0), emit_e: float = 0.0) -> Material:
	if FileAccess.file_exists(base_prefix + "_albedo.jpg"):
		return ShipCatalog.make_triplanar_pbr(base_prefix, tint, uv_scale, use_emit, met, rough, 1.35, emit_tint, emit_e)
	return _make_pbr_mat(tint, met, rough, emit_tint, emit_e)

static func _make_box(parent: Node3D, sz: Vector3, pos: Vector3, mat: Material, rot_deg: Vector3 = Vector3.ZERO, shadows: bool = false) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = sz
	mi.mesh = bm
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)
	return mi

static func _orient_cyl(mi: MeshInstance3D, p0: Vector3, p1: Vector3) -> void:
	var diff := p1 - p0
	var dlen := diff.length()
	if dlen < 0.01:
		return
	var d := diff / dlen
	var ref_v := Vector3.UP if absf(d.y) < 0.94 else Vector3.RIGHT
	var rt := ref_v.cross(d).normalized()
	var fw := rt.cross(d).normalized()
	mi.global_transform = Transform3D(Basis(rt, d, fw), (p0 + p1) * 0.5)

static func _subdivide_bolt_pts(a: Vector3, b: Vector3, depth: int, jitter: float, rng: RandomNumberGenerator) -> Array[Vector3]:
	var pts: Array[Vector3] = [a, b]
	var cur_j := jitter
	for _d in range(depth):
		var nxt: Array[Vector3] = []
		for i in range(pts.size() - 1):
			var p0: Vector3 = pts[i]
			var p1: Vector3 = pts[i + 1]
			var mid: Vector3 = (p0 + p1) * 0.5
			var seg_l := p0.distance_to(p1)
			mid += Vector3(rng.randf_range(-1.0, 1.0), rng.randf_range(-0.35, 0.35), rng.randf_range(-0.6, 0.6)) * (seg_l * cur_j)
			nxt.append(p0)
			nxt.append(mid)
		nxt.append(pts[pts.size() - 1])
		pts = nxt
		cur_j *= 0.62
	return pts

static func _emit_ribbon_strip(im: ImmediateMesh, pts: Array[Vector3], w0: float, w1: float) -> void:
	if pts.size() < 2:
		return
	im.surface_begin(Mesh.PRIMITIVE_TRIANGLE_STRIP)
	for i in range(pts.size()):
		var t := float(i) / float(pts.size() - 1)
		var w := lerpf(w0, w1, t)
		var p := pts[i]
		var dir := (pts[mini(i + 1, pts.size() - 1)] - pts[maxi(i - 1, 0)]).normalized()
		var side := dir.cross(Vector3.FORWARD)
		if side.length_squared() < 0.01:
			side = Vector3.RIGHT
		side = side.normalized() * w
		im.surface_add_vertex(p - side)
		im.surface_add_vertex(p + side)
	im.surface_end()

static func _build_jagged_force_bolt(seed_val: int, height_m: float, core_mat: ShaderMaterial, glow_mat: ShaderMaterial) -> Node3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var grp := Node3D.new()
	var core_im := ImmediateMesh.new()
	var glow_im := ImmediateMesh.new()

	var trunk := _subdivide_bolt_pts(Vector3(0.0, height_m * 0.5, 0.0), Vector3(rng.randf_range(-85.0, 85.0), -height_m * 0.5, rng.randf_range(-40.0, 40.0)), 4, 0.34, rng)
	_emit_ribbon_strip(core_im, trunk, 3.8, 1.4)
	_emit_ribbon_strip(glow_im, trunk, 12.5, 4.8)

	# 4 jagged forked branches splitting off the main trunk
	for bi in range(4):
		var idx := clampi(2 + bi * 3, 1, trunk.size() - 2)
		var start_p := trunk[idx]
		var side_x := -1.0 if (bi % 2 == 0) else 1.0
		var end_p := start_p + Vector3(side_x * rng.randf_range(95.0, 210.0), -rng.randf_range(160.0, 320.0), rng.randf_range(-65.0, 65.0))
		var branch := _subdivide_bolt_pts(start_p, end_p, 3, 0.38, rng)
		_emit_ribbon_strip(core_im, branch, 2.2, 0.5)
		_emit_ribbon_strip(glow_im, branch, 7.2, 1.8)

	var core_mi := MeshInstance3D.new()
	core_mi.mesh = core_im
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	grp.add_child(core_mi)

	var glow_mi := MeshInstance3D.new()
	glow_mi.mesh = glow_im
	glow_mi.material_override = glow_mat
	glow_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	grp.add_child(glow_mi)
	return grp

func build_flyable_lucrehulk(
	parent: Node3D,
	center: Vector3,
	yaw_deg: float,
	vfx: SpaceVFX,
	radar_contacts: Array,
	enemy_units: Array[Node3D],
	extra_subs: Array
) -> Node3D:
	var root := Node3D.new()
	root.name = "FlyableLucrehulk"
	root.position = center
	root.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	parent.add_child(root)

	var hull_mat := _make_hull_mat("res://assets/textures/deathstar_hull", Color(0.56, 0.60, 0.66), 0.014, true, 0.78, 0.42, Color(0.65, 0.80, 1.0), 0.16)
	var trim_mat := _make_hull_mat("res://assets/textures/imperial_hull", Color(0.36, 0.40, 0.46), 0.018, true, 0.82, 0.38, Color(0.55, 0.76, 1.0), 0.12)
	var deck_mat := _make_hull_mat("res://assets/textures/deathstar_hull", Color(0.28, 0.31, 0.36), 0.022, false, 0.74, 0.48)
	var amber_mat := _make_pbr_mat(Color(1.0, 0.72, 0.24), 0.15, 0.22, Color(1.0, 0.62, 0.14), 3.4)
	var cyan_mat := _make_pbr_mat(Color(0.28, 0.86, 1.0), 0.15, 0.22, Color(0.24, 0.80, 1.0), 3.2)
	var exit_mat := _make_pbr_mat(Color(0.28, 1.0, 0.56), 0.15, 0.22, Color(0.22, 0.96, 0.46), 3.0)

	# 1. Outer armored crescent ring jaws (panel-lined PBR hull!)
	var ring_r := 520.0
	var seg_count := 18
	for side_s in [-1.0, 1.0]:
		var s_f := float(side_s)
		for i in range(seg_count):
			var frac := float(i) / float(seg_count - 1)
			var ang: float = deg_to_rad(lerpf(26.0, 154.0, frac)) * s_f
			var px := sin(ang) * ring_r
			var pz := cos(ang) * ring_r
			var rot_y := rad_to_deg(ang)
			_make_box(root, Vector3(135.0, 92.0, 185.0), Vector3(px, 0.0, pz), hull_mat, Vector3(0.0, rot_y, 0.0))
			_make_box(root, Vector3(148.0, 18.0, 165.0), Vector3(px, 50.0, pz), trim_mat, Vector3(0.0, rot_y, 0.0))
			_make_box(root, Vector3(148.0, 16.0, 165.0), Vector3(px, -48.0, pz), trim_mat, Vector3(0.0, rot_y, 0.0))
			if i % 3 == 1:
				var ix := sin(ang) * (ring_r - 72.0)
				var iz := cos(ang) * (ring_r - 72.0)
				_make_box(root, Vector3(10.0, 8.0, 46.0), Vector3(ix, 26.0, iz), amber_mat, Vector3(0.0, rot_y, 0.0))
				_make_box(root, Vector3(10.0, 8.0, 46.0), Vector3(ix, -24.0, iz), amber_mat, Vector3(0.0, rot_y, 0.0))

	# Front jaw pincers framing the huge illuminated 170m x 78m Main Hangar Mouth (+Z side)
	for side_s in [-1.0, 1.0]:
		var s_f := float(side_s)
		_make_box(root, Vector3(88.0, 108.0, 210.0), Vector3(s_f * 129.0, 0.0, 420.0), hull_mat)
		_make_box(root, Vector3(6.0, 86.0, 8.0), Vector3(s_f * 86.0, 0.0, 522.0), cyan_mat)
		_make_box(root, Vector3(54.0, 68.0, 72.0), Vector3(s_f * 355.0, 78.0, 280.0), trim_mat)
	for ci in range(4):
		var cz := 545.0 + float(ci) * 62.0
		_make_box(root, Vector3(28.0, 3.0, 6.0), Vector3(-28.0, -39.0, cz), amber_mat, Vector3(0.0, 28.0, 0.0))
		_make_box(root, Vector3(28.0, 3.0, 6.0), Vector3(28.0, -39.0, cz), amber_mat, Vector3(0.0, -28.0, 0.0))

	# 2. Flyable 420m Interior Hangar Bay Deck
	_make_box(root, Vector3(196.0, 8.0, 430.0), Vector3(0.0, -45.0, 300.0), deck_mat)
	_make_box(root, Vector3(196.0, 8.0, 430.0), Vector3(0.0, 45.0, 300.0), deck_mat)
	for side_s in [-1.0, 1.0]:
		var s_f := float(side_s)
		_make_box(root, Vector3(10.0, 88.0, 430.0), Vector3(s_f * 94.0, 0.0, 300.0), hull_mat)
		_make_box(root, Vector3(4.0, 2.0, 410.0), Vector3(s_f * 56.0, -40.0, 300.0), amber_mat)
		_make_box(root, Vector3(3.5, 2.0, 410.0), Vector3(s_f * 42.0, 40.0, 300.0), cyan_mat)

	for ai in range(7):
		var az := 480.0 - float(ai) * 62.0
		_make_box(root, Vector3(188.0, 10.0, 10.0), Vector3(0.0, 38.0, az), trim_mat)
		_make_box(root, Vector3(12.0, 84.0, 12.0), Vector3(-84.0, 0.0, az), trim_mat)
		_make_box(root, Vector3(12.0, 84.0, 12.0), Vector3(84.0, 0.0, az), trim_mat)
		if ai % 2 == 0:
			var bay_l := OmniLight3D.new()
			bay_l.light_color = Color(0.55, 0.84, 1.0) if ai % 4 == 0 else Color(1.0, 0.76, 0.38)
			bay_l.light_energy = 7.5
			bay_l.omni_range = 175.0
			bay_l.light_volumetric_fog_energy = 0.0
			bay_l.position = Vector3(0.0, 28.0, az)
			root.add_child(bay_l)

	var pod_glbs := [
		"res://assets/og/container_a.glb",
		"res://assets/og/container_i.glb",
		"res://assets/fotg/hangar/container_green.glb",
		"res://assets/fotg/hangar/container_red.glb",
	]
	for pi in range(6):
		var pz := 450.0 - float(pi) * 62.0
		for side_s in [-1.0, 1.0]:
			var s_f := float(side_s)
			var gp: String = pod_glbs[(pi + (1 if s_f > 0.0 else 0)) % pod_glbs.size()]
			if FileAccess.file_exists(gp):
				var pod := ShipCatalog.instantiate_glb(gp, 24.0, 90.0 * s_f, false)
				pod.position = Vector3(s_f * 68.0, -32.0, pz)
				CinemaFX._disable_shadow_recursive(pod)
				root.add_child(pod)
			if pi % 2 == 1 and FileAccess.file_exists("res://assets/fotg/vulture.glb"):
				var vd := ShipCatalog.instantiate_glb("res://assets/fotg/vulture.glb", 11.0, -90.0 * s_f, false)
				vd.position = Vector3(s_f * 66.0, 18.0, pz)
				CinemaFX._disable_shadow_recursive(vd)
				root.add_child(vd)

	# 3. Spherical Main Reactor Core Cathedral - SKIP ribs blocking the front/rear flight axis!
	for ri in range(8):
		var ry_deg := float(ri) * 22.5
		if absf(sin(deg_to_rad(ry_deg))) < 0.36:
			continue
		var tm := TorusMesh.new()
		tm.inner_radius = 142.0
		tm.outer_radius = 156.0
		tm.rings = 32
		tm.ring_segments = 8
		var rib := MeshInstance3D.new()
		rib.mesh = tm
		rib.material_override = hull_mat
		rib.rotation_degrees = Vector3(0.0, ry_deg, 90.0)
		rib.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(rib)
	for pol in [-1.0, 1.0]:
		var cap := MeshInstance3D.new()
		var ccm := SphereMesh.new()
		ccm.radius = 154.0
		ccm.height = 110.0
		ccm.is_hemisphere = true
		cap.mesh = ccm
		cap.material_override = hull_mat
		cap.position = Vector3(0.0, float(pol) * 102.0, 0.0)
		cap.rotation_degrees = Vector3(0.0 if float(pol) > 0.0 else 180.0, 0.0, 0.0)
		cap.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(cap)
	for ci in range(4):
		var ang := deg_to_rad(45.0 + float(ci) * 90.0)
		_make_box(root, Vector3(6.0, 210.0, 6.0), Vector3(cos(ang) * 112.0, 0.0, sin(ang) * 112.0), cyan_mat)

	# 4. Rear Escape Exit Tunnel (-Z side)
	_make_box(root, Vector3(176.0, 8.0, 390.0), Vector3(0.0, -45.0, -320.0), deck_mat)
	_make_box(root, Vector3(176.0, 8.0, 390.0), Vector3(0.0, 45.0, -320.0), deck_mat)
	for side_s in [-1.0, 1.0]:
		var s_f := float(side_s)
		_make_box(root, Vector3(10.0, 88.0, 390.0), Vector3(s_f * 84.0, 0.0, -320.0), hull_mat)
		_make_box(root, Vector3(6.0, 84.0, 8.0), Vector3(s_f * 76.0, 0.0, -512.0), exit_mat)
		_make_box(root, Vector3(4.0, 2.0, 360.0), Vector3(s_f * 54.0, -40.0, -320.0), exit_mat)

	# 5. Central Destructible Reactor Core (100% clear unobstructed sightline!)
	var core := ReactorCoreTarget.new()
	core.name = "LucrehulkMainReactor"
	root.add_child(core)
	core.position = Vector3.ZERO
	core.setup_core("LUCREHULK MAIN REACTOR", "empire", 420.0, 34.0, Color(0.28, 0.84, 1.0), vfx)
	core.core_destroyed.connect(func(c_name: String, wp: Vector3):
		reactor_destroyed_notice.emit(c_name + " DESTROYED - ESCAPE!", Color(1.0, 0.56, 0.16))
		if vfx != null:
			vfx.spawn_explosion(wp + Vector3(0.0, 28.0, 90.0), 8.2, Color(1.0, 0.52, 0.14), true)
	)
	enemy_units.append(core)
	extra_subs.append(core)
	radar_contacts.append({"node": core, "team": "capital"})
	return root

func build_theater(
	tid: String,
	battle_root: Node3D,
	surface_root: Node3D,
	vfx: SpaceVFX,
	radar_contacts: Array,
	enemy_units: Array[Node3D],
	extra_subs: Array,
	tumbling_asteroids: Array,
	_collision_spheres: Array
) -> void:
	_tid = tid
	match tid:
		"lucrehulk_dock":
			_build_lucrehulk_dock(battle_root, vfx, radar_contacts, enemy_units, extra_subs)
		"fondor":
			_build_fondor(battle_root, vfx)
		"star_forge":
			_build_star_forge(battle_root, vfx)
		"geonosis_rings":
			_build_geonosis_rings(battle_root, vfx, tumbling_asteroids)
		"mustafar":
			_build_mustafar(surface_root, vfx)
		"ds2_reactor":
			_build_ds2_reactor(battle_root, vfx, radar_contacts, enemy_units, extra_subs)
		"vong_coruscant":
			_build_vong_coruscant(battle_root, vfx)
		"starkiller_base":
			_build_starkiller_base(battle_root, vfx)
		"supremacy_dqar":
			_build_supremacy_dqar(battle_root, vfx)
		"exegol":
			_build_exegol(surface_root, vfx)

func _build_lucrehulk_dock(root: Node3D, vfx: SpaceVFX, radar_contacts: Array, enemy_units: Array[Node3D], extra_subs: Array) -> void:
	var spire_mat := _make_hull_mat("res://assets/textures/imperial_hull", Color(0.28, 0.48, 0.72), 0.012, true, 0.84, 0.34, Color(0.26, 0.56, 1.0), 0.14)
	var gold_mat := _make_pbr_mat(Color(1.0, 0.72, 0.22), 0.25, 0.22, Color(1.0, 0.64, 0.14), 2.8)
	var spoke_mat := _make_hull_mat("res://assets/textures/deathstar_hull", Color(0.42, 0.48, 0.56), 0.018, false, 0.78, 0.40)

	var spire := MeshInstance3D.new()
	var scm := CylinderMesh.new()
	scm.top_radius = 48.0
	scm.bottom_radius = 62.0
	scm.height = 3600.0
	scm.radial_segments = 24
	spire.mesh = scm
	spire.material_override = spire_mat
	spire.position = Vector3(110.0, 0.0, -1450.0)
	spire.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(spire)

	var ring_ys := [-720.0, -410.0, -120.0, 180.0, 480.0, 790.0]
	var ring_rs := [420.0, 340.0, 460.0, 380.0, 430.0, 310.0]
	for i in range(ring_ys.size()):
		var r_grp := Node3D.new()
		r_grp.position = Vector3(110.0, ring_ys[i], -1450.0)
		root.add_child(r_grp)
		var rr: float = ring_rs[i]
		var tm := TorusMesh.new()
		tm.inner_radius = rr - 22.0
		tm.outer_radius = rr + 22.0
		tm.rings = 40
		tm.ring_segments = 10
		var r_mi := MeshInstance3D.new()
		r_mi.mesh = tm
		r_mi.material_override = spire_mat
		r_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		r_grp.add_child(r_mi)
		var gtm := TorusMesh.new()
		gtm.inner_radius = rr + 19.0
		gtm.outer_radius = rr + 26.0
		gtm.rings = 40
		gtm.ring_segments = 8
		var g_mi := MeshInstance3D.new()
		g_mi.mesh = gtm
		g_mi.material_override = gold_mat
		g_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		r_grp.add_child(g_mi)
		for si in range(6):
			_make_box(r_grp, Vector3(18.0, 12.0, rr * 1.92), Vector3.ZERO, spoke_mat, Vector3(0.0, rad_to_deg(float(si) * PI / 3.0), 0.0))

	var docked_specs := [
		["res://assets/fotg/lucrehulk.glb", 920.0, Vector3(-680.0, 480.0, -1450.0), 18.0],
		["res://assets/og/bblucrehulk.glb", 880.0, Vector3(880.0, 180.0, -1480.0), -26.0],
		["res://assets/fotg/lucrehulk.glb", 840.0, Vector3(790.0, -410.0, -1380.0), -14.0],
	]
	for ds in docked_specs:
		var gp: String = str(ds[0])
		if FileAccess.file_exists(gp):
			var lh := ShipCatalog.instantiate_glb(gp, float(ds[1]), float(ds[3]))
			lh.position = ds[2]
			CinemaFX._disable_shadow_recursive(lh)
			root.add_child(lh)

	build_flyable_lucrehulk(root, Vector3(0.0, 118.0, -720.0), 0.0, vfx, radar_contacts, enemy_units, extra_subs)

	for es in [
		["res://assets/fotg/venator.glb", 680.0, Vector3(-640.0, 90.0, -280.0), 152.0],
		["res://assets/og/acclamator.glb", 420.0, Vector3(580.0, 40.0, -340.0), -148.0],
	]:
		if FileAccess.file_exists(str(es[0])):
			var ship := ShipCatalog.instantiate_glb(str(es[0]), float(es[1]), float(es[3]))
			ship.position = es[2]
			CinemaFX._disable_shadow_recursive(ship)
			root.add_child(ship)
	vfx.spawn_explosion(Vector3(-420.0, 260.0, -1180.0), 5.2, Color(1.0, 0.56, 0.14))
	vfx.spawn_explosion(Vector3(490.0, 185.0, -1090.0), 4.8, Color(1.0, 0.48, 0.12))

func _build_fondor(root: Node3D, vfx: SpaceVFX) -> void:
	var steel_mat := _make_hull_mat("res://assets/textures/deathstar_hull", Color(0.52, 0.56, 0.62), 0.016, true, 0.80, 0.40, Color(0.45, 0.72, 1.0), 0.12)
	var trim_mat := _make_hull_mat("res://assets/textures/imperial_hull", Color(0.38, 0.42, 0.48), 0.022, false, 0.84, 0.36)
	var light_mat := _make_pbr_mat(Color(1.0, 0.78, 0.36), 0.15, 0.20, Color(1.0, 0.68, 0.22), 3.0)
	var cyan_mat := _make_pbr_mat(Color(0.32, 0.82, 1.0), 0.15, 0.20, Color(0.28, 0.78, 1.0), 2.6)

	var dock := Node3D.new()
	dock.position = Vector3(0.0, 130.0, -680.0)
	dock.rotation_degrees = Vector3(0.0, -24.0, 0.0)
	root.add_child(dock)

	for sx in [-1.0, 1.0]:
		var xf := float(sx)
		for sy in [-1.0, 1.0]:
			var yf := float(sy)
			_make_box(dock, Vector3(26.0, 26.0, 960.0), Vector3(xf * 240.0, yf * 165.0, 0.0), steel_mat)
			_make_box(dock, Vector3(6.0, 6.0, 920.0), Vector3(xf * 224.0, yf * 150.0, 0.0), cyan_mat)
		# Mid-side gantry rails & cranes
		_make_box(dock, Vector3(14.0, 14.0, 940.0), Vector3(xf * 240.0, 0.0, 0.0), trim_mat)
		# Docked cargo pod rows along outer shipyard rails
		for pi in range(3):
			var gp := "res://assets/og/container_a.glb" if pi % 2 == 0 else "res://assets/og/container_i.glb"
			if FileAccess.file_exists(gp):
				var cpod := ShipCatalog.instantiate_glb(gp, 38.0, 90.0 * xf, false)
				cpod.position = Vector3(xf * 268.0, -145.0, -260.0 + float(pi) * 260.0)
				CinemaFX._disable_shadow_recursive(cpod)
				dock.add_child(cpod)

	for zi in range(6):
		var zc := -420.0 + float(zi) * 168.0
		_make_box(dock, Vector3(506.0, 22.0, 22.0), Vector3(0.0, 165.0, zc), steel_mat)
		_make_box(dock, Vector3(506.0, 22.0, 22.0), Vector3(0.0, -165.0, zc), steel_mat)
		_make_box(dock, Vector3(22.0, 352.0, 22.0), Vector3(-240.0, 0.0, zc), steel_mat)
		_make_box(dock, Vector3(22.0, 352.0, 22.0), Vector3(240.0, 0.0, zc), steel_mat)
		# Diagonal structural truss cross-braces between bays
		if zi < 5:
			var zm := zc + 84.0
			for sx in [-1.0, 1.0]:
				var xf := float(sx)
				_make_box(dock, Vector3(8.0, 8.0, 340.0), Vector3(xf * 240.0, 0.0, zm), trim_mat, Vector3(62.0, 0.0, 0.0))
				_make_box(dock, Vector3(8.0, 8.0, 340.0), Vector3(xf * 240.0, 0.0, zm), trim_mat, Vector3(-62.0, 0.0, 0.0))
		if zi % 2 == 1:
			_make_box(dock, Vector3(14.0, 14.0, 14.0), Vector3(-165.0, -60.0, zc), light_mat)
			var wl := OmniLight3D.new()
			wl.light_color = Color(1.0, 0.68, 0.24)
			wl.light_energy = 10.0
			wl.omni_range = 240.0
			wl.light_volumetric_fog_energy = 0.0
			wl.position = Vector3(140.0 if zi == 3 else -140.0, 40.0, zc)
			dock.add_child(wl)
			_welding_lights.append(wl)

	var isd_dock := ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 780.0, 180.0)
	isd_dock.position = Vector3(0.0, -10.0, 0.0)
	CinemaFX._disable_shadow_recursive(isd_dock)
	dock.add_child(isd_dock)

	for st in [
		["res://assets/og/golan1.glb", 260.0, Vector3(-620.0, 210.0, -520.0), 32.0],
		["res://assets/og/golan2.glb", 320.0, Vector3(640.0, 160.0, -860.0), -44.0],
		["res://assets/og/golan3.glb", 360.0, Vector3(-480.0, -80.0, -1240.0), 18.0],
		["res://assets/og/raider_corvette.glb", 160.0, Vector3(380.0, 90.0, -280.0), -138.0],
	]:
		if FileAccess.file_exists(str(st[0])):
			var sn := ShipCatalog.instantiate_glb(str(st[0]), float(st[1]), float(st[3]))
			sn.position = st[2]
			CinemaFX._disable_shadow_recursive(sn)
			root.add_child(sn)
	vfx.spawn_explosion(Vector3(165.0, 185.0, -520.0), 4.6, Color(1.0, 0.56, 0.14))

func _build_star_forge(root: Node3D, vfx: SpaceVFX) -> void:
	var star_pos := Vector3(0.0, -980.0, -2350.0)
	var sf_pos := Vector3(0.0, 380.0, -2100.0)

	# Animated turbulent plasma Rakatan star + additive fiery corona shell!
	var star_sh := Shader.new()
	star_sh.code = SOLAR_STAR_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = star_sh
	var star_mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 680.0
	sm.height = 1360.0
	sm.radial_segments = 36
	sm.rings = 22
	star_mi.mesh = sm
	star_mi.material_override = smat
	star_mi.position = star_pos
	star_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(star_mi)

	var cor_sh := Shader.new()
	cor_sh.code = SOLAR_CORONA_SHADER
	var cmat := ShaderMaterial.new()
	cmat.shader = cor_sh
	var cor_mi := MeshInstance3D.new()
	var csm := SphereMesh.new()
	csm.radius = 860.0
	csm.height = 1720.0
	csm.radial_segments = 28
	csm.rings = 16
	cor_mi.mesh = csm
	cor_mi.material_override = cmat
	cor_mi.position = star_pos
	cor_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(cor_mi)

	var beam_sh := Shader.new()
	beam_sh.code = PLASMA_BEAM_SHADER
	var bmat := ShaderMaterial.new()
	bmat.shader = beam_sh
	bmat.set_shader_parameter("beam_col", Color(1.0, 0.48, 0.12))
	bmat.set_shader_parameter("core_col", Color(1.0, 0.94, 0.68))
	bmat.set_shader_parameter("intensity", 4.2)
	_star_forge_beam = MeshInstance3D.new()
	var bcm := CylinderMesh.new()
	bcm.top_radius = 48.0
	bcm.bottom_radius = 120.0
	bcm.height = star_pos.distance_to(sf_pos)
	bcm.radial_segments = 16
	_star_forge_beam.mesh = bcm
	_star_forge_beam.material_override = bmat
	_star_forge_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(_star_forge_beam)
	_orient_cyl(_star_forge_beam, star_pos, sf_pos)

	if FileAccess.file_exists("res://assets/og/starforge.glb"):
		var sf := ShipCatalog.instantiate_glb("res://assets/og/starforge.glb", 2150.0, 12.0)
		sf.position = sf_pos
		CinemaFX._disable_shadow_recursive(sf)
		root.add_child(sf)

	for ar in [
		["res://assets/og/sith_battlecruiser.glb", 780.0, Vector3(-560.0, 220.0, -980.0), -28.0],
		["res://assets/og/sith_destroyer.glb", 540.0, Vector3(620.0, 180.0, -860.0), 32.0],
		["res://assets/og/centurion.glb", 620.0, Vector3(-420.0, 60.0, -320.0), 152.0],
		["res://assets/og/ebon_hawk.glb", 38.0, Vector3(68.0, 118.0, 240.0), 16.0],
	]:
		if FileAccess.file_exists(str(ar[0])):
			var s := ShipCatalog.instantiate_glb(str(ar[0]), float(ar[1]), float(ar[3]))
			s.position = ar[2]
			CinemaFX._disable_shadow_recursive(s)
			root.add_child(s)
	vfx.spawn_explosion(Vector3(-220.0, 220.0, -680.0), 5.4, Color(1.0, 0.56, 0.14))

func _build_geonosis_rings(root: Node3D, vfx: SpaceVFX, tumbling_asteroids: Array) -> void:
	# Translucent striated golden-ochre planetary dust ring disc (no solid white band!)
	var rsh := Shader.new()
	rsh.code = PLANET_RING_SHADER
	var rmat := ShaderMaterial.new()
	rmat.shader = rsh
	var rdisc := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(7800.0, 7800.0)
	rdisc.mesh = pm
	rdisc.material_override = rmat
	rdisc.position = Vector3(-480.0, -480.0, -1620.0)
	rdisc.rotation_degrees = Vector3(22.0, 0.0, -16.0)
	rdisc.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(rdisc)

	var ast_glbs := [
		"res://assets/og/asteroid_mega.glb",
		"res://assets/og/asteroid_large.glb",
		"res://assets/og/asteroid_medium.glb",
		"res://assets/og/asteroid_small.glb",
	]
	var rng := RandomNumberGenerator.new()
	rng.seed = 2202
	for i in range(44):
		var gp: String = ast_glbs[i % ast_glbs.size()]
		if not FileAccess.file_exists(gp):
			continue
		var ext: float = 118.0 if i % 6 == 0 else (68.0 if i % 3 == 0 else 34.0)
		var an := ShipCatalog.instantiate_glb(gp, ext, rng.randf_range(0.0, 360.0))
		an.position = Vector3(rng.randf_range(-920.0, 920.0), rng.randf_range(-240.0, 380.0), rng.randf_range(-1480.0, 260.0))
		if an.position.distance_to(Vector3(0.0, 120.0, 380.0)) < 140.0:
			an.position.z -= 280.0
		CinemaFX._disable_shadow_recursive(an)
		root.add_child(an)
		tumbling_asteroids.append({"node": an, "spin": Vector3(rng.randf_range(-0.18, 0.18), rng.randf_range(-0.22, 0.22), rng.randf_range(-0.15, 0.15))})

	vfx.spawn_seismic_charge(Vector3(64.0, 118.0, -280.0), Vector3.ZERO, "empire", true, true)

func _build_mustafar(surface_root: Node3D, vfx: SpaceVFX) -> void:
	# Seamless world-space lava caldera sea (78% dark scorched basalt + 22% fiery magma rivers!)
	var lava_sh := Shader.new()
	lava_sh.code = MUSTAFAR_LAVA_SHADER
	var lmat := ShaderMaterial.new()
	lmat.shader = lava_sh
	var sea := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(9600.0, 9600.0)
	sea.mesh = pm
	sea.material_override = lmat
	sea.position = Vector3(0.0, -135.0, -1200.0)
	sea.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	surface_root.add_child(sea)

	# Clustered jagged basalt volcanic ridges (textured with micro_terrain dark obsidian!)
	var rock_mat := _make_hull_mat("res://assets/textures/micro_terrain", Color(0.11, 0.085, 0.08), 0.015, false, 0.14, 0.90)
	var hull_dark := _make_hull_mat("res://assets/textures/imperial_hull", Color(0.24, 0.22, 0.22), 0.020, true, 0.78, 0.44, Color(1.0, 0.36, 0.08), 0.12)
	var glow_mat := _make_pbr_mat(Color(1.0, 0.42, 0.08), 0.10, 0.30, Color(1.0, 0.36, 0.06), 3.2)
	var rng := RandomNumberGenerator.new()
	rng.seed = 1919
	for i in range(20):
		var side := -1.0 if i % 2 == 0 else 1.0
		var bx := side * rng.randf_range(280.0, 1320.0)
		var bz := rng.randf_range(-2400.0, 260.0)
		var cluster := Node3D.new()
		cluster.position = Vector3(bx, -135.0, bz)
		surface_root.add_child(cluster)
		for ci in range(3):
			var sp := MeshInstance3D.new()
			var cm := CylinderMesh.new()
			var h := rng.randf_range(120.0, 380.0) * (1.0 if ci == 0 else rng.randf_range(0.45, 0.78))
			cm.bottom_radius = rng.randf_range(65.0, 155.0) * (1.0 if ci == 0 else 0.72)
			cm.top_radius = rng.randf_range(6.0, 26.0)
			cm.height = h
			cm.radial_segments = 6 + (ci % 2)
			sp.mesh = cm
			sp.material_override = rock_mat
			sp.position = Vector3(rng.randf_range(-65.0, 65.0) * float(ci), h * 0.42, rng.randf_range(-65.0, 65.0) * float(ci))
			sp.rotation_degrees = Vector3(rng.randf_range(-10.0, 10.0), rng.randf_range(0.0, 360.0), rng.randf_range(-12.0, 12.0))
			sp.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			cluster.add_child(sp)

	var mine := Node3D.new()
	mine.position = Vector3(-180.0, -45.0, -680.0)
	surface_root.add_child(mine)
	_make_box(mine, Vector3(95.0, 145.0, 95.0), Vector3.ZERO, hull_dark)
	_make_box(mine, Vector3(240.0, 18.0, 28.0), Vector3(135.0, 22.0, 0.0), hull_dark, Vector3(0.0, 0.0, -14.0))
	_make_box(mine, Vector3(16.0, 16.0, 85.0), Vector3(0.0, 74.0, 0.0), glow_mat)
	_make_box(mine, Vector3(160.0, 6.0, 8.0), Vector3(120.0, 12.0, 12.0), glow_mat, Vector3(0.0, 0.0, -14.0))

	surface_root.add_child(CinemaFX.build_smoke_plumes(
		[Vector3(-420.0, -40.0, -960.0), Vector3(380.0, -55.0, -1120.0), Vector3(40.0, -65.0, -1420.0)],
		Color(0.08, 0.03, 0.03), Color(0.22, 0.06, 0.03), Color(1.0, 0.36, 0.06), 120.0, 0.85
	))
	vfx.spawn_explosion(Vector3(145.0, 85.0, -540.0), 4.8, Color(1.0, 0.48, 0.10))

func _build_ds2_reactor(root: Node3D, vfx: SpaceVFX, radar_contacts: Array, enemy_units: Array[Node3D], extra_subs: Array) -> void:
	var steel_mat := _make_hull_mat("res://assets/textures/deathstar_hull", Color(0.46, 0.50, 0.56), 0.018, true, 0.78, 0.42, Color(0.32, 0.72, 1.0), 0.18)
	var dark_mat := _make_hull_mat("res://assets/textures/imperial_hull", Color(0.24, 0.27, 0.32), 0.022, false, 0.82, 0.40)
	var blue_strip := _make_pbr_mat(Color(0.42, 0.86, 1.0), 0.15, 0.18, Color(0.32, 0.80, 1.0), 3.4)
	var amber_strip := _make_pbr_mat(Color(1.0, 0.72, 0.26), 0.15, 0.20, Color(1.0, 0.56, 0.14), 2.8)

	var cy := 120.0
	_reactor_core_pos = Vector3(0.0, cy, -60.0)
	var ds_glbs := [
		"res://assets/og/ds_trench01.glb",
		"res://assets/og/ds_trench02.glb",
		"res://assets/og/ds_trench03.glb",
		"res://assets/og/ds_tile01.glb",
	]
	for ti in range(14):
		var tz := 620.0 - float(ti) * 145.0
		if tz < 160.0 and tz > -260.0:
			continue
		_make_box(root, Vector3(175.0, 14.0, 142.0), Vector3(0.0, cy - 82.0, tz), steel_mat)
		_make_box(root, Vector3(175.0, 14.0, 142.0), Vector3(0.0, cy + 82.0, tz), steel_mat)
		for s in [-1.0, 1.0]:
			var s_f := float(s)
			_make_box(root, Vector3(14.0, 158.0, 142.0), Vector3(s_f * 88.0, cy, tz), dark_mat)
			_make_box(root, Vector3(4.0, 5.0, 138.0), Vector3(s_f * 74.0, cy + 28.0, tz), blue_strip)
			_make_box(root, Vector3(4.0, 5.0, 138.0), Vector3(s_f * 74.0, cy - 28.0, tz), amber_strip)
		_make_box(root, Vector3(186.0, 18.0, 18.0), Vector3(0.0, cy + 68.0, tz), dark_mat)
		var g_path: String = ds_glbs[ti % ds_glbs.size()]
		if FileAccess.file_exists(g_path):
			var greeble := ShipCatalog.instantiate_glb(g_path, 92.0, 0.0, false)
			greeble.position = Vector3(0.0, cy - 72.0, tz)
			CinemaFX._disable_shadow_recursive(greeble)
			root.add_child(greeble)
		if ti % 2 == 1:
			var lgt := OmniLight3D.new()
			lgt.light_color = Color(0.45, 0.80, 1.0)
			lgt.light_energy = 7.5
			lgt.omni_range = 240.0
			lgt.light_volumetric_fog_energy = 0.0
			lgt.position = Vector3(0.0, cy + 36.0, tz)
			root.add_child(lgt)

	# Cathedral ribs - SKIP front/rear flight axis so Main Reactor Core is 100% unobstructed!
	for ri in range(10):
		var ry_deg := float(ri) * 18.0
		if absf(sin(deg_to_rad(ry_deg))) < 0.34:
			continue
		var tm := TorusMesh.new()
		tm.inner_radius = 205.0
		tm.outer_radius = 228.0
		tm.rings = 32
		tm.ring_segments = 8
		var rib := MeshInstance3D.new()
		rib.mesh = tm
		rib.material_override = steel_mat
		rib.position = _reactor_core_pos
		rib.rotation_degrees = Vector3(0.0, ry_deg, 90.0)
		rib.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(rib)
	_make_box(root, Vector3(28.0, 185.0, 28.0), _reactor_core_pos + Vector3(0.0, 135.0, 0.0), dark_mat)
	_make_box(root, Vector3(28.0, 185.0, 28.0), _reactor_core_pos + Vector3(0.0, -135.0, 0.0), dark_mat)
	for ci in range(4):
		var ang := deg_to_rad(45.0 + float(ci) * 90.0)
		_make_box(root, Vector3(8.0, 340.0, 8.0), _reactor_core_pos + Vector3(cos(ang) * 145.0, 0.0, sin(ang) * 145.0), blue_strip)

	var core := ReactorCoreTarget.new()
	core.name = "DS2MainReactor"
	root.add_child(core)
	core.position = _reactor_core_pos
	core.setup_core("DS2 MAIN REACTOR", "empire", 480.0, 42.0, Color(0.36, 0.88, 1.0), vfx)
	core.core_destroyed.connect(func(c_name: String, _wp: Vector3):
		_reactor_chase_t = 0.0
		reactor_destroyed_notice.emit(c_name + " DESTROYED - ESCAPE!", Color(0.45, 0.92, 1.0))
	)
	enemy_units.append(core)
	extra_subs.append(core)
	radar_contacts.append({"node": core, "team": "capital"})

func _build_vong_coruscant(root: Node3D, vfx: SpaceVFX) -> void:
	for ar in [
		["res://assets/og/vong_worldship.glb", 1750.0, Vector3(0.0, 195.0, -1650.0), -22.0],
		["res://assets/og/vong_dreadnought.glb", 680.0, Vector3(-560.0, 130.0, -780.0), 18.0],
		["res://assets/og/vong_miid_roik.glb", 540.0, Vector3(580.0, 165.0, -860.0), -28.0],
		["res://assets/og/vong_matalok.glb", 420.0, Vector3(-240.0, -60.0, -1120.0), 12.0],
		["res://assets/og/vong_heavy_frigate.glb", 360.0, Vector3(320.0, -40.0, -640.0), -18.0],
		["res://assets/og/vong_station.glb", 480.0, Vector3(680.0, 320.0, -1480.0), 8.0],
		["res://assets/fotg/mc40.glb", 360.0, Vector3(-420.0, 110.0, -120.0), 156.0],
	]:
		if FileAccess.file_exists(str(ar[0])):
			var sn := ShipCatalog.instantiate_glb(str(ar[0]), float(ar[1]), float(ar[3]))
			sn.position = ar[2]
			CinemaFX._disable_shadow_recursive(sn)
			root.add_child(sn)
	vfx.spawn_explosion(Vector3(-190.0, 145.0, -580.0), 5.6, Color(1.0, 0.42, 0.14))
	vfx.spawn_explosion(Vector3(280.0, 110.0, -720.0), 4.6, Color(1.0, 0.52, 0.18))

func _build_starkiller_base(root: Node3D, vfx: SpaceVFX) -> void:
	if FileAccess.file_exists("res://assets/og/starkiller_base.glb"):
		var sk := ShipCatalog.instantiate_glb("res://assets/og/starkiller_base.glb", 3200.0, 18.0)
		sk.position = Vector3(0.0, -860.0, -2250.0)
		CinemaFX._disable_shadow_recursive(sk)
		root.add_child(sk)
	var beam_sh := Shader.new()
	beam_sh.code = PLASMA_BEAM_SHADER
	var bmat := ShaderMaterial.new()
	bmat.shader = beam_sh
	bmat.set_shader_parameter("beam_col", Color(1.0, 0.12, 0.10))
	bmat.set_shader_parameter("core_col", Color(1.0, 0.88, 0.84))
	bmat.set_shader_parameter("intensity", 4.6)
	_starkiller_beam = MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 65.0
	cm.bottom_radius = 95.0
	cm.height = 2400.0
	cm.radial_segments = 16
	_starkiller_beam.mesh = cm
	_starkiller_beam.material_override = bmat
	_starkiller_beam.position = Vector3(0.0, 560.0, -2100.0)
	_starkiller_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(_starkiller_beam)
	for s in [-1.0, 1.0]:
		var s_f := float(s)
		if FileAccess.file_exists("res://assets/og/finalizer.glb"):
			var fn := ShipCatalog.instantiate_glb("res://assets/og/finalizer.glb", 660.0, -28.0 * s_f)
			fn.position = Vector3(s_f * 460.0, 155.0, -760.0)
			CinemaFX._disable_shadow_recursive(fn)
			root.add_child(fn)
	vfx.spawn_explosion(Vector3(140.0, 120.0, -580.0), 5.0, Color(1.0, 0.36, 0.12))

func _build_supremacy_dqar(root: Node3D, vfx: SpaceVFX) -> void:
	if FileAccess.file_exists("res://assets/og/supremacy.glb"):
		var sup := ShipCatalog.instantiate_glb("res://assets/og/supremacy.glb", 2650.0, -12.0)
		sup.position = Vector3(0.0, 125.0, -1420.0)
		CinemaFX._disable_shadow_recursive(sup)
		root.add_child(sup)
	for ep in [
		Vector3(-920.0, 210.0, -1040.0),
		Vector3(920.0, 195.0, -1020.0),
		Vector3(-640.0, -25.0, -760.0),
		Vector3(640.0, 35.0, -780.0),
	]:
		if FileAccess.file_exists("res://assets/og/finalizer.glb"):
			var fn := ShipCatalog.instantiate_glb("res://assets/og/finalizer.glb", 540.0, -14.0 if ep.x > 0.0 else 14.0)
			fn.position = ep
			CinemaFX._disable_shadow_recursive(fn)
			root.add_child(fn)
	vfx.spawn_explosion(Vector3(-260.0, 145.0, -680.0), 5.2, Color(1.0, 0.56, 0.14))

func _build_exegol(surface_root: Node3D, vfx: SpaceVFX) -> void:
	# Midnight-indigo Exegol cloud sea + volumetric banks (ZERO flat square floor edges!)
	var esun := Vector3(0.0, 0.42, -0.90).normalized()
	var cloud_sea := CinemaFX.build_cloud_sea(
		11800.0,
		Color(0.14, 0.24, 0.44),
		Color(0.05, 0.10, 0.22),
		Color(0.01, 0.02, 0.05),
		Color(0.32, 0.56, 0.92),
		esun
	)
	cloud_sea.position = Vector3(0.0, -195.0, -900.0)
	surface_root.add_child(cloud_sea)
	var vol_banks := CinemaFX.build_volumetric_cloud_banks({
		"top": Color(0.18, 0.30, 0.52),
		"mid": Color(0.06, 0.11, 0.24),
		"shadow": Color(0.012, 0.022, 0.055),
		"sun_tint": Color(0.38, 0.68, 1.0),
		"haze": Color(0.08, 0.15, 0.32),
		"sun_dir": esun,
	}, 6)
	surface_root.add_child(vol_banks)

	# 12 Xyston-class Star Destroyers with glowing crimson ventral axial superlaser cannons
	var cannon_mat := _make_pbr_mat(Color(1.0, 0.12, 0.12), 0.1, 0.2, Color(1.0, 0.10, 0.08), 4.2)
	var rng := RandomNumberGenerator.new()
	rng.seed = 3535
	for i in range(12):
		var col_i := i % 4
		var row_i := i / 4
		var xp := -680.0 + float(col_i) * 450.0 + rng.randf_range(-60.0, 60.0)
		var yp := 80.0 + float(row_i) * 145.0 + rng.randf_range(-30.0, 30.0)
		var zp := -680.0 - float(row_i) * 480.0 - rng.randf_range(0.0, 120.0)
		var glb := "res://assets/fotg/isd.glb" if i % 2 == 0 else "res://assets/og/finalizer.glb"
		if FileAccess.file_exists(glb):
			var sd := ShipCatalog.instantiate_glb(glb, 460.0, 0.0)
			sd.position = Vector3(xp, yp, zp)
			CinemaFX._disable_shadow_recursive(sd)
			surface_root.add_child(sd)
			_make_box(sd, Vector3(12.0, 12.0, 56.0), Vector3(0.0, -28.0, 62.0), cannon_mat)

	# Real jagged branching electric-blue Force Lightning ribbons!
	var bsh := Shader.new()
	bsh.code = FORCE_BOLT_SHADER
	var core_mat := ShaderMaterial.new()
	core_mat.shader = bsh
	core_mat.set_shader_parameter("bolt_col", Color(0.84, 0.96, 1.0))
	core_mat.set_shader_parameter("intensity", 5.8)
	var glow_mat := ShaderMaterial.new()
	glow_mat.shader = bsh
	glow_mat.set_shader_parameter("bolt_col", Color(0.28, 0.64, 1.0))
	glow_mat.set_shader_parameter("intensity", 2.2)

	for bi in range(4):
		var bolt := _build_jagged_force_bolt(900 + bi * 31, 980.0, core_mat, glow_mat)
		bolt.position = Vector3(-520.0 + float(bi) * 350.0, 340.0, -1040.0 - float(bi % 2) * 320.0)
		bolt.visible = (bi % 2 == 0)
		surface_root.add_child(bolt)
		_exegol_bolts.append(bolt)

	_exegol_light = OmniLight3D.new()
	_exegol_light.light_color = Color(0.38, 0.76, 1.0)
	_exegol_light.light_energy = 10.0
	_exegol_light.omni_range = 2400.0
	_exegol_light.light_volumetric_fog_energy = 0.0
	_exegol_light.position = Vector3(0.0, 520.0, -1100.0)
	surface_root.add_child(_exegol_light)
	vfx.spawn_explosion(Vector3(-180.0, 145.0, -520.0), 4.8, Color(1.0, 0.56, 0.14))

func update_effects(delta: float, vfx: SpaceVFX, lens_fx: CockpitLensFX) -> void:
	var dt := minf(delta, 0.05)
	_anim_t += dt
	if not _welding_lights.is_empty():
		for i in range(_welding_lights.size()):
			var wl := _welding_lights[i]
			if is_instance_valid(wl):
				var flick := 0.5 + 0.5 * sin(_anim_t * (18.0 + float(i) * 7.3))
				wl.light_energy = 3.0 + pow(flick, 3.0) * 14.0
	if _tid == "geonosis_rings" and vfx != null:
		_seismic_cd -= dt
		if _seismic_cd <= 0.0:
			_seismic_cd = randf_range(5.5, 9.5)
			vfx.spawn_seismic_charge(Vector3(randf_range(-240.0, 240.0), randf_range(40.0, 190.0), randf_range(-420.0, -140.0)), Vector3.ZERO, "empire", true, true)
	if _tid == "exegol" and not _exegol_bolts.is_empty():
		_lightning_cd -= dt
		if _lightning_cd <= 0.0:
			_lightning_cd = randf_range(0.45, 1.35)
			var active_i := randi() % _exegol_bolts.size()
			for i in range(_exegol_bolts.size()):
				_exegol_bolts[i].visible = (i == active_i)
			if _exegol_light != null:
				_exegol_light.light_energy = 16.0
			if lens_fx != null:
				lens_fx.trigger_flare(Color(0.42, 0.80, 1.0), 0.34, Vector2(randf_range(0.25, 0.75), 0.24), 0.28)
		elif _exegol_light != null:
			_exegol_light.light_energy = lerpf(_exegol_light.light_energy, 1.5, 1.0 - exp(-6.0 * dt))
	if _tid == "ds2_reactor" and _reactor_chase_t >= 0.0 and vfx != null:
		_reactor_chase_t += dt
		if _reactor_chase_t < 6.0 and fmod(_reactor_chase_t, 0.45) < dt:
			vfx.spawn_explosion(_reactor_core_pos + Vector3(randf_range(-45.0, 45.0), randf_range(-30.0, 30.0), _reactor_chase_t * 95.0), 6.5, Color(1.0, 0.56, 0.14), true)
