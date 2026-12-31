extends RefCounted

# The weather of each planet map for sky_volumes.gd. Lengths in metres, times in seconds, colours as on screen.
# Maps without an entry keep the sky they have. Strictly 7-bit ASCII.
#
#   base, height     where the cloud layer starts and how thick it is
#   cover            0 = clear sky, 1 = closed
#   tall             0 = all clouds alike, 1 = low heaps next to towers
#   thick            how much light one metre of cloud takes away
#   billow, detail   size of the big and of the small bulges
#   erode            how much the small bulges eat out of the big ones
#   lean             how far the tops lean with the wind
#   field            size of the pattern in which the clouds stand
#   range            the clouds end softly at this distance
#   rise             metres per second at which the shapes boil upwards
#   wind             metres per second, the way the air moves (x, z)
#   front            [direction it lies in, distance of its middle, half width, strength]: a bank on one side
#   high             [height, cover, opacity, size] of the thin ice clouds
#   dust             [bottom, thickness, density, size, clear radius around the camera, cover, share of the wind]
#   dust_col         colour of dust, blown snow or ground fog
#   rain             how much light one metre of a rain veil takes away
#   shade            what is left of the light in the shadow of a cloud
#   beams, beam_len  strength of the light shafts and how far they build up
#   haze             distance at which the air has taken over 63 percent of a cloud's own colour
#   sky              mean colour of the painted sky panorama (linear). Only maps with this key keep the painting, all
#                    others show the sky colours of their profile: painted clouds do not move and have a light of their own
#   sky_gain         factor on the light of the sky inside the clouds
#   ground           colour of the ground as the undersides of the clouds see it
#   glow             light of lava, fires or a city below (linear)
#   sun              factor on the key light inside the clouds
#   tint             colour of the cloud itself (linear): white, or dark for ash and smoke
#   lane             [strength, half width]: an open lane through the towers along the flight path
#   floor            above 0 a sea of low cloud fills the space between the towers
#   eye              [x, z, radius, strength]: a calm centre around which the storm turns
#   clear            up to two flat lenses without clouds: [x, y, z, radius]
#   closed_top       the layer closes on the way to space and hides the ground; its top then lies at this height
#   cycle            [length, highest cover, heaviest rain]: weather that builds up, pours and clears
#   profile          entries that replace those of CinemaFX.get_theater_profile() while these clouds run

const BASE: Dictionary = {
	"base": 380.0, "height": 900.0, "cover": 0.55, "tall": 1.0, "thick": 0.060,
	"billow": 2300.0, "detail": 330.0, "erode": 0.62, "lean": 120.0, "field": 15000.0, "range": 13000.0, "rise": 0.0,
	"wind": Vector2(12.0, 5.0),
	"front": [Vector2(1.0, 0.0), 0.0, 2000.0, 0.0],
	"high": [3600.0, 0.45, 0.35, 14000.0],
	"dust": [-150.0, 260.0, 0.0, 1500.0, 90.0, 0.50, 1.0],
	"dust_col": Color(0.86, 0.72, 0.52),
	"rain": 0.0,
	"shade": Color(0.40, 0.44, 0.52),
	"beams": 0.45, "beam_len": 9000.0,
	"haze": 16000.0,
	"sky_gain": 1.0,
	"ground": Color(0.42, 0.48, 0.54),
	"glow": Color(0.0, 0.0, 0.0),
	"sun": 1.0,
	"tint": Color(1.0, 1.0, 1.0),
	"lane": [0.0, 560.0],
	"floor": 0.0,
	"eye": [0.0, 0.0, 700.0, 0.0],
	"clear": [],
	"closed_top": 900.0,
	"cycle": [],
	"profile": {},
}

