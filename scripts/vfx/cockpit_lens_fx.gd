class_name CockpitLensFX
extends CanvasLayer

# GPU shader-based 2D cockpit/camera lens overlay (order42 LensFX parity):
# - Organic teardrop/pear-shaped refractive glass raindrops biased toward outer canopy rim
# - Smooth radial high-speed wind streaks & elliptical canopy condensation mist (no box seams)
# - Electric silver-white glint on Kamino lightning flashes
# - Silky exponential horizontal anamorphic lens flares on explosions, thunder & boost
# Compatible with both Desktop Forward+ and Mobile Vulkan (no hint_screen_texture).
# ZERO trick displays or combo-line overlays. Strictly 7-bit ASCII.

const COCKPIT_RAIN_SHADER := """
shader_type canvas_item;
render_mode blend_mix;

uniform float rain_amount = 0.0;
uniform float speed_factor = 0.0;
uniform float in_cockpit = 0.0;
uniform float lightning_flash = 0.0;
uniform float boost_amount = 0.0;
uniform float sim_time = 0.0;
uniform float aspect = 1.7778;
uniform vec2 flow_offset = vec2(0.0, 0.0);
uniform float radial_phase = 0.0;
uniform vec2 steer_g = vec2(0.0, 0.0);
uniform float steer_roll = 0.0;
uniform vec2 flare_pos = vec2(0.5, 0.48);
uniform vec3 flare_col = vec3(0.52, 0.88, 1.0);
uniform float flare_intensity = 0.0;

float h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

vec2 h22(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.xx + p3.yz) * p3.zy);
}

float h21(vec2 p) {
	p = fract(p * vec2(123.34, 456.21));
	p += dot(p, p + 45.32);
	return fract(p.x * p.y);
}

// Evaluate one tiled layer of organic refractive pear/teardrop water beads + soft wake trail.
// Returns vec4(shade_mask, sheen_mask, spec_mask, trail_mask)
vec4 drop_layer(vec2 uv_a, vec2 uv01, float grid_scale, float time_val, float speed_f, float seed, float rim_bias, vec2 f_off, float r_phase, vec2 s_g, float s_roll) {
	vec2 centered = uv01 - vec2(0.5);
	float dist_c = length(centered * vec2(1.0, 0.92));
	float rim_keep = mix(1.0, smoothstep(0.14, 0.44, dist_c), rim_bias);

	// Combine gravity + radial outward airflow + lateral/vertical steering G-force + tangential roll swirl
	vec2 dir_out = normalize(centered + vec2(0.0001));
	vec2 grav_v = vec2(0.0, mix(0.45, 0.06, clamp(speed_f, 0.0, 1.0)));
	vec2 air_v = dir_out * (speed_f * (0.38 + dist_c * 0.95));
	vec2 steer_v = vec2(-s_g.x * 0.95, s_g.y * 0.85);
	vec2 roll_v = vec2(-centered.y, centered.x) * (s_roll * 0.80);
	vec2 total_flow = grav_v + air_v + steer_v + roll_v;
	float flow_mag = length(total_flow);
	vec2 flow_dir = flow_mag > 0.001 ? (total_flow / flow_mag) : vec2(0.0, 1.0);

	// Monotonically integrated offsets prevent phase-reversal jitter when decelerating or releasing stick
	vec2 st = uv_a * grid_scale;
	vec2 radial_shift = dir_out * (r_phase * (0.14 + dist_c * 0.34));
	vec2 roll_shift = vec2(-centered.y, centered.x) * (s_roll * 0.32);
	vec2 gv_base = st - f_off * (0.55 * (grid_scale / 7.2)) - radial_shift - roll_shift;
	// Add gentle organic per-column wobble
	float col_id = floor(gv_base.x + seed * 17.3);
	float col_phase = h11(col_id * 3.17 + seed) * 6.2831;
	float cell_y_shift = h11(col_id * 7.91 + seed * 2.1) * 4.0;
	vec2 gv_shifted = gv_base + vec2(0.0, cell_y_shift);

	vec2 id = floor(gv_shifted);
	vec2 f = fract(gv_shifted) - vec2(0.5);

	vec2 rnd = h22(id + vec2(seed * 11.7, seed * 23.1));
	if (rnd.x < 0.28) {
		return vec4(0.0);
	}

	// Life cycle fade so drops appear and vanish softly without popping
	float life_t = fract(time_val * (0.10 + rnd.y * 0.16) + rnd.x * 5.3 + col_phase * 0.1);
	float life_fade = smoothstep(0.0, 0.14, life_t) * (1.0 - smoothstep(0.76, 1.0, life_t));

	// Drop position inside cell with soft organic wobble
	float wx = sin(time_val * 1.4 + col_phase + id.y * 2.1) * 0.08 * (1.0 - clamp(speed_f, 0.0, 1.0) * 0.5);
	vec2 dp = (rnd - vec2(0.5)) * 0.42 + vec2(wx, 0.0);
	vec2 q = f - dp;

	// Elongate directly along combined airflow + steering + roll vector
	vec2 up_dir = -flow_dir;
	vec2 side_dir = vec2(-up_dir.y, up_dir.x);
	float along = dot(q, up_dir);
	float across = dot(q, side_dir);

	// Teardrop / pear shape: plump leading head (along < 0), softly tapered trailing tail (along > 0)
	float r_base = mix(0.11, 0.19, rnd.y);
	float flow_k = clamp(flow_mag * 0.72, 0.0, 1.0);
	float stretch = mix(1.18, 2.25, flow_k);
	float taper = 1.0 + clamp(along / max(0.08, r_base * stretch), -0.5, 1.0) * 0.55;
	vec2 pq = vec2(across * taper, along / stretch);
	float d = length(pq);

	// Soft dome body profile
	float body = 1.0 - smoothstep(r_base * 0.62, r_base, d);
	if (body <= 0.001 && along < -r_base) {
		return vec4(0.0);
	}

	// Internal dome normal approximation for physically plausible refraction meniscus
	vec2 n_xy = pq / max(r_base, 0.001);
	float rim_ring = smoothstep(r_base * 0.56, r_base * 0.88, d) * (1.0 - smoothstep(r_base * 0.88, r_base * 1.08, d));
	// Lower-right subtle dark shadow crescent + upper-left bright sky meniscus
	float light_dot = dot(normalize(n_xy + vec2(0.0001)), normalize(vec2(-0.55, -0.78)));
	float dark_crescent = rim_ring * smoothstep(0.05, 0.85, -light_dot) * 0.65;
	float bright_crescent = rim_ring * smoothstep(0.10, 0.90, light_dot) * 0.58;

	// Tiny crisp specular highlight on upper-left quadrant of droplet
	vec2 sp_off = pq - vec2(-r_base * 0.28, -r_base * 0.22);
	float spec = exp(-dot(sp_off, sp_off) / max(0.00012, r_base * r_base * 0.045));

	// Soft lower internal caustic glow (sky light exiting bottom of water bead)
	vec2 ca_off = pq - vec2(r_base * 0.14, r_base * 0.30);
	float caustic = exp(-dot(ca_off, ca_off) / max(0.0005, r_base * r_base * 0.30)) * body * 0.35;

	// Soft tapered wet moisture wake trail behind the drop (zero hard sticks!)
	float trail_len = mix(0.16, 0.50, flow_k) * (0.65 + 0.55 * rnd.y);
	float trail_along = smoothstep(0.0, r_base * 0.55, along) * (1.0 - smoothstep(r_base * 0.55, trail_len, along));
	float trail_w = r_base * mix(0.36, 0.14, clamp(along / max(0.05, trail_len), 0.0, 1.0));
	float trail_x = exp(- (across * across) / max(0.00025, trail_w * trail_w));
	// Break trail softly into micro-beads
	float bead_mod = 0.45 + 0.55 * smoothstep(0.25, 0.85, sin(along * 46.0 + rnd.x * 12.0));
	float trail = trail_along * trail_x * bead_mod * (0.42 + 0.52 * flow_k);

	float mask = rim_keep * life_fade;
	float shade = (body * 0.17 + dark_crescent * 0.54) * mask;
	float sheen = (body * 0.13 + bright_crescent * 0.62 + caustic) * mask;
	float spec_o = (spec * 0.85 + bright_crescent * 0.32) * mask;
	return vec4(shade, sheen, spec_o, trail * mask * 0.52);
}

// Soft radial high-speed wind-sheared rain streaks radiating from steering-shifted vanishing point
float radial_streak_layer(vec2 uv01, float r_phase, float speed_f, vec2 s_g) {
	if (speed_f <= 0.04) {
		return 0.0;
	}
	vec2 vp_shift = vec2(s_g.x * 0.14, -s_g.y * 0.11);
	vec2 p = (uv01 - (vec2(0.5) + vp_shift)) * vec2(aspect, 1.0);
	float r = length(p);
	float ang = (atan(p.y, p.x) + 3.14159265) / 6.28318530;
	float sectors = 58.0;
	float s_id = floor(ang * sectors);
	float s_f = abs(fract(ang * sectors) - 0.5);
	float rnd = h11(s_id * 13.7 + 2.3);
	if (rnd < 0.52) {
		return 0.0;
	}
	float line_w = mix(0.045, 0.085, h11(s_id * 5.3));
	float across = 1.0 - smoothstep(line_w * 0.2, line_w, s_f);
	float radial_coord = r * (3.2 + rnd * 2.0) - r_phase * (1.8 + rnd * 0.8) + rnd * 9.0;
	float seg_id = floor(radial_coord);
	float seg_f = fract(radial_coord);
	float active = step(0.62, h21(vec2(s_id, seg_id)));
	float along = smoothstep(0.0, 0.12, seg_f) * (1.0 - smoothstep(0.45, 0.96, seg_f));
	float rim_env = smoothstep(0.24, 0.72, r) * (1.0 - smoothstep(0.95, 1.24, r));
	return across * along * active * rim_env * clamp(speed_f, 0.0, 1.2);
}

void fragment() {
	vec2 uv01 = UV;
	vec2 uv_a = vec2(uv01.x * aspect, uv01.y);
	vec2 p = (uv01 - vec2(0.5)) * vec2(aspect, 1.0);
	float r_ell = length((uv01 - vec2(0.5)) * vec2(1.06, 1.24));

	vec3 accum_col = vec3(0.0);
	float accum_a = 0.0;

	// 1. Smooth elliptical cockpit canopy condensation mist (ZERO hard box borders!)
	if (rain_amount > 0.01 && in_cockpit > 0.01) {
		float edge_mist = smoothstep(0.38, 0.84, r_ell);
		float n_mist = 0.78 + 0.22 * sin(uv_a.x * 11.0 + sim_time * 0.25) * cos(uv_a.y * 9.0 - sim_time * 0.18);
		float mist_a = edge_mist * n_mist * rain_amount * in_cockpit * (0.20 + lightning_flash * 0.08);
		vec3 mist_col = mix(vec3(0.26, 0.42, 0.58), vec3(0.62, 0.78, 0.95), lightning_flash * 0.65);
		accum_col = mist_col * mist_a;
		accum_a = mist_a;
	}

	// 2. Three multi-scale organic glass raindrop layers + soft radial wind streaks
	if (rain_amount > 0.01) {
		float ck_mul = mix(0.72, 1.0, in_cockpit);
		vec4 d1 = drop_layer(uv_a, uv01, 7.2, sim_time, speed_factor, 1.0, 0.82, flow_offset, radial_phase, steer_g, steer_roll);
		vec4 d2 = drop_layer(uv_a, uv01, 9.4, sim_time * 1.18 + 3.1, speed_factor * 1.05, 2.0, 0.68, flow_offset * 1.12, radial_phase * 1.08, steer_g, steer_roll);
		vec4 d3 = drop_layer(uv_a, uv01, 15.8, sim_time * 0.92 + 7.4, speed_factor * 0.85, 3.0, 0.55, flow_offset * 0.88, radial_phase * 0.82, steer_g, steer_roll);

		float shade = (d1.x * 0.95 + d2.x * 0.72 + d3.x * 0.48) * rain_amount * ck_mul;
		float sheen = (d1.y * 0.92 + d2.y * 0.72 + d3.y * 0.48) * rain_amount * ck_mul;
		float spec = (d1.z * 1.0 + d2.z * 0.75 + d3.z * 0.52) * rain_amount * ck_mul;
		float trail = (d1.w * 0.90 + d2.w * 0.65 + d3.w * 0.40) * rain_amount * ck_mul;

		float r_streak = radial_streak_layer(uv01, radial_phase, speed_factor, steer_g) * rain_amount * ck_mul * 0.24;

		// Composite refractive dark crescent shadow + cool translucent glass bead + crisp specular glint
		vec3 dark_tint = vec3(0.03, 0.07, 0.14);
		vec3 water_tint = mix(vec3(0.42, 0.64, 0.84), vec3(0.76, 0.90, 1.0), lightning_flash * 0.65);
		vec3 spec_tint = mix(vec3(0.84, 0.94, 1.0), vec3(1.0, 1.0, 1.0), lightning_flash);

		float sh_a = clamp(shade * 0.48, 0.0, 0.36);
		accum_col = mix(accum_col, dark_tint * sh_a, sh_a);
		accum_a = clamp(accum_a + sh_a * (1.0 - accum_a), 0.0, 1.0);

		float wt_a = clamp(sheen * 0.38 + trail * 0.28 + r_streak * 0.65, 0.0, 0.42);
		accum_col += water_tint * wt_a;
		accum_a = clamp(accum_a + wt_a * (1.0 - accum_a), 0.0, 1.0);

		float sp_a = clamp(spec * (0.48 + lightning_flash * 0.42), 0.0, 0.78);
		accum_col += spec_tint * sp_a;
		accum_a = clamp(accum_a + sp_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// 3. Smooth radial cyan-blue peripheral boost slipstream (zero box edges!)
	if (boost_amount > 0.01) {
		float b_edge = smoothstep(0.42, 0.92, r_ell);
		float b_streak = radial_streak_layer(uv01, radial_phase * 1.45, 1.15, steer_g) * 0.34;
		float b_a = (b_edge * 0.12 + b_streak * 0.18) * boost_amount;
		accum_col += vec3(0.28, 0.80, 1.0) * b_a;
		accum_a = clamp(accum_a + b_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// 4. Silky horizontal anamorphic lens flare + soft bloom halo
	if (flare_intensity > 0.002) {
		vec2 fp = (uv01 - flare_pos) * vec2(aspect, 1.0);
		float streak = exp(-abs(fp.y) * 72.0) * exp(-abs(fp.x) * 3.4);
		float core_h = exp(-dot(fp, fp) * 28.0);
		float halo = exp(-dot(fp, fp) * 7.5) * 0.26;
		vec3 f_rgb = flare_col * (streak * 0.72 + halo) + vec3(1.0, 0.98, 0.94) * (core_h * 0.82 + streak * 0.25);
		float f_a = clamp((streak * 0.46 + core_h * 0.44 + halo * 0.32) * flare_intensity, 0.0, 0.68);
		accum_col += f_rgb * flare_intensity * 0.62;
		accum_a = clamp(accum_a + f_a * (1.0 - accum_a), 0.0, 1.0);
	}

	// Convert accumulated premultiplied RGB safely to straight alpha for blend_mix
	vec3 out_rgb = accum_a > 0.001 ? clamp(accum_col / accum_a, vec3(0.0), vec3(1.0)) : vec3(0.0);
	COLOR = vec4(out_rgb, clamp(accum_a, 0.0, 0.86));
}
"""

