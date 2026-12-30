extends RefCounted

# Analytical Death Star Meridian Trench Bounce Light & Sky Occlusion Shader (Paket J).
# Upgrades ShipCatalog.get_ds_trench_shader_mat() in-place without touching ship_catalog.gd
# or assets/shaders/starship_*. Strictly 7-bit ASCII, LF endings.

const DS_TRENCH_BOUNCE_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled, specular_schlick_ggx;

uniform sampler2D detail_albedo_tex : source_color, hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float has_detail_tex = 0.0;
uniform float detail_tex_scale = 0.013;
uniform float detail_tex_blend = 0.90;

// Clean 1977 ILM cool-neutral styrene-steel plating
uniform vec3 base_tint : source_color = vec3(0.76, 0.80, 0.85);
uniform float brightness_gain = 1.08;
uniform float base_metallic = 0.32;
uniform float base_roughness = 0.52;

uniform float deck_y = 118.0;
uniform float trench_floor_y = 0.0;
uniform float trench_half_w = 52.0;
uniform float allow_micro_windows = 1.0;
uniform float mobile_mode = 0.0;

// Analytical trench sun direction (towards sun, world space) & bounce light energy
uniform vec3 trench_sun_dir = vec3(-0.62, 0.58, -0.53);
uniform vec3 trench_sun_col : source_color = vec3(1.0, 0.96, 0.90);
uniform float trench_bounce_gain = 0.58;

varying vec3 v_world_pos;
varying vec3 v_world_norm;

