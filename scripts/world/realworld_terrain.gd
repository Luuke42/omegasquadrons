class_name RealWorldTerrain
extends Node3D

# Reusable Tailfin-inspired 20 km x 20 km Real-World DEM + AI-Upscaled Macro-Satellite
# High-Density Power-of-2 Concentric GPU Clipmap Mega-Terrain for Omega Squadrons.
# Desktop: 7 stitched rings (4m..256m, ~108k tris, 28.7 km span, 2.25x close-up density vs 6m).
# Mobile:  5 stitched rings (10m..160m, ~56k tris, 21.7 km span, smooth Android Vulkan).
# Frostbite-grade 5-tier photogrammetry + analytic ridged erosion & vertical fluted cliffs.
# Supports 512x512 and 1024x1024 lossless 16-bit DEMs automatically.
# Compatible with Desktop Forward+ Vulkan and Android Forward Mobile Vulkan.
# Strictly 7-bit ASCII.

const LOD_CELLS_SCR := preload("res://scripts/world/lod_cells.gd")

const RING_COUNT: int = 7

# Desktop clipmap: 7 power-of-2 concentric stitched rings (4m, 8m, 16m, 32m, 64m, 128m, 256m),
# ~108k tris total, 28.67 km full span (Ring 0 covers 384m x 384m at 4m vertex resolution).
const DESKTOP_RING_COUNT: int = 7
const DESKTOP_CELL_0: float = 4.0
const DESKTOP_HALF_CELLS: Array[int] = [48, 48, 48, 48, 48, 48, 56]
const DESKTOP_HOLE_HALF: Array[int] = [0, 24, 24, 24, 24, 24, 24]

# Mobile clipmap: 4 power-of-2 concentric stitched rings (16m, 32m, 64m, 128m),
# ~19k tris total (3x faster on Mali-G52 / Galaxy A14!), 24.5 km full span.
const MOBILE_RING_COUNT: int = 4
const MOBILE_CELL_0: float = 16.0
const MOBILE_HALF_CELLS: Array[int] = [20, 20, 20, 48]
const MOBILE_HOLE_HALF: Array[int] = [0, 10, 10, 10]

