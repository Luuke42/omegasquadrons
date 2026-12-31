extends CompositorEffect

# Clouds, rain veils, blowing dust, light shafts and cloud shadows of the planet maps. A compute pass between the
# sky and the transparent objects walks through the air for a small picture, each frame for another pixel out of
# every group, and joins it with the frames before. sky_volumes.gd sets the values, sky_recipes.gd holds the weather
# of each map. Without clouds the effect only tells TAA how the sky moves, so that stars stay sharp in a turn.
# Forward+ on the desktop only, one view, no MSAA. Strictly 7-bit ASCII.

const CTX: StringName = &"SkyVolumes"
const T_CUR: StringName = &"cur"
const T_DIST: StringName = &"dist"
const T_SHADE: StringName = &"shade"
const T_NONE: StringName = &"none"
const T_HISTORY: Array[StringName] = [&"history_a", &"history_b"]

const PARAM_FLOATS: int = 160        # 40 rows of four values, see the #define lines of GLSL_HEAD
const SHADE_TEXELS: int = 512
const SHADE_SPAN: float = 12288.0    # metres covered by the shadow map
const FRAME_WRAP: int = 1152         # divisible by 4, 9 and 16
const DOME_TEXELS: int = 256
const DOME_MIPS: int = 9
const NO_SEA: float = -1.0e5         # below this height there is none

const GLSL_HEAD: String = """#version 450
layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;
layout(set = 0, binding = 0, std140) uniform Frame {
	mat4 INV_PROJ;
	mat4 CAM_XF;
	mat4 PREV_VP;
	vec4 P[40];
};
#define NOW P[0].x
#define HAZE_M P[0].y
#define MAX_DIST P[0].z
#define FRAME_NO P[0].w
#define SUN_DIR P[1].xyz
#define FLASH P[1].w
#define SUN_RAD P[2].xyz
#define SHADE_MEAN P[2].w
#define AMB_TOP P[3].xyz
#define SHAFT_K P[3].w
#define AMB_BOT P[4].xyz
#define SHAFT_H P[4].w
#define L_Y0 P[5].x
#define L_H P[5].y
#define L_COV P[5].z
#define L_TALL P[5].w
#define L_EXT P[6].x
#define L_SHAPE P[6].y
#define L_DETAIL P[6].z
#define L_ERODE P[6].w
#define WIND P[7].xy
#define L_SHEAR P[7].z
#define WEATHER_INV P[7].w
#define WIND_STEP P[8].xy
#define PREV_JITTER P[8].zw
#define HIGH_Y P[9].x
#define HIGH_COV P[9].y
#define HIGH_OPAC P[9].z
#define HIGH_INV P[9].w
#define DUST_Y P[10].x
#define DUST_H P[10].y
#define DUST_EXT P[10].z
#define DUST_INV P[10].w
#define DUST_COL P[11].xyz
#define DUST_NEAR P[11].w
#define DUST_WIND P[12].xy
#define DUST_COV P[12].z
#define RAIN P[12].w
#define CANYON P[13].x
#define CANYON_W P[13].y
#define RISE P[13].z
#define FLOOR P[13].w
#define EYE_POS P[14].xy
#define EYE_R P[14].z
#define EYE_K P[14].w
#define CLEAR_A P[15]
#define CLEAR_B P[16]
#define FLASH_POS P[17].xyz
#define FLASH_COL P[18].xyz
#define CLOUD_COL vec3(P[17].w, P[18].w, P[24].w)
#define STEPS P[19].x
#define FINE_M P[19].y
#define COARSE_M P[19].z
#define FINE_K P[19].w
#define LOW_SIZE ivec2(P[20].xy)
#define FULL_SIZE ivec2(P[20].zw)
#define RATIO int(P[21].x)
#define PHASE ivec2(P[21].yz)
#define HISTORY_OK P[21].w
#define JITTER P[22].xy
#define HAS_VELOCITY P[22].z
#define FRESH_K P[22].w
#define SHADE_C P[23].xy
#define SHADE_M P[23].z
#define SHADE_ROW P[23].w
#define SHADE_COL P[24].xyz
#define SEA_Y P[25].w         // height of the calm sea, far below everything on maps without one
#define SEA_TOP P[28].y       // up to here the water takes the shadows of the clouds into its own light
#define DOME_STEP P[26].w     // 4: every sixteenth texel of the mirrored sky, 1: all of them
#define FRONT_DIR P[27].xy
#define FRONT_OFF P[27].z
#define FRONT_INV P[27].w
#define FRONT_K P[28].x
#define LEAN_DIR P[28].zw
#define SHADE_TEXELS 512
#define DOME_TEXELS 256
#define FAR_M 60000.0      // stands for the sky
#define SHAFT_M 9000.0     // light shafts end here
#define CLOSE_M 160.0      // ships and cockpits nearer than this: the ray goes on behind them
"""

const GLSL_COMMON: String = """
float ign(vec2 px) {
	return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

float hg(float c, float g) {
	float g2 = g * g;
	return (1.0 - g2) / (12.566371 * pow(max(1e-4, 1.0 + g2 - 2.0 * g * c), 1.5));
}

float scene_distance(vec2 uv, float raw) {
	vec4 v = INV_PROJ * vec4(uv * 2.0 - 1.0, raw, 1.0);
	return length(v.xyz / v.w);
}

vec3 view_ray(vec2 uv) {
	vec4 v = INV_PROJ * vec4(uv * 2.0 - 1.0, 0.5, 1.0);
	return normalize(mat3(CAM_XF) * (v.xyz / v.w));
}
"""

const GLSL_CLOUD_BIND: String = """
layout(set = 0, binding = 1) uniform sampler2D weather_tex;
layout(set = 0, binding = 2) uniform sampler3D shape_tex;
layout(set = 0, binding = 3) uniform sampler3D detail_tex;
"""

const GLSL_CLOUDS: String = """
// A bank of weather on one side of the map: more cloud there, less on the other side
float front_at(vec2 g) {
	return FRONT_K * clamp((dot(g, FRONT_DIR) - FRONT_OFF) * FRONT_INV, -1.0, 1.0);
}

// How far inside a cloud a point lies: 0 = outside, 1 = deep inside. Weather map plus one 3D look-up.
float cloud_body(vec3 p, out float h) {
	h = (p.y - L_Y0) / L_H;
	if (h <= 0.0 || h >= 1.0) {
		return 0.0;
	}
	vec2 g = p.xz;
	float hole = 0.0;
	if (EYE_K > 0.0) {
		// Cyclone vortex: logarithmic spiral cloud arms winding tightly around a calm storm eye
		vec2 e = g - EYE_POS;
		float r = max(length(e), 60.0);
		float rn = r / max(EYE_R, 120.0);
		float pull = 1.0 - smoothstep(0.0, 4.8, rn);
		float a = (log(r) * 1.95 + 1.85 * pull / (0.65 + rn * 0.45)) * EYE_K - NOW * 0.034;
		vec2 rot_e = vec2(e.x * cos(a) - e.y * sin(a), e.x * sin(a) + e.y * cos(a));
		g = EYE_POS + rot_e;
		float ang_s = atan(rot_e.y, rot_e.x);
		float arm_band = (0.58 + 0.28 * sin(ang_s * 3.0 + 0.45) + 0.14 * sin(ang_s * 5.0 + 1.80)) * exp(-pow((rn - 1.45) / 1.35, 2.0));
		float eyewall = 0.52 * exp(-pow((rn - 1.02) / 0.28, 2.0));
		hole = (1.0 - smoothstep(EYE_R * 0.52, EYE_R * (1.02 + h * 0.65), r)) * 2.35 - (arm_band * 0.36 + eyewall * 0.42) * EYE_K;
	}
	vec2 q = g + WIND + LEAN_DIR * (h * h * L_SHEAR);
	vec4 w = textureLod(weather_tex, q * WEATHER_INV, 0.0);
	h = (h - w.a * 0.20) / (1.0 - w.a * 0.20);        // not all bases hang at the same height
	if (h <= 0.0) {
		return 0.0;
	}
	float c = (w.r - (1.0 - L_COV)) * 2.4 - hole + front_at(g);
	if (CANYON > 0.0) {
		// an open lane through towering walls
		float cx = sin(p.z * 0.00145 + 0.55) * 195.0 + cos(p.z * 0.00072) * 85.0;
		float off = abs(p.x - cx) / CANYON_W;
		c += CANYON * (smoothstep(0.8, 1.9, off) * 0.75 * (1.0 - smoothstep(3.2, 5.0, off)) - (1.0 - smoothstep(0.35, 1.25, off)) * 1.6 * smoothstep(0.08, 0.30, h));
	}
	// wide soft rims, so that the bulges can break them up
	c = max(c, FLOOR - h * 1.9);                       // a sea of low cloud between the towers
	c -= 1.7 * (1.0 - smoothstep(CLEAR_A.w * 0.45, CLEAR_A.w * 1.45 + 1.0, length((p - CLEAR_A.xyz) * vec3(1.0, 2.2, 1.0))));
	c -= 1.7 * (1.0 - smoothstep(CLEAR_B.w * 0.45, CLEAR_B.w * 1.45 + 1.0, length((p - CLEAR_B.xyz) * vec3(1.0, 2.2, 1.0))));
	if (c <= 0.0) {
		return 0.0;
	}
	float tall = mix(0.30, 1.0, clamp(w.g * 0.9 + 0.1, 0.0, 1.0) * L_TALL + (1.0 - L_TALL) * 0.4);
	float t = h / tall;                               // height relative to the top of this cloud
	float dome = min(c, 1.15) - t * t * 1.16 - 0.02;  // narrows towards the top
	if (dome <= 0.0) {
		return 0.0;
	}
	float n = textureLod(shape_tex, vec3(q.x, p.y * 1.05 - NOW * RISE, q.y) * L_SHAPE, 0.0).r;
	float b = dome * 1.45 - (1.0 - n) * 0.78;
	return min(b, h * L_H * 0.0085 - (1.0 - n) * 0.50); // a flat base with ragged edges
}

// gap: how far outside the small bulges the point lies (0 = inside)
float cloud_density(vec3 p, bool fine, float t, out float h, out float body, out float gap) {
	body = cloud_body(p, h);
	gap = max(-body, 0.0);
	if (body <= 0.0) {
		return 0.0;
	}
	float d = body;
	if (fine) {
		vec3 q = vec3(p.x + WIND.x * 1.15, p.y - NOW * (3.0 + RISE), p.z + WIND.y * 1.15) * L_DETAIL;
		float e = textureLod(detail_tex, q, 0.0).r;
		float close = 1.0 - smoothstep(1500.0, 6000.0, t);
		if (close > 0.0) {
			e += (textureLod(detail_tex, q.zxy * 3.1, 0.0).r - 0.5) * 0.55 * close;
		}
		e = mix(1.0 - e, e, smoothstep(0.03, 0.20, h)); // torn wisps below, round bulges above
		d -= (1.0 - e) * L_ERODE * (1.0 - clamp(body * 1.3, 0.0, 1.0));
		body = mix(body, d, 0.6);                       // creases and light follow the small bulges too
	}
	gap = max(-d, 0.0);
	return clamp(d * mix(4.6, 14.5, smoothstep(0.08, 0.42, h)), 0.0, 1.0); // crisp cauliflower crown on top, soft wisps below
}

// Blowing dust, snow or ground fog: soft, so few steps are enough
float dust_density(vec3 p, out float h) {
	h = (p.y - DUST_Y) / DUST_H;
	if (h >= 1.0) {
		return 0.0;
	}
	vec3 q = vec3(p.x + DUST_WIND.x, p.y * 2.2, p.z + DUST_WIND.y) * DUST_INV;
	float n = textureLod(shape_tex, q, 0.0).r * 0.65 + textureLod(detail_tex, q * 2.3 + vec3(0.0, h * 0.3, 0.0), 0.0).r * 0.35;
	float top = 1.0 - max(h, 0.0);
	return clamp((n - 1.0 + DUST_COV) * 2.2 + 0.12, 0.0, 1.0) * top * top;
}
"""

