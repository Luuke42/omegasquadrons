class_name BinaryBlackHoleFX
extends CompositorEffect

# Real-Time Binary Black Hole RK4 Geodesic Gravitational Lensing Vulkan Compute CompositorEffect.
# Written cleanly for Omega Squadrons v0.30.0 (Godot 4.8 Forward+) on Map #33: "The Maw".
# Runs on EFFECT_CALLBACK_TYPE_POST_TRANSPARENT BEFORE BF2CompositorFX so Panavision
# anamorphic lens streaks, 35mm halation, and AgX tonemapping naturally enhance both accretion disks!
#
# Features:
#   - 4th-order Runge-Kutta (RK4) null-geodesic light bending in unified dual-singularity spacetime
#   - Exact Schwarzschild photon spheres (r = 1.5 * rs) & double Einstein rings / figure-8 bridges
#   - Counter-tilted volumetric turbulent accretion disks with relativistic Doppler beaming & redshift
#   - Depth-aware occlusion so foreground ships, asteroids & Maw Installation cleanly cross in front
#   - Safe automatic no-op on Mobile, Headless, and Compatibility renderers (3D fallback takes over)
# Strictly 7-bit ASCII.

const CONTEXT_NAME: StringName = &"BinaryBlackHoleFX"
const TEX_BH_OUT: StringName = &"maw_bh_out"

