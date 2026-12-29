extends Node3D

# Rogue One / Battlefront II 4-Stage Pre-Loaded Hyperspace Cinema & Threaded Scene Loader (v0.22.0).
# Stage 1 (STAGE_LOADING): Crisp deep-space starfield + destination planet globe while 100% of
#          threaded assets, battle scene instancing, collision baking, bot spawning, capital prep,
#          and main-viewport Vulkan GPU shader warmup complete BEFORE entering hyperspace!
# Stage 2 (STAGE_TUNNEL): Extended silky-smooth lightspeed punch-in + swirling cobalt-white vortex
#          tunnel (2.85s) inside an isolated own_world_3d SubViewport with ZERO background loading.
# Stage 3 (STAGE_FLASH_EXIT): Crisp bright radial starlines burst while pre-warmed battle refreshes.
# Stage 4 (STAGE_HANDOFF_DISSOLVE): Instant current_scene handoff + smooth alpha dissolve straight
#          into live combat with ZERO hitch, ZERO freeze, and ZERO shader-compile stutter.
# Strictly 7-bit ASCII.

const STAGE_LOADING: int = 0
const STAGE_TUNNEL: int = 1
const STAGE_FLASH_EXIT: int = 2
const STAGE_HANDOFF_DISSOLVE: int = 3

const MIN_CINEMATIC_TIME: float = 1.35
const LOAD_SETTLE_TIME: float = 0.22
const TUNNEL_DURATION: float = 2.85
const TUNNEL_UNFREEZE_LEAD: float = 0.18
const FLASH_HANDOFF_DURATION: float = 0.22
const HANDOFF_DISSOLVE_DURATION: float = 0.30
const EXIT_BURST_DURATION: float = 0.52
const PRESTAGE_GPU_WARMUP_FRAMES: int = 6
const PRESTAGE_GPU_WARMUP_MAX_FRAMES: int = 18
const VORTEX_PITCH_DEG: float = 0.0
const PRELOAD_MAX_CONCURRENT: int = 1
const PRELOAD_HARVEST_BUDGET_USEC: int = 2000
const PRELOAD_ASSET_TIMEOUT_SEC: float = 0.95
const FLASH_HANDOFF_COLOR := Color(0.92, 0.97, 1.0)

const TUNNEL_SFX_PATH: String = "res://assets/fotg/sfx/hyperspace_tunnel.mp3"
const EXIT_SFX_PATH: String = "res://assets/fotg/sfx/hyperspace_exit.mp3"

const LOADING_SPACE_SKY_SHADER := """
shader_type sky;

uniform vec3 nebula_a : source_color = vec3(0.04, 0.10, 0.22);
uniform vec3 nebula_b : source_color = vec3(0.12, 0.06, 0.20);
uniform float nebula_strength = 0.36;

uniform sampler2D planet_tex : source_color, filter_linear_mipmap, repeat_disable;
uniform float planet_enabled = 0.0;
uniform vec3 planet_dir = vec3(0.24, -0.08, -0.96);
uniform float planet_ang_rad = 0.34;
uniform float planet_disc_r = 0.82;
uniform float planet_gain = 1.12;
uniform float planet_limb_gain = 0.68;
uniform vec3 planet_atmo_col : source_color = vec3(0.28, 0.78, 1.0);
uniform vec3 planet_sun_dir = vec3(-0.62, 0.34, 0.70);
uniform float planet_shield_strength = 0.0;

float hash31(vec3 p) {
	p = fract(p * 0.1031);
	p += dot(p, p.yzx + 33.33);
	return fract((p.x + p.y) * p.z);
}

float n3(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash31(i + vec3(0.0, 0.0, 0.0)), hash31(i + vec3(1.0, 0.0, 0.0)), f.x),
	               mix(hash31(i + vec3(0.0, 1.0, 0.0)), hash31(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
	           mix(mix(hash31(i + vec3(0.0, 0.0, 1.0)), hash31(i + vec3(1.0, 0.0, 1.0)), f.x),
	               mix(hash31(i + vec3(0.0, 1.0, 1.0)), hash31(i + vec3(1.0, 1.0, 1.0)), f.x), f.y), f.z);
}

vec3 star_layer(vec3 d, float scale, float thresh, float radius, float gain) {
	vec3 g = d * scale;
	vec3 cell = floor(g);
	vec3 f = fract(g) - 0.5;
	float h = hash31(cell);
	if (h < thresh) {
		return vec3(0.0);
	}
	vec3 jit = vec3(hash31(cell + 1.3), hash31(cell + 5.7), hash31(cell + 9.1)) - 0.5;
	vec3 delta = f - jit * 0.52;
	float dist = length(delta);
	float r_safe = max(radius, 0.012);
	float core = exp(-(dist * dist) / (r_safe * r_safe * 0.14));
	float airy = 0.20 * exp(-dist / (r_safe * 0.58)) * (1.0 - smoothstep(r_safe * 1.4, r_safe * 2.6, dist));

	// Rare 4-point optical diffraction spikes on the brightest 8% stars
	float bright_frac = (h - thresh) / max(0.0001, 1.0 - thresh);
	float spike = 0.0;
	if (bright_frac > 0.92) {
		vec3 ref_u = abs(d.y) > 0.94 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
		vec3 st_r = normalize(cross(ref_u, d));
		vec3 st_u = normalize(cross(d, st_r));
		float adx = abs(dot(delta, st_r));
		float ady = abs(dot(delta, st_u));
		float rad_z = abs(dot(delta, d));
		float sp_z = 1.0 - smoothstep(r_safe * 0.6, r_safe * 1.8, rad_z);
		float sp_m = smoothstep(0.92, 0.985, bright_frac) * sp_z * (1.0 - smoothstep(0.28, 0.48, max(adx, ady)));
		spike = (exp(-adx * 28.0) * exp(-ady * 4.5) + exp(-ady * 28.0) * exp(-adx * 4.5)) * sp_m * 0.58;
	}

	float tk = hash31(cell + 23.1);
	vec3 c_ob = vec3(0.74, 0.86, 1.0);
	vec3 c_af = vec3(0.98, 0.98, 1.0);
	vec3 c_g = vec3(1.0, 0.94, 0.80);
	vec3 c_km = vec3(1.0, 0.76, 0.56);
	vec3 st_col = mix(c_ob, c_af, smoothstep(0.05, 0.30, tk));
	st_col = mix(st_col, c_g, smoothstep(0.45, 0.72, tk));
	st_col = mix(st_col, c_km, smoothstep(0.78, 0.96, tk));
	float mag = (0.68 + hash31(cell + 17.3) * 1.38) * gain;
	return st_col * (core + airy + spike) * mag;
}

vec4 sample_planet_globe(vec3 d) {
	vec3 p_dir = normalize(planet_dir);
	float ang = acos(clamp(dot(d, p_dir), -1.0, 1.0));
	float r = ang / max(0.05, planet_ang_rad);
	if (r >= 1.12) {
		return vec4(0.0);
	}
	vec3 ref_u = abs(p_dir.y) > 0.94 ? vec3(0.0, 0.0, -1.0) : vec3(0.0, 1.0, 0.0);
	vec3 pr = normalize(cross(p_dir, ref_u));
	vec3 pu = normalize(cross(pr, p_dir));
	vec3 perp = d - p_dir * dot(d, p_dir);
	float plen = length(perp);
	vec3 perp_n = plen > 0.0001 ? perp / plen : pr;
	float u_x = dot(perp_n, pr) * r;
	float u_y = dot(perp_n, pu) * r;
	vec2 p_uv = vec2(0.5, 0.5) + vec2(u_x, -u_y) * 0.485;
	vec3 tcol = texture(planet_tex, clamp(p_uv, vec2(0.002), vec2(0.998))).rgb;
	float luma = dot(tcol, vec3(0.299, 0.587, 0.114));

	float solid_mask = 1.0 - smoothstep(planet_disc_r - 0.025, planet_disc_r + 0.025, r);
	float halo_mask = smoothstep(0.014, 0.088, luma) * (1.0 - smoothstep(0.90, 1.02, r));
	float disc_safe = max(0.08, planet_disc_r);
	float rn = clamp(r / disc_safe, 0.0, 1.0);
	float z_c = sqrt(max(0.0001, 1.0 - rn * rn));
	vec3 sph_n = normalize(pr * (u_x / disc_safe) + pu * (u_y / disc_safe) - p_dir * z_c);
	vec3 ld_n = normalize(planet_sun_dir);
	float ndl = dot(sph_n, ld_n);

	vec3 col = tcol * planet_gain;
	float limb_in = pow(max(0.0, 1.0 - z_c), 5.0) * solid_mask;
	float limb_out = (1.0 - solid_mask) * exp(-pow(max(r - planet_disc_r, 0.0) / 0.042, 2.0)) * (1.0 - smoothstep(planet_disc_r, planet_disc_r + 0.11, r));
	float atmo_lit = 0.08 + 0.84 * smoothstep(-0.16, 0.65, ndl);
	col += planet_atmo_col * (limb_in * 0.36 + limb_out * 0.92) * atmo_lit * planet_limb_gain;
	if (planet_shield_strength > 0.01 && r < planet_disc_r * 1.03) {
		float sh_fres = pow(1.0 - max(0.04, z_c), 2.2) * solid_mask;
		float sh_limb = exp(-pow((r - planet_disc_r * 0.995) / 0.028, 2.0));
		col += vec3(0.26, 0.90, 0.98) * (sh_fres * 0.24 + sh_limb * 0.36) * planet_shield_strength * 0.62;
	}
	float exo_cov = limb_out * clamp(planet_limb_gain, 0.0, 1.2) * 0.55;
	float cov = clamp(max(max(solid_mask, halo_mask), exo_cov), 0.0, 1.0) * (1.0 - smoothstep(0.98, 1.12, r));
	return vec4(col, cov);
}

void sky() {
	vec3 d = normalize(EYEDIR);
	float band = pow(clamp(1.0 - abs(d.y * 0.72 + d.x * 0.45), 0.0, 1.0), 2.3);
	float n_a = n3(d * 2.8 + vec3(1.2, -0.7, 0.4));
	float n_b = n3(d * 6.2 + vec3(-2.1, 1.4, 2.8));
	float dust = smoothstep(0.34, 0.80, n3(d * 10.5 - 2.4));
	float neb_m = smoothstep(0.30, 0.82, n_a * 0.58 + n_b * 0.42) * max(nebula_strength, 0.26);
	vec3 col = vec3(0.0035, 0.0060, 0.0145);
	col += mix(nebula_a, nebula_b, n_b) * (0.28 + band * 0.95) * neb_m * (1.0 - dust * 0.42) * 0.58;
	col += vec3(0.020, 0.032, 0.062) * band * smoothstep(0.35, 0.85, n_a) * 0.42;
	// Rich multi-layer Star Wars deep-space starfield (matching cinema_fx.gd pixel-crisp radii)
	col += star_layer(d, 136.0, 0.930, 0.155, 2.75);
	col += star_layer(d, 245.0, 0.946, 0.175, 1.75);
	col += star_layer(d, 62.0, 0.982, 0.105, 4.10);
	if (planet_enabled > 0.5) {
		vec4 pg = sample_planet_globe(d);
		col = mix(col, pg.rgb, pg.a);
	}
	if (AT_CUBEMAP_PASS) {
		float hemi = clamp(dot(d, normalize(planet_dir)) * 0.5 + 0.5, 0.0, 1.0);
		col += vec3(0.08, 0.11, 0.16) + planet_atmo_col * pow(hemi, 1.5) * 0.32;
	}
	COLOR = col;
}
"""