const GLSL_MARCH_BIND: String = """
layout(set = 0, binding = 4) uniform sampler2D shade_tex;
layout(set = 0, binding = 5) uniform sampler2D depth_tex;
layout(set = 0, binding = 6, rgba16f) uniform restrict writeonly image2D out_col;
layout(set = 0, binding = 7, rgba16f) uniform restrict writeonly image2D out_dist;
"""

const GLSL_SHADE_READ: String = """
// Sunlight that reaches p through the clouds (1 = all of it). The map is wrapped: a place keeps its texel.
float shade_at(vec3 p) {
	float up = L_Y0 - p.y;
	vec2 q = p.xz + SUN_DIR.xz * (up / max(SUN_DIR.y, 0.12));
	float s = textureLod(shade_tex, q / SHADE_M, 0.0).r;
	vec2 e = abs(q - SHADE_C) / (SHADE_M * 0.5);
	s = mix(s, SHADE_MEAN, smoothstep(0.82, 0.98, max(e.x, e.y)));
	return mix(s, 1.0, clamp(-up / L_H, 0.0, 1.0)); // the higher inside the layer, the less cloud is left above
}
"""

const GLSL_MARCH: String = """
// Optical depth from p towards the sun
float sun_tau(vec3 p) {
	const float st[5] = float[5](18.0, 40.0, 85.0, 180.0, 380.0);
	float tau = 0.0;
	float s = 0.0;
	float h;
	float b;
	float gap;
	for (int i = 0; i < 5; i++) {
		float len = st[i];
		vec3 q = p + SUN_DIR * (s + len * 0.5);
		tau += cloud_density(q, i < 2, 9000.0, h, b, gap) * len;
		s += len;
	}
	return tau * L_EXT;
}

// The way out of the cloud, measured on the bulges that are visible at this distance. dent: above 0 in creases, below 0
// on bulges.
vec3 cloud_normal(vec3 p, float t, float here, out float dent) {
	const vec2 k = vec2(1.0, -1.0);
	float e = 11.0 + t * 0.012;
	bool fine = t < 5000.0;
	float h;
	float gap;
	vec4 b;
	cloud_density(p + k.xyy * e, fine, t, h, b.x, gap);
	b.x -= gap;
	cloud_density(p + k.yyx * e, fine, t, h, b.y, gap);
	b.y -= gap;
	cloud_density(p + k.yxy * e, fine, t, h, b.z, gap);
	b.z -= gap;
	cloud_density(p + k.xxx * e, fine, t, h, b.w, gap);
	b.w -= gap;
	vec3 g = k.xyy * b.x + k.yyx * b.y + k.yxy * b.z + k.xxx * b.w;
	float l = length(g);
	dent = (dot(b, vec4(1.0)) - 4.0 * here) / max(l, 0.02);
	return l > 1e-4 ? -g / l : vec3(0.0, 1.0, 0.0);
}

// Light that leaves one point of the cloud towards the camera. n: way out of the cloud, open: 1 on bulges, less in creases
vec3 cloud_light(vec3 p, float cos_sun, float h, float body, vec3 n, float open) {
	float tau = sun_tau(p);
	// straight through and once scattered: glowing rims around the sun
	float ph = mix(hg(cos_sun, 0.80), hg(cos_sun, -0.20), 0.30) * exp(-tau) + hg(cos_sun, 0.42) * 0.45 * exp(-tau * 0.30);
	// scattered many times: sunlit cauliflower crowns contrast crisply against deep dark inter-billow clefts
	float side = clamp((dot(n, SUN_DIR) + 0.32) / 1.32, 0.0, 1.0);
	float many = mix(0.08, 0.54, side) * mix(0.32, 1.0, open) / (1.0 + tau * 0.13);
	float above = clamp(1.0 - body * 0.85, 0.12, 1.0) * open;
	vec3 amb = AMB_TOP * ((0.5 + 0.5 * n.y) * smoothstep(-0.10, 0.70, h) * above) + AMB_BOT * ((0.5 - 0.5 * n.y) * (1.0 - 0.6 * h) * mix(0.50, 1.0, open));
	vec3 l = SUN_RAD * (ph * 2.6 + many) + amb;
	if (FLASH > 0.0) {
		vec3 f = p - FLASH_POS;
		l += FLASH_COL * (FLASH / (1.0 + dot(f, f) * 0.0000065));
	}
	return l * CLOUD_COL;
}

// Cuts a ray to the part below a height. False when nothing is left.
bool below_top(vec3 ro, vec3 rd, float top_y, inout float t0, inout float t1) {
	if (abs(rd.y) > 1e-4) {
		float tt = (top_y - ro.y) / rd.y;
		if (ro.y > top_y) {
			if (rd.y > 0.0) {
				return false;
			}
			t0 = max(t0, tt);
		} else if (rd.y > 0.0) {
			t1 = min(t1, tt);
		}
	} else if (ro.y > top_y) {
		return false;
	}
	return t1 > t0;
}

vec4 march_dust(vec3 ro, vec3 rd, float limit, float jitter, inout float wsum, inout float dsum, inout float front) {
	float t0 = DUST_NEAR;
	float t1 = min(limit, 5200.0);
	if (!below_top(ro, rd, DUST_Y + DUST_H, t0, t1)) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	float cos_sun = dot(rd, SUN_DIR);
	vec3 sun_l = DUST_COL * SUN_RAD * ((hg(cos_sun, 0.62) * 0.75 + 0.02) * 2.2);
	vec3 sky_l = DUST_COL * (AMB_TOP * 0.55 + AMB_BOT * 0.35);
	vec3 col = vec3(0.0);
	float tr = 1.0;
	const int N = 12;
	float span = t1 - t0;
	float last = 0.0;
	for (int i = 0; i < N; i++) {
		float u = (float(i) + jitter) / float(N);
		float s1 = (float(i) + 1.0) / float(N);
		float edge = span * s1 * s1;
		float len = edge - last;
		last = edge;
		float t = t0 + span * u * u;                     // short steps close to the camera
		float h;
		vec3 p = ro + rd * t;
		float d = dust_density(p, h) * smoothstep(DUST_NEAR, DUST_NEAR * 2.6 + 1.0, t);
		if (d <= 0.0) {
			continue;
		}
		float st = exp(-d * DUST_EXT * len);
		float k = tr * (1.0 - st);
		col += (sun_l * mix(1.0, shade_at(p), min(SHAFT_K, 1.0)) + sky_l) * mix(0.62, 1.12, clamp(h, 0.0, 1.0)) * k;
		dsum += t * k;
		wsum += k;
		front = min(front, t);
		tr *= st;
	}
	return vec4(col, tr);
}

// Rain below the thickest parts of the clouds: grey streaks that lean with the wind. Drops close by are particles.
vec4 march_rain(vec3 ro, vec3 rd, float limit, float jitter, inout float wsum, inout float dsum, inout float front) {
	float t0 = 220.0;
	float t1 = min(limit, 9000.0);
	if (!below_top(ro, rd, L_Y0 + L_H * 0.08, t0, t1)) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	float cos_sun = dot(rd, SUN_DIR);
	vec3 sun_l = SUN_RAD * (hg(cos_sun, 0.72) * 1.6 + 0.01);
	vec3 sky_l = AMB_TOP * 0.30 + AMB_BOT * 0.55;
	vec3 col = vec3(0.0);
	float tr = 1.0;
	const int N = 10;
	float span = t1 - t0;
	float last = 0.0;
	for (int i = 0; i < N; i++) {
		float u = (float(i) + jitter) / float(N);
		float s1 = (float(i) + 1.0) / float(N);
		float edge = span * s1 * s1;
		float len = edge - last;
		last = edge;
		float t = t0 + span * u * u;
		vec3 p = ro + rd * t;
		vec2 q = p.xz + WIND - LEAN_DIR * (max(L_Y0 - p.y, 0.0) * 0.28);
		float d = smoothstep(1.02 - L_COV, 1.45 - L_COV, textureLod(weather_tex, q * WEATHER_INV, 0.0).r + front_at(p.xz) / 2.4);
		d *= 0.45 + textureLod(detail_tex, vec3(q.x, (p.y + NOW * 110.0) * 0.05, q.y) * 0.0021, 0.0).r;
		if (d <= 0.01) {
			continue;
		}
		float st = exp(-d * RAIN * len);
		float k = tr * (1.0 - st);
		col += (sun_l * shade_at(p) + sky_l) * k; // most of it falls in the shadow of its own cloud
		dsum += t * k;
		wsum += k;
		front = min(front, t);
		tr *= st;
	}
	return vec4(col, tr);
}

// rgb = light of the clouds, a = share of the background that stays visible. The walk only collects density; the light
// is worked out afterwards at two places, one near the surface and one deeper: that keeps all rays in step.
vec4 march_cloud(vec3 ro, vec3 rd, float limit, float jitter, float jitter2, inout float wsum, inout float dsum, inout float front, float shade) {
	float t1 = min(MAX_DIST, limit);
	float inv = 1.0 / (abs(rd.y) > 1e-4 ? rd.y : 1e-4);
	float ta = (L_Y0 - ro.y) * inv;
	float tb = (L_Y0 + L_H - ro.y) * inv;
	float t0 = max(0.0, min(ta, tb));
	t1 = min(t1, max(ta, tb));
	if (t1 <= t0) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	int n = int(STEPS);
	float t = t0 + jitter * min(COARSE_M + t0 * 0.03, (t1 - t0) * 0.2);
	float seen = t0;                                     // no cloud up to here
	float hit = t0;
	float len = 0.0;
	float d_before = 0.0;
	float tr = 1.0;
	float w2 = 0.0;
	float d2 = 0.0;
	float at_a = -1.0;                                   // where a fifth of the view is gone
	float at_b = -1.0;                                   // where two thirds are gone
	int state = 0;                                       // 0: look for a cloud, 1, 2: halve the way to it, 3: inside, 4..6: leaving
	float h;
	float body;
	float gap;
	for (int i = 0; i < n; i++) {
		if (t >= t1 || tr < 0.02) {
			break;
		}
		vec3 p = ro + rd * t;
		float d = cloud_density(p, state > 2 && t < 6500.0, t, h, body, gap);
		float rest = (t1 - t) / float(n - i);
		if (state < 3) {
			if (body > 0.0) {
				hit = t;
				state++;
			} else {
				seen = t;
				state += state > 0 ? 1 : 0;
			}
			if (state == 0) {
				t += max(COARSE_M + t * 0.03, rest);
			} else if (state < 3) {
				t = 0.5 * (seen + hit);
			} else {
				len = min(hit - seen, FINE_M + seen * FINE_K) * jitter2;
				t = seen + len;
				d_before = 0.0;
			}
			continue;
		}
		float fine = FINE_M + t * FINE_K;
		float mean_d = 0.5 * (d + d_before);
		d_before = d;
		if (mean_d > 0.0) {
			float before = tr;
			tr *= exp(-mean_d * L_EXT * len);
			float k = before - tr;
			d2 += t * k;
			w2 += k;
			front = min(front, t);
			// the places in between two steps, otherwise the light would flicker with the step length
			float fall = 1.0 / max(log(before / tr), 1e-4);
			at_a = at_a < 0.0 && tr < 0.80 ? t - len * (1.0 - log(before / 0.80) * fall) : at_a;
			at_b = at_b < 0.0 && tr < 0.34 ? t - len * (1.0 - log(before / 0.34) * fall) : at_b;
			state = 3;
			len = fine * mix(2.0, 1.0, clamp(d * 3.0, 0.0, 1.0));
		} else if (body <= 0.0) {
			state = state > 5 ? 0 : state + 1;
			seen = t;
			len = fine * 2.0;
		} else {
			state = 3;
			len = clamp(gap * 130.0, fine, fine * 6.0);    // the small bulges begin further in
		}
		if (i * 4 > n * 3) {
			// when the steps run short the rest of the way is covered in longer ones, so no ray ends in mid-air
			len = max(len, rest * 0.5);
		}
		t += len;
	}
	if (w2 <= 0.004) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	float mean_t = d2 / w2;
	at_a = at_a < 0.0 ? mean_t : at_a;
	at_b = at_b < 0.0 ? max(at_a, mean_t) : at_b;
	float cos_sun = dot(rd, SUN_DIR);
	vec3 pa = ro + rd * at_a;
	float dent;
	cloud_density(pa, at_a < 6500.0, at_a, h, body, gap);
	vec3 normal = cloud_normal(pa, at_a, body - gap, dent);
	float open = clamp(0.85 - dent * 1.1, 0.25, 1.0);
	vec3 light_a = cloud_light(pa, cos_sun, h, body, normal, open);
	vec3 light_b = light_a;
	if (tr < 0.6 && at_b > at_a) {
		vec3 pb = ro + rd * at_b;
		cloud_density(pb, false, at_b, h, body, gap);
		light_b = cloud_light(pb, cos_sun, h, body, normal, open);
	}
	float shade_a = min(1.0 - tr, 0.45);
	vec3 col = light_a * shade_a + light_b * (1.0 - tr - shade_a);
	dsum += d2 * shade;
	wsum += w2 * shade;
	// thin out over the last kilometres instead of ending at a line
	float far_k = 1.0 - smoothstep(MAX_DIST * 0.72, MAX_DIST, mean_t);
	return vec4(col * far_k, mix(1.0, tr < 0.03 ? 0.0 : tr, far_k));
}

// Thin high clouds, two look-ups
vec4 high_sheet(vec3 ro, vec3 rd) {
	if (HIGH_OPAC <= 0.0 || rd.y < 0.015) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	float t = (HIGH_Y - ro.y) / rd.y;
	if (t < 0.0) {
		return vec4(0.0, 0.0, 0.0, 1.0);
	}
	vec2 q = (ro.xz + rd.xz * t + WIND * 0.55) * HIGH_INV;
	vec4 a = textureLod(weather_tex, q, 0.0);
	vec4 b = textureLod(weather_tex, q * vec2(3.1, 5.3) + a.ba * 0.05, 0.0);
	float d = smoothstep(1.0 - HIGH_COV, 1.35 - HIGH_COV * 0.55, a.b * 0.72 + b.b * 0.42);
	d *= d * HIGH_OPAC * smoothstep(0.015, 0.14, rd.y);
	float c = dot(rd, SUN_DIR);
	vec3 l = SUN_RAD * (mix(hg(c, 0.72), hg(c, 0.0), 0.45) * 5.2) + AMB_TOP * 0.55;
	return vec4(l * d, 1.0 - d);
}

// Share of the light in the air along the way that clouds take away: what is missing shows as beams
float shafts(vec3 ro, vec3 rd, float limit, float jitter) {
	float path = min(limit, SHAFT_M);
	float t0 = 0.0;
	if (SHAFT_K <= 0.0 || !below_top(ro, rd, L_Y0 + L_H * 0.2, t0, path)) {
		return 0.0;
	}
	const int N = 12;
	float s = 0.0;
	float last = t0;
	for (int i = 0; i < N; i++) {
		float u = (float(i) + jitter) / float(N);
		float s1 = (float(i) + 1.0) / float(N);
		float edge = mix(t0, path, s1 * s1);
		float t = mix(t0, path, u * u);
		s += (1.0 - shade_at(ro + rd * t)) * exp(-t * SHAFT_H) * (edge - last) * SHAFT_H;
		last = edge;
	}
	return s;
}

// One pixel of the small picture. It lies exactly on one pixel of the full picture; which one changes every frame.
void march_pixel(ivec2 id, out vec4 o_col, out vec4 o_dist) {
	ivec2 px = min(id * RATIO + PHASE, FULL_SIZE - 1);
	vec2 size = vec2(FULL_SIZE);
	vec3 rd = view_ray((vec2(px) + 0.5) / size);
	vec3 ro = CAM_XF[3].xyz;
	// A ray ends at the first solid thing. It goes on behind the rim of a ship close to the camera, so that the ship
	// leaves no trail, and it has nothing to do in the middle of such a ship.
	float raw = texelFetch(depth_tex, px, 0).r;
	float limit = raw <= 1e-7 ? 1e6 : scene_distance((vec2(px) + 0.5) / size, raw);
	if (limit < CLOSE_M) {
		bool rim = false;
		for (int i = 0; i < 9 && !rim; i++) {
			ivec2 q = clamp(px + ivec2(i % 3 - 1, i / 3 - 1) * 14, ivec2(0), FULL_SIZE - 1);
			raw = texelFetch(depth_tex, q, 0).r;
			rim = raw <= 1e-7 || scene_distance((vec2(q) + 0.5) / size, raw) >= CLOSE_M;
		}
		if (!rim) {
			o_col = vec4(0.0, 0.0, 0.0, 1.0);
			o_dist = vec4(FAR_M, FAR_M, 0.0, FAR_M);
			return;
		}
		limit = 1e6;
	}
	// every full pixel walks through its own well spread sequence, one step each time its turn comes round
	float turn = floor(FRAME_NO / float(RATIO * RATIO));
	float j = fract(ign(vec2(px)) + turn * 0.61803399);
	float j2 = fract(ign(vec2(px) + 37.0) + turn * 0.75487767);
	float wsum = 0.0;
	float dsum = 0.0;
	float front = FAR_M;
	vec4 c = vec4(0.0, 0.0, 0.0, 1.0);
	bool below = ro.y < L_Y0 + 40.0;
	for (int i = 0; i < 3; i++) {
		// seen from below: dust, rain, clouds; seen from above the other way round
		int what = below ? i : 2 - i;
		if (c.a < 0.02) {
			break;
		}
		vec4 m = vec4(0.0, 0.0, 0.0, 1.0);
		if (what == 0 && DUST_EXT > 0.0) {
			m = march_dust(ro, rd, limit, j, wsum, dsum, front);
		} else if (what == 1 && RAIN > 0.0) {
			m = march_rain(ro, rd, limit, j, wsum, dsum, front);
		} else if (what == 2 && L_EXT > 0.0) {
			m = march_cloud(ro, rd, limit, j, j2, wsum, dsum, front, c.a);
		}
		c = vec4(c.rgb + m.rgb * c.a, c.a * m.a);
	}
	if (limit > 9e5 && c.a > 0.02) {
		vec4 m = high_sheet(ro, rd);
		c = vec4(c.rgb + m.rgb * c.a, c.a * m.a);
		float k = (1.0 - m.a) * 0.02;
		dsum += MAX_DIST * 1.5 * k;
		wsum += k;
	}
	o_col = min(c, vec4(200.0));
	o_dist = vec4(wsum > 0.0 ? dsum / wsum : FAR_M, front, shafts(ro, rd, limit, j), min(limit, FAR_M));
}
"""

