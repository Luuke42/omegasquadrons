class_name MustafarVolcanoFX
extends Node3D

# Mustafar 2.0 Live Volcanic Eruption Director (Omega Squadrons v0.30.0).
# Drives two grounded active volcanic caldera peaks flanking Fortress Vader and the mining valley:
#   1. Grounded jagged volcanic basalt caldera cones with incandescent magma throat glow
#   2. Soft-edged dark volcanic ash cauliflower columns (pitch-charcoal soot with crater underglow)
#   3. Glowing pyroclastic surge avalanches cascading down the basalt slopes toward the lava river
#   4. Ballistic arcing molten lava bombs with ground splash bursts + forked ash-plume lightning
# Strictly 7-bit ASCII.

const ASH_CAULIFLOWER_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_back, diffuse_burley, specular_disabled;

uniform float age_t = 0.0;
uniform float glow_strength = 1.0;
uniform float heat_height = 0.30;
uniform float opacity_scale = 0.88;
uniform float seed_off = 0.0;
uniform vec3 sun_dir = vec3(-0.34, 0.24, -0.91);

varying vec3 v_loc;
varying vec3 v_wnrm;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float n000 = h31(i + vec3(0.0, 0.0, 0.0));
	float n100 = h31(i + vec3(1.0, 0.0, 0.0));
	float n010 = h31(i + vec3(0.0, 1.0, 0.0));
	float n110 = h31(i + vec3(1.0, 1.0, 0.0));
	float n001 = h31(i + vec3(0.0, 0.0, 1.0));
	float n101 = h31(i + vec3(1.0, 0.0, 1.0));
	float n011 = h31(i + vec3(0.0, 1.0, 1.0));
	float n111 = h31(i + vec3(1.0, 1.0, 1.0));
	return mix(mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y), mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y), u.z);
}

float fbm_ash(vec3 p) {
	float v = 0.56 * n3(p);
	p = p * 2.12 + vec3(3.7, -2.3, 4.1);
	v += 0.30 * n3(p);
	p = p * 2.08 + vec3(-1.9, 5.1, -3.4);
	v += 0.14 * n3(p);
	return v;
}