const TUNNEL_OUTER_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.0;
uniform float time_override = -1.0;

varying vec3 v_local_pos;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 41.73);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 r = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		v += a * n2(p);
		p = r * p * 2.03 + vec2(1.7, -2.3);
		a *= 0.50;
	}
	return v;
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	vec3 dir = normalize(v_local_pos);
	if (dir.z > 0.25) {
		discard;
	}
	float r_len = length(dir.xy);
	float ang = atan(dir.y, dir.x);
	float depth_coord = 1.0 / max(0.045, r_len);
	float log_r = log(max(0.02, r_len));
	vec2 ca = vec2(cos(ang), sin(ang));

	// True radial plasma rays (scale ca radially so zero concentric ring contours!)
	float rad_t = 1.0 - clamp(r_len, 0.0, 1.0);
	vec2 p_cloud = ca * (1.8 + rad_t * 3.4) + vec2(t * 0.24, -t * 0.18);
	vec2 p_swirl = vec2(cos(ang + r_len * 1.4), sin(ang + r_len * 1.4)) * (2.6 + log_r * 0.85 - t * 0.55);
	vec2 p_ray1 = ca * 6.5 + vec2(log_r * 0.48 - t * 2.8, log_r * 0.16);
	vec2 p_ray2 = ca * 14.5 + vec2(log_r * 0.62 - t * 4.4, -log_r * 0.22);

	float cloud = fbm(p_cloud + vec2(fbm(p_swirl) * 0.55, 0.0));
	float ray_a = fbm(p_ray1);
	float ray_b = fbm(p_ray2);

	// Soft radial light shafts alternating deep abyssal indigo & luminous cyan-white corridors
	float band_a = smoothstep(0.38, 0.84, ray_a * 0.68 + ray_b * 0.36);
	float band_b = pow(max(0.0001, smoothstep(0.50, 0.90, ray_b * 0.65 + ray_a * 0.40)), 1.9);
	float spoke_var = pow(max(0.0001, sin(ang * 7.0 + cloud * 2.6) * 0.5 + 0.5), 1.8);
	float spoke_var2 = pow(max(0.0001, sin(ang * 13.0 - ray_a * 3.2) * 0.5 + 0.5), 2.4);
	float ray_mask = smoothstep(0.09, 0.44, r_len);

	// Deep churning midnight navy ring right around the bright jagged vanishing throat
	float throat_ring = smoothstep(0.045, 0.16, r_len) * (1.0 - smoothstep(0.18, 0.50, r_len));
	float r_warp = r_len * (0.85 + 0.55 * cloud);
	float rc0 = r_warp / 0.088;
	float core_glow = exp(-rc0 * rc0);
	float core_halo = exp(-pow(max(0.0001, r_warp / 0.19), 1.55)) * (0.30 + ray_a * 0.85);

	vec3 abyss = vec3(0.003, 0.009, 0.046);
	vec3 deep_navy = vec3(0.010, 0.036, 0.180);
	vec3 royal = vec3(0.030, 0.120, 0.480);
	vec3 cobalt = vec3(0.115, 0.375, 0.900);
	vec3 cyan_ice = vec3(0.580, 0.850, 1.000);
	vec3 pure_white = vec3(1.000, 0.990, 1.000);

	vec3 col = mix(abyss, deep_navy, smoothstep(0.22, 0.78, cloud));
	col = mix(col, royal, band_a * ray_mask * (0.32 + 0.68 * spoke_var));
	col += cobalt * band_a * (0.35 * spoke_var + 0.65 * spoke_var2) * ray_mask * 0.95;
	col += cyan_ice * band_b * ray_mask * (0.30 + 1.15 * spoke_var2);
	// Soft deep indigo contrast collar right around the white vortex mouth
	col *= mix(1.0, 0.16 + 0.50 * cloud, throat_ring * 0.86);
	// Blinding stormy white-blue vanishing vortex ahead
	col += royal * core_halo * 1.15;
	col += mix(cyan_ice, pure_white, smoothstep(0.18, 0.90, core_glow)) * core_glow * 2.85;
	col *= mix(1.0, 0.42, smoothstep(0.52, 0.96, r_len));

	ALBEDO = col * intensity;
	ALPHA = clamp(intensity, 0.0, 1.0);
}
"""

const TUNNEL_RIBBON_CYL_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.35;
uniform float time_override = -1.0;

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	// CylinderMesh UV.x wraps 0..1 around circumference; UV.y runs 0 (top/+Y) to 1 (bottom/-Y)
	float a = UV.x * 6.28318530;
	vec2 ca = vec2(cos(a), sin(a));
	float along = UV.y;
	float n_a = n2(ca * 7.5 + vec2(along * 6.0 + t * 2.4, t * 0.25));
	float n_b = n2(ca * 16.0 + vec2(along * 11.5 + t * 3.8, -t * 0.35));
	float streak = smoothstep(0.54, 0.90, n_a * 0.60 + n_b * 0.56);
	float razor = pow(max(0.0001, smoothstep(0.68, 0.96, n_b)), 2.1);

	float end_fade = smoothstep(0.0, 0.18, along) * (1.0 - smoothstep(0.76, 1.0, along));
	float vis = (streak * 0.18 + razor * 0.55) * end_fade;
	vec3 col = mix(vec3(0.08, 0.34, 0.92), vec3(0.72, 0.90, 1.0), razor);
	ALBEDO = col * vis * intensity * 0.75;
	ALPHA = clamp(vis * intensity * 0.38, 0.0, 0.48);
}
"""

const TUNNEL_INNER_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float speed = 1.35;
uniform float time_override = -1.0;

varying vec3 v_local_pos;

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	float t = (time_override >= 0.0 ? time_override : TIME) * speed;
	vec3 dir = normalize(v_local_pos);
	if (dir.z > 0.12) {
		discard;
	}
	float r_len = length(dir.xy);
	float ang = atan(dir.y, dir.x);
	vec2 ca = vec2(cos(ang), sin(ang));
	float depth_c = log(max(0.03, r_len));

	// Fast luminous racing plasma streaks passing close to ship & wingmen
	float n_a = n2(ca * 11.5 + vec2(depth_c * 2.1 - t * 5.8, t * 0.4));
	float n_b = n2(ca * 21.0 + vec2(depth_c * 2.8 - t * 8.4, -t * 0.6));
	float streak = smoothstep(0.64, 0.93, n_a * 0.62 + n_b * 0.56);
	float razor = pow(max(0.0001, smoothstep(0.74, 0.97, n_b)), 2.5);

	float mask_in = smoothstep(0.22, 0.52, r_len);
	float mask_out = 1.0 - smoothstep(0.92, 1.0, r_len);
	float vis = (streak * 0.30 + razor * 0.82) * mask_in * mask_out;

	vec3 col = mix(vec3(0.08, 0.34, 0.92), vec3(0.76, 0.92, 1.0), razor);
	ALBEDO = col * vis * intensity * 0.85;
	ALPHA = clamp(vis * intensity * 0.45, 0.0, 0.60);
}
"""

const VORTEX_CORE_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 1.0;
uniform float time_override = -1.0;

float h21(vec2 p) {
	p = fract(p * vec2(127.1, 311.7));
	p += dot(p, p + 55.12);
	return fract(p.x * p.y);
}

float n2(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x),
	           mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
	float v = 0.0;
	float a = 0.52;
	mat2 rot = mat2(vec2(0.80, 0.60), vec2(-0.60, 0.80));
	for (int i = 0; i < 5; i++) {
		v += a * n2(p);
		p = rot * p * 2.06 + vec2(3.1, -1.9);
		a *= 0.49;
	}
	return v;
}

void fragment() {
	float t = time_override >= 0.0 ? time_override : TIME;
	vec2 p = UV * 2.0 - vec2(1.0);
	float r = length(p);
	if (r > 1.0) {
		discard;
	}
	float a = atan(p.y, p.x);
	float swirl = a + r * 5.2 - t * 2.4;
	vec2 sc = vec2(cos(swirl), sin(swirl));
	float wisp = fbm(sc * (1.8 + r * 5.2) - vec2(t * 0.9, 0.0));
	float tendril = fbm(vec2(cos(a + r * 1.8), sin(a + r * 1.8)) * 6.5 - vec2(r * 4.5 - t * 2.2, 0.0));

	// Stormy jagged electric portal instead of a flat smooth circle
	float r_jagged = r * (0.72 + 0.78 * wisp);
	float rc = r_jagged / 0.14;
	float core = exp(-rc * rc) * (0.55 + 0.85 * tendril);
	float re = (r_jagged - 0.19) / 0.11;
	float eye_ring = exp(-re * re) * smoothstep(0.36, 0.86, wisp);
	float flare = smoothstep(0.48, 0.88, tendril) * (1.0 - smoothstep(0.20, 0.86, r)) * 0.62;
	float outer_fade = 1.0 - smoothstep(0.65, 1.0, r);

	vec3 col = vec3(0.12, 0.44, 0.98) * (eye_ring * 1.25 + flare * 0.95);
	col += vec3(0.72, 0.90, 1.0) * (core * 1.35 + eye_ring * 0.55);
	col += vec3(1.0, 1.0, 1.0) * pow(max(0.0001, core), 1.85) * 1.85;
	ALBEDO = col * outer_fade * intensity;
	ALPHA = clamp((core * 1.0 + eye_ring * 0.55 + flare * 0.40) * outer_fade * intensity, 0.0, 1.0);
}
"""

const STARLINES_BACKDROP_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, fog_disabled;

uniform float alpha_val = 0.0;