# Pass 1: RK4 dual-singularity geodesic raymarch at adaptive render scale (0.75x ultra / 0.50x high)
const GLSL_BH_MARCH: String = """#version 450

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2D src_color;
layout(set = 0, binding = 1) uniform sampler2D src_depth;
layout(rgba16f, set = 0, binding = 2) uniform restrict writeonly image2D dst_bh;

layout(set = 0, binding = 3, std140) uniform MawUBO {
	mat4 inv_proj;
	mat4 proj;
	mat4 cam_to_world;
	mat4 world_to_cam;
	vec4 bh_a;          // xyz = world pos A, w = rs A
	vec4 bh_b;          // xyz = world pos B, w = rs B
	vec4 disk_a;        // xyz = normalized disk normal A, w = spin A (+1 / -1)
	vec4 disk_b;        // xyz = normalized disk normal B, w = spin B (+1 / -1)
	vec4 params;        // x = time_s, y = intensity, z = out_w, w = out_h
	vec4 tint_a;        // rgb = disk A primary tint, w = outer_r_mult
	vec4 tint_b;        // rgb = disk B primary tint, w = max_steps
} ubo;

const float PI = 3.14159265;

float h31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float vnoise3(vec3 p) {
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
	float nx00 = mix(n000, n100, u.x);
	float nx10 = mix(n010, n110, u.x);
	float nx01 = mix(n001, n101, u.x);
	float nx11 = mix(n011, n111, u.x);
	float nxy0 = mix(nx00, nx10, u.y);
	float nxy1 = mix(nx01, nx11, u.y);
	return mix(nxy0, nxy1, u.z);
}

float fbm3(vec3 p) {
	float v = 0.0;
	float a = 0.54;
	for (int i = 0; i < 4; i++) {
		v += a * vnoise3(p);
		p = p * 2.08 + vec3(7.3, -4.1, 5.9);
		a *= 0.48;
	}
	return v;
}

// Reconstruct world-space linear depth from Godot 4 Reverse-Z depth texture
float scene_linear_dist(vec2 uv, out bool is_sky) {
	float raw_d = textureLod(src_depth, uv, 0.0).r;
	if (raw_d <= 1e-6) {
		is_sky = true;
		return 1e8;
	}
	is_sky = false;
	vec4 clip = vec4(uv * 2.0 - 1.0, raw_d, 1.0);
	vec4 view = ubo.inv_proj * clip;
	float inv_w = 1.0 / (abs(view.w) > 1e-7 ? view.w : 1e-7);
	return length(view.xyz * inv_w);
}

// Unified dual-singularity null-geodesic spatial acceleration:
// a = sum_i (-1.5 * rs_i * |r_i x v|^2 / |r_i|^5 * r_i)
vec3 geodesic_accel(vec3 pos, vec3 vel) {
	vec3 r1 = pos - ubo.bh_a.xyz;
	float d1_2 = max(dot(r1, r1), 1.0);
	float d1_5 = d1_2 * d1_2 * sqrt(d1_2);
	vec3 c1 = cross(r1, vel);
	vec3 a1 = -1.5 * ubo.bh_a.w * dot(c1, c1) / d1_5 * r1;

	vec3 r2 = pos - ubo.bh_b.xyz;
	float d2_2 = max(dot(r2, r2), 1.0);
	float d2_5 = d2_2 * d2_2 * sqrt(d2_2);
	vec3 c2 = cross(r2, vel);
	vec3 a2 = -1.5 * ubo.bh_b.w * dot(c2, c2) / d2_5 * r2;

	return a1 + a2;
}

// Sample turbulent, differentially rotating, relativistically Doppler-beamed accretion disk plasma
void eval_accretion_disk(
	vec3 pos,
	vec3 ray_dir,
	vec3 bh_pos,
	float rs,
	vec3 disk_n,
	float spin,
	vec3 base_tint,
	float step_h,
	inout vec3 accum_rgb,
	inout float trans
) {
	vec3 rel = pos - bh_pos;
	float h = dot(rel, disk_n);
	float r_sq = max(dot(rel, rel) - h * h, 0.001);
	float r = sqrt(r_sq);

	float r_in = rs * 1.52;
	float r_out = rs * ubo.tint_a.w;
	if (r < r_in * 0.92 || r > r_out * 1.05) {
		return;
	}

	// Flared disk thickness: razor-thin near inner ISCO, subtly billowing toward outer rim
	float r_norm = clamp((r - r_in) / max(r_out - r_in, 1.0), 0.0, 1.0);
	float half_thick = rs * mix(0.085, 0.42, pow(r_norm, 0.85));
	float abs_h = abs(h);
	if (abs_h > half_thick * 2.4) {
		return;
	}

	// Build orthonormal basis in the tilted disk plane
	vec3 ref_up = abs(disk_n.y) < 0.92 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
	vec3 tx = normalize(cross(ref_up, disk_n));
	vec3 ty = cross(disk_n, tx);
	vec3 planar = rel - disk_n * h;
	float px = dot(planar, tx);
	float py = dot(planar, ty);
	float phi = atan(py, px);

	// Differential Keplerian orbital shear + turbulent plasma filaments
	float inv_r = rs / max(r, rs * 0.5);
	float omega = spin * (0.42 + 1.85 * pow(inv_r, 1.35));
	float spiral_ang = phi + ubo.params.x * omega + log(max(r / rs, 1.0)) * (4.6 * spin);

	// Seamless polar-to-3D swirl sampling (no atan branch seam!)
	vec3 swirl_p = vec3(cos(spiral_ang), sin(spiral_ang), h / max(half_thick, 1.0) * 0.45) * (2.6 + r_norm * 3.8);
	swirl_p += vec3(r_norm * 5.2, -ubo.params.x * 0.14 * spin, r_norm * 2.4);
	float turb = fbm3(swirl_p);
	float fine = vnoise3(swirl_p * 2.7 + vec3(3.1, -1.7, 2.2));

	// Concentric spiral density lanes & fiery inner ISCO plasma ridge
	float lanes = 0.52 + 0.48 * sin(r_norm * 28.0 + turb * 5.8 - ubo.params.x * 0.55);
	float filament = smoothstep(0.24, 0.86, turb * 0.72 + fine * 0.28) * (0.45 + 0.55 * lanes);

	float vert_env = exp(-(abs_h * abs_h) / max(half_thick * half_thick * 0.55, 1e-4));
	float inner_fade = smoothstep(r_in * 0.94, r_in * 1.18, r);
	float outer_fade = pow(1.0 - smoothstep(0.25, 1.0, r_norm), 1.65);
	float isco_boost = exp(-pow((r_norm - 0.06) / 0.09, 2.0)) * 2.4;

	float density = vert_env * inner_fade * outer_fade * (filament * 1.15 + isco_boost * 0.45);
	if (density <= 0.002) {
		return;
	}

	// Relativistic orbital velocity tangent + Doppler beaming + gravitational redshift!
	vec3 radial_hat = normalize(planar + vec3(1e-5));
	vec3 orb_tan = normalize(cross(disk_n, radial_hat)) * spin;
	float beta = clamp(sqrt(0.48 * inv_r), 0.04, 0.62);
	float cos_th = dot(orb_tan, -ray_dir);
	float gamma_inv = sqrt(max(0.15, 1.0 - beta * beta));
	float doppler = clamp(gamma_inv / max(0.32, 1.0 - beta * cos_th), 0.42, 2.35);
	float grav_red = sqrt(clamp(1.0 - rs / max(r, rs * 1.05), 0.14, 1.0));
	float shift = doppler * grav_red;

	// Blackbody-inspired spectral temperature color:
	// Approaching inner rim -> incandescent blue-white; mid disk -> radiant amber-gold; receding -> deep fiery crimson
	float temp_k = clamp((1.0 - r_norm * 0.85) * 0.62 + (shift - 0.65) * 0.55 + isco_boost * 0.25, 0.0, 1.4);
	vec3 col_cool = vec3(0.86, 0.18, 0.04);
	vec3 col_mid = base_tint;
	vec3 col_hot = vec3(0.95, 0.97, 1.05);
	vec3 plasma_col = mix(col_cool, col_mid, smoothstep(0.0, 0.62, temp_k));
	plasma_col = mix(plasma_col, col_hot, smoothstep(0.58, 1.25, temp_k));

	// Relativistic intensity beaming (D^2.4 clamped cleanly for AgX HDR stability)
	float beam_mul = pow(clamp(shift, 0.45, 1.95), 2.35);
	float ds_norm = step_h / max(rs, 1.0);
	float alpha_step = clamp(density * ds_norm * 1.55, 0.0, 0.72);
	vec3 emit = plasma_col * (density * beam_mul * (2.6 + isco_boost * 1.8)) * ds_norm;

	accum_rgb += trans * emit;
	trans *= (1.0 - alpha_step * 0.42 * smoothstep(0.06, 0.36, density));
}

// Warped Akkadese Maelstrom golden-cobalt nebula & crisp lensed starfield for deflected rays
vec3 sample_lensed_maelstrom(vec3 dir_w) {
	vec3 d = normalize(dir_w);
	float n1 = fbm3(d * 3.2 + vec3(1.4, -0.8, 2.7));
	float n2 = fbm3(d * 6.8 + vec3(-4.1, 2.9, -1.6) + vec3(n1 * 1.2));
	float band = exp(-pow(d.y * 2.2 + (n1 - 0.5) * 0.9, 2.0) * 2.6);
	vec3 gold_neb = vec3(0.42, 0.24, 0.09) * smoothstep(0.32, 0.86, n1 * 0.6 + n2 * 0.4) * band;
	vec3 cobalt_neb = vec3(0.06, 0.14, 0.30) * smoothstep(0.38, 0.84, n2) * (0.45 + 0.55 * band);

	// Crisp lensed pinpoint stars that stretch into authentic Einstein arcs around the photon rings
	vec3 scell = floor(d * 185.0);
	float sh = h31(scell);
	float star = 0.0;
	if (sh > 0.986) {
		vec3 f = fract(d * 185.0) - 0.5;
		float sd = length(f);
		star = exp(-sd * sd * 34.0) * (1.2 + 2.6 * fract(sh * 97.1));
	}
	vec3 star_col = mix(vec3(0.75, 0.88, 1.0), vec3(1.0, 0.86, 0.64), fract(sh * 31.7));
	return (gold_neb + cobalt_neb) * 0.72 + star_col * star;
}

void main() {
	ivec2 dst_sz = imageSize(dst_bh);
	ivec2 gid = ivec2(gl_GlobalInvocationID.xy);
	if (gid.x >= dst_sz.x || gid.y >= dst_sz.y) {
		return;
	}

	vec2 uv = (vec2(gid) + vec2(0.5)) / vec2(dst_sz);

	// Reconstruct world-space primary camera ray
	vec4 clip_far = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
	vec4 view_far = ubo.inv_proj * clip_far;
	vec3 view_dir = normalize(view_far.xyz / (abs(view_far.w) > 1e-7 ? view_far.w : 1e-7));
	vec3 ray_orig = (ubo.cam_to_world * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	vec3 ray_dir = normalize((ubo.cam_to_world * vec4(view_dir, 0.0)).xyz);

	// Fast bounding-sphere cone check with generous outer feather so lensing melts invisibly into deep space
	float infl_a = ubo.bh_a.w * (ubo.tint_a.w + 7.8);
	float infl_b = ubo.bh_b.w * (ubo.tint_a.w + 7.8);
	vec3 to_a = ubo.bh_a.xyz - ray_orig;
	vec3 to_b = ubo.bh_b.xyz - ray_orig;
	float ta = max(dot(to_a, ray_dir), 0.0);
	float tb = max(dot(to_b, ray_dir), 0.0);
	float ca_dist = length(to_a - ray_dir * ta);
	float cb_dist = length(to_b - ray_dir * tb);
	bool inside_shell = (length(to_a) < infl_a || length(to_b) < infl_b);
	if (ca_dist > infl_a && cb_dist > infl_b && !inside_shell) {
		imageStore(dst_bh, gid, vec4(0.0, 0.0, 0.0, 0.0));
		return;
	}
	float shell_fade = inside_shell ? 1.0 : max(
		1.0 - smoothstep(infl_a * 0.62, infl_a * 0.98, ca_dist),
		1.0 - smoothstep(infl_b * 0.62, infl_b * 0.98, cb_dist)
	);

	bool is_sky = false;
	float scene_dist = scene_linear_dist(uv, is_sky);

	// Jump forward cleanly toward the outer bounding shell of the closer gravity well + IGN micro-jitter
	float entry_a = max(0.0, ta - infl_a);
	float entry_b = max(0.0, tb - infl_b);
	float start_t = inside_shell ? 0.0 : min(entry_a, entry_b);
	if (!is_sky && start_t > scene_dist) {
		imageStore(dst_bh, gid, vec4(0.0, 0.0, 0.0, 0.0));
		return;
	}

	float ign = fract(52.9829189 * fract(dot(vec2(gid), vec2(0.06711056, 0.00583715))));
	vec3 pos = ray_orig + ray_dir * start_t;
	vec3 vel = ray_dir;
	float traveled = start_t;

	vec3 accum_rgb = vec3(0.0);
	float trans = 1.0;
	bool captured = false;
	bool hit_scene = false;
	float min_r_norm_a = 999.0;
	float min_r_norm_b = 999.0;

	int max_steps = int(clamp(ubo.tint_b.w, 36.0, 88.0));
	float max_travel = max(length(to_a) + infl_a * 2.2, length(to_b) + infl_b * 2.2);

	for (int s = 0; s < 88; s++) {
		if (s >= max_steps) {
			break;
		}
		float dist_a = length(pos - ubo.bh_a.xyz);
		float dist_b = length(pos - ubo.bh_b.xyz);
		float ra_n = dist_a / max(ubo.bh_a.w, 1.0);
		float rb_n = dist_b / max(ubo.bh_b.w, 1.0);
		min_r_norm_a = min(min_r_norm_a, ra_n);
		min_r_norm_b = min(min_r_norm_b, rb_n);

		// Event horizon capture!
		if (dist_a <= ubo.bh_a.w * 1.02 || dist_b <= ubo.bh_b.w * 1.02) {
			captured = true;
			break;
		}

		// Adaptive RK4 step: fine near either photon sphere / disk, larger in open corridor
		float min_d = min(dist_a, dist_b);
		float h = clamp(min_d * 0.098, 5.0, 210.0);
		// Tighten step when crossing either tilted accretion disk plane for silky-smooth spiral arms (zero banding!)
		float ha_plane = abs(dot(pos - ubo.bh_a.xyz, ubo.disk_a.xyz));
		float hb_plane = abs(dot(pos - ubo.bh_b.xyz, ubo.disk_b.xyz));
		if (ra_n < ubo.tint_a.w + 0.7 && ha_plane < ubo.bh_a.w * 1.10) {
			h = min(h, ubo.bh_a.w * 0.105);
		}
		if (rb_n < ubo.tint_a.w + 0.7 && hb_plane < ubo.bh_b.w * 1.10) {
			h = min(h, ubo.bh_b.w * 0.105);
		}
		if (s == 0) {
			h *= (0.45 + 0.55 * ign);
		}
		if (!is_sky && traveled + h > scene_dist) {
			h = max(0.0, scene_dist - traveled);
			if (h < 0.2) {
				hit_scene = true;
				break;
			}
		}

		// 4th-order Runge-Kutta (RK4) step for null geodesic (pos, vel)
		vec3 k1_p = vel;
		vec3 k1_v = geodesic_accel(pos, vel);

		vec3 p2 = pos + 0.5 * h * k1_p;
		vec3 v2 = normalize(vel + 0.5 * h * k1_v);
		vec3 k2_p = v2;
		vec3 k2_v = geodesic_accel(p2, v2);

		vec3 p3 = pos + 0.5 * h * k2_p;
		vec3 v3 = normalize(vel + 0.5 * h * k2_v);
		vec3 k3_p = v3;
		vec3 k3_v = geodesic_accel(p3, v3);

		vec3 p4 = pos + h * k3_p;
		vec3 v4 = normalize(vel + h * k3_v);
		vec3 k4_p = v4;
		vec3 k4_v = geodesic_accel(p4, v4);

		vec3 mid_pos = pos + (h * (0.25 + 0.50 * ign)) * vel;
		pos += (h / 6.0) * (k1_p + 2.0 * k2_p + 2.0 * k3_p + k4_p);
		vel = normalize(vel + (h / 6.0) * (k1_v + 2.0 * k2_v + 2.0 * k3_v + k4_v));
		traveled += h;

		// Accumulate volumetric Doppler-beamed plasma from both tilted accretion disks
		eval_accretion_disk(mid_pos, vel, ubo.bh_a.xyz, ubo.bh_a.w, ubo.disk_a.xyz, ubo.disk_a.w, ubo.tint_a.rgb, h, accum_rgb, trans);
		eval_accretion_disk(mid_pos, vel, ubo.bh_b.xyz, ubo.bh_b.w, ubo.disk_b.xyz, ubo.disk_b.w, ubo.tint_b.rgb, h, accum_rgb, trans);

		if (trans < 0.025) {
			break;
		}
		if (!is_sky && traveled >= scene_dist - 0.5) {
			hit_scene = true;
			break;
		}
		if (traveled > max_travel && dist_a > infl_a && dist_b > infl_b) {
			break;
		}
	}

	// Crisp golden-white photon-sphere Einstein ring rim glow right at b_crit (r_min ~ 1.50..1.72 rs)
	float photon_a = exp(-pow((min_r_norm_a - 1.54) / 0.14, 2.0)) * (captured ? 0.45 : 1.0);
	float photon_b = exp(-pow((min_r_norm_b - 1.54) / 0.14, 2.0)) * (captured ? 0.45 : 1.0);
	if (!hit_scene) {
		accum_rgb += trans * (ubo.tint_a.rgb * 1.45 + vec3(0.45)) * (photon_a * 0.65);
		accum_rgb += trans * (ubo.tint_b.rgb * 1.45 + vec3(0.45)) * (photon_b * 0.65);
	}

	// Compute lensing distortion strength & background blend alpha
	float bend_cos = clamp(dot(ray_dir, vel), -1.0, 1.0);
	float bend_ang = acos(bend_cos);
	float lens_mask = 0.0;
	vec3 bg_lensed = vec3(0.0);

	if (hit_scene) {
		// Foreground ship/asteroid occluded the black hole: only keep accretion plasma IN FRONT of the ship!
		lens_mask = clamp(1.0 - trans, 0.0, 1.0);
		imageStore(dst_bh, gid, vec4(accum_rgb * ubo.params.y, lens_mask));
		return;
	}

	if (captured) {
		// Pure pitch-black event horizon shadow behind any foreground accretion plasma!
		lens_mask = 1.0;
		imageStore(dst_bh, gid, vec4(accum_rgb * ubo.params.y, lens_mask));
		return;
	}

	// Escaped ray: reproject bent direction into screen UV to warp real scene stars/nebula,
	// blended seamlessly with procedural warped Akkadese Maelstrom sky for large Einstein deflections!
	float warp_k = smoothstep(0.025, 0.28, bend_ang) * shell_fade;
	if (warp_k > 0.002) {
		vec3 bent_view = (ubo.world_to_cam * vec4(vel, 0.0)).xyz;
		vec3 proc_sky = sample_lensed_maelstrom(vel);
		vec3 sampled_bg = proc_sky;
		if (bent_view.z < -0.05) {
			vec4 bclip = ubo.proj * vec4(bent_view, 1.0);
			vec2 buv = (bclip.xy / max(bclip.w, 1e-5)) * 0.5 + 0.5;
			float edge_ok = smoothstep(0.0, 0.06, buv.x) * smoothstep(1.0, 0.94, buv.x) * smoothstep(0.0, 0.06, buv.y) * smoothstep(1.0, 0.94, buv.y);
			float b_raw_d = textureLod(src_depth, clamp(buv, vec2(0.002), vec2(0.998)), 0.0).r;
			// Only reuse screen color if the bent UV actually hits sky (prevents duplicating foreground ships!)
			if (edge_ok > 0.05 && b_raw_d <= 1e-6) {
				vec3 sc_col = textureLod(src_color, clamp(buv, vec2(0.002), vec2(0.998)), 0.0).rgb;
				sampled_bg = mix(proc_sky, sc_col + proc_sky * 0.28, edge_ok * (1.0 - smoothstep(0.28, 0.95, bend_ang)));
			}
		}
		bg_lensed = sampled_bg;
		lens_mask = clamp(max(warp_k, (1.0 - trans) * shell_fade), 0.0, 1.0);
	} else {
		lens_mask = clamp((1.0 - trans) * shell_fade, 0.0, 1.0);
	}

	vec3 final_rgb = (accum_rgb * shell_fade + trans * bg_lensed * warp_k) * ubo.params.y;
	// Soft HDR knee prevents NaN/fireflies while keeping crisp AgX bloom & Panavision flares
	final_rgb = min(max(final_rgb, vec3(0.0)), vec3(18.0));
	imageStore(dst_bh, gid, vec4(final_rgb, lens_mask));
}
"""

