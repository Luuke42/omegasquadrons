class_name MandaloreBombardment
extends Node3D

# Omega Squadrons v0.25.16 - Mandalore Live Circling TIE Bombers & Destructible Sundari City Engine.
# Features:
# - 4 looming orbital Imperial Star Destroyers firing staggered salvos of discrete
#   emerald-green turbolaser bolts down onto the 3,800m Sundari megacity.
# - 12 (9 mobile) real, targetable, shootable, looping & respawning TIE/sa Bombers
#   (AiSquadronShip with custom_flight_controlled = true) in 3-ship V-flights actively
#   circling & banking directly over Sundari city (orbital bombing rings + sweeping figure-8)
#   with glowing ventral bomb-bay hatches dropping 3-4 bomb sticks onto Sundari towers.
# - 20 (12 mobile) TRUE Destructible Sundari Skyscraper Towers (mandalore_destructible_tower_aaa.glb)
#   with real layer-2 StaticBody3D collision hulls, SpaceVFX hull-accurate OBB hit registration
#   (destructible by BOTH player/AI weapons AND circling TIE Bomber proton bombs!),
#   visceral 3-stage structural destruction (heavy damage smoke/sparks -> seismic topple collapse
#   with floor-by-floor fireballs, flying beveled concrete/girder debris, pyroclastic shockwave ring
#   & dynamic orange OmniLight3D -> smoldering mandalore_rubble_aaa.glb crater + newly opened flight gap!).
# - 10-slot pre-allocated pool of animated multi-puff mushroom explosions & volumetric ash storm.
# Compatible with Desktop Forward+ and Mobile Vulkan. Strictly 7-bit ASCII. Zero bare autoload globals.

const GROUND_Y: float = -132.0
const BOMB_DETONATE_Y: float = -130.0
const BOMB_GRAVITY: float = 52.0
const EXPLOSION_POOL_SIZE: int = 10
const EXPLOSION_DURATION: float = 12.0
const SHOCKWAVE_START_T: float = 0.08
const SHOCKWAVE_END_T: float = 5.50
const OMNI_SLOT_COUNT: int = 4
const DESCENT_DURATION: float = 4.6
const SUNDARI_CENTER: Vector3 = Vector3(0.0, -130.0, -1850.0)
const TOWER_GLB_PATH: String = "res://assets/env/mandalore_destructible_tower_aaa.glb"
const RUBBLE_GLB_PATH: String = "res://assets/env/mandalore_rubble_aaa.glb"
const TOWER_CANON_HEIGHT: float = 100.0
const TOWER_CANON_WIDTH: float = 34.0

const BILLOW_MUSHROOM_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float seed = 0.0;
uniform float age = 0.0;
uniform float heat = 1.0;
uniform float opacity = 1.0;
uniform float rot_angle = 0.0;
uniform float mobile_mode = 0.0;
uniform float puff_kind = 0.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(back_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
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

float fbm_billow(vec2 p, float is_mob) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	v += a * n2(p);
	p = rot * p * 2.04 + vec2(1.7, -1.3);
	a *= 0.5;
	v += a * n2(p);
	if (is_mob < 0.5) {
		p = rot * p * 2.06 + vec2(-1.2, 2.1);
		a *= 0.5;
		v += a * n2(p);
		p = rot * p * 2.03 + vec2(2.3, 0.8);
		a *= 0.5;
		v += a * n2(p);
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.86) {
		discard;
	}
	float rc = cos(rot_angle);
	float rs = sin(rot_angle);
	vec2 p_n = vec2(p.x * rc - p.y * rs, p.x * rs + p.y * rc);
	vec2 flow = vec2(seed * 2.31 + sin(age * 0.26 + seed) * 0.14, -age * 0.36 + seed * 1.17);
	float n1 = fbm_billow(p_n * 2.65 + flow, mobile_mode);
	float n2_val = fbm_billow(p_n * 4.90 + vec2(n1 * 0.85, -n1 * 0.65) - flow * 1.15 + vec2(3.7, -2.1), mobile_mode);
	float ridge = 1.0 - abs(n2_val * 2.0 - 1.0);
	float fissure = pow(max(ridge, 0.0), 3.10) * (0.38 + 0.62 * n1);
	float billow_lobe = clamp(0.56 + n1 * 0.66 + (n2_val - 0.5) * 0.42, 0.0, 1.38);

	float r_turb = r + (0.5 - n1) * 0.14 + (0.5 - n2_val) * 0.07;
	float radial_base = pow(max(1.0 - smoothstep(0.14, 0.82, r_turb), 0.0), 1.32);
	float outer_guard = 1.0 - smoothstep(0.60, 0.84, r);
	float alpha_raw = clamp(radial_base * billow_lobe * outer_guard * 1.48, 0.0, 1.0);
	float alpha_final = alpha_raw * opacity;
	if (alpha_final < 0.015) {
		discard;
	}

	float inner_mask = 1.0 - smoothstep(0.08, 0.56, r_turb);
	float under_glow = clamp(-p.y * 0.78 + 0.28, 0.0, 1.0) * (1.0 - smoothstep(0.18, 0.72, r));
	float top_cool = clamp(p.y * 0.65 + 0.42, 0.0, 1.0);
	float vent_bias = puff_kind < 0.5 ? 1.05 : (puff_kind > 1.5 ? 0.48 : 0.86);
	float furnace_core = inner_mask * 0.58 + under_glow * (puff_kind > 1.5 ? 0.24 : 0.66) + fissure * 0.96;
	float soot_crust = (1.0 - inner_mask) * 0.62 + top_cool * 0.36;
	float t_local = clamp(heat * vent_bias * furnace_core - soot_crust, 0.0, 1.32);

	vec3 c_soot_dark = vec3(0.05, 0.04, 0.04);
	vec3 c_soot_rim = vec3(0.11, 0.092, 0.085);
	vec3 c_crimson = vec3(0.52, 0.075, 0.015);
	vec3 c_molten = vec3(1.68, 0.46, 0.05);
	vec3 c_plasma = vec3(2.85, 2.24, 1.32);

	vec3 soot = mix(c_soot_dark, c_soot_rim, clamp(n1 * 0.62 + top_cool * 0.22, 0.0, 1.0));
	vec3 col = mix(soot, c_crimson, smoothstep(0.22, 0.44, t_local));
	col = mix(col, c_molten, smoothstep(0.44, 0.68, t_local));
	col = mix(col, c_plasma, smoothstep(0.68, 0.98, t_local));

	float hdr_gain = 1.0 + smoothstep(0.58, 1.04, t_local) * 1.28;
	ALBEDO = col * hdr_gain;
	ALPHA = clamp(alpha_final, 0.0, 0.96);
}
"""

const SHOCKWAVE_RING_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform float progress = 0.0;
uniform float seed = 0.0;
uniform float mobile_mode = 0.0;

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

float fbm_ring(vec2 p, float px_p, float is_mob) {
	float b1 = 1.0 - smoothstep(0.14, 0.48, px_p);
	float b2 = 1.0 - smoothstep(0.14, 0.48, px_p * 2.15);
	float v = 0.55 * mix(0.5, n2(p), b1);
	v += 0.30 * mix(0.5, n2(p * 2.15 + vec2(2.4, -1.7)), b2);
	if (is_mob < 0.5) {
		float b3 = 1.0 - smoothstep(0.14, 0.48, px_p * 4.35);
		v += 0.15 * mix(0.5, n2(p * 4.35 + vec2(-1.9, 3.1)), b3);
	} else {
		v += 0.15 * 0.5;
	}
	return v;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.96) {
		discard;
	}
	float ang = atan(p.y, p.x);
	vec2 np = vec2(cos(ang) * 3.1 + seed, sin(ang) * 3.1 - progress * 2.4) + p * 3.2;
	float px_np = max(length(dFdx(np)), length(dFdy(np)));
	float turb = fbm_ring(np, px_np, mobile_mode);
	float broken = smoothstep(0.24, 0.84, turb);
	float graze_fade = smoothstep(0.02, 0.16, abs(dot(normalize(NORMAL), normalize(VIEW))));
	float ring_center = mix(0.56, 0.74, progress);
	float ring_width = mix(0.20, 0.15, progress);
	float band = exp(-pow((r - ring_center) / ring_width, 2.0));
	float inner_skirt = smoothstep(0.20, 0.58, r) * (1.0 - smoothstep(0.62, 0.90, r)) * 0.36;
	float edge_guard = (1.0 - smoothstep(0.76, 0.95, r)) * smoothstep(0.12, 0.38, r);
	float fade_env = smoothstep(0.0, 0.10, progress) * pow(max(1.0 - clamp(progress, 0.0, 1.0), 0.0), 1.45);
	float dens = (band * (0.35 + 0.95 * broken) + inner_skirt * broken) * edge_guard * fade_env * graze_fade;
	if (dens < 0.012) {
		discard;
	}
	float heat_t = pow(max(1.0 - clamp(progress, 0.0, 1.0), 0.0), 2.1);
	vec3 dust_col = mix(vec3(0.14, 0.11, 0.09), vec3(0.32, 0.24, 0.18), broken);
	vec3 ember_edge = vec3(0.92, 0.38, 0.09);
	vec3 col = mix(dust_col, ember_edge, clamp(heat_t * band * 0.78, 0.0, 0.82));
	float gain = 1.0 + heat_t * band * 0.65;
	ALBEDO = col * gain;
	ALPHA = clamp(dens * 0.52, 0.0, 0.52);
}
"""

const ORBITAL_BOLT_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 bolt_col : source_color = vec3(0.16, 1.0, 0.34);
uniform vec3 core_col : source_color = vec3(0.94, 1.0, 0.94);
uniform float intensity = 8.4;
uniform float fade = 1.0;

varying float v_along;

void vertex() {
	v_along = clamp((VERTEX.y + 7.0) / 14.0, 0.0, 1.0);
}

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float tail_taper = smoothstep(0.0, 0.36, v_along);
	float nose_soft = 1.0 - smoothstep(0.92, 1.0, v_along);
	float core = pow(ndv, 3.2) * smoothstep(0.16, 0.88, v_along);
	float sheath = pow(ndv, 1.35) * tail_taper * (0.38 + 0.62 * nose_soft);
	float pulse = 0.88 + 0.12 * sin(v_along * 18.0 - TIME * 34.0);
	vec3 col = mix(bolt_col, core_col, clamp(core * 0.92, 0.0, 0.96));
	float w = (sheath * 0.72 + core * 1.48) * pulse * fade;
	ALBEDO = col * w * intensity;
	ALPHA = clamp(sheath * fade, 0.0, 1.0);
}
"""

const SOFT_GLOW_BILLBOARD_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 core_col : source_color = vec3(1.0, 0.98, 0.90);
uniform vec3 halo_col : source_color = vec3(0.24, 1.0, 0.40);
uniform float intensity = 5.5;
uniform float fade = 1.0;
uniform float spike_gain = 0.55;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	vec3 right_w = INV_VIEW_MATRIX[0].xyz;
	vec3 up_w = INV_VIEW_MATRIX[1].xyz;
	vec3 back_w = INV_VIEW_MATRIX[2].xyz;
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	mat4 bm = mat4(
		vec4(right_w * sx, 0.0),
		vec4(up_w * sy, 0.0),
		vec4(back_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm;
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r >= 0.88) {
		discard;
	}
	float core = exp(-r * r * 16.0);
	float halo = exp(-r * r * 4.2) * 0.58;
	float sp_x = exp(-abs(p.y) * 24.0) * exp(-abs(p.x) * 2.8);
	float sp_y = exp(-abs(p.x) * 24.0) * exp(-abs(p.y) * 2.8);
	float edge = 1.0 - smoothstep(0.46, 0.86, r);
	float e = (core * 1.45 + halo + (sp_x + sp_y) * spike_gain) * edge * fade;
	if (e < 0.005) {
		discard;
	}
	vec3 col = mix(halo_col, core_col, clamp(core * 1.05, 0.0, 0.95));
	ALBEDO = col * e * intensity;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const BOMB_CORE_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, fog_disabled;

uniform vec3 orb_col : source_color = vec3(0.45, 0.86, 1.0);
uniform vec3 core_col : source_color = vec3(1.0, 0.98, 0.92);
uniform float gain = 8.4;

void fragment() {
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float rim = pow(ndv, 2.1);
	float hot = pow(ndv, 4.4);
	float pulse = 0.90 + 0.10 * sin(TIME * 32.0);
	vec3 col = mix(orb_col, core_col, hot * 0.92);
	ALBEDO = col * rim * gain * pulse;
	ALPHA = clamp(rim, 0.0, 1.0);
}
"""

const BOMB_TRAIL_SHADER: String = """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 trail_col : source_color = vec3(0.54, 0.88, 1.0);
uniform vec3 head_col : source_color = vec3(1.0, 0.96, 0.86);
uniform float gain = 5.4;

void fragment() {
	float along = clamp(1.0 - UV.y, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float f = pow(along, 1.55) * pow(ndv, 1.35) * smoothstep(0.0, 0.08, along) * (1.0 - smoothstep(0.94, 1.0, along));
	vec3 col = mix(trail_col, head_col, pow(along, 2.2) * 0.72);
	ALBEDO = col * f * gain;
	ALPHA = clamp(f, 0.0, 1.0);
}
"""