void fragment() {
	ALBEDO = vec3(0.002, 0.008, 0.028);
	ALPHA = clamp(alpha_val, 0.0, 1.0);
}
"""

const STARLINES_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, fog_disabled;

uniform float intensity = 0.0;
uniform float flow = 0.0;
uniform float pupil_radius = 0.105;

varying vec3 v_local_pos;

float h11(float p) {
	p = fract(p * 0.1031);
	p *= p + 33.33;
	p *= p + p;
	return fract(p);
}

float h21(vec2 p) {
	p = fract(p * vec2(234.34, 435.345));
	p += dot(p, p + 34.23);
	return fract(p.x * p.y);
}

float ray_layer(float ang_n, float rad, float sectors, float seed, float speed_mul, float width, float density) {
	float s_val = ang_n * sectors;
	float s_id = mod(floor(s_val), sectors);
	float s_frac = abs(fract(s_val) - 0.5);
	float pick = h11(s_id * 1.73 + seed * 19.1);
	if (pick < density) {
		return 0.0;
	}
	float rnd_len = 0.35 + h11(s_id * 3.17 + seed * 7.3) * 0.65;
	float w_var = width * (0.50 + h11(s_id * 5.91 + seed * 11.7) * 0.65);
	float edge = 1.0 - smoothstep(w_var * 0.15, w_var, s_frac);
	if (edge <= 0.001) {
		return 0.0;
	}
	// Seamless radial dash breakup using log(rad) for authentic rushing starlines
	float log_d = log(max(0.015, rad)) * (2.8 + rnd_len * 2.2) - flow * speed_mul + h11(s_id * 9.31 + seed) * 18.0;
	float d_id = floor(log_d);
	float d_f = fract(log_d);
	float dash_on = step(0.30, h21(vec2(s_id + seed * 13.0, d_id)));
	float dash_shape = smoothstep(0.0, 0.06, d_f) * (1.0 - smoothstep(0.48 + rnd_len * 0.34, 0.94, d_f));
	return edge * dash_on * dash_shape * (0.48 + pick * 0.72);
}

void vertex() {
	v_local_pos = VERTEX;
}

void fragment() {
	vec3 dir = normalize(v_local_pos);
	if (dir.z > -0.02) {
		discard;
	}
	float rad = length(dir.xy) / max(0.04, -dir.z);
	float ang_n = fract((atan(dir.y, dir.x) + 3.14159265) / 6.28318530);

	// Ragged dark central vanishing pupil matching Rogue One starlines burst
	float jitter = (h11(floor(ang_n * 180.0)) - 0.5) * 0.075;
	float p_r = pupil_radius + jitter;
	float pupil_fade = smoothstep(p_r * 0.35, p_r * 1.45, rad);
	float outer_boost = 0.62 + 0.54 * smoothstep(0.14, 0.80, rad);

	// Crisp high-density icy-white & cobalt streaks while keeping crisp midnight-black gaps
	float l1 = ray_layer(ang_n, rad, 130.0, 1.0, 2.2, 0.18, 0.42);
	float l2 = ray_layer(ang_n, rad, 210.0, 2.0, 3.3, 0.16, 0.36);
	float l3 = ray_layer(ang_n, rad, 320.0, 3.0, 4.4, 0.18, 0.32);
	float l4 = ray_layer(ang_n, rad, 450.0, 4.0, 5.6, 0.14, 0.48);

	float white_s = clamp(l1 * 1.25 + l2 * 0.98 + l4 * 0.82, 0.0, 1.55);
	float blue_s = clamp(l3 * 1.15 + l2 * 0.58, 0.0, 1.35);
	float total = clamp((white_s + blue_s) * pupil_fade * outer_boost, 0.0, 1.0);

	// Tiny pinpoint star embers emerging right inside the central dark pupil
	float inner_dots = ray_layer(ang_n, rad, 170.0, 5.0, 1.8, 0.13, 0.58) * smoothstep(0.02, p_r * 1.15, rad) * (1.0 - smoothstep(p_r * 0.90, p_r * 1.65, rad));

	vec3 col = vec3(0.32, 0.64, 1.0) * (blue_s * 1.15 + inner_dots * 0.90) + vec3(0.90, 0.96, 1.0) * (white_s * 1.38 + inner_dots * 1.15);
	float outer_haze = smoothstep(0.45, 1.35, rad) * 0.05;
	col += vec3(0.10, 0.28, 0.62) * outer_haze * pupil_fade;

	ALBEDO = col * pupil_fade * outer_boost * intensity;
	ALPHA = clamp((total * 0.95 + inner_dots * 0.75 + outer_haze) * intensity, 0.0, 1.0);
}
"""

var _hs_layer: CanvasLayer = null
var _hs_svc: SubViewportContainer = null
var _hs_subvp: SubViewport = null
var _hs_world_root: Node3D = null
var _camera: Camera3D = null
var _world_env: WorldEnvironment = null
var _space_sky_mat: ShaderMaterial = null
var _vortex_pivot: Node3D = null
var _tunnel_nodes: Array[MeshInstance3D] = []
var _star_backdrop_node: MeshInstance3D = null
var _starlines_node: MeshInstance3D = null
var _tunnel_outer_mat: ShaderMaterial = null
var _tunnel_cyl_mat: ShaderMaterial = null
var _tunnel_inner_mat: ShaderMaterial = null
var _vortex_core_mat: ShaderMaterial = null
var _star_backdrop_mat: ShaderMaterial = null
var _starlines_mat: ShaderMaterial = null
var _vortex_light: OmniLight3D = null
var _hull_key_light: DirectionalLight3D = null
var _hull_rim_light: DirectionalLight3D = null
var _hs_sweep_lights: Array[Dictionary] = []
var _preview_tunnel_t: float = 1.35
var _player_ship: Node3D = null
var _selected_ship_id: String = "xwing"
var _player_ext: float = 12.5
var _wingmen: Array[Dictionary] = []
var _tunnel_audio: AudioStreamPlayer = null

var _ui_layer: CanvasLayer = null
var _status_root: Control = null
var _status_label: Label = null
var _status_bar_fill: ColorRect = null
var _status_bar_width: float = 360.0
var _theater_label: String = "HYPERSPACE"

var _target_scene: String = "res://scenes/starfighter_battle.tscn"
var _load_started: bool = false
var _scene_loaded: bool = false
var _load_done: bool = false
var _load_failed: bool = false
var _packed_target: PackedScene = null
var _load_progress: float = 0.0
var _preload_queue: Array[String] = []
var _preload_inflight: Array[String] = []
var _preload_inflight_t0: Dictionary = {}
var _preload_total: int = 1
var _preload_done: int = 0
var _prewarm_step: int = 0
var _prewarm_done: bool = false
var _swap_hold_frames: int = 0
var _handoff_t: float = 0.0
var _dissolve_t: float = 0.0
var _battle_instance: Node = null
var _prestage_supported: bool = false
var _prestage_state: int = 0 # 0=assets, 1=world_drain, 2=gpu_warmup, 3=ready
var _prestage_gpu_frames: int = 0
var _prestage_smooth_frames: int = 0
var _battle_unfrozen_for_exit: bool = false

var _stage: int = STAGE_LOADING
var _elapsed: float = 0.0
var _load_settle_t: float = 0.0
var _tunnel_t: float = 0.0
var _bursting: bool = false
var _burst_t: float = 0.0
var _exit_sfx_played: bool = false
var _transitioned: bool = false
var _post_load_settle_frames: int = 0

var _preview_mode: bool = false
var _preview_phase: String = ""
var _pending_preview_phase: String = ""
var _rng := RandomNumberGenerator.new()

static func _smootherstep(u: float) -> float:
	var c: float = clampf(u, 0.0, 1.0)
	return c * c * c * (c * (c * 6.0 - 15.0) + 10.0)

func _ready() -> void:
	_rng.randomize()
	FlightAudio.set_hangar_ambience(false)
	FlightAudio.stop_engine()

	_build_isolated_stage_viewport()
	_build_environment()
	_build_player_ship()
	_build_camera()
	_build_tunnel_and_starlines()
	_build_wingmen()
	_build_status_ui()

	if not _pending_preview_phase.is_empty():
		var p := _pending_preview_phase
		_pending_preview_phase = ""
		_apply_preview_state(p)
		return

	if _preview_mode:
		_apply_preview_state(_preview_phase if not _preview_phase.is_empty() else "tunnel")
		return

	# Stage 1: Clean deep-space starfield + destination planet globe while ALL loading & GPU warmup complete!
	_stage = STAGE_LOADING
	_load_settle_t = 0.0
	_tunnel_t = 0.0
	_prestage_state = 0
	_prestage_gpu_frames = 0
	_prestage_smooth_frames = 0
	_battle_unfrozen_for_exit = false
	_set_stage_visuals_loading()
	# Smooth dissolve from pure black hangar exit straight into calm deep-space starfield & planet
	if SquadronState.has_method("begin_scene_fade") and SquadronState.has_method("fade_out_scene_overlay"):
		SquadronState.begin_scene_fade(Color(0.0, 0.0, 0.0), 1.0)
		SquadronState.fade_out_scene_overlay(0.32)
	_begin_threaded_load()

func _exit_tree() -> void:
	if not _transitioned:
		SquadronState.hyperspace_prestaging = false
		if _battle_instance != null and is_instance_valid(_battle_instance):
			_battle_instance.queue_free()
			_battle_instance = null

func _build_isolated_stage_viewport() -> void:
	_hs_layer = CanvasLayer.new()
	_hs_layer.name = "HyperspaceStageLayer"
	_hs_layer.layer = 80
	add_child(_hs_layer)

	_hs_svc = SubViewportContainer.new()
	_hs_svc.name = "HyperspaceViewportContainer"
	_hs_svc.set_anchors_preset(Control.PRESET_FULL_RECT)
	_hs_svc.stretch = true
	_hs_svc.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hs_layer.add_child(_hs_svc)

	_hs_subvp = SubViewport.new()
	_hs_subvp.name = "HyperspaceSubViewport"
	_hs_subvp.own_world_3d = true
	_hs_subvp.transparent_bg = false
	_hs_subvp.handle_input_locally = false
	_hs_subvp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var root_vp := get_viewport()
	if root_vp != null:
		_hs_subvp.msaa_3d = root_vp.msaa_3d if SquadronState.is_mobile_mode() else Viewport.MSAA_2X
		_hs_subvp.scaling_3d_scale = root_vp.scaling_3d_scale if SquadronState.is_mobile_mode() else 1.0
		_hs_subvp.size = Vector2i(maxi(320, int(root_vp.get_visible_rect().size.x)), maxi(180, int(root_vp.get_visible_rect().size.y)))
	_hs_svc.add_child(_hs_subvp)

	_hs_world_root = Node3D.new()
	_hs_world_root.name = "HyperspaceStageRoot"
	_hs_subvp.add_child(_hs_world_root)

func set_preview_state(phase: String) -> void:
	_preview_mode = true
	_preview_phase = phase
	if not is_node_ready():
		_pending_preview_phase = phase
		return
	_apply_preview_state(phase)

