extends MeshInstance3D

# The surface of the sea on desktop graphics: one still mesh whose rings of triangles get coarser with distance, moved
# in the shader by the long swell of WaterLightningFX and by the waves of sea_waves.gd. Includes GPU 2D wave-equation
# wake (sea_wake.gd), rain rings, Kamino/Narkina piers, Narkina searchlight pools, Kamino lightning glint, and Scarif
# bathymetric turquoise shore & surf. Strictly 7-bit ASCII.

const _Waves := preload("res://scripts/vfx/sea_waves.gd")
const _Wake := preload("res://scripts/vfx/sea_wake.gd")

const RING_HALF: int = 48      # triangles from the middle to the edge of the finest ring
const RINGS: int = 11          # each ring twice as wide and twice as coarse as the one inside
const CENTRE_STEP: float = 32.0

const SEAS: Dictionary = {
	"kamino": {
		"wind": [-0.92, 0.38, 22.0, 300000.0], "tile": [500.0, 65.0, 8.5],
		"k_from": [0.105, 0.58, 4.45], "k_to": [0.58, 4.45, 86.0], "gain": [1.15, 1.35, 1.5],
		"lean": 1.15, "narrow": 1.3, "foam": [0.86, 2.2, 0.20], "ripples": 0.020, "gusts": 0.45, "streaks": 0.8,
		"top": 18.0, "swell_lean": 1.12, "swell": [[430.0, 5.4, 8.0, 0.4], [331.0, 4.4, -14.0, 2.1], [262.0, 3.4, 22.0, 4.4], [205.0, 2.5, -5.0, 1.2],
			[158.0, 1.7, 31.0, 5.3], [124.0, 1.15, -26.0, 3.0], [96.0, 0.80, 12.0, 0.9], [73.0, 0.50, -38.0, 2.6]],
		"body": Color(0.190, 0.280, 0.300), "glow": Color(0.18, 0.44, 0.44),
	},
	"mon_cala": {
		"wind": [-0.92, 0.39, 8.0, 80000.0], "tile": [230.0, 30.0, 4.1],
		"k_from": [0.262, 1.26, 9.6], "k_to": [1.26, 9.6, 180.0], "gain": [1.15, 1.1, 1.15],
		"lean": 1.05, "narrow": 1.2, "foam": [0.70, 2.4, 0.35], "ripples": 0.008, "gusts": 0.35, "streaks": 0.0,
		"top": 3.0, "swell_lean": 0.90, "swell": [[165.0, 0.62, 24.0, 0.4], [122.0, 0.52, -11.0, 2.1], [95.0, 0.40, 13.0, 4.4], [71.0, 0.30, -31.0, 1.2],
			[55.0, 0.21, 4.0, 5.3], [43.0, 0.15, 37.0, 3.0], [34.0, 0.10, -19.0, 0.9], [27.0, 0.07, 16.0, 2.6]],
		"body": Color(0.035, 0.185, 0.275), "glow": Color(0.13, 0.60, 0.62),
	},
	"narkina_5": {
		"wind": [-0.92, 0.39, 4.6, 4000.0], "tile": [120.0, 17.0, 2.6],
		"k_from": [0.21, 2.4, 17.0], "k_to": [2.4, 17.0, 280.0], "gain": [0.8, 0.7, 0.7],
		"lean": 1.0, "narrow": 1.0, "foam": [0.55, 2.0, 0.6], "ripples": 0.002, "gusts": 0.95, "streaks": 0.0,
		"top": 0.8, "swell_lean": 0.50, "swell": [[62.0, 0.035, 9.0, 0.4], [47.0, 0.040, -17.0, 2.1], [36.0, 0.040, 26.0, 4.4], [31.0, 0.030, -8.0, 1.2]],
		"body": Color(0.055, 0.160, 0.200), "glow": Color(0.12, 0.45, 0.46),
	},
	"scarif": {
		"wind": [-0.92, 0.38, 6.8, 60000.0], "tile": [230.0, 30.0, 4.1],
		"k_from": [0.262, 1.26, 9.6], "k_to": [1.26, 9.6, 180.0], "gain": [1.0, 1.0, 1.05],
		"lean": 1.0, "narrow": 1.2, "foam": [0.68, 2.4, 0.4], "ripples": 0.007, "gusts": 0.35, "streaks": 0.0,
		"top": 2.2, "swell_lean": 0.85, "swell": [[142.0, 0.42, 25.0, 0.4], [108.0, 0.38, -10.0, 2.1], [83.0, 0.30, 12.0, 4.4], [64.0, 0.23, -30.0, 1.2],
			[50.0, 0.17, 5.0, 5.3], [40.0, 0.12, 38.0, 3.0], [32.0, 0.09, -20.0, 0.9], [26.5, 0.06, 15.0, 2.6]],
		"body": Color(0.025, 0.200, 0.335), "glow": Color(0.12, 0.72, 0.70),
	},
}