var _rect: ColorRect = null
var _mat: ShaderMaterial = null
var _flares: Array[Dictionary] = []
var _rain_blend: float = 0.0
var _boost_blend: float = 0.0
var _speed: float = 0.0
var _in_cockpit: bool = false
var _lightning_flash: float = 0.0
var _sim_time: float = 0.0
var _steer_vel: Vector2 = Vector2.ZERO
var _steer_roll_s: float = 0.0
var _flow_offset: Vector2 = Vector2.ZERO
var _radial_phase: float = 0.0
var _preview_locked: bool = false

func _ready() -> void:
	layer = 16
	_rect = ColorRect.new()
	_rect.name = "CockpitRainOverlay"
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_rect.color = Color(1.0, 1.0, 1.0, 1.0)
	var sh := Shader.new()
	sh.code = COCKPIT_RAIN_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	_rect.material = _mat
	_rect.visible = false
	add_child(_rect)
	_push_uniforms()

func trigger_flare(col: Color, intensity: float = 0.55, norm_pos: Vector2 = Vector2(0.5, 0.48), life: float = 0.36) -> void:
	if _flares.size() >= 6:
		_flares.remove_at(0)
	_flares.append({
		"col": col,
		"pos": Vector2(clampf(norm_pos.x, 0.05, 0.95), clampf(norm_pos.y, 0.05, 0.95)),
		"intensity": clampf(intensity, 0.0, 1.0),
		"age": 0.0,
		"life": maxf(0.10, life),
	})

