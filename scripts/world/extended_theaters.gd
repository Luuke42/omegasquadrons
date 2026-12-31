class_name ExtendedTheaters
extends Node3D

# Godot Squadrons v0.15.0 - Extended Theaters & Flyable Capital Interiors:
# - Film-accurate Episode I Flyable Lucrehulk (assets/env/lucrehulk_ep1_flyable.glb)
#   with 100% unchanged exterior hull & Core Sphere, recessed built-in jaw hangar mouths,
#   tucked curved ribbed hangar ring (C-9979s, MTTs, AATs, animated Vulture Droids),
#   and hidden Core Ship Main Reactor Cathedral with 8 arching bronze coolant conduits.
# - Shield-Generator-First gameplay gate with recessed cyan hexagonal hangar forcefields.
# Compatible with Desktop Forward+ and Mobile Vulkan. Strictly 7-bit ASCII.

signal reactor_destroyed_notice(title: String, col: Color)
signal objective_ticket_delta(team_damaged: String, ticket_loss: int)

const REALWORLD_TERRAIN_SCR := preload("res://scripts/world/realworld_terrain.gd")
const LOD_CELLS_SCR := preload("res://scripts/world/lod_cells.gd")
const STARKILLER_DIRECTOR_SCR := preload("res://scripts/world/starkiller_director.gd")
var _realworld_terrain: Node3D = null

func get_realworld_terrain() -> Node3D:
	return _realworld_terrain

const MUSTAFAR_LAVA_SHADER := """
// Draft Paket G: Mustafar DEM Flow-Advected Molten Lava Shader (Plan G.1 - G.2 + UEBERGABE_2 5.9 facet fix)
// Drop-in replacement for MUSTAFAR_LAVA_SHADER in scripts/world/extended_theaters.gd.
// IMPORTANT mesh requirement in extended_theaters.gd:
//   Subdivide MustafarMagmaGlow PlaneMesh (subdivide_width = 96, subdivide_depth = 96) to prevent 20km
//   perspective-clip depth wobble at grazing camera angles (sun/away views), paired with the submerged
//   riverbed depression + removal of solid-yellow lava_rim in realworld_terrain_shader_f.gdshader!
// - Reads baked DEM flow map (mustafar_lava_flow.png: RG=direction, B=speed, A=river_mask)
// - Dual-phase flow advection drifts cooling dark basalt crust plates along canyon bends
//   (fast in channel center, slow & heavily crusted along canyon banks!)
// - Enforces Plan G.1 strictly: 75..85% dark jagged basalt crust, ONLY 15..25% glowing molten cracks!
// - Physical blackbody temperature ramp: deep cherry-red -> magma orange -> golden-yellow (NEVER white-clipped!)
// - Preserves #ifdef ENGINE_HAZE and Nyquist distance anti-shimmer filtering.
// - Full code-update fallback: works cleanly even when flow_tex / scan_lava004_* are absent!
// Strictly 7-bit ASCII, LF endings.

shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D flow_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D lava_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D lava_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D lava_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D lava_emi_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;

uniform float has_flow_tex = 0.0;
uniform float has_lava_scan = 0.0;
uniform vec2 dem_origin = vec2(-10000.0, -11200.0);
uniform float world_size = 20000.0;
uniform float time_scale = 0.14;
uniform float uv_scale = 0.018;
uniform float flow_amp = 0.42;

varying vec3 v_wpos;

void vertex() {
	v_wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float lf_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float lf_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return mix(
		mix(lf_h21(i), lf_h21(i + vec2(1.0, 0.0)), f.x),
		mix(lf_h21(i + vec2(0.0, 1.0)), lf_h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

// Voronoi drifting basalt crust plates: returns x=distance to nearest tear seam, y=plate cell id
vec2 basalt_plates(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 best_r = vec2(0.0);
	vec2 best_id = vec2(0.0);
	float d1 = 8.0;
	for (int y = -1; y <= 1; y++) {
		for (int x = -1; x <= 1; x++) {
			vec2 o = vec2(float(x), float(y));
			vec2 c = i + o;
			vec2 rnd = vec2(lf_h21(c + vec2(13.7, 29.1)), lf_h21(c + vec2(47.3, 19.5)));
			vec2 r = o + 0.14 + 0.72 * rnd - f;
			float dd = dot(r, r);
			if (dd < d1) {
				d1 = dd;
				best_r = r;
				best_id = c;
			}
		}
	}
	float seam = 8.0;
	for (int y = -1; y <= 1; y++) {
		for (int x = -1; x <= 1; x++) {
			vec2 o = vec2(float(x), float(y));
			vec2 c = i + o;
			vec2 rnd = vec2(lf_h21(c + vec2(13.7, 29.1)), lf_h21(c + vec2(47.3, 19.5)));
			vec2 r = o + 0.14 + 0.72 * rnd - f;
			vec2 diff = r - best_r;
			if (dot(diff, diff) > 0.0001) {
				seam = min(seam, dot(0.5 * (best_r + r), normalize(diff)));
			}
		}
	}
	return vec2(seam, lf_h21(best_id));
}

vec2 unpack_nrm(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.04, 1.0 - clamp(dot(xy, xy), 0.0, 0.96)));
	return xy / max(0.38, z);
}

void fragment() {
	float cam_d = length(CAMERA_POSITION_WORLD - v_wpos);
	vec3 view_dir_w = (CAMERA_POSITION_WORLD - v_wpos) / max(0.001, cam_d);
	float ndv = clamp(abs(dot(vec3(0.0, 1.0, 0.0), view_dir_w)), 0.0, 1.0);
	float graze_aa = pow(1.0 - ndv, 2.0);
	float dist_aa = smoothstep(140.0, 1200.0, cam_d);

	// Lookup DEM-baked channel flow vector & center/bank speed profile
	vec2 u01 = clamp((v_wpos.xz - dem_origin) / max(1.0, world_size), vec2(0.001), vec2(0.999));
	vec4 f_s = (has_flow_tex > 0.5) ? texture(flow_tex, u01) : vec4(0.59, 0.98, 0.72, 1.0);
	vec2 flow_dir = f_s.rg * 2.0 - 1.0;
	float f_len = length(flow_dir);
	flow_dir = (f_len > 0.02) ? (flow_dir / f_len) : vec2(0.18, 0.98);
	// Fast channel core, slow viscous banks (Plan G.2)
	float chan_speed = mix(0.20, 1.0, clamp(f_s.b, 0.0, 1.0));
	vec2 vel = flow_dir * (flow_amp * chan_speed);

	// Dual-phase flow-map advection so basalt crust plates genuinely drift along bends without stretching!
	float t_flow = TIME * time_scale;
	float ph0 = fract(t_flow);
	float ph1 = fract(t_flow + 0.5);
	float blend = abs(2.0 * ph0 - 1.0);

	vec2 base_uv = v_wpos.xz * uv_scale;
	vec2 uv0 = base_uv - vel * ph0;
	vec2 uv1 = base_uv - vel * ph1 + vec2(0.37, 0.61);

	// Secondary large-scale raft breakup + strongly domain-warped drifting cooling basalt crust plates (Mustafar 2.0!)
	vec2 macro_uv = v_wpos.xz * (uv_scale * 0.24) - flow_dir * (TIME * time_scale * 0.08 * chan_speed);
	float raft_macro = lf_n2(macro_uv) * 0.65 + lf_n2(macro_uv * 2.1 + vec2(4.1, -2.7)) * 0.35;
	vec2 pw1 = vec2(lf_n2(base_uv * 0.45 + vec2(1.7, -3.2)), lf_n2(base_uv * 0.45 + vec2(-2.9, 4.1))) - 0.5;
	vec2 pw2 = vec2(lf_n2(base_uv * 1.45 + vec2(5.3, 2.1)), lf_n2(base_uv * 1.45 + vec2(-4.4, -1.8))) - 0.5;
	vec2 pw3 = vec2(lf_n2(base_uv * 3.80 + vec2(-1.2, 6.7)), lf_n2(base_uv * 3.80 + vec2(7.1, -3.5))) - 0.5;
	vec2 plate_warp = pw1 * 0.85 + pw2 * 0.38 + pw3 * 0.14;
	vec2 pl0 = basalt_plates(uv0 * 0.42 + plate_warp);
	vec2 pl1 = basalt_plates(uv1 * 0.42 + plate_warp);
	float plate_seam = mix(pl0.x, pl1.x, blend);
	float plate_id = mix(pl0.y, pl1.y, blend);
	// Irregular tectonic stress: only actively shearing seams tear wide; calm basins crust over dark!
	float stress = smoothstep(0.24, 0.86, raft_macro * 0.72 + lf_n2(uv0 * 1.15) * 0.28);
	float seam_width = mix(0.012, 0.078, chan_speed) * (0.28 + 1.15 * stress);
	float plate_tear = (1.0 - smoothstep(seam_width * 0.22, seam_width, plate_seam)) * (0.45 + 0.55 * stress);
	float plate_dark = smoothstep(seam_width * 0.85, seam_width * 2.4, plate_seam);

	float crack_heat = 0.0;
	vec3 crust_alb = vec3(0.032, 0.024, 0.022);
	float crust_rgh = 0.90;
	vec2 n_slope = vec2(0.0);

	if (has_lava_scan > 0.5) {
		float mip_b = mix(0.0, 0.55, max(dist_aa * 0.7, graze_aa * 0.8));
		vec3 alb0 = texture(lava_alb_tex, uv0, mip_b).rgb;
		vec3 alb1 = texture(lava_alb_tex, uv1, mip_b).rgb;
		crust_alb = mix(alb0, alb1, blend) * vec3(0.24, 0.20, 0.19) * mix(0.76, 1.12, plate_id);

		vec3 emi0 = texture(lava_emi_tex, uv0, mip_b).rgb;
		vec3 emi1 = texture(lava_emi_tex, uv1, mip_b).rgb;
		float raw_e = dot(mix(emi0, emi1, blend), vec3(0.45, 0.45, 0.10));

		float rgh0 = texture(lava_rgh_tex, uv0, mip_b).r;
		float rgh1 = texture(lava_rgh_tex, uv1, mip_b).r;
		crust_rgh = mix(0.68, 0.96, mix(rgh0, rgh1, blend));

		if (cam_d < 900.0) {
			vec2 n0 = unpack_nrm(texture(lava_nrm_tex, uv0, mip_b + 0.15).rg);
			vec2 n1 = unpack_nrm(texture(lava_nrm_tex, uv1, mip_b + 0.15).rg);
			n_slope = mix(n0, n1, blend) * (1.0 - smoothstep(280.0, 900.0, cam_d));
		}

		// Combine drifting basalt plate tears with fine scan cracks (75..85% dark jagged crust, glowing magma seams!)
		float shore_cool = mix(0.14, -0.05, chan_speed);
		float raft_mod = (raft_macro - 0.5) * 0.24 + shore_cool;
		float fine_crack = smoothstep(0.28 + raft_mod, 0.72 + raft_mod * 0.5, raw_e);
		crack_heat = clamp(max(plate_tear * (0.85 + 0.25 * fine_crack), fine_crack * (1.0 - plate_dark * 0.55)), 0.0, 1.0);
	} else {
		// Clean procedural fallback if scan_lava004 is absent
		float n0 = lf_n2(uv0 * 4.2) * 0.65 + lf_n2(uv0 * 9.5 + vec2(3.1, -1.7)) * 0.35;
		float n1 = lf_n2(uv1 * 4.2) * 0.65 + lf_n2(uv1 * 9.5 + vec2(3.1, -1.7)) * 0.35;
		float nm = mix(n0, n1, blend);
		float ridge = 1.0 - abs(nm * 2.0 - 1.0);
		float thresh = mix(0.78, 0.64, chan_speed) + (raft_macro - 0.5) * 0.14;
		float fine_crack = smoothstep(thresh, min(0.98, thresh + 0.22), ridge);
		crack_heat = clamp(max(plate_tear * 0.92, fine_crack * (1.0 - plate_dark * 0.50)), 0.0, 1.0);
		crust_alb = vec3(0.026, 0.019, 0.017) * (0.72 + 0.50 * nm) * mix(0.78, 1.12, plate_id);
	}

	// Subtle breathing pulse along the fast magma core + cool crusted shore transition (f_s.a)
	float shore_crust = (has_flow_tex > 0.5) ? smoothstep(0.04, 0.36, f_s.a) : 1.0;
	float pulse = 0.90 + 0.10 * sin(TIME * 1.4 + raft_macro * 8.0);
	float temp = clamp(crack_heat * pulse * mix(0.28, 1.0, shore_crust), 0.0, 1.0);

	// Physical temperature color ramp: deep cherry-red -> magma orange -> hot golden-yellow (NEVER white-clipped!)
	vec3 c_red = vec3(0.56, 0.042, 0.004);
	vec3 c_orange = vec3(1.00, 0.27, 0.016);
	vec3 c_yellow = vec3(1.00, 0.68, 0.14);
	vec3 magma_col = mix(c_red, c_orange, smoothstep(0.08, 0.56, temp));
	magma_col = mix(magma_col, c_yellow, smoothstep(0.56, 0.96, temp));

	// Energy calibrated for AgX filmic tone mapping (glowing orange-gold magma veins pop crisply!)
	float em_gain = mix(0.0, 4.60, pow(temp, 1.15)) * mix(0.80, 1.18, chan_speed);

	// Anti-shimmer distance filtering: converge sub-pixel veins to natural mean glow far away
	float px_uv = max(length(dFdx(base_uv)), length(dFdy(base_uv)));
	float seen = 1.0 - smoothstep(0.08, 0.36, px_uv);
	vec3 mean_glow = vec3(0.55, 0.14, 0.018) * mix(0.60, 1.15, chan_speed);
	vec3 final_em = mix(mean_glow, magma_col * em_gain, seen);

	vec3 world_n = normalize(vec3(n_slope.x * 0.65, 1.0, n_slope.y * 0.65));
	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

#ifdef ENGINE_HAZE
	float aerial = 0.0;
#else
	float aerial = pow(smoothstep(950.0, 6200.0, cam_d), 1.45) * 0.44;
#endif
	vec3 haze_tint = vec3(0.42, 0.14, 0.045) * 0.38;
	vec3 base_alb = mix(crust_alb, vec3(0.10, 0.018, 0.005), temp * 0.60);

	ALBEDO = mix(base_alb, haze_tint, aerial);
	ROUGHNESS = clamp(mix(crust_rgh, 0.48, temp) + dist_aa * 0.22 + graze_aa * 0.18, 0.44, 0.97);
	METALLIC = 0.05 * (1.0 - temp) * (1.0 - dist_aa * 0.6);
	SPECULAR = mix(0.28, 0.10, max(dist_aa, graze_aa));
	EMISSION = final_em * (1.0 - aerial * 0.55);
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
	float gran = fbm3(n * 6.8 + vec3(TIME * 0.07, -TIME * 0.04, TIME * 0.03));
	float fine = fbm3(n * 16.0 - vec3(TIME * 0.09, TIME * 0.05, -TIME * 0.04));
	float spots = smoothstep(0.36, 0.82, fbm3(n * 3.1 - vec3(TIME * 0.025, TIME * 0.05, 0.0)));
	// Physical solar limb darkening (Eddington profile) + bright chromospheric rim flare
	float limb = 0.35 + 0.65 * pow(ndv, 0.72);
	float rim_flare = pow(1.0 - ndv, 4.2) * (0.65 + 0.35 * fine);
	vec3 deep_red = vec3(0.62, 0.10, 0.012);
	vec3 orange_p = vec3(1.0, 0.44, 0.06);
	vec3 white_hot = vec3(1.0, 0.90, 0.58);
	float cells = clamp(gran * 0.68 + fine * 0.32 - spots * 0.24, 0.0, 1.0);
	vec3 col = mix(deep_red, orange_p, smoothstep(0.18, 0.68, cells));
	col = mix(col, white_hot, clamp(pow(cells, 2.2) * limb + rim_flare * 0.30, 0.0, 1.0));
	ALBEDO = col * (0.55 + limb * 1.55 + rim_flare * 1.20);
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
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled, skip_vertex_transform;

uniform vec3 bolt_col : source_color = vec3(0.35, 0.65, 1.0);
uniform vec3 core_col : source_color = vec3(1.0, 0.99, 1.0);
uniform vec3 violet_col : source_color = vec3(0.52, 0.34, 1.0);
uniform float is_core = 1.0;
uniform float intensity = 3.6;

// THIN_LINE_VERTEX

void fragment() {
	float gx = exp(-pow((UV.x - 0.5) * 4.2, 2.0));
	float end_cap = smoothstep(0.0, 0.06, UV.y) * (1.0 - smoothstep(0.88, 1.0, UV.y));
	float seg_b = max(COLOR.r, 0.08);
	float crackle = 0.88 + 0.12 * sin(UV.y * 54.0 - TIME * 46.0);
	if (is_core > 0.5) {
		float hot = exp(-pow((UV.x - 0.5) * 6.8, 2.0));
		vec3 halo_mix = mix(violet_col, bolt_col, clamp(gx * 1.15, 0.0, 1.0));
		vec3 col = mix(halo_mix, core_col, clamp(hot * 1.25, 0.0, 1.0));
		float e = (gx * 0.72 + hot * 1.38) * end_cap * seg_b * crackle;
		ALBEDO = col * intensity * e;
		ALPHA = clamp(gx * end_cap * seg_b, 0.0, 1.0);
	} else {
		float outer = exp(-pow((UV.x - 0.5) * 2.5, 2.0));
		vec3 col = mix(violet_col, bolt_col, clamp(gx * 1.10, 0.0, 1.0));
		float e = (gx * 0.86 + outer * 0.32) * end_cap * seg_b * crackle;
		ALBEDO = col * intensity * e;
		ALPHA = clamp(outer * end_cap * seg_b * 0.85, 0.0, 1.0);
	}
	ALPHA *= v_thin;
}
"""

const WELD_FLARE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform vec3 flare_col : source_color = vec3(0.76, 0.92, 1.0);
uniform vec3 warm_col : source_color = vec3(1.0, 0.66, 0.24);
uniform float intensity = 1.0;

void vertex() {
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
	float sz = length(MODEL_MATRIX[2].xyz);
	vec3 inst_pos = MODEL_MATRIX[3].xyz;
	vec3 cam_pos_w = MAIN_CAM_INV_VIEW_MATRIX[3].xyz;
	vec3 to_cam = cam_pos_w - inst_pos;
	float dist = max(length(to_cam), 0.001);
	vec3 fwd_w = to_cam / dist;
	vec3 ref_up = abs(fwd_w.y) > 0.985 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
	vec3 right_w = normalize(cross(ref_up, fwd_w));
	vec3 up_w = cross(fwd_w, right_w);
	mat4 bm = mat4(
		vec4(right_w, 0.0),
		vec4(up_w, 0.0),
		vec4(fwd_w, 0.0),
		vec4(inst_pos, 1.0)
	);
	MODELVIEW_MATRIX = VIEW_MATRIX * bm * mat4(
		vec4(sx, 0.0, 0.0, 0.0),
		vec4(0.0, sy, 0.0, 0.0),
		vec4(0.0, 0.0, sz, 0.0),
		vec4(0.0, 0.0, 0.0, 1.0)
	);
}

void fragment() {
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	float core = exp(-r * r * 18.0);
	float halo = exp(-r * r * 3.8);
	float cross_h = exp(-abs(p.y) * 14.0) * exp(-abs(p.x) * 2.4) * 0.65;
	float edge = 1.0 - smoothstep(0.32, 0.96, r);
	vec3 col = mix(warm_col, flare_col, clamp(halo * 1.1, 0.0, 1.0));
	col = mix(col, vec3(1.0, 1.0, 1.0), clamp(core * 1.2, 0.0, 1.0));
	float e = (core * 1.45 + halo * 0.55 + cross_h) * edge * intensity;
	ALBEDO = col * e * 3.8;
	ALPHA = clamp(e, 0.0, 1.0);
}
"""

const HANGAR_SHIELD_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled;

uniform vec3 shield_col : source_color = vec3(0.18, 0.82, 1.0);
uniform float alpha_gain = 0.52;
uniform float uv_scale = 12.0;

void fragment() {
	vec2 hq = UV * uv_scale;
	vec2 s = vec2(1.0, 1.7320508);
	vec2 hh = s * 0.5;
	vec2 ga = mod(hq, s) - hh;
	vec2 gb = mod(hq - hh, s) - hh;
	vec2 gv = dot(ga, ga) < dot(gb, gb) ? ga : gb;
	vec2 ag = abs(gv);
	float hd = max(dot(ag, vec2(0.5, 0.8660254)), ag.x);
	float hex_line = smoothstep(0.41, 0.485, hd);
	vec2 edge = abs(UV - vec2(0.5)) * 2.0;
	float border = smoothstep(0.72, 1.0, max(edge.x, edge.y));
	float scan = 0.82 + 0.18 * sin(TIME * 3.8 + UV.y * 18.0);
	float energy = (0.16 + hex_line * 0.72 + border * 0.85) * scan;
	ALBEDO = mix(shield_col, vec3(0.78, 0.96, 1.0), hex_line * 0.45) * (1.2 + border * 0.8);
	ALPHA = clamp(energy * alpha_gain, 0.0, 0.78);
}
"""

const HULL_SHIELD_OVERLAY_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;

uniform vec3 shield_col : source_color = vec3(0.22, 0.72, 1.0);
uniform float shield_strength = 1.0;
uniform float hit_flash = 0.0;
uniform float hex_scale = 0.14;
uniform float skin_offset = 0.06;
uniform vec3 hit_pos_world = vec3(0.0, 0.0, 0.0);
uniform float has_hit_pos = 0.0;
uniform float hit_wave_radius = 65.0;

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
	float scan = 0.84 + 0.16 * sin(v_surf_pos.y * 0.12 - TIME * 2.4 + v_surf_pos.z * 0.04);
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

static var _shared_hull_shield_shader: Shader = null

static func _get_hull_shield_shader() -> Shader:
	if _shared_hull_shield_shader == null:
		_shared_hull_shield_shader = Shader.new()
		_shared_hull_shield_shader.code = HULL_SHIELD_OVERLAY_SHADER
	return _shared_hull_shield_shader