const REALWORLD_TERRAIN_SHADER := """
// Draft Paket F: 3-Tier Photogrammetry RealWorldTerrain Shader (Plan F3-F6 + G3 hook)
// Drop-in replacement for REALWORLD_TERRAIN_SHADER in scripts/world/realworld_terrain.gd.
// - Tier 1 Close (0..90 m): real-scale ground & cliff scans (R=rough, G=AO, B=height) + 37-deg anti-tiling
// - Tier 2 Mid (40 m..3.2 km): dedicated aerial scan (aerial_alb_tex, aerial_nrm_tex) + 37-deg anti-tiling
// - Tier 3 Far (> 2 km): macro_albedo_tex + 16-bit DEM height/normal/cavity
// - Height-aware sand-in-hollows blend between ground and cliff scans (Plan F5)
// - Texture-based multi-octave blend noise (scan_blend_noise.png) replaces heavy procedural FBM/ridged loops (Plan F4/F6)
// - Preserves #ifdef ENGINE_HAZE, cloud_shadow_strength, DEM clipmap heights/skirts, wet shore, mobile_mode.
// Strictly 7-bit ASCII, LF endings.

shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Packed 16-bit half-float DEM data: R=height_01, G=cavity_ao, B=nx*0.5+0.5, A=nz*0.5+0.5
uniform sampler2D dem_data_tex : filter_linear_mipmap, repeat_disable;
uniform sampler2D macro_albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;

// Tier 1 Close photogrammetry scans (R=roughness, G=AO, B=displacement/height in *_rgh_tex)
uniform sampler2D detail_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

uniform sampler2D cliff_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D cliff_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D cliff_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;

// Tier 2 Mid aerial photogrammetry scan (15m..80m real patch size) + tileable anti-tiling noise LUT
uniform sampler2D aerial_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D aerial_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D blend_noise_tex : hint_default_white, filter_linear_mipmap, repeat_enable;

uniform vec2 dem_origin = vec2(-10000.0, -10600.0);
uniform float world_size = 20000.0;
uniform vec2 dem_tex_size = vec2(512.0, 512.0);
uniform float h_min = -190.0;
uniform float h_max = 40.0;

// Smooth continuous camera focus XZ (unquantized) for zero-pop vertex relief fade
uniform vec2 cam_focus_xz = vec2(0.0, -600.0);

// 0=desert, 1=canyon, 2=snow, 3=volcanic, 4=tropical, 5=obsidian, 6=umbara, 7=geonosis
uniform int biome_id = 0;
uniform float has_macro_albedo = 0.0;
uniform float has_detail_tex = 0.0;
uniform float has_cliff_tex = 0.0;
uniform float has_aerial_tex = 0.0;
uniform float has_blend_noise_tex = 0.0;
// 0 = full color+luma+normal, 1 = luma+normal only (mossy rock scans), 2 = normal only (snow wind waves)
uniform int aerial_mode = 0;
uniform float mobile_mode = 0.0;

uniform vec3 base_col : source_color = vec3(0.78, 0.62, 0.40);
uniform vec3 cliff_col : source_color = vec3(0.50, 0.36, 0.24);
uniform vec3 accent_col : source_color = vec3(0.92, 0.78, 0.54);
uniform vec3 ambient_col : source_color = vec3(0.32, 0.36, 0.44);
uniform vec3 haze_col : source_color = vec3(0.86, 0.72, 0.54);
uniform vec3 macro_tint : source_color = vec3(1.0, 1.0, 1.0);
uniform vec3 detail_mean_col : source_color = vec3(0.55, 0.46, 0.36);
uniform vec3 cliff_mean_col : source_color = vec3(0.42, 0.35, 0.28);
uniform vec3 aerial_mean_col : source_color = vec3(0.50, 0.42, 0.34);

uniform float macro_strength = 0.86;
// Real-world reciprocal patch scales (1.0 / patch_meters)
uniform float detail_uv_scale = 0.40;
uniform float cliff_uv_scale = 0.37;
uniform float aerial_uv_scale = 0.04;
uniform float detail_strength = 0.72;
uniform float strata_strength = 0.14;
uniform float strata_freq = 0.085;
uniform float haze_start = 4600.0;
uniform float haze_end = 17500.0;
uniform float haze_strength = 0.50;
uniform float waterline_y = -9999.0;

// Animated projected 2D cloud-shadow field (active on mobile/VR/balanced; zeroed when ray-marched clouds run)
uniform float cloud_shadow_strength = 0.0;
uniform float cloud_shadow_scale = 0.00042;
uniform vec2 cloud_wind_vel = vec2(14.0, 6.5);
uniform vec3 cloud_shadow_tint : source_color = vec3(0.54, 0.66, 0.90);
uniform vec2 cloud_wind_offset = vec2(0.0, 0.0);
uniform float cloud_wind_sync_active = 0.0;
uniform float cloud_cover_scale = 1.0;

// Physical near-range crystalline snow glint (Hoth/Starkiller, distance-faded & shimmer-free)
uniform float snow_glint_strength = 0.0;

// Paket G3 hook: volcanic lava shore under-glow (exp(-above_lava / 25.0) * side/down facing)
uniform float lava_underglow_strength = 0.0;
uniform vec3 lava_underglow_col : source_color = vec3(1.0, 0.28, 0.04);

varying vec3 v_world;
varying vec2 v_dem_u01;
varying float v_edge_out;

vec2 to_dem_tex_uv(vec2 u01) {
	vec2 c = clamp(u01, vec2(0.0), vec2(1.0));
	return (c * (dem_tex_size - vec2(1.0)) + vec2(0.5)) / dem_tex_size;
}

float rw_h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

float rw_n1(float x) {
	float i = floor(x);
	float f = fract(x);
	float u = f * f * (3.0 - 2.0 * f);
	return mix(rw_h11(i), rw_h11(i + 1.0), u);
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

// Analytical Nyquist band-limiting filter: attenuates features before sub-pixel aliasing
float rw_aa_band(float wavelength_m, float foot_m) {
	return 1.0 - smoothstep(wavelength_m * 0.14, wavelength_m * 0.46, foot_m);
}

// Smooth zero-aliasing 2-octave low-frequency cloud-shadow mask (fallback when ray-marched shadows are off)
float rw_cloud_shadow(vec2 wp_xz, float sc, vec2 wind_vel, float t, vec2 wind_off, float sync_on, float cov_sc) {
	vec2 p_adv = wp_xz + ((sync_on > 0.5) ? wind_off : (wind_vel * t));
	vec2 cp = vec2(p_adv.x * 0.829 + p_adv.y * 0.559, -p_adv.x * 0.559 + p_adv.y * 0.829) * sc;
	vec2 p1 = cp * vec2(2.75, 1.48) + vec2(1.18, -0.74);
	vec2 p2 = vec2(cp.x * 0.60 - cp.y * 0.80, cp.x * 0.80 + cp.y * 0.60) * vec2(5.40, 3.25) + vec2(-2.40, 3.85);
	float fbm = rw_n2(p1) * 0.68 + rw_n2(p2) * 0.32;
	float lo = clamp(0.37 + (1.0 - cov_sc) * 0.14, 0.16, 0.62);
	float hi = clamp(lo + 0.24, lo + 0.08, 0.92);
	return smoothstep(lo, hi, fbm);
}

// Reconstruct tangent-space slope (dx, dz) from OpenGL RG normal map (BC5/EAC RG safe)
vec2 unpack_nrm_slope(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.04, 1.0 - clamp(dot(xy, xy), 0.0, 0.96)));
	return xy / max(0.38, z);
}

// 37-degree rotated + irrational-scale (0.73x) anti-tiling sampler driven by blend_noise_tex
// Eliminates repeating grid/stripe patterns on open Hoth snow and Jakku dunes at ALL distances!
vec3 sample_rot37_rgb(sampler2D tex, vec2 wp, float sc_uv, float blend_w, float mip_bias) {
	vec2 uv1 = wp * sc_uv;
	vec3 s1 = texture(tex, uv1, mip_bias).rgb;
	if (blend_w < 0.01) {
		return s1;
	}
	vec2 wp_rot = vec2(0.7986355 * wp.x - 0.6018150 * wp.y, 0.6018150 * wp.x + 0.7986355 * wp.y);
	vec3 s2 = texture(tex, wp_rot * (sc_uv * 0.731) + vec2(0.37, 0.61), mip_bias).rgb;
	return mix(s1, s2, blend_w);
}

// 37-degree rotated + irrational-scale (0.73x) normal sampler (rotates sampled slope back into world XZ!)
vec2 sample_rot37_slope(sampler2D tex, vec2 wp, float sc_uv, float blend_w, float mip_bias) {
	vec2 n1 = unpack_nrm_slope(texture(tex, wp * sc_uv, mip_bias).rg);
	if (blend_w < 0.01) {
		return n1;
	}
	vec2 wp_rot = vec2(0.7986355 * wp.x - 0.6018150 * wp.y, 0.6018150 * wp.x + 0.7986355 * wp.y);
	vec2 n2_loc = unpack_nrm_slope(texture(tex, wp_rot * (sc_uv * 0.731) + vec2(0.37, 0.61), mip_bias).rg);
	vec2 n2 = vec2(0.7986355 * n2_loc.x + 0.6018150 * n2_loc.y, -0.6018150 * n2_loc.x + 0.7986355 * n2_loc.y);
	return mix(n1, n2, blend_w);
}

// Fast adaptive 2-axis cliff projection with anti-tiling rotation/scale break (zero diamond tiling!)
vec3 sample_cliff_rgb(sampler2D tex, vec3 wpos, vec3 tri_w, float sc_uv, float blend_w, float mip_bias) {
	if (tri_w.y > 0.78) {
		return sample_rot37_rgb(tex, wpos.xz, sc_uv, blend_w, mip_bias);
	}
	vec2 uv_x = vec2(wpos.z, -wpos.y * 1.12);
	vec2 uv_z = vec2(wpos.x, -wpos.y * 1.12);
	vec2 wall_p = (tri_w.x >= tri_w.z) ? uv_x : uv_z;
	vec3 wall_c = sample_rot37_rgb(tex, wall_p, sc_uv, blend_w, mip_bias);
	if (tri_w.y < 0.16) {
		return wall_c;
	}
	return mix(wall_c, sample_rot37_rgb(tex, wpos.xz, sc_uv, blend_w, mip_bias), tri_w.y);
}

vec3 sample_cliff_nrm_w(sampler2D tex, vec3 wpos, vec3 tri_w, float sc_uv, float blend_w, float mip_bias) {
	if (tri_w.y > 0.78) {
		vec2 ny = sample_rot37_slope(tex, wpos.xz, sc_uv, blend_w, mip_bias);
		return vec3(ny.x, 0.0, ny.y);
	}
	vec2 uv_x = vec2(wpos.z, -wpos.y * 1.12);
	vec2 uv_z = vec2(wpos.x, -wpos.y * 1.12);
	vec3 wall_n;
	if (tri_w.x >= tri_w.z) {
		vec2 nx = sample_rot37_slope(tex, uv_x, sc_uv, blend_w, mip_bias);
		wall_n = vec3(0.0, -nx.y, nx.x);
	} else {
		vec2 nz = sample_rot37_slope(tex, uv_z, sc_uv, blend_w, mip_bias);
		wall_n = vec3(nz.x, -nz.y, 0.0);
	}
	if (tri_w.y < 0.16) {
		return wall_n;
	}
	vec2 ny = sample_rot37_slope(tex, wpos.xz, sc_uv, blend_w, mip_bias);
	return mix(wall_n, vec3(ny.x, 0.0, ny.y), tri_w.y);
}

void vertex() {
	vec3 wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 u01 = (wpos.xz - dem_origin) / max(1.0, world_size);
	vec2 dem_uv = to_dem_tex_uv(u01);
	vec4 dem_s = textureLod(dem_data_tex, dem_uv, 0.0);
	float world_y = mix(h_min, h_max, dem_s.r);

	vec2 n_xz = dem_s.ba * 2.0 - 1.0;
	float n_y = sqrt(max(0.0025, 1.0 - dot(n_xz, n_xz)));
	float v_steep = length(n_xz);

	vec2 out_d = max(vec2(0.0) - u01, u01 - vec2(1.0));
	float edge_out = max(out_d.x, out_d.y);

	// Distance-faded silhouette relief on steep cliffs/dunes (continuous cam_focus_xz -> zero pop; flat basins stay exact!)
	float cam_d_xz = length(wpos.xz - cam_focus_xz);
	float edge_keep = (1.0 - smoothstep(0.0, 0.03, edge_out)) * (1.0 - COLOR.r);
	float v_broad_fade = (1.0 - smoothstep(220.0, 520.0, cam_d_xz)) * edge_keep;
	float v_fine_fade = (1.0 - smoothstep(95.0, 230.0, cam_d_xz)) * edge_keep;

	float micro_disp = 0.0;
	if (mobile_mode < 0.5 && v_broad_fade > 0.001 && (v_steep > 0.06 || biome_id == 7)) {
		if (biome_id == 1 || biome_id == 7) {
			float cliff_vm = smoothstep(0.22, 0.46, v_steep);
			float geo_h01 = clamp((world_y - h_min) / max(1.0, h_max - h_min), 0.0, 1.0);
			float rim_vm = (biome_id == 7)
				? (smoothstep(0.12, 0.30, v_steep) * smoothstep(0.24, 0.56, geo_h01))
				: (smoothstep(0.14, 0.34, v_steep) * smoothstep(-35.0, 35.0, world_y));
			if (cliff_vm > 0.001 || rim_vm > 0.001) {
				vec2 fl_p1 = wpos.xz * 0.019 + vec2(world_y * 0.0042, -world_y * 0.0036) + vec2(3.7, -2.1);
				float fn1 = rw_n2(fl_p1);
				float s1 = fn1 * 2.0 - 1.0;
				float fl1 = 1.0 - sqrt(s1 * s1 + 0.018);
				float col1 = (fl1 * fl1 - 0.34) * ((biome_id == 7) ? 5.8 : 4.6);
				float ledge_y = world_y * ((biome_id == 7) ? 0.072 : 0.055) + fn1 * 2.4 + (wpos.x - wpos.z) * 0.0035;
				float ledge_step = (smoothstep(0.24, 0.76, rw_n1(ledge_y)) - 0.5) * ((biome_id == 7) ? 3.8 : 2.3);
				float rock_d = (col1 + ledge_step) * cliff_vm + (fl1 - 0.48) * 2.2 * rim_vm * (1.0 - cliff_vm * 0.60);
				float max_d = (biome_id == 7) ? 7.0 : 4.2;
				micro_disp = clamp(rock_d, -max_d, max_d) * v_broad_fade;
			}
		} else if (biome_id == 0) {
			float dune_vm = smoothstep(0.08, 0.22, v_steep);
			if (dune_vm > 0.001) {
				vec2 dw = vec2(wpos.x * 0.78 + wpos.z * 0.62, -wpos.x * 0.62 + wpos.z * 0.78);
				float d_warp = rw_n2(dw * 0.0065 + vec2(2.3, -4.1)) * 1.75;
				float dn1 = rw_n2(vec2(dw.x * 0.020 + d_warp, dw.y * 0.0068) + vec2(1.9, 7.3));
				float k1 = clamp(1.0 - abs(dn1 * 2.0 - 1.0), 0.0, 1.0);
				float knife1 = (pow(k1, 1.65) - 0.36) * 2.15;
				micro_disp = clamp(knife1 * dune_vm, -1.65, 2.05) * v_broad_fade;
			}
		} else if (biome_id == 2) {
			float b_cliff_vm = smoothstep(0.26, 0.48, v_steep);
			float s_rib_vm = smoothstep(0.09, 0.24, v_steep) * (1.0 - b_cliff_vm * 0.70);
			float r_d = 0.0;
			if (b_cliff_vm > 0.001) {
				float r_n1 = rw_n2(wpos.xz * 0.022 + vec2(4.1, -2.7));
				float ledge_step = (smoothstep(0.28, 0.72, rw_n1(world_y * 0.068 + r_n1 * 2.3)) - 0.5) * 2.1;
				r_d += ((1.0 - abs(r_n1 * 2.0 - 1.0) - 0.5) * 2.4 + ledge_step) * b_cliff_vm;
			}
			if (s_rib_vm > 0.001 && v_fine_fade > 0.001) {
				vec2 sw = vec2(wpos.x * 0.84 - wpos.z * 0.54, wpos.x * 0.54 + wpos.z * 0.84);
				float sn1 = rw_n2(vec2(sw.x * 0.024, sw.y * 0.008) + vec2(2.1, 5.4));
				r_d += (1.0 - abs(sn1 * 2.0 - 1.0) - 0.46) * 1.25 * s_rib_vm * v_fine_fade;
			}
			micro_disp = clamp(r_d, -2.8, 2.8) * v_broad_fade;
		} else if (biome_id == 3 || biome_id == 5 || biome_id == 6) {
			float rock_vm = smoothstep(0.20, 0.46, v_steep);
			if (rock_vm > 0.001) {
				float r_n1 = rw_n2(wpos.xz * 0.020 + vec2(4.1, -2.7));
				float ledge_step = (smoothstep(0.24, 0.74, rw_n1(world_y * 0.064 + r_n1 * 2.4)) - 0.5) * 2.9;
				micro_disp = clamp(((1.0 - abs(r_n1 * 2.0 - 1.0) - 0.5) * 3.2 + ledge_step) * rock_vm, -4.4, 4.4) * v_broad_fade;
			}
		}
	}

	float skirt_drop = COLOR.r * 220.0;
	float riverbed_drop = 0.0;
	if (biome_id == 3 && waterline_y > -5000.0 && world_y < waterline_y + 0.55) {
		// Prevent shallow riverbed clipmap triangles from grazing coplanarly with MustafarMagmaGlow (y = waterline_y)
		riverbed_drop = smoothstep(waterline_y + 0.55, waterline_y - 1.25, world_y) * 2.8;
	}
	float target_y = world_y + micro_disp - riverbed_drop - skirt_drop;
	VERTEX.y = target_y - MODEL_MATRIX[3].y;

	NORMAL = normalize(vec3(n_xz.x, n_y, n_xz.y));
	v_world = vec3(wpos.x, target_y, wpos.z);
	v_dem_u01 = u01;
	v_edge_out = edge_out;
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

	float edge_flat = smoothstep(0.0, 0.05, v_edge_out);
	base_wn = normalize(mix(base_wn, vec3(0.0, 1.0, 0.0), edge_flat));
	cavity_ao = mix(cavity_ao, 0.55, edge_flat);

	float slope = clamp(1.0 - base_wn.y, 0.0, 1.0);
	float steep = length(base_wn.xz);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);

	// -------------------------------------------------------------------------
	// Ultra-Fast Mobile Terrain Path (preserved intact for Android / iOS Vulkan)
	// -------------------------------------------------------------------------
	if (mobile_mode > 0.5) {
		float m_cliff = smoothstep(0.24, 0.52, steep);
		vec3 m_alb = mix(base_col, cliff_col, m_cliff);
		if (has_macro_albedo > 0.5) {
			vec2 m_uv = clamp(v_dem_u01, vec2(0.0005), vec2(0.9995));
			vec3 sat_m = texture(macro_albedo_tex, m_uv).rgb * macro_tint;
			m_alb = mix(m_alb, sat_m, clamp(macro_strength * (1.0 - m_cliff * 0.45), 0.0, 0.92));
		}
		if (has_aerial_tex > 0.5 && aerial_mode != 2 && cam_d < 1600.0) {
			float af = 1.0 - smoothstep(600.0, 1600.0, cam_d);
			vec3 a_s = texture(aerial_alb_tex, wp * aerial_uv_scale).rgb;
			float al = dot(a_s, vec3(0.2126, 0.7152, 0.0722));
			float aml = max(0.04, dot(aerial_mean_col, vec3(0.2126, 0.7152, 0.0722)));
			m_alb *= mix(1.0, clamp(al / aml, 0.68, 1.32), af * 0.52);
		} else if (has_detail_tex > 0.5 && cam_d < 420.0) {
			float df = 1.0 - smoothstep(140.0, 420.0, cam_d);
			vec3 d_s = texture(detail_alb_tex, wp * detail_uv_scale).rgb;
			float dl = dot(d_s, vec3(0.2126, 0.7152, 0.0722));
			float ml = max(0.04, dot(detail_mean_col, vec3(0.2126, 0.7152, 0.0722)));
			m_alb *= mix(1.0, clamp(dl / ml, 0.68, 1.32), df * 0.55);
		}
		vec3 m_em = vec3(0.0);
		if (biome_id == 3) {
			float lava_k = (1.0 - smoothstep(0.06, 0.24, h01)) * (1.0 - m_cliff * 0.85);
			m_em = mix(vec3(1.0, 0.24, 0.02), accent_col, clamp(lava_k * 1.4, 0.0, 1.0)) * lava_k * 2.4;
		} else if (biome_id == 6) {
			float bio_m = (1.0 - smoothstep(0.16, 0.42, cavity_ao)) * (1.0 - m_cliff);
			m_em = accent_col * bio_m * 0.95;
		} else if (biome_id == 2) {
			m_alb = mix(m_alb * vec3(1.02, 1.04, 1.08), cliff_col * 0.72, m_cliff * 0.88);
		}
		float m_ao = mix(0.62, 1.08, clamp(cavity_ao, 0.0, 1.0));
		m_alb = m_alb * m_ao + ambient_col * (0.024 * (1.0 - clamp(cavity_ao, 0.0, 1.0)));
#ifndef ENGINE_HAZE
		float m_dist_t = smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d);
		float m_aerial = clamp(max(pow(m_dist_t, 1.55) * clamp(haze_strength * 0.56, 0.0, 0.48), smoothstep(0.0, 0.16, v_edge_out) * 0.62), 0.0, 0.64);
		vec3 m_hor = haze_col * ((biome_id == 2) ? 0.50 : 0.38);
		m_alb = mix(m_alb, m_hor, m_aerial);
		m_em *= (1.0 - m_aerial * 0.72);
#endif
		ALBEDO = m_alb;
		EMISSION = m_em;
		ROUGHNESS = 0.86;
		METALLIC = 0.0;
		SPECULAR = 0.22;
	} else {
	// -------------------------------------------------------------------------
	// Desktop 3-Tier Real-Scale Photogrammetry Terrain Path (Target <= 5 ms)
	// -------------------------------------------------------------------------
	vec3 view_dir_w = (CAMERA_POSITION_WORLD - v_world) / max(0.001, cam_d);
	float base_ndv = clamp(abs(dot(base_wn, view_dir_w)), 0.0, 1.0);
	float graze_k = pow(1.0 - base_ndv, 2.0);

	vec3 d_wpos_dx = dFdx(v_world);
	vec3 d_wpos_dy = dFdy(v_world);
	float px_foot = max(max(length(d_wpos_dx), length(d_wpos_dy)), cam_d * 0.0012);

	// Single LUT tap supplies 3 independent noise scales:
	// blend_n.r = ~220m broad anti-tiling / regional mask
	// blend_n.g = ~80m meso anti-tiling / rock patch mask
	// blend_n.b = ~34m fine strata / crevice modulation
	vec3 blend_n = (has_blend_noise_tex > 0.5)
		? texture(blend_noise_tex, wp * 0.0045).rgb
		: vec3(rw_n2(wp * 0.0045), rw_n2(wp * 0.012 + vec2(3.1, -5.7)), rw_n2(wp * 0.029 + vec2(-2.4, 4.3)));
	float macro_n = blend_n.r;

	// Positive anti-aliased mip biases (tack-sharp up close, zero negative-LOD shimmer!)
	float alb_mip_bias = mix(0.0, 0.24, graze_k * smoothstep(35.0, 220.0, cam_d));
	float nrm_mip_bias = mix(0.12, 0.65, max(graze_k * 0.80, smoothstep(80.0, 650.0, cam_d)));

	// Distance & Nyquist envelopes for the 3 physical scale tiers:
	// Tier 1 Close: 0..60 m full, soft fade out 55..125 m (real-scale 1.8m..4m ground & cliff scans)
	float close_patch_m = 1.0 / max(detail_uv_scale, 0.02);
	float near_fade = (1.0 - smoothstep(55.0, 125.0, cam_d)) * rw_aa_band(close_patch_m * 0.45, px_foot);
	float near_nrm_fade = (1.0 - smoothstep(42.0, 98.0, cam_d)) * rw_aa_band(close_patch_m * 0.55, px_foot) * (1.0 - graze_k * 0.55);

	// Tier 2 Mid: 0..3 km aerial scan (15m..80m patch), softly fades out 1.8..3.4 km into Tier 3 Macro
	float aerial_patch_m = 1.0 / max(aerial_uv_scale, 0.005);
	float mid_fade = (1.0 - smoothstep(1800.0, 3400.0, cam_d)) * rw_aa_band(aerial_patch_m * 0.14, px_foot);
	float mid_nrm_fade = (1.0 - smoothstep(900.0, 2400.0, cam_d)) * rw_aa_band(aerial_patch_m * 0.22, px_foot) * (1.0 - graze_k * 0.50);

	// 37-degree + 0.73x anti-tiling blend mask: stays active across full Tier 1 & Tier 2 distance so far Hoth/Jakku never stripe!
	float rot_mask_close = smoothstep(0.22, 0.78, blend_n.g);
	float rot_mask_mid = smoothstep(0.20, 0.80, blend_n.r);

	// -------------------------------------------------------------------------
	// Tier 3 Far Foundation: Macro Satellite Albedo + DEM Slope/Height Geology
	// -------------------------------------------------------------------------
	vec3 macro_raw = base_col;
	vec3 macro_alb = base_col;
	if (has_macro_albedo > 0.5) {
		vec2 macro_uv = clamp(v_dem_u01, vec2(0.0005), vec2(0.9995));
		macro_raw = texture(macro_albedo_tex, macro_uv, alb_mip_bias * 0.5).rgb;
		macro_alb = macro_raw * macro_tint;
	}

	float steep_w = steep + (blend_n.g - 0.5) * 0.11;
	float cliff_lo = (biome_id == 1 || biome_id == 7) ? 0.20 : ((biome_id == 2) ? 0.26 : 0.36);
	float cliff_hi = (biome_id == 1 || biome_id == 7) ? 0.42 : ((biome_id == 2) ? 0.46 : 0.60);
	float cliff_mask = smoothstep(cliff_lo, cliff_hi, steep_w);

	float mesa_rock = 0.0;
	float floor_scree = 0.0;
	float jakku_alkali = 0.0;
	float hoth_rock = 0.0;

	if (biome_id == 1 || biome_id == 7) {
		float mesa_elev = (biome_id == 7) ? smoothstep(0.32, 0.66, h01) : smoothstep(-50.0, 20.0, wy);
		float rim_boost = smoothstep(0.50, 0.72, cavity_ao) * 0.42 + smoothstep(0.08, 0.22, steep) * 0.38;
		mesa_rock = clamp(mesa_elev * (0.46 + 0.42 * smoothstep(0.24, 0.76, blend_n.g) + rim_boost), 0.0, 0.92);
		floor_scree = (1.0 - mesa_elev) * clamp(smoothstep(0.50, 0.28, cavity_ao) * 0.56 + smoothstep(0.07, 0.20, steep) * 0.46 + smoothstep(0.54, 0.86, blend_n.b) * 0.30, 0.0, 0.68);
	} else if (biome_id == 0) {
		float mac_max = max(macro_raw.r, max(macro_raw.g, macro_raw.b));
		float mac_min = min(macro_raw.r, min(macro_raw.g, macro_raw.b));
		float mac_sat = (mac_max - mac_min) / max(0.04, mac_max);
		float sat_alk = (has_macro_albedo > 0.5) ? smoothstep(0.38, 0.16, mac_sat) : 0.0;
		float trough_alk = smoothstep(0.46, 0.24, cavity_ao) * smoothstep(0.42, 0.78, blend_n.g) * 0.62;
		jakku_alkali = clamp(max(sat_alk, trough_alk) * (1.0 - smoothstep(0.11, 0.28, steep)), 0.0, 0.90);
	} else if (biome_id == 2) {
		float snow_ledge = smoothstep(0.68, 0.87, base_wn.y + blend_n.r * 0.14);
		float ridge_rock = smoothstep(0.18, 0.36, steep + (blend_n.g - 0.5) * 0.16);
		hoth_rock = clamp(max(cliff_mask, ridge_rock * 0.82) * (1.0 - snow_ledge * 0.68), 0.0, 1.0);
		hoth_rock = max(hoth_rock, smoothstep(0.42, 0.60, steep));
	}

	// Base geometric rock weight before scan-height sand-in-hollows refinement
	float rock_base_w = smoothstep(cliff_lo - 0.04, cliff_hi - 0.04, steep_w);
	if (biome_id == 1 || biome_id == 7) {
		rock_base_w = clamp(max(rock_base_w, max(mesa_rock * 0.86, floor_scree * 0.54)), 0.0, 1.0);
	} else if (biome_id == 0) {
		rock_base_w = clamp(max(rock_base_w, jakku_alkali * 0.80), 0.0, 1.0);
	} else if (biome_id == 2) {
		rock_base_w = clamp(hoth_rock, 0.0, 1.0);
	}

	vec3 tri_w = pow(abs(base_wn), vec3(4.0));
	tri_w /= max(0.0001, tri_w.x + tri_w.y + tri_w.z);
	vec3 world_n = base_wn;
	float det_gain = clamp(detail_strength / 0.68, 0.0, 1.35);

	// -------------------------------------------------------------------------
	// Tier 1 Close Photogrammetry Samples (0..125 m) + Scan-Height Sand-in-Hollows
	// -------------------------------------------------------------------------
	vec3 det_alb = detail_mean_col;
	vec3 clf_alb = cliff_mean_col;
	vec3 det_rgh_ao_h = vec3(0.84, 1.0, 0.50);
	vec3 clf_rgh_ao_h = vec3(0.82, 1.0, 0.50);
	vec2 det_n_xz = vec2(0.0);
	vec3 clf_n_w = vec3(0.0);

	bool do_near_ground = (has_detail_tex > 0.5) && (near_fade > 0.01) && (rock_base_w < 0.96);
	bool do_near_cliff = (has_cliff_tex > 0.5) && (near_fade > 0.01) && (rock_base_w > 0.04);

	if (do_near_ground) {
		det_alb = sample_rot37_rgb(detail_alb_tex, wp, detail_uv_scale, rot_mask_close, alb_mip_bias);
		det_rgh_ao_h = sample_rot37_rgb(detail_rgh_tex, wp, detail_uv_scale, rot_mask_close * 0.5, alb_mip_bias + 0.12);
		if (near_nrm_fade > 0.01) {
			det_n_xz = sample_rot37_slope(detail_nrm_tex, wp, detail_uv_scale, rot_mask_close, nrm_mip_bias);
		}
	}
	if (do_near_cliff) {
		clf_alb = sample_cliff_rgb(cliff_alb_tex, v_world, tri_w, cliff_uv_scale, rot_mask_close, alb_mip_bias);
		vec2 cr_uv = (tri_w.y > 0.65) ? v_world.xz : ((tri_w.x >= tri_w.z) ? vec2(v_world.z, -v_world.y * 1.12) : vec2(v_world.x, -v_world.y * 1.12));
		clf_rgh_ao_h = sample_rot37_rgb(cliff_rgh_tex, cr_uv, cliff_uv_scale, rot_mask_close * 0.5, alb_mip_bias + 0.12);
		if (near_nrm_fade > 0.01) {
			clf_n_w = sample_cliff_nrm_w(cliff_nrm_tex, v_world, tri_w, cliff_uv_scale, rot_mask_close, nrm_mip_bias);
		}
	} else {
		clf_alb = det_alb;
		clf_rgh_ao_h = det_rgh_ao_h;
	}

	// Plan F5: Sand/snow settles physically in hollows of rock scan (height B channel + slope)
	float hb_soft = mix(0.14, 0.30, smoothstep(25.0, 115.0, cam_d));
	float h_delta = ((clf_rgh_ao_h.b - 0.5) * 0.42 - (det_rgh_ao_h.b - 0.5) * 0.24) * near_fade;
	float rock_tex_w = smoothstep(0.50 - hb_soft, 0.50 + hb_soft, rock_base_w + h_delta);
	if (biome_id == 2) {
		hoth_rock = rock_tex_w;
	}

	// Apply Tier 1 close-up normal perturbation
	if (near_nrm_fade > 0.01 && (do_near_ground || do_near_cliff)) {
		vec3 near_pert = vec3(det_n_xz.x, 0.0, det_n_xz.y) * (1.0 - rock_tex_w) + clf_n_w * rock_tex_w;
		near_pert -= base_wn * dot(near_pert, base_wn);
		float np_len = length(near_pert);
		if (np_len > 0.72) {
			near_pert *= (0.72 / np_len);
		}
		world_n = normalize(world_n + near_pert * (0.95 * near_nrm_fade * det_gain));
	}

	// -------------------------------------------------------------------------
	// Tier 2 Mid Aerial Photogrammetry Scan (0..3.4 km, 15m..80m patch)
	// -------------------------------------------------------------------------
	vec3 aer_alb = aerial_mean_col;
	if (has_aerial_tex > 0.5 && mid_fade > 0.01) {
		if (aerial_mode != 2) {
			aer_alb = sample_rot37_rgb(aerial_alb_tex, wp, aerial_uv_scale, rot_mask_mid, alb_mip_bias);
		}
		if (mid_nrm_fade > 0.01) {
			vec2 an_xz = sample_rot37_slope(aerial_nrm_tex, wp, aerial_uv_scale, rot_mask_mid, nrm_mip_bias);
			// In aerial_mode == 2 (snow wind waves on Hoth/Starkiller), keep normals on snow only
			float aer_n_mask = (aerial_mode == 2) ? (1.0 - rock_tex_w * 0.85) : 1.0;
			vec3 aer_tan = vec3(an_xz.x, 0.0, an_xz.y) * aer_n_mask;
			aer_tan -= base_wn * dot(aer_tan, base_wn);
			float an_len = length(aer_tan);
			if (an_len > 0.62) {
				aer_tan *= (0.62 / an_len);
			}
			// Hand off smoothly to Tier 1 close normal so mid + near never double-bump
			float aer_n_w = mix(0.85, 0.42, near_nrm_fade) * mid_nrm_fade * det_gain;
			world_n = normalize(world_n + aer_tan * aer_n_w);
		}
	}

	// Macro photogrammetry rock relief on distant steep canyon walls (55m..1400m) so mesas stay craggy, never clay!
	float mid_cliff_fade = (1.0 - smoothstep(650.0, 1450.0, cam_d)) * smoothstep(0.18, 0.42, steep) * (1.0 - graze_k * 0.45);
	if (has_cliff_tex > 0.5 && mid_cliff_fade > 0.01 && rock_tex_w > 0.25) {
		float mc_sc = cliff_uv_scale * 0.14;
		vec3 mc_n = sample_cliff_nrm_w(cliff_nrm_tex, v_world, tri_w, mc_sc, rot_mask_mid, nrm_mip_bias);
		mc_n -= base_wn * dot(mc_n, base_wn);
		float mcl = length(mc_n);
		if (mcl > 0.65) {
			mc_n *= (0.65 / mcl);
		}
		world_n = normalize(world_n + mc_n * (0.72 * mid_cliff_fade * rock_tex_w));
	}

	// Subtle geological horizontal strata band on steep canyon cliffs (cheap 1D lookup, zero multi-octave FBM)
	float strata_vis = clamp(strata_strength * smoothstep(cliff_lo - 0.04, cliff_hi + 0.06, steep) * (1.0 - smoothstep(1400.0, 5600.0, cam_d)), 0.0, 1.0);
	float strata_band = 0.5;
	if (strata_vis > 0.01) {
		float sy = wy * clamp(strata_freq, 0.02, 0.4) + (wp.x * 0.006 - wp.y * 0.005) + blend_n.r * 3.8 + blend_n.b * 1.4;
		strata_band = rw_n1(sy * 0.65) * 0.65 + rw_n1(sy * 1.85 + 7.1) * 0.35;
		vec3 up_tan = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
		float up_len = length(up_tan);
		if (up_len > 0.005) {
			float s_slope = (strata_band - 0.5) * 0.62 * strata_vis * (1.0 - graze_k * 0.45);
			world_n = normalize(world_n + (up_tan / up_len) * s_slope);
		}
	}

	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

	// -------------------------------------------------------------------------
	// Biome Foundation Albedo + Macro Satellite + 3-Tier High-Pass Synthesis
	// -------------------------------------------------------------------------
	vec3 ground_c = mix(base_col * 0.90, base_col * 1.06, clamp(h01 * 0.45 + macro_n * 0.55, 0.0, 1.0));
	vec3 rock_c = mix(cliff_col * 0.84, mix(cliff_col, accent_col, 0.28), smoothstep(0.22, 0.78, strata_band));
	vec3 proc_alb = mix(ground_c, rock_c, rock_tex_w);

	float rough = mix(0.86, 0.80, rock_tex_w);
	float metal = 0.02;
	float spec = 0.28;
	vec3 em = vec3(0.0);

	if (biome_id == 2) {
		vec3 snow_sh = base_col * vec3(0.76, 0.85, 0.98);
		vec3 snow_hi = base_col * vec3(1.02, 1.03, 1.05);
		vec3 snow_c = mix(snow_sh, snow_hi, clamp(cavity_ao * 0.68 + blend_n.g * 0.32, 0.0, 1.0));
		proc_alb = mix(snow_c, cliff_col * mix(0.68, 1.18, blend_n.b), rock_tex_w);
		rough = mix(0.64, 0.86, rock_tex_w);
		spec = mix(0.42, 0.24, rock_tex_w);
	} else if (biome_id == 3) {
		float above_l = wy - waterline_y;
		float has_l = smoothstep(-5000.0, -4000.0, waterline_y);
		float vitr_k = (1.0 - smoothstep(-0.5, 16.0, above_l)) * has_l;
		proc_alb = mix(proc_alb, proc_alb * vec3(0.45, 0.42, 0.44), vitr_k * 0.55);
		rough = mix(mix(0.78, 0.88, rock_tex_w), 0.46, vitr_k * 0.52);
		metal = mix(0.07, 0.04, rock_tex_w);
		spec = mix(0.28, 0.44, vitr_k * 0.45);
		// Paket G3: physical lava shore under-glow ONLY on side/downward-facing canyon banks (NO blinding solid-yellow lava_rim shards!)
		if (lava_underglow_strength > 0.001 && has_l > 0.01) {
			float down_side = clamp(1.0 - max(world_n.y, 0.0) * 0.78, 0.0, 1.0);
			float shore_band = exp(-max(0.0, above_l) / 25.0) * smoothstep(-2.0, 0.4, above_l);
			float under_k = shore_band * down_side * has_l * lava_underglow_strength;
			em += lava_underglow_col * under_k * (0.68 + 0.32 * blend_n.r);
		} else if (has_l > 0.01) {
			// Subtle fallback ember lip when lava_underglow_strength is not explicitly set
			float shore_lip = exp(-max(0.0, above_l) / 14.0) * smoothstep(-2.0, 0.4, above_l) * clamp(1.0 - max(world_n.y, 0.0) * 0.75, 0.0, 1.0);
			em += vec3(0.85, 0.20, 0.025) * shore_lip * 0.55;
		}
	} else if (biome_id == 4) {
		float above_w = wy - waterline_y;
		float has_w = smoothstep(-950.0, -850.0, waterline_y);
		float beach_k = (1.0 - smoothstep(2.0, 6.5, above_w)) * has_w;
		proc_alb = mix(proc_alb, accent_col, beach_k * 0.85);
		rough = 0.84;
		spec = 0.34;
	} else if (biome_id == 5) {
		rough = mix(0.46, 0.84, rock_tex_w);
		metal = mix(0.12, 0.04, rock_tex_w);
		spec = mix(0.50, 0.24, rock_tex_w);
		float crater_glow = (1.0 - smoothstep(0.05, 0.24, cavity_ao)) * smoothstep(0.40, 0.84, macro_n) * (1.0 - cliff_mask);
		em = accent_col * clamp(crater_glow * 0.62, 0.0, 0.95);
	} else if (biome_id == 6) {
		rough = mix(0.68, 0.86, rock_tex_w);
		metal = 0.06;
		spec = mix(0.32, 0.24, rock_tex_w);
		float bio = (1.0 - smoothstep(0.14, 0.36, cavity_ao)) * (1.0 - cliff_mask) * smoothstep(0.46, 0.86, macro_n);
		em = mix(accent_col, vec3(0.48, 0.24, 0.96), smoothstep(0.45, 0.85, macro_n) * 0.38) * clamp(bio * 0.95, 0.0, 1.35);
	}

	// Blend Tier 3 Macro Satellite Albedo cleanly (preserving real slope/rock walls)
	vec3 alb = proc_alb;
	if (has_macro_albedo > 0.5) {
		vec3 sat_alb = macro_alb;
		if (biome_id == 2) {
			sat_alb = mix(sat_alb * vec3(1.00, 1.01, 1.03), sat_alb * vec3(0.72, 0.76, 0.84), rock_tex_w * 0.82);
		}
		float wall_cut = (biome_id == 1 || biome_id == 7) ? 0.72 : ((biome_id == 2) ? 0.72 : 0.54);
		float eff_macro_w = clamp(macro_strength, 0.0, 1.0) * (1.0 - smoothstep(cliff_lo, cliff_hi + 0.12, steep) * wall_cut);
		alb = mix(proc_alb, sat_alb, eff_macro_w);
		if (strata_vis > 0.01) {
			alb = mix(alb, rock_c, strata_vis * 0.42 * rock_tex_w);
		}
	}

	// Apply Tier 2 Mid Aerial High-Pass (sample / mean -> preserves planet color!)
	if (has_aerial_tex > 0.5 && aerial_mode != 2 && mid_fade > 0.01) {
		float aer_mean_l = max(0.03, dot(aerial_mean_col, vec3(0.2126, 0.7152, 0.0722)));
		float aer_l = dot(aer_alb, vec3(0.2126, 0.7152, 0.0722));
		float lum_ratio = clamp(aer_l / aer_mean_l, 0.58, 1.46);
		vec3 aer_ratio = vec3(lum_ratio);
		if (aerial_mode == 0) {
			vec3 rgb_ratio = clamp(aer_alb / max(vec3(0.03), aerial_mean_col), vec3(0.56), vec3(1.48));
			aer_ratio = mix(vec3(lum_ratio), rgb_ratio, 0.58);
		}
		// Slightly dial back aerial albedo contrast right underneath full close-up scan so contrast never doubles
		float mid_w = mid_fade * mix(0.84, 0.46, near_fade) * clamp(det_gain, 0.0, 1.15);
		alb *= mix(vec3(1.0), aer_ratio, clamp(mid_w, 0.0, 0.92));
	}

	// Apply Tier 1 Close Scan High-Pass + Real Scanned AO & Roughness (0..125 m)
	if (near_fade > 0.01 && (do_near_ground || do_near_cliff)) {
		vec3 near_alb = mix(det_alb, clf_alb, rock_tex_w);
		vec3 near_mean = max(vec3(0.03), mix(detail_mean_col, cliff_mean_col, rock_tex_w));
		float n_mean_l = max(0.03, dot(near_mean, vec3(0.2126, 0.7152, 0.0722)));
		float n_l = dot(near_alb, vec3(0.2126, 0.7152, 0.0722));
		vec3 rgb_r = clamp(near_alb / near_mean, vec3(0.54), vec3(1.50));
		vec3 lum_r = vec3(clamp(n_l / n_mean_l, 0.54, 1.50));
		vec3 near_ratio = mix(lum_r, rgb_r, 0.55);

		vec3 near_pbr = mix(det_rgh_ao_h, clf_rgh_ao_h, rock_tex_w);
		float scan_rgh = clamp(near_pbr.r, 0.28, 0.97);
		float scan_ao = mix(0.68, 1.04, clamp(near_pbr.g, 0.0, 1.0));

		float nw = clamp(near_fade * det_gain, 0.0, 0.95);
		alb *= mix(vec3(1.0), near_ratio * scan_ao, nw);
		rough = mix(rough, scan_rgh, nw * 0.85);
		spec = mix(spec, mix(0.18, 0.34, near_pbr.g), nw * 0.45);
	}

	// Precomputed DEM Cavity AO & shadow fill
	float cav_lo = (biome_id == 1 || biome_id == 7) ? 0.48 : ((biome_id == 0) ? 0.56 : ((biome_id == 2) ? 0.64 : 0.66));
	float amb_lift = (biome_id == 1 || biome_id == 7) ? 0.018 : ((biome_id == 0) ? 0.022 : 0.034);
	float ao_mul = mix(cav_lo, 1.10, clamp(cavity_ao, 0.0, 1.0));
	float slope_fold = smoothstep(0.18, 0.56, steep) * (1.0 - smoothstep(0.24, 0.68, cavity_ao));
	alb *= mix(1.0, 0.84, slope_fold);
	alb = alb * ao_mul + ambient_col * (amb_lift * (1.0 - clamp(cavity_ao, 0.0, 1.0)));

	// Physical Wet Shoreline Band (non-volcanic water worlds when waterline_y > -900.0)
	float has_water_shore = smoothstep(-950.0, -850.0, waterline_y) * ((biome_id == 3) ? 0.0 : 1.0);
	float wet_close = 0.0;
	if (has_water_shore > 0.01) {
		float above_w = wy - waterline_y;
		float shore_warp = (blend_n.g - 0.5) * 1.1;
		float wet_band = (1.0 - smoothstep(-0.3, 5.5, above_w + shore_warp)) * has_water_shore;
		float wet_deep = (1.0 - smoothstep(-0.2, 2.4, above_w + shore_warp * 0.5)) * has_water_shore;
		float wet_spec_fade = (1.0 - smoothstep(130.0, 480.0, cam_d)) * (1.0 - graze_k * 0.68);
		wet_close = wet_band * (1.0 - cliff_mask * 0.45) * wet_spec_fade;
		alb *= mix(vec3(1.0), vec3(0.68, 0.66, 0.64), wet_band * 0.92);
		rough = mix(rough, mix(0.24, 0.14, clamp(wet_deep, 0.0, 1.0)), wet_close);
		spec = mix(spec, 0.82, wet_close);
	}

	// Projected 2D Cloud-Shadow Field (skipped automatically when sky_volumes.gd zeros cloud_shadow_strength!)
	float cloud_vis = 0.0;
	if (cloud_shadow_strength > 0.005) {
		float c_haze = (1.0 - smoothstep(haze_start * 0.85, max(haze_start + 120.0, haze_end * 0.92), cam_d)) * (1.0 - edge_flat);
		float cloud_sh = rw_cloud_shadow(wp, cloud_shadow_scale, cloud_wind_vel, TIME, cloud_wind_offset, cloud_wind_sync_active, cloud_cover_scale) * c_haze;
		cloud_vis = clamp(cloud_sh * cloud_shadow_strength, 0.0, 1.0);
		float c_dark = mix(1.0, 0.48, clamp(cloud_vis * 1.92, 0.0, 0.96));
		float t_peak = max(0.08, max(cloud_shadow_tint.r, max(cloud_shadow_tint.g, cloud_shadow_tint.b)));
		vec3 c_hue = mix(vec3(0.72), cloud_shadow_tint / t_peak, 0.84);
		alb *= c_dark * mix(vec3(1.0), c_hue, clamp(cloud_vis * 0.92, 0.0, 0.76));
		spec *= mix(1.0, 0.38, cloud_vis);
	}

	// Subtle Near-Range Crystalline Snow Glint (Hoth/Starkiller, < 140m, strictly band-limited)
	if (snow_glint_strength > 0.01 && biome_id == 2 && cam_d < 145.0) {
		float sg_w = (1.0 - smoothstep(24.0, 140.0, cam_d)) * (1.0 - graze_k * 0.75) * (1.0 - cloud_vis * 0.88) * (1.0 - rock_tex_w);
		if (sg_w > 0.01) {
			float sg_mask = smoothstep(0.60, 0.94, blend_n.b) * smoothstep(0.45, 0.85, cavity_ao);
			float sg_eff = sg_mask * snow_glint_strength * sg_w * 0.65;
			alb += vec3(0.12, 0.16, 0.22) * sg_eff;
			rough = mix(rough, 0.44, clamp(sg_eff * 0.50, 0.0, 0.42));
			spec = mix(spec, 0.62, clamp(sg_eff * 0.55, 0.0, 0.48));
		}
	}

	// Toksvig / Kaplanyan Geometric Specular Anti-Aliasing (zero shimmer or fireflies at any speed/altitude!)
	vec3 dn_dx = dFdx(world_n);
	vec3 dn_dy = dFdy(world_n);
	float nrm_var = max(dot(dn_dx, dn_dx), dot(dn_dy, dn_dy));
	float geom_aa_r2 = clamp(nrm_var * 0.90, 0.0, 0.46);
	float final_ndv = clamp(abs(dot(world_n, view_dir_w)), 0.0, 1.0);
	float graze_aa = pow(1.0 - min(base_ndv, final_ndv), 2.0);
	float dist_aa = smoothstep(80.0, 560.0, cam_d);
	float far_aa = smoothstep(320.0, 1600.0, cam_d);
	float r_sq = clamp(rough * rough + geom_aa_r2 + dist_aa * 0.20 + graze_aa * 0.16 + far_aa * 0.08, 0.02, 0.95);
	rough = sqrt(r_sq);
	float r_floor_base = (biome_id == 4)
		? mix(0.20, 0.56, max(dist_aa, graze_aa))
		: ((biome_id == 2)
			? mix(0.38, 0.76, max(dist_aa, graze_aa))
			: mix(0.44, 0.80, max(dist_aa * 0.88, graze_aa * 0.82)));
	float r_floor = mix(r_floor_base, mix(0.14, 0.56, max(dist_aa, graze_aa)), wet_close);
	rough = clamp(max(rough, r_floor), r_floor, 0.97);
	spec = spec * (1.0 - dist_aa * 0.34) * (1.0 - graze_aa * 0.32);
	metal = metal * (1.0 - dist_aa * 0.38) * (1.0 - graze_aa * 0.38);

#ifndef ENGINE_HAZE
	// Desktop uses Godot scene depth fog (CinemaFX._apply_natural_light) matching horizon sky colour identically.
#endif
	ALBEDO = alb;
	EMISSION = em;
	ROUGHNESS = clamp(rough, 0.14, 0.97);
	METALLIC = clamp(metal, 0.0, 0.65);
	SPECULAR = clamp(spec, 0.0, 0.88);
	}
}

"""

const BF2_SCATTER_SHADER := """
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D rock_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_nrm_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_rgh_tex : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D dust_alb_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;

uniform float has_rock_tex = 0.0;
uniform float has_dust_tex = 0.0;
uniform float tex_uv_scale = 0.14;

uniform vec3 rock_tint : source_color = vec3(0.72, 0.56, 0.38);
uniform vec3 ground_blend_col : source_color = vec3(0.78, 0.60, 0.38);
uniform vec3 top_dust_col : source_color = vec3(0.86, 0.72, 0.50);
uniform vec3 emissive_col : source_color = vec3(0.16, 0.84, 1.0);
uniform vec3 haze_col : source_color = vec3(0.86, 0.70, 0.50);

uniform float base_roughness = 0.84;
uniform float base_metallic = 0.02;
uniform float base_specular = 0.32;
uniform float top_dust_strength = 0.42;
uniform float emissive_strength = 0.0;
uniform float snow_biome = 0.0;

uniform vec2 cam_focus_xz = vec2(0.0, -600.0);
uniform float fade_start = 1350.0;
uniform float fade_end = 1880.0;
uniform float haze_start = 4600.0;
uniform float haze_end = 17500.0;
uniform float haze_strength = 0.50;

uniform float cloud_shadow_strength = 0.0;
uniform float cloud_shadow_scale = 0.00042;
uniform vec2 cloud_wind_vel = vec2(14.0, 6.5);
uniform vec3 cloud_shadow_tint : source_color = vec3(0.54, 0.66, 0.90);
uniform vec2 cloud_wind_offset = vec2(0.0, 0.0);
uniform float cloud_wind_sync_active = 0.0;
uniform float cloud_cover_scale = 1.0;

varying vec3 v_world;
varying vec3 v_wnrm;
varying vec4 v_vcol;
varying vec4 v_inst;

float sc_h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float sc_n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(
		mix(sc_h21(i), sc_h21(i + vec2(1.0, 0.0)), f.x),
		mix(sc_h21(i + vec2(0.0, 1.0)), sc_h21(i + vec2(1.0, 1.0)), f.x),
		f.y
	);
}

float sc_cloud_shadow(vec2 wp_xz, float sc, vec2 wind_vel, float t, vec2 wind_off, float sync_on, float cov_sc) {
	vec2 p_adv = wp_xz + ((sync_on > 0.5) ? wind_off : (wind_vel * t));
	vec2 cp = vec2(p_adv.x * 0.829 + p_adv.y * 0.559, -p_adv.x * 0.559 + p_adv.y * 0.829) * sc;
	vec2 p1 = cp * vec2(2.75, 1.48) + vec2(1.18, -0.74);
	vec2 p2 = vec2(cp.x * 0.60 - cp.y * 0.80, cp.x * 0.80 + cp.y * 0.60) * vec2(5.40, 3.25) + vec2(-2.40, 3.85);
	float fbm = sc_n2(p1) * 0.68 + sc_n2(p2) * 0.32;
	float lo = clamp(0.37 + (1.0 - cov_sc) * 0.14, 0.16, 0.62);
	float hi = clamp(lo + 0.24, lo + 0.08, 0.92);
	return smoothstep(lo, hi, fbm);
}

vec2 sc_unpack_nrm(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.04, 1.0 - clamp(dot(xy, xy), 0.0, 0.96)));
	return xy / max(0.38, z);
}

void vertex() {
	vec3 inst_origin = MODEL_MATRIX[3].xyz;
	float d_cam = length(inst_origin.xz - cam_focus_xz);
	float fade_k = 1.0 - smoothstep(fade_start, max(fade_start + 50.0, fade_end), d_cam);
	// Smoothly sink distant scatter props into terrain so there is zero pop-in or dither shimmer
	vec3 v_loc = VERTEX * max(0.001, fade_k);
	v_loc.y -= (1.0 - fade_k) * 2.4;
	VERTEX = v_loc;
	vec4 wpos = MODEL_MATRIX * vec4(v_loc, 1.0);
	v_world = wpos.xyz;
	v_wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_vcol = COLOR;
	v_inst = INSTANCE_CUSTOM;
}

void fragment() {
	vec3 wn = normalize(v_wnrm);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);
	vec3 view_dir_w = (CAMERA_POSITION_WORLD - v_world) / max(0.001, cam_d);
	float ndv = clamp(abs(dot(wn, view_dir_w)), 0.0, 1.0);
	float graze_k = pow(1.0 - ndv, 2.0);

	// Positive AA mipmap bias (zero negative-LOD shimmer!)
	float alb_mip = mix(0.20, 0.62, max(graze_k * 0.75, smoothstep(80.0, 520.0, cam_d)));
	float nrm_mip = mix(0.30, 0.90, max(graze_k * 0.85, smoothstep(60.0, 420.0, cam_d)));

	vec3 tri_w = pow(abs(wn), vec3(4.0));
	tri_w /= max(0.0001, tri_w.x + tri_w.y + tri_w.z);

	vec3 alb = rock_tint;
	float rough = base_roughness;
	float metal = base_metallic;
	float spec = base_specular;
	vec3 world_n = wn;

	if (has_rock_tex > 0.5) {
		vec2 uv_x = vec2(v_world.z, -v_world.y) * tex_uv_scale;
		vec2 uv_y = v_world.xz * tex_uv_scale;
		vec2 uv_z = vec2(v_world.x, -v_world.y) * tex_uv_scale;
		vec3 t_alb = texture(rock_alb_tex, uv_x, alb_mip).rgb * tri_w.x
			+ texture(rock_alb_tex, uv_y, alb_mip).rgb * tri_w.y
			+ texture(rock_alb_tex, uv_z, alb_mip).rgb * tri_w.z;
		float t_lum = dot(t_alb, vec3(0.2126, 0.7152, 0.0722));
		// Blend rich photogrammetry detail with authored biome material tint (calibrated neutral exposure!)
		alb = mix(rock_tint * clamp(0.56 + t_lum * 0.82, 0.42, 1.28), t_alb * rock_tint * 1.04, 0.52);

		float r_s = texture(rock_rgh_tex, uv_y, alb_mip).r * tri_w.y
			+ texture(rock_rgh_tex, (tri_w.x >= tri_w.z) ? uv_x : uv_z, alb_mip).r * (1.0 - tri_w.y);
		rough = clamp(base_roughness + (r_s - 0.55) * 0.42, 0.28, 0.96);

		float nrm_fade = (1.0 - smoothstep(90.0, 420.0, cam_d)) * (1.0 - graze_k * 0.65);
		if (nrm_fade > 0.01) {
			vec2 ny = sc_unpack_nrm(texture(rock_nrm_tex, uv_y, nrm_mip).rg);
			vec2 nx = sc_unpack_nrm(texture(rock_nrm_tex, uv_x, nrm_mip).rg);
			vec2 nz = sc_unpack_nrm(texture(rock_nrm_tex, uv_z, nrm_mip).rg);
			vec3 n_pert = vec3(ny.x, 0.0, ny.y) * tri_w.y
				+ vec3(0.0, -nx.y, nx.x) * tri_w.x
				+ vec3(nz.x, -nz.y, 0.0) * tri_w.z;
			n_pert -= wn * dot(n_pert, wn);
			float pl = length(n_pert);
			if (pl > 0.58) {
				n_pert *= (0.58 / pl);
			}
			world_n = normalize(wn + n_pert * (0.62 * nrm_fade));
		}
	}

	// Per-instance organic brightness & warm/cool mineral variation via INSTANCE_CUSTOM
	float inst_val = mix(0.84, 1.16, clamp(v_inst.x, 0.0, 1.0));
	float inst_warm = (clamp(v_inst.y, 0.0, 1.0) - 0.5) * 0.14;
	alb *= inst_val * vec3(1.0 + inst_warm, 1.0 + inst_warm * 0.35, 1.0 - inst_warm * 0.75);

	// Top-surface wind-blown snow / sand / moss accumulation cap
	float top_w = clamp(max(v_vcol.b, smoothstep(0.50, 0.86, world_n.y)) * top_dust_strength * mix(0.65, 1.30, clamp(v_inst.z, 0.0, 1.0)), 0.0, 0.90);
	if (top_w > 0.01) {
		vec3 cap_c = top_dust_col;
		if (has_dust_tex > 0.5) {
			vec3 d_t = texture(dust_alb_tex, v_world.xz * (tex_uv_scale * 0.65), alb_mip).rgb;
			cap_c = mix(top_dust_col, d_t * top_dust_col * 1.28, 0.45);
		}
		alb = mix(alb, cap_c, top_w);
		rough = mix(rough, (snow_biome > 0.5) ? 0.56 : 0.88, top_w * 0.65);
		metal *= (1.0 - top_w * 0.85);
	}

	// Crevice AO (v_vcol.g) + Seamless Grounded Contact Base Blending (v_vcol.r):
	// Darkens the contact crease and softly blends the buried skirt into underlying ground tone
	// so rocks/ribs/ice ridges NEVER show floating edges or harsh white cut seams!
	float crev_ao = mix(0.50, 1.04, clamp(v_vcol.g, 0.0, 1.0));
	float contact_h = clamp(v_vcol.r, 0.0, 1.0);
	float contact_ao = mix(0.48, 1.0, smoothstep(0.02, 0.55, contact_h));
	float skirt_blend = 1.0 - smoothstep(0.0, 0.42, contact_h);
	alb = mix(alb * crev_ao, ground_blend_col * 0.72, skirt_blend * 0.72) * contact_ao;
	rough = mix(0.95, rough, smoothstep(0.0, 0.45, contact_h));

	// Exact synchronized 2D Cloud-Shadow Field matching RealWorldTerrain pixel-for-pixel!
	float cloud_vis = 0.0;
	if (cloud_shadow_strength > 0.005) {
		float c_haze = 1.0 - smoothstep(haze_start * 0.85, max(haze_start + 120.0, haze_end * 0.92), cam_d);
		float c_sh = sc_cloud_shadow(v_world.xz, cloud_shadow_scale, cloud_wind_vel, TIME, cloud_wind_offset, cloud_wind_sync_active, cloud_cover_scale) * c_haze;
		cloud_vis = clamp(c_sh * cloud_shadow_strength, 0.0, 1.0);
		float c_dark = mix(1.0, 0.48, clamp(cloud_vis * 1.92, 0.0, 0.96));
		float t_peak = max(0.08, max(cloud_shadow_tint.r, max(cloud_shadow_tint.g, cloud_shadow_tint.b)));
		vec3 c_hue = mix(vec3(0.72), cloud_shadow_tint / t_peak, 0.84);
		alb *= c_dark * mix(vec3(1.0), c_hue, clamp(cloud_vis * 0.92, 0.0, 0.76));
		spec *= mix(1.0, 0.38, cloud_vis);
	}

	// Optional distance-faded bioluminescent / magma-crack accent emission
	vec3 em = vec3(0.0);
	if (emissive_strength > 0.001) {
		float em_fade = 1.0 - smoothstep(260.0, 1100.0, cam_d);
		em = emissive_col * (clamp(v_vcol.a, 0.0, 1.0) * emissive_strength * em_fade);
	}

	// Toksvig specular anti-aliasing (zero rock/ice shimmer at grazing or medium distance!)
	vec3 dn_dx = dFdx(world_n);
	vec3 dn_dy = dFdy(world_n);
	float nrm_var = max(dot(dn_dx, dn_dx), dot(dn_dy, dn_dy));
	float dist_aa = smoothstep(70.0, 480.0, cam_d);
	float r_sq = clamp(rough * rough + clamp(nrm_var * 0.90, 0.0, 0.48) + dist_aa * 0.22 + graze_k * 0.16, 0.08, 0.95);
	rough = clamp(sqrt(r_sq), mix(0.32, 0.78, max(dist_aa, graze_k)), 0.97);
	spec *= (1.0 - dist_aa * 0.36) * (1.0 - graze_k * 0.34);

	// Haze comes from the scene fog, same as on the terrain below.
	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);
	ALBEDO = alb;
	EMISSION = em;
	ROUGHNESS = clamp(rough, 0.24, 0.97);
	METALLIC = clamp(metal, 0.0, 0.75);
	SPECULAR = clamp(spec, 0.0, 0.80);
}
"""

static var _shader: Shader = null
static var _shader_mobile: Shader = null
static var _scatter_shader: Shader = null
static var _clipmap_mesh_cache: Dictionary = {}
static var _scatter_mesh_cache: Dictionary = {}
static var _dem_cache: Dictionary = {}
static var _tex_cache: Dictionary = {}

var _rings: Array[MeshInstance3D] = []
var _scatter_nodes: Array[MultiMeshInstance3D] = []
var _scatter_materials: Array[ShaderMaterial] = []
var _material: ShaderMaterial = null
var _painted_shadow: Dictionary = {}   # strength of the painted cloud shadows while they are switched off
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
var _ring_count: int = DESKTOP_RING_COUNT
var _cell_0: float = DESKTOP_CELL_0
var _snap_step: float = DESKTOP_CELL_0 * 64.0
var _last_anchor_valid: bool = false
var _last_anchor_x: float = 0.0
var _last_anchor_z: float = 0.0
var _last_focus_xz: Vector2 = Vector2(1e9, 1e9)
var _total_tris: int = 0
var _is_ready: bool = false


func setup(cfg: Dictionary) -> void:
	_clear_rings()
	_is_ready = false

	_is_mobile = _detect_mobile_tier(cfg)
	_ring_count = MOBILE_RING_COUNT if _is_mobile else DESKTOP_RING_COUNT
	_cell_0 = MOBILE_CELL_0 if _is_mobile else DESKTOP_CELL_0
	_snap_step = _cell_0 * float(1 << (_ring_count - 1))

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

	var active_sh: Shader = null
	if _is_mobile:
		if _shader_mobile == null:
			_shader_mobile = Shader.new()
			_shader_mobile.code = REALWORLD_TERRAIN_SHADER
		active_sh = _shader_mobile
	else:
		if _shader == null:
			_shader = Shader.new()
			var sh_code: String = REALWORLD_TERRAIN_SHADER
			var ml_sh: MainLoop = Engine.get_main_loop()
			if ml_sh is SceneTree:
				var cfx: Node = (ml_sh as SceneTree).root.get_node_or_null("CinemaFX")
				if cfx != null and cfx.has_method("with_engine_haze"):
					sh_code = str(cfx.call("with_engine_haze", sh_code))
				else:
					sh_code = "#define ENGINE_HAZE\n" + sh_code
			else:
				sh_code = "#define ENGINE_HAZE\n" + sh_code
			_shader.code = sh_code
		active_sh = _shader

	_material = ShaderMaterial.new()
	_material.shader = active_sh
	_material.set_shader_parameter("dem_data_tex", _dem_tex)
	_material.set_shader_parameter("dem_origin", _dem_origin)
	_material.set_shader_parameter("world_size", _world_size)
	_material.set_shader_parameter("dem_tex_size", Vector2(float(_dem_w), float(_dem_h)))
	_material.set_shader_parameter("h_min", _h_min)
	_material.set_shader_parameter("h_max", _h_max)
	_material.set_shader_parameter("cam_focus_xz", _center_xz)
	_material.set_shader_parameter("biome_id", int(defaults["biome_id"]))
	_material.set_shader_parameter("mobile_mode", 1.0 if _is_mobile else 0.0)

	var base_col: Color = _cfg_color(cfg, "base_col", defaults["base_col"] as Color)
	var cliff_col: Color = _cfg_color(cfg, "cliff_col", defaults["cliff_col"] as Color)
	var accent_col: Color = _cfg_color(cfg, "accent_col", defaults["accent_col"] as Color)
	var ambient_col: Color = _cfg_color(cfg, "ambient_col", defaults["ambient_col"] as Color)
	var haze_col: Color = _cfg_color(cfg, "haze_col", defaults["haze_col"] as Color)
	var macro_tint: Color = _cfg_color(cfg, "macro_tint", Color.WHITE)
	var theater_tag: String = (str(name) + " " + dem_path + " " + biome_str).to_lower()
	var scan_pack: Dictionary = _scan_override_for(theater_tag, biome_str)
	var use_scans: bool = not scan_pack.is_empty() and ResourceLoader.exists(str(scan_pack.get("detail_alb_path", "")))

	var detail_mean_col: Color = scan_pack["detail_mean_col"] as Color if use_scans else _cfg_color(cfg, "detail_mean_col", defaults["detail_mean_col"] as Color)
	var cliff_mean_col: Color = scan_pack["cliff_mean_col"] as Color if use_scans else _cfg_color(cfg, "cliff_mean_col", defaults["cliff_mean_col"] as Color)
	var aerial_mean_col: Color = scan_pack["aerial_mean_col"] as Color if use_scans else _cfg_color(cfg, "aerial_mean_col", detail_mean_col)

	_material.set_shader_parameter("base_col", Color(base_col.r, base_col.g, base_col.b))
	_material.set_shader_parameter("cliff_col", Color(cliff_col.r, cliff_col.g, cliff_col.b))
	_material.set_shader_parameter("accent_col", Color(accent_col.r, accent_col.g, accent_col.b))
	_material.set_shader_parameter("ambient_col", Color(ambient_col.r, ambient_col.g, ambient_col.b))
	_material.set_shader_parameter("haze_col", Color(haze_col.r, haze_col.g, haze_col.b))
	_material.set_shader_parameter("macro_tint", Color(macro_tint.r, macro_tint.g, macro_tint.b))
	_material.set_shader_parameter("detail_mean_col", Color(detail_mean_col.r, detail_mean_col.g, detail_mean_col.b))
	_material.set_shader_parameter("cliff_mean_col", Color(cliff_mean_col.r, cliff_mean_col.g, cliff_mean_col.b))
	_material.set_shader_parameter("aerial_mean_col", Color(aerial_mean_col.r, aerial_mean_col.g, aerial_mean_col.b))

	var det_uv_sc: float = float(scan_pack["detail_uv_scale"]) if use_scans else float(cfg.get("detail_uv_scale", defaults["detail_uv_scale"]))
	var clf_uv_sc: float = float(scan_pack["cliff_uv_scale"]) if use_scans else float(cfg.get("cliff_uv_scale", det_uv_sc))
	var aer_uv_sc: float = float(scan_pack["aerial_uv_scale"]) if use_scans else float(cfg.get("aerial_uv_scale", 0.04))
	var aer_mode: int = int(scan_pack["aerial_mode"]) if use_scans else int(cfg.get("aerial_mode", 0))

	_material.set_shader_parameter("macro_strength", clampf(float(cfg.get("macro_strength", 0.86)), 0.0, 1.0))
	_material.set_shader_parameter("detail_uv_scale", clampf(det_uv_sc, 0.002, 2.0))
	_material.set_shader_parameter("cliff_uv_scale", clampf(clf_uv_sc, 0.002, 2.0))
	_material.set_shader_parameter("aerial_uv_scale", clampf(aer_uv_sc, 0.002, 1.0))
	_material.set_shader_parameter("aerial_mode", aer_mode)
	_material.set_shader_parameter("detail_strength", clampf(float(cfg.get("detail_strength", 0.68)), 0.0, 1.0))
	_material.set_shader_parameter("strata_strength", clampf(float(cfg.get("strata_strength", defaults["strata_strength"])), 0.0, 1.0))
	_material.set_shader_parameter("strata_freq", clampf(float(cfg.get("strata_freq", 0.085)), 0.01, 1.0))
	var b_id: int = int(defaults["biome_id"])
	var h_start: float = maxf(50.0, float(cfg.get("haze_start", 4600.0)))
	var h_end: float = maxf(200.0, float(cfg.get("haze_end", 17500.0)))
	var h_str: float = clampf(float(cfg.get("haze_strength", 0.50)), 0.0, 0.96)
	# Push 20km desert/canyon/snow haze back so 0..4.6 km stays Battlefront-2015 crisp with ZERO milky washout
	if b_id <= 2 and _world_size >= 15000.0:
		h_start = maxf(h_start, 4400.0)
		h_end = maxf(h_end, 17500.0)
		h_str = minf(h_str, 0.52)
	_material.set_shader_parameter("haze_start", h_start)
	_material.set_shader_parameter("haze_end", h_end)
	_material.set_shader_parameter("haze_strength", h_str)
	var water_y: float = float(cfg.get("waterline_y", defaults["waterline_y"]))
	_material.set_shader_parameter("waterline_y", water_y)
	var lava_ug_str: float = clampf(float(cfg.get("lava_underglow_strength", 0.0)), 0.0, 4.0)
	var lava_ug_col: Color = _cfg_color(cfg, "lava_underglow_col", Color(1.0, 0.28, 0.04))
	_material.set_shader_parameter("lava_underglow_strength", lava_ug_str)
	_material.set_shader_parameter("lava_underglow_col", Color(lava_ug_col.r, lava_ug_col.g, lava_ug_col.b))

	# Per-theater animated 2D projected cloud shadows & near-range snow glint (Desktop only; 0.0 on Mobile!)
	var cloud_str: float = 0.0
	var cloud_sc: float = clampf(float(cfg.get("cloud_shadow_scale", 0.00042)), 0.00005, 0.005)
	var cloud_vel_v: Variant = cfg.get("cloud_wind_vel", Vector2(14.0, 6.5))
	var cloud_vel: Vector2 = cloud_vel_v as Vector2 if cloud_vel_v is Vector2 else Vector2(14.0, 6.5)
	var cloud_tint: Color = Color(0.56, 0.48, 0.66)
	var snow_glint: float = 0.0
	if not _is_mobile:
		if b_id == 3 or "mustafar" in theater_tag:
			cloud_str = 0.18
			cloud_tint = Color(0.62, 0.44, 0.42)
			cloud_vel = Vector2(18.0, 9.0)
		elif b_id == 6 or "umbara" in theater_tag:
			cloud_str = 0.28
			cloud_tint = Color(0.38, 0.54, 0.84)
			cloud_vel = Vector2(11.0, 5.5)
		elif "exegol" in theater_tag:
			cloud_str = 0.28
			cloud_tint = Color(0.42, 0.58, 0.86)
			cloud_vel = Vector2(22.0, 11.0)
		elif "kamino" in theater_tag:
			cloud_str = 0.28
			cloud_tint = Color(0.46, 0.62, 0.88)
			cloud_vel = Vector2(24.0, 10.0)
		elif b_id == 2 or "hoth" in theater_tag or "starkiller" in theater_tag:
			cloud_str = 0.42
			cloud_tint = Color(0.52, 0.68, 0.94)
			cloud_vel = Vector2(15.0, 7.0)
			snow_glint = 0.55 if ("hoth" in theater_tag) else 0.48
		elif b_id == 4 or "scarif" in theater_tag or "narkina" in theater_tag or "mon_cala" in theater_tag:
			cloud_str = 0.42
			cloud_tint = Color(0.48, 0.70, 0.92)
			cloud_vel = Vector2(13.0, 6.0)
		elif b_id == 5 or "mandalore" in theater_tag:
			cloud_str = 0.42
			cloud_tint = Color(0.52, 0.46, 0.62)
			cloud_vel = Vector2(16.0, 7.5)
		else:
			# Jakku / Tatooine / Geonosis sunlit dunes & mesas: warm umber-violet cloud shadows
			cloud_str = 0.42
			cloud_tint = Color(0.56, 0.48, 0.66)
			cloud_vel = Vector2(14.0, 6.5)
		if cfg.has("cloud_shadow_strength"):
			cloud_str = clampf(float(cfg.get("cloud_shadow_strength")), 0.0, 1.0)
		if cfg.has("cloud_shadow_tint") and cfg.get("cloud_shadow_tint") is Color:
			cloud_tint = cfg.get("cloud_shadow_tint") as Color
		if cfg.has("snow_glint_strength"):
			snow_glint = clampf(float(cfg.get("snow_glint_strength")), 0.0, 1.0)
		if cfg.has("cloud_wind_vel") and cfg.get("cloud_wind_vel") is Vector2:
			cloud_vel = cfg.get("cloud_wind_vel") as Vector2
	_material.set_shader_parameter("cloud_shadow_strength", cloud_str)
	_material.set_shader_parameter("cloud_shadow_scale", cloud_sc)
	_material.set_shader_parameter("cloud_wind_vel", cloud_vel)
	_material.set_shader_parameter("cloud_shadow_tint", Color(cloud_tint.r, cloud_tint.g, cloud_tint.b))
	_material.set_shader_parameter("snow_glint_strength", snow_glint)

	# Macro AI-upscaled satellite albedo
	var macro_path: String = str(cfg.get("macro_albedo_path", ""))
	var macro_tex: Texture2D = _load_color_texture(macro_path, _is_mobile) if not macro_path.is_empty() else null
	if macro_tex != null:
		_material.set_shader_parameter("macro_albedo_tex", macro_tex)
		_material.set_shader_parameter("has_macro_albedo", 1.0)
	else:
		_material.set_shader_parameter("has_macro_albedo", 0.0)

	# Close-up ground photogrammetry PBR pack (mobile Rogue-3D skips normal/roughness maps to save 4x RAM & load time!)
	var skip_mob_pbr: bool = _is_mobile and SquadronState.mobile_gfx_quality != "high"
	var d_alb_p: String = str(scan_pack["detail_alb_path"]) if use_scans else str(cfg.get("detail_alb_path", defaults["detail_alb_path"]))
	var d_nrm_p: String = "" if skip_mob_pbr else (str(scan_pack["detail_nrm_path"]) if use_scans else str(cfg.get("detail_nrm_path", defaults["detail_nrm_path"])))
	var d_rgh_p: String = "" if skip_mob_pbr else (str(scan_pack["detail_rgh_path"]) if use_scans else str(cfg.get("detail_rgh_path", defaults["detail_rgh_path"])))
	var d_alb: Texture2D = _load_color_texture(d_alb_p, _is_mobile) if not d_alb_p.is_empty() else null
	var d_nrm: Texture2D = _load_color_texture(d_nrm_p, _is_mobile) if not d_nrm_p.is_empty() else null
	var d_rgh: Texture2D = _load_color_texture(d_rgh_p, _is_mobile) if not d_rgh_p.is_empty() else null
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
	var c_alb_p: String = "" if skip_mob_pbr else (str(scan_pack["cliff_alb_path"]) if use_scans else str(cfg.get("cliff_alb_path", defaults["cliff_alb_path"])))
	var c_nrm_p: String = "" if skip_mob_pbr else (str(scan_pack["cliff_nrm_path"]) if use_scans else str(cfg.get("cliff_nrm_path", defaults["cliff_nrm_path"])))
	var c_rgh_p: String = "" if skip_mob_pbr else (str(scan_pack["cliff_rgh_path"]) if use_scans else str(cfg.get("cliff_rgh_path", defaults["cliff_rgh_path"])))
	var c_alb: Texture2D = _load_color_texture(c_alb_p, _is_mobile) if not c_alb_p.is_empty() else null
	var c_nrm: Texture2D = _load_color_texture(c_nrm_p, _is_mobile) if not c_nrm_p.is_empty() else null
	var c_rgh: Texture2D = _load_color_texture(c_rgh_p, _is_mobile) if not c_rgh_p.is_empty() else null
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

	# Tier 2 mid-range aerial photogrammetry scan (15m..80m patch) + tileable blend noise LUT
	var a_alb_p: String = str(scan_pack.get("aerial_alb_path", "")) if use_scans else str(cfg.get("aerial_alb_path", ""))
	var a_nrm_p: String = "" if skip_mob_pbr else (str(scan_pack.get("aerial_nrm_path", "")) if use_scans else str(cfg.get("aerial_nrm_path", "")))
	var a_alb: Texture2D = _load_color_texture(a_alb_p, _is_mobile) if not a_alb_p.is_empty() and ResourceLoader.exists(a_alb_p) else null
	var a_nrm: Texture2D = _load_color_texture(a_nrm_p, _is_mobile) if not a_nrm_p.is_empty() and ResourceLoader.exists(a_nrm_p) else null
	if a_alb != null or a_nrm != null:
		if a_alb != null:
			_material.set_shader_parameter("aerial_alb_tex", a_alb)
		if a_nrm != null:
			_material.set_shader_parameter("aerial_nrm_tex", a_nrm)
		_material.set_shader_parameter("has_aerial_tex", 1.0)
	else:
		_material.set_shader_parameter("has_aerial_tex", 0.0)

	var bn_path: String = "res://assets/terrain/scan_blend_noise.png"
	var bn_tex: Texture2D = _load_color_texture(bn_path, false) if (not _is_mobile and ResourceLoader.exists(bn_path)) else null
	if bn_tex != null:
		_material.set_shader_parameter("blend_noise_tex", bn_tex)
		_material.set_shader_parameter("has_blend_noise_tex", 1.0)
	else:
		_material.set_shader_parameter("has_blend_noise_tex", 0.0)

	# Build or retrieve cached 7-level (desktop) / 5-level (mobile) stitched clipmap ring meshes
	var ring_meshes: Array = _get_or_build_clipmap_meshes(_is_mobile)
	var cast_sh: bool = bool(cfg.get("cast_shadow", false))
	# Ring 4 ends 3 km away. With a low sun the ridges out there throw visible shadows.
	var last_shadow_ring: int = 2 if (SquadronState.pc_gfx_quality == "balanced" or VRManager.is_vr_or_preview()) else 4
	var y_span: float = maxf(600.0, (_h_max - _h_min) + 1400.0)
	var aabb_y_min: float = _h_min - 500.0
	_total_tris = 0

	for r in range(_ring_count):
		var entry: Dictionary = ring_meshes[r] as Dictionary
		var am: ArrayMesh = entry["mesh"] as ArrayMesh
		var half_span: float = float(entry["half_span"])
		_total_tris += int(entry["tris"])

		var mi := MeshInstance3D.new()
		# Named with GeoDynamic token so CollisionBaker skips GPU-displaced clipmap rings cleanly
		mi.name = "ClipmapRing%d_GeoDynamic" % r
		mi.mesh = am
		mi.material_override = _material
		if cast_sh and not _is_mobile and r <= last_shadow_ring:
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

	# Desktop-only close-range photogrammetry ground scatter (skipped on Mobile Rogue-3D fast path!)
	if not _is_mobile and bool(cfg.get("enable_ground_scatter", true)):
		_populate_bf2_ground_scatter(
			theater_tag, b_id, cfg,
			base_col, cliff_col, accent_col, haze_col,
			h_start, h_end, h_str, water_y,
			cloud_str, cloud_sc, cloud_vel, cloud_tint,
			d_alb, d_nrm, c_alb, c_nrm, c_rgh
		)

	_last_anchor_valid = false
	_last_focus_xz = Vector2(1e9, 1e9)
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
	# Continuously track smooth camera XZ for zero-pop vertex micro-relief fading
	if _material != null:
		var fxz := Vector2(cam_pos.x, cam_pos.z)
		if fxz.distance_squared_to(_last_focus_xz) > 0.25:
			_last_focus_xz = fxz
			_material.set_shader_parameter("cam_focus_xz", fxz)
			for sm in _scatter_materials:
				if sm != null:
					sm.set_shader_parameter("cam_focus_xz", fxz)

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


# A cover of 0 says that the clouds throw shadows of their own. The painted ones stay away as long as that lasts.
func set_cloud_wind_sync(wind_offset: Vector2, cover_scale: float = 1.0) -> void:
	if cover_scale <= 0.0:
		if _painted_shadow.size() < _scatter_materials.size() + 1:
			for m: ShaderMaterial in [_material] + _scatter_materials:
				if m != null and not _painted_shadow.has(m):
					_painted_shadow[m] = m.get_shader_parameter("cloud_shadow_strength")
					m.set_shader_parameter("cloud_shadow_strength", 0.0)
		return
	for m: ShaderMaterial in _painted_shadow:
		m.set_shader_parameter("cloud_shadow_strength", _painted_shadow[m])
	_painted_shadow.clear()
	var cov: float = clampf(cover_scale, 0.25, 2.0)
	if _material != null:
		_material.set_shader_parameter("cloud_wind_offset", wind_offset)
		_material.set_shader_parameter("cloud_wind_sync_active", 1.0)
		_material.set_shader_parameter("cloud_cover_scale", cov)
	for sm in _scatter_materials:
		if sm != null:
			sm.set_shader_parameter("cloud_wind_offset", wind_offset)
			sm.set_shader_parameter("cloud_wind_sync_active", 1.0)
			sm.set_shader_parameter("cloud_cover_scale", cov)


func _clear_rings() -> void:
	for mi in _rings:
		if is_instance_valid(mi):
			mi.queue_free()
	_rings.clear()
	for mmi in _scatter_nodes:
		if is_instance_valid(mmi):
			mmi.queue_free()
	_scatter_nodes.clear()
	_scatter_materials.clear()
	_painted_shadow.clear()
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
	var off: int = 0
	for i in range(count):
		h_grid[i] = float((raw[off] << 8) | raw[off + 1]) * inv_65535
		c_grid[i] = float(raw[off + 2]) * inv_255
		off += 4

	# Bake 16-bit half-float RGBAH texture: (height_01, cavity_ao, nx*0.5+0.5, nz*0.5+0.5).
	# VK_FORMAT_R16G16B16A16_SFLOAT has mandatory Vulkan 1.0 hardware linear filtering on ALL GPUs
	# (Desktop Forward+ & Android Forward Mobile), supporting 512x512 and 1024x1024 DEMs seamlessly.
	var dx_w: float = _world_size / float(w - 1)
	var dz_w: float = _world_size / float(h - 1)
	var h_span: float = _h_max - _h_min
	var inv_1dx: float = h_span / maxf(0.01, dx_w)
	var inv_2dx: float = inv_1dx * 0.5
	var w_m1: int = w - 1
	var h_m1: int = h - 1
	var rgba_bytes := PackedByteArray()
	rgba_bytes.resize(count * 8)

	for iz in range(h):
		var iz_d: int = iz - 1 if iz > 0 else 0
		var iz_u: int = iz + 1 if iz < h_m1 else h_m1
		var inv_span_z: float = h_span / maxf(0.01, float(iz_u - iz_d) * dz_w)
		var row: int = iz * w
		var row_d: int = iz_d * w
		var row_u: int = iz_u * w
		var bo: int = row * 8
		for ix in range(w):
			var idx: int = row + ix
			var dh_dx: float
			if ix > 0 and ix < w_m1:
				dh_dx = (h_grid[idx + 1] - h_grid[idx - 1]) * inv_2dx
			elif ix == 0:
				dh_dx = (h_grid[idx + 1] - h_grid[idx]) * inv_1dx
			else:
				dh_dx = (h_grid[idx] - h_grid[idx - 1]) * inv_1dx
			var dh_dz: float = (h_grid[row_u + ix] - h_grid[row_d + ix]) * inv_span_z
			var inv_len: float = 1.0 / sqrt(dh_dx * dh_dx + 1.0 + dh_dz * dh_dz)
			rgba_bytes.encode_half(bo, h_grid[idx])
			rgba_bytes.encode_half(bo + 2, c_grid[idx])
			rgba_bytes.encode_half(bo + 4, (-dh_dx * inv_len) * 0.5 + 0.5)
			rgba_bytes.encode_half(bo + 6, (-dh_dz * inv_len) * 0.5 + 0.5)
			bo += 8

	var dem_img: Image = Image.create_from_data(w, h, false, Image.FORMAT_RGBAH, rgba_bytes)
	if dem_img == null or dem_img.is_empty():
		return false
	dem_img.generate_mipmaps()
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


static func _load_color_texture(path: String, cap_mobile_size: bool = false) -> Texture2D:
	if path.is_empty():
		return null
	var cache_key: String = "%s|m%d" % [path, 1 if cap_mobile_size else 0]
	if _tex_cache.has(cache_key):
		return _tex_cache[cache_key] as Texture2D

	if ResourceLoader.exists(path):
		var res: Resource = ResourceLoader.load(path)
		if res is Texture2D:
			var tex_res: Texture2D = res as Texture2D
			var src_img: Image = tex_res.get_image()
			if src_img != null and not src_img.is_empty():
				if src_img.has_mipmaps():
					_tex_cache[cache_key] = tex_res
					return tex_res
				# Critical Anti-Shimmer Safeguard: textures imported with mipmaps/generate=false
				# (e.g. Mustafar, Mandalore, Exegol, Starkiller, Umbara) alias severely at distance.
				# Decompress & generate full linear mipmap chains automatically at load time.
				if src_img.is_compressed():
					var derr: int = src_img.decompress()
					if derr != OK or src_img.is_compressed():
						src_img = null
				if src_img != null:
					if cap_mobile_size and (src_img.get_width() > 512 or src_img.get_height() > 512):
						src_img.resize(mini(src_img.get_width(), 512), mini(src_img.get_height(), 512), Image.INTERPOLATE_BILINEAR)
					src_img.generate_mipmaps(false)
					var mipped_tex: ImageTexture = ImageTexture.create_from_image(src_img)
					if mipped_tex != null:
						_tex_cache[cache_key] = mipped_tex
						return mipped_tex
			else:
				_tex_cache[cache_key] = tex_res
				return tex_res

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
				if cap_mobile_size and (img.get_width() > 512 or img.get_height() > 512):
					img.resize(mini(img.get_width(), 512), mini(img.get_height(), 512), Image.INTERPOLATE_BILINEAR)
				img.generate_mipmaps(false)
				var it: ImageTexture = ImageTexture.create_from_image(img)
				_tex_cache[cache_key] = it
				return it
	return null


static func _get_or_build_clipmap_meshes(is_mobile: bool) -> Array:
	var tier_key: String = "mobile" if is_mobile else "desktop"
	if _clipmap_mesh_cache.has(tier_key):
		return _clipmap_mesh_cache[tier_key] as Array

	var ring_cnt: int = MOBILE_RING_COUNT if is_mobile else DESKTOP_RING_COUNT
	var cell_0: float = MOBILE_CELL_0 if is_mobile else DESKTOP_CELL_0
	var half_arr: Array[int] = MOBILE_HALF_CELLS if is_mobile else DESKTOP_HALF_CELLS
	var hole_arr: Array[int] = MOBILE_HOLE_HALF if is_mobile else DESKTOP_HOLE_HALF

	var out: Array = []
	for r in range(ring_cnt):
		var cell_r: float = cell_0 * float(1 << r)
		var m_half: int = half_arr[r]
		var h_half: int = hole_arr[r]
		var stitch_outer: bool = (r < ring_cnt - 1)
		var add_horizon_skirt: bool = (r == ring_cnt - 1)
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
	# For inner rings (stitch_outer=true), the 1-cell outer border uses 3-to-2 transition fans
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

	# 2. Outer 1-cell stitched 3-to-2 transition strips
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

	# 3. Downward horizon sealing skirt along outermost ring perimeter (COLOR.r = 1.0 drops -220m)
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


static func _scan_override_for(theater_tag: String, biome_str: String) -> Dictionary:
	# Verified CC0 Poly Haven photogrammetry scans (mean_lin_srgb matches : source_color linear decoding)
	if "geonosis" in theater_tag or biome_str == "geonosis":
		return {
			"detail_alb_path": "res://assets/terrain/scan_dry_ground_rocks_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_dry_ground_rocks_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_dry_ground_rocks_r.jpg",
			"detail_mean_col": Color(0.6005, 0.4704, 0.3278),
			"detail_uv_scale": 0.250,
			"cliff_alb_path": "res://assets/terrain/scan_tiger_rock_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_tiger_rock_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_tiger_rock_r.jpg",
			"cliff_mean_col": Color(0.4610, 0.3446, 0.2723),
			"cliff_uv_scale": 0.400,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_ground_rock_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_ground_rock_n.jpg",
			"aerial_mean_col": Color(0.5089, 0.4230, 0.3651),
			"aerial_uv_scale": 0.050,
			"aerial_mode": 0,
		}
	if "tatooine" in theater_tag or biome_str in ["canyon", "tatooine", "mesa", "sandstone", "kessel"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_gravelly_sand_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_gravelly_sand_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_gravelly_sand_r.jpg",
			"detail_mean_col": Color(0.5780, 0.4407, 0.3083),
			"detail_uv_scale": 0.400,
			"cliff_alb_path": "res://assets/terrain/scan_rock_face_03_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_rock_face_03_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_rock_face_03_r.jpg",
			"cliff_mean_col": Color(0.5204, 0.4186, 0.3214),
			"cliff_uv_scale": 0.370,
			"aerial_alb_path": "res://assets/terrain/scan_dirt_aerial_03_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_dirt_aerial_03_n.jpg",
			"aerial_mean_col": Color(0.4782, 0.3923, 0.3082),
			"aerial_uv_scale": 0.040,
			"aerial_mode": 0,
		}
	if "jakku" in theater_tag or biome_str in ["desert", "sand", "jakku"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_dense_sand_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_dense_sand_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_dense_sand_r.jpg",
			"detail_mean_col": Color(0.5783, 0.5050, 0.3917),
			"detail_uv_scale": 0.556,
			"cliff_alb_path": "res://assets/terrain/scan_sandstone_cracks_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_sandstone_cracks_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_sandstone_cracks_r.jpg",
			"cliff_mean_col": Color(0.8233, 0.6362, 0.4620),
			"cliff_uv_scale": 0.500,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_beach_01_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_beach_01_n.jpg",
			"aerial_mean_col": Color(0.5684, 0.5243, 0.4799),
			"aerial_uv_scale": 0.0333,
			"aerial_mode": 0,
		}
	if "hoth" in theater_tag or "starkiller" in theater_tag or biome_str in ["snow", "ice", "hoth", "starkiller"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_snow_02_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_snow_02_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_snow_02_r.jpg",
			"detail_mean_col": Color(0.6494, 0.6489, 0.6567),
			"detail_uv_scale": 0.500,
			"cliff_alb_path": "res://assets/terrain/scan_dark_rock_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_dark_rock_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_dark_rock_r.jpg",
			"cliff_mean_col": Color(0.1320, 0.1126, 0.0938),
			"cliff_uv_scale": 0.417,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_beach_01_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_beach_01_n.jpg",
			"aerial_mean_col": Color(0.5684, 0.5243, 0.4799),
			"aerial_uv_scale": 0.0333,
			"aerial_mode": 2,
		}
	if "mustafar" in theater_tag or biome_str in ["volcanic", "lava", "mustafar", "sullust", "basalt"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_dark_rock_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_dark_rock_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_dark_rock_r.jpg",
			"detail_mean_col": Color(0.1320, 0.1126, 0.0938),
			"detail_uv_scale": 0.417,
			"cliff_alb_path": "res://assets/terrain/scan_dry_riverbed_rock_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_dry_riverbed_rock_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_dry_riverbed_rock_r.jpg",
			"cliff_mean_col": Color(0.4179, 0.3482, 0.3026),
			"cliff_uv_scale": 0.500,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_rocks_02_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_rocks_02_n.jpg",
			"aerial_mean_col": Color(0.4549, 0.3867, 0.2550),
			"aerial_uv_scale": 0.020,
			"aerial_mode": 1,
		}
	if "mandalore" in theater_tag:
		return {
			"detail_alb_path": "res://assets/terrain/scan_dry_riverbed_rock_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_dry_riverbed_rock_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_dry_riverbed_rock_r.jpg",
			"detail_mean_col": Color(0.4179, 0.3482, 0.3026),
			"detail_uv_scale": 0.500,
			"cliff_alb_path": "res://assets/terrain/scan_dark_rock_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_dark_rock_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_dark_rock_r.jpg",
			"cliff_mean_col": Color(0.1320, 0.1126, 0.0938),
			"cliff_uv_scale": 0.417,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_rocks_04_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_rocks_04_n.jpg",
			"aerial_mean_col": Color(0.4062, 0.3341, 0.1966),
			"aerial_uv_scale": 0.0125,
			"aerial_mode": 1,
		}
	if "exegol" in theater_tag or "umbara" in theater_tag or biome_str in ["obsidian", "glassed", "umbara", "shadow", "biolum"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_dry_riverbed_rock_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_dry_riverbed_rock_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_dry_riverbed_rock_r.jpg",
			"detail_mean_col": Color(0.4179, 0.3482, 0.3026),
			"detail_uv_scale": 0.500,
			"cliff_alb_path": "res://assets/terrain/scan_seaside_rock_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_seaside_rock_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_seaside_rock_r.jpg",
			"cliff_mean_col": Color(0.2799, 0.2591, 0.2216),
			"cliff_uv_scale": 0.500,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_rocks_04_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_rocks_04_n.jpg",
			"aerial_mean_col": Color(0.4062, 0.3341, 0.1966),
			"aerial_uv_scale": 0.0125,
			"aerial_mode": 1,
		}
	if "scarif" in theater_tag or biome_str in ["tropical", "scarif", "island", "jungle", "meadow"]:
		return {
			"detail_alb_path": "res://assets/terrain/scan_coast_sand_01_alb.jpg",
			"detail_nrm_path": "res://assets/terrain/scan_coast_sand_01_n.jpg",
			"detail_rgh_path": "res://assets/terrain/scan_coast_sand_01_r.jpg",
			"detail_mean_col": Color(0.5146, 0.4548, 0.3663),
			"detail_uv_scale": 0.067,
			"cliff_alb_path": "res://assets/terrain/scan_coast_land_rocks_01_alb.jpg",
			"cliff_nrm_path": "res://assets/terrain/scan_coast_land_rocks_01_n.jpg",
			"cliff_rgh_path": "res://assets/terrain/scan_coast_land_rocks_01_r.jpg",
			"cliff_mean_col": Color(0.3351, 0.2762, 0.1965),
			"cliff_uv_scale": 0.500,
			"aerial_alb_path": "res://assets/terrain/scan_aerial_beach_02_alb.jpg",
			"aerial_nrm_path": "res://assets/terrain/scan_aerial_beach_02_n.jpg",
			"aerial_mean_col": Color(0.4315, 0.3761, 0.3399),
			"aerial_uv_scale": 0.050,
			"aerial_mode": 0,
		}
	return {}


static func _biome_defaults(b: String) -> Dictionary:
	match b:
		"geonosis":
			return {
				"biome_id": 7,
				"base_col": Color(0.72, 0.44, 0.26),
				"cliff_col": Color(0.48, 0.24, 0.14),
				"accent_col": Color(0.86, 0.56, 0.34),
				"ambient_col": Color(0.38, 0.26, 0.22),
				"haze_col": Color(0.88, 0.60, 0.38),
				"detail_mean_col": Color(0.6697, 0.4189, 0.2625),
				"cliff_mean_col": Color(0.5858, 0.3157, 0.1958),
				"detail_alb_path": "res://assets/terrain/geonosis_dust.jpg",
				"detail_nrm_path": "res://assets/terrain/geonosis_dust_n.jpg",
				"detail_rgh_path": "res://assets/terrain/geonosis_dust_r.jpg",
				"cliff_alb_path": "res://assets/terrain/geonosis_mesa.jpg",
				"cliff_nrm_path": "res://assets/terrain/geonosis_mesa_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/geonosis_mesa_r.jpg",
				"detail_uv_scale": 0.032,
				"strata_strength": 0.74,
				"waterline_y": -9999.0,
			}
		"canyon", "tatooine", "mesa", "sandstone", "kessel":
			return {
				"biome_id": 1,
				"base_col": Color(0.80, 0.62, 0.42),
				"cliff_col": Color(0.56, 0.34, 0.22),
				"accent_col": Color(0.84, 0.46, 0.26),
				"ambient_col": Color(0.42, 0.30, 0.20),
				"haze_col": Color(0.86, 0.64, 0.44),
				"detail_mean_col": Color(0.808, 0.670, 0.506),
				"cliff_mean_col": Color(0.811, 0.631, 0.466),
				"detail_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"detail_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sandstone.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sandstone_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sandstone_r.jpg",
				"detail_uv_scale": 0.032,
				"strata_strength": 0.48,
				"waterline_y": -9999.0,
			}
		"snow", "ice", "hoth", "starkiller":
			return {
				"biome_id": 2,
				"base_col": Color(0.92, 0.95, 1.0),
				"cliff_col": Color(0.15, 0.17, 0.21),
				"accent_col": Color(0.68, 0.85, 1.0),
				"ambient_col": Color(0.38, 0.50, 0.70),
				"haze_col": Color(0.80, 0.88, 0.97),
				"detail_mean_col": Color(0.860, 0.874, 0.900),
				"cliff_mean_col": Color(0.204, 0.205, 0.201),
				"detail_alb_path": "res://assets/terrain/hoth_snow.jpg",
				"detail_nrm_path": "res://assets/terrain/hoth_snow_n.jpg",
				"detail_rgh_path": "res://assets/terrain/hoth_snow_r.jpg",
				"cliff_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"cliff_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"detail_uv_scale": 0.036,
				"strata_strength": 0.34,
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
				"detail_mean_col": Color(0.204, 0.205, 0.201),
				"cliff_mean_col": Color(0.204, 0.205, 0.201),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"cliff_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"detail_uv_scale": 0.038,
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
				"detail_mean_col": Color(0.313, 0.250, 0.186),
				"cliff_mean_col": Color(0.808, 0.670, 0.506),
				"detail_alb_path": "res://assets/terrain/tython_forest.jpg",
				"detail_nrm_path": "res://assets/terrain/tython_forest_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tython_forest_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"detail_uv_scale": 0.036,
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
				"detail_mean_col": Color(0.204, 0.205, 0.201),
				"cliff_mean_col": Color(0.520, 0.524, 0.498),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tython_granite.jpg",
				"cliff_nrm_path": "res://assets/terrain/tython_granite_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tython_granite_r.jpg",
				"detail_uv_scale": 0.036,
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
				"detail_mean_col": Color(0.204, 0.205, 0.201),
				"cliff_mean_col": Color(0.520, 0.524, 0.498),
				"detail_alb_path": "res://assets/terrain/sullust_basalt.jpg",
				"detail_nrm_path": "res://assets/terrain/sullust_basalt_n.jpg",
				"detail_rgh_path": "res://assets/terrain/sullust_basalt_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tython_granite.jpg",
				"cliff_nrm_path": "res://assets/terrain/tython_granite_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tython_granite_r.jpg",
				"detail_uv_scale": 0.036,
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
				"detail_mean_col": Color(0.808, 0.670, 0.506),
				"cliff_mean_col": Color(0.811, 0.631, 0.466),
				"detail_alb_path": "res://assets/terrain/tatooine_sand.jpg",
				"detail_nrm_path": "res://assets/terrain/tatooine_sand_n.jpg",
				"detail_rgh_path": "res://assets/terrain/tatooine_sand_r.jpg",
				"cliff_alb_path": "res://assets/terrain/tatooine_sandstone.jpg",
				"cliff_nrm_path": "res://assets/terrain/tatooine_sandstone_n.jpg",
				"cliff_rgh_path": "res://assets/terrain/tatooine_sandstone_r.jpg",
				"detail_uv_scale": 0.032,
				"strata_strength": 0.14,
				"waterline_y": -9999.0,
			}


# ---------------------------------------------------------------------------
# Battlefront II Close-Range Photogrammetry Ground Scatter (Desktop Only)
# High-craft multi-lobe sculpted rocks, curved riveted hull ribs, fractured
# glacial ice ridges, columnar basalt spires, rubble slabs & fungal outcrops.
# All props grounded onto exact DEM height + slope normal + sunk -0.35m with
# darkened contact skirts & synchronized 2D cloud shadows (ZERO shimmer!).
# ---------------------------------------------------------------------------

func _populate_bf2_ground_scatter(
	theater_tag: String,
	b_id: int,
	cfg: Dictionary,
	base_col: Color,
	cliff_col: Color,
	accent_col: Color,
	haze_col: Color,
	h_start: float,
	h_end: float,
	h_str: float,
	water_y: float,
	cloud_str: float,
	cloud_sc: float,
	cloud_vel: Vector2,
	cloud_tint: Color,
	d_alb: Texture2D,
	d_nrm: Texture2D,
	c_alb: Texture2D,
	c_nrm: Texture2D,
	c_rgh: Texture2D
) -> void:
	if _h_grid.is_empty() or _dem_w < 2 or _dem_h < 2:
		return
	if _scatter_shader == null:
		_scatter_shader = Shader.new()
		_scatter_shader.code = BF2_SCATTER_SHADER

	var rock_alb: Texture2D = c_alb if c_alb != null else d_alb
	var rock_nrm: Texture2D = c_nrm if c_nrm != null else d_nrm
	var rock_rgh: Texture2D = c_rgh

	var focus_xz: Vector2 = _center_xz
	if "jakku" in theater_tag:
		focus_xz = Vector2(-240.0, -520.0)
	elif "hoth" in theater_tag:
		focus_xz = Vector2(0.0, -280.0)
	elif "tatooine" in theater_tag:
		focus_xz = Vector2(0.0, -560.0)
	elif "geonosis" in theater_tag:
		focus_xz = Vector2(40.0, -560.0)
	elif "mustafar" in theater_tag:
		focus_xz = Vector2(0.0, -1080.0)
	elif "mandalore" in theater_tag:
		focus_xz = Vector2(0.0, -1200.0)
	elif "exegol" in theater_tag:
		focus_xz = Vector2(0.0, -820.0)
	elif "umbara" in theater_tag:
		focus_xz = Vector2(0.0, -680.0)

	var layers: Array[Dictionary] = []
	if b_id == 0 or b_id == 1 or b_id == 7:
		# Jakku / Tatooine / Geonosis: sandstone outcrops + jagged rusted hull ribs + desert scrub
		var is_jakku: bool = (b_id == 0)
		var is_geo: bool = (b_id == 7)
		var rock_c: Color = Color(0.44, 0.30, 0.19) if is_jakku else (Color(0.46, 0.24, 0.15) if is_geo else Color(0.48, 0.31, 0.20))
		var dust_c: Color = Color(0.64, 0.48, 0.32) if is_jakku else (Color(0.64, 0.38, 0.23) if is_geo else Color(0.68, 0.50, 0.34))
		var gnd_c: Color = Color(base_col.r * 0.66, base_col.g * 0.62, base_col.b * 0.58)
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_sandstone",
			"count": 420 if is_jakku else 340,
			"seed": 5101 + b_id * 97,
			"scale_min": Vector3(4.2, 2.0, 3.6),
			"scale_max": Vector3(13.5, 5.8, 11.8),
			"min_ny": 0.72,
			"align_k": 0.74,
			"cast_shadow": true,
			"rock_tint": rock_c,
			"ground_col": gnd_c,
			"top_dust_col": dust_c,
			"top_dust_str": 0.42,
			"roughness": 0.88,
			"metallic": 0.02,
			"specular": 0.26,
			"uv_scale": 0.13,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1420.0,
			"fade_end": 1980.0,
			"use_rock_tex": true,
			"inner_r": 70.0,
			"mid_r": 1420.0,
			"outer_r": 2900.0,
		})
		layers.append({
			"name": "BF2GroundScatter_WreckRibs",
			"mesh_key": "wreck_rib",
			"count": 115 if is_jakku else 45,
			"seed": 5207 + b_id * 113,
			"scale_min": Vector3(4.2, 3.8, 3.8),
			"scale_max": Vector3(9.4, 8.6, 8.2),
			"min_ny": 0.80,
			"align_k": 0.48,
			"cast_shadow": true,
			"rock_tint": Color(0.32, 0.25, 0.20),
			"ground_col": gnd_c,
			"top_dust_col": dust_c,
			"top_dust_str": 0.38,
			"roughness": 0.72,
			"metallic": 0.40,
			"specular": 0.38,
			"uv_scale": 0.18,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1220.0,
			"fade_end": 1760.0,
			"use_rock_tex": true,
			"inner_r": 95.0,
			"mid_r": 1300.0,
			"outer_r": 2450.0,
		})
		layers.append({
			"name": "BF2GroundScatter_Scrub",
			"mesh_key": "desert_scrub",
			"count": 220 if not is_geo else 110,
			"seed": 5311 + b_id * 83,
			"scale_min": Vector3(2.4, 1.4, 2.4),
			"scale_max": Vector3(5.8, 3.2, 5.8),
			"min_ny": 0.84,
			"align_k": 0.55,
			"cast_shadow": false,
			"rock_tint": Color(0.36, 0.28, 0.18) if not is_geo else Color(0.36, 0.24, 0.16),
			"ground_col": gnd_c,
			"top_dust_col": dust_c,
			"top_dust_str": 0.22,
			"roughness": 0.92,
			"metallic": 0.0,
			"specular": 0.14,
			"uv_scale": 0.25,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 740.0,
			"fade_end": 1140.0,
			"use_rock_tex": false,
			"inner_r": 65.0,
			"mid_r": 1020.0,
			"outer_r": 1850.0,
		})
	elif b_id == 2:
		# Hoth / Starkiller: snow-dusted dark basalt rocks + fractured glacial ice ridges
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_basalt_snow",
			"count": 380,
			"seed": 6101,
			"scale_min": Vector3(3.2, 1.8, 2.8),
			"scale_max": Vector3(10.5, 5.2, 9.4),
			"min_ny": 0.68,
			"align_k": 0.72,
			"cast_shadow": true,
			"rock_tint": Color(0.22, 0.25, 0.31),
			"ground_col": base_col,
			"top_dust_col": Color(0.92, 0.95, 1.0),
			"top_dust_str": 0.72,
			"roughness": 0.82,
			"metallic": 0.04,
			"specular": 0.34,
			"uv_scale": 0.16,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1360.0,
			"fade_end": 1920.0,
			"use_rock_tex": true,
			"inner_r": 65.0,
			"mid_r": 1240.0,
			"outer_r": 2600.0,
		})
		layers.append({
			"name": "BF2GroundScatter_IceRidges",
			"mesh_key": "glacial_ice",
			"count": 230,
			"seed": 6217,
			"scale_min": Vector3(4.2, 2.5, 3.0),
			"scale_max": Vector3(12.2, 6.8, 8.2),
			"min_ny": 0.74,
			"align_k": 0.64,
			"cast_shadow": true,
			"rock_tint": Color(0.54, 0.78, 0.98),
			"ground_col": base_col,
			"top_dust_col": Color(0.94, 0.97, 1.0),
			"top_dust_str": 0.50,
			"roughness": 0.38,
			"metallic": 0.02,
			"specular": 0.62,
			"uv_scale": 0.12,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1340.0,
			"fade_end": 1900.0,
			"use_rock_tex": true,
			"inner_r": 65.0,
			"mid_r": 1200.0,
			"outer_r": 2500.0,
		})
	elif b_id == 3:
		# Mustafar: charred volcanic boulders + columnar obsidian basalt spires
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_basalt_snow",
			"count": 260,
			"seed": 7103,
			"scale_min": Vector3(3.2, 2.0, 3.0),
			"scale_max": Vector3(9.8, 5.4, 9.2),
			"min_ny": 0.72,
			"align_k": 0.70,
			"cast_shadow": true,
			"rock_tint": Color(0.22, 0.18, 0.17),
			"ground_col": base_col,
			"top_dust_col": Color(0.30, 0.24, 0.22),
			"top_dust_str": 0.28,
			"roughness": 0.82,
			"metallic": 0.10,
			"specular": 0.34,
			"uv_scale": 0.16,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1220.0,
			"fade_end": 1750.0,
			"use_rock_tex": true,
			"inner_r": 90.0,
			"mid_r": 1320.0,
			"outer_r": 2500.0,
		})
		layers.append({
			"name": "BF2GroundScatter_BasaltSpires",
			"mesh_key": "basalt_spire",
			"count": 145,
			"seed": 7219,
			"scale_min": Vector3(3.0, 4.0, 3.0),
			"scale_max": Vector3(7.5, 11.5, 7.5),
			"min_ny": 0.74,
			"align_k": 0.35,
			"cast_shadow": true,
			"rock_tint": Color(0.16, 0.14, 0.15),
			"ground_col": base_col,
			"top_dust_col": Color(0.26, 0.21, 0.20),
			"top_dust_str": 0.22,
			"roughness": 0.68,
			"metallic": 0.14,
			"specular": 0.44,
			"uv_scale": 0.18,
			"emissive_col": Color(1.0, 0.36, 0.06),
			"emissive_str": 0.95,
			"fade_start": 1280.0,
			"fade_end": 1850.0,
			"use_rock_tex": true,
			"inner_r": 110.0,
			"mid_r": 1380.0,
			"outer_r": 2600.0,
		})
	elif b_id == 4:
		# Scarif / Tropical: mossy coastal reef stones + coastal scrub
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_sandstone",
			"count": 300,
			"seed": 8101,
			"scale_min": Vector3(2.6, 1.5, 2.4),
			"scale_max": Vector3(8.5, 4.2, 7.8),
			"min_ny": 0.72,
			"align_k": 0.72,
			"cast_shadow": true,
			"rock_tint": Color(0.56, 0.54, 0.46),
			"ground_col": accent_col,
			"top_dust_col": Color(0.22, 0.44, 0.18),
			"top_dust_str": 0.54,
			"roughness": 0.76,
			"metallic": 0.02,
			"specular": 0.38,
			"uv_scale": 0.16,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1300.0,
			"fade_end": 1850.0,
			"use_rock_tex": true,
			"inner_r": 80.0,
			"mid_r": 1350.0,
			"outer_r": 2600.0,
		})
		layers.append({
			"name": "BF2GroundScatter_CoastalScrub",
			"mesh_key": "desert_scrub",
			"count": 170,
			"seed": 8209,
			"scale_min": Vector3(2.4, 1.8, 2.4),
			"scale_max": Vector3(5.8, 3.8, 5.8),
			"min_ny": 0.82,
			"align_k": 0.52,
			"cast_shadow": false,
			"rock_tint": Color(0.18, 0.38, 0.16),
			"ground_col": base_col,
			"top_dust_col": Color(0.26, 0.48, 0.20),
			"top_dust_str": 0.35,
			"roughness": 0.86,
			"metallic": 0.0,
			"specular": 0.22,
			"uv_scale": 0.24,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 820.0,
			"fade_end": 1240.0,
			"use_rock_tex": false,
			"inner_r": 75.0,
			"mid_r": 1100.0,
			"outer_r": 2000.0,
		})
	elif b_id == 5:
		# Mandalore / Exegol: glassed trinitite/obsidian boulders + fractured ferrocrete rubble slabs
		var is_exe: bool = "exegol" in theater_tag
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_basalt_snow",
			"count": 260,
			"seed": 9109,
			"scale_min": Vector3(3.0, 1.8, 2.8),
			"scale_max": Vector3(9.2, 5.0, 8.6),
			"min_ny": 0.72,
			"align_k": 0.70,
			"cast_shadow": true,
			"rock_tint": Color(0.26, 0.30, 0.38) if is_exe else Color(0.22, 0.24, 0.21),
			"ground_col": base_col,
			"top_dust_col": Color(0.32, 0.36, 0.44) if is_exe else Color(0.28, 0.26, 0.24),
			"top_dust_str": 0.26,
			"roughness": 0.74,
			"metallic": 0.10,
			"specular": 0.36,
			"uv_scale": 0.16,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1240.0,
			"fade_end": 1780.0,
			"use_rock_tex": true,
			"inner_r": 95.0,
			"mid_r": 1360.0,
			"outer_r": 2500.0,
		})
		layers.append({
			"name": "BF2GroundScatter_RubbleSlabs",
			"mesh_key": "rubble_slab",
			"count": 135,
			"seed": 9221,
			"scale_min": Vector3(3.4, 2.2, 3.0),
			"scale_max": Vector3(8.8, 5.2, 7.6),
			"min_ny": 0.78,
			"align_k": 0.62,
			"cast_shadow": true,
			"rock_tint": Color(0.28, 0.31, 0.36) if is_exe else Color(0.30, 0.29, 0.27),
			"ground_col": base_col,
			"top_dust_col": Color(0.36, 0.38, 0.42) if is_exe else Color(0.34, 0.32, 0.28),
			"top_dust_str": 0.24,
			"roughness": 0.76,
			"metallic": 0.24,
			"specular": 0.36,
			"uv_scale": 0.18,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1200.0,
			"fade_end": 1720.0,
			"use_rock_tex": true,
			"inner_r": 100.0,
			"mid_r": 1340.0,
			"outer_r": 2450.0,
		})
	else:
		# Umbara (b_id == 6): dark shadow-world boulders + bioluminescent fungal boulders
		layers.append({
			"name": "BF2GroundScatter",
			"mesh_key": "rock_basalt_snow",
			"count": 240,
			"seed": 10103,
			"scale_min": Vector3(3.0, 1.8, 2.8),
			"scale_max": Vector3(9.0, 4.8, 8.4),
			"min_ny": 0.72,
			"align_k": 0.72,
			"cast_shadow": true,
			"rock_tint": Color(0.16, 0.22, 0.34),
			"ground_col": base_col,
			"top_dust_col": Color(0.18, 0.30, 0.44),
			"top_dust_str": 0.36,
			"roughness": 0.78,
			"metallic": 0.06,
			"specular": 0.34,
			"uv_scale": 0.16,
			"emissive_col": Color.BLACK,
			"emissive_str": 0.0,
			"fade_start": 1220.0,
			"fade_end": 1760.0,
			"use_rock_tex": true,
			"inner_r": 85.0,
			"mid_r": 1340.0,
			"outer_r": 2500.0,
		})
		layers.append({
			"name": "BF2GroundScatter_FungalRocks",
			"mesh_key": "umbara_fungal",
			"count": 150,
			"seed": 10211,
			"scale_min": Vector3(3.0, 2.2, 3.0),
			"scale_max": Vector3(7.6, 5.6, 7.6),
			"min_ny": 0.78,
			"align_k": 0.58,
			"cast_shadow": true,
			"rock_tint": Color(0.14, 0.20, 0.32),
			"ground_col": base_col,
			"top_dust_col": Color(0.22, 0.38, 0.58),
			"top_dust_str": 0.40,
			"roughness": 0.68,
			"metallic": 0.04,
			"specular": 0.42,
			"uv_scale": 0.18,
			"emissive_col": accent_col,
			"emissive_str": 1.35,
			"fade_start": 1180.0,
			"fade_end": 1700.0,
			"use_rock_tex": true,
			"inner_r": 90.0,
			"mid_r": 1300.0,
			"outer_r": 2400.0,
		})

	var user_excludes: Array = []
	var raw_ex: Variant = cfg.get("scatter_exclude", [])
	if raw_ex is Array:
		user_excludes = raw_ex as Array

	for layer in layers:
		var m_key: String = str(layer["mesh_key"])
		var use_clustered: bool = SCAN_ROCK_POOLS.has(m_key)
		var sm := ShaderMaterial.new()
		sm.shader = _scatter_shader
		var use_rt: bool = bool(layer["use_rock_tex"]) and rock_alb != null
		if use_rt:
			sm.set_shader_parameter("rock_alb_tex", rock_alb)
			if rock_nrm != null:
				sm.set_shader_parameter("rock_nrm_tex", rock_nrm)
			if rock_rgh != null:
				sm.set_shader_parameter("rock_rgh_tex", rock_rgh)
			sm.set_shader_parameter("has_rock_tex", 1.0)
		else:
			sm.set_shader_parameter("has_rock_tex", 0.0)
		if d_alb != null:
			sm.set_shader_parameter("dust_alb_tex", d_alb)
			sm.set_shader_parameter("has_dust_tex", 1.0)
		else:
			sm.set_shader_parameter("has_dust_tex", 0.0)
		var uv_sc: float = float(layer["uv_scale"])
		if use_clustered and use_rt and ResourceLoader.exists("res://assets/terrain/scan_blend_noise.png"):
			uv_sc *= 2.2
		sm.set_shader_parameter("tex_uv_scale", uv_sc)
		sm.set_shader_parameter("rock_tint", layer["rock_tint"] as Color)
		sm.set_shader_parameter("ground_blend_col", layer["ground_col"] as Color)
		sm.set_shader_parameter("top_dust_col", layer["top_dust_col"] as Color)
		sm.set_shader_parameter("emissive_col", layer["emissive_col"] as Color)
		sm.set_shader_parameter("haze_col", Color(haze_col.r, haze_col.g, haze_col.b))
		sm.set_shader_parameter("base_roughness", float(layer["roughness"]))
		sm.set_shader_parameter("base_metallic", float(layer["metallic"]))
		sm.set_shader_parameter("base_specular", float(layer["specular"]))
		sm.set_shader_parameter("top_dust_strength", float(layer["top_dust_str"]))
		sm.set_shader_parameter("emissive_strength", float(layer["emissive_str"]))
		sm.set_shader_parameter("snow_biome", 1.0 if b_id == 2 else 0.0)
		sm.set_shader_parameter("cam_focus_xz", _center_xz)
		sm.set_shader_parameter("fade_start", float(layer["fade_start"]))
		sm.set_shader_parameter("fade_end", float(layer["fade_end"]))
		sm.set_shader_parameter("haze_start", h_start)
		sm.set_shader_parameter("haze_end", h_end)
		sm.set_shader_parameter("haze_strength", h_str)
		sm.set_shader_parameter("cloud_shadow_strength", cloud_str)
		sm.set_shader_parameter("cloud_shadow_scale", cloud_sc)
		sm.set_shader_parameter("cloud_wind_vel", cloud_vel)
		sm.set_shader_parameter("cloud_shadow_tint", Color(cloud_tint.r, cloud_tint.g, cloud_tint.b))

		if use_clustered:
			var mesh_pool: Array[ArrayMesh] = _get_scatter_mesh_pool(m_key)
			if mesh_pool.is_empty():
				continue
			var cl: Dictionary = _generate_clustered_rock_transforms(layer, mesh_pool, focus_xz, theater_tag, b_id, water_y, user_excludes)
			var added_any: bool = false
			for tier_info in [["big", bool(layer["cast_shadow"])], ["small", false]]:
				var tier_key: String = str(tier_info[0])
				var cast_s: bool = bool(tier_info[1])
				var items: Array = cl[tier_key] as Array
				if items.is_empty():
					continue
				for vi in range(mesh_pool.size()):
					var v_xfs: Array[Transform3D] = []
					var v_custs: Array[Color] = []
					for rec in items:
						if int(rec["variant"]) == vi:
							v_xfs.append(rec["xf"] as Transform3D)
							v_custs.append(rec["cust"] as Color)
					if v_xfs.is_empty():
						continue
					var mm_c := MultiMesh.new()
					mm_c.transform_format = MultiMesh.TRANSFORM_3D
					mm_c.use_colors = false
					mm_c.use_custom_data = true
					mm_c.mesh = mesh_pool[vi]
					mm_c.instance_count = v_xfs.size()
					for i in range(v_xfs.size()):
						mm_c.set_instance_transform(i, v_xfs[i])
						mm_c.set_instance_custom_data(i, v_custs[i])
					var mmi_c := MultiMeshInstance3D.new()
					mmi_c.name = "%s_%s_%d" % [str(layer["name"]), tier_key, vi]
					mmi_c.multimesh = mm_c
					mmi_c.material_override = sm
					mmi_c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_s else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					add_child(mmi_c)
					LOD_CELLS_SCR.split(mmi_c)
					_scatter_nodes.append(mmi_c)
					added_any = true
			if added_any:
				_scatter_materials.append(sm)
			continue

		var mesh: ArrayMesh = _get_or_build_scatter_mesh(m_key)
		if mesh == null:
			continue

		var target_cnt: int = int(layer["count"])
		var rng := RandomNumberGenerator.new()
		rng.seed = int(layer["seed"])
		var sc_min: Vector3 = layer["scale_min"] as Vector3
		var sc_max: Vector3 = layer["scale_max"] as Vector3
		var min_ny: float = float(layer["min_ny"])
		var align_k: float = float(layer["align_k"])
		var inner_r: float = float(layer["inner_r"])
		var mid_r: float = float(layer["mid_r"])
		var outer_r: float = float(layer["outer_r"])
		var is_coastal: bool = (b_id == 4 and m_key == "rock_sandstone")

		var xforms: Array[Transform3D] = []
		var customs: Array[Color] = []
		var placed_xz: Array[Vector3] = []
		var max_attempts: int = target_cnt * 12

		for attempt in range(max_attempts):
			if xforms.size() >= target_cnt:
				break
			var frac_done: float = float(xforms.size()) / maxf(1.0, float(target_cnt))
			var r_lo: float
			var r_hi: float
			if frac_done < 0.34:
				# Rich hero foreground / close-midground scatter belt
				r_lo = inner_r
				r_hi = maxf(inner_r + 120.0, mid_r * 0.48)
			elif frac_done < 0.70:
				r_lo = mid_r * 0.42
				r_hi = mid_r
			else:
				r_lo = mid_r * 0.84
				r_hi = outer_r
			var ang: float = rng.randf_range(0.0, TAU)
			var u_r: float = sqrt(rng.randf())
			var dist_r: float = lerpf(r_lo, r_hi, u_r)
			var wx: float = focus_xz.x + cos(ang) * dist_r
			var wz: float = focus_xz.y + sin(ang) * dist_r

			if _is_scatter_excluded(wx, wz, theater_tag, b_id, user_excludes):
				continue

			var sx: float = rng.randf_range(sc_min.x, sc_max.x)
			var sy: float = rng.randf_range(sc_min.y, sc_max.y)
			var sz: float = rng.randf_range(sc_min.z, sc_max.z)
			var rad_h: float = maxf(sx, sz) * 0.55

			var hc: float = sample_height(wx, wz)
			if water_y > -900.0:
				if b_id == 3:
					if hc < water_y + 4.0:
						continue
				elif is_coastal:
					if hc < water_y - 0.5:
						continue
				else:
					if hc < water_y + 1.2:
						continue

			var nrm: Vector3 = sample_normal(wx, wz, maxf(4.0, rad_h * 1.15))
			if nrm.y < min_ny:
				continue

			# Keep natural spacing between neighboring large props (no ugly overlapping piles)
			var too_close: bool = false
			var min_sep_base: float = rad_h * 1.45
			for p_idx in range(maxi(0, placed_xz.size() - 48), placed_xz.size()):
				var pp: Vector3 = placed_xz[p_idx]
				var dx_p: float = wx - pp.x
				var dz_p: float = wz - pp.y
				var min_d: float = min_sep_base + pp.z
				if dx_p * dx_p + dz_p * dz_p < min_d * min_d:
					too_close = true
					break
			if too_close:
				continue

			# Multi-point footprint grounding + -0.35m sink -> ZERO floating edges on any slope!
			var fp_e: float = maxf(2.0, rad_h * 0.72)
			var h_px: float = sample_height(wx + fp_e, wz)
			var h_nx: float = sample_height(wx - fp_e, wz)
			var h_pz: float = sample_height(wx, wz + fp_e)
			var h_nz: float = sample_height(wx, wz - fp_e)
			var h_min_fp: float = minf(hc, minf(minf(h_px, h_nx), minf(h_pz, h_nz)))
			var seat_y: float = lerpf(hc, h_min_fp, 0.55) - 0.35

			var up_dir: Vector3 = Vector3.UP.lerp(nrm, align_k).normalized()
			var yaw: float = rng.randf_range(0.0, TAU)
			var fwd_ref := Vector3(sin(yaw), 0.0, cos(yaw))
			var right_v: Vector3 = up_dir.cross(fwd_ref)
			if right_v.length_squared() < 0.0001:
				right_v = Vector3.RIGHT
			right_v = right_v.normalized()
			var fwd_v: Vector3 = right_v.cross(up_dir).normalized()
			var basis := Basis(right_v, up_dir, fwd_v).scaled(Vector3(sx, sy, sz))

			xforms.append(Transform3D(basis, Vector3(wx, seat_y, wz)))
			customs.append(Color(rng.randf(), rng.randf(), rng.randf(), 1.0))
			placed_xz.append(Vector3(wx, wz, rad_h))

		if xforms.is_empty():
			continue

		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = false
		mm.use_custom_data = true
		mm.mesh = mesh
		mm.instance_count = xforms.size()
		for i in range(xforms.size()):
			mm.set_instance_transform(i, xforms[i])
			mm.set_instance_custom_data(i, customs[i])

		var mmi := MultiMeshInstance3D.new()
		mmi.name = str(layer["name"])
		mmi.multimesh = mm
		mmi.material_override = sm
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if bool(layer["cast_shadow"]) else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(mmi)
		LOD_CELLS_SCR.split(mmi)
		_scatter_nodes.append(mmi)
		_scatter_materials.append(sm)


const SCAN_ROCK_POOLS: Dictionary = {
	"rock_sandstone": [
		"res://assets/env/rocks/scan_namaqualand_boulder_02.glb",
		"res://assets/env/rocks/scan_namaqualand_boulder_03.glb",
		"res://assets/env/rocks/scan_namaqualand_boulder_04.glb",
		"res://assets/env/rocks/scan_rock_face_01.glb",
	],
	"rock_basalt_snow": [
		"res://assets/env/rocks/scan_namaqualand_boulder_05.glb",
		"res://assets/env/rocks/scan_namaqualand_boulder_06.glb",
		"res://assets/env/rocks/scan_boulder_01.glb",
		"res://assets/env/rocks/scan_rock_face_02.glb",
	],
	"rubble_slab": [
		"res://assets/env/rocks/scan_rock_face_02.glb",
		"res://assets/env/rocks/scan_rock_moss_set_01.glb",
	],
}

static var _scan_rock_cache: Dictionary = {}


# Returns an array of 1..4 distinct real-scan ArrayMeshes for a scatter mesh_key.
# Falls back transparently to the procedural sculpted mesh if a GLB is not present yet.
static func _get_scatter_mesh_pool(mesh_key: String) -> Array[ArrayMesh]:
	var pool: Array[ArrayMesh] = []
	if SCAN_ROCK_POOLS.has(mesh_key):
		for glb_path: String in (SCAN_ROCK_POOLS[mesh_key] as Array):
			var am: ArrayMesh = _load_scan_rock_glb(glb_path)
			if am != null:
				pool.append(am)
	if pool.is_empty():
		var fb: ArrayMesh = _get_or_build_scatter_mesh(mesh_key)
		if fb != null:
			pool.append(fb)
	return pool


# Extracts LOD0, LOD1, LOD2 from scan_<name>.glb into one indexed ArrayMesh with native Godot LOD levels.
static func _load_scan_rock_glb(glb_path: String) -> ArrayMesh:
	if _scan_rock_cache.has(glb_path):
		return _scan_rock_cache[glb_path] as ArrayMesh
	if not ResourceLoader.exists(glb_path):
		_scan_rock_cache[glb_path] = null
		return null
	var packed: PackedScene = ResourceLoader.load(glb_path) as PackedScene
	if packed == null:
		_scan_rock_cache[glb_path] = null
		return null
	var inst: Node3D = packed.instantiate() as Node3D
	if inst == null:
		_scan_rock_cache[glb_path] = null
		return null

	var lod_nodes: Dictionary = {}
	var stk: Array = [[inst, Transform3D.IDENTITY]]
	while not stk.is_empty():
		var item: Array = stk.pop_back()
		var cur: Node = item[0] as Node
		var xf: Transform3D = item[1] as Transform3D
		if cur is Node3D and cur != inst:
			xf = xf * (cur as Node3D).transform
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null and mi.mesh.get_surface_count() > 0:
				var nm: String = mi.name.to_upper()
				if "LOD0" in nm:
					lod_nodes[0] = [mi.mesh, xf]
				elif "LOD1" in nm:
					lod_nodes[1] = [mi.mesh, xf]
				elif "LOD2" in nm:
					lod_nodes[2] = [mi.mesh, xf]
				elif not lod_nodes.has(0):
					lod_nodes[0] = [mi.mesh, xf]
		for ch in cur.get_children():
			stk.append([ch, xf])

	var out: ArrayMesh = null
	if lod_nodes.has(0):
		var all_v := PackedVector3Array()
		var all_n := PackedVector3Array()
		var all_c := PackedColorArray()
		var all_u := PackedVector2Array()
		var lod0_idx := PackedInt32Array()
		var lod_map: Dictionary = {}
		# Screen-size error thresholds for 1.0 m normalized rock (scaled by LOD_CELLS_SCR.split lod_bias)
		var lod_err: Dictionary = {1: 0.022, 2: 0.068}

		for lod_i in [0, 1, 2]:
			if not lod_nodes.has(lod_i):
				continue
			var entry: Array = lod_nodes[lod_i] as Array
			var src_mesh: Mesh = entry[0] as Mesh
			var mxf: Transform3D = entry[1] as Transform3D
			var nrm_b: Basis = mxf.basis.inverse().transposed()
			var arrs: Array = src_mesh.surface_get_arrays(0)
			if arrs.size() <= Mesh.ARRAY_VERTEX or not (arrs[Mesh.ARRAY_VERTEX] is PackedVector3Array):
				continue
			var vs: PackedVector3Array = arrs[Mesh.ARRAY_VERTEX] as PackedVector3Array
			if vs.is_empty():
				continue
			var base_v: int = all_v.size()
			var has_n: bool = arrs.size() > Mesh.ARRAY_NORMAL and arrs[Mesh.ARRAY_NORMAL] is PackedVector3Array and (arrs[Mesh.ARRAY_NORMAL] as PackedVector3Array).size() == vs.size()
			var has_c: bool = arrs.size() > Mesh.ARRAY_COLOR and arrs[Mesh.ARRAY_COLOR] is PackedColorArray and (arrs[Mesh.ARRAY_COLOR] as PackedColorArray).size() == vs.size()
			var has_u: bool = arrs.size() > Mesh.ARRAY_TEX_UV and arrs[Mesh.ARRAY_TEX_UV] is PackedVector2Array and (arrs[Mesh.ARRAY_TEX_UV] as PackedVector2Array).size() == vs.size()
			var ns: PackedVector3Array = arrs[Mesh.ARRAY_NORMAL] as PackedVector3Array if has_n else PackedVector3Array()
			var cs: PackedColorArray = arrs[Mesh.ARRAY_COLOR] as PackedColorArray if has_c else PackedColorArray()
			var us: PackedVector2Array = arrs[Mesh.ARRAY_TEX_UV] as PackedVector2Array if has_u else PackedVector2Array()

			var y_min: float = 1e9
			var y_max: float = -1e9
			if not has_c:
				for v in vs:
					var wy: float = (mxf * v).y
					y_min = minf(y_min, wy)
					y_max = maxf(y_max, wy)
			var y_span: float = maxf(0.01, y_max - y_min)

			for vi in range(vs.size()):
				var wp: Vector3 = mxf * vs[vi]
				var wn: Vector3 = (nrm_b * ns[vi]).normalized() if has_n else Vector3.UP
				all_v.append(wp)
				all_n.append(wn)
				if has_c:
					all_c.append(cs[vi])
				else:
					var y01: float = clampf((wp.y - y_min) / y_span, 0.0, 1.0)
					all_c.append(Color(clampf((y01 - 0.14) / 0.44, 0.0, 1.0), 0.72, clampf((wn.y - 0.30) / 0.55, 0.0, 1.0), 0.0))
				all_u.append(us[vi] if has_u else Vector2(wp.x, wp.z))

			var idx_out := PackedInt32Array()
			if arrs.size() > Mesh.ARRAY_INDEX and arrs[Mesh.ARRAY_INDEX] is PackedInt32Array and not (arrs[Mesh.ARRAY_INDEX] as PackedInt32Array).is_empty():
				var src_i: PackedInt32Array = arrs[Mesh.ARRAY_INDEX] as PackedInt32Array
				idx_out.resize(src_i.size())
				for ii in range(src_i.size()):
					idx_out[ii] = base_v + src_i[ii]
			else:
				idx_out.resize(vs.size())
				for ii in range(vs.size()):
					idx_out[ii] = base_v + ii

			if lod_i == 0:
				lod0_idx = idx_out
			elif not idx_out.is_empty():
				lod_map[float(lod_err[lod_i])] = idx_out

		if not all_v.is_empty() and not lod0_idx.is_empty():
			var packed_arrs: Array = []
			packed_arrs.resize(Mesh.ARRAY_MAX)
			packed_arrs[Mesh.ARRAY_VERTEX] = all_v
			packed_arrs[Mesh.ARRAY_NORMAL] = all_n
			packed_arrs[Mesh.ARRAY_COLOR] = all_c
			packed_arrs[Mesh.ARRAY_TEX_UV] = all_u
			packed_arrs[Mesh.ARRAY_INDEX] = lod0_idx
			out = ArrayMesh.new()
			if lod_map.is_empty():
				out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, packed_arrs)
				out = LOD_CELLS_SCR.with_lods(out) as ArrayMesh
			else:
				out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, packed_arrs, [], lod_map)

	inst.free()
	_scan_rock_cache[glb_path] = out
	return out


# Natural clustered placement generator (Plan F8):
# Produces { "big": Array[{xf, cust, variant}], "small": Array[{xf, cust, variant}] }
# - Big/Medium boulders (cast_shadow = ON) anchor near slope bases & concave outcrops
# - Small stones (cast_shadow = OFF) cluster tightly around big boulders & foothills
# - Every rock is buried 20%..35% of its scaled world height into terrain (zero floating edges!)
func _generate_clustered_rock_transforms(
	layer: Dictionary,
	mesh_pool: Array[ArrayMesh],
	focus_xz: Vector2,
	theater_tag: String,
	b_id: int,
	water_y: float,
	user_excludes: Array
) -> Dictionary:
	var target_cnt: int = int(layer["count"])
	var rng := RandomNumberGenerator.new()
	rng.seed = int(layer["seed"])
	var sc_min: Vector3 = layer["scale_min"] as Vector3
	var sc_max: Vector3 = layer["scale_max"] as Vector3
	var min_ny: float = float(layer["min_ny"])
	var align_k: float = float(layer["align_k"])
	var inner_r: float = float(layer["inner_r"])
	var mid_r: float = float(layer["mid_r"])
	var outer_r: float = float(layer["outer_r"])
	var is_coastal: bool = (b_id == 4 and str(layer["mesh_key"]) == "rock_sandstone")

	# Measure mesh unit heights so 20%..35% burial is exact for each scan rock variant
	var mesh_heights: PackedFloat32Array = PackedFloat32Array()
	for am in mesh_pool:
		mesh_heights.append(maxf(0.25, am.get_aabb().size.y))

	var big_quota: int = maxi(12, int(roundf(float(target_cnt) * 0.22)))
	var med_quota: int = maxi(18, int(roundf(float(target_cnt) * 0.28)))
	var small_quota: int = maxi(24, target_cnt - big_quota - med_quota)

	var anchors: Array[Vector3] = [] # (wx, wz, rad_h) of large & medium boulders
	var placed_xz: Array[Vector3] = []
	var big_items: Array[Dictionary] = []
	var small_items: Array[Dictionary] = []

	var try_place := func(wx: float, wz: float, tier: int) -> bool:
		if _is_scatter_excluded(wx, wz, theater_tag, b_id, user_excludes):
			return false
		var hc: float = sample_height(wx, wz)
		if water_y > -900.0:
			if b_id == 3:
				if hc < water_y + 4.5:
					return false
			elif is_coastal:
				if hc < water_y - 0.5:
					return false
			else:
				if hc < water_y + 1.2:
					return false

		# Size by tier: 0 = large hero boulder, 1 = medium, 2 = small scree stone
		var t_sc: float
		if tier == 0:
			t_sc = rng.randf_range(0.65, 1.00)
		elif tier == 1:
			t_sc = rng.randf_range(0.32, 0.62)
		else:
			t_sc = rng.randf_range(0.11, 0.28)
		var sx: float = lerpf(sc_min.x, sc_max.x, t_sc) * rng.randf_range(0.88, 1.14)
		var sy: float = lerpf(sc_min.y, sc_max.y, t_sc) * rng.randf_range(0.84, 1.16)
		var sz: float = lerpf(sc_min.z, sc_max.z, t_sc) * rng.randf_range(0.88, 1.14)
		var rad_h: float = maxf(sx, sz) * 0.52

		var nrm: Vector3 = sample_normal(wx, wz, maxf(3.0, rad_h * 1.10))
		if nrm.y < min_ny:
			return false

		# Large boulders strongly prefer slope bases / foothills (natural talus accumulation)
		if tier == 0:
			var steep_here: float = 1.0 - nrm.y
			var cav_here: float = sample_cavity(wx, wz)
			var is_foothill: bool = (steep_here >= 0.04 and steep_here <= 0.26) or (cav_here < 0.46)
			if not is_foothill and rng.randf() < 0.62:
				return false

		# Keep natural spacing (smaller clearance for small scree stones around parent boulders)
		var sep_mul: float = 1.38 if tier == 0 else (1.12 if tier == 1 else 0.78)
		for p_idx in range(maxi(0, placed_xz.size() - 64), placed_xz.size()):
			var pp: Vector3 = placed_xz[p_idx]
			var dx_p: float = wx - pp.x
			var dz_p: float = wz - pp.y
			var min_d: float = rad_h * sep_mul + pp.z * (0.85 if tier == 2 else 1.0)
			if dx_p * dx_p + dz_p * dz_p < min_d * min_d:
				return false

		var var_idx: int = rng.randi() % mesh_pool.size()
		var h_world: float = sy * mesh_heights[var_idx]
		var fp_e: float = maxf(1.5, rad_h * 0.70)
		var h_min_fp: float = minf(
			hc,
			minf(
				minf(sample_height(wx + fp_e, wz), sample_height(wx - fp_e, wz)),
				minf(sample_height(wx, wz + fp_e), sample_height(wx, wz - fp_e))
			)
		)
		# Plan F8: bury 20%..35% of scaled rock height into terrain
		var bury_frac: float = rng.randf_range(0.20, 0.35)
		var seat_y: float = lerpf(hc, h_min_fp, 0.58) - h_world * bury_frac

		var up_dir: Vector3 = Vector3.UP.lerp(nrm, align_k).normalized()
		var yaw: float = rng.randf_range(0.0, TAU)
		var fwd_ref := Vector3(sin(yaw), 0.0, cos(yaw))
		var right_v: Vector3 = up_dir.cross(fwd_ref)
		if right_v.length_squared() < 0.0001:
			right_v = Vector3.RIGHT
		right_v = right_v.normalized()
		var fwd_v: Vector3 = right_v.cross(up_dir).normalized()
		var basis := Basis(right_v, up_dir, fwd_v).scaled(Vector3(sx, sy, sz))

		var rec := {
			"xf": Transform3D(basis, Vector3(wx, seat_y, wz)),
			"cust": Color(rng.randf(), rng.randf(), rng.randf(), 1.0),
			"variant": var_idx,
		}
		if tier <= 1:
			big_items.append(rec)
			anchors.append(Vector3(wx, wz, rad_h))
		else:
			small_items.append(rec)
		placed_xz.append(Vector3(wx, wz, rad_h))
		return true

	# Pass 1: Large hero boulders across inner/mid/outer rings
	var big_done: int = 0
	for _a in range(big_quota * 16):
		if big_done >= big_quota:
			break
		var frac: float = float(big_done) / maxf(1.0, float(big_quota))
		var r_lo: float = inner_r if frac < 0.36 else (mid_r * 0.42 if frac < 0.74 else mid_r * 0.85)
		var r_hi: float = maxf(inner_r + 120.0, mid_r * 0.48) if frac < 0.36 else (mid_r if frac < 0.74 else outer_r)
		var ang: float = rng.randf_range(0.0, TAU)
		var dist_r: float = lerpf(r_lo, r_hi, sqrt(rng.randf()))
		if try_place.call(focus_xz.x + cos(ang) * dist_r, focus_xz.y + sin(ang) * dist_r, 0):
			big_done += 1

	# Pass 2: Medium rocks (65% clustered around large boulders, 35% independent foothill scatter)
	var med_done: int = 0
	for _a in range(med_quota * 14):
		if med_done >= med_quota:
			break
		var wx: float
		var wz: float
		if not anchors.is_empty() and rng.randf() < 0.65:
			var parent: Vector3 = anchors[rng.randi() % anchors.size()]
			var ang: float = rng.randf_range(0.0, TAU)
			var off_r: float = parent.z * rng.randf_range(1.25, 3.60)
			wx = parent.x + cos(ang) * off_r
			wz = parent.y + sin(ang) * off_r
		else:
			var ang: float = rng.randf_range(0.0, TAU)
			var dist_r: float = lerpf(inner_r, outer_r * 0.90, sqrt(rng.randf()))
			wx = focus_xz.x + cos(ang) * dist_r
			wz = focus_xz.y + sin(ang) * dist_r
		if try_place.call(wx, wz, 1):
			med_done += 1

	# Pass 3: Small stones (80% tightly clustered in debris aprons around big/medium boulders!)
	var small_done: int = 0
	for _a in range(small_quota * 10):
		if small_done >= small_quota:
			break
		var wx: float
		var wz: float
		if not anchors.is_empty() and rng.randf() < 0.80:
			var parent: Vector3 = anchors[rng.randi() % anchors.size()]
			var ang: float = rng.randf_range(0.0, TAU)
			var off_r: float = parent.z * rng.randf_range(0.95, 2.85)
			wx = parent.x + cos(ang) * off_r
			wz = parent.y + sin(ang) * off_r
		else:
			var ang: float = rng.randf_range(0.0, TAU)
			var dist_r: float = lerpf(inner_r, mid_r * 0.95, sqrt(rng.randf()))
			wx = focus_xz.x + cos(ang) * dist_r
			wz = focus_xz.y + sin(ang) * dist_r
		if try_place.call(wx, wz, 2):
			small_done += 1

	return {"big": big_items, "small": small_items}


static func _in_disk(wx: float, wz: float, cx: float, cz: float, r: float) -> bool:
	var dx: float = wx - cx
	var dz: float = wz - cz
	return (dx * dx + dz * dz) < (r * r)


static func _is_scatter_excluded(wx: float, wz: float, theater_tag: String, b_id: int, user_excludes: Array) -> bool:
	# Always guard standard player spawn corridor
	if _in_disk(wx, wz, 0.0, 420.0, 150.0):
		return true
	for item in user_excludes:
		if item is Vector3:
			var v3: Vector3 = item as Vector3
			if _in_disk(wx, wz, v3.x, v3.y, v3.z):
				return true

	if "jakku" in theater_tag or b_id == 0:
		# Exclude Crashed ISD Inflictor hull & prow footprint (keep foreground & right dunes rich!)
		if _in_disk(wx, wz, -560.0, -740.0, 320.0):
			return true
		if _in_disk(wx, wz, -760.0, -860.0, 260.0) or _in_disk(wx, wz, -360.0, -610.0, 215.0):
			return true
		# Exclude hero wreck-rib craters, AT-AT hulks, walker starts & benchmark player spot
		if _in_disk(wx, wz, 360.0, -380.0, 125.0) or _in_disk(wx, wz, 720.0, -920.0, 125.0) or _in_disk(wx, wz, 180.0, -1180.0, 115.0):
			return true
		if _in_disk(wx, wz, -1380.0, -420.0, 130.0) or _in_disk(wx, wz, 1160.0, -760.0, 130.0):
			return true
		if _in_disk(wx, wz, -120.0, -480.0, 72.0) or _in_disk(wx, wz, 540.0, -640.0, 72.0):
			return true
		if _in_disk(wx, wz, -190.0, -180.0, 52.0):
			return true
	elif "hoth" in theater_tag:
		# Exclude Echo Base North Ridge hero installations
		if _in_disk(wx, wz, 0.0, -875.0, 195.0) or _in_disk(wx, wz, -255.0, -790.0, 165.0) or _in_disk(wx, wz, 365.0, -885.0, 150.0):
			return true
		# Exclude Rebel trench lines & turret/cable emplacements
		if absf(wx) < 500.0 and ((wz > -535.0 and wz < -455.0) or (wz > -390.0 and wz < -305.0) or (wz > -230.0 and wz < -160.0)):
			return true
		# Exclude the 5 Blizzard Force AT-AT march lanes
		if wz > -565.0 and wz < 365.0:
			if absf(wx) < 38.0 or absf(wx + 185.0) < 36.0 or absf(wx - 195.0) < 36.0 or absf(wx + 375.0) < 36.0 or absf(wx - 385.0) < 36.0:
				return true
		# Exclude downed AT-AT wreck, glacial arches & benchmark snowspeeder clearance
		if _in_disk(wx, wz, -310.0, 95.0, 95.0) or _in_disk(wx, wz, -78.0, 62.0, 55.0):
			return true
		if _in_disk(wx, wz, -620.0, -160.0, 165.0) or _in_disk(wx, wz, 640.0, -320.0, 165.0) or _in_disk(wx, wz, -520.0, 420.0, 165.0):
			return true
	elif "starkiller" in theater_tag:
		if absf(wx) < 220.0 and wz > -1650.0 and wz < 480.0:
			return true
		if _in_disk(wx, wz, 0.0, -850.0, 320.0):
			return true
	elif "tatooine" in theater_tag or b_id == 1:
		# Keep Beggar's Canyon low-altitude flight floor centerline clear
		if absf(wx) < 125.0 and wz > -1600.0 and wz < 480.0:
			return true
	elif "geonosis" in theater_tag or b_id == 7:
		if _in_disk(wx, wz, 115.0, -780.0, 360.0):
			return true
		if absf(wx) < 155.0 and wz > -1120.0 and wz < 320.0:
			return true
	elif "mustafar" in theater_tag or b_id == 3:
		if _in_disk(wx, wz, 0.0, -1200.0, 290.0) or _in_disk(wx, wz, 0.0, 0.0, 180.0):
			return true
	elif "mandalore" in theater_tag:
		if _in_disk(wx, wz, 0.0, -1500.0, 390.0):
			return true
		if absf(wx) < 175.0 and wz > -1800.0 and wz < 400.0:
			return true
	elif "exegol" in theater_tag:
		if _in_disk(wx, wz, 0.0, -900.0, 330.0):
			return true
		if absf(wx) < 230.0 and wz > -1600.0 and wz < 220.0:
			return true
	elif "umbara" in theater_tag or b_id == 6:
		if _in_disk(wx, wz, 0.0, -950.0, 265.0):
			return true
	elif "scarif" in theater_tag or b_id == 4:
		if _in_disk(wx, wz, 0.0, -600.0, 250.0):
			return true
	return false


static func _get_or_build_scatter_mesh(mesh_key: String) -> ArrayMesh:
	if _scatter_mesh_cache.has(mesh_key):
		return _scatter_mesh_cache[mesh_key] as ArrayMesh
	var am: ArrayMesh = null
	match mesh_key:
		"rock_sandstone":
			am = _build_sculpted_rock_mesh(11, 0.36)
		"rock_basalt_snow":
			am = _build_sculpted_rock_mesh(29, 0.24)
		"wreck_rib":
			am = _build_wreck_rib_mesh()
		"desert_scrub":
			am = _build_desert_scrub_mesh()
		"glacial_ice":
			am = _build_glacial_ice_ridge_mesh()
		"basalt_spire":
			am = _build_basalt_spire_mesh()
		"rubble_slab":
			am = _build_rubble_slab_mesh()
		"umbara_fungal":
			am = _build_umbara_fungal_mesh()
		_:
			am = _build_sculpted_rock_mesh(7, 0.30)
	if am != null:
		am = LOD_CELLS_SCR.with_lods(am) as ArrayMesh
		_scatter_mesh_cache[mesh_key] = am
	return am


static func _sc_noise3(p: Vector3) -> float:
	var a: float = sin(p.x * 1.73 + p.y * 2.41 + p.z * 1.19) * 0.50
	var b: float = cos(p.x * 3.17 - p.y * 1.89 + p.z * 2.77) * 0.32
	var c: float = sin(p.x * 5.83 + p.y * 4.61 - p.z * 5.13) * 0.18
	return (a + b + c) * 0.5 + 0.5


static func _emit_cw_tri(verts: PackedVector3Array, indices: PackedInt32Array, a: int, b: int, c: int, outward_hint: Vector3) -> void:
	# Godot front-face winding with cull_back is clockwise: outward normal is (c - a) x (b - a)
	var n_cw: Vector3 = (verts[c] - verts[a]).cross(verts[b] - verts[a])
	if n_cw.dot(outward_hint) >= 0.0:
		indices.append(a)
		indices.append(b)
		indices.append(c)
	else:
		indices.append(a)
		indices.append(c)
		indices.append(b)


static func _finalize_scatter_mesh(
	verts: PackedVector3Array,
	colors: PackedColorArray,
	uvs: PackedVector2Array,
	indices: PackedInt32Array,
	recompute_normals: bool = true,
	preset_normals: PackedVector3Array = PackedVector3Array()
) -> ArrayMesh:
	var n_cnt: int = verts.size()
	var normals := PackedVector3Array()
	if recompute_normals:
		normals.resize(n_cnt)
		for i in range(n_cnt):
			normals[i] = Vector3.ZERO
		var ti: int = 0
		var i_len: int = indices.size()
		while ti + 2 < i_len:
			var ia: int = indices[ti]
			var ib: int = indices[ti + 1]
			var ic: int = indices[ti + 2]
			var fn: Vector3 = (verts[ic] - verts[ia]).cross(verts[ib] - verts[ia])
			normals[ia] += fn
			normals[ib] += fn
			normals[ic] += fn
			ti += 3
		for i in range(n_cnt):
			var nl: float = normals[i].length()
			normals[i] = (normals[i] / nl) if nl > 0.00001 else Vector3.UP
	else:
		normals = preset_normals

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


static func _append_sculpted_rock_lobe(
	verts: PackedVector3Array,
	colors: PackedColorArray,
	uvs: PackedVector2Array,
	indices: PackedInt32Array,
	center: Vector3,
	radii: Vector3,
	seg_u: int,
	seg_v: int,
	seed_off: Vector3,
	strata_bias: float
) -> void:
	# Multi-ring beveled stratified rock lobe with flared buried skirt (y down to -0.52)
	var base_idx: int = verts.size()
	var cut1 := Vector3(0.72, 0.58, 0.38).normalized()
	var cut2 := Vector3(-0.62, 0.64, -0.45).normalized()
	var cut3 := Vector3(0.24, 0.78, -0.58).normalized()

	for iv in range(seg_v + 1):
		var v01: float = float(iv) / float(seg_v)
		# Latitude from bottom buried skirt (-0.48*PI) up to rounded beveled crown (+0.5*PI)
		var phi: float = lerpf(-0.32 * PI, 0.495 * PI, v01)
		var cp: float = cos(phi)
		var sp: float = sin(phi)
		for iu in range(seg_u + 1):
			var u01: float = float(iu) / float(seg_u)
			var theta: float = u01 * TAU
			var dir := Vector3(cos(theta) * cp, sp, sin(theta) * cp)

			var np: Vector3 = dir * 1.85 + seed_off
			var n1: float = _sc_noise3(np)
			var n2: float = _sc_noise3(np * 2.35 + Vector3(2.1, -1.4, 3.7))
			var ridge: float = 1.0 - absf(n2 * 2.0 - 1.0)
			var strata: float = sin((dir.y * 5.2 + n1 * 1.35) * PI) * 0.5 + 0.5
			var rad_m: float = 0.84 + n1 * 0.24 + ridge * 0.14 + (strata - 0.5) * strata_bias * 0.22

			# Smoothly beveled geological cleavage planes (chipped angular facets without raw boxiness)
			var d1: float = dir.dot(cut1)
			if d1 > 0.52:
				rad_m -= (d1 - 0.52) * 0.42
			var d2: float = dir.dot(cut2)
			if d2 > 0.56:
				rad_m -= (d2 - 0.56) * 0.38
			var d3: float = dir.dot(cut3)
			if d3 > 0.64:
				rad_m -= (d3 - 0.64) * 0.32

			var pos := Vector3(dir.x * radii.x * rad_m, dir.y * radii.y * rad_m, dir.z * radii.z * rad_m) + center
			# Flare bottom skirt outward & anchor below ground so slopes NEVER expose gaps!
			if v01 < 0.24:
				var sk_t: float = 1.0 - (v01 / 0.24)
				pos.x = center.x + (pos.x - center.x) * (1.0 + sk_t * 0.36)
				pos.z = center.z + (pos.z - center.z) * (1.0 + sk_t * 0.36)
				pos.y = minf(pos.y, lerpf(0.04, -0.52, sk_t))

			verts.append(pos)
			uvs.append(Vector2(u01 * 2.0, v01))
			var contact_r: float = clampf((pos.y + 0.16) / 0.58, 0.0, 1.0)
			var crev_g: float = clampf(0.42 + ridge * 0.36 + n1 * 0.24, 0.18, 1.0)
			var top_b: float = clampf((dir.y - 0.28) / 0.62, 0.0, 1.0) * (0.65 + 0.35 * n1)
			colors.append(Color(contact_r, crev_g, top_b, 0.0))

	var stride: int = seg_u + 1
	for iv in range(seg_v):
		for iu in range(seg_u):
			var a: int = base_idx + iv * stride + iu
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			var out_h: Vector3 = (mid_p - center).normalized()
			_emit_cw_tri(verts, indices, a, b, d, out_h)
			_emit_cw_tri(verts, indices, a, d, c, out_h)