# ---------------------------------------------------------------------------
# Destructible Sundari Skyscraper Building (3-Stage Structural Destruction)
# ---------------------------------------------------------------------------
class DestructibleSundariBuilding:
	extends Node3D

	const STATE_INTACT: int = 0
	const STATE_DAMAGED: int = 1
	const STATE_COLLAPSING: int = 2
	const STATE_RUBBLE: int = 3

	var building_idx: int = 0
	var display_name: String = "Sundari Spire"
	var faction: String = "destructible"
	var is_bot: bool = false
	var alive: bool = true
	var hit_radius: float = 26.0
	var max_hp: float = 180.0
	var hp: float = 180.0
	var state: int = STATE_INTACT

	var base_pos: Vector3 = Vector3.ZERO
	var tower_height: float = 120.0
	var half_w: float = 18.0
	var half_d: float = 18.0
	var center_y_off: float = 54.0
	var yaw_rad: float = 0.0

	var collapse_t: float = 0.0
	var collapse_dur: float = 3.8
	var topple_axis: Vector3 = Vector3.RIGHT
	var topple_angle_rad: float = 0.46
	var _next_fireball_stage: int = 0
	var _smoke_age: float = 0.0
	var _spark_cd: float = 0.25
	var _last_hit_local: Vector3 = Vector3(0.0, 12.0, 14.0)

	var _director: MandaloreBombardment = null
	var _solid_body: StaticBody3D = null
	var _solid_shape: CollisionShape3D = null
	var _tower_pivot: Node3D = null
	var _tower_visual: Node3D = null
	var _rubble_holder: Node3D = null
	var _scorch_flares: Array[Dictionary] = []
	var _smoke_puffs: Array[Dictionary] = []
	var _damage_mats: Array[StandardMaterial3D] = []

	func init_building(
		director: MandaloreBombardment,
		idx: int,
		b_name: String,
		ground_pos: Vector3,
		height_m: float,
		width_scale: float,
		rot_deg: float,
		hull_tint: Color,
		tower_scene: PackedScene,
		rubble_scene: PackedScene,
		topple_dir_deg: float,
		topple_tilt_deg: float
	) -> void:
		_director = director
		building_idx = idx
		display_name = b_name
		base_pos = ground_pos
		tower_height = clampf(height_m, 65.0, 175.0)
		var w_sc: float = clampf(width_scale, 0.78, 1.32)
		half_w = (TOWER_CANON_WIDTH * 0.5) * w_sc
		half_d = (TOWER_CANON_WIDTH * 0.5) * w_sc
		center_y_off = tower_height * 0.44
		yaw_rad = deg_to_rad(rot_deg)
		hit_radius = maxf(half_w, half_d) * 1.18
		max_hp = lerpf(150.0, 225.0, clampf((tower_height - 65.0) / 110.0, 0.0, 1.0))
		hp = max_hp
		alive = true
		state = STATE_INTACT
		collapse_t = 0.0
		collapse_dur = lerpf(3.3, 4.1, fposmod(float(idx) * 0.37, 1.0))
		topple_axis = Vector3(cos(deg_to_rad(topple_dir_deg)), 0.0, sin(deg_to_rad(topple_dir_deg))).normalized()
		topple_angle_rad = deg_to_rad(clampf(topple_tilt_deg, 18.0, 38.0))

		name = "DestructibleSundariTower_%02d" % idx
		position = Vector3(ground_pos.x, ground_pos.y + center_y_off, ground_pos.z)
		rotation = Vector3(0.0, yaw_rad, 0.0)

		# 1. Layer-2 StaticBody3D Collision Hull named "SolidCollider" (prevents CollisionBaker double-bake!)
		_solid_body = StaticBody3D.new()
		_solid_body.name = "SolidCollider"
		_solid_body.collision_layer = 2
		_solid_body.collision_mask = 0
		_solid_shape = CollisionShape3D.new()
		_solid_shape.name = "TowerHullBox"
		var bshape := BoxShape3D.new()
		bshape.size = Vector3(half_w * 1.76, tower_height * 0.94, half_d * 1.76)
		_solid_shape.shape = bshape
		_solid_shape.position = Vector3(0.0, tower_height * 0.47 - center_y_off, 0.0)
		_solid_body.add_child(_solid_shape)
		add_child(_solid_body)

		# 2. Tower Pivot seated at ground base (y = -center_y_off) for crisp base-hinge topple collapse!
		#    Name contains "Debris" so CollisionBaker deferred collect_bake_jobs NEVER bakes static trimeshes onto it.
		_tower_pivot = Node3D.new()
		_tower_pivot.name = "TowerDebrisPivot_%02d" % idx
		_tower_pivot.position = Vector3(0.0, -center_y_off, 0.0)
		add_child(_tower_pivot)

		var h_sc: float = tower_height / TOWER_CANON_HEIGHT
		if tower_scene != null:
			_tower_visual = tower_scene.instantiate() as Node3D
		if _tower_visual == null:
			_tower_visual = Node3D.new()
		_tower_visual.name = "TowerDebrisMesh_%02d" % idx
		_tower_visual.scale = Vector3(w_sc, h_sc, w_sc)
		_apply_tower_tint(_tower_visual, hull_tint)
		if _director._is_mobile:
			_disable_shadows_rec(_tower_visual)
		_tower_pivot.add_child(_tower_visual)

		# 3. Sculpted Smoldering Rubble Base (hidden until collapse reveals the ruined crater!)
		_rubble_holder = Node3D.new()
		_rubble_holder.name = "RubbleDebrisBase_%02d" % idx
		_rubble_holder.position = Vector3(0.0, -center_y_off, 0.0)
		_rubble_holder.visible = false
		add_child(_rubble_holder)

		var r_mdl: Node3D = null
		if rubble_scene != null:
			r_mdl = rubble_scene.instantiate() as Node3D
		if r_mdl != null:
			r_mdl.name = "RubbleDebrisMesh_%02d" % idx
			var r_sc: float = w_sc * 1.06
			r_mdl.scale = Vector3(r_sc, clampf(h_sc * 0.92, 0.85, 1.38), r_sc)
			if _director._is_mobile:
				_disable_shadows_rec(r_mdl)
			_rubble_holder.add_child(r_mdl)

		# 4. Pre-allocated Scorch Molten Glow Decals (2 facade blast scars shown on Stage 1 damage!)
		for si in range(2):
			var sg: Dictionary = _director._make_glow_billboard(
				_tower_pivot,
				"FlareScorchScar_%d_%d" % [idx, si],
				Vector3(0.0, tower_height * (0.45 + float(si) * 0.22), half_d * 0.92),
				Vector2(half_w * 1.45, half_w * 1.45),
				Color(1.0, 0.92, 0.56),
				Color(1.0, 0.34, 0.04),
				4.8,
				0.28
			)
			var sn: Node3D = sg["node"] as Node3D
			sn.visible = false
			_scorch_flares.append({
				"node": sn,
				"mat": sg["mat"],
				"placed": false,
			})

		# 5. Pre-allocated Smoke & Ember Plume Puffs (shared across Stage 1 heavy damage & Stage 3 smoldering crater!)
		var puff_cnt: int = 2 if _director._is_mobile else 4
		var mob_f: float = 1.0 if _director._is_mobile else 0.0
		for pi in range(puff_cnt):
			var pmat := ShaderMaterial.new()
			pmat.shader = _director._billow_shader
			pmat.render_priority = 2
			pmat.set_shader_parameter("seed", float(idx) * 3.71 + float(pi) * 5.13)
			pmat.set_shader_parameter("age", 0.0)
			pmat.set_shader_parameter("heat", 0.48)
			pmat.set_shader_parameter("opacity", 0.0)
			pmat.set_shader_parameter("rot_angle", float(pi) * 1.57)
			pmat.set_shader_parameter("mobile_mode", mob_f)
			pmat.set_shader_parameter("puff_kind", 2.0 if pi > 0 else 0.0)

			var pmi := MeshInstance3D.new()
			pmi.name = "SmokePlumePuff_%02d_%d" % [idx, pi]
			pmi.mesh = _director._shared_quad_mesh
			pmi.material_override = pmat
			pmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			pmi.visible = false
			add_child(pmi)
			_smoke_puffs.append({
				"node": pmi,
				"mat": pmat,
				"phase": float(pi) / float(puff_cnt),
				"drift_ang": float(idx) * 1.1 + float(pi) * 1.65,
			})

	func _disable_shadows_rec(node: Node) -> void:
		if node is GeometryInstance3D:
			(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for ch in node.get_children():
			_disable_shadows_rec(ch)

	func _apply_tower_tint(node: Node, tint: Color) -> void:
		if node is MeshInstance3D:
			var mi := node as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						sm.albedo_color = Color(
							sm.albedo_color.r * tint.r,
							sm.albedo_color.g * tint.g,
							sm.albedo_color.b * tint.b,
							sm.albedo_color.a
						)
						mi.set_surface_override_material(s, sm)
						if not sm.emission_enabled:
							_damage_mats.append(sm)
		for ch in node.get_children():
			_apply_tower_tint(ch, tint)

	func get_top_world_y() -> float:
		return base_pos.y + tower_height

	func raycast_hull_hit(p0: Vector3, p1: Vector3, extra_rad: float = 0.0) -> Dictionary:
		if not alive or state >= STATE_COLLAPSING:
			return {"hit": false}
		var inv_xf: Transform3D = global_transform.affine_inverse()
		var lp0: Vector3 = inv_xf * p0
		var lp1: Vector3 = inv_xf * p1
		var pad: float = extra_rad + 2.6
		var bmin := Vector3(-half_w - pad, -center_y_off, -half_d - pad)
		var bmax := Vector3(half_w + pad, tower_height - center_y_off + pad * 0.5, half_d + pad)
		var d: Vector3 = lp1 - lp0
		var t_min: float = 0.0
		var t_max: float = 1.0
		var hit_n_loc := Vector3.UP

		for ax in range(3):
			var o_v: float = lp0[ax]
			var d_v: float = d[ax]
			var mn_v: float = bmin[ax]
			var mx_v: float = bmax[ax]
			if absf(d_v) < 0.00001:
				if o_v < mn_v or o_v > mx_v:
					return {"hit": false}
			else:
				var inv_d: float = 1.0 / d_v
				var t1: float = (mn_v - o_v) * inv_d
				var t2: float = (mx_v - o_v) * inv_d
				var n_sign: float = -1.0
				if t1 > t2:
					var tmp: float = t1
					t1 = t2
					t2 = tmp
					n_sign = 1.0
				if t1 > t_min:
					t_min = t1
					hit_n_loc = Vector3.ZERO
					hit_n_loc[ax] = n_sign
				if t2 < t_max:
					t_max = t2
				if t_min > t_max:
					return {"hit": false}

		var hit_loc: Vector3 = lp0 + d * t_min
		var hit_w: Vector3 = global_transform * hit_loc
		var nrm_w: Vector3 = (global_transform.basis * hit_n_loc).normalized()
		return {"hit": true, "pos": hit_w, "normal": nrm_w}

	func apply_hit(dmg: float, by_player: bool = false) -> void:
		var def_pos: Vector3 = base_pos + Vector3(0.0, tower_height * 0.52, half_d * 0.65)
		apply_hit_at(dmg, by_player, def_pos, Vector3.UP)

	func apply_hit_at(dmg: float, by_player: bool, hit_pos: Vector3, _hit_normal: Vector3 = Vector3.UP) -> void:
		if not alive or state >= STATE_COLLAPSING or dmg <= 0.0:
			return
		hp = maxf(0.0, hp - dmg)
		var rel_p: Vector3 = global_transform.affine_inverse() * hit_pos
		_last_hit_local = Vector3(
			clampf(rel_p.x, -half_w * 0.95, half_w * 0.95),
			clampf(rel_p.y + center_y_off, tower_height * 0.16, tower_height * 0.88),
			clampf(rel_p.z, -half_d * 0.95, half_d * 0.95)
		)

		if _director != null:
			_director._on_building_damaged_vfx(self, hit_pos, dmg, by_player)

		# Place glowing molten scorch scar decal right on the damaged wall
		for sf in _scorch_flares:
			if not bool(sf["placed"]):
				var sn: Node3D = sf["node"] as Node3D
				sn.position = _last_hit_local
				sn.visible = true
				sf["placed"] = true
				break

		if hp <= 0.0:
			_begin_collapse(by_player)
		elif hp < max_hp * 0.60 and state == STATE_INTACT:
			state = STATE_DAMAGED
			_apply_stage1_damage_look()

	func _apply_stage1_damage_look() -> void:
		# Subtly char the outer slate & ignite molten stress fracture glow along lower walls
		for dm in _damage_mats:
			if dm != null:
				dm.albedo_color = dm.albedo_color.darkened(0.22)
				dm.emission_enabled = true
				dm.emission = Color(0.95, 0.30, 0.04)
				dm.emission_energy_multiplier = 0.38
		for sf in _scorch_flares:
			var sn: Node3D = sf["node"] as Node3D
			sn.visible = true
		for p in _smoke_puffs:
			(p["node"] as MeshInstance3D).visible = true

	func _disable_solid_collider() -> void:
		if _solid_shape != null and is_instance_valid(_solid_shape):
			_solid_shape.disabled = true
		if _solid_body != null and is_instance_valid(_solid_body):
			_solid_body.collision_layer = 0
			_solid_body.collision_mask = 0
			_solid_body.queue_free()
		_solid_body = null
		_solid_shape = null

	func _begin_collapse(by_player: bool) -> void:
		if state >= STATE_COLLAPSING:
			return
		alive = false
		hp = 0.0
		state = STATE_COLLAPSING
		collapse_t = 0.0
		_next_fireball_stage = 0
		# Immediately clear the intact layer-2 SolidCollider so players can dive straight through the gap!
		_disable_solid_collider()
		for p in _smoke_puffs:
			(p["node"] as MeshInstance3D).visible = true
		if _director != null:
			_director._on_building_collapse_started(self, by_player)

	func step_building(dt: float) -> void:
		if state == STATE_INTACT:
			return

		_smoke_age += dt

		if state == STATE_DAMAGED:
			# Stage 1 Heavy Damage: pulsing molten scorch glow + rising dark smoke + falling structural sparks
			var dmg_frac: float = clampf(1.0 - (hp / maxf(1.0, max_hp)), 0.4, 1.0)
			var pulse: float = 0.78 + 0.22 * sin(_smoke_age * 7.4 + float(building_idx))
			for sf in _scorch_flares:
				if (sf["node"] as Node3D).visible:
					(sf["mat"] as ShaderMaterial).set_shader_parameter("fade", pulse * (0.72 + 0.28 * dmg_frac))
			_update_smoke_puffs(
				Vector3(_last_hit_local.x, _last_hit_local.y - center_y_off, _last_hit_local.z),
				half_w * 1.45,
				half_w * 3.1,
				0.54,
				0.72,
				tower_height * 0.42
			)
			_spark_cd -= dt
			if _spark_cd <= 0.0 and _director != null:
				_spark_cd = _director._rng.randf_range(0.28, 0.62)
				var sp_w: Vector3 = global_transform * Vector3(_last_hit_local.x, _last_hit_local.y - center_y_off, _last_hit_local.z)
				_director._spawn_damage_sparks(sp_w, half_w * 0.55)
			return

		if state == STATE_COLLAPSING:
			collapse_t += dt
			var u: float = clampf(collapse_t / maxf(0.5, collapse_dur), 0.0, 1.0)

			# Cascading floor-by-floor internal fireballs & secondary debris bursts across collapse timeline!
			var burst_times: Array[float] = [0.05, 0.22, 0.40, 0.58, 0.74, 0.88]
			while _next_fireball_stage < burst_times.size() and u >= burst_times[_next_fireball_stage]:
				if _director != null:
					_director._spawn_collapse_stage_fireball(self, _next_fireball_stage, u)
				_next_fireball_stage += 1

			# Phase 2a (0.0..0.14): violent seismic tremor before structural buckle
			# Phase 2b (0.14..1.0): accelerating topple tilt (18..38 deg) + pancaking sink into street
			var shake_amp: float = lerpf(2.8, 0.45, u) * (1.0 - smoothstep(0.82, 1.0, u))
			var tremor := Vector3(
				sin(collapse_t * 48.0 + float(building_idx)) * shake_amp,
				cos(collapse_t * 36.0) * shake_amp * 0.35,
				cos(collapse_t * 44.0 + float(building_idx) * 1.7) * shake_amp
			)

			var fall_u: float = clampf((u - 0.10) / 0.90, 0.0, 1.0)
			var tilt_ease: float = pow(fall_u, 1.48)
			var sink_ease: float = pow(fall_u, 2.05)
			var cur_angle: float = topple_angle_rad * tilt_ease
			var sink_y: float = -tower_height * 0.94 * sink_ease

			if _tower_pivot != null:
				_tower_pivot.position = Vector3(0.0, -center_y_off + sink_y, 0.0) + tremor
				_tower_pivot.basis = Basis(topple_axis, cur_angle)
				# Subtle pancaking squash on bottom 25% of collapse
				var squash_y: float = lerpf(1.0, 0.72, clampf((u - 0.55) / 0.45, 0.0, 1.0))
				_tower_pivot.scale = Vector3(1.0, squash_y, 1.0)

			# Reveal smoldering sculpted rubble crater rising out of the dust cloud as tower pancakes!
			if u >= 0.42 and _rubble_holder != null:
				_rubble_holder.visible = true
				var rev_u: float = clampf((u - 0.42) / 0.38, 0.0, 1.0)
				var rev_s: float = rev_u * rev_u * (3.0 - 2.0 * rev_u)
				_rubble_holder.position = Vector3(0.0, -center_y_off + lerpf(-9.0, 0.0, rev_s), 0.0)

			# Thick roaring ash-fireball dust curtain enveloping the collapse base!
			_update_smoke_puffs(
				Vector3(0.0, -center_y_off + 12.0, 0.0),
				half_w * 2.4,
				half_w * 4.8,
				lerpf(0.95, 0.48, u),
				0.92,
				tower_height * 0.65
			)

			if u >= 1.0:
				state = STATE_RUBBLE
				if _tower_pivot != null:
					_tower_pivot.visible = false
				if _rubble_holder != null:
					_rubble_holder.visible = true
					_rubble_holder.position = Vector3(0.0, -center_y_off, 0.0)
				if _director != null:
					_director._on_building_collapse_finished(self)
			return

		if state == STATE_RUBBLE:
			# Stage 3 Smoldering Crater: persistent curling volcanic ash & ember smoke rising from ruin pit!
			_update_smoke_puffs(
				Vector3(0.0, -center_y_off + 8.0, 0.0),
				half_w * 1.55,
				half_w * 3.0,
				0.42,
				0.66,
				tower_height * 0.48
			)

	func _update_smoke_puffs(
		origin_l: Vector3,
		sz_start: float,
		sz_end: float,
		heat_base: float,
		op_max: float,
		rise_h: float
	) -> void:
		for p in _smoke_puffs:
			var pnode: MeshInstance3D = p["node"] as MeshInstance3D
			var pmat: ShaderMaterial = p["mat"] as ShaderMaterial
			var cycle_t: float = fposmod(_smoke_age * 0.19 + float(p["phase"]), 1.0)
			var ang: float = float(p["drift_ang"]) + cycle_t * 1.1
			var sway: float = lerpf(2.5, 16.0, cycle_t)
			pnode.position = origin_l + Vector3(cos(ang) * sway, cycle_t * rise_h, sin(ang) * sway)
			var sz: float = lerpf(sz_start, sz_end, pow(cycle_t, 0.65))
			pnode.scale = Vector3(sz * 1.18, sz, 1.0)
			var env: float = smoothstep(0.0, 0.14, cycle_t) * (1.0 - smoothstep(0.68, 1.0, cycle_t))
			pmat.set_shader_parameter("age", cycle_t * 6.0)
			pmat.set_shader_parameter("heat", heat_base * (1.0 - cycle_t * 0.68))
			pmat.set_shader_parameter("opacity", env * op_max)
			pmat.set_shader_parameter("rot_angle", float(p["drift_ang"]) + cycle_t * 0.85)


# ---------------------------------------------------------------------------
# MandaloreBombardment State & Pools
# ---------------------------------------------------------------------------
var _battle_scene: Node = null
var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _crash_fx: StarshipCrashFX = null
var _enemy_units: Array = []
var _radar_contacts: Array = []
var _is_mobile: bool = false
var _rng: RandomNumberGenerator = RandomNumberGenerator.new()

var _isd_root: Node3D = null
var _bolt_root: Node3D = null
var _flash_root: Node3D = null
var _bomb_root: Node3D = null
var _explosion_root: Node3D = null
var _mist_root: Node3D = null
var _destructible_root: Node3D = null
var _debris_root: Node3D = null
var _collapse_fx_root: Node3D = null

var _billow_shader: Shader = null
var _shock_shader: Shader = null
var _orbital_bolt_shader: Shader = null
var _soft_glow_shader: Shader = null
var _bomb_core_shader: Shader = null
var _bomb_trail_shader: Shader = null

var _shared_quad_mesh: QuadMesh = null
var _shared_plane_mesh: PlaneMesh = null
var _shared_bolt_outer_mesh: CapsuleMesh = null
var _shared_bolt_core_mesh: CapsuleMesh = null
var _shared_bomb_sphere_mesh: SphereMesh = null
var _shared_bomb_trail_mesh: CylinderMesh = null
var _shared_slab_mesh: ArrayMesh = null
var _shared_girder_mesh: ArrayMesh = null
var _shared_slab_mat: StandardMaterial3D = null
var _shared_girder_mat: StandardMaterial3D = null

var _tower_scene: PackedScene = null
var _rubble_scene: PackedScene = null

var _orbital_isds: Array[Dictionary] = []
var _orbital_bolts: Array[Dictionary] = []
var _orbital_flashes: Array[Dictionary] = []
var _orbital_salvo_queue: Array[Dictionary] = []
var _orbital_fire_cd: float = 0.65
var _orbital_shot_count: int = 0
var _orbital_impact_count: int = 0
var _orbital_rr_idx: int = 0
var _bolt_sfx_cd: float = 0.0

var _routes: Array[Dictionary] = []
var _bomber_entries: Array[Dictionary] = []
var _bomber_units: Array = []

var _destructible_buildings: Array[DestructibleSundariBuilding] = []
var _debris_pool: Array[Dictionary] = []
var _collapse_shock_pool: Array[Dictionary] = []
var _collapse_light_pool: Array[Dictionary] = []

var _bomb_pool: Array[Dictionary] = []
var _explosion_pool: Array[Dictionary] = []

var _sim_t: float = 0.0
var _boom_sfx_cd: float = 0.0
var _collapse_sfx_cd: float = 0.0
var _is_setup: bool = false
var _distant_uniform_cache: Dictionary = {}
var _distant_uniform_cached_shader: Shader = null


# ---------------------------------------------------------------------------
# Safe Autoload Helpers (ZERO bare autoload globals when loaded standalone!)
# ---------------------------------------------------------------------------
func _get_autoload(aname: String) -> Node:
	var tree: SceneTree = get_tree()
	if tree == null or tree.root == null:
		return null
	return tree.root.get_node_or_null(aname)


func _play_sfx_3d_safe(world_pos: Vector3, sfx_name: String, vol_db: float, max_dist: float) -> void:
	if DisplayServer.get_name() == "headless":
		return
	var fa: Node = _get_autoload("FlightAudio")
	if fa != null and fa.has_method("play_sfx_3d"):
		fa.call("play_sfx_3d", world_pos, sfx_name, vol_db, max_dist)


func _disable_shadow_safe(node: Node) -> void:
	var cfx: Node = _get_autoload("CinemaFX")
	if cfx != null and cfx.has_method("_disable_shadow_recursive"):
		cfx.call("_disable_shadow_recursive", node)
		return
	if node is GeometryInstance3D:
		(node as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for ch in node.get_children():
		_disable_shadow_safe(ch)


func setup(
	battle_scene: Node,
	surface_root: Node3D,
	vfx: SpaceVFX,
	crash_fx: StarshipCrashFX,
	enemy_units: Array,
	radar_contacts: Array,
	is_mobile: bool
) -> void:
	_clear_existing()
	_battle_scene = battle_scene
	_surface_root = surface_root
	_vfx = vfx
	_crash_fx = crash_fx
	_enemy_units = enemy_units
	_radar_contacts = radar_contacts
	_is_mobile = is_mobile
	_rng.seed = 420256
	_sim_t = 0.0
	_boom_sfx_cd = 0.0
	_bolt_sfx_cd = 0.0
	_collapse_sfx_cd = 0.0
	_orbital_shot_count = 0
	_orbital_impact_count = 0
	_orbital_rr_idx = 0
	_orbital_fire_cd = _rng.randf_range(0.55, 0.95)

	name = "MandaloreBombardment"
	position = Vector3.ZERO
	rotation = Vector3.ZERO
	scale = Vector3.ONE

	_init_shared_resources()

	# Use CollisionBaker non-solid token prefixes so VFX/skybox/debris hierarchies are never static-baked.
	_isd_root = Node3D.new()
	_isd_root.name = "SkyboxOrbitalISDs"
	add_child(_isd_root)

	_bolt_root = Node3D.new()
	_bolt_root.name = "OrbitalTurbolaserBoltPool"
	add_child(_bolt_root)

	_flash_root = Node3D.new()
	_flash_root.name = "OrbitalFlareFlashPool"
	add_child(_flash_root)

	_bomb_root = Node3D.new()
	_bomb_root.name = "FallingBombBoltPool"
	add_child(_bomb_root)

	_explosion_root = Node3D.new()
	_explosion_root.name = "MushroomExplosionPool"
	add_child(_explosion_root)

	_mist_root = Node3D.new()
	_mist_root.name = "AshMistSheets"
	add_child(_mist_root)

	_destructible_root = Node3D.new()
	_destructible_root.name = "DestructibleSundariCity"
	add_child(_destructible_root)

	_debris_root = Node3D.new()
	_debris_root.name = "CollapseDebrisPool"
	add_child(_debris_root)

	_collapse_fx_root = Node3D.new()
	_collapse_fx_root.name = "CollapseExplosionFxPool"
	add_child(_collapse_fx_root)

	_build_orbital_isds()
	_build_orbital_bolt_pool()
	_build_destructible_sundari_city()
	_build_collapse_fx_pools()
	_build_flight_corridors()
	_build_bomber_squadrons()
	_build_bomb_pool()
	_build_explosion_pool()
	_build_ash_mist_sheets()
	_prewarm_apocalypse()

	_is_setup = true


func _clear_existing() -> void:
	for entry in _bomber_entries:
		var b: AiSquadronShip = entry.get("unit", null) as AiSquadronShip
		if b != null and is_instance_valid(b):
			b.queue_free()
	_bomber_entries.clear()
	_bomber_units.clear()
	_destructible_buildings.clear()
	_debris_pool.clear()
	_collapse_shock_pool.clear()
	_collapse_light_pool.clear()
	_orbital_isds.clear()
	_orbital_bolts.clear()
	_orbital_flashes.clear()
	_orbital_salvo_queue.clear()
	_bomb_pool.clear()
	_explosion_pool.clear()
	_routes.clear()
	for ch in get_children():
		ch.queue_free()
	_isd_root = null
	_bolt_root = null
	_flash_root = null
	_bomb_root = null
	_explosion_root = null
	_mist_root = null
	_destructible_root = null
	_debris_root = null
	_collapse_fx_root = null
	_is_setup = false


func _init_shared_resources() -> void:
	if _billow_shader == null:
		_billow_shader = Shader.new()
		_billow_shader.code = BILLOW_MUSHROOM_SHADER
	if _shock_shader == null:
		_shock_shader = Shader.new()
		_shock_shader.code = SHOCKWAVE_RING_SHADER
	if _orbital_bolt_shader == null:
		_orbital_bolt_shader = Shader.new()
		_orbital_bolt_shader.code = ORBITAL_BOLT_SHADER
	if _soft_glow_shader == null:
		_soft_glow_shader = Shader.new()
		_soft_glow_shader.code = SOFT_GLOW_BILLBOARD_SHADER
	if _bomb_core_shader == null:
		_bomb_core_shader = Shader.new()
		_bomb_core_shader.code = BOMB_CORE_SHADER
	if _bomb_trail_shader == null:
		_bomb_trail_shader = Shader.new()
		_bomb_trail_shader.code = BOMB_TRAIL_SHADER

	if _shared_quad_mesh == null:
		_shared_quad_mesh = QuadMesh.new()
		_shared_quad_mesh.size = Vector2(1.0, 1.0)
	if _shared_plane_mesh == null:
		_shared_plane_mesh = PlaneMesh.new()
		_shared_plane_mesh.size = Vector2(2.0, 2.0)
	if _shared_bolt_outer_mesh == null:
		_shared_bolt_outer_mesh = CapsuleMesh.new()
		_shared_bolt_outer_mesh.radius = 1.0
		_shared_bolt_outer_mesh.height = 14.0
		_shared_bolt_outer_mesh.radial_segments = 24
		_shared_bolt_outer_mesh.rings = 8
	if _shared_bolt_core_mesh == null:
		_shared_bolt_core_mesh = CapsuleMesh.new()
		_shared_bolt_core_mesh.radius = 0.44
		_shared_bolt_core_mesh.height = 13.4
		_shared_bolt_core_mesh.radial_segments = 24
		_shared_bolt_core_mesh.rings = 6
	if _shared_bomb_sphere_mesh == null:
		_shared_bomb_sphere_mesh = SphereMesh.new()
		_shared_bomb_sphere_mesh.radius = 2.6
		_shared_bomb_sphere_mesh.height = 5.2
		_shared_bomb_sphere_mesh.radial_segments = 24
		_shared_bomb_sphere_mesh.rings = 12
	if _shared_bomb_trail_mesh == null:
		_shared_bomb_trail_mesh = CylinderMesh.new()
		_shared_bomb_trail_mesh.top_radius = 1.85
		_shared_bomb_trail_mesh.bottom_radius = 0.22
		_shared_bomb_trail_mesh.height = 32.0
		_shared_bomb_trail_mesh.radial_segments = 24
		_shared_bomb_trail_mesh.cap_top = false
		_shared_bomb_trail_mesh.cap_bottom = false

	if _shared_slab_mesh == null:
		_shared_slab_mesh = _build_beveled_debris_slab_mesh()
	if _shared_girder_mesh == null:
		_shared_girder_mesh = _build_steel_girder_mesh()
	if _shared_slab_mat == null:
		_shared_slab_mat = StandardMaterial3D.new()
		_shared_slab_mat.albedo_color = Color(0.24, 0.25, 0.28)
		_shared_slab_mat.roughness = 0.78
		_shared_slab_mat.metallic = 0.34
		_shared_slab_mat.emission_enabled = true
		_shared_slab_mat.emission = Color(1.0, 0.34, 0.04)
		_shared_slab_mat.emission_energy_multiplier = 0.22
	if _shared_girder_mat == null:
		_shared_girder_mat = StandardMaterial3D.new()
		_shared_girder_mat.albedo_color = Color(0.14, 0.15, 0.18)
		_shared_girder_mat.roughness = 0.46
		_shared_girder_mat.metallic = 0.84
		_shared_girder_mat.emission_enabled = true
		_shared_girder_mat.emission = Color(1.0, 0.38, 0.06)
		_shared_girder_mat.emission_energy_multiplier = 0.18

	if _tower_scene == null and ResourceLoader.exists(TOWER_GLB_PATH):
		_tower_scene = ResourceLoader.load(TOWER_GLB_PATH) as PackedScene
	if _rubble_scene == null and ResourceLoader.exists(RUBBLE_GLB_PATH):
		_rubble_scene = ResourceLoader.load(RUBBLE_GLB_PATH) as PackedScene


func _build_beveled_debris_slab_mesh() -> ArrayMesh:
	# Multi-faceted chamfered fractured duracrete/armor wall chunk (NO plain cubes!)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var bot: Array[Vector3] = [
		Vector3(-2.4, -0.75, -1.6),
		Vector3( 1.9, -0.70, -1.8),
		Vector3( 2.6, -0.65, -0.4),
		Vector3( 2.1, -0.78,  1.5),
		Vector3(-1.3, -0.72,  1.9),
		Vector3(-2.7, -0.68,  0.5),
	]
	var top: Array[Vector3] = [
		Vector3(-1.9,  0.72, -1.2),
		Vector3( 1.4,  0.82, -1.4),
		Vector3( 2.1,  0.64, -0.2),
		Vector3( 1.6,  0.70,  1.1),
		Vector3(-1.0,  0.86,  1.4),
		Vector3(-2.1,  0.66,  0.3),
	]
	var n: int = bot.size()
	for i in range(n):
		var ni: int = (i + 1) % n
		st.add_vertex(bot[i]); st.add_vertex(bot[ni]); st.add_vertex(top[ni])
		st.add_vertex(bot[i]); st.add_vertex(top[ni]); st.add_vertex(top[i])
	for i in range(1, n - 1):
		st.add_vertex(top[0]); st.add_vertex(top[i]); st.add_vertex(top[i + 1])
		st.add_vertex(bot[0]); st.add_vertex(bot[i + 1]); st.add_vertex(bot[i])
	st.generate_normals()
	return st.commit()


func _build_steel_girder_mesh() -> ArrayMesh:
	# Flanged H-profile Mandalorian durasteel structural girder segment
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var prof: Array[Vector2] = [
		Vector2(-0.55, -0.75), Vector2( 0.55, -0.75), Vector2( 0.55, -0.46), Vector2( 0.20, -0.38),
		Vector2( 0.20,  0.38), Vector2( 0.55,  0.46), Vector2( 0.55,  0.75), Vector2(-0.55,  0.75),
		Vector2(-0.55,  0.46), Vector2(-0.20,  0.38), Vector2(-0.20, -0.38), Vector2(-0.55, -0.46),
	]
	var half_l: float = 5.4
	var np: int = prof.size()
	for i in range(np):
		var ni: int = (i + 1) % np
		var a0 := Vector3(prof[i].x, prof[i].y, -half_l)
		var b0 := Vector3(prof[ni].x, prof[ni].y, -half_l)
		var b1 := Vector3(prof[ni].x * 0.86, prof[ni].y * 0.86, half_l)
		var a1 := Vector3(prof[i].x * 0.86, prof[i].y * 0.86, half_l)
		st.add_vertex(a0); st.add_vertex(b0); st.add_vertex(b1)
		st.add_vertex(a0); st.add_vertex(b1); st.add_vertex(a1)
	var c0 := Vector3(0.0, 0.0, -half_l)
	var c1 := Vector3(0.0, 0.0, half_l)
	for i in range(np):
		var ni: int = (i + 1) % np
		st.add_vertex(c0); st.add_vertex(Vector3(prof[ni].x, prof[ni].y, -half_l)); st.add_vertex(Vector3(prof[i].x, prof[i].y, -half_l))
		st.add_vertex(c1); st.add_vertex(Vector3(prof[i].x * 0.86, prof[i].y * 0.86, half_l)); st.add_vertex(Vector3(prof[ni].x * 0.86, prof[ni].y * 0.86, half_l))
	st.generate_normals()
	return st.commit()


func _set_distant_param_safe(mat: ShaderMaterial, param_name: String, val: Variant) -> void:
	if mat == null or mat.shader == null:
		return
	if _distant_uniform_cached_shader != mat.shader:
		_distant_uniform_cached_shader = mat.shader
		_distant_uniform_cache.clear()
		var ulist: Array = mat.shader.get_shader_uniform_list()
		for u in ulist:
			if u is Dictionary:
				var uname: String = str((u as Dictionary).get("name", ""))
				if not uname.is_empty():
					_distant_uniform_cache[uname] = true
	if _distant_uniform_cache.has(param_name):
		mat.set_shader_parameter(param_name, val)


func _tint_orbital_isd(node: Node, hull_tint: Color) -> void:
	var cfx: Node = _get_autoload("CinemaFX")
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				var mlow: String = mat.resource_name.to_lower() if mat != null else ""
				var is_pure_emissive: bool = false
				var src_std: StandardMaterial3D = null
				if mat is StandardMaterial3D:
					var orig := mat as StandardMaterial3D
					is_pure_emissive = (
						orig.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED
						or (("glow" in mlow) or ("engine" in mlow))
					) and orig.albedo_texture == null
					src_std = orig.duplicate() as StandardMaterial3D
				else:
					src_std = StandardMaterial3D.new()
					src_std.albedo_color = hull_tint
					src_std.roughness = 0.92
					src_std.metallic = 0.14
				if is_pure_emissive:
					var em := StandardMaterial3D.new()
					em.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
					em.albedo_color = Color(0.46, 0.72, 0.88)
					em.emission_enabled = true
					em.emission = Color(0.28, 0.62, 0.84)
					em.emission_energy_multiplier = 1.15
					mi.set_surface_override_material(s, em)
				else:
					src_std.albedo_color = Color(
						src_std.albedo_color.r * hull_tint.r,
						src_std.albedo_color.g * hull_tint.g,
						src_std.albedo_color.b * hull_tint.b,
						src_std.albedo_color.a
					)
					if cfx != null and cfx.has_method("make_distant_atmo_ship_material"):
						var atmo_mat: ShaderMaterial = cfx.call(
							"make_distant_atmo_ship_material",
							src_std, Color(0.24, 0.16, 0.14), 0.56, 0.58, 0.54
						) as ShaderMaterial
						if atmo_mat != null:
							_set_distant_param_safe(atmo_mat, "under_bounce_col", Color(1.0, 0.42, 0.12))
							_set_distant_param_safe(atmo_mat, "under_bounce_e", 1.15)
							_set_distant_param_safe(atmo_mat, "win_col", Color(1.0, 0.88, 0.65))
							_set_distant_param_safe(atmo_mat, "win_strength", 0.85)
							mi.set_surface_override_material(s, atmo_mat)
						else:
							mi.set_surface_override_material(s, src_std)
					else:
						mi.set_surface_override_material(s, src_std)
	for ch in node.get_children():
		_tint_orbital_isd(ch, hull_tint)


func _tint_bomber_hull(node: Node, hull_tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					var mlow := sm.resource_name.to_lower()
					if sm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED or sm.emission_enabled or ("glow" in mlow) or ("engine" in mlow) or ("glass" in mlow) or ("canopy" in mlow):
						continue
					sm.albedo_color = Color(
						sm.albedo_color.r * hull_tint.r,
						sm.albedo_color.g * hull_tint.g,
						sm.albedo_color.b * hull_tint.b,
						sm.albedo_color.a
					)
					sm.roughness = clampf(sm.roughness, 0.46, 0.72)
					sm.metallic = maxf(sm.metallic, 0.44)
					mi.set_surface_override_material(s, sm)
	for ch in node.get_children():
		_tint_bomber_hull(ch, hull_tint)


func _make_glow_billboard(parent: Node3D, node_name: String, local_pos: Vector3, sz: Vector2, core_col: Color, halo_col: Color, intensity: float, spike_gain: float = 0.45) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _soft_glow_shader
	mat.set_shader_parameter("core_col", core_col)
	mat.set_shader_parameter("halo_col", halo_col)
	mat.set_shader_parameter("intensity", intensity)
	mat.set_shader_parameter("fade", 1.0)
	mat.set_shader_parameter("spike_gain", spike_gain)
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = _shared_quad_mesh
	mi.scale = Vector3(sz.x, sz.y, 1.0)
	mi.position = local_pos
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)
	return {"node": mi, "mat": mat}


func _sample_sundari_deck_y(wx: float, wz: float) -> float:
	# Matches MandoSundariDome concentric plateau terrace elevation (centered at 0, -132, -1850; S ~ 1766m)
	var dx: float = wx - SUNDARI_CENTER.x
	var dz: float = wz - SUNDARI_CENTER.z
	var r_norm: float = sqrt(dx * dx + dz * dz) / 1766.0
	if r_norm > 0.90:
		return GROUND_Y
	var terrace: float = 0.030
	if r_norm < 0.14:
		terrace = -0.004
	elif r_norm < 0.28:
		terrace = 0.004
	elif r_norm < 0.48:
		terrace = 0.011
	elif r_norm < 0.68:
		terrace = 0.020
	var raw_z: float = maxf(0.004, 0.018 + terrace)
	# Dome raw z=0 maps to ~ -130.2m; embed foundation cleanly by 3.5m so skirt seals completely!
	return -130.2 + raw_z * 1766.0 - 3.5


# ---------------------------------------------------------------------------
# 1. TRUE DESTRUCTIBLE SUNDARI CITY ENVIRONMENT (20 Desktop / 12 Mobile Towers)
# ---------------------------------------------------------------------------
func _build_destructible_sundari_city() -> void:
	# Curated hero Sundari skyscraper placements seated along Sundari's wide avenues,
	# central devastated plaza rim, front breach canyon, and mid-city skyline corridors
	# (100% clear of player spawn at (0, 95, 420) and wingmen!).
	# Format: [name, wx, wz, height_m, width_scale, rot_deg, tint_idx, topple_dir_deg, topple_tilt_deg]
	var specs: Array = [
		# 0..5: Prime Hero Foreground & Central Plaza Spires (directly underneath circling TIE Bomber rings!)
		["Sundari Citadel Spire",       95.0, -1620.0, 162.0, 1.18,  22.0, 0,  118.0, 28.0],
		["West Plaza Command Tower",  -125.0, -1680.0, 148.0, 1.12, -34.0, 1,  -62.0, 31.0],
		["Grand Royal Civic Spire",     18.0, -1840.0, 175.0, 1.24,  12.0, 2,   48.0, 26.0],
		["Breach East Sentinel",       245.0, -1480.0, 136.0, 1.05,  54.0, 0,  155.0, 33.0],
		["South Avenue West Bastion", -185.0, -1380.0, 142.0, 1.08, -18.0, 1,  -28.0, 27.0],
		["Breach Canyon Vanguard",     395.0, -1240.0, 128.0, 1.02,  36.0, 2,  132.0, 30.0],
		# 6..11: Inner Ring Avenue & Approach Skyline Towers (active on BOTH desktop & mobile!)
		["South Gateway Tower",       -265.0, -1160.0, 118.0, 0.96, -42.0, 0,  -75.0, 29.0],
		["East Ring Citadel",          555.0, -1690.0, 152.0, 1.14,  78.0, 1,  195.0, 25.0],
		["West Ring Spire",           -540.0, -1740.0, 146.0, 1.10, -68.0, 2,   18.0, 32.0],
		["North-East Plaza Spire",     175.0, -2065.0, 165.0, 1.16,  15.0, 0,   84.0, 24.0],
		["North-West Plaza Tower",    -225.0, -2135.0, 138.0, 1.04, -52.0, 1, -110.0, 34.0],
		["Front Plaza Fore-Spire",      48.0, -1285.0, 112.0, 0.94,  28.0, 2,   62.0, 29.0],
		# 12..19: Extended Desktop Mid-City & Breach Flank Skyscrapers (20 total on desktop!)
		["East Breach Flank Tower",    620.0, -1130.0, 104.0, 0.92,  44.0, 0,  140.0, 31.0],
		["West Approach Bastion",     -385.0,  -960.0,  96.0, 0.90, -26.0, 1,  -48.0, 26.0],
		["East Approach Watchtower",   335.0,  -990.0,  88.0, 0.88,  64.0, 2,  165.0, 35.0],
		["Outer East Garrison Spire",  720.0, -1950.0, 156.0, 1.15,  92.0, 0,  210.0, 27.0],
		["Outer West Foundry Tower",  -675.0, -2030.0, 134.0, 1.05, -84.0, 1,   35.0, 30.0],
		["North Citadel High-Rise",    355.0, -2365.0, 144.0, 1.08,  18.0, 2,  104.0, 28.0],
		["North-West Armory Spire",   -340.0, -2410.0, 122.0, 0.98, -38.0, 0, -142.0, 32.0],
		["Perimeter Outpost Spire",    -72.0,  -890.0,  74.0, 0.84,  10.0, 1,   72.0, 36.0],
	]

	var tints: Array[Color] = [
		Color(0.96, 1.00, 1.06),  # Classic cool Sundari slate-beskar
		Color(0.84, 0.86, 0.90),  # Charred obsidian gunmetal
		Color(1.04, 0.96, 0.92),  # Warm ember-kissed Mandalorian iron
	]

	var count: int = 12 if _is_mobile else specs.size()
	for i in range(count):
		var sp: Array = specs[i]
		var wx: float = float(sp[1])
		var wz: float = float(sp[2])
		var wy: float = _sample_sundari_deck_y(wx, wz)
		var b := DestructibleSundariBuilding.new()
		b.init_building(
			self,
			i,
			str(sp[0]),
			Vector3(wx, wy, wz),
			float(sp[3]),
			float(sp[4]),
			float(sp[5]),
			tints[int(sp[6]) % tints.size()],
			_tower_scene,
			_rubble_scene,
			float(sp[7]),
			float(sp[8])
		)
		_destructible_root.add_child(b)
		_destructible_buildings.append(b)
		if _vfx != null and is_instance_valid(_vfx) and _vfx.has_method("register_target"):
			_vfx.register_target(b)


func _build_collapse_fx_pools() -> void:
	# 1. Pre-allocated physics debris pool (beveled concrete slabs & dark steel girders!)
	var deb_cnt: int = 24 if _is_mobile else 48
	for i in range(deb_cnt):
		var is_girder: bool = (i % 3 == 0)
		var mi := MeshInstance3D.new()
		mi.name = "CollapseDebrisChunk_%02d" % i
		mi.mesh = _shared_girder_mesh if is_girder else _shared_slab_mesh
		mi.material_override = _shared_girder_mat if is_girder else _shared_slab_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		_debris_root.add_child(mi)
		_debris_pool.append({
			"node": mi,
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.ZERO,
			"rot": Vector3.ZERO,
			"ang_vel": Vector3.ZERO,
			"age": 0.0,
			"life": 4.5,
			"base_scale": Vector3.ONE,
			"floor_y": GROUND_Y,
		})

	# 2. Pre-allocated pyroclastic ground ash-dust shockwave rings for building collapses
	var mob_flag: float = 1.0 if _is_mobile else 0.0
	var ring_cnt: int = 3 if _is_mobile else 5
	for ri in range(ring_cnt):
		var rmat := ShaderMaterial.new()
		rmat.shader = _shock_shader
		rmat.set_shader_parameter("progress", 0.0)
		rmat.set_shader_parameter("seed", float(ri) * 7.31 + 2.4)
		rmat.set_shader_parameter("mobile_mode", mob_flag)

		var rmi := MeshInstance3D.new()
		rmi.name = "CollapseDustShockwave_%d" % ri
		rmi.mesh = _shared_plane_mesh
		rmi.material_override = rmat
		rmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		rmi.visible = false
		_collapse_fx_root.add_child(rmi)
		_collapse_shock_pool.append({
			"node": rmi,
			"mat": rmat,
			"active": false,
			"age": 0.0,
			"dur": 4.4,
			"r0": 18.0,
			"r1": 152.0,
		})

	# 3. Pre-allocated transient bright orange OmniLight3Ds illuminating nearby skyscrapers on collapse
	var lt_cnt: int = 2 if _is_mobile else 4
	for li in range(lt_cnt):
		var omni := OmniLight3D.new()
		omni.name = "CollapseFireballLight_%d" % li
		omni.light_color = Color(1.0, 0.48, 0.14)
		omni.light_energy = 0.0
		omni.omni_range = 440.0
		omni.light_volumetric_fog_energy = 0.0
		omni.shadow_enabled = false
		_collapse_fx_root.add_child(omni)
		_collapse_light_pool.append({
			"light": omni,
			"active": false,
			"age": 0.0,
			"dur": 3.8,
			"peak_energy": 96.0,
		})


func _spawn_debris_burst(origin_w: Vector3, count: int, spread_r: float, spd_min: float, spd_max: float, floor_y: float) -> void:
	if _debris_pool.is_empty():
		return
	var spawned: int = 0
	for _k in range(count):
		var chosen: Dictionary = {}
		var oldest_age: float = -1.0
		for d in _debris_pool:
			if not bool(d["active"]):
				chosen = d
				break
			if float(d["age"]) > oldest_age:
				oldest_age = float(d["age"])
				chosen = d
		if chosen.is_empty():
			break
		var ang: float = _rng.randf_range(0.0, TAU)
		var rad: float = _rng.randf_range(0.25, 1.0) * spread_r
		var pos_s: Vector3 = origin_w + Vector3(cos(ang) * rad, _rng.randf_range(-10.0, 14.0), sin(ang) * rad)
		var h_spd: float = _rng.randf_range(spd_min, spd_max)
		var vel_s := Vector3(cos(ang) * h_spd, _rng.randf_range(14.0, 46.0), sin(ang) * h_spd)
		var sc_u: float = _rng.randf_range(1.05, 2.25)
		var b_sc := Vector3(sc_u, sc_u * _rng.randf_range(0.8, 1.25), sc_u * _rng.randf_range(0.9, 1.45))

		chosen["active"] = true
		chosen["pos"] = pos_s
		chosen["vel"] = vel_s
		chosen["rot"] = Vector3(_rng.randf_range(0.0, TAU), _rng.randf_range(0.0, TAU), _rng.randf_range(0.0, TAU))
		chosen["ang_vel"] = Vector3(_rng.randf_range(-5.8, 5.8), _rng.randf_range(-5.8, 5.8), _rng.randf_range(-5.8, 5.8))
		chosen["age"] = 0.0
		chosen["life"] = _rng.randf_range(4.2, 5.8)
		chosen["base_scale"] = b_sc
		chosen["floor_y"] = floor_y

		var dn: Node3D = chosen["node"] as Node3D
		dn.position = pos_s
		dn.rotation = chosen["rot"] as Vector3
		dn.scale = b_sc
		dn.visible = true
		spawned += 1
		if spawned >= count:
			break


func _spawn_collapse_shockwave(base_w: Vector3, r_end: float = 152.0) -> void:
	if _collapse_shock_pool.is_empty():
		return
	var chosen: Dictionary = _collapse_shock_pool[0]
	var oldest: float = -1.0
	for sr in _collapse_shock_pool:
		if not bool(sr["active"]):
			chosen = sr
			break
		if float(sr["age"]) > oldest:
			oldest = float(sr["age"])
			chosen = sr
	chosen["active"] = true
	chosen["age"] = 0.0
	chosen["dur"] = 4.4
	chosen["r0"] = 20.0
	chosen["r1"] = r_end
	var rn: MeshInstance3D = chosen["node"] as MeshInstance3D
	rn.position = Vector3(base_w.x, base_w.y + 4.5, base_w.z)
	rn.scale = Vector3(20.0, 1.0, 20.0)
	rn.visible = true
	(chosen["mat"] as ShaderMaterial).set_shader_parameter("progress", 0.0)


func _spawn_collapse_light(pos_w: Vector3, peak_energy: float = 98.0, dur: float = 3.8) -> void:
	if _collapse_light_pool.is_empty():
		return
	var chosen: Dictionary = _collapse_light_pool[0]
	var oldest: float = -1.0
	for lt in _collapse_light_pool:
		if not bool(lt["active"]):
			chosen = lt
			break
		if float(lt["age"]) > oldest:
			oldest = float(lt["age"])
			chosen = lt
	chosen["active"] = true
	chosen["age"] = 0.0
	chosen["dur"] = dur
	chosen["peak_energy"] = peak_energy
	var omni: OmniLight3D = chosen["light"] as OmniLight3D
	omni.position = pos_w
	omni.light_energy = peak_energy


func _spawn_damage_sparks(world_pos: Vector3, radius_m: float) -> void:
	_spawn_orbital_flash(
		world_pos + Vector3(_rng.randf_range(-radius_m, radius_m), _rng.randf_range(-6.0, 6.0), _rng.randf_range(-radius_m, radius_m)),
		12.0,
		26.0,
		0.30,
		Color(1.0, 0.96, 0.78),
		Color(1.0, 0.44, 0.08),
		5.2
	)
	_spawn_debris_burst(world_pos, 1 if _is_mobile else 2, radius_m * 0.5, 8.0, 22.0, GROUND_Y)


func _on_building_damaged_vfx(b: DestructibleSundariBuilding, hit_pos: Vector3, dmg: float, by_player: bool) -> void:
	var blast_sz: float = clampf(18.0 + dmg * 0.42, 20.0, 62.0)
	_spawn_orbital_flash(
		hit_pos,
		blast_sz,
		blast_sz * 2.15,
		0.36,
		Color(1.0, 0.98, 0.84),
		Color(1.0, 0.46, 0.08),
		7.8
	)
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.spawn_explosion(hit_pos, clampf(1.2 + dmg * 0.025, 1.3, 3.2), Color(1.0, 0.52, 0.14), by_player)
	if dmg >= 45.0:
		_spawn_debris_burst(hit_pos, 3 if _is_mobile else 5, b.half_w * 0.55, 16.0, 42.0, b.base_pos.y)
		_spawn_collapse_light(hit_pos, 52.0, 0.85)


func _on_building_collapse_started(b: DestructibleSundariBuilding, by_player: bool) -> void:
	var mid_w: Vector3 = b.base_pos + Vector3(0.0, b.tower_height * 0.42, 0.0)
	_spawn_collapse_shockwave(b.base_pos, clampf(b.tower_height * 1.18, 118.0, 178.0))
	_spawn_collapse_light(mid_w, 105.0, b.collapse_dur)
	_spawn_debris_burst(mid_w, 10 if _is_mobile else 18, b.half_w * 0.95, 24.0, 68.0, b.base_pos.y)
	_spawn_orbital_flash(mid_w, 56.0, 145.0, 0.62, Color(1.0, 0.98, 0.86), Color(1.0, 0.44, 0.08), 9.2)
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.spawn_explosion(mid_w, 3.8, Color(1.0, 0.50, 0.12), by_player)
	_spawn_mushroom_explosion(Vector3(b.base_pos.x, b.base_pos.y + 4.0, b.base_pos.z), clampf(b.tower_height / 110.0, 0.95, 1.48), 0.0, false)
	if _collapse_sfx_cd <= 0.0:
		_play_sfx_3d_safe(mid_w, "exp_capital", -0.5, 1850.0)
		_play_sfx_3d_safe(b.base_pos, "seismic_blast", -3.0, 1600.0)
		_collapse_sfx_cd = 0.45


func _spawn_collapse_stage_fireball(b: DestructibleSundariBuilding, stage_i: int, u: float) -> void:
	var h_frac: float = clampf(0.76 - float(stage_i) * 0.11, 0.12, 0.82) * (1.0 - u * 0.48)
	var ang: float = float(b.building_idx) * 1.7 + float(stage_i) * 2.15
	var rad: float = b.half_w * 0.72
	var fb_pos: Vector3 = b.base_pos + Vector3(cos(ang) * rad, maxf(10.0, b.tower_height * h_frac), sin(ang) * rad)
	_spawn_orbital_flash(fb_pos, 32.0, 88.0, 0.42, Color(1.0, 0.98, 0.82), Color(1.0, 0.42, 0.08), 8.2)
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.spawn_explosion(fb_pos, _rng.randf_range(2.2, 3.5), Color(1.0, 0.54, 0.12), false)
	if stage_i == 1 or stage_i == 3:
		_spawn_debris_burst(fb_pos, 4 if _is_mobile else 7, b.half_w * 0.85, 22.0, 58.0, b.base_pos.y)
	if stage_i == 4:
		_spawn_collapse_light(b.base_pos + Vector3(0.0, 28.0, 0.0), 82.0, 1.6)


func _on_building_collapse_finished(b: DestructibleSundariBuilding) -> void:
	# Final street-level dust & debris settle burst revealing the smoldering crater & open flight corridor
	var base_w: Vector3 = b.base_pos + Vector3(0.0, 10.0, 0.0)
	if _vfx != null and is_instance_valid(_vfx):
		_vfx.spawn_explosion(base_w, 2.8, Color(1.0, 0.44, 0.10), false)


# ---------------------------------------------------------------------------
# 2. ORBITAL IMPERIAL STAR DESTROYERS & DISCRETE TURBOLASER BOLTS
# ---------------------------------------------------------------------------
func _build_orbital_isds() -> void:
	var isd_specs: Array = [
		{
			"pos": Vector3(-2680.0, 1540.0, -4080.0),
			"ext": 3050.0,
			"rot": Vector3(11.0, 24.0, -3.5),
			"tint": Color(0.76, 0.78, 0.82),
		},
		{
			"pos": Vector3(-540.0, 1980.0, -5420.0),
			"ext": 2850.0,
			"rot": Vector3(10.0, -12.0, 2.0),
			"tint": Color(0.70, 0.72, 0.76),
		},
		{
			"pos": Vector3(1920.0, 1620.0, -4420.0),
			"ext": 2950.0,
			"rot": Vector3(12.0, -32.0, 4.0),
			"tint": Color(0.74, 0.76, 0.80),
		},
		{
			"pos": Vector3(3920.0, 2040.0, -5720.0),
			"ext": 2480.0,
			"rot": Vector3(9.0, -46.0, -2.5),
			"tint": Color(0.68, 0.70, 0.74),
		},
	]
	var has_isd_glb: bool = ResourceLoader.exists("res://assets/fotg/isd.glb")
	var cat: Node = _get_autoload("ShipCatalog")
	for i in range(isd_specs.size()):
		var sp: Dictionary = isd_specs[i]
		var ipos: Vector3 = sp["pos"] as Vector3
		var iext: float = float(sp["ext"])
		var irot: Vector3 = sp["rot"] as Vector3
		var itint: Color = sp["tint"] as Color

		var holder := Node3D.new()
		holder.name = "SkyboxOrbitalISD_%d" % i
		holder.position = ipos
		holder.rotation_degrees = irot
		_isd_root.add_child(holder)

		if has_isd_glb and cat != null and cat.has_method("instantiate_glb"):
			var isd_mdl: Node3D = cat.call("instantiate_glb", "res://assets/fotg/isd.glb", iext, 0.0, false) as Node3D
			if isd_mdl != null:
				isd_mdl.name = "SkyboxISDHull_%d" % i
				_tint_orbital_isd(isd_mdl, itint)
				_disable_shadow_safe(isd_mdl)
				holder.add_child(isd_mdl)

		_make_glow_billboard(
			holder,
			"GlowBridge_%d" % i,
			Vector3(0.0, iext * 0.088, -iext * 0.315),
			Vector2(iext * 0.048, iext * 0.015),
			Color(0.74, 0.88, 0.96),
			Color(0.22, 0.56, 0.76),
			1.35,
			0.22
		)
		for ei in range(3):
			var ex: float = float(ei - 1) * iext * 0.068
			_make_glow_billboard(
				holder,
				"GlowEngine_%d_%d" % [i, ei],
				Vector3(ex, -iext * 0.012, -iext * 0.475),
				Vector2(iext * 0.040, iext * 0.040),
				Color(0.76, 0.88, 0.96),
				Color(0.20, 0.54, 0.76),
				1.25,
				0.15
			)

		var muzzle_locals: Array[Vector3] = [
			Vector3(-iext * 0.105, -iext * 0.048, iext * 0.06),
			Vector3(iext * 0.105, -iext * 0.048, iext * 0.06),
			Vector3(-iext * 0.055, -iext * 0.046, iext * 0.21),
			Vector3(iext * 0.055, -iext * 0.046, iext * 0.21),
		]
		_orbital_isds.append({
			"node": holder,
			"pos": ipos,
			"extent": iext,
			"muzzles": muzzle_locals,
		})


func _build_orbital_bolt_pool() -> void:
	var pool_cnt: int = 12 if _is_mobile else 16
	var outer_mat := ShaderMaterial.new()
	outer_mat.shader = _orbital_bolt_shader
	outer_mat.set_shader_parameter("bolt_col", Color(0.16, 1.0, 0.34))
	outer_mat.set_shader_parameter("core_col", Color(0.92, 1.0, 0.94))
	outer_mat.set_shader_parameter("intensity", 8.2)
	outer_mat.set_shader_parameter("fade", 1.0)

	var core_mat := ShaderMaterial.new()
	core_mat.shader = _orbital_bolt_shader
	core_mat.set_shader_parameter("bolt_col", Color(0.64, 1.0, 0.70))
	core_mat.set_shader_parameter("core_col", Color(1.0, 1.0, 0.98))
	core_mat.set_shader_parameter("intensity", 12.4)
	core_mat.set_shader_parameter("fade", 1.0)

	for i in range(pool_cnt):
		var root := Node3D.new()
		root.name = "OrbitalTurbolaserBolt_%d" % i
		root.visible = false
		_bolt_root.add_child(root)

		var outer_mi := MeshInstance3D.new()
		outer_mi.name = "BoltOuter_%d" % i
		outer_mi.mesh = _shared_bolt_outer_mesh
		outer_mi.material_override = outer_mat
		outer_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(outer_mi)

		var core_mi := MeshInstance3D.new()
		core_mi.name = "BoltCore_%d" % i
		core_mi.mesh = _shared_bolt_core_mesh
		core_mi.material_override = core_mat
		core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(core_mi)

		var trail_g: Dictionary = _make_glow_billboard(
			root,
			"FlareBoltHead_%d" % i,
			Vector3(0.0, 2.8, 0.0),
			Vector2(26.0, 26.0),
			Color(0.96, 1.0, 0.94),
			Color(0.20, 1.0, 0.36),
			6.4,
			0.55
		)

		_orbital_bolts.append({
			"root": root,
			"outer_mi": outer_mi,
			"core_mi": core_mi,
			"head_node": trail_g["node"],
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.DOWN,
			"bolt_len": 70.0,
			"bolt_rad": 4.4,
			"age": 0.0,
			"allow_sfx": true,
		})

	var flash_cnt: int = 8 if _is_mobile else 16
	for fi in range(flash_cnt):
		var fl_g: Dictionary = _make_glow_billboard(
			_flash_root,
			"FlareOrbitalFlash_%d" % fi,
			Vector3.ZERO,
			Vector2(80.0, 80.0),
			Color(0.98, 1.0, 0.90),
			Color(0.28, 1.0, 0.36),
			8.0,
			0.78
		)
		var fnode: Node3D = fl_g["node"] as Node3D
		fnode.visible = false
		_orbital_flashes.append({
			"node": fnode,
			"mat": fl_g["mat"],
			"active": false,
			"age": 0.0,
			"dur": 0.42,
			"sz0": 60.0,
			"sz1": 150.0,
		})


func _orient_bolt_slot(slot: Dictionary) -> void:
	var b_root: Node3D = slot["root"] as Node3D
	var pos: Vector3 = slot["pos"] as Vector3
	var vel: Vector3 = slot["vel"] as Vector3
	var d: Vector3 = vel.normalized()
	if d.length_squared() < 0.0001:
		d = Vector3.DOWN
	var ref_v: Vector3 = Vector3.UP if absf(d.y) < 0.94 else Vector3.RIGHT
	var rt: Vector3 = ref_v.cross(d).normalized()
	var fw: Vector3 = rt.cross(d).normalized()
	var b_len: float = float(slot["bolt_len"])
	var b_rad: float = float(slot["bolt_rad"])
	b_root.transform = Transform3D(Basis(rt, d, fw).orthonormalized(), pos)
	var len_sc: float = b_len / 14.0
	(slot["outer_mi"] as MeshInstance3D).scale = Vector3(b_rad, len_sc, b_rad)
	(slot["core_mi"] as MeshInstance3D).scale = Vector3(b_rad, len_sc, b_rad)
	var head_n: Node3D = slot["head_node"] as Node3D
	head_n.position = Vector3(0.0, b_len * 0.36, 0.0)
	var hsz: float = b_rad * 6.2
	head_n.scale = Vector3(hsz, hsz, 1.0)


func _spawn_orbital_flash(world_pos: Vector3, sz0: float, sz1: float, dur: float, core_c: Color, halo_c: Color, inten: float) -> void:
	if _orbital_flashes.is_empty():
		return
	var chosen: Dictionary = _orbital_flashes[0]
	var max_age: float = -1.0
	for fl in _orbital_flashes:
		if not bool(fl["active"]):
			chosen = fl
			break
		if float(fl["age"]) > max_age:
			max_age = float(fl["age"])
			chosen = fl
	chosen["active"] = true
	chosen["age"] = 0.0
	chosen["dur"] = maxf(0.12, dur)
	chosen["sz0"] = sz0
	chosen["sz1"] = sz1
	var fn: Node3D = chosen["node"] as Node3D
	var fm: ShaderMaterial = chosen["mat"] as ShaderMaterial
	fn.visible = true
	fn.position = world_pos
	fn.scale = Vector3(sz0, sz0, 1.0)
	fm.set_shader_parameter("core_col", core_c)
	fm.set_shader_parameter("halo_col", halo_c)
	fm.set_shader_parameter("intensity", inten)
	fm.set_shader_parameter("fade", 1.0)


func _pick_megacity_target(origin_w: Vector3) -> Vector3:
	var ang: float = _rng.randf_range(0.0, TAU)
	var rad: float = _rng.randf_range(180.0, 1780.0)
	var bias_x: float = clampf(origin_w.x * 0.32, -980.0, 980.0)
	return Vector3(
		clampf(bias_x + cos(ang) * rad * 0.85, -1820.0, 1820.0),
		GROUND_Y,
		clampf(SUNDARI_CENTER.z + sin(ang) * rad * 0.90, -3520.0, -180.0)
	)


func _queue_orbital_salvo(isd_idx: int = -1, allow_sfx: bool = true) -> void:
	if _orbital_isds.is_empty():
		return
	var chosen_isd_idx: int = isd_idx
	if chosen_isd_idx < 0 or chosen_isd_idx >= _orbital_isds.size():
		chosen_isd_idx = _orbital_rr_idx % _orbital_isds.size()
		_orbital_rr_idx += 1
	var isd_d: Dictionary = _orbital_isds[chosen_isd_idx]
	var isd_node: Node3D = isd_d["node"] as Node3D
	if isd_node == null or not is_instance_valid(isd_node):
		return
	var base_target: Vector3 = _pick_megacity_target(isd_node.position)
	var salvo_n: int = _rng.randi_range(3, 4 if _is_mobile else 5)
	var m_start: int = _rng.randi_range(0, 3)
	for si in range(salvo_n):
		var jitter_t := Vector3(_rng.randf_range(-165.0, 165.0), 0.0, _rng.randf_range(-165.0, 165.0))
		var t_pt := Vector3(
			clampf(base_target.x + jitter_t.x, -1850.0, 1850.0),
			GROUND_Y,
			clampf(base_target.z + jitter_t.z, -3560.0, -140.0)
		)
		var delay_s: float = float(si) * _rng.randf_range(0.14, 0.21)
		if si == 0:
			_launch_orbital_bolt(chosen_isd_idx, (m_start + si) % 4, t_pt, 0.0, allow_sfx)
		else:
			_orbital_salvo_queue.append({
				"delay": delay_s,
				"isd_idx": chosen_isd_idx,
				"muzzle_idx": (m_start + si) % 4,
				"target": t_pt,
				"allow_sfx": allow_sfx,
			})


func _launch_orbital_bolt(isd_idx: int, muzzle_idx: int, target_w: Vector3, pre_frac: float = 0.0, allow_sfx: bool = true) -> void:
	if _orbital_isds.is_empty() or _orbital_bolts.is_empty():
		return
	var isd_d: Dictionary = _orbital_isds[isd_idx % _orbital_isds.size()]
	var isd_node: Node3D = isd_d["node"] as Node3D
	if isd_node == null or not is_instance_valid(isd_node):
		return
	var muzzles: Array = isd_d["muzzles"] as Array
	var m_local: Vector3 = muzzles[muzzle_idx % muzzles.size()] as Vector3
	var origin_w: Vector3 = isd_node.transform * m_local

	var slot: Dictionary = _orbital_bolts[0]
	var best_age: float = -1.0
	for b in _orbital_bolts:
		if not bool(b["active"]):
			slot = b
			break
		if float(b["age"]) > best_age:
			best_age = float(b["age"])
			slot = b

	var dir_v: Vector3 = (target_w - origin_w).normalized()
	var spd: float = _rng.randf_range(820.0, 1050.0)
	var b_len: float = _rng.randf_range(55.0, 85.0)
	var b_rad: float = _rng.randf_range(4.0, 5.2)
	var spawn_pos: Vector3 = origin_w.lerp(target_w, clampf(pre_frac, 0.0, 0.88))
	if spawn_pos.y < GROUND_Y + 45.0:
		spawn_pos.y = GROUND_Y + 45.0

	slot["active"] = true
	slot["pos"] = spawn_pos
	slot["vel"] = dir_v * spd
	slot["bolt_len"] = b_len
	slot["bolt_rad"] = b_rad
	slot["age"] = pre_frac * 2.0
	slot["allow_sfx"] = allow_sfx
	(slot["root"] as Node3D).visible = true
	_orient_bolt_slot(slot)

	_orbital_shot_count += 1

	if pre_frac <= 0.01:
		_spawn_orbital_flash(
			origin_w,
			64.0,
			112.0,
			0.24,
			Color(0.96, 1.0, 0.96),
			Color(0.20, 1.0, 0.36),
			7.4
		)


# ---------------------------------------------------------------------------
# 3. CIRCLING TIE/sa BOMBERS DIRECTLY OVER SUNDARI CITY SKYLINE
# ---------------------------------------------------------------------------
func _build_flight_corridors() -> void:
	# 4 tightly choreographed bombing flights (3 mobile) circling DIRECTLY OVER Sundari city!
	# Radii = 310..790m centered right on Sundari's glowing skyline at visible altitudes
	# y = +45..+175m above city deck (world y = +88..+205m, clearing downtown roofs cleanly while
	# staying front-and-center in the dogfight vista, banking smoothly in orbital rings & figure-8!).
	var all_routes: Array[Dictionary] = [
		{
			"name": "InnerPlazaOrbit",
			"mode": "orbit",
			"center": Vector3(20.0, 118.0, -1660.0),
			"rx": 340.0,
			"rz": 310.0,
			"yaw_rad": deg_to_rad(14.0),
			"alt_amp": 22.0,
			"alt_phase": 0.0,
			"dir": 1.0,
			"speed": 94.0,
			"start_u": 0.18,
		},
		{
			"name": "BreachSkylineFigure8",
			"mode": "figure8",
			"center": Vector3(35.0, 146.0, -1420.0),
			"rx": 580.0,
			"rz": 420.0,
			"yaw_rad": deg_to_rad(-10.0),
			"alt_amp": 26.0,
			"alt_phase": 0.85,
			"dir": 1.0,
			"speed": 106.0,
			"start_u": 0.08,
		},
		{
			"name": "MidCityCitadelOrbitCCW",
			"mode": "orbit",
			"center": Vector3(-45.0, 168.0, -1840.0),
			"rx": 620.0,
			"rz": 560.0,
			"yaw_rad": deg_to_rad(-22.0),
			"alt_amp": 28.0,
			"alt_phase": 1.95,
			"dir": -1.0,
			"speed": 102.0,
			"start_u": 0.62,
		},
		{
			"name": "OuterSkylineOrbitCW",
			"mode": "orbit",
			"center": Vector3(70.0, 184.0, -1720.0),
			"rx": 790.0,
			"rz": 690.0,
			"yaw_rad": deg_to_rad(18.0),
			"alt_amp": 24.0,
			"alt_phase": 3.10,
			"dir": 1.0,
			"speed": 110.0,
			"start_u": 0.42,
		},
	]
	_routes = []
	var route_cnt: int = 3 if _is_mobile else 4
	for ri in range(route_cnt):
		var r: Dictionary = all_routes[ri]
		# Numeric arc-length integration over 64 steps for exact constant-speed flight on orbits & figure-8s!
		var perim: float = 0.0
		var prev_p: Vector3 = _eval_route_raw(r, 0.0)
		for si in range(1, 65):
			var cur_p: Vector3 = _eval_route_raw(r, float(si) / 64.0)
			perim += prev_p.distance_to(cur_p)
			prev_p = cur_p
		r["perim"] = maxf(1200.0, perim)
		_routes.append(r)


func _eval_route_raw(r: Dictionary, u_val: float) -> Vector3:
	var ctr: Vector3 = r["center"] as Vector3
	var rx: float = float(r["rx"])
	var rz: float = float(r["rz"])
	var yaw: float = float(r["yaw_rad"])
	var dir_s: float = float(r["dir"])
	var theta: float = fposmod(u_val, 1.0) * TAU * dir_s
	var lx: float
	var lz: float
	if str(r.get("mode", "orbit")) == "figure8":
		# Sweeping infinity / figure-8 bombing circuit right over the front breach & downtown plaza!
		lx = sin(theta) * rx
		lz = sin(theta * 2.0) * rz * 0.68
	else:
		# Smooth banking orbital bombing circle with subtle stadium elongation
		lx = cos(theta) * rx + cos(theta * 3.0) * rx * 0.04
		lz = sin(theta) * rz - sin(theta * 3.0) * rz * 0.03
	var cy: float = cos(yaw)
	var sy: float = sin(yaw)
	var wx: float = ctr.x + lx * cy - lz * sy
	var wz: float = ctr.z + lx * sy + lz * cy
	var wy: float = clampf(ctr.y + sin(theta * 2.0 + float(r["alt_phase"])) * float(r["alt_amp"]), 88.0, 218.0)
	return Vector3(wx, wy, wz)


func _sample_corridor(route_idx: int, u_val: float) -> Vector3:
	var r: Dictionary = _routes[route_idx % _routes.size()]
	return _eval_route_raw(r, u_val)


func _compute_bomber_pose(route_idx: int, u_val: float, form_offset: Vector3, descent_t: float) -> Dictionary:
	var p_now: Vector3 = _sample_corridor(route_idx, u_val)
	var p_next: Vector3 = _sample_corridor(route_idx, u_val + 0.010)
	var p_prev: Vector3 = _sample_corridor(route_idx, u_val - 0.010)

	var path_fwd: Vector3 = (p_next - p_now).normalized()
	if path_fwd.length_squared() < 0.0001:
		path_fwd = Vector3.FORWARD
	var prev_fwd: Vector3 = (p_now - p_prev).normalized()
	if prev_fwd.length_squared() < 0.0001:
		prev_fwd = path_fwd

	var flat_fwd := Vector3(path_fwd.x, 0.0, path_fwd.z)
	if flat_fwd.length_squared() < 0.0001:
		flat_fwd = Vector3.FORWARD
	else:
		flat_fwd = flat_fwd.normalized()
	var path_right: Vector3 = flat_fwd.cross(Vector3.UP).normalized()

	var pos: Vector3 = p_now + path_right * form_offset.x + Vector3.UP * form_offset.y + flat_fwd * form_offset.z
	var fwd: Vector3 = path_fwd
	if descent_t > 0.001:
		var dt_clamped: float = clampf(descent_t, 0.0, 1.0)
		var smooth_e: float = dt_clamped * dt_clamped * (3.0 - 2.0 * dt_clamped)
		pos += Vector3(0.0, 155.0 * smooth_e, 0.0) - flat_fwd * (110.0 * smooth_e)
		var dive_pitch: float = sin(dt_clamped * PI) * 0.34
		fwd = (path_fwd - Vector3(0.0, dive_pitch, 0.0)).normalized()

	var turn_signed: float = prev_fwd.cross(path_fwd).dot(Vector3.UP)
	# Strong cinematic banking into tight Sundari city turns (up to ~42 deg roll!)
	var target_bank: float = clampf(-turn_signed * 18.5, -0.76, 0.76)
	return {
		"pos": pos,
		"fwd": fwd,
		"target_bank": target_bank,
	}


func _apply_bomber_transform(bomber: AiSquadronShip, pos: Vector3, fwd: Vector3, bank_rad: float) -> void:
	var n_fwd: Vector3 = fwd.normalized()
	if n_fwd.length_squared() < 0.0001:
		n_fwd = Vector3.FORWARD
	var ref_up: Vector3 = Vector3.UP if absf(n_fwd.y) < 0.96 else Vector3.RIGHT
	var base_right: Vector3 = n_fwd.cross(ref_up).normalized()
	var base_up: Vector3 = base_right.cross(n_fwd).normalized()
	var banked_up: Vector3 = (base_up * cos(bank_rad) + base_right * sin(bank_rad)).normalized()
	var banked_right: Vector3 = n_fwd.cross(banked_up).normalized()
	var b_basis: Basis = Basis(banked_right, banked_up, -n_fwd).orthonormalized()
	bomber.transform = Transform3D(b_basis, pos)


func _build_bomber_squadrons() -> void:
	# 12 bombers on desktop (4 flights x 3-ship V-wedges), 9 bombers on mobile (3 flights x 3-ship V-wedges).
	var per_wing: int = 3
	var wing_offsets: Array[Vector3] = [
		Vector3(0.0, 0.0, 0.0),
		Vector3(-34.0, 5.5, -28.0),
		Vector3(34.0, 5.0, -28.0),
	]
	var parent_n: Node3D = _surface_root if (_surface_root != null and is_instance_valid(_surface_root)) else self
	var player_ref: Node3D = null
	if _battle_scene != null and is_instance_valid(_battle_scene) and _battle_scene.get("_player") != null:
		player_ref = _battle_scene.get("_player") as Node3D

	var idx: int = 0
	for route_idx in range(_routes.size()):
		var r: Dictionary = _routes[route_idx]
		var base_u: float = float(r["start_u"])
		var spd: float = float(r["speed"])
		for slot_i in range(per_wing):
			var bomber := AiSquadronShip.new()
			bomber.name = "MandoTIEBomber_%d" % idx
			bomber.custom_flight_controlled = true
			bomber.callsign = "SCIMITAR-%d" % (idx + 1)
			bomber._player_target = player_ref
			parent_n.add_child(bomber)

			bomber.setup("tie_bomber", "empire", SUNDARI_CENTER + Vector3(0.0, 260.0, 0.0), 420.0, float(idx) * 0.52, _vfx)
			bomber.custom_flight_controlled = true
			bomber.display_name = "TIE/sa Bomber"
			bomber.hit_radius = 12.5
			bomber.max_hp = 85.0
			bomber.hp = 85.0
			bomber.set_crash_fx(_crash_fx, false, GROUND_Y, false)
			bomber.set_spatial_engine_active(true)
			_tint_bomber_hull(bomber, Color(0.66, 0.70, 0.76))

			# Glowing ventral bomb-bay hatch chute indicator (pulses bright blue-white/amber during bomb stick drops!)
			var bay_g: Dictionary = _make_glow_billboard(
				bomber,
				"FlareBombBayHatch_%d" % idx,
				Vector3(1.1, -3.2, 0.2),
				Vector2(5.6, 5.6),
				Color(1.0, 0.96, 0.84),
				Color(0.36, 0.86, 1.0),
				4.8,
				0.40
			)
			var bay_n: Node3D = bay_g["node"] as Node3D
			bay_n.visible = false

			if _enemy_units != null and not _enemy_units.has(bomber):
				_enemy_units.append(bomber)
			if _radar_contacts != null:
				_radar_contacts.append({"node": bomber, "team": "enemy"})

			bomber.destroyed.connect(_on_bomber_destroyed)
			if _battle_scene != null and is_instance_valid(_battle_scene) and _battle_scene.has_method("_on_ai_destroyed"):
				bomber.destroyed.connect(Callable(_battle_scene, "_on_ai_destroyed"))

			var f_off: Vector3 = wing_offsets[slot_i]
			var pose: Dictionary = _compute_bomber_pose(route_idx, base_u, f_off, 0.0)
			var start_p: Vector3 = pose["pos"] as Vector3
			var start_fwd: Vector3 = pose["fwd"] as Vector3
			var start_bank: float = float(pose["target_bank"])
			_apply_bomber_transform(bomber, start_p, start_fwd, start_bank)
			bomber.velocity_world = start_fwd * spd
			bomber._last_pos = start_p

			_bomber_entries.append({
				"unit": bomber,
				"bay_node": bay_n,
				"bay_mat": bay_g["mat"],
				"bay_glow": 0.0,
				"route_idx": route_idx,
				"u": base_u,
				"speed": spd + float(slot_i % 2) * 1.2,
				"form_offset": f_off,
				"bank": start_bank,
				"state": "flying",
				"respawn_timer": 0.0,
				"descent_t": 0.0,
				"drop_cd": _rng.randf_range(0.6, 2.8) + float(slot_i) * 0.45,
				"salvo_left": 0,
				"salvo_cd": 0.0,
				"target_building": null,
			})
			_bomber_units.append(bomber)
			idx += 1


func _on_bomber_destroyed(unit: AiSquadronShip, _by_player: bool) -> void:
	for entry in _bomber_entries:
		if entry["unit"] == unit:
			entry["state"] = "dead"
			entry["respawn_timer"] = _rng.randf_range(9.0, 12.5)
			entry["salvo_left"] = 0
			entry["salvo_cd"] = 0.0
			entry["descent_t"] = 0.0
			entry["bay_glow"] = 0.0
			var bn: Node3D = entry.get("bay_node", null) as Node3D
			if bn != null and is_instance_valid(bn):
				bn.visible = false
			return


# ---------------------------------------------------------------------------
# 4. FALLING PROTON BOMBS (CASCADING 3-4 BOMB STICKS) & MUSHROOM EXPLOSIONS
# ---------------------------------------------------------------------------
func _build_bomb_pool() -> void:
	var pool_cnt: int = 24 if _is_mobile else 36
	var core_mat := ShaderMaterial.new()
	core_mat.shader = _bomb_core_shader
	core_mat.set_shader_parameter("orb_col", Color(0.46, 0.88, 1.0))
	core_mat.set_shader_parameter("core_col", Color(1.0, 0.97, 0.86))
	core_mat.set_shader_parameter("gain", 9.0)

	var trail_mat := ShaderMaterial.new()
	trail_mat.shader = _bomb_trail_shader
	trail_mat.set_shader_parameter("trail_col", Color(0.56, 0.88, 1.0))
	trail_mat.set_shader_parameter("head_col", Color(1.0, 0.94, 0.78))
	trail_mat.set_shader_parameter("gain", 5.8)

	for i in range(pool_cnt):
		var root := Node3D.new()
		root.name = "FallingBombBolt_%d" % i
		root.visible = false
		_bomb_root.add_child(root)

		var orb := MeshInstance3D.new()
		orb.name = "BombCore_%d" % i
		orb.mesh = _shared_bomb_sphere_mesh
		orb.material_override = core_mat
		orb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(orb)

		_make_glow_billboard(
			root,
			"FlareBombHalo_%d" % i,
			Vector3.ZERO,
			Vector2(14.5, 14.5),
			Color(1.0, 0.98, 0.88),
			Color(0.42, 0.86, 1.0),
			6.6,
			0.68
		)

		var trail := MeshInstance3D.new()
		trail.name = "TrailBombStreak_%d" % i
		trail.mesh = _shared_bomb_trail_mesh
		trail.material_override = trail_mat
		trail.rotation_degrees.x = -90.0
		trail.position = Vector3(0.0, 0.0, 12.0)
		trail.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(trail)

		_bomb_pool.append({
			"root": root,
			"active": false,
			"pos": Vector3.ZERO,
			"vel": Vector3.ZERO,
			"age": 0.0,
		})


func _spawn_falling_bomb(start_pos: Vector3, init_vel: Vector3, pre_fall_sec: float = 0.0) -> bool:
	if _bomb_pool.is_empty():
		return false
	var slot: Dictionary = _bomb_pool[0]
	var max_age: float = -1.0
	var found_free: bool = false
	for b in _bomb_pool:
		if not bool(b["active"]):
			slot = b
			found_free = true
			break
		if float(b["age"]) > max_age:
			max_age = float(b["age"])
			slot = b
	if not found_free:
		slot["active"] = false

	var pos: Vector3 = start_pos + init_vel * pre_fall_sec + Vector3(0.0, -0.5 * BOMB_GRAVITY * pre_fall_sec * pre_fall_sec, 0.0)
	var vel: Vector3 = init_vel + Vector3(0.0, -BOMB_GRAVITY * pre_fall_sec, 0.0)
	if pos.y < BOMB_DETONATE_Y + 22.0:
		pos.y = BOMB_DETONATE_Y + 22.0

	slot["active"] = true
	slot["pos"] = pos
	slot["vel"] = vel
	slot["age"] = pre_fall_sec
	var bnode: Node3D = slot["root"] as Node3D
	bnode.visible = true
	_orient_bomb_node(bnode, pos, vel)
	return true


func _orient_bomb_node(bnode: Node3D, pos: Vector3, vel: Vector3) -> void:
	var dir: Vector3 = vel.normalized()
	if dir.length_squared() < 0.0001:
		dir = Vector3.DOWN
	var ref_up: Vector3 = Vector3.FORWARD if absf(dir.y) > 0.94 else Vector3.UP
	var right_v: Vector3 = dir.cross(ref_up).normalized()
	var up_v: Vector3 = right_v.cross(dir).normalized()
	bnode.transform = Transform3D(Basis(right_v, up_v, -dir).orthonormalized(), pos)


func _build_explosion_pool() -> void:
	var stem_cnt: int = 3 if _is_mobile else 4
	var cap_cnt: int = 5 if _is_mobile else 8
	var crown_cnt: int = 2
	var mob_flag: float = 1.0 if _is_mobile else 0.0

	for si in range(EXPLOSION_POOL_SIZE):
		var root := Node3D.new()
		root.name = "MushroomExplosionSlot_%d" % si
		root.visible = false
		_explosion_root.add_child(root)

		var puffs: Array[Dictionary] = []

		for i in range(stem_cnt):
			var h_frac: float = float(i) / float(maxi(1, stem_cnt - 1))
			puffs.append(_create_explosion_puff(
				root,
				"ExplosionStemPuff_%d_%d" % [si, i],
				0,
				h_frac,
				_rng.randf_range(0.0, TAU),
				_rng.randf_range(-0.28, 0.28),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			))

		for i in range(cap_cnt):
			var az: float = float(i) * TAU / float(cap_cnt) + _rng.randf_range(-0.18, 0.18)
			puffs.append(_create_explosion_puff(
				root,
				"ExplosionCapPuff_%d_%d" % [si, i],
				1,
				float(i) / float(cap_cnt),
				az,
				_rng.randf_range(-0.34, 0.34),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			))

		for i in range(crown_cnt):
			var az_c: float = float(i) * PI + _rng.randf_range(-0.4, 0.4)
			puffs.append(_create_explosion_puff(
				root,
				"ExplosionCrownPuff_%d_%d" % [si, i],
				2,
				float(i),
				az_c,
				_rng.randf_range(-0.22, 0.22),
				_rng.randf_range(0.0, 25.0),
				mob_flag
			))

		var flash_g: Dictionary = _make_glow_billboard(
			root,
			"FlareDetonationCore_%d" % si,
			Vector3(0.0, 34.0, 0.0),
			Vector2(145.0, 145.0),
			Color(1.0, 0.99, 0.92),
			Color(1.0, 0.68, 0.22),
			8.2,
			0.70
		)
		(flash_g["mat"] as ShaderMaterial).render_priority = 4

		var ring_mat := ShaderMaterial.new()
		ring_mat.shader = _shock_shader
		ring_mat.set_shader_parameter("progress", 0.0)
		ring_mat.set_shader_parameter("seed", float(si) * 4.13 + 0.7)
		ring_mat.set_shader_parameter("mobile_mode", mob_flag)

		var ring_mi := MeshInstance3D.new()
		ring_mi.name = "ExplosionShockwaveDust_%d" % si
		ring_mi.mesh = _shared_plane_mesh
		ring_mi.material_override = ring_mat
		ring_mi.position = Vector3(0.0, 0.2 + float(si) * 0.08, 0.0)
		ring_mi.scale = Vector3(12.0, 1.0, 12.0)
		ring_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(ring_mi)

		var omni: OmniLight3D = null
		if si < OMNI_SLOT_COUNT:
			omni = OmniLight3D.new()
			omni.name = "ExplosionFlashLight_%d" % si
			omni.light_color = Color(1.0, 0.64, 0.24)
			omni.light_energy = 0.0
			omni.omni_range = 620.0
			omni.light_volumetric_fog_energy = 0.0
			omni.shadow_enabled = false
			omni.position = Vector3(0.0, 58.0, 0.0)
			root.add_child(omni)

		_explosion_pool.append({
			"idx": si,
			"root": root,
			"puffs": puffs,
			"flash_node": flash_g["node"],
			"flash_mat": flash_g["mat"],
			"ring_mi": ring_mi,
			"ring_mat": ring_mat,
			"omni": omni,
			"active": false,
			"age": 0.0,
			"scale": 1.0,
			"base_pos": Vector3.ZERO,
		})


func _create_explosion_puff(
	parent: Node3D,
	puff_name: String,
	kind: int,
	frac: float,
	azimuth: float,
	rot_spd: float,
	seed_val: float,
	mob_flag: float
) -> Dictionary:
	var mat := ShaderMaterial.new()
	mat.shader = _billow_shader
	mat.render_priority = 1 if kind == 0 else (3 if kind == 1 else 2)
	mat.set_shader_parameter("seed", seed_val)
	mat.set_shader_parameter("age", 0.0)
	mat.set_shader_parameter("heat", 1.0)
	mat.set_shader_parameter("opacity", 1.0)
	mat.set_shader_parameter("rot_angle", _rng.randf_range(0.0, TAU))
	mat.set_shader_parameter("mobile_mode", mob_flag)
	mat.set_shader_parameter("puff_kind", float(kind))

	var mi := MeshInstance3D.new()
	mi.name = puff_name
	mi.mesh = _shared_quad_mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)

	return {
		"node": mi,
		"mat": mat,
		"kind": kind,
		"frac": frac,
		"azimuth": azimuth,
		"rad_mul": _rng.randf_range(0.84, 1.16),
		"y_jitter": _rng.randf_range(-12.0, 14.0),
		"size_mul": _rng.randf_range(0.86, 1.18),
		"rot_init": _rng.randf_range(0.0, TAU),
		"rot_spd": rot_spd,
	}