# Pass 2: Full-res depth-aware in-place composite onto HDR color buffer (zero copy, razor-sharp ship silhouettes!)
const GLSL_BH_COMPOSITE: String = """#version 450

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2D src_depth;
layout(set = 0, binding = 1) uniform sampler2D src_bh;
layout(rgba16f, set = 0, binding = 2) uniform image2D io_color;

layout(push_constant, std430) uniform Push {
	vec2 inv_full_size;
	vec2 inv_bh_size;
} pc;

void main() {
	ivec2 sz = imageSize(io_color);
	ivec2 gid = ivec2(gl_GlobalInvocationID.xy);
	if (gid.x >= sz.x || gid.y >= sz.y) {
		return;
	}

	vec2 uv = (vec2(gid) + vec2(0.5)) * pc.inv_full_size;
	vec4 base = imageLoad(io_color, gid);
	float raw_d = texelFetch(src_depth, gid, 0).r;

	// Bilinear sample from RK4 black hole buffer
	vec4 bh = textureLod(src_bh, uv, 0.0);

	// Depth-edge guard: if full-res pixel is solid foreground geometry (ship/station/asteroid),
	// dampen background horizon occlusion bleed at silhouette edges while allowing glowing plasma in front!
	float is_fg = (raw_d > 1e-6) ? 1.0 : 0.0;
	float occlude_a = bh.a * (1.0 - is_fg * 0.92);
	vec3 out_rgb = base.rgb * (1.0 - occlude_a) + bh.rgb * (1.0 - is_fg * 0.35);
	imageStore(io_color, gid, vec4(out_rgb, base.a));
}
"""