const SURFACE_SHADER: String = """
shader_type spatial;
render_mode specular_occlusion_disabled;

uniform sampler2DArray sea_move : filter_linear_mipmap, repeat_enable;
uniform sampler2DArray sea_slope : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D foam_lace : filter_linear_mipmap_anisotropic, repeat_enable, hint_default_black;

uniform sampler2D wake_tex : filter_linear_mipmap, repeat_enable, hint_default_black;
uniform vec4 wake_win = vec4(0.0, 0.0, 512.0, 0.0);

uniform sampler2D shore_tex : filter_linear, repeat_disable, hint_default_black;
uniform vec4 shore_rect = vec4(0.0, 0.0, 4200.0, 0.0); // xy=center, z=size, w: 0=off, 1=reef_rgb, 2=bathy_r

uniform bool own_camera = false;      // split screen: every picture finds the two places below for itself
uniform vec2 centre;                  // the mesh stands here, in steps
uniform vec2 focus;                   // the camera stands here
uniform vec3 tile = vec3(410.0, 53.0, 6.9);
uniform vec4 swell[8];                // long waves: direction, wave number, height
uniform vec4 swell_now[8];            // phase, lean, change of the phase per second
uniform int swells = 0;
uniform vec2 wind = vec2(0.8, 0.6);   // the way the short waves run
uniform float ripples = 0.012;        // mean square slope of all that is smaller than the smallest tile holds
uniform float gusts = 0.35;           // how much calm and ruffled patches differ
uniform float crest_foam = 1.0;
uniform float streaks = 0.0;          // foam drawn out by a storm
uniform float sea_time = 0.0;
uniform float rain = 0.0;             // 0..1 rain intensity for 0.5m cellular rain rings

uniform vec4 posts[6];                // xy=world xz, z=radius, w=strength
uniform float post_yaws[6];
uniform float post_oct = 0.0;         // 0=circular Kamino stilts, 1=octagonal Narkina bases

uniform vec4 spot_pools[6];           // xy=world xz, z=radius, w=strength
uniform vec4 spot_cols[6];            // rgb=colour
uniform float has_spot_pools = 0.0;

uniform float lt_boost = 0.0;
uniform vec3 lt_pos = vec3(0.0, 0.0, 0.0);

uniform vec3 body : source_color = vec3(0.02, 0.14, 0.24);     // light that comes back out of deep water
uniform vec3 glow : source_color = vec3(0.10, 0.52, 0.52);     // light that shines through a crest
uniform vec3 foam_col : source_color = vec3(0.86, 0.89, 0.90);
uniform vec3 sun_dir = vec3(0.0, 1.0, 0.0);
uniform vec3 sun_light = vec3(1.0);   // linear
uniform float glow_gain = 1.0;

uniform sampler2D dome : filter_linear_mipmap, repeat_disable, hint_default_black; // the clouds as seen from the water
uniform float dome_on = 0.0;
uniform sampler2D cloud_shade : filter_linear, repeat_enable, hint_default_white;  // sunlight that comes through them
uniform vec4 shade_at;                // middle of that map (x, z), its width, height of the lower side of the clouds
uniform float shade_mean = 1.0;

varying vec2 flat_xz;                 // where a point would lie without waves
varying float crest_high;             // height above the calm water
varying float crest_foamy;            // foam that the swell left here
varying float sun_open;               // share of the sun that the clouds let through

float sh_hash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float sd_octagon(vec2 p, float r) {
	const vec3 k = vec3(-0.9238795325, 0.3826834323, 0.4142135623);
	p = abs(p);
	p -= 2.0 * min(dot(vec2(k.x, k.y), p), 0.0) * vec2(k.x, k.y);
	p -= 2.0 * min(dot(vec2(-k.x, k.y), p), 0.0) * vec2(-k.x, k.y);
	p -= vec2(clamp(p.x, -k.z * r, k.z * r), r);
	return length(p) * sign(p.y);
}

// 0.5m cellular rain impact rings (2 layers, faded 15..45m)
vec2 rain_ring_layer(vec2 wp, float cell_m, float t, float seed_off) {
	vec2 p = wp / cell_m;
	vec2 id = floor(p);
	vec2 f = fract(p);
	float h1 = sh_hash(id + vec2(seed_off, seed_off * 1.73));
	float h2 = sh_hash(id * 1.37 + vec2(seed_off * 2.1, -seed_off));
	float h3 = sh_hash(id * 0.79 + vec2(-seed_off * 1.3, seed_off * 0.6));
	vec2 ctr = vec2(0.28 + h1 * 0.44, 0.28 + h2 * 0.44);
	vec2 d = f - ctr;
	float dist = length(d);
	float lt = fract(t * (1.25 + h3 * 0.55) + h1 * 7.13 + h2 * 3.71);
	float r_cur = lt * 0.36;
	float w_ring = mix(0.032, 0.068, lt);
	float rd = (dist - r_cur) / w_ring;
	float env = smoothstep(0.0, 0.08, lt) * (1.0 - lt) * (1.0 - lt) * step(0.18, h3);
	float g = exp(-(rd * rd)) * env;
	return (d / max(dist, 0.001)) * (-rd * g);
}

// one half of all directions unfolded to a square, see GLSL_DOME in sky_volumes_fx.gd
vec4 mirrored_clouds(vec3 d, float rough) {
	d.y = max(d.y, 0.0);
	vec2 p = d.xz / (abs(d.x) + d.y + abs(d.z));
	vec4 c = textureLod(dome, vec2(p.x + p.y, p.x - p.y) * 0.5 + 0.5, rough * 5.5);
	return vec4(c.rgb / max(1.0 - c.a, 0.02), 1.0 - c.a);
}

float sample_shore_depth_v(vec2 p) {
	if (shore_rect.w < 0.5) {
		return 100.0;
	}
	vec2 suv = (p - shore_rect.xy) / max(shore_rect.z, 1.0) + 0.5;
	float in_s = 1.0 - smoothstep(0.42, 0.495, max(abs(suv.x - 0.5), abs(suv.y - 0.5)));
	if (in_s <= 0.001) {
		return 100.0;
	}
	float r_val = textureLod(shore_tex, clamp(suv, vec2(0.002), vec2(0.998)), 0.0).r;
	float rel_h = (shore_rect.w < 1.5) ? (r_val * 24.0 - 12.0) : (r_val * 18.0 - 9.0);
	return mix(100.0, max(0.0, -rel_h), in_s);
}

void vertex() {
	vec2 eye = own_camera ? CAMERA_POSITION_WORLD.xz : focus;
	vec2 p = VERTEX.xz + (own_camera ? floor(eye / 32.0 + 0.5) * 32.0 : centre);
	flat_xz = p;
	float wide = max(1.0, distance(p, eye) / 24.0);
	vec3 move = vec3(0.0);
	float foam = 0.0;
	for (int i = 0; i < swells; i++) {
		vec4 w = swell[i];
		float keep = 1.0 - smoothstep(0.24, 0.60, wide * w.z / TAU);
		float turn = w.z * dot(w.xy, p) + swell_now[i].x;
		move += vec3(w.x * swell_now[i].y * cos(turn), sin(turn), w.y * swell_now[i].y * cos(turn)) * (w.w * keep);
	}
	// foam stays where a crest broke and thins out in the seconds after
	for (int n = 0; n < 4; n++) {
		float ago = float(n * n) * 0.55;
		float squeeze = 0.0;
		for (int i = 0; i < swells; i++) {
			vec4 w = swell[i];
			squeeze += w.w * w.z * swell_now[i].y * sin(w.z * dot(w.xy, p) + swell_now[i].x - swell_now[i].z * ago);
		}
		foam = max(foam, squeeze * exp(-ago * 0.26));
	}
	crest_foamy = foam;
	vec3 lod = log2(wide * 256.0 / tile) - 2.0;
	vec2 keep = 1.0 - smoothstep(vec2(3.0), vec2(5.5), lod.xy);
	move += textureLod(sea_move, vec3(p / tile.x, 0.0), max(lod.x, 0.0)).xyz * keep.x;
	move += textureLod(sea_move, vec3(p / tile.y, 1.0), max(lod.y, 0.0)).xyz * keep.y;
	if (shore_rect.w > 0.5) {
		float s_depth = sample_shore_depth_v(p);
		float damp = mix(0.10, 1.0, smoothstep(0.3, 8.0, s_depth));
		move *= damp;
	}
	if (wake_win.w > 0.5) {
		vec2 wd = p - (wake_win.xy + wake_win.z * 0.5);
		float wf = 1.0 - smoothstep(0.40, 0.48, max(abs(wd.x), abs(wd.y)) / wake_win.z);
		if (wf > 0.001) {
			move.y += textureLod(wake_tex, p / wake_win.z, 0.0).z * wf * 0.65;
		}
	}
	crest_high = move.y;
	VERTEX = vec3(p.x, 0.0, p.y) + move;
	NORMAL = vec3(0.0, 1.0, 0.0);
}

void fragment() {
	vec3 eye = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
	float dist = length(VERTEX);
	vec2 px = dFdx(flat_xz);
	vec2 py = dFdy(flat_xz);

	// the swell, as far as a pixel can still show it
	vec2 s = vec2(0.0);
	vec3 bend = vec3(0.0);
	float lost = ripples;
	for (int i = 0; i < swells; i++) {
		vec4 w = swell[i];
		float turn = w.z * dot(w.xy, flat_xz) + swell_now[i].x;
		float keep = 1.0 - smoothstep(0.8, 2.6, w.z * (abs(dot(w.xy, px)) + abs(dot(w.xy, py))));
		float steep = w.w * w.z;
		s += w.xy * (steep * cos(turn) * keep);
		bend += vec3(w.x * w.x, w.y * w.y, w.x * w.y) * (swell_now[i].y * steep * sin(turn) * keep);
		lost += 0.5 * steep * steep * (1.0 - keep * keep);
	}
	vec2 wide = 1.0 - bend.xy;
	float squeeze = wide.x * wide.y - bend.z * bend.z;
	s = vec2(wide.y * s.x + bend.z * s.y, wide.x * s.y + bend.z * s.x) / max(squeeze, 0.3);

	// wind waves; what the pixel averages away makes the surface rougher
	vec4 a = texture(sea_slope, vec3(flat_xz / tile.x, 0.0));
	vec4 b = texture(sea_slope, vec3(flat_xz / tile.y, 1.0));
	vec4 c = texture(sea_slope, vec3(flat_xz / tile.z, 2.0));
	vec2 along = vec2(dot(flat_xz, wind), dot(flat_xz, vec2(-wind.y, wind.x)));
	float patch_a = texture(foam_lace, along * vec2(0.00031, 0.00052) + vec2(-sea_time * 0.0016, 0.0)).b;
	float patch_b = texture(foam_lace, along * vec2(0.00013, 0.00019) + vec2(-sea_time * 0.0007, 0.31)).b;
	float gust = 1.0 + gusts * ((patch_a + patch_b) * 2.2 - 2.5);
	gust = clamp(gust, 0.15, 1.8);
	s += a.xy + (b.xy + c.xy) * gust;
	lost += max(a.z - dot(a.xy, a.xy), 0.0);
	lost += gust * gust * (max(b.z - dot(b.xy, b.xy), 0.0) + max(c.z - dot(c.xy, c.xy), 0.0));

	// Scarif shore bathymetry lookup (also damps slope near beaches)
	float shore_in = 0.0;
	float shore_depth = 100.0;
	float shore_dm = 180.0;
	float shore_shelf = 0.0;
	if (shore_rect.w > 0.5) {
		vec2 suv = (flat_xz - shore_rect.xy) / max(shore_rect.z, 1.0) + 0.5;
		shore_in = 1.0 - smoothstep(0.42, 0.495, max(abs(suv.x - 0.5), abs(suv.y - 0.5)));
		if (shore_in > 0.001) {
			vec3 sh = texture(shore_tex, clamp(suv, vec2(0.002), vec2(0.998))).rgb;
			if (shore_rect.w < 1.5) {
				shore_depth = max(0.0, -(sh.r * 24.0 - 12.0));
				shore_dm = sh.g * 180.0;
				shore_shelf = sh.b;
			} else {
				shore_depth = max(0.0, -(sh.r * 18.0 - 9.0));
				shore_dm = shore_depth * 14.0;
				shore_shelf = 1.0 - smoothstep(2.0, 9.5, shore_depth);
			}
			float s_damp = mix(0.22, 1.0, smoothstep(0.3, 8.0, shore_depth));
			s *= mix(1.0, s_damp, shore_in);
		}
	}

	// GPU wake wave-equation map (slopes + foam)
	float wake_foam = 0.0;
	if (wake_win.w > 0.5) {
		vec2 wd = flat_xz - (wake_win.xy + wake_win.z * 0.5);
		float wf = 1.0 - smoothstep(0.40, 0.48, max(abs(wd.x), abs(wd.y)) / wake_win.z);
		if (wf > 0.001) {
			vec4 wk = texture(wake_tex, flat_xz / wake_win.z) * wf;
			s += wk.xy;
			wake_foam = clamp(wk.w, 0.0, 1.0);
		}
	}

	// 2-layer 0.5m cellular rain rings faded 15..45m
	if (rain > 0.01 && dist < 46.0) {
		float rain_fade = rain * (1.0 - smoothstep(15.0, 45.0, dist));
		if (rain_fade > 0.005) {
			vec2 r1 = rain_ring_layer(flat_xz, 0.50, sea_time, 13.7);
			vec2 wp_rot = mat2(vec2(0.7986, 0.6018), vec2(-0.6018, 0.7986)) * flat_xz;
			vec2 r2 = rain_ring_layer(wp_rot, 0.50, sea_time + 1.37, 41.3);
			r2 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986)) * r2;
			s += (r1 * 0.58 + r2 * 0.42) * 0.22 * rain_fade;
			lost += 0.004 * rain_fade;
		}
	}

	// Piers: Kamino circular stilt surge foam & Narkina octagonal hydro-intake foam/streaks/ripples
	float pier_foam = 0.0;
	float pier_ao = 0.0;
	float foot = length(px) + length(py);
	float away = smoothstep(0.8, 3.2, foot);
	vec4 mid_lace = texture(foam_lace, flat_xz / 37.0);
	float lace = mix(mid_lace.r * 0.6 + texture(foam_lace, mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * flat_xz / 13.0).g * 0.4,
			texture(foam_lace, mat2(vec2(0.6, 0.8), vec2(-0.8, 0.6)) * flat_xz / 121.0).r * 0.62 + mid_lace.g * 0.38, away);

	for (int j = 0; j < 6; j++) {
		vec4 pz = posts[j];
		if (pz.w <= 0.05) {
			continue;
		}
		vec2 dv = flat_xz - pz.xy;
		if (post_oct < 0.5) {
			// Kamino circular stilts: peak at 0.42*R, reaching 1.18*R, traveling rings 0.6+0.4*sin(d*0.10 - t*0.9)
			float outer_r = pz.z * 1.18;
			float d2 = dot(dv, dv);
			if (d2 < outer_r * outer_r * 1.10) {
				float pd = sqrt(d2);
				float inner_r = pz.z * 0.42;
				float ring_in = smoothstep(inner_r * 0.45, inner_r * 1.0, pd);
				float ring_out = 1.0 - smoothstep(inner_r * 0.90, outer_r, pd);
				float core_churn = (1.0 - smoothstep(0.0, inner_r * 0.95, pd)) * 0.62;
				float surge_band = clamp(ring_in * ring_out * 1.45 + core_churn, 0.0, 1.0);
				float travel = 0.6 + 0.4 * sin(pd * 0.10 - sea_time * 0.9);
				pier_foam = max(pier_foam, surge_band * travel * (0.45 + 0.55 * lace) * pz.w);
			}
		} else {
			// Narkina octagonal bases: foam 0..9m, inward streaks to 22m, ripples to 34m
			float max_d = pz.z + 42.0;
			if (dot(dv, dv) < max_d * max_d) {
				float pyaw = post_yaws[j];
				float cy = cos(pyaw);
				float sy = sin(pyaw);
				vec2 loc = vec2(dv.x * cy - dv.y * sy, dv.x * sy + dv.y * cy);
				vec2 oct_p = vec2(loc.x * 0.92387953 + loc.y * 0.38268343, -loc.x * 0.38268343 + loc.y * 0.92387953);
				float d_wall = sd_octagon(oct_p, pz.z * 0.92387953);
				if (d_wall > -4.0 && d_wall < 36.0) {
					float ang_o = atan(oct_p.y, oct_p.x);
					float sec = mod(ang_o + 0.39269908, 0.78539816) - 0.39269908;
					float u_face = sec / 0.39269908;
					float sluice = clamp(exp(-pow(u_face / 0.22, 2.0)) * 1.05 + exp(-pow((abs(u_face) - 0.52) / 0.17, 2.0)) * 0.85, 0.0, 1.15);
					float suct = texture(foam_lace, vec2(d_wall * 0.032 + sea_time * 0.28, ang_o * 3.8)).r;
					pier_ao = max(pier_ao, (1.0 - smoothstep(-1.0, 4.5, d_wall)) * smoothstep(-4.0, -0.4, d_wall) * pz.w);
					float boil = smoothstep(-3.0, 0.2, d_wall) * (1.0 - smoothstep(1.2, 9.0, d_wall)) * (0.50 + 0.50 * sluice) * (0.50 + 0.50 * suct);
					float streak = smoothstep(0.5, 3.0, d_wall) * (1.0 - smoothstep(6.0, 22.0, d_wall)) * (0.28 + 0.72 * sluice) * smoothstep(0.28, 0.76, suct);
					pier_foam = max(pier_foam, clamp((boil * 1.1 + streak * 0.82) * pz.w, 0.0, 1.0));
					float rip_env = smoothstep(0.5, 4.0, d_wall) * (1.0 - smoothstep(16.0, 34.0, d_wall)) * (0.45 + 0.55 * sluice) * pz.w;
					if (rip_env > 0.005) {
						vec2 rad_d = dv / max(length(dv), 0.001);
						s += rad_d * (sin(d_wall * 1.15 + sea_time * 3.4 + suct * 3.0) * 0.16) * rip_env;
					}
				}
			}
		}
	}

	// from low above the water one sees mostly the sides of the waves that lean towards the eye
	vec3 n = normalize(vec3(-s.x, 1.0, -s.y));
	float up = max(dot(n, eye), 0.0);
	up /= sqrt(max(1.0 - up * up, 0.0001));
	float sigma = sqrt(0.5 * lost);
	vec2 to_eye = eye.xz / max(length(eye.xz), 0.001);
	s -= to_eye * (sigma * sigma / (up + 0.8 * sigma * exp(-0.9 * up / sigma)));
	n = normalize(vec3(-s.x, 1.0, -s.y));

	// foam: breakers on the crests of the swell and of the wind waves, small ones ride on the big ones
	float cap = smoothstep(0.10, 0.62, crest_foamy) * 0.95 + a.w * 0.75;
	float cover = clamp(cap + b.w * (0.10 + cap * 0.55), 0.0, 1.0) * crest_foam;
	float blur = clamp(foot * mix(0.28, 0.075, away) - 0.05, 0.0, 1.0);
	float foam = mix(smoothstep(0.0, 0.42, lace - 1.0 + cover), cover * 0.8, blur);
	if (streaks > 0.0) {
		// a storm draws the foam out into long torn threads along the wind
		vec2 w = along + vec2(0.0, (patch_b - 0.5) * 60.0);
		float line = texture(foam_lace, w / vec2(310.0, 170.0)).a + texture(foam_lace, w / vec2(127.0, 71.0) + 0.37).a * 0.55;
		line *= mix(0.45 + 0.75 * mid_lace.g, 1.0, clamp(foot * 0.8, 0.0, 1.0)) * smoothstep(0.10, 0.75, patch_a * 0.65 + patch_b * 0.55);
		foam = max(foam, min(line * streaks, 0.85));
	}

	// Merge GPU wake foam & pier surge foam
	foam = max(foam, wake_foam * (0.45 + 0.55 * lace));
	foam = max(foam, pier_foam);

	// Water body colour (open ocean vs Scarif Beer-Lambert bathymetric lagoon + reef + caustics + surf)
	vec3 water = mix(body, foam_col * vec3(0.16, 0.30, 0.31), cover * cover * 0.75);
	water *= (1.0 - pier_ao * 0.48);

	if (shore_in > 0.001) {
		// Rich Maldives lagoon turquoise + Beer-Lambert depth absorption over coral sand & reef patches
		vec3 absorb = exp(-shore_depth * 2.0 * vec3(0.46, 0.075, 0.045));
		float reef_n = texture(foam_lace, flat_xz * 0.0024 + vec2(0.17, 0.41)).b;
		float reef_w = smoothstep(0.48, 0.78, reef_n) * smoothstep(0.9, 2.8, shore_depth) * (1.0 - smoothstep(4.5, 9.5, shore_depth));
		vec3 bed_col = mix(vec3(0.56, 0.52, 0.42), vec3(0.09, 0.13, 0.10), reef_w * 0.78);
		float caust_a = texture(foam_lace, flat_xz * 0.055 + vec2(sea_time * 0.040, -sea_time * 0.030)).r;
		float caust_b = texture(foam_lace, flat_xz * 0.072 + vec2(-sea_time * 0.035, sea_time * 0.045)).g;
		float caust = min(caust_a, caust_b) * exp(-shore_depth * 0.24) * (1.0 - smoothstep(180.0, 950.0, dist));
		bed_col *= (1.0 + caust * 1.15);

		// Deep cobalt outer ocean -> rich Maldives turquoise inner lagoon -> transparent sandbar shoals
		vec3 lagoon_turq = mix(vec3(0.014, 0.34, 0.48), vec3(0.032, 0.56, 0.58), smoothstep(0.25, 0.90, shore_shelf));
		vec3 shallow_water = mix(body, lagoon_turq, clamp(shore_shelf * 0.94, 0.0, 0.96));
		// Combine water column scattering with Beer-Lambert transmitted sea floor
		vec3 shore_col = mix(shallow_water, bed_col, clamp(absorb.g * 0.78, 0.0, 0.86)) * mix(vec3(1.0), absorb * 1.25 + vec3(0.03, 0.22, 0.25), 0.38);
		// Keep lagoon saturated and rich (never washed out pale)
		shore_col = mix(shallow_water, shore_col, 0.82);
		water = mix(water, shore_col, shore_in);

		// Rolling shore surf bands (depth * 7.2m) + breaking whitewater around islands, Citadel octagon & pads (shore_dm)
		float surf_wave = 0.5 + 0.5 * sin(shore_depth * 7.2 - sea_time * 2.3 + mid_lace.r * 2.4);
		float surf_band = (1.0 - smoothstep(0.15, 2.35, shore_depth)) * smoothstep(0.42, 0.86, surf_wave) * (0.45 + 0.55 * lace);
		float edge_lip = (1.0 - smoothstep(0.0, 10.5, shore_dm)) * smoothstep(0.22, 0.72, lace + (1.0 - smoothstep(0.0, 4.0, shore_dm)) * 0.45);
		float pier_ring = (1.0 - smoothstep(2.0, 24.0, shore_dm)) * smoothstep(0.55, 0.90, 0.5 + 0.5 * sin(shore_dm * 0.45 - sea_time * 2.1 + mid_lace.g * 2.2)) * lace * 0.55;
		float shore_foam = clamp(max(surf_band * 0.82, max(edge_lip * 0.92, pier_ring)), 0.0, 0.96) * shore_in;
		foam = max(foam, shore_foam);
	}

	// bubbles below the surface scatter light, so the water around a breaker turns pale
	float high = clamp(crest_high * 0.35 + 0.25, 0.0, 1.0);
	float against = pow(max(dot(-eye, normalize(vec3(sun_dir.x, 0.12, sun_dir.z))), 0.0), 3.0);
	float lean = clamp(0.5 - dot(normalize(vec3(sun_dir.x, 0.0, sun_dir.z)), n), 0.0, 1.0);
	vec3 em_out = glow * sun_light * (glow_gain * (1.0 - foam) * high * (0.030 * against * (0.35 + lean) + 0.006 * max(dot(n, eye), 0.0)));

	// Narkina 5 searchlight water pools (2.15*r x 1.25*r ellipse)
	float fresnel_e = pow(1.0 - clamp(dot(n, eye), 0.0, 1.0), 4.0);
	float rip_e = clamp(length(s) * 2.5, 0.0, 1.0);
	if (has_spot_pools > 0.5) {
		vec2 to_cam = normalize(CAMERA_POSITION_WORLD.xz - flat_xz + vec2(0.0001));
		vec2 cam_r = vec2(-to_cam.y, to_cam.x);
		for (int si = 0; si < 6; si++) {
			vec4 sp = spot_pools[si];
			if (sp.w <= 0.01) {
				continue;
			}
			vec2 dv = flat_xz - sp.xy;
			float r = max(sp.z, 4.0);
			float ex = dot(dv, to_cam) / (2.15 * r);
			float ey = dot(dv, cam_r) / (1.25 * r);
			float er2 = ex * ex + ey * ey;
			if (er2 < 5.0) {
				float glow_s = exp(-1.25 * er2) * sp.w * 0.44 * (0.28 + 0.46 * fresnel_e + 0.42 * rip_e);
				em_out += spot_cols[si].rgb * glow_s;
			}
		}
	}

	// Kamino lightning strike dynamic wave glint
	if (lt_boost > 0.01) {
		vec3 lt_dir = normalize((lt_pos + vec3(0.0, 220.0, 0.0)) - vec3(flat_xz.x, lt_pos.y, flat_xz.y));
		float lt_d = length(flat_xz - lt_pos.xz);
		vec3 lt_h = normalize(lt_dir + eye);
		float lt_att = exp(-lt_d * 0.00145);
		float lt_spec = pow(max(dot(n, lt_h), 0.0), 42.0) * 1.6 * lt_att;
		float lt_pool = exp(-lt_d * lt_d / (220.0 * 220.0)) * 0.24;
		em_out += vec3(0.60, 0.84, 1.0) * (lt_spec + lt_pool) * lt_boost;
	}

	EMISSION = em_out;
	ALBEDO = mix(water, foam_col, foam);
	SPECULAR = mix(0.3536, 0.25, foam);
	ROUGHNESS = mix(clamp(pow(lost, 0.25), 0.04, 1.0), 0.95, foam);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);

	vec3 back = reflect(-eye, n);
	back = normalize(mix(back, n, ROUGHNESS * ROUGHNESS));
	RADIANCE = mirrored_clouds(back, ROUGHNESS) * dome_on;

	sun_open = 1.0;
	if (shade_at.z > 1.0) {
		vec2 q = flat_xz + sun_dir.xz * (shade_at.w / max(sun_dir.y, 0.12));
		vec2 e = abs(q - shade_at.xy) / (shade_at.z * 0.5);
		sun_open = mix(textureLod(cloud_shade, q / shade_at.z, 0.0).r, shade_mean, smoothstep(0.82, 0.98, max(e.x, e.y)));
	}
	EMISSION *= mix(0.45, 1.0, sun_open);
}

void light() {
	float nl = max(dot(NORMAL, LIGHT), 0.0);
	vec3 power = LIGHT_COLOR * ATTENUATION * (LIGHT_IS_DIRECTIONAL ? sun_open : 1.0);
	DIFFUSE_LIGHT += power * (nl / PI);
	vec3 h = normalize(VIEW + LIGHT);
	float nh = clamp(dot(NORMAL, h), 0.0, 1.0);
	float nv = max(dot(NORMAL, VIEW), 0.0001);
	float a = ROUGHNESS * ROUGHNESS;
	float a2 = a * a;
	float d = nh * nh * (a2 - 1.0) + 1.0;
	float spread = a2 / (PI * d * d) * 0.5 / max(mix(2.0 * nl * nv, nl + nv, a), 0.0001);
	float mirror = 0.02 + 0.98 * pow(1.0 - clamp(dot(LIGHT, h), 0.0, 1.0), 5.0);
	SPECULAR_LIGHT += power * (SPECULAR_AMOUNT * nl * spread * mirror);
}
"""

