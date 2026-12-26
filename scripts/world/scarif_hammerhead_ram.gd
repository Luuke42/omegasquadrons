class_name ScarifHammerheadRam
extends Node3D

# Rogue One (2016) AAA Scarif Hammerhead Corvette -> Twin ISD Scissor-Slice ->
# Severed Bridge Tower -> Shield Gate Obliteration choreography & VFX controller.
#
# Deterministic at any ram_t in [0.0, 16.5] for both live gameplay and instant
# preview scrubbing (setup_scarif_hammerhead_preview).
# Strictly 7-bit ASCII. Pure PBR & additive spatial shaders (no screen-read passes).

const GLB_SEVERED_BRIDGE := "res://assets/env/scarif_isd_severed_bridge_aaa.glb"
const GLB_HULL_GASH := "res://assets/env/scarif_isd_hull_gash_aaa.glb"
const GLB_HULL_SLAB := "res://assets/env/scarif_isd_hull_slab_aaa.glb"
const GLB_GIRDER_WRECK := "res://assets/env/scarif_isd_girder_wreck_aaa.glb"
const GLB_GATE_ARC := "res://assets/env/scarif_isd_gate_arc_aaa.glb"

# Exact Blender-audited timeline milestones (seconds)
const T_HH_IMPACT := 3.80
const T_FIRST_GRIND := 5.45
const T_BRIDGE_SEVER := 6.15
const T_PEEL_AND_DIVE := 9.00
const T_GATE_IMPACT := 11.40
const T_GATE_SHATTER := 12.80
const T_SHIELD_BROKEN := 13.00
const T_COLLAPSE_END := 16.00
const T_SEQUENCE_END := 16.50

# Audited local anchors in ISD1/ISD2 HullRoot space (extent=520.0):
# - ISD bow tip at (0, -32, +260), stern at Z=-260
# - ISD1 mid-aft -X wedge rim at (-108, -24, -68), inward flank normal yaw = +16 deg
# - Hammerhead (+X prow at +97.5) buried 11m into flank: (-191.2, -24.0, -44.2)
# - ISD2 Sub_Bridge center at (0, +53.2, -198.5), bridge neck shear base at (0, +42.0, -198.0)
const HH_BITE_LOCAL := Vector3(-108.0, -24.0, -68.0)
const HH_LOCK_POS_LOCAL := Vector3(-191.2, -24.0, -44.2)
const HH_LOCK_ROT_LOCAL_DEG := Vector3(0.0, 16.0, -3.0)
const ISD1_HULL_YAW_DEG := 6.0
const ISD2_HULL_YAW_DEG := -12.0
const ISD2_BRIDGE_NECK_LOCAL := Vector3(0.0, 44.0, -198.0)
const ISD2_NECK_WOUND_LOCAL := Vector3(0.0, 38.0, -198.0)
const ISD2_SEAM_GASH_LOCAL := Vector3(-12.0, 26.0, -172.0)
const ISD1_BOW_GASH_LOCAL := Vector3(0.0, -24.0, 205.0)
const GATE_LOCAL_CENTER := Vector3(0.0, 1410.0, -520.0)

const SPARK_COUNT := 220
const SMOKE_PLUME_COUNT := 32

const HH_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(0.92, 0.99, 1.0);
uniform vec3 outer_col : source_color = vec3(0.14, 0.72, 1.0);
uniform float gain = 2.6;
uniform float overdrive = 0.0;
uniform float sim_t = 0.0;

varying float v_along;
varying float v_ang;

void vertex() {
	v_along = clamp(0.5 - VERTEX.y / 48.0, 0.0, 1.0);
	v_ang = atan(VERTEX.z, VERTEX.x);
}

void fragment() {
	float along = v_along;
	float tip_fade = smoothstep(0.0, 0.42, along) * pow(along, 1.25);
	float base_soft = 1.0 - smoothstep(0.95, 1.0, along);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float edge_soft = pow(ndv, 1.35);
	float mach = 0.84 + 0.16 * sin(along * 26.0 - sim_t * 34.0) * (0.45 + 0.55 * overdrive);
	float streaks = 0.90 + 0.10 * sin(v_ang * 8.0 + sim_t * 22.0 - along * 12.0);
	float core_w = pow(ndv, 2.4) * smoothstep(0.18, 0.92, along);
	vec3 col = mix(outer_col, core_col, clamp(core_w * (0.85 + 0.20 * overdrive), 0.0, 1.0));
	float intensity = tip_fade * base_soft * edge_soft * mach * streaks;
	ALBEDO = col * intensity * gain;
	ALPHA = clamp(intensity * 0.96, 0.0, 0.96);
}
"""

const GRIND_SPARK_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

varying vec4 v_col;

void vertex() {
	v_col = COLOR;
}

void fragment() {
	float u = abs(UV.x * 2.0 - 1.0);
	float v = clamp(UV.y, 0.0, 1.0);
	float across = exp(-u * u * 7.5);
	float head = smoothstep(0.0, 0.18, v) * (1.0 - smoothstep(0.72, 1.0, v));
	float e = across * head * v_col.a;
	if (e < 0.008) {
		discard;
	}
	vec3 hot = mix(v_col.rgb, vec3(1.0, 0.98, 0.88), clamp(across * smoothstep(0.35, 0.85, v) * 0.85, 0.0, 0.92));
	ALBEDO = hot * e * 5.2;
	ALPHA = clamp(e, 0.0, 0.98);
}
"""

const BREACH_SMOKE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled;

uniform float sim_t = 0.0;

varying vec4 v_col;
varying float v_heat;