void vertex() {
	v_loc = VERTEX;
	float h01 = clamp(VERTEX.y + 0.5, 0.0, 1.0);
	vec3 sp = VERTEX * 2.2 + vec3(seed_off, -TIME * 0.48, seed_off * 0.6);
	float b0 = fbm_ash(sp);
	float bulge = (b0 - 0.42) * (0.45 + 0.35 * h01);
	VERTEX += NORMAL * bulge;
	v_wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	float h01 = clamp(v_loc.y + 0.5, 0.0, 1.0);
	vec3 sp = v_loc * 3.4 + vec3(seed_off, -TIME * 0.62, seed_off * 0.55);
	float billow = fbm_ash(sp);
	float cleft = smoothstep(0.24, 0.80, billow);

	// True volcanic ash palette: dense pitch-charcoal soot with smoky umber rim lit from below
	vec3 n = normalize(v_wnrm);
	float ndv = abs(dot(n, normalize(VIEW)));
	float edge_soft = smoothstep(0.08, 0.62, ndv) * smoothstep(0.14, 0.62, billow + ndv * 0.42);
	float key_lit = clamp(dot(n, normalize(sun_dir)) * 0.5 + 0.5, 0.0, 1.0);

	vec3 soot_core = vec3(0.018, 0.014, 0.013);
	vec3 soot_rim = vec3(0.095, 0.058, 0.042);
	ALBEDO = mix(soot_core, soot_rim, cleft * (0.35 + 0.65 * key_lit));
	ROUGHNESS = 0.98;
	METALLIC = 0.0;

	// Volcanic underglow strictly focused on crater mouth & deep lower ash crevices (NEVER neon top!)
	float base_heat = pow(max(0.0, 1.0 - smoothstep(0.0, heat_height, h01)), 1.65);
	float under_facing = clamp(-n.y * 0.65 + 0.35, 0.0, 1.0);
	float cleft_fire = pow(1.0 - cleft, 2.2) * base_heat * (0.55 + 0.45 * under_facing);
	float vent_glow = base_heat * under_facing * (0.52 + 0.28 * sin(TIME * 3.2 + seed_off));
	float hot = clamp((cleft_fire * 0.95 + vent_glow * 0.72) * glow_strength, 0.0, 1.15);
	vec3 em_col = mix(vec3(0.76, 0.11, 0.012), vec3(1.0, 0.44, 0.06), smoothstep(0.22, 0.92, hot));
	EMISSION = em_col * hot * 2.15;
	ALPHA = clamp(edge_soft * opacity_scale, 0.0, 0.94);
}
"""

const CALDERA_ROCK_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_back, diffuse_burley;

varying vec3 v_loc;
varying vec3 v_nrm;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	vec3 u = f * f * (3.0 - 2.0 * f);
	float n000 = h31(i + vec3(0.0, 0.0, 0.0));
	float n100 = h31(i + vec3(1.0, 0.0, 0.0));
	float n010 = h31(i + vec3(0.0, 1.0, 0.0));
	float n110 = h31(i + vec3(1.0, 1.0, 0.0));
	float n001 = h31(i + vec3(0.0, 0.0, 1.0));
	float n101 = h31(i + vec3(1.0, 0.0, 1.0));
	float n011 = h31(i + vec3(0.0, 1.0, 1.0));
	float n111 = h31(i + vec3(1.0, 1.0, 1.0));
	return mix(mix(mix(n000, n100, u.x), mix(n010, n110, u.x), u.y), mix(mix(n001, n101, u.x), mix(n011, n111, u.x), u.y), u.z);
}

void vertex() {
	v_loc = VERTEX;
	v_nrm = NORMAL;
}

void fragment() {
	float nr = n3(v_loc * 0.035) * 0.65 + n3(v_loc * 0.11) * 0.35;
	ALBEDO = mix(vec3(0.028, 0.022, 0.020), vec3(0.085, 0.058, 0.046), nr);
	ROUGHNESS = 0.94;
	METALLIC = 0.04;
	// Glowing lava fissures streaking down the upper caldera cone rim
	float rim_h = smoothstep(-25.0, 18.0, v_loc.y);
	float streak = pow(1.0 - abs(n3(vec3(v_loc.x * 0.045, v_loc.y * 0.015, v_loc.z * 0.045)) * 2.0 - 1.0), 5.0);
	float glow = rim_h * streak * (0.7 + 0.3 * sin(TIME * 2.1 + v_loc.x * 0.05));
	EMISSION = vec3(1.0, 0.28, 0.03) * glow * 3.4;
}
"""

const BOLT_SHADER := """
shader_type spatial;
render_mode blend_add, depth_draw_never, cull_disabled, unshaded;
uniform vec3 bolt_col : source_color = vec3(1.0, 0.56, 0.22);
uniform float intensity = 0.0;
void fragment() {
	float edge = 1.0 - abs(UV.x * 2.0 - 1.0);
	float core = pow(clamp(edge, 0.0, 1.0), 2.4);
	ALBEDO = bolt_col * intensity * (0.55 + 2.2 * core);
	ALPHA = clamp(core * intensity, 0.0, 1.0);
}
"""

const BOMB_COUNT: int = 18
const SURGE_PUFFS: int = 10
const COL_LAYERS: int = 10

var _vents: Array[Dictionary] = []
var _bombs: Array[Dictionary] = []
var _ash_shader: Shader = null
var _cone_shader: Shader = null
var _bolt_shader: Shader = null
var _sphere_mesh: SphereMesh = null
var _bomb_mesh: SphereMesh = null
var _bomb_mat: StandardMaterial3D = null
var _vfx: Node = null
var _rng := RandomNumberGenerator.new()
var _sim_t: float = 0.0
var _peak_erupt: float = 0.0