static var _failed: bool = false       # the waves do not run on this graphics card
static var _rings: ArrayMesh = null

var _water: Node3D = null              # WaterLightningFX, which owns the older sea and keeps the time
var _sky: Node3D = null                # sky_volumes.gd, whose clouds the water mirrors
var _waves: _Waves = null
var _wake: _Wake = null
var _mat: ShaderMaterial = null
var _kind: String = ""
var _sea: Dictionary = {}
var _table: Array = []                 # the swell as WaterLightningFX.sample_wave_height() wants it
var _values: PackedFloat32Array = PackedFloat32Array()
var _base_gain: Array = [1.0, 1.0, 1.0]
var _base_wind_spd: float = 8.0
var _base_ripples: float = 0.012
var _time: float = -1.0
var _pictures: bool = false            # the material has the pictures of the waves
var _wake_bound: bool = false
var _cam_xz: Vector2 = Vector2.ZERO
var _last_q_rain: float = -1.0


# Phones, VR and graphics cards that cannot run the clouds keep the older sea
static func is_wanted(kind: String) -> bool:
	return not _failed and SEAS.has(kind) and CinemaFX.has_sky_volumes(kind)


func setup(water: Node3D, kind: String, level: float) -> void:
	_water = water
	_kind = kind
	_sea = SEAS[kind]
	name = "OpenSea"
	position = Vector3(0.0, level, 0.0)
	visible = false
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	custom_aabb = AABB(Vector3(-200000.0, -60.0, -200000.0), Vector3(400000.0, 120.0, 400000.0)) # the shader moves it along
	process_mode = Node.PROCESS_MODE_ALWAYS # the camera of the photo mode flies on while the game stands still
	process_priority = 1000                 # after the cameras
	if _rings == null:
		_rings = build_mesh()
	mesh = _rings
	var sh := Shader.new()
	sh.code = SURFACE_SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	material_override = _mat
	_waves = _Waves.new()
	_wake = _Wake.new()

	var w: Array = _sea["wind"]
	var wind := Vector2(float(w[0]), float(w[1])).normalized()
	_base_wind_spd = float(w[2])
	_base_gain = (_sea["gain"] as Array).duplicate()
	_base_ripples = float(_sea["ripples"])
	var lean: float = float(_sea["swell_lean"])
	var rows: Array[Vector4] = []
	for s: Array in _sea["swell"]:
		var dir: Vector2 = wind.rotated(deg_to_rad(float(s[2])))
		var k: float = TAU / float(s[0])
		_table.append([dir.x, dir.y, k, float(s[1]), -sqrt(9.81 * k), lean, float(s[3])])
		rows.append(Vector4(dir.x, dir.y, k, float(s[1])))
	_mat.set_shader_parameter("swell", rows)
	_mat.set_shader_parameter("swells", rows.size())
	_mat.set_shader_parameter("wind", wind)
	var tile: Array = _sea["tile"]
	_mat.set_shader_parameter("tile", Vector3(float(tile[0]), float(tile[1]), float(tile[2])))
	for key: String in ["ripples", "gusts", "streaks", "body", "glow"]:
		_mat.set_shader_parameter(key, _sea[key])

	# Default rain, piers, searchlights, shore
	_mat.set_shader_parameter("rain", 0.6 if kind == "kamino" else 0.0)
	_mat.set_shader_parameter("post_oct", 1.0 if kind == "narkina_5" else 0.0)
	var init_posts: Array[Vector4] = []
	var init_yaws: Array[float] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
	if kind == "kamino":
		init_posts = [
			Vector4(0.0, -900.0, 155.0, 1.0),
			Vector4(-640.0, -760.0, 115.0, 1.0),
			Vector4(660.0, -820.0, 120.0, 1.0),
			Vector4(0.0, 0.0, 1.0, 0.0),
			Vector4(0.0, 0.0, 1.0, 0.0),
			Vector4(0.0, 0.0, 1.0, 0.0),
		]
	else:
		for _i in range(6):
			init_posts.append(Vector4(0.0, 0.0, 1.0, 0.0))
	_mat.set_shader_parameter("posts", init_posts)
	_mat.set_shader_parameter("post_yaws", init_yaws)
	var empty_spots: Array[Vector4] = []
	for _s in range(6):
		empty_spots.append(Vector4(0.0, 0.0, 10.0, 0.0))
	_mat.set_shader_parameter("spot_pools", empty_spots)
	_mat.set_shader_parameter("spot_cols", empty_spots)
	_mat.set_shader_parameter("has_spot_pools", 0.0)
	_mat.set_shader_parameter("shore_rect", Vector4(0.0, 0.0, 4200.0, 0.0))
	_mat.set_shader_parameter("wake_win", Vector4(0.0, 0.0, float(_Wake.SIZE), 0.0))

	for key: String in ["tile", "k_from", "k_to", "gain"]:
		for v: float in _sea[key]:
			_values.append(v)
		_values.append(0.0)
	_values.append_array([wind.x, wind.y, float(w[2]), float(w[3])])
	_values.append_array([0.0, 0.0, float(_sea["lean"]), float(_sea["narrow"])])
	for v: float in _sea["foam"]:
		_values.append(v)
	_values.append(0.0)