class ReactorCoreTarget extends Node3D:
	signal core_destroyed(core_name: String, world_pos: Vector3)
	signal shielded_hit_blocked(msg: String)
	var display_name: String = "MAIN REACTOR"
	var faction: String = "empire"
	var alive: bool = true
	var hp: float = 420.0
	var max_hp: float = 420.0
	var hit_radius: float = 34.0
	var shield_gen: bool = false
	var is_shield_gen: bool = false
	var shielded: bool = false
	var velocity_world: Vector3 = Vector3.ZERO
	var _rings: Array[Node3D] = []
	var _core_mat: StandardMaterial3D = null
	var _shield_shell: MeshInstance3D = null
	var _shield_mat: ShaderMaterial = null
	var _shield_overlay_meshes: Array[MeshInstance3D] = []
	var _shield_hit_flash: float = 0.0
	var _overlay_suppressed: bool = false
	var _omni: OmniLight3D = null
	var _vfx: SpaceVFX = null
	var _pulse_t: float = 0.0
	var _block_cd: float = 0.0
	var _base_col: Color = Color(0.28, 0.82, 1.0)
	var _base_energy: float = 12.0
	var _base_core_em: float = 2.8

	func setup_core(p_name: String, p_faction: String, p_hp: float, radius: float, col: Color, p_vfx: SpaceVFX, start_shielded: bool = false, custom_visual: bool = false, hide_marker_mesh: bool = false, custom_glb: String = "", glb_ext: float = 0.0, glb_y_off: float = 0.0) -> void:
		display_name = p_name
		faction = p_faction
		hp = p_hp
		max_hp = p_hp
		hit_radius = radius
		shielded = start_shielded
		_base_col = col
		_base_energy = 5.5
		_vfx = p_vfx

		_shield_overlay_meshes.clear()
		var mounted_glb: bool = false
		if not custom_glb.is_empty() and ResourceLoader.exists(custom_glb):
			var ext_use: float = glb_ext if glb_ext > 0.1 else (radius * 2.2)
			var g_inst: Node3D = ShipCatalog.instantiate_glb(custom_glb, ext_use, 0.0, false)
			if g_inst != null:
				g_inst.name = "CustomCoreMeshAAA"
				g_inst.position.y += glb_y_off
				ExtendedTheaters._apply_aniso_recursive(g_inst)
				add_child(g_inst)
				var g_stk: Array[Node] = [g_inst]
				while not g_stk.is_empty():
					var gn: Node = g_stk.pop_back()
					if gn is MeshInstance3D:
						_shield_overlay_meshes.append(gn as MeshInstance3D)
					for gc in gn.get_children():
						g_stk.append(gc)
				mounted_glb = true
		if hide_marker_mesh or mounted_glb:
			_core_mat = null
		elif custom_visual:
			_base_core_em = 1.6
			var pm := SphereMesh.new()
			pm.radius = radius * 0.36
			pm.height = radius * 0.72
			pm.radial_segments = 24
			pm.rings = 16
			_core_mat = StandardMaterial3D.new()
			_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			_core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			_core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
			_core_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
			_core_mat.albedo_color = Color(col.r, col.g, col.b, 0.28)
			_core_mat.emission_enabled = true
			_core_mat.emission = col
			_core_mat.emission_energy_multiplier = _base_core_em
			var pulse_mi := MeshInstance3D.new()
			pulse_mi.mesh = pm
			pulse_mi.material_override = _core_mat
			pulse_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(pulse_mi)
			_shield_overlay_meshes.append(pulse_mi)
		else:
			_base_core_em = 2.8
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
			_core_mat.emission_energy_multiplier = _base_core_em
			var core_mi := MeshInstance3D.new()
			core_mi.mesh = sm
			core_mi.material_override = _core_mat
			core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(core_mi)
			_shield_overlay_meshes.append(core_mi)

			var r_mat := StandardMaterial3D.new()
			r_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			r_mat.albedo_color = col
			r_mat.emission_enabled = true
			r_mat.emission = col
			r_mat.emission_energy_multiplier = 1.9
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
				_shield_overlay_meshes.append(rmi)

		# Skin-hugging Fresnel hexagonal deflector material_overlay on core geometry (ZERO oversized bubbles!)
		_shield_shell = null
		_shield_mat = ShaderMaterial.new()
		_shield_mat.shader = ExtendedTheaters._get_hull_shield_shader()
		_shield_mat.set_shader_parameter("shield_col", Color(0.22, 0.72, 1.0))
		_shield_mat.set_shader_parameter("shield_strength", 1.0 if shielded else 0.0)
		_shield_mat.set_shader_parameter("hit_flash", 0.0)
		_shield_mat.set_shader_parameter("hex_scale", clampf(4.8 / maxf(radius, 4.0), 0.08, 0.36))
		_shield_mat.set_shader_parameter("skin_offset", clampf(radius * 0.010, 0.02, 0.22))
		_shield_mat.set_shader_parameter("hit_wave_radius", maxf(radius * 1.45, 16.0))
		_shield_mat.set_shader_parameter("has_hit_pos", 0.0)
		_sync_shield_overlay()

		if not hide_marker_mesh:
			_omni = OmniLight3D.new()
			_omni.light_color = col
			_omni.light_energy = _base_energy
			_omni.omni_range = radius * 14.0
			_omni.light_volumetric_fog_energy = 0.0
			_omni.shadow_enabled = false
			add_child(_omni)
		if _vfx != null:
			_vfx.register_target(self)

	func setup_shield_gen(p_name: String, p_faction: String, p_hp: float, radius: float, p_vfx: SpaceVFX, custom_glb: String = "") -> void:
		display_name = p_name
		faction = p_faction
		hp = p_hp
		max_hp = p_hp
		hit_radius = radius
		shield_gen = true
		is_shield_gen = true
		shielded = false
		_base_col = Color(0.24, 0.86, 1.0)
		_base_energy = 10.0
		_base_core_em = 1.5
		_vfx = p_vfx

		var sg_path := custom_glb if (not custom_glb.is_empty() and ResourceLoader.exists(custom_glb)) else "res://assets/env/cis_shield_generator.glb"
		if ResourceLoader.exists(sg_path):
			var packed := ResourceLoader.load(sg_path) as PackedScene
			if packed != null:
				var gen_mesh := packed.instantiate() as Node3D
				gen_mesh.name = "ShieldGenMeshAAA"
				var saabb: AABB = ShipCatalog._calc_aabb(gen_mesh)
				var raw_d: float = maxf(0.1, maxf(saabb.size.x, maxf(saabb.size.y, saabb.size.z)))
				if not custom_glb.is_empty() and raw_d > 2.5:
					var sc_fit: float = (radius * 2.1) / raw_d
					gen_mesh.scale = Vector3.ONE * sc_fit
					gen_mesh.position = Vector3(0.0, -saabb.position.y * sc_fit - radius * 0.35, 0.0)
				else:
					gen_mesh.scale = Vector3.ONE * (radius * 1.05)
					gen_mesh.position = Vector3(0.0, -radius * 0.44, 0.0)
				CinemaFX._disable_shadow_recursive(gen_mesh)
				ExtendedTheaters._apply_aniso_recursive(gen_mesh)
				add_child(gen_mesh)

		_core_mat = StandardMaterial3D.new()
		_core_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_core_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		_core_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
		_core_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		_core_mat.albedo_color = Color(0.22, 0.88, 1.0, 0.14)
		_core_mat.emission_enabled = true
		_core_mat.emission = Color(0.18, 0.84, 1.0)
		_core_mat.emission_energy_multiplier = _base_core_em
		var halo_mi := MeshInstance3D.new()
		var hsm := SphereMesh.new()
		hsm.radius = radius * 0.24
		hsm.height = radius * 0.48
		hsm.radial_segments = 24
		hsm.rings = 14
		halo_mi.mesh = hsm
		halo_mi.material_override = _core_mat
		halo_mi.position = Vector3(0.0, radius * 0.14, 0.0)
		halo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(halo_mi)

		_omni = OmniLight3D.new()
		_omni.light_color = _base_col
		_omni.light_energy = _base_energy
		_omni.omni_range = radius * 14.0
		_omni.light_volumetric_fog_energy = 0.0
		_omni.shadow_enabled = false
		add_child(_omni)
		if _vfx != null:
			_vfx.register_target(self)

	func _set_overlay_suppressed(suppressed: bool) -> void:
		_overlay_suppressed = suppressed
		_sync_shield_overlay()

	func _sync_shield_overlay() -> void:
		var active_ov: bool = (not _overlay_suppressed) and (shielded or _shield_hit_flash > 0.01) and _shield_mat != null
		if _shield_mat != null:
			_shield_mat.set_shader_parameter("shield_strength", 1.0 if shielded else 0.0)
			_shield_mat.set_shader_parameter("hit_flash", _shield_hit_flash)
		var ov_ref: Material = _shield_mat if active_ov else null
		for mi in _shield_overlay_meshes:
			if mi != null and is_instance_valid(mi):
				mi.material_overlay = ov_ref

	func set_shielded(on: bool) -> void:
		if is_shield_gen or shield_gen or ("shield" in display_name.to_lower()):
			shielded = false
		else:
			shielded = on
		if not shielded:
			_shield_hit_flash = 0.0
		if _shield_shell != null:
			_shield_shell.visible = false
		_sync_shield_overlay()

	func apply_hit_at(dmg: float, from_player: bool, hit_pos: Vector3, _hit_normal: Vector3 = Vector3.ZERO) -> void:
		if not alive or dmg <= 0.0:
			return
		# Shield generators are ALWAYS directly destructible even while shields are active!
		var is_sg_node: bool = is_shield_gen or shield_gen or ("shield" in display_name.to_lower())
		if shielded and not is_sg_node:
			_shield_hit_flash = 1.0
			if _shield_mat != null:
				_shield_mat.set_shader_parameter("hit_pos_world", hit_pos)
				_shield_mat.set_shader_parameter("has_hit_pos", 1.0)
			_sync_shield_overlay()
			if from_player and _block_cd <= 0.0:
				_block_cd = 1.6
				shielded_hit_blocked.emit("REACTOR SHIELDED - DESTROY SHIELD GENERATORS FIRST!")
			return
		hp -= dmg
		if _core_mat != null:
			_core_mat.emission_energy_multiplier = 6.8
		if hp <= 0.0:
			alive = false
			hp = 0.0
			visible = false
			CollisionBaker.set_colliders_enabled(self, false)
			var wp := global_position
			if _vfx != null:
				_vfx.spawn_explosion(wp, 7.5 if is_sg_node else 11.5, Color(0.28, 0.88, 1.0) if is_sg_node else Color(1.0, 0.62, 0.18), true)
				_vfx.spawn_explosion(wp + Vector3(24.0, 12.0, -18.0), 6.2, _base_col, true)
				_vfx.spawn_explosion(wp + Vector3(-22.0, -10.0, 22.0), 6.0, Color(1.0, 0.44, 0.12), true)
			core_destroyed.emit(display_name, wp)

	func apply_hit(dmg: float, from_player: bool = false) -> void:
		apply_hit_at(dmg, from_player, global_position, Vector3.UP)

	func _process(delta: float) -> void:
		if not alive:
			return
		var dt := minf(delta, 0.05)
		_pulse_t += dt
		if _block_cd > 0.0:
			_block_cd -= dt
		if _shield_hit_flash > 0.0:
			_shield_hit_flash = maxf(0.0, _shield_hit_flash - dt / 0.45)
			_sync_shield_overlay()
		for i in range(_rings.size()):
			var spd := 0.55 + float(i) * 0.28
			_rings[i].rotate_y(spd * dt * (1.0 if i % 2 == 0 else -1.0))
			if not is_shield_gen:
				_rings[i].rotate_x(spd * 0.42 * dt)
		var pw := 0.88 + 0.18 * sin(_pulse_t * 4.8)
		if _core_mat != null:
			_core_mat.emission_energy_multiplier = lerpf(_core_mat.emission_energy_multiplier, _base_core_em * pw, 1.0 - exp(-8.0 * dt))
		if _omni != null:
			_omni.light_energy = _base_energy * pw

var _tid: String = ""
var _anim_t: float = 0.0
var _seismic_cd: float = 3.2
var _lightning_cd: float = 1.4
var _welding_lights: Array[OmniLight3D] = []
var _welding_arcs: Array[Dictionary] = []
var _fondor_core_arcs: Array[Dictionary] = []
var _fondor_projectors_alive: int = 0
var _exegol_bolts: Array[Node3D] = []
var _exegol_light: OmniLight3D = null
var _exegol_core_mat: ShaderMaterial = null
var _exegol_glow_mat: ShaderMaterial = null
var _exegol_flash_e: float = 0.0
var _exegol_flash_dir: Vector3 = Vector3(0.18, 0.36, -0.92)
var _exegol_active_idx: int = 0
var _exegol_strokes: int = 0
var _exegol_stroke_cd: float = 0.0

static var _shader_param_cache: Dictionary = {}
static var _storm_flash_checked: bool = false
static var _storm_flash_args: Array = []
var _star_forge_beam: MeshInstance3D = null
var _starkiller_director: StarkillerDirector = null
var _starkiller_beam: MeshInstance3D = null
var _starkiller_beam_mat: ShaderMaterial = null
var _starkiller_beam_core_mat: ShaderMaterial = null
var _starkiller_crimson_lights: Array[Dictionary] = []
var _starkiller_vent_cores: Array[ReactorCoreTarget] = []
var _starkiller_vents_alive: int = 0
var _reactor_chase_t: float = -1.0
var _reactor_core_pos: Vector3 = Vector3.ZERO
var _lucrehulk_root: Node3D = null
var _lucrehulk_core: ReactorCoreTarget = null
var _lucrehulk_barriers: Array[Node3D] = []
var _lucrehulk_shield_gens: Array[ReactorCoreTarget] = []
var _lucrehulk_hull_shield_meshes: Array[MeshInstance3D] = []
var _lucrehulk_hull_shield_mat: ShaderMaterial = null
var _lucrehulk_shield_flash: float = 0.0
var _lucrehulk_shields_alive: int = 0
var _lucrehulk_chain_t: float = -1.0
var _lucrehulk_notice_cd: float = 0.0
var _standing_vultures: Array[Dictionary] = []
var _lucrehulk_perch_ctrl: VulturePerchController = null
var _star_forge_stabilizers_alive: int = 0
var _star_forge_sith_cd: float = 16.0
var _exegol_citizens_arrived: bool = false
var _exegol_surface_root: Node3D = null
var _exegol_nav_tower: ReactorCoreTarget = null
var _exegol_xyston_bosses: Array[SquadronCapital] = []
var _battle_root_ref: Node3D = null
var _enemy_units_ref: Array[Node3D] = []
var _radar_contacts_ref: Array = []
var _mustafar_lava_lights: Array[Dictionary] = []
var _mustafar_eruption_cd: float = 3.5
var _starkiller_aa_cd: float = 0.65
var _fleet_fire_cd: float = 0.85
var _exegol_squall_mat: ShaderMaterial = null
var _ext_weather_gpu: GPUParticles3D = null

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
	if ResourceLoader.exists(base_prefix + "_albedo.jpg"):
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