var quality_preset: String = "ultra"
var last_compile_ok: bool = false
var last_error_msg: String = ""

var _rd: RenderingDevice = null
var _rd_initialized: bool = false
var _rd_failed: bool = false
var _shader_march: RID = RID()
var _shader_comp: RID = RID()
var _pipe_march: RID = RID()
var _pipe_comp: RID = RID()
var _samp_linear: RID = RID()
var _samp_nearest: RID = RID()
var _ubo_rids: Array[RID] = []

var _param_mutex: Mutex = Mutex.new()
var _bh_a_pos: Vector3 = Vector3(-1550.0, 145.0, -2150.0)
var _bh_a_rs: float = 175.0
var _bh_b_pos: Vector3 = Vector3(1550.0, -135.0, -2150.0)
var _bh_b_rs: float = 160.0
var _disk_a_axis: Vector3 = Vector3(0.28, 0.90, 0.34).normalized()
var _disk_a_spin: float = 1.0
var _disk_b_axis: Vector3 = Vector3(-0.32, 0.88, -0.35).normalized()
var _disk_b_spin: float = -1.0
var _tint_a: Vector3 = Vector3(1.00, 0.56, 0.16)
var _tint_b: Vector3 = Vector3(0.56, 0.76, 1.02)
var _intensity: float = 1.0
var _time_s: float = 0.0
var _enabled_active: bool = true