void vertex() {
	v_col = COLOR;
	v_heat = COLOR.r;
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 r_w = INV_VIEW_MATRIX[0].xyz;
	vec3 u_w = INV_VIEW_MATRIX[1].xyz;
	vec3 b_w = INV_VIEW_MATRIX[2].xyz;
	vec3 pos_w = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(r_w * sx, 0.0),
		vec4(u_w * sy, 0.0),
		vec4(b_w, 0.0),
		vec4(pos_w, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.98) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float billow = 0.56 + 0.24 * sin(ang * 5.0 + sim_t * 2.2 + v_col.b * 12.0)
		+ 0.20 * cos(r * 7.5 - sim_t * 3.1 - ang * 3.0);
	float radial = (1.0 - smoothstep(0.18, 0.96, r)) * (0.55 + 0.45 * billow);
	float core = exp(-r * r * 5.4) * v_heat;
	vec3 smoke_dark = vec3(0.055, 0.052, 0.058);
	vec3 smoke_lit = vec3(0.24, 0.22, 0.22);
	vec3 soot = mix(smoke_dark, smoke_lit, clamp(billow * 0.65 + (1.0 - p.y) * 0.22, 0.0, 1.0));
	vec3 fire_o = vec3(1.55, 0.46, 0.05);
	vec3 fire_w = vec3(2.20, 1.70, 0.78);
	vec3 col = mix(soot, fire_o, smoothstep(0.14, 0.55, core));
	col = mix(col, fire_w, smoothstep(0.60, 0.98, core));
	float alpha = clamp(radial * v_col.a, 0.0, 0.88);
	if (alpha < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = alpha;
}
"""

const GATE_SHOCKWAVE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform float gain = 4.6;
uniform vec3 outer_col : source_color = vec3(0.22, 0.88, 1.0);
uniform vec3 core_col : source_color = vec3(1.0, 0.94, 0.82);

void fragment() {
	float prog = clamp(progress, 0.0, 1.0);
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.99 || prog <= 0.001 || prog >= 0.999) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float ring_r = mix(0.12, 0.90, pow(prog, 0.72));
	float bw = mix(0.16, 0.055, prog);
	float d = abs(r - ring_r) / max(0.015, bw);
	float turb = 0.78 + 0.22 * sin(ang * 13.0 + prog * 16.0) * cos(ang * 7.0 - prog * 10.0);
	float ring_e = exp(-d * d * 2.8) * turb;
	float inner_glow = exp(-r * r * mix(10.0, 2.4, prog)) * pow(1.0 - prog, 1.8) * 1.25;
	float fade = pow(1.0 - prog, 1.25) * (1.0 - smoothstep(0.86, 0.99, r));
	float e = (ring_e + inner_glow) * fade;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(outer_col, core_col, clamp(ring_e * 0.65 + inner_glow * 0.75, 0.0, 1.0));
	ALBEDO = col * e * gain;
	ALPHA = clamp(e * 0.94, 0.0, 0.95);
}
"""

var _orbital_root: Node3D = null
var _isd1: Node3D = null
var _isd2: Node3D = null
var _hh: Node3D = null
var _gate: Node3D = null
var _skybox_gate: Node3D = null
var _vfx: Node = null
var _player: Node3D = null
var _lens_fx: Node = null
var _oy: float = 900.0

var _cb_hh_impact: Callable = Callable()
var _cb_isd_collision: Callable = Callable()
var _cb_bridge_sever: Callable = Callable()
var _cb_gate_crash: Callable = Callable()
var _cb_gate_shatter: Callable = Callable()
var _cb_shield_break: Callable = Callable()
var _cb_collapse_progress: Callable = Callable()

# Milestone one-shot guards (reset cleanly on start_ram or backward scrub)
var _did_hh_impact: bool = false
var _did_first_grind: bool = false
var _did_bridge_sever: bool = false
var _did_gate_crash: bool = false
var _did_gate_shatter: bool = false
var _did_shield_break: bool = false
var _boom_cd: float = 0.0
var _last_t: float = -1.0

# Cached ISD2 bridge & engine mesh references (for reversible severing & power-down)
var _isd2_bridge_meshes: Array[Node3D] = []
var _isd2_engine_nodes: Array[Node3D] = []
var _isd1_engine_nodes: Array[Node3D] = []

# AAA Blender 5.3 sculpted destruction props
var _fx_root: Node3D = null
var _sev_bridge: Node3D = null
var _seam_gash: Node3D = null
var _bow_gash: Node3D = null
var _prow_gash: Node3D = null
var _neck_wound: Node3D = null
var _gate_arcs: Array[Dictionary] = []
var _debris_chunks: Array[Dictionary] = []

# Hammerhead enhanced overdrive + reverse thruster rigs
var _hh_fx_root: Node3D = null
var _hh_plume_pivs: Array[Node3D] = []
var _hh_plume_mats: Array[ShaderMaterial] = []
var _hh_core_mat: StandardMaterial3D = null
var _hh_rev_pivs: Array[Node3D] = []
var _hh_rev_mat: ShaderMaterial = null
var _hh_light: OmniLight3D = null

# Dynamic pooled 3D grinding sparks, billowing breach fire/smoke, lights & gate shockwave
var _spark_mm: MultiMeshInstance3D = null
var _spark_seeds: Array[Dictionary] = []
var _smoke_mm: MultiMeshInstance3D = null
var _smoke_mat: ShaderMaterial = null
var _smoke_seeds: Array[Dictionary] = []
var _shear_light: OmniLight3D = null
var _prow_weld_light: OmniLight3D = null
var _gate_blast_light: OmniLight3D = null
var _gate_shock_mesh: MeshInstance3D = null
var _gate_shock_mat: ShaderMaterial = null

# Precomputed anchor transforms for zero-seam stage continuity
var _hh_lock_local_xf: Transform3D = Transform3D.IDENTITY
var _isd1_hull_rot_xf: Transform3D = Transform3D.IDENTITY
var _isd2_hull_rot_xf: Transform3D = Transform3D.IDENTITY
var _bridge_detach_xf: Transform3D = Transform3D.IDENTITY
var _piv_start_pos: Vector3 = Vector3.ZERO
var _rel_isd1_xf: Transform3D = Transform3D.IDENTITY
var _rel_isd2_xf: Transform3D = Transform3D.IDENTITY
var _hh_lock_end_xf: Transform3D = Transform3D.IDENTITY
var _last_shear_pos: Vector3 = Vector3.ZERO


static func _make_xf(pos: Vector3, rot_deg: Vector3) -> Transform3D:
	var b := Basis.from_euler(Vector3(
		deg_to_rad(rot_deg.x),
		deg_to_rad(rot_deg.y),
		deg_to_rad(rot_deg.z)
	), EULER_ORDER_YXZ)
	return Transform3D(b, pos)


static func _smoothstep01(u: float) -> float:
	var c := clampf(u, 0.0, 1.0)
	return c * c * (3.0 - 2.0 * c)


func setup(ctx: Dictionary) -> void:
	_orbital_root = ctx.get("orbital_root", null) as Node3D
	_isd1 = ctx.get("isd1", null) as Node3D
	_isd2 = ctx.get("isd2", null) as Node3D
	_hh = ctx.get("hammerhead", null) as Node3D
	_gate = ctx.get("gate", null) as Node3D
	_skybox_gate = ctx.get("skybox_gate", null) as Node3D
	_vfx = ctx.get("vfx", null) as Node
	_player = ctx.get("player", null) as Node3D
	_lens_fx = ctx.get("lens_fx", null) as Node
	_oy = float(ctx.get("orbit_y_shift", 900.0))

	if ctx.has("on_hh_impact") and ctx["on_hh_impact"] is Callable:
		_cb_hh_impact = ctx["on_hh_impact"]
	if ctx.has("on_isd_collision") and ctx["on_isd_collision"] is Callable:
		_cb_isd_collision = ctx["on_isd_collision"]
	if ctx.has("on_bridge_sever") and ctx["on_bridge_sever"] is Callable:
		_cb_bridge_sever = ctx["on_bridge_sever"]
	if ctx.has("on_gate_crash") and ctx["on_gate_crash"] is Callable:
		_cb_gate_crash = ctx["on_gate_crash"]
	if ctx.has("on_gate_shatter") and ctx["on_gate_shatter"] is Callable:
		_cb_gate_shatter = ctx["on_gate_shatter"]
	if ctx.has("on_shield_break") and ctx["on_shield_break"] is Callable:
		_cb_shield_break = ctx["on_shield_break"]
	if ctx.has("on_collapse_progress") and ctx["on_collapse_progress"] is Callable:
		_cb_collapse_progress = ctx["on_collapse_progress"]

	_precompute_anchors()
	_discover_ship_subnodes()
	_build_fx_rig()
	_upgrade_hammerhead_thrusters()
	_set_all_fx_hidden()


func set_gate(gate_node: Node3D, skybox_gate_node: Node3D = null) -> void:
	_gate = gate_node
	if skybox_gate_node != null:
		_skybox_gate = skybox_gate_node


func _precompute_anchors() -> void:
	_hh_lock_local_xf = _make_xf(HH_LOCK_POS_LOCAL, HH_LOCK_ROT_LOCAL_DEG)
	_isd1_hull_rot_xf = _make_xf(Vector3.ZERO, Vector3(0.0, ISD1_HULL_YAW_DEG, 0.0))
	_isd2_hull_rot_xf = _make_xf(Vector3.ZERO, Vector3(0.0, ISD2_HULL_YAW_DEG, 0.0))

	# Exact bridge-sever transform at t = T_BRIDGE_SEVER (6.15s)
	var isd2_slice_xf := _make_xf(Vector3(224.0, 1610.0 + _oy, -408.0), Vector3(2.5, -2.0, 4.5))
	_bridge_detach_xf = isd2_slice_xf * _isd2_hull_rot_xf * _make_xf(ISD2_BRIDGE_NECK_LOCAL, Vector3.ZERO)

	# Locked composite wreck transforms at t = T_PEEL_AND_DIVE (9.00s)
	var isd1_lock_xf := _make_xf(Vector3(78.0, 1624.0 + _oy, -638.0), Vector3(12.0, 78.0, -22.0))
	var isd2_lock_xf := _make_xf(Vector3(198.0, 1568.0 + _oy, -446.0), Vector3(16.0, -18.0, 26.0))
	_hh_lock_end_xf = isd1_lock_xf * _isd1_hull_rot_xf * _hh_lock_local_xf

	_piv_start_pos = Vector3(138.0, 1595.0 + _oy, -535.0)
	var piv_start_xf := Transform3D(Basis.IDENTITY, _piv_start_pos)
	_rel_isd1_xf = piv_start_xf.affine_inverse() * isd1_lock_xf
	_rel_isd2_xf = piv_start_xf.affine_inverse() * isd2_lock_xf
	_last_shear_pos = _bridge_detach_xf.origin


func _discover_ship_subnodes() -> void:
	_isd2_bridge_meshes.clear()
	_isd2_engine_nodes.clear()
	_isd1_engine_nodes.clear()
	if _isd2 != null and is_instance_valid(_isd2):
		var stk: Array[Node] = [_isd2]
		while not stk.is_empty():
			var cur: Node = stk.pop_back()
			var nlow: String = String(cur.name).to_lower()
			if cur is Node3D:
				if ("sub_bridge" in nlow) or ("sub_shieldgen" in nlow):
					_isd2_bridge_meshes.append(cur as Node3D)
				elif ("enginebank" in nlow) or ("engineglow" in nlow) or ("capitalengine" in nlow):
					_isd2_engine_nodes.append(cur as Node3D)
			for ch in cur.get_children():
				stk.append(ch)
	if _isd1 != null and is_instance_valid(_isd1):
		var stk1: Array[Node] = [_isd1]
		while not stk1.is_empty():
			var cur1: Node = stk1.pop_back()
			var nlow1: String = String(cur1.name).to_lower()
			if cur1 is Node3D and (("enginebank" in nlow1) or ("engineglow" in nlow1) or ("capitalengine" in nlow1)):
				_isd1_engine_nodes.append(cur1 as Node3D)
			for ch1 in cur1.get_children():
				stk1.append(ch1)


func _instantiate_aaa_glb(glb_path: String, scale_val: float, node_name: String) -> Node3D:
	var holder := Node3D.new()
	holder.name = node_name
	if not ResourceLoader.exists(glb_path):
		return holder
	var res: Resource = ResourceLoader.load(glb_path)
	if not (res is PackedScene):
		return holder
	var inst := (res as PackedScene).instantiate() as Node3D
	if inst == null:
		return holder
	inst.scale = Vector3.ONE * scale_val
	_prepare_aaa_materials(inst)
	holder.add_child(inst)
	return holder


func _prepare_aaa_materials(root_node: Node) -> void:
	var stk: Array[Node] = [root_node]
	while not stk.is_empty():
		var cur: Node = stk.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := mat as StandardMaterial3D
						sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						if sm.normal_enabled:
							sm.normal_scale = maxf(sm.normal_scale, 1.05)
						var mlow: String = sm.resource_name.to_lower()
						if "molten" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 5.4)
						elif "gatecyan" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 5.8)
						elif "bridgeviewport" in mlow:
							sm.emission_energy_multiplier = maxf(sm.emission_energy_multiplier, 2.8)
		for ch in cur.get_children():
			stk.append(ch)