func trigger_rain_preview(cockpit_mode: bool = true, lightning: float = 0.65, steer_yaw: float = 0.55, steer_pitch: float = -0.22, steer_roll: float = 0.28) -> void:
	_preview_locked = true
	_in_cockpit = cockpit_mode
	_rain_blend = 0.95
	_boost_blend = 0.25
	_speed = 158.0
	_lightning_flash = clampf(lightning, 0.0, 1.0)
	_steer_vel = Vector2(clampf(steer_yaw, -1.0, 1.0), clampf(steer_pitch, -1.0, 1.0))
	_steer_roll_s = clampf(steer_roll, -1.0, 1.0)
	_flow_offset = Vector2(-_steer_vel.x * 1.2, _steer_vel.y * 0.9 + 0.35)
	_radial_phase = 1.85
	_sim_time = 2.4
	_flares.clear()
	trigger_flare(Color(0.52, 0.88, 1.0), 0.36, Vector2(0.54, 0.34), 2.0)
	if _rect != null:
		_rect.visible = true
	_push_uniforms()

func get_rain_physics_state() -> Dictionary:
	return {
		"flow_offset": _flow_offset,
		"radial_phase": _radial_phase,
		"steer_g": _steer_vel,
		"steer_roll": _steer_roll_s,
	}