func _init() -> void:
	effect_callback_type = CompositorEffect.EFFECT_CALLBACK_TYPE_POST_TRANSPARENT
	needs_motion_vectors = false
	needs_normal_roughness = false

func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE:
		# Inline RID cleanup (never call methods on dying instance during PREDELETE)
		if _rd != null:
			for ubo in _ubo_rids:
				if ubo.is_valid():
					_rd.free_rid(ubo)
			_ubo_rids.clear()
			if _samp_linear.is_valid():
				_rd.free_rid(_samp_linear)
				_samp_linear = RID()
			if _samp_nearest.is_valid():
				_rd.free_rid(_samp_nearest)
				_samp_nearest = RID()
			if _pipe_march.is_valid():
				_rd.free_rid(_pipe_march)
				_pipe_march = RID()
			if _pipe_comp.is_valid():
				_rd.free_rid(_pipe_comp)
				_pipe_comp = RID()
			if _shader_march.is_valid():
				_rd.free_rid(_shader_march)
				_shader_march = RID()
			if _shader_comp.is_valid():
				_rd.free_rid(_shader_comp)
				_shader_comp = RID()
			_rd = null

static func is_supported(is_mobile: bool = false) -> bool:
	if is_mobile:
		return false
	if DisplayServer.get_name() == "headless":
		return false
	if OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("mobile"):
		return false
	if RenderingServer.get_current_rendering_method() != "forward_plus":
		return false
	if RenderingServer.get_rendering_device() == null:
		return false
	var loop: MainLoop = Engine.get_main_loop()
	if loop is SceneTree:
		var tree: SceneTree = loop as SceneTree
		if tree.root != null:
			var sq: Node = tree.root.get_node_or_null("SquadronState")
			if sq != null and sq.has_method("is_mobile_mode") and bool(sq.call("is_mobile_mode")):
				return false
	return true