func _build_fx_rig() -> void:
	if _fx_root != null and is_instance_valid(_fx_root):
		_fx_root.queue_free()
	_fx_root = Node3D.new()
	_fx_root.name = "ScarifHammerheadRamFX"
	var parent_n: Node3D = _orbital_root if (_orbital_root != null and is_instance_valid(_orbital_root)) else self
	parent_n.add_child(_fx_root)

	# 1. Bespoke Blender 5.3 sculpted AAA destruction props
	_sev_bridge = _instantiate_aaa_glb(GLB_SEVERED_BRIDGE, 1.02, "SeveredISDBridgeAAA")
	_fx_root.add_child(_sev_bridge)

	_seam_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 1.18, "ISDSeamMoltenGashAAA")
	_fx_root.add_child(_seam_gash)

	_bow_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 0.72, "ISDBowMoltenGashAAA")
	_fx_root.add_child(_bow_gash)

	_prow_gash = _instantiate_aaa_glb(GLB_HULL_GASH, 0.45, "HHProwWeldGashAAA")
	_fx_root.add_child(_prow_gash)

	_neck_wound = _instantiate_aaa_glb(GLB_HULL_GASH, 0.46, "ISD2BridgeNeckWoundAAA")
	_fx_root.add_child(_neck_wound)

	# 2. 7 Non-Overlapping Curved Shattered Shield Gate Ring-Truss Arcs
	_gate_arcs.clear()
	for ai in range(7):
		var ang: float = float(ai) * (TAU / 7.0) + 0.14
		var arc := _instantiate_aaa_glb(GLB_GATE_ARC, 0.86, "ShatteredGateArc_%d" % ai)
		_fx_root.add_child(arc)
		_gate_arcs.append({
			"node": arc,
			"ang": ang,
			"rad_speed": 52.0 + float(ai % 3) * 14.0,
			"y_vel": sin(ang * 3.0) * 22.0,
			"spin": Vector3(14.0 * cos(ang), 6.0 * (1.0 if ai % 2 == 0 else -1.0), 20.0 * sin(ang)),
		})

	# 3. 10 High-Detail Beveled ISD Hull Slabs & Superstructure Girder-Turret Wrecks
	_debris_chunks.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = 20161216
	for di in range(10):
		var is_gate_chunk: bool = (di >= 6)
		var glb_p: String = GLB_HULL_SLAB if (di % 2 == 0) else GLB_GIRDER_WRECK
		var scl: float = rng.randf_range(0.75, 1.15) if not is_gate_chunk else rng.randf_range(0.95, 1.35)
		var dn := _instantiate_aaa_glb(glb_p, scl, "ISDDebrisChunkAAA_%d" % di)
		_fx_root.add_child(dn)
		var ang_d: float = float(di) * (TAU / 6.0) + 0.38
		var vel_d := Vector3(
			cos(ang_d) * rng.randf_range(34.0, 58.0) + (22.0 if not is_gate_chunk else 0.0),
			rng.randf_range(-16.0, 32.0),
			sin(ang_d) * rng.randf_range(32.0, 54.0)
		)
		_debris_chunks.append({
			"node": dn,
			"is_gate": is_gate_chunk,
			"ang": ang_d,
			"vel": vel_d,
			"spin_deg": Vector3(
				rng.randf_range(-48.0, 48.0),
				rng.randf_range(-58.0, 58.0),
				rng.randf_range(-46.0, 46.0)
			),
			"spawn_t": T_GATE_SHATTER if is_gate_chunk else (T_BRIDGE_SEVER + float(di % 3) * 0.14),
		})

	# 4. Deterministic 220-instance 3D Incandescent Grinding Spark & Molten Slag MultiMesh
	_build_spark_pool(rng)

	# 5. Deterministic 32-puff Volumetric Billowing Fire & Dark Soot Plume MultiMesh
	_build_smoke_pool(rng)

	# 6. Dynamic High-Intensity Local Lights (Zero Shadow Cost)
	_shear_light = OmniLight3D.new()
	_shear_light.name = "ISDShearMoltenLight"
	_shear_light.light_color = Color(1.0, 0.50, 0.12)
	_shear_light.light_energy = 0.0
	_shear_light.omni_range = 420.0
	_shear_light.light_volumetric_fog_energy = 0.0
	_shear_light.shadow_enabled = false
	_fx_root.add_child(_shear_light)

	_prow_weld_light = OmniLight3D.new()
	_prow_weld_light.name = "HHProwWeldLight"
	_prow_weld_light.light_color = Color(1.0, 0.62, 0.22)
	_prow_weld_light.light_energy = 0.0
	_prow_weld_light.omni_range = 210.0
	_prow_weld_light.light_volumetric_fog_energy = 0.0
	_prow_weld_light.shadow_enabled = false
	_fx_root.add_child(_prow_weld_light)

	_gate_blast_light = OmniLight3D.new()
	_gate_blast_light.name = "GateShatterCyanLight"
	_gate_blast_light.light_color = Color(0.35, 0.94, 1.0)
	_gate_blast_light.light_energy = 0.0
	_gate_blast_light.omni_range = 680.0
	_gate_blast_light.light_volumetric_fog_energy = 0.0
	_gate_blast_light.shadow_enabled = false
	_fx_root.add_child(_gate_blast_light)

	# 7. Expanding 3D Shield Gate Cyan-Plasma & Molten Core Detonation Shockwave Ring
	_gate_shock_mesh = MeshInstance3D.new()
	_gate_shock_mesh.name = "GateShatterShockwaveRing"
	var qm := QuadMesh.new()
	qm.size = Vector2(960.0, 960.0)
	_gate_shock_mesh.mesh = qm
	_gate_shock_mesh.rotation_degrees = Vector3(-90.0, 0.0, 0.0)
	_gate_shock_mesh.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 6.0, GATE_LOCAL_CENTER.z)
	var sw_sh := Shader.new()
	sw_sh.code = GATE_SHOCKWAVE_SHADER
	_gate_shock_mat = ShaderMaterial.new()
	_gate_shock_mat.shader = sw_sh
	_gate_shock_mat.set_shader_parameter("progress", 0.0)
	_gate_shock_mat.set_shader_parameter("gain", 4.6)
	_gate_shock_mesh.material_override = _gate_shock_mat
	_gate_shock_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_fx_root.add_child(_gate_shock_mesh)


func _build_spark_pool(rng: RandomNumberGenerator) -> void:
	# Crossed glowing elongated spark-streak ribbon mesh (visible from all 3D angles!)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for plane_i in range(2):
		var rx: float = 1.0 if plane_i == 0 else 0.0
		var rz: float = 0.0 if plane_i == 0 else 1.0
		var n := Vector3(rz, 0.0, rx)
		var v0 := Vector3(-rx * 0.5, 0.0, -rz * 0.5)
		var v1 := Vector3(rx * 0.5, 0.0, rz * 0.5)
		var v2 := Vector3(rx * 0.5, 1.0, rz * 0.5)
		var v3 := Vector3(-rx * 0.5, 1.0, -rz * 0.5)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 0.0)); st.add_vertex(v1)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_normal(n); st.set_uv(Vector2(0.0, 0.0)); st.add_vertex(v0)
		st.set_normal(n); st.set_uv(Vector2(1.0, 1.0)); st.add_vertex(v2)
		st.set_normal(n); st.set_uv(Vector2(0.0, 1.0)); st.add_vertex(v3)
	var spark_mesh := st.commit()

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = spark_mesh
	mm.instance_count = SPARK_COUNT

	var sh := Shader.new()
	sh.code = GRIND_SPARK_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = sh

	_spark_mm = MultiMeshInstance3D.new()
	_spark_mm.name = "ISDGrindingSparksMM"
	_spark_mm.multimesh = mm
	_spark_mm.material_override = smat
	_spark_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_spark_mm.custom_aabb = AABB(Vector3(-1200.0, 600.0 + _oy, -1600.0), Vector3(2400.0, 1800.0, 2200.0))
	_fx_root.add_child(_spark_mm)

	_spark_seeds.clear()
	for i in range(SPARK_COUNT):
		# Stream 0: prow bite (0..64), Stream 1: ISD scissor shear (65..179), Stream 2: severed bridge trail (180..219)
		var stream_id: int = 0 if i < 65 else (1 if i < 180 else 2)
		var dir := Vector3(rng.randf_range(-1.0, 1.0), rng.randf_range(-0.35, 1.0), rng.randf_range(-1.0, 1.0)).normalized()
		if stream_id == 0:
			# Spray outward & aft from Hammerhead prow bite on ISD1 flank
			dir = Vector3(rng.randf_range(-0.95, -0.15), rng.randf_range(-0.85, 0.85), rng.randf_range(-0.95, 0.95)).normalized()
		elif stream_id == 1:
			# Blazing fountain erupting upward & outward along ISD1-to-ISD2 grinding trench
			dir = Vector3(rng.randf_range(-0.75, 1.0), rng.randf_range(0.25, 1.0), rng.randf_range(-0.85, 0.85)).normalized()
		var c_hot := Color(1.0, 0.94, 0.72) if (i % 3 == 0) else (Color(1.0, 0.64, 0.14) if (i % 3 == 1) else Color(1.0, 0.36, 0.06))
		_spark_seeds.append({
			"stream": stream_id,
			"dir": dir,
			"speed": rng.randf_range(68.0, 165.0) if stream_id == 1 else rng.randf_range(42.0, 118.0),
			"rate": rng.randf_range(0.75, 1.65),
			"phase": rng.randf(),
			"length": rng.randf_range(12.0, 32.0),
			"width": rng.randf_range(1.2, 2.8),
			"off": Vector3(rng.randf_range(-28.0, 28.0), rng.randf_range(-8.0, 12.0), rng.randf_range(-34.0, 34.0)),
			"col": c_hot,
		})