const GLSL_MARCH_MAIN: String = """
void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	if (any(greaterThanEqual(id, LOW_SIZE))) {
		return;
	}
	vec4 c;
	vec4 d;
	march_pixel(id, c, d);
	imageStore(out_col, id, c);
	imageStore(out_dist, id, d);
}
"""

const GLSL_SHADE_MAKE: String = """
// One texel of the shadow map: the clouds above one place, looked at along the light
float shade_texel(ivec2 id) {
	vec2 at = (vec2(id) + 0.5) * (SHADE_M / float(SHADE_TEXELS));
	vec2 q = SHADE_C + mod(at - SHADE_C + SHADE_M * 0.5, SHADE_M) - SHADE_M * 0.5;
	vec3 dir = SUN_DIR / max(SUN_DIR.y, 0.12);
	const int N = 10;
	float tau = 0.0;
	float h;
	for (int i = 0; i < N; i++) {
		vec3 p = vec3(q.x, L_Y0, q.y) + dir * ((float(i) + 0.5) / float(N) * L_H);
		tau += clamp(cloud_body(p, h) * 5.0, 0.0, 1.0);
	}
	return exp(-tau * L_H / float(N) * length(dir) * L_EXT * 0.35);
}
"""

const GLSL_SHADE_MAIN: String = """
layout(set = 0, binding = 4, r16f) uniform restrict writeonly image2D out_shade;

void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	if (SHADE_ROW >= 0.0) {
		id.y = id.y * 4 + int(SHADE_ROW);    // a quarter of the rows each frame
	}
	if (id.y < SHADE_TEXELS) {
		imageStore(out_shade, id, vec4(shade_texel(id), 0.0, 0.0, 0.0));
	}
}
"""

