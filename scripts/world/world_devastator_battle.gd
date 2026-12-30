extends Node3D

# Battle of Calamari: World Devastators Orchestrator (Omega Squadrons v0.20.0).
# - Clean sunlit Mon Calamari open ocean theater showcasing 3 colossal Imperial World Devastators
#   (Silencer-7, Silencer-4, Silencer-9) advancing across rolling turquoise-azure waves with
#   downward-pointing glowing Molecular Furnace maws churning the sea.
# - Exact 3-Stage Takedown Mechanic on every World Devastator:
#     Stage 1: Destroy Top Dorsal Shield Generator (feet are shielded while it stands).
#     Stage 2: Destroy 2 of the 4 Lower Clawed Foot Drive Joints (unlocked once shield drops).
#     Stage 3: True 3D rigid-body hinge-axis topple pivoting over the exact line connecting
#              the 2 remaining intact thruster feet, slamming the broken side into the ocean
#              with multi-tier 3D water geysers, tsunami shockwaves, steam clouds, and
#              cascading Molecular Furnace chain explosions!
# - Heavy green turbolaser batteries & periodic TIE/D Droid factory launches.
# Strictly 7-bit ASCII.

signal notice_requested(msg: String, col: Color, dur: float)
signal ticket_delta_requested(team: String, delta_val: int)
signal spawn_tie_droid_requested(spawn_pos: Vector3, heading_dir: Vector3)

const DEVASTATOR_GLB := "res://assets/env/world_devastator.glb"
const WATER_Y: float = -175.0
const FOOT_WATERLINE_Y_NORM: float = -0.282

const HULL_SHIELD_OVERLAY_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 shield_col : source_color = vec3(0.22, 0.72, 1.0);
uniform float shield_strength = 1.0;
uniform float hit_flash = 0.0;
uniform float hex_scale = 0.08;
uniform float skin_offset = 0.10;
uniform vec3 hit_pos_world = vec3(0.0, 0.0, 0.0);
uniform float has_hit_pos = 0.0;
uniform float hit_wave_radius = 115.0;

varying vec3 v_surf_pos;
varying vec3 v_surf_nrm;
varying vec3 v_world_pos;

float hex_edge(vec2 p) {
	vec2 r = vec2(1.0, 1.7320508);
	vec2 h = r * 0.5;
	vec2 a = mod(p, r) - h;
	vec2 b = mod(p - h, r) - h;
	vec2 gv = dot(a, a) < dot(b, b) ? a : b;
	vec2 ap = abs(gv);
	float d = max(dot(ap, vec2(0.5, 0.8660254)), ap.x);
	return smoothstep(0.41, 0.485, d);
}

float tri_hex(vec3 p, vec3 n) {
	vec3 w = pow(abs(normalize(n + vec3(0.0001))), vec3(4.0));
	w /= max(w.x + w.y + w.z, 0.0001);
	return hex_edge(p.zy) * w.x + hex_edge(p.xz) * w.y + hex_edge(p.xy) * w.z;
}

void vertex() {
	float sx = max(length(MODEL_MATRIX[0].xyz), 0.0001);
	float sy = max(length(MODEL_MATRIX[1].xyz), 0.0001);
	float sz = max(length(MODEL_MATRIX[2].xyz), 0.0001);
	vec3 w_norm = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
	float n_scale = max(length(w_norm), 0.0001);
	float local_push = clamp(skin_offset / n_scale, 0.00008, 0.06);
	VERTEX += NORMAL * local_push;
	v_surf_pos = VERTEX * vec3(sx, sy, sz);
	v_surf_nrm = normalize(NORMAL);
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	if (shield_strength <= 0.01 && hit_flash <= 0.01) {
		discard;
	}
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float fres = pow(1.0 - ndv, 3.2);
	float hex_l = tri_hex(v_surf_pos * hex_scale, v_surf_nrm);
	float scan = 0.84 + 0.16 * sin(v_surf_pos.y * 0.10 - TIME * 2.2 + v_surf_pos.z * 0.04);
	float ambient_rim = fres * 0.22 * shield_strength * (0.76 + 0.64 * hex_l) * scan;

	float hit_e = 0.0;
	if (hit_flash > 0.005) {
		float hit_prog = clamp(1.0 - hit_flash, 0.0, 1.0);
		float r_norm = length(v_world_pos - hit_pos_world) / max(hit_wave_radius, 1.0);
		float wave_r = mix(0.08, 1.28, pow(hit_prog, 0.72));
		float wave_band = exp(-pow((r_norm - wave_r) / 0.22, 2.0));
		float spot = exp(-r_norm * r_norm * 3.6) * hit_flash;
		float local_rip = (wave_band * 1.55 + spot * 1.35) * (0.34 + 0.88 * hex_l) * hit_flash;
		float hull_surge = hit_flash * (0.14 + 0.62 * fres + 0.56 * hex_l * (0.32 + 0.68 * fres));
		hit_e = mix(hull_surge * 1.25, hull_surge * 0.62 + local_rip * 1.38, has_hit_pos);
	}

	float total_e = ambient_rim + hit_e;
	if (total_e < 0.004) {
		discard;
	}
	vec3 hot_col = mix(shield_col, vec3(0.88, 0.98, 1.0), clamp(hex_l * 0.36 + hit_flash * 0.45 + fres * 0.24, 0.0, 0.88));
	ALBEDO = hot_col * total_e * (1.75 + hit_flash * 2.05);
	ALPHA = clamp(total_e * 1.15, 0.0, 0.90);
}
"""

const FURNACE_MAW_VORTEX_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 furnace_col : source_color = vec3(1.0, 0.44, 0.08);
uniform vec3 mist_col : source_color = vec3(0.42, 0.86, 0.98);
uniform float intensity = 1.0;

void fragment() {
	float v = clamp(UV.y, 0.0, 1.0);
	float swirl = 0.52 + 0.48 * sin(UV.x * 25.1327 + v * 10.0 - TIME * 5.2);
	float streak = 0.50 + 0.50 * sin(UV.x * 50.2654 - v * 16.0 - TIME * 7.8);
	float edge = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 0.72);
	float top_fade = smoothstep(0.0, 0.14, v) * (1.0 - smoothstep(0.78, 1.0, v));
	vec3 col = mix(furnace_col * 2.5, mist_col * 1.25, smoothstep(0.18, 0.88, v));
	float a = clamp((0.20 + swirl * 0.34 + streak * 0.24) * (0.45 + edge * 0.55) * top_fade * 0.58 * intensity, 0.0, 0.80);
	ALBEDO = col * intensity;
	ALPHA = a;
}
"""

const MAW_MIST_CURTAIN_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;
uniform vec3 mist_col : source_color = vec3(0.76, 0.94, 1.0);
uniform vec3 glow_col : source_color = vec3(1.0, 0.52, 0.16);
uniform float intensity = 1.0;
uniform float seed = 0.0;

varying float v_h;
varying float v_ang;

void vertex() {
	float h_norm = clamp(VERTEX.y + 0.5, 0.0, 1.0);
	float ang = atan(VERTEX.z, VERTEX.x);
	float flute = sin(ang * 7.0 + h_norm * 5.5 - TIME * 3.8 + seed) * 0.08
		+ cos(ang * 13.0 - h_norm * 7.0 - TIME * 5.4 + seed * 1.7) * 0.05;
	float pinch = mix(1.18, 0.62, pow(h_norm, 0.75));
	VERTEX.x *= pinch + flute;
	VERTEX.z *= pinch + flute;
	v_h = h_norm;
	v_ang = ang;
}

void fragment() {
	if (intensity <= 0.01) {
		discard;
	}
	float s1 = 0.5 + 0.5 * sin(v_ang * 9.0 + v_h * 11.0 - TIME * 6.2 + seed);
	float s2 = 0.5 + 0.5 * sin(v_ang * 17.0 - v_h * 16.0 - TIME * 8.6 + seed * 1.3);
	float ribbon = smoothstep(0.24, 0.88, s1 * 0.62 + s2 * 0.38);
	float v_mask = smoothstep(0.0, 0.16, v_h) * (1.0 - smoothstep(0.68, 1.0, v_h));
	float rim = 0.45 + 0.55 * pow(1.0 - clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0), 0.7);
	vec3 col = mix(mist_col, glow_col * 1.35, smoothstep(0.45, 0.95, v_h) * 0.55);
	float a = clamp(ribbon * v_mask * rim * 0.44 * intensity, 0.0, 0.62);
	if (a < 0.01) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const WATER_CHURN_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 foam_col : source_color = vec3(0.94, 0.99, 1.0);
uniform vec3 turq_col : source_color = vec3(0.18, 0.78, 0.90);
uniform vec3 molten_col : source_color = vec3(1.0, 0.44, 0.08);
uniform float intensity = 1.0;
uniform float molten_glow = 1.0;
uniform float seed = 0.0;

varying vec2 v_uv;

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float swell = sin(wp.x * 0.042 + TIME * 1.25 + seed) * 0.55
		+ cos(wp.z * 0.068 - TIME * 1.55 + seed * 1.4) * 0.38;
	VERTEX.y += swell;
	v_uv = UV;
}

void fragment() {
	if (intensity <= 0.01) {
		discard;
	}
	vec2 p = v_uv * 2.0 - 1.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float turb = 0.5 + 0.5 * sin(ang * 8.0 + r * 14.0 - TIME * 3.4 + seed)
		* cos(ang * 5.0 - r * 10.0 + TIME * 2.6);
	float wave_in = 0.5 + 0.5 * sin(r * 26.0 + TIME * 5.4 + turb * 3.2);
	float wave_out = 0.5 + 0.5 * sin(r * 16.0 - TIME * 3.8 - ang * 3.0 + seed);
	float rings = smoothstep(0.28, 0.90, wave_in * 0.58 + wave_out * 0.42);
	float core_boil = exp(-r * r * 5.8);
	float outer_fade = 1.0 - smoothstep(0.62, 1.0, r);
	float rim_foam = smoothstep(0.16, 0.46, r) * (1.0 - smoothstep(0.66, 0.96, r)) * (0.45 + 0.55 * rings);
	float spray_mask = clamp((core_boil * 0.85 + rim_foam * 0.92 + turb * 0.24 * outer_fade) * outer_fade, 0.0, 1.0);
	vec3 water_c = mix(turq_col, foam_col, clamp(rings * 0.68 + core_boil * 0.32, 0.0, 1.0));
	vec3 col = mix(water_c, molten_col * 1.95, clamp(core_boil * 0.82 * molten_glow, 0.0, 0.86));
	float a = clamp(spray_mask * 0.78 * intensity, 0.0, 0.86);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const WATER_WAKE_RING_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 foam_col : source_color = vec3(0.93, 0.99, 1.0);
uniform vec3 turq_col : source_color = vec3(0.20, 0.80, 0.92);
uniform vec3 heat_col : source_color = vec3(1.0, 0.54, 0.16);
uniform float intensity = 1.0;
uniform float churn_boost = 1.0;
uniform float seed = 0.0;

varying vec2 v_uv;

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.y += sin(wp.x * 0.045 + TIME * 1.3 + seed) * 0.48
		+ cos(wp.z * 0.072 - TIME * 1.6) * 0.32;
	v_uv = UV;
}