func _build_smoke_pool(rng: RandomNumberGenerator) -> void:
	var qm := QuadMesh.new()
	qm.size = Vector2(1.0, 1.0)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = qm
	mm.instance_count = SMOKE_PLUME_COUNT

	var sh := Shader.new()
	sh.code = BREACH_SMOKE_SHADER
	_smoke_mat = ShaderMaterial.new()
	_smoke_mat.shader = sh
	_smoke_mat.set_shader_parameter("sim_t", 0.0)

	_smoke_mm = MultiMeshInstance3D.new()
	_smoke_mm.name = "ISDBreachFireSmokeMM"
	_smoke_mm.multimesh = mm
	_smoke_mm.material_override = _smoke_mat
	_smoke_mm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_smoke_mm.custom_aabb = AABB(Vector3(-1200.0, 400.0 + _oy, -1600.0), Vector3(2400.0, 2000.0, 2200.0))
	_fx_root.add_child(_smoke_mm)

	_smoke_seeds.clear()
	for i in range(SMOKE_PLUME_COUNT):
		# 0..13: main scissor breach, 14..21: decapitated bridge neck, 22..27: flying severed bridge, 28..31: prow weld
		var src_id: int = 0 if i < 14 else (1 if i < 22 else (2 if i < 28 else 3))
		_smoke_seeds.append({
			"src": src_id,
			"phase": rng.randf(),
			"rate": rng.randf_range(0.32, 0.58),
			"drift": Vector3(rng.randf_range(-24.0, 28.0), rng.randf_range(42.0, 96.0), rng.randf_range(-26.0, 26.0)),
			"base_sz": rng.randf_range(34.0, 62.0) if src_id <= 1 else rng.randf_range(22.0, 42.0),
			"seed_b": rng.randf(),
		})


func _upgrade_hammerhead_thrusters() -> void:
	if _hh == null or not is_instance_valid(_hh):
		return
	# Hide any legacy simple cylinder plumes on _hh so we replace cleanly with dual-layer overdrive Mach cones!
	for ch in _hh.get_children():
		var nl: String = String(ch.name).to_lower()
		if ("hammerheadengine" in nl) or ("hhoverdrive" in nl):
			if ch is Node3D:
				(ch as Node3D).visible = false

	_hh_fx_root = Node3D.new()
	_hh_fx_root.name = "HHOverdriveThrusterRig"
	_hh.add_child(_hh_fx_root)
	_hh_plume_pivs.clear()
	_hh_plume_mats.clear()
	_hh_rev_pivs.clear()

	# Audited 3 Sphyrna-class stern nozzles (+X prow, -X stern, extent=195.0)
	var nozzles: Array[Vector3] = [
		Vector3(-95.5, 6.5, -19.5),
		Vector3(-95.5, 6.5, 19.5),
		Vector3(-95.5, -22.0, 0.0),
	]
	_hh_core_mat = StandardMaterial3D.new()
	_hh_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_hh_core_mat.albedo_color = Color(0.88, 0.98, 1.0)
	_hh_core_mat.emission_enabled = true
	_hh_core_mat.emission = Color(0.56, 0.94, 1.0)
	_hh_core_mat.emission_energy_multiplier = 4.6

	var p_sh := Shader.new()
	p_sh.code = HH_PLUME_SHADER
	var outer_mat := ShaderMaterial.new()
	outer_mat.shader = p_sh
	outer_mat.set_shader_parameter("core_col", Color(0.92, 0.99, 1.0))
	outer_mat.set_shader_parameter("outer_col", Color(0.14, 0.72, 1.0))
	outer_mat.set_shader_parameter("gain", 2.8)
	_hh_plume_mats.append(outer_mat)

	var inner_mat := ShaderMaterial.new()
	inner_mat.shader = p_sh
	inner_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 1.0))
	inner_mat.set_shader_parameter("outer_col", Color(0.58, 0.95, 1.0))
	inner_mat.set_shader_parameter("gain", 3.8)
	_hh_plume_mats.append(inner_mat)

	var core_sm := SphereMesh.new()
	core_sm.radius = 8.0
	core_sm.height = 16.0
	core_sm.radial_segments = 24
	core_sm.rings = 12

	var outer_cm := CylinderMesh.new()
	outer_cm.top_radius = 1.4
	outer_cm.bottom_radius = 10.6
	outer_cm.height = 48.0
	outer_cm.radial_segments = 24
	outer_cm.cap_top = false
	outer_cm.cap_bottom = false

	var inner_cm := CylinderMesh.new()
	inner_cm.top_radius = 0.6
	inner_cm.bottom_radius = 6.2
	inner_cm.height = 38.0
	inner_cm.radial_segments = 24
	inner_cm.cap_top = false
	inner_cm.cap_bottom = false

	for np in nozzles:
		var core := MeshInstance3D.new()
		core.mesh = core_sm
		core.scale = Vector3(0.46, 1.0, 1.0)
		core.position = np
		core.material_override = _hh_core_mat
		core.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_hh_fx_root.add_child(core)

		var piv := Node3D.new()
		piv.position = np
		_hh_fx_root.add_child(piv)

		var pm_out := MeshInstance3D.new()
		pm_out.mesh = outer_cm
		pm_out.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		pm_out.position = Vector3(-24.0, 0.0, 0.0)
		pm_out.material_override = outer_mat
		pm_out.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(pm_out)

		var pm_in := MeshInstance3D.new()
		pm_in.mesh = inner_cm
		pm_in.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		pm_in.position = Vector3(-19.0, 0.0, 0.0)
		pm_in.material_override = inner_mat
		pm_in.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		piv.add_child(pm_in)
		_hh_plume_pivs.append(piv)

	# Forward reverse-braking thruster jets on upper & lower prow shoulders (ignite at t=9.0..10.1s!)
	_hh_rev_mat = ShaderMaterial.new()
	_hh_rev_mat.shader = p_sh
	_hh_rev_mat.set_shader_parameter("core_col", Color(0.95, 0.99, 1.0))
	_hh_rev_mat.set_shader_parameter("outer_col", Color(0.45, 0.88, 1.0))
	_hh_rev_mat.set_shader_parameter("gain", 0.0)
	var rev_cm := CylinderMesh.new()
	rev_cm.top_radius = 0.8
	rev_cm.bottom_radius = 4.6
	rev_cm.height = 24.0
	rev_cm.radial_segments = 24
	rev_cm.cap_top = false
	rev_cm.cap_bottom = false
	for rp in [Vector3(74.0, 26.0, -14.0), Vector3(74.0, 26.0, 14.0), Vector3(74.0, -26.0, 0.0)]:
		var rpiv := Node3D.new()
		rpiv.position = rp
		rpiv.visible = false
		_hh_fx_root.add_child(rpiv)
		var rm := MeshInstance3D.new()
		rm.mesh = rev_cm
		rm.rotation_degrees = Vector3(0.0, 0.0, -90.0)
		rm.position = Vector3(12.0, 0.0, 0.0)
		rm.material_override = _hh_rev_mat
		rm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rpiv.add_child(rm)
		_hh_rev_pivs.append(rpiv)

	_hh_light = OmniLight3D.new()
	_hh_light.light_color = Color(0.36, 0.88, 1.0)
	_hh_light.light_energy = 16.0
	_hh_light.omni_range = 360.0
	_hh_light.light_volumetric_fog_energy = 0.0
	_hh_light.shadow_enabled = false
	_hh_light.position = Vector3(-124.0, -4.0, 0.0)
	_hh_fx_root.add_child(_hh_light)