func set_preview_tunnel_time(t_sec: float) -> void:
	_preview_tunnel_t = maxf(0.0, t_sec)
	if is_node_ready() and _preview_mode and _preview_phase != "loading" and _preview_phase != "starlines":
		_apply_preview_state("tunnel")

func _set_tunnel_visibility(show_tunnel: bool, show_backdrop: bool, show_starlines: bool) -> void:
	for tn in _tunnel_nodes:
		if tn != null and is_instance_valid(tn):
			tn.visible = show_tunnel
	if _star_backdrop_node != null and is_instance_valid(_star_backdrop_node):
		_star_backdrop_node.visible = show_backdrop
	if _starlines_node != null and is_instance_valid(_starlines_node):
		_starlines_node.visible = show_starlines

func _set_stage_visuals_loading() -> void:
	_set_tunnel_visibility(false, false, false)
	_tunnel_outer_mat.set_shader_parameter("intensity", 0.0)
	_tunnel_cyl_mat.set_shader_parameter("intensity", 0.0)
	_tunnel_inner_mat.set_shader_parameter("intensity", 0.0)
	_vortex_core_mat.set_shader_parameter("intensity", 0.0)
	_star_backdrop_mat.set_shader_parameter("alpha_val", 0.0)
	_starlines_mat.set_shader_parameter("intensity", 0.0)
	if _vortex_light != null:
		_vortex_light.light_energy = 0.0
	for sl in _hs_sweep_lights:
		var ln: OmniLight3D = sl.get("node", null) as OmniLight3D
		if ln != null and is_instance_valid(ln):
			ln.light_energy = 0.0
	if _hull_key_light != null:
		_hull_key_light.light_color = Color(1.0, 0.94, 0.86)
		_hull_key_light.light_energy = 2.35
		_hull_key_light.rotation_degrees = Vector3(-28.0, -24.0, 0.0)
	if _hull_rim_light != null:
		_hull_rim_light.light_color = Color(0.40, 0.70, 1.0)
		_hull_rim_light.light_energy = 0.72
		_hull_rim_light.rotation_degrees = Vector3(14.0, 152.0, 0.0)
	if _camera != null:
		_camera.fov = 64.0

func _update_dynamic_hyperspace_lights(t: float, tunnel_weight: float, exit_boost: float = 0.0) -> void:
	var w: float = clampf(tunnel_weight, 0.0, 1.0)
	var eb: float = clampf(exit_boost, 0.0, 1.0)
	var sc: float = maxf(1.0, _player_ext / 12.5)

	# Layered organic multi-frequency harmonic plasma flux (smooth wave swells, zero harsh strobe)
	var flux_a: float = 0.5 + 0.5 * sin(t * 2.75)
	var flux_b: float = 0.5 + 0.5 * sin(t * 4.55 + 1.38)
	var flux_c: float = 0.5 + 0.5 * cos(t * 6.85 + 0.62)
	var wave_hi: float = flux_a * 0.50 + flux_b * 0.34 + flux_c * 0.16
	var wave_alt: float = (1.0 - flux_a) * 0.48 + flux_b * 0.34 + (1.0 - flux_c) * 0.18

	if _hull_key_light != null:
		var hs_key_col: Color = Color(0.24, 0.60, 1.0).lerp(Color(0.86, 0.96, 1.0), wave_hi)
		hs_key_col = hs_key_col.lerp(FLASH_HANDOFF_COLOR, eb)
		var hs_key_e: float = lerpf(0.48, 1.36, wave_hi) + eb * 0.95
		_hull_key_light.light_color = Color(1.0, 0.94, 0.86).lerp(hs_key_col, w)
		_hull_key_light.light_energy = lerpf(2.35, hs_key_e, w)
		var key_yaw: float = -24.0 + (sin(t * 1.55) * 38.0 + cos(t * 2.55) * 14.0) * w
		var key_pitch: float = -28.0 + sin(t * 1.25 + 0.7) * 16.0 * w
		_hull_key_light.rotation_degrees = Vector3(key_pitch, key_yaw, 0.0)

	if _hull_rim_light != null:
		var hs_rim_col: Color = Color(0.10, 0.38, 1.0).lerp(Color(0.46, 0.90, 1.0), wave_alt)
		hs_rim_col = hs_rim_col.lerp(FLASH_HANDOFF_COLOR, eb * 0.75)
		var hs_rim_e: float = lerpf(0.38, 1.48, wave_alt) + eb * 0.75
		_hull_rim_light.light_color = Color(0.40, 0.70, 1.0).lerp(hs_rim_col, w)
		_hull_rim_light.light_energy = lerpf(0.72, hs_rim_e, w)
		var rim_yaw: float = 152.0 + cos(t * 1.85 + 1.1) * 36.0 * w
		_hull_rim_light.rotation_degrees = Vector3(14.0 + sin(t * 1.35) * 12.0 * w, rim_yaw, 0.0)

	if _vortex_light != null:
		var vor_col: Color = Color(0.32, 0.74, 1.0).lerp(Color(0.92, 0.98, 1.0), wave_hi * 0.78)
		_vortex_light.light_color = vor_col.lerp(FLASH_HANDOFF_COLOR, eb)
		_vortex_light.light_energy = (lerpf(1.20, 3.45, wave_hi) + eb * 1.95) * w
		_vortex_light.position = Vector3(
			sin(t * 1.75) * 6.5 * sc,
			(5.5 + cos(t * 1.35) * 3.8) * sc,
			(-32.0 + sin(t * 2.75) * 10.0) * sc
		)

	# Traveling hyperspace streak OmniLight3D pulses racing front-to-back (-Z -> +Z) past the squadron!
	for sl in _hs_sweep_lights:
		var ln: OmniLight3D = sl.get("node", null) as OmniLight3D
		if ln == null or not is_instance_valid(ln):
			continue
		if w <= 0.001:
			ln.light_energy = 0.0
			continue
		var spd: float = float(sl["speed"])
		var ph: float = float(sl["phase"])
		var u: float = fposmod(t * spd + ph, 1.0)
		var z_pos: float = lerpf(-58.0, 44.0, u) * sc
		var x_pos: float = (float(sl["x"]) + sin(u * TAU + ph * 6.283) * 2.8) * sc
		var y_pos: float = (float(sl["y"]) + cos(u * TAU + ph * 6.283) * 2.0) * sc
		ln.position = Vector3(x_pos, y_pos, z_pos)
		ln.omni_range = float(sl["range"]) * sc
		# Smooth bell envelope so wrap-around at tunnel ends is completely seamless, peaking crisply past the hull
		var env: float = pow(maxf(0.0, sin(u * PI)), 0.70)
		var hot_pass: float = exp(-pow((u - 0.56) / 0.20, 2.0))
		var col_far: Color = sl["col_far"] as Color
		var col_near: Color = sl["col_near"] as Color
		var c_eff: Color = col_far.lerp(col_near, clampf(0.18 + hot_pass * 0.82, 0.0, 1.0))
		ln.light_color = c_eff.lerp(FLASH_HANDOFF_COLOR, eb * 0.65)
		ln.light_energy = float(sl["peak_e"]) * env * (0.68 + 0.62 * hot_pass + eb * 0.55) * w

func _apply_preview_state(phase: String) -> void:
	_preview_mode = true
	_preview_phase = phase
	_load_started = false
	_bursting = false
	if _status_root != null:
		_status_root.visible = false
	if _wingmen.is_empty():
		_spawn_wingmen_now(true)

	if phase == "loading":
		_set_stage_visuals_loading()
		_place_wingmen_at(0.0)
	elif phase == "starlines":
		_set_tunnel_visibility(false, true, true)
		_tunnel_outer_mat.set_shader_parameter("intensity", 0.0)
		_tunnel_cyl_mat.set_shader_parameter("intensity", 0.0)
		_tunnel_inner_mat.set_shader_parameter("intensity", 0.0)
		_vortex_core_mat.set_shader_parameter("intensity", 0.0)
		_star_backdrop_mat.set_shader_parameter("alpha_val", 0.98)
		_starlines_mat.set_shader_parameter("intensity", 1.25)
		_starlines_mat.set_shader_parameter("flow", 1.45)
		_starlines_mat.set_shader_parameter("pupil_radius", 0.115)
		if _vortex_light != null:
			_vortex_light.light_energy = 1.4
			_vortex_light.light_color = Color(0.72, 0.86, 1.0)
		if _hull_key_light != null:
			_hull_key_light.light_color = Color(0.62, 0.80, 1.0)
			_hull_key_light.light_energy = 1.35
		if _camera != null:
			_camera.fov = 66.0
		_place_wingmen_at(1.8)
	else:
		_set_tunnel_visibility(true, false, false)
		var pt: float = _preview_tunnel_t
		_tunnel_outer_mat.set_shader_parameter("intensity", 1.0)
		_tunnel_outer_mat.set_shader_parameter("time_override", pt)
		_tunnel_cyl_mat.set_shader_parameter("intensity", 0.36)
		_tunnel_cyl_mat.set_shader_parameter("time_override", pt)
		_tunnel_inner_mat.set_shader_parameter("intensity", 0.42)
		_tunnel_inner_mat.set_shader_parameter("time_override", pt)
		_vortex_core_mat.set_shader_parameter("intensity", 0.92)
		_vortex_core_mat.set_shader_parameter("time_override", pt)
		_star_backdrop_mat.set_shader_parameter("alpha_val", 0.0)
		_starlines_mat.set_shader_parameter("intensity", 0.0)
		_update_dynamic_hyperspace_lights(pt, 1.0, 0.0)
		if _world_env != null and _world_env.environment != null:
			var amb_p: float = 0.5 + 0.5 * sin(pt * 2.95)
			_world_env.environment.ambient_light_color = Color(0.10, 0.34, 0.92).lerp(Color(0.30, 0.66, 1.0), amb_p * 0.55)
			_world_env.environment.ambient_light_energy = 0.19 + amb_p * 0.15
		if _camera != null:
			_camera.fov = 64.0
		_place_wingmen_at(0.0)
	_position_hero_camera(0.0)

func _build_environment() -> void:
	_world_env = WorldEnvironment.new()
	_world_env.name = "HyperspaceEnv"
	var env := Environment.new()

	var tid: String = str(SquadronState.selected_map_id)
	var prof: Dictionary = CinemaFX.get_theater_profile(tid)
	var sky_sh := Shader.new()
	sky_sh.code = LOADING_SPACE_SKY_SHADER
	_space_sky_mat = ShaderMaterial.new()
	_space_sky_mat.shader = sky_sh
	_space_sky_mat.set_shader_parameter("nebula_a", prof.get("nebula_a", Color(0.04, 0.11, 0.24)))
	_space_sky_mat.set_shader_parameter("nebula_b", prof.get("nebula_b", Color(0.12, 0.07, 0.20)))
	_space_sky_mat.set_shader_parameter("nebula_strength", clampf(float(prof.get("nebula_strength", 0.42)) * 0.75, 0.12, 0.55))
	var ptex_path: String = str(prof.get("tex", "res://assets/planets/coruscant_globe.jpg"))
	var ptex: Texture2D = CinemaFX._load_tex(ptex_path) if not ptex_path.is_empty() else null
	if ptex == null:
		ptex = CinemaFX._load_tex("res://assets/planets/coruscant_globe.jpg")
	if ptex != null:
		_space_sky_mat.set_shader_parameter("planet_tex", ptex)
		_space_sky_mat.set_shader_parameter("planet_enabled", 1.0)
	else:
		_space_sky_mat.set_shader_parameter("planet_enabled", 0.0)
	_space_sky_mat.set_shader_parameter("planet_dir", Vector3(0.24, -0.07, -0.96).normalized())
	_space_sky_mat.set_shader_parameter("planet_ang_rad", 0.34)
	_space_sky_mat.set_shader_parameter("planet_disc_r", float(prof.get("disc_r", 0.82)))
	_space_sky_mat.set_shader_parameter("planet_gain", float(prof.get("planet_gain", 1.12)))
	_space_sky_mat.set_shader_parameter("planet_limb_gain", float(prof.get("planet_limb_gain", 0.68)))
	_space_sky_mat.set_shader_parameter("planet_atmo_col", prof.get("planet_atmo_col", Color(0.28, 0.78, 1.0)))
	_space_sky_mat.set_shader_parameter("planet_sun_dir", Vector3(-0.62, 0.34, 0.70).normalized())
	_space_sky_mat.set_shader_parameter("planet_shield_strength", float(prof.get("planet_shield", 0.0)))

	var sky := Sky.new()
	sky.sky_material = _space_sky_mat
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.22, 0.34, 0.54)
	env.ambient_light_energy = 0.32
	env.tonemap_mode = Environment.TONE_MAPPER_AGX
	env.tonemap_exposure = 0.96
	env.glow_enabled = true
	env.glow_normalized = true
	env.glow_intensity = 0.50
	env.glow_strength = 0.90
	env.glow_bloom = 0.06
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
	env.glow_hdr_threshold = 1.15
	env.glow_hdr_scale = 1.6
	_world_env.environment = env
	_hs_world_root.add_child(_world_env)

	_hull_key_light = DirectionalLight3D.new()
	_hull_key_light.name = "HyperspaceKeyLight"
	_hull_key_light.light_color = Color(1.0, 0.94, 0.86)
	_hull_key_light.light_energy = 2.35
	_hull_key_light.rotation_degrees = Vector3(-28.0, -24.0, 0.0)
	_hs_world_root.add_child(_hull_key_light)

	_hull_rim_light = DirectionalLight3D.new()
	_hull_rim_light.name = "HyperspaceRimLight"
	_hull_rim_light.light_color = Color(0.40, 0.70, 1.0)
	_hull_rim_light.light_energy = 0.72
	_hull_rim_light.rotation_degrees = Vector3(14.0, 152.0, 0.0)
	_hs_world_root.add_child(_hull_rim_light)

	_vortex_light = OmniLight3D.new()
	_vortex_light.name = "VortexBounceLight"
	_vortex_light.light_color = Color(0.55, 0.82, 1.0)
	_vortex_light.light_energy = 0.0
	_vortex_light.omni_range = 120.0
	_vortex_light.light_volumetric_fog_energy = 0.0
	_vortex_light.position = Vector3(0.0, 6.0, -34.0)
	_hs_world_root.add_child(_vortex_light)

	# Traveling hyperspace streak OmniLight3D pulses (3 desktop, 2 mobile) rushing front-to-back past hulls
	_hs_sweep_lights.clear()
	var is_mob_hs: bool = OS.has_feature("android") or OS.has_feature("ios") or SquadronState.is_mobile_mode()
	var sweep_specs: Array[Dictionary] = [
		{
			"name": "HyperspaceSweepLight_0",
			"speed": 1.48,
			"phase": 0.08,
			"x": -8.2,
			"y": 5.8,
			"range": 48.0,
			"peak_e": 18.5,
			"col_near": Color(0.86, 0.97, 1.0),
			"col_far": Color(0.16, 0.76, 1.0),
		},
		{
			"name": "HyperspaceSweepLight_1",
			"speed": 1.18,
			"phase": 0.43,
			"x": 9.0,
			"y": 4.2,
			"range": 50.0,
			"peak_e": 17.5,
			"col_near": Color(0.32, 0.84, 1.0),
			"col_far": Color(0.08, 0.42, 1.0),
		},
	]
	if not is_mob_hs:
		sweep_specs.append({
			"name": "HyperspaceSweepLight_2",
			"speed": 1.88,
			"phase": 0.74,
			"x": 4.8,
			"y": -4.6,
			"range": 46.0,
			"peak_e": 16.5,
			"col_near": Color(0.96, 0.99, 1.0),
			"col_far": Color(0.24, 0.72, 1.0),
		})
	for sp in sweep_specs:
		var sl := OmniLight3D.new()
		sl.name = str(sp["name"])
		sl.light_color = sp["col_far"] as Color
		sl.light_energy = 0.0
		sl.omni_range = float(sp["range"])
		sl.omni_attenuation = 1.62
		sl.shadow_enabled = false
		sl.light_volumetric_fog_energy = 0.0
		sl.position = Vector3(float(sp["x"]), float(sp["y"]), -58.0)
		_hs_world_root.add_child(sl)
		var ent: Dictionary = sp.duplicate()
		ent["node"] = sl
		_hs_sweep_lights.append(ent)

func _build_player_ship() -> void:
	var sid: String = str(SquadronState.selected_ship_id)
	if not ShipCatalog.SHIPS.has(sid):
		sid = "xwing"
	_selected_ship_id = sid
	var spec: Dictionary = ShipCatalog.get_ship(sid)
	_player_ext = maxf(4.8, float(spec.get("extent", 12.5)))
	_player_ship = ShipCatalog.instantiate_glb(
		str(spec.get("glb", "res://assets/fotg/x-wing.glb")),
		_player_ext,
		float(spec.get("rot_y", 180.0)),
		true,
		spec,
		true
	)
	_player_ship.name = "HyperspacePlayerShip"
	_hs_world_root.add_child(_player_ship)
	ShipCatalog.setup_wing_pivots(_player_ship, sid, not ShipCatalog.is_landing_only_wing_ship(sid))

	var eng_fill := OmniLight3D.new()
	var ecol: Color = spec.get("engine", Color(0.32, 0.80, 1.0))
	eng_fill.light_color = ecol.lerp(Color(0.30, 0.68, 1.0), 0.55)
	eng_fill.light_energy = 1.25
	eng_fill.omni_range = _player_ext * 1.4
	eng_fill.light_volumetric_fog_energy = 0.0
	eng_fill.position = Vector3(0.0, 0.0, float(spec.get("eng_z", 0.45)) * _player_ext + _player_ext * 0.25)
	_player_ship.add_child(eng_fill)

func _build_camera() -> void:
	_camera = Camera3D.new()
	_camera.name = "HyperspaceCamera"
	_camera.fov = 64.0
	_camera.near = 0.08
	_camera.far = 1200.0
	_camera.current = true
	_hs_world_root.add_child(_camera)
	_position_hero_camera(0.0)

func _position_hero_camera(_t: float) -> void:
	if _camera == null:
		return
	var prof: Dictionary = ShipCatalog.get_chase_camera_profile(_selected_ship_id)
	var back_d: float = float(prof.get("back", 1.42)) * _player_ext
	var h_off: float = float(prof.get("height", 0.26)) * _player_ext
	var look_up: float = float(prof.get("look_up", 0.08)) * _player_ext
	var cam_pos := Vector3(0.0, h_off, back_d)
	var look_pt := Vector3(0.0, look_up, -_player_ext * 3.2)
	_camera.look_at_from_position(cam_pos, look_pt, Vector3.UP)