float ds_hash2(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float ds_noise2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	float a = ds_hash2(i);
	float b = ds_hash2(i + vec2(1.0, 0.0));
	float c = ds_hash2(i + vec2(0.0, 1.0));
	float d = ds_hash2(i + vec2(1.0, 1.0));
	return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float ds_fbm2(vec2 p) {
	float v = 0.0;
	float a = 0.5;
	for (int i = 0; i < 3; i++) {
		v += a * ds_noise2(p);
		p = p * 2.03 + vec2(11.3, 7.1);
		a *= 0.5;
	}
	return v;
}

float ds_panel_grid(vec2 p, float cam_dist, out float plate_tone, out float edge_glint) {
	float micro_vis = 1.0 - smoothstep(450.0, 1700.0, cam_dist);
	float mid_vis = 1.0 - smoothstep(1800.0, 6200.0, cam_dist);

	vec2 cell0 = floor(p / 280.0);
	vec2 f0 = fract(p / 280.0);
	float h0 = ds_hash2(cell0 + vec2(41.2, 73.8));

	vec2 cell_m = floor(p / 68.0);
	vec2 fm = fract(p / 68.0);
	float hm = ds_hash2(cell_m + vec2(11.9, 27.4));

	vec2 cell1 = floor(p / 14.0);
	vec2 f1 = fract(p / 14.0);
	float h1 = ds_hash2(cell1);

	vec2 cell2 = floor(p / 3.5);
	vec2 f2 = fract(p / 3.5);
	float h2 = ds_hash2(cell2 + vec2(17.3, 9.1));

	plate_tone = (h0 - 0.5) * 0.22 + (hm - 0.5) * 0.16 + (h1 - 0.5) * 0.09 * mid_vis + (h2 - 0.5) * 0.05 * micro_vis;

	float seam0 = min(min(f0.x, 1.0 - f0.x), min(f0.y, 1.0 - f0.y));
	float seamm = min(min(fm.x, 1.0 - fm.x), min(fm.y, 1.0 - fm.y));
	float seam1 = min(min(f1.x, 1.0 - f1.x), min(f1.y, 1.0 - f1.y));
	float seam2 = min(min(f2.x, 1.0 - f2.x), min(f2.y, 1.0 - f2.y));

	// Highlighted machined metal bevel lip immediately beside panel seams
	float lip1 = smoothstep(0.014, 0.032, seam1) * (1.0 - smoothstep(0.032, 0.075, seam1)) * mid_vis;
	float lip2 = smoothstep(0.022, 0.048, seam2) * (1.0 - smoothstep(0.048, 0.110, seam2)) * micro_vis;
	edge_glint = clamp(lip1 * 0.72 + lip2 * 0.55, 0.0, 1.0);

	float groove = (1.0 - smoothstep(0.0, 0.022, seam0)) * 0.72
		+ (1.0 - smoothstep(0.0, 0.024, seamm)) * 0.54
		+ (1.0 - smoothstep(0.0, 0.018, seam1)) * 0.58 * mid_vis
		+ (1.0 - smoothstep(0.0, 0.032, seam2)) * (h2 > 0.32 ? 0.38 : 0.0) * micro_vis;
	return clamp(groove, 0.0, 0.92);
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 wn = mat3(MODEL_MATRIX) * NORMAL;
	v_world_norm = length(wn) > 0.0001 ? normalize(wn) : vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec3 w_pos = v_world_pos;
	vec3 w_norm = normalize(v_world_norm);
	vec3 aw = abs(w_norm);
	vec2 tri_uv = (aw.y >= aw.x && aw.y >= aw.z) ? w_pos.xz : ((aw.x >= aw.z) ? w_pos.zy : w_pos.xy);
	float cam_dist = length(VERTEX);

	float p_tone = 0.0;
	float edge_glint = 0.0;
	float groove = ds_panel_grid(tri_uv, cam_dist, p_tone, edge_glint);
	float weather = (ds_fbm2(tri_uv * 0.012) - 0.5) * 0.09 + (ds_fbm2(tri_uv * 0.06) - 0.5) * 0.05 * (1.0 - smoothstep(900.0, 3500.0, cam_dist));

	// Analytical Trench Sky View-Factor & Opposite-Wall Bounce Light
	float W = max(8.0, trench_half_w);
	float d = max(0.0, deck_y - w_pos.y);
	float x_clamped = clamp(w_pos.x, -W, W);
	float in_trench = (1.0 - smoothstep(W + 4.0, W + 24.0, abs(w_pos.x))) * smoothstep(-2.0, 6.0, d);

	float floor_sky = 0.5 * ((W - x_clamped) / max(0.01, length(vec2(W - x_clamped, d)))
		+ (W + x_clamped) / max(0.01, length(vec2(W + x_clamped, d))));
	float wall_sky = 0.5 * (1.0 - d / max(0.01, length(vec2(d, 2.0 * W))));
	float sky_vf = mix(wall_sky, floor_sky, smoothstep(0.35, 0.78, aw.y));
	float trench_sky_ao = mix(1.0, clamp(0.32 + 0.68 * sky_vf, 0.28, 1.0), in_trench);

	vec3 sun_n = normalize(trench_sun_dir);
	float sun_ax = max(0.08, abs(sun_n.x));
	float ds_depth = clamp(2.0 * W * max(0.05, sun_n.y) / sun_ax, 0.0, max(12.0, deck_y - trench_floor_y));
	float opp_bounce = 0.5 * ((ds_depth - d) / max(0.01, length(vec2(ds_depth - d, 2.0 * W)))
		+ d / max(0.01, length(vec2(d, 2.0 * W))));
	opp_bounce = clamp(opp_bounce, 0.0, 1.0);
	float faces_sun = max(0.0, dot(w_norm, sun_n));
	float shadow_side = 1.0 - smoothstep(0.02, 0.35, faces_sun);
	float faces_opp_wall = clamp(abs(w_norm.x) * 0.85 + max(0.0, w_norm.y) * 0.55 + abs(w_norm.z) * 0.45, 0.0, 1.0);
	float bounce_k = in_trench * opp_bounce * shadow_side * faces_opp_wall * trench_bounce_gain;

	// Analytical contact AO
	float vert_face = 1.0 - aw.y;
	float deck_ao = 1.0 - vert_face * (1.0 - smoothstep(0.0, 4.0, abs(w_pos.y - deck_y))) * 0.24;
	float wall_prox = 1.0 - smoothstep(0.0, 10.0, abs(abs(w_pos.x) - W));
	float trench_corner_ao = 1.0 - (1.0 - smoothstep(0.0, 7.5, abs(w_pos.y - trench_floor_y))) * wall_prox * 0.28;

	// Curved moon-scale limb deepening far out toward the spherical Death Star horizon
	vec2 ds_rel = w_pos.xz - vec2(0.0, -900.0);
	float ds_rad = length(ds_rel);
	float limb_shade = mix(1.0, 0.38, smoothstep(3200.0, 16500.0, ds_rad));
	float top_ground = mix(1.0, 0.86, aw.y * smoothstep(350.0, 2400.0, ds_rad));

	vec3 col = base_tint * brightness_gain;
	if (has_detail_tex > 0.5) {
		vec3 det_near = texture(detail_albedo_tex, tri_uv * detail_tex_scale).rgb;
		vec3 det_far = texture(detail_albedo_tex, tri_uv * (detail_tex_scale * 0.18)).rgb;
		float far_mix = smoothstep(850.0, 3800.0, cam_dist);
		vec3 det_t = mix(det_near, det_far, far_mix);
		float det_l = dot(det_t, vec3(0.299, 0.587, 0.114));
		vec3 det_cool = mix(vec3(det_l), det_t, 0.18) * vec3(0.96, 1.00, 1.04);
		float eff_blend = detail_tex_blend * mix(1.0, 0.68, far_mix);
		col = mix(col, col * clamp(det_cool * 1.44, vec3(0.26), vec3(1.12)), eff_blend);
	}
	col *= (1.0 + p_tone * 1.32 + weather - groove * 0.48) * deck_ao * trench_corner_ao * limb_shade * top_ground;

	// Per-plate roughness variation + crisp machined edge gloss
	float r_var = mix(ds_hash2(floor(tri_uv / 7.0)), ds_hash2(floor(tri_uv / 42.0)), smoothstep(900.0, 3600.0, cam_dist));
	float dist_aa = smoothstep(350.0, 2200.0, cam_dist);
	float r_out = clamp(base_roughness + (r_var - 0.5) * 0.24 + groove * 0.18 - edge_glint * 0.16 * (1.0 - dist_aa) + dist_aa * 0.12, 0.26, 0.86);
	float m_out = clamp(base_metallic + (r_var - 0.5) * 0.14 + edge_glint * 0.18 * (1.0 - dist_aa), 0.14, 0.62);

	// Recessed niche light strips along trench wall alcoves + Imperial control-room viewing slits
	vec3 win_em = vec3(0.0);
	if (allow_micro_windows > 0.5 && aw.y < 0.22 && cam_dist < 3200.0) {
		vec2 w_uv = (aw.x >= aw.z) ? w_pos.zy : w_pos.xy;
		if (w_pos.y > 26.0) {
			vec2 block_cell = floor(w_uv / vec2(26.0, 14.0));
			float bh = ds_hash2(block_cell + vec2(31.7, 13.9));
			if (bh > 0.90) {
				vec2 sub = fract(w_uv / vec2(2.6, 2.4));
				float win_lit = step(0.26, sub.x) * step(sub.x, 0.74) * step(0.42, sub.y) * step(sub.y, 0.58);
				float sub_on = step(0.54, ds_hash2(floor(w_uv / vec2(2.6, 2.4))));
				vec3 win_tint = bh > 0.96 ? vec3(0.62, 0.88, 1.12) : vec3(1.12, 0.98, 0.78);
				float win_dist_fade = 1.0 - smoothstep(1100.0, 2900.0, cam_dist);
				win_em += win_tint * (win_lit * sub_on * 0.45 * win_dist_fade);
			}
		}
		// Subtle cool-white recessed light bands inside trench wall niches
		if (in_trench > 0.05 && cam_dist < 1400.0) {
			float n_fade = (1.0 - smoothstep(550.0, 1400.0, cam_dist)) * in_trench;
			vec2 nc = floor(w_uv / vec2(48.0, 18.0));
			vec2 nf = fract(w_uv / vec2(48.0, 18.0));
			float nh = ds_hash2(nc + vec2(7.3, 53.1));
			if (nh > 0.62) {
				float strip = smoothstep(0.18, 0.24, nf.x) * (1.0 - smoothstep(0.76, 0.82, nf.x))
					* smoothstep(0.44, 0.48, nf.y) * (1.0 - smoothstep(0.52, 0.56, nf.y));
				vec3 niche_col = (nh > 0.88) ? vec3(0.95, 0.76, 0.48) : vec3(0.72, 0.86, 1.00);
				win_em += niche_col * (strip * 0.36 * n_fade);
			}
		}
	}

	// Screen-space bevel normals (guarded for Mobile Vulkan)
	if (mobile_mode < 0.5) {
		float h = -groove * 0.12 + p_tone * 0.35 + edge_glint * 0.06;
		vec3 v_sigma_x = dFdx(VERTEX);
		vec3 v_sigma_y = dFdy(VERTEX);
		vec3 r1 = cross(v_sigma_y, NORMAL);
		vec3 r2 = cross(NORMAL, v_sigma_x);
		float f_det = dot(v_sigma_x, r1);
		float dh_x = clamp(dFdx(h), -0.22, 0.22);
		float dh_y = clamp(dFdy(h), -0.22, 0.22);
		if (abs(f_det) > 0.0000001) {
			vec3 v_grad = sign(f_det) * (dh_x * r1 + dh_y * r2);
			NORMAL = normalize(abs(f_det) * NORMAL - v_grad);
		}
	}

	// Opposite-wall sunlit bounce enters as subtle physical diffuse radiance on shadowed trench faces
	vec3 wall_bounce = col * trench_sun_col * bounce_k * (0.72 + 0.28 * (1.0 - groove));

	ALBEDO = col;
	METALLIC = m_out;
	ROUGHNESS = r_out;
	SPECULAR = 0.62;
	AO = clamp(deck_ao * trench_corner_ao * trench_sky_ao, 0.26, 1.0);
	EMISSION = win_em + wall_bounce;
}
"""

static var _cached_shader: Shader = null


static func upgrade_material(mat: Material, sun_dir: Vector3 = Vector3(-0.62, 0.58, -0.53), sun_col: Color = Color(1.0, 0.96, 0.90)) -> void:
	if not (mat is ShaderMaterial):
		return
	var sm := mat as ShaderMaterial
	if _cached_shader == null:
		_cached_shader = Shader.new()
		_cached_shader.code = DS_TRENCH_BOUNCE_SHADER
	if sm.shader != _cached_shader:
		sm.shader = _cached_shader
	var sdir: Vector3 = sun_dir.normalized() if sun_dir.length_squared() > 0.001 else Vector3(-0.62, 0.58, -0.53).normalized()
	sm.set_shader_parameter("trench_sun_dir", sdir)
	sm.set_shader_parameter("trench_sun_col", sun_col)
	sm.set_shader_parameter("trench_bounce_gain", 0.58)