func _set_hh_thrust(mult: float, sim_t: float, rev_gain: float = 0.0) -> void:
	var m := clampf(mult, 0.4, 4.5)
	var od := clampf((m - 2.0) / 2.2, 0.0, 1.0)
	if _hh_core_mat != null:
		_hh_core_mat.emission_energy_multiplier = 4.2 * m
	for pm in _hh_plume_mats:
		if pm != null:
			pm.set_shader_parameter("gain", 2.2 * m)
			pm.set_shader_parameter("overdrive", od)
			pm.set_shader_parameter("sim_t", sim_t)
	var p_len := lerpf(0.85, 2.35, clampf((m - 0.8) / 3.4, 0.0, 1.0))
	var p_rad := 1.0 + (p_len - 1.0) * 0.24
	for piv in _hh_plume_pivs:
		if is_instance_valid(piv):
			piv.scale = Vector3(p_len, p_rad, p_rad)
	if _hh_light != null and is_instance_valid(_hh_light):
		_hh_light.light_energy = 15.0 * m
	if _hh_rev_mat != null:
		_hh_rev_mat.set_shader_parameter("gain", rev_gain * 3.2)
		_hh_rev_mat.set_shader_parameter("sim_t", sim_t)
	for rpiv in _hh_rev_pivs:
		if is_instance_valid(rpiv):
			rpiv.visible = (rev_gain > 0.02)
			rpiv.scale = Vector3(0.6 + rev_gain * 0.95, 1.0, 1.0)


func _set_all_fx_hidden() -> void:
	for n in [_sev_bridge, _seam_gash, _bow_gash, _prow_gash, _neck_wound, _gate_shock_mesh]:
		if n != null and is_instance_valid(n):
			n.visible = false
	for ga in _gate_arcs:
		var gn: Node3D = ga["node"] as Node3D
		if gn != null and is_instance_valid(gn):
			gn.visible = false
	for dc in _debris_chunks:
		var dn: Node3D = dc["node"] as Node3D
		if dn != null and is_instance_valid(dn):
			dn.visible = false
	if _spark_mm != null:
		_spark_mm.visible = false
	if _smoke_mm != null:
		_smoke_mm.visible = false
	if _shear_light != null:
		_shear_light.light_energy = 0.0
	if _prow_weld_light != null:
		_prow_weld_light.light_energy = 0.0
	if _gate_blast_light != null:
		_gate_blast_light.light_energy = 0.0


func start_ram() -> void:
	_did_hh_impact = false
	_did_first_grind = false
	_did_bridge_sever = false
	_did_gate_crash = false
	_did_gate_shatter = false
	_did_shield_break = false
	_boom_cd = 0.0
	_last_t = -1.0

	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.set("scripted_cinema", true)
		_isd1.set("alive", true)
		_isd1.visible = true
		_isd1.set("shields_up", false)
		# Crippled ion-disabled Persecutor: extinguish stern engine banks
		for en in _isd1_engine_nodes:
			if is_instance_valid(en):
				en.visible = false
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.set("scripted_cinema", true)
		_isd2.set("alive", true)
		_isd2.visible = true
	if _gate != null and is_instance_valid(_gate):
		_gate.set("scripted_cinema", true)


func _eval_ship_xforms(t: float) -> Dictionary:
	var p1_0 := Vector3(-240.0, 1650.0 + _oy, -520.0)
	var r1_0 := Vector3.ZERO
	var p1_slice := Vector3(12.0, 1678.0 + _oy, -672.0)
	var r1_slice := Vector3(-3.5, 68.0, -14.0)
	var p1_lock := Vector3(78.0, 1624.0 + _oy, -638.0)
	var r1_lock := Vector3(12.0, 78.0, -22.0)

	var p2_0 := Vector3(245.0, 1625.0 + _oy, -520.0)
	var p2_pre := Vector3(232.0, 1618.0 + _oy, -455.0)
	var p2_slice := Vector3(224.0, 1610.0 + _oy, -408.0)
	var p2_lock := Vector3(198.0, 1568.0 + _oy, -446.0)
	var r2_lock := Vector3(16.0, -18.0, 26.0)

	if t < T_HH_IMPACT:
		var u := clampf(t / T_HH_IMPACT, 0.0, 1.0)
		var e := u * u * (2.25 - 1.25 * u)
		var isd1_xf := _make_xf(p1_0, r1_0)
		var isd2_xf := _make_xf(p2_0.lerp(p2_pre, u), Vector3.ZERO)
		var hh_lock_xf := isd1_xf * _isd1_hull_rot_xf * _hh_lock_local_xf
		var hh_start_xf := _make_xf(Vector3(-620.0, 1645.0 + _oy, -520.0), Vector3.ZERO)
		var p_hh := hh_start_xf.origin.lerp(hh_lock_xf.origin, e)
		var q_hh := hh_start_xf.basis.get_rotation_quaternion().slerp(
			hh_lock_xf.basis.get_rotation_quaternion(), _smoothstep01(u)
		)
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": Transform3D(Basis(q_hh), p_hh)}

	if t < T_PEEL_AND_DIVE:
		var p1: Vector3
		var r1: Vector3
		var p2: Vector3
		var r2: Vector3
		if t < T_BRIDGE_SEVER:
			var u1 := clampf((t - T_HH_IMPACT) / (T_BRIDGE_SEVER - T_HH_IMPACT), 0.0, 1.0)
			var e1 := u1 * u1 * (2.6 - 1.6 * u1)
			p1 = p1_0.lerp(p1_slice, e1)
			r1 = r1_0.lerp(r1_slice, e1)
			p2 = p2_pre.lerp(p2_slice, u1)
			r2 = Vector3.ZERO
			if u1 > 0.72:
				var ju := _smoothstep01((u1 - 0.72) / 0.28)
				r2 = Vector3(2.5 * ju, -2.0 * ju, 4.5 * ju)
		else:
			var u2 := clampf((t - T_BRIDGE_SEVER) / (T_PEEL_AND_DIVE - T_BRIDGE_SEVER), 0.0, 1.0)
			var e2 := _smoothstep01(u2)
			p1 = p1_slice.lerp(p1_lock, e2)
			r1 = r1_slice.lerp(r1_lock, e2)
			p2 = p2_slice.lerp(p2_lock, e2)
			r2 = Vector3(2.5, -2.0, 4.5).lerp(r2_lock, e2)
		var isd1_xf := _make_xf(p1, r1)
		var isd2_xf := _make_xf(p2, r2)
		# RIGID 100% LOCKED CONTACT ON ROTATING FLANK (ZERO FLOAT / ZERO SLIDE!)
		var hh_xf := isd1_xf * _isd1_hull_rot_xf * _hh_lock_local_xf
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": hh_xf}

	if t < T_GATE_SHATTER:
		var u := clampf((t - T_PEEL_AND_DIVE) / (T_GATE_SHATTER - T_PEEL_AND_DIVE), 0.0, 1.0)
		var dive_e := pow(u, 1.38)
		var piv_pos := _piv_start_pos.lerp(Vector3(-8.0, 1392.0 + _oy, -520.0), dive_e)
		var piv_rot := Vector3(lerpf(0.0, 44.0, dive_e), lerpf(0.0, -14.0, dive_e), lerpf(0.0, -16.0, dive_e))
		var piv_xf := _make_xf(piv_pos, piv_rot)
		var isd1_xf := piv_xf * _rel_isd1_xf
		var isd2_xf := piv_xf * _rel_isd2_xf

		# Hammerhead: smooth reverse backup along -X stern (u=0..0.24), then hard port-up peel-off!
		var rev_dir := -(_hh_lock_end_xf.basis * Vector3.RIGHT).normalized()
		var p_rev_end := _hh_lock_end_xf.origin + rev_dir * 68.0 + Vector3(0.0, 22.0, 0.0)
		var q_start := _hh_lock_end_xf.basis.get_rotation_quaternion()
		var q_mid := q_start.slerp(_make_xf(Vector3.ZERO, Vector3(-6.0, 108.0, -18.0)).basis.get_rotation_quaternion(), 0.35)
		var p_hh: Vector3
		var q_hh: Quaternion
		if u < 0.24:
			var ru := _smoothstep01(u / 0.24)
			p_hh = _hh_lock_end_xf.origin.lerp(p_rev_end, ru)
			q_hh = q_start.slerp(q_mid, ru)
		else:
			var pu := _smoothstep01((u - 0.24) / 0.76)
			p_hh = p_rev_end.lerp(Vector3(-380.0, 1795.0 + _oy, -280.0), pu)
			var q_peel := _make_xf(Vector3.ZERO, Vector3(14.0, 152.0, 26.0)).basis.get_rotation_quaternion()
			q_hh = q_mid.slerp(q_peel, pu)
		return {"isd1": isd1_xf, "isd2": isd2_xf, "hh": Transform3D(Basis(q_hh), p_hh)}

	# Stage 3D (12.8..16.5s): Smooth atmospheric plunge deep into Scarif cloud deck (NO mid-air pop!)
	var u_sink := clampf((t - T_GATE_SHATTER) / (T_SEQUENCE_END - T_GATE_SHATTER), 0.0, 1.0)
	var piv_pos_d := Vector3(-8.0, 1392.0 + _oy, -520.0).lerp(Vector3(-85.0, 480.0 + _oy, -460.0), u_sink)
	var piv_rot_d := Vector3(lerpf(44.0, 62.0, u_sink), lerpf(-14.0, -24.0, u_sink), lerpf(-16.0, -28.0, u_sink))
	var piv_xf_d := _make_xf(piv_pos_d, piv_rot_d)
	var p_hh_d := Vector3(-380.0 - u_sink * 140.0, 1795.0 + _oy + u_sink * 55.0, -280.0 + u_sink * 90.0)
	return {
		"isd1": piv_xf_d * _rel_isd1_xf,
		"isd2": piv_xf_d * _rel_isd2_xf,
		"hh": _make_xf(p_hh_d, Vector3(14.0, 152.0, 26.0)),
	}