const GLSL_RESOLVE_BIND: String = """
layout(set = 0, binding = 1) uniform sampler2D cur_tex;
layout(set = 0, binding = 2) uniform sampler2D dist_tex;
layout(set = 0, binding = 3) uniform sampler2D history_tex;
layout(set = 0, binding = 4) uniform sampler2D shade_tex;
layout(set = 0, binding = 5) uniform sampler2D depth_tex;
layout(set = 0, binding = 6, rgba16f) uniform restrict image2D scene_img;
layout(set = 0, binding = 7, rgba16f) uniform restrict writeonly image2D out_history;
layout(set = 0, binding = 8, rg16f) uniform restrict writeonly image2D out_velocity;
"""

const GLSL_RESOLVE: String = """
vec3 squash(vec3 c) {
	return c / (1.0 + max(c.r, max(c.g, c.b)));
}

vec3 unsquash(vec3 c) {
	return c / max(1.0 - max(c.r, max(c.g, c.b)), 0.004);
}

vec4 history_sharp(vec2 uv, vec2 size) {
	// Catmull-Rom with five bilinear reads: plain bilinear reads would soften the clouds a little more every frame
	vec2 s = uv * size;
	vec2 c = floor(s - 0.5) + 0.5;
	vec2 f = s - c;
	vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
	vec2 w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
	vec2 w2 = f * (0.5 + f * (2.0 - 1.5 * f));
	vec2 w3 = f * f * (-0.5 + 0.5 * f);
	vec2 w12 = w1 + w2;
	vec2 t0 = (c - 1.0) / size;
	vec2 t12 = (c + w2 / w12) / size;
	vec2 t3 = (c + 2.0) / size;
	vec4 r = textureLod(history_tex, vec2(t12.x, t0.y), 0.0) * (w12.x * w0.y);
	r += textureLod(history_tex, vec2(t0.x, t12.y), 0.0) * (w0.x * w12.y);
	r += textureLod(history_tex, t12, 0.0) * (w12.x * w12.y);
	r += textureLod(history_tex, vec2(t3.x, t12.y), 0.0) * (w3.x * w12.y);
	r += textureLod(history_tex, vec2(t12.x, t3.y), 0.0) * (w12.x * w3.y);
	float w = w12.x * w0.y + w0.x * w12.y + w12.x * w12.y + w3.x * w12.y + w12.x * w3.y;
	return max(r / w, vec4(0.0));
}

// One pixel of the full picture: joins the small picture with the frames before and lays the clouds over the scene.
void resolve_pixel(ivec2 px, vec4 scene, out vec4 o_history, out vec4 o_scene, out vec4 o_velocity) {
	vec2 size = vec2(FULL_SIZE);
	vec2 uv_j = (vec2(px) + 0.5) / size;
	vec2 uv = uv_j - JITTER * 0.5;
	vec2 low = vec2(px - PHASE) / float(RATIO);
	ivec2 li = ivec2(floor(low + 0.5));
	ivec2 lmax = LOW_SIZE - 1;

	float raw = texelFetch(depth_tex, px, 0).r;
	bool sky = raw <= 1e-7;
	float z = sky ? 1e6 : scene_distance(uv_j, raw);
	float own = z < CLOSE_M ? FAR_M : min(z, FAR_M);     // how far a ray through this pixel walks

	// Only rays that ended about as far away say something about this pixel: air in front of a mountain is not the air
	// that goes on beside it.
	vec4 cur = vec4(0.0);
	vec4 m1 = vec4(0.0);
	vec4 m2 = vec4(0.0);
	vec4 dist = vec4(FAR_M);
	float near_d = FAR_M;
	float near_any = FAR_M;
	float beam = 0.0;
	float reach = 0.0;
	float w_cur = 0.0;
	float w_all = 0.0;
	float best = 0.0;
	for (int i = 0; i < 9; i++) {
		ivec2 q = li + ivec2(i % 3 - 1, i / 3 - 1);
		vec2 off = abs(vec2(q) - low);
		q = clamp(q, ivec2(0), lmax);
		vec4 c = texelFetch(cur_tex, q, 0);
		c.rgb = squash(c.rgb);
		vec4 e = texelFetch(dist_tex, q, 0);
		float same = max(exp2(-9.0 * abs(log2(e.a / own))), 1e-5);
		float w = (max(1.0 - off.x, 0.0) * max(1.0 - off.y, 0.0) + 0.002) * same;
		cur += c * w;
		reach += e.a * w;
		w_cur += w;
		m1 += c * same;
		m2 += c * c * same;
		beam += e.b * same;
		w_all += same;
		near_any = min(near_any, e.r);
		if (same > 0.25) {
			near_d = min(near_d, e.r);
		}
		if (w > best) {
			best = w;
			dist = e;
		}
	}
	cur /= w_cur;
	reach /= w_cur;
	m1 /= w_all;
	beam /= w_all;
	near_d = w_all < 0.25 ? near_any : near_d;
	vec4 dev = sqrt(max(m2 / w_all - m1 * m1, vec4(0.0))) * 1.6 + 0.004 + 0.03 * max(1.0 - w_all * 0.34, 0.0);

	vec3 rd = view_ray(uv_j);
	float d = min(near_d, FAR_M);
	vec4 back = d < FAR_M * 0.98 ? PREV_VP * vec4(CAM_XF[3].xyz + rd * d + vec3(WIND_STEP.x, 0.0, WIND_STEP.y), 1.0) : PREV_VP * vec4(rd, 0.0);
	vec2 prev_uv = back.xy / max(back.w, 1e-5) * 0.5 + 0.5;
	bool ok = HISTORY_OK > 0.5 && back.w > 0.0 && all(greaterThan(prev_uv, vec2(0.0))) && all(lessThan(prev_uv, vec2(1.0)));

	vec4 c = cur;
	if (ok) {
		vec4 old = history_sharp(prev_uv + PREV_JITTER * 0.5, size);
		old.rgb = squash(old.rgb);
		old = clamp(old, m1 - dev, m1 + dev);
		bool fresh = all(equal(px - (px / RATIO) * RATIO, PHASE));
		c = mix(old, cur, fresh ? FRESH_K : FRESH_K * 0.14);
	}
	c.rgb = unsquash(c.rgb);
	c = clamp(c, vec4(0.0), vec4(200.0, 200.0, 200.0, 1.0));
	o_history = c;

	float k = 1.0;                                       // share of the clouds that lies in front of this pixel
	if (!sky) {
		// the rays around this pixel went on behind it: a guess has to do
		float passed = smoothstep(1.1, 1.5, reach / z);
		k = mix(1.0, clamp((z - dist.g) / max(2.0 * (dist.r - dist.g), 25.0), 0.0, 1.0), passed);
		beam *= mix(1.0, clamp(z / min(reach, SHAFT_M), 0.0, 1.0), passed);
		if (SHADE_COL.r < 0.999) {
			// clouds throw shadows on land, sea and ships; haze in between hides them far away
			vec3 at = CAM_XF[3].xyz + rd * z;
			float s = at.y > SEA_TOP ? shade_at(at) : 1.0;
			scene.rgb *= mix(vec3(1.0), mix(SHADE_COL, vec3(1.0), s), exp(-z / HAZE_M));
		}
	}
	vec3 rgb = c.rgb;
	float tr = c.a;
	if (k < 1.0) {
		float part = 1.0 - pow(max(tr, 0.002), k);
		rgb *= part / max(1.0 - tr, 0.002);
		tr = 1.0 - part;
	}
	// far clouds take on the colour of the air in front of them, which is what the sky behind them shows
	float air = d < FAR_M * 0.98 ? 1.0 - exp(-d / HAZE_M) : 0.0;
	float most = max(AMB_TOP.r, max(AMB_TOP.g, AMB_TOP.b)) * 2.2 + 0.02;
	vec3 veil = scene.rgb * min(1.0, most / max(max(scene.r, max(scene.g, scene.b)), 1e-4));
	vec3 lit = scene.rgb * tr + mix(rgb, veil * (1.0 - tr), air);
	float sunward = 0.35 + 0.65 * pow(max(dot(rd, SUN_DIR), 0.0), 5.0);
	lit *= 1.0 - min(beam * SHAFT_K * sunward, 0.65);
	o_scene = vec4(lit, scene.a);
	o_velocity = vec4(prev_uv - uv, sky || (1.0 - tr) > 0.5 ? 1.0 : 0.0, 0.0);
}
"""

const GLSL_RESOLVE_MAIN: String = """
void main() {
	ivec2 px = ivec2(gl_GlobalInvocationID.xy);
	if (any(greaterThanEqual(px, FULL_SIZE))) {
		return;
	}
	vec4 history;
	vec4 scene;
	vec4 velocity;
	resolve_pixel(px, imageLoad(scene_img, px), history, scene, velocity);
	imageStore(out_history, px, history);
	imageStore(scene_img, px, scene);
	if (HAS_VELOCITY > 0.5 && velocity.z > 0.5) {
		imageStore(out_velocity, px, vec4(velocity.xy, 0.0, 0.0));
	}
}
"""

const GLSL_VELOCITY: String = """
layout(set = 0, binding = 5) uniform sampler2D depth_tex;
layout(set = 0, binding = 8, rg16f) uniform restrict writeonly image2D out_velocity;

// The sky is infinitely far away, only the turn of the camera moves it
void main() {
	ivec2 px = ivec2(gl_GlobalInvocationID.xy);
	if (any(greaterThanEqual(px, FULL_SIZE)) || texelFetch(depth_tex, px, 0).r > 1e-7) {
		return;
	}
	vec2 uv = (vec2(px) + 0.5) / vec2(FULL_SIZE);
	vec4 back = PREV_VP * vec4(view_ray(uv), 0.0);
	if (back.w > 1e-5) {
		imageStore(out_velocity, px, vec4(back.xy / back.w * 0.5 + 0.5 - (uv - JITTER * 0.5), 0.0, 0.0));
	}
}
"""

const GLSL_PROBE: String = """
layout(set = 0, binding = 4, std430) restrict writeonly buffer Probe {
	vec4 result[2];
};

// How much cloud and dust there is at the ship and at the camera
void main() {
	if (gl_GlobalInvocationID.x > 1u || gl_GlobalInvocationID.y > 0u) {
		return;
	}
	int i = int(gl_GlobalInvocationID.x);
	vec3 p = P[25 + i].xyz;
	float h;
	float body;
	float gap;
	float c = L_EXT > 0.0 ? cloud_density(p, true, 0.0, h, body, gap) : 0.0;
	float d = DUST_EXT > 0.0 ? dust_density(p, h) : 0.0;
	result[i] = vec4(c, d, 0.0, 0.0);
}
"""

# What the sea mirrors: the clouds in all directions above the horizon, seen from the water below the camera. The square
# holds the half sphere like an unfolded octahedron, its edge is the horizon. Alpha is the share of the sky behind.
const GLSL_DOME: String = """
layout(set = 0, binding = 4) uniform sampler2D shade_tex;
layout(set = 0, binding = 6, rgba16f) uniform restrict image2D dome_img;
#define depth_tex weather_tex // only march_pixel() reads it, which does not run here
"""

const GLSL_DOME_MAIN: String = """
void main() {
	int wide = int(DOME_STEP);
	int turn = int(FRAME_NO) & 15;
	int k = ((turn & 3) << 2) | (turn >> 2);
	ivec2 id = ivec2(gl_GlobalInvocationID.xy) * wide + (wide > 1 ? ivec2((k & 3) ^ ((k >> 2) & 1), k >> 2) : ivec2(0));
	if (any(greaterThanEqual(id, ivec2(DOME_TEXELS)))) {
		return;
	}
	vec2 q = (vec2(id) + 0.5) / float(DOME_TEXELS) * 2.0 - 1.0;
	vec2 v = vec2(q.x + q.y, q.x - q.y) * 0.5;
	vec3 rd = normalize(vec3(v.x, max(1.0 - abs(v.x) - abs(v.y), 0.004), v.y));
	vec3 ro = vec3(CAM_XF[3].x, SEA_Y + 2.0, CAM_XF[3].z);
	float j = ign(vec2(id));
	float j2 = ign(vec2(id) + 37.0);
	float wsum = 0.0;
	float dsum = 0.0;
	float front = FAR_M;
	vec4 c = vec4(0.0, 0.0, 0.0, 1.0);
	if (RAIN > 0.0) {
		c = march_rain(ro, rd, 1e6, j, wsum, dsum, front);
	}
	if (L_EXT > 0.0 && c.a > 0.02) {
		vec4 m = march_cloud(ro, rd, 1e6, j, j2, wsum, dsum, front, c.a);
		c = vec4(c.rgb + m.rgb * c.a, c.a * m.a);
	}
	if (c.a > 0.02) {
		vec4 m = high_sheet(ro, rd);
		c = vec4(c.rgb + m.rgb * c.a, c.a * m.a);
	}
	// far clouds fade into the air in front of them, as in the picture itself
	float air = wsum > 0.0 ? 1.0 - exp(-dsum / wsum / HAZE_M) : 0.0;
	c = vec4(min(c.rgb, vec3(60.0)) * (1.0 - air), mix(c.a, 1.0, air));
	imageStore(dome_img, id, wide > 1 ? mix(imageLoad(dome_img, id), c, 0.6) : c);
}
"""

# Averages of 2 x 2 texels, four levels in one go: a rough sea mirrors a blurred sky
const GLSL_DOME_MIPS: String = """#version 450
layout(local_size_x = 16, local_size_y = 16) in;
layout(set = 0, binding = 0, rgba16f) uniform restrict readonly image2D from_img;
layout(set = 0, binding = 1, rgba16f) uniform restrict writeonly image2D to_a;
layout(set = 0, binding = 2, rgba16f) uniform restrict writeonly image2D to_b;
layout(set = 0, binding = 3, rgba16f) uniform restrict writeonly image2D to_c;
layout(set = 0, binding = 4, rgba16f) uniform restrict writeonly image2D to_d;

shared vec4 part[256];

void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	uint x = gl_LocalInvocationID.x;
	uint y = gl_LocalInvocationID.y;
	part[y * 16u + x] = imageLoad(from_img, id);
	for (int n = 1; n <= 4; n++) {
		barrier();
		uint wide = 1u << uint(n);
		uint h = wide >> 1u;
		if (x % wide == 0u && y % wide == 0u) {
			vec4 v = 0.25 * (part[y * 16u + x] + part[y * 16u + x + h] + part[(y + h) * 16u + x] + part[(y + h) * 16u + x + h]);
			part[y * 16u + x] = v;
			if (n == 1) {
				imageStore(to_a, id >> 1, v);
			} else if (n == 2) {
				imageStore(to_b, id >> 2, v);
			} else if (n == 3) {
				imageStore(to_c, id >> 3, v);
			} else {
				imageStore(to_d, id >> 4, v);
			}
		}
	}
}
"""

const GLSL_BAKE3D_HEAD: String = """#version 450
layout(local_size_x = 8, local_size_y = 8, local_size_z = 8) in;
layout(set = 0, binding = 0, r8) uniform restrict writeonly image3D out_tex;
layout(push_constant, std430) uniform Push {
	int size;
	int mode;
	int pad0;
	int pad1;
};

"""

const GLSL_BAKE2D_HEAD: String = """#version 450
layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;
layout(set = 0, binding = 0, rgba8) uniform restrict writeonly image2D out_tex;
layout(push_constant, std430) uniform Push {
	int size;
	int mode;
	int pad0;
	int pad1;
};

"""

const GLSL_NOISE: String = """uvec3 pcg3(uvec3 v) {
	v = v * 1664525u + 1013904223u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	v ^= v >> 16u;
	v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
	return v;
}

vec3 hash3(ivec3 c, int per, int seed) {
	c = (c + per * 4) % per;
	return vec3(pcg3(uvec3(c) + uvec3(uint(seed) * 71u + 13u, uint(seed) * 113u + 5u, uint(seed) * 37u + 3u))) * (1.0 / 4294967295.0);
}

float gnoise(vec3 x, int per, int seed) {
	vec3 fl = floor(x);
	ivec3 i = ivec3(fl);
	vec3 f = x - fl;
	vec3 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	float r[8];
	for (int k = 0; k < 8; k++) {
		ivec3 o = ivec3(k & 1, (k >> 1) & 1, (k >> 2) & 1);
		vec3 g = hash3(i + o, per, seed) * 2.0 - 1.0;
		r[k] = dot(g, f - vec3(o));
	}
	vec4 a = mix(vec4(r[0], r[2], r[4], r[6]), vec4(r[1], r[3], r[5], r[7]), u.x);
	vec2 b = mix(a.xz, a.yw, u.y);
	return mix(b.x, b.y, u.z);
}

// 1 at the cell centres, 0 at the borders: round bulges
float worley(vec3 x, int per, int seed) {
	vec3 fl = floor(x);
	ivec3 i = ivec3(fl);
	vec3 f = x - fl;
	float d = 1.0;
	for (int c = -1; c <= 1; c++) {
		for (int b = -1; b <= 1; b++) {
			for (int a = -1; a <= 1; a++) {
				vec3 o = vec3(float(a), float(b), float(c));
				vec3 r = o + hash3(i + ivec3(a, b, c), per, seed) - f;
				d = min(d, dot(r, r));
			}
		}
	}
	return 1.0 - sqrt(d);
}

float gfbm(vec3 p, int per, int oct, int seed) {
	float s = 0.0, a = 1.0, w = 0.0;
	for (int i = 0; i < oct; i++) {
		s += a * gnoise(p * float(per), per, seed + i);
		w += a;
		a *= 0.5;
		per *= 2;
	}
	return s / w;
}

float wfbm(vec3 p, int per, int seed) {
	return worley(p * float(per), per, seed) * 0.625 + worley(p * float(per * 2), per * 2, seed + 1) * 0.25 + worley(p * float(per * 4), per * 4, seed + 2) * 0.125;
}

float remap(float v, float a, float b, float c, float d) {
	return c + (v - a) * (d - c) / (b - a);
}

// True hemispherical cauliflower dome caps (sharp dark inter-dome creases, crisp round billows)
float cauliflower_dome(vec3 x, int per, int seed) {
	vec3 fl = floor(x);
	ivec3 i = ivec3(fl);
	vec3 f = x - fl;
	float best = 0.0;
	for (int c = -1; c <= 1; c++) {
		for (int b = -1; b <= 1; b++) {
			for (int a = -1; a <= 1; a++) {
				vec3 o = vec3(float(a), float(b), float(c));
				vec3 h = hash3(i + ivec3(a, b, c), per, seed);
				float rad = 0.68 + 0.34 * h.z;
				vec3 r = o + h - f;
				float sq = rad * rad - dot(r, r);
				if (sq > 0.0) {
					best = max(best, sqrt(sq) / rad);
				}
			}
		}
	}
	return best;
}

float cauliflower_fbm(vec3 p, int per, int seed) {
	// Nested 3-tier domes riding on parent dome crowns -> sculpted cumulus & storm-anvil billows
	float d0 = cauliflower_dome(p * float(per), per, seed);
	float d1 = cauliflower_dome(p * float(per * 2), per * 2, seed + 3);
	float d2 = cauliflower_dome(p * float(per * 4), per * 4, seed + 7);
	return clamp(d0 * 0.58 + d1 * 0.28 * (0.45 + 0.55 * d0) + d2 * 0.14 * (0.35 + 0.65 * d1), 0.0, 1.0);
}

float bake_shape(vec3 p) {
	// Sculpted cauliflower turrets with smaller domes stacked on top + gentle Perlin swell
	float pn = clamp(gfbm(p, 4, 4, 11) * 1.18 + 0.5, 0.0, 1.0);
	float c0 = cauliflower_fbm(p, 4, 31);
	float c1 = cauliflower_fbm(p, 8, 47);
	float w0 = mix(wfbm(p, 4, 31), c0, 0.68);
	float w1 = mix(wfbm(p, 8, 47), c1, 0.72);
	float base = remap(pn, 0.0, 1.0, w0, 1.0);
	base = clamp(remap(base, 1.0 - w1 * 0.92, 1.0, 0.0, 1.0), 0.0, 1.0);
	return base;
}

float bake_detail(vec3 p) {
	return mix(wfbm(p, 5, 71), cauliflower_fbm(p, 5, 71), 0.74);
}

// r: where clouds stand, g: how tall they grow there, b: streaks of the high thin layer, a: patches
vec4 bake_weather(vec2 p) {
	vec3 q = vec3(p, 0.37);
	float big = clamp(gfbm(vec3(p, 0.13), 3, 3, 5) * 1.5 + 0.5, 0.0, 1.0);
	float cell = worley(vec3(p, 0.21) * 9.0, 9, 83) * 0.62 + worley(vec3(p, 0.33) * 18.0, 18, 85) * 0.26 + worley(vec3(p, 0.71) * 36.0, 36, 87) * 0.12;
	float r = clamp((big * 0.55 + cell * 0.75 - 0.15 - 0.20) / 0.46, 0.0, 1.0);
	float g = clamp(gfbm(vec3(p, 0.55), 5, 3, 17) * 1.6 + 0.5, 0.0, 1.0);
	vec2 wv = vec2(gfbm(vec3(p, 0.77), 4, 3, 23), gfbm(vec3(p, 0.91), 4, 3, 29));
	vec2 s = p + wv * 0.06;
	float b = clamp(gfbm(vec3(s, 0.45), 6, 6, 41) * 1.6 + 0.5, 0.0, 1.0);
	float a = clamp(gfbm(vec3(p, 0.65), 8, 5, 53) * 1.6 + 0.5, 0.0, 1.0);
	return vec4(r, g, b, a);
}
"""

const GLSL_BAKE3D_MAIN: String = """
void main() {
	ivec3 id = ivec3(gl_GlobalInvocationID);
	vec3 p = (vec3(id) + 0.5) / float(size);
	imageStore(out_tex, id, vec4(mode == 0 ? bake_shape(p) : bake_detail(p), 0.0, 0.0, 1.0));
}
"""

const GLSL_BAKE2D_MAIN: String = """
void main() {
	ivec2 id = ivec2(gl_GlobalInvocationID.xy);
	imageStore(out_tex, id, bake_weather((vec2(id) + 0.5) / float(size)));
}
"""

# Which parts make which shader (read by tools that compile them without the game)
# glslang: SHADE = GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_SHADE_MAKE + GLSL_SHADE_MAIN
# glslang: MARCH = GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_MARCH_BIND + GLSL_SHADE_READ + GLSL_MARCH + GLSL_MARCH_MAIN
# glslang: RESOLVE = GLSL_HEAD + GLSL_COMMON + GLSL_RESOLVE_BIND + GLSL_SHADE_READ + GLSL_RESOLVE + GLSL_RESOLVE_MAIN
# glslang: VELOCITY = GLSL_HEAD + GLSL_COMMON + GLSL_VELOCITY
# glslang: PROBE = GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_PROBE
# glslang: DOME = GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_DOME + GLSL_SHADE_READ + GLSL_MARCH + GLSL_DOME_MAIN
# glslang: DOME_MIPS = GLSL_DOME_MIPS
# glslang: BAKE3D = GLSL_BAKE3D_HEAD + GLSL_NOISE + GLSL_BAKE3D_MAIN
# glslang: BAKE2D = GLSL_BAKE2D_HEAD + GLSL_NOISE + GLSL_BAKE2D_MAIN

# GPU objects, shared by all instances and freed together with the last one
class Gpu extends RefCounted:
	var rd: RenderingDevice = null
	var owned: Array[RID] = []
	var pipelines: Dictionary = {}
	var shaders: Dictionary = {}
	var smooth_repeat := RID()
	var smooth_clamp := RID()
	var nearest := RID()
	var weather := RID()
	var shape := RID()
	var detail := RID()
	var frame_ubo := RID()
	var probe_buf := RID()
	var dome := RID()
	var dome_mips: Array[RID] = []
	var dome_view: Texture2DRD = null       # the same pictures for the material of the sea
	var sea_shade := RID()
	var sea_shade_view: Texture2DRD = null

	func keep(rid: RID) -> RID:
		if rid.is_valid():
			owned.append(rid)
		return rid

	func _notification(what: int) -> void:
		if what == NOTIFICATION_PREDELETE and rd != null:
			for i in range(owned.size() - 1, -1, -1):
				if owned[i].is_valid():
					rd.free_rid(owned[i])
			owned.clear()


# What the frame before looked like, kept for each viewport
class ViewState extends RefCounted:
	var frame: int = 0
	var drawn_at: int = -100
	var view_proj := Projection()
	var cam := Transform3D()
	var jitter := Vector2.ZERO
	var wind := Vector2.ZERO
	var ping: int = 0
	var valid: bool = false
	var clouds: bool = false


static var _spirv: Dictionary = {}
static var _shared: WeakRef = null

# Safe render-thread release helper (avoids calling get_script() on dying RefCounted in NOTIFICATION_PREDELETE)
static func release_gpu(last: Array) -> void:
	last.clear()

var ratio: int = 2                   # 2: every fourth pixel each frame, 3: every ninth
var fresh: float = 0.28              # weight of a new value against the frames before
var prepare: bool = false            # this map will need clouds: make everything in the first frame
var prepare_sea: bool = false        # and there is a sea that mirrors them
var broken: bool = false             # something could not be created: the caller goes back to the older clouds
var last_error: String = ""
var rendered_frames: int = 0

var _lock: Mutex = Mutex.new()
var _params: PackedFloat32Array = PackedFloat32Array()
var _clouds_on: bool = false
var _probe: PackedFloat32Array = PackedFloat32Array()
var _gpu: Gpu = null
var _views: Dictionary = {}
var _sea_view: Array = []
var _sea_drawn_at: int = -100
var _sea_failed: bool = false


func _init() -> void:
	effect_callback_type = CompositorEffect.EFFECT_CALLBACK_TYPE_PRE_TRANSPARENT
	enabled = true
	access_resolved_color = false
	access_resolved_depth = false
	needs_motion_vectors = false
	needs_normal_roughness = false


# Called from the main thread once per frame. An empty array switches the clouds off.
func set_frame(params: PackedFloat32Array) -> void:
	_lock.lock()
	_params = params
	_clouds_on = params.size() == PARAM_FLOATS
	_lock.unlock()


# x, y: cloud and dust at the ship; z, w: cloud and dust at the camera. A few frames old.
func read_probe() -> Vector4:
	_lock.lock()
	var f: PackedFloat32Array = _probe
	_lock.unlock()
	if f.size() < 8:
		return Vector4.ZERO
	return Vector4(f[0], f[1], f[4], f[5])


# What the material of the sea takes over from the clouds: the picture of them that the water mirrors, the map of their
# shadows and [middle x, middle z, height of their lower side, mean share of the sunlight]. One frame old.
func get_sea_view() -> Array:
	_lock.lock()
	var v: Array = _sea_view
	_lock.unlock()
	return v


func _on_probe(data: PackedByteArray) -> void:
	_lock.lock()
	_probe = data.to_float32_array()
	_lock.unlock()


func _fail(text: String) -> void:
	broken = true
	last_error = text
	push_error("SkyVolumes: " + text)


static func _source(key: StringName) -> String:
	match key:
		&"shade":
			return GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_SHADE_MAKE + GLSL_SHADE_MAIN
		&"march":
			return GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_MARCH_BIND + GLSL_SHADE_READ + GLSL_MARCH + GLSL_MARCH_MAIN
		&"resolve":
			return GLSL_HEAD + GLSL_COMMON + GLSL_RESOLVE_BIND + GLSL_SHADE_READ + GLSL_RESOLVE + GLSL_RESOLVE_MAIN
		&"velocity":
			return GLSL_HEAD + GLSL_COMMON + GLSL_VELOCITY
		&"probe":
			return GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_PROBE
		&"dome":
			return GLSL_HEAD + GLSL_COMMON + GLSL_CLOUD_BIND + GLSL_CLOUDS + GLSL_DOME + GLSL_SHADE_READ + GLSL_MARCH + GLSL_DOME_MAIN
		&"dome_mips":
			return GLSL_DOME_MIPS
		&"bake3d":
			return GLSL_BAKE3D_HEAD + GLSL_NOISE + GLSL_BAKE3D_MAIN
		&"bake2d":
			return GLSL_BAKE2D_HEAD + GLSL_NOISE + GLSL_BAKE2D_MAIN
	return ""


# Makes a compute pipeline; the shader is translated once a session. Returns what went wrong, "" when all is well.
static func make_pipeline(gpu: Gpu, key: StringName, source: String) -> String:
	var code: RDShaderSPIRV = _spirv.get(key, null) as RDShaderSPIRV
	if code == null:
		var src := RDShaderSource.new()
		src.language = RenderingDevice.SHADER_LANGUAGE_GLSL
		src.source_compute = source
		code = gpu.rd.shader_compile_spirv_from_source(src)
		if code == null or not code.compile_error_compute.is_empty():
			return "%s does not compile: %s" % [key, code.compile_error_compute if code != null else ""]
		_spirv[key] = code
	var shader: RID = gpu.keep(gpu.rd.shader_create_from_spirv(code, "Omega_" + str(key)))
	if not shader.is_valid():
		return "no shader for %s" % key
	var pipe: RID = gpu.keep(gpu.rd.compute_pipeline_create(shader))
	if not pipe.is_valid():
		return "no pipeline for %s" % key
	gpu.shaders[key] = shader
	gpu.pipelines[key] = pipe
	return ""


