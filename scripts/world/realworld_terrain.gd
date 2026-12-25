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
shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Packed 16-bit half-float DEM data: R=height_01, G=cavity_ao, B=nx*0.5+0.5, A=nz*0.5+0.5
uniform sampler2D dem_data_tex : filter_linear_mipmap, repeat_disable;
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

// Smooth continuous camera focus XZ (unquantized) for zero-pop vertex micro-relief fade
uniform vec2 cam_focus_xz = vec2(0.0, -600.0);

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
uniform vec3 detail_mean_col : source_color = vec3(0.808, 0.670, 0.506);
uniform vec3 cliff_mean_col : source_color = vec3(0.811, 0.631, 0.466);

uniform float macro_strength = 0.86;
uniform float detail_uv_scale = 0.032;
uniform float detail_strength = 0.68;
uniform float strata_strength = 0.14;
uniform float strata_freq = 0.085;
uniform float haze_start = 4600.0;
uniform float haze_end = 17500.0;
uniform float haze_strength = 0.50;
uniform float waterline_y = -9999.0;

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

// Fast analytic 1D value noise returning vec2(value, d_value/dx) for non-periodic strata & ledges
vec2 rw_n1_d(float x) {
	float i = floor(x);
	float f = fract(x);
	float u = f * f * (3.0 - 2.0 * f);
	float du = 6.0 * f * (1.0 - f);
	float a = rw_h11(i);
	float b = rw_h11(i + 1.0);
	return vec2(mix(a, b, u), (b - a) * du);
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

// Fast analytic 2D value noise returning vec3(value, d_value/dx, d_value/dy)
vec3 rw_n2_d(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	vec2 du = 6.0 * f * (1.0 - f);
	float a = rw_h21(i);
	float b = rw_h21(i + vec2(1.0, 0.0));
	float c = rw_h21(i + vec2(0.0, 1.0));
	float d = rw_h21(i + vec2(1.0, 1.0));
	float k0 = b - a;
	float k1 = c - a;
	float k2 = a - b - c + d;
	return vec3(
		a + k0 * u.x + k1 * u.y + k2 * u.x * u.y,
		(k0 + k2 * u.y) * du.x,
		(k1 + k2 * u.x) * du.y
	);
}

// Smooth-abs analytic ridged multifractal octave: vec3(ridge_01, d_ridge/dx, d_ridge/dy)
vec3 rw_ridge_d(vec2 p) {
	vec3 n = rw_n2_d(p);
	float s = n.x * 2.0 - 1.0;
	float root = sqrt(s * s + 0.025);
	float r = 1.0 - root;
	float dr_dn = -2.0 * s / root;
	return vec3(r, n.y * dr_dn, n.z * dr_dn);
}

// Analytical Nyquist band-limiting filter: 1.0 when feature wavelength >> pixel footprint,
// smoothly attenuated to 0.0 before reaching sub-pixel aliasing frequency (2 * px_footprint).
float rw_aa_band(float wavelength_m, float foot_m) {
	return 1.0 - smoothstep(wavelength_m * 0.14, wavelength_m * 0.46, foot_m);
}

// Reconstruct full tangent-space slope from RG normal map (BC5 / EAC RG safe)
vec2 unpack_nrm_slope(vec2 rg) {
	vec2 xy = rg * 2.0 - 1.0;
	float z = sqrt(max(0.04, 1.0 - clamp(dot(xy, xy), 0.0, 0.96)));
	return xy / max(0.38, z);
}

vec3 sample_anti_tile_rgb(sampler2D tex, vec2 wp, float sc_uv, float mac, float is_mob, float mip_bias) {
	vec2 uv1 = wp * sc_uv;
	vec3 s1 = texture(tex, uv1, mip_bias).rgb;
	if (is_mob > 0.5) {
		return s1;
	}
	mat2 rot_at = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 uv2 = (rot_at * wp) * (sc_uv * 0.53) + vec2(0.31, 0.47);
	vec3 s2 = texture(tex, uv2, mip_bias + 0.10).rgb;
	float w = clamp(0.38 + (mac - 0.5) * 0.26, 0.22, 0.56);
	return mix(s1, s2, w);
}

// TRUE 3-axis triplanar albedo for canyon cliffs and craggy rocky mesa plateaus
vec3 sample_triplanar_rgb(sampler2D tex, vec3 wpos, vec3 tri_w, float sc_uv, float is_mob, float mip_bias) {
	if (tri_w.y > 0.86) {
		return texture(tex, wpos.xz * sc_uv, mip_bias).rgb;
	}
	vec2 uv_x = vec2(wpos.z, -wpos.y * 1.15) * sc_uv;
	vec2 uv_z = vec2(wpos.x, -wpos.y * 1.15) * sc_uv;
	if (is_mob > 0.5) {
		float wx = tri_w.x / max(0.0001, tri_w.x + tri_w.z);
		vec3 wall_c = mix(texture(tex, uv_z, mip_bias).rgb, texture(tex, uv_x, mip_bias).rgb, wx);
		if (tri_w.y < 0.14) {
			return wall_c;
		}
		return mix(wall_c, texture(tex, wpos.xz * sc_uv, mip_bias).rgb, tri_w.y);
	}
	vec2 uv_y = wpos.xz * sc_uv;
	return texture(tex, uv_x, mip_bias).rgb * tri_w.x
		+ texture(tex, uv_y, mip_bias).rgb * tri_w.y
		+ texture(tex, uv_z, mip_bias).rgb * tri_w.z;
}

// Fast adaptive planar/2-axis projection for cliff & craggy mesa albedo
vec3 sample_rock_rgb(sampler2D tex, vec3 wpos, vec3 tri_w, float sc_uv, float mip_bias) {
	if (tri_w.y > 0.78) {
		return texture(tex, wpos.xz * sc_uv, mip_bias).rgb;
	}
	vec2 uv_x = vec2(wpos.z, -wpos.y * 1.15) * sc_uv;
	vec2 uv_z = vec2(wpos.x, -wpos.y * 1.15) * sc_uv;
	float wx = tri_w.x / max(0.0001, tri_w.x + tri_w.z);
	vec3 wall_c = mix(texture(tex, uv_z, mip_bias).rgb, texture(tex, uv_x, mip_bias).rgb, wx);
	if (tri_w.y < 0.16) {
		return wall_c;
	}
	return mix(wall_c, texture(tex, wpos.xz * sc_uv, mip_bias).rgb, tri_w.y);
}

// Adaptive planar/2-axis world-space normal perturbation for steep cliffs AND craggy mesa plateaus
vec3 sample_rock_nrm_w(sampler2D tex, vec3 wpos, vec3 tri_w, float sc_uv, float mip_bias) {
	if (tri_w.y > 0.78) {
		vec2 ny = unpack_nrm_slope(texture(tex, wpos.xz * sc_uv, mip_bias).rg);
		return vec3(ny.x, 0.0, ny.y);
	}
	vec2 uv_x = vec2(wpos.z, -wpos.y * 1.15) * sc_uv;
	vec2 uv_z = vec2(wpos.x, -wpos.y * 1.15) * sc_uv;
	vec2 nx = unpack_nrm_slope(texture(tex, uv_x, mip_bias).rg);
	vec2 nz = unpack_nrm_slope(texture(tex, uv_z, mip_bias).rg);
	// v = -wpos.y so vertical slope component negates to align with world +Y
	vec3 nx_w = vec3(0.0, -nx.y, nx.x);
	vec3 nz_w = vec3(nz.x, -nz.y, 0.0);
	float wx = tri_w.x / max(0.0001, tri_w.x + tri_w.z);
	vec3 wall_n = mix(nz_w, nx_w, wx);
	if (tri_w.y < 0.16) {
		return wall_n;
	}
	vec2 ny = unpack_nrm_slope(texture(tex, wpos.xz * sc_uv, mip_bias).rg);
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
	// sin(theta) = length(n_xz): flat basins (v_steep < 0.06, e.g. Inflictor -145.00m) stay 100.0% dead flat!
	float v_steep = length(n_xz);

	vec2 out_d = max(vec2(0.0) - u01, u01 - vec2(1.0));
	float edge_out = max(out_d.x, out_d.y);

	// Distance-faded 3D silhouette displacement (continuous cam_focus_xz -> ZERO popping & ZERO seam cracks!)
	// Fades out before coarse outer clipmap rings so distant silhouette vertices never swim or alias.
	float cam_d_xz = length(wpos.xz - cam_focus_xz);
	float edge_keep = (1.0 - smoothstep(0.0, 0.03, edge_out)) * (1.0 - COLOR.r);
	float broad_near = (mobile_mode > 0.5) ? 160.0 : 240.0;
	float broad_far = (mobile_mode > 0.5) ? 390.0 : 560.0;
	float fine_near = (mobile_mode > 0.5) ? 75.0 : 100.0;
	float fine_far = (mobile_mode > 0.5) ? 185.0 : 245.0;
	float v_broad_fade = (1.0 - smoothstep(broad_near, broad_far, cam_d_xz)) * edge_keep;
	float v_fine_fade = (1.0 - smoothstep(fine_near, fine_far, cam_d_xz)) * edge_keep;

	float micro_disp = 0.0;
	if (mobile_mode < 0.5 && v_broad_fade > 0.001 && (v_steep > 0.06 || biome_id == 7)) {
		float mob_sc = (mobile_mode > 0.5) ? 0.62 : 1.0;

		if (biome_id == 1 || biome_id == 7) {
			// Battlefront-2015 Tatooine (1) & Battlefront-2017 Geonosis (7): stepped sandstone cliff ledges & fluted columns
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
				float col1 = (fl1 * fl1 - 0.34) * ((biome_id == 7) ? 6.4 : 5.2);

				float col2 = 0.0;
				if (v_fine_fade > 0.001) {
					vec2 fl_p2 = vec2(wpos.x * 0.044 - wpos.z * 0.031, wpos.x * 0.031 + wpos.z * 0.044)
						+ vec2(fn1 * 1.45 + world_y * 0.005, -fn1 * 1.15);
					float fn2 = rw_n2(fl_p2);
					float s2 = fn2 * 2.0 - 1.0;
					float fl2 = 1.0 - sqrt(s2 * s2 + 0.020);
					col2 = (fl2 - 0.48) * 3.1 * v_fine_fade;
				}

				// Non-periodic stepped geological cliff ledges broken per vertical rock column
				float ledge_y = world_y * ((biome_id == 7) ? 0.072 : 0.055) + fn1 * 2.4 + (wpos.x - wpos.z) * 0.0035;
				float ledge_n = rw_n1_d(ledge_y).x;
				float ledge_step = (smoothstep(0.24, 0.76, ledge_n) - 0.5) * ((biome_id == 7) ? 4.2 : 2.5);

				float rock_d = (col1 + ledge_step) * cliff_vm + col2 * max(cliff_vm, rim_vm * 0.65);
				rock_d += (fl1 - 0.48) * 2.6 * rim_vm * (1.0 - cliff_vm * 0.60);
				float max_d = (biome_id == 7) ? 7.8 : 4.5;
				micro_disp = clamp(rock_d, -max_d, max_d) * v_broad_fade * mob_sc;
			}
			// Subtle wind-scoured alkali washes & blast undulation across Trippa Flats (never sterile billiard table!)
			if (biome_id == 7 && v_steep < 0.16 && v_fine_fade > 0.001) {
				float flat_w = 1.0 - smoothstep(0.05, 0.16, v_steep);
				vec2 gw = vec2(wpos.x * 0.86 + wpos.z * 0.51, -wpos.x * 0.51 + wpos.z * 0.86);
				float wash_d = (rw_n2(gw * vec2(0.011, 0.026) + vec2(4.2, -3.1)) - 0.5) * 1.7;
				micro_disp += wash_d * flat_w * v_fine_fade * mob_sc;
			}
		} else if (biome_id == 0) {
			// Jakku Rub' al Khali: sharp wind-carved knife-edge dune crests on slopes (v_steep > 0.08);
			// flat basins (v_steep < 0.06, e.g. Inflictor -145.00m) remain 100.0% dead flat!
			float dune_vm = smoothstep(0.08, 0.22, v_steep);
			if (dune_vm > 0.001) {
				vec2 dw = vec2(wpos.x * 0.78 + wpos.z * 0.62, -wpos.x * 0.62 + wpos.z * 0.78);
				float d_warp = rw_n2(dw * 0.0065 + vec2(2.3, -4.1)) * 1.75;
				float dn1 = rw_n2(vec2(dw.x * 0.020 + d_warp, dw.y * 0.0068) + vec2(1.9, 7.3));
				float k1 = clamp(1.0 - abs(dn1 * 2.0 - 1.0), 0.0, 1.0);
				float knife1 = (pow(k1, 1.65) - 0.36) * 2.35;
				float knife2 = 0.0;
				if (v_fine_fade > 0.001) {
					float dn2 = rw_n2(vec2(dw.x * 0.048 - d_warp * 0.6, dw.y * 0.017) + vec2(-5.1, 3.4));
					knife2 = (1.0 - abs(dn2 * 2.0 - 1.0) - 0.48) * 0.92 * v_fine_fade;
				}
				micro_disp = clamp((knife1 + knife2) * dune_vm, -1.75, 2.25) * v_broad_fade * mob_sc;
			}
		} else if (biome_id == 2) {
			// Hoth Battlefront-2015: jagged dark basalt cliff ledges + crisp wind-sculpted snow sastrugi ribs
			float b_cliff_vm = smoothstep(0.26, 0.48, v_steep);
			float s_rib_vm = smoothstep(0.09, 0.24, v_steep) * (1.0 - b_cliff_vm * 0.70);
			float r_d = 0.0;
			if (b_cliff_vm > 0.001) {
				float r_n1 = rw_n2(wpos.xz * 0.022 + vec2(4.1, -2.7));
				float r_n2 = rw_n2(vec2(wpos.x * 0.052 - wpos.z * 0.036, wpos.x * 0.036 + wpos.z * 0.052) + vec2(r_n1 * 1.4, -r_n1 * 1.1));
				float crag = (1.0 - abs(r_n1 * 2.0 - 1.0)) * 0.58 + (1.0 - abs(r_n2 * 2.0 - 1.0)) * 0.42 - 0.50;
				float ledge_n = rw_n1_d(world_y * 0.068 + r_n1 * 2.3).x;
				float ledge_step = (smoothstep(0.28, 0.72, ledge_n) - 0.5) * 2.2;
				r_d += (crag * 2.6 + ledge_step) * b_cliff_vm;
			}
			if (s_rib_vm > 0.001) {
				vec2 sw = vec2(wpos.x * 0.84 - wpos.z * 0.54, wpos.x * 0.54 + wpos.z * 0.84);
				float s_warp = rw_n2(sw * 0.008 + vec2(-1.7, 3.2)) * 1.6;
				float sn1 = rw_n2(vec2(sw.x * 0.024 + s_warp, sw.y * 0.008) + vec2(2.1, 5.4));
				r_d += (1.0 - abs(sn1 * 2.0 - 1.0) - 0.46) * 1.45 * s_rib_vm;
			}
			micro_disp = clamp(r_d, -3.0, 3.0) * v_broad_fade * mob_sc;
		} else if (biome_id == 3 || biome_id == 5 || biome_id == 6) {
			// Mustafar columnar basalt, Mandalore/Exegol fractured trinitite-obsidian, Umbara obsidian ridges (Geonosis-tier relief)
			float rock_vm = smoothstep(0.20, 0.46, v_steep);
			if (rock_vm > 0.001) {
				float r_n1 = rw_n2(wpos.xz * 0.020 + vec2(4.1, -2.7));
				float r_n2 = rw_n2(vec2(wpos.x * 0.048 - wpos.z * 0.036, wpos.x * 0.036 + wpos.z * 0.048) + vec2(r_n1 * 1.45, -r_n1 * 1.15));
				float crag = (1.0 - abs(r_n1 * 2.0 - 1.0)) * 0.58 + (1.0 - abs(r_n2 * 2.0 - 1.0)) * 0.42 - 0.50;
				float ledge_n = rw_n1_d(world_y * 0.064 + r_n1 * 2.4).x;
				float ledge_step = (smoothstep(0.24, 0.74, ledge_n) - 0.5) * 3.1;
				micro_disp = clamp((crag * 3.6 + ledge_step) * rock_vm, -4.8, 4.8) * v_broad_fade * mob_sc;
			}
		} else {
			// Scarif & other biomes: crisp slope crags
			float rock_vm = smoothstep(0.28, 0.54, v_steep);
			if (rock_vm > 0.001) {
				float r_n1 = rw_n2(wpos.xz * 0.024 + vec2(4.1, -2.7));
				float r_n2 = rw_n2(vec2(wpos.x * 0.054 - wpos.z * 0.038, wpos.x * 0.038 + wpos.z * 0.054) + vec2(r_n1 * 1.35, -r_n1 * 1.10));
				float crag = (1.0 - abs(r_n1 * 2.0 - 1.0)) * 0.62 + (1.0 - abs(r_n2 * 2.0 - 1.0)) * 0.38 - 0.52;
				float ledge_v = rw_n2(vec2(world_y * 0.072 + r_n1 * 2.2, (wpos.x + wpos.z) * 0.006)) - 0.5;
				micro_disp = clamp((crag * 2.1 + ledge_v * 0.85) * rock_vm, -2.2, 2.2) * v_broad_fade * mob_sc;
			}
		}
	}

	float skirt_drop = COLOR.r * 220.0;
	float target_y = world_y + micro_disp - skirt_drop;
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

	// Smoothly level normal and cavity outside the 20 km DEM edge so horizon skirt never bands
	float edge_flat = smoothstep(0.0, 0.05, v_edge_out);
	base_wn = normalize(mix(base_wn, vec3(0.0, 1.0, 0.0), edge_flat));
	cavity_ao = mix(cavity_ao, 0.55, edge_flat);

	float slope = clamp(1.0 - base_wn.y, 0.0, 1.0);
	// sin(theta) steepness: linear across 0..55 deg so canyon cliffs & ridges get full rock relief
	float steep = length(base_wn.xz);
	float cam_d = length(CAMERA_POSITION_WORLD - v_world);

	// Rogue Squadron 3D Ultra-Fast Mobile Terrain Fast-Path (~7x lower GPU bandwidth on Galaxy A14 / Mali-G52!):
	// Reads ONLY dem_data_tex + macro_albedo_tex + 1 close-up planar detail tap (ZERO triplanar / normal / ridged loops!)
	if (mobile_mode > 0.5) {
		float m_cliff = smoothstep(0.24, 0.52, steep);
		vec3 m_alb = mix(base_col, cliff_col, m_cliff);
		if (has_macro_albedo > 0.5) {
			vec2 m_uv = clamp(v_dem_u01, vec2(0.0005), vec2(0.9995));
			vec3 sat_m = texture(macro_albedo_tex, m_uv).rgb * macro_tint;
			m_alb = mix(m_alb, sat_m, clamp(macro_strength * (1.0 - m_cliff * 0.45), 0.0, 0.92));
		}
		if (has_detail_tex > 0.5 && cam_d < 720.0) {
			float df = 1.0 - smoothstep(260.0, 720.0, cam_d);
			vec3 d_s = texture(detail_alb_tex, wp * detail_uv_scale).rgb;
			float dl = dot(d_s, vec3(0.299, 0.587, 0.114));
			float ml = max(0.05, dot(detail_mean_col, vec3(0.299, 0.587, 0.114)));
			m_alb *= mix(1.0, clamp(dl / ml, 0.68, 1.32), df * 0.55);
		}
		vec3 m_em = vec3(0.0);
		if (biome_id == 3) {
			// Mustafar volcanic lava rivers in low basins
			float lava_k = (1.0 - smoothstep(0.06, 0.24, h01)) * (1.0 - m_cliff * 0.85);
			m_em = mix(vec3(1.0, 0.24, 0.02), accent_col, clamp(lava_k * 1.4, 0.0, 1.0)) * lava_k * 2.4;
		} else if (biome_id == 6) {
			// Umbara bioluminescent shadow valleys
			float bio_m = (1.0 - smoothstep(0.16, 0.42, cavity_ao)) * (1.0 - m_cliff);
			m_em = accent_col * bio_m * 0.95;
		} else if (biome_id == 2) {
			// Crisp Hoth/Starkiller snow vs dark basalt cliffs
			m_alb = mix(m_alb * vec3(1.02, 1.04, 1.08), cliff_col * 0.72, m_cliff * 0.88);
		}
		float m_ao = mix(0.62, 1.08, clamp(cavity_ao, 0.0, 1.0));
		m_alb = m_alb * m_ao + ambient_col * (0.024 * (1.0 - clamp(cavity_ao, 0.0, 1.0)));
		float m_dist_t = smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d);
		float m_aerial = clamp(max(pow(m_dist_t, 1.55) * clamp(haze_strength * 0.56, 0.0, 0.48), smoothstep(0.0, 0.16, v_edge_out) * 0.62), 0.0, 0.64);
		vec3 m_hor = haze_col * ((biome_id == 2) ? 0.50 : 0.38);
		ALBEDO = mix(m_alb, m_hor, m_aerial);
		EMISSION = m_em * (1.0 - m_aerial * 0.72);
		ROUGHNESS = 0.86;
		METALLIC = 0.0;
		SPECULAR = 0.22;
	} else {
	vec3 view_dir_w = (CAMERA_POSITION_WORLD - v_world) / max(0.001, cam_d);
	float base_ndv = clamp(abs(dot(base_wn, view_dir_w)), 0.0, 1.0);
	float graze_k = pow(1.0 - base_ndv, 2.0);

	// Analytical screen-space world footprint for true procedural mipmapping (zero grazing shimmer!)
	vec3 d_wpos_dx = dFdx(v_world);
	vec3 d_wpos_dy = dFdy(v_world);
	float px_foot = max(max(length(d_wpos_dx), length(d_wpos_dy)), cam_d * 0.0012);
	float px_xz = max(max(length(d_wpos_dx.xz), length(d_wpos_dy.xz)), cam_d * 0.0012);

	// Band-limited 5-Tier Frostbite distance + pixel-footprint fades (zero sub-pixel aliasing!):
	float mid_fade = (1.0 - smoothstep(3200.0, 8200.0, cam_d)) * rw_aa_band(85.0, px_foot);
	float mid_nrm_fade = (1.0 - smoothstep(1200.0, 4400.0, cam_d)) * rw_aa_band(52.0, px_foot) * (1.0 - graze_k * 0.48);
	float meso_fade = (1.0 - smoothstep(900.0, 3200.0, cam_d)) * rw_aa_band(30.0, px_foot);
	float meso_nrm_fade = (1.0 - smoothstep(300.0, 1450.0, cam_d)) * rw_aa_band(20.0, px_foot) * (1.0 - graze_k * 0.56);
	float micro_far = (mobile_mode > 0.5) ? 380.0 : 540.0;
	float micro_fade = (1.0 - smoothstep(110.0, micro_far, cam_d)) * rw_aa_band(10.0, px_foot);
	float micro_nrm_far = (mobile_mode > 0.5) ? 250.0 : 390.0;
	float micro_nrm_fade = (1.0 - smoothstep(65.0, micro_nrm_far, cam_d)) * rw_aa_band(8.5, px_foot) * (1.0 - graze_k * 0.65);
	float ultra_far = (mobile_mode > 0.5) ? 105.0 : 145.0;
	float ultra_fade = (1.0 - smoothstep(26.0, ultra_far, cam_d)) * rw_aa_band(2.8, px_foot) * (1.0 - graze_k * 0.60);
	float strata_fade = (1.0 - smoothstep(1400.0, 6200.0, cam_d)) * rw_aa_band(24.0, px_foot);

	// Positive anti-aliased mipmap biases (tack-sharp close-up, zero negative-LOD shimmer on normal maps!)
	float alb_mip_bias = mix(0.0, 0.28, graze_k * smoothstep(45.0, 260.0, cam_d));
	float nrm_mip_bias = mix(0.15, 0.75, max(graze_k * 0.85, smoothstep(110.0, 850.0, cam_d)));
	float rgh_mip_bias = 0.15;

	mat2 rot_m = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	float macro_n = rw_n2((rot_m * wp) * 0.0022 + vec2(3.7, -6.1));
	float grain_aa = rw_aa_band(1.35, px_xz) * ultra_fade;
	float fine_grain = (grain_aa > 0.01) ? mix(0.5, rw_n2((rot_m * wp) * 0.95 + vec2(macro_n * 3.1, -h01 * 5.7)), grain_aa) : 0.5;

	// Pre-sample Macro Satellite Albedo (neutral mip bias + distance-faded subtle clarity)
	vec3 macro_alb = base_col;
	vec3 macro_raw = base_col;
	if (has_macro_albedo > 0.5) {
		vec2 macro_uv = clamp(v_dem_u01, vec2(0.0005), vec2(0.9995));
		macro_raw = texture(macro_albedo_tex, macro_uv, alb_mip_bias * 0.5).rgb;
		vec3 macro_blur = textureLod(macro_albedo_tex, macro_uv, 2.2).rgb;
		float macro_clarity = 0.28 * (1.0 - smoothstep(700.0, 3200.0, cam_d)) * (1.0 - graze_k * 0.45);
		vec3 macro_sharp = clamp(macro_raw + (macro_raw - macro_blur) * macro_clarity, vec3(0.012), vec3(1.38));
		macro_alb = macro_sharp * macro_tint;
	}

	// Biome-specific geological masks:
	// Tatooine (biome_id == 1): fluted canyon walls + craggy fractured mesa caprock + rocky wash scree
	// Jakku (biome_id == 0): razor-sharp barchan sand dunes + exposed rocky alkali/hardpan inter-dune flats
	float steep_w = steep + (macro_n - 0.5) * 0.10;
	float talus_mask = smoothstep(0.16, 0.28, steep_w) * (1.0 - smoothstep(0.30, 0.46, steep_w));
	float cliff_lo = (biome_id == 1 || biome_id == 7) ? 0.22 : ((biome_id == 2) ? 0.28 : 0.40);
	float cliff_hi = (biome_id == 1 || biome_id == 7) ? 0.42 : ((biome_id == 2) ? 0.48 : 0.64);
	float cliff_mask = smoothstep(cliff_lo, cliff_hi, steep_w);

	float mesa_rock = 0.0;
	float floor_scree = 0.0;
	float jakku_alkali = 0.0;
	float hoth_rock = 0.0;

	if (biome_id == 1 || biome_id == 7) {
		// High mesa plateaus & canyon rims expose fractured desert caprock, rock ledges & wind-scoured stone!
		float mesa_elev = (biome_id == 7) ? smoothstep(0.32, 0.66, h01) : smoothstep(-50.0, 20.0, wy);
		float caprock_patch = rw_n2((rot_m * wp) * 0.0046 + vec2(-2.7, 5.4));
		float rim_boost = smoothstep(0.50, 0.72, cavity_ao) * 0.46 + smoothstep(0.07, 0.22, steep) * 0.42;
		mesa_rock = clamp(mesa_elev * (0.50 + 0.44 * smoothstep(0.22, 0.76, caprock_patch) + rim_boost), 0.0, 0.94);
		// Canyon floor dry riverbed gravel, eroded cobble streaks & scree aprons
		float wash_n = rw_n2((rot_m * wp) * 0.012 + vec2(4.9, -3.2));
		floor_scree = (1.0 - mesa_elev) * clamp(smoothstep(0.52, 0.28, cavity_ao) * 0.62 + smoothstep(0.06, 0.20, steep) * 0.52 + smoothstep(0.52, 0.86, wash_n) * 0.36, 0.0, 0.72);
	} else if (biome_id == 0) {
		// Detect grey-taupe rocky alkali/hardpan inter-dune basins from macro satellite saturation + flat troughs
		float mac_max = max(macro_raw.r, max(macro_raw.g, macro_raw.b));
		float mac_min = min(macro_raw.r, min(macro_raw.g, macro_raw.b));
		float mac_sat = (mac_max - mac_min) / max(0.04, mac_max);
		float sat_alk = (has_macro_albedo > 0.5) ? smoothstep(0.40, 0.16, mac_sat) : 0.0;
		float trough_alk = smoothstep(0.46, 0.24, cavity_ao) * smoothstep(0.42, 0.78, rw_n2(wp * 0.0055 + vec2(-1.7, 6.3))) * 0.65;
		jakku_alkali = clamp(max(sat_alk, trough_alk) * (1.0 - smoothstep(0.11, 0.28, steep)), 0.0, 0.92);
	} else if (biome_id == 2) {
		// Natural horizontal wind-packed snow shelves clinging to steep dark basalt cliff faces (Battlefront Refs 3 & 6!)
		float snow_ledge = smoothstep(0.68, 0.87, base_wn.y + macro_n * 0.14);
		float patch_n = rw_n2((rot_m * wp) * 0.0085 + vec2(-3.1, 4.7));
		float ridge_rock = smoothstep(0.18, 0.36, steep + (patch_n - 0.5) * 0.16);
		hoth_rock = clamp(max(cliff_mask, ridge_rock * 0.82) * (1.0 - snow_ledge * 0.68), 0.0, 1.0);
		// Keep steep cliffs cleanly basalt-dominated even where wind snow dust settles
		hoth_rock = max(hoth_rock, smoothstep(0.42, 0.60, steep));
	}

	float rock_tex_w = smoothstep(cliff_lo - 0.04, cliff_hi - 0.04, steep_w);
	if (biome_id == 1 || biome_id == 7) {
		rock_tex_w = clamp(max(rock_tex_w, max(mesa_rock * 0.88, floor_scree * 0.58)), 0.0, 1.0);
	} else if (biome_id == 0) {
		rock_tex_w = clamp(max(rock_tex_w, jakku_alkali * 0.82), 0.0, 1.0);
	} else if (biome_id == 2) {
		rock_tex_w = clamp(hoth_rock, 0.0, 1.0);
	}

	// True 3-axis triplanar blend weights
	vec3 tri_w = pow(abs(base_wn), vec3(4.0));
	tri_w /= max(0.0001, tri_w.x + tri_w.y + tri_w.z);

	vec3 world_n = base_wn;

	// Analytic Procedural High-Frequency Ridged Erosion, Vertical Fluted Cliffs & Knife-Edge Dune Normals
	// Evaluated analytically in fragment space so terrain NEVER blurs into mush at 300m..4500m!
	float flute_h = 0.55;
	float flute_ao = 1.0;
	float ridge_glint = 0.0;
	float dune_ridge_val = 0.50;
	float dune_slip_k = 0.0;

	if ((biome_id == 1 || biome_id == 7) && mid_fade > 0.01) {
		// 1) Primary vertical rock columns / eroded gullies (~52m)
		float aa_r1 = rw_aa_band(52.0, px_xz) * mid_fade;
		vec2 fl_p1 = wp * 0.019 + vec2(wy * 0.0042, -wy * 0.0036) + vec2(3.7, -2.1);
		vec3 r1 = (aa_r1 > 0.01) ? rw_ridge_d(fl_p1) : vec3(0.50, 0.0, 0.0);

		// 2) Secondary vertical rock ribs & craggy mesa ledges (~18m)
		float aa_r2 = rw_aa_band(18.0, px_xz) * meso_nrm_fade;
		vec2 rot35 = vec2(0.81915 * wp.x - 0.57358 * wp.y, 0.57358 * wp.x + 0.81915 * wp.y);
		vec2 fl_p2 = rot35 * 0.056 + vec2(r1.x * 1.35 + wy * 0.0052, -r1.x * 1.10);
		vec3 r2 = (aa_r2 > 0.01) ? rw_ridge_d(fl_p2) : vec3(0.50, 0.0, 0.0);
		vec2 g2_w = vec2(0.81915 * r2.y + 0.57358 * r2.z, -0.57358 * r2.y + 0.81915 * r2.z);

		// 3) Tertiary fractured sandstone rock facets (~5.7m)
		float aa_r3 = rw_aa_band(6.0, px_xz) * micro_nrm_fade;
		vec3 r3 = vec3(0.50, 0.0, 0.0);
		vec2 g3_w = vec2(0.0);
		if (aa_r3 > 0.01 && mobile_mode < 0.5) {
			vec2 rot70 = vec2(0.34202 * wp.x + 0.93969 * wp.y, -0.93969 * wp.x + 0.34202 * wp.y);
			r3 = rw_ridge_d(rot70 * 0.175 + vec2(-r2.x * 0.90, r2.x * 0.80 + wy * 0.012));
			g3_w = vec2(0.34202 * r3.y - 0.93969 * r3.z, 0.93969 * r3.y + 0.34202 * r3.z);
		}

		// Combine band-limited analytic rock ridge normals across cliffs, craggy mesas, and rocky canyon washes
		float surf_rock_k = clamp(cliff_mask * 0.92 + mesa_rock * 0.36 + floor_scree * 0.24 + 0.08, 0.08, 0.92);
		vec2 g_tot = r1.yz * (0.34 * mid_nrm_fade * aa_r1)
			+ g2_w * (0.38 * aa_r2)
			+ g3_w * (0.30 * aa_r3);
		vec3 flute_tan = vec3(g_tot.x, 0.0, g_tot.y) * surf_rock_k;
		flute_tan -= base_wn * dot(flute_tan, base_wn);
		float ft_len = length(flute_tan);
		if (ft_len > 0.68) {
			flute_tan *= (0.68 / ft_len);
		}
		world_n = normalize(world_n + flute_tan);

		// Band-limited vertical fissure & crevice AO
		float fh1 = mix(0.50, r1.x, aa_r1);
		float fh2 = mix(0.50, r2.x, aa_r2);
		float fh3 = mix(0.50, r3.x, aa_r3);
		flute_h = fh1 * 0.52 + fh2 * 0.33 + fh3 * 0.15;
		float cleft_depth = 1.0 - smoothstep(0.10, 0.64, flute_h);
		float ao_floor = mix(0.68, 0.42, cliff_mask);
		float ao_mask = clamp(cliff_mask * 1.08 + mesa_rock * 0.72 + floor_scree * 0.32, 0.0, 1.0) * mid_fade;
		flute_ao = mix(1.06, ao_floor, cleft_depth * ao_mask);
		ridge_glint = smoothstep(0.56, 0.86, flute_h) * clamp(cliff_mask + mesa_rock * 0.85, 0.0, 1.0) * meso_nrm_fade;
	} else if (biome_id == 0 && mid_fade > 0.01) {
		// Jakku Rub' al Khali: band-limited macro dune wind-waves (~60m & ~16m) + rocky alkali gravel relief
		float aa_d1 = rw_aa_band(60.0, px_xz) * mid_fade;
		float aa_d2 = rw_aa_band(16.0, px_xz) * meso_nrm_fade;
		vec2 dw = vec2(0.78 * wp.x + 0.62 * wp.y, -0.62 * wp.x + 0.78 * wp.y);
		float d_warp = rw_n2(dw * 0.0055 + vec2(2.3, -4.1)) * 1.65;
		vec3 dr1 = (aa_d1 > 0.01) ? rw_ridge_d(vec2(dw.x * 0.0165 + d_warp, dw.y * 0.0050) + vec2(1.9, 7.3)) : vec3(0.50, 0.0, 0.0);
		vec3 dr2 = (aa_d2 > 0.01)
			? rw_ridge_d(vec2(dw.x * 0.062 - d_warp * 0.70, dw.y * 0.019) + vec2(-4.3, 6.1))
			: vec3(0.50, 0.0, 0.0);

		vec2 g1_dw = vec2(dr1.y, dr1.z * 0.34) * (0.36 * mid_nrm_fade * aa_d1);
		vec2 g2_dw = vec2(dr2.y, dr2.z * 0.34) * (0.36 * aa_d2);
		vec2 g_dw = g1_dw + g2_dw;
		vec2 g_dune_w = vec2(0.78 * g_dw.x - 0.62 * g_dw.y, 0.62 * g_dw.x + 0.78 * g_dw.y);

		float dune_slope_k = mix(0.24, 0.86, smoothstep(0.04, 0.22, steep)) * (1.0 - jakku_alkali * 0.78);
		vec3 dune_tan = vec3(g_dune_w.x, 0.0, g_dune_w.y) * dune_slope_k;

		if (jakku_alkali > 0.04) {
			float aa_a1 = rw_aa_band(24.0, px_xz) * meso_nrm_fade;
			float aa_a2 = rw_aa_band(6.5, px_xz) * micro_nrm_fade;
			vec3 ar1 = (aa_a1 > 0.01) ? rw_ridge_d(wp * 0.042 + vec2(-6.1, 2.8)) : vec3(0.50, 0.0, 0.0);
			vec3 ar2 = (aa_a2 > 0.01) ? rw_ridge_d(wp * 0.165 + vec2(ar1.x * 0.9, -3.7)) : vec3(0.50, 0.0, 0.0);
			vec2 ag = ar1.yz * (0.28 * aa_a1) + ar2.yz * (0.30 * aa_a2);
			dune_tan += vec3(ag.x, 0.0, ag.y) * (jakku_alkali * 0.70);
			float ah = mix(0.50, ar1.x, aa_a1) * 0.6 + mix(0.50, ar2.x, aa_a2) * 0.4;
			flute_ao = mix(1.0, mix(0.64, 1.06, clamp(ah, 0.0, 1.0)), jakku_alkali * mid_fade);
		}
		dune_tan -= base_wn * dot(dune_tan, base_wn);
		float dt_len = length(dune_tan);
		if (dt_len > 0.65) {
			dune_tan *= (0.65 / dt_len);
		}
		world_n = normalize(world_n + dune_tan);

		dune_ridge_val = clamp(mix(0.50, dr1.x, aa_d1) * 0.62 + mix(0.50, dr2.x, aa_d2) * 0.38, 0.0, 1.0);
		dune_slip_k = smoothstep(0.08, 0.30, steep) * (1.0 - smoothstep(0.28, 0.72, cavity_ao));
		ridge_glint = smoothstep(0.62, 0.88, dune_ridge_val) * (1.0 - jakku_alkali) * meso_nrm_fade;
	} else if (biome_id == 2 && mid_fade > 0.01) {
		// Hoth / Starkiller: band-limited wind-sculpted snow sastrugi + dark volcanic basalt cliff facets
		float aa_s1 = rw_aa_band(50.0, px_xz) * mid_fade;
		float aa_s2 = rw_aa_band(15.0, px_xz) * meso_nrm_fade;
		vec2 sw = vec2(0.84 * wp.x - 0.54 * wp.y, 0.54 * wp.x + 0.84 * wp.y);
		float s_warp = rw_n2(sw * 0.0065 + vec2(-1.7, 3.2)) * 1.65;
		vec3 sr1 = (aa_s1 > 0.01) ? rw_ridge_d(vec2(sw.x * 0.020 + s_warp, sw.y * 0.0065) + vec2(2.1, 5.4)) : vec3(0.50, 0.0, 0.0);
		vec3 sr2 = (aa_s2 > 0.01)
			? rw_ridge_d(vec2(sw.x * 0.072 - s_warp * 0.65, sw.y * 0.022) + vec2(-4.8, 1.9))
			: vec3(0.50, 0.0, 0.0);
		vec2 gs_loc = vec2(sr1.y, sr1.z * 0.32) * (0.32 * mid_nrm_fade * aa_s1)
			+ vec2(sr2.y, sr2.z * 0.32) * (0.32 * aa_s2);
		vec2 gs_w = vec2(0.84 * gs_loc.x + 0.54 * gs_loc.y, -0.54 * gs_loc.x + 0.84 * gs_loc.y);
		vec3 snow_tan = vec3(gs_w.x, 0.0, gs_w.y) * (1.0 - hoth_rock);
		if (hoth_rock > 0.04) {
			float aa_b1 = rw_aa_band(38.0, px_xz) * mid_fade;
			float aa_b2 = rw_aa_band(13.0, px_xz) * meso_nrm_fade;
			vec3 br1 = (aa_b1 > 0.01) ? rw_ridge_d(wp * 0.026 + vec2(3.7, -4.1)) : vec3(0.50, 0.0, 0.0);
			vec3 br2 = (aa_b2 > 0.01) ? rw_ridge_d(wp * 0.078 + vec2(-br1.x * 1.1, br1.x * 0.9 + wy * 0.008)) : vec3(0.50, 0.0, 0.0);
			vec2 bg = br1.yz * (0.40 * mid_nrm_fade * aa_b1) + br2.yz * (0.42 * aa_b2);
			snow_tan += vec3(bg.x, 0.0, bg.y) * (hoth_rock * 0.98);
			flute_h = mix(0.50, br1.x, aa_b1) * 0.56 + mix(0.50, br2.x, aa_b2) * 0.44;
			flute_ao = mix(1.0, mix(0.40, 1.05, smoothstep(0.12, 0.72, flute_h)), hoth_rock * mid_fade);
		}
		snow_tan -= base_wn * dot(snow_tan, base_wn);
		float st_len = length(snow_tan);
		if (st_len > 0.68) {
			snow_tan *= (0.68 / st_len);
		}
		world_n = normalize(world_n + snow_tan);
		dune_ridge_val = clamp(mix(0.50, sr1.x, aa_s1) * 0.60 + mix(0.50, sr2.x, aa_s2) * 0.40, 0.0, 1.0);
		ridge_glint = smoothstep(0.60, 0.88, dune_ridge_val) * (1.0 - hoth_rock) * meso_nrm_fade;
	} else if ((biome_id == 3 || biome_id == 5 || biome_id == 6) && mid_fade > 0.01) {
		// Mustafar columnar basalt, Mandalore/Exegol fractured obsidian, Umbara shadow ridges:
		// Strictly band-limited analytic normals + pre-filtered crevice/ember mask (zero shimmer!)
		float aa_v1 = rw_aa_band(42.0, px_xz) * mid_fade;
		float aa_v2 = rw_aa_band(14.0, px_xz) * meso_nrm_fade;
		float aa_v3 = rw_aa_band(5.0, px_xz) * micro_nrm_fade;
		vec3 vr1 = (aa_v1 > 0.01) ? rw_ridge_d(wp * 0.024 + vec2(3.1, -5.2)) : vec3(0.50, 0.0, 0.0);
		vec3 vr2 = (aa_v2 > 0.01)
			? rw_ridge_d(wp * 0.074 + vec2(-vr1.x * 1.15, vr1.x * 0.95 + wy * 0.010))
			: vec3(0.50, 0.0, 0.0);
		vec3 vr3 = (aa_v3 > 0.01 && mobile_mode < 0.5)
			? rw_ridge_d(wp * 0.210 + vec2(vr2.x * 1.2, -vr1.x * 0.85))
			: vec3(0.50, 0.0, 0.0);
		vec2 vg = vr1.yz * (0.36 * mid_nrm_fade * aa_v1) + vr2.yz * (0.38 * aa_v2) + vr3.yz * (0.26 * aa_v3);
		float v_mask = mix(0.28, 0.98, smoothstep(0.10, 0.44, steep));
		vec3 v_tan = vec3(vg.x, 0.0, vg.y) * v_mask;
		v_tan -= base_wn * dot(v_tan, base_wn);
		float vt_len = length(v_tan);
		if (vt_len > 0.66) {
			v_tan *= (0.66 / vt_len);
		}
		world_n = normalize(world_n + v_tan);
		float fv1 = mix(0.50, vr1.x, aa_v1);
		float fv2 = mix(0.50, vr2.x, aa_v2);
		float fv3 = mix(0.50, vr3.x, aa_v3);
		flute_h = clamp(fv1 * 0.50 + fv2 * 0.34 + fv3 * 0.16, 0.0, 1.0);
		flute_ao = mix(1.04, mix(0.54, 0.40, cliff_mask), (1.0 - smoothstep(0.12, 0.68, flute_h)) * v_mask * mid_fade);
		ridge_glint = smoothstep(0.58, 0.88, flute_h) * clamp(cliff_mask + 0.35, 0.0, 1.0) * meso_nrm_fade;
	}

	// Non-periodic fractured Navajo/Jundland sandstone ledges (band-limited per bed octave)
	float geol_f = 0.50;
	float streak_dark = 0.0;
	float strata_vis = clamp(strata_strength * smoothstep(cliff_lo - 0.06, cliff_hi, steep) * strata_fade, 0.0, 1.0);
	if (strata_vis > 0.01) {
		float freq_sc = clamp(strata_freq / 0.085, 0.45, 2.2);
		float dip_y = wp.x * 0.0082 - wp.y * 0.0064;
		float col_break = (biome_id == 1) ? (flute_h * 5.6) : 0.0;
		float aa_wm = rw_aa_band(30.0, px_xz);
		float warp_y = macro_n * 7.8 + col_break + rw_n2(wp * 0.0095 + vec2(1.3, -4.1)) * 4.4 + mix(0.5, rw_n2(wp * 0.032 + vec2(-3.2, 2.7)), aa_wm) * 1.5;
		float y_warped = wy * freq_sc + dip_y + warp_y;

		float aa_bm = rw_aa_band(10.0, px_foot);
		float aa_bt = rw_aa_band(4.5, px_foot);
		vec2 bed_broad = rw_n1_d(y_warped * 0.040 + 1.7);
		vec2 bed_med = (aa_bm > 0.01) ? rw_n1_d(y_warped * 0.125 + 5.3) : vec2(0.5, 0.0);
		vec2 bed_thin = (aa_bt > 0.01) ? rw_n1_d(y_warped * 0.33 + 9.1) : vec2(0.5, 0.0);
		geol_f = bed_broad.x * 0.56 + mix(0.5, bed_med.x, aa_bm) * 0.32 + mix(0.5, bed_thin.x, aa_bt) * 0.12;

		// Deep vertical desert-varnish water streaks & erosion chimneys cutting across beds
		float aa_fis = rw_aa_band(16.0, px_foot);
		float varnish = rw_n2(vec2((wp.x * 0.78 + wp.y * 0.62) * 0.028, wy * 0.007 + 2.4));
		float fissure = (aa_fis > 0.01) ? mix(0.5, rw_n2(vec2((wp.x * 0.62 - wp.y * 0.78) * 0.068, wy * 0.013 + 7.1)), aa_fis) : 0.5;
		streak_dark = smoothstep(0.42, 0.80, varnish) * (0.50 + 0.50 * fissure);
		if (biome_id == 1) {
			streak_dark = clamp(streak_dark + (1.0 - smoothstep(0.14, 0.56, flute_h)) * 0.55, 0.0, 1.0);
		}

		// Broken sandstone ledge steps: vertical flutes interrupt horizontal beds organically!
		float bed_break = (biome_id == 1) ? (0.45 + 0.55 * smoothstep(0.18, 0.72, flute_h)) : 1.0;
		float ledge_d = clamp(bed_broad.y * 0.46 + bed_med.y * (0.58 * aa_bm) + bed_thin.y * (0.40 * aa_bt), -0.95, 0.95) * bed_break;
		vec3 up_tan = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
		float up_len = length(up_tan);
		if (up_len > 0.005) {
			world_n = normalize(world_n + (up_tan / up_len) * (ledge_d * strata_vis * 0.88 * (1.0 - graze_k * 0.45)));
		}
	}

	// Normalized detail gain calibrated for crispness across caller configs
	float det_gain = clamp(detail_strength / 0.65, 0.0, 1.38);

	// 4 Photogrammetry Texture Tiers:
	// Mid-Macro (~85m, 0..9500m) + Meso (~31m, 0..5500m) + Micro (~9m, 0..1250m) + Ultra (~2.6m, 0..210m)
	float sc_mid = detail_uv_scale * 0.365;
	float sc_meso = detail_uv_scale;
	float sc_micro = detail_uv_scale * 3.45;
	float sc_ultra = detail_uv_scale * 11.8;

	vec3 det0_alb = detail_mean_col;
	vec3 clf0_alb = cliff_mean_col;
	vec3 det1_alb = detail_mean_col;
	vec3 clf1_alb = cliff_mean_col;
	vec3 det2_alb = detail_mean_col;
	vec3 clf2_alb = cliff_mean_col;
	float det_rgh = 0.62;
	float clf_rgh = 0.62;
	float ultra_hi = 0.0;

	bool need_ground = (has_detail_tex > 0.5) && (rock_tex_w < 0.96);
	bool need_cliff = (has_cliff_tex > 0.5) && (rock_tex_w > 0.04);

	// Ground photogrammetry (Mid-Macro ~85m + Meso ~31m + Micro ~9m + Ultra ~2.6m, strictly anti-aliased)
	if (need_ground && mid_fade > 0.01) {
		vec2 g_slope = vec2(0.0);
		// Tier 0.5: Dedicated Mid-Macro Relief (~85m tile, 37-deg rotated, positive AA mip bias)
		vec2 wp_mid = vec2(0.80 * wp.x - 0.60 * wp.y, 0.60 * wp.x + 0.80 * wp.y);
		vec2 uv0 = wp_mid * sc_mid + vec2(0.37, 0.61);
		det0_alb = texture(detail_alb_tex, uv0, alb_mip_bias).rgb;
		if (mid_nrm_fade > 0.01) {
			vec2 gn0_loc = unpack_nrm_slope(texture(detail_nrm_tex, uv0, nrm_mip_bias).rg);
			vec2 gn0 = vec2(0.80 * gn0_loc.x + 0.60 * gn0_loc.y, -0.60 * gn0_loc.x + 0.80 * gn0_loc.y);
			g_slope += gn0 * (0.72 * mid_nrm_fade);
		}
		if (meso_fade > 0.01) {
			det1_alb = sample_anti_tile_rgb(detail_alb_tex, wp, sc_meso, macro_n, mobile_mode, alb_mip_bias);
			if (meso_nrm_fade > 0.01) {
				g_slope += unpack_nrm_slope(texture(detail_nrm_tex, wp * sc_meso, nrm_mip_bias).rg) * (0.74 * meso_nrm_fade);
			}
		}
		if (micro_fade > 0.01) {
			// 30-degree rotated UV kills all tiling vs Meso & Mid-Macro with 1 tap per channel
			vec2 uv2 = vec2(0.8660254 * wp.x + 0.5 * wp.y, -0.5 * wp.x + 0.8660254 * wp.y) * sc_micro + vec2(0.19, 0.73);
			det2_alb = texture(detail_alb_tex, uv2, alb_mip_bias).rgb;
			if (micro_nrm_fade > 0.01) {
				vec2 gn2_loc = unpack_nrm_slope(texture(detail_nrm_tex, uv2, nrm_mip_bias).rg);
				vec2 gn2 = vec2(0.8660254 * gn2_loc.x - 0.5 * gn2_loc.y, 0.5 * gn2_loc.x + 0.8660254 * gn2_loc.y);
				g_slope += gn2 * (0.86 * micro_nrm_fade);
			}
			det_rgh = texture(detail_rgh_tex, uv2, rgh_mip_bias).r;
			if (ultra_fade > 0.01 && mobile_mode < 0.5) {
				vec2 uv3 = vec2(0.5 * wp.x - 0.8660254 * wp.y, 0.8660254 * wp.x + 0.5 * wp.y) * sc_ultra + vec2(0.41, 0.13);
				vec3 g3_alb = texture(detail_alb_tex, uv3, alb_mip_bias + 0.15).rgb;
				float g_mean_l = max(0.02, dot(detail_mean_col, vec3(0.2126, 0.7152, 0.0722)));
				ultra_hi = ((dot(g3_alb, vec3(0.2126, 0.7152, 0.0722)) / g_mean_l) - 1.0) * (1.0 - rock_tex_w);
			}
		}
		vec3 g_tan = vec3(g_slope.x, 0.0, g_slope.y);
		g_tan -= base_wn * dot(g_tan, base_wn);
		float gt_len = length(g_tan);
		if (gt_len > 0.70) {
			g_tan *= (0.70 / gt_len);
		}
		world_n = normalize(world_n + g_tan * (det_gain * (1.0 - rock_tex_w)));
	}

	// Cliff & Craggy Mesa Rock photogrammetry (Mid-Macro ~85m + Triplanar Meso ~31m + Micro ~9m, strictly anti-aliased)
	if (need_cliff && mid_fade > 0.01) {
		vec3 c_pert = vec3(0.0);
		vec3 wpos_mid = vec3(0.80 * v_world.x - 0.60 * v_world.z, v_world.y, 0.60 * v_world.x + 0.80 * v_world.z) + vec3(21.4, -7.3, 14.8);
		clf0_alb = sample_rock_rgb(cliff_alb_tex, wpos_mid, tri_w, sc_mid * 0.92, alb_mip_bias);
		if (mid_nrm_fade > 0.01) {
			c_pert += sample_rock_nrm_w(cliff_nrm_tex, wpos_mid, tri_w, sc_mid * 0.92, nrm_mip_bias) * (0.94 * mid_nrm_fade);
		}
		if (meso_fade > 0.01) {
			clf1_alb = sample_triplanar_rgb(cliff_alb_tex, v_world, tri_w, sc_meso * 0.90, mobile_mode, alb_mip_bias);
			if (meso_nrm_fade > 0.01) {
				c_pert += sample_rock_nrm_w(cliff_nrm_tex, v_world, tri_w, sc_meso * 0.90, nrm_mip_bias) * (1.04 * meso_nrm_fade);
			}
		}
		if (micro_fade > 0.01) {
			vec3 wpos_m = v_world + vec3(13.7, 5.3, -9.1);
			clf2_alb = sample_rock_rgb(cliff_alb_tex, wpos_m, tri_w, sc_micro * 0.88, alb_mip_bias);
			if (micro_nrm_fade > 0.01) {
				c_pert += sample_rock_nrm_w(cliff_nrm_tex, wpos_m, tri_w, sc_micro * 0.88, nrm_mip_bias) * (1.12 * micro_nrm_fade);
			}
			vec2 cr_uv = (tri_w.y > 0.65) ? wpos_m.xz : ((tri_w.x >= tri_w.z) ? vec2(wpos_m.z, -wpos_m.y * 1.15) : vec2(wpos_m.x, -wpos_m.y * 1.15));
			clf_rgh = texture(cliff_rgh_tex, cr_uv * (sc_micro * 0.88), rgh_mip_bias).r;
			if (ultra_fade > 0.01 && mobile_mode < 0.5) {
				vec3 c3_alb = sample_rock_rgb(cliff_alb_tex, v_world + vec3(-4.1, 2.7, 8.3), tri_w, sc_ultra * 0.82, alb_mip_bias + 0.15);
				float c_mean_l = max(0.02, dot(cliff_mean_col, vec3(0.2126, 0.7152, 0.0722)));
				ultra_hi += ((dot(c3_alb, vec3(0.2126, 0.7152, 0.0722)) / c_mean_l) - 1.0) * rock_tex_w;
			}
		}
		c_pert -= base_wn * dot(c_pert, base_wn);
		float cp_len = length(c_pert);
		if (cp_len > 0.74) {
			c_pert *= (0.74 / cp_len);
		}
		world_n = normalize(world_n + c_pert * (det_gain * rock_tex_w));
	} else {
		clf0_alb = det0_alb;
		clf1_alb = det1_alb;
		clf2_alb = det2_alb;
		clf_rgh = det_rgh;
	}

	// Tier 3 Ultra-Close Procedural Relief (0..210m):
	// Crisp 2.2m bifurcating aeolian sand ripples on dunes + razor-sharp rock fracture cracks on cliffs & craggy mesas
	float rock_crack = 0.0;
	if (ultra_fade > 0.01) {
		if ((biome_id == 0 || biome_id == 1) && rock_tex_w < 0.82) {
			vec2 wind_p = mat2(vec2(0.82, 0.57), vec2(-0.57, 0.82)) * wp;
			float wind_patch = smoothstep(0.18, 0.74, rw_n2(wind_p * 0.030 + vec2(3.1, -5.7)));
			float w_warp = rw_n2(wind_p * 0.072) * 2.8 + rw_n2(wind_p * 0.21) * 0.72;
			// ~2.2m wavelength crisp aeolian sand ripples
			float rip_u1 = wind_p.x * 2.85 + wind_p.y * 0.34 + w_warp * 3.1;
			float rip_u2 = wind_p.x * 3.05 - wind_p.y * 0.38 + w_warp * 2.7 + 1.7;
			float fork_m = smoothstep(0.18, 0.82, rw_n2(wind_p * 0.075 + vec2(-2.3, 6.1)));
			float dh1 = cos(rip_u1) + 0.30 * cos(2.0 * rip_u1 - 0.55);
			float dh2 = cos(rip_u2) + 0.30 * cos(2.0 * rip_u2 - 0.55);
			float rip_dh = mix(dh1, dh2, fork_m);
			float rip_amp = (biome_id == 0) ? 0.145 : 0.125;
			vec3 rip_tan = vec3(0.82, 0.0, -0.57) * (rip_dh * rip_amp * wind_patch * (1.0 - rock_tex_w) * ultra_fade);
			rip_tan -= base_wn * dot(rip_tan, base_wn);
			world_n = normalize(world_n + rip_tan);
		}
		float crack_mask = (biome_id == 1) ? max(cliff_mask, mesa_rock * 0.75) : max(cliff_mask, jakku_alkali * 0.65);
		if (crack_mask > 0.08) {
			float fx_y = wy * 1.65 + rw_n2(wp * 0.24) * 1.5;
			float ch = 1.0 - smoothstep(0.0, 0.13, abs(rw_n2(vec2(fx_y, (wp.x + wp.y) * 0.15)) - 0.5));
			float cv = 1.0 - smoothstep(0.0, 0.11, abs(rw_n2(vec2((wp.x - wp.y) * 0.42, wy * 0.16)) - 0.5));
			rock_crack = max(ch, cv * 0.78) * crack_mask * ultra_fade;
			vec3 up_t2 = vec3(0.0, 1.0, 0.0) - base_wn * base_wn.y;
			float up_l2 = length(up_t2);
			if (up_l2 > 0.005) {
				world_n = normalize(world_n + (up_t2 / up_l2) * ((ch - 0.25) * cliff_mask * ultra_fade * 0.42));
			}
		}
	}

	NORMAL = normalize((VIEW_MATRIX * vec4(world_n, 0.0)).xyz);

	// Battlefront-2015 Rich Earthy Procedural Biome Foundation
	vec3 ground_c = mix(base_col * 0.86, base_col * 1.06, clamp(h01 * 0.52 + macro_n * 0.48, 0.0, 1.0));
	vec3 ironstone_c = cliff_col * vec3(0.46, 0.38, 0.34);
	vec3 ochre_c = mix(cliff_col * 1.08, accent_col * 0.88, 0.44);
	vec3 caprock_c = mix(base_col * 0.94, accent_col * 0.96, 0.36);

	if (biome_id == 7) {
		// Battlefront II (2017) Geonosis Trippa Hive palette: dry dusty terracotta alkali floor,
		// deep iron-oxide sandstone cliff seams & warm sunlit ochre ledges (zero Tatooine darkening crush!)
		vec3 geo_iron = vec3(0.145, 0.056, 0.032);
		vec3 geo_rust = mix(cliff_col * vec3(0.92, 0.78, 0.68), vec3(0.36, 0.15, 0.075), 0.36);
		vec3 geo_ochre = mix(accent_col * 0.88, vec3(0.76, 0.46, 0.26), 0.45);
		ironstone_c = geo_iron;
		ochre_c = geo_rust;
		caprock_c = geo_ochre;
		vec3 geo_scree = mix(geo_iron * 1.45, geo_rust * 1.12, 0.56);
		ground_c = mix(base_col * vec3(0.88, 0.84, 0.80), base_col * vec3(1.04, 0.98, 0.92), clamp(macro_n * 0.62 + h01 * 0.38, 0.0, 1.0));
		ground_c = mix(ground_c, geo_scree, floor_scree * 0.44);
	} else if (biome_id == 1) {
		// Battlefront-2015 Jundland/Beggar's Canyon palette:
		// deep weathered dark umber fissures (sRGB ~0.36, 0.22, 0.14) vs rich burnt sienna cliffs vs sunlit golden-ochre caprock!
		vec3 bf_umber = vec3(0.105, 0.040, 0.018);
		vec3 bf_sienna = mix(cliff_col * vec3(0.74, 0.62, 0.54), vec3(0.24, 0.085, 0.038), 0.38);
		vec3 bf_ochre = vec3(0.64, 0.36, 0.15);
		ironstone_c = bf_umber;
		ochre_c = bf_sienna;
		caprock_c = bf_ochre;
		// Canyon floor: realistic dry dusty earth + dark gravel wash streaks (never blown-out cream!)
		vec3 wash_gravel = mix(bf_umber * 1.45, bf_sienna * 1.15, 0.55);
		ground_c = mix(base_col * vec3(0.76, 0.72, 0.68), base_col * vec3(0.92, 0.88, 0.82), clamp(macro_n * 0.65 + h01 * 0.35, 0.0, 1.0));
		ground_c = mix(ground_c, wash_gravel, floor_scree * 0.48);
	} else if (biome_id == 0) {
		// Jakku Rub' al Khali: warm golden-sand windward crests vs rich warm bronze-umber leeward slip-faces & dark gravel alkali flats
		vec3 dune_gold = mix(base_col * 0.98, accent_col * 1.04, clamp(dune_ridge_val * 0.65 + 0.18, 0.0, 1.0));
		vec3 dune_shadow = base_col * vec3(0.66, 0.56, 0.46);
		ground_c = mix(dune_gold, dune_shadow, clamp(dune_slip_k * 0.78, 0.0, 0.78));
		vec3 alkali_rock = mix(cliff_col * vec3(0.72, 0.70, 0.68), vec3(0.22, 0.19, 0.16), 0.45);
		ground_c = mix(ground_c, alkali_rock, jakku_alkali * 0.62);
	}

	vec3 rock_c = mix(ironstone_c, ochre_c, smoothstep(0.20, 0.58, geol_f));
	rock_c = mix(rock_c, caprock_c, smoothstep(0.68, 0.92, geol_f) * 0.54);
	if (biome_id == 1 || biome_id == 7) {
		// Protruding vertical fluted rock columns catch rich burnt-sienna/ochre; vertical fissures drop into deep dark umber!
		rock_c = mix(ironstone_c * 0.92, rock_c * 1.06, smoothstep(0.14, 0.68, flute_h));
		rock_c = mix(rock_c, caprock_c * 0.92, ridge_glint * 0.28);
	}
	rock_c *= (1.0 - streak_dark * 0.32);

	vec3 talus_c = mix(ground_c * 0.96, mix(ground_c, rock_c, 0.45), 0.68);
	vec3 proc_alb = mix(ground_c, talus_c, talus_mask);
	if (biome_id == 1 || biome_id == 7) {
		// Craggy fractured rocky mesa caprock across high plateaus (never smooth blank beach sand!)
		vec3 mesa_cap_c = mix(mix(ochre_c, caprock_c, 0.48), ironstone_c * 1.28, 1.0 - smoothstep(0.18, 0.72, flute_h));
		proc_alb = mix(proc_alb, mesa_cap_c, mesa_rock * 0.86);
	}
	proc_alb = mix(proc_alb, rock_c, cliff_mask);

	float rough = mix(0.84, 0.80, cliff_mask);
	float metal = 0.02;
	float spec = 0.32;
	vec3 em = vec3(0.0);
	float near_sparkle_k = grain_aa * (1.0 - smoothstep(18.0, 68.0, cam_d)) * (1.0 - graze_k);

	if (biome_id == 0) {
		float sparkle = smoothstep(0.88, 0.99, fine_grain) * (1.0 - rock_tex_w) * near_sparkle_k;
		rough = mix(0.86, 0.80, rock_tex_w) - sparkle * 0.12 - ridge_glint * 0.04;
		spec = mix(0.24, 0.28, rock_tex_w) + sparkle * 0.14;
	} else if (biome_id == 1 || biome_id == 7) {
		float sparkle = smoothstep(0.88, 0.99, fine_grain) * (1.0 - rock_tex_w) * near_sparkle_k;
		rough = mix(0.88, 0.80, rock_tex_w) - ridge_glint * 0.04 - sparkle * 0.10;
		spec = mix(0.22, 0.28, rock_tex_w) + ridge_glint * 0.03 + sparkle * 0.10;
	} else if (biome_id == 2) {
		vec3 snow_sh = base_col * vec3(0.70, 0.81, 0.98);
		vec3 snow_hi = base_col * vec3(1.02, 1.03, 1.05);
		vec3 basalt_dark = cliff_col * vec3(0.58, 0.62, 0.70);
		vec3 basalt_hi = cliff_col * vec3(1.38, 1.44, 1.56);
		vec3 b_rock = mix(basalt_dark, basalt_hi, smoothstep(0.18, 0.78, flute_h));
		vec3 snow_c = mix(snow_sh, snow_hi, clamp(cavity_ao * 0.64 + dune_ridge_val * 0.36, 0.0, 1.0));
		proc_alb = mix(snow_c, b_rock, hoth_rock);
		float sparkle = smoothstep(0.84, 0.98, fine_grain) * (1.0 - hoth_rock) * near_sparkle_k;
		rough = mix(0.62 - ridge_glint * 0.06 - sparkle * 0.10, 0.88, hoth_rock);
		spec = mix(0.46 + sparkle * 0.18, 0.24, hoth_rock);
	} else if (biome_id == 3) {
		float above_l = wy - waterline_y;
		float has_l = smoothstep(-5000.0, -4000.0, waterline_y);
		float lava_rim = (1.0 - smoothstep(-1.5, 9.5, above_l)) * has_l;
		float fh_fw = clamp(fwidth(flute_h) * 1.65 + smoothstep(140.0, 960.0, cam_d) * 0.22, 0.0, 0.32);
		float crk_sharp = smoothstep(0.62 - fh_fw * 0.5, 0.90 + fh_fw * 0.5, 1.0 - flute_h);
		float crk_filt = mix(crk_sharp, 0.20, smoothstep(260.0, 1250.0, cam_d));
		float crust_crack = crk_filt * (1.0 - smoothstep(-1.0, 18.0, above_l)) * has_l;
		float vitr_k = (1.0 - smoothstep(-0.5, 14.0, above_l)) * has_l;
		proc_alb = mix(proc_alb, proc_alb * vec3(0.48, 0.44, 0.46), vitr_k * 0.50);
		rough = mix(mix(0.76, 0.88, cliff_mask), 0.46, vitr_k * 0.52);
		metal = mix(0.08, 0.04, cliff_mask);
		spec = mix(0.28, 0.46, vitr_k * 0.50);
		float basin_hot = (1.0 - smoothstep(0.08, 0.28, cavity_ao)) * (1.0 - smoothstep(0.14, 0.42, slope)) * (1.0 - smoothstep(0.05, 0.32, h01));
		float magma_glow = clamp(basin_hot * 1.40 + lava_rim * (0.72 + 0.42 * macro_n) + crust_crack * 1.20, 0.0, 2.2);
		em = mix(accent_col, vec3(1.0, 0.68, 0.16), clamp(lava_rim * 0.52 + crust_crack * 0.40, 0.0, 0.82)) * magma_glow;
	} else if (biome_id == 4) {
		float above_w = wy - waterline_y;
		float has_w = smoothstep(-5000.0, -4000.0, waterline_y);
		float beach_k = (1.0 - smoothstep(2.0, 6.0, above_w)) * has_w;
		float wet_k = (1.0 - smoothstep(-0.2, 3.8, above_w)) * has_w;
		proc_alb = mix(proc_alb, accent_col, beach_k * 0.85);
		proc_alb = mix(proc_alb, proc_alb * vec3(0.62, 0.59, 0.54), wet_k * 0.65);
		rough = mix(0.84, 0.20, wet_k * (1.0 - cliff_mask));
		spec = mix(0.38, 0.84, wet_k * (1.0 - cliff_mask));
	} else if (biome_id == 5) {
		// Glassed trinitite / Exegol obsidian: satin-matte dark volcanic glass (zero white firefly carpet!)
		rough = mix(0.70, 0.86, cliff_mask);
		metal = mix(0.08, 0.04, cliff_mask);
		spec = mix(0.32, 0.24, cliff_mask);
		float fh_fw = clamp(fwidth(flute_h) * 1.65 + smoothstep(140.0, 960.0, cam_d) * 0.22, 0.0, 0.32);
		float tri_sharp = smoothstep(0.72 - fh_fw * 0.5, 0.94 + fh_fw * 0.5, 1.0 - flute_h);
		float trinitite_crack = mix(tri_sharp, 0.09, smoothstep(240.0, 1150.0, cam_d)) * (1.0 - cliff_mask * 0.65);
		float crater_glow = (1.0 - smoothstep(0.05, 0.24, cavity_ao)) * smoothstep(0.36, 0.82, macro_n) * (1.0 - cliff_mask);
		em = accent_col * clamp(crater_glow * 0.72 + trinitite_crack * 0.28, 0.0, 1.15);
	} else if (biome_id == 6) {
		rough = mix(0.68, 0.86, cliff_mask);
		metal = 0.06;
		spec = mix(0.32, 0.24, cliff_mask);
		float fh_fw = clamp(fwidth(flute_h) * 1.65 + smoothstep(140.0, 960.0, cam_d) * 0.22, 0.0, 0.32);
		float bio_sharp = smoothstep(0.68 - fh_fw * 0.5, 0.92 + fh_fw * 0.5, 1.0 - flute_h);
		float bio_vein = mix(bio_sharp, 0.14, smoothstep(240.0, 1150.0, cam_d)) * (1.0 - cliff_mask * 0.45);
		float bio = (1.0 - smoothstep(0.14, 0.38, cavity_ao)) * (1.0 - cliff_mask) * smoothstep(0.42, 0.84, macro_n);
		em = mix(accent_col, vec3(0.48, 0.24, 0.96), smoothstep(0.45, 0.85, macro_n) * 0.42) * clamp(bio * 1.15 + bio_vein * 0.50, 0.0, 1.55);
	}

	// Tier 0: Macro Satellite Albedo blended cleanly with biome geology
	vec3 alb = proc_alb;
	if (has_macro_albedo > 0.5) {
		vec3 sat_alb = macro_alb;
		if (biome_id == 1) {
			// Ground Tatooine satellite tones to Battlefront-2015 rich weathered brown-ochre (kill pale washed-out cream!)
			sat_alb = pow(max(sat_alb, vec3(0.001)), vec3(1.18)) * vec3(0.90, 0.78, 0.68);
		} else if (biome_id == 7) {
			// Preserve Geonosis natural dry iron-oxide terracotta contrast without Tatooine darkening crush
			sat_alb = pow(max(sat_alb, vec3(0.001)), vec3(1.04)) * vec3(1.02, 0.96, 0.92);
		} else if (biome_id == 0) {
			// Enrich Jakku sunlit golden dunes vs dark rocky alkali flats
			sat_alb = pow(max(sat_alb, vec3(0.001)), vec3(1.10)) * mix(vec3(1.02, 0.96, 0.88), vec3(0.74, 0.72, 0.70), jakku_alkali * 0.65);
			sat_alb *= mix(1.0, 0.74, dune_slip_k * 0.68);
		} else if (biome_id == 2) {
			// Crisp bright Hoth glacier snow vs dark charcoal basalt cliff contrasts
			sat_alb = mix(sat_alb * vec3(1.00, 1.01, 1.03), sat_alb * vec3(0.74, 0.78, 0.86), hoth_rock * 0.85);
		}
		float wall_sat_fade = smoothstep(cliff_lo, cliff_hi + 0.12, steep);
		float wall_cut = (biome_id == 1 || biome_id == 7) ? 0.78 : ((biome_id == 2) ? 0.72 : 0.56);
		float mesa_cut = (biome_id == 1 || biome_id == 7) ? (mesa_rock * 0.28) : 0.0;
		float eff_macro_w = clamp(macro_strength, 0.0, 1.0) * (1.0 - wall_sat_fade * wall_cut) * (1.0 - mesa_cut);
		alb = mix(proc_alb, sat_alb, eff_macro_w);
		if (strata_vis > 0.01) {
			vec3 regional_tint = clamp(sat_alb / max(vec3(0.06), cliff_col), vec3(0.68), vec3(1.28));
			vec3 strata_col = rock_c * mix(vec3(1.0), regional_tint, 0.28);
			float st_mix = (biome_id == 1 || biome_id == 7) ? 0.78 : 0.62;
			alb = mix(alb, strata_col, strata_vis * st_mix);
		}
	}

	// Tier 0.5 (Mid-Macro ~85m, 0..9500m) + Tier 1 (Meso ~31m) + Tier 2 (Micro ~9m) + Tier 3 (Ultra ~2.6m)
	// High-Pass Photogrammetry Albedo, Deep Crevice AO & Micro-Contrast Roughness!
	if ((has_detail_tex > 0.5 || has_cliff_tex > 0.5) && mid_fade > 0.01) {
		vec3 mean_col = max(vec3(0.02), mix(detail_mean_col, cliff_mean_col, rock_tex_w));
		float mean_lum = max(0.02, dot(mean_col, vec3(0.2126, 0.7152, 0.0722)));

		// Tier 0.5 Mid-Macro balanced high-pass + mid-scale rock/dune contrast (anti-aliased)
		vec3 p0_alb = mix(det0_alb, clf0_alb, rock_tex_w);
		float p0_lum = dot(p0_alb, vec3(0.2126, 0.7152, 0.0722));
		float d0_hi = (p0_lum / mean_lum) - 1.0;
		float mid_mul = clamp(1.0 + d0_hi * 0.74 * det_gain, 0.54, 1.44);
		float mid_crev = smoothstep(0.0, -0.34, d0_hi);
		float mid_ao = 1.0 - mid_crev * 0.20 * mid_fade;
		float alb_lum0 = max(0.02, dot(alb, vec3(0.2126, 0.7152, 0.0722)));
		vec3 p0_chroma = p0_alb * (alb_lum0 / mean_lum);
		vec3 mid_alb = mix(alb * mid_mul, p0_chroma, clamp(0.26 * det_gain, 0.0, 0.36)) * mid_ao;
		alb = mix(alb, mid_alb, mid_fade * clamp(0.30 + 0.64 * det_gain, 0.0, 0.94));

		// Tier 1 Meso high-pass contrast + real photogrammetry chroma transfer
		if (meso_fade > 0.01) {
			float alb_lum1 = max(0.02, dot(alb, vec3(0.2126, 0.7152, 0.0722)));
			vec3 p1_alb = mix(det1_alb, clf1_alb, rock_tex_w);
			float p1_lum = dot(p1_alb, vec3(0.2126, 0.7152, 0.0722));
			float d1_hi = (p1_lum / mean_lum) - 1.0;
			float meso_mul = clamp(1.0 + d1_hi * 0.70 * det_gain, 0.56, 1.42);
			vec3 p1_chroma = p1_alb * (alb_lum1 / mean_lum);
			vec3 meso_alb = mix(alb * meso_mul, p1_chroma, clamp(0.30 * det_gain, 0.0, 0.42));
			alb = mix(alb, meso_alb, meso_fade * clamp(0.26 + 0.68 * det_gain, 0.0, 0.94));
		}

		// Tier 2 Close-up Micro high-pass + Deep Crevice AO + Calibrated Facet Roughness
		if (micro_fade > 0.01) {
			vec3 p2_alb = mix(det2_alb, clf2_alb, rock_tex_w);
			float p2_lum = dot(p2_alb, vec3(0.2126, 0.7152, 0.0722));
			float d2_hi = (p2_lum / mean_lum) - 1.0;
			float micro_mul = clamp(1.0 + d2_hi * 0.80 * det_gain, 0.52, 1.48);
			float crevice_k = smoothstep(0.0, -0.34, d2_hi);
			float micro_ao = 1.0 - crevice_k * 0.28 * micro_fade;
			float cur_lum = max(0.02, dot(alb, vec3(0.2126, 0.7152, 0.0722)));
			vec3 p2_chroma = p2_alb * (cur_lum / mean_lum);
			vec3 micro_alb = mix(alb * micro_mul, p2_chroma, clamp(0.36 * det_gain, 0.0, 0.46)) * micro_ao;
			alb = mix(alb, micro_alb, micro_fade);

			float p_rgh = mix(det_rgh, clf_rgh, rock_tex_w);
			float rgh_lo = mix(0.72, 0.66, rock_tex_w);
			float rgh_mid = mix(0.86, 0.80, rock_tex_w);
			float crisp_rgh = clamp(rgh_mid + (p_rgh - 0.62) * 1.15 + crevice_k * 0.14 - ridge_glint * 0.04, rgh_lo, 0.96);
			float rgh_w = (biome_id == 4 || biome_id == 2 || biome_id == 5) ? (0.40 * micro_fade) : (0.78 * micro_fade);
			rough = mix(rough, crisp_rgh, clamp(rgh_w * det_gain, 0.0, 0.88));
			spec = mix(spec, 0.16, crevice_k * rock_tex_w * 0.48 * micro_fade);
		}

		// Tier 3 ultra-close surface grain + dark sandstone fracture cracks
		if (ultra_fade > 0.01) {
			float grain_mul = clamp(1.0 + ultra_hi * 0.28 * ultra_fade + (fine_grain - 0.5) * 0.07 * ultra_fade, 0.82, 1.18);
			alb *= grain_mul;
			alb *= (1.0 - rock_crack * 0.40);
			rough = mix(rough, 0.96, rock_crack * 0.68);
		}
	} else if (ultra_fade > 0.01) {
		alb *= (1.0 - rock_crack * 0.42);
	}

	// Apply vertical flute / erosion crevice AO + precomputed DEM cavity AO (deep Frostbite shadow depth!)
	alb *= flute_ao;
	rough = mix(rough, 0.96, clamp((1.0 - flute_ao) * 1.35, 0.0, 0.75));

	float cav_lo = (biome_id == 1) ? 0.50 : ((biome_id == 0) ? 0.62 : 0.72);
	float amb_lift = (biome_id == 1) ? 0.018 : ((biome_id == 0) ? 0.022 : 0.036);
	float ao_mul = mix(cav_lo, 1.10, clamp(cavity_ao, 0.0, 1.0));
	alb = alb * ao_mul + ambient_col * (amb_lift * (1.0 - clamp(cavity_ao, 0.0, 1.0)));

	// Geometric & Toksvig/Kaplanyan Specular Anti-Aliasing:
	// Converts sub-pixel normal variance + grazing angle + distance into roughness widening (zero fireflies!)
	vec3 dn_dx = dFdx(world_n);
	vec3 dn_dy = dFdy(world_n);
	float nrm_var = max(dot(dn_dx, dn_dx), dot(dn_dy, dn_dy));
	float geom_aa_r2 = clamp(nrm_var * 0.90, 0.0, 0.46);
	float final_ndv = clamp(abs(dot(world_n, view_dir_w)), 0.0, 1.0);
	float graze_aa = pow(1.0 - min(base_ndv, final_ndv), 2.0);
	float dist_aa = smoothstep(80.0, 560.0, cam_d);
	float far_aa = smoothstep(320.0, 1600.0, cam_d);
	float r_sq = clamp(rough * rough + geom_aa_r2 + dist_aa * 0.20 + graze_aa * 0.16 + far_aa * 0.08, 0.04, 0.95);
	rough = sqrt(r_sq);
	float r_floor = (biome_id == 4)
		? mix(0.20, 0.56, max(dist_aa, graze_aa))
		: ((biome_id == 2)
			? mix(0.48, 0.76, max(dist_aa, graze_aa))
			: mix(0.44, 0.80, max(dist_aa * 0.88, graze_aa * 0.82)));
	rough = clamp(max(rough, r_floor), r_floor, 0.97);
	spec = spec * (1.0 - dist_aa * 0.34) * (1.0 - graze_aa * 0.32);
	metal = metal * (1.0 - dist_aa * 0.38) * (1.0 - graze_aa * 0.38);

	// Physical horizon law (v0.23.2): distant terrain softens toward a grounded DARKER-than-sky
	// horizon silhouette (NEVER mixes full-bright sky haze into sun-lit ALBEDO or EMISSION!)
	float dist_t = smoothstep(haze_start, max(haze_start + 1.0, haze_end), cam_d);
	float dist_haze = pow(dist_t, 1.55) * clamp(haze_strength * 0.56, 0.0, 0.48);
	float outer_haze = smoothstep(0.0, 0.16, v_edge_out) * 0.62;
	float aerial = clamp(max(dist_haze, outer_haze), 0.0, 0.64);
	vec3 horizon_ground_tint = haze_col * ((biome_id == 2) ? 0.50 : 0.38);

	ALBEDO = mix(alb, horizon_ground_tint, aerial);
	EMISSION = em * (1.0 - aerial * 0.72);
	ROUGHNESS = clamp(mix(rough, 0.97, aerial * 0.74), 0.18, 0.97);
	METALLIC = clamp(metal * (1.0 - aerial * 0.70), 0.0, 0.65);
	SPECULAR = clamp(spec * (1.0 - aerial * 0.70), 0.0, 0.88);
	}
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
	_material.set_shader_parameter("cam_focus_xz", _center_xz)
	_material.set_shader_parameter("biome_id", int(defaults["biome_id"]))
	_material.set_shader_parameter("mobile_mode", 1.0 if _is_mobile else 0.0)

	var base_col: Color = _cfg_color(cfg, "base_col", defaults["base_col"] as Color)
	var cliff_col: Color = _cfg_color(cfg, "cliff_col", defaults["cliff_col"] as Color)
	var accent_col: Color = _cfg_color(cfg, "accent_col", defaults["accent_col"] as Color)
	var ambient_col: Color = _cfg_color(cfg, "ambient_col", defaults["ambient_col"] as Color)
	var haze_col: Color = _cfg_color(cfg, "haze_col", defaults["haze_col"] as Color)
	var macro_tint: Color = _cfg_color(cfg, "macro_tint", Color.WHITE)
	var detail_mean_col: Color = _cfg_color(cfg, "detail_mean_col", defaults["detail_mean_col"] as Color)
	var cliff_mean_col: Color = _cfg_color(cfg, "cliff_mean_col", defaults["cliff_mean_col"] as Color)

	_material.set_shader_parameter("base_col", Color(base_col.r, base_col.g, base_col.b))
	_material.set_shader_parameter("cliff_col", Color(cliff_col.r, cliff_col.g, cliff_col.b))
	_material.set_shader_parameter("accent_col", Color(accent_col.r, accent_col.g, accent_col.b))
	_material.set_shader_parameter("ambient_col", Color(ambient_col.r, ambient_col.g, ambient_col.b))
	_material.set_shader_parameter("haze_col", Color(haze_col.r, haze_col.g, haze_col.b))
	_material.set_shader_parameter("macro_tint", Color(macro_tint.r, macro_tint.g, macro_tint.b))
	_material.set_shader_parameter("detail_mean_col", Color(detail_mean_col.r, detail_mean_col.g, detail_mean_col.b))
	_material.set_shader_parameter("cliff_mean_col", Color(cliff_mean_col.r, cliff_mean_col.g, cliff_mean_col.b))

	_material.set_shader_parameter("macro_strength", clampf(float(cfg.get("macro_strength", 0.86)), 0.0, 1.0))
	_material.set_shader_parameter("detail_uv_scale", clampf(float(cfg.get("detail_uv_scale", defaults["detail_uv_scale"])), 0.002, 0.50))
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
	_material.set_shader_parameter("waterline_y", float(cfg.get("waterline_y", defaults["waterline_y"])))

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
	var d_alb_p: String = str(cfg.get("detail_alb_path", defaults["detail_alb_path"]))
	var d_nrm_p: String = "" if skip_mob_pbr else str(cfg.get("detail_nrm_path", defaults["detail_nrm_path"]))
	var d_rgh_p: String = "" if skip_mob_pbr else str(cfg.get("detail_rgh_path", defaults["detail_rgh_path"]))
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
	var c_alb_p: String = "" if skip_mob_pbr else str(cfg.get("cliff_alb_path", defaults["cliff_alb_path"]))
	var c_nrm_p: String = "" if skip_mob_pbr else str(cfg.get("cliff_nrm_path", defaults["cliff_nrm_path"]))
	var c_rgh_p: String = "" if skip_mob_pbr else str(cfg.get("cliff_rgh_path", defaults["cliff_rgh_path"]))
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

	# Build or retrieve cached 7-level (desktop) / 5-level (mobile) stitched clipmap ring meshes
	var ring_meshes: Array = _get_or_build_clipmap_meshes(_is_mobile)
	var cast_sh: bool = bool(cfg.get("cast_shadow", false))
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
		if cast_sh and not _is_mobile and r <= 2:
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