const MAPS: Dictionary = {
	# A dark bank stands over one half of the desert, the low sun keeps the other half bright. The sun is so low that a
	# cloud shades the land three kilometres behind it: with its middle at 0 the bank would darken the town itself.
	"tatooine": {
		"base": 560.0, "height": 1000.0, "cover": 0.34, "thick": 0.075, "sky_gain": 0.80, "tall": 0.75, "billow": 3000.0, "erode": 0.55, "wind": Vector2(-9.0, 5.0),
		"front": [Vector2(0.90, -0.44), 1750.0, 1600.0, 1.50],
		"high": [4200.0, 0.40, 0.30, 16000.0],
		"dust": [-190.0, 260.0, 0.00055, 1700.0, 120.0, 0.46, 2.2], "dust_col": Color(0.90, 0.72, 0.50),
		"ground": Color(0.50, 0.39, 0.28),
		"shade": Color(0.46, 0.48, 0.54), "haze": 12000.0,
		"profile": {"mid_col": Color(0.62, 0.69, 0.74)}, # dust in the air: the blue only starts high up
	},
	"jakku": {
		"base": 760.0, "height": 520.0, "cover": 0.36, "tall": 0.45, "thick": 0.045, "wind": Vector2(11.0, 6.0),
		"high": [4600.0, 0.62, 0.50, 17000.0],
		"dust": [-190.0, 290.0, 0.00070, 1600.0, 120.0, 0.48, 2.4], "dust_col": Color(0.92, 0.76, 0.54),
		"ground": Color(0.70, 0.56, 0.40),
		"shade": Color(0.42, 0.44, 0.50), "haze": 14000.0, "closed_top": 960.0,
	},
	"geonosis": {
		"base": 560.0, "height": 900.0, "cover": 0.47, "tall": 0.8, "wind": Vector2(13.0, 7.0),
		"front": [Vector2(-0.35, -0.94), 2600.0, 2600.0, 0.30],
		"dust": [-190.0, 330.0, 0.00130, 1500.0, 110.0, 0.55, 3.2], "dust_col": Color(0.84, 0.56, 0.34),
		"ground": Color(0.62, 0.36, 0.22),
		"shade": Color(0.40, 0.38, 0.40), "haze": 11000.0, "beams": 0.55,
	},
	"kessel": {
		"base": 520.0, "height": 900.0, "cover": 0.58, "wind": Vector2(14.0, 6.0),
		"dust": [-190.0, 300.0, 0.00100, 1500.0, 110.0, 0.52, 2.6], "dust_col": Color(0.74, 0.54, 0.36),
		"ground": Color(0.50, 0.36, 0.24), "haze": 10000.0,
	},
	# Low flat winter clouds with gaps, snow drifts over the ground
	"hoth": {
		"base": 460.0, "height": 620.0, "cover": 0.60, "tall": 0.40, "thick": 0.050, "billow": 2700.0,
		"wind": Vector2(14.0, 8.0), "high": [4000.0, 0.55, 0.40, 15000.0],
		"dust": [-150.0, 190.0, 0.00110, 1300.0, 100.0, 0.50, 2.8], "dust_col": Color(0.93, 0.96, 1.0),
		"ground": Color(0.86, 0.90, 0.95),
		"shade": Color(0.44, 0.50, 0.62), "haze": 12000.0,
	},
	"starkiller_base": {
		"base": 480.0, "height": 760.0, "cover": 0.66, "tall": 0.55, "thick": 0.055,
		"wind": Vector2(14.0, 7.0), "high": [4000.0, 0.50, 0.35, 15000.0],
		"dust": [-150.0, 190.0, 0.00110, 1300.0, 100.0, 0.50, 2.6], "dust_col": Color(0.90, 0.94, 1.0),
		"ground": Color(0.80, 0.84, 0.90), "shade": Color(0.46, 0.50, 0.60), "haze": 12000.0, "sky_gain": 0.75,
	},
	# White towers over a warm sea, with a passing tropical rain shower
	"scarif": {
		"base": 420.0, "height": 1100.0, "cover": 0.47, "tall": 1.0, "wind": Vector2(-12.0, 5.0),
		"front": [Vector2(-0.20, -0.98), 4200.0, 3000.0, 0.30], "high": [4200.0, 0.50, 0.42, 15000.0],
		"ground": Color(0.26, 0.50, 0.56), "haze": 15000.0,
		"cycle": [240.0, 0.78, 0.00038],
	},
	"mon_cala": {
		"base": 380.0, "height": 1050.0, "cover": 0.56, "tall": 0.95, "wind": Vector2(-14.0, 6.0),
		"front": [Vector2(0.70, -0.71), 3600.0, 2600.0, 0.45], "rain": 0.00022,
		"ground": Color(0.16, 0.36, 0.44), "haze": 14000.0,
	},
	# Sunshine, sweeping Hebrides storm banks that build up fast, a downpour, and the sky opens again
	"narkina_5": {
		"base": 420.0, "height": 1000.0, "cover": 0.42, "tall": 0.85, "billow": 3600.0, "field": 20500.0, "erode": 0.44, "wind": Vector2(-26.0, 11.0), "rise": 3.0,
		"front": [Vector2(0.55, -0.84), 3600.0, 3200.0, 0.30], "high": [4200.0, 0.48, 0.36, 15000.0],
		"rain": 0.0, "ground": Color(0.34, 0.42, 0.50), "haze": 14000.0,
		"cycle": [210.0, 0.94, 0.00060],
	},
	# The eye of the storm lies over the city, storm intensity swells and recedes
	"kamino": {
		"base": 340.0, "height": 1100.0, "cover": 0.80, "tall": 0.85, "thick": 0.070, "wind": Vector2(-24.0, 10.0), "rise": 5.0,
		"eye": [0.0, -820.0, 820.0, 1.0], "high": [4200.0, 0.0, 0.0, 15000.0], "rain": 0.00045,
		"cycle": [180.0, 0.95, 0.00068],
		"ground": Color(0.10, 0.16, 0.22), "shade": Color(0.72, 0.74, 0.78), "haze": 8000.0, "beams": 0.65, "beam_len": 5000.0,
		"profile": {"zenith_col": Color(0.12, 0.16, 0.205), "mid_col": Color(0.22, 0.285, 0.34), "horizon_col": Color(0.36, 0.425, 0.475),
			"sun_col": Color(0.80, 0.88, 0.95), "surf_exp": 1.10},
	},
	# Night rain gorge: closed storm deck over wet basalt spires and kyber lab
	"eadu": {
		"base": 460.0, "height": 1100.0, "cover": 0.84, "tall": 0.85, "thick": 0.074, "wind": Vector2(-20.0, 9.0), "rise": 5.0,
		"eye": [-780.0, -1450.0, 920.0, 0.70], "high": [4200.0, 0.0, 0.0, 15000.0], "rain": 0.00048,
		"dust": [-140.0, 260.0, 0.00140, 1300.0, 110.0, 0.52, 1.1], "dust_col": Color(0.36, 0.44, 0.52),
		"ground": Color(0.08, 0.11, 0.14), "shade": Color(0.70, 0.72, 0.78), "haze": 7500.0, "beams": 0.45, "beam_len": 5000.0,
		"closed_top": 1150.0,
		"profile": {"zenith_col": Color(0.08, 0.12, 0.16), "mid_col": Color(0.16, 0.22, 0.27), "horizon_col": Color(0.28, 0.35, 0.41),
			"sun_col": Color(0.72, 0.84, 0.94), "surf_exp": 1.06},
	},
	# Wide golden steppe and megacity: bright sky, scattered cumulus above the 1.1 km needle
	"lothal": {
		"base": 1150.0, "height": 1000.0, "cover": 0.40, "tall": 0.85, "thick": 0.055, "billow": 2600.0, "erode": 0.58,
		"wind": Vector2(-11.0, 5.0),
		"front": [Vector2(-0.25, -0.97), 4800.0, 3200.0, 0.25], "high": [4400.0, 0.48, 0.38, 16000.0],
		"ground": Color(0.56, 0.48, 0.30), "shade": Color(0.46, 0.48, 0.54), "haze": 16000.0, "closed_top": 1450.0,
	},
	# No ground: a rolling sea of cloud out of which towers rise
	"bespin_day": {
		"base": -600.0, "height": 1400.0, "cover": 0.42, "floor": 0.80, "tall": 1.0, "billow": 1900.0, "erode": 0.74, "field": 9500.0, "wind": Vector2(9.0, 4.0), "rise": 1.5,
		"high": [3800.0, 0.55, 0.45, 15000.0], "tint": Color(1.0, 0.94, 0.86),
		"clear": [[260.0, 180.0, -1520.0, 980.0], [1180.0, 740.0, -4450.0, 2200.0]],
		"ground": Color(0.80, 0.72, 0.64), "shade": Color(0.50, 0.52, 0.58),
		"haze": 20000.0, "beams": 0.35, "closed_top": 1200.0,
		"profile": {"ground_col": Color(0.72, 0.70, 0.72)}, # through the gaps of the cloud sea one sees haze, not ground
	},
	"bespin_sunset": {
		"base": -600.0, "height": 1400.0, "cover": 0.40, "floor": 0.80, "tall": 1.0, "billow": 1800.0, "erode": 0.75, "field": 9000.0, "wind": Vector2(10.0, 4.0), "rise": 1.5,
		"high": [3800.0, 0.60, 0.55, 15000.0], "tint": Color(1.0, 0.85, 0.78), "sun": 0.85,
		"clear": [[0.0, 140.0, -2450.0, 2750.0], [0.0, 160.0, 380.0, 720.0]],
		"sky": Color(0.270, 0.165, 0.235), "ground": Color(0.62, 0.38, 0.34), "shade": Color(0.44, 0.42, 0.52),
		"haze": 15000.0, "beams": 0.60, "closed_top": 1000.0,
		"profile": {"ground_col": Color(0.80, 0.53, 0.40)},
	},
	# Rock pillars and arches stand in a sea of cloud, its banks climb between them. The pillars vanish when the camera
	# passes 1045 m: the layer closes higher than elsewhere, so that this happens inside the cloud.
	"cato_neimoidia": {
		"base": -900.0, "height": 1600.0, "cover": 0.47, "floor": 0.79, "tall": 1.0, "billow": 1900.0, "erode": 0.72, "field": 9000.0, "wind": Vector2(9.0, 4.0), "rise": 1.2,
		"front": [Vector2(0.35, 0.94), 4200.0, 2600.0, 0.70],
		"high": [3800.0, 0.50, 0.42, 15000.0], "tint": Color(1.0, 0.97, 0.92),
		"clear": [[0.0, 160.0, 700.0, 800.0], [0.0, 220.0, -1550.0, 900.0]],
		"ground": Color(0.76, 0.74, 0.66), "shade": Color(0.50, 0.51, 0.54),
		"haze": 18000.0, "beams": 0.45, "closed_top": 1400.0,
		"profile": {"zenith_col": Color(0.20, 0.39, 0.62), "mid_col": Color(0.50, 0.63, 0.73), "ground_col": Color(0.78, 0.77, 0.72), "surf_exp": 1.08},
	},
	# Ash and smoke, lit from below by a burning city or by lava
	"mandalore": {
		"base": 420.0, "height": 900.0, "cover": 0.68, "tall": 0.7, "thick": 0.075, "erode": 0.70, "wind": Vector2(15.0, 7.0), "rise": 4.0,
		"high": [4200.0, 0.0, 0.0, 15000.0],
		"dust": [-190.0, 290.0, 0.00110, 1500.0, 100.0, 0.52, 2.2], "dust_col": Color(0.42, 0.32, 0.28),
		"ground": Color(0.24, 0.17, 0.14), "glow": Color(0.060, 0.016, 0.005),
		"shade": Color(0.55, 0.52, 0.52), "haze": 9000.0, "sun": 0.55, "tint": Color(0.42, 0.37, 0.34),
	},
	"mustafar": {
		"base": 400.0, "height": 980.0, "cover": 0.70, "tall": 0.88, "thick": 0.082, "erode": 0.74, "wind": Vector2(18.0, 8.0), "rise": 8.5,
		"eye": [420.0, -2100.0, 1150.0, 0.55], "high": [4200.0, 0.0, 0.0, 15000.0],
		"dust": [-160.0, 340.0, 0.00090, 1500.0, 110.0, 0.50, 1.8], "dust_col": Color(0.34, 0.22, 0.17),
		"ground": Color(0.20, 0.11, 0.08), "glow": Color(0.340, 0.075, 0.014),
		"shade": Color(0.80, 0.76, 0.74), "haze": 9000.0, "sun": 0.50, "tint": Color(0.34, 0.29, 0.27), "sky_gain": 0.55,
	},
	"sullust": {
		"base": 380.0, "height": 950.0, "cover": 0.72, "tall": 0.8, "thick": 0.080, "erode": 0.70, "wind": Vector2(16.0, 7.0), "rise": 6.0,
		"high": [4200.0, 0.0, 0.0, 15000.0],
		"dust": [-160.0, 340.0, 0.00100, 1500.0, 110.0, 0.50, 1.8], "dust_col": Color(0.30, 0.22, 0.20),
		"ground": Color(0.16, 0.11, 0.10), "glow": Color(0.200, 0.044, 0.010),
		"shade": Color(0.78, 0.74, 0.74), "haze": 8000.0, "sun": 0.50, "tint": Color(0.34, 0.30, 0.29),
	},
	# Night: only the moonlike key light, lightning and the glow of the ground
	"umbara": {
		"base": 360.0, "height": 900.0, "cover": 0.80, "tall": 0.8, "thick": 0.065, "wind": Vector2(11.0, 5.0),
		"high": [4200.0, 0.0, 0.0, 15000.0],
		"dust": [-190.0, 210.0, 0.00170, 1200.0, 100.0, 0.52, 0.8], "dust_col": Color(0.60, 0.68, 0.74),
		"ground": Color(0.10, 0.13, 0.16), "glow": Color(0.002, 0.006, 0.009), "shade": Color(0.62, 0.64, 0.70), "haze": 8000.0,
		"profile": {"zenith_col": Color(0.030, 0.052, 0.075), "mid_col": Color(0.075, 0.125, 0.155), "horizon_col": Color(0.175, 0.250, 0.290),
			"sun_col": Color(0.66, 0.80, 0.90), "surf_sun_col": Color(0.66, 0.80, 0.92)},
	},
	"exegol": {
		"base": 620.0, "height": 1000.0, "cover": 0.92, "tall": 0.7, "thick": 0.070, "wind": Vector2(-22.0, 11.0), "rise": 4.0,
		"eye": [0.0, -980.0, 900.0, 0.8], "high": [4200.0, 0.0, 0.0, 15000.0], "rain": 0.00030,
		"dust": [-150.0, 330.0, 0.00080, 1700.0, 110.0, 0.50, 1.6], "dust_col": Color(0.52, 0.62, 0.78),
		"ground": Color(0.10, 0.13, 0.19), "shade": Color(0.70, 0.72, 0.78), "haze": 9000.0, "closed_top": 1000.0, "sun": 0.35,
		"profile": {"zenith_col": Color(0.055, 0.072, 0.10), "mid_col": Color(0.12, 0.155, 0.20), "horizon_col": Color(0.235, 0.305, 0.39)},
	},
	"corellia": {"base": 420.0, "cover": 0.50, "ground": Color(0.24, 0.36, 0.40)},
	"chandrila": {"base": 440.0, "cover": 0.46, "ground": Color(0.28, 0.42, 0.38)},
	"thyferra": {"base": 380.0, "cover": 0.60, "ground": Color(0.18, 0.36, 0.24), "rain": 0.00020},
}


static func has(theater: String) -> bool:
	return MAPS.has(_plain(theater))


static func keeps_panorama(theater: String) -> bool:
	return (MAPS.get(_plain(theater), {}) as Dictionary).has("sky")


static func get_recipe(theater: String) -> Dictionary:
	var r: Dictionary = BASE.duplicate(true)
	r.merge(MAPS.get(_plain(theater), {}) as Dictionary, true)
	return r


static func _plain(theater: String) -> String:
	var t: String = theater.strip_edges().to_lower()
	return "mon_cala" if t == "mon_calamari" else t