func _pipeline(gpu: Gpu, key: StringName) -> RID:
	if not gpu.pipelines.has(key):
		var wrong: String = make_pipeline(gpu, key, _source(key))
		if not wrong.is_empty():
			_fail(wrong)
			return RID()
	return gpu.pipelines[key] as RID


# One step of the work. Each has a list of its own, so that the device puts the barriers between them.
static func run(gpu: Gpu, key: StringName, uniforms: Array[RDUniform], x: int, y: int, z: int = 1) -> void:
	var rd: RenderingDevice = gpu.rd
	var cl: int = rd.compute_list_begin()
	rd.compute_list_bind_compute_pipeline(cl, gpu.pipelines[key])
	rd.compute_list_bind_uniform_set(cl, UniformSetCacheRD.get_cache(gpu.shaders[key], 0, uniforms), 0)
	rd.compute_list_dispatch(cl, x, y, z)
	rd.compute_list_end()


static func _make_sampler(rd: RenderingDevice, linear: bool, repeat: bool) -> RID:
	var s := RDSamplerState.new()
	var f: int = RenderingDevice.SAMPLER_FILTER_LINEAR if linear else RenderingDevice.SAMPLER_FILTER_NEAREST
	var m: int = RenderingDevice.SAMPLER_REPEAT_MODE_REPEAT if repeat else RenderingDevice.SAMPLER_REPEAT_MODE_CLAMP_TO_EDGE
	s.min_filter = f
	s.mag_filter = f
	s.mip_filter = RenderingDevice.SAMPLER_FILTER_NEAREST
	s.repeat_u = m
	s.repeat_v = m
	s.repeat_w = m
	return rd.sampler_create(s)


static func _make_noise(rd: RenderingDevice, size: int, solid: bool, format: int) -> RID:
	var f := RDTextureFormat.new()
	f.texture_type = RenderingDevice.TEXTURE_TYPE_3D if solid else RenderingDevice.TEXTURE_TYPE_2D
	f.format = format
	f.width = size
	f.height = size
	f.depth = size if solid else 1
	f.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
	return rd.texture_create(f, RDTextureView.new())


static func _sampled(binding: int, sampler: RID, texture: RID) -> RDUniform:
	var u := RDUniform.new()
	u.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
	u.binding = binding
	u.add_id(sampler)
	u.add_id(texture)
	return u


static func _image(binding: int, texture: RID) -> RDUniform:
	var u := RDUniform.new()
	u.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
	u.binding = binding
	u.add_id(texture)
	return u


static func _buffer(binding: int, type: int, buffer: RID) -> RDUniform:
	var u := RDUniform.new()
	u.uniform_type = type
	u.binding = binding
	u.add_id(buffer)
	return u


static func _put_projection(f: PackedFloat32Array, m: Projection) -> void:
	for c: Vector4 in [m.x, m.y, m.z, m.w]:
		f.append(c.x)
		f.append(c.y)
		f.append(c.z)
		f.append(c.w)


# Samplers, buffers and the motion pass: all that maps without clouds need
func _get_gpu(rd: RenderingDevice) -> Gpu:
	if _gpu != null:
		return _gpu
	if _shared != null:
		_gpu = _shared.get_ref() as Gpu
		if _gpu != null:
			return _gpu
	var g := Gpu.new()
	g.rd = rd
	g.smooth_repeat = g.keep(_make_sampler(rd, true, true))
	g.smooth_clamp = g.keep(_make_sampler(rd, true, false))
	g.nearest = g.keep(_make_sampler(rd, false, false))
	var empty := PackedByteArray()
	empty.resize(192 + PARAM_FLOATS * 4)
	g.frame_ubo = g.keep(rd.uniform_buffer_create(empty.size(), empty))
	if not (g.smooth_repeat.is_valid() and g.smooth_clamp.is_valid() and g.nearest.is_valid() and g.frame_ubo.is_valid()):
		_fail("no samplers or buffers")
		return null
	_gpu = g
	_shared = weakref(g)
	return g


# Noise volumes and the cloud pipelines, made once behind the loading screen
func _prepare_clouds(gpu: Gpu) -> bool:
	if gpu.weather.is_valid():
		return true
	for key: StringName in [&"bake3d", &"bake2d", &"shade", &"march", &"resolve", &"probe"]:
		if not _pipeline(gpu, key).is_valid():
			return false
	var rd: RenderingDevice = gpu.rd
	var shape: RID = gpu.keep(_make_noise(rd, 128, true, RenderingDevice.DATA_FORMAT_R8_UNORM))
	var detail: RID = gpu.keep(_make_noise(rd, 64, true, RenderingDevice.DATA_FORMAT_R8_UNORM))
	var weather: RID = gpu.keep(_make_noise(rd, 512, false, RenderingDevice.DATA_FORMAT_R8G8B8A8_UNORM))
	var zero := PackedByteArray()
	zero.resize(32)
	gpu.probe_buf = gpu.keep(rd.storage_buffer_create(32, zero))
	if not (shape.is_valid() and detail.is_valid() and weather.is_valid() and gpu.probe_buf.is_valid()):
		_fail("no noise textures")
		return false
	var cl: int = rd.compute_list_begin()
	for job: Array in [[&"bake3d", shape, 128, 0], [&"bake3d", detail, 64, 1], [&"bake2d", weather, 512, 0]]:
		var key: StringName = job[0]
		var size: int = job[2]
		var push: PackedByteArray = PackedInt32Array([size, int(job[3]), 0, 0]).to_byte_array()
		rd.compute_list_bind_compute_pipeline(cl, gpu.pipelines[key])
		rd.compute_list_bind_uniform_set(cl, UniformSetCacheRD.get_cache(gpu.shaders[key], 0, [_image(0, job[1])]), 0)
		rd.compute_list_set_push_constant(cl, push, push.size())
		rd.compute_list_dispatch(cl, size >> 3, size >> 3, (size >> 3) if key == &"bake3d" else 1)
	rd.compute_list_end()
	gpu.shape = shape
	gpu.detail = detail
	gpu.weather = weather
	return true


# The pictures for the sea. Without them the water mirrors the painted sky, so a failure here stops nothing else.
func _prepare_sea(gpu: Gpu) -> bool:
	if gpu.dome.is_valid():
		return true
	if _sea_failed:
		return false
	_sea_failed = true
	for key: StringName in [&"dome", &"dome_mips"]:
		var wrong: String = make_pipeline(gpu, key, _source(key))
		if not wrong.is_empty():
			push_error("SkyVolumes: " + wrong)
			return false
	var rd: RenderingDevice = gpu.rd
	var f := RDTextureFormat.new()
	f.format = RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT
	f.width = DOME_TEXELS
	f.height = DOME_TEXELS
	f.mipmaps = DOME_MIPS
	f.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
	var dome: RID = gpu.keep(rd.texture_create(f, RDTextureView.new()))
	f = RDTextureFormat.new()
	f.format = RenderingDevice.DATA_FORMAT_R16_SFLOAT
	f.width = SHADE_TEXELS
	f.height = SHADE_TEXELS
	f.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_CAN_COPY_TO_BIT
	var shade: RID = gpu.keep(rd.texture_create(f, RDTextureView.new()))
	if not dome.is_valid() or not shade.is_valid():
		push_error("SkyVolumes: no pictures for the sea")
		return false
	for n in range(DOME_MIPS):
		gpu.dome_mips.append(gpu.keep(rd.texture_create_shared_from_slice(RDTextureView.new(), dome, 0, n)))
	gpu.dome_view = Texture2DRD.new()
	gpu.dome_view.texture_rd_rid = dome
	gpu.sea_shade_view = Texture2DRD.new()
	gpu.sea_shade_view.texture_rd_rid = shade
	gpu.dome = dome
	gpu.sea_shade = shade
	_sea_failed = false
	return true


func _view_state(buffers: RenderSceneBuffersRD) -> ViewState:
	var id: int = buffers.get_instance_id()
	if not _views.has(id):
		if _views.size() > 6:
			for old: int in _views.keys():
				if Engine.get_frames_drawn() - (_views[old] as ViewState).drawn_at > 1000:
					_views.erase(old)
		_views[id] = ViewState.new()
	return _views[id] as ViewState


# True when the textures had to be made anew
func _prepare_textures(buffers: RenderSceneBuffersRD, size: Vector2i, low: Vector2i) -> bool:
	if buffers.has_texture(CTX, T_CUR) and buffers.has_texture(CTX, T_NONE):
		var f: RDTextureFormat = buffers.get_texture_format(CTX, T_CUR)
		if f != null and f.width == low.x and f.height == low.y:
			return false
	buffers.clear_context(CTX)
	var use: int = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
	var rgba: int = RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT
	var one: int = RenderingDevice.TEXTURE_SAMPLES_1
	buffers.create_texture(CTX, T_CUR, rgba, use, one, low, 1, 1, true, false)
	buffers.create_texture(CTX, T_DIST, rgba, use, one, low, 1, 1, true, false)
	for n in T_HISTORY:
		buffers.create_texture(CTX, n, rgba, use, one, size, 1, 1, true, false)
	var give: int = use | RenderingDevice.TEXTURE_USAGE_CAN_COPY_FROM_BIT
	buffers.create_texture(CTX, T_SHADE, RenderingDevice.DATA_FORMAT_R16_SFLOAT, give, one, Vector2i(SHADE_TEXELS, SHADE_TEXELS), 1, 1, true, false)
	buffers.create_texture(CTX, T_NONE, RenderingDevice.DATA_FORMAT_R16G16_SFLOAT, use, one, Vector2i(8, 8), 1, 1, true, false)
	return true


static func _phase(n: int, r: int) -> Vector2i:
	if r == 2:
		return [Vector2i(0, 0), Vector2i(1, 1), Vector2i(1, 0), Vector2i(0, 1)][n & 3]
	var k: int = (n * (4 if r == 3 else 7)) % (r * r)
	return Vector2i(k % r, floori(float(k) / float(r)))


