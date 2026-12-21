class_name RealWorldTerrain
extends Node3D

# Reusable Tailfin-inspired 20 km x 20 km Real-World DEM + AI-Upscaled Macro-Satellite
# 4-Level Power-of-2 Concentric GPU Clipmap Mega-Terrain for Omega Squadrons.
# Compatible with Desktop Forward+ Vulkan and Android Forward Mobile Vulkan.
# Strictly 7-bit ASCII.

const RING_COUNT: int = 4

# Desktop clipmap: 4 power-of-2 concentric stitched rings (28m, 56m, 112m, 224m), ~65k tris total, 25.1 km span.
const DESKTOP_CELL_0: float = 28.0
const DESKTOP_HALF_CELLS: Array[int] = [48, 48, 48, 56]
const DESKTOP_HOLE_HALF: Array[int] = [0, 24, 24, 24]

# Mobile clipmap: 4 power-of-2 concentric stitched rings (44m, 88m, 176m, 352m), ~23k tris total, 23.9 km span.
const MOBILE_CELL_0: float = 44.0
const MOBILE_HALF_CELLS: Array[int] = [28, 28, 28, 34]
const MOBILE_HOLE_HALF: Array[int] = [0, 14, 14, 14]

const REALWORLD_TERRAIN_SHADER := """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Packed 16-bit half-float DEM data: R=height_01, G=cavity_ao, B=nx*0.5+0.5, A=nz*0.5+0.5
uniform sampler2D dem_data_tex : filter_linear, repeat_disable;
uniform sampler2D macro_albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;

uniform sampler2D detail_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform sampler2D cliff_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D cliff_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D cliff_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform vec2 dem_origin = vec2(-10000.0, -10600.0);
uniform float world_size = 20000.0;
uniform vec2 dem_tex_size = vec2(512.0, 512.0);
uniform float h_min = -190.0;
uniform float h_max = 40.0;

// 0=desert, 1=canyon, 2=snow, 3=volcanic, 4=tropical, 5=obsidian, 6=umbara
uniform int biome_id = 0;
uniform float has_macro_albedo = 0.0;
uniform float has_detail_tex = 0.0;
uniform float has_cliff_tex = 0.0;
uniform float mobile_mode = 0.0;

uniform vec3 base_col : source_color = vec3(0.78, 0.62, 0.40);
uniform vec3 cliff_col : source_color = vec3(0.50, 0.36, 0.24);
uniform vec3 accent_col : source_color = vec3(0.92, 0.78, 0.54);
uniform vec3 ambient_col : source_color = vec3(0.32, 0.36, 0.44);
uniform vec3 haze_col : source_color = vec3(0.86, 0.72, 0.54);
uniform vec3 macro_tint : source_color = vec3(1.0, 1.0, 1.0);

uniform float macro_strength = 0.86;
uniform float detail_uv_scale = 0.014;
uniform float detail_strength = 0.58;
uniform float strata_strength = 0.12;
uniform float strata_freq = 0.11;
uniform float haze_start = 1400.0;
uniform float haze_end = 10500.0;
uniform float haze_strength = 0.78;
uniform float waterline_y = -9999.0;

varying vec3 v_world;
varying vec2 v_dem_u01;
varying float v_edge_out;

vec2 to_dem_tex_uv(vec2 u01) {
	vec2 c = clamp(u01, vec2(0.0), vec2(1.0));
	return (c * (dem_tex_size - vec2(1.0)) + vec2(0.5)) / dem_tex_size;
}

float rw_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float rw_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(rw_h21(i), rw_h21(i + vec2(1.0, 0.0)), f.x),
		mix(rw_h21(i + vec2(0.0, 1.0)), rw_h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

vec3 sample_anti_tile(sampler2D tex, vec2 wp, float sc_uv, float mac, float is_mob) {
	vec2 uv1 = wp * sc_uv;
	vec3 s1 = texture(tex, uv1).rgb;
	if (is_mob > 0.5) {
		return s1;
	}
	mat2 rot_at = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 uv2 = (rot_at * wp) * (sc_uv * 0.37) + vec2(0.31, 0.47);
	vec3 s2 = texture(tex, uv2).rgb;
	float w = clamp(0.42 + (mac - 0.5) * 0.28, 0.26, 0.62);
	return mix(s1, s2, w);
}

vec3 sample_cliff_projected(sampler2D tex, vec3 wpos, vec3 wn, float sc_uv, float is_mob) {
	vec2 uv_x = vec2(wpos.z, wpos.y * 1.28) * sc_uv;
	vec2 uv_z = vec2(wpos.x, wpos.y * 1.28) * sc_uv;
	if (is_mob > 0.5) {
		vec2 uv_wall = vec2((wpos.x + wpos.z) * 0.7071, wpos.y * 1.28) * sc_uv;
		return texture(tex, uv_wall).rgb;
	}
	float ax = wn.x * wn.x;
	float az = wn.z * wn.z;
	float wx = ax / max(0.0001, ax + az);
	return mix(texture(tex, uv_z).rgb, texture(tex, uv_x).rgb, wx);
}

void vertex() {
	vec3 wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 u01 = (wpos.xz - dem_origin) / max(1.0, world_size);
	vec2 dem_uv = to_dem_tex_uv(u01);
	vec4 dem_s = textureLod(dem_data_tex, dem_uv, 0.0);
	float world_y = mix(h_min, h_max, dem_s.r);
	float skirt_drop = COLOR.r * 220.0;
	float target_y = world_y - skirt_drop;
	VERTEX.y = target_y - MODEL_MATRIX[3].y;

	vec2 n_xz = dem_s.ba * 2.0 - 1.0;
	float n_y = sqrt(max(0.0025, 1.0 - dot(n_xz, n_xz)));
	NORMAL = normalize(vec3(n_xz.x, n_y, n_xz.y));

	v_world = vec3(wpos.x, target_y, wpos.z);
	v_dem_u01 = u01;
	vec2 out_d = max(vec2(0.0) - u01, u01 - vec2(1.0));
	v_edge_out = max(out_d.x, out_d.y);
}

void fragment() {
	vec2 wp = v_world.xz;
	float wy = v_world.y;
	vec2 dem_uv = to_dem_tex_uv(v_dem_u01);
	vec4 dem_s = texture(dem_data_tex, dem_uv);

	float h01 = dem_s.r;
	float cavity_ao = dem_s.g;
	vec2 n_xz = dem_s.ba * 2.0 - 1.0;
	vec3 base_wn = normalize(vec3(n_xz.x, sqrt(max(0.0025, 1.0 - dot(n_xz, n_xz))), n_xz.y));

	// Smoothly level normal and cavity outside the 20 km DEM edge so horizon skirt never bands
	float edge_flat = smoothstep(0.0, 0.05, v_edge_out);
	base_wn = normalize(mix(base_wn, vec3(0.0, 1.0, 0.0), edge_flat));
	cavity_ao = mix(cavity_ao, 0.55, edge_flat);

	float slope = clamp(1.0 - base_wn.y, 0.0, 1.0);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);

	float fine_fade = 1.0 - smoothstep(260.0, 1850.0, cam_d);
	float bump_fade = 1.0 - smoothstep(380.0, 2400.0, cam_d);
	float sparkle_fade = 1.0 - smoothstep(70.0, 720.0, cam_d);
	float strata_fade = 1.0 - smoothstep(1400.0, 7200.0, cam_d);

	mat2 rot_m = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	float macro_n = rw_n2((rot_m * wp) * 0.0022 + vec2(3.7, -6.1));
	float micro_n = (sparkle_fade > 0.01) ? rw_n2((rot_m * wp) * 0.14 + vec2(macro_n * 2.3, -h01 * 4.1)) : 0.5;

	float cliff_lo = (biome_id == 1) ? 0.14 : 0.20;
	float cliff_hi = (biome_id == 1) ? 0.42 : 0.50;
	float cliff_mask = smoothstep(cliff_lo, cliff_hi, slope + (macro_n - 0.5) * 0.14);
	float wall_proj_k = smoothstep(0.24, 0.58, slope);

	vec3 world_n = base_wn;

	// Horizontal sedimentary canyon & mesa strata (color + ledge normal bump)
	float strata_band_a = 0.5;
	float strata_band_b = 0.5;
	float strata_vis = clamp(strata_strength * smoothstep(0.12, 0.44, slope) * strata_fade, 0.0, 1.0);
	if (strata_vis > 0.01) {
		float warp_y = macro_n * 2.2 + rw_n2(wp * 0.0042) * 1.1;
		float st_coord = wy * strata_freq + warp_y;
		strata_band_a = sin(st_coord * 6.2831853) * 0.5 + 0.5;
		strata_band_b = rw_n2(vec2(st_coord * 1.85, (wp.x + wp.y) * 0.0007));
		float ledge_d = cos(st_coord * 6.2831853) * 0.45 + (strata_band_b - 0.5) * 0.55;
		vec3 up_tan = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
		float up_len = length(up_tan);
		if (up_len > 0.005) {
			world_n = normalize(world_n + (up_tan / up_len) * (ledge_d * strata_vis * 0.85));
		}
	}

	// Delicate organic wind-drift relief on sand/dune flats up close (patchy noise, zero periodic zebra stripes)
	if ((biome_id == 0 || biome_id == 1) && sparkle_fade > 0.01 && cliff_mask < 0.80) {
		vec2 w_uv = mat2(vec2(0.82, 0.57), vec2(-0.57, 0.82)) * wp;
		float d_patch = smoothstep(0.25, 0.85, macro_n);
		float w_h0 = rw_n2(vec2(w_uv.x * 0.085, w_uv.y * 0.022) + vec2(macro_n * 1.8, -macro_n * 1.1));
		float w_hx = rw_n2(vec2((w_uv.x + 2.2) * 0.085, w_uv.y * 0.022) + vec2(macro_n * 1.8, -macro_n * 1.1));
		float w_hz = rw_n2(vec2(w_uv.x * 0.085, (w_uv.y + 2.2) * 0.022) + vec2(macro_n * 1.8, -macro_n * 1.1));
		float drift_gain = 0.20 * d_patch * (1.0 - cliff_mask) * sparkle_fade;
		vec3 drift_g = vec3((w_h0 - w_hx) * drift_gain, 0.0, (w_h0 - w_hz) * drift_gain);
		drift_g -= base_wn * dot(drift_g, base_wn);
		world_n = normalize(world_n + drift_g);
	}

	// Close-up anti-tiled photogrammetry PBR sampling (ground + projected cliff)
	vec3 det_alb = vec3(0.5);
	vec3 clf_alb = vec3(0.5);
	float det_rgh = 0.78;
	float clf_rgh = 0.86;

	if (has_detail_tex > 0.5) {
		det_alb = sample_anti_tile(detail_alb_tex, wp, detail_uv_scale, macro_n, mobile_mode);
		if (bump_fade > 0.01) {
			vec2 dn = sample_anti_tile(detail_nrm_tex, wp, detail_uv_scale, macro_n, mobile_mode).xy * 2.0 - 1.0;
			vec3 d_tan = vec3(dn.x, 0.0, dn.y);
			d_tan -= base_wn * dot(d_tan, base_wn);
			world_n = normalize(world_n + d_tan * (0.36 * bump_fade * detail_strength * (1.0 - cliff_mask * 0.75)));
		}
		if (fine_fade > 0.01) {
			det_rgh = sample_anti_tile(detail_rgh_tex, wp, detail_uv_scale, macro_n, mobile_mode).r;
		}
	}

	if (has_cliff_tex > 0.5 && cliff_mask > 0.02) {
		vec3 c_flat = sample_anti_tile(cliff_alb_tex, wp, detail_uv_scale * 0.80, macro_n, mobile_mode);
		vec3 c_wall = sample_cliff_projected(cliff_alb_tex, v_world, base_wn, detail_uv_scale * 0.72, mobile_mode);
		clf_alb = mix(c_flat, c_wall, wall_proj_k);
		if (bump_fade > 0.01) {
			vec2 cn_f = sample_anti_tile(cliff_nrm_tex, wp, detail_uv_scale * 0.80, macro_n, mobile_mode).xy * 2.0 - 1.0;
			vec2 cn_w = sample_cliff_projected(cliff_nrm_tex, v_world, base_wn, detail_uv_scale * 0.72, mobile_mode).xy * 2.0 - 1.0;
			vec2 cn = mix(cn_f, cn_w, wall_proj_k);
			vec3 horiz_t = normalize(vec3(-base_wn.z, 0.0, base_wn.x) + vec3(0.0001, 0.0, 0.0));
			vec3 up_t = normalize(cross(base_wn, horiz_t));
			vec3 c_tan = horiz_t * cn.x + up_t * cn.y;
			world_n = normalize(world_n + c_tan * (0.56 * bump_fade * detail_strength * cliff_mask));
		}
		if (fine_fade > 0.01) {
			clf_rgh = sample_anti_tile(cliff_rgh_tex, wp, detail_uv_scale * 0.80, macro_n, mobile_mode).r;
		}
	} else {
		clf_alb = det_alb;
		clf_rgh = det_rgh;
	}

	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

	// Procedural biome foundation (also anchors vertical cliffs & acts as seamless fallback)
	vec3 ground_c = mix(base_col * 0.86, base_col * 1.08, clamp(h01 * 0.55 + macro_n * 0.45, 0.0, 1.0));
	vec3 rock_c = mix(cliff_col * 0.80, cliff_col * 1.18, strata_band_a);
	rock_c = mix(rock_c, accent_col, smoothstep(0.44, 0.82, strata_band_b) * 0.42);
	vec3 proc_alb = mix(ground_c, rock_c, cliff_mask);

	float rough = mix(0.82, 0.90, cliff_mask);
	float metal = 0.03;
	float spec = 0.46;
	vec3 em = vec3(0.0);

	if (biome_id == 0) {
		// Desert dunes: golden highlights, wind-scoured alkali hollows, subtle sand sparkle
		float sparkle = smoothstep(0.84, 0.98, micro_n) * (1.0 - cliff_mask) * sparkle_fade;
		rough = mix(0.80, 0.91, cliff_mask) - sparkle * 0.28;
		spec = 0.48 + sparkle * 0.30;
	} else if (biome_id == 1) {
		// Stratified red-rock canyon: crisp sandstone layers & sandy canyon floor
		float sparkle = smoothstep(0.86, 0.98, micro_n) * (1.0 - cliff_mask) * sparkle_fade;
		rough = mix(0.82, 0.92, cliff_mask) - sparkle * 0.20;
		spec = 0.44 + sparkle * 0.22;
	} else if (biome_id == 2) {
		// Snow / glacial alpine: cool shadow scatter + glinting ice sparkle
		vec3 snow_sh = base_col * vec3(0.74, 0.84, 1.04);
		vec3 snow_hi = base_col * vec3(1.05, 1.06, 1.08);
		proc_alb = mix(mix(snow_sh, snow_hi, clamp(cavity_ao * 0.7 + h01 * 0.3, 0.0, 1.0)), rock_c, cliff_mask);
		float sparkle = smoothstep(0.84, 0.98, micro_n) * (1.0 - cliff_mask) * sparkle_fade;
		rough = mix(0.44, 0.84, cliff_mask) - sparkle * 0.16;
		spec = mix(0.62 + sparkle * 0.32, 0.42, cliff_mask);
	} else if (biome_id == 3) {
		// Volcanic basalt + recessed warm magma basin glow
		rough = mix(0.74, 0.88, cliff_mask);
		metal = mix(0.10, 0.06, cliff_mask);
		float basin_hot = (1.0 - smoothstep(0.08, 0.26, cavity_ao)) * (1.0 - smoothstep(0.12, 0.38, slope)) * (1.0 - smoothstep(0.05, 0.28, h01));
		em = accent_col * basin_hot * 1.45;
	} else if (biome_id == 4) {
		// Tropical archipelago: wet glossy shoreline near waterline_y
		float above_w = wy - waterline_y;
		float has_w = smoothstep(-5000.0, -4000.0, waterline_y);
		float beach_k = (1.0 - smoothstep(2.0, 6.0, above_w)) * has_w;
		float wet_k = (1.0 - smoothstep(-0.2, 3.8, above_w)) * has_w;
		proc_alb = mix(proc_alb, accent_col, beach_k * 0.85);
		proc_alb = mix(proc_alb, proc_alb * vec3(0.62, 0.59, 0.54), wet_k * 0.65);
		rough = mix(0.84, 0.16, wet_k * (1.0 - cliff_mask));
		spec = mix(0.44, 0.90, wet_k * (1.0 - cliff_mask));
	} else if (biome_id == 5) {
		// Glassed obsidian caldera
		rough = mix(0.42, 0.82, cliff_mask);
		metal = mix(0.18, 0.06, cliff_mask);
		spec = mix(0.70, 0.42, cliff_mask);
	} else if (biome_id == 6) {
		// Umbara dark wet slate + recessed bioluminescent basin tint
		rough = mix(0.56, 0.82, cliff_mask);
		metal = 0.09;
		float bio = (1.0 - smoothstep(0.14, 0.36, cavity_ao)) * (1.0 - cliff_mask) * smoothstep(0.45, 0.85, macro_n);
		em = accent_col * bio * 0.95;
	}

	// Composite AI-upscaled macro satellite albedo with steep-wall strata preservation
	vec3 alb = proc_alb;
	if (has_macro_albedo > 0.5) {
		vec2 macro_uv = clamp(v_dem_u01, vec2(0.0005), vec2(0.9995));
		vec3 macro_alb = texture(macro_albedo_tex, macro_uv).rgb * macro_tint;
		alb = mix(proc_alb, macro_alb, clamp(macro_strength, 0.0, 1.0));
		if (strata_vis > 0.01) {
			alb = mix(alb, rock_c, strata_vis * 0.62);
		}
	}

	// Overlay zero-mean close-up photogrammetry PBR detail & roughness
	if (has_detail_tex > 0.5 || has_cliff_tex > 0.5) {
		vec3 p_alb = mix(det_alb, clf_alb, cliff_mask);
		float p_lum = dot(p_alb, vec3(0.299, 0.587, 0.114));
		vec3 p_det = mix(vec3(p_lum), p_alb, 0.50);
		float det_w = clamp(detail_strength, 0.0, 1.0) * (0.18 + 0.82 * fine_fade);
		vec3 modulated = clamp(alb * (0.50 + p_det * 1.02), vec3(0.0), vec3(1.35));
		alb = mix(alb, modulated, det_w);
		if (fine_fade > 0.01) {
			float p_rgh = mix(det_rgh, clf_rgh, cliff_mask);
			rough = mix(rough, clamp(rough * (0.68 + p_rgh * 0.64), 0.14, 0.96), detail_strength * fine_fade);
		}
	}

	// Precomputed DEM cavity AO + gentle sky ambient lift in deepest shadow folds
	float ao_mul = mix(0.76, 1.06, clamp(cavity_ao, 0.0, 1.0));
	alb = alb * ao_mul + ambient_col * (0.045 * (1.0 - clamp(cavity_ao, 0.0, 1.0)));

	// Long-range atmospheric aerial perspective horizon haze for infinite planet depth
	float dist_haze = smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d) * clamp(haze_strength, 0.0, 0.95);
	float outer_haze = smoothstep(0.0, 0.14, v_edge_out) * max(clamp(haze_strength, 0.0, 0.95), 0.85);
	float aerial = clamp(max(dist_haze, outer_haze), 0.0, 0.96);

	ALBEDO = mix(alb, haze_col, aerial);
	EMISSION = em * (1.0 - aerial * 0.70) + haze_col * (aerial * aerial * 0.22);
	ROUGHNESS = clamp(mix(rough, 0.95, aerial * 0.70), 0.12, 0.96);
	METALLIC = clamp(metal * (1.0 - aerial * 0.60), 0.0, 0.75);
	SPECULAR = clamp(spec * (1.0 - aerial * 0.55), 0.0, 0.95);
}
"""

static var _shader: Shader = null
static var _clipmap_mesh_cache: Dictionary = {}
static var _dem_cache: Dictionary = {}
static var _tex_cache: Dictionary = {}

var _rings: Array[MeshInstance3D] = []
var _material: ShaderMaterial = null
var _dem_tex: ImageTexture = null

var _h_grid: PackedFloat32Array = PackedFloat32Array()
var _c_grid: PackedFloat32Array = PackedFloat32Array()
var _dem_w: int = 0
var _dem_h: int = 0

var _world_size: float = 20000.0
var _center_xz: Vector2 = Vector2(0.0, -600.0)
var _dem_origin: Vector2 = Vector2(-10000.0, -10600.0)
var _h_min: float = -190.0
var _h_max: float = 40.0

var _is_mobile: bool = false
var _cell_0: float = DESKTOP_CELL_0
var _snap_step: float = DESKTOP_CELL_0 * 8.0
var _last_anchor_valid: bool = false
var _last_anchor_x: float = 0.0
var _last_anchor_z: float = 0.0
var _total_tris: int = 0
var _is_ready: bool = false


func setup(cfg: Dictionary) -> void:
	_clear_rings()
	_is_ready = false

	_is_mobile = _detect_mobile_tier(cfg)
	_cell_0 = MOBILE_CELL_0 if _is_mobile else DESKTOP_CELL_0
	_snap_step = _cell_0 * 8.0

	_world_size = maxf(100.0, float(cfg.get("world_size", 20000.0)))
	var c_val: Variant = cfg.get("center_xz", Vector2(0.0, -600.0))
	if c_val is Vector2:
		_center_xz = c_val as Vector2
	else:
		_center_xz = Vector2(0.0, -600.0)
	_dem_origin = _center_xz - Vector2(_world_size * 0.5, _world_size * 0.5)
	_h_min = float(cfg.get("h_min", -190.0))
	_h_max = float(cfg.get("h_max", 40.0))

	var dem_path: String = str(cfg.get("dem_path", ""))
	if not _load_dem_data(dem_path):
		push_error("RealWorldTerrain: failed to load DEM heightmap '%s'" % dem_path)
		return

	var biome_str: String = str(cfg.get("biome", "desert")).strip_edges().to_lower()
	var defaults: Dictionary = _biome_defaults(biome_str)

	if _shader == null:
		_shader = Shader.new()
		_shader.code = REALWORLD_TERRAIN_SHADER

	_material = ShaderMaterial.new()
	_material.shader = _shader
	_material.set_shader_parameter("dem_data_tex", _dem_tex)
	_material.set_shader_parameter("dem_origin", _dem_origin)
	_material.set_shader_parameter("world_size", _world_size)
	_material.set_shader_parameter("dem_tex_size", Vector2(float(_dem_w), float(_dem_h)))
	_material.set_shader_parameter("h_min", _h_min)
	_material.set_shader_parameter("h_max", _h_max)
	_material.set_shader_parameter("biome_id", int(defaults["biome_id"]))
	_material.set_shader_parameter("mobile_mode", 1.0 if _is_mobile else 0.0)

	var base_col: Color = _cfg_color(cfg, "base_col", defaults["base_col"] as Color)
	var cliff_col: Color = _cfg_color(cfg, "cliff_col", defaults["cliff_col"] as Color)
	var accent_col: Color = _cfg_color(cfg, "accent_col", defaults["accent_col"] as Color)
	var ambient_col: Color = _cfg_color(cfg, "ambient_col", defaults["ambient_col"] as Color)
	var haze_col: Color = _cfg_color(cfg, "haze_col", defaults["haze_col"] as Color)
	var macro_tint: Color = _cfg_color(cfg, "macro_tint", Color.WHITE)

	_material.set_shader_parameter("base_col", Color(base_col.r, base_col.g, base_col.b))
	_material.set_shader_parameter("cliff_col", Color(cliff_col.r, cliff_col.g, cliff_col.b))
	_material.set_shader_parameter("accent_col", Color(accent_col.r, accent_col.g, accent_col.b))
	_material.set_shader_parameter("ambient_col", Color(ambient_col.r, ambient_col.g, ambient_col.b))
	_material.set_shader_parameter("haze_col", Color(haze_col.r, haze_col.g, haze_col.b))
	_material.set_shader_parameter("macro_tint", Color(macro_tint.r, macro_tint.g, macro_tint.b))

	_material.set_shader_parameter("macro_strength", clampf(float(cfg.get("macro_strength", 0.86)), 0.0, 1.0))
	_material.set_shader_parameter("detail_uv_scale", clampf(float(cfg.get("detail_uv_scale", defaults["detail_uv_scale"])), 0.001, 0.25))
	_material.set_shader_parameter("detail_strength", clampf(float(cfg.get("detail_strength", 0.58)), 0.0, 1.0))
	_material.set_shader_parameter("strata_strength", clampf(float(cfg.get("strata_strength", defaults["strata_strength"])), 0.0, 1.0))
	_material.set_shader_parameter("strata_freq", clampf(float(cfg.get("strata_freq", 0.11)), 0.01, 1.0))
	_material.set_shader_parameter("haze_start", maxf(50.0, float(cfg.get("haze_start", 1400.0))))
	_material.set_shader_parameter("haze_end", maxf(200.0, float(cfg.get("haze_end", 10500.0))))
	_material.set_shader_parameter("haze_strength", clampf(float(cfg.get("haze_strength", 0.78)), 0.0, 0.96))
	_material.set_shader_parameter("waterline_y", float(cfg.get("waterline_y", defaults["waterline_y"])))

	# Macro AI-upscaled satellite albedo
	var macro_path: String = str(cfg.get("macro_albedo_path", ""))
	var macro_tex: Texture2D = _load_color_texture(macro_path) if not macro_path.is_empty() else null
	if macro_tex != null:
		_material.set_shader_parameter("macro_albedo_tex", macro_tex)
		_material.set_shader_parameter("has_macro_albedo", 1.0)
	else:
		_material.set_shader_parameter("has_macro_albedo", 0.0)

	# Close-up ground photogrammetry PBR pack
	var d_alb_p: String = str(cfg.get("detail_alb_path", defaults["detail_alb_path"]))
	var d_nrm_p: String = str(cfg.get("detail_nrm_path", defaults["detail_nrm_path"]))
	var d_rgh_p: String = str(cfg.get("detail_rgh_path", defaults["detail_rgh_path"]))
	var d_alb: Texture2D = _load_color_texture(d_alb_p) if not d_alb_p.is_empty() else null
	var d_nrm: Texture2D = _load_color_texture(d_nrm_p) if not d_nrm_p.is_empty() else null
	var d_rgh: Texture2D = _load_color_texture(d_rgh_p) if not d_rgh_p.is_empty() else null
	if d_alb != null:
		_material.set_shader_parameter("detail_alb_tex", d_alb)
		if d_nrm != null:
			_material.set_shader_parameter("detail_nrm_tex", d_nrm)
		if d_rgh != null:
			_material.set_shader_parameter("detail_rgh_tex", d_rgh)
		_material.set_shader_parameter("has_detail_tex", 1.0)
	else:
		_material.set_shader_parameter("has_detail_tex", 0.0)

	# Close-up sandstone/cliff photogrammetry PBR pack
	var c_alb_p: String = str(cfg.get("cliff_alb_path", defaults["cliff_alb_path"]))
	var c_nrm_p: String = str(cfg.get("cliff_nrm_path", defaults["cliff_nrm_path"]))
	var c_rgh_p: String = str(cfg.get("cliff_rgh_path", defaults["cliff_rgh_path"]))
	var c_alb: Texture2D = _load_color_texture(c_alb_p) if not c_alb_p.is_empty() else null
	var c_nrm: Texture2D = _load_color_texture(c_nrm_p) if not c_nrm_p.is_empty() else null
	var c_rgh: Texture2D = _load_color_texture(c_rgh_p) if not c_rgh_p.is_empty() else null
	if c_alb != null:
		_material.set_shader_parameter("cliff_alb_tex", c_alb)
		if c_nrm != null:
			_material.set_shader_parameter("cliff_nrm_tex", c_nrm)
		elif d_nrm != null:
			_material.set_shader_parameter("cliff_nrm_tex", d_nrm)
		if c_rgh != null:
			_material.set_shader_parameter("cliff_rgh_tex", c_rgh)
		elif d_rgh != null:
			_material.set_shader_parameter("cliff_rgh_tex", d_rgh)
		_material.set_shader_parameter("has_cliff_tex", 1.0)
	else:
		_material.set_shader_parameter("has_cliff_tex", 0.0)

	# Build or retrieve cached 4-level stitched clipmap ring meshes
	var ring_meshes: Array = _get_or_build_clipmap_meshes(_is_mobile)
	var cast_sh: bool = bool(cfg.get("cast_shadow", false))
	var y_span: float = maxf(600.0, (_h_max - _h_min) + 1400.0)
	var aabb_y_min: float = _h_min - 500.0
	_total_tris = 0

	for r in range(RING_COUNT):
		var entry: Dictionary = ring_meshes[r] as Dictionary
		var am: ArrayMesh = entry["mesh"] as ArrayMesh
		var half_span: float = float(entry["half_span"])
		_total_tris += int(entry["tris"])

		var mi := MeshInstance3D.new()
		# Named with GeoDynamic token so CollisionBaker skips GPU-displaced clipmap rings cleanly
		mi.name = "ClipmapRing%d_GeoDynamic" % r
		mi.mesh = am
		mi.material_override = _material
		if cast_sh and not _is_mobile and r <= 1:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		else:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var pad: float = maxf(1200.0, half_span + 600.0)
		mi.custom_aabb = AABB(
			Vector3(-pad, aabb_y_min, -pad),
			Vector3(pad * 2.0, y_span, pad * 2.0)
		)
		add_child(mi)
		_rings.append(mi)

	_last_anchor_valid = false
	update_camera_anchor(Vector3(_center_xz.x, 0.0, _center_xz.y))
	_is_ready = true