func add_wake_stroke(a: Vector2, b: Vector2, radius: float, pressure: float, foam: float, foam_radius: float) -> void:
	if _wake != null and not _wake.broken:
		_wake.add_stroke(a, b, radius, pressure, foam, foam_radius)


func step_wake_preview(focus_xz: Vector2, steps: int = 6, dt: float = 0.04) -> void:
	if _wake == null or _wake.broken:
		return
	for _i in range(maxi(1, steps)):
		_wake.step(focus_xz, dt)
	if _mat != null:
		if not _wake_bound and _wake.wake_tex != null:
			_mat.set_shader_parameter("wake_tex", _wake.wake_tex)
			_wake_bound = true
		_mat.set_shader_parameter("wake_win", Vector4(_wake.win_origin.x, _wake.win_origin.y, float(_Wake.SIZE), 1.0 if (_wake.active and _wake_bound) else 0.0))


func set_pier_zones(zones: Array, yaws: Array = []) -> void:
	if _mat == null:
		return
	var packed: Array[Vector4] = []
	var packed_yaws: Array[float] = []
	for i in range(6):
		if i < zones.size() and zones[i] is Vector4:
			packed.append(zones[i] as Vector4)
		else:
			packed.append(Vector4(0.0, 0.0, 1.0, 0.0))
		if i < yaws.size():
			packed_yaws.append(float(yaws[i]))
		else:
			packed_yaws.append(0.0)
	_mat.set_shader_parameter("posts", packed)
	_mat.set_shader_parameter("post_yaws", packed_yaws)