func _push_uniforms() -> void:
	if _mat == null or _rect == null:
		return
	var vp := get_viewport()
	var sz: Vector2 = vp.get_visible_rect().size if vp != null else Vector2(1600.0, 900.0)
	var asp: float = sz.x / maxf(1.0, sz.y)
	var spd_f: float = clampf((_speed - 25.0) / 145.0, 0.0, 1.25) + _boost_blend * 0.28

	var best_f_inten: float = 0.0
	var best_f_pos: Vector2 = Vector2(0.5, 0.48)
	var best_f_col: Color = Color(0.52, 0.88, 1.0)
	for f in _flares:
		var age: float = float(f["age"])
		var life: float = maxf(0.05, float(f["life"]))
		var k: float = clampf(1.0 - age / life, 0.0, 1.0)
		var eff: float = float(f["intensity"]) * k * k
		if eff > best_f_inten:
			best_f_inten = eff
			best_f_pos = f["pos"]
			best_f_col = f["col"]

	_mat.set_shader_parameter("rain_amount", _rain_blend)
	_mat.set_shader_parameter("speed_factor", minf(spd_f, 1.25))
	_mat.set_shader_parameter("in_cockpit", 1.0 if _in_cockpit else 0.0)
	_mat.set_shader_parameter("lightning_flash", _lightning_flash)
	_mat.set_shader_parameter("boost_amount", _boost_blend)
	_mat.set_shader_parameter("sim_time", _sim_time)
	_mat.set_shader_parameter("aspect", asp)
	_mat.set_shader_parameter("flow_offset", _flow_offset)
	_mat.set_shader_parameter("radial_phase", _radial_phase)
	_mat.set_shader_parameter("steer_g", _steer_vel)
	_mat.set_shader_parameter("steer_roll", _steer_roll_s)
	_mat.set_shader_parameter("flare_pos", best_f_pos)
	_mat.set_shader_parameter("flare_col", Vector3(best_f_col.r, best_f_col.g, best_f_col.b))
	_mat.set_shader_parameter("flare_intensity", best_f_inten)

	_rect.visible = (_rain_blend > 0.01) or (_boost_blend > 0.01) or (best_f_inten > 0.004)