static func attach_to_world_env(world_env: WorldEnvironment, quality: String = "ultra", is_mobile: bool = false) -> BinaryBlackHoleFX:
	if world_env == null or not is_instance_valid(world_env):
		return null
	if not is_supported(is_mobile):
		return null
	var fx: BinaryBlackHoleFX = new()
	fx.quality_preset = quality.strip_edges().to_lower()
	var comp: Compositor = world_env.compositor
	if comp == null:
		comp = Compositor.new()
	var next_effects: Array[CompositorEffect] = []
	var self_scr: Variant = fx.get_script()
	# Insert BEFORE BF2CompositorFX so Panavision streaks & Kodak halation catch both accretion disks!
	next_effects.append(fx)
	for existing in comp.compositor_effects:
		if existing != null and existing.get_script() != self_scr:
			next_effects.append(existing)
	comp.compositor_effects = next_effects
	world_env.compositor = comp
	return fx

static func detach_from_world_env(world_env: WorldEnvironment) -> void:
	if world_env == null or not is_instance_valid(world_env):
		return
	var comp: Compositor = world_env.compositor
	if comp == null:
		return
	var kept: Array[CompositorEffect] = []
	for existing in comp.compositor_effects:
		if existing != null and not (existing is BinaryBlackHoleFX):
			kept.append(existing)
	comp.compositor_effects = kept

func set_binary_params(
	pos_a: Vector3, rs_a: float, axis_a: Vector3, spin_a: float,
	pos_b: Vector3, rs_b: float, axis_b: Vector3, spin_b: float,
	time_sec: float, intensity: float = 1.0
) -> void:
	_param_mutex.lock()
	_bh_a_pos = pos_a
	_bh_a_rs = maxf(rs_a, 10.0)
	_disk_a_axis = axis_a.normalized()
	_disk_a_spin = spin_a
	_bh_b_pos = pos_b
	_bh_b_rs = maxf(rs_b, 10.0)
	_disk_b_axis = axis_b.normalized()
	_disk_b_spin = spin_b
	_time_s = time_sec
	_intensity = clampf(intensity, 0.0, 2.0)
	_param_mutex.unlock()

func _compile_compute(rd: RenderingDevice, glsl: String, label: String) -> RID:
	var src: RDShaderSource = RDShaderSource.new()
	src.language = RenderingDevice.SHADER_LANGUAGE_GLSL
	src.source_compute = glsl
	var spirv: RDShaderSPIRV = rd.shader_compile_spirv_from_source(src)
	var err: String = spirv.compile_error_compute
	if not err.is_empty():
		last_error_msg = "BinaryBlackHoleFX %s compile error: %s" % [label, err]
		push_error(last_error_msg)
		return RID()
	var rid: RID = rd.shader_create_from_spirv(spirv)
	if not rid.is_valid():
		last_error_msg = "BinaryBlackHoleFX %s shader_create failed" % label
		push_error(last_error_msg)
		return RID()
	return rid