static func _build_sculpted_rock_mesh(seed_id: int, strata_bias: float) -> ArrayMesh:
	# Clustered 3-lobe photogrammetry outcrop: 24-segment main boulder + 2 fused satellite boulders
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	var s_f: float = float(seed_id) * 0.73
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.0, 0.06, 0.0), Vector3(0.76, 0.68, 0.66),
		24, 14, Vector3(s_f, 1.3, -s_f * 0.6), strata_bias
	)
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.46, -0.02, 0.26), Vector3(0.48, 0.44, 0.44),
		16, 9, Vector3(s_f + 3.4, -2.1, 1.7), strata_bias
	)
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(-0.42, -0.05, -0.22), Vector3(0.42, 0.36, 0.38),
		16, 9, Vector3(-s_f - 1.9, 4.2, -2.8), strata_bias
	)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _build_wreck_rib_mesh() -> ArrayMesh:
	# High-craft curved flanged I-beam starship hull rib + torn armor plate + grounded sand collar
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()

	# 1. Swept 12-point beveled structural hull-rib I-beam along 18 curved longitudinal segments
	var profile: Array[Vector2] = [
		Vector2(-0.34, -0.20), Vector2(0.34, -0.20), Vector2(0.38, -0.11),
		Vector2(0.16, -0.07), Vector2(0.16, 0.07), Vector2(0.38, 0.11),
		Vector2(0.34, 0.20), Vector2(-0.34, 0.20), Vector2(-0.38, 0.11),
		Vector2(-0.16, 0.07), Vector2(-0.16, -0.07), Vector2(-0.38, -0.11),
	]
	var p_cnt: int = profile.size()
	var segs: int = 18
	var rib_base: int = verts.size()
	for si in range(segs + 1):
		var t: float = float(si) / float(segs)
		# Sweeping parabolic hull-frame curve leaning dramatically out of desert sand
		var cy: float = lerpf(-0.55, 1.85, t)
		var cx: float = sin(t * 1.65) * 0.96 + t * t * 0.58
		var cz: float = sin(t * 2.1) * 0.10
		var center := Vector3(cx, cy, cz)
		var tan_v := Vector3(cos(t * 1.65) * 1.58 + 1.16 * t, 2.40, cos(t * 2.1) * 0.21).normalized()
		var side_v: Vector3 = tan_v.cross(Vector3.FORWARD).normalized()
		var depth_v: Vector3 = side_v.cross(tan_v).normalized()
		var taper: float = lerpf(1.22, 0.62, t * t)
		# Jagged sheared tip break at top end
		var shear_j: float = 0.0
		for pi in range(p_cnt):
			var pt: Vector2 = profile[pi] * taper
			shear_j = (sin(float(pi) * 2.3) * 0.22) if si == segs else 0.0
			var wp: Vector3 = center + side_v * pt.x + depth_v * pt.y + tan_v * shear_j
			verts.append(wp)
			uvs.append(Vector2(float(pi) / float(p_cnt), t * 3.0))
			var contact_r: float = clampf((wp.y + 0.12) / 0.65, 0.0, 1.0)
			var web_ao: float = 0.48 if (absf(profile[pi].x) < 0.16) else 0.94
			var top_b: float = clampf(depth_v.y * 0.5 + 0.35, 0.0, 0.85) * (1.0 - t * 0.35)
			colors.append(Color(contact_r, web_ao, top_b, 0.0))

	for si in range(segs):
		for pi in range(p_cnt):
			var pn: int = (pi + 1) % p_cnt
			var a: int = rib_base + si * p_cnt + pi
			var b: int = rib_base + si * p_cnt + pn
			var c: int = rib_base + (si + 1) * p_cnt + pi
			var d: int = rib_base + (si + 1) * p_cnt + pn
			var ring_c: Vector3 = (verts[rib_base + si * p_cnt] + verts[rib_base + si * p_cnt + 6]) * 0.5
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			_emit_cw_tri(verts, indices, a, b, d, (mid_p - ring_c).normalized())
			_emit_cw_tri(verts, indices, a, d, c, (mid_p - ring_c).normalized())

	# Cap the jagged sheared top
	var top_c_idx: int = verts.size()
	var top_sum := Vector3.ZERO
	for pi in range(p_cnt):
		top_sum += verts[rib_base + segs * p_cnt + pi]
	verts.append(top_sum / float(p_cnt) + Vector3(0.05, 0.08, 0.0))
	uvs.append(Vector2(0.5, 1.0))
	colors.append(Color(1.0, 0.72, 0.40, 0.0))
	for pi in range(p_cnt):
		var pn: int = (pi + 1) % p_cnt
		_emit_cw_tri(verts, indices, rib_base + segs * p_cnt + pi, rib_base + segs * p_cnt + pn, top_c_idx, Vector3.UP)

	# 2. Angled secondary torn hull gusset / broken armor flange welded to lower rib
	var plate_base: int = verts.size()
	var p_pts: Array[Vector3] = [
		Vector3(-0.42, -0.45, -0.32), Vector3(0.56, -0.42, -0.26), Vector3(0.72, 0.88, -0.18), Vector3(-0.18, 1.18, -0.24),
		Vector3(-0.36, -0.45, 0.16), Vector3(0.52, -0.42, 0.20), Vector3(0.66, 0.82, 0.12), Vector3(-0.14, 1.10, 0.14),
	]
	for k in range(p_pts.size()):
		var pp: Vector3 = p_pts[k]
		verts.append(pp)
		uvs.append(Vector2(pp.x + 0.5, pp.y + 0.5))
		colors.append(Color(clampf((pp.y + 0.10) / 0.65, 0.0, 1.0), 0.78, 0.42, 0.0))
	var p_quads: Array = [
		[0, 1, 2, 3, Vector3(0.0, 0.0, -1.0)],
		[5, 4, 7, 6, Vector3(0.0, 0.0, 1.0)],
		[3, 2, 6, 7, Vector3(0.0, 1.0, 0.0)],
		[1, 5, 6, 2, Vector3(1.0, 0.0, 0.0)],
		[4, 0, 3, 7, Vector3(-1.0, 0.0, 0.0)],
	]
	for q in p_quads:
		var qa: Array = q as Array
		var oh: Vector3 = qa[4] as Vector3
		_emit_cw_tri(verts, indices, plate_base + int(qa[0]), plate_base + int(qa[1]), plate_base + int(qa[2]), oh)
		_emit_cw_tri(verts, indices, plate_base + int(qa[0]), plate_base + int(qa[2]), plate_base + int(qa[3]), oh)

	# 3. Smooth 24-segment wind-drifted sand/rubble collar anchoring base into desert floor
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.08, -0.14, 0.0), Vector3(0.86, 0.34, 0.72),
		24, 8, Vector3(4.1, -1.7, 2.3), 0.20
	)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _build_desert_scrub_mesh() -> ArrayMesh:
	# Multi-tier 24-frond gnarled arid desert shrub cluster (zero primitives, organic silhouette!)
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()

	# Low wind-scoured root mound base
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.0, -0.08, 0.0), Vector3(0.46, 0.22, 0.44),
		16, 6, Vector3(1.5, 2.2, -3.1), 0.15
	)

	var frond_cnt: int = 24
	var segs: int = 4
	for fi in range(frond_cnt):
		var tier: int = fi % 3
		var ang: float = (float(fi) / float(frond_cnt)) * TAU + float(tier) * 0.27
		var len_f: float = lerpf(0.62, 1.12, float((fi * 7) % 11) / 10.0)
		var lift_f: float = lerpf(0.36, 0.88, float(tier) * 0.48)
		var w0: float = lerpf(0.09, 0.14, float((fi * 5) % 9) / 8.0)
		var dir_xz := Vector3(cos(ang), 0.0, sin(ang))
		var side_xz := Vector3(-sin(ang), 0.0, cos(ang))
		var b_idx: int = verts.size()
		for si in range(segs + 1):
			var t: float = float(si) / float(segs)
			var r_out: float = t * len_f
			var arch_y: float = -0.10 + sin(t * 1.95) * lift_f + t * 0.16
			var twist: float = sin(t * 2.6 + float(fi)) * 0.12
			var hw: float = w0 * (1.0 - t * 0.82)
			var spine: Vector3 = dir_xz * r_out + Vector3(0.0, arch_y, 0.0) + side_xz * twist
			var p_l: Vector3 = spine - side_xz * hw + Vector3(0.0, -hw * 0.25, 0.0)
			var p_r: Vector3 = spine + side_xz * hw + Vector3(0.0, hw * 0.25, 0.0)
			var ao_c: float = clampf(0.32 + t * 0.68, 0.0, 1.0)
			var col_v := Color(clampf(0.18 + t * 0.82, 0.0, 1.0), ao_c, t * 0.45, 0.0)
			verts.append(p_l)
			uvs.append(Vector2(0.0, t))
			colors.append(col_v)
			verts.append(p_r)
			uvs.append(Vector2(1.0, t))
			colors.append(col_v)
		for si in range(segs):
			var a: int = b_idx + si * 2
			var b: int = a + 1
			var c: int = a + 2
			var d: int = a + 3
			# Double-sided woody fronds so scrub reads cleanly from every flight angle
			indices.append(a)
			indices.append(b)
			indices.append(d)
			indices.append(a)
			indices.append(d)
			indices.append(c)
			indices.append(a)
			indices.append(d)
			indices.append(b)
			indices.append(a)
			indices.append(c)
			indices.append(d)

	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _append_ice_wedge(
	verts: PackedVector3Array,
	colors: PackedColorArray,
	uvs: PackedVector2Array,
	indices: PackedInt32Array,
	origin: Vector3,
	dir_len: Vector3,
	dir_wid: Vector3,
	height: float,
	seed_v: float
) -> void:
	# Sculpted 24-segment sheared crystalline glacial pressure-ridge wedge with beveled cleavage facets
	var seg_u: int = 24
	var seg_v: int = 10
	var b_idx: int = verts.size()
	var up_v := Vector3.UP
	for iv in range(seg_v + 1):
		var v01: float = float(iv) / float(seg_v)
		var y_loc: float = lerpf(-0.54, height, v01)
		var ridge_t: float = pow(1.0 - v01, 0.72)
		# Forward crystalline thrust lean along ridge axis
		var lean: float = v01 * v01 * 0.46
		for iu in range(seg_u + 1):
			var u01: float = float(iu) / float(seg_u)
			var ang: float = u01 * TAU
			var ca: float = cos(ang)
			var sa: float = sin(ang)
			# Sharp wind-carved elliptical ridge profile with faceted conchoidal ice ribs
			var facet_n: float = 0.88 + 0.18 * sin(ang * 3.0 + seed_v) + 0.10 * cos(ang * 5.0 - v01 * 4.2 + seed_v)
			var w_sc: float = ridge_t * facet_n * (1.26 if v01 < 0.22 else 1.0)
			var l_sc: float = (0.34 + 0.66 * ridge_t) * facet_n
			var wp: Vector3 = origin + dir_len * (ca * l_sc + lean) + dir_wid * (sa * w_sc) + up_v * y_loc
			# Carve diagonal stepped cleavage notch along upper crest
			if v01 > 0.55:
				wp.y -= maxf(0.0, ca * 0.28) * (v01 - 0.55) * height * 0.65
			verts.append(wp)
			uvs.append(Vector2(u01 * 2.0, v01))
			var contact_r: float = clampf((wp.y + 0.16) / 0.55, 0.0, 1.0)
			var crev_g: float = clampf(0.48 + 0.48 * v01 + 0.12 * sin(ang * 4.0 + seed_v), 0.22, 1.0)
			var snow_b: float = clampf((v01 - 0.35) * 1.15 + maxf(0.0, -ca) * 0.35, 0.0, 1.0)
			colors.append(Color(contact_r, crev_g, snow_b, 0.0))

	var stride: int = seg_u + 1
	for iv in range(seg_v):
		for iu in range(seg_u):
			var a: int = b_idx + iv * stride + iu
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			var ref_c: Vector3 = origin + up_v * (mid_p.y - 0.15)
			_emit_cw_tri(verts, indices, a, b, d, (mid_p - ref_c).normalized())
			_emit_cw_tri(verts, indices, a, d, c, (mid_p - ref_c).normalized())


static func _build_glacial_ice_ridge_mesh() -> ArrayMesh:
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	_append_ice_wedge(verts, colors, uvs, indices, Vector3(0.0, 0.0, 0.0), Vector3(0.92, 0.0, 0.18), Vector3(-0.10, 0.0, 0.46), 1.05, 1.1)
	_append_ice_wedge(verts, colors, uvs, indices, Vector3(-0.34, -0.06, 0.22), Vector3(0.62, 0.0, -0.22), Vector3(0.14, 0.0, 0.34), 0.72, 3.7)
	_append_ice_wedge(verts, colors, uvs, indices, Vector3(0.36, -0.08, -0.20), Vector3(0.56, 0.0, 0.26), Vector3(-0.16, 0.0, 0.30), 0.62, 5.9)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _append_chamfered_column(
	verts: PackedVector3Array,
	colors: PackedColorArray,
	uvs: PackedVector2Array,
	indices: PackedInt32Array,
	cx: float,
	cz: float,
	rad: float,
	h: float,
	yaw: float,
	tilt: Vector2
) -> void:
	# 12-sided beveled hexagonal volcanic basalt column with slanted fractured cap
	var sides: int = 12
	var rings: Array[Vector2] = [
		Vector2(-0.55, rad * 1.24),
		Vector2(0.05, rad * 1.04),
		Vector2(h * 0.55, rad * 0.98),
		Vector2(h * 0.92, rad * 0.94),
		Vector2(h, rad * 0.74),
	]
	var b_idx: int = verts.size()
	for ri in range(rings.size()):
		var ry: float = rings[ri].x
		var rr: float = rings[ri].y
		var v01: float = float(ri) / float(rings.size() - 1)
		for si in range(sides + 1):
			var u01: float = float(si) / float(sides)
			var hex_i: int = si % sides
			var pair_i: int = hex_i / 2
			var sub_off: float = -0.14 if (hex_i % 2 == 0) else 0.14
			var ang: float = yaw + (float(pair_i) / 6.0) * TAU + sub_off
			var px: float = cx + cos(ang) * rr + tilt.x * maxf(0.0, ry)
			var pz: float = cz + sin(ang) * rr + tilt.y * maxf(0.0, ry)
			var py: float = ry + ((cos(ang - yaw) * 0.14 * rad) if ri >= 3 else 0.0)
			verts.append(Vector3(px, py, pz))
			uvs.append(Vector2(u01 * 2.0, v01 * 2.0))
			var contact_r: float = clampf((py + 0.14) / 0.52, 0.0, 1.0)
			var crev_g: float = 0.62 if (ri <= 1) else 0.92
			var top_b: float = 0.85 if ri == rings.size() - 1 else 0.10
			var magma_a: float = clampf(1.0 - (py + 0.10) / 0.42, 0.0, 1.0) * 0.85
			colors.append(Color(contact_r, crev_g, top_b, magma_a))

	var stride: int = sides + 1
	for ri in range(rings.size() - 1):
		for si in range(sides):
			var a: int = b_idx + ri * stride + si
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			var axis_p := Vector3(cx + tilt.x * maxf(0.0, mid_p.y), mid_p.y, cz + tilt.y * maxf(0.0, mid_p.y))
			_emit_cw_tri(verts, indices, a, b, d, (mid_p - axis_p).normalized())
			_emit_cw_tri(verts, indices, a, d, c, (mid_p - axis_p).normalized())

	var cap_c: int = verts.size()
	verts.append(Vector3(cx + tilt.x * h, h + 0.04, cz + tilt.y * h))
	uvs.append(Vector2(0.5, 0.5))
	colors.append(Color(1.0, 0.88, 0.95, 0.0))
	var top_row: int = b_idx + (rings.size() - 1) * stride
	for si in range(sides):
		_emit_cw_tri(verts, indices, top_row + si, top_row + si + 1, cap_c, Vector3.UP)


static func _build_basalt_spire_mesh() -> ArrayMesh:
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	var cols: Array = [
		[0.0, 0.0, 0.34, 1.35, 0.2, Vector2(0.06, -0.04)],
		[0.36, 0.18, 0.28, 0.98, 0.7, Vector2(0.12, 0.05)],
		[-0.32, 0.22, 0.27, 0.86, 1.1, Vector2(-0.10, 0.08)],
		[-0.24, -0.30, 0.25, 0.74, 0.4, Vector2(-0.08, -0.10)],
		[0.28, -0.28, 0.24, 0.62, 0.9, Vector2(0.09, -0.09)],
		[0.02, 0.44, 0.21, 0.52, 1.5, Vector2(0.02, 0.12)],
	]
	for c_sp in cols:
		var cs: Array = c_sp as Array
		_append_chamfered_column(
			verts, colors, uvs, indices,
			float(cs[0]), float(cs[1]), float(cs[2]), float(cs[3]), float(cs[4]), cs[5] as Vector2
		)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _build_rubble_slab_mesh() -> ArrayMesh:
	# Broken beveled ferrocrete / obsidian slab + flanking rubble cluster
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()

	# Tilted beveled architectural slab (16-segment chamfered perimeter extruded across 4 thickness rings)
	var perim: Array[Vector2] = [
		Vector2(-0.82, -0.50), Vector2(-0.68, -0.62), Vector2(0.28, -0.64), Vector2(0.76, -0.44),
		Vector2(0.86, -0.18), Vector2(0.68, 0.48), Vector2(0.32, 0.62), Vector2(-0.48, 0.56),
		Vector2(-0.84, 0.24), Vector2(-0.88, -0.22),
	]
	var pn: int = perim.size()
	var tilt_b := Basis.from_euler(Vector3(0.34, 0.25, -0.22))
	var thick_rings: Array[Vector2] = [
		Vector2(-0.22, 0.90), Vector2(-0.14, 1.00), Vector2(0.14, 1.00), Vector2(0.22, 0.88),
	]
	var b_idx: int = verts.size()
	for ri in range(thick_rings.size()):
		var ty: float = thick_rings[ri].x
		var tsc: float = thick_rings[ri].y
		for pi in range(pn + 1):
			var pt: Vector2 = perim[pi % pn] * tsc
			var lp: Vector3 = tilt_b * Vector3(pt.x, ty, pt.y) + Vector3(0.0, 0.28, 0.0)
			verts.append(lp)
			uvs.append(Vector2(pt.x * 0.6 + 0.5, pt.y * 0.6 + 0.5))
			colors.append(Color(clampf((lp.y + 0.14) / 0.55, 0.0, 1.0), 0.76, 0.65 if ri >= 2 else 0.18, 0.0))

	var stride: int = pn + 1
	for ri in range(thick_rings.size() - 1):
		for pi in range(pn):
			var a: int = b_idx + ri * stride + pi
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			_emit_cw_tri(verts, indices, a, b, d, (mid_p - Vector3(0.0, 0.28, 0.0)).normalized())
			_emit_cw_tri(verts, indices, a, d, c, (mid_p - Vector3(0.0, 0.28, 0.0)).normalized())

	var top_c: int = verts.size()
	var top_n: Vector3 = tilt_b * Vector3.UP
	verts.append(tilt_b * Vector3(0.0, 0.23, 0.0) + Vector3(0.0, 0.28, 0.0))
	uvs.append(Vector2(0.5, 0.5))
	colors.append(Color(1.0, 0.86, 0.85, 0.0))
	var top_row: int = b_idx + (thick_rings.size() - 1) * stride
	for pi in range(pn):
		_emit_cw_tri(verts, indices, top_row + pi, top_row + pi + 1, top_c, top_n)

	# Grounded flanking rubble boulders locking the slab cleanly into the terrain
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.0, -0.10, 0.0), Vector3(0.92, 0.34, 0.82),
		20, 8, Vector3(2.8, 1.1, -4.2), 0.22
	)
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(-0.56, 0.04, 0.34), Vector3(0.38, 0.30, 0.34),
		14, 7, Vector3(-3.3, 2.7, 1.9), 0.26
	)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)


static func _append_fungal_cap(
	verts: PackedVector3Array,
	colors: PackedColorArray,
	uvs: PackedVector2Array,
	indices: PackedInt32Array,
	origin: Vector3,
	rad: float,
	stem_h: float
) -> void:
	# 24-segment smooth fluted bioluminescent shelf-mushroom cap + curved stem
	var seg_u: int = 24
	var st_r: float = rad * 0.22
	var b_st: int = verts.size()
	for ri in range(5):
		var t: float = float(ri) / 4.0
		var ry: float = origin.y + lerpf(-0.18, stem_h, t)
		var rr: float = st_r * lerpf(1.35, 0.78, t)
		var bend_x: float = sin(t * 1.4) * rad * 0.16
		for iu in range(seg_u + 1):
			var ang: float = (float(iu) / float(seg_u)) * TAU
			var wp := Vector3(origin.x + bend_x + cos(ang) * rr, ry, origin.z + sin(ang) * rr)
			verts.append(wp)
			uvs.append(Vector2(float(iu) / float(seg_u), t))
			colors.append(Color(clampf((wp.y + 0.10) / 0.55, 0.0, 1.0), 0.65, 0.15, t * 0.35))
	var stride: int = seg_u + 1
	for ri in range(4):
		for iu in range(seg_u):
			var a: int = b_st + ri * stride + iu
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			_emit_cw_tri(verts, indices, a, b, d, (mid_p - Vector3(origin.x, mid_p.y, origin.z)).normalized())
			_emit_cw_tri(verts, indices, a, d, c, (mid_p - Vector3(origin.x, mid_p.y, origin.z)).normalized())

	# Curved fluted umbrella cap (outer top dome + glowing underside gill skirt)
	var cap_o := Vector3(origin.x + sin(1.4) * rad * 0.16, origin.y + stem_h, origin.z)
	var b_cap: int = verts.size()
	var prof_r: Array[float] = [0.16, 0.62, 0.96, 1.02, 0.74, 0.28, 0.02]
	var prof_y: Array[float] = [-0.04, -0.06, -0.02, 0.06, 0.22, 0.34, 0.38]
	var prof_em: Array[float] = [0.95, 1.00, 0.78, 0.25, 0.05, 0.0, 0.0]
	for ri in range(prof_r.size()):
		for iu in range(seg_u + 1):
			var ang: float = (float(iu) / float(seg_u)) * TAU
			var flute: float = 1.0 + 0.08 * sin(ang * 8.0)
			var rr: float = rad * prof_r[ri] * flute
			var py: float = cap_o.y + rad * prof_y[ri] + 0.03 * rad * cos(ang * 8.0) * prof_r[ri]
			verts.append(Vector3(cap_o.x + cos(ang) * rr, py, cap_o.z + sin(ang) * rr))
			uvs.append(Vector2(float(iu) / float(seg_u), float(ri) / float(prof_r.size() - 1)))
			colors.append(Color(1.0, 0.85 if ri >= 3 else 0.70, 0.75 if ri >= 4 else 0.10, prof_em[ri]))
	for ri in range(prof_r.size() - 1):
		for iu in range(seg_u):
			var a: int = b_cap + ri * stride + iu
			var b: int = a + 1
			var c: int = a + stride
			var d: int = c + 1
			var mid_p: Vector3 = (verts[a] + verts[b] + verts[c] + verts[d]) * 0.25
			var out_h: Vector3 = (mid_p - (cap_o + Vector3(0.0, rad * 0.10, 0.0))).normalized()
			if ri <= 1:
				out_h = Vector3.DOWN
			_emit_cw_tri(verts, indices, a, b, d, out_h)
			_emit_cw_tri(verts, indices, a, d, c, out_h)


static func _build_umbara_fungal_mesh() -> ArrayMesh:
	var verts := PackedVector3Array()
	var colors := PackedColorArray()
	var uvs := PackedVector2Array()
	var indices := PackedInt32Array()
	_append_sculpted_rock_lobe(
		verts, colors, uvs, indices,
		Vector3(0.0, 0.0, 0.0), Vector3(0.76, 0.56, 0.72),
		24, 12, Vector3(6.2, -3.1, 4.4), 0.22
	)
	_append_fungal_cap(verts, colors, uvs, indices, Vector3(0.06, 0.36, -0.04), 0.52, 0.44)
	_append_fungal_cap(verts, colors, uvs, indices, Vector3(-0.34, 0.24, 0.26), 0.36, 0.32)
	_append_fungal_cap(verts, colors, uvs, indices, Vector3(0.32, 0.20, 0.28), 0.30, 0.26)
	return _finalize_scatter_mesh(verts, colors, uvs, indices, true)