func _build_tunnel_and_starlines() -> void:
	var prof: Dictionary = ShipCatalog.get_chase_camera_profile(_selected_ship_id)
	var back_d: float = float(prof.get("back", 1.42)) * _player_ext
	var h_off: float = float(prof.get("height", 0.26)) * _player_ext
	_vortex_pivot = Node3D.new()
	_vortex_pivot.name = "VortexPivot"
	_vortex_pivot.position = Vector3(0.0, h_off, back_d)
	_vortex_pivot.rotation_degrees = Vector3(VORTEX_PITCH_DEG, 0.0, 0.0)
	_hs_world_root.add_child(_vortex_pivot)

	# 1. Enclosing volumetric abyssal indigo & cobalt tunnel dome (unrotated sphere for exact radial rays)
	var outer_sh := Shader.new()
	outer_sh.code = TUNNEL_OUTER_SHADER
	_tunnel_outer_mat = ShaderMaterial.new()
	_tunnel_outer_mat.shader = outer_sh
	_tunnel_outer_mat.set_shader_parameter("intensity", 1.0)
	_tunnel_outer_mat.render_priority = -5

	var dome_mesh := SphereMesh.new()
	dome_mesh.radius = 220.0
	dome_mesh.height = 440.0
	dome_mesh.radial_segments = 64
	dome_mesh.rings = 32

	var outer_dome := MeshInstance3D.new()
	outer_dome.name = "TunnelDomeBackdrop"
	outer_dome.mesh = dome_mesh
	outer_dome.material_override = _tunnel_outer_mat
	outer_dome.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(outer_dome)
	_tunnel_nodes.append(outer_dome)

	# 1b. Outer parallax cylinder tunnel (radius 36m) using seamless cylindrical UV
	var cyl_sh := Shader.new()
	cyl_sh.code = TUNNEL_RIBBON_CYL_SHADER
	var outer_cyl_mat := ShaderMaterial.new()
	outer_cyl_mat.shader = cyl_sh
	outer_cyl_mat.set_shader_parameter("intensity", 0.90)
	outer_cyl_mat.set_shader_parameter("speed", 1.15)
	outer_cyl_mat.render_priority = -4

	var outer_mesh := CylinderMesh.new()
	outer_mesh.top_radius = 36.0
	outer_mesh.bottom_radius = 36.0
	outer_mesh.height = 360.0
	outer_mesh.radial_segments = 48
	outer_mesh.rings = 8
	outer_mesh.cap_top = false
	outer_mesh.cap_bottom = false

	var outer_mi := MeshInstance3D.new()
	outer_mi.name = "TunnelOuterCylinder"
	outer_mi.mesh = outer_mesh
	outer_mi.material_override = outer_cyl_mat
	outer_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	outer_mi.position = Vector3(0.0, 0.0, -140.0)
	outer_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(outer_mi)
	_tunnel_nodes.append(outer_mi)

	# 2. Inner additive rushing plasma vortex dome (unrotated sphere for exact radial streaks)
	var inner_sh := Shader.new()
	inner_sh.code = TUNNEL_INNER_SHADER
	_tunnel_inner_mat = ShaderMaterial.new()
	_tunnel_inner_mat.shader = inner_sh
	_tunnel_inner_mat.set_shader_parameter("intensity", 0.92)
	_tunnel_inner_mat.render_priority = -3

	var inner_mesh := SphereMesh.new()
	inner_mesh.radius = 195.0
	inner_mesh.height = 390.0
	inner_mesh.radial_segments = 48
	inner_mesh.rings = 24

	var inner_mi := MeshInstance3D.new()
	inner_mi.name = "TunnelInnerVortex"
	inner_mi.mesh = inner_mesh
	inner_mi.material_override = _tunnel_inner_mat
	inner_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(inner_mi)
	_tunnel_nodes.append(inner_mi)

	# 2b. Tight inner parallax ribbon cylinder (radius 24m) flanking wingmen
	_tunnel_cyl_mat = outer_cyl_mat
	var inner_cyl_mesh := CylinderMesh.new()
	inner_cyl_mesh.top_radius = 24.0
	inner_cyl_mesh.bottom_radius = 24.0
	inner_cyl_mesh.height = 280.0
	inner_cyl_mesh.radial_segments = 40
	inner_cyl_mesh.rings = 6
	inner_cyl_mesh.cap_top = false
	inner_cyl_mesh.cap_bottom = false

	var inner_cyl_mi := MeshInstance3D.new()
	inner_cyl_mi.name = "TunnelInnerCylinder"
	inner_cyl_mi.mesh = inner_cyl_mesh
	inner_cyl_mi.material_override = outer_cyl_mat
	inner_cyl_mi.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	inner_cyl_mi.position = Vector3(0.0, 0.0, -110.0)
	inner_cyl_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(inner_cyl_mi)
	_tunnel_nodes.append(inner_cyl_mi)

	# 3. Blinding pure-white swirling central vanishing portal disc
	var core_sh := Shader.new()
	core_sh.code = VORTEX_CORE_SHADER
	_vortex_core_mat = ShaderMaterial.new()
	_vortex_core_mat.shader = core_sh
	_vortex_core_mat.set_shader_parameter("intensity", 1.08)
	_vortex_core_mat.render_priority = -2

	var core_quad := QuadMesh.new()
	core_quad.size = Vector2(98.0, 98.0)

	var core_mi := MeshInstance3D.new()
	core_mi.name = "TunnelVortexCore"
	core_mi.mesh = core_quad
	core_mi.material_override = _vortex_core_mat
	core_mi.position = Vector3(0.0, 0.0, -210.0)
	core_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(core_mi)
	_tunnel_nodes.append(core_mi)

	# 4. Dark space backdrop sphere for high-contrast starlines exit burst
	var bg_sh := Shader.new()
	bg_sh.code = STARLINES_BACKDROP_SHADER
	_star_backdrop_mat = ShaderMaterial.new()
	_star_backdrop_mat.shader = bg_sh
	_star_backdrop_mat.set_shader_parameter("alpha_val", 0.0)
	_star_backdrop_mat.render_priority = -1

	var bg_sphere := SphereMesh.new()
	bg_sphere.radius = 205.0
	bg_sphere.height = 410.0
	bg_sphere.radial_segments = 32
	bg_sphere.rings = 16

	var bg_mi := MeshInstance3D.new()
	bg_mi.name = "StarlinesBackdrop"
	bg_mi.mesh = bg_sphere
	bg_mi.material_override = _star_backdrop_mat
	bg_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(bg_mi)
	_star_backdrop_node = bg_mi

	# 5. Radial starlines explosion sphere around vortex axis
	var st_sh := Shader.new()
	st_sh.code = STARLINES_SHADER
	_starlines_mat = ShaderMaterial.new()
	_starlines_mat.shader = st_sh
	_starlines_mat.set_shader_parameter("intensity", 0.0)
	_starlines_mat.set_shader_parameter("flow", 0.0)
	_starlines_mat.render_priority = 0

	var st_sphere := SphereMesh.new()
	st_sphere.radius = 185.0
	st_sphere.height = 370.0
	st_sphere.radial_segments = 48
	st_sphere.rings = 24

	var st_mi := MeshInstance3D.new()
	st_mi.name = "StarlinesBurstDome"
	st_mi.mesh = st_sphere
	st_mi.material_override = _starlines_mat
	st_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_vortex_pivot.add_child(st_mi)
	_starlines_node = st_mi

func _pick_wingmen_ids() -> Array[String]:
	var tid: String = str(SquadronState.selected_map_id)
	var fac: String = str(SquadronState.selected_faction)
	var era: String = str(ShipCatalog.get_theater(tid).get("era", SquadronState.selected_era))
	var excl_unique: Dictionary = {}
	var p1_sid: String = _selected_ship_id if not _selected_ship_id.is_empty() else str(SquadronState.selected_ship_id)
	if ShipCatalog.is_unique_hero_ship(p1_sid):
		excl_unique[p1_sid] = true
	if SquadronState.splitscreen_enabled:
		var p2_sid: String = str(SquadronState.p2_ship_id)
		if ShipCatalog.is_unique_hero_ship(p2_sid):
			excl_unique[p2_sid] = true
	var fallback_regs: Array[String] = []
	if fac == "empire":
		fallback_regs.assign(["vulture", "tridroid", "hyena"] if era == "clone_wars" else ["tie_fighter", "tie_interceptor", "tie_bomber"])
	else:
		fallback_regs.assign(["arc170", "vwing", "btlb_ywing"] if era == "clone_wars" else ["xwing", "awing", "ywing"])
	var pool: Array[String] = []
	if tid == "scarif" and fac != "empire":
		pool = ["xwing", "uwing", "ywing"]
	elif tid == "endor_executor" and fac != "empire":
		pool = ["xwing", "awing", "bwing"]
	elif tid == "coruscant" and fac != "empire":
		pool = ["arc170", "vwing", "btlb_ywing"]
	else:
		var theater: Dictionary = ShipCatalog.get_theater(tid)
		var raw_key: String = "enemy_ships" if fac == "empire" else "ally_ships"
		var raw_pool: Array = theater.get(raw_key, [])
		for r in raw_pool:
			var rid: String = str(r)
			if ShipCatalog.SHIPS.has(rid):
				pool.append(rid)
		if pool.is_empty():
			var all_era: Array[String] = ShipCatalog.get_ships_for_era(era)
			for eid in all_era:
				var ef: String = str(ShipCatalog.get_ship(eid).get("faction", "alliance"))
				if (fac == "empire" and ef == "empire") or (fac != "empire" and ef != "empire"):
					pool.append(eid)
	if pool.is_empty():
		pool.assign(fallback_regs)
	var filtered: Array[String] = []
	var reg_pool: Array[String] = []
	var seen_unique: Dictionary = {}
	for pid in pool:
		if ShipCatalog.is_unique_hero_ship(pid):
			continue
		if not (pid in filtered):
			filtered.append(pid)
			reg_pool.append(pid)
	if reg_pool.is_empty():
		reg_pool.assign(fallback_regs)
	var count: int = 3 if (tid in ["scarif", "endor_executor", "coruscant"] or _preview_mode) else _rng.randi_range(2, 3)
	var ids: Array[String] = []
	var used_unique: Dictionary = {}
	for i in range(filtered.size()):
		if ids.size() >= count:
			break
		var wid_c: String = filtered[i]
		if ShipCatalog.is_unique_hero_ship(wid_c):
			if used_unique.has(wid_c):
				continue
			used_unique[wid_c] = true
		ids.append(wid_c)
	var fill_i: int = 0
	while ids.size() < count and not reg_pool.is_empty():
		ids.append(reg_pool[fill_i % reg_pool.size()])
		fill_i += 1
	return ids

func _build_wingmen() -> void:
	var tid: String = str(SquadronState.selected_map_id)
	var always_spawn: bool = _preview_mode or (tid in ["scarif", "endor_executor", "coruscant"])
	var spawn_them: bool = always_spawn or (_rng.randf() < 0.65)
	_spawn_wingmen_now(spawn_them)

func _spawn_wingmen_now(do_spawn: bool) -> void:
	for wm in _wingmen:
		var old_n: Node3D = wm.get("node", null) as Node3D
		if old_n != null and is_instance_valid(old_n):
			old_n.queue_free()
	_wingmen.clear()
	var saved_ids: Array[String] = []
	if not do_spawn:
		if "hyperspace_wingmen_ids" in SquadronState:
			SquadronState.set("hyperspace_wingmen_ids", saved_ids)
		return

	var ids: Array[String] = _pick_wingmen_ids()
	var scale_f: float = maxf(0.8, _player_ext / 12.5)
	var slots: Array[Vector3] = [
		Vector3(-19.0 * scale_f, 1.4 * scale_f, -26.0 * scale_f),
		Vector3(21.0 * scale_f, 3.0 * scale_f, -34.0 * scale_f),
		Vector3(-10.5 * scale_f, 8.2 * scale_f, -52.0 * scale_f),
	]
	for i in range(mini(ids.size(), slots.size())):
		var wid: String = ids[i]
		var wspec: Dictionary = ShipCatalog.get_ship(wid)
		var wext: float = maxf(4.8, float(wspec.get("extent", 12.0)))
		var wnode: Node3D = ShipCatalog.instantiate_glb(
			str(wspec.get("glb", "res://assets/fotg/x-wing.glb")),
			wext,
			float(wspec.get("rot_y", 180.0)),
			true,
			wspec,
			true
		)
		wnode.name = "HyperspaceWingman_%d" % i
		_hs_world_root.add_child(wnode)
		ShipCatalog.setup_wing_pivots(wnode, wid, not ShipCatalog.is_landing_only_wing_ship(wid))
		wnode.position = slots[i]
		_wingmen.append({
			"node": wnode,
			"base": slots[i],
			"phase": float(i) * 2.1 + 0.4,
		})
		saved_ids.append(wid)

	if "hyperspace_wingmen_ids" in SquadronState:
		SquadronState.set("hyperspace_wingmen_ids", saved_ids)

func _place_wingmen_at(burst_push: float) -> void:
	for wm in _wingmen:
		var wn: Node3D = wm.get("node", null) as Node3D
		if wn == null or not is_instance_valid(wn):
			continue
		var bp: Vector3 = wm["base"] as Vector3
		wn.position = bp + Vector3(0.0, 0.0, -burst_push * 18.0)
		wn.rotation_degrees = Vector3.ZERO