func _render_callback(p_type: int, p_data: RenderData) -> void:
	if broken or p_type != CompositorEffect.EFFECT_CALLBACK_TYPE_PRE_TRANSPARENT or p_data == null:
		return
	var rd: RenderingDevice = RenderingServer.get_rendering_device()
	var buffers: RenderSceneBuffersRD = p_data.get_render_scene_buffers() as RenderSceneBuffersRD
	var scene: RenderSceneDataRD = p_data.get_render_scene_data() as RenderSceneDataRD
	if rd == null or buffers == null or scene == null or buffers.get_view_count() != 1:
		return
	if buffers.get_msaa_3d() != RenderingServer.VIEWPORT_MSAA_DISABLED:
		return
	var size: Vector2i = buffers.get_internal_size()
	if size.x < 320 or size.y < 160:
		return
	_lock.lock()
	var p: PackedFloat32Array = _params.duplicate()
	var clouds: bool = _clouds_on
	_lock.unlock()

	var velocity := RID()
	if buffers.has_texture(&"render_buffers", &"velocity"):
		velocity = buffers.get_velocity_layer(0)
	var motion: bool = velocity.is_valid() and buffers.get_use_taa()
	if not (clouds or motion or prepare or prepare_sea):
		return
	var gpu: Gpu = _get_gpu(rd)
	if gpu == null or (prepare and not _prepare_clouds(gpu)):
		return
	prepare = false
	if prepare_sea:
		_prepare_sea(gpu)
		prepare_sea = false

	var st: ViewState = _view_state(buffers)
	var cam: Transform3D = scene.get_cam_transform()
	var proj: Projection = scene.get_view_projection(0)
	var jitter := Vector2(-proj.z.x, -proj.z.y)
	var steady: Projection = proj
	steady.z = Vector4(0.0, 0.0, proj.z.z, proj.z.w)
	var view_proj: Projection = steady * Projection(cam.affine_inverse())
	var now: int = Engine.get_frames_drawn()
	var cut: bool = not st.valid or now - st.drawn_at > 3
	cut = cut or cam.origin.distance_squared_to(st.cam.origin) > 62500.0 or cam.basis.z.dot(st.cam.basis.z) < 0.6

	var ok: bool = true
	if clouds:
		ok = _draw_clouds(rd, gpu, buffers, size, st, p, proj, cam, jitter, view_proj, velocity, cut)
	elif motion and not cut:
		p.resize(PARAM_FLOATS)
		p[82] = float(size.x)
		p[83] = float(size.y)
		p[88] = jitter.x
		p[89] = jitter.y
		if _pipeline(gpu, &"velocity").is_valid():
			_write_frame(rd, gpu, proj, cam, st.view_proj, p)
			run(gpu, &"velocity", [
				_buffer(0, RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER, gpu.frame_ubo),
				_sampled(5, gpu.nearest, buffers.get_depth_layer(0)),
				_image(8, velocity),
			], (size.x + 7) >> 3, (size.y + 7) >> 3)

	st.valid = ok
	st.clouds = clouds and ok
	st.view_proj = view_proj
	st.cam = cam
	st.jitter = jitter
	st.drawn_at = now
	st.frame = (st.frame + 1) % FRAME_WRAP
	rendered_frames += 1


func _write_frame(rd: RenderingDevice, gpu: Gpu, proj: Projection, cam: Transform3D, prev: Projection, p: PackedFloat32Array) -> void:
	var f := PackedFloat32Array()
	_put_projection(f, proj.inverse())
	_put_projection(f, Projection(cam))
	_put_projection(f, prev)
	f.append_array(p)
	var bytes: PackedByteArray = f.to_byte_array()
	rd.buffer_update(gpu.frame_ubo, 0, bytes.size(), bytes)


func _draw_clouds(rd: RenderingDevice, gpu: Gpu, buffers: RenderSceneBuffersRD, size: Vector2i, st: ViewState, p: PackedFloat32Array, proj: Projection, cam: Transform3D, jitter: Vector2, view_proj: Projection, velocity: RID, cut: bool) -> bool:
	if not _prepare_clouds(gpu):
		return false
	var color: RID = buffers.get_color_layer(0)
	var depth: RID = buffers.get_depth_layer(0)
	if not color.is_valid() or not depth.is_valid():
		return false
	if rendered_frames < 2:
		var cf: RDTextureFormat = rd.texture_get_format(color)
		if cf == null or cf.format != RenderingDevice.DATA_FORMAT_R16G16B16A16_SFLOAT or (cf.usage_bits & RenderingDevice.TEXTURE_USAGE_STORAGE_BIT) == 0:
			_fail("the colour buffer cannot be written")
			return false
	var r: int = clampi(ratio, 1, 4)
	var low := Vector2i(ceili(float(size.x) / float(r)), ceili(float(size.y) / float(r)))
	var anew: bool = _prepare_textures(buffers, size, low)
	var history: bool = not (anew or cut) and st.clouds
	var has_velocity: bool = velocity.is_valid()

	var wind := Vector2(p[28], p[29])
	var phase: Vector2i = _phase(st.frame, r)
	p[3] = float(st.frame)
	p[32] = wind.x - st.wind.x if history else 0.0
	p[33] = wind.y - st.wind.y if history else 0.0
	p[34] = st.jitter.x
	p[35] = st.jitter.y
	p[80] = float(low.x)
	p[81] = float(low.y)
	p[82] = float(size.x)
	p[83] = float(size.y)
	p[84] = float(r)
	p[85] = float(phase.x)
	p[86] = float(phase.y)
	p[87] = 1.0 if history else 0.0
	p[88] = jitter.x
	p[89] = jitter.y
	p[90] = 1.0 if has_velocity else 0.0
	p[91] = fresh
	# the shadow map lies around the place where the light that reaches the camera comes through the clouds
	var lift: float = (p[20] - cam.origin.y) / maxf(p[5], 0.12)
	var cell: float = SHADE_SPAN / float(SHADE_TEXELS) * 8.0
	p[92] = roundf((cam.origin.x + p[4] * lift) / cell) * cell
	p[93] = roundf((cam.origin.z + p[6] * lift) / cell) * cell
	p[94] = SHADE_SPAN
	p[95] = float(st.frame & 3) if history else -1.0
	# with two pictures side by side the first one draws the mirrored sky for both
	var now: int = Engine.get_frames_drawn()
	var sea: bool = p[103] > NO_SEA and _sea_drawn_at != now and _prepare_sea(gpu)
	p[107] = 4.0 if history and now - _sea_drawn_at < 4 else 1.0
	st.wind = wind
	_write_frame(rd, gpu, proj, cam, st.view_proj if history else view_proj, p)

	var cur: RID = buffers.get_texture_slice(CTX, T_CUR, 0, 0, 1, 1)
	var dist: RID = buffers.get_texture_slice(CTX, T_DIST, 0, 0, 1, 1)
	var shade: RID = buffers.get_texture_slice(CTX, T_SHADE, 0, 0, 1, 1)
	var before: RID = buffers.get_texture_slice(CTX, T_HISTORY[st.ping], 0, 0, 1, 1)
	var after: RID = buffers.get_texture_slice(CTX, T_HISTORY[1 - st.ping], 0, 0, 1, 1)
	st.ping = 1 - st.ping
	var frame: RDUniform = _buffer(0, RenderingDevice.UNIFORM_TYPE_UNIFORM_BUFFER, gpu.frame_ubo)
	var noise: Array[RDUniform] = [
		frame,
		_sampled(1, gpu.smooth_repeat, gpu.weather),
		_sampled(2, gpu.smooth_repeat, gpu.shape),
		_sampled(3, gpu.smooth_repeat, gpu.detail),
	]
	var with_shade: Array[RDUniform] = noise.duplicate()
	with_shade.append(_image(4, shade))
	var with_air: Array[RDUniform] = noise.duplicate()
	with_air.append(_sampled(4, gpu.smooth_repeat, shade))
	with_air.append(_sampled(5, gpu.nearest, depth))
	with_air.append(_image(6, cur))
	with_air.append(_image(7, dist))
	run(gpu, &"shade", with_shade, SHADE_TEXELS >> 3, (SHADE_TEXELS >> 5) if history else (SHADE_TEXELS >> 3))
	run(gpu, &"march", with_air, (low.x + 7) >> 3, (low.y + 7) >> 3)
	run(gpu, &"resolve", [
		frame,
		_sampled(1, gpu.smooth_clamp, cur),
		_sampled(2, gpu.nearest, dist),
		_sampled(3, gpu.smooth_clamp, before),
		_sampled(4, gpu.smooth_repeat, shade),
		_sampled(5, gpu.nearest, depth),
		_image(6, color),
		_image(7, after),
		_image(8, velocity if has_velocity else buffers.get_texture_slice(CTX, T_NONE, 0, 0, 1, 1)),
	], (size.x + 7) >> 3, (size.y + 7) >> 3)
	var ask: bool = st.frame % 6 == 0
	if ask:
		var with_probe: Array[RDUniform] = noise.duplicate()
		with_probe.append(_buffer(4, RenderingDevice.UNIFORM_TYPE_STORAGE_BUFFER, gpu.probe_buf))
		run(gpu, &"probe", with_probe, 1, 1)
		rd.buffer_get_data_async(gpu.probe_buf, _on_probe)
	if sea:
		var with_dome: Array[RDUniform] = noise.duplicate()
		with_dome.append(_sampled(4, gpu.smooth_repeat, shade))
		with_dome.append(_image(6, gpu.dome_mips[0]))
		var groups: int = DOME_TEXELS >> (5 if p[107] > 1.0 else 3)
		run(gpu, &"dome", with_dome, groups, groups)
		for n: int in [0, 4]:
			var halves: Array[RDUniform] = []
			for i in range(5):
				halves.append(_image(i, gpu.dome_mips[n + i]))
			run(gpu, &"dome_mips", halves, 16 >> n, 16 >> n)
		rd.texture_copy(buffers.get_texture(CTX, T_SHADE), gpu.sea_shade, Vector3.ZERO, Vector3.ZERO, Vector3(SHADE_TEXELS, SHADE_TEXELS, 1), 0, 0, 0, 0)
		_sea_drawn_at = now
		_lock.lock()
		_sea_view = [gpu.dome_view, gpu.sea_shade_view, Vector4(p[92], p[93], p[20], p[11])]
		_lock.unlock()
	return true