func set_searchlight_pools(pools: Array, cols: Array) -> void:
	if _mat == null:
		return
	var p_arr: Array[Vector4] = []
	var c_arr: Array[Vector4] = []
	var any_on: float = 0.0
	for i in range(6):
		if i < pools.size() and pools[i] is Vector4:
			var pv: Vector4 = pools[i] as Vector4
			p_arr.append(pv)
			if pv.w > 0.01:
				any_on = 1.0
		else:
			p_arr.append(Vector4(0.0, 0.0, 10.0, 0.0))
		if i < cols.size() and cols[i] is Vector4:
			c_arr.append(cols[i] as Vector4)
		elif i < cols.size() and cols[i] is Color:
			var cc: Color = cols[i] as Color
			c_arr.append(Vector4(cc.r, cc.g, cc.b, cc.a))
		else:
			c_arr.append(Vector4(0.84, 0.92, 1.0, 0.0))
	_mat.set_shader_parameter("has_spot_pools", any_on)
	_mat.set_shader_parameter("spot_pools", p_arr)
	_mat.set_shader_parameter("spot_cols", c_arr)


func set_shore(tex: Texture2D, center: Vector2, size_val: float, is_reef_rgb: bool = true) -> void:
	if _mat == null or tex == null:
		return
	_mat.set_shader_parameter("shore_tex", tex)
	_mat.set_shader_parameter("shore_rect", Vector4(center.x, center.y, maxf(100.0, size_val), 1.0 if is_reef_rgb else 2.0))