func _place_wingmen_cruise(t: float, settle: float = 1.0) -> void:
	var amp: float = clampf(settle, 0.0, 1.0)
	for wm in _wingmen:
		var wn: Node3D = wm.get("node", null) as Node3D
		if wn == null or not is_instance_valid(wn):
			continue
		var bp: Vector3 = wm["base"] as Vector3
		var ph: float = float(wm.get("phase", 0.0))
		wn.position = bp + Vector3(
			sin(t * 0.60 + ph) * 0.58 * amp,
			cos(t * 0.78 + ph * 1.3) * 0.36 * amp,
			sin(t * 0.46 + ph * 0.7) * 0.78 * amp
		)
		wn.rotation_degrees = Vector3(0.0, 0.0, sin(t * 0.60 + ph) * 1.9 * amp)

func _place_player_drift(t: float, amp: float) -> void:
	if _player_ship == null or not is_instance_valid(_player_ship):
		return
	var a: float = clampf(amp, 0.0, 1.0)
	_player_ship.position = Vector3(
		sin(t * 0.68) * 0.24 * a,
		cos(t * 0.86 + 0.5) * 0.16 * a,
		0.0
	)
	_player_ship.rotation_degrees = Vector3(
		cos(t * 0.72) * 0.45 * a,
		0.0,
		sin(t * 0.68) * 1.45 * a
	)

func _build_status_ui() -> void:
	_ui_layer = CanvasLayer.new()
	_ui_layer.layer = 85
	add_child(_ui_layer)

	_status_root = Control.new()
	_status_root.set_anchors_preset(Control.PRESET_BOTTOM_RIGHT)
	_status_root.offset_left = -(_status_bar_width + 28.0)
	_status_root.offset_top = -54.0
	_status_root.offset_right = -28.0
	_status_root.offset_bottom = -20.0
	_status_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui_layer.add_child(_status_root)

	var theater: Dictionary = ShipCatalog.get_theater(str(SquadronState.selected_map_id))
	var t_label: String = str(theater.get("name", "HYPERSPACE")).to_upper()
	if t_label.length() > 26:
		t_label = t_label.substr(0, 26)
	_theater_label = t_label

	_status_label = Label.new()
	_status_label.text = "PREPARING HYPERSPACE JUMP  |  %s" % _theater_label
	_status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_status_label.set_anchors_preset(Control.PRESET_TOP_WIDE)
	_status_label.offset_bottom = 20.0
	_status_label.add_theme_font_size_override("font_size", 12)
	_status_label.add_theme_color_override("font_color", Color(0.76, 0.92, 1.0, 0.88))
	_status_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(_status_label)

	var track := ColorRect.new()
	track.color = Color(0.10, 0.24, 0.48, 0.45)
	track.position = Vector2(0.0, 24.0)
	track.size = Vector2(_status_bar_width, 2.0)
	track.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(track)

	_status_bar_fill = ColorRect.new()
	_status_bar_fill.color = Color(0.55, 0.88, 1.0, 0.95)
	_status_bar_fill.position = Vector2(0.0, 24.0)
	_status_bar_fill.size = Vector2(8.0, 2.0)
	_status_bar_fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status_root.add_child(_status_bar_fill)

func _start_tunnel_audio() -> void:
	if _tunnel_audio != null and is_instance_valid(_tunnel_audio):
		if not _tunnel_audio.playing:
			_tunnel_audio.play()
		return
	if not ResourceLoader.exists(TUNNEL_SFX_PATH):
		return
	var res := ResourceLoader.load(TUNNEL_SFX_PATH)
	if not (res is AudioStream):
		return
	_tunnel_audio = AudioStreamPlayer.new()
	_tunnel_audio.bus = FlightAudio.get_battle_bus_name()
	_tunnel_audio.stream = res as AudioStream
	_tunnel_audio.volume_db = clampf(-16.0 + FlightAudio.get_path_gain_db(TUNNEL_SFX_PATH), -36.0, -8.0)
	add_child(_tunnel_audio)
	_tunnel_audio.finished.connect(func():
		if _tunnel_audio != null and _tunnel_audio.stream != null and not _transitioned:
			_tunnel_audio.play()
	)
	_tunnel_audio.play()

func _enter_lightspeed_stage() -> void:
	_stage = STAGE_TUNNEL
	_tunnel_t = 0.0
	_bursting = false
	_set_tunnel_visibility(true, false, true)
	if _status_label != null:
		_status_label.text = "HYPERSPACE JUMP  |  %s" % _theater_label
	if _status_bar_fill != null:
		_status_bar_fill.size.x = _status_bar_width
	FlightAudio.play_sfx("hyperspace", -5.5)
	_start_tunnel_audio()

func _begin_threaded_load() -> void:
	var raw_tgt = SquadronState.get("pending_target_scene")
	var tgt: String = str(raw_tgt).strip_edges() if raw_tgt != null else ""
	if tgt.is_empty():
		tgt = "res://scenes/starfighter_battle.tscn"
	_target_scene = tgt
	_scene_loaded = false
	_load_done = false
	_load_failed = false
	_preload_queue.clear()
	_preload_inflight.clear()
	_preload_inflight_t0.clear()
	_preload_done = 0
	_prewarm_step = 0
	_prewarm_done = false
	_swap_hold_frames = 0
	_handoff_t = 0.0
	if not ResourceLoader.exists(_target_scene):
		_load_failed = true
		_load_done = true
		return
	var err: Error = ResourceLoader.load_threaded_request(_target_scene)
	if err != OK:
		_load_failed = true
		_load_done = true
		return
	if ShipCatalog.has_method("get_preload_paths_for_jump"):
		var raw_paths: Variant = ShipCatalog.call(
			"get_preload_paths_for_jump",
			str(SquadronState.selected_map_id),
			str(SquadronState.selected_faction),
			_target_scene,
			str(SquadronState.selected_mission_id)
		)
		if raw_paths is Array:
			for rp in (raw_paths as Array):
				var ps := str(rp)
				if not ps.is_empty() and ps != _target_scene:
					_preload_queue.append(ps)
	_preload_total = _preload_queue.size() + 1
	_pump_preload_requests()
	_load_started = true

func _pump_preload_requests() -> void:
	while _preload_inflight.size() < PRELOAD_MAX_CONCURRENT and not _preload_queue.is_empty():
		var next_p: String = _preload_queue.pop_front()
		if ResourceLoader.load_threaded_request(next_p) == OK:
			_preload_inflight.append(next_p)
			_preload_inflight_t0[next_p] = _elapsed
		else:
			_preload_done += 1

func _poll_threaded_load() -> void:
	if _load_done or not _load_started:
		return
	var scene_frac: float = 1.0 if _scene_loaded else 0.0
	if not _scene_loaded:
		var prog := []
		var st: ResourceLoader.ThreadLoadStatus = ResourceLoader.load_threaded_get_status(_target_scene, prog)
		if not prog.is_empty():
			scene_frac = clampf(float(prog[0]), 0.0, 1.0)
		if st == ResourceLoader.THREAD_LOAD_LOADED:
			var res := ResourceLoader.load_threaded_get(_target_scene)
			if res is PackedScene:
				_packed_target = res as PackedScene
			else:
				_load_failed = true
			_scene_loaded = true
			scene_frac = 1.0
		elif st == ResourceLoader.THREAD_LOAD_FAILED or st == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			_load_failed = true
			_scene_loaded = true
			scene_frac = 1.0

	# Harvest strictly 1 completed background resource per frame (single-stream avoids Godot 4 GLB thread lock)
	var harvested: int = 0
	var inflight_frac: float = 0.0
	var i: int = _preload_inflight.size() - 1
	while i >= 0:
		var p: String = _preload_inflight[i]
		var aprog := []
		var ast: ResourceLoader.ThreadLoadStatus = ResourceLoader.load_threaded_get_status(p, aprog)
		var age_s: float = _elapsed - float(_preload_inflight_t0.get(p, _elapsed))
		if ast == ResourceLoader.THREAD_LOAD_LOADED:
			if harvested < 1:
				var ares: Resource = ResourceLoader.load_threaded_get(p)
				if ares is PackedScene:
					ShipCatalog.cache_preloaded_scene(p, ares as PackedScene)
				elif ares is Texture2D:
					ShipCatalog.cache_preloaded_texture(p, ares as Texture2D)
					if CinemaFX.has_method("cache_preloaded_texture"):
						CinemaFX.cache_preloaded_texture(p, ares as Texture2D)
				_preload_inflight.remove_at(i)
				_preload_inflight_t0.erase(p)
				_preload_done += 1
				harvested += 1
			else:
				inflight_frac += 0.95
		elif ast == ResourceLoader.THREAD_LOAD_FAILED or ast == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE or age_s >= PRELOAD_ASSET_TIMEOUT_SEC:
			_preload_inflight.remove_at(i)
			_preload_inflight_t0.erase(p)
			_preload_done += 1
		elif not aprog.is_empty():
			inflight_frac += clampf(float(aprog[0]), 0.0, 0.95)
		i -= 1

	_pump_preload_requests()
	var assets_done: bool = _preload_queue.is_empty() and _preload_inflight.is_empty()
	if assets_done and not _prewarm_done and harvested == 0:
		if ShipCatalog.has_method("prewarm_procedural_step"):
			var more: bool = bool(ShipCatalog.call("prewarm_procedural_step", _prewarm_step))
			_prewarm_step += 1
			if not more:
				_prewarm_done = true
		else:
			_prewarm_done = true
	var prewarm_units: float = clampf(float(_prewarm_step) / 3.0, 0.0, 1.0)
	var completed_units: float = float(_preload_done) + scene_frac + inflight_frac + prewarm_units
	_load_progress = clampf(completed_units / float(maxi(1, _preload_total + 1)), 0.0, 1.0)
	if _scene_loaded and ((assets_done and _prewarm_done) or _elapsed >= 5.0):
		if not _prewarm_done and ShipCatalog.has_method("prewarm_procedural_step"):
			while ShipCatalog.call("prewarm_procedural_step", _prewarm_step):
				_prewarm_step += 1
			_prewarm_done = true
		_load_progress = 1.0
		_load_done = true

func _prestage_battle_scene_now() -> void:
	_prestage_supported = false
	if _packed_target == null or VRManager.is_vr_or_preview():
		_prestage_state = 3
		return
	SquadronState.hyperspace_prestaging = true
	SquadronState.arriving_from_hyperspace = true
	var inst: Node = _packed_target.instantiate()
	if inst == null:
		SquadronState.hyperspace_prestaging = false
		_prestage_state = 3
		return
	if not inst.has_method("release_from_hyperspace") or not inst.has_method("is_prestage_world_ready"):
		SquadronState.hyperspace_prestaging = false
		inst.free()
		_prestage_state = 3
		return
	_battle_instance = inst
	_prestage_supported = true
	get_tree().root.add_child(_battle_instance)
	_prestage_state = 1
	_prestage_gpu_frames = 0
	_prestage_smooth_frames = 0
	if _status_label != null:
		_status_label.text = "LOCKING JUMP COORDINATES  |  %s" % _theater_label