void fragment() {
	if (intensity <= 0.01) {
		discard;
	}
	vec2 p = v_uv * 2.0 - 1.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float ripples = 0.5 + 0.5 * sin(r * 24.0 - TIME * (4.6 + churn_boost * 1.8) + sin(ang * 6.0 + seed) * 1.6);
	float froth = 0.5 + 0.5 * sin(ang * 11.0 + r * 12.0 - TIME * 4.2 + seed * 1.9);
	float inner_ring = smoothstep(0.14, 0.34, r) * (1.0 - smoothstep(0.46, 0.88, r));
	float outer_ring = smoothstep(0.42, 0.66, r) * (1.0 - smoothstep(0.72, 1.0, r)) * ripples;
	float center_wash = exp(-r * r * 7.5);
	float outer_fade = 1.0 - smoothstep(0.68, 1.0, r);
	float mask = clamp((inner_ring * (0.62 + 0.45 * froth) + outer_ring * 0.78 + center_wash * 0.48) * outer_fade, 0.0, 1.0);
	vec3 col = mix(turq_col, foam_col, clamp(ripples * 0.55 + froth * 0.35 + inner_ring * 0.35, 0.0, 1.0));
	col = mix(col, heat_col * 1.45, center_wash * 0.30 * churn_boost);
	float a = clamp(mask * 0.74 * intensity * clamp(0.85 + 0.25 * churn_boost, 0.85, 1.35), 0.0, 0.84);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const WATER_GEYSER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 base_water_col : source_color = vec3(0.24, 0.74, 0.90);
uniform vec3 spray_col : source_color = vec3(0.95, 0.99, 1.0);
uniform vec3 heat_col : source_color = vec3(1.0, 0.52, 0.16);
uniform float life_alpha = 1.0;
uniform float life_prog = 0.0;
uniform float flare_strength = 0.65;
uniform float heat_tint = 0.0;
uniform float seed = 0.0;

varying float v_h;
varying float v_ang;
varying float v_crest;

void vertex() {
	float h_norm = clamp(VERTEX.y + 0.5, 0.0, 1.0);
	float ang = atan(VERTEX.z, VERTEX.x);
	float flute1 = sin(ang * 7.0 + seed + h_norm * 3.2 - TIME * 4.4);
	float flute2 = cos(ang * 13.0 - seed * 1.6 - h_norm * 6.5 - TIME * 6.8);
	float billow = sin(h_norm * 9.0 - TIME * 7.2 + seed) * 0.14;
	float umbrella = pow(h_norm, 1.75) * (flare_strength + life_prog * 0.62);
	float rad_mod = 1.0 + umbrella + (flute1 * 0.18 + flute2 * 0.11 + billow) * (0.28 + 0.72 * h_norm);
	VERTEX.x *= rad_mod;
	VERTEX.z *= rad_mod;
	VERTEX.y += (flute1 * 0.06 + flute2 * 0.04) * h_norm;
	v_h = h_norm;
	v_ang = ang;
	v_crest = clamp(0.5 + 0.35 * flute1 + 0.25 * flute2, 0.0, 1.0);
}

void fragment() {
	if (life_alpha <= 0.01) {
		discard;
	}
	float streak1 = 0.5 + 0.5 * sin(v_ang * 11.0 + v_h * 8.0 - TIME * 8.5 + seed);
	float streak2 = 0.5 + 0.5 * sin(v_ang * 23.0 - v_h * 14.0 - TIME * 11.2 + seed * 2.1);
	float foam = clamp(streak1 * 0.55 + streak2 * 0.45 + v_crest * 0.35 + v_h * 0.42, 0.0, 1.0);
	float base_mask = smoothstep(0.0, 0.10, v_h);
	float top_erode = 1.0 - smoothstep(mix(0.68, 0.38, life_prog), 1.0, v_h);
	float curtain = smoothstep(0.18, 0.82, foam + (1.0 - v_h) * 0.35);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float backlit = 0.84 + 0.34 * pow(1.0 - ndv, 1.8);
	vec3 col = mix(base_water_col, spray_col, clamp(v_h * 0.62 + foam * 0.52, 0.0, 1.0)) * backlit;
	if (heat_tint > 0.01) {
		float h_glow = (1.0 - smoothstep(0.0, 0.58, v_h)) * heat_tint * (1.0 - life_prog * 0.75);
		col = mix(col, heat_col * 1.65, clamp(h_glow, 0.0, 0.68));
	}
	float a = clamp(base_mask * top_erode * curtain * life_alpha * 0.84, 0.0, 0.90);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

const WATER_SHOCKWAVE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 foam_col : source_color = vec3(0.95, 0.99, 1.0);
uniform vec3 turq_col : source_color = vec3(0.22, 0.84, 0.96);
uniform float progress = 0.0;
uniform float life_alpha = 1.0;
uniform float seed = 0.0;

varying vec2 v_uv;

void vertex() {
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.y += sin(wp.x * 0.040 + TIME * 1.2 + seed) * 0.55
		+ cos(wp.z * 0.064 - TIME * 1.5) * 0.38;
	v_uv = UV;
}

void fragment() {
	if (life_alpha <= 0.01) {
		discard;
	}
	vec2 p = v_uv * 2.0 - 1.0;
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float ang = atan(p.y, p.x);
	float wobble = sin(ang * 7.0 + seed) * 0.025 + cos(ang * 13.0 - seed * 1.4) * 0.015;
	float rw = r + wobble;
	float lead_band = exp(-pow((rw - 0.84) / 0.085, 2.0));
	float mid_band = exp(-pow((rw - 0.64) / 0.11, 2.0)) * 0.62;
	float trail_ripples = (0.5 + 0.5 * sin(rw * 42.0 - TIME * 6.5 + wobble * 16.0))
		* smoothstep(0.22, 0.58, rw) * (1.0 - smoothstep(0.82, 0.98, rw)) * 0.42;
	float froth = 0.65 + 0.35 * sin(ang * 19.0 + rw * 18.0 - TIME * 4.5 + seed);
	float outer_cut = 1.0 - smoothstep(0.88, 1.0, rw);
	float mask = clamp((lead_band * 1.15 + mid_band + trail_ripples) * froth * outer_cut, 0.0, 1.0);
	vec3 col = mix(turq_col, foam_col, clamp(lead_band * 0.92 + mid_band * 0.45, 0.0, 1.0));
	float a = clamp(mask * life_alpha * (1.0 - progress * 0.35) * 0.88, 0.0, 0.92);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col * (1.0 + lead_band * 0.22);
	ALPHA = a;
}
"""

const STEAM_PLUME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_back, fog_disabled;

uniform vec3 steam_top_col : source_color = vec3(0.96, 0.99, 1.0);
uniform vec3 steam_shade_col : source_color = vec3(0.46, 0.72, 0.84);
uniform vec3 underglow_col : source_color = vec3(1.0, 0.52, 0.16);
uniform float life_alpha = 1.0;
uniform float life_prog = 0.0;
uniform float heat_glow = 0.0;
uniform float seed = 0.0;

varying vec3 v_world_nrm;
varying float v_puff;

void vertex() {
	vec3 p = normalize(VERTEX + vec3(0.0001));
	float n1 = sin(p.x * 4.2 + seed + TIME * 1.4) * cos(p.y * 4.6 - TIME * 1.8) * sin(p.z * 4.0 + seed * 0.7);
	float n2 = sin(p.x * 8.5 - p.z * 7.8 + TIME * 2.6 + seed * 1.3) * cos(p.y * 7.4 + seed);
	float disp = (n1 * 0.22 + n2 * 0.11) * (0.75 + life_prog * 0.55);
	VERTEX += NORMAL * disp;
	v_world_nrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_puff = clamp(0.5 + n1 * 0.45 + n2 * 0.25, 0.0, 1.0);
}

void fragment() {
	if (life_alpha <= 0.01) {
		discard;
	}
	vec3 wn = normalize(v_world_nrm);
	float sun_lit = clamp(dot(wn, normalize(vec3(-0.34, 0.62, -0.70))) * 0.5 + 0.5, 0.0, 1.0);
	float ndv = clamp(abs(dot(normalize(NORMAL), normalize(VIEW))), 0.0, 1.0);
	float soft_edge = pow(ndv, 1.25);
	vec3 col = mix(steam_shade_col, steam_top_col, clamp(sun_lit * 0.78 + v_puff * 0.28, 0.0, 1.0));
	if (heat_glow > 0.01) {
		float under = clamp(-wn.y * 0.65 + 0.35, 0.0, 1.0) * heat_glow * (1.0 - life_prog * 0.85);
		col = mix(col, underglow_col * 1.55, clamp(under, 0.0, 0.72));
	}
	float a = clamp(soft_edge * (0.58 + 0.34 * v_puff) * life_alpha * 0.76, 0.0, 0.82);
	if (a < 0.015) {
		discard;
	}
	ALBEDO = col;
	ALPHA = a;
}
"""

var _surface_root: Node3D = null
var _vfx: SpaceVFX = null
var _player: Node3D = null
var _ally_units: Array[Node3D] = []
var _enemy_units: Array[Node3D] = []
var _extra_subs: Array = []
var _radar_contacts: Array = []
var _player_faction: String = "alliance"
var _neutral_obs: bool = false
var _is_mobile: bool = false

var devastators: Array[Dictionary] = []
var devastators_destroyed: int = 0
var _water_geysers: Array[Dictionary] = []
var _water_shockwaves: Array[Dictionary] = []
var _steam_clouds: Array[Dictionary] = []
var _shield_shader: Shader = null
var _vortex_shader: Shader = null
var _maw_mist_shader: Shader = null
var _churn_ring_shader: Shader = null
var _wake_ring_shader: Shader = null
var _geyser_shader: Shader = null
var _shockwave_shader: Shader = null
var _steam_shader: Shader = null
var _geyser_core_mesh: CylinderMesh = null
var _geyser_skirt_mesh: CylinderMesh = null
var _shockwave_mesh: PlaneMesh = null
var _steam_sphere_mesh: SphereMesh = null
var _rng := RandomNumberGenerator.new()

func setup(
	surface_root: Node3D,
	vfx: SpaceVFX,
	player_ref: Node3D,
	ally_units: Array[Node3D],
	enemy_units: Array[Node3D],
	extra_subs: Array,
	radar_contacts: Array,
	player_faction: String,
	neutral_obs: bool = false
) -> void:
	_surface_root = surface_root
	_vfx = vfx
	_player = player_ref
	_ally_units = ally_units
	_enemy_units = enemy_units
	_extra_subs = extra_subs
	_radar_contacts = radar_contacts
	_player_faction = player_faction
	_neutral_obs = neutral_obs
	_is_mobile = CinemaFX.is_mobile_gfx()
	_rng.seed = 19981203

	_shield_shader = Shader.new()
	_shield_shader.code = HULL_SHIELD_OVERLAY_SHADER
	_vortex_shader = Shader.new()
	_vortex_shader.code = FURNACE_MAW_VORTEX_SHADER
	_maw_mist_shader = Shader.new()
	_maw_mist_shader.code = MAW_MIST_CURTAIN_SHADER
	_churn_ring_shader = Shader.new()
	_churn_ring_shader.code = WATER_CHURN_RING_SHADER
	_wake_ring_shader = Shader.new()
	_wake_ring_shader.code = WATER_WAKE_RING_SHADER
	_geyser_shader = Shader.new()
	_geyser_shader.code = WATER_GEYSER_SHADER
	_shockwave_shader = Shader.new()
	_shockwave_shader.code = WATER_SHOCKWAVE_SHADER
	_steam_shader = Shader.new()
	_steam_shader.code = STEAM_PLUME_SHADER

	_init_shared_water_meshes()
	_spawn_world_devastators()

func _init_shared_water_meshes() -> void:
	var rad_segs: int = 20 if _is_mobile else 28
	var h_rings: int = 8 if _is_mobile else 14

	_geyser_core_mesh = CylinderMesh.new()
	_geyser_core_mesh.top_radius = 1.0
	_geyser_core_mesh.bottom_radius = 0.54
	_geyser_core_mesh.height = 1.0
	_geyser_core_mesh.radial_segments = rad_segs
	_geyser_core_mesh.rings = h_rings
	_geyser_core_mesh.cap_top = false
	_geyser_core_mesh.cap_bottom = false

	_geyser_skirt_mesh = CylinderMesh.new()
	_geyser_skirt_mesh.top_radius = 1.48
	_geyser_skirt_mesh.bottom_radius = 0.72
	_geyser_skirt_mesh.height = 1.0
	_geyser_skirt_mesh.radial_segments = rad_segs
	_geyser_skirt_mesh.rings = max(6, h_rings - 4)
	_geyser_skirt_mesh.cap_top = false
	_geyser_skirt_mesh.cap_bottom = false

	var sw_sub: int = 8 if _is_mobile else 14
	_shockwave_mesh = PlaneMesh.new()
	_shockwave_mesh.size = Vector2(2.0, 2.0)
	_shockwave_mesh.subdivide_width = sw_sub
	_shockwave_mesh.subdivide_depth = sw_sub

	_steam_sphere_mesh = SphereMesh.new()
	_steam_sphere_mesh.radius = 1.0
	_steam_sphere_mesh.height = 2.0
	_steam_sphere_mesh.radial_segments = 16 if _is_mobile else 24
	_steam_sphere_mesh.rings = 10 if _is_mobile else 14

func _set_surface_world_pos(node: Node3D, world_pos: Vector3) -> void:
	if node == null or not is_instance_valid(node):
		return
	if _surface_root != null and is_instance_valid(_surface_root) and _surface_root.is_inside_tree():
		node.position = _surface_root.to_local(world_pos)
	else:
		node.position = world_pos

func _spawn_world_devastators() -> void:
	# Three towering Imperial World Devastators advancing across Mon Calamari's colossal open sunlit ocean!
	# Spread wide across the expanded multi-kilometer ocean arena with clean clearance from scattered white palaces.
	var specs: Array = [
		{"name": "SILENCER-7", "pos_xz": Vector2(0.0, -980.0), "extent": 390.0, "yaw_deg": 180.0, "speed": 3.2},
		{"name": "SILENCER-4", "pos_xz": Vector2(-1280.0, -1620.0), "extent": 355.0, "yaw_deg": 166.0, "speed": 2.8},
		{"name": "SILENCER-9", "pos_xz": Vector2(1340.0, -1680.0), "extent": 355.0, "yaw_deg": -164.0, "speed": 2.8},
	]
	for i in range(specs.size()):
		var sp: Dictionary = specs[i]
		_create_single_devastator(
			i,
			str(sp["name"]),
			sp["pos_xz"] as Vector2,
			float(sp["extent"]),
			float(sp["yaw_deg"]),
			float(sp["speed"])
		)

func _create_single_devastator(idx: int, d_name: String, pos_xz: Vector2, ext: float, yaw_deg: float, crawl_speed: float) -> void:
	var pivot := Node3D.new()
	pivot.name = "WorldDevastator_%d" % idx
	# Bottom of 4 clawed bell feet sits at local_y = -0.2916 * ext; seating at WATER_Y + 0.282 * ext
	# plants all 4 massive thruster feet firmly into the rolling ocean waves while hovering the fiery maw above the sea!
	var base_y: float = WATER_Y - FOOT_WATERLINE_Y_NORM * ext
	var crawl_pos := Vector3(pos_xz.x, base_y, pos_xz.y)
	pivot.position = crawl_pos
	pivot.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	_surface_root.add_child(pivot)

	var hull_node: Node3D = null
	if ResourceLoader.exists(DEVASTATOR_GLB):
		hull_node = ShipCatalog.instantiate_glb(DEVASTATOR_GLB, ext, 0.0, false)
		hull_node.name = "DevastatorHull"
		pivot.add_child(hull_node)
		CollisionBaker.attach_mesh_colliders(hull_node, 2, false, 3.5)

	# 1. Downward-Pointing Molecular Furnace Maw Vortex Column + Rising Sea-Spray Mist Curtain + Molten Glow Light
	var maw_local := Vector3(0.0, -0.258 * ext, -0.384 * ext)
	var vortex_mat := ShaderMaterial.new()
	vortex_mat.shader = _vortex_shader
	vortex_mat.set_shader_parameter("intensity", 1.0)
	var vortex_mi := MeshInstance3D.new()
	vortex_mi.name = "MolecularFurnaceVortex"
	var vcm := CylinderMesh.new()
	vcm.top_radius = ext * 0.095
	vcm.bottom_radius = ext * 0.165
	vcm.height = ext * 0.145
	vcm.radial_segments = 24
	vcm.cap_top = false
	vcm.cap_bottom = false
	vortex_mi.mesh = vcm
	vortex_mi.material_override = vortex_mat
	vortex_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	vortex_mi.position = maw_local + Vector3(0.0, -ext * 0.055, 0.0)
	pivot.add_child(vortex_mi)

	var mist_mat := ShaderMaterial.new()
	mist_mat.shader = _maw_mist_shader
	mist_mat.set_shader_parameter("intensity", 1.0)
	mist_mat.set_shader_parameter("seed", float(idx) * 7.31)
	var mist_mi := MeshInstance3D.new()
	mist_mi.name = "MolecularFurnaceMistCurtain"
	var mcm := CylinderMesh.new()
	mcm.top_radius = ext * 0.140
	mcm.bottom_radius = ext * 0.225
	mcm.height = ext * 0.160
	mcm.radial_segments = 24
	mcm.rings = 8
	mcm.cap_top = false
	mcm.cap_bottom = false
	mist_mi.mesh = mcm
	mist_mi.material_override = mist_mat
	mist_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mist_mi.position = maw_local + Vector3(0.0, -ext * 0.062, 0.0)
	pivot.add_child(mist_mi)

	var maw_light := OmniLight3D.new()
	maw_light.name = "FurnaceMawLight"
	maw_light.light_color = Color(1.0, 0.44, 0.10)
	maw_light.light_energy = 16.0
	maw_light.omni_range = ext * 0.65
	maw_light.shadow_enabled = false
	maw_light.light_volumetric_fog_energy = 0.0
	maw_light.position = maw_local + Vector3(0.0, -ext * 0.03, 0.0)
	pivot.add_child(maw_light)

	# 1b. Continuous Ocean Surface Boiling Maw Churn Ring directly below Molecular Furnace maw
	var churn_mat := ShaderMaterial.new()
	churn_mat.shader = _churn_ring_shader
	churn_mat.set_shader_parameter("intensity", 1.0)
	churn_mat.set_shader_parameter("molten_glow", 1.0)
	churn_mat.set_shader_parameter("seed", float(idx) * 5.17)
	var churn_mi := MeshInstance3D.new()
	churn_mi.name = "FurnaceOceanChurn_%d" % idx
	churn_mi.mesh = _shockwave_mesh
	churn_mi.material_override = churn_mat
	churn_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var churn_r: float = ext * 0.285
	churn_mi.scale = Vector3(churn_r, 1.0, churn_r)
	_surface_root.add_child(churn_mi)
	var maw_init_w: Vector3 = pivot.to_global(maw_local)
	_set_surface_world_pos(churn_mi, Vector3(maw_init_w.x, WATER_Y + 2.05, maw_init_w.z))

	# 1c. Smelter smoke rising out of the open shaft in the rear block. It drifts along with the hull but stays upright.
	var shaft_pos: Vector3 = crawl_pos + pivot.basis * (Vector3(0.0, 0.14, 0.30) * ext)
	var smoke: Node3D = CinemaFX.build_volumetric_billow_plumes(
		[shaft_pos], [ext * 1.20], [ext * 0.075],
		Color(0.08, 0.09, 0.11), Color(1.0, 0.46, 0.12), Vector3(0.75, 0.0, 0.55), 1042 + idx
	)
	_surface_root.add_child(smoke)

	# 2. Thin Skin-Hugging Cyan Deflector Shield material_overlay on World Devastator hull meshes
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = _shield_shader
	sh_mat.set_shader_parameter("shield_col", Color(0.22, 0.72, 1.0))
	sh_mat.set_shader_parameter("shield_strength", 1.0)
	sh_mat.set_shader_parameter("hit_flash", 0.0)
	sh_mat.set_shader_parameter("hex_scale", clampf(28.0 / maxf(40.0, ext), 0.05, 0.14))
	sh_mat.set_shader_parameter("skin_offset", 0.10)
	sh_mat.set_shader_parameter("hit_wave_radius", ext * 0.34)
	sh_mat.set_shader_parameter("has_hit_pos", 0.0)
	var hull_shield_meshes: Array[MeshInstance3D] = []
	if hull_node != null:
		var h_stk: Array[Node] = [hull_node]
		while not h_stk.is_empty():
			var cur_n: Node = h_stk.pop_back()
			if cur_n is MeshInstance3D:
				var hmi: MeshInstance3D = cur_n as MeshInstance3D
				if hmi.mesh != null:
					var skip_fx: bool = false
					for s in range(hmi.mesh.get_surface_count()):
						var mat_s: Material = hmi.get_active_material(s)
						if mat_s is StandardMaterial3D:
							var sm_s: StandardMaterial3D = mat_s as StandardMaterial3D
							if sm_s.blend_mode == BaseMaterial3D.BLEND_MODE_ADD or sm_s.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
								skip_fx = true
								break
					if not skip_fx:
						hmi.material_overlay = sh_mat
						hull_shield_meshes.append(hmi)
			for ch_n in cur_n.get_children():
				h_stk.append(ch_n)

	# 3. STAGE 1 TARGET: Top Dorsal Shield Generator mounted flush on Forward Tower crown!
	var sg := ExtendedTheaters.ReactorCoreTarget.new()
	sg.name = "TopShieldGenerator"
	sg.position = Vector3(0.0, 0.285 * ext, -0.370 * ext)
	pivot.add_child(sg)
	sg.setup_shield_gen(d_name + " SHIELD GEN", "empire", 260.0, ext * 0.105, _vfx, "res://assets/env/imperial_void_shield_gen_aaa.glb")
	if _player_faction != "empire":
		_enemy_units.append(sg)
		_extra_subs.append(sg)
	else:
		_ally_units.append(sg)
	_radar_contacts.append({"node": sg, "team": "capital" if _player_faction != "empire" else "ally"})

	# 4. STAGE 2 TARGETS: 4 Lower Clawed Foot Drive Joints (LOCKED/SHIELDED until Stage 1 Shield Gen falls!)
	var foot_specs: Array = [
		["FL", "FRONT-LEFT FOOT", Vector3(-0.276, -0.214, -0.386)],
		["FR", "FRONT-RIGHT FOOT", Vector3( 0.276, -0.214, -0.386)],
		["RL", "REAR-LEFT FOOT", Vector3(-0.220, -0.218,  0.399)],
		["RR", "REAR-RIGHT FOOT", Vector3( 0.220, -0.218,  0.399)],
	]
	var feet: Array[Dictionary] = []
	for fi_idx in range(foot_specs.size()):
		var fs: Array = foot_specs[fi_idx]
		var code: String = str(fs[0])
		var flabel: String = str(fs[1])
		var norm_off: Vector3 = fs[2] as Vector3
		var waterline_local := Vector3(norm_off.x, FOOT_WATERLINE_Y_NORM, norm_off.z) * ext

		var ft := ExtendedTheaters.ReactorCoreTarget.new()
		ft.name = "FootDrive_" + code
		ft.position = norm_off * ext
		pivot.add_child(ft)
		ft.setup_core(d_name + " " + flabel, "empire", 175.0, ext * 0.095, Color(1.0, 0.46, 0.14), _vfx, true, true)
		if ft._shield_shell != null and is_instance_valid(ft._shield_shell):
			ft._shield_shell.visible = false
		ft._set_overlay_suppressed(true)
		if _player_faction != "empire":
			_enemy_units.append(ft)
			_extra_subs.append(ft)
		else:
			_ally_units.append(ft)
		_radar_contacts.append({"node": ft, "team": "capital" if _player_faction != "empire" else "ally"})

		# Sleek beveled 24-segment ankle drive thermal indicator collar (cyan shielded -> molten amber vulnerable!)
		var collar_mat := StandardMaterial3D.new()
		collar_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		collar_mat.albedo_color = Color(0.24, 0.78, 1.0)
		collar_mat.emission_enabled = true
		collar_mat.emission = Color(0.24, 0.78, 1.0)
		collar_mat.emission_energy_multiplier = 1.15
		var collar_mi := MeshInstance3D.new()
		collar_mi.name = "FootThermalCollar_" + code
		var cm := TorusMesh.new()
		cm.inner_radius = ext * 0.052
		cm.outer_radius = ext * 0.068
		cm.rings = 24
		cm.ring_segments = 12
		collar_mi.mesh = cm
		collar_mi.material_override = collar_mat
		collar_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		ft.add_child(collar_mi)

		# Continuous ocean surface wake ring around each water-skimming thruster foot
		var wake_mat := ShaderMaterial.new()
		wake_mat.shader = _wake_ring_shader
		wake_mat.set_shader_parameter("intensity", 1.0)
		wake_mat.set_shader_parameter("churn_boost", 1.0)
		wake_mat.set_shader_parameter("seed", float(idx) * 11.3 + float(fi_idx) * 3.7)
		var wake_mi := MeshInstance3D.new()
		wake_mi.name = "FootOceanWake_%d_%s" % [idx, code]
		wake_mi.mesh = _shockwave_mesh
		wake_mi.material_override = wake_mat
		wake_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var wake_r: float = ext * 0.122
		wake_mi.scale = Vector3(wake_r, 1.0, wake_r)
		_surface_root.add_child(wake_mi)
		var fw_init: Vector3 = pivot.to_global(waterline_local)
		_set_surface_world_pos(wake_mi, Vector3(fw_init.x, WATER_Y + 1.90, fw_init.z))

		feet.append({
			"code": code,
			"label": flabel,
			"target": ft,
			"norm_off": norm_off,
			"waterline_local": waterline_local,
			"collar_mat": collar_mat,
			"collar_mi": collar_mi,
			"wake_mi": wake_mi,
			"wake_mat": wake_mat,
			"destroyed": false,
			"vent_cd": 0.0,
		})

	# 5. Turbolaser battery offsets (from world_devastator.glb dorsal & flank turrets)
	var battery_locals: Array[Vector3] = [
		Vector3(-0.115, 0.280, -0.410) * ext,
		Vector3( 0.115, 0.280, -0.410) * ext,
		Vector3(-0.084, 0.270,  0.205) * ext,
		Vector3( 0.084, 0.270,  0.205) * ext,
		Vector3(-0.082, 0.060, -0.034) * ext,
		Vector3( 0.082, 0.060, -0.034) * ext,
	]

	var dev_rec: Dictionary = {
		"idx": idx,
		"name": d_name,
		"pivot": pivot,
		"hull": hull_node,
		"extent": ext,
		"base_y": base_y,
		"crawl_pos": crawl_pos,
		"base_yaw_deg": yaw_deg,
		"crawl_speed": crawl_speed,
		"stage": 1, # 1=Shielded, 2=Feet Vulnerable, 3=Rigid-Body Hinge Toppling, 4=Destroyed Wreck
		"shield_gen": sg,
		"shield_mesh": null,
		"shield_mat": sh_mat,
		"shield_hull_meshes": hull_shield_meshes,
		"shield_strength": 1.0,
		"shield_overlay_cleared": false,
		"shield_pulse": 0.0,
		"maw_local": maw_local,
		"vortex_mesh": vortex_mi,
		"vortex_mat": vortex_mat,
		"mist_mesh": mist_mi,
		"mist_mat": mist_mat,
		"churn_mesh": churn_mi,
		"churn_mat": churn_mat,
		"smoke": smoke,
		"smoke_origin": crawl_pos,
		"maw_light": maw_light,
		"maw_mist_cd": _rng.randf_range(0.6, 1.6),
		"feet": feet,
		"feet_destroyed": 0,
		"destroyed_foot_vecs": [],
		# Stage 2 single-foot cripple sag around adjacent intact thruster line
		"sag_active": false,
		"sag_origin_local": Vector3.ZERO,
		"sag_axis_local": Vector3.FORWARD,
		"sag_angle": 0.0,
		"sag_target_angle": 0.0,
		# Stage 3 exact 3D rigid-body hinge-axis topple state
		"hinge_orig_xf": pivot.global_transform,
		"hinge_origin_world": Vector3.ZERO,
		"hinge_axis_world": Vector3.ZERO,
		"fall_dir_world": Vector3.ZERO,
		"hinge_angle": 0.0,
		"hinge_angle_deg": 0.0,
		"hinge_ang_vel": 0.0,
		"hinge_sink": 0.0,
		"sink_vel": 0.0,
		"intact_locals": [],
		"broken_locals": [],
		"intact_start_world": [],
		"broken_start_world": [],
		"broken_impact_local": Vector3.ZERO,
		"intact_feet_drift": 0.0,
		"intact_feet_hinge_err": 0.0,
		"broken_feet_drop": 0.0,
		"cur_pitch": 0.0,
		"cur_roll": 0.0,
		"topple_t": 0.0,
		"splash_stage": 0,
		"final_boom_done": false,
		"chain_cd": 0.0,
		"chain_step": 0,
		"turret_cd": _rng.randf_range(0.8, 2.2),
		"batteries": battery_locals,
		"factory_cd": 14.0 + float(idx) * 8.0,
		"sway_phase": 0.0,
		"sway_seed": float(idx) * 2.1,
	}
	devastators.append(dev_rec)

	# Wire Stage 1 -> Stage 2 transition
	sg.core_destroyed.connect(func(_n: String, wp: Vector3):
		_on_shield_gen_destroyed(idx, wp)
	)
	# Wire Stage 2 -> Stage 3 hinge-axis physics topple transition on each of the 4 feet
	for fi in range(feet.size()):
		var f_target: ExtendedTheaters.ReactorCoreTarget = feet[fi]["target"] as ExtendedTheaters.ReactorCoreTarget
		f_target.shielded_hit_blocked.connect(func(_msg: String):
			_on_foot_shield_blocked(idx, f_target.global_position if is_instance_valid(f_target) else Vector3.ZERO)
		)
		f_target.core_destroyed.connect(func(_n: String, wp: Vector3):
			_on_foot_destroyed(idx, fi, wp)
		)

func _on_foot_shield_blocked(dev_idx: int, hit_wp: Vector3 = Vector3.ZERO) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	d["shield_pulse"] = 1.0
	var smat_sh: ShaderMaterial = d["shield_mat"] as ShaderMaterial
	if smat_sh != null:
		smat_sh.set_shader_parameter("hit_flash", 1.0)
		if hit_wp.length_squared() > 0.01:
			smat_sh.set_shader_parameter("hit_pos_world", hit_wp)
			smat_sh.set_shader_parameter("has_hit_pos", 1.0)
	notice_requested.emit(str(d["name"]) + " SHIELDED - DESTROY TOP SHIELD GENERATOR FIRST!", Color(0.28, 0.88, 1.0), 3.0)

func _on_shield_gen_destroyed(dev_idx: int, wp: Vector3) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 2:
		return
	d["stage"] = 2
	d["shield_pulse"] = 1.0
	var smat_sh: ShaderMaterial = d["shield_mat"] as ShaderMaterial
	if smat_sh != null:
		smat_sh.set_shader_parameter("hit_pos_world", wp)
		smat_sh.set_shader_parameter("has_hit_pos", 1.0)
		smat_sh.set_shader_parameter("hit_flash", 1.0)
	for fd in (d["feet"] as Array):
		var ft: ExtendedTheaters.ReactorCoreTarget = fd["target"] as ExtendedTheaters.ReactorCoreTarget
		if ft != null and is_instance_valid(ft) and ft.alive:
			ft.set_shielded(false)
		var cmat: StandardMaterial3D = fd["collar_mat"] as StandardMaterial3D
		if cmat != null:
			cmat.albedo_color = Color(1.0, 0.46, 0.12)
			cmat.emission = Color(1.0, 0.36, 0.08)
			cmat.emission_energy_multiplier = 3.2
	if _vfx != null:
		_vfx.spawn_explosion(wp, 8.2, Color(0.28, 0.90, 1.0), true)
		_vfx.spawn_explosion(wp + Vector3(0.0, -8.0, 0.0), 5.6, Color(1.0, 0.58, 0.14), false)
	FlightAudio.play_sfx_3d(wp, "shield_break", -1.5, 1400.0)
	FlightAudio.play_sfx_3d(wp, "exp_capital", -4.0, 1400.0)
	ticket_delta_requested.emit("empire", 10)
	notice_requested.emit(str(d["name"]) + " SHIELDS DOWN! DESTROY 2 LOWER FEET TO TOPPLE IT!", Color(1.0, 0.72, 0.22), 4.5)

func _on_foot_destroyed(dev_idx: int, foot_idx: int, wp: Vector3) -> void:
	if dev_idx < 0 or dev_idx >= devastators.size():
		return
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 3:
		return
	var feet: Array = d["feet"] as Array
	if foot_idx < 0 or foot_idx >= feet.size():
		return
	var fd: Dictionary = feet[foot_idx]
	if bool(fd["destroyed"]):
		return
	fd["destroyed"] = true
	fd["vent_cd"] = 0.25
	var cmi: MeshInstance3D = fd["collar_mi"] as MeshInstance3D
	if cmi != null and is_instance_valid(cmi):
		cmi.visible = false
	var wmi: MeshInstance3D = fd["wake_mi"] as MeshInstance3D
	if wmi != null and is_instance_valid(wmi):
		wmi.visible = false

	var f_cnt: int = int(d["feet_destroyed"]) + 1
	d["feet_destroyed"] = f_cnt
	var norm_off: Vector3 = fd["norm_off"] as Vector3
	var fvecs: Array = d["destroyed_foot_vecs"] as Array
	fvecs.append(norm_off)

	# Foot-Failure Rupture: fiery orange blast + cyan plasma arc + towering geyser + shockwave + steam!
	var water_pt := Vector3(wp.x, WATER_Y, wp.z)
	if _vfx != null:
		_vfx.spawn_explosion(wp, 7.2, Color(1.0, 0.50, 0.12), true)
		_vfx.spawn_explosion(wp + Vector3(0.0, 10.0, 0.0), 4.8, Color(0.32, 0.90, 1.0), false)
	_spawn_water_geyser(water_pt, 46.0, 96.0, 2.5, 0.40)
	_spawn_water_shockwave(water_pt, 30.0, 190.0, 2.4)
	_spawn_steam_cloud_cluster(water_pt + Vector3(0.0, 14.0, 0.0), 3, 24.0, 3.0, 0.55)
	FlightAudio.play_sfx_3d(wp, "exp_capital", -2.5, 1400.0)
	ticket_delta_requested.emit("empire", 8)

	if f_cnt == 1:
		# Anchor single-foot structural sag along the 2 adjacent intact feet so they stay planted in the sea!
		var adj_locals: Array[Vector3] = []
		for other_fd in feet:
			if bool(other_fd["destroyed"]):
				continue
			var o_norm: Vector3 = other_fd["norm_off"] as Vector3
			var same_x: bool = (o_norm.x * norm_off.x) > 0.0
			var same_z: bool = (o_norm.z * norm_off.z) > 0.0
			if same_x != same_z:
				adj_locals.append(other_fd["waterline_local"] as Vector3)
		if adj_locals.size() == 2:
			var s_orig: Vector3 = (adj_locals[0] + adj_locals[1]) * 0.5
			var s_axis := Vector3(adj_locals[1].x - adj_locals[0].x, 0.0, adj_locals[1].z - adj_locals[0].z).normalized()
			var broken_wl: Vector3 = fd["waterline_local"] as Vector3
			var to_b := Vector3(broken_wl.x - s_orig.x, 0.0, broken_wl.z - s_orig.z)
			var s_fall: Vector3 = (to_b - s_axis * to_b.dot(s_axis)).normalized()
			if s_axis.cross(Vector3.UP).dot(s_fall) < 0.0:
				s_axis = -s_axis
			d["sag_active"] = true
			d["sag_origin_local"] = s_orig
			d["sag_axis_local"] = s_axis
			d["sag_target_angle"] = deg_to_rad(4.6)
		notice_requested.emit(str(d["name"]) + ": 1/2 FEET CRIPPLED - DESTROY ONE MORE FOOT TO TOPPLE!", Color(1.0, 0.62, 0.18), 4.0)
	elif f_cnt >= 2:
		_begin_physics_topple(dev_idx)

func _begin_physics_topple(dev_idx: int) -> void:
	var d: Dictionary = devastators[dev_idx]
	if int(d["stage"]) >= 3:
		return
	d["stage"] = 3
	d["topple_t"] = 0.0
	d["chain_cd"] = 0.08
	d["chain_step"] = 0
	d["splash_stage"] = 0
	d["final_boom_done"] = false

	var piv: Node3D = d["pivot"] as Node3D
	var ext: float = float(d["extent"])
	var feet: Array = d["feet"] as Array

	# Partition feet into the 2 intact thruster feet (hinge line) and 2 destroyed feet (unsupported side)
	var intact_locals: Array[Vector3] = []
	var broken_locals: Array[Vector3] = []
	var broken_norms: Array[Vector3] = []
	for fd in feet:
		var ft: ExtendedTheaters.ReactorCoreTarget = fd["target"] as ExtendedTheaters.ReactorCoreTarget
		if ft != null and is_instance_valid(ft):
			ft.alive = false
			ft.hp = 0.0
		var cmi: MeshInstance3D = fd["collar_mi"] as MeshInstance3D
		if cmi != null and is_instance_valid(cmi):
			cmi.visible = false
		var wl_loc: Vector3 = fd["waterline_local"] as Vector3
		if bool(fd["destroyed"]):
			broken_locals.append(wl_loc)
			broken_norms.append(fd["norm_off"] as Vector3)
		else:
			intact_locals.append(wl_loc)
			# Boost remaining intact foot wake churn as they bear the full topple pivot torque!
			var wmat: ShaderMaterial = fd["wake_mat"] as ShaderMaterial
			if wmat != null:
				wmat.set_shader_parameter("churn_boost", 1.85)

	# Safety fallback if invoked unexpectedly with != 2 intact feet
	if intact_locals.size() < 2:
		intact_locals = [
			Vector3(0.276, FOOT_WATERLINE_Y_NORM, -0.386) * ext,
			Vector3(0.220, FOOT_WATERLINE_Y_NORM,  0.399) * ext,
		]
	if broken_locals.size() < 2:
		broken_locals = [
			Vector3(-0.276, FOOT_WATERLINE_Y_NORM, -0.386) * ext,
			Vector3(-0.220, FOOT_WATERLINE_Y_NORM,  0.399) * ext,
		]
		broken_norms = [
			Vector3(-0.276, -0.214, -0.386),
			Vector3(-0.220, -0.218,  0.399),
		]

	# Compute exact world positions at topple start
	var orig_xf: Transform3D = piv.global_transform
	var p1_w: Vector3 = piv.to_global(intact_locals[0])
	var p2_w: Vector3 = piv.to_global(intact_locals[1])
	var b1_w: Vector3 = piv.to_global(broken_locals[0])
	var b2_w: Vector3 = piv.to_global(broken_locals[1])

	var hinge_origin_w: Vector3 = (p1_w + p2_w) * 0.5
	var axis_vec: Vector3 = p2_w - p1_w
	var hinge_axis_w: Vector3 = axis_vec.normalized() if axis_vec.length_squared() > 0.001 else Vector3.FORWARD

	# Determine fall direction perpendicular to hinge_axis_w toward the unsupported/broken side.
	# For diagonal pairs (FL+RR or FR+RL), broken_mid lies near hinge_origin, so tip toward the
	# nose-heavy front broken foot (forward Molecular Furnace maw & bridge tower sit at local -Z).
	var broken_mid_w: Vector3 = (b1_w + b2_w) * 0.5
	var to_broken: Vector3 = broken_mid_w - hinge_origin_w
	var perp_broken: Vector3 = to_broken - hinge_axis_w * to_broken.dot(hinge_axis_w)
	var broken_impact_local: Vector3 = (broken_locals[0] + broken_locals[1]) * 0.5
	if perp_broken.length() < ext * 0.14:
		var front_idx: int = 0
		if broken_norms.size() >= 2 and broken_norms[1].z < broken_norms[0].z:
			front_idx = 1
		var front_broken_w: Vector3 = piv.to_global(broken_locals[front_idx])
		var to_front: Vector3 = front_broken_w - hinge_origin_w
		perp_broken = to_front - hinge_axis_w * to_front.dot(hinge_axis_w)
		broken_impact_local = broken_locals[front_idx]
	var fall_dir_w: Vector3 = perp_broken.normalized() if perp_broken.length_squared() > 0.001 else Vector3.RIGHT

	# Orient hinge_axis_w via exact right-hand rule so positive hinge_angle ALWAYS tips Vector3.UP toward fall_dir_w!
	if hinge_axis_w.cross(Vector3.UP).dot(fall_dir_w) < 0.0:
		hinge_axis_w = -hinge_axis_w

	d["hinge_orig_xf"] = orig_xf
	d["hinge_origin_world"] = hinge_origin_w
	d["hinge_axis_world"] = hinge_axis_w
	d["fall_dir_world"] = fall_dir_w
	d["broken_impact_local"] = broken_impact_local
	d["intact_locals"] = intact_locals
	d["broken_locals"] = broken_locals
	d["intact_start_world"] = [p1_w, p2_w]
	d["broken_start_world"] = [b1_w, b2_w]
	d["hinge_angle"] = 0.0
	d["hinge_angle_deg"] = 0.0
	d["hinge_ang_vel"] = 0.16
	d["hinge_sink"] = 0.0
	d["sink_vel"] = 0.0
	d["intact_feet_drift"] = 0.0
	d["intact_feet_hinge_err"] = 0.0
	d["broken_feet_drop"] = 0.0

	if piv != null and is_instance_valid(piv):
		FlightAudio.play_sfx_3d(piv.global_position, "exp_capital", 0.5, 2000.0)
	notice_requested.emit(str(d["name"]) + " STABILITY LOST - WORLD DEVASTATOR TOPPLING INTO THE OCEAN!", Color(1.0, 0.34, 0.12), 5.0)

func _spawn_water_geyser(world_pos: Vector3, base_radius: float, peak_height: float, duration: float = 2.8, heat_tint: float = 0.0, with_skirt: bool = true) -> void:
	if _surface_root == null or not is_instance_valid(_surface_root):
		return
	var max_g: int = 18 if _is_mobile else 36
	while _water_geysers.size() >= max_g:
		var old_g: Dictionary = _water_geysers[0]
		var old_n: Node3D = old_g.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		_water_geysers.remove_at(0)

	var seed_val: float = _rng.randf_range(0.0, 64.0)
	var mat := ShaderMaterial.new()
	mat.shader = _geyser_shader
	mat.set_shader_parameter("life_alpha", 1.0)
	mat.set_shader_parameter("life_prog", 0.0)
	mat.set_shader_parameter("flare_strength", 0.58)
	mat.set_shader_parameter("heat_tint", heat_tint)
	mat.set_shader_parameter("seed", seed_val)

	var mi := MeshInstance3D.new()
	mi.name = "DevastatorWaterGeyser"
	mi.mesh = _geyser_core_mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.rotation.y = _rng.randf_range(0.0, TAU)
	var init_h: float = peak_height * 0.22
	var init_r: float = base_radius * 0.50
	mi.scale = Vector3(init_r, init_h, init_r)
	_surface_root.add_child(mi)
	_set_surface_world_pos(mi, Vector3(world_pos.x, WATER_Y + init_h * 0.46, world_pos.z))
	_water_geysers.append({
		"node": mi,
		"mat": mat,
		"wx": world_pos.x,
		"wz": world_pos.z,
		"base_r": base_radius,
		"peak_h": peak_height,
		"t": 0.0,
		"dur": duration,
	})

	if with_skirt:
		var s_mat := ShaderMaterial.new()
		s_mat.shader = _geyser_shader
		s_mat.set_shader_parameter("life_alpha", 0.92)
		s_mat.set_shader_parameter("life_prog", 0.0)
		s_mat.set_shader_parameter("flare_strength", 0.95)
		s_mat.set_shader_parameter("heat_tint", heat_tint * 0.65)
		s_mat.set_shader_parameter("seed", seed_val + 19.7)
		var s_mi := MeshInstance3D.new()
		s_mi.name = "DevastatorWaterGeyserSkirt"
		s_mi.mesh = _geyser_skirt_mesh
		s_mi.material_override = s_mat
		s_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		s_mi.rotation.y = _rng.randf_range(0.0, TAU)
		var sk_h: float = peak_height * 0.68
		var sk_r: float = base_radius * 1.18
		s_mi.scale = Vector3(sk_r * 0.52, sk_h * 0.24, sk_r * 0.52)
		_surface_root.add_child(s_mi)
		_set_surface_world_pos(s_mi, Vector3(world_pos.x, WATER_Y + sk_h * 0.11, world_pos.z))
		_water_geysers.append({
			"node": s_mi,
			"mat": s_mat,
			"wx": world_pos.x,
			"wz": world_pos.z,
			"base_r": sk_r,
			"peak_h": sk_h,
			"t": 0.0,
			"dur": duration * 0.92,
		})

func _spawn_water_shockwave(world_pos: Vector3, start_radius: float, end_radius: float, duration: float = 3.2) -> void:
	if _surface_root == null or not is_instance_valid(_surface_root):
		return
	var max_sw: int = 10 if _is_mobile else 20
	while _water_shockwaves.size() >= max_sw:
		var old_s: Dictionary = _water_shockwaves[0]
		var old_n: Node3D = old_s.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
		_water_shockwaves.remove_at(0)

	var mat := ShaderMaterial.new()
	mat.shader = _shockwave_shader
	mat.set_shader_parameter("progress", 0.0)
	mat.set_shader_parameter("life_alpha", 1.0)
	mat.set_shader_parameter("seed", _rng.randf_range(0.0, 48.0))

	var mi := MeshInstance3D.new()
	mi.name = "DevastatorOceanShockwave"
	mi.mesh = _shockwave_mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.scale = Vector3(start_radius, 1.0, start_radius)
	_surface_root.add_child(mi)
	_set_surface_world_pos(mi, Vector3(world_pos.x, WATER_Y + 2.20, world_pos.z))
	_water_shockwaves.append({
		"node": mi,
		"mat": mat,
		"r0": start_radius,
		"r1": end_radius,
		"t": 0.0,
		"dur": duration,
	})

func _spawn_steam_cloud_cluster(center_wp: Vector3, count: int, base_radius: float, duration: float = 3.8, heat_glow: float = 0.50) -> void:
	if _surface_root == null or not is_instance_valid(_surface_root):
		return
	var actual_cnt: int = max(2, count / 2) if _is_mobile else count
	var max_st: int = 24 if _is_mobile else 54
	for ci in range(actual_cnt):
		while _steam_clouds.size() >= max_st:
			var old_c: Dictionary = _steam_clouds[0]
			var old_n: Node3D = old_c.get("node", null) as Node3D
			if old_n != null and is_instance_valid(old_n):
				old_n.queue_free()
			_steam_clouds.remove_at(0)

		var mat := ShaderMaterial.new()
		mat.shader = _steam_shader
		mat.set_shader_parameter("life_alpha", 1.0)
		mat.set_shader_parameter("life_prog", 0.0)
		mat.set_shader_parameter("heat_glow", heat_glow)
		mat.set_shader_parameter("seed", _rng.randf_range(0.0, 96.0))

		var mi := MeshInstance3D.new()
		mi.name = "DevastatorSteamPlume"
		mi.mesh = _steam_sphere_mesh
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var ang: float = (TAU * float(ci) / float(actual_cnt)) + _rng.randf_range(-0.35, 0.35)
		var spread: float = base_radius * _rng.randf_range(0.35, 1.25)
		var start_wp: Vector3 = center_wp + Vector3(cos(ang) * spread, _rng.randf_range(-4.0, 14.0), sin(ang) * spread)
		var r0: float = base_radius * _rng.randf_range(0.55, 0.92)
		var r1: float = base_radius * _rng.randf_range(1.65, 2.55)
		mi.scale = Vector3.ONE * r0
		mi.rotation = Vector3(_rng.randf() * TAU, _rng.randf() * TAU, _rng.randf() * TAU)
		_surface_root.add_child(mi)
		_set_surface_world_pos(mi, start_wp)
		_steam_clouds.append({
			"node": mi,
			"mat": mat,
			"world_pos": start_wp,
			"vel": Vector3(cos(ang) * _rng.randf_range(6.0, 18.0), _rng.randf_range(16.0, 32.0), sin(ang) * _rng.randf_range(6.0, 18.0)),
			"r0": r0,
			"r1": r1,
			"t": 0.0,
			"dur": duration * _rng.randf_range(0.85, 1.18),
		})

func _update_transient_water_vfx(dt: float) -> void:
	# 1. Update 3D displaced water geyser columns
	var gi := _water_geysers.size() - 1
	while gi >= 0:
		var g: Dictionary = _water_geysers[gi]
		var nt: float = float(g["t"]) + dt
		var dur: float = maxf(0.2, float(g["dur"]))
		g["t"] = nt
		var mi: MeshInstance3D = g["node"] as MeshInstance3D
		var smat: ShaderMaterial = g["mat"] as ShaderMaterial
		if nt >= dur or mi == null or not is_instance_valid(mi):
			if mi != null and is_instance_valid(mi):
				mi.queue_free()
			_water_geysers.remove_at(gi)
		else:
			var f: float = nt / dur
			var rise: float = pow(sin(clampf(f * 1.48, 0.0, 1.0) * PI * 0.5), 0.72)
			var fall_back: float = 1.0 - smoothstep(0.60, 1.0, f) * 0.28
			var cur_h: float = float(g["peak_h"]) * lerpf(0.22, 1.05, rise) * fall_back
			var cur_r: float = float(g["base_r"]) * lerpf(0.50, 1.48, pow(f, 0.65))
			mi.scale = Vector3(cur_r, cur_h, cur_r)
			_set_surface_world_pos(mi, Vector3(float(g["wx"]), WATER_Y + cur_h * 0.46, float(g["wz"])))
			if smat != null:
				smat.set_shader_parameter("life_prog", f)
				smat.set_shader_parameter("life_alpha", 1.0 - smoothstep(0.46, 1.0, f))
		gi -= 1

	# 2. Update expanding ocean tsunami shockwave rings
	var swi := _water_shockwaves.size() - 1
	while swi >= 0:
		var sw: Dictionary = _water_shockwaves[swi]
		var nt: float = float(sw["t"]) + dt
		var dur: float = maxf(0.2, float(sw["dur"]))
		sw["t"] = nt
		var mi: MeshInstance3D = sw["node"] as MeshInstance3D
		var smat: ShaderMaterial = sw["mat"] as ShaderMaterial
		if nt >= dur or mi == null or not is_instance_valid(mi):
			if mi != null and is_instance_valid(mi):
				mi.queue_free()
			_water_shockwaves.remove_at(swi)
		else:
			var f: float = nt / dur
			var ease_r: float = 1.0 - pow(1.0 - f, 2.15)
			var cur_r: float = lerpf(float(sw["r0"]), float(sw["r1"]), ease_r)
			mi.scale = Vector3(cur_r, 1.0, cur_r)
			if smat != null:
				smat.set_shader_parameter("progress", f)
				smat.set_shader_parameter("life_alpha", 1.0 - smoothstep(0.42, 1.0, f))
		swi -= 1

	# 3. Update billowing 3D seawater steam clouds
	var sti := _steam_clouds.size() - 1
	while sti >= 0:
		var st: Dictionary = _steam_clouds[sti]
		var nt: float = float(st["t"]) + dt
		var dur: float = maxf(0.2, float(st["dur"]))
		st["t"] = nt
		var mi: MeshInstance3D = st["node"] as MeshInstance3D
		var smat: ShaderMaterial = st["mat"] as ShaderMaterial
		if nt >= dur or mi == null or not is_instance_valid(mi):
			if mi != null and is_instance_valid(mi):
				mi.queue_free()
			_steam_clouds.remove_at(sti)
		else:
			var f: float = nt / dur
			var vel: Vector3 = (st["vel"] as Vector3) * exp(-0.75 * dt)
			st["vel"] = vel
			var wp: Vector3 = (st["world_pos"] as Vector3) + vel * dt
			st["world_pos"] = wp
			_set_surface_world_pos(mi, wp)
			var cur_r: float = lerpf(float(st["r0"]), float(st["r1"]), pow(f, 0.72))
			mi.scale = Vector3(cur_r, cur_r * lerpf(0.92, 1.18, f), cur_r)
			if smat != null:
				smat.set_shader_parameter("life_prog", f)
				smat.set_shader_parameter("life_alpha", smoothstep(0.0, 0.14, f) * (1.0 - smoothstep(0.48, 1.0, f)))
		sti -= 1

func _spawn_hull_chain_detonation(d: Dictionary, piv: Node3D, ext: float, tt: float) -> void:
	if _vfx == null:
		return
	var step_i: int = int(d["chain_step"])
	d["chain_step"] = step_i + 1
	var b_locs: Array = d["broken_locals"] as Array
	var loc_pt: Vector3 = Vector3.ZERO
	var b_scale: float = 7.0
	var b_col := Color(1.0, 0.50, 0.12)

	# Rip systematically from destroyed feet -> lower furnace intake -> mid-hull factory decks -> upper bridge tower!
	if tt < 0.90 and not b_locs.is_empty():
		var bf: Vector3 = b_locs[step_i % b_locs.size()] as Vector3
		loc_pt = bf + Vector3(_rng.randf_range(-0.07, 0.07), _rng.randf_range(0.04, 0.14), _rng.randf_range(-0.08, 0.08)) * ext
		b_scale = _rng.randf_range(5.6, 8.2)
		b_col = Color(0.32, 0.90, 1.0) if (step_i % 3 == 1) else Color(1.0, 0.50, 0.12)
	elif tt < 1.85:
		# Lower Molecular Furnace intake & belly decks
		loc_pt = Vector3(
			_rng.randf_range(-0.18, 0.18) * ext,
			_rng.randf_range(-0.18, -0.02) * ext,
			_rng.randf_range(-0.42, -0.08) * ext
		)
		b_scale = _rng.randf_range(6.4, 9.6)
		b_col = Color(1.0, 0.84, 0.34) if (step_i % 2 == 0) else Color(1.0, 0.50, 0.12)
	elif tt < 2.85:
		# Mid-hull factory decks & armored flanks
		loc_pt = Vector3(
			_rng.randf_range(-0.24, 0.24) * ext,
			_rng.randf_range(-0.02, 0.16) * ext,
			_rng.randf_range(-0.32, 0.30) * ext
		)
		b_scale = _rng.randf_range(6.8, 10.2)
		var mod3: int = step_i % 3
		b_col = Color(1.0, 0.50, 0.12) if mod3 == 0 else (Color(1.0, 0.84, 0.34) if mod3 == 1 else Color(0.32, 0.90, 1.0))
	else:
		# Upper bridge tower & dorsal command spine
		loc_pt = Vector3(
			_rng.randf_range(-0.14, 0.14) * ext,
			_rng.randf_range(0.14, 0.30) * ext,
			_rng.randf_range(-0.38, 0.14) * ext
		)
		b_scale = _rng.randf_range(7.2, 10.8)
		b_col = Color(1.0, 0.84, 0.34) if (step_i % 2 == 0) else Color(0.32, 0.90, 1.0)

	var boom_wp: Vector3 = piv.to_global(loc_pt)
	_vfx.spawn_explosion(boom_wp, b_scale, b_col, (step_i % 2 == 0))
	if boom_wp.y < WATER_Y + 34.0 and (step_i % 2 == 0):
		_spawn_water_geyser(Vector3(boom_wp.x, WATER_Y, boom_wp.z), ext * 0.11, ext * 0.24, 2.2, 0.45, false)

func update_battle(delta: float, paused: bool) -> void:
	if paused:
		return
	var dt: float = clampf(delta, 0.0, 0.05)

	_update_transient_water_vfx(dt)

	for i in range(devastators.size()):
		var d: Dictionary = devastators[i]
		var piv: Node3D = d["pivot"] as Node3D
		if piv == null or not is_instance_valid(piv):
			continue
		var stg: int = int(d["stage"])
		var ext: float = float(d["extent"])

		# Pulse skin-hugging hull shield hit feedback & smoothly collapse overlay after Stage 1 falls
		var smat_sh: ShaderMaterial = d["shield_mat"] as ShaderMaterial
		var spulse: float = float(d["shield_pulse"])
		if spulse > 0.0:
			spulse = maxf(0.0, spulse - dt / 0.45)
			d["shield_pulse"] = spulse
			if smat_sh != null:
				smat_sh.set_shader_parameter("hit_flash", spulse)
		var sh_str: float = float(d["shield_strength"])
		if stg >= 2 and not bool(d.get("shield_overlay_cleared", false)):
			if sh_str > 0.0:
				sh_str = maxf(0.0, sh_str - dt / 0.45)
				d["shield_strength"] = sh_str
				if smat_sh != null:
					smat_sh.set_shader_parameter("shield_strength", sh_str)
			if sh_str <= 0.01 and spulse <= 0.01:
				d["shield_overlay_cleared"] = true
				for hmi in (d["shield_hull_meshes"] as Array):
					if hmi is MeshInstance3D and is_instance_valid(hmi):
						(hmi as MeshInstance3D).material_overlay = null

		if stg == 1 or stg == 2:
			# Slow menacing crawl forward across the Mon Calamari ocean!
			var base_yaw_rad: float = deg_to_rad(float(d["base_yaw_deg"]))
			var base_basis := Basis(Vector3.UP, base_yaw_rad)
			var fwd: Vector3 = -base_basis.z
			fwd.y = 0.0
			if fwd.length_squared() > 0.001:
				fwd = fwd.normalized()
			var crawl_pos: Vector3 = (d["crawl_pos"] as Vector3) + fwd * float(d["crawl_speed"]) * dt
			if crawl_pos.z > 420.0:
				crawl_pos.z = 420.0
			d["crawl_pos"] = crawl_pos
			var smoke: Node3D = d["smoke"] as Node3D
			if smoke != null and is_instance_valid(smoke):
				smoke.position = crawl_pos - (d["smoke_origin"] as Vector3)

			var sw_ph: float = float(d["sway_phase"]) + dt * 0.55
			d["sway_phase"] = sw_ph
			var sw_seed: float = float(d["sway_seed"])
			# Ramp gentle wave sway in smoothly after spawn so waterline feet stay cleanly seated
			var sw_env: float = clampf(sw_ph / 0.85, 0.0, 1.0)
			var sway_pitch_rad: float = deg_to_rad(sin(sw_ph * 1.3 + sw_seed) * 0.45 * sw_env)
			var sway_roll_rad: float = deg_to_rad(sin(sw_ph * 0.95 + sw_seed * 1.4) * 0.55 * sw_env)

			# Apply gentle ocean sway + single-foot sag around waterline hinge (no center-bobbing!)
			var wl_pivot_local := Vector3(0.0, FOOT_WATERLINE_Y_NORM * ext, 0.0)
			var tilt_local_b := Basis.from_euler(Vector3(sway_pitch_rad, 0.0, sway_roll_rad))
			var cur_pitch_deg: float = rad_to_deg(sway_pitch_rad)
			var cur_roll_deg: float = rad_to_deg(sway_roll_rad)
			if bool(d["sag_active"]):
				var sag_a: float = lerpf(float(d["sag_angle"]), float(d["sag_target_angle"]), 1.0 - exp(-2.6 * dt))
				d["sag_angle"] = sag_a
				var sag_axis_l: Vector3 = d["sag_axis_local"] as Vector3
				var sag_b := Basis(sag_axis_l, sag_a)
				tilt_local_b = (sag_b * tilt_local_b).orthonormalized()
				wl_pivot_local = d["sag_origin_local"] as Vector3
				cur_pitch_deg += sag_axis_l.x * rad_to_deg(sag_a)
				cur_roll_deg += sag_axis_l.z * rad_to_deg(sag_a)

			d["cur_pitch"] = cur_pitch_deg
			d["cur_roll"] = cur_roll_deg
			var local_offset: Vector3 = wl_pivot_local - tilt_local_b * wl_pivot_local
			piv.basis = (base_basis * tilt_local_b).orthonormalized()
			piv.position = crawl_pos + base_basis * local_offset

			# Update living ocean water interaction: boiling maw churn ring + 4 thruster-foot wakes
			var maw_w: Vector3 = piv.to_global(d["maw_local"] as Vector3)
			var churn_mi: MeshInstance3D = d["churn_mesh"] as MeshInstance3D
			if churn_mi != null and is_instance_valid(churn_mi):
				_set_surface_world_pos(churn_mi, Vector3(maw_w.x, WATER_Y + 2.05, maw_w.z))
			var flicker: float = 0.85 + 0.15 * sin(sw_ph * 6.2 + sw_seed)
			var churn_mat: ShaderMaterial = d["churn_mat"] as ShaderMaterial
			if churn_mat != null:
				churn_mat.set_shader_parameter("molten_glow", flicker)
			var ml: OmniLight3D = d["maw_light"] as OmniLight3D
			if ml != null and is_instance_valid(ml):
				ml.light_energy = 15.0 + 3.5 * sin(sw_ph * 6.2 + sw_seed)

			# Periodic sea-spray mist puffs drawn up into the Molecular Furnace intake
			var m_cd: float = float(d["maw_mist_cd"]) - dt
			if m_cd <= 0.0:
				m_cd = _rng.randf_range(1.6, 2.8) if _is_mobile else _rng.randf_range(0.95, 1.65)
				_spawn_steam_cloud_cluster(Vector3(maw_w.x, WATER_Y + 8.0, maw_w.z), 1, ext * 0.075, 2.2, 0.35)
			d["maw_mist_cd"] = m_cd

			for fd in (d["feet"] as Array):
				var fw_w: Vector3 = piv.to_global(fd["waterline_local"] as Vector3)
				if not bool(fd["destroyed"]):
					var wmi: MeshInstance3D = fd["wake_mi"] as MeshInstance3D
					if wmi != null and is_instance_valid(wmi):
						_set_surface_world_pos(wmi, Vector3(fw_w.x, WATER_Y + 1.90, fw_w.z))
				else:
					# Damaged foot vents steam/smoke & sputtering embers from its live world position
					var vcd: float = float(fd["vent_cd"]) - dt
					if vcd <= 0.0:
						vcd = _rng.randf_range(0.85, 1.45)
						_spawn_steam_cloud_cluster(Vector3(fw_w.x, WATER_Y + 10.0, fw_w.z), 1, ext * 0.062, 2.4, 0.65)
					fd["vent_cd"] = vcd

			# Fire green heavy turbolasers from dorsal/flank batteries & launch TIE/D Droids
			if not _neutral_obs:
				_update_devastator_turrets(d, dt)
				_update_devastator_factory(d, dt)
		elif stg == 3:
			# STAGE 3: Exact 3D rigid-body hinge-axis topple pivoting over the 2 intact thruster feet!
			var tt: float = float(d["topple_t"]) + dt
			d["topple_t"] = tt

			var h_ang: float = float(d["hinge_angle"])
			var h_ang_vel: float = float(d["hinge_ang_vel"])
			var h_sink: float = float(d["hinge_sink"])
			var sink_vel: float = float(d["sink_vel"])

			# Inverted-pendulum gravity angular acceleration around the 2-foot hinge axis
			var alpha: float = 0.72 * sin(clampf(h_ang + 0.24, 0.24, PI * 0.49))
			if h_ang >= 0.92:
				# Strong hydrodynamic ocean drag once 350m dreadnought slams past 52 deg into the sea
				alpha *= 0.20
				h_ang_vel *= exp(-2.8 * dt)
			h_ang_vel = clampf(h_ang_vel + alpha * dt, 0.0, 1.35)
			if h_ang >= 1.30:
				h_ang_vel *= exp(-4.5 * dt)
			h_ang = minf(1.36, h_ang + h_ang_vel * dt)

			# Only gently sink into the churning ocean AFTER hull hits the water (> 0.62 rad),
			# cushioned by water buoyancy so wreckage stays dramatically half-submerged!
			if h_ang > 0.62:
				var max_sink: float = ext * 0.078
				var sink_rem: float = clampf(1.0 - h_sink / maxf(max_sink, 1.0), 0.0, 1.0)
				sink_vel = (sink_vel + 6.5 * sink_rem * dt) * exp(-1.6 * dt)
				h_sink = minf(max_sink, h_sink + sink_vel * dt)

			d["hinge_angle"] = h_ang
			d["hinge_angle_deg"] = rad_to_deg(h_ang)
			d["hinge_ang_vel"] = h_ang_vel
			d["hinge_sink"] = h_sink
			d["sink_vel"] = sink_vel

			# Exact 3D rigid-body transform rotating around (hinge_origin_world, hinge_axis_world)
			var orig_xf: Transform3D = d["hinge_orig_xf"] as Transform3D
			var h_orig: Vector3 = d["hinge_origin_world"] as Vector3
			var h_axis: Vector3 = d["hinge_axis_world"] as Vector3
			var rot_b := Basis(h_axis, h_ang)
			var rel_origin: Vector3 = orig_xf.origin - h_orig
			var new_basis: Basis = (rot_b * orig_xf.basis).orthonormalized()
			var new_pos: Vector3 = h_orig + rot_b * rel_origin + Vector3(0.0, -h_sink, 0.0)
			piv.global_transform = Transform3D(new_basis, new_pos)

			# Populate local pitch/roll components so sqrt(cur_pitch^2 + cur_roll^2) == hinge_angle_deg
			var local_h_axis: Vector3 = orig_xf.basis.inverse() * h_axis
			var local_2d := Vector2(local_h_axis.x, local_h_axis.z)
			if local_2d.length_squared() > 0.0001:
				local_2d = local_2d.normalized()
			else:
				local_2d = Vector2(0.0, 1.0)
			var h_deg: float = rad_to_deg(h_ang)
			d["cur_pitch"] = local_2d.x * h_deg
			d["cur_roll"] = local_2d.y * h_deg

			# Compute live diagnostic drift of intact hinge feet vs plunge drop of broken feet
			var i_locs: Array = d["intact_locals"] as Array
			var i_starts: Array = d["intact_start_world"] as Array
			var max_intact_drift: float = 0.0
			var max_hinge_err: float = 0.0
			for ik in range(min(i_locs.size(), i_starts.size())):
				var cur_iw: Vector3 = piv.to_global(i_locs[ik] as Vector3)
				var start_iw: Vector3 = i_starts[ik] as Vector3
				max_intact_drift = maxf(max_intact_drift, cur_iw.distance_to(start_iw))
				max_hinge_err = maxf(max_hinge_err, (cur_iw + Vector3(0.0, h_sink, 0.0)).distance_to(start_iw))
			d["intact_feet_drift"] = max_intact_drift
			d["intact_feet_hinge_err"] = max_hinge_err

			var b_locs: Array = d["broken_locals"] as Array
			var b_starts: Array = d["broken_start_world"] as Array
			var max_broken_drop: float = 0.0
			for bk in range(min(b_locs.size(), b_starts.size())):
				var cur_bw: Vector3 = piv.to_global(b_locs[bk] as Vector3)
				var start_bw: Vector3 = b_starts[bk] as Vector3
				max_broken_drop = maxf(max_broken_drop, start_bw.y - cur_bw.y)
			d["broken_feet_drop"] = max_broken_drop

			# Dim & sputter furnace suction vortex, mist curtain, and churn ring as cold sea floods the maw
			var fx_fade: float = clampf(1.0 - tt / 2.6, 0.0, 1.0)
			var vm: ShaderMaterial = d["vortex_mat"] as ShaderMaterial
			if vm != null:
				vm.set_shader_parameter("intensity", fx_fade)
			var mm_mat: ShaderMaterial = d["mist_mat"] as ShaderMaterial
			if mm_mat != null:
				mm_mat.set_shader_parameter("intensity", fx_fade)
			var cm_mat: ShaderMaterial = d["churn_mat"] as ShaderMaterial
			if cm_mat != null:
				cm_mat.set_shader_parameter("intensity", clampf(1.0 - tt / 3.4, 0.0, 1.0))
				cm_mat.set_shader_parameter("molten_glow", fx_fade)
			for fd in (d["feet"] as Array):
				if not bool(fd["destroyed"]):
					var wmi: MeshInstance3D = fd["wake_mi"] as MeshInstance3D
					var wmat: ShaderMaterial = fd["wake_mat"] as ShaderMaterial
					if wmi != null and is_instance_valid(wmi):
						var fw_w: Vector3 = piv.to_global(fd["waterline_local"] as Vector3)
						_set_surface_world_pos(wmi, Vector3(fw_w.x, WATER_Y + 1.90, fw_w.z))
					if wmat != null:
						wmat.set_shader_parameter("intensity", clampf(1.0 - tt / 3.6, 0.0, 1.0))

			# Compute live slamming hull impact line along the crashing edge
			var impact_w: Vector3 = piv.to_global(d["broken_impact_local"] as Vector3)
			var impact_sea := Vector3(impact_w.x, WATER_Y, impact_w.z)
			var h_axis_xz := Vector3(h_axis.x, 0.0, h_axis.z)
			if h_axis_xz.length_squared() > 0.0001:
				h_axis_xz = h_axis_xz.normalized()
			else:
				h_axis_xz = Vector3.FORWARD
			var spl_stg: int = int(d["splash_stage"])

			# Ocean Impact Beat 1: Initial bow/flank slam splash at hinge_angle >= 0.42 rad (~24 deg)
			if spl_stg == 0 and h_ang >= 0.42:
				d["splash_stage"] = 1
				var flank_a: Vector3 = impact_sea + h_axis_xz * (ext * 0.24)
				var flank_b: Vector3 = impact_sea - h_axis_xz * (ext * 0.24)
				_spawn_water_geyser(flank_a, ext * 0.16, ext * 0.30, 3.0, 0.48, true)
				_spawn_water_geyser(flank_b, ext * 0.14, ext * 0.26, 2.7, 0.35, true)
				_spawn_water_shockwave(impact_sea, 44.0, 265.0, 3.0)
				_spawn_steam_cloud_cluster(impact_sea + Vector3(0.0, 18.0, 0.0), 4, ext * 0.095, 3.4, 0.72)
				FlightAudio.play_sfx_3d(impact_sea, "exp_capital", 1.2, 2200.0)

			# Ocean Impact Beat 2: Massive main-hull broadside tsunami at hinge_angle >= 0.78 rad (~45 deg)
			elif spl_stg == 1 and h_ang >= 0.78:
				d["splash_stage"] = 2
				var fall_dir_w: Vector3 = d["fall_dir_world"] as Vector3
				var fall_xz := Vector3(fall_dir_w.x, 0.0, fall_dir_w.z)
				if fall_xz.length_squared() > 0.0001:
					fall_xz = fall_xz.normalized()
				var broadside_mid: Vector3 = Vector3(h_orig.x, WATER_Y, h_orig.z) + fall_xz * (ext * 0.36)
				var bs_left: Vector3 = broadside_mid + h_axis_xz * (ext * 0.30)
				var bs_right: Vector3 = broadside_mid - h_axis_xz * (ext * 0.30)
				_spawn_water_geyser(broadside_mid, ext * 0.22, ext * 0.40, 3.5, 0.62, true)
				_spawn_water_geyser(bs_left, ext * 0.18, ext * 0.34, 3.2, 0.42, true)
				_spawn_water_geyser(bs_right, ext * 0.18, ext * 0.34, 3.2, 0.42, true)
				_spawn_water_shockwave(broadside_mid, 56.0, 370.0, 3.8)
				_spawn_steam_cloud_cluster(broadside_mid + Vector3(0.0, 24.0, 0.0), 7, ext * 0.125, 4.2, 0.80)
				if _vfx != null:
					_vfx.spawn_explosion(broadside_mid + Vector3(0.0, 26.0, 0.0), 10.2, Color(0.32, 0.90, 1.0), false)
					_vfx.spawn_explosion(bs_left + Vector3(0.0, 18.0, 0.0), 8.6, Color(1.0, 0.50, 0.12), false)
				FlightAudio.play_sfx_3d(broadside_mid, "exp_capital", 2.0, 2600.0)

			# Progressive multi-stage hull chain detonations ripping across the toppling dreadnought
			var ccd: float = float(d["chain_cd"]) - dt
			if ccd <= 0.0:
				ccd = 0.22 if tt < 3.4 else 0.36
				_spawn_hull_chain_detonation(d, piv, ext, tt)
			d["chain_cd"] = ccd

			# Ocean Impact Beat 3: Climax Molecular Furnace Core Meltdown at tt >= 3.8s!
			if not bool(d["final_boom_done"]) and tt >= 3.8:
				d["final_boom_done"] = true
				d["stage"] = 4
				devastators_destroyed += 1

				var vm_node: MeshInstance3D = d["vortex_mesh"] as MeshInstance3D
				if vm_node != null and is_instance_valid(vm_node):
					vm_node.visible = false
				var mist_node: MeshInstance3D = d["mist_mesh"] as MeshInstance3D
				if mist_node != null and is_instance_valid(mist_node):
					mist_node.visible = false
				var churn_node: MeshInstance3D = d["churn_mesh"] as MeshInstance3D
				if churn_node != null and is_instance_valid(churn_node):
					churn_node.visible = false
				var smoke_node: Node3D = d["smoke"] as Node3D
				if smoke_node != null and is_instance_valid(smoke_node):
					smoke_node.visible = false
				for fd in (d["feet"] as Array):
					var wmi: MeshInstance3D = fd["wake_mi"] as MeshInstance3D
					if wmi != null and is_instance_valid(wmi):
						wmi.visible = false
				var ml2: OmniLight3D = d["maw_light"] as OmniLight3D
				if ml2 != null and is_instance_valid(ml2):
					ml2.light_energy = 2.5

				var core_wp: Vector3 = piv.global_position + Vector3(0.0, 22.0, 0.0)
				var core_sea := Vector3(core_wp.x, WATER_Y, core_wp.z)
				if _vfx != null:
					# Synchronized multi-epicenter 3D volumetric blast cluster: cyan-white core flash + 4 giant fiery blasts!
					_vfx.spawn_explosion(core_wp, 14.5, Color(0.36, 0.92, 1.0), true)
					_vfx.spawn_explosion(core_wp + Vector3(44.0, 24.0, -34.0), 12.2, Color(1.0, 0.50, 0.12), false)
					_vfx.spawn_explosion(core_wp + Vector3(-48.0, 18.0, 36.0), 11.4, Color(1.0, 0.84, 0.34), false)
					_vfx.spawn_explosion(core_wp + Vector3(28.0, 14.0, 46.0), 10.8, Color(1.0, 0.44, 0.10), false)
					_vfx.spawn_explosion(core_wp + Vector3(-34.0, 30.0, -40.0), 11.0, Color(1.0, 0.72, 0.22), false)
				_spawn_water_geyser(core_sea, ext * 0.26, ext * 0.44, 3.8, 0.75, true)
				_spawn_water_shockwave(core_sea, 62.0, 395.0, 4.2)
				_spawn_steam_cloud_cluster(core_sea + Vector3(0.0, 28.0, 0.0), 8, ext * 0.145, 4.8, 0.85)
				FlightAudio.play_sfx_3d(core_wp, "exp_capital", 2.5, 2800.0)
				FlightAudio.play_sfx_3d(core_wp, "shield_break", 0.5, 2400.0)

				_surface_root.add_child(CinemaFX.build_smoke_plumes(
					[
						Vector3(core_wp.x, WATER_Y + 6.0, core_wp.z),
						Vector3(core_wp.x + h_axis.x * ext * 0.18, WATER_Y + 4.0, core_wp.z + h_axis.z * ext * 0.18),
					],
					Color(0.10, 0.09, 0.09), Color(0.34, 0.32, 0.32), Color(1.0, 0.46, 0.12), 440.0, 1.55
				))
				ticket_delta_requested.emit("empire", 35)
				if devastators_destroyed >= devastators.size():
					notice_requested.emit("ALL WORLD DEVASTATORS DESTROYED! MON CALAMARI IS SAVED!", Color(0.32, 1.0, 0.62), 6.0)
					ticket_delta_requested.emit("empire", 120)
				else:
					notice_requested.emit("%s DESTROYED! (%d/%d WORLD DEVASTATORS DOWN)" % [str(d["name"]), devastators_destroyed, devastators.size()], Color(1.0, 0.78, 0.24), 4.5)

func _update_devastator_turrets(d: Dictionary, dt: float) -> void:
	if _vfx == null:
		return
	var cd: float = float(d["turret_cd"]) - dt
	if cd > 0.0:
		d["turret_cd"] = cd
		return
	d["turret_cd"] = _rng.randf_range(0.55, 1.15)
	var piv: Node3D = d["pivot"] as Node3D
	var target_pos: Vector3 = Vector3.ZERO
	var best_d2: float = 1400.0 * 1400.0
	var has_t: bool = false
	if _player != null and is_instance_valid(_player) and _player_faction != "empire":
		var pd2: float = piv.global_position.distance_squared_to(_player.global_position)
		if pd2 < best_d2:
			best_d2 = pd2
			target_pos = _player.global_position
			has_t = true
	for a in _ally_units:
		if a != null and is_instance_valid(a):
			var ad2: float = piv.global_position.distance_squared_to(a.global_position)
			if ad2 < best_d2:
				best_d2 = ad2
				target_pos = a.global_position
				has_t = true
	if not has_t:
		return
	var bats: Array = d["batteries"] as Array
	if bats.is_empty():
		return
	var b_loc: Vector3 = bats[_rng.randi() % bats.size()] as Vector3
	var muz_wp: Vector3 = piv.to_global(b_loc)
	var aim_dir: Vector3 = (target_pos + Vector3(_rng.randf_range(-18.0, 18.0), _rng.randf_range(-12.0, 12.0), _rng.randf_range(-18.0, 18.0)) - muz_wp).normalized()
	_vfx.fire_bolt(muz_wp, aim_dir, 460.0, Color(0.24, 1.0, 0.30), 2.4, 2.8, "empire", 14.0, false)

func _update_devastator_factory(d: Dictionary, dt: float) -> void:
	var fcd: float = float(d["factory_cd"]) - dt
	if fcd > 0.0:
		d["factory_cd"] = fcd
		return
	d["factory_cd"] = 22.0
	var piv: Node3D = d["pivot"] as Node3D
	var ext: float = float(d["extent"])
	var launch_wp: Vector3 = piv.to_global(Vector3(0.0, -0.04 * ext, -0.48 * ext))
	var fwd: Vector3 = -piv.global_transform.basis.z
	spawn_tie_droid_requested.emit(launch_wp, fwd)

func trigger_topple_preview(dev_idx: int = 0) -> Dictionary:
	# Deterministic helper for automated selftest & visual verification screenshots:
	# Runs exact Stage 1 -> Stage 2 -> Stage 3 sequence and advances hinge-axis topple to mid-crash!
	var res: Dictionary = {
		"shield_blocked": false,
		"shield_down": false,
		"feet_broken": 0,
		"toppling": false,
		"tilt_deg": 0.0,
		"hinge_angle_deg": 0.0,
		"hinge_axis_world": Vector3.ZERO,
		"hinge_origin_world": Vector3.ZERO,
		"intact_feet_drift": 0.0,
		"intact_feet_hinge_err": 0.0,
		"broken_feet_drop": 0.0,
	}
	if dev_idx < 0 or dev_idx >= devastators.size():
		return res
	var d: Dictionary = devastators[dev_idx]
	var feet: Array = d["feet"] as Array
	if not feet.is_empty():
		var f0: ExtendedTheaters.ReactorCoreTarget = feet[0]["target"] as ExtendedTheaters.ReactorCoreTarget
		var hp_before: float = f0.hp
		f0.apply_hit(80.0, true)
		res["shield_blocked"] = (f0.hp == hp_before and f0.shielded)
	var sg: ExtendedTheaters.ReactorCoreTarget = d["shield_gen"] as ExtendedTheaters.ReactorCoreTarget
	if sg != null and is_instance_valid(sg) and sg.alive:
		sg.apply_hit(999.0, true)
	res["shield_down"] = (int(d["stage"]) == 2)
	if feet.size() >= 3:
		(feet[0]["target"] as ExtendedTheaters.ReactorCoreTarget).apply_hit(999.0, true)
		(feet[2]["target"] as ExtendedTheaters.ReactorCoreTarget).apply_hit(999.0, true)
	res["feet_broken"] = int(d["feet_destroyed"])
	res["toppling"] = (int(d["stage"]) == 3)
	for _k in range(72):
		update_battle(0.033, false)
	var h_deg: float = float(d["hinge_angle_deg"])
	res["tilt_deg"] = h_deg
	res["hinge_angle_deg"] = h_deg
	res["hinge_axis_world"] = d["hinge_axis_world"]
	res["hinge_origin_world"] = d["hinge_origin_world"]
	res["intact_feet_drift"] = float(d["intact_feet_drift"])
	res["intact_feet_hinge_err"] = float(d["intact_feet_hinge_err"])
	res["broken_feet_drop"] = float(d["broken_feet_drop"])
	return res