func _spawn_mushroom_explosion(world_pos: Vector3, scale_mul: float = 1.0, start_age: float = 0.0, allow_sfx: bool = true) -> void:
	if _explosion_pool.is_empty():
		return
	var chosen: Dictionary = {}
	for slot in _explosion_pool:
		if not bool(slot["active"]) and slot["omni"] != null:
			chosen = slot
			break
	if chosen.is_empty():
		for slot in _explosion_pool:
			if not bool(slot["active"]):
				chosen = slot
				break
	if chosen.is_empty():
		var oldest_age: float = -1.0
		for slot in _explosion_pool:
			if float(slot["age"]) > oldest_age:
				oldest_age = float(slot["age"])
				chosen = slot

	chosen["active"] = true
	chosen["age"] = clampf(start_age, 0.0, EXPLOSION_DURATION - 0.1)
	chosen["scale"] = clampf(scale_mul, 0.85, 2.25)
	chosen["base_pos"] = Vector3(world_pos.x, maxf(-131.5, world_pos.y), world_pos.z)

	var root: Node3D = chosen["root"] as Node3D
	root.position = chosen["base_pos"] as Vector3
	root.visible = true

	_update_explosion_slot(chosen, 0.0)

	if allow_sfx and start_age <= 0.01 and _boom_sfx_cd <= 0.0:
		_play_sfx_3d_safe(world_pos, "exp_capital", -2.5, 1300.0)
		_boom_sfx_cd = 0.28