func _process(_delta: float) -> void:
	if _water == null or not is_instance_valid(_water):
		return
	if not is_wanted(_kind):
		_hand_back()
		return
	var cam_chk: Camera3D = get_viewport().get_camera_3d()
	if _kind == "scarif" and cam_chk != null and cam_chk.global_position.y > 1100.0:
		if visible:
			visible = false
		if _sky != null and is_instance_valid(_sky):
			_sky.call("set_sea", -1.0e6, -1.0e6)
			_sky = null
		return
	_follow_camera()
	_follow_sky()
	_step_waves()
	if _waves.broken:
		_failed = true
		_hand_back()
		return
	if not _pictures:
		if _waves.lace_tex == null:
			return
		_mat.set_shader_parameter("sea_move", _waves.move_tex)
		_mat.set_shader_parameter("sea_slope", _waves.slope_tex)
		_mat.set_shader_parameter("foam_lace", _waves.lace_tex)
		_pictures = true
	if not visible:
		visible = true
		_water.call("set_open_sea", _table)


func _exit_tree() -> void:
	_hand_back()


# The older sea takes over again
func _hand_back() -> void:
	if not visible:
		return
	visible = false
	if _sky != null and is_instance_valid(_sky):
		_sky.call("set_sea", -1.0e6, -1.0e6)
	_sky = null
	if _water != null and is_instance_valid(_water):
		_water.call("set_open_sea", [])