func apply_pose(t_raw: float, spawn_fx: bool = true, dt: float = 0.016) -> void:
	var t := clampf(t_raw, 0.0, T_SEQUENCE_END)
	# Support deterministic backward scrubbing in previews cleanly
	if t < _last_t - 0.05:
		_did_hh_impact = (t >= T_HH_IMPACT)
		_did_first_grind = (t >= T_FIRST_GRIND)
		_did_bridge_sever = (t >= T_BRIDGE_SEVER)
		_did_gate_crash = (t >= T_GATE_IMPACT)
		_did_gate_shatter = (t >= T_GATE_SHATTER)
		_did_shield_break = (t >= T_SHIELD_BROKEN)
	_last_t = t

	var xfs := _eval_ship_xforms(t)
	var isd1_xf: Transform3D = xfs["isd1"]
	var isd2_xf: Transform3D = xfs["isd2"]
	var hh_xf: Transform3D = xfs["hh"]

	var isd1_hull_xf := isd1_xf * _isd1_hull_rot_xf
	var isd2_hull_xf := isd2_xf * _isd2_hull_rot_xf
	var bite_world := isd1_hull_xf * HH_BITE_LOCAL
	var seam_xf := isd2_hull_xf * _make_xf(ISD2_SEAM_GASH_LOCAL, Vector3(0.0, 86.0, 10.0))
	var neck_xf := isd2_hull_xf * _make_xf(ISD2_NECK_WOUND_LOCAL, Vector3(0.0, 90.0, 0.0))
	_last_shear_pos = seam_xf.origin

	# 1. Apply exact transforms to ISD1, ISD2, Hammerhead
	var submerged := (t >= T_SEQUENCE_END - 0.05)
	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.transform = isd1_xf
		_isd1.visible = not submerged
		if t >= T_GATE_SHATTER:
			_isd1.set("alive", false)
			if _isd1.has_method("set_colliders_enabled"):
				_isd1.call("set_colliders_enabled", isd1_xf.origin.y > (1180.0 + _oy))
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.transform = isd2_xf
		_isd2.visible = not submerged
		if t >= T_GATE_SHATTER:
			_isd2.set("alive", false)
			if _isd2.has_method("set_colliders_enabled"):
				_isd2.call("set_colliders_enabled", isd2_xf.origin.y > (1180.0 + _oy))
	if _hh != null and is_instance_valid(_hh):
		_hh.transform = hh_xf
		_hh.visible = true

	# 2. Hammerhead 400% Overdrive Thrust + Reverse Braking Jets
	var hh_thrust: float = 1.4
	var rev_gain: float = 0.0
	if t < T_HH_IMPACT:
		hh_thrust = lerpf(1.4, 3.8, clampf(t / T_HH_IMPACT * 1.4, 0.0, 1.0))
	elif t < T_PEEL_AND_DIVE:
		hh_thrust = 4.2 + 0.25 * sin(t * 16.0)
	elif t < T_GATE_SHATTER:
		var u_peel := clampf((t - T_PEEL_AND_DIVE) / (T_GATE_SHATTER - T_PEEL_AND_DIVE), 0.0, 1.0)
		if u_peel < 0.28:
			hh_thrust = lerpf(2.2, 0.7, u_peel / 0.28)
			rev_gain = sin(clampf(u_peel / 0.28, 0.0, 1.0) * PI)
		else:
			hh_thrust = lerpf(1.6, 2.6, (u_peel - 0.28) / 0.72)
	else:
		hh_thrust = 1.5
	_set_hh_thrust(hh_thrust, t, rev_gain)

	# 3. Prow-Bite Molten Weld on ISD1 Flank (active t >= 3.80s)
	var show_prow_weld := (t >= T_HH_IMPACT and not submerged)
	if _prow_gash != null and is_instance_valid(_prow_gash):
		_prow_gash.visible = show_prow_weld
		if show_prow_weld:
			_prow_gash.transform = isd1_hull_xf * _make_xf(HH_BITE_LOCAL, Vector3(0.0, 16.0, 90.0))
	if _prow_weld_light != null and is_instance_valid(_prow_weld_light):
		var weld_e := 24.0 * (0.85 + 0.15 * sin(t * 24.0)) if (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 1.2) else (8.0 if show_prow_weld else 0.0)
		_prow_weld_light.light_energy = weld_e
		_prow_weld_light.position = bite_world + Vector3(-16.0, 8.0, 0.0)

	# 4. Dual Molten Hull Gashes on Live Scissor-Slice Seam (active t >= 5.45s)
	var show_seam := (t >= T_FIRST_GRIND and not submerged)
	if _seam_gash != null and is_instance_valid(_seam_gash):
		_seam_gash.visible = show_seam
		if show_seam:
			var g_grow := _smoothstep01((t - T_FIRST_GRIND) / 0.70)
			_seam_gash.transform = seam_xf.scaled_local(Vector3(0.65 + 0.35 * g_grow, 0.70 + 0.30 * g_grow, 0.45 + 0.55 * g_grow))
	if _bow_gash != null and is_instance_valid(_bow_gash):
		_bow_gash.visible = show_seam
		if show_seam:
			_bow_gash.transform = isd1_hull_xf * _make_xf(ISD1_BOW_GASH_LOCAL, Vector3(0.0, 0.0, -12.0))
	if _shear_light != null and is_instance_valid(_shear_light):
		if show_seam:
			var pulse := 0.82 + 0.18 * sin(t * 28.0)
			var decay := 1.0 - clampf((t - T_GATE_SHATTER) / 3.5, 0.0, 0.75)
			_shear_light.light_energy = 42.0 * pulse * decay
			_shear_light.position = seam_xf.origin + Vector3(0.0, 28.0, 0.0)
		else:
			_shear_light.light_energy = 0.0

	# 5. ICONIC ROGUE ONE BRIDGE-TOWER DECAPITATION (t >= 6.15s, cleanly reversible!)
	var severed := (t >= T_BRIDGE_SEVER)
	for bm in _isd2_bridge_meshes:
		if is_instance_valid(bm):
			bm.visible = not severed
	for en2 in _isd2_engine_nodes:
		if is_instance_valid(en2):
			# Extinguish ISD2 stern engines shortly after bridge decapitation
			en2.visible = (t < T_BRIDGE_SEVER + 0.65)
	if _neck_wound != null and is_instance_valid(_neck_wound):
		_neck_wound.visible = (severed and not submerged)
		if severed:
			_neck_wound.transform = neck_xf
	var sev_bridge_pos := _bridge_detach_xf.origin
	if _sev_bridge != null and is_instance_valid(_sev_bridge):
		_sev_bridge.visible = severed
		if severed:
			var b_age := maxf(0.0, t - T_BRIDGE_SEVER)
			sev_bridge_pos = _bridge_detach_xf.origin + Vector3(
				36.0 * b_age,
				26.0 * b_age - 2.4 * b_age * b_age,
				-24.0 * b_age
			)
			var base_q := _bridge_detach_xf.basis.get_rotation_quaternion()
			var tumble_q := _make_xf(Vector3.ZERO, Vector3(36.0 * b_age, -22.0 * b_age, -48.0 * b_age)).basis.get_rotation_quaternion()
			_sev_bridge.transform = Transform3D(Basis(tumble_q * base_q), sev_bridge_pos)

	# 6. Shield Gate Obliteration into 7 Curved Ring-Truss Arcs + Shockwave (t >= 12.80s)
	var gate_shat := (t >= T_GATE_SHATTER)
	if _gate != null and is_instance_valid(_gate):
		_gate.visible = not gate_shat
		if gate_shat:
			_gate.set("alive", false)
			if _gate.has_method("set_colliders_enabled"):
				_gate.call("set_colliders_enabled", false)
	if _skybox_gate != null and is_instance_valid(_skybox_gate):
		_skybox_gate.visible = not gate_shat

	for ga in _gate_arcs:
		var gn: Node3D = ga["node"] as Node3D
		if gn == null or not is_instance_valid(gn):
			continue
		gn.visible = gate_shat
		if gate_shat:
			var g_age := maxf(0.0, t - T_GATE_SHATTER)
			var ang: float = float(ga["ang"])
			var rad: float = 225.0 + float(ga["rad_speed"]) * g_age
			var gpos := Vector3(
				sin(ang) * rad,
				GATE_LOCAL_CENTER.y + _oy + float(ga["y_vel"]) * g_age - 9.0 * g_age * g_age,
				GATE_LOCAL_CENTER.z + cos(ang) * rad
			)
			var sp_v: Vector3 = ga["spin"] as Vector3
			gn.transform = _make_xf(gpos, Vector3(sp_v.x * g_age, rad_to_deg(ang) + sp_v.y * g_age, sp_v.z * g_age))

	if _gate_shock_mesh != null and is_instance_valid(_gate_shock_mesh):
		var sw_prog := clampf((t - T_GATE_SHATTER) / 2.6, 0.0, 1.0)
		_gate_shock_mesh.visible = (gate_shat and sw_prog < 0.99)
		if _gate_shock_mesh.visible and _gate_shock_mat != null:
			_gate_shock_mat.set_shader_parameter("progress", sw_prog)
	if _gate_blast_light != null and is_instance_valid(_gate_blast_light):
		if gate_shat:
			var b_prog := clampf((t - T_GATE_SHATTER) / 2.2, 0.0, 1.0)
			_gate_blast_light.light_energy = 68.0 * pow(1.0 - b_prog, 1.8)
			_gate_blast_light.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 35.0, GATE_LOCAL_CENTER.z)
		elif t >= T_GATE_IMPACT:
			var imp_p := clampf((t - T_GATE_IMPACT) / (T_GATE_SHATTER - T_GATE_IMPACT), 0.0, 1.0)
			_gate_blast_light.light_energy = 26.0 * (0.45 + 0.55 * imp_p)
			_gate_blast_light.position = Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy + 25.0, GATE_LOCAL_CENTER.z)
		else:
			_gate_blast_light.light_energy = 0.0

	# 7. High-Detail Beveled ISD Hull Slabs & Superstructure Girder-Turret Wrecks
	for dc in _debris_chunks:
		var dn: Node3D = dc["node"] as Node3D
		if dn == null or not is_instance_valid(dn):
			continue
		var st_d: float = float(dc["spawn_t"])
		var active_d := (t >= st_d)
		dn.visible = active_d
		if active_d:
			var d_age := maxf(0.0, t - st_d)
			var is_g: bool = bool(dc["is_gate"])
			var base_p: Vector3
			if is_g:
				var ag: float = float(dc["ang"])
				base_p = Vector3(sin(ag) * 185.0, GATE_LOCAL_CENTER.y + _oy + 12.0, GATE_LOCAL_CENTER.z + cos(ag) * 185.0)
			else:
				base_p = _bridge_detach_xf.origin
			var vel_v: Vector3 = dc["vel"] as Vector3
			var sp_deg: Vector3 = dc["spin_deg"] as Vector3
			var pos_d := base_p + vel_v * d_age + Vector3(0.0, -4.5 * d_age * d_age, 0.0)
			dn.transform = _make_xf(pos_d, sp_deg * d_age)

	# 8. Update Deterministic 3D Grinding Spark Torrent & Volumetric Fire/Smoke Plumes
	_update_spark_pool(t, bite_world, seam_xf.origin, sev_bridge_pos, isd1_hull_xf)
	_update_smoke_pool(t, bite_world, seam_xf.origin, neck_xf.origin, sev_bridge_pos)

	# 9. Planetary Shield Collapse Callback (12.8..16.0s -> collapse_t 0.0..1.0)
	if gate_shat and _cb_collapse_progress.is_valid():
		var col_u := clampf((t - T_GATE_SHATTER) / (T_COLLAPSE_END - T_GATE_SHATTER), 0.0, 1.0)
		_cb_collapse_progress.call(col_u)

	# 10. One-Shot Cinematic Milestones & Live Explosions
	if spawn_fx:
		_trigger_milestones_and_booms(t, dt, bite_world, seam_xf.origin, sev_bridge_pos, isd1_xf.origin, isd2_xf.origin)