static func _apply_aniso_recursive(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var sm := mat as StandardMaterial3D
					sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					if sm.normal_enabled:
						sm.normal_scale = maxf(sm.normal_scale, 0.95)
	for ch in node.get_children():
		_apply_aniso_recursive(ch)

static func _instantiate_exact_glb(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed := ResourceLoader.load(path) as PackedScene
	if packed == null:
		return null
	var inst := packed.instantiate() as Node3D
	if inst != null:
		CinemaFX._disable_shadow_recursive(inst)
		_apply_aniso_recursive(inst)
	return inst

static func _shader_has_param(sh: Shader, pname: String) -> bool:
	if sh == null:
		return false
	var sid: int = sh.get_instance_id()
	if not _shader_param_cache.has(sid):
		var names: Dictionary = {}
		var ulist: Array = sh.get_shader_uniform_list()
		for u in ulist:
			if u is Dictionary:
				var uname: String = str((u as Dictionary).get("name", ""))
				if not uname.is_empty():
					names[uname] = true
		_shader_param_cache[sid] = names
	var cached: Dictionary = _shader_param_cache[sid] as Dictionary
	return cached.has(pname)

func _find_world_env() -> WorldEnvironment:
	var p: Node = get_parent()
	while p != null:
		for ch in p.get_children():
			if ch is WorldEnvironment:
				return ch as WorldEnvironment
		p = p.get_parent()
	return null

func _push_storm_flash(strength: float, flash_dir: Vector3, flash_col: Color) -> void:
	var s_val: float = clampf(strength, 0.0, 2.0)
	var f_dir: Vector3 = flash_dir.normalized() if flash_dir.length_squared() > 0.0001 else Vector3(0.20, 0.34, -0.92).normalized()
	var wenv: WorldEnvironment = _find_world_env()
	if CinemaFX.has_method("set_storm_flash"):
		if not _storm_flash_checked:
			_storm_flash_checked = true
			_storm_flash_args.clear()
			var mlist: Array = CinemaFX.get_method_list()
			for m_any in mlist:
				if m_any is Dictionary and str((m_any as Dictionary).get("name", "")) == "set_storm_flash":
					var m_args: Variant = (m_any as Dictionary).get("args", [])
					if m_args is Array:
						_storm_flash_args = m_args as Array
					break
		var call_args: Array = []
		for a_any in _storm_flash_args:
			var a_dict: Dictionary = a_any as Dictionary
			var a_type: int = int(a_dict.get("type", TYPE_NIL))
			if a_type == TYPE_OBJECT:
				call_args.append(wenv)
			elif a_type == TYPE_VECTOR3:
				call_args.append(f_dir)
			elif a_type == TYPE_COLOR:
				call_args.append(flash_col)
			else:
				call_args.append(s_val)
		if call_args.is_empty():
			CinemaFX.call("set_storm_flash", s_val)
		else:
			CinemaFX.callv("set_storm_flash", call_args)
		return
	if wenv != null and wenv.environment != null and wenv.environment.sky != null:
		var sm: ShaderMaterial = wenv.environment.sky.sky_material as ShaderMaterial
		if sm != null and sm.shader != null:
			if _shader_has_param(sm.shader, "storm_flash_strength"):
				sm.set_shader_parameter("storm_flash_strength", s_val)
			if _shader_has_param(sm.shader, "storm_flash_dir"):
				sm.set_shader_parameter("storm_flash_dir", f_dir)
			if _shader_has_param(sm.shader, "storm_flash_col"):
				sm.set_shader_parameter("storm_flash_col", flash_col)

static func _boost_xyston_cannon_glow(cannon: Node3D) -> void:
	if cannon == null:
		return
	var stack: Array[Node] = [cannon]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var std: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
						var mlow: String = std.resource_name.to_lower()
						if ("plasma" in mlow) or ("glow" in mlow):
							std.albedo_color = Color(1.0, 0.24, 0.16)
							std.emission_enabled = true
							std.emission = Color(1.0, 0.14, 0.08)
							std.emission_energy_multiplier = 7.2
							mi.set_surface_override_material(s, std)
						elif ("red" in mlow) or ("trim" in mlow):
							std.albedo_color = Color(0.72, 0.10, 0.08)
							std.emission_enabled = true
							std.emission = Color(0.95, 0.14, 0.08)
							std.emission_energy_multiplier = 1.8
							mi.set_surface_override_material(s, std)
		for ch in cur.get_children():
			stack.append(ch)
	# Recessed crimson axial superlaser emitter lens & soft halo glow pod
	var core_mi := MeshInstance3D.new()
	core_mi.name = "XystonLaserEmitterCore"
	var csm := SphereMesh.new()
	csm.radius = 2.6
	csm.height = 5.2
	csm.radial_segments = 24
	csm.rings = 14
	core_mi.mesh = csm
	var cmat := StandardMaterial3D.new()
	cmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cmat.albedo_color = Color(1.0, 0.42, 0.28)
	cmat.emission_enabled = true
	cmat.emission = Color(1.0, 0.16, 0.08)
	cmat.emission_energy_multiplier = 6.8
	core_mi.material_override = cmat
	core_mi.position = Vector3(0.0, -3.2, 26.0)
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	cannon.add_child(core_mi)

	var halo_mi := MeshInstance3D.new()
	halo_mi.name = "XystonLaserEmitterHalo"
	var hsm := SphereMesh.new()
	hsm.radius = 6.4
	hsm.height = 12.8
	hsm.radial_segments = 24
	hsm.rings = 14
	halo_mi.mesh = hsm
	var hmat := StandardMaterial3D.new()
	hmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	hmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	hmat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	hmat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	hmat.albedo_color = Color(1.0, 0.18, 0.10, 0.44)
	hmat.emission_enabled = true
	hmat.emission = Color(1.0, 0.12, 0.06)
	hmat.emission_energy_multiplier = 3.6
	halo_mi.material_override = hmat
	halo_mi.position = Vector3(0.0, -3.2, 26.0)
	halo_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	cannon.add_child(halo_mi)

static func _apply_distant_atmo_ship(node: Node, atmo_col: Color, haze_strength: float = 0.52, desat: float = 0.45, brightness_mul: float = 0.68, extra_params: Dictionary = {}) -> void:
	if node == null:
		return
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat: Material = mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var std := mat as StandardMaterial3D
					var mlow: String = std.resource_name.to_lower()
					if std.blend_mode == BaseMaterial3D.BLEND_MODE_ADD:
						continue
					if std.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED and (("engine" in mlow) or ("thruster" in mlow) or ("glow" in mlow) or ("flame" in mlow) or ("beam" in mlow) or ("laser" in mlow) or ("flare" in mlow)):
						continue
					var atmo_mat: ShaderMaterial = CinemaFX.make_distant_atmo_ship_material(
						std, atmo_col, haze_strength, desat, brightness_mul
					)
					if atmo_mat != null:
						if not extra_params.is_empty() and atmo_mat.shader != null:
							for pk_any in extra_params.keys():
								var pk: String = str(pk_any)
								if _shader_has_param(atmo_mat.shader, pk):
									atmo_mat.set_shader_parameter(pk, extra_params[pk_any])
						mi.set_surface_override_material(s, atmo_mat)
	for ch in node.get_children():
		_apply_distant_atmo_ship(ch, atmo_col, haze_strength, desat, brightness_mul, extra_params)

static func _spawn_distant_skybox_fleet(parent: Node3D, prefix: String, specs: Array, atmo_col: Color, haze_strength: float = 0.52, desat: float = 0.45, brightness_mul: float = 0.68) -> void:
	if parent == null:
		return
	for i in range(specs.size()):
		var sp: Array = specs[i]
		var glb_path: String = str(sp[0])
		if not ResourceLoader.exists(glb_path):
			continue
		var ship: Node3D = ShipCatalog.instantiate_glb(glb_path, float(sp[1]), 0.0, false)
		ship.name = "Skybox%s_%d" % [prefix, i]
		ship.position = sp[2] as Vector3
		ship.rotation_degrees = sp[3] as Vector3
		_apply_distant_atmo_ship(ship, atmo_col, haze_strength, desat, brightness_mul)
		CinemaFX._disable_shadow_recursive(ship)
		parent.add_child(ship)

static func _build_sculpted_aaa_terrain(
	node_name: String,
	size_val: float,
	subdiv_desktop: int,
	subdiv_mobile: int,
	center_xz: Vector2,
	height_fn: Callable,
	mat: Material,
	uv_repeat: float = 32.0
) -> MeshInstance3D:
	var subdiv: int = subdiv_mobile if CinemaFX.is_mobile_gfx() else subdiv_desktop
	var step: float = size_val / float(subdiv)
	var half: float = size_val * 0.5
	var grid_n: int = subdiv + 1
	var heights := PackedFloat32Array()
	heights.resize(grid_n * grid_n)

	for iz in range(grid_n):
		var lz: float = -half + float(iz) * step
		var wz: float = center_xz.y + lz
		for ix in range(grid_n):
			var lx: float = -half + float(ix) * step
			var wx: float = center_xz.x + lx
			heights[iz * grid_n + ix] = float(height_fn.call(wx, wz))

	var normals: Array[Vector3] = []
	normals.resize(grid_n * grid_n)
	for iz in range(grid_n):
		var izm: int = maxi(0, iz - 1)
		var izp: int = mini(subdiv, iz + 1)
		var dz_span: float = float(izp - izm) * step
		for ix in range(grid_n):
			var ixm: int = maxi(0, ix - 1)
			var ixp: int = mini(subdiv, ix + 1)
			var dx_span: float = float(ixp - ixm) * step
			var h_l: float = heights[iz * grid_n + ixm]
			var h_r: float = heights[iz * grid_n + ixp]
			var h_d: float = heights[izm * grid_n + ix]
			var h_u: float = heights[izp * grid_n + ix]
			normals[iz * grid_n + ix] = Vector3(
				(h_l - h_r) / maxf(0.01, dx_span),
				1.0,
				(h_d - h_u) / maxf(0.01, dz_span)
			).normalized()

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for iz in range(subdiv):
		var z0: float = -half + float(iz) * step
		var z1: float = z0 + step
		var v0: float = (float(iz) / float(subdiv)) * uv_repeat
		var v1: float = (float(iz + 1) / float(subdiv)) * uv_repeat
		for ix in range(subdiv):
			var i00: int = iz * grid_n + ix
			var i10: int = i00 + 1
			var i01: int = i00 + grid_n
			var i11: int = i01 + 1
			var x0: float = -half + float(ix) * step
			var x1: float = x0 + step
			var u0: float = (float(ix) / float(subdiv)) * uv_repeat
			var u1: float = (float(ix + 1) / float(subdiv)) * uv_repeat
			var p00 := Vector3(x0, heights[i00], z0)
			var p10 := Vector3(x1, heights[i10], z0)
			var p01 := Vector3(x0, heights[i01], z1)
			var p11 := Vector3(x1, heights[i11], z1)
			st.set_normal(normals[i00]); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(normals[i10]); st.set_uv(Vector2(u1, v0)); st.add_vertex(p10)
			st.set_normal(normals[i11]); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(normals[i00]); st.set_uv(Vector2(u0, v0)); st.add_vertex(p00)
			st.set_normal(normals[i11]); st.set_uv(Vector2(u1, v1)); st.add_vertex(p11)
			st.set_normal(normals[i01]); st.set_uv(Vector2(u0, v1)); st.add_vertex(p01)

	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.name = node_name
	mi.mesh = st.commit()
	mi.position = Vector3(center_xz.x, 0.0, center_xz.y)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

func _sample_mustafar_caldera_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var base_y: float = -135.0
	# Meandering incised molten lava canyon rivers cutting through rugged obsidian-basalt ridges
	var warp_x: float = (CinemaFX._fbm(wx * 0.0014 + 2.3, wz * 0.0014 - 1.7) - 0.5) * 420.0
	var warp_z: float = (CinemaFX._fbm(wx * 0.0014 - 3.9, wz * 0.0014 + 4.1) - 0.5) * 420.0
	var vein_n: float = absf(CinemaFX._fbm((wx + warp_x) * 0.0021, (wz + warp_z) * 0.0021) - 0.50)
	var bank_t: float = smoothstep(0.055, 0.165, vein_n)
	var ridge: float = 1.0 - absf(CinemaFX._fbm(wx * 0.0034 + 1.5, wz * 0.0034 - 2.6) * 2.0 - 1.0)
	var strata_raw: float = CinemaFX._fbm(wx * 0.0018 - 4.2, wz * 0.0018 + 3.1)
	var strata: float = (floorf(strata_raw * 4.0) + smoothstep(0.30, 0.76, fposmod(strata_raw * 4.0, 1.0))) * 0.25
	var detail: float = (CinemaFX._fbm(wx * 0.0092 + 6.1, wz * 0.0092 - 3.4) - 0.5) * 14.0
	var outer_t: float = clampf((Vector2(wx, wz + 900.0).length() - 1450.0) / 2400.0, 0.0, 1.0)
	var h: float = lerpf(-5.5, 16.0 + strata * 44.0 + ridge * ridge * 38.0 + detail, bank_t) + outer_t * outer_t * 115.0
	# Keep central Klegger Corp Mining Complex apron (-180, -680) cleanly seated near base_y
	var mine_d: float = Vector2(wx + 180.0, wz + 680.0).length()
	if mine_d < 340.0:
		var mt: float = 1.0 - clampf((mine_d - 165.0) / 175.0, 0.0, 1.0)
		mt = mt * mt * (3.0 - 2.0 * mt)
		h = lerpf(h, -1.5, mt)
	return base_y + h

func _sample_starkiller_y(wx: float, wz: float) -> float:
	if _realworld_terrain != null and is_instance_valid(_realworld_terrain) and bool(_realworld_terrain.call("is_ready")):
		return float(_realworld_terrain.call("sample_height", wx, wz))
	var terrain_size: float = 5600.0
	var terrain_amp: float = 74.0
	var terrain_base_y: float = -125.0
	var h: float = _sample_terrain_y(wx, wz, terrain_size, terrain_amp, terrain_base_y) - terrain_base_y
	# Sculpted Ilum alpine snowbanks & dramatic valley slopes flanking the Thermal Oscillator corridor
	var drift_u: float = wx * 0.82 + wz * 0.57
	var drift_v: float = -wx * 0.57 + wz * 0.82
	var warp: float = CinemaFX._fbm(wx * 0.0015 - 2.2, wz * 0.0015 + 1.9) * 2.2
	var snowbank: float = (1.0 - absf(sin(drift_u * 0.0085 + warp))) * 12.0
	var ridge: float = 1.0 - absf(CinemaFX._fbm(drift_u * 0.0034 + 2.8, drift_v * 0.0024 - 1.6) * 2.0 - 1.0)
	var corr_t: float = clampf((absf(wx) - 210.0) / 340.0, 0.0, 1.0)
	corr_t = corr_t * corr_t * (3.0 - 2.0 * corr_t)
	h += snowbank * (0.35 + 0.65 * corr_t) + ridge * ridge * 46.0 * corr_t
	# Level the Thermal Oscillator concrete apron (x in [-300..300], z in [-840..-440]) so fortress seats cleanly
	var osc_dx: float = maxf(0.0, absf(wx) - 260.0)
	var osc_dz: float = maxf(0.0, absf(wz + 640.0) - 160.0)
	var osc_d: float = Vector2(osc_dx, osc_dz).length()
	if osc_d < 160.0:
		var ot: float = 1.0 - clampf(osc_d / 160.0, 0.0, 1.0)
		ot = ot * ot * (3.0 - 2.0 * ot)
		h = lerpf(h, 4.0, ot)
	return terrain_base_y + h

static func _orient_cyl_local(mi: MeshInstance3D, p0: Vector3, p1: Vector3) -> void:
	var diff := p1 - p0
	var dlen := diff.length()
	if dlen < 0.01:
		return
	var d := diff / dlen
	var ref_v := Vector3.UP if absf(d.y) < 0.94 else Vector3.RIGHT
	var rt := ref_v.cross(d).normalized()
	var fw := rt.cross(d).normalized()
	mi.transform = Transform3D(Basis(rt, d, fw), (p0 + p1) * 0.5)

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
	var cur_j: float = jitter
	for _d in range(depth):
		var nxt: Array[Vector3] = []
		for i in range(pts.size() - 1):
			var p0: Vector3 = pts[i]
			var p1: Vector3 = pts[i + 1]
			var mid: Vector3 = (p0 + p1) * 0.5
			var seg_l: float = p0.distance_to(p1)
			mid += Vector3(rng.randf_range(-1.0, 1.0), rng.randf_range(-0.28, 0.28), rng.randf_range(-0.72, 0.72)) * (seg_l * cur_j)
			nxt.append(p0)
			nxt.append(mid)
		nxt.append(pts[pts.size() - 1])
		pts = nxt
		cur_j *= 0.60
	return pts

static func _emit_ribbon_strip(im: ImmediateMesh, pts: Array, w0: float, w1: float, bright: float = 1.0) -> void:
	var half_widths := PackedFloat32Array()
	for i in range(pts.size()):
		half_widths.append(lerpf(w0, w1, float(i) / float(maxi(pts.size() - 1, 1))))
	CinemaFX.add_thin_line(im, pts, half_widths, bright)

static func _build_jagged_force_bolt(seed_val: int, height_m: float, core_mat: ShaderMaterial, glow_mat: ShaderMaterial) -> Node3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var grp := Node3D.new()
	var core_im := ImmediateMesh.new()
	var glow_im := ImmediateMesh.new()
	var is_mob: bool = CinemaFX.is_mobile_gfx()

	# Tier 1: Subdivision depth 6 main trunk spanning upper storm ceiling to lower cloud sea
	var trunk: Array[Vector3] = _subdivide_bolt_pts(
		Vector3(0.0, height_m * 0.5, 0.0),
		Vector3(rng.randf_range(-135.0, 135.0), -height_m * 0.5, rng.randf_range(-85.0, 85.0)),
		6,
		0.28,
		rng
	)

	# Tier 2: 5 jagged secondary forks (depth 4) + Tier 3: 8-10 hairline tertiary tendrils (depth 3)
	var secondary_branches: Array = []
	var tertiary_branches: Array = []
	var sec_count: int = 5
	for bi in range(sec_count):
		var frac: float = lerpf(0.14, 0.78, (float(bi) + rng.randf_range(0.15, 0.85)) / float(sec_count))
		var idx: int = clampi(int(roundf(frac * float(trunk.size() - 1))), 2, trunk.size() - 3)
		var start_p: Vector3 = trunk[idx]
		var side_x: float = -1.0 if (bi % 2 == 0) else 1.0
		var b_len_x: float = side_x * rng.randf_range(160.0, 340.0)
		var b_len_y: float = -rng.randf_range(260.0, 480.0)
		var b_len_z: float = rng.randf_range(-140.0, 140.0)
		var end_p: Vector3 = start_p + Vector3(b_len_x, b_len_y, b_len_z)
		end_p.y = maxf(end_p.y, -height_m * 0.5)
		var sec_pts: Array[Vector3] = _subdivide_bolt_pts(start_p, end_p, 4, 0.31, rng)
		var sec_b: float = rng.randf_range(0.70, 0.88)
		secondary_branches.append({"pts": sec_pts, "bright": sec_b})

		var twig_n: int = (1 if (bi >= 3) else 2) if is_mob else 2
		for ti in range(twig_n):
			var t_frac: float = lerpf(0.24, 0.76, (float(ti) + rng.randf_range(0.15, 0.85)) / float(twig_n))
			var t_idx: int = clampi(int(roundf(t_frac * float(sec_pts.size() - 1))), 1, sec_pts.size() - 2)
			var tw_start: Vector3 = sec_pts[t_idx]
			var tw_dir_x: float = side_x * rng.randf_range(0.35, 1.0) + rng.randf_range(-0.45, 0.45)
			var tw_end: Vector3 = tw_start + Vector3(
				tw_dir_x * rng.randf_range(75.0, 175.0),
				-rng.randf_range(95.0, 220.0),
				rng.randf_range(-85.0, 85.0)
			)
			tw_end.y = maxf(tw_end.y, -height_m * 0.5)
			var tw_pts: Array[Vector3] = _subdivide_bolt_pts(tw_start, tw_end, 3, 0.34, rng)
			tertiary_branches.append({"pts": tw_pts, "bright": rng.randf_range(0.42, 0.64)})

	core_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_ribbon_strip(core_im, trunk, 0.85, 0.30, 1.0)
	for sb_any in secondary_branches:
		var sb: Dictionary = sb_any as Dictionary
		var sb_pts: Array = sb["pts"] as Array
		_emit_ribbon_strip(core_im, sb_pts, 0.48, 0.14, float(sb["bright"]))
	for tb_any in tertiary_branches:
		var tb: Dictionary = tb_any as Dictionary
		var tb_pts: Array = tb["pts"] as Array
		_emit_ribbon_strip(core_im, tb_pts, 0.22, 0.06, float(tb["bright"]))
	core_im.surface_end()

	glow_im.surface_begin(Mesh.PRIMITIVE_TRIANGLES)
	_emit_ribbon_strip(glow_im, trunk, 4.6, 1.6, 1.0)
	for sb_any in secondary_branches:
		var sb: Dictionary = sb_any as Dictionary
		var sb_pts: Array = sb["pts"] as Array
		_emit_ribbon_strip(glow_im, sb_pts, 2.4, 0.65, float(sb["bright"]) * 0.90)
	for tb_any in tertiary_branches:
		var tb: Dictionary = tb_any as Dictionary
		var tb_pts: Array = tb["pts"] as Array
		_emit_ribbon_strip(glow_im, tb_pts, 1.1, 0.28, float(tb["bright"]) * 0.82)
	glow_im.surface_end()

	var core_mi := MeshInstance3D.new()
	core_mi.mesh = core_im
	core_mi.material_override = core_mat
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	core_mi.extra_cull_margin = 1200.0
	grp.add_child(core_mi)

	var glow_mi := MeshInstance3D.new()
	glow_mi.mesh = glow_im
	glow_mi.material_override = glow_mat
	glow_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	glow_mi.extra_cull_margin = 1200.0
	grp.add_child(glow_mi)
	return grp

func _find_submesh(node: Node, name_sub: String) -> Node3D:
	if node is Node3D and name_sub in node.name:
		return node as Node3D
	for ch in node.get_children():
		var found := _find_submesh(ch, name_sub)
		if found != null:
			return found
	return null

func _spawn_standing_vulture(parent: Node3D, pos: Vector3, yaw_deg: float, phase: float) -> void:
	if not ResourceLoader.exists("res://assets/fotg/vulture.glb"):
		return
	var vd := ShipCatalog.instantiate_glb("res://assets/fotg/vulture.glb", 26.0, yaw_deg, false)
	vd.name = "StandingVulture"
	vd.position = pos
	CinemaFX._disable_shadow_recursive(vd)
	parent.add_child(vd)
	var anim := VultureAnimator.new(vd)
	anim.apply_pose(1.0, phase, 2.4)
	var hb := ShipCatalog._calc_aabb(vd)
	if hb.size.length_squared() > 0.0001:
		vd.position.y += (pos.y - hb.position.y)
	_standing_vultures.append({
		"root": vd,
		"anim": anim,
		"base_pos": vd.position,
		"yaw_rad": deg_to_rad(yaw_deg),
		"phase": phase,
	})

func build_flyable_lucrehulk(
	parent: Node3D,
	center: Vector3,
	yaw_deg: float,
	vfx: SpaceVFX,
	radar_contacts: Array,
	enemy_units: Array[Node3D],
	extra_subs: Array,
	perch_ctrl: VulturePerchController = null,
	vulture_ship_id: String = "vulture_tpm"
) -> Node3D:
	var root := Node3D.new()
	root.name = "FlyableLucrehulk"
	root.position = center
	root.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
	parent.add_child(root)
	_lucrehulk_root = root
	_lucrehulk_perch_ctrl = perch_ctrl
	_lucrehulk_barriers.clear()
	_lucrehulk_shield_gens.clear()
	_standing_vultures.clear()
	_lucrehulk_shields_alive = 0
	_lucrehulk_chain_t = -1.0

	# 1. Real Blender-carved Episode I Lucrehulk + curved ribbed hangar + C-9979s + MTTs + Reactor Cathedral
	const L_SCALE: float = 3.6
	var ep1_path := "res://assets/env/lucrehulk_ep1_flyable.glb"
	var hull := _instantiate_exact_glb(ep1_path)
	_lucrehulk_hull_shield_meshes.clear()
	_lucrehulk_hull_shield_mat = null
	_lucrehulk_shield_flash = 0.0
	if hull != null:
		hull.name = "Ep1LucrehulkMesh"
		hull.scale = Vector3.ONE * L_SCALE
		root.add_child(hull)
		# Thin skin-hugging cyan Fresnel deflector overlay directly on Lucrehulk exterior hull meshes
		_lucrehulk_hull_shield_mat = ShaderMaterial.new()
		_lucrehulk_hull_shield_mat.shader = _get_hull_shield_shader()
		_lucrehulk_hull_shield_mat.set_shader_parameter("shield_col", Color(0.22, 0.72, 1.0))
		_lucrehulk_hull_shield_mat.set_shader_parameter("shield_strength", 1.0)
		_lucrehulk_hull_shield_mat.set_shader_parameter("hit_flash", 0.0)
		_lucrehulk_hull_shield_mat.set_shader_parameter("hex_scale", 0.042)
		_lucrehulk_hull_shield_mat.set_shader_parameter("skin_offset", 0.14)
		_lucrehulk_hull_shield_mat.set_shader_parameter("hit_wave_radius", 210.0)
		_lucrehulk_hull_shield_mat.set_shader_parameter("has_hit_pos", 0.0)
		var lh_stk: Array[Node] = [hull]
		while not lh_stk.is_empty():
			var lcur: Node = lh_stk.pop_back()
			if lcur is MeshInstance3D:
				var lmi: MeshInstance3D = lcur as MeshInstance3D
				if lmi.mesh != null:
					var l_skip: bool = false
					for ls in range(lmi.mesh.get_surface_count()):
						var lmat: Material = lmi.get_active_material(ls)
						if lmat is StandardMaterial3D:
							var lsm: StandardMaterial3D = lmat as StandardMaterial3D
							if lsm.blend_mode == BaseMaterial3D.BLEND_MODE_ADD or lsm.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
								l_skip = true
								break
					if not l_skip:
						lmi.material_overlay = _lucrehulk_hull_shield_mat
						_lucrehulk_hull_shield_meshes.append(lmi)
			for lch in lcur.get_children():
				lh_stk.append(lch)

	# 2. Balanced low-key Episode I interior lighting (dramatic bronze pipes + warm core)
	#    True Core Sphere center in Blender is (0, -3.0, -5.0) -> Godot (0, -18.0, +10.8) at L_SCALE=3.6
	var core_light := OmniLight3D.new()
	core_light.light_color = Color(1.0, 0.56, 0.18)
	core_light.light_energy = 7.2
	core_light.omni_range = 290.0
	core_light.light_volumetric_fog_energy = 0.0
	core_light.shadow_enabled = false
	core_light.position = Vector3(0.0, -6.0, 10.8)
	root.add_child(core_light)

	var core_rim := OmniLight3D.new()
	core_rim.light_color = Color(1.0, 0.72, 0.36)
	core_rim.light_energy = 5.2
	core_rim.omni_range = 250.0
	core_rim.light_volumetric_fog_energy = 0.0
	core_rim.shadow_enabled = false
	core_rim.position = Vector3(0.0, 24.0, -48.0)
	root.add_child(core_rim)

	# Warm golden-amber interior bounce lights illuminating the central sphere docking jaws
	for jaw_spec in [
		[Vector3(0.0, -34.0, 235.0), Color(1.0, 0.72, 0.30), 11.0, 420.0],
		[Vector3(-165.0, -24.0, 415.0), Color(1.0, 0.68, 0.26), 9.5, 340.0],
		[Vector3(165.0, -24.0, 415.0), Color(1.0, 0.68, 0.26), 9.5, 340.0],
	]:
		var jl := OmniLight3D.new()
		jl.light_color = jaw_spec[1] as Color
		jl.light_energy = float(jaw_spec[2])
		jl.omni_range = float(jaw_spec[3])
		jl.light_volumetric_fog_energy = 0.0
		jl.shadow_enabled = false
		jl.position = jaw_spec[0] as Vector3
		root.add_child(jl)

	for s_i in [-1.0, 1.0]:
		var sf := float(s_i)
		for bay_ang in [64.0, 96.0, 132.0, 166.0]:
			var ar := deg_to_rad(bay_ang)
			var bx := sin(ar) * 475.0 * sf
			var bz := cos(ar) * 475.0
			var bl := OmniLight3D.new()
			bl.light_color = Color(0.46, 0.84, 1.0) if int(bay_ang) % 2 == 0 else Color(1.0, 0.72, 0.34)
			bl.light_energy = 6.2
			bl.omni_range = 290.0
			bl.light_volumetric_fog_energy = 0.0
			bl.position = Vector3(bx, -12.0, bz)
			root.add_child(bl)

	# 3. Real AAT Hover Tanks + 24 Hangar Bay Vulture Droids (12 per bay) + 12 Outer Dorsal Hull Vultures!
	#    Tucked curved bay deck: z_floor=-48.6, z_ceil=+5.4, r_in=424.8, r_out=525.6 (ang=60..180 deg)
	#    MTTs sit at inner R=440.6 (72, 104, 136 deg); C-9979s sit at outer R=505.4 (80, 96, 112, 128, 144, 160 deg).
	var inner_hangar_angles: Array[float] = [61.0, 79.0, 87.0, 112.0, 127.0, 144.0]
	var outer_hangar_angles: Array[float] = [64.0, 72.0, 88.0, 104.0, 120.0, 136.0]
	var outer_dorsal_specs: Array = [
		[40.0, 78.36],
		[56.0, 63.55],
		[72.0, 61.84],
		[88.0, 61.84],
		[108.0, 61.84],
		[128.0, 61.84],
	]
	for s_i in [-1.0, 1.0]:
		var sf := float(s_i)
		for aat_ang in [65.0, 94.0, 120.0]:
			var ar := deg_to_rad(aat_ang)
			var ax := sin(ar) * 456.0 * sf
			var az := cos(ar) * 456.0
			if ResourceLoader.exists("res://assets/fotg/aat.glb"):
				var aat := ShipCatalog.instantiate_glb("res://assets/fotg/aat.glb", 20.0, (-aat_ang * sf) + 180.0, false)
				aat.position = Vector3(ax, -46.8, az)
				CinemaFX._disable_shadow_recursive(aat)
				root.add_child(aat)
		if perch_ctrl != null:
			# 12 Vultures per bay in clearance-verified twin Trade Federation rows (inner R=446, outer R=492, deck Y=-48.6)
			for hi in range(inner_hangar_angles.size()):
				var v_ang_in: float = inner_hangar_angles[hi]
				var vr_in := deg_to_rad(v_ang_in)
				var tang_in: float = -v_ang_in * sf + (165.0 if sf > 0.0 else -165.0)
				var ix := sin(vr_in) * 446.0 * sf
				var iz := cos(vr_in) * 446.0
				perch_ctrl.add_perched_vulture(
					root, Vector3(ix, -48.6, iz), Vector3.UP, tang_in + (22.0 * sf),
					vulture_ship_id, 380.0, 4.0, true, 13.0
				)
				var v_ang_out: float = outer_hangar_angles[hi]
				var vr_out := deg_to_rad(v_ang_out)
				var tang_out: float = -v_ang_out * sf + (165.0 if sf > 0.0 else -165.0)
				var ox := sin(vr_out) * 492.0 * sf
				var oz := cos(vr_out) * 492.0
				perch_ctrl.add_perched_vulture(
					root, Vector3(ox, -48.6, oz), Vector3.UP, tang_out - (22.0 * sf),
					vulture_ship_id, 380.0, 4.0, true, 13.0
				)
			# 6 magnetically perched Vultures per side on the outer dorsal ring hull (R=468)
			for od in outer_dorsal_specs:
				var o_ang: float = float(od[0])
				var o_y: float = float(od[1])
				var orad := deg_to_rad(o_ang)
				var dx := sin(orad) * 468.0 * sf
				var dz := cos(orad) * 468.0
				perch_ctrl.add_perched_vulture(
					root, Vector3(dx, o_y, dz), Vector3.UP, o_ang * sf,
					vulture_ship_id, 460.0, 0.0, false, 15.0
				)
		else:
			for vi in range(4):
				var v_ang := 64.0 + float(vi) * 22.0
				var vr := deg_to_rad(v_ang)
				var vx := sin(vr) * 474.0 * sf
				var vz := cos(vr) * 474.0
				_spawn_standing_vulture(root, Vector3(vx, -48.6, vz), -v_ang * sf + (165.0 if sf > 0.0 else -165.0), float(vi) * 1.4 + sf)

	# 4. Two Glowing Cyan Hexagonal Forcefields recessed strictly flush inside the two built-in jaw hangar mouths
	#    (Core Sphere exterior is 100% solid & untouched - NO CoreEscapeShield!)
	var sh := Shader.new()
	sh.code = HANGAR_SHIELD_SHADER
	var sh_mat := ShaderMaterial.new()
	sh_mat.shader = sh
	sh_mat.set_shader_parameter("shield_col", Color(0.18, 0.84, 1.0))
	sh_mat.set_shader_parameter("alpha_gain", 0.56)
	sh_mat.set_shader_parameter("uv_scale", 10.0)

	var barrier_specs := [
		["PortHangarShield", Vector2(102.0, 40.0), Vector3(-191.9, -21.6, 482.0), Vector3(0.0, 75.1, 0.0)],
		["StbdHangarShield", Vector2(102.0, 40.0), Vector3(191.9, -21.6, 482.0), Vector3(0.0, -75.1, 0.0)],
	]
	for bs in barrier_specs:
		var bmi := MeshInstance3D.new()
		bmi.name = str(bs[0])
		var qm := QuadMesh.new()
		qm.size = bs[1] as Vector2
		bmi.mesh = qm
		bmi.material_override = sh_mat
		bmi.position = bs[2] as Vector3
		bmi.rotation_degrees = bs[3] as Vector3
		bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		root.add_child(bmi)
		_lucrehulk_barriers.append(bmi)

	# 5. Central Destructible Episode I Main Reactor Core (LOCKED/SHIELDED until Shield Gens fall!)
	#    Centered inside the untouched Core Sphere Cathedral: Blender (0, -3.0, -5.0) -> Godot (0, -18.0, +10.8)
	var core := ReactorCoreTarget.new()
	core.name = "LucrehulkMainReactor"
	root.add_child(core)
	core.position = Vector3(0.0, -18.0, 10.8)
	core.setup_core("LUCREHULK MAIN REACTOR", "empire", 420.0, 28.0, Color(1.0, 0.58, 0.16), vfx, true, true)
	core.shielded_hit_blocked.connect(func(msg: String):
		reactor_destroyed_notice.emit(msg, Color(0.28, 0.88, 1.0))
	)
	core.core_destroyed.connect(func(c_name: String, wp: Vector3):
		_lucrehulk_chain_t = 0.0
		reactor_destroyed_notice.emit(c_name + " DESTROYED - ESCAPE THE HANGAR!", Color(1.0, 0.56, 0.16))
		objective_ticket_delta.emit("empire", 85)
		if vfx != null:
			vfx.spawn_explosion(wp + Vector3(0.0, 18.0, -45.0), 8.5, Color(1.0, 0.52, 0.14), true)
	)
	_lucrehulk_core = core
	enemy_units.append(core)
	extra_subs.append(core)
	radar_contacts.append({"node": core, "team": "capital"})

	# 6. Two Real 3D Destructible Dorsal Shield Generators locking the Hangar Shields
	var gen_specs := [
		["PortShieldGen", "PORT SHIELD GENERATOR", Vector3(-460.0, 79.0, 173.0)],
		["StbdShieldGen", "STARBOARD SHIELD GENERATOR", Vector3(460.0, 79.0, 173.0)],
	]
	for gs in gen_specs:
		var sg := ReactorCoreTarget.new()
		sg.name = str(gs[0])
		root.add_child(sg)
		sg.position = gs[2] as Vector3
		sg.setup_shield_gen(str(gs[1]), "empire", 260.0, 42.0, vfx)
		sg.core_destroyed.connect(func(g_name: String, wp: Vector3):
			_lucrehulk_shields_alive = maxi(0, _lucrehulk_shields_alive - 1)
			if _lucrehulk_shields_alive == 0:
				for b in _lucrehulk_barriers:
					if is_instance_valid(b):
						b.visible = false
				_lucrehulk_shield_flash = 0.0
				if _lucrehulk_hull_shield_mat != null:
					_lucrehulk_hull_shield_mat.set_shader_parameter("shield_strength", 0.0)
					_lucrehulk_hull_shield_mat.set_shader_parameter("hit_flash", 0.0)
				for lmi in _lucrehulk_hull_shield_meshes:
					if lmi != null and is_instance_valid(lmi):
						lmi.material_overlay = null
				if _lucrehulk_core != null and is_instance_valid(_lucrehulk_core):
					_lucrehulk_core.set_shielded(false)
					if vfx != null:
						vfx.spawn_explosion(_lucrehulk_core.global_position, 7.5, Color(0.28, 0.88, 1.0), true)
				if _lucrehulk_perch_ctrl != null and is_instance_valid(_lucrehulk_perch_ctrl):
					_lucrehulk_perch_ctrl.set_lucrehulk_shields_down(true)
				reactor_destroyed_notice.emit("SHIELDS DOWN! FLY INTO HANGAR BAY & DESTROY MAIN REACTOR!", Color(0.32, 1.0, 0.62))
			else:
				_lucrehulk_shield_flash = 1.0
				if _lucrehulk_hull_shield_mat != null:
					_lucrehulk_hull_shield_mat.set_shader_parameter("shield_strength", 0.5)
					_lucrehulk_hull_shield_mat.set_shader_parameter("hit_flash", 1.0)
					_lucrehulk_hull_shield_mat.set_shader_parameter("hit_pos_world", wp)
					_lucrehulk_hull_shield_mat.set_shader_parameter("has_hit_pos", 1.0)
				reactor_destroyed_notice.emit("%s DESTROYED (%d REMAINING)" % [g_name, _lucrehulk_shields_alive], Color(0.32, 0.88, 1.0))
			objective_ticket_delta.emit("empire", 15)
		)
		_lucrehulk_shield_gens.append(sg)
		_lucrehulk_shields_alive += 1
		enemy_units.append(sg)
		extra_subs.append(sg)
		radar_contacts.append({"node": sg, "team": "capital"})

	CollisionBaker.attach_mesh_colliders(root, 2, false, 2.5)
	# Frostbite BF2 interior ReflectionProbe + dusty-gold FogVolume inside Lucrehulk Core Cathedral & Hangar Jaws
	CinemaFX.attach_bf2_interior_lighting(root, Vector3(0.0, -14.0, 120.0), Vector3(440.0, 160.0, 560.0), {
		"node_name": "BF2InteriorLighting_LucrehulkCore",
		"ambient_color": Color(0.10, 0.075, 0.045),
		"ambient_energy": 0.78,
		"probe_intensity": 0.86,
		"blend_distance": 16.0,
		"max_distance": 450.0,
		"fog_density": 0.0075,
		"fog_albedo": Color(0.92, 0.72, 0.42),
		"fog_emission": Color(0.04, 0.025, 0.008),
		"fog_edge_fade": 0.25,
		"godrays": [
			{
				"name": "LucrehulkCoreShaft0",
				"pos": Vector3(-55.0, 52.0, -109.0),
				"target": Vector3(0.0, -28.0, -109.0),
				"color": Color(1.0, 0.76, 0.42),
				"energy": 11.0,
				"vol_energy": 6.2,
				"range": 175.0,
				"angle": 34.0,
				"shadows": false,
			},
			{
				"name": "LucrehulkCoreShaft1",
				"pos": Vector3(55.0, 52.0, -109.0),
				"target": Vector3(0.0, -28.0, -109.0),
				"color": Color(1.0, 0.68, 0.34),
				"energy": 10.0,
				"vol_energy": 5.8,
				"range": 175.0,
				"angle": 34.0,
				"shadows": false,
			},
		],
	})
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
	_collision_spheres: Array,
	perch_ctrl: VulturePerchController = null
) -> void:
	_tid = tid
	_battle_root_ref = battle_root
	_enemy_units_ref = enemy_units
	_radar_contacts_ref = radar_contacts
	_realworld_terrain = null
	_starkiller_director = null
	match tid:
		"lucrehulk_dock":
			_build_lucrehulk_dock(battle_root, vfx, radar_contacts, enemy_units, extra_subs, perch_ctrl)
		"fondor":
			_build_fondor(battle_root, vfx, radar_contacts, enemy_units, extra_subs)
		"star_forge":
			_build_star_forge(battle_root, vfx, radar_contacts, enemy_units, extra_subs)
		"geonosis_rings":
			_build_geonosis_rings(battle_root, vfx, tumbling_asteroids, perch_ctrl)
		"mustafar":
			_build_mustafar(surface_root, vfx, perch_ctrl)
		"vong_coruscant":
			_build_vong_coruscant(battle_root, vfx)
		"starkiller_base":
			_build_starkiller_base(surface_root, vfx, radar_contacts, enemy_units, extra_subs)
		"supremacy_dqar":
			_build_supremacy_dqar(battle_root, vfx)
		"sinta_glacier":
			attach_sinta_glacier_interior(battle_root)
		"exegol":
			_build_exegol(surface_root, vfx, radar_contacts, enemy_units, extra_subs)

static func attach_sinta_glacier_interior(root: Node3D) -> Node3D:
	if root == null:
		return null
	return CinemaFX.attach_bf2_interior_lighting(root, Vector3(0.0, 110.0, -5600.0), Vector3(1100.0, 480.0, 7800.0), {
		"node_name": "BF2InteriorLighting_SintaGlacier",
		"ambient_color": Color(0.08, 0.24, 0.30),
		"ambient_energy": 0.85,
		"probe_intensity": 0.90,
		"blend_distance": 32.0,
		"max_distance": 1200.0,
		"fog_density": 0.0065,
		"fog_albedo": Color(0.45, 0.88, 1.0),
		"fog_emission": Color(0.06, 0.18, 0.24),
		"fog_edge_fade": 0.10,
		"godrays": [
			{
				"name": "SintaAtriumSkylightSpot0",
				"pos": Vector3(-220.0, 350.0, -140.0),
				"target": Vector3(-120.0, -160.0, 20.0),
				"color": Color(0.56, 0.94, 1.0),
				"energy": 18.0,
				"vol_energy": 8.0,
				"range": 720.0,
				"angle": 34.0,
				"shadows": false,
			},
			{
				"name": "SintaAtriumSkylightSpot1",
				"pos": Vector3(240.0, 340.0, -60.0),
				"target": Vector3(140.0, -160.0, 60.0),
				"color": Color(0.48, 0.92, 1.0),
				"energy": 16.0,
				"vol_energy": 7.5,
				"range": 720.0,
				"angle": 32.0,
				"shadows": false,
			},
		],
	})

func _build_lucrehulk_dock(
	root: Node3D,
	vfx: SpaceVFX,
	radar_contacts: Array,
	enemy_units: Array[Node3D],
	extra_subs: Array,
	perch_ctrl: VulturePerchController = null
) -> void:
	# Sculpted AAA EC Henry-inspired Trade Federation Orbital Docking Spire (1:1 meter GLB, 3600m tall)
	var spire_node := _instantiate_exact_glb("res://assets/env/lucrehulk_docking_spire.glb")
	if spire_node != null:
		spire_node.name = "LucrehulkDockingSpire"
		spire_node.position = Vector3(110.0, 0.0, -1950.0)
		spire_node.scale = Vector3.ONE
		root.add_child(spire_node)
		CollisionBaker.attach_mesh_colliders(spire_node, 2, false, 3.0)
		CinemaFX.attach_bf2_interior_lighting(spire_node, Vector3(0.0, 40.0, 0.0), Vector3(520.0, 420.0, 520.0), {
			"node_name": "BF2InteriorLighting_SpireCore",
			"ambient_color": Color(0.11, 0.08, 0.05),
			"ambient_energy": 0.72,
			"probe_intensity": 0.82,
			"blend_distance": 24.0,
			"max_distance": 600.0,
			"fog_density": 0.0, # the spire is a closed hull, fog around it would hang in open space
		})

	var docked_specs: Array = [
		["res://assets/fotg/lucrehulk.glb", 1120.0, Vector3(-760.0, 520.0, -1480.0), 18.0],
		["res://assets/fotg/lucrehulk.glb", 1100.0, Vector3(960.0, 210.0, -1520.0), -26.0],
		["res://assets/fotg/lucrehulk.glb", 1100.0, Vector3(860.0, -440.0, -1420.0), -14.0],
		["res://assets/env/dreadnaught_cruiser_aaa.glb", 600.0, Vector3(-820.0, -160.0, -760.0), 22.0],
		["res://assets/env/cis_missile_frigate_aaa.glb", 500.0, Vector3(760.0, 310.0, -780.0), -28.0],
	]
	for ds in docked_specs:
		var gp: String = str(ds[0])
		if ResourceLoader.exists(gp):
			var lh := ShipCatalog.instantiate_glb(gp, float(ds[1]), float(ds[3]))
			lh.position = ds[2]
			CinemaFX._disable_shadow_recursive(lh)
			root.add_child(lh)
			CollisionBaker.attach_mesh_colliders(lh, 2, false, 3.0)
			if perch_ctrl != null:
				perch_ctrl.populate_cis_capital(lh, gp, float(ds[1]), "vulture", 440.0)

	build_flyable_lucrehulk(root, Vector3(0.0, 120.0, -880.0), 0.0, vfx, radar_contacts, enemy_units, extra_subs, perch_ctrl, "vulture")

	for es in [
		["res://assets/fotg/venator.glb", 680.0, Vector3(-640.0, 90.0, -280.0), 152.0],
		["res://assets/og/acclamator.glb", 620.0, Vector3(660.0, 40.0, -340.0), -148.0],
	]:
		if ResourceLoader.exists(str(es[0])):
			var ship := ShipCatalog.instantiate_glb(str(es[0]), float(es[1]), float(es[3]))
			ShipCatalog.set_landing_gear_state(ship, 0.0)
			ship.position = es[2]
			CinemaFX._disable_shadow_recursive(ship)
			root.add_child(ship)
			CollisionBaker.attach_mesh_colliders(ship, 2, false, 3.0)
	_spawn_distant_skybox_fleet(root, "LucrehulkFleet", [
		["res://assets/fotg/lucrehulk.glb", 1680.0, Vector3(-2350.0, 620.0, -3650.0), Vector3(3.0, 26.0, -4.0)],
		["res://assets/fotg/munificent.glb", 1040.0, Vector3(2180.0, 480.0, -3420.0), Vector3(-2.0, -34.0, 5.0)],
		["res://assets/fotg/lucrehulk.glb", 1560.0, Vector3(-420.0, 880.0, -4450.0), Vector3(4.0, -14.0, -2.0)],
	], Color(0.18, 0.22, 0.30), 0.46, 0.44, 0.66)
	vfx.spawn_explosion(Vector3(-420.0, 260.0, -1180.0), 5.2, Color(1.0, 0.56, 0.14))
	vfx.spawn_explosion(Vector3(490.0, 185.0, -1090.0), 4.8, Color(1.0, 0.48, 0.12))

func _build_fondor(
	root: Node3D,
	vfx: SpaceVFX,
	radar_contacts: Array = [],
	enemy_units: Array[Node3D] = [],
	extra_subs: Array = []
) -> void:
	const FD_SCALE: float = 2.15
	var dock := Node3D.new()
	dock.name = "FondorDrydockRoot"
	# Keeps Hero Pier #0 outer tunnel mouth (local Z=+2442m) ~460m straight ahead of player spawn
	dock.position = Vector3(-426.0, 58.0, -2828.0)
	dock.rotation_degrees = Vector3(0.0, 14.0, 0.0)
	root.add_child(dock)

	# Sculpted AAA Battlefront II (2017) Fondor Orbital Ring Shipyard Drydock (2.15x monumental scale, ~4.9 km span!)
	# Hero Pier Arm #0 extends along local +Z (Z=894..2442m) with 100% open 1,505m x 103m x 69m fly-through tunnel!
	_welding_lights.clear()
	_welding_arcs.clear()
	_fondor_core_arcs.clear()
	_fondor_projectors_alive = 0
	var drydock := _instantiate_exact_glb("res://assets/env/fondor_drydock.glb")
	if drydock != null:
		drydock.name = "FondorDrydockMesh"
		drydock.scale = Vector3.ONE
		# Calibrate Frostbite-style HDR emissive fixtures across tunnel LEDs, cyan ring bays & terrace windows
		var fd_stack: Array[Node] = [drydock]
		while not fd_stack.is_empty():
			var f_cur: Node = fd_stack.pop_back()
			if f_cur is MeshInstance3D:
				var fmi: MeshInstance3D = f_cur as MeshInstance3D
				if fmi.mesh != null:
					for s in range(fmi.mesh.get_surface_count()):
						var fmat: Material = fmi.get_active_material(s)
						if fmat is StandardMaterial3D:
							var fstd: StandardMaterial3D = fmat as StandardMaterial3D
							var fnm: String = fstd.resource_name.to_lower()
							if "tunnelled" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_enabled = true
								fdup.emission = Color(0.84, 0.96, 1.0)
								fdup.emission_energy_multiplier = 3.2
								fmi.set_surface_override_material(s, fdup)
							elif "hangarglow" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_enabled = true
								fdup.emission = Color(0.42, 0.86, 1.0)
								fdup.emission_energy_multiplier = 2.6
								fmi.set_surface_override_material(s, fdup)
							elif "warmwindow" in fnm or "worklamp" in fnm or "bridgegallery" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_enabled = true
								fdup.emission = Color(1.0, 0.76, 0.36)
								fdup.emission_energy_multiplier = 2.4
								fmi.set_surface_override_material(s, fdup)
							elif "statusred" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_enabled = true
								fdup.emission = Color(1.0, 0.20, 0.14)
								fdup.emission_energy_multiplier = 3.4
								fmi.set_surface_override_material(s, fdup)
							elif "reactorcyan" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_enabled = true
								fdup.emission = Color(0.24, 0.86, 1.0)
								fdup.emission_energy_multiplier = 5.4
								fmi.set_surface_override_material(s, fdup)
							elif "durasteelhull" in fnm:
								var fdup := fstd.duplicate() as StandardMaterial3D
								fdup.emission_energy_multiplier = maxf(fdup.emission_energy_multiplier, 1.8)
								fmi.set_surface_override_material(s, fdup)
			for fch in f_cur.get_children():
				fd_stack.append(fch)
		dock.add_child(drydock)

	# 1. Four Full-Sized 880m Docked Imperial Star Destroyers berthed cleanly around the 4.9 km Orbital Shipyard!
	#    Each ISD sits completely inside its 1,548m pier berth between upper (Y=+120m) & lower (Y=-99m) crimson
	#    docking clamp booms with ZERO triangle clipping (38.4m+ BVH clearance!). Berth #0-Port's ISD starboard
	#    flank runs parallel 44m outside Hero Pier #0's twin giant panoramic viewing windows!
	if ResourceLoader.exists("res://assets/fotg/isd.glb"):
		var berth_isd_pos := Vector3(-475.0, 48.0, 1695.0)
		var isd_dock0 := ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 880.0, 162.5)
		isd_dock0.name = "FondorDockedISD0"
		isd_dock0.position = berth_isd_pos
		if CinemaFX.is_mobile_gfx():
			CinemaFX._disable_shadow_recursive(isd_dock0)
		dock.add_child(isd_dock0)

		# Pier #1 Port (120 deg), Pier #2 Port (240 deg) & Pier #1 Starboard (120 deg mirrored)
		# Using exact berth pivots prevents rotated-AABB scale drift & guarantees identical zero-clip clearance!
		var extra_berths: Array = [
			["FondorBerth1Pivot", 120.0, "FondorDockedISD1", berth_isd_pos, 162.5],
			["FondorBerth2Pivot", 240.0, "FondorDockedISD2", berth_isd_pos, 162.5],
			["FondorBerth1StbdPivot", 120.0, "FondorDockedISD3", Vector3(-berth_isd_pos.x, berth_isd_pos.y, berth_isd_pos.z), -162.5],
		]
		for eb in extra_berths:
			var bp := Node3D.new()
			bp.name = str(eb[0])
			bp.rotation_degrees.y = float(eb[1])
			dock.add_child(bp)
			var isd_extra := ShipCatalog.instantiate_glb("res://assets/fotg/isd.glb", 880.0, float(eb[4]))
			isd_extra.name = str(eb[2])
			isd_extra.position = eb[3] as Vector3
			CinemaFX._disable_shadow_recursive(isd_extra)
			bp.add_child(isd_extra)

	# 2. Crisp Battlefront II Interior Tunnel Lighting (scaled cleanly to 1,505m x 103m x 69m tunnel!)
	#    Cool cyan-white LED fill + warm copper bounce lighting up overhead pipes, ribs & power cores!
	var tunnel_light_specs: Array = [
		[Vector3(0.0, 6.0, 1080.0) * FD_SCALE, Color(0.84, 0.94, 1.0), 18.0, 195.0 * FD_SCALE],
		[Vector3(-8.0, 8.0, 915.0) * FD_SCALE, Color(0.56, 0.86, 1.0), 21.0, 210.0 * FD_SCALE],
		[Vector3(14.0, -4.0, 815.0) * FD_SCALE, Color(1.0, 0.68, 0.36), 15.0, 175.0 * FD_SCALE],
		[Vector3(-8.0, 8.0, 680.0) * FD_SCALE, Color(0.56, 0.86, 1.0), 21.0, 210.0 * FD_SCALE],
		[Vector3(12.0, -4.0, 560.0) * FD_SCALE, Color(1.0, 0.70, 0.38), 15.0, 175.0 * FD_SCALE],
		[Vector3(0.0, 8.0, 445.0) * FD_SCALE, Color(0.84, 0.94, 1.0), 18.0, 215.0 * FD_SCALE],
		# Cool cyan inner orbital ring aperture radiance + subtle cool ISD flank illumination outside windows
		[Vector3(0.0, 18.0, 0.0) * FD_SCALE, Color(0.42, 0.84, 1.0), 28.0, 460.0 * FD_SCALE],
		[Vector3(-125.0, 22.0, 780.0) * FD_SCALE, Color(0.76, 0.88, 1.0), 20.0, 340.0 * FD_SCALE],
	]
	var tunnel_omni_mul: float = 0.85 if CinemaFX.is_mobile_gfx() else 0.30
	for tls in tunnel_light_specs:
		var tl := OmniLight3D.new()
		tl.light_color = tls[1] as Color
		tl.light_energy = float(tls[2]) * tunnel_omni_mul
		tl.omni_range = float(tls[3])
		tl.light_volumetric_fog_energy = 0.0
		tl.shadow_enabled = false
		tl.position = tls[0] as Vector3
		dock.add_child(tl)

	# 3. Crackling Blue Electrical Plasma Arcs on Tunnel Power Core Nodes (BF2 uploaded_media_2!)
	#    Strictly mounted high in ceiling bay (Y >= +42m) & named with "Lightning" so zero collision!
	var arc_sh := Shader.new()
	arc_sh.code = CinemaFX.with_thin_lines(FORCE_BOLT_SHADER)
	var arc_core_mat := ShaderMaterial.new()
	arc_core_mat.shader = arc_sh
	arc_core_mat.set_shader_parameter("core_col", Color(0.95, 0.99, 1.0))
	arc_core_mat.set_shader_parameter("bolt_col", Color(0.28, 0.78, 1.0))
	arc_core_mat.set_shader_parameter("violet_col", Color(0.36, 0.56, 1.0))
	arc_core_mat.set_shader_parameter("is_core", 1.0)
	arc_core_mat.set_shader_parameter("intensity", 6.9)
	var arc_glow_mat := ShaderMaterial.new()
	arc_glow_mat.shader = arc_sh
	arc_glow_mat.set_shader_parameter("core_col", Color(0.76, 0.94, 1.0))
	arc_glow_mat.set_shader_parameter("bolt_col", Color(0.22, 0.72, 1.0))
	arc_glow_mat.set_shader_parameter("violet_col", Color(0.32, 0.50, 1.0))
	arc_glow_mat.set_shader_parameter("is_core", 0.0)
	arc_glow_mat.set_shader_parameter("min_half_px", 5.0)
	arc_glow_mat.set_shader_parameter("intensity", 3.0)

	var core_arc_specs: Array = [
		[Vector3(-9.5, 23.0, 680.0) * FD_SCALE, Vector3(0.0, 0.0, 90.0), 12.0 * FD_SCALE],
		[Vector3(9.5, 23.0, 680.0) * FD_SCALE, Vector3(0.0, 0.0, -90.0), 12.0 * FD_SCALE],
		[Vector3(-9.5, 23.0, 915.0) * FD_SCALE, Vector3(0.0, 0.0, 90.0), 12.0 * FD_SCALE],
		[Vector3(9.5, 23.0, 915.0) * FD_SCALE, Vector3(0.0, 0.0, -90.0), 12.0 * FD_SCALE],
	]
	for cai in range(core_arc_specs.size()):
		var cas: Array = core_arc_specs[cai]
		var bolt_n: Node3D = _build_jagged_force_bolt(4100 + cai * 29, float(cas[2]), arc_core_mat, arc_glow_mat)
		bolt_n.name = "FondorCoreLightningBolt_%d" % cai
		bolt_n.position = cas[0] as Vector3
		bolt_n.rotation_degrees = cas[1] as Vector3
		bolt_n.scale = Vector3(0.18, 1.0, 0.18)
		dock.add_child(bolt_n)
		_fondor_core_arcs.append({
			"node": bolt_n,
			"phase": float(cai) * 1.67 + 0.3,
			"freq": 13.0 + float(cai) * 3.8,
		})

	# 4. 6 Pulsing Blue-White Industrial Welding Arcs along Crimson Clamps locking Docked ISD #0!
	var weld_sh := Shader.new()
	weld_sh.code = WELD_FLARE_SHADER
	var spark_mat := StandardMaterial3D.new()
	spark_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	spark_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	spark_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	spark_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	spark_mat.albedo_color = Color(1.0, 0.84, 0.44, 0.90)
	spark_mat.emission_enabled = true
	spark_mat.emission = Color(1.0, 0.68, 0.24)
	spark_mat.emission_energy_multiplier = 5.4
	var weld_rng := RandomNumberGenerator.new()
	weld_rng.seed = 4077
	var weld_specs: Array = [
		Vector3(-433.0, 96.0, 1615.0),
		Vector3(-433.0, -76.0, 1615.0),
		Vector3(-232.0, 20.0, 1480.0),
		Vector3(-235.0, -14.0, 1740.0),
		Vector3(-238.0, 12.0, 1945.0),
		Vector3(-560.0, 42.0, 1595.0),
	]
	for w_idx in range(weld_specs.size()):
		var wp: Vector3 = weld_specs[w_idx] as Vector3
		var wmat := ShaderMaterial.new()
		wmat.shader = weld_sh
		wmat.set_shader_parameter("flare_col", Color(0.76, 0.94, 1.0))
		wmat.set_shader_parameter("warm_col", Color(1.0, 0.66, 0.22))
		wmat.set_shader_parameter("intensity", 1.25)
		var fquad := QuadMesh.new()
		fquad.size = Vector2(42.0, 42.0)
		var fmi := MeshInstance3D.new()
		fmi.name = "FondorWeldFlare_%d" % w_idx
		fmi.mesh = fquad
		fmi.material_override = wmat
		fmi.position = wp
		fmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		dock.add_child(fmi)

		var sp_mm := MultiMesh.new()
		sp_mm.transform_format = MultiMesh.TRANSFORM_3D
		var sp_bm := BoxMesh.new()
		sp_bm.size = Vector3(0.45, 0.45, 11.5)
		sp_mm.mesh = sp_bm
		sp_mm.instance_count = 8
		for si in range(8):
			var sdir := Vector3(
				weld_rng.randf_range(-0.9, 0.9),
				weld_rng.randf_range(-0.9, 0.7),
				weld_rng.randf_range(-0.8, 0.8)
			).normalized()
			var sb := Basis().looking_at(sdir, Vector3.UP)
			sp_mm.set_instance_transform(si, Transform3D(sb, sdir * weld_rng.randf_range(6.0, 22.0)))
		var sp_mmi := MultiMeshInstance3D.new()
		sp_mmi.name = "FondorWeldSpark_%d" % w_idx
		sp_mmi.multimesh = sp_mm
		sp_mmi.material_override = spark_mat
		sp_mmi.position = wp
		sp_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		dock.add_child(sp_mmi)

		var wl := OmniLight3D.new()
		wl.light_color = Color(0.84, 0.92, 1.0) if (w_idx % 2 == 0) else Color(1.0, 0.70, 0.28)
		wl.light_energy = 15.0
		wl.omni_range = 420.0
		wl.light_volumetric_fog_energy = 0.0
		wl.shadow_enabled = false
		wl.position = wp + Vector3(0.0, -12.0, 0.0)
		dock.add_child(wl)
		_welding_lights.append(wl)
		_welding_arcs.append({
			"mat": wmat,
			"sparks": sp_mmi,
			"light": wl,
			"phase": float(w_idx) * 1.93 + 0.4,
			"freq": 15.0 + float(w_idx) * 4.7,
		})

	# 5. Bake Exact Concave Trimesh Colliders around Ring, Piers, Clamps & Docked ISDs
	#    (Hero Pier Arm #0's 1,505m Fly-Through Tunnel Bore & Crater Ramp remain 100% OPEN & COLLISION-FREE!)
	CollisionBaker.attach_mesh_colliders(dock, 2, false, 3.2)

	# 5b. Battlefront II Frostbite Fondor Tunnel Interior Lighting:
	#     Box-projected dark-steel ReflectionProbe + blue-grey FogVolume + 3 diagonal viewport god-ray shafts
	#     + warm copper-orange reactor coil accent lights (scaled to 2.15x, auto-skipped on Mobile!).
	CinemaFX.attach_bf2_interior_lighting(dock, Vector3(0.0, 2.0, 776.0) * FD_SCALE, Vector3(115.0, 72.0, 730.0) * FD_SCALE, {
		"node_name": "BF2InteriorLighting_FondorTunnel",
		"ambient_color": Color(0.05, 0.07, 0.10),
		"ambient_energy": 0.58,
		"probe_intensity": 0.80,
		"blend_distance": 24.0,
		"max_distance": 1100.0,
		"fog_density": 0.0026,
		"fog_albedo": Color(0.46, 0.62, 0.80),
		"fog_emission": Color(0.004, 0.007, 0.012),
		"fog_edge_fade": 0.28,
		"godrays": [
			{
				"name": "FondorViewportGodray0",
				"pos": Vector3(-44.0, 15.5, -96.0) * FD_SCALE,
				"target": Vector3(12.0, -23.0, -76.0) * FD_SCALE,
				"color": Color(0.70, 0.88, 1.0),
				"energy": 14.0,
				"vol_energy": 14.0,
				"range": 145.0 * FD_SCALE,
				"angle": 25.0,
				"attenuation": 1.30,
				"angle_attenuation": 1.50,
				"shadows": true,
			},
			{
				"name": "FondorViewportGodray1",
				"pos": Vector3(-44.0, 15.5, 108.0) * FD_SCALE,
				"target": Vector3(12.0, -23.0, 128.0) * FD_SCALE,
				"color": Color(0.72, 0.90, 1.0),
				"energy": 14.0,
				"vol_energy": 14.0,
				"range": 145.0 * FD_SCALE,
				"angle": 25.0,
				"attenuation": 1.30,
				"angle_attenuation": 1.50,
				"shadows": true,
			},
			{
				"name": "FondorViewportGodray2",
				"pos": Vector3(-44.0, 15.0, 174.0) * FD_SCALE,
				"target": Vector3(12.0, -23.0, 194.0) * FD_SCALE,
				"color": Color(0.68, 0.86, 1.0),
				"energy": 13.0,
				"vol_energy": 13.0,
				"range": 145.0 * FD_SCALE,
				"angle": 24.0,
				"attenuation": 1.30,
				"angle_attenuation": 1.50,
				"shadows": true,
			},
		],
		"accents": [
			{
				"name": "FondorCopperReactorAccent0",
				"pos": Vector3(14.0, 13.0, -96.0) * FD_SCALE,
				"color": Color(1.0, 0.48, 0.14),
				"energy": 12.0,
				"range": 90.0 * FD_SCALE,
				"vol_energy": 2.4,
			},
			{
				"name": "FondorCopperReactorAccent1",
				"pos": Vector3(-12.0, -8.0, -186.0) * FD_SCALE,
				"color": Color(1.0, 0.46, 0.12),
				"energy": 11.0,
				"range": 85.0 * FD_SCALE,
				"vol_energy": 2.0,
			},
			{
				"name": "FondorCopperReactorAccent2",
				"pos": Vector3(14.0, 13.0, 139.0) * FD_SCALE,
				"color": Color(1.0, 0.48, 0.14),
				"energy": 12.0,
				"range": 90.0 * FD_SCALE,
				"vol_energy": 2.4,
			},
			{
				"name": "FondorCopperReactorAccent3",
				"pos": Vector3(16.0, -6.0, 39.0) * FD_SCALE,
				"color": Color(1.0, 0.50, 0.16),
				"energy": 10.5,
				"range": 85.0 * FD_SCALE,
				"vol_energy": 2.0,
			},
		],
	})

	# 6. 3 Destructible BF2 Starfighter Assault Shield Projectors seated FLUSH on 2.15x Ring Parapet & Pier #0 Rib!
	var proj_glb := "res://assets/env/imperial_void_shield_gen_aaa.glb"
	var proj_specs: Array = [
		["FondorShieldProjAlpha", "SHIELD PROJECTOR ALPHA", Vector3(-348.3, 170.0, 791.2)],
		["FondorShieldProjBeta", "SHIELD PROJECTOR BETA", Vector3(0.0, 126.5, 1651.2)],
		["FondorShieldProjGamma", "SHIELD PROJECTOR GAMMA", Vector3(348.3, 170.0, 791.2)],
	]
	for ps in proj_specs:
		var sp_node := ReactorCoreTarget.new()
		sp_node.name = str(ps[0])
		dock.add_child(sp_node)
		sp_node.position = ps[2] as Vector3
		sp_node.setup_shield_gen(str(ps[1]), "empire", 280.0, 34.0, vfx, proj_glb)
		_fondor_projectors_alive += 1
		sp_node.core_destroyed.connect(func(p_name: String, wp: Vector3):
			_fondor_projectors_alive = maxi(0, _fondor_projectors_alive - 1)
			objective_ticket_delta.emit("empire", 20)
			if _fondor_projectors_alive == 0:
				reactor_destroyed_notice.emit("ALL SHIELD PROJECTORS DESTROYED - IMPERIAL DRYDOCK EXPOSED!", Color(0.32, 1.0, 0.62))
			else:
				reactor_destroyed_notice.emit("%s DESTROYED (%d REMAINING)" % [p_name, _fondor_projectors_alive], Color(0.32, 0.88, 1.0))
			if vfx != null:
				vfx.spawn_explosion(wp, 8.2, Color(0.34, 0.88, 1.0), true)
		)
		enemy_units.append(sp_node)
		extra_subs.append(sp_node)
		radar_contacts.append({"node": sp_node, "team": "capital"})

	# 7. Battlefront II Orbital Fleet Staging around the 4.9 km Ring Aperture & Clamp Berths (ZERO overlap verified!)
	var escort_specs: Array = [
		["res://assets/env/mc80_liberty_aaa.glb", 680.0, Vector3(-75.0, 395.0, -45.0), 124.0, true],
		["res://assets/env/arquitens_aaa.glb", 310.0, Vector3(780.0, 185.0, 1820.0), -142.0, true],
		["res://assets/env/raider_corvette_aaa.glb", 220.0, Vector3(580.0, -145.0, 1340.0), -118.0, true],
		["res://assets/fotg/gozanti.glb", 110.0, Vector3(-860.0, 295.0, 1260.0), 48.0, true],
		["res://assets/env/cr90_aaa.glb", 220.0, Vector3(-980.0, 440.0, 420.0), 154.0, true],
		["res://assets/env/xq6_platform_aaa.glb", 480.0, Vector3(1340.0, -215.0, 940.0), -34.0, true],
	]
	for es in escort_specs:
		var egp: String = str(es[0])
		if ResourceLoader.exists(egp):
			var en := ShipCatalog.instantiate_glb(egp, float(es[1]), float(es[3]))
			en.position = es[2] as Vector3
			CinemaFX._disable_shadow_recursive(en)
			dock.add_child(en)
			if bool(es[4]):
				CollisionBaker.attach_mesh_colliders(en, 2, false, 2.5)

	# Distant Orbital Defense Armada silhouettes framing Fondor deep-space horizon
	_spawn_distant_skybox_fleet(root, "FondorFleet", [
		["res://assets/env/isd2_aaa.glb", 1680.0, Vector3(-3650.0, 740.0, -5650.0), Vector3(4.0, 30.0, -4.0)],
		["res://assets/env/isd2_aaa.glb", 1780.0, Vector3(3480.0, 820.0, -5920.0), Vector3(3.0, -36.0, 5.0)],
		["res://assets/env/arquitens_aaa.glb", 680.0, Vector3(-1680.0, 760.0, -4980.0), Vector3(2.0, 22.0, -3.0)],
	], Color(0.22, 0.24, 0.34), 0.48, 0.44, 0.66)
	vfx.spawn_explosion(dock.global_transform * Vector3(-620.0, 320.0, 920.0), 5.6, Color(1.0, 0.56, 0.14))