func _init_rd(rd: RenderingDevice) -> bool:
	if _rd_initialized:
		return not _rd_failed
	_rd_initialized = true
	_rd = rd
	if _rd == null:
		_rd_failed = true
		return false

	_shader_march = _compile_compute(_rd, GLSL_BH_MARCH, "march")
	_shader_comp = _compile_compute(_rd, GLSL_BH_COMPOSITE, "composite")
	if not (_shader_march.is_valid() and _shader_comp.is_valid()):
		_rd_failed = true
		return false
	_pipe_march = _rd.compute_pipeline_create(_shader_march)
	_pipe_comp = _rd.compute_pipeline_create(_shader_comp)
	if not (_pipe_march.is_valid() and _pipe_comp.is_valid()):
		last_error_msg = "BinaryBlackHoleFX compute_pipeline_create failed"
		push_error(last_error_msg)
		_rd_failed = true
		return false

	var lin := RDSamplerState.new()
	lin.min_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
	lin.mag_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
	lin.mip_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	lin.repeat_u = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	lin.repeat_v = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	_samp_linear = _rd.sampler_create(lin)

	var near := RDSamplerState.new()
	near.min_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near.mag_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near.mip_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near.repeat_u = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	near.repeat_v = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	_samp_nearest = _rd.sampler_create(near)

	# UBO size = 4 mat4 (64 floats) + 7 vec4 (28 floats) = 92 floats = 368 bytes
	var z := PackedByteArray()
	z.resize(368)
	for _i in range(2):
		_ubo_rids.append(_rd.uniform_buffer_create(368, z))

	last_compile_ok = true
	return true

func _ensure_ubo(rd: RenderingDevice, view: int) -> RID:
	while _ubo_rids.size() <= view:
		var z := PackedByteArray()
		z.resize(368)
		_ubo_rids.append(rd.uniform_buffer_create(368, z))
	return _ubo_rids[view]

func _ensure_buffers(buffers: RenderSceneBuffersRD, bh_sz: Vector2i, views: int) -> bool:
	var need: bool = false
	if not buffers.has_texture(CONTEXT_NAME, TEX_BH_OUT):
		need = true
	else:
		var f_bh: RDTextureFormat = buffers.get_texture_format(CONTEXT_NAME, TEX_BH_OUT)
		if f_bh == null or f_bh.width != bh_sz.x or f_bh.height != bh_sz.y or f_bh.array_layers != views:
			need = true
	if need:
		buffers.clear_context(CONTEXT_NAME)
		var bh_use: int = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
		buffers.create_texture(CONTEXT_NAME, TEX_BH_OUT, RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT, bh_use, RenderingDevice.TEXTURE_SAMPLES_1, bh_sz, views, 1, true, true)
	return buffers.has_texture(CONTEXT_NAME, TEX_BH_OUT)

static func _write_proj(arr: PackedFloat32Array, ofs: int, m: Projection) -> void:
	arr[ofs + 0] = m.x.x; arr[ofs + 1] = m.x.y; arr[ofs + 2] = m.x.z; arr[ofs + 3] = m.x.w
	arr[ofs + 4] = m.y.x; arr[ofs + 5] = m.y.y; arr[ofs + 6] = m.y.z; arr[ofs + 7] = m.y.w
	arr[ofs + 8] = m.z.x; arr[ofs + 9] = m.z.y; arr[ofs + 10] = m.z.z; arr[ofs + 11] = m.z.w
	arr[ofs + 12] = m.w.x; arr[ofs + 13] = m.w.y; arr[ofs + 14] = m.w.z; arr[ofs + 15] = m.w.w

static func _write_xf(arr: PackedFloat32Array, ofs: int, xf: Transform3D) -> void:
	# GLSL mat4 column-major: Basis columns x, y, z + origin w
	arr[ofs + 0] = xf.basis.x.x; arr[ofs + 1] = xf.basis.x.y; arr[ofs + 2] = xf.basis.x.z; arr[ofs + 3] = 0.0
	arr[ofs + 4] = xf.basis.y.x; arr[ofs + 5] = xf.basis.y.y; arr[ofs + 6] = xf.basis.y.z; arr[ofs + 7] = 0.0
	arr[ofs + 8] = xf.basis.z.x; arr[ofs + 9] = xf.basis.z.y; arr[ofs + 10] = xf.basis.z.z; arr[ofs + 11] = 0.0
	arr[ofs + 12] = xf.origin.x; arr[ofs + 13] = xf.origin.y; arr[ofs + 14] = xf.origin.z; arr[ofs + 15] = 1.0