func _step_waves() -> void:
	var now: float = float(_water.get("sim_time"))
	var paused: bool = get_tree() != null and get_tree().paused
	# Forward lightning glint on Kamino
	if _kind == "kamino" and _mat != null:
		var ltb_v: Variant = _water.get("_current_lt_boost")
		var ltp_v: Variant = _water.get("_current_lt_pos")
		if ltb_v is float or ltb_v is int:
			_mat.set_shader_parameter("lt_boost", float(ltb_v))
		if ltp_v is Vector3:
			_mat.set_shader_parameter("lt_pos", ltp_v as Vector3)

	if now == _time and _pictures:
		return
	var dt_raw: float = clampf(now - _time, 0.0, 0.25) if _time >= 0.0 else 0.0
	_values[20] = fposmod(now, _Waves.LOOP_SECONDS)
	_values[21] = dt_raw
	_time = now
	_waves.step(_values)
	var phases: Array[Vector4] = []
	for w: Array in _table:
		phases.append(Vector4(fposmod(float(w[6]) + float(w[4]) * now, TAU), float(w[5]), float(w[4]), 0.0))
	_mat.set_shader_parameter("swell_now", phases)
	_mat.set_shader_parameter("sea_time", now)

	if _wake != null and not _wake.broken and not paused:
		if _wake.has_pending() or _wake.active:
			_wake.step(_cam_xz, clampf(dt_raw, 0.0, _Wake.MAX_DT))
		if not _wake_bound and _wake.wake_tex != null:
			_mat.set_shader_parameter("wake_tex", _wake.wake_tex)
			_wake_bound = true
		_mat.set_shader_parameter("wake_win", Vector4(_wake.win_origin.x, _wake.win_origin.y, float(_Wake.SIZE), 1.0 if (_wake.active and _wake_bound) else 0.0))


