class_name CockpitDiegeticHUD
extends Node3D

# Diegetic In-Cockpit Instrumentation System (Star Wars Cinema Era x Faction Design).
# Renders live ship vitals (Health/Shield), Speed/Throttle/Boost, Weapon Heat,
# heading-relative radar, target lock, fire-link, and 3 Ability Cooldowns directly
# inside each ship's unique 3D cockpit via a single throttled (~20 Hz) SubViewport.
#
# Authentic Star Wars Era x Faction Visual Grammar (restrained 2-tone palettes,
# ZERO neon rainbow ability confetti, distinct geometry per era & faction):
#   - Original Trilogy Rebel (ot_rebel, ot_rebel_corellian, ot_rebel_emerald,
#     ot_rebel_hoth, ot_bespin): vintage 1977-1983 CRT scanlines, heavy L-brackets,
#     warm targeting-computer amber/ochre or phosphor green/vermilion monochrome.
#   - Original Trilogy Empire (ot_empire, ot_empire_shuttle): brutalist Sienar
#     obsidian glass, octagonal scopes, austere steel-silver & imperial crimson.
#   - Prequel Republic & Jedi (pt_republic, pt_republic_gunship, pt_naboo): sleek
#     thin-hairline holographic glass, concentric circular arcs, pale glacial-blue
#     or royal Naboo cobalt-silver without chunky 1977 scanlines.
#   - Prequel CIS Separatists (pt_cis, pt_umbaran): angular hexagonal droid-optic
#     scanners & chevron frames in burnt rust-amber / muted crimson.
#   - Sequel Resistance & First Order (st_resistance, st_first_order, st_vong):
#     clean high-contrast modern vectors (amber-white vs obsidian-crimson-white).
#   - Old Republic & Sith & Bounty (or_republic, or_sith, scum_bounty): antique
#     brass-teal, blood-crimson charcoal, and Mandalorian ember-ochre.
#
# 13 Native Physical *-HUD UV-Atlas Modes (17 cockpit GLBs, ZERO floating panels)
# + 6 Bespoke Recessed Console Layouts ("cockpit_custom").
#
# Strictly 7-bit ASCII. Zero trick-name or combo overlays.

const REDRAW_INTERVAL: float = 0.05
const RADAR_RANGE: float = 1450.0
const MAX_RADAR_BLIPS: int = 24
const LOW_HULL_THRESHOLD: float = 0.35

var _mode: String = "cockpit_custom"
var _layout_id: String = "lambda"
var _theme_id: String = "ot_rebel"
var _theme: Dictionary = {}
var _active: bool = false
var _ship_id: String = "xwing"
var _ship_label: String = "X-WING"
var _silhouette_type: String = "xwing"
var _accent: Color = Color(0.90, 0.62, 0.20)

var _vp: SubViewport = null
var _canvas: _DiegeticCanvas = null
var _redraw_accum: float = 0.0
var _anim_time: float = 0.0
var _low_hull_phase: float = 0.0
var _force_redraw: bool = true
var _was_visible: bool = false

# Live telemetry state rendered by _DiegeticCanvas
var _hull_f: float = 1.0
var _shield_f: float = 1.0
var _speed_f: float = 0.62
var _heat_f: float = 0.0
var _boost_f: float = 1.0
var _overheated: bool = false
var _boosting: bool = false
var _cds: Array[float] = [0.0, 0.0, 0.0]
var _ability_specs: Array = [
	{"label": "REPAIR", "max_cd": 14.0, "active": false, "accent": Color(0.90, 0.62, 0.20)},
	{"label": "BOOST", "max_cd": 7.5, "active": false, "accent": Color(0.90, 0.62, 0.20)},
	{"label": "TORPEDO", "max_cd": 8.5, "active": false, "accent": Color(0.90, 0.62, 0.20)},
]
var _fire_link: String = "DUAL"
var _lock_progress: float = 0.0
var _alt_text: String = ""
var _buzz_count: int = 0
var _wing_ripped: bool = false
var _ion_stunned: bool = false
var _ion_was_stunned: bool = false
var _ion_reboot_t: float = 0.0
var _ion_glitch_phase: float = 0.0
var _enemy_count: int = 0
var _power_mode: int = 0
var _power_pips: Dictionary = {"wpn": 4, "eng": 4, "shd": 4, "max": 8, "has_shd": true, "mode": 0}
var _radar_blips: Array[Dictionary] = []


static func resolve_theme_id(p_ship_id: String, ship_info: Dictionary) -> String:
	var sid: String = p_ship_id.to_lower()
	var era: String = str(ship_info.get("era", "gcw")).to_lower()
	var fac: String = str(ship_info.get("faction", "alliance")).to_lower()

	# Specific iconic hero / sub-faction overrides first
	if sid == "snowspeeder":
		return "ot_rebel_hoth"
	if sid == "cloud_car":
		return "ot_bespin"
	if sid == "uwing":
		return "ot_rebel_emerald"
	if sid in ["falcon", "ghost", "yt2400", "moldycrow", "ravenclaw"]:
		return "ot_rebel_corellian"
	if sid in ["firespray", "firespray_boba", "punishing_one", "mist_hunter", "gauntlet"]:
		return "scum_bounty"
	if sid in ["n1", "naboo_cruiser"]:
		return "pt_naboo"
	if sid == "laat":
		return "pt_republic_gunship"
	if sid == "umbaran_fighter":
		return "pt_umbaran"
	if sid == "scimitar" or sid.begins_with("sith_"):
		return "or_sith"
	if sid.begins_with("vong_"):
		return "st_vong"
	if sid.begins_with("fo_tie"):
		return "st_first_order"
	if sid in ["lambda", "sentinel_shuttle", "assault_gunboat", "missile_boat", "vt49", "skipray"]:
		return "ot_empire_shuttle"

	# Era x Faction canonical mapping for all remaining starfighters
	if era == "clone_wars":
		if fac == "empire":
			return "pt_cis"
		return "pt_republic"
	if era == "sequel":
		if fac == "empire":
			return "st_first_order"
		return "st_resistance"
	if era == "old_republic":
		if fac == "empire":
			return "or_sith"
		return "or_republic"
	# Original Trilogy (gcw) default
	if fac == "empire":
		return "ot_empire"
	return "ot_rebel"


static func get_theme_spec(theme_id: String) -> Dictionary:
	match theme_id:
		"ot_rebel_corellian":
			# 1977 ANH Millennium Falcon / Corellian phosphor-green & warm amber-gold CRT
			return {
				"id": "ot_rebel_corellian",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.009, 0.017, 0.011, 1.0),
				"bg_panel": Color(0.011, 0.022, 0.014, 1.0),
				"bg_scope": Color(0.007, 0.016, 0.010, 0.94),
				"bg_scan": Color(0.004, 0.010, 0.006, 0.44),
				"primary": Color(0.42, 0.78, 0.46, 1.0),
				"secondary": Color(0.84, 0.62, 0.24, 1.0),
				"text_hi": Color(0.88, 0.88, 0.78, 1.0),
				"dim": Color(0.16, 0.36, 0.18, 0.90),
				"grid": Color(0.08, 0.20, 0.10, 0.56),
				"warn": Color(0.88, 0.60, 0.20, 1.0),
				"alert": Color(0.88, 0.24, 0.16, 1.0),
				"dash_light": Color(0.56, 0.80, 0.58, 1.0),
				"reticle_col": Color(0.84, 0.78, 0.56, 0.88),
			}
		"ot_rebel_emerald":
			# Rogue One / Squadrons UT-60D U-Wing muted emerald phosphor & warm ochre
			return {
				"id": "ot_rebel_emerald",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.009, 0.020, 0.011, 1.0),
				"bg_panel": Color(0.014, 0.036, 0.018, 1.0),
				"bg_scope": Color(0.009, 0.024, 0.012, 0.94),
				"bg_scan": Color(0.005, 0.012, 0.006, 0.42),
				"primary": Color(0.36, 0.76, 0.42, 1.0),
				"secondary": Color(0.82, 0.64, 0.26, 1.0),
				"text_hi": Color(0.86, 0.90, 0.82, 1.0),
				"dim": Color(0.14, 0.34, 0.17, 0.90),
				"grid": Color(0.07, 0.20, 0.09, 0.58),
				"warn": Color(0.86, 0.62, 0.22, 1.0),
				"alert": Color(0.88, 0.22, 0.16, 1.0),
				"dash_light": Color(0.52, 0.78, 0.56, 1.0),
				"reticle_col": Color(0.84, 0.74, 0.50, 0.88),
			}
		"ot_rebel_hoth":
			# Episode V T-47 Snowspeeder muted Hoth vermilion-crimson & warm cream CRT
			return {
				"id": "ot_rebel_hoth",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.024, 0.008, 0.007, 1.0),
				"bg_panel": Color(0.034, 0.010, 0.009, 1.0),
				"bg_scope": Color(0.026, 0.007, 0.007, 0.94),
				"bg_scan": Color(0.012, 0.004, 0.004, 0.44),
				"primary": Color(0.86, 0.28, 0.18, 1.0),
				"secondary": Color(0.84, 0.64, 0.48, 1.0),
				"text_hi": Color(0.92, 0.86, 0.80, 1.0),
				"dim": Color(0.36, 0.10, 0.08, 0.90),
				"grid": Color(0.18, 0.05, 0.04, 0.60),
				"warn": Color(0.90, 0.56, 0.22, 1.0),
				"alert": Color(0.94, 0.22, 0.14, 1.0),
				"dash_light": Color(0.86, 0.44, 0.32, 1.0),
				"reticle_col": Color(0.90, 0.62, 0.44, 0.88),
			}
		"ot_bespin":
			# Episode V Bespin Storm IV Cloud Car warm ochre-amber & muted slate-teal CRT
			return {
				"id": "ot_bespin",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.018, 0.013, 0.009, 1.0),
				"bg_panel": Color(0.022, 0.016, 0.010, 1.0),
				"bg_scope": Color(0.012, 0.024, 0.028, 0.94),
				"bg_scan": Color(0.010, 0.007, 0.004, 0.42),
				"primary": Color(0.86, 0.58, 0.22, 1.0),
				"secondary": Color(0.42, 0.66, 0.66, 1.0),
				"text_hi": Color(0.90, 0.84, 0.72, 1.0),
				"dim": Color(0.36, 0.23, 0.09, 0.90),
				"grid": Color(0.18, 0.12, 0.05, 0.56),
				"warn": Color(0.88, 0.54, 0.18, 1.0),
				"alert": Color(0.86, 0.24, 0.16, 1.0),
				"dash_light": Color(0.84, 0.62, 0.36, 1.0),
				"reticle_col": Color(0.88, 0.70, 0.40, 0.88),
			}
		"ot_empire":
			# Original Trilogy Sienar TIE Series: stark obsidian, imperial rust-crimson & cold steel
			return {
				"id": "ot_empire",
				"frame_style": "ot_imperial",
				"radar_shape": "oct_imp",
				"reticle_style": "ot_empire",
				"scan_step": 4.0,
				"bg_dark": Color(0.011, 0.010, 0.012, 1.0),
				"bg_panel": Color(0.015, 0.012, 0.014, 1.0),
				"bg_scope": Color(0.010, 0.009, 0.011, 0.96),
				"bg_scan": Color(0.006, 0.005, 0.007, 0.28),
				"primary": Color(0.84, 0.28, 0.18, 1.0),
				"secondary": Color(0.68, 0.72, 0.76, 1.0),
				"text_hi": Color(0.88, 0.90, 0.92, 1.0),
				"dim": Color(0.34, 0.14, 0.12, 0.90),
				"grid": Color(0.16, 0.08, 0.08, 0.56),
				"warn": Color(0.84, 0.48, 0.22, 1.0),
				"alert": Color(0.94, 0.18, 0.14, 1.0),
				"dash_light": Color(0.76, 0.34, 0.26, 1.0),
				"reticle_col": Color(0.86, 0.34, 0.24, 0.88),
			}
		"ot_empire_shuttle":
			# Imperial Navy Shuttles & Heavy Craft (Lambda, Sentinel, Gunboat): cold silver & crimson
			return {
				"id": "ot_empire_shuttle",
				"frame_style": "ot_imperial",
				"radar_shape": "oct_imp",
				"reticle_style": "ot_empire",
				"scan_step": 4.0,
				"bg_dark": Color(0.010, 0.012, 0.015, 1.0),
				"bg_panel": Color(0.014, 0.017, 0.021, 1.0),
				"bg_scope": Color(0.009, 0.011, 0.014, 0.96),
				"bg_scan": Color(0.005, 0.006, 0.008, 0.24),
				"primary": Color(0.74, 0.78, 0.82, 1.0),
				"secondary": Color(0.84, 0.28, 0.20, 1.0),
				"text_hi": Color(0.90, 0.92, 0.94, 1.0),
				"dim": Color(0.28, 0.31, 0.35, 0.90),
				"grid": Color(0.13, 0.15, 0.18, 0.56),
				"warn": Color(0.84, 0.54, 0.24, 1.0),
				"alert": Color(0.92, 0.20, 0.16, 1.0),
				"dash_light": Color(0.68, 0.74, 0.80, 1.0),
				"reticle_col": Color(0.82, 0.86, 0.90, 0.88),
			}
		"pt_republic":
			# Prequel Episodes II-III Jedi & Republic Fleet: sleek pale glacial-blue & silver-ice holo
			return {
				"id": "pt_republic",
				"frame_style": "pt_holo",
				"radar_shape": "circle_holo",
				"reticle_style": "pt_republic",
				"scan_step": 6.0,
				"bg_dark": Color(0.008, 0.018, 0.032, 1.0),
				"bg_panel": Color(0.010, 0.026, 0.046, 1.0),
				"bg_scope": Color(0.007, 0.020, 0.036, 0.94),
				"bg_scan": Color(0.006, 0.016, 0.028, 0.16),
				"primary": Color(0.42, 0.76, 0.90, 1.0),
				"secondary": Color(0.74, 0.84, 0.92, 1.0),
				"text_hi": Color(0.90, 0.95, 0.98, 1.0),
				"dim": Color(0.14, 0.34, 0.48, 0.88),
				"grid": Color(0.07, 0.18, 0.28, 0.48),
				"warn": Color(0.84, 0.64, 0.34, 1.0),
				"alert": Color(0.88, 0.24, 0.28, 1.0),
				"dash_light": Color(0.48, 0.76, 0.90, 1.0),
				"reticle_col": Color(0.56, 0.84, 0.94, 0.86),
			}
		"pt_republic_gunship":
			# Episode II Republic LAAT/i Gunship: matte military ochre-amber & clone tactical sage
			return {
				"id": "pt_republic_gunship",
				"frame_style": "pt_holo",
				"radar_shape": "circle_holo",
				"reticle_style": "pt_republic",
				"scan_step": 6.0,
				"bg_dark": Color(0.014, 0.013, 0.011, 1.0),
				"bg_panel": Color(0.018, 0.016, 0.014, 1.0),
				"bg_scope": Color(0.010, 0.020, 0.016, 0.94),
				"bg_scan": Color(0.008, 0.008, 0.006, 0.18),
				"primary": Color(0.84, 0.56, 0.24, 1.0),
				"secondary": Color(0.46, 0.70, 0.50, 1.0),
				"text_hi": Color(0.88, 0.86, 0.78, 1.0),
				"dim": Color(0.36, 0.24, 0.12, 0.88),
				"grid": Color(0.18, 0.12, 0.06, 0.50),
				"warn": Color(0.88, 0.58, 0.22, 1.0),
				"alert": Color(0.88, 0.24, 0.18, 1.0),
				"dash_light": Color(0.82, 0.70, 0.54, 1.0),
				"reticle_col": Color(0.86, 0.74, 0.50, 0.86),
			}
		"pt_naboo":
			# Episode I Royal Naboo Starfighter & Cruiser: royal cobalt, silver-azure & champagne gold
			return {
				"id": "pt_naboo",
				"frame_style": "pt_naboo",
				"radar_shape": "circle_holo",
				"reticle_style": "pt_republic",
				"scan_step": 6.0,
				"bg_dark": Color(0.012, 0.024, 0.052, 1.0),
				"bg_panel": Color(0.018, 0.042, 0.092, 1.0),
				"bg_scope": Color(0.014, 0.036, 0.084, 0.95),
				"bg_scan": Color(0.008, 0.018, 0.040, 0.14),
				"primary": Color(0.46, 0.76, 0.94, 1.0),
				"secondary": Color(0.82, 0.76, 0.54, 1.0),
				"text_hi": Color(0.92, 0.94, 0.96, 1.0),
				"dim": Color(0.16, 0.34, 0.60, 0.88),
				"grid": Color(0.08, 0.20, 0.38, 0.48),
				"warn": Color(0.86, 0.66, 0.32, 1.0),
				"alert": Color(0.88, 0.28, 0.20, 1.0),
				"dash_light": Color(0.54, 0.78, 0.94, 1.0),
				"reticle_col": Color(0.68, 0.86, 0.96, 0.86),
			}
		"pt_cis":
			# Prequel Separatist CIS Droids & Fleet: pitch-black hexagonal optics, rust-amber & ochre
			return {
				"id": "pt_cis",
				"frame_style": "pt_cis",
				"radar_shape": "hex_cis",
				"reticle_style": "pt_cis",
				"scan_step": 4.0,
				"bg_dark": Color(0.014, 0.010, 0.008, 1.0),
				"bg_panel": Color(0.020, 0.013, 0.010, 1.0),
				"bg_scope": Color(0.012, 0.008, 0.006, 0.96),
				"bg_scan": Color(0.008, 0.005, 0.004, 0.26),
				"primary": Color(0.84, 0.36, 0.16, 1.0),
				"secondary": Color(0.76, 0.56, 0.28, 1.0),
				"text_hi": Color(0.86, 0.80, 0.70, 1.0),
				"dim": Color(0.36, 0.16, 0.08, 0.90),
				"grid": Color(0.18, 0.09, 0.05, 0.56),
				"warn": Color(0.88, 0.52, 0.18, 1.0),
				"alert": Color(0.94, 0.20, 0.14, 1.0),
				"dash_light": Color(0.82, 0.38, 0.20, 1.0),
				"reticle_col": Color(0.88, 0.44, 0.22, 0.88),
			}
		"pt_umbaran":
			# Umbaran Shadow Tech: deep obsidian & ghost-teal hexagonal optics
			return {
				"id": "pt_umbaran",
				"frame_style": "pt_cis",
				"radar_shape": "hex_cis",
				"reticle_style": "pt_cis",
				"scan_step": 5.0,
				"bg_dark": Color(0.006, 0.015, 0.018, 1.0),
				"bg_panel": Color(0.008, 0.022, 0.026, 1.0),
				"bg_scope": Color(0.005, 0.014, 0.018, 0.96),
				"bg_scan": Color(0.004, 0.010, 0.012, 0.20),
				"primary": Color(0.36, 0.76, 0.80, 1.0),
				"secondary": Color(0.68, 0.82, 0.86, 1.0),
				"text_hi": Color(0.86, 0.94, 0.96, 1.0),
				"dim": Color(0.12, 0.32, 0.36, 0.90),
				"grid": Color(0.06, 0.16, 0.18, 0.52),
				"warn": Color(0.76, 0.68, 0.38, 1.0),
				"alert": Color(0.86, 0.26, 0.36, 1.0),
				"dash_light": Color(0.42, 0.76, 0.80, 1.0),
				"reticle_col": Color(0.46, 0.82, 0.86, 0.88),
			}
		"st_resistance":
			# Sequel Resistance T-70 X-Wing: crisp tactical amber & clean alabaster white
			return {
				"id": "st_resistance",
				"frame_style": "st_clean",
				"radar_shape": "circle_holo",
				"reticle_style": "ot_rebel",
				"scan_step": 6.0,
				"bg_dark": Color(0.013, 0.012, 0.011, 1.0),
				"bg_panel": Color(0.018, 0.016, 0.014, 1.0),
				"bg_scope": Color(0.012, 0.011, 0.010, 0.95),
				"bg_scan": Color(0.006, 0.006, 0.005, 0.14),
				"primary": Color(0.88, 0.54, 0.20, 1.0),
				"secondary": Color(0.80, 0.82, 0.82, 1.0),
				"text_hi": Color(0.92, 0.92, 0.90, 1.0),
				"dim": Color(0.36, 0.22, 0.10, 0.88),
				"grid": Color(0.16, 0.11, 0.06, 0.48),
				"warn": Color(0.90, 0.58, 0.20, 1.0),
				"alert": Color(0.92, 0.22, 0.18, 1.0),
				"dash_light": Color(0.84, 0.58, 0.34, 1.0),
				"reticle_col": Color(0.90, 0.64, 0.34, 0.88),
			}
		"st_first_order":
			# Sequel First Order TIEs: jet black, stark glacial white & sharp crimson
			return {
				"id": "st_first_order",
				"frame_style": "st_first_order",
				"radar_shape": "oct_imp",
				"reticle_style": "ot_empire",
				"scan_step": 6.0,
				"bg_dark": Color(0.007, 0.007, 0.009, 1.0),
				"bg_panel": Color(0.011, 0.010, 0.012, 1.0),
				"bg_scope": Color(0.007, 0.007, 0.009, 0.96),
				"bg_scan": Color(0.004, 0.004, 0.005, 0.12),
				"primary": Color(0.90, 0.20, 0.18, 1.0),
				"secondary": Color(0.84, 0.88, 0.90, 1.0),
				"text_hi": Color(0.94, 0.95, 0.96, 1.0),
				"dim": Color(0.34, 0.11, 0.11, 0.90),
				"grid": Color(0.14, 0.07, 0.07, 0.50),
				"warn": Color(0.88, 0.46, 0.26, 1.0),
				"alert": Color(0.96, 0.16, 0.16, 1.0),
				"dash_light": Color(0.80, 0.26, 0.24, 1.0),
				"reticle_col": Color(0.92, 0.24, 0.22, 0.90),
			}
		"st_vong":
			# Yuuzhan Vong organic warm ember & bone vectors
			return {
				"id": "st_vong",
				"frame_style": "pt_cis",
				"radar_shape": "hex_cis",
				"reticle_style": "pt_cis",
				"scan_step": 5.0,
				"bg_dark": Color(0.016, 0.010, 0.008, 1.0),
				"bg_panel": Color(0.022, 0.014, 0.010, 1.0),
				"bg_scope": Color(0.014, 0.009, 0.007, 0.96),
				"bg_scan": Color(0.008, 0.005, 0.004, 0.24),
				"primary": Color(0.82, 0.42, 0.18, 1.0),
				"secondary": Color(0.76, 0.66, 0.50, 1.0),
				"text_hi": Color(0.88, 0.82, 0.70, 1.0),
				"dim": Color(0.34, 0.18, 0.10, 0.90),
				"grid": Color(0.18, 0.10, 0.06, 0.54),
				"warn": Color(0.88, 0.52, 0.20, 1.0),
				"alert": Color(0.92, 0.22, 0.14, 1.0),
				"dash_light": Color(0.78, 0.46, 0.26, 1.0),
				"reticle_col": Color(0.84, 0.52, 0.28, 0.88),
			}
		"or_republic":
			# Old Republic (Aurek, Ebon Hawk): antique brass-gold & muted holocron teal
			return {
				"id": "or_republic",
				"frame_style": "pt_holo",
				"radar_shape": "circle_holo",
				"reticle_style": "pt_republic",
				"scan_step": 5.0,
				"bg_dark": Color(0.011, 0.015, 0.017, 1.0),
				"bg_panel": Color(0.015, 0.020, 0.023, 1.0),
				"bg_scope": Color(0.009, 0.014, 0.016, 0.95),
				"bg_scan": Color(0.006, 0.009, 0.010, 0.18),
				"primary": Color(0.82, 0.66, 0.34, 1.0),
				"secondary": Color(0.40, 0.68, 0.70, 1.0),
				"text_hi": Color(0.90, 0.86, 0.76, 1.0),
				"dim": Color(0.32, 0.27, 0.15, 0.88),
				"grid": Color(0.14, 0.16, 0.14, 0.50),
				"warn": Color(0.88, 0.58, 0.22, 1.0),
				"alert": Color(0.88, 0.24, 0.18, 1.0),
				"dash_light": Color(0.78, 0.68, 0.46, 1.0),
				"reticle_col": Color(0.84, 0.72, 0.44, 0.88),
			}
		"or_sith":
			# Sith Empire & Scimitar: austere blood-crimson & ash-silver on pitch obsidian
			return {
				"id": "or_sith",
				"frame_style": "pt_cis",
				"radar_shape": "hex_cis",
				"reticle_style": "pt_cis",
				"scan_step": 4.0,
				"bg_dark": Color(0.013, 0.006, 0.007, 1.0),
				"bg_panel": Color(0.018, 0.008, 0.009, 1.0),
				"bg_scope": Color(0.011, 0.005, 0.006, 0.96),
				"bg_scan": Color(0.008, 0.003, 0.004, 0.24),
				"primary": Color(0.88, 0.18, 0.16, 1.0),
				"secondary": Color(0.66, 0.58, 0.56, 1.0),
				"text_hi": Color(0.88, 0.84, 0.82, 1.0),
				"dim": Color(0.34, 0.09, 0.09, 0.90),
				"grid": Color(0.18, 0.05, 0.05, 0.56),
				"warn": Color(0.86, 0.42, 0.20, 1.0),
				"alert": Color(0.96, 0.14, 0.14, 1.0),
				"dash_light": Color(0.80, 0.20, 0.18, 1.0),
				"reticle_col": Color(0.90, 0.22, 0.20, 0.88),
			}
		"scum_bounty":
			# Slave I / Bounty Hunters: deep ember-crimson & burnished ochre on smoked black glass
			return {
				"id": "scum_bounty",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.015, 0.008, 0.006, 1.0),
				"bg_panel": Color(0.020, 0.010, 0.007, 1.0),
				"bg_scope": Color(0.014, 0.007, 0.005, 0.95),
				"bg_scan": Color(0.009, 0.004, 0.003, 0.40),
				"primary": Color(0.88, 0.30, 0.14, 1.0),
				"secondary": Color(0.84, 0.56, 0.22, 1.0),
				"text_hi": Color(0.90, 0.84, 0.74, 1.0),
				"dim": Color(0.34, 0.12, 0.06, 0.90),
				"grid": Color(0.16, 0.06, 0.04, 0.58),
				"warn": Color(0.88, 0.54, 0.18, 1.0),
				"alert": Color(0.94, 0.20, 0.14, 1.0),
				"dash_light": Color(0.84, 0.46, 0.26, 1.0),
				"reticle_col": Color(0.88, 0.54, 0.28, 0.88),
			}
		_:
			# "ot_rebel": Classic 1977-1983 Rebel Alliance CRT (X-Wing, Y-Wing, A-Wing, B-Wing, E-Wing)
			# Iconic ANH Death Star targeting-computer amber-gold + muted phosphor sage!
			return {
				"id": "ot_rebel",
				"frame_style": "ot_crt",
				"radar_shape": "circle_crt",
				"reticle_style": "ot_rebel",
				"scan_step": 3.0,
				"bg_dark": Color(0.016, 0.013, 0.008, 1.0),
				"bg_panel": Color(0.020, 0.016, 0.009, 1.0),
				"bg_scope": Color(0.014, 0.012, 0.007, 0.94),
				"bg_scan": Color(0.009, 0.007, 0.004, 0.44),
				"primary": Color(0.90, 0.62, 0.20, 1.0),
				"secondary": Color(0.46, 0.72, 0.44, 1.0),
				"text_hi": Color(0.92, 0.87, 0.74, 1.0),
				"dim": Color(0.38, 0.25, 0.09, 0.90),
				"grid": Color(0.18, 0.13, 0.05, 0.58),
				"warn": Color(0.92, 0.54, 0.18, 1.0),
				"alert": Color(0.88, 0.22, 0.16, 1.0),
				"dash_light": Color(0.84, 0.64, 0.36, 1.0),
				"reticle_col": Color(0.90, 0.72, 0.42, 0.88),
			}


func get_mode() -> String:
	return _mode


func get_layout_id() -> String:
	return _layout_id


func get_theme_id() -> String:
	return _theme_id


func get_theme() -> Dictionary:
	return _theme


func is_active() -> bool:
	return _active


func is_native_mode() -> bool:
	return _mode.ends_with("_native")


func get_viewport_texture() -> ViewportTexture:
	if _vp != null and is_instance_valid(_vp):
		return _vp.get_texture()
	return null


func setup(p_ship_id: String, cockpit_root: Node3D, cockpit_spec: Dictionary) -> void:
	_ship_id = p_ship_id
	var ship_info: Dictionary = ShipCatalog.get_ship(p_ship_id)
	_ship_label = str(ship_info.get("name", p_ship_id)).to_upper()
	_silhouette_type = _classify_silhouette(p_ship_id)
	_theme_id = resolve_theme_id(p_ship_id, ship_info)
	_theme = get_theme_spec(_theme_id)
	_accent = _theme["primary"] as Color

	var glb_path: String = str(cockpit_spec.get("glb", ""))
	var native_targets: Array[Dictionary] = []
	if cockpit_root != null:
		native_targets = _find_native_hud_surfaces(cockpit_root)

	if not native_targets.is_empty():
		_mode = _detect_native_mode(glb_path, native_targets)
		_layout_id = _mode
	else:
		_mode = "cockpit_custom"
		_layout_id = _resolve_custom_layout_id(glb_path)

	_create_viewport()

	if is_native_mode():
		_bind_native_hud(native_targets)
	else:
		_build_custom_console(_layout_id)

	_active = true
	_force_redraw = false
	_was_visible = is_visible_in_tree()
	_trigger_viewport_redraw()


func _detect_native_mode(glb_path: String, targets: Array[Dictionary]) -> String:
	var glb_low: String = glb_path.to_lower()
	if "cockpits/n1.glb" in glb_low:
		return "n1_native"
	if "cockpits/snowspeeder.glb" in glb_low:
		return "snowspeeder_native"
	if "cockpits/cloud_car.glb" in glb_low:
		return "cloud_car_native"
	if "cockpits/awing.glb" in glb_low:
		return "awing_native"
	if "cockpits/vwing.glb" in glb_low:
		return "vwing_native"
	if "cockpits/bwing.glb" in glb_low:
		return "bwing_native"
	if "cockpits/gauntlet.glb" in glb_low:
		return "gauntlet_native"
	if "cockpits/delta7.glb" in glb_low:
		return "delta7_native"
	if "cockpits/firespray.glb" in glb_low:
		return "firespray_native"
	if "cockpits/uwing.glb" in glb_low:
		return "uwing_native"
	if "cockpits/arc170.glb" in glb_low:
		return "arc170_native"
	if "cockpits/ghost.glb" in glb_low:
		return "ghost_native"
	if "cockpits/ewing.glb" in glb_low:
		return "ewing_native"
	if "cockpits/lambda.glb" in glb_low:
		return "lambda_native"
	if "cockpits/v19.glb" in glb_low:
		return "v19_native"
	if "cockpits/z95.glb" in glb_low:
		return "z95_native"
	if "cockpits/razor_crest.glb" in glb_low:
		return "razor_crest_native"
	if "cockpits/starfighter.glb" in glb_low:
		return "xwing_native"
	if ("cockpits/tie_interceptor.glb" in glb_low) or ("cockpits/tie_bomber.glb" in glb_low) or ("cockpits/tie_phantom.glb" in glb_low):
		return "tie_native"
	if "cockpits/ywing.glb" in glb_low:
		return "ywing_native"
	if "cockpits/laat.glb" in glb_low:
		return "laat_native"
	for t in targets:
		var sm: StandardMaterial3D = t["mat"] as StandardMaterial3D
		if sm == null:
			continue
		var mlow: String = sm.resource_name.to_lower()
		if "delta7" in mlow:
			return "delta7_native"
		if "firespray" in mlow:
			return "firespray_native"
		if "uwing" in mlow:
			return "uwing_native"
		if "arc170" in mlow:
			return "arc170_native"
		if "snowspeeder" in mlow:
			return "snowspeeder_native"
		if "cloudcar" in mlow or "cloud_car" in mlow:
			return "cloud_car_native"
		if "ghost" in mlow:
			return "ghost_native"
		if "ewing" in mlow:
			return "ewing_native"
		if "lambda" in mlow:
			return "lambda_native"
		if "v19" in mlow:
			return "v19_native"
		if "vwing" in mlow:
			return "vwing_native"
		if "n1_cockpit" in mlow or mlow.begins_with("n1_"):
			return "n1_native"
		if "laat" in mlow:
			return "laat_native"
		if "x-wing" in mlow:
			return "xwing_native"
		if "tie" in mlow:
			return "tie_native"
		if "y-wing" in mlow:
			return "ywing_native"
		if ("b-wing" in mlow) or ("bwing" in mlow):
			return "bwing_native"
		if "gauntlet" in mlow:
			return "gauntlet_native"
		if "z95" in mlow or "z-95" in mlow:
			return "z95_native"
		if "razorcrest" in mlow or "razor_crest" in mlow:
			return "razor_crest_native"
		if ("a-wing" in mlow) or ("awing" in mlow):
			return "awing_native"
	return "awing_native"


func _resolve_custom_layout_id(glb_path: String) -> String:
	var glb_low: String = glb_path.to_lower()
	if "cockpits/falcon.glb" in glb_low:
		return "falcon"
	if "cockpits/bwing.glb" in glb_low:
		return "bwing"
	if "cockpits/lambda.glb" in glb_low:
		return "lambda"
	if ("cockpits/eta2_anakin.glb" in glb_low) or ("cockpits/eta2_obiwan.glb" in glb_low):
		return "eta2"
	if "cockpits/delta7.glb" in glb_low:
		return "delta7"
	if "cockpits/snowspeeder.glb" in glb_low:
		return "snowspeeder"
	if "cockpits/cloud_car.glb" in glb_low:
		return "cloud_car"
	if "cockpits/v19.glb" in glb_low:
		return "v19"
	return "lambda"


func _create_viewport() -> void:
	if _vp != null and is_instance_valid(_vp):
		_vp.queue_free()
	_vp = SubViewport.new()
	_vp.name = "DiegeticHUDViewport"
	_vp.disable_3d = true
	_vp.handle_input_locally = false
	_vp.gui_disable_input = true
	_vp.msaa_2d = Viewport.MSAA_DISABLED
	_vp.render_target_clear_mode = SubViewport.CLEAR_MODE_ALWAYS
	if is_native_mode():
		_vp.size = Vector2i(512, 512)
		_vp.transparent_bg = false
	elif _layout_id == "cloud_car":
		_vp.size = Vector2i(320, 448)
		_vp.transparent_bg = true
	elif _layout_id == "v19":
		_vp.size = Vector2i(512, 352)
		_vp.transparent_bg = true
	else:
		_vp.size = Vector2i(768, 256)
		_vp.transparent_bg = true
	_vp.render_target_update_mode = SubViewport.UPDATE_ONCE

	_canvas = _DiegeticCanvas.new()
	_canvas.name = "DiegeticHUDCanvas"
	_canvas.owner_hud = self
	_canvas.position = Vector2.ZERO
	_canvas.size = Vector2(_vp.size)
	_canvas.custom_minimum_size = Vector2(_vp.size)
	_canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_vp.add_child(_canvas)
	add_child(_vp)


func _find_native_hud_surfaces(cockpit_root: Node3D) -> Array[Dictionary]:
	var found: Array[Dictionary] = []
	var stack: Array[Node] = [cockpit_root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n == self:
			continue
		if n is MeshInstance3D:
			var mi := n as MeshInstance3D
			var nlow: String = mi.name.to_lower()
			if ("canopy" in nlow) or ("glass" in nlow) or ("window" in nlow):
				pass
			elif mi.mesh != null:
				for s in range(mi.mesh.get_surface_count()):
					var mat := mi.get_active_material(s)
					if mat is StandardMaterial3D:
						var sm := mat as StandardMaterial3D
						var mlow: String = sm.resource_name.to_lower()
						if ("glass" in mlow) or ("canopy" in mlow) or ("window" in mlow):
							continue
						if ("hud" in mlow) or ("hud" in nlow):
							found.append({"mesh_inst": mi, "surface": s, "mat": sm})
		for ch in n.get_children():
			stack.append(ch)
	return found


func _bind_native_hud(targets: Array[Dictionary]) -> void:
	if _vp == null:
		return
	var vp_tex: ViewportTexture = _vp.get_texture()
	for t in targets:
		var mi: MeshInstance3D = t["mesh_inst"] as MeshInstance3D
		var surf_idx: int = int(t["surface"])
		var src_mat: StandardMaterial3D = t["mat"] as StandardMaterial3D
		if mi == null or not is_instance_valid(mi) or src_mat == null:
			continue
		var dup := src_mat.duplicate() as StandardMaterial3D
		dup.resource_name = src_mat.resource_name
		dup.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
		dup.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY
		dup.cull_mode = BaseMaterial3D.CULL_DISABLED
		dup.albedo_texture = vp_tex
		dup.albedo_color = Color(0.14, 0.15, 0.16, 1.0)
		dup.emission_enabled = true
		dup.emission_texture = vp_tex
		dup.emission = Color.WHITE
		dup.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
		dup.emission_energy_multiplier = 0.86
		dup.roughness = 0.22
		dup.metallic = 0.04
		dup.metallic_specular = 0.45
		dup.clearcoat_enabled = true
		dup.clearcoat = 0.42
		dup.clearcoat_roughness = 0.10
		dup.normal_enabled = false
		dup.detail_enabled = false
		dup.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
		mi.set_surface_override_material(surf_idx, dup)


func _get_custom_panel_defs(layout_id: String) -> Dictionary:
	match layout_id:
		"falcon":
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.160, -0.074, -0.52), "rot": Vector3(-22.0, 14.0, 0.0), "size": Vector2(0.142, 0.102), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.066, -0.51), "rot": Vector3(-18.0, 0.0, 0.0), "size": Vector2(0.152, 0.088), "u0": 2.0 / 3.0, "u1": 1.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.162, -0.074, -0.52), "rot": Vector3(-22.0, -14.0, 0.0), "size": Vector2(0.148, 0.102), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
				],
			}
		"bwing":
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.148, -0.140, -0.43), "rot": Vector3(-22.0, 22.0, 0.0), "size": Vector2(0.122, 0.086), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.122, -0.415), "rot": Vector3(-18.0, 0.0, 0.0), "size": Vector2(0.142, 0.086), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.148, -0.140, -0.43), "rot": Vector3(-22.0, -22.0, 0.0), "size": Vector2(0.122, 0.086), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"eta2":
			return {
				"frameless": true,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.132, 0.074, -0.53), "rot": Vector3(-16.0, 18.0, 0.0), "size": Vector2(0.114, 0.082), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, 0.062, -0.51), "rot": Vector3(-20.0, 0.0, 0.0), "size": Vector2(0.136, 0.080), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.132, 0.074, -0.53), "rot": Vector3(-16.0, -18.0, 0.0), "size": Vector2(0.114, 0.082), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"delta7":
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.128, -0.136, -0.42), "rot": Vector3(-18.0, 22.0, 0.0), "size": Vector2(0.108, 0.078), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.128, -0.405), "rot": Vector3(-20.0, 0.0, 0.0), "size": Vector2(0.128, 0.076), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.128, -0.136, -0.42), "rot": Vector3(-18.0, -22.0, 0.0), "size": Vector2(0.108, 0.078), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"snowspeeder":
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.270, -0.220, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.245, 0.165), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.215, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.270, 0.165), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.270, -0.220, -1.25), "rot": Vector3(-8.0, 0.0, 0.0), "size": Vector2(0.245, 0.165), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}
		"cloud_car":
			return {
				"frameless": false,
				"opaque": true,
				"panels": [
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.295, -0.525), "rot": Vector3(-24.5, 0.0, 0.0), "size": Vector2(0.162, 0.224), "u0": 0.0, "u1": 1.0},
				],
			}
		"v19":
			return {
				"frameless": false,
				"opaque": true,
				"panels": [
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.194, -0.520), "rot": Vector3(-44.0, 0.0, 0.0), "size": Vector2(0.340, 0.228), "u0": 0.0, "u1": 1.0},
				],
			}
		_:
			return {
				"frameless": false,
				"panels": [
					{"name": "CockpitPanelLeft", "bezel": "CockpitBezelLeft", "pos": Vector3(-0.205, -0.220, -0.52), "rot": Vector3(-24.0, 10.0, 0.0), "size": Vector2(0.165, 0.105), "u0": 0.0, "u1": 1.0 / 3.0},
					{"name": "CockpitPanelCenter", "bezel": "CockpitBezelCenter", "pos": Vector3(0.0, -0.228, -0.50), "rot": Vector3(-24.0, 0.0, 0.0), "size": Vector2(0.195, 0.105), "u0": 1.0 / 3.0, "u1": 2.0 / 3.0},
					{"name": "CockpitPanelRight", "bezel": "CockpitBezelRight", "pos": Vector3(0.205, -0.220, -0.52), "rot": Vector3(-24.0, -10.0, 0.0), "size": Vector2(0.165, 0.105), "u0": 2.0 / 3.0, "u1": 1.0},
				],
			}


func _build_custom_console(layout_id: String) -> void:
	if _vp == null:
		return
	var cfg: Dictionary = _get_custom_panel_defs(layout_id)
	var frameless: bool = bool(cfg.get("frameless", false))
	var is_opaque: bool = bool(cfg.get("opaque", false))
	var defs: Array = cfg.get("panels", [])

	var vp_tex: ViewportTexture = _vp.get_texture()
	var panel_mat := StandardMaterial3D.new()
	panel_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if is_opaque:
		panel_mat.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED
		panel_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY
		panel_mat.albedo_color = Color(0.95, 0.95, 0.95, 1.0)
	else:
		panel_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		panel_mat.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
		panel_mat.albedo_color = Color(0.95, 0.95, 0.95, 0.94 if not frameless else 0.86)
	panel_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	panel_mat.albedo_texture = vp_tex
	panel_mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
	panel_mat.render_priority = 3

	var bezel_mat: StandardMaterial3D = null
	if not frameless:
		var dim_col: Color = _theme.get("dim", _accent) as Color
		bezel_mat = StandardMaterial3D.new()
		bezel_mat.albedo_color = Color(0.048, 0.052, 0.058, 1.0)
		bezel_mat.metallic = 0.72
		bezel_mat.roughness = 0.42
		bezel_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		bezel_mat.emission_enabled = true
		bezel_mat.emission = dim_col * 0.12
		bezel_mat.emission_energy_multiplier = 0.35

	for d in defs:
		var sz: Vector2 = d["size"] as Vector2
		var panel := MeshInstance3D.new()
		panel.name = str(d["name"])
		panel.mesh = _build_chamfered_quad_mesh(sz.x, sz.y, float(d["u0"]), float(d["u1"]))
		panel.material_override = panel_mat
		panel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		panel.position = d["pos"] as Vector3
		panel.rotation_degrees = d["rot"] as Vector3
		add_child(panel)

		if not frameless and bezel_mat != null:
			var bezel := MeshInstance3D.new()
			bezel.name = str(d["bezel"])
			bezel.mesh = _build_beveled_bezel_mesh(sz.x, sz.y)
			bezel.material_override = bezel_mat
			bezel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			panel.add_child(bezel)


func _chamfer_ring_points(w: float, h: float, ch: float) -> Array[Vector2]:
	var hw: float = w * 0.5
	var hh: float = h * 0.5
	return [
		Vector2(-hw + ch, hh),
		Vector2(hw - ch, hh),
		Vector2(hw, hh - ch),
		Vector2(hw, -hh + ch),
		Vector2(hw - ch, -hh),
		Vector2(-hw + ch, -hh),
		Vector2(-hw, -hh + ch),
		Vector2(-hw, hh - ch),
	]


func _build_chamfered_quad_mesh(w: float, h: float, u0: float, u1: float) -> ArrayMesh:
	var ch: float = minf(w, h) * 0.068
	var ring: Array[Vector2] = _chamfer_ring_points(w, h, ch)
	var hw: float = w * 0.5
	var hh: float = h * 0.5

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var uvs := PackedVector2Array()

	var center_v := Vector3(0.0, 0.0, 0.0)
	var center_uv := Vector2((u0 + u1) * 0.5, 0.5)
	var fwd_n := Vector3(0.0, 0.0, 1.0)

	for i in range(ring.size()):
		var p0: Vector2 = ring[i]
		var p1: Vector2 = ring[(i + 1) % ring.size()]
		var uv0 := Vector2(lerpf(u0, u1, (p0.x + hw) / w), (hh - p0.y) / h)
		var uv1 := Vector2(lerpf(u0, u1, (p1.x + hw) / w), (hh - p1.y) / h)
		verts.append(center_v)
		verts.append(Vector3(p0.x, p0.y, 0.0))
		verts.append(Vector3(p1.x, p1.y, 0.0))
		norms.append(fwd_n)
		norms.append(fwd_n)
		norms.append(fwd_n)
		uvs.append(center_uv)
		uvs.append(uv0)
		uvs.append(uv1)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


func _build_beveled_bezel_mesh(w: float, h: float) -> ArrayMesh:
	var ch: float = minf(w, h) * 0.068
	var rim_front: float = 0.0040
	var rim_outer: float = 0.0072
	var inner_r: Array[Vector2] = _chamfer_ring_points(w - 0.001, h - 0.001, ch)
	var mid_r: Array[Vector2] = _chamfer_ring_points(w + rim_front * 2.0, h + rim_front * 2.0, ch + rim_front * 0.72)
	var outer_r: Array[Vector2] = _chamfer_ring_points(w + rim_outer * 2.0, h + rim_outer * 2.0, ch + rim_outer * 0.72)

	var verts := PackedVector3Array()
	var norms := PackedVector3Array()

	var z_inner: float = -0.0024
	var z_front: float = 0.0014
	var z_outer: float = -0.0032

	var count: int = inner_r.size()
	for i in range(count):
		var j: int = (i + 1) % count
		var in0 := Vector3(inner_r[i].x, inner_r[i].y, z_inner)
		var in1 := Vector3(inner_r[j].x, inner_r[j].y, z_inner)
		var md0 := Vector3(mid_r[i].x, mid_r[i].y, z_front)
		var md1 := Vector3(mid_r[j].x, mid_r[j].y, z_front)
		var ou0 := Vector3(outer_r[i].x, outer_r[i].y, z_outer)
		var ou1 := Vector3(outer_r[j].x, outer_r[j].y, z_outer)
		var quads: Array = [[in0, md0, md1, in1], [md0, ou0, ou1, md1]]
		for q in quads:
			var a: Vector3 = q[0] as Vector3
			var b: Vector3 = q[1] as Vector3
			var c: Vector3 = q[2] as Vector3
			var d: Vector3 = q[3] as Vector3
			var n: Vector3 = (c - a).cross(b - a).normalized()
			if n.length_squared() < 0.001:
				n = Vector3(0.0, 0.0, 1.0)
			verts.append(a)
			verts.append(b)
			verts.append(c)
			norms.append(n)
			norms.append(n)
			norms.append(n)
			verts.append(a)
			verts.append(c)
			verts.append(d)
			norms.append(n)
			norms.append(n)
			norms.append(n)

	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = norms
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return am


func _classify_silhouette(p_ship_id: String) -> String:
	var sid: String = p_ship_id.to_lower()
	if sid in ["awing", "aurek"]:
		return "awing"
	if sid.begins_with("tie_") or sid.begins_with("fo_tie") or sid in ["clawcraft", "sith_fighter", "sith_interceptor", "sith_bomber"]:
		return "tie"
	if sid == "ewing":
		return "ewing"
	if sid in ["xwing", "xwing_t70", "xwing_t70_blue", "xwing_t70_orange", "xj_wing", "z95", "arc170"]:
		return "xwing"
	if sid.begins_with("eta2_") or sid in ["delta7", "delta7b", "vwing", "n1", "naboo_cruiser", "v19"]:
		return "delta"
	if sid == "ghost":
		return "ghost"
	if sid in ["falcon", "ebon_hawk", "yt2400", "moldycrow", "ravenclaw", "punishing_one"]:
		return "freighter"
	if sid == "laat":
		return "laat"
	if sid in ["firespray", "firespray_boba"]:
		return "firespray"
	if sid == "uwing":
		return "uwing"
	if sid in ["lambda", "sentinel_shuttle", "nu_shuttle", "t6_shuttle", "cis_shuttle", "gauntlet", "mist_hunter", "assault_gunboat", "missile_boat"]:
		return "shuttle"
	if sid in ["ywing", "btlb_ywing", "bwing", "snowspeeder", "cloud_car"]:
		return "ywing"
	if sid in ["vulture", "vulture_tpm", "tridroid", "hyena", "nantex", "belbullab22", "umbaran_fighter"]:
		return "droid"
	return "default"


func update_telemetry(
	player: Node3D,
	contacts: Array,
	hull_f: float,
	shield_f: float,
	speed_f: float,
	heat_f: float,
	overheated: bool,
	boosting: bool,
	cds: Array,
	ability_specs: Array,
	fire_link: String,
	lock_progress: float,
	alt_text: String,
	buzz_count: int
) -> void:
	if not _active:
		return
	_hull_f = clampf(hull_f, 0.0, 1.0)
	_shield_f = clampf(shield_f, 0.0, 1.0)
	_speed_f = clampf(speed_f, 0.0, 1.0)
	_heat_f = clampf(heat_f, 0.0, 1.0)
	_overheated = overheated
	_boosting = boosting
	_fire_link = fire_link.to_upper() if not fire_link.is_empty() else "DUAL"
	_lock_progress = clampf(lock_progress, 0.0, 1.0)
	_alt_text = alt_text
	_buzz_count = maxi(0, buzz_count)

	var bst_e: float = 1.0
	var bst_min: float = 0.25
	var drf_act: bool = false
	if player != null and is_instance_valid(player):
		if player.has_method("get_boost_energy"):
			bst_e = clampf(float(player.call("get_boost_energy")), 0.0, 1.0)
		if player.has_method("get_boost_min_ignite"):
			bst_min = clampf(float(player.call("get_boost_min_ignite")), 0.05, 0.8)
		if player.has_method("is_drift_active"):
			drf_act = bool(player.call("is_drift_active"))
		if player.has_method("get_power_mode"):
			_power_mode = int(player.call("get_power_mode"))
		if player.has_method("get_power_pips"):
			_power_pips = player.call("get_power_pips") as Dictionary
		_wing_ripped = player.has_method("is_wing_ripped") and bool(player.call("is_wing_ripped"))
		_ion_stunned = player.has_method("is_ion_stunned") and bool(player.call("is_ion_stunned"))
		if _ion_stunned:
			_ion_was_stunned = true
			_ion_reboot_t = 0.0
			_ion_glitch_phase += 0.38
		elif _ion_was_stunned:
			_ion_was_stunned = false
			_ion_reboot_t = 0.68
		elif _ion_reboot_t > 0.0:
			_ion_reboot_t = maxf(0.0, _ion_reboot_t - 0.048)

	if cds.size() >= 1:
		_cds[0] = maxf(0.0, float(cds[0]))
	if cds.size() >= 2:
		_cds[1] = maxf(0.0, float(cds[1]))
	if cds.size() >= 3:
		_cds[2] = maxf(0.0, float(cds[2]))

	if ability_specs.size() == 3:
		_ability_specs = ability_specs
	elif ability_specs.size() == 2:
		var boost_spec: Dictionary = {
			"label": "DRIFT" if drf_act else "BOOST",
			"max_cd": 1.0,
			"active": _boosting or drf_act,
			"accent": Color(0.36, 0.88, 1.0),
			"icon_kind": "boost",
		}
		_ability_specs = [ability_specs[0], ability_specs[1], boost_spec]
		_cds[2] = 0.0 if (bst_e >= bst_min or _boosting or drf_act) else clampf(1.0 - bst_e, 0.0, 1.0)

	_boost_f = bst_e

	_radar_blips.clear()
	_enemy_count = 0
	if player != null and is_instance_valid(player):
		var ppos: Vector3 = player.global_position
		var pfwd: Vector3 = -player.global_transform.basis.z
		var pright: Vector3 = player.global_transform.basis.x
		var lock_tgt: Variant = player.get("locked_target")
		for c in contacts:
			if not (c is Dictionary):
				continue
			var n: Node3D = c.get("node", null) as Node3D
			if n == null or not is_instance_valid(n):
				continue
			if n.get("alive") != null and not bool(n.get("alive")):
				continue
			var team: String = str(c.get("team", "enemy"))
			if team == "enemy":
				_enemy_count += 1
			if _radar_blips.size() >= MAX_RADAR_BLIPS:
				continue
			var rel: Vector3 = n.global_position - ppos
			var rx: float = rel.dot(pright) / RADAR_RANGE
			var ry: float = -rel.dot(pfwd) / RADAR_RANGE
			var mag: float = sqrt(rx * rx + ry * ry)
			if mag > 0.88:
				rx = rx / mag * 0.88
				ry = ry / mag * 0.88
			var is_lck: bool = (lock_tgt != null and n == lock_tgt)
			_radar_blips.append({"x": rx, "y": ry, "team": team, "locked": is_lck})


func _trigger_viewport_redraw() -> void:
	if _vp == null or _canvas == null or not is_instance_valid(_vp) or not is_instance_valid(_canvas):
		return
	_canvas.queue_redraw()
	_vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_vp.render_target_update_mode = SubViewport.UPDATE_ONCE


func _process(delta: float) -> void:
	if not _active or _vp == null or _canvas == null:
		return
	if not is_visible_in_tree():
		_was_visible = false
		return
	if not _was_visible:
		_was_visible = true
		_force_redraw = true
	_anim_time += delta
	if _hull_f <= LOW_HULL_THRESHOLD:
		var sev: float = clampf((LOW_HULL_THRESHOLD - _hull_f) / 0.20, 0.0, 1.0)
		var hz: float = lerpf(1.6, 3.2, sev)
		_low_hull_phase = fmod(_low_hull_phase + delta * hz * TAU, TAU)
	else:
		_low_hull_phase = 0.0
	_redraw_accum += delta
	if _force_redraw or _redraw_accum >= REDRAW_INTERVAL:
		_redraw_accum = 0.0
		_force_redraw = false
		_trigger_viewport_redraw()


static func _short_ability_code(lbl: String) -> String:
	var u: String = lbl.to_upper().strip_edges()
	if u == "REPAIR":
		return "REP"
	if u == "BOOST":
		return "BST"
	if u == "TORPEDO":
		return "TRP"
	if u == "RAPID" or u == "RAPID_FIRE":
		return "RPD"
	if u == "SEISMIC":
		return "SEI"
	if u == "BEAM":
		return "BEM"
	if u.length() >= 3:
		return u.left(3)
	return u if not u.is_empty() else "SYS"


class _DiegeticCanvas extends Control:
	var owner_hud: Node3D = null

	func _th() -> Dictionary:
		if owner_hud != null and owner_hud._theme is Dictionary and not (owner_hud._theme as Dictionary).is_empty():
			return owner_hud._theme
		return CockpitDiegeticHUD.get_theme_spec("ot_rebel")

	func _draw() -> void:
		if owner_hud == null:
			return
		var font: Font = ThemeDB.fallback_font
		match owner_hud._mode:
			"awing_native":
				_draw_awing_native(font)
			"n1_native":
				_draw_n1_native(font)
			"snowspeeder_native":
				_draw_snowspeeder_native(font)
			"cloud_car_native":
				_draw_cloud_car_native(font)
			"xwing_native":
				_draw_xwing_native(font)
			"tie_native":
				_draw_tie_native(font)
			"ywing_native":
				_draw_ywing_native(font)
			"bwing_native":
				_draw_bwing_native(font)
			"laat_native":
				_draw_laat_native(font)
			"delta7_native":
				_draw_delta7_native(font)
			"firespray_native":
				_draw_firespray_native(font)
			"arc170_native":
				_draw_arc170_native(font)
			"uwing_native":
				_draw_uwing_native(font)
			"ghost_native":
				_draw_ghost_native(font)
			"ewing_native":
				_draw_ewing_native(font)
			"lambda_native":
				_draw_lambda_native(font)
			"v19_native":
				_draw_v19_native(font)
			"vwing_native":
				_draw_vwing_native(font)
			"gauntlet_native":
				_draw_gauntlet_native(font)
			"z95_native":
				_draw_z95_native(font)
			"razor_crest_native":
				_draw_razor_crest_native(font)
			_:
				if owner_hud._layout_id == "cloud_car":
					_draw_cloud_car_vertical(font)
				elif owner_hud._layout_id == "v19":
					_draw_v19_console(font)
				else:
					_draw_custom_3panel(font)
		if owner_hud._hull_f <= CockpitDiegeticHUD.LOW_HULL_THRESHOLD:
			_draw_low_hull_warning_overlays(font)
		if owner_hud._ion_stunned or owner_hud._ion_reboot_t > 0.005:
			_draw_ion_emp_glitch_overlay(font)

	func _low_hull_pulse() -> float:
		if owner_hud == null or owner_hud._hull_f > CockpitDiegeticHUD.LOW_HULL_THRESHOLD:
			return 0.0
		var sev: float = clampf((CockpitDiegeticHUD.LOW_HULL_THRESHOLD - owner_hud._hull_f) / 0.20, 0.0, 1.0)
		var raw_s: float = 0.5 + 0.5 * sin(owner_hud._low_hull_phase)
		return pow(raw_s, lerpf(1.45, 2.0, sev))

	# Theme-disciplined status ink helpers (NEVER inject off-palette rainbow colors!)
	func _hull_color(hf: float) -> Color:
		var th: Dictionary = _th()
		if hf > 0.55:
			return th["secondary"] as Color
		if hf > CockpitDiegeticHUD.LOW_HULL_THRESHOLD:
			return th["warn"] as Color
		var al: Color = th["alert"] as Color
		var p: float = _low_hull_pulse()
		return al.lerp(Color(1.0, 0.14, 0.10, 1.0), 0.50 + 0.50 * p)

	func _heat_color(heat_f: float, ovht: bool, t: float) -> Color:
		var th: Dictionary = _th()
		var al: Color = th["alert"] as Color
		if ovht:
			var p: float = 0.58 + 0.42 * sin(t * 16.0)
			return Color(al.r, al.g * p, al.b * p, 1.0)
		if heat_f > 0.65:
			return th["warn"] as Color
		return th["primary"] as Color

	func _shield_color(sf: float, t: float) -> Color:
		var th: Dictionary = _th()
		var pr: Color = th["primary"] as Color
		var al: Color = th["alert"] as Color
		if sf < 0.20:
			var p: float = 0.50 + 0.50 * sin(t * 10.0)
			return pr.lerp(al, p)
		return pr

	func _speed_color() -> Color:
		var th: Dictionary = _th()
		return (th["text_hi"] as Color) if owner_hud._boosting else (th["primary"] as Color)

	func _active_alert(t: float) -> Dictionary:
		var th: Dictionary = _th()
		var al_c: Color = th["alert"] as Color
		var wn_c: Color = th["warn"] as Color
		var hi_c: Color = th["text_hi"] as Color
		if owner_hud._wing_ripped:
			return {"msg": "WING LOSS", "col": Color(1.0, 0.14, 0.08, 1.0), "flash": sin(t * 22.0) > -0.15}
		if owner_hud._ion_stunned:
			return {"msg": "ION STUN", "col": Color(0.28, 0.88, 1.0, 1.0), "flash": sin(t * 18.0) > -0.20}
		if owner_hud._buzz_count > 0:
			return {"msg": "BUZZ (%d)" % owner_hud._buzz_count, "col": al_c, "flash": sin(t * 14.0) > -0.25}
		if owner_hud._hull_f <= CockpitDiegeticHUD.LOW_HULL_THRESHOLD:
			var p_low: float = _low_hull_pulse()
			return {"msg": "HULL CRIT", "col": Color(1.0, 0.14, 0.10, 1.0), "flash": p_low > 0.28}
		if owner_hud._overheated:
			return {"msg": "OVHT!", "col": al_c, "flash": sin(t * 16.0) > -0.25}
		if owner_hud._shield_f < 0.18:
			return {"msg": "SHD LOW", "col": wn_c, "flash": sin(t * 12.0) > -0.20}
		if owner_hud._boosting:
			return {"msg": "BOOST", "col": hi_c, "flash": true}
		return {"msg": "", "col": th["primary"] as Color, "flash": false}

	func _draw_hull_crit_frame(r: Rect2, font: Font, draw_badge: bool = true, badge_at_top: bool = true) -> void:
		var p: float = _low_hull_pulse()
		var crim_hi := Color(1.0, 0.15, 0.10, 0.34 + 0.66 * p)
		var crim_glow := Color(0.95, 0.08, 0.05, 0.08 + 0.22 * p)
		var inset_r: Rect2 = r.grow(-1.5)
		var edge_t: float = minf(7.0, minf(inset_r.size.x, inset_r.size.y) * 0.09)
		# Translucent crimson warning rim glow along the four edges (leaves center gauges crisp & legible)
		draw_rect(Rect2(inset_r.position.x, inset_r.position.y, inset_r.size.x, edge_t), crim_glow, true)
		draw_rect(Rect2(inset_r.position.x, inset_r.position.y + inset_r.size.y - edge_t, inset_r.size.x, edge_t), crim_glow, true)
		draw_rect(Rect2(inset_r.position.x, inset_r.position.y + edge_t, edge_t, maxf(0.0, inset_r.size.y - edge_t * 2.0)), crim_glow, true)
		draw_rect(Rect2(inset_r.position.x + inset_r.size.x - edge_t, inset_r.position.y + edge_t, edge_t, maxf(0.0, inset_r.size.y - edge_t * 2.0)), crim_glow, true)
		draw_rect(inset_r, crim_hi, false, 2.2)
		# Bold military caution L-brackets at all 4 corners
		var br: float = clampf(minf(inset_r.size.x, inset_r.size.y) * 0.14, 8.0, 18.0)
		var x0: float = inset_r.position.x
		var y0: float = inset_r.position.y
		var x1: float = x0 + inset_r.size.x
		var y1: float = y0 + inset_r.size.y
		var b_col := Color(1.0, 0.22, 0.14, 0.45 + 0.55 * p)
		draw_line(Vector2(x0, y0 + br), Vector2(x0, y0), b_col, 3.0)
		draw_line(Vector2(x0, y0), Vector2(x0 + br, y0), b_col, 3.0)
		draw_line(Vector2(x1 - br, y0), Vector2(x1, y0), b_col, 3.0)
		draw_line(Vector2(x1, y0), Vector2(x1, y0 + br), b_col, 3.0)
		draw_line(Vector2(x0, y1 - br), Vector2(x0, y1), b_col, 3.0)
		draw_line(Vector2(x0, y1), Vector2(x0 + br, y1), b_col, 3.0)
		draw_line(Vector2(x1 - br, y1), Vector2(x1, y1), b_col, 3.0)
		draw_line(Vector2(x1, y1 - br), Vector2(x1, y1), b_col, 3.0)
		if draw_badge and p > 0.26 and inset_r.size.x >= 72.0 and inset_r.size.y >= 40.0:
			var bw: float = clampf(inset_r.size.x * 0.58, 66.0, 118.0)
			var bh: float = 18.0
			var bx: float = x0 + (inset_r.size.x - bw) * 0.5
			var by: float = (y0 + 4.0) if badge_at_top else (y1 - bh - 4.0)
			draw_rect(Rect2(bx, by, bw, bh), Color(0.56, 0.05, 0.03, 0.94), true)
			draw_rect(Rect2(bx, by, bw, bh), Color(1.0, 0.24, 0.16, 1.0), false, 1.6)
			draw_string(font, Vector2(bx, by + 13.5), "HULL CRIT", HORIZONTAL_ALIGNMENT_CENTER, int(bw), 11, Color(1.0, 0.96, 0.94, 1.0))

	func _draw_hull_crit_ring(center: Vector2, r: float, font: Font, draw_badge: bool = false) -> void:
		var p: float = _low_hull_pulse()
		_draw_ellipse_arc(center, r, r, 0.0, TAU, 36, Color(1.0, 0.14, 0.10, 0.32 + 0.68 * p), 3.4)
		_draw_ellipse_arc(center, maxf(8.0, r - 4.5), maxf(8.0, r - 4.5), 0.0, TAU, 32, Color(0.95, 0.08, 0.05, 0.10 + 0.24 * p), 5.0)
		if draw_badge and p > 0.26 and r >= 48.0:
			var bw: float = 82.0
			var bh: float = 17.0
			var bx: float = center.x - bw * 0.5
			var by: float = center.y - r * 0.56
			draw_rect(Rect2(bx, by, bw, bh), Color(0.56, 0.05, 0.03, 0.94), true)
			draw_rect(Rect2(bx, by, bw, bh), Color(1.0, 0.24, 0.16, 1.0), false, 1.5)
			draw_string(font, Vector2(bx, by + 13.0), "HULL CRIT", HORIZONTAL_ALIGNMENT_CENTER, int(bw), 10, Color(1.0, 0.96, 0.94, 1.0))

	func _draw_low_hull_warning_overlays(font: Font) -> void:
		# Strictly visual silent Master-Caution crimson flash across EVERY native & custom cockpit display!
		match owner_hud._mode:
			"awing_native":
				_draw_hull_crit_frame(Rect2(12.0, 102.0, 202.0, 248.0), font, true, false)
				_draw_hull_crit_frame(Rect2(293.0, 11.0, 208.0, 84.0), font, false)
			"n1_native":
				_draw_hull_crit_ring(Vector2(128.0, 130.0), 114.0, font, false)
				_draw_hull_crit_ring(Vector2(256.0, 350.0), 84.0, font, true)
				_draw_hull_crit_frame(Rect2(362.0, 270.0, 136.0, 108.0), font, false)
			"snowspeeder_native":
				_draw_hull_crit_frame(Rect2(10.0, 190.0, 212.0, 152.0), font, false)
				_draw_hull_crit_frame(Rect2(238.0, 10.0, 264.0, 74.0), font, false)
				_draw_hull_crit_ring(Vector2(324.0, 186.0), 82.0, font, true)
			"cloud_car_native":
				_draw_hull_crit_frame(Rect2(164.0, 14.0, 184.0, 172.0), font, true, true)
				_draw_hull_crit_frame(Rect2(14.0, 202.0, 484.0, 56.0), font, false)
			"xwing_native":
				_draw_hull_crit_frame(Rect2(13.0, 344.0, 146.0, 106.0), font, true, false)
				_draw_hull_crit_frame(Rect2(133.0, 208.0, 110.0, 84.0), font, false)
			"tie_native":
				_draw_hull_crit_frame(Rect2(143.0, 220.0, 230.0, 81.0), font, false)
				_draw_hull_crit_frame(Rect2(12.0, 331.0, 170.0, 156.0), font, true, false)
			"ywing_native":
				_draw_hull_crit_frame(Rect2(8.0, 19.0, 225.0, 174.0), font, true, true)
				_draw_hull_crit_frame(Rect2(34.0, 397.0, 92.0, 93.0), font, false)
			"bwing_native":
				_draw_hull_crit_frame(Rect2(8.0, 8.0, 336.0, 204.0), font, false)
				_draw_hull_crit_frame(Rect2(308.0, 234.0, 168.0, 168.0), font, true, true)
			"laat_native":
				_draw_hull_crit_frame(Rect2(262.0, 10.0, 240.0, 232.0), font, true, true)
				_draw_hull_crit_frame(Rect2(216.0, 366.0, 164.0, 132.0), font, false)
			"delta7_native":
				_draw_hull_crit_frame(Rect2(8.0, 8.0, 244.0, 376.0), font, true, true)
				_draw_hull_crit_frame(Rect2(178.0, 398.0, 152.0, 104.0), font, false)
			"firespray_native":
				_draw_hull_crit_ring(Vector2(288.0, 96.0), 75.0, font, true)
				_draw_hull_crit_frame(Rect2(18.0, 208.0, 236.0, 56.0), font, false)
				_draw_hull_crit_frame(Rect2(430.0, 266.0, 72.0, 108.0), font, false)
			"arc170_native":
				_draw_hull_crit_frame(Rect2(10.0, 10.0, 236.0, 146.0), font, true, true)
				_draw_hull_crit_frame(Rect2(10.0, 266.0, 156.0, 156.0), font, false)
			"uwing_native":
				_draw_hull_crit_frame(Rect2(10.0, 10.0, 292.0, 188.0), font, true, true)
				_draw_hull_crit_frame(Rect2(184.0, 404.0, 198.0, 98.0), font, false)
			"ghost_native":
				_draw_hull_crit_frame(Rect2(8.0, 8.0, 228.0, 168.0), font, true, true)
				_draw_hull_crit_frame(Rect2(388.0, 8.0, 116.0, 168.0), font, false)
			"ewing_native":
				_draw_hull_crit_frame(Rect2(212.0, 168.0, 288.0, 288.0), font, true, true)
				_draw_hull_crit_frame(Rect2(8.0, 296.0, 188.0, 160.0), font, false)
			"lambda_native":
				_draw_hull_crit_frame(Rect2(8.0, 8.0, 496.0, 124.0), font, true, true)
				_draw_hull_crit_frame(Rect2(8.0, 142.0, 240.0, 124.0), font, false)
			"v19_native":
				_draw_hull_crit_frame(Rect2(184.0, 8.0, 144.0, 128.0), font, false)
				_draw_hull_crit_frame(Rect2(8.0, 344.0, 160.0, 160.0), font, true, true)
			"vwing_native":
				_draw_hull_crit_frame(Rect2(8.0, 8.0, 320.0, 220.0), font, true, true)
			"gauntlet_native":
				_draw_hull_crit_frame(Rect2(22.0, 6.0, 468.0, 156.0), font, false)
				_draw_hull_crit_frame(Rect2(12.0, 170.0, 224.0, 168.0), font, true, true)
			"z95_native":
				_draw_hull_crit_frame(Rect2(10.0, 10.0, 254.0, 234.0), font, true, true)
				_draw_hull_crit_frame(Rect2(164.0, 254.0, 220.0, 52.0), font, false)
			_:
				if owner_hud._layout_id == "cloud_car":
					_draw_hull_crit_frame(Rect2(8.0, 8.0, 304.0, 432.0), font, true, true)
				elif owner_hud._layout_id == "v19":
					_draw_hull_crit_frame(Rect2(18.0, 18.0, 136.0, 316.0), font, false)
					_draw_hull_crit_frame(Rect2(166.0, 18.0, 180.0, 208.0), font, true, true)
				else:
					_draw_hull_crit_frame(Rect2(8.0, 8.0, 240.0, 240.0), font, true, true)
					_draw_hull_crit_frame(Rect2(264.0, 8.0, 240.0, 240.0), font, false)

	func _draw_ion_emp_glitch_overlay(font: Font) -> void:
		# Authentic Star Wars CRT/Holo EMP static dropout during Ion Stun + 0.68s phosphor reboot scanline sweep!
		var w: float = 512.0
		var h: float = 512.0
		var ph: float = owner_hud._ion_glitch_phase + owner_hud._anim_time * 22.0
		if owner_hud._ion_stunned:
			# Intermittent dark power-brownout veil + rolling horizontal CRT sync-tear bars
			var brownout: float = 0.36 + 0.26 * absf(sin(ph * 1.9))
			draw_rect(Rect2(0.0, 0.0, w, h), Color(0.01, 0.04, 0.07, brownout), true)
			for i in range(18):
				var fi: float = float(i)
				var s_hash: float = fposmod(sin(fi * 17.3 + floorf(ph * 0.7) * 9.1) * 43758.5, 1.0)
				var y_pos: float = fposmod(fi * 29.0 + ph * (28.0 + s_hash * 34.0), h)
				var bar_h: float = 4.0 + s_hash * 14.0
				var is_dark: bool = (i % 3 == 0)
				if is_dark:
					draw_rect(Rect2(0.0, y_pos, w, bar_h), Color(0.01, 0.02, 0.03, 0.74), true)
				else:
					var x_off: float = (s_hash - 0.5) * 90.0
					var seg_w: float = 120.0 + s_hash * 360.0
					draw_rect(Rect2(maxf(0.0, x_off), y_pos, minf(w, seg_w), maxf(2.0, bar_h * 0.34)), Color(0.28, 0.90, 1.0, 0.44 + 0.36 * s_hash), true)
					draw_rect(Rect2(0.0, y_pos + 1.0, w, 1.5), Color(0.84, 0.98, 1.0, 0.62), true)
			# Crisp EMP status badges positioned over both upper & lower native MFD regions!
			var blink_on: bool = sin(ph * 2.4) > -0.35
			if blink_on:
				for br in [Rect2(24.0, 368.0, 134.0, 36.0), Rect2(168.0, 224.0, 176.0, 38.0)]:
					draw_rect(br, Color(0.02, 0.14, 0.22, 0.94), true)
					draw_rect(br, Color(0.32, 0.92, 1.0, 0.98), false, 2.0)
					draw_string(font, Vector2(br.position.x, br.position.y + 16.0), "ION EMP FAULT", HORIZONTAL_ALIGNMENT_CENTER, int(br.size.x), 11, Color(0.86, 0.99, 1.0, 1.0))
					draw_string(font, Vector2(br.position.x, br.position.y + 30.0), "REBOOTING...", HORIZONTAL_ALIGNMENT_CENTER, int(br.size.x), 9, Color(0.36, 0.88, 1.0, 0.94))
		else:
			# Crisp top-to-bottom phosphor power-on reboot sweep (0.68s -> 0.0s)
			var prog: float = 1.0 - clampf(owner_hud._ion_reboot_t / 0.68, 0.0, 1.0)
			var sweep_y: float = prog * h
			if sweep_y < h:
				draw_rect(Rect2(0.0, sweep_y, w, h - sweep_y), Color(0.01, 0.04, 0.07, 0.62 * (1.0 - prog)), true)
			draw_rect(Rect2(0.0, maxf(0.0, sweep_y - 6.0), w, 12.0), Color(0.28, 0.92, 1.0, 0.42 * (1.0 - prog * 0.4)), true)
			draw_rect(Rect2(0.0, sweep_y, w, 2.5), Color(0.92, 0.99, 1.0, 0.90), true)

	func _draw_bg_grid(w: float, h: float, bg: Color, scan: Color) -> void:
		var th: Dictionary = _th()
		var step: float = float(th.get("scan_step", 3.0))
		draw_rect(Rect2(0.0, 0.0, w, h), bg, true)
		if step <= 4.5:
			var sy: float = 0.0
			while sy < h:
				draw_rect(Rect2(0.0, sy, w, 1.0), scan, true)
				sy += step
		else:
			# Prequel / Sequel clean holo glass: ultra-faint fine matrix, no chunky 1977 scanlines
			var sy2: float = 0.0
			while sy2 < h:
				draw_rect(Rect2(0.0, sy2, w, 1.0), Color(scan.r, scan.g, scan.b, scan.a * 0.45), true)
				sy2 += step

	func _draw_frame(x0: float, y0: float, x1: float, y1: float, border: Color, corner: Color, tick: float) -> void:
		var th: Dictionary = _th()
		var fs: String = str(th.get("frame_style", "ot_crt"))
		var w: float = x1 - x0
		var h: float = y1 - y0
		if fs == "ot_imperial" or fs == "st_first_order":
			# Brutalist Imperial / First Order: crisp chamfered corners + heavy top/bottom header bars
			var ch: float = minf(tick * 0.75, minf(w, h) * 0.14)
			var pts := PackedVector2Array([
				Vector2(x0 + ch, y0), Vector2(x1 - ch, y0),
				Vector2(x1, y0 + ch), Vector2(x1, y1 - ch),
				Vector2(x1 - ch, y1), Vector2(x0 + ch, y1),
				Vector2(x0, y1 - ch), Vector2(x0, y0 + ch),
				Vector2(x0 + ch, y0),
			])
			draw_polyline(pts, border, 1.4, true)
			draw_rect(Rect2(x0 + ch, y0, w - ch * 2.0, 2.4 if fs == "ot_imperial" else 1.8), corner, true)
			draw_rect(Rect2(x0 + ch, y1 - 2.0, w - ch * 2.0, 2.0), corner, true)
			# Stark side ruler notches (Sienar Fleet Systems signature)
			var mid_y: float = (y0 + y1) * 0.5
			draw_line(Vector2(x0 + 2.0, mid_y - 6.0), Vector2(x0 + 6.0, mid_y - 6.0), border, 1.2)
			draw_line(Vector2(x0 + 2.0, mid_y + 6.0), Vector2(x0 + 6.0, mid_y + 6.0), border, 1.2)
			draw_line(Vector2(x1 - 6.0, mid_y - 6.0), Vector2(x1 - 2.0, mid_y - 6.0), border, 1.2)
			draw_line(Vector2(x1 - 6.0, mid_y + 6.0), Vector2(x1 - 2.0, mid_y + 6.0), border, 1.2)
		elif fs == "pt_holo" or fs == "pt_naboo":
			# Prequel Republic / Naboo: ultra-thin refined hairline border + delicate corner ticks
			var thin_b := Color(border.r, border.g, border.b, 0.72)
			draw_rect(Rect2(x0, y0, w, h), thin_b, false, 1.1)
			var t2: float = tick * 0.85
			draw_line(Vector2(x0 + 3.0, y0 + 3.0), Vector2(x0 + 3.0 + t2, y0 + 3.0), corner, 1.6)
			draw_line(Vector2(x0 + 3.0, y0 + 3.0), Vector2(x0 + 3.0, y0 + 3.0 + t2), corner, 1.6)
			draw_line(Vector2(x1 - 3.0 - t2, y0 + 3.0), Vector2(x1 - 3.0, y0 + 3.0), corner, 1.6)
			draw_line(Vector2(x1 - 3.0, y0 + 3.0), Vector2(x1 - 3.0, y0 + 3.0 + t2), corner, 1.6)
			draw_line(Vector2(x0 + 3.0, y1 - 3.0), Vector2(x0 + 3.0 + t2, y1 - 3.0), corner, 1.6)
			draw_line(Vector2(x0 + 3.0, y1 - 3.0 - t2), Vector2(x0 + 3.0, y1 - 3.0), corner, 1.6)
			draw_line(Vector2(x1 - 3.0 - t2, y1 - 3.0), Vector2(x1 - 3.0, y1 - 3.0), corner, 1.6)
			draw_line(Vector2(x1 - 3.0, y1 - 3.0 - t2), Vector2(x1 - 3.0, y1 - 3.0), corner, 1.6)
		elif fs == "pt_cis":
			# Separatist CIS / Sith: sharp hexagonal-cut tactical bevels & inward chevrons
			var ch2: float = minf(tick * 1.1, minf(w, h) * 0.18)
			var pts2 := PackedVector2Array([
				Vector2(x0 + ch2, y0), Vector2(x1 - ch2, y0),
				Vector2(x1, y0 + ch2), Vector2(x1, y1 - ch2),
				Vector2(x1 - ch2, y1), Vector2(x0 + ch2, y1),
				Vector2(x0, y1 - ch2), Vector2(x0, y0 + ch2),
				Vector2(x0 + ch2, y0),
			])
			draw_polyline(pts2, border, 1.5, true)
			draw_line(Vector2(x0, y0 + ch2), Vector2(x0 + ch2, y0), corner, 2.2, true)
			draw_line(Vector2(x1 - ch2, y0), Vector2(x1, y0 + ch2), corner, 2.2, true)
			draw_line(Vector2(x0, y1 - ch2), Vector2(x0 + ch2, y1), corner, 2.2, true)
			draw_line(Vector2(x1 - ch2, y1), Vector2(x1, y1 - ch2), corner, 2.2, true)
		elif fs == "st_clean":
			# Sequel Resistance: crisp minimalist hairline with left accent bar
			draw_rect(Rect2(x0, y0, w, h), Color(border.r, border.g, border.b, 0.72), false, 1.2)
			draw_rect(Rect2(x0, y0, 2.6, h), corner, true)
		else:
			# Original Trilogy Rebel / Corellian / Bespin / Hoth / Bounty (1977 chunky CRT brackets)
			draw_rect(Rect2(x0, y0, w, 1.6), border, true)
			draw_rect(Rect2(x0, y1 - 1.6, w, 1.6), border, true)
			draw_rect(Rect2(x0, y0, 1.6, h), border, true)
			draw_rect(Rect2(x1 - 1.6, y0, 1.6, h), border, true)
			draw_rect(Rect2(x0, y0, tick, 2.8), corner, true)
			draw_rect(Rect2(x0, y0, 2.8, tick), corner, true)
			draw_rect(Rect2(x1 - tick, y0, tick, 2.8), corner, true)
			draw_rect(Rect2(x1 - 2.8, y0, 2.8, tick), corner, true)
			draw_rect(Rect2(x0, y1 - 2.8, tick, 2.8), corner, true)
			draw_rect(Rect2(x0, y1 - tick, 2.8, tick), corner, true)
			draw_rect(Rect2(x1 - tick, y1 - 2.8, tick, 2.8), corner, true)
			draw_rect(Rect2(x1 - 2.8, y1 - tick, 2.8, tick), corner, true)

	func _draw_screen_box(x0: float, y0: float, x1: float, y1: float, bg: Color, border: Color, corner: Color, tick: float, grid_step: float = 0.0) -> void:
		draw_rect(Rect2(x0, y0, x1 - x0, y1 - y0), bg, true)
		if grid_step > 4.0:
			var gcol := Color(border.r, border.g, border.b, 0.16)
			var gx: float = x0 + grid_step
			while gx < x1 - 4.0:
				draw_line(Vector2(gx, y0 + 4.0), Vector2(gx, y1 - 4.0), gcol, 1.0)
				gx += grid_step
			var gy: float = y0 + grid_step
			while gy < y1 - 4.0:
				draw_line(Vector2(x0 + 4.0, gy), Vector2(x1 - 4.0, gy), gcol, 1.0)
				gy += grid_step
		_draw_frame(x0, y0, x1, y1, border, corner, tick)

	func _draw_chamfer_panel(x0: float, y0: float, w: float, h: float, ch: float, bg: Color, border: Color, corner: Color) -> void:
		var th: Dictionary = _th()
		var fs: String = str(th.get("frame_style", "ot_crt"))
		var eff_ch: float = ch if fs != "ot_crt" else ch * 0.45
		var pts := PackedVector2Array([
			Vector2(x0 + eff_ch, y0),
			Vector2(x0 + w - eff_ch, y0),
			Vector2(x0 + w, y0 + eff_ch),
			Vector2(x0 + w, y0 + h - eff_ch),
			Vector2(x0 + w - eff_ch, y0 + h),
			Vector2(x0 + eff_ch, y0 + h),
			Vector2(x0, y0 + h - eff_ch),
			Vector2(x0, y0 + eff_ch),
		])
		draw_colored_polygon(pts, bg)
		if fs == "ot_crt" or fs == "ot_imperial":
			var scan_c := Color(corner.r, corner.g, corner.b, 0.042 if fs == "ot_crt" else 0.025)
			var sy: float = y0 + 4.0
			while sy < y0 + h - 4.0:
				draw_line(Vector2(x0 + eff_ch * 0.5, sy), Vector2(x0 + w - eff_ch * 0.5, sy), scan_c, 1.0)
				sy += 4.0
		var outline := PackedVector2Array(pts)
		outline.append(pts[0])
		draw_polyline(outline, border, 1.4 if fs == "pt_holo" else 1.7, true)
		var lw: float = 2.4 if fs != "pt_holo" else 1.8
		draw_polyline(PackedVector2Array([Vector2(x0, y0 + eff_ch + 12.0), Vector2(x0, y0 + eff_ch), Vector2(x0 + eff_ch, y0), Vector2(x0 + eff_ch + 14.0, y0)]), corner, lw, true)
		draw_polyline(PackedVector2Array([Vector2(x0 + w - eff_ch - 14.0, y0), Vector2(x0 + w - eff_ch, y0), Vector2(x0 + w, y0 + eff_ch), Vector2(x0 + w, y0 + eff_ch + 12.0)]), corner, lw, true)
		draw_polyline(PackedVector2Array([Vector2(x0, y0 + h - eff_ch - 12.0), Vector2(x0, y0 + h - eff_ch), Vector2(x0 + eff_ch, y0 + h), Vector2(x0 + eff_ch + 14.0, y0 + h)]), corner, lw, true)
		draw_polyline(PackedVector2Array([Vector2(x0 + w - eff_ch - 14.0, y0 + h), Vector2(x0 + w - eff_ch, y0 + h), Vector2(x0 + w, y0 + h - eff_ch), Vector2(x0 + w, y0 + h - eff_ch - 12.0)]), corner, lw, true)

	func _draw_ellipse_arc(center: Vector2, rx: float, ry: float, a0: float, a1: float, segs: int, col: Color, width: float) -> void:
		var pts := PackedVector2Array()
		var n: int = maxi(4, segs)
		for i in range(n + 1):
			var a: float = lerpf(a0, a1, float(i) / float(n))
			pts.append(Vector2(center.x + cos(a) * rx, center.y + sin(a) * ry))
		draw_polyline(pts, col, width, true)

	func _draw_ellipse_fill(center: Vector2, rx: float, ry: float, segs: int, col: Color) -> void:
		var pts := PackedVector2Array()
		var n: int = maxi(12, segs)
		for i in range(n):
			var a: float = TAU * float(i) / float(n)
			pts.append(Vector2(center.x + cos(a) * rx, center.y + sin(a) * ry))
		draw_colored_polygon(pts, col)

	func _draw_poly_ring(center: Vector2, rx: float, ry: float, sides: int, rot_off: float, col: Color, width: float, filled: bool = false) -> void:
		var pts := PackedVector2Array()
		for i in range(sides):
			var a: float = rot_off + TAU * float(i) / float(sides)
			pts.append(Vector2(center.x + cos(a) * rx, center.y + sin(a) * ry))
		if filled:
			draw_colored_polygon(pts, col)
		else:
			pts.append(pts[0])
			draw_polyline(pts, col, width, true)

	func _draw_seg_shield_ring(center: Vector2, rx: float, ry: float, frac: float, lit_col: Color, dim_col: Color, width: float) -> void:
		var segs: int = 16
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var step: float = TAU / float(segs)
		var gap: float = step * 0.18
		for i in range(segs):
			var a0: float = -PI * 0.5 + float(i) * step + gap * 0.5
			var a1: float = -PI * 0.5 + float(i + 1) * step - gap * 0.5
			var col: Color = lit_col if i < lit_n else dim_col
			_draw_ellipse_arc(center, rx, ry, a0, a1, 4, col, width)

	func _draw_seg_hbar(x0: float, y0: float, w: float, h: float, segs: int, frac: float, lit_col: Color, dim_col: Color) -> void:
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var gap: float = maxf(2.0, w * 0.025)
		var sw: float = (w - gap * float(segs - 1)) / float(segs)
		for i in range(segs):
			draw_rect(Rect2(x0 + float(i) * (sw + gap), y0, sw, h), lit_col if i < lit_n else dim_col, true)

	func _draw_seg_vbar(x0: float, y0: float, w: float, h: float, segs: int, frac: float, lit_col: Color, dim_col: Color, hi_col: Color = Color(0, 0, 0, 0)) -> void:
		var lit_n: int = roundi(clampf(frac, 0.0, 1.0) * float(segs))
		var gap: float = maxf(2.0, h * 0.03)
		var sh: float = (h - gap * float(segs - 1)) / float(segs)
		for i in range(segs):
			var sy: float = y0 + h - sh - float(i) * (sh + gap)
			var col: Color = dim_col
			if i < lit_n:
				col = hi_col if (hi_col.a > 0.1 and i >= segs - 2) else lit_col
			draw_rect(Rect2(x0, sy, w, sh), col, true)

	func _draw_wireframe_silhouette(c: Vector2, sx: float, sy: float, hull_col: Color, accent: Color, sil_type: String) -> void:
		var th: Dictionary = _th()
		var fill_col := Color(hull_col.r, hull_col.g, hull_col.b, 0.16)
		if sil_type == "awing":
			var body := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(18.0 * sx, -10.0 * sy),
				c + Vector2(36.0 * sx, 26.0 * sy),
				c + Vector2(22.0 * sx, 38.0 * sy),
				c + Vector2(0.0, 26.0 * sy),
				c + Vector2(-22.0 * sx, 38.0 * sy),
				c + Vector2(-36.0 * sx, 26.0 * sy),
				c + Vector2(-18.0 * sx, -10.0 * sy),
			])
			draw_colored_polygon(body, fill_col)
			var out := PackedVector2Array(body)
			out.append(body[0])
			draw_polyline(out, hull_col, 2.0, true)
			draw_line(c + Vector2(-40.0 * sx, 2.0 * sy), c + Vector2(-40.0 * sx, 30.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(40.0 * sx, 2.0 * sy), c + Vector2(40.0 * sx, 30.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(0.0, -42.0 * sy), c + Vector2(0.0, 24.0 * sy), Color(accent.r, accent.g, accent.b, 0.55), 1.1, true)
			_draw_ellipse_arc(c + Vector2(0.0, 2.0 * sy), 10.0 * sx, 13.0 * sy, 0.0, TAU, 16, accent, 1.4)
		elif sil_type == "tie":
			_draw_ellipse_fill(c, 14.0 * sx, 14.0 * sy, 18, fill_col)
			_draw_ellipse_arc(c, 14.0 * sx, 14.0 * sy, 0.0, TAU, 20, hull_col, 2.0)
			_draw_ellipse_arc(c, 6.5 * sx, 6.5 * sy, 0.0, TAU, 14, accent, 1.3)
			draw_line(c + Vector2(-34.0 * sx, 0.0), c + Vector2(-14.0 * sx, 0.0), hull_col, 2.4, true)
			draw_line(c + Vector2(14.0 * sx, 0.0), c + Vector2(34.0 * sx, 0.0), hull_col, 2.4, true)
			var lw := PackedVector2Array([
				c + Vector2(-30.0 * sx, -36.0 * sy),
				c + Vector2(-38.0 * sx, -12.0 * sy),
				c + Vector2(-38.0 * sx, 12.0 * sy),
				c + Vector2(-30.0 * sx, 36.0 * sy),
			])
			var rw := PackedVector2Array([
				c + Vector2(30.0 * sx, -36.0 * sy),
				c + Vector2(38.0 * sx, -12.0 * sy),
				c + Vector2(38.0 * sx, 12.0 * sy),
				c + Vector2(30.0 * sx, 36.0 * sy),
			])
			draw_polyline(lw, hull_col, 2.6, true)
			draw_polyline(rw, hull_col, 2.6, true)
			draw_line(c + Vector2(-34.0 * sx, -28.0 * sy), c + Vector2(-34.0 * sx, 28.0 * sy), accent, 1.2, true)
			draw_line(c + Vector2(34.0 * sx, -28.0 * sy), c + Vector2(34.0 * sx, 28.0 * sy), accent, 1.2, true)
		elif sil_type == "droid":
			var core := PackedVector2Array([
				c + Vector2(0.0, -34.0 * sy),
				c + Vector2(11.0 * sx, -6.0 * sy),
				c + Vector2(8.0 * sx, 24.0 * sy),
				c + Vector2(-8.0 * sx, 24.0 * sy),
				c + Vector2(-11.0 * sx, -6.0 * sy),
			])
			draw_colored_polygon(core, fill_col)
			var co := PackedVector2Array(core)
			co.append(core[0])
			draw_polyline(co, hull_col, 2.0, true)
			draw_line(c + Vector2(-28.0 * sx, -38.0 * sy), c + Vector2(-34.0 * sx, 34.0 * sy), hull_col, 3.0, true)
			draw_line(c + Vector2(28.0 * sx, -38.0 * sy), c + Vector2(34.0 * sx, 34.0 * sy), hull_col, 3.0, true)
			draw_line(c + Vector2(-30.0 * sx, -4.0 * sy), c + Vector2(-10.0 * sx, -4.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(10.0 * sx, -4.0 * sy), c + Vector2(30.0 * sx, -4.0 * sy), accent, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, -14.0 * sy), 5.0 * sx, 5.0 * sy, 0.0, TAU, 12, th["alert"] as Color, 1.4)
		elif sil_type == "xwing":
			var fuse := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(6.5 * sx, -10.0 * sy),
				c + Vector2(9.0 * sx, 32.0 * sy),
				c + Vector2(-9.0 * sx, 32.0 * sy),
				c + Vector2(-6.5 * sx, -10.0 * sy),
			])
			draw_colored_polygon(fuse, fill_col)
			var fo := PackedVector2Array(fuse)
			fo.append(fuse[0])
			draw_polyline(fo, hull_col, 1.9, true)
			var wings := PackedVector2Array([
				c + Vector2(-9.0 * sx, 6.0 * sy),
				c + Vector2(-42.0 * sx, 20.0 * sy),
				c + Vector2(-42.0 * sx, 28.0 * sy),
				c + Vector2(-9.0 * sx, 24.0 * sy),
			])
			var wings_r := PackedVector2Array([
				c + Vector2(9.0 * sx, 6.0 * sy),
				c + Vector2(42.0 * sx, 20.0 * sy),
				c + Vector2(42.0 * sx, 28.0 * sy),
				c + Vector2(9.0 * sx, 24.0 * sy),
			])
			draw_colored_polygon(wings, fill_col)
			draw_colored_polygon(wings_r, fill_col)
			wings.append(wings[0])
			wings_r.append(wings_r[0])
			draw_polyline(wings, hull_col, 1.8, true)
			draw_polyline(wings_r, hull_col, 1.8, true)
			draw_line(c + Vector2(-42.0 * sx, -4.0 * sy), c + Vector2(-42.0 * sx, 28.0 * sy), accent, 2.0, true)
			draw_line(c + Vector2(42.0 * sx, -4.0 * sy), c + Vector2(42.0 * sx, 28.0 * sy), accent, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 2.0 * sy), 5.0 * sx, 10.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "ywing":
			var body_y := PackedVector2Array([
				c + Vector2(0.0, -40.0 * sy),
				c + Vector2(10.0 * sx, -18.0 * sy),
				c + Vector2(8.0 * sx, 8.0 * sy),
				c + Vector2(-8.0 * sx, 8.0 * sy),
				c + Vector2(-10.0 * sx, -18.0 * sy),
			])
			draw_colored_polygon(body_y, fill_col)
			var yo := PackedVector2Array(body_y)
			yo.append(body_y[0])
			draw_polyline(yo, hull_col, 2.0, true)
			draw_line(c + Vector2(-28.0 * sx, 6.0 * sy), c + Vector2(28.0 * sx, 6.0 * sy), hull_col, 2.4, true)
			draw_rect(Rect2(c.x - 32.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), fill_col, true)
			draw_rect(Rect2(c.x - 32.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), hull_col, false, 1.8)
			draw_rect(Rect2(c.x + 22.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), fill_col, true)
			draw_rect(Rect2(c.x + 22.0 * sx, c.y - 2.0 * sy, 10.0 * sx, 42.0 * sy), hull_col, false, 1.8)
			_draw_ellipse_arc(c + Vector2(0.0, -16.0 * sy), 5.0 * sx, 9.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "freighter":
			_draw_ellipse_fill(c + Vector2(0.0, 6.0 * sy), 30.0 * sx, 30.0 * sy, 24, fill_col)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 30.0 * sx, 30.0 * sy, 0.0, TAU, 24, hull_col, 2.0)
			draw_line(c + Vector2(-14.0 * sx, -20.0 * sy), c + Vector2(-8.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(-4.0 * sx, -24.0 * sy), c + Vector2(-3.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(4.0 * sx, -24.0 * sy), c + Vector2(3.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(14.0 * sx, -20.0 * sy), c + Vector2(8.0 * sx, -42.0 * sy), hull_col, 2.0, true)
			draw_line(c + Vector2(26.0 * sx, -2.0 * sy), c + Vector2(38.0 * sx, -14.0 * sy), accent, 2.2, true)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 9.0 * sx, 9.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "laat":
			var hull_l := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(7.5 * sx, -24.0 * sy),
				c + Vector2(11.0 * sx, 8.0 * sy),
				c + Vector2(9.0 * sx, 34.0 * sy),
				c + Vector2(-9.0 * sx, 34.0 * sy),
				c + Vector2(-11.0 * sx, 8.0 * sy),
				c + Vector2(-7.5 * sx, -24.0 * sy),
			])
			draw_colored_polygon(hull_l, fill_col)
			var ho_l := PackedVector2Array(hull_l)
			ho_l.append(hull_l[0])
			draw_polyline(ho_l, hull_col, 2.0, true)
			var wl_l := PackedVector2Array([
				c + Vector2(-10.0 * sx, -6.0 * sy),
				c + Vector2(-42.0 * sx, 10.0 * sy),
				c + Vector2(-40.0 * sx, 22.0 * sy),
				c + Vector2(-10.5 * sx, 16.0 * sy),
			])
			var wr_l := PackedVector2Array([
				c + Vector2(10.0 * sx, -6.0 * sy),
				c + Vector2(42.0 * sx, 10.0 * sy),
				c + Vector2(40.0 * sx, 22.0 * sy),
				c + Vector2(10.5 * sx, 16.0 * sy),
			])
			draw_colored_polygon(wl_l, fill_col)
			draw_colored_polygon(wr_l, fill_col)
			wl_l.append(wl_l[0])
			wr_l.append(wr_l[0])
			draw_polyline(wl_l, hull_col, 1.8, true)
			draw_polyline(wr_l, hull_col, 1.8, true)
			_draw_ellipse_arc(c + Vector2(-42.0 * sx, 16.0 * sy), 4.2 * sx, 4.2 * sy, 0.0, TAU, 12, accent, 1.6)
			_draw_ellipse_arc(c + Vector2(42.0 * sx, 16.0 * sy), 4.2 * sx, 4.2 * sy, 0.0, TAU, 12, accent, 1.6)
			draw_line(c + Vector2(-4.5 * sx, -38.0 * sy), c + Vector2(-4.5 * sx, -47.0 * sy), accent, 1.6, true)
			draw_line(c + Vector2(4.5 * sx, -38.0 * sy), c + Vector2(4.5 * sx, -47.0 * sy), accent, 1.6, true)
			_draw_ellipse_arc(c + Vector2(0.0, -14.0 * sy), 5.0 * sx, 11.0 * sy, 0.0, TAU, 14, accent, 1.3)
		elif sil_type == "firespray":
			_draw_ellipse_fill(c + Vector2(0.0, 12.0 * sy), 24.0 * sx, 22.0 * sy, 22, fill_col)
			_draw_ellipse_arc(c + Vector2(0.0, 12.0 * sy), 24.0 * sx, 22.0 * sy, 0.0, TAU, 22, hull_col, 2.0)
			var keel := PackedVector2Array([
				c + Vector2(-7.0 * sx, -42.0 * sy),
				c + Vector2(7.0 * sx, -42.0 * sy),
				c + Vector2(11.0 * sx, 16.0 * sy),
				c + Vector2(-11.0 * sx, 16.0 * sy),
			])
			draw_colored_polygon(keel, fill_col)
			keel.append(keel[0])
			draw_polyline(keel, hull_col, 2.0, true)
			draw_line(c + Vector2(-34.0 * sx, 12.0 * sy), c + Vector2(-22.0 * sx, 12.0 * sy), accent, 2.6, true)
			draw_line(c + Vector2(22.0 * sx, 12.0 * sy), c + Vector2(34.0 * sx, 12.0 * sy), accent, 2.6, true)
			_draw_ellipse_arc(c + Vector2(0.0, 12.0 * sy), 9.0 * sx, 11.0 * sy, 0.0, TAU, 16, accent, 1.5)
		elif sil_type == "ewing":
			# Swept-wing FreiTek E-Wing Escort silhouette with wingtip laser pods & dorsal spine
			var eb := PackedVector2Array([
				c + Vector2(0.0, -38.0 * sy),
				c + Vector2(10.0 * sx, -10.0 * sy),
				c + Vector2(46.0 * sx, 14.0 * sy),
				c + Vector2(42.0 * sx, 26.0 * sy),
				c + Vector2(14.0 * sx, 16.0 * sy),
				c + Vector2(12.0 * sx, 30.0 * sy),
				c + Vector2(-12.0 * sx, 30.0 * sy),
				c + Vector2(-14.0 * sx, 16.0 * sy),
				c + Vector2(-42.0 * sx, 26.0 * sy),
				c + Vector2(-46.0 * sx, 14.0 * sy),
				c + Vector2(-10.0 * sx, -10.0 * sy),
			])
			draw_colored_polygon(eb, fill_col)
			eb.append(eb[0])
			draw_polyline(eb, hull_col, 2.0, true)
			_draw_ellipse_arc(c + Vector2(-38.0 * sx, 19.0 * sy), 5.5 * sx, 5.5 * sy, 0.0, TAU, 12, accent, 1.6)
			_draw_ellipse_arc(c + Vector2(38.0 * sx, 19.0 * sy), 5.5 * sx, 5.5 * sy, 0.0, TAU, 12, accent, 1.6)
			draw_line(c + Vector2(0.0, -34.0 * sy), c + Vector2(0.0, 26.0 * sy), accent, 1.5, true)
		elif sil_type == "ghost":
			# Iconic octagonal-diamond VCX-100 Ghost light freighter wireframe
			var gbody := PackedVector2Array([
				c + Vector2(0.0, -40.0 * sy),
				c + Vector2(18.0 * sx, -24.0 * sy),
				c + Vector2(36.0 * sx, 2.0 * sy),
				c + Vector2(24.0 * sx, 34.0 * sy),
				c + Vector2(-24.0 * sx, 34.0 * sy),
				c + Vector2(-36.0 * sx, 2.0 * sy),
				c + Vector2(-18.0 * sx, -24.0 * sy),
			])
			draw_colored_polygon(gbody, fill_col)
			gbody.append(gbody[0])
			draw_polyline(gbody, hull_col, 2.0, true)
			# Center spine, dorsal turret ring, cockpit dome & side docking airlocks
			draw_line(c + Vector2(0.0, -38.0 * sy), c + Vector2(0.0, 32.0 * sy), accent, 1.3, true)
			draw_line(c + Vector2(-32.0 * sx, 2.0 * sy), c + Vector2(32.0 * sx, 2.0 * sy), accent, 1.3, true)
			_draw_ellipse_arc(c + Vector2(0.0, 2.0 * sy), 12.0 * sx, 12.0 * sy, 0.0, TAU, 20, accent, 1.8)
			_draw_ellipse_arc(c + Vector2(0.0, -18.0 * sy), 7.5 * sx, 7.5 * sy, 0.0, TAU, 14, hull_col, 1.4)
		elif sil_type == "shuttle":
			# Sienar Lambda T-4a / Nu-Class tri-wing shuttle silhouette (swept lower wings + dorsal fin + nose)
			var sh_body := PackedVector2Array([
				c + Vector2(0.0, -40.0 * sy),
				c + Vector2(9.0 * sx, -18.0 * sy),
				c + Vector2(12.0 * sx, 22.0 * sy),
				c + Vector2(0.0, 28.0 * sy),
				c + Vector2(-12.0 * sx, 22.0 * sy),
				c + Vector2(-9.0 * sx, -18.0 * sy),
			])
			draw_colored_polygon(sh_body, fill_col)
			var sh_bo := PackedVector2Array(sh_body)
			sh_bo.append(sh_body[0])
			draw_polyline(sh_bo, hull_col, 2.0, true)
			var sh_wl := PackedVector2Array([
				c + Vector2(-11.0 * sx, -4.0 * sy),
				c + Vector2(-44.0 * sx, 16.0 * sy),
				c + Vector2(-40.0 * sx, 26.0 * sy),
				c + Vector2(-12.0 * sx, 16.0 * sy),
			])
			var sh_wr := PackedVector2Array([
				c + Vector2(11.0 * sx, -4.0 * sy),
				c + Vector2(44.0 * sx, 16.0 * sy),
				c + Vector2(40.0 * sx, 26.0 * sy),
				c + Vector2(12.0 * sx, 16.0 * sy),
			])
			draw_colored_polygon(sh_wl, fill_col)
			draw_colored_polygon(sh_wr, fill_col)
			sh_wl.append(sh_wl[0])
			sh_wr.append(sh_wr[0])
			draw_polyline(sh_wl, hull_col, 1.8, true)
			draw_polyline(sh_wr, hull_col, 1.8, true)
			draw_line(c + Vector2(0.0, -34.0 * sy), c + Vector2(0.0, 26.0 * sy), accent, 1.8, true)
			draw_line(c + Vector2(-12.0 * sx, -6.0 * sy), c + Vector2(-12.0 * sx, -20.0 * sy), accent, 2.2, true)
			draw_line(c + Vector2(12.0 * sx, -6.0 * sy), c + Vector2(12.0 * sx, -20.0 * sy), accent, 2.2, true)
		elif sil_type == "uwing":
			var ubody := PackedVector2Array([
				c + Vector2(-9.0 * sx, -18.0 * sy),
				c + Vector2(9.0 * sx, -18.0 * sy),
				c + Vector2(16.0 * sx, 12.0 * sy),
				c + Vector2(14.0 * sx, 34.0 * sy),
				c + Vector2(-14.0 * sx, 34.0 * sy),
				c + Vector2(-16.0 * sx, 12.0 * sy),
			])
			draw_colored_polygon(ubody, fill_col)
			ubody.append(ubody[0])
			draw_polyline(ubody, hull_col, 2.0, true)
			var uwl := PackedVector2Array([
				c + Vector2(-14.0 * sx, 16.0 * sy),
				c + Vector2(-34.0 * sx, -38.0 * sy),
				c + Vector2(-24.0 * sx, -42.0 * sy),
				c + Vector2(-10.0 * sx, 2.0 * sy),
			])
			var uwr := PackedVector2Array([
				c + Vector2(14.0 * sx, 16.0 * sy),
				c + Vector2(34.0 * sx, -38.0 * sy),
				c + Vector2(24.0 * sx, -42.0 * sy),
				c + Vector2(10.0 * sx, 2.0 * sy),
			])
			draw_colored_polygon(uwl, fill_col)
			draw_colored_polygon(uwr, fill_col)
			uwl.append(uwl[0])
			uwr.append(uwr[0])
			draw_polyline(uwl, hull_col, 1.8, true)
			draw_polyline(uwr, hull_col, 1.8, true)
			_draw_ellipse_arc(c + Vector2(0.0, -4.0 * sy), 6.0 * sx, 9.0 * sy, 0.0, TAU, 14, accent, 1.4)
		elif sil_type == "delta":
			var delta_p := PackedVector2Array([
				c + Vector2(0.0, -44.0 * sy),
				c + Vector2(36.0 * sx, 32.0 * sy),
				c + Vector2(12.0 * sx, 24.0 * sy),
				c + Vector2(0.0, 34.0 * sy),
				c + Vector2(-12.0 * sx, 24.0 * sy),
				c + Vector2(-36.0 * sx, 32.0 * sy),
			])
			draw_colored_polygon(delta_p, fill_col)
			var do := PackedVector2Array(delta_p)
			do.append(delta_p[0])
			draw_polyline(do, hull_col, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 6.0 * sy), 7.5 * sx, 12.0 * sy, 0.0, TAU, 14, accent, 1.4)
		else:
			var body_d := PackedVector2Array([
				c + Vector2(0.0, -42.0 * sy),
				c + Vector2(10.0 * sx, -8.0 * sy),
				c + Vector2(38.0 * sx, 22.0 * sy),
				c + Vector2(32.0 * sx, 32.0 * sy),
				c + Vector2(10.0 * sx, 24.0 * sy),
				c + Vector2(0.0, 34.0 * sy),
				c + Vector2(-10.0 * sx, 24.0 * sy),
				c + Vector2(-32.0 * sx, 32.0 * sy),
				c + Vector2(-38.0 * sx, 22.0 * sy),
				c + Vector2(-10.0 * sx, -8.0 * sy),
			])
			draw_colored_polygon(body_d, fill_col)
			var bdo := PackedVector2Array(body_d)
			bdo.append(body_d[0])
			draw_polyline(bdo, hull_col, 2.0, true)
			_draw_ellipse_arc(c + Vector2(0.0, 0.0), 7.0 * sx, 12.0 * sy, 0.0, TAU, 14, accent, 1.4)

	func _draw_radar_scope(center: Vector2, rx: float, ry: float, accent: Color, sweep_col: Color = Color(0, 0, 0, 0)) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var rshape: String = str(th.get("radar_shape", "circle_crt"))
		var bg_sc: Color = th["bg_scope"] as Color
		var dim_c: Color = th["dim"] as Color
		var hi_c: Color = th["text_hi"] as Color
		var al_c: Color = th["alert"] as Color
		var sec_c: Color = th["secondary"] as Color
		var swp: Color = sweep_col if sweep_col.a > 0.05 else accent

		if rshape == "oct_imp":
			# Imperial / First Order: stark octagonal Sienar scope + angular range diamond
			_draw_poly_ring(center, rx, ry, 8, PI / 8.0, bg_sc, 1.0, true)
			_draw_poly_ring(center, rx, ry, 8, PI / 8.0, accent, 2.0, false)
			_draw_poly_ring(center, rx * 0.68, ry * 0.68, 8, PI / 8.0, dim_c, 1.0, false)
			_draw_poly_ring(center, rx * 0.36, ry * 0.36, 4, 0.0, Color(accent.r, accent.g, accent.b, 0.55), 1.0, false)
		elif rshape == "hex_cis":
			# Separatist CIS / Sith: hexagonal optical droid scanner
			_draw_poly_ring(center, rx, ry, 6, -PI * 0.5, bg_sc, 1.0, true)
			_draw_poly_ring(center, rx, ry, 6, -PI * 0.5, accent, 2.0, false)
			_draw_poly_ring(center, rx * 0.64, ry * 0.64, 6, -PI * 0.5, dim_c, 1.0, false)
			_draw_poly_ring(center, rx * 0.32, ry * 0.32, 3, -PI * 0.5, Color(accent.r, accent.g, accent.b, 0.55), 1.0, false)
		elif rshape == "circle_holo":
			# Prequel Republic / Naboo / Resistance: crisp thin concentric holographic arcs
			_draw_ellipse_fill(center, rx, ry, 32, bg_sc)
			_draw_ellipse_arc(center, rx, ry, 0.0, TAU, 36, accent, 1.6)
			_draw_ellipse_arc(center, rx * 0.70, ry * 0.70, 0.0, TAU, 28, Color(dim_c.r, dim_c.g, dim_c.b, 0.72), 1.0)
			_draw_ellipse_arc(center, rx * 0.38, ry * 0.38, 0.0, TAU, 24, Color(accent.r, accent.g, accent.b, 0.45), 1.0)
			for tk in range(8):
				var ta_k: float = float(tk) * (TAU / 8.0)
				draw_line(center + Vector2(cos(ta_k) * rx * 0.88, sin(ta_k) * ry * 0.88), center + Vector2(cos(ta_k) * rx, sin(ta_k) * ry), accent, 1.2)
		else:
			# Original Trilogy Rebel / Corellian / Bespin / Hoth / Bounty: 1977 circular CRT scope
			_draw_ellipse_fill(center, rx, ry, 32, bg_sc)
			_draw_ellipse_arc(center, rx, ry, 0.0, TAU, 36, accent, 2.0)
			_draw_ellipse_arc(center, rx * 0.72, ry * 0.72, 0.0, TAU, 28, dim_c, 1.0)
			_draw_ellipse_arc(center, rx * 0.44, ry * 0.44, 0.0, TAU, 24, Color(accent.r, accent.g, accent.b, 0.50), 1.0)
			_draw_ellipse_arc(center, rx * 0.20, ry * 0.20, 0.0, TAU, 16, Color(swp.r, swp.g, swp.b, 0.48), 1.0)

		draw_line(Vector2(center.x - rx * 0.92, center.y), Vector2(center.x + rx * 0.92, center.y), Color(dim_c.r, dim_c.g, dim_c.b, 0.65), 1.0, true)
		draw_line(Vector2(center.x, center.y - ry * 0.92), Vector2(center.x, center.y + ry * 0.92), Color(dim_c.r, dim_c.g, dim_c.b, 0.65), 1.0, true)

		var sweep_a: float = fmod(t * 1.85, TAU) - PI * 0.5
		for tr in range(5):
			var ta: float = sweep_a - float(tr) * 0.11
			var alpha: float = (1.0 - float(tr) / 5.0) * 0.52
			var end_p := Vector2(center.x + cos(ta) * rx * 0.92, center.y + sin(ta) * ry * 0.92)
			draw_line(center, end_p, Color(swp.r, swp.g, swp.b, alpha), 1.8 if tr == 0 else 1.1, true)

		var dot_scale_x: float = rx / maxf(1.0, ry)
		for b in owner_hud._radar_blips:
			var bx: float = center.x + float(b["x"]) * rx * 0.88
			var by: float = center.y + float(b["y"]) * ry * 0.88
			var bp := Vector2(bx, by)
			var team: String = str(b["team"])
			var is_lck: bool = bool(b.get("locked", false))
			if team == "capital":
				var drx: float = 4.4 * dot_scale_x
				var dry: float = 4.4
				var dm := PackedVector2Array([
					bp + Vector2(0.0, -dry),
					bp + Vector2(drx, 0.0),
					bp + Vector2(0.0, dry),
					bp + Vector2(-drx, 0.0),
				])
				draw_colored_polygon(dm, Color(sec_c.r, sec_c.g, sec_c.b, 0.85))
				dm.append(dm[0])
				draw_polyline(dm, hi_c, 1.0, true)
			elif team == "enemy":
				var erx: float = 3.5 * dot_scale_x
				var ery: float = 3.5
				_draw_ellipse_fill(bp, erx * 1.4, ery * 1.4, 10, Color(al_c.r, al_c.g, al_c.b, 0.28))
				_draw_ellipse_fill(bp, erx, ery, 10, al_c)
				if is_lck:
					var brx: float = 7.4 * dot_scale_x
					var bry: float = 7.4
					var lcol: Color = al_c if owner_hud._lock_progress >= 1.0 else hi_c
					draw_rect(Rect2(bx - brx, by - bry, brx * 2.0, bry * 2.0), lcol, false, 1.5)
			else:
				var arx: float = 2.8 * dot_scale_x
				var ary: float = 2.8
				_draw_ellipse_fill(bp, arx, ary, 10, sec_c)

		var ch_x: float = 4.5 * dot_scale_x
		var ch_y: float = 5.4
		var chev := PackedVector2Array([
			center + Vector2(0.0, -ch_y),
			center + Vector2(ch_x, ch_y * 0.72),
			center + Vector2(0.0, ch_y * 0.22),
			center + Vector2(-ch_x, ch_y * 0.72),
		])
		draw_colored_polygon(chev, hi_c)

	# Theme-unified Ability Tiles: ZERO per-ability rainbow magenta/lime/blue colors!
	func _draw_ability_tiles(x0: float, y0: float, total_w: float, tile_h: float, font: Font, compact_font: int, gap: float = 4.0) -> void:
		var th: Dictionary = _th()
		var pr: Color = th["primary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var tw: float = (total_w - gap * 2.0) / 3.0
		for si in range(3):
			var tx: float = x0 + float(si) * (tw + gap)
			var sp_d: Dictionary = owner_hud._ability_specs[si] as Dictionary
			var cd_v: float = owner_hud._cds[si]
			var max_cd: float = maxf(0.1, float(sp_d.get("max_cd", 8.0)))
			var ready: bool = cd_v <= 0.05
			var act: bool = bool(sp_d.get("active", false))
			var code: String = owner_hud._short_ability_code(str(sp_d.get("label", "SYS")))
			var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)

			var bg: Color = Color(pr.r * 0.22, pr.g * 0.22, pr.b * 0.22, 0.94) if act else (Color(bg_p.r + 0.014, bg_p.g + 0.014, bg_p.b + 0.014, 0.94) if ready else Color(bg_p.r, bg_p.g, bg_p.b, 0.88))
			var bcol: Color = hi if act else (pr if ready else dm)
			draw_rect(Rect2(tx, y0, tw, tile_h), bg, true)
			draw_rect(Rect2(tx, y0, tw, tile_h), bcol, false, 1.5 if (act or ready) else 1.0)
			if act:
				draw_rect(Rect2(tx, y0, 3.0, tile_h), hi, true)

			draw_string(font, Vector2(tx, y0 + tile_h * 0.40), code, HORIZONTAL_ALIGNMENT_CENTER, int(tw), compact_font, hi if (act or ready) else Color(hi.r * 0.58, hi.g * 0.58, hi.b * 0.58))
			var st_txt: String = "ACT" if act else ("RDY" if ready else "%.0fs" % ceilf(cd_v))
			var st_col: Color = hi if act else (pr if ready else Color(pr.r * 0.65, pr.g * 0.65, pr.b * 0.65))
			draw_string(font, Vector2(tx, y0 + tile_h * 0.74), st_txt, HORIZONTAL_ALIGNMENT_CENTER, int(tw), maxi(8, compact_font - 1), st_col)

			var bw: float = tw - 6.0
			draw_rect(Rect2(tx + 3.0, y0 + tile_h - 7.0, bw, 4.0), gr, true)
			var bar_col: Color = hi if act else (pr if ready else dm)
			draw_rect(Rect2(tx + 3.0, y0 + tile_h - 7.0, bw * fill_f, 4.0), bar_col, true)

	# Theme-unified Ability Rows: strictly adheres to cockpit Era x Faction monochrome palette!
	func _draw_ability_rows(x0: float, y0: float, total_w: float, total_h: float, font: Font, name_sz: int, state_sz: int, use_full_name: bool = false) -> void:
		var th: Dictionary = _th()
		var pr: Color = th["primary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var gap: float = maxf(3.0, total_h * 0.045)
		var rh: float = (total_h - gap * 2.0) / 3.0
		for si in range(3):
			var ry: float = y0 + float(si) * (rh + gap)
			var sp_d: Dictionary = owner_hud._ability_specs[si] as Dictionary
			var cd_v: float = owner_hud._cds[si]
			var max_cd: float = maxf(0.1, float(sp_d.get("max_cd", 8.0)))
			var ready: bool = cd_v <= 0.05
			var act: bool = bool(sp_d.get("active", false))
			var raw_lbl: String = str(sp_d.get("label", "SYS")).to_upper()
			var lbl: String = raw_lbl.left(8) if use_full_name else owner_hud._short_ability_code(raw_lbl)
			var fill_f: float = 1.0 if ready else clampf(1.0 - cd_v / max_cd, 0.0, 1.0)

			var bg: Color = Color(pr.r * 0.22, pr.g * 0.22, pr.b * 0.22, 0.94) if act else (Color(bg_p.r + 0.012, bg_p.g + 0.012, bg_p.b + 0.012, 0.94) if ready else Color(bg_p.r, bg_p.g, bg_p.b, 0.90))
			var bcol: Color = hi if act else (pr if ready else dm)
			draw_rect(Rect2(x0, ry, total_w, rh), bg, true)
			draw_rect(Rect2(x0, ry, total_w, rh), bcol, false, 1.3 if (act or ready) else 1.0)
			if act or ready:
				draw_rect(Rect2(x0, ry, 2.5, rh), bcol, true)

			var top_y: float = ry + minf(rh * 0.48, float(name_sz) + 3.0)
			var st_txt: String = "ACT" if act else ("RDY" if ready else "%.1fs" % cd_v)
			var st_col: Color = hi if act else (pr if ready else Color(pr.r * 0.62, pr.g * 0.62, pr.b * 0.62))
			draw_string(font, Vector2(x0 + 6.0, top_y), lbl, HORIZONTAL_ALIGNMENT_LEFT, int(total_w * 0.62), name_sz, hi if (act or ready) else Color(hi.r * 0.56, hi.g * 0.56, hi.b * 0.56))
			draw_string(font, Vector2(x0 + 4.0, top_y), st_txt, HORIZONTAL_ALIGNMENT_RIGHT, int(total_w - 10.0), state_sz, st_col)

			var bar_h: float = clampf(rh * 0.24, 5.0, 10.0)
			var bar_y: float = ry + rh - bar_h - 4.0
			var bar_w: float = total_w - 12.0
			draw_rect(Rect2(x0 + 6.0, bar_y, bar_w, bar_h), gr, true)
			var bar_col: Color = hi if act else (pr if ready else dm)
			draw_rect(Rect2(x0 + 6.0, bar_y, bar_w * fill_f, bar_h), bar_col, true)

	func _draw_analog_dial_val(center: Vector2, radius: float, frac: float, col: Color, lbl: String, val_txt: String, font: Font, border_col: Color = Color(0, 0, 0, 0)) -> void:
		var th: Dictionary = _th()
		var bg_sc: Color = th["bg_scope"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var b_c: Color = border_col if border_col.a > 0.05 else (th["dim"] as Color)
		_draw_ellipse_fill(center, radius, radius, 28, bg_sc)
		_draw_ellipse_arc(center, radius, radius, 0.0, TAU, 32, b_c, 1.8)
		var a_start: float = PI * 0.75
		var a_span: float = PI * 1.50
		_draw_ellipse_arc(center, radius - 9.0, radius - 9.0, a_start, a_start + a_span, 24, gr, 3.4)
		_draw_ellipse_arc(center, radius - 9.0, radius - 9.0, a_start, a_start + a_span * clampf(frac, 0.02, 1.0), 22, col, 4.2)
		for k in range(12):
			var a: float = float(k) * TAU / 12.0
			draw_line(center + Vector2(cos(a), sin(a)) * (radius - 8.0), center + Vector2(cos(a), sin(a)) * (radius - 2.0), b_c, 1.1, true)
		var needle_a: float = a_start + a_span * clampf(frac, 0.0, 1.0)
		var tip := center + Vector2(cos(needle_a), sin(needle_a)) * (radius - 13.0)
		draw_line(center, tip, hi, 2.2, true)
		draw_circle(center, 4.0, col)
		var val_sz: int = clampi(int(radius * 0.34), 11, 20)
		var lbl_sz: int = clampi(int(radius * 0.20), 9, 12)
		draw_string(font, Vector2(center.x - radius * 0.8, center.y + radius * 0.34), val_txt, HORIZONTAL_ALIGNMENT_CENTER, int(radius * 1.6), val_sz, hi)
		draw_string(font, Vector2(center.x - radius * 0.6, center.y + radius * 0.62), lbl, HORIZONTAL_ALIGNMENT_CENTER, int(radius * 1.2), lbl_sz, col)

	func _draw_lock_reticle(lc_c: Vector2, r: float, accent: Color, font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var al_c: Color = th["alert"] as Color
		var wn_c: Color = th["warn"] as Color
		var dm_c: Color = th["dim"] as Color
		var locked: bool = owner_hud._lock_progress >= 1.0
		var l_pulse: float = 0.68 + 0.32 * sin(t * 14.0)
		var lcol: Color = Color(al_c.r, al_c.g, al_c.b, l_pulse) if locked else (wn_c if owner_hud._lock_progress > 0.02 else accent)
		var rshape: String = str(th.get("radar_shape", "circle_crt"))
		if rshape == "oct_imp":
			_draw_poly_ring(lc_c, r, r, 8, PI / 8.0, Color(accent.r, accent.g, accent.b, 0.60), 1.3)
		elif rshape == "hex_cis":
			_draw_poly_ring(lc_c, r, r, 6, -PI * 0.5, Color(accent.r, accent.g, accent.b, 0.60), 1.3)
		else:
			_draw_ellipse_arc(lc_c, r, r, 0.0, TAU, 24, Color(accent.r, accent.g, accent.b, 0.55), 1.3)
		draw_line(lc_c + Vector2(-r - 5.0, 0.0), lc_c + Vector2(-r * 0.56, 0.0), accent, 1.2)
		draw_line(lc_c + Vector2(r * 0.56, 0.0), lc_c + Vector2(r + 5.0, 0.0), accent, 1.2)
		draw_line(lc_c + Vector2(0.0, -r - 5.0), lc_c + Vector2(0.0, -r * 0.56), accent, 1.2)
		draw_line(lc_c + Vector2(0.0, r * 0.56), lc_c + Vector2(0.0, r + 5.0), accent, 1.2)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(lc_c, r * 0.84, r * 0.84, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, lcol, 2.6)
			var lt: String = "LOCK" if locked else "%d%%" % roundi(owner_hud._lock_progress * 100.0)
			draw_string(font, Vector2(lc_c.x - r, lc_c.y + 4.0), lt, HORIZONTAL_ALIGNMENT_CENTER, int(r * 2.0), 11 if locked else 10, lcol)
		else:
			_draw_ellipse_arc(lc_c, r * 0.36, r * 0.36, 0.0, TAU, 16, dm_c, 1.2)
			draw_string(font, Vector2(lc_c.x - r, lc_c.y + 4.0), "SCAN", HORIZONTAL_ALIGNMENT_CENTER, int(r * 2.0), 9, accent)

	# =========================================================================
	# NATIVE 1: awing_native (awing.glb, vwing.glb) - 10-screen atlas
	# Adapts cleanly: OT A-Wing (warm amber/sage CRT) vs PT V-Wing (glacial blue holo)
	# vs Old Republic Aurek (antique brass/teal)!
	# =========================================================================
	func _draw_awing_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var pr: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. Left Main MFD (10..215, 100..352)
		_draw_screen_box(12.0, 102.0, 214.0, 350.0, bg_p, dm, pr, 12.0, 24.0)
		draw_string(font, Vector2(18.0, 121.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 94, 13, shd_col)
		draw_string(font, Vector2(114.0, 121.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 94, 13, hull_col)
		var aw_c := Vector2(113.0, 198.0)
		_draw_ellipse_arc(aw_c, 55.0, 55.0, 0.0, TAU, 32, Color(dm.r, dm.g, dm.b, 0.65), 1.3)
		_draw_seg_shield_ring(aw_c, 62.0, 62.0, owner_hud._shield_f, shd_col, gr, 4.8)
		_draw_wireframe_silhouette(aw_c, 0.88, 0.88, hull_col, pr, owner_hud._silhouette_type)
		_draw_seg_hbar(20.0, 268.0, 186.0, 6.5, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(20.0, 279.0, 186.0, 6.5, 10, owner_hud._hull_f, hull_col, gr)
		_draw_ability_tiles(16.0, 292.0, 194.0, 52.0, font, 12, 4.0)

		# 2. Center Circular Radar Scope (center=(296,417), r=82)
		_draw_radar_scope(Vector2(296.0, 417.0), 82.0, 82.0, pr, sec)

		# 3. Center Upper Wide Display (292..502, 10..96)
		_draw_screen_box(293.0, 11.0, 501.0, 95.0, bg_p, dm, pr, 10.0)
		draw_line(Vector2(302.0, 56.0), Vector2(492.0, 56.0), dm, 1.1)
		draw_string(font, Vector2(302.0, 32.0), owner_hud._ship_label.left(16), HORIZONTAL_ALIGNMENT_LEFT, 132, 11, hi)
		draw_string(font, Vector2(432.0, 32.0), "TGT:%d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_RIGHT, 62, 11, pr)
		var amp1: float = 8.0 + owner_hud._speed_f * 10.0
		var amp2: float = 6.0 + owner_hud._heat_f * 11.0
		var w1_pts := PackedVector2Array()
		var w2_pts := PackedVector2Array()
		var wx: float = 304.0
		while wx <= 492.0:
			var ph: float = (wx - 304.0) * 0.085 - t * 4.2
			w1_pts.append(Vector2(wx, clampf(56.0 + sin(ph) * amp1 + sin(ph * 2.4) * 3.5, 36.0, 80.0)))
			w2_pts.append(Vector2(wx, clampf(58.0 + cos(ph * 1.35 + t * 1.6) * amp2, 36.0, 80.0)))
			wx += 4.0
		draw_polyline(w1_pts, pr, 1.6, true)
		draw_polyline(w2_pts, al_c if owner_hud._overheated else sec, 1.4, true)
		var al: Dictionary = _active_alert(t)
		if not str(al["msg"]).is_empty() and bool(al["flash"]):
			draw_rect(Rect2(304.0, 42.0, 186.0, 26.0), Color(al_c.r * 0.16, al_c.g * 0.05, al_c.b * 0.05, 0.92), true)
			draw_rect(Rect2(304.0, 42.0, 186.0, 26.0), al["col"] as Color, false, 1.8)
			draw_string(font, Vector2(304.0, 60.0), str(al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 186, 13, hi)

		# 4. Right Tactical Screen (328..472, 120..244)
		_draw_screen_box(329.0, 121.0, 471.0, 243.0, bg_p, dm, pr, 10.0, 20.0)
		draw_rect(Rect2(336.0, 127.0, 66.0, 18.0), Color(pr.r * 0.14, pr.g * 0.14, pr.b * 0.14, 0.90), true)
		draw_rect(Rect2(336.0, 127.0, 66.0, 18.0), pr, false, 1.3)
		draw_string(font, Vector2(336.0, 140.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 66, 11, hi)
		draw_rect(Rect2(414.0, 130.0, 12.0, 6.0), hull_col, true)
		draw_rect(Rect2(430.0, 130.0, 12.0, 6.0), shd_col, true)
		draw_rect(Rect2(446.0, 130.0, 12.0, 6.0), heat_col, true)
		_draw_lock_reticle(Vector2(400.0, 181.0), 27.0, pr, font)
		var alt_disp: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_rect(Rect2(335.0, 219.0, 130.0, 18.0), Color(bg_p.r, bg_p.g, bg_p.b, 0.94), true)
		draw_string(font, Vector2(335.0, 232.0), "ALT " + alt_disp.left(12), HORIZONTAL_ALIGNMENT_CENTER, 130, 10, sec)

		# 5. Far-Right 3 Vertical Bar Gauges: SPD, BST, WPN (388, 431, 474; y=262..375)
		var bar_xs: Array[float] = [388.0, 431.0, 474.0]
		var bar_vals: Array[float] = [owner_hud._speed_f, 1.0 if owner_hud._boosting else owner_hud._boost_f, owner_hud._heat_f]
		var bar_lbls: Array[String] = ["SPD", "BST", "WPN"]
		var bar_cols: Array[Color] = [spd_col, hi if owner_hud._boosting else sec, heat_col]
		var bar_his: Array[Color] = [hi, hi, al_c if owner_hud._overheated else th["warn"] as Color]
		for bi in range(3):
			var bx0: float = bar_xs[bi]
			_draw_screen_box(bx0, 262.0, bx0 + 29.0, 374.0, bg_p, dm, pr, 5.0)
			draw_string(font, Vector2(bx0, 275.0), bar_lbls[bi], HORIZONTAL_ALIGNMENT_CENTER, 30, 8, hi)
			_draw_seg_vbar(bx0 + 4.0, 281.0, 22.0, 87.0, 10, bar_vals[bi], bar_cols[bi], gr, bar_his[bi])

		# 6. Right-Center Vertical Shield Reserve Bar (144..188, 374..498)
		_draw_screen_box(144.0, 374.0, 188.0, 498.0, bg_p, dm, pr, 7.0)
		draw_string(font, Vector2(144.0, 389.0), "SHD", HORIZONTAL_ALIGNMENT_CENTER, 44, 10, shd_col)
		_draw_seg_vbar(151.0, 396.0, 30.0, 94.0, 11, owner_hud._shield_f, shd_col, gr)

		# 7. Left & Right Analog Circular Dials
		_draw_analog_dial_val(Vector2(68.0, 446.0), 49.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font, dm)
		_draw_analog_dial_val(Vector2(447.0, 446.0), 49.0, owner_hud._heat_f, heat_col, "WPN", "OVH" if owner_hud._overheated else "%d%%" % heat_pct, font, dm)

		# 8. Far-Left Small Upper Status Block (11..66, 11..80)
		_draw_screen_box(11.0, 11.0, 66.0, 80.0, bg_p, dm, pr, 6.0)
		draw_rect(Rect2(17.0, 21.0, 42.0 * maxf(0.15, owner_hud._hull_f), 7.0), hull_col, true)
		draw_rect(Rect2(17.0, 34.0, 42.0 * maxf(0.15, owner_hud._shield_f), 7.0), shd_col, true)
		draw_rect(Rect2(17.0, 47.0, 42.0 * maxf(0.15, 1.0 - owner_hud._heat_f), 7.0), heat_col, true)
		var sys_col: Color = al_c if (owner_hud._buzz_count > 0 or owner_hud._overheated) else (hi if owner_hud._boosting else sec)
		draw_rect(Rect2(17.0, 60.0, 42.0, 7.0), sys_col, true)

		# 9. Upper-Left Coaming Visor Strip (238..280, 112..312)
		_draw_screen_box(239.0, 113.0, 279.0, 311.0, bg_p, dm, pr, 7.0)
		var v_lit: int = roundi(owner_hud._speed_f * 12.0)
		for vi in range(12):
			var vy: float = 290.0 - float(vi) * 15.0
			var on: bool = owner_hud._boosting or (vi < v_lit)
			var vcol: Color = gr
			if on:
				if owner_hud._boosting:
					var wave: float = 0.70 + 0.30 * sin(t * 14.0 - float(vi) * 0.55)
					vcol = Color(hi.r * wave, hi.g * wave, hi.b * wave, 1.0)
				else:
					vcol = sec if vi < 5 else (pr if vi < 10 else hi)
			draw_rect(Rect2(247.0, vy, 24.0, 9.0), vcol, true)

	# =========================================================================
	# NATIVE 2: n1_native (n1.glb) - Episode I Royal Naboo N-1 7-screen atlas
	# Refined royal cobalt, pale silver-azure & champagne-gold (zero garish neon!)
	# =========================================================================
	func _draw_n1_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var nab_bg := Color(0.026, 0.072, 0.165, 1.0)
		var nab_deep := Color(0.014, 0.038, 0.095, 1.0)
		var nab_blue: Color = th["dim"] as Color
		var nab_cyan: Color = th["primary"] as Color
		var nab_gold: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var al_c: Color = th["alert"] as Color
		var gr: Color = th["grid"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. LEFT_CRT (10..246, 12..248): Royal Naboo Telemetry CRT
		var lc := Vector2(128.0, 130.0)
		_draw_ellipse_fill(lc, 118.0, 118.0, 40, nab_bg)
		_draw_ellipse_fill(lc, 100.0, 100.0, 36, nab_deep)
		_draw_ellipse_arc(lc, 114.0, 114.0, 0.0, TAU, 40, nab_cyan, 2.2)
		_draw_seg_shield_ring(lc, 104.0, 104.0, owner_hud._shield_f, shd_col, gr, 6.5)
		var orb_c := lc + Vector2(0.0, -44.0)
		_draw_ellipse_fill(orb_c, 25.0, 25.0, 24, Color(nab_gold.r * 0.65, nab_gold.g * 0.65, nab_gold.b * 0.65, 0.90) if owner_hud._shield_f > 0.25 else Color(al_c.r * 0.85, al_c.g * 0.45, al_c.b * 0.35, 0.92))
		_draw_ellipse_arc(orb_c, 30.0, 30.0, 0.0, TAU, 24, nab_cyan, 1.6)
		_draw_wireframe_silhouette(orb_c, 0.42, 0.42, nab_deep, hi, "delta")
		var ld_c := lc + Vector2(-44.0, 18.0)
		_draw_ellipse_fill(ld_c, 32.0, 32.0, 24, Color(0.018, 0.052, 0.120, 0.95))
		_draw_seg_shield_ring(ld_c, 27.0, 27.0, owner_hud._hull_f, hull_col, gr, 5.0)
		draw_string(font, ld_c + Vector2(-24.0, 5.0), "%d" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 13, hi)
		var rd_c := lc + Vector2(44.0, 18.0)
		_draw_ellipse_fill(rd_c, 32.0, 32.0, 24, Color(0.018, 0.052, 0.120, 0.95))
		_draw_ellipse_arc(rd_c, 28.0, 28.0, 0.0, TAU, 24, nab_cyan, 1.6)
		var rot_a: float = t * (1.8 + 4.5 * owner_hud._speed_f)
		for bi in range(3):
			var ba: float = rot_a + float(bi) * (TAU / 3.0)
			var bp := rd_c + Vector2(cos(ba) * 22.0, sin(ba) * 22.0)
			draw_line(rd_c, bp, hi if owner_hud._boosting else nab_cyan, 2.8, true)
		_draw_ellipse_fill(rd_c, 6.5, 6.5, 12, nab_gold if owner_hud._boosting else nab_cyan)
		draw_string(font, Vector2(48.0, 198.0), "SHD %d%%  SPD %d%%" % [shd_pct, spd_pct], HORIZONTAL_ALIGNMENT_CENTER, 160, 13, hi)
		draw_string(font, Vector2(68.0, 218.0), "N-1 ROYAL", HORIZONTAL_ALIGNMENT_CENTER, 120, 11, nab_gold)

		# 2. RIGHT_CRT (266..502, 12..248): Royal Naboo Tactical Radar CRT
		var rc := Vector2(384.0, 130.0)
		_draw_ellipse_fill(rc, 118.0, 118.0, 40, nab_bg)
		_draw_ellipse_fill(rc, 96.0, 96.0, 36, nab_deep)
		_draw_ellipse_arc(rc, 114.0, 114.0, 0.0, TAU, 40, nab_cyan, 2.2)
		_draw_ellipse_arc(rc, 96.0, 96.0, 0.0, TAU, 36, nab_gold, 1.4)
		var d_ang: float = 0.24 + 0.08 * sin(t * 1.4)
		for di in range(2):
			var ds: float = 52.0 if di == 0 else 32.0
			var da: float = d_ang if di == 0 else -d_ang * 1.25
			var ca: float = cos(da)
			var sa: float = sin(da)
			var sq := PackedVector2Array([
				rc + Vector2((-ds) * ca - (-ds) * sa, (-ds) * sa + (-ds) * ca),
				rc + Vector2((ds) * ca - (-ds) * sa, (ds) * sa + (-ds) * ca),
				rc + Vector2((ds) * ca - (ds) * sa, (ds) * sa + (ds) * ca),
				rc + Vector2((-ds) * ca - (ds) * sa, (-ds) * sa + (ds) * ca),
			])
			draw_colored_polygon(sq, Color(nab_cyan.r, nab_cyan.g, nab_cyan.b, 0.14) if di == 0 else Color(nab_gold.r, nab_gold.g, nab_gold.b, 0.14))
			sq.append(sq[0])
			draw_polyline(sq, nab_cyan if di == 0 else nab_gold, 1.5, true)
		_draw_radar_scope(rc, 84.0, 84.0, nab_cyan, nab_gold)
		draw_string(font, Vector2(314.0, 56.0), "TGT %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 140, 12, hi)

		# 3. CENTER_HORIZ (166..346, 260..440): Bolted-Bezel Artificial Horizon + Lock CRT
		var hc := Vector2(256.0, 350.0)
		_draw_ellipse_fill(hc, 88.0, 88.0, 36, Color(0.055, 0.145, 0.300, 1.0))
		var hemi := PackedVector2Array()
		for hi_i in range(19):
			var ha: float = float(hi_i) / 18.0 * PI
			hemi.append(hc + Vector2(cos(ha) * 86.0, sin(ha) * 86.0))
		draw_colored_polygon(hemi, Color(0.022, 0.068, 0.175, 1.0))
		_draw_ellipse_arc(hc, 86.0, 86.0, 0.0, TAU, 36, nab_cyan, 2.0)
		draw_line(hc + Vector2(-78.0, 0.0), hc + Vector2(78.0, 0.0), hi, 1.8, true)
		_draw_ellipse_arc(hc, 26.0, 26.0, 0.0, TAU, 24, hi, 1.8)
		_draw_ellipse_arc(hc + Vector2(0.0, -18.0), 14.0, 14.0, 0.0, TAU, 18, nab_gold, 1.5)
		draw_line(hc + Vector2(0.0, -68.0), hc + Vector2(0.0, 68.0), Color(hi.r, hi.g, hi.b, 0.50), 1.2, true)
		if owner_hud._lock_progress > 0.02:
			var lcol: Color = al_c if owner_hud._lock_progress >= 1.0 else nab_gold
			_draw_ellipse_arc(hc, 46.0, 46.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, lcol, 4.0)
		draw_string(font, Vector2(186.0, 412.0), "LOCK" if owner_hud._lock_progress >= 1.0 else owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 140, 13, al_c if owner_hud._lock_progress >= 1.0 else hi)

		# 4. POWER_BAR (12..152, 268..326): Recessed 6-Bar Naboo Silver-Blue Throttle Meter
		_draw_screen_box(14.0, 270.0, 150.0, 324.0, nab_deep, nab_blue, nab_cyan, 4.0)
		var lit_bars: int = clampi(maxi(1, roundi(owner_hud._speed_f * 6.0)), 1, 6)
		for pi in range(6):
			var px: float = 22.0 + float(pi) * 20.5
			var pcol: Color = hi if (owner_hud._boosting and pi < lit_bars) else (nab_cyan if pi < lit_bars else gr)
			draw_rect(Rect2(px, 280.0, 15.5, 34.0), pcol, true)

		# 5. LED_MATRIX (12..152, 340..500): Restrained Champagne-Gold & Silver-Blue Royal Status Lamps
		_draw_screen_box(14.0, 342.0, 150.0, 498.0, nab_deep, nab_blue, nab_gold, 4.0)
		var heat_lit: int = clampi(maxi(1, roundi((0.20 + owner_hud._heat_f * 0.80) * 5.0)), 1, 5)
		var hull_lit: int = clampi(roundi(owner_hud._hull_f * 5.0), 1, 5)
		for row in range(5):
			var ly: float = 362.0 + float(row) * 28.0
			var h_on: bool = (4 - row) < heat_lit
			var s_on: bool = (4 - row) < hull_lit
			var l_col: Color = (al_c if owner_hud._overheated else nab_gold) if h_on else Color(0.12, 0.10, 0.06, 0.9)
			var r_col: Color = nab_cyan if s_on else Color(0.05, 0.10, 0.18, 0.9)
			_draw_ellipse_fill(Vector2(54.0, ly), 10.5, 10.5, 16, l_col)
			if h_on:
				_draw_ellipse_fill(Vector2(54.0, ly), 4.5, 4.5, 12, hi)
			_draw_ellipse_fill(Vector2(110.0, ly), 10.5, 10.5, 16, r_col)
			if s_on:
				_draw_ellipse_fill(Vector2(110.0, ly), 4.5, 4.5, 12, hi)

		# 6. SYSTEM_READ (360..500, 268..380)
		_draw_screen_box(362.0, 270.0, 498.0, 378.0, nab_deep, nab_blue, nab_cyan, 5.0)
		if not amsg.is_empty() and bool(alert["flash"]):
			draw_rect(Rect2(368.0, 276.0, 124.0, 22.0), Color(al_c.r * 0.24, al_c.g * 0.06, al_c.b * 0.06, 0.95), true)
			draw_string(font, Vector2(368.0, 292.0), amsg.left(12), HORIZONTAL_ALIGNMENT_CENTER, 124, 11, hi)
		else:
			draw_string(font, Vector2(368.0, 290.0), "SHD %d  HUL %d" % [shd_pct, hul_pct], HORIZONTAL_ALIGNMENT_CENTER, 124, 10, nab_cyan)
		_draw_ability_rows(368.0, 298.0, 124.0, 74.0, font, 10, 9, false)

		# 7. AUX_BARS (360..500, 392..500)
		_draw_screen_box(362.0, 394.0, 498.0, 498.0, nab_deep, nab_blue, nab_cyan, 5.0)
		draw_string(font, Vector2(368.0, 412.0), "OVHT" if owner_hud._overheated else "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 72, 10, heat_col)
		draw_string(font, Vector2(440.0, 412.0), "BST %d" % roundi(owner_hud._boost_f * 100.0), HORIZONTAL_ALIGNMENT_RIGHT, 52, 10, spd_col)
		_draw_seg_hbar(370.0, 422.0, 120.0, 16.0, 8, owner_hud._heat_f, heat_col, gr)
		_draw_seg_hbar(370.0, 446.0, 120.0, 16.0, 8, 1.0 if owner_hud._boosting else owner_hud._boost_f, spd_col, gr)
		var n1_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(368.0, 486.0), "ALT " + n1_alt.left(9), HORIZONTAL_ALIGNMENT_CENTER, 124, 11, nab_gold)

	# =========================================================================
	# NATIVE 2B: snowspeeder_native (snowspeeder.glb) - Episode V T-47
	# Cohesive ESB muted Hoth vermilion-crimson & warm sand-cream pilot CRTs
	# + restrained cold ice-slate rear gunner harpoon monitor!
	# =========================================================================
	func _draw_snowspeeder_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var crim_bg: Color = th["bg_panel"] as Color
		var crim_hi: Color = th["primary"] as Color
		var crim_hot: Color = th["secondary"] as Color
		var crim_dim: Color = th["dim"] as Color
		var crim_off: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var al_c: Color = th["alert"] as Color
		var ice_bg := Color(0.014, 0.036, 0.068, 1.0)
		var ice_hi := Color(0.46, 0.72, 0.86, 1.0)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. LEFT_RADAR (8..224, 8..176)
		_draw_screen_box(10.0, 10.0, 222.0, 174.0, crim_bg, crim_dim, crim_hi, 8.0, 16.0)
		_draw_radar_scope(Vector2(116.0, 96.0), 68.0, 64.0, crim_hi, crim_hot)
		draw_string(font, Vector2(18.0, 26.0), "TRK %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 82, 11, crim_hot)
		draw_string(font, Vector2(128.0, 26.0), owner_hud._fire_link.left(5), HORIZONTAL_ALIGNMENT_RIGHT, 84, 11, crim_hi)

		# 2. CENTER_BARS_TOP (236..504, 8..86)
		_draw_screen_box(238.0, 10.0, 502.0, 84.0, crim_bg, crim_dim, crim_hi, 5.0)
		var bar_lbls: Array[String] = ["THR", "LSR", "SHD"]
		var bar_vals: Array[float] = [owner_hud._speed_f, owner_hud._heat_f, owner_hud._shield_f]
		for bi in range(3):
			var by: float = 18.0 + float(bi) * 21.0
			draw_string(font, Vector2(246.0, by + 13.0), bar_lbls[bi], HORIZONTAL_ALIGNMENT_LEFT, 36, 11, crim_hot)
			var bcol: Color = hi if (bi == 0 and owner_hud._boosting) else (al_c if (bi == 1 and owner_hud._overheated) else crim_hi)
			_draw_seg_hbar(286.0, by, 206.0, 14.0, 14, bar_vals[bi], bcol, crim_off)

		# 3. CENTER_SCOPE (236..412, 98..274)
		var sc_c := Vector2(324.0, 186.0)
		_draw_ellipse_fill(sc_c, 86.0, 86.0, 36, crim_bg)
		_draw_ellipse_arc(sc_c, 82.0, 82.0, 0.0, TAU, 36, crim_hi, 2.6)
		_draw_ellipse_arc(sc_c, 64.0, 64.0, 0.0, TAU, 32, crim_dim, 1.5)
		_draw_seg_shield_ring(sc_c, 73.0, 73.0, owner_hud._hull_f, crim_hot if owner_hud._hull_f > 0.35 else al_c, crim_off, 5.2)
		draw_line(sc_c + Vector2(-72.0, 0.0), sc_c + Vector2(72.0, 0.0), crim_hi, 1.6, true)
		draw_line(sc_c + Vector2(0.0, -72.0), sc_c + Vector2(0.0, 72.0), crim_hi, 1.6, true)
		_draw_ellipse_arc(sc_c, 24.0, 24.0, 0.0, TAU, 24, crim_hot, 2.0)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(sc_c, 42.0, 42.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, hi, 3.6)
		draw_string(font, Vector2(264.0, 146.0), "LOCK" if owner_hud._lock_progress >= 1.0 else "SPD %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 120, 12, hi if owner_hud._lock_progress >= 1.0 else crim_hot)
		draw_string(font, Vector2(264.0, 238.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 120, 12, crim_hot)

		# 4. CENTER_SUB_STRIP (422..504, 98..274)
		_draw_screen_box(424.0, 100.0, 502.0, 272.0, crim_bg, crim_dim, crim_hi, 5.0)
		draw_string(font, Vector2(428.0, 118.0), "HEAT", HORIZONTAL_ALIGNMENT_CENTER, 70, 10, crim_hot)
		_draw_seg_vbar(438.0, 126.0, 20.0, 116.0, 10, owner_hud._heat_f, al_c if owner_hud._overheated else crim_hi, crim_off, hi)
		_draw_seg_vbar(468.0, 126.0, 20.0, 116.0, 10, owner_hud._boost_f, crim_hot if owner_hud._boosting else crim_hi, crim_off, hi)
		draw_string(font, Vector2(428.0, 260.0), "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 70, 11, hi)

		# 5. RIGHT_SYSTEMS (8..224, 188..344)
		_draw_screen_box(10.0, 190.0, 222.0, 342.0, crim_bg, crim_dim, crim_hi, 6.0)
		if not amsg.is_empty() and bool(alert["flash"]):
			draw_rect(Rect2(16.0, 196.0, 200.0, 20.0), Color(al_c.r * 0.35, al_c.g * 0.08, al_c.b * 0.08, 0.95), true)
			draw_string(font, Vector2(18.0, 211.0), amsg.left(18), HORIZONTAL_ALIGNMENT_CENTER, 196, 11, hi)
		else:
			var ss_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "HOTH"
			draw_string(font, Vector2(18.0, 210.0), "T-47  |  ALT " + ss_alt.left(8), HORIZONTAL_ALIGNMENT_CENTER, 196, 11, crim_hot)
		var sw_c := Vector2(64.0, 276.0)
		_draw_ellipse_arc(sw_c, 42.0, 42.0, 0.0, TAU, 24, crim_dim, 1.4)
		_draw_wireframe_silhouette(sw_c, 0.78, 0.78, crim_hot, crim_hi, "delta")
		_draw_ability_rows(114.0, 222.0, 100.0, 110.0, font, 10, 9, false)

		# 6. REAR_HARPOON_CRT (8..256, 356..504): Restrained Hoth AT-AT Harpoon Targeting CRT
		_draw_screen_box(10.0, 358.0, 254.0, 502.0, ice_bg, Color(0.18, 0.34, 0.46, 0.90), ice_hi, 6.0, 16.0)
		draw_rect(Rect2(24.0, 382.0, 154.0, 96.0), Color(0.20, 0.04, 0.04, 0.90), true)
		draw_rect(Rect2(24.0, 382.0, 154.0, 96.0), crim_hi, false, 1.6)
		var ax: float = 100.0 + sin(t * 1.6) * 8.0
		var ay: float = 434.0
		draw_rect(Rect2(ax - 24.0, ay - 22.0, 46.0, 22.0), hi, true)
		draw_rect(Rect2(ax + 22.0, ay - 16.0, 16.0, 12.0), hi, true)
		for leg_dx in [-20.0, -8.0, 8.0, 18.0]:
			draw_line(Vector2(ax + leg_dx, ay), Vector2(ax + leg_dx - 3.0, ay + 34.0), hi, 3.6, true)
		var wrap_y: float = ay + 14.0 + sin(t * 4.5) * 8.0
		draw_line(Vector2(ax - 32.0, wrap_y), Vector2(ax + 32.0, wrap_y), ice_hi, 1.8, true)
		draw_rect(Rect2(ax - 28.0, ay - 4.0, 54.0, 40.0), crim_hot, false, 1.6)
		for rp in range(6):
			var rpy: float = 386.0 + float(rp) * 15.0
			draw_rect(Rect2(190.0, rpy, 22.0, 10.0), crim_hi if rp < 4 else crim_hot, true)
			draw_rect(Rect2(218.0, rpy, 24.0, 10.0), ice_hi if rp % 2 == 0 else crim_dim, true)
		draw_string(font, Vector2(20.0, 374.0), "AT-AT TRK  |  HARPOON RDY", HORIZONTAL_ALIGNMENT_LEFT, 226, 11, hi)
		draw_string(font, Vector2(20.0, 495.0), "CABLE LOCK: %d%%   TGT %02d" % [roundi(owner_hud._lock_progress * 100.0), owner_hud._enemy_count], HORIZONTAL_ALIGNMENT_LEFT, 226, 10, ice_hi)

		# 7. REAR_BLUE_POD (268..376, 356..504)
		_draw_screen_box(270.0, 358.0, 374.0, 502.0, ice_bg, Color(0.18, 0.34, 0.46, 0.90), ice_hi, 5.0)
		var bp_c := Vector2(322.0, 424.0)
		_draw_ellipse_fill(bp_c, 36.0, 36.0, 24, Color(0.03, 0.12, 0.22, 1.0))
		_draw_seg_shield_ring(bp_c, 32.0, 32.0, owner_hud._speed_f, ice_hi, Color(0.05, 0.14, 0.24, 0.8), 4.8)
		_draw_ellipse_fill(bp_c, 9.0, 9.0, 14, hi if owner_hud._boosting else ice_hi)
		draw_string(font, Vector2(276.0, 378.0), "CABLE", HORIZONTAL_ALIGNMENT_CENTER, 92, 12, hi)
		draw_string(font, Vector2(276.0, 490.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 92, 11, ice_hi)

		# 8. REAR_SILL_GAUGE (388..504, 356..504)
		_draw_screen_box(390.0, 358.0, 502.0, 502.0, crim_bg, crim_hi, crim_hot, 5.0)
		_draw_seg_vbar(404.0, 372.0, 84.0, 104.0, 9, maxf(0.42, owner_hud._hull_f), crim_hi, crim_off, hi)
		draw_string(font, Vector2(394.0, 494.0), "CAP %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 104, 11, hi)

	# =========================================================================
	# NATIVE 2C: cloud_car_native (cloud_car.glb) - Episode V Storm IV Twin-Pod
	# Authentic 1980 ESB Bespin ochre-amber & warm ivory CRT instruments,
	# muted slate-teal radar scope, and smoked backlit military brow legends
	# (ZERO neon magenta/lime/pastel toy color blocks!).
	# =========================================================================
	func _draw_cloud_car_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var bg_dark: Color = th["bg_panel"] as Color
		var bg_teal: Color = th["bg_scope"] as Color
		var amb_hi: Color = th["primary"] as Color
		var amb_hot: Color = th["text_hi"] as Color
		var amb_dim: Color = th["dim"] as Color
		var amb_off: Color = th["grid"] as Color
		var teal_hi: Color = th["secondary"] as Color
		var teal_dim := Color(teal_hi.r * 0.42, teal_hi.g * 0.42, teal_hi.b * 0.42, 0.90)
		var al_c: Color = th["alert"] as Color
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. LEFT_RADAR (12..152, 12..188): Muted Slate-Teal Analog CRT Scanner
		_draw_screen_box(14.0, 14.0, 150.0, 186.0, bg_teal, teal_dim, teal_hi, 6.0, 16.0)
		draw_string(font, Vector2(20.0, 30.0), "SCAN  T:%02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 124, 11, amb_hot)
		_draw_radar_scope(Vector2(82.0, 92.0), 50.0, 48.0, teal_hi, amb_hi)
		draw_string(font, Vector2(20.0, 158.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 64, 10, shd_col)
		draw_string(font, Vector2(84.0, 158.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 60, 10, hull_col)
		_draw_seg_hbar(22.0, 164.0, 120.0, 8.0, 10, owner_hud._shield_f, shd_col, amb_off)
		_draw_seg_hbar(22.0, 174.0, 120.0, 8.0, 10, owner_hud._hull_f, hull_col, amb_off)

		# 2. CENTER_SCOPE (162..350, 12..188): Bespin Ochre-Amber Horizon & Targeting CRT
		_draw_screen_box(164.0, 14.0, 348.0, 186.0, bg_dark, amb_dim, amb_hi, 6.0, 18.0)
		draw_string(font, Vector2(172.0, 30.0), "BESPIN-4  |  %s" % owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_CENTER, 168, 11, amb_hot)
		var cs_c := Vector2(256.0, 100.0)
		_draw_ellipse_arc(cs_c, 56.0, 56.0, 0.0, TAU, 32, amb_dim, 1.8)
		_draw_seg_shield_ring(cs_c, 48.0, 48.0, owner_hud._speed_f, amb_hot if owner_hud._boosting else amb_hi, amb_off, 4.2)
		var hz_y: float = cs_c.y + sin(t * 0.9) * 4.0
		draw_line(Vector2(cs_c.x - 44.0, hz_y), Vector2(cs_c.x - 14.0, hz_y), amb_hi, 2.0, true)
		draw_line(Vector2(cs_c.x + 14.0, hz_y), Vector2(cs_c.x + 44.0, hz_y), amb_hi, 2.0, true)
		draw_line(Vector2(cs_c.x - 24.0, hz_y - 16.0), Vector2(cs_c.x + 24.0, hz_y - 16.0), amb_dim, 1.4, true)
		draw_line(Vector2(cs_c.x - 24.0, hz_y + 16.0), Vector2(cs_c.x + 24.0, hz_y + 16.0), amb_dim, 1.4, true)
		_draw_ellipse_arc(cs_c, 16.0, 16.0, 0.0, TAU, 20, amb_hot, 1.8)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(cs_c, 32.0, 32.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, al_c if owner_hud._lock_progress >= 1.0 else amb_hot, 3.2)
		draw_string(font, Vector2(172.0, 174.0), "SPD %3d%%   %s" % [spd_pct, "LOCKED" if owner_hud._lock_progress >= 1.0 else "REPULSOR"], HORIZONTAL_ALIGNMENT_CENTER, 168, 11, amb_hot)

		# 3. RIGHT_WEAPONS (360..500, 12..188): Disciplined Ochre-Amber Weapons & Systems
		_draw_screen_box(362.0, 14.0, 498.0, 186.0, bg_dark, amb_dim, amb_hi, 6.0, 16.0)
		draw_string(font, Vector2(368.0, 30.0), "WPN / LINK: %s" % owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_CENTER, 124, 10, amb_hot)
		draw_string(font, Vector2(370.0, 48.0), "HEAT %2d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 68, 9, heat_col)
		_draw_seg_hbar(370.0, 52.0, 118.0, 10.0, 8, owner_hud._heat_f, heat_col, amb_off)
		draw_string(font, Vector2(370.0, 74.0), "BOOST", HORIZONTAL_ALIGNMENT_LEFT, 54, 9, amb_hi)
		_draw_seg_hbar(370.0, 78.0, 118.0, 10.0, 8, owner_hud._boost_f, amb_hot if owner_hud._boosting else amb_hi, amb_off)
		draw_string(font, Vector2(370.0, 100.0), "SHIELD", HORIZONTAL_ALIGNMENT_LEFT, 54, 9, teal_hi)
		_draw_seg_hbar(370.0, 104.0, 118.0, 10.0, 8, owner_hud._shield_f, teal_hi, amb_off)
		_draw_ability_rows(368.0, 120.0, 122.0, 62.0, font, 9, 8, false)

		# 4. UPPER_ANNUNCIATOR (12..500, 200..260): Smoked Backlit Military Aviation Legends!
		# Dark recessed smoked glass when nominal; ONLY illuminates brightly when active/warning!
		_draw_screen_box(14.0, 202.0, 498.0, 258.0, Color(0.012, 0.010, 0.008, 1.0), amb_dim, amb_hi, 4.0)
		var caut_on: bool = (not amsg.is_empty() and bool(alert["flash"]))
		var lock_on: bool = owner_hud._lock_progress >= 0.85
		var shd_low: bool = owner_hud._shield_f < 0.30
		var ovh_on: bool = owner_hud._overheated
		var ann_tiles: Array = [
			["MSTR CAUT", Color(0.54, 0.11, 0.08, 0.96) if caut_on else Color(0.06, 0.03, 0.025, 0.96), amb_hot if caut_on else Color(0.56, 0.30, 0.24, 0.90), al_c if caut_on else amb_dim],
			["TGT LOCK", Color(0.14, 0.28, 0.30, 0.96) if lock_on else Color(0.03, 0.055, 0.062, 0.96), amb_hot if lock_on else Color(0.46, 0.64, 0.66, 0.86), teal_hi if lock_on else teal_dim],
			["SHD LOW" if shd_low else "SHD OK", Color(0.50, 0.12, 0.08, 0.96) if shd_low else Color(0.055, 0.045, 0.024, 0.96), amb_hot if shd_low else Color(0.76, 0.60, 0.34, 0.90), al_c if shd_low else amb_dim],
			["OVERHEAT" if ovh_on else "HEAT OK", Color(0.52, 0.12, 0.08, 0.96) if ovh_on else Color(0.055, 0.042, 0.022, 0.96), amb_hot if ovh_on else Color(0.76, 0.60, 0.34, 0.90), al_c if ovh_on else amb_dim],
			["BESPIN 04", Color(0.08, 0.06, 0.03, 0.96), amb_hi, amb_hi],
		]
		for ai in range(5):
			var ax: float = 22.0 + float(ai) * 94.0
			draw_rect(Rect2(ax, 212.0, 86.0, 36.0), ann_tiles[ai][1] as Color, true)
			draw_rect(Rect2(ax, 212.0, 86.0, 36.0), ann_tiles[ai][3] as Color, false, 1.4)
			draw_string(font, Vector2(ax + 2.0, 235.0), str(ann_tiles[ai][0]), HORIZONTAL_ALIGNMENT_CENTER, 82, 10, ann_tiles[ai][2] as Color)

		# 5. LEFT_SWITCH_TILES (12..248, 272..496): Smoked Backlit Ubrikkian Pushbutton Matrix
		_draw_screen_box(14.0, 274.0, 246.0, 494.0, bg_dark, amb_dim, amb_hi, 6.0, 18.0)
		draw_string(font, Vector2(22.0, 294.0), "UBRIKKIAN SYS MATRIX", HORIZONTAL_ALIGNMENT_CENTER, 216, 12, amb_hot)
		var tile_defs: Array = [
			["REPULS", teal_hi, true], ["ION-2", amb_hi, owner_hud._speed_f > 0.3], ["SHIELD", amb_hi, owner_hud._shield_f > 0.2],
			["BLSTR", al_c, not owner_hud._overheated], ["JAMMR", amb_hi, owner_hud._cds[0] <= 0.01], ["BOOST", amb_hi, owner_hud._cds[1] <= 0.01],
			["RAPID", amb_hi, owner_hud._cds[2] <= 0.01], ["LINK", amb_hot, true], ["ATMO", teal_hi, true],
			["POD-L", amb_hi, owner_hud._hull_f > 0.35], ["POD-R", amb_hi, owner_hud._hull_f > 0.35], ["COMMS", teal_hi, true],
		]
		for ti in range(12):
			var col_i: int = ti % 3
			var row_i: int = ti / 3
			var tx: float = 24.0 + float(col_i) * 72.0
			var ty: float = 308.0 + float(row_i) * 44.0
			var on_f: bool = bool(tile_defs[ti][2])
			var tcol: Color = (tile_defs[ti][1] as Color) if on_f else amb_dim
			draw_rect(Rect2(tx, ty, 64.0, 34.0), Color(tcol.r * 0.16, tcol.g * 0.16, tcol.b * 0.16, 0.96) if on_f else Color(0.025, 0.020, 0.014, 0.95), true)
			draw_rect(Rect2(tx, ty, 64.0, 34.0), tcol if on_f else amb_off, false, 1.3)
			if on_f:
				draw_rect(Rect2(tx, ty, 64.0, 3.0), tcol, true)
			draw_string(font, Vector2(tx + 2.0, ty + 22.0), str(tile_defs[ti][0]), HORIZONTAL_ALIGNMENT_CENTER, 60, 10, amb_hot if on_f else amb_dim)

		# 6. RIGHT_ATMO_GAUGE (264..500, 272..496): Bespin Altimeter & Starboard Gunner Link
		_draw_screen_box(266.0, 274.0, 498.0, 494.0, bg_teal, teal_dim, teal_hi, 6.0, 18.0)
		draw_string(font, Vector2(274.0, 294.0), "BESPIN ATMO / GUNNER", HORIZONTAL_ALIGNMENT_CENTER, 216, 12, amb_hot)
		var ag_c := Vector2(334.0, 366.0)
		_draw_ellipse_fill(ag_c, 48.0, 48.0, 28, bg_dark)
		_draw_ellipse_arc(ag_c, 46.0, 46.0, 0.0, TAU, 28, amb_hi, 2.0)
		_draw_seg_shield_ring(ag_c, 36.0, 36.0, owner_hud._speed_f, teal_hi, amb_off, 4.5)
		var needle_a: float = -PI * 0.75 + owner_hud._speed_f * PI * 1.5
		draw_line(ag_c, ag_c + Vector2(cos(needle_a), sin(needle_a)) * 34.0, amb_hot, 2.6, true)
		var cc_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "CLOUD 420M"
		draw_string(font, Vector2(280.0, 428.0), cc_alt.left(12), HORIZONTAL_ALIGNMENT_CENTER, 108, 10, teal_hi)
		draw_string(font, Vector2(400.0, 326.0), "TIBANNA", HORIZONTAL_ALIGNMENT_CENTER, 86, 10, amb_hi)
		_draw_seg_vbar(416.0, 334.0, 54.0, 86.0, 8, 0.65 + 0.25 * owner_hud._boost_f, amb_hi, amb_off, amb_hot)
		draw_rect(Rect2(280.0, 444.0, 204.0, 38.0), Color(0.018, 0.026, 0.028, 0.96), true)
		draw_rect(Rect2(280.0, 444.0, 204.0, 38.0), teal_hi, false, 1.4)
		draw_string(font, Vector2(284.0, 462.0), "STBD GUNNER: ACTIVE", HORIZONTAL_ALIGNMENT_CENTER, 196, 11, amb_hot)
		draw_string(font, Vector2(284.0, 476.0), "TRK %02d  |  %s" % [owner_hud._enemy_count, "FIRE" if owner_hud._heat_f > 0.08 else "SYNC OK"], HORIZONTAL_ALIGNMENT_CENTER, 196, 10, amb_hi)

	# =========================================================================
	# NATIVE 3: xwing_native (starfighter.glb, ewing.glb, z95.glb)
	# Adapts cleanly: OT X-Wing/E-Wing (1977 warm amber/sage CRT),
	# PT Z-95 (sleek pale-blue Republic holo), ST T-70 (crisp Resistance amber-white)!
	# =========================================================================
	func _draw_xwing_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var pr: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var wn_c: Color = th["warn"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# S00 Lower-Left Large (11..161, 342..452)
		_draw_screen_box(13.0, 344.0, 159.0, 450.0, bg_p, dm, pr, 8.0, 22.0)
		draw_string(font, Vector2(18.0, 360.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 70, 11, shd_col)
		draw_string(font, Vector2(88.0, 360.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 66, 11, hull_col)
		var xw_c := Vector2(86.0, 398.0)
		_draw_seg_shield_ring(xw_c, 33.0, 31.0, owner_hud._shield_f, shd_col, gr, 4.0)
		_draw_wireframe_silhouette(xw_c, 0.50, 0.48, hull_col, pr, owner_hud._silhouette_type)
		_draw_seg_hbar(20.0, 431.0, 132.0, 5.5, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(20.0, 440.0, 132.0, 5.5, 10, owner_hud._hull_f, hull_col, gr)

		# S01 Lower-Center Large (183..321, 348..452)
		_draw_screen_box(185.0, 350.0, 319.0, 450.0, bg_p, dm, pr, 8.0)
		_draw_ability_rows(190.0, 355.0, 124.0, 90.0, font, 11, 10, false)

		# S04 Lower-Right Tall (346..415, 342..452)
		_draw_screen_box(348.0, 344.0, 413.0, 450.0, bg_p, dm, pr, 6.0)
		draw_string(font, Vector2(348.0, 360.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 65, 11, pr)
		draw_string(font, Vector2(348.0, 379.0), "%d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 65, 15, spd_col)
		_draw_seg_vbar(364.0, 384.0, 33.0, 46.0, 7, owner_hud._speed_f, spd_col, gr, hi)
		draw_string(font, Vector2(348.0, 444.0), "BST" if owner_hud._boosting else ("MAX" if owner_hud._speed_f > 0.90 else "THR"), HORIZONTAL_ALIGNMENT_CENTER, 65, 9, hi if owner_hud._boosting else sec)

		# S02 Upper-Center (131..245, 206..294): Tactical Radar Scope
		_draw_screen_box(133.0, 208.0, 243.0, 292.0, bg_p, dm, pr, 7.0)
		_draw_radar_scope(Vector2(188.0, 250.0), 39.0, 37.0, pr, sec)
		var x_al: Dictionary = _active_alert(t)
		if not str(x_al["msg"]).is_empty() and bool(x_al["flash"]):
			draw_rect(Rect2(138.0, 272.0, 100.0, 16.0), Color(al_c.r * 0.22, al_c.g * 0.06, al_c.b * 0.06, 0.92), true)
			draw_string(font, Vector2(138.0, 284.0), str(x_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 100, 10, x_al["col"] as Color)

		# S05 Upper-Left (23..109, 207..291)
		_draw_screen_box(25.0, 209.0, 107.0, 289.0, bg_p, dm, pr, 7.0)
		var s5c := Vector2(66.0, 249.0)
		_draw_seg_shield_ring(s5c, 33.0, 33.0, owner_hud._shield_f, shd_col, gr, 4.0)
		_draw_seg_shield_ring(s5c, 24.0, 24.0, owner_hud._hull_f, hull_col, gr, 3.5)
		draw_string(font, Vector2(36.0, 254.0), "%d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 60, 12, hi)

		# S03 Upper-Right (406..501, 197..294)
		_draw_analog_dial_val(Vector2(453.0, 245.0), 42.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font, dm)

		# S08, S10, S09 Three Vertical Upper-Right Bar Columns: SPD, BST, WPN
		var x_cols: Array[float] = [265.0, 308.0, 355.0]
		var x_vals: Array[float] = [owner_hud._speed_f, 1.0 if owner_hud._boosting else owner_hud._boost_f, owner_hud._heat_f]
		var x_cols_c: Array[Color] = [spd_col, hi if owner_hud._boosting else sec, heat_col]
		var x_hi: Array[Color] = [hi, hi, al_c]
		var x_tags: Array[String] = ["S", "B", "W"]
		for ci in range(3):
			var cx: float = x_cols[ci]
			_draw_screen_box(cx + 1.0, 209.0, cx + 26.0, 292.0, bg_p, dm, pr, 4.0)
			draw_string(font, Vector2(cx + 1.0, 221.0), x_tags[ci], HORIZONTAL_ALIGNMENT_CENTER, 25, 9, hi)
			_draw_seg_vbar(cx + 5.0, 225.0, 17.0, 62.0, 9, x_vals[ci], x_cols_c[ci], gr, x_hi[ci])

		# S06 Mid Screen (437..497, 356..442)
		_draw_screen_box(439.0, 358.0, 495.0, 440.0, bg_p, dm, pr, 5.0)
		draw_string(font, Vector2(439.0, 373.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_CENTER, 56, 10, hi)
		_draw_lock_reticle(Vector2(467.0, 398.0), 17.0, pr, font)
		var x_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORB"
		draw_string(font, Vector2(439.0, 434.0), x_alt.left(6), HORIZONTAL_ALIGNMENT_CENTER, 56, 9, sec)

		# Outer Coaming Indicator Pads
		_draw_screen_box(378.0, 97.0, 470.0, 135.0, bg_p, dm, pr, 5.0)
		draw_string(font, Vector2(382.0, 114.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 84, 10, heat_col)
		_draw_seg_hbar(384.0, 120.0, 80.0, 9.0, 6, owner_hud._heat_f, heat_col, gr)

		_draw_screen_box(43.0, 89.0, 80.0, 140.0, bg_p, dm, pr, 4.0)
		_draw_seg_vbar(49.0, 95.0, 25.0, 39.0, 5, owner_hud._shield_f, shd_col, gr)

		_draw_screen_box(109.0, 82.0, 152.0, 101.0, bg_p, dm, hull_col, 3.0)
		draw_rect(Rect2(113.0, 86.0, 35.0 * owner_hud._hull_f, 11.0), hull_col, true)
		_draw_screen_box(109.0, 129.0, 152.0, 148.0, bg_p, dm, shd_col, 3.0)
		draw_rect(Rect2(113.0, 133.0, 35.0 * owner_hud._shield_f, 11.0), shd_col, true)
		draw_rect(Rect2(378.0, 55.0, 61.0, 11.0), al_c if owner_hud._lock_progress >= 1.0 else (wn_c if owner_hud._lock_progress > 0.02 else dm), true)
		draw_rect(Rect2(109.0, 36.0, 43.0, 11.0), hi if owner_hud._boosting else dm, true)

	# =========================================================================
	# NATIVE 4: tie_native (tie_interceptor, tie_bomber, tie_phantom)
	# Adapts cleanly: OT Empire (obsidian + imperial crimson/steel octagonal),
	# ST First Order (jet black + glacial white/crimson), PT CIS (rust-amber
	# hexagonal droid optics), Old Republic Sith (blood crimson)!
	# =========================================================================
	func _draw_tie_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var pr: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = hi if owner_hud._boosting else sec
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# S00 Lower-Left (10..184, 329..489)
		_draw_screen_box(12.0, 331.0, 182.0, 487.0, bg_p, dm, pr, 10.0, 22.0)
		draw_string(font, Vector2(20.0, 351.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 78, 12, shd_col)
		draw_string(font, Vector2(96.0, 351.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 78, 12, hull_col)
		var tc := Vector2(97.0, 405.0)
		_draw_seg_shield_ring(tc, 45.0, 45.0, owner_hud._shield_f, shd_col, gr, 4.2)
		_draw_wireframe_silhouette(tc, 0.72, 0.72, hull_col, pr, owner_hud._silhouette_type)
		_draw_seg_hbar(22.0, 458.0, 150.0, 8.0, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(22.0, 471.0, 150.0, 8.0, 10, owner_hud._hull_f, hull_col, gr)

		# S01 Lower-Right (201..375, 329..489)
		_draw_screen_box(203.0, 331.0, 373.0, 487.0, bg_p, dm, pr, 10.0)
		draw_string(font, Vector2(211.0, 350.0), "SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 154, 12, pr)
		draw_line(Vector2(211.0, 356.0), Vector2(365.0, 356.0), dm, 1.0)
		_draw_ability_rows(211.0, 362.0, 154.0, 118.0, font, 12, 11, true)

		# S02 Center Main (337..501, 44..208): Octagonal Imperial / Hexagonal CIS Scope
		_draw_screen_box(339.0, 46.0, 499.0, 206.0, bg_p, dm, pr, 9.0)
		_draw_radar_scope(Vector2(419.0, 126.0), 70.0, 70.0, pr, sec)

		# S03 Upper-Center Wide Bar (141..375, 218..303)
		_draw_screen_box(143.0, 220.0, 373.0, 301.0, bg_p, dm, pr, 8.0)
		var tie_al: Dictionary = _active_alert(t)
		draw_string(font, Vector2(153.0, 245.0), "SPD %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 120, 17, spd_col)
		if not str(tie_al["msg"]).is_empty() and bool(tie_al["flash"]):
			draw_rect(Rect2(268.0, 226.0, 96.0, 22.0), Color(al_c.r * 0.24, al_c.g * 0.05, al_c.b * 0.05, 0.94), true)
			draw_rect(Rect2(268.0, 226.0, 96.0, 22.0), tie_al["col"] as Color, false, 1.5)
			draw_string(font, Vector2(268.0, 242.0), str(tie_al["msg"]), HORIZONTAL_ALIGNMENT_CENTER, 96, 11, hi)
		else:
			draw_rect(Rect2(276.0, 226.0, 88.0, 22.0), Color(pr.r * 0.14, pr.g * 0.10, pr.b * 0.10, 0.90), true)
			draw_rect(Rect2(276.0, 226.0, 88.0, 22.0), pr, false, 1.3)
			draw_string(font, Vector2(276.0, 242.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 88, 12, hi)
		_draw_seg_hbar(153.0, 256.0, 210.0, 20.0, 12, owner_hud._speed_f, spd_col, gr)
		draw_string(font, Vector2(153.0, 294.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 90, 10, pr)
		var tie_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(246.0, 294.0), "ALT " + tie_alt.left(10), HORIZONTAL_ALIGNMENT_RIGHT, 116, 10, sec)

		# S05 Upper-Left (131..225, 14..99)
		_draw_screen_box(133.0, 16.0, 223.0, 97.0, bg_p, dm, pr, 6.0)
		draw_string(font, Vector2(138.0, 35.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 80, 12, shd_col)
		_draw_seg_hbar(141.0, 42.0, 74.0, 9.0, 6, owner_hud._shield_f, shd_col, gr)
		draw_string(font, Vector2(138.0, 71.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 80, 12, hull_col)
		_draw_seg_hbar(141.0, 78.0, 74.0, 9.0, 6, owner_hud._hull_f, hull_col, gr)

		# S04 Upper-Right (235..328, 14..99)
		_draw_screen_box(237.0, 16.0, 326.0, 97.0, bg_p, dm, pr, 6.0)
		draw_string(font, Vector2(242.0, 36.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 79, 11, heat_col)
		draw_string(font, Vector2(242.0, 60.0), "OVHT!" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 79, 16, heat_col)
		_draw_seg_hbar(245.0, 72.0, 73.0, 12.0, 6, owner_hud._heat_f, heat_col, gr)

		# S07 Left Column (13..40, 62..255)
		_draw_screen_box(14.0, 64.0, 39.0, 253.0, bg_p, dm, pr, 4.0)
		_draw_seg_vbar(18.0, 72.0, 17.0, 82.0, 8, owner_hud._shield_f, shd_col, gr)
		_draw_seg_vbar(18.0, 163.0, 17.0, 82.0, 8, owner_hud._hull_f, hull_col, gr)

		# S06 Right Column (62..89, 62..255)
		_draw_screen_box(63.0, 64.0, 88.0, 253.0, bg_p, dm, pr, 4.0)
		_draw_seg_vbar(67.0, 72.0, 17.0, 82.0, 8, owner_hud._speed_f, spd_col, gr, hi)
		_draw_seg_vbar(67.0, 163.0, 17.0, 82.0, 8, owner_hud._heat_f, heat_col, gr, al_c)

	# =========================================================================
	# NATIVE 5: ywing_native (ywing.glb) - 11-cluster atlas
	# Adapts cleanly: OT BTL-A4 Y-Wing (1977 Rebel amber/sage CRT) vs
	# PT BTL-B Republic Y-Wing (sleek glacial-blue Republic holo)!
	# =========================================================================
	func _draw_ywing_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var pr: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# S00 Huge Main Left Screen (6..235, 17..195)
		_draw_screen_box(8.0, 19.0, 233.0, 193.0, bg_p, dm, pr, 11.0, 24.0)
		draw_string(font, Vector2(16.0, 38.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_LEFT, 160, 11, hi)
		draw_string(font, Vector2(16.0, 56.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 96, 13, shd_col)
		draw_string(font, Vector2(126.0, 56.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 96, 13, hull_col)
		var yc := Vector2(120.0, 108.0)
		_draw_seg_shield_ring(yc, 52.0, 48.0, owner_hud._shield_f, shd_col, gr, 4.8)
		_draw_wireframe_silhouette(yc, 0.78, 0.74, hull_col, pr, owner_hud._silhouette_type)
		_draw_seg_hbar(18.0, 164.0, 204.0, 8.0, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(18.0, 177.0, 204.0, 8.0, 10, owner_hud._hull_f, hull_col, gr)

		# S04 Upper-Center-Right (262..378, 17..112)
		_draw_screen_box(264.0, 19.0, 376.0, 110.0, bg_p, dm, pr, 7.0)
		_draw_radar_scope(Vector2(320.0, 64.0), 40.0, 39.0, pr, sec)

		# S06 Lower-Center-Right (262..378, 138..196)
		_draw_screen_box(264.0, 140.0, 376.0, 194.0, bg_p, dm, pr, 6.0)
		_draw_ability_tiles(268.0, 145.0, 104.0, 44.0, font, 10, 3.0)

		# S02 Upper-Far-Right (396..505, 14..123)
		_draw_analog_dial_val(Vector2(450.0, 68.0), 49.0, owner_hud._speed_f, spd_col, "BOOST" if owner_hud._boosting else "SPD", "%d%%" % spd_pct, font, dm)

		# S08 Lower-Far-Right (405..500, 157..195)
		_draw_screen_box(407.0, 159.0, 498.0, 193.0, bg_p, dm, heat_col, 5.0)
		draw_string(font, Vector2(411.0, 173.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_LEFT, 42, 9, hi)
		draw_string(font, Vector2(450.0, 173.0), "OVH" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 44, 10, heat_col)
		_draw_seg_hbar(412.0, 178.0, 81.0, 9.0, 7, owner_hud._heat_f, heat_col, gr)

		# S01 Far-Left Angled Side Screen (24..210, 242..363)
		_draw_screen_box(26.0, 244.0, 208.0, 361.0, bg_p, dm, pr, 9.0)
		draw_string(font, Vector2(34.0, 260.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 166, 10, pr)
		_draw_ability_rows(34.0, 264.0, 166.0, 91.0, font, 12, 11, true)

		# S05 Far-Left Upper (32..128, 395..492)
		_draw_screen_box(34.0, 397.0, 126.0, 490.0, bg_p, dm, pr, 7.0)
		var y_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(38.0, 420.0), "ALT", HORIZONTAL_ALIGNMENT_CENTER, 84, 10, pr)
		draw_string(font, Vector2(38.0, 440.0), y_alt.left(8), HORIZONTAL_ALIGNMENT_CENTER, 84, 13, hi)
		draw_line(Vector2(42.0, 450.0), Vector2(118.0, 450.0), dm, 1.0)
		draw_string(font, Vector2(38.0, 469.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 84, 12, al_c if owner_hud._enemy_count > 0 else sec)

		# S03 Far-Right Side Screen (363..484, 256..353)
		_draw_screen_box(365.0, 258.0, 482.0, 351.0, bg_p, dm, pr, 7.0)
		draw_string(font, Vector2(372.0, 275.0), "SPD %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 102, 10, spd_col)
		_draw_seg_hbar(372.0, 280.0, 102.0, 8.0, 7, owner_hud._speed_f, spd_col, gr)
		draw_string(font, Vector2(372.0, 304.0), "BST", HORIZONTAL_ALIGNMENT_LEFT, 50, 10, sec)
		_draw_seg_hbar(372.0, 309.0, 102.0, 8.0, 7, 1.0 if owner_hud._boosting else owner_hud._boost_f, hi if owner_hud._boosting else sec, gr)
		draw_string(font, Vector2(372.0, 333.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 102, 10, heat_col)
		_draw_seg_hbar(372.0, 338.0, 102.0, 8.0, 7, owner_hud._heat_f, heat_col, gr)

		# S07 (258..324, 256..353)
		_draw_screen_box(260.0, 258.0, 322.0, 351.0, bg_p, dm, pr, 6.0)
		_draw_seg_vbar(269.0, 266.0, 18.0, 77.0, 8, owner_hud._shield_f, shd_col, gr)
		_draw_seg_vbar(295.0, 266.0, 18.0, 77.0, 8, owner_hud._speed_f, spd_col, gr, hi)
		draw_rect(Rect2(260.0, 386.0, 62.0, 9.0), hull_col, true)
		draw_rect(Rect2(260.0, 431.0, 62.0, 9.0), heat_col, true)

	# =========================================================================
	# NATIVE 6: bwing_native (bwing.glb) - Star Wars: Squadrons / ROTJ A/SF-01 B-Wing
	# Exact 7-screen 512x512 atlas matching tools/build_bwing_cockpit_v0255.py
	# =========================================================================
	func _draw_bwing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_dark := Color(0.018, 0.026, 0.014)
		var olive_bg := Color(0.11, 0.14, 0.055)
		var olive_box := Color(0.068, 0.088, 0.032)
		var olive_hi := Color(0.62, 0.78, 0.28)
		var lime := Color(0.32, 0.94, 0.34)
		var lime_hi := Color(0.76, 1.0, 0.64)
		var lime_dim := Color(0.10, 0.34, 0.12)
		var cyn := Color(0.28, 0.86, 0.98)
		var yel := Color(0.96, 0.86, 0.32)
		var amb := Color(0.96, 0.56, 0.16)
		var red := Color(0.96, 0.24, 0.16)
		var cream := Color(0.92, 0.90, 0.76)
		var gr := Color(0.08, 0.12, 0.06)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_val: int = clampi(roundi(owner_hud._speed_f * 99.0), 0, 99)
		if owner_hud._boosting:
			spd_val = 99
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var al: Dictionary = _active_alert(t)
		var amsg: String = str(al["msg"])
		var hull_col: Color = lime_hi if owner_hud._hull_f > 0.55 else (amb if owner_hud._hull_f > 0.35 else red)
		var shd_col: Color = lime if owner_hud._shield_f > 0.25 else red
		var heat_col: Color = red if owner_hud._overheated else (amb if owner_hud._heat_f > 0.70 else olive_hi)

		_draw_bg_grid(512.0, 512.0, bg_dark, Color(0.022, 0.032, 0.018))

		# 1. BW_CENTER_CRT (8..344, 8..212): Iconic Squadrons olive-green starburst targeting CRT!
		_draw_screen_box(8.0, 8.0, 344.0, 212.0, olive_bg, lime_dim, olive_hi, 8.0)
		# Subtle horizontal CRT scanlines across olive screen
		var sly: float = 14.0
		while sly < 208.0:
			draw_line(Vector2(12.0, sly), Vector2(340.0, sly), Color(0.03, 0.04, 0.01, 0.26), 1.0)
			sly += 4.0
		# Left half: iconic 8-ray bright Rebel starburst targeting reticle
		var sb_c := Vector2(96.0, 110.0)
		var sb_col: Color = red if owner_hud._lock_progress >= 1.0 else (amb if owner_hud._lock_progress > 0.08 else cream)
		var sb_rot: float = t * (1.2 if owner_hud._lock_progress > 0.05 else 0.14)
		for ri in range(8):
			var ra: float = float(ri) * (TAU / 8.0) + sb_rot
			var r_in: float = 10.0 if (ri % 2 == 0) else 15.0
			var r_out: float = 54.0 if (ri % 2 == 0) else 42.0
			var p0: Vector2 = sb_c + Vector2(cos(ra) * r_in, sin(ra) * r_in)
			var p1: Vector2 = sb_c + Vector2(cos(ra) * r_out, sin(ra) * r_out)
			draw_line(p0, p1, sb_col, 2.6 if (ri % 2 == 0) else 1.8, true)
			# Cross ticks along main rays
			var perp := Vector2(-sin(ra), cos(ra))
			for tk in [22.0, 34.0, 44.0]:
				if tk < r_out - 2.0:
					var mp: Vector2 = sb_c + Vector2(cos(ra) * tk, sin(ra) * tk)
					draw_line(mp - perp * 4.0, mp + perp * 4.0, sb_col, 1.4, true)
		_draw_ellipse_arc(sb_c, 8.0, 8.0, 0.0, TAU, 16, sb_col, 1.8)
		if owner_hud._lock_progress > 0.05:
			_draw_ellipse_arc(sb_c, 60.0, 60.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 28, sb_col, 3.0)
		draw_string(font, Vector2(22.0, 198.0), "LOCK %d%%" % roundi(owner_hud._lock_progress * 100.0) if owner_hud._lock_progress > 0.05 else ("TGT %02d" % owner_hud._enemy_count), HORIZONTAL_ALIGNMENT_CENTER, 148, 13, sb_col)

		# Right half: twin olive recessed telemetry sub-windows (weapon energy + fire-link/altitude)
		draw_rect(Rect2(184.0, 22.0, 146.0, 82.0), olive_box, true)
		draw_rect(Rect2(184.0, 22.0, 146.0, 82.0), lime_dim, false, 1.6)
		draw_string(font, Vector2(192.0, 42.0), "WPN / ION", HORIZONTAL_ALIGNMENT_LEFT, 86, 12, olive_hi)
		draw_string(font, Vector2(268.0, 42.0), "OVH" if owner_hud._overheated else "%3d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 54, 12, heat_col)
		_draw_seg_hbar(192.0, 52.0, 130.0, 22.0, 10, owner_hud._heat_f, heat_col, Color(0.04, 0.06, 0.02))
		draw_string(font, Vector2(192.0, 94.0), "LINK: " + owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_LEFT, 130, 12, cream)

		draw_rect(Rect2(184.0, 114.0, 146.0, 84.0), olive_box, true)
		draw_rect(Rect2(184.0, 114.0, 146.0, 84.0), lime_dim, false, 1.6)
		if not amsg.is_empty() and bool(al["flash"]):
			draw_rect(Rect2(188.0, 120.0, 138.0, 32.0), Color(0.42, 0.08, 0.05, 0.92), true)
			draw_string(font, Vector2(188.0, 142.0), amsg.left(11), HORIZONTAL_ALIGNMENT_CENTER, 138, 14, cream)
		else:
			var bw_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
			draw_string(font, Vector2(192.0, 138.0), "GYRO STAB OK", HORIZONTAL_ALIGNMENT_LEFT, 132, 11, olive_hi)
			draw_string(font, Vector2(192.0, 158.0), "ALT " + bw_alt.left(10), HORIZONTAL_ALIGNMENT_LEFT, 132, 12, cream)
		draw_string(font, Vector2(192.0, 186.0), "SHD %3d%%  HUL %3d%%" % [shd_pct, hul_pct], HORIZONTAL_ALIGNMENT_LEFT, 136, 11, hull_col)

		# 2. BW_RADAR_ROUND (8..176, 224..392): Upper-left circular green radar drum
		var rad_c := Vector2(92.0, 308.0)
		_draw_ellipse_fill(rad_c, 81.0, 81.0, 36, Color(0.024, 0.11, 0.028))
		_draw_radar_scope(rad_c, 77.0, 77.0, lime, lime_hi)
		_draw_ellipse_arc(rad_c, 79.0, 79.0, 0.0, TAU, 36, lime, 2.4)

		# 3. BW_SPEED_COL (188..294, 224..392): Lower-left vertical speed ("99") & power column
		_draw_screen_box(188.0, 224.0, 294.0, 392.0, Color(0.032, 0.052, 0.074), Color(0.16, 0.28, 0.36), cyn, 5.0)
		# Top numeric speed counter ("99")
		draw_rect(Rect2(194.0, 230.0, 94.0, 34.0), Color(0.015, 0.028, 0.046), true)
		draw_string(font, Vector2(194.0, 257.0), "%02d" % spd_val, HORIZONTAL_ALIGNMENT_CENTER, 94, 26, lime_hi if owner_hud._boosting else cyn)
		# Left vertical column: 8 warm yellow-white throttle bars
		_draw_seg_vbar(196.0, 272.0, 24.0, 108.0, 8, owner_hud._speed_f, yel, Color(0.07, 0.08, 0.06), cream)
		# Center vertical column: 8 vivid cyan boost/capacitor bars
		_draw_seg_vbar(226.0, 272.0, 28.0, 108.0, 8, 1.0 if owner_hud._boosting else owner_hud._boost_f, cream if owner_hud._boosting else cyn, Color(0.04, 0.09, 0.12), lime_hi)
		# Right dual micro-columns: weapon heat & shield pips
		_draw_seg_vbar(260.0, 272.0, 12.0, 108.0, 8, owner_hud._shield_f, lime, Color(0.04, 0.08, 0.05), lime_hi)
		_draw_seg_vbar(276.0, 272.0, 12.0, 108.0, 8, owner_hud._heat_f, heat_col, Color(0.08, 0.04, 0.04), red)

		# 4. BW_TOP_RIGHT (354..504, 8..112): Upper-right 3x2 circular dials & counters inside sculpted 3D chrome rings!
		draw_rect(Rect2(354.0, 8.0, 150.0, 104.0), Color(0.08, 0.09, 0.10), true)
		# Top 3 ivory circular armament symbol dials at exact 3D bezel centers (380, 428, 476), y=36
		var dial_xs: Array[float] = [380.0, 428.0, 476.0]
		for di in range(3):
			var dc := Vector2(dial_xs[di], 36.0)
			_draw_ellipse_fill(dc, 18.0, 18.0, 22, cream)
			_draw_ellipse_arc(dc, 18.0, 18.0, 0.0, TAU, 22, Color(0.24, 0.22, 0.14), 2.0)
			_draw_ellipse_arc(dc, 12.0, 12.0, 0.0, TAU, 18, Color(0.14, 0.13, 0.09), 1.4)
			var dark_ink := Color(0.10, 0.09, 0.06)
			if di == 0:
				var tri := PackedVector2Array([dc + Vector2(0.0, -8.0), dc + Vector2(7.0, 5.0), dc + Vector2(-7.0, 5.0)])
				draw_colored_polygon(tri, dark_ink)
			elif di == 1:
				_draw_ellipse_fill(dc + Vector2(0.0, -5.5), 2.8, 2.8, 10, dark_ink)
				_draw_ellipse_fill(dc + Vector2(-5.5, 4.0), 2.8, 2.8, 10, dark_ink)
				_draw_ellipse_fill(dc + Vector2(5.5, 4.0), 2.8, 2.8, 10, dark_ink)
			else:
				draw_rect(Rect2(dc.x - 5.5, dc.y - 5.5, 11.0, 11.0), dark_ink, false, 2.4)
				_draw_ellipse_fill(dc, 2.4, 2.4, 10, dark_ink)
		# Bottom-left circular gyro compass dial at exact bezel center (380, 84)
		var gc := Vector2(380.0, 84.0)
		_draw_ellipse_fill(gc, 17.0, 17.0, 22, Color(0.84, 0.78, 0.56))
		_draw_ellipse_arc(gc, 17.0, 17.0, 0.0, TAU, 22, Color(0.24, 0.22, 0.14), 2.0)
		for sp_i in range(6):
			var sa: float = float(sp_i) * (TAU / 6.0) + t * 0.22
			draw_line(gc, gc + Vector2(cos(sa) * 13.0, sin(sa) * 13.0), Color(0.14, 0.13, 0.09), 1.8, true)
		# Bottom-mid & bottom-right dark circular numeric counters at exact bezel centers (428, 84) & (476, 84)
		var c1 := Vector2(428.0, 84.0)
		_draw_ellipse_fill(c1, 17.0, 17.0, 22, Color(0.04, 0.06, 0.05))
		_draw_ellipse_arc(c1, 16.0, 16.0, 0.0, TAU, 22, olive_hi, 1.8)
		draw_string(font, Vector2(c1.x - 14.0, c1.y + 7.0), "%d" % clampi(owner_hud._enemy_count, 0, 9), HORIZONTAL_ALIGNMENT_CENTER, 28, 19, cream)
		var c2 := Vector2(476.0, 84.0)
		_draw_ellipse_fill(c2, 17.0, 17.0, 22, Color(0.04, 0.06, 0.05))
		_draw_ellipse_arc(c2, 16.0, 16.0, 0.0, TAU, 22, olive_hi, 1.8)
		var rdy_cnt: int = 0
		for cdv in owner_hud._cds:
			if cdv <= 0.05:
				rdy_cnt += 1
		draw_string(font, Vector2(c2.x - 14.0, c2.y + 7.0), "%d" % rdy_cnt, HORIZONTAL_ALIGNMENT_CENTER, 28, 19, lime_hi)

		# 5. BW_SHIP_HOLO (308..476, 234..402): Lower-right square lime B-Wing shield schematic
		_draw_screen_box(308.0, 234.0, 476.0, 402.0, Color(0.014, 0.052, 0.016), lime_dim, lime, 6.0)
		var sh_c := Vector2(392.0, 318.0)
		_draw_ellipse_fill(sh_c, 64.0, 64.0, 32, Color(0.02, 0.08, 0.022))
		_draw_seg_shield_ring(sh_c, 58.0, 58.0, owner_hud._shield_f, shd_col, Color(0.04, 0.12, 0.04), 7.5)
		_draw_ellipse_arc(sh_c, 48.0, 48.0, 0.0, TAU, 28, Color(lime.r, lime.g, lime.b, 0.35), 1.4)
		# Horizontal iconic B-Wing silhouette (gyropod left, slender wing spine right, tail stabilizer)
		var bw_body := PackedVector2Array([
			sh_c + Vector2(-38.0, -7.0),
			sh_c + Vector2(-24.0, -11.0),
			sh_c + Vector2(-12.0, -6.0),
			sh_c + Vector2(34.0, -3.5),
			sh_c + Vector2(40.0, 0.0),
			sh_c + Vector2(34.0, 3.5),
			sh_c + Vector2(-12.0, 6.0),
			sh_c + Vector2(-24.0, 11.0),
			sh_c + Vector2(-38.0, 7.0),
		])
		draw_colored_polygon(bw_body, hull_col)
		# Small cross S-foil stabilizer tabs near mid-aft
		draw_rect(Rect2(sh_c.x + 12.0, sh_c.y - 16.0, 6.0, 32.0), hull_col, true)
		# Cockpit visor cutout inside pod
		draw_rect(Rect2(sh_c.x - 32.0, sh_c.y - 3.5, 9.0, 7.0), Color(0.02, 0.08, 0.02), true)
		# Iconic top-right & bottom-right glowing lime corner lamps
		_draw_ellipse_fill(Vector2(456.0, 256.0), 11.0, 11.0, 16, lime_hi if owner_hud._shield_f > 0.3 else amb)
		_draw_ellipse_fill(Vector2(456.0, 380.0), 11.0, 11.0, 16, lime if owner_hud._hull_f > 0.35 else red)

		# 6. BW_AUX_ROUND (378..480, 122..224): Far-right circular olive crosshair dial
		var ax_c := Vector2(429.0, 173.0)
		_draw_ellipse_fill(ax_c, 48.0, 48.0, 28, Color(0.055, 0.11, 0.040))
		_draw_ellipse_arc(ax_c, 46.0, 46.0, 0.0, TAU, 28, olive_hi, 2.2)
		_draw_ellipse_arc(ax_c, 34.0, 34.0, 0.0, TAU, 24, lime_dim, 1.2)
		var ch_off := Vector2(sin(t * 0.9) * 4.0, cos(t * 0.7) * 3.0)
		draw_line(ax_c + ch_off + Vector2(-22.0, 0.0), ax_c + ch_off + Vector2(22.0, 0.0), cream, 2.4, true)
		draw_line(ax_c + ch_off + Vector2(0.0, -22.0), ax_c + ch_off + Vector2(0.0, 22.0), cream, 2.4, true)
		if owner_hud._lock_progress > 0.05:
			_draw_ellipse_arc(ax_c, 26.0, 26.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 20, red if owner_hud._lock_progress >= 1.0 else amb, 2.6)

		# 7. BW_SIDE_CONSOLES (8..504, 412..504): Port & starboard side-console tactical strips
		_draw_screen_box(8.0, 412.0, 504.0, 504.0, olive_box, lime_dim, olive_hi, 5.0)
		_draw_ability_tiles(16.0, 420.0, 232.0, 76.0, font, 14, 5.0)
		draw_line(Vector2(256.0, 420.0), Vector2(256.0, 496.0), lime_dim, 1.4)
		draw_string(font, Vector2(268.0, 438.0), "A/SF-01 B-WING GYRO-POD", HORIZONTAL_ALIGNMENT_LEFT, 226, 12, cream)
		_draw_seg_hbar(268.0, 448.0, 222.0, 14.0, 12, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(268.0, 466.0, 222.0, 14.0, 12, owner_hud._hull_f, hull_col, gr)
		draw_string(font, Vector2(268.0, 494.0), "SPD %02d  SHD %3d%%  HUL %3d%%" % [spd_val, shd_pct, hul_pct], HORIZONTAL_ALIGNMENT_LEFT, 226, 11, olive_hi)

	# =========================================================================
	# NATIVE 7: laat_native (laat.glb) - Episode II Republic LAAT/i Gunship
	# Cohesive military Republic tactical ochre-amber & clone sage (NO bright
	# cyan/neon-green/yellow confetti on sill keypad or vitals screen!).
	# =========================================================================
	func _draw_laat_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var rep_amb: Color = th["primary"] as Color
		var rep_grn: Color = th["secondary"] as Color
		var rep_red: Color = th["alert"] as Color
		var rep_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. S_ABILITIES (8..248, 8..244)
		_draw_screen_box(10.0, 10.0, 246.0, 242.0, bg_p, rep_dim, rep_amb, 10.0, 26.0)
		draw_string(font, Vector2(18.0, 28.0), "REPUBLIC SYSTEMS", HORIZONTAL_ALIGNMENT_LEFT, 150, 11, hi)
		draw_string(font, Vector2(170.0, 28.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_RIGHT, 68, 11, rep_grn)
		_draw_ability_rows(18.0, 36.0, 220.0, 146.0, font, 12, 11, true)
		draw_line(Vector2(18.0, 188.0), Vector2(238.0, 188.0), rep_dim, 1.1)
		draw_string(font, Vector2(18.0, 205.0), "LASER HEAT", HORIZONTAL_ALIGNMENT_LEFT, 110, 10, rep_amb)
		draw_string(font, Vector2(140.0, 205.0), "OVERHEAT!" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 98, 11, heat_col)
		_draw_seg_hbar(18.0, 212.0, 220.0, 18.0, 12, owner_hud._heat_f, heat_col, gr)

		# 2. S_VITALS (260..504, 8..244)
		_draw_screen_box(262.0, 10.0, 502.0, 242.0, bg_p, rep_dim, rep_amb, 10.0, 26.0)
		draw_string(font, Vector2(270.0, 28.0), "LAAT/i GUNSHIP", HORIZONTAL_ALIGNMENT_LEFT, 140, 11, hi)
		draw_string(font, Vector2(416.0, 28.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 78, 11, shd_col)
		var lc := Vector2(382.0, 112.0)
		_draw_seg_shield_ring(lc, 62.0, 58.0, owner_hud._shield_f, shd_col, gr, 5.0)
		_draw_wireframe_silhouette(lc, 0.96, 0.94, hull_col, rep_amb, "laat")
		draw_string(font, Vector2(270.0, 188.0), "SHIELD", HORIZONTAL_ALIGNMENT_LEFT, 72, 10, shd_col)
		_draw_seg_hbar(326.0, 177.0, 168.0, 13.0, 10, owner_hud._shield_f, shd_col, gr)
		draw_string(font, Vector2(270.0, 210.0), "HULL", HORIZONTAL_ALIGNMENT_LEFT, 72, 10, hull_col)
		_draw_seg_hbar(326.0, 199.0, 168.0, 13.0, 10, owner_hud._hull_f, hull_col, gr)
		draw_string(font, Vector2(270.0, 232.0), "HUL %3d%%  |  SPD %3d%%" % [hul_pct, spd_pct], HORIZONTAL_ALIGNMENT_CENTER, 224, 11, hi)

		# 3. S_RADAR (8..200, 260..448)
		_draw_screen_box(10.0, 262.0, 198.0, 446.0, th["bg_scope"] as Color, Color(rep_grn.r * 0.45, rep_grn.g * 0.45, rep_grn.b * 0.45, 0.88), rep_grn, 8.0)
		_draw_radar_scope(Vector2(104.0, 344.0), 68.0, 66.0, rep_grn, rep_amb)
		draw_string(font, Vector2(18.0, 434.0), "TGT: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 82, 12, rep_red if owner_hud._enemy_count > 0 else rep_grn)
		var alt_s: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "SURFACE"
		draw_string(font, Vector2(96.0, 434.0), alt_s.left(10), HORIZONTAL_ALIGNMENT_RIGHT, 94, 11, rep_amb)

		# 4. Forward Sloped Coaming 3 Restrained Republic Dials
		var dial_b := Color(0.56, 0.22, 0.16, 0.92)
		_draw_analog_dial_val(Vector2(259.0, 305.0), 42.0, owner_hud._speed_f, hi if owner_hud._boosting else rep_amb, "THR", "%d%%" % spd_pct, font, dial_b)
		_draw_analog_dial_val(Vector2(359.0, 305.0), 42.0, owner_hud._heat_f, rep_red if owner_hud._heat_f > 0.55 else rep_amb, "WPN", "%d%%" % heat_pct, font, dial_b)
		_draw_analog_dial_val(Vector2(459.0, 305.0), 42.0, owner_hud._shield_f, rep_amb if owner_hud._shield_f > 0.25 else rep_red, "SHD", "%d%%" % shd_pct, font, dial_b)

		# 5. S_POD_MFD (214..382, 364..500): Cantilevered Tactical Sage/Ochre Status Pod
		_draw_screen_box(216.0, 366.0, 380.0, 498.0, th["bg_scope"] as Color, Color(rep_grn.r * 0.45, rep_grn.g * 0.45, rep_grn.b * 0.45, 0.90), rep_grn, 7.0)
		draw_string(font, Vector2(224.0, 386.0), "THR %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 90, 12, rep_amb)
		draw_string(font, Vector2(310.0, 386.0), "BST" if owner_hud._boosting else "NOM", HORIZONTAL_ALIGNMENT_RIGHT, 62, 11, hi if owner_hud._boosting else rep_grn)
		_draw_seg_hbar(224.0, 394.0, 148.0, 16.0, 8, owner_hud._speed_f, rep_grn, gr)
		_draw_seg_hbar(224.0, 416.0, 148.0, 14.0, 8, owner_hud._shield_f, rep_amb, gr)
		_draw_seg_hbar(224.0, 436.0, 148.0, 14.0, 8, owner_hud._hull_f, rep_grn if owner_hud._hull_f > 0.35 else rep_red, gr)
		var pod_msg: String = amsg if not amsg.is_empty() else ("LOCKED" if owner_hud._lock_progress >= 1.0 else "ALL SYS GO")
		var pod_col: Color = alert["col"] if not amsg.is_empty() else (rep_red if owner_hud._lock_progress >= 1.0 else rep_grn)
		draw_string(font, Vector2(222.0, 474.0), pod_msg, HORIZONTAL_ALIGNMENT_CENTER, 152, 13, pod_col)
		for li in range(5):
			var lx: float = 232.0 + float(li) * 28.0
			var lcol: Color = rep_grn if li < 3 else (rep_amb if li == 3 else (rep_red if owner_hud._enemy_count > 0 else rep_grn))
			draw_rect(Rect2(lx, 482.0, 18.0, 9.0), Color(lcol.r * 0.72, lcol.g * 0.72, lcol.b * 0.72, 0.92), true)

		# 6. S_SILL_PAD (396..504, 364..500): Smoked Backlit Military Switch Matrix
		_draw_screen_box(398.0, 366.0, 502.0, 498.0, bg_p, rep_dim, rep_amb, 6.0)
		var pad_on: Array[bool] = [
			owner_hud._shield_f > 0.25, owner_hud._hull_f > 0.35,
			owner_hud._cds[0] <= 0.05, owner_hud._cds[1] <= 0.05,
			owner_hud._cds[2] <= 0.05, not owner_hud._overheated,
		]
		for pi in range(6):
			var px_b: float = 408.0 + float(pi % 2) * 44.0
			var py_b: float = 378.0 + float(pi / 2) * 38.0
			var pc: Color = rep_amb if pad_on[pi] else rep_red
			draw_rect(Rect2(px_b, py_b, 38.0, 28.0), Color(pc.r * 0.20, pc.g * 0.20, pc.b * 0.20, 0.96), true)
			draw_rect(Rect2(px_b, py_b, 38.0, 28.0), pc, false, 1.3)
			draw_rect(Rect2(px_b, py_b, 38.0, 4.0), pc, true)

	# =========================================================================
	# NATIVE 8: delta7_native (delta7.glb) - Episode II Jedi Starfighter
	# Sleek Prequel pale glacial-blue & silver-ice holographic glass with a
	# single muted rose-crimson targeting ring (NO harsh neon hot-pink/green!).
	# =========================================================================
	func _draw_delta7_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var holo_cyn: Color = th["primary"] as Color
		var holo_sec: Color = th["secondary"] as Color
		var holo_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var ep2_red: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. S_ARCH_MAIN (8..252, 8..384): Episode II Obi-Wan Arched Holographic Targeting Screen
		draw_rect(Rect2(8.0, 8.0, 244.0, 376.0), bg_p, true)
		var arch_c := Vector2(130.0, 122.0)
		_draw_ellipse_arc(arch_c, 92.0, 92.0, 0.0, TAU, 40, holo_dim, 2.2)
		_draw_ellipse_arc(arch_c, 80.0, 80.0, 0.0, TAU, 36, holo_cyn, 1.5)
		for ti in range(12):
			var ta: float = float(ti) * (TAU / 12.0) + t * 0.18
			var p0 := arch_c + Vector2(cos(ta) * 76.0, sin(ta) * 76.0)
			var p1 := arch_c + Vector2(cos(ta) * 89.0, sin(ta) * 89.0)
			draw_line(p0, p1, holo_cyn, 1.6, true)
		_draw_radar_scope(arch_c, 68.0, 68.0, holo_cyn, holo_sec)
		draw_string(font, Vector2(60.0, 74.0), "DELTA-7B", HORIZONTAL_ALIGNMENT_CENTER, 140, 11, hi)
		draw_rect(Rect2(20.0, 222.0, 102.0, 16.0), Color(ep2_red.r * 0.16, ep2_red.g * 0.05, ep2_red.b * 0.08, 0.88), true)
		draw_string(font, Vector2(24.0, 234.0), "TGT %02d | %s" % [owner_hud._enemy_count, owner_hud._fire_link.left(4)], HORIZONTAL_ALIGNMENT_LEFT, 96, 10, ep2_red if owner_hud._enemy_count > 0 else holo_sec)
		draw_rect(Rect2(138.0, 222.0, 102.0, 16.0), Color(holo_dim.r * 0.35, holo_dim.g * 0.35, holo_dim.b * 0.35, 0.85), true)
		draw_string(font, Vector2(140.0, 234.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 96, 10, holo_cyn)
		# Lower-Left Muted Rose-Crimson Scanner Ring (Episode II target lock ring)
		var lsc := Vector2(68.0, 292.0)
		_draw_ellipse_fill(lsc, 42.0, 42.0, 28, Color(0.10, 0.022, 0.035, 0.90))
		_draw_seg_shield_ring(lsc, 40.0, 40.0, maxf(0.15, owner_hud._lock_progress if owner_hud._lock_progress > 0.02 else (1.0 - owner_hud._heat_f)), ep2_red, Color(0.22, 0.06, 0.08, 0.55), 4.0)
		_draw_ellipse_arc(lsc, 28.0, 28.0, 0.0, TAU, 24, Color(ep2_red.r, ep2_red.g + 0.14, ep2_red.b + 0.14, 0.68), 1.3)
		_draw_lock_reticle(lsc, 20.0, ep2_red, font)
		# Center Holographic Waveform Equalizer
		for wi in range(7):
			var wx: float = 114.0 + float(wi) * 5.0
			var wh: float = 10.0 + 24.0 * absf(sin(t * 5.0 + float(wi) * 0.85 + owner_hud._speed_f * 3.0))
			draw_rect(Rect2(wx, 292.0 - wh * 0.5, 2.8, wh), holo_cyn if wi % 2 == 0 else holo_sec, true)
		# Lower-Right Glacial-Blue Delta-7 Ship Vitals Scanner Ring
		var rsc := Vector2(192.0, 292.0)
		_draw_ellipse_fill(rsc, 42.0, 42.0, 28, th["bg_scope"] as Color)
		_draw_seg_shield_ring(rsc, 40.0, 40.0, owner_hud._shield_f, shd_col, gr, 4.0)
		_draw_wireframe_silhouette(rsc, 0.68, 0.68, hull_col, holo_cyn, "delta")
		# Bottom Notched Glacial-Blue Footer Bar
		draw_rect(Rect2(24.0, 344.0, 212.0, 32.0), th["bg_scope"] as Color, true)
		draw_rect(Rect2(24.0, 344.0, 212.0, 32.0), holo_dim, false, 1.4)
		_draw_seg_hbar(32.0, 350.0, 196.0, 20.0, 16, owner_hud._speed_f, spd_col, gr)

		# 2. S_LEFT_BAY (264..504, 8..128)
		_draw_screen_box(266.0, 10.0, 502.0, 126.0, bg_p, holo_dim, holo_cyn, 8.0)
		draw_string(font, Vector2(274.0, 26.0), "JEDI SYSTEMS", HORIZONTAL_ALIGNMENT_LEFT, 130, 11, hi)
		draw_string(font, Vector2(416.0, 26.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 78, 10, heat_col)
		_draw_ability_rows(274.0, 32.0, 220.0, 88.0, font, 11, 10, true)

		# 3. S_RIGHT_BAY (264..504, 140..260)
		_draw_screen_box(266.0, 142.0, 502.0, 258.0, bg_p, holo_dim, holo_cyn, 8.0)
		draw_string(font, Vector2(274.0, 158.0), "NAV / VITALS", HORIZONTAL_ALIGNMENT_LEFT, 120, 11, hi)
		var d7_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(396.0, 158.0), d7_alt.left(10), HORIZONTAL_ALIGNMENT_RIGHT, 98, 10, holo_sec)
		draw_string(font, Vector2(274.0, 182.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 74, 10, shd_col)
		_draw_seg_hbar(346.0, 171.0, 148.0, 13.0, 10, owner_hud._shield_f, shd_col, gr)
		draw_string(font, Vector2(274.0, 208.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 74, 10, hull_col)
		_draw_seg_hbar(346.0, 197.0, 148.0, 13.0, 10, owner_hud._hull_f, hull_col, gr)
		draw_string(font, Vector2(274.0, 234.0), "SPD %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 74, 10, spd_col)
		_draw_seg_hbar(346.0, 223.0, 148.0, 13.0, 10, owner_hud._speed_f, spd_col, gr)

		# 4. S_LEFT_DIAL (264..376, 272..384) & 5. S_RIGHT_DIAL (392..504, 272..384)
		var ld_c := Vector2(320.0, 328.0)
		_draw_ellipse_fill(ld_c, 53.0, 53.0, 32, bg_p)
		_draw_ellipse_arc(ld_c, 50.0, 50.0, 0.0, TAU, 32, holo_dim, 2.2)
		_draw_analog_dial_val(ld_c, 42.0, owner_hud._heat_f, heat_col, "WPN", "OVH" if owner_hud._overheated else "%d%%" % heat_pct, font, ep2_red)

		var rd_c := Vector2(448.0, 328.0)
		_draw_ellipse_fill(rd_c, 53.0, 53.0, 32, bg_p)
		_draw_ellipse_arc(rd_c, 50.0, 50.0, 0.0, TAU, 32, holo_dim, 2.2)
		_draw_analog_dial_val(rd_c, 42.0, owner_hud._speed_f, spd_col, "BST" if owner_hud._boosting else "SPD", "%d%%" % spd_pct, font, holo_cyn)

		# 6. S_LEFT_SUB (8..164, 396..504)
		_draw_screen_box(10.0, 398.0, 162.0, 502.0, bg_p, holo_dim, holo_cyn, 6.0)
		draw_string(font, Vector2(18.0, 416.0), "PWR / LINK", HORIZONTAL_ALIGNMENT_LEFT, 82, 10, holo_cyn)
		draw_string(font, Vector2(102.0, 416.0), owner_hud._fire_link.left(5), HORIZONTAL_ALIGNMENT_RIGHT, 52, 10, hi)
		draw_string(font, Vector2(18.0, 442.0), "BST", HORIZONTAL_ALIGNMENT_LEFT, 32, 10, holo_sec)
		_draw_seg_hbar(52.0, 432.0, 102.0, 12.0, 8, 1.0 if owner_hud._boosting else owner_hud._boost_f, hi if owner_hud._boosting else holo_sec, gr)
		draw_string(font, Vector2(18.0, 468.0), "WPN", HORIZONTAL_ALIGNMENT_LEFT, 32, 10, heat_col)
		_draw_seg_hbar(52.0, 458.0, 102.0, 12.0, 8, owner_hud._heat_f, heat_col, gr)
		draw_string(font, Vector2(18.0, 492.0), "ENG %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 136, 10, holo_cyn)

		# 7. S_RIGHT_SUB (176..332, 396..504)
		_draw_screen_box(178.0, 398.0, 330.0, 502.0, bg_p, holo_dim, holo_cyn, 6.0)
		draw_string(font, Vector2(186.0, 416.0), "R4-P17 LINK", HORIZONTAL_ALIGNMENT_CENTER, 136, 11, holo_cyn)
		var r4_msg: String = amsg if not amsg.is_empty() else ("LOCKED" if owner_hud._lock_progress >= 1.0 else "ASTROMECH OK")
		var r4_col: Color = alert["col"] if not amsg.is_empty() else (ep2_red if owner_hud._lock_progress >= 1.0 else holo_sec)
		draw_rect(Rect2(188.0, 428.0, 132.0, 26.0), th["bg_scope"] as Color, true)
		draw_rect(Rect2(188.0, 428.0, 132.0, 26.0), r4_col, false, 1.3)
		draw_string(font, Vector2(188.0, 446.0), r4_msg.left(13), HORIZONTAL_ALIGNMENT_CENTER, 132, 11, r4_col)
		draw_string(font, Vector2(186.0, 480.0), "HOSTILES: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 136, 11, ep2_red if owner_hud._enemy_count > 0 else holo_cyn)

		# 8. S_RIGHT_MFD (344..504, 396..504): Swing-Arm Tactical Grid (harmonized glacial blue!)
		_draw_screen_box(346.0, 398.0, 502.0, 502.0, bg_p, holo_dim, holo_cyn, 7.0, 18.0)
		draw_rect(Rect2(348.0, 400.0, 152.0, 18.0), Color(holo_dim.r * 0.42, holo_dim.g * 0.42, holo_dim.b * 0.42, 0.90), true)
		draw_string(font, Vector2(350.0, 413.0), "TACTICAL GRID", HORIZONTAL_ALIGNMENT_CENTER, 148, 10, hi)
		_draw_ability_tiles(352.0, 424.0, 144.0, 44.0, font, 10, 4.0)
		draw_string(font, Vector2(352.0, 490.0), "HUL %d%%  SHD %d%%" % [hul_pct, shd_pct], HORIZONTAL_ALIGNMENT_CENTER, 144, 10, holo_cyn)

	# =========================================================================
	# NATIVE 9: firespray_native (firespray.glb) - Slave I / Scimitar / VT-49
	# Cohesive Mandalorian ember-crimson & burnished ochre (or Sith blood-red
	# for Scimitar/Sith Fury, or Imperial steel-red for VT-49/Skipray)!
	# =========================================================================
	func _draw_firespray_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var crim_hi: Color = th["primary"] as Color
		var amb_hi: Color = th["secondary"] as Color
		var crim_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var al_c: Color = th["alert"] as Color
		var crt_bg: Color = th["bg_panel"] as Color
		var crim_mid := Color(crim_hi.r * 0.72, crim_hi.g * 0.65, crim_hi.b * 0.62, 0.92)
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. main_radar (16..196, 16..196)
		var mc := Vector2(106.0, 106.0)
		_draw_ellipse_fill(mc, 88.0, 88.0, 36, crt_bg)
		_draw_ellipse_arc(mc, 84.0, 84.0, 0.0, TAU, 36, crim_hi, 2.6)
		_draw_ellipse_arc(mc, 62.0, 62.0, 0.0, TAU, 32, crim_dim, 1.3)
		draw_line(mc + Vector2(-8.0, -52.0), mc + Vector2(-8.0, 52.0), crim_hi, 1.8, true)
		draw_line(mc + Vector2(8.0, -52.0), mc + Vector2(8.0, 52.0), crim_hi, 1.8, true)
		draw_line(mc + Vector2(-24.0, -52.0), mc + Vector2(24.0, -52.0), amb_hi, 2.0, true)
		draw_line(mc + Vector2(-24.0, 52.0), mc + Vector2(24.0, 52.0), amb_hi, 2.0, true)
		for ri in range(-4, 5):
			var ry: float = mc.y + float(ri) * 11.0
			draw_line(Vector2(mc.x - 14.0, ry), Vector2(mc.x + 14.0, ry), crim_mid, 1.1, true)
		_draw_radar_scope(mc, 76.0, 76.0, crim_hi, amb_hi)

		# 2. vitals_scope (208..368, 16..176)
		var vc := Vector2(288.0, 96.0)
		_draw_ellipse_fill(vc, 78.0, 78.0, 36, crt_bg)
		_draw_seg_shield_ring(vc, 70.0, 70.0, owner_hud._shield_f, crim_hi, gr, 6.8)
		_draw_ellipse_arc(vc, 56.0, 56.0, 0.0, TAU, 28, amb_hi, 1.4)
		_draw_wireframe_silhouette(vc, 1.02, 0.96, hull_col, amb_hi, owner_hud._silhouette_type)
		draw_string(font, Vector2(236.0, 152.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 104, 11, amb_hi)

		# 3. drum_scope (376..504, 16..144)
		var dc := Vector2(440.0, 80.0)
		_draw_ellipse_fill(dc, 62.0, 62.0, 32, crt_bg)
		_draw_ellipse_arc(dc, 58.0, 58.0, 0.0, TAU, 32, crim_hi, 2.4)
		_draw_ellipse_arc(dc, 40.0, 40.0, 0.0, TAU, 28, amb_hi, 1.4)
		draw_line(dc + Vector2(-54.0, 0.0), dc + Vector2(54.0, 0.0), crim_mid, 1.4, true)
		draw_line(dc + Vector2(0.0, -54.0), dc + Vector2(0.0, 54.0), crim_mid, 1.4, true)
		for ti in range(-3, 4):
			if ti != 0:
				var off: float = float(ti) * 14.0
				draw_line(dc + Vector2(off, -5.0), dc + Vector2(off, 5.0), amb_hi, 1.4, true)
				draw_line(dc + Vector2(-5.0, off), dc + Vector2(5.0, off), amb_hi, 1.4, true)
		_draw_lock_reticle(dc, 30.0, amb_hi if owner_hud._lock_progress < 1.0 else al_c, font)

		# 4. left_matrix (376..504, 154..250)
		_draw_screen_box(378.0, 156.0, 502.0, 248.0, crt_bg, crim_dim, amb_hi, 6.0, 16.0)
		draw_string(font, Vector2(382.0, 171.0), "ORDNANCE", HORIZONTAL_ALIGNMENT_CENTER, 116, 10, amb_hi)
		_draw_ability_rows(382.0, 176.0, 116.0, 68.0, font, 10, 9, false)

		# 5. top_heat_bar (16..256, 206..266)
		_draw_screen_box(18.0, 208.0, 254.0, 264.0, crt_bg, crim_dim, crim_hi, 6.0)
		draw_string(font, Vector2(26.0, 224.0), "LASER HEAT", HORIZONTAL_ALIGNMENT_LEFT, 96, 10, amb_hi)
		draw_string(font, Vector2(130.0, 224.0), "OVERHEAT!" if owner_hud._overheated else "%d%% | %s" % [heat_pct, owner_hud._fire_link.left(4)], HORIZONTAL_ALIGNMENT_RIGHT, 116, 10, al_c if owner_hud._overheated else crim_hi)
		_draw_seg_hbar(26.0, 232.0, 220.0, 22.0, 16, owner_hud._heat_f, al_c if owner_hud._heat_f > 0.55 else amb_hi, gr)

		# 6 & 7. Small Circular Dials
		_draw_analog_dial_val(Vector2(316.0, 238.0), 47.0, owner_hud._speed_f, hi if owner_hud._boosting else amb_hi, "SPD", "%d%%" % spd_pct, font, crim_dim)
		_draw_analog_dial_val(Vector2(64.0, 326.0), 43.0, 1.0 if owner_hud._boosting else owner_hud._boost_f, hi if owner_hud._boosting else crim_hi, "BST", "%d%%" % roundi(owner_hud._boost_f * 100.0), font, crim_dim)

		# 8. mid_right_gauge (122..218, 278..374)
		var mrc := Vector2(170.0, 326.0)
		_draw_ellipse_fill(mrc, 45.0, 45.0, 28, crt_bg)
		_draw_ellipse_arc(mrc, 43.0, 43.0, 0.0, TAU, 28, crim_hi, 2.6)
		for si in range(-4, 5):
			var off_s: float = float(si) * 7.5
			var lit: bool = float(si + 4) / 8.0 <= maxf(0.25, owner_hud._heat_f)
			var col_s: Color = amb_hi if (lit and owner_hud._heat_f > 0.55) else (crim_hi if lit else gr)
			draw_line(mrc + Vector2(-24.0, off_s - 10.0), mrc + Vector2(24.0, off_s + 10.0), col_s, 3.0, true)

		# 9. seismic_tile_dome & seismic_tile_subdash
		var seis_rdy: bool = owner_hud._cds[2] <= 0.05
		var seis_col: Color = amb_hi if seis_rdy else crim_dim
		var seis_rects: Array[Rect2] = [Rect2(230.0, 302.0, 92.0, 72.0), Rect2(336.0, 302.0, 80.0, 72.0)]
		for sr: Rect2 in seis_rects:
			_draw_screen_box(sr.position.x, sr.position.y, sr.position.x + sr.size.x, sr.position.y + sr.size.y, crt_bg, crim_dim, seis_col, 5.0)
			var sc: Vector2 = sr.get_center()
			draw_line(sc + Vector2(-22.0, -14.0), sc + Vector2(22.0, 14.0), seis_col, 3.0, true)
			_draw_ellipse_arc(sc, 16.0, 16.0, 0.0, TAU, 18, seis_col, 1.8)
			draw_string(font, Vector2(sr.position.x + 2.0, sr.position.y + sr.size.y - 6.0), "SEISMIC" if seis_rdy else "LOAD", HORIZONTAL_ALIGNMENT_CENTER, int(sr.size.x - 4.0), 9, seis_col)

		# 10. subdash_status (428..504, 264..376)
		_draw_screen_box(430.0, 266.0, 502.0, 374.0, crt_bg, crim_dim, amb_hi, 5.0)
		draw_string(font, Vector2(432.0, 286.0), "TGT", HORIZONTAL_ALIGNMENT_CENTER, 68, 10, amb_hi)
		draw_string(font, Vector2(432.0, 312.0), "%02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 68, 20, crim_hi)
		draw_string(font, Vector2(432.0, 338.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 68, 10, hull_col)
		if not amsg.is_empty():
			draw_string(font, Vector2(432.0, 362.0), amsg.left(7), HORIZONTAL_ALIGNMENT_CENTER, 68, 10, al_c)

		# 11. led_bar_1..4: Restrained matching monochrome micro-LED strips
		_draw_screen_box(18.0, 394.0, 222.0, 436.0, crt_bg, crim_dim, amb_hi, 4.0)
		_draw_seg_hbar(26.0, 404.0, 188.0, 22.0, 10, owner_hud._shield_f, amb_hi if owner_hud._shield_f > 0.30 else al_c, gr)
		_draw_screen_box(238.0, 394.0, 362.0, 436.0, crt_bg, crim_dim, amb_hi, 4.0)
		_draw_seg_hbar(246.0, 404.0, 108.0, 22.0, 6, owner_hud._hull_f, amb_hi if owner_hud._hull_f > 0.35 else al_c, gr)
		_draw_screen_box(378.0, 394.0, 494.0, 436.0, crt_bg, crim_dim, crim_hi, 4.0)
		_draw_seg_hbar(386.0, 404.0, 100.0, 22.0, 5, owner_hud._heat_f, crim_hi, gr)
		_draw_screen_box(18.0, 452.0, 222.0, 494.0, crt_bg, crim_dim, amb_hi, 4.0)
		_draw_seg_hbar(26.0, 462.0, 188.0, 22.0, 10, owner_hud._speed_f, hi if owner_hud._boosting else amb_hi, gr)

	# =========================================================================
	# NATIVE 10: arc170_native (arc170.glb) - Episode III Republic ARC-170
	# Sleek Prequel pale glacial-blue & silver-ice oscilloscopes + twin stalk
	# dials with restrained muted amber accents (NO neon green/yellow/red rainbow!).
	# =========================================================================
	func _draw_arc170_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var ice_cyn: Color = th["primary"] as Color
		var ice_sec: Color = th["secondary"] as Color
		var ice_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var wn_c: Color = th["warn"] as Color
		var al_c: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. LEFT_MONITOR (8..248, 8..158): Glacial-Blue Oscilloscope + Shield/Hull
		_draw_screen_box(10.0, 10.0, 246.0, 156.0, bg_p, ice_dim, ice_cyn, 8.0, 16.0)
		draw_string(font, Vector2(18.0, 25.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 82, 10, shd_col)
		draw_string(font, Vector2(150.0, 25.0), "HUL %d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 88, 10, hull_col)
		_draw_seg_vbar(18.0, 34.0, 18.0, 112.0, 9, owner_hud._shield_f, shd_col, gr)
		_draw_seg_vbar(42.0, 34.0, 16.0, 112.0, 9, owner_hud._hull_f, hull_col, gr)
		var lc := Vector2(150.0, 88.0)
		_draw_ellipse_arc(lc, 54.0, 54.0, 0.0, TAU, 32, ice_dim, 1.4)
		draw_line(Vector2(68.0, 88.0), Vector2(236.0, 88.0), ice_dim, 1.1, true)
		var amp_mod: float = 0.45 + 0.55 * owner_hud._speed_f + (0.25 if owner_hud._boosting else 0.0)
		for wi in range(28):
			var wx: float = 72.0 + float(wi) * 5.8
			var env: float = sin(float(wi) / 27.0 * PI)
			var wv: float = absf(sin(t * 7.5 + float(wi) * 0.62)) * 44.0 * env * amp_mod
			draw_rect(Rect2(wx, 88.0 - wv, 3.0, wv * 2.0), hi if wv > 26.0 else ice_cyn, true)

		# 2. RIGHT_MONITOR (264..504, 8..158)
		_draw_screen_box(266.0, 10.0, 502.0, 156.0, bg_p, ice_dim, ice_cyn, 8.0, 16.0)
		draw_string(font, Vector2(274.0, 25.0), "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 86, 10, heat_col)
		draw_string(font, Vector2(400.0, 25.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_RIGHT, 94, 10, hi)
		_draw_seg_vbar(274.0, 34.0, 18.0, 112.0, 9, owner_hud._heat_f, heat_col, gr, al_c)
		var rc := Vector2(362.0, 88.0)
		_draw_ellipse_arc(rc, 48.0, 48.0, 0.0, TAU, 28, ice_dim, 1.4)
		_draw_wireframe_silhouette(rc, 0.92, 0.92, hull_col, ice_cyn, "xwing")
		_draw_ability_rows(418.0, 34.0, 78.0, 114.0, font, 10, 9, false)

		# 3. TOP_ARCH_SCOPE (8..248, 170..250)
		_draw_screen_box(10.0, 172.0, 246.0, 248.0, bg_p, ice_dim, ice_cyn, 6.0)
		_draw_radar_scope(Vector2(128.0, 212.0), 34.0, 32.0, ice_cyn, ice_sec)
		draw_rect(Rect2(18.0, 182.0, 62.0, 24.0), Color(ice_dim.r * 0.45, ice_dim.g * 0.45, ice_dim.b * 0.45, 0.90), true)
		draw_rect(Rect2(18.0, 182.0, 62.0, 24.0), ice_cyn, false, 1.2)
		draw_string(font, Vector2(18.0, 199.0), "SPD %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 62, 10, hi)
		draw_string(font, Vector2(18.0, 232.0), "TGT %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 62, 11, al_c if owner_hud._enemy_count > 0 else ice_sec)
		draw_rect(Rect2(176.0, 182.0, 62.0, 24.0), Color(ice_dim.r * 0.45, ice_dim.g * 0.45, ice_dim.b * 0.45, 0.90), true)
		draw_rect(Rect2(176.0, 182.0, 62.0, 24.0), ice_cyn, false, 1.2)
		draw_string(font, Vector2(176.0, 199.0), owner_hud._fire_link.left(5), HORIZONTAL_ALIGNMENT_CENTER, 62, 10, hi)
		var a_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(172.0, 232.0), a_alt.left(8), HORIZONTAL_ALIGNMENT_CENTER, 68, 10, ice_cyn)

		# 4. LOWER_GRID (264..504, 170..250)
		_draw_screen_box(266.0, 172.0, 502.0, 248.0, bg_p, ice_dim, ice_cyn, 6.0, 14.0)
		_draw_ability_tiles(274.0, 180.0, 220.0, 60.0, font, 12, 6.0)

		# 5. CENTER_RADAR (8..168, 264..424)
		_draw_screen_box(10.0, 266.0, 166.0, 422.0, bg_p, ice_dim, ice_cyn, 7.0, 15.0)
		draw_rect(Rect2(12.0, 268.0, 152.0, 18.0), Color(ice_dim.r * 0.50, ice_dim.g * 0.50, ice_dim.b * 0.50, 0.92), true)
		draw_string(font, Vector2(14.0, 281.0), amsg.left(14) if not amsg.is_empty() else "ARC-170 TRK-04", HORIZONTAL_ALIGNMENT_CENTER, 148, 10, alert["col"] if not amsg.is_empty() else hi)
		_draw_radar_scope(Vector2(88.0, 352.0), 60.0, 60.0, ice_cyn, hi)

		# 6 & 7. Stalk Circular Pop-Up Glacial-Blue Gauges
		var gl_c := Vector2(238.0, 320.0)
		_draw_ellipse_fill(gl_c, 54.0, 54.0, 32, bg_p)
		_draw_ellipse_arc(gl_c, 51.0, 51.0, 0.0, TAU, 32, ice_cyn, 2.2)
		draw_line(gl_c + Vector2(-42.0, 0.0), gl_c + Vector2(42.0, 0.0), ice_dim, 1.4, true)
		for gi in range(-4, 5):
			var gx: float = gl_c.x + float(gi) * 9.0
			var gh: float = 8.0 + 16.0 * (1.0 - absf(float(gi)) / 5.0) * maxf(0.25, owner_hud._speed_f)
			draw_line(Vector2(gx, gl_c.y - gh), Vector2(gx, gl_c.y + gh), hi if gi == 0 else ice_cyn, 2.0, true)
		draw_rect(Rect2(gl_c.x + 20.0, gl_c.y - 6.0, 16.0, 12.0), hi if owner_hud._boosting else ice_dim, true)
		draw_string(font, Vector2(gl_c.x - 36.0, gl_c.y + 30.0), "THR %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 72, 10, spd_col)

		var gr_c := Vector2(364.0, 320.0)
		_draw_ellipse_fill(gr_c, 54.0, 54.0, 32, bg_p)
		_draw_ellipse_arc(gr_c, 51.0, 51.0, 0.0, TAU, 32, ice_cyn, 2.2)
		draw_line(gr_c + Vector2(-42.0, 0.0), gr_c + Vector2(42.0, 0.0), ice_dim, 1.4, true)
		for gi in range(-4, 5):
			var gx: float = gr_c.x + float(gi) * 9.0
			var gh: float = 7.0 + 17.0 * (1.0 - absf(float(gi)) / 5.0) * maxf(0.25, owner_hud._heat_f if owner_hud._heat_f > 0.1 else 0.5)
			draw_line(Vector2(gx, gr_c.y - gh), Vector2(gx, gr_c.y + gh), heat_col if owner_hud._overheated else ice_cyn, 2.0, true)
		draw_rect(Rect2(gr_c.x - 36.0, gr_c.y - 6.0, 16.0, 12.0), al_c if owner_hud._lock_progress >= 1.0 else (wn_c if owner_hud._lock_progress > 0.02 else ice_dim), true)
		draw_string(font, Vector2(gr_c.x - 36.0, gr_c.y + 30.0), "LOCK" if owner_hud._lock_progress >= 1.0 else "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 72, 10, al_c if owner_hud._lock_progress >= 1.0 else heat_col)

		# 8. LED_STRIP (434..504, 264..376): Harmonized Glacial-Blue & Silver-Ice Bar Column
		_draw_screen_box(436.0, 266.0, 502.0, 374.0, bg_p, ice_dim, ice_cyn, 4.0)
		for li in range(6):
			var ly: float = 274.0 + float(li) * 16.0
			var c_l: Color = ice_cyn if li < roundi(owner_hud._shield_f * 6.0) else gr
			var c_r: Color = ice_sec if li < roundi(owner_hud._hull_f * 6.0) else gr
			draw_rect(Rect2(444.0, ly, 22.0, 11.0), c_l, true)
			draw_rect(Rect2(472.0, ly, 22.0, 11.0), c_r, true)

		# 9. DIAL_SPEED & DIAL_SHIELD
		_draw_analog_dial_val(Vector2(234.0, 444.0), 47.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font, ice_dim)
		_draw_analog_dial_val(Vector2(354.0, 444.0), 47.0, owner_hud._shield_f, shd_col, "SHD", "%d%%" % shd_pct, font, ice_dim)

		# 10. MICRO_LEFT & MICRO_RIGHT
		_draw_screen_box(10.0, 438.0, 80.0, 502.0, bg_p, ice_dim, ice_cyn, 4.0)
		_draw_lock_reticle(Vector2(45.0, 470.0), 22.0, ice_cyn, font)
		var mrc_a := Vector2(132.0, 470.0)
		_draw_ellipse_fill(mrc_a, 31.0, 31.0, 24, bg_p)
		_draw_ellipse_arc(mrc_a, 29.0, 29.0, 0.0, TAU, 24, ice_cyn, 1.8)
		_draw_ellipse_arc(mrc_a, 22.0, 22.0, -PI * 0.5, 0.0, 12, al_c, 3.8)
		_draw_ellipse_arc(mrc_a, 22.0, 22.0, 0.0, PI, 12, ice_sec, 2.6)
		draw_line(mrc_a + Vector2(-24.0, 0.0), mrc_a + Vector2(24.0, 0.0), hi, 1.1, true)
		draw_line(mrc_a + Vector2(0.0, -24.0), mrc_a + Vector2(0.0, 24.0), hi, 1.1, true)

	# =========================================================================
	# NATIVE 11: uwing_native (uwing.glb) - UT-60D U-Wing / Gauntlet / T-6 / Mist Hunter
	# Adapts cleanly: OT Rebel U-Wing (Squadrons muted emerald & ochre monochrome),
	# PT Republic T-6/Gauntlet (sleek pale glacial-blue holo), Bounty Mist Hunter (ember-ochre)!
	# =========================================================================
	func _draw_uwing_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var em_bg: Color = th["bg_panel"] as Color
		var em_hi: Color = th["primary"] as Color
		var sec_hi: Color = th["secondary"] as Color
		var em_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var ruby_hi: Color = th["alert"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. S_MAIN_MFD (8..304, 8..200)
		_draw_screen_box(10.0, 10.0, 302.0, 198.0, em_bg, em_dim, em_hi, 10.0, 22.0)
		var u_lc := Vector2(92.0, 96.0)
		_draw_ellipse_fill(u_lc, 58.0, 58.0, 32, th["bg_scope"] as Color)
		_draw_seg_shield_ring(u_lc, 55.0, 55.0, owner_hud._shield_f, em_hi if owner_hud._shield_f > 0.25 else ruby_hi, gr, 5.8)
		_draw_wireframe_silhouette(u_lc, 0.88, 0.88, hi, em_hi, owner_hud._silhouette_type)
		var u_rc := Vector2(220.0, 96.0)
		_draw_ellipse_fill(u_rc, 58.0, 58.0, 32, th["bg_scope"] as Color)
		_draw_seg_shield_ring(u_rc, 55.0, 55.0, owner_hud._hull_f, hi if owner_hud._hull_f > 0.35 else ruby_hi, gr, 5.8)
		draw_string(font, Vector2(168.0, 106.0), "%d" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 104, 28, hi)
		draw_string(font, Vector2(174.0, 128.0), "SHD %d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 92, 11, em_hi)
		var u_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		var u_foot: String = amsg if not amsg.is_empty() else ("TGT %02d  |  %s  |  %s" % [owner_hud._enemy_count, u_alt.left(8), owner_hud._fire_link.left(4)])
		draw_string(font, Vector2(18.0, 184.0), u_foot, HORIZONTAL_ALIGNMENT_CENTER, 276, 13, ruby_hi if not amsg.is_empty() else hi)

		# 2. S_RADAR (316..504, 8..196)
		_draw_screen_box(318.0, 10.0, 502.0, 194.0, em_bg, em_dim, sec_hi, 9.0)
		_draw_radar_scope(Vector2(410.0, 102.0), 78.0, 78.0, sec_hi, em_hi)

		# 3. S_RED_LED_BAR (8..304, 212..248): Restrained Heat Warning Strip
		draw_rect(Rect2(8.0, 212.0, 296.0, 36.0), th["bg_dark"] as Color, true)
		var lit_red: int = clampi(roundi(owner_hud._heat_f * 10.0), 0, 10)
		if owner_hud._overheated:
			lit_red = 10
		for ri in range(10):
			var rx: float = 16.0 + float(ri) * 28.0
			var on_c: Color = (ruby_hi if ri >= 7 or owner_hud._overheated else sec_hi) if ri < lit_red else gr
			draw_rect(Rect2(rx, 220.0, 22.0, 20.0), on_c, true)

		# 4. S_ABILITIES (8..304, 260..326)
		draw_rect(Rect2(8.0, 260.0, 296.0, 66.0), th["bg_dark"] as Color, true)
		_draw_ability_tiles(12.0, 264.0, 288.0, 58.0, font, 12, 6.0)

		# 5. S_SPEED_BAR (316..384, 208..388)
		_draw_screen_box(318.0, 210.0, 382.0, 386.0, em_bg, em_dim, em_hi, 6.0)
		_draw_seg_vbar(328.0, 220.0, 44.0, 128.0, 10, owner_hud._speed_f, spd_col, gr, hi)
		draw_string(font, Vector2(320.0, 376.0), "%3d" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 60, 16, hi)

		# 6. S_RIGHT_GAUGE (396..504, 208..316)
		var rg_c := Vector2(450.0, 262.0)
		_draw_ellipse_fill(rg_c, 52.0, 52.0, 32, th["bg_scope"] as Color)
		_draw_seg_shield_ring(rg_c, 48.0, 48.0, 1.0 if owner_hud._boosting else owner_hud._boost_f, em_hi, gr, 6.0)
		_draw_ellipse_arc(rg_c, 34.0, 34.0, 0.0, TAU, 24, sec_hi, 1.5)
		_draw_wireframe_silhouette(rg_c, 0.52, 0.52, hi, em_hi, owner_hud._silhouette_type)

		# 7. S_LEFT_LEDS & S_RIGHT_LEDS: Harmonized 2-Tone Status Columns (ZERO rainbow!)
		var led_rects: Array[Rect2] = [Rect2(10.0, 340.0, 72.0, 162.0), Rect2(96.0, 340.0, 72.0, 162.0)]
		for lr_i in range(2):
			var lr: Rect2 = led_rects[lr_i]
			_draw_screen_box(lr.position.x, lr.position.y, lr.position.x + lr.size.x, lr.position.y + lr.size.y, em_bg, em_dim, em_hi, 4.0)
			for row in range(8):
				var py: float = lr.position.y + 10.0 + float(row) * 18.0
				var c_left: Color = em_hi if row < roundi(owner_hud._speed_f * 8.0) else gr
				var c_right: Color = sec_hi if row < roundi(owner_hud._shield_f * 8.0) else gr
				if lr_i == 1 and row == int(fmod(t * 2.5, 8.0)):
					c_left = hi
				draw_rect(Rect2(lr.position.x + 12.0, py, 18.0, 11.0), c_left, true)
				draw_rect(Rect2(lr.position.x + 42.0, py, 18.0, 11.0), c_right, true)

		# 8. S_RIGHT_TOP (182..304, 338..392)
		_draw_screen_box(184.0, 340.0, 302.0, 390.0, em_bg, em_dim, em_hi, 5.0)
		draw_string(font, Vector2(190.0, 356.0), "ENG %d%%  WPN %d%%" % [spd_pct, heat_pct], HORIZONTAL_ALIGNMENT_CENTER, 106, 9, hi)
		_draw_seg_hbar(192.0, 364.0, 102.0, 18.0, 8, owner_hud._heat_f, heat_col, gr)

		# 9. S_RIGHT_MAIN (182..384, 402..504)
		_draw_screen_box(184.0, 404.0, 382.0, 502.0, em_bg, em_dim, sec_hi, 6.0, 16.0)
		draw_string(font, Vector2(192.0, 422.0), owner_hud._ship_label.left(14), HORIZONTAL_ALIGNMENT_LEFT, 120, 10, sec_hi)
		draw_string(font, Vector2(316.0, 422.0), "TGT %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_RIGHT, 58, 10, ruby_hi if owner_hud._enemy_count > 0 else em_hi)
		_draw_seg_hbar(192.0, 434.0, 182.0, 12.0, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(192.0, 452.0, 182.0, 12.0, 10, owner_hud._hull_f, hull_col, gr)
		draw_rect(Rect2(190.0, 474.0, 186.0, 20.0), th["bg_scope"] as Color, true)
		draw_string(font, Vector2(192.0, 489.0), "LINK: %s  |  BST %d%%" % [owner_hud._fire_link.left(5), roundi(owner_hud._boost_f * 100.0)], HORIZONTAL_ALIGNMENT_CENTER, 182, 10, hi)

		# 10. S_RIGHT_RED_STRIP (396..504, 328..356)
		draw_rect(Rect2(396.0, 328.0, 108.0, 28.0), th["bg_dark"] as Color, true)
		_draw_seg_hbar(402.0, 334.0, 96.0, 16.0, 6, maxf(0.18, owner_hud._heat_f), ruby_hi if owner_hud._heat_f > 0.5 else sec_hi, gr)

		# 11. S_SILL_PAD (396..504, 368..504): Restrained Backlit Switch Keypad
		_draw_screen_box(398.0, 370.0, 502.0, 502.0, em_bg, em_dim, em_hi, 5.0)
		var u_on: Array[bool] = [
			owner_hud._shield_f > 0.25, owner_hud._hull_f > 0.35,
			owner_hud._cds[0] <= 0.05, owner_hud._cds[1] <= 0.05,
			owner_hud._cds[2] <= 0.05, not owner_hud._overheated,
		]
		for pi in range(6):
			var px_u: float = 408.0 + float(pi % 2) * 44.0
			var py_u: float = 382.0 + float(pi / 2) * 38.0
			var uc: Color = em_hi if u_on[pi] else ruby_hi
			draw_rect(Rect2(px_u, py_u, 38.0, 28.0), Color(uc.r * 0.20, uc.g * 0.20, uc.b * 0.20, 0.96), true)
			draw_rect(Rect2(px_u, py_u, 38.0, 28.0), uc, false, 1.3)
			draw_rect(Rect2(px_u, py_u, 38.0, 4.0), uc, true)

	# =========================================================================
	# NATIVE 12: ghost_native (ghost.glb) - Star Wars Rebels VCX-100 Ghost
	# Exact 11-screen 512x512 atlas matching tools/build_ghost_cockpit_v0253.py
	# =========================================================================
	func _draw_ghost_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var bg_p: Color = th["bg_panel"] as Color
		var amb: Color = Color(0.92, 0.58, 0.18)
		var amb_hi: Color = Color(1.0, 0.84, 0.48)
		var amb_dim: Color = Color(0.46, 0.28, 0.10)
		var em_hi: Color = Color(0.36, 0.78, 0.48)
		var em_dim: Color = Color(0.16, 0.36, 0.24)
		var blu_hi: Color = Color(0.28, 0.58, 0.88)
		var crm: Color = Color(0.94, 0.91, 0.82)
		var gr: Color = th["grid"] as Color
		var ruby_hi: Color = th["alert"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, th["bg_dark"] as Color, th["bg_scan"] as Color)

		# 1. G_PILOT_MAIN (8..236, 8..176): Hera's Corellian Flight Computer
		_draw_screen_box(8.0, 8.0, 236.0, 176.0, bg_p, em_dim, em_hi, 9.0, 20.0)
		var gc := Vector2(66.0, 84.0)
		_draw_ellipse_fill(gc, 48.0, 48.0, 28, th["bg_scope"] as Color)
		_draw_seg_shield_ring(gc, 45.0, 45.0, owner_hud._shield_f, em_hi if owner_hud._shield_f > 0.25 else ruby_hi, gr, 5.0)
		_draw_wireframe_silhouette(gc, 0.78, 0.78, crm if owner_hud._hull_f > 0.35 else ruby_hi, amb, "ghost")
		draw_string(font, Vector2(122.0, 32.0), "VCX-100", HORIZONTAL_ALIGNMENT_LEFT, 108, 15, amb_hi)
		draw_string(font, Vector2(122.0, 52.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 108, 11, shd_col)
		draw_string(font, Vector2(122.0, 69.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 108, 11, hull_col)
		_draw_seg_hbar(122.0, 78.0, 102.0, 13.0, 8, owner_hud._hull_f, em_hi if owner_hud._hull_f > 0.35 else ruby_hi, gr)
		_draw_seg_hbar(122.0, 96.0, 102.0, 13.0, 8, owner_hud._shield_f, shd_col, gr)
		draw_string(font, Vector2(122.0, 128.0), "LINK %s" % owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_LEFT, 108, 11, amb)
		draw_string(font, Vector2(122.0, 145.0), "TGT  %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_LEFT, 108, 11, ruby_hi if owner_hud._enemy_count > 0 else crm)
		var g_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		var g_foot: String = amsg if not amsg.is_empty() else ("SPECTRE-2 | %s" % g_alt.left(12))
		draw_string(font, Vector2(14.0, 168.0), g_foot, HORIZONTAL_ALIGNMENT_CENTER, 216, 11, ruby_hi if not amsg.is_empty() else crm)

		# 2. G_PILOT_RADAR (8..152, 184..328): Left Inner Upper Large Round Radar Scope
		var rad_c := Vector2(80.0, 256.0)
		_draw_ellipse_fill(rad_c, 70.0, 70.0, 32, Color(0.08, 0.06, 0.04))
		_draw_radar_scope(rad_c, 64.0, 64.0, amb, em_hi)

		# 3. G_PILOT_SPEED_DIAL (160..248, 184..272): Left Inner Lower Round Speed Dial
		_draw_analog_dial_val(Vector2(204.0, 228.0), 40.0, owner_hud._speed_f, spd_col, "SPD", "%d%%" % spd_pct, font, crm)

		# 4. G_PILOT_AUX_DIALS (160..248, 280..412): Portrait Stacked Twin Round Sub-Dials + Status Bar
		_draw_screen_box(160.0, 280.0, 248.0, 412.0, bg_p, amb_dim, amb, 6.0)
		_draw_analog_dial_val(Vector2(204.0, 314.0), 22.0, 1.0 if owner_hud._boosting else owner_hud._boost_f, em_hi, "BST", "%d" % roundi(owner_hud._boost_f * 100.0), font, crm)
		_draw_analog_dial_val(Vector2(204.0, 364.0), 22.0, owner_hud._lock_progress if owner_hud._lock_progress > 0.05 else owner_hud._heat_f, heat_col, "WPN", "%d" % heat_pct, font, crm)
		_draw_seg_hbar(168.0, 392.0, 72.0, 12.0, 5, owner_hud._shield_f, em_hi, gr)

		# 5. G_PILOT_KEYS (8..248, 420..504): Illuminated Corellian Mechanical Desk Keys
		_draw_screen_box(8.0, 420.0, 248.0, 504.0, Color(0.05, 0.06, 0.07), Color(0.26, 0.30, 0.34), crm, 5.0)
		for row_k in range(3):
			for col_k in range(9):
				var kx: float = 16.0 + float(col_k) * 25.0
				var ky: float = 428.0 + float(row_k) * 23.0
				var k_lit: bool = ((row_k + col_k) % 3 == 0)
				var k_amb: bool = ((row_k * 3 + col_k) % 5 == 0)
				var kc: Color = crm if k_lit else (amb if k_amb else Color(0.22, 0.26, 0.30))
				if row_k == 0 and col_k < roundi(owner_hud._speed_f * 9.0):
					kc = crm
				draw_rect(Rect2(kx, ky, 19.0, 15.0), kc, true)
				draw_rect(Rect2(kx, ky, 19.0, 15.0), Color(0.08, 0.10, 0.12), false, 1.2)

		# 6. G_COPILOT_GRID (260..380, 8..176): Iconic Rebels Orange/White/Blue Block Matrix + Telemetry Bars
		_draw_screen_box(260.0, 8.0, 380.0, 176.0, Color(0.09, 0.05, 0.03), amb_dim, amb, 7.0)
		var gcols: Array = [
			[Color(0.95, 0.48, 0.14), crm, Color(0.18, 0.40, 0.84)],
			[amb, Color(0.18, 0.40, 0.84), crm],
		]
		for gr_i in range(2):
			for gc_i in range(3):
				var gx: float = 272.0 + float(gc_i) * 32.0
				var gy: float = 22.0 + float(gr_i) * 26.0
				var cell_c: Color = gcols[gr_i][gc_i] as Color
				if gr_i == 0 and gc_i == 0 and owner_hud._overheated:
					cell_c = ruby_hi
				draw_rect(Rect2(gx, gy, 28.0, 21.0), cell_c, true)
				draw_rect(Rect2(gx, gy, 28.0, 21.0), Color(0.10, 0.06, 0.03), false, 1.6)
		_draw_seg_hbar(272.0, 84.0, 96.0, 12.0, 6, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(272.0, 102.0, 96.0, 12.0, 6, owner_hud._hull_f, hull_col, gr)
		_draw_seg_hbar(272.0, 120.0, 96.0, 12.0, 6, owner_hud._speed_f, amb, gr)
		_draw_seg_hbar(272.0, 138.0, 96.0, 12.0, 6, owner_hud._heat_f, heat_col, gr)
		_draw_seg_hbar(272.0, 156.0, 96.0, 11.0, 6, owner_hud._boost_f, em_hi, gr)

		# 7. G_COPILOT_SCHEM (388..504, 8..176): Iconic Glowing Amber-Orange VCX-100 Ghost Schematic!
		_draw_screen_box(388.0, 8.0, 504.0, 176.0, Color(0.15, 0.055, 0.024), Color(0.64, 0.28, 0.08), Color(1.0, 0.56, 0.16), 7.0)
		var sc_c := Vector2(446.0, 96.0)
		draw_line(Vector2(396.0, sc_c.y), Vector2(496.0, sc_c.y), Color(0.56, 0.22, 0.07), 1.1, true)
		draw_line(Vector2(sc_c.x, 20.0), Vector2(sc_c.x, 168.0), Color(0.56, 0.22, 0.07), 1.1, true)
		var schem_col: Color = Color(1.0, 0.64, 0.22) if owner_hud._hull_f > 0.35 else ruby_hi
		_draw_wireframe_silhouette(sc_c, 1.12, 1.24, schem_col, amb_hi, "ghost")
		var sweep_a: float = fmod(t * 1.4, TAU)
		_draw_ellipse_arc(sc_c, 22.0, 22.0, sweep_a, sweep_a + PI * 1.35, 18, amb_hi, 2.0)
		draw_string(font, Vector2(394.0, 26.0), "VCX-100", HORIZONTAL_ALIGNMENT_CENTER, 104, 11, amb_hi)

		# 8. G_COPILOT_SHD_DIAL (260..404, 184..328): Right Inner Upper Large Round Shield/Boost Gauge
		var rsh_c := Vector2(332.0, 256.0)
		_draw_ellipse_fill(rsh_c, 70.0, 70.0, 32, Color(0.08, 0.07, 0.05))
		_draw_seg_shield_ring(rsh_c, 62.0, 62.0, owner_hud._shield_f, em_hi if owner_hud._shield_f > 0.25 else ruby_hi, gr, 7.0)
		_draw_seg_shield_ring(rsh_c, 46.0, 46.0, 1.0 if owner_hud._boosting else owner_hud._boost_f, amb, gr, 4.5)
		draw_string(font, Vector2(286.0, 252.0), "%d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 92, 22, crm)
		draw_string(font, Vector2(292.0, 274.0), "SHIELD", HORIZONTAL_ALIGNMENT_CENTER, 80, 11, em_hi)

		# 9. G_COPILOT_WPN_DIAL (412..504, 184..276): Right Inner Lower Round Weapon/Turret Dial
		_draw_analog_dial_val(Vector2(458.0, 230.0), 42.0, owner_hud._heat_f, heat_col, "WPN", "OVH" if owner_hud._overheated else ("%d%%" % heat_pct), font, crm)

		# 10. G_COPILOT_KEYS (260..504, 336..412): 3 Live Ability Cooldown Tiles + Illuminated Desk Switches
		_draw_screen_box(260.0, 336.0, 504.0, 412.0, bg_p, amb_dim, amb, 5.0)
		_draw_ability_tiles(266.0, 342.0, 232.0, 40.0, font, 11, 5.0)
		for ck in range(10):
			var ckx: float = 268.0 + float(ck) * 23.0
			var ckc: Color = crm if ck % 2 == 0 else amb
			draw_rect(Rect2(ckx, 388.0, 17.0, 16.0), ckc, true)

		# 11. G_SIDE_STATUS (260..504, 420..504): Port & Starboard Bulkhead Corellian Diagnostics
		_draw_screen_box(260.0, 420.0, 504.0, 504.0, bg_p, amb_dim, blu_hi, 6.0)
		_draw_screen_box(268.0, 428.0, 376.0, 496.0, Color(0.04, 0.08, 0.14), blu_hi, crm, 4.0, 14.0)
		draw_string(font, Vector2(274.0, 446.0), "HYPERDRV", HORIZONTAL_ALIGNMENT_LEFT, 96, 10, blu_hi)
		_draw_seg_hbar(274.0, 456.0, 94.0, 12.0, 6, owner_hud._boost_f, blu_hi, gr)
		_draw_seg_hbar(274.0, 474.0, 94.0, 12.0, 6, owner_hud._shield_f, em_hi, gr)
		_draw_screen_box(384.0, 428.0, 496.0, 496.0, Color(0.12, 0.06, 0.03), amb_dim, amb, 4.0)
		for sri in range(3):
			for sci in range(4):
				var sc_on: bool = ((sri + sci + int(t * 2.0)) % 3) != 0
				draw_rect(Rect2(392.0 + float(sci) * 24.0, 438.0 + float(sri) * 18.0, 18.0, 12.0),
					amb if sc_on else crm, true)

	# =========================================================================
	# NATIVE 13: ewing_native (ewing.glb) - Ahsoka New Republic E-Wing Escort
	# Exact 7-screen 512x512 atlas matching tools/build_ewing_cockpit_v0254.py
	# =========================================================================
	func _draw_ewing_native(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var amb := Color(1.0, 0.76, 0.46)
		var ora := Color(0.95, 0.45, 0.18)
		var crm := Color(0.98, 0.94, 0.88)
		var blu_bg := Color(0.07, 0.24, 0.78)
		var cyn := Color(0.48, 0.84, 1.0)
		var grn := Color(0.30, 0.92, 0.46)
		var red := Color(0.94, 0.24, 0.16)
		var vio := Color(0.56, 0.46, 0.98)
		var gr := Color(0.14, 0.16, 0.18)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, Color(0.03, 0.04, 0.05), Color(0.02, 0.025, 0.03))

		# 1. E_TOP_GLARE (8..292, 8..96): 4 horizontal orange LED bars + NR flanking telemetry
		draw_rect(Rect2(8.0, 8.0, 284.0, 88.0), Color(0.04, 0.03, 0.03), true)
		draw_rect(Rect2(8.0, 8.0, 284.0, 88.0), Color(0.24, 0.18, 0.14), false, 2.0)
		var row_fracs: Array[float] = [owner_hud._speed_f, owner_hud._shield_f, owner_hud._hull_f, owner_hud._boost_f]
		for ri in range(4):
			var ry: float = 20.0 + float(ri) * 18.0
			var lit_n: int = clampi(roundi(row_fracs[ri] * 12.0), 1, 12)
			for ci in range(12):
				var rx: float = 56.0 + float(ci) * 15.0
				var c: Color = (ora if ci < 9 else amb) if ci < lit_n else Color(0.18, 0.08, 0.05)
				draw_rect(Rect2(rx, ry, 11.0, 10.0), c, true)
		draw_string(font, Vector2(14.0, 42.0), "E7", HORIZONTAL_ALIGNMENT_LEFT, 38, 15, cyn)
		draw_string(font, Vector2(14.0, 72.0), "NR", HORIZONTAL_ALIGNMENT_LEFT, 38, 15, Color(0.26, 0.56, 1.0))
		draw_string(font, Vector2(242.0, 42.0), "%02d" % mini(99, shd_pct), HORIZONTAL_ALIGNMENT_RIGHT, 42, 15, grn if owner_hud._shield_f > 0.25 else red)
		draw_string(font, Vector2(242.0, 72.0), "%02d" % mini(99, spd_pct), HORIZONTAL_ALIGNMENT_RIGHT, 42, 15, grn)

		# 2. E_TOP_BARS (304..504, 8..108): Dual horizontal green-yellow-red segmented bar meters
		draw_rect(Rect2(304.0, 8.0, 200.0, 100.0), Color(0.05, 0.06, 0.07), true)
		draw_rect(Rect2(304.0, 8.0, 200.0, 100.0), Color(0.32, 0.35, 0.38), false, 2.0)
		var bar_vals: Array[float] = [maxf(0.14, owner_hud._shield_f), maxf(0.12, 1.0 - owner_hud._heat_f * 0.85)]
		for bi in range(2):
			var by: float = 18.0 + float(bi) * 46.0
			draw_rect(Rect2(312.0, by, 184.0, 32.0), Color(0.06, 0.07, 0.08), true)
			draw_rect(Rect2(312.0, by, 184.0, 32.0), Color(0.38, 0.42, 0.46), false, 1.6)
			var lit_seg: int = clampi(roundi(bar_vals[bi] * 14.0), 0, 14)
			for si in range(14):
				var sx: float = 318.0 + float(si) * 12.2
				var seg_c: Color = red if si < 3 else (Color(0.95, 0.68, 0.18) if si < 6 else grn)
				if si >= lit_seg:
					seg_c = Color(0.11, 0.13, 0.12)
				draw_rect(Rect2(sx, by + 6.0, 9.2, 20.0), seg_c, true)

		# 3. E_GYRO_ROUND (8..176, 112..280): Protruding round white/emerald gyro & radar compass
		var gc := Vector2(92.0, 196.0)
		_draw_ellipse_fill(gc, 82.0, 82.0, 32, Color(0.05, 0.07, 0.09))
		_draw_ellipse_arc(gc, 76.0, 76.0, 0.0, TAU, 32, crm, 4.5)
		_draw_seg_shield_ring(gc, 64.0, 64.0, owner_hud._shield_f, crm if owner_hud._shield_f > 0.25 else red, gr, 5.5)
		_draw_radar_scope(gc, 48.0, 48.0, grn, crm)

		# 4. E_BLUE_SCHEM (8..196, 296..456): Vivid cobalt-blue screen w/ crisp E-Wing wireframe!
		draw_rect(Rect2(8.0, 296.0, 188.0, 160.0), blu_bg, true)
		draw_rect(Rect2(8.0, 296.0, 188.0, 160.0), Color(0.42, 0.68, 1.0), false, 2.5)
		var ew_c := Vector2(102.0, 378.0)
		var ew_col: Color = Color(0.58, 1.0, 0.66) if owner_hud._hull_f > 0.35 else red
		_draw_wireframe_silhouette(ew_c, 1.48, 1.38, ew_col, crm, "ewing")
		draw_string(font, Vector2(16.0, 316.0), "E-WING MK-II", HORIZONTAL_ALIGNMENT_LEFT, 168, 11, crm)
		draw_string(font, Vector2(16.0, 446.0), "SHD %3d%%  HUL %3d%%" % [shd_pct, hul_pct], HORIZONTAL_ALIGNMENT_LEFT, 174, 11, ew_col)

		# 5. E_MID_COL (180..208, 112..288): Vertical column of 3 glowing violet arrow keys + 3 ability pips
		draw_rect(Rect2(180.0, 112.0, 28.0, 176.0), Color(0.05, 0.05, 0.08), true)
		var arrows: Array[String] = ["^", "O", "v"]
		for vi in range(3):
			var vy: float = 118.0 + float(vi) * 30.0
			draw_rect(Rect2(183.0, vy, 22.0, 24.0), vio, true)
			draw_rect(Rect2(183.0, vy, 22.0, 24.0), crm, false, 1.5)
			draw_string(font, Vector2(183.0, vy + 17.0), arrows[vi], HORIZONTAL_ALIGNMENT_CENTER, 22, 12, crm)
		for ai in range(3):
			var ay: float = 212.0 + float(ai) * 24.0
			var rdy: bool = owner_hud._cds[ai] <= 0.05
			draw_rect(Rect2(183.0, ay, 22.0, 18.0), grn if rdy else Color(0.24, 0.16, 0.10), true)
			draw_rect(Rect2(183.0, ay, 22.0, 18.0), crm if rdy else amb, false, 1.4)

		# 6. E_MAIN_SQUARE (212..500, 168..456): Huge iconic Ahsoka orange/cream geometric flight computer!
		draw_rect(Rect2(212.0, 168.0, 288.0, 288.0), Color(0.06, 0.04, 0.035), true)
		draw_rect(Rect2(212.0, 168.0, 288.0, 288.0), Color(0.58, 0.62, 0.66), false, 3.0)
		# Right graduated speed/altitude ruler inside square display
		draw_rect(Rect2(478.0, 184.0, 12.0, 244.0), Color(0.14, 0.11, 0.09), true)
		var spd_ticks: int = clampi(roundi(owner_hud._speed_f * 16.0), 1, 16)
		for ti in range(16):
			var ty: float = 414.0 - float(ti) * 14.0
			draw_rect(Rect2(480.0, ty, 8.0, 7.0), crm if ti < spd_ticks else Color(0.26, 0.22, 0.18), true)
		# Upper iconic glowing cream trapezoid + lock/status header bar
		var trap := PackedVector2Array([
			Vector2(304.0, 186.0), Vector2(360.0, 186.0), Vector2(374.0, 216.0), Vector2(290.0, 216.0)
		])
		draw_colored_polygon(trap, red if (owner_hud._lock_progress > 0.7 or not amsg.is_empty()) else crm)
		var bar_col: Color = red if owner_hud._overheated else amb
		draw_rect(Rect2(272.0, 228.0, 120.0, 36.0), bar_col, true)
		draw_string(font, Vector2(272.0, 252.0), amsg.left(10) if not amsg.is_empty() else ("SPD %3d%%" % spd_pct), HORIZONTAL_ALIGNMENT_CENTER, 120, 14, Color(0.06, 0.04, 0.03))
		# Twin vertical glowing cream/orange ovals (Shield & Hull orbs!)
		_draw_ellipse_fill(Vector2(280.0, 326.0), 24.0, 42.0, 24, ora if owner_hud._shield_f > 0.25 else red)
		_draw_ellipse_arc(Vector2(280.0, 326.0), 24.0, 42.0, 0.0, TAU, 24, crm, 2.0)
		draw_string(font, Vector2(256.0, 332.0), "%d" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 14, Color(0.06, 0.04, 0.03))
		_draw_ellipse_fill(Vector2(338.0, 326.0), 24.0, 42.0, 24, amb if owner_hud._hull_f > 0.35 else red)
		_draw_ellipse_arc(Vector2(338.0, 326.0), 24.0, 42.0, 0.0, TAU, 24, crm, 2.0)
		draw_string(font, Vector2(314.0, 332.0), "%d" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 14, Color(0.06, 0.04, 0.03))
		# Right-side crisp cream/amber geometric telemetry blocks + 3 Ability labels
		for gri in range(3):
			var ab_rdy: bool = owner_hud._cds[gri] <= 0.05
			var ab_lbl: String = str((owner_hud._ability_specs[gri] as Dictionary).get("label", "SYS")).left(3) if gri < owner_hud._ability_specs.size() else "SYS"
			var by_m: float = 286.0 + float(gri) * 32.0
			draw_rect(Rect2(378.0, by_m, 44.0, 24.0), crm if ab_rdy else Color(0.32, 0.22, 0.14), true)
			draw_string(font, Vector2(378.0, by_m + 17.0), ab_lbl, HORIZONTAL_ALIGNMENT_CENTER, 44, 11, Color(0.06, 0.04, 0.03))
			draw_rect(Rect2(430.0, by_m, 34.0, 24.0), amb if (gri == 0 and owner_hud._shield_f > 0.2) or (gri == 1 and not owner_hud._overheated) or (gri == 2 and owner_hud._enemy_count > 0) else gr, true)
		# Bottom tactical footer strip
		draw_string(font, Vector2(224.0, 442.0), "NR-E7 | %s | TGT %02d" % [owner_hud._fire_link.left(5), owner_hud._enemy_count], HORIZONTAL_ALIGNMENT_LEFT, 246, 12, amb)

		# 7. E_SIDE_STRIPS (8..504, 464..504): Iconic lower side-rail illuminated LED strips!
		draw_rect(Rect2(8.0, 464.0, 496.0, 40.0), Color(0.04, 0.04, 0.05), true)
		var scols: Array[Color] = [red, ora, Color(1.0, 0.88, 0.36), grn, grn, cyn, Color(0.22, 0.50, 1.0), vio, crm, ora, grn, red]
		var shift_i: int = int(t * 2.0) % 12
		for si in range(24):
			var sx: float = 14.0 + float(si) * 20.4
			var c_st: Color = scols[(si + shift_i) % scols.size()]
			draw_rect(Rect2(sx, 470.0, 15.0, 28.0), c_st, true)

	# =========================================================================
	# NATIVE 14: lambda_native (lambda.glb) - Sienar Lambda T-4a / Nu / CIS Shuttle
	# Exact 7-screen 512x512 atlas matching tools/build_lambda_cockpit_v0254.py
	# =========================================================================
	func _draw_lambda_native(font: Font) -> void:
		var th: Dictionary = _th()
		var tid: String = str(th.get("id", "ot_empire_shuttle"))
		var is_rep: bool = (tid == "pt_republic") or (tid == "pt_republic_gunship")
		var is_cis: bool = (tid == "pt_cis")
		var t: float = owner_hud._anim_time
		var ink: Color = Color(0.36, 0.82, 0.98) if is_rep else (Color(0.95, 0.50, 0.16) if is_cis else Color(0.96, 0.24, 0.14))
		var ink_hi: Color = Color(0.72, 0.94, 1.0) if is_rep else (Color(1.0, 0.74, 0.36) if is_cis else Color(1.0, 0.44, 0.28))
		var ink_dim: Color = Color(0.12, 0.30, 0.44) if is_rep else (Color(0.40, 0.18, 0.06) if is_cis else Color(0.38, 0.08, 0.06))
		var bg_s: Color = Color(0.012, 0.022, 0.036) if is_rep else (Color(0.024, 0.014, 0.008) if is_cis else Color(0.026, 0.008, 0.009))
		var wht := Color(0.94, 0.96, 0.99)
		var amb := Color(1.0, 0.68, 0.22)
		var blu := Color(0.24, 0.56, 1.0)
		var al_c := Color(1.0, 0.18, 0.12)
		var gr := Color(0.14, 0.10, 0.11) if not is_rep else Color(0.08, 0.16, 0.24)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var bst_pct: int = roundi(owner_hud._boost_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, Color(0.014, 0.012, 0.014), Color(0.022, 0.014, 0.016))

		# 1. L_CENTER_MAIN (8..504, 8..132): Iconic Jedi: Survivor 3-bay tactical display + white 3D globe!
		_draw_screen_box(8.0, 8.0, 504.0, 132.0, bg_s, ink_dim, ink, 7.0)
		# Vertical bay dividers
		draw_line(Vector2(190.0, 14.0), Vector2(190.0, 126.0), ink_dim, 1.5)
		draw_line(Vector2(322.0, 14.0), Vector2(322.0, 126.0), ink_dim, 1.5)

		# Left bay: Circular shield/lock dial + stacked horizontal telemetry bars
		var lc_dial := Vector2(58.0, 72.0)
		_draw_ellipse_fill(lc_dial, 36.0, 36.0, 28, Color(bg_s.r * 0.7, bg_s.g * 0.7, bg_s.b * 0.7))
		_draw_ellipse_arc(lc_dial, 35.0, 35.0, 0.0, TAU, 28, ink_dim, 1.5)
		var ring_frac: float = owner_hud._lock_progress if owner_hud._lock_progress > 0.05 else owner_hud._shield_f
		var ring_col: Color = al_c if owner_hud._lock_progress >= 0.95 else (amb if owner_hud._lock_progress > 0.05 else ink_hi)
		_draw_seg_shield_ring(lc_dial, 31.0, 31.0, ring_frac, ring_col, gr, 4.5)
		var ang_sw: float = fmod(t * 1.9, TAU)
		draw_line(lc_dial, lc_dial + Vector2(cos(ang_sw) * 24.0, sin(ang_sw) * 24.0), wht, 1.6, true)
		_draw_ellipse_arc(lc_dial, 14.0, 14.0, 0.0, TAU, 16, ink, 1.2)
		draw_string(font, Vector2(20.0, 26.0), "LOCK" if owner_hud._lock_progress > 0.05 else "SHLD", HORIZONTAL_ALIGNMENT_CENTER, 76, 10, wht)
		draw_string(font, Vector2(20.0, 122.0), "%d%%" % roundi(ring_frac * 100.0), HORIZONTAL_ALIGNMENT_CENTER, 76, 11, ring_col)

		draw_string(font, Vector2(102.0, 29.0), "SPD %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 82, 11, wht if owner_hud._boosting else ink_hi)
		_draw_seg_hbar(102.0, 36.0, 80.0, 10.0, 8, owner_hud._speed_f, ink_hi, gr)
		draw_string(font, Vector2(102.0, 62.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 82, 10, ink)
		_draw_seg_hbar(102.0, 68.0, 80.0, 10.0, 8, owner_hud._hull_f, ink if owner_hud._hull_f > 0.35 else al_c, gr)
		draw_string(font, Vector2(102.0, 94.0), "WPN %3d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 82, 10, amb if owner_hud._overheated else ink)
		_draw_seg_hbar(102.0, 100.0, 80.0, 10.0, 8, owner_hud._heat_f, al_c if owner_hud._overheated else amb, gr)

		# Center bay: Crisp rotating white 3D wireframe planetary globe (signature Jedi: Survivor focal point!)
		var gc := Vector2(256.0, 70.0)
		var gr_r: float = 40.0
		_draw_ellipse_fill(gc, gr_r + 2.0, gr_r + 2.0, 32, Color(0.02, 0.015, 0.02))
		_draw_ellipse_arc(gc, gr_r, gr_r, 0.0, TAU, 36, wht, 1.9)
		# Latitude rings
		for lat_i in [-0.62, -0.30, 0.0, 0.30, 0.62]:
			var ly: float = gc.y + float(lat_i) * gr_r
			var lrx: float = sqrt(maxf(0.05, 1.0 - float(lat_i) * float(lat_i))) * gr_r
			draw_line(Vector2(gc.x - lrx, ly), Vector2(gc.x + lrx, ly), Color(wht.r, wht.g, wht.b, 0.52), 1.0, true)
		# Rotating meridian ellipses
		for mer_i in range(4):
			var ma: float = fmod(t * 0.48 + float(mer_i) * (PI * 0.25), PI)
			var mrx: float = maxf(2.0, absf(cos(ma)) * gr_r)
			_draw_ellipse_arc(gc, mrx, gr_r, 0.0, TAU, 24, Color(wht.r, wht.g, wht.b, 0.56), 1.0)
		# Inclined orbital ring + blinking navigation beacon
		draw_line(gc + Vector2(-gr_r * 1.18, gr_r * 0.36), gc + Vector2(gr_r * 1.18, -gr_r * 0.36), ink_hi, 1.3, true)
		var orb_p := gc + Vector2(cos(t * 1.6) * gr_r * 0.92, sin(t * 1.6) * gr_r * 0.28)
		draw_circle(orb_p, 2.8, ink_hi)
		# Flanking bracket ticks
		draw_line(Vector2(202.0, 24.0), Vector2(210.0, 24.0), ink, 1.5)
		draw_line(Vector2(202.0, 24.0), Vector2(202.0, 116.0), ink, 1.5)
		draw_line(Vector2(202.0, 116.0), Vector2(210.0, 116.0), ink, 1.5)
		draw_line(Vector2(302.0, 24.0), Vector2(310.0, 24.0), ink, 1.5)
		draw_line(Vector2(310.0, 24.0), Vector2(310.0, 116.0), ink, 1.5)
		draw_line(Vector2(302.0, 116.0), Vector2(310.0, 116.0), ink, 1.5)

		# Right bay: Stepped crimson spectrum telemetry graph + alert/link tactical readout
		for row_s in range(6):
			var sy_b: float = 20.0 + float(row_s) * 12.0
			var wave_v: float = clampf(0.28 + 0.52 * owner_hud._speed_f + 0.22 * sin(t * 2.4 + float(row_s) * 1.1), 0.12, 1.0)
			if row_s == 0:
				wave_v = owner_hud._shield_f
			elif row_s == 1:
				wave_v = owner_hud._hull_f
			elif row_s == 2:
				wave_v = owner_hud._boost_f
			_draw_seg_hbar(332.0, sy_b, 160.0, 8.0, 12, wave_v, ink_hi if row_s % 2 == 0 else ink, gr)
		draw_rect(Rect2(332.0, 96.0, 160.0, 26.0), Color(ink.r * 0.22, ink.g * 0.14, ink.b * 0.12, 0.92), true)
		draw_rect(Rect2(332.0, 96.0, 160.0, 26.0), al_c if not amsg.is_empty() else ink_hi, false, 1.4)
		var ctr_msg: String = amsg.left(14) if not amsg.is_empty() else ("%s | TGT %02d" % [owner_hud._fire_link.left(5), owner_hud._enemy_count])
		draw_string(font, Vector2(334.0, 114.0), ctr_msg, HORIZONTAL_ALIGNMENT_CENTER, 156, 12, wht)

		# 2. L_LEFT_MFD (8..248, 142..266): Left cantilevered tactical schematic & shield/hull display
		_draw_screen_box(8.0, 142.0, 248.0, 266.0, bg_s, ink_dim, ink, 6.0)
		var sh_c := Vector2(72.0, 206.0)
		_draw_ellipse_fill(sh_c, 50.0, 50.0, 28, Color(bg_s.r * 0.8, bg_s.g * 0.8, bg_s.b * 0.8))
		draw_line(Vector2(20.0, sh_c.y), Vector2(124.0, sh_c.y), ink_dim, 1.0)
		draw_line(Vector2(sh_c.x, 154.0), Vector2(sh_c.x, 258.0), ink_dim, 1.0)
		_draw_seg_shield_ring(sh_c, 47.0, 47.0, owner_hud._shield_f, ink_hi if owner_hud._shield_f > 0.22 else al_c, gr, 4.6)
		_draw_wireframe_silhouette(sh_c, 0.86, 0.90, wht if owner_hud._hull_f > 0.35 else al_c, ink_hi, "shuttle")
		var sh_lbl: String = owner_hud._ship_label.to_upper().left(12)
		draw_string(font, Vector2(132.0, 162.0), sh_lbl, HORIZONTAL_ALIGNMENT_LEFT, 110, 11, wht)
		draw_line(Vector2(132.0, 168.0), Vector2(238.0, 168.0), ink_dim, 1.0)
		draw_string(font, Vector2(132.0, 184.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 106, 11, ink_hi)
		_draw_seg_hbar(132.0, 190.0, 106.0, 10.0, 8, owner_hud._shield_f, ink_hi, gr)
		draw_string(font, Vector2(132.0, 215.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 106, 11, wht if owner_hud._hull_f > 0.35 else al_c)
		_draw_seg_hbar(132.0, 221.0, 106.0, 10.0, 8, owner_hud._hull_f, ink if owner_hud._hull_f > 0.35 else al_c, gr)
		var l_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(132.0, 252.0), l_alt.left(12), HORIZONTAL_ALIGNMENT_LEFT, 106, 11, amb if is_cis else ink)

		# 3. L_RIGHT_MFD (264..504, 142..266): Right cantilevered tactical heading radar & 3-ability stack
		_draw_screen_box(264.0, 142.0, 504.0, 266.0, bg_s, ink_dim, ink, 6.0)
		_draw_radar_scope(Vector2(328.0, 204.0), 48.0, 48.0, ink, ink_hi)
		for ab_i in range(3):
			var ab_y: float = 152.0 + float(ab_i) * 34.0
			var ab_cd: float = owner_hud._cds[ab_i]
			var ab_rdy: bool = ab_cd <= 0.05
			var ab_code: String = CockpitDiegeticHUD._short_ability_code(str((owner_hud._ability_specs[ab_i] as Dictionary).get("label", "SYS"))) if ab_i < owner_hud._ability_specs.size() else "SYS"
			var ab_fill := Color(ink.r * 0.34, ink.g * 0.24, ink.b * 0.20, 0.92) if ab_rdy else Color(0.05, 0.03, 0.03, 0.92)
			draw_rect(Rect2(388.0, ab_y, 98.0, 28.0), ab_fill, true)
			draw_rect(Rect2(388.0, ab_y, 98.0, 28.0), ink_hi if ab_rdy else ink_dim, false, 1.4)
			draw_string(font, Vector2(394.0, ab_y + 19.0), ab_code, HORIZONTAL_ALIGNMENT_LEFT, 44, 12, wht if ab_rdy else ink_dim)
			var ab_st: String = "RDY" if ab_rdy else ("%ds" % ceili(ab_cd))
			draw_string(font, Vector2(434.0, ab_y + 19.0), ab_st, HORIZONTAL_ALIGNMENT_RIGHT, 46, 11, ink_hi if ab_rdy else amb)

		# 4. L_PEDESTAL_STRIP (8..248, 276..324): Lower center pedestal glowing digital telemetry bar
		_draw_screen_box(8.0, 276.0, 248.0, 324.0, bg_s, ink_dim, ink, 4.0)
		for pbi in range(12):
			var pbx: float = 16.0 + float(pbi) * 19.0
			var lit_pb: bool = pbi < clampi(roundi(owner_hud._speed_f * 12.0), 1, 12)
			draw_rect(Rect2(pbx, 283.0, 14.0, 12.0), ink_hi if lit_pb else ink_dim, true)
		draw_string(font, Vector2(14.0, 315.0), "SPD %03d | BST %03d | WPN %03d" % [spd_pct, bst_pct, heat_pct], HORIZONTAL_ALIGNMENT_CENTER, 228, 11, wht)

		# 5. L_TOP_STRIPS (264..504, 276..324): Upper thin horizontal wing annunciator strips
		_draw_screen_box(264.0, 276.0, 504.0, 324.0, Color(0.02, 0.02, 0.025), ink_dim, ink, 3.0)
		var ann_cols: Array[Color] = [wht, ink_hi, amb, blu, ink, wht, ink_hi, amb, ink, wht, blu, ink_hi]
		var ashift: int = int(t * 1.4) % ann_cols.size()
		for ai in range(12):
			var ax: float = 272.0 + float(ai) * 18.8
			var ac: Color = ann_cols[(ai + ashift) % ann_cols.size()]
			if ai == 0 and not amsg.is_empty():
				ac = al_c
			draw_rect(Rect2(ax, 284.0, 14.0, 32.0), ac, true)
			draw_rect(Rect2(ax, 284.0, 14.0, 32.0), Color(0.04, 0.04, 0.05), false, 1.2)

		# 6. L_OVERHEAD_HUD (8..504, 334..414): Overhead Mandalorian/ROTJ 3-bay Imperial avionics strip
		_draw_screen_box(8.0, 334.0, 504.0, 414.0, Color(0.02, 0.02, 0.025), ink_dim, wht, 5.0)
		for obi in range(3):
			var obx: float = 16.0 + float(obi) * 162.0
			draw_rect(Rect2(obx, 342.0, 154.0, 64.0), bg_s, true)
			draw_rect(Rect2(obx, 342.0, 154.0, 64.0), ink_dim, false, 1.4)
			for oc in range(6):
				var ocol: Color = wht if ((oc + obi) % 3 == 0) else (ink_hi if ((oc + int(t * 1.5)) % 4 == 0) else (amb if oc == 5 else blu))
				draw_rect(Rect2(obx + 10.0 + float(oc) * 23.0, 352.0, 17.0, 18.0), ocol, true)
			_draw_seg_hbar(obx + 10.0, 380.0, 134.0, 14.0, 10, owner_hud._shield_f if obi == 0 else (owner_hud._speed_f if obi == 1 else owner_hud._boost_f), ink if obi != 1 else wht, gr)

		# 7. L_SIDE_CONSOLES (8..504, 424..504): Sweeping port & starboard side-wall crimson oscilloscopes & grids
		_draw_screen_box(8.0, 424.0, 504.0, 504.0, bg_s, ink_dim, ink, 5.0)
		draw_line(Vector2(256.0, 430.0), Vector2(256.0, 498.0), ink_dim, 1.4)
		# Left half: animated tactical oscilloscope wave
		var wpts := PackedVector2Array()
		for wi in range(28):
			var wx: float = 18.0 + float(wi) * 8.4
			var wy: float = 464.0 + sin(t * 3.8 + float(wi) * 0.52) * (14.0 + 10.0 * owner_hud._speed_f) * cos(float(wi) * 0.14)
			wpts.append(Vector2(wx, wy))
		draw_line(Vector2(18.0, 464.0), Vector2(246.0, 464.0), ink_dim, 1.0)
		draw_polyline(wpts, ink_hi, 2.2, true)
		# Right half: illuminated Imperial auxiliary status matrix
		for sri in range(3):
			for sci in range(9):
				var smx: float = 268.0 + float(sci) * 25.0
				var smy: float = 434.0 + float(sri) * 21.0
				var s_on: bool = ((sri * 5 + sci + int(t * 2.0)) % 3) != 0
				var sc_c: Color = ink_hi if s_on else (blu if sci % 4 == 0 else ink_dim)
				draw_rect(Rect2(smx, smy, 18.0, 14.0), sc_c, true)

	# =========================================================================
	# NATIVE 15: v19_native (v19.glb) - Clone Wars Slayn & Korpil V-19 Torrent
	# Exact 9-screen circular rosette 512x512 atlas matching build_v19_cockpit_v0254.py
	# =========================================================================
	func _draw_v19_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_d := Color(0.022, 0.020, 0.014)
		var bg_p := Color(0.042, 0.036, 0.020)
		var gld := Color(0.92, 0.76, 0.34)
		var gld_hi := Color(1.0, 0.92, 0.64)
		var gld_dim := Color(0.38, 0.31, 0.14)
		var olv := Color(0.76, 0.74, 0.42)
		var crm := Color(0.96, 0.28, 0.18)
		var crm_hi := Color(1.0, 0.50, 0.30)
		var vio := Color(0.76, 0.46, 0.98)
		var vio_hi := Color(0.92, 0.72, 1.0)
		var gr := Color(0.14, 0.12, 0.08)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, bg_d, Color(0.032, 0.028, 0.018))

		# 1. V19_RING_UL (8..172, 8..136): Curved golden-cream segmented throttle/power fan gauge!
		_draw_screen_box(8.0, 8.0, 172.0, 136.0, bg_p, gld_dim, gld, 6.0)
		var lit_fan: int = clampi(roundi(owner_hud._speed_f * 9.0), 1, 9)
		for fi in range(9):
			var fy: float = 114.0 - float(fi) * 11.2
			var fw: float = 44.0 + float(fi) * 9.5
			var fx: float = 20.0 + (136.0 - fw) * 0.25
			var fc: Color = (gld_hi if owner_hud._boosting or fi >= 6 else gld) if fi < lit_fan else Color(0.14, 0.12, 0.07)
			draw_rect(Rect2(fx, fy, fw, 8.2), fc, true)
		draw_string(font, Vector2(18.0, 24.0), "THR %3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 140, 12, gld_hi)

		# 2. V19_TOP_CAP (184..328, 8..136): 12 o'clock pentagonal golden-olive capstone tactical readout!
		_draw_screen_box(184.0, 8.0, 328.0, 136.0, Color(0.07, 0.068, 0.034), gld_dim, olv, 6.0)
		draw_rect(Rect2(194.0, 18.0, 124.0, 26.0), Color(0.56, 0.54, 0.30, 0.85) if amsg.is_empty() else Color(0.75, 0.18, 0.12, 0.92), true)
		draw_string(font, Vector2(194.0, 36.0), amsg.left(10) if not amsg.is_empty() else "V-19 TORR", HORIZONTAL_ALIGNMENT_CENTER, 124, 13, Color(0.05, 0.05, 0.03) if amsg.is_empty() else gld_hi)
		var v_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(194.0, 66.0), v_alt.left(11), HORIZONTAL_ALIGNMENT_CENTER, 124, 13, gld_hi)
		_draw_seg_hbar(196.0, 82.0, 120.0, 14.0, 8, owner_hud._shield_f, gld, gr)
		_draw_seg_hbar(196.0, 104.0, 120.0, 14.0, 8, owner_hud._hull_f, olv if owner_hud._hull_f > 0.35 else crm, gr)

		# 3. V19_RING_UC (340..504, 8..136): Upper-center dual sub-window + crimson heat/lock bar!
		_draw_screen_box(340.0, 8.0, 504.0, 136.0, bg_p, gld_dim, gld, 6.0)
		draw_rect(Rect2(352.0, 24.0, 44.0, 44.0), Color(0.10, 0.08, 0.04), true)
		draw_rect(Rect2(352.0, 24.0, 44.0, 44.0), gld_hi, false, 2.0)
		draw_rect(Rect2(362.0, 34.0, 24.0, 24.0), gld if owner_hud._lock_progress < 0.5 else crm_hi, false, 1.8)
		draw_rect(Rect2(408.0, 24.0, 84.0, 24.0), crm if owner_hud._overheated or owner_hud._heat_f > 0.6 else crm_hi, true)
		draw_string(font, Vector2(408.0, 41.0), "OVHT!" if owner_hud._overheated else ("WPN %d%%" % heat_pct), HORIZONTAL_ALIGNMENT_CENTER, 84, 11, Color(0.06, 0.02, 0.02))
		_draw_seg_hbar(352.0, 82.0, 140.0, 16.0, 10, owner_hud._heat_f, crm_hi if owner_hud._heat_f > 0.5 else gld, gr)
		draw_string(font, Vector2(352.0, 120.0), "LINK: %s" % owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 140, 12, gld_hi)

		# 4. V19_RING_LL (8..156, 152..328): Lower-left golden Clone Wars telemetry readout!
		_draw_screen_box(8.0, 152.0, 156.0, 328.0, bg_p, gld_dim, gld, 6.0)
		draw_string(font, Vector2(18.0, 180.0), "SHD", HORIZONTAL_ALIGNMENT_LEFT, 50, 12, gld)
		draw_string(font, Vector2(68.0, 182.0), "%3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 76, 16, gld_hi if owner_hud._shield_f > 0.25 else crm)
		_draw_seg_hbar(18.0, 192.0, 126.0, 13.0, 8, owner_hud._shield_f, gld_hi, gr)
		draw_string(font, Vector2(18.0, 228.0), "HUL", HORIZONTAL_ALIGNMENT_LEFT, 50, 12, olv)
		draw_string(font, Vector2(68.0, 230.0), "%3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 76, 16, gld_hi if owner_hud._hull_f > 0.35 else crm)
		_draw_seg_hbar(18.0, 240.0, 126.0, 13.0, 8, owner_hud._hull_f, olv if owner_hud._hull_f > 0.35 else crm, gr)
		draw_line(Vector2(18.0, 268.0), Vector2(144.0, 268.0), gld_dim, 1.4)
		draw_string(font, Vector2(18.0, 294.0), "TGT %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 126, 16, crm_hi if owner_hud._enemy_count > 0 else gld_hi)
		draw_string(font, Vector2(18.0, 316.0), "BST %3d%%" % roundi(owner_hud._boost_f * 100.0), HORIZONTAL_ALIGNMENT_CENTER, 126, 12, gld)

		# 5. V19_CENTER_HUB (168..344, 152..328): Iconic circular center screen w/ violet 3D vector trajectory stack!
		var hc := Vector2(256.0, 240.0)
		_draw_ellipse_fill(hc, 86.0, 86.0, 36, Color(0.032, 0.028, 0.018))
		_draw_ellipse_arc(hc, 82.0, 82.0, 0.0, TAU, 36, gld, 2.2)
		_draw_ellipse_arc(hc, 74.0, 74.0, 0.0, TAU, 32, gld_dim, 1.0)
		# Left amber telemetry column inside center disc
		draw_string(font, Vector2(184.0, 212.0), "SPD %03d" % spd_pct, HORIZONTAL_ALIGNMENT_LEFT, 68, 12, gld_hi)
		draw_string(font, Vector2(184.0, 232.0), "SHD %03d" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 68, 11, gld)
		draw_string(font, Vector2(184.0, 250.0), "HUL %03d" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 68, 11, olv)
		draw_string(font, Vector2(184.0, 270.0), owner_hud._fire_link.left(5), HORIZONTAL_ALIGNMENT_LEFT, 68, 11, crm_hi)
		# Right signature Clone Wars violet interlocking 3D vector flight-corridor parallelograms!
		var v_drift: float = fmod(t * (0.85 + owner_hud._speed_f * 1.1), 1.0)
		for vi in range(4):
			var depth: float = fmod(float(vi) * 0.25 + v_drift, 1.0)
			var vx: float = 258.0 + depth * 28.0
			var vy: float = 192.0 + depth * 46.0
			var vw: float = 34.0 + depth * 12.0
			var vh: float = 26.0 + depth * 8.0
			var vc: Color = vio.lerp(vio_hi, depth)
			var poly := PackedVector2Array([
				Vector2(vx, vy),
				Vector2(vx + vw, vy - 10.0),
				Vector2(vx + vw - 6.0, vy + vh - 10.0),
				Vector2(vx - 6.0, vy + vh),
				Vector2(vx, vy),
			])
			draw_polyline(poly, vc, 1.7, true)
		# Connecting diagonal guide rays
		draw_line(Vector2(256.0, 192.0), Vector2(288.0, 240.0), Color(vio.r, vio.g, vio.b, 0.55), 1.1, true)
		draw_line(Vector2(292.0, 182.0), Vector2(326.0, 230.0), Color(vio.r, vio.g, vio.b, 0.55), 1.1, true)
		draw_string(font, Vector2(204.0, 304.0), "REP-V19", HORIZONTAL_ALIGNMENT_CENTER, 104, 11, gld_hi)

		# 6. V19_RING_UR (356..504, 152..328): Iconic circular crimson-red 3-spoke shield/lock emblem!
		_draw_screen_box(356.0, 152.0, 504.0, 328.0, bg_p, gld_dim, gld, 6.0)
		var uc := Vector2(430.0, 224.0)
		_draw_ellipse_fill(uc, 52.0, 52.0, 28, Color(0.05, 0.015, 0.012))
		_draw_seg_shield_ring(uc, 48.0, 48.0, owner_hud._shield_f, crm_hi if owner_hud._shield_f > 0.2 else crm, gr, 6.5)
		_draw_ellipse_arc(uc, 30.0, 30.0, 0.0, TAU, 24, crm, 2.6)
		var rot_s: float = t * (2.6 if owner_hud._lock_progress > 0.05 else 0.45)
		for sp in range(3):
			var sa: float = rot_s + float(sp) * (TAU / 3.0)
			draw_line(uc + Vector2(cos(sa) * 14.0, sin(sa) * 14.0), uc + Vector2(cos(sa) * 44.0, sin(sa) * 44.0), crm_hi, 3.6, true)
		draw_string(font, Vector2(364.0, 312.0), "LOCK %d%%" % roundi(owner_hud._lock_progress * 100.0) if owner_hud._lock_progress > 0.05 else ("SHLD %d%%" % shd_pct), HORIZONTAL_ALIGNMENT_CENTER, 132, 13, crm_hi)

		# 7. V19_RING_BOT (8..168, 344..504): Bottom 6 o'clock crimson-orange thruster & V-19 hull schematic!
		_draw_screen_box(8.0, 344.0, 168.0, 504.0, bg_p, gld_dim, crm, 6.0)
		var bc := Vector2(88.0, 418.0)
		_draw_ellipse_arc(bc, 50.0, 50.0, 0.0, TAU, 28, crm, 2.2)
		_draw_seg_shield_ring(bc, 42.0, 42.0, owner_hud._hull_f, crm_hi if owner_hud._hull_f > 0.35 else crm, gr, 5.0)
		_draw_wireframe_silhouette(bc, 0.72, 0.72, gld_hi if owner_hud._hull_f > 0.35 else crm, crm_hi, "delta")
		draw_string(font, Vector2(16.0, 492.0), "HULL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 144, 13, crm_hi)

		# 8. V19_RING_LR (180..344, 344..504): Lower-right golden circular tactical radar globe + ladder!
		_draw_screen_box(180.0, 344.0, 344.0, 504.0, bg_p, gld_dim, gld, 6.0)
		_draw_radar_scope(Vector2(246.0, 424.0), 54.0, 54.0, gld, gld_hi)
		var bst_steps: int = clampi(roundi((1.0 if owner_hud._boosting else owner_hud._boost_f) * 8.0), 1, 8)
		for bi in range(8):
			var by: float = 478.0 - float(bi) * 16.0
			draw_rect(Rect2(310.0, by, 24.0, 11.0), gld_hi if bi < bst_steps else gr, true)

		# 9. V19_SIDE_PODS (356..504, 344..504): Upper flanking outer pods (3 ability tiles) + lower side console strip!
		_draw_screen_box(356.0, 344.0, 504.0, 442.0, Color(0.06, 0.058, 0.028), gld_dim, olv, 4.0)
		for ai in range(3):
			var ay: float = 352.0 + float(ai) * 28.0
			var acd: float = owner_hud._cds[ai]
			var ardy: bool = acd <= 0.05
			var acode: String = CockpitDiegeticHUD._short_ability_code(str((owner_hud._ability_specs[ai] as Dictionary).get("label", "SYS"))) if ai < owner_hud._ability_specs.size() else "SYS"
			draw_rect(Rect2(364.0, ay, 132.0, 23.0), Color(0.46, 0.42, 0.20, 0.88) if ardy else Color(0.07, 0.06, 0.03), true)
			draw_rect(Rect2(364.0, ay, 132.0, 23.0), gld_hi if ardy else gld_dim, false, 1.3)
			draw_string(font, Vector2(370.0, ay + 16.0), acode, HORIZONTAL_ALIGNMENT_LEFT, 56, 12, Color(0.05, 0.05, 0.02) if ardy else gld_dim)
			draw_string(font, Vector2(430.0, ay + 16.0), "RDY" if ardy else ("%ds" % ceili(acd)), HORIZONTAL_ALIGNMENT_RIGHT, 60, 11, Color(0.05, 0.05, 0.02) if ardy else crm_hi)
		_draw_screen_box(356.0, 448.0, 504.0, 504.0, bg_d, gld_dim, gld, 3.0)
		var vcols: Array[Color] = [gld_hi, olv, crm, gld, gld_hi, vio, crm_hi, olv]
		for si in range(8):
			draw_rect(Rect2(362.0 + float(si) * 17.2, 456.0, 13.0, 38.0), vcols[(si + int(t * 1.5)) % vcols.size()], true)

	# =========================================================================
	# NATIVE 16: vwing_native (vwing.glb) - BF2 / Ep III Alpha-3 Nimbus V-Wing
	# Exact 8-screen 512x512 atlas matching tools/build_vwing_cockpit_v0254.py
	# =========================================================================
	func _draw_vwing_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_d := Color(0.016, 0.024, 0.020)
		var bg_p := Color(0.022, 0.036, 0.028)
		var em := Color(0.32, 0.86, 0.48)
		var em_hi := Color(0.60, 0.98, 0.72)
		var em_dim := Color(0.11, 0.32, 0.18)
		var gld := Color(0.96, 0.68, 0.22)
		var gld_hi := Color(1.0, 0.90, 0.50)
		var ora := Color(0.95, 0.42, 0.16)
		var cyn := Color(0.30, 0.84, 0.90)
		var red := Color(0.96, 0.24, 0.16)
		var wht := Color(0.94, 0.96, 0.92)
		var gr := Color(0.08, 0.14, 0.10)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var alert: Dictionary = _active_alert(t)
		var amsg: String = str(alert["msg"])

		_draw_bg_grid(512.0, 512.0, bg_d, Color(0.020, 0.032, 0.024))

		# 1. VW_CENTER_MAIN (8..328, 8..228): Iconic Battlefront II octagonal V-Wing tactical MFD!
		_draw_screen_box(8.0, 8.0, 328.0, 228.0, bg_p, em_dim, em, 8.0)
		# Left column: 4 emerald telemetry bars + tick ruler + V-Wing wireframe
		_draw_seg_hbar(18.0, 22.0, 82.0, 11.0, 6, owner_hud._speed_f, em_hi if owner_hud._boosting else em, gr)
		_draw_seg_hbar(18.0, 38.0, 82.0, 11.0, 6, owner_hud._boost_f, em, gr)
		_draw_seg_hbar(18.0, 54.0, 82.0, 11.0, 6, owner_hud._shield_f, cyn if owner_hud._shield_f > 0.25 else red, gr)
		_draw_seg_hbar(18.0, 70.0, 82.0, 11.0, 6, owner_hud._heat_f, red if owner_hud._overheated else gld, gr)
		draw_line(Vector2(18.0, 96.0), Vector2(100.0, 96.0), em_dim, 1.4)
		for rt in range(9):
			var rx: float = 20.0 + float(rt) * 9.8
			draw_line(Vector2(rx, 96.0), Vector2(rx, 103.0 if rt % 2 == 0 else 100.0), em, 1.2)
		_draw_wireframe_silhouette(Vector2(56.0, 162.0), 0.72, 0.72, gld_hi if owner_hud._hull_f > 0.35 else red, ora, "delta")
		draw_string(font, Vector2(16.0, 214.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_LEFT, 86, 11, gld_hi if owner_hud._hull_f > 0.35 else red)

		# Center hero: Iconic BF2 golden-orange concentric targeting/shield reticle + bright honeycomb core!
		var mc := Vector2(168.0, 122.0)
		_draw_ellipse_fill(mc, 62.0, 62.0, 36, Color(0.05, 0.032, 0.014))
		_draw_ellipse_arc(mc, 60.0, 60.0, 0.0, TAU, 36, ora, 2.2)
		var ring_v: float = owner_hud._lock_progress if owner_hud._lock_progress > 0.05 else owner_hud._shield_f
		_draw_seg_shield_ring(mc, 52.0, 52.0, ring_v, red if owner_hud._lock_progress > 0.85 else gld, gr, 6.2)
		_draw_ellipse_fill(mc, 34.0, 34.0, 28, Color(0.95, 0.78, 0.32, 0.22))
		_draw_ellipse_arc(mc, 34.0, 34.0, 0.0, TAU, 28, gld_hi, 2.0)
		# Crisp 7-hex golden honeycomb core inside center ring
		_draw_poly_ring(mc, 11.0, 11.0, 6, 0.0, gld_hi, 1.4, false)
		for hi in range(6):
			var ha: float = float(hi) * (TAU / 6.0) + t * 0.25
			_draw_poly_ring(mc + Vector2(cos(ha) * 19.0, sin(ha) * 19.0), 9.5, 9.5, 6, 0.0, gld, 1.1, false)
		# Compass crosshair notches
		for cn in range(4):
			var ca: float = float(cn) * (PI * 0.5)
			draw_line(mc + Vector2(cos(ca) * 56.0, sin(ca) * 56.0), mc + Vector2(cos(ca) * 65.0, sin(ca) * 65.0), gld_hi, 1.8)
		draw_string(font, Vector2(114.0, 214.0), amsg.left(12) if not amsg.is_empty() else ("SPD %3d%%" % spd_pct), HORIZONTAL_ALIGNMENT_CENTER, 108, 12, red if not amsg.is_empty() else gld_hi)

		# Right column: 6x4 golden status dot matrix + live emerald waveform + enemy target silhouette
		for mr in range(4):
			for mc_i in range(6):
				var mx: float = 240.0 + float(mc_i) * 12.5
				var my: float = 22.0 + float(mr) * 11.5
				var m_on: bool = ((mr * 3 + mc_i + int(t * 2.0)) % 3) != 0
				draw_rect(Rect2(mx, my, 8.5, 7.5), gld_hi if m_on else Color(0.24, 0.20, 0.09), true)
		draw_rect(Rect2(238.0, 76.0, 78.0, 36.0), Color(0.014, 0.04, 0.022), true)
		draw_rect(Rect2(238.0, 76.0, 78.0, 36.0), em_dim, false, 1.2)
		var wv_p := PackedVector2Array()
		for wi in range(14):
			var wx: float = 242.0 + float(wi) * 5.4
			var wy: float = 94.0 + sin(t * 4.5 + float(wi) * 0.72) * (6.0 + 7.0 * owner_hud._speed_f)
			wv_p.append(Vector2(wx, wy))
		draw_polyline(wv_p, em_hi, 1.8, true)
		_draw_wireframe_silhouette(Vector2(278.0, 162.0), 0.70, 0.70, red if owner_hud._enemy_count > 0 else gld, ora, "tie")
		draw_string(font, Vector2(236.0, 214.0), "TGT %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_RIGHT, 80, 11, red if owner_hud._enemy_count > 0 else em_hi)

		# 2. VW_FLANK_PIPS (340..388, 8..228): Vertical 5-pip illuminated status strips flanking MFD
		_draw_screen_box(340.0, 8.0, 388.0, 228.0, bg_d, em_dim, gld, 3.0)
		var fcols: Array[Color] = [
			red if not amsg.is_empty() else ora,
			gld_hi if owner_hud._speed_f > 0.55 else gld,
			cyn if owner_hud._shield_f > 0.25 else red,
			em_hi if not owner_hud._overheated else red,
			wht if owner_hud._boosting else gld,
		]
		for fp in range(5):
			var fy: float = 18.0 + float(fp) * 41.0
			draw_rect(Rect2(348.0, fy, 32.0, 32.0), fcols[fp], true)
			draw_rect(Rect2(348.0, fy, 32.0, 32.0), Color(0.05, 0.05, 0.05), false, 1.6)

		# 3. VW_LEFT_AUX (396..504, 8..116): Lower-left circular teal/amber shield/power dial
		var la_c := Vector2(450.0, 62.0)
		_draw_ellipse_fill(la_c, 52.0, 52.0, 28, Color(0.015, 0.042, 0.046))
		_draw_seg_shield_ring(la_c, 46.0, 46.0, owner_hud._shield_f, cyn if owner_hud._shield_f > 0.22 else red, gr, 6.0)
		_draw_ellipse_arc(la_c, 30.0, 30.0, 0.0, TAU, 24, em_dim, 1.4)
		draw_string(font, Vector2(406.0, 60.0), "%d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 88, 17, wht)
		draw_string(font, Vector2(406.0, 78.0), "SHLD", HORIZONTAL_ALIGNMENT_CENTER, 88, 10, cyn)

		# 4. VW_OVERHEAD_L (396..504, 124..232): Left overhead hanging A-pillar circular attitude reticle pod
		var ol_c := Vector2(450.0, 178.0)
		_draw_ellipse_fill(ol_c, 52.0, 52.0, 28, Color(0.016, 0.044, 0.026))
		_draw_ellipse_arc(ol_c, 48.0, 48.0, 0.0, TAU, 28, em, 2.2)
		_draw_ellipse_arc(ol_c, 30.0, 30.0, 0.0, TAU, 24, gld, 1.4)
		draw_line(ol_c + Vector2(-42.0, 0.0), ol_c + Vector2(42.0, 0.0), em, 1.6, true)
		draw_line(ol_c + Vector2(0.0, -42.0), ol_c + Vector2(0.0, 42.0), em_dim, 1.2, true)
		var tri_ol := PackedVector2Array([ol_c + Vector2(0.0, -14.0), ol_c + Vector2(14.0, 10.0), ol_c + Vector2(-14.0, 10.0), ol_c + Vector2(0.0, -14.0)])
		draw_polyline(tri_ol, gld_hi, 2.2, true)

		# 5. VW_LEFT_RADAR (8..148, 240..380): Upper-left circular emerald/amber live radar sweep dial
		var lr_c := Vector2(78.0, 310.0)
		_draw_ellipse_fill(lr_c, 68.0, 68.0, 32, Color(0.014, 0.036, 0.020))
		_draw_radar_scope(lr_c, 64.0, 64.0, em, gld)

		# 6. VW_RIGHT_GYRO (160..300, 240..380): Upper-right circular emerald/gold horizon & thrust vector dial
		var rg_c := Vector2(230.0, 310.0)
		_draw_ellipse_fill(rg_c, 68.0, 68.0, 32, Color(0.014, 0.036, 0.022))
		_draw_ellipse_arc(rg_c, 64.0, 64.0, 0.0, TAU, 32, em, 2.2)
		_draw_seg_shield_ring(rg_c, 55.0, 55.0, owner_hud._speed_f, gld_hi if owner_hud._boosting else em_hi, gr, 5.0)
		draw_line(rg_c + Vector2(-46.0, 0.0), rg_c + Vector2(46.0, 0.0), em, 1.4, true)
		var gy_tri := PackedVector2Array([rg_c + Vector2(0.0, -28.0), rg_c + Vector2(20.0, 18.0), rg_c + Vector2(0.0, 10.0), rg_c + Vector2(-20.0, 18.0), rg_c + Vector2(0.0, -28.0)])
		draw_polyline(gy_tri, gld_hi, 2.2, true)
		draw_string(font, Vector2(180.0, 356.0), "SPD %d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 100, 12, gld_hi)

		# 7. VW_OVERHEAD_R (396..504, 244..352): Right overhead hanging A-pillar circular vector compass pod
		var or_c := Vector2(450.0, 298.0)
		_draw_ellipse_fill(or_c, 52.0, 52.0, 28, Color(0.016, 0.044, 0.026))
		_draw_ellipse_arc(or_c, 48.0, 48.0, 0.0, TAU, 28, gld, 2.2)
		for ti in range(12):
			var ta: float = float(ti) * (TAU / 12.0) + t * 0.4
			draw_line(or_c + Vector2(cos(ta) * 34.0, sin(ta) * 34.0), or_c + Vector2(cos(ta) * 45.0, sin(ta) * 45.0), gld_hi if ti % 3 == 0 else em, 1.8)
		_draw_ellipse_arc(or_c, 22.0, 22.0, 0.0, TAU, 20, em_hi, 1.6)
		draw_string(font, Vector2(414.0, 303.0), owner_hud._fire_link.left(4), HORIZONTAL_ALIGNMENT_CENTER, 72, 11, gld_hi)

		# 8. VW_SIDE_CONSOLES (8..504, 392..504): Angled port & starboard side-console tactical strips
		_draw_screen_box(8.0, 392.0, 504.0, 504.0, bg_p, em_dim, em, 5.0)
		_draw_ability_tiles(18.0, 404.0, 228.0, 88.0, font, 14, 6.0)
		draw_line(Vector2(256.0, 402.0), Vector2(256.0, 494.0), em_dim, 1.4)
		var vw_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(268.0, 424.0), "ALPHA-3 V-WING | %s" % vw_alt.left(10), HORIZONTAL_ALIGNMENT_LEFT, 224, 12, gld_hi)
		_draw_seg_hbar(268.0, 438.0, 220.0, 16.0, 12, owner_hud._heat_f, red if owner_hud._overheated else gld, gr)
		draw_string(font, Vector2(268.0, 482.0), "WPN %3d%% | LINK %s" % [heat_pct, owner_hud._fire_link.left(5)], HORIZONTAL_ALIGNMENT_LEFT, 224, 12, em_hi)

	# =========================================================================
	# NATIVE 17: gauntlet_native (gauntlet.glb) - The Mandalorian S3 Kom'rk-class
	# Bo-Katan Kryze Gauntlet Fighter 8-region 512x512 atlas
	# Exact HUD_RECTS matching tools/build_gauntlet_cockpit_v0255.py
	# =========================================================================
	func _draw_gauntlet_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_d := Color(0.014, 0.022, 0.032)
		var bg_p := Color(0.020, 0.034, 0.048)
		var amb := Color(0.96, 0.58, 0.16)
		var amb_hi := Color(1.0, 0.84, 0.42)
		var amb_dim := Color(0.36, 0.20, 0.06)
		var neon_o := Color(1.0, 0.38, 0.12)
		var teal := Color(0.18, 0.68, 0.58)
		var teal_hi := Color(0.34, 0.88, 0.76)
		var ice := Color(0.46, 0.78, 0.98)
		var wht := Color(0.95, 0.96, 0.98)
		var red := Color(0.96, 0.22, 0.14)
		var gr := Color(0.08, 0.12, 0.16)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var al: Dictionary = _active_alert(t)
		var amsg: String = str(al["msg"])
		var hull_col: Color = amb_hi if owner_hud._hull_f > 0.55 else (neon_o if owner_hud._hull_f > 0.35 else red)
		var shd_col: Color = teal_hi if owner_hud._shield_f > 0.28 else red
		var heat_col: Color = red if owner_hud._overheated else (neon_o if owner_hud._heat_f > 0.68 else amb)

		_draw_bg_grid(512.0, 512.0, bg_d, Color(0.022, 0.034, 0.046))

		# 1. GNT_CENTER_MAIN (22..490, 6..162): Wide recessed Mandalorian compass & stacked amber bar arrays!
		_draw_screen_box(22.0, 6.0, 490.0, 162.0, bg_p, amb_dim, amb, 6.0)
		# Crisp faint cyan-slate perspective coordinate grid
		for gx_i in range(1, 12):
			var gx: float = 22.0 + float(gx_i) * 39.0
			draw_line(Vector2(gx, 10.0), Vector2(gx, 158.0), Color(0.14, 0.24, 0.34, 0.34), 1.0)
		for gy_i in range(1, 5):
			var gy: float = 6.0 + float(gy_i) * 31.2
			draw_line(Vector2(26.0, gy), Vector2(486.0, gy), Color(0.14, 0.24, 0.34, 0.34), 1.0)

		# Left stacked amber-gold horizontal bar ladder (speed, boost, shield, weapon balance)
		var l_vals: Array[float] = [
			owner_hud._speed_f,
			clampf(owner_hud._speed_f * 0.85 + 0.12, 0.0, 1.0),
			1.0 if owner_hud._boosting else owner_hud._boost_f,
			owner_hud._shield_f,
			clampf(owner_hud._shield_f * 0.92 + 0.05, 0.0, 1.0),
			owner_hud._hull_f,
			clampf(0.45 + 0.35 * sin(t * 1.4), 0.1, 1.0),
			clampf(0.55 + 0.30 * cos(t * 1.1), 0.1, 1.0),
		]
		for li in range(8):
			var ly: float = 18.0 + float(li) * 14.5
			var l_w: float = 124.0 - absf(float(li) - 3.5) * 8.0
			_draw_seg_hbar(36.0, ly, l_w, 9.5, 6, l_vals[li], amb_hi if li < 3 else amb, Color(0.10, 0.08, 0.05))
		draw_string(font, Vector2(36.0, 152.0), "THR %3d%%  BST %3d%%" % [spd_pct, roundi(owner_hud._boost_f * 100.0)], HORIZONTAL_ALIGNMENT_LEFT, 146, 11, amb_hi)

		# Right mirrored stacked amber-gold horizontal bar ladder (weapons, heat, targets, gyro)
		var r_vals: Array[float] = [
			owner_hud._heat_f,
			clampf(owner_hud._heat_f * 0.8 + 0.15, 0.0, 1.0),
			owner_hud._hull_f,
			owner_hud._shield_f,
			clampf(float(owner_hud._enemy_count) / 10.0, 0.15, 1.0),
			owner_hud._lock_progress if owner_hud._lock_progress > 0.05 else 0.35,
			clampf(0.50 + 0.32 * sin(t * 1.7 + 1.2), 0.1, 1.0),
			clampf(0.62 + 0.28 * cos(t * 1.3 + 0.8), 0.1, 1.0),
		]
		for ri in range(8):
			var ry: float = 18.0 + float(ri) * 14.5
			var r_w: float = 124.0 - absf(float(ri) - 3.5) * 8.0
			var rx0: float = 476.0 - r_w
			var rc: Color = red if (ri == 0 and owner_hud._overheated) else (amb_hi if ri < 3 else amb)
			_draw_seg_hbar(rx0, ry, r_w, 9.5, 6, r_vals[ri], rc, Color(0.10, 0.08, 0.05))
		draw_string(font, Vector2(332.0, 152.0), "WPN %3d%%  TGT %02d" % [heat_pct, owner_hud._enemy_count], HORIZONTAL_ALIGNMENT_RIGHT, 144, 11, heat_col if owner_hud._overheated else amb_hi)

		# Center hero: Iconic golden-amber Mandalorian circular compass & attitude/shield dial!
		var mc := Vector2(256.0, 82.0)
		_draw_ellipse_fill(mc, 64.0, 64.0, 36, Color(0.03, 0.05, 0.075))
		# Warm golden lower attitude half-wedge inside compass (Ref 4, anti-bloom tuned!)
		var hw_pts := PackedVector2Array()
		var roll_a: float = sin(t * 0.65) * 0.10
		for hi in range(19):
			var ha: float = roll_a + float(hi) * (PI / 18.0)
			hw_pts.append(mc + Vector2(cos(ha) * 44.0, sin(ha) * 44.0))
		draw_colored_polygon(hw_pts, Color(0.76, 0.44, 0.10, 0.42))
		_draw_ellipse_arc(mc, 60.0, 60.0, 0.0, TAU, 36, amb_hi, 2.2)
		_draw_seg_shield_ring(mc, 52.0, 52.0, owner_hud._lock_progress if owner_hud._lock_progress > 0.05 else owner_hud._shield_f, red if owner_hud._lock_progress >= 1.0 else amb, Color(0.10, 0.09, 0.06), 5.2)
		_draw_ellipse_arc(mc, 42.0, 42.0, 0.0, TAU, 28, Color(0.78, 0.82, 0.86, 0.85), 1.4)
		for ti in range(16):
			var ta: float = float(ti) * (TAU / 16.0)
			draw_line(mc + Vector2(cos(ta) * 54.0, sin(ta) * 54.0), mc + Vector2(cos(ta) * 63.0, sin(ta) * 63.0), amb_hi if ti % 4 == 0 else amb, 1.6)
		_draw_ellipse_fill(mc, 14.0, 14.0, 20, Color(0.02, 0.03, 0.05))
		_draw_ellipse_arc(mc, 14.0, 14.0, 0.0, TAU, 20, amb_hi, 1.8)
		draw_circle(mc, 3.0, wht)
		if not amsg.is_empty() and bool(al["flash"]):
			draw_rect(Rect2(194.0, 134.0, 124.0, 22.0), Color(0.45, 0.08, 0.04, 0.92), true)
			draw_string(font, Vector2(194.0, 150.0), amsg.left(11), HORIZONTAL_ALIGNMENT_CENTER, 124, 12, wht)
		else:
			draw_string(font, Vector2(194.0, 154.0), "KOM'RK NAV", HORIZONTAL_ALIGNMENT_CENTER, 124, 10, amb_hi)

		# 2. GNT_SIDE_R (276..500, 170..338): Iconic right floating teal-green & golden-amber sector radar!
		_draw_screen_box(276.0, 170.0, 500.0, 338.0, Color(0.018, 0.032, 0.042), amb_dim, amb, 5.0)
		# Top horizontal 6-bar amber status strip (Ref 4!)
		_draw_seg_hbar(288.0, 179.0, 200.0, 12.0, 8, owner_hud._shield_f, amb_hi, Color(0.09, 0.08, 0.05))
		var rc_r := Vector2(388.0, 268.0)
		var rr: float = 61.0
		# Upper teal-green radar hemisphere & lower warm golden-amber sector (Bo-Katan S3 signature!)
		var top_poly := PackedVector2Array([rc_r])
		for si in range(25):
			var sa: float = -PI + float(si) * (PI / 24.0)
			top_poly.append(rc_r + Vector2(cos(sa) * rr, sin(sa) * rr))
		draw_colored_polygon(top_poly, Color(0.16, 0.56, 0.48, 0.88))
		var bot_poly := PackedVector2Array([rc_r])
		for si in range(25):
			var sa: float = float(si) * (PI / 24.0)
			bot_poly.append(rc_r + Vector2(cos(sa) * rr, sin(sa) * rr))
		draw_colored_polygon(bot_poly, Color(0.92, 0.58, 0.16, 0.90))
		# Forward dark V-wedge scan cone at top (matching Ref 4!)
		var v_cone := PackedVector2Array([
			rc_r,
			rc_r + Vector2(cos(-PI * 0.68) * (rr + 1.5), sin(-PI * 0.68) * (rr + 1.5)),
			rc_r + Vector2(0.0, -(rr + 2.0)),
			rc_r + Vector2(cos(-PI * 0.32) * (rr + 1.5), sin(-PI * 0.32) * (rr + 1.5)),
		])
		draw_colored_polygon(v_cone, Color(0.03, 0.04, 0.05, 0.92))
		draw_polyline(PackedVector2Array([v_cone[1], rc_r, v_cone[3]]), amb_hi, 2.2, true)
		_draw_ellipse_arc(rc_r, rr, rr, 0.0, TAU, 36, amb_hi, 2.2)
		_draw_ellipse_arc(rc_r, rr * 0.62, rr * 0.62, 0.0, TAU, 28, Color(0.04, 0.08, 0.09, 0.55), 1.4)
		# Rotating subtle sweep arm + live radar blips!
		var sw_a: float = fmod(t * 1.9, TAU) - PI * 0.5
		draw_line(rc_r, rc_r + Vector2(cos(sw_a) * rr * 0.94, sin(sw_a) * rr * 0.94), wht, 1.8, true)
		for b in owner_hud._radar_blips:
			var bp := Vector2(rc_r.x + float(b["x"]) * rr * 0.84, rc_r.y + float(b["y"]) * rr * 0.84)
			var bteam: String = str(b["team"])
			if bteam == "enemy":
				draw_circle(bp, 4.0, red)
				if bool(b.get("locked", false)):
					draw_rect(Rect2(bp.x - 7.0, bp.y - 7.0, 14.0, 14.0), wht, false, 1.6)
			elif bteam == "capital":
				draw_rect(Rect2(bp.x - 4.0, bp.y - 4.0, 8.0, 8.0), wht, true)
			else:
				draw_circle(bp, 3.0, ice)
		_draw_ellipse_fill(rc_r, 11.0, 11.0, 18, Color(0.04, 0.05, 0.06))
		_draw_ellipse_arc(rc_r, 11.0, 11.0, 0.0, TAU, 18, amb_hi, 1.8)
		draw_circle(rc_r, 3.0, wht)

		# 3. GNT_SIDE_L (12..236, 170..338): Left floating amber tactical crosshair & Kom'rk schematic (Ref 3!)
		_draw_screen_box(12.0, 170.0, 236.0, 338.0, Color(0.022, 0.030, 0.022), amb_dim, amb, 5.0)
		_draw_seg_hbar(24.0, 179.0, 200.0, 12.0, 8, owner_hud._hull_f, hull_col, Color(0.08, 0.08, 0.05))
		var lc_l := Vector2(88.0, 266.0)
		_draw_ellipse_fill(lc_l, 54.0, 54.0, 28, Color(0.015, 0.026, 0.018))
		_draw_ellipse_arc(lc_l, 52.0, 52.0, 0.0, TAU, 28, amb_hi, 2.0)
		_draw_ellipse_arc(lc_l, 32.0, 32.0, 0.0, TAU, 24, amb, 1.5)
		_draw_ellipse_arc(lc_l, 12.0, 12.0, 0.0, TAU, 18, teal_hi, 1.6)
		draw_line(lc_l + Vector2(-56.0, 0.0), lc_l + Vector2(56.0, 0.0), amb_hi, 1.6, true)
		draw_line(lc_l + Vector2(0.0, -56.0), lc_l + Vector2(0.0, 56.0), amb_hi, 1.6, true)
		if owner_hud._lock_progress > 0.05:
			_draw_ellipse_arc(lc_l, 42.0, 42.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, red if owner_hud._lock_progress >= 1.0 else neon_o, 3.2)
		# Kom'rk-class Mandalorian Gauntlet top-down wireframe on right side of GNT_SIDE_L!
		var kc := Vector2(188.0, 256.0)
		var k_body := PackedVector2Array([
			kc + Vector2(0.0, -44.0),
			kc + Vector2(6.0, -14.0),
			kc + Vector2(10.0, 14.0),
			kc + Vector2(36.0, 24.0),
			kc + Vector2(34.0, 32.0),
			kc + Vector2(10.0, 26.0),
			kc + Vector2(0.0, 34.0),
			kc + Vector2(-10.0, 26.0),
			kc + Vector2(-34.0, 32.0),
			kc + Vector2(-36.0, 24.0),
			kc + Vector2(-10.0, 14.0),
			kc + Vector2(-6.0, -14.0),
		])
		draw_colored_polygon(k_body, Color(hull_col.r, hull_col.g, hull_col.b, 0.22))
		k_body.append(k_body[0])
		draw_polyline(k_body, hull_col, 2.0, true)
		draw_line(kc + Vector2(0.0, -40.0), kc + Vector2(0.0, 30.0), teal_hi, 1.4, true)
		draw_string(font, Vector2(146.0, 322.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 84, 12, hull_col)

		# 4 & 5. GNT_WING_L (12..138, 346..418) & GNT_WING_R (148..274, 346..418): 5x3 Mando switch matrices!
		var wing_rects: Array = [[12.0, 346.0], [148.0, 346.0]]
		var k_pal: Array[Color] = [wht, amb_hi, ice, wht, amb, ice, wht, wht, amb_hi, ice, amb, wht, wht, ice, amb_hi]
		for wi in range(2):
			var wx0: float = float(wing_rects[wi][0])
			var wy0: float = float(wing_rects[wi][1])
			draw_rect(Rect2(wx0, wy0, 126.0, 72.0), Color(0.018, 0.024, 0.034), true)
			draw_rect(Rect2(wx0, wy0, 126.0, 72.0), neon_o, false, 2.0)
			for kr in range(3):
				for kc_i in range(5):
					var idx: int = kr * 5 + kc_i
					var kx: float = wx0 + 8.0 + float(kc_i) * 23.0
					var ky: float = wy0 + 8.0 + float(kr) * 20.0
					var kcol: Color = k_pal[(idx + wi * 3) % k_pal.size()]
					if kr == 0 and kc_i == 0 and not amsg.is_empty() and bool(al["flash"]):
						kcol = red
					elif kr == 2 and kc_i == 4 and owner_hud._boosting:
						kcol = teal_hi
					draw_rect(Rect2(kx, ky, 18.0, 15.0), kcol, true)
					draw_rect(Rect2(kx, ky, 18.0, 15.0), Color(0.05, 0.06, 0.08), false, 1.4)

		# 6. GNT_LOWER_L (284..500, 346..418): Lower-left amber oscilloscope waveform + 3 live ability tiles!
		_draw_screen_box(284.0, 346.0, 500.0, 418.0, bg_p, amb_dim, amb, 4.0)
		draw_rect(Rect2(290.0, 352.0, 96.0, 60.0), Color(0.015, 0.022, 0.028), true)
		draw_rect(Rect2(290.0, 352.0, 96.0, 60.0), amb_dim, false, 1.2)
		var g_wv := PackedVector2Array()
		for w_i in range(18):
			var px: float = 294.0 + float(w_i) * 5.2
			var py: float = 382.0 + sin(t * 4.8 + float(w_i) * 0.65) * (10.0 + 12.0 * owner_hud._speed_f)
			g_wv.append(Vector2(px, py))
		draw_polyline(g_wv, amb_hi, 2.0, true)
		_draw_ability_tiles(390.0, 352.0, 104.0, 60.0, font, 10, 3.0)

		# 7. GNT_LOWER_R (12..228, 426..498): Lower-right amber spectrum bars + BESKAR SHD / ALT telemetry!
		_draw_screen_box(12.0, 426.0, 228.0, 498.0, bg_p, amb_dim, amb, 4.0)
		for bi in range(7):
			var bh: float = clampf(0.28 + 0.65 * absf(sin(t * 2.2 + float(bi) * 0.7 + owner_hud._speed_f * 2.0)), 0.15, 0.96) * 52.0
			var bx: float = 20.0 + float(bi) * 13.5
			draw_rect(Rect2(bx, 488.0 - bh, 9.5, bh), amb_hi if bi < 4 else teal_hi, true)
		var g_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(118.0, 446.0), "BESKAR SHD", HORIZONTAL_ALIGNMENT_LEFT, 104, 11, amb_hi)
		_draw_seg_hbar(118.0, 452.0, 102.0, 14.0, 8, owner_hud._shield_f, shd_col, gr)
		draw_string(font, Vector2(118.0, 486.0), "SHD %3d%%  %s" % [shd_pct, g_alt.left(6)], HORIZONTAL_ALIGNMENT_LEFT, 104, 10, wht)

		# 8. GNT_OVERHEAD (238..502, 444..480): Overhead flanking white/amber/blue pinpoint LED strips!
		draw_rect(Rect2(238.0, 444.0, 264.0, 36.0), Color(0.015, 0.018, 0.024), true)
		var ov_cols: Array[Color] = [wht, amb_hi, ice, wht, amb, wht, ice, amb_hi, wht, neon_o, ice, wht, amb_hi, wht, ice, amb]
		for oi in range(16):
			var ox: float = 246.0 + float(oi) * 16.0
			var ocol: Color = ov_cols[oi]
			if oi % 4 == 3 and not amsg.is_empty() and bool(al["flash"]):
				ocol = red
			draw_rect(Rect2(ox, 452.0, 10.0, 20.0), ocol, true)

	# =========================================================================
	# NATIVE 18: z95_native (z95.glb) - Star Wars Jedi: Survivor Z-95 Headhunter
	# Exact 512x512 8-screen atlas: Olive-green center targeting CRT w/ red
	# threat cone + dual medallions, twin cantilevered circular cyan-blue radar
	# scopes (large right + compact left), cyan brow digital strip, vertical
	# bar gauge, starboard cyan MFD, port amber switchboard & lower keypad!
	# =========================================================================
	func _draw_z95_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_d := Color(0.012, 0.016, 0.022, 1.0)
		var olive_bg := Color(0.068, 0.112, 0.062, 1.0)
		var olive_grid := Color(0.24, 0.36, 0.20, 0.85)
		var olive_hi := Color(0.76, 0.88, 0.56, 1.0)
		var cyan_bg := Color(0.014, 0.048, 0.095, 1.0)
		var cyan_dim := Color(0.10, 0.34, 0.58, 0.90)
		var cyan := Color(0.22, 0.72, 1.00, 1.0)
		var cyan_hi := Color(0.64, 0.92, 1.00, 1.0)
		var amb := Color(0.96, 0.58, 0.14, 1.0)
		var amb_hi := Color(1.00, 0.82, 0.36, 1.0)
		var red := Color(0.94, 0.20, 0.14, 1.0)
		var red_dark := Color(0.42, 0.06, 0.05, 0.92)
		var grn := Color(0.32, 0.88, 0.36, 1.0)
		var wht := Color(0.92, 0.96, 1.00, 1.0)
		var gr := Color(0.06, 0.10, 0.14, 0.92)

		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var al: Dictionary = _active_alert(t)
		var amsg: String = str(al["msg"])
		var hull_col: Color = olive_hi if owner_hud._hull_f > 0.55 else (amb_hi if owner_hud._hull_f > 0.35 else red)
		var shd_col: Color = cyan_hi if owner_hud._shield_f > 0.30 else red

		_draw_bg_grid(512.0, 512.0, bg_d, Color(0.020, 0.032, 0.046, 0.30))

		# 1. Z95_MAIN_CRT (10..274, 10..242): Hero olive-green targeting CRT (Jedi: Survivor ref!)
		draw_rect(Rect2(10.0, 10.0, 264.0, 232.0), olive_bg, true)
		draw_rect(Rect2(12.0, 12.0, 260.0, 228.0), olive_grid, false, 2.4)
		# Main left tactical corridor frame (x=20..192, y=22..228)
		var c_rect := Rect2(22.0, 24.0, 166.0, 204.0)
		draw_rect(c_rect, Color(0.050, 0.088, 0.048, 1.0), true)
		# Perspective vertical grid rails + scrolling range lines
		for gi in range(6):
			var gx: float = c_rect.position.x + float(gi) * (c_rect.size.x / 5.0)
			draw_line(Vector2(gx, c_rect.position.y), Vector2(gx, c_rect.end.y), olive_grid, 1.2)
		var scroll_y: float = fmod(t * (28.0 + owner_hud._speed_f * 36.0), 26.0)
		for hi_i in range(8):
			var hy: float = c_rect.position.y + fmod(float(hi_i) * 26.0 + scroll_y, c_rect.size.y)
			draw_line(Vector2(c_rect.position.x, hy), Vector2(c_rect.end.x, hy), Color(olive_grid.r, olive_grid.g, olive_grid.b, 0.55), 1.1)
		# Iconic crimson forward threat/targeting cone inside the green grid!
		var apex := Vector2(105.0, 74.0)
		var cone_poly := PackedVector2Array([
			apex,
			Vector2(172.0, 218.0),
			Vector2(38.0, 218.0),
		])
		var cone_alpha: float = 0.52 + 0.24 * owner_hud._lock_progress + (0.14 if owner_hud._enemy_count > 0 else 0.0)
		draw_colored_polygon(cone_poly, Color(0.72, 0.10, 0.08, clampf(cone_alpha, 0.38, 0.84)))
		cone_poly.append(apex)
		draw_polyline(cone_poly, red, 1.8, true)
		# Friendly lead fighter icon at cone apex (white/pale yellow Z-95 silhouette)
		draw_line(apex + Vector2(0.0, -14.0), apex + Vector2(0.0, 12.0), olive_hi, 2.4, true)
		draw_line(apex + Vector2(-14.0, 2.0), apex + Vector2(14.0, 2.0), olive_hi, 2.6, true)
		draw_line(apex + Vector2(-6.0, 8.0), apex + Vector2(6.0, 8.0), olive_hi, 1.8, true)
		# Animated enemy silhouettes inside threat sector (bottom half of cone)
		var n_tgt: int = clampi(owner_hud._enemy_count, 2, 3)
		for ti in range(n_tgt):
			var tx: float = 68.0 + float(ti) * 38.0 + sin(t * 1.6 + float(ti) * 2.1) * 8.0
			var ty: float = 178.0 + cos(t * 1.3 + float(ti) * 1.7) * 14.0
			draw_line(Vector2(tx - 9.0, ty - 7.0), Vector2(tx - 9.0, ty + 7.0), amb_hi, 2.0)
			draw_line(Vector2(tx + 9.0, ty - 7.0), Vector2(tx + 9.0, ty + 7.0), amb_hi, 2.0)
			draw_line(Vector2(tx - 9.0, ty), Vector2(tx + 9.0, ty), amb_hi, 1.8)
			draw_circle(Vector2(tx, ty), 3.0, red)
		# Warning triangle + telemetry at top of green grid
		var tri_c := Vector2(66.0, 44.0)
		draw_polyline(PackedVector2Array([tri_c + Vector2(0.0, -7.0), tri_c + Vector2(7.0, 6.0), tri_c + Vector2(-7.0, 6.0), tri_c + Vector2(0.0, -7.0)]), olive_hi, 1.8, true)
		draw_string(font, Vector2(96.0, 48.0), "LOCK" if owner_hud._lock_progress >= 0.85 else ("TGT %02d" % owner_hud._enemy_count), HORIZONTAL_ALIGNMENT_LEFT, 86, 12, amb_hi if owner_hud._lock_progress >= 0.85 else olive_hi)
		draw_rect(c_rect, olive_hi, false, 1.8)
		# Right-hand vertical strip inside Z95_MAIN_CRT: 2 circular red/gold medallions + status pips!
		draw_circle(Vector2(210.0, 34.0), 4.0, red)
		draw_circle(Vector2(224.0, 34.0), 3.0, amb_hi)
		draw_rect(Rect2(236.0, 31.0, 18.0, 6.0), olive_hi, true)
		# Upper circular red threat medallion
		var m1 := Vector2(228.0, 84.0)
		_draw_ellipse_fill(m1, 24.0, 24.0, 24, red_dark)
		_draw_ellipse_arc(m1, 24.0, 24.0, 0.0, TAU, 24, amb_hi if owner_hud._lock_progress >= 0.85 else red, 2.4)
		var m1_tri := PackedVector2Array([m1 + Vector2(-11.0, -7.0), m1 + Vector2(11.0, -7.0), m1 + Vector2(0.0, 13.0), m1 + Vector2(-11.0, -7.0)])
		draw_polyline(m1_tri, amb_hi, 2.0, true)
		# Mid vertical fine crosshair divider
		draw_line(Vector2(228.0, 114.0), Vector2(228.0, 158.0), olive_grid, 1.4)
		draw_line(Vector2(204.0, 136.0), Vector2(252.0, 136.0), olive_grid, 1.4)
		_draw_ellipse_arc(Vector2(228.0, 136.0), 10.0, 10.0, 0.0, TAU, 16, olive_hi, 1.4)
		# Lower circular shield/hull medallion
		var m2 := Vector2(228.0, 194.0)
		_draw_ellipse_fill(m2, 24.0, 24.0, 24, red_dark if owner_hud._hull_f < 0.40 else Color(0.18, 0.06, 0.05, 0.92))
		_draw_seg_shield_ring(m2, 23.0, 23.0, owner_hud._shield_f, amb_hi if owner_hud._shield_f > 0.25 else red, olive_grid, 3.8)
		_draw_wireframe_silhouette(m2, 0.28, 0.28, hull_col, olive_hi, "xwing")
		draw_string(font, Vector2(194.0, 232.0), "H%02d" % clampi(hul_pct, 0, 99), HORIZONTAL_ALIGNMENT_CENTER, 68, 12, hull_col)

		# 2. Z95_RADAR_RIGHT (286..502, 10..226): Signature large circular cyan-blue tactical radar scope!
		var rr_c := Vector2(394.0, 118.0)
		draw_rect(Rect2(286.0, 10.0, 216.0, 216.0), cyan_bg, true)
		_draw_ellipse_fill(rr_c, 104.0, 104.0, 40, Color(0.018, 0.088, 0.195, 1.0))
		# Outer & inner concentric glowing blue sector arcs
		_draw_ellipse_arc(rr_c, 98.0, 98.0, 0.0, TAU, 40, cyan_hi, 2.8)
		_draw_ellipse_arc(rr_c, 72.0, 72.0, 0.0, TAU, 36, cyan, 1.6)
		_draw_ellipse_arc(rr_c, 42.0, 42.0, 0.0, TAU, 28, cyan_dim, 1.4)
		# Iconic Jedi: Survivor diagonal crossing blue orbital flight-path lines!
		draw_line(rr_c + Vector2(-84.0, -52.0), rr_c + Vector2(88.0, 42.0), cyan_hi, 2.2, true)
		draw_line(rr_c + Vector2(-46.0, 86.0), rr_c + Vector2(54.0, -84.0), cyan_hi, 2.0, true)
		draw_line(rr_c + Vector2(-94.0, 14.0), rr_c + Vector2(94.0, -18.0), cyan, 1.3, true)
		# Live rotating radar sweep beam + enemy target blips
		var sw_a: float = fmod(t * 1.85, TAU)
		var sw_poly := PackedVector2Array([
			rr_c,
			rr_c + Vector2(cos(sw_a) * 94.0, sin(sw_a) * 94.0),
			rr_c + Vector2(cos(sw_a - 0.38) * 94.0, sin(sw_a - 0.38) * 94.0),
		])
		draw_colored_polygon(sw_poly, Color(cyan_hi.r, cyan_hi.g, cyan_hi.b, 0.20))
		draw_line(rr_c, rr_c + Vector2(cos(sw_a) * 94.0, sin(sw_a) * 94.0), cyan_hi, 2.4, true)
		for ri in range(clampi(owner_hud._enemy_count, 3, 6)):
			var ba: float = float(ri) * 1.18 + t * 0.25
			var br: float = 28.0 + fmod(float(ri) * 23.0, 58.0)
			var bp := rr_c + Vector2(cos(ba) * br, sin(ba) * br)
			draw_line(bp + Vector2(-5.0, -5.0), bp + Vector2(5.0, 5.0), cyan_hi if ri > 0 else amb_hi, 2.0)
			draw_line(bp + Vector2(-5.0, 5.0), bp + Vector2(5.0, -5.0), cyan_hi if ri > 0 else amb_hi, 2.0)
		draw_circle(rr_c, 4.5, wht)

		# 3. Z95_RADAR_LEFT (10..154, 254..398): Signature compact upper-left circular cyan-blue pod!
		var rl_c := Vector2(82.0, 326.0)
		draw_rect(Rect2(10.0, 254.0, 144.0, 144.0), cyan_bg, true)
		_draw_ellipse_fill(rl_c, 68.0, 68.0, 32, Color(0.018, 0.080, 0.185, 1.0))
		_draw_seg_shield_ring(rl_c, 62.0, 62.0, owner_hud._shield_f, shd_col, cyan_dim, 6.5)
		_draw_ellipse_arc(rl_c, 44.0, 44.0, 0.0, TAU, 28, cyan, 1.6)
		draw_line(rl_c + Vector2(-52.0, 0.0), rl_c + Vector2(52.0, 0.0), cyan_dim, 1.3)
		draw_line(rl_c + Vector2(0.0, -52.0), rl_c + Vector2(0.0, 52.0), cyan_dim, 1.3)
		_draw_wireframe_silhouette(rl_c, 0.56, 0.56, hull_col, cyan_hi, "xwing")
		if owner_hud._lock_progress > 0.05:
			_draw_ellipse_arc(rl_c, 50.0, 50.0, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, red if owner_hud._lock_progress >= 1.0 else amb_hi, 3.0)

		# 4. Z95_BROW_STRIP (164..384, 254..306): Top glare-shield twin cyan digital readouts + crimson reticle!
		_draw_screen_box(164.0, 254.0, 384.0, 306.0, Color(0.012, 0.022, 0.036), cyan_dim, cyan, 4.0)
		draw_rect(Rect2(172.0, 259.0, 144.0, 42.0), cyan_bg, true)
		draw_rect(Rect2(172.0, 259.0, 144.0, 42.0), cyan, false, 1.6)
		draw_line(Vector2(172.0, 280.0), Vector2(316.0, 280.0), cyan_dim, 1.2)
		draw_string(font, Vector2(178.0, 274.0), "SPD %03d  SHD %03d" % [spd_pct, shd_pct], HORIZONTAL_ALIGNMENT_LEFT, 134, 11, cyan_hi)
		var z_alt: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(178.0, 294.0), "HUL %03d  %s" % [hul_pct, z_alt.left(6)], HORIZONTAL_ALIGNMENT_LEFT, 134, 11, cyan_hi)
		# Right glowing crimson star-reticle indicator square (exact Jedi: Survivor ref!)
		var rb := Rect2(326.0, 260.0, 48.0, 40.0)
		var al_hot: bool = (not amsg.is_empty() and bool(al["flash"])) or owner_hud._lock_progress >= 0.85
		draw_rect(rb, Color(0.32, 0.04, 0.03) if al_hot else Color(0.12, 0.025, 0.02), true)
		draw_rect(rb, amb_hi if al_hot else red, false, 2.0)
		var rc := rb.get_center()
		draw_line(rc + Vector2(-12.0, -10.0), rc + Vector2(12.0, 10.0), amb_hi if al_hot else red, 2.2)
		draw_line(rc + Vector2(-12.0, 10.0), rc + Vector2(12.0, -10.0), amb_hi if al_hot else red, 2.2)
		draw_circle(rc, 4.0, wht if al_hot else red)

		# 5. Z95_RIGHT_GAUGE (394..434, 238..398): Vertical segmented green-yellow-red bar gauge beside main CRT!
		draw_rect(Rect2(394.0, 238.0, 40.0, 160.0), Color(0.016, 0.024, 0.018), true)
		draw_rect(Rect2(394.0, 238.0, 40.0, 160.0), olive_grid, false, 1.8)
		var g_val: float = owner_hud._heat_f if owner_hud._heat_f > 0.06 else owner_hud._speed_f
		var g_segs: int = 12
		var lit_g: int = clampi(roundi(g_val * float(g_segs)), 1, g_segs)
		for gi in range(g_segs):
			var gy: float = 384.0 - float(gi) * 12.2
			var seg_c: Color = grn if gi < 6 else (amb_hi if gi < 9 else red)
			if owner_hud._overheated:
				seg_c = red
			draw_rect(Rect2(400.0, gy, 28.0, 9.2), seg_c if gi < lit_g else Color(0.06, 0.09, 0.06), true)

		# 6. Z95_SIDE_BLUE_R (164..366, 316..404): Starboard diagonal cyan-blue MFD + ability tiles!
		_draw_screen_box(164.0, 316.0, 366.0, 404.0, cyan_bg, cyan_dim, cyan, 4.0)
		draw_string(font, Vector2(170.0, 332.0), "Z-95 HEADHUNTER | %s" % owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_LEFT, 190, 11, cyan_hi)
		_draw_ability_tiles(170.0, 338.0, 190.0, 58.0, font, 11, 4.0)

		# 7. Z95_SIDE_LEFT_L (10..250, 408..502): Port console warm backlit amber keys + 3 glowing blue status rings!
		_draw_screen_box(10.0, 408.0, 250.0, 502.0, Color(0.016, 0.018, 0.022), cyan_dim, amb, 4.0)
		# Left 3 glowing cobalt-blue rotary status rings (signature Jedi: Survivor port wall!)
		for bi in range(3):
			var bc := Vector2(36.0 + float(bi) * 32.0, 440.0)
			_draw_ellipse_arc(bc, 11.0, 11.0, 0.0, TAU, 20, cyan_hi if bi < 2 else amb_hi, 2.6)
			draw_circle(bc, 4.0, cyan_bg)
		# 6 warm backlit amber/orange illuminated tactile rocker squares on right!
		var port_lbls: Array[String] = ["SHD", "ENG", "WPN", "LNK", "BST", "ALM"]
		var pm_z: int = owner_hud._power_mode
		var port_on: Array[bool] = [pm_z == 3 or (pm_z == 0 and owner_hud._shield_f > 0.25), pm_z == 1 or (pm_z == 0 and owner_hud._speed_f > 0.25), pm_z == 2 or (pm_z == 0 and not owner_hud._overheated), true, owner_hud._boosting or owner_hud._boost_f > 0.9, not amsg.is_empty()]
		for pi in range(6):
			var px: float = 128.0 + float(pi % 3) * 38.0
			var py: float = 418.0 + float(pi / 3) * 38.0
			var is_on: bool = port_on[pi]
			var kcol: Color = (red if pi == 5 else (amb_hi if pi % 2 == 0 else amb)) if is_on else Color(0.14, 0.09, 0.05)
			draw_rect(Rect2(px, py, 32.0, 30.0), kcol, true)
			draw_rect(Rect2(px, py, 32.0, 30.0), Color(0.04, 0.03, 0.02), false, 1.8)
			draw_string(font, Vector2(px, py + 20.0), port_lbls[pi], HORIZONTAL_ALIGNMENT_CENTER, 32, 10, Color(0.05, 0.03, 0.01) if is_on else amb)
		_draw_seg_hbar(20.0, 474.0, 96.0, 14.0, 8, owner_hud._speed_f, cyan_hi, gr)

		# 8. Z95_LOWER_AUX (260..502, 422..502): Lower 4x3 backlit amber/cyan keypad + weapon/boost telemetry!
		_draw_screen_box(260.0, 422.0, 502.0, 502.0, Color(0.014, 0.018, 0.024), cyan_dim, cyan, 4.0)
		var kp_cols: Array[Color] = [amb_hi, amb, cyan_hi, wht, amb, cyan, amb_hi, cyan_hi, red, amb_hi, cyan, wht]
		for kr in range(3):
			for kc in range(4):
				var idx: int = kr * 4 + kc
				var kx: float = 270.0 + float(kc) * 26.0
				var ky: float = 430.0 + float(kr) * 22.0
				draw_rect(Rect2(kx, ky, 20.0, 16.0), kp_cols[idx], true)
				draw_rect(Rect2(kx, ky, 20.0, 16.0), Color(0.04, 0.05, 0.06), false, 1.4)
		draw_string(font, Vector2(382.0, 444.0), "WPN %3d%%" % heat_pct, HORIZONTAL_ALIGNMENT_LEFT, 112, 11, red if owner_hud._overheated else amb_hi)
		_draw_seg_hbar(382.0, 450.0, 108.0, 12.0, 8, owner_hud._heat_f, red if owner_hud._overheated else amb_hi, gr)
		draw_string(font, Vector2(382.0, 478.0), "BST %3d%%" % roundi((1.0 if owner_hud._boosting else owner_hud._boost_f) * 100.0), HORIZONTAL_ALIGNMENT_LEFT, 112, 11, cyan_hi)
		_draw_seg_hbar(382.0, 484.0, 108.0, 10.0, 8, 1.0 if owner_hud._boosting else owner_hud._boost_f, cyan_hi, gr)

	# =========================================================================
	# NATIVE 19: razor_crest_native (cockpits/razor_crest.glb) - The Mandalorian
	# Full 512x512 central recessed MFD quad (UV [0,1]x[0,1]) with warm amber/teal
	# Guild tactical radar, shield/hull vertical columns, throttle/boost/heat
	# telemetry, power-mode badge, ability tiles, and silent crimson low-hull alert!
	# =========================================================================
	func _draw_razor_crest_native(font: Font) -> void:
		var t: float = owner_hud._anim_time
		var bg_d := Color(0.018, 0.022, 0.020, 1.0)
		var bg_s := Color(0.028, 0.044, 0.036, 1.0)
		var amb := Color(0.95, 0.62, 0.20, 1.0)
		var amb_hi := Color(1.00, 0.84, 0.46, 1.0)
		var amb_dim := Color(0.38, 0.24, 0.09, 0.90)
		var teal := Color(0.28, 0.86, 0.72, 1.0)
		var teal_dim := Color(0.10, 0.34, 0.28, 0.90)
		var gr := Color(0.14, 0.18, 0.16, 0.85)
		var red := Color(1.0, 0.22, 0.14, 1.0)
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = teal if owner_hud._shield_f >= 0.22 else red
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = amb_hi if owner_hud._boosting else teal
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)
		var pwr_tag: String = "ENG" if owner_hud._power_mode == 1 else ("WPN" if owner_hud._power_mode == 2 else ("SHD" if owner_hud._power_mode == 3 else "BAL"))

		_draw_bg_grid(512.0, 512.0, bg_d, Color(0.030, 0.040, 0.035, 1.0))
		_draw_chamfer_panel(6.0, 6.0, 500.0, 500.0, 16.0, bg_s, amb_dim, amb)

		# Header strip: ST-70 RAZOR CREST | PWR | FIRE LINK
		draw_rect(Rect2(14.0, 14.0, 484.0, 38.0), Color(0.045, 0.034, 0.018, 0.95), true)
		draw_rect(Rect2(14.0, 14.0, 484.0, 38.0), amb_dim, false, 1.6)
		draw_string(font, Vector2(24.0, 38.0), "ST-70 RAZOR CREST", HORIZONTAL_ALIGNMENT_LEFT, 230, 16, amb_hi)
		draw_string(font, Vector2(262.0, 38.0), "PWR:%s" % pwr_tag, HORIZONTAL_ALIGNMENT_CENTER, 96, 14, teal)
		draw_string(font, Vector2(368.0, 38.0), owner_hud._fire_link.left(7), HORIZONTAL_ALIGNMENT_RIGHT, 118, 14, amb)

		# Left column: Shield & Hull segmented vertical bars
		_draw_screen_box(16.0, 60.0, 128.0, 380.0, bg_d, teal_dim, teal, 8.0)
		draw_string(font, Vector2(20.0, 82.0), "SHD", HORIZONTAL_ALIGNMENT_CENTER, 48, 12, shd_col)
		draw_string(font, Vector2(74.0, 82.0), "HUL", HORIZONTAL_ALIGNMENT_CENTER, 48, 12, hull_col)
		draw_string(font, Vector2(20.0, 102.0), "%d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 13, shd_col)
		draw_string(font, Vector2(74.0, 102.0), "%d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 13, hull_col)
		_draw_seg_vbar(28.0, 114.0, 32.0, 250.0, 12, owner_hud._shield_f, shd_col, gr)
		_draw_seg_vbar(82.0, 114.0, 32.0, 250.0, 12, owner_hud._hull_f, hull_col, gr)

		# Center tactical Guild radar scope
		_draw_screen_box(136.0, 60.0, 376.0, 380.0, Color(0.015, 0.024, 0.020, 1.0), amb_dim, amb, 10.0, 24.0)
		_draw_radar_scope(Vector2(256.0, 224.0), 104.0, 104.0, amb, teal)
		var al_rc: Dictionary = _active_alert(t)
		var amsg_rc: String = str(al_rc["msg"])
		if not amsg_rc.is_empty() and bool(al_rc["flash"]):
			draw_rect(Rect2(166.0, 72.0, 180.0, 26.0), Color(0.28, 0.04, 0.02, 0.92), true)
			draw_rect(Rect2(166.0, 72.0, 180.0, 26.0), al_rc["col"] as Color, false, 1.8)
			draw_string(font, Vector2(166.0, 90.0), amsg_rc, HORIZONTAL_ALIGNMENT_CENTER, 180, 14, al_rc["col"] as Color)
		else:
			draw_string(font, Vector2(146.0, 88.0), "CONTACTS: %02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 220, 13, amb_hi)
		draw_string(font, Vector2(146.0, 366.0), "THR %3d%%  |  WPN %3d%%" % [spd_pct, heat_pct], HORIZONTAL_ALIGNMENT_CENTER, 220, 12, teal)

		# Right column: Speed / Boost & Weapon Heat segmented vertical bars
		_draw_screen_box(384.0, 60.0, 496.0, 380.0, bg_d, amb_dim, amb, 8.0)
		draw_string(font, Vector2(388.0, 82.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 48, 12, spd_col)
		draw_string(font, Vector2(442.0, 82.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 48, 12, heat_col)
		draw_string(font, Vector2(388.0, 102.0), "%d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 13, spd_col)
		draw_string(font, Vector2(442.0, 102.0), "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 48, 13, heat_col)
		_draw_seg_vbar(396.0, 114.0, 32.0, 250.0, 12, owner_hud._speed_f, spd_col, gr, amb_hi)
		_draw_seg_vbar(450.0, 114.0, 32.0, 250.0, 12, owner_hud._heat_f, heat_col, gr, red)

		# Bottom strip: Special Systems ability tiles
		_draw_screen_box(16.0, 390.0, 496.0, 496.0, bg_d, amb_dim, amb, 8.0)
		_draw_ability_tiles(26.0, 400.0, 460.0, 86.0, font, 16, 8.0)

		if owner_hud._hull_f <= CockpitDiegeticHUD.LOW_HULL_THRESHOLD:
			_draw_hull_crit_frame(Rect2(10.0, 10.0, 492.0, 492.0), font, true, true)

	# =========================================================================
	# CUSTOM 1: cloud_car (legacy vertical fallback)
	# =========================================================================
	func _draw_cloud_car_vertical(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var amb: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var amb_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var hi: Color = th["text_hi"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(320.0, 448.0, th["bg_dark"] as Color, th["bg_scan"] as Color)
		_draw_chamfer_panel(4.0, 4.0, 312.0, 440.0, 16.0, th["bg_panel"] as Color, amb_dim, amb)

		draw_string(font, Vector2(18.0, 32.0), "SPEED", HORIZONTAL_ALIGNMENT_LEFT, 90, 13, amb)
		draw_string(font, Vector2(110.0, 38.0), "%3d%%" % spd_pct, HORIZONTAL_ALIGNMENT_RIGHT, 192, 26, spd_col)
		_draw_seg_hbar(18.0, 48.0, 284.0, 18.0, 12, owner_hud._speed_f, spd_col, gr)
		draw_string(font, Vector2(18.0, 86.0), "BST", HORIZONTAL_ALIGNMENT_LEFT, 48, 12, amb)
		_draw_seg_hbar(62.0, 74.0, 240.0, 12.0, 10, 1.0 if owner_hud._boosting else owner_hud._boost_f, hi if owner_hud._boosting else sec, gr)
		draw_string(font, Vector2(18.0, 108.0), "WPN", HORIZONTAL_ALIGNMENT_LEFT, 48, 12, heat_col)
		_draw_seg_hbar(62.0, 96.0, 192.0, 12.0, 10, owner_hud._heat_f, heat_col, gr)
		draw_string(font, Vector2(256.0, 108.0), "OVH" if owner_hud._overheated else "%d%%" % heat_pct, HORIZONTAL_ALIGNMENT_RIGHT, 46, 11, heat_col)
		draw_line(Vector2(18.0, 120.0), Vector2(302.0, 120.0), amb_dim, 1.4)

		var cc := Vector2(160.0, 206.0)
		_draw_seg_shield_ring(cc, 68.0, 68.0, owner_hud._shield_f, shd_col, gr, 5.8)
		_draw_wireframe_silhouette(cc, 0.92, 0.92, hull_col, amb, owner_hud._silhouette_type)
		draw_string(font, Vector2(18.0, 152.0), "SHD", HORIZONTAL_ALIGNMENT_LEFT, 68, 11, shd_col)
		draw_string(font, Vector2(18.0, 174.0), "%d%%" % shd_pct, HORIZONTAL_ALIGNMENT_LEFT, 74, 18, shd_col)
		draw_string(font, Vector2(228.0, 152.0), "HUL", HORIZONTAL_ALIGNMENT_RIGHT, 74, 11, hull_col)
		draw_string(font, Vector2(228.0, 174.0), "%d%%" % hul_pct, HORIZONTAL_ALIGNMENT_RIGHT, 74, 18, hull_col)
		_draw_seg_hbar(18.0, 286.0, 284.0, 10.0, 12, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(18.0, 302.0, 284.0, 10.0, 12, owner_hud._hull_f, hull_col, gr)
		draw_line(Vector2(18.0, 322.0), Vector2(302.0, 322.0), amb_dim, 1.4)

		draw_string(font, Vector2(18.0, 342.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 284, 12, amb)
		_draw_ability_tiles(16.0, 350.0, 288.0, 78.0, font, 14, 6.0)

	# =========================================================================
	# CUSTOM 2: v19 (512x352 single large tilted Republic Prequel Holo MFD)
	# =========================================================================
	func _draw_v19_console(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var pr: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var dm: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()
		var shd_pct: int = roundi(owner_hud._shield_f * 100.0)
		var hul_pct: int = roundi(owner_hud._hull_f * 100.0)
		var spd_pct: int = roundi(owner_hud._speed_f * 100.0)
		var heat_pct: int = roundi(owner_hud._heat_f * 100.0)

		_draw_bg_grid(512.0, 352.0, th["bg_dark"] as Color, th["bg_scan"] as Color)
		_draw_chamfer_panel(4.0, 4.0, 504.0, 344.0, 18.0, bg_p, dm, pr)

		_draw_screen_box(18.0, 18.0, 154.0, 334.0, th["bg_scope"] as Color, dm, pr, 9.0)
		draw_string(font, Vector2(24.0, 42.0), "SHD %3d%%" % shd_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 14, shd_col)
		draw_string(font, Vector2(24.0, 62.0), "HUL %3d%%" % hul_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 14, hull_col)
		_draw_seg_vbar(36.0, 74.0, 40.0, 224.0, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_vbar(96.0, 74.0, 40.0, 224.0, 10, owner_hud._hull_f, hull_col, gr)
		draw_string(font, Vector2(36.0, 320.0), "SHD", HORIZONTAL_ALIGNMENT_CENTER, 40, 11, shd_col)
		draw_string(font, Vector2(96.0, 320.0), "HUL", HORIZONTAL_ALIGNMENT_CENTER, 40, 11, hull_col)

		_draw_screen_box(166.0, 18.0, 346.0, 226.0, th["bg_scope"] as Color, dm, pr, 10.0, 24.0)
		draw_string(font, Vector2(174.0, 38.0), owner_hud._ship_label.left(18), HORIZONTAL_ALIGNMENT_CENTER, 164, 12, hi)
		_draw_radar_scope(Vector2(256.0, 128.0), 74.0, 74.0, pr, sec)
		_draw_screen_box(166.0, 236.0, 346.0, 334.0, th["bg_scope"] as Color, dm, pr, 8.0)
		draw_string(font, Vector2(174.0, 254.0), "SPECIAL SYSTEMS", HORIZONTAL_ALIGNMENT_CENTER, 164, 11, pr)
		_draw_ability_tiles(172.0, 260.0, 168.0, 68.0, font, 12, 4.0)

		_draw_screen_box(358.0, 18.0, 494.0, 334.0, th["bg_scope"] as Color, dm, pr, 9.0)
		draw_string(font, Vector2(364.0, 40.0), "SPEED", HORIZONTAL_ALIGNMENT_CENTER, 124, 12, pr)
		draw_string(font, Vector2(364.0, 64.0), "%d%%" % spd_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 22, spd_col)
		_draw_seg_vbar(376.0, 74.0, 32.0, 164.0, 10, owner_hud._speed_f, spd_col, gr, hi)
		_draw_seg_vbar(424.0, 74.0, 24.0, 164.0, 10, 1.0 if owner_hud._boosting else owner_hud._boost_f, hi if owner_hud._boosting else sec, gr)
		_draw_seg_vbar(460.0, 74.0, 22.0, 164.0, 10, owner_hud._heat_f, heat_col, gr, al_c)
		draw_string(font, Vector2(372.0, 256.0), "SPD", HORIZONTAL_ALIGNMENT_CENTER, 40, 10, spd_col)
		draw_string(font, Vector2(416.0, 256.0), "BST", HORIZONTAL_ALIGNMENT_CENTER, 40, 10, sec)
		draw_string(font, Vector2(456.0, 256.0), "WPN", HORIZONTAL_ALIGNMENT_CENTER, 32, 10, heat_col)
		draw_rect(Rect2(370.0, 270.0, 112.0, 24.0), Color(dm.r * 0.45, dm.g * 0.45, dm.b * 0.45, 0.90), true)
		draw_rect(Rect2(370.0, 270.0, 112.0, 24.0), pr, false, 1.3)
		draw_string(font, Vector2(370.0, 287.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 112, 13, hi)
		draw_string(font, Vector2(364.0, 318.0), "OVHT!" if owner_hud._overheated else "WPN %d%%" % heat_pct, HORIZONTAL_ALIGNMENT_CENTER, 124, 12, heat_col)

	# =========================================================================
	# CUSTOM 3: 3-panel bespoke layouts (falcon, bwing, lambda, eta2, etc.)
	# Fully driven by Era x Faction theme & frame/radar geometry!
	# =========================================================================
	func _draw_custom_3panel(font: Font) -> void:
		var th: Dictionary = _th()
		var t: float = owner_hud._anim_time
		var acc: Color = th["primary"] as Color
		var sec: Color = th["secondary"] as Color
		var hi: Color = th["text_hi"] as Color
		var acc_dim: Color = th["dim"] as Color
		var gr: Color = th["grid"] as Color
		var al_c: Color = th["alert"] as Color
		var wn_c: Color = th["warn"] as Color
		var bg_p: Color = th["bg_panel"] as Color
		var glass_bg := Color(bg_p.r, bg_p.g, bg_p.b, 0.90 if owner_hud._layout_id != "eta2" else 0.72)
		var hull_col: Color = _hull_color(owner_hud._hull_f)
		var shd_col: Color = _shield_color(owner_hud._shield_f, t)
		var heat_col: Color = _heat_color(owner_hud._heat_f, owner_hud._overheated, t)
		var spd_col: Color = _speed_color()

		var side_ax: float = 0.72
		var cen_ax: float = 0.58
		match owner_hud._layout_id:
			"falcon":
				side_ax = 102.0 / 142.0
				cen_ax = 88.0 / 152.0
			"bwing":
				side_ax = 86.0 / 122.0
				cen_ax = 86.0 / 142.0
			"eta2":
				side_ax = 95.0 / 132.0
				cen_ax = 92.0 / 162.0
			"delta7":
				side_ax = 78.0 / 108.0
				cen_ax = 76.0 / 128.0
			"snowspeeder":
				side_ax = 165.0 / 245.0
				cen_ax = 165.0 / 270.0
			_:
				side_ax = 105.0 / 165.0
				cen_ax = 105.0 / 195.0

		# ==================== ZONE 0: HEALTH / SHIELD (x = 0..256) ====================
		_draw_chamfer_panel(4.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		draw_rect(Rect2(24.0, 14.0, 3.5, 22.0), acc, true)
		var lbl_s: String = owner_hud._ship_label.left(21)
		draw_string(font, Vector2(33.0, 31.0), lbl_s, HORIZONTAL_ALIGNMENT_LEFT, 206, 11 if lbl_s.length() > 17 else 12, hi)
		draw_line(Vector2(22.0, 40.0), Vector2(234.0, 40.0), acc_dim, 1.1)

		var lc := Vector2(128.0, 118.0)
		var sh_ry: float = 64.0
		var sh_rx: float = sh_ry * side_ax
		_draw_ellipse_arc(lc, sh_rx * 0.88, sh_ry * 0.88, 0.0, TAU, 28, Color(acc.r, acc.g, acc.b, 0.25), 1.2)
		_draw_seg_shield_ring(lc, sh_rx, sh_ry, owner_hud._shield_f, shd_col, gr, 5.2)
		_draw_wireframe_silhouette(lc, 1.02 * side_ax, 1.02, hull_col, acc, owner_hud._silhouette_type)

		var shd_p: int = roundi(owner_hud._shield_f * 100.0)
		var hul_p: int = roundi(owner_hud._hull_f * 100.0)
		draw_string(font, Vector2(14.0, 108.0), "SHD", HORIZONTAL_ALIGNMENT_LEFT, 60, 11, acc)
		draw_string(font, Vector2(14.0, 128.0), "%d%%" % shd_p, HORIZONTAL_ALIGNMENT_LEFT, 68, 16, shd_col)
		draw_string(font, Vector2(178.0, 108.0), "HUL", HORIZONTAL_ALIGNMENT_RIGHT, 64, 11, sec)
		draw_string(font, Vector2(174.0, 128.0), "%d%%" % hul_p, HORIZONTAL_ALIGNMENT_RIGHT, 68, 16, hull_col)

		draw_string(font, Vector2(22.0, 200.0), "SHIELD", HORIZONTAL_ALIGNMENT_LEFT, 70, 10, shd_col)
		draw_string(font, Vector2(22.0, 224.0), "HULL", HORIZONTAL_ALIGNMENT_LEFT, 70, 10, hull_col)
		_draw_seg_hbar(78.0, 191.0, 156.0, 10.0, 10, owner_hud._shield_f, shd_col, gr)
		_draw_seg_hbar(78.0, 215.0, 156.0, 10.0, 10, owner_hud._hull_f, hull_col, gr)

		# ==================== ZONE 1: ABILITIES + RADAR (x = 256..512) ====================
		_draw_chamfer_panel(260.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		var rad_ry: float = 68.0
		var rad_rx: float = rad_ry * cen_ax
		_draw_radar_scope(Vector2(384.0, 92.0), rad_rx, rad_ry, acc, sec)

		draw_string(font, Vector2(268.0, 46.0), "LINK", HORIZONTAL_ALIGNMENT_CENTER, 62, 10, acc)
		draw_rect(Rect2(270.0, 54.0, 58.0, 26.0), Color(acc.r * 0.14, acc.g * 0.14, acc.b * 0.14, 0.90), true)
		draw_rect(Rect2(270.0, 54.0, 58.0, 26.0), acc, false, 1.4)
		draw_string(font, Vector2(270.0, 72.0), owner_hud._fire_link.left(6), HORIZONTAL_ALIGNMENT_CENTER, 58, 12, hi)
		draw_string(font, Vector2(268.0, 114.0), "TGT", HORIZONTAL_ALIGNMENT_CENTER, 62, 9, sec)
		draw_string(font, Vector2(268.0, 132.0), "%02d" % owner_hud._enemy_count, HORIZONTAL_ALIGNMENT_CENTER, 62, 14, al_c if owner_hud._enemy_count > 0 else sec)

		var c_al: Dictionary = _active_alert(t)
		if not str(c_al["msg"]).is_empty() and bool(c_al["flash"]):
			draw_rect(Rect2(436.0, 68.0, 66.0, 28.0), Color(al_c.r * 0.24, al_c.g * 0.05, al_c.b * 0.05, 0.94), true)
			draw_rect(Rect2(436.0, 68.0, 66.0, 28.0), c_al["col"] as Color, false, 1.5)
			draw_string(font, Vector2(436.0, 86.0), str(c_al["msg"]).left(8), HORIZONTAL_ALIGNMENT_CENTER, 66, 10, hi)
		else:
			var pwr_tag: String = "ENG" if owner_hud._power_mode == 1 else ("WPN" if owner_hud._power_mode == 2 else ("SHD" if owner_hud._power_mode == 3 else "BAL"))
			draw_string(font, Vector2(438.0, 58.0), "PWR", HORIZONTAL_ALIGNMENT_CENTER, 62, 9, acc)
			draw_string(font, Vector2(438.0, 76.0), pwr_tag, HORIZONTAL_ALIGNMENT_CENTER, 62, 12, hi if owner_hud._power_mode != 0 else sec)

		_draw_ability_tiles(270.0, 174.0, 228.0, 66.0, font, 14, 5.0)

		# ==================== ZONE 2: SPEED / BOOST / HEAT (x = 512..768) ====================
		_draw_chamfer_panel(516.0, 4.0, 248.0, 248.0, 18.0, glass_bg, acc_dim, acc)
		var tc := Vector2(582.0, 72.0)
		var l_ry: float = 42.0
		var l_rx: float = l_ry * side_ax
		_draw_ellipse_arc(tc, l_rx, l_ry, 0.0, TAU, 28, acc_dim, 1.3)
		var lcol: Color = al_c if owner_hud._lock_progress >= 1.0 else (wn_c if owner_hud._lock_progress > 0.02 else acc)
		if owner_hud._lock_progress > 0.02:
			_draw_ellipse_arc(tc, l_rx * 0.84, l_ry * 0.84, -PI * 0.5, -PI * 0.5 + TAU * owner_hud._lock_progress, 24, lcol, 2.8)
			var ltxt: String = "LOCK" if owner_hud._lock_progress >= 1.0 else "%d%%" % roundi(owner_hud._lock_progress * 100.0)
			draw_string(font, Vector2(tc.x - 36.0, tc.y + 5.0), ltxt, HORIZONTAL_ALIGNMENT_CENTER, 72, 13, lcol)
		else:
			_draw_ellipse_arc(tc, l_rx * 0.36, l_ry * 0.36, 0.0, TAU, 16, acc_dim, 1.2)
			draw_string(font, Vector2(tc.x - 36.0, tc.y + 4.0), "SCAN", HORIZONTAL_ALIGNMENT_CENTER, 72, 11, acc)

		draw_rect(Rect2(636.0, 20.0, 114.0, 98.0), Color(bg_p.r, bg_p.g, bg_p.b, 0.90), true)
		draw_rect(Rect2(636.0, 20.0, 114.0, 98.0), acc_dim, false, 1.2)
		draw_string(font, Vector2(644.0, 38.0), "SPEED", HORIZONTAL_ALIGNMENT_LEFT, 98, 11, acc)
		draw_string(font, Vector2(644.0, 68.0), "%3d%%" % roundi(owner_hud._speed_f * 100.0), HORIZONTAL_ALIGNMENT_LEFT, 98, 22, spd_col)
		draw_line(Vector2(644.0, 76.0), Vector2(742.0, 76.0), acc_dim, 1.0)
		draw_string(font, Vector2(644.0, 93.0), "ALTITUDE", HORIZONTAL_ALIGNMENT_LEFT, 98, 9, acc)
		var alt_s: String = owner_hud._alt_text if not owner_hud._alt_text.is_empty() else "ORBITAL"
		draw_string(font, Vector2(644.0, 111.0), alt_s.left(12), HORIZONTAL_ALIGNMENT_LEFT, 98, 12, sec)

		_draw_holo_bar(530.0, 134.0, 218.0, 26.0, "SPD", owner_hud._speed_f, spd_col, "%d%%" % roundi(owner_hud._speed_f * 100.0), font)
		var bst_lbl: String = "ACT" if owner_hud._boosting else ("%d%%" % roundi(owner_hud._boost_f * 100.0))
		var bst_col: Color = hi if owner_hud._boosting else (sec if owner_hud._boost_f >= 0.99 else acc_dim)
		_draw_holo_bar(530.0, 169.0, 218.0, 26.0, "BST", 1.0 if owner_hud._boosting else owner_hud._boost_f, bst_col, bst_lbl, font)
		var wpn_lbl: String = "OVHT" if owner_hud._overheated else ("%d%%" % roundi(owner_hud._heat_f * 100.0))
		_draw_holo_bar(530.0, 204.0, 218.0, 26.0, "WPN", owner_hud._heat_f, heat_col, wpn_lbl, font)

	func _draw_holo_bar(x0: float, y0: float, w: float, h: float, tag: String, frac: float, col: Color, val_txt: String, font: Font) -> void:
		var th: Dictionary = _th()
		draw_string(font, Vector2(x0, y0 + 18.0), tag, HORIZONTAL_ALIGNMENT_LEFT, 36, 12, th["text_hi"] as Color)
		var bx0: float = x0 + 38.0
		var bw: float = w - 88.0
		_draw_seg_hbar(bx0, y0 + 4.0, bw, h - 8.0, 10, frac, col, th["grid"] as Color)
		draw_string(font, Vector2(bx0 + bw + 4.0, y0 + 18.0), val_txt, HORIZONTAL_ALIGNMENT_RIGHT, 46, 11, col)