func update_state(delta: float, rain_target: float, spray_target: float, speed_val: float, in_cockpit: bool, lightning_flash: float = 0.0, boosting: bool = false, steer_yaw: float = 0.0, steer_pitch: float = 0.0, steer_roll: float = 0.0) -> void:
	if _preview_locked:
		_push_uniforms()
		return
	var dt: float = minf(delta, 0.05)
	_sim_time += dt
	_speed = speed_val
	_in_cockpit = in_cockpit
	_lightning_flash = clampf(lightning_flash, 0.0, 1.0)
	var tgt: float = clampf(maxf(rain_target, spray_target * 1.15), 0.0, 1.0)
	var r_rate: float = 3.6 if tgt > _rain_blend else 2.2
	_rain_blend = lerpf(_rain_blend, tgt, 1.0 - exp(-r_rate * dt))
	var b_tgt: float = 1.0 if boosting else 0.0
	_boost_blend = lerpf(_boost_blend, b_tgt, 1.0 - exp(-6.0 * dt))

	var s_k: float = 1.0 - exp(-8.5 * dt)
	_steer_vel.x = lerpf(_steer_vel.x, clampf(steer_yaw, -1.0, 1.0), s_k)
	_steer_vel.y = lerpf(_steer_vel.y, clampf(steer_pitch, -1.0, 1.0), s_k)
	_steer_roll_s = lerpf(_steer_roll_s, clampf(steer_roll, -1.0, 1.0), s_k)

	var spd_f: float = clampf((_speed - 25.0) / 145.0, 0.0, 1.25) + (0.28 if boosting else 0.0)
	_radial_phase += dt * (0.28 + spd_f * 1.45)
	_flow_offset.x += (-_steer_vel.x * 1.45 - _steer_roll_s * 0.55) * dt * (0.55 + minf(spd_f, 1.25) * 0.75)
	_flow_offset.y += (0.24 * (1.0 - minf(spd_f, 1.0) * 0.55) + _steer_vel.y * 1.25) * dt

	for fi in range(_flares.size() - 1, -1, -1):
		_flares[fi]["age"] = float(_flares[fi]["age"]) + dt
		if float(_flares[fi]["age"]) >= float(_flares[fi]["life"]):
			_flares.remove_at(fi)

	_push_uniforms()