func _build_star_forge(root: Node3D, vfx: SpaceVFX, radar_contacts: Array, enemy_units: Array[Node3D], extra_subs: Array) -> void:
	var star_pos := Vector3(0.0, -760.0, -1580.0)
	var sf_pos := Vector3(0.0, 260.0, -1180.0)
	_star_forge_stabilizers_alive = 0
	_star_forge_sith_cd = 15.0

	# Animated turbulent plasma Rakatan star + additive fiery corona shell!
	var star_sh := Shader.new()
	star_sh.code = SOLAR_STAR_SHADER
	var smat := ShaderMaterial.new()
	smat.shader = star_sh
	var star_mi := MeshInstance3D.new()
	star_mi.name = "StarForgeSunGlow"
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
	cor_mi.name = "StarForgeCoronaGlow"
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
	_star_forge_beam.name = "StarForgePlasmaBeam"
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

	if ResourceLoader.exists("res://assets/og/starforge.glb"):
		var sf := ShipCatalog.instantiate_glb("res://assets/og/starforge.glb", 2050.0, 12.0)
		sf.position = sf_pos
		CinemaFX._disable_shadow_recursive(sf)
		root.add_child(sf)
		CollisionBaker.attach_mesh_colliders(sf, 2, false, 3.0)

	# 4 Destructible AAA Blender 5.3 Rakatan Solar Stabilizer Pylons orbiting the Star Forge (ZERO primitive atom rings!)
	var stab_specs: Array = [
		["StarForgeStabNW", "RAKATAN STABILIZER ALPHA", sf_pos + Vector3(-280.0, 95.0, 260.0)],
		["StarForgeStabNE", "RAKATAN STABILIZER BETA", sf_pos + Vector3(280.0, 95.0, 260.0)],
		["StarForgeStabSW", "RAKATAN STABILIZER GAMMA", sf_pos + Vector3(-260.0, -115.0, 220.0)],
		["StarForgeStabSE", "RAKATAN STABILIZER DELTA", sf_pos + Vector3(260.0, -115.0, 220.0)],
	]
	for ss in stab_specs:
		var st_c := ReactorCoreTarget.new()
		st_c.name = str(ss[0])
		root.add_child(st_c)
		st_c.position = ss[2] as Vector3
		st_c.setup_core(str(ss[1]), "empire", 280.0, 38.0, Color(1.0, 0.58, 0.18), vfx, false, true, true, "res://assets/env/rakatan_solar_stabilizer_aaa.glb", 115.0, 0.0)
		st_c.core_destroyed.connect(func(s_name: String, wp: Vector3):
			_star_forge_stabilizers_alive = maxi(0, _star_forge_stabilizers_alive - 1)
			objective_ticket_delta.emit("empire", 22)
			if _star_forge_stabilizers_alive == 0:
				if _star_forge_beam != null and is_instance_valid(_star_forge_beam):
					_star_forge_beam.visible = false
				reactor_destroyed_notice.emit("STAR FORGE SOLAR STABILIZERS DESTROYED - STATION COLLAPSING!", Color(1.0, 0.62, 0.18))
				objective_ticket_delta.emit("empire", 40)
			else:
				reactor_destroyed_notice.emit("%s DESTROYED (%d REMAINING)" % [s_name, _star_forge_stabilizers_alive], Color(1.0, 0.68, 0.24))
			if vfx != null:
				vfx.spawn_explosion(wp, 7.2, Color(1.0, 0.56, 0.14), true)
		)
		_star_forge_stabilizers_alive += 1
		enemy_units.append(st_c)
		extra_subs.append(st_c)
		radar_contacts.append({"node": st_c, "team": "capital"})

	for ar in [
		["res://assets/og/sith_battlecruiser.glb", 900.0, Vector3(-620.0, 225.0, -1040.0), -28.0],
		["res://assets/og/sith_destroyer.glb", 680.0, Vector3(680.0, 185.0, -920.0), 32.0],
		["res://assets/og/centurion.glb", 720.0, Vector3(-480.0, 60.0, -340.0), 152.0],
		["res://assets/og/ebon_hawk.glb", 38.0, Vector3(68.0, 118.0, 240.0), 16.0],
	]:
		if ResourceLoader.exists(str(ar[0])):
			var s := ShipCatalog.instantiate_glb(str(ar[0]), float(ar[1]), float(ar[3]))
			s.position = ar[2]
			CinemaFX._disable_shadow_recursive(s)
			root.add_child(s)
			CollisionBaker.attach_mesh_colliders(s, 2, false, 2.5)
	_spawn_distant_skybox_fleet(root, "StarForgeFleet", [
		["res://assets/og/sith_battlecruiser.glb", 1480.0, Vector3(-2120.0, 620.0, -3420.0), Vector3(4.0, 26.0, -5.0)],
		["res://assets/og/sith_destroyer.glb", 1180.0, Vector3(2040.0, 540.0, -3650.0), Vector3(3.0, -34.0, 4.0)],
		["res://assets/og/sith_battlecruiser.glb", 1360.0, Vector3(720.0, 880.0, -4250.0), Vector3(2.0, -22.0, -3.0)],
	], Color(0.42, 0.22, 0.10), 0.50, 0.42, 0.68)
	vfx.spawn_explosion(Vector3(-220.0, 220.0, -680.0), 5.4, Color(1.0, 0.56, 0.14))

func _build_geonosis_rings(root: Node3D, vfx: SpaceVFX, tumbling_asteroids: Array, perch_ctrl: VulturePerchController = null) -> void:
	# Geonosis orbital skybox already includes the planet & planetary rings - do not spawn a duplicate ring plane!

	var cis_escort_pos: Vector3 = Vector3(-540.0, 290.0, -780.0)
	var cis_frigate_glb: String = "res://assets/env/cis_missile_frigate_aaa.glb"
	if ResourceLoader.exists(cis_frigate_glb):
		var cfrig: Node3D = ShipCatalog.instantiate_glb(cis_frigate_glb, 480.0, -24.0)
		cfrig.position = cis_escort_pos
		CinemaFX._disable_shadow_recursive(cfrig)
		root.add_child(cfrig)
		CollisionBaker.attach_mesh_colliders(cfrig, 2, false, 3.0)
		if perch_ctrl != null:
			perch_ctrl.populate_cis_capital(cfrig, cis_frigate_glb, 480.0, "vulture", 440.0)

	var ast_glbs := [
		"res://assets/env/asteroid_aaa_mega.glb",
		"res://assets/env/asteroid_aaa_large.glb",
		"res://assets/env/asteroid_aaa_medium.glb",
		"res://assets/env/asteroid_aaa_small.glb",
	]
	var rng := RandomNumberGenerator.new()
	rng.seed = 2202
	var is_mob_gr: bool = CinemaFX.is_mobile_gfx()
	var hero_cnt_gr: int = 44 if is_mob_gr else 78
	# Inclined 18-degree Episode II Planetary Ring Plane with crisp sunlit golden shadows & scale hierarchy
	for i in range(hero_cnt_gr):
		var gp: String = ast_glbs[i % ast_glbs.size()]
		if not ResourceLoader.exists(gp):
			continue
		var ext: float = rng.randf_range(130.0, 215.0) if i % 7 == 0 else (rng.randf_range(68.0, 118.0) if i % 3 == 0 else rng.randf_range(24.0, 56.0))
		var rx: float = rng.randf_range(-1650.0, 1650.0)
		var rz: float = rng.randf_range(-1950.0, 420.0)
		var ring_plane_y: float = 95.0 + rx * 0.22 + rz * 0.08 + rng.randf_range(-155.0, 155.0)
		var an := ShipCatalog.instantiate_glb(gp, ext, rng.randf_range(0.0, 360.0))
		an.position = Vector3(rx, ring_plane_y, rz)
		an.rotation_degrees = Vector3(rng.randf() * 360.0, rng.randf() * 360.0, rng.randf() * 360.0)
		if an.position.distance_to(Vector3(0.0, 120.0, 380.0)) < 175.0:
			an.position.z -= 320.0
		if an.position.distance_to(cis_escort_pos) < 300.0:
			an.position.x += 390.0
		if is_mob_gr or i >= 14:
			CinemaFX._disable_shadow_recursive(an)
		root.add_child(an)
		var ast_sb := AnimatableBody3D.new()
		ast_sb.name = "SolidCollider"
		ast_sb.sync_to_physics = false
		ast_sb.collision_layer = 2
		ast_sb.collision_mask = 0
		var ast_cs := CollisionShape3D.new()
		var ast_sp := SphereShape3D.new()
		ast_sp.radius = ext * 0.44
		ast_cs.shape = ast_sp
		ast_sb.add_child(ast_cs)
		an.add_child(ast_sb)
		tumbling_asteroids.append({"node": an, "spin": Vector3(rng.randf_range(-0.18, 0.18), rng.randf_range(-0.22, 0.22), rng.randf_range(-0.15, 0.15)), "ext": ext, "respawn_t": 0.0})

	# Episode II Iconic Hollow Tubular Tunnel Asteroid + Razor-Cleaved Ring Spire Arches (replaces 1,050-tri og/asteroid_cove.glb!)
	var tun_path: String = "res://assets/env/geonosis_ring_tunnel_asteroid.glb" if ResourceLoader.exists("res://assets/env/geonosis_ring_tunnel_asteroid.glb") else "res://assets/og/asteroid_cove.glb"
	if ResourceLoader.exists(tun_path):
		var tunnel_rock := ShipCatalog.instantiate_glb(tun_path, 480.0, 18.0)
		tunnel_rock.name = "GeonosisRingTunnelAsteroid"
		tunnel_rock.position = Vector3(-110.0, 115.0, -420.0)
		root.add_child(tunnel_rock)
		CollisionBaker.attach_mesh_colliders(tunnel_rock, 2, false, 3.0)
	var arch_path: String = "res://assets/env/geonosis_ring_spire_arch.glb" if ResourceLoader.exists("res://assets/env/geonosis_ring_spire_arch.glb") else tun_path
	if ResourceLoader.exists(arch_path):
		for a_info in [
			[Vector3(280.0, 155.0, -820.0), 420.0, -34.0],
			[Vector3(-390.0, 62.0, -1080.0), 390.0, 46.0],
		]:
			var arch_rock := ShipCatalog.instantiate_glb(arch_path, float(a_info[1]), float(a_info[2]))
			arch_rock.position = a_info[0] as Vector3
			if CinemaFX.is_mobile_gfx():
				CinemaFX._disable_shadow_recursive(arch_rock)
			root.add_child(arch_rock)
			CollisionBaker.attach_mesh_colliders(arch_rock, 2, false, 3.0)

	# 2,000+ GPU MultiMesh Ochre Planetary Ring Gravel & Boulder Sheet (1 draw call, massive Episode II depth!)
	var grav_path: String = "res://assets/env/asteroid_gravel_cluster.glb" if ResourceLoader.exists("res://assets/env/asteroid_gravel_cluster.glb") else "res://assets/env/asteroid_aaa_small.glb"
	if ResourceLoader.exists(grav_path):
		var g_scn := ResourceLoader.load(grav_path) as PackedScene
		var g_mesh: Mesh = null
		if g_scn != null:
			var g_tmp := g_scn.instantiate() as Node3D
			if g_tmp != null:
				g_mesh = LOD_CELLS_SCR.with_lods(_bake_scene_to_array_mesh(g_tmp))
				g_tmp.queue_free()
		if g_mesh != null:
			var gr_cnt: int = 550 if is_mob_gr else 2000
			var gr_mm := MultiMesh.new()
			gr_mm.transform_format = MultiMesh.TRANSFORM_3D
			gr_mm.mesh = g_mesh
			gr_mm.instance_count = gr_cnt
			for gi in range(gr_cnt):
				var gx: float = rng.randf_range(-2400.0, 2400.0)
				var gz: float = rng.randf_range(-2600.0, 900.0)
				var gy: float = 95.0 + gx * 0.22 + gz * 0.08 + rng.randf_range(-190.0, 190.0)
				if Vector3(gx, gy, gz).distance_to(Vector3(0.0, 120.0, 380.0)) < 140.0:
					gz -= 280.0
				var gsc: float = rng.randf_range(0.55, 2.8)
				var gb := Basis.from_euler(Vector3(rng.randf() * TAU, rng.randf() * TAU, rng.randf() * TAU)).scaled(Vector3.ONE * gsc)
				gr_mm.set_instance_transform(gi, Transform3D(gb, Vector3(gx, gy, gz)))
			var gr_mmi := MultiMeshInstance3D.new()
			gr_mmi.name = "GeonosisRingGravelSheet"
			gr_mmi.multimesh = gr_mm
			gr_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(gr_mmi)
			LOD_CELLS_SCR.split(gr_mmi, is_mob_gr)

	# 3D Volumetric Sunlit Golden-Amber Planetary Ring Dust Band + Sparkling Ring Motes
	root.add_child(CinemaFX.build_volumetric_weather_volume(
		"GeonosisRingDustVolume",
		Vector3(0.0, 90.0, -760.0),
		Vector3(6400.0, 360.0, 6400.0),
		{
			"top_col": Color(0.96, 0.74, 0.42),
			"mid_col": Color(0.62, 0.38, 0.18),
			"shadow_col": Color(0.18, 0.10, 0.06),
			"sun_tint": Color(1.0, 0.86, 0.56),
			"haze_col": Color(0.52, 0.30, 0.14),
			"sun_dir": Vector3(-0.76, 0.34, -0.55),
			"opacity": 0.36,
			"coverage": 0.56,
			"density_mult": 0.0018,
			"storm_darkening": 0.06,
			"sandstorm_strength": 0.85,
			"near_fade_start": 110.0,
			"near_fade_end": 320.0,
			"spawn_clear_pos": Vector3(0.0, 120.0, 380.0),
			"spawn_clear_radius": 240.0,
			"wind_speed": 14.0,
			"godray_strength": 0.48,
			"seed_offset": Vector2(12.0, 64.0),
		}
	))
	_ext_weather_gpu = CinemaFX.build_weather_particles("ring_dust")
	root.add_child(_ext_weather_gpu)

	_spawn_distant_skybox_fleet(root, "GeoRingsCIS", [
		["res://assets/fotg/lucrehulk.glb", 1560.0, Vector3(-1920.0, 540.0, -3280.0), Vector3(5.0, 22.0, -4.0)],
		["res://assets/fotg/munificent.glb", 1040.0, Vector3(1780.0, 460.0, -3560.0), Vector3(3.0, -36.0, 5.0)],
	], Color(0.46, 0.34, 0.18), 0.50, 0.42, 0.68)
	vfx.spawn_seismic_charge(Vector3(64.0, 118.0, -280.0), Vector3(0.0, -4.0, 12.0), "empire", false, false)

func _build_mustafar(surface_root: Node3D, vfx: SpaceVFX, perch_ctrl: VulturePerchController = null) -> void:
	# 1. 20 km x 20 km Real-World Volcanic Caldera DEM (4m close-up resolution, braided lava river canyon!)
	_realworld_terrain = null
	var rw_must: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_must.name = "MustafarRealWorldTerrain"
	surface_root.add_child(rw_must)
	rw_must.call("setup", {
		"dem_path": "res://assets/terrain/dem/mustafar_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/mustafar_macro_albedo.jpg",
		"detail_alb_path": "res://assets/terrain/mustafar_ash.jpg",
		"detail_nrm_path": "res://assets/terrain/mustafar_ash_n.jpg",
		"detail_rgh_path": "res://assets/terrain/mustafar_ash_r.jpg",
		"cliff_alb_path": "res://assets/terrain/mustafar_basalt.jpg",
		"cliff_nrm_path": "res://assets/terrain/mustafar_basalt_n.jpg",
		"cliff_rgh_path": "res://assets/terrain/mustafar_basalt_r.jpg",
		"detail_mean_col": Color(0.2385, 0.2055, 0.1925),
		"cliff_mean_col": Color(0.2912, 0.2524, 0.2415),
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -1200.0),
		"h_min": -160.0,
		"h_max": 340.0,
		"biome": "volcanic",
		"cast_shadow": true,
		"base_col": Color(0.20, 0.15, 0.14),
		"cliff_col": Color(0.24, 0.18, 0.16),
		"accent_col": Color(0.88, 0.34, 0.08),
		"ambient_col": Color(0.32, 0.14, 0.08),
		"haze_col": Color(0.42, 0.14, 0.045),
		"macro_strength": 0.84,
		"detail_strength": 0.88,
		"strata_strength": 0.68,
		"strata_freq": 0.082,
		"haze_start": 950.0,
		"haze_end": 6200.0,
		"haze_strength": 0.56,
		"waterline_y": -135.4,
		"lava_underglow_strength": 1.15,
		"lava_underglow_col": Color(1.0, 0.28, 0.04),
	})
	_realworld_terrain = rw_must

	# 2. Glowing braided molten magma river plane pooling cleanly inside the carved 20km volcanic canyons
	var lava_sh := Shader.new()
	lava_sh.code = CinemaFX.with_engine_haze(MUSTAFAR_LAVA_SHADER)
	var lmat := ShaderMaterial.new()
	lmat.shader = lava_sh
	lmat.set_shader_parameter("dem_origin", Vector2(-10000.0, -11200.0))
	lmat.set_shader_parameter("world_size", 20000.0)
	if ResourceLoader.exists("res://assets/terrain/mustafar_lava_flow.png"):
		lmat.set_shader_parameter("flow_tex", ResourceLoader.load("res://assets/terrain/mustafar_lava_flow.png"))
		lmat.set_shader_parameter("has_flow_tex", 1.0)
	if ResourceLoader.exists("res://assets/terrain/scan_lava004_alb.jpg") and ResourceLoader.exists("res://assets/terrain/scan_lava004_emi.jpg"):
		lmat.set_shader_parameter("lava_alb_tex", ResourceLoader.load("res://assets/terrain/scan_lava004_alb.jpg"))
		lmat.set_shader_parameter("lava_emi_tex", ResourceLoader.load("res://assets/terrain/scan_lava004_emi.jpg"))
		if ResourceLoader.exists("res://assets/terrain/scan_lava004_n.jpg"):
			lmat.set_shader_parameter("lava_nrm_tex", ResourceLoader.load("res://assets/terrain/scan_lava004_n.jpg"))
		if ResourceLoader.exists("res://assets/terrain/scan_lava004_r.jpg"):
			lmat.set_shader_parameter("lava_rgh_tex", ResourceLoader.load("res://assets/terrain/scan_lava004_r.jpg"))
		lmat.set_shader_parameter("has_lava_scan", 1.0)
	var magma_sea := MeshInstance3D.new()
	magma_sea.name = "MustafarMagmaGlow"
	var pm := PlaneMesh.new()
	pm.size = Vector2(20000.0, 20000.0)
	pm.subdivide_width = 96
	pm.subdivide_depth = 96
	magma_sea.mesh = pm
	magma_sea.material_override = lmat
	magma_sea.position = Vector3(0.0, -135.4, -1200.0)
	magma_sea.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	surface_root.add_child(magma_sea)

	# 3. Four framing volcanic crag spires flanking the central magma canyon (keeping 20km DEM skyline clean)
	var mine_xz := Vector2(-180.0, -680.0)
	if ResourceLoader.exists("res://assets/env/mustafar_volcanic_crags.glb"):
		for hcr in [
			[Vector2(-520.0, -540.0), 220.0, 28.0],
			[Vector2(340.0, -820.0), 210.0, -112.0],
			[Vector2(-680.0, -1420.0), 260.0, 74.0],
			[Vector2(690.0, -1460.0), 255.0, -48.0],
		]:
			var hp: Vector2 = hcr[0] as Vector2
			var hext: float = float(hcr[1])
			var hcrag := ShipCatalog.instantiate_glb("res://assets/env/mustafar_volcanic_crags.glb", hext, float(hcr[2]), false)
			var hcaabb := ShipCatalog._calc_aabb(hcrag)
			var hty: float = _sample_mustafar_caldera_y(hp.x, hp.y)
			var hcy := hty - 0.10 * hext - (hcaabb.position.y if hcaabb.size.length_squared() > 0.01 else -hext * 0.45)
			hcrag.position = Vector3(hp.x, hcy, hp.y)
			_apply_aniso_recursive(hcrag)
			CinemaFX._disable_shadow_recursive(hcrag)
			surface_root.add_child(hcrag)
			CollisionBaker.attach_mesh_colliders(hcrag, 2, false, 3.0)

	# 4. AAA Episode III Klegger Corp Mustafar Mining Complex + sweeping Lava Collector Arm over the magma river
	if ResourceLoader.exists("res://assets/env/mustafar_mining_complex.glb"):
		var mine := ShipCatalog.instantiate_glb("res://assets/env/mustafar_mining_complex.glb", 345.0, 14.0, false)
		mine.name = "MustafarMiningComplex"
		var maabb := ShipCatalog._calc_aabb(mine)
		var mty: float = _sample_mustafar_caldera_y(mine_xz.x, mine_xz.y)
		var mine_y := mty - 3.5 - (maabb.position.y if maabb.size.length_squared() > 0.01 else 0.0)
		mine.position = Vector3(mine_xz.x, mine_y, mine_xz.y)
		_apply_aniso_recursive(mine)
		surface_root.add_child(mine)
		CollisionBaker.attach_mesh_colliders(mine, 2, false, 2.5)

	# 5. Iconic Fortress Vader Monolith looming dramatically atop the northern obsidian ridge (+460, +28, -2100)
	if ResourceLoader.exists("res://assets/env/mustafar_vader_castle.glb"):
		var vader_xz := Vector2(460.0, -2100.0)
		var vcastle := ShipCatalog.instantiate_glb("res://assets/env/mustafar_vader_castle.glb", 310.0, -22.0, false)
		vcastle.name = "FortressVader"
		var vaabb := ShipCatalog._calc_aabb(vcastle)
		var vty: float = _sample_mustafar_caldera_y(vader_xz.x, vader_xz.y)
		vcastle.position = Vector3(vader_xz.x, vty - 4.0 - (vaabb.position.y if vaabb.size.length_squared() > 0.01 else 0.0), vader_xz.y)
		_apply_aniso_recursive(vcastle)
		surface_root.add_child(vcastle)
		CollisionBaker.attach_mesh_colliders(vcastle, 2, false, 3.0)
		var v_glow := OmniLight3D.new()
		v_glow.light_color = Color(1.0, 0.24, 0.06)
		v_glow.light_energy = 42.0
		v_glow.omni_range = 680.0
		v_glow.light_volumetric_fog_energy = 0.0
		v_glow.shadow_enabled = false
		v_glow.position = Vector3(vader_xz.x - 18.0, vty + 52.0, vader_xz.y + 42.0)
		surface_root.add_child(v_glow)

	# 6. Warm magma under-bounce lights (animated) + AAA Fly-Through Basalt Lava Arches + 3D Pyroclastic Ash Storm
	_mustafar_lava_lights.clear()
	_mustafar_eruption_cd = 2.6
	if ResourceLoader.exists("res://assets/env/mustafar_lava_arch_aaa.glb"):
		for ma_spec in [
			[Vector2(45.0, -290.0), 235.0, 16.0],
			[Vector2(-85.0, -1080.0), 270.0, -24.0],
			[Vector2(210.0, -1620.0), 250.0, 32.0],
		]:
			var mxz: Vector2 = ma_spec[0] as Vector2
			var mext: float = float(ma_spec[1])
			var march := ShipCatalog.instantiate_glb("res://assets/env/mustafar_lava_arch_aaa.glb", mext, float(ma_spec[2]), false)
			march.name = "MustafarLavaArchAAA"
			var m_aabb := ShipCatalog._calc_aabb(march)
			var m_gy: float = maxf(-136.0, _sample_mustafar_caldera_y(mxz.x, mxz.y))
			march.position = Vector3(mxz.x, m_gy - 4.5 - (m_aabb.position.y if m_aabb.size.length_squared() > 0.01 else 0.0), mxz.y)
			_apply_aniso_recursive(march)
			surface_root.add_child(march)
			CollisionBaker.attach_mesh_colliders(march, 2, false, 3.0)

	# 7. Mustafar 2.0 Live Volcanic Eruption Director (cauliflower ash columns, pyroclastic surges, lava bombs & ash lightning)
	var must_volc := MustafarVolcanoFX.new()
	must_volc.name = "MustafarVolcanoFX"
	surface_root.add_child(must_volc)
	must_volc.setup(vfx, Callable(self, "_sample_mustafar_caldera_y"))

	surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
		"MustafarPyroclasticAshVolume",
		Vector3(0.0, 18.0, -1100.0),
		Vector3(11000.0, 340.0, 11000.0),
		{
			"top_col": Color(0.46, 0.20, 0.10),
			"mid_col": Color(0.28, 0.11, 0.06),
			"shadow_col": Color(0.08, 0.04, 0.04),
			"sun_tint": Color(1.0, 0.44, 0.12),
			"haze_col": Color(0.44, 0.15, 0.05),
			"sun_dir": Vector3(-0.35, 0.22, -0.91),
			"opacity": 0.48,
			"coverage": 0.62,
			"density_mult": 0.0022,
			"storm_darkening": 0.24,
			"sandstorm_strength": 0.92,
			"near_fade_start": 100.0,
			"near_fade_end": 270.0,
			"hero_clear_pos": Vector3(mine_xz.x, -60.0, mine_xz.y),
			"hero_clear_radius": 260.0,
			"hero_clear_strength": 0.40,
			"spawn_clear_pos": Vector3(0.0, 120.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 32.0,
			"godray_strength": 0.30,
			"seed_offset": Vector2(88.0, -41.0),
		}
	))
	_ext_weather_gpu = CinemaFX.build_weather_particles("embers")
	surface_root.add_child(_ext_weather_gpu)

	for lb_i in range(3):
		var lb_pts := [
			Vector3(mine_xz.x + 85.0, -68.0, mine_xz.y + 60.0),
			Vector3(140.0, -78.0, -220.0),
			Vector3(-90.0, -72.0, -1380.0),
		]
		var lava_bounce := OmniLight3D.new()
		lava_bounce.light_color = Color(1.0, 0.42, 0.09)
		lava_bounce.light_energy = 42.0
		lava_bounce.omni_range = 780.0
		lava_bounce.light_volumetric_fog_energy = 0.0
		lava_bounce.shadow_enabled = false
		lava_bounce.position = lb_pts[lb_i]
		surface_root.add_child(lava_bounce)
		_mustafar_lava_lights.append({"light": lava_bounce, "base": 42.0, "phase": float(lb_i) * 2.1 + 0.5})

	surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[
			Vector3(-560.0, -90.0, -1180.0),
			Vector3(680.0, -95.0, -1620.0),
			Vector3(460.0, 20.0, -2380.0),
			Vector3(-180.0, -105.0, -1960.0),
		],
		[520.0, 580.0, 640.0, 600.0],
		[54.0, 62.0, 70.0, 60.0],
		Color(0.06, 0.04, 0.04),
		Color(1.0, 0.34, 0.05),
		Vector3(0.88, 0.0, 0.46),
		1919
	))
	var mustafar_dread_glb: String = "res://assets/env/dreadnaught_cruiser_aaa.glb"
	if ResourceLoader.exists(mustafar_dread_glb):
		var mdread: Node3D = ShipCatalog.instantiate_glb(mustafar_dread_glb, 580.0, 26.0)
		mdread.position = Vector3(-480.0, 390.0, -1080.0)
		_apply_distant_atmo_ship(mdread, Color(0.32, 0.12, 0.06), 0.48, 0.44, 0.70)
		CinemaFX._disable_shadow_recursive(mdread)
		surface_root.add_child(mdread)
		CollisionBaker.attach_mesh_colliders(mdread, 2, false, 3.0)
		if perch_ctrl != null:
			perch_ctrl.populate_cis_capital(mdread, mustafar_dread_glb, 580.0, "vulture", 440.0)
	_spawn_distant_skybox_fleet(surface_root, "MustafarCIS", [
		["res://assets/fotg/munificent.glb", 1180.0, Vector3(-1640.0, 780.0, -3280.0), Vector3(4.0, 28.0, -4.0)],
		["res://assets/fotg/lucrehulk.glb", 1680.0, Vector3(1580.0, 880.0, -3920.0), Vector3(3.0, -32.0, 4.0)],
	], Color(0.34, 0.12, 0.06), 0.58, 0.50, 0.62)
	vfx.spawn_explosion(Vector3(145.0, 85.0, -540.0), 4.8, Color(1.0, 0.48, 0.10))

func _build_vong_coruscant(root: Node3D, vfx: SpaceVFX) -> void:
	# Vong Worldship itself is now spawned as the live destructible boss SquadronCapital with WORLD SHIELD CORES!
	for ar in [
		["res://assets/og/vong_dreadnought.glb", 880.0, Vector3(-640.0, 130.0, -840.0), 18.0],
		["res://assets/og/vong_miid_roik.glb", 660.0, Vector3(640.0, 165.0, -900.0), -28.0],
		["res://assets/og/vong_matalok.glb", 460.0, Vector3(-240.0, -70.0, -1160.0), 12.0],
		["res://assets/og/vong_heavy_frigate.glb", 360.0, Vector3(320.0, -40.0, -640.0), -18.0],
		["res://assets/og/vong_station.glb", 520.0, Vector3(740.0, 340.0, -1520.0), 8.0],
		["res://assets/env/mc80_liberty_aaa.glb", 490.0, Vector3(-460.0, 110.0, -120.0), 156.0],
		["res://assets/fotg/nebulon-b.glb", 320.0, Vector3(-720.0, 210.0, -420.0), 144.0],
		["res://assets/env/cr90_aaa.glb", 190.0, Vector3(440.0, 140.0, -220.0), -152.0],
	]:
		if ResourceLoader.exists(str(ar[0])):
			var sn := ShipCatalog.instantiate_glb(str(ar[0]), float(ar[1]), float(ar[3]))
			var spos: Vector3 = ar[2] as Vector3
			sn.position = spos
			if spos.z <= -1520.0:
				_apply_distant_atmo_ship(sn, Color(0.28, 0.18, 0.16), 0.36, 0.34, 0.76)
			CinemaFX._disable_shadow_recursive(sn)
			root.add_child(sn)
			CollisionBaker.attach_mesh_colliders(sn, 2, false, 3.0)
	if ResourceLoader.exists("res://assets/env/coruscant_senate_dome_aaa.glb"):
		var vc_senate := ShipCatalog.instantiate_glb("res://assets/env/coruscant_senate_dome_aaa.glb", 1280.0, 18.0, false)
		vc_senate.name = "VongCoruscantSenateDome"
		vc_senate.position = Vector3(-160.0, -1680.0, -1920.0)
		_apply_distant_atmo_ship(vc_senate, Color(0.30, 0.16, 0.12), 0.62, 0.48, 0.54)
		CinemaFX._disable_shadow_recursive(vc_senate)
		root.add_child(vc_senate)
	_spawn_distant_skybox_fleet(root, "VongFleet", [
		["res://assets/og/vong_dreadnought.glb", 1420.0, Vector3(-2080.0, 560.0, -3450.0), Vector3(3.0, 24.0, -4.0)],
		["res://assets/og/vong_miid_roik.glb", 1240.0, Vector3(2120.0, 640.0, -3820.0), Vector3(-2.0, -32.0, 4.0)],
	], Color(0.28, 0.18, 0.16), 0.48, 0.44, 0.66)
	vfx.spawn_explosion(Vector3(-190.0, 145.0, -580.0), 5.6, Color(1.0, 0.42, 0.14))
	vfx.spawn_explosion(Vector3(280.0, 110.0, -720.0), 4.6, Color(1.0, 0.52, 0.18))

static func _sample_terrain_y(wx: float, wz: float, size_val: float, amp: float, base_y: float) -> float:
	var h: float = CinemaFX._fbm(wx * 0.0018, wz * 0.0018) * amp * 1.4 - amp * 0.55
	h += (CinemaFX._fbm(wx * 0.0075 + 4.1, wz * 0.0075 - 2.3) - 0.5) * amp * 0.42
	var edge: float = clampf((Vector2(wx, wz).length() - size_val * 0.25) / (size_val * 0.25), 0.0, 1.0)
	h += edge * edge * amp * 1.65
	return base_y + h

static func _bake_scene_to_array_mesh(root: Node3D) -> ArrayMesh:
	var out := ArrayMesh.new()
	var stack: Array = [[root, Transform3D.IDENTITY]]
	while not stack.is_empty():
		var item: Array = stack.pop_back()
		var cur: Node = item[0] as Node
		var parent_xf: Transform3D = item[1] as Transform3D
		var cur_xf: Transform3D = parent_xf
		if cur is Node3D and cur != root:
			cur_xf = parent_xf * (cur as Node3D).transform
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var nrm_b: Basis = cur_xf.basis.inverse().transposed()
				for s in range(mi.mesh.get_surface_count()):
					var arrs: Array = mi.mesh.surface_get_arrays(s)
					if arrs.size() <= Mesh.ARRAY_VERTEX:
						continue
					var verts: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
					if verts.is_empty():
						continue
					var xverts := PackedVector3Array()
					xverts.resize(verts.size())
					for vi in range(verts.size()):
						xverts[vi] = cur_xf * verts[vi]
					arrs[Mesh.ARRAY_VERTEX] = xverts
					if arrs.size() > Mesh.ARRAY_NORMAL and arrs[Mesh.ARRAY_NORMAL] is PackedVector3Array:
						var nrms: PackedVector3Array = arrs[Mesh.ARRAY_NORMAL] as PackedVector3Array
						if not nrms.is_empty():
							var xnrms := PackedVector3Array()
							xnrms.resize(nrms.size())
							for ni in range(nrms.size()):
								xnrms[ni] = (nrm_b * nrms[ni]).normalized()
							arrs[Mesh.ARRAY_NORMAL] = xnrms
					if arrs.size() > Mesh.ARRAY_TANGENT and arrs[Mesh.ARRAY_TANGENT] is PackedFloat32Array:
						var tans: PackedFloat32Array = arrs[Mesh.ARRAY_TANGENT] as PackedFloat32Array
						if tans.size() >= 4:
							var xtans := PackedFloat32Array()
							xtans.resize(tans.size())
							var ti: int = 0
							while ti + 3 < tans.size():
								var tv: Vector3 = (cur_xf.basis * Vector3(tans[ti], tans[ti + 1], tans[ti + 2])).normalized()
								xtans[ti] = tv.x
								xtans[ti + 1] = tv.y
								xtans[ti + 2] = tv.z
								xtans[ti + 3] = tans[ti + 3]
								ti += 4
							arrs[Mesh.ARRAY_TANGENT] = xtans
					var prim_type: Mesh.PrimitiveType = Mesh.PRIMITIVE_TRIANGLES
					if mi.mesh is ArrayMesh:
						prim_type = (mi.mesh as ArrayMesh).surface_get_primitive_type(s)
					var mat: Material = mi.get_active_material(s)
					if mat is StandardMaterial3D:
						(mat as StandardMaterial3D).texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
					var surf_idx: int = out.get_surface_count()
					out.add_surface_from_arrays(prim_type, arrs)
					if mat != null:
						out.surface_set_material(surf_idx, mat)
		for ch in cur.get_children():
			stack.append([ch, cur_xf])
	return out

static func _build_fallback_snow_pine_mesh() -> ArrayMesh:
	var out := ArrayMesh.new()
	var trunk_st := SurfaceTool.new()
	trunk_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var t_segs: int = 24
	for si in range(t_segs):
		var a0: float = float(si) * TAU / float(t_segs)
		var a1: float = float(si + 1) * TAU / float(t_segs)
		var b0 := Vector3(cos(a0) * 1.15, 0.0, sin(a0) * 1.15)
		var b1 := Vector3(cos(a1) * 1.15, 0.0, sin(a1) * 1.15)
		var t0 := Vector3(cos(a0) * 0.42, 19.0, sin(a0) * 0.42)
		var t1 := Vector3(cos(a1) * 0.42, 19.0, sin(a1) * 0.42)
		trunk_st.add_vertex(b0); trunk_st.add_vertex(b1); trunk_st.add_vertex(t1)
		trunk_st.add_vertex(b0); trunk_st.add_vertex(t1); trunk_st.add_vertex(t0)
	trunk_st.generate_normals()
	trunk_st.commit(out)
	var bark_mat := StandardMaterial3D.new()
	bark_mat.albedo_color = Color(0.16, 0.12, 0.10)
	bark_mat.roughness = 0.92
	out.surface_set_material(0, bark_mat)

	var pine_st := SurfaceTool.new()
	pine_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var snow_st := SurfaceTool.new()
	snow_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var tiers: Array = [
		[3.8, 10.6, 6.4, 0.0],
		[7.8, 14.4, 5.4, 0.26],
		[11.6, 17.8, 4.3, 0.52],
		[15.2, 20.6, 3.1, 0.78],
		[18.4, 22.8, 2.0, 1.04],
		[21.0, 24.6, 1.1, 1.30],
	]
	var f_segs: int = 24
	for td in tiers:
		var y_bot: float = float(td[0])
		var y_top: float = float(td[1])
		var rad: float = float(td[2])
		var rot_o: float = float(td[3])
		var apex := Vector3(0.0, y_top, 0.0)
		var snow_y: float = lerpf(y_bot, y_top, 0.34)
		var snow_r: float = rad * 0.80
		for si in range(f_segs):
			var a0: float = float(si) * TAU / float(f_segs) + rot_o
			var a1: float = float(si + 1) * TAU / float(f_segs) + rot_o
			var sc0: float = 0.84 + 0.22 * sin(float(si) * 2.5 + rot_o * 3.0) + 0.08 * cos(float(si) * 5.0)
			var sc1: float = 0.84 + 0.22 * sin(float(si + 1) * 2.5 + rot_o * 3.0) + 0.08 * cos(float(si + 1) * 5.0)
			var droop0: float = -0.55 * maxf(0.0, sc0 - 0.86)
			var droop1: float = -0.55 * maxf(0.0, sc1 - 0.86)
			var p0 := Vector3(cos(a0) * rad * sc0, y_bot + droop0, sin(a0) * rad * sc0)
			var p1 := Vector3(cos(a1) * rad * sc1, y_bot + droop1, sin(a1) * rad * sc1)
			pine_st.add_vertex(p0); pine_st.add_vertex(p1); pine_st.add_vertex(apex)
			var s0 := Vector3(cos(a0) * snow_r * sc0, snow_y + droop0 * 0.5, sin(a0) * snow_r * sc0)
			var s1 := Vector3(cos(a1) * snow_r * sc1, snow_y + droop1 * 0.5, sin(a1) * snow_r * sc1)
			snow_st.add_vertex(s0); snow_st.add_vertex(s1); snow_st.add_vertex(apex + Vector3(0.0, 0.24, 0.0))
	pine_st.generate_normals()
	pine_st.commit(out)
	var pine_mat := StandardMaterial3D.new()
	pine_mat.albedo_color = Color(0.26, 0.34, 0.32)
	pine_mat.roughness = 0.88
	pine_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	out.surface_set_material(1, pine_mat)

	snow_st.generate_normals()
	snow_st.commit(out)
	var snow_mat := StandardMaterial3D.new()
	snow_mat.albedo_color = Color(0.84, 0.90, 0.96)
	snow_mat.roughness = 0.56
	snow_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	out.surface_set_material(2, snow_mat)
	return out

static func _extract_pine_mesh_info(glb_path: String) -> Dictionary:
	if ResourceLoader.exists(glb_path):
		var packed := ResourceLoader.load(glb_path) as PackedScene
		if packed != null:
			var inst := packed.instantiate() as Node3D
			if inst != null:
				var baked: ArrayMesh = _bake_scene_to_array_mesh(inst)
				inst.free()
				if baked.get_surface_count() > 0:
					var bb: AABB = baked.get_aabb()
					return {
						"mesh": LOD_CELLS_SCR.with_lods(baked),
						"base_y": bb.position.y,
						"height": maxf(1.0, bb.size.y),
					}
	var fb: ArrayMesh = _build_fallback_snow_pine_mesh()
	var fb_bb: AABB = fb.get_aabb()
	return {
		"mesh": fb,
		"base_y": fb_bb.position.y,
		"height": maxf(1.0, fb_bb.size.y),
	}

func _build_starkiller_base(
	surface_root: Node3D,
	vfx: SpaceVFX,
	radar_contacts: Array,
	enemy_units: Array[Node3D],
	extra_subs: Array
) -> void:
	if _starkiller_director != null and is_instance_valid(_starkiller_director):
		_starkiller_director.queue_free()
	_starkiller_director = null
	_starkiller_beam = null
	_starkiller_beam_mat = null
	_starkiller_beam_core_mat = null
	_starkiller_crimson_lights.clear()
	_starkiller_vent_cores.clear()
	_starkiller_vents_alive = 0

	# 1. 20 km x 20 km Ilum / Starkiller Glacial Mountain Range & Carved Thermal Oscillator Trench DEM (v0.27.3 AAA)
	_realworld_terrain = null
	var rw_sk: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_sk.name = "StarkillerRealWorldTerrain"
	surface_root.add_child(rw_sk)
	rw_sk.call("setup", {
		"dem_path": "res://assets/terrain/dem/starkiller_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/starkiller_macro_albedo.jpg",
		"detail_alb_path": "res://assets/terrain/starkiller_snow.jpg",
		"detail_nrm_path": "res://assets/terrain/starkiller_snow_n.jpg",
		"detail_rgh_path": "res://assets/terrain/starkiller_snow_r.jpg",
		"cliff_alb_path": "res://assets/terrain/starkiller_cliff.jpg",
		"cliff_nrm_path": "res://assets/terrain/starkiller_cliff_n.jpg",
		"cliff_rgh_path": "res://assets/terrain/starkiller_cliff_r.jpg",
		"detail_mean_col": Color(0.8991, 0.9403, 0.9800),
		"cliff_mean_col": Color(0.2888, 0.3173, 0.3605),
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -600.0),
		"h_min": -150.0,
		"h_max": 480.0,
		"biome": "snow",
		"cast_shadow": true,
		"base_col": Color(0.86, 0.91, 0.97),
		"cliff_col": Color(0.26, 0.31, 0.39),
		"accent_col": Color(0.94, 0.97, 1.0),
		"ambient_col": Color(0.30, 0.38, 0.52),
		"haze_col": Color(0.34, 0.44, 0.58),
		"macro_strength": 0.78,
		"detail_strength": 0.88,
		"strata_strength": 0.62,
		"strata_freq": 0.075,
		"haze_start": 1100.0,
		"haze_end": 7200.0,
		"haze_strength": 0.48,
	})
	_realworld_terrain = rw_sk
	# Stratified arctic alpine storm cloud sky above Starkiller Base (cool steel-blue & white, zero pink tint!)
	surface_root.add_child(CinemaFX.build_sky_cumulus_layer({
		"top": Color(0.84, 0.90, 0.97),
		"mid": Color(0.46, 0.56, 0.70),
		"shadow": Color(0.16, 0.22, 0.34),
		"sun_tint": Color(0.96, 0.92, 0.86),
		"haze": Color(0.34, 0.44, 0.58),
		"sun_dir": Vector3(-0.34, 0.28, -0.90),
		"box_center": Vector3(0.0, 620.0, -680.0),
		"box_size": Vector3(11000.0, 620.0, 11000.0),
		"opacity": 0.76,
		"coverage": 0.58,
		"density_mult": 0.014,
		"storm_darkening": 0.28,
		"layered_sky_strength": 1.0,
	}, 211))

	# 1b. Distant First Order Finalizer Orbital Guard Silhouettes in the Ilum Alpine Sky
	_spawn_distant_skybox_fleet(surface_root, "StarkillerFO", [
		["res://assets/og/finalizer.glb", 1680.0, Vector3(-1860.0, 920.0, -3450.0), Vector3(5.0, 26.0, -4.0)],
		["res://assets/og/finalizer.glb", 1740.0, Vector3(1780.0, 1080.0, -4020.0), Vector3(4.0, -32.0, 4.0)],
	], Color(0.46, 0.58, 0.76), 0.52, 0.44, 0.68)

	# 2. AAA Multi-Tier Snow-Laden Alpine Spruce Forest Clusters (3-tree sculpted GLB, 1 MultiMesh draw call!)
	var pine_info: Dictionary = _extract_pine_mesh_info("res://assets/env/snow_pine.glb")
	var pine_mesh: Mesh = pine_info["mesh"] as Mesh
	var pine_base_y: float = float(pine_info["base_y"])
	var pine_h: float = float(pine_info["height"])

	var target_pines: int = 160 if CinemaFX.is_mobile_gfx() else 420
	var pine_xfs: Array[Transform3D] = []
	var rng := RandomNumberGenerator.new()
	rng.seed = 2015

	# 22 organic grove cluster centers flanking the snowy Ilum trench plateaus (clear of Rally, Hangar & Silos)
	var groves: Array[Dictionary] = [
		{"c": Vector2(-460.0, 495.0), "r": 145.0, "h": 38.0},
		{"c": Vector2(325.0, 190.0), "r": 135.0, "h": 37.0},
		{"c": Vector2(-395.0, -205.0), "r": 135.0, "h": 40.0},
		{"c": Vector2(335.0, -95.0), "r": 140.0, "h": 39.0},
		{"c": Vector2(-465.0, -340.0), "r": 165.0, "h": 41.0},
		{"c": Vector2(760.0, -25.0), "r": 160.0, "h": 40.0},
		{"c": Vector2(-625.0, -640.0), "r": 165.0, "h": 40.0},
		{"c": Vector2(630.0, -660.0), "r": 165.0, "h": 41.0},
		{"c": Vector2(-510.0, -1040.0), "r": 195.0, "h": 39.0},
		{"c": Vector2(525.0, -1060.0), "r": 195.0, "h": 40.0},
		{"c": Vector2(-815.0, -210.0), "r": 185.0, "h": 38.0},
		{"c": Vector2(645.0, 165.0), "r": 190.0, "h": 37.0},
		{"c": Vector2(-780.0, -340.0), "r": 215.0, "h": 39.0},
		{"c": Vector2(795.0, -260.0), "r": 215.0, "h": 40.0},
		{"c": Vector2(-960.0, -540.0), "r": 225.0, "h": 37.0},
		{"c": Vector2(970.0, -510.0), "r": 225.0, "h": 38.0},
		{"c": Vector2(-900.0, -960.0), "r": 215.0, "h": 36.0},
		{"c": Vector2(910.0, -980.0), "r": 215.0, "h": 37.0},
		{"c": Vector2(-615.0, 480.0), "r": 155.0, "h": 36.0},
		{"c": Vector2(395.0, 345.0), "r": 145.0, "h": 36.0},
		{"c": Vector2(-1040.0, -760.0), "r": 210.0, "h": 35.0},
		{"c": Vector2(1130.0, -140.0), "r": 210.0, "h": 35.0},
	]
	var grove_quota: int = int(float(target_pines) * 0.88)
	var attempts: int = 0
	while pine_xfs.size() < target_pines and attempts < target_pines * 18:
		attempts += 1
		var px: float = 0.0
		var pz: float = 0.0
		var target_h: float = 28.0
		var r_norm: float = 0.5
		if pine_xfs.size() < grove_quota:
			var g: Dictionary = groves[rng.randi() % groves.size()]
			var gc: Vector2 = g["c"] as Vector2
			var gr: float = float(g["r"])
			var gh: float = float(g["h"])
			r_norm = pow(rng.randf(), 0.72)
			var ang: float = rng.randf() * TAU
			px = gc.x + cos(ang) * gr * r_norm
			pz = gc.y + sin(ang) * gr * r_norm
			var core_h: float = lerpf(gh, 18.0, r_norm * r_norm)
			target_h = clampf(core_h * rng.randf_range(0.84, 1.14), 16.0, 44.0)
		else:
			var side: float = -1.0 if (pine_xfs.size() % 2 == 0) else 1.0
			px = side * rng.randf_range(235.0, 1340.0)
			pz = rng.randf_range(-1380.0, 560.0)
			if CinemaFX._fbm(px * 0.0038 + 1.4, pz * 0.0038 - 2.1) < 0.44:
				continue
			target_h = rng.randf_range(17.0, 34.0)

		# Strict landmark exclusion zones (Trench, Oscillator, Rally Platform, East Hangar, Cryo Silos, Collector Pit)
		if absf(px) <= 232.0:
			continue
		if absf(px) < 350.0 and pz < -380.0 and pz > -940.0:
			continue
		if px >= -730.0 and px <= -280.0 and pz >= -80.0 and pz <= 320.0:
			continue
		if Vector2(px - 545.0, pz + 180.0).length() < 195.0:
			continue
		if absf(px) >= 320.0 and absf(px) <= 500.0 and pz >= -720.0 and pz <= -560.0:
			continue
		if Vector2(px, pz + 1520.0).length() < 380.0:
			continue
		# Clear small buffers around Comms Spires, AT-M6 Walkers & AA Turbolaser Towers
		if Vector2(px - 560.0, pz + 480.0).length() < 46.0 or Vector2(px + 610.0, pz + 340.0).length() < 46.0:
			continue
		if Vector2(px - 430.0, pz - 145.0).length() < 34.0 or Vector2(px + 435.0, pz + 940.0).length() < 34.0:
			continue
		var ty: float = _sample_starkiller_y(px, pz)
		if ty < -105.0 or ty > 125.0:
			continue
		# Reject sheer vertical volcanic basalt cliff faces so snow pines never float sideways
		var dhx: float = (_sample_starkiller_y(px + 12.0, pz) - _sample_starkiller_y(px - 12.0, pz)) / 24.0
		var dhz: float = (_sample_starkiller_y(px, pz + 12.0) - _sample_starkiller_y(px, pz - 12.0)) / 24.0
		if dhx * dhx + dhz * dhz > 0.42:
			continue
		var sc: float = target_h / pine_h
		var lean_x: float = rng.randf_range(-0.06, 0.06)
		var lean_z: float = rng.randf_range(-0.06, 0.06)
		var b: Basis = Basis.from_euler(Vector3(lean_x, rng.randf() * TAU, lean_z))
		var w_var: float = rng.randf_range(0.88, 1.16)
		b = b.scaled(Vector3(sc * w_var, sc, sc * w_var))
		var py: float = ty - 1.6 - pine_base_y * sc
		pine_xfs.append(Transform3D(b, Vector3(px, py, pz)))

	if pine_xfs.size() > 0:
		var pine_mm := MultiMesh.new()
		pine_mm.transform_format = MultiMesh.TRANSFORM_3D
		pine_mm.mesh = pine_mesh
		pine_mm.instance_count = pine_xfs.size()
		for pi in range(pine_xfs.size()):
			pine_mm.set_instance_transform(pi, pine_xfs[pi])
		var pine_mmi := MultiMeshInstance3D.new()
		pine_mmi.name = "SnowPineForest"
		pine_mmi.multimesh = pine_mm
		pine_mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if CinemaFX.is_mobile_gfx() else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		surface_root.add_child(pine_mmi)
		LOD_CELLS_SCR.split(pine_mmi, CinemaFX.is_mobile_gfx())

	# 3. 3D Volumetric Trench Blowing Snow-Squall & Steam Layer
	surface_root.add_child(CinemaFX.build_volumetric_weather_volume(
		"StarkillerTrenchBlizzard",
		Vector3(0.0, -25.0, -680.0),
		Vector3(11000.0, 260.0, 11000.0),
		{
			"top_col": Color(0.84, 0.90, 0.98),
			"mid_col": Color(0.46, 0.56, 0.72),
			"shadow_col": Color(0.14, 0.20, 0.34),
			"sun_tint": Color(1.0, 0.62, 0.38),
			"haze_col": Color(0.36, 0.46, 0.60),
			"sun_dir": Vector3(-0.28, 0.24, -0.93),
			"opacity": 0.44,
			"coverage": 0.58,
			"density_mult": 0.0021,
			"storm_darkening": 0.14,
			"sandstorm_strength": 0.90,
			"near_fade_start": 95.0,
			"near_fade_end": 265.0,
			"hero_clear_pos": Vector3(0.0, -50.0, -640.0),
			"hero_clear_radius": 240.0,
			"hero_clear_strength": 0.45,
			"spawn_clear_pos": Vector3(0.0, 120.0, 420.0),
			"spawn_clear_radius": 220.0,
			"wind_speed": 42.0,
			"godray_strength": 0.30,
			"seed_offset": Vector2(31.0, -77.0),
		}
	))

	# 4. StarkillerDirector: All AAA Architectural Landmarks, Basalt Crags, Superweapon VFX & TIE/AA Swarm
	_starkiller_director = STARKILLER_DIRECTOR_SCR.new() as StarkillerDirector
	_starkiller_director.name = "StarkillerDirector"
	surface_root.add_child(_starkiller_director)
	_starkiller_director.setup(
		surface_root,
		Callable(self, "_sample_starkiller_y"),
		func(glb_path: String) -> Node3D: return _instantiate_exact_glb(glb_path),
		vfx,
		CinemaFX.is_mobile_gfx()
	)

	# 5. Three Destructible Crimson-Orange Thermal Oscillator Vent Cores Along the Trench
	var vent_specs: Array = [
		["OscillatorVentPort", "PORT OSCILLATOR VENT", Vector3(-152.0, -48.0, -610.0)],
		["OscillatorVentCenter", "CENTRAL OSCILLATOR CORE", Vector3(0.0, -34.0, -635.0)],
		["OscillatorVentStbd", "STARBOARD OSCILLATOR VENT", Vector3(152.0, -48.0, -610.0)],
	]
	for vs in vent_specs:
		var vc := ReactorCoreTarget.new()
		vc.name = str(vs[0])
		surface_root.add_child(vc)
		vc.position = vs[2] as Vector3
		vc.setup_core(str(vs[1]), "empire", 340.0, 28.0, Color(1.0, 0.24, 0.08), vfx, false, true, true)
		vc.core_destroyed.connect(func(c_name: String, wp: Vector3):
			_starkiller_vents_alive = maxi(0, _starkiller_vents_alive - 1)
			if _starkiller_vents_alive == 0:
				reactor_destroyed_notice.emit("THERMAL OSCILLATOR CRITICAL - STARKILLER DESTABILIZING!", Color(1.0, 0.34, 0.14))
				objective_ticket_delta.emit("empire", 85)
				if vfx != null:
					vfx.spawn_explosion(Vector3(0.0, -20.0, -640.0), 11.5, Color(1.0, 0.32, 0.10), true)
					vfx.spawn_explosion(Vector3(-120.0, 15.0, -630.0), 8.5, Color(1.0, 0.50, 0.14), true)
					vfx.spawn_explosion(Vector3(120.0, 15.0, -630.0), 8.5, Color(1.0, 0.44, 0.12), true)
			else:
				reactor_destroyed_notice.emit("%s DESTROYED (%d REMAINING)" % [c_name, _starkiller_vents_alive], Color(1.0, 0.44, 0.18))
				objective_ticket_delta.emit("empire", 22)
				if vfx != null:
					vfx.spawn_explosion(wp + Vector3(0.0, 14.0, 0.0), 7.4, Color(1.0, 0.38, 0.12), true)
		)
		_starkiller_vent_cores.append(vc)
		_starkiller_vents_alive += 1
		enemy_units.append(vc)
		extra_subs.append(vc)
		radar_contacts.append({"node": vc, "team": "capital"})

		var vl := OmniLight3D.new()
		vl.light_color = Color(1.0, 0.26, 0.08)
		vl.light_energy = 16.0
		vl.omni_range = 420.0
		vl.light_volumetric_fog_energy = 1.4
		vl.shadow_enabled = false
		vl.position = (vs[2] as Vector3) + Vector3(0.0, 26.0, 24.0)
		surface_root.add_child(vl)
		_starkiller_crimson_lights.append({"light": vl, "base": 16.0})

	# Focused Crimson Accent Lights Tight Around Thermal Oscillator Vents (Collector Pit lit by StarkillerVFX)
	for cl_spec in [
		[Vector3(0.0, 48.0, -760.0), 18.0, 420.0],
		[Vector3(-195.0, -64.0, -610.0), 22.0, 290.0],
		[Vector3(195.0, -64.0, -610.0), 22.0, 290.0],
	]:
		var pl := OmniLight3D.new()
		pl.light_color = Color(1.0, 0.24, 0.08)
		pl.light_energy = float(cl_spec[1])
		pl.omni_range = float(cl_spec[2])
		pl.light_volumetric_fog_energy = 1.1
		pl.shadow_enabled = false
		pl.position = cl_spec[0] as Vector3
		surface_root.add_child(pl)
		_starkiller_crimson_lights.append({"light": pl, "base": float(cl_spec[1])})

	if vfx != null:
		vfx.spawn_explosion(Vector3(120.0, 28.0, -540.0), 4.6, Color(1.0, 0.38, 0.12))
		vfx.spawn_explosion(Vector3(-135.0, 18.0, -590.0), 4.2, Color(1.0, 0.34, 0.10))
	# Initialize Starkiller Base in crisp TFA late-afternoon alpine daylight (baseline 0.14, zero pink tint!)
	set_starkiller_drain_fx(0.14)

func set_starkiller_drain_fx(drain_t: float) -> void:
	var t: float = clampf(drain_t, 0.0, 1.0)
	if _starkiller_director != null and is_instance_valid(_starkiller_director):
		_starkiller_director.set_drain_t(t)
	if _starkiller_beam_mat != null:
		_starkiller_beam_mat.set_shader_parameter("intensity", lerpf(4.6, 10.2, t))
		_starkiller_beam_mat.set_shader_parameter("beam_col", Color(1.0, 0.30, 0.08).lerp(Color(1.0, 0.08, 0.04), t))
		_starkiller_beam_mat.set_shader_parameter("core_col", Color(1.0, 0.90, 0.68).lerp(Color(1.0, 0.68, 0.38), t * 0.55))
		_starkiller_beam_mat.set_shader_parameter("pulse_speed", lerpf(6.0, 13.0, t))
	if _starkiller_beam_core_mat != null:
		_starkiller_beam_core_mat.set_shader_parameter("intensity", lerpf(6.4, 13.5, t))
		_starkiller_beam_core_mat.set_shader_parameter("pulse_speed", lerpf(8.0, 16.0, t))
	for ld in _starkiller_crimson_lights:
		var lgt: OmniLight3D = ld.get("light") as OmniLight3D
		if lgt != null and is_instance_valid(lgt):
			var base_e: float = float(ld.get("base", 20.0))
			lgt.light_energy = base_e * lerpf(1.0, 2.95, t)
			lgt.light_color = Color(1.0, 0.30, 0.10).lerp(Color(1.0, 0.10, 0.04), t)
	for vc in _starkiller_vent_cores:
		if vc != null and is_instance_valid(vc) and vc.alive:
			vc._base_core_em = lerpf(1.8, 4.8, t)
			vc._base_energy = lerpf(6.5, 20.0, t)

func _build_supremacy_dqar(root: Node3D, vfx: SpaceVFX) -> void:
	# The 2,900m Mega-class Supremacy itself is now spawned as the live destructible boss SquadronCapital!
	for ep in [
		Vector3(-1080.0, 230.0, -1120.0),
		Vector3(1080.0, 215.0, -1100.0),
		Vector3(-780.0, -35.0, -800.0),
		Vector3(780.0, 45.0, -820.0),
	]:
		if ResourceLoader.exists("res://assets/og/finalizer.glb"):
			var fn := ShipCatalog.instantiate_glb("res://assets/og/finalizer.glb", 820.0, -14.0 if ep.x > 0.0 else 14.0)
			fn.position = ep
			CinemaFX._disable_shadow_recursive(fn)
			root.add_child(fn)
			CollisionBaker.attach_mesh_colliders(fn, 2, false, 3.0)
	for res_esc in [
		["res://assets/fotg/nebulon-b.glb", 310.0, Vector3(-480.0, 95.0, -180.0), 156.0],
		["res://assets/env/cr90_aaa.glb", 185.0, Vector3(420.0, 145.0, -120.0), -148.0],
		["res://assets/fotg/gr75.glb", 130.0, Vector3(-220.0, 175.0, -40.0), 166.0],
	]:
		if ResourceLoader.exists(str(res_esc[0])):
			var re_n := ShipCatalog.instantiate_glb(str(res_esc[0]), float(res_esc[1]), float(res_esc[3]))
			re_n.position = res_esc[2] as Vector3
			CinemaFX._disable_shadow_recursive(re_n)
			root.add_child(re_n)
	_spawn_distant_skybox_fleet(root, "SupremacyFleet", [
		["res://assets/og/finalizer.glb", 1580.0, Vector3(-2240.0, 560.0, -3420.0), Vector3(3.0, 24.0, -4.0)],
		["res://assets/og/finalizer.glb", 1620.0, Vector3(2280.0, 520.0, -3680.0), Vector3(4.0, -28.0, 5.0)],
		["res://assets/og/finalizer.glb", 1320.0, Vector3(120.0, 820.0, -4250.0), Vector3(2.0, -14.0, -3.0)],
	], Color(0.16, 0.20, 0.28), 0.46, 0.44, 0.66)
	vfx.spawn_explosion(Vector3(-260.0, 145.0, -680.0), 5.2, Color(1.0, 0.56, 0.14))

func _build_exegol(surface_root: Node3D, vfx: SpaceVFX, radar_contacts: Array, enemy_units: Array[Node3D], extra_subs: Array) -> void:
	_exegol_surface_root = surface_root
	_exegol_citizens_arrived = false
	_exegol_xyston_bosses.clear()
	_exegol_nav_tower = null
	_realworld_terrain = null

	# 1. 20 km x 20 km Episode IX Exegol Cracked Obsidian Plain, Sith Chasm & Xyston Drydock Trenches DEM (v0.23.3)
	var rw_exe: Node3D = REALWORLD_TERRAIN_SCR.new() as Node3D
	rw_exe.name = "ExegolRealWorldTerrain"
	surface_root.add_child(rw_exe)
	rw_exe.call("setup", {
		"dem_path": "res://assets/terrain/dem/exegol_dem_h16.png",
		"macro_albedo_path": "res://assets/terrain/dem/exegol_macro_albedo.jpg",
		"detail_alb_path": "res://assets/terrain/exegol_obsidian.jpg",
		"detail_nrm_path": "res://assets/terrain/exegol_obsidian_n.jpg",
		"detail_rgh_path": "res://assets/terrain/exegol_obsidian_r.jpg",
		"cliff_alb_path": "res://assets/terrain/exegol_basalt.jpg",
		"cliff_nrm_path": "res://assets/terrain/exegol_basalt_n.jpg",
		"cliff_rgh_path": "res://assets/terrain/exegol_basalt_r.jpg",
		"detail_mean_col": Color(0.2063, 0.2246, 0.2623),
		"cliff_mean_col": Color(0.2258, 0.2436, 0.2793),
		"world_size": 20000.0,
		"center_xz": Vector2(0.0, -900.0),
		"h_min": -180.0,
		"h_max": 260.0,
		"biome": "obsidian",
		"cast_shadow": true,
		"base_col": Color(0.16, 0.19, 0.24),
		"cliff_col": Color(0.22, 0.25, 0.31),
		"accent_col": Color(0.42, 0.72, 1.0),
		"ambient_col": Color(0.18, 0.24, 0.36),
		"haze_col": Color(0.16, 0.23, 0.34),
		"macro_strength": 0.88,
		"detail_strength": 0.76,
		"strata_strength": 0.62,
		"strata_freq": 0.084,
		"haze_start": 1200.0,
		"haze_end": 7200.0,
		"haze_strength": 0.46,
	})
	_realworld_terrain = rw_exe

	# 2. Towering Dark Charcoal-Slate Sith Storm Maelstrom Canopy strictly overhead (clear combat sightlines!)
	var esun := Vector3(0.0, 0.42, -0.90).normalized()
	var vol_banks := CinemaFX.build_volumetric_cloud_banks({
		"top": Color(0.30, 0.38, 0.50),
		"mid": Color(0.13, 0.18, 0.26),
		"shadow": Color(0.032, 0.044, 0.072),
		"sun_tint": Color(0.68, 0.84, 1.0),
		"haze": Color(0.16, 0.23, 0.34),
		"sun_dir": esun,
		"box_center": Vector3(0.0, 960.0, -920.0),
		"box_size": Vector3(11000.0, 820.0, 11000.0),
		"storm_darkening": 0.56,
		"coverage": 0.66,
		"density_mult": 0.015,
		"base_deck_y": 620.0,
		"vortex_eye_strength": 1.0,
		"vortex_center": Vector3(0.0, 960.0, -980.0),
		"vortex_eye_radius": 1150.0,
		"tunnel_arch_strength": 0.0,
		"hero_clear_pos": Vector3(0.0, 160.0, -900.0),
		"hero_clear_radius": 1250.0,
	}, 6)
	surface_root.add_child(vol_banks)

	# 3. 4 Live Boss Xyston-class Star Destroyers (each armed with a destructible Ventral Axial Superlaser weakpoint!)
	#    PLUS 8 distant Xyston ISD-I hulls looming over the Exegol Citadel and Obsidian Plain.
	var xyston_extra: Dictionary = {
		"under_bounce_col": Color(0.42, 0.66, 0.98),
		"under_bounce_e": 0.52,
		"win_col": Color(1.0, 0.28, 0.18),
		"win_strength": 1.15,
	}
	var rng := RandomNumberGenerator.new()
	rng.seed = 3535
	for i in range(12):
		var col_i: int = i % 4
		var row_i: int = i / 4
		var xp: float = -940.0 + float(col_i) * 625.0 + rng.randf_range(-55.0, 55.0)
		var yp: float = 165.0 + float(row_i) * 165.0 + rng.randf_range(-28.0, 28.0)
		var zp: float = -820.0 - float(row_i) * 620.0 - rng.randf_range(0.0, 120.0)
		var glb: String = "res://assets/fotg/isd.glb"
		if not ResourceLoader.exists(glb):
			continue
		if row_i == 0:
			var xcap := SquadronCapital.new()
			xcap.position = Vector3(xp, yp, zp)
			surface_root.add_child(xcap)
			var x_subs: Array = [
				{"name": "AXIAL SUPERLASER", "part_glb": "res://assets/env/xyston_axial_cannon.glb", "tint": Color(0.45, 0.46, 0.52), "pos": Vector3(0.0, -0.068, 0.14), "part_ext": 0.14, "y_embed": 0.0, "hp": 240.0, "shield_gen": false, "critical_weakpoint": true},
			]
			xcap.setup("XYSTON-%d" % (col_i + 1), glb, "empire", 640.0, vfx, 0.0, x_subs)
			xcap.neutral_observer = SquadronState.explorer_mode
			_apply_distant_atmo_ship(xcap, Color(0.16, 0.23, 0.34), 0.14, 0.28, 0.96, xyston_extra)
			xcap.capital_destroyed.connect(func(cname: String, _f: String, _bp: bool):
				reactor_destroyed_notice.emit("%s AXIAL CORE DETONATED!" % cname, Color(1.0, 0.36, 0.22))
				objective_ticket_delta.emit("empire", 22)
			)
			_exegol_xyston_bosses.append(xcap)
			enemy_units.append(xcap)
			for xsub in xcap.get_alive_subsystems():
				enemy_units.append(xsub)
				extra_subs.append(xsub)
			radar_contacts.append({"node": xcap, "team": "capital"})
		else:
			var sd: Node3D = ShipCatalog.instantiate_glb(glb, 640.0, 0.0)
			sd.position = Vector3(xp, yp, zp)
			var h_str: float = 0.26 + float(row_i) * 0.12
			var d_sat: float = 0.36
			var b_mul: float = 0.92 - float(row_i) * 0.08
			_apply_distant_atmo_ship(sd, Color(0.16, 0.23, 0.34), h_str, d_sat, b_mul, xyston_extra)
			CinemaFX._disable_shadow_recursive(sd)
			surface_root.add_child(sd)
			var cannon: Node3D = _instantiate_exact_glb("res://assets/env/xyston_axial_cannon.glb")
			if cannon != null:
				cannon.name = "XystonAxialCannon"
				cannon.position = Vector3(0.0, -39.0, 86.0)
				cannon.scale = Vector3.ONE * 1.39
				_boost_xyston_cannon_glow(cannon)
				sd.add_child(cannon)
			CollisionBaker.attach_mesh_colliders(sd, 2, false, 3.0)

	# 4. Iconic AAA Floating Inverted-Pyramid Obsidian Sith Citadel Monolith hovering over the -146m chasm!
	if ResourceLoader.exists("res://assets/env/exegol_citadel.glb"):
		var cit_n := _instantiate_exact_glb("res://assets/env/exegol_citadel.glb")
		if cit_n != null:
			cit_n.name = "ExegolSithCitadel"
			cit_n.position = Vector3(0.0, -146.0, -900.0)
			cit_n.scale = Vector3.ONE * 0.92
			surface_root.add_child(cit_n)
			CollisionBaker.attach_mesh_colliders(cit_n, 2, false, 3.0)
			# Dramatic storm-silver lightning fill lights sculpting the monolith facets + eerie crimson chasm core
			for cl_p in [
				[Vector3(-210.0, 48.0, -640.0), Color(0.56, 0.78, 1.0), 115.0, 1150.0],
				[Vector3(210.0, 48.0, -640.0), Color(0.56, 0.78, 1.0), 115.0, 1150.0],
				[Vector3(0.0, -82.0, -900.0), Color(1.0, 0.20, 0.12), 68.0, 620.0],
			]:
				var clt := OmniLight3D.new()
				clt.light_color = cl_p[1] as Color
				clt.light_energy = float(cl_p[2])
				clt.omni_range = float(cl_p[3])
				clt.light_volumetric_fog_energy = 0.0
				clt.shadow_enabled = false
				clt.position = cl_p[0] as Vector3
				surface_root.add_child(clt)

	# 4b. Resurgent-Class Flagship Steadfast Command Hull crowned by AAA Blender 5.3 Navigation Signal Spire (ZERO floating atom rings!)
	if ResourceLoader.exists("res://assets/og/finalizer.glb"):
		var steadfast := ShipCatalog.instantiate_glb("res://assets/og/finalizer.glb", 880.0, 0.0)
		steadfast.name = "ResurgentSteadfast"
		steadfast.position = Vector3(0.0, 118.0, -1120.0)
		_apply_distant_atmo_ship(steadfast, Color(0.16, 0.23, 0.34), 0.16, 0.28, 0.94, xyston_extra)
		CinemaFX._disable_shadow_recursive(steadfast)
		surface_root.add_child(steadfast)
		CollisionBaker.attach_mesh_colliders(steadfast, 2, false, 3.0)

	_exegol_nav_tower = ReactorCoreTarget.new()
	_exegol_nav_tower.name = "SteadfastNavTower"
	_exegol_nav_tower.position = Vector3(0.0, 198.0, -1120.0)
	surface_root.add_child(_exegol_nav_tower)
	_exegol_nav_tower.setup_core("STEADFAST NAV TOWER", "empire", 360.0, 38.0, Color(0.32, 0.82, 1.0), vfx, false, true, true, "res://assets/env/steadfast_nav_spire_aaa.glb", 118.0, -18.0)

	# 4c. Low-Altitude Lightning-Reactive 3D Volumetric Sith Storm Squall + Storm Rain + Drydock Smoke Plumes
	var ex_squall := CinemaFX.build_volumetric_weather_volume(
		"ExegolLowStormSquall",
		Vector3(0.0, 115.0, -960.0),
		Vector3(11500.0, 440.0, 11500.0),
		{
			"top_col": Color(0.24, 0.34, 0.50),
			"mid_col": Color(0.12, 0.18, 0.28),
			"shadow_col": Color(0.04, 0.06, 0.11),
			"sun_tint": Color(0.54, 0.78, 1.0),
			"haze_col": Color(0.15, 0.22, 0.34),
			"sun_dir": Vector3(0.0, 0.48, -0.88),
			"opacity": 0.46,
			"coverage": 0.58,
			"density_mult": 0.0020,
			"storm_darkening": 0.42,
			"sandstorm_strength": 0.82,
			"near_fade_start": 105.0,
			"near_fade_end": 285.0,
			"hero_clear_pos": Vector3(0.0, 180.0, -1120.0),
			"hero_clear_radius": 280.0,
			"hero_clear_strength": 0.42,
			"spawn_clear_pos": Vector3(0.0, 125.0, 420.0),
			"spawn_clear_radius": 240.0,
			"wind_speed": 38.0,
			"godray_strength": 0.28,
			"seed_offset": Vector2(55.0, -91.0),
		}
	)
	surface_root.add_child(ex_squall)
	_exegol_squall_mat = ex_squall.get_meta("weather_mat", null) as ShaderMaterial
	_ext_weather_gpu = CinemaFX.build_weather_particles("rain")
	surface_root.add_child(_ext_weather_gpu)
	surface_root.add_child(CinemaFX.build_volumetric_billow_plumes(
		[Vector3(-420.0, -130.0, -940.0), Vector3(440.0, -130.0, -1020.0), Vector3(0.0, -140.0, -1380.0)],
		[380.0, 410.0, 460.0],
		[48.0, 52.0, 58.0],
		Color(0.06, 0.08, 0.12),
		Color(0.32, 0.62, 1.0),
		Vector3(0.6, 0.0, 0.7),
		2019
	))
	_exegol_nav_tower.core_destroyed.connect(func(_n: String, wp: Vector3):
		reactor_destroyed_notice.emit("NAVIGATION TOWER DESTROYED - SITH FLEET TRAPPED IN ATMOSPHERE!", Color(0.36, 0.92, 1.0))
		objective_ticket_delta.emit("empire", 35)
		if vfx != null:
			vfx.spawn_explosion(wp, 8.8, Color(0.36, 0.78, 1.0), true)
	)
	enemy_units.append(_exegol_nav_tower)
	extra_subs.append(_exegol_nav_tower)
	radar_contacts.append({"node": _exegol_nav_tower, "team": "capital"})

	# 3-tier fractal hairline Sith lightning anchored from upper storm deck (+1450m) into cloud sea (-240m)
	_exegol_bolts.clear()
	var bsh := Shader.new()
	bsh.code = CinemaFX.with_thin_lines(FORCE_BOLT_SHADER)
	_exegol_core_mat = ShaderMaterial.new()
	_exegol_core_mat.shader = bsh
	_exegol_core_mat.set_shader_parameter("core_col", Color(1.0, 0.99, 1.0))
	_exegol_core_mat.set_shader_parameter("bolt_col", Color(0.35, 0.65, 1.0))
	_exegol_core_mat.set_shader_parameter("violet_col", Color(0.56, 0.34, 1.0))
	_exegol_core_mat.set_shader_parameter("is_core", 1.0)
	_exegol_core_mat.set_shader_parameter("intensity", 7.8)
	_exegol_glow_mat = ShaderMaterial.new()
	_exegol_glow_mat.shader = bsh
	_exegol_glow_mat.set_shader_parameter("core_col", Color(0.86, 0.95, 1.0))
	_exegol_glow_mat.set_shader_parameter("bolt_col", Color(0.35, 0.65, 1.0))
	_exegol_glow_mat.set_shader_parameter("violet_col", Color(0.52, 0.30, 1.0))
	_exegol_glow_mat.set_shader_parameter("is_core", 0.0)
	_exegol_glow_mat.set_shader_parameter("min_half_px", 5.0)
	_exegol_glow_mat.set_shader_parameter("intensity", 3.2)

	# Span y = +1450m down to y = -240m -> height = 1690m, center y = +605m (zero mid-air cutoffs!)
	var bolt_positions: Array[Vector3] = [
		Vector3(-680.0, 605.0, -1120.0),
		Vector3(-240.0, 605.0, -1380.0),
		Vector3(180.0, 605.0, -1060.0),
		Vector3(560.0, 605.0, -1340.0),
		Vector3(-420.0, 605.0, -1580.0),
		Vector3(410.0, 605.0, -1620.0),
	]
	for bi in range(bolt_positions.size()):
		var bolt: Node3D = _build_jagged_force_bolt(900 + bi * 37, 1690.0, _exegol_core_mat, _exegol_glow_mat)
		bolt.name = "ExegolLightningBolt_%d" % bi
		bolt.position = bolt_positions[bi]
		bolt.visible = (bi == 0 or bi == 2)
		surface_root.add_child(bolt)
		_exegol_bolts.append(bolt)

	_exegol_active_idx = 0
	_exegol_flash_e = 0.85
	_exegol_flash_dir = Vector3(bolt_positions[0].x, 920.0, bolt_positions[0].z).normalized()
	_push_storm_flash(_exegol_flash_e, _exegol_flash_dir, Color(0.42, 0.68, 1.0))

	_exegol_light = OmniLight3D.new()
	_exegol_light.light_color = Color(0.38, 0.76, 1.0)
	_exegol_light.light_energy = 10.0
	_exegol_light.omni_range = 2400.0
	_exegol_light.light_volumetric_fog_energy = 0.0
	_exegol_light.position = Vector3(0.0, 520.0, -1100.0)
	surface_root.add_child(_exegol_light)
	vfx.spawn_explosion(Vector3(-180.0, 145.0, -520.0), 4.8, Color(1.0, 0.56, 0.14))

func update_effects(delta: float, vfx: SpaceVFX, lens_fx: CockpitLensFX, player: Node3D = null) -> void:
	var dt := minf(delta, 0.05)
	_anim_t += dt
	if _lucrehulk_notice_cd > 0.0:
		_lucrehulk_notice_cd -= dt
	# Animate patrolling 4-legged Vulture Droids inside the Episode I curved hangar bay!
	for vd in _standing_vultures:
		var root_vd: Node3D = vd.get("root")
		var anim: VultureAnimator = vd.get("anim")
		var ph: float = float(vd.get("phase", 0.0))
		if anim != null and anim.is_valid():
			anim.apply_pose(1.0, _anim_t + ph, 2.4)
		if is_instance_valid(root_vd):
			var bpos: Vector3 = vd.get("base_pos", root_vd.position)
			var yr: float = float(vd.get("yaw_rad", 0.0))
			var stride := sin((_anim_t + ph) * 0.55) * 14.0
			root_vd.position = bpos + Vector3(sin(yr), 0.0, cos(yr)) * stride
	if _lucrehulk_shield_flash > 0.0 and _lucrehulk_hull_shield_mat != null:
		_lucrehulk_shield_flash = maxf(0.0, _lucrehulk_shield_flash - dt / 0.45)
		_lucrehulk_hull_shield_mat.set_shader_parameter("hit_flash", _lucrehulk_shield_flash)
	# Enforce hexagonal hangar shield forcefields while dorsal Shield Generators remain intact
	if _lucrehulk_root != null and is_instance_valid(_lucrehulk_root) and _lucrehulk_shields_alive > 0 and player != null and is_instance_valid(player):
		var lp := _lucrehulk_root.global_transform.affine_inverse() * player.global_position
		var dist_xz := Vector2(lp.x, lp.z).length()
		var in_front_channel: bool = (absf(lp.x) < 172.0 and lp.z > 150.0)
		var in_hangar_zone: bool = (absf(lp.y + 21.6) < 36.0) and (dist_xz > 410.0 and dist_xz < 538.0 and lp.z > -420.0) and not in_front_channel
		if in_hangar_zone:
			var push_dir := Vector3(-signf(lp.x) * 0.92, 0.0, 0.38).normalized() if (lp.z > 240.0 and absf(lp.x) >= 172.0) else Vector3(lp.x, 0.0, maxf(180.0, lp.z)).normalized()
			var push_world := (_lucrehulk_root.global_transform.basis * push_dir).normalized()
			player.global_position += push_world * (90.0 * dt + 28.0)
			if _lucrehulk_notice_cd <= 0.0:
				_lucrehulk_notice_cd = 1.6
				_lucrehulk_shield_flash = 1.0
				if _lucrehulk_hull_shield_mat != null:
					_lucrehulk_hull_shield_mat.set_shader_parameter("hit_flash", 1.0)
					_lucrehulk_hull_shield_mat.set_shader_parameter("hit_pos_world", player.global_position)
					_lucrehulk_hull_shield_mat.set_shader_parameter("has_hit_pos", 1.0)
				reactor_destroyed_notice.emit("HANGAR SHIELDS ACTIVE - DESTROY SHIELD GENERATORS FIRST!", Color(0.24, 0.88, 1.0))
				FlightAudio.play_sfx("shield_hit", -6.0)
				if vfx != null:
					vfx.spawn_explosion(player.global_position + push_world * -10.0, 2.2, Color(0.24, 0.88, 1.0))
	# Cascading Episode I chain-reaction fireballs after Main Reactor Core detonation!
	if _lucrehulk_chain_t >= 0.0 and _lucrehulk_root != null and is_instance_valid(_lucrehulk_root) and vfx != null:
		_lucrehulk_chain_t += dt
		if _lucrehulk_chain_t < 9.0 and fmod(_lucrehulk_chain_t, 0.36) < dt:
			var prog := clampf(_lucrehulk_chain_t / 6.5, 0.0, 1.0)
			var ang_deg := lerpf(168.0, 60.0, prog)
			var ar := deg_to_rad(ang_deg)
			for s_i in [-1.0, 1.0]:
				var loc_e := Vector3(sin(ar) * 475.0 * float(s_i), randf_range(-38.0, -4.0), cos(ar) * 475.0)
				vfx.spawn_explosion(_lucrehulk_root.global_transform * loc_e, 7.2, Color(1.0, 0.54, 0.14), true)
	if not _fondor_core_arcs.is_empty():
		for fa_any in _fondor_core_arcs:
			var fa: Dictionary = fa_any as Dictionary
			var fn: Node3D = fa.get("node") as Node3D
			if fn != null and is_instance_valid(fn):
				var fph: float = float(fa.get("phase", 0.0))
				var ffq: float = float(fa.get("freq", 14.0))
				var flk: float = sin(_anim_t * ffq + fph) * 0.5 + sin(_anim_t * 3.2 + fph * 2.3) * 0.5
				fn.visible = (flk > -0.18)
				fn.rotation_degrees.y = fmod(_anim_t * 210.0 + fph * 95.0, 360.0)
	if not _welding_arcs.is_empty():
		for wa_any in _welding_arcs:
			var wa: Dictionary = wa_any as Dictionary
			var ph: float = float(wa.get("phase", 0.0))
			var fq: float = float(wa.get("freq", 18.0))
			var burst: float = maxf(0.0, sin(_anim_t * 2.4 + ph))
			var crackle: float = pow(0.5 + 0.5 * sin(_anim_t * fq + ph * 2.1), 3.0)
			var arc_k: float = clampf(0.18 + burst * crackle * 1.45, 0.08, 1.65)
			var wmat: ShaderMaterial = wa.get("mat") as ShaderMaterial
			if wmat != null:
				wmat.set_shader_parameter("intensity", arc_k)
			var sp_n: Node3D = wa.get("sparks") as Node3D
			if sp_n != null and is_instance_valid(sp_n):
				sp_n.visible = (arc_k > 0.36)
				sp_n.rotation_degrees.z = fmod(_anim_t * 140.0 + ph * 57.0, 360.0)
			var wl_a: OmniLight3D = wa.get("light") as OmniLight3D
			if wl_a != null and is_instance_valid(wl_a):
				wl_a.light_energy = 2.5 + arc_k * 12.5
	elif not _welding_lights.is_empty():
		for i in range(_welding_lights.size()):
			var wl := _welding_lights[i]
			if is_instance_valid(wl):
				var flick := 0.5 + 0.5 * sin(_anim_t * (18.0 + float(i) * 7.3))
				wl.light_energy = 3.0 + pow(flick, 3.0) * 14.0
	if _ext_weather_gpu != null and is_instance_valid(_ext_weather_gpu) and player != null and is_instance_valid(player):
		_ext_weather_gpu.global_position = player.global_position + Vector3(0.0, 22.0, 0.0)
	if _tid == "mustafar" and vfx != null:
		for lbd in _mustafar_lava_lights:
			var ml: OmniLight3D = lbd.get("light") as OmniLight3D
			if ml != null and is_instance_valid(ml):
				var mph: float = float(lbd.get("phase", 0.0))
				ml.light_energy = float(lbd.get("base", 42.0)) * (0.82 + 0.22 * sin(_anim_t * 6.4 + mph) + 0.10 * sin(_anim_t * 14.2 - mph))
		_mustafar_eruption_cd -= dt
		if _mustafar_eruption_cd <= 0.0:
			_mustafar_eruption_cd = randf_range(2.2, 4.4)
			var gx := randf_range(-420.0, 420.0)
			var gz := randf_range(-1480.0, -240.0)
			vfx.spawn_explosion(Vector3(gx, -124.0, gz), randf_range(3.2, 5.2), Color(1.0, 0.44, 0.08), false)
			var aa_o := Vector3(-180.0 + randf_range(-80.0, 80.0), -62.0, -680.0 + randf_range(-80.0, 80.0))
			var aa_d := Vector3(randf_range(-0.45, 0.45), randf_range(0.55, 0.92), randf_range(-0.35, 0.55)).normalized()
			vfx.fire_bolt(aa_o, aa_d, 420.0, Color(1.0, 0.24, 0.12), 2.8, 2.0, "empire", 0.0, false)
	if _tid == "starkiller_base":
		if _starkiller_director != null and is_instance_valid(_starkiller_director):
			_starkiller_director.update_director(dt)
	if (_tid == "supremacy_dqar" or _tid == "vong_coruscant" or _tid == "fondor" or _tid == "lucrehulk_dock") and vfx != null:
		_fleet_fire_cd -= dt
		if _fleet_fire_cd <= 0.0:
			_fleet_fire_cd = randf_range(0.28, 0.62)
			var from_e: bool = (randi() % 2 == 0)
			var fo := Vector3(randf_range(-620.0, 620.0), randf_range(20.0, 260.0), randf_range(-1320.0, -280.0))
			var fd := Vector3(randf_range(-0.85, 0.85), randf_range(-0.18, 0.28), 0.72 if from_e else -0.72).normalized()
			var fcol := Color(1.0, 0.44, 0.10) if (_tid == "vong_coruscant" and from_e) else (Color(0.22, 1.0, 0.34) if from_e else Color(0.26, 0.78, 1.0))
			if _tid == "lucrehulk_dock" and from_e:
				fcol = Color(1.0, 0.20, 0.14)
			vfx.fire_bolt(fo, fd, 480.0, fcol, 3.2, 2.2, "empire" if from_e else "alliance", 0.0, false)
	if _tid == "star_forge" and _star_forge_stabilizers_alive > 0 and vfx != null:
		_star_forge_sith_cd -= dt
		if _star_forge_sith_cd <= 0.0:
			_star_forge_sith_cd = 12.0
			vfx.spawn_explosion(Vector3(randf_range(-260.0, 260.0), 220.0, -960.0), 4.0, Color(1.0, 0.48, 0.14), false)
	if _tid == "exegol" and not _exegol_citizens_arrived and _anim_t >= 18.0 and _exegol_surface_root != null and is_instance_valid(_exegol_surface_root):
		_exegol_citizens_arrived = true
		reactor_destroyed_notice.emit("IT'S NOT A NAVY - IT'S JUST PEOPLE! CITIZENS' FLEET ARRIVING!", Color(0.42, 0.92, 1.0))
		var cit_ships: Array = [
			["res://assets/env/mc75_profundity_aaa.glb", 540.0, Vector3(-560.0, 250.0, 320.0), 172.0],
			["res://assets/env/mc80_homeone_aaa.glb", 580.0, Vector3(460.0, 285.0, 280.0), -168.0],
			["res://assets/env/mc95_cruiser_aaa.glb", 520.0, Vector3(-80.0, 315.0, 420.0), 179.0],
			["res://assets/env/nebulon_c_frigate_aaa.glb", 290.0, Vector3(-260.0, 195.0, 380.0), 176.0],
			["res://assets/env/cr90_aaa.glb", 165.0, Vector3(220.0, 210.0, 360.0), -174.0],
			["res://assets/fotg/gr75.glb", 120.0, Vector3(680.0, 225.0, 240.0), -162.0],
		]
		for cs in cit_ships:
			var cp: Vector3 = cs[2] as Vector3
			if ResourceLoader.exists(str(cs[0])):
				var cn := ShipCatalog.instantiate_glb(str(cs[0]), float(cs[1]), float(cs[3]), false)
				cn.position = cp
				CinemaFX._disable_shadow_recursive(cn)
				_exegol_surface_root.add_child(cn)
			if vfx != null:
				vfx.spawn_explosion(cp, 4.4, Color(0.42, 0.88, 1.0), false)
				vfx.fire_bolt(cp + Vector3(0.0, 0.0, -40.0), Vector3(0.0, -0.06, -1.0).normalized(), 520.0, Color(0.28, 0.82, 1.0), 3.4, 2.2, "alliance", 0.0, false)
	if _tid == "geonosis_rings" and vfx != null:
		_seismic_cd -= dt
		if _seismic_cd <= 0.0:
			_seismic_cd = randf_range(6.0, 10.5)
			var base_p := (player.global_position + Vector3(randf_range(-170.0, 170.0), randf_range(-35.0, 75.0), randf_range(-280.0, -120.0))) if (player != null and is_instance_valid(player)) else Vector3(randf_range(-240.0, 240.0), randf_range(40.0, 190.0), randf_range(-420.0, -140.0))
			vfx.spawn_seismic_charge(base_p, Vector3(randf_range(-12.0, 12.0), -6.0, 16.0), "empire", false, false)
	if _tid == "exegol" and not _exegol_bolts.is_empty():
		_lightning_cd -= dt
		if _lightning_cd <= 0.0:
			_lightning_cd = randf_range(0.8, 2.6)
			_exegol_strokes = randi_range(2, 4)
			_exegol_stroke_cd = 0.0
			_exegol_active_idx = randi() % _exegol_bolts.size()
			var sec_idx: int = (_exegol_active_idx + 2) % _exegol_bolts.size()
			var dual_bolt: bool = (randf() < 0.38)
			for i in range(_exegol_bolts.size()):
				_exegol_bolts[i].visible = (i == _exegol_active_idx) or (dual_bolt and i == sec_idx)
			var act_b: Node3D = _exegol_bolts[_exegol_active_idx]
			_exegol_flash_dir = Vector3(act_b.position.x, 920.0, act_b.position.z).normalized()
			if _exegol_light != null:
				_exegol_light.position = Vector3(act_b.position.x * 0.6, 560.0, act_b.position.z * 0.85)
			if lens_fx != null:
				lens_fx.trigger_flare(Color(0.42, 0.80, 1.0), 0.34, Vector2(randf_range(0.25, 0.75), 0.24), 0.28)
		# A strike lights up two to four times within half a second. Then the channel is gone until the next one.
		_exegol_stroke_cd -= dt
		if _exegol_strokes > 0 and _exegol_stroke_cd <= 0.0:
			_exegol_strokes -= 1
			_exegol_stroke_cd = randf_range(0.07, 0.17)
			_exegol_flash_e = randf_range(0.70, 1.25)
			if _exegol_light != null:
				_exegol_light.light_energy = 14.4 * _exegol_flash_e
		else:
			_exegol_flash_e = lerpf(_exegol_flash_e, 0.0, 1.0 - exp(-6.8 * dt))
			if _exegol_light != null:
				_exegol_light.light_energy = lerpf(_exegol_light.light_energy, 1.6, 1.0 - exp(-6.0 * dt))
		var bolt_vis_k: float = _exegol_flash_e * 1.2
		if _exegol_core_mat != null:
			_exegol_core_mat.set_shader_parameter("intensity", 7.8 * bolt_vis_k)
		if _exegol_glow_mat != null:
			_exegol_glow_mat.set_shader_parameter("intensity", 3.2 * bolt_vis_k)
		_push_storm_flash(_exegol_flash_e, _exegol_flash_dir, Color(0.42, 0.68, 1.0))