func get_eruption_intensity() -> float:
	return _peak_erupt

func _build_caldera_cone_mesh(base_r: float, top_r: float, height: float, seed_v: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs: int = 32
	var rings: int = 10
	var grid: Array = []
	for ri in range(rings + 1):
		var u: float = float(ri) / float(rings)
		var y: float = lerpf(-height, 14.0, u)
		var r_nom: float = lerpf(base_r, top_r, pow(u, 0.82))
		var row: Array[Vector3] = []
		for si in range(segs):
			var a: float = (float(si) / float(segs)) * TAU
			var ridge: float = 1.0 + 0.16 * sin(a * 5.0 + seed_v + u * 2.4) + 0.09 * cos(a * 9.0 - seed_v * 1.7)
			var r: float = r_nom * ridge
			var dip: float = 0.0
			if ri == rings:
				dip = -8.0 * (0.5 + 0.5 * sin(a * 3.0 + seed_v))
			row.append(Vector3(cos(a) * r, y + dip, sin(a) * r))
		grid.append(row)
	for ri in range(rings):
		var r0: Array = grid[ri]
		var r1: Array = grid[ri + 1]
		for si in range(segs):
			var sn: int = (si + 1) % segs
			var p00: Vector3 = r0[si]
			var p10: Vector3 = r0[sn]
			var p01: Vector3 = r1[si]
			var p11: Vector3 = r1[sn]
			st.add_vertex(p00); st.add_vertex(p01); st.add_vertex(p11)
			st.add_vertex(p00); st.add_vertex(p11); st.add_vertex(p10)
	st.generate_normals()
	return st.commit()

func setup(vfx_node: Node, terrain_cb: Callable) -> void:
	_vfx = vfx_node
	_rng.seed = 20050519
	_ash_shader = Shader.new()
	_ash_shader.code = ASH_CAULIFLOWER_SHADER
	_cone_shader = Shader.new()
	_cone_shader.code = CALDERA_ROCK_SHADER
	_bolt_shader = Shader.new()
	_bolt_shader.code = BOLT_SHADER

	_sphere_mesh = SphereMesh.new()
	_sphere_mesh.radius = 1.0
	_sphere_mesh.height = 2.0
	_sphere_mesh.radial_segments = 32
	_sphere_mesh.rings = 18

	_bomb_mesh = SphereMesh.new()
	_bomb_mesh.radius = 2.4
	_bomb_mesh.height = 3.4
	_bomb_mesh.radial_segments = 12
	_bomb_mesh.rings = 8
	_bomb_mat = StandardMaterial3D.new()
	_bomb_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_bomb_mat.albedo_color = Color(1.0, 0.56, 0.14)
	_bomb_mat.emission_enabled = true
	_bomb_mat.emission = Color(1.0, 0.44, 0.08)
	_bomb_mat.emission_energy_multiplier = 8.0

	# Two monumental grounded volcanic caldera peaks on the outer valley rim ridges:
	#   Vent 0: Northwest Caldera Mountain (-1080, -1820) grounded deeply into basalt bedrock
	#   Vent 1: Northeast Spire Volcano (+1060, -2420) towering behind Fortress Vader
	var vent_specs: Array = [
		{"name": "MustafarCalderaVentNW", "xz": Vector2(-1080.0, -1820.0), "slope_dir": Vector3(0.65, -0.34, 0.68).normalized(), "cycle": 26.0, "phase": 6.5, "scale": 1.15},
		{"name": "MustafarCalderaVentNE", "xz": Vector2(1060.0, -2420.0), "slope_dir": Vector3(-0.56, -0.32, 0.76).normalized(), "cycle": 31.0, "phase": 19.0, "scale": 1.05},
	]
	for vi in range(vent_specs.size()):
		var vs: Dictionary = vent_specs[vi]
		var xz: Vector2 = vs["xz"] as Vector2
		var gy: float = -45.0
		if terrain_cb.is_valid():
			gy = maxf(-125.0, float(terrain_cb.call(xz.x, xz.y)))
		var origin := Vector3(xz.x, gy + 110.0, xz.y)
		var vroot := Node3D.new()
		vroot.name = str(vs["name"])
		vroot.position = origin
		add_child(vroot)

		# Grounded jagged volcanic basalt caldera mountain extending all the way down to y = -260 (NEVER floats!)
		var cone_mi := MeshInstance3D.new()
		cone_mi.name = "CalderaMountainCone"
		cone_mi.mesh = _build_caldera_cone_mesh(340.0 * float(vs["scale"]), 56.0 * float(vs["scale"]), 310.0, float(vi * 7 + 1.3))
		var cmat := ShaderMaterial.new()
		cmat.shader = _cone_shader
		cone_mi.material_override = cmat
		cone_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		vroot.add_child(cone_mi)

		# Glowing molten caldera crater pool tucked inside the volcano mouth
		var pool_mi := MeshInstance3D.new()
		pool_mi.name = "CalderaMagmaMouth"
		var pm := CylinderMesh.new()
		pm.top_radius = 48.0 * float(vs["scale"])
		pm.bottom_radius = 42.0 * float(vs["scale"])
		pm.height = 8.0
		pool_mi.mesh = pm
		pool_mi.position = Vector3(0.0, 2.0, 0.0)
		var pmat := StandardMaterial3D.new()
		pmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		pmat.albedo_color = Color(1.0, 0.42, 0.06)
		pmat.emission_enabled = true
		pmat.emission = Color(1.0, 0.34, 0.04)
		pmat.emission_energy_multiplier = 6.5
		pool_mi.material_override = pmat
		vroot.add_child(pool_mi)

		var col_nodes: Array[MeshInstance3D] = []
		var col_mats: Array[ShaderMaterial] = []
		for ci in range(COL_LAYERS):
			var mat := ShaderMaterial.new()
			mat.shader = _ash_shader
			mat.set_shader_parameter("seed_off", float(vi * 17 + ci * 5.3))
			mat.set_shader_parameter("heat_height", 0.34)
			mat.set_shader_parameter("glow_strength", 0.35)
			mat.set_shader_parameter("opacity_scale", 0.86)
			var mi := MeshInstance3D.new()
			mi.name = "AshBillow_%d" % ci
			mi.mesh = _sphere_mesh
			mi.material_override = mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.extra_cull_margin = 220.0
			vroot.add_child(mi)
			col_nodes.append(mi)
			col_mats.append(mat)

		var surge_nodes: Array[MeshInstance3D] = []
		var surge_mats: Array[ShaderMaterial] = []
		for si in range(SURGE_PUFFS):
			var smat := ShaderMaterial.new()
			smat.shader = _ash_shader
			smat.set_shader_parameter("seed_off", float(vi * 31 + si * 7 + 100))
			smat.set_shader_parameter("heat_height", 0.65)
			smat.set_shader_parameter("glow_strength", 0.82)
			smat.set_shader_parameter("opacity_scale", 0.80)
			var smi := MeshInstance3D.new()
			smi.name = "PyroSurge_%d" % si
			smi.mesh = _sphere_mesh
			smi.material_override = smat
			smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			smi.visible = false
			vroot.add_child(smi)
			surge_nodes.append(smi)
			surge_mats.append(smat)

		var flash_lt := OmniLight3D.new()
		flash_lt.name = "EruptionFlashLight"
		flash_lt.light_color = Color(1.0, 0.36, 0.08)
		flash_lt.light_energy = 24.0
		flash_lt.omni_range = 1550.0
		flash_lt.light_volumetric_fog_energy = 0.0
		flash_lt.shadow_enabled = false
		flash_lt.position = Vector3(0.0, 75.0, 0.0)
		vroot.add_child(flash_lt)

		# Forked volcanic ash-plume lightning ribbon
		var bolt_mi := _build_lightning_mesh()
		var bmat := ShaderMaterial.new()
		bmat.shader = _bolt_shader
		bmat.set_shader_parameter("bolt_col", Color(1.0, 0.58, 0.24))
		bmat.set_shader_parameter("intensity", 0.0)
		bolt_mi.material_override = bmat
		bolt_mi.position = Vector3(0.0, 120.0, 0.0)
		bolt_mi.visible = false
		vroot.add_child(bolt_mi)

		_vents.append({
			"root": vroot,
			"origin": origin,
			"slope_dir": vs["slope_dir"] as Vector3,
			"cycle": float(vs["cycle"]),
			"phase": float(vs["phase"]),
			"scale": float(vs["scale"]),
			"col_nodes": col_nodes,
			"col_mats": col_mats,
			"surge_nodes": surge_nodes,
			"surge_mats": surge_mats,
			"light": flash_lt,
			"bolt": bolt_mi,
			"bolt_mat": bmat,
			"bolt_t": 0.0,
			"bolt_cd": 2.4 + float(vi) * 1.9,
			"bomb_cd": 0.25,
			"surge_t": -1.0,
			"last_erupt_id": -1,
		})

	for bi in range(BOMB_COUNT):
		var bmi := MeshInstance3D.new()
		bmi.name = "LavaBomb_%02d" % bi
		bmi.mesh = _bomb_mesh
		bmi.material_override = _bomb_mat
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		bmi.visible = false
		add_child(bmi)
		_bombs.append({
			"node": bmi,
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.ZERO,
			"age": 0.0,
			"life": 5.0,
		})

func _build_lightning_mesh() -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var pts: Array[Vector3] = [
		Vector3(0.0, 290.0, 0.0),
		Vector3(24.0, 225.0, -14.0),
		Vector3(-18.0, 165.0, 18.0),
		Vector3(34.0, 105.0, -12.0),
		Vector3(-12.0, 48.0, 10.0),
		Vector3(6.0, 0.0, 0.0),
	]
	_append_ribbon(st, pts, 7.5)
	var branch: Array[Vector3] = [
		pts[2],
		pts[2] + Vector3(-55.0, -35.0, 28.0),
		pts[2] + Vector3(-92.0, -88.0, 48.0),
	]
	_append_ribbon(st, branch, 4.5)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _append_ribbon(st: SurfaceTool, pts: Array[Vector3], half_w: float) -> void:
	for i in range(pts.size() - 1):
		var a := pts[i]
		var b := pts[i + 1]
		var seg := (b - a).normalized()
		var side := seg.cross(Vector3(0.0, 0.0, 1.0))
		if side.length_squared() < 0.01:
			side = Vector3(1.0, 0.0, 0.0)
		side = side.normalized() * half_w
		var side2 := seg.cross(side).normalized() * half_w
		for svec in [side, side2]:
			st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(a - svec)
			st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(a + svec)
			st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(b + svec)
			st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(a - svec)
			st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(b + svec)
			st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(b - svec)

func _spawn_lava_bomb(origin: Vector3, power: float) -> void:
	for b in _bombs:
		if not bool(b["active"]):
			var ang: float = _rng.randf_range(0.0, TAU)
			var spd_h: float = _rng.randf_range(75.0, 210.0) * (0.7 + 0.5 * power)
			var spd_y: float = _rng.randf_range(165.0, 310.0) * (0.75 + 0.45 * power)
			b["active"] = true
			b["pos"] = origin + Vector3(_rng.randf_range(-20.0, 20.0), 18.0, _rng.randf_range(-20.0, 20.0))
			b["vel"] = Vector3(cos(ang) * spd_h, spd_y, sin(ang) * spd_h)
			b["age"] = 0.0
			b["life"] = _rng.randf_range(4.5, 7.2)
			var n: MeshInstance3D = b["node"] as MeshInstance3D
			n.position = b["pos"] as Vector3
			n.scale = Vector3.ONE * _rng.randf_range(0.95, 2.05)
			n.visible = true
			return

func _process(delta: float) -> void:
	var dt := clampf(delta, 0.0, 0.05)
	_sim_t += dt
	var peak_e: float = 0.0

	for v in _vents:
		var cyc: float = float(v["cycle"])
		var t_loc: float = fposmod(_sim_t + float(v["phase"]), cyc)
		var erupt_id: int = int(floor((_sim_t + float(v["phase"])) / cyc))
		var erupt_k: float = 0.0
		if t_loc < 2.2:
			erupt_k = smoothstep(0.0, 2.2, t_loc)
		elif t_loc < 9.5:
			erupt_k = 1.0 - smoothstep(5.5, 9.5, t_loc) * 0.45
		elif t_loc < 15.0:
			erupt_k = lerpf(0.55, 0.14, (t_loc - 9.5) / 5.5)
		else:
			erupt_k = 0.14 + 0.06 * sin(_sim_t * 1.4 + float(v["phase"]))
		peak_e = maxf(peak_e, erupt_k)

		var sc: float = float(v["scale"])
		var col_nodes: Array = v["col_nodes"]
		var col_mats: Array = v["col_mats"]
		var max_h: float = lerpf(320.0, 560.0, erupt_k) * sc
		for ci in range(col_nodes.size()):
			var u: float = float(ci) / float(max(1, col_nodes.size()))
			var rise_u: float = fposmod(u + _sim_t * (0.032 + 0.048 * erupt_k), 1.0)
			var mi: MeshInstance3D = col_nodes[ci] as MeshInstance3D
			var mat: ShaderMaterial = col_mats[ci] as ShaderMaterial
			var y_pos: float = rise_u * max_h
			# Smooth wind-sheared ash column billowing naturally into Mustafar's dark storm deck
			var wind_drift := Vector3(1.0, 0.0, 0.48) * (pow(rise_u, 1.35) * max_h * 0.62)
			var sway := Vector3(sin(rise_u * 6.0 + float(ci)) * 18.0, 0.0, cos(rise_u * 5.0 + float(ci)) * 18.0) * rise_u
			var rad_xz: float = lerpf(42.0, 178.0, pow(rise_u, 0.78)) * (0.82 + 0.34 * erupt_k) * sc
			var rad_y: float = lerpf(36.0, 108.0, rise_u) * sc
			mi.position = Vector3(0.0, y_pos, 0.0) + wind_drift + sway
			mi.scale = Vector3(rad_xz, rad_y, rad_xz)
			mi.rotation.y = _sim_t * 0.09 + float(ci) * 1.15
			# Glow tightly confined to crater mouth (rise_u < 0.25); upper plume is pitch-dark soot!
			var mouth_glow: float = pow(maxf(0.0, 1.0 - rise_u * 3.1), 1.8) * (0.55 + 0.95 * erupt_k)
			var fade_edge: float = smoothstep(0.0, 0.08, rise_u) * (1.0 - smoothstep(0.76, 1.0, rise_u))
			mat.set_shader_parameter("glow_strength", mouth_glow)
			mat.set_shader_parameter("opacity_scale", 0.84 * fade_edge)

		# Trigger pyroclastic glowing avalanche cascading down the caldera slope on eruption peak!
		if t_loc < 1.0 and int(v["last_erupt_id"]) != erupt_id:
			v["last_erupt_id"] = erupt_id
			v["surge_t"] = 0.0
			if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
				_vfx.call("spawn_explosion", (v["origin"] as Vector3) + Vector3(0.0, 28.0, 0.0), 8.2, Color(1.0, 0.40, 0.08), false)

		var surge_t: float = float(v["surge_t"])
		var surge_nodes: Array = v["surge_nodes"]
		var surge_mats: Array = v["surge_mats"]
		var sdir: Vector3 = v["slope_dir"] as Vector3
		if surge_t >= 0.0 and surge_t < 11.5:
			surge_t += dt
			v["surge_t"] = surge_t
			var prog: float = clampf(surge_t / 9.5, 0.0, 1.0)
			var fade: float = 1.0 - smoothstep(0.72, 1.0, surge_t / 11.5)
			for si in range(surge_nodes.size()):
				var su: float = clampf(prog - float(si) * 0.065, 0.0, 1.0)
				var smi: MeshInstance3D = surge_nodes[si] as MeshInstance3D
				var smat: ShaderMaterial = surge_mats[si] as ShaderMaterial
				if su <= 0.01 or fade <= 0.01:
					smi.visible = false
					continue
				smi.visible = true
				var dist_m: float = su * 560.0 * sc
				var spread := Vector3(-sdir.z, 0.0, sdir.x) * (sin(float(si) * 2.1) * (16.0 + su * 74.0))
				smi.position = sdir * dist_m + spread + Vector3(0.0, 10.0, 0.0)
				var sr: float = lerpf(24.0, 82.0, su) * fade * sc
				smi.scale = Vector3(sr * 1.15, sr * 0.68, sr * 1.15)
				smat.set_shader_parameter("glow_strength", (0.95 - 0.65 * su) * fade)
				smat.set_shader_parameter("opacity_scale", 0.78 * fade)
		else:
			for si in range(surge_nodes.size()):
				(surge_nodes[si] as MeshInstance3D).visible = false

		if erupt_k > 0.35:
			var bcd: float = float(v["bomb_cd"]) - dt
			if bcd <= 0.0:
				_spawn_lava_bomb(v["origin"] as Vector3, erupt_k)
				bcd = lerpf(0.50, 0.14, erupt_k)
			v["bomb_cd"] = bcd

		var bolt_t: float = float(v["bolt_t"])
		var bolt_cd: float = float(v["bolt_cd"]) - dt
		var b_node: MeshInstance3D = v["bolt"] as MeshInstance3D
		var b_mat: ShaderMaterial = v["bolt_mat"] as ShaderMaterial
		if bolt_t > 0.0:
			bolt_t -= dt
			v["bolt_t"] = bolt_t
			var b_int: float = clampf(bolt_t / 0.24, 0.0, 1.0) * (0.65 + 0.35 * sin(_sim_t * 68.0))
			b_mat.set_shader_parameter("intensity", b_int * 4.2)
			b_node.visible = bolt_t > 0.0
		elif bolt_cd <= 0.0 and erupt_k > 0.28:
			v["bolt_t"] = 0.28
			v["bolt_cd"] = _rng.randf_range(2.0, 4.8)
			b_node.rotation.y = _rng.randf_range(0.0, TAU)
			b_node.scale = Vector3.ONE * _rng.randf_range(0.85, 1.35) * sc
			b_node.visible = true
			b_mat.set_shader_parameter("intensity", 4.6)
		else:
			v["bolt_cd"] = bolt_cd
			b_node.visible = false

		var flt: OmniLight3D = v["light"] as OmniLight3D
		var lt_boost: float = 95.0 if bolt_t > 0.0 else 0.0
		flt.light_energy = (22.0 + 75.0 * erupt_k + lt_boost) * sc
		flt.light_color = Color(1.0, 0.72, 0.48) if bolt_t > 0.0 else Color(1.0, 0.34, 0.07)
	_peak_erupt = peak_e

	for b in _bombs:
		if not bool(b["active"]):
			continue
		var age: float = float(b["age"]) + dt
		b["age"] = age
		var pos: Vector3 = b["pos"] as Vector3
		var vel: Vector3 = b["vel"] as Vector3
		vel.y -= 64.0 * dt
		pos += vel * dt
		b["pos"] = pos
		b["vel"] = vel
		var n: MeshInstance3D = b["node"] as MeshInstance3D
		n.position = pos
		if age >= float(b["life"]) or pos.y < -136.0:
			b["active"] = false
			n.visible = false
			if pos.y < -135.0 and _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("spawn_explosion"):
				_vfx.call("spawn_explosion", Vector3(pos.x, -133.0, pos.z), 2.1, Color(1.0, 0.48, 0.10), false)