func _process(raw_delta: float) -> void:
	var delta: float = minf(raw_delta, 0.033)
	_elapsed += delta
	if _preview_mode:
		if _preview_phase == "starlines":
			_starlines_mat.set_shader_parameter("flow", 1.45)
		else:
			_place_wingmen_at(0.0)
		return

	if _stage == STAGE_HANDOFF_DISSOLVE:
		if _battle_instance == null or not is_instance_valid(_battle_instance) or not _battle_instance.is_inside_tree():
			queue_free()
			return
		_dissolve_t += delta
		var dp: float = clampf(_dissolve_t / HANDOFF_DISSOLVE_DURATION, 0.0, 1.0)
		var alpha_left: float = 1.0 - _smootherstep(dp)
		if _hs_svc != null and is_instance_valid(_hs_svc):
			_hs_svc.modulate.a = alpha_left
		if _starlines_mat != null:
			_starlines_mat.set_shader_parameter("intensity", alpha_left * 1.35)
			_starlines_mat.set_shader_parameter("flow", 5.7 + dp * 3.8)
			_starlines_mat.set_shader_parameter("pupil_radius", lerpf(0.05, 0.22, dp))
		if _tunnel_audio != null and is_instance_valid(_tunnel_audio):
			_tunnel_audio.volume_db = lerpf(-22.0, -48.0, dp)
		if dp >= 1.0:
			if _tunnel_audio != null and is_instance_valid(_tunnel_audio):
				_tunnel_audio.stop()
			queue_free()
		return

	if _transitioned:
		return

	_position_hero_camera(_elapsed)

	if _stage == STAGE_LOADING:
		_place_player_drift(_elapsed, 0.65)
		_place_wingmen_cruise(_elapsed, 1.0)
		var bar_frac: float = 0.0
		if _prestage_state == 0:
			_poll_threaded_load()
			bar_frac = (_load_progress if (_load_started and not _load_failed) else 1.0) * 0.58
			if _load_done:
				_prestage_battle_scene_now()
		elif _prestage_state == 1:
			bar_frac = 0.74
			var world_ok: bool = (_battle_instance == null) or (not is_instance_valid(_battle_instance)) or bool(_battle_instance.call("is_prestage_world_ready"))
			if world_ok:
				_prestage_state = 2
				_prestage_gpu_frames = 0
				_prestage_smooth_frames = 0
				if _status_label != null:
					_status_label.text = "CALIBRATING HYPERDRIVE  |  %s" % _theater_label
		elif _prestage_state == 2:
			_prestage_gpu_frames += 1
			var smooth_lim: float = 0.072 if (OS.has_feature("android") or OS.has_feature("ios")) else 0.055
			if raw_delta < smooth_lim:
				_prestage_smooth_frames += 1
			else:
				_prestage_smooth_frames = 0
			bar_frac = 0.84 + 0.14 * clampf(float(_prestage_gpu_frames) / float(PRESTAGE_GPU_WARMUP_FRAMES), 0.0, 1.0)
			if (_prestage_gpu_frames >= PRESTAGE_GPU_WARMUP_FRAMES and _prestage_smooth_frames >= 3) or _prestage_gpu_frames >= PRESTAGE_GPU_WARMUP_MAX_FRAMES:
				if _battle_instance != null and is_instance_valid(_battle_instance) and _battle_instance.has_method("set_hyperspace_tunnel_freeze"):
					_battle_instance.call("set_hyperspace_tunnel_freeze", true)
				_prestage_state = 3
				_load_settle_t = 0.0
				_post_load_settle_frames = 0
		else:
			bar_frac = 1.0
			_load_settle_t += delta
			if raw_delta < 0.055:
				_post_load_settle_frames += 1
			else:
				_post_load_settle_frames = 0
			if _load_settle_t >= LOAD_SETTLE_TIME and (_post_load_settle_frames >= 2 or _load_settle_t >= 0.45):
				_enter_lightspeed_stage()
		if _status_bar_fill != null:
			_status_bar_fill.size.x = lerpf(_status_bar_fill.size.x, maxf(8.0, _status_bar_width * bar_frac), clampf(delta * 9.0, 0.0, 1.0))
		return

	if _stage == STAGE_TUNNEL:
		_tunnel_t += delta
		var punch_in: float = _smootherstep((_tunnel_t - 0.06) / 0.34)
		var streak_in: float = _smootherstep(_tunnel_t / 0.14) * (1.0 - _smootherstep((_tunnel_t - 0.18) / 0.28))
		_tunnel_outer_mat.set_shader_parameter("intensity", punch_in)
		_tunnel_cyl_mat.set_shader_parameter("intensity", 0.90 * punch_in)
		_tunnel_inner_mat.set_shader_parameter("intensity", 0.92 * punch_in)
		_vortex_core_mat.set_shader_parameter("intensity", 1.08 * punch_in)
		if _starlines_node != null and is_instance_valid(_starlines_node):
			_starlines_node.visible = streak_in > 0.005
		_starlines_mat.set_shader_parameter("intensity", streak_in * 1.32)
		_starlines_mat.set_shader_parameter("flow", _tunnel_t * 3.8)
		_starlines_mat.set_shader_parameter("pupil_radius", lerpf(0.18, 0.07, _smootherstep(_tunnel_t / 0.36)))

		_update_dynamic_hyperspace_lights(_tunnel_t, punch_in, 0.0)
		if _world_env != null and _world_env.environment != null:
			var amb_wave: float = 0.5 + 0.5 * sin(_tunnel_t * 2.95)
			_world_env.environment.ambient_light_color = Color(0.22, 0.34, 0.54).lerp(Color(0.10, 0.34, 0.92).lerp(Color(0.30, 0.66, 1.0), amb_wave * 0.55), punch_in)
			_world_env.environment.ambient_light_energy = lerpf(0.32, 0.19 + amb_wave * 0.15, punch_in)
		if _camera != null:
			var fov_kick: float = sin(_smootherstep(_tunnel_t / 0.50) * PI)
			_camera.fov = 64.0 + fov_kick * 6.5
		if _tunnel_audio != null and is_instance_valid(_tunnel_audio):
			_tunnel_audio.volume_db = lerpf(-24.0, -11.5, _smootherstep(_tunnel_t / 0.32))
		if _status_root != null:
			_status_root.modulate.a = 1.0 - _smootherstep((_tunnel_t - 0.12) / 0.48)
		# Keep graceful low-frequency breathing during tunnel cruise and smoothly damp to zero before exit handoff
		var exit_settle: float = 1.0 - _smootherstep((_tunnel_t - (TUNNEL_DURATION - 0.52)) / 0.46)
		_place_player_drift(_elapsed, 0.65 * exit_settle)
		_place_wingmen_cruise(_elapsed, lerpf(1.0, 0.55, punch_in) * exit_settle)

		# Refresh the already-compiled battle framebuffer right behind the opaque tunnel before drop-out!
		if _prestage_supported and not _battle_unfrozen_for_exit and _tunnel_t >= (TUNNEL_DURATION - TUNNEL_UNFREEZE_LEAD):
			_battle_unfrozen_for_exit = true
			if _battle_instance != null and is_instance_valid(_battle_instance) and _battle_instance.has_method("set_hyperspace_tunnel_freeze"):
				_battle_instance.call("set_hyperspace_tunnel_freeze", false)

		if _tunnel_t >= TUNNEL_DURATION:
			_stage = STAGE_FLASH_EXIT
			_bursting = true
			_burst_t = 0.0
			_handoff_t = 0.0
			_swap_hold_frames = 0
			if _status_root != null:
				_status_root.visible = false
			if _starlines_node != null and is_instance_valid(_starlines_node):
				_starlines_node.visible = true
		return

	# STAGE_FLASH_EXIT: crisp 0.22s bright starlines exit burst directly into already-warmed live battle!
	_burst_t += delta
	_handoff_t += delta
	var fp: float = clampf(_handoff_t / FLASH_HANDOFF_DURATION, 0.0, 1.0)
	var fp_e: float = _smootherstep(fp)
	_place_player_drift(_elapsed, 0.0)
	_place_wingmen_at(0.0)
	_starlines_mat.set_shader_parameter("intensity", _smootherstep(fp / 0.65) * 1.45)
	_starlines_mat.set_shader_parameter("flow", 1.2 + fp * 4.5)
	_starlines_mat.set_shader_parameter("pupil_radius", lerpf(0.09, 0.05, fp_e))
	_update_dynamic_hyperspace_lights(_tunnel_t + _handoff_t, 1.0, fp_e)
	if _tunnel_audio != null and is_instance_valid(_tunnel_audio):
		_tunnel_audio.volume_db = lerpf(-11.5, -22.0, fp_e)
	if not _prestage_supported and SquadronState.has_method("begin_scene_fade"):
		SquadronState.begin_scene_fade(FLASH_HANDOFF_COLOR, fp_e)
	if fp >= 1.0:
		if not _prestage_supported and SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(FLASH_HANDOFF_COLOR, 1.0)
		_swap_hold_frames += 1
		if _swap_hold_frames >= (1 if _prestage_supported else 2):
			_finish_transition()

func _finish_transition() -> void:
	if _transitioned:
		return
	_transitioned = true
	SquadronState.hyperspace_prestaging = false
	if _prestage_supported and _battle_instance != null and is_instance_valid(_battle_instance):
		# Zero-hitch instant handoff: battle scene is already live, baked, and GPU-warmed!
		if SquadronState.has_method("fade_out_scene_overlay"):
			SquadronState.fade_out_scene_overlay(0.0)
		get_tree().current_scene = _battle_instance
		_battle_instance.call("release_from_hyperspace")
		_stage = STAGE_HANDOFF_DISSOLVE
		_dissolve_t = 0.0
		return
	if _tunnel_audio != null:
		_tunnel_audio.stop()
	if "arriving_from_hyperspace" in SquadronState:
		SquadronState.set("arriving_from_hyperspace", true)
	if _packed_target != null:
		if SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(FLASH_HANDOFF_COLOR, 1.0)
		get_tree().change_scene_to_packed(_packed_target)
	elif ResourceLoader.exists(_target_scene):
		if SquadronState.has_method("begin_scene_fade"):
			SquadronState.begin_scene_fade(FLASH_HANDOFF_COLOR, 1.0)
		SquadronState.go_to(_target_scene)
	else:
		if SquadronState.has_method("fade_out_scene_overlay"):
			SquadronState.fade_out_scene_overlay(0.35)
		SquadronState.go_to("res://scenes/main_menu.tscn")