func _update_spark_pool(t: float, bite_w: Vector3, seam_w: Vector3, bridge_w: Vector3, isd1_hull_xf: Transform3D) -> void:
	if _spark_mm == null or _spark_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_SEQUENCE_END - 0.1)
	_spark_mm.visible = any_active
	if not any_active:
		return
	var mm := _spark_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)

	for i in range(_spark_seeds.size()):
		var sd: Dictionary = _spark_seeds[i]
		var st_id: int = int(sd["stream"])
		var active := false
		var orig := Vector3.ZERO
		if st_id == 0:
			active = (t >= T_HH_IMPACT and t < T_PEEL_AND_DIVE + 0.4)
			orig = bite_w + (isd1_hull_xf.basis * (sd["off"] as Vector3) * 0.35)
		elif st_id == 1:
			active = (t >= T_FIRST_GRIND and t < T_GATE_SHATTER + 2.2)
			orig = seam_w + (sd["off"] as Vector3)
		else:
			active = (t >= T_BRIDGE_SEVER and t < T_GATE_SHATTER + 2.0)
			orig = bridge_w + (sd["off"] as Vector3) * 0.45

		if not active:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var age: float = fposmod(t * float(sd["rate"]) + float(sd["phase"]), 1.0)
		var dir: Vector3 = sd["dir"] as Vector3
		var spd: float = float(sd["speed"])
		var p := orig + dir * (spd * age) + Vector3(0.0, -32.0 * age * age, 0.0)
		var vel := (dir * spd + Vector3(0.0, -64.0 * age, 0.0)).normalized()
		if vel.length_squared() < 0.001:
			vel = Vector3.UP
		var ref_v := Vector3.RIGHT if absf(vel.y) > 0.92 else Vector3.UP
		var x_ax := vel.cross(ref_v).normalized()
		var z_ax := x_ax.cross(vel).normalized()
		var len_s := float(sd["length"]) * (1.15 - 0.55 * age)
		var wid_s := float(sd["width"]) * (1.0 - 0.45 * age)
		var b := Basis(x_ax * wid_s, vel * len_s, z_ax * wid_s)
		mm.set_instance_transform(i, Transform3D(b, p))
		var fade := sin(clampf(age, 0.0, 1.0) * PI)
		var col: Color = sd["col"] as Color
		mm.set_instance_color(i, Color(col.r, col.g, col.b, fade))


func _update_smoke_pool(t: float, bite_w: Vector3, seam_w: Vector3, neck_w: Vector3, bridge_w: Vector3) -> void:
	if _smoke_mm == null or _smoke_mm.multimesh == null:
		return
	var any_active := (t >= T_HH_IMPACT and t < T_SEQUENCE_END - 0.05)
	_smoke_mm.visible = any_active
	if not any_active:
		return
	if _smoke_mat != null:
		_smoke_mat.set_shader_parameter("sim_t", t)
	var mm := _smoke_mm.multimesh
	var zero_xf := Transform3D(Basis.from_scale(Vector3(0.0001, 0.0001, 0.0001)), Vector3.ZERO)

	for i in range(_smoke_seeds.size()):
		var sd: Dictionary = _smoke_seeds[i]
		var src_id: int = int(sd["src"])
		var active := false
		var orig := Vector3.ZERO
		if src_id == 0:
			active = (t >= T_FIRST_GRIND)
			orig = seam_w
		elif src_id == 1:
			active = (t >= T_BRIDGE_SEVER)
			orig = neck_w
		elif src_id == 2:
			active = (t >= T_BRIDGE_SEVER)
			orig = bridge_w
		else:
			active = (t >= T_HH_IMPACT)
			orig = bite_w

		if not active:
			mm.set_instance_transform(i, zero_xf)
			mm.set_instance_color(i, Color(0.0, 0.0, 0.0, 0.0))
			continue

		var ph: float = fposmod(t * float(sd["rate"]) + float(sd["phase"]), 1.0)
		var drift: Vector3 = sd["drift"] as Vector3
		var pos := orig + drift * ph
		var sz: float = float(sd["base_sz"]) * lerpf(0.75, 2.35, ph)
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * sz), pos))
		var heat: float = pow(1.0 - ph, 1.85) * (0.95 if src_id <= 1 else 0.72)
		var alpha: float = sin(ph * PI) * 0.76
		mm.set_instance_color(i, Color(heat, 0.5, float(sd["seed_b"]), alpha))


func _play_sfx(sfx_key: String, db: float = 0.0) -> void:
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null and fa.has_method("play_sfx"):
		fa.call("play_sfx", sfx_key, db)