func _process(_delta: float) -> void:
	if not _is_ready:
		return
	var vp: Viewport = get_viewport()
	if vp == null:
		return
	var cam: Camera3D = vp.get_camera_3d()
	if cam != null:
		update_camera_anchor(cam.global_position)


func update_camera_anchor(cam_pos: Vector3) -> void:
	if _rings.is_empty():
		return
	var step: float = maxf(1.0, _snap_step)
	var ax: float = roundf(cam_pos.x / step) * step
	var az: float = roundf(cam_pos.z / step) * step
	if _last_anchor_valid and is_equal_approx(ax, _last_anchor_x) and is_equal_approx(az, _last_anchor_z):
		return
	_last_anchor_x = ax
	_last_anchor_z = az
	_last_anchor_valid = true
	var root_pos: Vector3 = global_position if is_inside_tree() else position
	var lx: float = ax - root_pos.x
	var lz: float = az - root_pos.z
	for mi in _rings:
		if is_instance_valid(mi):
			mi.position = Vector3(lx, 0.0, lz)


func sample_height(wx: float, wz: float) -> float:
	if _h_grid.is_empty() or _dem_w < 2 or _dem_h < 2:
		return _h_min
	var u: float = clampf((wx - _dem_origin.x) / _world_size, 0.0, 1.0)
	var v: float = clampf((wz - _dem_origin.y) / _world_size, 0.0, 1.0)
	var px: float = u * float(_dem_w - 1)
	var pz: float = v * float(_dem_h - 1)
	var ix0: int = clampi(int(floorf(px)), 0, _dem_w - 1)
	var iz0: int = clampi(int(floorf(pz)), 0, _dem_h - 1)
	var ix1: int = mini(ix0 + 1, _dem_w - 1)
	var iz1: int = mini(iz0 + 1, _dem_h - 1)
	var fx: float = px - float(ix0)
	var fz: float = pz - float(iz0)
	var row0: int = iz0 * _dem_w
	var row1: int = iz1 * _dem_w
	var h00: float = _h_grid[row0 + ix0]
	var h10: float = _h_grid[row0 + ix1]
	var h01: float = _h_grid[row1 + ix0]
	var h11: float = _h_grid[row1 + ix1]
	var h0: float = h00 + (h10 - h00) * fx
	var h1: float = h01 + (h11 - h01) * fx
	var h01_val: float = h0 + (h1 - h0) * fz
	return lerpf(_h_min, _h_max, h01_val)


func sample_normal(wx: float, wz: float, eps: float = 20.0) -> Vector3:
	var e: float = maxf(0.5, eps)
	var hl: float = sample_height(wx - e, wz)
	var hr: float = sample_height(wx + e, wz)
	var hd: float = sample_height(wx, wz - e)
	var hu: float = sample_height(wx, wz + e)
	return Vector3(hl - hr, 2.0 * e, hd - hu).normalized()


func sample_cavity(wx: float, wz: float) -> float:
	if _c_grid.is_empty() or _dem_w < 2 or _dem_h < 2:
		return 0.5
	var u: float = clampf((wx - _dem_origin.x) / _world_size, 0.0, 1.0)
	var v: float = clampf((wz - _dem_origin.y) / _world_size, 0.0, 1.0)
	var px: float = u * float(_dem_w - 1)
	var pz: float = v * float(_dem_h - 1)
	var ix0: int = clampi(int(floorf(px)), 0, _dem_w - 1)
	var iz0: int = clampi(int(floorf(pz)), 0, _dem_h - 1)
	var ix1: int = mini(ix0 + 1, _dem_w - 1)
	var iz1: int = mini(iz0 + 1, _dem_h - 1)
	var fx: float = px - float(ix0)
	var fz: float = pz - float(iz0)
	var row0: int = iz0 * _dem_w
	var row1: int = iz1 * _dem_w
	var c0: float = _c_grid[row0 + ix0] + (_c_grid[row0 + ix1] - _c_grid[row0 + ix0]) * fx
	var c1: float = _c_grid[row1 + ix0] + (_c_grid[row1 + ix1] - _c_grid[row1 + ix0]) * fx
	return c0 + (c1 - c0) * fz


func is_ready() -> bool:
	return _is_ready


func get_ring_count() -> int:
	return _rings.size()


func get_ring_mesh_instances() -> Array[MeshInstance3D]:
	return _rings


func get_material() -> ShaderMaterial:
	return _material


func get_world_size() -> float:
	return _world_size


func get_center_xz() -> Vector2:
	return _center_xz


func get_height_range() -> Vector2:
	return Vector2(_h_min, _h_max)


func get_total_triangle_count() -> int:
	return _total_tris


func get_snap_step() -> float:
	return _snap_step


func get_current_anchor_xz() -> Vector2:
	return Vector2(_last_anchor_x, _last_anchor_z)


func _clear_rings() -> void:
	for mi in _rings:
		if is_instance_valid(mi):
			mi.queue_free()
	_rings.clear()
	_total_tris = 0


func _detect_mobile_tier(cfg: Dictionary) -> bool:
	if cfg.has("mobile_mode"):
		return bool(cfg.get("mobile_mode"))
	var is_mob: bool = OS.has_feature("android") or OS.has_feature("ios")
	var ml: MainLoop = Engine.get_main_loop()
	if ml is SceneTree:
		var sq: Node = (ml as SceneTree).root.get_node_or_null("SquadronState")
		if sq != null and sq.has_method("is_mobile_mode"):
			is_mob = bool(sq.call("is_mobile_mode"))
	return is_mob


func _load_dem_data(dem_path: String) -> bool:
	if dem_path.is_empty():
		return false
	var cache_key: String = "%s|%.3f|%.3f|%.1f" % [dem_path, _h_min, _h_max, _world_size]
	if _dem_cache.has(cache_key):
		var c: Dictionary = _dem_cache[cache_key] as Dictionary
		_dem_w = int(c["w"])
		_dem_h = int(c["h"])
		_h_grid = c["h_grid"] as PackedFloat32Array
		_c_grid = c["c_grid"] as PackedFloat32Array
		_dem_tex = c["dem_tex"] as ImageTexture
		return _dem_tex != null and not _h_grid.is_empty()

	var src_img: Image = _load_lossless_dem_image(dem_path)
	if src_img == null or src_img.is_empty():
		return false
	if src_img.is_compressed():
		src_img.decompress()
	if src_img.get_format() != Image.FORMAT_RGBA8:
		src_img.convert(Image.FORMAT_RGBA8)

	var w: int = src_img.get_width()
	var h: int = src_img.get_height()
	if w < 2 or h < 2:
		return false

	var count: int = w * h
	var raw: PackedByteArray = src_img.get_data()
	var h_grid := PackedFloat32Array()
	h_grid.resize(count)
	var c_grid := PackedFloat32Array()
	c_grid.resize(count)

	var inv_65535: float = 1.0 / 65535.0
	var inv_255: float = 1.0 / 255.0
	for i in range(count):
		var off: int = i * 4
		var r_byte: int = raw[off]
		var g_byte: int = raw[off + 1]
		var b_byte: int = raw[off + 2]
		h_grid[i] = float((r_byte << 8) | g_byte) * inv_65535
		c_grid[i] = float(b_byte) * inv_255

	# Bake 16-bit half-float RGBAH texture: (height_01, cavity_ao, nx*0.5+0.5, nz*0.5+0.5).
	# VK_FORMAT_R16G16B16A16_SFLOAT has mandatory Vulkan 1.0 hardware linear filtering on ALL GPUs
	# (Desktop Forward+ & Android Forward Mobile), eliminating R+G wrap artifacts & flat-basin banding.
	var dx_w: float = _world_size / float(w - 1)
	var dz_w: float = _world_size / float(h - 1)
	var h_span: float = _h_max - _h_min
	var rgba_bytes := PackedByteArray()
	rgba_bytes.resize(count * 8)

	for iz in range(h):
		var iz_d: int = maxi(0, iz - 1)
		var iz_u: int = mini(h - 1, iz + 1)
		var inv_span_z: float = h_span / maxf(0.01, float(iz_u - iz_d) * dz_w)
		var row: int = iz * w
		var row_d: int = iz_d * w
		var row_u: int = iz_u * w
		for ix in range(w):
			var ix_l: int = maxi(0, ix - 1)
			var ix_r: int = mini(w - 1, ix + 1)
			var inv_span_x: float = h_span / maxf(0.01, float(ix_r - ix_l) * dx_w)
			var idx: int = row + ix
			var dh_dx: float = (h_grid[row + ix_r] - h_grid[row + ix_l]) * inv_span_x
			var dh_dz: float = (h_grid[row_u + ix] - h_grid[row_d + ix]) * inv_span_z
			var inv_len: float = 1.0 / sqrt(dh_dx * dh_dx + 1.0 + dh_dz * dh_dz)
			var nx_enc: float = (-dh_dx * inv_len) * 0.5 + 0.5
			var nz_enc: float = (-dh_dz * inv_len) * 0.5 + 0.5
			var bo: int = idx * 8
			rgba_bytes.encode_half(bo, h_grid[idx])
			rgba_bytes.encode_half(bo + 2, c_grid[idx])
			rgba_bytes.encode_half(bo + 4, nx_enc)
			rgba_bytes.encode_half(bo + 6, nz_enc)

	var dem_img: Image = Image.create_from_data(w, h, false, Image.FORMAT_RGBAH, rgba_bytes)
	if dem_img == null or dem_img.is_empty():
		return false
	var dem_tex: ImageTexture = ImageTexture.create_from_image(dem_img)
	if dem_tex == null:
		return false

	_dem_w = w
	_dem_h = h
	_h_grid = h_grid
	_c_grid = c_grid
	_dem_tex = dem_tex

	_dem_cache[cache_key] = {
		"w": w,
		"h": h,
		"h_grid": h_grid,
		"c_grid": c_grid,
		"dem_tex": dem_tex,
	}
	return true


static func _load_lossless_dem_image(path: String) -> Image:
	# Android APK/PCK safe loader: use ResourceLoader first (DEM .import uses compress/mode=0 lossless).
	if ResourceLoader.exists(path):
		var res: Resource = ResourceLoader.load(path)
		if res is Texture2D:
			var img_res: Image = (res as Texture2D).get_image()
			if img_res != null and not img_res.is_empty():
				return img_res
		elif res is Image:
			var img_direct: Image = res as Image
			if not img_direct.is_empty():
				return img_direct

	var fa: FileAccess = FileAccess.open(path, FileAccess.READ)
	if fa != null:
		var bytes: PackedByteArray = fa.get_buffer(fa.get_length())
		fa.close()
		if not bytes.is_empty():
			var img := Image.new()
			var lo: String = path.to_lower()
			var err: int = ERR_FILE_UNRECOGNIZED
			if lo.ends_with(".png"):
				err = img.load_png_from_buffer(bytes)
			elif lo.ends_with(".webp"):
				err = img.load_webp_from_buffer(bytes)
			elif lo.ends_with(".jpg") or lo.ends_with(".jpeg"):
				err = img.load_jpg_from_buffer(bytes)
			if err == OK and not img.is_empty():
				return img
	return null


static func _load_color_texture(path: String) -> Texture2D:
	if path.is_empty():
		return null
	if _tex_cache.has(path):
		return _tex_cache[path] as Texture2D

	if ResourceLoader.exists(path):
		var res: Resource = ResourceLoader.load(path)
		if res is Texture2D:
			_tex_cache[path] = res
			return res as Texture2D

	var fa: FileAccess = FileAccess.open(path, FileAccess.READ)
	if fa != null:
		var bytes: PackedByteArray = fa.get_buffer(fa.get_length())
		fa.close()
		if not bytes.is_empty():
			var img := Image.new()
			var lo: String = path.to_lower()
			var err: int = ERR_FILE_UNRECOGNIZED
			if lo.ends_with(".jpg") or lo.ends_with(".jpeg"):
				err = img.load_jpg_from_buffer(bytes)
			elif lo.ends_with(".png"):
				err = img.load_png_from_buffer(bytes)
			elif lo.ends_with(".webp"):
				err = img.load_webp_from_buffer(bytes)
			if err == OK and not img.is_empty():
				img.generate_mipmaps()
				var it: ImageTexture = ImageTexture.create_from_image(img)
				_tex_cache[path] = it
				return it
	return null


static func _get_or_build_clipmap_meshes(is_mobile: bool) -> Array:
	var tier_key: String = "mobile" if is_mobile else "desktop"
	if _clipmap_mesh_cache.has(tier_key):
		return _clipmap_mesh_cache[tier_key] as Array

	var cell_0: float = MOBILE_CELL_0 if is_mobile else DESKTOP_CELL_0
	var half_arr: Array[int] = MOBILE_HALF_CELLS if is_mobile else DESKTOP_HALF_CELLS
	var hole_arr: Array[int] = MOBILE_HOLE_HALF if is_mobile else DESKTOP_HOLE_HALF

	var out: Array = []
	for r in range(RING_COUNT):
		var cell_r: float = cell_0 * float(1 << r)
		var m_half: int = half_arr[r]
		var h_half: int = hole_arr[r]
		var stitch_outer: bool = (r < RING_COUNT - 1)
		var add_horizon_skirt: bool = (r == RING_COUNT - 1)
		var built: Dictionary = _build_stitched_ring_mesh(cell_r, m_half, h_half, stitch_outer, add_horizon_skirt)
		out.append(built)

	_clipmap_mesh_cache[tier_key] = out
	return out


static func _build_stitched_ring_mesh(
	cell_size: float,
	m_half: int,
	hole_half: int,
	stitch_outer: bool,
	add_horizon_skirt: bool
) -> Dictionary:
	# Builds a watertight indexed ArrayMesh for a concentric clipmap ring.
	# For Rings 0..2 (stitch_outer=true), the 1-cell outer border uses 3-to-2 transition fans
	# so ONLY even-indexed vertices exist on |gx|==m_half or |gz|==m_half, matching Ring r+1's
	# inner hole boundary vertices 1-to-1 with ZERO T-junctions and ZERO cracks.
	var stride: int = m_half * 2 + 1
	var grid_to_vert := PackedInt32Array()
	grid_to_vert.resize(stride * stride)
	grid_to_vert.fill(-1)

	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var colors := PackedColorArray()
	var indices := PackedInt32Array()

	var get_v := func(gx: int, gz: int) -> int:
		var slot: int = (gz + m_half) * stride + (gx + m_half)
		var vi: int = grid_to_vert[slot]
		if vi >= 0:
			return vi
		vi = verts.size()
		grid_to_vert[slot] = vi
		verts.append(Vector3(float(gx) * cell_size, 0.0, float(gz) * cell_size))
		normals.append(Vector3.UP)
		colors.append(Color(0.0, 0.0, 0.0, 1.0))
		return vi

	var emit_tri := func(a: int, b: int, c: int) -> void:
		indices.append(a)
		indices.append(b)
		indices.append(c)

	# 1. Interior uniform quads
	var q_min: int = (-m_half + 1) if stitch_outer else (-m_half)
	var q_max: int = (m_half - 1) if stitch_outer else m_half
	for iz in range(q_min, q_max):
		for ix in range(q_min, q_max):
			if hole_half > 0 and ix >= -hole_half and ix < hole_half and iz >= -hole_half and iz < hole_half:
				continue
			var v00: int = get_v.call(ix, iz)
			var v10: int = get_v.call(ix + 1, iz)
			var v01: int = get_v.call(ix, iz + 1)
			var v11: int = get_v.call(ix + 1, iz + 1)
			emit_tri.call(v00, v10, v11)
			emit_tri.call(v00, v11, v01)

	# 2. Outer 1-cell stitched 3-to-2 transition strips (Rings 0..2)
	if stitch_outer:
		var k: int = -m_half
		while k <= m_half - 2:
			# Top strip (outer z = -m_half, inner z = -m_half + 1)
			var to0: int = get_v.call(k, -m_half)
			var to2: int = get_v.call(k + 2, -m_half)
			var ti1: int = get_v.call(k + 1, -m_half + 1)
			if k > -m_half:
				var ti0: int = get_v.call(k, -m_half + 1)
				emit_tri.call(to0, ti1, ti0)
			emit_tri.call(to0, to2, ti1)
			if k < m_half - 2:
				var ti2: int = get_v.call(k + 2, -m_half + 1)
				emit_tri.call(to2, ti2, ti1)

			# Bottom strip (outer z = m_half, inner z = m_half - 1)
			var bo0: int = get_v.call(k, m_half)
			var bo2: int = get_v.call(k + 2, m_half)
			var bi1: int = get_v.call(k + 1, m_half - 1)
			if k > -m_half:
				var bi0: int = get_v.call(k, m_half - 1)
				emit_tri.call(bi0, bi1, bo0)
			emit_tri.call(bi1, bo2, bo0)
			if k < m_half - 2:
				var bi2: int = get_v.call(k + 2, m_half - 1)
				emit_tri.call(bi1, bi2, bo2)

			# Left strip (outer x = -m_half, inner x = -m_half + 1)
			var lo0: int = get_v.call(-m_half, k)
			var lo2: int = get_v.call(-m_half, k + 2)
			var li1: int = get_v.call(-m_half + 1, k + 1)
			if k > -m_half:
				var li0: int = get_v.call(-m_half + 1, k)
				emit_tri.call(lo0, li0, li1)
			emit_tri.call(lo0, li1, lo2)
			if k < m_half - 2:
				var li2: int = get_v.call(-m_half + 1, k + 2)
				emit_tri.call(lo2, li1, li2)

			# Right strip (outer x = m_half, inner x = m_half - 1)
			var ro0: int = get_v.call(m_half, k)
			var ro2: int = get_v.call(m_half, k + 2)
			var ri1: int = get_v.call(m_half - 1, k + 1)
			if k > -m_half:
				var ri0: int = get_v.call(m_half - 1, k)
				emit_tri.call(ri0, ro0, ri1)
			emit_tri.call(ri1, ro0, ro2)
			if k < m_half - 2:
				var ri2: int = get_v.call(m_half - 1, k + 2)
				emit_tri.call(ri1, ro2, ri2)

			k += 2

	# 3. Downward horizon sealing skirt along Ring 3's far outer perimeter (COLOR.r = 1.0 drops -220m)
	if add_horizon_skirt:
		var perimeter_top: Array[int] = []
		var perimeter_bot: Array[int] = []
		var add_skirt_pt := func(gx: int, gz: int) -> void:
			var top_vi: int = get_v.call(gx, gz)
			var bot_vi: int = verts.size()
			verts.append(Vector3(float(gx) * cell_size, 0.0, float(gz) * cell_size))
			normals.append(Vector3.UP)
			colors.append(Color(1.0, 0.0, 0.0, 1.0))
			perimeter_top.append(top_vi)
			perimeter_bot.append(bot_vi)

		# Walk perimeter clockwise as seen from +Y so skirt faces inward toward camera
		for gx in range(-m_half, m_half):
			add_skirt_pt.call(gx, -m_half)
		for gz in range(-m_half, m_half):
			add_skirt_pt.call(m_half, gz)
		for gx in range(m_half, -m_half, -1):
			add_skirt_pt.call(gx, m_half)
		for gz in range(m_half, -m_half, -1):
			add_skirt_pt.call(-m_half, gz)

		var p_len: int = perimeter_top.size()
		for i in range(p_len):
			var j: int = (i + 1) % p_len
			var t0: int = perimeter_top[i]
			var t1: int = perimeter_top[j]
			var b0: int = perimeter_bot[i]
			var b1: int = perimeter_bot[j]
			emit_tri.call(t0, t1, b1)
			emit_tri.call(t0, b1, b0)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices

	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return {
		"mesh": am,
		"half_span": float(m_half) * cell_size,
		"tris": indices.size() / 3,
		"verts": verts.size(),
	}


static func _cfg_color(cfg: Dictionary, key: String, fallback: Color) -> Color:
	var v: Variant = cfg.get(key, fallback)
	if v is Color:
		return v as Color
	return fallback


static func _biome_defaults(b: String) -> Dictionary:
	match b:
		"canyon", "tatooine", "geonosis", "mesa", "sandstone", "kessel":
			return {
				"biome_id": 1,
				"base_col": Color(0.80, 0.62, 0.42),
				"cliff_col": Color(0.56, 0.34, 0.22),
				"accent_col": Color(0.84, 0.46, 0.26),
				"ambient_col": Color(0.42, 0.30, 0.20),
				"haze_col": Color(0.86, 0.64, 0.44),
				"detail_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"detail_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sandstone.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sandstone_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sandstone_r.jpg",
				"detail_uv_scale": 0.014,
				"strata_strength": 0.45,
				"waterline_y": -9999.0,
			}
		"snow", "ice", "hoth", "starkiller":
			return {
				"biome_id": 2,
				"base_col": Color(0.88, 0.92, 0.98),
				"cliff_col": Color(0.34, 0.38, 0.46),
				"accent_col": Color(0.62, 0.82, 1.0),
				"ambient_col": Color(0.36, 0.48, 0.68),
				"haze_col": Color(0.76, 0.84, 0.94),
				"detail_alb_path": "res://assets/terrain/hoth_snow.jpg",
				"detail_nrm_path": "res://assets/terrain/hoth_snow_n.jpg",
				"detail_rgh_path": "res://assets/terrain/hoth_snow_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tython_granite.jpg",
				"cliff_nrm_path": "res://assets/terrain/tython_granite_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tython_granite_r.jpg",
				"detail_uv_scale": 0.012,
				"strata_strength": 0.14,
				"waterline_y": -9999.0,
			}
		"volcanic", "lava", "mustafar", "sullust", "basalt":
			return {
				"biome_id": 3,
				"base_col": Color(0.14, 0.11, 0.10),
				"cliff_col": Color(0.24, 0.18, 0.16),
				"accent_col": Color(1.0, 0.34, 0.05),
				"ambient_col": Color(0.26, 0.10, 0.06),
				"haze_col": Color(0.32, 0.12, 0.06),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"cliff_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"detail_uv_scale": 0.015,
				"strata_strength": 0.22,
				"waterline_y": -9999.0,
			}
		"tropical", "scarif", "island", "jungle", "meadow":
			return {
				"biome_id": 4,
				"base_col": Color(0.24, 0.42, 0.20),
				"cliff_col": Color(0.54, 0.50, 0.42),
				"accent_col": Color(0.94, 0.90, 0.78),
				"ambient_col": Color(0.26, 0.44, 0.54),
				"haze_col": Color(0.74, 0.90, 0.98),
				"detail_alb_path": "res://assets/terrain/tython_forest.jpg",
				"detail_nrm_path": "res://assets/terrain/tython_forest_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tython_forest_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"detail_uv_scale": 0.015,
				"strata_strength": 0.10,
				"waterline_y": -171.0,
			}
		"obsidian", "mandalore", "glassed":
			return {
				"biome_id": 5,
				"base_col": Color(0.06, 0.065, 0.08),
				"cliff_col": Color(0.14, 0.13, 0.13),
				"accent_col": Color(1.0, 0.36, 0.06),
				"ambient_col": Color(0.14, 0.15, 0.19),
				"haze_col": Color(0.46, 0.28, 0.20),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tython_granite.jpg",
				"cliff_nrm_path": "res://assets/terrain/tython_granite_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tython_granite_r.jpg",
				"detail_uv_scale": 0.014,
				"strata_strength": 0.20,
				"waterline_y": -9999.0,
			}
		"umbara", "shadow", "biolum":
			return {
				"biome_id": 6,
				"base_col": Color(0.06, 0.08, 0.12),
				"cliff_col": Color(0.10, 0.12, 0.18),
				"accent_col": Color(0.16, 0.72, 0.96),
				"ambient_col": Color(0.06, 0.10, 0.22),
				"haze_col": Color(0.036, 0.052, 0.115),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tython_granite.jpg",
				"cliff_nrm_path": "res://assets/terrain/tython_granite_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tython_granite_r.jpg",
				"detail_uv_scale": 0.014,
				"strata_strength": 0.15,
				"waterline_y": -9999.0,
			}
		_:
			# "desert", "sand", "jakku" and default fallback
			return {
				"biome_id": 0,
				"base_col": Color(0.78, 0.60, 0.38),
				"cliff_col": Color(0.48, 0.34, 0.22),
				"accent_col": Color(0.92, 0.78, 0.54),
				"ambient_col": Color(0.34, 0.38, 0.46),
				"haze_col": Color(0.86, 0.72, 0.54),
				"detail_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"detail_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sandstone.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sandstone_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sandstone_r.jpg",
				"detail_uv_scale": 0.014,
				"strata_strength": 0.12,
				"waterline_y": -9999.0,
			}