# In a split screen every half has a camera of its own, which the shader then asks for. With one picture the mesh is
# moved from here, so that the engine knows how each point of it went across the screen.
func _follow_camera() -> void:
	var cam: Camera3D = get_viewport().get_camera_3d()
	_mat.set_shader_parameter("own_camera", cam == null)
	if cam != null:
		var at := Vector2(cam.global_position.x, cam.global_position.z)
		_cam_xz = at
		_mat.set_shader_parameter("focus", at)
		_mat.set_shader_parameter("centre", (at / CENTRE_STEP).round() * CENTRE_STEP)


func _follow_sky() -> void:
	var sky: Node3D = CinemaFX.get_sky_volumes()
	if sky != _sky:
		_sky = sky
		if sky != null:
			sky.call("set_sea", position.y, position.y + float(_sea["top"]))
	if sky != null and (_kind == "narkina_5" or _kind == "scarif"):
		var w_v: Variant = sky.call("get_weather")
		if w_v is Vector2:
			var q_rain: float = roundf(clampf((w_v as Vector2).y, 0.0, 1.0) * 64.0) / 64.0
			if not is_equal_approx(q_rain, _last_q_rain):
				_last_q_rain = q_rain
				_mat.set_shader_parameter("rain", q_rain)
				if _kind == "narkina_5":
					_mat.set_shader_parameter("ripples", lerpf(_base_ripples, 0.016, q_rain))
					_values[18] = lerpf(_base_wind_spd, 8.0, q_rain)
					var g_mul: float = lerpf(1.0, 1.25, q_rain)
					for gi in range(3):
						_values[12 + gi] = float(_base_gain[gi]) * g_mul
	var v: Dictionary = sky.call("get_sea_view") if sky != null else {}
	_mat.set_shader_parameter("dome_on", 0.0 if v.is_empty() else 1.0)
	if v.is_empty():
		_mat.set_shader_parameter("shade_at", Vector4.ZERO)
		return
	var at: Vector4 = v["at"]
	_mat.set_shader_parameter("dome", v["clouds"])
	_mat.set_shader_parameter("cloud_shade", v["shade"])
	_mat.set_shader_parameter("shade_at", Vector4(at.x, at.y, float(v["span"]), at.z - position.y))
	_mat.set_shader_parameter("shade_mean", at.w)
	_mat.set_shader_parameter("sun_dir", v["sun"])
	_mat.set_shader_parameter("sun_light", v["light"])


# Rings around the middle; at every seam the finer edge is folded onto the coarser one so that no gap opens
static func build_mesh() -> ArrayMesh:
	var points := PackedVector3Array()
	var index := PackedInt32Array()
	var n: int = RING_HALF * 2
	for ring in range(RINGS):
		var cell: float = float(1 << ring)
		var first: int = points.size()
		for z in range(n + 1):
			for x in range(n + 1):
				var gx: int = x - RING_HALF
				var gz: int = z - RING_HALF
				if absi(gx) == RING_HALF and (gz & 1) == 1:
					gz += 1
				if absi(gz) == RING_HALF and (gx & 1) == 1:
					gx += 1
				points.append(Vector3(float(gx) * cell, 0.0, float(gz) * cell))
		var hole: int = RING_HALF >> 1
		for z in range(n):
			for x in range(n):
				if ring > 0 and x >= RING_HALF - hole and x < RING_HALF + hole and z >= RING_HALF - hole and z < RING_HALF + hole:
					continue
				var i: int = first + z * (n + 1) + x
				if ((x + z) & 1) == 0:
					index.append_array([i, i + 1, i + n + 2, i, i + n + 2, i + n + 1])
				else:
					index.append_array([i, i + 1, i + n + 1, i + 1, i + n + 2, i + n + 1])
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_INDEX] = index
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh
