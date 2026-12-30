class_name BF2CompositorFX
extends CompositorEffect

# Battlefront II (2017) / ILM Panavision Anamorphic Film Optics v2 Vulkan Compute Post-FX for Godot 4.8 Forward+.
# Runs on EFFECT_CALLBACK_TYPE_POST_TRANSPARENT directly on HDR color + depth buffers
# before AgX tonemapping via native RenderingDevice Vulkan compute shaders:
#   1. Dual-Tint ILM Panavision Anamorphic Horizontal Lens Streaks (cool cyan + warm golden-amber optical coating)
#   2. True 35mm Kodak Vision3 Film Halation (warm scarlet-amber film-base scatter tightly around HDR peaks > 2.2)
#   3. Screen-Space Contact Shadows / Micro-Occlusion (8-step blue-noise short-range Reverse-Z raymarch + penumbra)
#   4. Per-Pixel Radial / Rotational Flight Motion Blur (center crosshair r < 0.22 razor-sharp)
#   5. Subtle Filmic Monochrome Micro-Grain & Extreme-Corner Chromatic Micro-Fringe
# Safe no-op on Mobile, Headless, Compatibility renderer, and stereo VR motion-blur/CA skip.
# Strictly 7-bit ASCII.

const CONTEXT_NAME: StringName = &"BF2CompositorFX"
const TEX_STREAK_A: StringName = &"bf2_streak_a"
const TEX_STREAK_B: StringName = &"bf2_streak_b"
const TEX_WORK_COL: StringName = &"bf2_work_col"

# The names in the settings file are older than the labels in the menu: "ultra" is CINEMATIC, "high" is BALANCED and
# "balanced" is PERFORMANCE. The two smaller modes draw fewer pixels, and FSR 2 puts the detail back over several frames.
const RENDER_SCALE: Dictionary = {"ultra": 1.0, "high": 0.68, "balanced": 0.50}
const MESH_LOD_PIXELS: Dictionary = {"ultra": 1.0, "high": 1.3, "balanced": 2.0}
const ANISOTROPY: Dictionary = {"ultra": Viewport.ANISOTROPY_16X, "high": Viewport.ANISOTROPY_8X, "balanced": Viewport.ANISOTROPY_4X}

const GLSL_ANAMORPHIC_EXTRACT: String = """#version 450

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2D src_color;
layout(rgba16f, set = 0, binding = 1) uniform restrict writeonly image2D dst_streak;

layout(push_constant, std430) uniform Params {
	vec2 inv_half_size;
	float threshold;
	float soft_knee;
} pc;

vec3 extract_bright(vec3 c, float thresh, float knee) {
	c = max(c, vec3(0.0));
	// Guard NaN/Inf without extra branches
	c = min(c, vec3(64.0));
	float peak = max(c.r, max(c.g, c.b));
	float soft = clamp(peak - thresh + knee, 0.0, 2.0 * knee);
	soft = (soft * soft) / max(4.0 * knee, 0.0001);
	float contrib = max(soft, peak - thresh) / max(peak, 0.0001);
	vec3 b = c * contrib;
	// Filmic highlight shoulder caps giant explosions so pinpoint engines & lasers shine crisply
	float b_peak = max(b.r, max(b.g, b.b));
	if (b_peak > 0.0001) {
		float comp = b_peak / (1.0 + b_peak * 0.26);
		b *= (comp / b_peak);
	}
	return b;
}

void main() {
	ivec2 dst_sz = imageSize(dst_streak);
	ivec2 gid = ivec2(gl_GlobalInvocationID.xy);
	if (gid.x >= dst_sz.x || gid.y >= dst_sz.y) {
		return;
	}

	vec2 uv = (vec2(gid) + vec2(0.5)) * pc.inv_half_size;
	vec2 tx = pc.inv_half_size;

	// 5-tap horizontal pre-filter using hardware 2x2 bilinear downsample for vertically razor-clean streaks
	vec3 acc = vec3(0.0);
	const float wx[5] = float[5](0.12, 0.22, 0.32, 0.22, 0.12);
	for (int i = -2; i <= 2; i++) {
		vec2 suv = uv + vec2(float(i) * tx.x, 0.0);
		vec3 s = textureLod(src_color, suv, 0.0).rgb;
		acc += extract_bright(s, pc.threshold, pc.soft_knee) * wx[i + 2];
	}

	imageStore(dst_streak, gid, vec4(acc, 1.0));
}
"""

const GLSL_ANAMORPHIC_STREAK: String = """#version 450

layout(local_size_x = 16, local_size_y = 4, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2D src_bright;
layout(rgba16f, set = 0, binding = 1) uniform restrict writeonly image2D dst_streak;

layout(push_constant, std430) uniform Params {
	vec2 inv_half_size;
	float streak_span;
	float coat_strength;
} pc;

vec3 tint_anamorphic(vec3 c, float coat_k) {
	float mx = max(c.r, max(c.g, c.b));
	if (mx <= 0.0001) {
		return vec3(0.0);
	}
	vec3 src_hue = c / mx;
	// Dual-tint Panavision optical coating: cool ion/laser peaks get electric-cyan coating;
	// warm explosions, suns & Rebel engines get golden-amber anamorphic coating
	float warm_t = smoothstep(0.12, 0.58, src_hue.r - src_hue.b);
	vec3 cool_coat = vec3(0.42, 0.84, 1.0);
	vec3 warm_coat = vec3(1.0, 0.72, 0.36);
	vec3 optical_coat = mix(cool_coat, warm_coat, warm_t);
	float eff_coat = clamp(coat_k, 0.0, 0.78);
	return mix(src_hue, optical_coat, eff_coat) * mx;
}

void main() {
	ivec2 dst_sz = imageSize(dst_streak);
	ivec2 gid = ivec2(gl_GlobalInvocationID.xy);
	if (gid.x >= dst_sz.x || gid.y >= dst_sz.y) {
		return;
	}

	vec2 uv = (vec2(gid) + vec2(0.5)) * pc.inv_half_size;
	float dx_unit = pc.inv_half_size.x * pc.streak_span;

	// Center core tap preserves crisp source hue with subtle Panavision coating
	vec3 c0 = textureLod(src_bright, uv, 0.0).rgb;
	vec3 sum_core = tint_anamorphic(c0, pc.coat_strength * 0.55) * 1.15;
	float w_core_sum = 1.15;
	vec3 sum_wing = tint_anamorphic(c0, pc.coat_strength * 0.70) * 0.75;
	float w_wing_sum = 0.75;

	// Symmetric -20..+20 two-band exponential Panavision horizontal lens streak sweep:
	// tight inner flare gives pinpoint X-Wing engines & lasers crisp glints;
	// long outer wing gives classic ILM cool-cyan coated horizontal lens streaks
	for (int k = 1; k <= 20; k++) {
		float fk = float(k);
		float off_x = (fk * 1.10 + fk * fk * 0.115) * dx_unit;
		float w_inner = exp(-fk * 0.36);
		float w_outer = exp(-fk * 0.145) / (1.0 + fk * 0.05);
		float coat_k = pc.coat_strength * mix(0.75, 1.42, fk * 0.05);

		vec3 s_pos = textureLod(src_bright, vec2(uv.x + off_x, uv.y), 0.0).rgb;
		vec3 s_neg = textureLod(src_bright, vec2(uv.x - off_x, uv.y), 0.0).rgb;
		vec3 pair_c = tint_anamorphic(s_pos, coat_k) + tint_anamorphic(s_neg, coat_k);

		sum_core += pair_c * w_inner;
		w_core_sum += 2.0 * w_inner;
		sum_wing += pair_c * w_outer;
		w_wing_sum += 2.0 * w_outer;
	}

	vec3 core_band = (sum_core / max(w_core_sum, 0.0001)) * 1.45;
	vec3 wing_band = (sum_wing / max(w_wing_sum, 0.0001)) * 2.55;
	vec3 out_streak = core_band + wing_band;
	// Soft filmic knee keeps huge explosions silky & controlled while pinpoint engines stay vivid
	float out_peak = max(out_streak.r, max(out_streak.g, out_streak.b));
	if (out_peak > 0.0001) {
		float kneed = out_peak / (1.0 + out_peak * 0.28);
		out_streak *= (kneed / out_peak);
	}
	imageStore(dst_streak, gid, vec4(out_streak, 1.0));
}
"""

const GLSL_COMPOSITE: String = """#version 450

layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;

layout(set = 0, binding = 0) uniform sampler2D src_color;
layout(set = 0, binding = 1) uniform sampler2D src_depth;
layout(set = 0, binding = 2) uniform sampler2D src_streak;
layout(rgba16f, set = 0, binding = 3) uniform restrict writeonly image2D dst_color;

layout(set = 0, binding = 4, std140) uniform ParamsUBO {
	mat4 proj;
	mat4 inv_proj;
	vec4 sun_and_cs;    // xyz = sun_view_dir, w = contact_shadow_strength
	vec4 motion_p;      // x = boost_blur, y = ang_vel_x, z = ang_vel_y, w = is_cockpit
	vec4 fx_p;          // x = anamorphic_strength, y = grain_strength, z = ca_strength, w = time_s
	vec4 screen_p;      // x = width, y = height, z = is_stereo, w = halation_strength
} ubo;

vec3 reconstruct_view_pos(vec2 uv, float raw_d) {
	vec4 clip = vec4(uv * 2.0 - 1.0, raw_d, 1.0);
	vec4 view = ubo.inv_proj * clip;
	float inv_w = 1.0 / (abs(view.w) > 1e-7 ? view.w : 1e-7);
	return view.xyz * inv_w;
}

float linearize_depth(vec2 uv, float raw_d) {
	vec4 clip = vec4(uv * 2.0 - 1.0, raw_d, 1.0);
	float vz = ubo.inv_proj[0][2] * clip.x + ubo.inv_proj[1][2] * clip.y + ubo.inv_proj[2][2] * clip.z + ubo.inv_proj[3][2];
	float vw = ubo.inv_proj[0][3] * clip.x + ubo.inv_proj[1][3] * clip.y + ubo.inv_proj[2][3] * clip.z + ubo.inv_proj[3][3];
	return -(vz / (abs(vw) > 1e-7 ? vw : 1e-7));
}

vec2 project_to_uv(vec3 view_pos) {
	vec4 clip = ubo.proj * vec4(view_pos, 1.0);
	float inv_w = 1.0 / max(clip.w, 1e-5);
	return (clip.xy * inv_w) * 0.5 + 0.5;
}

float ign_hash(vec2 px) {
	return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

float film_grain_tri(vec2 px, float t_seed) {
	vec3 p3 = fract(vec3(px.xyx) * 0.1031 + vec3(t_seed * 0.37, t_seed * 0.71, t_seed * 0.53));
	p3 += dot(p3, p3.yzx + 33.33);
	float n1 = fract((p3.x + p3.y) * p3.z);

	vec3 p4 = fract(vec3((px + vec2(17.0, 31.0)).xyx) * 0.1031 + vec3(t_seed * 0.61, t_seed * 0.29, t_seed * 0.83));
	p4 += dot(p4, p4.yzx + 33.33);
	float n2 = fract((p4.x + p4.y) * p4.z);
	return (n1 + n2) - 1.0;
}

float compute_contact_shadow(ivec2 px, ivec2 sz, vec2 uv, vec2 inv_sz, float raw_d, vec3 view_pos, float lin_z) {
	float dist_fade = 1.0 - smoothstep(260.0, 420.0, lin_z);
	if (dist_fade <= 0.001) {
		return 0.0;
	}

	// Reconstruct robust min-slope view normal from 4 neighboring depth samples
	ivec2 px_r = min(px + ivec2(1, 0), sz - ivec2(1));
	ivec2 px_l = max(px - ivec2(1, 0), ivec2(0));
	ivec2 px_d = min(px + ivec2(0, 1), sz - ivec2(1));
	ivec2 px_u = max(px - ivec2(0, 1), ivec2(0));

	float dr = texelFetch(src_depth, px_r, 0).r;
	float dl = texelFetch(src_depth, px_l, 0).r;
	float dd = texelFetch(src_depth, px_d, 0).r;
	float du = texelFetch(src_depth, px_u, 0).r;

	vec3 pr = (dr > 1e-6) ? reconstruct_view_pos((vec2(px_r) + 0.5) * inv_sz, dr) : view_pos;
	vec3 pl = (dl > 1e-6) ? reconstruct_view_pos((vec2(px_l) + 0.5) * inv_sz, dl) : view_pos;
	vec3 pd = (dd > 1e-6) ? reconstruct_view_pos((vec2(px_d) + 0.5) * inv_sz, dd) : view_pos;
	vec3 pu = (du > 1e-6) ? reconstruct_view_pos((vec2(px_u) + 0.5) * inv_sz, du) : view_pos;

	vec3 dx_r = pr - view_pos;
	vec3 dx_l = view_pos - pl;
	vec3 dy_d = pd - view_pos;
	vec3 dy_u = view_pos - pu;

	vec3 dpdx = (abs(dx_r.z) < abs(dx_l.z)) ? dx_r : dx_l;
	vec3 dpdy = (abs(dy_d.z) < abs(dy_u.z)) ? dy_d : dy_u;
	// Vulkan Y is down (dy points down in screen -> -Y in view space), so cross(dpdy, dpdx) points toward +Z (camera)
	vec3 n_raw = cross(dpdy, dpdx);
	float n_len2 = dot(n_raw, n_raw);
	if (n_len2 < 1e-12) {
		return 0.0;
	}
	vec3 view_n = n_raw * inversesqrt(n_len2);
	if (view_n.z < 0.0) {
		view_n = -view_n;
	}

	vec3 sun_v = ubo.sun_and_cs.xyz;
	float ndl = dot(view_n, sun_v);
	float ndl_fade = smoothstep(0.02, 0.22, ndl);
	if (ndl_fade <= 0.001) {
		return 0.0;
	}

	// Scale world ray length cleanly so screen-space march covers 1..20 px from cockpit to 420m
	float px_world = (2.0 * lin_z) / max(abs(ubo.proj[0][0]) * ubo.screen_p.x, 1.0);
	float ray_len = clamp(px_world * 20.0, 0.032, 14.5);

	vec3 p_start = view_pos + view_n * (px_world * 1.35) + sun_v * (px_world * 0.80);
	// Keep ray strictly in front of near plane even when sun is behind camera
	if (sun_v.z > 0.001) {
		float max_z_step = max(0.0, (-p_start.z - max(0.06, -p_start.z * 0.35)) / sun_v.z);
		ray_len = min(ray_len, max_z_step);
	}
	if (ray_len < 0.005) {
		return 0.0;
	}

	vec3 p_end = p_start + sun_v * ray_len;
	vec2 uv_end = project_to_uv(p_end);
	vec2 screen_delta_px = (uv_end - uv) * ubo.screen_p.xy;
	float screen_len_px = length(screen_delta_px);
	float ray_vis = smoothstep(0.85, 2.2, screen_len_px);
	if (ray_vis <= 0.001) {
		return 0.0;
	}
	if (screen_len_px > 20.0) {
		ray_len *= (20.0 / screen_len_px);
		p_end = p_start + sun_v * ray_len;
	}

	// Blue-noise-like dual-prime interleaved gradient hash for zero-banding 8-step contact march
	float jitter = fract(ign_hash(vec2(px)) + ign_hash(vec2(px) * 0.5 + vec2(11.3, 27.7)) * 0.25);
	float min_bias = max(0.0045, px_world * 1.48);
	float max_thick = clamp(ray_len * 0.50, 0.042, 4.4);

	float occ = 0.0;
	for (int s = 0; s < 8; s++) {
		float t = (float(s) + 0.22 + jitter * 0.72) / 8.0;
		vec3 rp = mix(p_start, p_end, t);
		vec2 ruv = project_to_uv(rp);
		if (ruv.x <= 0.002 || ruv.x >= 0.998 || ruv.y <= 0.002 || ruv.y >= 0.998) {
			break;
		}
		float sd = textureLod(src_depth, ruv, 0.0).r;
		if (sd <= 1e-6) {
			continue;
		}
		float sample_lin_z = linearize_depth(ruv, sd);
		float ray_lin_z = -rp.z;
		float diff = ray_lin_z - sample_lin_z;
		if (diff > min_bias && diff < max_thick) {
			float near_ok = smoothstep(min_bias, min_bias * 2.25, diff);
			float thick_ok = 1.0 - smoothstep(max_thick * 0.56, max_thick, diff);
			// Smooth distance penumbra attenuation: close hull struts & greebles cast crisp shadows, distant contacts feather softly
			float penumbra = 1.0 - smoothstep(0.22, 1.0, t) * 0.42;
			occ = max(occ, near_ok * thick_ok * penumbra);
			if (occ > 0.96) {
				break;
			}
		}
	}

	return occ * dist_fade * ndl_fade * ray_vis;
}

void main() {
	ivec2 sz = imageSize(dst_color);
	ivec2 px = ivec2(gl_GlobalInvocationID.xy);
	if (px.x >= sz.x || px.y >= sz.y) {
		return;
	}

	vec2 inv_sz = vec2(1.0) / max(vec2(sz), vec2(1.0));
	vec2 uv = (vec2(px) + vec2(0.5)) * inv_sz;
	vec2 rel = uv - vec2(0.5);
	float r = length(rel);
	vec2 radial_dir = (r > 0.0001) ? (rel / r) : vec2(0.0);

	vec4 center_rgba = textureLod(src_color, uv, 0.0);
	vec3 col = max(center_rgba.rgb, vec3(0.0));
	float raw_d = texelFetch(src_depth, px, 0).r;
	bool is_sky = (raw_d <= 1e-6);
	vec3 view_pos = is_sky ? vec3(0.0, 0.0, -99999.0) : reconstruct_view_pos(uv, raw_d);
	float lin_z = -view_pos.z;

	float is_stereo = ubo.screen_p.z;
	float is_cockpit = ubo.motion_p.w;

	// 1. Subtle 5-tap radial / rotational flight motion blur (r < 0.22 center 100% razor-sharp!)
	if (is_stereo < 0.5 && r > 0.22) {
		float edge_m = smoothstep(0.22, 0.58, r);
		float boost_b = clamp(ubo.motion_p.x, 0.0, 1.0);
		vec2 ang_v = clamp(ubo.motion_p.yz, vec2(-2.5), vec2(2.5));
		float cockpit_damp = (is_cockpit > 0.5) ? 0.72 : 1.0;
		float geo_protect = (is_cockpit > 0.5 && !is_sky) ? smoothstep(1.8, 4.6, lin_z) : 1.0;

		vec2 v_rad = radial_dir * (boost_b * 0.0165);
		vec2 v_rot = vec2(-ang_v.x, ang_v.y) * 0.0062;
		vec2 vel = (v_rad + v_rot) * (edge_m * cockpit_damp * geo_protect);
		float vlen = length(vel);
		if (vlen > 0.00035) {
			if (vlen > 0.022) {
				vel *= (0.022 / vlen);
			}
			const float offsets[4] = float[4](-1.0, -0.5, 0.5, 1.0);
			const float weights[4] = float[4](0.12, 0.22, 0.22, 0.12);
			vec3 acc = col * 0.32;
			float wsum = 0.32;
			for (int i = 0; i < 4; i++) {
				vec2 suv = clamp(uv + vel * offsets[i], vec2(0.001), vec2(0.999));
				float tap_w = weights[i];
				// Prevent distant sky/background from smearing onto close cockpit frame struts
				if (is_cockpit > 0.5) {
					float sd = textureLod(src_depth, suv, 0.0).r;
					float slz = (sd <= 1e-6) ? 99999.0 : linearize_depth(suv, sd);
					if (slz < 2.2) {
						tap_w *= 0.15;
					}
				}
				acc += max(textureLod(src_color, suv, 0.0).rgb, vec3(0.0)) * tap_w;
				wsum += tap_w;
			}
			col = acc / max(wsum, 0.0001);
		}
	}

	// 2. Subtle optical extreme-corner chromatic micro-fringe (0.0012 at corners ONLY, zero at center)
	float ca_str = ubo.fx_p.z;
	if (is_stereo < 0.5 && ca_str > 0.00001 && r > 0.36) {
		float corner_m = smoothstep(0.36, 0.68, r);
		vec2 ca_off = radial_dir * (ca_str * corner_m);
		float r_tap = max(textureLod(src_color, clamp(uv + ca_off, vec2(0.001), vec2(0.999)), 0.0).r, 0.0);
		float b_tap = max(textureLod(src_color, clamp(uv - ca_off, vec2(0.001), vec2(0.999)), 0.0).b, 0.0);
		col.r = mix(col.r, r_tap, corner_m * 0.85);
		col.b = mix(col.b, b_tap, corner_m * 0.85);
	}

	// 3. Screen-Space Contact Shadows / Micro-Occlusion (near/mid geometry < 420m only)
	float cs_str = ubo.sun_and_cs.w;
	if (cs_str > 0.001 && !is_sky && lin_z > 0.08 && lin_z < 420.0) {
		float max_ch = max(col.r, max(col.g, col.b));
		float em_protect = 1.0 - smoothstep(1.20, 2.25, max_ch);
		if (em_protect > 0.01) {
			float occ = compute_contact_shadow(px, sz, uv, inv_sz, raw_d, view_pos, lin_z);
			float sh_mul = 1.0 - occ * cs_str * em_protect;
			col *= sh_mul;
		}
	}

	// 4. Additive Dual-Tint ILM Panavision Anamorphic Horizontal Lens Streaks (HDR pre-tonemap)
	float ana_str = ubo.fx_p.x;
	vec3 streak_hdr = vec3(0.0);
	if (ana_str > 0.001 || ubo.screen_p.w > 0.001) {
		streak_hdr = max(textureLod(src_streak, uv, 0.0).rgb, vec3(0.0));
	}
	if (ana_str > 0.001) {
		col += streak_hdr * ana_str;
	}

	// 4B. True 35mm Kodak Vision3 Film Halation tightly around ultra-bright HDR peaks (> 2.2)
	float hal_str = ubo.screen_p.w;
	if (hal_str > 0.001) {
		vec2 hal_r1 = inv_sz * 2.2;
		vec2 hal_r2 = inv_sz * 4.8;
		vec3 h0 = max(textureLod(src_color, clamp(uv + vec2( hal_r1.x,  hal_r1.y), vec2(0.001), vec2(0.999)), 0.0).rgb, vec3(0.0));
		vec3 h1 = max(textureLod(src_color, clamp(uv + vec2(-hal_r1.x,  hal_r1.y), vec2(0.001), vec2(0.999)), 0.0).rgb, vec3(0.0));
		vec3 h2 = max(textureLod(src_color, clamp(uv + vec2( hal_r2.x, -hal_r2.y), vec2(0.001), vec2(0.999)), 0.0).rgb, vec3(0.0));
		vec3 h3 = max(textureLod(src_color, clamp(uv + vec2(-hal_r2.x, -hal_r2.y), vec2(0.001), vec2(0.999)), 0.0).rgb, vec3(0.0));
		float p0 = max(0.0, max(h0.r, max(h0.g, h0.b)) - 2.2);
		float p1 = max(0.0, max(h1.r, max(h1.g, h1.b)) - 2.2);
		float p2 = max(0.0, max(h2.r, max(h2.g, h2.b)) - 2.2);
		float p3 = max(0.0, max(h3.r, max(h3.g, h3.b)) - 2.2);
		float local_peak = (p0 + p1) * 0.34 + (p2 + p3) * 0.16;
		float streak_peak = max(0.0, max(streak_hdr.r, max(streak_hdr.g, streak_hdr.b)) - 0.55);
		float hal_raw = local_peak * 0.72 + streak_peak * 0.28;
		if (hal_raw > 0.001) {
			float hal_e = hal_raw / (1.0 + hal_raw * 0.45);
			float self_peak = max(col.r, max(col.g, col.b));
			float ring_bias = 1.0 - smoothstep(3.5, 9.0, self_peak) * 0.45;
			col += vec3(1.0, 0.24, 0.08) * (hal_e * hal_str * ring_bias);
		}
	}

	// 5. Ultra-fine shadow-weighted animated monochrome film grain (perceptual ~0.0095, zero space snow)
	float grain_amp = ubo.fx_p.y;
	if (grain_amp > 0.0001) {
		float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
		float shadow_w = smoothstep(0.002, 0.028, luma) * (1.0 - smoothstep(0.22, 1.35, luma));
		if (shadow_w > 0.001) {
			float g = film_grain_tri(vec2(px), ubo.fx_p.w);
			col *= max(0.0, 1.0 + g * grain_amp * 2.2 * shadow_w);
		}
	}

	imageStore(dst_color, px, vec4(max(col, vec3(0.0)), center_rgba.a));
}
"""

# Quality & tunable post-FX parameters
var anamorphic_threshold: float = 1.85
var anamorphic_strength: float = 0.28
var anamorphic_span: float = 1.0
var anamorphic_coat_strength: float = 0.24
var halation_strength: float = 0.14
var contact_shadow_strength: float = 0.42
var grain_strength: float = 0.0095
var chromatic_fringe_strength: float = 0.0012
var vr_mode: bool = false
var quality_preset: String = "ultra"

# Thread-safe frame parameters updated from main thread via update_frame_params()
var _param_mutex: Mutex = Mutex.new()
var _sun_world_dir: Vector3 = Vector3(-0.42, 0.58, -0.69).normalized()
var _has_sun_world_dir: bool = false
var _sun_view_dir: Vector3 = Vector3(-0.42, 0.58, -0.69).normalized()
var _boost_blur: float = 0.0
var _ang_vel_xy: Vector2 = Vector2.ZERO
var _is_cockpit: float = 0.0
var _time_s: float = 0.0

# RenderingDevice handles (owned by this instance, freed on NOTIFICATION_PREDELETE)
var _rd: RenderingDevice = null
var _rd_initialized: bool = false
var _rd_failed: bool = false
var _shader_extract: RID = RID()
var _pipeline_extract: RID = RID()
var _shader_streak: RID = RID()
var _pipeline_streak: RID = RID()
var _shader_composite: RID = RID()
var _pipeline_composite: RID = RID()
var _sampler_linear: RID = RID()
var _sampler_nearest: RID = RID()
var _ubo_rids: Array[RID] = []

# Diagnostics for live verification
var last_compile_ok: bool = false
var last_error_msg: String = ""
var rendered_frames: int = 0

func _init() -> void:
	effect_callback_type = CompositorEffect.EFFECT_CALLBACK_TYPE_POST_TRANSPARENT
	enabled = true
	access_resolved_color = true
	access_resolved_depth = true
	needs_motion_vectors = false
	needs_normal_roughness = false

func _notification(what: int) -> void:
	if what == NOTIFICATION_PREDELETE:
		# Inline cleanup directly: RefCounted self methods cannot be called during PREDELETE
		if _rd != null:
			for ubo in _ubo_rids:
				if ubo.is_valid():
					_rd.free_rid(ubo)
			_ubo_rids.clear()
			if _sampler_linear.is_valid():
				_rd.free_rid(_sampler_linear)
				_sampler_linear = RID()
			if _sampler_nearest.is_valid():
				_rd.free_rid(_sampler_nearest)
				_sampler_nearest = RID()
			if _pipeline_extract.is_valid():
				_rd.free_rid(_pipeline_extract)
				_pipeline_extract = RID()
			if _pipeline_streak.is_valid():
				_rd.free_rid(_pipeline_streak)
				_pipeline_streak = RID()
			if _pipeline_composite.is_valid():
				_rd.free_rid(_pipeline_composite)
				_pipeline_composite = RID()
			if _shader_extract.is_valid():
				_rd.free_rid(_shader_extract)
				_shader_extract = RID()
			if _shader_streak.is_valid():
				_rd.free_rid(_shader_streak)
				_shader_streak = RID()
			if _shader_composite.is_valid():
				_rd.free_rid(_shader_composite)
				_shader_composite = RID()
			_rd = null

static func _is_environment_blocked(is_mobile: bool) -> bool:
	if is_mobile:
		return true
	if DisplayServer.get_name() == "headless":
		return true
	if OS.has_feature("android") or OS.has_feature("ios") or OS.has_feature("mobile"):
		return true
	if RenderingServer.get_current_rendering_method() != "forward_plus":
		return true
	if RenderingServer.get_rendering_device() == null:
		return true
	var loop: MainLoop = Engine.get_main_loop()
	if loop is SceneTree:
		var tree: SceneTree = loop as SceneTree
		if tree.root != null:
			var sq: Node = tree.root.get_node_or_null("SquadronState")
			if sq != null and sq.has_method("is_mobile_mode") and bool(sq.call("is_mobile_mode")):
				return true
	return false

# Smoothing, picture size and detail of one viewport: the window, both halves of the split screen, the photo camera.
# MSAA stays off in every mode, because everything an effect paints before the transparent pass is lost under it.
static func apply_viewport_quality(vp: Viewport, quality: String, is_space: bool = false) -> void:
	var q: String = quality.strip_edges().to_lower()
	if not RENDER_SCALE.has(q):
		q = "ultra"
	vp.msaa_3d = Viewport.MSAA_DISABLED
	vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_DISABLED
	if is_space and q == "ultra":
		# FSR 2 takes about a quarter of the frame on space maps, TAA a fraction of that.
		vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
		vp.scaling_3d_scale = 1.0
		vp.use_taa = true
	else:
		# Live Godot 4.8 winner: FSR 2.2 Native AA (1.0x) beat TAA+MSAA2X on sharpness, ghosting & GPU time
		vp.use_taa = false
		vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR2
		vp.scaling_3d_scale = float(RENDER_SCALE[q])
		vp.fsr_sharpness = 0.25
	vp.mesh_lod_threshold = float(MESH_LOD_PIXELS[q])
	vp.anisotropic_filtering_level = int(ANISOTROPY[q])

static func apply_to_world_env(
	world_env: WorldEnvironment,
	vp: Viewport,
	quality: String = "ultra",
	is_vr: bool = false,
	is_mobile: bool = false,
	is_space: bool = false
) -> BF2CompositorFX:
	if world_env == null or not is_instance_valid(world_env):
		return null

	if _is_environment_blocked(is_mobile):
		world_env.compositor = null
		return null

	var q: String = quality.strip_edges().to_lower()
	if q != "ultra" and q != "high" and q != "balanced":
		q = "ultra"

	# Configure Desktop Viewport AA cleanly (never override OpenXR stereoscopic AA modes)
	if vp != null and is_instance_valid(vp):
		if is_vr:
			vp.use_taa = false
			vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
			vp.scaling_3d_scale = 1.0
		else:
			apply_viewport_quality(vp, q, is_space)

	var fx: BF2CompositorFX = new()
	fx.quality_preset = q
	fx.vr_mode = is_vr
	fx._apply_quality_profile(q, is_vr)

	var comp: Compositor = world_env.compositor
	if comp == null:
		comp = Compositor.new()
	var kept_effects: Array[CompositorEffect] = []
	var self_scr: Variant = fx.get_script()
	for existing in comp.compositor_effects:
		if existing != null and existing.get_script() != self_scr:
			kept_effects.append(existing)
	kept_effects.append(fx)
	comp.compositor_effects = kept_effects
	world_env.compositor = comp
	return fx

func _apply_quality_profile(q: String, is_vr: bool) -> void:
	anamorphic_threshold = 1.85
	anamorphic_coat_strength = 0.26
	grain_strength = 0.0095
	chromatic_fringe_strength = 0.0 if is_vr else 0.0012
	match q:
		"ultra":
			anamorphic_strength = 0.26 if is_vr else 0.30
			anamorphic_span = 0.90 if is_vr else 1.05
			halation_strength = 0.10 if is_vr else 0.14
			contact_shadow_strength = 0.36 if is_vr else 0.44
		"high":
			anamorphic_strength = 0.24 if is_vr else 0.27
			anamorphic_span = 0.85 if is_vr else 0.95
			halation_strength = 0.08 if is_vr else 0.12
			contact_shadow_strength = 0.32 if is_vr else 0.38
			grain_strength = 0.009
		"balanced":
			anamorphic_strength = 0.22
			anamorphic_span = 0.80
			halation_strength = 0.05 if is_vr else 0.08
			contact_shadow_strength = 0.0 if is_vr else 0.28
			grain_strength = 0.0065
			chromatic_fringe_strength = 0.0

func update_frame_params(
	sun_world_dir: Vector3,
	cam: Camera3D,
	boost_t: float,
	ang_vel_xy: Vector2,
	is_cockpit: bool
) -> void:
	var has_sun: bool = sun_world_dir.length_squared() > 0.0001
	var sun_w: Vector3 = sun_world_dir.normalized() if has_sun else _sun_world_dir
	var sun_v: Vector3 = sun_w
	if cam != null and is_instance_valid(cam):
		sun_v = (cam.global_transform.basis.transposed() * sun_w).normalized()
	var t_now: float = fmod(float(Time.get_ticks_usec()) * 0.000001, 1000.0)
	var allow_mblur: bool = (quality_preset == "ultra")
	var b_clamped: float = clampf(boost_t, 0.0, 1.0) if allow_mblur else 0.0
	var av_clamped: Vector2 = Vector2(clampf(ang_vel_xy.x, -3.0, 3.0), clampf(ang_vel_xy.y, -3.0, 3.0)) if allow_mblur else Vector2.ZERO
	var ck_f: float = 1.0 if is_cockpit else 0.0

	_param_mutex.lock()
	if has_sun:
		_sun_world_dir = sun_w
		_has_sun_world_dir = true
	_sun_view_dir = sun_v
	_boost_blur = b_clamped
	_ang_vel_xy = av_clamped
	_is_cockpit = ck_f
	_time_s = t_now
	_param_mutex.unlock()

func _compile_compute_shader(rd: RenderingDevice, glsl_code: String, label: String) -> RID:
	var src: RDShaderSource = RDShaderSource.new()
	src.language = RenderingDevice.SHADER_LANGUAGE_GLSL
	src.source_compute = glsl_code
	var spirv: RDShaderSPIRV = rd.shader_compile_spirv_from_source(src)
	var err: String = spirv.compile_error_compute
	if not err.is_empty():
		last_error_msg = "BF2CompositorFX %s compile error: %s" % [label, err]
		push_error(last_error_msg)
		return RID()
	var shader_rid: RID = rd.shader_create_from_spirv(spirv)
	if not shader_rid.is_valid():
		last_error_msg = "BF2CompositorFX %s shader_create_from_spirv failed" % label
		push_error(last_error_msg)
		return RID()
	return shader_rid

func _initialize_rd(rd: RenderingDevice) -> bool:
	if _rd_initialized:
		return not _rd_failed
	_rd_initialized = true
	_rd = rd
	if _rd == null:
		_rd_failed = true
		return false

	_shader_extract = _compile_compute_shader(_rd, GLSL_ANAMORPHIC_EXTRACT, "extract")
	_shader_streak = _compile_compute_shader(_rd, GLSL_ANAMORPHIC_STREAK, "streak")
	_shader_composite = _compile_compute_shader(_rd, GLSL_COMPOSITE, "composite")
	if not (_shader_extract.is_valid() and _shader_streak.is_valid() and _shader_composite.is_valid()):
		_rd_failed = true
		_free_rd_resources()
		return false

	_pipeline_extract = _rd.compute_pipeline_create(_shader_extract)
	_pipeline_streak = _rd.compute_pipeline_create(_shader_streak)
	_pipeline_composite = _rd.compute_pipeline_create(_shader_composite)
	if not (_pipeline_extract.is_valid() and _pipeline_streak.is_valid() and _pipeline_composite.is_valid()):
		last_error_msg = "BF2CompositorFX compute_pipeline_create failed"
		push_error(last_error_msg)
		_rd_failed = true
		_free_rd_resources()
		return false

	var lin_state: RDSamplerState = RDSamplerState.new()
	lin_state.min_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
	lin_state.mag_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
	lin_state.mip_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	lin_state.repeat_u = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	lin_state.repeat_v = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	lin_state.repeat_w = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	_sampler_linear = _rd.sampler_create(lin_state)

	var near_state: RDSamplerState = RDSamplerState.new()
	near_state.min_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near_state.mag_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near_state.mip_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	near_state.repeat_u = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	near_state.repeat_v = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	near_state.repeat_w = RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	_sampler_nearest = _rd.sampler_create(near_state)

	if not (_sampler_linear.is_valid() and _sampler_nearest.is_valid()):
		last_error_msg = "BF2CompositorFX sampler_create failed"
		push_error(last_error_msg)
		_rd_failed = true
		_free_rd_resources()
		return false

	# Pre-allocate 2 per-view UBOs (192 bytes each, std140) for mono & stereo VR
	var init_bytes: PackedByteArray = PackedByteArray()
	init_bytes.resize(192)
	for _i in range(2):
		var ubo: RID = _rd.uniform_buffer_create(192, init_bytes)
		if not ubo.is_valid():
			last_error_msg = "BF2CompositorFX uniform_buffer_create failed"
			push_error(last_error_msg)
			_rd_failed = true
			_free_rd_resources()
			return false
		_ubo_rids.append(ubo)

	last_compile_ok = true
	return true

func _free_rd_resources() -> void:
	if _rd == null:
		return
	for ubo in _ubo_rids:
		if ubo.is_valid():
			_rd.free_rid(ubo)
	_ubo_rids.clear()
	if _sampler_linear.is_valid():
		_rd.free_rid(_sampler_linear)
		_sampler_linear = RID()
	if _sampler_nearest.is_valid():
		_rd.free_rid(_sampler_nearest)
		_sampler_nearest = RID()
	if _pipeline_extract.is_valid():
		_rd.free_rid(_pipeline_extract)
		_pipeline_extract = RID()
	if _pipeline_streak.is_valid():
		_rd.free_rid(_pipeline_streak)
		_pipeline_streak = RID()
	if _pipeline_composite.is_valid():
		_rd.free_rid(_pipeline_composite)
		_pipeline_composite = RID()
	if _shader_extract.is_valid():
		_rd.free_rid(_shader_extract)
		_shader_extract = RID()
	if _shader_streak.is_valid():
		_rd.free_rid(_shader_streak)
		_shader_streak = RID()
	if _shader_composite.is_valid():
		_rd.free_rid(_shader_composite)
		_shader_composite = RID()
	_rd = null

func _ensure_ubo_slot(rd: RenderingDevice, view: int) -> RID:
	while _ubo_rids.size() <= view:
		var z: PackedByteArray = PackedByteArray()
		z.resize(192)
		_ubo_rids.append(rd.uniform_buffer_create(192, z))
	return _ubo_rids[view]

func _ensure_render_buffers(buffers: RenderSceneBuffersRD, size: Vector2i, half_size: Vector2i, view_count: int) -> bool:
	var need_recreate: bool = false
	if not buffers.has_texture(CONTEXT_NAME, TEX_WORK_COL):
		need_recreate = true
	else:
		var fmt: RDTextureFormat = buffers.get_texture_format(CONTEXT_NAME, TEX_WORK_COL)
		if fmt == null or fmt.width != size.x or fmt.height != size.y or fmt.array_layers != view_count:
			need_recreate = true

	if need_recreate:
		buffers.clear_context(CONTEXT_NAME)
		var streak_usage: int = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
		var work_usage: int = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT | RenderingDevice.TEXTURE_USAGE_CAN_COPY_FROM_BIT

		buffers.create_texture(
			CONTEXT_NAME,
			TEX_STREAK_A,
			RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT,
			streak_usage,
			RenderingDevice.TEXTURE_SAMPLES_1,
			half_size,
			view_count,
			1,
			true,
			true
		)
		buffers.create_texture(
			CONTEXT_NAME,
			TEX_STREAK_B,
			RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT,
			streak_usage,
			RenderingDevice.TEXTURE_SAMPLES_1,
			half_size,
			view_count,
			1,
			true,
			true
		)
		buffers.create_texture(
			CONTEXT_NAME,
			TEX_WORK_COL,
			RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT,
			work_usage,
			RenderingDevice.TEXTURE_SAMPLES_1,
			size,
			view_count,
			1,
			true,
			true
		)
	return buffers.has_texture(CONTEXT_NAME, TEX_WORK_COL)

func _pack_ubo_bytes(
	proj: Projection,
	inv_proj: Projection,
	sun_view: Vector3,
	cs_strength: float,
	boost_b: float,
	ang_v: Vector2,
	is_ck: float,
	ana_strength: float,
	grain_amp: float,
	ca_str: float,
	t_sec: float,
	size: Vector2i,
	is_stereo: float,
	hal_str: float
) -> PackedByteArray:
	var f: PackedFloat32Array = PackedFloat32Array()
	f.resize(48)
	# mat4 proj (column-major, 16 floats)
	f[0] = proj.x.x; f[1] = proj.x.y; f[2] = proj.x.z; f[3] = proj.x.w
	f[4] = proj.y.x; f[5] = proj.y.y; f[6] = proj.y.z; f[7] = proj.y.w
	f[8] = proj.z.x; f[9] = proj.z.y; f[10] = proj.z.z; f[11] = proj.z.w
	f[12] = proj.w.x; f[13] = proj.w.y; f[14] = proj.w.z; f[15] = proj.w.w
	# mat4 inv_proj (column-major, 16 floats)
	f[16] = inv_proj.x.x; f[17] = inv_proj.x.y; f[18] = inv_proj.x.z; f[19] = inv_proj.x.w
	f[20] = inv_proj.y.x; f[21] = inv_proj.y.y; f[22] = inv_proj.y.z; f[23] = inv_proj.y.w
	f[24] = inv_proj.z.x; f[25] = inv_proj.z.y; f[26] = inv_proj.z.z; f[27] = inv_proj.z.w
	f[28] = inv_proj.w.x; f[29] = inv_proj.w.y; f[30] = inv_proj.w.z; f[31] = inv_proj.w.w
	# sun_and_cs
	f[32] = sun_view.x; f[33] = sun_view.y; f[34] = sun_view.z; f[35] = cs_strength
	# motion_p
	f[36] = boost_b; f[37] = ang_v.x; f[38] = ang_v.y; f[39] = is_ck
	# fx_p
	f[40] = ana_strength; f[41] = grain_amp; f[42] = ca_str; f[43] = t_sec
	# screen_p (w = halation_strength)
	f[44] = float(size.x); f[45] = float(size.y); f[46] = is_stereo; f[47] = hal_str
	return f.to_byte_array()

func _render_callback(p_effect_callback_type: int, p_render_data: RenderData) -> void:
	if p_effect_callback_type != CompositorEffect.EFFECT_CALLBACK_TYPE_POST_TRANSPARENT:
		return
	if p_render_data == null:
		return
	var rd: RenderingDevice = RenderingServer.get_rendering_device()
	if rd == null:
		return
	if not _initialize_rd(rd):
		return

	var buffers: RenderSceneBuffersRD = p_render_data.get_render_scene_buffers() as RenderSceneBuffersRD
	var scene_data: RenderSceneDataRD = p_render_data.get_render_scene_data() as RenderSceneDataRD
	if buffers == null or scene_data == null:
		return

	var size: Vector2i = buffers.get_internal_size()
	if size.x <= 0 or size.y <= 0:
		return

	var view_count: int = buffers.get_view_count()
	if view_count <= 0:
		return

	var half_size: Vector2i = Vector2i(maxi(1, (size.x + 1) >> 1), maxi(1, (size.y + 1) >> 1))
	if not _ensure_render_buffers(buffers, size, half_size, view_count):
		return

	# Snapshot thread-safe parameters once per frame
	_param_mutex.lock()
	var sun_w: Vector3 = _sun_world_dir
	var has_sun_w: bool = _has_sun_world_dir
	var sun_v_cached: Vector3 = _sun_view_dir
	var boost_b: float = _boost_blur
	var ang_v: Vector2 = _ang_vel_xy
	var is_ck: float = _is_cockpit
	var t_sec: float = _time_s
	_param_mutex.unlock()

	# Lock sun_view_dir to exact render camera transform for zero 1-frame shadow lag
	var sun_view: Vector3 = sun_v_cached
	if has_sun_w:
		var cam_xform: Transform3D = scene_data.get_cam_transform()
		sun_view = (cam_xform.basis.transposed() * sun_w).normalized()
	elif sun_view.length_squared() < 0.0001:
		sun_view = Vector3(-0.42, 0.58, -0.69).normalized()

	var is_stereo: float = 1.0 if (view_count > 1 or vr_mode) else 0.0
	var inv_hx: float = 1.0 / float(half_size.x)
	var inv_hy: float = 1.0 / float(half_size.y)

	var pc_extract: PackedByteArray = PackedFloat32Array([
		inv_hx, inv_hy, anamorphic_threshold, anamorphic_threshold * 0.26
	]).to_byte_array()
	var pc_streak: PackedByteArray = PackedFloat32Array([
		inv_hx, inv_hy, anamorphic_span, anamorphic_coat_strength
	]).to_byte_array()

	var gx_half_8: int = (half_size.x + 7) >> 3
	var gy_half_8: int = (half_size.y + 7) >> 3
	var gx_half_16: int = (half_size.x + 15) >> 4
	var gy_half_4: int = (half_size.y + 3) >> 2
	var gx_full_8: int = (size.x + 7) >> 3
	var gy_full_8: int = (size.y + 7) >> 3

	for view in range(view_count):
		var color_image: RID = buffers.get_color_layer(view)
		var depth_image: RID = buffers.get_depth_layer(view)
		if not color_image.is_valid() or not depth_image.is_valid():
			continue

		# Verify color buffer format matches RGBA16F and supports copy destination
		var col_fmt: RDTextureFormat = rd.texture_get_format(color_image)
		if col_fmt == null or col_fmt.format != RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT:
			continue
		if (col_fmt.usage_bits & RenderingDevice.TEXTURE_USAGE_CAN_COPY_TO_BIT) == 0:
			continue

		var streak_a: RID = buffers.get_texture_slice(CONTEXT_NAME, TEX_STREAK_A, view, 0, 1, 1)
		var streak_b: RID = buffers.get_texture_slice(CONTEXT_NAME, TEX_STREAK_B, view, 0, 1, 1)
		var work_col: RID = buffers.get_texture_slice(CONTEXT_NAME, TEX_WORK_COL, view, 0, 1, 1)
		if not (streak_a.is_valid() and streak_b.is_valid() and work_col.is_valid()):
			continue

		var proj: Projection = scene_data.get_view_projection(view)
		var inv_proj: Projection = proj.inverse()
		var ubo_rid: RID = _ensure_ubo_slot(rd, view)
		var ubo_bytes: PackedByteArray = _pack_ubo_bytes(
			proj,
			inv_proj,
			sun_view,
			contact_shadow_strength,
			boost_b,
			ang_v,
			is_ck,
			anamorphic_strength,
			grain_strength,
			0.0 if is_stereo > 0.5 else chromatic_fringe_strength,
			t_sec,
			size,
			is_stereo,
			halation_strength
		)
		rd.buffer_update(ubo_rid, 0, ubo_bytes.size(), ubo_bytes)

		# Uniform set for Pass 1A: Extract HDR brights to half-res streak_a
		var u_ex_src: RDUniform = RDUniform.new()
		u_ex_src.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u_ex_src.binding = 0
		u_ex_src.add_id(_sampler_linear)
		u_ex_src.add_id(color_image)

		var u_ex_dst: RDUniform = RDUniform.new()
		u_ex_dst.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
		u_ex_dst.binding = 1
		u_ex_dst.add_id(streak_a)

		var set_extract: RID = UniformSetCacheRD.get_cache(_shader_extract, 0, [u_ex_src, u_ex_dst])

		# Uniform set for Pass 1B: Horizontal exponential Panavision sweep streak_a -> streak_b
		var u_st_src: RDUniform = RDUniform.new()
		u_st_src.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u_st_src.binding = 0
		u_st_src.add_id(_sampler_linear)
		u_st_src.add_id(streak_a)

		var u_st_dst: RDUniform = RDUniform.new()
		u_st_dst.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
		u_st_dst.binding = 1
		u_st_dst.add_id(streak_b)

		var set_streak: RID = UniformSetCacheRD.get_cache(_shader_streak, 0, [u_st_src, u_st_dst])

		# Uniform set for Pass 2: Full-res composite -> work_col
		var u_co_col: RDUniform = RDUniform.new()
		u_co_col.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u_co_col.binding = 0
		u_co_col.add_id(_sampler_linear)
		u_co_col.add_id(color_image)

		var u_co_dep: RDUniform = RDUniform.new()
		u_co_dep.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u_co_dep.binding = 1
		u_co_dep.add_id(_sampler_nearest)
		u_co_dep.add_id(depth_image)

		var u_co_str: RDUniform = RDUniform.new()
		u_co_str.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		u_co_str.binding = 2
		u_co_str.add_id(_sampler_linear)
		u_co_str.add_id(streak_b)

		var u_co_dst: RDUniform = RDUniform.new()
		u_co_dst.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
		u_co_dst.binding = 3
		u_co_dst.add_id(work_col)

		var u_co_ubo: RDUniform = RDUniform.new()
		u_co_ubo.uniform_type = RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER
		u_co_ubo.binding = 4
		u_co_ubo.add_id(ubo_rid)

		var set_composite: RID = UniformSetCacheRD.get_cache(
			_shader_composite,
			0,
			[u_co_col, u_co_dep, u_co_str, u_co_dst, u_co_ubo]
		)

		var cl: int = rd.compute_list_begin()
		# Pass 1A
		rd.compute_list_bind_compute_pipeline(cl, _pipeline_extract)
		rd.compute_list_bind_uniform_set(cl, set_extract, 0)
		rd.compute_list_set_push_constant(cl, pc_extract, pc_extract.size())
		rd.compute_list_dispatch(cl, gx_half_8, gy_half_8, 1)
		rd.compute_list_add_barrier(cl)

		# Pass 1B
		rd.compute_list_bind_compute_pipeline(cl, _pipeline_streak)
		rd.compute_list_bind_uniform_set(cl, set_streak, 0)
		rd.compute_list_set_push_constant(cl, pc_streak, pc_streak.size())
		rd.compute_list_dispatch(cl, gx_half_16, gy_half_4, 1)
		rd.compute_list_add_barrier(cl)

		# Pass 2
		rd.compute_list_bind_compute_pipeline(cl, _pipeline_composite)
		rd.compute_list_bind_uniform_set(cl, set_composite, 0)
		rd.compute_list_dispatch(cl, gx_full_8, gy_full_8, 1)
		rd.compute_list_end()

		# Hardware DMA copy back into HDR scene color buffer (zero read/write race!)
		rd.texture_copy(
			work_col,
			color_image,
			Vector3.ZERO,
			Vector3.ZERO,
			Vector3(float(size.x), float(size.y), 1.0),
			0,
			0,
			0,
			0
		)

	rendered_frames += 1