func _render_callback(p_effect_callback_type: int, p_render_data: RenderData) -> void:
	if p_effect_callback_type != CompositorEffect.EFFECT_CALLBACK_TYPE_POST_TRANSPARENT:
		return
	if not _enabled_active or p_render_data == null:
		return
	var rd: RenderingDevice = RenderingServer.get_rendering_device()
	if rd == null or not _init_rd(rd):
		return
	var buffers: RenderSceneBuffersRD = p_render_data.get_render_scene_buffers() as RenderSceneBuffersRD
	var scene_data: RenderSceneDataRD = p_render_data.get_render_scene_data() as RenderSceneDataRD
	if buffers == null or scene_data == null:
		return

	var full_sz: Vector2i = buffers.get_internal_size()
	if full_sz.x < 16 or full_sz.y < 16:
		return
	var scale_k: float = 0.72 if quality_preset == "ultra" else (0.52 if quality_preset == "high" else 0.44)
	var max_steps_f: float = 84.0 if quality_preset == "ultra" else (62.0 if quality_preset == "high" else 48.0)
	var bh_sz := Vector2i(maxi(16, int(round(float(full_sz.x) * scale_k))), maxi(16, int(round(float(full_sz.y) * scale_k))))
	var views: int = maxi(1, buffers.get_view_count())
	if not _ensure_buffers(buffers, bh_sz, views):
		return

	_param_mutex.lock()
	var pa: Vector3 = _bh_a_pos
	var rsa: float = _bh_a_rs
	var da: Vector3 = _disk_a_axis
	var sa: float = _disk_a_spin
	var pb: Vector3 = _bh_b_pos
	var rsb: float = _bh_b_rs
	var db: Vector3 = _disk_b_axis
	var sb: float = _disk_b_spin
	var t_s: float = _time_s
	var inten: float = _intensity
	var ta_col: Vector3 = _tint_a
	var tb_col: Vector3 = _tint_b
	_param_mutex.unlock()

	if inten <= 0.005:
		return

	var cam_xf_base: Transform3D = scene_data.get_cam_transform()

	for v in range(views):
		var col_tex: RID = buffers.get_color_layer(v)
		var dep_tex: RID = buffers.get_depth_layer(v)
		var bh_tex: RID = buffers.get_texture_slice(CONTEXT_NAME, TEX_BH_OUT, v, 0, 1, 1)
		if not (col_tex.is_valid() and dep_tex.is_valid() and bh_tex.is_valid()):
			continue

		var proj: Projection = scene_data.get_view_projection(v)
		var inv_proj: Projection = proj.inverse()
		var eye_off: Vector3 = scene_data.get_view_eye_offset(v)
		var cam_to_world: Transform3D = cam_xf_base * Transform3D(Basis.IDENTITY, eye_off)
		var world_to_cam: Transform3D = cam_to_world.affine_inverse()

		var f := PackedFloat32Array()
		f.resize(92)
		_write_proj(f, 0, inv_proj)
		_write_proj(f, 16, proj)
		_write_xf(f, 32, cam_to_world)
		_write_xf(f, 48, world_to_cam)
		f[64] = pa.x; f[65] = pa.y; f[66] = pa.z; f[67] = rsa
		f[68] = pb.x; f[69] = pb.y; f[70] = pb.z; f[71] = rsb
		f[72] = da.x; f[73] = da.y; f[74] = da.z; f[75] = sa
		f[76] = db.x; f[77] = db.y; f[78] = db.z; f[79] = sb
		f[80] = t_s; f[81] = inten; f[82] = float(bh_sz.x); f[83] = float(bh_sz.y)
		f[84] = ta_col.x; f[85] = ta_col.y; f[86] = ta_col.z; f[87] = 6.2
		f[88] = tb_col.x; f[89] = tb_col.y; f[90] = tb_col.z; f[91] = max_steps_f

		var ubo_rid: RID = _ensure_ubo(rd, v)
		var ubo_bytes: PackedByteArray = f.to_byte_array()
		rd.buffer_update(ubo_rid, 0, ubo_bytes.size(), ubo_bytes)

		# Pass 1: RK4 dual-singularity geodesic raymarch
		var u0 := RDUniform.new()
		u0.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u0.binding = 0
		u0.add_id(_samp_linear)
		u0.add_id(col_tex)

		var u1 := RDUniform.new()
		u1.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u1.binding = 1
		u1.add_id(_samp_nearest)
		u1.add_id(dep_tex)

		var u2 := RDUniform.new()
		u2.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
		u2.binding = 2
		u2.add_id(bh_tex)

		var u3 := RDUniform.new()
		u3.uniform_type = RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER
		u3.binding = 3
		u3.add_id(ubo_rid)

		var set1: RID = UniformSetCacheRD.get_cache(_shader_march, 0, [u0, u1, u2, u3])

		# Pass 2: Full-res depth-aware in-place composite directly on col_tex (single compute list + barrier!)
		var c0 := RDUniform.new()
		c0.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		c0.binding = 0
		c0.add_id(_samp_nearest)
		c0.add_id(dep_tex)

		var c1 := RDUniform.new()
		c1.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		c1.binding = 1
		c1.add_id(_samp_linear)
		c1.add_id(bh_tex)

		var c2 := RDUniform.new()
		c2.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
		c2.binding = 2
		c2.add_id(col_tex)

		var pc_f := PackedFloat32Array([1.0 / float(full_sz.x), 1.0 / float(full_sz.y), 1.0 / float(bh_sz.x), 1.0 / float(bh_sz.y)])
		var set2: RID = UniformSetCacheRD.get_cache(_shader_comp, 0, [c0, c1, c2])
		var cl: int = rd.compute_list_begin()
		rd.compute_list_bind_compute_pipeline(cl, _pipe_march)
		rd.compute_list_bind_uniform_set(cl, set1, 0)
		rd.compute_list_dispatch(cl, (bh_sz.x + 7) / 8, (bh_sz.y + 7) / 8, 1)
		rd.compute_list_add_barrier(cl)
		rd.compute_list_bind_compute_pipeline(cl, _pipe_comp)
		rd.compute_list_bind_uniform_set(cl, set2, 0)
		rd.compute_list_set_push_constant(cl, pc_f.to_byte_array(), 16)
		rd.compute_list_dispatch(cl, (full_sz.x + 7) / 8, (full_sz.y + 7) / 8, 1)
		rd.compute_list_end()