func _update_explosion_slot(slot: Dictionary, dt: float) -> void:
	if not bool(slot["active"]):
		return
	var age: float = float(slot["age"]) + dt
	slot["age"] = age
	var root: Node3D = slot["root"] as Node3D
	var omni: OmniLight3D = slot["omni"] as OmniLight3D

	if age >= EXPLOSION_DURATION:
		slot["active"] = false
		root.visible = false
		if omni != null:
			omni.light_energy = 0.0
		return

	var sc: float = float(slot["scale"])
	var rise_u: float = clampf(age / 7.5, 0.0, 1.0)
	var cap_expand_u: float = clampf(age / 6.5, 0.0, 1.0)
	var drift_u: float = clampf((age - 6.0) / 6.0, 0.0, 1.0)

	var fade_in: float = clampf(age / 0.18, 0.35, 1.0)
	var fade_out_t: float = clampf((age - 7.2) / 4.8, 0.0, 1.0)
	var fade_out: float = 1.0 - (fade_out_t * fade_out_t * (3.0 - 2.0 * fade_out_t))
	var base_op: float = fade_in * fade_out * 0.92

	var heat_base: float
	if age < 0.6:
		heat_base = lerpf(1.08, 0.90, age / 0.6)
	elif age < 6.0:
		var m_u: float = (age - 0.6) / 5.4
		heat_base = lerpf(0.90, 0.28, pow(m_u, 0.85))
	else:
		var c_u: float = (age - 6.0) / 6.0
		heat_base = lerpf(0.28, 0.04, pow(c_u, 0.78))

	var cap_y_center: float = lerpf(42.0, 232.0, pow(rise_u, 0.58)) * sc + drift_u * 26.0 * sc
	var cap_ring_r: float = lerpf(16.0, 74.0, pow(cap_expand_u, 0.54)) * sc + drift_u * 18.0 * sc

	var puffs: Array = slot["puffs"] as Array
	for p_var in puffs:
		var p: Dictionary = p_var as Dictionary
		var pnode: MeshInstance3D = p["node"] as MeshInstance3D
		var pmat: ShaderMaterial = p["mat"] as ShaderMaterial
		var kind: int = int(p["kind"])
		var frac: float = float(p["frac"])
		var az: float = float(p["azimuth"]) + age * 0.08
		var r_mul: float = float(p["rad_mul"])
		var y_jit: float = float(p["y_jitter"]) * sc
		var sz_mul: float = float(p["size_mul"])
		var rot_ang: float = float(p["rot_init"]) + age * float(p["rot_spd"])

		var pos_l: Vector3 = Vector3.ZERO
		var sx: float = 40.0
		var sy: float = 40.0
		var puff_heat: float = heat_base
		var puff_op: float = base_op

		if kind == 0:
			var stem_top: float = cap_y_center * 0.90
			var stem_y: float = lerpf(16.0 * sc, stem_top, frac) + y_jit * 0.25
			var sway_r: float = lerpf(2.5, 9.5, frac) * sc * r_mul
			pos_l = Vector3(cos(az) * sway_r, stem_y, sin(az) * sway_r)
			var stem_w: float = lerpf(28.0, 68.0, pow(rise_u, 0.52)) * sc * sz_mul
			sx = stem_w * 0.94
			sy = stem_w * 1.28
			puff_heat = clampf(heat_base * (0.94 - frac * 0.16), 0.0, 1.10)
		elif kind == 1:
			var r_here: float = cap_ring_r * r_mul
			var y_here: float = cap_y_center + y_jit * 0.65 + sin(az * 2.0) * 6.0 * sc
			pos_l = Vector3(cos(az) * r_here, y_here, sin(az) * r_here)
			var cap_h: float = lerpf(42.0, 122.0, pow(cap_expand_u, 0.54)) * sc * sz_mul + drift_u * 18.0 * sc
			sx = cap_h * 1.36
			sy = cap_h
			puff_heat = clampf(heat_base * 1.02, 0.0, 1.15)
		else:
			var cr_r: float = lerpf(8.0, 24.0, pow(cap_expand_u, 0.58)) * sc * r_mul
			var cr_y: float = cap_y_center + lerpf(16.0, 44.0, pow(rise_u, 0.58)) * sc + frac * 12.0 * sc
			pos_l = Vector3(cos(az) * cr_r, cr_y, sin(az) * cr_r)
			var cr_h: float = lerpf(46.0, 128.0, pow(cap_expand_u, 0.56)) * sc * sz_mul + drift_u * 20.0 * sc
			sx = cr_h * 1.34
			sy = cr_h
			puff_heat = clampf(heat_base * 0.84, 0.0, 1.08)
			puff_op = base_op * 0.96

		pnode.position = pos_l
		pnode.scale = Vector3(sx, sy, 1.0)
		pmat.set_shader_parameter("age", age)
		pmat.set_shader_parameter("heat", puff_heat)
		pmat.set_shader_parameter("opacity", puff_op)
		pmat.set_shader_parameter("rot_angle", rot_ang)

	var flash_n: Node3D = slot["flash_node"] as Node3D
	var flash_m: ShaderMaterial = slot["flash_mat"] as ShaderMaterial
	if age < 0.85:
		var fu: float = clampf(age / 0.85, 0.0, 1.0)
		flash_n.visible = true
		flash_n.position = Vector3(0.0, lerpf(26.0, 72.0, fu) * sc, 0.0)
		var fsz: float = lerpf(95.0, 230.0, pow(fu, 0.45)) * sc
		flash_n.scale = Vector3(fsz, fsz, 1.0)
		flash_m.set_shader_parameter("fade", pow(1.0 - fu, 1.75))
	else:
		flash_n.visible = false

	var ring_mi: MeshInstance3D = slot["ring_mi"] as MeshInstance3D
	var ring_mat: ShaderMaterial = slot["ring_mat"] as ShaderMaterial
	if age >= SHOCKWAVE_START_T and age <= SHOCKWAVE_END_T:
		var rp: float = clampf((age - SHOCKWAVE_START_T) / (SHOCKWAVE_END_T - SHOCKWAVE_START_T), 0.0, 1.0)
		ring_mi.visible = true
		var rr: float = lerpf(12.0, 235.0, pow(rp, 0.62)) * sc
		ring_mi.scale = Vector3(rr, 1.0, rr)
		ring_mat.set_shader_parameter("progress", rp)
	else:
		ring_mi.visible = false

	if omni != null:
		if age < 3.5:
			var lu: float = clampf(age / 3.5, 0.0, 1.0)
			omni.light_energy = 65.0 * pow(1.0 - lu, 2.0) * sc
			omni.position = Vector3(0.0, lerpf(36.0, 145.0, lu) * sc, 0.0)
		else:
			omni.light_energy = 0.0