func _trigger_milestones_and_booms(t: float, dt: float, bite_w: Vector3, seam_w: Vector3, bridge_w: Vector3, p1: Vector3, p2: Vector3) -> void:
	if t >= T_HH_IMPACT and not _did_hh_impact:
		_did_hh_impact = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", bite_w, 7.6, Color(1.0, 0.58, 0.16), true)
			_vfx.call("spawn_explosion", bite_w + Vector3(-12.0, 10.0, 18.0), 5.2, Color(0.45, 0.92, 1.0), true)
		_play_sfx("exp_capital", -4.0)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.72)
		if _cb_hh_impact.is_valid():
			_cb_hh_impact.call()

	if t >= T_FIRST_GRIND and not _did_first_grind:
		_did_first_grind = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", seam_w, 8.6, Color(1.0, 0.54, 0.12), true)
			_vfx.call("spawn_explosion", seam_w + Vector3(24.0, 14.0, -18.0), 6.8, Color(1.0, 0.68, 0.20), true)
		_play_sfx("exp_capital", -3.0)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.80)
		if _cb_isd_collision.is_valid():
			_cb_isd_collision.call()

	if t >= T_BRIDGE_SEVER and not _did_bridge_sever:
		_did_bridge_sever = true
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", bridge_w, 9.4, Color(1.0, 0.56, 0.14), true)
			_vfx.call("spawn_explosion", bridge_w + Vector3(-22.0, -8.0, 14.0), 7.2, Color(1.0, 0.72, 0.24), true)
			_vfx.call("spawn_explosion", seam_w + Vector3(12.0, 16.0, -14.0), 7.8, Color(1.0, 0.44, 0.08), true)
		_play_sfx("exp_capital", -2.2)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 0.92)
		if _cb_bridge_sever.is_valid():
			_cb_bridge_sever.call()

	if t >= T_GATE_IMPACT and not _did_gate_crash:
		_did_gate_crash = true
		var gate_w := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy, GATE_LOCAL_CENTER.z)
		_play_sfx("shield_break", -3.0)
		_play_sfx("exp_capital", -1.8)
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", gate_w + Vector3(0.0, 12.0, 0.0), 11.2, Color(0.32, 0.92, 1.0), true)
			_vfx.call("spawn_explosion", gate_w + Vector3(-54.0, 22.0, 18.0), 9.4, Color(1.0, 0.54, 0.14), true)
			_vfx.call("spawn_explosion", gate_w + Vector3(62.0, 18.0, -24.0), 9.0, Color(1.0, 0.46, 0.10), true)
		if _player != null and _player.has_method("add_camera_shake"):
			_player.call("add_camera_shake", 1.0)
		if _lens_fx != null and _lens_fx.has_method("trigger_flare"):
			_lens_fx.call("trigger_flare", Color(0.36, 0.92, 1.0), 0.95, Vector2(0.50, 0.54), 1.10)
		if _cb_gate_crash.is_valid():
			_cb_gate_crash.call(gate_w)

	if t >= T_GATE_SHATTER and not _did_gate_shatter:
		_did_gate_shatter = true
		var gate_w2 := Vector3(GATE_LOCAL_CENTER.x, GATE_LOCAL_CENTER.y + _oy, GATE_LOCAL_CENTER.z)
		if _vfx != null and _vfx.has_method("spawn_explosion"):
			_vfx.call("spawn_explosion", gate_w2, 12.8, Color(0.36, 0.94, 1.0), true)
			_vfx.call("spawn_explosion", gate_w2 + Vector3(-175.0, 8.0, 25.0), 9.2, Color(1.0, 0.52, 0.14), true)
			_vfx.call("spawn_explosion", gate_w2 + Vector3(185.0, 6.0, -18.0), 9.0, Color(1.0, 0.48, 0.12), true)
			_vfx.call("spawn_explosion", gate_w2 + Vector3(12.0, 10.0, -175.0), 8.6, Color(0.42, 0.92, 1.0), true)
		_play_sfx("exp_capital", -1.5)
		if _cb_gate_shatter.is_valid():
			_cb_gate_shatter.call()

	if t >= T_SHIELD_BROKEN and not _did_shield_break:
		_did_shield_break = true
		if _cb_shield_break.is_valid():
			_cb_shield_break.call()

	# Continuous chain explosions walking along the torn dorsal trench & plunging hulls
	if t >= T_FIRST_GRIND and t < T_SEQUENCE_END - 0.8 and _vfx != null and _vfx.has_method("spawn_explosion"):
		_boom_cd -= dt
		if _boom_cd <= 0.0:
			_boom_cd = 0.34 if t < T_PEEL_AND_DIVE else 0.40
			var ctr := seam_w if t < T_PEEL_AND_DIVE else p1.lerp(p2, 0.5)
			var off := Vector3(randf_range(-48.0, 48.0), randf_range(-20.0, 38.0), randf_range(-52.0, 52.0))
			_vfx.call("spawn_explosion", ctr + off, randf_range(5.2, 8.2), Color(1.0, 0.52, 0.12), true)


func break_shield_immediate(with_gate_debris: bool = false) -> void:
	_set_all_fx_hidden()
	if _gate != null and is_instance_valid(_gate):
		_gate.visible = false
		_gate.set("alive", false)
		if _gate.has_method("set_colliders_enabled"):
			_gate.call("set_colliders_enabled", false)
	if _skybox_gate != null and is_instance_valid(_skybox_gate):
		_skybox_gate.visible = false
	if _isd1 != null and is_instance_valid(_isd1):
		_isd1.set("alive", false)
		_isd1.visible = false
		if _isd1.has_method("set_colliders_enabled"):
			_isd1.call("set_colliders_enabled", false)
	if _isd2 != null and is_instance_valid(_isd2):
		_isd2.set("alive", false)
		_isd2.visible = false
		if _isd2.has_method("set_colliders_enabled"):
			_isd2.call("set_colliders_enabled", false)
	if with_gate_debris:
		apply_pose(14.5, false, 0.016)
		if _isd1 != null and is_instance_valid(_isd1):
			_isd1.visible = false
		if _isd2 != null and is_instance_valid(_isd2):
			_isd2.visible = false


func get_recommended_preview_camera(ram_t: float) -> Dictionary:
	if ram_t < 4.8:
		return {
			"cam_pos": Vector3(-525.0, 1710.0 + _oy, -225.0),
			"look_pos": Vector3(-310.0, 1628.0 + _oy, -565.0),
			"fov": 50.0,
			"player_pos": Vector3(-435.0, 1695.0 + _oy, -295.0),
			"player_rot": Vector3(-8.0, -24.0, -14.0),
			"notice": "HAMMERHEAD CORVETTE FULL BURN - RAMMING ISD PERSECUTOR!",
			"notice_col": Color(1.0, 0.86, 0.36),
		}
	if ram_t < 7.3:
		return {
			"cam_pos": Vector3(135.0, 1748.0 + _oy, -195.0),
			"look_pos": Vector3(245.0, 1648.0 + _oy, -595.0),
			"fov": 48.0,
			"player_pos": Vector3(155.0, 1732.0 + _oy, -265.0),
			"player_rot": Vector3(-12.0, 16.0, -16.0),
			"notice": "ISD PERSECUTOR SLICING THROUGH ISD INTIMIDATOR BRIDGE!",
			"notice_col": Color(1.0, 0.76, 0.28),
		}
	if ram_t < 9.5:
		return {
			"cam_pos": Vector3(-265.0, 1820.0 + _oy, -20.0),
			"look_pos": Vector3(105.0, 1605.0 + _oy, -555.0),
			"fov": 54.0,
			"player_pos": Vector3(-195.0, 1790.0 + _oy, -95.0),
			"player_rot": Vector3(-12.0, -24.0, -12.0),
			"notice": "HAMMERHEAD CORVETTE PUSHING LOCKED STAR DESTROYERS!",
			"notice_col": Color(1.0, 0.86, 0.36),
		}
	if ram_t < 12.6:
		return {
			"cam_pos": Vector3(45.0, 1795.0 + _oy, 230.0),
			"look_pos": Vector3(25.0, 1455.0 + _oy, -520.0),
			"fov": 58.0,
			"player_pos": Vector3(68.0, 1762.0 + _oy, 165.0),
			"player_rot": Vector3(-18.0, 8.0, -14.0),
			"notice": "TWIN STAR DESTROYERS PLUNGING INTO SHIELD GATE!",
			"notice_col": Color(1.0, 0.72, 0.26),
		}
	return {
		"cam_pos": Vector3(25.0, 1825.0 + _oy, 375.0),
		"look_pos": Vector3(0.0, 1385.0 + _oy, -520.0),
		"fov": 62.0,
		"player_pos": Vector3(42.0, 1785.0 + _oy, 305.0),
		"player_rot": Vector3(-18.0, 6.0, -12.0),
		"notice": "SHIELD GATE DESTROYED - DIVE TO SCARIF SURFACE!",
		"notice_col": Color(0.38, 0.96, 1.0),
	}


func get_shear_world_pos() -> Vector3:
	return _last_shear_pos


func is_bridge_severed() -> bool:
	return _did_bridge_sever


func is_gate_shattered() -> bool:
	return _did_gate_shatter