func _build_ash_mist_sheets() -> void:
	var cfx: Node = _get_autoload("CinemaFX")
	if cfx == null or not cfx.has_method("build_volumetric_weather_volume"):
		return
	var ash_vol: Node = cfx.call(
		"build_volumetric_weather_volume",
		"MandaloreVolumetricAshStorm",
		Vector3(0.0, -32.0, -1450.0),
		Vector3(9200.0, 290.0, 9200.0),
		{
			"top_col": Color(0.56, 0.36, 0.26),
			"mid_col": Color(0.32, 0.18, 0.14),
			"shadow_col": Color(0.09, 0.07, 0.08),
			"sun_tint": Color(1.0, 0.48, 0.16),
			"haze_col": Color(0.42, 0.18, 0.09),
			"sun_dir": Vector3(-0.35, 0.22, -0.91),
			"opacity": 0.50,
			"coverage": 0.62,
			"density_mult": 0.0024,
			"storm_darkening": 0.26,
			"sandstorm_strength": 1.0,
			"near_fade_start": 95.0,
			"near_fade_end": 260.0,
			"hero_clear_pos": Vector3(0.0, 40.0, -1600.0),
			"hero_clear_radius": 380.0,
			"hero_clear_strength": 0.40,
			"spawn_clear_pos": Vector3(0.0, 95.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 36.0,
			"godray_strength": 0.26,
			"seed_offset": Vector2(73.0, -19.0),
		}
	) as Node
	if ash_vol != null:
		_mist_root.add_child(ash_vol)


func _prewarm_apocalypse() -> void:
	# 1. Start 4 staggered live mushroom explosions across Sundari megacity flanks
	_spawn_mushroom_explosion(Vector3(-880.0, -131.5, -1080.0), 1.50, 1.6, false)
	_spawn_mushroom_explosion(Vector3(960.0, -131.5, -1240.0), 1.62, 3.8, false)
	_spawn_mushroom_explosion(Vector3(-760.0, -131.5, -2420.0), 1.78, 6.4, false)
	_spawn_mushroom_explosion(Vector3(640.0, -131.5, -2180.0), 1.56, 2.4, false)

	# 2. Pre-launch 8 discrete emerald-green orbital turbolaser bolts across the stormy sky
	var pre_bolts: Array = [
		[0, 0, Vector3(-1120.0, GROUND_Y, -1480.0), 0.22],
		[0, 2, Vector3(-940.0, GROUND_Y, -1620.0), 0.58],
		[1, 1, Vector3(-280.0, GROUND_Y, -2140.0), 0.34],
		[1, 3, Vector3(140.0, GROUND_Y, -2380.0), 0.72],
		[2, 0, Vector3(720.0, GROUND_Y, -1540.0), 0.28],
		[2, 2, Vector3(960.0, GROUND_Y, -1760.0), 0.64],
		[3, 1, Vector3(1480.0, GROUND_Y, -2420.0), 0.42],
		[3, 3, Vector3(1180.0, GROUND_Y, -2060.0), 0.78],
	]
	for pb in pre_bolts:
		_launch_orbital_bolt(int(pb[0]), int(pb[1]), pb[2] as Vector3, float(pb[3]), false)

	# 3. Pre-release cascading proton bomb sticks from circling lead TIE Bombers over Sundari!
	var pre_falls: Array[float] = [0.28, 0.72, 1.18]
	for wi in range(_routes.size()):
		var b_idx: int = wi * 3
		if b_idx < _bomber_entries.size():
			var entry: Dictionary = _bomber_entries[b_idx]
			var bomber: AiSquadronShip = entry["unit"] as AiSquadronShip
			if bomber != null and is_instance_valid(bomber) and bomber.alive:
				var tgt_b: DestructibleSundariBuilding = _find_bombing_target_below(bomber.position, bomber.velocity_world)
				entry["target_building"] = tgt_b
				entry["salvo_left"] = 2
				entry["salvo_cd"] = 0.26 + float(wi) * 0.14
				entry["bay_glow"] = 1.0
				_drop_bomb_from_bomber(bomber, tgt_b, pre_falls[wi % pre_falls.size()])


# ---------------------------------------------------------------------------
# 5. MAIN LIVE SIMULATION LOOP
# ---------------------------------------------------------------------------
func update_bombardment(delta: float, paused: bool = false) -> void:
	if not _is_setup or paused:
		return
	var dt: float = clampf(delta, 0.0, 0.05)
	_sim_t += dt
	_boom_sfx_cd = maxf(0.0, _boom_sfx_cd - dt)
	_bolt_sfx_cd = maxf(0.0, _bolt_sfx_cd - dt)
	_collapse_sfx_cd = maxf(0.0, _collapse_sfx_cd - dt)

	# 1. Orbital Imperial Star Destroyer staggered discrete emerald turbolaser bolt salvos
	_orbital_fire_cd -= dt
	if _orbital_fire_cd <= 0.0:
		_orbital_fire_cd = _rng.randf_range(0.75, 1.25) if _is_mobile else _rng.randf_range(0.58, 1.05)
		_queue_orbital_salvo(-1, true)

	var qi: int = _orbital_salvo_queue.size() - 1
	while qi >= 0:
		var qitem: Dictionary = _orbital_salvo_queue[qi]
		qitem["delay"] = float(qitem["delay"]) - dt
		if float(qitem["delay"]) <= 0.0:
			_launch_orbital_bolt(
				int(qitem["isd_idx"]),
				int(qitem["muzzle_idx"]),
				qitem["target"] as Vector3,
				0.0,
				bool(qitem["allow_sfx"])
			)
			_orbital_salvo_queue.remove_at(qi)
		qi -= 1

	for bolt in _orbital_bolts:
		if not bool(bolt["active"]):
			continue
		var vel: Vector3 = bolt["vel"] as Vector3
		var pos: Vector3 = (bolt["pos"] as Vector3) + vel * dt
		bolt["pos"] = pos
		bolt["age"] = float(bolt["age"]) + dt
		if pos.y <= GROUND_Y or float(bolt["age"]) > 9.0:
			bolt["active"] = false
			(bolt["root"] as Node3D).visible = false
			var imp_p := Vector3(pos.x, GROUND_Y + 6.0, pos.z)
			_orbital_impact_count += 1
			_spawn_orbital_flash(
				imp_p,
				78.0,
				172.0,
				0.48,
				Color(1.0, 0.96, 0.72),
				Color(0.34, 1.0, 0.34),
				8.6
			)
			if _vfx != null and is_instance_valid(_vfx):
				_vfx.spawn_explosion(imp_p, _rng.randf_range(2.2, 3.4), Color(0.54, 1.0, 0.36), false)
			_apply_splash_to_buildings(imp_p, 76.0, 34.0)
			var mush_mod: int = 5 if _is_mobile else 4
			if (_orbital_impact_count % mush_mod) == 0:
				_spawn_mushroom_explosion(Vector3(pos.x, GROUND_Y + 0.5, pos.z), _rng.randf_range(1.32, 1.85), 0.0, bool(bolt["allow_sfx"]))
			if bool(bolt["allow_sfx"]) and _bolt_sfx_cd <= 0.0:
				_play_sfx_3d_safe(imp_p, "turbolaser", -7.5, 1650.0)
				_bolt_sfx_cd = 0.22
		else:
			_orient_bolt_slot(bolt)

	for fl in _orbital_flashes:
		if not bool(fl["active"]):
			continue
		fl["age"] = float(fl["age"]) + dt
		var dur: float = maxf(0.05, float(fl["dur"]))
		var u: float = float(fl["age"]) / dur
		if u >= 1.0:
			fl["active"] = false
			(fl["node"] as Node3D).visible = false
		else:
			var env: float = pow(1.0 - u, 1.65)
			var sz: float = lerpf(float(fl["sz0"]), float(fl["sz1"]), pow(u, 0.45))
			(fl["node"] as Node3D).scale = Vector3(sz, sz, 1.0)
			(fl["mat"] as ShaderMaterial).set_shader_parameter("fade", env)

	# 2. Circling & respawning TIE/sa Bomber flights over Sundari + 3-4 proton bomb stick salvos
	for entry in _bomber_entries:
		var bomber: AiSquadronShip = entry["unit"] as AiSquadronShip
		if bomber == null or not is_instance_valid(bomber):
			continue
		var state: String = str(entry["state"])

		if state != "dead" and not bomber.alive:
			state = "dead"
			entry["state"] = "dead"
			entry["respawn_timer"] = _rng.randf_range(9.0, 12.5)
			entry["salvo_left"] = 0
			entry["bay_glow"] = 0.0
			var bn0: Node3D = entry.get("bay_node", null) as Node3D
			if bn0 != null and is_instance_valid(bn0):
				bn0.visible = false

		if state == "dead":
			entry["respawn_timer"] = float(entry["respawn_timer"]) - dt
			if float(entry["respawn_timer"]) <= 0.0:
				var r_idx: int = int(entry["route_idx"])
				var r_data: Dictionary = _routes[r_idx]
				var entry_u: float = fposmod(float(r_data["start_u"]) - 0.14 + _rng.randf_range(-0.04, 0.04), 1.0)
				entry["u"] = entry_u
				entry["descent_t"] = 1.0
				entry["state"] = "descending"
				entry["salvo_left"] = 0
				entry["drop_cd"] = _rng.randf_range(1.6, 3.4)
				entry["target_building"] = null
				var f_off: Vector3 = entry["form_offset"] as Vector3
				var entry_pose: Dictionary = _compute_bomber_pose(r_idx, entry_u, f_off, 1.0)
				var entry_pos: Vector3 = entry_pose["pos"] as Vector3
				var entry_fwd: Vector3 = entry_pose["fwd"] as Vector3
				bomber.respawn_at(entry_pos)
				bomber.hp = bomber.max_hp
				_apply_bomber_transform(bomber, entry_pos, entry_fwd, 0.0)
				bomber.velocity_world = entry_fwd * float(entry["speed"])
				bomber._last_pos = entry_pos
				entry["bank"] = 0.0
			continue

		var route_idx: int = int(entry["route_idx"])
		var route_d: Dictionary = _routes[route_idx]
		var spd: float = float(entry["speed"])
		var perim: float = float(route_d["perim"])
		var cur_u: float = fposmod(float(entry["u"]) + (spd * dt) / perim, 1.0)
		entry["u"] = cur_u

		var descent_t: float = float(entry["descent_t"])
		if state == "descending":
			descent_t = maxf(0.0, descent_t - dt / DESCENT_DURATION)
			entry["descent_t"] = descent_t
			if descent_t <= 0.001:
				entry["state"] = "flying"
				state = "flying"

		var pose: Dictionary = _compute_bomber_pose(route_idx, cur_u, entry["form_offset"] as Vector3, descent_t)
		var nxt_pos: Vector3 = pose["pos"] as Vector3
		var nxt_fwd: Vector3 = pose["fwd"] as Vector3
		var tgt_bank: float = float(pose["target_bank"])
		var sm_bank: float = lerpf(float(entry["bank"]), tgt_bank, clampf(dt * 4.8, 0.0, 1.0))
		entry["bank"] = sm_bank
		_apply_bomber_transform(bomber, nxt_pos, nxt_fwd, sm_bank)
		if dt > 0.0001:
			bomber.velocity_world = nxt_fwd * spd

		# Active drop corridor: circling bombers open glowing ventral bomb bay & release 3-4 bomb sticks!
		var bay_target: float = 0.0
		if state == "flying" and bomber.alive:
			var salvo_left: int = int(entry["salvo_left"])
			if salvo_left > 0:
				bay_target = 1.0
				entry["salvo_cd"] = float(entry["salvo_cd"]) - dt
				if float(entry["salvo_cd"]) <= 0.0:
					var tb: DestructibleSundariBuilding = entry.get("target_building", null) as DestructibleSundariBuilding
					if tb != null and (not is_instance_valid(tb) or not tb.alive):
						tb = _find_bombing_target_below(nxt_pos, bomber.velocity_world)
						entry["target_building"] = tb
					_drop_bomb_from_bomber(bomber, tb, 0.0)
					entry["salvo_left"] = salvo_left - 1
					entry["salvo_cd"] = _rng.randf_range(0.22, 0.28)
			else:
				entry["drop_cd"] = float(entry["drop_cd"]) - dt
				if float(entry["drop_cd"]) < 0.75 and _is_in_drop_corridor(nxt_pos):
					bay_target = 0.72
				if float(entry["drop_cd"]) <= 0.0 and _is_in_drop_corridor(nxt_pos):
					var tb_pick: DestructibleSundariBuilding = _find_bombing_target_below(nxt_pos, bomber.velocity_world)
					entry["target_building"] = tb_pick
					_drop_bomb_from_bomber(bomber, tb_pick, 0.0)
					# Cascading 3-4 bomb stick! (1 dropped now + 2..3 remaining)
					entry["salvo_left"] = _rng.randi_range(2, 3)
					entry["salvo_cd"] = _rng.randf_range(0.22, 0.28)
					entry["drop_cd"] = _rng.randf_range(4.4, 7.2)
					bay_target = 1.0

		var cur_bay: float = lerpf(float(entry["bay_glow"]), bay_target, clampf(dt * 8.0, 0.0, 1.0))
		entry["bay_glow"] = cur_bay
		var bay_n: Node3D = entry.get("bay_node", null) as Node3D
		if bay_n != null and is_instance_valid(bay_n):
			if cur_bay > 0.04:
				bay_n.visible = true
				var b_sc: float = lerpf(3.2, 7.4, cur_bay)
				bay_n.scale = Vector3(b_sc, b_sc, 1.0)
				(entry["bay_mat"] as ShaderMaterial).set_shader_parameter("fade", cur_bay)
			else:
				bay_n.visible = false

	# 3. Gravity-accelerated falling proton bombs -> direct Destructible Sundari Tower impacts OR ground mushrooms!
	for b in _bomb_pool:
		if not bool(b["active"]):
			continue
		var vel: Vector3 = b["vel"] as Vector3
		var prev_pos: Vector3 = b["pos"] as Vector3
		vel.y -= BOMB_GRAVITY * dt
		var pos: Vector3 = prev_pos + vel * dt
		b["vel"] = vel
		b["pos"] = pos
		b["age"] = float(b["age"]) + dt
		var bnode: Node3D = b["root"] as Node3D

		var hit_b: DestructibleSundariBuilding = _check_bomb_hits_building(prev_pos, pos)
		if hit_b != null:
			b["active"] = false
			bnode.visible = false
			var imp_n: Vector3 = (-vel).normalized() if vel.length_squared() > 0.01 else Vector3.UP
			hit_b.apply_hit_at(74.0, false, pos, imp_n)
			_play_sfx_3d_safe(pos, "exp_fighter", -3.0, 1100.0)
		elif pos.y <= BOMB_DETONATE_Y:
			b["active"] = false
			bnode.visible = false
			var det_p := Vector3(pos.x, GROUND_Y + 0.5, pos.z)
			_apply_splash_to_buildings(det_p, 72.0, 44.0)
			_spawn_mushroom_explosion(det_p, _rng.randf_range(1.28, 1.78), 0.0, true)
		else:
			_orient_bomb_node(bnode, pos, vel)

	# 4. Update all Destructible Sundari Buildings (Stage 1 damage smoke -> Stage 2 topple -> Stage 3 smoldering crater)
	for db in _destructible_buildings:
		if db != null and is_instance_valid(db):
			db.step_building(dt)

	# 5. Update flying beveled concrete slabs & steel girders physics pool
	for d in _debris_pool:
		if not bool(d["active"]):
			continue
		var age_d: float = float(d["age"]) + dt
		d["age"] = age_d
		var life_d: float = float(d["life"])
		var dn: Node3D = d["node"] as Node3D
		if age_d >= life_d:
			d["active"] = false
			dn.visible = false
			continue
		var dv: Vector3 = d["vel"] as Vector3
		dv.y -= 46.0 * dt
		dv *= maxf(0.0, 1.0 - dt * 0.14)
		var dp: Vector3 = (d["pos"] as Vector3) + dv * dt
		var fy: float = float(d["floor_y"])
		if dp.y < fy + 1.2:
			dp.y = fy + 1.2
			dv.y = absf(dv.y) * 0.24
			dv.x *= 0.62
			dv.z *= 0.62
		var drot: Vector3 = (d["rot"] as Vector3) + (d["ang_vel"] as Vector3) * dt
		d["vel"] = dv
		d["pos"] = dp
		d["rot"] = drot
		dn.position = dp
		dn.rotation = drot
		var shrink_u: float = clampf((age_d - (life_d - 0.85)) / 0.85, 0.0, 1.0)
		dn.scale = (d["base_scale"] as Vector3) * (1.0 - shrink_u * 0.92)

	# 6. Update building collapse pyroclastic shockwave dust rings & transient orange OmniLights
	for sr in _collapse_shock_pool:
		if not bool(sr["active"]):
			continue
		var age_s: float = float(sr["age"]) + dt
		sr["age"] = age_s
		var dur_s: float = maxf(0.2, float(sr["dur"]))
		var u_s: float = age_s / dur_s
		var rn: MeshInstance3D = sr["node"] as MeshInstance3D
		if u_s >= 1.0:
			sr["active"] = false
			rn.visible = false
		else:
			var rr: float = lerpf(float(sr["r0"]), float(sr["r1"]), pow(u_s, 0.56))
			rn.scale = Vector3(rr, 1.0, rr)
			(sr["mat"] as ShaderMaterial).set_shader_parameter("progress", u_s)

	for lt in _collapse_light_pool:
		if not bool(lt["active"]):
			continue
		var age_l: float = float(lt["age"]) + dt
		lt["age"] = age_l
		var dur_l: float = maxf(0.15, float(lt["dur"]))
		var u_l: float = age_l / dur_l
		var omni: OmniLight3D = lt["light"] as OmniLight3D
		if u_l >= 1.0:
			lt["active"] = false
			omni.light_energy = 0.0
		else:
			var flicker: float = 0.88 + 0.12 * sin(age_l * 24.0)
			omni.light_energy = float(lt["peak_energy"]) * pow(1.0 - u_l, 1.65) * flicker

	# 7. Update all active pooled multi-puff mushroom explosions
	for slot in _explosion_pool:
		if bool(slot["active"]):
			_update_explosion_slot(slot, dt)


func _is_in_drop_corridor(pos: Vector3) -> bool:
	var dx: float = pos.x - SUNDARI_CENTER.x
	var dz: float = pos.z - SUNDARI_CENTER.z
	return (dx * dx + dz * dz) <= (1250.0 * 1250.0) and pos.z > -3100.0 and pos.z < -520.0


func _find_bombing_target_below(bomber_pos: Vector3, bomber_vel: Vector3) -> DestructibleSundariBuilding:
	# Predict rough ballistic impact zone (~2.2s forward) & pick nearest alive Sundari tower within reach!
	var pred_xz := Vector2(bomber_pos.x + bomber_vel.x * 1.1, bomber_pos.z + bomber_vel.z * 1.1)
	var best_b: DestructibleSundariBuilding = null
	var best_d: float = 340.0
	for db in _destructible_buildings:
		if db == null or not is_instance_valid(db) or not db.alive:
			continue
		var d: float = pred_xz.distance_to(Vector2(db.base_pos.x, db.base_pos.z))
		if d < best_d:
			best_d = d
			best_b = db
	return best_b


func _check_bomb_hits_building(prev_pos: Vector3, cur_pos: Vector3) -> DestructibleSundariBuilding:
	for db in _destructible_buildings:
		if db == null or not is_instance_valid(db) or not db.alive:
			continue
		var dx: float = cur_pos.x - db.base_pos.x
		var dz: float = cur_pos.z - db.base_pos.z
		var rad: float = db.hit_radius + 12.0
		if (dx * dx + dz * dz) <= rad * rad:
			var top_y: float = db.get_top_world_y() + 8.0
			if cur_pos.y <= top_y and prev_pos.y >= db.base_pos.y - 10.0:
				return db
	return null


func _apply_splash_to_buildings(blast_pos: Vector3, splash_rad: float, splash_dmg: float) -> void:
	var r2: float = splash_rad * splash_rad
	for db in _destructible_buildings:
		if db == null or not is_instance_valid(db) or not db.alive:
			continue
		var dx: float = blast_pos.x - db.base_pos.x
		var dz: float = blast_pos.z - db.base_pos.z
		var d2: float = dx * dx + dz * dz
		if d2 <= r2:
			var falloff: float = clampf(1.0 - sqrt(d2) / splash_rad, 0.35, 1.0)
			db.apply_hit_at(splash_dmg * falloff, false, Vector3(db.base_pos.x, db.base_pos.y + db.tower_height * 0.28, db.base_pos.z), Vector3.UP)


func _drop_bomb_from_bomber(bomber: AiSquadronShip, target_b: DestructibleSundariBuilding = null, pre_fall_sec: float = 0.0) -> bool:
	var origin: Vector3 = bomber.position - Vector3(0.0, 5.2, 0.0)
	var init_vel: Vector3
	if target_b != null and is_instance_valid(target_b) and target_b.alive:
		# Aim ballistic release smoothly onto the targeted Sundari tower below the bomber's circle!
		var aim_pt := Vector3(
			target_b.base_pos.x + _rng.randf_range(-target_b.half_w * 0.45, target_b.half_w * 0.45),
			target_b.base_pos.y + target_b.tower_height * _rng.randf_range(0.55, 0.92),
			target_b.base_pos.z + _rng.randf_range(-target_b.half_d * 0.45, target_b.half_d * 0.45)
		)
		var drop_h: float = maxf(24.0, origin.y - aim_pt.y)
		var vy0: float = -34.0
		# Solve 0.5*g*t^2 + |vy0|*t - drop_h = 0 for accurate fall time t
		var disc: float = vy0 * vy0 + 2.0 * BOMB_GRAVITY * drop_h
		var t_fall: float = maxf(0.45, (-absf(vy0) + sqrt(disc)) / BOMB_GRAVITY)
		var req_vx: float = clampf((aim_pt.x - origin.x) / t_fall, -110.0, 110.0)
		var req_vz: float = clampf((aim_pt.z - origin.z) / t_fall, -110.0, 110.0)
		init_vel = Vector3(req_vx, vy0, req_vz)
	else:
		init_vel = bomber.velocity_world * 0.54 + Vector3(_rng.randf_range(-6.5, 6.5), -32.0, _rng.randf_range(-6.5, 6.5))
	return _spawn_falling_bomb(origin, init_vel, pre_fall_sec)


# ---------------------------------------------------------------------------
# 6. PUBLIC QUERY & DEMO / SELFTEST HELPERS
# ---------------------------------------------------------------------------
func get_bomber_units() -> Array:
	return _bomber_units


func get_destructible_buildings() -> Array:
	return _destructible_buildings


func get_active_explosion_count() -> int:
	var cnt: int = 0
	for slot in _explosion_pool:
		if bool(slot["active"]):
			cnt += 1
	return cnt


func get_orbital_isd_count() -> int:
	return _orbital_isds.size()


func get_orbital_shot_count() -> int:
	return _orbital_shot_count


func damage_destructible_building(index: int, dmg: float, hit_pos: Vector3 = Vector3.ZERO) -> bool:
	if _destructible_buildings.is_empty():
		return false
	var idx: int = clampi(index, 0, _destructible_buildings.size() - 1)
	var b: DestructibleSundariBuilding = _destructible_buildings[idx]
	if b == null or not is_instance_valid(b) or not b.alive:
		return false
	var hp_pt: Vector3 = hit_pos
	if hp_pt == Vector3.ZERO:
		hp_pt = b.base_pos + Vector3(0.0, b.tower_height * 0.58, b.half_d * 0.85)
	b.apply_hit_at(dmg, true, hp_pt, Vector3.UP)
	return true


func trigger_demo_destruction(index: int) -> bool:
	if _destructible_buildings.is_empty():
		return false
	var idx: int = clampi(index, 0, _destructible_buildings.size() - 1)
	var b: DestructibleSundariBuilding = _destructible_buildings[idx]
	if b == null or not is_instance_valid(b):
		return false
	if b.alive:
		var hit_w: Vector3 = b.base_pos + Vector3(0.0, b.tower_height * 0.54, b.half_d * 0.85)
		b.apply_hit_at(b.max_hp + 50.0, true, hit_w, Vector3.UP)
		return true
	return false


func get_debug_state() -> Dictionary:
	var circling_alive: int = 0
	for entry in _bomber_entries:
		var bm: AiSquadronShip = entry.get("unit", null) as AiSquadronShip
		if bm != null and is_instance_valid(bm) and bm.alive:
			circling_alive += 1
	var intact_n: int = 0
	var damaged_n: int = 0
	var collapsing_n: int = 0
	var collapsed_n: int = 0
	for db in _destructible_buildings:
		if db == null or not is_instance_valid(db):
			continue
		if db.state == DestructibleSundariBuilding.STATE_INTACT:
			intact_n += 1
		elif db.state == DestructibleSundariBuilding.STATE_DAMAGED:
			damaged_n += 1
		elif db.state == DestructibleSundariBuilding.STATE_COLLAPSING:
			collapsing_n += 1
		else:
			collapsed_n += 1
	var active_bombs: int = 0
	for bp in _bomb_pool:
		if bool(bp["active"]):
			active_bombs += 1
	return {
		"circling_bombers": circling_alive,
		"total_bombers": _bomber_entries.size(),
		"destructible_total": _destructible_buildings.size(),
		"destructible_intact": intact_n + damaged_n,
		"destructible_damaged": damaged_n,
		"destructible_collapsing": collapsing_n,
		"destructible_collapsed": collapsed_n,
		"active_bombs": active_bombs,
		"orbital_shots": _orbital_shot_count,
	}


func force_trigger_bomb_drop() -> int:
	if not _is_setup:
		return 0
	var best_bomber: AiSquadronShip = null
	var best_dist: float = 999999.0
	for entry in _bomber_entries:
		var b: AiSquadronShip = entry["unit"] as AiSquadronShip
		if b == null or not is_instance_valid(b) or not b.alive:
			continue
		var d: float = Vector2(b.position.x - SUNDARI_CENTER.x, b.position.z - SUNDARI_CENTER.z).length()
		if d < best_dist:
			best_dist = d
			best_bomber = b
	if best_bomber != null:
		var tgt_b: DestructibleSundariBuilding = _find_bombing_target_below(best_bomber.position, best_bomber.velocity_world)
		var dropped: int = 0
		if _drop_bomb_from_bomber(best_bomber, tgt_b, 0.0):
			dropped += 1
		if _drop_bomb_from_bomber(best_bomber, tgt_b, 0.22):
			dropped += 1
		return maxi(1, dropped)
	var fx: float = _rng.randf_range(-620.0, 620.0)
	var fz: float = SUNDARI_CENTER.z + _rng.randf_range(-580.0, 540.0)
	_spawn_mushroom_explosion(Vector3(fx, GROUND_Y + 0.5, fz), _rng.randf_range(1.45, 1.92), 0.0, true)
	return 1
